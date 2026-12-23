"""Create proxy records in an antidetect browser through its documented API.

`preview` reads the browser's list and says what would change, `push` repeats
that reading and works only with the confirmation of an identical preview. New
records are added and free profiles receive a proxy. Nothing is updated,
replaced or deleted, so a profile that already has a proxy stays as it is.

The API key travels only in a request header. Messages from a service are never
shown, because a validation error may quote the password it rejects.
"""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import logging
import re
import secrets
import ssl
from urllib.parse import urlsplit

import httpx
from socksio.exceptions import SOCKSError

from proxy_workbench.base import tls
from .antidetect import clean_label, prepare
from proxy_workbench.unblock.nodes import model
from proxy_workbench.unblock.nodes.model import UnblockError


TIMEOUT = 15                # Seconds without any progress.
WRITE_TIMEOUT = 60          # The same for the answer to a change: one AdsPower request may carry 500 records.
DEADLINE = 60               # One whole question, however slowly the reply arrives. A change may take twice as long.
MAX_BODY = 32 * 1024 * 1024
MAX_PAGES = 200
MAX_WAIT = 60               # The longest pause a service may ask for with Retry-After.
_LOOPBACK = ('127.0.0.1', 'localhost', '::1')
_PROFILE = re.compile(r'[A-Za-z0-9_-]{1,64}')
_sleep = asyncio.sleep      # Replaced in tests.
_running = set()            # Confirmations being carried out. A second click must not create everything twice.

# This one trace of httpcore prints the account of the `via` proxy, which may be the key of a local port.
logging.getLogger('httpcore.socks').addFilter(
    lambda record: not record.getMessage().startswith('setup_socks5_connection.started'))

#: These say something about one profile, not about the service.
_PROFILE_FAULTS = ('not_found', 'forbidden', 'rejected', 'bad_response')

#: After these the remaining rows would fail the same way.
_STOP = frozenset({'bad_key', 'forbidden', 'plan_required', 'rate_limited', 'not_running', 'unreachable',
                   'timeout', 'connection_lost', 'bad_response', 'service_error'})


@dataclass(frozen=True)
class Service:
    id: str
    title: str
    base: str
    schemes: dict = field(repr=False)       # Our scheme: the value of the service.
    doc: str
    key: str                                # 'none', 'optional' or 'required'
    header: str = 'Authorization'
    prefix: str = ''
    hosts: tuple = ()                       # Other documented hosts of a cloud API.
    interval: float = 0                     # Seconds between requests, from the documented limit.
    batch: int = 1                          # Rows one create request accepts.
    codes: dict = field(repr=False, default_factory=dict)   # Codes in the body that mean one of our faults.

    @property
    def cloud(self):
        """True when the proxies and their passwords are stored on the vendor's server by this request."""
        return self.base.startswith('https:')

    def public(self):
        return dict(id=self.id, title=self.title, address=self.base, schemes=list(self.schemes), doc=self.doc,
                    key=self.key, cloud=self.cloud, hosts=list(self.hosts))


