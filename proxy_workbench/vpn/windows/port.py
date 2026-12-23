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

from proxy_workbench.base.storage import db
from .. import core as vpn_core, distribution as vpn_distribution, local_routes as vpn_local_routes
from proxy_workbench.base.secrets import socks5_username_password
from ..controller import Peer, _ControllerTransport
from ..exits import VpnError


_LOCAL = '127.0.0.1'
_LOOPBACK = socket.inet_aton(_LOCAL)
_DWORD = c.c_uint32
_SYSTEM32 = 0x800
_LISTEN, _ESTABLISHED = 2, 5
# MIB_TCPROW_OWNER_MODULE has an aligned LARGE_INTEGER creation timestamp
# and 16 opaque ULONGLONGs. Ports occupy the first two bytes of a DWORD.
_TCP4 = struct.Struct('<I4s2s2x4s2s2xIq128x')
_TCP6 = struct.Struct('<20x2s30xI')  # MIB_TCP6ROW_OWNER_PID, local port and PID


def _rows(query, family, table_class, row, offset):
    # A single bounded snapshot. An overflowing or truncated table proves nothing.
    buf = c.create_string_buffer(offset + 65536 * row.size)
    size = _DWORD(len(buf))
    if query(buf, c.byref(size), 0, family, table_class, 0) or not 4 <= size.value <= len(buf):
        raise VpnError('not_owned')
    count, = struct.unpack_from('<I', buf)
    end = offset + count * row.size
    if count and end > size.value:
        raise VpnError('not_owned')
    for pos in range(offset, end, row.size):
        yield row.unpack_from(buf, pos)


