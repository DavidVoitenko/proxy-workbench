"""Synthetic approval plans and serial receipts only. Guest code runs in the VM."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, SCRIPT, capture, console

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import pool_plan, prepare


POOL_CHECK = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_pool_check', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'provider_before 2', b'rx_start 48', b'tx_start 48', b'rx_a 374', b'tx_a 475',
    b'marker_first matched', b'unauthorized_update rejected', b'provider_after 1',
    b'rx_provider 374', b'tx_provider 475', b'rx_b 648', b'tx_b 850', b'marker_remaining matched',
    b'if_after_provider 107', b'pid_after_provider 43702', b'controller_provider verified',
    b'last_admission stop_required', b'core_exit clean', b'tun_removed 1', b'procs_after clean',
    b'listeners_after none', b'routes_restored 1', b'dns_restored 1', b'fds_after 4',
    b'direct_after unreachable', b'cleanup 1', b'done 1',
)


class PoolCheckTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_plan_uses_real_approval_and_materializes_only_the_recorded_members(self):
        with patch.object(pool_plan, 'refresh', wraps=pool_plan.refresh) as updates:
            files = prepare.pool_check_files('a' * 32, 'b' * 32)
        self.assertEqual(updates.call_count, 3)
        self.assertEqual(files['pool-decision'], b'pool_stop_required')
        self.assertFalse(updates.call_args.args[0]._approved)
        initial = json.loads(files['pool-before.json'])['proxies']
        self.assertEqual([(item['server'], item['port']) for item in initial],
                         [('127.0.0.1', 19881), ('127.0.0.1', 19882)])
        self.assertEqual(json.loads(files['pool-after.json'])['proxies'], initial[1:])
        self.assertEqual(files['pool-after.names'].decode(), initial[1]['name'])
        config = json.loads(files['config.json'])
        self.assertEqual(config['external-controller'], '127.0.0.1:0')
        self.assertEqual(config['rules'][-1], 'MATCH,REJECT')
        self.assertFalse(config['allow-lan'])
        self.assertFalse(config['dns']['enable'])

    def test_no_image_if_refresh_never_requires_stop_or_mode_is_mixed(self):
        with patch.object(pool_plan, 'refresh', return_value=pool_plan.UpdateStatus.APPLIED):
            with self.assertRaisesRegex(ValueError, 'pool_stop_missing'):
                prepare.pool_check_files('a' * 32, 'b' * 32)
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, pool_check=True, dns_check=True)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(None, None, None, pool_check=1)

    def test_serial_contract_and_redacted_cli(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = home / 'serial'
        for status, raw in (
            (0, capture(POOL_CHECK, b'\r\n')),
            (1, capture(POOL_CHECK).replace(b'if_after_provider 107', b'if_after_provider 108')),
            (1, capture(POOL_CHECK).replace(b'pid_after_provider 43702', b'pid_after_provider 2')),
            (2, capture(POOL_CHECK) + PREFIX + b'fail PRIVATE\n'),
        ):
            path.write_bytes(raw)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--pool-check', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertEqual(report['pool_check_verified'], status == 0)
            for marker in ('PRIVATE', '43702', NONCE, 'PWBTEST', '127.0.0.1', 'exit-'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertEqual(report['admission_plan'], 'offline_replay')
                self.assertEqual(report['approved_counts'], [2, 1])
                self.assertEqual(report['markers_delivered'], 2)
                self.assertEqual((report['guest_tun_rx_bytes'], report['guest_tun_tx_bytes']), (600, 802))
                self.assertTrue(report['cleanup_confirmed'] and report['stop_on_expiry'])

    def test_reject_incomplete_reordered_or_contradictory_evidence(self):
        def reject(raw):
            self.assertFalse(console.verify_console(raw, NONCE, pool_check=True)['experiment_complete'])

        raw = capture(POOL_CHECK)
        reject(capture())
        reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        self.assertFalse(console.verify_console(raw, NONCE, pool_check=True, auth_check=True)['experiment_complete'])
        self.assertFalse(console.verify_console(raw, NONCE)['experiment_complete'])
        for index in range(len(POOL_CHECK)):
            reject(capture(POOL_CHECK[:index] + POOL_CHECK[index + 1:]))
            reject(capture(POOL_CHECK[:index + 1] + POOL_CHECK[index:]))
        for old, new in ((b'provider_after 1', b'provider_after 2'),
                         (b'unauthorized_update rejected', b'unauthorized_update applied'),
                         (b'last_admission stop_required', b'last_admission renewed'),
                         (b'core_exit clean', b'core_exit killed'), (b'tun_removed 1', b'tun_removed 0'),
                         (b'fds_after 4', b'fds_after 5'), (b'rx_b 648', b'rx_b 375'),
                         (b'tx_a 475', b'tx_a 48'), (b'marker_remaining matched', b'marker_remaining absent')):
            reject(raw.replace(old, new))
