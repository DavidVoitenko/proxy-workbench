"""Offline checks for the explicit Linux x86-64 compatible service build."""
from contextlib import contextmanager, redirect_stdout
from dataclasses import replace
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.linux import guard, controls
from proxy_workbench.vpn.exits import VpnError
from tests.vpn import test_linux_controls193 as desktop
from tests.vpn import test_linux_guard193 as manual
from tests.vpn.linux import test_linuxresume202 as resume, test_linux226 as recovery


COMPAT = ('--arch', 'amd64-compatible')


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class CompatibleService(unittest.TestCase):
    setUp = manual.Guard.setUp
    cli = manual.Guard.cli

    @patch('subprocess.Popen', side_effect=AssertionError('unexpected command'))
    def test_explicit_build_and_review(self, popen):
        manifest = json.loads(dist._MANIFEST.read_text())
        record = manifest['compatible']['linux-amd64-compatible']
        preview = self.cli(*COMPAT)
        self.assertEqual(preview, self.cli('--systemd', COMPAT[1]))
        self.assertEqual(preview['service_binary'], dict(
            platform='linux-amd64', cpu='compatible', version=manifest['version'],
            archive=record['archive'], archive_sha256=record['archive_sha256'],
            size=record['size'], sha256=record['sha256']))
        for arch in ['amd64', 'arm64']:
            normal = self.cli('--systemd', arch)
            self.assertEqual(normal, self.cli('--arch', arch))
            self.assertNotIn('service_binary', normal)
            self.assertNotEqual(normal['sha256']['core.sha256'], preview['sha256']['core.sha256'])
            self.assertEqual(self.cli('--arch', arch, '--confirm', preview['confirmation'],
                                      success=False)['error'], 'plan_changed')
        for args in [('--arch', 'arm64-compatible'), ('--arch', 'windows-amd64-compatible'),
                     (*COMPAT, '--systemd', 'amd64'), (*COMPAT, *COMPAT)]:
            self.assertEqual(self.cli(*args, success=False)['error'], 'invalid_arguments')
        foreign = dist._pins('darwin-amd64-compatible')
        with patch.object(dist, '_pins', return_value=foreign):
            self.assertEqual(self.cli(*COMPAT, success=False)['error'], 'invalid_manifest')
        self.assertFalse(self.target.exists())
        saved = self.cli(*COMPAT, '--confirm', preview['confirmation'])
        self.assertTrue(saved['written'])
        for name, digest in saved['sha256'].items():
            data = (self.target / name).read_bytes()
            self.assertNotIn(b'private-marker', data)
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
        pins = (self.target / 'core.sha256').read_text().splitlines()
        expected = f"{record['sha256']}  {guard.SERVICE_BINARY}"
        self.assertEqual(pins, [expected, hashlib.sha256(self.raw).hexdigest()
                                 + '  /etc/proxy-workbench/personal-default-tun.yaml'])
        unit = (self.target / 'proxy-workbench-tun.service').read_text()
        self.assertIn('AssertArchitecture=x86-64', unit.splitlines())
        checks = [shlex.split(line.split('=', 1)[1]) for line in unit.splitlines()
                  if line.startswith('ExecStartPre=')]
        self.assertEqual(checks[1], ['/usr/bin/grep', '-Fxq', expected, '/etc/proxy-workbench/core.sha256'])
        self.assertEqual(checks[2], ['/usr/bin/sha256sum', '--strict', '--status', '-c', checks[1][-1]])
        self.assertEqual(checks[3][:2], [guard.SERVICE_BINARY, '-t'])
        popen.assert_not_called()

    def test_desktop_start_is_bound_to_the_compatible_installation(self):
        self.write()
        files = {path.name: path.stat() for path in self.target.iterdir()}
        files[self.input.name] = self.input.stat()
        files['mihomo'] = self.input.stat()
        units = controls._units
        operator = desktop.Decisions()
        operator.setUp()
        self.addCleanup(operator.doCleanups)
        operator.stamps.side_effect = units
        command = controls.status._read.side_effect
        changed = None

        def metadata(path):
            if path.name not in files:
                return SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o755)
            info = files[path.name]
            return SimpleNamespace(st_uid=0, st_mode=stat.S_IFREG | 0o640, st_dev=info.st_dev,
                                   st_ino=info.st_ino, st_size=info.st_size,
                                   st_ctime_ns=info.st_ctime_ns + int(path.name == changed))

        def respond(*args):
            if 'show' not in args:
                return command(*args)
            raw = (f'FragmentPath=/etc/systemd/system/{args[-1]}\nDropInPaths=\nNeedDaemonReload=no\n'
                   'MainPID=0\nInvocationID=\nBoundBy=\nWants=\n')
            return SimpleNamespace(returncode=0, stdout=raw.encode())

        controls.status._read.side_effect = respond
        with patch.object(Path, 'lstat', metadata):
            for name in ('mihomo', 'core.sha256'):
                token = operator.plan('start')
                changed = name
                with self.assertRaisesRegex(VpnError, 'preview_expired'):
                    operator.send(**token)
            self.assertFalse(operator.commands)
            operator.send(**operator.plan('start'))
            self.assertEqual(operator.commands[0][-2:], ('start', 'proxy-workbench-tun.service'))

    # Supply the compatible plan to the same simulated supervisor as the standard pair.
    fake_stat = resume.Resume.fake_stat
    advance = resume.Resume.advance
    launch = resume.Resume.launch

    def write(self):
        options = COMPAT + resume.FLAGS
        preview = self.cli(*options)
        self.pin = preview['service_binary']['sha256']
        self.cli(*options, '--confirm', preview['confirmation'])
        self.assertTrue((self.target / 'core.sha256').read_text().startswith(self.pin + '  '))

    def query(self, command, *args, **kwargs):
        if command == '/usr/bin/sha256sum' and self.tick and self.block == 'wrong_binary':
            raise subprocess.CalledProcessError(1, command)
        return resume.Resume.query(self, command, *args, **kwargs)

    def test_replacement_checks_the_same_installation(self):
        resume.Resume.fixture(self)
        with redirect_stdout(self.out), self.assertRaises(resume.EndOfTrace):
            self.env['supervise']()
        self.assertEqual(len(self.children), 2)
        for block, error in [('core.sha256', ValueError), ('wrong_binary', subprocess.CalledProcessError)]:
            self.tick, self.block, self.children = 0, block, []
            with self.subTest(block=block), redirect_stdout(self.out), self.assertRaises(error):
                self.env['supervise']()
            self.assertEqual(len(self.children), 1)


