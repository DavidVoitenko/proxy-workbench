"""Read the next private attempts for one live device. Never run a check here."""
from __future__ import annotations

import sqlite3
import weakref

from proxy_workbench.proxies.own import (
    profiles as personal_profiles, recovery as personal_recovery, schedule as personal_schedule,
)
from .sharing import grants as vpn_grants
from proxy_workbench.proxies.own.desk import PersonalError
from .exits import VpnError
from .personal import MAX_AGE, _selection
from .sharing.server import _direct_options


def _current(preview, body, served):
    if (served is None or not preview.delivery.matches_revision(body['delivery_revision'])
            or not preview.delivery.permits_delivery()):
        raise VpnError('preview_expired')
    store = vpn_grants.GrantStore(preview.desk.path.parent, read_only=True, clock=preview._now)
    row = store._active_grant(served.grant_id)
    served.check_members(vpn_grants._keys(row['selection']))
    options = _direct_options(served.kind, served.credentials, served.country_plan)
    served.checked_policy(vpn_grants._checked_policy(row, **options))
    if (int(row['expires_at']) != body['expires_at'] or row['renewals'] != body['renewals']
            or tuple(_selection(body['selection'])) != tuple(served.identities)):
        raise VpnError('preview_expired')


class _DeviceTimer:
    """Temporary permission for the original entries of a single live link."""

    def __init__(self, preview, served, request, schedule, first_expiry):
        self._preview = weakref.ref(preview)
        self._owner = weakref.ref(preview.subscriptions)
        self._key = next(k for k, item in preview.subscriptions._served.items() if item is served)
        # Do not keep a grant URL, profile, vault or client credentials here.
        self._request = {k: request[k] for k in ('delivery_revision', 'expires_at', 'renewals')}
        self._request['selection'] = [dict(item) for item in request['selection']]
        self.until = request['expires_at']
        self._elapsed = schedule._elapsed
        now = preview._now()
        remaining = min(first_expiry, self.until) - now
        if remaining <= 60:
            raise VpnError('check_selection_changed')
        self._deadline = self._elapsed() + self.until - now
        self.delay = min(600, max(60, remaining - 120))

    def active(self, *, verify=False):
        # The scheduler can hold the desk lock. Never acquire the subscription
        # lock here: delivery owns it before entering the desk. A single lookup
        # observes removal, replacement and the listener's shutdown.
        preview, owner = self._preview(), self._owner()
        if (preview is None or owner is None or owner is not preview.subscriptions
                or owner._closed or self._elapsed() >= self._deadline or preview._now() >= self.until
                or not preview.delivery.matches_revision(self._request['delivery_revision'])
                or not preview.delivery.permits_delivery()):
            return False
        served = owner._served.get(self._key)
        if served is None:
            return False
        if verify:
            try:
                # This also observes revocation from another process.
                _current(preview, self._request, served)
            except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
                return False
            return self.active()
        return True


def _attempt(schedule, plan, listing, now):
    """Like Schedule._start, without pausing, starting, waking or saving anything."""
    if plan['state'] != 'active':
        return 'paused', None, ()
    if schedule.inflight and schedule.inflight['plan'] == plan['id']:
        return 'running', None, ()
    profile = next((p for p in listing['profiles'] if p['storage'] == plan['storage']
                    and p['id'] == plan['profile_id']), None)
    if schedule._verify(plan, listing, profile):
        return 'stale', None, ()
    if not personal_schedule.recovery.permitted(plan):
        return 'network', None, ()
    due = max(schedule._earliest_start(now), schedule._ready(plan, now))
    task, config, minutes = personal_profiles.validate(profile['spec'])
    try:
        personal_recovery.check_delay(schedule.desk, [plan], config)
    except PersonalError as exc:
        if exc.code != 'check_cooldown':
            raise
        due = max(due, exc.retry_at)
    if schedule.desk.running or schedule.desk.sync.busy or schedule.inflight:
        return 'busy', due, ()
    try:
        keys, _ = schedule._selection(plan, listing, due)
    except PersonalError as exc:
        if exc.code != 'interval_active':
            raise
        return 'skipped', due, ()
    selected = set(keys)
    rows = (r for r in listing['items'] if r['id'] in selected)
    eligible = {r['id'] for r in personal_profiles.eligible(rows, task, minutes, False, due)}
    return 'scheduled', due, eligible


