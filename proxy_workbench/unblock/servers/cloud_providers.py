"""Public address APIs of the clouds where a person runs their own server.

Every request follows the published API of the provider: Hetzner Cloud API v1,
DigitalOcean API v2, Vultr API v2, Amazon Lightsail 2016-11-28 and Scaleway
Instance API v1. IPv4 only, because that is the address which gets blocked and
the one all five can replace.

A change is confirmed by reading the state back. An answer lost on the way is
never taken as success or as failure, and a lost creation is never repeated:
that is how forgotten paid addresses appear.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import cache
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import time
from urllib.parse import quote

import httpx

from ..nodes.model import UnblockError


#: The request may have been carried out, only its answer is missing.
LOST = frozenset({'cloud_timeout', 'cloud_unavailable', 'cloud_bad_response'})
#: The request was certainly not carried out and can be sent again.
REFUSED = frozenset({'cloud_unreachable', 'cloud_rate_limited', 'cloud_busy'})
PREFIX = 'pwb-'
MAX_ANSWER = 16 * 1024 * 1024

_STATUS = {401: 'cloud_auth', 403: 'cloud_forbidden', 404: 'cloud_not_found', 408: 'cloud_timeout',
           409: 'cloud_busy', 423: 'cloud_busy', 429: 'cloud_rate_limited'}
#: Provider codes that say more than the HTTP status.
_REASON = {
    'resource_limit_exceeded': 'cloud_quota', 'quotas_exceeded': 'cloud_quota',
    'uniqueness_error': 'cloud_rejected', 'protected': 'cloud_protected',
    'ThrottlingException': 'cloud_rate_limited', 'UnrecognizedClientException': 'cloud_auth',
    'InvalidSignatureException': 'cloud_auth', 'IncompleteSignature': 'cloud_auth',
    'ExpiredTokenException': 'cloud_auth', 'UnauthenticatedException': 'cloud_auth',
    'AccessDeniedException': 'cloud_forbidden', 'NotFoundException': 'cloud_not_found',
}
_WORD = re.compile(r'[A-Za-z][A-Za-z_]{0,63}')


@dataclass(frozen=True)
class Secret:
    """API access of one account. `key_id` and `session` are used by AWS only."""

    token: str = field(repr=False)
    key_id: str | None = field(default=None, repr=False)
    session: str | None = field(default=None, repr=False)

    def __post_init__(self):
        for value in (self.token, self.key_id, self.session):
            if value is not None and not (type(value) is str and re.fullmatch(r'[!-~]{1,4096}', value)):
                raise UnblockError('invalid_token')


@dataclass(frozen=True)
class Address:
    """One public IPv4. `fixed` and `dynamic` ones belong to the server and cannot be moved."""

    id: str
    ip: str
    kind: str
    server: str | None = None
    name: str = ''
    protected: bool = False
    busy: bool = False

    @property
    def key(self):
        return f'{self.kind}:{self.id}'

    @property
    def managed(self):
        return self.kind not in ('fixed', 'dynamic')


@dataclass(frozen=True)
class Server:
    id: str
    name: str
    location: str
    running: bool
    own: tuple[Address, ...] = ()
    project: str | None = None

    def public(self):
        return dict(id=self.id, name=self.name, location=self.location, running=self.running)


@dataclass(frozen=True)
class Price:
    """`idle_only` means the address is free while it is attached to a server."""

    amount: str
    currency: str
    per: str
    idle_only: bool = False
    source: str = 'api'

    def public(self):
        return dict(amount=self.amount, currency=self.currency, per=self.per, idle_only=self.idle_only,
                    source=self.source)


@dataclass(frozen=True)
class Scheme:
    """How a new address takes over. `swap`: the server has room for one address only."""

    kind: str
    swap: bool
    power_cycle: bool = False
    os_setup: bool = False          # the system of the server has to be told about the address
    os_maybe: bool = False          # only some systems have to
    settle: float = 45.0


@contextmanager
def _shape():
    """An answer of another shape is an unknown result, not a crash with its text."""
    try:
        yield
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        raise UnblockError('cloud_bad_response') from None


def _ip(value):
    return str(ipaddress.IPv4Address(value))


def _part(value):
    return quote(str(value), safe='')


@cache
def _tls():
    """Reading the root certificates is slow, all clients share one context."""
    return httpx.create_ssl_context(trust_env=False)


class Cloud:
    """The shared part: transport, error codes, and changes confirmed by reading."""

    name = ''
    api = ''
    labelled = True         # a created address carries our label, so a lost answer can be found
    own_first = False       # an address that is both managed and the main one cannot be moved
    slots = None            # movable addresses one server can hold, when the provider limits it
    place = ''              # region or zone, when a client sees only one of them

    def __init__(self, secret, *, base=None, proxy=None, timeout=20.0, poll=2.0, patience=90.0, tries=5):
        self._secret = secret if isinstance(secret, Secret) else Secret(secret)
        self.base = (base or self.api).rstrip('/')
        url = httpx.URL(self.base)
        if url.scheme != 'https' and url.host not in ('127.0.0.1', '::1', 'localhost'):
            raise UnblockError('insecure_api_address')
        self.host = url.host
        self.poll, self.patience, self.tries, self.limit = poll, patience, tries, timeout * 3
        try:
            # Redirects stay off and the environment is ignored: the token goes to this host only.
            self._http = httpx.AsyncClient(verify=_tls(), timeout=timeout, proxy=proxy, trust_env=False,
                                           follow_redirects=False)
        except (ValueError, httpx.InvalidURL):
            raise UnblockError('invalid_proxy') from None       # the text could show its password

    def __repr__(self):
        return f'<{type(self).__name__} {self.host}>'

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.close()

    async def close(self):
        await self._http.aclose()

    # Provider part

    async def servers(self):
        raise NotImplementedError

    async def addresses(self):
        """Every movable IPv4 of the account, attached or not."""
        raise NotImplementedError

    def scheme(self, old=None):
        raise NotImplementedError

    async def _allocate(self, server, label, kind):
        raise NotImplementedError

    async def _attach(self, server, address):
        raise NotImplementedError

    async def _detach(self, address):
        raise NotImplementedError

    async def _release(self, address):
        raise NotImplementedError

    async def stop(self, server):
        """Only a scheme with `power_cycle` needs it."""

    async def start(self, server):
        """Only a scheme with `power_cycle` needs it."""

    async def price(self, server=None, kind=None):
        """What one address costs, or None when the provider does not publish it for programs."""
        return None

    # Common interface

    async def server(self, wanted):
        """The current state of a server given by object, id or unique name."""
        rows, text = await self.servers(), wanted.id if isinstance(wanted, Server) else str(wanted)
        found = [row for row in rows if row.id == text]
        if not found and not isinstance(wanted, Server):
            found = [row for row in rows if row.name == text]
        if len(found) != 1:
            raise UnblockError('server_ambiguous' if found else 'server_not_found')
        return found[0]

    async def attached(self, server):
        """Public IPv4 addresses of one server, movable ones first."""
        own, movable = {row.ip for row in server.own}, await self.addresses()
        rows = [row for row in movable if row.server == server.id and not (self.own_first and row.ip in own)]
        # The list of movable addresses knows better than the server whether one of them is still attached.
        known = {row.ip for row in (rows if self.own_first else movable)}
        return rows + [row for row in server.own if row.ip not in known]

    async def current(self, server, address=None):
        """The address in use. Several addresses need an explicit choice: one of them will be deleted."""
        server = await self.server(server)
        rows = await self.attached(server)
        if address is not None:
            wanted = address.ip if isinstance(address, Address) else address
            rows = [row for row in rows if row.ip == wanted]
            if not rows:
                raise UnblockError('address_not_found')
        if not rows:
            raise UnblockError('no_public_address')
        if len(rows) > 1:
            raise UnblockError('address_ambiguous', tuple(row.ip for row in rows))
        return rows[0]

    async def find(self, address):
        for row in await self.addresses():
            if row.key == address.key:
                return row
        return None

    async def allocate(self, server, kind=None):
        """Create one unattached address next to the server."""
        label = PREFIX + secrets.token_hex(4)
        known = None if self.labelled else {row.key for row in await self.addresses()}
        try:
            return await self._allocate(server, label, kind or self.scheme().kind)
        except UnblockError as error:
            if error.code not in LOST:
                raise
        for number in range(3):
            await asyncio.sleep(self.poll * number)
            try:
                rows = await self.addresses()
            except UnblockError:
                continue
            if known is None:
                found = [row for row in rows if row.name == label]
                if found:
                    return found[0]
            else:
                # Without a label a new address may as well be the owner's own: report it, never claim it.
                found = tuple(row.ip for row in rows if row.key not in known)
                if found:
                    raise UnblockError('allocation_unknown', found)
        raise UnblockError('allocation_unknown', ())

    async def attach(self, server, address):
        now = await self._idle(address)
        if now is None:
            raise UnblockError('cloud_not_found')
        if now.server == server.id:
            return
        if now.server is not None:
            raise UnblockError('address_attached')

        async def reached():
            row = await self.find(address)
            return row is not None and row.server == server.id and not row.busy
        await self._change(lambda: self._attach(server, address), reached)

    async def detach(self, address):
        now = await self._idle(address)
        if now is None or now.server is None:
            return

        async def reached():
            row = await self.find(address)
            return row is None or (row.server is None and not row.busy)
        await self._change(lambda: self._detach(now), reached)

    async def release(self, address):
        """Delete a free address for good. One that serves a server is refused."""
        now = await self._idle(address)
        if now is None:
            return
        if now.server is not None:
            raise UnblockError('address_attached')
        if now.protected:
            raise UnblockError('cloud_protected')

        async def reached():
            return await self.find(address) is None
        await self._change(lambda: self._release(now), reached)

    # Changes and transport

    async def _idle(self, address):
        """The address once no earlier operation holds it."""
        row = None

        async def reached():
            nonlocal row
            row = await self.find(address)
            return row is None or not row.busy
        if not await self._until(reached):
            raise UnblockError('cloud_busy')
        return row

    async def _until(self, reached, patience=None):
        deadline = time.monotonic() + (self.patience if patience is None else patience)
        while True:
            if await reached():
                return True
            if time.monotonic() >= deadline:
                return False
            await asyncio.sleep(self.poll)

    async def _change(self, send, reached):
        """Send one change and read the state back. A lost answer allows one more try."""
        lost = None
        for _ in range(2):
            try:
                await send()
            except UnblockError as error:
                if error.code not in LOST:
                    # A repeat is refused when the first one did land, maybe while it is still running.
                    if lost is not None and error.code not in ('cloud_auth', 'cloud_forbidden') \
                            and await self._until(reached):
                        return
                    raise
                lost = error
                if await self._until(reached, self.poll * 3):
                    return
                continue
            if await self._until(reached):
                return
            raise UnblockError('cloud_timeout')
        raise lost

    def _headers(self, body):
        return {'Authorization': 'Bearer ' + self._secret.token}

    async def _exchange(self, method, path, **sent):
        """One request. httpx limits the pause between two reads only, so time and size are limited here."""
        body = bytearray()
        async with asyncio.timeout(self.limit), self._http.stream(method, self.base + path, **sent) as answer:
            async for part in answer.aiter_bytes():
                body += part
                if len(body) > MAX_ANSWER:
                    raise httpx.DecodingError('too long')
        return httpx.Response(answer.status_code, content=bytes(body),
                              headers={'Retry-After': answer.headers.get('retry-after', '')})

    async def _call(self, method, path, body=None, *, params=None, read=None, headers=None):
        """One API answer as JSON. Closed error codes only, never the provider's text."""
        read = method == 'GET' if read is None else read
        content = b'' if body is None else json.dumps(body, separators=(',', ':')).encode()
        for number in range(self.tries):
            pause = min(self.poll * 2 ** number, 30.0)
            sent = dict(headers or {}, Accept='application/json')
            if body is not None:
                sent.setdefault('Content-Type', 'application/json')
            sent.update(self._headers(content) if headers is None else self._sign(sent, content))
            code = detail = None
            try:
                answer = await self._exchange(method, path, params=params, headers=sent,
                                              content=content if body is not None else None)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ProxyError, httpx.PoolTimeout):
                code = 'cloud_unreachable'
            except httpx.DecodingError:
                code = 'cloud_bad_response'
            except (TimeoutError, httpx.HTTPError):
                code = 'cloud_timeout'
            else:
                code, detail, data = self._read(answer)
                if code is None:
                    return data
                wait = answer.headers['Retry-After']
                if code == 'cloud_rate_limited' and wait.isascii() and wait.isdigit():
                    pause = min(float(wait), 60.0)
            repeat = code in REFUSED or (read and code in LOST)
            if not repeat or number + 1 == self.tries:
                raise UnblockError(code, detail)
            await asyncio.sleep(pause)

    def _sign(self, headers, body):
        raise NotImplementedError

    @staticmethod
    def _read(answer):
        try:
            data = answer.json() if answer.content else {}
        except (ValueError, RecursionError):
            data = None
        if 200 <= answer.status_code < 300:
            return ('cloud_bad_response', None, None) if type(data) is not dict else (None, None, data)
        reason = None
        if type(data) is dict:
            inner = data.get('error')
            reason = next((row for row in (inner.get('code') if type(inner) is dict else None,
                                           data.get('__type'), data.get('type'), data.get('id'))
                           if type(row) is str), None)
            reason = reason.rpartition('#')[2] if reason else None
            reason = reason if reason and _WORD.fullmatch(reason) else None
        if reason in _REASON:
            code = _REASON[reason]
        elif answer.status_code >= 500:
            code = 'cloud_unavailable'
        else:
            code = _STATUS.get(answer.status_code,
                               'cloud_rejected' if answer.status_code >= 400 else 'cloud_bad_response')
        return code, reason, None


