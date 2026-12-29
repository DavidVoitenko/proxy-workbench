"""One explicit home-network search and one TV-approved installation of this release."""
from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager, suppress
import ipaddress
import os
import re
import socket
import struct
import subprocess
import tempfile
from urllib.request import getproxies

from cryptography.hazmat.primitives.asymmetric import rsa

from proxy_workbench.base import branding
from proxy_workbench.network.dns import lab
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.files import _place
from proxy_workbench.unblock.service.jobs import blocking
from proxy_workbench.unblock.sharing import handoff, share_page
from proxy_workbench.vpn.devices import cable_install

_REMOTE = '_androidtvremote2._tcp.local'
_TLS = '_adb-tls-connect._tcp.local'
_MDNS = ('224.0.0.251', 5353)
_PACKET = 9000
_LIMIT = 16
_CHUNK = 64 * 1024
_OUTPUT = 4096


def _local(address, place):
    if not isinstance(address, str) or len(address) > 15 or not share_page._is_home(address):
        return False
    network = ipaddress.IPv4Network(place['network'])
    ip = ipaddress.IPv4Address(address)
    return (ip in network and address != place['host']
            and ip not in (network.network_address, network.broadcast_address))


def _query(name, kind):
    return (struct.pack('!6H', 0, 0, 1, 0, 0, 0) + lab.encode_name(name)
            + struct.pack('!HH', kind, 1))


def _records(data):
    """Read PTR and SRV including additional records. Never dial an advertised hostname or A record."""
    if len(data) < 12:
        return []
    _, flags, questions, answers, authority, extra = struct.unpack_from('!6H', data)
    count = answers + authority + extra
    if flags & 0xfa0f != 0x8000 or questions > 4 or count > 64:
        return []
    pos, rows = 12, []
    for _ in range(questions):
        _, pos = lab._read_name(data, pos)
        if pos + 4 > len(data):
            raise ValueError
        pos += 4
    for _ in range(count):
        owner, pos = lab._read_name(data, pos)
        if pos + 10 > len(data):
            raise ValueError
        kind, family, ttl, size = struct.unpack_from('!HHIH', data, pos)
        pos += 10
        end = pos + size
        if end > len(data):
            raise ValueError
        if ttl and family & 0x7fff == 1:
            if kind == 12 and owner in (_REMOTE, _TLS):
                instance, stop = lab._read_name(data, pos)
                if stop == end and instance.endswith('.' + owner):
                    rows.append((owner, instance, None))
            elif kind == 33 and size >= 7 and owner.endswith(('.' + _REMOTE, '.' + _TLS)):
                port, = struct.unpack_from('!H', data, pos + 4)
                target, stop = lab._read_name(data, pos + 6)
                if stop == end and target.endswith('.local') and port >= 1024:
                    rows.append((_TLS if owner.endswith('.' + _TLS) else _REMOTE, owner, port))
        pos = end
    return rows


async def discover(place):
    """Ephemeral source port requests unicast answers, without taking over the system mDNS port."""
    loop = asyncio.get_running_loop()
    found, asked = {}, set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setblocking(False)
        sock.bind((place['host'], 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(place['host']))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        for name in (_REMOTE, _TLS):
            await loop.sock_sendto(sock, _query(name, 12), _MDNS)
        with suppress(TimeoutError):
            async with asyncio.timeout(2.5):
                for _ in range(128):
                    data, (host, port) = await loop.sock_recvfrom(sock, _PACKET + 1)
                    if port != _MDNS[1] or len(data) > _PACKET or not _local(host, place):
                        continue
                    try:
                        rows = _records(data)
                    except (ValueError, struct.error):
                        continue
                    for service, instance, advertised in sorted(rows, key=lambda item: item[2] is None):
                        tag = instance[:-len(service) - 1]
                        if service == _TLS and advertised is None:
                            row = found.get(host)
                            if ((not row or not row['pairing']) and instance not in asked and len(asked) < _LIMIT
                                    and re.fullmatch(r'[a-z0-9_-]{1,63}', tag)):
                                asked.add(instance)
                                await loop.sock_sendto(sock, _query(instance, 33), _MDNS)
                            continue
                        if host not in found and len(found) >= _LIMIT:
                            continue
                        row = found.setdefault(host, dict(address=host, name='', port=5555, pairing=False))
                        if service == _REMOTE:
                            # The remote-control port is not an ADB endpoint.
                            name = tag.encode('latin-1').decode('utf-8', 'replace')
                            row['name'] = ''.join(ch for ch in name if ch.isprintable())[:48]
                        else:
                            row.update(pairing=True, port=advertised)
    return list(found.values())


@asynccontextmanager
async def _stream(host, port, **options):
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port, **options), 5)
    try:
        yield reader, writer
    finally:
        writer.close()
        with suppress(OSError, TimeoutError):
            await asyncio.wait_for(writer.wait_closed(), 2)


