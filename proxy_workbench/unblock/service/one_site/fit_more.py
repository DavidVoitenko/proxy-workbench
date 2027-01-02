"""Extra checks for voice calls, CapCut/video services, and per-site pinned servers.

* Calls (Telegram, WhatsApp, Discord, Zoom): checks UDP via authenticated SOCKS5
  UDP ASSOCIATE + STUN Binding Requests and official signaling endpoints through
  the selected server only, without accounts. Never falls back to a direct path.
* Media (CapCut templates and video services / catalog URLs): checks the service
  through the same verdict codes as `sites.py`.
* Pinned server per site (`service.pins`): off by default. Keeps the chosen site
  on one server; when that server disappears or breaks rules, the site waits on
  REJECT and the user is asked (wait / switch / unpin) instead of switching silently.
"""
from __future__ import annotations

import asyncio
from contextlib import nullcontext, suppress
from dataclasses import dataclass
import ipaddress
import os
import re
import socket
import struct
import threading
import time
from urllib.parse import urlsplit

from proxy_workbench.base.i18n import tr
from proxy_workbench.proxies.checks import ai_services
from proxy_workbench.unblock.diagnosis import blocked_sites, diagnose_net
from proxy_workbench.unblock.nodes import public_nodes
from proxy_workbench.unblock.nodes.model import UnblockError, host as clean_host
from proxy_workbench.unblock.nodes.profile import carries_udp, is_local, proven
from proxy_workbench.unblock.terminal.shared import say
from proxy_workbench.unblock.terminal.texts import TEXT
from proxy_workbench.unblock.ways import stun
from . import fit
from .. import rules as service_rules, sites
from ..jobs import action, blocking, job
from ..rules import avoided


_ID = re.compile(r'[0-9a-f]{16}')
_MAX_PINS = 20
_CALL_BATCH = 4
_CALL_LIMIT = 12
_CALL_BUDGET = 15.0
_MEDIA_TOGETHER = 6
_MAX_STUN_BYTES = 32768
_MAX_PATH = 512
_MAX_URL = 2048

# Cloudflare error 1009: site owner blocked the country/region of this address.
_CF_COUNTRY = 'has banned the country or region your ip address is in'


# -- Part A: Voice calls (Telegram, WhatsApp, Discord, Zoom) ----------------

@dataclass(frozen=True)
class CallApp:
    id: str
    name: str
    udp_targets: tuple[tuple[str, int], ...]
    signal_targets: tuple[tuple[str, int, str, str | None], ...]
    ports_note: str


CALL_APPS = (
    CallApp(
        id='telegram',
        name='Telegram',
        udp_targets=(('stun.cloudflare.com', 3478), ('stun.l.google.com', 19302), ('stun.nextcloud.com', 3478)),
        # 149.154.167.51 is inside Telegram's official DC IPv4 range 149.154.160.0/20.
        signal_targets=(('web.telegram.org', 443, 'tls', '/'), ('149.154.167.51', 443, 'tcp', None)),
        ports_note='UDP 3478, 596-599, 1400; TCP 443 (149.154.160.0/20)',
    ),
    CallApp(
        id='whatsapp',
        name='WhatsApp',
        udp_targets=(('stun.cloudflare.com', 3478), ('stun.nextcloud.com', 3478), ('stun.l.google.com', 19302)),
        signal_targets=(('web.whatsapp.com', 443, 'tls', '/'), ('g.whatsapp.net', 443, 'tcp', None)),
        ports_note='UDP 3478, 49152-65535; TCP 443, 5222',
    ),
    CallApp(
        id='discord',
        name='Discord',
        udp_targets=(('stun.l.google.com', 19302), ('stun.cloudflare.com', 3478), ('stun.nextcloud.com', 3478)),
        signal_targets=(('discord.com', 443, 'tls', '/api/v9/gateway'), ('gateway.discord.gg', 443, 'tcp', None)),
        ports_note='UDP 50000-65535, 3478; TCP 443',
    ),
    CallApp(
        id='zoom',
        name='Zoom',
        udp_targets=(('stun.cloudflare.com', 3478), ('stun.nextcloud.com', 3478), ('stun.l.google.com', 19302)),
        signal_targets=(('zoom.us', 443, 'tls', '/'), ('us02web.zoom.us', 443, 'tcp', None)),
        ports_note='UDP 3478-3479, 8801-8810; TCP 443',
    ),
)
_CALL_BY_ID = {spec.id: spec for spec in CALL_APPS}


def _socks5_relay(stream, login=None):
    """Open an RFC 1928 UDP ASSOCIATE relay, with RFC 1929 auth when `login` is given."""
    from ..truth import _exactly

    if login is not None:
        user, password = (str(item).encode('utf-8') for item in login)
        if not (0 < len(user) <= 255 and 0 < len(password) <= 255):
            raise OSError('login')
        stream.sendall(b'\x05\x01\x02')
        if _exactly(stream, 2) != b'\x05\x02':
            raise OSError('login')
        stream.sendall(b'\x01' + bytes([len(user)]) + user + bytes([len(password)]) + password)
        if _exactly(stream, 2) != b'\x01\x00':
            raise OSError('login')
    else:
        stream.sendall(b'\x05\x01\x00')
        if _exactly(stream, 2) != b'\x05\x00':
            raise OSError('login')
    stream.sendall(b'\x05\x03\x00\x01' + bytes(6))
    ver, code, _, kind = _exactly(stream, 4)
    if ver != 5 or code or kind not in (1, 4):
        raise OSError('refused')
    raw_host = _exactly(stream, 4 if kind == 1 else 16)
    port, = struct.unpack('!H', _exactly(stream, 2))
    address = socket.inet_ntop(socket.AF_INET if kind == 1 else socket.AF_INET6, raw_host)
    if address == '0.0.0.0':
        address = '127.0.0.1'
    elif address == '::':
        address = '::1'
    return address, port


