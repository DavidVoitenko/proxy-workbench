"""The ordinary CLI feeds a simulated administrator run. No system service calls."""
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.macos import control
from proxy_workbench.vpn.macos import service, status
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.native.test_vpn_helper import cargo
from tests.vpn.macos.test_vpn_macos_status import DAEMON, JOB, LABEL, PROCESS, PS

RUNNING = DAEMON.replace('    type', f'    path = /Library/LaunchDaemons/{LABEL}.plist\n    type')
STOPPED = RUNNING.replace('state = running', 'state = not running').replace('    pid = 12345\n    resource', '    resource')
TEAM = 'AB12345678'


@unittest.skipUnless(os.name == 'posix', 'Unix file identities')
class Installed(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.base = self.home / 'installation'
        self.base.mkdir(mode=0o700)
        self.profile = self.home / 'export'
        access = parse_exit('https://owner:secret@93.184.216.34:8443', source=Source.OWNER_APPROVED)
        raw = vpn_core.default_route_document([access], '93.184.216.35', target='macos').to_bytes()
        self.profile.write_bytes(raw)
        self.profile.chmod(0o600)
        for name, data, mode in [('vpn-helper', b'fixture', 0o755), ('mihomo', b'abc', 0o500),
                                 ('job.plist', service._launchd(), 0o644), ('default.json', raw, 0o600)]:
            (self.base / name).write_bytes(data)
            (self.base / name).chmod(mode)
        self.enterContext(patch.object(control, 'BASE', self.base))
        self.job = RUNNING
        self.ps = PROCESS
        self.signed = True

    def cli(self, action, error=None, team=TEAM):
        def read(*cmd):
            if cmd == JOB:
                return 0, self.job
            if cmd == PS:
                return 0, self.ps
            self.assertEqual(cmd[:4], ('/usr/bin/codesign', '--verify', '--strict', '-R'))
            self.assertIn(f'certificate leaf[subject.OU] = "{TEAM}"', cmd[4])
            self.assertEqual(cmd[5:], (str(self.base / 'vpn-helper'),))
            return int(not self.signed), 'private output'

        original = Path.lstat

        def metadata(path):
            if path in self.base.parents or path == self.base:
                return SimpleNamespace(st_uid=0, st_mode=0o40755)
            return original(path)

        # Only the installation is simulated as root-owned. Keep real file handles.
        fstat = os.fstat

        def info(fd):
            result = fstat(fd)
            if result.st_ino == (self.base / 'vpn-helper').stat().st_ino:
                return SimpleNamespace(**{key: 0 if key == 'st_uid' else getattr(result, key)
                                          for key in dir(result) if key.startswith('st_')})
            return result

        out, err = io.StringIO(), io.StringIO()
        with (patch.object(control, 'sys', SimpleNamespace(platform='darwin', stderr=err)),
              patch.object(control, 'os', SimpleNamespace(getuid=lambda: 501, geteuid=lambda: 501,
                                                         getgid=lambda: 20, getegid=lambda: 20)),
              patch.object(Path, 'lstat', metadata), patch.object(os, 'fstat', info),
              patch.object(status, '_read', side_effect=read), redirect_stdout(out), redirect_stderr(err)):
            result = __main__.main(['vpn-policy', 'macos-status', 'installed', action,
                                    '--profile', str(self.profile), '--team-id', team])
        for private in ('secret', '93.184', 'private output', str(self.home), '12:34:56'):
            self.assertNotIn(private, out.getvalue() + err.getvalue())
        self.assertEqual(result, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            self.assertFalse(out.getvalue())
            return
        review = json.loads(out.getvalue())
        self.assertFalse(review['requested'] or review['installed_profile_verified'] or review['protection_verified'])
        self.assertEqual(review['action'], action)
        command = review['administrator_command']
        self.assertEqual(command.split()[:4], [status._HELPER, 'macos-control', action, TEAM])
        return command

    def test_refusals(self):
        self.cli('restart', 'invalid_arguments')
        self.cli('stop', 'invalid_team_id', '123456789;')
        self.cli('start', 'wrong_state')
        self.job = RUNNING.replace('/Library/LaunchDaemons/', '/tmp/')
        self.cli('stop', 'service_unexpected')
        self.job = RUNNING.replace('runs = 1', 'runs = -1')
        self.cli('stop', 'service_unexpected')
        self.job = RUNNING
        self.ps = PROCESS.replace('mihomo', 'unexpected')
        self.cli('stop', 'process_unverified')
        self.job = STOPPED
        self.cli('stop', 'wrong_state')
        self.signed = False
        self.cli('start', 'signature_unverified')
        self.profile.write_bytes(b'{}')
        self.cli('start', 'invalid_default_tun')

    def test_handoff(self):
        for name, text in [('running', RUNNING), ('stopped', STOPPED), ('process', PROCESS)]:
            (self.base / name).write_text(text)
        for action in ('status', 'stop', 'start'):
            self.job = STOPPED if action == 'start' else RUNNING
            command = self.cli(action)
            (self.base / action).write_text(command)
        digest = self.base / 'default.sha256'
        digest.write_text(command.split()[5] + '\n')
        digest.chmod(0o600)
        if sys.platform == 'darwin' and shutil.which('cargo'):
            with patch.dict(os.environ, VPN_CONTROL_FIXTURE=str(self.base)):
                result = cargo('test', '--ignored', 'python_control_handoff',
                               home=self.home / 'cargo', target=self.home / 'build')
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn('python_control_handoff ... ok', result.stdout)
