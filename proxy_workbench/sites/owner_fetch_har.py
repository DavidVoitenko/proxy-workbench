"""One private timing sample from the signed GET's own HTTPX trace."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import os
import re
import time
from time import monotonic_ns
from weakref import WeakMethod

from proxy_workbench.base import branding
from proxy_workbench.base.route_policy import unique_fields


MAX_HAR_BYTES = 4096
MAX_FIXTURE_BYTES = 128
LANGUAGES = ('en', 'de', 'es', 'fr', 'it', 'pl', 'pt', 'ru', 'uk')
_FIXTURE_HEADERS = {'content-type', 'content-length', 'x-workbench-har',
                    'date', 'server', 'connection', 'cache-control'}
_FIXTURE_COMMENT = 'Signed GET. Only selected headers and verified test JSON retained. URL and date are placeholders.'
_EXCHANGE_COMMENT = ('Signed GET through the primary group. Verified test response and private tunnel tag. '
                     'URL and date are placeholders.')
MAX_TIMELINE_ENTRIES = 100
PLACEHOLDER_DATE = '1970-01-01T00:00:00.000Z'
TIMELINE_COMMENT = ('Signed GETs. URL is a placeholder. Start is the local Desktop POST time in UTC. '
                    'Durations measure the signed transfer only. Wait includes response headers.')
PLACEHOLDER = 'https://owner.invalid/'
SCOPE_FIELD = '_workbenchOwnerScope'
FIXTURE_SCOPE_FIELD = '_workbenchFixtureScope'
COMMENT = 'Signed GET. URL and date are placeholders. Wait includes response headers.'
DIAGNOSTIC_COMMENT = ('Signed GET or refused CONNECT. URL and start date are placeholders. '
                      'Retry-After is the normalized wait in seconds.')
MONITOR_COMMENT = 'Desktop diagnostic journal. ' + DIAGNOSTIC_COMMENT
TRANSFER_ERRORS = frozenset({'timeout', 'fetch_failed', 'unsupported_encoding',
                             'incomplete_body', 'invalid_length', 'too_large'})


def recording_digest(document):
    """Bind the second request to all fields of the first redacted recording."""
    raw = json.dumps(document, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


def result_for_status(status):
    if 200 <= status < 300:
        return 'success'
    if status in (301, 302, 303, 307, 308):
        return 'redirect'
    return 'http_error' if status >= 400 else 'other_status'


def _ms(start, end):
    return round((end - start) / 1_000_000, 3)


def check_fixture_headers(response, *, plain=False):
    media = 'text/plain' if plain else 'application/json'
    consent = 'text-v1' if plain else 'fixture-v1'
    fields = response.headers
    request = response.request.headers
    if (response.status_code != 200 or set(fields) - _FIXTURE_HEADERS
            or fields.get_list('x-workbench-har') != [consent]
            or fields.get_list('content-type') != [media]
            or fields.get_list('cache-control') != ['no-store']
            or len(fields.get_list('content-length')) != 1
            or fields['content-length'].startswith('0')
            or request.get_list('accept') != [media]
            or request.get_list('accept-encoding') != ['identity']
            or request.get('accept-language') not in LANGUAGES):
        raise ValueError('invalid_fixture_headers')


def verified_fixture(data, language, digest, *, plain=False):
    # A pinned digest alone cannot establish that the payload is safe to log.
    if (language not in LANGUAGES or not 0 < len(data) <= MAX_FIXTURE_BYTES
            or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest)):
        raise ValueError('invalid_fixture')
    text = data.decode('ascii')
    if plain:
        if not re.fullmatch(r'status=(?:ok|degraded)\ncache=(?:hit|miss)\ndatabase=(?:up|down)\n', text):
            raise ValueError('invalid_text_fixture')
        return text, language
    values = json.loads(text, object_pairs_hook=unique_fields)
    if (type(values) is not dict or 'ok' not in values
            or set(values) - {'ok', 'cache', 'database', 'queue', 'storage'}
            or any(type(value) is not bool for value in values.values())
            or text.removesuffix('\n') != json.dumps(values, separators=(',', ':'))):
        raise ValueError('invalid_fixture')
    return text, language


class _ResponseBytes:
    """One fresh origin TLS stream. Retain counters only, never HTTP data."""

    def __init__(self):
        self.total = self.headers = -1
        self._block = self._status = self._newline = 0

    def attach(self, stream):
        # The HTTPX trace hands us this GET's stream after CONNECT and TLS.
        # Count each existing read before h11 strips whitespace and de-chunks.
        # Never change a class, another client or the number/size of reads.
        try:
            original = WeakMethod(stream.read)

            async def measured(*args, **kwargs):
                read = original()
                data = await read(*args, **kwargs)
                self.count(data)
                return data

            stream.read = measured
        except (AttributeError, TypeError):
            return  # A backend without this per-stream hook has unknown sizes.
        self.total = 0

    def count(self, data):
        start = self.total
        self.total += len(data)
        if self.headers >= 0:
            return
        # HTTP/1.x SP ddd. Include interim 1xx blocks until the final
        # response. Match h11's LF or CRLF blank line, even across reads.
        for offset, byte in enumerate(data, start + 1):
            if 10 <= offset - self._block <= 12:
                self._status = self._status * 10 + byte - 48
            if byte == 10:
                if self._newline:
                    if not 100 <= self._status < 200 or self._status == 101:
                        self.headers = offset
                        return
                    self._block, self._status, self._newline = offset, 0, 0
                else:
                    self._newline = 1
            elif byte == 13 and self._newline == 1:
                self._newline = 2
            else:
                self._newline = 0


def response_sizes(response):
    """Check measured totals and keep pre-counter HARs explicitly unknown."""
    headers = response['headersSize']
    total = response.get('_transferSize', -1)
    received = response['_receivedBytes']
    if (type(headers) is not int or type(total) is not int or type(received) is not int
            or not 0 <= received <= 2**53 - 1 or not response['status'] and received
            or '_transferSize' in response and not 0 <= total <= 2**53 - 1):
        raise ValueError('invalid_response_sizes')
    if total < 0 or not response['status']:
        if headers != -1:
            raise ValueError('unexpected_header_size')
    elif not len(b'HTTP/1.1 200\n\n') <= headers <= total - received:
        raise ValueError('invalid_header_size')
    return dict(response_header_bytes=headers, transfer_bytes=total)


@dataclass
class Exchange:
    """Only de-identified evidence from this GET's live tunnel and final header blocks."""
    protocol: str
    tag: str
    request_omitted: int = 0
    response_omitted: int = 0

    def record(self, entry):
        from proxy_workbench.gateway import server as gateway

        response = entry['response']
        timings = entry['timings']
        total_ms = sum(timings[key] for key in ('connect', 'send', 'wait', 'receive'))
        if (self.protocol not in gateway.SUPPORTED or not re.fullmatch('[0-9a-f]{32}', self.tag)
                or type(self.request_omitted) is not int or not 4 <= self.request_omitted <= 7
                or type(self.response_omitted) is not int or not 0 <= self.response_omitted <= 3
                or not 0 <= timings['ssl'] <= timings['connect'] or abs(total_ms - entry['time']) > .003
                or response['headersSize'] <= 0
                or response['_transferSize'] != response['headersSize'] + response['bodySize']):
            raise ValueError('invalid_exchange')
        entry['_workbenchRoute'] = dict(group='primary', source='live_tunnel', protocol=self.protocol, tag=self.tag)
        entry['_workbenchRedaction'] = dict(
            replaced=['request.url', 'startedDateTime'],
            excluded=['signing_fields', 'credentials', 'addresses', 'status_text', 'non_diagnostic_headers'],
            requestHeadersOmitted=self.request_omitted, responseHeadersOmitted=self.response_omitted)
        response['headers'].append(dict(name='Cache-Control', value='no-store'))


