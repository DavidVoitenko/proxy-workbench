"""Saved target filters must survive plans and constrain offline group counts."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.gateway import group_metrics, group_plan, group_ports, group_targets, group_working
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_metrics import IDS, config
from tests.gateway.test_group_working_publication import saved


class TargetTools(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(group_ports.gateway, 'Background', side_effect=AssertionError('listener')))
        self.plan = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'plan.json'
        self.now = int(time.time())
        records = []
        # Both endpoints meet the overall threshold. The first passes every
        # attempt at target zero, the second every attempt at target one.
        for index in range(2):
            samples = [dict(target=target, attempt=attempt, ok=True, status=200)
                       for target in (0, 1) for attempt in (1, 2, 3)]
            samples[(1 - index) * 3].update(ok=False, status=503, error='HTTP_503')
            row = ws.measurement(f'http://192.0.2.{index+1}:8080', now=self.now, age=100 + index * 100,
                                 samples=samples, reliability=5/6)
            row.update(min_target_reliability=2/3, successes=5, requests=6)
            records.append(row)
        self.home = ws.build_data(records, now=self.now, publish=False, case=self)
        self.path = self.home / group_ports.CONFIG
        with closing(proxytool.open_db(self.home / db.DB_FILENAME)) as conn:
            ws.support.add_candidates(conn, [record['proxy'] for record in records])
            with patch.object(proxytool.time, 'time', return_value=self.now - 10):
                proxytool.export(conn, ws.profile_id(), self.home / 'exports',
                                 collection_id=db.PUBLIC_COLLECTION_ID)
        with closing(group_ports.GroupPorts(self.home)) as manager:
            self.first, self.second = [target['id'] for target in manager.status()['targets']]
        self.groups = [saved(target_id=self.first), saved('held', 8902, target_id=self.second),
                       saved('spent', 8903, target_id='0' * 64), saved('unlimited', 8904)]
        self.path.write_text(json.dumps(config(*self.groups)), encoding='utf-8')

    def cli(self, *args, exit_code=0):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *map(str, args)],
                                cwd=ws.ROOT, capture_output=True, timeout=30, text=True)
        self.assertEqual(result.returncode, exit_code, result.stderr)
        for marker in (self.first, self.second, 'example.com', 'example.org', '192.0.2.'):
            self.assertNotIn(marker, result.stdout + result.stderr)
        return json.loads(result.stderr if exit_code == 2 else result.stdout)

    def test_external_file_cannot_set_or_clear_a_target(self):
        before = self.path.read_bytes()
        for token in (self.second, '', 'not-a-token'):
            desired = dict(groups=[dict(id=IDS['settled'], target_id=token, port=8999)])
            self.plan.write_text(json.dumps(dict(schema=1, **desired)), encoding='utf-8')
            problem, = group_plan.check(self.plan)['errors']
            self.assertEqual(problem, dict(index=0, field='target_id', code='unsupported_field'))
            with self.assertRaisesRegex(group_plan.PlanError, 'unsupported_field'):
                group_plan.plan(self.home, desired)
            with self.assertRaisesRegex(group_plan.PlanError, 'unsupported_field'):
                group_plan.apply(self.home, desired, '0' * 64)
        self.cli('group-plan', 'check', self.plan, exit_code=1)
        error = self.cli('group-plan', 'apply', '--data', self.home, self.plan, '--confirm', '0' * 64, exit_code=2)
        self.assertEqual(error, dict(index=0, error='unsupported_field'))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse((self.home / group_plan.BACKUPS).exists())

    def test_export_diff_port_swap_and_manager_reopen(self):
        exported = self.cli('group-plan', 'export', '--data', self.home)
        self.assertTrue(all('target_id' not in group for group in exported['groups']))
        exported['groups'][0].update(port=8902, name='International', limit_bytes=45678)
        exported['groups'][1].update(port=8901)
        self.plan.write_text(json.dumps(exported), encoding='utf-8')
        self.assertTrue(group_plan.check(self.plan)['ok'])
        report = self.cli('group-plan', 'plan', '--data', self.home, self.plan)
        self.assertEqual(report['steps'], 3)
        self.assertNotIn('target_id', json.dumps(report))
        applied = self.cli('group-plan', 'apply', '--data', self.home, self.plan, '--confirm', report['plan_id'])
        self.assertEqual(applied['changed'], 2)
        with closing(group_ports.GroupPorts(self.home)) as manager:
            reopened = {g['id']: g for g in manager.status()['groups']}
        for group in self.groups:
            current = reopened[group['id']]
            self.assertEqual(current['target_id'], group.get('target_id', ''))
            self.assertFalse(current['running'])
        self.assertEqual(reopened[IDS['settled']]['port'], 8902)
        self.assertEqual(reopened[IDS['held']]['port'], 8901)
        self.assertEqual(reopened[IDS['spent']]['available'], 0)
        self.assertEqual(group_plan.plan(self.home, group_plan.read_desired(self.plan))['changes'], [])

    def test_lost_filter_restores_backup_and_changed_filter_invalidates_plan(self):
        desired = dict(groups=[dict(id=IDS['settled'], name='Changed')])
        report = group_plan.plan(self.home, desired)
        before = self.path.read_bytes()
        original = group_ports.GroupPorts._write

        def lose_target(manager, identifier, group, **kwargs):
            # A bug in our own write must still roll back. A later external
            # replacement belongs to a different writer and must be preserved.
            truncated = dict(group)
            truncated.pop('target_id')
            return original(manager, identifier, truncated, **kwargs)

        with patch.object(group_ports.GroupPorts, '_write', lose_target):
            with self.assertRaisesRegex(group_plan.PlanError, 'verification_failed'):
                group_plan.apply(self.home, desired, report['plan_id'])
        self.assertEqual(self.path.read_bytes(), before)
        self.groups[0]['target_id'] = self.second
        self.path.write_text(json.dumps(config(*self.groups)), encoding='utf-8')
        with self.assertRaisesRegex(group_plan.PlanError, 'stale_plan'):
            group_plan.apply(self.home, desired, report['plan_id'])

    def test_dashboard_uses_one_index_and_no_unverified_readings(self):
        names = {key:group_metrics.pseudonym(IDS[key]) for key in ('settled', 'held', 'spent', 'unlimited')}
        result = self.cli('group-metrics', '--data', self.home, '--working-from-publication', '--format', 'dashboard')
        by_id = result['groups']
        for key, age in [('settled', 100), ('held', 200)]:
            row = by_id[names[key]]
            self.assertEqual((row['working'], row['working_checked_at']), (1, self.now - age))
        missing = by_id[names['spent']]
        self.assertIsNone(missing['working'])
        self.assertIsNone(missing['working_checked_at'])
        self.assertEqual(by_id[names['unlimited']]['working'], 2)
        groups = {g['id']: g for g in self.groups}
        with patch.object(group_targets, 'TargetIndex', wraps=group_targets.TargetIndex) as make:
            counts, reason = group_working.read(self.home, groups, self.now, 3600)
            make.assert_called_once_with(self.home)
            self.assertIsNone(reason)
            self.assertEqual(counts[IDS['settled']], (1, self.now - 100))
        with patch.object(group_targets, 'TargetIndex', return_value=None):
            counts, reason = group_working.read(self.home, groups, self.now, 3600)
            self.assertIsNone(reason)
            self.assertEqual(counts, {IDS['unlimited']: (2, self.now - 200)})
        with closing(proxytool.open_db(self.home / db.DB_FILENAME)) as conn:
            conn.execute("UPDATE profiles SET revision=revision+1")
            conn.commit()
        counts, reason = group_working.read(self.home, groups, self.now, 3600)
        self.assertIsNone(reason)
        self.assertEqual(counts, {IDS['unlimited']: (2, self.now - 200)})