SERVICES = {item.id: item for item in (
    # The key is needed when security verification is on. Limit: https://localapi-doc-en.adspower.com/docs/Rdw7Iu
    Service('adspower', 'AdsPower', 'http://127.0.0.1:50325',
            {'http': 'http', 'https': 'https', 'socks5': 'socks5', 'ssh': 'ssh'},
            'https://localapi-doc-en.adspower.com/docs/Add-proxy', 'optional', prefix='Bearer ',
            interval=1.0, batch=500),
    # Proxies live in the remote API. The local one (port 3001) only starts profiles.
    Service('dolphin', 'Dolphin{anty}', 'https://dolphin-anty-api.com',
            {'http': 'http', 'socks4': 'socks4', 'socks5': 'socks5', 'ssh': 'ssh'},
            'https://docs.dolphin-anty-cdn.com/index.html', 'required', prefix='Bearer ', interval=0.12),
    Service('undetectable', 'Undetectable', 'http://127.0.0.1:25325', {'http': 'http', 'socks5': 'socks5'},
            'https://docs.undetectable.io/api/proxies/addProxy/', 'none'),
    Service('octo', 'Octo Browser', 'https://app.octobrowser.net',
            {'http': 'http', 'https': 'https', 'socks5': 'socks5', 'ssh': 'ssh'},
            'https://docs.octobrowser.net/api/proxies.md', 'required', header='X-Octo-Api-Token',
            hosts=('app.octobrowser-mirror1.com', 'app.octobrowser-mirror1.net', 'app.octobrowser-mirror1.org')),
    Service('morelogin', 'MoreLogin', 'http://127.0.0.1:40000', {'http': 0, 'https': 1, 'socks5': 2, 'ssh': 3},
            'https://guide.morelogin.com/api-reference/shared-resources/shared-api', 'optional',
            # A limit arrives as HTTP 200: https://guide.morelogin.com/api-reference/getting-started/error-codes
            codes={35000: 'rate_limited', 99008: 'rate_limited', 99009: 'rate_limited',
                   99002: 'forbidden', 99012: 'forbidden'}),
)}


def _number(text):
    """A plain decimal number from a reply, or None."""
    return int(text) if re.fullmatch('[0-9]{1,18}', text) else None


class _Fault(Exception):
    """A failed call. `uncertain` means the service may have done the work anyway."""

    def __init__(self, code, uncertain=False):
        super().__init__(code)
        self.code, self.uncertain = code, uncertain


def _base(service, address):
    """The default address, another loopback port, or a documented host of a cloud API."""
    if address is None:
        return service.base
    if type(address) is int or type(address) is str and address.strip().isdecimal():
        address = f'http://127.0.0.1:{model.port(str(address).strip())}'
    if type(address) is not str:
        raise UnblockError('address_not_allowed')
    text = address if '://' in address else ('https://' if address in service.hosts else 'http://') + address
    try:
        parts = urlsplit(text)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise UnblockError('address_not_allowed') from None
    plain = not (parts.username or parts.password or parts.path.strip('/') or parts.query or parts.fragment)
    if plain and parts.scheme == 'http' and host in _LOOPBACK and port:
        return f'http://{f"[{host}]" if ":" in host else host}:{port}'
    if plain and parts.scheme == 'https' and port in (None, 443) and host in (
            *service.hosts, *([urlsplit(service.base).hostname] if service.cloud else [])):
        return f'https://{host}'
    raise UnblockError('address_not_allowed')


