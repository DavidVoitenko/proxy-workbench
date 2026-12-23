"""ProxyBroker-style queues for local Workbench results, public directories and a personal listener."""
from __future__ import annotations

import argparse as argparse
import asyncio
from bisect import insort
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor as ThreadPoolExecutor
from contextlib import ExitStack, asynccontextmanager, closing as closing, contextmanager
from dataclasses import dataclass, replace as replace
import hashlib as hashlib
import io as io
import ipaddress as ipaddress
import json
import logging as logging
import os
import re as re
import socket
import stat
import struct as struct
import sys
import time
from types import ModuleType, SimpleNamespace as SimpleNamespace
from typing import NamedTuple
from urllib.parse import urlsplit as urlsplit
from weakref import WeakSet

from proxy_workbench import __version__
from proxy_workbench.base import admission as core, local_files as corporate_bundle
from proxy_workbench.proxies.checks.geography import geo as geo
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base.storage.backup_guard import contains_credential as contains_credential
from proxy_workbench.base.route_policy import unique_fields as unique_fields
from proxy_workbench.vpn.conflicts import read_export

# Keep the adapter's import surface for scripts, completion and serve preflight.
# Helpers resolve the clock and input readers here at call time.
from .selection import (
    BrokerError, _ADDRESS_STREAMS, _COUNTRY as _COUNTRY, _CURSOR as _CURSOR, _FILE_STREAMS as _FILE_STREAMS,
    _HTTP_LEVELS as _HTTP_LEVELS, _IPV4_COLUMNS as _IPV4_COLUMNS, _MAX_PAGE as _MAX_PAGE,
    _REPORT_HTTP_LABELS as _REPORT_HTTP_LABELS, _REPORT_LINE as _REPORT_LINE, _REPORT_TYPES as _REPORT_TYPES,
    _STRICT_TYPES as _STRICT_TYPES, _TYPES as _TYPES, _UNSET, _VerifiedAddresses, _address_stream, _addresses,
    _async_input, _check_defaults, _codes, _dnsbl, _find_types as _find_types, _is_pipe as _is_pipe,
    _judges, _latency_options, _local_path, _matches, _number as _number, _pipe_block as _pipe_block,
    _pipe_text as _pipe_text, _post_scheme, _protocols, _provider_lists, _quality_limits, _report_pair as _report_pair,
    _report_uri as _report_uri, _results, _selected, _selected_uri as _selected_uri, _serve_filter, _serve_levels,
    _serve_protocols as _serve_protocols, _valid_metadata as _valid_metadata, _verified_types as _verified_types,
)
from .sources import (
    PrivateCollection as PrivateCollection, _FIELDS as _FIELDS, _CollectionReader, _CollectionView as _CollectionView,
    _Evidence as _Evidence, _RevisionGuard as _RevisionGuard, _check_post, _check_source,
    _checked_types as _checked_types, _database as _database, _evidence as _evidence,
    _judge_evidence as _judge_evidence, _profile_matches as _profile_matches, _proxy as _proxy, _read as _read,
    _read_source, _saved_judge as _saved_judge, _saved_post as _saved_post, _scopes, _tls_routes as _tls_routes,
    _valid_scope as _valid_scope,
)
from .cli import (
    _FORMATS as _FORMATS, _LOG_LEVELS as _LOG_LEVELS, _LOOPBACK, _Parser as _Parser,
    _ScriptArguments, _ScriptParser, _ScriptReport as _ScriptReport, _cli_source, _cli_types, _connection_value,
    _destination, _judge_option as _judge_option, _level_option as _level_option, _local_logger,
    _log_option as _log_option,
    _log_selection, _output_rows, _parser as _saved_parser, _post_option as _post_option, _provider_args, _render,
    _report, _save,
    _script_cli, _script_format, _source_options as _source_options, _split_directory, _ssl_option as _ssl_option,
    _workbench_directory as _workbench_directory, _write_stream,
)


_PIPE_SECONDS = 3
#: Client schemes per 0.3.2 for each confirmed protocol. CONNECT:25 carries neither.
_HTTP_PROTOCOLS = frozenset(('HTTP', 'CONNECT:80', 'SOCKS4', 'SOCKS5'))
_HTTPS_PROTOCOLS = frozenset(('HTTPS', 'SOCKS4', 'SOCKS5'))


class NoProxyError(Exception):
    """The local queue has no fresh, available result for the requested scheme."""


def _check_script_loop(loop):
    if loop is not None:
        try:
            current = asyncio.get_event_loop()
        except RuntimeError:
            raise BrokerError('wrong_loop') from None
        if loop is not current or current.is_closed():
            raise BrokerError('wrong_loop')


class _ScriptQueue(asyncio.Queue):
    """Keep the original loop argument local to the launched program."""

    def __init__(self, maxsize=0, *, loop=None):
        _check_script_loop(loop)
        super().__init__(maxsize)
        self.explicit_loop = loop


_QUEUE_TYPES = (asyncio.Queue, _ScriptQueue)


def _queue_loop(queue, loop):
    if type(queue) is _ScriptQueue and queue.explicit_loop is not None:
        if loop is not None and loop is not queue.explicit_loop:
            raise BrokerError('wrong_loop')
        return queue.explicit_loop
    return loop


def _script_globals():
    """Adapt only the entry script's import, never patch asyncio in the host."""
    import builtins

    def gather(*tasks, loop=None, return_exceptions=False):
        _check_script_loop(loop)
        return asyncio.gather(*tasks, return_exceptions=return_exceptions)

    local = ModuleType('asyncio')
    local.__dict__.update(vars(asyncio))
    local.Queue = _ScriptQueue
    local.gather = gather

    def script_import(name, globals=None, locals=None, fromlist=(), level=0):
        imported = builtins.__import__(name, globals, locals, fromlist, level)
        return local if imported is asyncio and name == 'asyncio' and not level else imported

    return {'__builtins__': dict(vars(builtins), __import__=script_import)}


class Geo(NamedTuple):
    code: str | None
    name: str | None = None

    # Legacy attribute access without changing the existing two-value tuple.
    region_code = region_name = city_name = None


@dataclass(frozen=True, slots=True, repr=False)
class Proxy:
    host: str
    port: int
    scheme: str
    geo: Geo
    avg_resp_time: float | None
    checked_at: float
    valid_until: float
    _checked_types: tuple[str, ...] = ()
    _working: bool = False
    _counts: tuple[int, int] | None = None
    _events: tuple[tuple[bool, float], ...] = ()
    _tls_routes: tuple[str, ...] = ()
    _judge: tuple[str, str] | tuple[str, str, str] | None = None
    _dnsbl: tuple[str, float] | None = None
    _post_digest: str | None = None
    _legacy_output: bool = False
    _http_level: str | None = None
    _unchecked: bool = False
    _live: bool = False

    @property
    def is_working(self):
        """Require a recorded successful transfer still within its saved lifetime."""
        return self._working and self.checked_at <= time.time() < self.valid_until

    @property
    def error_rate(self):
        if self._counts is None:
            return None
        requests, failed = self._counts
        return round(failed / requests, 2)

    @property
    def stat(self):
        if self._counts is None:
            return None
        requests, failed = self._counts
        return dict(requests=requests, errors=Counter(failed=failed) if failed else Counter())

    @property
    def priority(self):
        return self.error_rate, self.avg_resp_time

    def get_log(self):
        return tuple((self.scheme.upper(), 'passed' if ok else 'failed', seconds) for ok, seconds in self._events)

    @property
    def types(self):
        # Evidence-based calls expose only the requested, witnessed protocols.
        if self._unchecked:
            return {}
        return {name: self._http_level if name == 'HTTP' else None
                for name in (self._checked_types or (self.scheme.upper(),))}

    @property
    def schemes(self):
        # HTTP client schemes per 0.3.2, distinct from the endpoint URI scheme.
        types = self.types.keys()
        return tuple(name for name, protocols in (('HTTP', _HTTP_PROTOCOLS), ('HTTPS', _HTTPS_PROTOCOLS))
                     if types & protocols)

    @property
    def avgRespTime(self):
        return self.avg_resp_time

    @property
    def uri(self):
        host = f'[{self.host}]' if ':' in self.host else self.host
        return f'{self.scheme}://{host}:{self.port}'

    def __repr__(self):
        if not self._legacy_output:
            return object.__repr__(self)
        latency = '?' if self.avg_resp_time is None else f'{self.avg_resp_time:.2f}s'
        address = self.uri.partition('://')[2]
        types = ', '.join(f'{name}: {level}' if level else name for name, level in self.types.items())
        return f"<Proxy {self.geo.code or '?'} {latency} [{types}] {address}>"

    def __str__(self):
        return repr(self) if self._legacy_output else self.uri

    def as_json(self):
        if self._legacy_output:
            return dict(host=self.host, port=self.port,
                        geo=dict(country=dict(code=self.geo.code, name=self.geo.name),
                                 region=dict(code=None, name=None), city=None),
                        types=[dict(type=name, level=level or '') for name, level in self.types.items()],
                        avg_resp_time=self.avg_resp_time, error_rate=self.error_rate)
        item = dict(host=self.host, port=self.port, scheme=self.scheme, country=self.geo.code,
                    avg_resp_time=self.avg_resp_time, checked_at=self.checked_at, valid_until=self.valid_until)
        if self._unchecked:
            # A directory listing is not a check. The queue alone uses its internal lifetime.
            item.update(checked_at=None, valid_until=None)
        if self._checked_types:
            item['types'] = self.types
        return item


