"""Opt-in public node lists and the bounded HTTPS download they share with subscriptions.

A public node belongs to a stranger, so nothing here runs without `consent=True`,
and every returned node is marked `source='public'`. The addresses come from
`public_sources.json`: lists that their authors publish openly, without a sign-in.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager, contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass, replace
from email.utils import parsedate_to_datetime
import functools
import importlib
import inspect
import ipaddress
from itertools import zip_longest
import json
import logging
import math
from pathlib import Path
import re
import socket
import ssl
import time
import zlib

import httpx

from proxy_workbench.network import pace
from . import modern
from .model import MAX_NAME, MAX_NODES, Node, UnblockError, unique


CATALOG = Path(__file__).parents[1].joinpath('public_sources.json')
FORMATS = ('links', 'base64', 'clash')
MAX_BYTES = 8 * 1024 * 1024
#: All lists together have about eight thousand servers. A choice of a country looks at every one of them.
MAX_LISTED = 20_000
MAX_URL = 4096
MAX_REDIRECTS = 5
MAX_ADDRESSES = 3
CONNECT_TIMEOUT = 6.0
FETCH_TIMEOUT = 20.0
COLLECT_TIMEOUT = 60.0
PARALLEL = 8
#: Seconds without an answer until the next address of the same list is asked beside this one.
NEXT_MIRROR = 4.0
#: Silence in the middle of a list. Some networks stop every foreign connection after its first 16 KB.
SILENCE = 5.0
#: Seconds until the servers of the lists that have arrived are handed over, while others are still on their way.
EARLY = 3.0
#: Seconds that the note about the services, `opens.json`, gets after the last list is there.
OPENS_GRACE = 1.0
BACKOFF_BASE = 30.0
MAX_BACKOFF = 600.0
_MAX_HTTP_CACHE = 64
USER_AGENT = 'proxy-workbench'
#: Reply headers a subscription may carry. Nothing else is kept.
HEADERS = ('subscription-userinfo', 'profile-title', 'profile-update-interval')
#: Fake-IP answers of a running TUN core. They lead into the tunnel, not to a local service.
#: The common IPv4 range, the IPv6 one of our own profiles and the default of sing-box.
_FAKE_IP = tuple(map(ipaddress.ip_network, ('198.18.0.0/15', 'fdfe:dcba:9877::/64', 'fc00::/18')))
_TRANSLATED = ipaddress.ip_network('64:ff9b::/96')
_LOCAL_TRANSLATED = ipaddress.ip_network('64:ff9b:1::/48')
_LOCAL_NAMES = ('.localhost', '.localdomain', '.local', '.internal', '.lan', '.home', '.corp', '.home.arpa')
_SOURCE_ID = re.compile(r'[a-z0-9][a-z0-9-]{1,39}')

#: Failures of the host itself rather than of one file on it.
_SILENT = frozenset({'source_timeout', 'source_unreachable', 'source_dns_error', 'source_private_address',
                     'source_tls_error'})

#: What a file for one country answers when there is no server today: no file, an empty one, or only unusable entries.
_NOTHING = frozenset({'source_not_found', 'source_empty', 'nothing_recognized'})

# httpx writes every requested address to its own log at INFO level, and httpcore the
# headers of a reply, redirects included, at DEBUG. The address of a subscription is a
# password, so records made by a fetch here are dropped.
_quiet = ContextVar('proxy_workbench_unblock_fetch', default=False)
_ear = ContextVar('proxy_workbench_unblock_ear', default=None)
_seed = ContextVar('proxy_workbench_unblock_seed', default=None)
_fallback = ContextVar('proxy_workbench_fallback_roots', default=())
_client_pool = ContextVar('proxy_workbench_unblock_client_pool', default=None)
_BACKOFF: dict[str, tuple[float, int]] = {}
_HTTP_CACHE: dict[str, tuple[str, str, bytes]] = {}


@contextmanager
def seeded(seed):
    """Run `collect` with this device's random spreading seed without changing its call signature."""
    token = _seed.set(seed)
    try:
        yield
    finally:
        _seed.reset(token)


@contextmanager
def with_fallback(roots):
    """Run `collect` with opt-in fallback roots without mutating global BACKUP_ROOTS."""
    token = _fallback.set(tuple(roots or ()))
    try:
        yield
    finally:
        _fallback.reset(token)


def reset_http_state():
    """Clear in-memory HTTP validator cache and 429/5xx backoff state."""
    _BACKOFF.clear()
    _HTTP_CACHE.clear()


def _parse_retry_after(value):
    if not value or type(value) is not str:
        return None
    text = value.strip()
    if text.isdigit():
        return min(MAX_BACKOFF, max(0.0, float(int(text))))
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    return min(MAX_BACKOFF, max(0.0, when.timestamp() - time.time()))


