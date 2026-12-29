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
import threading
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
MINECRAFT_INVITE_PRESETS = ('minecraft_java', 'minecraft_bedrock')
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


def _peer_protection(service):
    """Build protection flags for peer invite checks (protection always wins)."""
    options = service.options()
    conn = getattr(service, 'connection', None)
    active_settings = {}
    if conn is not None and (getattr(conn, 'session', None) is not None or getattr(conn, 'starting', False)):
        raw = getattr(conn, 'settings', None)
        if type(raw) is dict:
            active_settings = raw
    saved_shield = options.get('shield', 'one')
    active_shield = active_settings.get('shield', saved_shield)
    closed = False
    promise = getattr(service, 'promise', None)
    if promise is not None:
        with suppress(Exception):
            closed = bool(promise.closed_wish())
    guard = getattr(service, 'guard', None)
    guard_holds = bool(getattr(guard, 'holds', False))
    tor_tool = (getattr(service, 'tools', None) or {}).get('tor')
    tor_running = tor_tool is not None
    chain = list(options.get('chain') or ()) or list(active_settings.get('chain') or ())
    return dict(
        kill_switch=bool(options.get('kill_switch') is True or active_settings.get('kill_switch') is True),
        always_hide=bool(
            options.get('hide_address') is True
            or active_settings.get('hide_address') is True
            or closed
            or guard_holds
        ),
        strict_network=bool(options.get('strict_network') is True or active_settings.get('strict_network') is True),
        shield='two' if saved_shield in ('two', 'sealed') or active_shield in ('two', 'sealed') else 'one',
        chain=chain,
        use_tor=bool(
            options.get('use_tor') is True
            or active_settings.get('use_tor') is True
            or saved_shield == 'tor'
            or active_shield == 'tor'
            or tor_running
        ),
    )


