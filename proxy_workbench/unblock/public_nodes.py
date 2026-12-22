"""Opt-in public node lists and the bounded HTTPS download they share with subscriptions.

A public node belongs to a stranger, so nothing here runs without `consent=True`,
and every returned node is marked `source='public'`. The addresses come from
`public_sources.json`: lists that their authors publish openly, without a sign-in.
"""
from __future__ import annotations

import asyncio
from contextvars import ContextVar
from dataclasses import dataclass, replace
import functools
import importlib
import inspect
import ipaddress
from itertools import zip_longest
import json
import logging
from pathlib import Path
import re
import socket
import ssl
import zlib

import httpx

from .. import pace
from .model import MAX_NAME, MAX_NODES, Node, UnblockError, unique


CATALOG = Path(__file__).with_name('public_sources.json')
FORMATS = ('links', 'base64', 'clash')
MAX_BYTES = 8 * 1024 * 1024
MAX_URL = 4096
MAX_REDIRECTS = 5
MAX_ADDRESSES = 3
CONNECT_TIMEOUT = 6.0
FETCH_TIMEOUT = 20.0
COLLECT_TIMEOUT = 60.0
PARALLEL = 8
USER_AGENT = 'proxy-workbench'
#: Reply headers a subscription may carry. Nothing else is kept.
HEADERS = ('subscription-userinfo', 'profile-title', 'profile-update-interval')
#: Fake-IP answers of a running TUN core. They lead into the tunnel, not to a local service.
#: The common IPv4 range, the IPv6 one of our own profiles and the default of sing-box.
_FAKE_IP = tuple(map(ipaddress.ip_network, ('198.18.0.0/15', 'fdfe:dcba:9877::/64', 'fc00::/18')))
_LOCAL_NAMES = ('.localhost', '.localdomain', '.local', '.internal', '.lan', '.home', '.corp', '.home.arpa')
_SOURCE_ID = re.compile(r'[a-z0-9][a-z0-9-]{1,39}')

#: Failures of the host itself rather than of one file on it.
_SILENT = frozenset({'source_timeout', 'source_unreachable', 'source_dns_error', 'source_private_address',
                     'source_tls_error'})

# httpx writes every requested address to its own log at INFO level, and httpcore the
# headers of a reply, redirects included, at DEBUG. The address of a subscription is a
# password, so records made by a fetch here are dropped.
_quiet = ContextVar('proxy_workbench_unblock_fetch', default=False)


def _loggable(record):
    return not _quiet.get()


for _name in ('httpx', *(f'httpcore.{part}' for part in ('connection', 'http11', 'http2', 'proxy', 'socks'))):
    logging.getLogger(_name).addFilter(_loggable)       # a filter does not apply to child loggers


class Fetched(bytes):
    """A reply body that also remembers the subscription headers."""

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
        return address.is_global and not address.is_multicast
    name = str(value).rstrip('.').lower()
    # A name without a dot is looked up in the local network. inet_aton spellings
    # such as 127.1 or 0x7f000001 are not host names.
    return '.' in name and not name.endswith(_LOCAL_NAMES) and not re.fullmatch(
        r'(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+)){0,3}', name)


async def _resolve(host, port, allow_private):
    if _address(host) is not None:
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
    usable = [ip for ip in found if allow_private or public_host(ip) or any(_address(ip) in net for net in _FAKE_IP)]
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


async def _read(response, limit):
    declared = response.headers.get('content-length', '')
    if declared.isdigit() and int(declared) > limit:
        raise UnblockError('source_too_large')
    encoding, decoder = response.headers.get('content-encoding', '').strip().lower(), None
    if encoding in ('gzip', 'x-gzip', 'deflate'):
        decoder = zlib.decompressobj(zlib.MAX_WBITS | 32)
    elif encoding not in ('', 'identity'):
        raise UnblockError('source_invalid')
    body = bytearray()
    # Unpacked here and not by httpx, which has no limit: a reply of 1 KB can hold gigabytes.
    async for chunk in response.aiter_raw():
        body += decoder.decompress(chunk, limit + 1 - len(body)) if decoder else chunk
        if len(body) > limit:
            raise UnblockError('source_too_large')
        if decoder and decoder.eof:         # Anything after the end would only pile up in memory.
            break
    if decoder and not decoder.eof:         # A list that was cut must not replace a whole one.
        raise UnblockError('source_invalid')
    return Fetched(body, response.headers)


@functools.lru_cache(maxsize=1)
def _tls():
    from .. import tls
    return tls.default_context()


