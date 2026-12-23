"""Private CLI queue under a local synthetic signed release and simulated HTTPS."""
import io
import json
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__
from proxy_workbench.base import i18n
from proxy_workbench.sites.regions import presets as region_presets
from tests.proxies.jobs import test_quick_pause164 as pause
from tests.sites.regions import test_region_presets137 as signed


class RegionalSearch(unittest.TestCase):
    cli = pause.ProtectedPlan.cli
    start = pause.ProtectedPlan.start
    resume = pause.ProtectedPlan.resume
    write = signed.RegionalPresetTests.write
    payload = signed.RegionalPresetTests.payload
    install = signed.RegionalPresetTests.install

    def setUp(self):
        pause.ProtectedPlan.setUp(self)
        self.secret = Ed25519PrivateKey.generate()
        self.key = self.secret.public_key().public_bytes_raw().hex()
        self.package = self.plan.with_suffix('.json')
        self.data = self.home
        self.options = {'timeout': 2, 'rate': 60, 'workers': 1, 'max_bytes': 2048, 'request_profile': 'workbench'}
        self.now = int(time.time())
        self.install(7)
        self.flags = ['--region-preset', 'de', '--region-key', self.key, '--region-revision', '7', '--confirm-region']
        self.base[self.base.index('--workers') + 1] = '3'
        self.conn.execute("""UPDATE profiles SET config=json_set(config,'$.timeout',6,'$.max_bytes',8192)
                            WHERE id='fixture'""")
        self.conn.commit()
        self.seen = []
        self.answer = lambda i, s: 200

    def client(self, proxy, config):
        self.seen.append((config['timeout'], config['max_bytes'], config['request_profile']))
        return pause.ProtectedPlan.client(self, proxy, config)

    def test_signed_limits_and_unchanged_profile_across_interruption(self):
        with patch.object(i18n, 'LANG', 'ru'):
            planned = self.start(*self.flags, '--plan-only', '--max-items', '5', '--protocol', 'http', expected=0)
        self.assertFalse(self.calls)
        pin = planned['region']
        self.assertEqual((pin['country'], pin['revision'], pin['warning']), ('DE', 7, 'Проверьте лимиты.'))
        self.assertEqual(pin['effective'], self.options)
        pointer = self.plan.read_text()
        self.assertEqual(json.loads(pointer)['schema'], 'quick-find/3')
        key = planned['job_id']
        for sensitive in (self.key, 'owner1.', 'Review', 'Проверьте'):
            self.assertNotIn(sensitive, pointer + self.store.job(key).scope.canonical())
        self.assertNotIn(self.key, json.dumps(planned))
        self.answer = lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private')
        with patch.object(i18n, 'LANG', 'en'):
            first = self.resume(*self.flags)
        self.assertEqual(first['region']['warning'], 'Review the limits.')
        self.assertEqual((first['job_id'], first['requests'], first['found']), (key, 8, 1))
        self.assertEqual((first['limits']['rate'], first['limits']['workers']), (60, 1))
        self.assertEqual((first['protocol'], first['countries'], first['eligible']), ('http', [], 5))
        self.assertEqual(first['stop_reason'], 'NETWORK_UNCERTAIN')
        self.assertFalse(first['can_advance'])
        self.answer = lambda i, s: 200
        time.sleep(.04)
        final = self.resume(*self.flags, expected=0)
        self.assertEqual((final['job_id'], final['found'], final['requests']), (key, 3, 12))
        self.assertEqual(final['budget_remaining']['requests'], 20)
        self.assertEqual(final['budget_remaining']['bytes'], 32768 - final['bytes'])
        self.assertLess(final['budget_remaining']['seconds'], first['budget_remaining']['seconds'])
        self.assertEqual(self.calls, [(i, s) for i in (1, 2) for s in (1, 2)])
        self.assertEqual(set(self.seen), {(2, 2048, 'workbench')})
        self.assertEqual(self.plan.read_text(), pointer)
        cfg = json.loads(self.conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()[0])
        self.assertEqual((cfg['timeout'], cfg['max_bytes']), (6, 8192))
        self.resume(*self.flags, expected=0)
        self.assertFalse(self.calls)

    def test_looser_policy_keeps_stricter_profile_and_cli_limits(self):
        self.options.update(timeout=20, rate=100, workers=32, max_bytes=32768)
        self.install(8)
        self.flags[-2] = '8'
        done = self.start(*self.flags, '--rate', '50', '--want', '1', '--max-bytes', '5000', expected=0)
        self.assertEqual(done['region']['effective'], dict(self.options, timeout=6, max_bytes=8192, rate=50, workers=1))
        self.assertEqual(done['limits']['bytes'], 5000)
        self.assertEqual(set(self.seen), {(6, 8192, 'workbench')})

    def test_response_ceiling_on_each_request_even_with_larger_queue_budget(self):
        self.answer = lambda i, s: httpx.Response(200, content=b'x' * 4096)
        result = self.start(*self.flags, '--want', '1', '--max-items', '1')
        self.assertEqual((result['requests'], result['bytes'], result['found']), (2, 4096, 0))
        self.assertEqual(result['budget_remaining']['bytes'], 32768 - 4096)

    def test_authorized_revision_does_not_override_a_changed_checkpoint(self):
        key = self.start(*self.flags, '--plan-only', expected=0)['job_id']
        state = self.store.checkpoint(key, 'execution')['state']
        self.store.save_checkpoint(key, 'execution', dict(state, requests=1))
        self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'plan_checkpoint_changed')
        self.assertFalse(self.calls)

    def test_require_exact_approval_without_changing_request_metadata(self):
        for fields in (self.flags[:-1], self.flags[2:], self.flags + ['--confirm-region'],
                       self.flags + ['--region-preset=NL'], ['--confirm-region']):
            self.assertEqual(self.start(*fields, expected=2)['error'], 'region_confirmation_required')
        self.cli(2, *self.base, *self.flags)
        self.cli(2, *self.base, '--cached-only', *self.flags)
        self.cli(2, *self.base, '--plan', str(self.plan), *self.flags)
        self.assertEqual(self.start(*self.flags[:-2], '6', '--confirm-region', expected=2)['error'], 'revision_changed')
        self.options.update(request_profile='minimal')
        self.install(8)
        self.flags[-2] = '8'
        self.assertEqual(self.start(*self.flags, expected=2)['error'], 'region_request_profile_mismatch')
        self.assertFalse(self.calls or self.plan.exists() or self.store.jobs())

    def test_missing_approval_expiry_substitution_and_update_preserve_saved_plan(self):
        key = self.start(*self.flags, '--plan-only', expected=0)['job_id']
        before = self.store.checkpoint(key, 'execution')
        self.assertEqual(self.resume(expected=2)['error'], 'region_confirmation_required')
        self.assertEqual(self.resume(*self.flags[:-1], expected=2)['error'], 'region_confirmation_required')
        self.assertEqual(self.resume('--region-preset', 'NL', *self.flags[2:], expected=2)['error'],
                         'region_policy_changed')
        self.assertEqual(self.resume(*self.flags, '--advance', key, expected=2)['error'], 'cannot_advance')
        with patch.object(time, 'time', return_value=self.now + 600):
            self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'expired')
        self.install(8)
        self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'revision_changed')
        self.flags[-2] = '8'
        self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'region_policy_changed')
        self.assertEqual(self.store.checkpoint(key, 'execution'), before)
        self.assertFalse(self.calls)

    def test_approval_cannot_be_added_to_existing_nonregional_plan(self):
        self.start('--plan-only', expected=0)
        self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'region_policy_changed')
        self.assertFalse(self.calls)
        self.resume(expected=0)

    def test_tampered_signature_or_local_publisher_pin(self):
        self.start(*self.flags, '--plan-only', expected=0)
        pin = self.home / 'region-publisher.pub'
        pin.write_text('0' * 64)
        self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'invalid_publisher')
        pin.write_text(self.key)
        release = region_presets._latest(self.home / 'region-presets')
        release.write_bytes(release.read_bytes().replace(b'Review', b'Change'))
        self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'invalid_signature')
        self.assertFalse(self.calls)

    def test_update_between_targets_stops_before_second_attempt(self):
        key = self.start(*self.flags, '--plan-only', expected=0)['job_id']

        def update(i, service):
            self.install(8)
            return 200

        self.answer = update
        self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'revision_changed')
        self.assertEqual(self.calls, [(0, 1)])
        self.assertEqual(self.store.checkpoint(key, 'execution')['state']['requests'], 1)
        self.assertEqual(self.store.job(key).state, 'paused')
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))

    def test_no_downgrade_and_no_new_budget_after_429(self):
        self.answer = lambda i, s: 429
        first = self.start(*self.flags)
        self.assertEqual(first['recovery']['status'], 'rate')
        original = self.plan.read_bytes()
        self.plan.write_bytes(original.replace(b'quick-find/3', b'quick-find/2'))
        self.assertEqual(self.resume(expected=2)['error'], 'plan_changed')
        self.plan.write_bytes(original)
        self.assertEqual(self.resume(*self.flags)['budget_remaining'], first['budget_remaining'])
        self.assertFalse(self.calls)

    def test_reject_incompatible_body_rule_before_saving_anything(self):
        self.conn.execute("""UPDATE profiles SET config=json_set(config,'$.targets[0].min_body_bytes',4096)
                            WHERE id='fixture'""")
        self.conn.commit()
        self.assertEqual(self.start(*self.flags, '--plan-only', expected=2)['error'], 'region_incompatible_profile')
        self.assertFalse(self.calls or self.plan.exists() or self.store.jobs())

    def test_same_revision_replaced_with_another_valid_file(self):
        self.start(*self.flags, '--plan-only', expected=0)
        folder = self.home / 'region-presets'
        folder.rename(self.home / 'previous')
        self.options.update(timeout=1)
        self.install(7)
        self.assertEqual(self.resume(*self.flags, expected=2)['error'], 'region_policy_changed')
        self.assertFalse(self.calls)

    def test_cli_process_and_crash_charge_use_the_smaller_per_response_ceiling(self):
        def run(*cmd):
            return subprocess.run([sys.executable, '-B', *cmd, *self.flags], capture_output=True, timeout=30, check=False)

        common = ['quick-find', '--data', str(self.home), '--json']
        planned = run('-m', 'proxy_workbench', *common, *self.base, '--plan', str(self.plan),
                      '--pause-on-interruption', '--plan-only')
        self.assertEqual(planned.returncode, 0, planned.stderr)
        command = """
import os
from proxy_workbench import __main__; from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
async def stop(*args):
    os._exit(92)
with offline_network():
    proxytool.check_proxy = stop
    raise SystemExit(__main__.main())
"""
        stopped = run('-c', command, *common, '--resume', str(self.plan))
        self.assertEqual(stopped.returncode, 92, stopped.stderr)
        result = self.resume(*self.flags, expected=0)
        self.assertEqual(result['job_id'], json.loads(planned.stdout)['job_id'])
        self.assertTrue(result['conservative'])
        self.assertEqual((result['requests'], result['bytes']), (8, 2 * 2048 + 12))
        self.assertEqual(self.resume(*self.flags, expected=0)['bytes'], result['bytes'])
        self.assertFalse(self.calls)

    def test_plain_result_separates_warning_from_endpoint_list(self):
        with patch.object(i18n, 'LANG', 'en'), redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(['quick-find', '--data', str(self.home), *self.base, '--plan', str(self.plan),
                                  '--pause-on-interruption', *self.flags])
        self.assertEqual(code, 0)
        self.assertIn('DE r7 — Review the limits.', err.getvalue())
        self.assertEqual(out.getvalue().splitlines(), self.proxies[:3])
        self.assertNotIn(self.key, out.getvalue() + err.getvalue())
