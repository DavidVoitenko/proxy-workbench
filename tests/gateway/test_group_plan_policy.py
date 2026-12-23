"""Plan ordered destination rules offline, with a second explicit approval."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_plan as plans, group_ports
from proxy_workbench.base import route_policy
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_metrics import IDS, config, group


FIRST, SECOND = IDS['settled'], IDS['held']
TARGET = '9' * 64
DENY = dict(match='admin.demo.invalid', action='block')
ALLOW = dict(match='*.demo.invalid', action='allow')


def policy(*rules):
    return dict(schema=1, rules=list(rules))


class PolicyPlans(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(group_ports.gateway, 'Background', side_effect=AssertionError('listener')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'desired.yaml'
        self.path = self.home / group_ports.CONFIG
        self.first = group('settled', 8101, target_id=TARGET, limit_bytes=8000, used_bytes=700,
                           spent_until=86400, route_policy=policy(DENY, ALLOW), pool_id='', tag='')
        self.second = group('held', 8102, pool_id='', tag='')
        del self.second['route_policy']
        self.path.write_text(json.dumps(config(self.first, self.second, reserved=[FIRST])), encoding='utf-8')

    def write(self, *groups):
        self.file.write_text(json.dumps(dict(schema=1, groups=list(groups))), encoding='utf-8')
        return self.file

    def cli(self, command, *args, status=0):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'group-plan', command,
                                 *map(str, args)], cwd=Path(__file__).resolve().parents[2],
                                capture_output=True, timeout=30, text=True)
        self.assertEqual(result.returncode, status, result.stderr)
        for marker in ('demo.invalid', TARGET, 'fixture-secret', 'deadbeefdeadbeef', '192.0.2.'):
            self.assertNotIn(marker, result.stdout + result.stderr)
        return json.loads(result.stderr if status == 2 else result.stdout)

    def test_cli_mixed_plan_requires_two_current_confirmations_and_reopens(self):
        path = self.write(dict(id=FIRST, name='Changed', port=8102, destinations=policy(ALLOW, DENY)),
                          dict(id=SECOND, port=8101, destinations=policy()))
        initial = self.path.read_bytes()
        check = self.cli('check', '--strict', path)
        self.assertTrue(check['ok'])
        self.assertIn(dict(code='policy_change', field='destinations', indexes=[0, 1]), check['unverified'])
        args = ['--data', self.home, path]
        report = self.cli('plan', *args)
        self.assertEqual(report['steps'], 5)
        old, fresh = [entry['changes']['destinations'] for entry in report['changes']]
        self.assertEqual(old['from'], old['to'])
        self.assertEqual(old['edits'], [
            {'position': 1, 'from': 'block', 'to': 'allow', 'match_changed': True},
            {'position': 2, 'from': 'allow', 'to': 'block', 'match_changed': True}])
        self.assertEqual((fresh['from']['default'], fresh['to']['default']), ('allow', 'block'))
        main, approval = report['plan_id'], report['policy_id']
        self.assertNotEqual(main, approval)
        args.extend(['--confirm', main])
        self.assertEqual(self.cli('apply', *args, status=2), {'error':'policy_confirmation_required'})
        self.assertEqual(self.cli('apply', *args, '--approve-policy', main, status=2), {'error':'stale_policy'})
        self.assertFalse((self.home / plans.BACKUPS).exists())
        self.assertEqual(self.path.read_bytes(), initial)
        args.extend(['--approve-policy', approval])
        applied = self.cli('apply', *args)
        self.assertEqual(applied['changed'], 2)
        self.assertEqual((self.home / applied['backup']).read_bytes(), initial)
        self.assertEqual(self.cli('apply', *args, status=2), {'error':'stale_plan'})
        with closing(group_ports.GroupPorts(self.home)) as manager:
            for identifier, result in [(FIRST, 'allow'), (SECOND, 'block')]:
                decision = manager.action(dict(action='policy-test', id=identifier, target='admin.demo.invalid'))
                self.assertEqual(decision['action'], result)
            self.assertFalse(manager._listeners)
        saved = json.loads(self.path.read_bytes())
        self.assertEqual(saved['reserved'], [FIRST])
        self.assertEqual(saved['groups'], [
            dict(self.first, name='Changed', port=8102, route_policy=policy(ALLOW, DENY)),
            dict(self.second, port=8101, route_policy=policy())])
        exported = self.cli('export', '--data', self.home)
        self.assertTrue(all('destinations' not in row and 'route_policy' not in row for row in exported['groups']))
        repeated = self.cli('plan', '--data', self.home, path)
        self.assertEqual(repeated['changes'], [])
        self.assertNotIn('policy_id', repeated)

    def test_same_destination_normalizes_but_changed_match_requires_approval(self):
        normal = policy(dict(DENY, match='ADMIN.demo.invalid.'), ALLOW)
        desired = plans.read_desired(self.write(dict(id=FIRST, destinations=normal, max_latency=90)))
        report = plans.plan(self.home, desired)
        self.assertNotIn('policy_id', report)
        self.assertEqual(report['steps'], 1)
        plans.apply(self.home, desired, report['plan_id'])
        self.assertEqual(json.loads(self.path.read_bytes())['groups'][0], dict(self.first, max_latency=90))

        desired = plans.read_desired(self.write(dict(id=FIRST, destinations=policy(
            dict(DENY, match='api.demo.invalid'), ALLOW))))
        report = plans.plan(self.home, desired)
        self.assertEqual(report['steps'], 1)
        edits = report['changes'][0]['changes']['destinations']['edits']
        self.assertEqual(edits, [{'position':1, 'from':'block', 'to':'block', 'match_changed':True}])
        initial = self.path.read_bytes()
        desired['groups'][0]['destinations']['rules'][0]['match'] = 'another.demo.invalid'
        current = plans.plan(self.home, desired)
        for plan_id, failure in [(report['plan_id'], 'stale_plan'), (current['plan_id'], 'stale_policy')]:
            with self.assertRaisesRegex(plans.PlanError, failure):
                plans.apply(self.home, desired, plan_id, approve_policy=report['policy_id'])
        self.assertEqual(self.path.read_bytes(), initial)

    def test_no_clear_secret_target_override_or_yaml_code(self):
        initial = self.path.read_bytes()
        for value in (None, '', json.dumps(policy()), {}, dict(schema=True, rules=[]),
                      policy(dict(ALLOW, action='direct')), policy(dict(DENY, extra='unknown')),
                      policy(dict(DENY, match='https://demo.invalid/list')),
                      policy(dict(ALLOW, match='192.0.2.7/24')),
                      policy(*([ALLOW] * (route_policy.MAX_RULES + 1)))):
            report = plans.check(self.write(dict(id=FIRST, destinations=value)))
            self.assertIn(dict(code='invalid_policy', field='destinations', index=0), report['errors'])
            with self.assertRaisesRegex(plans.PlanError, 'invalid_policy'):
                plans.read_desired(self.file)
        for field in ('target_id', 'selection', 'route_policy', 'used_bytes', 'reserved'):
            with self.assertRaisesRegex(plans.PlanError, 'unsupported_field'):
                plans.plan(self.home, dict(groups=[dict(id=FIRST, destinations=policy(), **{field:''})]))
        self.write(dict(id=FIRST, destinations=policy(
            dict(ALLOW, match='http://user:fixture-secret@192.0.2.5:8080'))))
        self.assertEqual(self.cli('check', self.file, status=1)['errors'][0]['code'], 'secret_in_file')
        self.assertEqual(self.cli('plan', '--data', self.home, self.file, status=2), {'error':'secret_in_file'})
        self.write(dict(id=FIRST, destinations=policy(ALLOW)))
        duplicate = self.file.read_text().replace('"action": "allow"', '"action":"block","action":"allow"')
        self.file.write_text(duplicate)
        self.assertIn(dict(code='duplicate_field', field='destinations', index=0, nested=True),
                      plans.check(self.file)['errors'])
        with self.assertRaisesRegex(plans.PlanError, 'duplicate_field'):
            plans.read_desired(self.file)
        self.file.write_text('!!python/object/apply:fixture []')
        self.assertEqual(plans.check(self.file)['errors'][0]['code'], 'json_subset_required')
        self.assertEqual(self.path.read_bytes(), initial)

    def test_policy_failure_or_wrong_order_rolls_back_every_ordinary_change(self):
        desired = plans.read_desired(self.write(dict(id=FIRST, port=8199, destinations=policy(ALLOW, DENY))))
        report = plans.plan(self.home, desired)
        before = self.path.read_bytes()
        action = group_ports.GroupPorts.action
        for failure in ('storage_failed', 'verification_failed'):
            seen = []

            def fail_or_ignore(manager, payload):
                seen.append(payload['action'])
                if payload['action'] == 'policy-set':
                    if failure == 'storage_failed':
                        raise group_ports.GroupPortError(failure)
                    return {}
                return action(manager, payload)

            with patch.object(group_ports.GroupPorts, 'action', fail_or_ignore), self.assertRaisesRegex(plans.PlanError, failure):
                plans.apply(self.home, desired, report['plan_id'], approve_policy=report['policy_id'])
            self.assertEqual(seen, ['save', 'policy-set'])
            self.assertEqual(self.path.read_bytes(), before)
