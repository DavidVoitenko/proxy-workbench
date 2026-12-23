"""Explicit offline migration from a local list of the owner's Scrapoxy accesses."""
from __future__ import annotations

from collections import Counter
import csv
from dataclasses import dataclass, field
import hashlib
import hmac
import io
import json
import re
import secrets
import sqlite3
import time

from proxy_workbench.proxies.own import desk as personal, imports as personal_import
from proxy_workbench.base import route_policy, secrets as vaults
from .group import Group, group_action


# Strict list schemas. Do not select arbitrary fields out of a project backup.
_COLUMNS = {
    'protocol': 'scheme', 'type': 'scheme', 'scheme': 'scheme',
    'host': 'host', 'hostname': 'host', 'ip': 'host', 'address': 'host',
    'port': 'port', 'username': 'user', 'login': 'user', 'user': 'user',
    'password': 'password', 'pass': 'password',
}
_NAMES = {'scheme': 'protocol', 'host': 'host', 'port': 'port', 'user': 'username', 'password': 'password'}
_URI = re.compile(r'^[A-Za-z][A-Za-z0-9+.-]*://')
_BARE = re.compile(r'(?:[A-Za-z0-9-]+\.[A-Za-z0-9.-]+|localhost|\[[0-9A-Fa-f:.]+\]):[0-9]+(:.*)?')
_NATIVE = 'Scrapoxy Proxy List'
_TRANSPORT = {'key', 'type', 'address', 'auth'}
_IGNORED = {'id', 'projectId', 'connectorId', 'timeoutDisconnected', 'timeoutUnreachable',
            'disconnectedTs', 'fingerprint', 'fingerprintError'}
_ISSUES = {'invalid_address', 'unsupported_scheme', 'invalid_table', 'invalid_credentials',
           'conflicting_password', 'too_long', 'invalid_freeproxy', 'key_mismatch'}


def _columns(names):
    roles = [_COLUMNS.get(key.strip().lower()) for key in names]
    if (None in roles or len(set(roles)) != len(roles)
            or set(roles) not in ({'scheme', 'host', 'port'}, set(_NAMES))):
        raise personal_import.FormatError('invalid_table')
    return roles


def _json_rows(text):
    document = json.loads(text, object_pairs_hook=route_policy.unique_fields)
    if type(document) is dict and 'freeproxies' in document:
        rows = document['freeproxies']
        if (document.keys() != {'sources', 'freeproxies'} or type(document['sources']) is not list
                or type(rows) is not list or not rows):
            raise personal.PersonalError('invalid_proxy_list')
        # A mixed connector does not tell us which records came from feeds.
        if document['sources']:
            raise personal.PersonalError('external_sources')
        return _NATIVE, enumerate(rows, 1)
    if type(document) is dict and document.keys() == {'proxies'}:
        document = document['proxies']
    if type(document) is not list:
        raise personal.PersonalError('invalid_table')
    native = any(type(item) is dict and 'key' in item for item in document)
    return (_NATIVE if native else 'JSON'), enumerate(document, 1)


def _freeproxy(row):
    """Project a saved Proxy List transport. Never route via the reported exit IP."""
    if type(row) is not dict or not _TRANSPORT <= row.keys() <= _TRANSPORT | _IGNORED:
        raise personal_import.FormatError('invalid_freeproxy')
    address, auth = row['address'], row['auth']
    if (type(address) is not dict or address.keys() != {'hostname', 'port'}
            or type(address['hostname']) is not str or type(address['port']) is not int
            or not 1 <= address['port'] <= 65535):
        raise personal_import.FormatError('invalid_address')
    if auth is not None and (type(auth) is not dict or auth.keys() != {'username', 'password'}
                             or any(type(value) is not str or not value for value in auth.values())):
        raise personal_import.FormatError('invalid_credentials')
    host, port, key = address['hostname'], address['port'], row['key']
    # 4.6.2 uses host:port. In 4.17.4 the suffix after # is the port
    # or an opaque, collision-prone number for authenticated transports.
    if key != f'{host}:{port}':
        name, _, suffix = key.rpartition('#') if type(key) is str else ('', '', '')
        if name != host or not re.fullmatch('[0-9]{1,5}', suffix) or (auth is None and suffix != str(port)):
            raise personal_import.FormatError('key_mismatch')
    return _entry(dict(type=row['type'], address=address, auth=auth))