class _Fetcher:
    """`await fetch(url)`: https only, bounded size, time and redirects."""

    def __init__(self, proxy, allow_private, max_bytes, timeout, verify, user_agent):
        self.proxy, self.allow_private = proxy, allow_private
        self.max_bytes, self.timeout = max_bytes, timeout
        self.verify, self.user_agent = verify, user_agent

    async def __call__(self, url):
        token, detail = _quiet.set(True), None
        try:
            async with asyncio.timeout(self.timeout):
                return await self._follow(httpx.URL(clean_url(url)))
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
        # Raised outside the handler: httpx exceptions keep the request and its address.
        raise UnblockError(code, detail)

    async def _follow(self, url):
        async with pace.paced(httpx.AsyncClient(
                proxy=self.proxy, verify=self.verify or _tls(), trust_env=False, follow_redirects=False,
                timeout=httpx.Timeout(self.timeout, connect=CONNECT_TIMEOUT))) as client:
            for _ in range(MAX_REDIRECTS + 1):
                reply = await self._get(client, url)
                if isinstance(reply, Fetched):
                    return reply
                url = httpx.URL(clean_url(str(url.join(reply))))
        raise UnblockError('source_redirects')

    async def _get(self, client, url):
        """The body, or the address the server redirects to."""
        host = url.raw_host.decode('ascii')
        if self.proxy:
            # The proxy resolves the name, so the local resolver never sees it.
            if not self.allow_private and not public_host(host.strip('[]')):
                raise UnblockError('source_private_address')
            return await self._request(client, url, {}, {})
        addresses = await _resolve(host.strip('[]'), url.port or 443, self.allow_private)
        for number, address in enumerate(addresses, 1):
            try:
                # Connect to the address that was checked, so a second lookup cannot replace it.
                return await self._request(client, url.copy_with(host=address),
                                           {'Host': url.netloc.decode('ascii')}, {'sni_hostname': host})
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if number == len(addresses):
                    raise

    async def _request(self, client, url, headers, extensions):
        headers = {'User-Agent': self.user_agent, 'Accept': '*/*', 'Accept-Encoding': 'gzip', **headers}
        async with client.stream('GET', url, headers=headers, extensions=extensions) as response:
            if response.status_code in (301, 302, 303, 307, 308) and response.headers.get('location'):
                return response.headers['location']
            if response.status_code != 200:
                _refuse(response.status_code)
            return await _read(response, self.max_bytes)


def _is_tls(exc):
    while exc is not None:
        if isinstance(exc, ssl.SSLError):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def fetcher(*, proxy=None, allow_private=False, max_bytes=MAX_BYTES, timeout=FETCH_TIMEOUT,
            verify=None, user_agent=USER_AGENT):
    """The default `fetch`. `proxy` sends the request through a running node, names included."""
    return _Fetcher(proxy, allow_private, max_bytes, timeout, verify, user_agent)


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


@functools.lru_cache(maxsize=1)
def catalog():
    """The bundled list, in the order it is offered."""
    data = json.loads(CATALOG.read_text(encoding='utf-8'))
    # The lists by country have a key of their own: a reader that does not know them must not ask for `{CC}`.
    result = tuple(Source(**{**row, **{name: tuple(row.get(name, ())) for name in ('mirrors', 'places')}})
                   for row in (*data['sources'], *data['countries']))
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
        return all(report.state == 'ok' for report in self.reports)

    def public(self):
        return dict(nodes=[node.public() for node in self.nodes], reports=[r.public() for r in self.reports],
                    complete=self.complete)


def _download(node):
    """The second server of an XHTTP node. Replies may arrive from there, with TLS switched off."""
    return node.options.get('xhttp-opts', {}).get('download-settings') or {}


def plain(node):
    """True if the link to the server itself is readable on the way: it hides nothing from a provider."""
    options = node.options
    if node.kind in ('http', 'socks5'):
        return not options.get('tls')
    if node.kind == 'vless':
        return ((node.security == 'none' or _download(node).get('tls') is False)
                and options.get('encryption', 'none') in ('', 'none'))
    if node.kind == 'vmess':
        return node.security == 'none' and options.get('cipher') in ('none', 'zero')
    return node.kind == 'ss' and options.get('cipher') in ('none', 'plain', 'dummy')


def _usable(raw, allow_plain):
    """Parse one list and drop entries a stranger should not be able to hand us."""
    parsed = parse(raw, 'public')
    nodes, skipped = [], {}
    for item in parsed.skipped:
        skipped[item.code] = skipped.get(item.code, 0) + 1
    for node in parsed.nodes:
        code = None
        if not all(map(public_host, (node.server, _download(node).get('server') or node.server))):
            code = 'local_server'       # a public list must not point the core at this network
        elif not allow_plain and plain(node):
            code = 'not_encrypted'
        if code:
            skipped[code] = skipped.get(code, 0) + 1
        else:
            nodes.append(node if node.source == 'public' else Node(node.name, node.options, 'public'))
    return nodes, skipped