def _report(schedule, served, available, expires, listing):
    now = schedule.clock()
    # Do not invoke the ordinary schedule list action from a monitor. It can
    # start the scheduler thread and record permanent pauses after a relock.
    exits = []
    for key in served.identities:
        expiry = available[key][1]['checked_at'] + MAX_AGE if key in available else None
        exits.append(dict(expires_at=expiry, plans=[]))
    for plan in schedule.plans.values():
        if plan['storage'] == 'file' and plan['vault']() is not schedule.desk._file:
            continue
        members = [(key, row) for key, row in zip(served.identities, exits, strict=True)
                   if key[2] == plan['storage'] and key[0] in plan['revisions']]
        if not members:
            continue
        state, due, candidates = _attempt(schedule, plan, listing, now)
        for (access, revision, _), row in members:
            result = state
            if revision != plan['revisions'][access]:
                result = 'stale'
            elif state == 'scheduled':
                if access not in candidates:
                    result = 'skipped'
                elif (row['expires_at'] and due < min(expires, row['expires_at'])
                      and ('device_timer' not in plan or due < plan['device_timer'].until)):
                    result = 'before'
                else:
                    result = 'late'
            row['plans'].append(dict(id=plan['id'], interval_min=plan['interval_min'],
                                     next_at=due, result=result))
    return dict(exits=exits, at=now)


def _review(schedule, served, listing):
    """Offer only matching timers and complete, verified file selections."""
    members = {(store, key): revision for key, revision, store in served.identities}
    file_ids = {key for store, key in members if store == 'file'}
    plans, saved = [], []
    for summary in schedule._listing(read_only=True)['plans']:
        plan = schedule.plans[summary['id']]
        if plan['storage'] == 'file' and plan['vault']() is not schedule.desk._file:
            continue
        overlap = [key for key, revision in plan['revisions'].items()
                   if members.get((plan['storage'], key)) == revision]
        if overlap:
            summary.pop('ids', None)
            # The normal scheduler revalidates the profile only once due.
            # Flag changes now without permanently pausing the actual timer.
            profile = next((p for p in listing['profiles'] if p['storage'] == plan['storage']
                            and p['id'] == plan['profile_id']), None)
            reason = schedule._verify(plan, listing, profile)
            if reason:
                summary.update(state='paused', reason=reason, next_at=None, backoff_until=None)
            summary['exact'] = len(overlap) == len(plan['ids']) == sum(
                store == plan['storage'] for store, _ in members)
            plans.append(summary)
    if file_ids:
        for row in personal_schedule.saved.listing(schedule):
            if (not row.get('reason') and set(row['ids']) == file_ids
                    and all(members['file', key] == revision
                            for key, revision in zip(row['ids'], row['revisions'], strict=True))):
                saved.append(row)
    return dict(plans=plans, saved=saved)


