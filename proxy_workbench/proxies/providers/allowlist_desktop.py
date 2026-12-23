"""One explicitly confirmed, finite Webshare run in the loopback owner session."""
from __future__ import annotations

from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
import secrets
import threading
from types import SimpleNamespace

import httpx

from ..own import desk as personal
from . import allowlist as allow, sync as provider_sync
from proxy_workbench.base import secrets as vaults


def _path():
    # Keep snapshots and one-shot claims together, outside Desktop backup/restore.
    return Path.home() / '.proxy-workbench-webshare' / 'home.json'


def _vacant(*, status=False):
    """Pin the destination without creating a directory or following a link."""
    folder = allow.local_path(_path().parent)
    home = folder.parent.lstat()
    try:
        private = folder.lstat()
    except FileNotFoundError:
        return (home.st_dev, home.st_ino), None
    path = allow.local_path(_path())
    allow._require(os.name != 'posix' or (private.st_uid == os.getuid() and not private.st_mode & 0o077),
                   'invalid_snapshot')
    if os.path.lexists(path):
        allow._require(status, 'protected')
        return None
    # A missing snapshot must not reset an enrolled budget, revocation or lost write.
    with os.scandir(folder) as entries:
        allow._require(not any(e.name.lower().startswith('webshare-') for e in entries), 'protected')
    return (home.st_dev, home.st_ino), (private.st_dev, private.st_ino, private.st_ctime_ns)


def _publish(raw, location):
    allow._require(_vacant() == location, 'snapshot_changed')
    if location[1] is None:
        allow.local_path(_path().parent).mkdir(mode=0o700)
    path = allow.local_path(_path())
    parent = path.parent.lstat()
    current = _vacant()
    allow._require(current[0] == location[0] and current[1][:2] == (parent.st_dev, parent.st_ino)
                   and (location[1] is None or location == current), 'snapshot_changed')
    allow.publish_private_file(path, raw, expected_parent=parent)


def _inputs(body):
    ids = body['plan'], body['record']
    ips = body['ips']
    allow._require(all(type(i) is str and re.fullmatch('[1-9][0-9]{0,18}', i)
                       and allow._number(int(i)) for i in ids)
                   and type(ips) is list and 2 <= len(ips) <= 8 and all(map(allow._ip, ips))
                   and len(set(ips)) == len(ips)
                   and allow._number(body['moves']) and body['moves'] <= 16
                   and allow._number(body['hours']) and body['hours'] <= 168, 'inputs')
    return int(ids[0]), int(ids[1]), tuple(ips), body['moves'], body['hours']


def _stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace('+00:00', 'Z')


def _read_plan(key, inputs, approved=None):
    plan_id, record_id, ips, moves, hours = inputs
    with httpx.HTTPTransport(trust_env=False, retries=0) as wire:
        api = allow._Webshare(wire, key, dict(plan_id=plan_id, schema='webshare-home/1'))
        plan = api.active_plan()
        records, observed = api.authorizations()
        allow._require(len(records) < 100, 'incomplete_list')
        owner = records.get(record_id)
        allow._require(owner and owner['ip_address'] in ips, 'authorization_changed')
        allow._require(observed in ips, 'ip_changed')
        allow._require(all(row['ip_address'] not in ips for i, row in records.items() if i != record_id),
                       'already_authorized')
        api.check_owned(owner)
    if approved is None:
        approved = int(allow.time.time())
    doc = dict(schema='webshare-home/1', plan_id=plan_id, plan_updated_at=plan['updated_at'],
               proxy_type=plan['proxy_type'], monthly_price_usd=plan['monthly_price'],
               additional_cost_usd=0, owned_authorization=owner, exclusive_ips=dict.fromkeys(ips, True),
               max_moves=moves, approved_at=_stamp(approved), expires_at=_stamp(approved + hours * 3600))
    raw = allow._encode(doc)
    allow._home_snapshot(raw)
    return raw, records, observed