class Capture:
    """Record scalar measurements and, only with explicit consent, verified test data."""

    def __init__(self, scope, *, paired=False, fixture_sha256=None, fixture_scope=None, text_role=None):
        self.seal_recording = None
        self.exchange_tag = None
        self.exchange = None
        self.text_role = text_role
        self.fixture_scope = fixture_scope
        self.fixture_sha256 = fixture_sha256
        self.fixture = None
        self.scope = scope
        self.paired = paired
        self.session = False
        self.diagnostics = False
        self._connect_send = self._connect_sent = None
        self.proxy_refused = False
        self.proxy_delay = None
        self.start = self.tls = self.secure = self.send = self.sent = self.headers = self.end = None
        self.request_size = -1
        self._wire = _ResponseBytes()
        self.version = ''
        self.status = 0
        self.received = 0

    def trace(self, event, info):
        if event == 'connection.connect_tcp.started':
            self.start = monotonic_ns()
        elif self.diagnostics and event == 'http11.send_request_headers.started' and info['request'].method == b'CONNECT':
            self._connect_send = monotonic_ns()
        elif self._connect_send is not None and event == 'http11.send_request_body.complete':
            self._connect_sent = monotonic_ns()
        elif self._connect_sent is not None and event == 'http11.receive_response_headers.complete':
            version, status, _, _ = info['return_value']
            if 300 <= status <= 599:
                # Never attribute a gateway's HTTP response to an unsent GET.
                self.proxy_refused = True
                self.send, self.sent = self._connect_send, self._connect_sent
                self.headers = self.end = monotonic_ns()
                self.status = status
                self.version = {b'HTTP/1.0': 'HTTP/1.0', b'HTTP/1.1': 'HTTP/1.1'}.get(version, '')
            self._connect_send = self._connect_sent = None
        elif event == 'proxy.start_tls.started':
            self.tls = monotonic_ns()
        elif event == 'proxy.start_tls.complete':
            self.secure = monotonic_ns()
            self._wire.attach(info.get('return_value'))
        elif event == 'http11.send_request_headers.started' and info['request'].method == b'GET':
            request = info['request']
            # HTTP/1.1 request line, h11's "name: value" lines and terminating CRLF.
            self.request_size = (len(b'GET  HTTP/1.1\r\n\r\n') + len(request.url.target)
                                 + sum(len(k) + len(v) + 4 for k, v in request.headers))
            self.send = monotonic_ns()
        elif self.send is not None and event == 'http11.send_request_body.complete':
            self.sent = monotonic_ns()
        elif self.sent is not None and event == 'http11.receive_response_headers.complete':
            self.headers = monotonic_ns()
            version, status, _, _ = info['return_value']
            self.version = {b'HTTP/1.0': 'HTTP/1.0', b'HTTP/1.1': 'HTTP/1.1'}.get(version, '')
            self.status = status if 100 <= status <= 599 else 0
        elif self.sent is not None and event in ('http11.receive_response_headers.failed',
                                                  'http11.receive_response_body.failed',
                                                  'http11.receive_response_body.complete'):
            self.end = monotonic_ns()

    def finish(self):
        if self.end is None:
            self.end = monotonic_ns()

    def document(self, error=None, *, retry_after=None):
        if (None in (self.start, self.send, self.sent, self.end)
                or (error is not None and error not in TRANSFER_ERRORS)
                or (error is None and not self.status)):
            raise ValueError('incomplete_trace')
        outcome = error or result_for_status(self.status)
        timings = {
            'dns': -1, 'blocked': -1, 'connect': _ms(self.start, self.send),
            'ssl': _ms(self.tls, self.secure) if None not in (self.tls, self.secure) else -1,
            'send': _ms(self.send, self.sent),
            'wait': _ms(self.sent, self.headers if self.headers is not None else self.end),
            'receive': _ms(self.headers, self.end) if self.headers is not None else 0,
        }
        return self._document(outcome, _ms(self.start, self.end), timings,
                              observed=math.ceil(time.time()) if self.diagnostics else None,
                              retry_after=retry_after)

    def _document(self, outcome, duration, timings, *, observed=None, retry_after=None):
        size = self.received if outcome == 'success' else -1
        entry = {
            'startedDateTime': PLACEHOLDER_DATE,
            'time': duration, 'timings': timings, '_result': outcome,
            'request': {'method': 'GET', 'url': PLACEHOLDER, 'httpVersion': 'HTTP/1.1',
                        'headers': [], 'cookies': [], 'queryString': [],
                        'headersSize': self.request_size, 'bodySize': 0},
            'response': {'status': self.status, 'statusText': '', 'httpVersion': self.version,
                         'headers': [], 'cookies': [], 'redirectURL': '',
                         'headersSize': -1, 'bodySize': size, '_receivedBytes': self.received,
                         'content': {'size': size, 'mimeType': ''}},
            'cache': {},
        }
        if self._wire.total >= 0 and (not self.status or self._wire.headers >= 0):
            entry['response']['_transferSize'] = self._wire.total
            if self.status:
                entry['response']['headersSize'] = self._wire.headers
        document = {'log': {
            'version': '1.2',
            'creator': {'name': branding.PRODUCT_NAME, 'version': branding.PRODUCT_VERSION},
            'comment': COMMENT, SCOPE_FIELD: self.scope,
            'entries': [entry],
        }}
        if self.diagnostics:
            if type(observed) is not int or not 0 < observed < 10**12:
                raise ValueError('invalid_observation')
            document['log']['comment'] = DIAGNOSTIC_COMMENT
            entry['_observedAt'] = observed
            if self.proxy_refused:
                if (not 300 <= self.status <= 599 or self.received or self.request_size != -1
                        or self._wire.total != -1 or timings['ssl'] != -1 or timings['receive'] != 0
                        or outcome != result_for_status(self.status)):
                    raise ValueError('invalid_connect')
                entry['request']['method'] = 'CONNECT'
            if self.status in (429, 503):
                if type(retry_after) is not int or not 60 <= retry_after < 10**12:
                    raise ValueError('invalid_pause')
                entry['response']['headers'] = [dict(name='Retry-After', value=str(retry_after))]
            elif retry_after is not None:
                raise ValueError('unexpected_pause')
        if self.fixture_sha256 is not None:
            if not self.fixture or self.status != 200 or outcome != 'success' or not self.version:
                raise ValueError('missing_fixture')
            text, language = self.fixture
            if len(text) != size:
                raise ValueError('invalid_fixture_size')
            if self.fixture_scope is not None:
                document['log'][FIXTURE_SCOPE_FIELD] = self.fixture_scope
            media, consent = 'application/json', 'fixture-v1'
            document['log']['comment'] = _FIXTURE_COMMENT
            if self.text_role is not None:
                if self.text_role not in ('primary', 'comparison') or self.fixture_scope is not None:
                    raise ValueError('invalid_text_role')
                media, consent = 'text/plain', 'text-v1'
                document['log']['comment'] = (
                    f'Signed GET through the {self.text_role} group. Verified test text. URL and date are placeholders.')
            entry['request']['headers'] = [
                dict(name='Accept', value=media),
                dict(name='Accept-Language', value=language),
                dict(name='Accept-Encoding', value='identity'),
            ]
            entry['response']['headers'] = [
                dict(name='Content-Type', value=media),
                dict(name='Content-Length', value=str(size)),
                dict(name='X-Workbench-HAR', value=consent),
            ]
            entry['response']['content'].update(mimeType=media, text=text)
            if self.exchange is not None:
                if self.fixture_scope is not None or self.text_role not in (None, 'primary'):
                    raise ValueError('invalid_exchange_mode')
                document['log']['comment'] = _EXCHANGE_COMMENT
                self.exchange.record(entry)
        if len(json.dumps(document, allow_nan=False).encode()) > MAX_HAR_BYTES:
            raise ValueError('oversized_trace')
        return document