def _new_identity():
    # Android's RSAPublicKey encoding. Only the fresh public half is ever needed.
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key().public_numbers()
    blob = (struct.pack('<II', 64, -pow(key.n, -1, 1 << 32) & 0xffffffff)
            + key.n.to_bytes(256, 'little') + pow(2, 4096, key.n).to_bytes(256, 'little')
            + struct.pack('<I', key.e))
    return base64.b64encode(blob) + b' Workbench@TV\0'


class _Adb:
    """A single ADB transport for TVs offering network debugging on port 5555."""

    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.limit, self.channel = _CHUNK, 0

    async def send(self, command, first, second, data=b''):
        magic = int.from_bytes(command, 'little') ^ 0xffffffff
        checksum = sum(data) & 0xffffffff
        self.writer.write(struct.pack('<4s5I', command, first, second, len(data), checksum, magic))
        self.writer.write(data)
        await self.writer.drain()

    async def receive(self):
        header = await self.reader.readexactly(24)
        command, first, second, size, checksum, magic = struct.unpack('<4s5I', header)
        if size > _CHUNK or magic != int.from_bytes(command, 'little') ^ 0xffffffff:
            raise UnblockError('invalid_reply')
        data = await self.reader.readexactly(size)
        if (sum(data) & 0xffffffff) != checksum:
            raise UnblockError('invalid_reply')
        return command, first, second, data

    async def authorize(self):
        await self.send(b'CNXN', 0x01000000, _CHUNK, b'host::\0')
        command, kind, _, challenge = await self.receive()
        # An open daemon or a previously approved connection must never skip the prompt.
        if (command, kind, len(challenge)) != (b'AUTH', 1, 20):
            raise UnblockError('unauthorized')
        await self.send(b'AUTH', 3, 0, await blocking(_new_identity))
        try:
            command, version, limit, banner = await self.receive()
        except (asyncio.IncompleteReadError, ConnectionResetError):
            raise UnblockError('unauthorized') from None
        if (command != b'CNXN' or version < 0x01000000 or limit < 4096
                or not banner.startswith(b'device::')):
            raise UnblockError('unauthorized')
        self.limit = min(_CHUNK, limit)

    async def run(self, command, data=b''):
        self.channel += 1
        local = self.channel
        await self.send(b'OPEN', local, 0, b'exec:' + command + b'\0')
        kind, remote, dest, payload = await self.receive()
        if kind != b'OKAY' or not remote or dest != local or payload:
            raise UnblockError('adb_command_failed')
        output = bytearray()
        closed = False
        for start in range(0, len(data), self.limit):
            await self.send(b'WRTE', local, remote, data[start:start + self.limit])
            while True:
                kind, source, dest, payload = await self.receive()
                if source != remote or dest != local:
                    raise UnblockError('invalid_reply')
                if kind == b'OKAY' and not payload:
                    break
                if kind == b'WRTE' and payload and len(output) + len(payload) <= _OUTPUT:
                    output.extend(payload)
                    await self.send(b'OKAY', local, remote)
                    continue
                if kind == b'CLSE' and not payload:
                    await self.send(b'CLSE', local, remote)
                    if start + self.limit < len(data):
                        raise UnblockError('android_install_refused' if output else 'installation_unconfirmed')
                    closed = True
                    break
                raise UnblockError('invalid_reply')
            if closed:
                break
        while not closed:
            kind, source, dest, payload = await self.receive()
            if source != remote or dest != local:
                raise UnblockError('invalid_reply')
            if kind == b'CLSE' and not payload:
                await self.send(b'CLSE', local, remote)
                break
            if kind != b'WRTE' or not payload or len(output) + len(payload) > _OUTPUT:
                raise UnblockError('invalid_reply')
            output.extend(payload)
            await self.send(b'OKAY', local, remote)
        return output.strip().decode('ascii', 'replace')


