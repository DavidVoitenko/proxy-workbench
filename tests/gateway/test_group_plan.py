"""Offline plan/apply of declarative group port settings. No listener ever starts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway, group_plan, group_ports
from proxy_workbench.base import maintenance
from tests.support.offline_guard import offline_network


class GroupPlanTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(self.home, 0o700)
        self.files = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.home / 'exports').mkdir()
        # Any attempt to open a listener fails the test loudly.
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener')))
        manager = group_ports.GroupPorts(self.home)
        first = manager.action(dict(action='save', name='Germany', port=18901, country='DE'))['groups']
        self.de = first[0]['id']
        later = manager.action(dict(action='save', name='States', port=18902, tag='work',
                                    limit_bytes=1000, period='day'))['groups']
        self.us = next(group['id'] for group in later if group['id'] != self.de)
        manager.action(dict(action='policy-set', id=self.us,
                            policy=dict(schema=1, rules=[dict(match='example.test', action='allow')])))
        manager.close()
        self.config = self.home / group_ports.CONFIG

    def doc(self):
        return json.loads(self.config.read_text(encoding='utf-8'))

    def group(self, identifier):
        return next(group for group in self.doc()['groups'] if group['id'] == identifier)

    def write(self, payload, name='groups.yaml'):
        path = self.files / name
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding='utf-8')
        return path

    def desired(self, *groups):
        return group_plan.read_desired(self.write(dict(schema=1, groups=list(groups))))

    def refuse(self, code, call, *args):
        with self.assertRaises(group_plan.PlanError) as caught:
            call(*args)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_plan_is_read_only_and_apply_writes_backup_and_keeps_other_state(self):
        before = self.config.read_bytes()
        us_before = self.group(self.us)
        desired = self.desired(dict(id=self.de, name='Germany fast', port=18911, country=' at '))
        preview = group_plan.plan(self.home, desired)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse((self.home / group_plan.LOCK).exists())
        self.assertFalse((self.home / group_plan.BACKUPS).exists())
        self.assertEqual(preview['changes'][0]['changes'],
                         {'name': {'from': 'Germany', 'to': 'Germany fast'},
                          'port': {'from': 18901, 'to': 18911}, 'country': {'from': 'DE', 'to': 'AT'}})
        self.assertEqual((preview['untouched'], preview['unchanged']), (1, 0))

        result = group_plan.apply(self.home, desired, preview['plan_id'])
        self.assertTrue(result['applied'])
        backup = self.home / result['backup']
        self.assertEqual(backup.read_bytes(), before)
        if os.name != 'nt':
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            self.assertEqual(backup.parent.stat().st_mode & 0o777, 0o700)
        edited = self.group(self.de)
        self.assertEqual((edited['name'], edited['port'], edited['country']), ('Germany fast', 18911, 'AT'))
        self.assertEqual(self.group(self.us), us_before)
        reopened = group_ports.GroupPorts(self.home)
        self.addCleanup(reopened.close)
        self.assertFalse(any(group['running'] for group in reopened.status()['groups']))
        # The same file now has nothing left to do.
        again = group_plan.plan(self.home, desired)
        self.assertEqual(again['changes'], [])
        self.assertEqual(group_plan.apply(self.home, desired, again['plan_id'])['applied'], False)

    def test_stale_or_missing_confirmation_changes_nothing(self):
        desired = self.desired(dict(id=self.de, name='Renamed'))
        preview = group_plan.plan(self.home, desired)
        self.refuse('confirmation_required', group_plan.apply, self.home, desired, 'yes')
        self.refuse('stale_plan', group_plan.apply, self.home, desired, '0' * 64)
        other = self.desired(dict(id=self.de, name='Other'))
        self.refuse('stale_plan', group_plan.apply, self.home, other, preview['plan_id'])
        # Somebody else edits the config between plan and apply.
        manager = group_ports.GroupPorts(self.home)
        manager.action(dict(action='save', id=self.us, name='Foreign'))
        manager.close()
        changed = self.config.read_bytes()
        self.refuse('stale_plan', group_plan.apply, self.home, desired, preview['plan_id'])
        self.assertEqual(self.config.read_bytes(), changed)
        self.assertFalse((self.home / group_plan.BACKUPS).exists())

    def test_running_gui_lock_refuses_apply(self):
        desired = self.desired(dict(id=self.de, name='Renamed'))
        preview = group_plan.plan(self.home, desired)
        before = self.config.read_bytes()
        with maintenance.exclusive_lock(self.home / group_plan.LOCK):
            self.refuse('gui_or_manager_busy', group_plan.apply, self.home, desired, preview['plan_id'])
        self.assertEqual(self.config.read_bytes(), before)
        self.assertTrue(group_plan.apply(self.home, desired, preview['plan_id'])['applied'])

    def test_file_validation_refuses_unsafe_or_ambiguous_input(self):
        de = self.de
        bad = {
            'json_subset_required': f'schema: 1\ngroups:\n  - id: {de}\n',
            'duplicate_field': '{"schema":1,"groups":[],"groups":[]}',
            'invalid_json': '{"schema":1,"groups":[{"id":"%s","max_latency":NaN}]}' % de,
            'invalid_document': '{"schema":2,"groups":[]}',
        }
        for code, text in bad.items():
            self.refuse(code, group_plan.read_desired, self.write(text))
        self.refuse('invalid_document', group_plan.parse_desired, dict(schema=True, groups=[]))
        self.refuse('duplicate_group', group_plan.parse_desired,
                    dict(schema=1, groups=[dict(id=de), dict(id=de, name='x')]))
        for field, value in (('used_bytes', 0), ('members', ['http://127.0.0.1:1']),
                             ('route_policy', None), ('selection', None), ('host', '0.0.0.0'), ('running', True)):
            error = self.refuse('unsupported_field', group_plan.parse_desired,
                                dict(schema=1, groups=[dict(id=de, **{field: value})]))
            self.assertEqual(error.index, 0)
        self.refuse('secret_in_file', group_plan.parse_desired,
                    dict(schema=1, groups=[dict(id=de, name='http://user:fixture@192.0.2.1:8080')]))
        self.refuse('file_too_large', group_plan.read_desired, self.write(' ' * (group_plan.MAX_BYTES + 1)))
        link = self.files / 'link.json'
        link.symlink_to(self.write(dict(schema=1, groups=[])))
        self.refuse('invalid_file', group_plan.read_desired, link)
        for item, code in ((dict(id='f' * 16, name='New'), 'unknown_group'),
                           (dict(id=de, port=True), 'invalid_group'),
                           (dict(id=de, port=70000), 'invalid_group'),
                           (dict(id=de, max_latency=1.5), 'invalid_group'),
                           (dict(id=de, protocol='vless'), 'invalid_group'),
                           (dict(id=de, limit_bytes=-1), 'invalid_group'),
                           (dict(id=de, port=18902), 'duplicate_port')):
            self.refuse(code, group_plan.plan, self.home, self.desired(item))

    def test_port_swap_is_ordered_without_an_intermediate_conflict(self):
        desired = self.desired(dict(id=self.de, port=18902), dict(id=self.us, port=18901))
        preview = group_plan.plan(self.home, desired)
        self.assertEqual(preview['steps'], 3)
        group_plan.apply(self.home, desired, preview['plan_id'])
        self.assertEqual((self.group(self.de)['port'], self.group(self.us)['port']), (18902, 18901))

    def test_failed_save_rolls_back_to_the_backup(self):
        before = self.config.read_bytes()
        desired = self.desired(dict(id=self.de, name='A'), dict(id=self.us, name='B'))
        preview = group_plan.plan(self.home, desired)
        original = group_ports.GroupPorts._write
        calls = []

        def flaky(manager, *args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise group_ports.GroupPortError('storage_failed')
            return original(manager, *args, **kwargs)

        with patch.object(group_ports.GroupPorts, '_write', flaky):
            self.refuse('storage_failed', group_plan.apply, self.home, desired, preview['plan_id'])
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(len(list((self.home / group_plan.BACKUPS).iterdir())), 1)
        with patch.object(group_plan, '_verify', return_value=False):
            self.refuse('verification_failed', group_plan.apply, self.home, desired, preview['plan_id'])
        self.assertEqual(self.config.read_bytes(), before)

    def test_budget_edit_keeps_usage_and_charges_an_open_reservation(self):
        doc = self.doc()
        for group in doc['groups']:
            if group['id'] == self.us:
                group.update(used_bytes=400, period_start=None)
        doc['reserved'] = [self.us]
        self.config.write_text(json.dumps(doc), encoding='utf-8')
        desired = self.desired(dict(id=self.us, limit_bytes=5000))
        preview = group_plan.plan(self.home, desired)
        self.assertTrue(preview['changes'][0]['usage_kept'])
        group_plan.apply(self.home, desired, preview['plan_id'])
        edited = self.group(self.us)
        # The interrupted session's full old limit stays charged, never reset.
        self.assertEqual((edited['limit_bytes'], edited['used_bytes']), (5000, 1000))
        self.assertEqual(self.doc()['reserved'], [])

    def test_damaged_config_and_open_folder_are_refused(self):
        desired = self.desired(dict(id=self.de, name='Renamed'))
        if os.name != 'nt':
            os.chmod(self.home, 0o777)
            self.refuse('data_not_private', group_plan.plan, self.home, desired)
            os.chmod(self.home, 0o700)
        doc = self.doc()
        doc['groups'][0]['port'] = 'x'
        damaged = json.dumps(doc)
        self.config.write_text(damaged, encoding='utf-8')
        self.refuse('invalid_config', group_plan.plan, self.home, desired)
        self.refuse('invalid_config', group_plan.apply, self.home, desired, 'a' * 64)
        self.assertEqual(self.config.read_text(encoding='utf-8'), damaged)

    def cli(self, *args, error=False):
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.group_plan', *map(str, args)],
                                cwd=Path(__file__).resolve().parents[2], text=True,
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        return json.loads(result.stderr if error else result.stdout), result

    def test_export_filters_are_intersected_and_do_not_change_the_source(self):
        before = self.config.read_bytes()
        for filters, identifier in [(('--group', 'Germany'), self.de), (('--tag', 'WORK'), self.us),
                                    (('--group', 'states', '--tag', 'work'), self.us)]:
            data, _ = self.cli('export', '--data', self.home, *filters)
            self.assertEqual([entry['id'] for entry in data['groups']], [identifier])
            self.assertEqual(self.cli('plan', '--data', self.home, self.write(data))[0]['changes'], [])
        refused, _ = self.cli('export', '--data', self.home, '--group', 'Germany', '--tag', 'work', error=True)
        self.assertEqual(refused, {'error': 'no_matching_groups'})
        refused, raw = self.cli('export', '--data', self.home, '--tag', 'fixture@private', error=True)
        self.assertEqual(refused, {'error': 'invalid_filter'})
        self.assertNotIn('fixture', raw.stdout + raw.stderr)
        self.assertEqual(self.config.read_bytes(), before)

    def test_cli_export_plan_apply_and_quiet_errors(self):
        exported, _ = self.cli('export', '--data', self.home)
        self.assertEqual({group['id'] for group in exported['groups']}, {self.de, self.us})
        self.assertFalse(any(set(group) - {'id', *group_plan.SAFE_FIELDS} for group in exported['groups']))
        for group in exported['groups']:
            if group['id'] == self.de:
                group['tag'] = 'travel'
        source = self.write(exported, 'pool.yml')
        preview, _ = self.cli('plan', '--data', self.home, source)
        self.assertEqual(len(preview['changes']), 1)
        self.assertEqual(self.cli('apply', '--data', self.home, source, '--confirm', '0' * 64, error=True)[0],
                         {'error': 'stale_plan'})
        applied, _ = self.cli('apply', '--data', self.home, source, '--confirm', preview['plan_id'])
        self.assertTrue(applied['applied'])
        self.assertEqual(self.group(self.de)['tag'], 'travel')
        secret = self.write(dict(schema=1, groups=[dict(id=self.de, tag='http://user:fixture@192.0.2.1:1')]))
        error, raw = self.cli('plan', '--data', self.home, secret, error=True)
        self.assertEqual(error, {'error': 'secret_in_file'})
        self.assertNotIn('192.0.2.1', raw.stdout + raw.stderr)
        self.assertNotIn('fixture', raw.stdout + raw.stderr)


if __name__ == '__main__':
    unittest.main()
