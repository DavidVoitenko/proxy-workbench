"""Window actions for remote access to the home computer (idea 218).

Uses the existing `vpn.peers.PeerStore` and `vpn.peer_tunnel.PeerSession` strictly on
loopback (`open_router_ports=False`). Access starts disabled, requires an explicit expiry
time, always yields to active protection modes, and never leaks secrets into status views.
"""
from __future__ import annotations

from contextlib import suppress
import hashlib
from pathlib import Path
import secrets
import threading
import time

from proxy_workbench.vpn import peer_tunnel, peers
from proxy_workbench.vpn.exits import VpnError
from . import door_actions, share
from ..service.game import MINECRAFT_INVITE_PRESETS
from ..service.jobs import action, blocking
from ..service.tools import Tool


_TOOL = 'homepc'
_FLAG = '_homepc_stopped_by_protection'
_OFFER_ATTR = '_homepc_offer'
_LOCK = threading.RLock()

_SCOPE_PRESETS = {
    'desktop': 'desktop',
    'files': 'files',
    'moonlight': 'moonlight',
    'steam_link': 'steam_link',
}

_SCOPE_PORTS = {
    'desktop': peers.PRESETS['desktop'].default_ports,
    'desktop_vnc': (peers.PortRule('tcp', 5900),),
    'files': peers.PRESETS['files'].default_ports,
    'files_smb': (peers.PortRule('tcp', 445),),
    'moonlight': peers.PRESETS['moonlight'].default_ports,
    'steam_link': peers.PRESETS['steam_link'].default_ports,
}


def _store_path(service) -> Path:
    return Path(service.data) / 'vpn-peers' / 'peers.json'


def _offer_hash(token: str) -> str:
    return hashlib.sha256(b'pwb-homepc-offer-v1\0' + token.encode('ascii')).hexdigest()


def _protection(service) -> dict:
    opts = service.options()
    promised = service.promise.options()
    connection = service.connection
    # A connection for one time can have a chain or Tor that is not saved. Its kill switch may belong to the card of the
    # whole computer and is no wish of the person, see `Promise.options`.
    now = connection.settings if connection.session is not None or connection.starting else {}
    shield = next((level for source in (promised, opts, now) if (level := source.get('shield', 'one')) != 'one'), 'one')
    return {
        'kill_switch': bool(opts.get('kill_switch') or promised.get('kill_switch')),
        'always_hide': bool(opts.get('hide_address') or promised.get('hide_address') or now.get('hide_address')),
        'strict_network': bool(opts.get('strict_network') or now.get('strict_network')),
        'shield': shield,
        'chain': list(opts.get('chain') or now.get('chain') or ()),
        'use_tor': bool(opts.get('use_tor') or now.get('use_tor')),
        'tor_active': 'tor' in service.tools,
    }


def _empty_view(service) -> dict:
    conflicts = list(peers.protection_conflicts(_protection(service), bypasses_vpn=True))
    return {
        'enabled': False,
        'running': False,
        'stopped_by_protection': bool(getattr(service, _FLAG, False)),
        'host_tunnel_ip': peers.HOST_TUNNEL_IP,
        'listen_port': peers.DEFAULT_WG_PORT,
        'counts': {
            'pending': 0,
            'active': 0,
            'revoked': 0,
            'expired': 0,
            'connected': 0,
        },
        'peers': [],
        'protection_conflicts': conflicts,
    }


def _session_of(service) -> peer_tunnel.PeerSession | None:
    tool = service.tools.get(_TOOL)
    return getattr(tool, 'session', None) if tool is not None else None


def _own(store: peers.PeerStore) -> list[dict]:
    """The devices of this window. A friend in Minecraft is in the same list and has a window of its own."""
    return [row for row in store.status()['peers'] if row['preset'] not in MINECRAFT_INVITE_PRESETS]


def _live(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row['state'] in ('pending', 'active')]


def _format_view(service, store: peers.PeerStore, session: peer_tunnel.PeerSession | None) -> dict:
    summary, own = store.status(), _own(store)
    live = session.connected_peers() if session is not None and session.running else {}
    rows = []
    connected_count = 0
    for item in own:
        info = live.get(item['peer_id'])
        tcp = int(info['tcp']) if info else 0
        udp = int(info['udp']) if info else 0
        is_connected = bool(info and info['connected'])
        if is_connected:
            connected_count += 1
        rows.append({
            **item,
            'connected': is_connected,
            'live_connections': tcp + udp,
            'last_seen': info['last_seen'] if info else None,
        })
    counts = {state: sum(row['state'] == state for row in own) for state in summary['counts']}
    counts['connected'] = connected_count
    running = bool(session is not None and session.running)
    stopped = bool(getattr(service, _FLAG, False) or (session is not None and session.stopped_by_protection))
    conflicts = list(peers.protection_conflicts(_protection(service), bypasses_vpn=True))
    return {
        'enabled': bool(summary['enabled'] and _live(own)),
        'running': running,
        'stopped_by_protection': stopped,
        'host_tunnel_ip': summary['host_tunnel_ip'],
        'listen_port': summary['listen_port'],
        'counts': counts,
        'peers': rows,
        'protection_conflicts': conflicts,
    }