def _records(text):
    if (type(text) is not str or len(text) > personal.MAX_INPUT or re.search(r'[\ud800-\udfff]', text)
            or len(text.encode('utf-8')) > personal.MAX_INPUT or '\x00' in text):
        raise personal.PersonalError('invalid_size')
    text = text.removeprefix('\ufeff')
    if not text.strip():
        raise personal.PersonalError('invalid_table')
    stream = io.StringIO(text, newline=None)
    first = next(line.strip() for line in stream if line.strip())
    if _URI.match(first) or _BARE.fullmatch(first):
        stream.seek(0)
        fmt = 'URI' if _URI.match(first) else 'Proxy List'
        return fmt, ((i, line.strip()) for i, line in enumerate(stream, 1) if line.strip())
    if first.startswith(('[', '{')):
        return _json_rows(text)
    stream.seek(0)
    delimiter = '\t' if '\t' in first else ';' if ';' in first else ','
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    roles = _columns(next(reader))

    def records():
        for row in reader:
            if row:
                yield reader.line_num, dict(zip(roles, row)) if len(row) == len(roles) else None

    return ('TSV' if delimiter == '\t' else 'CSV'), records()


def _entry(row):
    if type(row) is dict and row.keys() == {'proxy'}:
        row = row['proxy']
    if type(row) is str:
        if row.lower().startswith('socks://'):
            row = 'socks5://' + row[8:]
        if not _URI.match(row):
            bare = _BARE.fullmatch(row)
            if not bare:
                raise personal_import.FormatError('invalid_address')
            # Never reinterpret malformed host:port:user:pass as userinfo@another-host.
            if bare[1] and not re.fullmatch(r':[^:@]+:[^:]+', bare[1]):
                raise personal_import.FormatError('invalid_credentials')
        return personal.parse_entry(row)
    if type(row) is not dict:
        raise personal_import.FormatError('invalid_table')
    # Some exports separate the server address and authentication into
    # subobjects. Refuse an overlapping alias even if both values agree.
    fields = {}
    for key, value in row.items():
        if key == 'address' and type(value) is dict:
            if value.keys() not in ({'hostname', 'port'}, {'host', 'port'}, {'ip', 'port'}):
                raise personal_import.FormatError('invalid_table')
        elif key == 'address' and type(value) is str and 'port' not in row:
            match = re.fullmatch(r'(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+):([0-9]{1,5})', value)
            if not match:
                raise personal_import.FormatError('invalid_address')
            value = {'host': match[1], 'port': match[2]}
        elif key == 'auth':
            if any(name in row for name in ('username', 'user', 'login', 'password', 'pass')):
                raise personal_import.FormatError('invalid_table')
            if value is None:
                continue
            if type(value) is not dict or value.keys() != {'username', 'password'}:
                raise personal_import.FormatError('invalid_credentials')
        else:
            value = {key: value}
        if fields.keys() & value.keys():
            raise personal_import.FormatError('invalid_table')
        fields.update(value)
    roles = _columns(fields)
    return personal_import.exported_access(dict(zip(roles, fields.values())))