def _save_phrases(doc):
    return ('IPS ' + ' '.join(doc['exclusive_ips']),
            f"SAVE {doc['plan_id']} {doc['owned_authorization']['id']} {doc['max_moves']} "
            f"{doc['expires_at']} USD 0")


def _connected(desk):
    # Caller holds the desk lock. Local status never opens the vault.
    conn = desk._db.get('system')
    account = provider_sync._account(conn, 'webshare')
    allow._require(not desk.closed and account and not account['failure']
                   and not provider_sync._awaiting_review(conn, account)
                   and provider_sync._account_id('system', 'webshare', account['ref']),
                   'account_unavailable')
    return account['ref']


def _credential(desk, expected=None):
    with desk.lock:
        ref = _connected(desk)
        vault = desk._vault('system')
        allow._require(vault is not None, 'vault_unavailable')
        try:
            token = vault.get(ref)
        except vaults.SecretError:
            raise allow._Refused('vault_unavailable') from None
        allow._require(token.username == 'webshare' and re.fullmatch(r'[!-~]{1,1024}', token.password)
                       and token.matches(token.password), 'account_unavailable')
        binding = ref, token.revision, allow._digest(token.verifier.encode())
        allow._require(expected is None or binding == expected, 'account_unavailable')
        return token.password, binding


class _DesktopPlan(allow._HomePlan):
    def __init__(self):
        path = allow.local_path(_path())
        parent = path.parent.lstat()
        allow._require(os.name != 'posix' or (parent.st_uid == os.getuid() and not parent.st_mode & 0o077),
                       'invalid_snapshot')
        super().__init__(path)
        self.stop = threading.Event()
        self.matches = 0
        self.poll_options = None
        self.retry_reads = None
        self.read_attempt = 0
        self.waiting = False

    def phrases(self, interval):
        ips, maintain = super().phrases(interval)
        if self.retry_reads:
            maintain += f' RETRY {self.retry_reads}'
        return ips, maintain

    def verify_removal(self, api):
        self.read_attempt += 1
        return super().verify_removal(api)

    def wait_retry(self, interval):
        self.waiting = True
        try:
            self.stop.wait(interval)
        finally:
            self.waiting = False

    def recovery_id(self, ref):
        # A stale confirmation must not settle a later move or another connection.
        return allow._digest(allow._encode(dict(scope=self.scope, ids=self.ids, pending=self.pending or self.addition,
                                                ref=ref)))

    def finish(self, added, final, progress):
        with self.service.lock, self.desk.lock:
            self.check_claim()
            super().finish(added, final, progress)
            if self.switched_ip:
                progress.update(owner=added['ip_address'], observed=self.switched_ip, record=str(added['id']))

    def before_write(self):
        allow._require(not self.service.closed, 'paused')
        _credential(self.desk, self.binding)
        self.check()
        allow._require(not self.stop.is_set(), 'paused')