class Hetzner(Cloud):
    """Primary IP by default. It needs a short power-off, but no setup inside the system.

    `floating=True` adds a Floating IP without a power-off. The system of the
    server has to be told about such an address. A primary address stays next
    to it: it can only be taken away from a server that is switched off.
    """

    name = 'hetzner'
    api = 'https://api.hetzner.cloud/v1'
    grace = 60.0            # for a clean shutdown before the power is cut

    def __init__(self, secret, *, floating=False, **options):
        super().__init__(secret, **options)
        self.floating = floating

    def scheme(self, old=None):
        if self.floating or (old is not None and old.kind == 'floating'):
            return Scheme('floating', swap=False, os_setup=True)
        return Scheme('primary', swap=True, power_cycle=True, settle=150.0)

    async def _pages(self, path, key):
        rows, page = [], 1
        while page and page <= 100:
            data = await self._call('GET', path, params=dict(page=page, per_page=50))
            with _shape():
                rows += data[key]
                page = (data.get('meta') or {}).get('pagination', {}).get('next_page')
        return rows

    async def servers(self):
        rows = await self._pages('/servers', 'servers')
        with _shape():
            return [Server(str(row['id']), row['name'], row['location']['name'], row['status'] == 'running')
                    for row in rows]

    @staticmethod
    def _primary(row):
        return Address(str(row['id']), _ip(row['ip']), 'primary',
                       None if row['assignee_id'] is None else str(row['assignee_id']),
                       row['name'], bool(row['protection']['delete']))

    @staticmethod
    def _float(row):
        return Address(str(row['id']), _ip(row['ip']), 'floating',
                       None if row['server'] is None else str(row['server']),
                       row['name'], bool(row['protection']['delete']))

    async def addresses(self):
        primary, floating = await self._pages('/primary_ips', 'primary_ips'), \
            await self._pages('/floating_ips', 'floating_ips')
        with _shape():
            return [self._primary(row) for row in primary if row['type'] == 'ipv4'] \
                + [self._float(row) for row in floating if row['type'] == 'ipv4']

    async def _allocate(self, server, label, kind):
        body = dict(type='ipv4', name=label)
        if kind == 'floating':
            data = await self._call('POST', '/floating_ips', dict(body, home_location=server.location))
            with _shape():
                return self._float(data['floating_ip'])
        data = await self._call('POST', '/primary_ips', dict(body, location=server.location, auto_delete=False))
        with _shape():
            return self._primary(data['primary_ip'])

    async def _act(self, path, body=None):
        """Changes run as actions. The next one is refused until the previous has finished."""
        data = await self._call('POST', path, body)
        with _shape():
            action = data['action']
            number, state = action['id'], action['status']
        deadline = time.monotonic() + self.patience
        while state == 'running':
            if time.monotonic() >= deadline:
                raise UnblockError('cloud_timeout')
            await asyncio.sleep(self.poll)
            data = await self._call('GET', f'/actions/{_part(number)}')
            with _shape():
                state = data['action']['status']
        if state != 'success':
            raise UnblockError('cloud_action_failed')

    @staticmethod
    def _path(address):
        return f"/{'floating_ips' if address.kind == 'floating' else 'primary_ips'}/{_part(address.id)}"

    async def _attach(self, server, address):
        body = dict(server=int(server.id)) if address.kind == 'floating' \
            else dict(assignee_type='server', assignee_id=int(server.id))
        await self._act(self._path(address) + '/actions/assign', body)

    async def _detach(self, address):
        await self._act(self._path(address) + '/actions/unassign')

    async def _release(self, address):
        await self._call('DELETE', self._path(address))

    async def _status(self, server):
        data = await self._call('GET', f'/servers/{_part(server.id)}')
        with _shape():
            return data['server']['status']

    async def stop(self, server):
        async def off():
            return await self._status(server) == 'off'
        if await off():
            return
        path = f'/servers/{_part(server.id)}/actions/'
        try:
            await self._act(path + 'shutdown')
        except UnblockError as error:
            if error.code not in LOST | {'cloud_action_failed'}:
                raise
        if not await self._until(off, self.grace):
            await self._change(lambda: self._act(path + 'poweroff'), off)

    async def start(self, server):
        async def running():
            return await self._status(server) == 'running'
        if not await running():
            await self._change(lambda: self._act(f'/servers/{_part(server.id)}/actions/poweron'), running)

    async def price(self, server=None, kind=None):
        kind = kind or self.scheme().kind
        data = await self._call('GET', '/pricing')
        with _shape():
            pricing = data['pricing']
            row = next(row for row in pricing[kind + '_ips'] if row['type'] == 'ipv4')
            prices = {item['location']: item['price_monthly']['gross'] for item in row['prices']}
            place = server.location if server is not None else next(iter(prices))
            if place not in prices:
                return None
            return Price(str(prices[place]), pricing['currency'], 'month')