def note_backoff(host, status, retry_after=None):
    """Record exponential backoff for a host after HTTP 429 or 5xx."""
    if not host or not (status == 429 or 500 <= status <= 599):
        return
    _, strikes = _BACKOFF.get(host, (0.0, 0))
    strikes += 1
    delay = min(MAX_BACKOFF, BACKOFF_BASE * (2 ** min(strikes - 1, 5)))
    if retry_after is not None:
        delay = min(MAX_BACKOFF, max(delay, retry_after))
    _BACKOFF[host] = (time.monotonic() + delay, strikes)


def backed_off(host):
    """True while `host` is cooling down after HTTP 429 or 5xx."""
    entry = _BACKOFF.get(host)
    if entry is None:
        return False
    if time.monotonic() >= entry[0]:
        _BACKOFF.pop(host, None)
        return False
    return True


def clear_backoff(host):
    """Clear backoff state after a healthy response from `host`."""
    _BACKOFF.pop(host, None)


def _loggable(record):
    return not _quiet.get()


for _name in ('httpx', *(f'httpcore.{part}' for part in ('connection', 'http11', 'http2', 'proxy', 'socks'))):
    logging.getLogger(_name).addFilter(_loggable)       # a filter does not apply to child loggers


class Fetched(bytes):
    """A reply body that also remembers the subscription headers. `cut`: the connection ended before the body did."""

    cut = False

    def __new__(cls, body=b'', headers=None):
        item = super().__new__(cls, body)
        item.headers = {k.lower(): v for k, v in (headers or {}).items() if k.lower() in HEADERS}
        return item

    def __repr__(self):
        return f'Fetched({len(self)} bytes)'


def clean_url(value):
    """An absolute https address without a fragment. The text itself never reaches an error."""
    if type(value) is not str or not 0 < len(value.strip()) <= MAX_URL:
        raise UnblockError('invalid_url')
    code, url = 'invalid_url', None
    try:
        url = httpx.URL(value.strip())
    except (httpx.InvalidURL, ValueError):
        pass
    if url is not None and url.scheme == 'https' and url.host:
        return str(url.copy_with(fragment=None))
    if url is not None and url.scheme == 'http':
        code = 'https_required'
    raise UnblockError(code)


def _address(value):
    try:
        address = ipaddress.ip_address(str(value).split('%', 1)[0])
    except ValueError:
        return None
    return getattr(address, 'ipv4_mapped', None) or address


def public_host(value):
    """False for this computer, the local network and other addresses outside the internet."""
    address = _address(value)
    if address is not None:
        while isinstance(address, ipaddress.IPv6Address):
            if address in _LOCAL_TRANSLATED:
                return False
            inside = address.ipv4_mapped or address.sixtofour or (
                ipaddress.ip_address(int(address) & 0xffffffff) if address in _TRANSLATED else None)
            if inside is None:
                break
            address = inside
        return address.is_global and not address.is_multicast
    name = str(value).rstrip('.').lower()
    # A name without a dot is looked up in the local network. inet_aton spellings
    # such as 127.1 or 0x7f000001 are not host names.
    return '.' in name and not ('.' + name).endswith(_LOCAL_NAMES) and not re.fullmatch(
        r'(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+)){0,3}', name)


async def _resolve(host, port, allow_private):
    is_literal = _address(host) is not None
    if is_literal:
        found = [str(_address(host))]
    else:
        if not allow_private and not public_host(host):
            raise UnblockError('source_private_address')
        try:
            rows = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except (OSError, UnicodeError):
            rows = []
        found = list(dict.fromkeys(row[4][0] for row in rows))
        if not found:
            raise UnblockError('source_dns_error')
    # Blocking resolvers often answer with a local address, so it counts as no answer.
    # Fake-IP answers only come from DNS, never from a literal IP URL.
    usable = [ip for ip in found if allow_private or public_host(ip)
              or (not is_literal and any(_address(ip) in net for net in _FAKE_IP))]
    if not usable:
        raise UnblockError('source_private_address')
    # Both families take turns: a broken IPv6 network must not use up every attempt.
    first = [ip for ip in usable if (':' in ip) == (':' in usable[0])]
    second = [ip for ip in usable if ip not in first]
    return [ip for pair in zip_longest(first, second) for ip in pair if ip][:MAX_ADDRESSES]


def _refuse(status):
    if status in (401, 403):
        raise UnblockError('source_forbidden', status)
    if status in (404, 410):
        raise UnblockError('source_not_found', status)
    raise UnblockError('source_http_error', status)


class Ear:
    """When the download that somebody waits for has last received something. Whatever its task starts shares it."""

    at = 0.0

    @staticmethod
    def of_this_task():
        if (ear := _ear.get()) is None:
            _ear.set(ear := Ear())
        return ear


