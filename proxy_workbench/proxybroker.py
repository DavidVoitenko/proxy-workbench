"""ProxyBroker-style queues for local Workbench results and a running personal listener."""
from __future__ import annotations

import argparse
import asyncio
from bisect import insort
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, asynccontextmanager, closing, contextmanager
from dataclasses import dataclass, replace
import hashlib
import io
import ipaddress
import json
import logging
import os
import re
import socket
import stat
import struct
import sys
import time
from types import ModuleType, SimpleNamespace
from typing import NamedTuple
from urllib.parse import urlsplit
from weakref import WeakSet

from . import __version__, core, corporate_bundle, geo, personal
from .backup_guard import contains_credential
from .route_policy import unique_fields
from .vpn_conflicts import read_export


_FIELDS = {'proxy', 'country', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability'}
_TYPES = ('HTTP', 'HTTPS', 'SOCKS5', 'SOCKS5H')
_REPORT_TYPES = frozenset((*_TYPES, 'SOCKS4', 'CONNECT:80', 'CONNECT:25'))
_HTTP_LEVELS = {'transparent': 'Transparent', 'anonymous': 'Anonymous', 'elite': 'High'}
_REPORT_HTTP_LABELS = frozenset(f'HTTP: {level}' for level in _HTTP_LEVELS.values())
_STRICT_TYPES = frozenset(('HTTP', 'HTTPS', 'SOCKS5'))
_COUNTRY = re.compile('[A-Z]{2}')
_IPV4_COLUMNS = re.compile(r'((?:[0-9]{1,3}\.){3}[0-9]{1,3})(?:[ \t]+|[,;][ \t]*)([1-9][0-9]{1,4})')
_REPORT_LINE = re.compile(
    r'<Proxy (?:[A-Z]{2}|--|\?) (?:[0-9]+\.[0-9]{2}s|\?) '
    r'\[(?P<types>[A-Za-z0-9:, ]*)\] (?P<address>[^<>\s/]+)>'
)
_FORMATS = ('default', 'text', 'txt', 'json')
_LOG_LEVELS = ('NOTSET', 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')
_MAX_PAGE = 100
_CURSOR = re.compile(r'q1[0-9a-f]{84}')  # 10-byte position and SHA-256 checksum
_LOOPBACK = '127.0.0.1'
_UNSET = object()
_FILE_STREAMS = (io.TextIOWrapper, io.BufferedReader, io.BufferedRandom, io.FileIO)
_ADDRESS_STREAMS = (io.StringIO, io.BytesIO, *_FILE_STREAMS)
_PIPE_SECONDS = 3


class BrokerError(ValueError):
    """Fixed codes only. Never copy a path or input row to an error."""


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


class _Evidence(NamedTuple):
    protocols: tuple[str, ...] = ()
    working: bool = False
    counts: tuple[int, int] | None = None
    events: tuple[tuple[bool, float], ...] = ()
    tls_routes: tuple[str, ...] = ()
    judge: tuple[str, str] | tuple[str, str, str] | None = None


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
        return {name: self._http_level if name == 'HTTP' else None
                for name in (self._checked_types or (self.scheme.upper(),))}

    @property
    def schemes(self):
        # HTTP client schemes per 0.3.2, distinct from the endpoint URI scheme.
        types = self.types
        if 'SOCKS5' in types:
            return ('HTTP', 'HTTPS')
        return tuple(name for name in ('HTTP', 'HTTPS') if name in types)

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
        if self._checked_types:
            item['types'] = self.types
        return item


class ProxyPool:
    """One local queue selection shared by concurrent HTTP(S) consumers.

    Buffer through the single end marker, even if a bounded producer has more
    results than there are clients. No pending task or second queue reader is
    needed. As in 0.3.2, prefer returned proxies over as yet unused ones.
    """

    def __init__(self, proxies, min_req_proxy=5, max_error_rate=0.5, max_resp_time=8):
        from .broker_limits import Limits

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

    def _check_scope(self):
        """A temporary import additionally requires its original open session."""

    async def get(self, scheme):
        self._check_scope()
        _check_script_loop(_queue_loop(self._proxies, None))
        if type(scheme) is not str or not scheme.isascii() or scheme.upper() not in ('HTTP', 'HTTPS'):
            raise BrokerError('invalid_filter')
        scheme = scheme.upper()
        async with self._reader:
            # Keep partial input across cancellation. Only this consumer
            # acknowledges the marker, regardless of the number of callers.
            self._check_scope()
            while not self._complete:
                row = await self._proxies.get()
                self._proxies.task_done()
                self._check_scope()
                if row is None:
                    self._complete = True
                    break
                if type(row) is not Proxy or len(self._pending) >= personal.MAX_ROWS:
                    self._pending.clear()
                    self._complete = True
                    raise BrokerError('invalid_results')
                self._pending.append(row)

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
            raise NoProxyError('No more available proxies')

    def put(self, proxy):
        """Return this pool's exact borrowed result at most once."""
        self._check_scope()
        if type(proxy) is not Proxy or self._borrowed.pop(id(proxy), None) is not proxy:
            raise BrokerError('invalid_proxy')
        if not proxy.checked_at <= time.time() < proxy.valid_until:
            return
        self._retain(proxy)

    def _retain(self, proxy):
        limits = self._limits
        # A Fresh export has no request/error history. Never invent requests
        # to reach the minimum or turn an unknown error rate into zero.
        if (proxy._counts is not None and proxy._counts[0] >= limits.min_req_proxy
                and (proxy.error_rate > limits.max_error_rate or proxy.avg_resp_time is None
                     or proxy.avg_resp_time > limits.max_resp_time)):
            return
        insort(self._ready, proxy, key=lambda row: tuple(float('inf') if val is None else val for val in row.priority))


def _codes(values, *, countries=False):
    if values is None:
        return None
    if type(values) is str:
        values = [values]
    if not countries and type(values) is dict:
        values = list(values.items())
    if type(values) not in (list, tuple, set, frozenset) or not values:
        raise BrokerError('invalid_filter')
    result = set()
    for value in values:
        # A bare protocol and a (protocol, None) pair are interchangeable.
        if not countries and type(value) in (tuple, list) and len(value) == 2 and value[1] is None:
            value = value[0]
        if type(value) is not str or not value.isascii():
            raise BrokerError('invalid_filter')
        code = value.upper()
        if not (_COUNTRY.fullmatch(code) if countries else code in _TYPES):
            raise BrokerError('invalid_filter')
        result.add(code)
    return result


def _find_types(types, judges):
    """Split only find's HTTP level pairs. Address hints and serve still use _codes."""
    if type(types) is dict:
        types = list(types.items())
    if type(types) not in (list, tuple, set, frozenset):
        return _codes(types), None
    names, levels = [], None
    for item in types:
        if type(item) in (list, tuple) and len(item) == 2 and item[1] is not None:
            item, values = item
            if (judges is None or levels is not None or type(item) is not str
                    or not item.isascii() or item.upper() != 'HTTP'):
                raise BrokerError('invalid_filter')
            if type(values) is str:
                values = values.split()
            if (type(values) not in (list, tuple, set, frozenset) or not values
                    or any(type(v) is not str or not v.isascii() or v.title() not in _HTTP_LEVELS.values()
                           for v in values)):
                raise BrokerError('invalid_filter')
            levels = frozenset(v.title() for v in values)
        names.append(item)
    requested = _codes(names)
    if levels and len(names) != len(requested):
        raise BrokerError('invalid_filter')
    return requested, levels


def _protocols(types, strict, source, verified_types=False, verify_ssl=False, judges=None):
    if type(strict) is not bool or strict and (source is None or types is None):
        raise BrokerError('unsupported_mode')
    requested, levels = _find_types(types, judges)
    if (verified_types or verify_ssl) and source is None:
        raise BrokerError('unsupported_mode')
    if (strict or verified_types or verify_ssl) and requested and not requested <= _STRICT_TYPES:
        raise BrokerError('unsupported_mode')
    if verify_ssl and requested and not requested.intersection(('HTTPS', 'SOCKS5')):
        raise BrokerError('invalid_arguments')
    return requested, levels


def _serve_protocols(types, prefer_connect):
    # Legacy non-strict types are alternatives. A CONNECT:80 listener
    # qualifies solely on that branch, never on an unmeasured HTTP level.
    if prefer_connect is not True or type(types) not in (list, tuple, set, frozenset):
        return _codes(types)
    if not any(type(item) is str and item.upper() == 'CONNECT:80' for item in types):
        return _codes(types)
    schemes = {'HTTP', 'HTTPS'}
    for value in types:
        if type(value) is str and value.upper() == 'CONNECT:80':
            continue
        if (type(value) in (tuple, list) and len(value) == 2 and value[0] == 'HTTP'
                and value[1] in ('High', 'Anonymous', 'Transparent')):
            continue  # Unavailable alternative. Never a qualification.
        schemes.update(_codes([value]))
    return schemes


def _quality_limits(min_req_proxy, max_error_rate, http_allowed_codes, max_resp_time, max_tries):
    from .broker_limits import Limits
    if type(max_tries) is not int or not 1 <= max_tries <= 3:
        raise BrokerError('unsupported_mode')
    if min_req_proxy is None and max_error_rate is None and http_allowed_codes is None and max_tries == 1:
        return None
    values = dict(min_req_proxy=min_req_proxy, max_error_rate=max_error_rate, http_allowed_codes=http_allowed_codes,
                  max_resp_time=max_resp_time, max_tries=max_tries)
    try:
        return Limits.parse({name: value for name, value in values.items() if value is not None})
    except ValueError:
        raise BrokerError('unsupported_mode') from None


def _serve_filter(types, countries, limit, max_resp_time=None, *, prefer_connect=False,
                  strict=False, addresses=None, providers=None):
    """Apply the legacy pool cap and filters to exactly one approved upstream."""
    if type(limit) is not int or limit <= 0:
        raise BrokerError('invalid_limit')
    if max_resp_time is not None and (not _number(max_resp_time) or max_resp_time == 0):
        raise BrokerError('invalid_response_time')
    if type(strict) is not bool or strict and types is None:
        raise BrokerError('unsupported_mode')
    # Strict admission is about the account's one stored transport. Never
    # interpret CONNECT:80 or a requested level as extra measured schemes.
    schemes = _codes(types) if strict else _serve_protocols(types, prefer_connect)
    regions = _codes(countries, countries=True)

    def matches(item):
        uri = item['proxy']
        scheme = uri.partition(':')[0].upper()
        return ((schemes is None or scheme in schemes and (not strict or schemes == {scheme}))
                and _selected_uri(uri, addresses) and _selected_uri(uri, providers)
                and (regions is None or item['country'] in regions)
                and (max_resp_time is None or _number(item.get('latency_ms'))
                     and item['latency_ms'] / 1000 <= max_resp_time))

    return matches


def _check_defaults(timeout, max_conn, max_tries, judges, verify_ssl, *, personal=False, streams=False,
                    max_concurrent_conn=_UNSET, attempts_conn=_UNSET):
    # Accept deprecated 0.3.2 constructor keywords only as explicit offline
    # defaults. A second spelling can never override an unsupported setting.
    for value, default in ((max_concurrent_conn, 200), (attempts_conn, 3)):
        if value is not _UNSET and (personal or type(value) is not int or value != default):
            raise BrokerError('unsupported_mode')
    # Explicit legacy defaults remain valid. Only an async personal lease
    # can constrain its own loopback connections to tighter bounds.
    if (type(timeout) is not int or timeout != 8 and not (streams and 1 <= timeout <= 3)
            or type(max_conn) is not int or max_conn != 200 and not (streams and 1 <= max_conn <= 24)
            or type(max_tries) is not int or max_tries != 3 and not (personal and max_tries == 1)
            or personal and judges is not None or type(verify_ssl) is not bool):
        raise BrokerError('unsupported_mode')


def _judges(values, source):
    """Keep the caller's exact URL choices out of Broker objects and diagnostics."""
    from . import anonymity

    if values is None:
        return None
    if source is None:
        raise BrokerError('unsupported_mode')
    if type(values) is str:
        values = [values]
    if type(values) not in (list, tuple, set, frozenset) or not 1 <= len(values) <= 64:
        raise BrokerError('invalid_arguments')
    selected = set()
    for url in values:
        try:
            if (type(url) is not str or not anonymity.validate_judge(dict(judge_url=url))
                    or any(c.isspace() or not c.isprintable() for c in url)
                    or '#' in url or '\\' in url or urlsplit(url).username is not None or contains_credential(url)):
                raise ValueError
            selected.add(hashlib.sha256(url.encode()).hexdigest())
        except (ValueError, RecursionError):
            raise BrokerError('invalid_arguments') from None
    return frozenset(selected)


def _dnsbl(values, source, *, cli=False):
    if values is None:
        return None
    from .proxybroker_dnsbl import zones

    try:
        selected = zones(values)
    except ValueError:
        raise BrokerError('invalid_arguments' if cli else 'invalid_filter') from None
    if source is None:
        raise BrokerError('unsupported_mode')
    return selected


def _check_post(post, source, verify_ssl, *, cli=False):
    if (type(post) is not bool or post and (type(source) is not PrivateCollection or verify_ssl
                                          or not re.fullmatch('[0-9a-f]{20}', source.profile))):
        raise BrokerError('invalid_arguments' if cli else 'unsupported_mode')


def _saved_post(conn, identity, config, at):
    from .proxybroker_post import PostEvidence
    try:
        return PostEvidence(conn, identity, config, at)
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise BrokerError('unsupported_mode') from None


def _profile_matches(profile, config):
    """A CLI scan identifies the whole immutable configuration by its content digest."""
    if not re.fullmatch('[0-9a-f]{20}', profile):
        return True
    return profile == hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:20]


def _saved_judge(profile, config, level_db=None):
    config_anon = config.get('anonymity')
    if type(config_anon) is not dict or type(config_anon.get('judge_url')) is not str:
        return None
    if not _profile_matches(profile, config):
        return None
    url = config_anon['judge_url']
    if level_db is not None:
        from .proxybroker_history import scan_profile
        # Only the content-addressed scan profile binds the stored echo to
        # this URL. A CONNECT echo says nothing about a plain HTTP request.
        if not url.lower().startswith('http://') or not scan_profile(level_db, profile, config):
            return None
    return hashlib.sha256(url.encode()).hexdigest(), level_db


def _judge_evidence(row, judge):
    """Retain only opaque bindings and an explicitly requested HTTP classification."""
    from . import anonymity, check_evidence, check_explanation

    judge, level_db = judge
    echo = row.get('anonymity')
    if (type(echo) is not dict or row.get('check_passed') is not True or row.get('aborted', False) is not False
            or echo.get('level') not in anonymity.LEVELS or echo.get('judge_verified', True) is not True
            or echo.get('confirmed', True) is not True or echo.get('error_code') is not None
            or not _number(echo.get('checked_at'))
            or not row['checked_at'] <= echo['checked_at'] <= time.time() < row['valid_until']):
        return None
    obs = echo.get('observation')
    if (type(obs) is not dict or obs.get('baseline') is not True
            or type(obs.get('status')) is not int or not 200 <= obs['status'] < 300
            or type(obs.get('bytes')) is not int or not 0 < obs['bytes'] <= anonymity.MAX_JUDGE_BYTES):
        return None
    verdict = check_evidence._analyze_anonymity(row, 'result_row', check_explanation._known_codes(), 'en', set())
    if not verdict['confirmed']:
        return None
    if level_db is not None:
        from .proxybroker_history import observation_digest
        # The real scanner saves baseline, signals and exit_ip, not a
        # separate confirmed flag. A flag alone cannot substitute for an IP.
        if (echo.keys() - {'level', 'signals', 'exit_ip', 'checked_at', 'ms', 'observation',
                           'judge_verified', 'confirmed', 'code', 'error', 'error_code'}
                or not verdict['exit_ip_recorded'] or row.get('exit_ip', echo['exit_ip']) != echo['exit_ip']
                or obs.keys() != {'baseline', 'bytes', 'status'}
                or echo['level'] == 'transparent' and echo['signals'] != ['real_ip']):
            return None
        digest = observation_digest(level_db, row, measured_at=echo['checked_at'], now=time.time())
        return (judge, digest, _HTTP_LEVELS[echo['level']]) if digest else None
    # Bind the launch snapshot and every page to the observation as well as the URL.
    return judge, hashlib.sha256(json.dumps(echo, sort_keys=True).encode()).hexdigest()


def _checked_types(row, targets):
    """Project one admitted GET measurement to legacy protocol names, never endpoint aliases."""
    from . import wire_report

    scheme = row['proxy'].partition(':')[0]
    samples, outcomes = row.get('samples'), row.get('probe_targets')
    if (scheme not in ('http', 'socks5') or type(samples) is not list
            or type(outcomes) is not list or len(outcomes) != len(targets)):
        return ()
    found = set()
    for sample in samples:
        if (type(sample) is not dict or sample.get('ok') is not True
                or sample.get('method') != 'GET' or sample.get('headers_sent') is not True
                or type(sample.get('status')) is not int or sample['status'] != 200
                or sample.get('error') or sample.get('error_code') or sample.get('proxy_status') is not None
                or sample.get('budget_limited')):
            continue
        index = sample.get('target')
        if type(index) is not int or not 0 <= index < len(targets):
            continue
        target, outcome = targets[index], outcomes[index]
        if (type(target) is not dict or target.get('method', 'GET') != 'GET'
                or type(outcome) is not dict or outcome.get('ok') is not True
                or type(outcome.get('url')) is not str or outcome['url'] != target.get('url')):
            continue
        try:
            url = urlsplit(outcome['url'])
            if not url.hostname or url.username is not None or url.port == 0:
                continue
        except ValueError:
            continue
        if url.scheme not in ('http', 'https'):
            continue
        wire = wire_report.clean(sample.get('wire'), scheme, url.scheme)
        if scheme == 'socks5':
            if wire.get('selection') == [5, 0] and wire.get('reply') == [5, 0]:
                found.add('SOCKS5')
        elif url.scheme == 'http' and 'wire' not in sample:
            found.add('HTTP')
        elif wire.get('status') == 200:
            found.add('HTTPS')
    return tuple(sorted(found))


def _tls_routes(row, targets, samples):
    """Require the actual verified service session for every HTTPS attempt."""
    from . import wire_report

    def safe(item):
        return (item.get('tls_verified', True) is True and item.get('verify_ssl', True) is True
                and item.get('insecure', False) is False and item.get('budget_limited', False) is False
                and all(item.get(k) is None for k in ('error', 'error_code', 'code', 'error_stage',
                                                     'proxy_status', 'socks5_rep')))

    if not safe(row) or row.get('check_passed') is not True or row.get('aborted', False) is not False:
        return ()
    scheme = row['proxy'].partition(':')[0]
    groups = [[] for _ in targets]
    for sample in samples:
        index = sample.get('target')
        if type(index) is not int or not 0 <= index < len(targets):
            return ()
        groups[index].append(sample)
    routes = []
    for target, outcome, attempts in zip(targets, row['probe_targets'], groups):
        if type(target) is not dict or type(target.get('url')) is not str:
            return ()
        url = target['url']
        if url.lower().startswith('http://'):
            continue
        if not url.lower().startswith('https://'):
            return ()
        if (not attempts or target.get('method', 'GET') != 'GET' or not safe(target)
                or type(outcome) is not dict or outcome.get('url') != url or not safe(outcome)
                or outcome.get('ok') is not True or outcome.get('skipped') is not False
                or type(outcome.get('status')) is not int or outcome['status'] != 200
                or any(type(outcome.get(k)) is not int or outcome[k] != len(attempts)
                       for k in ('attempts', 'successes', 'http_responses'))):
            return ()
        binding = wire_report.tls_binding(row['proxy'], url)
        for number, sample in enumerate(attempts, 1):
            if (not safe(sample) or sample.get('tls_verified') is not True or sample.get('tls_binding') != binding
                    or type(sample.get('attempt')) is not int or sample['attempt'] != number
                    or sample.get('method') != 'GET' or sample.get('headers_sent') is not True
                    or sample.get('ok') is not True or sample.get('outcome') != 'passed'
                    or type(sample.get('status')) is not int or sample['status'] != 200):
                return ()
            wire = wire_report.clean(sample.get('wire'), scheme, 'https')
            if wire != sample.get('wire'):
                return ()
            if scheme == 'http' and wire.get('status') != 200:
                return ()
            if scheme == 'socks5' and (wire.get('selection') != [5, 0] or wire.get('reply') != [5, 0]):
                return ()
        routes.append(binding)
    return tuple(routes)


def _evidence(row, targets, judge=None, screen=None, post=None):
    """Project only protocols, counts, timings and route bindings from this admitted row."""
    from . import profiles

    working = row.get('is_working') is True and row.get('evidence') == 'transfer_ok' and not row.get('aborted')
    post_digest = None
    if post is not None:
        post_digest = post.bind(row) if working else None
        if not post_digest:
            return _Evidence()
        # Only plain HTTP service POSTs through HTTP or SOCKS5 qualify.
        # Never borrow a GET or its certificate from a different target.
        protocols = (row['proxy'].partition(':')[0].upper(),)
    else:
        protocols = _checked_types(row, targets) if working else ()
    requests, successes = row.get('requests'), row.get('successes')
    if (type(requests) is not int or type(successes) is not int
            or not 0 < successes <= requests <= profiles.MAX_TARGETS * profiles.MAX_ATTEMPTS):
        return _Evidence(protocols, working)
    samples = row.get('samples')
    counts = requests, requests - successes
    if samples is None:
        return _Evidence(protocols, working, counts)
    if (type(samples) is not list or len(samples) != requests
            or any(type(s) is not dict or type(s.get('ok')) is not bool for s in samples)
            or sum(s['ok'] for s in samples) != successes):
        return _Evidence(protocols, working)
    events = tuple((s['ok'], s['ms'] / 1000) for s in samples if _number(s.get('ms')))
    routes = _tls_routes(row, targets, samples) if not post_digest and ('HTTPS' in protocols or 'SOCKS5' in protocols) else ()
    echo = _judge_evidence(row, judge) if judge and protocols else None
    evidence = _Evidence(protocols, working, counts, events, routes, echo)
    # Preserve the six-field fingerprint of existing q1 cursors without this filter.
    if post_digest or screen is not None and protocols:
        extra = (*evidence, screen.bind(row) if screen is not None else None)
        return (*extra, post_digest) if post_digest else extra
    return evidence


def _number(value):
    return type(value) in (float, int) and 0 <= value <= sys.float_info.max


def _local_path(file):
    try:
        path = os.fspath(file)
        if type(path) is not str or '://' in path or path.replace('\\', '/').startswith('//'):
            raise ValueError
        return path
    except (ValueError, TypeError):
        raise BrokerError('invalid_file') from None


def _valid_metadata(country, checked, until, latency):
    return ((country is None or type(country) is str and _COUNTRY.fullmatch(country))
            and _number(checked) and _number(until) and 0 < checked < until < 253402300800
            and (latency is None or _number(latency)))


def _proxy(uri, country, checked, until, latency=None, evidence=_Evidence()):
    if (type(uri) is not str or not uri.isascii() or '@' in uri or '%' in uri or contains_credential(uri)
            or not _valid_metadata(country, checked, until, latency)):
        raise ValueError
    entry = personal.parse_entry(uri)
    endpoint = entry.endpoint
    if (entry.username is not None or entry.password is not None or uri != endpoint.canonical
            or endpoint.scheme.upper() not in _TYPES):
        raise ValueError
    info = geo.country(country)
    return Proxy(endpoint.host, endpoint.port, endpoint.scheme, Geo(country, info.name_en if info else None),
                 None if latency is None else latency / 1000, checked,
                 min(until, checked + core.DEFAULT_MAX_AGE_SECONDS), *evidence)


def _read_bytes(file):
    try:
        return read_export(_local_path(file))
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_file') from None


def _pipe_block(fd, size):
    if os.name == 'nt':
        import _winapi
        import msvcrt

        # Windows select() only supports sockets. Peek before a single
        # bounded raw read, including on 3.11 without nonblocking pipes.
        try:
            available, _ = _winapi.PeekNamedPipe(msvcrt.get_osfhandle(fd), 0)
        except BrokenPipeError:
            return b''
        if not available:
            return None
        size = min(size, available)
    try:
        return os.read(fd, size)
    except BlockingIOError:
        return None


def _pipe_text(stream):
    """Yield None while waiting, then one complete ASCII filter at EOF."""
    deadline = time.monotonic() + _PIPE_SECONDS
    raw = bytearray()
    while time.monotonic() < deadline:
        fd = stream.fileno()
        remaining = personal.MAX_INPUT + 1 - len(raw)
        restore = os.name == 'posix' and os.get_blocking(fd)
        if restore:
            os.set_blocking(fd, False)
        try:
            block = _pipe_block(fd, min(65536, remaining))
            if block == b'':
                # A previous readline() can leave a prefix in both text and
                # binary buffers. Only ask the wrapper to drain it at EOF.
                prefix = stream.read(remaining)
        finally:
            # Never suspend the producer with a modified descriptor.
            if restore:
                os.set_blocking(fd, True)
        if block is None:
            yield None
        elif not block:
            if type(prefix) is bytes:
                prefix = prefix.decode('ascii')
            if type(prefix) is not str or not prefix.isascii() or len(prefix) >= remaining:
                raise ValueError
            yield prefix + raw.decode('ascii')
            return
        else:
            raw.extend(block)
            if len(raw) > personal.MAX_INPUT:
                raise ValueError
    raise ValueError


def _is_pipe(stream):
    if type(stream) not in _FILE_STREAMS:
        return False
    try:
        binary = stream.buffer if type(stream) is io.TextIOWrapper else stream
        raw = binary.raw if type(binary) in (io.BufferedReader, io.BufferedRandom) else binary
        if type(raw) is not io.FileIO or not stream.readable():
            raise ValueError
        if type(stream) is io.TextIOWrapper and stream.errors != 'strict' and not (
                stream is sys.stdin and stream.errors == 'surrogateescape'):
            raise ValueError
        info = os.fstat(stream.fileno())
        if stat.S_ISFIFO(info.st_mode):
            return True
        if not stat.S_ISREG(info.st_mode) or info.st_size > personal.MAX_INPUT:
            raise ValueError
        return False
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_filter') from None


async def _async_input(data):
    # Keep pipe waits cancellable. A worker left behind by to_thread could
    # consume the caller's next input after broker.stop().
    if not _is_pipe(data):
        return data
    try:
        for text in _pipe_text(data):
            if text is not None:
                return text
            await asyncio.sleep(0.01)
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_filter') from None


def _address_stream(stream):
    """Consume only bounded local input from the caller's current position."""
    try:
        if _is_pipe(stream):
            for text in _pipe_text(stream):
                if text is not None:
                    return text
                time.sleep(0.01)
        text = stream.read(personal.MAX_INPUT + 1)
        if type(text) is bytes:
            text = text.decode('ascii')
        if type(text) is not str or not text.isascii():
            raise ValueError
        return text
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_filter') from None


class _VerifiedAddresses(NamedTuple):
    plain: set[str]
    hints: dict[str, list[set[str]]]


def _report_pair(row):
    """Validate a 0.3.2 Proxy.as_json() record, retaining no old evidence."""
    if type(row) is not dict or row.keys() != {'host', 'port', 'geo', 'types', 'avg_resp_time', 'error_rate'}:
        raise BrokerError('invalid_filter')
    latency, rate = row['avg_resp_time'], row['error_rate']
    if (type(row['port']) is not int or latency is not None and not _number(latency)
            or rate is not None and (not _number(rate) or rate > 1)):
        raise BrokerError('invalid_filter')

    location = row['geo']
    if type(location) is not dict or location.keys() != {'country', 'region', 'city'}:
        raise BrokerError('invalid_filter')
    country, region = location['country'], location['region']
    if any(type(part) is not dict or part.keys() != {'code', 'name'} for part in (country, region)):
        raise BrokerError('invalid_filter')
    for value in (country['code'], country['name'], region['code'], region['name'], location['city']):
        if value is not None and (type(value) is not str or not 1 <= len(value) <= 256
                                  or not value.isprintable() or '@' in value or contains_credential(value)):
            raise BrokerError('invalid_filter')
    if country['code'] not in (None, '--') and not _COUNTRY.fullmatch(country['code']):
        raise BrokerError('invalid_filter')

    types = row['types']
    if type(types) is not list or len(types) > len(_REPORT_TYPES):
        raise BrokerError('invalid_filter')
    seen = set()
    for item in types:
        if type(item) is not dict or item.keys() != {'type', 'level'}:
            raise BrokerError('invalid_filter')
        name, level = item['type'], item['level']
        if (type(name) is not str or name not in _REPORT_TYPES or name in seen or type(level) is not str
                or level and (name != 'HTTP' or level not in _HTTP_LEVELS.values())):
            raise BrokerError('invalid_filter')
        seen.add(name)
    return row['host'], row['port']


def _report_uri(row):
    """Keep the Workbench queue's exact endpoint, never its past measurements."""
    fields = {'host', 'port', 'scheme', 'country', 'avg_resp_time', 'checked_at', 'valid_until'}
    if type(row) is not dict or row.keys() - {'types'} != fields:
        raise BrokerError('invalid_filter')
    host, port, scheme = row['host'], row['port'], row['scheme']
    if (type(host) is not str or len(host) > 4096 or type(port) is not int or not 1 <= port <= 65535
            or type(scheme) is not str or scheme not in ('http', 'https', 'socks5', 'socks5h')
            or not _valid_metadata(row['country'], row['checked_at'], row['valid_until'], row['avg_resp_time'])):
        raise BrokerError('invalid_filter')
    if 'types' in row:
        types = row['types']
        if (type(types) is not dict or not types or not types.keys() <= _STRICT_TYPES
                or any(level is not None and (name != 'HTTP' or type(level) is not str
                                              or level not in _HTTP_LEVELS.values()) for name, level in types.items())):
            raise BrokerError('invalid_filter')
    # The common address validator below checks spelling and credentials.
    address = f'[{host}]' if ':' in host else host
    return f'{scheme}://{address}:{port}'


def _addresses(data, *, required=None, verified=False, launch=False, personal_port=False):
    """Legacy data only narrows a saved selection. Never treat it as a source."""
    if data is None:
        return None
    if type(data) in _ADDRESS_STREAMS:
        data = _address_stream(data)
    if type(data) is str:
        if len(data) > personal.MAX_INPUT:
            raise BrokerError('invalid_filter')
        # A leading bracket can also be a bare IPv6 address.
        if data.lstrip().startswith(('[', '{')) and not re.match(r'\[[0-9A-Fa-f:.]+\]:', data):
            try:
                if not data.isascii():
                    raise ValueError
                data = json.loads(data, object_pairs_hook=unique_fields)
                if type(data) not in (dict, list) or type(data) is list and data and type(data[0]) is not dict:
                    raise ValueError
            except (ValueError, RecursionError):
                raise BrokerError('invalid_filter') from None
        else:
            # A scalar is inline text, never a path or a URL to fetch.
            if data and ':' not in data and not re.search(r'[ \t,;]', data):
                raise BrokerError('unsupported_mode')
            data = data.replace('\r\n', '\n').removesuffix('\n').split('\n', personal.MAX_ROWS) if data else []
    if type(data) is dict:
        # A saved page is a filter for just the rows shown. Never follow its cursor.
        items, cursor = data.get('items'), data.get('next_cursor')
        if (personal_port or data.keys() != {'items', 'next_cursor'}
                or type(items) is not list or len(items) > _MAX_PAGE or items and type(items[0]) is not dict
                or cursor is not None and (not items or type(cursor) is not str or not _CURSOR.fullmatch(cursor))):
            raise BrokerError('invalid_filter')
        data = items
    if type(data) not in (list, tuple, set, frozenset):
        raise BrokerError('unsupported_mode')
    if len(data) > personal.MAX_ROWS:
        raise BrokerError('invalid_filter')
    if type(data) is list and data and type(data[0]) is dict:
        # Select one schema for the whole report. A legacy pair inside a
        # scheme-specific report could otherwise admit a different endpoint.
        parse = _report_uri if not personal_port and 'scheme' in data[0] else _report_pair
        data = [parse(row) for row in data]
    addresses = set()
    hints_by_address = {}
    for item in data:
        expected = None
        if type(item) in (tuple, list) and len(item) in (2, 3):
            host, port = item[:2]
            if len(item) == 3:
                hints = item[2]
                if (type(hints) not in (tuple, list, set, frozenset) or len(hints) > len(_TYPES)
                        or any(type(hint) is not str for hint in hints)):
                    raise BrokerError('invalid_filter')
                expected = _codes(hints)
                if verified and not launch and not expected <= _STRICT_TYPES:
                    raise BrokerError('unsupported_mode')
            if type(host) is not str or len(host) > 4096:
                raise BrokerError('invalid_filter')
            if type(port) is int and 1 <= port <= 65535:
                port = str(port)
            if type(port) is not str or not re.fullmatch('[0-9]{1,5}', port):
                raise BrokerError('invalid_filter')
            item = f'[{host}]:{port}' if ':' in host else f'{host}:{port}'
        if type(item) is not str or len(item) > 4096 or not item.isascii() or '@' in item or '%' in item:
            raise BrokerError('invalid_filter')
        item = item.removesuffix('\n').removesuffix('\r')
        if item.startswith('<Proxy '):
            # The 0.3.2 text loader keeps just host and port. Require the
            # whole report line, then validate the bare address as usual.
            report = _REPORT_LINE.fullmatch(item)
            if not report:
                raise BrokerError('invalid_filter')
            labels = report['types'].split(', ') if report['types'] else []
            names = ['HTTP' if label in _REPORT_HTTP_LABELS else label for label in labels]
            if len(set(names)) != len(names) or any(name not in _REPORT_TYPES for name in names):
                raise BrokerError('invalid_filter')
            item = report['address']
        elif columns := _IPV4_COLUMNS.fullmatch(item):
            # 0.3.2 extracts an IP and port from arbitrary text. Accept only
            # complete two-column rows, never discard credentials or metadata.
            host, port = columns.groups()
            try:
                ipaddress.IPv4Address(host)
            except ValueError:
                raise BrokerError('invalid_filter') from None
            item = f'{host}:{port}'
        uri = item if '://' in item else 'http://' + item
        try:
            entry = personal.parse_entry(uri)
        except personal.PersonalError:
            raise BrokerError('invalid_filter') from None
        if entry.username is not None or entry.endpoint.canonical != uri or contains_credential(uri):
            raise BrokerError('invalid_filter')
        # A legacy (host, port, types) can only narrow the address list.
        # In strict mode HTTPS can be witnessed on an http:// endpoint.
        if expected is None:
            addresses.add(item)
        elif verified:
            # Preserve each triple separately. Two hints cannot satisfy one strict request.
            hints_by_address.setdefault(item, []).append(expected)
        elif required is None:
            addresses.update(f'{scheme.lower()}://{item}' for scheme in expected)
        elif required <= expected:
            addresses.add(item)
    return _VerifiedAddresses(addresses, hints_by_address) if verified else addresses


def _selected(row, addresses):
    return _selected_uri(row.uri, addresses)


def _selected_uri(uri, addresses):
    return addresses is None or uri in addresses or uri.partition('://')[2] in addresses


def _provider_lists(providers, *, cli=False, reader=None):
    """Pin the union of bounded local lists. Never instantiate a provider."""
    if providers is None:
        return None
    error = 'invalid_arguments' if cli else 'unsupported_mode'
    if type(providers) not in (tuple, list) or not 1 <= len(providers) <= 16:
        raise BrokerError(error)
    entries = []
    size = 0
    for file in providers:
        path = _local_path(file)
        if not path.lower().endswith(('.txt', '.list')):
            raise BrokerError(error)
        raw = (reader or _read_bytes)(path)
        size += len(raw)
        if size > personal.MAX_INPUT:
            raise BrokerError('invalid_filter')
        try:
            text = raw.decode('ascii')
        except UnicodeError:
            raise BrokerError('invalid_filter') from None
        if text:
            entries.extend(text.replace('\r\n', '\n').removesuffix('\n').split('\n', personal.MAX_ROWS))
        if len(entries) > personal.MAX_ROWS:
            raise BrokerError('invalid_filter')
    return frozenset(_addresses(entries))


def _read(file):
    raw = _read_bytes(file)
    try:
        rows = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if type(rows) is not list or len(rows) > personal.MAX_ROWS:
            raise ValueError
        result = []
        for row in rows:
            if type(row) is not dict or row.keys() != _FIELDS:
                raise ValueError
            proxy = _proxy(row['proxy'], row['country'], row['checked_at'], row['valid_until'], row['latency_ms'])
            quality = row['min_target_reliability']
            if quality is not None and (not _number(quality) or quality > 1):
                raise ValueError
            if quality:
                result.append(proxy)
        return raw, result
    except (ValueError, TypeError, RecursionError, personal.PersonalError):
        raise BrokerError('invalid_results') from None


def _valid_scope(identifier, revision):
    return (type(identifier) is str and re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', identifier)
            and not contains_credential(identifier) and type(revision) is int and 1 <= revision < 2**31)


@dataclass(frozen=True, slots=True, repr=False)
class PrivateCollection:
    """One explicit, revision-pinned source of saved Workbench results."""

    data: str | os.PathLike
    collection: str
    collection_revision: int
    profile: str
    profile_revision: int

    def __post_init__(self):
        if (not _valid_scope(self.collection, self.collection_revision)
                or not _valid_scope(self.profile, self.profile_revision) or self.profile == 'unprofiled'):
            raise BrokerError('invalid_scope')
        # A trusted legacy program may change its working directory before find().
        from .source_assessment import Refusal, _local
        try:
            object.__setattr__(self, 'data', _local(os.fspath(self.data)))
        except (OSError, ValueError, TypeError, AttributeError, Refusal):
            raise BrokerError('invalid_database') from None


@contextmanager
def _database(directory):
    from . import db, proxytool
    from .source_assessment import _local
    try:
        data = _local(os.fspath(directory)).resolve()
        path = data / db.DB_FILENAME
        if path.is_symlink() or not path.is_file():
            raise BrokerError('invalid_database')
        with closing(db.connect(path, read_only=True)) as conn:
            yield proxytool.Workbench(data, conn=conn)
    except BrokerError:
        raise
    except Exception:
        # Even a profile validation error can include private targets or paths.
        raise BrokerError('invalid_database') from None


def _scopes(data):
    with _database(data) as wb:
        wb.conn.execute('BEGIN')
        collections = wb.conn.execute("SELECT id, revision FROM collections WHERE kind='private' "
                                      "AND archived_at IS NULL ORDER BY id")
        profiles = wb.conn.execute("SELECT id, revision FROM profiles WHERE archived_at IS NULL ORDER BY id")
        choices = [(key.removesuffix(f'@{rev}'), rev) for key, rev in profiles]
        return dict(collections=[dict(id=key, revision=rev) for key, rev in collections if _valid_scope(key, rev)],
                    profiles=[dict(id=key, revision=rev) for key, rev in choices
                              if key != 'unprofiled' and _valid_scope(key, rev)])


class _RevisionGuard:
    """Use quick-find's poll hook inside its read transaction, before candidate lookup."""

    def __init__(self, revision, *, require_judge=False, dnsbl=None, levels=None, post=False):
        self.revision = revision
        self.require_judge = require_judge
        self.levels = levels
        self.judge = None
        self.dnsbl = dnsbl
        self.screen = None
        self.require_post = post
        self.post = None

    def unchanged(self, wb, identity, policy=None, minimum=None, geo=None, denylist=None, *_):
        row = wb.conn.execute('SELECT revision FROM collections WHERE id=?', (identity.collection_id,)).fetchone()
        if not row or row[0] != self.revision:
            raise BrokerError('collection_revision_changed')
        if self.require_judge or self.dnsbl or self.require_post:
            # Resolve the saved filters in the same read transaction.
            from . import jobrunner
            profile, _, config = jobrunner.resolve_profile(wb, identity.profile_id, identity.profile_revision,
                                                           active=True)
            if self.require_judge:
                self.judge = _saved_judge(profile, config, wb.conn if self.levels else None)
            if self.require_post:
                self.post = _saved_post(wb.conn, identity, config, wb.clock())
            if self.dnsbl and _profile_matches(profile, config):
                from .proxybroker_dnsbl import Screen
                self.screen = Screen(wb.conn, config.get('reputation'), self.dnsbl, denylist)
        return False  # Always re-evaluate membership, policy, access and freshness.


def _read_source(file, source, *, evidence=False, require_judge=False, dnsbl=None, levels=None, post=False):
    if source is None:
        return _read(file)
    from . import jobs, quick_find
    args = SimpleNamespace(collection=source.collection, profile=source.profile,
                           profile_revision=source.profile_revision, protocol='all', want=personal.MAX_ROWS)
    with _database(source.data) as wb:
        try:
            guard = _RevisionGuard(source.collection_revision, require_judge=require_judge,
                                   dnsbl=dnsbl, levels=levels, post=post)
            result = quick_find.cached(wb, args, (), cap=5000, poll=guard, include_latency=True,
                                       type_evidence=(lambda row, targets: _evidence(
                                           row, targets, guard.judge, guard.screen, guard.post))
                                       if evidence else None)
        except (quick_find.Refusal, jobs.Validation):
            raise BrokerError('scope_unavailable') from None
        items = [item for item in result['items'] if item['proxy'].partition(':')[0].upper() in _TYPES]
        rows = [_proxy(item['proxy'], item['country'], item['checked_at'], item['valid_until'],
                       item.get('latency_ms'), item.get('checked_types', _Evidence())) for item in items]
        # Bind pages to this database and the entire ordered selection, even outside the page.
        info = wb.db_path.stat()
        scope = [str(wb.db_path), info.st_dev, info.st_ino, source.collection, source.collection_revision,
                 source.profile, source.profile_revision, items]
        return json.dumps(scope, sort_keys=True, allow_nan=False).encode(), rows


class _CollectionView:
    """One read transaction. Use quick-find admission on short canonical ranges."""

    def __init__(self, wb, source):
        from . import jobs, proxytool, quick_find

        self.wb = wb
        self.args = SimpleNamespace(collection=source.collection, profile=source.profile,
                                    profile_revision=source.profile_revision, protocol='all')
        wb.conn.execute('BEGIN')
        try:
            _, _, config, _, self.minimum = quick_find._search_profile(wb, self.args)
            self.identity = core.Scope(source.collection, source.profile, source.profile_revision,
                                       proxytool.snapshot_network(config))
            _RevisionGuard(source.collection_revision).unchanged(wb, self.identity)
            self.policy, self.denylist = quick_find._policy(wb, config, self.minimum)
        except (quick_find.Refusal, jobs.Validation):
            raise BrokerError('scope_unavailable') from None
        self.at = wb.clock()
        self.targets = config['targets']
        self.config = config
        self.post = None

    def require_post(self):
        if self.post is None:
            self.post = _saved_post(self.wb.conn, self.identity, self.config, self.at)
        return self.post

    def read(self, size, after=None, bounds=None, dnsbl=None, levels=None, post=False):
        from . import quick_find

        proof = self.require_post() if post else None
        members, selected = quick_find._cached_candidates(
            self.wb.conn, self.args, (), None, size, after=after, added_by=self.at, bounds=bounds)
        if not members:
            return {}, []
        window = (','.join('?' * len(members)), tuple(members))
        judge = _saved_judge(self.identity.profile_id, self.config, self.wb.conn if levels else None)
        screen = None
        if dnsbl and _profile_matches(self.identity.profile_id, self.config):
            from .proxybroker_dnsbl import Screen
            screen = Screen(self.wb.conn, self.config.get('reputation'), dnsbl, self.denylist)
        # The scoped reader also resolves older databases with multiple jobs per endpoint.
        items = quick_find._matches(
            self.wb, self.identity, selected, self.policy, self.denylist, self.minimum, self.at, window,
            include_latency=True, type_evidence=lambda row: _evidence(row, self.targets, judge, screen, proof))
        rows = [_proxy(item['proxy'], item['country'], item['checked_at'], item['valid_until'],
                       item.get('latency_ms'), item['checked_types'])
                for item in items if item['proxy'].partition(':')[0].upper() in _TYPES]
        return members, rows


class _CollectionReader:
    """Keep the launch snapshot and its SQLite connection on one worker."""

    def __init__(self, source):
        self.source = source
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='broker-read')
        self.stack = ExitStack()
        self.view = None

    def pin(self, post=False):
        if self.view is None:
            wb = self.stack.enter_context(_database(self.source.data))
            try:
                self.view = _CollectionView(wb, self.source)
                if post:
                    self.view.require_post()
            except BrokerError:
                raise
            except Exception:
                raise BrokerError('invalid_database') from None

    def close(self):
        # Serialize closure after an in-flight batch even if its awaiter was cancelled.
        closed = self.worker.submit(self.stack.close)
        self.worker.shutdown(wait=False)
        return closed

    def _batch(self, after, size, dnsbl, levels, post):
        try:
            self.pin()
            members, rows = self.view.read(size, after, dnsbl=dnsbl, levels=levels, post=post)
            # Launch approval is an upper bound. Recheck the same range against
            # current membership, access, revision, policy and observed evidence.
            with _database(self.source.data) as wb:
                current = _CollectionView(wb, self.source)
                if not members:
                    return None, []
                first, last = next(iter(members)), next(reversed(members))
                _, fresh = current.read(size, bounds=(first, last), dnsbl=dnsbl, levels=levels, post=post)
            allowed = set(fresh)
            rows = [row for row in rows if row in allowed]
            rows.sort(key=lambda row: (-row.valid_until, row.uri))
            return members[last] if len(members) == size else None, rows
        except BrokerError:
            raise
        except Exception:
            raise BrokerError('invalid_database') from None

    async def batches(self, dnsbl=None, levels=None, post=False):
        after, remaining = None, 5000
        while remaining:
            size = min(64, remaining)
            after, rows = await asyncio.wrap_future(self.worker.submit(self._batch, after, size, dnsbl, levels, post))
            yield rows
            if after is None:
                break
            remaining -= size