@asynccontextmanager
async def _pairing_server():
    """Use local Platform Tools for Android's pairing protocol, never the user's running server."""
    adb = cable_install.find_adb()
    if adb is None:
        raise UnblockError('no_adb')
    with socket.socket() as reserve:
        reserve.bind(('127.0.0.1', 0))
        port = reserve.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix='pwb-tv-') as home:
        env = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR') if key in os.environ}
        env.update(HOME=home, USERPROFILE=home, TMPDIR=home, TEMP=home, TMP=home, ANDROID_USER_HOME=home,
                   ANDROID_SDK_HOME=home, ADB_MDNS_AUTO_CONNECT='0', ADB_MDNS='0', LANG='C', LC_ALL='C')
        try:
            proc = await asyncio.create_subprocess_exec(
                str(adb), '-L', f'tcp:127.0.0.1:{port}', '--one-device', 'pwb-no-usb', 'server', 'nodaemon',
                env=env, cwd=home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError:
            raise UnblockError('adb_command_failed') from None
        try:
            try:
                async with asyncio.timeout(6):
                    while proc.returncode is None:
                        try:
                            ver = await _host(port, 'host:version')
                            if not re.fullmatch(r'[0-9a-fA-F]{4}', ver) or int(ver, 16) < 41:
                                raise UnblockError('unsupported_adb')
                            break
                        except (ConnectionRefusedError, ConnectionResetError, asyncio.IncompleteReadError):
                            await asyncio.sleep(.05)
            except TimeoutError:
                raise UnblockError('tool_timeout') from None
            if proc.returncode is not None:
                raise UnblockError('unsupported_adb')
            yield port
        finally:
            if proc.returncode is None:
                with suppress(ProcessLookupError, OSError):
                    proc.kill()
            await proc.wait()


async def _request(reader, writer, command):
    writer.write(f'{len(command):04x}'.encode() + command)
    await writer.drain()
    if await reader.readexactly(4) != b'OKAY':
        raise UnblockError('adb_command_failed')


async def _host(port, command):
    async with _stream('127.0.0.1', port) as (reader, writer):
        await _request(reader, writer, command.encode('ascii'))
        size = await reader.readexactly(4)
        if not re.fullmatch(rb'[a-fA-F0-9]{4}', size) or int(size, 16) > _OUTPUT:
            raise UnblockError('invalid_reply')
        return (await reader.readexactly(int(size, 16))).decode('ascii', 'replace').strip()


class _Paired:
    """Use only the transport of the TV that supplied the fresh on-screen pairing code."""

    def __init__(self, port):
        self.port = port

    async def authorize(self, device, pair_port, code):
        host = device['address']
        address = f'{host}:{pair_port}'
        # The code travels over loopback, never on the command line.
        reply = await _host(self.port, f'host:pair:{code}:{address}')
        if not reply.startswith(f'Successfully paired to {address} [guid=') or not reply.endswith(']'):
            raise UnblockError('unauthorized')
        serial = f'{host}:{device["port"]}'
        if await _host(self.port, 'host:connect:' + serial) != 'connected to ' + serial:
            raise UnblockError('device_offline')
        listing = await _host(self.port, 'host:devices-l')
        ids = [match[1] for line in listing.splitlines()
               if (match := re.fullmatch(re.escape(serial) + r'\s+device\s+.*?transport_id:([1-9][0-9]{0,18})', line))]
        if len(ids) != 1:
            raise UnblockError('device_changed')
        self.transport = ids[0]
        guid = await self.run(b'getprop persist.adb.wifi.guid')
        if not guid or reply != f'Successfully paired to {address} [guid={guid}]':
            raise UnblockError('device_changed')

    async def run(self, command, data=b''):
        async with _stream('127.0.0.1', self.port) as (reader, writer):
            await _request(reader, writer, b'host:transport-id:' + self.transport.encode('ascii'))
            await _request(reader, writer, b'exec:' + command)
            for start in range(0, len(data), _CHUNK):
                writer.write(data[start:start + _CHUNK])
                await writer.drain()
            output = bytearray()
            while part := await reader.read(_OUTPUT + 1):
                output.extend(part)
                if len(output) > _OUTPUT:
                    raise UnblockError('invalid_reply')
            return output.strip().decode('ascii', 'replace')


@asynccontextmanager
async def _connection(place, device, pair_port, code):
    if device['pairing']:
        if (not 1024 <= pair_port <= 65535 or pair_port == device['port']
                or not re.fullmatch(r'[0-9]{6}', code)):
            raise UnblockError('invalid_pin')
        async with _pairing_server() as port:
            tv = _Paired(port)
            try:
                async with asyncio.timeout(35):
                    await tv.authorize(device, pair_port, code)
            except TimeoutError:
                raise UnblockError('unauthorized') from None
            yield tv
    else:
        if pair_port or code:
            raise UnblockError('invalid_request')
        async with _stream(device['address'], 5555, local_addr=(place['host'], 0)) as streams:
            tv = _Adb(*streams)
            try:
                async with asyncio.timeout(75):
                    await tv.authorize()
            except TimeoutError:
                raise UnblockError('unauthorized') from None
            yield tv


def _check(service, job):
    if job.stopped():
        raise UnblockError('cancelled')
    view = service.connection.view()
    if (service.promise.closed_wish() or not service.promise.back() or view.get('kill_switch')
            or view['phase'] not in ('stopped', 'connected') or view.get('way') == 'tor'
            or (view.get('current') or {}).get('tool') == 'tor'):
        raise UnblockError('shield_on')
    if view['phase'] == 'connected':
        if not view.get('port'):
            raise UnblockError('shield_on')
        return f'http://127.0.0.1:{view["port"]}'
    return None


async def find(service, job, consent):
    if consent is not True:
        raise UnblockError('consent_required')
    _check(service, job)
    place = await blocking(_place, False)
    _check(service, job)
    try:
        async with asyncio.timeout(5):
            devices = await discover(place)
    except OSError:
        # A TV that does not advertise itself can still be named by its home address.
        devices = []
    _check(service, job)
    job.answer = dict(devices=devices, confirm=service.confirm.issue('tvinstall', (place, devices)))


async def _inspect(tv):
    if ('tv' not in (await tv.run(b'getprop ro.build.characteristics')).split(',')
            and await tv.run(b'pm has-feature android.software.leanback') != 'true'
            and await tv.run(b'pm has-feature amazon.hardware.fire_tv') != 'true'):
        raise UnblockError('invalid_target')
    sdk = await tv.run(b'getprop ro.build.version.sdk')
    if not re.fullmatch(r'[0-9]{2,3}', sdk) or int(sdk) < cable_install.MIN_SDK:
        raise UnblockError('android_too_old')
    abi = cable_install.pick_abi(await tv.run(b'getprop ro.product.cpu.abilist'))
    if not abi:
        raise UnblockError('unsupported_abi')
    if await tv.run(b'am get-current-user') != '0':
        raise UnblockError('primary_user_required')
    existing = await tv.run(b'pm list packages --user 0 -u org.proxyworkbench.vpn')
    if existing:
        lines = [line.strip() for line in existing.splitlines() if line.strip()]
        if any(line == f'package:{cable_install.PACKAGE_ID}' for line in lines):
            raise UnblockError('already_installed')
        if not all(line.startswith('package:') for line in lines):
            raise UnblockError('package_state_unavailable')
    return int(sdk), abi


async def _release(abi, proxy):
    version = branding.PRODUCT_VERSION
    name = cable_install.apk_name(version, abi)
    if not proxy:
        proxies = await blocking(getproxies)
        proxy = proxies.get('https') or proxies.get('all')
    found = await handoff.download(name, handoff.mirrors(version), handoff.fetcher(proxy, timeout=90))
    item = found.item
    if (item.name != name or not item.verdict.verified or item.verdict.version != version
            or not 22 <= item.size <= handoff.MAX_FILE):
        raise UnblockError('unverified')
    apk = await blocking(item.read)
    await blocking(cable_install.verify_apk_bytes, apk, abi=abi)
    return apk


async def install(service, job, address, confirm, pair_port, code):
    place, devices = service.confirm.take('tvinstall', confirm)
    if not _local(address, place):
        raise UnblockError('not_a_home_address')
    device = next((row for row in devices if row['address'] == address),
                  dict(address=address, port=5555, pairing=False))
    proxy = _check(service, job)

    async def unchanged():
        if await blocking(_place, False) != place or _check(service, job) != proxy:
            raise UnblockError('address_changed')

    job.progress(1, 3)
    await unchanged()
    try:
        async with asyncio.timeout(300), _connection(place, device, pair_port, code) as tv:
            async with asyncio.timeout(15):
                sdk, abi = await _inspect(tv)
            job.progress(2)
            await unchanged()
            try:
                async with asyncio.timeout(120):
                    apk = await _release(abi, proxy)
            except TimeoutError:
                raise UnblockError('mirrors_failed') from None
            await unchanged()
            job.progress(3)
            # Refuse replacement, downgrade, permission grants and automatic launch.
            command = ' '.join(cable_install.install_words(sdk, len(apk))).encode('ascii')
            async with asyncio.timeout(120):
                result = await tv.run(command, apk)
                if result != 'Success':
                    raise UnblockError('android_install_refused')
                package = await tv.run(b'pm list packages --user 0 --show-versioncode org.proxyworkbench.vpn')
                expected = cable_install.version_code(branding.PRODUCT_VERSION)
                if package != f'package:{cable_install.PACKAGE_ID} versionCode:{expected}':
                    raise UnblockError('installation_unconfirmed')
            return dict(installed=True, version=branding.PRODUCT_VERSION)
    except (OSError, asyncio.IncompleteReadError):
        if job.done >= 3:
            raise UnblockError('installation_unconfirmed') from None
        raise UnblockError('device_offline') from None