def _socks5_udp_header(target_host, target_port):
    """Build RFC 1928 UDP encapsulation header; hostnames use ATYP=3 so proxy resolves them."""
    if not isinstance(target_port, int) or not 1 <= target_port <= 65535:
        raise ValueError('invalid_port')
    if not public_nodes.public_host(target_host):
        raise ValueError('invalid_host')
    try:
        ip = ipaddress.ip_address(target_host)
    except ValueError:
        name = target_host.encode('ascii')
        if not 1 <= len(name) <= 255:
            raise ValueError('invalid_host') from None
        return b'\x00\x00\x00\x03' + bytes([len(name)]) + name + struct.pack('!H', target_port)
    if ip.version == 4:
        return b'\x00\x00\x00\x01' + ip.packed + struct.pack('!H', target_port)
    return b'\x00\x00\x00\x04' + ip.packed + struct.pack('!H', target_port)


def socks5_stun(port, targets, *, login=None, line=None, timeout=3.0, rounds=3, max_bytes=_MAX_STUN_BYTES):
    """Send bounded STUN Binding Requests through a local SOCKS5 relay.

    Returns None when the local port or UDP relay cannot be opened, else a dict with
    `ok`, `delay_ms`, `ports`, `sent`, `got`. `line` is the socket for a server beside the connection: the core knows its
    datagrams by their port and not by the login, see `runtime_guests`.
    """
    from ..truth import _payload

    clean_targets = []
    for target_host, target_port in targets:
        with suppress(ValueError, UnicodeError):
            header = _socks5_udp_header(target_host, target_port)
            clean_targets.append((target_port, header))
    if not clean_targets or rounds <= 0 or timeout <= 0:
        return None
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=timeout) as stream:
            relay = _socks5_relay(stream, login=login)
            family = socket.AF_INET6 if ':' in relay[0] else socket.AF_INET
            with nullcontext(line) if line is not None else socket.socket(family, socket.SOCK_DGRAM) as line:
                asked = {}
                answered_ports = set()
                best_ms = None
                sent = 0
                got = 0
                read_bytes = 0
                end = time.monotonic() + timeout
                for turn in range(rounds):
                    if time.monotonic() >= end or read_bytes >= max_bytes:
                        break
                    for target_port, header in clean_targets:
                        if time.monotonic() >= end:
                            break
                        ident = os.urandom(12)
                        asked[ident] = (time.monotonic(), target_port)
                        line.sendto(header + stun.encode(stun.BINDING, stun.REQUEST, transaction=ident), relay)
                        sent += 1
                    pause = end if turn == rounds - 1 else min(end, time.monotonic() + timeout / max(rounds, 2))
                    while read_bytes < max_bytes:
                        left = pause - time.monotonic()
                        if left <= 0:
                            break
                        line.settimeout(left)
                        try:
                            packet, _ = line.recvfrom(2048)
                        except (TimeoutError, BlockingIOError):
                            break
                        read_bytes += len(packet)
                        with suppress(ValueError, IndexError, struct.error):
                            found = stun.decode(_payload(packet))
                            if (found.method, found.kind) == (stun.BINDING, stun.SUCCESS):
                                info = asked.pop(found.transaction, None)
                                if info is not None:
                                    sent_at, dst_port = info
                                    ms = max(1, int(round((time.monotonic() - sent_at) * 1000)))
                                    best_ms = ms if best_ms is None else min(best_ms, ms)
                                    answered_ports.add(dst_port)
                                    got += 1
                    if got:
                        break
                return dict(ok=got > 0, delay_ms=best_ms, ports=sorted(answered_ports), sent=sent, got=got)
    except OSError:
        return None


async def _probe_signal(network, targets, timeout):
    """Check official signaling endpoints through the proxy without credentials."""
    last_code = None
    for target_host, target_port, kind, path in targets:
        if not public_nodes.public_host(target_host) or target_port != 443:
            return False, 'site_unreachable'
        try:
            async with asyncio.timeout(timeout):
                if kind == 'tls':
                    visit = await network.visit(
                        target_host, 443, target_host, timeout=timeout,
                        ask=diagnose_net.Ask(path or '/', 'GET'),
                    )
                    code = sites.judge(visit)
                    if code is not None:
                        return False, code
                else:
                    outcome, stream = await network._open(target_host, target_port, timeout)
                    try:
                        if outcome != 'ok':
                            return False, 'site_unreachable'
                    finally:
                        if stream is not None:
                            stream.close()
        except (TimeoutError, OSError):
            return False, 'site_unreachable'
    return True, last_code


def _call_app_specs(app):
    key = (app or 'all').strip().lower()
    if key == 'all':
        return 'all', CALL_APPS
    spec = _CALL_BY_ID.get(key)
    if spec is None:
        raise UnblockError('unknown_service')
    return key, (spec,)


async def _check_calls_on(node, port, login, specs, timeout=3.0, line=None):
    """Return `(all_ok, rows, best_udp_ms)` for the given node and call apps."""
    if not carries_udp(node):
        rows = [
            dict(app=spec.id, name=spec.name, ok=False, udp=False, signal=None,
                 udp_ms=None, ports=[], code='udp_blocked')
            for spec in specs
        ]
        return False, rows, None
    udp_targets = tuple(dict.fromkeys(target for spec in specs for target in spec.udp_targets))
    network = fit._Through(port, login)
    stun_task = blocking(socks5_stun, port, udp_targets, login=login, line=line, timeout=timeout)
    signal_tasks = [_probe_signal(network, spec.signal_targets, timeout) for spec in specs]
    stun_res, *sig_results = await asyncio.gather(stun_task, *signal_tasks)
    udp_ok = bool(stun_res and stun_res.get('ok'))
    udp_ms = stun_res.get('delay_ms') if udp_ok else None
    udp_ports = stun_res.get('ports', []) if udp_ok else []
    rows = []
    for spec, (sig_ok, sig_code) in zip(specs, sig_results):
        ok = udp_ok and sig_ok
        code = None if ok else ('udp_blocked' if not udp_ok else (sig_code or 'site_unreachable'))
        rows.append(dict(
            app=spec.id, name=spec.name, ok=ok, udp=udp_ok, signal=sig_ok,
            udp_ms=udp_ms, ports=list(udp_ports), code=code,
        ))
    return all(row['ok'] for row in rows), rows, udp_ms


