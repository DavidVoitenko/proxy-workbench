"""Stopped CI group changes on synthetic data, with no listener or network."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.desktop import host as desktop
from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.gateway import group_plan, group_ports
from proxy_workbench.base import route_policy
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_metrics import config, group


HOST = 'packages.example.test'
DENIED = 'admin.example.test'
OTHER = 'artifacts.example.test'
BASE = dict(schema=1, rules=[dict(match=DENIED, action='block'), dict(match='*.example.test', action='allow'),
                             dict(match='gmail.com', action='allow')])
EXACT = dict(schema=1, rules=[dict(match=HOST, action='allow')])


class UsageApplyTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(group_ports.gateway, 'Background', side_effect=AssertionError('listener')))
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.data / group_ports.CONFIG
        self.journal = self.data / desktop.JOURNAL_NAME
        self.log = self.data / 'log.json'
        self.first = group('settled', 8171, route_policy=BASE, limit_bytes=8000, used_bytes=700, target_id='7' * 64)
        self.other = group('held', 8172, route_policy=BASE)
        self.initial = config(self.first, self.other, reserved=[self.first['id']])
        self.path.write_text(json.dumps(self.initial))
        self.rows = [dict(transport='connect', host=value, ignored='private-fixture')
                     for value in (HOST, HOST.upper() + '.', DENIED, OTHER, 'gmail.com', 'unknown.example.org')]
        self.log.write_text(json.dumps(self.rows))
        self.target = ['--data', str(self.data), '--group', self.first['id']]
        self.query = ['--input', str(self.log), '--allow', HOST]
        self.args = self.target + self.query

    def cli(self, *args, error=None, child=False):
        argv = ['allowlist-from-usage', *args]
        if child:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *argv], capture_output=True,
                                  cwd=Path(__file__).resolve().parents[2], text=True, timeout=30)
            status, out, err = proc.returncode, proc.stdout, proc.stderr
        else:
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                status = __main__.main(argv)
            out, err = stdout.getvalue(), stderr.getvalue()
        self.assertNotIn('private-fixture', out + err)
        self.assertNotIn('deadbeefdeadbeef', out + err)
        if error:
            self.assertEqual((status, out, json.loads(err)), (2, '', dict(error=error)))
        else:
            self.assertEqual((status, err), (0, ''))
            return json.loads(out)

    def approvals(self, report):
        return ['--confirm', report['plan_id'], '--approve-policy', report['policy_id']]

    def apply(self):
        plan = self.cli('plan', *self.args)
        return self.cli('apply', *self.args, *self.approvals(plan))

    def test_real_cli_roundtrip(self):
        before = set(self.data.iterdir())
        plan = self.cli('plan', *self.args, child=True)
        self.assertEqual(before, set(self.data.iterdir()))
        self.assertEqual(plan['policy'], EXACT)
        self.assertEqual(plan['destinations']['to'], dict(default='block', allow=1, block=0))
        self.assertEqual(plan['skipped']['excluded'], 3)
        self.assertEqual(plan['counts'], [dict(host=HOST, count=2)])
        self.assertNotIn(OTHER, json.dumps(plan))
        result = self.cli('apply', *self.args, *self.approvals(plan), child=True)
        self.assertTrue(result['rollback_available'])
        self.assertEqual(json.loads((self.data / result['backup']).read_bytes()), self.initial)
        saved = json.loads(self.path.read_bytes())
        self.assertEqual(saved, config(dict(self.first, route_policy=EXACT), self.other,
                                       reserved=[self.first['id']]))
        policy = route_policy.Policy(saved['groups'][0]['route_policy'])
        self.assertTrue(policy.allows(HOST, 443))
        for name in (DENIED, OTHER, '1.2.3.4', 'sub.' + HOST):
            self.assertFalse(policy.allows(name, 443))
        self.cli('apply', *self.args, *self.approvals(plan), error='stale_plan')
        noop = self.cli('plan', *self.args)
        self.assertEqual(noop['changes'], 0)
        self.assertFalse(self.cli('apply', *self.args, '--confirm', noop['plan_id'])['applied'])
        undo = self.cli('rollback-plan', *self.target, child=True)
        self.assertEqual(undo['policy'], BASE)
        self.cli('rollback', *self.target, *self.approvals(plan), error='stale_plan')
        self.cli('rollback', *self.target, '--confirm', undo['plan_id'], error='policy_confirmation_required')
        self.cli('rollback', *self.target, *self.approvals(undo), child=True)
        self.assertEqual(json.loads(self.path.read_bytes()), self.initial)
        self.cli('rollback-plan', *self.target, error='rollback_unavailable')
        events = self.journal.read_text()
        self.assertNotIn('example.test', events)
        self.assertNotIn('private-fixture', events)
        self.assertEqual([json.loads(line)['event'] for line in events.splitlines()],
                         ['allowlist_from_usage.apply', 'allowlist_from_usage.rollback'])

    def test_mandatory_approvals_and_changed_inputs(self):
        initial = self.path.read_bytes()
        plan = self.cli('plan', *self.args)
        ids = self.approvals(plan)
        self.cli('apply', *self.args, error='confirmation_required')
        self.cli('apply', *self.args, *ids[:2], error='policy_confirmation_required')
        self.cli('apply', *self.args, *ids[:3], plan['plan_id'], error='stale_policy')
        self.cli('apply', *self.target[:-1], self.other['id'], *self.query, *ids, error='stale_plan')
        self.cli('apply', *self.args, '--exclude', 'unrelated.example.test', *ids, error='stale_plan')
        self.log.write_text(json.dumps(self.rows + [self.rows[0]]))
        self.cli('apply', *self.args, *ids, error='stale_plan')
        self.log.write_text(json.dumps(self.rows))
        self.assertEqual(self.path.read_bytes(), initial)
        self.path.write_bytes(initial + b'\n')
        self.cli('apply', *self.args, *ids, error='stale_plan')
        self.assertFalse((self.data / group_plan.BACKUPS).exists())
        self.assertFalse(self.journal.exists())

    def test_selection_only_narrows_and_filters_are_additive(self):
        self.cli('plan', *self.args[:-2], error='selection_required')
        self.cli('plan', *self.args, '--min-count', '3', error='not_eligible')
        for host in (DENIED, 'unknown.example.org', 'gmail.com', 'missing.example.test'):
            self.cli('plan', *self.args[:-1], host, error='not_eligible')
        block = self.data / 'block.json'
        block.write_text(json.dumps(domain_blocklist.Blocklist([HOST]).document()))
        self.cli('plan', *self.args, '--blocklist', str(block), error='not_eligible')
        block.write_text(json.dumps(dict(schema=1, rules=[])))
        self.cli('plan', *self.args, '--base', str(block), error='not_eligible')
        self.cli('plan', *self.args, '--exclude', '*.example.test', error='not_eligible')
        self.cli('plan', *self.args, '--group', self.other['id'], error='invalid_arguments')
        del self.first['route_policy']
        self.path.write_text(json.dumps(self.initial))
        self.cli('plan', *self.args, error='existing_policy_required')

    def test_lock_journal_and_stale_rollback(self):
        plan = self.cli('plan', *self.args)
        with exclusive_lock(self.data / group_plan.LOCK):
            self.cli('plan', *self.args, error='gui_or_manager_busy')
            self.cli('apply', *self.args, *self.approvals(plan), error='gui_or_manager_busy')
        result = self.apply()
        self.cli('rollback-plan', *self.target[:-1], self.other['id'], error='stale_rollback')
        undo = self.cli('rollback-plan', *self.target)
        backup = self.data / result['backup']
        before = backup.read_bytes()
        backup.write_bytes(before + b' ')
        self.cli('rollback', *self.target, *self.approvals(undo), error='stale_rollback')
        backup.write_bytes(before)
        installed = self.path.read_bytes()
        self.path.write_bytes(installed + b' ')
        self.cli('rollback-plan', *self.target, error='stale_rollback')
        self.assertEqual(self.path.read_bytes(), installed + b' ')

    def test_failed_verification_restores_original_and_preserves_external_edits(self):
        before = self.path.read_bytes()
        args = ['apply', *self.args, *self.approvals(self.cli('plan', *self.args))]
        with patch.object(group_plan, '_verify', return_value=False):
            self.cli(*args, error='verification_failed')
        self.assertEqual(before, self.path.read_bytes())
        args = ['apply', *self.args, *self.approvals(self.cli('plan', *self.args))]

        def concurrent(*_):
            self.path.write_bytes(before + b' ')
            return False

        with patch.object(group_plan, '_verify', side_effect=concurrent):
            self.cli(*args, error='config_changed')
        self.assertEqual(before + b' ', self.path.read_bytes())
        self.assertFalse(self.journal.exists())

    def test_corrupted_journal_does_not_claim_undo_or_write_unreviewed_settings(self):
        with patch.object(desktop, 'journal', return_value={}):
            result = self.apply()
        self.assertFalse(result['journaled'])
        self.assertFalse(result['rollback_available'])
        self.assertEqual(json.loads((self.data / result['backup']).read_bytes()), self.initial)
        self.cli('rollback-plan', *self.target, error='rollback_unavailable')
        self.path.write_text(json.dumps(dict(self.initial, unexpected='fixture')))
        self.cli('plan', *self.args, error='invalid_config')

    @unittest.skipIf(sys.platform == 'win32', 'symlink privilege needed')
    def test_refuses_linked_journal_or_backup(self):
        self.journal.symlink_to(self.log)
        self.cli('plan', *self.args, error='unsafe_storage')
        self.journal.unlink()
        self.assertEqual(json.loads(self.log.read_bytes()), self.rows)
        result = self.apply()
        backup = self.data / result['backup']
        moved = backup.rename(backup.with_suffix('.orig'))
        backup.symlink_to(moved)
        self.cli('rollback-plan', *self.target, error='unsafe_storage')

    def test_original_export_still_works_and_cannot_approve_apply(self):
        preview = self.cli(*self.query)
        output = self.data / 'export.json'
        self.cli(*self.query, '--output', str(output), '--confirm', preview['preview_id'])
        self.assertEqual(json.loads(output.read_bytes()), EXACT)
        self.cli('apply', *self.args, '--confirm', preview['preview_id'], error='stale_plan')
        self.assertEqual(json.loads(self.path.read_bytes()), self.initial)