def check_layout(document, *, fixture_sha256=None, text_role=None, diagnostics=False, exchange=False):
    """Match the recorder's fixed fields exactly before saving a Desktop reply.

    The comparison reader checks scope, result, status and byte counts. Here
    additionally reject any free text, unknown attributes or extra records.
    """
    log = document['log']
    entry, = log['entries']
    response = entry['response']
    capture = Capture(log[SCOPE_FIELD], fixture_sha256=fixture_sha256, text_role=text_role)
    if exchange:
        if fixture_sha256 is None or diagnostics:
            raise ValueError('invalid_exchange_mode')
        route = entry['_workbenchRoute']
        redaction = entry['_workbenchRedaction']
        capture.exchange = Exchange(route['protocol'], route['tag'], redaction['requestHeadersOmitted'],
                                    redaction['responseHeadersOmitted'])
    if fixture_sha256 is not None:
        if FIXTURE_SCOPE_FIELD in log:
            if not re.fullmatch('[a-f0-9]{64}', log[FIXTURE_SCOPE_FIELD]):
                raise ValueError('invalid_fixture_scope')
            capture.fixture_scope = log[FIXTURE_SCOPE_FIELD]
        text = response['content']['text']
        _, language, _ = entry['request']['headers']
        if type(text) is not str:
            raise ValueError('invalid_fixture')
        capture.fixture = verified_fixture(text.encode('ascii'), language['value'], fixture_sha256,
                                           plain=text_role is not None)
    capture.status = response['status']
    capture.received = response['_receivedBytes']
    sizes = response_sizes(response)
    capture._wire.headers = sizes['response_header_bytes']
    capture._wire.total = sizes['transfer_bytes']
    capture.request_size = entry['request']['headersSize']
    capture.version = response['httpVersion']
    timings = entry['timings']
    duration = entry['time']
    if (capture.version not in ('', 'HTTP/1.0', 'HTTP/1.1')
            or type(timings) is not dict
            or set(timings) != {'connect', 'send', 'wait', 'receive', 'dns', 'blocked', 'ssl'}
            or timings['dns'] != -1 or timings['blocked'] != -1
            or any(type(value) not in (int, float) or not 0 <= value <= 2**53 - 1
                   for value in (duration, timings['connect'], timings['send'], timings['wait'],
                                 timings['receive'], timings['ssl'] if timings['ssl'] != -1 else 0))):
        raise ValueError('invalid_timings')
    observed = retry_after = None
    if diagnostics:
        capture.diagnostics = True
        capture.proxy_refused = entry['request']['method'] == 'CONNECT'
        observed = entry['_observedAt']
        if capture.status in (429, 503):
            header, = response['headers']
            if not re.fullmatch('[1-9][0-9]{0,11}', header['value']):
                raise ValueError('invalid_pause')
            retry_after = int(header['value'])
    expected = capture._document(entry['_result'], duration, timings, observed=observed, retry_after=retry_after)
    if json.dumps(document, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True):
        raise ValueError('invalid_layout')