def _beside_calls(session, nodes, specs, required_sites, stopped):
    """Test call UDP/STUN + signaling + required sites on guest candidates without touching traffic."""
    from ..quality.test_call import own_line
    lines = {node.key: own_line() for node in nodes}

    async def check(rows):
        if stopped():
            return []

        async def one(way, port, user, password):
            node = way[0]
            login = (user, password)
            all_ok, _, udp_ms = await _check_calls_on(node, port, login, specs, timeout=3.0, line=lines[node.key])
            sites_ok = True
            if all_ok and required_sites:
                found = await fit._ask(fit._Through(port, login), required_sites, 4)
                sites_ok = all(name in found and found[name] is None for name in required_sites)
            return node, all_ok and sites_ok, udp_ms

        return await asyncio.gather(*(one(*row) for row in rows))

    try:
        return session.beside([(node,) for node in nodes], lambda rows: asyncio.run(check(rows)), lines)
    finally:
        for line in lines.values():
            line.close()


def _can_suggest_calls(settings):
    return not (
        settings.get('chain') or settings.get('pairs')
        or settings.get('only') in ('tor', 'double', 'sealed')
        or settings.get('shield', 'one') != 'one'
    )


@action('calls.apps')
def calls_apps(service):
    """Supported voice call checks and what they honestly measure."""
    return dict(
        all='all',
        services=[dict(id=spec.id, name=spec.name, ports=spec.ports_note) for spec in CALL_APPS],
        notes=[
            dict(
                id='scope',
                ru='Проверка идёт без аккаунта: проверяет UDP/STUN и официальные адреса связи через текущий сервер, но не сам звонок.',
                en='Checks run without an account: they test UDP/STUN and official signaling endpoints through the current server, not a live call.',
            ),
            dict(
                id='device',
                ru='Для звонков в отдельных программах нужен режим всего компьютера (VPN).',
                en='Desktop call apps need Whole computer (VPN) mode.',
            ),
        ],
    )


@job('calls.check', key='calls', app=(str, 'all'), switch=(bool, False))
async def calls_check(service, job, app, switch):
    """Check whether the connected server carries UDP and signaling for call apps, and offer or switch to another."""
    app_key, specs = _call_app_specs(app)
    connection = service.connection
    async with fit._held(service, changing=switch) as previous:
        session, generation, here = connection.session, connection.generation, service.exits.here()
        settings = dict(connection.settings)
        saved = service.options()
        ident = previous['id']
        old = service.find(ident)
        from proxy_workbench.unblock.nodes.profile import _under, site_rules
        reserved = site_rules(getattr(session, 'loaded', None))
        required_sites = tuple(site for site in service.sites.wanted(settings) if not _under(site, reserved))

        def changed(*, restoring=False):
            now = service.options()
            if (job.stopped() and not restoring or generation != connection.generation or session is not connection.session
                    or here != service.exits.here() or settings != connection.settings or service.auto.running
                    or (switch and service.private.get('selected'))
                    or reserved != site_rules(getattr(session, 'loaded', None))
                    or service.promise.options()['shield'] != 'one'
                    or any(now[key] != saved[key] for key in ('checked_only', 'avoid_countries', 'must_open', 'hide_address', 'site_countries'))
                    or (not settings.get('once') and settings['allow_public'] and not now['allow_public'])
                    or not restoring and (session.state()['current'] or {}).get('id') != ident):
                raise UnblockError('cancelled')

        changed()
        all_ok, rows, _ = await _check_calls_on(old, session.port, session.credentials(), specs, timeout=3.0)
        changed()
        result = dict(
            app=app_key,
            previous=ident,
            current=ident,
            ok=all_ok,
            device=bool(settings.get('device')),
            needs_device=not bool(settings.get('device')),
            scope='transport_and_signaling',
            apps=rows,
            suggested=None,
            changed=False,
            code=None if all_ok else 'no_calls_server',
        )
        if all_ok:
            return result
        if not switch and not _can_suggest_calls(settings):
            result['code'] = 'shield_on'
            return result
        if not switch and (service.private.get('selected') or settings['strategy'] == 'manual'):
            return result
        hours = service.hours.order()
        nodes = [node for node in fit._candidates(service, old, settings) if carries_udp(node)]
        nodes.sort(key=lambda node: (node.source != 'personal', not proven(node), hours.get(node.key[:16], 0)))
        nodes = service.sites._nearest(nodes, settings['country'], sites=required_sites)[:_CALL_LIMIT]
        end = time.monotonic() + _CALL_BUDGET
        tested_any, exit_code = False, None
        check_country = bool(settings.get('country') or service.options()['avoid_countries']
                             or settings.get('avoid_countries'))
        for start in range(0, len(nodes), _CALL_BATCH):
            changed()
            if time.monotonic() >= end:
                break
            part = nodes[start:start + _CALL_BATCH]
            if service.exits.needed(settings):
                try:
                    options = connection.options(settings, connection.bypass_port(), part)
                    part = await fit._finish(connection._proven(part, options, cached_address=True))
                except UnblockError as exc:
                    if exc.code in ('address_unknown', 'address_visible'):
                        exit_code = exit_code or exc.code
                        continue
                    raise
                if check_country:
                    kept = []
                    for node in part:
                        seen = service.exits.lately(node)
                        place = getattr(seen, 'country', None)
                        if (settings['country'] and place != settings['country']
                                and (place is not None or node.source == 'public')):
                            continue
                        if avoided(service, node.key[:16], place, settings):
                            continue
                        kept.append(node)
                    part = kept
                    if not part:
                        continue
            tested_any = True
            await blocking(service.shield.met.ask, part)
            changed()
            answers = await fit._finish(blocking(_beside_calls, session, part, specs, required_sites, job.stopped))
            changed()
            if answers is None:
                raise UnblockError('cancelled')
            passing = [(node, udp_ms) for node, ok, udp_ms in answers if ok]
            if not passing:
                continue
            passing.sort(key=lambda item: item[1] if item[1] is not None else 999999)
            best, best_ms = passing[0]
            result['suggested'] = dict(id=best.key[:16], name=best.name, udp_ms=best_ms)
            if not switch:
                result['code'] = None
                return result
            changed()
            eligible = {node.key for node in fit._candidates(service, old, settings)}
            if best.key not in eligible:
                continue
            state = await fit._finish(connection.swap([best], settings, changed))
            result.update(current=state['id'], changed=True, ok=True, code=None)
            return result
        if not tested_any and exit_code is not None:
            raise UnblockError(exit_code)
        return result


