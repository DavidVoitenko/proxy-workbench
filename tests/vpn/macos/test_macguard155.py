"""Private CLI handoffs to the native Mac service and controller with fake OS calls."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.desktop.updates import desktop_macos as desktop_updates_macos
from proxy_workbench.vpn.macos import control
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.macos import status
from proxy_workbench.vpn.clients.profile_review import approved_default
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from tests.vpn.macos import test_sysvpn201 as installed
from tests.native.test_vpn_helper import cargo


@unittest.skipUnless(os.name == 'posix', 'Unix file identities')
class SignedInstallation(unittest.TestCase):
    def setUp(self):
        installed.Installed.setUp(self)
        self.job = installed.STOPPED
        self.bundle = self.base / (PRODUCT_NAME + '.app')
        self.launcher = self.bundle / 'Contents' / 'MacOS' / PRODUCT_NAME
        self.launcher.parent.mkdir(parents=True)
        for folder in (self.bundle, self.bundle / 'Contents', self.launcher.parent):
            folder.chmod(0o755)
        self.launcher.write_bytes(b'isolated launcher')
        self.launcher.chmod(0o755)
        self.marker = self.base / 'desktop.approved'
        self.requirement = desktop_updates_macos._app_requirement(installed.TEAM, PRODUCT_VERSION)
        self.enterContext(patch.object(control, '_BUNDLE', self.bundle))
        self.desktop_valid = True

    def cli(self, action, *options, error=None):
        def read(*cmd):
            if cmd == installed.JOB:
                return 0, self.job
            if cmd == installed.PS:
                return 0, self.ps
            self.assertEqual(cmd[:3], ('/usr/bin/codesign', '--verify', '--strict'))
            if cmd[3] == '--deep':
                self.assertEqual(cmd[4:], ('-R', self.requirement, str(self.bundle)))
                return int(not self.desktop_valid), 'private output'
            self.assertEqual(cmd[3:], ('-R', desktop_updates_macos._developer(installed.TEAM),
                                       str(self.base / 'vpn-helper')))
            return int(not self.signed), 'private output'

        original, fstat = Path.lstat, os.fstat
        executables = {(self.base / 'vpn-helper').stat().st_ino, self.launcher.stat().st_ino}

        def root(info):
            return SimpleNamespace(**{key: 0 if key == 'st_uid' else getattr(info, key)
                                      for key in dir(info) if key.startswith('st_')})

        def metadata(path):
            result = original(path)
            if path in self.base.parents or path == self.base:
                return SimpleNamespace(st_uid=0, st_mode=0o40755)
            return root(result) if self.base in path.parents else result

        def descriptor(fd):
            result = fstat(fd)
            return root(result) if result.st_ino in executables else result

        args = ['vpn-policy', 'macos-status', 'installed', action, '--team-id', installed.TEAM]
        if action not in ('pf-status', 'pf-release'):
            args.extend(['--profile', str(self.profile)])
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(control, 'sys', SimpleNamespace(platform='darwin', stderr=err)),
              patch.object(control, 'os', SimpleNamespace(getuid=lambda: 501, geteuid=lambda: 501,
                                                          getgid=lambda: 20, getegid=lambda: 20)),
              patch.object(Path, 'lstat', metadata), patch.object(os, 'fstat', descriptor),
              patch.object(status, '_read', side_effect=read), redirect_stdout(out), redirect_stderr(err)):
            result = __main__.main(args + list(options))
        for marker in ('secret', '93.184.', 'private output', str(self.home), '12:34:56'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        self.assertEqual(result, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            self.assertFalse(out.getvalue())
            return
        review = json.loads(out.getvalue())
        self.assertFalse(review['requested'] or review['installed_profile_verified'] or review['protection_verified'])
        return review

    def test_requires_matching_signer_immutable_paths_and_stopped_job(self):
        self.cli('approve-install', '--app', 'elsewhere', error='invalid_arguments')
        self.cli('approve-install', '--reviewed-at', '100', error='invalid_arguments')
        self.job = installed.RUNNING
        self.cli('approve-install', error='wrong_state')
        self.job = installed.STOPPED.replace('runs = 1', 'runs = 4294967296')
        self.cli('approve-install', error='service_unexpected')
        self.job = installed.STOPPED
        self.signed = False
        self.cli('approve-install', error='signature_unverified')
        self.signed = True
        self.desktop_valid = False
        self.cli('approve-install', error='desktop_signature_unverified')
        self.desktop_valid = True
        self.launcher.chmod(0o775)
        self.cli('approve-install', error='unsafe_installation')
        self.launcher.chmod(0o755)
        self.marker.symlink_to(self.base / 'absent')
        self.cli('start', error='unsafe_installation')
        self.marker.unlink()
        self.marker.write_text('fixture')
        self.marker.chmod(0o600)
        self.cli('approve-install', error='approval_exists')
        self.desktop_valid = False
        self.cli('start', error='desktop_signature_unverified')
        self.job = installed.RUNNING
        self.cli('pf-arm', '--accept-disconnect', error='desktop_signature_unverified')
        self.cli('stop')
        self.profile.unlink()
        self.cli('pf-status')
        self.cli('pf-release', '--accept-direct')

    def ipv6_file(self):
        # Exercise only the file contract. No capability is inferred from this fixture.
        access, resolver = approved_default(self.profile.read_bytes(), target='macos')
        raw = vpn_core._default_bytes([access], resolver, target='macos', ipv6_tcp=True).to_bytes()
        self.profile.write_bytes(raw)
        (self.base / 'default.json').write_bytes(raw)
        return raw

    def test_ipv6_consent_matches_every_profile_operation(self):
        legacy = self.profile.read_bytes()
        raw = self.ipv6_file()
        for action in ('approve-install', 'start', 'status', 'stop', 'pf-arm'):
            with self.subTest(action=action):
                self.job = installed.RUNNING if action in ('stop', 'pf-arm') else installed.STOPPED
                flags = ['--accept-disconnect'] if action == 'pf-arm' else []
                self.profile.write_bytes(legacy)
                self.cli(action, *flags, '--confirm-ipv6', error='invalid_default_tun')
                self.profile.write_bytes(raw + b' ')
                self.cli(action, *flags, '--confirm-ipv6', error='invalid_default_tun')
                self.profile.write_bytes(raw)
                self.cli(action, *flags, error='invalid_default_tun')
                review = self.cli(action, *flags, '--confirm-ipv6')
                self.assertEqual(review['ipv6_tcp'], 'via_approved_https')
                self.assertFalse(review['direct_ipv6'])
                self.assertEqual(review['udp'], 'blocked_except_intercepted_dns')
                command = review['administrator_command'].split()
                self.assertEqual(command[5], hashlib.sha256(raw).hexdigest())
                self.assertNotIn('--confirm-ipv6', command)
        self.cli('pf-arm', '--confirm-ipv6', error='disconnect_consent_required')
        self.cli('status', '--confirm-ipv6', '--confirm-ipv6', error='invalid_arguments')
        self.cli('pf-status', '--confirm-ipv6', error='invalid_arguments')
        self.cli('pf-release', '--accept-direct', '--confirm-ipv6', error='invalid_arguments')

    @unittest.skipUnless(sys.platform == 'darwin' and shutil.which('cargo'), 'macOS Cargo harness')
    def test_signed_service_lifecycle_and_recovery(self):
        self.lifecycle(ipv6=False)

    @unittest.skipUnless(sys.platform == 'darwin' and shutil.which('cargo'), 'macOS Cargo harness')
    def test_ipv6_signed_service_lifecycle_and_recovery(self):
        self.ipv6_file()
        self.lifecycle(ipv6=True)

    def lifecycle(self, *, ipv6):
        def save(name, action, *options):
            if ipv6 and action not in ('pf-status', 'pf-release'):
                options += ('--confirm-ipv6',)
            report = self.cli(action, *options)
            (self.base / name).write_text(report['administrator_command'])
            return report

        for name, value in [('running', installed.RUNNING), ('stopped', installed.STOPPED),
                            ('process', installed.PROCESS), ('requirement', self.requirement)]:
            (self.base / name).write_text(value)
        digest = self.base / 'default.sha256'
        digest.write_text(hashlib.sha256(self.profile.read_bytes()).hexdigest() + '\n')
        digest.chmod(0o600)
        save('standalone', 'start')
        result = save('approve', 'approve-install')
        self.assertTrue(result['desktop_signature_verified'])
        self.assertFalse(result['desktop_approval_present'])
        self.assertEqual(result['desktop_version'], PRODUCT_VERSION)
        self.assertIn(hashlib.sha256(self.launcher.read_bytes()).hexdigest(), result['administrator_command'])
        # Only the marker metadata is visible to an ordinary user. The Rust
        # fixture creates the real protected record in the temporary tree.
        self.marker.write_text('marker')
        self.marker.chmod(0o600)
        self.assertTrue(save('start', 'start')['desktop_approval_present'])
        save('status', 'status')
        self.job = installed.RUNNING
        save('arm', 'pf-arm', '--accept-disconnect')
        save('stop', 'stop')
        save('release', 'pf-release', '--accept-direct')
        save('inspect', 'pf-status')
        self.marker.unlink()
        with patch.dict(os.environ, VPN_MACGUARD_FIXTURE=str(self.base)):
            result = cargo('test', '--ignored', 'macguard_handoff',
                           home=self.home / 'cargo', target=self.home / 'build')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('macguard_handoff ... ok', result.stdout)
