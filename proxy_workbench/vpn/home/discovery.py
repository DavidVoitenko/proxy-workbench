"""Passive LAN discovery and read-only preflight checks for the desktop home gateway.

Nothing here changes system settings, installs rules, or fetches URLs advertised by devices.
MAC addresses are never returned.
"""
from __future__ import annotations

from contextlib import ExitStack, suppress
import errno
import ipaddress
import os
from pathlib import Path
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import time


_GROUPS = {4: ('224.0.0.251', '239.255.255.250')}
_MDNS_TYPES = {
    b'_airplay._tcp.local': ('tv', 'AirPlay'),
    b'_raop._tcp.local': ('media', 'AirPlay audio'),
    b'_googlecast._tcp.local': ('tv', 'Chromecast'),
    b'_androidtvremote2._tcp.local': ('tv', 'Android TV'),
    b'_dial-multiscreen._tcp.local': ('tv', 'Smart TV'),
    b'_spotify-connect._tcp.local': ('media', 'Media device'),
    b'_xbox._tcp.local': ('console', 'Xbox'),
    b'_playstation._tcp.local': ('console', 'PlayStation'),
    b'_nintendo._tcp.local': ('console', 'Switch'),
}
_LIMIT = 8192
_MAX_DEVICES = 32
_IPV4_RE = re.compile(r'(?<![0-9.])(\d{1,3}(?:\.\d{1,3}){3})(?![0-9.])')


def _in_subnet(address, host, net):
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return False
    return (str(ip) != host and ip in net
            and ip not in (net.network_address, net.broadcast_address)
            and not ip.is_multicast and not ip.is_loopback)


def _parse_arp(text, host, network):
    """Extract unique IPv4 neighbors inside `network`. Never keeps MAC addresses."""
    net = ipaddress.IPv4Network(network, strict=False)
    found = set()
    for line in (text or '').splitlines():
        match = _IPV4_RE.search(line)
        if not match:
            continue
        ip = match.group(1)
        if not _in_subnet(ip, host, net):
            continue
        low = line.lower()
        # Skip incomplete / failed / placeholder ARP entries.
        if ('incomplete' in low or 'failed' in low
                or '00:00:00:00:00:00' in low or '00-00-00-00-00-00' in low
                or 'ff-ff-ff-ff-ff-ff' in low or 'ff:ff:ff:ff:ff:ff' in low):
            continue
        found.add(ip)
        if len(found) >= _MAX_DEVICES:
            break
    return sorted(found, key=ipaddress.IPv4Address)


def _run_readonly(argv, timeout=3):
    flags = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}
    try:
        done = subprocess.run(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=timeout, env=dict(os.environ, LC_ALL='C'), **flags)
        return done.stdout[:262144].decode('utf-8', 'replace') if done.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def arp_neighbors(host, network, *, reader=None):
    """Read local ARP/neighbor cache for IPv4 devices in `network` without sending packets."""
    try:
        ipaddress.IPv4Address(host)
        ipaddress.IPv4Network(network, strict=False)
    except ValueError:
        return []
    if reader is not None:
        return _parse_arp(reader(), host, network)
    if sys.platform == 'linux':
        with suppress(OSError):
            return _parse_arp(Path('/proc/net/arp').read_text(encoding='ascii', errors='replace'), host, network)
        ip_bin = shutil.which('ip') or '/usr/sbin/ip'
        return _parse_arp(_run_readonly([ip_bin, '-4', 'neigh', 'show']), host, network)
    if sys.platform == 'darwin':
        return _parse_arp(_run_readonly(['/usr/sbin/arp', '-an']), host, network)
    if sys.platform == 'win32':
        arp_bin = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'arp.exe')
        return _parse_arp(_run_readonly([arp_bin, '-a']), host, network)
    return []


def _mdns_query(service_name, number):
    labels = service_name.split(b'.')
    body = b''.join(bytes([len(part)]) + part for part in labels) + b'\0'
    # Set QU bit (0x8001) so RFC 6762 responders reply unicast to our ephemeral port.
    return struct.pack('!6H', number, 0, 1, 0, 0, 0) + body + struct.pack('!HH', 12, 0x8001)


def _skip_name(data, offset):
    seen, jumped = 0, None
    for _ in range(64):
        if offset >= len(data):
            raise ValueError
        length = data[offset]
        offset += 1
        if length == 0:
            return jumped or offset
        if length >= 192:
            if offset >= len(data):
                raise ValueError
            target = ((length & 63) << 8) | data[offset]
            if not 12 <= target < offset - 1:
                raise ValueError
            jumped = jumped or offset + 1
            offset = target
        else:
            seen += length + 1
            if length > 63 or seen > 254 or offset + length > len(data):
                raise ValueError
            offset += length
    raise ValueError