def _parse(text, *, additional=None):
    try:
        # Combined imports use one namespace for confirmations, password
        # conflicts, group membership and the saved client assignments.
        sources = [(text, *_records(text))]
        if additional is not None:
            sources.append((additional, *_records(additional)))
            if sum(len(raw.encode('utf-8')) for raw, _, _ in sources) > personal.MAX_INPUT:
                raise personal.PersonalError('invalid_size')
        unique, lines, issues, duplicates, total = {}, [], [], 0, 0
        offsets = []

        def combined():
            offset = 0
            for _, fmt, records in sources:
                offsets.append(dict(format=fmt, offset=offset))
                last = None
                for n, row in records:
                    last = n
                    yield fmt, offset + n, row
                if last is None:
                    raise personal.PersonalError('invalid_table')
                offset += last

        for fmt, line, row in combined():
            total += 1
            if total > personal.MAX_ROWS:
                raise personal.PersonalError('too_many_rows')
            try:
                entry = _freeproxy(row) if fmt == _NATIVE else _entry(row)
                prior = unique.get(entry.key)
                if prior is None:
                    unique[entry.key] = entry
                    lines.append(line)
                elif prior.password != entry.password:
                    raise personal_import.FormatError('conflicting_password')
                else:
                    duplicates += 1
            except (personal_import.FormatError, personal.PersonalError) as error:
                code = str(error)
                issues.append(dict(line=line, code=code if code in _ISSUES else 'invalid_table'))
        if not total:
            raise personal.PersonalError('invalid_table')
    except (ValueError, RecursionError, csv.Error, personal_import.FormatError):
        raise personal.PersonalError('invalid_table') from None
    entries = list(unique.values())
    authenticated = sum(item.username is not None for item in entries)
    columns = ['protocol', 'host', 'port']
    if authenticated:
        columns.extend(('username', 'password'))
    report = dict(format=' + '.join(item['format'] for item in offsets), columns=columns,
                  valid=len(entries), authenticated=authenticated, duplicates=duplicates,
                  rejected=len(issues), issues=issues[:50],
                  protocols=dict(Counter(item.endpoint.scheme for item in entries)))
    if len(offsets) > 1:
        report['sources'] = offsets
    return entries, tuple(lines), report


def _binding(token):
    # The migration receipt is not a ticket for the ordinary import endpoint.
    return hashlib.sha256(b'workbench-scrapoxy-v1\0' + token.encode('ascii')).hexdigest()


def _preview(desk, entries, lines, report):
    if not entries or report['rejected']:
        return dict(report, ticket=None, system_available=False, file_unlocked=False)
    text = '\n'.join(item.endpoint.url(item if item.username is not None else None) for item in entries)
    plan = desk.handle('preview', dict(text=text))
    # Do not silently drop, reinterpret or merge credentials on the round trip.
    if not plan['ticket'] or not desk.ticket or desk.ticket[2] != entries:
        desk.handle('discard', dict(ticket=plan['ticket']))
        raise personal.PersonalError('invalid_table')
    desk.scrapoxy_lines = lines
    return dict(report, ticket=_binding(plan['ticket']), system_available=plan['system_available'],
                file_unlocked=plan['file_unlocked'])