class ProxyPool:
    """One local queue selection shared by concurrent HTTP(S) consumers.

    A normal get reads through the final marker. Inside "async with",
    one scoped reader wakes waiting consumers as checked rows arrive.
    Both paths prefer returned results over as yet unused ones.
    """

    def __init__(self, proxies, min_req_proxy=5, max_error_rate=0.5, max_resp_time=8):
        from proxy_workbench.gateway.rotation.broker_limits import Limits

        if type(proxies) not in _QUEUE_TYPES:
            raise BrokerError('invalid_queue')
        try:
            self._limits = Limits.parse({'min_req_proxy': min_req_proxy, 'max_error_rate': max_error_rate,
                                         'max_resp_time': max_resp_time})
        except ValueError:
            raise BrokerError('invalid_limits') from None
        self._proxies = proxies
        self._reader = asyncio.Lock()
        self._pending = deque()
        self._ready = []
        self._borrowed = {}
        self._complete = False
        self._pump = None
        self._changed = None
        self._closed = False
        self._invalid = False
        self._received = 0

    def _check_scope(self):
        """A temporary import additionally requires its original open session."""

    def _check_open(self):
        self._check_scope()
        if self._closed:
            raise BrokerError('scope_closed')
        if self._invalid:
            raise BrokerError('invalid_results')

    async def __aenter__(self):
        self._check_open()
        _check_script_loop(_queue_loop(self._proxies, None))
        if self._pump is not None or self._reader.locked() or self._complete or self._pending:
            raise BrokerError('queue_busy')
        self._changed = asyncio.Event()
        self._pump = asyncio.create_task(self._receive())
        return self

    async def __aexit__(self, kind, value, tb):
        self._closed = True
        self._changed.set()
        try:
            if not self._pump.done():
                self._pump.cancel()
            result, = await asyncio.gather(self._pump, return_exceptions=True)
            # A bounded writer may have just queued the final item and
            # sentinel. Acknowledge only this selection, never a later one.
            while not self._complete and not self._proxies.empty():
                self._accept(self._proxies.get_nowait())
            if kind is None:
                if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
                    raise result
                if self._invalid:
                    raise BrokerError('invalid_results')
        finally:
            self._pump = None
            self._pending.clear()
            self._ready.clear()
            self._borrowed.clear()

    def _accept(self, row):
        self._proxies.task_done()
        self._check_scope()
        if row is None:
            self._complete = True
            return
        # Limit the total selection, even if clients return each result
        # before the next arrives. Keep draining a bounded producer on error.
        self._received += 1
        if type(row) is not Proxy or self._received > personal.MAX_ROWS:
            self._invalid = True
            self._pending.clear()
        if not self._invalid and not self._closed:
            self._pending.append(row)

    async def _receive(self):
        try:
            while not self._complete:
                self._accept(await self._proxies.get())
                self._changed.set()
        finally:
            self._changed.set()

    def _next(self, scheme):
        now = time.time()
        for index, row in enumerate(self._ready):
            if scheme in row.schemes and row.checked_at <= now < row.valid_until:
                self._borrowed[id(row)] = self._ready.pop(index)
                return row
        while self._pending:
            row = self._pending.popleft()
            if not row.checked_at <= now < row.valid_until:
                continue
            if scheme in row.schemes:
                self._borrowed[id(row)] = row
                return row
            # The original pool also applies its reuse thresholds to
            # skipped entries before offering them for another scheme.
            self._retain(row)
        return None

    async def get(self, scheme):
        self._check_open()
        _check_script_loop(_queue_loop(self._proxies, None))
        if type(scheme) is not str or not scheme.isascii() or scheme.upper() not in ('HTTP', 'HTTPS'):
            raise BrokerError('invalid_filter')
        scheme = scheme.upper()
        if self._pump is not None:
            # One reader, any number of waiters. An absent protocol must
            # never monopolise the lock while another protocol is ready.
            while True:
                self._check_open()
                if self._pump.done():
                    self._pump.result()
                row = self._next(scheme)
                if row is not None:
                    return row
                if self._complete:
                    raise NoProxyError('No more available proxies')
                self._changed.clear()
                await self._changed.wait()

        async with self._reader:
            # Keep partial input across cancellation. Only this consumer
            # acknowledges the marker, regardless of the number of callers.
            self._check_scope()
            while not self._complete:
                self._accept(await self._proxies.get())
                self._check_open()
            result = self._next(scheme)
            if result is None:
                raise NoProxyError('No more available proxies')
            return result

    def put(self, proxy):
        """Return this pool's exact borrowed result at most once."""
        self._check_open()
        if type(proxy) is not Proxy or self._borrowed.pop(id(proxy), None) is not proxy:
            raise BrokerError('invalid_proxy')
        if not proxy.checked_at <= time.time() < proxy.valid_until:
            return
        self._retain(proxy)
        if self._pump is not None:
            self._changed.set()

    def _retain(self, proxy):
        limits = self._limits
        # A Fresh export has no request/error history. Never invent requests
        # to reach the minimum or turn an unknown error rate into zero.
        if (proxy._counts is not None and proxy._counts[0] >= limits.min_req_proxy
                and (proxy.error_rate > limits.max_error_rate or proxy.avg_resp_time is None
                     or proxy.avg_resp_time > limits.max_resp_time)):
            return
        insort(self._ready, proxy, key=lambda row: tuple(float('inf') if val is None else val for val in row.priority))


def _read_bytes(file):
    try:
        return read_export(_local_path(file))
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_file') from None