class _Owner:
    """Evidence lives only for one child and one authentication attempt."""

    def __init__(self, child, bindings):
        self.child = child
        self.pid = child.pid
        self.handle = int(child._handle)
        if (type(self.pid) is not int or not 0 < self.pid <= 0xffffffff
                or self.pid == os.getpid() or not self.handle):
            raise VpnError('not_owned')
        self.ports = {bindings.control_port, bindings.mixed_port}
        self.listeners = {}
        self.pairs = {}
        self.process_id = c.WinDLL('kernel32.dll', winmode=_SYSTEM32).GetProcessId
        self.process_id.argtypes = [c.c_void_p]
        self.process_id.restype = _DWORD
        self.query = c.WinDLL('iphlpapi.dll', winmode=_SYSTEM32).GetExtendedTcpTable
        self.query.argtypes = [c.c_void_p, c.POINTER(_DWORD), c.c_int, _DWORD, c.c_int, _DWORD]
        self.query.restype = _DWORD

    def _live(self):
        # Never reopen an arbitrary PID. Require the original retained handle.
        if (self.child.pid != self.pid or int(self.child._handle) != self.handle
                or self.process_id(self.handle) != self.pid or self.child.poll() is not None):
            raise VpnError('not_owned')

    def check(self, peer=None):
        """False only while waiting for listeners. Never accept ambiguous evidence."""
        self._live()
        # AF_INET6, TCP_TABLE_OWNER_PID_LISTENER, including dual-stack wildcard binds.
        for raw_port, owner in _rows(self.query, 23, 3, _TCP6, 4):
            if owner == self.pid or int.from_bytes(raw_port, 'big') in self.ports:
                raise VpnError('not_owned')
        listeners = {}
        accepted = client = None
        # AF_INET, TCP_TABLE_OWNER_MODULE_ALL. Padding after the DWORD count.
        for state, addr, raw_port, remote, raw_other, owner, created in _rows(self.query, 2, 8, _TCP4, 8):
            port = int.from_bytes(raw_port, 'big')
            if state == _LISTEN:
                if owner == self.pid or port in self.ports:
                    if (port not in self.ports or port in listeners or addr != _LOOPBACK
                            or owner != self.pid or created <= 0):
                        raise VpnError('not_owned')
                    listeners[port] = created
                continue
            if peer is None or addr != _LOOPBACK or remote != _LOOPBACK:
                continue
            other = int.from_bytes(raw_other, 'big')
            if (port, other) == (peer.remote_port, peer.local_port):
                if accepted or state != _ESTABLISHED or owner != self.pid or created <= 0:
                    raise VpnError('not_owned')
                accepted = created
            elif (port, other) == (peer.local_port, peer.remote_port):
                if client or state != _ESTABLISHED or owner != os.getpid() or created <= 0:
                    raise VpnError('not_owned')
                client = created
        self._live()
        # Pin even the first listener seen during startup. A missing or
        # recreated socket invalidates the run, including a rebind by this PID.
        if not self.listeners.items() <= listeners.items():
            raise VpnError('not_owned')
        self.listeners = listeners
        ready = listeners.keys() == self.ports
        if peer is not None:
            pair = (accepted, client)
            if not ready or not accepted or not client or self.pairs.setdefault(peer, pair) != pair:
                raise VpnError('not_owned')
        return ready

    def owns(self, peer, expected_port):
        if (type(peer) is not Peer or type(peer.remote_port) is not int
                or peer.remote_port != expected_port or expected_port not in self.ports
                or type(peer.local_port) is not int or not 0 < peer.local_port <= 65535
                or peer.local_port in self.ports):
            return False
        try:
            return self.check(peer)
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
    owner = _Owner(child, bindings)
    while not owner.check():
        if time.monotonic() >= deadline:
            raise VpnError('not_owned')
        time.sleep(.05)

    def controller_owned(peer):
        return owner.owns(peer, bindings.control_port)

    _ControllerTransport(bindings, controller_owned, version, 3).verify()
    endpoint = (_LOCAL, bindings.mixed_port)
    # Offer anonymous and password methods. Stop after RFC 1929, before CONNECT.
    for valid in (False, True):
        with socket.create_connection(endpoint, timeout=3) as sock:
            local, remote = sock.getsockname(), sock.getpeername()
            peer = Peer(local[1], remote[1])
            if local[0] != _LOCAL or remote != endpoint or not owner.owns(peer, bindings.mixed_port):
                raise VpnError('not_owned')
            sock.sendall(b'\x05\x02\x00\x02')
            if _read_pair(sock) != b'\x05\x02':
                raise VpnError('auth_not_enforced')
            payload = socks5_username_password('workbench', bindings.password if valid else 'invalid')
            if (sock.getsockname() != local or sock.getpeername() != endpoint
                    or not owner.owns(peer, bindings.mixed_port)):
                raise VpnError('not_owned')
            sock.sendall(payload)
            protocol, status = _read_pair(sock)
            if protocol != 1 or (status == 0) != valid:
                raise VpnError('auth_unconfirmed')
    owner.check()  # Both listeners are pinned by now.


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
    child = subprocess.Popen([str(executable), '-d', str(directory), '-f', '-'], cwd=directory, env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             close_fds=True)
    try:
        with child.stdin:
            child.stdin.write(payload)
        _authenticate(child, bindings, version)
        if child.poll() is not None:
            raise VpnError('not_owned')
    finally:
        # Popen.__exit__ would wait without a deadline after a cleanup failure.
        try:
            if child.returncode is None:
                child.kill()
                # On Windows kill() sets returncode itself if the process
                # already exited between the last poll and TerminateProcess.
                if child.returncode is not None:
                    raise VpnError('not_owned')
        finally:
            child.wait(timeout=5)


def check(data):
    if sys.platform != 'win32' or sys.version_info < (3, 13):
        raise VpnError('check_unavailable')
    from proxy_workbench.desktop.updates.desktop_install import _pin
    from proxy_workbench.delivery.update_preflight import Refusal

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
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, c.ArgumentError, RuntimeError,
            subprocess.SubprocessError):
        result = dict(ok=False, code='check_unavailable')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
