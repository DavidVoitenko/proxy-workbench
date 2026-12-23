"""Usage trends and limit forecasts from a written group history, on synthetic data only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway, group_metrics as gm, group_ports
from tests.support.offline_guard import offline_network


DAY = 1_699_920_000           # 2023-11-14 00:00 UTC
NEXT_DAY = DAY + 86400
T0 = DAY + 36000              # 10:00 UTC
STEP = 300
A, B, C = 'g' + 'a' * 16, 'g' + 'b' * 16, 'g' + 'c' * 16
GROUP_ID = '0123456789abcdef'
SECRETS = ('Germany secret', 'vip-tag', 'pool-private', '8901', 'private.example.test', 'deadbeefdeadbeef',
           GROUP_ID)


def entry(used, *, limit=1_000_000, period='day', reset=NEXT_DAY, held=False):
    item = dict.fromkeys(gm.GROUP_KEYS)
    item.update(period=period, limited=limit is not None, limit_bytes=limit, reservation_open=held,
                reset_at=reset if period != 'total' else None)
    if limit is None:
        return item
    if held:
        item['used_bytes_lower_bound'] = used
    else:
        item.update(used_bytes=used, remaining_bytes=max(limit - used, 0))
    return item


def snap(t, groups=None, snapshot='ok'):
    usable = snapshot in ('ok', 'absent')
    groups = groups or {}
    return dict(schema=1, t=t, snapshot=snapshot, configured=len(groups) if usable else None,
                reservations_open=sum(g['reservation_open'] for g in groups.values()) if usable else None,
                groups=dict(groups) if usable else {})


def steady(count=25, *, start=T0, rate=50, base=0, **options):
    """``count`` samples every STEP seconds of one group using ``rate`` bytes per second."""
    return [snap(start + i * STEP, {A: entry(base + rate * i * STEP, **options)}) for i in range(count)]


class TrendTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def trend(self, history, now=None, group=A):
        history = sorted(history, key=lambda item: item['t'])
        report = gm.trends(history, now=history[-1]['t'] + 60 if now is None else now)
        self.assertEqual(set(report['groups'][group]), set(gm.TREND_KEYS))
        return report, report['groups'][group]

    def test_steady_usage_forecasts_exhaustion_within_the_window(self):
        report, result = self.trend(steady())
        as_of = T0 + 24 * STEP
        self.assertEqual(report['as_of'], as_of)
        self.assertEqual(result['points'], 25)
        self.assertEqual(result['span_seconds'], 7200)
        self.assertEqual(result['used_bytes_in_span'], 360_000)
        self.assertEqual(result['rate_bytes_per_hour'], 180_000)
        self.assertEqual((result['gaps'], result['coverage_percent']), (0, 100))
        self.assertEqual(result['segment_start'], 'history_start')
        self.assertEqual((result['forecast'], result['reason']), ('exhaust_at', None))
        # 640 000 bytes left at 50 bytes per second.
        self.assertEqual(result['exhaust_at'], as_of + 12_800)
        self.assertLess(result['exhaust_at'], result['reset_at'])

    def test_limit_that_lasts_until_reset_and_idle_groups(self):
        _, slow = self.trend(steady(rate=5))
        self.assertEqual((slow['forecast'], slow['exhaust_at']), ('not_before_reset', None))
        _, idle = self.trend(steady(rate=0))
        self.assertEqual((idle['forecast'], idle['rate_bytes_per_hour']), ('not_before_reset', 0))
        _, total = self.trend(steady(rate=0, period='total'))
        self.assertEqual((total['forecast'], total['reset_at']), ('no_usage', None))
        _, total = self.trend(steady(rate=10, period='total', limit=10**9))
        self.assertEqual(total['forecast'], 'exhaust_at')

    def test_unlimited_and_exhausted_groups(self):
        _, unlimited = self.trend(steady(limit=None))
        self.assertEqual((unlimited['forecast'], unlimited['exhaust_at'], unlimited['points']),
                         ('unlimited', None, None))
        _, spent = self.trend(steady(rate=200))
        self.assertEqual((spent['remaining_bytes'], spent['forecast'], spent['exhaust_at']),
                         (0, 'exhausted', None))

    def test_pseudonyms_are_never_mixed(self):
        history = steady()
        for i, item in enumerate(history):
            # B is slow; C exists only under an older key and is gone now.
            item['groups'][B] = entry(10 * i * STEP)
            if i < 10:
                item['groups'][C] = entry(900_000)
        report, a = self.trend(history)
        b = report['groups'][B]
        self.assertEqual(sorted(report['groups']), [A, B])
        self.assertEqual(report['other_pseudonyms'], 1)
        self.assertEqual((a['rate_bytes_per_hour'], b['rate_bytes_per_hour']), (180_000, 36_000))
        self.assertEqual(b['forecast'], 'not_before_reset')

    def test_window_rollover_starts_a_new_segment(self):
        before = steady(count=12, start=NEXT_DAY - 12 * STEP)
        after = steady(count=2, start=NEXT_DAY, reset=NEXT_DAY + 86400)
        _, result = self.trend(before + after)
        self.assertEqual((result['segment_start'], result['points']), ('period_reset', 2))
        self.assertEqual((result['forecast'], result['reason']), ('unknown', 'too_few_points'))
        self.assertIsNone(result['exhaust_at'])

    def test_counter_reset_and_condition_changes_cut_the_segment(self):
        history = steady(count=10, base=400_000) + steady(count=10, start=T0 + 10 * STEP)
        _, result = self.trend(history)
        self.assertEqual((result['segment_start'], result['points']), ('counter_reset', 10))
        self.assertEqual(result['used_bytes_in_span'], 50 * 9 * STEP)
        self.assertEqual(result['forecast'], 'exhaust_at')

        history = steady(count=10, limit=2_000_000) + steady(count=10, start=T0 + 10 * STEP, base=500_000)
        _, result = self.trend(history)
        self.assertEqual((result['segment_start'], result['points']), ('conditions_changed', 10))

        history = steady(count=10, period='month', reset=1_701_388_800) + steady(count=10, start=T0 + 10 * STEP)
        _, result = self.trend(history)
        self.assertEqual(result['segment_start'], 'conditions_changed')

    def test_reservations_block_rates_and_forecasts(self):
        history = steady()
        for item in history[5:8]:
            used = item['groups'][A]['used_bytes']
            item['groups'][A] = entry(used, held=True)
        _, result = self.trend(history)
        # A held balance can be charged in full later, so no rate crosses it.
        self.assertEqual((result['segment_start'], result['points']), ('reservation', 17))
        self.assertEqual(result['forecast'], 'exhaust_at')

        history[-1]['groups'][A] = entry(360_000, held=True)
        _, result = self.trend(history)
        self.assertEqual((result['forecast'], result['reason']), ('unknown', 'reservation_open'))
        self.assertIsNone(result['remaining_bytes'])
        self.assertIsNone(result['rate_bytes_per_hour'])

    def test_gaps_short_spans_and_stale_or_unreadable_history(self):
        history = steady(count=4) + steady(count=2, start=T0 + 4 * STEP + 6 * 3600, base=4 * STEP * 50 + 10_000)
        report, result = self.trend(history)
        self.assertEqual(report['gap_seconds'], 3 * STEP)
        self.assertEqual((result['gaps'], result['reason']), (1, 'gaps'))
        self.assertLess(result['coverage_percent'], gm.TREND_MIN_COVERAGE)

        _, result = self.trend(steady(count=4, rate=10))
        self.assertEqual((result['points'], result['reason']), (4, 'too_short'))

        history = steady()
        _, result = self.trend(history, now=history[-1]['t'] + 7200)
        self.assertEqual(result['reason'], 'stale')

        history = steady() + [snap(T0 + 25 * STEP, snapshot='corrupt')]
        report, result = self.trend(history)
        self.assertEqual((report['as_of'], report['unusable_samples']), (T0 + 24 * STEP, 1))
        self.assertEqual((result['forecast'], result['reason']), ('unknown', 'latest_unusable'))

        # Unreadable samples in the middle only leave a pause.
        history = steady()
        history[10:14] = [snap(item['t'], snapshot='unavailable') for item in history[10:14]]
        _, result = self.trend(history)
        self.assertEqual((result['points'], result['gaps'], result['forecast']), (21, 1, 'exhaust_at'))

    def test_only_the_last_day_is_measured(self):
        early = steady(count=3, start=DAY + 60, rate=1000)
        late = steady(count=25, start=DAY + 30 * 3600 - 24 * STEP, base=0, reset=NEXT_DAY + 86400)
        for item in early:
            item['groups'][A]['reset_at'] = NEXT_DAY + 86400
        _, result = self.trend(early + late)
        self.assertEqual((result['segment_start'], result['points']), ('window_start', 25))

    def test_empty_history_has_no_forecasts(self):
        self.assertEqual(gm.trends([], now=T0)['groups'], {})
        report = gm.trends([snap(T0, snapshot='corrupt')], now=T0)
        self.assertEqual((report['as_of'], report['groups'], report['samples']), (None, {}, 1))


class TrendCommandTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener opened')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'dashboard'
        self.out.mkdir()
        self.clock = T0
        self.enterContext(patch.object(gm, 'time', SimpleNamespace(time=lambda: self.clock)))

    def run_cli(self, *argv, status=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = gm.main(list(argv))
        self.assertEqual(actual, status, log.getvalue())
        for marker in (*SECRETS, str(self.home), str(self.out)):
            self.assertNotIn(marker, log.getvalue())
        return log.getvalue()

    def save(self, used):
        group = dict(id=GROUP_ID, name='Germany secret', port=8901, protocol='all', country='DE', max_latency=0,
                     tag='vip-tag', pool_id='pool-private', selection=['deadbeefdeadbeef'],
                     limit_bytes=1_000_000, period='day', used_bytes=used, period_start=DAY,
                     route_policy=dict(schema=1, rules=[dict(match='private.example.test', action='block')]))
        (self.home / group_ports.CONFIG).write_text(json.dumps(dict(schema=1, groups=[group], reserved=[])),
                                                    encoding='utf-8')

    def test_history_written_by_the_old_command_gives_a_forecast(self):
        for i in range(25):
            self.clock = T0 + i * STEP
            self.save(50 * i * STEP)
            self.run_cli('--data', str(self.home), '--write', str(self.out))
        self.clock += 60
        report = json.loads(self.run_cli('--history', str(self.out / gm.HISTORY_FILE)))
        self.assertEqual(report['samples'], 25)
        (name, result), = report['groups'].items()
        self.assertEqual(name, gm.pseudonym(GROUP_ID))
        self.assertEqual((result['forecast'], result['exhaust_at']), ('exhaust_at', T0 + 24 * STEP + 12_800))
        # The old command still prints a sample.
        self.assertEqual(json.loads(self.run_cli('--data', str(self.home)))['configured'], 1)

    def test_invalid_history_arguments(self):
        history = self.out / gm.HISTORY_FILE
        history.write_text('', encoding='utf-8')
        self.assertIn('invalid_arguments', self.run_cli(status=2))
        self.assertIn('invalid_arguments', self.run_cli('--history', str(history), '--data', str(self.home),
                                                         status=2))
        for extra in (('--write', str(self.out)), ('--format', 'json'), ('--keep', '5'),
                      ('--key-file', str(self.out / 'key'))):
            self.assertIn('invalid_arguments', self.run_cli('--history', str(history), *extra, status=2))
        self.assertFalse((self.out / 'key').exists())
        self.assertIn('history_unavailable', self.run_cli('--history', str(self.out / 'missing'), status=2))
        self.assertIn('history_unavailable', self.run_cli('--history', str(self.out), status=2))
        link = self.out / 'link.jsonl'
        os.symlink(history, link)
        self.assertIn('history_unavailable', self.run_cli('--history', str(link), status=2))
        self.assertEqual(json.loads(self.run_cli('--history', str(history)))['groups'], {})

    def test_no_sockets_or_child_processes(self):
        history = self.out / gm.HISTORY_FILE
        history.write_text(''.join(gm.render_json(item) for item in steady()), encoding='utf-8')
        with patch('socket.socket', side_effect=AssertionError('socket opened')), \
                patch('subprocess.Popen', side_effect=AssertionError('process started')):
            self.run_cli('--history', str(history))


if __name__ == '__main__':
    unittest.main()