class PersonalLease:
    """A temporary view of a live personal port. The owner retains the listener."""

    def __init__(self, port, seconds, *, timeout=3, max_conn=200, verify_ssl=False, post=False, max_resp_time=None):
        self._verify_ssl = verify_ssl
        self._post = post
        self._post_ceiling = max_resp_time
        self._port = port
        self._loop = asyncio.get_running_loop()
        self._deadline = self._loop.time() + seconds
        self._binding = None
        self._closed = asyncio.Event()
        self._writers = set()
        self._timeout = timeout
        self._max_conn = max_conn
        self._connections = 0
        self._reason = None

    def _finish(self, reason):
        if self._closed.is_set():
            return
        self._reason = reason
        self._binding = None
        self._closed.set()
        for writer in self._writers:
            try:
                writer.transport.abort()
            except (OSError, RuntimeError):
                pass
        self._writers.clear()

    def close(self):
        """Stop this handoff only. Run on the producer's asyncio loop."""
        self._finish('stopped')

    async def wait_closed(self):
        await self._closed.wait()
        return self._reason

    @property
    def active(self):
        if self._closed.is_set() or self._binding is None:
            return False
        if self._loop.time() >= self._deadline:
            self._finish('expired')
            return False
        try:
            # Cheap identity check at each address read, between full probes.
            self._binding._live()
        except Exception:
            self._finish('gateway_changed')
            return False
        return True

    def _require_active(self):
        if not self.active:
            raise BrokerError(self._reason or 'gateway_unavailable')

    @property
    def host(self):
        self._require_active()
        return _LOOPBACK

    @property
    def port(self):
        self._require_active()
        return self._port

    @property
    def scheme(self):
        return 'http'

    def __str__(self):
        return f'http://{self.host}:{self.port}'

    async def _attach(self, app):
        # Snapshot before yielding. A replacement on the same numeric port
        # during initial admission must not become the selected listener.
        from proxy_workbench.network.system_proxy_gateway import _Selection
        desk = getattr(app, 'personal', None)
        if not isinstance(desk, personal.PersonalDesk):
            raise BrokerError('gateway_unavailable')
        runner = desk.listener
        if runner is None or runner.port != self._port:
            raise BrokerError('gateway_unavailable')
        try:
            binding = await asyncio.to_thread(_Selection, app, True)
        except Exception:
            raise BrokerError('gateway_unavailable') from None
        if self._closed.is_set():
            return
        if binding._owner is not desk or binding._runner is not runner or binding.port != self._port:
            raise BrokerError('gateway_changed')
        self._binding = binding
        await self._refresh()

    async def _refresh(self):
        # Reuse the owner's local loop heartbeat, access revision, freshness,
        # grant, denylist and budget checks. No outbound health request.
        self._require_active()
        try:
            await asyncio.to_thread(self._binding.probe, self._port)
        except Exception:
            self._finish('gateway_unavailable')
        self._require_active()
        if self._verify_ssl or self._post:
            from proxy_workbench.proxies.own import post as personal_post, tls as personal_tls
            desk = self._binding._owner

            def permitted(row):
                if self._post:
                    return personal_post.matches(desk, row, self._post_ceiling)
                return personal_tls.matches(desk, row)

            if not await asyncio.to_thread(self._matches_account, permitted):
                self._finish('account_filter_mismatch')
            self._require_active()

    def _matches_account(self, matches):
        from proxy_workbench.network.system_proxy_gateway import _locked
        binding = self._binding
        if binding is None:
            return False
        try:
            with _locked(binding._lock):
                binding._live()
                runner, service = binding._runner, binding._service
                for item in binding._owner._items(access_ids=(runner.access_id,)):
                    if (item['storage'] == runner.storage and item['proxy'] == service.endpoint.canonical
                            and item['revision'] == service.access.access_revision):
                        return matches(item)
        except Exception:
            pass
        raise BrokerError('gateway_unavailable') from None

    @asynccontextmanager
    async def connection(self):
        """Open only the pinned loopback socket. Release no bytes before revalidation."""
        if asyncio.get_running_loop() is not self._loop:
            raise BrokerError('wrong_loop')
        self._require_active()
        if self._connections >= self._max_conn:
            raise BrokerError('connection_limit')
        # Reserve before the first await so concurrent opens also count.
        self._connections += 1
        writer = None
        try:
            try:
                async with asyncio.timeout_at(min(self._deadline, self._loop.time() + self._timeout)):
                    await self._refresh()
                    reader, writer = await asyncio.open_connection(_LOOPBACK, self._port, family=socket.AF_INET)
                    self._writers.add(writer)
                    if writer.get_extra_info('peername') != (_LOOPBACK, self._port):
                        raise OSError
                    # The port could have been reused while connect was pending.
                    await self._refresh()
            except (OSError, RuntimeError):
                self._finish('gateway_unavailable')
                raise BrokerError(self._reason) from None
            yield reader, writer
        finally:
            self._connections -= 1
            if writer is not None:
                self._writers.discard(writer)
                writer.close()


async def _put_fresh(queue, row):
    now = time.time()
    if row.checked_at <= now < row.valid_until:
        try:
            async with asyncio.timeout(row.valid_until - now):
                await queue.put(row)
                return True
        except TimeoutError:
            pass
    return False


async def _legacy_rows(proxies):
    """Drain one saved queue and acknowledge its marker, including on a bounded queue."""
    if type(proxies) not in _QUEUE_TYPES:
        raise BrokerError('invalid_queue')
    rows = []
    while True:
        row = await proxies.get()
        proxies.task_done()
        if row is None:
            now = time.time()
            # A long live search reports everything it has just found, as in 0.3.2. Saved evidence must be fresh.
            return _output_rows((p for p in rows if p._live or p.checked_at <= now < p.valid_until), True)
        if type(row) is not Proxy or not row._live and len(rows) >= personal.MAX_ROWS:
            raise BrokerError('invalid_results')
        rows.append(row)


def _summary(rows):
    """Count local results only. Never retain addresses or infer check outcomes."""
    return dict(selected=len(rows),
                by_scheme=Counter(row.scheme for row in rows),
                by_country=Counter(row.geo.code or 'unknown' for row in rows),
                with_latency=sum(row.avg_resp_time is not None for row in rows))


def _count(counts, row):
    counts['selected'] += 1
    counts['by_scheme'][row.scheme] += 1
    counts['by_country'][row.geo.code or 'unknown'] += 1
    counts['with_latency'] += row.avg_resp_time is not None


def _public_search(timeout, max_conn, max_tries, judges, providers, verify_ssl, concurrent, attempts, data=None):
    """Live settings from the 0.3.2 constructor. TLS to a judge is verified with or without verify_ssl."""
    from .directories import PublicSearch

    if type(verify_ssl) is not bool:
        raise BrokerError('unsupported_mode')
    return PublicSearch(timeout, max_conn if concurrent is _UNSET else concurrent,
                        max_tries if attempts is _UNSET else attempts, judges, providers, data)


