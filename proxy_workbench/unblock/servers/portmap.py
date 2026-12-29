"""Open a port on the home router and take it back. Standard library only.

Three router protocols are tried in turn: PCP (RFC 6887), NAT-PMP (RFC 6886)
and UPnP IGD. Only the local router is asked, and a STUN server when one is
given. Every rule is kept in a journal, so one that was left behind by a crash
is removed at the next start.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import asdict, dataclass, field, replace
import errno
import http.client
import ipaddress
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ElementTree
from xml.sax.saxutils import escape

from ...base.held import patiently
from ..nodes.model import UnblockError


NAME = 'Proxy Workbench'
LIFETIME = 3600
_PMP_PORT = 5351
_SSDP = ('239.255.255.250', 1900)
_NUMBER = {'tcp': 6, 'udp': 17}
_MAX_XML = 256 * 1024
_MAX_JSON = 1024 * 1024
_IGD = 'urn:schemas-upnp-org:service:'
_WAN = ('WANIPConnection:2', 'WANIPConnection:1', 'WANPPPConnection:1')
_PINHOLE = 'WANIPv6FirewallControl:1'
_SEARCH = tuple(_IGD + name for name in (*_WAN, _PINHOLE)) + (
    'urn:schemas-upnp-org:device:InternetGatewayDevice:1', 'urn:schemas-upnp-org:device:InternetGatewayDevice:2')
_SHARED = ipaddress.ip_network('100.64.0.0/10')
_ORDINARY = (8443, 2053, 2083, 2087, 2096, 9443)
#: `ipaddress` of older Pythons calls the local NAT64 prefix of RFC 8215 public. The other one is Azure's host.
# 6to4 is closed on every Python: before 3.11.10 and 3.12.4 `ipaddress` still calls it global.
_CLOSED = tuple(map(ipaddress.ip_network, ('64:ff9b:1::/48', '2002::/16', '168.63.129.16/32')))
_NAT64 = ipaddress.ip_network('64:ff9b::/96')
_CHECK = 300                                # A restarted router forgets the rules or gets another address.
_BROKEN = (OSError, ValueError, ElementTree.ParseError, http.client.HTTPException)


def save_private(path, document, *, owner_only=False):
    """Replace one JSON file atomically. The temporary file is created with mode 0600."""
    path, name = Path(path), None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if owner_only and os.name == 'nt':
            from ...base.storage.private_windows import create_private_file
            temporary = path.with_name('.' + path.name + secrets.token_hex(16))
            fd = create_private_file(temporary)
            name = temporary
        else:
            fd, name = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(document, stream, sort_keys=True, separators=(',', ':'))
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(5):
            try:
                os.replace(name, path)
                break
            except PermissionError:         # A Windows reader holds the file for a moment.
                if attempt == 4:
                    raise
                time.sleep(.05)
    except OSError:
        with suppress(OSError, TypeError):
            os.unlink(name)
        raise UnblockError('storage_failed') from None


def load_private(path, default=None):
    """Read a file of this package. Damaged data is an error, not an empty state."""
    try:
        fd = patiently(lambda: os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)))
        with os.fdopen(fd, 'rb') as stream:
            raw = stream.read(_MAX_JSON + 1)
        if len(raw) > _MAX_JSON:
            raise ValueError
        return json.loads(raw)
    except FileNotFoundError:
        return default
    except (OSError, ValueError, RecursionError):
        raise UnblockError('storage_failed') from None


def address_kind(value):
    """'public', 'shared' (carrier NAT), 'private' or 'none' for the router's outside address."""
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return 'none'
    if address.version == 4 and address in _SHARED:
        return 'shared'
    if address.is_unspecified or address.is_loopback or address.is_multicast:
        return 'none'
    return 'public' if address.is_global else 'private'


def allowed(address, own=()):
    """Whether an address belongs to the public internet and not to the owner's home."""
    address = ipaddress.ip_address(address)
    if address.version == 6:
        # A NAT64 or 6to4 router would deliver these to the IPv4 address inside.
        if address in _NAT64:
            return allowed(ipaddress.IPv4Address(int(address) & 0xffffffff), own)
        if address.ipv4_mapped or address.is_site_local or address.sixtofour and not allowed(address.sixtofour, own):
            return False
    return (address.is_global and not address.is_multicast and not address.is_reserved
            and not any(address in network for network in (*_CLOSED, *own) if network.version == address.version))


@dataclass(frozen=True)
class Mapping:
    """One open port. `method` 'direct' means no router rule was needed or possible."""

    protocol: str
    internal_port: int
    external_port: int
    address: str
    method: str                             # 'pcp', 'nat-pmp', 'upnp', 'pinhole', 'direct'
    lifetime: int = 0                       # 0 does not expire
    confirmed: bool = True                  # False: a firewall may still drop incoming traffic
    handle: dict = field(default_factory=dict, repr=False)

    def public(self):
        return {key: value for key, value in asdict(self).items() if key != 'handle'}


@dataclass(frozen=True)
class Opened:
    """`notes` explains what was skipped, for example 'carrier_nat' before IPv6 was used."""

    address: str
    mappings: tuple[Mapping, ...]
    notes: tuple[str, ...] = ()