def diagnosis(entry):
    """Summarize a validated recording without inferring which upstream caused a failure."""
    response = entry['response']
    status = response['status']
    source = 'proxy' if entry['request']['method'] == 'CONNECT' else 'service' if status else 'unknown'
    reason = {
        401: 'unauthorized', 403: 'forbidden', 404: 'not_found', 407: 'proxy_authentication_required',
        408: 'request_timeout', 429: 'too_many_requests', 451: 'unavailable_for_legal_reasons',
        500: 'internal_server_error', 502: 'bad_gateway', 503: 'service_unavailable', 504: 'gateway_timeout',
    }.get(status, entry['_result'])
    return dict(source=source, diagnosis=reason,
                retry_after=int(response['headers'][0]['value']) if response['headers'] else 0)


def review_failures(recordings):
    """Compare private diagnostic HARs in the supplied order, retaining every deadline."""
    rows, changes, failures = [], [], []
    seen = set()
    deadlines = dict(proxy=0, service=0)
    scope = None
    stamp = 0
    for number, document in enumerate(recordings, 1):
        log = document['log']
        item, = log['entries']
        digest = recording_digest(document)
        if (scope is not None and scope != log[SCOPE_FIELD] or digest in seen or item['_observedAt'] < stamp):
            raise ValueError('incompatible_recordings')
        seen.add(digest)
        scope, stamp = log[SCOPE_FIELD], item['_observedAt']
        row = dict(recording=number, status=item['response']['status'], result=item['_result'], **diagnosis(item))
        if row['result'] != 'success':
            failures.append(number)
        if rows:
            changed = [key for key in ('source', 'status', 'result', 'retry_after') if row[key] != rows[-1][key]]
            if changed:
                changes.append(dict(recording=number, fields=changed))
        if row['retry_after']:
            source = row['source']
            deadlines[source] = max(deadlines[source], stamp + row['retry_after'])
        rows.append(row)
    now = math.floor(time.time())
    remaining = {key: max(0, deadline - now) for key, deadline in deadlines.items()}
    wait = max(remaining.values())
    state = 'active' if wait else 'elapsed' if any(deadlines.values()) else 'unobserved'
    return dict(schema=1, kind='owner_failure_review', recordings=rows, changes=changes, failures=failures,
                recorded_pause=state, retry_after=wait, remaining_seconds=remaining,
                review_required=bool(failures or changes or wait))


