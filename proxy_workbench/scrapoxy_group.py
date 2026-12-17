"""Repeatable owner checks bound to an exact set of private file records."""
from __future__ import annotations

import hmac
import json
import secrets
import time

from . import personal, personal_profiles, proxytool as engine


def _stale():
    raise personal.PersonalError('scrapoxy_stale')


def _selection(storage, pairs):
    return dict(ids=[key for key, _ in pairs], expected_accesses=[[storage, rev] for _, rev in pairs])


class Group:
    """One short-lived selection under the personal desk lock, with no raw export or passwords."""

    def __init__(self, matches, entries):
        self.matches = dict(sorted(matches.items()))
        self.key = secrets.token_bytes(32)
        self.bindings = {key: self._tag(entries[n].endpoint.canonical, entries[n].username, entries[n].password)
                         for n, (key, _) in matches.items()}
        self.approval = self.run = None

    def _tag(self, *values):
        return hmac.digest(self.key, json.dumps(values, sort_keys=True).encode('ascii'), 'sha256')

    def profiles(self, desk):
        for profile in personal_profiles.entries(desk._db):
            yield dict(profile, token=self._tag(profile).hex())

    def rows(self, desk, batch):
        if not self.matches or time.monotonic() >= batch.deadline:
            _stale()
        storage = batch.storage
        rows = desk._selected(_selection(storage, self.matches.values()))
        if any(row['provider'] != 'Scrapoxy' or row.get('managed') for row in rows):
            _stale()
        # A system password may have changed without a SQLite revision bump.
        # Also refuse a second account now claiming the same endpoint and login.
        store = desk._store(storage)
        endpoints = {row['proxy'] for row in rows}
        seen = set()
        verified = set()
        for row in personal._records(store.conn):
            if row['proxy'] not in endpoints:
                continue
            access = desk._access(store, row)
            with store.resolve(access.id, access_revision=row['revision']) as saved:
                username = saved.username if access.secret_ref else None
                identity = (row['proxy'], username)
                if identity in seen:
                    raise personal.PersonalError('ambiguous_access')
                seen.add(identity)
                if access.id in self.bindings:
                    verified.add(access.id)
                    tag = self._tag(*identity, saved.password if access.secret_ref else None)
                    if not hmac.compare_digest(tag, self.bindings[access.id]):
                        _stale()
        if verified != self.bindings.keys() or time.monotonic() >= batch.deadline:
            _stale()
        return rows

    def start(self, desk, batch, payload):
        if payload.get('confirm') is not True:
            raise personal.PersonalError('confirmation_required')
        if not self.approval or self.approval != payload['approval']:
            _stale()
        if 'profile' in payload:
            profile = next((p for p in self.profiles(desk) if p['token'] == payload['profile']), None)
            if not profile:
                _stale()
            allowed = {'target', 'expected_status', 'contains', 'interval_min', 'exit_lookup',
                       'reference', 'reference_pair', 'ipv6_pin'}
            spec = profile['spec']
            if spec.keys() - allowed:
                _stale()
        else:
            spec = dict(target=payload['target'])
        rows = self.rows(desk, batch)
        admitted = [(r['id'], r['revision']) for r in rows if r['status'] != 'expired']
        if not admitted:
            raise personal.PersonalError('expired')
        try:
            desk.handle('check', dict(_selection(batch.storage, admitted), **spec))
        except engine._PublicRefusal:
            raise personal.PersonalError('invalid_denylist') from None
        # Admission, remaining-set capture and publication all hold the same lock.
        # End a still-open preview without retaining the export during the run.
        if desk.ticket:
            desk._forget()
            desk.scrapoxy_batch = batch
        self.progress = desk.progress
        self.pending = desk._remaining.pending
        self.initial = self.pending.copy()
        self.expired = {r['id'] for r in rows if r['status'] == 'expired'}
        self.run = self.approval
        self.approval = secrets.token_hex(32)
        return dict(run=self.run, approval=self.approval)

    def report(self, desk, batch, payload):
        if not self.run or payload['run'] != self.run or self.progress is not desk.progress:
            _stale()
        if payload['action'] == 'stop-group' and desk.running:
            desk.handle('stop', {})
        # Never show a previous pass for a pending, skipped or cancelled record.
        ids = tuple(self.initial.keys() - self.pending.keys())
        saved = {}
        if ids:
            saved = {r['id']: r for r in personal._records(
                desk._db[batch.storage], access_ids=ids if len(ids) <= 500 else None)}
        results = []
        for line, (key, revision) in self.matches.items():
            row = saved.get(key)
            item = dict(line=line, status='pending')
            if key in self.expired:
                item.update(status='expired')
            elif key not in self.initial:
                item.update(status='skipped')
            elif key not in self.pending:
                if not row or row['revision'] != revision or row['provider'] != 'Scrapoxy':
                    _stale()
                if row['checked_at'] == self.initial[key][2]:
                    item.update(status='expired')
                else:
                    item.update(status=row['status'], latency_ms=row['latency_ms'], country=row['country'])
            results.append(item)
        return dict(rows=results, running=desk.running, stopped=desk.stop.is_set(),
                    checked=self.progress['checked'], passed=desk.outcomes['passed'],
                    skipped=self.progress['skipped'] + len(self.expired), error=self.progress.get('error'),
                    expired=time.monotonic() >= batch.deadline)


def group_action(desk, payload):
    from . import scrapoxy_import as migration

    action = payload['action']
    if desk.closed:
        _stale()
    if action == 'review-group' and payload.keys() == {'action', 'ticket', 'storage', 'comparison'}:
        storage = payload['storage']
        if storage not in ('session', 'system', 'file') or not migration._matches(desk, payload['ticket']):
            _stale()
        matches = {}
        migration._verify(desk, payload, matches=matches)
        entries = dict(zip(desk.scrapoxy_lines, desk.ticket[2], strict=True))
        batch = migration._Batch(storage, {}, deadline=desk.ticket[1], group=Group(matches, entries))
        desk.scrapoxy_batch = batch
    else:
        fields = {'action', 'batch'}
        if action == 'check-group':
            fields.update(('approval', 'confirm', 'profile' if 'profile' in payload else 'target'))
        elif action != 'review-group':
            fields.add('run')
        if payload.keys() != fields:
            raise personal.PersonalError('invalid_request')
        batch = desk.scrapoxy_batch
        if not batch or not batch.group or batch.token != payload['batch']:
            _stale()
    group = batch.group
    if action == 'review-group':
        from .scrapoxy_port import choices
        rows = group.rows(desk, batch)
        group.approval = secrets.token_hex(32)
        return dict(batch=batch.token, approval=group.approval, storage=batch.storage,
                    lines=list(group.matches), profiles=list(group.profiles(desk)), exits=list(choices(group, rows)),
                    expired=[n for n, r in zip(group.matches, rows, strict=True) if r['status'] == 'expired'])
    if action == 'check-group':
        return group.start(desk, batch, payload)
    return group.report(desk, batch, payload)