async def _collect_one(fetch, source, allow_plain, silent):
    """Try the addresses of one list. `silent` collects hosts that gave no answer to any list."""
    code, skipped = 'source_failed', {}
    left = [(number, url, httpx.URL(url).host) for number, url in enumerate((source.url, *source.mirrors))]
    while left:
        # A blocked host costs many seconds of waiting, so the lists learn from each other.
        left.sort(key=lambda item: item[2] in silent)
        number, url, name = left.pop(0)
        try:
            async with asyncio.timeout(FETCH_TIMEOUT):
                raw = await download(fetch, url)
            nodes, skipped = await asyncio.to_thread(_usable, raw, allow_plain)
            if nodes:
                return nodes, Report(source.id, 'ok', None, len(nodes), skipped, number)
            code = 'source_empty'
        except UnblockError as exc:
            code = exc.code
        except TimeoutError:
            code = 'source_timeout'
        except Exception:
            # One broken list or a faulty custom fetch must not stop the others.
            code = 'source_failed'
        if code in _SILENT:
            silent.add(name)
    return [], Report(source.id, 'failed', code, 0, skipped)


async def _collect_places(fetch, source, allow_plain, silent):
    """All countries of one list. A country without servers has no file or an empty one, which is no failure."""
    gate = asyncio.Semaphore(PARALLEL)

    async def one(place):
        async with gate:
            return await _collect_one(fetch, source.of(place), allow_plain, silent)

    found = await asyncio.gather(*map(one, source.places))
    nodes, skipped = [], {}
    # In turn, so that every country has some within a limit. The author names the country by the file only.
    for row in zip_longest(*([(place, node) for node in part] for place, (part, _) in zip(source.places, found))):
        nodes += [Node(f'{_flag(place)} {node.name}'[:MAX_NAME], node.options, 'public')
                  for place, node in filter(None, row)]
    for _, report in found:
        for code, count in report.skipped.items():
            skipped[code] = skipped.get(code, 0) + count
    if nodes:
        return nodes, Report(source.id, 'ok', None, len(nodes), skipped, max(
            report.mirror for _, report in found if report.state == 'ok'))
    return [], Report(source.id, 'failed', found[0][1].code, 0, skipped)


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
    return tuple(unique(result))


async def collect(fetch=None, *, consent, sources=None, limit=2000, timeout=COLLECT_TIMEOUT,
                  allow_plain=False, exclude=frozenset()):
    """Download the chosen lists and return `Collected(nodes, reports)`.

    `consent` must be literally True, after `warning()` was shown. A list that fails
    is reported and does not affect the others. Without a choice of lists those marked `late`
    are read only for a `limit` of `MAX_NODES` or more: a first press must not wait for them.
    Servers reached without encryption are left out unless `allow_plain` is set. Servers whose keys are in `exclude` are only
    counted: others take their places within `limit`.
    """
    if consent is not True:
        raise UnblockError('public_nodes_need_consent')
    if type(limit) is not int or not 1 <= limit <= MAX_NODES:
        raise UnblockError('invalid_limit')
    chosen, fetch, gate, silent = _choose(sources), fetch or fetcher(), asyncio.Semaphore(PARALLEL), set()
    if sources is None and limit < MAX_NODES:
        chosen = tuple(source for source in chosen if not source.late)

    async def one(source):
        async with gate:
            work = _collect_places if source.places else _collect_one
            return await work(fetch, source, allow_plain, silent)

    tasks = [asyncio.create_task(one(source)) for source in chosen]
    try:
        await asyncio.wait(tasks, timeout=timeout)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    results = [([], Report(source.id, 'failed', 'source_timeout', 0, {})) if task.cancelled() else task.result()
               for source, task in zip(chosen, tasks)]
    # A list by country has looked where its servers come out. The title of the same server elsewhere is a guess.
    placed = {node.key: node for source, (found, _) in zip(chosen, results) if source.places for node in found}
    groups = [[placed.get(node.key, node) for node in found] for found, _ in results]
    nodes = await asyncio.to_thread(_merge, groups, limit, exclude)
    removed = len({node.key for group in groups for node in group} & exclude) if exclude else 0
    if not nodes and not removed:
        raise UnblockError('public_sources_unavailable')
    return Collected(nodes, tuple(report for _, report in results), removed)
