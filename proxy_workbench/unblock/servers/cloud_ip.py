"""Give your own server a new public address after the old one was blocked.

`plan` only reads. `rotate` changes the server, and the old address is deleted
last: after the new one has answered a check from this network. A failure
before that puts the old address back, or keeps a new one when the old one is
gone. The result names every address that is still being billed.

Nothing starts by itself. Each rotation needs a confirmation, and the automatic
mode needs an explicit daily limit.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
import inspect
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import uuid

from proxy_workbench.base.held import BRIEF, patiently
from .cloud_providers import CLOUDS, PREFIX, Address, Cloud, Price, Scheme, Secret, Server
from ..nodes.model import UnblockError, host


DAY = 24 * 60 * 60
PER_DAY = 3
CONFIGURE_TIMEOUT = 120.0
SERVICE = 'proxy-workbench.cloud'
#: Environment variables read for each provider: token, key id, session token.
ENVIRONMENT = {
    'hetzner': (('HCLOUD_TOKEN',),),
    'digitalocean': (('DIGITALOCEAN_TOKEN', 'DIGITALOCEAN_ACCESS_TOKEN'),),
    'vultr': (('VULTR_API_KEY',),),
    'scaleway': (('SCW_SECRET_KEY',),),
    'lightsail': (('AWS_SECRET_ACCESS_KEY',), ('AWS_ACCESS_KEY_ID',), ('AWS_SESSION_TOKEN',)),
}
_PLACE = {'lightsail': ('region', ('AWS_REGION', 'AWS_DEFAULT_REGION')), 'scaleway': ('zone', ('SCW_DEFAULT_ZONE',))}
_SYSTEM_KEYCHAINS = ('keyring.backends.macOS', 'keyring.backends.Windows', 'keyring.backends.SecretService',
                     'keyring.backends.kwallet')


# Access to the account

def _keychain():
    """The system keychain, or None. A plain-text file backend is not accepted."""
    try:
        import keyring
        backend = keyring.get_keyring()
        for candidate in getattr(backend, 'backends', [backend]):
            if type(candidate).__module__ in _SYSTEM_KEYCHAINS and candidate.priority > 0:
                return candidate
    except Exception:       # backends raise their own errors
        return None
    return None


def _known(provider):
    if provider not in CLOUDS:
        raise UnblockError('unknown_provider')
    return provider


def load_secret(provider, environ=None, keychain=None):
    """Access from the environment, else from the system keychain."""
    names, environ = ENVIRONMENT[_known(provider)], os.environ if environ is None else environ
    found = [next((environ[name] for name in row if environ.get(name)), None) for row in names]
    if found[0]:
        return Secret(*found)
    keychain = _keychain() if keychain is None else keychain
    try:
        saved = keychain.get_password(SERVICE, provider) if keychain is not None else None
        values = json.loads(saved) if saved else None
    except Exception:
        raise UnblockError('keychain_unavailable') from None
    if values is None:
        raise UnblockError('token_missing')
    if type(values) is not list or not 1 <= len(values) <= 3:
        raise UnblockError('invalid_token')
    return Secret(*values)


def save_secret(provider, secret, keychain=None):
    """Keep access in the system keychain. Pass a value the person typed into a hidden prompt."""
    secret = secret if isinstance(secret, Secret) else Secret(secret)
    if _known(provider) == 'lightsail' and not secret.key_id:
        raise UnblockError('invalid_token')
    keychain = _keychain() if keychain is None else keychain
    if keychain is None:
        raise UnblockError('keychain_unavailable')
    try:
        keychain.set_password(SERVICE, provider, json.dumps([secret.token, secret.key_id, secret.session]))
    except Exception:
        raise UnblockError('keychain_unavailable') from None


def forget_secret(provider, keychain=None):
    """True when it was there. A locked keychain is an error: the access would stay in it without a word."""
    _known(provider)
    keychain = _keychain() if keychain is None else keychain
    try:
        if keychain.get_password(SERVICE, provider) is None:
            return False
        keychain.delete_password(SERVICE, provider)
    except Exception:
        raise UnblockError('keychain_unavailable') from None
    return True


def connect(provider, *, environ=None, keychain=None, **options):
    """A provider client. The token is never an argument, so it cannot come from a command line."""
    secret, source = load_secret(provider, environ, keychain), os.environ if environ is None else environ
    if provider in _PLACE:
        option, names = _PLACE[provider]
        value = options.get(option) or next((source[name] for name in names if source.get(name)), None)
        options = {key: item for key, item in options.items() if key != option}
        if value:
            options[option] = value
    return CLOUDS[provider](secret, **options)


# Plan

@dataclass(frozen=True)
class Plan:
    """What `rotate` is going to do. Shown to the person before anything is changed."""

    cloud: Cloud = field(repr=False, compare=False)
    server: Server
    old: Address
    scheme: Scheme
    price: Price | None
    keep_old: bool = False
    max_tries: int = 3

    @property
    def stays(self):
        """Why the old address will go on existing and costing money, or None."""
        if self.old.protected:
            return 'protected'
        # An address of another kind keeps its place next to the new one.
        return 'kept' if self.old.managed and (self.keep_old or self.old.kind != self.scheme.kind) else None

    @property
    def retires(self):
        """The old address will be deleted, not only replaced."""
        return self.old.managed and not self.stays

    @property
    def notes(self):
        """Closed codes for the interface."""
        checks = (
            ('server_restarts', self.scheme.power_cycle),
            ('address_needs_os_setup', self.scheme.os_setup),
            ('address_may_need_os_setup', self.scheme.os_maybe),
            ('connections_drop', self.scheme.swap),
            ('old_address_belongs_to_server', self.old.kind == 'fixed'),
            ('old_address_cannot_return', self.old.kind == 'dynamic'),
            ('old_address_protected', self.old.protected),
            ('old_address_stays', self.stays == 'kept'),
            ('price_unknown', self.price is None),
        )
        return tuple(code for code, applies in checks if applies)

    def public(self):
        return dict(provider=self.cloud.name, server=self.server.public(), old=self.old.ip, old_kind=self.old.kind,
                    creates=dict(kind=self.scheme.kind, at_most=self.max_tries, keeps=1),
                    detaches=[self.old.ip] if self.old.managed and (self.scheme.swap or self.retires) else [],
                    deletes=[self.old.ip] if self.retires else [],
                    price=self.price.public() if self.price else None, notes=list(self.notes))


async def plan(provider, server, *, address=None):
    """Read the account and describe the rotation. Nothing is changed.

    `address` names the blocked address. It is required when the server has
    several, because the old one gets deleted.
    """
    server = await provider.server(server)
    old = await provider.current(server, address)
    if not server.running:
        raise UnblockError('server_not_running')
    scheme = provider.scheme(old)
    if provider.slots and not scheme.swap \
            and sum(row.managed or row.protected for row in await provider.attached(server)) >= provider.slots:
        raise UnblockError('address_slot_taken')
    try:
        price = await provider.price(server, scheme.kind)
    except UnblockError:
        price = None            # a missing price is shown, it does not stop the work
    return Plan(provider, server, old, scheme, price)


# Daily limit and the record of unfinished work

class Guard:
    """Counts rotations over the last 24 hours and remembers what an interrupted one left behind.

    With a path the record outlives the process and is shared with other
    processes. `auto=True` allows rotations without a question and therefore
    needs an explicit `per_day`.
    """

    KEPT = 50

    def __init__(self, path=None, *, per_day=None, auto=False, now=time.time):
        if auto and per_day is None:
            raise UnblockError('daily_limit_required')
        per_day = PER_DAY if per_day is None else per_day
        if type(per_day) is not int or not 1 <= per_day <= 100:
            raise UnblockError('invalid_limit')
        self.path = None if path is None else Path(path)
        self.per_day, self.auto, self.now = per_day, bool(auto), now
        self._memory, self._lock = [], threading.Lock()

    def rows(self):
        if self.path is None:
            return self._memory
        try:
            data = json.loads(patiently(lambda: self.path.read_text(encoding='utf-8'), BRIEF))
            rows = data['rotations']
            if data['version'] != 1 or type(rows) is not list or not all(
                    type(row) is dict and type(row['at']) in (int, float) and type(row['done']) is bool
                    and all(type(row[key]) is str for key in ('id', 'provider', 'place', 'server')) for row in rows):
                raise ValueError
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError):
            # Counting from zero would lift the limit, so a damaged record stops the work.
            raise UnblockError('rotation_record_unreadable') from None
        return rows

    def left(self):
        """How many rotations may still start now."""
        since = self.now() - DAY
        return max(0, self.per_day - sum(row['at'] > since for row in self.rows()))

    def unfinished(self):
        return [row for row in self.rows() if not row['done']]

    def forget(self, number):
        """Close a record that `recover` cannot finish, once the person has settled it in the provider's console."""
        with self.hold():
            for row in self.unfinished():
                if row['id'] == number:
                    self.save(dict(row, done=True))

    @contextmanager
    def hold(self):
        """One rotation at a time, across processes when there is a path."""
        if not self._lock.acquire(blocking=False):
            raise UnblockError('rotation_in_progress')
        try:
            with _file_lock(self.path):
                yield
        finally:
            self._lock.release()

    def save(self, record):
        rows, since = [row for row in self.rows() if row['id'] != record['id']] + [record], self.now() - DAY
        old = [row for row in rows if row['done'] and row['at'] <= since]
        dropped = {row['id'] for row in old[:max(0, len(rows) - self.KEPT)]}
        rows = [row for row in rows if row['id'] not in dropped]
        if self.path is None:
            self._memory = rows
            return
        try:
            _write(self.path, json.dumps(dict(version=1, rotations=rows), indent=1).encode())
        except OSError:
            raise UnblockError('rotation_record_unwritable') from None


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)      # created with 0600
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        patiently(lambda: os.replace(name, path), BRIEF)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