def view(service, *, safe: bool = False) -> dict:
    """Read-only status for `Service.state()` and `homepc.status`. Never creates storage."""
    files, door, visit = _files_view(service, safe), door_actions.door_view(service), door_actions.visit_view(service)
    # The page asks again and again while something here runs, whichever of the three it is.
    return {**files, 'files': files['running'], 'running': files['running'] or door['running'] or visit['running'],
            'door': door, 'visit': visit}


def _files_view(service, safe):
    """The second way: WireGuard files that the person applies by hand."""
    session = _session_of(service)
    if session is None and not _store_path(service).exists():
        return _empty_view(service)
    try:
        return _format_view(service, service.peers(), session)
    except VpnError:
        if safe:
            return {**_empty_view(service), 'storage_error': True}
        raise


def _resolve_selection(
    preset: str | None,
    scope: list | None,
    port: int | None,
    protocol: str,
    ports: list | None,
) -> tuple[str, int | None, str, list[peers.PortRule] | None]:
    if scope is not None:
        if type(scope) is not list or not scope:
            raise VpnError('invalid_ports')
        unique = list(dict.fromkeys(scope))
        if any(type(item) is not str for item in unique):
            raise VpnError('invalid_ports')
        valid = set(_SCOPE_PORTS) | {'custom'}
        if any(item not in valid for item in unique):
            raise VpnError('invalid_ports')
        if len(unique) == 1 and unique[0] in _SCOPE_PRESETS and ports is None and port is None:
            return _SCOPE_PRESETS[unique[0]], None, protocol, None
        rules: list[peers.PortRule] = []
        for item in unique:
            if item == 'custom':
                if port is None:
                    raise VpnError('invalid_port')
                rules.extend(peers.resolve_ports('single', port=port, protocol=protocol))
            else:
                rules.extend(_SCOPE_PORTS[item])
        deduped = list(dict.fromkeys(rules))
        if not 1 <= len(deduped) <= peers.MAX_PORTS_PER_PEER:
            raise VpnError('invalid_ports')
        return 'single', None, protocol, deduped

    chosen = preset or ''
    if chosen not in peers.PRESETS or peers.PRESETS[chosen].full_tunnel:
        raise VpnError('invalid_preset')
    if ports is not None:
        parsed = list(peers.resolve_ports(chosen, ports=ports))
        return chosen, None, protocol, parsed
    return chosen, port, protocol, None


def _make_tool(service, session: peer_tunnel.PeerSession) -> Tool:
    async def close_session():
        await blocking(session.stop)

    def refresh():
        with _LOCK:
            if enforce_protection(service):
                return
            session.store.sync()
            session.store.sweep()
            if not _live(_own(session.store)):
                if _session_of(service) is session:
                    session.stop()
                    service.loop.submit(service.drop(_TOOL))

    tool = Tool(
        view=lambda: _format_view(service, session.store, session),
        close=close_session,
        refresh=refresh,
    )
    tool.session = session
    return tool


def _ensure_session(service, store: peers.PeerStore) -> peer_tunnel.PeerSession:
    with _LOCK:
        existing = _session_of(service)
        if existing is not None and existing.running:
            setattr(service, _FLAG, False)
            return existing
        session = peer_tunnel.PeerSession(store)
        session.start(protection=_protection(service), open_router_ports=False)
        tool = _make_tool(service, session)
        try:
            service.loop.run(service.hold(_TOOL, tool))
        except Exception:
            session.stop()
            raise
        setattr(service, _FLAG, False)
        return session


def _drop_tool(service) -> None:
    with _LOCK:
        tool = service.tools.pop(_TOOL, None)
        if tool is not None:
            with suppress(Exception):
                tool.session.stop()


def enforce_protection(service) -> bool:
    """Stop remote access immediately when any active protection rule conflicts with it."""
    closed = door_actions.enforce(service)
    with _LOCK:
        tool = service.tools.get(_TOOL)
        if tool is None:
            return closed
        session = getattr(tool, 'session', None)
        if session is None:
            return closed
        if session.enforce_protection(_protection(service)):
            setattr(service, _FLAG, True)
            service.tools.pop(_TOOL, None)
            service.event('past_stopped', _TOOL)
            return True
        return closed


@action('homepc.status')
def status(service):
    return view(service)


