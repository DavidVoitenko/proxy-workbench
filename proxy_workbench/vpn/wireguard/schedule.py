"""One fixed port, one daily UTC start per reviewed WireGuard profile."""
from __future__ import annotations

from contextlib import closing
import http.client
import json
import os
import re
import socket
import stat
import struct
import sys
import time

from .. import core as vpn_core, distribution as vpn_distribution
from ..exits import VpnError


def slots(values, members):
    if not values:
        return ()
    if len(values) != members or not 2 <= members <= 8:
        raise VpnError('invalid_schedule')
    starts = []
    for value in values:
        match = re.fullmatch(r'([01][0-9]|2[0-3]):([0-5][0-9])(?::([0-5][0-9]))?', value)
        if not match:
            raise VpnError('invalid_schedule')
        start = int(match[1])*3600 + int(match[2])*60 + int(match[3] or 0)
        if starts and start <= starts[-1]:
            raise VpnError('invalid_schedule')
        starts.append(start)
    return tuple(starts)


def active(starts, timestamp):
    """The last slot carries across midnight until the next day's first slot."""
    second = int(timestamp) % 86400
    return next((i for i in reversed(range(len(starts))) if starts[i] <= second), len(starts)-1)


def _name(index):
    return f'own-wg-{index+1}'


def configure(configs, current):
    # The original rules, credentials and listener stay identical. Only
    # the peer list, initial choice and private local control socket differ.
    doc = json.loads(configs[0].to_bytes())
    nodes = []
    for i, config in enumerate(configs):
        node, = json.loads(config.to_bytes())['proxies']
        nodes.append(dict(node, name=_name(i)))
    doc['proxies'] = nodes
    doc['proxy-groups'][0]['proxies'] = [n['name'] for n in nodes[current:]+nodes[:current]]
    doc['external-controller-unix'] = 'selection.sock'
    return vpn_core._encode(doc)


def _same_process(sock, pid):
    if sys.platform == 'darwin':
        # SOL_LOCAL / LOCAL_PEERPID in the Darwin SDK.
        return sock.getsockopt(0, 2) == pid
    peer, uid, _ = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    return peer == pid and uid == os.geteuid()


def _request(member, selection=None):
    """One local selector only. No caller-supplied path, URL, target or headers."""
    path = member.directory / 'selection.sock'
    info = path.lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
        raise VpnError('selector_unverified')
    if member.poll() is not None:
        raise VpnError('core_stopped')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        sock.connect(str(path))
        if (not _same_process(sock, member.pid) or member.poll() is not None
                or not os.path.samestat(info, path.lstat())):
            raise VpnError('selector_unverified')
        data = b'' if selection is None else json.dumps({'name':_name(selection)}).encode('ascii')
        method = 'PUT' if data else 'GET'
        request = (f'{method} /proxies/Personal HTTP/1.1\r\nHost: localhost\r\n'
                   f'Content-Type: application/json\r\nContent-Length: {len(data)}\r\nConnection: close\r\n\r\n')
        sock.sendall(request.encode('ascii')+data)
        with closing(http.client.HTTPResponse(sock)) as reply:
            reply.begin()
            if selection is not None:
                if reply.status != 204:
                    raise VpnError('switch_unconfirmed')
                return
            if reply.status != 200:
                raise VpnError('selector_unverified')
            content = reply.read(32769)
            if len(content)>32768:
                raise VpnError('selector_unverified')
            return json.loads(content, object_pairs_hook=vpn_distribution._unique)


def verify(member, count, current, *, initial=False):
    deadline = time.monotonic() + (3 if initial else 0)
    while True:
        try:
            state = _request(member)
            if (not isinstance(state,dict) or state.get('type') != 'Selector'
                    or state.get('now') != _name(current)
                    or not isinstance(state.get('all'),list)
                    or sorted(state['all']) != sorted(_name(i) for i in range(count))):
                raise VpnError('selector_unverified')
            return
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() >= deadline:
                raise VpnError('selector_unavailable') from None
            time.sleep(.05)
        except VpnError:
            raise
        except (OSError, ValueError, TypeError, RecursionError, http.client.HTTPException):
            raise VpnError('selector_unverified') from None


def switch(member, count, current, target):
    if not 0 <= target < count or target == current:
        raise VpnError('invalid_schedule')
    verify(member, count, current)
    try:
        _request(member, target)
        verify(member, count, target)
    except (OSError, TypeError, ValueError, http.client.HTTPException):
        # The owner closes the whole launch. Do not select another exit.
        raise VpnError('switch_unconfirmed') from None