def _empty_invite_view(conflicts=()):
    return dict(
        running=False,
        stopped_by_protection=False,
        blocked_by_protection=list(conflicts),
        host_tunnel_ip='10.66.0.1',
        listen_port=51820,
        gate_tcp_port=None,
        gate_udp_port=None,
        counts=dict(pending=0, active=0, revoked=0, expired=0),
        connected_count=0,
        peers=[],
    )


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
        self._peer_lock = threading.RLock()
        self._peer_store = None
        self._peer_stamp = None
        self._peer_session = None

    def _peers_path(self):
        return self._service.data / 'vpn-peers' / 'peers.json'

    def _peers_stat(self):
        path = self._peers_path()
        try:
            info = path.stat()
            return (info.st_mtime_ns, info.st_size)
        except OSError:
            return None

    def _get_peer_store(self, *, create=False):
        from proxy_workbench.vpn import peers as vpn_peers
        from proxy_workbench.vpn.exits import VpnError
        with self._peer_lock:
            stamp = self._peers_stat()
            if not create and self._peer_store is None and stamp is None:
                return None
            running = self._peer_session is not None and self._peer_session.running
            if self._peer_store is None or (not running and stamp != self._peer_stamp):
                try:
                    self._peer_store = vpn_peers.PeerStore(self._service.data)
                    self._peer_stamp = self._peers_stat()
                except VpnError as exc:
                    raise UnblockError(exc.code) from None
            return self._peer_store

    def _ensure_peer_session(self, store, protection):
        from proxy_workbench.vpn.exits import VpnError
        from proxy_workbench.vpn.peer_tunnel import PeerSession
        with self._peer_lock:
            if self._peer_session is None or self._peer_session.store is not store:
                if self._peer_session is not None:
                    self._peer_session.stop()
                self._peer_session = PeerSession(store)
            try:
                state = self._peer_session.start(protection=protection)
            except VpnError as exc:
                raise UnblockError(exc.code) from None
            self._peer_stamp = self._peers_stat()
            return state

    def _stop_peer_session_if_idle(self, store, *, clear_stopped_flag=False):
        with self._peer_lock:
            rows = store.status()['peers']
            mc_live = sum(
                1 for row in rows
                if row['preset'] in MINECRAFT_INVITE_PRESETS and row['state'] in ('pending', 'active')
            )
            if mc_live == 0 and self._peer_session is not None:
                self._peer_session.stop()
                if clear_stopped_flag:
                    self._peer_session.stopped_by_protection = False
            self._peer_stamp = self._peers_stat()

    def enforce_invite_protection(self):
        with self._peer_lock:
            session = self._peer_session
            if session is None or not session.running:
                return False
            stopped = session.enforce_protection(_peer_protection(self._service))
        if stopped:
            self._service.connection.look()
        return stopped

    def close(self):
        with self._peer_lock:
            session = self._peer_session
            if session is not None:
                session.stop()

    def invite_view(self):
        from proxy_workbench.vpn import peers as vpn_peers
        from proxy_workbench.vpn.exits import VpnError
        conflicts = vpn_peers.protection_conflicts(_peer_protection(self._service))
        with self._peer_lock:
            session = self._peer_session
            session_state = session.state() if session is not None else dict(
                running=False, stopped_by_protection=False, tcp_port=None, udp_port=None, peers={},
            )
            try:
                store = self._get_peer_store(create=False)
            except (UnblockError, VpnError):
                return dict(
                    _empty_invite_view(conflicts),
                    running=bool(session_state['running']),
                    stopped_by_protection=bool(session_state['stopped_by_protection']),
                )
            if store is None:
                return dict(
                    _empty_invite_view(conflicts),
                    running=bool(session_state['running']),
                    stopped_by_protection=bool(session_state['stopped_by_protection']),
                )
            try:
                status = store.status()
            except VpnError:
                return _empty_invite_view(conflicts)
            activity = session_state.get('peers') or {}
            mc_all = [row for row in status['peers'] if row['preset'] in MINECRAFT_INVITE_PRESETS]
            mc_counts = dict(
                pending=sum(1 for row in mc_all if row['state'] == 'pending'),
                active=sum(1 for row in mc_all if row['state'] == 'active'),
                revoked=sum(1 for row in mc_all if row['state'] == 'revoked'),
                expired=sum(1 for row in mc_all if row['state'] == 'expired'),
            )
            mc_peers = []
            for row in mc_all:
                if row['state'] not in ('pending', 'active'):
                    continue
                ports = row.get('ports') or []
                act = activity.get(row['peer_id']) or {}
                mc_peers.append(dict(
                    peer_id=row['peer_id'],
                    label=row['label'],
                    preset=row['preset'],
                    state=row['state'],
                    ports=ports,
                    game_address=f"{status['host_tunnel_ip']}:{ports[0]['port']}" if ports else None,
                    peer_ip=row['peer_ip'],
                    created_at=row['created_at'],
                    expires_at=row['expires_at'],
                    claimed_at=row['claimed_at'],
                    nat=row.get('nat', {}),
                    connected=bool(act.get('connected', False)),
                    active_streams=int(act.get('active_streams', 0)),
                    udp_sessions=int(act.get('udp_sessions', 0)),
                    connections=int(act.get('connections', 0)),
                    first_seen_at=act.get('first_seen_at'),
                    last_seen_at=act.get('last_seen_at'),
                ))
            return dict(
                running=bool(session_state['running']),
                stopped_by_protection=bool(session_state['stopped_by_protection']),
                blocked_by_protection=list(conflicts),
                host_tunnel_ip=status['host_tunnel_ip'],
                listen_port=status['listen_port'],
                gate_tcp_port=session_state['tcp_port'],
                gate_udp_port=session_state['udp_port'],
                counts=mc_counts,
                connected_count=sum(1 for row in mc_peers if row['connected']),
                peers=mc_peers,
            )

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
        self.enforce_invite_protection()
        with self._peer_lock:
            session = self._peer_session
            store = self._peer_store
            if session is not None and session.running and store is not None:
                with suppress(Exception):
                    store.sweep()
                    self._stop_peer_session_if_idle(store)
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
            invite=self.invite_view(),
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


@action('game.invite.create', preset=(str, 'minecraft_java'), port=(int, None),
        label=(str, 'Minecraft'), endpoint=(str, None), relay=(str, None), agree=(bool, False))
