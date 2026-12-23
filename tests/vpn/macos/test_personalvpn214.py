"""Offline IKEv2 policy and Mac app delivery. No system profiles or traffic."""
from __future__ import annotations

from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.macos import personal_app as native
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_personal_vpn as build


class Provisioning(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_profile_requires_explicit_capability_and_bound_developer_id(self):
        certificate = b'disposable fixture'
        identity = hashlib.sha1(certificate).hexdigest().upper()
        team = 'ABCD123456'
        rights = {native.CAPABILITY: ['allow-vpn'], 'com.apple.developer.team-identifier': team,
                  'com.apple.application-identifier': team + '.' + native.IDENTIFIER}
        expires = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
        profile = dict(TeamIdentifier=[team], Platform=['OSX'], ProvisionsAllDevices=True,
                       ExpirationDate=expires, Entitlements=rights, DeveloperCertificates=[certificate])
        with patch.object(subprocess, 'run') as cms:
            cms.return_value.stdout = plistlib.dumps(profile)
            self.assertEqual(build._profile(b'fixture', team, identity), rights)
            self.assertEqual(cms.call_args.kwargs['input'], b'fixture')
            for delta in [dict(TeamIdentifier=['AAAABBBBBB']), dict(ProvisionsAllDevices=False),
                          dict(ExpirationDate=expires - timedelta(days=2)), dict(Platform=['iOS']),
                          dict(DeveloperCertificates=[b'other']), dict(Entitlements={}),
                          dict(Entitlements={**rights, native.CAPABILITY: []}),
                          dict(Entitlements={**rights, 'com.apple.security.get-task-allow': True}),
                          dict(Entitlements={**rights, 'com.apple.application-identifier': team + '.*'})]:
                cms.return_value.stdout = plistlib.dumps(dict(profile, **delta))
                with self.assertRaises(ValueError):
                    build._profile(b'fixture', team, identity)

    def invoke(self, path, *options, status=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = __main__.main(['host-vpn', 'personal', '--app', str(path), '--json', *options])
        self.assertEqual(rc, status, out.getvalue())
        reply = json.loads(out.getvalue())
        self.assertNotIn(str(path), out.getvalue())
        return reply

    def test_no_launch_on_other_platform(self):
        with patch.object(sys, 'platform', 'linux'), patch.object(subprocess, 'run') as run:
            self.assertEqual(self.invoke('irrelevant.app', '--open', status=1)['code'], 'unsupported_platform')
            run.assert_not_called()

    @unittest.skipUnless(sys.platform == 'darwin' and os.getuid() != 0, 'Mac application handoff')
    def test_launch_requires_fixed_location_entitlement_signer_and_gatekeeper(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        app = root / 'Applications' / (native.NAME + '.app')
        binary = app / 'Contents' / 'MacOS' / native.EXECUTABLE
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b'not executable content')
        binary.chmod(0o700)
        team = 'ABCDE12345'
        info = dict(CFBundleIdentifier=native.IDENTIFIER, CFBundleExecutable=native.EXECUTABLE,
                    CFBundlePackageType='APPL', WorkbenchVersion=native.branding.PRODUCT_VERSION,
                    WorkbenchTeam=team)
        (app / 'Contents/Info.plist').write_bytes(plistlib.dumps(info))
        options = ('--open', '--team-id', team)
        entitlements = {native.CAPABILITY: ['allow-vpn'], 'com.apple.developer.team-identifier': team,
                        'com.apple.application-identifier': team + '.' + native.IDENTIFIER}
        with patch.object(Path, 'home', return_value=root), patch.object(native, '_run') as run:
            self.assertEqual(self.invoke(app, '--open', status=1)['code'], 'personal_team')
            self.assertEqual(self.invoke(app, '--open', '--team-id', 'ABCDE33333', status=1)['code'], 'personal_team')
            run.assert_not_called()
            run.return_value = plistlib.dumps({})
            self.assertFalse(self.invoke(app, *options, status=1)['ok'])
            self.assertTrue(all(call.args[0] == '/usr/bin/codesign' for call in run.call_args_list))
            run.reset_mock()
            run.return_value = plistlib.dumps(entitlements)
            self.assertTrue(self.invoke(app, *options)['opened'])
            self.assertEqual([x.args[0] for x in run.call_args_list],
                             ['/usr/bin/codesign', '/usr/bin/codesign', '/usr/sbin/spctl', '/usr/bin/open'])
            self.assertIn(team, run.call_args_list[0].args[-2])

            def attempt(command, *args):
                if command == '/usr/sbin/spctl':
                    binary.write_bytes(b'changed')
                self.assertNotEqual(command, '/usr/bin/open')
                return plistlib.dumps(entitlements)

            run.side_effect = attempt
            self.assertFalse(self.invoke(app, *options, status=1)['ok'])

    @unittest.skipUnless(sys.platform == 'darwin' and os.getuid() != 0 and
                         os.environ.get('PWB_TEST_SWIFT_PERSONAL') == '1', 'opt-in offline Swift compilation')
    def test_actual_universal_app_and_in_memory_session(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        app = tmp / (native.NAME + '.app')
        with patch.dict(os.environ, CLANG_MODULE_CACHE_PATH=str(tmp / 'clang')):
            output = subprocess.run(['/usr/bin/xcrun', 'swiftc', '-parse-as-library',
                                     build.SOURCES / 'PersonalVPN.swift', build.SOURCES / 'OfflineTests.swift',
                                     '-o', tmp / 'test'], capture_output=True, timeout=300)
            self.assertEqual(output.returncode, 0, output.stderr.decode(errors='replace')[-1000:])
            run = subprocess.run([tmp / 'test'], check=True, capture_output=True, timeout=15)
            self.assertEqual(run.stdout.strip(), b'PERSONAL_VPN_OFFLINE_OK')
            result = build.build(build.argparse.Namespace(output=tmp, identity=None, team_id=None,
                                                         profile=None, notary_profile=None))
        self.assertFalse(result['capability'] or result['notarized'] or result['developer_id'])
        preview = self.invoke(app)
        self.assertFalse(preview['publisher_verified'] or preview['opened'])
        self.assertEqual(self.invoke(app, '--team-id', 'ABCDE33333', '--open', status=1)['code'], 'personal_team')
        binary = app / 'Contents' / 'MacOS' / native.EXECUTABLE
        self.assertEqual(set(subprocess.check_output(['/usr/bin/lipo', '-archs', binary]).split()),
                         {b'arm64', b'x86_64'})
        fake = tmp / 'linked'
        fake.symlink_to(app.parent, target_is_directory=True)
        self.assertFalse(self.invoke(fake / app.name, status=1)['ok'])
        (app / 'Contents' / 'Resources').mkdir(exist_ok=True)
        (app / 'Contents' / 'Resources' / 'extra').write_bytes(b'changed')
        self.assertFalse(self.invoke(app, status=1)['ok'])
