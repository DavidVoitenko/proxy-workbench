"""One owner-confirmed UDP measurement, bound to one live personal access."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import struct
import sys
import time

from . import personal, personal_check, proxytool, route_policy, secrets as vaults
from .vpn_exits import VpnError
from .vpn_personal import MAX_AGE, _Grant


MAX_FILE = 4096
_TIMEOUT = 8
_MAGIC = b'PWBUDP1'
_SIZE = len(_MAGIC) + 1 + 8 + 16 + 32


def _settings():
    """Only the process owner can configure the echo target. No URL or hostname."""
    host, _, port = os.environ.get('PROXY_WORKBENCH_UDP_ECHO', '').partition(':')
    key = os.environ.get('PROXY_WORKBENCH_UDP_ECHO_KEY', '')
    try:
        address = ipaddress.IPv4Address(host)
    except ValueError:
        return None
    if (str(address) != host or proxytool._is_blocked_source_ip(address)
            or not re.fullmatch('[1-9][0-9]{3,4}', port) or not 1024 <= int(port) <= 65535
            or not re.fullmatch('[a-fA-F0-9]{64}', key) or len(set(key)) == 1):
        return None
    return (host, int(port)), bytes.fromhex(key)


def _signed(key, role, marker):
    body = _MAGIC + role + marker
    return body + hmac.digest(key, body, 'sha256')


def _reply(packet, key, now):
    if len(packet) != _SIZE:
        return None
    marker = packet[len(_MAGIC) + 1:-32]
    stamp, = struct.unpack('!Q', marker[:8])
    if abs(now - stamp) > 30 or not hmac.compare_digest(packet, _signed(key, b'Q', marker)):
        return None
    return _signed(key, b'R', marker)


def main(argv=None):
    """Run explicitly on the owner's echo host. Never started by Preview."""
    args = sys.argv[1:] if argv is None else argv
    settings = _settings()
    if args != ['--serve-once'] or settings is None:
        return 2
    endpoint, key = settings
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
            peer.settimeout(120)
            peer.bind(endpoint)
            packet, source = peer.recvfrom(_SIZE + 1)
            response = _reply(packet, key, time.time())
            if response is None or proxytool._is_blocked_source_ip(source[0]):
                return 1
            return 0 if peer.sendto(response, source) == len(response) else 1
    except OSError:
        return 1


def _current(pool, grant):
    current = pool._available({grant.key}).get(grant.key)
    if current is None or current[0] != grant or pool._approved != (grant,):
        raise VpnError('approval_expired')
    row = current[1]
    if not row['proxy'].startswith(('socks5://', 'socks5h://')):
        raise VpnError('invalid_selection')
    return row


def _credentials(pool, grant, scheme):
    """Keep the original desk's credential handling and exact access revision."""
    row = _current(pool, grant)
    desk = pool._desk
    store = desk._store(row['storage'])
    access = desk._access(store, row)
    with store.resolve(row['id'], access_revision=row['revision']) as resolved:
        if _Grant.capture(row, store, resolved.access) != grant:
            raise VpnError('approval_expired')
        return vaults.transport_credentials(access, resolved, scheme=scheme)