@action(
    'homepc.preview',
    preset=(str, None),
    scope=(list, None),
    label=(str, 'My device'),
    port=(int, None),
    protocol=(str, 'tcp'),
    ports=(list, None),
    ttl_seconds=(int, None),
    invite_ttl_seconds=(int, peers.DEFAULT_INVITE_TTL),
    endpoint=(str, None),
    relay=(str, None),
)
def preview(service, preset, scope, label, port, protocol, ports, ttl_seconds, invite_ttl_seconds, endpoint, relay):
    if type(ttl_seconds) is not int or not peers.MIN_TTL <= ttl_seconds <= peers.MAX_TTL:
        raise VpnError('invalid_ttl')
    chosen_preset, chosen_port, chosen_proto, chosen_ports = _resolve_selection(
        preset, scope, port, protocol, ports
    )
    params = dict(
        preset=chosen_preset,
        label=label,
        port=chosen_port,
        protocol=chosen_proto,
        ports=chosen_ports,
        ttl_seconds=ttl_seconds,
        invite_ttl_seconds=invite_ttl_seconds,
        endpoint=endpoint,
        relay_endpoint=relay,
    )
    with _LOCK:
        result = service.peers().preview(
            chosen_preset,
            label=label,
            port=chosen_port,
            protocol=chosen_proto,
            ports=chosen_ports,
            ttl_seconds=ttl_seconds,
            invite_ttl_seconds=invite_ttl_seconds,
            endpoint=endpoint,
            relay_endpoint=relay,
            protection=_protection(service),
            persist=False,
        )
        token = result['confirm']
        setattr(service, _OFFER_ATTR, {
            'token_hash': _offer_hash(token),
            'expires_at': time.monotonic() + peers.PREVIEW_TTL,
            'params': params,
            'conflicts': tuple(result['protection_conflicts']),
        })
        return result


@action('homepc.enable', confirm=str)
def enable(service, confirm):
    if type(confirm) is not str:
        raise VpnError('confirmation_required')
    with _LOCK:
        prot = _protection(service)
        offer = getattr(service, _OFFER_ATTR, None)
        setattr(service, _OFFER_ATTR, None)
        if offer is not None:
            digest = _offer_hash(confirm)
            if time.monotonic() >= offer['expires_at'] or not secrets.compare_digest(offer['token_hash'], digest):
                raise VpnError('confirmation_required')
            conflicts = tuple(sorted(set(offer['conflicts']) | set(peers.protection_conflicts(prot, bypasses_vpn=True))))
            if conflicts:
                raise VpnError('blocked_by_protection')
            store = service.peers()
            params = offer['params']
            internal = store.preview(
                params['preset'],
                label=params['label'],
                port=params['port'],
                protocol=params['protocol'],
                ports=params['ports'],
                ttl_seconds=params['ttl_seconds'],
                invite_ttl_seconds=params['invite_ttl_seconds'],
                endpoint=params['endpoint'],
                relay_endpoint=params['relay_endpoint'],
                protection=prot,
                persist=False,
            )
            issued = store.create_invite(internal['confirm'], protection=prot)
        elif _store_path(service).exists():
            store = service.peers()
            issued = store.create_invite(confirm, protection=prot)
        else:
            raise VpnError('confirmation_required')
        try:
            session = _ensure_session(service, store)
        except Exception:
            with suppress(Exception):
                store.revoke(issued.peer_id)
            raise
        ticket = issued.take()
        return {
            **issued.public(),
            'ticket': ticket,
            'status': _format_view(service, store, session),
        }


@action('homepc.claim', ticket=str)
def claim(service, ticket):
    with _LOCK:
        if peers.protection_conflicts(_protection(service), bypasses_vpn=True):
            raise VpnError('blocked_by_protection')
        store = service.peers()
        claimed = store.claim(ticket)
        try:
            session = _ensure_session(service, store)
        except Exception:
            with suppress(Exception):
                store.revoke(claimed.peer_id)
            raise
        qr = share.qr_svg(claimed.client_wg) if share.qr_fits(claimed.client_wg) else None
        return {
            **claimed.public(),
            'client_wg': claimed.client_wg,
            'qr_svg': qr,
            'status': _format_view(service, store, session),
        }


@action('homepc.wg_host')
def wg_host(service):
    with _LOCK:
        store = service.peers()
        config = store.active_wg_config()
        info = store.status()
        return {
            'config': config,
            'host_tunnel_ip': peers.HOST_TUNNEL_IP,
            'listen_port': info['listen_port'],
        }


@action('homepc.revoke', peer_id=str)
def revoke(service, peer_id):
    with _LOCK:
        session, store = _session_of(service), service.peers()
        revoked = store.revoke(peer_id)
        if not _live(_own(store)):
            _drop_tool(service)
            session = None
        return {
            'peer_id': peer_id,
            'revoked': revoked,
            'status': _format_view(service, store, session),
        }


@action('homepc.stop')
def stop(service):
    with _LOCK:
        setattr(service, _OFFER_ATTR, None)
        session = _session_of(service)
        if session is None and not _store_path(service).exists():
            setattr(service, _FLAG, False)
            return {'revoked_count': 0, 'status': _empty_view(service)}
        store = service.peers()
        count = sum(store.revoke(row['peer_id']) for row in _live(_own(store)))
        _drop_tool(service)
        setattr(service, _FLAG, False)
        return {
            'revoked_count': count,
            'status': _format_view(service, store, None),
        }