# -- Part B: CapCut (103) and Video Services (30) ---------------------------

@dataclass(frozen=True)
class MediaService:
    id: str
    name: str
    site: str
    hosts: tuple[str, ...]
    part: str
    aliases: tuple[str, ...]
    group: str
    captcha_re: str = ''
    country_re: str = ''
    refusal_re: str = ''

    def pattern(self):
        parts = [f'(?P<cf_country>{re.escape(_CF_COUNTRY)})']
        if self.country_re:
            parts.append(f'(?P<country>{self.country_re})')
        if self.captcha_re:
            parts.append(f'(?P<captcha>{self.captcha_re})')
        if self.refusal_re:
            parts.append(f'(?P<refusal>{self.refusal_re})')
        return re.compile('|'.join(parts), re.I)


MEDIA_SERVICES = (
    MediaService(
        id='capcut',
        name='CapCut',
        site='www.capcut.com',
        hosts=('www.capcut.com', 'capcut.com'),
        part='/templates',
        aliases=('capcut', 'capcut_templates'),
        group='app',
        country_re=(
            r'/unavailable\b|not available in your (?:country|region)|'
            r'unavailable in your (?:country|region)|region is not supported|'
            r'service is not available in your|currently unavailable in your|geo[- ]?restricted'
        ),
        refusal_re=r'access denied|request blocked|vpn or proxy',
    ),
    MediaService(
        id='youtube',
        name='YouTube',
        site='www.youtube.com',
        hosts=('www.youtube.com', 'youtube.com', 'm.youtube.com'),
        part='/watch?v=jNQXAC9IVRw',
        aliases=('youtube',),
        group='video',
        captcha_re=r"confirm you(?:'|’|&#39;|\\u2019)?re not a bot|sign in to confirm you|unusual traffic",
        country_re=r'not available in your country|not made this video available in your country',
    ),
    MediaService(
        id='netflix',
        name='Netflix',
        site='www.netflix.com',
        hosts=('www.netflix.com', 'netflix.com'),
        part='/title/80057281',
        aliases=('netflix',),
        group='video',
        country_re=r'not available in your country|netflix is not available|not available to watch in your',
        refusal_re=r'unblocker or proxy|using a vpn or proxy|\bm7111\b|\bnses-',
    ),
    MediaService(
        id='disney',
        name='Disney+',
        site='www.disneyplus.com',
        hosts=('www.disneyplus.com', 'disneyplus.com'),
        part='/',
        aliases=('disney', 'disneyplus', 'disney+'),
        group='video',
        country_re=r'not available in your (?:region|country)|unavailable in your (?:region|country)|service is unavailable in your location',
        refusal_re=r'error code 83|error code 73|access denied',
    ),
    MediaService(
        id='primevideo',
        name='Prime Video',
        site='www.primevideo.com',
        hosts=('www.primevideo.com', 'primevideo.com'),
        part='/',
        aliases=('primevideo', 'prime'),
        group='video',
        country_re=r'currently unavailable to watch in your location|not available in your (?:location|country)',
        refusal_re=r'vpn or proxy|http proxy service',
    ),
    MediaService(
        id='twitch',
        name='Twitch',
        site='www.twitch.tv',
        hosts=('www.twitch.tv', 'twitch.tv'),
        part='/directory',
        aliases=('twitch',),
        group='video',
        country_re=r'not available in your (?:region|country)',
        refusal_re=r'access denied|vpn or proxy',
    ),
    MediaService(
        id='vimeo',
        name='Vimeo',
        site='vimeo.com',
        hosts=('vimeo.com', 'www.vimeo.com'),
        part='/watch',
        aliases=('vimeo',),
        group='video',
        country_re=r'not available in your (?:region|country)',
        refusal_re=r'access denied|vpn or proxy',
    ),
)

VIDEO_GROUP = ('www.youtube.com', 'www.netflix.com', 'www.disneyplus.com', 'www.primevideo.com', 'www.twitch.tv')
_MEDIA_BY_HOST = {
    prefix + domain: spec
    for spec in MEDIA_SERVICES
    for domain in spec.hosts
    for prefix in ('', 'www.')
}
_MEDIA_BY_ALIAS = {
    alias.casefold(): spec
    for spec in MEDIA_SERVICES
    for alias in (spec.id, *spec.aliases)
}


def expand(text):
    """Expand 'video' or a media service alias to site hostnames; None otherwise."""
    if not isinstance(text, str):
        return None
    key = ' '.join(text.casefold().split())
    if key == 'video':
        return list(VIDEO_GROUP)
    spec = _MEDIA_BY_ALIAS.get(key)
    return [spec.site] if spec is not None else None


def media_service(site):
    """Return MediaService for a hostname (with or without www.), or None."""
    if not isinstance(site, str):
        return None
    return _MEDIA_BY_HOST.get(site.rstrip('.').lower())


def _match_media_verdict(found, spec):
    """Inspect matched marker text to produce a specific verdict code, or None."""
    if not found:
        return None
    match = spec.pattern().search(found)
    if match is None:
        return None
    kind = match.lastgroup
    if kind in ('cf_country', 'country'):
        return 'site_country'
    if kind == 'captcha':
        return 'site_captcha'
    if kind == 'refusal':
        return 'site_refused'
    return None


def classify_media(visit, spec, *, catalog_strict=False):
    """Classify a Visit against a MediaService using the same codes as `sites.py`."""
    code = sites.judge(visit)
    page = visit.http
    if visit.tcp != 'ok' or visit.tls != 'ok' or page is None or not page.status or page.block_page:
        return code
    marker = _match_media_verdict(page.found, spec)
    if marker == 'site_country':
        return 'site_country'
    if marker == 'site_captcha':
        return 'site_captcha'
    if marker == 'site_refused' and (code is None or code in blocked_sites.REFUSALS):
        return 'site_refused'
    if catalog_strict and page.status == 404:
        return 'site_refused'
    return code


