"""Opt-in local authentication check of the installed Windows core. No exits."""
from __future__ import annotations

import argparse
import ctypes as c
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time

from . import db, vpn_core, vpn_distribution, vpn_local_routes
from .secrets import socks5_username_password
from .vpn_controller import Peer, _ControllerTransport
from .vpn_exits import VpnError


_LOCAL = '127.0.0.1'
_LOOPBACK = socket.inet_aton(_LOCAL)
_DWORD = c.c_uint32
_SYSTEM32 = 0x800
_LISTEN, _ESTABLISHED = 2, 5
# MIB_TCPROW_OWNER_PID. Port numbers occupy the first two bytes of a DWORD.
_TCP4 = struct.Struct('<I4s2s2x4s2s2xI')
_TCP6 = struct.Struct('<20x2s34x')  # MIB_TCP6ROW_OWNER_PID, local port only


def _rows(query, family, table_class, row):
    # A single bounded snapshot. An overflowing or truncated table proves nothing.
    buf = c.create_string_buffer(4 + 65536 * row.size)
    size = _DWORD(len(buf))
    if query(buf, c.byref(size), 0, family, table_class, 0) or not 4 <= size.value <= len(buf):
        raise VpnError('not_owned')
    count, = struct.unpack_from('<I', buf)
    if 4 + count * row.size > size.value:
        raise VpnError('not_owned')
    for offset in range(4, 4 + count * row.size, row.size):
        yield row.unpack_from(buf, offset)


def _check(child, bindings, peer=None):
    """False only while waiting for listeners. Never accept ambiguous evidence."""
    pid = child.pid
    if type(pid) is not int or not 0 < pid <= 0xffffffff or pid == os.getpid():
        raise VpnError('not_owned')
    process_id = c.WinDLL('kernel32.dll', winmode=_SYSTEM32).GetProcessId
    process_id.argtypes = [c.c_void_p]
    process_id.restype = _DWORD

    def live():
        # Use the handle retained by Popen. Never reopen an arbitrary PID.
        if process_id(int(child._handle)) != pid or child.poll() is not None:
            raise VpnError('not_owned')

    live()
    query = c.WinDLL('iphlpapi.dll', winmode=_SYSTEM32).GetExtendedTcpTable
    query.argtypes = [c.c_void_p, c.POINTER(_DWORD), c.c_int, _DWORD, c.c_int, _DWORD]
    query.restype = _DWORD
    ports = {bindings.control_port, bindings.mixed_port}
    if peer is not None and (type(peer) is not Peer or type(peer.remote_port) is not int
                             or peer.remote_port not in ports or type(peer.local_port) is not int
                             or not 0 < peer.local_port <= 65535 or peer.local_port in ports):
        raise VpnError('not_owned')
    # No IPv6 listener on either port, including dual-stack wildcard binds.
    for (port,) in _rows(query, 23, 3, _TCP6):  # AF_INET6, TCP_TABLE_OWNER_PID_LISTENER
        if int.from_bytes(port, 'big') in ports:
            raise VpnError('not_owned')
    listeners = set()
    accepted = client = False
    for state, addr, raw_port, remote, raw_other, owner in _rows(query, 2, 5, _TCP4):
        port = int.from_bytes(raw_port, 'big')
        if state == _LISTEN:
            if port in ports:
                if port in listeners or addr != _LOOPBACK or owner != pid:
                    raise VpnError('not_owned')
                listeners.add(port)
            continue
        if peer is None or addr != _LOOPBACK or remote != _LOOPBACK:
            continue
        other = int.from_bytes(raw_other, 'big')
        if (port, other) == (peer.remote_port, peer.local_port):
            if accepted or state != _ESTABLISHED or owner != pid:
                raise VpnError('not_owned')
            accepted = True
        elif (port, other) == (peer.local_port, peer.remote_port):
            if client or state != _ESTABLISHED or owner != os.getpid():
                raise VpnError('not_owned')
            client = True
    live()
    if peer is not None and (listeners != ports or not accepted or not client):
        raise VpnError('not_owned')
    return listeners == ports


