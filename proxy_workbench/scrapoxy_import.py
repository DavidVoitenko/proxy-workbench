"""Explicit offline migration from a local list of the owner's Scrapoxy accesses."""
from __future__ import annotations

from collections import Counter
import csv
import hashlib
import hmac
import io
import json
import re
import sqlite3
import time

from . import personal, personal_import, route_policy, secrets as vaults


# Strict list schemas. Do not select arbitrary fields out of a project backup.
_COLUMNS = {
    'protocol': 'scheme', 'type': 'scheme', 'scheme': 'scheme',
    'host': 'host', 'hostname': 'host', 'ip': 'host', 'address': 'host',
    'port': 'port', 'username': 'user', 'login': 'user', 'user': 'user',
    'password': 'password', 'pass': 'password',
}
_NAMES = {'scheme': 'protocol', 'host': 'host', 'port': 'port', 'user': 'username', 'password': 'password'}
_URI = re.compile(r'^[A-Za-z][A-Za-z0-9+.-]*://')
_ISSUES = {'invalid_address', 'unsupported_scheme', 'invalid_table', 'invalid_credentials',
           'conflicting_password', 'too_long'}


def _columns(names):
    roles = [_COLUMNS.get(key.strip().lower()) for key in names]
    if (None in roles or len(set(roles)) != len(roles)
            or set(roles) not in ({'scheme', 'host', 'port'}, set(_NAMES))):
        raise personal_import.FormatError('invalid_table')
    return roles


def _json_rows(text):
    document = json.loads(text, object_pairs_hook=route_policy.unique_fields)
    if type(document) is dict and document.keys() == {'proxies'}:
        document = document['proxies']
    if type(document) is not list:
        raise personal.PersonalError('invalid_table')
    return enumerate(document, 1)


def _records(text):
    if (type(text) is not str or len(text) > personal.MAX_INPUT or re.search(r'[\ud800-\udfff]', text)
            or len(text.encode('utf-8')) > personal.MAX_INPUT or '\x00' in text):
        raise personal.PersonalError('invalid_size')
    text = text.removeprefix('\ufeff')
    if not text.strip():
        raise personal.PersonalError('invalid_table')
    if text.lstrip().startswith(('[', '{')):
        return 'JSON', _json_rows(text)
    stream = io.StringIO(text, newline=None)
    first = stream.readline()
    stream.seek(0)
    if _URI.match(first.strip()):
        return 'URI', ((i, line.strip()) for i, line in enumerate(stream, 1) if line.strip())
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
    if type(row) is str and _URI.match(row):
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


def _parse(text):
    try:
        fmt, rows = _records(text)
        unique, lines, issues, duplicates, total = {}, [], [], 0, 0
        for line, row in rows:
            total += 1
            if total > personal.MAX_ROWS:
                raise personal.PersonalError('too_many_rows')
            try:
                entry = _entry(row)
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
    return entries, tuple(lines), dict(format=fmt, columns=columns, valid=len(entries), authenticated=authenticated,
                         duplicates=duplicates, rejected=len(issues), issues=issues[:50],
                         protocols=dict(Counter(item.endpoint.scheme for item in entries)))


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


def _compare(desk, storage, differences=None):
    """Compare only this destination. Never persist an import manifest or a password digest."""
    native, deadline, entries = desk.ticket
    pending = {entry.key: (line, entry) for line, entry in zip(desk.scrapoxy_lines, entries, strict=True)}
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
            if row['proxy'] in endpoints:
                access = desk._access(store, row)
                with store.resolve(access.id, access_revision=row['revision']) as saved:
                    key = (row['proxy'], saved.username if access.secret_ref else None)
                    match = pending.pop(key, None)
                    if match is not None:
                        line, item = match
                        if not tagged:
                            category = 'other'
                        elif access.secret_ref and not hmac.compare_digest(
                                item.password.encode('utf-8'), saved.password.encode('utf-8')):
                            category = 'changed'
                            if differences is not None:
                                differences[line] = dict(id=row['id'], revision=row['revision'], storage=storage)
                        else:
                            category = 'unchanged'
            if category == 'missing' and not tagged:
                continue
            counts[category] += 1
            proof.update(json.dumps([row['id'], row['revision'], category]).encode('ascii'))
    if time.monotonic() >= deadline:
        raise personal.PersonalError('preview_expired')
    return dict(counts, new=len(pending), comparison=proof.hexdigest())


def _matches(desk, token):
    return (desk.ticket and desk.scrapoxy_lines and type(token) is str
            and re.fullmatch('[a-f0-9]{64}', token)
            and hmac.compare_digest(token, _binding(desk.ticket[0])))


def _verify(desk, payload, differences=None):
    proof = payload['comparison']
    if (type(proof) is not str or not re.fullmatch('[a-f0-9]{64}', proof)
            or not hmac.compare_digest(proof, _compare(desk, payload['storage'], differences)['comparison'])):
        raise personal.PersonalError('preview_expired')


def selection(desk, payload):
    """Resolve one changed line inside the locked private desk, never in the preview response."""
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


def handler(app, payload):
    """Owner-only POST. Only a fixed summary and a short-lived receipt leave the desk."""
    if type(payload) is not dict:
        raise personal.PersonalError('invalid_request')
    action = payload.get('action')
    if action == 'preview' and payload.keys() == {'action', 'text'}:
        entries, lines, report = _parse(payload['text'])
    elif action in ('compare', 'import'):
        fields = {'action', 'ticket', 'storage'}
        if action == 'compare' and payload.get('include_lines') is True:
            fields.add('include_lines')
        if action == 'import':
            fields.add('confirm')
            # Keep accepting the original add-only import from older desktops.
            if 'comparison' in payload:
                fields.add('comparison')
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
            if action == 'compare':
                differences = {} if payload.get('include_lines') else None
                result = _compare(desk, payload['storage'], differences)
                if differences is not None:
                    result['changed_lines'] = sorted(differences)
                return result
            if 'comparison' in payload:
                _verify(desk, payload)
            result = desk.handle('import', dict(ticket=native, storage=payload['storage'], provider='Scrapoxy'))
            return dict(added=result['added'], skipped=result['skipped'])
    except (sqlite3.Error, vaults.SecretError, OSError, ValueError):
        raise personal.PersonalError('unavailable') from None
