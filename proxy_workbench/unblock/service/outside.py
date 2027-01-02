"""Read-once, non-privileged check of which programs of this account go past the VPN.

Privacy & safety rules:
* Runs only on explicit user request (``outside.check``).
* Reads only processes owned by the current account; never needs administrator rights.
* Stores nothing on disk.
* Never returns remote site addresses, remote IPs, remote ports or domains: only program names.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
import ipaddress
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys

from .jobs import blocking, job


_FAKE_NETS = (
    ipaddress.ip_network('198.18.0.0/15'),
    ipaddress.ip_network('fc00::/18'),
    ipaddress.ip_network('fdfe:dcba::/32'),
)
_TUN_HINT_NETS = (
    ipaddress.ip_network('198.18.0.0/15'),
    ipaddress.ip_network('fdfe:dcba:9876::/126'),
)
_LSOF_ADDR = re.compile(r'^(?:\[([0-9a-fA-F:]+)\]|([0-9.]+)):(\d+)->(?:\[([0-9a-fA-F:]+)\]|([0-9.]+)):(\d+)$')
_LSOF_HEX_ESC = re.compile(r'\\x([0-9a-fA-F]{2})')
_APP_BUNDLE = re.compile(r'^(.*?\.app)/Contents/')


@dataclass(frozen=True)
class ConnectionSample:
    """Transient in-memory sample of one socket. Remote fields never leave this module."""

    pid: int
    name: str
    path: str
    local_ip: str
    local_port: int
    remote_ip: str
    remote_port: int
    proto: str = 'tcp'


def _clean_ip(raw: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    if not raw:
        return None
    text = raw.strip().strip('[]').partition('%')[0]
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped
    return addr


def _is_public_remote(raw: str) -> bool:
    addr = _clean_ip(raw)
    if addr is None:
        return False
    if addr.is_loopback or addr.is_unspecified or addr.is_multicast or addr.is_link_local or addr.is_private:
        return False
    if any(addr.version == net.version and addr in net for net in _FAKE_NETS):
        return False
    return bool(addr.is_global)


def _is_tun_local(raw: str, tun_ips: frozenset[str]) -> bool:
    if raw in tun_ips:
        return True
    addr = _clean_ip(raw)
    if addr is None:
        return False
    if str(addr) in tun_ips:
        return True
    return any(addr.version == net.version and addr in net for net in _TUN_HINT_NETS)


def _normalize_app_path(path: str) -> str:
    """Normalize macOS ``.../Foo.app/Contents/...`` executable paths to ``.../Foo.app``."""
    if not path:
        return ''
    match = _APP_BUNDLE.match(path)
    if match:
        return match[1]
    return path.rstrip('/') if path.endswith('.app/') else path


def _unescape_lsof(text: str) -> str:
    if '\\x' not in text:
        return text
    raw = _LSOF_HEX_ESC.sub(lambda m: chr(int(m[1], 16)), text)
    return raw


def _short_name(name: str, path: str) -> str:
    norm_path = _normalize_app_path(path)
    base = os.path.basename(norm_path.rstrip('/\\')) if norm_path else ''
    if base.endswith('.app'):
        return ''.join(ch for ch in base.removesuffix('.app') if ch.isprintable()).strip()[:80] or 'unknown'
    candidate = (name or '').strip()
    if '\\x' in candidate:
        candidate = _unescape_lsof(candidate)
    # lsof truncates command names (often 9-15 chars); prefer clean executable basename when it extends candidate.
    if base and (not candidate or (len(candidate) < len(base) and base.lower().startswith(candidate.lower()))):
        candidate = base
    candidate = ''.join(ch for ch in candidate if ch.isprintable()).strip()
    return candidate[:80] or 'unknown'


def _matches_rule(name: str, path: str, direct_apps: tuple[str, ...]) -> bool:
    if not direct_apps:
        return False
    norm_path = os.path.normcase(path) if path else ''
    norm_base = os.path.normcase(os.path.basename(path)) if path else ''
    norm_name = os.path.normcase(name)
    for item in direct_apps:
        item_norm = os.path.normcase(item)
        item_base = os.path.normcase(os.path.basename(item.rstrip('/\\')))
        if (norm_path and norm_path == item_norm) or (norm_base and norm_base == item_base) or (
                norm_name and norm_name == item_base):
            return True
    return False


def classify_outside(
    samples: list[ConnectionSample] | tuple[ConnectionSample, ...],
    *,
    own_pids: set[int] | frozenset[int] = frozenset(),
    proxy_port: int | None = None,
    device: bool = False,
    tun_ips: frozenset[str] = frozenset(),
    apps_mode: str = 'direct',
    direct_apps: tuple[str, ...] = (),
) -> list[dict]:
    """Return deduplicated list of program dicts going past the VPN.

    Output dicts contain ONLY ``name``, ``path``, ``can_rule``, ``in_direct_rules``.
    No remote IP, port or site domain ever leaves this function.
    """
    found: dict[str, dict] = {}
    for sample in samples:
        if sample.pid in own_pids or sample.pid <= 0:
            continue
        remote = _clean_ip(sample.remote_ip)
        if remote is None:
            continue
        # Connections going to our local proxy port are routed THROUGH the VPN.
        if proxy_port and remote.is_loopback and sample.remote_port == proxy_port:
            continue
        if not _is_public_remote(sample.remote_ip):
            continue

        norm_path = _normalize_app_path(sample.path)
        short = _short_name(sample.name, norm_path)
        in_rules = _matches_rule(short, norm_path, direct_apps)
        past = False
        if not device:
            past = True
        else:
            if _is_tun_local(sample.local_ip, tun_ips):
                continue
            if apps_mode == 'only':
                past = not in_rules
            else:
                past = True

        if not past:
            continue

        key = os.path.normcase(norm_path or short)
        if key in found:
            continue
        can_rule = bool(norm_path and os.path.isabs(norm_path))
        found[key] = dict(
            name=short,
            path=norm_path if can_rule else '',
            can_rule=can_rule,
            in_direct_rules=in_rules,
        )
    return sorted(found.values(), key=lambda row: row['name'].lower())


# -- platform parsers (pure, unit-testable) ---------------------------------

def _decode_proc_ip(hex_ip: str, ipv6: bool) -> str:
    try:
        if not ipv6:
            return str(ipaddress.IPv4Address(struct.pack('<I', int(hex_ip, 16))))
        raw = bytes.fromhex(hex_ip)
        if len(raw) != 16:
            return ''
        words = struct.unpack('<4I', raw)
        return str(ipaddress.IPv6Address(struct.pack('>4I', *words)))
    except (ValueError, struct.error):
        return ''


def parse_proc_net(text: str, *, ipv6: bool = False, proto: str = 'tcp') -> list[tuple[int, str, int, str, int, str]]:
    """Parse ``/proc/net/{tcp,tcp6,udp,udp6}`` rows into ``(inode, local_ip, local_port, remote_ip, remote_port, proto)``."""
    rows = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 10:
            continue
        local_raw, _, local_port_hex = parts[1].partition(':')
        remote_raw, _, remote_port_hex = parts[2].partition(':')
        state_hex = parts[3]
        # TCP: only ESTABLISHED (01) or SYN_SENT (02); UDP: skip UNCONN? keep non-zero remote.
        if proto == 'tcp' and state_hex not in ('01', '02'):
            continue
        try:
            local_port = int(local_port_hex, 16)
            remote_port = int(remote_port_hex, 16)
            inode = int(parts[9])
        except ValueError:
            continue
        if inode <= 0 or remote_port <= 0:
            continue
        local_ip = _decode_proc_ip(local_raw, ipv6)
        remote_ip = _decode_proc_ip(remote_raw, ipv6)
        if local_ip and remote_ip:
            rows.append((inode, local_ip, local_port, remote_ip, remote_port, proto))
    return rows


def parse_lsof(output: str, *, path_lookup=None) -> list[ConnectionSample]:
    """Parse ``lsof -nP -u <uid> -iTCP -sTCP:ESTABLISHED -Fpcn`` output."""
    samples: list[ConnectionSample] = []
    pid = 0
    cmd = ''
    path = ''
    for line in output.splitlines():
        if not line:
            continue
        tag, value = line[0], line[1:]
        if tag == 'p' and value.isdigit():
            pid = int(value)
            cmd = ''
            path = _normalize_app_path(path_lookup(pid)) if path_lookup is not None else ''
        elif tag == 'c':
            cmd = _unescape_lsof(value)
        elif tag == 'n' and pid > 0:
            match = _LSOF_ADDR.fullmatch(value.strip())
            if not match:
                continue
            local_ip = match[1] or match[2]
            local_port = int(match[3])
            remote_ip = match[4] or match[5]
            remote_port = int(match[6])
            samples.append(
                ConnectionSample(
                    pid=pid,
                    name=cmd,
                    path=path,
                    local_ip=local_ip,
                    local_port=local_port,
                    remote_ip=remote_ip,
                    remote_port=remote_port,
                    proto='tcp',
                )
            )
    return samples


# -- platform readers (current user only, no admin) -------------------------

def _read_linux() -> tuple[list[ConnectionSample], bool, str]:
    uid = os.getuid()
    inode_map: dict[int, tuple[int, str, int, str, int, str]] = {}
    for filename, ipv6, proto in (
        ('tcp', False, 'tcp'),
        ('tcp6', True, 'tcp'),
        ('udp', False, 'udp'),
        ('udp6', True, 'udp'),
    ):
        proc_file = Path('/proc/net') / filename
        if not proc_file.is_file():
            continue
        with suppress(OSError):
            for row in parse_proc_net(proc_file.read_text('ascii', 'ignore'), ipv6=ipv6, proto=proto):
                inode_map[row[0]] = row
    if not inode_map:
        return [], False, ''

    samples: list[ConnectionSample] = []
    proc_root = Path('/proc')
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            st = entry.stat()
        except OSError:
            continue
        if st.st_uid != uid:
            continue
        fd_dir = entry / 'fd'
        try:
            fds = list(fd_dir.iterdir())
        except OSError:
            continue
        matched = []
        for fd in fds:
            try:
                target = os.readlink(fd)
            except OSError:
                continue
            if target.startswith('socket:[') and target.endswith(']'):
                raw_inode = target[8:-1]
                if raw_inode.isdigit():
                    row = inode_map.get(int(raw_inode))
                    if row is not None:
                        matched.append(row)
        if not matched:
            continue
        name = ''
        path = ''
        with suppress(OSError):
            name = (entry / 'comm').read_text('utf-8', 'ignore').strip()
        with suppress(OSError):
            path = os.readlink(entry / 'exe').removesuffix(' (deleted)')
        for _, local_ip, local_port, remote_ip, remote_port, proto in matched:
            samples.append(
                ConnectionSample(pid, name, path, local_ip, local_port, remote_ip, remote_port, proto)
            )
    return samples, False, ''


def _macos_proc_path(pid: int) -> str:
    import ctypes
    buf = ctypes.create_string_buffer(4096)
    with suppress(Exception):
        if ctypes.CDLL(None).proc_pidpath(pid, buf, len(buf)) > 0:
            return os.fsdecode(buf.value)
    return ''


def _read_macos() -> tuple[list[ConnectionSample], bool, str]:
    from ..connection import elevated
    if not elevated.sees_programs():
        return [], True, 'macos_restricted'
    uid = os.getuid()
    try:
        done = subprocess.run(
            ['/usr/sbin/lsof', '-nP', '-u', str(uid), '-iTCP', '-sTCP:ESTABLISHED,SYN_SENT', '-Fpcn'],
            env={'LC_ALL': 'C'},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5.0,
        )
    except (OSError, subprocess.TimeoutExpired):
        return [], True, 'reader_unavailable'
    if done.returncode not in (0, 1):
        return [], True, 'reader_unavailable'
    text = done.stdout.decode('utf-8', 'replace')
    return parse_lsof(text, path_lookup=_macos_proc_path), False, ''


def _read_windows() -> tuple[list[ConnectionSample], bool, str]:
    """Read current-user established TCP sockets on Windows without admin rights."""
    import ctypes as c
    from ctypes import wintypes as w
    from ..connection import elevated_windows as win

    try:
        my_sid = win.user()
    except OSError:
        return [], True, 'reader_unavailable'

    kernel = c.WinDLL('kernel32.dll', use_last_error=True, winmode=win._SYSTEM32)
    iphlp = c.WinDLL('iphlpapi.dll', use_last_error=True, winmode=win._SYSTEM32)

    query_tcp = iphlp.GetExtendedTcpTable
    query_tcp.argtypes = [c.c_void_p, c.POINTER(w.DWORD), w.BOOL, w.ULONG, c.c_int, w.ULONG]
    query_tcp.restype = w.DWORD

    open_proc = kernel.OpenProcess
    open_proc.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    open_proc.restype = w.HANDLE

    query_image = kernel.QueryFullProcessImageNameW
    query_image.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
    query_image.restype = w.BOOL

    close_handle = kernel.CloseHandle
    close_handle.argtypes = [w.HANDLE]
    close_handle.restype = w.BOOL

    pid_cache: dict[int, tuple[bool, str]] = {}

    def owner_and_path(pid: int) -> tuple[bool, str]:
        cached = pid_cache.get(pid)
        if cached is not None:
            return cached
        if pid <= 4:
            pid_cache[pid] = (False, '')
            return False, ''
        handle = open_proc(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            pid_cache[pid] = (False, '')
            return False, ''
        try:
            token_data = win._token(handle, 1)
            sid = win._sid(c.c_void_p.from_buffer(token_data))
            if sid != my_sid:
                pid_cache[pid] = (False, '')
                return False, ''
            buf = c.create_unicode_buffer(32768)
            size = w.DWORD(len(buf))
            path = buf.value if query_image(handle, 0, buf, c.byref(size)) else ''
            pid_cache[pid] = (True, path)
            return True, path
        except OSError:
            pid_cache[pid] = (False, '')
            return False, ''
        finally:
            close_handle(handle)

    samples: list[ConnectionSample] = []
    # AF_INET = 2, TCP_TABLE_OWNER_PID_ALL = 5; MIB_TCPROW_OWNER_PID = 24 bytes
    row4 = struct.Struct('<I4s4s4s4sI')
    # AF_INET6 = 23, TCP_TABLE_OWNER_PID_ALL = 5; MIB_TCP6ROW_OWNER_PID = 56 bytes
    row6 = struct.Struct('<16sI4s16sI4sII')
    for family, struct_row, is_v6 in ((2, row4, False), (23, row6, True)):
        buf_size = w.DWORD(0)
        query_tcp(None, c.byref(buf_size), False, family, 5, 0)
        if buf_size.value <= 4 or buf_size.value > 16 * 1024 * 1024:
            continue
        buf = c.create_string_buffer(buf_size.value + 65536)
        buf_size.value = len(buf)
        if query_tcp(buf, c.byref(buf_size), False, family, 5, 0) != 0:
            continue
        count, = struct.unpack_from('<I', buf, 0)
        offset = 4
        if offset + count * struct_row.size > buf_size.value:
            continue
        for idx in range(count):
            fields = struct_row.unpack_from(buf, offset + idx * struct_row.size)
            if not is_v6:
                state, local_b, lport_b, remote_b, rport_b, pid = fields
                if state not in (3, 5):  # SYN_SENT, ESTAB
                    continue
                local_ip = str(ipaddress.IPv4Address(local_b))
                remote_ip = str(ipaddress.IPv4Address(remote_b))
                local_port = int.from_bytes(lport_b[:2], 'big')
                remote_port = int.from_bytes(rport_b[:2], 'big')
            else:
                local_b, _lscope, lport_b, remote_b, _rscope, rport_b, state, pid = fields
                if state not in (3, 5):
                    continue
                local_ip = str(ipaddress.IPv6Address(local_b))
                remote_ip = str(ipaddress.IPv6Address(remote_b))
                local_port = int.from_bytes(lport_b[:2], 'big')
                remote_port = int.from_bytes(rport_b[:2], 'big')
            mine, path = owner_and_path(pid)
            if not mine:
                continue
            name = os.path.basename(path) if path else ''
            samples.append(ConnectionSample(pid, name, path, local_ip, local_port, remote_ip, remote_port, 'tcp'))
    return samples, False, ''


def read_account_connections() -> tuple[list[ConnectionSample], bool, str]:
    """Read active outbound connections owned by the current account. Never uses admin."""
    if sys.platform.startswith('linux'):
        return _read_linux()
    if sys.platform == 'darwin':
        return _read_macos()
    if sys.platform == 'win32':
        return _read_windows()
    return [], True, 'reader_unavailable'


def _own_pids(service) -> set[int]:
    pids = {os.getpid()}
    session = service.connection.session
    core = getattr(session, '_core', None)
    if core is not None:
        proc = getattr(core, 'process', None) or getattr(core, '_process', None)
        for obj in (proc, core):
            pid = getattr(obj, 'pid', None)
            if isinstance(pid, int) and pid > 0:
                pids.add(pid)
    for tool in list(getattr(service, 'tools', {}).values()):
        proc = getattr(tool, 'process', None) or getattr(tool, '_process', None)
        for obj in (proc, tool):
            pid = getattr(obj, 'pid', None)
            if isinstance(pid, int) and pid > 0:
                pids.add(pid)
    return pids


@job('outside.check', key='outside', wait=True)
async def outside_check(service, job):
    """Read once which programs of this account go past the VPN right now."""
    from .rules import told_apart

    view = service.connection.view()
    running = view.get('phase') == 'connected'
    device = bool(view.get('device'))
    can_device = bool(service.capabilities().get('device'))
    can_rules = bool(told_apart())
    opts = service.options()
    proxy_port = view.get('port') if running else None
    apps_mode = str(opts.get('apps_mode') or 'direct')
    direct_apps = tuple(opts.get('direct_apps') or ())

    samples, limited, reason = await blocking(read_account_connections)
    programs = classify_outside(
        samples,
        own_pids=_own_pids(service),
        proxy_port=proxy_port,
        device=device,
        tun_ips=frozenset(),
        apps_mode=apps_mode,
        direct_apps=direct_apps,
    ) if not limited else []
    return dict(
        running=running,
        device=device,
        can_device=can_device,
        can_rules=can_rules,
        apps_mode=apps_mode,
        limited=limited,
        reason=reason,
        programs=programs,
        count=len(programs),
    )