class _Refused(Exception):
    """A router answered and declined. `code` is the protocol's own number."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


# Finding the router and our own addresses. Nothing here changes the system.

def _run(args):
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL,
                              env={'LC_ALL': 'C', 'PATH': '/usr/bin:/bin:/usr/sbin:/sbin'})
        return done.stdout if done.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ''


def _zoned(address, zone):
    return f'{address}%{zone}' if ipaddress.ip_address(address).is_link_local else str(address)


def _linux_gateways(root=Path('/proc/net')):
    found = {}
    with suppress(OSError, ValueError, IndexError):
        for row in (root / 'route').read_text(encoding='ascii').splitlines()[1:]:
            cells = row.split()
            if cells[1] == cells[7] == '00000000' and int(cells[3], 16) & 2:
                raw = int(cells[2], 16).to_bytes(4, sys.byteorder)
                item = int(cells[6]), str(ipaddress.IPv4Address(raw))
                found[4] = min(found.get(4, item), item)
    with suppress(OSError, ValueError, IndexError):
        for row in (root / 'ipv6_route').read_text(encoding='ascii').splitlines():
            cells = row.split()
            if cells[1] == '00' and int(cells[8], 16) & 2 and int(cells[4], 16):
                item = int(cells[5], 16), _zoned(ipaddress.IPv6Address(bytes.fromhex(cells[4])), cells[9])
                found[6] = min(found.get(6, item), item)
    return {family: item[1] for family, item in found.items()}


def _macos_gateways():
    found = {}
    for family, extra in ((4, ()), (6, ('-inet6',))):
        for line in _run(['/sbin/route', '-n', 'get', *extra, 'default']).splitlines():
            key, _, value = line.strip().partition(': ')
            if key == 'gateway':
                with suppress(ValueError):
                    ipaddress.ip_address(value.partition('%')[0])
                    found[family] = value
    return found


def _windows_gateways():
    import ctypes

    from proxy_workbench.network.trusted.networks_windows import _Route, _Table, _function
    helper, pointer = ctypes.WinDLL('iphlpapi.dll', winmode=0x800), ctypes.POINTER(_Table)
    query = _function(helper, 'GetIpForwardTable2', ctypes.c_uint16, ctypes.POINTER(pointer))
    release = _function(helper, 'FreeMibTable', ctypes.c_void_p, result=None)
    best = _function(helper, 'GetBestInterfaceEx', ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint32))
    table, found, used = pointer(), {}, {}
    for family, target in ((4, struct.pack('<HH4s8x', 2, 0, b'\1\1\1\1')),
                           (6, struct.pack('<HHI16sI', 23, 0, 0, _packed('2606:4700:4700::1111'), 0))):
        index = ctypes.c_uint32()
        used[family] = None if best(target, ctypes.byref(index)) else index.value
    if query(0, ctypes.byref(table)) or not table:
        return {}
    try:
        rows = ctypes.cast(table.contents.rows, ctypes.POINTER(_Route))
        for row in (rows[index] for index in range(table.contents.count)):
            family = {2: 4, 23: 6}.get(int.from_bytes(row.prefix[:2], 'little'))
            place = slice(4, 8) if family == 4 else slice(8, 24)
            if family and not row.prefix[28] and any(row.gateway[place]):
                text = str(ipaddress.ip_address(bytes(row.gateway[place])))
                # The metric of a route leaves out the one of its interface, so ask which one Windows uses.
                item = (row.index != used[family], row.metric), _zoned(text, row.index) if family == 6 else text
                found[family] = min(found.get(family, item), item)
    finally:
        release(table)
    return {family: item[1] for family, item in found.items()}


def default_gateways():
    """{4: address, 6: 'fe80::1%interface'} as the routing table has them now."""
    try:
        if sys.platform == 'win32':
            return _windows_gateways()
        return _macos_gateways() if sys.platform == 'darwin' else _linux_gateways()
    except (OSError, ValueError, AttributeError):
        return {}


def local_address(target):
    """Our address on the way to `target`. A UDP connect sends no packet."""
    try:
        info = socket.getaddrinfo(target, 9, type=socket.SOCK_DGRAM, flags=socket.AI_NUMERICHOST)[0]
        with socket.socket(info[0], socket.SOCK_DGRAM) as sock:
            sock.connect(info[4])
            return sock.getsockname()[0].partition('%')[0]
    except (OSError, UnicodeError):
        return None


def _windows_ipv6(table=None):
    """Preferred addresses of `GetUnicastIpAddressTable` that Windows does not replace every day."""
    if table is None:
        import ctypes

        from proxy_workbench.network.trusted.networks_windows import _function
        helper, pointer = ctypes.WinDLL('iphlpapi.dll', winmode=0x800), ctypes.c_void_p()
        query = _function(helper, 'GetUnicastIpAddressTable', ctypes.c_uint16, ctypes.POINTER(ctypes.c_void_p))
        if query(23, ctypes.byref(pointer)) or not pointer:
            return []
        try:
            table = ctypes.string_at(pointer, 8 + 80 * min(ctypes.c_uint32.from_address(pointer.value).value, 4096))
        finally:
            _function(helper, 'FreeMibTable', ctypes.c_void_p, result=None)(pointer)
    # MIB_UNICASTIPADDRESS_ROW: SOCKADDR_INET at 0, SuffixOrigin at 48 (5 is random), DadState at 64 (4 is preferred).
    rows = (table[at:at + 80] for at in range(8, len(table) - 79, 80))
    return [str(ipaddress.IPv6Address(row[8:24])) for row in rows
            if struct.unpack_from('<I', row, 48)[0] != 5 and struct.unpack_from('<I', row, 64)[0] == 4]


def _stable_ipv6():
    """Public IPv6 addresses without the short-lived privacy ones, which would break an invite."""
    if sys.platform == 'darwin':
        for line in _run(['/sbin/ifconfig', '-a', 'inet6']).splitlines():
            cells = line.split()
            if cells[:1] == ['inet6'] and not {'temporary', 'deprecated', 'tentative', 'detached'} & set(cells):
                yield cells[1].partition('%')[0]
    elif sys.platform != 'win32':
        with suppress(OSError, ValueError, IndexError):
            for line in Path('/proc/net/if_inet6').read_text(encoding='ascii').splitlines():
                cells = line.split()
                # Flags: temporary 0x01, failed 0x08, deprecated 0x20, tentative 0x40.
                if not int(cells[4], 16) & 0x69:
                    yield str(ipaddress.IPv6Address(bytes.fromhex(cells[0])))
    else:
        with suppress(OSError, ValueError, AttributeError):
            yield from _windows_ipv6()


def ipv6_address():
    """One address of this computer that the IPv6 internet can route to, or None."""
    chosen = [value for value in _stable_ipv6() if address_kind(value) == 'public']
    current = local_address('2001:4860:4860::8888')
    if current in chosen or not chosen:
        return current if current and address_kind(current) == 'public' else None
    # Prefer the network that really carries the default route.
    same = [v for v in chosen if current and int(ipaddress.ip_address(v)) >> 64 == int(
        ipaddress.ip_address(current)) >> 64]
    return same[0] if same else None


def tunnelled(local):
    """Whether this computer reaches the internet past its router, `local` being our address towards the router."""
    if not local or ':' in local:
        return False
    current = local_address('192.0.2.1')
    return bool(current and current != local)


def own_networks(outside=None):
    """Public addresses that still lead into the home: the router itself and the home's IPv6 prefix."""
    found = set()
    for value, width in ((outside, 32), (local_address('192.0.2.1'), 24)):
        with suppress(ValueError):
            address = ipaddress.ip_address(value or '')
            if address.version == 4:
                found.add(ipaddress.ip_network(f'{address}/{width}', strict=False))
    # Providers delegate up to a /56. Devices inside it are reachable without any NAT.
    for value in (outside, ipv6_address(), local_address('2001:4860:4860::8888')):
        with suppress(ValueError):
            address = ipaddress.ip_address(value or '')
            if address.version == 6:
                found.add(ipaddress.ip_network(f'{address}/56', strict=False))
    return tuple(found)


