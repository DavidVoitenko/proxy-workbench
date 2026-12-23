"""Read-only, authenticated Mihomo version check for a local Linux installation."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

from proxy_workbench.base import local_files as corporate_bundle, route_policy
from . import bundle_linux as device_bundle_linux
from .. import controller as vpn_controller, core as vpn_core, distribution as vpn_distribution
from ..exits import VpnError


@dataclass(frozen=True, repr=False)
class Running:
    pid: int
    config: Path
    fingerprint: bytes
    exchange_port: int | None = None


def _bindings(path):
    try:
        with vpn_distribution._read(path) as (stream, info):
            if not 0 < info.st_size <= 8 * 1024 * 1024:
                raise ValueError
            raw = stream.read(info.st_size + 1)
            if len(raw) != info.st_size:
                raise ValueError
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        control = re.fullmatch(r'127\.0\.0\.1:([1-9][0-9]{3,4})', doc['external-controller'])
        secret = doc['secret']
        if not control or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', secret):
            raise ValueError
        bindings = vpn_core.Bindings(doc['mixed-port'], int(control[1]))
        # Bindings normally generates a new token. This private instance must
        # authenticate an existing session, using only the owner's local file.
        object.__setattr__(bindings, 'secret', secret)
        return bindings, hashlib.sha256(raw).digest(), vpn_controller._revision(info)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, VpnError):
        raise VpnError('invalid_running_config') from None


def _identity(pid, pin):
    proc = Path('/proc') / str(pid)
    uid = os.geteuid()
    info = proc.stat()
    if not uid or uid != os.getuid() or info.st_uid != uid:
        raise VpnError('running_server_unverified')
    fields = (proc / 'status').read_bytes().splitlines()
    users = [row.split()[1:] for row in fields if row.startswith(b'Uid:')]
    executable = (proc / 'exe').stat()
    if (users != [[str(uid).encode()] * 4]
            or not (proc / 'ns/net').samefile('/proc/self/ns/net')
            or not os.path.samestat(executable, os.lstat(pin.path))):
        raise VpnError('running_server_unverified')
    # Field 22 follows the parenthesized comm (which can itself contain ')').
    start = int((proc / 'stat').read_bytes().rsplit(b')', 1)[1].split()[19])
    return pid, start, info.st_ino, vpn_controller._revision(executable)


def _require_direct(transport, port):
    # The running mode can differ from the private file after a reload.
    # Never submit a destination to a rule, selector or global proxy.
    doc = vpn_controller._json(transport._call('GET', '/configs', expect=200))
    if (type(doc) is not dict or doc.get('mode') != 'direct'
            or doc.get('mixed-port') != port or doc.get('allow-lan') is not False):
        raise VpnError('running_exchange_unsafe')


def probe(pid, config, pin, version, *, exchange=False):
    """Only send credentials after proving socket ownership on each connection."""
    if sys.platform != 'linux':
        raise VpnError('running_server_unavailable')
    try:
        if exchange and socket.if_nameindex() != [(1, 'lo')]:
            raise VpnError('running_exchange_unsafe')
        path = corporate_bundle.local_path(config)
        bindings, digest, stamp = _bindings(path)
        identity = _identity(pid, pin)
        # Re-hash the executable of this process through procfs. The install
        # path could have been replaced since the offline version probe.
        with (Path('/proc') / str(pid) / 'exe').open('rb') as binary:
            info = os.fstat(binary.fileno())
            if vpn_controller._revision(info) != identity[-1] or not 0 < info.st_size <= vpn_core._MAX_BINARY:
                raise VpnError('running_server_unverified')
            vpn_distribution._verify(binary, info.st_size, pin.sha256, 'running_server_unverified')

        def listening():
            if (not device_bundle_linux._owns(pid, bindings.control_port)
                    or not device_bundle_linux._owns(pid, bindings.mixed_port)
                    or _identity(pid, pin) != identity):
                raise VpnError('running_server_unverified')

        def owned(peer):
            deadline = time.monotonic() + 1
            # The server may not yet have accepted this connected socket.
            while not device_bundle_linux._owns(pid, peer.remote_port, peer.local_port):
                if time.monotonic() >= deadline or _identity(pid, pin) != identity:
                    return False
                time.sleep(.02)
            return _identity(pid, pin) == identity

        listening()
        transport = vpn_controller._ControllerTransport(bindings, owned, version, 3)
        transport.verify()
        if exchange:
            _require_direct(transport, bindings.mixed_port)
        listening()
        if vpn_controller._revision(path.lstat()) != stamp:
            raise VpnError('plan_changed')
        boot = Path('/proc/sys/kernel/random/boot_id').read_bytes()
        fingerprint = hashlib.sha256(boot + repr((identity, str(path), stamp)).encode() + digest).digest()
        return Running(pid, path, fingerprint, bindings.mixed_port if exchange else None)
    except vpn_controller.ControllerError as exc:
        if exc.code == 'wrong_version':
            raise VpnError('server_version_mismatch') from None
        if exc.code in ('auth_not_enforced', 'auth_rejected'):
            raise VpnError('running_server_auth_failed') from None
        raise VpnError('running_server_unverified') from None
    except VpnError:
        raise
    except (OSError, ValueError, IndexError):
        raise VpnError('running_server_unverified') from None
