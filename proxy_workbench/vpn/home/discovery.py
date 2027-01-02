"""Who is in the home network, and what stands in the way of a gateway there. Nothing here changes a setting.

Most devices are in the table of neighbours that the system has anyway. A question to the group addresses of the network
brings out the rest and tells a television from a phone. Hardware addresses and names of devices never leave this file, and
no page that a device offers is opened.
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
_INTERNET6 = ipaddress.IPv6Network('2000::/3')
#: What the services of a device say about it. Consoles announce only the last one, and televisions do that too.
_MDNS_TYPES = {
    b'_androidtvremote2._tcp.local': ('tv', 'Android TV'),
    b'_amzn-wplay._tcp.local': ('tv', 'Fire TV'),
    b'_googlecast._tcp.local': ('tv', 'Chromecast'),
    b'_airplay._tcp.local': ('media', 'AirPlay'),
    b'_raop._tcp.local': ('media', 'AirPlay'),
}
_RANK = ('tv', 'screen', 'media', 'device')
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
    for needle, hint in ((b'dial-multiscreen', ('screen', '')), (b'mediarenderer', ('media', ''))):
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
            if found and (addr not in hints or _RANK.index(found[0]) < _RANK.index(hints[addr][0])):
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
                _RANK.index(item[1][0]), ipaddress.IPv4Address(item[0])))]
    return rows[:_MAX_DEVICES]


def _outside(text):
    """Whether an address reaches the whole internet. Those of the home itself lead nowhere else."""
    with suppress(ValueError):
        return ipaddress.IPv6Address(text.partition('%')[0]) in _INTERNET6
    return False


def check_ipv6_on(card, *, reader=None):
    """Whether this home network has IPv6 with a way to the internet, told by the addresses of this computer in it."""
    if reader is not None:
        return any(map(_outside, reader(card)))
    if sys.platform == 'linux':
        with suppress(OSError):
            rows = [line.split() for line in Path('/proc/net/if_inet6').read_text(encoding='ascii').splitlines()]
            return any(ipaddress.IPv6Address(bytes.fromhex(row[0])) in _INTERNET6 for row in rows if row[-1] == card.name)
        return False
    if sys.platform == 'darwin':
        text = _run_readonly(['/sbin/ifconfig', card.name]) if re.fullmatch(r'[A-Za-z0-9._-]{1,32}', card.name) else ''
        return any(map(_outside, re.findall(r'\binet6 ([0-9a-fA-F:]+)', text)))
    if sys.platform == 'win32':
        tool = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'netsh.exe')
        # The words are in the language of Windows, the addresses are not.
        text = _run_readonly([tool, 'interface', 'ipv6', 'show', 'addresses', f'interface={int(card.marker[0])}'])
        return any(map(_outside, re.findall(r'(?<![0-9a-fA-F:])[0-9a-fA-F]{1,4}:[0-9a-fA-F:]+', text)))
    return False


def check_ports_free(host, ports=(53, 80, 443), card=None):
    """Who can be listened to at this address: dict(taken=[...], needs_rights=[...]). Names need UDP and TCP."""
    from .desktop import bound
    taken, needs_rights = set(), set()
    for port in ports:
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM) if port == 53 else (socket.SOCK_STREAM,):
            try:
                bound(host, kind, port, card).close()
            except OSError as exc:
                # Windows refuses a port that another program holds alone with the words of a missing right.
                refused = exc.errno in (errno.EACCES, errno.EPERM) and sys.platform != 'win32'
                (needs_rights if refused else taken).add(port)
    return dict(taken=sorted(taken), needs_rights=sorted(needs_rights))