async def silence(tasks, seconds, ears):
    """Wait until one of the tasks is done or nothing has arrived for so many seconds. Returns those that are done.

    A slow line is not a silent one: the same file from a second address would only take its share of it.
    """
    end = time.monotonic() + seconds
    while True:
        done, _ = await asyncio.wait(tasks, timeout=max(0, end - time.monotonic()), return_when=asyncio.FIRST_COMPLETED)
        end = max(ear.at for ear in ears) + seconds
        if done or end <= time.monotonic():
            return done


async def _read(response, limit, body):
    """The whole reply. What has arrived is in `body` also after a failure."""
    ear = Ear.of_this_task()
    declared = response.headers.get('content-length', '')
    if declared.isdigit() and int(declared) > limit:
        raise UnblockError('source_too_large')
    encoding, decoder = response.headers.get('content-encoding', '').strip().lower(), None
    if encoding in ('gzip', 'x-gzip', 'deflate'):
        decoder = zlib.decompressobj(zlib.MAX_WBITS | 32)
    elif encoding not in ('', 'identity'):
        raise UnblockError('source_invalid')
    tried_raw_deflate = encoding != 'deflate'
    first_chunk = True
    # Unpacked here and not by httpx, which has no limit: a reply of 1 KB can hold gigabytes.
    async for chunk in response.aiter_raw():
        ear.at = time.monotonic()
        if decoder:
            if not chunk:
                continue
            try:
                body += decoder.decompress(chunk, limit + 1 - len(body))
            except zlib.error:
                if first_chunk and not tried_raw_deflate:
                    tried_raw_deflate = True
                    decoder = zlib.decompressobj(-zlib.MAX_WBITS)
                    body += decoder.decompress(chunk, limit + 1 - len(body))
                else:
                    raise
            first_chunk = False
        else:
            body += chunk
        if len(body) > limit:
            raise UnblockError('source_too_large')
        if decoder and decoder.eof:         # Anything after the end would only pile up in memory.
            break
    if decoder and not decoder.eof:         # A list that was cut must not replace a whole one.
        raise UnblockError('source_invalid')
    return Fetched(body, response.headers)


@functools.lru_cache(maxsize=1)
def _tls():
    from proxy_workbench.base import tls
    return tls.default_context()


@asynccontextmanager
async def _shared_clients():
    """Reuse `httpx.AsyncClient` instances across parallel fetches inside one `collect()`."""
    pool = {}
    token = _client_pool.set(pool)
    try:
        yield pool
    finally:
        _client_pool.reset(token)
        for client in pool.values():
            with suppress(Exception):
                await client.aclose()