@contextmanager
def _file_lock(path):
    if path is None:
        yield
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        stream = os.fdopen(os.open(f'{path}.lock', os.O_RDWR | os.O_CREAT, 0o600), 'r+b')
    except OSError:
        raise UnblockError('rotation_record_unwritable') from None
    with stream:
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise UnblockError('rotation_in_progress') from None
        try:
            yield
        finally:                # closing the file releases the lock, but Windows may take its time
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


#: Used when the caller brings no guard, so the default limit always applies.
SESSION = Guard()


# Rotation

@dataclass(frozen=True)
class Leftover:
    """An address that still exists in the account and may cost money."""

    ip: str
    kind: str
    reason: str             # 'kept', 'protected', 'not_released' or 'maybe_created'
    price: Price | None = None

    def public(self):
        return dict(ip=self.ip, kind=self.kind, reason=self.reason, price=self.price.public() if self.price else None)


@dataclass(frozen=True)
class Result:
    """`active` is the address of the server now, or None when that is not known.

    Compare it with `old` after a failure too: a provider that hands out a
    changing address does not give the same one back.
    """

    ok: bool
    code: str | None
    old: str
    active: str | None
    restored: bool | None   # None: there was nothing to put back, or no provider could give it back
    tried: tuple[str, ...]
    leftovers: tuple[Leftover, ...]
    steps: tuple[dict, ...]

    def public(self):
        return dict(ok=self.ok, code=self.code, old=self.old, active=self.active, restored=self.restored,
                    tried=list(self.tried), leftovers=[row.public() for row in self.leftovers],
                    steps=[dict(row) for row in self.steps])