def is_free(protocol, number):
    """Whether nobody listens on this port, for IPv4 or for IPv6.

    The core has one socket for both. Windows lets one for IPv4 alone and one for IPv6 alone stand beside it, and
    refuses only another one for both.
    """
    kind = socket.SOCK_STREAM if protocol == 'tcp' else socket.SOCK_DGRAM
    for family, address in ((socket.AF_INET, '0.0.0.0'), (socket.AF_INET6, '::')):
        try:
            with socket.socket(family, kind) as probe:
                if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                if family == socket.AF_INET6:
                    probe.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                probe.bind((address, number))
        except OSError as exc:                  # A system without IPv6 cannot have a listener there.
            if family == socket.AF_INET or exc.errno in (errno.EADDRINUSE, errno.EACCES, 10013, 10048):
                return False
    return True


_UDP4, _UDP6 = struct.Struct('<4x2s2xI'), struct.Struct('<20x2s2xI')     # MIB_UDPROW_OWNER_PID, MIB_UDP6ROW_OWNER_PID


def udp_holders(number, query=None):
    """The processes that have this UDP port open, as Windows itself lists them."""
    from proxy_workbench.vpn.windows.port import _rows
    if query is None:
        import ctypes as c
        query = c.WinDLL('iphlpapi.dll', winmode=0x800).GetExtendedUdpTable
        query.argtypes = [c.c_void_p, c.POINTER(c.c_uint32), c.c_int, c.c_uint32, c.c_int, c.c_uint32]
        query.restype = c.c_uint32
    return {owner for family, row in ((2, _UDP4), (23, _UDP6))      # AF_INET, AF_INET6; UDP_TABLE_OWNER_PID
            for port, owner in _rows(query, family, 1, row, 4) if int.from_bytes(port, 'big') == number}


def free_port(protocol, preferred=()):
    """A port that nobody listens on. `preferred` is tried first, then ports that look like HTTPS."""
    for number in (*filter(None, preferred), *_ORDINARY, *(20000 + secrets.randbelow(40000) for _ in range(20))):
        if is_free(protocol, number):
            return number
    raise UnblockError('port_unavailable')


