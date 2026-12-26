"""Change the exit automatically when a site refuses it.

Nothing here runs until a `Rotation` is given to the gateway. A policy names the
sites it covers. For those sites the gateway leaves out every exit that the site
has refused, for a while, and may repeat a request that is safe to repeat: a
GET, HEAD or OPTIONS without a body, or a TLS hello that got no answer. HTTPS is
never decrypted, so a refusal page inside it needs `Gateway.rotate()`.
"""
from __future__ import annotations

import asyncio
from collections import Counter, OrderedDict, deque
import contextlib
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import threading
import time
import weakref

from proxy_workbench.base import paths, route_policy, secrets as secretstore
from proxy_workbench.base.held import BRIEF, patiently
from proxy_workbench.web.api.server import is_loopback
from ..media_filter import MediaFilter
from ..pool import FixedPool as FixedPool, Pool
from ..relay import (
    DestinationDenied, PrefixedReader, RetryLater, SilentExit, UpstreamError,
    body_start, head_fields, lone_hello, page_text, readable, retry_after,
)
from proxy_workbench.base.traffic_budget import TrafficLimit
from proxy_workbench.unblock.nodes.model import UnblockError

DEFAULT_STATUS = frozenset({403, 429, 503})
TIERS = ('public', 'personal', 'paid')
REPEATABLE = frozenset({b'GET', b'HEAD', b'OPTIONS'})
EVENT_METHODS = REPEATABLE | {b'POST', b'PUT', b'PATCH', b'DELETE', b'TRACE'}
MAX_SWITCHES = 10
MAX_WAIT = 86400
MAX_SITES = 4096
MAX_PINS = 10_000
MEGABYTE = 1_000_000
LEDGER_FILE = 'rotation-budget.json'
MAX_LEDGER_BYTES = 16 * 1024
#: Traffic is written to disk this far ahead, so a crash cannot return spent money.
LEDGER_STEP = 1024 * 1024
#: A tunnel closed this soon, before the client used it, never led to the site.
EARLY_CLOSE = 8.0
#: The empty 502 that a local core itself gives to plain HTTP on a dead route has only these fields. A site adds a date.
_CORE_FIELDS = frozenset({'connection', 'proxy-connection', 'keep-alive', 'content-length'})


def _invalid(name):
    return UnblockError('rotation_invalid', name)