async def _whole(work):
    """Finish a cloud change even when the caller is cancelled, then pass the cancellation on."""
    task, cancelled = asyncio.ensure_future(work), None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            if task.cancelled():
                break
            cancelled = error
        except Exception:
            break
    if cancelled is not None:
        if not task.cancelled():
            task.exception()        # it has been recorded as a step, the cancellation goes first
        raise cancelled
    return task.result()


async def _ask(function, *values):
    """Call a plain or an async function of the caller without blocking the loop."""
    answer = await asyncio.to_thread(function, *values)
    return await answer if inspect.isawaitable(answer) else answer


def _code(error):
    if isinstance(error, UnblockError):
        return error.code
    return 'cancelled' if isinstance(error, asyncio.CancelledError) else 'internal_error'


class _Rotation:
    def __init__(self, plan, guard, record, *, probe=None, configure=None, precheck=None, settle=None,
                 probe_timeout=30.0, on_step=None):
        self.plan, self.guard, self.record = plan, guard, record
        self.cloud, self.server = plan.cloud, plan.server
        self.probe, self.configure, self.precheck = probe, configure, precheck
        self.settle = plan.scheme.settle if settle is None else settle
        self.probe_timeout, self.on_step = probe_timeout, on_step
        self.created = {}           # addresses made here that may still exist
        self.unclear, self.tried, self.steps = [], [], []
        self.restored, self.gone = None, False

    def note(self, step, ok, ip=None, code=None):
        entry = dict(at=int(time.time()), step=step, ok=ok, address=ip, code=code)
        self.steps.append(entry)
        self.persist()
        if self.on_step is not None:
            try:
                self.on_step(dict(entry))
            except Exception:       # a broken progress view must not stop the return to a working state
                pass

    def persist(self, **values):
        self.record.update(values, created=[asdict(row) for row in self.created.values()], steps=self.steps)
        try:
            self.guard.save(self.record)
        except UnblockError:
            pass                    # the first save has worked, the work itself is more important now

    async def do(self, step, work, address=None):
        """One change in the cloud with its entry in the journal."""
        async def run():
            try:
                value = await work
            except UnblockError as error:
                if error.code == 'allocation_unknown':
                    self.unclear += error.detail or ()
                self.note(step, False, address.ip if address else None, error.code)
                raise
            made = address or value
            if step == 'allocate':
                self.created[made.key] = made
            self.note(step, True, made.ip if made else None)
            return value
        return await _whole(run())

    async def run(self):
        try:
            new = await self.search()
            await self.retire(new)
        except (Exception, asyncio.CancelledError) as error:
            result = await _whole(self.restore(_code(error)))
            if not isinstance(error, UnblockError):
                raise
            return result
        return await _whole(self.finish(new))

    async def search(self):
        """Create addresses until one answers. It returns attached to the server."""
        plan, spare = self.plan, []
        inside = plan.old if plan.scheme.swap and plan.old.managed else None
        for _ in range(plan.max_tries):
            new = await self.do('allocate', self.cloud.allocate(self.server, plan.scheme.kind))
            self.tried.append(new.ip)
            fits = await self.suits(new)
            if fits:
                await self.switch(inside, new)
                inside = new
            # Held until now, otherwise the provider hands out the same address again.
            for row in [row for row in spare if row is not inside]:
                await self.discard(row)
                spare.remove(row)
            if fits and await self.reachable(new):
                return new
            spare.append(new)
        raise UnblockError('no_reachable_address')

    async def suits(self, new):
        """A free address answers nobody, so before the switch only the caller's lists can reject it."""
        if self.precheck is None:
            return True
        try:
            fits = await _ask(self.precheck, new.ip)
        except Exception:
            raise UnblockError('precheck_failed') from None
        self.note('precheck', bool(fits), new.ip, None if fits else 'address_rejected')
        return bool(fits)

    async def switch(self, out, new):
        if self.plan.scheme.power_cycle:
            self.persist(powered=True)
            await self.do('stop', self.cloud.stop(self.server))
        if out is not None:
            await self.do('detach', self.cloud.detach(out), out)
        await self.do('attach', self.cloud.attach(self.server, new), new)
        if self.plan.scheme.power_cycle:
            await self.do('start', self.cloud.start(self.server))
        if self.configure is not None:
            try:
                await asyncio.wait_for(_ask(self.configure, new.ip), CONFIGURE_TIMEOUT)
            except Exception:
                self.note('configure', False, new.ip, 'configure_failed')
                raise UnblockError('configure_failed') from None
            self.note('configure', True, new.ip)

    async def reachable(self, address):
        """Ask the probe until it says yes. A server needs time after the switch.

        None or an exception means the probe itself could not work, for example
        without a connection here. That stops the search: more addresses would
        be paid for and rejected for nothing.
        """
        deadline = time.monotonic() + self.settle
        while True:
            try:
                answer = await asyncio.wait_for(_ask(self.probe, address.ip), self.probe_timeout)
            except TimeoutError:
                answer = False
            except Exception:
                answer = None
            if answer:
                self.note('probe', True, address.ip)
                return True
            if time.monotonic() >= deadline:
                break
            await asyncio.sleep(self.cloud.poll)
        code = 'probe_inconclusive' if answer is None else 'address_unreachable'
        self.note('probe', False, address.ip, code)
        if answer is None:
            raise UnblockError(code)
        return False

    async def retire(self, new):
        """Take the old address off a server that has both, and make sure the new one still answers."""
        if self.plan.scheme.swap or not self.plan.retires:
            return
        try:
            await self.do('detach', self.cloud.detach(self.plan.old), self.plan.old)
        except UnblockError:
            pass                    # no reason to go back to a blocked address: it stays and is reported
        if not await self.reachable(new):
            raise UnblockError('address_lost_after_switch')

    async def discard(self, address):
        """Delete an address made here. A failure only leaves it in the list of leftovers."""
        async def remove():
            now = await self.cloud.find(address)
            if now is not None and now.server == self.server.id:
                await self.cloud.detach(address)
            await self.cloud.release(address)
            self.created.pop(address.key, None)
        try:
            await self.do('release', remove(), address)
        except UnblockError:
            pass

    async def finish(self, new):
        """The new address works. From here on nothing is rolled back."""
        plan, old, leftovers = self.plan, self.plan.old, []
        self.created.pop(new.key, None)
        self.persist(active=new.ip, good=True)
        reason = plan.stays
        if plan.retires:
            try:
                await self.do('release', self.cloud.release(old), old)
            except UnblockError:
                reason = 'not_released'
        if reason:
            leftovers.append(Leftover(old.ip, old.kind, reason, plan.price))
        return self.close(None, new.ip, leftovers)

    async def restore(self, code):
        """Bring the server back to the old address and delete what was made here."""
        for number in range(3):
            try:
                await self.put_back()
                self.restored, self.gone = True, False
                break
            except UnblockError as error:
                self.restored, self.gone = False, error.code == 'old_address_gone'
                await asyncio.sleep(self.cloud.poll * 2 ** number)
        if not self.restored:
            self.restored = (await self.state())[1]
        if not self.restored:
            await self.stand_in()
        if self.restored or self.gone:
            for row in list(self.created.values()):
                await self.discard(row)
        active = (await self.state())[0]
        if self.restored and self.plan.old.kind == 'dynamic' and active != self.plan.old.ip:
            self.restored = None
            return self.close(code, active, [], done=True)
        return self.close(code, active, [], done=bool(self.restored or self.gone))

    async def stand_in(self):
        """The old address cannot return. Its server still needs one of the new ones, and its power."""
        try:
            here = {row.key for row in await self.cloud.attached(self.server)}
            if self.created and not here:
                row = list(self.created.values())[-1]
                await self.do('attach', self.cloud.attach(self.server, row), row)
                here = {row.key}
            if self.gone:           # nothing is left to go back to, so the address in use is not a leftover
                self.created = {key: row for key, row in self.created.items() if key not in here}
        except UnblockError:
            self.gone = False       # not known what serves the server, so nothing gets deleted
        if self.record.get('powered'):
            try:
                await self.do('start', self.cloud.start(self.server))
            except UnblockError:
                pass

    async def state(self):
        """The address of the server now, and whether it runs on the old one."""
        old = self.plan.old.ip
        try:
            server = await self.cloud.server(self.server)
            rows = [row.ip for row in await self.cloud.attached(server)]
        except UnblockError:
            return None, False
        return old if old in rows else next(iter(rows), None), server.running and old in rows

    async def put_back(self):
        """Works from the state in the cloud, because a failed step may have been carried out."""
        plan, old, powered = self.plan, self.plan.old, self.record.get('powered')
        here = {row.key for row in await self.cloud.attached(self.server)}
        if old.managed and old.key not in here:
            now = await self.cloud.find(old)
            if now is None or now.server not in (None, self.server.id):
                raise UnblockError('old_address_gone')      # before the new one is taken off
        if powered:
            await self.do('stop', self.cloud.stop(self.server))
        if old.managed and old.key not in here:
            if plan.scheme.swap:
                for row in list(self.created.values()):
                    if row.key in here:
                        await self.do('detach', self.cloud.detach(row), row)
            await self.do('attach', self.cloud.attach(self.server, old), old)
        if powered:
            await self.do('start', self.cloud.start(self.server))
            self.record['powered'] = False

    def close(self, code, active, leftovers, done=True):
        plan = self.plan
        leftovers += [Leftover(row.ip, row.kind, 'not_released', plan.price) for row in self.created.values()]
        leftovers += [Leftover(ip, plan.scheme.kind, 'maybe_created', plan.price) for ip in self.unclear]
        # A server that can still be restored stays on the list of unfinished work for `recover`.
        self.persist(done=done, ok=code is None, code=code, active=active,
                     leftovers=[row.public() for row in leftovers])
        return Result(code is None, code, plan.old.ip, active, self.restored, tuple(self.tried), tuple(leftovers),
                      tuple(self.steps))


