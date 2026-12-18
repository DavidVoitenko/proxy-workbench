"""Non-elevated Desktop actions on administrator-installed Linux system units."""
from __future__ import annotations

import hmac
import os
from pathlib import Path
import secrets
import socket
import stat
import sys
import threading
import time

from . import vpn_linux_status as status
from .route_policy import unique_fields
from .vpn_exits import VpnError
from .vpn_wake import NETWORK_HOLDS


_COMMANDS = {
    'start': ('start', status._CORE), 'stop': ('stop', status._CORE), 'release': ('stop', status._GUARD),
    'homeStart': ('start', status._HOME), 'homeStop': ('stop', status._HOME),
}
_ROOT = Path('/etc/systemd/system')


def _manual_release(unit):
    # Stopping a required systemd unit also stops the services that depend
    # on it. Do not remove the guard if it protects boot or another service.
    return (unit.get('UnitFileState') in ('static', 'disabled')
            and 'RequiredBy' in unit and set(unit['RequiredBy'].split()) <= {status._CORE}
            and unit.get('BoundBy') == '')


def _units():
    """Reject redirected units, pending reloads and unreviewed overrides."""
    stamps = []
    base = Path('/etc/proxy-workbench')
    binary = Path('/usr/local/libexec/proxy-workbench/mihomo')
    # Bind the user decision to the whole administrator-installed set without
    # reading login details. The unit checks the actual hashes before starting.
    files = [base / name for name in ('core.sha256', 'guard.sha256', 'ready.py', 'personal-default-tun.yaml',
                                      'enable.nft', 'remove.nft')]
    for directory in {_ROOT, base, binary.parent}:
        for folder in (directory, *directory.parents):
            info = folder.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                raise VpnError('unavailable')

    def record(path):
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o6022
                or (path.name == 'personal-default-tun.yaml' and info.st_mode & 0o007)):
            raise VpnError('unavailable')
        stamps.append((info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size))

    def unit(name):
        path = _ROOT / name
        record(path)
        proc = status._read('systemctl', '--system', '--no-pager', '--no-ask-password', 'show', '--all',
                            '--property=FragmentPath,DropInPaths,NeedDaemonReload,MainPID,InvocationID,'
                            'UnitFileState,RequiredBy,BoundBy,Wants,BindsTo,PartOf,ConsistsOf', name)
        if proc is None or proc.returncode:
            raise VpnError('unavailable')
        result = unique_fields(line.split('=', 1) for line in proc.stdout.decode('ascii').splitlines())
        if (result.get('FragmentPath') != str(path) or result.get('DropInPaths') != ''
                or result.get('NeedDaemonReload') != 'no' or not result.get('MainPID', '').isdecimal()
                or 'InvocationID' not in result):
            raise VpnError('unavailable')
        stamps.append(result)
        return result

    for path in [*files, binary]:
        record(path)
    # Bind an optional recovery helper to the same one-use review. An
    # installed unit that requires a missing helper fails its own pin check.
    try:
        record(base / 'resume.py')
    except FileNotFoundError:
        pass
    core = unit(status._CORE)
    guard = unit(status._GUARD)
    if 'Wants' not in core or 'BoundBy' not in guard:
        raise VpnError('unavailable')
    installed = dict(files=stamps, invocation=core['InvocationID'])
    shared = status._HOME in core['Wants'].split()
    if shared != (status._HOME in guard['BoundBy'].split()):
        # Without the whole unit set the start decision cannot name its scope.
        raise VpnError('unavailable')
    if shared:
        home = unit(status._HOME)
        if (set(home.get('BindsTo', '').split()) != {status._CORE, status._GUARD}
                or home.get('PartOf') != status._CORE
                or any(home.get(key) != '' for key in ('RequiredBy', 'BoundBy', 'ConsistsOf'))):
            raise VpnError('unavailable')
        for name in ('home-ready.py', 'home.sha256'):
            record(base / name)
        installed['home'] = status._unit(status._HOME)[0]
    return installed, not shared and _manual_release(guard)


