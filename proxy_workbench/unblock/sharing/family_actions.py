"""Local family actions. A preview never changes a server or a protection setting."""
from __future__ import annotations

from dataclasses import dataclass, replace
import secrets

from ..nodes.model import MAX_NODES, UnblockError
from ..nodes.store import MANUAL, PUBLIC
from ..service.jobs import action
from ..service.tools import agreed
from . import family_address, family_links, share


def _guest(service, ident):
    if 'sharing' not in service.tools:
        raise UnblockError('not_running')
    sharing = service.friend()
    state = sharing.state()
    if not state['running'] or state['phase'] != 'running':
        raise UnblockError('not_running')
    for guest in state['guests']:
        if guest['id'] == ident:
            return sharing, guest
    raise UnblockError('guest_not_found')


@action('family.link', id=(str, None), guest=(str, None), consent=(bool, False))
def link(service, id, guest, consent):
    """Use exactly one selected account, even when the owner has many guests."""
    agreed(consent)
    if bool(id) == bool(guest):
        raise UnblockError('invalid_selection')
    if guest:
        from ..nodes.links import parse_link
        sharing, row = _guest(service, guest)
        if row['status'] != 'active':
            raise UnblockError('expired')
        invitation = sharing.invite(guest)
        return dict(family_links.delivery(parse_link(invitation['link'])),
                    limits=row['limits'], expires=invitation['expires'])
    for entry, public in service.entries():
        if public['id'] == id and entry.enabled and entry.node.source == 'personal':
            if not service.shield.unseen([entry.node]):
                raise UnblockError('shield_on')
            return family_links.delivery(entry.node)
    raise UnblockError('unknown_node')


@action('family.guest', guest=str)
def guest(service, guest):
    _, row = _guest(service, guest)
    return dict(limits=row['limits'], expires=row['expires'], status=row['status'],
                outdated=row['invite_outdated'], undo=row['undo'])


@action('family.limits', guest=str, mb=int, days=int, devices=int, consent=(bool, False))
def limits(service, guest, mb, days, devices, consent):
    from .friend import Limits
    agreed(consent)
    if not 50 <= mb <= 1_000_000 or not 1 <= days <= 365 or not 1 <= devices <= 100:
        raise UnblockError('invalid_limits')
    sharing, row = _guest(service, guest)
    # Preserve the owner's existing speed cap and usage counters.
    sharing.set_limits(guest, replace(Limits(**row['limits']), mb_per_day=mb, days=days, devices=devices), undo=True)


@action('family.restore', guest=str)
def restore(service, guest):
    """Take back the last change of this guest's limits, with the earlier term."""
    _guest(service, guest)[0].restore_limits(guest)


@action('family.address', consent=(bool, False))
def address(service, consent):
    """One message about the present address for all guests. It holds no keys, see `family_address`."""
    agreed(consent)
    if 'sharing' not in service.tools:
        raise UnblockError('not_running')
    found = service.friend().address_message()
    text = found['text']
    return dict(found, qr_svg=share.qr_svg(text) if share.qr_fits(text) else None)


@action('family.report')
def report(service):
    """Only closed categories and counts. Never copy a reason, name or address into the report."""
    session = service.connection.view()
    phase = session.get('phase')
    if phase not in ('connected', 'checking', 'reconnecting', 'blocked', 'starting', 'stopped', 'paused'):
        phase = 'unknown'
    entries = [entry for entry, _ in service.entries() if entry.enabled]
    issue = 'other'
    code = session.get('code')
    if not service.core()['installed']:
        issue = 'core'
    elif code in ('auth', 'invalid_credentials', 'login_refused'):
        issue = 'login'
    elif code in ('offline', 'no_network', 'no_route'):
        issue = 'offline'
    elif code in ('sites_not_open', 'site_unreachable', 'dns_failed'):
        issue = 'sites'
    elif code in ('no_working_node', 'server_unavailable', 'timeout', 'server_silent'):
        issue = 'server'
    elif not entries:
        issue = 'empty'
    elif not code:
        issue = 'none'
    checked = [entry.check for entry in entries if entry.check]
    return dict(phase=phase, issue=issue, enabled=len(entries), checked=len(checked),
                passed=sum(check['ok'] is True for check in checked))


def review(service, nodes):
    """Skip existing nodes, even disabled ones. A public find never promotes an account to personal."""
    known = {node.key for node in service.store.nodes(enabled=None)}
    if nodes[0].source == PUBLIC:
        known.update(service.store.unwanted())
    fresh = tuple(node for node in nodes if node.key not in known)
    return dict(servers=[dict(kind=n.kind, server=n.server, port=n.port) for n in fresh],
                skipped=len(nodes) - len(fresh), public=nodes[0].source == PUBLIC,
                confirm=service.confirm.issue('family.apply', fresh) if fresh else None)


@dataclass(frozen=True)
class _Move:
    """A new address of servers that are saved already."""

    change: family_address.Change
    before: int | None          # The time of the message that was used earlier.


