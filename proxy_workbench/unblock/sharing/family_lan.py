"""A single, opt-in transfer of checked public nodes between two devices on the same home LAN.

A computer that gives opens a TLS page and shows a PW1 code with its address, the SHA-256 of the certificate
and a password. A phone that gives cannot make a certificate on every version of Android, so its PW2 code
holds a key instead: `FamilyFinds.java` sends one block that only this key opens, AES-128-GCM.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
import hashlib
import ipaddress
import json
import re
import secrets
import ssl
import time

from proxy_workbench.gateway import lan
from ..nodes.model import Node, UnblockError, unique
from ..service.jobs import blocking, job
from ..service.tools import Tool, agreed, stopper
from . import family_links, handoff_page, share, share_page
from .family_actions import review

MAX_FINDS = 8
MAX_BODY = MAX_FINDS * (family_links.MAX_LINK + 8)
MINUTES = 5
MAX_SEALED = 64 << 10
_SEAL = b'proxy-workbench/finds/v2'


def _allowed(service):
    if service.promise.closed_wish() or service.guard.holds or service.options()['chain']:
        raise UnblockError('shield_on')
    if not service.options()['allow_public']:
        raise UnblockError('public_nodes_need_consent')


def _place(peer=None):
    """Require a real subnet, never a guessed /24 or a tunnel."""
    inventory = lan.interfaces()
    if peer in inventory:
        raise UnblockError('invalid_address')
    for host, interface in inventory.items():
        if not share_page._is_home(host) or share_page._VIRTUAL.match(interface.name.lower()):
            continue
        network = ipaddress.IPv4Network(interface.network)
        if not 22 <= network.prefixlen <= 30:
            continue
        if peer and (ipaddress.IPv4Address(peer) not in network or
                     peer in (str(network.network_address), str(network.broadcast_address))):
            continue
        if handoff_page.network_state(host, interface.network, interface.name)['kind'] == 'public':
            raise UnblockError('public_network')
        return host, interface
    raise UnblockError('no_home_network')


def _finds(service):
    rows = service.store.entries(enabled=True, source='public', network=service.network(), order='best')
    found = []
    for row in rows:
        if not row.check or not row.check['ok'] or not 0 <= time.time() - row.check['at'] <= 86400:
            continue
        with suppress(UnblockError):
            found.append(family_links.encode(row.node))
        if len(found) == MAX_FINDS:
            break
    if not found:
        raise UnblockError('nothing_to_share')
    return tuple(found)


class _Offer(share_page.SharePage):
    """Keep the phone page's TLS, one-client lock, deadlines and wrong-code limits."""

    def __init__(self, service, place, finds):
        self.service = service
        host, self.interface = place
        export = share.Export(share.client('happ'), len(finds), links=finds)
        super().__init__(export, host=host, network=self.interface.network, minutes=MINUTES, strangers=True)

    def check(self):
        _allowed(self.service)
        if lan.interfaces().get(self._host) != self.interface:
            raise UnblockError('network_unclear')

    def _payload(self):
        # Called under the page lock after the code check. No second read or file endpoint.
        self.check()
        self._received, self._deadline = True, self._clock()
        return self._export.links

    def pairing(self):
        data = (ipaddress.IPv4Address(self._host).packed + self._port.to_bytes(2, 'big')
                + bytes.fromhex(self.fingerprint) + self.code.encode('ascii'))
        return 'PW1-' + base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')


def _unpack(code):
    if type(code) is not str or not re.fullmatch(r'PW1-[A-Za-z0-9_-]{66}', code):
        raise UnblockError('wrong_code')
    data = base64.urlsafe_b64decode(code[4:] + '==')
    host, port = str(ipaddress.IPv4Address(data[:4])), int.from_bytes(data[4:6], 'big')
    if (port < 1024 or not share_page._is_home(host) or
            not re.fullmatch(rb'[A-Z0-9]{5}-[A-Z0-9]{5}', data[38:]) or
            base64.urlsafe_b64encode(data).decode('ascii').rstrip('=') != code[4:]):
        raise UnblockError('wrong_code')
    return host, port, data[6:38], data[38:].decode('ascii')


def _unpack_phone(code):
    """`PW2-`: address, port, the path of the page and the key of its only file."""
    if type(code) is not str or not re.fullmatch(r'PW2-[A-Za-z0-9_-]{46}', code):
        raise UnblockError('wrong_code')
    data = base64.urlsafe_b64decode(code[4:] + '==')
    host, port = str(ipaddress.IPv4Address(data[:4])), int.from_bytes(data[4:6], 'big')
    if (port < 1024 or not share_page._is_home(host) or not re.fullmatch(rb'[a-z0-9]{12}', data[6:18]) or
            base64.urlsafe_b64encode(data).decode('ascii').rstrip('=') != code[4:]):
        raise UnblockError('wrong_code')
    return host, port, data[6:18].decode('ascii'), data[18:]