def stun_address(server, *, timeout=2.0):
    """The IPv4 address an outside STUN server sees. The server learns that address."""
    from ..ways import stun

    request = stun.encode(stun.BINDING, stun.REQUEST)

    def parse(data):
        with suppress(stun.StunError):
            message = stun.decode(data)
            value = message.get(stun.ATTR_MAPPED_ADDRESS)
            if (message.method, message.kind) == (stun.BINDING, stun.SUCCESS) and value and (
                    message.transaction == request[8:20]):
                return stun.decode_address(value, message.transaction)[0]
        return None

    with suppress(OSError, UnicodeError):
        for family, kind, number, _, address in socket.getaddrinfo(*server, socket.AF_INET, socket.SOCK_DGRAM):
            with socket.socket(family, kind, number) as sock:
                sock.connect(address)
                return _ask(sock, request, parse, timeout)
    return None


# PCP and NAT-PMP share one UDP port on the router.

def _ask(sock, packet, parse, timeout, cancelled=None):
    """Send with the doubling pause of RFC 6886 until `parse` accepts an answer."""
    deadline, pause = time.monotonic() + timeout, .25
    while (now := time.monotonic()) < deadline:
        sock.send(packet)
        until = min(deadline, now + pause)
        pause *= 2
        while (left := until - time.monotonic()) > 0:
            if cancelled is not None and cancelled():
                raise UnblockError('cancelled')
            sock.settimeout(min(left, .1))
            with suppress(TimeoutError):
                result = parse(sock.recv(1500))
                if result is not None:
                    return result
    return None


def _packed(address):
    address = ipaddress.ip_address(address.partition('%')[0])
    return address.packed if address.version == 6 else b'\0' * 10 + b'\xff\xff' + address.packed


def _unpacked(raw):
    address = ipaddress.IPv6Address(raw)
    return str(address.ipv4_mapped or address)


def _pcp_request(local, protocol, internal, external, lifetime, nonce):
    # Common header, then the MAP body of RFC 6887 section 11.1.
    return (struct.pack('!BBHI', 2, 1, 0, lifetime) + _packed(local) + nonce
            + struct.pack('!B3xHH', _NUMBER[protocol], internal, external)
            + (b'\0' * 16 if ':' in local else _packed('0.0.0.0')))


def _pcp_answer(data, protocol, internal, nonce):
    """(port, address, lifetime), 'nat-pmp' for an old router, or None for a stray packet."""
    if len(data) >= 4 and data[0] != 2 and data[3] == 1:
        if data[0]:
            raise _Refused(1)
        return 'nat-pmp'
    if len(data) < 24 or data[:2] != b'\2\x81':
        return None
    if data[3]:
        # An error may carry a copy of the request. Match it when it does.
        if len(data) >= 60 and data[24:36] != nonce:
            return None
        raise _Refused(data[3])
    if (len(data) < 60 or data[24:36] != nonce or data[36] != _NUMBER[protocol]
            or int.from_bytes(data[40:42], 'big') != internal):
        return None
    return int.from_bytes(data[42:44], 'big'), _unpacked(data[44:60]), int.from_bytes(data[4:8], 'big')


def _pmp_answer(data, operation, internal=None):
    if len(data) < 8 or data[0] or data[1] != 128 + operation:
        return None
    result = int.from_bytes(data[2:4], 'big')
    if result:
        raise _Refused(result)
    if not operation:
        return str(ipaddress.IPv4Address(data[8:12])) if len(data) >= 12 else None
    if len(data) < 16 or int.from_bytes(data[8:10], 'big') != internal:
        return None
    return struct.unpack('!HI', data[10:16])


# UPnP. Every address comes from the network, so it must belong to the answering router.

def _tag(element):
    return element.tag.rpartition('}')[2]


def _xml(data):
    if len(data) > _MAX_XML or b'\0' in data or b'<!' in data.replace(b'<!--', b''):
        raise ValueError                    # No DOCTYPE, so no entity expansion.
    return ElementTree.fromstring(data)


def _http(method, url, body=None, headers=None, source=None):
    parts, headers = urlsplit(url), dict(headers or {})
    if ':' in parts.hostname:               # The zone of a link-local address is only for this computer.
        headers['Host'] = f'[{parts.hostname.partition("%")[0]}]:{parts.port or 80}'
    connection = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=3.0,
                                            source_address=(source, 0) if source else None)
    try:
        path = (parts.path or '/') + ('?' + parts.query if parts.query else '')
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        return response.status, response.read(_MAX_XML + 1)
    finally:
        connection.close()


def _same_host(url, host):
    parts = urlsplit(url)
    if parts.scheme != 'http' or parts.hostname != host or parts.username is not None:
        raise ValueError
    return url


def _services(location, host):
    """{service type: control URL} of one device description."""
    status, data = _http('GET', _same_host(location, host))
    if status != 200:
        return {}
    root = _xml(data)
    base = next((e.text.strip() for e in root if _tag(e) == 'URLBase' and e.text), location)
    result = {}
    for service in (e for e in root.iter() if _tag(e) == 'service'):
        fields = {_tag(e): (e.text or '').strip() for e in service}
        kind = fields.get('serviceType', '')
        if kind in _SEARCH and fields.get('controlURL'):
            with suppress(ValueError):
                result.setdefault(kind, _same_host(urljoin(base, fields['controlURL']), host))
    return result


