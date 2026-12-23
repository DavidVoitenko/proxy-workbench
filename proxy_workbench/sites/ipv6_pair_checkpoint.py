"""Durable, opt-in progress for the private site + echo CLI."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
import re
import secrets
import stat
import time

from cryptography.exceptions import InvalidTag

from proxy_workbench.base import file_vault, local_network, maintenance
from . import ipv6_pair as pair
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.proxies.own import (
    check_ipv6 as personal_check_ipv6, history as personal_history, history_family as family,
)
from proxy_workbench.vpn.ssh import port_saved as ssh_port_saved
from .reference_store import ReferenceError
from proxy_workbench.vpn.exits import VpnError


_SIDES = ('echo', 'ipv6')
_HEAD = 'ipv6-site.latest.json'


def _digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def _pending(side):
    return side['result'] == 'missing' or side.get('status') == 'interrupted'


def _remaining(rows):
    return sum(_pending(row[key]) for row in rows for key in _SIDES)


def _ordered(row):
    echo, site = row['echo'], row['ipv6']
    if 'missing' in (echo['result'], site['result']):
        return True
    # Only a sealed echo recheck may follow a retained site observation.
    if row.get('_echo_after_site'):
        return echo['checked_at'] >= site['checked_at']
    return echo['checked_at'] <= site['checked_at']


def _unverified(row):
    # Older checkpoints only recorded a whole-line flag. Never infer which
    # connection it referred to from the other side's HTTP status.
    sides = row.get('_unverified')
    if sides is True:
        return {key for key in _SIDES if not _pending(row[key])}
    return set(sides or ())


def execute(args, data, entries, configs, rules):
    name = args.checkpoint if args.resume is None else args.resume
    with locked(data, name) as path:
        checkpoint = _Checkpoint(path, args.confirm_owned, entries, resume=args.resume is not None,
                                 workers=args.workers, recheck=args.recheck,
                                 confirm_unconfirmed=args.confirm_unconfirmed)
        if args.preview_recheck:
            checkpoint.load()
            offers = checkpoint.offers((entry.endpoint for entry in entries), rules)
            return dict(started=checkpoint.started, retry_at=checkpoint.retry_at, rows=list(offers.values()))
        report = pair._execute(entries, configs, rules, _SIDES, checkpoint=checkpoint)
        checkpoint.finish(report)
        return report


def locked(data, name, *, existing=False):
    """Serialize resume and offline selection against the same checkpoint."""
    if not ssh_port_saved.NAME.fullmatch(name):
        raise ReferenceError('invalid_checkpoint_name')
    return _locked_path(data / f'ipv6-site-{name}.json', existing=existing)


@contextmanager
def _locked_path(path, *, existing=False):
    data = path.parent
    lock = path.with_suffix('.lock')
    if data.is_symlink():
        raise ReferenceError('unsafe_storage')
    with ExitStack() as stack:
        try:
            info = lock.lstat()
        except FileNotFoundError:
            if existing:
                raise ReferenceError('not_consecutive' if path.name == _HEAD else 'checkpoint_missing') from None
        else:
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or existing and os.name == 'nt' and info.st_size == 0
                    or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or os.name != 'nt' and info.st_uid != os.getuid()):
                raise ReferenceError('unsafe_storage')
        try:
            stack.enter_context(maintenance.exclusive_lock(lock))
        except (RuntimeError, OSError):
            raise ReferenceError('checkpoint_busy') from None
        try:
            yield path
        except VpnError:
            raise ReferenceError('checkpoint_storage') from None


@contextmanager
def locked_export(data, name, previous, *, existing=False):
    """Keep both files and the order of starts stable through publication."""
    with ExitStack() as stack:
        paths = [stack.enter_context(locked(data, name, existing=existing))]
        if previous is not None:
            paths.append(stack.enter_context(locked(data, previous, existing=existing)))
            stack.enter_context(_locked_path(data / _HEAD, existing=existing))
        yield paths


def _latest(data):
    marker = ssh_port_saved.read_private(data / _HEAD)
    if marker is None:
        return None
    if (marker.keys() != {'latest'} or not isinstance(marker['latest'], str)
            or not re.fullmatch('[a-f0-9]{32}', marker['latest'])):
        raise ReferenceError('checkpoint_storage')
    return marker['latest']


def inspect_saved(paths, targets, entries):
    """Authenticate the original selection without entering the measurement loop."""
    snapshots = []
    for path in paths:
        checkpoint = _Checkpoint(path, targets, entries, resume=True)
        checkpoint.load(paired_review=len(paths) == 2)
        snapshots.append(checkpoint)

    now = time.time()
    if len(snapshots) == 2:
        current, previous = snapshots
        if previous.routes != current.routes:
            raise ReferenceError('network_changed')
        if not previous.started < current.started:
            raise ReferenceError('checkpoint_order')
        if (not previous.run or current.previous != previous.run or not current.run
                or current.run != _latest(current.path.parent)):
            raise ReferenceError('not_consecutive')
        for row, prior in zip(current.rows, previous.rows, strict=True):
            issues = row['pair_issues'] = []
            if any(prior[k]['result'] != 'missing' and prior[k]['checked_at'] >= current.started for k in _SIDES):
                issues.append('runs_overlap')
            for tag, issue in (('_address', 'proxy_address_changed'), ('_path', 'connection_path_changed')):
                if prior.get(tag) and row.get(tag) and prior[tag] != row[tag]:
                    issues.append(issue)
            if previous.pause_until is not None and previous.pause_until > current.started:
                issues.append('previous_retry_after')
            if current.pause_until is not None and current.pause_until > now:
                issues.append('retry_after')

    for checkpoint in snapshots:
        for row in checkpoint.rows:
            row['inconsistent_times'] = not _ordered(row)
            if len(snapshots) == 2:
                if not (row.get('_address') and row.get('_path')):
                    row['_unverified'] = True
                # Preserve side-specific evidence before verify_network reduces it
                # to the stricter whole-line decision used by export.
                row['unverified_sides'] = _unverified(row)
        checkpoint.verify_network()
        if checkpoint.changed:
            raise ReferenceError('network_changed')
        checkpoint.matches, _ = family.site_matches(checkpoint.rows, 'line', checkpoint.started, now)
        if not now - family._MAX_GAP <= checkpoint.started <= now:
            raise ReferenceError('checkpoint_expired')
        for row in checkpoint.rows:
            if row['fresh']:
                continue
            if len(snapshots) == 1:
                raise ReferenceError('checkpoint_expired')
            row['invalid_times'] = [name + '_invalid_time' for key, name in (('echo', 'echo'), ('ipv6', 'site'))
                                    if row[key]['result'] != 'missing'
                                    and not checkpoint.started <= row[key]['checked_at'] <= now]
    return snapshots


class _CheckpointRun(pair._PairRun):
    """One admission clock and stop signal across every selected line."""

    def __init__(self, configs, jobs, checkpoint):
        super().__init__(configs, jobs)
        self.checkpoint = checkpoint
        self.on_delay = checkpoint.delay
        self.slots = {}
        self.refusals = {}
        if checkpoint.last_start is not None:
            self.next = time.perf_counter() + max(0, checkpoint.last_start + self.interval - time.time())

    def stop(self, reason):
        if not self.backoff:
            self.backoff = dict(stop_reason=reason)
            self.control.pause()
            self.want_reached()

    def ready(self):
        if not self.backoff:
            if not self.checkpoint.current():
                self.stop('network_changed')
            elif not 0 <= time.time() - self.checkpoint.started <= family._MAX_GAP:
                self.stop('checkpoint_expired')
        return not self.backoff

    def defer(self, target, status, headers, *, require_pause=False):
        # A sibling may also be receiving a response. Attribute the status
        # to the actual HTTPS request, never to a waiter or a CONNECT.
        self.refusals[asyncio.current_task()] = status
        return super().defer(target, status, headers, require_pause=require_pause)

    def dispatched(self):
        # Called by both the rate gate and the transport hook. Journal once,
        # after the shared pacing wait, before handing off to the transport.
        task = asyncio.current_task()
        if task not in self.started:
            if not self.ready():
                self.check()
            self.checkpoint.last_start = time.time()
            if self.checkpoint.reserve:
                row, key = self.slots[task]
                self.checkpoint.record(row, key, family.outcome('unconfirmed', self.checkpoint.last_start))
        super().dispatched()


class _Checkpoint:
    def __init__(self, path, targets, entries, *, resume, workers=None, recheck=None, confirm_unconfirmed=False):
        self.path = path
        self.resume = resume
        self.workers = workers
        self.recheck = recheck
        self.confirm_unconfirmed = confirm_unconfirmed
        self.last_start = None
        self.limiter = None
        self.storage_failed = False
        self.size = len(entries)
        self.routes = local_network.route_addresses()
        if not self.routes:
            raise ReferenceError('network_unverified')
        # Never write the input, a plain password digest or a reusable route ID.
        # A fresh salt scopes even two runs of exactly the same selection.
        bindings = [(e.endpoint.canonical, e.username, e.password) for e in entries]
        self.scope = _digest(['ipv6-site/1', str(path.parent.resolve() / path.name), targets, bindings, self.routes])
        self.retry_at = self.pause_until = None
        self.changed = False

    def load(self, rows=None, *, paired_review=False):
        saved = ssh_port_saved.read_private(self.path)
        if not self.resume:
            if saved is not None:
                raise ReferenceError('checkpoint_exists')
            self.workers = self.workers or 1
            self.salt = secrets.token_bytes(file_vault.SALT)
            self.cipher = file_vault._cipher(self.scope, self.salt)
            self.rows = rows
            # Reserve the start before any dispatch, even if the whole queue
            # stops. Only a random run ID leaves the sealed checkpoint.
            with _locked_path(self.path.parent / _HEAD) as marker:
                self.previous = _latest(self.path.parent)
                self.run = secrets.token_hex(16)
                self.started = time.time()
                ssh_port_saved.write_private(marker, dict(latest=self.run))
                self.save()
        else:
            if saved is None:
                raise ReferenceError('checkpoint_missing')
            try:
                if saved.keys() != {'salt', 'nonce', 'sealed'}:
                    raise ValueError
                self.revision = _digest([saved['salt'], saved['nonce'], saved['sealed']])
                self.salt = bytes.fromhex(saved['salt'])
                nonce = bytes.fromhex(saved['nonce'])
                if len(self.salt) != file_vault.SALT or len(nonce) != file_vault.NONCE:
                    raise ValueError
                self.cipher = file_vault._cipher(self.scope, self.salt)
                raw = self.cipher.decrypt(nonce, bytes.fromhex(saved['sealed']), self.salt)
                state = json.loads(raw)
                self.started, self.retry_at, self.rows = state['started'], state['retry_at'], state['rows']
                self.run, self.previous = state.get('run'), state.get('previous')
                self.pause_until = state.get('pause_until') or self.retry_at
                if any(t is not None and not personal_history._number(t) for t in (self.retry_at, self.pause_until)):
                    raise ValueError
                workers = state.get('workers', 1)
                if type(workers) is not int or not 1 <= workers <= 4:
                    raise ValueError
                self.last_start = state.get('last_start')
                if [r['line'] for r in self.rows] != list(range(1, self.size + 1)):
                    raise ValueError
                now = time.time()
                valid = now - family._MAX_GAP <= self.started <= now and all(
                    side['result'] == 'missing' or (personal_history._number(side['checked_at'])
                                                    and (paired_review or self.started <= side['checked_at'] <= now))
                    for row in self.rows for side in (row['echo'], row['ipv6']))
            except (InvalidTag, KeyError, TypeError, ValueError, RecursionError):
                raise ReferenceError('checkpoint_changed') from None
            if self.workers is not None and self.workers != workers:
                raise ReferenceError('checkpoint_workers_changed')
            self.workers = workers
            if not valid:
                raise ReferenceError('checkpoint_expired')
        self.remaining = _remaining(self.rows)
        self.reused = len(self.rows) * 2 - self.remaining
        self.reserve = self.workers > 1 or bool(self.recheck)
        return self.rows

    def offers(self, endpoints, rules):
        if not self.current():
            raise ReferenceError('network_changed')
        offers = {}
        for row, endpoint in zip(self.rows, endpoints, strict=True):
            if not _ordered(row) or rules.match(endpoint.canonical):
                continue
            for key in _SIDES:
                side = row[key]
                if side['result'] == 'missing':
                    continue
                status = side['status']
                if side['result'] == status == 'passed':
                    if key == 'echo' and side.get('exit_family') not in (4, 6):
                        status = 'exit_unknown'
                    elif key in _unverified(row) or not row.get('_path'):
                        status = 'network_unverified'
                    else:
                        continue
                token = _digest(['ipv6-site-recheck/1', self.revision, row['line'], key])[:32]
                offers[token] = dict(token=token, line=row['line'], side='site' if key == 'ipv6' else key,
                                     status=status)
        return offers

    def plan(self, jobs, rules):
        if not self.recheck:
            return {(row['line'], key) for row in self.rows for key in _SIDES if _pending(row[key])}
        offers = self.offers((endpoint for endpoint, _ in jobs), rules)
        if not offers.keys() >= set(self.recheck):
            raise ReferenceError('selection_changed')
        selected = [offers[token] for token in self.recheck]
        if not self.confirm_unconfirmed and any(item['status'] == 'unconfirmed' for item in selected):
            raise ReferenceError('confirmation_required')
        return {(item['line'], 'ipv6' if item['side'] == 'site' else 'echo') for item in selected}

    def record(self, row, key, side, *, proof=None):
        unverified = _unverified(row)
        unverified.discard(key)
        if not proof and not _pending(side) and side['status'] != 'unconfirmed':
            unverified.add(key)
        row['_unverified'] = sorted(unverified)
        row['_echo_after_site'] = key == 'echo' and row['ipv6']['result'] != 'missing'
        row[key] = side
        self.save()

    def save(self):
        nonce = secrets.token_bytes(file_vault.NONCE)
        raw = json.dumps(dict(run=self.run, previous=self.previous, started=self.started,
                              retry_at=self.retry_at, pause_until=self.pause_until, rows=self.rows,
                              workers=self.workers, last_start=self.last_start)).encode()
        sealed = self.cipher.encrypt(nonce, raw, self.salt)
        try:
            ssh_port_saved.write_private(self.path, dict(salt=self.salt.hex(), nonce=nonce.hex(), sealed=sealed.hex()))
        except VpnError:
            # A failure in an HTTP hook may be caught by the transport.
            # Close the gate immediately and surface it at the CLI boundary.
            self.storage_failed = True
            if self.limiter:
                self.limiter.stop('checkpoint_storage')
            raise

    def delay(self, when):
        self.retry_at = when
        # A later resume clears retry_at, but cannot legitimize an early second start.
        self.pause_until = max(self.pause_until or 0, when)
        self.save()

    def current(self):
        self.changed |= self.routes != local_network.route_addresses()
        return not self.changed

    def verify_network(self):
        same = self.current()
        for row in self.rows:
            row.pop('_echo_after_site', None)
            row.pop('_address', None)
            path = row.pop('_path', None)
            verified = not row.pop('_unverified', False) and path is not None
            row['network'] = 'changed' if not same else 'same' if verified else 'unverified'

    def finish(self, report):
        if self.storage_failed:
            raise ReferenceError('checkpoint_storage')
        self.verify_network()
        report['limits']['workers'] = self.workers
        report['limits']['requests'] = self.remaining
        report['progress'] = dict(started=self.started, reused=self.reused,
                                  remaining=_remaining(self.rows), retry_at=self.retry_at)
        unconfirmed = sum(row[key].get('status') == 'unconfirmed' for row in self.rows for key in _SIDES)
        if self.reserve or unconfirmed:
            report['progress']['unconfirmed'] = unconfirmed

    async def measure(self, rows, store, jobs, configs, rules, columns):
        plan = self.plan(jobs, rules)
        self.remaining = len(plan)
        if self.recheck:
            self.reused -= sum(not _pending(rows[line - 1][key]) for line, key in plan)
        if self.remaining and self.retry_at and self.retry_at > time.time():
            return 'retry_after'
        self.retry_at = None
        self.limiter = limiter = _CheckpointRun(configs, jobs, self)
        pins = {c['targets'][0]['ipv6_pin']['address'] for c in configs}
        # Workers claim a whole row synchronously. Only the event loop mutates
        # the rows and writes the sealed snapshot under the existing file lock.
        pending = ((row, job) for row, job in zip(rows, jobs) if any((row['line'], k) in plan for k in columns))

        async def worker():
            for row, (endpoint, access) in pending:
                if not limiter.ready():
                    return
                try:
                    if rules.match(endpoint.canonical):
                        return limiter.stop('local_denied')
                    async with asyncio.timeout(configs[0]['connect_timeout']):
                        address = await personal_check.resolve_address(endpoint)
                    if address in pins:
                        return limiter.stop('local_denied')
                except ValueError:
                    return limiter.stop('local_denied')
                except OSError:
                    return limiter.stop('proxy_unavailable')
                # Never pass credentials to a different DNS answer on resume.
                resolved = _digest(address)
                if row.setdefault('_address', resolved) != resolved:
                    self.changed = True
                    return limiter.stop('network_changed')
                for key, config in zip(columns, configs):
                    if (row['line'], key) not in plan:
                        continue
                    if not limiter.ready():
                        return
                    await self.side(row, key, store, endpoint, access, config, limiter, rules, address)
                    if self.changed:
                        return limiter.stop('network_changed')
                    if limiter.backoff:
                        return

        try:
            async with asyncio.timeout(pair.DEADLINE):
                workers = [asyncio.create_task(worker()) for _ in range(min(self.workers, len(rows)))]
                try:
                    await asyncio.gather(*workers)
                finally:
                    for task in workers:
                        task.cancel()
                    await asyncio.gather(*workers, return_exceptions=True)
        except TimeoutError:
            return 'deadline'
        finally:
            self.limiter = None
        return limiter.backoff.get('stop_reason')

    async def side(self, row, key, store, endpoint, access, config, limiter, rules, address):
        # Scope the socket observer and admission record to this one side.
        staged = {'echo': None}
        task = asyncio.current_task()
        limiter.started.discard(task)
        limiter.refusals.pop(task, None)
        limiter.slots[task] = row, key
        with personal_check_ipv6.PairNetwork(None) as network:
            try:
                await pair._check(staged, key, store, endpoint, access, config, limiter, rules, address=address)
            finally:
                proof = network.proof(1)
                self.changed |= network.changed
                if self.recheck and staged.get(key) and task not in limiter.started:
                    # A denied resolved address must not erase a reservation
                    # and make a possible duplicate eligible without consent.
                    reason = 'local_denied' if staged[key]['status'] == 'local_denied' else 'proxy_unavailable'
                    limiter.stop(reason)
                elif self.current() and staged.get(key):
                    if proof:
                        path = _digest(network.path)
                        self.changed |= row.setdefault('_path', path) != path
                    # A lost recheck reply is uncertain even with one worker.
                    if not self.changed and not (self.reserve and _pending(staged[key])):
                        if task in limiter.refusals:
                            staged[key]['http_status'] = limiter.refusals[task]
                        self.record(row, key, staged[key], proof=proof)