def _whole(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise _invalid(name)
    return value


def _site(host):
    """One spelling of a host for HTTP, CONNECT and SOCKS5, or None for a malformed one."""
    try:
        name = host if host.isascii() else host.encode('idna').decode('ascii')
        return str(route_policy._host(name.strip('[]')))
    except (AttributeError, UnicodeError, ValueError):
        return None


def _endpoint(proxy):
    """The address of an exit without its login, spelled as the pools spell it."""
    try:
        return secretstore.parse_endpoint((secretstore.split_userinfo(proxy) or (None,))[0]).canonical
    except secretstore.SecretError:
        raise UnblockError('rotation_exit') from None


def _place(proxy):
    """Host and port of an exit as its pool names it."""
    host, _, port = proxy.partition('#')[0].partition('://')[2].rpartition(':')
    return host.strip('[]'), port


@dataclass(frozen=True)
class Budget:
    """The daily allowance of the paid tier, in UTC days. Either limit ends the day."""

    megabytes: int | None = None
    requests: int | None = None

    def __post_init__(self):
        if self.megabytes is None and self.requests is None:
            raise _invalid('budget')
        for name, high in (('megabytes', 10_000_000), ('requests', 1_000_000_000)):
            if getattr(self, name) is not None:
                _whole(getattr(self, name), 'budget', 1, high)

    def document(self):
        return {name: value for name, value in (('megabytes', self.megabytes), ('requests', self.requests))
                if value is not None}


@dataclass(frozen=True)
class Policy:
    """When and for which sites the exit changes. Build it from JSON with `from_json`."""

    hosts: tuple = ('*',)
    on_status: frozenset = DEFAULT_STATUS
    on_connect_error: bool = True
    on_text: tuple = ()
    max_switches: int = 3
    cooldown: int = 300
    respect_retry_after: bool = True
    interval_seconds: int = 0
    interval_requests: int = 0
    tiers: tuple = ('public',)
    budget: Budget | None = None
    on_proxy_auth: bool = False
    skip_paid_media: bool = False
    media_domains: tuple = ()
    _rules: object = field(default=None, init=False, repr=False, compare=False)
    _media_filter: object = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self):
        def put(name, value):
            object.__setattr__(self, name, value)

        def items(name, high, low=0):
            value = getattr(self, name)
            if isinstance(value, (str, bytes, dict)):
                raise _invalid(name)
            try:
                value = tuple(value)
            except TypeError:
                raise _invalid(name) from None
            if not low <= len(value) <= high:
                raise _invalid(name)
            return value

        put('hosts', items('hosts', route_policy.MAX_RULES, 1))
        try:
            put('_rules', None if '*' in self.hosts else route_policy.Policy(
                dict(schema=1, rules=[dict(match=host, action='allow') for host in self.hosts])))
        except ValueError:
            raise _invalid('hosts') from None
        put('on_status', frozenset(_whole(code, 'on_status', 400, 599) for code in items('on_status', 200)))
        texts = items('on_text', 32)
        if any(type(text) is not str or not 3 <= len(text.strip()) <= 200 for text in texts):
            raise _invalid('on_text')
        put('on_text', tuple(text.strip() for text in texts))
        for name in ('on_connect_error', 'respect_retry_after', 'on_proxy_auth', 'skip_paid_media'):
            if type(getattr(self, name)) is not bool:
                raise _invalid(name)
        _whole(self.max_switches, 'max_switches', 1, MAX_SWITCHES)
        _whole(self.cooldown, 'cooldown', 1, MAX_WAIT)
        _whole(self.interval_seconds, 'interval', 0, MAX_WAIT)
        _whole(self.interval_requests, 'interval', 0, 1_000_000)
        put('tiers', items('tiers', len(TIERS), 1))
        if len(set(self.tiers)) != len(self.tiers) or any(tier not in TIERS for tier in self.tiers):
            raise _invalid('tiers')
        if self.budget is not None and not isinstance(self.budget, Budget):
            raise _invalid('budget')
        domains = items('media_domains', 100)
        if any(type(name) is not str for name in domains) or (domains and not self.skip_paid_media):
            raise _invalid('media_domains')
        if self.skip_paid_media:
            try:
                media_filter = MediaFilter(domains)
            except ValueError:
                raise _invalid('media_domains') from None
            put('media_domains', tuple(sorted(media_filter.domains)))
            put('_media_filter', media_filter)
        else:
            put('media_domains', ())
            put('_media_filter', None)

    @classmethod
    def from_json(cls, value):
        """Accept a JSON text or an already parsed object. Unknown fields are refused."""
        if isinstance(value, (str, bytes)):
            try:
                value = json.loads(value, object_pairs_hook=route_policy.unique_fields)
            except (ValueError, RecursionError):
                raise _invalid('json') from None
        known = {'hosts', 'on_status', 'on_connect_error', 'on_text', 'max_switches', 'cooldown',
                 'respect_retry_after', 'interval', 'tiers', 'budget', 'on_proxy_auth',
                 'skip_paid_media', 'media_domains'}
        if type(value) is not dict or value.keys() - known:
            raise _invalid('json')
        options = {name: item for name, item in value.items() if name not in ('interval', 'budget')}
        for name in ('hosts', 'on_status', 'on_text', 'tiers', 'media_domains'):
            if name in options and type(options[name]) is not list:
                raise _invalid(name)
        interval, budget = value.get('interval'), value.get('budget')
        if interval is not None:
            if type(interval) is not dict or not interval or interval.keys() - {'seconds', 'requests'}:
                raise _invalid('interval')
            options.update({'interval_' + name: item for name, item in interval.items()})
        if budget is not None:
            if type(budget) is not dict or budget.keys() - {'megabytes', 'requests'}:
                raise _invalid('budget')
            options['budget'] = Budget(**budget)
        return cls(**options)

    def document(self):
        """The same policy as JSON data, for a settings file."""
        result = dict(hosts=list(self.hosts), on_status=sorted(self.on_status),
                      on_connect_error=self.on_connect_error, on_text=list(self.on_text),
                      max_switches=self.max_switches, cooldown=self.cooldown,
                      respect_retry_after=self.respect_retry_after, tiers=list(self.tiers))
        if self.scheduled:
            result['interval'] = {name: value for name, value in (
                ('seconds', self.interval_seconds), ('requests', self.interval_requests)) if value}
        if self.budget is not None:
            result['budget'] = self.budget.document()
        if self.on_proxy_auth:
            result['on_proxy_auth'] = True
        if self.skip_paid_media:
            result['skip_paid_media'] = True
            if self.media_domains:
                result['media_domains'] = list(self.media_domains)
        return result

    @property
    def scheduled(self):
        return bool(self.interval_seconds or self.interval_requests)

    def covers(self, site, port=443):
        return site is not None and (self._rules is None or self._rules.allows(site, port))


@dataclass(frozen=True, eq=False)
class Tier:
    name: str
    pool: Pool
    credentials: object = field(default=None, repr=False)
    main: bool = False


class _Usage:
    """Today's numbers of one budget file. All listeners of this process count in the same ones."""

    def __init__(self, day):
        self.lock = threading.Lock()
        self.day, self.bytes, self.requests, self.saved, self.damaged = day, 0, 0, 0, False
        self.saved_bytes, self.saved_requests, self.saved_flushed = 0, 0, 0


_usages, _usages_lock = weakref.WeakValueDictionary(), threading.Lock()


