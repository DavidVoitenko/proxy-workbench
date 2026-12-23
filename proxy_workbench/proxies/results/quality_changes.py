"""Compare the latest saved check per endpoint in two adjacent periods."""
from __future__ import annotations

import re

from . import quality


_GROUPS = ('regressed', 'recovered', 'steady_pass', 'steady_fail', 'only_current', 'only_previous')


def _safe_proxy(proxy):
    from ..checks import engine as proxytool

    # Keep userinfo, control characters and arbitrary IPv6 zone labels out
    # of the URL parser. Let the shared normalizer validate host and port.
    return (isinstance(proxy, str)
            and re.fullmatch(r'(?:https?|socks4|socks5h?)://[a-z0-9.\[\]:-]+', proxy)
            and proxytool.normalize_custom(proxy) == proxy)


def _group(previous, current):
    if previous is None:
        return 'only_current'
    if current is None:
        return 'only_previous'
    if previous['passed']:
        return 'steady_pass' if current['passed'] else 'regressed'
    return 'recovered' if current['passed'] else 'steady_fail'


class Changes:
    """Consume validated quality._read observations without retaining verdicts."""

    def __init__(self):
        self._rows = {}
        self.skipped = False

    def observe(self, endpoint, at, passed, row, *, previous=False):
        proxy = row.get('proxy')
        entry = self._rows.get(endpoint)
        if entry is None:
            if not _safe_proxy(proxy):
                self.skipped = True
                return
            entry = self._rows[endpoint] = dict(proxy=proxy, previous=None, current=None)
        elif entry['proxy'] != proxy:
            self.skipped = True
            return
        window = 'previous' if previous else 'current'
        latest = entry[window]
        # _read delivers the newest insertion first when check times tie.
        if latest is not None and latest['at'] >= at:
            return
        latency = row.get('latency_ms')
        entry[window] = dict(at=at, passed=passed,
                             latency_ms=latency if passed and quality._measured(latency) else None,
                             reason=None if passed else quality._failure(row)[1])

    def result(self):
        totals = dict.fromkeys(_GROUPS, 0)
        rows = []
        for entry in sorted(self._rows.values(), key=lambda item: item['proxy']):
            group = _group(entry['previous'], entry['current'])
            totals[group] += 1
            rows.append(dict(group=group, **entry))
        return dict(rows=rows, totals=totals)