def _clean_path(path):
    if not isinstance(path, str) or not path:
        return '/'
    if len(path) > _MAX_PATH or not path.isascii() or not path.isprintable() or any(ch.isspace() for ch in path):
        raise UnblockError('invalid_domain')
    return path if path.startswith('/') else '/' + path


async def check_media(network, spec, timeout, *, path=None):
    """Check one media/app service part (e.g. CapCut templates or video catalog) through `network`."""
    name = spec.site
    current_path = _clean_path(path or spec.part)
    catalog_strict = urlsplit(current_path).path not in ('', '/')
    pattern = spec.pattern()
    code = 'site_unreachable'
    for _ in range(3):
        if not public_nodes.public_host(name):
            return 'site_unreachable'
        visit = await network.visit(
            name, 443, name, timeout=timeout,
            ask=diagnose_net.Ask(current_path, 'GET', find=pattern),
        )
        code = classify_media(visit, spec, catalog_strict=catalog_strict)
        if code in ('site_country', 'site_captcha', 'site_refused', 'block_page', 'tls_intercepted',
                    'site_rate_limited', 'site_error', 'throttled', 'site_unreachable'):
            return code
        page = visit.http
        target = page.target if page is not None and page.status in (301, 302, 303, 307, 308) else None
        if target is None or target[0] == name or target[1] != 443:
            break
        if not public_nodes.public_host(target[0]):
            return 'site_unreachable'
        name = target[0]
        # Redirects only carry host/port from diagnose_net; visit root on the new host.
        current_path = '/'
        catalog_strict = False
    return code


def parse_media_target(text):
    """Parse alias, domain, or HTTPS catalog URL into a list of `(site, spec, path, display_part)`."""
    if not isinstance(text, str):
        raise UnblockError('invalid_domain')
    raw = text.strip()
    if not raw or len(raw) > _MAX_URL:
        raise UnblockError('invalid_domain')
    expanded = expand(raw)
    if expanded is not None:
        items = []
        for site in expanded:
            spec = media_service(site)
            items.append((site, spec, spec.part, spec.part))
        return items
    if '://' in raw:
        parts = urlsplit(raw)
        if parts.scheme.lower() != 'https' or parts.username is not None or parts.password is not None:
            raise UnblockError('invalid_domain')
        if parts.port not in (None, 443) or not parts.hostname:
            raise UnblockError('invalid_domain')
        name = clean_host(parts.hostname).rstrip('.').lower()
        if '.' not in name or ':' in name or name.rpartition('.')[2].isdigit() or not public_nodes.public_host(name):
            raise UnblockError('invalid_domain')
        path_only = _clean_path(parts.path or '/')
        full_path = _clean_path(path_only + ('?' + parts.query if parts.query else ''))
        spec = media_service(name)
        # Never echo user-supplied query strings back in responses.
        return [(name, spec, full_path, path_only)]
    name = sites.typed(raw).rstrip('.').lower()
    if '.' not in name or ':' in name or name.rpartition('.')[2].isdigit() or not public_nodes.public_host(name):
        raise UnblockError('invalid_domain')
    spec = media_service(name)
    if spec is not None:
        return [(spec.site, spec, spec.part, spec.part)]
    return [(name, None, '/', '/')]


@action('media.services')
def media_services(service):
    """CapCut and video catalog services accepted by `media.check` and `must_open`."""
    return dict(
        all='video',
        services=[
            dict(id=spec.id, name=spec.name, site=spec.site, part=spec.part, group=spec.group)
            for spec in MEDIA_SERVICES
        ],
        notes=[
            dict(
                id='scope',
                ru='Проверка открывает нужный раздел или каталог через текущий сервер без входа в аккаунт и без прямого выхода.',
                en='Checks open the target section or catalog page through the current server without signing in or going direct.',
            ),
            dict(
                id='terms',
                ru='Доступность каталога зависит от страны адреса и правил самого сервиса.',
                en='Catalog availability depends on the exit country and the service rules.',
            ),
        ],
    )


@job('media.check', key='sites', targets=(list, ['capcut', 'video']), agree=(bool, False))
async def media_check(service, job, targets, agree):
    """Check CapCut templates, video services, or specific HTTPS catalog URLs."""
    if not isinstance(targets, list) or not targets:
        raise UnblockError('invalid_request')
    entries = {}
    for raw in targets:
        for site, spec, full_path, display_part in parse_media_target(raw):
            entries.setdefault((site, display_part), (site, spec, full_path, display_part))
    items = list(entries.values())
    if not items:
        raise UnblockError('invalid_request')
    if len(items) > sites.MAX_SITES:
        raise UnblockError('too_many_sites')
    view = service.connection.view()
    through = service.connection.session is not None and bool(view['port'])
    if not through:
        from ..truth import ask_first
        ask_first(service, agree)
    names = [item[0] for item in items]
    paths = service.sites.active_paths(names)
    network = service.sites.network(view['port']) if through else service.sites.direct()
    gate = asyncio.Semaphore(_MEDIA_TOGETHER)
    job.progress(0, len(items))

    async def run_one(site, spec, full_path, display_part):
        async def attempt():
            async with gate:
                if spec is not None:
                    return await check_media(network, spec, 8.0, path=full_path)
                return await sites.look(network, site, 8.0)

        code = await attempt()
        if code in ('throttled', 'site_error'):
            code = await attempt()
        job.progress(job.done + 1)
        return site, spec, display_part, code

    country, results = await asyncio.gather(
        sites.exit_country(network, 8.0),
        asyncio.gather(*(run_one(*item) for item in items)),
    )
    if through and view['current'] and view['mode'] == 'all' and not (
            service.connection.settings.get('pairs') or service.connection.settings.get('chain')):
        current = service.connection.view()['current']
        if current and current['id'] == view['current']['id'] and paths == service.sites.active_paths(names):
            found = {site: code for site, _, _, code in results}
            with suppress(UnblockError):
                for node, answers in service.sites._by_server(current, paths, found):
                    service.sites.note(node, answers)
    checks = [
        dict(
            site=site,
            ok=code is None,
            code=code,
            part=display_part,
            **({} if spec is None else dict(service=spec.id)),
        )
        for site, spec, display_part, code in results
    ]
    return dict(through=through, country=country, checks=checks)


