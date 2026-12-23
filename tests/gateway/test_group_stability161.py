"""Offline working-count history through the ordinary group-metrics entry point."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import os
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.gateway import group_metrics as gm, group_ports
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_metrics import IDS, NOW, config, group, parse_prometheus


class StabilityTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data, self.out = self.root / 'data', self.root / 'out'
        self.data.mkdir()
        self.history = self.out / gm.HISTORY_FILE
        self.working = self.root / 'counts.json'
        self.name = gm.pseudonym(IDS['settled'])
        self.group = group('settled', 8901, selection=None)
        self.now = NOW
        self.enterContext(patch.object(gm, 'time', SimpleNamespace(time=lambda: self.now)))
        self.save()

    def save(self, *others, absent=False):
        groups = [] if absent else [self.group, *others]
        (self.data / group_ports.CONFIG).write_text(json.dumps(config(*groups)), encoding='utf-8')

    def cli(self, *args, status=0):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            code = __main__.main(['group-metrics', *map(str, args)])
        self.assertEqual(code, status, stream.getvalue())
        return stream.getvalue()

    def collect(self, t, count, *extra, lag=0):
        self.now = NOW + t
        groups = {} if count is None else {self.name: dict(working=count, checked_at=self.now - lag)}
        self.working.write_text(json.dumps(dict(schema=1, groups=groups)), encoding='utf-8')
        self.cli('--data', self.data, '--write', self.out, '--working', self.working, *extra)

    def report(self):
        old = self.history.read_bytes()
        with patch.object(gm, 'read_snapshot', side_effect=AssertionError('live data read')):
            result = json.loads(self.cli('--history', self.history))
        self.assertEqual(self.history.read_bytes(), old)
        row = result['groups'][self.name]['stability']
        self.assertEqual(row['working_seconds'] + row['empty_seconds'], row['confirmed_seconds'])
        self.assertEqual(sum(row['unknown_by_reason'].values()), row['unknown_seconds'])
        self.assertEqual(row['confirmed_seconds'] + row['unknown_seconds'], row['span_seconds'])
        return row

    def test_loss_then_recovery_then_another_loss(self):
        for i, count in enumerate((2, 1, 0, 0, 3, 0, 1, 1)):
            self.collect(i * 60, count)
        row = self.report()
        self.assertEqual((row['state'], row['working'], row['checked_at']), ('working', 1, NOW + 420))
        self.assertEqual((row['losses'], row['repeat_losses'], row['recoveries']), (2, 1, 2))
        self.assertEqual((row['working_seconds'], row['empty_seconds'], row['unknown_seconds']), (120, 60, 240))
        self.assertEqual(row['unknown_by_reason']['transition'], 240)
        self.assertEqual(row['last_empty_at'], NOW + 300)
        self.assertEqual(row['events'][0], dict(previous_at=NOW + 60, checked_at=NOW + 120,
                                                event='loss', before=1, after=0))
        self.assertEqual([e['event'] for e in row['events']], ['loss', 'recovery'] * 2)
        self.assertEqual(row['coverage_percent'], 42)
        self.assertEqual(stat.S_IMODE(self.history.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)
        self.assertNotIn('observations', json.loads((self.out / 'group-metrics.json').read_text()))
        for secret in (IDS['settled'], 'Germany secret', 'vip-tag', 'pool-private', 'private.example.test',
                       '192.0.2.', str(self.root)):
            self.assertNotIn(secret, self.history.read_text() + self.cli('--history', self.history))

    def test_idle_legacy_and_budget_counters_are_no_health_evidence(self):
        self.group.update(limit_bytes=8, used_bytes=8)
        self.save()
        self.cli('--data', self.data, '--write', self.out)
        self.now += 60
        self.cli('--data', self.data, '--write', self.out)
        self.assertEqual(self.report()['unknown_by_reason']['unmeasured'], 60)
        self.collect(120, 1)
        self.group.update(used_bytes=0)
        self.save()
        self.collect(180, 1)
        row = self.report()
        self.assertEqual((row['state'], row['working_seconds'], row['losses']), ('working', 60, 0))
        self.assertEqual(row['unknown_by_reason']['unmeasured'], 120)
        self.now += 301
        self.assertEqual(self.report()['state'], 'unknown')

    def test_no_events_across_absence_config_changes_or_a_gap(self):
        self.collect(0, 1)
        self.group.update(country='US')
        self.save()
        self.collect(60, 0)
        self.save(absent=True)
        self.collect(120, 0)
        self.save()
        self.collect(180, 1)
        self.collect(240, 0, '--working-max-age', '600')
        self.collect(900, 1, '--working-max-age', '600')
        row = self.report()
        self.assertEqual(row['events'], [])
        self.assertEqual(row['unknown_by_reason']['settings_changed'], 120)
        self.assertEqual(row['unknown_by_reason']['group_absent'], 120)
        self.assertEqual(row['unknown_by_reason']['gap'], 660)
        self.assertEqual(row['confirmed_seconds'], 0)

    def test_cached_delayed_conflicting_and_missing_checks(self):
        self.collect(0, 0)
        self.collect(60, 0, lag=60)
        self.assertEqual(self.report()['empty_seconds'], 0)
        self.collect(120, 0, lag=30)
        row = self.report()
        self.assertEqual((row['empty_seconds'], row['unknown_seconds']), (90, 30))
        self.collect(180, 1, lag=90)  # Contradictory count for the very same check.
        self.assertEqual(self.report()['state'], 'unknown')
        self.collect(240, 0)
        self.collect(300, None)
        self.collect(360, 1)
        self.collect(420, 0, lag=-1)
        self.collect(480, 0, lag=3601)
        row = self.report()
        self.assertEqual((row['events'], row['last_empty_at'], row['state']), ([], NOW + 240, 'unknown'))
        self.assertEqual(row['unknown_by_reason']['unmeasured'], 240)

    def test_unavailable_latest_and_publication_without_matches(self):
        self.collect(0, 1)
        self.now += 60
        self.cli('--data', self.data, '--write', self.out, '--working-from-publication')
        self.assertEqual(self.report()['state'], 'unknown')
        self.collect(120, 0)
        (self.data / group_ports.CONFIG).write_text('invalid')
        self.collect(180, 1)
        row = self.report()
        self.assertEqual((row['events'], row['state'], row['unknown_by_reason']['unusable']), ([], 'unknown', 60))
        self.assertEqual(row['end_at'], NOW + 180)

    def test_malformed_extension_and_corrupt_line_are_barriers(self):
        self.collect(0, 1)
        self.collect(60, 0)
        self.collect(120, 1)
        lines = self.history.read_text().splitlines()
        item = json.loads(lines[1])
        item['observations']['groups'][self.name]['working'] = False
        for bad in (json.dumps(item), '{', '{"schema": 1, "schema": 1}', '[' * 2000):
            with self.subTest(bad=bad[:12]):
                self.history.write_text('\n'.join((lines[0], bad, lines[2])) + '\n')
                self.assertEqual(self.report()['events'], [])
                self.assertEqual(self.report()['working_seconds'], 0)
                self.assertEqual(self.report()['state'], 'working')

    def test_missing_prefix_in_last_day_and_truncated_tail(self):
        self.collect(0, 0)
        self.collect(60, 1)
        self.collect(90000, 0)
        self.collect(90060, 0)
        row = self.report()
        self.assertEqual((row['span_seconds'], row['empty_seconds']), (86400, 60))
        self.assertEqual(row['unknown_by_reason']['gap'], 86340)
        self.assertEqual(row['events'], [])
        with self.history.open('ab') as stream:
            stream.write(b'{"schema": 1,')
        self.assertEqual(self.report()['state'], 'unknown')
        self.assertEqual(self.report()['empty_seconds'], 60)
        self.collect(90120, 1)
        self.assertEqual(self.report()['events'], [])

    def test_source_switch_and_unknown_reading_reset_repeated_losses(self):
        self.collect(0, 0)
        self.now += 60
        with patch('proxy_workbench.gateway.group_working.read', return_value=({self.name: (1, self.now)}, None)):
            self.cli('--data', self.data, '--write', self.out, '--working-from-publication')
        self.collect(120, 0)
        self.collect(180, 1)
        self.collect(240, 0)
        self.collect(300, None)
        self.collect(360, 1)
        self.collect(420, 0)
        row = self.report()
        self.assertEqual(row['unknown_by_reason']['settings_changed'], 120)
        self.assertEqual((row['losses'], row['recoveries'], row['repeat_losses']), (2, 1, 0))

    def test_newest_samples_fit_reader_and_same_second_replaces(self):
        self.collect(0, 1)
        limit = len(self.history.read_bytes()) * 2
        with patch.object(gm, 'MAX_HISTORY_BYTES', limit):
            self.collect(60, 0)
            self.collect(60, 1)
            self.collect(120, 1)
            self.assertEqual(self.report()['working_seconds'], 60)
            self.assertLessEqual(self.history.stat().st_size, limit)

    def test_module_cli_prometheus_distinguishes_zero_from_unknown(self):
        self.save(group('held', 8902))
        now = int(time.time())
        self.working.write_text(json.dumps(dict(schema=1, groups={self.name: dict(working=0, checked_at=now)})))

        def run(*args):
            result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'group-metrics', *args],
                                    capture_output=True, timeout=30, text=True, cwd=Path(__file__).resolve().parents[2])
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            return result.stdout

        run('--data', self.data, '--write', self.out, '--working', self.working)
        report = json.loads(run('--history', self.history))
        self.assertEqual(report['groups'][self.name]['stability']['state'], 'empty')
        self.assertEqual(report['groups'][gm.pseudonym(IDS['held'])]['stability']['state'], 'unknown')
        types, samples = parse_prometheus(run('--history', self.history, '--format', 'prometheus'))
        self.assertEqual(set(types.values()), {'gauge'})
        self.assertEqual(samples[gm.PREFIX + 'stability_working'], [({'group': self.name}, 0)])
        self.assertEqual(samples[gm.PREFIX + 'stability_checked_timestamp_seconds'], [({'group': self.name}, now)])
