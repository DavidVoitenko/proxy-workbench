"""Exercise the bundle CLI with synthetic, pinned validators and no network traffic."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.devices import bundle_check as checker
from tests.support import offline_guard


_STUB = r'''
import hashlib, json, os, stat, sys, time
from pathlib import Path
work = Path.cwd()
assert Path(sys.argv[0]).resolve().parent == work
assert stat.S_IMODE(work.stat().st_mode) == 0o700
assert all(Path(os.environ[k]).resolve() == work for k in ('HOME','TMPDIR','XDG_CONFIG_HOME','XDG_CACHE_HOME'))
assert not any('PRIVATE' in v for v in [*os.environ.values(), *sys.argv])
print('PRIVATE-stderr', file=sys.stderr)
if sys.argv[1:] == (['version'] if SING else ['-v']):
    assert not list(work.glob('config.*'))
    if CASE == 'slow':
        time.sleep(20)
    if CASE == 'tamper':
        path = Path(sys.argv[0])
        path.chmod(0o700)
        path.write_text('changed')
    print(BANNER)
    sys.exit(0)
assert sys.argv[1:] == (['check','-c','config.json'] if SING else ['-t','-d','.','-f','config.yaml'])
config = Path(sys.argv[-1])
assert stat.S_IMODE(config.stat().st_mode) == 0o600
data = config.read_bytes()
doc = json.loads(data)
entry = doc['outbounds'][1] if SING else doc['proxies'][0]
assert entry['username'] == 'PRIVATE-login' and entry['password'] == 'PRIVATE-password'
assert entry['server'] == 'private-host.invalid'
print(data)
if CASE == 'slow_check':
    time.sleep(20)
if CASE == 'reject':
    sys.exit(1)
Path(RECEIPT).write_text(hashlib.sha256(data).hexdigest())
'''


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class ClientVersions(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_guard.offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = self.home / 'PRIVATE-file'
        source.write_text('https://PRIVATE-login:PRIVATE-password@private-host.invalid:8443\n')
        source.chmod(0o600)
        self.output = self.home / 'PRIVATE-bundle'
        self.base = ['device-bundle', '--input', str(source), '--input-format', 'links',
                     '--output', str(self.output), '--confirm-owner', '--include-credentials',
                     '--confirm-credentials']
        self.enterContext(patch.dict(os.environ, PRIVATE_CREDENTIAL='PRIVATE-inherited'))
        # Linux CI can prohibit nested user namespaces. Keep the synthetic
        # validator tests independent of that policy, and test the prefix below.
        if sys.platform == 'linux':
            self.enterContext(patch.object(checker, '_isolation', return_value=[]))

    def pin(self, target='clash', *, case='ok', banner=None, name='client'):
        path = self.home / ('PRIVATE-' + name)
        sing = target.startswith('sing-box')
        banner = banner or ('sing-box version 1.14.0' if sing else 'Mihomo Meta v1.19.35 PRIVATE-extra')
        receipt = self.home / (name + '.sha256')
        path.write_text(f'#!{sys.executable} -I\nSING = {sing}\nCASE = {case!r}\n'
                        f'BANNER = {banner!r}\nRECEIPT = {str(receipt)!r}\n' + _STUB)
        path.chmod(0o700)
        return ['--client', target, '--check-client', target, str(path), hashlib.sha256(path.read_bytes()).hexdigest()]

    def cli(self, *args, error=False):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = __main__.main([*self.base, *args])
        output = stdout.getvalue()
        self.assertEqual(stderr.getvalue(), '')
        for marker in ('PRIVATE', 'private-host', str(self.home)):
            self.assertNotIn(marker, output)
        # A randomly generated SHA-256 can contain these four digits.
        # Still reject a literal port, an address or a port in a URL.
        self.assertNotIn('8443', re.sub(r'\b[a-f0-9]{64}\b', '', output))
        self.assertEqual(code, 2 if error else 0, output)
        return output if '--table' in args else json.loads(output)

    def test_exact_candidates_checked_twice_and_published(self):
        args = [*self.pin(), *self.pin('sing-box@1.14', name='sing'), '--confirm-client-check']
        plan = self.cli(*args)
        self.assertFalse(self.output.exists())
        for row, version in zip(plan['clients'], ['1.19.35', '1.14.0'], strict=True):
            self.assertEqual(row['client_check']['status'], 'passed')
            self.assertEqual(row['client_check']['installed_version'], version)
        self.assertIn('min 1.11.0, passed', self.cli(*args, '--table'))
        for receipt in self.home.glob('*.sha256'):
            receipt.unlink()
        self.assertTrue(self.cli(*args, '--confirm', plan['confirmation'])['written'])
        for row, name in zip(plan['clients'], ['client', 'sing'], strict=True):
            data = (self.output / row['filename']).read_bytes()
            self.assertEqual((self.home / (name + '.sha256')).read_text(), hashlib.sha256(data).hexdigest())

    def test_legacy_and_invalid_requests_never_launch_anything(self):
        args = self.pin()
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            legacy = self.cli('--client', 'clash')
            self.assertNotIn('client_check', legacy['clients'][0])
            self.assertEqual(self.cli(*args, error=True)['code'], 'client_confirmation_required')
            self.assertEqual(self.cli(*args, '--client', 'sing-box@1.14', '--confirm-client-check',
                                      error=True)['code'], 'missing_client_pin')
            for invalid in [args[:-1] + ['x' * 64], args[:-2] + ['relative', args[-1]],
                            args + args[2:], self.pin('links')]:
                self.assertEqual(self.cli(*invalid, '--confirm-client-check', error=True)['code'], 'invalid_client_pin')
            for entry, status in [(args[:-1] + ['0' * 64], 'wrong_hash'),
                                  (self.pin('sing-box@1.10'), 'not_run')]:
                plan = self.cli(*entry, '--confirm-client-check')
                self.assertEqual(plan['clients'][0]['client_check']['status'], status)
                self.assertIsNone(plan['confirmation'])
            pin = self.pin()
            link = self.home / 'link'
            link.symlink_to(pin[-2])
            blocked = self.cli(*pin[:-2], str(link), pin[-1], '--confirm-client-check')
            self.assertEqual(blocked['clients'][0]['client_check']['status'], 'invalid_binary')
            self.assertTrue(self.cli('--client', 'clash', '--confirm', legacy['confirmation'])['written'])

    def test_failure_is_per_target(self):
        args = [*self.pin(case='reject'), *self.pin('sing-box@1.14', name='sing'), '--confirm-client-check']
        plan = self.cli(*args)
        failed, good = plan['clients']
        self.assertFalse(failed['ready'])
        self.assertIsNone(failed['filename'])
        self.assertEqual(failed['rejected'], {'invalid_config': [1]})
        self.cli(*args, '--confirm', plan['confirmation'])
        self.assertEqual(list(self.output.iterdir()), [self.output / good['filename']])

    def test_wrong_version_wrong_program_tamper_output_limit_and_deadlines(self):
        for target, banner, case, reason in [
            ('clash', 'Mihomo Meta v1.19.34', 'ok', 'version_too_old'),
            ('sing-box@1.14', 'sing-box version 1.10.1', 'ok', 'version_too_old'),
            ('sing-box@1.14', 'sing-box version 1.13.5', 'ok', 'version_mismatch'),
            ('sing-box@1.14', 'sing-box version 1.14.0-beta', 'ok', 'invalid_version'),
            ('clash', 'sing-box version 1.14.0', 'ok', 'invalid_version'),
            ('clash', 'Mihomo Meta v1.19.35 ' + 'x'*5000, 'ok', 'invalid_version'),
            ('clash', None, 'tamper', 'wrong_hash'),
            ('clash', None, 'slow', 'timeout'),
            ('clash', None, 'slow_check', 'timeout'),
        ]:
            # Use the actual validator deadline. Shortening it for all cases
            # can turn sandbox startup under load into a false version error.
            with self.subTest(case=case, target=target, reason=reason,
                              banner_len=None if banner is None else len(banner)):
                args = self.pin(target, banner=banner, case=case)
                plan = self.cli(*args, '--confirm-client-check')
                report = plan['clients'][0]['client_check']
                self.assertEqual(report['status'], reason)
                if case == 'slow':
                    self.assertIsNone(report['installed_version'])
                if case == 'slow_check':
                    self.assertEqual(report['installed_version'], '1.19.35')
                self.assertIsNone(plan['confirmation'])
                self.assertFalse(self.output.exists())

    def test_banner_rejection_survives_exit_during_process_group_cleanup(self):
        for exited, error in ((0, checker.VpnError), (None, PermissionError)):
            with self.subTest(exit_status=exited), patch.object(subprocess, 'Popen') as launch, \
                    patch.object(checker, '_banner', side_effect=checker.VpnError('invalid_version')), \
                    patch.object(os, 'killpg', side_effect=PermissionError) as terminate:
                child = launch.return_value.__enter__.return_value
                child.poll.side_effect = [None, exited]
                with self.assertRaises(error) as failure:
                    checker._invoke(['client', '-v'], self.home, version=True)
                terminate.assert_called_once_with(child.pid, checker.signal.SIGKILL)
                if exited is not None:
                    self.assertEqual(failure.exception.code, 'invalid_version')

    def test_pin_bound_to_confirmation_and_isolation_required(self):
        args = [*self.pin(), '--confirm-client-check']
        token = self.cli(*args)['confirmation']
        replacement = self.pin(case='replacement')
        self.assertEqual(self.cli(*replacement, '--confirm-client-check', '--confirm', token,
                                  error=True)['code'], 'plan_changed')
        with patch.object(checker, '_isolation', return_value=['/missing/PRIVATE-isolator']):
            plan = self.cli(*replacement, '--confirm-client-check')
            self.assertEqual(plan['clients'][0]['client_check']['status'], 'check_unavailable')
            self.assertIsNone(plan['confirmation'])
        self.assertFalse(self.output.exists())

    def test_refusal_during_write_invalidates_the_entire_preview(self):
        args = [*self.pin(), '--confirm-client-check', '--client', 'links']
        token = self.cli(*args)['confirmation']
        Path(args[4]).write_text('replaced before writing')
        self.assertEqual(self.cli(*args, '--confirm', token, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())


class IsolationTests(unittest.TestCase):
    def test_both_commands_require_isolation(self):
        with patch.object(sys, 'platform', 'darwin'):
            self.assertIn('(deny network*)', checker._isolation()[-1])
        with patch.object(sys, 'platform', 'linux'):
            self.assertIn('--net', checker._isolation())
        with patch.object(sys, 'platform', 'win32'):
            with self.assertRaisesRegex(checker.VpnError, 'check_unavailable'):
                checker._isolation()