async def rotate(plan, *, confirm, probe, keep_old=False, max_tries=3, guard=None, configure=None, precheck=None,
                 settle=None, probe_timeout=30.0, on_step=None):
    """Replace the address of the planned server and return what happened.

    `confirm(plan)` is asked before every rotation. None is accepted only with
    a guard in automatic mode. `probe(ip)` tells whether the server answers on
    that address from this network: True, False, or None when it cannot tell.
    `configure(ip)` sets the address up inside the server when the plan has the
    note `address_needs_os_setup`. `precheck(ip)` can reject an address before
    the server is touched. Plain and async functions are both fine.

    The provider API has to be reachable without this server: a tunnel through
    it breaks in the middle of the switch.

    A refusal before the first change is an UnblockError. A failure after it
    is a Result with `ok=False`.
    """
    if type(max_tries) is not int or not 1 <= max_tries <= 5:
        raise UnblockError('invalid_limit')
    plan, guard = replace(plan, keep_old=bool(keep_old), max_tries=max_tries), SESSION if guard is None else guard
    if confirm is None and not guard.auto:
        raise UnblockError('confirmation_required')
    with guard.hold():
        if not guard.left():
            raise UnblockError('daily_limit_reached')
        if any((row['provider'], row['place'], row['server']) == (plan.cloud.name, plan.cloud.place, plan.server.id)
               for row in guard.unfinished()):
            raise UnblockError('rotation_unfinished')
        if confirm is not None and await _ask(confirm, plan) is not True:
            raise UnblockError('rotation_declined')
        server = await plan.cloud.server(plan.server)
        if plan.old not in await plan.cloud.attached(server) or not server.running:
            raise UnblockError('plan_outdated')
        # Without labels only a comparison can show an address whose creation a crash has interrupted.
        known = [] if plan.cloud.labelled else [row.key for row in await plan.cloud.addresses()]
        record = dict(id=uuid.uuid4().hex, at=guard.now(), provider=plan.cloud.name, place=plan.cloud.place,
                      server=plan.server.id, old=asdict(plan.old), scheme=asdict(plan.scheme),
                      price=plan.price and asdict(plan.price), keep_old=plan.keep_old, known=known,
                      created=[], steps=[], powered=False, good=False, done=False)
        guard.save(record)
        return await _Rotation(plan, guard, record, probe=probe, configure=configure, precheck=precheck,
                               settle=settle, probe_timeout=probe_timeout, on_step=on_step).run()