class _Fetcher:
    """`await fetch(url)`: https only, bounded size, time and redirects."""

    def __init__(self, proxy, allow_private, max_bytes, timeout, verify, user_agent, partial=False):
        self.proxy, self.allow_private, self.partial = proxy, allow_private, partial
        self.max_bytes, self.timeout = max_bytes, timeout
        self.verify, self.user_agent = verify, user_agent

    async def __call__(self, url):
        token, detail, body = _quiet.set(True), None, bytearray()
        try:
            async with asyncio.timeout(self.timeout):
                return await self._follow(httpx.URL(clean_url(url)), body)
        except UnblockError as exc:
            code, detail = exc.code, exc.detail
        except (TimeoutError, httpx.TimeoutException):
            code = 'source_timeout'
        except zlib.error:
            code = 'source_invalid'
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as exc:
            code = 'source_tls_error' if _is_tls(exc) else 'source_unreachable'
        finally:
            _quiet.reset(token)
        if self.partial and body and code in ('source_timeout', 'source_unreachable'):
            found = Fetched(body)
            found.cut = True
            return found
        # Raised outside the handler: httpx exceptions keep the request and its address.
        raise UnblockError(code, detail)

    async def _follow(self, url, body):
        silence = min(self.timeout, SILENCE) if self.partial else self.timeout
        verify = self.verify or _tls()
        timeout = httpx.Timeout(self.timeout, connect=CONNECT_TIMEOUT, read=silence)
        pool = _client_pool.get()
        if pool is not None:
            key = (self.proxy or '', id(verify), bool(self.partial))
            client = pool.get(key)
            if client is None:
                client = pace.paced(httpx.AsyncClient(
                    proxy=self.proxy, verify=verify, trust_env=False,
                    follow_redirects=False, timeout=timeout))
                pool[key] = client
            for _ in range(MAX_REDIRECTS + 1):
                reply = await self._get(client, url, body, timeout)
                if isinstance(reply, Fetched):
                    return reply
                url = httpx.URL(clean_url(str(url.join(reply))))
            raise UnblockError('source_redirects')
        async with pace.paced(httpx.AsyncClient(
                proxy=self.proxy, verify=verify, trust_env=False, follow_redirects=False,
                timeout=timeout)) as client:
            for _ in range(MAX_REDIRECTS + 1):
                reply = await self._get(client, url, body)
                if isinstance(reply, Fetched):
                    return reply
                url = httpx.URL(clean_url(str(url.join(reply))))
        raise UnblockError('source_redirects')

    async def _get(self, client, url, body, timeout=None):
        """The body, or the address the server redirects to."""
        host = url.raw_host.decode('ascii')
        if self.proxy:
            # The proxy resolves the name, so the local resolver never sees it.
            if not self.allow_private and not public_host(host.strip('[]')):
                raise UnblockError('source_private_address')
            return await self._request(client, url, {}, {}, body, timeout)
        addresses = await _resolve(host.strip('[]'), url.port or 443, self.allow_private)
        for number, address in enumerate(addresses, 1):
            try:
                # Connect to the address that was checked, so a second lookup cannot replace it.
                return await self._request(client, url.copy_with(host=address),
                                           {'Host': url.netloc.decode('ascii')}, {'sni_hostname': host}, body, timeout)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if number == len(addresses):
                    raise

    async def _request(self, client, url, headers, extensions, body, timeout=None):
        cache_key = str(url.copy_with(host=extensions['sni_hostname'])) if extensions.get('sni_hostname') else str(url)
        host = extensions.get('sni_hostname') or url.raw_host.decode('ascii').strip('[]')
        req_headers = {'User-Agent': self.user_agent, 'Accept': '*/*', 'Accept-Encoding': 'gzip', **headers}
        cached = _HTTP_CACHE.get(cache_key) if self.partial else None
        if cached is not None:
            etag, modified, _ = cached
            if etag:
                req_headers['If-None-Match'] = etag
            if modified:
                req_headers['If-Modified-Since'] = modified
        extra = {} if timeout is None else {'timeout': timeout}
        async with client.stream('GET', url, headers=req_headers, extensions=extensions, **extra) as response:
            if response.status_code in (301, 302, 303, 307, 308) and response.headers.get('location'):
                return response.headers['location']
            if self.partial and response.status_code == 304 and cached is not None:
                clear_backoff(host)
                return Fetched(cached[2], response.headers)
            if response.status_code == 429 or 500 <= response.status_code <= 599:
                note_backoff(host, response.status_code, _parse_retry_after(response.headers.get('retry-after')))
                _refuse(response.status_code)
            if response.status_code != 200:
                _refuse(response.status_code)
            clear_backoff(host)
            result = await _read(response, self.max_bytes, body)
            if self.partial and not result.cut:
                etag = response.headers.get('etag', '')
                modified = response.headers.get('last-modified', '')
                if etag or modified:
                    if cache_key not in _HTTP_CACHE and len(_HTTP_CACHE) >= _MAX_HTTP_CACHE:
                        _HTTP_CACHE.pop(next(iter(_HTTP_CACHE)), None)
                    _HTTP_CACHE[cache_key] = (etag, modified, bytes(result))
            return result


def _is_tls(exc):
    while exc is not None:
        if isinstance(exc, ssl.SSLError):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def fetcher(*, proxy=None, allow_private=False, max_bytes=MAX_BYTES, timeout=FETCH_TIMEOUT,
            verify=None, user_agent=USER_AGENT, partial=False):
    """The default `fetch`. `proxy` sends the request through a running node, names included.

    `partial` is for lists of strangers' servers: what came before a cut is returned with `cut` set. A subscription
    has to come whole, or servers of the person would disappear without a word.
    """
    return _Fetcher(proxy, allow_private, max_bytes, timeout, verify, user_agent, partial)


async def download(fetch, url):
    """Call any `fetch(url)`, async or plain, and check what it returned."""
    if inspect.iscoroutinefunction(fetch) or isinstance(fetch, _Fetcher):
        body = await fetch(url)
    else:
        body = await asyncio.to_thread(fetch, url)
        if inspect.isawaitable(body):
            body = await body
    if not isinstance(body, (bytes, bytearray)):
        raise UnblockError('source_invalid')
    if len(body) > MAX_BYTES:
        raise UnblockError('source_too_large')
    return body


def parse(raw, source):
    """`formats.parse`, imported on first use: the parser is large and rarely needed."""
    return importlib.import_module('.formats', __package__).parse(raw, source)


