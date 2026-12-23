"""Live ProxyBroker 0.3.2 work: public directories, protocol checks and checks before a personal port.

The saved-result adapter never opens a connection. This module does, and only
for an explicit `--public`, `--lvl` or `--dnsbl` request. Directories are read
by the ordinary Workbench collector into a temporary database, so there is one
downloader with one set of limits. A judge must first show this device its own
address and repeat a fresh marker. An answer through a proxy has to repeat its
own fresh marker as well, so a ready-made page never passes for the judge's.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from contextlib import ExitStack, aclosing
import errno
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import sqlite3
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlsplit

import httpcore
import httpx

from proxy_workbench.proxies.checks import anonymity
from proxy_workbench.base import branding, admission as core, private_dial as personal_dial
from proxy_workbench.proxies.export import formats
from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.checks.geography import geo, geoip
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.checks import probe_judge, engine as proxytool, reputation
from .cli import _cli_types, _destination, _local_logger, _render, _save
from .selection import (
    BrokerError, _HTTP_LEVELS, _LIVE_SCHEMES, _addresses, _async_input, _codes, _dnsbl, _find_types,
    _judge_urls, _latency_options, _live_providers, _selected_uri,
)


#: ProxyBroker 0.3.2 reads this many providers at once and then waits for the checks.
_AT_ONCE = 3
_SOURCE_TIMEOUT = 20
_PAGE = 512
_SMTP = 'CONNECT:25'
#: Judges of the 0.3.2 release that still echo a request, used when none is named.
DEFAULT_JUDGES = (
    'http://httpbin.org/get?show_env', 'https://httpbin.org/get?show_env', 'http://azenv.net/',
    'http://proxyjudge.us/azenv.php', 'smtp://smtp.gmail.com', 'smtp://aspmx.l.google.com',
)
_JUDGE_SCHEMES = dict.fromkeys(_LIVE_SCHEMES, 'http') | {'HTTPS': 'https', _SMTP: 'smtp'}
#: Protocols each kind of listed endpoint can be asked for.
_ENDPOINTS = {
    'http': frozenset(name for name, scheme in _LIVE_SCHEMES.items() if scheme == 'http'),
    'socks4': frozenset(('SOCKS4',)), 'socks5': frozenset(('SOCKS5',)),
}
_ENDPOINTS['https'], _ENDPOINTS['socks5h'] = _ENDPOINTS['http'], _ENDPOINTS['socks5']


class _Enough(Exception):
    """The consumer has all the rows it asked for."""


class _Judge:
    """One verified echo page. This device's addresses stay in memory and out of repr.

    `marks` are the proxy headers this page shows without any proxy, or None when
    they cannot be compared.
    """

    __slots__ = ('url', 'own', 'marks')

    def __init__(self, url, own, marks=()):
        self.url, self.own, self.marks = url, own, marks


class _Stream(httpcore.AsyncNetworkStream):
    def __init__(self, reader, writer):
        self._reader, self._writer = reader, writer

    async def read(self, max_bytes, timeout=None):
        return await self._reader.read(max_bytes)

    async def write(self, buffer, timeout=None):
        if buffer:
            self._writer.write(buffer)
            await self._writer.drain()

    async def aclose(self):
        self._writer.close()

    def get_extra_info(self, info):
        return None


class _Tunnel(httpcore.AsyncNetworkBackend):
    """Plain HTTP inside CONNECT, which httpx itself only offers for HTTPS."""

    def __init__(self, proxy):
        self._proxy = proxy

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        return _Stream(*await gateway.open_tunnel(self._proxy, host, port, ssl_context=proxytool.TLS))


class _IPv4(httpcore.AsyncNetworkBackend):
    """A direct connection that shows a judge the IPv4 address of this device."""

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        return _Stream(*await asyncio.open_connection(host, port, family=socket.AF_INET))


def _plain_client(backend, config):
    transport = httpx.AsyncHTTPTransport(verify=proxytool.TLS, trust_env=False)
    transport._pool = httpcore.AsyncConnectionPool(network_backend=backend)
    return httpx.AsyncClient(transport=transport, trust_env=False, follow_redirects=False,
                             timeout=proxytool.request_timeout(config))


async def _echo(client, url, method='GET'):
    """Return a judge page only if it repeats the marker of this very request."""
    marker = secrets.token_hex(8)
    headers = branding.merge_headers(branding.DEFAULT_REQUEST_PROFILE)
    headers['User-Agent'] += ' ' + marker
    async with client.stream(method, url, headers=headers) as response:
        # The request asks for identity. An unknown proxy could otherwise answer a few
        # kilobytes that expand to gigabytes, so nothing here is ever decompressed.
        if response.status_code != 200 or response.headers.get('content-encoding', 'identity').lower() != 'identity':
            raise ValueError('judge_answer')
        body = bytearray()
        async for chunk in response.aiter_raw():
            body += chunk
            if len(body) > anonymity.MAX_JUDGE_BYTES:
                raise ValueError('judge_size')
    if marker.encode() not in body:
        raise ValueError('judge_marker')
    return bytes(body)


async def _smtp(proxy, host):
    """Require a mail server's own 220 greeting on port 25. No message is started."""
    reader, writer = await gateway.open_tunnel(proxy, host, 25, ssl_context=proxytool.TLS)
    try:
        greeting = await reader.readuntil(b'\n')
        if greeting[:3] != b'220':
            raise ValueError('smtp_greeting')
        if greeting[3:4] != b'-':
            # RFC 5321 lets a client speak only after the last greeting line. Servers that
            # hold that line back list the address of a client that did not wait.
            writer.write(b'QUIT\r\n')
            await writer.drain()
    finally:
        writer.close()


