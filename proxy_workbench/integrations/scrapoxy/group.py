"""Repeatable owner checks bound to an exact set of private file records."""
from __future__ import annotations

import hmac
import json
import secrets
import time

from proxy_workbench.proxies.own import desk as personal, profiles as personal_profiles
from proxy_workbench.proxies.checks import engine
from . import saved as scrapoxy_saved


def _stale():
    raise personal.PersonalError('scrapoxy_stale')


def _selection(storage, pairs):
    return dict(ids=[key for key, _ in pairs], expected_accesses=[[storage, rev] for _, rev in pairs])


def _client_limits(desk, rows):
    """Do not spend a check on a group already outside its gateway allowances."""
    from proxy_workbench.proxies.providers import budget as provider_budget, ledger as provider_ledger

    conn = desk._db['file']
    keys = {row['id'] for row in rows}
    logins = [provider_ledger.limit_key(r['account_id']) for r in provider_ledger._logins(conn, 'file')
              if r['entry'] in keys]
    if len(set(logins)) != len(keys):
        _stale()
    limits = provider_budget._read_many(conn, logins, individual=True)
    shared = provider_budget.action(desk, dict(storage='file', provider='Scrapoxy'))['budget']
    if (any(r['over_limit'] for r in rows) or shared and shared['exhausted']
            or any(provider_budget._budget(r).exhausted for r in limits.values() if r['limit_bytes'] is not None)):
        raise personal.PersonalError('budget_exhausted')