def compare_fixtures(before, after):
    """Compare two complete, pinned samples already checked by check_layout."""
    left, right = before['log'], after['log']
    first, second = left['entries'][0], right['entries'][0]
    if (before == after or not hmac.compare_digest(left[FIXTURE_SCOPE_FIELD], right[FIXTURE_SCOPE_FIELD])
            or first['request']['headers'] != second['request']['headers']):
        raise ValueError('incompatible_fixtures')
    old = first['response']['content']['text']
    new = second['response']['content']['text']
    if (old == new) != (left[SCOPE_FIELD] == right[SCOPE_FIELD]):
        raise ValueError('inconsistent_fixture_scope')
    previous, current = json.loads(old), json.loads(new)
    changes = [dict(field=name, before=previous.get(name), after=current.get(name))
               for name in sorted(previous.keys() | current.keys())
               if previous.get(name) != current.get(name)]
    return dict(schema=1, kind='owner_fixture_compare', review_required=bool(changes),
                bytes_changed=old != new, changes=changes)


def utc_start():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def timeline_sample(log, entry):
    # Restore a single Desktop record for the existing validation and comparison path.
    return {'log': dict(log, comment=COMMENT, entries=[dict(entry, startedDateTime=PLACEHOLDER_DATE)])}


def check_timeline(document):
    log = document['log']
    entries = log['entries']
    if (set(document) != {'log'} or log['comment'] != TIMELINE_COMMENT
            or not 1 <= len(entries) <= MAX_TIMELINE_ENTRIES):
        raise ValueError('invalid_timeline')
    previous = PLACEHOLDER_DATE
    for entry in entries:
        stamp = entry['startedDateTime']
        moment = datetime.fromisoformat(stamp)
        if (moment.isoformat(timespec='milliseconds').replace('+00:00', 'Z') != stamp
                or not stamp.endswith('Z') or stamp <= previous):
            raise ValueError('invalid_start')
        check_layout(timeline_sample(log, entry))
        previous = stamp