def _check_source(file, source, confirm_owner):
    if (file is None) == (source is None) or source is not None and type(source) is not PrivateCollection:
        raise BrokerError('invalid_source')
    if source is not None and confirm_owner is not True:
        raise BrokerError('owner_confirmation_required')


def _latency_options(max_latency_ms, sort):
    if max_latency_ms is not None and (not _number(max_latency_ms) or max_latency_ms <= 0):
        raise BrokerError('invalid_max_latency')
    if sort is not None and (type(sort) is not str or sort not in ('latency', 'speed')):
        raise BrokerError('invalid_sort')
    return None if max_latency_ms is None else float(max_latency_ms) / 1000, sort is not None


def _verified_types(proxy, protocols, strict, launch, selection):
    """Intersect one witnessed result with both the launch and the script's address filters."""
    matched = (protocols or _STRICT_TYPES).intersection(proxy._checked_types)
    if not matched or strict and matched != protocols:
        return ()
    for addresses in (launch, selection):
        if addresses is None or _selected(proxy, addresses.plain):
            continue
        hints = addresses.hints.get(proxy.uri.partition('://')[2], ())
        if strict:
            if not any(matched <= hint for hint in hints):
                return ()
        else:
            matched = matched.intersection(code for hint in hints for code in hint)
    return tuple(sorted(matched))


