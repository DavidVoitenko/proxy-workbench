"""Compare private dated owner HAR series or pinned JSON journals offline."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import hmac
import json
import re
from statistics import median
from threading import Lock

import httpx

from .regions import har_report_compare
from . import owner_fetch_har as har
from proxy_workbench.base.route_policy import unique_fields


def limit(value, maximum):
    if value is None:
        return Fraction(0)
    if not re.fullmatch(r'[0-9]{1,16}(?:\.[0-9]{1,3})?', value):
        raise ValueError
    number = Fraction(value)
    if number > maximum:
        raise ValueError
    return number


def review_monitor(document):
    """Rebuild and validate each diagnostic, including shared HAR metadata."""
    log = document['log']
    rows = log['entries']
    if (set(document) != {'log'} or log['comment'] != har.MONITOR_COMMENT or type(rows) is not list
            or not 1 <= len(rows) <= har.MAX_TIMELINE_ENTRIES):
        raise ValueError
    samples = []
    for row in rows:
        sample = dict(log=dict(log, comment=har.DIAGNOSTIC_COMMENT, entries=[row]))
        har_report_compare.analyze(sample, 'journal', {'owner.invalid'})
        samples.append(sample)
    return har.review_failures(samples)


def fixture_samples(document, pin):
    """Require one approved body and request scope throughout the entire export."""
    if type(pin) is not str or not re.fullmatch('[a-f0-9]{64}', pin):
        raise ValueError('invalid_fixture_pin')
    records = har.unpack_fixture_log(document, approved_sha256=pin)
    expected = None
    seals = set()
    samples = []
    for sample, seal in records:
        har_report_compare.analyze(sample, 'journal', {'owner.invalid'})
        log = sample['log']
        scope = log[har.SCOPE_FIELD], log[har.FIXTURE_SCOPE_FIELD], log['entries'][0]['request']['headers']
        if seal in seals or expected is not None and scope != expected:
            raise ValueError('inconsistent_fixture_log')
        expected = scope
        seals.add(seal)
        samples.append(sample)
    return samples


def parse_fixture(raw, pin, *, offline):
    """Use the same strict decoder for CLI files and Desktop selections."""
    if type(pin) is not str or not re.fullmatch('[a-f0-9]{64}', pin):
        raise ValueError('invalid_fixture_pin')
    document = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
    if offline and har.SCOPE_FIELD not in document['log']:
        return fixture_samples(document, pin)
    if len(raw) > har.MAX_HAR_BYTES or har.FIXTURE_SCOPE_FIELD not in document['log']:
        raise ValueError
    har.check_layout(document, fixture_sha256=pin)
    har_report_compare.analyze(document, 'recording', {'owner.invalid'})
    return document


def compare_fixture_logs(before, after, *, first=0, second=0):
    # All rows in each validated log have the same request headers and exact
    # pinned bytes. Compare the fields once and include every timing.
    if set(map(har.recording_digest, before)).intersection(map(har.recording_digest, after)):
        raise ValueError('overlapping_fixture_logs')
    report = har.compare_fixtures(before[first], after[second])
    report['kind'] = 'owner_fixture_log_compare'
    for name, samples in (('before', before), ('after', after)):
        stats, _, _, _ = _summary([sample['log']['entries'][0] for sample in samples])
        report[name] = {key: stats[key] for key in ('samples', 'median_ms', 'p95_ms')}
    return report


def _load(paths, read):
    if not 1 <= len(paths) <= har.MAX_TIMELINE_ENTRIES:
        raise ValueError
    size = har.MAX_HAR_BYTES * (har.MAX_TIMELINE_ENTRIES if len(paths) == 1 else 1)
    scope = None
    seen = set()
    rows = []
    for path in paths:
        raw = read(path, size)
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        log = doc['log']
        if log['comment'] == har.MONITOR_COMMENT:
            if len(paths) != 1:
                raise ValueError
            review_monitor(doc)
            return log[har.SCOPE_FIELD], False, log['entries']
        timeline = log['comment'] == har.TIMELINE_COMMENT
        if timeline:
            if len(paths) != 1:
                raise ValueError
        elif log['comment'] != har.DIAGNOSTIC_COMMENT or len(raw) > har.MAX_HAR_BYTES:
            raise ValueError
        # Checks the full recorder layout, status, result, sizes and scope for every row.
        har_report_compare.analyze(doc, 'series', {'owner.invalid'})
        if scope is not None and log[har.SCOPE_FIELD] != scope:
            raise ValueError
        scope = log[har.SCOPE_FIELD]
        if not timeline:
            digest = har.recording_digest(doc)
            if digest in seen or rows and log['entries'][0]['_observedAt'] < rows[-1]['_observedAt']:
                raise ValueError
            seen.add(digest)
        rows.extend(log['entries'])
    return scope, timeline, rows


def _summary(rows):
    failures = defaultdict(list)
    times = []
    for index, row in enumerate(rows, 1):
        if row['_result'] == 'success':
            # Decimal milliseconds and even-sample midpoints must compare exactly at a CI limit.
            times.append(Fraction(str(row['time'])))
        else:
            info = har.diagnosis(row)
            key = info['source'], row['response']['status'], row['_result'], info['diagnosis']
            failures[key].append(index)
    times.sort()
    n = len(times)
    rate = Fraction(100 * n, len(rows))
    middle = median(times) if n else None
    summary = dict(samples=len(rows), successes=n, failures=len(rows) - n, success_pct=round(float(rate), 4),
                   median_ms=float(middle) if n else None, p95_ms=float(times[(95 * n - 1) // 100]) if n else None)
    return summary, failures, rate, middle


def compare(before, after, read, max_drop, max_rise):
    return _compare(_load(before, read), _load(after, read), max_drop, max_rise)


def _compare(before, after, max_drop, max_rise):
    scope, timeline, left = before
    other, later_timeline, right = after
    stamp = 'startedDateTime' if timeline else '_observedAt'
    if scope != other or timeline != later_timeline or left[-1][stamp] >= right[0][stamp]:
        raise ValueError

    first, old, old_rate, old_median = _summary(left)
    last, new, new_rate, new_median = _summary(right)
    types = []
    for key in sorted(old.keys() | new.keys()):
        source, status, result, diagnosis = key
        earlier, later = old.get(key, []), new.get(key, [])
        types.append(dict(source=source, status=status, result=result, diagnosis=diagnosis,
                          before_entries=earlier, after_entries=later,
                          delta_pp=round(100 * (len(later) / len(right) - len(earlier) / len(left)), 4)))

    change = new_rate - old_rate
    reasons = []
    if change < -max_drop:
        reasons.append('success_rate_drop')
    delta = None
    if old_median is None or new_median is None:
        reasons.append('no_success_timing_pair')
    else:
        delta = new_median - old_median
        if delta > max_rise:
            reasons.append('median_time_rise')
    return dict(schema=1, kind='owner_series_compare', mode='timeline' if timeline else 'diagnostics',
                before=first, after=last, success_delta_pp=round(float(change), 4),
                median_delta_ms=float(delta) if delta is not None else None, failure_types=types,
                max_success_drop_pp=float(max_drop), max_median_rise_ms=float(max_rise),
                review_required=bool(reasons), review_reasons=reasons)


def _uploaded(text, maximum):
    # Browser selections are content only. Never interpret a string as a path.
    if type(text) is not str or not 0 < len(text) <= maximum:
        raise ValueError
    raw = text.encode('utf-8')
    if len(raw) > maximum:
        raise ValueError
    return raw


def _observations(rows):
    return [dict(source=har.diagnosis(row)['source'], status=row['response']['status'],
                 result=row['_result'], time_ms=row['time']) for row in rows]


def _fixture_selection(item):
    if type(item) is not dict or set(item) != {'har', 'sha256', 'entry'}:
        raise ValueError
    raw = _uploaded(item['har'], har.MAX_HAR_BYTES * har.MAX_FIXTURE_ENTRIES)
    data = parse_fixture(raw, item['sha256'], offline=True)
    journal = type(data) is list
    samples = data if journal else [data]
    entry = item['entry']
    if type(entry) is not int or not 1 <= entry <= len(samples):
        raise ValueError
    return journal, samples, entry - 1


def _desktop_fixtures(payload):
    journal, before, first = _fixture_selection(payload['before'])
    other, after, second = _fixture_selection(payload['after'])
    if journal != other:
        raise ValueError
    if journal:
        report = compare_fixture_logs(before, after, first=first, second=second)
    else:
        report = har.compare_fixtures(before[0], after[0])
    for side, samples, index in (('before', before, first), ('after', after, second)):
        row = samples[index]['log']['entries'][0]
        report.setdefault(side, {}).update(entry=index + 1, time_ms=row['time'])
    return report


def _journal_reference(text, entry):
    # No network access. Preserve the original text for duplicate-key checks.
    raw = _uploaded(text, har.MAX_HAR_BYTES * har.MAX_FIXTURE_ENTRIES)
    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
    records = har.unpack_fixture_log(doc, read_only=True)
    for sample, _ in records:
        har_report_compare.analyze(sample, 'journal', {'owner.invalid'})
    if type(entry) is not int or not 1 <= entry <= len(records):
        raise ValueError
    journal_id = har.journal_ids(har.fixture_proofs(records))[-1]
    return dict(journal=har.journal_selection(journal_id, entry))


def _pinned_document(raw, digest, maximum=har.MAX_HAR_BYTES):
    if (not 0 < len(raw) <= maximum or type(digest) is not str or not re.fullmatch('[a-f0-9]{64}', digest)
            or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), digest)):
        raise ValueError('invalid_exchange_digest')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)


def review_exchange(raw, digest, pin, *, plain):
    """Verify original file bytes and approved body separately for CLI and Desktop."""
    if type(pin) is not str or not re.fullmatch('[a-f0-9]{64}', pin):
        raise ValueError('invalid_exchange_digest')
    document = _pinned_document(raw, digest)
    har.check_layout(document, fixture_sha256=pin, text_role='primary' if plain else None, exchange=True)
    har_report_compare.analyze(document, 'recording', {'owner.invalid'})
    item, = document['log']['entries']
    response = item['response']
    report = dict(kind='owner_exchange', result=item['_result'], status=response['status'],
                  received_bytes=response['_receivedBytes'], time_ms=item['time'], **har.response_sizes(response),
                  request=item['request'], response=response, timings=item['timings'],
                  route=item['_workbenchRoute'], redaction=item['_workbenchRedaction'])
    return document['log'][har.SCOPE_FIELD], report


def _exchange_selection(item):
    if type(item) is not dict or set(item) not in (
            {'har', 'har_sha256', 'fixture_sha256'}, {'har', 'har_sha256', 'text_sha256'}):
        raise ValueError
    plain = 'text_sha256' in item
    return review_exchange(_uploaded(item['har'], har.MAX_HAR_BYTES), item['har_sha256'],
                           item['text_sha256' if plain else 'fixture_sha256'], plain=plain)


def review_exchange_series(items, *, diagnostics=False):
    """Check every original and body before returning any numbered report."""
    if type(items) is not list or not 2 <= len(items) <= har.MAX_FIXTURE_ENTRIES:
        raise ValueError
    reports = []
    seen = set()
    samples = []
    for item in items:
        if diagnostics and set(item) == {'diagnostic', 'har_sha256'}:
            doc = _pinned_document(item['diagnostic'], item['har_sha256'])
            if doc['log']['comment'] != har.DIAGNOSTIC_COMMENT:
                raise ValueError
            # analyze also checks the exact single-record diagnostic layout.
            har_report_compare.analyze(doc, 'recording', {'owner.invalid'})
            row, = doc['log']['entries']
            samples.append(doc)
            reports.append({'status': row['response']['status'], 'result': row['_result'],
                            'source': har.diagnosis(row)['source']})
            continue
        scope, report = _exchange_selection(item)
        # Whitespace or object key order must not give a duplicate another number.
        identity = har.recording_digest([scope, report])
        if identity in seen:
            raise ValueError
        seen.add(identity)
        reports.append(report)
    if samples:
        har.review_failures(samples)  # Check the dated subsequence for scope, order and duplicates.
    return reports


REPLAY_URL = 'https://replay.invalid/'


@dataclass(frozen=True, repr=False)
class _Reply:
    """Keep only the verified values needed by the mock, detached from the private HAR."""
    status: int
    result: str
    body: bytes = b''
    media: str | None = None
    language: str | None = None
    source: str = 'service'

    @property
    def error(self):
        if self.source == 'proxy':
            return httpx.ProxyError
        if self.result == 'timeout':
            return httpx.ReadTimeout
        if self.result in har.TRANSFER_ERRORS:
            return httpx.ReadError
        return None


def _reply(report):
    if 'source' in report:
        return _Reply(**report)
    content = report['response']['content']
    return _Reply(report['status'], report['result'], content['text'].encode('ascii'),
                  content['mimeType'], report['request']['headers'][1]['value'])


def _replay_transport(report):
    """One-use mock shared by CLI and Desktop after strict exchange validation."""
    return _series_transport((_reply(report),))


def _series_transport(replies):
    lock = Lock()
    pending = deque(replies)

    def respond(request):
        with lock:
            if not pending:
                raise ValueError('offline replay already used')
            reply = pending.popleft()
            headers = request.headers
            allowed = {'host', 'accept', 'accept-language', 'accept-encoding', 'connection', 'user-agent'}
            if (request.method != 'GET' or str(request.url) != REPLAY_URL or request.content
                    or set(headers) - allowed or headers.get_list('host') != ['replay.invalid']
                    or headers.get_list('accept') not in ([], ['*/*'], [reply.media])
                    or headers.get_list('accept-language') not in ([], [reply.language])):
                # A rejected request must not let a caller skip to a later response.
                pending.clear()
                raise ValueError('expected one credential-free GET to the offline replay URL')
        # Construct a fresh response without carrying the original request,
        # recording permission or route metadata into the application.
        if reply.error:
            raise reply.error('recorded offline failure', request=request)
        fields = {'Content-Length': str(len(reply.body)), 'Cache-Control': 'no-store'}
        if reply.media:
            fields['Content-Type'] = reply.media
        return httpx.Response(reply.status, headers=fields, stream=httpx.ByteStream(reply.body))

    return httpx.MockTransport(respond)


def _transition(previous, current):
    if previous is None:
        return 'initial', []
    fields = [name for name in ('source', 'status', 'result', 'body')
              if getattr(previous, name) != getattr(current, name)]
    if previous.error is None and current.error is not None:
        return 'missing', fields
    if previous.result != 'success' and current.result == 'success':
        return 'recovered', fields
    if previous.result == 'success' and current.result != 'success':
        return 'failed', fields
    return ('changed' if fields else 'unchanged'), fields


def _replay_all(replies):
    """Run the verified snapshots with the application mock. Never return private HAR fields."""
    rows = []
    previous = None
    with httpx.Client(transport=_series_transport(replies), trust_env=False) as client:
        for number, reply in enumerate(replies, 1):
            try:
                response = client.get(REPLAY_URL)
            except httpx.TransportError as exc:
                if type(exc) is not reply.error:
                    raise
            else:
                if (reply.error or response.status_code != reply.status or response.content != reply.body
                        or response.headers.get('content-type') != reply.media):
                    raise ValueError('offline response mismatch')
            change, fields = _transition(previous, reply)
            rows.append({'entry': number, 'status': reply.status, 'source': reply.source, 'result': reply.result,
                         'delivered': reply.error is None, 'bytes': len(reply.body) if reply.media else None,
                         'change': change, 'fields': fields})
            previous = reply
    return {'schema': 1, 'kind': 'offline_series_replay', 'entries': rows}


def replay_once(transport: httpx.MockTransport):
    if type(transport) is not httpx.MockTransport:
        raise ValueError('offline transport required')
    with httpx.Client(transport=transport, trust_env=False) as client:
        return client.get(REPLAY_URL)


def _verify_selection(items, target, digest):
    # Fixed-width validated hashes bind confirmation to every original, in order.
    selection = ''.join(item['har_sha256'] for item in items) + ':' + str(target)
    if digest != hashlib.sha256(selection.encode('ascii')).hexdigest():
        raise ValueError


def _desktop_series(items):
    if type(items) is not list or not 2 <= len(items) <= har.MAX_FIXTURE_ENTRIES:
        raise ValueError
    # The CLI supplies the original diagnostic bytes. Desktop accepts UTF-8 content only.
    originals = [dict(item, diagnostic=_uploaded(item['diagnostic'], har.MAX_HAR_BYTES))
                 if type(item) is dict and 'diagnostic' in item else item for item in items]
    return review_exchange_series(originals, diagnostics=True)


def _desktop_manifest(payload):
    """Check the exact UTF-8 manifest and ordered selection without opening any paths or replaying."""
    if set(payload) != {'mode', 'series', 'names', 'manifest', 'manifest_sha256'}:
        raise ValueError
    limit = 12 * 1024
    digest = payload['manifest_sha256']
    document = _pinned_document(_uploaded(payload['manifest'], limit), digest, limit)
    names, items = payload['names'], payload['series']
    if (type(document) is not dict or type(document.get('schema')) is not int
            or type(items) is not list or type(names) is not list
            or not 2 <= len(names) == len(items) <= har.MAX_FIXTURE_ENTRIES
            or any(type(name) is not str or not re.fullmatch('[a-f0-9]{64}', name) for name in names)
            or len(set(names)) != len(names)):
        raise ValueError
    # Rebuild the CLI schema from the independent file selection. The browser
    # hashes exact basenames locally. No name or path is needed here.
    entries = []
    for name, item in zip(names, items):
        if 'diagnostic' in item:
            fmt, pin = 'diagnostic', '-'
        elif 'text_sha256' in item:
            fmt, pin = 'text', item['text_sha256']
        else:
            fmt, pin = 'json', item['fixture_sha256']
        entries.append(dict(name_sha256=name, har_sha256=item['har_sha256'], format=fmt, body_sha256=pin))
    if document != dict(schema=1, kind='owner_replay_manifest', entries=entries):
        raise ValueError
    _desktop_series(items)
    return dict(kind=document['kind'], entries=len(entries), manifest_sha256=digest)


def _desktop_replay_all(payload):
    if (set(payload) != {'mode', 'series', 'selection_sha256', 'confirm_replay'}
            or payload['confirm_replay'] is not True):
        raise ValueError
    reports = _desktop_series(payload['series'])
    _verify_selection(payload['series'], 'all', payload['selection_sha256'])
    return _replay_all(tuple(_reply(report) for report in reports))


def desktop_replay(payload):
    """Accept content only. A replay never opens a file or contacts the recorded endpoint."""
    if (type(payload) is not dict or payload.get('mode') != 'replay'
            or payload.get('confirm_replay') is not True):
        raise ValueError
    if set(payload) == {'mode', 'before', 'confirm_replay'}:
        _, report = _exchange_selection(payload['before'])
    elif set(payload) == {'mode', 'series', 'entry', 'selection_sha256', 'confirm_replay'}:
        items, entry = payload['series'], payload['entry']
        reports = review_exchange_series(items)
        if type(entry) is not int or not 1 <= entry <= len(reports):
            raise ValueError
        _verify_selection(items, entry, payload['selection_sha256'])
        report = reports[entry - 1]
    else:
        raise ValueError
    return replay_once(_replay_transport(report))


def _desktop_exchange(payload):
    scope, before = _exchange_selection(payload['before'])
    result = dict(kind='owner_exchange_review', before=before)
    if 'after' in payload:
        other, after = _exchange_selection(payload['after'])
        result.update(after=after, same_scope=scope == other)
    return result


def desktop(payload):
    """Inspect a saved series or compare two, without the live fetch service."""
    if type(payload) is dict and payload.get('mode') == 'verify_manifest':
        return _desktop_manifest(payload)
    if type(payload) is dict and payload.get('mode') == 'replay_all':
        return _desktop_replay_all(payload)
    if type(payload) is dict and set(payload) == {'mode', 'series'} and payload['mode'] == 'exchange':
        return dict(kind='owner_exchange_series', entries=review_exchange_series(payload['series']))
    if (type(payload) is dict and payload.get('mode') == 'exchange'
            and set(payload) in ({'mode', 'before'}, {'mode', 'before', 'after'})):
        return _desktop_exchange(payload)
    if type(payload) is dict and set(payload) == {'mode', 'har', 'entry'} and payload['mode'] == 'journal_reference':
        return _journal_reference(payload['har'], payload['entry'])
    if type(payload) is dict and set(payload) == {'mode', 'before', 'after'} and payload['mode'] == 'fixtures':
        return _desktop_fixtures(payload)
    if (type(payload) is not dict or set(payload) not in ({'before'}, {'before', 'after'})
            or any(type(items) is not list for items in payload.values())):
        raise ValueError
    before = _load(payload['before'], _uploaded)
    if 'after' in payload:
        after = _load(payload['after'], _uploaded)
        report = _compare(before, after, 0, 0)
        report['after_entries'] = _observations(after[2])
    else:
        report = dict(schema=1, kind='owner_series_review', mode='timeline' if before[1] else 'diagnostics',
                      before=_summary(before[2])[0])
    report['before_entries'] = _observations(before[2])
    return report
