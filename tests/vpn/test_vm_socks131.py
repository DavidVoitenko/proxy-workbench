"""SOCKS5h provider input and serial evidence. No guest program runs here."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.exits import Source
from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, SCRIPT, capture, console

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


SOCKS = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_socks5h', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'upstream_watch ready', b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'rx_start 48', b'tx_start 48', b'rx_alias 132', b'tx_alias 116', b'synthetic_alias matched',
    b'rx_before_start 132', b'tx_before_start 116', b'rx_a 406', b'tx_a 504', b'marker_before matched',
    b'atyp_before domain', b'if_after_before 107', b'pid_after_before 43702', b'controller_before verified',
    b'rx_auth_deny_start 406', b'tx_auth_deny_start 504', b'rx_auth_deny_end 570', b'tx_auth_deny_end 840',
    b'domain_refusal host_unreachable', b'rejected_payload 0', b'atyp_deny domain',
    b'if_after_deny 107', b'pid_after_deny 43702', b'controller_deny verified',
    b'rx_provider 570', b'tx_provider 840', b'rx_b 844', b'tx_b 1228', b'marker_restore matched',
    b'atyp_restore domain', b'if_after_restore 107', b'pid_after_restore 43702', b'controller_restore verified',
    b'upstream_queries 0', b'core_exit clean', b'tun_removed 1', b'procs_after clean', b'listeners_after none',
    b'routes_restored 1', b'dns_restored 1', b'fds_after 4', b'direct_after unreachable',
    b'cleanup 1', b'done 1',
)


class SocksCheckTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_domain_server_and_connect_target_with_original_provider(self):
        with patch.object(vpn_core, 'render_provider', wraps=vpn_core.render_provider) as render:
            files = prepare.socks_check_files('a' * 32, 'b' * 32)
        render.assert_called_once()
        entry, = render.call_args.args[0]
        self.assertIs(entry.source, Source.OWNER_APPROVED)
        self.assertEqual(entry.entry.endpoint.scheme, 'socks5h')
        self.assertEqual(files['provider-socks.json'], vpn_core.render_provider([entry]).to_bytes())
        proxy, = json.loads(files['provider-socks.json'])['proxies']
        self.assertEqual((proxy['type'], proxy['server'], proxy['port']), ('socks5', 'exit.pwb.invalid', 19887))
        self.assertFalse(proxy['udp'])
        cfg = json.loads(files['config.json'])
        self.assertEqual(cfg['hosts'], {'exit.pwb.invalid': '127.0.0.1'})
        self.assertFalse(cfg['sniffer']['enable'] or cfg['allow-lan'])
        self.assertEqual(cfg['dns']['nameserver'], ['udp://127.0.0.1:19888'])
        self.assertEqual(cfg['dns']['default-nameserver'], ['127.0.0.1:19888'])
        self.assertEqual(cfg['rules'][-1], 'MATCH,REJECT')
        self.assertFalse(any('DIRECT' in rule for rule in cfg['rules']))
        self.assertEqual(bytes.fromhex(files['socks-connect'].decode()),
                         b'\x05\x01\x00\x03\x16before.dns.pwb.invalid\x00\x50')

    def test_exclusive_mode_and_capture(self):
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, socks_check=True, dns_check=True)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(None, None, None, socks_check=1)
        raw = capture(SOCKS)
        self.assertFalse(console.verify_console(raw, NONCE, socks_check=True, dns_check=True)['experiment_complete'])
        self.assertFalse(console.verify_console(raw, NONCE, https_check=True)['experiment_complete'])

    def test_redacted_cli_requires_continuity(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        for status, raw in (
            (0, capture(SOCKS, b'\r\n')),
            (1, capture(SOCKS).replace(b'if_after_deny 107', b'if_after_deny 108')),
            (1, capture(SOCKS).replace(b'pid_after_restore 43702', b'pid_after_restore 10')),
            (2, capture(SOCKS) + PREFIX + b'fail PRIVATE\n'),
        ):
            path.write_bytes(raw)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--socks-check', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['socks_check_verified'], status == 0)
            for marker in ('PRIVATE', '43702', NONCE, 'PWBTEST', '127.0.0.1', '.invalid', 'exit-'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertEqual((report['markers_delivered'], report['domain_connects']), (2, 3))
                self.assertEqual((report['upstream_queries'], report['rejected_payload_bytes']), (0, 0))
                self.assertEqual((report['guest_tun_rx_bytes'], report['guest_tun_tx_bytes']), (796, 1180))
                self.assertTrue(report['restored'] and report['cleanup_confirmed'])

    def test_numeric_target_or_upstream_traffic_cannot_pass(self):
        def reject(raw):
            self.assertFalse(console.verify_console(raw, NONCE, socks_check=True)['experiment_complete'])

        raw = capture(SOCKS)
        reject(capture())
        reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        for index in range(len(SOCKS)):
            reject(capture(SOCKS[:index] + SOCKS[index + 1:]))
            reject(capture(SOCKS[:index + 1] + SOCKS[index:]))
        for old, new in ((b'atyp_before domain', b'atyp_before ipv4'),
                         (b'atyp_deny domain', b'atyp_deny ipv6'),
                         (b'atyp_restore domain', b'atyp_restore ipv4'),
                         (b'upstream_queries 0', b'upstream_queries 1'),
                         (b'domain_refusal host_unreachable', b'domain_refusal timeout'),
                         (b'rejected_payload 0', b'rejected_payload 1'), (b'fds_after 4', b'fds_after 5'),
                         (b'tx_auth_deny_end 840', b'tx_auth_deny_end 504'),
                         (b'rx_alias 132', b'rx_alias 131'), (b'tx_alias 116', b'tx_alias 115'),
                         (b'rx_b 844', b'rx_b 571'), (b'core_exit clean', b'core_exit killed'),
                         (b'marker_restore matched', b'marker_restore absent')):
            reject(raw.replace(old, new))