def _matches(rows, protocols, regions, limit, maximum, fastest, addresses, *, at=None, strict=False,
             launch=None, verified_types=False, verify_ssl=False, judges=None, dnsbl=None, levels=None):
    seen = set()
    matches = []
    requested = tuple(sorted(protocols)) if strict else ()
    for proxy in rows:
        if dnsbl:
            if proxy._dnsbl is None:
                continue
            proxy = replace(proxy, valid_until=min(proxy.valid_until, proxy._dnsbl[1]), _dnsbl=None)
        if judges is not None and (not proxy._judge or proxy._judge[0] not in judges):
            continue
        if verify_ssl and not proxy._tls_routes:
            continue
        if verified_types or verify_ssl:
            requested = _verified_types(proxy, protocols, strict, launch, addresses)
            if not requested or verify_ssl and not ('HTTPS' in requested or 'SOCKS5' in requested):
                continue
        else:
            if strict:
                if not protocols.issubset(proxy._checked_types):
                    continue
            elif protocols is not None and proxy.scheme.upper() not in protocols:
                continue
            if not _selected(proxy, launch) or not _selected(proxy, addresses):
                continue
        if levels and ('HTTP' not in requested or not proxy._judge or len(proxy._judge) != 3
                       or proxy._judge[2] not in levels):
            continue
        if (regions is not None and proxy.geo.code not in regions
                or maximum is not None and (proxy.avg_resp_time is None or proxy.avg_resp_time > maximum)
                or not proxy.checked_at <= (time.time() if at is None else at) < proxy.valid_until):
            continue
        if proxy.uri not in seen:
            seen.add(proxy.uri)
            if proxy._checked_types != requested or proxy._judge or proxy._post_digest:
                proxy = replace(proxy, _checked_types=requested, _judge=None, _post_digest=None,
                                _http_level=proxy._judge[2] if levels else None)
            matches.append(proxy)
            if not fastest and limit and len(seen) == limit:
                break
    if fastest:
        # Preserve the first eligible duplicate and the source order for ties.
        matches.sort(key=lambda row: row.avg_resp_time if row.avg_resp_time is not None else float('inf'))
    return matches[:limit] if limit else matches