class _QueueProducer:
    """One running call per broker, with one completion marker per consumer."""

    _stats = None
    _producer = None
    _public = None

    @property
    def _proxies(self):
        """0.3.2 scripts sometimes pass the broker-created queue to ProxyPool."""
        return self.queue

    def _set_consumers(self, consumers, personal):
        # Even with no readers left, stop/cancel must fit every end marker
        # without spawning a background task or waiting for more queue space.
        if (type(consumers) is not int or not 1 <= consumers <= 100
                or self.queue.maxsize > 0 and consumers > self.queue.maxsize
                or personal and consumers != 1):
            raise BrokerError('invalid_consumers')
        self._consumers = consumers
        self._by_address = {}

    @property
    def unique_proxies(self):
        """First delivered row per host and port in the last completed selection."""
        if self._stats is None:
            return {}
        now = time.time()
        return {key: row for key, row in self._by_address.items() if row.checked_at <= now < row.valid_until}

    def _withdraw(self):
        self._by_address.clear()
        # Only the dedicated queue's pending items belong to this producer.
        # A marker that has already reached its consumer must not be repeated.
        while not self.queue.empty():
            if self.queue.get_nowait() is None:
                self._sent -= 1
            self.queue.task_done()
        for _ in range(self._sent, self._consumers):
            self.queue.put_nowait(None)

    async def _unsupported(self):
        raise BrokerError('unsupported_mode')

    async def _run(self, publish):
        if self._producer is not None or not self.queue.empty():
            raise BrokerError('queue_busy')
        self._stats = None
        self._by_address.clear()
        self._counts = _summary(())
        self._sent = 0

        async def produce():
            if self._loop is not None and self._loop is not asyncio.get_running_loop():
                raise BrokerError('wrong_loop')
            cursor = await publish()
            for _ in range(self._consumers):
                await self.queue.put(None)
                self._sent += 1
            self._stats = self._counts
            return cursor

        self._producer = asyncio.create_task(produce())
        try:
            return await self._producer
        except asyncio.CancelledError:
            self._withdraw()
            if asyncio.current_task().cancelling():
                raise
        except Exception:
            self._withdraw()
            raise
        finally:
            self._producer = None

    async def _deliver(self, rows):
        for row in rows:
            if await _put_fresh(self.queue, row):
                # 0.3.2 keys ignore the scheme. Keep the queue URI-based and
                # never merge protocol evidence from different measurements.
                self._by_address.setdefault((row.host, row.port), row)
                _count(self._counts, row)
            # Even an unbounded consumer must have an opportunity to stop.
            await asyncio.sleep(0)

    async def _stream(self, reader, protocols, regions, limit, maximum, selection, strict, *,
                      launch=None, fastest=False, destination=None, format=None, verified_types=False,
                      legacy_output=False, dnsbl=None, levels=None, post=False):
        def select(rows):
            rows = (row for row in rows if _selected(row, self._providers))
            matches = _matches(rows, protocols, regions, remaining, maximum, fastest, selection,
                               strict=strict, launch=launch,
                               verified_types=verified_types or self._judges is not None or dnsbl is not None or post,
                               verify_ssl=self._verify_ssl, judges=self._judges, dnsbl=dnsbl, levels=levels)
            return _output_rows(matches, legacy_output)

        ordered = fastest or destination is not None
        collected = []
        remaining = limit or personal.MAX_ROWS
        async for rows in reader.batches(dnsbl, levels, _post_scheme(post, self._verify_ssl)):
            if ordered:
                # A global order and atomic file publication require the full selection.
                collected.extend(rows)
                collected.sort(key=lambda row: (-row.valid_until, row.uri))
                del collected[personal.MAX_ROWS:]
                continue
            await self._deliver(select(rows))
            remaining = (limit or personal.MAX_ROWS) - self._counts['selected']
            if not remaining:
                return
        if ordered:
            matches = select(collected)
            if destination:
                await asyncio.to_thread(_save, destination, _render(matches, format, legacy_output=legacy_output))
            await self._deliver(matches)

    def show_stats(self, verbose=False, **options):
        """Print aggregate counts for the most recent completed find or grab."""
        if options:
            if options.keys() != {'full'} or verbose is not False:
                raise BrokerError('unsupported_mode')
            verbose = options['full']
        if type(verbose) is not bool:
            raise BrokerError('unsupported_mode')
        if self._stats is None:
            raise BrokerError('stats_unavailable')
        print(json.dumps(self._stats if verbose else dict(selected=self._stats['selected']), sort_keys=True))