def _conflict():
    return any(name.startswith(('tun', 'tap', 'wg', 'tailscale', 'pwb', 'ppp'))
               or (Path('/sys/class/net') / name / 'tun_flags').exists()
               for _, name in socket.if_nameindex())


def _choices(snapshot, delivery):
    actions = []
    can_start = (not delivery['sleeping'] and delivery['network_online'] is not False
                 and delivery['network_state'] not in NETWORK_HOLDS)
    home = snapshot.get('home_unit')
    if snapshot['core'] in ('stopped', 'failed') and snapshot['interface'] == 'missing':
        if snapshot['guard_unit'] == 'active':
            actions.append('release')
        if (snapshot['guard_unit'] in ('active', 'stopped') and can_start
                and home in (None, 'stopped', 'failed') and not _conflict()):
            actions.append('start')
    elif snapshot['core'] in ('running', 'transition', 'restarting'):
        actions.append('stop')
    if home == 'active':
        actions.append('homeStop')
    elif home in ('stopped', 'failed') and snapshot['ready'] and can_start:
        actions.append('homeStart')
    return actions


class Panel:
    def __init__(self):
        self._lock = threading.Lock()
        self._review = None

    def execute(self, host, preview, payload):
        if (sys.platform != 'linux' or os.geteuid() == 0 or os.getuid() != os.geteuid()
                or os.getgid() != os.getegid() or host._quitting or preview.closed):
            raise VpnError('unavailable')
        if not self._lock.acquire(blocking=False):
            raise VpnError('busy')
        try:
            return self._execute(host, preview, payload)
        finally:
            self._lock.release()

    def _execute(self, host, preview, payload):
        review, self._review = self._review, None
        reading = payload == {'action':'status'}
        if not reading:
            if (set(payload) != {'action','confirm','token'} or type(payload['action']) is not str
                    or payload['action'] not in _COMMANDS or payload['confirm'] is not True):
                raise VpnError('invalid_request')
            if (not review or type(payload['token']) is not str or len(payload['token']) != 64
                    or not payload['token'].isascii() or not hmac.compare_digest(review[0], payload['token'])
                    or time.monotonic() >= review[1] or payload['action'] not in review[2]):
                raise VpnError('preview_expired')
        state = preview.delivery.state()
        report = status._snapshot()
        try:
            installed, release = _units()
            if 'home' in installed:
                report['home_unit'] = installed['home']
            actions = _choices(report, state)
            if 'release' in actions and not release:
                actions.remove('release')
                report['release_managed'] = True
        except (OSError, ValueError):
            if reading:
                return dict(report, actions=[])
            raise VpnError('unavailable') from None
        if host._quitting or preview.closed or not preview.delivery.matches_revision(state['revision']):
            raise VpnError('preview_expired')
        binding = (installed, state['revision'], report['core'], report['guard_unit'], report['interface'],
                   report['ipv4'], report['ipv6'])
        if reading:
            token = secrets.token_hex(32)
            self._review = (token, time.monotonic() + 60, actions, binding)
            return dict(report, actions=actions, token=token)
        action = payload['action']
        if review[3] != binding or time.monotonic() >= review[1] or action not in actions:
            raise VpnError('preview_expired')
        # No shell, sudo, arbitrary unit names, interactive authorization or paths from the page.
        proc = status._read('systemctl', '--system', '--no-ask-password', '--no-block', *_COMMANDS[action])
        if proc is None or proc.returncode:
            raise VpnError('unavailable')
        if action == 'stop' and isinstance(installed, dict):
            # Only a confirmed, successfully queued stop is a manual request.
            from .vpn_linux_recovery import record_stop
            record_stop(installed.get('invocation'))
        return dict(queued=action)


def handler(app, payload):
    return app._linux_tun_panel.execute(app._desktop_host, app.vpn_preview, payload)