def _results(file, types, countries, limit, page_size, cursor, *, source=None, max_latency_ms=None, sort=None,
             data=None, strict=False, providers=None, details=False, verified_types=False, verify_ssl=False,
             judges=None, dnsbl=None, post=False):
    if type(limit) is not int or limit < 0 or source is not None and limit > personal.MAX_ROWS:
        raise BrokerError('invalid_limit')
    if page_size is not None and (type(page_size) is not int or not 1 <= page_size <= _MAX_PAGE or limit):
        raise BrokerError('invalid_page_size')
    if cursor is not None and (page_size is None or type(cursor) is not str or not _CURSOR.fullmatch(cursor)):
        raise BrokerError('invalid_cursor')
    verified_types = verified_types or judges is not None or dnsbl is not None or post
    protocols, levels = _protocols(types, strict, source, verified_types, verify_ssl, judges)
    regions = _codes(countries, countries=True)
    typed_addresses = verify_ssl or judges is not None or dnsbl is not None or post
    addresses = _addresses(data, required=protocols if strict else None, verified=typed_addresses)
    maximum, fastest = _latency_options(max_latency_ms, sort)
    # Validate and fingerprint the same read, including rows outside this page.
    evidence = details or strict or verified_types or verify_ssl or page_size is not None
    raw, rows = _read_source(file, source, evidence=evidence, require_judge=judges is not None,
                             dnsbl=dnsbl, levels=levels, post=post)
    if providers is not None:
        rows = [row for row in rows if _selected(row, providers)]
    # CLI filters carry no protocol hints. Keep the original set for the cursor.
    selection = (_VerifiedAddresses(addresses, {}) if verified_types and addresses is not None and not typed_addresses
                 else addresses)
    if page_size is None:
        return _matches(rows, protocols, regions, limit, maximum, fastest, selection,
                        strict=strict, verified_types=verified_types, verify_ssl=verify_ssl,
                        judges=judges, dnsbl=dnsbl, levels=levels), None

    filters = [sorted(protocols or ()), sorted(regions or ())]
    if strict:
        filters.append('strict')
    if verified_types:
        filters.append('verified_types')
    if verify_ssl:
        filters.append('verify_ssl')
    if post:
        filters.append('post')
    if judges is not None:
        filters.append(dict(judges=sorted(judges)))
    if levels:
        filters.append(dict(levels=sorted(levels)))
    if dnsbl:
        filters.append(dict(dnsbl=sorted(dnsbl)))
    if maximum is not None or fastest:
        filters.extend((maximum, fastest))
    if addresses is not None:
        if typed_addresses:
            filters.append(dict(plain=sorted(addresses.plain), hints=sorted(
                (host, sorted(sorted(types) for types in hints)) for host, hints in addresses.hints.items())))
        else:
            filters.append(sorted(addresses))
    if providers is not None:
        filters.append(dict(providers=sorted(providers)))
    scope = hashlib.sha256(raw).digest() + json.dumps(filters).encode()

    def token(started, offset):
        position = struct.pack('>dH', started, offset)
        return 'q1' + position.hex() + hashlib.sha256(scope + position).hexdigest()

    now = time.time()
    started, offset = now, 0
    if cursor is not None:
        started, offset = struct.unpack('>dH', bytes.fromhex(cursor[2:22]))
        if not 0 < started <= now or not offset or cursor != token(started, offset):
            raise BrokerError('invalid_cursor')

    # Rebuild the original order *before* skipping newly expired entries.
    # Expiry must neither shift the offset nor promote a later duplicate.
    original = _matches(rows, protocols, regions, 0, maximum, fastest, selection, at=started,
                        strict=strict, verified_types=verified_types, verify_ssl=verify_ssl,
                        judges=judges, dnsbl=dnsbl, levels=levels)
    if cursor is not None and offset >= len(original):
        raise BrokerError('invalid_cursor')
    page = []
    for index in range(offset, len(original)):
        row = original[index]
        if row.checked_at <= now < row.valid_until:
            if len(page) == page_size:
                return page, token(started, index)
            page.append(row)
    return page, None