def _follow(service, pairs):
    """What the person has chosen for a server stays with it at the new address."""
    ids = {old.key[:16]: new.key[:16] for old, new in pairs}
    changes = {}
    for name in ('names', 'promised', 'stars'):
        table = service.private.get(name, {})
        if table.keys() & ids.keys():
            changes[name] = {ids.get(ident, ident): value for ident, value in table.items()}
    if service.private.get('selected') in ids:
        changes['selected'] = ids[service.private.get('selected')]
    pins = service.private.get('site_pins', {})
    if any(type(ident) is str and ident in ids for ident in pins.values()):
        changes['site_pins'] = {site: ids.get(ident, ident) if type(ident) is str else ident for site, ident in pins.items()}
    options = service.private.get('options', {})
    if any(ident[:16] in ids for ident in options.get('chain') or ()):
        changes['options'] = dict(options, chain=[ids.get(ident[:16], ident) for ident in options['chain']])
    if changes:
        service.private.set(**changes)


def _review_move(service, text):
    """Only servers that came as a link are moved. A subscription brings its new address itself."""
    nodes = [entry.node for entry in service.store.entries(source='personal') if entry.manual]
    change = family_address.read(text, nodes)
    before = service.private.get('family_moves', {}).get(change.issuer)
    if type(before) is int and change.at < before:
        raise UnblockError('plan_outdated')         # An old message must not lead back to an old address.
    rows = [dict(kind=new.kind, server=new.server, port=new.port) for _, new in change.pairs]
    return dict(servers=rows, skipped=0, public=False, move=dict(
        old=sorted({old.server for old, _ in change.pairs}), new=change.place, at=change.at),
        confirm=service.confirm.issue('family.apply', _Move(change, before)) if rows else None)


def _move(service, plan):
    service.store.move(plan.change.pairs)
    _follow(service, plan.change.pairs)
    service.private.merge('family_moves', **{plan.change.issuer: plan.change.at})
    service.connection.renew()          # A VPN that is on goes on at the new address.
    return dict(moved=len(plan.change.pairs), undo=service.confirm.issue('family.undo', plan))


def _move_back(service, plan):
    back = [(new, old) for old, new in plan.change.pairs]
    service.store.move(back)
    _follow(service, back)
    service.private.merge('family_moves', **{plan.change.issuer: plan.before})
    service.connection.renew()
    return dict(restored=len(back))


@action('family.preview', text=str)
def preview(service, text):
    if family_address.find(text):
        return _review_move(service, text)
    return review(service, (family_links.decode(text),))


@action('family.apply', confirm=str)
def apply(service, confirm):
    fresh = service.confirm.take('family.apply', confirm)
    if isinstance(fresh, _Move):
        return _move(service, fresh)
    owner = PUBLIC if fresh[0].source == PUBLIC else MANUAL
    if owner == PUBLIC and not service.options()['allow_public']:
        raise UnblockError('public_nodes_need_consent')
    store = service.store
    # Hold the store's process lock across comparison and write. Ordinary add_text
    # can claim a duplicate and evict an older public node when the list is full.
    with store._edit() as state:
        if len(state.nodes) + len(fresh) > MAX_NODES:
            raise UnblockError('too_many_nodes')
        if any(n.key in state.nodes or owner == PUBLIC and n.key in state.removed for n in fresh):
            raise UnblockError('review_changed')
        store._own(state, fresh, owner)
        receipt = {n.key: state.nodes[n.key] for n in fresh}
    return dict(added=len(fresh), undo=service.confirm.issue('family.undo', receipt))


@action('family.undo', confirm=str)
def undo(service, confirm):
    with service.confirm._lock:
        plan = service.confirm._plans.get('family.undo')
    if plan and isinstance(plan[2], _Move):
        return _move_back(service, service.confirm.take('family.undo', confirm))
    if service.connection.view()['phase'] != 'stopped':
        raise UnblockError('stop_first')
    with service.confirm._lock:
        saved = service.confirm._plans.get('family.undo')
        if saved is None or type(confirm) is not str or not confirm.isascii() or not secrets.compare_digest(saved[0], confirm):
            raise UnblockError('confirm_expired')
        if service.confirm._clock() >= saved[1]:
            del service.confirm._plans['family.undo']
            raise UnblockError('confirm_expired')
        receipt = saved[2]
    pinned = {ident[:16] for ident in service.options()['chain']}
    pinned.add(service.private.get('selected'))
    pinned.update(service.private.get('names') or ())
    if any(key[:16] in pinned for key in receipt):
        raise UnblockError('in_use')
    receipt = service.confirm.take('family.undo', confirm)
    # Never remove a subsequent subscription, changed entry or a public node
    # through remove(), which would also blacklist it on future collections.
    with service.store._edit() as state:
        # Identity also catches remove + re-add of the same key in the same second.
        if any(state.nodes.get(key) is not row or not row.enabled or
               row.owners != [PUBLIC if row.node.source == PUBLIC else MANUAL]
               for key, row in receipt.items()):
            raise UnblockError('review_changed')
        for key in receipt:
            del state.nodes[key]
    return dict(removed=len(receipt))