# -- Part C: Pinned server per site / AI service (190) ----------------------

def _clean_pin_domain(raw):
    if type(raw) is not str or len(raw) > _MAX_URL:
        raise UnblockError('invalid_domain')
    text = raw.strip()
    if not text:
        raise UnblockError('invalid_domain')
    if (short := ai_services.expand(text)) is not None:
        if len(short) != 1:
            raise UnblockError('invalid_domain')
        name = short[0]
    elif (media := expand(text)) is not None:
        if len(media) != 1:
            raise UnblockError('invalid_domain')
        name = media[0]
    else:
        name = sites.typed(text).rstrip('.').lower()
    if ('.' not in name or ':' in name or name.rpartition('.')[2].isdigit()
            or not public_nodes.public_host(name)):
        raise UnblockError('invalid_domain')
    return name


class Pins:
    """Off-by-default map of site -> 16-hex server id.

    When a pinned server disappears or fails policy checks, the site stays pinned
    on REJECT (never goes direct, never switches silently) and waits for the user's
    answer: `wait`, `switch`, or `unpin`.
    """

    def __init__(self, service):
        self._service = service
        self._lock = threading.Lock()
        self._waiting = {}

    def saved(self):
        raw = self._service.private.get('site_pins', {})
        if type(raw) is not dict:
            return {}
        clean = {}
        for key, value in raw.items():
            if len(clean) >= _MAX_PINS:
                break
            if type(key) is not str or type(value) is not str or not _ID.fullmatch(value):
                continue
            with suppress(UnblockError):
                name = _clean_pin_domain(key)
                clean[name] = value
        return clean

    @staticmethod
    def clean_site(text):
        return _clean_pin_domain(text)

    def _expanded(self, pins_map):
        """Expand AI service pins across all service hosts without overwriting explicit pins."""
        result = dict(pins_map)
        for site, ident in pins_map.items():
            if len(result) >= _MAX_PINS:
                break
            for extra_host in ai_services.hosts(site) or ():
                if len(result) >= _MAX_PINS:
                    break
                host_name = extra_host.rstrip('.').lower()
                if host_name and host_name not in result and public_nodes.public_host(host_name):
                    result[host_name] = ident
        return result

    def paused_reason(self, settings):
        if (settings.get('shield', 'one') != 'one'
                or self._service.promise.options().get('shield', 'one') != 'one'
                or settings.get('only') in ('tor', 'double', 'sealed')
                or settings.get('chain') or settings.get('pairs')):
            return 'shield_on'
        if settings.get('without_server'):
            return 'without_server'
        # One server for everything: the engine refuses each site with an exit of its own beside it.
        if settings.get('strategy') == 'manual' or self._service.private.get('selected'):
            return 'manual'
        return None

    def _label(self, ident):
        with suppress(UnblockError):
            return self._service.find(ident).name
        for entry, row in self._service.entries():
            if row['id'] == ident:
                return entry.node.name
        return ident

    def _usable_node(self, ident, settings, *, live_health=None):
        service = self._service
        node = None
        for entry, row in service.entries():
            if row['id'] == ident:
                if not entry.enabled:
                    return None, 'node_unavailable'
                node = entry.node
                break
        if node is None:
            for tool in list(service.tools.values()):
                if tool.node is not None and tool.node.key[:16] == ident:
                    node = tool.node
                    break
        if node is None:
            return None, 'node_unavailable'
        if service.guard.bad(node):
            return None, 'server_forged'
        if is_local(node.server):               # A program on this computer. The engine makes no exit for it.
            return None, 'local_server'
        opts = service.options()
        public_ok = bool(settings.get('allow_public') or (not settings.get('once') and opts.get('allow_public')))
        if node.source != 'personal' and not public_ok:
            return None, 'public_nodes_need_consent'
        if (settings.get('checked_only') or opts.get('checked_only')) and not proven(node):
            return None, 'unverified'
        if settings.get('strict_network') and not service_rules.web_like(node):
            return None, 'node_unavailable'
        if not service.connection._fits(node, settings):
            return None, 'local_helper_needs_bypass'
        if live_health is not None and ident in live_health:
            code = live_health[ident].get('code')
            if code not in (None, 'not_checked'):
                return None, code or 'node_unavailable'
        if service.exits.needed(settings):
            if service.auto.hidden(ident) is False:
                return None, 'address_visible'
        return node, None

    def extra_nodes(self, settings, main_nodes):
        saved = self.saved()
        if not saved or self.paused_reason(settings):
            return ()
        main_keys = {node.key for node in main_nodes}
        extras = {}
        for ident in dict.fromkeys(saved.values()):
            node, reason = self._usable_node(ident, settings)
            if node is not None and reason is None and node.key not in main_keys:
                extras[node.key] = node
        return tuple(extras.values())

    def options(self, settings, nodes, *, main=None):
        saved = self.saved()
        if not saved or self.paused_reason(settings):
            return {}
        expanded = self._expanded(saved)
        main_keys = {node.key for node in (nodes if main is None else main)}
        by_id = {node.key[:16]: node for node in nodes}
        connection = self._service.connection
        live_health = connection.health() if connection.session is not None else None
        pin_exits = []
        with self._lock:
            waiting_ids = {
                row['server'] for row in self._waiting.values()
                if row.get('reason') != 'recovered'
            }
        for ident in dict.fromkeys(expanded.values()):
            node = by_id.get(ident)
            if node is None:
                continue
            _, reason = self._usable_node(ident, settings, live_health=live_health)
            if reason is not None:
                continue
            if live_health is not None and ident in waiting_ids and (
                ident not in live_health or live_health[ident].get('code') not in (None, 'not_checked')
            ):
                continue
            prefix = '' if node.key in main_keys else '!'
            pin_exits.append(f'{ident}>{prefix}{node.key}')
        return dict(site_pins=expanded, pin_exits=tuple(pin_exits))

    def _session_nodes(self, session):
        live = getattr(session, 'live', None)
        if callable(live):
            return list(live())
        return list(getattr(session, 'nodes', ()))

    async def _sync_live(self, *, need_reload=False):
        connection = self._service.connection
        if connection.session is None or connection.stopping:
            return
        async with connection._turn:
            session = connection.session
            if session is None or connection.stopping:
                return
            state = session.state()
            if state['state'] in ('off', 'starting'):
                return
            nodes = self._session_nodes(session)
            node_ids = {node.key[:16] for node in nodes}
            loaded = getattr(session, 'loaded', None)
            saved = self.saved()
            if need_reload and saved and not self.paused_reason(connection.settings):
                if getattr(loaded, 'two_paths', False):
                    connection.renew()
                    return
                for ident in dict.fromkeys(saved.values()):
                    node, reason = self._usable_node(ident, connection.settings)
                    if node is not None and reason is None and ident not in node_ids:
                        connection.renew()
                        return
            desired = self.options(connection.settings, nodes, main=connection.live_main()) if saved else {}
            site_pins = desired.get('site_pins', {})
            pin_exits = desired.get('pin_exits', ())
            if loaded is not None and (
                getattr(loaded, 'site_pins', {}) == site_pins
                and getattr(loaded, 'pin_exits', ()) == pin_exits
            ):
                return
            await blocking(session.change, site_pins=site_pins, pin_exits=pin_exits)

    async def _keep(self, session):
        """A choice of the person can pause the pins or bring them back. The engine has to hear of it."""
        connection, asked = self._service.connection, getattr(session, 'options', None)
        if asked is None or connection.holding or session.state()['state'] != 'on':
            return
        wanted = self.options(connection.settings, self._session_nodes(session), main=connection.live_main())
        if (getattr(asked, 'site_pins', {}), getattr(asked, 'pin_exits', ())) != (wanted.get('site_pins', {}), wanted.get('pin_exits', ())):
            await self._sync_live()

    async def tick(self):
        saved = self.saved()
        connection = self._service.connection
        session = connection.session
        if not saved or self.paused_reason(connection.settings):
            with self._lock:
                self._waiting.clear()
        if session is None or connection.starting or connection.stopping or connection._turn.locked():
            return
        if not saved or self.paused_reason(connection.settings):
            return await self._keep(session)
        state = session.state()
        health = connection.health()
        live_ids = {row['id'] for row in state['nodes']}
        changed = False
        new_events = []
        with self._lock:
            for stale in set(self._waiting) - set(saved):
                del self._waiting[stale]
                changed = True
            for site, ident in saved.items():
                node, reason = self._usable_node(ident, connection.settings, live_health=health)
                if reason is None and state['state'] == 'on' and ident not in live_ids:
                    reason = 'address_unknown' if self._service.exits.needed(connection.settings) else 'node_unavailable'
                if reason is not None:
                    prev = self._waiting.get(site)
                    if prev is None or prev['server'] != ident or prev['reason'] != reason:
                        label = self._label(ident)
                        self._waiting[site] = dict(
                            site=site, server=ident, name=label, reason=reason,
                            at=int(time.time()), waiting=bool(prev and prev.get('waiting') and prev['server'] == ident),
                            choices=['wait', 'switch', 'unpin'],
                        )
                        new_events.append((label, site, reason))
                        changed = True
                elif site in self._waiting:
                    del self._waiting[site]
                    changed = True
        for label, site, reason in new_events:
            self._service.event('node_unavailable', label, site=site, reason=reason)
        if changed:
            await self._sync_live()
        else:
            await self._keep(session)

    def view(self):
        saved = self.saved()
        connection = self._service.connection
        settings = connection.settings if connection.session is not None else self._service.options()
        paused = self.paused_reason(settings) if saved else None
        running = connection.session is not None and connection.session.state()['state'] == 'on'
        with self._lock:
            waiting = {site: dict(row) for site, row in self._waiting.items() if site in saved}
        items = []
        for site, ident in saved.items():
            row = waiting.get(site)
            if paused:
                state_name, reason = 'paused', paused
            elif row is not None:
                state_name, reason = 'waiting', row['reason']
            elif running:
                state_name, reason = 'active', None
            else:
                state_name, reason = 'saved', None
            items.append(dict(
                site=site, server=ident, name=self._label(ident),
                state=state_name, reason=reason,
            ))
        return dict(enabled=bool(saved), paused=paused, items=items, waiting=list(waiting.values()))


