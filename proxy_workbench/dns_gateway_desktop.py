"""One reviewed, locally pinned DNS Lab choice for one private Desktop listener."""
from __future__ import annotations

import asyncio
import re
import secrets
import time

from . import corporate_bundle, dns_gateway, dns_lab, personal, vpn_distribution
from .proxybroker_serve import _fresh


def _stamp(paths):
    # A running listener never reloads trust. Detect replacement without parsing
    # a potentially large export for each client connection.
    stamps = []
    for path in paths:
        info = corporate_bundle.local_path(path).lstat()
        vpn_distribution._safe(info, private=path.name == 'gateway.json')
        stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    return tuple(stamps)


def _current(paths, stamp):
    try:
        return _stamp(paths) == stamp
    except (ValueError, OSError):
        return False


def _prepare(desk, item, paths, pin):
    store = desk._store('file')
    access = desk._access(store, item)
    endpoint = personal.parse_entry(item['proxy']).endpoint
    with store.resolve(access.id, access_revision=item['revision']) as resolved:
        entry = personal.Entry(endpoint, resolved.username, resolved.password)
        try:
            stamp = _stamp(paths)
            resolver, details = dns_gateway.prepare(
                entry, paths[:2], paths[2], confirm_credentials=False, expected_binding=pin)
            if not _current(paths, stamp):
                raise ValueError
        except dns_lab.LabInputError as exc:
            raise personal.PersonalError(exc.code) from None
        except (ValueError, OSError):
            raise personal.PersonalError('invalid_lab_profile') from None

    async def resolve(selected):
        if not await asyncio.to_thread(_current, paths, stamp):
            raise ValueError('lab_profile_changed')
        return await resolver(selected)

    return resolve, details, stamp


def _account(item):
    return dict(id=item['id'], revision=item['revision'], proxy=item['proxy'])


def action(desk, body):
    if type(body) is not dict:
        raise personal.PersonalError('invalid_request')
    directory = desk.path.parent / 'dns-lab'
    paths = (directory / 'device.yaml', directory / 'gateway.json', directory / 'lab-ca.pem')
    with desk.lock:
        if desk.closed:
            raise personal.PersonalError('unavailable')
        active = getattr(desk.listener, '_dns_lab', None)
        if body == {'action': 'status'}:
            if active:
                details, stamp = active
                return dict(active=dict(details, current=_current(paths, stamp)))
            if desk.listener is not None:
                return dict(occupied=True)
            return dict(accounts=[_account(row) for row in desk._items() if _fresh(row)])
        if body.get('action') == 'stop':
            if (not active or set(body) != {'action', 'listener', 'confirm'}
                    or body['confirm'] is not True or body['listener'] != active[0]['listener']):
                raise personal.PersonalError('confirmation_required')
            desk.handle('disconnect', {})
            return dict(stopped=True)

        start = body.get('action') == 'start'
        fields = {'action', 'ids', 'expected_accesses', 'binding_sha256'}
        if start:
            fields.update(('review', 'confirm', 'confirm_dns'))
        pin = body.get('binding_sha256')
        if (body.get('action') not in ('preview', 'start') or set(body) != fields
                or type(body['ids']) is not list or len(body['ids']) != 1
                or type(pin) is not str or not re.fullmatch('[a-fA-F0-9]{64}', pin)):
            raise personal.PersonalError('invalid_request')
        if desk.listener is not None or desk.running or desk.sync.busy:
            raise personal.PersonalError('busy')
        review = getattr(desk, '_dns_review', None)
        desk._dns_review = None
        item, = desk._selected(body)
        if not _fresh(item):
            raise personal.PersonalError('check_first')
        pin = pin.lower()
        identity = (_account(item), desk._file.unlock_id, pin)
        if start and (body['confirm'] is not True or body['confirm_dns'] is not True
                      or not review or body['review'] != review[0] or identity != review[1]
                      or time.monotonic() >= review[2]):
            raise personal.PersonalError('confirmation_required')
        desk._file.require_current(desk._file.unlock_id)
        resolver, details, stamp = _prepare(desk, item, paths, pin)
        details.update(account=_account(item), binding_sha256=pin)
        if not start:
            ticket = secrets.token_hex(16)
            desk._dns_review = (ticket, identity, time.monotonic() + 120, stamp)
            return dict(candidate=details, review=ticket)
        if stamp != review[3] or time.monotonic() >= review[2]:
            raise personal.PersonalError('preview_expired')
        desk._file.require_current(desk._file.unlock_id)
        desk._open_listener([item], body, upstream_dns=resolver)
        details.update(listener=secrets.token_hex(16), url=desk.listener.info()['url'])
        desk.listener._dns_lab = (details, stamp)
        return dict(active=dict(details, current=_current(paths, stamp)))