@dataclass(frozen=True)
class Source:
    """One published list. `nodes` is the number of entries seen on the `checked` date.

    With `places` the list is one small file for each of these countries, and `{CC}` in its addresses is the code.
    """

    id: str
    url: str
    format: str
    homepage: str
    checked: str
    mirrors: tuple = ()
    region: str = 'any'         # the country its author tests from
    purpose: str = 'blocked'    # 'whitelist' lists target networks that allow only listed sites
    nodes: int = 0
    late: bool = False          # read only when many servers are wanted, such as those of one country
    places: tuple = ()

    def __post_init__(self):
        if (not _SOURCE_ID.fullmatch(self.id) or self.format not in FORMATS
                or self.purpose not in ('blocked', 'whitelist')
                or any(not re.fullmatch('[A-Z]{2}', code) for code in self.places)
                or any(clean_url(url) != url for url in (*self._addresses(*self.places[:1]), self.homepage))):
            raise UnblockError('invalid_source')

    def _addresses(self, place=None):
        return [url.replace('{CC}', place) if place else url for url in (self.url, *self.mirrors)]

    def of(self, place):
        """The file of one country."""
        url, *mirrors = self._addresses(place)
        return replace(self, url=url, mirrors=tuple(mirrors), places=())

    def public(self):
        return dict(id=self.id, homepage=self.homepage, format=self.format, checked=self.checked,
                    region=self.region, purpose=self.purpose, nodes=self.nodes)


FRESH_URL = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt'
# Add HTTPS origins without a trailing slash. /gh keeps signed_list.path_of and Desktop plans compatible.
BACKUP_ROOTS: tuple[str, ...] = ()
_BRANCH = FRESH_URL.removesuffix('fresh.txt')
BACKUP_PATH = httpx.URL(_BRANCH).path


def backup_roots():
    if type(BACKUP_ROOTS) is not tuple or len(BACKUP_ROOTS) > 5:
        raise UnblockError('invalid_source')
    for root in BACKUP_ROOTS:
        if type(root) is not str or not re.fullmatch(r'https://[a-z0-9.-]{1,253}', root):
            raise UnblockError('invalid_source')
        host = root.split('/')[2]
        if (not public_host(host) or host in ('raw.githubusercontent.com', 'cdn.jsdelivr.net', 'github.com')
                or host.endswith('.alt')
                or not host.split('.')[-1][:1].isalpha()
                or any(not re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', part)
                       for part in host.split('.'))):
            raise UnblockError('invalid_source')
    if len(set(BACKUP_ROOTS)) != len(BACKUP_ROOTS):
        raise UnblockError('invalid_source')
    return tuple(root + '/gh' for root in BACKUP_ROOTS)


#: Pre-checked list published every 3 hours by GitHub Actions; still a stranger's list with the same rules.
FRESH = Source(
    id='proxy-workbench-fresh',
    url=FRESH_URL,
    format='links',
    homepage='https://github.com/DavidVoitenko/proxy-workbench',
    checked='2026-12-23',
    mirrors=(
        'https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.txt',
        'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt',
    ),
    region='any',
    purpose='blocked',
    nodes=3000,
    late=False,
)


def fresh_country(code: str) -> Source:
    """Pre-checked per-country file (`servers/XX.txt`) with the same mirrors as `FRESH`."""
    normalized = str(code or '').strip().upper()
    if not re.fullmatch('[A-Z]{2}', normalized):
        raise UnblockError('invalid_country')
    return Source(
        id=f'proxy-workbench-country-{normalized.lower()}',
        url=f'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/servers/{normalized}.txt',
        format='links',
        homepage='https://github.com/DavidVoitenko/proxy-workbench',
        checked='2026-12-23',
        mirrors=(
            f'https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/servers/{normalized}.txt',
            f'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/{normalized}.txt',
        ),
        region=normalized.lower(),
        purpose='blocked',
        nodes=400,
        late=True,
    )


@functools.lru_cache(maxsize=1)
def catalog():
    """The bundled list, in the order it is offered."""
    data = json.loads(CATALOG.read_text(encoding='utf-8'))
    # The lists by country have a key of their own: a reader that does not know them must not ask for `{CC}`.
    result = (FRESH, *(Source(**{**row, **{name: tuple(row.get(name, ())) for name in ('mirrors', 'places')}})
                       for row in (*data['sources'], *data['countries'])))
    if len({item.id for item in result}) != len(result):
        raise UnblockError('invalid_source')
    return result


def _choose(sources):
    if sources is None:
        return catalog()
    known, chosen = {item.id: item for item in catalog()}, {}
    for item in [sources] if isinstance(sources, (str, Source)) else sources:
        item = item if isinstance(item, Source) else known.get(item)
        if item is None:
            raise UnblockError('unknown_source')
        chosen[item.id] = item
    if not chosen:
        raise UnblockError('unknown_source')
    return tuple(chosen.values())


#: What a person must know first. The interface translates by code.
RISKS = (
    ('owner_sees_sites', 'The owner of the server sees which sites you open and when.'),
    ('owner_reads_plain_http', 'The owner can read and change traffic that is not encrypted (http://).'),
    ('no_passwords_or_banks', 'Do not sign in, pay or open a bank through these servers.'),
    ('unknown_owner', 'Nobody knows who runs these servers. Some may exist to collect data.'),
    ('may_stop_any_time', 'They are shared with many people, can be slow and stop without notice.'),
)


