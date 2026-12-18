"""Durable, opt-in progress for the private site + echo CLI."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
import secrets
import stat
import time

from cryptography.exceptions import InvalidTag

from . import file_vault, ipv6_pair as pair, local_network, maintenance, personal_check
from . import personal_check_ipv6, personal_history_family as family, ssh_port_saved
from .reference_store import ReferenceError
from .vpn_exits import VpnError


_SIDES = ('echo', 'ipv6')


def _digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def _pending(side):
    return side['result'] == 'missing' or side.get('status') == 'interrupted'


def _remaining(rows):
    return sum(_pending(row[key]) for row in rows for key in _SIDES)


def execute(args, data, entries, configs, rules):
    name = args.checkpoint if args.resume is None else args.resume
    with locked(data, name) as path:
        checkpoint = _Checkpoint(path, args.confirm_owned, entries, resume=args.resume is not None,
                                 workers=args.workers)
        report = pair._execute(entries, configs, rules, _SIDES, checkpoint=checkpoint)
        checkpoint.finish(report)
        return report


@contextmanager
def locked(data, name):
    """Serialize resume and offline selection against the same checkpoint."""
    if not ssh_port_saved.NAME.fullmatch(name):
        raise ReferenceError('invalid_checkpoint_name')
    path = data / f'ipv6-site-{name}.json'
    lock = path.with_suffix('.lock')
    if data.is_symlink():
        raise ReferenceError('unsafe_storage')
    with ExitStack() as stack:
        try:
            info = lock.lstat()
        except FileNotFoundError:
            pass
        else:
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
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


def inspect_saved(path, targets, entries):
    """Authenticate the original selection without entering the measurement loop."""
    checkpoint = _Checkpoint(path, targets, entries, resume=True)
    rows = checkpoint.load()
    checkpoint.verify_network()
    if checkpoint.changed:
        raise ReferenceError('network_changed')
    matches, _ = family.site_matches(rows, 'line', checkpoint.started, time.time())
    if not all(row['fresh'] for row in rows):
        raise ReferenceError('checkpoint_expired')
    return checkpoint.revision, checkpoint.started, rows, matches['both_ipv6']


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
            if self.checkpoint.workers > 1:
                row, key = self.slots[task]
                self.checkpoint.last_start = time.time()
                row[key] = family.outcome('unconfirmed', self.checkpoint.last_start)
                self.checkpoint.save()
        super().dispatched()


class _Checkpoint:
    def __init__(self, path, targets, entries, *, resume, workers=None):
        self.path = path
        self.resume = resume
        self.workers = workers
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
        self.retry_at = None
        self.changed = False

    def load(self, rows=None):
        saved = ssh_port_saved.read_private(self.path)
        if not self.resume:
            if saved is not None:
                raise ReferenceError('checkpoint_exists')
            self.workers = self.workers or 1
            self.salt = secrets.token_bytes(file_vault.SALT)
            self.cipher = file_vault._cipher(self.scope, self.salt)
            self.started = time.time()
            self.rows = rows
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
                workers = state.get('workers', 1)
                if type(workers) is not int or not 1 <= workers <= 4:
                    raise ValueError
                self.last_start = state.get('last_start')
                if [r['line'] for r in self.rows] != list(range(1, self.size + 1)):
                    raise ValueError
                now = time.time()
                valid = now - family._MAX_GAP <= self.started <= now and all(
                    side['result'] == 'missing' or self.started <= side['checked_at'] <= now
                    for row in self.rows for side in (row['echo'], row['ipv6']))
            except (InvalidTag, KeyError, TypeError, ValueError, RecursionError):
                raise ReferenceError('checkpoint_changed') from None
            if self.workers is not None and self.workers != workers:
                raise ReferenceError('checkpoint_workers_changed')
            self.workers = workers
            if not valid:
                raise ReferenceError('checkpoint_expired')
        self.remaining = _remaining(self.rows)
        return self.rows

    def save(self):
        nonce = secrets.token_bytes(file_vault.NONCE)
        raw = json.dumps(dict(started=self.started, retry_at=self.retry_at, rows=self.rows,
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
        self.save()

    def current(self):
        self.changed |= self.routes != local_network.route_addresses()
        return not self.changed

    def verify_network(self):
        same = self.current()
        for row in self.rows:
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
        report['progress'] = dict(started=self.started, reused=len(self.rows) * 2 - self.remaining,
                                  remaining=_remaining(self.rows), retry_at=self.retry_at)
        if self.workers > 1:
            report['progress']['unconfirmed'] = sum(row[key].get('status') == 'unconfirmed'
                                                     for row in self.rows for key in _SIDES)

    async def measure(self, rows, store, jobs, configs, rules, columns):
        if self.remaining and self.retry_at and self.retry_at > time.time():
            return 'retry_after'
        self.retry_at = None
        self.limiter = limiter = _CheckpointRun(configs, jobs, self)
        pins = {c['targets'][0]['ipv6_pin']['address'] for c in configs}
        # Workers claim a whole row synchronously. Only the event loop mutates
        # the rows and writes the sealed snapshot under the existing file lock.
        pending = ((row, job) for row, job in zip(rows, jobs) if any(_pending(row[k]) for k in columns))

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
                    if not _pending(row[key]):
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
                if self.current() and staged.get(key):
                    if proof:
                        path = _digest(network.path)
                        self.changed |= row.setdefault('_path', path) != path
                    elif not _pending(staged[key]):
                        row['_unverified'] = True
                    # Keep a parallel reservation if the outcome is uncertain.
                    if not self.changed and not (self.workers > 1 and _pending(staged[key])):
                        if task in limiter.refusals:
                            staged[key]['http_status'] = limiter.refusals[task]
                        row[key] = staged[key]
                        self.save()