def _create(schedule, body):
    """A device review can approve exactly its complete group in one store."""
    request = body['plan']
    if type(request) is not dict:
        raise VpnError('invalid_request')
    if set(request) == {'saved'}:
        payload = personal_schedule.saved.selection(schedule, request['saved'])
    elif set(request) == {'storage', 'profile_id', 'interval_min'}:
        payload = dict(request)
    elif (set(request) == {'storage', 'profile_id', 'interval_min', 'device_only'}
          and request['device_only'] is True and type(request['interval_min']) is int
          and request['interval_min'] == 10):
        request = {k: v for k, v in request.items() if k != 'device_only'}
        payload = dict(request)
    else:
        raise VpnError('invalid_request')
    storage = payload['storage']
    ids = [row['id'] for row in body['selection'] if row['storage'] == storage]
    if not ids or storage not in personal_schedule.STORAGES or set(ids) != set(payload.get('ids', ids)):
        raise VpnError('invalid_selection')
    profile = next((p for p in personal_profiles.entries(schedule.desk._db)
                    if p['storage'] == storage and p['id'] == payload['profile_id']), None)
    if (not profile or personal_schedule._fingerprint(profile['spec']) !=
            personal_schedule._fingerprint(body['spec'])):
        raise VpnError('check_profile_changed')
    if 'saved' not in request:
        # Never turn Create into a resume with an unseen queue or restriction.
        if storage == 'file':
            for _, key, raw in personal_schedule.saved._rows(schedule.desk):
                try:
                    prior = personal_schedule.saved._read(key, raw)
                except personal_schedule.PersonalError:
                    continue        # An unreadable record of another plan, as in `saved.attach`.
                if prior['profile_id'] == profile['id'] and set(prior['ids']) == set(ids):
                    raise VpnError('plan_exists')
        request = dict(request, ids=ids)
    return dict(request, action='create', confirm=True)


def action(preview, body):
    start = body['action'] == 'exit-schedule-start'
    fields = {'action', 'id', 'expires_at', 'renewals', 'selection', 'delivery_revision'}
    if start:
        fields.update(('confirm', 'plan', 'spec'))
        if body.get('confirm') is not True:
            raise VpnError('confirmation_required')
    if (set(body) != fields or type(body['expires_at']) is not int or type(body['renewals']) is not int
            or type(body['id']) is not str):
        raise VpnError('invalid_request')
    owner, desk = preview.subscriptions, preview.desk
    schedule = desk.schedule
    # Listener before desk, scheduler before desk, as in issue() and action().
    with owner._lock, schedule.lock, desk.lock:
        if desk.closed or owner._closed or schedule.closed:
            raise VpnError('unavailable')
        served = next((s for s in owner._served.values() if s.grant_id == body['id']), None)
        _current(preview, body, served)
        # Read each history only once. An overlapping timer must be verified
        # in full, even though its other accesses never appear in the report.
        device_ids = {key[0] for key in served.identities}
        ids = device_ids.copy()
        if not start:
            for plan in schedule.plans.values():
                if device_ids.intersection(plan['ids']):
                    ids.update(plan['ids'])
        items = list(desk._items(access_ids=tuple(ids) if len(ids) <= 500 else None))
        available = owner._pool._eligible_items(items, set(served.identities))
        for key, proof in served.identities.items():
            if key in available and available[key][0].identity.hex() != proof:
                del available[key]
        if not start:
            listing = dict(items=items, profiles=personal_profiles.entries(desk._db),
                           file_unlocked=desk._file is not None)
            if body['action'] == 'exit-schedules':
                return _report(schedule, served, available, body['expires_at'], listing)
        if desk.running or desk.sync.busy:
            raise VpnError('busy')
        if (len(available) != len(served.identities)
                or len(device_ids) != len(available)
                or sum(item['id'] in device_ids for item in items) != len(available)):
            raise VpnError('check_selection_changed')
        if not start:
            return _review(schedule, served, listing)
        request = _create(schedule, body)
        _current(preview, body, served)
        if any(preview._now() >= row['checked_at'] + MAX_AGE for _, row in available.values()):
            raise VpnError('check_selection_changed')
        if body['plan'].get('device_only') is True:
            expiry = min(row['checked_at'] + MAX_AGE for key, (_, row) in available.items()
                         if key[2] == request['storage'])
            window = _DeviceTimer(preview, served, body, schedule, expiry)
            return {'created': schedule.create_device_timer(request, window)}
        return dict(created=schedule.action(request)['created'])
