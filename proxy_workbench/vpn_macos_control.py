"""Non-elevated preview for the separate, administrator-run macOS control entry."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys

from . import device_bundle, vpn_distribution, vpn_macos_status as status
from .vpn_exits import VpnError
from .vpn_macos_service import BASE
from .vpn_profile_review import approved_default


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


def _preview(action, profile, team):
    raw = device_bundle._read(profile, 65536)
    approved_default(raw, target='macos')
    helper = _helper(team)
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
    if (status._job(installed=True) != (service, job)
            or (pid and status._core(pid) != (core, start))):
        raise VpnError('service_changed')
    if action != 'status' and (action == 'stop') != bool(pid):
        raise VpnError('wrong_state')
    # No paths or uncontrolled strings from the profile enter this command.
    command = [status._HELPER, 'macos-control', action, team, helper,
               hashlib.sha256(raw).hexdigest(), runs, pid or '-', start_digest]
    return dict(service=service, action=action, administrator_command=' '.join(command),
                requested=False, installed_profile_verified=False, protection_verified=False)


def main(args):
    if args in (['-h'], ['--help']):
        print('usage: proxy-workbench vpn-policy macos-status installed {status,start,stop} '
              '--profile FILE --team-id TEAM\n'
              'Prepare a fixed command for the administrator. No elevation or service changes.')
        return 0
    try:
        if (len(args) != 5 or args[0] not in ('status', 'start', 'stop')
                or set(args[1::2]) != {'--profile', '--team-id'}):
            raise VpnError('invalid_arguments')
        options = dict(zip(args[1::2], args[2::2]))
        if not re.fullmatch('[A-Z0-9]{10}', options['--team-id']):
            raise VpnError('invalid_team_id')
        if sys.platform != 'darwin':
            raise VpnError('unsupported_platform')
        if not os.getuid() or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
            raise VpnError('ordinary_user_required')
        print(json.dumps(_preview(args[0], options['--profile'], options['--team-id'])))
        return 0
    except VpnError as exc:
        error = exc.code
    except (OSError, ValueError):
        error = 'review_local_files'
    print(json.dumps({'error': error}), file=sys.stderr)
    return 2
