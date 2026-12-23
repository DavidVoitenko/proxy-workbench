"""Watch, review or explicitly move one owner-approved Webshare IPv4 authorization."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import ipaddress
import json
import math
import os
import re
import sys
import tempfile
import time
import warnings
from contextlib import contextmanager, suppress
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import httpx

from proxy_workbench.base.local_files import local_path, publish_private_file
from proxy_workbench.gateway.dashboard_widgets import _read_regular_checked
from proxy_workbench.base.route_policy import unique_fields
from ..sources.desk import retry_after_from_response

_BASE = 'https://proxy.webshare.io/api/v2/'
_AUTH = 'proxy/ipauthorization/'
_MAX_BYTES = 256 * 1024
_MAX_AGE = 600
_FIELDS = {'schema', 'approved_at', 'plan_id', 'monthly_price_usd', 'owned_authorization',
           'new_ip', 'exclusive_ip', 'additional_cost_usd'}


class _Refused(ValueError):
    """Fixed diagnostic codes only."""


class _RateLimited(_Refused):
    def __init__(self, headers):
        super().__init__('rate_limited')
        now = time.time()
        until = retry_after_from_response(headers, now=now)
        self.delay = max(60, math.ceil(until - now)) if until is not None else 60


def _require(ok, reason='invalid_response'):
    if not ok:
        raise _Refused(reason)


def _invalid_constant(_):
    raise ValueError


def _json(raw, reason='invalid_response'):
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields,
                          parse_float=Decimal, parse_constant=_invalid_constant)
    except (ValueError, RecursionError, ArithmeticError):
        raise _Refused(reason) from None
    _require(type(data) is dict, reason)
    return data


def _number(value):
    return type(value) is int and 0 < value < 2**63


def _price(value):
    return type(value) in (int, Decimal) and 0 < value < 10**9


def _ip(value):
    if type(value) is not str:
        return False
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError:
        return False
    return str(ip) == value and ip.is_global and not ip.is_multicast and not ip.is_reserved


def _time(value):
    if type(value) is str and len(value) <= 40:
        try:
            stamp = datetime.fromisoformat(value)
            if stamp.tzinfo is not None:
                return stamp.timestamp()
        except (ValueError, OSError, OverflowError):
            pass
    raise _Refused('invalid_time')


def _record(row):
    _require(type(row) is dict and set(row) == {'id', 'ip_address', 'created_at', 'last_used_at'})
    _require(_number(row['id']) and _ip(row['ip_address']))
    created = _time(row['created_at'])
    _require(row['last_used_at'] is None or _time(row['last_used_at']) >= created)
    return row


def _snapshot(path, *, watch=False):
    _require('://' not in path and not path.replace('\\', '/').startswith('//'), 'invalid_snapshot')
    info = Path(path).lstat()
    _require(info.st_nlink == 1 and (os.name != 'posix' or info.st_uid == os.getuid()), 'invalid_snapshot')
    data = _json(_read_regular_checked(path, 8192, private_only=True), 'invalid_snapshot')
    if watch:
        _require(set(data) == {'schema', 'plan_id', 'monthly_price_usd', 'owned_authorization'}
                 and data['schema'] == 'webshare-watch/1', 'invalid_snapshot')
        _require(_number(data['plan_id']) and _price(data['monthly_price_usd']), 'cost_unconfirmed')
        _record(data['owned_authorization'])
        return data
    _require(set(data) == _FIELDS and data['schema'] == 'webshare-allowlist/1', 'invalid_snapshot')
    _require(_number(data['plan_id']) and _price(data['monthly_price_usd'])
             and type(data['additional_cost_usd']) is int and data['additional_cost_usd'] == 0,
             'cost_unconfirmed')
    _require(data['exclusive_ip'] is True and _ip(data['new_ip']), 'ownership_unconfirmed')
    old = _record(data['owned_authorization'])
    _require(old['ip_address'] != data['new_ip'], 'already_current')
    approved = _time(data['approved_at'])
    _require(_time(old['created_at']) <= approved and 0 <= time.time() - approved <= _MAX_AGE, 'stale_snapshot')
    return data


class _Webshare:
    def __init__(self, wire, key, snapshot, *, before_request=None):
        self.wire = wire
        self.key = key
        self.snapshot = snapshot
        self.deadline = time.monotonic() + 120
        self.plan = snapshot['plan_id']
        self.before_request = before_request

    def _request(self, method, path, *, query=None, data=None, expected=200):
        _require(method == 'GET' or self.snapshot['schema'] == 'webshare-allowlist/1', 'watch_read_only')
        if self.before_request:
            self.before_request()
        _require(time.monotonic() < self.deadline, 'review_expired')
        request = httpx.Request(method, _BASE + path, params=query, json=data,
                                headers={'Authorization': 'Token ' + self.key, 'Accept': 'application/json',
                                         'Accept-Encoding': 'identity'},
                                extensions={'timeout': httpx.Timeout(6).as_dict()})
        reply = self.wire.handle_request(request)
        if reply.status_code == 429:
            error = _RateLimited(reply.headers)
            with suppress(httpx.HTTPError, httpx.StreamError, OSError):
                reply.close()
            raise error
        try:
            _require(reply.status_code == expected, 'provider_refused')
            _require(reply.headers.get('content-encoding', 'identity').lower() == 'identity')
            declared = reply.headers.get('content-length')
            if declared is not None:
                _require(re.fullmatch('[0-9]{1,12}', declared) and int(declared) <= _MAX_BYTES)
            raw = bytearray()
            for chunk in reply.iter_bytes():
                _require(time.monotonic() < self.deadline and len(raw) + len(chunk) <= _MAX_BYTES)
                raw.extend(chunk)
            _require(declared is None or len(raw) == int(declared))
            if expected == 204:
                _require(not raw)
                return None
            return _json(raw)
        finally:
            reply.close()

    def active_plan(self):
        plan = self._request('GET', f'subscription/plan/{self.plan}/')
        _require(_number(plan.get('id')) and plan['id'] == self.plan and plan.get('status') == 'active'
                 and plan.get('proxy_type') in ('shared', 'semidedicated', 'dedicated')
                 and plan.get('is_unlimited_ip_authorizations') is True
                 and _price(plan.get('monthly_price')), 'cost_unconfirmed')
        _time(plan.get('updated_at'))
        return plan

    def plan_revision(self):
        plan = self.active_plan()
        _require(plan['monthly_price'] == self.snapshot['monthly_price_usd'], 'cost_unconfirmed')
        return plan['proxy_type'], plan['updated_at']

    def inspect(self):
        revision = self.plan_revision()
        records, observed = self.authorizations()
        return revision, records, observed

    def authorizations(self):
        return self.authorization_list(), self.public_ip()

    def authorization_list(self):
        listing = self._request('GET', _AUTH, query={'plan_id': self.plan, 'page': 1, 'page_size': 100})
        rows = listing.get('results')
        _require(type(rows) is list and type(listing.get('count')) is int
                 and listing['count'] == len(rows) <= 100
                 and listing.get('next', False) is None and listing.get('previous', False) is None,
                 'incomplete_list')
        records = {}
        addresses = set()
        for row in rows:
            item = _record(row)
            _require(item['id'] not in records and item['ip_address'] not in addresses, 'ambiguous_list')
            records[item['id']] = item
            addresses.add(item['ip_address'])
        return records

    def public_ip(self):
        observed = self._request('GET', _AUTH + 'whatsmyip/')
        _require(_ip(observed.get('ip_address')), 'invalid_response')
        return observed['ip_address']

    def state(self):
        plan, records, current = self.inspect()
        _require(current == self.snapshot['new_ip'], 'ip_changed')
        return plan, records

    def verify_state(self, plan, records):
        # Never let a later connection loss hide an already visible mismatch.
        _require(self.plan_revision() == plan and self.authorization_list() == records, 'state_changed')
        _require(self.public_ip() == self.snapshot['new_ip'], 'ip_changed')

    def add(self):
        return _record(self._request('POST', _AUTH, query={'plan_id': self.plan},
                                     data={'ip_address': self.snapshot['new_ip']}, expected=201))

    def check_owned(self, old=None):
        if old is None:
            old = self.snapshot['owned_authorization']
        path = _AUTH + str(old['id']) + '/'
        query = {'plan_id': self.plan}
        _require(_record(self._request('GET', path, query=query)) == old, 'authorization_changed')

    def remove_owned(self):
        path = _AUTH + str(self.snapshot['owned_authorization']['id']) + '/'
        self._request('DELETE', path, query={'plan_id': self.plan}, expected=204)


def _review(snapshot, records):
    old = snapshot['owned_authorization']
    others = sorted(set(records) - {old['id']})
    print(f"Webshare plan {snapshot['plan_id']} · active · unlimited IP authorizations\n"
          f"Monthly price USD {snapshot['monthly_price_usd']} · additional cost confirmed by owner USD 0\n"
          f"+ {snapshot['new_ip']}\n- {old['ip_address']} (authorization {old['id']})\n"
          f"Unchanged authorization IDs {others}", file=sys.stderr)


def _confirm(snapshot, *, schedule=None):
    old = snapshot['owned_authorization']
    target = f"{snapshot['plan_id']} {old['id']} {snapshot['new_ip']}"
    phrase = f"MOVE {target}"
    if schedule:
        phrase = f"SYNC {target} {schedule.checks} {schedule.interval}"
        print(f"One move after two matching readings. Up to {schedule.checks} checks including "
              f"this preview, {schedule.interval} seconds apart. No further prompt.", file=sys.stderr)
    print("Verify the plan and list in your dashboard. Only continue if the new IP is exclusively yours, "
          "unused on other plans or accounts, and both operations are included at no extra cost.\n"
          f"Type {phrase} to proceed.", file=sys.stderr)
    return sys.stdin.readline(128).rstrip('\r\n') == phrase


def _key():
    _require(sys.stdin.isatty() and sys.stderr.isatty(), 'private_terminal_required')
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        key = getpass.getpass('Webshare API key: ')
    _require(re.fullmatch('[!-~]{1,1024}', key), 'invalid_key')
    return key


def _wait_for_target(args, api, current, expected, deadline):
    """The preview is observation one. Never adopt a different IP or a changed list."""
    snapshot = api.snapshot
    old_ip = snapshot['owned_authorization']['ip_address']
    matched = current == snapshot['new_ip']
    _require(_confirm(snapshot, schedule=args), 'cancelled')
    for _ in range(args.checks - 1):
        _require(_snapshot(args.snapshot) == snapshot, 'snapshot_changed')
        _require(time.monotonic() + args.interval < deadline, 'stale_snapshot')
        time.sleep(args.interval)
        _require(_snapshot(args.snapshot) == snapshot, 'snapshot_changed')
        api.deadline = min(deadline, time.monotonic() + 120)
        plan, records, current = api.inspect()
        _require((plan, records) == expected, 'state_changed')
        if current == snapshot['new_ip']:
            if matched:
                return
            matched = True
        else:
            _require(not matched and current == old_ip, 'ip_changed')
    raise _Refused('change_unconfirmed')


def _sync_marker(path, snapshot):
    # Bind even renamed snapshots in this directory to the same one-shot claim.
    scope = [snapshot['plan_id'], snapshot['owned_authorization']['id']]
    return local_path(path).with_name('webshare-' + _digest(json.dumps(scope).encode()) + '.sync.json')


def _run(args, progress):
    snapshot = _snapshot(args.snapshot)
    old = snapshot['owned_authorization']
    if args.apply:
        marker = _sync_marker(args.snapshot, snapshot)
        _require(not os.path.lexists(marker), 'sync_already_claimed')
        parent = marker.parent.lstat()
    if args.sync_ip:
        deadline = time.monotonic() + (_MAX_AGE - (time.time() - _time(snapshot['approved_at'])))
    key = _key()
    with httpx.HTTPTransport(trust_env=False, retries=0) as wire:
        api = _Webshare(wire, key, snapshot)
        if args.sync_ip:
            api.deadline = min(api.deadline, deadline)
        plan, records, current = api.inspect()
        _require(current == snapshot['new_ip'] or args.sync_ip and current == old['ip_address'], 'ip_changed')
        _require(records.get(old['id']) == old, 'authorization_changed')
        _require(len(records) < 100, 'incomplete_list')
        _require(all(r['ip_address'] != snapshot['new_ip'] for r in records.values()), 'already_authorized')
        _review(snapshot, records)
        if not args.apply:
            progress['state'] = 'preview'
            return
        if args.sync_ip:
            _wait_for_target(args, api, current, (plan, records), deadline)
            api.check_owned()
        else:
            _require(_confirm(snapshot), 'cancelled')
        _require(api.state() == (plan, records), 'state_changed')
        _require(_snapshot(args.snapshot) == snapshot, 'snapshot_changed')
        _require(not os.path.lexists(marker), 'sync_already_claimed')
        if args.sync_ip:
            # Claim before POST, including when its response is lost. No
            # automatic resume can distinguish a lost reply from a lost POST.
            publish_private_file(marker, _encode({'schema': 'webshare-sync-claim/1'}), expected_parent=parent)
            _require(_snapshot(args.snapshot) == snapshot, 'snapshot_changed')
        def recheck(_added, _final):
            _require(_snapshot(args.snapshot) == snapshot, 'snapshot_changed')

        _move(api, plan, records, progress, recheck)
        progress['state'] = 'verified'


def _move(api, plan, records, progress, recheck, *, retired=(), on_created=None):
    # From here, a lost response means an unknown outcome. Never retry
    # a write or compensate by deleting an address from a fresh list.
    progress['state'] = 'add_unconfirmed'
    added = api.add()
    _require(added['ip_address'] == api.snapshot['new_ip'] and added['id'] not in records
             and added['id'] not in retired and added['last_used_at'] is None, 'unexpected_add')
    both = dict(records)
    both[added['id']] = added
    if on_created:
        on_created(both)
    api.verify_state(plan, both)
    progress['state'] = 'added_no_delete'
    api.check_owned()
    del both[api.snapshot['owned_authorization']['id']]
    recheck(added, both)
    progress['state'] = 'removal_unconfirmed'
    api.remove_owned()
    api.verify_state(plan, both)
    return added, both


def _encode(document):
    raw = (json.dumps(document, indent=2, default=float, allow_nan=False) + '\n').encode()
    _require(_json(raw) == document and len(raw) <= 8192, 'invalid_draft')
    return raw


def _digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


class _WatchFile:
    """Replace only the unedited private file we created or explicitly resumed."""

    def __init__(self, value, *, resume):
        self.path = local_path(value)
        self.parent = self.path.parent.lstat()
        self.previous = None
        if os.path.lexists(self.path):
            _require(resume, 'draft_exists')
            self.revision = self.path.lstat()
            _require(self.revision.st_nlink == 1 and
                     (os.name != 'posix' or self.revision.st_uid == os.getuid()), 'invalid_watch_file')
            self.previous = _read_regular_checked(self.path, 8192, private_only=True)

    def verify(self):
        if self.previous is None:
            _require(not os.path.lexists(self.path), 'draft_changed')
            return
        info = local_path(self.path).lstat()
        _require(os.path.samestat(self.path.parent.lstat(), self.parent)
                 and os.path.samestat(info, self.revision) and info.st_nlink == 1
                 and _read_regular_checked(self.path, 8192, private_only=True) == self.previous,
                 'draft_changed')

    def publish(self, raw):
        if raw == self.previous:
            self.verify()
            return
        if self.previous is None:
            publish_private_file(self.path, raw, expected_parent=self.parent)
        else:
            owner = None
            try:
                with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as staged:
                    owner = os.fstat(staged.fileno())
                    staged.write(raw)
                    staged.flush()
                    os.fsync(staged.fileno())
                temporary = os.lstat(staged.name)
                _require(os.path.samestat(self.path.parent.lstat(), self.parent)
                         and os.path.samestat(temporary, owner) and temporary.st_nlink == 1,
                         'draft_changed')
                self.verify()
                os.replace(staged.name, self.path)
            except BaseException:
                with suppress(OSError):
                    if owner is not None and os.path.samestat(os.lstat(staged.name), owner):
                        os.unlink(staged.name)
                raise
        self.previous = raw
        self.revision = self.path.lstat()


_INVALIDATED = {'schema': 'webshare-allowlist-draft/1', 'new_ip': None}


@contextmanager
def _watch_lock(path):
    # The snapshot is stable across atomic replacements of either output.
    # An OS lock also releases on process death, with no stale lock file.
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(local_path(path), flags), 'rb') as handle:
        try:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0x7FFFFFFF)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise _Refused('watch_busy') from None
        yield


def _draft_document(snapshot, owned, current):
    return dict(snapshot, schema='webshare-allowlist-draft/1', owned_authorization=owned,
                new_ip=current, approved_at=None, exclusive_ip=False, additional_cost_usd=None)


def _same_owner(owned, old):
    return owned and all(owned[k] == old[k] for k in ('id', 'ip_address', 'created_at'))


class _WatchState:
    """Persist only fingerprints and fixed states. Never restore an approval."""

    def __init__(self, args, snapshot):
        self.file = _WatchFile(args.watch_state, resume=True) if args.watch_state else None
        resume = self.file is not None and self.file.previous is not None
        self.draft = _WatchFile(args.draft, resume=resume) if args.draft else None
        self.previous = self.last_ip = self.plan = None
        self.retry_at = 0
        if not self.file:
            return

        path = local_path(args.snapshot)
        target = self.draft.path if self.draft else None
        _require(self.file.path not in (path, target) and target != path, 'invalid_arguments')
        binding = [str(path), str(target), _digest(_read_regular_checked(path, 8192, private_only=True))]
        self.scope = _digest(json.dumps(binding).encode())
        if not resume:
            return

        doc = _json(self.file.previous, 'invalid_watch_state')
        _require(set(doc) == {'schema', 'scope', 'plan', 'state', 'last_ip', 'retry_at', 'draft', 'pending'}
                 and doc['schema'] == 'webshare-watch-state/1', 'invalid_watch_state')
        _require(doc['scope'] == self.scope, 'watch_mismatch')
        for field in ('plan', 'last_ip', 'draft', 'pending'):
            value = doc[field]
            _require(value is None or type(value) is str and re.fullmatch('[a-f0-9]{64}', value),
                     'invalid_watch_state')
        self.plan, self.last_ip, self.retry_at = doc['plan'], doc['last_ip'], doc['retry_at']
        state = doc['state']
        _require(state in (None, 'changed', 'current', 'already_authorized', 'rate_limited', 'unavailable')
                 and type(self.retry_at) is int and 0 <= self.retry_at <= 253402387200
                 and (state == 'rate_limited' or doc['pending'] or not self.retry_at)
                 and (state != 'rate_limited' or self.retry_at)
                 and (self.last_ip is None or self.plan is not None), 'invalid_watch_state')
        if state is not None:
            observed = state not in ('rate_limited', 'unavailable')
            _require(not observed or self.last_ip and self.plan, 'invalid_watch_state')
            self.previous = state, self.last_ip if observed else None

        raw = self.draft.previous if self.draft else None
        _require(not doc['pending'] or self.draft, 'invalid_watch_state')
        _require(_digest(raw) == doc['draft'] or raw is not None and _digest(raw) == doc['pending'],
                 'draft_changed')
        if raw is not None and raw != _encode(_INVALIDATED):
            candidate = _json(raw, 'draft_changed')
            owned = _record(candidate.get('owned_authorization'))
            current = candidate.get('new_ip')
            _require(_same_owner(owned, snapshot['owned_authorization']) and _ip(current)
                     and raw == _encode(_draft_document(snapshot, owned, current)), 'draft_changed')

    def checkpoint(self, raw, *, pending=None):
        doc = {'schema': 'webshare-watch-state/1', 'scope': self.scope, 'plan': self.plan,
               'state': self.previous[0] if self.previous else None, 'last_ip': self.last_ip,
               'retry_at': self.retry_at, 'draft': _digest(raw), 'pending': _digest(pending)}
        self.file.publish(_encode(doc))

    def observe(self, state, current, delay, document):
        fingerprint = _digest(current.encode()) if current is not None else None
        reading = state, fingerprint
        event = None
        if self.previous != reading:
            if self.previous is None:
                event = 'started'
            elif current is None:
                event = state
            elif self.last_ip is not None and fingerprint != self.last_ip:
                event = 'returned' if state == 'current' else 'changed'
            else:
                event = 'resumed'
        retry_at = math.ceil(time.time() + delay) if state == 'rate_limited' else 0
        raw = None
        if self.draft:
            if document is None and self.draft.previous is not None:
                document = _INVALIDATED
            raw = _encode(document) if document else None
            if self.file and raw != self.draft.previous:
                # Keep the last committed observation until the draft is safe.
                # On interruption accept only these exact bytes, then repoll.
                self.draft.verify()
                self.retry_at = max(self.retry_at, retry_at)
                self.checkpoint(self.draft.previous, pending=raw)
            self.draft.publish(raw)
        self.previous = reading
        if fingerprint is not None:
            self.last_ip = fingerprint
        self.retry_at = retry_at
        if self.file:
            self.checkpoint(raw)
        return event


def _watch(args):
    snapshot = _snapshot(args.snapshot, watch=True)
    if args.watch_state:
        with _watch_lock(args.snapshot):
            return _poll(args, snapshot)
    return _poll(args, snapshot)


def _poll(args, snapshot):
    old = snapshot['owned_authorization']
    watch = _WatchState(args, snapshot)
    key = _key()
    if watch.retry_at:
        time.sleep(max(0, watch.retry_at - time.time()))
    remaining = args.checks
    with httpx.HTTPTransport(trust_env=False, retries=0) as wire:
        while True:
            delay = args.interval
            current = None
            try:
                _require(_snapshot(args.snapshot, watch=True) == snapshot, 'snapshot_changed')
                api = _Webshare(wire, key, snapshot)
                observed_plan, records, current = api.inspect()
                _require(_snapshot(args.snapshot, watch=True) == snapshot, 'snapshot_changed')
                plan = _digest(json.dumps(observed_plan).encode())
                _require(watch.plan is None or watch.plan == plan, 'plan_changed')
                watch.plan = plan
                owned = records.get(old['id'])
                # Usage may advance while the same authorization is active.
                _require(_same_owner(owned, old), 'authorization_changed')
                _require(current != key, 'invalid_response')
                if current == old['ip_address']:
                    state = 'current'
                elif any(r['ip_address'] == current for r in records.values()):
                    state = 'already_authorized'
                else:
                    _require(len(records) < 100, 'incomplete_list')
                    state = 'changed'
            except _RateLimited as exc:
                delay = max(delay, exc.delay)
                state = 'rate_limited'
            except (httpx.TransportError, httpx.StreamError):
                state = 'unavailable'
            except (_Refused, OSError, ValueError):
                watch.observe('unavailable', None, delay, None)
                raise

            # Never refresh ownership, approval time or cost assertions on
            # the owner's behalf. A draft cannot authorize either write.
            document = _draft_document(snapshot, owned, current) if state == 'changed' else None
            event = watch.observe(state, current, delay, document)
            if event:
                notice = {'event': event, 'state': state, 'draft': bool(watch.draft and state == 'changed')}
                if state == 'rate_limited':
                    notice['wait_seconds'] = delay
                print(json.dumps(notice, sort_keys=True), flush=True)
            if remaining is not None:
                remaining -= 1
                if not remaining:
                    return 0 if current is not None else 2
            time.sleep(delay)


def _home_snapshot(raw):
    doc = _json(raw, 'invalid_snapshot')
    fields = (_FIELDS - {'new_ip', 'exclusive_ip'}) | {
        'exclusive_ips', 'expires_at', 'max_moves', 'plan_updated_at', 'proxy_type'}
    _require(set(doc) == fields and doc['schema'] == 'webshare-home/1', 'invalid_snapshot')
    old = _record(doc['owned_authorization'])
    _require(_number(doc['plan_id']) and _price(doc['monthly_price_usd'])
             and type(doc['additional_cost_usd']) is int and doc['additional_cost_usd'] == 0,
             'cost_unconfirmed')
    ips = doc['exclusive_ips']
    _require(type(ips) is dict and 2 <= len(ips) <= 8 and old['ip_address'] in ips
             and all(_ip(ip) and approved is True for ip, approved in ips.items()),
             'ownership_unconfirmed')
    approved, expires = _time(doc['approved_at']), _time(doc['expires_at'])
    _require(doc['proxy_type'] in ('shared', 'semidedicated', 'dedicated')
             and _time(doc['plan_updated_at']) <= approved and _time(old['created_at']) <= approved
             and doc['expires_at'].isascii() and doc['expires_at'].isprintable()
             and 0 < expires - approved <= 7 * 86400
             and _number(doc['max_moves']) and doc['max_moves'] <= 16, 'invalid_snapshot')
    return doc


def _identities(records):
    # Usage may advance while idle. During a move compare the full rows instead.
    rows = [(i, records[i]['ip_address'], records[i]['created_at']) for i in sorted(records)]
    return _digest(json.dumps(rows).encode())


def _exact_list(records):
    # Include last_used_at. Ignore only the ordering of rows and fields.
    return _digest(json.dumps(records, sort_keys=True).encode())


class _HomePlan:
    """Only an exact, verified creation can advance the authorized record ID."""

    def __init__(self, path):
        self.verify_on_poll = False
        self.switched_ip = None
        self.stable_polls = None
        self.resume_count = None
        self.last_clock = None
        self.source = _WatchFile(path, resume=True)
        _require(self.source.previous is not None, 'invalid_snapshot')
        self.doc = _home_snapshot(self.source.previous)
        self.scope = _digest(self.source.previous)
        self.revoked = self.source.path.with_name(f'webshare-{self.scope}.revoked')
        self.approved = _time(self.doc['approved_at'])
        self.expires = _time(self.doc['expires_at'])
        self.deadline = time.monotonic() + (self.expires - time.time())

    def revoke(self):
        self.source.verify()
        if not os.path.lexists(self.revoked):
            publish_private_file(self.revoked, _encode({'schema': 'webshare-revocation/1'}),
                                 expected_parent=self.source.parent)

    def load(self, *, reconcile=False, inspect_pending=False, recover_add=False, inspect_addition=False):
        scope = [self.doc['plan_id'], self.doc['owned_authorization']['id'], self.approved]
        name = 'webshare-' + _digest(json.dumps(scope).encode()) + '.home.json'
        self.state = _WatchFile(self.source.path.with_name(name), resume=True)
        self.ids = [self.doc['owned_authorization']['id']]
        self.records = None
        self.retry_at = 0
        self.pending = None
        self.addition = None
        self.polls = None
        if self.state.previous is not None:
            data = _json(self.state.previous, 'invalid_home_state')
            checksum = data.pop('checksum', None)
            _require(checksum == _digest(_encode(data)), 'invalid_home_state')
            if data.get('schema') == 'webshare-home-polls/1':
                polls = data.pop('polls', None)
                _require(type(polls) is dict and set(polls) == {
                    'target', 'listing', 'matches', 'required', 'interval', 'verify', 'retries', 'wall', 'mono'}
                    and _number(polls['required']) and 3 <= polls['required'] <= 10
                    and _number(polls['matches']) and polls['matches'] < polls['required']
                    and _number(polls['interval']) and 60 <= polls['interval'] <= 86400
                    and type(polls['verify']) is bool and type(polls['retries']) is int
                    and 0 <= polls['retries'] <= (9 if polls['verify'] else 0)
                    and _number(polls['wall']) and self.approved <= polls['wall'] / 1e6 < self.expires
                    and _number(polls['mono'])
                    and type(polls['listing']) is str and re.fullmatch('[a-f0-9]{64}', polls['listing'])
                    and polls['target'] in [_digest(ip.encode()) for ip in self.doc['exclusive_ips']]
                    and data.get('retry_at') == 0, 'invalid_home_state')
                self.polls = polls
            elif data.get('schema') == 'webshare-home-pending/1':
                pending = data.pop('pending', None)
                _require(type(pending) is dict and set(pending) == {'id', 'final'}
                         and _number(pending['id']) and type(pending['final']) is str
                         and re.fullmatch('[a-f0-9]{64}', pending['final']), 'invalid_home_state')
                self.pending = pending
            elif data.get('schema') == 'webshare-home-adding/1':
                addition = data.pop('addition', None)
                _require(type(addition) is dict and set(addition) == {'target', 'before', 'receipt'}
                         and all(type(value) is str and re.fullmatch('[a-f0-9]{64}', value)
                                 for key, value in addition.items() if key != 'receipt' or value is not None),
                         'invalid_home_state')
                self.addition = addition
            else:
                _require(data.get('schema') == 'webshare-home-state/1', 'invalid_home_state')
            _require(set(data) == {'schema', 'scope', 'ids', 'records', 'retry_at'}, 'invalid_home_state')
            _require(data['scope'] == self.scope, 'snapshot_changed')
            ids = data['ids']
            _require(type(ids) is list and 1 <= len(ids) <= self.doc['max_moves'] + 1
                     and all(map(_number, ids)) and len(ids) == len(set(ids)) and ids[:1] == self.ids
                     and type(data['records']) is str and re.fullmatch('[a-f0-9]{64}', data['records'])
                     and type(data['retry_at']) is int and data['retry_at'] >= 0, 'invalid_home_state')
            self.ids, self.records, self.retry_at = ids, data['records'], data['retry_at']
        self.check()
        if recover_add or (inspect_addition and self.addition):
            _require(self.addition, 'no_pending_add')
            self.load_claim()
        elif reconcile or (inspect_pending and self.pending):
            _require(self.pending and self.pending['id'] not in self.ids, 'no_pending_removal')
            self.load_claim()
        else:
            _require(not self.pending and not self.addition, 'sync_already_claimed')
            self.unclaimed()
        _require(self.remaining > 0, 'move_limit')

    @property
    def remaining(self):
        return self.doc['max_moves'] + 1 - len(self.ids)

    def check(self):
        self.source.verify()
        self.state.verify()
        _require(not os.path.lexists(self.revoked), 'revoked')
        now = time.time()
        if self.resume_count is not None:
            clock = now, time.monotonic()
            if self.last_clock:
                wall, mono = self.last_clock
                _require(now >= wall and clock[1] >= mono
                         and abs((now - wall) - (clock[1] - mono)) <= 2, 'clock_changed')
            self.last_clock = clock
        _require(self.approved <= now < self.expires and time.monotonic() < self.deadline
                 and (self.state.previous is not None or now - self.approved <= _MAX_AGE),
                 'stale_snapshot')

    def marker(self):
        target = dict(self.doc, owned_authorization={'id': self.ids[-1]})
        return _sync_marker(self.source.path, target)

    def load_claim(self):
        self.claim = _WatchFile(self.marker(), resume=True)
        _require(self.claim.previous == _encode({'schema': 'webshare-sync-claim/1'}), 'invalid_home_state')

    def unclaimed(self):
        marker = self.marker()
        _require(not os.path.lexists(marker), 'sync_already_claimed')
        return marker

    def save(self):
        data = dict(schema='webshare-home-state/1', scope=self.scope, ids=self.ids,
                    records=self.records, retry_at=self.retry_at)
        if self.pending:
            data.update(schema='webshare-home-pending/1', pending=self.pending)
        elif self.addition:
            data.update(schema='webshare-home-adding/1', addition=self.addition)
        elif self.polls and not self.retry_at:
            data.update(schema='webshare-home-polls/1', polls=self.polls)
        self.state.publish(_encode(dict(data, checksum=_digest(_encode(data)))))

    def observe(self, api):
        self.check()
        self.unclaimed()
        api.deadline = min(self.deadline, time.monotonic() + 120)
        plan, records, current = api.inspect()
        self.check()
        _require(plan == (self.doc['proxy_type'], self.doc['plan_updated_at']), 'plan_changed')
        _require(len(records) < 100, 'incomplete_list')
        owned = records.get(self.ids[-1])
        _require(owned and (len(self.ids) > 1 or _same_owner(owned, self.doc['owned_authorization'])),
                 'authorization_changed')
        _require(self.records is None or self.records == _identities(records), 'state_changed')
        ips = self.doc['exclusive_ips']
        _require(current in ips and owned['ip_address'] in ips, 'ip_changed')
        _require(all(r['ip_address'] not in ips for i, r in records.items() if i != owned['id']),
                 'already_authorized')
        return plan, records, current

    def poll_delay(self, args, saved):
        """Only matching settings and two consistent clocks can bridge a restart."""
        if not saved:
            return 0
        _require((saved['required'], saved['interval'], saved['verify'], saved['retries']) ==
                 (args.stable_polls, args.interval, self.verify_on_poll, args.retry_reads or 0),
                 'poll_settings_changed')
        wall = (round(time.time() * 1e6) - saved['wall']) / 1e6
        mono = (round(time.monotonic() * 1e6) - saved['mono']) / 1e6
        _require(wall >= 0, 'clock_changed')
        if max(wall, mono) > 2 * args.interval or mono < 0 or abs(wall - mono) > 2:
            return None
        return max(0, args.interval - min(wall, mono))

    def observe_polls(self, api, args, confirmed):
        saved = self.polls
        delay = self.poll_delay(args, saved)
        if delay:
            _require(time.time() + delay < self.expires, 'stale_snapshot')
            print(f'Next matching check in {math.ceil(delay)}s.', file=sys.stderr)
            time.sleep(delay)
        self.check()
        if saved:
            # A failed/partial check, crash, or uncertain write must never leave
            # the prior sequence available to skip that observation on restart.
            self.polls = None
            self.save()
        reading = self.observe(api)
        _, records, current = reading
        wall, mono = self.last_clock
        poll = dict(target=_digest(current.encode()), listing=_exact_list(records),
                    interval=args.interval, required=args.stable_polls, verify=self.verify_on_poll,
                    retries=args.retry_reads or 0, wall=round(wall * 1e6), mono=round(mono * 1e6))
        previous = None
        if saved and delay is not None:
            gap = self.poll_delay(args, saved)
            _require(gap is None or gap == 0, 'clock_changed')
            if gap is not None:
                _require(saved['listing'] == poll['listing'], 'state_changed')
                if saved['target'] == poll['target']:
                    previous = reading, saved['matches']
                    if not confirmed:
                        # A cancelled review does not spend or advance the saved count.
                        self.polls = saved
                        self.save()
        self.resume_count = previous[1] if previous else 0
        return reading, previous, poll

    def phrases(self, interval):
        ips = ' '.join(self.doc['exclusive_ips'])
        maintain = f"MAINTAIN {self.doc['plan_id']} {self.ids[-1]} {self.remaining} {self.doc['expires_at']} {interval}"
        if self.stable_polls:
            maintain += f' STABLE {self.stable_polls}'
        if self.resume_count is not None:
            maintain += f' RESUME {self.resume_count}'
        return f'IPS {ips}', maintain + (' VERIFY' if self.verify_on_poll else '')

    def confirm(self, args, owned, current):
        ips = ' '.join(self.doc['exclusive_ips'])
        plan = self.doc['plan_id']
        until = self.doc['expires_at']
        count = f'{self.stable_polls} consecutive' if self.stable_polls else 'Two'
        print(f"Webshare plan {plan} · {self.doc['proxy_type']} · USD {self.doc['monthly_price_usd']}/month\n"
              f"Current authorization {owned['id']} ({owned['ip_address']}). Observed {current}.\n"
              f"Up to {self.remaining} moves "
              f"until {until}. {count} readings {args.interval}s apart, then add and remove without prompting.\n"
              f"Verify exclusive control of every address, unused elsewhere, and zero extra cost.\n"
              f"Approved home addresses: {ips}", file=sys.stderr)
        if self.stable_polls:
            print('Switching between approved IPs resets the count and keeps monitoring.', file=sys.stderr)
        if self.resume_count is not None:
            print(f'Keep progress between runs. Reusing {self.resume_count} previous matches. '
                  'This check can complete the series and trigger a move after confirmation.', file=sys.stderr)
        if self.verify_on_poll:
            print('After a lost removal reply, verify next poll using GET only. '
                  'Continue only on an exact match.', file=sys.stderr)
            if args.retry_reads:
                print(f'Up to {args.retry_reads} extra read-only polls per interrupted verification.',
                      file=sys.stderr)
        if args.apply:
            for phrase in self.phrases(args.interval):
                print(f'Type {phrase} to proceed.', file=sys.stderr)
                _require(sys.stdin.readline(256).rstrip('\r\n') == phrase, 'cancelled')
                self.check()

    def enroll(self, records):
        self.check()
        self.unclaimed()
        self.polls = None
        self.records, self.retry_at = _identities(records), 0
        self.save()

    @property
    def required_polls(self):
        return self.stable_polls or 2

    def advance(self, api, reading, previous, progress, *, poll=None):
        _, records, current = reading
        matches = 1
        if previous is not None:
            last, count = previous
            # observe() already checked both IPs against the plan. Only the
            # observed IP may change, even on a return to the authorized IP.
            _require(reading[:2] == last[:2], 'state_changed')
            if current == last[2]:
                matches += count
            else:
                _require(self.stable_polls, 'state_changed')
        if current == records[self.ids[-1]]['ip_address']:
            return None
        if matches < self.required_polls:
            if poll is not None:
                self.check()
                self.polls = dict(poll, matches=matches)
                self.save()
            return reading, matches
        try:
            self.transfer(api, reading, progress)
        except httpx.TransportError:
            # The saved final list can settle a lost DELETE or final GET.
            # Never try to infer the result of a lost POST.
            if not (self.verify_on_poll and self.pending and progress['state'] == 'removal_unconfirmed'):
                raise
        return None

    def before_write(self):
        self.check()

    def transfer(self, api, observation, progress):
        plan, records, current = observation
        old = records[self.ids[-1]]
        _require(self.remaining > 0 and current != old['ip_address']
                 and current in self.doc['exclusive_ips'], 'ip_changed')
        # Give write capability only to this specific, repeatedly observed pair.
        pair = dict(self.doc, schema='webshare-allowlist/1', new_ip=current, owned_authorization=old)
        move = _Webshare(api.wire, api.key, pair)
        move.deadline = api.deadline
        move.check_owned()
        _require(move.state() == (plan, records), 'state_changed')
        self.check()
        marker = self.unclaimed()
        publish_private_file(marker, _encode({'schema': 'webshare-sync-claim/1'}),
                             expected_parent=self.source.parent)
        self.load_claim()
        self.addition = dict(target=_digest(current.encode()), before=_exact_list(records), receipt=None)
        self.save()
        self.before_write()
        self.claim.verify()

        def remember_creation(both):
            # Bind the full 201 record before the first fallible verification GET.
            self.addition['receipt'] = _exact_list(both)
            self.save()

        added, final = _move(move, plan, records, progress, self.arm_removal, retired=self.ids,
                             on_created=remember_creation)
        self.finish(added, final, progress)

    def check_claim(self):
        self.before_write()
        self.claim.verify()

    def arm_removal(self, added, final):
        # Replace the creation checkpoint *before* DELETE. From then on only
        # read-only reconciliation is possible, including after process death.
        self.check_claim()
        self.addition = None
        self.pending = dict(id=added['id'], final=_exact_list(final))
        self.save()
        self.check_claim()

    def inspect_add(self, api):
        reader = _Webshare(api.wire, api.key, self.doc, before_request=self.check_claim)
        reader.deadline = min(reader.deadline, self.deadline)
        plan, records, current = reader.inspect()
        _require(plan == (self.doc['proxy_type'], self.doc['plan_updated_at']), 'plan_changed')
        ips = self.doc['exclusive_ips']
        _require(current in ips and _digest(current.encode()) == self.addition['target'], 'ip_changed')
        old = records.get(self.ids[-1])
        _require(old and old['ip_address'] in ips and old['ip_address'] != current, 'authorization_changed')
        added = next((row for row in records.values() if row['ip_address'] == current), None)
        before = records.copy()
        if added:
            del before[added['id']]
        _require(_exact_list(before) == self.addition['before'] and _identities(before) == self.records
                 and all(row['ip_address'] not in ips for row in before.values() if row != old),
                 'state_changed')
        receipt = self.addition['receipt']
        if receipt:
            _require(added and added['id'] not in self.ids and added['last_used_at'] is None
                     and _exact_list(records) == receipt, 'state_changed')

        self.verify_add(reader, (plan, records, current), old, added)
        # A concurrent dashboard addition could produce precisely the same IP.
        # Without the 201 reply even an exact one-row delta is diagnostic only.
        _require(added, 'add_not_observed')
        return reader, (plan, records, current), old, added

    def verify_add(self, reader, reading, old, added):
        if added:
            reader.check_owned(added)
        reader.check_owned(old)
        _require(reader.inspect() == reading, 'state_changed')
        self.check_claim()

    def recover_add(self, api, progress, apply):
        progress.update(state='add_unconfirmed', remaining=self.remaining)
        reader, reading, old, added = self.inspect_add(api)
        plan, records, current = reading
        if not self.addition['receipt']:
            print(f"Authorization {added['id']} matches the target. Creation cannot be attributed. "
                  "Check the dashboard. No removal allowed.", file=sys.stderr)
            raise _Refused('add_unproven')
        progress['state'] = 'added_no_delete'
        pair = dict(self.doc, schema='webshare-allowlist/1', new_ip=current, owned_authorization=old)
        _review(pair, {i: row for i, row in records.items() if i != added['id']})
        print(f"Already created authorization {added['id']}. Only the old ID will be removed. "
              "Verify both IDs, exclusive ownership and zero additional cost.", file=sys.stderr)
        if not apply:
            progress['state'] = 'preview'
            return
        phrase = f"FINISH {self.doc['plan_id']} {old['id']} {added['id']} {current}"
        print(f'Type {phrase} to proceed.', file=sys.stderr)
        _require(sys.stdin.readline(128).rstrip('\r\n') == phrase, 'cancelled')
        self.verify_add(reader, reading, old, added)
        final = records.copy()
        del final[old['id']]
        move = _Webshare(api.wire, api.key, pair, before_request=self.check_claim)
        move.deadline = reader.deadline
        self.arm_removal(added, final)
        progress['state'] = 'removal_unconfirmed'
        move.remove_owned()
        move.verify_state(plan, final)
        self.check_claim()
        self.finish(added, final, progress)

    def wait_retry(self, interval):
        print(f'Connection interrupted. Restarting read-only verification in {interval}s.', file=sys.stderr)
        time.sleep(interval)

    def switch_prefix(self):
        return f"VERIFY {self.doc['plan_id']} {self.ids[-1]} {self.pending['id']}"

    def select_network(self, confirmation):
        phrase, _, ip = confirmation.rpartition(' ')
        _require(phrase == self.switch_prefix() and ip in self.doc['exclusive_ips'], 'cancelled')
        self.switched_ip = ip

    def confirm_switch(self):
        print("Check the plan and the old and new IDs in Webshare. A match updates local records only. "
              "Access stays at the move destination.\n"
              f"Type {self.switch_prefix()} followed by a space and your current approved home IPv4.", file=sys.stderr)
        self.select_network(sys.stdin.readline(128).rstrip('\r\n'))
        self.check_claim()

    def reconcile(self, api, progress, *, retry_reads=None, interval=None, prompt_switch=False):
        progress.update(state='removal_unconfirmed', remaining=self.remaining)
        # Desktop has already checked the phrase. Only the CLI prompts here.
        if prompt_switch:
            self.confirm_switch()
        limit = retry_reads or 0
        for attempt in range(limit + 1):
            if retry_reads is not None:
                progress['read_attempts'] = progress.get('read_attempts', 0) + 1
            reader = _Webshare(api.wire, api.key, self.doc, before_request=self.check_claim)
            try:
                added, records = self.verify_removal(reader)
                break
            except (httpx.NetworkError, httpx.TimeoutException, httpx.RemoteProtocolError):
                if attempt == limit:
                    raise
                self.check_claim()
                _require(time.monotonic() + interval < self.deadline and time.time() + interval < self.expires,
                         'stale_snapshot')
                self.wait_retry(interval)
                self.check_claim()
        # Local publication is never retried, even if the last read succeeded.
        self.check_claim()
        self.finish(added, records, progress)
        if self.switched_ip is not None:
            progress['authorized_here'] = False
        if self.verify_on_poll:
            progress['reconciled'] = progress.get('reconciled', 0) + 1
        return attempt + 1

    def verify_removal(self, api):
        # This API retains the home schema. Even an accidental write is refused.
        self.check()
        api.deadline = min(api.deadline, self.deadline)
        # Reject drift as soon as it is visible. A later transport failure
        # must not turn a known mismatch into a new verification attempt.
        revision = self.doc['proxy_type'], self.doc['plan_updated_at']
        _require(api.plan_revision() == revision, 'plan_changed')
        records = api.authorization_list()
        added = records.get(self.pending['id'])
        _require(added and added['ip_address'] in self.doc['exclusive_ips'],
                 'authorization_changed')
        _require(len(records) < 100 and self.ids[-1] not in records
                 and all(r['ip_address'] not in self.doc['exclusive_ips'] for i, r in records.items()
                         if i != added['id'])
                 and _exact_list(records) == self.pending['final'], 'state_changed')
        expected_ip = added['ip_address']
        if self.switched_ip is not None:
            _require(self.switched_ip != expected_ip, 'ip_changed')
            expected_ip = self.switched_ip
        _require(api.public_ip() == expected_ip, 'authorization_changed')
        api.check_owned(added)
        _require(api.plan_revision() == revision and api.authorization_list() == records
                 and api.public_ip() == expected_ip, 'state_changed')
        return added, records

    def finish(self, added, final, progress):
        self.check()
        self.ids.append(added['id'])
        self.records = _identities(final)
        self.pending = None
        self.retry_at = 0
        self.save()
        progress.update(state='verified', remaining=self.remaining)


def _maintain(args, progress):
    home = _HomePlan(args.snapshot)
    if args.revoke_ip:
        home.revoke()
        progress['state'] = 'revoked'
        return
    home.verify_on_poll = bool(args.verify_on_poll)
    home.stable_polls = args.stable_polls
    if args.resume_polls:
        home.resume_count = 0
    home.load(reconcile=args.reconcile_ip, inspect_pending=home.verify_on_poll, recover_add=args.recover_add_ip)
    if home.retry_at > time.time():
        progress['wait_seconds'] = math.ceil(home.retry_at - time.time())
        raise _Refused('rate_limited')
    if args.resume_polls:
        home.poll_delay(args, home.polls)
    key = _key()
    with httpx.HTTPTransport(trust_env=False, retries=0) as wire:
        api = _Webshare(wire, key, home.doc)
        try:
            if args.reconcile_ip:
                return home.reconcile(api, progress, retry_reads=args.retry_reads, interval=args.interval,
                                      prompt_switch=args.after_switch)
            if args.recover_add_ip:
                return home.recover_add(api, progress, args.apply)
            previous = None
            checks = 0
            confirmed = False
            while True:
                if home.pending:
                    # On restart, settling the prior move grants no authority for a new one.
                    retries = args.retry_reads
                    if retries and args.checks is not None:
                        retries = min(retries, args.checks - checks - 1)
                    attempts = home.reconcile(api, progress, retry_reads=retries, interval=args.interval)
                    checks += attempts - 1  # The first attempt is the current poll.
                    print(f"Move verified. Moves left: {home.remaining}.", file=sys.stderr)
                else:
                    poll = None
                    if args.resume_polls:
                        reading, previous, poll = home.observe_polls(api, args, confirmed)
                    else:
                        reading = home.observe(api)
                    _, records, current = reading
                    if not confirmed:
                        home.confirm(args, records[home.ids[-1]], current)
                        if not args.apply:
                            progress['state'] = 'preview'
                            return
                        if args.resume_polls:
                            _require(time.monotonic() < api.deadline, 'review_expired')
                        home.enroll(records)
                        confirmed = True
                        progress.update(state='monitoring', remaining=home.remaining)
                    previous = home.advance(api, reading, previous, progress, poll=poll)
                checks += 1
                if not home.remaining or checks == args.checks:
                    _require(not home.pending, 'unavailable')
                    if previous is not None:
                        progress['state'] = 'pending'
                        if home.stable_polls:
                            progress.update(matches=previous[1], required=home.stable_polls)
                    return
                if home.pending:
                    print('Removal unconfirmed. Next poll will only verify the move.', file=sys.stderr)
                home.check()
                if not confirmed:
                    print(f'Next review in {args.interval}s. New moves need both confirmations.', file=sys.stderr)
                time.sleep(min(args.interval, home.deadline - time.monotonic()))
        except _RateLimited as exc:
            if (args.apply or args.reconcile_ip or args.recover_add_ip) and home.state.previous is not None:
                home.retry_at = math.ceil(time.time() + exc.delay)
                home.save()
            raise


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Refused('invalid_arguments')


def _parser():
    parser = _Parser(prog='python -m proxy_workbench provider-allowlist', description=__doc__, allow_abbrev=False)
    parser.add_argument('--snapshot', required=True, action='append', metavar='FILE',
                        help='private owner-approved JSON snapshot')
    parser.add_argument('--apply', action='count', default=0,
                        help='ask for explicit confirmation after the read-only preview')
    parser.add_argument('--watch-ip', action='store_true', help='poll read-only with a webshare-watch/1 snapshot')
    parser.add_argument('--sync-ip', action='count', default=0,
                        help='with --apply, schedule one confirmed move to the exact approved IPv4')
    parser.add_argument('--maintain-ip', action='count', default=0,
                        help='preview or, with --apply, follow an expiring webshare-home/1 plan')
    parser.add_argument('--stable-polls', action='append', type=int, metavar='N',
                        help='with --maintain-ip, require 3–10 matching polls and reset on approved IP switches')
    parser.add_argument('--resume-polls', action='count', default=0,
                        help='with --maintain-ip --apply --stable-polls, save and resume matching checks')
    parser.add_argument('--verify-on-poll', action='count', default=0,
                        help='with --maintain-ip --apply, verify saved removals by GET on restart or next poll')
    parser.add_argument('--reconcile-ip', action='count', default=0,
                        help='verify a pending home removal using GET only and update the local move count')
    parser.add_argument('--after-switch', action='count', default=0,
                        help='with --reconcile-ip, manually verify from a different approved home IPv4')
    parser.add_argument('--retry-reads', action='append', type=int, metavar='N',
                        help='with --reconcile-ip or --verify-on-poll, allow 1–9 extra removal checks after a disconnect')
    parser.add_argument('--recover-add-ip', action='count', default=0,
                        help='inspect an interrupted home addition, or with --apply finish a proven creation')
    parser.add_argument('--revoke-ip', action='count', default=0,
                        help='locally stop and revoke the specified home plan')
    parser.add_argument('--interval', action='append', type=int, metavar='SECONDS',
                        help='watch, maintain or retry reads 60–86400 (default 300), sync 60–300 (default 60)')
    parser.add_argument('--checks', action='append', type=int, metavar='N',
                        help='limit watch or maintenance polls, sync checks 2–10 (default 3)')
    parser.add_argument('--draft', action='append', metavar='FILE', help='keep an unapproved private draft')
    parser.add_argument('--watch-state', action='append', metavar='FILE',
                        help='start or resume this watch using a private local checkpoint')
    return parser


def main(argv=None):
    progress = {'state': 'no_write'}
    try:
        args = _parser().parse_args(argv)
        _require(len(args.snapshot) == 1 and args.sync_ip <= args.apply <= 1, 'invalid_arguments')
        _require(args.verify_on_poll <= args.maintain_ip and args.verify_on_poll <= args.apply,
                 'invalid_arguments')
        _require(args.after_switch <= args.reconcile_ip, 'invalid_arguments')
        args.snapshot = args.snapshot[0]
        for name in ('interval', 'checks', 'stable_polls', 'retry_reads'):
            values = getattr(args, name)
            if values is not None:
                _require(len(values) == 1, 'invalid_arguments')
                setattr(args, name, values[0])
        if args.stable_polls is not None:
            _require(args.maintain_ip and 3 <= args.stable_polls <= 10, 'invalid_arguments')
        if args.resume_polls:
            _require(args.resume_polls == 1 and args.apply and args.stable_polls, 'invalid_arguments')
        if args.retry_reads is not None:
            _require((args.reconcile_ip or args.verify_on_poll) and 1 <= args.retry_reads <= 9,
                     'invalid_arguments')
        for name in ('draft', 'watch_state'):
            values = getattr(args, name)
            if values is not None:
                _require(len(values) == 1 and values[0] and args.watch_ip, 'invalid_arguments')
                setattr(args, name, values[0])
        home_modes = args.maintain_ip + args.revoke_ip + args.reconcile_ip + args.recover_add_ip
        if home_modes:
            _require(home_modes == 1 and not args.watch_ip and not args.sync_ip
                     and (args.maintain_ip or args.recover_add_ip or not args.apply)
                     and (args.maintain_ip and args.apply
                          or args.checks is None and (args.interval is None or args.retry_reads)),
                     'invalid_arguments')
            args.interval = 300 if args.interval is None else args.interval
            _require(60 <= args.interval <= 86400 and (args.checks is None or args.checks > 0),
                     'invalid_arguments')
            if args.revoke_ip:
                _maintain(args, progress)
            else:
                with _watch_lock(args.snapshot):
                    _maintain(args, progress)
            print(json.dumps(progress, sort_keys=True))
            return 0
        if args.watch_ip:
            args.interval = 300 if args.interval is None else args.interval
            _require(not args.apply and 60 <= args.interval <= 86400
                     and (args.checks is None or args.checks > 0), 'invalid_arguments')
            try:
                return _watch(args)
            except KeyboardInterrupt:
                return 130
        if args.sync_ip:
            args.interval = 60 if args.interval is None else args.interval
            args.checks = 3 if args.checks is None else args.checks
            _require(60 <= args.interval <= 300 and 2 <= args.checks <= 10
                     and (args.checks - 1) * args.interval < _MAX_AGE, 'invalid_arguments')
        else:
            _require(args.interval is None and args.checks is None, 'invalid_arguments')
        if args.apply:
            with _watch_lock(args.snapshot):
                _run(args, progress)
        else:
            _run(args, progress)
    except _RateLimited as exc:
        progress['error'] = str(exc)
        if args.sync_ip or args.maintain_ip or args.reconcile_ip or args.recover_add_ip:
            progress['wait_seconds'] = exc.delay
    except _Refused as exc:
        progress['error'] = str(exc)
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        progress['error'] = 'cancelled'
    except (httpx.HTTPError, httpx.StreamError, OSError, ValueError, RuntimeError, ArithmeticError):
        progress['error'] = 'unavailable'
    print(json.dumps(progress, sort_keys=True))
    uncertain = progress['state'] in ('add_unconfirmed', 'added_no_delete', 'removal_unconfirmed')
    return 0 if 'error' not in progress else (3 if uncertain else 2)


if __name__ == '__main__':
    raise SystemExit(main())
