"""In-memory traffic counters for one gateway listener."""
from collections import deque
import ipaddress
import re
import threading
import time

from proxy_workbench.base.i18n import tr
from proxy_workbench.base.traffic_budget import TrafficLimit


def _counters():
    return dict(requests=0, errors=0, bytes_up=0, bytes_down=0)


# Quality windows: a fixed ring of short buckets, so memory never grows.
QUALITY_STEP = 10
QUALITY_SLOTS = 360
QUALITY_WINDOWS = (('last_5m', 300), ('last_60m', 3600))
QUALITY_FIELDS = ('ok', 'destination', 'connection', 'unknown', 'empty', 'stopped', 'failed_attempts')
QUALITY_MIN_SAMPLE = 5
QUALITY_GOOD = 0.95
QUALITY_DEGRADED = 0.8
# Wall and monotonic time may disagree by this much between two observations
# before the windows are treated as broken (clock step, sleep, suspension).
CLOCK_TOLERANCE = 10
_STATUS_LINE = re.compile(rb'HTTP/1\.[01] ([1-9][0-9]{2})(?:[ \r]|$)')
_PREFIX = 'proxy_workbench_gateway_'
CLIENT_PROTOCOLS = ('http', 'connect', 'socks5')
TARGET_KINDS = ('hostname', 'ipv4', 'ipv6')


def classify_target_host(host):
    """Classify the validated relay host without looking it up or storing it."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return 'hostname'
    return 'ipv4' if address.version == 4 else 'ipv6'


def _target_totals(counts):
    return {kind: sum(row[kind] for row in counts.values()) for kind in TARGET_KINDS}


def _dns_diagnostics_summary(counts):
    by_protocol = {
        protocol: dict(row, ip_literal=row['ipv4'] + row['ipv6'], total=sum(row.values()))
        for protocol, row in counts.items()
    }
    totals = _target_totals(counts)
    observed = sum(totals.values())
    ip_literal = totals['ipv4'] + totals['ipv6']
    status = 'hostnames_only' if observed else 'no_data'
    advice = advice_code = None
    if ip_literal:
        status = 'ip_literals_observed'
        advice_code = 'check_client_dns_or_socks5h'
        advice = tr(
            'Клиент передал готовый IP. Это не доказывает утечку DNS. Проверьте настройки DNS '
            'клиента. Для разрешения имён через SOCKS5 используйте socks5h.',
            'The client supplied an IP address. This alone does not prove a DNS leak. '
            'Check client DNS settings. For DNS resolution via SOCKS5, use socks5h.',
        )
    return dict(
        **totals, observed=observed, ip_literal=ip_literal,
        ip_literal_ratio=round(ip_literal / observed, 4) if observed else None,
        by_protocol=by_protocol, status=status, leak_confirmed=False,
        advice_code=advice_code, advice=advice,
    )


def openmetrics_requested(accept):
    """Keep the original Prometheus response unless the peer requests OpenMetrics 1.0."""
    offered = {}
    for option in accept.lower().split(b','):
        media, *parts = (part.strip() for part in option.split(b';'))
        if media not in (b'application/openmetrics-text', b'text/plain'):
            continue
        params = {}
        for part in parts:
            key, _, value = part.partition(b'=')
            params[key.strip()] = value.strip().strip(b'"')
        version = b'1.0.0' if media == b'application/openmetrics-text' else b'0.0.4'
        if params.get(b'version', version) != version:
            continue
        try:
            weight = float(params.get(b'q', b'1'))
        except ValueError:
            continue
        if 0 < weight <= 1:
            offered[media] = max(weight, offered.get(media, 0))
    return offered.get(b'application/openmetrics-text', 0) > 0 and (
        offered[b'application/openmetrics-text'] >= offered.get(b'text/plain', 0))


def _quality_verdict(row, complete):
    """Judge the exit path. A target's own refusal proves the path worked."""
    judged = row['ok'] + row['destination'] + row['connection'] + row['unknown']
    delivered = row['ok'] + row['destination']
    result = dict(judged=judged,
                  success_rate=round(row['ok'] / judged, 4) if judged else None,
                  path_rate=round(delivered / judged, 4) if judged else None)
    if not judged:
        status = 'no_data'
    elif judged < QUALITY_MIN_SAMPLE:
        status = 'insufficient'
    elif delivered >= QUALITY_GOOD * judged:
        # Never call a window good when part of it was not observed.
        status = 'good' if complete else 'partial'
    elif delivered >= QUALITY_DEGRADED * judged:
        status = 'degraded'
    else:
        status = 'poor'
    result['status'] = status
    return result


