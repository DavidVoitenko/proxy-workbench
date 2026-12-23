"""One reviewed, locally pinned DNS Lab choice for one private Desktop listener."""
from __future__ import annotations

import asyncio
import base64
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time

from proxy_workbench.base import local_files as corporate_bundle
from ..corporate import ca as corporate_ca
from proxy_workbench.vpn.devices import bundle as device_bundle
from proxy_workbench.vpn.clients import policy_review as device_policy_review
from . import gateway as dns_gateway, lab as dns_lab
from proxy_workbench.proxies.own import desk as personal
from .. import router_profile
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.integrations.proxybroker.serve import _fresh


def _stamp(paths):
    # A running listener never reloads trust. Detect replacement without parsing
    # a potentially large export for each client connection.
    stamps = []
    for path in paths:
        info = dns_lab._local_path(path).lstat()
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


def _decode(value, limit):
    if type(value) is not str or not 0 < len(value) <= 4 * ((limit + 2) // 3):
        raise ValueError
    raw = base64.b64decode(value, validate=True)
    if not 0 < len(raw) <= limit or base64.b64encode(raw).decode('ascii') != value:
        raise ValueError
    return raw


def _uploads(body):
    try:
        source = _decode(body['source'], device_policy_review._MAX_BYTES)
        selection = _decode(body['selection'], 1024)
        pem = _decode(body['pem'], corporate_ca.MAX_PEM_BYTES)
        # Keep credentials and key files out of even the temporary review directory.
        if any('username' in row for row in router_profile._review(source)['proxies']):
            raise ValueError
        corporate_ca._certificates(pem)
        data = json.loads(selection.decode('utf-8'), object_pairs_hook=dns_lab._unique)
        if (type(data) is not dict or set(data) != {'schema', 'transport', 'server', 'binding_sha256'}
                or type(data['schema']) is not int or data['transport'] not in ('dot', 'doh')):
            raise ValueError
        dns_lab.parse_server(data['server'])
        if data['binding_sha256'] != body['binding_sha256'].lower():
            raise personal.PersonalError('lab_binding_mismatch')
        return {'device.yaml': source, 'gateway.json': selection, 'lab-ca.pem': pem}
    except (ValueError, RecursionError):
        raise personal.PersonalError('invalid_dns_files') from None


def _import_files(desk, body, item, identity, directory, review):
    files = _uploads(body)
    pin = identity[2]
    try:
        target = dns_lab._local_path(directory)
        parent = target.parent.lstat()
        if os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022):
            raise ValueError
        if os.path.lexists(target):
            raise FileExistsError
        # The public binding covers the selection's meaning. Also pin the
        # exact uploaded bytes (including JSON formatting) and data directory.
        hashes = tuple(hashlib.sha256(raw).digest() for raw in files.values())
        plan = ('import', identity, parent.st_dev, parent.st_ino, hashes)
        saving = body['action'] == 'import-save'
        if saving and (body['confirm'] is not True or not review or body['review'] != review[0]
                       or plan != review[1] or time.monotonic() >= review[2]):
            raise personal.PersonalError('confirmation_required')

        # Use the normal file-based DNS validators unchanged. No uploaded
        # filenames, paths, or resolver settings are accepted from the browser.
        with tempfile.TemporaryDirectory(prefix='pwb-dns-') as temp, ExitStack() as review_files:
            directory = Path(temp)
            if os.name == 'nt':
                from proxy_workbench.base.storage.private_windows import _Windows
                directory = dns_lab._local_path(directory / 'review')
                api = _Windows(directory)
                api.directory(review_files, directory, create=True, private=True, staged=True)
            paths = tuple(directory / name for name in files)
            for path, raw in zip(paths, files.values()):
                corporate_bundle._write(None, path, raw, {})
            _, details, _ = _prepare(desk, item, paths, pin)
        if not saving:
            ticket = secrets.token_hex(16)
            desk._dns_review = (ticket, plan, time.monotonic() + 120)
            return dict(import_candidate=dict(details, account=identity[0], binding_sha256=pin), review=ticket)

        def recheck():
            desk._file.require_current(identity[1])
            current, = desk._selected(body)
            if (not _fresh(current) or _account(current) != identity[0] or time.monotonic() >= review[2]):
                raise personal.PersonalError('preview_expired')

        if os.name == 'nt':
            from . import lab_windows as dns_lab_windows
            dns_lab_windows.publish_bundle(target, parent, files, recheck)
        else:
            device_bundle._publish(target, parent, files, recheck)
        vpn_distribution._safe(target.lstat(), directory=True)
        for name, raw in files.items():
            with vpn_distribution._read(dns_lab._local_path(target / name)) as (stream, info):
                if info.st_size != len(raw) or stream.read(len(raw) + 1) != raw:
                    raise ValueError
    except FileExistsError:
        raise personal.PersonalError('dns_folder_exists') from None
    except (ValueError, OSError, NotImplementedError):
        raise personal.PersonalError('invalid_lab_profile') from None


def action(desk, body):
    if type(body) is not dict:
        raise personal.PersonalError('invalid_request')
    if body.get('action') in ('region-preview', 'region-apply'):
        from . import gateway_region as dns_gateway_region
        return dns_gateway_region.action(desk, body)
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
            return dict(accounts=[_account(row) for row in desk._items() if _fresh(row)],
                        import_available=not os.path.lexists(directory))
        if body.get('action') == 'stop':
            if (not active or set(body) != {'action', 'listener', 'confirm'}
                    or body['confirm'] is not True or body['listener'] != active[0]['listener']):
                raise personal.PersonalError('confirmation_required')
            desk.handle('disconnect', {})
            return dict(stopped=True)

        start = body.get('action') == 'start'
        importing = body.get('action') in ('import-preview', 'import-save')
        fields = {'action', 'ids', 'expected_accesses', 'binding_sha256'}
        if start:
            fields.update(('review', 'confirm', 'confirm_dns'))
        if importing:
            fields.update(('source', 'selection', 'pem'))
            if body['action'] == 'import-save':
                fields.update(('review', 'confirm'))
        pin = body.get('binding_sha256')
        if (body.get('action') not in ('preview', 'start', 'import-preview', 'import-save') or set(body) != fields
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
        if importing:
            candidate = _import_files(desk, body, item, identity, directory, review)
            if candidate:
                return candidate
            # Reopen the published files. Only this fresh, separate review
            # can authorize a subsequent listener start.
        resolver, details, stamp = _prepare(desk, item, paths, pin)
        details.update(account=_account(item), binding_sha256=pin)
        if not start:
            ticket = secrets.token_hex(16)
            desk._dns_review = (ticket, identity, time.monotonic() + 120, stamp)
            response = dict(candidate=details, review=ticket)
            if importing:
                response['saved'] = True
            return response
        if stamp != review[3] or time.monotonic() >= review[2]:
            raise personal.PersonalError('preview_expired')
        desk._file.require_current(desk._file.unlock_id)
        desk._open_listener([item], body, upstream_dns=resolver)
        details.update(listener=secrets.token_hex(16), url=desk.listener.info()['url'])
        desk.listener._dns_lab = (details, stamp)
        return dict(active=dict(details, current=_current(paths, stamp)))