class InstalledService(unittest.TestCase):
    sleep = recovery.RecoveryWait.sleep
    state = recovery.RecoveryWait.state
    respond = recovery.RecoveryWait.respond
    receipt = recovery.RecoveryWait.receipt
    cli = recovery.RecoveryWait.cli

    def setUp(self):
        recovery.RecoveryWait.setUp(self)
        self.target = self.enterContext(patch.object(dist, '_target', return_value='linux-amd64'))
        self.raw = b'compatible'
        self.sha = hashlib.sha256(self.raw).hexdigest()
        pin = replace(guard.core_pin(COMPAT[1]), size=len(self.raw), sha256=self.sha)
        pins = {pin.target: {pin.version: pin}, 'linux-amd64': dist._pins('linux-amd64')}
        self.enterContext(patch.object(dist, '_pins', side_effect=pins.__getitem__))
        self.mode = 0o755
        self.binary = Path(guard.SERVICE_BINARY)
        self.enterContext(patch.object(Path, 'lstat', return_value=SimpleNamespace(
            st_uid=0, st_mode=stat.S_IFDIR | 0o755)))
        read = dist._read

        @contextmanager
        def reader(path, *, private):
            if path == self.binary:
                self.assertFalse(private)
                yield BytesIO(self.raw), SimpleNamespace(st_uid=0, st_mode=stat.S_IFREG | self.mode)
            else:
                with read(path, private=private) as result:
                    yield result
        self.enterContext(patch.object(dist, '_read', reader))

    def test_fixed_binary_and_native_host(self):
        self.assertNotIn('service_binary', self.cli())
        report = self.cli(*COMPAT)['service_binary']
        self.assertEqual((report['result'], report['cpu'], report['sha256']), ('matched', 'compatible', self.sha))
        self.assertEqual(self.cli('--arch', 'amd64', code=1)['service_binary']['result'], 'binary_mismatch')
        for target in ('darwin-amd64', 'windows-amd64', 'linux-arm64'):
            self.target.return_value = target
            self.assertEqual(self.cli(*COMPAT, code=1)['service_binary']['result'], 'wrong_platform')
        self.target.return_value = 'linux-amd64'
        self.mode = 0o777
        self.assertEqual(self.cli(*COMPAT, code=2)['service_binary']['result'], 'unsafe_path')
        self.mode = 0o755
        self.raw = b'compatible-extra'
        report = self.cli(*COMPAT, code=1)
        self.assertEqual(report['service_binary'], dict(result='binary_mismatch'))

    def test_wait_cannot_report_success_with_another_binary(self):
        self.raw = b'wrong-file'
        report = self.cli('--wait-recovered', '6', *COMPAT, code=1)
        self.assertEqual(report['wait']['reason'], 'service_binary_failed')
        self.raw = b'compatible'
        self.tick, self.time_ns = 0, 10_000_000_000
        report = self.cli(*COMPAT, '--wait-recovered', '6')
        self.assertEqual(report['wait']['reason'], 'recovered')
        self.assertEqual(report['service_binary']['result'], 'matched')