def _output_rows(rows, legacy):
    # Convert only the admitted rows. Never change selection, identity or a pinned snapshot.
    return [replace(row, _legacy_output=True) for row in rows] if legacy else rows


def _render(rows, format, page_size=None, next_cursor=None, *, legacy_output=False):
    if page_size is not None:
        return json.dumps(dict(items=[row.as_json() for row in rows], next_cursor=next_cursor)) + '\n'
    if format == 'json':
        if legacy_output:
            # Match handle()/outformat() down to the empty array and final byte.
            return '[\n' + ',\n'.join(json.dumps(row.as_json()) for row in rows) + '\n]'
        return json.dumps([row.as_json() for row in rows]) + '\n'
    if format == 'txt':
        return ''.join(row.uri.partition('://')[2] + '\n' for row in rows)
    if format == 'text':
        return ''.join(row.uri + '\n' for row in rows)
    return ''.join(f'{row}\n' for row in rows)


def _destination(outfile, format, page_size=None):
    if format is not None and (type(format) is not str or format not in _FORMATS
                               or page_size is not None and format != 'json'):
        raise BrokerError('invalid_arguments')
    if outfile is None:
        if format is not None:
            raise BrokerError('invalid_arguments')
        return None
    try:
        path = _local_path(outfile)
        if (path == '-' or ':' in os.path.splitdrive(path)[1] or os.path.basename(path) in ('', '.', '..')
                or contains_credential(path)):
            raise ValueError
        target = corporate_bundle.local_path(path)
        if os.path.lexists(target):
            raise FileExistsError
        return target, target.parent.lstat()
    except FileExistsError:
        raise BrokerError('output_exists') from None
    except (OSError, ValueError, RecursionError):
        raise BrokerError('output_unavailable') from None


