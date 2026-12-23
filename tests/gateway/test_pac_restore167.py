"""Reversible migration with synthetic local inputs through the public CLI."""
import hashlib
import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.gateway import group_ports
from proxy_workbench.base import maintenance


SOURCE = b'''function FindProxyForURL(url, host) {
  if (host === "news.example" || host === "gmail.com") return "PROXY pin.example:8080";
}'''
PREVIOUS = {'schema': 1, 'rules': [
    {'match': 'news.example', 'action': 'block'},
    {'match': '*.example.test', 'action': 'allow'},
    {'match': '192.0.2.0/24', 'action': 'allow'},
]}


class PACRestoreTests(unittest.TestCase):
    def setUp(self):
        for name in ('socket', 'getaddrinfo'):
            self.enterContext(patch.object(socket, name, side_effect=AssertionError('unexpected network')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home / 'local.pac'
        self.source.write_bytes(SOURCE)
        urls = self.home / 'urls.txt'
        urls.write_text('https://news.example/private\n\nhttps://old.example.test/\nhttps://gmail.com/\n')
        self.rules = self.home / 'rules.json'
        self.backup = self.home / 'previous.json'
        manager = self.manager()
        self.id = manager.action(dict(action='save', name='Private', port=8981))['groups'][0]['id']
        self.group = ['--data', self.home, '--group', self.id]
        self.preview = ['from-pac', '--pac', self.source, '--confirm-sha256', hashlib.sha256(SOURCE).hexdigest(),
                        '--urls-file', urls, '--approved-proxy', 'http://pin.example:8080', *self.group]

    def manager(self):
        manager = group_ports.GroupPorts(self.home)
        self.addCleanup(manager.close)
        return manager

    def cli(self, *args, error=None):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = __main__.main(['route-policy', *map(str, args)])
        self.assertEqual(status, 2 if error else 0, err.getvalue())
        self.assertEqual(out.getvalue() if error else err.getvalue(), '')
        report = err.getvalue() if error else out.getvalue()
        for value in ('example', 'gmail.com', 'private', str(self.home), self.id):
            self.assertNotIn(value, report)
        if error:
            self.assertEqual(json.loads(report), {'error': error})
        return json.loads(report)

    def plan(self):
        review = self.cli(*self.preview)
        pin = ['--confirm-policy-sha256', review['policy_sha256']]
        self.cli(*self.preview, *pin, '--save-destinations', self.rules)
        return ['import', self.rules, *self.group, *pin, '--expect-revision', review['current_revision'],
                '--backup', self.backup]

    def migrate(self):
        result = self.cli(*self.plan())
        self.assertEqual(result['backup_sha256'], hashlib.sha256(self.backup.read_bytes()).hexdigest())
        if os.name == 'posix':
            self.assertEqual(self.backup.stat().st_mode & 0o077, 0)
        return ['restore', self.backup, *self.group, '--confirm-backup-sha256', result['backup_sha256']]

    def test_compare_and_restore_ordered_rules(self):
        manager = self.manager()
        manager.action(dict(action='policy-set', id=self.id, policy=PREVIOUS))
        before = manager.path.read_bytes()
        plan = self.cli(*self.preview)
        self.assertEqual(manager.path.read_bytes(), before)
        self.assertEqual(plan['summary'], dict(newly_allowed=1, newly_blocked=1, unchanged=1))
        self.assertIn('1 newly blocked', plan['message'])
        self.assertEqual([row['input_line'] for row in plan['rows']], [1, 3, 4])
        self.assertEqual([row['previous']['rule'] for row in plan['rows']], [1, 2, None])
        self.assertEqual(plan['rows'][2]['previous']['reason'], 'personal_only')
        self.assertEqual(plan['rows'][2]['change'], 'unchanged')
        undo = self.migrate()
        self.assertEqual(self.cli(*self.preview)['summary']['unchanged'], 3)
        self.assertEqual(self.cli(*undo), dict(saved=True, restored=True, rule_count=3))
        self.assertEqual(self.manager().action(dict(action='policy-get', id=self.id))['policy'], PREVIOUS)
        self.assertFalse(self.manager().status()['groups'][0]['running'])
        self.cli(*undo, error='policy_revision_mismatch')

    def test_restore_unrestricted_and_empty_distinctly(self):
        for count, reason in [(None, 'unrestricted'), (0, 'default_block')]:
            with self.subTest(count=count):
                if count == 0:
                    self.manager().action(dict(action='policy-set', id=self.id, policy=dict(schema=1, rules=[])))
                self.rules = self.home / f'rules-{count}.json'
                self.backup = self.home / f'previous-{count}.json'
                review = self.cli(*self.preview)
                self.assertEqual(review['previous_rule_count'], count)
                self.assertEqual(review['rows'][0]['previous']['reason'], reason)
                undo = self.migrate()
                self.assertEqual(self.cli(*undo)['rule_count'], count)
                self.assertEqual(self.cli(*self.preview)['current_revision'], review['current_revision'])

    def test_failed_or_stale_import_does_not_replace_rules(self):
        apply = self.plan()
        manager = self.manager()
        before = manager.path.read_bytes()
        self.cli(*apply[:-2], error='backup_requires_revision_and_policy_pin')
        self.cli(*apply[:-4], *apply[-2:], error='backup_requires_revision_and_policy_pin')
        with maintenance.exclusive_lock(self.home / 'gui-instance.lock'):
            self.cli(*apply, error='gui_or_manager_busy')
        self.assertFalse(self.backup.exists())
        self.backup.write_bytes(b'preserve')
        self.cli(*apply, error='backup_exists')
        self.assertEqual(self.backup.read_bytes(), b'preserve')
        self.assertEqual(manager.path.read_bytes(), before)
        manager.action(dict(action='policy-set', id=self.id, policy=PREVIOUS))
        before = manager.path.read_bytes()
        self.cli(*apply[:-1], self.home / 'unused.json', error='policy_revision_mismatch')
        self.assertFalse((self.home / 'unused.json').exists())
        self.assertEqual(manager.path.read_bytes(), before)

    def test_refuse_modified_foreign_or_stale_backup(self):
        undo = self.migrate()
        manager = self.manager()
        other = manager.action(dict(action='save', name='Second', port=8982))['groups'][1]['id']
        manager.action(dict(action='policy-set', id=other, policy=json.loads(self.rules.read_bytes())))
        before = manager.path.read_bytes()
        self.cli(*(other if arg == self.id else arg for arg in undo), error='policy_revision_mismatch')
        with maintenance.exclusive_lock(self.home / 'gui-instance.lock'):
            self.cli(*undo, error='gui_or_manager_busy')
        raw = self.backup.read_bytes()
        self.backup.write_bytes(raw + b' ')
        self.cli(*undo, error='backup_pin_mismatch')
        damaged = raw.replace(b'"previous": null', b'"previous": null, "previous": null')
        self.backup.write_bytes(damaged)
        self.cli(*undo[:-1], hashlib.sha256(damaged).hexdigest(), error='invalid_backup')
        self.backup.write_bytes(raw)
        self.assertEqual(manager.path.read_bytes(), before)
        manager.action(dict(action='policy-set', id=self.id, policy=PREVIOUS))
        before = manager.path.read_bytes()
        self.cli(*undo, error='policy_revision_mismatch')
        self.assertEqual(manager.path.read_bytes(), before)

    def test_require_complete_comparison_and_local_files(self):
        self.cli(*self.preview[:-2], error='specify_data_and_group')
        self.cli(*self.preview[:-4], *self.group[-2:], error='specify_data_and_group')
        apply = self.plan()
        before = self.manager().path.read_bytes()
        self.cli(*apply[:-1], 'relative.json', error='local_file_required')
        self.cli(*apply[:-1], self.home / '..' / self.home.name / 'other.json', error='backup_failed')
        self.cli(*apply[:-1], self.home / 'absent' / 'other.json', error='backup_failed')
        self.rules.write_bytes(self.rules.read_bytes() + b' ')
        self.cli(*apply, error='policy_pin_mismatch')
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.manager().path.read_bytes(), before)

    @unittest.skipIf(os.name == 'nt', 'Creating Windows symlinks may require privileges')
    def test_linked_inputs_and_outputs_are_rejected(self):
        apply = self.plan()
        linked = self.home / 'linked'
        linked.symlink_to(self.home, target_is_directory=True)
        self.cli(*apply[:-1], linked / 'previous.json', error='backup_failed')
        self.cli('import', linked / self.rules.name, *apply[2:], error='local_policy_required')
        self.assertFalse(self.backup.exists())
        result = self.cli(*apply)
        before = self.manager().path.read_bytes()
        self.cli('restore', linked / self.backup.name, *self.group,
                 '--confirm-backup-sha256', result['backup_sha256'], error='local_backup_required')
        self.assertEqual(self.manager().path.read_bytes(), before)

    def test_large_valid_group_backup_is_restorable(self):
        domain = '.'.join(['a' * 60] * 4)
        policy = dict(schema=1, rules=[dict(match=f'{n}.{domain}', action='allow') for n in range(256)])
        self.manager().action(dict(action='policy-set', id=self.id, policy=policy))
        undo = self.migrate()
        self.assertGreater(self.backup.stat().st_size, 64 * 1024)
        self.assertEqual(self.cli(*undo)['rule_count'], 256)
        self.assertEqual(self.manager().action(dict(action='policy-get', id=self.id))['policy'], policy)