def game_invite_create(service, preset, port, label, endpoint, relay, agree):
    """Create a one-port Minecraft WireGuard invitation with share link and QR SVG."""
    from proxy_workbench.vpn import peers as vpn_peers
    from proxy_workbench.vpn.exits import VpnError
    from ..sharing import share

    if agree is not True:
        raise UnblockError('consent_required')
    if preset not in MINECRAFT_INVITE_PRESETS:
        raise UnblockError('invalid_preset')

    clean_label = (label or '').strip() or 'Minecraft'
    clean_endpoint = (endpoint or '').strip() or None if type(endpoint) is str else endpoint
    clean_relay = (relay or '').strip() or None if type(relay) is str else relay
    with service.game._peer_lock:
        protection = _peer_protection(service)
        if vpn_peers.protection_conflicts(protection):
            raise UnblockError('blocked_by_protection')
        claimed = None
        store = None
        try:
            store = service.game._get_peer_store(create=True)
            preview = store.preview(
                preset,
                label=clean_label,
                port=port,
                endpoint=clean_endpoint,
                relay_endpoint=clean_relay,
                protection=protection,
            )
            issued = store.create_invite(preview['confirm'], protection=protection)
            claimed = store.claim(issued.take())
            try:
                service.game._ensure_peer_session(store, protection)
            except BaseException:
                with suppress(Exception):
                    store.revoke(claimed.peer_id)
                with suppress(Exception):
                    service.game._stop_peer_session_if_idle(store)
                raise
            host_wg = store.active_wg_config()
        except VpnError as exc:
            raise UnblockError(exc.code) from None
        invite_view = service.game.invite_view()

    qr = share.qr_svg(claimed.client_wg)
    return dict(
        peer_id=claimed.peer_id,
        label=clean_label,
        preset=claimed.preset,
        ports=[rule.to_dict() for rule in claimed.ports],
        game_address=claimed.minecraft_lan_hint,
        endpoint=preview['endpoint'],
        expires_at=claimed.expires_at,
        nat=dict(claimed.nat),
        closed_scope=list(preview['closed_scope']),
        link=claimed.client_link,
        qr_svg=qr,
        client_wg=claimed.client_wg,
        host_wg=host_wg,
        invite=invite_view,
    )


@action('game.invite.revoke', peer_id=str)
def game_invite_revoke(service, peer_id):
    """Revoke one Minecraft peer invitation and stop the gate if idle."""
    from proxy_workbench.vpn.exits import VpnError

    with service.game._peer_lock:
        store = service.game._get_peer_store(create=False)
        if store is None:
            raise UnblockError('peer_not_found')
        try:
            rows = store.status()['peers']
            target = next((row for row in rows if row['peer_id'] == peer_id), None)
            if target is None or target['preset'] not in MINECRAFT_INVITE_PRESETS:
                raise UnblockError('peer_not_found')
            revoked = store.revoke(peer_id)
            service.game._stop_peer_session_if_idle(store, clear_stopped_flag=True)
        except VpnError as exc:
            raise UnblockError(exc.code) from None
        invite_view = service.game.invite_view()
    return dict(
        peer_id=peer_id,
        revoked=revoked,
        invite=invite_view,
    )


@action('game.invite.close')
def game_invite_close(service):
    """Revoke every active/pending Minecraft peer and stop the gate when idle."""
    from proxy_workbench.vpn.exits import VpnError

    with service.game._peer_lock:
        store = service.game._get_peer_store(create=False)
        if store is None:
            if service.game._peer_session is not None:
                service.game._peer_session.stop()
                service.game._peer_session.stopped_by_protection = False
            return dict(revoked=0, invite=service.game.invite_view())
        count = 0
        try:
            rows = store.status()['peers']
            for row in rows:
                if row['preset'] in MINECRAFT_INVITE_PRESETS and row['state'] in ('pending', 'active'):
                    if store.revoke(row['peer_id']):
                        count += 1
            service.game._stop_peer_session_if_idle(store, clear_stopped_flag=True)
        except VpnError as exc:
            raise UnblockError(exc.code) from None
        invite_view = service.game.invite_view()
    return dict(
        revoked=count,
        invite=invite_view,
    )
