"""Compare repeated group status reads with and without the public country index.

Run from the checkout. The fixture never opens a listener or measures a proxy.
Both variants run the ordinary manager and must produce the same counts.
"""
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.web.api import server as api
from proxy_workbench.gateway import group_ports
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network


def bench(home, count=20_000):
    countries = ('DE', 'GB', 'US', 'FR')
    records = [export_row(f'http://192.0.2.1:{10_000+i}',
                          country=countries[i % 100] if i % 100 < len(countries) else 'ES')
               for i in range(count)]
    exports = home / 'exports'
    exports.mkdir()
    (exports / 'ranked.json').write_text(json.dumps(records), encoding='utf-8')
    (exports / 'status.json').write_text('{}', encoding='utf-8')
    del records
    manager = group_ports.GroupPorts(home)
    original = api._ExportView.by_country

    def timed(indexed):
        def unfiltered(view, rows, countries):
            return rows

        with patch.object(api._ExportView, 'by_country', original if indexed else unfiltered):
            start = time.perf_counter()
            result = manager.status()['groups']
            duration = (time.perf_counter() - start) * 1000
        if [g['available'] for g in result] != [count // 100] * len(countries) or any(g['running'] for g in result):
            raise RuntimeError('Unexpected group counts or listener started')
        return round(duration, 2)

    try:
        # Saving warms the shared export and its index. Only status is timed.
        for index, country in enumerate(countries):
            manager.action(dict(action='save', name='Group ' + country, country=country, port=60_000+index))
        pairs = [(timed(False), timed(True)) for _ in range(3)]
    finally:
        manager.close()
    return dict(records=count, groups=len(countries), matches_per_group=count // 100,
                full_median_ms=statistics.median(pair[0] for pair in pairs),
                indexed_median_ms=statistics.median(pair[1] for pair in pairs))


if __name__ == '__main__':
    with offline_network() as problems, tempfile.TemporaryDirectory() as folder:
        report = bench(Path(folder))
    if problems:
        raise RuntimeError('Unexpected network request')
    print(json.dumps(report))