def _soap(url, service, action, source=None, /, **arguments):
    body = ''.join(f'<{key}>{escape(str(value))}</{key}>' for key, value in arguments.items())
    status, data = _http('POST', url, (
        '<?xml version="1.0"?>\r\n<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
        f'<u:{action} xmlns:u="{service}">{body}</u:{action}></s:Body></s:Envelope>\r\n').encode(), {
            'Content-Type': 'text/xml; charset="utf-8"', 'SOAPAction': f'"{service}#{action}"'}, source)
    values = {_tag(e): (e.text or '').strip() for e in _xml(data).iter()} if data else {}
    if status != 200:
        code = values.get('errorCode', '')
        raise _Refused(int(code) if code.isascii() and code.isdigit() else status)
    return values


class PortMap:
    """Rules of one sharing session. Methods block for a few seconds at most, `cancel` ends a wait."""

    def __init__(self, journal=None, *, gateways=None, stun=None, timeout=2.0, lifetime=LIFETIME,
                 pmp_port=_PMP_PORT, ssdp=_SSDP, clock=time.time):
        self.journal = Path(journal) if journal else None
        self.gateways = gateways
        self.stun, self.timeout, self.lifetime = stun, timeout, lifetime
        self.pmp_port, self.ssdp, self.clock = pmp_port, ssdp, clock
        self.mappings: list[Mapping] = []
        self._due = self._lease = None          # Two spans of the wall clock: until the next look, until the end.
        self._igd, self._stale = None, []
        self._cancelled, self._removing = threading.Event(), False
        self._lock = threading.RLock()

    def cancel(self):
        """Stop `open`. The rules created so far are removed by it."""
        self._cancelled.set()

    def open(self, wanted) -> Opened:
        """Open `(protocol, internal port, preferred external port)` items on one address.

        The first item is required. A later one that the router declines becomes
        a note such as 'udp_not_opened'. Raises 'carrier_nat' when the router's
        own outside address is not public and there is no IPv6 either.
        """
        wanted = [(p, int(i), int(e)) for p, i, e in wanted]
        if not wanted or any(p not in _NUMBER or not (0 < i < 65536 and 0 < e < 65536) for p, i, e in wanted):
            raise UnblockError('invalid_port')
        with self._lock:
            if self.mappings:
                raise UnblockError('already_open')
            self._cancelled.clear()
            self._igd = None
            gateways = default_gateways() if self.gateways is None else self.gateways
            try:
                try:
                    result = self._open_ipv4(gateways.get(4), wanted)
                except UnblockError as exc:
                    if exc.code == 'cancelled':
                        raise
                    self._undo()
                    result = self._open_ipv6(gateways.get(6), wanted, exc)
            except BaseException:
                self._undo()
                raise
            self._schedule()
            return result

    def look(self):
        """What the router and an outside server tell about the way in. No port is opened and no rule is made.

        `kind` is the outside address of the router as `address_kind` calls it, or None when the router keeps silent.
        `method` is the protocol by which it would open a port.
        """
        with self._lock:
            self._cancelled.clear()
            self._igd = None
            gateway = (default_gateways() if self.gateways is None else self.gateways).get(4)
            local = local_address(gateway) if gateway else None
            method = kind = address = None
            services = {}
            if local and address_kind(local) == 'public':
                method, kind, address = 'direct', 'public', local
            elif local:
                with suppress(*_BROKEN):
                    method, address, kind = self._look_pmp(gateway, local)
                with suppress(*_BROKEN):
                    services = self._discover(gateway, local)
                for service in (_IGD + name for name in _WAN):
                    if kind == 'public' or service not in services:
                        continue
                    method = method or 'upnp'
                    with suppress(_Refused, *_BROKEN):
                        answer = _soap(services[service], service, 'GetExternalIPAddress').get('NewExternalIPAddress', '')
                        # A second uplink may be the working one, and `none` says less than any other answer.
                        if kind in (None, 'none') or address_kind(answer) == 'public':
                            address, kind = answer, address_kind(answer)
            seen = stun_address(self.stun) if self.stun else None
            tunnel = tunnelled(local)
            if gateway is None and self.gateways is None and seen:
                current = local_address('192.0.2.1')
                if current and address_kind(current) != 'public':
                    tunnel = True
            return dict(router=bool(local), local=local, method=method, kind=kind, address=address,
                        seen=seen, tunnel=tunnel,
                        ipv6=ipv6_address() is not None, pinhole=_IGD + _PINHOLE in services)

    def _look_pmp(self, gateway, local):
        """(method, address, kind) by the one question of NAT-PMP that changes nothing."""
        def parse(data):
            # A router that knows only the newer PCP says so. It names the address together with a rule, not before.
            return 'pcp' if len(data) >= 4 and data[0] == 2 and data[3] == 1 else _pmp_answer(data, 0)
        try:
            found = self._udp(gateway, local, b'\0\0', parse, self.timeout / 2)
        except _Refused as exc:
            return (None, None, 'none') if exc.code == 3 else (None, None, None)
        if found in (None, 'pcp'):
            return found, None, None
        return 'nat-pmp', found, address_kind(found)

    def _open_ipv4(self, gateway, wanted):
        if gateway is None:
            raise UnblockError('no_router')
        local = local_address(gateway)
        if local is None:
            raise UnblockError('no_router')
        if address_kind(local) == 'public':
            # A server or a modem in bridge mode: nothing stands in front of this computer.
            self.mappings = [Mapping(p, i, i, local, 'direct', confirmed=False) for p, i, _ in wanted]
            return Opened(local, tuple(self.mappings))
        refused = None
        for method in (self._pcp, self._pmp, self._upnp):
            try:
                first = method(gateway, local, *wanted[0])
            except _Refused as exc:
                if method == self._pmp and exc.code == 3:   # The router itself has no usable outside address.
                    refused = UnblockError('carrier_nat', 'none')
                refused = refused or UnblockError('router_refused')
                continue
            except _BROKEN:
                continue
            if first is None:
                continue
            self._remember(first)
            kind = address_kind(first.address)
            if kind != 'public':
                raise UnblockError('carrier_nat', kind)
            seen = stun_address(self.stun) if self.stun else None
            if seen and seen != first.address:
                raise UnblockError('carrier_nat', 'translated')
            notes = []
            for item in wanted[1:]:
                try:
                    extra = method(gateway, local, *item)
                except (_Refused, *_BROKEN):
                    extra = None
                if extra is None or extra.address != first.address:
                    if extra is not None:
                        self._forget([extra])
                    notes.append(item[0] + '_not_opened')
                else:
                    self._remember(extra)
            return Opened(first.address, tuple(self.mappings), tuple(notes))
        raise refused or UnblockError('no_port_control')

    def _open_ipv6(self, gateway, wanted, reason):
        address = ipv6_address()
        if address is None:
            raise reason
        for protocol, internal, _ in wanted:
            found = None
            for method in ((self._pcp, self._pinhole) if gateway else (self._pinhole,)):
                with suppress(_Refused, *_BROKEN):
                    found = method(gateway, address, protocol, internal, internal)
                if found:
                    break
            # Without a rule the port works only if the router lets IPv6 in.
            self._remember(found or Mapping(protocol, internal, internal, address, 'direct', confirmed=False))
        return Opened(self.mappings[0].address, tuple(self.mappings), (reason.code,))

    def _stopped(self):
        return self._cancelled.is_set() and not self._removing

    def _udp(self, gateway, local, packet, parse, timeout=None):
        info = socket.getaddrinfo(gateway, self.pmp_port, type=socket.SOCK_DGRAM, flags=socket.AI_NUMERICHOST)[0]
        with socket.socket(info[0], socket.SOCK_DGRAM) as sock:
            if ':' in local:
                sock.bind((local, 0))       # PCP compares this with the address in the request.
            sock.connect(info[4])
            return _ask(sock, packet, parse, timeout or self.timeout, self._stopped)

    def _pcp(self, gateway, local, protocol, internal, external, *, lifetime=None, nonce=None):
        nonce = nonce or secrets.token_bytes(12)
        lifetime = self.lifetime if lifetime is None else lifetime
        found = self._udp(gateway, local, _pcp_request(local, protocol, internal, external, lifetime, nonce),
                          lambda data: _pcp_answer(data, protocol, internal, nonce))
        if found is None or found == 'nat-pmp':
            return None
        port, address, granted = found
        if lifetime and not (port and granted):
            return None
        return Mapping(protocol, internal, port, address, 'pcp', granted,
                       handle=dict(gateway=gateway, local=local, nonce=nonce.hex()))

    def _pmp(self, gateway, local, protocol, internal, external, *, lifetime=None):
        lifetime = self.lifetime if lifetime is None else lifetime
        address = None
        if lifetime:
            address = self._udp(gateway, local, b'\0\0', lambda data: _pmp_answer(data, 0), self.timeout / 2)
            if address is None:
                return None
        operation = 1 if protocol == 'udp' else 2
        found = self._udp(gateway, local, struct.pack('!BBHHHI', 0, operation, 0, internal, external, lifetime),
                          lambda data: _pmp_answer(data, operation, internal))
        if found is None:
            return None
        return Mapping(protocol, internal, found[0], address or '', 'nat-pmp', found[1],
                       handle=dict(gateway=gateway, local=local))

    def _discover(self, gateway, local):
        """Control URLs of the router, or {}. The answer must come from the router itself."""
        if self._igd is not None:
            return self._igd
        found, seen = {}, set()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            with suppress(OSError):
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local))
            sock.bind((local, 0))
            again = time.monotonic()
            deadline = again + self.timeout
            while (left := deadline - time.monotonic()) > 0 and len(seen) < 16:
                if self._stopped():
                    raise UnblockError('cancelled')
                if time.monotonic() >= again and not seen:
                    again += self.timeout / 3   # Wi-Fi loses multicast packets, so the question is repeated.
                    for target in _SEARCH:
                        sock.sendto((f'M-SEARCH * HTTP/1.1\r\nHOST: {_SSDP[0]}:{_SSDP[1]}\r\nMAN: "ssdp:discover"'
                                     f'\r\nMX: 1\r\nST: {target}\r\n\r\n').encode(), self.ssdp)
                sock.settimeout(min(left, .1))
                try:
                    data, (host, _) = sock.recvfrom(4096)
                except TimeoutError:
                    continue
                location = next((line.partition(b':')[2].strip().decode('ascii', 'replace')
                                 for line in data.split(b'\r\n') if line[:9].lower() == b'location:'), '')
                if host != gateway or not location or location in seen:
                    continue
                seen.add(location)
                with suppress(*_BROKEN):
                    for kind, url in _services(location, host).items():
                        found.setdefault(kind, url)
                if any(_IGD + name in found for name in _WAN):
                    break
        self._igd = found
        return found

    def _upnp(self, gateway, local, protocol, internal, external, known=None):
        services = self._discover(gateway, local)
        refused, empty = None, False
        for service in (_IGD + name for name in _WAN):
            if service not in services:
                continue
            url = services[service]
            try:
                address = _soap(url, service, 'GetExternalIPAddress').get('NewExternalIPAddress', '')
                kind = address_kind(address)
                if kind == 'none':
                    empty = True            # A disconnected uplink. Another one may work.
                    continue
                if kind != 'public':        # miniupnpd refuses every rule then, so look before asking.
                    raise UnblockError('carrier_nat', kind)
                port, lifetime = self._upnp_add(url, service, local, protocol, internal, external, known)
            except _Refused as exc:
                refused = exc
                continue
            return Mapping(protocol, internal, port, address, 'upnp', lifetime,
                           handle=dict(gateway=gateway, url=url, service=service, local=local))
        if refused:
            raise refused
        if empty:
            # DS-Lite: the router has IPv6 only and the provider translates IPv4.
            raise UnblockError('carrier_nat', 'none')
        return None

    def _upnp_add(self, url, service, local, protocol, internal, external, known=None):
        """(port, lifetime) of a new rule. `known` is the rule of ours that is being extended."""
        refused = None
        for port in (external, *_ORDINARY[:3], *(20000 + secrets.randbelow(40000) for _ in range(3))):
            if self._stopped():
                raise UnblockError('cancelled')
            owner = self._upnp_owner(url, service, protocol, port, known=known)
            if owner not in (None, (local, internal)):
                continue                    # Someone else's rule is never replaced.
            if owner and known and not known.lifetime:
                return port, 0              # A permanent rule in its place. Routers write it to flash.
            for lease in dict.fromkeys((self.lifetime, 0)):
                try:
                    _soap(url, service, 'AddPortMapping', NewRemoteHost='', NewExternalPort=port,
                          NewProtocol=protocol.upper(), NewInternalPort=internal, NewInternalClient=local,
                          NewEnabled=1, NewPortMappingDescription=NAME, NewLeaseDuration=lease)
                    return port, lease
                except _Refused as exc:
                    refused = exc
                    # Taken, or not allowed: miniupnpd answers 606 for a port below 1024. Another one may do.
                    # 725 allows permanent rules only, and old routers use other numbers for it.
                    if exc.code in (401, 606, 718, 729):
                        break
            if owner and known:
                return port, known.lifetime     # The router keeps the rule and only declines to write it again.
        raise refused or _Refused(718)

    @staticmethod
    def _upnp_owner(url, service, protocol, port, *, known=False, strict=False):
        """(client, internal port) of an existing rule, or None.

        A rule for this computer that was made by its owner has another description
        and gets the client 'other'. `known` skips this check for a rule of ours:
        some routers replace the description.
        """
        try:
            rule = _soap(url, service, 'GetSpecificPortMappingEntry', NewRemoteHost='', NewExternalPort=port,
                         NewProtocol=protocol.upper())
        except _Refused as exc:
            if strict and exc.code != 714:
                raise
            return None
        number = rule.get('NewInternalPort', '')
        ours = known or rule.get('NewPortMappingDescription') == NAME
        return rule.get('NewInternalClient') if ours else 'other', int(number) if number.isdigit() else 0

    def _pinhole(self, gateway, local, protocol, internal, _external):
        """The IPv6 firewall of an IGD version 2 router. SSDP itself is asked over IPv4."""
        router = (default_gateways() if self.gateways is None else self.gateways).get(4)
        address = router and local_address(router)
        service = _IGD + _PINHOLE
        url = self._discover(router, address).get(service) if address else None
        if url is None:
            return None
        # miniupnpd opens a pinhole only for the address that asks, so ask over IPv6 where possible.
        parts, refused = urlsplit(url), None
        for url, source in ((f'http://[{gateway}]:{parts.port or 80}{parts.path}', local), (url, None)):
            try:
                rule = _soap(url, service, 'AddPinhole', source, RemoteHost='', RemotePort=0, InternalClient=local,
                             InternalPort=internal, Protocol=_NUMBER[protocol], LeaseTime=self.lifetime)
            except (_Refused, *_BROKEN) as exc:
                refused = exc
                continue
            return Mapping(protocol, internal, internal, local, 'pinhole', self.lifetime, handle=dict(
                gateway=gateway, url=url, source=source, service=service, ident=rule.get('UniqueID', '')))
        raise refused

    # Renewal and removal.

    def _schedule(self):
        # A permanent rule is looked at as well: the router may have been restarted.
        now, leases = self.clock(), [m.lifetime or self.lifetime for m in self.mappings if m.method != 'direct']
        self._due = (now, now + min(min(leases) / 2, _CHECK)) if leases else None
        self._lease = (now, now + min(leases)) if leases else None

    def _passed(self, span):
        """Wall clock on purpose: a monotonic one may stand still while the computer sleeps."""
        return span is not None and not span[0] <= self.clock() < span[1]

    @property
    def renewal_due(self):
        return self._passed(self._due)

    def renew(self):
        """Extend every rule. Returns `(old, new)` pairs whose address or port changed.

        A restarted router may hand out another address, and then earlier invites
        stop working. A rule that could not be extended stays in the list and is
        asked for again at the next call.
        """
        with self._lock:
            changed, failed = [], False
            self._cancelled.clear()             # A `cancel` that came after `open` had ended.
            self._igd = None
            for index, old in enumerate(self.mappings):
                if old.method == 'direct':
                    continue
                try:
                    new = self._extend(old)
                except (_Refused, UnblockError, *_BROKEN):
                    new = None
                if new is None:
                    failed = True
                    continue
                self.mappings[index] = new
                if (new.address, new.external_port) != (old.address, old.external_port):
                    changed.append((old, new))
            if failed:
                self._due = self.clock(), self.clock() + 60     # `_lease` still tells when the port is lost.
            else:
                self._schedule()
            self._save()
            return changed

    def moved(self):
        """True when `open` is needed again: another network, a lost rule or nothing open."""
        if not self.mappings:
            return True
        # The router stopped answering and the rule ran out, or the address is another one.
        rule, lost = self.mappings[0], self._passed(self._lease)
        if ':' in rule.address:
            return lost or ipv6_address() != rule.address
        gateway = (default_gateways() if self.gateways is None else self.gateways).get(4)
        # Offline there is nothing better to open yet.
        return gateway is not None and (lost or local_address(gateway) != rule.handle.get('local', rule.address))

    def _extend(self, rule):
        handle, item = rule.handle, (rule.protocol, rule.internal_port, rule.external_port)
        if rule.method == 'pcp':
            return self._pcp(handle['gateway'], handle['local'], *item, nonce=bytes.fromhex(handle['nonce']))
        if rule.method == 'nat-pmp':
            return self._pmp(handle['gateway'], handle['local'], *item)
        try:
            if rule.method == 'pinhole':
                _soap(handle['url'], handle['service'], 'UpdatePinhole', handle['source'],
                      UniqueID=handle['ident'], NewLeaseTime=self.lifetime)
                return rule
            address = _soap(handle['url'], handle['service'], 'GetExternalIPAddress').get('NewExternalIPAddress', '')
            if address_kind(address) != 'public':       # Unknown for now, or a reason to open everything again.
                return None if address_kind(address) == 'none' else replace(rule, address=address)
            port, lifetime = self._upnp_add(handle['url'], handle['service'], handle['local'], *item, known=rule)
            return replace(rule, external_port=port, address=address, lifetime=lifetime)
        except (_Refused, *_BROKEN):
            # A restarted router has no pinhole any more and often another control address.
            if rule.method == 'pinhole':
                return self._pinhole(handle['gateway'], rule.address, *item)
            return self._upnp(handle['gateway'], handle['local'], *item, known=rule)

    def _remove(self, rule):
        """Delete one of our rules. True when it is gone."""
        handle, item = rule.handle, (rule.protocol, rule.internal_port)
        try:
            if rule.method == 'pcp':
                return self._pcp(handle['gateway'], handle['local'], *item, 0, lifetime=0,
                                 nonce=bytes.fromhex(handle['nonce'])) is not None
            if rule.method == 'nat-pmp':
                return self._pmp(handle['gateway'], handle['local'], *item, 0, lifetime=0) is not None
            if rule.method == 'pinhole':
                _soap(handle['url'], handle['service'], 'DeletePinhole', handle['source'], UniqueID=handle['ident'])
            elif rule.method == 'upnp':
                owner = self._upnp_owner(handle['url'], handle['service'], rule.protocol, rule.external_port,
                                         known=True, strict=True)
                if owner == (handle['local'], rule.internal_port):
                    _soap(handle['url'], handle['service'], 'DeletePortMapping', NewRemoteHost='',
                          NewExternalPort=rule.external_port, NewProtocol=rule.protocol.upper())
            return True
        except _Refused as exc:
            return exc.code in (8, 704, 714)    # There is no such rule any more. 8 is PCP in miniupnpd.
        except (KeyError, TypeError, *_BROKEN):
            return False

    def _forget(self, rules):
        """Remove rules, which a `cancel` does not interrupt. What stays is kept in the journal."""
        self._removing = True
        try:
            left = [rule for rule in rules if rule.method != 'direct' and not self._remove(rule)]
        finally:
            self._removing = False
        self._stale = (self._stale + left)[-16:]
        return left

    def _undo(self):
        rules, self.mappings, self._due, self._lease = self.mappings, [], None, None
        left = self._forget(rules)
        self._save()
        return left

    def close(self):
        """Close every port. Returns the rules the router did not confirm as removed."""
        with self._lock:
            return tuple(self._undo())

    def recover(self):
        """Remove rules left by a session that did not end normally. Returns how many are gone."""
        with self._lock:
            if self.mappings or self.journal is None:
                return 0
            rows = load_private(self.journal, [])
            if type(rows) is not list:
                raise UnblockError('storage_failed')
            try:
                stale = [Mapping(**row) for row in rows]
            except TypeError:
                raise UnblockError('storage_failed') from None
            self._stale = []
            self._forget(stale)
            # A lease ends without an answer from a router that is no longer there.
            self._stale = [rule for rule in self._stale if not rule.lifetime]
            self._save()
            return len(stale) - len(self._stale)

    def _remember(self, rule):
        self.mappings.append(rule)
        self._save()

    def _save(self):
        if self.journal is not None:
            save_private(self.journal, [asdict(rule) for rule in (*self._stale, *self.mappings)
                                        if rule.method != 'direct'])