async def _exchange(pool, grant, endpoint, settings, guard):
    """At most one UDP send to the pinned proxy. No direct attempt or alternate exit."""
    target, key = settings
    address = str(ipaddress.IPv4Address(await personal_check.resolve_address(endpoint)))
    if address == target[0]:
        raise VpnError('invalid_target')

    def admitted(relay_port=None):
        if not guard.permits_delivery() or _settings() != settings:
            raise VpnError('preview_expired')
        rules = proxytool.load_local_denylist(pool._desk.path.parent)
        if (rules.error or rules.match(f'{endpoint.scheme}://{address}:{endpoint.port}')
                or (relay_port is not None and rules.match(f'{endpoint.scheme}://{address}:{relay_port}'))
                or rules.match(f'{endpoint.scheme}://{target[0]}:{target[1]}')):
            raise VpnError('unavailable')
        _current(pool, grant)

    with pool._desk.lock:
        admitted()
    reader, writer = await asyncio.open_connection(address, endpoint.port, family=socket.AF_INET, limit=1024)
    try:
        if writer.get_extra_info('peername') != (address, endpoint.port):
            raise VpnError('unavailable')
        with pool._desk.lock:
            credentials = _credentials(pool, grant, endpoint.scheme)
            admitted()
            writer.write(credentials.socks5_greeting)
        await writer.drain()
        if await reader.readexactly(2) != b'\x05' + credentials.socks5_greeting[-1:]:
            raise VpnError('unavailable')
        if credentials.authenticated:
            with pool._desk.lock:
                admitted()
                writer.write(credentials.socks5_auth)
            await writer.drain()
            if await reader.readexactly(2) != b'\x01\x00':
                raise VpnError('unavailable')
        del credentials
        # RFC 1928 UDP ASSOCIATE. The client's NAT mapping is unknown.
        writer.write(b'\x05\x03\x00\x01' + bytes(6))
        await writer.drain()
        head = await reader.readexactly(4)
        if head == b'\x05\x07\x00\x01':
            await reader.readexactly(6)
            return False
        if head != b'\x05\x00\x00\x01':
            raise VpnError('unavailable')
        relay_ip, relay_port = struct.unpack('!4sH', await reader.readexactly(6))
        if relay_ip not in (bytes(4), socket.inet_aton(address)) or relay_port < 1024:
            raise VpnError('unavailable')
        header = b'\x00\x00\x00\x01' + struct.pack('!4sH', socket.inet_aton(target[0]), target[1])
        marker = struct.pack('!Q', int(time.time())) + secrets.token_bytes(16)
        request = header + _signed(key, b'Q', marker)
        expected = header + _signed(key, b'R', marker)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.setblocking(False)
            client.connect((address, relay_port))
            with pool._desk.lock:
                admitted(relay_port)
                if reader.at_eof() or client.send(request) != len(request):
                    raise VpnError('unavailable')
            reply = await asyncio.get_running_loop().sock_recv(client, len(expected) + 1)
            if reader.at_eof() or not hmac.compare_digest(reply, expected):
                raise VpnError('unavailable')
        return True
    finally:
        writer.close()


async def _probe(*args):
    async with asyncio.timeout(_TIMEOUT):
        return await _exchange(*args)


@dataclass(slots=True, repr=False)
class _Record:
    grant: _Grant
    checked_at: float
    created: float
    binding: str | None = None
    manual: dict | None = None
    measured: dict | None = None
    target_proof: bytes | None = None


def _proof(settings):
    if settings is None:
        return None
    endpoint, key = settings
    return hmac.digest(key, repr(endpoint).encode('ascii'), 'sha256')