class DigitalOcean(Cloud):
    """Reserved IP. A Droplet holds one at a time, its own first address always stays."""

    name = 'digitalocean'
    api = 'https://api.digitalocean.com'
    labelled = False
    slots = 1

    def scheme(self, old=None):
        return Scheme('reserved', swap=old is not None and old.kind == 'reserved')

    async def _pages(self, path, key):
        rows, page = [], 1
        while page <= 100:
            data = await self._call('GET', path, params=dict(page=page, per_page=200))
            with _shape():
                rows += data[key]
                if not data[key] or not ((data.get('links') or {}).get('pages') or {}).get('next'):
                    break
            page += 1
        return rows

    async def servers(self):
        rows = await self._pages('/v2/droplets', 'droplets')
        with _shape():
            return [Server(str(row['id']), row['name'], row['region']['slug'], row['status'] == 'active',
                           tuple(Address(f"{row['id']}-{number}", _ip(net['ip_address']), 'fixed', str(row['id']))
                                 for number, net in enumerate(row['networks']['v4']) if net['type'] == 'public'))
                    for row in rows]

    @staticmethod
    def _address(row):
        droplet = row['droplet']        # always there, a missing one must not look like a free address
        return Address(_ip(row['ip']), _ip(row['ip']), 'reserved', str(droplet['id']) if droplet else None,
                       busy=bool(row.get('locked')))

    async def addresses(self):
        rows = await self._pages('/v2/reserved_ips', 'reserved_ips')
        with _shape():
            return [self._address(row) for row in rows]

    async def _allocate(self, server, label, kind):
        data = await self._call('POST', '/v2/reserved_ips', dict(region=server.location))
        with _shape():
            return self._address(data['reserved_ip'])

    async def _attach(self, server, address):
        await self._call('POST', f'/v2/reserved_ips/{_part(address.id)}/actions',
                         dict(type='assign', droplet_id=int(server.id)))

    async def _detach(self, address):
        await self._call('POST', f'/v2/reserved_ips/{_part(address.id)}/actions', dict(type='unassign'))

    async def _release(self, address):
        await self._call('DELETE', f'/v2/reserved_ips/{_part(address.id)}')

    async def price(self, server=None, kind=None):
        # The API has no price. The figure is from the Reserved IP pricing page.
        return Price('5.00', 'USD', 'month', idle_only=True, source='docs')


