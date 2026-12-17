"""Private Linux namespace for one device-bundle probe. Never unshare the caller."""
from __future__ import annotations

import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time


def _user():
    uid, gid = os.geteuid(), os.getegid()
    if (not uid or not gid or uid != os.getuid() or gid != os.getgid()
            or getattr(sys, 'frozen', False)):
        raise OSError
    return uid, gid


def _no_new_privileges():
    import ctypes

    # PR_SET_NO_NEW_PRIVS, inherited across exec.
    if ctypes.CDLL(None).prctl(38, 1, 0, 0, 0):
        raise OSError


def _isolate(*, loopback):
    # Same mapping as allowlist_from_usage_linux, without a new PID namespace:
    # the supervisor must be able to inspect both child PIDs in its own /proc.
    import ctypes
    import fcntl
    import struct

    uid, gid = _user()
    libc = ctypes.CDLL(None)
    old = os.stat('/proc/self/ns/net')
    # CLONE_NEWUSER | CLONE_NEWNET, including on Python 3.11.
    if libc.unshare(0x10000000 | 0x40000000) or os.path.samestat(old, os.stat('/proc/self/ns/net')):
        raise OSError
    Path('/proc/self/setgroups').write_text('deny')
    Path('/proc/self/uid_map').write_text(f'{uid} {uid} 1\n')
    Path('/proc/self/gid_map').write_text(f'{gid} {gid} 1\n')
    if _user() != (uid, gid) or socket.if_nameindex() != [(1, 'lo')]:
        raise OSError
    _no_new_privileges()
    if loopback:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            fcntl.ioctl(sock, 0x8914, struct.pack('16sH22x', b'lo', 1))


def _sockets():
    with open('/proc/self/net/tcp', encoding='ascii') as table:
        for row in table:
            parts = row.split()
            if len(parts) >= 10 and parts[7] == str(os.geteuid()):
                yield parts[1], parts[2], parts[3], parts[9]


def _owns(pid, port, peer=None):
    """Match the exact IPv4 tuple and UID, then require its inode in this PID."""
    local = f'0100007F:{port:04X}'
    remote = '00000000:0000' if peer is None else f'0100007F:{peer:04X}'
    state = '0A' if peer is None else '01'
    matches = [inode for src, dst, status, inode in _sockets()
               if (src, dst, status) == (local, remote, state)]
    if len(matches) != 1 or not matches[0].isdecimal() or matches[0] == '0':
        return False
    for fd in Path(f'/proc/{pid}/fd').iterdir():
        try:
            if os.readlink(fd) == f'socket:[{matches[0]}]':
                return True
        except FileNotFoundError:
            continue  # Go and Python can both close transient descriptors.
    return False


def linked(client, server, port):
    # Prove both ends of the middle hop while the CONNECT tunnel is live.
    peers = [int(src[9:], 16) for src, dst, state, _ in _sockets()
             if src.startswith('0100007F:') and dst == f'0100007F:{port:04X}' and state == '01']
    return len(peers) == 1 and _owns(client, peers[0], port) and _owns(server, port, peers[0])


def verify(child, executable):
    proc = Path(f'/proc/{child.pid}')
    if (child.poll() is not None or socket.if_nameindex() != [(1, 'lo')]
            or not (proc / 'exe').samefile(executable)
            or not (proc / 'ns/net').samefile('/proc/self/ns/net')):
        raise OSError
    fields = dict(line.split(':', 1) for line in (proc / 'status').read_text().splitlines() if ':' in line)
    if (fields.get('Uid', '').split() != [str(os.geteuid())] * 4
            or fields.get('Gid', '').split() != [str(os.getegid())] * 4
            or fields.get('NoNewPrivs', '').strip() != '1'
            or any(int(fields.get(key, '1'), 16) for key in ('CapEff', 'CapPrm', 'CapAmb'))):
        raise OSError


def connect(child, sock, port):
    from .vpn_exits import VpnError

    source = sock.getsockname()[1]
    sock.connect(('127.0.0.1', port))
    # connect() can return before the other end has called accept().
    deadline = time.monotonic() + 2
    while not _owns(child.pid, port, source):
        if child.poll() is not None or time.monotonic() >= deadline:
            raise VpnError('loopback_unverified_peer')
        time.sleep(.02)
    if not _owns(os.getpid(), source, port):
        raise VpnError('loopback_unverified_peer')


def probe(kind, protocol, server, client):
    from .vpn_exits import VpnError

    _user()
    command = [sys.executable, '-I', '-B', os.path.abspath(__file__), '--loopback',
               kind, protocol, str(server), str(client)]
    with subprocess.Popen(command, cwd=client, env={}, start_new_session=True, umask=0o077,
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as child:
        try:
            status = child.wait(timeout=45)
        finally:
            # The worker and both executables share a private process group.
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        if status:
            raise VpnError(_ERRORS.get(status, 'loopback_unavailable'))


_ERRORS = {10: 'loopback_timeout', 11: 'loopback_mismatch', 12: 'loopback_unverified_peer',
           13: 'loopback_failed', 14: 'loopback_unavailable'}


def _main():
    if sys.argv[1] == '--running-client':
        # The existing server and caller are already in the same isolated
        # network. Never change it or bring up any interface here.
        _user()
        if socket.if_nameindex() != [(1, 'lo')]:
            raise OSError
        _no_new_privileges()
        os.execv(sys.argv[2], sys.argv[2:])
    if sys.argv[1] == '--net':
        _isolate(loopback=False)
        os.execv(sys.argv[2], sys.argv[2:])
    if sys.argv[1] != '--loopback':
        raise OSError
    _isolate(loopback=True)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from proxy_workbench.device_bundle_loopback import _pair
    from proxy_workbench.vpn_exits import VpnError

    kind, protocol, server, client = sys.argv[2:]
    try:
        _pair(kind, protocol, Path(server), Path(client))
    except VpnError as exc:
        return next((key for key, code in _ERRORS.items() if exc.code == code), 13)
    except TimeoutError:
        return 10
    return 0


if __name__ == '__main__':
    try:
        result = _main()
    except Exception:
        result = 14
    raise SystemExit(result)
