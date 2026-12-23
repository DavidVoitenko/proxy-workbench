"""Private split TUN renderer and disposable DoT guest receipts. No host listeners."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.core import Bindings, TunDns, render_config, render_provider, render_supervised
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, SCRIPT, capture, console

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


DOT = (
    b'arch aarch64', b'kernel 7.3.9-0-virt', b'offline 1', b'tun_dev 1', b'experiment tun_dot_check',
    b'baseline_routes captured', b'baseline_dns captured', b'baseline_fds 4', b'baseline_listeners none',
    b'baseline_procs clean', b'baseline_direct unreachable', b'dot_observer ready', b'pid_start 474',
    b'if_start 2', b'controller_start verified', b'auth 401', b'rx_dns_before_start 48',
    b'tx_dns_before_start 48', b'rx_dns_before_end 132', b'tx_dns_before_end 116',
    b'dot_before tls_answer', b'plaintext_before 0', b'if_after_before 2', b'pid_after_before 474',
    b'controller_before verified', b'rx_dns_foreign_start 132', b'tx_dns_foreign_start 116',
    b'rx_dns_foreign_end 199', b'tx_dns_foreign_end 183', b'certificate_alert fatal',
    b'dot_foreign servfail', b'plaintext_foreign 0', b'if_after_foreign 2', b'pid_after_foreign 474',
    b'controller_foreign verified', b'rx_dns_down_start 199', b'tx_dns_down_start 183',
    b'rx_dns_down_end 265', b'tx_dns_down_end 249', b'dot_down servfail', b'plaintext_down 0',
    b'if_after_down 2', b'pid_after_down 474', b'controller_down verified', b'rx_dns_restore_start 265',
    b'tx_dns_restore_start 249', b'rx_dns_restore_end 350', b'tx_dns_restore_end 318',
    b'dot_restore tls_answer', b'plaintext_restore 0', b'if_after_restore 2', b'pid_after_restore 474',
    b'controller_restore verified', b'rx_provider 350', b'tx_provider 318', b'rx_a 624', b'tx_a 693',
    b'personal_exit verified', b'if_after_personal 2', b'pid_after_personal 474',
    b'controller_personal verified', b'dot_observer removed', b'core_exit clean', b'tun_removed 1',
    b'procs_after clean', b'listeners_after none', b'routes_restored 1', b'dns_restored 1', b'fds_after 4',
    b'direct_after unreachable', b'cleanup 1', b'done 1',
)


class TunDnsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.profile = TunDns('127.0.0.1', '192.0.2.53', ('192.0.2.1',))
        self.bindings = Bindings(19885, 19886)
        self.pool = [parse_exit('http://fixture:synthetic@127.0.0.1:19881', source=Source.OWNER_APPROVED)]

    def test_explicit_opt_in_and_separate_provider(self):
        original = render_config(self.pool, self.bindings)
        default = json.loads(original.to_bytes())
        self.assertEqual(default['tun'], {'enable': False})
        self.assertEqual(default['dns'], {'enable': False})
        self.assertEqual(default['mixed-port'], 19885)
        config, provider = render_supervised(self.pool, self.bindings, tun_dns=self.profile)
        data = json.loads(config.to_bytes())
        self.assertNotIn('mixed-port', data)
        self.assertNotIn('synthetic', str(data))
        self.assertEqual(data['secret'], self.bindings.secret)
        self.assertEqual(provider.to_bytes(), render_provider(self.pool, tun_dns=self.profile).to_bytes())
        self.assertEqual(data['tun']['route-address'], ['192.0.2.53/32', '192.0.2.1/32'])
        self.assertEqual(data['tun']['dns-hijack'], ['udp://192.0.2.53:53'])
        self.assertEqual(data['rules'], ['NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
                                         'IP-CIDR,192.0.2.1/32,Personal,no-resolve', 'MATCH,REJECT'])
        for key in ('nameserver', 'proxy-server-nameserver', 'default-nameserver', 'direct-nameserver'):
            self.assertEqual(data['dns'][key], ['tls://127.0.0.1:853'])
        self.assertEqual(data['dns']['fallback'], [])
        self.assertNotIn('skip-cert-verify', str(data))
        self.assertNotIn('listen', data['dns'])
        self.assertNotIn('192.0.2', repr(self.profile))
        self.assertEqual(original.to_bytes(), render_config(self.pool, self.bindings).to_bytes())

    def test_no_bootstrap_or_route_conflicts(self):
        for value in (True, 1, None, 'dns.invalid', '127.0.0.1#skip-cert-verify=true', '0.0.0.0',
                      'udp://127.0.0.1', '127.0.0.1:53', '::1', '224.0.0.1', '192.0.2.53', '192.0.2.1'):
            with self.subTest(value=value), self.assertRaisesRegex(VpnError, '^invalid_tun_dns$'):
                TunDns(value, '192.0.2.53', ('192.0.2.1',))
        for targets in ((), ('192.0.2.53',), ('127.0.0.2',), ('0.0.0.0/0',), ['192.0.2.1']):
            with self.assertRaises(VpnError):
                TunDns('127.0.0.1', '192.0.2.53', targets)
        with self.assertRaises(VpnError):
            render_config(self.pool, self.bindings, tun_dns={})
        for server in ('proxy.invalid', '192.0.2.1', '192.0.2.53'):
            exits = [parse_exit(f'http://{server}:8080', source=Source.OWNER_APPROVED)]
            with self.assertRaises(VpnError):
                render_supervised(exits, self.bindings, tun_dns=self.profile)
            with self.assertRaises(VpnError):
                render_provider(exits, tun_dns=self.profile)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'optional TLS fixture dependency')
    def test_guest_uses_renderer(self):
        from vm_lab import https_fixture
        files = https_fixture.dot_documents('synthetic')
        cfg = json.loads(files['config.json'])
        cfg['tun']['device'] = 'pwbtun0'
        cfg['secret'] = self.bindings.secret
        config, provider = render_supervised(self.pool, self.bindings, tun_dns=self.profile)
        self.assertEqual(cfg, json.loads(config.to_bytes()))
        self.assertEqual(files['provider-dns.json'], provider.to_bytes())
        self.assertEqual([name for name, blob in files.items() if b'PRIVATE KEY' in blob], ['leaf.key'])

    def test_cli_and_evidence(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        path.write_bytes(capture(DOT, b'\r\n'))
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(console.main(['--dot-check', '--nonce', NONCE, str(path)]), 0)
        report = json.loads(output.getvalue())
        self.assertTrue(report['dot_check_verified'] and report['foreign_issuer_rejected'])
        self.assertFalse(report['protection_confirmed'])
        self.assertEqual((report['tls_answers'], report['servfail_replies'], report['plaintext_fallback_packets']),
                         (2, 2, 0))
        self.assertNotIn(NONCE, output.getvalue())
        self.assertNotIn('474', output.getvalue())
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, dot_check=(Path('iso'), Path('root')), dns_check=True)
        self.assertFalse(console.verify_console(capture(DOT), NONCE, dns_check=True, dot_check=True)
                         ['experiment_complete'])

    def test_reject_incomplete_mixed_timeout_and_stalled_transcripts(self):
        raw = capture(DOT)
        for i in range(len(DOT)):
            partial = capture(DOT[:i] + DOT[i + 1:])
            self.assertFalse(console.verify_console(partial, NONCE, dot_check=True)['experiment_complete'])
        for before, after in ((b'certificate_alert fatal', b'certificate_alert timeout'),
                              (b'dot_down servfail', b'dot_down timeout'),
                              (b'plaintext_foreign 0', b'plaintext_foreign 1'),
                              (b'rx_dns_down_end 265', b'rx_dns_down_end 264'),
                              (b'if_after_personal 2', b'if_after_personal 3'),
                              (b'pid_after_foreign 474', b'pid_after_foreign 475'),
                              (b'fds_after 4', b'fds_after 5'),
                              (PREFIX, PREFIX.replace(b'0123', b'9999'))):
            with self.subTest(before=before):
                changed = raw.replace(before, after, 1)
                self.assertFalse(console.verify_console(changed, NONCE, dot_check=True)['dot_check_verified'])