class Measurements:
    """Private session state, serialized by Preview.lock. No stored credentials."""

    def __init__(self, clock):
        self._clock = clock
        self._records = {}
        self._last_send = 0.0

    def clear(self):
        self._records.clear()

    @staticmethod
    def configured():
        return _settings() is not None

    def _record(self, grant, item, *, create=False):
        now = self._clock()
        record = self._records.get(grant.key)
        if record and (record.grant != grant or record.checked_at != item['checked_at']
                       or not record.created <= now < record.checked_at + MAX_AGE):
            del self._records[grant.key]
            record = None
        if record is None and create:
            record = _Record(grant, item['checked_at'], now)
            self._records[grant.key] = record
        if record:
            if record.manual and not record.manual['measured_at'] <= now < record.manual['expires_at']:
                record.manual = None
            if record.measured and (not record.measured['measured_at'] <= now < record.measured['expires_at']
                                    or record.target_proof != _proof(_settings())):
                record.measured = None
        return record

    def decorate(self, candidates, available):
        for key in self._records.keys() - available.keys():
            del self._records[key]
        for row, (grant, item) in zip(candidates, available.values(), strict=True):
            record = self._record(grant, item)
            if record and record.manual:
                row['udp_manual'] = dict(record.manual)
            if record and record.measured:
                row['udp_measured'] = dict(record.measured)

    def template(self, pool, grant):
        with pool._desk.lock:
            record = self._record(grant, _current(pool, grant), create=True)
            record.binding = secrets.token_hex(16)
            doc = dict(schema=1, binding=record.binding, revision=grant.key[1], measured_at=None,
                       expires_at=int(record.checked_at + MAX_AGE), result=None)
            return dict(filename='workbench-udp.json', content=json.dumps(doc, indent=2) + '\n')

    def annotate(self, pool, grant, raw):
        try:
            doc = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=route_policy.unique_fields)
        except (ValueError, RecursionError):
            raise VpnError('invalid_evidence') from None
        with pool._desk.lock:
            item = _current(pool, grant)
            record = self._record(grant, item)
            access = pool._desk._access(pool._desk._store(item['storage']), item)
            if (not record or not record.binding or type(doc) is not dict
                    or set(doc) != {'schema', 'binding', 'revision', 'measured_at', 'expires_at', 'result'}
                    or type(doc['schema']) is not int or doc['schema'] != 1
                    or type(doc['revision']) is not int or doc['revision'] != grant.key[1]
                    or doc['binding'] != record.binding or doc['result'] not in ('passed', 'failed')
                    or type(doc['measured_at']) is not int or type(doc['expires_at']) is not int
                    or not (int(access.rotated_at or access.created_at) <= doc['measured_at'] <= self._clock()
                            < doc['expires_at'] <= min(record.checked_at, doc['measured_at']) + MAX_AGE)):
                raise VpnError('invalid_evidence')
            record.binding = None
            record.manual = dict(source='owner', result=doc['result'], measured_at=doc['measured_at'],
                                 expires_at=doc['expires_at'])
            return dict(record.manual)

    def probe(self, pool, grant, guard):
        settings = _settings()
        if settings is None:
            raise VpnError('invalid_target')
        now = time.monotonic()
        if self._last_send and now - self._last_send < 3:
            raise VpnError('busy')
        self._last_send = now
        try:
            with pool._desk.lock:
                item = _current(pool, grant)
                record = self._record(grant, item, create=True)
                record.measured = None
                endpoint = personal.parse_entry(item['proxy']).endpoint
            passed = asyncio.run(_probe(pool, grant, endpoint, settings, guard))
            with pool._desk.lock:
                if (self._record(grant, _current(pool, grant)) is not record or
                        not guard.permits_delivery() or _settings() != settings):
                    raise VpnError('approval_expired')
                measured = self._clock()
                expires = int(record.checked_at + MAX_AGE)
                if measured >= expires:
                    raise VpnError('approval_expired')
                record.target_proof = _proof(settings)
                record.measured = dict(source='probe', result='passed' if passed else 'failed',
                                       measured_at=int(measured), expires_at=expires)
                return dict(record.measured)
        except Exception:
            # Never include transport errors, hostnames or credentials in the UI.
            raise VpnError('udp_unavailable') from None

    def resolve(self, pool):
        """Only live measurements may supply the Exit.confirmed capability."""
        with pool._desk.lock:
            exits = pool.resolve()
            if not self._records:
                return exits
            available = pool._available({grant.key for grant in pool._approved})
            result = []
            for grant, item in zip(pool._approved, exits, strict=True):
                pair = available.get(grant.key)
                if not pair or pair[0] != grant:
                    raise VpnError('approval_expired')
                record = self._record(grant, pair[1])
                if record and record.measured:
                    item = item.confirmed(udp=record.measured['result'] == 'passed', ipv6=item.ipv6)
                result.append(item)
            return result


if __name__ == '__main__':
    raise SystemExit(main())