class GatewayStats:
    """Keep lifetime totals and fixed rings of minute and hour buckets."""

    def __init__(self, *, private=False, clock=time.time, proxy_limit=2048, monotonic=None):
        self.private = private
        self._clock = clock
        # An injected wall clock without its own monotonic partner is trusted
        # as is; use the high-resolution monotonic timer for real setup times.
        if monotonic is None:
            monotonic = time.perf_counter if clock is time.time else clock
        self._monotonic = monotonic
        self._quality = [None] * QUALITY_SLOTS
        self._quality_since = clock()
        self._clock_marks = (self._quality_since, monotonic())
        self._clock_resets = 0
        self._proxy_limit = proxy_limit
        self._lock = threading.Lock()
        self._total = _counters()
        self._filtered_http_requests = 0
        self._target_kinds = {protocol: dict.fromkeys(TARGET_KINDS, 0) for protocol in CLIENT_PROTOCOLS}
        self._completed = self._failed_bytes = 0
        self._windows = ((60, [None] * 60), (3600, [None] * 24))
        self._proxies = {}
        self._recent = deque(maxlen=200)

    def _row(self, proxy):
        if self.private or not proxy:
            return None
        # A table key must be just a credential-free endpoint. Never store
        # a malformed address or any userinfo, path, query or fragment.
        if (len(proxy) > 320 or not re.fullmatch(
                r'(?:https?|socks4a?|socks5h?)://(?:[a-zA-Z0-9._-]+|\[[0-9a-fA-F:.]+\]):[0-9]{1,5}', proxy)):
            proxy = 'other'
        if proxy not in self._proxies and len(self._proxies) >= self._proxy_limit:
            proxy = 'other'
        if proxy not in self._proxies:
            self._proxies[proxy] = _counters()
        return self._proxies[proxy]

    def _add(self, now, field, count, row):
        self._total[field] += count
        if row is not None:
            row[field] += count
        for width, ring in self._windows:
            tick = int(now) // width
            index = tick % len(ring)
            bucket = ring[index]
            if bucket is None or bucket['at'] != tick * width:
                bucket = ring[index] = dict(at=tick * width, **_counters())
            bucket[field] += count

    def _checked_now(self):
        """Current wall time; drop quality windows the clocks cannot vouch for.

        A wall clock that steps, or a computer that slept, would make old
        buckets look recent or hide them.  Both kinds of evidence go together,
        so a reset can only lose data, never bias it towards success.
        """
        now, mono = self._clock(), self._monotonic()
        wall_before, mono_before = self._clock_marks
        self._clock_marks = (now, mono)
        if (abs((now - wall_before) - (mono - mono_before)) > CLOCK_TOLERANCE
                or now < wall_before - CLOCK_TOLERANCE):
            self._quality = [None] * QUALITY_SLOTS
            self._quality_since = now
            self._clock_resets += 1
        return now

    def _quality_bucket(self):
        now = self._checked_now()
        tick = int(now) // QUALITY_STEP
        index = tick % QUALITY_SLOTS
        bucket = self._quality[index]
        if bucket is None or bucket['at'] != tick * QUALITY_STEP:
            bucket = self._quality[index] = dict.fromkeys(QUALITY_FIELDS, 0)
            bucket['at'] = tick * QUALITY_STEP
            bucket['setup_seconds'] = bucket['setups'] = 0
        return bucket

    def _count_quality(self, field):
        self._quality_bucket()[field] += 1

    def _quality_report(self, *, setup=False):
        now = self._checked_now()
        since = self._quality_since
        current = int(now) // QUALITY_STEP
        report = dict(resolution_seconds=QUALITY_STEP, since=int(since), clock_resets=self._clock_resets)
        for name, width in QUALITY_WINDOWS:
            row = dict.fromkeys(QUALITY_FIELDS + (('setup_seconds', 'setups') if setup else ()), 0)
            for tick in range(current - width // QUALITY_STEP + 1, current + 1):
                bucket = self._quality[tick % QUALITY_SLOTS]
                if bucket is not None and bucket['at'] == tick * QUALITY_STEP:
                    for field in row:
                        row[field] += bucket[field]
            complete = now - since >= width
            report[name] = dict(seconds=width, complete=complete, **row, **_quality_verdict(row, complete))
        return report

    def begin(self, kind, proxy=None):
        """One client request, regardless of retries or competing upstreams."""
        with self._lock:
            row = self._row(proxy)
            self._add(self._checked_now(), 'requests', 1, row)
            return Exchange(self, 'forward' if kind == 'forward' else 'tunnel', row, reached=bool(proxy))

    def failed_attempt(self, proxy):
        """An unsuccessful dial affects only that upstream's row."""
        with self._lock:
            row = self._row(proxy)
            if row is not None:
                row['requests'] += 1
                row['errors'] += 1
            self._count_quality('failed_attempts')

    def clear_recent(self):
        with self._lock:
            self._recent.clear()

    def snapshot(self, *, include_proxies=False, include_privacy=False):
        with self._lock:
            now = int(self._clock())
            windows = []
            for width, ring in self._windows:
                end = now // width + 1
                series = []
                for tick in range(end - len(ring), end):
                    bucket = ring[tick % len(ring)]
                    at = tick * width
                    series.append(dict(bucket) if bucket and bucket['at'] == at else dict(at=at, **_counters()))
                windows.append(series)
            rows = [dict(proxy=key, **row) for key, row in self._proxies.items()] if include_proxies else []
            report = dict(total=dict(self._total), hour=windows[0], day=windows[1], proxies=rows,
                          recent=[dict(entry) for entry in self._recent], quality=self._quality_report())
            if include_privacy:
                report['filtered_http_requests'] = self._filtered_http_requests
                report['dns_diagnostics'] = _dns_diagnostics_summary(self._target_kinds)
            return report

    def target_counts(self):
        """Return just the three totals, without copying traffic windows or history."""
        with self._lock:
            return _target_totals(self._target_kinds)

    def billing_counts(self):
        """One consistent lifetime total, separate from public and time-window metrics."""
        with self._lock:
            self._checked_now()
            return dict(**self._total, failed_bytes=self._failed_bytes,
                        verified=not self._clock_resets and self._completed == self._total['requests'])

    def prometheus(self, pool, *, openmetrics=False, refresh=False):
        """Only aggregate measurements. Refresh and render outside the event loop."""
        if refresh:
            pool.refresh()
        with self._lock:
            totals = dict(self._total)
            inflight = totals['requests'] - self._completed
            window = self._quality_report(setup=True)['last_5m']
        with pool.lock:
            totals.update(connections=pool.stats['connections'], retries=pool.stats['retries'],
                          rejected=pool.stats['rejected'])
            active = sum(pool.active.values())
            sizes = {'busy': len(pool.active)}
            if refresh:
                sizes['matching'] = len(pool.matching(binding=pool.default_binding))
                sizes['available'] = len(pool.available(binding=pool.default_binding))
        group = getattr(pool, 'group', None)
        name = 'private' if self.private else 'pool'
        legacy = ''
        if isinstance(group, dict) and not self.private:
            from .group_metrics import pseudonym
            name = pseudonym(group['id'])
            legacy = f'{{group="{name}"}}'
        scope = f'{{group="{name}"}}'
        recent = f'{{group="{name}",window="5m"}}'
        lines = []

        def metric(field, description, samples, *, counter=False):
            family = _PREFIX + field
            sample = family + '_total' if counter else family
            metadata = family if openmetrics else sample
            lines.extend((f'# HELP {metadata} {description}', f'# TYPE {metadata} {"counter" if counter else "gauge"}'))
            if openmetrics and field.endswith('_seconds'):
                lines.append(f'# UNIT {family} seconds')
            for labels, value in samples:
                lines.append(f'{sample}{labels} {value}')

        for field, description in (
                ('requests', 'Accepted client exchanges including retries as one request.'),
                ('errors', 'Client exchanges ending in error.'),
                ('bytes_up', 'Bytes written upstream.'),
                ('bytes_down', 'Bytes relayed downstream.'),
                ('connections', 'Incoming connections including monitoring clients.'),
                ('retries', 'Additional upstream attempts.'),
                ('rejected', 'Rejected clients.')):
            metric(field, description, [(legacy, totals[field])], counter=True)
        metric('active', 'Reserved upstream slots.', [(legacy, active)])
        metric('inflight', 'Client exchanges still dialing or relaying.', [(scope, inflight)])
        metric('pool_addresses', 'Distinct addresses by state. States can overlap.',
               [(f'{{group="{name}",state="{state}"}}', count) for state, count in sizes.items()])
        metric('judged', 'Finished exchanges excluding stopped and empty sessions.', [(recent, window['judged'])])
        metric('window_complete', 'One after a full observation window.', [(recent, int(window['complete']))])
        metric('setup_observations', 'Upstream selections ending in readiness or failure.', [(recent, window['setups'])])
        if window['judged']:
            ratio = window['ok'] / window['judged']
            metric('success_ratio', 'Fraction of judged exchanges that succeeded.', [(recent, ratio)])
        if window['setups']:
            mean = window['setup_seconds'] / window['setups']
            metric('setup_mean_seconds', 'Mean seconds to upstream readiness or failure, including retries.',
                   [(recent, f'{mean:.9f}')])
        if openmetrics:
            lines.append('# EOF')
        return ('\n'.join(lines) + '\n').encode('ascii')


class Exchange:
    """Per-relay byte counts; no client or destination identity."""

    def __init__(self, stats, kind, row, *, reached=False):
        self.stats = stats
        self.row = row
        self.kind = kind
        self.bytes = dict(bytes_up=0, bytes_down=0)
        # Whether an upstream tunnel was established, and the final HTTP
        # status relayed to the client.  Only the three-digit code is kept.
        self.reached = reached
        # A pre-selected proxy has no observed setup start.
        self._started = None if reached else stats._monotonic()
        self._epoch = stats._clock_resets
        self.status = None
        self.failure_cause = None
        self._scan = kind == 'forward'
        self._filtered = False

    def mark_http_filtered(self):
        """Count a request once, even when both headers and trailers were filtered."""
        with self.stats._lock:
            if self._filtered or self.kind != 'forward':
                return False
            self._filtered = True
            self.stats._filtered_http_requests += 1
            return True

    def _end_setup(self):
        """Count a dial once, at setup time, never at the end of a long tunnel."""
        if self._started is None:
            return
        elapsed = self.stats._monotonic() - self._started
        self._started = None
        bucket = self.stats._quality_bucket()
        if self._epoch == self.stats._clock_resets and elapsed >= 0:
            bucket['setup_seconds'] += elapsed
            bucket['setups'] += 1

    def select(self, proxy):
        """Attribute the winning connection without charging a second request."""
        with self.stats._lock:
            self._end_setup()
            self.reached = True
            self.row = self.stats._row(proxy)
            if self.row is not None:
                self.row['requests'] += 1

    def transfer(self, field, size, data=None):
        with self.stats._lock:
            self.bytes[field] += size
            self.stats._add(self.stats._clock(), field, size, self.row)
            if self._scan and field == 'bytes_down' and data is not None:
                # Response heads are written whole; interim 1xx heads precede
                # the final one.  Anything else ends the scan.
                match = _STATUS_LINE.match(bytes(data[:16]))
                code = int(match.group(1)) if match else None
                if code is None or not 100 <= code < 200 or code == 101:
                    self.status = code
                    self._scan = False

    def cause(self):
        """Who an error points at, only as far as the observed facts allow."""
        if self.failure_cause is not None:
            return self.failure_cause
        if not self.reached:
            return 'connection'      # no exit produced a usable tunnel
        if self.kind == 'forward':
            if self.status is not None and self.status >= 400:
                # 407 is the exit's own refusal; other errors were relayed.
                return 'connection' if self.status == 407 else 'destination'
            return 'unknown'         # hang, reset or a reply the gateway generated
        if self.bytes['bytes_up'] and not self.bytes['bytes_down']:
            return 'connection'      # the client spoke and nothing ever came back
        return 'unknown'

    def finish(self, outcome, *, protocol=None, target_kind=None):
        with self.stats._lock:
            now = self.stats._clock()
            if outcome not in ('ok', 'empty', 'stopped'):
                outcome = 'error'
                self._end_setup()
                self.stats._add(now, 'errors', 1, self.row)
                self.stats._failed_bytes += self.bytes['bytes_up'] + self.bytes['bytes_down']
            elif outcome != 'stopped' and protocol in CLIENT_PROTOCOLS and target_kind in TARGET_KINDS:
                self.stats._target_kinds[protocol][target_kind] += 1
            self.stats._completed += 1
            self.stats._count_quality(self.cause() if outcome == 'error' else outcome)
            self.stats._recent.appendleft(dict(at=now, kind=self.kind, outcome=outcome, **self.bytes))


class CountedWriter:
    """Observe bytes accepted by write(), including HTTP heads and chunk framing."""

    def __init__(self, writer, exchange, field, transfer=None):
        self.writer = writer
        self.exchange = exchange
        self.field = field
        self.transfer = transfer

    def write(self, data):
        if self.transfer is None:
            self.writer.write(data)
            self.exchange.transfer(self.field, len(data), data)
            return
        size = self.transfer.write(self.writer, data)
        self.exchange.transfer(self.field, size, data[:size])
        if self.transfer.stopped:
            raise TrafficLimit

    def __getattr__(self, name):
        return getattr(self.writer, name)
