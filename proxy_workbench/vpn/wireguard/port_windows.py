"""One private WireGuard CLI listener on Windows. No controller or system routes."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import ctypes as c
import hashlib
import os
from pathlib import Path
import re
import shutil
import socket
import sys
import tempfile
import time
from types import SimpleNamespace

from proxy_workbench.base.storage import db
from .. import core as vpn_core, distribution as vpn_distribution
from ..windows import port as proof
from . import nm as wireguard_nm
from . import port_job as job, profile as wg
from proxy_workbench.desktop.updates.desktop_install import _pin
from proxy_workbench.delivery.update_preflight import Refusal
from ..exits import VpnError


@contextmanager
def supported(args, *, node_services=False):
    if (sys.version_info < (3, 13) or c.sizeof(c.c_void_p) != 8
            or sys.getwindowsversion().major < 10):
        raise VpnError('unsupported_platform')
    # The node workflow separately checks every named service on one
    # authenticated loopback listener. WireGuard retains its single peer.
    maximum = 8 if node_services else 1
    if len(args.conf) != 1 or not 1 <= len(args.allow) <= maximum or args.group or args.at:
        raise VpnError('single_profile_and_service_required')
    try:
        _local_paths(args.data, args.conf[0])
        yield
    except Refusal:
        raise VpnError('unsafe_path') from None
    except (AttributeError, c.ArgumentError, TypeError, OverflowError):
        raise VpnError('windows_check_unavailable') from None


def _local_paths(data, profile):
    # Refuse mapped drives and UNC/device paths before any filesystem access.
    for value in (data, profile):
        path = Path(value)
        if (not path.is_absolute() or len(path.drive) != 2 or '..' in path.parts
                or any(os.path.isreserved(part) for part in path.parts[1:])
                or c.WinDLL('kernel32.dll', winmode=0x800).GetDriveTypeW(path.anchor) != 3):
            raise VpnError('unsafe_path')


def _identity():
    kernel = c.WinDLL('kernel32.dll', winmode=0x800)
    security = c.WinDLL('advapi32.dll', winmode=0x800)
    token, size = c.c_void_p(), c.c_uint32()
    if not security.OpenProcessToken(c.c_void_p(-1), 8, c.byref(token)):
        raise VpnError('ordinary_user_required')
    try:
        # TokenElevation and TokenSessionId. Reject services and elevated consoles.
        for kind in (20, 12):
            value = c.c_uint32()
            if (not security.GetTokenInformation(token, kind, c.byref(value), 4, c.byref(size))
                    or size.value != 4 or bool(value.value) != (kind == 12)):
                raise VpnError('ordinary_user_required')
        user, sid = c.create_string_buffer(1024), c.c_wchar_p()
        if (not security.GetTokenInformation(token, 1, user, len(user), c.byref(size))
                or not security.ConvertSidToStringSidW(c.c_void_p.from_buffer(user), c.byref(sid))):
            raise VpnError('ordinary_user_required')
        try:
            return sid.value
        finally:
            kernel.LocalFree(sid)
    finally:
        kernel.CloseHandle(token)


def _descriptor(path):
    security = c.WinDLL('advapi32.dll', winmode=0x800)
    data, size, text = c.create_string_buffer(65536), c.c_uint32(), c.c_wchar_p()
    # Read OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION while pinned.
    if (not security.GetFileSecurityW(str(path), 5, data, len(data), c.byref(size))
            or not security.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                data, 1, 5, c.byref(text), None)):
        raise VpnError('private_conf_required')
    try:
        return text.value
    finally:
        c.WinDLL('kernel32.dll', winmode=0x800).LocalFree(text)


def read(path):
    if path.suffix != '.conf':
        raise VpnError('conf_extension_required')
    sid = _identity()
    with _pin(path):
        # Only simple allow entries for the owner, SYSTEM and local Administrators.
        # Unknown, null or broad ACLs are refused, including inherited grants.
        acl = _descriptor(path)
        owner = re.escape(sid)
        ace = rf'\(A;[A-Z]*;[A-Za-z0-9]+;;;(?:{owner}|SY|BA)\)'
        if not re.fullmatch(rf'O:{owner}D:[PAIR]*(?:{ace})+', acl):
            raise VpnError('private_conf_required')
        before = wireguard_nm._stamp(path.lstat())
        raw, _ = wg.read_local_conf(path)
        if wireguard_nm._stamp(path.lstat()) != before or acl != _descriptor(path):
            raise VpnError('conf_changed')
    # Windows timestamps alone cannot detect restored mtimes or ACL changes.
    return raw, (*before, hashlib.sha256(raw).hexdigest(), acl)


def sweep(folder):
    """Remove the copies of the core that a power cut, a crash or a shutdown while connected has left.

    Windows does not clean its temporary folder, and each copy has about 30 MB. A core in use cannot be
    deleted, and then its folder stays whole.
    """
    for old in Path(folder).glob('pwb-wg-????????'):
        with suppress(OSError):
            if not old.is_symlink() and time.time() - old.stat().st_mtime > 3600:
                (old / 'core.exe').unlink()
                shutil.rmtree(old, ignore_errors=True)


@contextmanager
def verified_core(binary, digest, version):
    sweep(tempfile.gettempdir())
    # resolve_pinned binds the release tag to this exact executable digest.
    with tempfile.TemporaryDirectory(prefix='pwb-wg-') as name:
        core = Path(name) / 'core.exe'
        with vpn_distribution._read(binary) as (source, info), core.open('xb') as copy:
            if not 0 < info.st_size <= vpn_core._MAX_BINARY:
                raise VpnError('binary_mismatch')
            vpn_distribution._verify(source, info.st_size, digest, 'binary_mismatch', copy)
        with _pin(core):
            if db.sha256_file(core) != digest:
                raise VpnError('binary_mismatch')
            yield core


def _authenticate(owner, ports, password):
    deadline = time.monotonic() + 8
    while not owner.check():
        if time.monotonic() >= deadline:
            raise VpnError('listener_unverified')
        time.sleep(.05)
    endpoint = (proof._LOCAL, ports.mixed_port)
    # End at RFC 1929, before sending a CONNECT request. Recheck both TCP
    # endpoints before sending a password, even after the method negotiation.
    for valid in (False, True):
        with socket.create_connection(endpoint, timeout=3) as sock:
            local, remote = sock.getsockname(), sock.getpeername()
            peer = proof.Peer(local[1], remote[1])
            if local[0] != proof._LOCAL or remote != endpoint or not owner.owns(peer, ports.mixed_port):
                raise VpnError('not_owned')
            sock.sendall(b'\x05\x02\x00\x02')
            if proof._read_pair(sock) != b'\x05\x02':
                raise VpnError('auth_not_enforced')
            if not owner.owns(peer, ports.mixed_port):
                raise VpnError('not_owned')
            sock.sendall(proof.socks5_username_password('workbench', password if valid else 'invalid'))
            protocol, status = proof._read_pair(sock)
            if protocol != 1 or (status == 0) != valid:
                raise VpnError('auth_unconfirmed')


class _Listener:
    def __init__(self, child, owner):
        self.child, self.owner = child, owner

    def poll(self):
        if not self.owner.check():
            raise VpnError('listener_unverified')
        return self.child.poll()


@contextmanager
def start(core, port, config, reservation=None, *, password):
    payload = config.to_bytes()
    with job.run(core, payload, check=True) as test:
        if test.poll(5000) != 0:
            raise VpnError('invalid_core_config')
    # Pin the same single listener from handshake through the last poll.
    ports = SimpleNamespace(control_port=port, mixed_port=port)
    if reservation is not None:
        reservation.close()
    with job.run(core, payload) as child:
        owner = proof._Owner(child, ports)
        _authenticate(owner, ports, password)
        yield _Listener(child, owner)
