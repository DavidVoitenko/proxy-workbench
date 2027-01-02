"""A day in parts: the folder is handed over, every growth is found, and the graph shows all of it."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import runpy
import tempfile
import threading
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
day = runpy.run_path(str(ROOT / 'packaging/soak_day.py'))
IDLE = dict(rss_kib=60000, threads=1, files=4, sockets=1, children=0)
MINUTES = 60


def parts(change=lambda part, minute, row: None, minutes=MINUTES, of=3):
    """A quiet day: 360 checks a minute, 2000 bytes for each of them."""
    result, checks = [], 0
    for number in range(1, of + 1):
        rows = []
        for minute in range(1, minutes + 1):
            done = 360 * minute
            row = dict(IDLE, minute=minute, cpu_seconds=float(minute), database_bytes=2000 * (checks + done), wal_bytes=2 ** 20,
                       journal_bytes=9000,
                       folder_bytes=10 ** 7, checks=done, port_connections=100 * minute, job_ms=500, api_ms=3,
                       page_ms=9, port_ms=4, desktop_ms=20)
            change(number, minute, row)
            rows.append(row)
        head = dict(run='abc', part=number, of=of, minutes=minutes, checks=checks, before=IDLE)
        checks += 360 * minutes
        result.append(dict(head=head, rows=rows, tail=dict(done=True, checks=checks, after=IDLE)))
    return result


class Verdict(unittest.TestCase):
    def only(self, text, change):
        found = day['judge'](parts(change))
        self.assertTrue(found and all(text in row for row in found), found)

    def test_a_quiet_day_passes(self):
        self.assertEqual(day['judge'](parts()), [])
        self.assertEqual(day['judge'](parts(minutes=3)), [])
        self.assertIn(day['PASSED'], day['table'](parts(), []))
        self.assertNotIn(day['PASSED'], day['table'](parts(minutes=3), []), 'three minutes prove no growth')
        self.assertIn('a short trial', day['graph'](parts(minutes=3), []))

    def test_each_growth_inside_a_part_is_named(self):
        steps = dict(rss_kib=600, threads=.2, files=.3, sockets=.3, children=.1)
        for field, step in steps.items():
            with self.subTest(field=field):
                self.only(field, lambda part, minute, row: row.update({field: int(row[field] + step * minute)}))

    def test_a_growth_that_only_the_handed_over_folder_shows(self):
        self.only('at the end of the day', lambda part, minute, row: row.update(rss_kib=60000 + 9000 * part))
        self.only('at the end of the day', lambda part, minute, row: row.update(page_ms=30 * part))

    def test_slower_work_a_costly_history_and_large_journals(self):
        self.only('job_ms', lambda part, minute, row: row.update(job_ms=500 + 40 * minute if part == 2 else 500))
        self.only('journals', lambda part, minute, row: row.update(journal_bytes=3 * 2 ** 20 if minute == 7 else 9000))
        self.only('not merged', lambda part, minute, row: row.update(wal_bytes=2 ** 20 * minute))
        self.only('bytes in the databases', lambda part, minute, row: row.update(database_bytes=row['database_bytes'] * 4))
        self.only('connections through the proxy port', lambda part, minute, row: row.update(port_failed=5 * minute))
        self.only('nothing measured for page_ms', lambda part, minute, row: row.update(page_ms=None if minute < 9 else 9))

    def test_noise_is_no_growth(self):
        def spike(part, minute, row):
            row.update(rss_kib=60000 + 90000 * (minute in (17, 41)), threads=1 + 9 * (minute < 8), job_ms=500 + 900 * (minute % 13 == 0))
        self.assertEqual(day['judge'](parts(spike)), [])

    def test_an_incomplete_day_never_passes(self):
        whole = parts()
        for broken in (whole[:2], whole[1:], [whole[0], whole[2], whole[2]],
                       [*whole[:2], dict(whole[2], head=dict(whole[2]['head'], run='other'))],
                       [*whole[:2], dict(whole[2], tail=None)], [*whole[:2], dict(whole[2], rows=whole[2]['rows'][:-1])]):
            self.assertTrue(day['judge'](broken))
        whole[1]['head']['checks'] = 0
        self.assertIn('did not get the folder', ' '.join(day['judge'](whole)))

    def test_what_stays_open_after_the_end_is_found(self):
        whole = parts()
        whole[1]['tail']['after'] = dict(IDLE, sockets=5)
        self.assertEqual(day['judge'](whole), ['part 2: sockets stay open after the end: 1 before, 5 after'])


class Report(unittest.TestCase):
    def test_files_graph_and_exit_code(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            for bad in (False, True):
                files = []
                for item in parts(lambda part, minute, row: row.update(rss_kib=60000 + 900 * minute * bad)):
                    path = home / f'part-{item["head"]["part"]}.jsonl'
                    path.write_text('\n'.join(map(json.dumps, (item['head'], *item['rows'], item['tail']))), 'utf-8')
                    files.append(str(path))
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(day['main'](['report', *reversed(files), '--out', str(home / 'report')]), int(bad))
                self.assertEqual('grows' in (home / 'report/day.md').read_text('utf-8'), bad)
            self.assertEqual(len((home / 'report/day.csv').read_text('utf-8').splitlines()), 1 + 3 * MINUTES)
            tree = ET.parse(home / 'report/day.svg')
            lines = [node.get('d') for node in tree.iter('{http://www.w3.org/2000/svg}path') if node.get('fill') == 'none']
            self.assertEqual(len(lines), len(day['PANELS']))
            for line in lines:
                self.assertEqual(line.count('M'), 3, 'the parts are different processes, so no line joins them')
            self.assertIn('over the limit', ET.tostring(tree.getroot(), encoding='unicode'))
            page = (home / 'report/day.md').read_text('utf-8')
            charts = re.findall(r'```mermaid\nxychart-beta\n    title "([^"]+)"\n    x-axis "Hours" 0 --> 3\n'
                                r'    y-axis 0 --> ([\d.]+)\n    line (\[.+\])\n```', page)
            self.assertEqual([title.partition(',')[0] for title, _, _ in charts],
                             ['Memory', 'Open files', 'One job of 24 checks', 'Answer of the page'])
            for _, high, values in charts:
                self.assertGreater(len(json.loads(values)), 90)
                self.assertGreaterEqual(float(high), max(json.loads(values)))

    def test_empty_part_file_returns_failure_and_writes_report(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            whole = parts(minutes=2, of=2)
            first = home / 'part-1.jsonl'
            first.write_text('\n'.join(map(json.dumps, (whole[0]['head'], *whole[0]['rows'], whole[0]['tail']))), 'utf-8')
            second = home / 'part-2.jsonl'
            second.write_text('', 'utf-8')
            with redirect_stdout(io.StringIO()):
                code = day['main'](['report', str(first), str(second), '--out', str(home / 'report')])
            self.assertEqual(code, 1)
            page = (home / 'report/day.md').read_text('utf-8')
            self.assertIn('## A day without slowing down', page)
            self.assertIn('complete run', page)

    def test_the_workflow_is_a_whole_day_and_each_part_waits_for_the_one_before(self):
        start = (ROOT / '.github/workflows/soak.yml').read_text('utf-8')
        self.assertIn('uses: ./.github/workflows/soak-day.yml\n', start)
        self.assertIn('\'["ubuntu-24.04", "windows-2025"]\'', start)
        text = (ROOT / '.github/workflows/soak-day.yml').read_text('utf-8')
        jobs = re.findall(r'^  part(\d):\n(.*?)(?=^  \w)', text, re.M | re.S)
        self.assertEqual([number for number, _ in jobs], list('12345'))
        for number, body in jobs:
            self.assertIn(f'part: {number}\n', body)
            self.assertEqual(f'needs: part{int(number) - 1}' in body, number != '1')
            limit = int(re.search(r'timeout-minutes: (\d+)', body)[1])
            self.assertTrue(288 + 20 < limit < 360)
        self.assertEqual(5 * 288, 24 * 60)
        self.assertIn("inputs.minutes || '288'", start)
        action = (ROOT / '.github/actions/soak-part/action.yml').read_text('utf-8')
        self.assertIn('--of 5', action)
        self.assertNotIn('secrets.', start + text + action)


class Work(unittest.TestCase):
    def test_two_short_parts_go_on_with_one_folder(self):
        from tests.support import soak_day
        from tests.support.offline_guard import offline_network
        before = set(threading.enumerate())
        # The day reads its own counters, and `ps` is not on every system.
        with offline_network() as attempts, tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), \
                patch.object(soak_day.soak_api, 'rss_mib', lambda: 0):
            home, states = Path(folder), []
            for _ in range(2):
                meter = soak_day.Meter()
                states.append(soak_day.run(home, 3, meter.note))
                row = meter.minute()
                self.assertTrue(all(row[name] is not None for name in soak_day.TIMES), row)
                self.assertNotIn('port_failed', row)
                self.assertEqual(meter.minute()['page_ms'], None, 'every minute has its own times')
            attempts.collect_children()
            self.assertFalse(attempts)
            self.assertEqual([state['part'] for state in states], [1, 2])
            self.assertGreater(states[1]['checks'], states[0]['checks'])
            self.assertGreater(states[1]['virtual'], states[0]['virtual'])
            sizes = soak_day.sizes(home)
            self.assertEqual(sizes.pop('wal_bytes'), 0, 'the end of a part merges the last changes')
            self.assertTrue(all(sizes.values()), sizes)
        self.assertEqual([thread.name for thread in set(threading.enumerate()) - before if thread.name.startswith('soak')], [])


if __name__ == '__main__':
    unittest.main()