def _save(destination, content):
    target, parent = destination
    try:
        corporate_bundle.publish_private_file(target, content.encode('utf-8'), expected_parent=parent)
    except FileExistsError:
        raise BrokerError('output_exists') from None
    except (OSError, ValueError, NotImplementedError):
        raise BrokerError('output_unavailable') from None


class PersonalLease:
    """A temporary view of a live personal port. The owner retains the listener."""

    def __init__(self, port, seconds, *, timeout=3, max_conn=200):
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
        from .system_proxy_gateway import _Selection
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

    def _matches_account(self, matches):
        from .system_proxy_gateway import _locked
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


def _summary(rows):
    """Count local results only. Never retain addresses or infer check outcomes."""
    return dict(selected=len(rows),
                by_scheme=Counter(row.scheme for row in rows),
                by_country=Counter(row.geo.code or 'unknown' for row in rows),
                with_latency=sum(row.avg_resp_time is not None for row in rows))


class _QueueProducer:
    """One running call per broker, with one completion marker per consumer."""

    _stats = None
    _producer = None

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
        counts = self._counts
        for row in rows:
            if await _put_fresh(self.queue, row):
                # 0.3.2 keys ignore the scheme. Keep the queue URI-based and
                # never merge protocol evidence from different measurements.
                self._by_address.setdefault((row.host, row.port), row)
                counts['selected'] += 1
                counts['by_scheme'][row.scheme] += 1
                counts['by_country'][row.geo.code or 'unknown'] += 1
                counts['with_latency'] += row.avg_resp_time is not None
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
        async for rows in reader.batches(dnsbl, levels, post):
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
                 consumers=1, max_concurrent_conn=_UNSET, attempts_conn=_UNSET):
        _check_defaults(timeout, max_conn, max_tries, judges, verify_ssl,
                        max_concurrent_conn=max_concurrent_conn, attempts_conn=attempts_conn,
                        personal=app is not None, streams=app is not None and queue is not None)
        if queue is None and app is None:
            queue = asyncio.Queue()
        if not isinstance(queue, asyncio.Queue):
            raise BrokerError('invalid_queue')
        if app is None:
            _check_source(file, source, confirm_owner)
        elif file is not None or source is not None:
            raise BrokerError('invalid_source')
        if verify_ssl and source is None:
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
                    post=False, strict=False, dnsbl=None, data=None):
        """Publish one bounded personal lease, monitor its owner, then signal None."""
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
                    or post is not False or dnsbl is not None):
                raise BrokerError('unsupported_mode')
            limits = _quality_limits(min_req_proxy, max_error_rate, http_allowed_codes, max_resp_time, max_tries)
            lease = self._lease = PersonalLease(port, seconds, timeout=self._timeout, max_conn=self._max_conn)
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
                            and not await asyncio.to_thread(lease._matches_account, matches)):
                        raise BrokerError('account_filter_mismatch')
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


def _personal_session(app, port):
    from .system_proxy_gateway import select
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
                      verify_ssl=False, judges=None, post=False):
    """Temporarily provide 'import proxybroker' for a trusted, single-process script."""
    if confirm_owner is not True:
        raise BrokerError('owner_confirmation_required')
    if type(legacy_output) is not bool or legacy_output and app is not None:
        raise BrokerError('unsupported_mode')
    require_ssl = verify_ssl
    require_post = post
    _check_post(post, source, verify_ssl)
    required_judges = _judges(judges, source)
    if (type(verified_types) is not bool or type(require_ssl) is not bool
            or (verified_types or require_ssl) and source is None):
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
    else:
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
                reader.worker.submit(reader.pin, require_post).result()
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
            _check_defaults(timeout, max_conn, max_tries, judges, verify_ssl,
                            max_concurrent_conn=max_concurrent_conn, attempts_conn=attempts_conn,
                            personal=approved_port is not None, streams=approved_port is not None and queue is not None)
            if verify_ssl and source is None:
                raise BrokerError('unsupported_mode')
            self._verify_ssl = verify_ssl or require_ssl
            self._judges = _judges(judges, source)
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
                _check_post(post, source, self._verify_ssl)
                saved_post = require_post or post
                if saved_post and self._verify_ssl:
                    raise BrokerError('unsupported_mode')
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
                  post=False, strict=False, dnsbl=None, data=None, **options):
            arguments = dict(host=host, port=port, limit=limit, types=types, countries=countries, seconds=seconds,
                             max_resp_time=max_resp_time, prefer_connect=prefer_connect, backlog=backlog,
                             min_req_proxy=min_req_proxy, max_error_rate=max_error_rate,
                             http_allowed_codes=http_allowed_codes, max_tries=max_tries, post=post, strict=strict, dnsbl=dnsbl, data=data)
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
            return _ScriptParser(check_scope, private=source is not None)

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


def _run_script(args, app):
    import runpy

    if args.port is not None:
        # A port number is never authority to attach to a separate process.
        if app is None:
            raise BrokerError('app_required')
        if len(args.port) != 1 or args.input_file:
            raise BrokerError('invalid_arguments')
    elif app is not None:
        raise BrokerError('invalid_source')
    source = _cli_source(args)
    _check_post(args.post, source, args.verify_ssl, cli=True)
    scope = local_proxybroker(file=args.file, source=source, confirm_owner=args.confirm_owner, post=args.post,
                              legacy_output=args.legacy_output, verified_types=args.verified_types,
                              verify_ssl=args.verify_ssl, judges=args.judges, app=app, port=args.port[0] if args.port else None,
                              max_latency_ms=args.max_latency_ms, sort=args.sort, data=_input_data(args))
    argv, path = sys.argv, sys.path
    runner = host_loop = None
    try:
        # Stop any synchronous serve monitors before closing a loop we own.
        with scope:
            try:
                script = _local_path(args.script)
                if not script.endswith('.py') or not stat.S_ISREG(os.lstat(script).st_mode):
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
            sys.argv = [script, *args.script_args]
            sys.path = [os.path.dirname(os.path.abspath(script)), *path]
            runpy.run_path(script, init_globals=_script_globals(), run_name='__main__')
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


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BrokerError('invalid_arguments') from None


def _ssl_option(parser, dest):
    parser.add_argument('--verify-ssl', '-ssl', dest=dest, action='count',
                        help='Require saved HTTPS GETs with verified service certificates in a private collection')


def _judge_option(parser, dest, *, multiple=False):
    # A positional script path follows run options. Leave it untouched.
    values = dict(action='extend', nargs='+') if multiple else dict(action='append')
    parser.add_argument('--judge', '--judges', dest=dest, metavar='URL', **values,
                        help='Require a saved echo from this exact private profile judge URL (repeatable)')


def _level_option(command):
    command.add_argument('--lvl', '--level', dest='anon_lvl', nargs='+', type=str.title,
                         choices=tuple(_HTTP_LEVELS.values()),
                         help='Select recorded HTTP levels with --judge and an owned scan profile')


def _post_option(command):
    command.add_argument('--post', action='store_true',
                         help='Require an already recorded owned HTTP POST in a private collection. No requests sent')


def _cli_types(args, judges):
    levels = getattr(args, 'anon_lvl', None)
    if not levels:
        return args.types
    types = [name.upper() for name in args.types or ()]
    if judges is None or types.count('HTTP') != 1:
        raise BrokerError('invalid_arguments')
    types.remove('HTTP')
    return [*types, ('HTTP', levels)]


def _source_options(command, *, launch=False):
    _ssl_option(command, 'verify_ssl')
    _judge_option(command, 'judges', multiple=not launch)
    mode = command.add_mutually_exclusive_group(required=True) if launch else command
    if launch:
        mode.add_argument('--port', action='append', type=int, metavar='PORT',
                          help='Running personal port, only with main(..., app=app) inside Desktop')
    command.add_argument('--verified-types', action='store_true',
                         help='Match any requested protocol proven by a private collection, or all in strict mode')
    command.add_argument('--legacy-output', action='store_true',
                         help='Use ProxyBroker 0.3.2 display and nested JSON for saved results')
    mode.add_argument('--file', help='Workbench Fresh JSON for your own endpoints')
    mode.add_argument('--data', action='store' if launch else 'append',
                      help='Local Workbench directory' + ('' if launch else ' or, with --file or --workbench-data, one address list'))
    if not launch:
        _workbench_directory(command)
    command.add_argument('-i', '--input-file', action='append', metavar='FILE',
                         help='Filter by a local list (host:port or IPv4 and port columns), '
                              'ProxyBroker report, saved JSON page or - for redirected stdin')
    command.add_argument('--collection', help='Private collection ID from proxybroker scopes')
    command.add_argument('--collection-revision', type=int, help='Approved collection revision')
    command.add_argument('--profile', help='Saved profile ID without revision suffix')
    command.add_argument('--profile-revision', type=int, help='Approved profile revision')
    command.add_argument('--confirm-owner', required=launch, action='store_true',
                         help='Confirm permission for every endpoint (required for --data and run)')
    command.add_argument('--max-latency-ms', '--max-latency', type=float, metavar='MS',
                         help='Require a recorded latency at or below this positive millisecond value')
    command.add_argument('--sort', choices=('latency', 'speed'),
                         help='Fastest measured results first, unknown timings last')