@action('site.pins')
def site_pins_action(service):
    """List pinned servers per site and any sites waiting for a decision."""
    return service.pins.view()


@action('site.pin', site=str, id=(str, None))
def site_pin_action(service, site, id):
    """Pin a site or AI service to one server (current server when `id` is omitted)."""
    name = service.pins.clean_site(site)
    if id in (None, '', 'current'):
        view = service.connection.view()
        if view['phase'] != 'connected' or not view['current']:
            raise UnblockError('not_running')
        ident = view['current']['id']
    else:
        ident = service.find(id).key[:16]
    if is_local(service.find(ident).server):
        raise UnblockError('local_server')
    saved = service.pins.saved()
    if name not in saved and len(saved) >= _MAX_PINS:
        raise UnblockError('too_many_sites')
    saved[name] = ident
    service.private.set(site_pins=saved)
    with service.pins._lock:
        service.pins._waiting.pop(name, None)
    if service.connection.session is not None:
        service.loop.run(service.pins._sync_live(need_reload=True), 30)
    return service.pins.view()


@action('site.unpin', site=(str, None), all=(bool, False))
def site_unpin_action(service, site, all):
    """Remove a site pin (or all pins when `all` is True)."""
    if all:
        service.private.set(site_pins=None)
        with service.pins._lock:
            service.pins._waiting.clear()
    else:
        if not site:
            raise UnblockError('invalid_request')
        name = service.pins.clean_site(site)
        saved = service.pins.saved()
        saved.pop(name, None)
        service.private.set(site_pins=saved or None)
        with service.pins._lock:
            service.pins._waiting.pop(name, None)
    if service.connection.session is not None:
        service.loop.run(service.pins._sync_live(), 30)
    return service.pins.view()