def _compare(desk, storage, differences=None, additions=None, matches=None, inventory=None):
    """Compare only this destination. Never persist an import manifest or a password digest."""
    native, deadline, entries = desk.ticket
    pending = {entry.key: (line, entry) for line, entry in zip(desk.scrapoxy_lines, entries, strict=True)}
    matched = set()
    endpoints = {entry.endpoint.canonical for entry in entries}
    counts = dict(unchanged=0, changed=0, missing=0, other=0)
    # Bind the review to this preview, destination and the saved rows it covered.
    proof = hmac.new(native.encode('ascii'), b'scrapoxy-review-v1\0' + storage.encode('ascii'), 'sha256')
    if desk._vault(storage) is None:
        raise personal.PersonalError('vault_unavailable')
    # A first preview of the OS store must not create personal.sqlite3.
    if storage in desk._db or (storage == 'system' and desk.path.exists()):
        store = desk._store(storage)
        for row in personal._records(store.conn):
            tagged = row['provider'] == 'Scrapoxy'
            category = 'missing'
            line = None
            if row['proxy'] in endpoints or (inventory is not None and tagged):
                access = desk._access(store, row)
                with store.resolve(access.id, access_revision=row['revision']) as saved:
                    key = (row['proxy'], saved.username if access.secret_ref else None)
                    # Never choose between duplicate saved accounts by row order.
                    if key in matched:
                        raise personal.PersonalError('ambiguous_access')
                    if inventory is not None and tagged:
                        # Bind even a missing account to its current keychain entry.
                        matched.add(key)
                        binding = hmac.digest(native.encode('ascii'), json.dumps(
                            [access.secret_ref, saved.username, saved.password]).encode('ascii'), 'sha256')
                    match = pending.pop(key, None)
                    if match is not None:
                        matched.add(key)
                        line, item = match
                        if not tagged:
                            category = 'other'
                        elif access.secret_ref and not hmac.compare_digest(
                                item.password.encode('utf-8'), saved.password.encode('utf-8')):
                            category = 'changed'
                            # Keychain contents can change without a SQLite revision bump.
                            # Only the keyed, preview-specific proof leaves the desk.
                            proof.update(json.dumps([access.secret_ref, saved.username, saved.password,
                                                     item.password]).encode('ascii'))
                            if differences is not None:
                                differences[line] = dict(id=row['id'], revision=row['revision'], storage=storage)
                        else:
                            category = 'unchanged'
                            if matches is not None:
                                matches[line] = (row['id'], row['revision'])
            if category == 'missing' and not tagged:
                continue
            if inventory is not None and tagged:
                inventory[row['id']] = (category, binding.hex(), dict(row))
            counts[category] += 1
            proof.update(json.dumps([row['id'], row['revision'], category, line]).encode('ascii'))
    if time.monotonic() >= deadline:
        raise personal.PersonalError('preview_expired')
    if additions is not None:
        additions.update(pending.values())
    return dict(counts, new=len(pending), comparison=proof.hexdigest())


def _matches(desk, token):
    return (desk.ticket and desk.scrapoxy_lines and type(token) is str
            and re.fullmatch('[a-f0-9]{64}', token)
            and hmac.compare_digest(token, _binding(desk.ticket[0])))


def _verify(desk, payload, differences=None, additions=None, matches=None, inventory=None):
    proof = payload['comparison']
    if (type(proof) is not str or not re.fullmatch('[a-f0-9]{64}', proof)
            or not hmac.compare_digest(proof, _compare(
                desk, payload['storage'], differences, additions, matches, inventory)['comparison'])):
        raise personal.PersonalError('preview_expired')


@dataclass
class _Batch:
    """One local handoff. No endpoints, file contents or credentials survive the import."""
    storage: str
    created: dict[int, tuple[str, int]]
    token: str = field(default_factory=lambda: secrets.token_hex(32))
    deadline: float = field(default_factory=lambda: time.monotonic() + 120)
    progress: dict | None = None
    outcomes: Counter | None = None
    group: Group | None = None


def _batch(desk, token):
    batch = desk.scrapoxy_batch
    if (not batch or type(token) is not str or not re.fullmatch('[a-f0-9]{64}', token)
            or not hmac.compare_digest(token, batch.token)
            or (batch.progress is None and time.monotonic() >= batch.deadline)):
        raise personal.PersonalError('scrapoxy_stale')
    return batch


def _rows(desk, batch, lines):
    # The desk lock covers lookup, validation and admission to the usual check worker.
    try:
        items = desk._selected(dict(
            ids=[batch.created[line][0] for line in lines],
            expected_accesses=[[batch.storage, batch.created[line][1]] for line in lines]))
    except personal.PersonalError as error:
        if error.code not in ('invalid_selection', 'check_selection_changed'):
            raise
        raise personal.PersonalError('scrapoxy_stale') from None
    if any(row['provider'] != 'Scrapoxy' or row['status'] != 'unchecked' for row in items):
        raise personal.PersonalError('scrapoxy_stale')
    return items


