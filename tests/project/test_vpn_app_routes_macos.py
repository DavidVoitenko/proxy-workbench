"""One owned TCP client in the opt-in macOS Mihomo application check."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
    import verify_app_routes as lab


class MacAppCheck(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.popen = self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.relays = self.enterContext(lab.local_relays(True))
        self.prefix = f'[TCP] 127.0.0.1:50000 --> {self.relays.target} match '.encode()
        self.reject = self.prefix + b'Match using REJECT"'
        self.error = b'[Process] find process error for 127.0.0.1: process not found"\n'

    def test_require_the_exported_rule_and_the_unique_reply(self):
        fixture = self.relays.first
        fixture.seen = 1
        good = self.prefix + f'ProcessName(Python) using exit-{self.relays.exits[0].id}"'.encode()
        reply = (200, fixture.marker)
        verdict = lab._macos_verdict(good, self.relays, 'Python', reply)
        self.assertEqual(verdict, dict(ok=True, macos_process=dict(rule='PROCESS-NAME', status=200)))
        for log, response in ((b'', reply), (good + b'\n' + good, reply), (self.error + good, reply),
                              (good.replace(b'Python', b'Other'), reply), (good, (200, b'wrong')),
                              (good.replace(b'exit-', b'bad-'), reply), (self.reject, (502, b''))):
            with self.assertRaisesRegex(lab.VpnError, 'macos_process_check_failed'):
                lab._macos_verdict(log, self.relays, 'Python', response)
        self.relays.trap.tunnel = True
        with self.assertRaisesRegex(lab.VpnError, 'unexpected_fixture_traffic'):
            lab._macos_verdict(good, self.relays, 'Python', reply)

    def test_unknown_process_is_a_failed_check_even_after_eight_parses(self):
        for log, code in ((self.error + self.reject, 'macos_process_not_found'),
                          (self.reject, 'macos_process_unmatched')):
            verdict = lab._macos_verdict(log, self.relays, 'Python', (502, b''))
            with (patch.object(sys, 'platform', 'darwin'), patch.object(Path, 'exists', return_value=True),
                  patch.object(lab.stat, 'S_IMODE', return_value=0o700),
                  patch.object(lab, '_preflight', return_value=dict(macos_profiles_checked=8)),
                  patch.object(lab, '_macos_process', return_value=verdict) as check,
                  redirect_stdout(io.StringIO()) as output):
                self.assertEqual(lab.main(['--archive', 'unused', '--macos-process']), 1)
                check.assert_called_once()
            self.assertEqual(json.loads(output.getvalue()), dict(
                ok=False, code=code, macos_profiles_checked=8, macos_process=dict(rule='MATCH,REJECT', status=502)))

    def test_only_the_synthetic_exit_is_reachable_and_child_stops_on_failure(self):
        self.popen.side_effect = None
        child = self.popen.return_value
        child.poll.return_value = None
        with (tempfile.TemporaryDirectory() as name, patch.object(lab, '_macos_app', return_value='Python'),
              patch.object(lab.vpn_distribution, 'resolve_pinned', return_value=('core', 'pin', 'version')),
              patch.object(lab, '_macos_request', side_effect=lab.VpnError('unverified_inbound'))):
            with self.assertRaisesRegex(lab.VpnError, 'unverified_inbound'):
                lab._macos_process(Path(name))
        child.terminate.assert_called_once()
        child.wait.assert_called_once()
        config = json.loads(child.stdin.write.call_args.args[0])
        proxy, = config['proxies']
        self.assertEqual(config['rules'], ['NETWORK,UDP,REJECT', 'PROCESS-NAME,Python,' + proxy['name'],
                                           'MATCH,REJECT'])
        self.assertFalse(config['allow-lan'] or config['tun']['enable'] or config['dns']['enable'])
        self.assertEqual(config['bind-address'], '127.0.0.1')
        self.assertTrue(config['authentication'])
        self.assertEqual(proxy['server'], '127.0.0.1')
        restriction = f'(allow network-outbound (remote ip "localhost:{proxy["port"]}"))\n'
        self.assertEqual(self.popen.call_args.args[0][:6], [
            '/usr/bin/sandbox-exec', '-D', 'LAB=' + name, '-p', lab.PROFILE + restriction, 'core'])

    def test_no_request_before_socket_owner_confirmation(self):
        with patch.object(lab, 'HTTPConnection') as client, patch.object(lab, 'owns', return_value=False):
            client.return_value.sock.getsockname.return_value = ('127.0.0.1', 54321)
            with self.assertRaisesRegex(lab.VpnError, 'unverified_inbound'):
                lab._macos_request(SimpleNamespace(poll=lambda: None), lab.vpn_core.Bindings(5555, 5556),
                                   self.relays.target)
            client.return_value.request.assert_not_called()
            client.return_value.close.assert_called_once()
