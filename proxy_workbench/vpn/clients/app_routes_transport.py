"""Shared profile checks and one-shot TCP transport for verified application launches."""
from __future__ import annotations

import base64
from contextlib import closing, contextmanager
import hashlib
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address
import json
import re
import select

from proxy_workbench.base import route_policy
from . import app_routes as vpn_app_routes
from .. import distribution as vpn_distribution
from ..exits import VpnError


_HOST = '127.0.0.1'


def _check_target(host, port):
    if type(host) is not str or type(port) is not int or not 1 <= port <= 65535:
        raise VpnError('invalid_target')
    try:
        IPv4Address(host)
    except ValueError:
        raise VpnError('invalid_target') from None


@contextmanager
def _tunnel(sock, ports, host, port, *, user='workbench'):
    # HTTPConnection's standard CONNECT exchange must use the exact socket
    # we just proved. No automatic reconnect on a new local port.
    with closing(HTTPConnection(_HOST, ports.mixed_port, timeout=8)) as client:
        client.auto_open = False
        token = base64.b64encode((user + ':' + ports.password).encode()).decode('ascii')
        client.set_tunnel(host, port, headers={'Proxy-Authorization': 'Basic ' + token})
        client.sock = sock.dup()
        try:
            client._tunnel()
        except (OSError, HTTPException):
            raise VpnError('tunnel_failed') from None
        yield client.sock


def _exchange(client, tunnel, verify):
    client.settimeout(8)
    while True:
        ready, _, _ = select.select([client, tunnel], [], [], 8)
        if not ready:
            raise VpnError('client_timeout')
        for stream in ready:
            block = stream.recv(65536)
            if not block:
                return
            # The client may have exited or exec'd while the other endpoint
            # was idle. Recheck before releasing bytes in either direction.
            verify()
            (tunnel if stream is client else client).sendall(block)


def _export_rules(profile, sha256, exit_, *, approved_direct=None):
    """Read one pinned, password-free Desktop export. Never run imported config."""
    try:
        with vpn_distribution._read(vpn_distribution._local(profile)) as (stream, info):
            if not 0 < info.st_size <= vpn_app_routes._MAX_BYTES:
                raise VpnError('invalid_profile')
            raw = stream.read(info.st_size + 1)
    except VpnError:
        raise
    except (OSError, TypeError, ValueError):
        raise VpnError('invalid_profile') from None
    if (len(raw) != info.st_size or type(sha256) is not str or not re.fullmatch('[a-fA-F0-9]{64}', sha256)
            or hashlib.sha256(raw).hexdigest() != sha256.lower()):
        raise VpnError('profile_mismatch')
    try:
        rules = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)['rules']
        if type(rules) is not list or not 3 <= len(rules) <= vpn_app_routes.MAX_APPS + 2:
            raise ValueError
        allowed, blocked, direct = [], [], []
        for rule in rules[1:-1]:
            _, name, target = rule.split(',')
            if target == 'DIRECT':
                direct.append(name)
            else:
                (blocked if target == 'REJECT' else allowed).append(name)
    except VpnError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise VpnError('invalid_profile') from None
    # The independent verifier checks every selector, action, fallback, exit
    # field and ordering, including when a new digest accompanies a bad file.
    if direct and approved_direct is None:
        raise VpnError('direct_unsupported')
    if approved_direct is not None and (type(approved_direct) is not list or direct != approved_direct):
        raise VpnError('confirmation_required')
    if not vpn_app_routes.verify(raw, [exit_], allowed, blocked_apps=blocked,
                                 direct_apps=direct, confirm_direct=bool(direct)):
        raise VpnError('invalid_profile')
    endpoint = exit_.entry.endpoint
    if endpoint.host != _HOST or endpoint.port < 1024:
        raise VpnError('local_exit_required')
    return allowed, blocked


def _check_path(path):
    if (type(path) is not str or len(path) > 2048
            or not re.fullmatch(r'/[A-Za-z0-9._~/-]*', path)):
        raise VpnError('invalid_target')
