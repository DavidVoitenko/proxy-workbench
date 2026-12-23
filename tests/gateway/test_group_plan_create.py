"""Offline declarative creation of stopped group ports, with a separate approval receipt."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as cli
from proxy_workbench.gateway import server as gateway, group_plan, group_ports
from proxy_workbench.base import maintenance, route_policy
from tests.support.offline_guard import offline_network


DE = '0123456789abcdef'
US = 'fedcba9876543210'
NL = '1111222233334444'
FR = '5555666677778888'
TARGET = '9' * 64
DENY = dict(match='admin.demo.invalid', action='block')
ALLOW = dict(match='*.demo.invalid', action='allow')


def policy(*rules):
    return dict(schema=1, rules=list(rules))


class GroupPlanCreateTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.addCleanup(self.guard.collect_children)
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(self.home, 0o700)
        (self.home / 'exports').mkdir()
        self.files = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.home / group_ports.CONFIG
        self.seed_existing()

    def seed_existing(self):
        first = dict(
            id=DE, name='Germany', port=18901, protocol='all', country='DE',
            max_latency=0, tag='', pool_id='', limit_bytes=None, period='total',
            selection=None, used_bytes=0, period_start=None,
        )
        second = dict(
            id=US, name='States', port=18902, protocol='http', country='US',
            max_latency=450, tag='work', pool_id='pool-us', limit_bytes=8000, period='day',
            selection=[DE], target_id=TARGET, used_bytes=700, period_start=86400, spent_until=86400,
            route_policy=policy(DENY, ALLOW),
        )
        self.config.write_text(json.dumps(dict(schema=1, groups=[first, second], reserved=[US])), encoding='utf-8')

    def doc(self):
        return json.loads(self.config.read_text(encoding='utf-8'))

    def group(self, identifier):
        return next(item for item in self.doc()['groups'] if item['id'] == identifier)

    def write(self, payload, name='desired.yaml'):
        path = self.files / name
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding='utf-8')
        return path

    def desired(self, *groups):
        return group_plan.read_desired(self.write(dict(schema=1, groups=list(groups))))

    def refuse(self, code, call, *args, **kwargs):
        with self.assertRaises(group_plan.PlanError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def cli(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'group-plan', *map(str, args)],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        for marker in ('demo.invalid', TARGET, 'fixture-secret', '192.0.2.', '198.51.100.'):
            self.assertNotIn(marker, result.stdout + result.stderr)
        return json.loads(result.stderr if status == 2 else result.stdout), result

    def test_full_create_lifecycle_and_idempotent_repeat(self):
        before = self.config.read_bytes()
        us_before = self.group(US)
        path = self.write(dict(schema=1, groups=[
            dict(id=DE, tag='eu'),
            dict(id=NL, create=True, name='Netherlands', port=18903, country=' nl ', protocol='socks5',
                 max_latency=350, tag='fast', pool_id='pool-nl', limit_bytes=4096, period='month'),
        ]))

        check_report, _ = self.cli('check', '--strict', path)
        self.assertTrue(check_report['ok'])
        self.assertEqual(check_report['warnings'], [])
        self.assertIn(dict(code='group_exists', field='id', indexes=[0]), check_report['unverified'])
        self.assertIn(dict(code='group_create', field='create', indexes=[1]), check_report['unverified'])
        self.assertIn(dict(code='port_unique_with_current', field='port', indexes=[1]), check_report['unverified'])

        preview, _ = self.cli('plan', '--data', self.home, path)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse((self.home / group_plan.LOCK).exists())
        self.assertFalse((self.home / group_plan.BACKUPS).exists())
        self.assertEqual((preview['created'], preview['unchanged'], preview['untouched'], preview['steps']),
                         (1, 0, 1, 2))
        self.assertNotIn('policy_id', preview)
        create_entry = next(item for item in preview['changes'] if item['id'] == NL)
        self.assertEqual(create_entry['action'], 'create')
        self.assertTrue(create_entry['stopped'])
        self.assertEqual(create_entry['changes']['country'], {'from': None, 'to': 'NL'})
        self.assertEqual(create_entry['changes']['port'], {'from': None, 'to': 18903})

        plan_id = preview['plan_id']
        create_id = preview['create_id']
        self.assertNotEqual(plan_id, create_id)

        err, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id, status=2)
        self.assertEqual(err, {'error': 'create_confirmation_required'})
        err, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id,
                          '--approve-create', plan_id, status=2)
        self.assertEqual(err, {'error': 'stale_create'})
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse((self.home / group_plan.BACKUPS).exists())

        applied, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id,
                              '--approve-create', create_id)
        self.assertEqual(applied['applied'], True)
        self.assertEqual((applied['changed'], applied['created']), (2, 1))
        backup = self.home / applied['backup']
        self.assertEqual(backup.read_bytes(), before)
        if os.name != 'nt':
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            self.assertEqual(backup.parent.stat().st_mode & 0o777, 0o700)

        saved = self.doc()
        self.assertEqual(saved['reserved'], [US])
        self.assertEqual(self.group(US), us_before)
        self.assertEqual(self.group(DE)['tag'], 'eu')
        self.assertEqual(self.group(NL), dict(
            id=NL, name='Netherlands', port=18903, protocol='socks5', country='NL',
            max_latency=350, tag='fast', pool_id='pool-nl', limit_bytes=4096, period='month',
            selection=None, used_bytes=0, period_start=None,
        ))

        with closing(group_ports.GroupPorts(self.home)) as manager:
            status = manager.status()
            self.assertFalse(any(item['running'] for item in status['groups']))
            self.assertFalse(manager._listeners)

        # Replaying old confirmation receipts fails cleanly.
        err, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id,
                          '--approve-create', create_id, status=2)
        self.assertEqual(err, {'error': 'stale_plan'})

        # Re-planning the exact same file is now a no-op with no create_id.
        repeated, _ = self.cli('plan', '--data', self.home, path)
        self.assertEqual(repeated['changes'], [])
        self.assertEqual((repeated['unchanged'], repeated['steps']), (2, 0))
        self.assertNotIn('create_id', repeated)
        self.assertNotIn('created', repeated)
        noop, _ = self.cli('apply', '--data', self.home, path, '--confirm', repeated['plan_id'])
        self.assertEqual((noop['applied'], noop['changed'], noop['created'], noop['backup']),
                         (False, 0, 0, None))

        exported, _ = self.cli('export', '--data', self.home)
        self.assertEqual({item['id'] for item in exported['groups']}, {DE, US, NL})
        self.assertTrue(all(set(item) == {'id', *group_plan.SAFE_FIELDS} for item in exported['groups']))

    def test_create_in_empty_folder_and_rollback_deletes_new_config(self):
        fresh = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(fresh, 0o700)
        (fresh / 'exports').mkdir()
        config_path = fresh / group_ports.CONFIG
        self.assertFalse(config_path.exists())

        desired = self.desired(
            dict(id=NL, create=True, name='Netherlands', port=18911),
            dict(id=FR, create=True, name='France', port=18912, tag='eu'),
        )
        preview = group_plan.plan(fresh, desired)
        self.assertEqual((preview['created'], preview['steps'], preview['untouched']), (2, 2, 0))
        self.assertFalse(config_path.exists())

        original_write = group_ports.GroupPorts._write
        calls = []

        def flaky_write(manager, *args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise group_ports.GroupPortError('storage_failed')
            return original_write(manager, *args, **kwargs)

        with patch.object(group_ports.GroupPorts, '_write', flaky_write):
            self.refuse('storage_failed', group_plan.apply, fresh, desired,
                        preview['plan_id'], approve_create=preview['create_id'])
        self.assertFalse(config_path.exists())

        with patch.object(group_plan, '_verify', return_value=False):
            self.refuse('verification_failed', group_plan.apply, fresh, desired,
                        preview['plan_id'], approve_create=preview['create_id'])
        self.assertFalse(config_path.exists())

        result = group_plan.apply(fresh, desired, preview['plan_id'], approve_create=preview['create_id'])
        self.assertEqual(result, dict(applied=True, plan_id=preview['plan_id'], changed=2, created=2, backup=None))
        self.assertTrue(config_path.is_file())
        with closing(group_ports.GroupPorts(fresh)) as manager:
            status = manager.status()
            self.assertEqual({item['id'] for item in status['groups']}, {NL, FR})
            self.assertFalse(any(item['running'] for item in status['groups']))

        again = group_plan.plan(fresh, desired)
        self.assertEqual(again['changes'], [])
        self.assertNotIn('create_id', again)

    def test_create_with_destinations_requires_both_approvals_and_rolls_back(self):
        before = self.config.read_bytes()
        path = self.write(dict(schema=1, groups=[
            dict(id=NL, create=True, name='Netherlands', port=18903,
                 destinations=policy(DENY, ALLOW)),
        ]))
        check_report, _ = self.cli('check', '--strict', path)
        self.assertTrue(check_report['ok'])
        self.assertIn(dict(code='group_create', field='create', indexes=[0]), check_report['unverified'])
        self.assertIn(dict(code='policy_change', field='destinations', indexes=[0]), check_report['unverified'])

        report, _ = self.cli('plan', '--data', self.home, path)
        plan_id, create_id, policy_id = report['plan_id'], report['create_id'], report['policy_id']
        self.assertEqual(len({plan_id, create_id, policy_id}), 3)
        self.assertEqual((report['created'], report['steps']), (1, 1))
        dest_diff = report['changes'][0]['changes']['destinations']
        self.assertEqual((dest_diff['from']['default'], dest_diff['to']['default']), ('allow', 'block'))

        # Missing or swapped secondary receipts are refused without touching config or backups.
        err, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id, status=2)
        self.assertEqual(err, {'error': 'create_confirmation_required'})
        err, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id,
                          '--approve-create', create_id, status=2)
        self.assertEqual(err, {'error': 'policy_confirmation_required'})
        err, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id,
                          '--approve-policy', policy_id, status=2)
        self.assertEqual(err, {'error': 'create_confirmation_required'})
        err, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id,
                          '--approve-create', policy_id, '--approve-policy', create_id, status=2)
        self.assertEqual(err, {'error': 'stale_create'})
        err, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id,
                          '--approve-create', create_id, '--approve-policy', create_id, status=2)
        self.assertEqual(err, {'error': 'stale_policy'})
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse((self.home / group_plan.BACKUPS).exists())

        # A failure immediately after publication must roll back even when
        # the caller did not yet receive a successful return from _write.
        original_write = group_ports.GroupPorts._write

        def fail_after_publish(manager, identifier, group):
            original_write(manager, identifier, group)
            self.assertEqual(self.group(NL)['route_policy'], policy(DENY, ALLOW))
            raise group_ports.GroupPortError('storage_failed')

        with patch.object(group_ports.GroupPorts, '_write', fail_after_publish):
            self.refuse('storage_failed', group_plan.apply, self.home, group_plan.read_desired(path),
                        plan_id, approve_create=create_id, approve_policy=policy_id)
        self.assertEqual(self.config.read_bytes(), before)

        applied, _ = self.cli('apply', '--data', self.home, path, '--confirm', plan_id,
                              '--approve-create', create_id, '--approve-policy', policy_id)
        self.assertEqual((applied['applied'], applied['changed'], applied['created']), (True, 1, 1))

        with closing(group_ports.GroupPorts(self.home)) as manager:
            self.assertEqual(
                manager.action(dict(action='policy-test', id=NL, target='admin.demo.invalid'))['action'], 'block')
            self.assertEqual(
                manager.action(dict(action='policy-test', id=NL, target='api.demo.invalid'))['action'], 'allow')
            self.assertEqual(
                manager.action(dict(action='policy-test', id=NL, target='other.invalid'))['action'], 'block')
            self.assertFalse(manager._listeners)

        # Normalized repeat produces no create_id and no policy_id.
        normalized_path = self.write(dict(schema=1, groups=[
            dict(id=NL, create=True, name='Netherlands', port=18903,
                 destinations=policy(dict(DENY, match='ADMIN.demo.invalid.'), ALLOW)),
        ]))
        repeated, _ = self.cli('plan', '--data', self.home, normalized_path)
        self.assertEqual(repeated['changes'], [])
        self.assertNotIn('create_id', repeated)
        self.assertNotIn('policy_id', repeated)

    def test_interruption_after_first_write_never_leaves_a_new_group_unrestricted(self):
        desired = self.desired(dict(id=NL, create=True, name='Netherlands', port=18903, destinations=policy()))
        preview = group_plan.plan(self.home, desired)
        original = group_ports.GroupPorts._write

        def interrupt(manager, identifier, group):
            original(manager, identifier, group)
            raise KeyboardInterrupt

        with patch.object(group_ports.GroupPorts, '_write', interrupt), self.assertRaises(KeyboardInterrupt):
            group_plan.apply(self.home, desired, preview['plan_id'],
                             approve_create=preview['create_id'], approve_policy=preview['policy_id'])
        self.assertEqual(self.group(NL)['route_policy'], policy())
        with closing(group_ports.GroupPorts(self.home)) as manager:
            answer = manager.action(dict(action='policy-test', id=NL, target='admin.demo.invalid'))
            self.assertEqual(answer['action'], 'block')
            self.assertFalse(manager._listeners)

    def test_external_replacement_before_first_or_second_write_is_untouched(self):
        desired = self.desired(dict(id=NL, create=True, name='Netherlands', port=18903),
                               dict(id=FR, create=True, name='France', port=18904))
        original = group_ports.GroupPorts._write
        external = b'{"schema": 1, "groups": [], "reserved": []}\n'
        for empty in (True, False):
            for fail_at in (1, 2):
                with self.subTest(empty=empty, fail_at=fail_at), tempfile.TemporaryDirectory() as work:
                    home = Path(work)
                    path = home / group_ports.CONFIG
                    if not empty:
                        path.write_bytes(self.config.read_bytes())
                    preview = group_plan.plan(home, desired)
                    calls = 0

                    def replace_then_write(manager, identifier, group):
                        nonlocal calls
                        calls += 1
                        if calls == fail_at:
                            path.write_bytes(external)
                        original(manager, identifier, group)

                    with patch.object(group_ports.GroupPorts, '_write', replace_then_write), \
                            patch.object(group_plan, '_restore', side_effect=AssertionError('foreign rollback')):
                        self.refuse('config_changed', group_plan.apply, home, desired,
                                    preview['plan_id'], approve_create=preview['create_id'])
                    self.assertEqual(calls, fail_at)
                    self.assertEqual(path.read_bytes(), external)

    def test_first_write_refusal_does_not_replace_the_original(self):
        desired = self.desired(dict(id=NL, create=True, name='Netherlands', port=18903))
        preview = group_plan.plan(self.home, desired)
        original_stamp = group_ports._config_stamp(self.config)
        with patch.object(group_ports.GroupPorts, '_write', side_effect=group_ports.GroupPortError('storage_failed')):
            self.refuse('storage_failed', group_plan.apply, self.home, desired,
                        preview['plan_id'], approve_create=preview['create_id'])
        self.assertEqual(group_ports._config_stamp(self.config), original_stamp)

    def test_external_edit_after_publication_or_during_rollback_is_untouched(self):
        desired = self.desired(dict(id=DE, name='Changed'))
        external = b'{"schema": 1, "groups": [], "reserved": []}\n'
        for stage in ('verify', 'restore'):
            with self.subTest(stage=stage):
                self.seed_existing()
                preview = group_plan.plan(self.home, desired)
                original_restore = group_plan._restore

                def verify(*args):
                    if stage == 'verify':
                        self.config.write_bytes(external)
                    return False

                def replace_then_restore(*args):
                    self.config.write_bytes(external)
                    return original_restore(*args)

                with patch.object(group_plan, '_verify', verify), \
                        patch.object(group_plan, '_restore', replace_then_restore):
                    self.refuse('config_changed', group_plan.apply, self.home, desired, preview['plan_id'])
                self.assertEqual(self.config.read_bytes(), external)
                self.assertFalse(list(self.home.glob('group-ports.json.*.tmp')))

    def test_port_handoff_swap_with_create_and_port_collisions(self):
        # Existing group moves off 18901 so a new group can take 18901 cleanly.
        handoff = self.desired(
            dict(id=DE, port=18910),
            dict(id=NL, create=True, name='Netherlands', port=18901),
        )
        preview = group_plan.plan(self.home, handoff)
        self.assertEqual((preview['created'], preview['steps']), (1, 2))
        group_plan.apply(self.home, handoff, preview['plan_id'], approve_create=preview['create_id'])
        self.assertEqual((self.group(DE)['port'], self.group(NL)['port']), (18910, 18901))

        # Port swap among existing groups alongside creating a new group.
        swap_and_create = self.desired(
            dict(id=DE, port=18901),
            dict(id=NL, port=18910),
            dict(id=FR, create=True, name='France', port=18920),
        )
        preview = group_plan.plan(self.home, swap_and_create)
        self.assertEqual((preview['created'], preview['steps']), (1, 4))
        group_plan.apply(self.home, swap_and_create, preview['plan_id'], approve_create=preview['create_id'])
        self.assertEqual((self.group(DE)['port'], self.group(NL)['port'], self.group(FR)['port']),
                         (18901, 18910, 18920))

        # Colliding with an untouched existing group (US on 18902) is refused.
        self.refuse('duplicate_port', group_plan.plan, self.home,
                    self.desired(dict(id='aaaa1111bbbb2222', create=True, name='Conflict', port=18902)))

        # Two new groups claiming the same port fail both static check and plan.
        dup_path = self.write(dict(schema=1, groups=[
            dict(id='aaaa1111bbbb2222', create=True, name='One', port=18930),
            dict(id='cccc3333dddd4444', create=True, name='Two', port=18930),
        ]))
        report = group_plan.check(dup_path)
        self.assertFalse(report['ok'])
        self.assertIn(dict(code='duplicate_port', index=1, field='port', first=0), report['errors'])
        self.refuse('duplicate_port', group_plan.plan, self.home, group_plan.read_desired(dup_path))

    def test_validation_rejects_unsafe_fields_secrets_and_missing_create_requirements(self):
        before = self.config.read_bytes()

        # Unknown id without create:true or with create:false stays unknown_group.
        self.refuse('unknown_group', group_plan.plan, self.home,
                    self.desired(dict(id=NL, name='Missing flag', port=18903)))
        self.refuse('unknown_group', group_plan.plan, self.home,
                    self.desired(dict(id=NL, create=False, name='False flag', port=18903)))

        # Non-bool create and missing required fields when create:true fail check and parse_desired.
        for bad_item, expected_field in (
                (dict(id=NL, create='yes', name='NL', port=18903), 'create'),
                (dict(id=NL, create=1, name='NL', port=18903), 'create'),
                (dict(id=NL, create=True, port=18903), 'name'),
                (dict(id=NL, create=True, name='NL'), 'port'),
        ):
            report = group_plan.check(self.write(dict(schema=1, groups=[bad_item])))
            self.assertFalse(report['ok'])
            self.assertTrue(any(err['code'] == 'invalid_group' and err.get('field') == expected_field
                                for err in report['errors']), report)
            self.refuse('invalid_group', group_plan.parse_desired, dict(schema=1, groups=[bad_item]))

        # Invalid id or unsafe safe-field values when create:true.
        for bad_item in (
                dict(id='Z' * 16, create=True, name='Bad id', port=18903),
                dict(id=NL, create=True, name='', port=18903),
                dict(id=NL, create=True, name='NL', port=0),
                dict(id=NL, create=True, name='NL', port=True),
                dict(id=NL, create=True, name='NL', port=18903, protocol='vless'),
                dict(id=NL, create=True, name='NL', port=18903, limit_bytes=-1),
        ):
            self.assertFalse(group_plan.check(self.write(dict(schema=1, groups=[bad_item])))['ok'])
            self.refuse('invalid_group', group_plan.plan, self.home, dict(groups=[bad_item]))

        # Private links, target_id, counters, selections, reservations and arbitrary extra fields are forbidden.
        for field, value in (
                ('target_id', TARGET),
                ('target_id', ''),
                ('selection', [DE]),
                ('members', ['http://192.0.2.1:8080']),
                ('route_policy', policy()),
                ('used_bytes', 0),
                ('period_start', 0),
                ('spent_until', 0),
                ('reserved', []),
                ('running', True),
                ('host', '0.0.0.0'),
                ('unknown_extra', 'x'),
        ):
            doc = dict(schema=1, groups=[dict(id=NL, create=True, name='NL', port=18903, **{field: value})])
            report = group_plan.check(self.write(doc))
            self.assertFalse(report['ok'])
            self.assertTrue(any(err['code'] == 'unsupported_field' and err['index'] == 0
                                for err in report['errors']), report)
            err = self.refuse('unsupported_field', group_plan.parse_desired, doc)
            self.assertEqual(err.index, 0)

        # Credentials or proxy URLs in fields or destinations are refused without leaking.
        for secret_item in (
                dict(id=NL, create=True, name='http://user:fixture-secret@192.0.2.5:8080', port=18903),
                dict(id=NL, create=True, name='NL', port=18903,
                     destinations=policy(dict(match='http://user:fixture-secret@192.0.2.5:8080', action='allow'))),
        ):
            path = self.write(dict(schema=1, groups=[secret_item]))
            check_err, raw = self.cli('check', path, status=1)
            self.assertEqual(check_err['errors'][0]['code'], 'secret_in_file')
            self.assertNotIn('fixture-secret', raw.stdout + raw.stderr)
            plan_err, raw = self.cli('plan', '--data', self.home, path, status=2)
            self.assertEqual(plan_err, {'error': 'secret_in_file'})
            self.assertNotIn('fixture-secret', raw.stdout + raw.stderr)

        self.assertEqual(self.config.read_bytes(), before)

    def test_existing_group_with_create_true_preserves_state_and_restrictions(self):
        us_before = self.group(US)
        desired = self.desired(dict(id=US, create=True, name='States Renamed', port=18902, tag='corp'))
        preview = group_plan.plan(self.home, desired)
        self.assertNotIn('create_id', preview)
        self.assertNotIn('policy_id', preview)
        self.assertNotIn('created', preview)
        self.assertEqual(preview['changes'][0]['changes'], {
            'name': {'from': 'States', 'to': 'States Renamed'},
            'tag': {'from': 'work', 'to': 'corp'},
        })
        # Passing an unnecessary --approve-create is rejected.
        self.refuse('stale_create', group_plan.apply, self.home, desired, preview['plan_id'],
                    approve_create='a' * 64)
        group_plan.apply(self.home, desired, preview['plan_id'])
        us_after = self.group(US)
        self.assertEqual((us_after['name'], us_after['tag']), ('States Renamed', 'corp'))
        for kept in ('route_policy', 'target_id', 'selection', 'used_bytes', 'period_start', 'spent_until'):
            self.assertEqual(us_after[kept], us_before[kept])
        self.assertEqual(self.doc()['reserved'], [US])

    def test_stale_plans_gui_lock_and_rollback_preserve_existing_config(self):
        before = self.config.read_bytes()
        desired = self.desired(
            dict(id=NL, create=True, name='Netherlands', port=18903),
            dict(id=FR, create=True, name='France', port=18904),
        )
        preview = group_plan.plan(self.home, desired)

        # File edited after plan -> stale_plan.
        modified = self.desired(
            dict(id=NL, create=True, name='Netherlands', port=18903),
            dict(id=FR, create=True, name='France', port=18905),
        )
        self.refuse('stale_plan', group_plan.apply, self.home, modified,
                    preview['plan_id'], approve_create=preview['create_id'])

        # GUI lock held -> gui_or_manager_busy.
        with maintenance.exclusive_lock(self.home / group_plan.LOCK):
            self.refuse('gui_or_manager_busy', group_plan.apply, self.home, desired,
                        preview['plan_id'], approve_create=preview['create_id'])
        self.assertEqual(self.config.read_bytes(), before)

        # Config changed externally after plan -> stale_plan.
        manager = group_ports.GroupPorts(self.home)
        manager.action(dict(action='save', id=DE, tag='external'))
        manager.close()
        changed = self.config.read_bytes()
        self.refuse('stale_plan', group_plan.apply, self.home, desired,
                    preview['plan_id'], approve_create=preview['create_id'])
        self.assertEqual(self.config.read_bytes(), changed)

        # Re-plan, then simulate failure on second create and on verification -> exact rollback.
        preview = group_plan.plan(self.home, desired)
        original_write = group_ports.GroupPorts._write
        calls = []

        def flaky(manager_obj, *args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise group_ports.GroupPortError('storage_failed')
            return original_write(manager_obj, *args, **kwargs)

        with patch.object(group_ports.GroupPorts, '_write', flaky):
            self.refuse('storage_failed', group_plan.apply, self.home, desired,
                        preview['plan_id'], approve_create=preview['create_id'])
        self.assertEqual(self.config.read_bytes(), changed)

        with patch.object(group_plan, '_verify', return_value=False):
            self.refuse('verification_failed', group_plan.apply, self.home, desired,
                        preview['plan_id'], approve_create=preview['create_id'])
        self.assertEqual(self.config.read_bytes(), changed)

        # Verify top-level __main__ CLI entry handles check without --data.
        with patch.object(sys, 'stdout', new=tempfile.TemporaryFile('w+')):
            code = cli.main(['group-plan', 'check', str(self.write(dict(
                schema=1, groups=[dict(id=NL, create=True, name='Netherlands', port=18903)])))])
        self.assertEqual(code, 0)


if __name__ == '__main__':
    unittest.main()
