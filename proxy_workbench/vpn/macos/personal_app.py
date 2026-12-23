"""Verify the separate Personal VPN app before an explicit launch. No VPN changes here."""
from __future__ import annotations

import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys

from proxy_workbench.base import branding, local_files as corporate_bundle
from ..exits import VpnError

IDENTIFIER = 'org.proxyworkbench.app.PersonalVPN'
NAME = 'Proxy Workbench VPN'
EXECUTABLE = 'WorkbenchPersonalVPN'
CAPABILITY = 'com.apple.developer.networking.vpn.api'


def _run(*command):
    result = subprocess.run(command, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}, timeout=30,
                            stdin=subprocess.DEVNULL, capture_output=True)
    if result.returncode:
        raise VpnError('personal_signature')
    return result.stdout


def _check_path(path):
    info = path.lstat()
    if (not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)) or info.st_mode & 0o7002
            or info.st_uid not in (0, os.getuid()) or (info.st_mode & 0o020 and not (
                info.st_uid == 0 and info.st_gid == 80))):
        raise VpnError('personal_bundle')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _inventory(app):
    contents = app / 'Contents'
    binary = contents / 'MacOS' / EXECUTABLE
    manifest = contents / 'Info.plist'
    paths = [app, contents, manifest, binary.parent, binary]
    stamps = tuple(_check_path(p) for p in paths)
    if not binary.is_file() or not os.access(binary, os.X_OK) or not 0 < stamps[2][2] <= 65536:
        raise VpnError('personal_bundle')
    with manifest.open('rb') as stream:
        metadata = plistlib.loads(stream.read(65537))
    if (not isinstance(metadata, dict) or metadata.get('CFBundleIdentifier') != IDENTIFIER
            or metadata.get('CFBundleExecutable') != EXECUTABLE or metadata.get('CFBundlePackageType') != 'APPL'
            or metadata.get('WorkbenchVersion') != branding.PRODUCT_VERSION):
        raise VpnError('personal_bundle')
    return stamps, metadata.get('WorkbenchTeam')


def inspect(app, *, team=None, launch=False):
    """No executable is run by inspection. Only a pinned Developer ID can be launched."""
    if sys.platform != 'darwin':
        raise VpnError('unsupported_platform')
    if os.getuid() == 0 or os.getuid() != os.geteuid():
        raise VpnError('ordinary_user_required')
    if (team is not None and not re.fullmatch('[A-Z0-9]{10}', team)) or (launch and not team):
        raise VpnError('personal_team')
    try:
        path = corporate_bundle.local_path(app)
        if path.name != NAME + '.app' or path.is_symlink():
            raise VpnError('personal_bundle')
        inventory = _inventory(path)
        signer = inventory[1]
        args = ['/usr/bin/codesign', '--verify', '--deep', '--strict']
        if team:
            if signer != team:
                raise VpnError('personal_team')
            req = (f'=anchor apple generic and identifier "{IDENTIFIER}" '
                   'and certificate 1[field.1.2.840.113635.100.6.2.6] exists '
                   'and certificate leaf[field.1.2.840.113635.100.6.1.13] exists '
                   f'and certificate leaf[subject.OU] = "{team}"')
            args.extend(['-R', req])
        _run(*args, str(path))
        if team:
            raw = _run('/usr/bin/codesign', '-d', '--entitlements', '-', str(path))
            rights = plistlib.loads(raw)
            if (not isinstance(rights, dict) or rights.get(CAPABILITY) != ['allow-vpn']
                    or rights.get('com.apple.application-identifier') != team + '.' + IDENTIFIER
                    or rights.get('com.apple.developer.team-identifier') != team
                    or rights.get('com.apple.security.get-task-allow', False) is not False):
                raise VpnError('personal_signature')
        if launch:
            if path.parent not in (Path('/Applications'), Path.home() / 'Applications'):
                raise VpnError('personal_location')
            _check_path(path.parent)
            _run('/usr/sbin/spctl', '--assess', '--type', 'execute', '--ignore-cache', '--no-cache', str(path))
        if _inventory(path) != inventory:
            raise VpnError('personal_bundle')
        if launch:
            _run('/usr/bin/open', str(path))
        return dict(version=branding.PRODUCT_VERSION, identifier=IDENTIFIER,
                    publisher_verified=team is not None, opened=launch, protocol='ikev2')
    except VpnError:
        raise
    except (OSError, ValueError, TypeError, plistlib.InvalidFileException, subprocess.SubprocessError):
        raise VpnError('personal_bundle') from None