def _workbench_directory(command):
    command.add_argument('--workbench-data', action='append', metavar='DIR',
                         help='Use this private directory and keep the original --data FILE address filter')


def _split_directory(args):
    """Keep 0.3.2 --data FILE independent of the approved Workbench source."""
    if args.workbench_data:
        if (len(args.workbench_data) != 1 or getattr(args, 'file', None) is not None
                or args.data and (len(args.data) != 1 or args.input_file)):
            raise BrokerError('invalid_arguments')
        args.input_file = args.data or args.input_file
        args.data = args.workbench_data[0]
    elif getattr(args, 'file', None) is not None:
        if args.data:
            if len(args.data) != 1 or args.input_file:
                raise BrokerError('invalid_arguments')
            args.input_file, args.data = args.data, None
    elif not args.data or args.command == 'serve' and len(args.data) != 1:
        raise BrokerError('invalid_arguments')
    else:
        args.data = args.data[-1]


def _cli_source(args):
    selection = (args.collection, args.collection_revision, args.profile, args.profile_revision)
    if args.command in ('find', 'grab'):
        _split_directory(args)
    if args.data is None:
        if any(value is not None for value in selection):
            raise BrokerError('invalid_arguments')
        return None
    source = PrivateCollection(args.data, *selection)
    _check_source(None, source, args.confirm_owner)
    return source


def _log_option(parser, dest):
    parser.add_argument('--log', dest=dest, choices=_LOG_LEVELS, nargs='?', action='append', const='WARNING',
                        help='Log local selection or listener status on stderr at this level (default CRITICAL)')


def _local_logger(level):
    # Keep host logging configuration and potentially sensitive library logs
    # out of this invocation, even at DEBUG or NOTSET.
    logger = logging.Logger('proxybroker', level)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(name)s - %(message)s', '[%H:%M:%S]'))
    logger.addHandler(handler)
    return logger


def _log_selection(level, command, source, count):
    logger = _local_logger(level)
    logger.debug('%s source: %s', command, 'private collection' if source else 'Fresh JSON')
    if not count:
        logger.warning('%s: no matching saved results', command)
    logger.info('%s: selected %d', command, count)


def preflight(argv, *, data=None, account=None, revision=None, confirm_owner=False, passphrase_stdin=False,
              check_files=False):
    """Assess 0.3.2 serve arguments or a quoted command line without executing it."""
    from .proxybroker_preflight import check
    return check(argv, data, account, revision, confirm_owner, passphrase_stdin, check_files=check_files)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench proxybroker', description=__doc__, allow_abbrev=False)
    _log_option(parser, 'global_log')
    _ssl_option(parser, 'global_ssl')
    _judge_option(parser, 'global_judges')
    parser.add_argument('-v', '--version', action='version', version=f'Proxy Workbench {__version__}')
    parser.add_argument('--provider', '--providers', dest='provider_files', action='append', metavar='FILE',
                        help='One or more local .txt or .list filters for find/grab/serve')
    parser.add_argument('--show-stats', action='store_true',
                        help='Print local find/grab selection counts as JSON on stderr')
    parser.add_argument('-t', '--timeout', dest='global_timeout', action='append', type=int,
                        help='Personal listener timeout in seconds (find/grab accept only the legacy default 8)')
    parser.add_argument('--max-conn', dest='global_connections', action='append', type=int,
                        help='Concurrent listener clients (find/grab accept only the legacy default 200)')
    parser.add_argument('--max-tries', dest='global_tries', action='append', choices=('1', '2', '3'),
                        help='Pre-connection dial cap for serve, legacy default 3 for offline find/grab')
    commands = parser.add_subparsers(dest='command', required=True)
    launch = commands.add_parser('run', allow_abbrev=False,
                                 help='Run a trusted local Python script with the temporary proxybroker import')
    _source_options(launch, launch=True)
    _post_option(launch)
    launch.add_argument('script', help='Trusted local .py script, executed with your normal Python permissions')
    launch.add_argument('script_args', nargs=argparse.REMAINDER, help='Arguments passed to the script')
    scopes = commands.add_parser('scopes', allow_abbrev=False, help='List private collection and profile revisions')
    scopes.add_argument('--data', required=True, help='Local Workbench data directory')
    review = commands.add_parser('preflight', allow_abbrev=False,
                                 help='Check a ProxyBroker 0.3.2 serve command offline, without opening a port',
                                 epilog='Example: preflight -- proxybroker serve --types HTTP --port 8181')
    _workbench_directory(review)
    review.add_argument('--account', action='append', help='Optionally compare one file-vault account by ID')
    review.add_argument('--revision', action='append', type=int, help='Approved revision of this account')
    review.add_argument('--confirm-owner', action='store_true', help='Approve reading the selected account')
    review.add_argument('--passphrase-stdin', action='store_true', help='Read the vault passphrase from a private pipe')
    review.add_argument('--check-files', action='store_true',
                        help='Read the named local filters for a confirmed account and pin a matching review')
    review.add_argument('--line-stdin', action='store_true', help='Read a single quoted command from stdin instead of -- ARGS')
    review.add_argument('legacy', nargs=argparse.REMAINDER, help='Use -- followed by the old serve command and arguments')
    serve = commands.add_parser('serve', allow_abbrev=False,
                                help='Serve one recently checked account from your encrypted file on loopback')
    serve.add_argument('--data', action='append',
                       help='Private directory with Desktop stopped, or an address filter with --workbench-data')
    _workbench_directory(serve)
    serve.add_argument('-i', '--input-file', action='append', metavar='FILE',
                       help='Require the selected account in this local address list, report or redirected stdin (-)')
    serve.add_argument('--provider', '--providers', dest='providers', nargs='+', action='extend', metavar='FILE',
                       help='Require the selected account in at least one of these local .txt or .list files')
    serve.add_argument('-s', '--strict', action='store_true',
                       help='Require every named scheme to match the one selected account transport')
    _log_option(serve, 'log')
    serve.add_argument('--host', default=_LOOPBACK, help='Only 127.0.0.1 is allowed')
    serve.add_argument('--port', type=int, default=0, help='0 for automatic allocation or a free port 1024–65535')
    serve.add_argument('--seconds', type=int, default=300, help='Listener lifetime in seconds (1–900)')
    serve.add_argument('-t', '--timeout', type=int, action='append', metavar='SECONDS',
                       help='Bound each handshake, upstream connection, HTTP response header and relay idle wait (1–8)')
    serve.add_argument('--max-conn', type=int, action='append', metavar='N',
                       help='Accept at most N concurrent TCP clients, including handshakes (1–24)')
    serve.add_argument('--max-tries', action='append', choices=('1', '2', '3'),
                       help='Limit pre-connection TCP dials to the same account. Never replay a request')
    serve.add_argument('--min-req-proxy', type=int, action='append', metavar='N',
                       help='Evaluate the selected account after at least N requests (default 5)')
    serve.add_argument('--max-error-rate', type=float, action='append', metavar='FRACTION',
                       help='Stop accepting clients above this fraction of failed exchanges (0–1)')
    serve.add_argument('--http-allowed-codes', type=int, nargs='+', action='append', metavar='CODE',
                       help='Allow only these final plain HTTP codes (200–599). TLS remains opaque')
    serve.add_argument('--backlog', type=int, action='append', metavar='N',
                       help='Requested TCP listen queue length (1–100, default 100)')
    serve.add_argument('--prefer-connect', action='count',
                       help='Require CONNECT for plain HTTP on this HTTP(S) account, with no fallback')
    serve.add_argument('--types', nargs='+', help='Require the selected account to use one of these upstream schemes')
    serve.add_argument('--max-resp-time', type=float, action='append', metavar='SECONDS',
                       help='Require the latest account check to be at or below this response time')
    serve.add_argument('-c', '--countries', nargs='+', help='Require a matching recorded country on the selected account')
    serve.add_argument('-l', '--limit', type=int, help='Positive pool cap. Only one selected account can be used')
    mode = serve.add_mutually_exclusive_group(required=True)
    mode.add_argument('--list-accounts', action='store_true', help='Show account IDs and revisions locally, without serving')
    mode.add_argument('--account', help='One account ID from --list-accounts')
    serve.add_argument('--revision', type=int, help='Approved revision of this account')
    serve.add_argument('--confirm-owner', action='store_true', help='Approve local use of this personal account')
    serve.add_argument('--dns-profile', nargs=2, metavar=('EXPORT', 'SELECTION'), action='append',
                       help='Use a saved DNS Lab DoT/DoH selection for this upstream only')
    serve.add_argument('--ca-file', action='append', metavar='PEM', help='Local CA bound to the DNS selection')
    serve.add_argument('--confirm-dns', action='store_true', help='Approve this local DNS server and CA')
    serve.add_argument('--confirm-credentials', action='store_true', help='Allow a private export containing logins')
    serve.add_argument('--udp-target', action='append', metavar='IPv4:PORT',
                       help='Serve UDP ASSOCIATE only, to one application on your UDP echo host')
    serve.add_argument('--confirm-udp', action='store_true',
                       help='Approve the live authenticated UDP check and this exact destination')
    serve.add_argument('--pac', action='append', metavar='FILE', help='Use one local host-only corporate PAC')
    serve.add_argument('--confirm-sha256', action='append', metavar='HASH', help='Approved SHA-256 of that PAC')
    serve.add_argument('--approved-proxy', action='append', metavar='URI', help='One matching employer proxy URI')
    serve.add_argument('--confirm-owned-host', action='append', metavar='NAME',
                       help='Allow CONNECT to this exact owned name on port 443 if the PAC agrees (repeatable)')
    serve.add_argument('--confirm-direct-host', action='append', metavar='NAME',
                       help='Require an explicit PAC DIRECT decision for this exact confirmed owned host only (repeatable)')
    serve.add_argument('--preview-pac', action='store_true', help='Verify PAC and selected account without listening')
    serve.add_argument('--confirm-preflight', action='append', metavar='SHA256',
                       help='Require the matching preflight --check-files result and monitor the local filters')
    serve.add_argument('--passphrase-stdin', action='store_true', help='Read one line from a private pipe')
    serve.add_argument('--json', action='store_true', help='Emit the local address as JSON')
    for name in ('find', 'grab'):
        command = commands.add_parser(name, allow_abbrev=False, help='Filter local checked results')
        _source_options(command)
        if name == 'find':
            _level_option(command)
            _post_option(command)
            command.add_argument('--dnsbl', nargs='+', action='extend', metavar='ZONE',
                                 help='Require saved clear DNSBL answers for all named zones in a private collection')
        _log_option(command, 'log')
        command.add_argument('--provider', '--providers', dest='providers', nargs='+', action='extend', metavar='FILE',
                             help='Select entries in any of these local .txt or .list files (up to 16)')
        command.add_argument('-p', '--types', nargs='+', help='Endpoint schemes: ' + ', '.join(_TYPES))
        command.add_argument('-s', '--strict', action='store_true',
                             help='Require all requested HTTP, HTTPS or SOCKS5 checks in one private result')
        command.add_argument('-c', '--countries', nargs='+', help='Two-letter endpoint country codes')
        command.add_argument('-l', '--limit', type=int, default=0, help='Maximum results, 0 for all')
        for flag, value in (('--timeout', '8'), ('--max-conn', '200'), ('--max-tries', '3')):
            names = ('-t', flag) if flag == '--timeout' else (flag,)
            command.add_argument(*names, choices=(value,), action='append',
                                 help='Accept the legacy default only. No connections are made')
        command.add_argument('--show-stats', action='store_true', default=argparse.SUPPRESS,
                             help='Print local selection counts as JSON on stderr')
        command.add_argument('--page-size', type=int, help=f'JSON page of 1–{_MAX_PAGE} items, requires limit 0')
        command.add_argument('--cursor', help='Resume a JSON page with the same source and filters')
        command.add_argument('-o', '--outfile', action='append', metavar='FILE',
                             help='Write a new private local file atomically (default: stdout)')
        output = command.add_mutually_exclusive_group()
        output.add_argument('-f', '--format', type=str.lower, choices=_FORMATS, action='append', nargs='?', const='default',
                            help='default/text: URI lines, txt: host:port lines, json: array or page')
        output.add_argument('--json', dest='format', action='append_const', const='json')
    return parser