def _open_phone(key, sealed):
    """The servers of a phone in the form that this computer writes itself. One it cannot use is left out."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        document = json.loads(AESGCM(key).decrypt(sealed[:12], sealed[12:], _SEAL))
    except (InvalidTag, ValueError, RecursionError):
        raise UnblockError('invalid_reply') from None
    rows = document.get('nodes') if type(document) is dict and document.get('pwbpool') == 2 else None
    if type(rows) is not list or not 1 <= len(rows) <= MAX_FINDS or any(type(row) is not dict for row in rows):
        raise UnblockError('invalid_reply')
    found = []
    for row in rows:
        with suppress(UnblockError):
            node = Node.build({name: value for name, value in row.items() if name != 'name'}, source='public')
            found.append(family_links.decode(family_links.encode(node), public=True))
    if not found:
        raise UnblockError('nothing_to_share')
    return tuple(unique(found))


async def _fetch_phone(service, code):
    host, port, path, key = _unpack_phone(code)
    local, interface = await blocking(_place, host)
    _allowed(service)
    reader, writer = await asyncio.open_connection(host, port, local_addr=(local, 0), limit=8192)
    try:
        if await blocking(lambda: lan.interfaces().get(local)) != interface:
            raise UnblockError('network_unclear')
        writer.write(f'GET /{path}/finds.bin HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n'.encode())
        await writer.drain()
        head = (await reader.readuntil(b'\r\n\r\n')).lower().split(b'\r\n')
        sizes = [line.partition(b':')[2].strip() for line in head if line.startswith(b'content-length:')]
        if head[0].startswith((b'http/1.1 404 ', b'http/1.1 400 ')):
            raise UnblockError('wrong_code')
        if (not head[0].startswith(b'http/1.1 200 ') or len(sizes) != 1 or not sizes[0].isdigit()
                or not 28 < int(sizes[0]) <= MAX_SEALED):
            raise UnblockError('invalid_reply')
        return _open_phone(key, await reader.readexactly(int(sizes[0])))
    finally:
        writer.close()
        with suppress(OSError):
            await writer.wait_closed()


async def _read(reader):
    headers = (await reader.readuntil(b'\r\n\r\n')).lower().split(b'\r\n')
    if headers[0].startswith(b'http/1.0 403 '):
        raise UnblockError('wrong_code')
    sizes = [line.partition(b':')[2].strip() for line in headers if line.startswith(b'content-length:')]
    if (not headers[0].startswith(b'http/1.0 200 ') or len(sizes) != 1 or
            not sizes[0].isdigit() or not 0 < int(sizes[0]) <= MAX_BODY):
        raise UnblockError('invalid_reply')
    items = json.loads((await reader.readexactly(int(sizes[0]))).decode('ascii'))
    if type(items) is not list or not 1 <= len(items) <= MAX_FINDS:
        raise UnblockError('invalid_reply')
    return tuple(unique(family_links.decode(text, public=True) for text in items))


async def _fetch(service, code):
    host, port, pin, password = _unpack(code)
    local, interface = await blocking(_place, host)
    # This delivery's certificate is pinned by the code, before sending any bytes of the password.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    _allowed(service)
    reader, writer = await asyncio.open_connection(host, port, ssl=context, local_addr=(local, 0),
                                                    limit=4096, ssl_shutdown_timeout=1)
    try:
        certificate = writer.get_extra_info('ssl_object').getpeercert(binary_form=True)
        if not certificate or not secrets.compare_digest(pin, hashlib.sha256(certificate).digest()):
            raise UnblockError('fingerprint_mismatch')
        if await blocking(lambda: lan.interfaces().get(local)) != interface:
            raise UnblockError('network_unclear')
        _allowed(service)
        body = json.dumps(dict(code=password, retry=secrets.token_urlsafe(20))).encode()
        writer.write((f'POST /open HTTP/1.0\r\nHost: {host}:{port}\r\nContent-Type: application/json\r\n'
                      f'Content-Length: {len(body)}\r\n\r\n').encode() + body)
        await writer.drain()
        return await _read(reader)
    finally:
        writer.close()
        with suppress(OSError):
            await writer.wait_closed()


@job('family.receive', key='family', wait=True, consent=(bool, False), code=str)
async def receive(service, job, consent, code):
    agreed(consent)
    _allowed(service)
    try:
        async with asyncio.timeout(12):
            nodes = await (_fetch_phone if code.startswith('PW2-') else _fetch)(service, code)
        _allowed(service)
        job.answer = await blocking(review, service, nodes)
    except (TimeoutError, OSError):
        raise UnblockError('connection_failed') from None
    except (ValueError, RecursionError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        raise UnblockError('invalid_reply') from None


@job('family.offer', key='family', wait=True, consent=(bool, False))
async def offer(service, job, consent):
    agreed(consent)
    _allowed(service)
    if 'family' in service.tools:
        raise UnblockError('already_running')
    finds = await blocking(_finds, service)
    page = _Offer(service, await blocking(_place), finds)

    def view():
        status = page.status()
        return dict(running=status['state'] == 'waiting', seconds=status['seconds'], count=len(finds))

    async def close():
        await blocking(page.close)

    async def retire():
        if service.tools.get('family') is tool:
            await service.drop('family')

    def refresh():
        try:
            page.check()
            if view()['running']:
                return
        except UnblockError:
            pass
        service.loop.soon(retire())

    tool = Tool(view, close, refresh=refresh)
    _allowed(service)
    start = asyncio.create_task(blocking(page.start))
    try:
        await asyncio.shield(start)
        await blocking(page.check)
        job.answer = dict(pairing=page.pairing(), count=len(finds), qr_svg=share.qr_svg(page.pairing()))
        await service.hold('family', tool)
    except BaseException:
        with suppress(Exception):
            await start
        await close()
        raise


stopper('family')
