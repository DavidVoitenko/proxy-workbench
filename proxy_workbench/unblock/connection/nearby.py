"""One-shot, link-scoped DNS-SD and SSDP for the desktop TUN."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, suppress
from dataclasses import dataclass, replace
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

from proxy_workbench.base.local_network import route_addresses
from ..nodes.model import UnblockError


MULTICAST_ROUTES = ('224.0.0.0/4', '255.255.255.255/32', 'ff02::/16')
# Exclude CGNAT (100.64.0.0/10), TUN/fake-ip (198.18.0.0/15), and fc00::/7 (overlaps Mihomo IPv6 TUN/fake-ip).
HOME_ROUTES = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16', *MULTICAST_ROUTES, 'fe80::/10')
_GROUPS = {4: ('224.0.0.251', '239.255.255.250'), 6: ('ff02::fb', 'ff02::c')}
_PRIVATE = tuple(map(ipaddress.ip_network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16',
                                           '169.254.0.0/16', 'fe80::/10', 'fc00::/7')))
_SERVICES = {
    '_googlecast._tcp': 'cast', '_airplay._tcp': 'airplay', '_raop._tcp': 'airplay',
    '_ipp._tcp': 'printer', '_ipps._tcp': 'printer', '_printer._tcp': 'printer',
    '_pdl-datastream._tcp': 'printer',
    '_rtsp._tcp': 'camera', '_hap._tcp': 'home', '_matter._tcp': 'home', '_home-assistant._tcp': 'home',
}
_PTR = {tuple((name + '.local').encode().split(b'.')): kind for name, kind in _SERVICES.items()}
_LIMIT = 8192


def configure(config, options):
    """The privileged helper builds this same profile. Its wall uses direct_private too."""
    from ..nodes import profile
    if not options.tun or options.gateway or options.desync_port and (options.mode == 'blocked' or options.fragment):
        # In this mode the helper cannot install the wall.
        raise UnblockError('kill_switch_unavailable')
    # A multicast question is not a reason to send DNS to the router, even for .local.
    config['dns'] = profile._dns(replace(options, direct_private=False, near_dns=()))
    first = ['DST-PORT,53,REJECT']
    if options.direct_private:
        # No DIRECT rule for discovery UDP. Mihomo reuses a socket's first outbound for later destinations.
        outside = config['tun'].setdefault('route-exclude-address', [])
        for net in HOME_ROUTES:
            if net not in outside:
                outside.append(net)
    else:
        # Even a later direct-app or "only these sites" rule must not undo isolation.
        first.extend(f'DOMAIN-SUFFIX,{name},REJECT' for name in profile.LOCAL_NAMES)
        first.extend(f'IP-CIDR{"6" if ":" in net else ""},{net},REJECT,no-resolve' for net in profile.PRIVATE_NETWORKS)
    config['rules'][:0] = first


def _private(text):
    try:
        address = ipaddress.ip_address(text)
        return any(address in net for net in _PRIVATE)
    except ValueError:
        return False


@dataclass(frozen=True, repr=False)
class Link:
    index: int
    four: str
    six: str
    sign: str


def _link(service):
    """Use the same routes outside the TUN as its supervisor. No hostname lookup or packet."""
    from . import elevated
    from ..nodes import profile
    from ..servers.portmap import local_address
    sources = route_addresses()
    four = next((ip for ip in sources if ':' not in ip and _private(ip)), '')
    source = four or next((ip for ip in sources if ':' in ip and not ip.startswith('fdfe:dcba:9876:')), '')
    if not source:
        return None
    family = socket.AF_INET if four else socket.AF_INET6
    try:
        if sys.platform == 'linux':
            name = elevated._linux_link(family, source)
            if not name or elevated._tunnel(name):
                return None
            index = socket.if_nametoindex(name)
        else:
            index = elevated._card(family, source)
            name = socket.if_indextoname(index)
        if index <= 0 or name == profile.DEVICE or elevated._TUNNEL.match(name):
            return None
        six = local_address(f'ff02::fb%{index}') or ''
        if not six or not ipaddress.IPv6Address(six).is_link_local:
            six = ''
        place = service.strange.read()
        if not (four or six) or service.options()['strange_on'] and not place.mine:
            return None
        return Link(index, four, six, place.sign if place.snapshot is not None else '')
    except (OSError, ValueError, LookupError):
        return None


def _question(labels, number):
    name = b''.join(bytes([len(label)]) + label for label in labels) + b'\0'
    # Ephemeral source port + QU bit (0x8001) asks RFC 6762 responders for a unicast reply directly.
    # Leave the system's 5353 socket alone.
    return struct.pack('!6H', number, 0, 1, 0, 0, 0) + name + struct.pack('!HH', 12, 0x8001)


def _name(data, offset):
    """Decode a DNS name with bounded expansion and backward pointers only."""
    labels, end, size = [], None, 0
    for _ in range(64):
        length = data[offset]
        offset += 1
        if not length:
            return tuple(labels), end or offset
        if length >= 192:
            target = ((length & 63) << 8) | data[offset]
            if not 12 <= target < offset - 1:
                break
            end = end or offset + 1
            offset = target
        else:
            size += length + 1
            if length > 63 or size > 254:
                break
            labels.append(data[offset:offset + length].lower())
            offset += length
    raise ValueError


def _mdns(data):
    kinds = set()
    try:
        number, flags, questions, answers, _, _ = struct.unpack_from('!6H', data)
        if flags & 0xfa0f != 0x8000 or questions > 16 or not 1 <= answers <= 64 or number > len(_PTR):
            return set()
        at = 12
        for _ in range(questions):
            _, at = _name(data, at)
            at += 4
        for _ in range(answers):
            name, at = _name(data, at)
            kind, cls, ttl, length = struct.unpack_from('!HHIH', data, at)
            at += 10
            end = at + length
            if end > len(data):
                return set()
            if kind == 12 and cls & 0x7fff == 1 and ttl and name in _PTR:
                target, after = _name(data, at)
                # Accept single- or multi-label instance names ending with the queried PTR service name.
                if (after == end and len(target) > len(name) and target[-len(name):] == name
                        and (not number or tuple(_PTR)[number - 1] == name)):
                    kinds.add(_PTR[name])
            at = end
    except (ValueError, IndexError, struct.error):
        return set()
    return kinds


def _ssdp(data):
    # Never fetch LOCATION or display strings supplied by a device.
    head, separator, _ = data.partition(b'\r\n\r\n')
    status, *lines = head.split(b'\r\n')
    if not separator or status.strip().upper() not in (b'HTTP/1.1 200 OK', b'HTTP/1.0 200 OK') or len(lines) > 64:
        return set()
    fields = {key.strip().lower(): value.strip().lower() for line in lines for key, _, value in [line.partition(b':')]}
    target = fields.get(b'st', b'')
    if not fields.get(b'usn', b'').startswith(b'uuid:') or not target:
        return set()
    for part, category in ((b'dial-multiscreen', 'cast'), (b'chromecast', 'cast'),
                           (b'airplay', 'airplay'), (b'rtsp', 'camera'), (b'homekit', 'home'),
                           (b'printer', 'printer'), (b'printbasic', 'printer'), (b'ipp', 'printer'),
                           (b'camera', 'camera'), (b'onvif', 'camera'),
                           (b'networkvideotransmitter', 'camera'), (b'mediarenderer', 'media'),
                           (b'light', 'home'), (b'basicevent', 'home')):
        if part in target:
            return {category}
    return {'other'}


def _open(stack, link, version):
    four = version == 4
    sock = stack.enter_context(socket.socket(socket.AF_INET if four else socket.AF_INET6, socket.SOCK_DGRAM))
    sock.setblocking(False)
    if four:
        sock.bind((link.four, 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(link.four))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
    else:
        sock.bind((link.six, 0, 0, link.index))
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_IF, link.index)
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_HOPS, 1)
    return sock


def discover(link, stopped):
    """Only counts and known service types leave here. One deadline and packet budget across both families."""
    seen, kinds, readers = set(), set(), {}
    with ExitStack() as stack:
        for version, local in ((4, link.four), (6, link.six)):
            if not local or stopped():
                continue
            try:
                sock = _open(stack, link, version)
            except OSError:
                continue
            mdns, ssdp = _GROUPS[version]
            host = ssdp if version == 4 else f'[{ssdp}]'
            scope = () if version == 4 else (0, link.index)
            search = (f'M-SEARCH * HTTP/1.1\r\nHOST: {host}:1900\r\nMAN: "ssdp:discover"\r\n'
                      'MX: 1\r\nST: ssdp:all\r\n\r\n').encode('ascii')
            queries = [(_question(labels, i), (mdns, 5353, *scope)) for i, labels in enumerate(_PTR, 1)]
            for data, target in [*queries, (search, (ssdp, 1900, *scope))]:
                if stopped():
                    break
                with suppress(OSError):
                    sock.sendto(data, target)
                    readers[sock] = version
        sent = bool(readers)
        deadline = time.monotonic() + 1.6
        for _ in range(256):
            left = deadline - time.monotonic()
            if not readers or stopped() or left <= 0:
                break
            ready = select.select(list(readers), [], [], min(.1, left))[0]
            for sock in ready:
                try:
                    data, peer = sock.recvfrom(_LIMIT + 1)
                except OSError:
                    readers.pop(sock)
                    continue
                address = peer[0].partition('%')[0]
                if len(data) > _LIMIT or address in (link.four, link.six) or not _private(address):
                    continue
                if readers[sock] == 6 and peer[3] not in (0, link.index):
                    continue
                found = _mdns(data) if peer[1] == 5353 else _ssdp(data)
                if found:
                    seen.add(address)
                    kinds.update(found)
    return dict(reason='found' if seen else 'quiet' if sent else 'blocked', count=len(seen), kinds=sorted(kinds))


# Only the refusal is saved. A home exception belongs to one session, never to a router name alone.
_NET_PRINTER_URI = re.compile(
    r'\b((?:ipps?|socket|lpd|dnssd|https?|smb|bjnp)://[^\s"\']+|[a-z]+:/net/[^\s"\']+)',
    re.IGNORECASE,
)
_LOOPBACK_HOST = re.compile(r'://(?:localhost|127\.\d+\.\d+\.\d+|\[::1\])(?::|/|$)', re.IGNORECASE)


def _is_network_printer_uri(uri):
    if not uri or _LOOPBACK_HOST.search(uri):
        return False
    return bool(_NET_PRINTER_URI.search(uri))


def _printer_uris():
    """Read-only local CUPS / Windows registry inspection for configured network printers.

    Sends no network packets and never returns printer names or addresses outside this module.
    """
    uris = []
    if sys.platform in ('linux', 'darwin'):
        conf = Path('/etc/cups/printers.conf')
        with suppress(OSError):
            for line in conf.read_text(encoding='utf-8', errors='replace').splitlines():
                stripped = line.strip()
                if stripped.lower().startswith('deviceuri '):
                    uris.append(stripped.split(None, 1)[1].strip())
        if not uris and (lpstat := shutil.which('lpstat')):
            with suppress(OSError, subprocess.SubprocessError):
                done = subprocess.run(
                    [lpstat, '-v'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    timeout=2, env=dict(os.environ, LC_ALL='C'))
                if done.returncode == 0:
                    text = done.stdout[:65536].decode('utf-8', 'replace')
                    for match in _NET_PRINTER_URI.finditer(text):
                        uris.append(match.group(1))
    elif sys.platform == 'win32':
        with suppress(OSError, ImportError):
            import winreg
            base = r'SYSTEM\CurrentControlSet\Control\Print\Monitors'
            for sub in (r'Standard TCP/IP Port\Ports', r'WSD Port\Ports'):
                with suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f'{base}\\{sub}') as key:
                    count = winreg.QueryInfoKey(key)[0]
                    for idx in range(min(count, 64)):
                        with suppress(OSError):
                            name = winreg.EnumKey(key, idx)
                            if name.lower() not in ('ports', 'localhost', '127.0.0.1', '::1'):
                                uris.append(f'socket://{name}')
    return uris


def has_network_printer(*, uri_reader=None):
    """True if this computer has at least one configured non-loopback network printer."""
    uris = _printer_uris() if uri_reader is None else uri_reader()
    return any(_is_network_printer_uri(uri) for uri in uris)


def printer_hint(service, *, uri_reader=None):
    """Single-hint status for the Internet page when a configured network printer is closed by VPN."""
    connection = service.connection
    current_mode = mode(service)
    if (service.extra.get('gateway') or not connection.captured() or not connection._card
            or not connection._card.direct_private or not connection.steady()
            or connection.holding or _protected(service) or current_mode != 'normal'):
        return dict(show=False)
    if not has_network_printer(uri_reader=uri_reader):
        return dict(show=False)
    return dict(show=True, mode=current_mode, can_open=True)


def status(service, *, uri_reader=None):
    """Payload returned by `nearby.status`."""
    return dict(mode=mode(service), printer_hint=printer_hint(service, uri_reader=uri_reader))


def mode(service):
    saved = service.private.get('nearby_closed', False)
    home = getattr(service.connection.session, 'nearby_home', None)
    return 'closed' if saved or home is False else 'home' if home else 'normal'


def _protected(service, settings=None):
    settings = service.connection.settings if settings is None else settings
    return (service.promise.hidden_wish() or service.guard.holds or settings.get('hide_address')
            or settings.get('shield', 'one') != 'one' or settings.get('chain') or settings.get('pairs')
            or settings.get('only') in ('double', 'sealed', 'tor') or settings.get('strict_network')
            or service.options().get('strict_network'))


def option_updates(service, settings):
    """Extra profile options for `Connection.options`; empty when in normal mode."""
    if not settings.get('device') or service.extra.get('gateway'):
        return {}
    local = mode(service)
    if local == 'normal':
        return {}
    return dict(nearby=True, direct_private=local == 'home' and not _protected(service, settings))


def _reason(service):
    connection = service.connection
    if mode(service) == 'closed':
        return 'closed'
    if _protected(service):
        return 'protected'
    if service.extra.get('gateway') or not connection.captured() or not connection._card:
        return 'device'
    if not connection.steady() or connection.holding or not connection.session.state().get('current'):
        return 'offline'
    if not connection._card.direct_private:
        return 'closed'
    return ''


async def check(service, job, agree):
    from ..service.jobs import blocking
    if not agree:
        raise UnblockError('confirm_required')
    if reason := _reason(service):
        return dict(reason=reason)
    connection = service.connection
    session = connection.session
    link = await blocking(_link, service)
    if not link:
        return dict(reason='network')

    def stopped():
        return job.stopped() or connection.session is not session or bool(_reason(service))

    if stopped():
        return dict(reason='changed')
    result = await blocking(discover, link, stopped)
    if stopped() or link != await blocking(_link, service) or stopped():
        return dict(reason='changed')
    current = mode(service)
    blockers = []
    if current == 'normal':
        blockers.append('vpn_routes')
        if not link.sign:
            blockers.append('router_unknown')
    if result['reason'] == 'blocked':
        blockers.append('firewall')
    elif result['reason'] == 'quiet' and current == 'home':
        blockers.append('lan_isolation')
    can_fix = current == 'normal' and bool(link.sign)
    if can_fix:
        job.answer = dict(confirm=service.confirm.issue('nearby', (session, link)))
    return dict(result, blockers=blockers, can_fix=can_fix)


async def _apply(service, choice, home=None):
    """Reload the existing card under the same lock as a server change."""
    from ..service.jobs import blocking
    connection = service.connection
    session = connection.session
    closed = choice == 'closed'
    saved = service.private.get('nearby_closed', False)
    if choice != 'away':
        service.private.set(nearby_closed=closed or None)
    if not connection.captured():
        return
    previous = session.kill_switch
    card = connection._card
    try:
        if not card or service.extra.get('gateway') or service.extra.get('direct_private') is False:
            raise UnblockError('device_unavailable')
        options = dict(nearby=choice != 'normal', direct_private=choice in ('normal', 'home'))
        session.kill_switch = options['nearby'] or connection._card_closes(ordinary=True)
        await blocking(session.change, **options)
        connection._card = replace(card, **options)
        session.nearby_home = False if choice == 'away' else home
    except BaseException:
        session.kill_switch = previous
        service.private.set(nearby_closed=saved or None)
        raise


async def change(service, choice, agree, confirm):
    from ..service.jobs import blocking
    if choice not in ('home', 'closed', 'normal'):
        raise UnblockError('invalid_request')
    if not agree:
        raise UnblockError('confirm_required')
    connection = service.connection
    if connection.starting or connection.stopping or connection._turn.locked():
        raise UnblockError('busy')
    home = None
    if choice == 'home':
        session, home = service.confirm.take('nearby', confirm)
        if _reason(service) or mode(service) != 'normal' or session is not connection.session:
            return dict(reason='changed')
        if home != await blocking(_link, service) or _reason(service) or session is not connection.session:
            return dict(reason='changed')
    if choice == 'normal' and connection.captured():
        if _protected(service):
            return dict(reason='protected')
        if not connection.steady() or connection.holding:
            return dict(reason='offline')
    async with connection._turn:
        # Once the helper has started, cancellation must not separate its rules from our state.
        task = asyncio.create_task(_apply(service, choice, home))
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            raise
    return dict(reason=choice)


async def watch(service):
    """The existing service tick revokes a temporary exception, never grants one."""
    from ..service.jobs import blocking
    connection = service.connection
    session = connection.session
    home = getattr(session, 'nearby_home', None)
    if not home or not connection.captured() or connection._turn.locked():
        return
    if not _reason(service) and home == await blocking(_link, service):
        return
    async with connection._turn:
        if session is connection.session and session.nearby_home is home and connection.captured():
            await _apply(service, 'away')