def check_items(desk, body):
    """The client can narrow the new selection by file line, never supply account IDs."""
    if body.get('confirm') is not True:
        raise personal.PersonalError('confirmation_required')
    # A saved owner reference can already be bound by PersonalDesk.handle.
    if set(body) - {'scrapoxy_batch', 'confirm', 'target', 'lines', 'reference'}:
        raise personal.PersonalError('invalid_request')
    batch = _batch(desk, body['scrapoxy_batch'])
    if batch.progress is not None:
        raise personal.PersonalError('scrapoxy_stale')
    lines = body.get('lines')
    if (type(lines) is not list or not 1 <= len(lines) <= len(batch.created)
            or any(type(n) is not int or n not in batch.created for n in lines)
            or len(set(lines)) != len(lines)):
        raise personal.PersonalError('invalid_selection')
    return batch, _rows(desk, batch, lines)


def selection(desk, payload):
    """Resolve a file selection inside the locked private desk."""
    if payload.get('inventory') is True:
        from .inventory import review
        return review(desk, payload)
    if payload.keys() == {'batch'}:
        batch = _batch(desk, payload['batch'])
        if batch.progress is None:
            _rows(desk, batch, batch.created)
            return dict(storage=batch.storage, lines=list(batch.created))
        # Counters belong to this worker even if another check has since started.
        progress = batch.progress
        return dict(running=progress is desk.progress and desk.running,
                    checked=progress['checked'], total=progress['total'], skipped=progress['skipped'],
                    passed=batch.outcomes['passed'], error=progress.get('error'))
    if (payload.keys() != {'ticket', 'storage', 'comparison', 'line'}
            or payload['storage'] not in ('session', 'system', 'file')
            or type(payload['line']) is not int or payload['line'] < 1):
        raise personal.PersonalError('invalid_request')
    if not _matches(desk, payload['ticket']) or time.monotonic() >= desk.ticket[1]:
        raise personal.PersonalError('preview_expired')
    differences = {}
    _verify(desk, payload, differences)
    if payload['line'] not in differences:
        raise personal.PersonalError('preview_expired')
    return differences[payload['line']]


def _rotate(desk, payload):
    """Use one verified difference and keep the preview for a fresh comparison."""
    selected = selection(desk, {k: payload[k] for k in ('ticket', 'storage', 'comparison', 'line')})
    if selected['storage'] == 'file':
        # File rotations and their recovery markers must reach disk together.
        plan = dict(payload, lines=[payload['line']])
        plan['rotation'] = _rotation_plan(desk, plan)[0]
        _rotate_batch(desk, plan)
        return dict(changed=1, line=payload['line'])
    entry = desk.ticket[2][desk.scrapoxy_lines.index(payload['line'])]
    # Ordinary rotation checks the pinned revision again, rejects managed or
    # connected accounts, invalidates the old check and saves an unlocked file.
    result = desk.handle('rotate', dict(ids=[selected['id']], password=entry.password,
                                       expected_accesses=[[selected['storage'], selected['revision']]]))
    if result['failed'] or result['changed'] != [selected['id']]:
        raise personal.PersonalError('unavailable')
    return dict(changed=1, line=payload['line'])


