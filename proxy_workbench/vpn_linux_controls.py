"""Non-elevated Desktop actions on two administrator-installed Linux system units."""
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


_COMMANDS = {'start': ('start', status._CORE), 'stop': ('stop', status._CORE), 'release': ('stop', status._GUARD)}
_ROOT = Path('/etc/systemd/system')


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
    for path in [*files, binary]:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o6022
                or (path.name == 'personal-default-tun.yaml' and info.st_mode & 0o007)):
            raise VpnError('unavailable')
        stamps.append((info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size))
    for name in (status._CORE, status._GUARD):
        path = _ROOT / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise VpnError('unavailable')
        proc = status._read('systemctl', '--system', '--no-pager', '--no-ask-password', 'show', '--all',
                            '--property=FragmentPath,DropInPaths,NeedDaemonReload,MainPID,InvocationID', name)
        if proc is None or proc.returncode:
            raise VpnError('unavailable')
        result = unique_fields(line.split('=', 1) for line in proc.stdout.decode('ascii').splitlines())
        if (result.get('FragmentPath') != str(path) or result.get('DropInPaths') != ''
                or result.get('NeedDaemonReload') != 'no' or not result.get('MainPID', '').isdecimal()
                or 'InvocationID' not in result):
            raise VpnError('unavailable')
        stamps.append((info.st_dev, info.st_ino, info.st_ctime_ns, result['MainPID'], result['InvocationID']))
    return stamps


def _conflict():
    return any(name.startswith(('tun', 'tap', 'wg', 'tailscale', 'pwb', 'ppp'))
               or (Path('/sys/class/net') / name / 'tun_flags').exists()
               for _, name in socket.if_nameindex())


def _choices(snapshot, delivery):
    actions = []
    if snapshot['core'] in ('stopped', 'failed') and snapshot['interface'] == 'missing':
        if snapshot['guard_unit'] == 'active':
            actions.append('release')
        if (snapshot['guard_unit'] in ('active', 'stopped') and not delivery['sleeping']
                and delivery['network_online'] is not False and delivery['network_state'] not in NETWORK_HOLDS
                and not _conflict()):
            actions.append('start')
    elif snapshot['core'] in ('running', 'transition', 'restarting'):
        actions.append('stop')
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
            installed = _units()
            actions = _choices(report, state)
        except (OSError, ValueError):
            if reading:
                return dict(report, actions=[])
            raise VpnError('unavailable') from None
        if host._quitting or preview.closed or not preview.delivery.matches_revision(state['revision']):
            raise VpnError('preview_expired')
        binding = (installed, state['revision'], report['core'], report['guard_unit'], report['interface'])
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
        return dict(queued=action)


def handler(app, payload):
    return app._linux_tun_panel.execute(app._desktop_host, app.vpn_preview, payload)