class _Api:
    """Authenticated JSON calls with a pace, a size limit and closed error codes."""

    def __init__(self, service, base, key, via=None):
        headers = {'Accept': 'application/json'}
        if key:
            headers[service.header] = service.prefix + key
        self.service, self.local, self._last = service, base.startswith('http:'), None
        self.scope = [service.id, base, key or '']      # What a confirmation belongs to.
        proxy = None if self.local or not via else httpx.Proxy(via)
        # httpcore passes a broken SOCKS reply on as whatever its parser raised.
        self._handshake = (SOCKSError, AssertionError, ValueError, IndexError) if proxy else ()
        # A loopback API is plain HTTP. An empty verifying context costs nothing to build.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT) if self.local else tls.default_context()
        self.client = httpx.AsyncClient(base_url=base, headers=headers, timeout=TIMEOUT, trust_env=False,
                                        follow_redirects=False, proxy=proxy, verify=context)
        self._stream = None

    async def __aenter__(self):
        await self.client.__aenter__()
        return self

    async def __aexit__(self, *error):
        try:
            await self.client.__aexit__(*error)
        finally:
            if self._stream:
                await self._stream.aclose()

    async def _trace(self, name, info):
        """httpcore forgets the socket when a SOCKS handshake fails or is cancelled, so it is closed here."""
        if name == 'socks.connect_tcp.complete':
            previous, self._stream = self._stream, info['return_value']
            if previous:
                await previous.aclose()

    async def _pace(self):
        loop = asyncio.get_running_loop()
        if self._last is not None:
            wait = self._last + self.service.interval - loop.time()
            if wait > 0:
                await _sleep(wait)
        self._last = loop.time()

    async def call(self, method, path, body=None, *, params=None, write=False):
        """`write` marks a request that changes data, so an unclear end is reported as such."""
        for attempt in range(3):
            await self._pace()
            try:
                async with asyncio.timeout(DEADLINE * 2 if write else DEADLINE):
                    status, after, raw = await self._send(method, path, body, params, write)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ProxyError, httpx.PoolTimeout,
                    *self._handshake):
                raise _Fault('not_running' if self.local else 'unreachable') from None
            except (httpx.TimeoutException, TimeoutError):
                raise _Fault('timeout', write) from None
            except (httpx.HTTPError, httpx.StreamError):
                raise _Fault('connection_lost', write) from None
            try:
                return self._read(status, raw, write)
            except _Fault as fault:
                if fault.code != 'rate_limited' or attempt == 2:
                    raise
            # A limited request was not carried out, so it is safe to repeat.
            wait = _number(after)
            wait = 2 ** attempt if wait is None else max(wait, 1)
            if wait > MAX_WAIT:
                raise _Fault('rate_limited')
            await _sleep(wait)

    async def _send(self, method, path, body, params, write):
        limit = httpx.Timeout(TIMEOUT, read=WRITE_TIMEOUT if write else TIMEOUT)
        async with self.client.stream(method, path, json=body, params=params, timeout=limit,
                                      extensions=dict(trace=self._trace)) as reply:
            raw = bytearray()
            async for chunk in reply.aiter_bytes():
                raw += chunk
                if len(raw) > MAX_BODY:
                    raise _Fault('bad_response', write)
            return reply.status_code, reply.headers.get('retry-after', ''), bytes(raw)

    def _read(self, status, raw, write):
        code = {401: 'bad_key', 402: 'plan_required', 403: 'forbidden', 404: 'not_found',
                429: 'rate_limited'}.get(status)
        if code:
            raise _Fault(code)
        try:
            value = json.loads(raw)
        except (ValueError, RecursionError):
            value = None
        if type(value) is not dict:
            raise _Fault('service_error' if status >= 500 else 'bad_response', write and status not in (400, 422))
        code = value.get('code')
        if type(code) is int and code in self.service.codes:
            raise _Fault(self.service.codes[code])
        refused = value.get('success') is False or code not in (None, 0)
        # Undetectable answers a refused request with 500 and its usual envelope.
        if status >= 500 and not (self.local and refused):
            raise _Fault('service_error', write)
        if refused or status >= 400:
            raise _Fault('rejected')
        if not 200 <= status < 300:
            raise _Fault('bad_response', write)
        return value


def _text(value):
    return '' if value is None else str(value)


def _rows(value, kind=list):
    """The list part of a reply. An empty collection may arrive as null."""
    if value is None:
        return kind()
    if not isinstance(value, kind) or not all(isinstance(item, dict)
                                              for item in (value.values() if kind is dict else value)):
        raise _Fault('bad_response')
    return value


def _identifier(value, write=True):
    if type(value) in (int, str) and value not in (0, ''):
        return str(value)
    raise _Fault('bad_response', write)


def _data(reply):
    if type(reply.get('data')) is not dict:
        raise _Fault('bad_response')
    return reply['data']


def _known(scheme, host, port, username, password):
    """The comparable form of a record. A hidden password is None and matches any."""
    try:
        host, port = model.host(host), model.port(port)
    except UnblockError:
        return None
    return _text(scheme), host, port, _text(username), None if password is None else str(password)


def _index(records):
    """Records by proxy and login. Thousands of rows are compared with thousands of records."""
    result = {}
    for identifier, known in records.items():
        if known:
            result.setdefault(known[:4], []).append((identifier, known[4]))
    return result