class Broker(_QueueProducer):
    """One local producer. Consume the supplied asyncio.Queue through its None marker."""

    def __init__(self, queue=None, timeout=8, max_conn=200, max_tries=3, judges=None, providers=None,
                 verify_ssl=False, loop=None, *, file=None, app=None, source=None, confirm_owner=False,
                 consumers=1, max_concurrent_conn=_UNSET, attempts_conn=_UNSET, public=False, workbench_data=None):
        if public is not False:
            # Live settings apply to real connections, so any 0.3.2 value within bounds is meaningful.
            if public is not True or any(value is not None for value in (file, app, source)):
                raise BrokerError('invalid_source')
            self._public = _public_search(timeout, max_conn, max_tries, judges, providers, verify_ssl,
                                          max_concurrent_conn, attempts_conn, workbench_data)
            timeout, max_conn, judges, providers = 8, 200, None, None
        elif workbench_data is not None:
            raise BrokerError('invalid_source')
        else:
            _check_defaults(timeout, max_conn, max_tries, judges, verify_ssl,
                            max_concurrent_conn=max_concurrent_conn, attempts_conn=attempts_conn,
                            personal=app is not None, streams=app is not None and queue is not None)
        if queue is None and app is None:
            queue = asyncio.Queue()
        if not isinstance(queue, asyncio.Queue):
            raise BrokerError('invalid_queue')
        if app is None and self._public is None:
            _check_source(file, source, confirm_owner)
        elif file is not None or source is not None:
            raise BrokerError('invalid_source')
        if verify_ssl and source is None and app is None and self._public is None:
            raise BrokerError('unsupported_mode')
        self._verify_ssl = verify_ssl
        self._judges = _judges(judges, source)
        self._source = source
        self._providers = _provider_lists(providers)
        self._timeout = min(timeout, 3)
        self._max_conn = max_conn
        self._loop = _queue_loop(queue, loop)
        self.queue = queue
        self._set_consumers(consumers, app is not None)
        self.file = file
        self._app = app
        self._lease = None
        self._selection = None

    async def find(self, types=None, countries=None, limit=0, *, page_size=None, cursor=None,
                   max_latency_ms=None, sort=None, data=None, strict=False, outfile=None, format=None,
                   post=False, dnsbl=None):
        """Return the next cursor after the queue marker, or None when complete."""
        if self._app is not None:
            raise BrokerError('file_required')
        if self._public is not None:
            return await self._run(lambda: self._public.publish(
                self._deliver, check=True, types=types, data=data, countries=countries, post=post, strict=strict,
                dnsbl=dnsbl, limit=limit, max_latency_ms=max_latency_ms, sort=sort, page_size=page_size,
                cursor=cursor, outfile=outfile, format=format))

        async def publish():
            _check_post(post, self._source, self._verify_ssl)
            zones = _dnsbl(dnsbl, self._source)
            destination = _destination(outfile, format, page_size)
            if (self._source is not None and page_size is None and cursor is None
                    and sort is None and destination is None):
                if type(limit) is not int or not 0 <= limit <= personal.MAX_ROWS:
                    raise BrokerError('invalid_limit')
                verified = self._judges is not None or zones is not None or post
                protocols, levels = _protocols(types, strict, self._source, verified, self._verify_ssl,
                                               self._judges)
                regions = _codes(countries, countries=True)
                maximum, _ = _latency_options(max_latency_ms, sort)
                inputs = await _async_input(data)
                selection = await asyncio.to_thread(_addresses, inputs, required=protocols if strict else None,
                                                    verified=self._verify_ssl or verified)
                reader = _CollectionReader(self._source)
                try:
                    await self._stream(reader, protocols, regions, limit, maximum, selection, strict,
                                       dnsbl=zones, levels=levels, post=post)
                finally:
                    await asyncio.shield(asyncio.wrap_future(reader.close()))
                return None
            rows, next_cursor = await asyncio.to_thread(
                _results, self.file, types, countries, limit, page_size, cursor, source=self._source,
                max_latency_ms=max_latency_ms, sort=sort, data=await _async_input(data), strict=strict,
                providers=self._providers, details=True, verify_ssl=self._verify_ssl, judges=self._judges,
                dnsbl=zones, post=post)
            if destination:
                # Publish before queue delivery, so an output failure releases no rows.
                await asyncio.to_thread(_save, destination, _render(rows, format, page_size, next_cursor))
            await self._deliver(rows)
            return next_cursor

        return await self._run(publish)

    async def grab(self, *args, **options):
        """Accept legacy grab(countries, limit) as well as Workbench scheme-first calls."""
        if self._public is not None:
            names = ('countries', 'limit') if len(args) < 3 else ()
            if len(args) > len(names) or options.keys() & set(names[:len(args)]):
                return await self._run(self._unsupported)
            options.update(zip(names, args))
            return await self._run(lambda: self._public.publish(self._deliver, check=False, **options))
        if options.get('dnsbl') is not None or options.get('post', False) is not False:
            return await self._run(self._unsupported)
        if len(args) == 1 and 'countries' not in options or len(args) == 2 and type(args[1]) is int:
            try:
                _codes(args[0], countries=True)
            except BrokerError:
                pass
            else:
                if len(args) == 2:
                    return await self.find(countries=args[0], limit=args[1], **options)
                return await self.find(countries=args[0], **options)
        return await self.find(*args, **options)

    def stop(self):
        """End a queue producer or lease without stopping the owner's gateway."""
        if self._producer is not None:
            self._producer.cancel()
        if self._lease is not None:
            self._lease.close()

    async def serve(self, host=_LOOPBACK, port=None, limit=100, *, types=None, countries=None, seconds=300,
                    max_resp_time=None, prefer_connect=_UNSET, backlog=None, max_tries=1,
                    min_req_proxy=None, max_error_rate=None, http_allowed_codes=None,
                    post=False, strict=False, dnsbl=None, data=None, judges=None):
        """Publish one bounded personal lease, monitor its owner, then signal None.

        An HTTP level in `types` and `dnsbl` zones are measured now, through the
        running listener and with DNS queries, before the lease is published.
        """
        if self._lease is not None or not self.queue.empty() or type(self.queue) not in _QUEUE_TYPES:
            raise BrokerError('queue_busy')
        lease = None
        published = False
        try:
            if self._app is None:
                raise BrokerError('app_required')
            if self._loop is not None and self._loop is not asyncio.get_running_loop():
                raise BrokerError('wrong_loop')
            if type(host) is not str or host != _LOOPBACK or type(port) is not int or not 1 <= port <= 65535:
                raise BrokerError('invalid_listener')
            if type(seconds) is not int or not 1 <= seconds <= 900:
                raise BrokerError('invalid_lifetime')
            if (prefer_connect is not _UNSET and type(prefer_connect) is not bool
                    or backlog is not None and (type(backlog) is not int or not 1 <= backlog <= 100)
                    or type(post) is not bool):
                raise BrokerError('unsupported_mode')
            types, levels = _serve_levels(types, prefer_connect)
            screen = _account_screen(levels, dnsbl, judges)
            limits = _quality_limits(min_req_proxy, max_error_rate, http_allowed_codes, max_resp_time, max_tries)
            lease = self._lease = PersonalLease(port, seconds, timeout=self._timeout, max_conn=self._max_conn,
                                               verify_ssl=self._verify_ssl, post=post, max_resp_time=max_resp_time)
            try:
                async with asyncio.timeout_at(lease._deadline):
                    if self._selection is None:
                        await lease._attach(self._app)
                    else:
                        # Keep the original witnesses through publication and monitoring.
                        lease._binding = self._selection
                        await lease._refresh()
                    # Pin the original listener before awaiting a pipe or
                    # worker. Recheck that same listener after reading.
                    addresses = None
                    if data is not None and lease.active:
                        addresses = await asyncio.to_thread(_addresses, await _async_input(data), personal_port=True)
                        if not addresses:
                            raise BrokerError('unsupported_mode')
                        await lease._refresh()
                    matches = _serve_filter(types, countries, limit, max_resp_time, prefer_connect=prefer_connect,
                                            strict=strict, addresses=addresses, providers=self._providers)
                    if lease.active:
                        # The owner alone configures the socket before binding it.
                        # A script may require matching settings, never alter them.
                        service = lease._binding._service
                        if (service.attempts != 1 or getattr(lease._binding._runner, 'broker_limits', None) != limits
                                or backlog is not None and lease._binding._runner.backlog != backlog
                                or prefer_connect is not _UNSET and service._prefer_connect is not prefer_connect):
                            raise BrokerError('unsupported_mode')
                    filters = (types, countries, max_resp_time, addresses, self._providers)
                    if (lease.active and any(value is not None for value in filters)
                            and not await asyncio.to_thread(lease._matches_account, lambda item: matches(item)
                                                            and (screen is None or screen.accepts(item['proxy'])))):
                        raise BrokerError('account_filter_mismatch')
                    if lease.active and screen is not None:
                        await screen.lease(lease)
                        await lease._refresh()
                    if lease.active:
                        if not self.queue.empty():
                            raise BrokerError('queue_busy')
                        self.queue.put_nowait(lease)
                        published = True
                    next_probe = lease._loop.time() + 2
                    while lease.active:
                        try:
                            await asyncio.wait_for(lease.wait_closed(), timeout=.25)
                        except TimeoutError:
                            if lease._loop.time() >= next_probe:
                                await lease._refresh()
                                next_probe = lease._loop.time() + 2
            except TimeoutError:
                lease._finish('expired')
            except BrokerError as exc:
                lease._finish(str(exc))
            except asyncio.CancelledError:
                lease._finish('cancelled')
                raise
            if lease._reason not in ('expired', 'stopped'):
                raise BrokerError(lease._reason or 'gateway_unavailable')
            return lease._reason
        finally:
            if lease is not None:
                lease.close()
                self._lease = None
            # A dedicated one-slot queue must also terminate when the consumer
            # never started. Withdraw our unclaimed, now-invalid lease first.
            if published and not self.queue.empty():
                item = self.queue.get_nowait()
                self.queue.task_done()
                if item is not lease:
                    self.queue.put_nowait(item)
            if self.queue.empty():
                self.queue.put_nowait(None)


def _account_screen(levels, dnsbl, judges):
    """Live requirements of one serve call, or None when it names neither a level nor a zone."""
    if levels is None and dnsbl is None and judges is None:
        return None
    from .directories import AccountScreen
    try:
        return AccountScreen(levels, _dnsbl(dnsbl, True), judges)
    except BrokerError:
        raise BrokerError('unsupported_mode') from None


def _personal_session(app, port):
    from proxy_workbench.network.system_proxy_gateway import select
    if type(port) is not int or not 1 <= port <= 65535:
        raise BrokerError('invalid_listener')
    desk = getattr(app, 'personal', None)
    if not isinstance(desk, personal.PersonalDesk):
        raise BrokerError('gateway_unavailable')
    runner = desk.listener
    if getattr(runner, 'port', None) != port:
        raise BrokerError('gateway_unavailable')
    try:
        selection = select(app)
    except Exception:
        raise BrokerError('gateway_unavailable') from None
    if selection._owner is not desk or selection._runner is not runner or selection.port != port:
        raise BrokerError('gateway_changed')

    def make_broker(queue, timeout, max_conn):
        broker = Broker(queue, timeout=timeout, max_conn=max_conn, app=app)
        broker._selection = selection
        return broker

    return make_broker


