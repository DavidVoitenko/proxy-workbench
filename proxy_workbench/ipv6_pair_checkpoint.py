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
        checkpoint = _Checkpoint(path, args.confirm_owned, entries, resume=args.resume is not None)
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


class _Checkpoint:
    def __init__(self, path, targets, entries, *, resume):
        self.path = path
        self.resume = resume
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
                if [r['line'] for r in self.rows] != list(range(1, self.size + 1)):
                    raise ValueError
                now = time.time()
                valid = now - family._MAX_GAP <= self.started <= now and all(
                    side['result'] == 'missing' or self.started <= side['checked_at'] <= now
                    for row in self.rows for side in (row['echo'], row['ipv6']))
            except (InvalidTag, KeyError, TypeError, ValueError, RecursionError):
                raise ReferenceError('checkpoint_changed') from None
            if not valid:
                raise ReferenceError('checkpoint_expired')
        self.remaining = _remaining(self.rows)
        return self.rows

    def save(self):
        nonce = secrets.token_bytes(file_vault.NONCE)
        raw = json.dumps(dict(started=self.started, retry_at=self.retry_at, rows=self.rows)).encode()
        sealed = self.cipher.encrypt(nonce, raw, self.salt)
        ssh_port_saved.write_private(self.path, dict(salt=self.salt.hex(), nonce=nonce.hex(), sealed=sealed.hex()))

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
        self.verify_network()
        report['limits']['requests'] = self.remaining
        report['progress'] = dict(started=self.started, reused=len(self.rows) * 2 - self.remaining,
                                  remaining=_remaining(self.rows), retry_at=self.retry_at)

    async def measure(self, rows, store, jobs, configs, rules, columns):
        limiter = pair._PairRun(configs, jobs)
        limiter.on_delay = self.delay
        if self.remaining and self.retry_at and self.retry_at > time.time():
            return 'retry_after'
        self.retry_at = None
        try:
            async with asyncio.timeout(pair.DEADLINE):
                for row, (endpoint, access) in zip(rows, jobs):
                    if not any(_pending(row[k]) for k in columns):
                        continue
                    if not self.current():
                        return 'network_changed'
                    try:
                        if rules.match(endpoint.canonical):
                            return 'local_denied'
                        async with asyncio.timeout(configs[0]['connect_timeout']):
                            address = await personal_check.resolve_address(endpoint)
                        if address in {c['targets'][0]['ipv6_pin']['address'] for c in configs}:
                            return 'local_denied'
                    except ValueError:
                        return 'local_denied'
                    except OSError:
                        return 'proxy_unavailable'
                    # Never pass credentials to a different DNS answer on resume.
                    resolved = _digest(address)
                    if row.setdefault('_address', resolved) != resolved:
                        self.changed = True
                        return 'network_changed'
                    for key, config in zip(columns, configs):
                        if not _pending(row[key]):
                            continue
                        if not self.current():
                            return 'network_changed'
                        if not 0 <= time.time() - self.started <= family._MAX_GAP:
                            return 'checkpoint_expired'
                        await self.side(row, key, store, endpoint, access, config, limiter, rules, address)
                        if self.changed:
                            return 'network_changed'
                        if limiter.backoff:
                            return limiter.backoff['stop_reason']
        except TimeoutError:
            return 'deadline'
        return None

    async def side(self, row, key, store, endpoint, access, config, limiter, rules, address):
        # Stage one side until the actual local and peer socket addresses agree.
        # The CLI's concurrent mode uses the same observer for two in-flight GETs.
        staged = {'echo': None}
        with personal_check_ipv6.PairNetwork(None) as network:
            try:
                await asyncio.create_task(pair._check(staged, key, store, endpoint, access, config, limiter,
                                                      rules, address=address))
            finally:
                proof = network.proof(1)
                self.changed |= network.changed
                if self.current() and staged.get(key):
                    if proof:
                        path = _digest(network.path)
                        self.changed |= row.setdefault('_path', path) != path
                    elif not _pending(staged[key]):
                        row['_unverified'] = True
                    if not self.changed:
                        row[key] = staged[key]
                        self.save()