# Each row carries the two scopes of the original single recording, plus a
# Desktop HMAC over that recording and all earlier rows in this file.
MAX_FIXTURE_ENTRIES = 32
_LOG_SEAL = '_workbenchFixtureSeal'
_LOG_COMMENT = ('Signed test GETs in recording order. Only selected headers and verified test JSON '
                'retained. URL and date are placeholders.')


def fixture_log(records):
    if not 1 <= len(records) <= MAX_FIXTURE_ENTRIES:
        raise ValueError('invalid_fixture_log')
    rows = []
    for recording, seal in records:
        log = recording['log']
        if not re.fullmatch('[a-f0-9]{64}', seal):
            raise ValueError('invalid_fixture_seal')
        rows.append({**log['entries'][0], SCOPE_FIELD: log[SCOPE_FIELD],
                     FIXTURE_SCOPE_FIELD: log[FIXTURE_SCOPE_FIELD], _LOG_SEAL: seal})
    return {'log': {'version': log['version'], 'creator': log['creator'],
                    'comment': _LOG_COMMENT, 'entries': rows}}


def fixture_proofs(records):
    return [[sample['log'][FIXTURE_SCOPE_FIELD], recording_digest(sample), seal] for sample, seal in records]


# Only the authenticated Desktop archive reader can turn a local file into
# this process's opaque reference. The scoped fetch token alone cannot.
_JOURNAL_KEY = os.urandom(32)


def journal_ids(proofs):
    """A reference for each exact prefix, including all entries and their seals."""
    chain = hmac.new(_JOURNAL_KEY, digestmod='sha256')
    ids = []
    for proof in proofs:
        chain.update(json.dumps(proof, separators=(',', ':')).encode('ascii'))
        ids.append(chain.hexdigest())
    return tuple(ids)


def journal_selection(journal_id, entry):
    return hmac.digest(_JOURNAL_KEY, f'row:{entry}:{journal_id}'.encode('ascii'), 'sha256').hex()


def unpack_fixture_log(document, *, approved_sha256=None, read_only=False):
    """Verify against a supplied pin for review, or recover rows for Desktop authentication."""
    log = document['log']
    rows = log['entries']
    if (set(document) != {'log'} or set(log) != {'version', 'creator', 'comment', 'entries'}
            or log['comment'] != _LOG_COMMENT or type(rows) is not list
            or not 1 <= len(rows) <= MAX_FIXTURE_ENTRIES
            or not read_only and approved_sha256 is None and len(rows) == MAX_FIXTURE_ENTRIES):
        raise ValueError('invalid_fixture_log')
    records = []
    for row in rows:
        if type(row) is not dict:
            raise ValueError('invalid_fixture_entry')
        item = row.copy()
        scope, fixture, seal = item.pop(SCOPE_FIELD), item.pop(FIXTURE_SCOPE_FIELD), item.pop(_LOG_SEAL)
        if not re.fullmatch('[a-f0-9]{64}', seal):
            raise ValueError('invalid_fixture_seal')
        sample = {'log': {'version': log['version'], 'creator': log['creator'],
                          'comment': _FIXTURE_COMMENT, SCOPE_FIELD: scope,
                          FIXTURE_SCOPE_FIELD: fixture, 'entries': [item]}}
        # Append and repeat can involve earlier pins. Only Desktop's seal can
        # authenticate those rows. Read-only review requires an independent pin.
        text = item['response']['content']['text']
        if type(text) is not str:
            raise ValueError('invalid_fixture_body')
        digest = approved_sha256 if approved_sha256 is not None else hashlib.sha256(text.encode('ascii')).hexdigest()
        check_layout(sample, fixture_sha256=digest)
        records.append((sample, seal))
    return records
