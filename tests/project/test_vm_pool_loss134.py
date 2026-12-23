"""Fresh TCP loss evidence in the diskless guest. No guest program runs here."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.project.test_vm_pool_check import POOL_CHECK, pool_plan, prepare


LOSS = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_pool_loss', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'provider_before 2', b'observer armed', b'rx_start 48', b'tx_start 48', b'rx_a 322', b'tx_a 423',
    b'marker_first matched', b'rx_site_start 322', b'tx_site_start 423', b'rx_site_end 603', b'tx_site_end 798',
    b'site_status 403', b'rx_same_start 603', b'tx_same_start 798', b'rx_same_end 929', b'tx_same_end 1225',
    b'site_provider unchanged', b'marker_same matched', b'rx_failure_start 929', b'tx_failure_start 1225',
    b'rx_failure_end 1093', b'tx_failure_end 1548', b'failed_request_bytes 0', b'endpoint_failure tcp_refused',
    b'survivor_auth verified', b'provider_after 1', b'if_after_provider 107', b'pid_after_provider 43702',
    b'controller_provider verified', b'rx_provider 1093', b'tx_provider 1548', b'rx_b 1367', b'tx_b 1923',
    b'marker_new_request matched', b'direct_deliveries 0', b'if_after_final 107', b'pid_after_final 43702',
    b'controller_final verified', b'core_exit clean', b'tun_removed 1', b'procs_after clean',
    b'listeners_after none', b'routes_restored 1', b'dns_restored 1', b'fds_after 4',
    b'direct_after unreachable', b'cleanup 1', b'done 1',
)


class PoolLossTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_only_the_two_original_members_are_staged(self):
        with patch.object(pool_plan, 'refresh', side_effect=AssertionError('unexpected expiry replay')):
            files = prepare.pool_check_files('a' * 32, 'b' * 32, live=True)
        self.assertIn('pool-observer', files)
        self.assertFalse({'pool-decision', 'pool-after.json', 'pool-after.names'} & files.keys())
        proxies = json.loads(files['pool-before.json'])['proxies']
        self.assertEqual([(p['server'], p['port']) for p in proxies], [('127.0.0.1', 19881), ('127.0.0.1', 19882)])
        for row, line in zip(proxies, files['approved-members'].decode().splitlines(), strict=True):
            port, name, item = line.split(' ', 2)
            self.assertEqual((int(port), name, json.loads(item)), (row['port'], row['name'], row))
        self.assertEqual(files['initial-pins'].decode().splitlines(), [
            hashlib.sha256(files['pool-before.json']).hexdigest() + '  approved.json',
            hashlib.sha256(files['approved-members']).hexdigest() + '  approved-members',
        ])
        self.assertEqual(json.loads(files['config.json'])['rules'][-1], 'MATCH,REJECT')
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, pool_check=True, pool_loss=True)

    def test_live_and_expiry_receipts_cannot_substitute_for_each_other(self):
        self.assertFalse(console.verify_console(capture(POOL_CHECK), NONCE, pool_loss=True)['experiment_complete'])
        self.assertFalse(console.verify_console(capture(LOSS), NONCE, pool_check=True)['experiment_complete'])

    def test_live_report_requires_same_process_interface_and_cleanup(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(LOSS, b'\r\n')
        for status, data in ((0, raw), (1, raw.replace(b'if_after_provider 107', b'if_after_provider 108')),
                             (1, raw.replace(b'pid_after_final 43702', b'pid_after_final 2')),
                             (2, raw + PREFIX + b'fail PRIVATE\n')):
            path.write_bytes(data)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--pool-loss', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['pool_loss_verified'], status == 0)
            for marker in ('PRIVATE', NONCE, '43702', 'PWBTEST', '127.0.0.1', 'exit-'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertEqual(report['decision_source'], 'guest_observer')
                self.assertEqual(report['approved_counts'], [2, 1])
                self.assertEqual(report['endpoint_error'], 'ECONNREFUSED')
                self.assertFalse(report['failed_request_replayed_on_survivor'])
                self.assertTrue(report['site_exit_unchanged'] and report['new_request_delivered'])

    def test_no_timeout_missing_control_wrong_trigger_or_unconfirmed_update(self):
        def reject(raw):
            self.assertFalse(console.verify_console(raw, NONCE, pool_loss=True)['experiment_complete'])

        raw = capture(LOSS)
        for i in range(len(LOSS)):
            reject(capture(LOSS[:i] + LOSS[i + 1:]))
            reject(capture(LOSS[:i + 1] + LOSS[i:]))
        for old, new in ((b'site_provider unchanged', b'site_provider switched'),
                         (b'marker_same matched', b'marker_same absent'),
                         (b'endpoint_failure tcp_refused', b'endpoint_failure timeout'),
                         (b'endpoint_failure tcp_refused', b'endpoint_failure http_403'),
                         (b'failed_request_bytes 0', b'failed_request_bytes 1'),
                         (b'survivor_auth verified', b'survivor_auth unknown'),
                         (b'tx_failure_end 1548', b'tx_failure_end 1225'),
                         (b'rx_site_end 603', b'rx_site_end 323'),
                         (b'direct_deliveries 0', b'direct_deliveries 1'),
                         (b'provider_after 1', b'provider_after 2'),
                         (b'marker_new_request matched', b'marker_new_request absent')):
            reject(raw.replace(old, new))
