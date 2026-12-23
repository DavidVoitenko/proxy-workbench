"""Non-elevated preview for the separate, administrator-run macOS control entry."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
import time
from pathlib import Path

from ..devices import bundle as device_bundle
from .. import distribution as vpn_distribution
from . import status
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from ..exits import VpnError
from .service import BASE, IPV6_PROFILE
from ..clients.profile_review import approved_default

_BUNDLE = Path('/Applications') / (PRODUCT_NAME + '.app')


def _paired():
    # Read only the protected marker's metadata. A stale standalone command
    # must not silently cross an administrator's installation change.
    try:
        info = (BASE / 'desktop.approved').lstat()
    except FileNotFoundError:
        return False
    if (info.st_uid or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= 512):
        raise VpnError('unsafe_installation')
    return True


def _desktop(team):
    """Bind the launcher to its complete signed Desktop bundle at the fixed target."""
    from proxy_workbench.desktop.updates.desktop_macos import _app_requirement
    launcher = _BUNDLE / 'Contents' / 'MacOS' / PRODUCT_NAME
    for path in (_BUNDLE, _BUNDLE / 'Contents', launcher.parent):
        info = path.lstat()
        if info.st_uid or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o7022:
            raise VpnError('unsafe_installation')
    with vpn_distribution._read(launcher, private=False) as (stream, info):
        if (info.st_uid or info.st_mode & 0o7022 or not info.st_mode & 0o100
                or not 0 < info.st_size <= 64 * 1024**2):
            raise VpnError('unsafe_installation')
        requirement = _app_requirement(team, PRODUCT_VERSION)
        if status._read('/usr/bin/codesign', '--verify', '--strict', '--deep',
                        '-R', requirement, str(_BUNDLE))[0] != 0:
            raise VpnError('desktop_signature_unverified')
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _helper(team):
    path = BASE / 'vpn-helper'
    for parent in reversed(path.parents):
        info = parent.lstat()
        if info.st_uid or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o7022:
            raise VpnError('unsafe_installation')
    requirement = ('=anchor apple generic and certificate 1[field.1.2.840.113635.100.6.2.6] exists '
                   'and certificate leaf[field.1.2.840.113635.100.6.1.13] exists '
                   f'and certificate leaf[subject.OU] = "{team}"')
    with vpn_distribution._read(path, private=False) as (stream, info):
        if (info.st_uid or info.st_mode & 0o7022 or not info.st_mode & 0o100
                or not 0 < info.st_size <= 64 * 1024**2):
            raise VpnError('unsafe_installation')
        if status._read('/usr/bin/codesign', '--verify', '--strict', '-R', requirement, str(path))[0] != 0:
            raise VpnError('signature_unverified')
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _preview(action, profile, team, *, confirm_ipv6=False):
    raw = device_bundle._read(profile, 65536)
    approved_default(raw, target='macos', ipv6_tcp=confirm_ipv6)
    helper = _helper(team)
    paired = action != 'stop' and _paired()
    if action == 'approve-install' and paired:
        raise VpnError('approval_exists')
    desktop = _desktop(team) if action == 'approve-install' or paired else None
    service, job = status._job(installed=True)
    if service not in ('running', 'stopped'):
        raise VpnError('service_' + service)
    pid, runs = job
    start_digest = '-'
    if pid:
        core, start = status._core(pid)
        if core != 'matched':
            raise VpnError('process_unverified')
        start_digest = hashlib.sha256(' '.join(start).encode('ascii')).hexdigest()
    if ((action != 'stop' and paired != _paired())
            or status._job(installed=True) != (service, job)
            or (pid and status._core(pid) != (core, start))):
        raise VpnError('service_changed')
    if (action in ('stop', 'pf-arm') and not pid) or (action in ('start', 'approve-install') and pid):
        raise VpnError('wrong_state')
    # No paths or uncontrolled strings from the profile enter this command.
    command = [status._HELPER, 'macos-control', action, team, helper,
               hashlib.sha256(raw).hexdigest(), runs, pid or '-', start_digest]
    if desktop:
        command.extend(['--desktop-sha256', desktop])
    if action in ('start', 'approve-install', 'pf-arm'):
        command.extend(['--reviewed-at', str(int(time.time()))])
    if action == 'pf-arm':
        command.append('--accept-disconnect')
    report = dict(service=service, action=action, administrator_command=' '.join(command),
                  requested=False, installed_profile_verified=False, protection_verified=False)
    if confirm_ipv6:
        report.update(IPV6_PROFILE)
    if desktop:
        report.update(desktop_version=PRODUCT_VERSION, desktop_signature_verified=True)
    if action != 'stop':
        report['desktop_approval_present'] = paired
    if action == 'approve-install':
        report['warning'] = 'Binds this installation to the signed Desktop build. Review both publisher hashes.'
    return report


def main(args):
    if args in (['-h'], ['--help']):
        print('usage: proxy-workbench vpn-policy macos-status installed ACTION [OPTIONS]\n'
              '  {approve-install,status,start,stop} --profile FILE [--confirm-ipv6] --team-id TEAM\n'
              '  pf-arm --profile FILE [--confirm-ipv6] --team-id TEAM --accept-disconnect\n'
              '  pf-status --team-id TEAM\n'
              '  pf-release --team-id TEAM --accept-direct\n'
              'Use --confirm-ipv6 only for the TCP/IPv6 export via the approved HTTPS proxy.\n'
              'approve-install binds a stopped job to the signed /Applications Desktop build.\n'
              'WARNING: PF may disconnect this Mac until local recovery. Release permits direct traffic.\n'
              'Release requires a stopped or unloaded job and fresh administrator terminal confirmation.\n'
              'Prepare a fixed command for the administrator. No elevation or service changes.')
        return 0
    try:
        action = args[0] if args else ''
        flags = {'pf-arm': '--accept-disconnect', 'pf-release': '--accept-direct'}
        flag = flags.get(action)
        options = list(args[1:])
        if flag:
            if flag not in options:
                raise VpnError('disconnect_consent_required' if action == 'pf-arm' else 'direct_consent_required')
            options.remove(flag)
        independent = action in ('pf-status', 'pf-release')
        confirm_ipv6 = not independent and '--confirm-ipv6' in options
        if confirm_ipv6:
            options.remove('--confirm-ipv6')
        required = {'--team-id'} if independent else {'--profile', '--team-id'}
        if (not independent and action not in ('approve-install', 'status', 'start', 'stop', 'pf-arm')
                or len(options) != 2 * len(required) or set(options[::2]) != required):
            raise VpnError('invalid_arguments')
        options = dict(zip(options[::2], options[1::2]))
        if not re.fullmatch('[A-Z0-9]{10}', options['--team-id']):
            raise VpnError('invalid_team_id')
        if sys.platform != 'darwin':
            raise VpnError('unsupported_platform')
        if not os.getuid() or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
            raise VpnError('ordinary_user_required')
        team = options['--team-id']
        if independent:
            command = [status._HELPER, 'macos-control', action, team, _helper(team)]
            if flag:
                command.append(flag)
            report = dict(action=action, administrator_command=' '.join(command), requested=False,
                          installed_profile_verified=False, protection_verified=False)
        else:
            report = _preview(action, options['--profile'], team, confirm_ipv6=confirm_ipv6)
        if action.startswith('pf-'):
            report['warning'] = ('Use a local administrator console. Arming may disconnect this Mac '
                                 'even after the job exits. Release allows direct traffic.')
        print(json.dumps(report))
        return 0
    except VpnError as exc:
        error = exc.code
    except (OSError, ValueError):
        error = 'review_local_files'
    print(json.dumps({'error': error}), file=sys.stderr)
    return 2
