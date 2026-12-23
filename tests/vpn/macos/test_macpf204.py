"""Simulate the complete administrator handoff. No local PF or service access."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import shutil
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.macos import control, status
from tests.vpn.macos import test_sysvpn201 as installed
from tests.native.test_vpn_helper import cargo


@unittest.skipUnless(os.name == 'posix', 'Unix file identities')
class Firewall(unittest.TestCase):
    setUp = installed.Installed.setUp

    def cli(self, action, *options, error=None):
        def read(*cmd):
            self.assertEqual(action, 'pf-arm')
            if cmd == installed.JOB:
                return 0, self.job
            self.assertEqual(cmd, installed.PS)
            return 0, self.ps

        out, err = io.StringIO(), io.StringIO()
        pin = hashlib.sha256((self.base / 'vpn-helper').read_bytes()).hexdigest()
        with (patch.object(control, 'sys', SimpleNamespace(platform='darwin', stderr=err)),
              patch.object(control, 'os', SimpleNamespace(getuid=lambda: 501, geteuid=lambda: 501,
                                                          getgid=lambda: 20, getegid=lambda: 20)),
              patch.object(control, '_helper', return_value=pin),
              patch.object(status, '_read', side_effect=read), redirect_stdout(out), redirect_stderr(err)):
            result = __main__.main(['vpn-policy', 'macos-status', 'installed', action,
                                    '--team-id', installed.TEAM, *options])
        self.assertEqual(result, 2 if error else 0, err.getvalue())
        for private in ('93.184.', 'secret', '12:34:56', str(self.home)):
            self.assertNotIn(private, out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            self.assertFalse(out.getvalue())
            return
        review = json.loads(out.getvalue())
        self.assertIn('disconnect', review['warning'])
        self.assertFalse(review['protection_verified'] or review['requested'])
        return review['administrator_command']

    def test_refusals(self):
        profile = ['--profile', str(self.profile)]
        self.cli('pf-arm', *profile, error='disconnect_consent_required')
        self.cli('pf-release', error='direct_consent_required')
        self.cli('pf-release', '--accept-direct', *profile, error='invalid_arguments')
        self.cli('pf-status', '--anchor', 'elsewhere', error='invalid_arguments')
        self.cli('pf-arm', *profile, '--accept-disconnect', '--utun', 'utun1', error='invalid_arguments')
        self.job = installed.STOPPED
        self.cli('pf-arm', *profile, '--accept-disconnect', error='wrong_state')

    def test_recovery_and_crash(self):
        for name, text in [('running', installed.RUNNING), ('process', installed.PROCESS)]:
            (self.base / name).write_text(text)
        command = self.cli('pf-arm', '--profile', str(self.profile), '--accept-disconnect')
        (self.base / 'pf-arm').write_text(command)
        self.assertTrue(command.endswith(' --accept-disconnect'))
        digest = self.base / 'default.sha256'
        digest.write_text(command.split()[5] + '\n')
        digest.chmod(0o600)
        self.profile.unlink()
        (self.base / 'pf-status').write_text(self.cli('pf-status'))
        (self.base / 'pf-release').write_text(self.cli('pf-release', '--accept-direct'))
        if sys.platform == 'darwin' and shutil.which('cargo'):
            with patch.dict(os.environ, VPN_PF_FIXTURE=str(self.base)):
                result = cargo('test', '--ignored', 'pf_handoff',
                               home=self.home / 'cargo', target=self.home / 'build')
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn('pf_handoff ... ok', result.stdout)