def _find(index, row, exclude=()):
    """The identifier of a record that opens the same proxy with the same account."""
    found = [item for item in index.get(row.identity[:4], ()) if item[0] not in exclude]
    return next((identifier for wanted in (row.password, None)
                 for identifier, password in found if password == wanted), None)


class _Adapter:
    def __init__(self, api):
        self.api, self.service = api, api.service

    async def _pages(self, read):
        """All records of a paged list. `read(page)` returns the records and the stated total, if any."""
        result = {}
        for page in range(1, MAX_PAGES + 1):
            items, total = await read(page)
            total = _number(_text(total))
            size = len(result)
            result.update(items)
            if len(result) == size or total is not None and len(result) >= total:
                return result
        raise _Fault('bad_response')

    async def check(self, profiles):
        """`{profile: None}` when it can receive a proxy, otherwise the reason. Other faults are raised."""
        result = {}
        for profile in profiles:
            try:
                result[profile] = None if await self.free(profile) else 'profile_has_proxy'
            except _Fault as fault:
                if fault.code not in _PROFILE_FAULTS:
                    raise
                result[profile] = 'profile_unavailable'
        return result


class _AdsPower(_Adapter):
    async def list(self, ids=None):
        async def read(page):
            body = dict(page=page, limit=200, **({'proxy_id': ids} if ids else {}))
            data = _data(await self.api.call('POST', '/api/v2/proxy-list/list', body))
            items = _rows(data.get('list'))
            return ({_text(item.get('proxy_id')): _known(_text(item.get('type')).lower(), item.get('host'),
                                                        _text(item.get('port')), item.get('user'),
                                                        item.get('password')) for item in items},
                    data.get('total'))
        return await self._pages(read)

    async def create(self, rows):
        body = []
        for row in rows:
            item = dict(type=self.service.schemes[row.scheme], host=row.host, port=str(row.port), remark=row.title)
            if row.username or row.password:
                item.update(user=row.username, password=row.password)
            if row.change_url:
                item['proxy_url'] = row.change_url
            body.append(item)
        ids = _data(await self.api.call('POST', '/api/v2/proxy-list/create', body, write=True)).get('proxy_id')
        if type(ids) is not list or len(ids) != len(rows):
            raise _Fault('bad_response', True)
        ids = [_identifier(value) for value in ids]
        if len(rows) == 1:
            return ids
        # The order of the returned identifiers is not documented, so read the new records back.
        found = {}
        try:
            for start in range(0, len(ids), 100):
                found.update(await self.list(ids[start:start + 100]))
        except _Fault:
            raise _Fault('bad_response', True) from None
        found = _index(found)
        return [_find(found, row) for row in rows]

    async def check(self, profiles):
        # One request describes up to 100 profiles, which matters at one request per second.
        result = {}
        for start in range(0, len(profiles), 100):
            chunk = profiles[start:start + 100]
            try:
                data = _data(await self.api.call('POST', '/api/v2/browser-profile/list',
                                                 dict(profile_id=chunk, page=1, limit=100)))
                found = {_text(item.get('profile_id')): item for item in _rows(data.get('list'))}
            except _Fault as fault:
                if fault.code not in _PROFILE_FAULTS:
                    raise
                if len(chunk) > 1:      # One wrong identifier must not hide the others.
                    for profile in chunk:
                        result.update(await self.check([profile]))
                    continue
                found = {}
            for profile in chunk:
                result[profile] = self._reason(found.get(profile))
        return result

    @staticmethod
    def _reason(item):
        config = item and item.get('user_proxy_config')
        if type(config) is not dict or 'proxy_soft' not in config or 'fbcc_proxy_acc_id' not in item:
            return 'profile_unavailable'
        free = config['proxy_soft'] == 'no_proxy' and _text(item['fbcc_proxy_acc_id']) in ('', '0')
        return None if free else 'profile_has_proxy'

    async def assign(self, profile, proxy):
        await self.api.call('POST', '/api/v2/browser-profile/update', dict(profile_id=profile, proxyid=proxy),
                            write=True)


