"""Narrow Linux Tailscale LocalAPI adapter. No TCP, shell or credential fallback."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPException, HTTPResponse
import json
import os
import re
import socket
import stat
import struct
import sys

from proxy_workbench.vpn.exits import VpnError


_SOCKET = '/run/tailscale/tailscaled.sock'
_MAX = 8 * 1024 * 1024
_NODE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{2,79}')
_LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,62}')


def node_id(value):
    if type(value) is not str or not _NODE.fullmatch(value):
        raise VpnError('invalid_node')
    return value


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError
        result[key] = value
    return result


class LocalClient:
    """Pin reads and the single masked write to one root-owned daemon."""

    def __init__(self):
        if sys.platform != 'linux':
            raise VpnError('unsupported_platform')
        if os.getuid() != os.geteuid() or os.geteuid() == 0 or os.getgid() != os.getegid():
            raise VpnError('ordinary_user_required')
        self.instance = None

    def _request(self, resource, change=None):
        writing = change is not None
        method = 'PATCH' if writing else 'GET'
        data = json.dumps(change).encode('ascii') if writing else b''
        request = (f'{method} /localapi/v0/{resource} HTTP/1.1\r\n'
                   'Host: local-tailscaled.sock\r\nSec-Tailscale: localapi\r\n'
                   'Content-Type: application/json\r\nConnection: close\r\n'
                   f'Content-Length: {len(data)}\r\n\r\n').encode('ascii') + data
        sent = False
        try:
            info = os.lstat(_SOCKET)
            if info.st_uid != 0 or not stat.S_ISSOCK(info.st_mode):
                raise VpnError('unsafe_daemon')
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(5)
                sock.connect(_SOCKET)
                pid, uid, _ = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                if uid != 0 or pid <= 1:
                    raise VpnError('unsafe_daemon')
                instance = (pid, info.st_dev, info.st_ino)
                if self.instance is None:
                    self.instance = instance
                if self.instance != instance:
                    raise VpnError('state_changed')
                sent = writing
                sock.sendall(request)
                with HTTPResponse(sock) as response:
                    response.begin()
                    if response.status in (401, 403):
                        raise VpnError('permission_denied')
                    if response.status != 200:
                        raise VpnError('outcome_unknown' if writing else 'daemon_unavailable')
                    if writing:
                        # Discard the response. Confirm the result by reading live state.
                        return None
                    raw = response.read(_MAX + 1)
            if len(raw) > _MAX:
                raise ValueError
            value = json.loads(raw, object_pairs_hook=_unique)
            if type(value) is not dict:
                raise ValueError
            return value
        except VpnError:
            raise
        except PermissionError:
            raise VpnError('outcome_unknown' if sent else 'permission_denied') from None
        except (OSError, HTTPException, struct.error):
            raise VpnError('outcome_unknown' if sent else 'daemon_unavailable') from None
        except (ValueError, RecursionError, TypeError):
            raise VpnError('invalid_state') from None

    def selected(self):
        # Status alone can omit a configured but currently unreachable node.
        # Extract only selection fields. Never persist or print a LocalAPI response.
        prefs = self._request('prefs')
        if prefs.get('WantRunning') is not True or prefs.get('LoggedOut', False) is not False:
            raise VpnError('not_running')
        if ('ExitNodeID' not in prefs or 'ExitNodeIP' not in prefs
                or type(prefs['ExitNodeID']) is not str):
            raise VpnError('invalid_state')
        # Tailscale retains InternalExitNodePrior even after an external resume.
        # Neither the suspended choice nor that resumed selection is ours to edit.
        conflict = bool(prefs['ExitNodeIP'] not in ('', None) or prefs.get('ExitNodePrior')
                        or prefs.get('InternalExitNodePrior')
                        or prefs.get('AutoExitNode') or prefs.get('ExitNodeAllowLANAccess') is not False)
        value = prefs['ExitNodeID']
        return (node_id(value) if value else ''), conflict

    def snapshot(self):
        before = self.selected()
        value = self._request('status')
        if value.get('BackendState') != 'Running':
            raise VpnError('not_running')
        snapshot = _snapshot(value, *before)
        if self.selected() != before:
            raise VpnError('state_changed')
        return snapshot

    def change(self, previous, target):
        if not self.instance or bool(previous) == bool(target):
            raise VpnError('invalid_state')
        node_id(previous or target)
        if self.selected() != (previous, False):
            raise VpnError('state_changed')
        # Never pass an IP, DNS name, automatic suggestion or unmasked Prefs.
        self._request('prefs', {'ExitNodeIDSet': True, 'ExitNodeID': target})


@dataclass(frozen=True, repr=False)
class Node:
    id: str
    label: str
    online: bool


@dataclass(frozen=True, repr=False)
class Snapshot:
    local: str
    user: int
    network: str
    nodes: dict[str, Node]
    selected: str
    active: bool
    local_online: bool
    conflict: bool


def _personal(peer, owner):
    return (type(peer) is dict and type(peer.get('UserID')) is int and peer['UserID'] == owner
            and peer.get('Tags') in (None, []) and peer.get('ShareeNode', False) is False
            and not peer.get('AltSharerUserID') and not peer.get('ShareeUserID'))


def _online(peer):
    if peer.get('Online') is not True or peer.get('Expired', False) is not False:
        return False
    expiry = peer.get('KeyExpiry')
    if expiry in (None, '', '0001-01-01T00:00:00Z'):
        return True
    if type(expiry) is not str:
        return False
    try:
        return datetime.fromisoformat(expiry.replace('Z', '+00:00')) > datetime.now(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return False


def _snapshot(value, selected, conflict):
    me = value.get('Self')
    network = value.get('CurrentTailnet')
    peers = value.get('Peer')
    if (type(me) is not dict or type(network) is not dict or type(network.get('Name')) is not str
            or not network['Name'] or type(peers) is not dict):
        raise VpnError('invalid_state')
    user = me.get('UserID')
    if type(user) is not int or user <= 0 or not _personal(me, user):
        raise VpnError('owner_required')
    local = node_id(me.get('ID'))
    conflict = conflict or me.get('ExitNodeOption') is True
    nodes, seen, chosen = {}, {local}, set()
    for peer in peers.values():
        if type(peer) is not dict:
            raise VpnError('invalid_state')
        key = node_id(peer.get('ID'))
        if key in seen:
            raise VpnError('invalid_state')
        seen.add(key)
        if peer.get('ExitNode') is True:
            chosen.add(key)
        if not _personal(peer, user) or peer.get('ExitNodeOption') is not True:
            continue
        label = peer.get('HostName')
        if type(label) is not str or not _LABEL.fullmatch(label):
            label = ''
        nodes[key] = Node(key, label, _online(peer))
    status = value.get('ExitNodeStatus')
    if status is not None:
        if type(status) is not dict or not selected or status.get('ID') != selected:
            raise VpnError('state_changed')
    if chosen and chosen != {selected}:
        raise VpnError('state_changed')
    local_online = _online(me)
    active = bool(selected in nodes and local_online and nodes[selected].online and selected in chosen
                  and status and status.get('Online') is True)
    return Snapshot(local, user, network['Name'], nodes, selected, active, local_online, conflict)
