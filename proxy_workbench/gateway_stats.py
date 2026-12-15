"""In-memory traffic counters for one gateway listener."""
from collections import deque
import re
import threading
import time

from .traffic_budget import TrafficLimit


def _counters():
    return dict(requests=0, errors=0, bytes_up=0, bytes_down=0)


class GatewayStats:
    """Keep lifetime totals and fixed rings of minute and hour buckets."""

    def __init__(self, *, private=False, clock=time.time, proxy_limit=2048):
        self.private = private
        self._clock = clock
        self._proxy_limit = proxy_limit
        self._lock = threading.Lock()
        self._total = _counters()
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

    def begin(self, kind, proxy=None):
        """One client request, regardless of retries or competing upstreams."""
        with self._lock:
            row = self._row(proxy)
            self._add(self._clock(), 'requests', 1, row)
        return Exchange(self, 'forward' if kind == 'forward' else 'tunnel', row)

    def failed_attempt(self, proxy):
        """An unsuccessful dial affects only that upstream's row."""
        with self._lock:
            row = self._row(proxy)
            if row is not None:
                row['requests'] += 1
                row['errors'] += 1

    def clear_recent(self):
        with self._lock:
            self._recent.clear()

    def snapshot(self, *, include_proxies=False):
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
            return dict(total=dict(self._total), hour=windows[0], day=windows[1], proxies=rows,
                        recent=[dict(entry) for entry in self._recent])

    def prometheus(self, pool):
        """Aggregate metrics only. Never use client or upstream labels."""
        with self._lock:
            totals = dict(self._total)
        with pool.lock:
            totals.update(connections=pool.stats['connections'], retries=pool.stats['retries'],
                          rejected=pool.stats['rejected'])
            active = sum(pool.active.values())
        lines = []
        for field, value in totals.items():
            name = 'proxy_workbench_gateway_' + field + '_total'
            lines.extend((f'# TYPE {name} counter', f'{name} {value}'))
        lines.extend(('# TYPE proxy_workbench_gateway_active gauge', f'proxy_workbench_gateway_active {active}'))
        return ('\n'.join(lines) + '\n').encode('ascii')


class Exchange:
    """Per-relay byte counts; no client or destination identity."""

    def __init__(self, stats, kind, row):
        self.stats = stats
        self.row = row
        self.kind = kind
        self.bytes = dict(bytes_up=0, bytes_down=0)

    def select(self, proxy):
        """Attribute the winning connection without charging a second request."""
        with self.stats._lock:
            self.row = self.stats._row(proxy)
            if self.row is not None:
                self.row['requests'] += 1

    def transfer(self, field, size):
        with self.stats._lock:
            self.bytes[field] += size
            self.stats._add(self.stats._clock(), field, size, self.row)

    def finish(self, outcome):
        with self.stats._lock:
            now = self.stats._clock()
            if outcome not in ('ok', 'empty', 'stopped'):
                outcome = 'error'
                self.stats._add(now, 'errors', 1, self.row)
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
            self.exchange.transfer(self.field, len(data))
            return
        size = self.transfer.write(self.writer, data)
        self.exchange.transfer(self.field, size)
        if self.transfer.stopped:
            raise TrafficLimit

    def __getattr__(self, name):
        return getattr(self.writer, name)