class _Dolphin(_Adapter):
    async def list(self):
        async def read(page):
            reply = await self.api.call('GET', '/proxy', params=dict(limit=100, page=page))
            items = _rows(reply.get('data'))
            return ({_text(item.get('id')): _known(item.get('type'), item.get('host'), _text(item.get('port')),
                                                   item.get('login'), item.get('password')) for item in items},
                    reply.get('total'))
        return await self._pages(read)

    async def create(self, rows):
        row, = rows
        body = dict(type=self.service.schemes[row.scheme], host=row.host, port=row.port, name=row.title)
        if row.username or row.password:
            body.update(login=row.username, password=row.password)
        if row.change_url:
            body['changeIpUrl'] = row.change_url
        return [_identifier(_data(await self.api.call('POST', '/proxy', body, write=True)).get('id'))]

    async def free(self, profile):
        data = _data(await self.api.call('GET', f'/browser_profiles/{profile}'))
        # A profile with a password may come without its details. That says nothing about its proxy.
        if _text(data.get('id')) != profile or 'proxy' not in data and 'proxyId' not in data:
            raise _Fault('bad_response')
        return not data.get('proxy') and not data.get('proxyId')

    async def assign(self, profile, proxy):
        number = _number(proxy)
        if number is None:
            raise _Fault('bad_response')
        await self.api.call('PATCH', f'/browser_profiles/{profile}', dict(proxy=dict(id=number)), write=True)


class _Undetectable(_Adapter):
    async def list(self):
        items = _rows((await self.api.call('GET', '/proxies/list')).get('data') or None, dict)
        return {identifier: _known(item.get('type'), item.get('host'), _text(item.get('port')), item.get('login'),
                                   item.get('password')) for identifier, item in items.items()}

    async def create(self, rows):
        row, = rows
        body = dict(name=row.title, type=self.service.schemes[row.scheme], host=row.host, port=str(row.port),
                    login=row.username, password=row.password, ipchangelink=row.change_url)
        return [_identifier(_data(await self.api.call('POST', '/proxies/add', body, write=True)).get('proxy_id'))]

    async def free(self, profile):
        data = _data(await self.api.call('GET', f'/profile/getinfo/{profile}'))
        if 'proxy' not in data:
            raise _Fault('bad_response')
        return _text(data['proxy']).strip().lower() in ('', 'none')

    async def assign(self, profile, proxy):
        await self.api.call('POST', f'/profile/update/{profile}', dict(proxy=proxy), write=True)


class _Octo(_Adapter):
    root = '/api/v2/automation'

    async def list(self):
        items = _rows((await self.api.call('GET', self.root + '/proxies')).get('data'))
        return {_text(item.get('uuid')): _known(item.get('type'), item.get('host'), _text(item.get('port')),
                                                item.get('login'), item.get('password')) for item in items}

    async def create(self, rows):
        row, = rows
        body = dict(type=self.service.schemes[row.scheme], host=row.host, port=row.port, title=row.title)
        if row.username or row.password:
            body.update(login=row.username, password=row.password)
        if row.change_url:
            body['change_ip_url'] = row.change_url
        reply = await self.api.call('POST', self.root + '/proxies', body, write=True)
        return [_identifier(_data(reply).get('uuid'))]

    async def free(self, profile):
        data = _data(await self.api.call('GET', f'{self.root}/profiles/{profile}'))
        if 'proxy' not in data:
            raise _Fault('bad_response')
        return data['proxy'] is None

    async def assign(self, profile, proxy):
        await self.api.call('PATCH', f'{self.root}/profiles/{profile}', dict(proxy=dict(uuid=proxy)), write=True)