class Ledger:
    """What the paid tier used today. One small file, so a restart cannot renew the day."""

    def __init__(self, budget, path=None, clock=time.time):
        self.budget, self._clock = budget, clock
        self.path = Path(path) if path else None
        key = os.path.normcase(os.path.realpath(path)) if path else id(self)
        with _usages_lock:
            self._use = _usages.get(key) if path else None
            if self._use is None:
                self._use = _usages[key] = self._load()

    def _load(self):
        use = _Usage(int(self._clock()) // 86400)
        if self.path is None:
            return use

        def read_usage():
            info = self.path.lstat()
            if not paths.regular_file(info) or info.st_size > MAX_LEDGER_BYTES:
                raise ValueError
            flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
            with os.fdopen(os.open(self.path, flags), 'rb') as stream:
                opened = os.fstat(stream.fileno())
                raw = stream.read(MAX_LEDGER_BYTES + 1)
                if len(raw) > MAX_LEDGER_BYTES or not paths.unchanged_read(
                        info, opened, os.fstat(stream.fileno()), self.path.lstat()):
                    raise ValueError
            return raw.decode('utf-8')

        try:
            saved = json.loads(patiently(read_usage, BRIEF), object_pairs_hook=route_policy.unique_fields)
            values = [saved[name] for name in ('day', 'bytes', 'requests')]
            extra = [saved.get(name, 0) for name in ('saved_bytes', 'saved_requests')]
            if any(type(value) is not int or value < 0 for value in (*values, *extra)):
                raise ValueError
        except FileNotFoundError:
            return use
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            use.damaged = True  # Unknown usage closes the paid tier until the next UTC day.
            return use
        if values[0] >= use.day:
            use.day, use.bytes, use.requests = values
            use.saved = use.bytes
            use.saved_bytes, use.saved_requests = extra
            use.saved_flushed = use.saved_bytes
        return use

    def _spent(self):
        use, limit = self._use, self.budget
        today = int(self._clock()) // 86400
        if today > use.day:  # A clock moved back never returns a spent allowance.
            use.day, use.bytes, use.requests, use.saved, use.damaged = today, 0, 0, 0, False
            use.saved_bytes, use.saved_requests, use.saved_flushed = 0, 0, 0
        return (use.damaged or limit.megabytes is not None and use.bytes >= limit.megabytes * MEGABYTE
                or limit.requests is not None and use.requests >= limit.requests)

    def _save(self, final=False, *, preserve_saved=False):
        if self.path is None:
            return
        if preserve_saved:
            saved = max(self._use.saved, self._use.bytes)
        else:
            saved = self._use.bytes + (0 if final else min(LEDGER_STEP, (self.budget.megabytes or 0) * MEGABYTE // 10))
        payload = dict(day=self._use.day, bytes=saved, requests=self._use.requests)
        if self._use.saved_bytes or self._use.saved_requests:
            payload['saved_bytes'] = self._use.saved_bytes
            payload['saved_requests'] = self._use.saved_requests
        raw = json.dumps(payload).encode()
        stage = self.path.with_name(f'.{self.path.name}.{secrets.token_hex(8)}')
        try:
            descriptor = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(raw)
            os.replace(stage, self.path)
        except OSError:
            with contextlib.suppress(OSError):
                stage.unlink()
            raise TrafficLimit from None  # Money that cannot be counted is not spent.
        self._use.saved = saved
        self._use.saved_flushed = self._use.saved_bytes

    def take(self):
        """Reserve one connection. False closes the tier until the next UTC day."""
        return self.reserve_day() is not None

    def reserve_day(self):
        """Return the charged day so a failed dial cannot refund tomorrow's usage."""
        with self._use.lock:
            if self._spent():
                return None
            self._use.requests += 1
            try:
                self._save()
            except TrafficLimit:
                self._use.requests -= 1
                return None
            return self._use.day

    def give_back(self, day=None):
        """The exit never answered, so the reserved connection cost nothing."""
        with self._use.lock:
            if day is None or day == self._use.day:
                self._use.requests = max(0, self._use.requests - 1)

    def record_saved(self, bytes_count=0, requests_count=0):
        """Count traffic served by non-paid tiers so savings stay visible across restarts."""
        if not bytes_count and not requests_count:
            return
        use = self._use
        with use.lock:
            self._spent()
            if use.damaged:
                return
            use.saved_bytes += max(0, int(bytes_count))
            use.saved_requests += max(0, int(requests_count))
            if use.saved_bytes - use.saved_flushed >= LEDGER_STEP:
                try:
                    self._save(preserve_saved=True)
                except TrafficLimit:
                    use.saved_flushed = use.saved_bytes

    def charge(self, size):
        """Count traffic already paid for. The one that crosses the limit is the last."""
        if not size:
            return
        use = self._use
        with use.lock:
            limit = self.budget.megabytes
            self._spent()  # An open connection outlives midnight, and the last allowed request.
            if use.damaged or limit is not None and use.bytes >= limit * MEGABYTE:
                raise TrafficLimit
            use.bytes += size
            if limit is not None and use.bytes > use.saved:
                self._save()

    def meter(self, stream, on_bytes=None):
        return _MeteredReader(self, stream[0], on_bytes), _MeteredWriter(self, stream[1], on_bytes)

    def snapshot(self):
        use = self._use
        with use.lock:
            spent = self._spent()
            return dict(self.budget.document(), used_bytes=use.bytes, used_requests=use.requests,
                        saved_bytes=use.saved_bytes, saved_requests=use.saved_requests,
                        exhausted=spent, reset_at=(use.day + 1) * 86400)

    def close(self):
        with self._use.lock, contextlib.suppress(TrafficLimit):
            if not self._use.damaged:
                self._save(final=True)


class _Metered:
    def __init__(self, ledger, inner, on_bytes=None):
        self._ledger, self._inner, self._on_bytes = ledger, inner, on_bytes

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _MeteredReader(_Metered):
    async def read(self, size=-1):
        data = await self._inner.read(size)
        self._ledger.charge(len(data))
        if self._on_bytes is not None and data:
            self._on_bytes(len(data))
        return data

    async def readuntil(self, separator=b'\n'):
        try:
            data = await self._inner.readuntil(separator)
        except asyncio.IncompleteReadError as exc:
            self._ledger.charge(len(exc.partial))
            if self._on_bytes is not None and exc.partial:
                self._on_bytes(len(exc.partial))
            raise
        self._ledger.charge(len(data))
        if self._on_bytes is not None and data:
            self._on_bytes(len(data))
        return data


class _MeteredWriter(_Metered):
    def write(self, data):
        self._ledger.charge(len(data))
        if self._on_bytes is not None and data:
            self._on_bytes(len(data))
        self._inner.write(data)


class _CountedStream:
    def __init__(self, on_bytes, inner):
        self._on_bytes, self._inner = on_bytes, inner

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _CountedStreamReader(_CountedStream):
    async def read(self, size=-1):
        data = await self._inner.read(size)
        if data:
            self._on_bytes(len(data))
        return data

    async def readuntil(self, separator=b'\n'):
        try:
            data = await self._inner.readuntil(separator)
        except asyncio.IncompleteReadError as exc:
            if exc.partial:
                self._on_bytes(len(exc.partial))
            raise
        if data:
            self._on_bytes(len(data))
        return data


class _CountedStreamWriter(_CountedStream):
    def write(self, data):
        if data:
            self._on_bytes(len(data))
        self._inner.write(data)


# --- one client request -----------------------------------------------------

def _shares(total, count):
    """Split the attempts of one request between tiers. Earlier tiers get the remainder."""
    base, extra = divmod(total, count)
    return [max(1, base + (index < extra)) for index in range(count)]


class Attempt:
    """One client request while its exit may still change."""

    def __init__(self, rotation, options, *, key, pin, sticky, tiers, index, avoid, passive, patience):
        self.rotation = rotation
        self.host, self.port = options.pop('host'), options.pop('port')
        self.method, self.body_size = options.pop('method'), options.pop('body_size')
        self.options = dict(options, session=pin, sticky=sticky)
        self.key, self.pin = key, pin
        self.tiers, self.index = tiers, index
        self.shares = [0] * index + _shares(rotation.policy.max_switches + 1, len(tiers) - index)
        self.avoid = avoid
        #: A strict session or an uncovered site: only an explicit rotate() applies.
        self.passive = passive
        self.patience = patience
        self.deadline = asyncio.get_running_loop().time() + patience
        self.tier, self.relaxed = tiers[index], False
        self.tried, self.paused = set(), set()
        self.switches = self.in_tier = self.failures = 0
        self.wait, self.payload, self.replacement = 0, None, None
        self.last_cause = 'direct'
        self.flight = b'' if self.method is None else None
        self.hello = asyncio.Event()
        self.sealed = self.sent = self.unused = self.local = False

    def order(self):
        return self.tiers[self.index:] + self.tiers[:self.index]

    def exclusions(self, tried):
        """Exits left out of the next choice. The relaxed pass keeps only what a site asked for."""
        if self.passive:
            return tried if self.relaxed else tried | self.avoid
        held = self.rotation.held(self.key, hard=self.relaxed)
        return held | tried | self.tried | self.paused | (set() if self.relaxed else self.avoid)

    def pause(self, proxy):
        if self.passive:
            return False
        self.paused.add(proxy)
        return True

    def dial_failed(self, proxy):
        self.failures += 1
        self.tried.add(proxy)
        if not self.passive and self.rotation.policy.on_connect_error:
            self.rotation.refused(self, proxy, 'connect_error')

    def final(self, error):
        """Whether no other tier may answer after this error."""
        code = str(error)
        if code == 'NO_WORKING_PROXY':
            return self.passive or not self.rotation.policy.on_connect_error
        # The owner's pause ends a request to a site that the policy does not cover.
        return self.passive if code == 'SERVICE_PAUSED' else code != 'NO_PROXIES'

    def can_switch(self):
        if self.passive or self.sealed or self.switches >= self.rotation.policy.max_switches:
            return False
        if self.method is None:
            return bool(self.rotation.policy.on_connect_error
                        and (self.unused or self.hello.is_set() and self.flight))
        return self.method in REPEATABLE and self.body_size == 0

    def advance(self):
        self.switches += 1
        self.in_tier += 1
        if self.index + 1 < len(self.tiers) and self.in_tier >= self.shares[self.index]:
            self.index, self.in_tier = self.index + 1, 0
            self.rotation.escalate(self.key, self.tiers[self.index].name)

    def seal(self):
        """The client has bytes of an answer. From here the exit cannot change."""
        self.sealed, self.flight = True, None

    def uploaded(self, data):
        self.sent = True
        if self.flight is None:
            return
        self.flight += data
        verdict = lone_hello(self.flight)
        if verdict is False:
            self.flight = None
        elif verdict and not self.hello.is_set():
            # A browser may open the tunnel long before it uses it.
            self.deadline = asyncio.get_running_loop().time() + self.patience
            self.hello.set()

    async def opening(self, reader, client, proxy, timeout, idle):
        """Wait for the first bytes of a tunnel. Raises `SilentExit` when another exit may help."""
        self.unused, opened = False, time.monotonic()
        read = asyncio.ensure_future(reader.read(65536))
        hello = asyncio.ensure_future(self.hello.wait())
        try:
            await asyncio.wait({read, hello}, timeout=idle, return_when=asyncio.FIRST_COMPLETED)
            if not read.done() and hello.done():
                await asyncio.wait({read}, timeout=timeout)
                if not read.done() and not self.can_switch():
                    await asyncio.wait({read}, timeout=idle)
            if not read.done():
                raise ConnectionError('relay interrupted')
            lost = isinstance(read.exception(), OSError) or not read.exception() and not read.result()
            if (lost and self.rotation.policy.on_connect_error and not self.sent and not client.at_eof()
                    and time.monotonic() - opened < EARLY_CLOSE):
                # Mihomo and similar local ports accept a tunnel before they dial, and close it after a failure.
                self.unused = True
                raise SilentExit('closed before the client spoke')
            data = read.result()
        finally:
            read.cancel()
            hello.cancel()
            await asyncio.gather(read, hello, return_exceptions=True)
        if not data and self.sent and not client.at_eof():
            if self.can_switch():
                raise SilentExit('closed before the first byte')
            if self.rotation.policy.on_connect_error:
                self.rotation.refused(self, proxy, 'tls_error')
        return PrefixedReader(reader, data)

    async def inspect(self, status, head, reason, reader, timeout):
        """The cause of a refusal or None, and the body bytes already taken from the stream."""
        policy = self.rotation.policy
        if status is None:
            return ('connect_error' if policy.on_connect_error and reason != 'oversized' else None), b''
        fields = head_fields(head)
        if (status in (502, 504) and self.local and policy.on_connect_error and fields.keys() <= _CORE_FIELDS
                and fields.get('content-length', '0') == '0'):
            return 'connect_error', b''
        if status in policy.on_status or (status == 407 and policy.on_proxy_auth):
            self.wait = retry_after(fields.get('retry-after'))
            return f'status_{status}', b''
        body = b''
        if policy.on_text and self.method != b'HEAD' and status not in (101, 204, 304) and readable(fields):
            body = await body_start(reader, fields, timeout)
            readings = page_text(fields, body)
            if any(text.casefold() in page for text in policy.on_text for page in readings):
                return 'text', body
        return None, body

    def next_plan(self, destination):
        """Relay arguments for the secured exit, or None when the request is finished."""
        if self.replacement is None:
            return None
        lease, stream = self.replacement
        payload = b'' if self.payload is None else self.payload(lease)
        self.replacement = None
        return lease, stream, payload, 'tunnel' if self.payload is None else 'forward', 0, destination

    def abandon(self):
        """Give back an exit that was secured but never used, for example after a cancellation."""
        if self.replacement is None:
            return
        (lease, stream), self.replacement = self.replacement, None
        with contextlib.suppress(OSError, RuntimeError):
            stream[1].close()
        lease.exchange.finish('stopped')
        lease.release()


# --- the shared state of one listener ---------------------------------------

class _Record:
    """What is known about one site. Sites are stored as keyed digests, never as names."""

    __slots__ = ('held', 'last', 'moved', 'level', 'level_until')

    def __init__(self):
        self.held = {}  # exit -> (rests until, the site asked to wait until)
        self.last = self.moved = self.level = None
        self.level_until = 0.0


class Rotation:
    """The policy, the tiers and the counters of one gateway.

    `pools` maps `personal` and `paid` to pools such as `FixedPool`. The `public`
    tier is always the gateway's own pool. `rotators` maps an exit address to its
    `rotation_mobile.MobileRotator`: a refusal then also asks for a new mobile IP.
    """

    def __init__(self, policy, *, pools=None, rotators=None, ledger_path=None, clock=time.monotonic,
                 wall=time.time):
        if not isinstance(policy, Policy) or (pools or {}).keys() - {'personal', 'paid'}:
            raise _invalid('pools')
        self.policy, self.pools = policy, dict(pools or {})
        self.rotators = {_endpoint(proxy): rotator for proxy, rotator in (rotators or {}).items()}
        self.lock = threading.RLock()
        self.ledger, self.tiers = None, ()
        self._ledger_path, self._clock, self._wall = ledger_path, clock, wall
        self._salt = secrets.token_bytes(32)
        self._sites = OrderedDict()
        self._spans = OrderedDict()   # pin -> [exit, since, connections]
        self._avoid = OrderedDict()   # pin -> (exit, cause)
        self._renewing = {}
        self._gateway, self._closed = None, False
        self._switches, self._refusals, self._renewals = Counter(), Counter(), Counter()
        self._used, self._refused = Counter(), Counter()
        self._tier_bytes = Counter()
        self._media_blocked_paid = 0
        self._paid_events = deque(maxlen=64)

    def bind(self, gateway, previous=None):
        """Attach to one listener. Refuses an exit that leads back into the same port."""
        if self._gateway not in (None, gateway):
            raise UnblockError('rotation_in_use')
        own = str(gateway.listen_port or gateway.bind.port)
        for pool in self.pools.values():
            for row in getattr(pool, 'source_rows', ()):
                host, port = _place(row['proxy'])
                if port == own and (is_loopback(host) or host in (
                        gateway.bind.listen_host, gateway.bind.published_host)):
                    raise UnblockError('rotation_loop')
        self._gateway, self._closed = gateway, False
        tiers = []
        for name in self.policy.tiers:
            if name == 'public':
                tiers.append(Tier(name, gateway.pool, main=True))
            elif name in self.pools and (name != 'paid' or self.policy.budget is not None):
                pool = self.pools[name]
                tiers.append(Tier(name, pool, getattr(pool, 'credentials_for', None)))
        self.tiers = tuple(tiers)
        if any(tier.name == 'paid' for tier in tiers):
            path = Path(self._ledger_path or gateway.pool.data / LEDGER_FILE)
            old = previous.ledger if previous is not None else None
            if old is not None and old.path == path:
                # Connections opened under the old policy keep counting in the same ledger.
                old.budget, self.ledger = self.policy.budget, old
            else:
                self.ledger = Ledger(self.policy.budget, path, self._wall)

    def _digest(self, site):
        return hashlib.blake2b(site.encode(), key=self._salt, digest_size=16).digest()

    def _record(self, key):
        record = self._sites.get(key)
        if record is None:
            record = self._sites[key] = _Record()
            while len(self._sites) > MAX_SITES:
                self._sites.popitem(last=False)
        else:
            self._sites.move_to_end(key)
        return record

    @staticmethod
    def _remember(table, key, value):
        table[key] = value
        table.move_to_end(key)
        while len(table) > MAX_PINS:
            table.popitem(last=False)

    def _every_pool(self):
        # A strict session stays in the listener's own pool even when no tier names it.
        return {id(pool): pool for pool in (self._gateway.pool, *(tier.pool for tier in self.tiers))}.values()

    def _unpin(self, pin, cause):
        """Drop a pinned exit everywhere and avoid it on the next connection."""
        found = None
        for pool in self._every_pool():
            found = pool.unbind_session(pin) or found
        span = self._spans.pop(pin, None)
        found = found or (span[0] if span else None)
        if found is not None:
            self._remember(self._avoid, pin, (found, cause))
        return found

    def begin(self, gateway, host, port, *, method=None, body_size=0, session=None, binding=None,
              sticky=None, url=None, **options):
        """An `Attempt` for this client request, or None when nothing may change its exit."""
        strict = bool(session and gateway.pool._sticky(binding, sticky) == 'strict')
        site = _site(host)
        covered = self.policy.covers(site, port) and bool(self.tiers)
        passive = strict or not covered
        key = self._digest(site) if covered else None
        # Without a client session a schedule holds one exit for each site.
        pin = session or (key if covered and self.policy.scheduled else None)
        with self.lock:
            if pin is not None and not passive:
                span = self._spans.get(pin)
                if span and (0 < self.policy.interval_requests <= span[2]
                             or 0 < self.policy.interval_seconds <= self._clock() - span[1]):
                    self._unpin(pin, 'interval')
            avoid = self._avoid.get(pin)
            if passive and avoid is None:
                return None
            tiers, index = self.tiers, 0
            if passive:
                tiers = (Tier('public', gateway.pool, main=True),)
            else:
                if (self.policy._media_filter is not None and any(tier.name == 'paid' for tier in tiers)
                        and self.policy._media_filter.matches(host, url)):
                    self._media_blocked_paid += 1
                    tiers = tuple(tier for tier in tiers if tier.name != 'paid')
                    if not tiers:
                        raise DestinationDenied('PAID_MEDIA_BLOCKED')
                record = self._record(key)
                level = record.level if record.level_until > self._clock() else None
                now = time.monotonic()
                index = max((at for at, tier in enumerate(tiers)
                             if tier.name == level or session and tier.pool._session(session, now)), default=0)
        return Attempt(self, dict(options, host=host, port=port, method=method, body_size=body_size,
                                  binding=binding),
                       key=key, pin=pin, sticky=sticky if session else 'failover' if pin else None, tiers=tiers,
                       index=index, avoid={avoid[0]} if avoid else set(), passive=passive,
                       patience=gateway.handshake_timeout)

    def held(self, key, *, hard=False):
        """Exits that rest for a site. `hard` keeps only those the site itself asked to wait."""
        with self.lock:
            record, now = self._sites.get(key), self._clock()
            if record is None:
                return set()
            record.held = {proxy: ends for proxy, ends in record.held.items() if ends[0] > now}
            return {proxy for proxy, ends in record.held.items() if not hard or ends[1] > now}

    def wait(self, key):
        """Seconds until the first exit may return to a site that sent Retry-After."""
        with self.lock:
            record, now = self._sites.get(key), self._clock()
            ends = [end for _, end in record.held.values() if end > now] if record else []
            return math.ceil(min(ends) - now) if ends else 0

    def refused(self, attempt, proxy, cause):
        """The site did not accept this exit. Rest the pair, never the exit itself."""
        policy = self.policy
        with self.lock:
            now, record = self._clock(), self._record(attempt.key)
            wait = attempt.wait if policy.respect_retry_after else 0
            before = record.held.get(proxy, (0.0, 0.0))
            record.held[proxy] = (max(before[0], now + max(policy.cooldown, wait)),
                                  max(before[1], now + wait if wait else 0.0))
            attempt.wait = 0
            attempt.last_cause = cause
            self._refusals[cause] += 1
            self._refused[attempt.tier.name] += 1
        if cause != 'connect_error':
            self._renew(proxy)

    def escalate(self, key, name):
        """Start the next requests to this site from a higher tier, for one cooldown."""
        with self.lock:
            record = self._record(key)
            record.level, record.level_until = name, self._clock() + self.policy.cooldown

    def connected(self, attempt, proxy):
        with self.lock:
            now, tier, pin, moved = self._clock(), attempt.tier, attempt.pin, None
            attempt.local = is_loopback(_place(proxy)[0])
            if not attempt.passive:
                self._used[tier.name] += 1
                if tier.name != 'paid' and self.ledger is not None:
                    self.ledger.record_saved(requests_count=1)
                record = self._record(attempt.key)
                record.last, moved, record.moved = proxy, record.moved, None
            avoided, cause = None, 'manual'
            if pin is not None:
                avoided, cause = self._avoid.pop(pin, (None, cause))
                for pool in self._every_pool():
                    if pool is not tier.pool:
                        pool.unbind_session(pin)
                if self.policy.scheduled and not attempt.passive:
                    span = self._spans.get(pin)
                    if span is not None and span[0] == proxy:
                        span[2] += 1
                    else:
                        self._remember(self._spans, pin, span := [proxy, now, 1])
                    # An idle site keeps its exit until the change is due, not only for session_ttl.
                    tier.pool.bind_session(pin, proxy, self.policy.interval_seconds - (now - span[1]))
            if attempt.switches:
                pass  # The refusal that asked for this exit is counted by the caller.
            elif (avoided or moved) not in (None, proxy):
                self._switches[cause] += 1
            elif attempt.failures and not attempt.passive:
                self._switches['connect_error'] += 1

    def switched(self, cause):
        with self.lock:
            self._switches[cause] += 1

    def rotate(self, host=None, session=None):
        """Leave the current exit of a site, of a session, or of everything. Open streams stay."""
        site = _site(host) if host is not None else None
        if host is not None and site is None:
            raise UnblockError('rotation_host')
        with self.lock:
            if host is None and session is None:
                pins = {pin for pool in self._every_pool() for pin in list(pool.sessions)}
                keys = list(self._sites)
            else:
                keys = [] if site is None else [self._digest(site)]
                pins = {session} if session is not None else set(keys)
            dropped = {pin: proxy for pin in pins if (proxy := self._unpin(pin, 'manual'))}
            sites, now = 0, self._clock()
            for key in keys:
                record = self._sites.get(key)
                proxy = dropped.get(session) or (record.last if record is not None else None)
                if record is None or proxy is None:
                    continue
                before = record.held.get(proxy, (0.0, 0.0))
                record.held[proxy] = max(before[0], now + self.policy.cooldown), before[1]
                record.moved = proxy
                sites += 1
            sessions = sum(type(pin) is str for pin in dropped)
            return dict(rotated=bool(sites or sessions), sessions=sessions, sites=sites)

    # --- mobile exits ---

    def _renew(self, proxy):
        proxy = proxy.partition('#')[0]
        rotator = None if self._closed else self.rotators.get(proxy)
        if rotator is not None and proxy not in self._renewing:
            self._renewing[proxy] = asyncio.get_running_loop().create_task(self._change_mobile(proxy, rotator))

    def renewed(self, proxy):
        """An exit has a new external address, so what sites said about the old one is void."""
        proxy = _endpoint(proxy)
        with self.lock:
            for record in self._sites.values():
                record.held = {name: ends for name, ends in record.held.items() if name.partition('#')[0] != proxy}

    async def _change_mobile(self, proxy, rotator):
        try:
            result = await rotator.rotate()
            with self.lock:
                self._renewals[result.state] += 1
            if result.changed:
                self.renewed(proxy)
        except Exception:
            with self.lock:
                self._renewals['failed'] += 1
        finally:
            self._renewing.pop(proxy, None)

    # --- lifecycle and visibility ---

    async def arefresh(self):
        for tier in self.tiers:
            if not tier.main:
                await tier.pool.arefresh()

    def close(self):
        self._closed = True  # A request that is still open must not call a mobile link any more.
        for task in list(self._renewing.values()):
            task.cancel()
        if self.ledger is not None:
            self.ledger.close()

    async def aclose(self):
        tasks = list(self._renewing.values())
        self.close()
        await asyncio.gather(*tasks, return_exceptions=True)

    def meter_free(self, tier_name, stream):
        """Count bytes served by non-paid tiers without storing sites or addresses."""
        def count(size):
            with self.lock:
                self._tier_bytes[tier_name] += size
            if self.ledger is not None:
                self.ledger.record_saved(bytes_count=size)

        return _CountedStreamReader(count, stream[0]), _CountedStreamWriter(count, stream[1])

    def record_paid_event(self, attempt):
        """Remember one privacy-safe paid escalation event and return its byte counter."""
        method = 'TUNNEL' if attempt.method is None else 'OTHER'
        if attempt.method in EVENT_METHODS:
            method = attempt.method.decode('ascii')
        entry = {'at': int(self._wall()), 'cause': attempt.last_cause or 'direct',
                 'method': method, 'bytes': 0}
        with self.lock:
            self._paid_events.append(entry)

        def count(size):
            with self.lock:
                entry['bytes'] += size
                self._tier_bytes['paid'] += size

        return count

    def paid_events(self):
        """Copy of recent paid-tier uses (time, cause, method, bytes only)."""
        with self.lock:
            return [dict(item) for item in self._paid_events]

    def snapshot(self):
        """Counters only: no site, page, address or account."""
        with self.lock:
            now, active = self._clock(), {tier.name for tier in self.tiers}
            ledger = self.ledger.snapshot() if self.ledger is not None else None
            tiers = {}
            for name in self.policy.tiers:
                state = 'ready' if name in active else 'no_budget' if name in self.pools else 'no_exits'
                if name == 'paid' and ledger and ledger['exhausted']:
                    state = 'spent'
                tiers[name] = dict(state=state, connections=self._used[name], refused=self._refused[name])
            free_bytes = (ledger['saved_bytes'] if ledger is not None
                          else self._tier_bytes['public'] + self._tier_bytes['personal'])
            paid_bytes = ledger['used_bytes'] if ledger is not None else self._tier_bytes['paid']
            total_bytes = free_bytes + paid_bytes
            savings = {
                'free_bytes': free_bytes,
                'free_requests': (ledger['saved_requests'] if ledger is not None
                                  else self._used['public'] + self._used['personal']),
                'paid_bytes': paid_bytes,
                'paid_requests': ledger['used_requests'] if ledger is not None else self._used['paid'],
                'media_blocked_paid': self._media_blocked_paid,
                'saved_ratio': round(free_bytes / total_bytes, 4) if total_bytes else 0.0,
            }
            return dict(enabled=True, switches=sum(self._switches.values()), causes=dict(self._switches),
                        refusals=dict(self._refusals), tiers=tiers, renewals=dict(self._renewals),
                        resting=sum(ends[0] > now for record in self._sites.values()
                                    for ends in record.held.values()),
                        budget=ledger, savings=savings)


class RotationMixin:
    """The gateway side: choose a tier, replace a refused exit, run the next relay."""

    rotation = None  # Off until an owner installs a policy.
    listen_port = 0  # The bound port, also when the system chose it.

    def set_rotation(self, rotation):
        """Install, replace or remove (None) the policy. Runs on the listener's loop."""
        if rotation is not None:
            if self._traffic.private:
                raise UnblockError('rotation_private')
            if self._asset_cache is not None and self._asset_cache.enabled:
                raise UnblockError('rotation_with_cache')
            rotation.bind(self, self.rotation)
        previous, self.rotation = self.rotation, rotation
        if previous is not None and previous is not rotation:
            previous.close()

    def rotate(self, host=None, session=None, close=False):
        """The client saw a refusal the gateway cannot see. Returns counts, never addresses.

        A browser goes on using its open tunnel to a site. `close` ends such connections too."""
        if self.rotation is None:
            raise UnblockError('rotation_off')
        result = self.rotation.rotate(host, session)
        if close:
            key = None if host is None else self.rotation._digest(_site(host))
            left = [task for task, lease in self.streams.items() if not task.done() and not task.cancelling() and (
                lease.session == session if session is not None else
                lease.attempt is not None and lease.attempt.key == key if key is not None else
                lease.attempt is not None or lease.session is not None)]
            for task in left:
                task.cancel()
            result['closed'] = len(left)
        return result

    def _begin_attempt(self, host, port, **options):
        return None if self.rotation is None else self.rotation.begin(self, host, port, **options)

    async def _connect_rotating(self, host, port, *, attempt, **options):
        """Try the tiers in order: first without resting exits, then with those that only cool down."""
        rotation, error = attempt.rotation, UpstreamError('NO_PROXIES')
        options.update(session=attempt.pin, sticky=attempt.options['sticky'])
        for relaxed in (False,) if attempt.switches else (False, True):
            attempt.relaxed = relaxed
            for tier in attempt.order():
                ledger = rotation.ledger if tier.name == 'paid' else None
                if ledger is not None:
                    day = ledger.reserve_day()
                    if day is None:
                        continue
                attempt.tier = tier
                try:
                    lease, stream = await self.connect(
                        host, port, attempt=attempt, **(options if tier.main else dict(options, binding=None)))
                except BaseException as exc:
                    if ledger is not None:
                        ledger.give_back(day)
                    if not isinstance(exc, UpstreamError):
                        raise
                    error = exc if str(error) != 'NO_WORKING_PROXY' else error
                    if attempt.final(exc):
                        self.pool.stats['failed'] += str(exc) == 'NO_WORKING_PROXY' and not attempt.switches
                        raise
                    continue
                if ledger is not None:
                    on_paid = rotation.record_paid_event(attempt)
                    stream = ledger.meter(stream, on_bytes=on_paid)
                elif not attempt.passive:
                    stream = rotation.meter_free(tier.name, stream)
                rotation.connected(attempt, lease.proxy)
                if attempt.passive:
                    lease.attempt = None
                return lease, stream
        self.pool.stats['failed'] += not attempt.switches
        if str(error) != 'NO_WORKING_PROXY' and not attempt.passive:
            if attempt.paused:
                raise DestinationDenied('SERVICE_PAUSED')
            if seconds := rotation.wait(attempt.key):
                raise RetryLater(seconds)
        raise error