def _provider_args(argv):
    """Expand provider and judge lists and keep a bare --log from consuming the command name."""
    argv = list(sys.argv[1:] if argv is None else argv)
    repeat = None
    options = ('--provider', '--providers', '--judge', '--judges')
    for index, token in enumerate(argv):
        if token in ('find', 'grab', 'serve', 'scopes', 'run', 'preflight'):
            # Refuse malformed SSL switches before argparse can expand
            # -ssl1 to -s -s -l1. Never interpret a 'run' script's own args.
            if token in ('find', 'grab', 'serve') and any(
                    part.startswith('-ssl') and (token == 'serve' or part != '-ssl') for part in argv[index + 1:]):
                raise BrokerError('invalid_arguments')
            yield from argv[index:]
            return
        if token == '--log' and index + 1 < len(argv) and argv[index + 1] in ('find', 'grab', 'serve'):
            token = '--log=WARNING'
        if token.startswith('-'):
            repeat = token if token in options else None
        elif repeat and argv[index - 1] not in options:
            yield repeat
        yield token


def _connection_value(before, after):
    """A connection option can occur once, on either side of the command."""
    values = (before or []) + (after or [])
    if len(values) > 1:
        raise BrokerError('invalid_arguments')
    return int(values[0]) if values else None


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
            return _output_rows((p for p in rows if p.checked_at <= now < p.valid_until), True)
        if type(row) is not Proxy or len(rows) >= personal.MAX_ROWS:
            raise BrokerError('invalid_results')
        rows.append(row)


def _write_stream(stream, content):
    try:
        if stream is not sys.stdout and type(stream) not in (io.StringIO, _ScriptReport):
            if type(stream) is not io.TextIOWrapper or not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError
        if stream is None or stream.write(content) != len(content):
            raise ValueError
    except (OSError, ValueError, TypeError):
        raise BrokerError('output_unavailable') from None


def _script_format(format):
    if format is not None and (type(format) is not str or format not in ('default', 'json')):
        raise BrokerError('invalid_arguments')


class _ScriptReport(io.StringIO):
    """A named output is published only on successful completion of its writer."""

    def __init__(self, destination):
        super().__init__()
        self.destination = destination


@contextmanager
def _report(outfile):
    if type(outfile) is not _ScriptReport:
        yield
        return
    if outfile.closed:
        raise BrokerError('output_unavailable')
    with outfile:
        yield
        if outfile.closed:
            raise BrokerError('output_unavailable')
        _save(outfile.destination, outfile.getvalue())


class _ScriptParser(_Parser):
    """The saved-result subset of the 0.3.2 namespace for queue scripts."""

    def __init__(self, check_scope, *, private):
        super().__init__(prog='proxybroker', allow_abbrev=False)
        self._check_scope = check_scope
        self.add_argument('-v', '--version', action='version', version=f'Proxy Workbench {__version__}')
        _log_option(self, 'log')
        _ssl_option(self, 'verify_ssl')
        _judge_option(self, 'judges')
        self.add_argument('--provider', dest='providers', action='append')
        self.add_argument('-t', '--timeout', choices=('8',), action='append')
        self.add_argument('--max-conn', choices=('200',), action='append')
        self.add_argument('--max-tries', choices=('3',), action='append')
        commands = self.add_subparsers(dest='command', required=True, parser_class=_Parser)
        for name in ('find', 'grab'):
            command = commands.add_parser(name, allow_abbrev=False)
            if name == 'find':
                # Reject filters requiring evidence absent from Fresh JSON
                # before reading stdin or accepting an output path.
                if private:
                    _level_option(command)
                    _post_option(command)
                else:
                    command.set_defaults(anon_lvl=None, post=False)
                command.add_argument('--types', nargs='+', required=True, action='append')
                command.add_argument('--data', dest='input_file', action='append')
                command.add_argument('--dnsbl', nargs='+', action='extend')
                command.add_argument('-s', '--strict', action='store_true')
            command.add_argument('-c', '--countries', nargs='+', action='append')
            command.add_argument('-l', '--limit', type=int, action='append')
            command.add_argument('-f', '--format', type=str.lower, nargs='?', const='default',
                                 choices=('default', 'json'), action='append')
            command.add_argument('-o', '--outfile', action='append')
            command.add_argument('--show-stats', action='store_true')

    def parse_args(self, args=None, namespace=None):
        self._check_scope()
        if args is not None and (type(args) not in (list, tuple) or any(type(arg) is not str for arg in args)):
            raise BrokerError('invalid_arguments')
        ns = super().parse_args(_provider_args(args), namespace)
        if (ns.verify_ssl or 0) > 1:
            raise BrokerError('invalid_arguments')
        ns.verify_ssl = bool(ns.verify_ssl)
        for key, default in (('timeout', '8'), ('max_conn', '200'), ('max_tries', '3'),
                             ('log', logging.CRITICAL), ('countries', None), ('limit', 0),
                             ('outfile', '-'), ('format', None), ('types', None)):
            if hasattr(ns, key):
                values = getattr(ns, key)
                if len(values or ()) > 1:
                    raise BrokerError('invalid_arguments')
                setattr(ns, key, values[0] if values else default)
        ns.timeout, ns.max_conn, ns.max_tries = int(ns.timeout), int(ns.max_conn), int(ns.max_tries)
        if ns.command == 'find':
            _codes(ns.types)
            ns.types = [name.upper() for name in ns.types]
            # Read through EOF once, including redirected stdin. Never give a
            # script an unbounded reader or let it reopen a validated path.
            data = _input_data(ns)
            del ns.input_file
            _addresses(data)
            ns.data = io.StringIO(data) if data is not None else None
        ns.outfile = sys.stdout if ns.outfile == '-' else _ScriptReport(_destination(ns.outfile, ns.format))
        return ns


def _script_cli(parser, argv, broker_class, source):
    """Run a 0.3.2 command inside the already pinned import, never reopen its source."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise BrokerError('wrong_loop')
    args = parser.parse_args(argv)
    broker = broker_class(providers=args.providers, judges=args.judges, verify_ssl=args.verify_ssl,
                          timeout=args.timeout, max_conn=args.max_conn, max_tries=args.max_tries)
    filters = dict(countries=args.countries, limit=args.limit)
    if args.command == 'find':
        filters.update(types=_cli_types(args, broker._judges), data=args.data, strict=args.strict,
                       dnsbl=args.dnsbl, post=args.post)

    async def select():
        # The private queue is unbounded. Await success before publishing any
        # bytes, including the opening JSON bracket on a failed selection.
        await getattr(broker, args.command)(**filters)
        return await _legacy_rows(broker.queue)

    # Preserve the idle loop used by module-level gather in older scripts.
    with asyncio.Runner(loop_factory=asyncio.new_event_loop) as runner:
        rows = runner.run(select())
    with _report(args.outfile):
        _write_stream(args.outfile, _render(rows, args.format, legacy_output=True))
    if args.log != logging.CRITICAL:
        _log_selection(args.log, args.command, source, len(rows))
    if args.show_stats:
        print(json.dumps(_summary(rows), sort_keys=True), file=sys.stderr)


def main(argv=None, *, app=None):
    """The Desktop owner may supply its live app only for run --port."""
    try:
        args = _parser().parse_args(_provider_args(argv))
        ssl_flags = (args.global_ssl or 0) + (getattr(args, 'verify_ssl', None) or 0)
        if ssl_flags > 1 or ssl_flags and args.command not in ('find', 'grab', 'run'):
            raise BrokerError('invalid_arguments')
        args.verify_ssl = bool(ssl_flags)
        if args.global_judges and args.command not in ('find', 'grab', 'run'):
            raise BrokerError('invalid_arguments')
        args.judges = ((args.global_judges or []) + (getattr(args, 'judges', None) or [])) or None
        if app is not None and args.command != 'run':
            raise BrokerError('invalid_source')
        if args.show_stats and args.command not in ('find', 'grab'):
            raise BrokerError('invalid_arguments')
        if args.command in ('scopes', 'run', 'preflight'):
            if args.global_timeout or args.global_connections or args.global_tries or args.provider_files or args.global_log:
                raise BrokerError('invalid_arguments')
            if args.command == 'run':
                return _run_script(args, app)
            if args.command == 'preflight':
                from .proxybroker_preflight import run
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
        if args.command == 'serve':
            from .proxybroker_serve import ServeError, run
            _split_directory(args)
            if ((args.list_accounts and (providers or args.input_file or args.strict or log))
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
                from .proxybroker_preflight import confirmed_filters
                args.review = confirmed_filters(args, providers, log)
                addresses = sources = None  # The review loads both lists after unlocking.
            else:
                addresses = _addresses(_input_data(args), personal_port=True)
                sources = _provider_lists(providers or None, cli=True)
            args.matches = _serve_filter(args.types, args.countries, 100 if args.limit is None else args.limit,
                                         args.max_resp_time[0] if args.max_resp_time else None,
                                         prefer_connect=args.prefer_connect, strict=args.strict,
                                         addresses=addresses, providers=sources)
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
    from . import proxybroker
    raise SystemExit(proxybroker.main())
