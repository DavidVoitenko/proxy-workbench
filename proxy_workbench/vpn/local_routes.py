"""Private, read-only route snapshot. Never log or return these rows to the GUI."""
from __future__ import annotations

from contextlib import suppress
import ipaddress
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys
import threading
import time

from .conflicts import MAX_BYTES, MAX_LINE, MAX_ROUTES, ExportError, _decode, read_export


_PROC = Path('/proc/net')
_TIMEOUT = 5
_UP = 0x1
_REJECT = 0x200


def _ipv4(text):
    # The kernel prints the native integer value of a network-order word.
    if not re.fullmatch(r'[0-9a-fA-F]{8}', text):
        raise ValueError
    return ipaddress.IPv4Address(int(text, 16).to_bytes(4, sys.byteorder))


def _linux_row(fields, family):
    if family == 4:
        iface, dst, via, flags, _, _, metric, mask, _, _, _ = fields
        if not re.fullmatch(r'[0-9a-fA-F]{4,8}', flags) or not re.fullmatch(r'[0-9]{1,10}', metric):
            raise ValueError
        mask = _ipv4(mask)
        net = ipaddress.IPv4Network((_ipv4(dst), str(mask)))
        if net.netmask != mask:
            raise ValueError
        gateway, metric, scoped = _ipv4(via), int(metric), False
    else:
        dst, length, source, source_length, via, metric, _, _, flags, iface = fields
        for word, size in ((dst, 32), (length, 2), (source, 32), (source_length, 2),
                           (via, 32), (metric, 8), (flags, 8)):
            if len(word) != size or not re.fullmatch('[0-9a-fA-F]+', word):
                raise ValueError
        net = ipaddress.IPv6Network((int(dst, 16), int(length, 16)))
        src = ipaddress.IPv6Network((int(source, 16), int(source_length, 16)))
        # A source-specific default is not a catch-all for the whole host.
        scoped = src.prefixlen != 0
        gateway, metric = ipaddress.IPv6Address(int(via, 16)), int(metric, 16)
    flags = int(flags, 16)
    if not flags & _UP:
        return None  # Includes IPv6 unreachable sentinels in the kernel table.
    return dict(destination=str(net), interface=iface, metric=metric, scoped=scoped,
                gateway=None if gateway.is_unspecified else str(gateway),
                type='blocking' if flags & _REJECT else 'unicast')


def _linux():
    items = []
    remaining = MAX_BYTES
    for family, name in ((4, 'route'), (6, 'ipv6_route')):
        try:
            raw = read_export(_PROC / name)
        except ExportError as exc:
            if family == 6 and exc.reason == 'file_missing':
                continue
            raise
        remaining -= len(raw)
        if remaining < 0:
            raise ExportError('invalid_size')
        for number, line in enumerate(_decode(raw).splitlines(), 1):
            if len(line) > MAX_LINE:
                raise ExportError('line_too_long', number)
            fields = line.split()
            if not fields or (family == 4 and number == 1 and fields[:3] == ['Iface', 'Destination', 'Gateway']):
                continue
            try:
                entry = _linux_row(fields, family)
            except ValueError:
                raise ExportError('invalid_route_row', number) from None
            if entry is not None:
                if len(items) >= MAX_ROUTES:
                    raise ExportError('too_many_routes')
                items.append(entry)
    return dict(version=1, os='linux', routes=dict(format='records', items=items))


def _windows_directory():
    # Resolve the system directory using the OS, ignoring PATH, WINDIR and SystemRoot.
    import ctypes
    buffer = ctypes.create_unicode_buffer(32768)
    size = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not 0 < size < len(buffer):
        raise ExportError('file_unreadable')
    return PureWindowsPath(buffer.value)


def _command():
    if sys.platform == 'darwin':
        return ['/usr/sbin/netstat', '-rn'], dict(cwd='/', env={'LC_ALL': 'C'})
    if sys.platform == 'win32':
        directory = _windows_directory()
        if not directory.is_absolute() or not re.fullmatch('[a-zA-Z]:', directory.drive):
            raise ExportError('unsafe_path')
        return [str(directory / 'route.exe'), 'print'], dict(
            cwd=str(directory), env={'SystemRoot': str(directory.parent)}, creationflags=0x08000000)
    raise ExportError('file_unreadable')


def _read_command():
    argv, options = _command()
    deadline = time.monotonic() + _TIMEOUT
    proc = subprocess.Popen(argv, **options, shell=False, close_fds=True, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    # A pipe reader works on Windows too. Limit the read itself, including
    # when a command never closes stdout or blocks after filling the pipe.
    output = []

    def read():
        with suppress(OSError, ValueError), proc.stdout:
            output.append(proc.stdout.read(MAX_BYTES + 1))

    reader = threading.Thread(target=read, daemon=True)
    try:
        reader.start()
        reader.join(max(0, deadline - time.monotonic()))
        if reader.is_alive() or not output:
            raise ExportError('file_unreadable')
        if len(output[0]) > MAX_BYTES:
            raise ExportError('invalid_size')
        if proc.wait(timeout=max(0, deadline - time.monotonic())) != 0:
            raise ExportError('file_unreadable')
        return output[0]
    finally:
        if proc.poll() is None:
            with suppress(OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait(timeout=1)
        if reader.is_alive():
            reader.join(0.1)


def snapshot():
    """Collect only this platform's routes, without consulting the environment."""
    if sys.platform.startswith('linux'):
        return _linux()
    try:
        raw = _read_command()
    except (OSError, RuntimeError, subprocess.SubprocessError):
        raise ExportError('file_unreadable') from None
    system, fmt = ('macos', 'macos-netstat') if sys.platform == 'darwin' else ('windows', 'windows-route-print')
    return dict(version=1, os=system, routes=dict(format=fmt, text=_decode(raw)))


def local_evidence():
    """Keep live Windows identity data entirely outside the saved-export parser."""
    if sys.platform != 'win32':
        return snapshot(), None
    from .windows import connections as vpn_windows_connections

    before = vpn_windows_connections.capture()
    document = snapshot()
    if before is None:
        return document, None
    after = vpn_windows_connections.capture()
    if before != after:
        return document, None
    # Only the ephemeral address/index joins reach the local analyzer.
    return document, tuple(before.values())