@contextmanager
def local_proxybroker(*, file=None, source=None, app=None, port=None, confirm_owner=False,
                      max_latency_ms=None, sort=None, data=None, verified_types=False, legacy_output=False,
                      verify_ssl=False, judges=None, post=False, public=False, workbench_data=None):
    """Temporarily provide 'import proxybroker' for a trusted, single-process script."""
    if confirm_owner is not True:
        raise BrokerError('owner_confirmation_required')
    if type(legacy_output) is not bool or legacy_output and app is not None:
        raise BrokerError('unsupported_mode')
    if public is not False:
        if (public is not True or verified_types is not False or type(post) is not bool
                or any(value is not None for value in (file, source, app, port, max_latency_ms, sort, data))):
            raise BrokerError('unsupported_mode')
        # Refuse bad launch settings before the script starts.
        _public_search(8, 200, 3, judges, None, verify_ssl, _UNSET, _UNSET, workbench_data)
        live_judges, live_post, judges, post, verify_ssl = judges, post, None, False, False
    elif workbench_data is not None:
        raise BrokerError('invalid_source')
    require_ssl = verify_ssl
    require_post = post
    _check_post(post, source, verify_ssl)
    required_judges = _judges(judges, source)
    if (type(verified_types) is not bool or type(require_ssl) is not bool
            or (verified_types or require_ssl and app is None) and source is None):
        raise BrokerError('unsupported_mode')
    if any(key == 'proxybroker' or key.startswith('proxybroker.') for key in sys.modules.copy()):
        raise BrokerError('module_in_use')
    closed = False
    approved_port = port
    make_broker = None
    reader = None
    if app is not None:
        if file is not None or source is not None:
            raise BrokerError('invalid_source')
        if any(value is not None for value in (max_latency_ms, sort, data)):
            raise BrokerError('unsupported_mode')
        make_broker = _personal_session(app, port)
    elif not public:
        if port is not None:
            raise BrokerError('invalid_source')
        # Pin only the authorised results already fresh at entry. Neither replacing
        # the file nor waiting for a future observation can add more addresses.
        _check_source(file, source, confirm_owner)
        ceiling, ordered = _latency_options(max_latency_ms, sort)
        addresses = _addresses(data, verified=verified_types or require_ssl or require_post)
        verified_addresses = addresses
        if source is not None and addresses is not None and not (verified_types or require_ssl or require_post):
            # A script can request TLS or a judge at construction. Preserve launch-time
            # protocol hints even when the host did not enable verified types.
            verified_addresses = (_addresses(data, verified=True, launch=True)
                             if type(data) in (tuple, list, set, frozenset) else _VerifiedAddresses(addresses, {}))
        if source is not None:
            reader = _CollectionReader(source)
            try:
                reader.worker.submit(reader.pin, _post_scheme(require_post, require_ssl)).result()
            except BaseException:
                reader.close().result()
                raise
        else:
            _, rows = _read_source(file, source)
            now = time.time()
            snapshot = tuple(row for row in rows if _selected(row, addresses) and row.checked_at <= now < row.valid_until
                             and (ceiling is None or row.avg_resp_time is not None and row.avg_resp_time <= ceiling))
    module = ModuleType('proxybroker')
    active = set()
    brokers = WeakSet()

    class Broker(_QueueProducer):
        def __init__(self, queue=None, timeout=8, max_conn=200, max_tries=3, judges=None, providers=None,
                     verify_ssl=False, loop=None, *, consumers=1, max_concurrent_conn=_UNSET,
                     attempts_conn=_UNSET, **options):
            if public:
                # Judges approved at launch replace the script's own list, whose public pages may be long gone.
                self._public = _public_search(timeout, max_conn, max_tries,
                                              judges if live_judges is None else live_judges, providers,
                                              verify_ssl, max_concurrent_conn, attempts_conn, workbench_data)
                timeout, max_conn, max_tries, judges, providers, verify_ssl = 8, 200, 3, None, None, False
                max_concurrent_conn = attempts_conn = _UNSET
            _check_defaults(timeout, max_conn, max_tries, judges, verify_ssl,
                            max_concurrent_conn=max_concurrent_conn, attempts_conn=attempts_conn,
                            personal=approved_port is not None, streams=approved_port is not None and queue is not None)
            if verify_ssl and source is None and approved_port is None:
                raise BrokerError('unsupported_mode')
            self._verify_ssl = verify_ssl or require_ssl
            # The command wrapper only asks whether levels can be judged at all.
            self._judges = () if public else _judges(judges, source)
            if required_judges is not None:
                self._judges = required_judges if self._judges is None else required_judges & self._judges
            self._sync = queue is None and approved_port is not None
            self._monitor = None
            if queue is None:
                queue = asyncio.Queue()
            if type(queue) not in _QUEUE_TYPES:
                raise BrokerError('invalid_queue')
            if options:
                raise BrokerError('unsupported_mode')
            self._providers = _provider_lists(providers)
            self._timeout = timeout
            self._max_conn = max_conn
            self.queue = queue
            self._set_consumers(consumers, approved_port is not None)
            self._loop = _queue_loop(queue, loop)
            self._producer = None
            self._server = None
            brokers.add(self)

        def _check_call(self):
            if self._producer is not None or self._server is not None or not self.queue.empty():
                raise BrokerError('queue_busy')
            if closed or sys.modules.get('proxybroker') is not module:
                for _ in range(self._consumers):
                    self.queue.put_nowait(None)
                raise BrokerError('scope_closed')
            if self._loop is not None and self._loop is not asyncio.get_running_loop():
                self._by_address.clear()
                for _ in range(self._consumers):
                    self.queue.put_nowait(None)
                raise BrokerError('wrong_loop')

        async def find(self, types=None, data=None, countries=None, post=False, strict=False, dnsbl=None,
                       limit=0, *, max_latency_ms=None, sort=None, outfile=None, format=None, **options):
            self._check_call()

            async def publish():
                if make_broker is not None or options:
                    raise BrokerError('unsupported_mode')
                if public:
                    return await self._public.publish(
                        self._deliver, check=True, types=types, data=data, countries=countries,
                        post=live_post or post, strict=strict, dnsbl=dnsbl, limit=limit,
                        max_latency_ms=max_latency_ms, sort=sort, outfile=outfile, format=format,
                        legacy_output=legacy_output)
                _check_post(post, source, self._verify_ssl)
                saved_post = require_post or post
                if type(limit) is not int or limit < 0 or source is not None and limit > personal.MAX_ROWS:
                    raise BrokerError('invalid_limit')
                zones = _dnsbl(dnsbl, source)
                verified = verified_types or self._judges is not None or zones is not None or saved_post
                protocols, levels = _protocols(types, strict, source, verified, self._verify_ssl, self._judges)
                regions = _codes(countries, countries=True)
                inputs = await _async_input(data)
                selection = await asyncio.to_thread(_addresses, inputs, required=protocols if strict else None,
                                                    verified=verified or self._verify_ssl)
                maximum, fastest = _latency_options(max_latency_ms, sort)
                destination = _destination(outfile, format)
                if reader is not None:
                    if ceiling is not None:
                        maximum = min(ceiling, maximum) if maximum is not None else ceiling
                    return await self._stream(reader, protocols, regions, limit, maximum, selection, strict,
                                              launch=verified_addresses if verified or self._verify_ssl else addresses,
                                              fastest=fastest or ordered,
                                              destination=destination, format=format, verified_types=verified_types,
                                              legacy_output=legacy_output, dnsbl=zones, levels=levels, post=saved_post)
                rows = (row for row in snapshot if _selected(row, self._providers))
                matches = _matches(rows, protocols, regions, limit, maximum, fastest or ordered, selection, strict=strict)
                matches = _output_rows(matches, legacy_output)
                if destination:
                    await asyncio.to_thread(_save, destination, _render(matches, format, legacy_output=legacy_output))
                await self._deliver(matches)

            active.add(self)
            try:
                return await self._run(publish)
            finally:
                active.discard(self)

        async def grab(self, countries=None, limit=0, *, types=None, **options):
            if public:
                self._check_call()
                active.add(self)
                try:
                    return await self._run(lambda: self._public.publish(
                        self._deliver, check=False, types=types, countries=countries, limit=limit,
                        legacy_output=legacy_output, **options))
                finally:
                    active.discard(self)
            if options.get('dnsbl') is not None or options.get('post', False) is not False:
                self._check_call()
                return await self._run(self._unsupported)
            await self.find(types, countries=countries, limit=limit, **options)

        def stop(self):
            if self._producer is not None:
                self._producer.cancel()
            if self._server is not None:
                self._server.stop()
            task = self._monitor
            if task is not None and not task.get_loop().is_running():
                self._monitor = None
                active.discard(self)
                try:
                    if task.done():
                        task.result()
                    else:
                        task.get_loop().run_until_complete(task)
                finally:
                    if not self.queue.empty():
                        self.queue.get_nowait()
                        self.queue.task_done()

        def serve(self, host=_LOOPBACK, port=approved_port, limit=100, *, types=None, countries=None,
                  seconds=300, max_resp_time=None, prefer_connect=_UNSET, backlog=None, max_tries=1,
                  min_req_proxy=None, max_error_rate=None, http_allowed_codes=None,
                  post=False, strict=False, dnsbl=None, data=None, judges=None, **options):
            arguments = dict(host=host, port=port, limit=limit, types=types, countries=countries, seconds=seconds,
                             max_resp_time=max_resp_time, prefer_connect=prefer_connect, backlog=backlog,
                             min_req_proxy=min_req_proxy, max_error_rate=max_error_rate,
                             http_allowed_codes=http_allowed_codes, max_tries=max_tries, post=post, strict=strict,
                             dnsbl=dnsbl, data=data, judges=judges)
            if not self._sync:
                return self._serve(arguments, options)
            # Legacy scripts call serve() before loop.run_until_complete(),
            # without a queue. Wait for admission before handing control back.
            if self._monitor is not None or not self.queue.empty():
                raise BrokerError('queue_busy')
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                pass
            else:
                raise BrokerError('wrong_loop')
            try:
                loop = self._loop if self._loop is not None else asyncio.get_event_loop()
            except RuntimeError:
                raise BrokerError('wrong_loop') from None
            if not isinstance(loop, asyncio.AbstractEventLoop) or loop.is_closed() or loop.is_running():
                raise BrokerError('wrong_loop')
            self._monitor = loop.create_task(self._serve(arguments, options))
            active.add(self)
            lease = loop.run_until_complete(self.queue.get())
            self.queue.task_done()
            if lease is None or not lease.active:
                self.stop()
                raise BrokerError('gateway_unavailable')

        async def _serve(self, arguments, options):
            self._check_call()
            if make_broker is None or options:
                self.queue.put_nowait(None)
                raise BrokerError('unsupported_mode')
            port = arguments['port']
            if type(port) is not int or port != approved_port:
                self.queue.put_nowait(None)
                raise BrokerError('invalid_listener')
            self._server = make_broker(self.queue, self._timeout, self._max_conn)
            self._server._providers = self._providers
            self._server._verify_ssl = self._verify_ssl
            active.add(self)
            try:
                return await self._server.serve(**arguments)
            finally:
                self._server = None
                if not self._sync:
                    active.discard(self)

    module.Broker = Broker
    module.Proxy = Proxy
    module.PersonalLease = PersonalLease
    module.BrokerError = BrokerError
    module.WORKBENCH_LOCAL = True
    module.__version__ = __version__
    # Support the documented submodule imports without searching installed packages.
    module.__path__ = []
    module.api = ModuleType('proxybroker.api')
    module.api.Broker = Broker
    module.proxy = ModuleType('proxybroker.proxy')
    module.proxy.Proxy = Proxy
    modules = {item.__name__: item for item in (module, module.api, module.proxy)}
    if approved_port is None:
        def check_scope():
            if closed or sys.modules.get('proxybroker') is not module:
                raise BrokerError('scope_closed')

        class LocalPool(ProxyPool):
            def _check_scope(self):
                check_scope()

        module.ProxyPool = LocalPool
        module.NoProxyError = NoProxyError
        module.server = ModuleType('proxybroker.server')
        module.server.ProxyPool = LocalPool
        module.errors = ModuleType('proxybroker.errors')
        module.errors.NoProxyError = NoProxyError
        modules[module.server.__name__] = module.server
        modules[module.errors.__name__] = module.errors

        def create_parser():
            check_scope()
            return _ScriptParser(check_scope, private=source is not None or public)

        def cli(args=None):
            _script_cli(create_parser(), args, Broker, source)

        @contextmanager
        def outformat(outfile, format):
            check_scope()
            _script_format(format)
            with _report(outfile):
                if format == 'json':
                    _write_stream(outfile, '[\n')
                try:
                    yield
                finally:
                    check_scope()
                    if format == 'json':
                        _write_stream(outfile, '\n]')

        async def handle(proxies, outfile, format):
            check_scope()
            _script_format(format)
            rows = await _legacy_rows(proxies)
            check_scope()
            with _report(outfile):
                _write_stream(outfile, _render(rows, format, legacy_output=True))

        module.cli = ModuleType('proxybroker.cli')
        module.cli.Broker = Broker
        # A live search can measure what a saved file cannot show. The parser only tests for None.
        arguments = _ScriptArguments(check_scope, source if source is not None else public or None)
        for name in ('add_broker_args', 'add_find_args', 'add_grab_args', 'add_serve_args', 'add_limit_arg',
                     'add_outfile_arg', 'add_format_arg', 'add_show_stats_arg', 'add_help_arg'):
            setattr(module.cli, name, getattr(arguments, name))
        module.cli.create_parser = create_parser
        module.cli.outformat = outformat
        module.cli.cli = cli
        module.cli.handle = handle
        modules[module.cli.__name__] = module.cli
    try:
        for name, item in modules.items():
            if sys.modules.setdefault(name, item) is not item:
                raise BrokerError('module_in_use')
        yield module
    finally:
        closed = True
        make_broker = None
        try:
            with ExitStack() as monitors:
                for broker in active:
                    monitors.callback(broker.stop)
        finally:
            snapshot = ()
            for broker in brokers:
                broker._by_address.clear()
            for name, item in reversed(modules.items()):
                if sys.modules.get(name) is item:
                    del sys.modules[name]
            if reader is not None:
                reader.close().result()


