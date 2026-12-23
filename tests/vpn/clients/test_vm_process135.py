"""Offline inspection of synthetic process receipts and exported profiles."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.exits import Source, VpnError
from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.vpn.test_vm_socks131 import prepare


PROCESS = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_process_check', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'client_code identical', b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'alpha_pid 44901', b'beta_pid 44902',
    b'rx_deny_beta_start 48', b'tx_deny_beta_start 48', b'rx_deny_beta_end 264', b'tx_deny_beta_end 319',
    b'deny_beta rejected', b'rx_allow_alpha_start 264', b'tx_allow_alpha_start 319',
    b'rx_allow_alpha_end 590', b'tx_allow_alpha_end 642', b'allow_alpha delivered',
    b'identity_1 confirmed', b'if_after_pair_1 107', b'pid_after_pair_1 43702', b'controller_pair_1 verified',
    b'allowlist reversed',
    b'rx_deny_alpha_start 590', b'tx_deny_alpha_start 642', b'rx_deny_alpha_end 806', b'tx_deny_alpha_end 913',
    b'deny_alpha rejected', b'rx_allow_beta_start 806', b'tx_allow_beta_start 913',
    b'rx_allow_beta_end 1132', b'tx_allow_beta_end 1236', b'allow_beta delivered',
    b'identity_2 confirmed', b'if_after_pair_2 107', b'pid_after_pair_2 43702', b'controller_pair_2 verified',
    b'alpha_final 44901', b'beta_final 44902', b'direct_deliveries 0', b'core_exit clean', b'tun_removed 1',
    b'procs_after clean', b'listeners_after none', b'routes_restored 1', b'dns_restored 1',
    b'fds_after 4', b'direct_after unreachable', b'cleanup 1', b'done 1',
)


class ProcessExportTests(unittest.TestCase):
    def test_only_the_allowed_client_differs(self):
        from proxy_workbench.vpn.clients import app_routes as vpn_app_routes
        with offline_network() as problems, patch.object(vpn_app_routes, 'render', wraps=vpn_app_routes.render) as render:
            files = prepare.process_check_files('a' * 32, 'b' * 32)
        self.assertFalse(problems)
        self.assertEqual(render.call_count, 2)
        original, switched = [json.loads(files[name]) for name in ('config.json', 'switched.json')]
        self.assertEqual(original, dict(switched, rules=original['rules']))
        self.assertTrue(original['tun']['enable'])
        self.assertFalse(original['dns']['enable'] or original['allow-lan'])
        for call, app, guest in zip(render.call_args_list, ('pwb-alpha', 'pwb-beta'),
                                    (original, switched), strict=True):
            (owner,), apps = call.args
            self.assertIs(owner.source, Source.OWNER_APPROVED)
            self.assertEqual(call.kwargs, {'include_credentials': True, 'confirm': True})
            self.assertEqual(apps, [app])
            raw = vpn_app_routes.render(*call.args, **call.kwargs).to_bytes()
            self.assertTrue(vpn_app_routes.verify(raw, [owner], apps, include_credentials=True))
            self.assertEqual(json.loads(raw), {key: guest[key] for key in json.loads(raw)})
            self.assertEqual(guest['find-process-mode'], 'always')
            self.assertEqual(guest['rules'], ['NETWORK,UDP,REJECT', f'PROCESS-NAME,{app},exit-{owner.id}',
                                              'MATCH,REJECT'])
            with self.assertRaisesRegex(VpnError, 'confirmation_required'):
                vpn_app_routes.render(*call.args, include_credentials=True)


class ProcessEvidenceTests(unittest.TestCase):
    def test_receipt_requires_same_processes_and_same_tun(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(PROCESS, b'\r\n')
        for status, data in ((0, raw), (1, raw.replace(b'alpha_final 44901', b'alpha_final 44903')),
                             (1, raw.replace(b'pid_after_pair_2 43702', b'pid_after_pair_2 44242')),
                             (1, raw.replace(b'if_after_pair_1 107', b'if_after_pair_1 19')),
                             (2, raw + PREFIX + b'fail PRIVATE\n')):
            path.write_bytes(data)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--process-check', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['process_check_verified'], status == 0)
            for marker in ('PRIVATE', NONCE, '44901', '44902', '43702', '127.0.0.1', 'exit-', 'pwb-alpha'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertEqual((report['allowed_deliveries'], report['rejected_requests']), (2, 2))
                self.assertEqual(report['matched_rule'], 'PROCESS-NAME')
                self.assertTrue(report['same_clients'] and report['allowlist_reversed'])
                self.assertEqual(report['direct_deliveries'], 0)
                self.assertEqual((report['guest_tun_rx_bytes'], report['guest_tun_tx_bytes']), (1084, 1188))

    def test_reject_incomplete_or_contradictory_evidence(self):
        def reject(raw):
            self.assertFalse(console.verify_console(raw, NONCE, process_check=True)['experiment_complete'])

        raw = capture(PROCESS)
        reject(capture())
        reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, pool_loss=True, process_check=True)
        for i in range(len(PROCESS)):
            reject(capture(PROCESS[:i] + PROCESS[i + 1:]))
            reject(capture(PROCESS[:i + 1] + PROCESS[i:]))
        for old, new in ((b'44901', b'44902'), (b'44901', b'43702'),
                         (b'client_code identical', b'client_code changed'),
                         (b'deny_beta rejected', b'deny_beta timeout'),
                         (b'allow_alpha delivered', b'allow_alpha rejected'),
                         (b'identity_2 confirmed', b'identity_2 unknown'),
                         (b'allowlist reversed', b'allowlist unchanged'),
                         (b'rx_deny_alpha_end 806', b'rx_deny_alpha_end 590'),
                         (b'tx_allow_beta_end 1236', b'tx_allow_beta_end 914'),
                         (b'direct_deliveries 0', b'direct_deliveries 1'), (b'fds_after 4', b'fds_after 7')):
            reject(raw.replace(old, new))