def warning():
    """The warning to show before asking for consent."""
    return dict(code='public_nodes_risk', facts=[dict(code=code, text=text) for code, text in RISKS])


@dataclass(frozen=True)
class Report:
    """What one list gave. `skipped` counts entries by reason."""

    id: str
    state: str                  # 'ok' or 'failed'
    code: str | None
    nodes: int
    skipped: dict
    mirror: int | None = None   # 0 is the main address
    source_url: str | None = None
    verified: str = ''

    def public(self):
        return dict(id=self.id, state=self.state, code=self.code, nodes=self.nodes,
                    skipped=dict(self.skipped), mirror=self.mirror)


@dataclass(frozen=True)
class Collected:
    nodes: tuple
    reports: tuple
    removed: int = 0            # servers of the lists that were left out by `exclude`

    @property
    def complete(self):
        """False if a list did not answer: `Store.save_public(nodes, replace=found.complete)`."""
        return all(report.state == 'ok' and report.code is None for report in self.reports)

    def public(self):
        return dict(nodes=[node.public() for node in self.nodes], reports=[r.public() for r in self.reports],
                    complete=self.complete)


def plain(node):
    """True if the link to the server itself is readable on the way: it hides nothing from a provider."""
    if node.kind == 'hysteria2':
        realm = node.options.get('realm-opts') or {}
        return bool(realm.get('enable') and str(realm.get('server-url') or '').lower().startswith('http://'))
    return modern.unencrypted(node)