def _input_data(args):
    if args.input_file is None:
        return None
    if len(args.input_file) != 1:
        raise BrokerError('invalid_arguments')
    try:
        if args.input_file[0] == '-':
            if type(sys.stdin) not in _ADDRESS_STREAMS or sys.stdin.closed or sys.stdin.isatty():
                raise BrokerError('invalid_file')
            return _address_stream(sys.stdin)
        return _read_bytes(args.input_file[0]).decode('ascii')
    except (UnicodeError, OSError):
        raise BrokerError('invalid_filter') from None


def _parser():
    """The saved-result grammar plus the live options. Completion reads the same object."""
    from .directories import extend_parser
    return extend_parser(_saved_parser())


def _run_script(args, app):
    if args.port is not None:
        # A port number is never authority to attach to a separate process.
        if app is None:
            raise BrokerError('app_required')
        if len(args.port) != 1 or args.input_file:
            raise BrokerError('invalid_arguments')
    elif app is not None:
        raise BrokerError('invalid_source')
    if args.workbench_data and (len(args.workbench_data) != 1 or not args.public):
        raise BrokerError('invalid_arguments')
    source = _cli_source(args)
    if not args.public:
        _check_post(args.post, source, args.verify_ssl, cli=True)
    scope = local_proxybroker(file=args.file, source=source, confirm_owner=args.confirm_owner, post=args.post,
                              legacy_output=args.legacy_output, verified_types=args.verified_types, public=args.public,
                              verify_ssl=args.verify_ssl, judges=args.judges, app=app, port=args.port[0] if args.port else None,
                              max_latency_ms=args.max_latency_ms, sort=args.sort, data=_input_data(args),
                              workbench_data=args.workbench_data[0] if args.workbench_data else None)
    return _execute_script(scope, args.script, args.script_args)