class Group:
    """One short-lived selection under the personal desk lock, with no raw export or passwords."""

    def __init__(self, matches, entries):
        self.matches = dict(sorted(matches.items()))
        self.key = secrets.token_bytes(32)
        self.reopened = entries is None
        self.bindings = {} if self.reopened else {key: self._tag(entries[n].endpoint.canonical, entries[n].username, entries[n].password)
                         for n, (key, _) in matches.items()}
        self.approval = self.run = self.client_slot = None

    def _tag(self, *values):
        return hmac.digest(self.key, json.dumps(values, sort_keys=True).encode('ascii'), 'sha256')

    def profiles(self, desk):
        for profile in personal_profiles.entries(desk._db):
            yield dict(profile, token=self._tag(profile).hex())

    def rows(self, desk, batch):
        if not self.matches or time.monotonic() >= batch.deadline:
            _stale()
        storage = batch.storage
        if storage == 'file':
            scrapoxy_saved.current(desk)
        elif self.reopened:
            _stale()
        rows = desk._selected(_selection(storage, self.matches.values()))
        if any(row['provider'] != 'Scrapoxy' or row.get('managed') for row in rows):
            _stale()
        # A system password may have changed without a SQLite revision bump.
        # Also refuse a second account now claiming the same endpoint and login.
        store = desk._store(storage)
        endpoints = {row['proxy'] for row in rows}
        seen = set()
        expected = {key for key, _ in self.matches.values()}
        verified = {}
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
                if access.id in expected:
                    tag = self._tag(*identity, saved.password if access.secret_ref else None)
                    verified[access.id] = tag
        if verified.keys() != expected or time.monotonic() >= batch.deadline:
            _stale()
        if self.reopened and not self.bindings:
            # The sealed file binds the credentials to the saved revisions.
            # Build fresh, short-lived proofs for later actions in this review.
            self.bindings = verified
        elif any(not hmac.compare_digest(tag, self.bindings[key]) for key, tag in verified.items()):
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
        scope = self.matches
        if 'resume' in payload:
            if not self.reopened or spec.get('exit_lookup') is not True:
                _stale()
            if desk.listener is not None:
                raise personal.PersonalError('disconnect_first')
            matches, slot, clients = scrapoxy_saved.read(desk)
            if slot != payload['resume'] or not clients or matches != self.matches:
                _stale()
            # Only the sealed assignments can select a subset. Never use
            # current eligibility or a list of lines supplied by the caller.
            scope = {p['line']: matches[p['line']] for p in clients['profiles']}
            rows = [row for n, row in zip(matches, rows, strict=True) if n in scope]
            if any(row['status'] == 'expired' for row in rows):
                raise personal.PersonalError('expired')
            _client_limits(desk, rows)
        admitted = [(r['id'], r['revision']) for r in rows if r['status'] != 'expired']
        if not admitted:
            raise personal.PersonalError('expired')
        try:
            desk.handle('check', dict(_selection(batch.storage, admitted), **spec))
        except engine._PublicRefusal:
            raise personal.PersonalError('invalid_denylist') from None
        if 'resume' in payload:
            # The private worker needs this same lock before its first request.
            try:
                scrapoxy_saved.set_recheck(desk, True)
            except Exception:
                desk.stop.set()
                raise
        self.run_matches = scope
        self.client_slot = payload.get('resume')
        self.task = desk._remaining.spec[0]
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

    def finish_clients(self, desk):
        """Only a complete, current run can remove the saved resume block."""
        from proxy_workbench.vpn import personal as vpn_personal

        if (not self.client_slot or self.progress is not desk.progress or desk.running or desk.stop.is_set()
                or self.pending or self.progress.get('error') or self.progress['skipped']
                or desk.outcomes['passed'] != len(self.run_matches)):
            return
        matches, slot, clients = scrapoxy_saved.read(desk)
        if self.client_slot != slot or matches != self.matches or not clients:
            _stale()
        rows = desk._selected(_selection('file', self.run_matches.values()))
        for row, expected in zip(rows, clients['profiles'], strict=True):
            if (row['provider'] != 'Scrapoxy' or row.get('managed') or row['over_limit']
                    or vpn_personal.observed_country(row) != expected['country']
                    or row['history'].get('quarantined') is not False
                    or row['history']['sites'][0]['profile_id'] != self.task
                    or row['checked_at'] <= (self.initial[row['id']][2] or 0)):
                return
        scrapoxy_saved.set_recheck(desk, False)
        self.client_slot = None

    def report(self, desk, batch, payload):
        if not self.run or payload['run'] != self.run or self.progress is not desk.progress:
            _stale()
        if payload['action'] == 'stop-group' and desk.running:
            desk.handle('stop', {})
        self.finish_clients(desk)
        # Never show a previous pass for a pending, skipped or cancelled record.
        ids = tuple(self.initial.keys() - self.pending.keys())
        saved = {}
        if ids:
            saved = {r['id']: r for r in personal._records(
                desk._db[batch.storage], access_ids=ids if len(ids) <= 500 else None)}
        results = []
        for line, (key, revision) in self.run_matches.items():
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
    from . import migration

    action = payload['action']
    if desk.closed:
        _stale()
    if action == 'forget-group':
        if payload.keys() != {'action', 'slot', 'confirm'}:
            raise personal.PersonalError('invalid_request')
        return scrapoxy_saved.write(desk, payload)
    if action == 'open-group':
        if payload.keys() != {'action'}:
            raise personal.PersonalError('invalid_request')
        if desk.running or desk.sync.busy:
            raise personal.PersonalError('busy')
        matches, slot, clients = scrapoxy_saved.read(desk)
        if not matches:
            raise personal.PersonalError('scrapoxy_empty')
        batch = migration._Batch('file', {}, group=Group(matches, None))
    elif action == 'review-group' and payload.keys() == {'action', 'ticket', 'storage', 'comparison'}:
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
            if 'resume' in payload:
                fields.update(('approval', 'confirm', 'profile', 'resume'))
            else:
                fields.update(('approval', 'confirm', 'profile' if 'profile' in payload else 'target'))
        elif action in ('save-group', 'restore-clients'):
            fields.update(('slot', 'approval', 'confirm'))
            if action == 'restore-clients':
                fields.add('proof')
        elif action != 'review-group':
            fields.add('run')
        if payload.keys() != fields:
            raise personal.PersonalError('invalid_request')
        batch = desk.scrapoxy_batch
        if not batch or not batch.group or batch.token != payload['batch']:
            _stale()
    group = batch.group
    if action in ('save-group', 'restore-clients'):
        return scrapoxy_saved.write(desk, payload, batch)
    if action in ('review-group', 'open-group'):
        from .port import choices
        try:
            rows = group.rows(desk, batch)
        except personal.PersonalError as exc:
            if action != 'open-group' or exc.code not in (
                    'scrapoxy_stale', 'invalid_selection', 'check_selection_changed', 'invalid_record', 'ambiguous_access'):
                raise
            # Keep removal available after a deletion or password change.
            return dict(changed=True, slot=slot, lines=list(group.matches))
        if action == 'open-group':
            desk._forget()
            desk.scrapoxy_batch = batch
        group.approval = secrets.token_hex(32)
        extra = {}
        if batch.storage == 'file':
            if action != 'open-group':
                matches, slot, clients = scrapoxy_saved.read(desk)
                recovery = scrapoxy_saved.recovery(desk, group, rows, matches, clients)
                if recovery:
                    proof = group._tag('restore', group.approval, slot, recovery).hex()
                    extra.update(restore=dict(recovery, proof=proof))
            extra.update(slot=slot, reopened=group.reopened)
            if group.reopened and group.matches == matches:
                # Separate receipts keep the single-account listener and
                # older clients restricted to upstreams with passwords.
                no_login = list(choices(group, rows, no_login=True))
                if no_login:
                    extra['no_login_exits'] = no_login
            if group.reopened and clients and group.matches == matches:
                group.finish_clients(desk)
                extra.update(clients=clients)
                if scrapoxy_saved.recheck_pending(desk._db['file']):
                    extra.update(resume_blocked=True)
        return dict(**extra, batch=batch.token, approval=group.approval, storage=batch.storage,
                    lines=list(group.matches), profiles=list(group.profiles(desk)), exits=list(choices(group, rows)),
                    expired=[n for n, r in zip(group.matches, rows, strict=True) if r['status'] == 'expired'])
    if action == 'check-group':
        return group.start(desk, batch, payload)
    return group.report(desk, batch, payload)