class Vultr(Cloud):
    """Reserved IP as an additional address. The main address of an instance cannot be taken away."""

    name = 'vultr'
    api = 'https://api.vultr.com'
    own_first = True

    def scheme(self, old=None):
        return Scheme('reserved', swap=False, os_setup=True)

    async def _pages(self, path, key):
        rows, cursor = [], ''
        for _ in range(100):
            data = await self._call('GET', path, params=dict(per_page=500, **({'cursor': cursor} if cursor else {})))
            with _shape():
                rows += data[key]
                cursor = ((data.get('meta') or {}).get('links') or {}).get('next') or ''
            if not cursor:
                break
        return rows

    async def servers(self):
        rows = await self._pages('/v2/instances', 'instances')
        with _shape():
            return [Server(row['id'], row.get('label') or row.get('hostname') or row['id'], row['region'],
                           row['power_status'] == 'running',
                           () if row['main_ip'] in ('', '0.0.0.0')
                           else (Address(row['id'], _ip(row['main_ip']), 'fixed', row['id']),))
                    for row in rows]

    @staticmethod
    def _address(row):
        return Address(row['id'], _ip(row['subnet']), 'reserved', row.get('instance_id') or None,
                       row.get('label') or '')

    async def addresses(self):
        rows = await self._pages('/v2/reserved-ips', 'reserved_ips')
        with _shape():
            return [self._address(row) for row in rows if row['ip_type'] == 'v4']

    async def _allocate(self, server, label, kind):
        data = await self._call('POST', '/v2/reserved-ips', dict(region=server.location, ip_type='v4', label=label))
        with _shape():
            return self._address(data['reserved_ip'])

    async def _attach(self, server, address):
        await self._call('POST', f'/v2/reserved-ips/{_part(address.id)}/attach', dict(instance_id=server.id))

    async def _detach(self, address):
        await self._call('POST', f'/v2/reserved-ips/{_part(address.id)}/detach')

    async def _release(self, address):
        await self._call('DELETE', f'/v2/reserved-ips/{_part(address.id)}')

    async def price(self, server=None, kind=None):
        # The API has no price. The figure is from the Reserved IP questions page.
        return Price('3.00', 'USD', 'month', source='docs')