def _execute_script(scope, filename, arguments, *, review=None):
    import runpy

    argv, path = sys.argv, sys.path
    runner = host_loop = None
    try:
        # Stop any synchronous serve monitors before closing a loop we own.
        with scope:
            try:
                script = _local_path(filename)
                if review is None and (not script.endswith('.py') or not stat.S_ISREG(os.lstat(script).st_mode)):
                    raise ValueError
            except (OSError, ValueError):
                raise BrokerError('invalid_script') from None
            # An earlier asyncio.run() (or Python 3.14) may leave no loop
            # for module-level gather(). Never close a host-provided loop.
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                runner = asyncio.Runner()
                runner.get_loop()
            else:
                if loop.is_closed() or loop.is_running():
                    raise BrokerError('wrong_loop')
                host_loop = loop
            sys.argv = [script, *arguments]
            sys.path = [os.path.dirname(os.path.abspath(script)), *path]
            if review is None:
                runpy.run_path(script, init_globals=_script_globals(), run_name='__main__')
            else:
                review.require_current()
                previous = sys.modules['__main__']
                entry = ModuleType('__main__')
                entry.__dict__.update(_script_globals(), __file__=script, __package__='')
                try:
                    sys.modules['__main__'] = entry
                    exec(review.program, vars(entry))  # noqa: S102 - owner-confirmed entry snapshot only
                finally:
                    sys.modules['__main__'] = previous
    finally:
        sys.argv, sys.path = argv, path
        # A modern asyncio.run() inside the script clears the current loop.
        if host_loop is not None and not host_loop.is_closed():
            asyncio.set_event_loop(host_loop)
        if runner is not None:
            if runner.get_loop().is_closed():
                asyncio.set_event_loop(None)
            else:
                runner.close()
    return 0


def preflight(argv, *, data=None, account=None, revision=None, confirm_owner=False, passphrase_stdin=False,
              check_files=False, script=None, script_args=()):
    """Assess 0.3.2 serve arguments or a quoted command line without executing it."""
    from .preflight import check
    return check(argv, data, account, revision, confirm_owner, passphrase_stdin, check_files=check_files,
                 script=script, script_args=script_args)


def main(argv=None, *, app=None):
    """The Desktop owner may supply its live app only for run --port."""
    try:
        args = _parser().parse_args(_provider_args(argv))
        ssl_flags = (args.global_ssl or 0) + (getattr(args, 'verify_ssl', None) or 0)
        if ssl_flags > 1 or ssl_flags and args.command not in ('find', 'grab', 'run', 'serve'):
            raise BrokerError('invalid_arguments')
        args.verify_ssl = bool(ssl_flags)
        if args.global_judges and args.command not in ('find', 'grab', 'run', 'serve'):
            raise BrokerError('invalid_arguments')
        args.judges = ((args.global_judges or []) + (getattr(args, 'judges', None) or [])) or None
        if app is not None and args.command != 'run':
            raise BrokerError('invalid_source')
        if args.show_stats and args.command not in ('find', 'grab'):
            raise BrokerError('invalid_arguments')
        if args.command in ('scopes', 'run', 'preflight', 'post-check'):
            if args.global_timeout or args.global_connections or args.global_tries or args.provider_files or args.global_log:
                raise BrokerError('invalid_arguments')
            if args.command == 'run':
                return _run_script(args, app)
            if args.command == 'post-check':
                from proxy_workbench.proxies.own import post as personal_post
                from . import serve as proxybroker_serve
                try:
                    return personal_post.run(args)
                except proxybroker_serve.ServeError as exc:
                    raise BrokerError(str(exc)) from None
            if args.command == 'preflight':
                from .preflight import run
                return run(args)
            print(json.dumps(_scopes(args.data)))
            return 0
        args.timeout = _connection_value(args.global_timeout, args.timeout)
        args.max_conn = _connection_value(args.global_connections, args.max_conn)
        args.max_tries = _connection_value(args.global_tries, args.max_tries)
        providers = (args.provider_files or []) + (args.providers or [])
        log = (args.global_log or []) + (args.log or [])
        if len(log) > 1:
            raise BrokerError('invalid_arguments')
        if args.command != 'serve' and args.public:
            from .directories import command
            return command(args, providers, log)
        if args.command == 'serve':
            from .directories import serve_screen
            from .serve import ServeError, run
            screen = serve_screen(args)
            _split_directory(args)
            if (args.post or 0) > 1:
                raise BrokerError('invalid_arguments')
            args.post = bool(args.post)
            if ((args.script or args.script_args) and not args.confirm_preflight
                    or (args.list_accounts and (providers or args.input_file or args.strict or log))
                    or args.passphrase_stdin and args.input_file and '-' in args.input_file):
                raise BrokerError('invalid_arguments')
            args.logger = _local_logger(log[0]) if log else None
            if ((args.prefer_connect or 0) > 1 or any(len(opt or ()) > 1 for opt in (
                    args.max_resp_time, args.backlog, args.min_req_proxy, args.max_error_rate,
                    args.http_allowed_codes))):
                raise BrokerError('invalid_arguments')
            try:
                args.limits = _quality_limits(
                    *(opt[0] if opt else None for opt in (args.min_req_proxy, args.max_error_rate,
                                                          args.http_allowed_codes, args.max_resp_time)),
                    args.max_tries if args.max_tries is not None else 1)
            except BrokerError:
                raise BrokerError('invalid_arguments') from None
            args.backlog = args.backlog[0] if args.backlog else None
            args.prefer_connect = bool(args.prefer_connect)
            if args.list_accounts and any(value is not None for value in
                                          (args.limit, args.types, args.countries, args.max_resp_time)):
                raise BrokerError('invalid_arguments')
            args.review = None
            if args.confirm_preflight:
                from .preflight import confirmed_filters
                args.review = confirmed_filters(args, providers, log)
                addresses = sources = None  # The review loads both lists after unlocking.
            else:
                addresses = _addresses(_input_data(args), personal_port=True)
                sources = _provider_lists(providers or None, cli=True)
            args.matches = _serve_filter(args.types, args.countries, 100 if args.limit is None else args.limit,
                                         args.max_resp_time[0] if args.max_resp_time else None,
                                         prefer_connect=args.prefer_connect, strict=args.strict,
                                         addresses=addresses, providers=sources)
            if screen is not None:
                matches = args.matches
                args.matches = lambda item: matches(item) and screen.accepts(item['proxy'])
                run = screen.run
            try:
                return run(args)
            except ServeError as exc:
                raise BrokerError(str(exc)) from None
        # Forwarded constructor defaults cannot change the local selection or start checks.
        if args.timeout not in (None, 8) or args.max_conn not in (None, 200) or args.max_tries not in (None, 3):
            raise BrokerError('invalid_arguments')
        if len(args.outfile or []) > 1 or len(args.format or []) > 1:
            raise BrokerError('invalid_arguments')
        outfile = args.outfile[0] if args.outfile else '-'
        format = args.format[0] if args.format else None
        source = _cli_source(args)
        post = getattr(args, 'post', False)
        _check_post(post, source, args.verify_ssl, cli=True)
        if args.page_size is not None and format not in (None, 'json'):
            raise BrokerError('invalid_arguments')
        destination = _destination(outfile, format, args.page_size) if outfile != '-' else None
        types = _cli_types(args, args.judges)
        rows, next_cursor = _results(args.file, types, args.countries, args.limit, args.page_size,
                                     args.cursor, source=source, max_latency_ms=args.max_latency_ms,
                                     sort=args.sort, data=_input_data(args), strict=args.strict,
                                     providers=_provider_lists(providers or None, cli=True), details=args.legacy_output,
                                     verified_types=args.verified_types, verify_ssl=args.verify_ssl,
                                     judges=_judges(args.judges, source), post=post,
                                     dnsbl=_dnsbl(getattr(args, 'dnsbl', None), source, cli=True))
        rows = _output_rows(rows, args.legacy_output)
        content = _render(rows, format, args.page_size, next_cursor, legacy_output=args.legacy_output)
        if destination:
            _save(destination, content)
    except BrokerError as error:
        print(json.dumps(dict(error=str(error))), file=sys.stderr)
        return 2
    if destination is None:
        sys.stdout.write(content)
    if log:
        _log_selection(log[0], args.command, source, len(rows))
    if args.show_stats:
        print(json.dumps(_summary(rows), sort_keys=True), file=sys.stderr)
    return 0


if __name__ == '__main__':
    # Helper modules import BrokerError by the package name. Run the same
    # entry point so their fixed errors cannot escape as a second class.
    from . import queue as proxybroker
    raise SystemExit(proxybroker.main())