def _marks(body):
    """Every line that shows a proxy header, with its addresses masked.

    Counted, so a header that appears twice differs from the same header once.
    None if they cannot be compared, because a value stands on the next line or
    several headers of the request share one line.
    """
    def mask(match):
        try:
            ipaddress.ip_address(match[0])
        except ValueError:
            return match[0]
        return '<ip>'

    lines = [re.sub(r'[0-9a-f:.]{3,45}', mask, line).strip(' \t,')
             for line in body.decode('utf-8', 'replace').lower().splitlines() if probe_judge.reveal_signals(line)]
    if any(line.endswith(('[', '(', '{', ':', '=', '>')) or branding.PRODUCT_ID.lower() in line for line in lines):
        return None
    return Counter(lines)


def _level(body, judge):
    """The 0.3.2 name of a confirmed level, or None when this judge cannot tell."""
    verdict = anonymity.classify_detail(body, judge.own)
    if not verdict['confirmed']:
        raise ValueError('judge_verdict')
    level = verdict['level']
    if judge.marks is None and level != 'transparent':
        return None
    if level == 'anonymous' and judge.marks and verdict.get('exit_ip'):
        # As in 0.3.2, a header that the judge's own front end adds to every request,
        # such as X-Forwarded-For at httpbin.org, says nothing about the proxy.
        shown = _marks(body)
        if shown is not None and shown <= judge.marks:
            level = 'elite'
    return _HTTP_LEVELS[level]


async def _verify_judge(url, method, timeout):
    """0.3.2 also drops a judge that does not show this device its own address."""
    config = dict(anonymity=dict(judge_url=url), timeout=timeout)

    async def page(client):
        async with client:
            return await _echo(client, url, method)

    def ordinary():
        return httpx.AsyncClient(trust_env=False, verify=proxytool.TLS, follow_redirects=False,
                                 timeout=proxytool.request_timeout(config))

    async def direct():
        if url.lower().startswith('http://'):
            # Only a plain page tells a level. Most proxies are reached over IPv4 and leak
            # that address, also when this device reached the judge itself over IPv6.
            try:
                async with asyncio.timeout(timeout):
                    return await page(_plain_client(_IPv4(), config))
            except OSError:
                pass
        try:
            return await page(ordinary())
        except httpx.ConnectError:
            return await page(ordinary())

    try:
        async with asyncio.timeout(2 * timeout):
            # The whole search depends on these requests. One refused connection decides nothing.
            try:
                own = await proxytool.detect_own_ips(config)
            except httpx.ConnectError:
                own = await proxytool.detect_own_ips(config)
            body = await direct()
            own |= anonymity.extract_public_ips(body, global_only=False) - set(await _resolved(urlsplit(url).hostname))
    except (OSError, ValueError, httpx.HTTPError, httpx.InvalidURL):
        return None
    return _Judge(url, own, _marks(body))


async def _mail_host(url, timeout):
    """0.3.2 also drops a mail host without an address. Every proxy would fail on it."""
    host = urlsplit(url).hostname
    try:
        async with asyncio.timeout(timeout):
            return host if await _resolved(host) else None
    except (OSError, UnicodeError):
        return None