class _MoreLogin(_Adapter):
    async def list(self):
        names = {str(value): scheme for scheme, value in self.service.schemes.items()}

        async def read(page):
            # Category 2 is "self-owned". Platform proxies cannot match a row anyway.
            data = _data(await self.api.call('POST', '/api/proxyInfo/page',
                                             dict(pageNo=page, pageSize=100, proxyCategoryType=2)))
            items = _rows(data.get('dataList'))
            return ({_text(item.get('id')): _known(names.get(_text(item.get('proxyProvider'))), item.get('proxyIp'),
                                                   _text(item.get('proxyPort')), item.get('username'),
                                                   item.get('password')) for item in items},
                    data.get('total'))
        return await self._pages(read)

    async def create(self, rows):
        row, = rows
        # The name supports {{placeholders}}. An exact copy that this member cannot see is reused, not doubled.
        body = dict(proxyIp=row.host, proxyPort=row.port, proxyProvider=self.service.schemes[row.scheme],
                    proxyName=clean_label(row.title, '{}'), skipDuplicateProxy=True)
        if row.username or row.password:
            body.update(username=row.username, password=row.password)
        if row.change_url:
            body['refreshUrl'] = row.change_url
        reply = await self.api.call('POST', '/api/proxyInfo/add', body, write=True)
        return [_identifier(reply.get('data'))]

    async def free(self, profile):
        data = _data(await self.api.call('POST', '/api/env/detail', dict(envId=profile)))
        if 'proxyId' not in data:
            raise _Fault('bad_response')
        return _text(data['proxyId']) in ('', '0')

    async def assign(self, profile, proxy):
        await self.api.call('POST', '/api/env/setProxy/batch', dict(envIds=[profile], proxy=dict(proxyId=proxy)),
                            write=True)


_ADAPTERS = dict(adspower=_AdsPower, dolphin=_Dolphin, undetectable=_Undetectable, octo=_Octo, morelogin=_MoreLogin)


@dataclass(frozen=True)
class Preview:
    """What `push` would do. `confirm` belongs to exactly this list, this key and this state of the browser."""

    service: Service
    items: tuple                                    # dict(index, action, reason, proxy_id, ...)
    profiles: tuple                                 # dict(profile, index, action, reason)
    confirm: str
    rows: dict = field(repr=False, default_factory=dict)
    known: frozenset = field(repr=False, default=frozenset())

    def public(self):
        return dict(service=self.service.id, cloud=self.service.cloud, items=[dict(item) for item in self.items],
                    profiles=[dict(item) for item in self.profiles], confirm=self.confirm,
                    create=sum(item['action'] == 'create' for item in self.items),
                    assign=sum(item['action'] == 'assign' for item in self.profiles))


@dataclass(frozen=True)
class Report:
    """One result per row and per profile, in the input order."""

    service: Service
    items: tuple                                    # dict(index, status, reason, proxy_id, ...)
    profiles: tuple                                 # dict(profile, index, status, reason)

    def public(self):
        return dict(service=self.service.id, items=[dict(item) for item in self.items],
                    profiles=[dict(item) for item in self.profiles],
                    created=sum(item['status'] == 'created' for item in self.items),
                    assigned=sum(item['status'] == 'assigned' for item in self.profiles))


def _targets(profiles, count):
    """`{profile id: row index}`. A plain sequence pairs its profiles with the rows in order."""
    if not profiles:
        return {}
    if isinstance(profiles, (str, bytes)):      # Its characters would pass as separate profiles.
        raise UnblockError('invalid_profile')
    if not isinstance(profiles, Mapping):
        profiles = list(profiles)
        if len(set(map(str, profiles))) != len(profiles):
            raise UnblockError('duplicate_profile')
        profiles = {profile: index for index, profile in enumerate(profiles)}
    result = {}
    for profile, index in profiles.items():
        if type(profile) not in (int, str) or not _PROFILE.fullmatch(str(profile)):
            raise UnblockError('invalid_profile')
        if type(index) is not int or not 0 <= index < count:
            raise UnblockError('profile_without_proxy')
        result[str(profile)] = index
    if len(result) != len(profiles):            # 11 and '11'
        raise UnblockError('duplicate_profile')
    return result


