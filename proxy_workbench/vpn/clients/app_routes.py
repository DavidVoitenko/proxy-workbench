"""Private, offline Mihomo profile for one approved exit and named TCP clients."""
from __future__ import annotations

from ctypes import ArgumentError
import hmac
import json
import os
from pathlib import PurePath
import re
import socket
from subprocess import Popen, SubprocessError
import sys

from . import policy_review as device_policy_review, devices as vpn_devices
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import route_policy
from .. import core as vpn_core
from ..exits import VpnError


MAX_APPS = 64
MAX_NAME = 128
_MAX_BYTES = 64 * 1024
_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+ -]*')


def validate_apps(apps, direct_apps, blocked_apps, confirm_direct):
    """Require one unambiguous action for each name, before resolving any secrets."""
    if type(apps) is not list or not apps or type(direct_apps) is not list or type(blocked_apps) is not list:
        raise VpnError('invalid_apps')
    if len(apps) + len(direct_apps) + len(blocked_apps) > MAX_APPS:
        raise VpnError('invalid_apps')
    if confirm_direct is not bool(direct_apps):
        raise VpnError('confirmation_required')
    seen = set()
    for name in apps + direct_apps + blocked_apps:
        if (type(name) is not str or len(name) > MAX_NAME or not _NAME.fullmatch(name)
                or name.endswith((' ', '.')) or name.lower() in seen):
            raise VpnError('invalid_apps')
        seen.add(name.lower())


def _selection(exits, apps, direct_apps, blocked_apps, confirm_direct):
    if type(exits) not in (tuple, list) or len(exits) != 1:
        raise VpnError('invalid_pool')
    exit_, = vpn_devices._approved(exits)
    validate_apps(apps, direct_apps, blocked_apps, confirm_direct)
    return exit_


def render(exits, apps, *, direct_apps=None, blocked_apps=None, confirm_direct=False,
           include_credentials=False, confirm=False) -> vpn_core.PrivateConfig:
    """Keep UDP and unknown processes blocked even with explicit direct exceptions."""
    vpn_devices._check_consent(include_credentials, confirm)
    direct_apps = [] if direct_apps is None else direct_apps
    blocked_apps = [] if blocked_apps is None else blocked_apps
    exit_ = _selection(exits, apps, direct_apps, blocked_apps, confirm_direct)
    proxies = vpn_core._proxies([exit_], include_credentials=include_credentials)
    rules = ['NETWORK,UDP,REJECT']
    rules.extend(f'PROCESS-NAME,{name},REJECT' for name in blocked_apps)
    rules.extend(f'PROCESS-NAME,{name},exit-{exit_.id}' for name in apps)
    rules.extend(f'PROCESS-NAME,{name},DIRECT' for name in direct_apps)
    rules.append('MATCH,REJECT')
    profile = vpn_core._encode({
        'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'find-process-mode': 'always',
        'proxies': proxies, 'rules': rules,
    })
    if not verify(profile.to_bytes(), exits, apps, direct_apps=direct_apps, blocked_apps=blocked_apps,
                  confirm_direct=confirm_direct, include_credentials=include_credentials):
        raise VpnError('invalid_profile')
    return profile


def verify(content, exits, apps, *, direct_apps=None, blocked_apps=None, confirm_direct=False,
           include_credentials=False) -> bool:
    """Check the supplied bytes against the original selection, without rerendering."""
    if type(content) is not bytes or not 0 < len(content) <= _MAX_BYTES or type(include_credentials) is not bool:
        return False
    try:
        direct_apps = [] if direct_apps is None else direct_apps
        blocked_apps = [] if blocked_apps is None else blocked_apps
        exit_ = _selection(exits, apps, direct_apps, blocked_apps, confirm_direct)
        doc = json.loads(content.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (type(doc) is not dict or set(doc) != {'mode', 'allow-lan', 'ipv6', 'find-process-mode', 'proxies', 'rules'}
                or doc['mode'] != 'rule' or doc['allow-lan'] is not False or doc['ipv6'] is not False
                or doc['find-process-mode'] != 'always'):
            return False
        tag = 'exit-' + exit_.id
        if device_policy_review._members(doc['proxies'], clash=True) != [tag]:
            return False
        proxy, = doc['proxies']
        entry = exit_.entry
        endpoint = entry.endpoint
        kind = 'socks5' if endpoint.scheme in ('socks5', 'socks5h') else 'http'
        if ((proxy['server'], proxy['port'], proxy['type']) != (endpoint.host, endpoint.port, kind)
                or (kind == 'http' and proxy['tls'] != (endpoint.scheme == 'https'))):
            return False
        # The exit ID deliberately survives password changes. Check each
        # credential against the current approval independently of that ID.
        if include_credentials and entry.username is not None:
            for field in ('username', 'password'):
                if not hmac.compare_digest(proxy[field].encode(), getattr(entry, field).encode()):
                    return False
        elif 'username' in proxy or 'password' in proxy:
            return False
        rules = doc['rules']
        expected = [(name, target) for names, target in
                    ((blocked_apps, 'REJECT'), (apps, tag), (direct_apps, 'DIRECT')) for name in names]
        if (type(rules) is not list or len(rules) != len(expected) + 2
                or rules[0] != 'NETWORK,UDP,REJECT' or rules[-1] != 'MATCH,REJECT'):
            return False
        return all(line.split(',') == ['PROCESS-NAME', name, target]
                   for line, (name, target) in zip(rules[1:-1], expected, strict=True))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError,
            OverflowError, personal.PersonalError):
        return False


def verified_child(client, children):
    """Match one accepted loopback socket to a live, explicitly launched child.

    children maps retained Popen objects to approved absolute executable paths.
    A completed launch does not authorize or disqualify another launch.
    Never take a name, PID or path from the incoming request.
    """
    return _verified_client(client, children)


def _verified_client(client, children, *, own_path=None):
    """Only the macOS launcher may also nominate its own executable."""
    try:
        local, peer = client.getsockname(), client.getpeername()
        if (client.family != socket.AF_INET or local[0] != '127.0.0.1' or peer[0] != local[0]
                or local == peer or client.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
                or type(children) is not dict or len(children) > MAX_APPS):
            raise VpnError('unverified_client')
        approved = {}
        pids = set()
        for child, path in children.copy().items():
            if (not isinstance(child, Popen) or not isinstance(path, PurePath)
                    or not path.is_absolute() or '..' in path.parts or type(child.pid) is not int
                    or not 0 < child.pid <= 0xffffffff or child.pid == os.getpid()):
                raise VpnError('unverified_client')
            # Only a definite exit removes a candidate. Never query an old PID
            # or carry its path over to a replacement with a recycled PID.
            status = child.poll()
            if type(status) is int:
                continue
            if status is not None or child.pid in pids:
                raise VpnError('unverified_client')
            pids.add(child.pid)
            approved[child] = path
        if not approved and own_path is None:
            raise VpnError('unverified_client')
        if sys.platform == 'darwin':
            from ..macos.app_routes import _identify
            child, executable = _identify(approved, peer[1], local[1], include_self=own_path is not None)
        elif sys.platform == 'win32' and own_path is None:
            from ..windows.app_routes import _identify
            child, executable = _identify(approved, peer[1], local[1])
        else:
            raise VpnError('unverified_client')
        expected = own_path if child is None else approved[child]
        if (expected is None or str(executable) != str(expected) or (child is not None and child.poll() is not None)
                or client.getsockname() != local or client.getpeername() != peer):
            raise VpnError('unverified_client')
        return child, expected.name
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, SubprocessError, ArgumentError):
        raise VpnError('unverified_client') from None