def _owned(child, bindings, peer):
    try:
        return peer is not None and _check(child, bindings, peer)
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, c.ArgumentError):
        return False


def _read_pair(sock):
    data = sock.recv(2)
    if len(data) == 1:
        data += sock.recv(1)
    if len(data) != 2:
        raise VpnError('auth_unconfirmed')
    return data


def _authenticate(child, bindings, version):
    deadline = time.monotonic() + 8
    while not _check(child, bindings):
        if time.monotonic() >= deadline:
            raise VpnError('not_owned')
        time.sleep(.05)

    def owned(peer):
        return _owned(child, bindings, peer)

    _ControllerTransport(bindings, owned, version, 3).verify()
    endpoint = (_LOCAL, bindings.mixed_port)
    # Offer anonymous and password methods. Stop after RFC 1929, before CONNECT.
    for valid in (False, True):
        with socket.create_connection(endpoint, timeout=3) as sock:
            local, remote = sock.getsockname(), sock.getpeername()
            peer = Peer(local[1], remote[1])
            if local[0] != _LOCAL or remote != endpoint or not owned(peer):
                raise VpnError('not_owned')
            sock.sendall(b'\x05\x02\x00\x02')
            if _read_pair(sock) != b'\x05\x02':
                raise VpnError('auth_not_enforced')
            if not owned(peer):
                raise VpnError('not_owned')
            sock.sendall(socks5_username_password('workbench', bindings.password if valid else 'invalid'))
            protocol, status = _read_pair(sock)
            if protocol != 1 or (status == 0) != valid:
                raise VpnError('auth_unconfirmed')
    if not _check(child, bindings):
        raise VpnError('not_owned')


def _probe(directory, executable, version):
    system = vpn_local_routes._windows_directory()
    env = dict(SystemRoot=str(system.parent), HOME=str(directory), TEMP=str(directory), TMP=str(directory))
    with vpn_core.reserve_ports() as bindings:
        payload = vpn_core._encode({
            'allow-lan': False, 'bind-address': _LOCAL, 'mixed-port': bindings.mixed_port,
            'authentication': ['workbench:' + bindings.password],
            'external-controller': f'{_LOCAL}:{bindings.control_port}', 'secret': bindings.secret,
            'mode': 'rule', 'rules': ['MATCH,REJECT'], 'find-process-mode': 'off',
            'ipv6': False, 'log-level': 'silent', 'profile': {'store-selected': False},
            'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
        }).to_bytes()
    with subprocess.Popen([str(executable), '-d', str(directory), '-f', '-'], cwd=directory, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          close_fds=True) as child:
        try:
            with child.stdin:
                child.stdin.write(payload)
            _authenticate(child, bindings, version)
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)


def check(data):
    if sys.platform != 'win32' or sys.version_info < (3, 13):
        raise VpnError('check_unavailable')
    from .desktop_updates_install import _pin
    from .update_preflight import Refusal

    binary, digest, version = vpn_distribution.resolve_pinned(data)
    with tempfile.TemporaryDirectory(prefix='pwb-port-') as name:
        directory = Path(name)
        executable = directory / 'core.exe'
        with vpn_distribution._read(binary) as (source, info), executable.open('xb') as copy:
            if not 0 < info.st_size <= vpn_core._MAX_BINARY:
                raise VpnError('binary_mismatch')
            vpn_distribution._verify(source, info.st_size, digest, 'binary_mismatch', copy)
        try:
            with _pin(executable):
                if db.sha256_file(executable) != digest:
                    raise VpnError('binary_mismatch')
                _probe(directory, executable, version)
        except Refusal:
            raise VpnError('check_unavailable') from None
    return dict(ok=True, version=version, controller=True, socks5=True, child_stopped=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = check(args.data)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, c.ArgumentError, subprocess.SubprocessError):
        result = dict(ok=False, code='check_unavailable')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
