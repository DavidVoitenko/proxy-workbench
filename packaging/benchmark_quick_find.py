"""Time local queue selection on synthetic collections, without jobs or network."""
from pathlib import Path
import sqlite3
from statistics import median
import sys
import tempfile
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.support.offline_guard import offline_network


def populate(conn):
    groups = [db.create_collection(conn, f'Local {i}', collection_id=f'group-{i}') for i in range(13)]
    records = []
    for i in range(120_000):
        pos, group = divmod(i, 12)
        scheme = ('http' if pos % 100 < 80 else 'https' if pos % 100 < 90 else
                  'socks5' if pos % 100 < 95 else 'socks5h')
        address = f'{scheme}://192.0.2.{1 + i // 60000}:{5000 + i % 60000}'
        country = 'JP' if pos % 997 == 0 else 'DE' if pos % 2 == 0 else 'NL'
        records.append((db.endpoint_id(address), address, groups[group], country))
    with conn:
        conn.execute('BEGIN')
        conn.executemany('INSERT INTO endpoints(id,canonical) VALUES (?,?)',
                         ((ep, address) for ep, address, _, _ in records))
        conn.executemany("INSERT INTO membership(collection_id,endpoint_id,origin) VALUES (?,?,'import')",
                         ((group, ep) for ep, _, group, _ in records))
        conn.executemany("INSERT INTO membership(collection_id,endpoint_id,origin) VALUES (?,?,'manual')",
                         ((groups[-1], ep) for ep, _, _, _ in records))
        conn.executemany('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)',
                         ((address, country) for _, address, _, country in records))
        db.ensure_observation_lookup(conn)
    return groups


def measure(conn, group, protocol, country, cap):
    times = [[], []]
    expected = None
    for pair in range(7):
        for index in (pair % 2, 1 - pair % 2):
            # Disable only the sparse path for the control. Dense queries
            # follow the same route in both runs, giving a noise reference.
            width = quick_find._sparse_width if index else lambda *_: 0
            with patch.object(quick_find, '_sparse_width', width):
                started = perf_counter()
                size, items, selected = quick_find._selection(
                    conn, group, protocol, [country] if country else (), None, owned_only=True, max_items=cap)
                elapsed = (perf_counter() - started) * 1000
            result = size, items, list(selected.items())
            if expected is not None and expected != result:
                raise RuntimeError(f'Selection mismatch in {group} {protocol} {country}')
            expected = result
            if pair:
                times[index].append(elapsed)
    print(group, protocol, country or '*', cap, size, len(items), *(f'{median(t):.2f}' for t in times), flush=True)


def main():
    with offline_network() as problems, tempfile.TemporaryDirectory() as home, proxytool.Workbench(Path(home)) as wb:
        groups = populate(wb.conn)
        print('SQLite', sqlite3.sqlite_version)
        print('collection protocol country cap position selected control_ms current_ms')
        with wb.conn:
            wb.conn.execute('BEGIN')
            for index, protocol, country, cap in (
                (0, 'socks5', 'DE', 100), (5, 'https', 'NL', 10), (11, 'http', 'DE', 100),
                (5, 'all', 'JP', 100), (0, 'socks4', '', 100), (11, 'all', '', 100),
                (12, 'http', 'DE', 100), (12, 'socks5', 'DE', 100),
            ):
                measure(wb.conn, groups[index], protocol, country, cap)
    if problems:
        raise RuntimeError('Unexpected network request')


if __name__ == '__main__':
    main()