async def _find_judges(types, levels, urls, timeout, post=False):
    """Working judges for every requested protocol. Never drop a protocol silently."""
    # The page of httpbin.org that takes both the GET for this device's address and the POST checks.
    urls = urls or [url.replace('/get?', '/anything?') if post else url for url in DEFAULT_JUDGES]
    wanted = {_JUDGE_SCHEMES[name] for name in types}
    found, hosts = await asyncio.gather(
        asyncio.gather(*(_verify_judge(url, 'POST' if post else 'GET', timeout) for url in urls
                         if urlsplit(url).scheme in wanted - {'smtp'})),
        asyncio.gather(*(_mail_host(url, timeout) for url in urls if urlsplit(url).scheme in wanted & {'smtp'})))
    found = [judge for judge in found if judge]
    # One judge may see only the IPv6 address of this device and another only the IPv4 one.
    # A proxy can leak either to both of them.
    own = frozenset().union(*(judge.own for judge in found))
    for judge in found:
        judge.own = own
    result = {}
    for name in types:
        scheme = _JUDGE_SCHEMES[name]
        if name == _SMTP:
            result[name] = [host for host in hosts if host]
        else:
            result[name] = [judge for judge in found if urlsplit(judge.url).scheme == scheme
                            and not (name == 'CONNECT:80' and urlsplit(judge.url).port not in (None, 80))]
        if name == 'HTTP':
            # Report a level whenever some judge can tell it. A page that cannot is the last resort.
            result[name] = ([judge for judge in result[name] if judge.marks is not None]
                            or (not levels and result[name]))
        if not result[name]:
            raise BrokerError('judge_unavailable')
    return result


async def _resolved(host):
    try:
        return [str(ipaddress.ip_address(host))]
    except ValueError:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
        return list(dict.fromkeys(info[4][0] for info in infos))


async def _dnsbl_state(addresses, zones, timeout):
    """`listed`, `clear` or `unknown`. A zone that refused to answer clears nothing."""
    states = {answer['status'] for address in addresses
              for answer in await reputation.check_dnsbl(address, sorted(zones), min(timeout, 5))}
    return 'listed' if 'listed' in states else 'clear' if states == {'clear'} else 'unknown'


