"""Game mode, NAT/UDP readiness check, before/after ping comparison and Minecraft rule preset.

Everything here is opt-in and off by default. Protection rules always win over game conveniences:
direct probes require explicit consent and refuse while the address is meant to stay hidden,
Minecraft bypass rules wait whenever protection is active, and a silent server under game mode
keeps protection closed until the person chooses to wait or switch.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import hashlib
import os
import socket
import struct
import sys
import time

from ..nodes.model import UnblockError
from ..nodes.profile import carries_udp
from ..ways import stun
from . import loss as service_loss
from .jobs import action, blocking, job


NAT_SERVERS = (('stun.cloudflare.com', 3478), ('stun.l.google.com', 19302))
NAT_TIMEOUT = 5.0
NAT_MAX_BYTES = 64 * 1024
NAT_CACHE_TTL = 600.0
NAT_CACHE_MAX = 200

ATTR_PLAIN_MAPPED_ADDRESS = 0x0001

PING_KEY = 'game_ping'
PING_TTL = 24 * 3600.0
PING_MAX_NETWORKS = 10

MINECRAFT_MAX_SERVERS = 20
MINECRAFT_APPS = {
    'win32': ('Minecraft.exe', 'MinecraftLauncher.exe', 'Minecraft.Windows.exe', 'javaw.exe', 'java.exe'),
    'linux': ('minecraft-launcher', 'java'),
    'darwin': ('Minecraft', 'launcher', 'java'),
}


# -- NAT and UDP detection (idea-145) ----------------------------------------

def classify_nat(mapped):
    """Classify NAT from mapped (ip, port) tuples returned by independent STUN servers.

    Never returns raw mapped addresses so public server or client IPs are not exposed.
    """
    unique = [item for item in mapped if isinstance(item, tuple) and len(item) == 2]
    count = len(unique)
    if count == 0:
        return dict(udp=False, nat_type='blocked', suitable=False, servers_replied=0)
    if count == 1:
        return dict(udp=True, nat_type='unknown', suitable=True, servers_replied=1)
    first = unique[0]
    same = all(item == first for item in unique[1:])
    if same:
        return dict(udp=True, nat_type='cone', suitable=True, servers_replied=count)
    return dict(udp=True, nat_type='symmetric', suitable=False, servers_replied=count)


def _mapped_address(message):
    """Decode XOR-MAPPED-ADDRESS (0x0020) or fall back to plain MAPPED-ADDRESS (0x0001)."""
    value = message.get(stun.ATTR_MAPPED_ADDRESS)
    if value is not None:
        return stun.decode_address(value, message.transaction)
    plain = message.get(ATTR_PLAIN_MAPPED_ADDRESS)
    if plain is not None:
        return stun.decode_plain_address(plain)
    return None


def probe_nat(port, servers=NAT_SERVERS, *, timeout=NAT_TIMEOUT, max_bytes=NAT_MAX_BYTES):
    """Probe UDP and NAT mapping through a local SOCKS5 port using two independent STUN servers.

    One UDP socket talks to every target inside the tunnel (ATYP=3 domain framing so names resolve
    behind the proxy). Returns None when the local SOCKS5 UDP relay itself cannot be opened.
    """
    from .truth import _payload, _relay

    targets_list = list(servers)[:2]
    if not targets_list:
        return None
    limit = max(0.1, min(NAT_TIMEOUT, float(timeout)))
    byte_limit = max(2048, min(NAT_MAX_BYTES, int(max_bytes)))
    started = time.monotonic()
    deadline = started + limit
    try:
        conn_timeout = max(0.2, min(limit, 1.5))
        with socket.create_connection(('127.0.0.1', port), timeout=conn_timeout) as stream:
            relay = _relay(stream)
            family = socket.AF_INET6 if ':' in relay[0] else socket.AF_INET
            with socket.socket(family, socket.SOCK_DGRAM) as line:
                asked = {}
                replied = {}
                read_bytes = 0
                for turn in range(3):
                    if time.monotonic() >= deadline or read_bytes >= byte_limit or len(replied) >= len(targets_list):
                        break
                    for idx, (host, number) in enumerate(targets_list):
                        if idx in replied:
                            continue
                        ident = os.urandom(12)
                        asked[ident] = idx
                        name = host.encode('ascii')
                        frame = (b'\0\0\0\3' + bytes([len(name)]) + name + struct.pack('!H', number)
                                 + stun.encode(stun.BINDING, stun.REQUEST, transaction=ident))
                        line.sendto(frame, relay)
                    pause = deadline if turn == 2 else min(deadline, time.monotonic() + limit / 3.0)
                    while len(replied) < len(targets_list) and read_bytes < byte_limit:
                        left = pause - time.monotonic()
                        if left <= 0:
                            break
                        line.settimeout(left)
                        try:
                            packet, _ = line.recvfrom(2048)
                        except (BlockingIOError, TimeoutError):
                            break
                        read_bytes += len(packet)
                        with suppress(stun.StunError, ValueError, IndexError, struct.error):
                            found = stun.decode(_payload(packet))
                            if (found.method, found.kind) != (stun.BINDING, stun.SUCCESS):
                                continue
                            idx = asked.get(found.transaction)
                            if idx is None or idx in replied:
                                continue
                            addr = _mapped_address(found)
                            if addr is not None:
                                replied[idx] = addr
                result = classify_nat(list(replied.values()))
                result['elapsed_ms'] = max(0, int(round((time.monotonic() - started) * 1000)))
                result['checked_at'] = int(time.time())
                return result
    except OSError:
        return None


def suitable(service, node):
    """Whether a node is allowed to be offered or selected in game mode."""
    if not carries_udp(node):
        return False
    ident = node.key[:16]
    network = service.network()
    if service.truth._known((ident, network)) is False:
        return False
    nat = service.game.known_nat((ident, network))
    if nat is not None and not nat.get('suitable', True):
        return False
    return True


# -- Ping before and after (idea-149) ----------------------------------------

def _resolve_stun(echoes, stopped):
    """Resolve up to two STUN endpoints directly. Returns list of (sockaddr, family)."""
    resolved = []
    for host, number in list(echoes)[:2]:
        if stopped():
            return []
        with suppress(OSError, ValueError):
            infos = socket.getaddrinfo(host, int(number), socket.AF_INET, socket.SOCK_DGRAM)
            if infos:
                resolved.append((infos[0][4], socket.AF_INET))
                continue
        if stopped():
            return []
        with suppress(OSError, ValueError):
            infos = socket.getaddrinfo(host, int(number), socket.AF_INET6, socket.SOCK_DGRAM)
            if infos:
                resolved.append((infos[0][4], socket.AF_INET6))
    return resolved


def probe_direct_loss(echoes=NAT_SERVERS, *, probes=service_loss.PROBES, window=service_loss.WINDOW,
                      interval=service_loss.INTERVAL, tail=service_loss.TAIL, max_bytes=service_loss.MAX_BYTES,
                      stopped=lambda: False):
    """Measure direct UDP ping, jitter and packet loss without a proxy.

    Caller must ensure explicit user consent and that hiding the address is not requested.
    """
    resolved = _resolve_stun(echoes, stopped)
    if not resolved or probes <= 0:
        return None
    family = resolved[0][1]
    ops = [(idx, addr) for idx, (addr, fam) in enumerate(resolved) if fam == family]
    if not ops:
        return None
    deadline = time.monotonic() + max(0.2, float(window))
    pending = {}
    samples = [[] for _ in ops]
    op_sent = [0] * len(ops)
    op_got = [0] * len(ops)
    read_bytes = 0

    def read_one(sock):
        nonlocal read_bytes
        try:
            packet, _ = sock.recvfrom(2048)
        except (BlockingIOError, TimeoutError):
            return False
        except OSError:
            return True
        read_bytes += len(packet)
        with suppress(stun.StunError, ValueError, IndexError, struct.error):
            found = stun.decode(packet)
            if (found.method, found.kind) == (stun.BINDING, stun.SUCCESS):
                info = pending.pop(found.transaction, None)
                if info is not None:
                    sent_at, slot = info
                    ms = max(1, int(round((time.monotonic() - sent_at) * 1000)))
                    samples[slot].append(ms)
                    op_got[slot] += 1
        return False

    try:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            closed = False
            for i in range(probes):
                if stopped():
                    return None
                if time.monotonic() >= deadline or read_bytes >= max_bytes:
                    break
                slot, target = ops[i % len(ops)]
                ident = os.urandom(12)
                pending[ident] = (time.monotonic(), slot)
                try:
                    sock.sendto(stun.encode(stun.BINDING, stun.REQUEST, transaction=ident), target)
                except OSError:
                    pending.pop(ident, None)
                    closed = True
                    break
                op_sent[slot] += 1
                if i + 1 < probes:
                    wait_until = min(deadline, time.monotonic() + interval)
                    while not closed and read_bytes < max_bytes:
                        left = wait_until - time.monotonic()
                        if left <= 0:
                            break
                        sock.settimeout(left)
                        closed = read_one(sock)
                        if closed or read_bytes >= max_bytes:
                            break
                        sock.setblocking(False)
                        while read_bytes < max_bytes:
                            try:
                                packet, _ = sock.recvfrom(2048)
                            except (BlockingIOError, TimeoutError):
                                break
                            except OSError:
                                closed = True
                                break
                            read_bytes += len(packet)
                            with suppress(stun.StunError, ValueError, IndexError, struct.error):
                                found = stun.decode(packet)
                                if (found.method, found.kind) == (stun.BINDING, stun.SUCCESS):
                                    info = pending.pop(found.transaction, None)
                                    if info is not None:
                                        sent_at, op_slot = info
                                        ms = max(1, int(round((time.monotonic() - sent_at) * 1000)))
                                        samples[op_slot].append(ms)
                                        op_got[op_slot] += 1
                if closed:
                    break
            if not closed and pending and read_bytes < max_bytes:
                wait_until = min(deadline, time.monotonic() + tail)
                while pending and read_bytes < max_bytes:
                    left = wait_until - time.monotonic()
                    if left <= 0:
                        break
                    sock.settimeout(left)
                    closed = read_one(sock)
                    if closed:
                        break
    except OSError:
        return None
    working = [idx for idx, count in enumerate(op_got) if count > 0]
    if len(ops) == 2 and len(working) == 1:
        only = working[0]
        summary = service_loss._summarize(op_sent[only], samples[only])
    else:
        all_samples = [item for group in samples for item in group]
        summary = service_loss._summarize(sum(op_sent), all_samples)
    if summary is None:
        return None
    return _clean_metrics(summary)


def _clean_metrics(raw):
    """Keep only non-identifying numeric ping statistics."""
    if type(raw) is not dict:
        return None
    ok = bool(raw.get('ok'))
    at = raw.get('at')
    delay = raw.get('delay_ms')
    spread = raw.get('spread_ms')
    loss = raw.get('loss_pct')
    sent = raw.get('sent')
    got = raw.get('got')
    return dict(
        ok=ok,
        delay_ms=int(delay) if type(delay) in (int, float) and delay >= 0 else None,
        spread_ms=int(spread) if type(spread) in (int, float) and spread >= 0 else None,
        loss_pct=max(0, min(100, int(loss))) if type(loss) in (int, float) else (0 if ok else 100),
        sent=max(0, int(sent)) if type(sent) is int else 0,
        got=max(0, int(got)) if type(got) is int else 0,
        level=service_loss.classify(loss) if type(loss) in (int, float) else ('poor' if not ok else None),
        at=int(at) if type(at) in (int, float) else int(time.time()),
    )


def compare_ping(before, after):
    """Compare before/after stats and return (verdict, delta_ms, delta_loss).

    Verdict is one of 'better', 'worse', 'same', 'unknown'.
    """
    if after is None:
        return 'unknown', None, None
    if not after.get('ok'):
        if before is not None and before.get('ok'):
            return 'worse', None, 100 - int(before.get('loss_pct') or 0)
        return 'unknown', None, None
    if before is None or not before.get('ok'):
        return 'unknown', None, None
    b_delay = before.get('delay_ms')
    a_delay = after.get('delay_ms')
    b_loss = int(before.get('loss_pct') or 0)
    a_loss = int(after.get('loss_pct') or 0)
    delta_ms = None if b_delay is None or a_delay is None else int(a_delay - b_delay)
    delta_loss = a_loss - b_loss
    if delta_loss >= 5 or (b_loss <= service_loss.FAIR_MAX < a_loss):
        return 'worse', delta_ms, delta_loss
    if delta_loss <= -5 and (delta_ms is None or delta_ms <= 0):
        return 'better', delta_ms, delta_loss
    if delta_ms is not None and b_delay is not None:
        band = min(20, max(8, int(round(b_delay * 0.10))))
        if delta_ms <= -band:
            return 'better', delta_ms, delta_loss
        if delta_ms >= band:
            return 'worse', delta_ms, delta_loss
    b_spread = before.get('spread_ms')
    a_spread = after.get('spread_ms')
    if b_spread is not None and a_spread is not None and (a_spread - b_spread) >= 40 and a_spread >= 60:
        return 'worse', delta_ms, delta_loss
    return 'same', delta_ms, delta_loss


def _network_key(service):
    return hashlib.sha256(str(service.network()).encode('utf-8')).hexdigest()[:16]


def _load_baseline(service):
    saved = service.private.get(PING_KEY, {})
    if type(saved) is not dict:
        return None
    row = saved.get(_network_key(service))
    if type(row) is not dict:
        return None
    at = row.get('at')
    if type(at) not in (int, float) or time.time() - at > PING_TTL:
        return None
    return _clean_metrics(row)


def _save_baseline(service, metrics):
    cleaned = _clean_metrics(metrics)
    if cleaned is None:
        return
    saved = service.private.get(PING_KEY, {})
    if type(saved) is not dict:
        saved = {}
    now = time.time()
    kept = {
        key: value for key, value in saved.items()
        if type(key) is str and type(value) is dict and type(value.get('at')) in (int, float)
        and now - value['at'] <= PING_TTL
    }
    kept[_network_key(service)] = cleaned
    if len(kept) > PING_MAX_NETWORKS:
        newest = sorted(kept.items(), key=lambda item: item[1]['at'])[-PING_MAX_NETWORKS:]
        kept = dict(newest)
    service.private.set(**{PING_KEY: kept})


# -- Minecraft preset (idea-216) ---------------------------------------------

def minecraft_apps(platform=None):
    """Executable names for Minecraft launcher and runtime on the given platform."""
    key = sys.platform if platform is None else platform
    if key.startswith('linux'):
        key = 'linux'
    return MINECRAFT_APPS.get(key, MINECRAFT_APPS['linux'])


def clean_minecraft_servers(values):
    """Validate and deduplicate up to 20 Minecraft server domain names."""
    from .sites import typed
    if values is None:
        return []
    if type(values) not in (list, tuple):
        raise UnblockError('invalid_request')
    found = {}
    for raw in values:
        if type(raw) is not str:
            raise UnblockError('invalid_domain')
        text = raw.strip()
        if not text:
            continue
        try:
            name = typed(text).rstrip('.').lower()
        except UnblockError:
            raise UnblockError('invalid_domain') from None
        if '.' not in name or name.rpartition('.')[2].isdigit() or ':' in name:
            raise UnblockError('invalid_domain')
        found[name] = None
    if len(found) > MINECRAFT_MAX_SERVERS:
        raise UnblockError('too_many_domains')
    return list(found)


def minecraft_waits(options, servers=()):
    """Why the Minecraft direct preset does not take effect right now, or None."""
    from . import rules as service_rules
    if options.get('shield', 'one') != 'one':
        return 'shield'
    if options.get('hide_address'):
        return 'hide'
    if options.get('chain'):
        return 'chain'
    if options.get('apps_mode', 'direct') == 'only':
        return 'only'
    if not service_rules.told_apart() and not servers:
        return 'system'
    return None


def minecraft_rules(service, options):
    """Effective direct_apps / direct_domains additions when Minecraft preset is enabled."""
    from . import rules as service_rules
    if not options.get('minecraft_direct'):
        return {}
    servers = tuple(options.get('minecraft_servers') or ())
    if minecraft_waits(options, servers) is not None:
        return {}
    result = {}
    if service_rules.told_apart():
        apps = list(options.get('direct_apps') or ())
        seen = {item.lower() for item in apps}
        for name in minecraft_apps():
            if name.lower() not in seen:
                apps.append(name)
                seen.add(name.lower())
        result['direct_apps'] = tuple(apps)
    if servers:
        direct = list(options.get('direct_domains') or ())
        existing = {item.lower().rstrip('.') for item in direct}
        for host in servers:
            if host.lower().rstrip('.') not in existing:
                direct.append(host)
                existing.add(host.lower().rstrip('.'))
        if options.get('mode', 'all') == 'all':
            result['mode'] = 'except'
        result['direct_domains'] = tuple(direct)
        if not result.get('direct_apps') and options.get('mode', 'all') == 'blocked':
            # In blocked mode direct_domains only exclude names already routed through VPN.
            pass
    return result


# -- Game state controller ---------------------------------------------------

class Game:
    """Tracks NAT results, ping comparisons and silent-server hold state for game mode."""

    def __init__(self, service):
        self._service = service
        self._nat = {}
        self._last_ping = None
        self._last_server = None
        self.silent = None
        self.holds = False

    def known_nat(self, key):
        entry = self._nat.get(key)
        if entry is None:
            return None
        value, expires = entry
        if time.monotonic() >= expires:
            self._nat.pop(key, None)
            return None
        return dict(value)

    def record_nat(self, key, result):
        if type(result) is not dict:
            return
        self._nat[key] = (dict(result), time.monotonic() + NAT_CACHE_TTL)
        while len(self._nat) > NAT_CACHE_MAX:
            del self._nat[next(iter(self._nat))]

    def over(self):
        changed = self.holds or self.silent is not None
        self._last_server = None
        self.silent = None
        self.holds = False
        if changed:
            self._service.connection.look()

    def tick(self):
        """Called once a second by Service._watch."""
        connection = self._service.connection
        session = connection.session
        if session is None or not connection.settings.get('game_mode'):
            self.over()
            return
        state = session.state()
        phase = state.get('state')
        current = state.get('current')
        if phase == 'on' and current is not None:
            self._last_server = (current['id'], current.get('name') or '')
            if self.silent is not None or self.holds:
                self.silent = None
                self.holds = False
                connection.look()
        elif phase == 'no_node' and self._last_server is not None and not connection.starting:
            if self.silent is None:
                ident, name = self._last_server
                self.silent = dict(id=ident, name=name, at=int(time.time()), waiting=False)
                self.holds = True
                connection.look()
                self._service.event('server_silent', name or None)

    def _unsuitable_ids(self):
        network = self._service.network()
        found = set()
        for key, (value, expires) in list(self._nat.items()):
            if key[1] == network and time.monotonic() < expires and not value.get('suitable', True):
                found.add(key[0])
        for entry, public in self._service.entries():
            ident = public['id']
            if not carries_udp(entry.node) or self._service.truth._known((ident, network)) is False:
                found.add(ident)
        return sorted(found)

    def view(self):
        connection = self._service.connection
        options = self._service.options()
        session = connection.session
        state = session.state() if session is not None else None
        current = state.get('current') if state and state.get('state') == 'on' else None
        nat = self.known_nat((current['id'], self._service.network())) if current else None
        servers = [item for item in (options.get('minecraft_servers') or ()) if type(item) is str]
        mc_enabled = bool(options.get('minecraft_direct'))
        waits = minecraft_waits(options, servers) if mc_enabled else None
        return dict(
            enabled=bool(options.get('game_mode')),
            active=bool(session is not None and connection.settings.get('game_mode')),
            nat=nat,
            ping=dict(self._last_ping) if self._last_ping is not None else None,
            baseline=_load_baseline(self._service),
            silent=dict(self.silent) if self.silent is not None else None,
            holds=self.holds,
            minecraft=dict(
                enabled=mc_enabled,
                apps=list(minecraft_apps()),
                servers=servers,
                waits=waits,
                active=mc_enabled and waits is None,
            ),
            unsuitable=self._unsuitable_ids(),
        )


# -- Actions and jobs --------------------------------------------------------

def _check_connected_server(service):
    connection = service.connection
    view = connection.view()
    if view['phase'] != 'connected' or connection.session is None or connection.settings.get('without_server'):
        raise UnblockError('not_running')
    if connection.settings.get('mode') == 'blocked' or not view.get('current'):
        raise UnblockError('not_running')
    return connection.session, view['current']


@job('game.nat', key='game')
async def game_nat(service, job):
    """Check UDP support and NAT type of the connected server through the tunnel."""
    session, current = _check_connected_server(service)
    ident = current['id']
    network = service.network()
    if not service.connection.settings.get('chain'):
        with suppress(UnblockError):
            if not carries_udp(service.find(ident)):
                result = dict(udp=False, nat_type='blocked', suitable=False, servers_replied=0,
                              elapsed_ms=0, checked_at=int(time.time()))
                service.game.record_nat((ident, network), result)
                service.truth._told((ident, network), False)
                return result
    result = await blocking(probe_nat, session.port, NAT_SERVERS)
    if result is None:
        raise UnblockError('unavailable')
    service.game.record_nat((ident, network), result)
    service.truth._told((ident, network), bool(result['udp']))
    return result


@job('game.ping', key='game_ping', agree=(bool, False))
async def game_ping(service, job, agree):
    """Measure ping before (direct with consent, or saved baseline) and after (through the server)."""
    connection = service.connection
    generation = connection.generation

    def protected():
        return service.promise.closed_wish() or service.guard.holds

    async def direct():
        def stopped():
            return job.stopped() or protected() or generation != connection.generation or connection.captured()

        result = await blocking(probe_direct_loss, NAT_SERVERS, stopped=stopped)
        if stopped():
            raise UnblockError('cancelled')
        return result

    if agree is True and protected():
        raise UnblockError('shows_address')
    view = connection.view()
    phase = view['phase']
    if phase == 'stopped':
        if agree is not True:
            raise UnblockError('consent_required')
        before = await direct()
        if before is None:
            raise UnblockError('unavailable')
        await blocking(_save_baseline, service, before)
        result = dict(
            verdict='unknown',
            before=before,
            before_source='live',
            after=None,
            delta_ms=None,
            delta_loss=None,
            server=None,
            direct_note=None,
        )
        service.game._last_ping = result
        return result
    if phase != 'connected' or connection.session is None or connection.settings.get('without_server'):
        raise UnblockError('not_running')
    if connection.settings.get('mode') == 'blocked' or not view.get('current'):
        raise UnblockError('not_running')
    direct_note = None
    if agree is True:
        if connection.captured():
            direct_note = 'device'
            before = await blocking(_load_baseline, service)
            before_source = 'previous' if before is not None else 'none'
        else:
            live = await direct()
            if live is not None:
                await blocking(_save_baseline, service, live)
                before = live
                before_source = 'live'
            else:
                before = await blocking(_load_baseline, service)
                before_source = 'previous' if before is not None else 'none'
    else:
        before = await blocking(_load_baseline, service)
        before_source = 'previous' if before is not None else 'none'
    current = view['current']
    raw_after = await blocking(service_loss.probe_loss, connection.session.port)
    if raw_after is not None:
        service.truth.record_loss((current['id'], service.network()), raw_after)
    after = _clean_metrics(raw_after)
    verdict, delta_ms, delta_loss = compare_ping(before, after)
    result = dict(
        verdict=verdict,
        before=before,
        before_source=before_source,
        after=after,
        delta_ms=delta_ms,
        delta_loss=delta_loss,
        server=dict(id=current['id'], name=current.get('name') or ''),
        direct_note=direct_note,
    )
    service.game._last_ping = result
    return result


@job('game.server', key='game')
async def game_server(service, job):
    """Find another working server that carries UDP and does not have symmetric NAT."""
    connection, truth, game = service.connection, service.truth, service.game
    if connection.session is None or connection.settings['chain'] or connection.settings.get('without_server'):
        raise UnblockError('not_running')
    if connection.settings.get('pairs') or service.options()['shield'] != 'one':
        raise UnblockError('shield_on')
    session = connection.session
    state, network = session.state(), service.network()
    first = state['current'] and state['current']['id']
    candidates = []
    for row in sorted((row for row in state['nodes'] if row['code'] is None and row['id'] != first),
                      key=lambda row: row['delay'] or 9999):
        with suppress(UnblockError):
            node = service.find(row['id'])
            if suitable(service, node):
                candidates.append(row['id'])
    pinned, last = service.private.get('selected'), [None]

    async def use(ident):
        if connection.session is not session or connection.stopping:
            raise asyncio.CancelledError
        await blocking(connection.select, ident)
        last[0] = ident
        while connection.starting or connection._turn.locked():
            await asyncio.sleep(.05)

    async def back():
        if last[0] is None:
            return
        with suppress(UnblockError, asyncio.CancelledError):
            await use(pinned or first)
            if pinned is None:
                await use(None)

    try:
        for index, ident in enumerate(candidates[:8]):
            job.progress(index, len(candidates[:8]))
            with suppress(UnblockError):
                await use(ident)
                found = await blocking(probe_nat, session.port, NAT_SERVERS)
                if found is not None:
                    game.record_nat((ident, network), found)
                    truth._told((ident, network), bool(found['udp']))
                    if found['suitable']:
                        return dict(id=ident, nat=found)
    except asyncio.CancelledError:
        from .steps import _surely
        await _surely(back())
        raise
    await back()
    raise UnblockError('no_calls_server')


@action('game.answer', choice=str)
def game_answer(service, choice):
    """Answer the silent-server prompt while game mode holds protection closed."""
    if choice not in ('switch', 'wait'):
        raise UnblockError('invalid_request')
    game = service.game
    if choice == 'wait':
        if game.silent is not None:
            game.silent = dict(game.silent, waiting=True)
            game.holds = True
            service.connection.look()
        return dict(choice='wait', holds=game.holds)
    game.silent = None
    game.holds = False
    game._last_server = None
    connection = service.connection
    connection.look()
    session = connection.session
    if session is not None:
        release = getattr(session, 'release_game_lock', None)
        if release is not None:
            release()
        else:
            connection.look_again()
    return dict(choice='switch', holds=False)


@action('game.minecraft', enabled=bool, agree=(bool, False), servers=(list, None))
def game_minecraft(service, enabled, agree, servers):
    """Toggle the ready-made Minecraft direct rule. Enabling requires explicit IP-exposure consent."""
    if enabled:
        if agree is not True:
            raise UnblockError('consent_required')
        cleaned = clean_minecraft_servers(servers) if servers is not None else list(
            service.options().get('minecraft_servers') or ())
        service.save_options(dict(minecraft_direct=True, minecraft_servers=cleaned))
    else:
        changes = dict(minecraft_direct=False)
        if servers is not None:
            changes['minecraft_servers'] = clean_minecraft_servers(servers)
        service.save_options(changes)
    service.connection.look()
    if service.connection.session is not None:
        from . import rules as service_rules
        service.loop.submit(service_rules.follow(service))
    return service.game.view()['minecraft']
