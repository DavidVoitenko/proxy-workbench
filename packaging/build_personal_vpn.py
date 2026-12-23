"""Build the separate macOS Personal VPN application. Unsigned service access is disabled."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proxy_workbench.base import branding, local_files as corporate_bundle
from proxy_workbench.vpn.macos import personal_app as vpn
from proxy_workbench.vpn.exits import VpnError

SOURCES = ROOT / 'native' / 'personal-vpn'
ARCHES = ('arm64', 'x86_64')


def _profile(raw, team, certificate):
    """The embedded provisioning profile must cover exactly this client and signer."""
    decoded = subprocess.run(['/usr/bin/security', 'cms', '-D'], input=raw,
                             capture_output=True, timeout=30, check=True).stdout
    profile = plistlib.loads(decoded)
    rights = profile['Entitlements']
    account = team + '.' + vpn.IDENTIFIER
    expires = profile['ExpirationDate']
    if (profile.get('TeamIdentifier') != [team] or 'OSX' not in profile.get('Platform', ())
            or profile.get('ProvisionsAllDevices') is not True
            or not isinstance(expires, datetime) or expires.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc)
            or rights.get('com.apple.application-identifier') != account
            or rights.get('com.apple.developer.team-identifier') != team
            or rights.get('com.apple.security.get-task-allow', False) is not False
            or rights.get(vpn.CAPABILITY) != ['allow-vpn']
            or not any(hashlib.sha1(cert).hexdigest().upper() == certificate
                       for cert in profile['DeveloperCertificates'])):
        raise ValueError('profile')
    return {'com.apple.application-identifier': account,
            'com.apple.developer.team-identifier': team, vpn.CAPABILITY: ['allow-vpn']}


def _compile(folder):
    objects = []
    for arch in ARCHES:
        output = folder / arch
        subprocess.run(['/usr/bin/xcrun', 'swiftc', '-O', '-target', arch + '-apple-macosx13.0',
                        '-module-name', vpn.EXECUTABLE, SOURCES / 'PersonalVPN.swift', SOURCES / 'main.swift',
                        '-o', output], check=True, timeout=300)
        objects.append(output)
    return objects


def build(args):
    if sys.platform != 'darwin' or os.getuid() == 0:
        raise ValueError('macOS login required')
    parent = corporate_bundle.local_path(args.output)
    vpn._check_path(parent)
    path = parent / (vpn.NAME + '.app')
    if not parent.is_dir() or os.path.lexists(path):
        raise ValueError('new destination required')
    if bool(args.identity) != bool(args.team_id) or bool(args.profile) != bool(args.identity):
        raise ValueError('incomplete signing request')
    if args.notary_profile and not args.identity:
        raise ValueError('notarization requires signing')
    version = branding.PRODUCT_VERSION
    short = re.match(r'\d+\.\d+\.\d+', version).group(0)
    info = dict(CFBundleName=vpn.NAME, CFBundleDisplayName=vpn.NAME, CFBundleExecutable=vpn.EXECUTABLE,
                CFBundleIdentifier=vpn.IDENTIFIER, CFBundlePackageType='APPL', CFBundleInfoDictionaryVersion='6.0',
                CFBundleShortVersionString=short, CFBundleVersion=version, WorkbenchVersion=version,
                LSMinimumSystemVersion='13.0', NSHighResolutionCapable=True, LSMultipleInstancesProhibited=True,
                NSPrincipalClass='NSApplication', CFBundleDevelopmentRegion='en', CFBundleLocalizations=['en', 'ru'])
    with corporate_bundle._directory(parent) as root, tempfile.TemporaryDirectory(dir=parent) as temp:
        folder = Path(temp)
        app = folder / path.name
        contents = app / 'Contents'
        executable = contents / 'MacOS' / vpn.EXECUTABLE
        executable.parent.mkdir(parents=True)
        signature = ['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none']
        if args.identity:
            if (not re.fullmatch('[A-F0-9]{40}', args.identity)
                    or not re.fullmatch('[A-Z0-9]{10}', args.team_id)):
                raise ValueError('invalid signing identity')
            profile = corporate_bundle.local_path(args.profile)
            if profile.is_symlink() or not profile.is_file() or not 1 <= profile.stat().st_size <= 4 * 1024**2:
                raise ValueError('invalid provisioning profile')
            raw = profile.read_bytes()
            entitlements = folder / 'rights.plist'
            entitlements.write_bytes(plistlib.dumps(_profile(raw, args.team_id, args.identity)))
            (contents / 'embedded.provisionprofile').write_bytes(raw)
            info['WorkbenchTeam'] = args.team_id
            signature = ['/usr/bin/codesign', '--force', '--sign', args.identity, '--options', 'runtime',
                         '--timestamp', '--entitlements', entitlements]
        (contents / 'Info.plist').write_bytes(plistlib.dumps(info))
        subprocess.run(['/usr/bin/lipo', '-create', *_compile(folder), '-output', executable], check=True, timeout=30)
        subprocess.run(['/usr/bin/lipo', executable, '-verify_arch', *ARCHES], check=True, timeout=30)
        subprocess.run([*signature, app], check=True, timeout=120)
        vpn.inspect(app, team=args.team_id)
        verify = subprocess.run([executable, '--preflight'], capture_output=True, timeout=20)
        if (verify.returncode != (0 if args.identity else 2)
                or json.loads(verify.stdout) != {'personal_vpn': bool(args.identity)}):
            raise ValueError('capability preflight failed')
        if args.notary_profile:
            import build_macos
            build_macos.notarize(app, args.notary_profile)
            vpn.inspect(app, team=args.team_id)
        if not os.path.samestat(os.fstat(root), parent.lstat()):
            raise ValueError('directory changed')
        corporate_bundle._publish(root, app.relative_to(parent), path.name)
    return dict(bundle=path.name, version=version, architectures=ARCHES, developer_id=bool(args.identity),
                notarized=bool(args.notary_profile), capability=bool(args.identity))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--output', type=Path, required=True, help='existing private output directory')
    parser.add_argument('--identity', help='40 uppercase hexadecimal digits identifying the Developer ID certificate')
    parser.add_argument('--team-id', help='Apple Developer team ID')
    parser.add_argument('--profile', type=Path, help='matching Developer ID provisioning profile')
    parser.add_argument('--notary-profile', help='explicitly submit this signed application using a notarytool profile')
    args = parser.parse_args(argv)
    try:
        result = build(args)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, VpnError,
            plistlib.InvalidFileException, subprocess.SubprocessError) as exc:
        cause = str(exc) if type(exc) is ValueError and str(exc) in (
            'new destination required', 'incomplete signing request', 'invalid signing identity',
            'invalid provisioning profile', 'macOS login required', 'capability preflight failed'
        ) else type(exc).__name__
        print(json.dumps({'ok': False, 'error': cause}), file=sys.stderr)
        return 1
    print(json.dumps(dict(ok=True, **result)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
