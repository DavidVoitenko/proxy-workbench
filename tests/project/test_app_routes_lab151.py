"""Offline checks for the optional, pinned Mihomo application lab."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
    import verify_app_routes as lab


class AppRoutesLab(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))

    def test_guest_runs_the_exported_policy_only_on_loopback(self):
        files = lab._guest_files()
        raw = files['run/pwb/profile.json']
        self.assertEqual(raw, lab._profile()[0])
        self.assertNotIn(b'test-only', raw)
        tag = files['run/pwb/tag'].decode()
        profile = json.loads(raw)
        self.assertEqual(profile['proxies'], [dict(name=tag, server='127.0.0.1', port=19881, type='http', tls=False)])
        self.assertEqual(profile['rules'], [
            'NETWORK,UDP,REJECT', 'PROCESS-NAME,busybox-blocked,REJECT',
            f'PROCESS-NAME,busybox-exit,{tag}', f'PROCESS-NAME,Example App,{tag}',
            f'PROCESS-NAME,test_tool++,{tag}', 'PROCESS-NAME,busybox-direct,DIRECT', 'MATCH,REJECT'])
        self.assertEqual(json.loads(files['run/pwb/runtime.json']), {
            **profile, 'port': 19880, 'bind-address': '127.0.0.1', 'log-level': 'info',
            'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False})

    def test_only_one_complete_guest_receipt_is_accepted(self):
        nonce = b'a' * 32
        good = (b'APP-RESULT blocked reject\r\nAPP-RESULT unknown reject\r\n'
                b'APP-RESULT exit P\r\nAPP-RESULT direct D\r\nVERIFIED ') + nonce + b'\r\n'
        lab._verify_receipt(subprocess.CompletedProcess([], 0, b'boot\n' + good), nonce)
        for status, data in ((1, good), (0, b''), (0, good * 2), (0, good.replace(nonce, b'b' * 32)),
                             (0, good.replace(b'APP-RESULT blocked reject\r\n', b'')),
                             (0, good.replace(b'exit P', b'exit D')), (0, b'APP-FAILED delivery\n' + good)):
            with self.assertRaisesRegex(lab.VpnError, 'guest_check_failed'):
                lab._verify_receipt(subprocess.CompletedProcess([], status, data), nonce)

    def test_preflight_sends_original_bytes_through_stdin_without_network_permissions(self):
        directory = Path('/unused')
        with (patch.object(lab.vpn_distribution, 'install') as install,
              patch.object(lab.vpn_distribution, 'resolve_pinned', return_value=('core', 'pin', 'version')),
              patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as invoke):
            self.assertEqual(lab._preflight(directory, 'archive')['macos_profiles_checked'], 8)
            install.assert_called_once_with(directory / 'data', archive='archive')
            inputs = []
            for call in invoke.call_args_list:
                self.assertEqual(call.args[0], [
                    '/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', lab.PROFILE,
                    'core', '-t', '-d', directory, '-f', '-'])
                inputs.append(call.kwargs['input'])
            self.assertEqual(inputs, [lab._profile(s, c)[0] for s in ('http', 'https', 'socks5', 'socks5h')
                                      for c in (False, True)])
            invoke.return_value = subprocess.CompletedProcess([], 1)
            with self.assertRaisesRegex(lab.VpnError, 'preflight_failed'):
                lab._preflight(directory, 'archive')

    def test_no_partial_inputs_or_unsandboxed_fallback(self):
        for keyword in ('boot', 'linux_archive'):
            with self.assertRaisesRegex(lab.VpnError, 'incomplete_guest_inputs'):
                lab.run(Path('unused'), **{keyword: Path('unused')})
        with patch.object(sys, 'platform', 'linux'), self.assertRaisesRegex(lab.VpnError, 'sandbox_unavailable'):
            lab.run(Path('unused'))
