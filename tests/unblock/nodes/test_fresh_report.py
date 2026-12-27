"""Public numbers are derived from offline fixtures, including an untrusted previous report."""
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('fresh_report', ROOT / 'packaging/fresh_report.py')
report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(report)


NOW = datetime(2026, 12, 25, 16, tzinfo=timezone.utc)


def stamp(hours=0):
    return (NOW - timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%SZ')


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prev = self.root / 'prev'
        self.new = self.root / 'new'
        self.live = self.root / 'live.json'
        self.prev.mkdir()
        self.new.mkdir()

    def write(self, name, data):
        (self.root / name).write_text(json.dumps(data), encoding='utf-8')

    def build(self):
        return report.build_report(self.root, self.prev, self.new, self.live, NOW)

    def test_empty_and_hostile_files_never_copy_input(self):
        self.assertEqual(self.build(), [{'t': stamp()}])
        for name, body in zip(('fresh', 'life', 'opens', 'history', 'proxies', 'live', 'prev/report'),
                              (b'{}', b'\xff', b'[' * 5000, b'null', b'{}', b'not JSON', b' ' * 1000001)):
            (self.root / (name + '.json')).write_bytes(body)
        self.assertEqual(self.build(), [{'t': stamp()}])
        self.write('fresh.json', {'checked_at': stamp(), 'published': 34})
        self.write('life.json', {'updated_at': stamp(), 'schema': 1, 'entries': {'bad': [0, 0, 0]}})
        self.write('opens.json', {'schema': 1, 'checked_at': stamp(), 'countries': {}, 'services': [{'id': []}]})
        self.write('live.json', {'checked_at': stamp(), 'parts': {'connect': {'total': 4, 'opened_any': 5}}})
        for bad in [True, -3, 10**80, 4.5, 'example.org', {}, [], None, float('nan')]:
            self.write('proxies.json', {'checked_at': stamp(), 'tested': 3, 'forged': bad, 'published': bad})
            self.write('prev/report.json', {'schema': 1, 'rows': [
                bad, {'t': stamp(24), 'life': bad, 'opens': {'gemini': bad}, 'connect': bad, 'servers': bad},
            ]})
            self.assertEqual(self.build(), [{'t': stamp(), 'servers': 34}])

    def test_ages_use_the_same_cap_as_the_lists_and_skip_misses(self):
        self.write('fresh.json', {'checked_at': stamp(1), 'published': 5})
        ts = int(NOW.timestamp()) - 3600
        # The country files may include more servers than the short list.
        checks = [1, 2, 3, 9, 10, 25, 26, 100]
        entries = {f'{i:016x}': [n, ts - 100 * 3600, 0] for i, n in enumerate(checks)}
        entries['f' * 16] = [100, ts - 6 * 3600, 0]
        entries['e' * 16] = [100, ts - 200 * 3600, 1]
        entries['a' * 16] = [2, ts + 10, 0]
        self.write('life.json', {'schema': 1, 'updated_at': stamp(1), 'entries': entries})
        self.assertEqual(self.build()[0]['life'],
                         {'sample': 9, 'median_h': 24, 'over_3h': 7, 'over_24h': 4, 'over_72h': 2})
        self.write('fresh.json', {'checked_at': stamp(2), 'published': 6})
        self.assertNotIn('life', self.build()[0])

    def test_life_does_not_depend_on_the_summary_and_damaged_life_spares_the_list(self):
        self.write('life.json', {'updated_at': stamp(), 'schema': 1,
                                 'entries': {'a' * 16: [1, int(NOW.timestamp()), 0]}})
        self.assertEqual(self.build()[0]['life']['median_h'], 0)
        self.write('fresh.json', {'checked_at': stamp(), 'published': 8})
        (self.root / 'life.json').write_bytes(b'[' * 5000)
        self.assertEqual(self.build(), [{'t': stamp(), 'servers': 8}])

    def test_old_fields_and_untrusted_labels_cannot_leak_into_a_new_snapshot(self):
        day = stamp(24)
        self.write('prev/report.json', {'schema': 1, 'rows': [{
            't': day, 'tested': 300, 'forged': 3, 'proxy_checked_at': stamp(25),
            'life': {'sample': 9, 'median_h': 1.5, 'over_3h': 4, 'over_24h': 1, 'over_72h': 0, 'extra': 'bad'},
            'connect': {'total': 4, 'opened_any': 3, 'per_100': 1, 'checked_at': day, 'url': 'bad'},
            'opens': {'gemini': 5, 'bad': 6}, 'proxies': 120,
        }]})
        self.write('fresh.json', {'proxies': {'checked_at': stamp(1), 'published': 43}})
        previous, today = self.build()
        self.assertEqual(today, {'t': stamp(), 'proxies': 43})
        self.assertEqual(previous['life']['median_h'], 1.5)
        self.assertEqual(previous['connect']['per_100'], 75)
        self.assertEqual(previous['forged'], 3)
        self.assertNotIn('bad', json.dumps(previous))

    def test_checks_by_country_and_last_night_even_if_the_run_failed(self):
        success = {'asked': 3, 'opened': 2, 'refused': 1}
        failed = {'asked': 1, 'opened': 0, 'refused': 1}
        self.write('opens.json', {
            'schema': 1, 'checked_at': stamp(2),
            'services': [{'id': name, 'name': 'example.org'} for name in (*report.SERVICE_IDS, 'example.org')],
            'countries': {'DE': {'chatgpt': success, 'claude': failed, 'gemini': success, 'example.org': success},
                          'JP': {'chatgpt': success, 'copilot': {'asked': 1, 'opened': True, 'refused': 0}}},
        })
        self.write('live.json', {'checked_at': stamp(26), 'ok': False, 'parts': {
            'connect': {'total': 15, 'opened_any': 5, 'rate': 1, 'connected': 10, 'extra': 'example.org'},
        }})
        row = self.build()[0]
        self.assertEqual(row['opens'], {'chatgpt': 2, 'claude': 0, 'gemini': 1})
        self.assertEqual(row['connect'], {'checked_at': stamp(26), 'total': 15, 'opened_any': 5, 'per_100': 33})
        self.assertNotIn('example.org', json.dumps(row))

    def test_daily_totals_deduplicate_republished_lists_and_include_rejected_batches(self):
        self.write('proxies.json', {'checked_at': stamp(5), 'tested': 80, 'forged': 3, 'published': 20})
        first = self.build()
        self.assertEqual(first[0]['proxies'], 20)
        self.write('prev/report.json', {'rows': first})
        self.assertEqual(self.build(), first)
        self.write('new/proxy-check.json', {'checked_at': stamp(2), 'tested': 20, 'forged': 2})
        second = self.build()
        self.assertEqual(second[0], {'t': stamp(), 'proxies': 20, 'tested': 100, 'forged': 5,
                                     'proxy_checked_at': stamp(2)})
        self.write('prev/report.json', {'rows': second})
        (self.new / 'proxy-check.json').unlink()
        self.assertEqual(self.build(), second)
        self.write('prev/report.json', {'rows': []})
        self.write('proxies.json', {'checked_at': stamp(17), 'tested': 5, 'forged': 0, 'published': 1})
        yesterday, today = self.build()
        self.assertEqual(yesterday['forged'], 0)
        self.assertNotIn('forged', today)

    def test_a_run_across_midnight_adds_to_the_day_that_is_over(self):
        life = {'sample': 9, 'median_h': 1.5, 'over_3h': 4, 'over_24h': 1, 'over_72h': 0}
        day = {'t': '2026-12-24T21:05:00Z', 'servers': 2900, 'tested': 30000, 'forged': 700,
               'proxy_checked_at': '2026-12-24T21:00:00Z', 'life': life, 'opens': {'gemini': 5}}
        self.write('prev/report.json', {'rows': [day]})
        self.write('history.json', {'rows': [{'t': '2026-12-24T23:59:30Z', 'servers': 3000, 'proxies': 120}]})
        self.write('new/proxy-check.json', {'checked_at': '2026-12-24T23:59:30Z', 'tested': 5000, 'forged': 90})
        for now in (datetime(2026, 12, 25, 0, 2, tzinfo=timezone.utc), datetime(2026, 12, 25, 3, tzinfo=timezone.utc)):
            rows = report.build_report(self.root, self.prev, self.new, self.live, now)
            self.assertEqual(rows, [
                {**day, 't': '2026-12-24T23:59:30Z', 'proxies': 120, 'tested': 35000, 'forged': 790,
                 'proxy_checked_at': '2026-12-24T23:59:30Z'},
                {'t': now.strftime('%Y-%m-%dT%H:%M:%SZ')},
            ])
            self.write('prev/report.json', {'rows': rows})      # The next run starts from this one.

    def test_old_future_or_inconsistent_measurements_do_not_claim_success_today(self):
        for when in (stamp(49), stamp(-1), 'bad', [], '0001-01-01T00:00:00Z'):
            self.write('fresh.json', {'checked_at': when, 'published': 10})
            self.write('proxies.json', {'checked_at': when, 'tested': 40, 'forged': 3, 'published': 20})
            self.write('live.json', {'checked_at': when, 'parts': {'connect': {'total': 1, 'opened_any': 1}}})
            self.assertEqual(self.build(), [{'t': stamp()}])
        self.write('fresh.json', {'checked_at': stamp(24), 'published': 3})
        self.write('proxies.json', {'checked_at': stamp(), 'tested': 10, 'forged': 11})
        self.assertEqual(self.build(), [{'t': stamp()}])

    def test_history_is_bounded_sorted_and_rebuilt_from_numbers_only(self):
        self.write('history.json', {'rows': [{'t': stamp(25), 'servers': 21}, {'t': stamp(27), 'servers': 24}]})
        rows = [{'t': stamp(i * 24), 'servers': i, 'address': 'example.org', 'opens': {'example.org': 1}}
                for i in range(2, 430)]
        rows.extend([{'t': stamp(49), 'servers': 9}, {'t': stamp(-24), 'servers': 100}])
        self.write('prev/report.json', {'rows': rows})
        result = self.build()
        self.assertEqual(len(result), 400)
        self.assertEqual(result[0]['t'], stamp(399 * 24))
        self.assertEqual(result[-2], {'t': stamp(25), 'servers': 21})
        self.assertEqual(result[-3], {'t': stamp(48), 'servers': 2})
        self.assertEqual(len({r['t'][:10] for r in result}), 400)
        self.assertNotIn('example.org', json.dumps(result))
        self.assertEqual(len(report.fresh_history.format_history(result).splitlines()), 402)