class HomeMaintenance:
    def __init__(self, desk):
        self.desk = desk
        self.lock = threading.Lock()
        self.closed = self.previewing = False
        self.draft = self.preview = self.active = self.worker = None
        self.last = {}
        self.retry_at = 0

    def close(self):
        with self.lock:
            self.closed = True
            self.draft = self.preview = None
            if self.active:
                self.active.stop.set()
            worker = self.worker
        if worker:
            worker.join(timeout=1)

    def action(self, body):
        try:
            if type(body) is not dict:
                raise personal.PersonalError('invalid_request')
            action = body.get('action')
            if action == 'status' and len(body) == 1:
                return self._status()
            if body.get('confirm') is not True:
                raise personal.PersonalError('invalid_request')
            if action == 'prepare' and set(body) == {'action', 'confirm', 'plan', 'record', 'ips', 'hours', 'moves'}:
                return self._create(body)
            if action == 'save' and set(body) == {'action', 'confirm', 'ticket', 'sha256', 'ips', 'save'}:
                return self._create(body)
            retries = body.get('retry_reads')
            if 'retry_reads' in body and not (type(retries) is int and 1 <= retries <= 9):
                raise personal.PersonalError('invalid_request')
            if action == 'preview' and set(body) - {'verify_on_poll', 'stable_polls', 'resume_polls', 'retry_reads'} == {
                    'action', 'confirm', 'scope', 'interval'}:
                seconds = body['interval']
                verify = body.get('verify_on_poll', False)
                stable = body.get('stable_polls')
                resume = body.get('resume_polls', False)
                if (type(seconds) is int and 60 <= seconds <= 86400 and type(verify) is bool
                        and ('stable_polls' not in body or type(stable) is int and 3 <= stable <= 10)
                        and type(resume) is bool and (not resume or stable is not None)
                        and (retries is None or verify)):
                    return self._preview(body['scope'], seconds, verify, stable, resume, retries)
            if action == 'apply' and set(body) == {'action', 'confirm', 'ticket', 'ips', 'maintain'}:
                return self._apply(body)
            if action == 'inspect_add' and set(body) == {'action', 'confirm', 'scope', 'addition'}:
                return self._recover(body)
            if action == 'reconcile':
                expected = {'action', 'confirm', 'scope', 'removal'}
                seconds = body.get('interval')
                if 'after_switch' in body:
                    expected.add('after_switch')
                    if type(body['after_switch']) is not str:
                        raise personal.PersonalError('invalid_request')
                if retries:
                    expected.update(('retry_reads', 'interval'))
                    if type(seconds) is not int or not 60 <= seconds <= 86400:
                        raise personal.PersonalError('invalid_request')
                if set(body) == expected:
                    return self._recover(body)
            if action in ('revoke', 'pause') and set(body) == {'action', 'confirm', 'scope'}:
                with self.lock:
                    home = self.active or _DesktopPlan()
                    allow._require(home.scope == body['scope'], 'snapshot_changed')
                    if action == 'revoke':
                        home.revoke()
                    else:
                        allow._require(self.active is not None, 'snapshot_changed')
                    self.preview = None
                    home.stop.set()
                return self._status()
            raise personal.PersonalError('invalid_request')
        except allow._RateLimited as exc:
            with self.lock:
                self.retry_at = math.ceil(allow.time.time() + exc.delay)
            return dict(error='rate_limited', wait_seconds=exc.delay)
        except allow._Refused as exc:
            return dict(error=str(exc))
        except personal.PersonalError:
            raise
        except Exception:
            # Never return a vault, provider or local path exception.
            return dict(error='unavailable')

    def _create(self, body):
        saving = body['action'] == 'save'
        with self.lock:
            allow._require(not self.closed and not self.previewing and not self.active, 'busy')
            if saving:
                allow._require(self.draft and self.draft[0] == body['ticket'], 'review_expired')
            draft, self.draft = self.draft, None
            self.preview = None
            self.previewing = True
        try:
            if saving:
                _, inputs, location, binding, reading, deadline = draft
                raw = reading[0]
                doc = allow._home_snapshot(raw)
                approved = int(allow._time(doc['approved_at']))
                allow._require(body['sha256'] == allow._digest(raw), 'snapshot_changed')
                allow._require((body['ips'], body['save']) == _save_phrases(doc), 'cancelled')
                allow._require(allow.time.monotonic() < deadline and 0 <= allow.time.time() - approved < 120,
                               'review_expired')
                allow._require(_vacant() == location, 'snapshot_changed')
            else:
                inputs = _inputs(body)
                location = _vacant()
                binding = approved = None
            wait = math.ceil(self.retry_at - allow.time.time())
            if wait > 0:
                return dict(error='rate_limited', wait_seconds=wait)
            key, binding = _credential(self.desk, binding)
            fresh = _read_plan(key, inputs, approved)
            with self.lock, self.desk.lock:
                allow._require(not self.closed, 'paused')
                _credential(self.desk, binding)
                if saving:
                    allow._require(fresh == reading, 'state_changed')
                    allow._require(allow.time.monotonic() < deadline and 0 <= allow.time.time() - approved < 120,
                                   'review_expired')
                    _publish(raw, location)
                    return dict(saved=True)
                allow._require(_vacant() == location, 'snapshot_changed')
                raw, _, observed = fresh
                doc = allow._home_snapshot(raw)
                owner = doc['owned_authorization']
                ticket = secrets.token_hex(24)
                self.draft = ticket, inputs, location, binding, fresh, allow.time.monotonic() + 120
                return dict(ticket=ticket, sha256=allow._digest(raw), plan=str(doc['plan_id']),
                            kind=doc['proxy_type'], price=str(doc['monthly_price_usd']),
                            updated=_stamp(allow._time(doc['plan_updated_at'])),
                            record=str(owner['id']), created=_stamp(allow._time(owner['created_at'])),
                            owner=owner['ip_address'], observed=observed, ips=list(doc['exclusive_ips']),
                            remaining=doc['max_moves'], until=doc['expires_at'], phrases=_save_phrases(doc))
        finally:
            with self.lock:
                self.previewing = False

    def _status(self):
        with self.lock:
            if not self.active and _vacant(status=True) is not None:
                return dict(empty=True)
            home = self.active or _DesktopPlan()
            doc = home.doc
            data = dict(scope=home.scope, plan=str(doc['plan_id']), kind=doc['proxy_type'],
                        price=str(doc['monthly_price_usd']), until=doc['expires_at'],
                        ips=list(doc['exclusive_ips']), running=bool(self.active))
            if self.last.get('scope') == home.scope:
                data.update(self.last)
            if self.active:
                data.update(matches=home.matches, required=home.required_polls)
                if home.retry_reads:
                    data.update(read_attempt=home.read_attempt, waiting=home.waiting)
                if home.stop.is_set():
                    data['stopping'] = True
                return data
            try:
                home.load(inspect_pending=True, inspect_addition=True)
                if home.pending or home.addition:
                    data['blocked'] = 'sync_already_claimed'
                    if home.pending:
                        data['state'] = 'removal_unconfirmed'
                    elif data.get('state') != 'added_no_delete':
                        data['state'] = 'add_unconfirmed'
                    data.pop('record', None)
                else:
                    data.update(remaining=home.remaining, record=str(home.ids[-1]))
                    if home.polls:
                        data['saved_polls'] = {k: home.polls[k] for k in ('matches', 'required', 'interval', 'verify')}
                        if home.polls['retries']:
                            data['saved_polls']['retries'] = home.polls['retries']
                wait = math.ceil(max(self.retry_at, home.retry_at) - allow.time.time())
                if wait > 0:
                    data.update(blocked='rate_limited', wait_seconds=wait)
                elif home.pending or home.addition:
                    with self.desk.lock:
                        recovery = home.recovery_id(_connected(self.desk))
                    data['previous'] = str(home.ids[-1])
                    if home.pending:
                        data.update(removal=recovery, replacement=str(home.pending['id']),
                                    switch_prefix=home.switch_prefix())
                    else:
                        data.update(addition=recovery)
                elif data.get('error') == 'rate_limited':
                    data.pop('error')
                    data.pop('wait_seconds', None)
            except allow._Refused as exc:
                data['blocked'] = str(exc)
                if data['blocked'] == 'move_limit':
                    data.update(remaining=0, record=str(home.ids[-1]))
            # A different process may have advanced the same local home plan.
            if 'authorized_here' in data and (data.get('record') != self.last['record']
                                              or data.get('blocked') not in (None, 'move_limit')):
                for field in ('authorized_here', 'owner', 'observed'):
                    data.pop(field, None)
                if data.get('state') == 'verified':
                    data.pop('state')
            return data

    def _recover(self, body):
        addition = body['action'] == 'inspect_add'
        retries = body.get('retry_reads')
        with self.lock:
            allow._require(not self.closed and not self.previewing and not self.active, 'busy')
            self.draft = self.preview = None
            self.previewing = True
        try:
            home = _DesktopPlan()
            allow._require(home.scope == body['scope'], 'snapshot_changed')
            with allow._watch_lock(home.source.path):
                home.load(reconcile=not addition, recover_add=addition)
                wait = math.ceil(max(self.retry_at, home.retry_at) - allow.time.time())
                if wait > 0:
                    return dict(error='rate_limited', wait_seconds=wait)
                with self.desk.lock:
                    ref = _connected(self.desk)
                    recovery = body['addition' if addition else 'removal']
                    allow._require(recovery == home.recovery_id(ref), 'state_changed')
                    if 'after_switch' in body:
                        home.select_network(body['after_switch'])
                    key, home.binding = _credential(self.desk)
                home.desk, home.retry_reads, home.service = self.desk, retries, self
                if not retries:
                    # Preserve the synchronous, single-check Desktop action.
                    progress = dict(scope=home.scope)
                    try:
                        with httpx.HTTPTransport(trust_env=False, retries=0) as wire:
                            api = allow._Webshare(wire, key, home.doc)
                            if addition:
                                _, _, old, added = home.inspect_add(api)
                                allow._require(home.addition['receipt'], 'add_unproven')
                                return dict(previous=str(old['id']), replacement=str(added['id']),
                                            observed=added['ip_address'])
                            home.reconcile(api, progress)
                    except allow._RateLimited as exc:
                        home.retry_at = math.ceil(allow.time.time() + exc.delay)
                        home.save()
                        raise
                    with self.lock:
                        self.last = progress
            if retries:
                # Release the OS lock before the worker reacquires it and
                # verifies the pinned plan, state, claim and credential.
                with self.lock:
                    allow._require(not self.closed, 'paused')
                    return self._start(home, body['interval'], None)
            return self._status()
        finally:
            with self.lock:
                self.previewing = False

    def _preview(self, scope, interval, verify_on_poll, stable_polls, resume_polls, retries):
        with self.lock:
            allow._require(not self.closed and not self.previewing and not self.active, 'busy')
            self.draft = self.preview = None
            self.previewing = True
        try:
            home = _DesktopPlan()
            allow._require(home.scope == scope, 'snapshot_changed')
            with allow._watch_lock(home.source.path):
                home.verify_on_poll = verify_on_poll
                home.retry_reads = retries
                home.stable_polls = stable_polls
                if resume_polls:
                    home.resume_count = 0
                    home.poll_options = SimpleNamespace(interval=interval, stable_polls=stable_polls, retry_reads=retries)
                home.load()
                wait = math.ceil(max(self.retry_at, home.retry_at) - allow.time.time())
                if wait > 0:
                    return dict(error='rate_limited', wait_seconds=wait)
                if resume_polls:
                    # Do not hold a Desktop request or unlock the vault while waiting.
                    delay = home.poll_delay(home.poll_options, home.polls)
                    if delay:
                        allow._require(allow.time.time() + delay < home.expires, 'stale_snapshot')
                        return dict(error='poll_wait', wait_seconds=math.ceil(delay))
                key, home.binding = _credential(self.desk)
                home.desk, home.service = self.desk, self
                with httpx.HTTPTransport(trust_env=False, retries=0) as wire:
                    api = allow._Webshare(wire, key, home.doc)
                    if resume_polls:
                        try:
                            reading, _, _ = home.observe_polls(api, home.poll_options, confirmed=False)
                        except allow._RateLimited as exc:
                            if home.state.previous is not None:
                                home.retry_at = math.ceil(allow.time.time() + exc.delay)
                                home.save()
                            raise
                    else:
                        reading = home.observe(api)
                ticket = secrets.token_hex(24)
                with self.lock:
                    allow._require(not self.closed, 'paused')
                    home.check()
                    deadline = api.deadline if resume_polls else allow.time.monotonic() + 120
                    self.preview = ticket, home, interval, reading, deadline
                owner = reading[1][home.ids[-1]]
                return dict(ticket=ticket, owner=owner['ip_address'], observed=reading[2],
                            remaining=home.remaining, required=home.required_polls, phrases=home.phrases(interval),
                            resume_count=home.resume_count)
        finally:
            with self.lock:
                self.previewing = False

    def _apply(self, body):
        with self.lock:
            allow._require(not self.closed and not self.active and not self.previewing, 'busy')
            allow._require(self.preview and body['ticket'] == self.preview[0], 'review_expired')
            _, home, interval, reading, deadline = self.preview
            self.preview = None
            allow._require(allow.time.monotonic() < deadline, 'review_expired')
            allow._require((body['ips'], body['maintain']) == home.phrases(interval), 'cancelled')
            home.check()
            home.unclaimed()
            return self._start(home, interval, reading)

    def _start(self, home, interval, reading):
        # Called under self.lock. Only an approved preview can start monitoring.
        self.active = home
        self.last = dict(scope=home.scope, remaining=home.remaining, interval=interval)
        if reading is None:
            self.last.update(state='removal_unconfirmed', verify_only=True)
        else:
            self.last.update(state='checking', record=str(home.ids[-1]))
        if home.retry_reads:
            self.last['read_limit'] = 1 + home.retry_reads
        self.worker = threading.Thread(target=self._run, args=(home, interval, reading),
                                       name='webshare-home', daemon=True)
        try:
            self.worker.start()
        except RuntimeError:
            self.worker = self.active = None
            self.last = {}
            raise
        return dict(started=True)

    def _run(self, home, interval, approved):
        verify_only = approved is None
        progress = dict(self.last)
        try:
            with allow._watch_lock(home.source.path), httpx.HTTPTransport(trust_env=False, retries=0) as wire:
                previous = None
                while home.remaining:
                    allow._require(not home.stop.is_set(), 'paused')
                    key, _ = _credential(self.desk, home.binding)
                    api = allow._Webshare(wire, key, home.doc)
                    if verify_only or home.pending:
                        allow._require(home.pending, 'no_pending_removal')
                        home.reconcile(api, progress, retry_reads=home.retry_reads, interval=interval)
                        if verify_only:
                            break
                    else:
                        home.read_attempt = 0
                        poll = None
                        if home.poll_options:
                            reviewed = home.resume_count
                            reading, previous, poll = home.observe_polls(api, home.poll_options, confirmed=True)
                            if approved is not None:
                                allow._require(reviewed == home.resume_count, 'review_expired')
                        else:
                            reading = home.observe(api)
                        allow._require(not home.stop.is_set(), 'paused')
                        if approved is not None:
                            allow._require(reading == approved, 'state_changed')
                            home.enroll(reading[1])
                            approved = None
                        progress['state'] = 'monitoring'
                        previous = home.advance(api, reading, previous, progress, poll=poll)
                        if previous is not None:
                            progress['state'] = 'pending'
                    del api, key
                    if home.pending:
                        progress.pop('record', None)
                    else:
                        progress.update(record=str(home.ids[-1]), remaining=home.remaining)
                    with self.lock:
                        home.matches = previous[1] if previous is not None else 0
                        self.last = dict(progress)
                    if home.remaining:
                        home.check()
                        home.stop.wait(min(interval, home.deadline - allow.time.monotonic()))
        except allow._RateLimited as exc:
            progress.update(error='rate_limited', wait_seconds=exc.delay)
            with self.lock:
                self.retry_at = math.ceil(allow.time.time() + exc.delay)
            if home.state.previous is not None:
                home.retry_at = self.retry_at
                try:
                    home.save()
                except Exception:
                    progress['error'] = 'invalid_home_state'
        except allow._Refused as exc:
            progress['error'] = str(exc)
        except Exception:
            progress['error'] = 'unavailable'
        finally:
            if home.retry_reads:
                progress['read_attempt'] = home.read_attempt
            with self.lock:
                self.last = progress
                self.active = None