def _rotation_plan(desk, payload, matches=None):
    """Pin the exact file rows and current saved accounts before asking for confirmation."""
    if desk.closed:
        raise personal.PersonalError('unavailable')
    if desk.running or desk.sync.busy:
        raise personal.PersonalError('busy')
    lines = payload['lines']
    differences = {}
    merging = payload['action'] in ('review-merge', 'merge')
    additions = {}
    _verify(desk, payload, differences, additions if merging else None, matches)
    if merging and (not additions or (payload['action'] == 'merge' and payload['new_lines'] != list(additions))):
        raise personal.PersonalError('preview_expired')
    if any(n not in differences for n in lines):
        raise personal.PersonalError('preview_expired')
    ids = [differences[n]['id'] for n in lines]
    expected = [[payload['storage'], differences[n]['revision']] for n in lines]
    selected = desk._selected(dict(ids=ids, expected_accesses=expected))
    if any(personal.in_use(desk.listener, key) for key in ids):
        raise personal.PersonalError('disconnect_first')
    if any(row.get('managed') for row in selected):
        raise personal.PersonalError('provider_conflict')
    if any(not row['auth'] or row['provider'] != 'Scrapoxy' for row in selected):
        raise personal.PersonalError('invalid_selection')
    proof = hmac.new(desk.ticket[0].encode('ascii'), b'scrapoxy-rotation-v1\0', 'sha256')
    proof.update(payload['comparison'].encode('ascii'))
    if merging:
        # A password-only approval must never authorize an import or vice versa.
        proof.update(b'merge\0' + json.dumps(list(additions)).encode('ascii'))
    keys = ('id', 'revision', 'proxy', 'note', 'expires', 'limit_mb', 'status', 'checked_at', 'latency_ms', 'country')
    for line, row in zip(lines, selected, strict=True):
        proof.update(json.dumps([line, *(row[k] for k in keys)]).encode('ascii'))
    return proof.hexdigest(), selected, additions


def _stage_additions(store, additions, refs):
    # Keep new accesses out of the comparison until all old keychain bindings
    # have been rechecked. Only rows joined to personal are visible to _compare.
    pending = vaults.AccessStore(store.conn, store.vault, commit=False, ref_factory=iter(refs).__next__)
    identities, existing = personal._import_endpoints(pending, additions.values())
    created = {}
    for line, item in additions.items():
        endpoint = identities[item.endpoint.canonical]
        if item.username in existing.get(endpoint, ()):
            raise personal.PersonalError('preview_expired')
        access = pending.create(endpoint, item.endpoint.scheme, username=item.username, password=item.password)
        created[line] = (access.id, access.access_revision)
    pending.finish_pending()
    return created