@action('site.pin.answer', site=str, choice=str, id=(str, None))
def site_pin_answer_action(service, site, choice, id):
    """Answer what to do when a pinned server disappears: wait, switch, or unpin."""
    name = service.pins.clean_site(site)
    saved = service.pins.saved()
    if name not in saved:
        raise UnblockError('invalid_domain')
    if choice not in ('wait', 'switch', 'unpin'):
        raise UnblockError('invalid_request')
    old_id = saved[name]
    if choice == 'wait':
        with service.pins._lock:
            prev = service.pins._waiting.get(name)
            service.pins._waiting[name] = dict(
                site=name,
                server=old_id,
                name=service.pins._label(old_id),
                reason=prev['reason'] if prev else 'node_unavailable',
                at=prev['at'] if prev else int(time.time()),
                waiting=True,
                choices=['wait', 'switch', 'unpin'],
            )
        return service.pins.view()
    if choice == 'unpin':
        saved.pop(name, None)
        service.private.set(site_pins=saved or None)
        with service.pins._lock:
            service.pins._waiting.pop(name, None)
        if service.connection.session is not None:
            service.loop.run(service.pins._sync_live(), 30)
        return service.pins.view()
    # choice == 'switch'
    connection = service.connection
    settings = connection.settings if connection.session is not None else service.options()
    if id in (None, '', 'current'):
        view = connection.view()
        current_id = view['current']['id'] if view['phase'] == 'connected' and view['current'] else None
        if not current_id or current_id == old_id:
            raise UnblockError('no_other_server')
        new_id = current_id
    else:
        new_id = service.find(id).key[:16]
    health = connection.health() if connection.session is not None else None
    node, reason = service.pins._usable_node(new_id, settings, live_health=health)
    if node is None or reason is not None:
        raise UnblockError(reason or 'node_unavailable')
    saved[name] = new_id
    service.private.set(site_pins=saved)
    with service.pins._lock:
        service.pins._waiting.pop(name, None)
    if connection.session is not None:
        service.loop.run(service.pins._sync_live(need_reload=True), 30)
    return service.pins.view()


# -- CLI entry points for `python -m proxy_workbench.unblock.service` -------

def cli_run(args, client):
    """Run `calls`, `media`, or `pin` commands using the ordinary local Client."""
    cmd = args.command
    if cmd == 'calls':
        app = args.target or 'all'
        result = client.job('calls.check', app=app, switch=bool(args.switch))
        lines = []
        for row in result['apps']:
            verdict = tr('подходит', 'ok') if row['ok'] else say(TEXT, row['code'])
            ms = f" ({row['udp_ms']} ms)" if row.get('udp_ms') is not None else ''
            lines.append(f"{row['name']}: {verdict}{ms}")
        if result.get('changed'):
            lines.append(tr('Сервер переключён на подходящий для звонков.', 'Switched to a server that passes calls.'))
        elif result.get('suggested'):
            sug = result['suggested']
            lines.append(tr(
                f"Можно переключиться на {sug['name']} ({sug['id']}). Добавьте --switch.",
                f"You can switch to {sug['name']} ({sug['id']}). Add --switch.",
            ))
        elif not result['ok']:
            lines.append(tr('Другого подходящего сервера не нашлось.', 'No other suitable server was found.'))
        client.show(result, *lines)
        return 0
    if cmd == 'media':
        targets = [args.target] if args.target else ['capcut', 'video']
        result = client.job('media.check', targets=targets)
        lines = [
            f"{row['site']}{row['part']}: " + (tr('открывается', 'ok') if row['ok'] else say(TEXT, row['code']))
            for row in result['checks']
        ]
        client.show(result, *lines)
        return 0
    if cmd == 'pin':
        unpin_all = bool(getattr(args, 'all', False))
        target = args.target
        if args.unpin and args.answer:
            raise UnblockError('invalid_request')
        if unpin_all:
            if not args.unpin or target or args.server or args.answer:
                raise UnblockError('invalid_request')
            result = client.act('site.unpin', all=True)
        elif args.unpin:
            if not target or target == 'list' or args.server:
                raise UnblockError('invalid_request')
            result = client.act('site.unpin', site=target)
        elif args.answer:
            if not target or target == 'list':
                raise UnblockError('invalid_request')
            result = client.act('site.pin.answer', site=target, choice=args.answer, id=args.server)
        elif not target or target == 'list':
            if args.server:
                raise UnblockError('invalid_request')
            result = client.act('site.pins')
        else:
            result = client.act('site.pin', site=target, id=args.server)

        def _pin_reason(code):
            if code == 'shield_on':
                return tr('включена усиленная защита', 'stronger protection is on')
            if code == 'manual':
                return tr('включён ручной выбор сервера', 'manual server selection is on')
            if code == 'without_server':
                return tr('подключение работает без сервера', 'the connection runs without a server')
            return say(TEXT, code) if code else tr('неизвестно', 'unknown')

        lines = [
            f"{item['site']} -> {item['name']} ({item['server']}) [{item['state']}]"
            for item in result.get('items', [])
        ] or [tr('Закреплённых сайтов нет.', 'No pinned sites.')]
        if result.get('paused'):
            lines.append(tr(
                f"Закрепления приостановлены правилом защиты: {_pin_reason(result['paused'])}.",
                f"Pins are paused by protection rules: {_pin_reason(result['paused'])}.",
            ))
        for wait_row in result.get('waiting', ()):
            lines.append(tr(
                f"Ждёт решения: {wait_row['site']} ({wait_row['name']}, {_pin_reason(wait_row['reason'])}). "
                "Варианты: --answer wait | switch | unpin",
                f"Waiting for your answer: {wait_row['site']} ({wait_row['name']}, {_pin_reason(wait_row['reason'])}). "
                "Choices: --answer wait | switch | unpin",
            ))
        client.show(result, *lines)
        return 0
    raise UnblockError('invalid_request')