def _lookup_slots():
    """How many DNS checks may run at once.

    Lookups share the loop's worker threads, and their timeout starts when they are
    queued. More of them than threads would reject clean addresses at random. Some
    threads stay free for the names that the protocol checks themselves resolve.
    """
    threads = min(32, (getattr(os, 'process_cpu_count', os.cpu_count)() or 1) + 4)
    return threads - max(1, threads // 4)


async def _unless(stopped, work):
    """Finish one check, or cancel it as soon as the owner stops."""
    tasks = asyncio.ensure_future(work), asyncio.ensure_future(stopped)
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        return await tasks[0] if tasks[0].done() else None
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class PublicSearch:
    """One live 0.3.2 search. Its judges, addresses and providers never enter repr or errors."""

    def __init__(self, timeout=8, max_conn=200, max_tries=3, judges=None, providers=None, data=None):
        for value, high in ((timeout, 60), (max_conn, 500), (max_tries, 10)):
            if type(value) is not int or not 1 <= value <= high:
                raise BrokerError('invalid_arguments')
        self._timeout, self._max_conn, self._max_tries = timeout, max_conn, max_tries
        self._judge_urls = _judge_urls(judges, smtp=True) if judges is not None else ()
        self._urls, self._only = _live_providers(providers)
        self._denylist = self._countries = None
        self._data = None
        if data is not None:
            # An existing workspace adds its own source selection, denylist and country database.
            try:
                self._data = Path(os.fspath(data)).resolve(strict=True)
                if not self._data.is_dir():
                    raise ValueError
            except (OSError, ValueError, TypeError):
                raise BrokerError('invalid_database') from None
            self._denylist = proxytool.load_local_denylist(self._data)
            if self._denylist.error:
                raise BrokerError('denylist_unavailable')

    def _sources(self, schemes):
        """The user's own selection, or every bundled list. Quick lists come first."""
        if self._urls:
            return list(self._urls)
        try:
            chosen = proxytool.resolve_collect_sources(SimpleNamespace(data=self._data, persist_selection=False))
        except (OSError, ValueError):
            raise BrokerError('directories_unavailable') from None
        chosen = [item for item in chosen if type(item) is not dict or not item.get('protocols')
                  or schemes.intersection(item['protocols'])]
        return sorted(chosen, key=lambda item: type(item) is not dict or 'quick' not in item.get('sets', ()))

    async def _collected(self, schemes):
        """Read a few directories at a time, only as far as the caller consumes them."""
        sources = self._sources(schemes)
        found = failed = position = 0
        try:
            with tempfile.TemporaryDirectory(prefix='proxy-workbench-directories-',
                                             ignore_cleanup_errors=True) as folder:
                conn = proxytool.open_db(Path(folder) / 'directories.sqlite3')
                try:
                    for start in range(0, len(sources), _AT_ONCE):
                        report = await proxytool.collect(
                            conn, sources[start:start + _AT_ONCE], (), _SOURCE_TIMEOUT,
                            denylist=self._denylist, quiet=True)
                        failed += sum(bool(item.get('error')) for item in report['sources'])
                        while page := conn.execute(
                                'SELECT c.rowid, c.proxy, m.country FROM candidates c '
                                'LEFT JOIN candidate_meta m ON m.proxy=c.proxy '
                                'WHERE c.rowid>? ORDER BY c.rowid LIMIT ?', (position, _PAGE)).fetchall():
                            for position, uri, country in page:
                                found += 1
                                yield uri, country
                            # Rows that a filter drops give running checks no other turn.
                            await asyncio.sleep(0)
                finally:
                    conn.close()
        except (OSError, sqlite3.Error):
            # A full or read-only temporary disk. One failed directory never gets here.
            raise BrokerError('directories_unavailable') from None
        if failed and not found:
            raise BrokerError('directories_unavailable')

    async def _entries(self, schemes, listed=None, *, check=True):
        """Every endpoint to consider with its country, after the local filters and the denylist."""
        if self._data is not None and self._countries is None:
            try:
                self._countries = await asyncio.to_thread(
                    geoip.CountryDB.load_optional, geoip.default_path(self._data))
            except (OSError, ValueError, EOFError):
                raise BrokerError('geoip_unavailable') from None
        # An address without a protocol becomes several entries. Another line may name one
        # of them, and a denylist can name an endpoint together with its protocol.
        seen = set()

        def wanted(uri):
            return (uri.partition(':')[0] in schemes and uri not in seen and _selected_uri(uri, self._only)
                    and not (self._denylist and self._denylist.match(uri)))

        if listed is None:
            unnamed = check and any(spec.startswith('text ') for spec in self._urls)
            async with aclosing(self._collected(schemes)) as rows:
                async for uri, country in rows:
                    # A page that names no protocol lists every address as HTTP. 0.3.2 then tries them all.
                    for item in (self._kinds(uri.partition('://')[2], schemes)
                                 if unnamed and uri.startswith('http://') else (uri,)):
                        if wanted(item):
                            if unnamed:
                                seen.add(item)
                            yield item, self._country(uri, country)
            return
        for entry in sorted(listed):
            for uri in (entry,) if '://' in entry else self._kinds(entry, schemes):
                if wanted(uri):
                    seen.add(uri)
                    yield uri, self._country(uri, None)

    @staticmethod
    def _kinds(address, schemes):
        """A bare address may be any requested kind of proxy, as in 0.3.2."""
        return [f'{scheme}://{address}' for scheme in ('http', 'socks5', 'socks4') if scheme in schemes]

    def _country(self, uri, claimed):
        return self._countries and self._countries.country_of(uri) or claimed

    @staticmethod
    def _row(uri, country, latency=None, **evidence):
        from .queue import Geo, Proxy

        scheme, host, port = formats.split(uri)
        info = geo.country(country)
        now = time.time()
        return Proxy(host, port, scheme, Geo(country, info.name_en if info else None), latency, now,
                     now + core.DEFAULT_MAX_AGE_SECONDS, _live=True, **evidence)

    async def _probe(self, uri, name, judge, method):
        """One 0.3.2 negotiation and, except for SMTP, one marked request to a judge."""
        if name == _SMTP:
            return await _smtp(uri, judge)
        config = dict(timeout=self._timeout)
        client = (_plain_client(_Tunnel(uri), config) if name == 'CONNECT:80'
                  else proxytool.proxy_client(uri, config))
        async with client:
            body = await _echo(client, judge.url, method)
        level = _level(body, judge)
        return level if name == 'HTTP' else None

    async def _check(self, uri, country, wanted, plan):
        """Test one endpoint in the display order of 0.3.2. Only a timeout is retried."""
        host = formats.split(uri)[1]
        if plan.zones:
            async with plan.lookups:
                try:
                    async with asyncio.timeout(self._timeout):
                        addresses = await _resolved(host)
                except (OSError, UnicodeError):
                    return None
                if await _dnsbl_state(addresses, plan.zones, self._timeout) != 'clear':
                    return None
        passed, events, level = [], [], None
        for name in (name for name in _LIVE_SCHEMES if name in wanted):
            for _ in range(self._max_tries):
                started, result, retry = time.monotonic(), False, False
                try:
                    async with asyncio.timeout(self._timeout):
                        result = await self._probe(uri, name, secrets.choice(plan.judges[name]), plan.method)
                except (TimeoutError, httpx.TimeoutException):
                    retry = True
                except Exception as exc:  # A broken proxy raises more than network errors.
                    local = proxytool.local_os_error(exc)
                    # Linux without IPv6, the default in many containers, reports each listed IPv6
                    # address as unavailable here. The other addresses still have to be checked.
                    if local is not None and not (local.errno == errno.EADDRNOTAVAIL and ':' in host):
                        # Out of descriptors or offline. That says nothing about the proxy.
                        raise BrokerError('local_network') from None
                events.append((result is not False, time.monotonic() - started))
                if not retry:
                    break
            if result is not False:
                if name != 'HTTP':
                    passed.append(name)
                elif not plan.levels or result in plan.levels:
                    passed.append(name)
                    level = result
            # A named level always needs its own HTTP answer, as in a saved selection.
            if name not in passed and (plan.strict or name == 'HTTP' and plan.levels):
                return None
        if not passed:
            return None
        times = [seconds for ok, seconds in events if ok]
        return self._row(uri, country, sum(times) / len(times), _checked_types=tuple(passed), _working=True,
                         _counts=(len(events), len(events) - len(times)), _events=tuple(events), _http_level=level)

    async def find(self, emit, types, *, levels=None, strict=False, post=False, zones=None, regions=None,
                   maximum=None, listed=None):
        """Check entries until `emit` returns False. Rows arrive in the order they pass."""
        schemes = {scheme for scheme, names in _ENDPOINTS.items()
                   if (types <= names if strict else names & types) and (not levels or 'HTTP' in names)}
        if not schemes:
            raise BrokerError('invalid_filter')  # No single endpoint is both an HTTP and a SOCKS proxy.
        plan = SimpleNamespace(levels=levels, strict=strict, zones=zones, method='POST' if post else 'GET',
                               lookups=asyncio.Semaphore(_lookup_slots()),
                               judges=await _find_judges(types, levels, self._judge_urls, self._timeout, post))
        width = min(self._max_conn, proxytool.open_fd_budget(self._max_conn) // proxytool.FDS_PER_REQUEST)
        slots, turn = asyncio.Semaphore(width), asyncio.Lock()
        full = False

        async def one(uri, country):
            nonlocal full
            try:
                row = await self._check(uri, country, types & _ENDPOINTS[uri.partition(':')[0]], plan)
                if row is None or maximum is not None and row.avg_resp_time > maximum:
                    return
                async with turn:
                    if not full and not await emit(row):
                        full = True
                        raise _Enough
            finally:
                slots.release()

        try:
            async with asyncio.TaskGroup() as group, aclosing(self._entries(schemes, listed)) as entries:
                async for uri, country in entries:
                    if regions is None or country in regions:
                        await slots.acquire()
                        group.create_task(one(uri, country))
        except BaseExceptionGroup as failed:
            errors = [error for error in failed.exceptions if not isinstance(error, _Enough)]
            if errors:
                raise errors[0] from None

    async def grab(self, emit, *, types=None, regions=None):
        """Pass on listed addresses without connecting to any of them."""
        schemes = {scheme for scheme, names in _ENDPOINTS.items() if types is None or names & types}
        async with aclosing(self._entries(schemes, check=False)) as entries:
            async for uri, country in entries:
                if ((regions is None or country in regions)
                        and not await emit(self._row(uri, country, _unchecked=True))):
                    return

    async def publish(self, deliver, *, check, types=None, data=None, countries=None, post=False, strict=False,
                      dnsbl=None, limit=0, max_latency_ms=None, sort=None, page_size=None, cursor=None,
                      outfile=None, format=None, legacy_output=False):
        """The body of a Broker find or grab. `deliver` takes a sequence of finished rows."""
        if (any(value is not None for value in (sort, page_size, cursor))
                or type(post) is not bool or type(strict) is not bool
                or not check and (post or strict or data is not None or dnsbl is not None
                                  or max_latency_ms is not None)):
            raise BrokerError('unsupported_mode')
        if type(limit) is not int or limit < 0:
            raise BrokerError('invalid_limit')
        if check and types is None:
            raise BrokerError('types_required')
        requested, levels = _find_types(types, (), _LIVE_SCHEMES) if types is not None else (None, None)
        if levels and not check:
            raise BrokerError('unsupported_mode')
        options = dict(types=requested, regions=_codes(countries, countries=True))
        if check:
            options.update(levels=levels, strict=strict, post=post, zones=_dnsbl(dnsbl, self),
                           maximum=_latency_options(max_latency_ms, None)[0],
                           listed=await asyncio.to_thread(_addresses, await _async_input(data), live=True))
        destination = _destination(outfile, format)
        rows, count = [], 0

        async def emit(row):
            nonlocal count
            if legacy_output:
                from .queue import replace
                row = replace(row, _legacy_output=True)
            if destination:
                rows.append(row)
            else:
                await deliver((row,))
            count += 1
            return not limit or count < limit

        await (self.find if check else self.grab)(emit, **options)
        if destination:
            # Publish before queue delivery, so an output failure releases no rows.
            await asyncio.to_thread(_save, destination, _render(rows, format, legacy_output=legacy_output))
            await deliver(rows)


class AccountScreen:
    """Live --lvl and --dnsbl requirements for one personal account, measured before its port is offered."""

    def __init__(self, levels=None, zones=None, judges=None, timeout=8):
        self._levels, self._zones, self._timeout = levels, zones, timeout
        self._judge_urls = _judge_urls(judges) if judges is not None else ()
        if self._judge_urls and (not levels or not any(url.lower().startswith('http://') for url in self._judge_urls)):
            raise BrokerError('invalid_arguments')

    def accepts(self, uri):
        """Only a plain HTTP request to an HTTP(S) proxy has a level."""
        return not self._levels or uri.startswith(('http://', 'https://'))

    async def address(self, endpoint):
        """Require a clear answer from each zone for every address that can be dialled."""
        if not self._zones:
            return
        try:
            found = await personal_check.resolve_address(endpoint, dual=True)
        except (OSError, ValueError):
            raise BrokerError('dnsbl_unconfirmed') from None
        state = await _dnsbl_state(found if isinstance(found, personal_dial.Pair) else (found,),
                                   self._zones, self._timeout)
        if state != 'clear':
            raise BrokerError('account_filter_mismatch' if state == 'listed' else 'dnsbl_unconfirmed')

    async def level(self, proxy):
        """Send the marked request through the account's own loopback listener and its budget."""
        if not self._levels:
            return
        judges = await _find_judges({'HTTP'}, self._levels, self._judge_urls, self._timeout)
        try:
            async with asyncio.timeout(self._timeout):
                async with httpx.AsyncClient(proxy=proxy, trust_env=False, follow_redirects=False,
                                             timeout=self._timeout) as client:
                    judge = secrets.choice(judges['HTTP'])
                    level = _level(await _echo(client, judge.url), judge)
        except (OSError, ValueError, httpx.HTTPError, httpx.InvalidURL):
            raise BrokerError('level_unconfirmed') from None
        if level not in self._levels:
            raise BrokerError('account_filter_mismatch')

    async def lease(self, lease):
        """The Python counterpart for a listener that is already running in this process."""
        listener = lease._binding._service
        if self._levels and listener._prefer_connect:
            raise BrokerError('unsupported_mode')

        async def measure():
            await self.address(listener.endpoint)
            await self.level(f'http://127.0.0.1:{lease.port}')

        await _unless(lease.wait_closed(), measure())

    def _measure(self, desk, args, stop):
        from . import serve as service

        async def stopped():
            while not stop.is_set():
                await asyncio.sleep(.1)

        with desk.lock:
            item, = desk._selected(dict(ids=[args.account], expected_accesses=[['file', args.revision]]))
            if not service._fresh(item):
                raise service.ServeError('check_first')
            if not args.matches(item):
                raise service.ServeError('account_filter_mismatch')
        asyncio.run(_unless(stopped(), self.address(personal.parse_entry(item['proxy']).endpoint)))
        if not self._levels or stop.is_set():
            return
        # A separate short listener with a one-time password. No other local process
        # can use the account before the level is known, and the bytes are accounted.
        with desk.lock:
            desk._open_listener([item], dict(confirm=True), protected=True)
            listener = desk.listener
        try:
            asyncio.run(_unless(stopped(), self.level(
                httpx.Proxy(f'http://127.0.0.1:{listener.port}', auth=('workbench', listener.token)))))
        finally:
            with desk.lock:
                if desk.listener is listener:
                    try:
                        desk._close_listener()
                    finally:
                        desk._save_file()

    def run(self, args):
        """proxybroker_serve.run with these checks between unlocking the file and listening."""
        from . import serve as service

        service._validate(args)
        with service._file_desk(args.data, args.passphrase_stdin) as desk, ExitStack() as stack:
            stop = threading.Event()
            if threading.current_thread() is threading.main_thread():
                for number in (signal.SIGINT, signal.SIGTERM):
                    stack.callback(signal.signal, number, signal.signal(number, lambda *_: stop.set()))
            try:
                self._measure(desk, args, stop)
            except BrokerError as exc:
                raise service.ServeError(str(exc)) from None
            if not stop.is_set():
                service._serve(desk, args, stop)
        return 0


def serve_screen(args):
    """The --lvl and --dnsbl part of a parsed serve command, or None for the ordinary path."""
    if not args.anon_lvl and args.dnsbl is None:
        if args.judges:
            raise BrokerError('invalid_arguments')
        return None
    if (args.list_accounts or args.udp_target or args.pac or args.preview_pac or args.dns_profile
            or args.confirm_preflight
            or args.anon_lvl and [name.upper() for name in args.types or ()].count('HTTP') != 1):
        raise BrokerError('invalid_arguments')
    return AccountScreen(frozenset(args.anon_lvl or ()) or None, _dnsbl(args.dnsbl, args, cli=True), args.judges)


#: What the saved-result options mean together with --public.
_PUBLIC_HELP = {
    'types': 'With --public also SOCKS4, CONNECT:80 and CONNECT:25',
    'anon_lvl': 'With --public the level is measured now, by default with public judges',
    'post': 'With --public send an empty POST to the judge instead of GET',
    'dnsbl': 'With --public query these zones now',
    'judges': 'With --public ask these http, https or smtp://HOST judges now',
    'providers': 'With --public also directory URLs, read instead of the bundled list',
    'input_file': 'With --public check this list instead of any directory',
    'workbench_data': 'With --public use its source selection, denylist and country database',
    'timeout': 'With --public seconds per check (1–60)',
    'max_conn': 'With --public concurrent checks (1–500)',
    'max_tries': 'With --public attempts after a timeout',
}


def extend_parser(parser):
    """Add the live options to the saved-result grammar, for the command and for shell completion."""
    for action in parser._actions:
        if action.dest == 'global_judges':
            action.help += '. With find --public or serve --lvl ask these judges now'
    commands = next(action.choices for action in parser._actions if isinstance(action, argparse._SubParsersAction))
    for name in ('find', 'grab'):
        command = commands[name]
        for action in command._actions:
            if action.dest in ('timeout', 'max_conn'):
                action.type, action.choices = int, None
            elif action.dest == 'max_tries':
                action.choices = ('1', '2', '3')
            if action.dest in _PUBLIC_HELP and (name == 'find' or action.dest in ('providers', 'workbench_data')):
                action.help = f'{action.help}. {_PUBLIC_HELP[action.dest]}'
        command.add_argument('--public', action='store_true', help=(
            'Read public Workbench directories and check each address now, or check your own --data FILE'
            if name == 'find' else 'Read public Workbench directories and print addresses without checking them'))
    commands['run']._mutually_exclusive_groups[0].add_argument(
        '--public', action='store_true',
        help='Let the script search public Workbench directories and check addresses itself')
    commands['run'].add_argument('--workbench-data', action='append', metavar='DIR',
                                 help=_PUBLIC_HELP['workbench_data'])
    serve = commands['serve']
    serve.add_argument('--lvl', '--level', dest='anon_lvl', nargs='+', type=str.title,
                       choices=tuple(_HTTP_LEVELS.values()),
                       help='Measure the HTTP level through the account before listening, '
                            'with --judge pages or public ones by default')
    serve.add_argument('--dnsbl', nargs='+', action='extend', metavar='ZONE',
                       help='Query these DNSBL zones before listening and require a clear answer from each')
    return parser


def _print(text):
    """Write to standard output now. False means that its reader has left."""
    try:
        sys.stdout.write(text)
        sys.stdout.flush()
        return True
    except OSError as exc:
        # Windows reports a closed pipe as an invalid argument.
        if not isinstance(exc, BrokenPipeError) and not (os.name == 'nt' and exc.errno == errno.EINVAL):
            raise BrokerError('output_unavailable') from None
    try:
        # Keep the interpreter's final flush quiet as well.
        with open(os.devnull, 'wb') as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
    except (OSError, ValueError):
        pass
    return False


def _until_signal(work):
    """Run one search and return 0, or the usual code of Ctrl+C or SIGTERM.

    0.3.2 also ends the report cleanly on Ctrl+C and keeps everything found so far.
    SIGTERM, for example from `timeout` or a container, would leave the temporary
    directory list behind.
    """
    async def main():
        loop, task = asyncio.get_running_loop(), asyncio.current_task()
        with ExitStack() as stack:
            if threading.current_thread() is threading.main_thread():
                stack.callback(signal.signal, signal.SIGTERM, signal.signal(
                    signal.SIGTERM, lambda *_: loop.call_soon_threadsafe(task.cancel)))
            await work

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        return 128 + signal.SIGINT
    except asyncio.CancelledError:
        return 128 + signal.SIGTERM
    return 0


def command(args, providers, log):
    """find or grab with --public. Lines appear as they pass, JSON and files once at the end."""
    from .queue import _count, _input_data, _output_rows, _summary

    if (any(getattr(args, name, None) is not None for name in (
            'file', 'collection', 'collection_revision', 'profile', 'profile_revision', 'page_size', 'cursor', 'sort'))
            or args.verified_types or args.data and args.input_file
            or any(len(group or ()) > 1 for group in (args.data, args.workbench_data, args.outfile, args.format))):
        raise BrokerError('invalid_arguments')
    if args.limit < 0:
        raise BrokerError('invalid_limit')
    check = args.command == 'find'
    args.input_file = args.data or args.input_file
    if not check and (args.input_file or args.strict or args.judges or args.max_latency_ms is not None):
        raise BrokerError('invalid_arguments')
    if check and not args.types:
        raise BrokerError('types_required')
    search = PublicSearch(*(default if value is None else value for value, default in (
        (args.timeout, 8), (args.max_conn, 200), (args.max_tries, 3))), args.judges, providers or None,
        args.workbench_data[0] if args.workbench_data else None)
    types = _cli_types(args, ())
    requested, levels = _find_types(types, (), _LIVE_SCHEMES) if types else (None, None)
    options = dict(types=requested, regions=_codes(args.countries, countries=True))
    if check:
        options.update(levels=levels, strict=args.strict, post=args.post, zones=_dnsbl(args.dnsbl, search, cli=True),
                       maximum=_latency_options(args.max_latency_ms, None)[0],
                       listed=_addresses(_input_data(args), live=True))
    outfile = args.outfile[0] if args.outfile else '-'
    format = args.format[0] if args.format else None
    destination = _destination(outfile, format) if outfile != '-' else None
    lines = destination is None and format != 'json'
    rows, counts, closed = [], _summary(()), False

    async def emit(row):
        nonlocal closed
        _count(counts, row)
        row, = _output_rows([row], args.legacy_output)
        if lines:
            if not _print(_render([row], format)):
                closed = True
                return False
        else:
            rows.append(row)
        return not args.limit or counts['selected'] < args.limit

    code = _until_signal((search.find if check else search.grab)(emit, **options))
    if not lines:
        content = _render(rows, format, legacy_output=args.legacy_output)
        if destination:
            _save(destination, content)
        else:
            closed = not _print(content)
    if closed:
        return 0
    if log:
        logger = _local_logger(log[0])
        logger.debug('%s source: %s', args.command, 'own list' if args.input_file else 'public directories')
        if not counts['selected']:
            logger.warning('%s: no matching addresses', args.command)
        logger.info('%s: selected %d', args.command, counts['selected'])
    if args.show_stats:
        print(json.dumps(counts, sort_keys=True), file=sys.stderr)
    return code