def _digest(nonce, scope, plan, rows):
    body = json.dumps([scope, plan, {index: [*row.identity, row.title, row.change_url] for index, row in rows.items()}],
                      sort_keys=True, separators=(',', ':'))
    return nonce + '.' + hmac.new(nonce.encode(), body.encode(), hashlib.sha256).hexdigest()


def _open(service, key, address, via):
    service = SERVICES.get(service) if type(service) is str else service
    if not isinstance(service, Service):
        raise UnblockError('unknown_service')
    if key is not None and (type(key) is not str or not 1 <= len(key) <= 4096 or not key.isascii()
                            or not key.isprintable() or ' ' in key):
        raise UnblockError('invalid_key')
    if service.key == 'required' and not key:
        raise UnblockError('key_required')
    base = _base(service, address)
    try:
        api = _Api(service, base, None if service.key == 'none' else key, via)
    except (ValueError, TypeError, httpx.InvalidURL):
        raise UnblockError('invalid_via') from None
    return _ADAPTERS[service.id](api)


async def _plan(adapter, rows, profiles, names, change_url, nonce):
    service = adapter.service
    rows = list(rows)
    targets = _targets(profiles, len(rows))
    usable, skipped = prepare(rows, include_credentials=True, names=names, change_url=change_url)
    usable = dict(usable)
    items = {item['index']: dict(item, action='skip', proxy_id=None) for item in skipped}
    try:
        known = await adapter.list()
        records = _index(known)
        for index, row in usable.items():
            existing = _find(records, row)
            hidden = existing and row.password and known[existing][4] is None
            action, reason = ('skip', 'unsupported_scheme') if row.scheme not in service.schemes else \
                ('exists', 'password_hidden' if hidden else None) if existing else ('create', None)
            items[index] = dict(row.public(), index=index, action=action, reason=reason, proxy_id=existing)
        found = await adapter.check([profile for profile, index in targets.items()
                                     if items[index]['action'] != 'skip'])
    except _Fault as fault:
        # Only the list request ends here with 404: this version of the browser has no such method.
        raise UnblockError('api_missing' if fault.code == 'not_found' else fault.code) from None
    states = []
    for profile, index in targets.items():
        reason = found.get(profile, 'row_skipped')
        states.append(dict(profile=profile, index=index, action='skip' if reason else 'assign', reason=reason))
    items = [items[index] for index in sorted(items)]
    usable = {item['index']: usable[item['index']] for item in items if item['action'] != 'skip'}
    confirm = _digest(nonce, adapter.api.scope, [items, states], usable)
    return Preview(service, tuple(items), tuple(states), confirm, usable, frozenset(known))


async def preview(rows, service, *, key=None, profiles=None, names=None, change_url=None, address=None, via=None):
    """Read the browser's proxies and profiles and describe the changes. Nothing is written.

    `address` is another loopback port or a documented mirror. `via` is a proxy
    URL for reaching a cloud API from a network that blocks it.
    """
    adapter = _open(service, key, address, via)
    async with adapter.api:
        return await _plan(adapter, rows, profiles, names, change_url, secrets.token_hex(8))


async def push(rows, service, *, confirm, key=None, profiles=None, names=None, change_url=None, address=None,
               via=None, on_result=None):
    """Carry out a confirmed preview.

    `on_result(item)` receives each finished row and profile right away. On
    cancellation it also receives what was being sent, as `unknown`, so the
    caller knows which records exist and which ones to look for.
    """
    nonce, _, digest = confirm.partition('.') if type(confirm) is str else ('', '', '')
    if not re.fullmatch('[0-9a-f]{16}', nonce) or not re.fullmatch('[0-9a-f]{64}', digest):
        raise UnblockError('confirm_required')
    adapter = _open(service, key, address, via)
    if nonce in _running:
        raise UnblockError('already_running')
    _running.add(nonce)
    try:
        async with adapter.api:
            plan = await _plan(adapter, rows, profiles, names, change_url, nonce)
            if not hmac.compare_digest(plan.confirm, confirm):
                raise UnblockError('confirm_changed')
            report = on_result or (lambda item: None)
            items = await _create(adapter, plan, report)
            return Report(plan.service, tuple(items), tuple(await _assign(adapter, plan, items, report)))
    finally:
        _running.discard(nonce)