class Scaleway(Cloud):
    """Flexible routed IPv4 of the Instance API. An Instance holds up to five.

    Linux images since October 2024 set a new address up by themselves. Older
    ones need the Scaleway network package for that, Windows needs a manual setup.
    """

    name = 'scaleway'
    api = 'https://api.scaleway.com'
    slots = 5

    def __init__(self, secret, *, zone='fr-par-1', **options):
        super().__init__(secret, **options)
        if not re.fullmatch(r'[a-z]{2}-[a-z]{3}-\d', str(zone)):
            raise UnblockError('invalid_zone')
        self.zone = self.place = zone

    def scheme(self, old=None):
        return Scheme('flexible', swap=False, os_maybe=True)

    def _headers(self, body):
        return {'X-Auth-Token': self._secret.token}

    async def _pages(self, path, key):
        rows = []
        for page in range(1, 101):
            data = await self._call('GET', f'/instance/v1/zones/{self.zone}{path}',
                                    params=dict(page=page, per_page=100))
            with _shape():
                rows += data[key]
                if len(data[key]) < 100:
                    break
        return rows

    async def servers(self):
        rows = await self._pages('/servers', 'servers')
        with _shape():
            return [Server(row['id'], row['name'], self.zone, row['state'] == 'running',
                           tuple(self._own(net, row['id']) for net in row.get('public_ips') or ()
                                 if net['family'] == 'inet'), row['project'])
                    for row in rows]

    @staticmethod
    def _own(net, server):
        """An address that is not in the flexible list belongs to IPAM: this API can only leave it there."""
        return Address(net['id'], _ip(net['address']), 'dynamic' if net['dynamic'] else 'fixed', server,
                       protected=not net['dynamic'])

    @staticmethod
    def _address(row):
        label = next((tag for tag in row.get('tags') or () if tag.startswith(PREFIX)), '')
        return Address(row['id'], _ip(row['address']), 'flexible', row['server']['id'] if row.get('server') else None,
                       label, busy=row.get('state') == 'pending')

    async def addresses(self):
        rows = await self._pages('/ips', 'ips')
        with _shape():
            return [self._address(row) for row in rows if row['type'] == 'routed_ipv4']

    async def _allocate(self, server, label, kind):
        data = await self._call('POST', f'/instance/v1/zones/{self.zone}/ips',
                                dict(type='routed_ipv4', project=server.project, tags=[label]))
        with _shape():
            return self._address(data['ip'])

    async def _attach(self, server, address):
        await self._call('PATCH', f'/instance/v1/zones/{self.zone}/ips/{_part(address.id)}', dict(server=server.id))

    async def _detach(self, address):
        await self._call('PATCH', f'/instance/v1/zones/{self.zone}/ips/{_part(address.id)}', dict(server=None))

    async def _release(self, address):
        await self._call('DELETE', f'/instance/v1/zones/{self.zone}/ips/{_part(address.id)}')