def _read_name(data, offset):
    labels, jumped, size = [], None, 0
    for _ in range(64):
        if offset >= len(data):
            raise ValueError
        length = data[offset]
        offset += 1
        if length == 0:
            return b'.'.join(labels).lower(), jumped or offset
        if length >= 192:
            if offset >= len(data):
                raise ValueError
            target = ((length & 63) << 8) | data[offset]
            if not 12 <= target < offset - 1:
                raise ValueError
            jumped = jumped or offset + 1
            offset = target
        else:
            size += length + 1
            if length > 63 or size > 254 or offset + length > len(data):
                raise ValueError
            labels.append(data[offset:offset + length])
            offset += length
    raise ValueError


def _mdns_hint(data):
    """Return (kind, label) for known TV/console/media PTR answers, or None."""
    try:
        _, flags, qcount, acount, _, _ = struct.unpack_from('!6H', data)
        if flags & 0xfa0f != 0x8000 or qcount > 16 or not 1 <= acount <= 64:
            return None
        pos = 12
        for _ in range(qcount):
            pos = _skip_name(data, pos) + 4
        for _ in range(acount):
            name, pos = _read_name(data, pos)
            kind, cls, ttl, length = struct.unpack_from('!HHIH', data, pos)
            pos += 10
            end = pos + length
            if end > len(data):
                return None
            if kind == 12 and cls & 0x7fff == 1 and ttl and name in _MDNS_TYPES:
                return _MDNS_TYPES[name]
            pos = end
    except (ValueError, IndexError, struct.error):
        return None
    return None


def _ssdp_hint(data):
    head, sep, _ = data.partition(b'\r\n\r\n')
    if not sep:
        return None
    status, *lines = head.split(b'\r\n')
    if status.strip().upper() not in (b'HTTP/1.1 200 OK', b'HTTP/1.0 200 OK') or len(lines) > 64:
        return None
    fields = {k.strip().lower(): v.strip().lower() for line in lines for k, _, v in [line.partition(b':')]}
    if not fields.get(b'usn', b'').startswith(b'uuid:'):
        return None
    st = fields.get(b'st', b'')
    for needle, hint in ((b'xbox', ('console', 'Xbox')), (b'playstation', ('console', 'PlayStation')),
                         (b'dial-multiscreen', ('tv', 'Smart TV')), (b'chromecast', ('tv', 'Chromecast')),
                         (b'airplay', ('tv', 'AirPlay')), (b'mediarenderer', ('media', 'Media player')),
                         (b'tv', ('tv', 'TV'))):
        if needle in st:
            return hint
    return None


def _probe_mdns_ssdp(host, net, timeout=1.2, stopped=lambda: False):
    """Explicit link-scoped IPv4 mDNS/SSDP burst returning {ip: (kind, label)}."""
    hints = {}
    with ExitStack() as stack:
        try:
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.setblocking(False)
            sock.bind((host, 0))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(host))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        except OSError:
            return hints
        mdns, ssdp = _GROUPS[4]
        search = (f'M-SEARCH * HTTP/1.1\r\nHOST: {ssdp}:1900\r\nMAN: "ssdp:discover"\r\n'
                  'MX: 1\r\nST: ssdp:all\r\n\r\n').encode('ascii')
        packets = [(_mdns_query(name, idx), (mdns, 5353)) for idx, name in enumerate(_MDNS_TYPES, 1)]
        packets.append((search, (ssdp, 1900)))
        for payload, target in packets:
            if stopped():
                return hints
            with suppress(OSError):
                sock.sendto(payload, target)
        deadline = time.monotonic() + max(0.1, min(timeout, 3.0))
        for _ in range(128):
            left = deadline - time.monotonic()
            if stopped() or left <= 0:
                break
            ready = select.select([sock], [], [], min(0.1, left))[0]
            if not ready:
                continue
            try:
                data, peer = sock.recvfrom(_LIMIT + 1)
            except OSError:
                break
            addr = peer[0]
            if len(data) > _LIMIT or not _in_subnet(addr, host, net):
                continue
            found = _mdns_hint(data) if peer[1] == 5353 else _ssdp_hint(data)
            if found and (addr not in hints or hints[addr][0] == 'device'):
                hints[addr] = found
            if len(hints) >= _MAX_DEVICES:
                break
    return hints


def discover_devices(host, network, interface='', *, probe_lan=False, timeout=1.2,
                     arp_reader=None, stopped=lambda: False):
    """Return sorted dicts {address, kind, label} of IPv4 devices found on the home subnet."""
    try:
        ipaddress.IPv4Address(host)
        net = ipaddress.IPv4Network(network, strict=False)
    except ValueError:
        return []
    found = {ip: ('device', '') for ip in arp_neighbors(host, network, reader=arp_reader)}
    if probe_lan:
        for ip, hint in _probe_mdns_ssdp(host, net, timeout=timeout, stopped=stopped).items():
            if ip not in found or found[ip][0] == 'device':
                found[ip] = hint
    rows = [dict(address=ip, kind=kind, label=label)
            for ip, (kind, label) in sorted(found.items(), key=lambda item: (
                item[1][0] not in ('tv', 'console'), ipaddress.IPv4Address(item[0])))]
    return rows[:_MAX_DEVICES]