async def _create(adapter, plan, report):
    results = {}

    def finish(item, status, reason=None, proxy_id=None):
        results[item['index']] = {key: value for key, value in item.items() if key != 'action'} | dict(
            status=status, reason=reason, proxy_id=proxy_id)
        report(results[item['index']])

    pending, stopped, unclear, sent = [], None, [], []
    for item in plan.items:
        if item['action'] == 'create':
            pending.append(item)
        else:
            finish(item, 'exists' if item['action'] == 'exists' else 'skipped', item['reason'], item['proxy_id'])
    size = plan.service.batch
    try:
        for start in range(0, len(pending), size):
            chunk = pending[start:start + size]
            if stopped:
                for item in chunk:
                    finish(item, 'not_sent', stopped)
                continue
            sent += chunk
            try:
                ids = await adapter.create([plan.rows[item['index']] for item in chunk])
            except _Fault as fault:
                stopped = fault.code if fault.code in _STOP else None
                # A refused batch may have been carried out in part.
                if fault.uncertain or fault.code == 'rejected' and len(chunk) > 1:
                    unclear += [(item, fault.code) for item in chunk]
                else:
                    for item in chunk:
                        finish(item, 'failed', fault.code)
                continue
            for item, identifier in zip(chunk, ids):
                if identifier is None:
                    unclear.append((item, 'bad_response'))
                else:
                    finish(item, 'exists' if identifier in plan.known else 'created', None, identifier)
        if unclear:
            await _settle(adapter, plan, unclear, finish)
    except asyncio.CancelledError:
        for item in sent:
            if item['index'] not in results:
                finish(item, 'unknown', 'cancelled')
        raise
    return [results[index] for index in sorted(results)]


async def _settle(adapter, plan, unclear, finish):
    """Look for rows whose request ended without a clear answer, instead of sending them twice."""
    try:
        records = _index(await adapter.list())
    except _Fault:
        records = None
    claimed = set(plan.known)
    for item, code in unclear:
        found = _find(records or {}, plan.rows[item['index']], claimed)
        claimed.add(found)
        finish(item, 'created' if found else 'unknown' if records is None else 'failed', None if found else code, found)


async def _assign(adapter, plan, items, report):
    proxies = {item['index']: item['proxy_id'] for item in items}
    results, stopped = [], None

    def finish(item, status, reason, proxy_id=None):
        results.append(dict(profile=item['profile'], index=item['index'], status=status, reason=reason,
                            proxy_id=proxy_id))
        report(results[-1])

    for item in plan.profiles:
        proxy = proxies[item['index']]
        if item['action'] != 'assign' or not proxy:
            finish(item, 'skipped', item['reason'] or 'proxy_missing')
        elif stopped:
            finish(item, 'not_sent', stopped)
        else:
            try:
                # Creating many records takes time. Somebody may have used the profile meanwhile.
                reason = (await adapter.check([item['profile']]))[item['profile']]
                if reason:
                    finish(item, 'skipped', reason)
                    continue
                try:
                    await adapter.assign(item['profile'], proxy)
                except asyncio.CancelledError:
                    finish(item, 'unknown', 'cancelled')
                    raise
                finish(item, 'assigned', None, proxy)
            except _Fault as fault:
                stopped = fault.code if fault.code in _STOP - {'forbidden'} else None
                finish(item, 'unknown' if fault.uncertain else 'failed', fault.code)
    return results