async def recover(provider, guard=None, *, on_step=None):
    """Finish rotations that a crash or a lost connection interrupted. Returns their results.

    A server that has already moved keeps the new address. Any other gets the
    old one back. Addresses that carry our label but are in no record are only
    reported, not deleted. Where there are no labels, that goes for every
    address which has appeared since the rotation began.

    `server_not_found` means a deleted server or the token of another account.
    Such a record stays until `Guard.forget`.
    """
    results, guard = [], SESSION if guard is None else guard
    with guard.hold():
        for record in guard.unfinished():
            if (record['provider'], record['place']) != (provider.name, provider.place):
                continue
            try:
                old, made = Address(**record['old']), [Address(**row) for row in record['created']]
                # The way it was begun, which this client may have been set up differently for.
                scheme, price = Scheme(**record['scheme']), record['price'] and Price(**record['price'])
                steps, keep_old, before = list(record['steps']), record['keep_old'], frozenset(record['known'])
            except (KeyError, TypeError):
                raise UnblockError('rotation_record_unreadable') from None
            exist = await provider.addresses()
            try:
                server = await provider.server(Server(record['server'], '', '', False))
            except UnblockError as error:
                if error.code != 'server_not_found':
                    raise
                keys = {row.key for row in exist}
                left = tuple(Leftover(row.ip, row.kind, 'not_released', price) for row in [old, *made] if row.key in keys)
                results.append(Result(False, error.code, old.ip, None, False, (), left, tuple(steps)))
                continue
            work = _Rotation(Plan(provider, server, old, scheme, price, keep_old), guard, record, on_step=on_step)
            work.created, work.steps = {row.key: row for row in made}, steps
            if record.get('good'):
                leftovers = [Leftover(old.ip, old.kind, work.plan.stays or 'not_released', price)
                             for row in exist if row.key == old.key]
                results.append(work.close(None, record.get('active'), leftovers))
                continue
            known = {row.key for row in (old, *made)}
            work.unclear = [row.ip for row in exist if row.server is None and row.key not in known
                            and (row.name.startswith(PREFIX) if provider.labelled else row.key not in before)]
            results.append(await _whole(work.restore('interrupted')))
    return results


def rebind(nodes, old, new):
    """Point your own nodes at the new address. Other nodes and DNS names stay as they are."""
    old, new = (host(row.ip if isinstance(row, Address) else row) for row in (old, new))
    result = []
    for node in nodes:
        if node.source == 'personal' and node.server == old:
            name = f'{node.kind} {new}' if node.name == f'{node.kind} {old}' else None
            node = node.replace(name, server=new)
        result.append(node)
    return result