def _whole(raw):
    """The complete entries of a list that was cut: whole lines, and of base64 whole groups of four."""
    text = bytes(raw)
    if re.fullmatch(rb'[A-Za-z0-9+/_\s-]+', text):
        text = b''.join(text.split())
        text = base64.b64decode(text[:len(text) // 4 * 4], altchars=b'-_' if set(text) & set(b'-_') else None)
    return text.rpartition(b'\n')[0]


def _usable(raw, allow_plain):
    """Parse one list and drop entries a stranger should not be able to hand us."""
    from ..connection.pins import dial_hosts

    parsed = parse(_whole(raw) if getattr(raw, 'cut', False) else raw, 'public')
    nodes, skipped = [], {}
    for item in parsed.skipped:
        skipped[item.code] = skipped.get(item.code, 0) + 1
    for node in parsed.nodes:
        code = None
        if not all(map(public_host, dial_hosts(node))):
            code = 'local_server'       # a public list must not point the core at this network
        elif (reason := modern.warning(node)) in ('rc4', 'legacy_vmess', 'unsupported_version'):
            code = reason
        elif not allow_plain and plain(node):
            code = 'not_encrypted'
        if code:
            skipped[code] = skipped.get(code, 0) + 1
        else:
            nodes.append(node if node.source == 'public' else Node(node.name, node.options, 'public'))
    return nodes, skipped


def _expanded_mirrors(urls):
    """Expand GitHub raw and jsDelivr URLs with independent CDN mirrors without mutating Source."""
    result = []
    common, github_raw = 'https://cdn.jsdelivr.net/', 'https://raw.githubusercontent.com/'
    fallback_candidates = []
    for url in urls:
        if url not in result:
            result.append(url)
        if url.startswith(_BRANCH):
            path = url[len(_BRANCH):]
            if re.fullmatch(r'(?:fresh\.txt|servers/[A-Z]{2}\.txt|opens\.json)', path):
                for root in backup_roots():
                    candidate = root + BACKUP_PATH + path
                    if candidate not in result:
                        result.append(candidate)
                for root in _fallback.get():
                    candidate = root + BACKUP_PATH + path
                    if candidate not in fallback_candidates:
                        fallback_candidates.append(candidate)
    for url in list(result):
        if url.startswith(common):
            suffix = url[len(common):]
            for host in ('fastly', 'gcore', 'testingcf'):
                candidate = f'https://{host}.jsdelivr.net/{suffix}'
                if candidate not in result:
                    result.append(candidate)
        elif url.startswith(github_raw):
            candidate = f'https://cdn.statically.io/gh/{url[len(github_raw):]}'
            if candidate not in result:
                result.append(candidate)
    for candidate in fallback_candidates:
        if candidate not in result:
            result.append(candidate)
    return tuple(result)


def _ours(url, raw):
    """A list of this project from a mirror counts only with our signature. See signed_list.py."""
    from . import signed_list

    path = signed_list.path_of(url)
    if path is None:
        gh_path = signed_list.github_path_of(url)
        if gh_path is not None and bytes(raw).startswith(b'# signed 1 '):
            path = gh_path
        else:
            return raw
    sure = signed_list.proved(path, raw)
    if sure is None:
        raise UnblockError('source_invalid')
    if getattr(raw, 'cut', False) or not signed_list.whole(raw, sure):
        sure = Fetched(sure)
        sure.cut = True
    return sure


async def _collect_one(fetch, source, allow_plain, silent):
    """Ask the addresses of one list, the next one when nothing has come for a few seconds. The first whole answer wins.

    `silent` collects hosts that gave no answer to any list: a blocked host costs many seconds of waiting, so the
    lists learn from each other. Of a list that arrives nowhere whole its beginning is used, with a code of its own.
    """
    async def ask(number, url, ear):
        _ear.set(ear)
        detail = None
        try:
            async with asyncio.timeout(FETCH_TIMEOUT + NEXT_MIRROR + 1):      # It may try a second way itself.
                fetched = await download(fetch, url)
                from . import signed_list
                sig_checked = (signed_list.path_of(url) is not None
                               or (signed_list.github_path_of(url) is not None
                                   and bytes(fetched).startswith(b'# signed 1 ')))
                raw = _ours(url, fetched)
            ear.at = math.inf       # It is here. A slow computer that still reads it must not load it once more.
            nodes, skipped = await asyncio.to_thread(_usable, raw, allow_plain)
            cut = getattr(raw, 'cut', False)
            return nodes, Report(source.id, 'ok' if nodes else 'failed', 'source_cut' if cut else None if nodes
                                 else 'source_empty', len(nodes), skipped, number if nodes else None,
                                 url if nodes else None, ('ed25519' if sig_checked else 'tls') if nodes else ''), None
        except UnblockError as exc:
            code, detail = exc.code, exc.detail
        except TimeoutError:
            code = 'source_timeout'
        except Exception:
            # One broken list or a faulty custom fetch must not stop the others.
            code = 'source_failed'
        return [], Report(source.id, 'failed', code, 0, {}), detail

    best, running = ([], Report(source.id, 'failed', 'source_failed', 0, {})), {}
    left = [(number, url, httpx.URL(url).host)
            for number, url in enumerate(_expanded_mirrors((source.url, *source.mirrors)))]
    try:
        while left or running:
            if left:
                left.sort(key=lambda item: (backed_off(item[2]), item[2] in silent))
                number, url, name = left.pop(0)
                if backed_off(name) and (left or running or best[1].code in ('source_http_error', 'source_timeout')):
                    continue
                ear = Ear()
                running[asyncio.ensure_future(ask(number, url, ear))] = name, ear
            if left:
                done = await silence(running, NEXT_MIRROR, [ear for _, ear in running.values()])
            else:
                done, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            if not done:
                silent.update(name for name, _ in running.values())
            for task in done:
                (name, _), (nodes, report, detail) = running.pop(task), task.result()
                throttled = report.code == 'source_http_error' and type(detail) is int and (
                    detail == 429 or 500 <= detail <= 599)
                if throttled:
                    note_backoff(name, detail)
                if report.code in _SILENT or throttled:
                    silent.add(name)
                else:
                    silent.discard(name)
                if nodes and report.code is None:
                    return nodes, report
                if len(nodes) >= len(best[0]):
                    best = nodes, report
        return best
    finally:
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)


async def _collect_places(fetch, source, allow_plain, silent):
    """All countries of one list. A country without servers has no file or an empty one, which is no failure.

    When the time of `collect` is up, the countries that have arrived are kept. `code` says that others are missing,
    so that nobody takes them for countries without servers and drops those of yesterday.
    """
    gate = asyncio.Semaphore(PARALLEL)

    async def one(place):
        async with gate:
            return await _collect_one(fetch, source.of(place), allow_plain, silent)

    tasks = [asyncio.create_task(one(place)) for place in source.places]
    try:
        await asyncio.wait(tasks)
    except asyncio.CancelledError:          # `collect` raises it again itself if it was not only the time.
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    late = [], Report(source.id, 'failed', 'source_timeout', 0, {})
    found = [late if task.cancelled() else task.result() for task in tasks]
    lost = next((report.code for _, report in found if report.code not in (None, *_NOTHING)), None)
    nodes, skipped = [], {}
    # In turn, so that every country has some within a limit. The author names the country by the file only.
    for row in zip_longest(*([(place, node) for node in part] for place, (part, _) in zip(source.places, found))):
        nodes += [Node(f'{_flag(place)} {node.name}'[:MAX_NAME], node.options, 'public')
                  for place, node in filter(None, row)]
    for _, report in found:
        for code, count in report.skipped.items():
            skipped[code] = skipped.get(code, 0) + count
    if nodes:
        winner = next((report for _, report in found if report.state == 'ok' and report.source_url), None)
        return nodes, Report(source.id, 'ok', lost, len(nodes), skipped, max(
            report.mirror for _, report in found if report.state == 'ok'),
            winner.source_url if winner else None, winner.verified if winner else '')
    return [], Report(source.id, 'failed', lost or found[0][1].code, 0, skipped)


def _flag(place):
    return ''.join(chr(0x1F1E6 + ord(letter) - ord('A')) for letter in place)


def _merge(groups, limit, exclude=frozenset()):
    """Take one node from each list in turn, so a huge list cannot push out the small ones."""
    result, seen, queues = [], set(exclude), [iter(group) for group in groups]
    while queues and len(result) < limit:
        for queue in tuple(queues):
            node = next((n for n in queue if n.key not in seen), None)
            if node is None:
                queues.remove(queue)
                continue
            seen.add(node.key)
            result.append(node)
            if len(result) == limit:
                break
    return tuple(unique(result) if limit <= MAX_NODES else result)


async def collect(fetch=None, *, consent, sources=None, limit=2000, timeout=COLLECT_TIMEOUT,
                  allow_plain=False, exclude=frozenset(), early=None):
    """Download the chosen lists and return `Collected(nodes, reports)`.

    `consent` must be literally True, after `warning()` was shown. A list that fails
    is reported and does not affect the others. Servers reached without encryption
    are left out unless `allow_plain` is set. Servers whose keys are in `exclude` are only
    counted: others take their places within `limit`. Above `MAX_NODES` the names may repeat, and the result is not
    for one connection.

    One slow list holds up the whole answer. So `early(nodes)`, a coroutine function, gets what has arrived while
    others are still on their way: first after `EARLY` seconds, then whenever there is more.
    """
    if consent is not True:
        raise UnblockError('public_nodes_need_consent')
    if type(limit) is not int or not 1 <= limit <= MAX_LISTED:
        raise UnblockError('invalid_limit')
    chosen, fetch, gate, silent = _choose(sources), fetch or fetcher(), asyncio.Semaphore(PARALLEL), set()
    seed = _seed.get()
    if seed is not None:
        from . import spread

    def mix(group):
        return spread.shuffle_order(group, lambda node: node.key, seed) if seed is not None and group else group

    if sources is None and limit < MAX_NODES:       # A first press must not wait for lists it does not need.
        chosen = tuple(source for source in chosen if not source.late)

    async def one(source):
        async with gate:
            work = _collect_places if source.places else _collect_one
            return await work(fetch, source, allow_plain, silent)

    async def report(done_event):
        from ..service import fast as service_fast
        known = 0
        while True:
            if service_fast.EVENT_EARLY_LISTS:
                await done_event.wait()
                done_event.clear()
            else:
                await asyncio.sleep(EARLY)
            groups = [mix(task.result()[0]) for task in tasks if task.done() and not task.cancelled()]
            if (ready := sum(map(bool, groups))) > known:
                known = ready
                await early(await asyncio.to_thread(_merge, groups, limit, exclude))

    done_event = asyncio.Event()
    async with _shared_clients():
        tasks = [asyncio.create_task(one(source)) for source in chosen]
        for task in tasks:
            task.add_done_callback(lambda _: done_event.set())
        meanwhile = asyncio.create_task(report(done_event)) if early is not None else None
        from . import opens as opens_mod
        sink = opens_mod.current_sink()
        opens_task = (
            asyncio.create_task(sink.refresh_with(fetch, consent=True, silent=silent))
            if sink is not None and any(source.id == FRESH.id for source in chosen) and sink.due()
            else None
        )
        try:
            await asyncio.wait(tasks, timeout=timeout)
            if opens_task is not None:              # Only a hint about the order. No server waits for it longer than this.
                await asyncio.wait([opens_task], timeout=OPENS_GRACE)
        finally:
            if meanwhile is not None:
                meanwhile.cancel()
                await asyncio.gather(meanwhile, return_exceptions=True)
            if opens_task is not None:
                opens_task.cancel()
                await asyncio.gather(opens_task, return_exceptions=True)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    results = [([], Report(source.id, 'failed', 'source_timeout', 0, {})) if task.cancelled() else task.result()
               for source, task in zip(chosen, tasks)]
    # A list by country has looked where its servers come out. The title of the same server elsewhere is a guess.
    placed = {node.key: node for source, (found, _) in zip(chosen, results) if source.places for node in found}
    groups = [mix([placed.get(node.key, node) for node in found]) for found, _ in results]
    nodes = await asyncio.to_thread(_merge, groups, limit, exclude)
    removed = len({node.key for group in groups for node in group} & exclude) if exclude else 0
    if not nodes and not removed:
        raise UnblockError('public_sources_unavailable')
    return Collected(nodes, tuple(report for _, report in results), removed)