def _has_routable_ipv6(text):
    """Check if `ifconfig`/`ip` output contains a global or ULA IPv6 address."""
    for match in re.finditer(r'\binet6\s+(?:addr:\s*)?([0-9a-fA-F:]+)', text or ''):
        raw = match.group(1).split('%', 1)[0]
        try:
            addr = ipaddress.IPv6Address(raw)
        except ValueError:
            continue
        if not addr.is_loopback and not addr.is_link_local and not addr.is_unspecified:
            # Ignore Mihomo's fake-ip IPv6 TUN prefix.
            if str(addr).startswith('fdfe:dcba:9876:'):
                continue
            return True
    return False


def _has_routable_ipv6_windows(text, interface_name=''):
    """Parse `netsh interface ipv6 show addresses` output (no `inet6` keyword)."""
    current_iface = ''
    target = (interface_name or '').strip().lower()
    for line in (text or '').splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        iface_match = re.match(r'^Interface\s+\d+\s*:\s*(.+)$', stripped, re.IGNORECASE)
        if iface_match:
            current_iface = iface_match.group(1).strip().lower()
            continue
        if target and current_iface and current_iface != target:
            continue
        # Match IPv6 address tokens after ':' label (e.g. "Public  ...  2001:db8::1").
        if ':' not in stripped:
            continue
        for token in re.findall(r'\b([0-9a-fA-F]{0,4}(?::[0-9a-fA-F]{0,4}){2,7})(?:%\d+)?\b', stripped):
            try:
                addr = ipaddress.IPv6Address(token)
            except ValueError:
                continue
            if not addr.is_loopback and not addr.is_link_local and not addr.is_unspecified:
                if str(addr).startswith('fdfe:dcba:9876:'):
                    continue
                return True
    return False


def check_ipv6_on(interface_name='', *, reader=None):
    """Read-only check whether non-link-local IPv6 or an IPv6 default route is active."""
    if reader is not None:
        return bool(reader(interface_name))
    if sys.platform == 'linux':
        with suppress(OSError):
            for line in Path('/proc/net/if_inet6').read_text(encoding='ascii').splitlines():
                parts = line.split()
                if len(parts) < 6:
                    continue
                if interface_name and parts[5] != interface_name:
                    continue
                hex_ip = parts[0]
                addr = ipaddress.IPv6Address(bytes.fromhex(hex_ip))
                if (not addr.is_loopback and not addr.is_link_local
                        and not str(addr).startswith('fdfe:dcba:9876:')):
                    return True
        with suppress(OSError):
            for line in Path('/proc/net/ipv6_route').read_text(encoding='ascii').splitlines():
                parts = line.split()
                if len(parts) >= 10 and parts[0] == '0' * 32 and parts[1] == '00' and parts[3] == '00':
                    if not interface_name or parts[9] == interface_name:
                        return True
        return False
    if sys.platform == 'darwin':
        if interface_name and re.fullmatch(r'[A-Za-z0-9._-]{1,32}', interface_name):
            out = _run_readonly(['/sbin/ifconfig', interface_name])
            if _has_routable_ipv6(out):
                return True
        routes = _run_readonly(['/usr/sbin/netstat', '-rn', '-f', 'inet6'])
        for line in routes.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] == 'default':
                netif = parts[3]
                if interface_name:
                    if netif == interface_name:
                        return True
                elif not netif.startswith('utun'):
                    return True
        return False
    if sys.platform == 'win32':
        netsh_bin = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'netsh.exe')
        out = _run_readonly([netsh_bin, 'interface', 'ipv6', 'show', 'addresses'])
        if _has_routable_ipv6_windows(out, interface_name):
            return True
        routes = _run_readonly([netsh_bin, 'interface', 'ipv6', 'show', 'route'])
        for line in routes.splitlines():
            if '::/0' in line:
                return True
        return False
    return False


def check_ports_free(host, ports=(53, 80, 443)):
    """Test TCP (and UDP for 53) bindability on `host`. Returns dict(taken=[...], needs_rights=[...])."""
    taken, needs_rights = set(), set()
    for port in ports:
        kinds = (socket.SOCK_STREAM, socket.SOCK_DGRAM) if port == 53 else (socket.SOCK_STREAM,)
        for kind in kinds:
            sock = socket.socket(socket.AF_INET, kind)
            try:
                if sys.platform == 'win32':
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind((host, port))
            except OSError as exc:
                if exc.errno in (errno.EADDRINUSE, 10048):
                    taken.add(port)
                elif exc.errno in (errno.EACCES, errno.EPERM, 10013):
                    needs_rights.add(port)
                else:
                    taken.add(port)
            finally:
                sock.close()
    return dict(taken=sorted(taken), needs_rights=sorted(needs_rights))
