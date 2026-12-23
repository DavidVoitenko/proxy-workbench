"""Offline node-port checks and Android export from interleaved owner sources."""
from contextlib import nullcontext
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_androidpool219 as pool, test_nodes201 as nodes, test_remote231 as remote


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class MixedPool(unittest.TestCase):
    prepare = remote.PrivateLists.prepare
    cli = remote.PrivateLists.cli
    apply = remote.PrivateLists.apply
    interrupt = remote.PrivateLists.interrupt

    def setUp(self):
        remote.PrivateLists.setUp(self)
        self.bodies = [pool.FIRST.encode(), (pool.SECOND + '#Office\n' + nodes._VLESS).encode(),
                       pool.FIRST.encode(), pool.SECOND.encode()]
        self.prepare()
        self.conf.write_bytes(self.bodies[0])
        self.paths[2].write_bytes(self.bodies[2])
        self.options = self.options[4:8] + ['--add-conf', str(self.paths[2])] + self.options[-4:]
        self.out = self.home / 'android'
        self.get = self.enterContext(patch.object(corporate_pac_fetch, 'download',
            side_effect=lambda host, resource, limit: self.bodies[self.resources.index(resource)]))
        self.listener = self.enterContext(patch.object(node_port, '_listener',
            side_effect=lambda *a: nullcontext((SimpleNamespace(poll=lambda: None), 12345))))

    def select(self, receipt, order='2,1'):
        self.mode = ['--from-check', receipt, '--android-pool', order, '--output', str(self.out)]

    def checked(self):
        result = self.apply(self.apply(self.cli()))
        self.select(result['checked_receipt'])
        for mock in (self.listener, self.probe, self.get):
            mock.reset_mock()
        return result

    def export(self, plan, expected=0):
        return self.cli('--confirm-owner', '--confirm-credentials', '--confirm-device-pool',
                        '--confirm', plan['confirm'], expected=expected)

    def test_order_origins_approvals_and_only_selected_credentials(self):
        before = set(self.home.iterdir())
        result = self.checked()
        review = self.cli()
        self.assertEqual(review['expires_at'], result['expires_at'])
        self.assertEqual((review['pool_rows'], review['connections_to_nodes']), ([2, 1], 0))
        self.assertFalse(review['destination_rules_included'])
        self.get.assert_not_called()
        plan = self.apply(review)
        self.assertEqual(self.apply(review, expected=2)['code'], 'confirmation_used')
        self.assertEqual((plan['requests'], plan['direct_gets']), (2, 2))
        self.assertEqual(plan['rows'], [
            dict(row=2, protocol='trojan', source=2, source_row=1, duplicates=[dict(source=4, source_row=1)]),
            dict(row=1, protocol='trojan', source=1, source_row=1, duplicates=[dict(source=3, source_row=1)])])
        grants = ['--confirm-owner', '--confirm-credentials', '--confirm-device-pool']
        for omitted in grants:
            reply = self.cli('--confirm', plan['confirm'], *(v for v in grants if v != omitted), expected=2)
            self.assertEqual(reply['code'], 'confirmation_required')
        self.assertEqual(self.get.call_count, 2)
        self.probe.assert_not_called()
        done = self.export(plan)
        self.assertEqual(done['state'], 'exported')
        self.assertEqual(done['rows'], [result['rows'][1], result['rows'][0]])
        self.assertEqual(self.get.call_count, 4)
        self.assertEqual([call.args[2].port for call in self.listener.call_args_list], [18443, 443])
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], ['owner.invalid'] * 2)
        saved = self.out / 'pool.txt'
        self.assertEqual(list(self.out.iterdir()), [saved])
        self.assertEqual(saved.read_bytes(), pool.EXPORT)
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        for marker in set(self.home.iterdir()) - before - {self.out}:
            self.assertEqual(marker.read_bytes(), b'')
        self.mode = ['--from-check', result['checked_receipt'], '--serve', '1']
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')

    def test_subscription_first_and_single_passed_row_from_partial_receipt(self):
        self.conf.write_text('https://' + self.hosts[0] + self.resources[0] + '\n')
        self.options = ['--subscription-host', self.hosts[0], '--fetch-sha256', remote.digest(self.bodies[0]),
                        *self.options]
        result = self.interrupt()
        self.select(result['checked_receipt'])
        self.assertEqual(self.cli(expected=2)['code'], 'row_not_passed')
        self.select(result['checked_receipt'], '1')
        self.assertEqual(self.export(self.apply(self.cli()))['state'], 'exported')
        self.assertEqual((self.out / 'pool.txt').read_text(), pool.FIRST + '\n')
        self.mode = ['--resume', result['resume']]
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')

    def test_unpassed_forged_expired_and_incompatible_rows(self):
        self.probe.side_effect = [self.probe.return_value, dict(result='timeout'), self.probe.return_value]
        result = self.apply(self.apply(self.cli()), expected=1)
        receipt = result['checked_receipt']
        self.get.reset_mock()
        for order in ('1,2', '2', '1,4'):
            self.select(receipt, order)
            self.assertEqual(self.cli(expected=2)['code'], 'row_not_passed')
        self.select(receipt.replace('204-8', '200-9'))
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.select(receipt, '1,3')
        with patch('time.time', return_value=result['expires_at']):
            self.assertEqual(self.cli(expected=2)['code'], 'review_expired')
        self.get.assert_not_called()
        self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'incompatible_android_pool')
        self.assertFalse(self.out.exists())

    def test_both_approvals_bind_order_directory_and_inputs(self):
        result = self.checked()
        first = self.cli()
        plan = self.apply(first)
        self.get.reset_mock()
        original = self.mode
        for self.mode in (original[:3] + ['1,2'] + original[4:], original[:-1] + [str(self.home / 'other')]):
            for token in (first, plan):
                self.assertEqual(self.export(token, expected=2)['code'], 'review_changed')
        self.select(result['checked_receipt'])
        self.options[-1] = 'a' * 64
        self.assertEqual(self.export(plan, expected=2)['code'], 'resume_changed')
        self.options[-1] = remote.digest(self.bodies[-1])
        self.get.assert_not_called()
        self.bodies[-1] += b'\n'
        self.assertEqual(self.export(plan, expected=2)['code'], 'subscription_changed')
        self.assertEqual(self.export(plan, expected=2)['code'], 'confirmation_used')
        self.probe.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_refusal_consumes_receipt_and_never_exports_a_partial_pool(self):
        result = self.checked()
        plan = self.apply(self.cli())
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        reply = self.export(plan, expected=1)
        self.assertEqual(reply['skipped'], 0)
        self.assertNotIn('checked_receipt', reply)
        self.select(result['checked_receipt'], '2')
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.assertFalse(self.out.exists())

    def test_changed_duplicate_file_blocks_publication(self):
        self.checked()
        plan = self.apply(self.cli())
        publish = node_port.device_bundle._publish

        def changed(*args):
            self.paths[2].write_bytes(self.bodies[2] + b'\n')
            return publish(*args)

        with patch.object(node_port.device_bundle, '_publish', side_effect=changed):
            self.assertEqual(self.export(plan, expected=2)['code'], 'profile_changed')
        self.assertFalse(self.out.exists())
        self.assertFalse(list(self.home.glob('.pwb-device-*')))

    def test_mixed_pool_requires_receipt_and_cannot_start_a_port(self):
        self.select('invalid')
        original = self.mode
        for self.mode in (original[2:], original + ['--serve', '1'], original + ['--resumable'],
                          original + ['--resume', 'invalid'], original[:-2]):
            self.assertEqual(self.cli(expected=2)['code'], 'invalid_android_selection')
        self.get.assert_not_called()
        self.probe.assert_not_called()