def sigv4(secret, *, method, host, headers, body, region, service, when):
    """AWS Signature Version 4 headers for a request to `/` without a query string."""
    stamp = when.strftime('%Y%m%dT%H%M%SZ')
    extra = {'X-Amz-Date': stamp, **({'X-Amz-Security-Token': secret.session} if secret.session else {})}
    signed = {key.lower(): ' '.join(value.split()) for key, value in {**headers, **extra, 'Host': host}.items()}
    names = ';'.join(sorted(signed))
    canonical = '\n'.join((method, '/', '', *(f'{key}:{signed[key]}' for key in sorted(signed)), '', names,
                           hashlib.sha256(body).hexdigest()))
    scope = f'{stamp[:8]}/{region}/{service}/aws4_request'
    text = '\n'.join(('AWS4-HMAC-SHA256', stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()))
    key = ('AWS4' + secret.token).encode()
    for part in (stamp[:8], region, service, 'aws4_request'):
        key = hmac.digest(key, part.encode(), 'sha256')
    signature = hmac.digest(key, text.encode(), 'sha256').hex()
    return {**extra, 'Authorization': f'AWS4-HMAC-SHA256 Credential={secret.key_id}/{scope}, '
                                      f'SignedHeaders={names}, Signature={signature}'}


class Lightsail(Cloud):
    """Static IP. It replaces the changing public address of an instance, which is then gone."""

    name = 'lightsail'

    def __init__(self, secret, *, region='us-east-1', **options):
        if not re.fullmatch(r'[a-z]{2}(?:-[a-z]+)+-\d', str(region)):
            raise UnblockError('invalid_region')
        if not (isinstance(secret, Secret) and secret.key_id):
            raise UnblockError('invalid_token')
        self.region = self.place = region
        self.api = f'https://lightsail.{region}.amazonaws.com'
        super().__init__(secret, **options)

    def scheme(self, old=None):
        return Scheme('static', swap=True)

    def _sign(self, headers, body):
        return sigv4(self._secret, method='POST', host=httpx.URL(self.base).netloc.decode(),
                     headers={key: headers[key] for key in ('Content-Type', 'X-Amz-Target')}, body=body,
                     region=self.region, service='lightsail', when=datetime.now(timezone.utc))

    async def _ask(self, action, read=False, **body):
        return await self._call('POST', '/', body, read=read, headers={
            'Content-Type': 'application/x-amz-json-1.1', 'X-Amz-Target': 'Lightsail_20161128.' + action})

    async def _pages(self, action, key):
        rows, body = [], {}
        for _ in range(100):
            data = await self._ask(action, read=True, **body)
            with _shape():
                rows += data[key]
            if not data.get('nextPageToken'):
                break
            body = dict(pageToken=data['nextPageToken'])
        return rows

    async def servers(self):
        rows = await self._pages('GetInstances', 'instances')
        with _shape():
            return [Server(row['name'], row['name'], self.region, row['state']['name'] == 'running',
                           () if row.get('isStaticIp') or not row.get('publicIpAddress')
                           else (Address(row['name'], _ip(row['publicIpAddress']), 'dynamic', row['name']),))
                    for row in rows]

    @staticmethod
    def _address(row):
        return Address(row['name'], _ip(row['ipAddress']), 'static',
                       row['attachedTo'] if row.get('isAttached') else None, row['name'])

    async def addresses(self):
        rows = await self._pages('GetStaticIps', 'staticIps')
        with _shape():
            return [self._address(row) for row in rows]

    async def _allocate(self, server, label, kind):
        self._done(await self._ask('AllocateStaticIp', staticIpName=label))
        try:
            data = await self._ask('GetStaticIp', read=True, staticIpName=label)
        except UnblockError:
            # It is already created and paid for, so it has to be found by its name.
            raise UnblockError('cloud_timeout') from None
        with _shape():
            return self._address(data['staticIp'])

    @staticmethod
    def _done(data):
        with _shape():
            if any(row['status'] == 'Failed' for row in data['operations']):
                raise UnblockError('cloud_action_failed')

    async def _attach(self, server, address):
        self._done(await self._ask('AttachStaticIp', staticIpName=address.id, instanceName=server.id))

    async def _detach(self, address):
        self._done(await self._ask('DetachStaticIp', staticIpName=address.id))

    async def _release(self, address):
        self._done(await self._ask('ReleaseStaticIp', staticIpName=address.id))

    async def price(self, server=None, kind=None):
        # The API has no price for it. The figure is from the Lightsail questions page.
        return Price('0.005', 'USD', 'hour', idle_only=True, source='docs')


CLOUDS = {cloud.name: cloud for cloud in (Hetzner, DigitalOcean, Vultr, Lightsail, Scaleway)}