def _rotate_batch(desk, payload):
    """Switch all references at one commit. Never overwrite a live keychain item in place."""
    from proxy_workbench.proxies.providers import sync as provider_sync

    storage = payload['storage']
    # A rejected request must not create even an empty system store.
    if storage not in desk._db:
        raise personal.PersonalError('preview_expired')
    store = desk._store(storage)
    conn, vault = store.conn, store.vault
    matches = {}
    entries = dict(zip(desk.scrapoxy_lines, desk.ticket[2], strict=True))
    lines = payload['lines']
    new_lines = payload.get('new_lines', ())
    if any(n not in entries for n in new_lines):
        raise personal.PersonalError('preview_expired')
    replacements = [vaults.new_reference() for _ in lines]
    fresh = [vaults.new_reference() for n in new_lines if entries[n].username is not None]
    refs = replacements + fresh
    if storage == 'system':
        # Reuse the private store's durable cleanup queue. OS vaults cannot
        # enumerate abandoned writes after a crash. Verify before any writes,
        # then recheck under the writer lock after recording this intent.
        if not hmac.compare_digest(_rotation_plan(desk, payload)[0], payload['rotation']):
            raise personal.PersonalError('preview_expired')
        provider_sync._setup(conn)
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.executemany('INSERT INTO provider_cleanup VALUES(?)', ((ref,) for ref in refs))
            stamp = provider_sync._stamp(conn)
    old = []
    committed = False
    try:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if storage == 'system' and provider_sync._stamp(conn) != stamp:
                raise personal.PersonalError('preview_expired')
            proof, selected, additions = _rotation_plan(desk, payload, matches)
            if not hmac.compare_digest(proof, payload['rotation']):
                raise personal.PersonalError('preview_expired')
            for line, row, ref in zip(lines, selected, replacements, strict=True):
                access = desk._access(store, row)
                entry = entries[line]
                current = vault.get(access.secret_ref)
                if current.username != entry.username or current.revision != row['revision']:
                    raise personal.PersonalError('preview_expired')
                old.append(access.secret_ref)
                vault.stage(ref, vaults.SecretPayload(
                    entry.username, entry.password, vaults.make_verifier(entry.password),
                    revision=current.revision + 1, previous_verifier=current.verifier))
                vault.mark_ready(ref)
            created = _stage_additions(store, additions, fresh) if additions else {}
            # Other applications can edit the OS store while fresh references
            # are being staged. Re-read the original bindings before switching.
            if storage == 'system':
                _verify(desk, payload)
            now = time.time()
            for row, previous, ref in zip(selected, old, replacements, strict=True):
                revision = row['revision'] + 1
                moved = conn.execute(
                    'UPDATE accesses SET secret_ref=?,access_revision=?,rotated_at=? '
                    'WHERE id=? AND secret_ref=? AND access_revision=?',
                    (ref, revision, now, row['id'], previous, row['revision']))
                reset = conn.execute(
                    "UPDATE personal SET revision=?,status='unchecked',checked_at=NULL,latency_ms=NULL,country=NULL "
                    "WHERE id=? AND revision=? AND provider='Scrapoxy'", (revision, row['id'], row['revision']))
                if moved.rowcount != 1 or reset.rowcount != 1:
                    raise personal.PersonalError('preview_expired')
            if created:
                conn.executemany("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                                 "VALUES(?,?,'Scrapoxy','','',0)", created.values())
            if storage == 'file':
                from . import saved as scrapoxy_saved
                scrapoxy_saved.record_rotations(conn, selected)
            if storage == 'system':
                conn.executemany('DELETE FROM provider_cleanup WHERE ref=?', ((ref,) for ref in refs))
                conn.executemany('INSERT INTO provider_cleanup VALUES(?)', ((ref,) for ref in old))
            if time.monotonic() >= desk.ticket[1]:
                raise personal.PersonalError('preview_expired')
        committed = True
    finally:
        if storage == 'system':
            provider_sync._cleanup(store)
        else:
            for ref in old if committed else refs:
                vault.delete(ref)
    if storage == 'file':
        desk._save_file()
    if created:
        desk._forget()
        matches.update({n: (row['id'], row['revision'] + 1) for n, row in zip(lines, selected, strict=True)})
        desk.scrapoxy_batch = _Batch(storage, created, group=Group(matches | created, entries))
        return dict(added=len(created), changed=len(lines), skipped=len(entries) - len(created) - len(lines),
                    batch=desk.scrapoxy_batch.token)
    return dict(changed=len(lines), lines=lines)


def handler(app, payload):
    """Owner-only POST. Only a fixed summary and a short-lived receipt leave the desk."""
    if type(payload) is not dict:
        raise personal.PersonalError('invalid_request')
    action = payload.get('action')
    if action in ('group-port-status', 'recheck-group-port'):
        from .profiles import live
        with app.personal.lock:
            return live(app.personal, payload)
    if action in ('start-group-port', 'stop-group-port'):
        from .port import handle
        with app.personal.lock:
            return handle(app.personal, payload)
    if action in ('pause-missing', 'restore-expiry'):
        from .inventory import apply
        with app.personal.lock:
            return apply(app.personal, payload)
    if action in ('review-group', 'check-group', 'group-progress', 'stop-group',
                  'save-group', 'open-group', 'forget-group', 'restore-clients'):
        with app.personal.lock:
            return group_action(app.personal, payload)
    if action == 'preview' and payload.keys() in ({'action', 'text'}, {'action', 'text', 'additional'}):
        if 'additional' in payload and type(payload['additional']) is not str:
            raise personal.PersonalError('invalid_request')
        entries, lines, report = _parse(payload['text'], additional=payload.get('additional'))
    elif action == 'rotate':
        if payload.keys() != {'action', 'ticket', 'storage', 'comparison', 'line', 'confirm'}:
            raise personal.PersonalError('invalid_request')
        if payload['confirm'] is not True:
            raise personal.PersonalError('confirmation_required')
    elif action in ('review-rotation', 'rotate-batch', 'review-merge', 'merge'):
        fields = {'action', 'ticket', 'storage', 'comparison', 'lines'}
        applying = action in ('rotate-batch', 'merge')
        if applying:
            fields.update(('rotation', 'confirm'))
        if action == 'merge':
            fields.add('new_lines')
        if payload.keys() != fields or payload['storage'] not in ('session', 'system', 'file'):
            raise personal.PersonalError('invalid_request')
        for key in fields & {'lines', 'new_lines'}:
            lines = payload[key]
            if (type(lines) is not list or not 1 <= len(lines) <= personal.MAX_ROWS
                    or any(type(n) is not int or n < 1 for n in lines) or len(set(lines)) != len(lines)):
                raise personal.PersonalError('invalid_request')
        if applying:
            if payload['confirm'] is not True:
                raise personal.PersonalError('confirmation_required')
            if type(payload['rotation']) is not str or not re.fullmatch('[a-f0-9]{64}', payload['rotation']):
                raise personal.PersonalError('invalid_request')
    elif action in ('compare', 'import'):
        fields = {'action', 'ticket', 'storage'}
        if action == 'compare' and payload.get('include_lines') is True:
            fields.add('include_lines')
        if action == 'import':
            fields.add('confirm')
            # Keep accepting the original add-only import from older desktops.
            if 'comparison' in payload:
                fields.add('comparison')
                if payload.get('include_batch') is True:
                    fields.add('include_batch')
        if payload.keys() != fields:
            raise personal.PersonalError('invalid_request')
        if action == 'import' and payload['confirm'] is not True:
            raise personal.PersonalError('confirmation_required')
        if payload['storage'] not in ('session', 'system', 'file'):
            raise personal.PersonalError('select_storage')
    elif action != 'discard' or payload.keys() != {'action', 'ticket'}:
        raise personal.PersonalError('invalid_request')

    desk = app.personal
    try:
        with desk.lock:
            if action == 'preview':
                return _preview(desk, entries, lines, report)
            if action == 'rotate':
                return _rotate(desk, payload)
            token = payload['ticket']
            if not _matches(desk, token):
                if action == 'discard':
                    return {}
                raise personal.PersonalError('preview_expired')
            native = desk.ticket[0]
            if action == 'discard':
                return desk.handle('discard', dict(ticket=native))
            if time.monotonic() >= desk.ticket[1]:
                raise personal.PersonalError('preview_expired')
            if action in ('review-rotation', 'review-merge'):
                rotation, _, additions = _rotation_plan(desk, payload)
                plan = dict(lines=payload['lines'], rotation=rotation)
                if additions:
                    plan['new_lines'] = list(additions)
                return plan
            if action in ('rotate-batch', 'merge'):
                return _rotate_batch(desk, payload)
            if action == 'compare':
                differences = {} if payload.get('include_lines') else None
                result = _compare(desk, payload['storage'], differences)
                if differences is not None:
                    result['changed_lines'] = sorted(differences)
                return result
            matches = {}
            if 'comparison' in payload:
                _verify(desk, payload, matches=matches)
            entries = dict(zip(desk.scrapoxy_lines, desk.ticket[2], strict=True))
            result = desk.handle('import', dict(ticket=native, storage=payload['storage'], provider='Scrapoxy'))
            summary = dict(added=result['added'], skipped=result['skipped'])
            if payload.get('include_batch') and result['added']:
                created = result['_scrapoxy_created']
                desk.scrapoxy_batch = _Batch(payload['storage'], created, group=Group(matches | created, entries))
                summary['batch'] = desk.scrapoxy_batch.token
            return summary
    except (sqlite3.Error, vaults.SecretError, OSError, ValueError):
        raise personal.PersonalError('unavailable') from None
