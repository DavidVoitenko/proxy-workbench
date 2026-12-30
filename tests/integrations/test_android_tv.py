"""Protocol-level tests for home-network Android TV discovery and ADB installation."""
from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager, suppress
import hashlib
import os
from pathlib import Path
import re
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import rsa

from proxy_workbench.base import branding
from proxy_workbench.integrations import android_tv
from proxy_workbench.network.dns import lab
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import actions as _actions  # noqa: F401
from proxy_workbench.unblock.service import service as unblock_service
from proxy_workbench.unblock.service.jobs import Confirmations, Jobs, Loop
from proxy_workbench.unblock.sharing import handoff
from proxy_workbench.vpn.devices import cable_install
from tests.vpn.devices.test_cable_install import _build_base_zip, _make_cert, _sign_zip

ROOT = Path(__file__).resolve().parents[2]
PLACE = {'host': '192.168.1.10', 'network': '192.168.1.0/24'}
TV_IP = '192.168.1.50'


def _build_signed_apk(abi: str = 'arm64-v8a', *, include_lib: bool = True,
                      key=None) -> tuple[bytes, str]:
    key = key or rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cert = _make_cert(key)
    raw, eocd = _build_base_zip(abi=abi, include_lib=include_lib)
    return _sign_zip(raw, eocd, key, cert)


def _dns_rr(owner: str, kind: int, rdata: bytes, ttl: int = 120, cls: int = 1) -> bytes:
    return lab.encode_name(owner) + struct.pack('!HHIH', kind, cls, ttl, len(rdata)) + rdata


def _dns_response(answers: list[bytes], extras: list[bytes] = (), flags: int = 0x8400,
                  questions: bytes = b'', qdcount: int = 0) -> bytes:
    header = struct.pack('!6H', 0, flags, qdcount, len(answers), 0, len(extras))
    return header + questions + b''.join(answers) + b''.join(extras)


def _ptr_rr(owner: str, target: str, ttl: int = 120) -> bytes:
    return _dns_rr(owner, 12, lab.encode_name(target), ttl=ttl)


def _srv_rr(owner: str, port: int, target: str = 'living-room.local', ttl: int = 120) -> bytes:
    return _dns_rr(owner, 33, struct.pack('!HHH', 0, 0, port) + lab.encode_name(target), ttl=ttl)


class _FakeJob:
    def __init__(self):
        self.done = 0
        self.total = None
        self.answer = None
        self._stopped = threading.Event()

    def stopped(self) -> bool:
        return self._stopped.is_set()

    def stop(self) -> None:
        self._stopped.set()

    def progress(self, done, total=None, *_) -> None:
        self.done = int(done or 0)
        self.total = self.total if total is None else int(total)


class _FakePromise:
    def __init__(self, closed: bool = False, back: bool = True):
        self._closed = closed
        self._back = back

    def closed_wish(self) -> bool:
        return self._closed

    def back(self) -> bool:
        return self._back


class _FakeConnection:
    def __init__(self, phase: str = 'stopped', port: int | None = None,
                 kill_switch: bool = False, way: str | None = None, tool: str | None = None):
        self._view = {
            'phase': phase,
            'port': port,
            'kill_switch': kill_switch,
            'way': way,
            'current': {'tool': tool} if tool else None,
        }

    def view(self) -> dict:
        return dict(self._view)


class _FakeService:
    def __init__(self, *, connection=None, promise=None):
        self.connection = connection or _FakeConnection()
        self.promise = promise or _FakePromise()
        self.confirm = Confirmations()


def _adb_pack(command: bytes, first: int, second: int, data: bytes = b'') -> bytes:
    magic = int.from_bytes(command, 'little') ^ 0xffffffff
    return struct.pack('<4s5I', command, first, second, len(data), sum(data) & 0xffffffff, magic) + data


async def _adb_recv(reader: asyncio.StreamReader) -> tuple[bytes, int, int, bytes]:
    header = await reader.readexactly(24)
    command, first, second, size, checksum, magic = struct.unpack('<4s5I', header)
    assert magic == (int.from_bytes(command, 'little') ^ 0xffffffff), f'bad magic for {command!r}'
    data = await reader.readexactly(size)
    assert checksum == (sum(data) & 0xffffffff), f'bad checksum for {command!r}'
    return command, first, second, data


class _FakeTvServer:
    """Loopback TCP server speaking the ADB transport protocol."""

    def __init__(self, *, approved: asyncio.Event | None = None, props: dict[str, str] | None = None,
                 features: set[str] | None = None, current_user: str = '0',
                 existing_pkg: str = '', post_install_pkg: str | None = None,
                 install_reply: str = 'Success', skip_auth: bool = False,
                 reject_auth: bool = False, stall_auth: bool = False,
                 corrupt_magic: bool = False, corrupt_checksum: bool = False,
                 drop_during_inspect: bool = False,
                 drop_before_install: bool = False, drop_during_install: bool = False,
                 midstream_failure: str | None = None, maxdata: int = 8192):
        self.approved = approved
        self.props = {
            'ro.build.characteristics': 'tv,nosdcard',
            'ro.build.version.sdk': '33',
            'ro.product.cpu.abilist': 'arm64-v8a,armeabi-v7a',
        }
        if props:
            self.props.update(props)
        self.features = set(features) if features is not None else {'android.software.leanback'}
        self.current_user = current_user
        self.existing_pkg = existing_pkg
        expected_ver = cable_install.version_code(branding.PRODUCT_VERSION)
        self.post_install_pkg = (
            f'package:{cable_install.PACKAGE_ID} versionCode:{expected_ver}'
            if post_install_pkg is None else post_install_pkg
        )
        self.install_reply = install_reply
        self.skip_auth = skip_auth
        self.reject_auth = reject_auth
        self.stall_auth = stall_auth
        self.corrupt_magic = corrupt_magic
        self.corrupt_checksum = corrupt_checksum
        self.drop_during_inspect = drop_during_inspect
        self.drop_before_install = drop_before_install
        self.drop_during_install = drop_during_install
        self.midstream_failure = midstream_failure
        self.maxdata = maxdata

        self.server: asyncio.AbstractServer | None = None
        self.port = 0
        self.identities: list[bytes] = []
        self.commands: list[bytes] = []
        self.received_apk = bytearray()
        self.auth_received = asyncio.Event()
        self.connection_closed = asyncio.Event()
        self._tasks: set[asyncio.Task] = set()
        self._writers: set[asyncio.StreamWriter] = set()

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._handle, '127.0.0.1', 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self.port

    async def close(self) -> None:
        for writer in list(self._writers):
            writer.close()
        tasks = [t for t in self._tasks if not t.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    async def _send_raw(self, writer: asyncio.StreamWriter, command: bytes,
                        first: int, second: int, data: bytes = b'') -> None:
        packet = bytearray(_adb_pack(command, first, second, data))
        if self.corrupt_magic and command == b'AUTH':
            packet[20] ^= 0xff
        if self.corrupt_checksum and command == b'AUTH':
            packet[16] ^= 0xff
        writer.write(packet)
        await writer.drain()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._tasks.add(task)
        self._writers.add(writer)
        try:
            cmd, version, maxdata, banner = await _adb_recv(reader)
            assert cmd == b'CNXN' and banner == b'host::\0'
            if self.skip_auth:
                await self._send_raw(writer, b'CNXN', 0x01000001, self.maxdata, b'device::ro.product.name=tv\0')
                return
            await self._send_raw(writer, b'AUTH', 1, 0, b'01234567890123456789')
            if self.corrupt_magic or self.corrupt_checksum:
                return
            cmd, kind, arg2, pubkey = await _adb_recv(reader)
            if (cmd, kind, arg2) != (b'AUTH', 3, 0):
                return
            self.identities.append(pubkey)
            self.auth_received.set()
            if self.reject_auth:
                return
            if self.stall_auth:
                await asyncio.sleep(5)
                return
            if self.approved is not None:
                approve_wait = asyncio.create_task(self.approved.wait())
                eof_wait = asyncio.create_task(reader.read(1))
                done, pending = await asyncio.wait(
                    (approve_wait, eof_wait), return_when=asyncio.FIRST_COMPLETED
                )
                for p in pending:
                    p.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
                if eof_wait in done and not self.approved.is_set():
                    return
            await self._send_raw(writer, b'CNXN', 0x01000001, min(self.maxdata, maxdata),
                                 b'device::ro.product.name=tv\0')

            remote_id = 100
            while True:
                try:
                    cmd, local_id, arg2, payload = await _adb_recv(reader)
                except asyncio.IncompleteReadError:
                    return
                if cmd != b'OPEN':
                    continue
                assert payload.startswith(b'exec:') and payload.endswith(b'\0')
                exec_cmd = payload[5:-1]
                self.commands.append(exec_cmd)
                remote_id += 1
                if self.drop_during_inspect and exec_cmd == b'getprop ro.build.version.sdk':
                    return
                if self.drop_before_install and exec_cmd.startswith(b'cmd package install'):
                    return
                await self._send_raw(writer, b'OKAY', remote_id, local_id)
                if re.match(rb'cmd package install (?:-R )?--user 0 -S \d', exec_cmd):
                    expected_len = int(exec_cmd.split(b'-S ')[1].split(b' ')[0])
                    self.received_apk.clear()
                    sent_failure = False
                    while len(self.received_apk) < expected_len:
                        wcmd, wlocal, wremote, chunk = await _adb_recv(reader)
                        assert wcmd == b'WRTE' and wlocal == local_id and wremote == remote_id
                        self.received_apk.extend(chunk)
                        if self.drop_during_install:
                            return
                        if self.midstream_failure and not sent_failure:
                            sent_failure = True
                            await self._send_raw(writer, b'WRTE', remote_id, local_id,
                                                 self.midstream_failure.encode('ascii'))
                            okay_cmd, _, _, _ = await _adb_recv(reader)
                            assert okay_cmd == b'OKAY'
                            await self._send_raw(writer, b'CLSE', remote_id, local_id)
                            clse_cmd, _, _, _ = await _adb_recv(reader)
                            assert clse_cmd == b'CLSE'
                            break
                        await self._send_raw(writer, b'OKAY', remote_id, local_id)
                    if sent_failure:
                        continue
                    reply_text = self.install_reply
                else:
                    reply_text = self._answer_command(exec_cmd)
                if reply_text:
                    await self._send_raw(writer, b'WRTE', remote_id, local_id, reply_text.encode('ascii'))
                    okay_cmd, olocal, oremote, opayload = await _adb_recv(reader)
                    assert (okay_cmd, olocal, oremote, opayload) == (b'OKAY', local_id, remote_id, b'')
                await self._send_raw(writer, b'CLSE', remote_id, local_id)
                clse_cmd, clocal, cremote, cpayload = await _adb_recv(reader)
                assert (clse_cmd, clocal, cremote, cpayload) == (b'CLSE', local_id, remote_id, b'')
        finally:
            self._writers.discard(writer)
            if task is not None:
                self._tasks.discard(task)
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()
            self.connection_closed.set()

    def _answer_command(self, exec_cmd: bytes) -> str:
        text = exec_cmd.decode('ascii')
        if text.startswith('getprop '):
            return self.props.get(text[8:], '')
        if text.startswith('pm has-feature '):
            return 'true' if text[15:] in self.features else 'false'
        if text == 'am get-current-user':
            return self.current_user
        if text == 'pm list packages --user 0 -u org.proxyworkbench.vpn':
            return self.existing_pkg
        if text == 'pm list packages --user 0 --show-versioncode org.proxyworkbench.vpn':
            return self.post_install_pkg
        raise AssertionError(f'Unexpected command: {text!r}')


class _MdnsResponder:
    """Loopback UDP responder answering PTR/SRV queries for discover() tests."""

    def __init__(self, handler):
        self.handler = handler
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]
        self.queries: list[tuple[str, int]] = []
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._serve())

    async def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
        self.sock.close()

    async def _serve(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            data, peer = await loop.sock_recvfrom(self.sock, 4096)
            msg = lab.parse_message(data)
            if not msg.question:
                continue
            qname, qtype, _ = msg.question
            self.queries.append((qname, qtype))
            packets = self.handler(qname, qtype)
            for packet in packets:
                await loop.sock_sendto(self.sock, packet, peer)


_FAKE_PAIRING_ADB = r"""
import os, socket, struct, sys

state_path = sys.argv[1]
args = sys.argv[2:]
import json
state = json.loads(open(state_path, encoding='utf-8').read())
with open(state['log'], 'a', encoding='utf-8') as log:
    log.write(json.dumps({'args': args, 'env': {
        'HOME': os.environ.get('HOME'),
        'ADB_MDNS_AUTO_CONNECT': os.environ.get('ADB_MDNS_AUTO_CONNECT'),
        'ADB_MDNS': os.environ.get('ADB_MDNS'),
    }}) + '\n')

if state.get('exit_code') is not None:
    sys.exit(state['exit_code'])

assert args[0] == '-L' and args[1].startswith('tcp:127.0.0.1:')
assert args[2:] == ['--one-device', 'pwb-no-usb', 'server', 'nodaemon']
assert os.environ.get('ADB_MDNS_AUTO_CONNECT') == '0'
assert os.environ.get('ADB_MDNS') == '0'
port = int(args[1].rsplit(':', 1)[1])

def recv_exact(conn, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)

def send_status(conn, text):
    raw = text.encode('ascii')
    conn.sendall(b'OKAY' + f'{len(raw):04x}'.encode('ascii') + raw)

srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(('127.0.0.1', port))
srv.listen(8)
srv.settimeout(10)

while True:
    try:
        conn, _ = srv.accept()
    except socket.timeout:
        break
    with conn:
        conn.settimeout(5)
        head = recv_exact(conn, 4)
        if not head:
            continue
        length = int(head, 16)
        cmd = recv_exact(conn, length).decode('ascii')
        if cmd == 'host:version':
            send_status(conn, state.get('version', '0029'))
        elif cmd.startswith('host:pair:'):
            _, _, code, addr = cmd.split(':', 3)
            with open(state['log'], 'a', encoding='utf-8') as log:
                log.write(json.dumps({'pair': {'code': code, 'addr': addr}}) + '\n')
            if state.get('pair_ok', True):
                send_status(conn, f"Successfully paired to {addr} [guid={state.get('pair_guid', 'tv-guid-1')}]")
            else:
                send_status(conn, 'Failed: Wrong password or connection was dropped.')
        elif cmd.startswith('host:connect:'):
            serial = cmd.split(':', 2)[2]
            send_status(conn, f'connected to {serial}' if state.get('connect_ok', True) else f'cannot connect to {serial}')
        elif cmd == 'host:devices-l':
            send_status(conn, state.get('devices', f"{state['serial']} device product:tv transport_id:7"))
        elif cmd.startswith('host:transport-id:'):
            tid = cmd.split(':', 2)[2]
            assert tid == '7'
            conn.sendall(b'OKAY')
            ehead = recv_exact(conn, 4)
            ecmd = recv_exact(conn, int(ehead, 16)).decode('ascii')
            assert ecmd.startswith('exec:')
            body = ecmd[5:]
            conn.sendall(b'OKAY')
            if body.startswith('cmd package install -R --user 0 -S '):
                expected = int(body.split('-S ')[1].split(' ')[0])
                apk = recv_exact(conn, expected)
                open(state['apk_out'], 'wb').write(apk)
                conn.sendall(b'Success')
            elif body == 'getprop persist.adb.wifi.guid':
                conn.sendall(state.get('device_guid', 'tv-guid-1').encode('ascii'))
            elif body == 'getprop ro.build.characteristics':
                conn.sendall(b'tv')
            elif body == 'getprop ro.build.version.sdk':
                conn.sendall(b'33')
            elif body == 'getprop ro.product.cpu.abilist':
                conn.sendall(b'arm64-v8a')
            elif body == 'am get-current-user':
                conn.sendall(b'0')
            elif body == 'pm list packages --user 0 -u org.proxyworkbench.vpn':
                conn.sendall(b'')
            elif body == 'pm list packages --user 0 --show-versioncode org.proxyworkbench.vpn':
                conn.sendall(state['post_pkg'].encode('ascii'))
            else:
                conn.sendall(b'')
        else:
            conn.sendall(b'FAIL0007unknown')
"""


class MdnsTests(unittest.IsolatedAsyncioTestCase):
    def test_records_rejects_hostile_and_truncated_packets(self):
        # Truncated header (< 12 bytes).
        self.assertEqual(android_tv._records(b'\x00' * 11), [])
        # Truncated question section.
        bad_q = struct.pack('!6H', 0, 0x8000, 1, 0, 0, 0) + lab.encode_name(android_tv._REMOTE) + b'\x00'
        with self.assertRaises(ValueError):
            android_tv._records(bad_q)
        # Truncated resource record header.
        bad_rr = struct.pack('!6H', 0, 0x8000, 0, 1, 0, 0) + lab.encode_name(android_tv._REMOTE) + b'\x00' * 5
        with self.assertRaises(ValueError):
            android_tv._records(bad_rr)
        # Invalid compression pointer.
        bad_ptr = struct.pack('!6H', 0, 0x8000, 0, 1, 0, 0) + b'\xc0\x20'
        with self.assertRaises(ValueError):
            android_tv._records(bad_ptr)
        # TTL 0 and low port (< 1024) are ignored.
        ignored = _dns_response([
            _ptr_rr(android_tv._REMOTE, 'Living.' + android_tv._REMOTE, ttl=0),
            _srv_rr('tv1.' + android_tv._TLS, 80),
        ])
        self.assertEqual(android_tv._records(ignored), [])

    async def test_discover_remote_only_keeps_port_5555_and_cleans_name(self):
        name = 'Living\x00Room TV'
        instance = f'{name}.{android_tv._REMOTE}'

        def handle(qname, qtype):
            if qname == android_tv._REMOTE and qtype == 12:
                return [_dns_response([_ptr_rr(android_tv._REMOTE, instance)], [_srv_rr(instance, 6466)])]
            return []

        responder = _MdnsResponder(handle)
        await responder.start()
        self.addAsyncCleanup(responder.close)
        with (patch.object(android_tv, '_MDNS', ('127.0.0.1', responder.port)),
              patch.object(android_tv, '_local', return_value=True),
              patch.object(android_tv.asyncio, 'timeout', lambda _: _short_timeout(0.25))):
            devices = await android_tv.discover({'host': '127.0.0.1', 'network': '127.0.0.0/8'})
        self.assertEqual(devices, [{'address': '127.0.0.1', 'name': 'livingroom tv', 'port': 5555, 'pairing': False}])

    async def test_discover_tls_ptr_then_srv_followup(self):
        instance = f'adb-tv-01.{android_tv._TLS}'

        def handle(qname, qtype):
            if qname == android_tv._TLS and qtype == 12:
                return [_dns_response([_ptr_rr(android_tv._TLS, instance)])]
            if qname == instance and qtype == 33:
                return [_dns_response([_srv_rr(instance, 41235)])]
            return []

        responder = _MdnsResponder(handle)
        await responder.start()
        self.addAsyncCleanup(responder.close)
        with (patch.object(android_tv, '_MDNS', ('127.0.0.1', responder.port)),
              patch.object(android_tv, '_local', return_value=True),
              patch.object(android_tv.asyncio, 'timeout', lambda _: _short_timeout(0.25))):
            devices = await android_tv.discover({'host': '127.0.0.1', 'network': '127.0.0.0/8'})
        self.assertEqual(devices, [{'address': '127.0.0.1', 'name': '', 'port': 41235, 'pairing': True}])
        self.assertIn((instance, 33), responder.queries)

    async def test_discover_combined_remote_and_tls_avoids_redundant_srv_query(self):
        remote_inst = f'My TV.{android_tv._REMOTE}'
        tls_inst = f'adb-my-tv.{android_tv._TLS}'

        def handle(qname, qtype):
            if qname == android_tv._TLS and qtype == 12:
                return [_dns_response(
                    [_ptr_rr(android_tv._REMOTE, remote_inst), _ptr_rr(android_tv._TLS, tls_inst)],
                    [_srv_rr(tls_inst, 39876), _srv_rr(remote_inst, 6466)],
                )]
            return []

        responder = _MdnsResponder(handle)
        await responder.start()
        self.addAsyncCleanup(responder.close)
        with (patch.object(android_tv, '_MDNS', ('127.0.0.1', responder.port)),
              patch.object(android_tv, '_local', return_value=True),
              patch.object(android_tv.asyncio, 'timeout', lambda _: _short_timeout(0.25))):
            devices = await android_tv.discover({'host': '127.0.0.1', 'network': '127.0.0.0/8'})
        self.assertEqual(devices, [{'address': '127.0.0.1', 'name': 'my tv', 'port': 39876, 'pairing': True}])
        self.assertFalse(any(qtype == 33 for _, qtype in responder.queries))

    async def test_discover_tls_ptr_without_srv_emits_no_phantom_device(self):
        instance = f'adb-silent-01.{android_tv._TLS}'

        def handle(qname, qtype):
            if qname == android_tv._TLS and qtype == 12:
                return [_dns_response([_ptr_rr(android_tv._TLS, instance)])]
            return []

        responder = _MdnsResponder(handle)
        await responder.start()
        self.addAsyncCleanup(responder.close)
        with (patch.object(android_tv, '_MDNS', ('127.0.0.1', responder.port)),
              patch.object(android_tv, '_local', return_value=True),
              patch.object(android_tv.asyncio, 'timeout', lambda _: _short_timeout(0.25))):
            devices = await android_tv.discover({'host': '127.0.0.1', 'network': '127.0.0.0/8'})
        self.assertEqual(devices, [])

    async def test_discover_ignores_wrong_port_non_home_and_oversized_packets(self):
        instance = f'Bad TV.{android_tv._REMOTE}'
        good_pkt = _dns_response([_ptr_rr(android_tv._REMOTE, instance)])
        big_pkt = good_pkt + b'\x00' * (android_tv._PACKET + 10)

        def handle_big(qname, qtype):
            if qname == android_tv._REMOTE and qtype == 12:
                return [big_pkt]
            return []

        responder = _MdnsResponder(handle_big)
        await responder.start()
        self.addAsyncCleanup(responder.close)
        # Oversized packet -> ignored.
        with (patch.object(android_tv, '_MDNS', ('127.0.0.1', responder.port)),
              patch.object(android_tv, '_local', return_value=True),
              patch.object(android_tv.asyncio, 'timeout', lambda _: _short_timeout(0.2))):
            devices = await android_tv.discover({'host': '127.0.0.1', 'network': '127.0.0.0/8'})
        self.assertEqual(devices, [])

        # Wrong source port -> ignored.
        responder_good = _MdnsResponder(lambda qname, qtype: [good_pkt] if qname == android_tv._REMOTE else [])
        await responder_good.start()
        self.addAsyncCleanup(responder_good.close)
        def send_from_other_port(qname, qtype):
            if qname == android_tv._REMOTE and qtype == 12:
                return [good_pkt]
            return []
        wrong_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(wrong_sock.close)
        wrong_sock.bind(('127.0.0.1', 0))
        with (patch.object(android_tv, '_MDNS', ('127.0.0.1', responder_good.port)),
              patch.object(android_tv, '_local', return_value=True),
              patch.object(android_tv.asyncio, 'timeout', lambda _: _short_timeout(0.2))):
            # Non-home IP -> ignored.
            with patch.object(android_tv, '_local', return_value=False):
                devices = await android_tv.discover({'host': '127.0.0.1', 'network': '127.0.0.0/8'})
            self.assertEqual(devices, [])
        # Wrong source port check using a spoofed sender port via sock_recvfrom.
        real_sock_cls = android_tv.socket.socket
        class _WrongPortLoop:
            def __init__(self, loop):
                self._loop = loop
                self._sent = False
            async def sock_sendto(self, *args):
                return await self._loop.sock_sendto(*args)
            async def sock_recvfrom(self, sock, n):
                if not self._sent:
                    self._sent = True
                    return good_pkt, ('127.0.0.1', responder_good.port + 1)
                await asyncio.sleep(5)
        real_get_loop = asyncio.get_running_loop
        with (patch.object(android_tv, '_MDNS', ('127.0.0.1', responder_good.port)),
              patch.object(android_tv, '_local', return_value=True),
              patch.object(android_tv.asyncio, 'get_running_loop', lambda: _WrongPortLoop(real_get_loop())),
              patch.object(android_tv.asyncio, 'timeout', lambda _: _short_timeout(0.15))):
            devices = await android_tv.discover({'host': '127.0.0.1', 'network': '127.0.0.0/8'})
        self.assertEqual(devices, [])
        self.assertIsNotNone(real_sock_cls)


_REAL_TIMEOUT = asyncio.timeout


@asynccontextmanager
async def _short_timeout(seconds: float):
    async with _REAL_TIMEOUT(seconds):
        yield


def _patch_stream(tv_port: int):
    real_stream = android_tv._stream

    @asynccontextmanager
    async def redirected(host, port, **options):
        assert host == TV_IP and port == 5555
        async with real_stream('127.0.0.1', tv_port) as streams:
            yield streams

    return patch.object(android_tv, '_stream', redirected)


def _fake_download_fn(apk: bytes, cert_sha: str, name: str, *, called: list | None = None,
                      delay: float = 0.0, version: str | None = None):
    version = version or branding.PRODUCT_VERSION

    async def fake_download(req_name, sources, fetch, **kwargs):
        if called is not None:
            called.append((req_name, fetch))
        if delay:
            await asyncio.sleep(delay)
        digest = hashlib.sha256(apk).hexdigest()
        item = handoff.Item(name, len(apk), digest, handoff.Verdict('listed', version, name), content=apk)
        return handoff.Downloaded(item, 'github', {})

    return fake_download


class AdbProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_an_old_box_gets_only_the_words_that_it_knows(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')
        for sdk, words in (('27', f'cmd package install --user 0 -S {len(apk)}'),
                           ('28', f'cmd package install -R --user 0 -S {len(apk)}'),
                           ('29', f'cmd package install -R --user 0 -S {len(apk)} -')):
            with self.subTest(sdk=sdk):
                tv = _FakeTvServer(props={'ro.build.version.sdk': sdk})
                await tv.start()
                self.addAsyncCleanup(tv.close)
                service, job = _FakeService(), _FakeJob()
                with (patch.object(android_tv, '_place', return_value=PLACE),
                      patch.object(android_tv, 'discover', return_value=[
                          {'address': TV_IP, 'name': 'Box', 'port': 5555, 'pairing': False}]),
                      _patch_stream(tv.port),
                      patch.object(android_tv, 'getproxies', return_value={}),
                      patch.object(cable_install, 'ANDROID_CERT_SHA256', cert_sha),
                      patch.object(handoff, 'download', _fake_download_fn(apk, cert_sha, name)),
                      patch.object(handoff, 'fetcher', lambda proxy=None, timeout=90: ('fetcher', proxy))):
                    await android_tv.find(service, job, True)
                    result = await asyncio.wait_for(
                        android_tv.install(service, _FakeJob(), TV_IP, job.answer['confirm'], 0, ''), 10)
                self.assertTrue(result['installed'])
                self.assertEqual([c for c in tv.commands if b'install' in c], [words.encode('ascii')])
                self.assertEqual(bytes(tv.received_apk), apk)

    async def test_full_install_waits_for_tv_approval_and_uses_fresh_keys(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        approved = asyncio.Event()
        tv = _FakeTvServer(approved=approved)
        await tv.start()
        self.addAsyncCleanup(tv.close)

        service = _FakeService()
        dl_called = []
        apk_name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')

        with (patch.object(android_tv, '_place', return_value=PLACE),
              patch.object(android_tv, 'discover', return_value=[
                  {'address': TV_IP, 'name': 'Living Room', 'port': 5555, 'pairing': False}
              ]),
              _patch_stream(tv.port),
              patch.object(android_tv, 'getproxies', return_value={}) as proxies,
              patch.object(cable_install, 'ANDROID_CERT_SHA256', cert_sha),
              patch.object(handoff, 'download', _fake_download_fn(apk, cert_sha, apk_name, called=dl_called)),
              patch.object(handoff, 'fetcher', lambda proxy=None, timeout=90: ('fetcher', proxy))):
            find_job = _FakeJob()
            await android_tv.find(service, find_job, True)
            confirm = find_job.answer['confirm']

            install_job = _FakeJob()
            task = asyncio.create_task(android_tv.install(service, install_job, TV_IP, confirm, 0, ''))
            await asyncio.wait_for(tv.auth_received.wait(), 5)
            # Before approval on TV screen: no download and no APK bytes sent.
            self.assertEqual(dl_called, [])
            self.assertEqual(len(tv.received_apk), 0)
            self.assertTrue(tv.identities[0].endswith(b' Workbench@TV\0'))
            raw_blob = base64.b64decode(tv.identities[0].removesuffix(b' Workbench@TV\0'))
            self.assertEqual(len(raw_blob), 524)

            approved.set()
            result = await asyncio.wait_for(task, 10)
            self.assertEqual(result, {'installed': True, 'version': branding.PRODUCT_VERSION})
            self.assertEqual(bytes(tv.received_apk), apk)
            self.assertEqual(len(dl_called), 1)
            proxies.assert_called_once_with()
            self.assertEqual(dl_called[0][1], ('fetcher', None))

            # Replaying the same confirm token must fail.
            with self.assertRaisesRegex(UnblockError, '^confirm_expired$'):
                await android_tv.install(service, _FakeJob(), TV_IP, confirm, 0, '')

            # A second install must generate a different fresh RSA key.
            find_job2 = _FakeJob()
            await android_tv.find(service, find_job2, True)
            tv.existing_pkg = ''
            with self.assertRaises(UnblockError):
                # Force rejection after AUTH so we just inspect the second identity.
                tv.reject_auth = True
                await android_tv.install(service, _FakeJob(), TV_IP, find_job2.answer['confirm'], 0, '')
            self.assertEqual(len(tv.identities), 2)
            self.assertNotEqual(tv.identities[0], tv.identities[1])

    async def test_fire_tv_feature_is_accepted(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        tv = _FakeTvServer(props={'ro.build.characteristics': 'default'}, features={'amazon.hardware.fire_tv'})
        await tv.start()
        self.addAsyncCleanup(tv.close)
        service = _FakeService()
        apk_name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')
        with (patch.object(android_tv, '_place', return_value=PLACE),
              patch.object(android_tv, 'discover', return_value=[]),
              _patch_stream(tv.port),
              patch.object(cable_install, 'ANDROID_CERT_SHA256', cert_sha),
              patch.object(handoff, 'download', _fake_download_fn(apk, cert_sha, apk_name))):
            find_job = _FakeJob()
            await android_tv.find(service, find_job, True)
            result = await android_tv.install(service, _FakeJob(), TV_IP, find_job.answer['confirm'], 0, '')
        self.assertEqual(result['installed'], True)
        self.assertEqual(bytes(tv.received_apk), apk)

    async def test_find_requires_consent_and_respects_protections(self):
        service = _FakeService()
        with patch.object(android_tv, 'discover', side_effect=AssertionError('must not scan')):
            with self.assertRaisesRegex(UnblockError, '^consent_required$'):
                await android_tv.find(service, _FakeJob(), False)

        cases = [
            _FakeService(connection=_FakeConnection(kill_switch=True)),
            _FakeService(promise=_FakePromise(closed=True)),
            _FakeService(promise=_FakePromise(back=False)),
            _FakeService(connection=_FakeConnection(phase='connected', port=1080, way='tor')),
            _FakeService(connection=_FakeConnection(phase='connected', port=1080, tool='tor')),
            _FakeService(connection=_FakeConnection(phase='starting')),
            _FakeService(connection=_FakeConnection(phase='connected', port=None)),
        ]
        for svc in cases:
            with patch.object(android_tv, 'discover', side_effect=AssertionError('must not scan')):
                with self.assertRaisesRegex(UnblockError, '^shield_on$'):
                    await android_tv.find(svc, _FakeJob(), True)

    async def test_connected_vpn_routes_download_through_local_proxy(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        tv = _FakeTvServer()
        await tv.start()
        self.addAsyncCleanup(tv.close)
        service = _FakeService(connection=_FakeConnection(phase='connected', port=12345))
        seen_proxies = []
        apk_name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')

        def fake_fetcher(proxy=None, timeout=90):
            seen_proxies.append(proxy)
            return ('fetcher', proxy)

        with (patch.object(android_tv, '_place', return_value=PLACE),
              patch.object(android_tv, 'discover', return_value=[]),
              _patch_stream(tv.port),
              patch.object(cable_install, 'ANDROID_CERT_SHA256', cert_sha),
              patch.object(handoff, 'download', _fake_download_fn(apk, cert_sha, apk_name)),
              patch.object(handoff, 'fetcher', fake_fetcher)):
            find_job = _FakeJob()
            await android_tv.find(service, find_job, True)
            await android_tv.install(service, _FakeJob(), TV_IP, find_job.answer['confirm'], 0, '')
        self.assertEqual(seen_proxies, ['http://127.0.0.1:12345'])

    async def test_stopped_vpn_uses_getproxies(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        seen_proxies = []
        apk_name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')

        def fake_fetcher(proxy=None, timeout=90):
            seen_proxies.append(proxy)
            return ('fetcher', proxy)

        with (patch.object(android_tv, 'getproxies', return_value={'https': 'http://127.0.0.1:8899'}),
              patch.object(cable_install, 'ANDROID_CERT_SHA256', cert_sha),
              patch.object(handoff, 'download', _fake_download_fn(apk, cert_sha, apk_name)),
              patch.object(handoff, 'fetcher', fake_fetcher)):
            await android_tv._release('arm64-v8a', None)
        self.assertEqual(seen_proxies, ['http://127.0.0.1:8899'])

    async def test_protocol_and_security_failures(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        apk_name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')

        async def run_case(tv_kwargs, expected_code, *, custom_apk=None, custom_cert=None,
                           dl_delay=0.0, target_ip=TV_IP, place_changes=False):
            tv = _FakeTvServer(**tv_kwargs)
            await tv.start()
            try:
                svc = _FakeService()
                dl_called = []
                places = [PLACE, PLACE, PLACE]
                if place_changes:
                    places = [PLACE, PLACE, {'host': '192.168.1.11', 'network': '192.168.1.0/24'}]
                use_apk = apk if custom_apk is None else custom_apk
                use_cert = cert_sha if custom_cert is None else custom_cert
                with (patch.object(android_tv, '_place', side_effect=places if place_changes else lambda _: PLACE),
                      patch.object(android_tv, 'discover', return_value=[]),
                      _patch_stream(tv.port),
                      patch.object(cable_install, 'ANDROID_CERT_SHA256', use_cert),
                      patch.object(handoff, 'download',
                                   _fake_download_fn(use_apk, use_cert, apk_name, called=dl_called, delay=dl_delay))):
                    fj = _FakeJob()
                    await android_tv.find(svc, fj, True)
                    with self.assertRaisesRegex(UnblockError, f'^{expected_code}$'):
                        await android_tv.install(svc, _FakeJob(), target_ip, fj.answer['confirm'], 0, '')
                return tv, dl_called
            finally:
                await tv.close()

        # Open daemon skipping AUTH -> unauthorized, no download.
        _, dl = await run_case({'skip_auth': True}, 'unauthorized')
        self.assertEqual(dl, [])
        # TV rejects AUTH(3) -> unauthorized, no download.
        _, dl = await run_case({'reject_auth': True}, 'unauthorized')
        self.assertEqual(dl, [])
        # Corrupted magic / checksum -> invalid_reply.
        await run_case({'corrupt_magic': True}, 'invalid_reply')
        await run_case({'corrupt_checksum': True}, 'invalid_reply')
        # Non-TV phone -> invalid_target.
        await run_case({'props': {'ro.build.characteristics': 'default'}, 'features': set()}, 'invalid_target')
        # Android 7.1 is too old, Android 8 is not.
        await run_case({'props': {'ro.build.version.sdk': '25'}}, 'android_too_old')
        # Unsupported ABI -> unsupported_abi.
        await run_case({'props': {'ro.product.cpu.abilist': 'x86'}}, 'unsupported_abi')
        # Secondary user -> primary_user_required.
        await run_case({'current_user': '10'}, 'primary_user_required')
        # Already installed -> already_installed.
        await run_case({'existing_pkg': 'package:org.proxyworkbench.vpn'}, 'already_installed')
        # Unexpected pm output -> package_state_unavailable.
        await run_case({'existing_pkg': 'Error: package manager died'}, 'package_state_unavailable')
        # Bad signer cert -> signer_mismatch, zero bytes sent.
        tv_bad_cert, _ = await run_case({}, 'signer_mismatch', custom_cert='0' * 64)
        self.assertEqual(len(tv_bad_cert.received_apk), 0)
        # Missing required ABI lib -> invalid_apk, zero bytes sent.
        no_lib_apk, no_lib_cert = _build_signed_apk('arm64-v8a', include_lib=False)
        tv_no_lib, _ = await run_case({}, 'invalid_apk', custom_apk=no_lib_apk, custom_cert=no_lib_cert)
        self.assertEqual(len(tv_no_lib.received_apk), 0)
        # Tampered APK bytes -> apk_signature_failed, zero bytes sent.
        tampered = bytearray(apk)
        idx = apk.index(b'\x7fELFtest')
        tampered[idx] ^= 0xff
        tv_tampered, _ = await run_case({}, 'apk_signature_failed', custom_apk=bytes(tampered))
        self.assertEqual(len(tv_tampered.received_apk), 0)
        # Mid-stream Failure + CLSE -> android_install_refused.
        await run_case({'midstream_failure': 'Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]'},
                       'android_install_refused')
        # Post-install version mismatch -> installation_unconfirmed.
        await run_case({'post_install_pkg': 'package:org.proxyworkbench.vpn versionCode:1'},
                       'installation_unconfirmed')
        # TCP drop during step 1 -> device_offline; during step 3 -> installation_unconfirmed.
        await run_case({'drop_during_inspect': True}, 'device_offline')
        await run_case({'drop_during_install': True}, 'installation_unconfirmed')
        await run_case({'drop_before_install': True}, 'installation_unconfirmed')
        # Non-home / host / broadcast address -> not_a_home_address.
        await run_case({}, 'not_a_home_address', target_ip='8.8.8.8')
        await run_case({}, 'not_a_home_address', target_ip=PLACE['host'])
        await run_case({}, 'not_a_home_address', target_ip='192.168.1.255')
        # Home network changed mid-install -> address_changed.
        await run_case({}, 'address_changed', place_changes=True)

    async def test_auth_timeout_reports_unauthorized_and_download_timeout_reports_mirrors_failed(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        apk_name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')
        tv = _FakeTvServer(stall_auth=True)
        await tv.start()
        self.addAsyncCleanup(tv.close)
        real_timeout = asyncio.timeout

        def fast_auth_timeout(delay):
            return real_timeout(0.15 if delay == 75 else delay)

        with (patch.object(android_tv, '_place', return_value=PLACE),
              patch.object(android_tv, 'discover', return_value=[]),
              _patch_stream(tv.port),
              patch.object(android_tv.asyncio, 'timeout', fast_auth_timeout)):
            svc = _FakeService()
            fj = _FakeJob()
            await android_tv.find(svc, fj, True)
            with self.assertRaisesRegex(UnblockError, '^unauthorized$'):
                await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 0, '')

        # Download timeout -> mirrors_failed.
        tv2 = _FakeTvServer()
        await tv2.start()
        self.addAsyncCleanup(tv2.close)

        def fast_dl_timeout(delay):
            return real_timeout(0.1 if delay == 120 else delay)

        with (patch.object(android_tv, '_place', return_value=PLACE),
              patch.object(android_tv, 'discover', return_value=[]),
              _patch_stream(tv2.port),
              patch.object(android_tv.asyncio, 'timeout', fast_dl_timeout),
              patch.object(cable_install, 'ANDROID_CERT_SHA256', cert_sha),
              patch.object(handoff, 'download', _fake_download_fn(apk, cert_sha, apk_name, delay=5.0))):
            svc = _FakeService()
            fj = _FakeJob()
            await android_tv.find(svc, fj, True)
            with self.assertRaisesRegex(UnblockError, '^mirrors_failed$'):
                await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 0, '')

    async def test_public_network_and_job_cancellation(self):
        svc = _FakeService()
        with patch.object(android_tv, '_place', side_effect=UnblockError('public_network', 'open_wifi')):
            with self.assertRaisesRegex(UnblockError, '^public_network$'):
                await android_tv.find(svc, _FakeJob(), True)

        approved = asyncio.Event()
        tv = _FakeTvServer(approved=approved)
        await tv.start()
        self.addAsyncCleanup(tv.close)
        with (patch.object(android_tv, '_place', return_value=PLACE),
              patch.object(android_tv, 'discover', return_value=[]),
              _patch_stream(tv.port)):
            fj = _FakeJob()
            await android_tv.find(svc, fj, True)
            task = asyncio.create_task(android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 0, ''))
            await asyncio.wait_for(tv.auth_received.wait(), 5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            await asyncio.wait_for(tv.connection_closed.wait(), 5)

    async def test_end_to_end_through_unblock_service_jobs(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        apk_name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')
        approved = asyncio.Event()
        tv = _FakeTvServer(approved=approved)
        await tv.start()
        self.addAsyncCleanup(tv.close)

        with tempfile.TemporaryDirectory() as folder:
            svc = unblock_service.Service(Path(folder))
            self.addCleanup(svc.close)
            with (patch.object(android_tv, '_place', return_value=PLACE),
                  patch.object(android_tv, 'discover', return_value=[
                      {'address': TV_IP, 'name': 'Test TV', 'port': 5555, 'pairing': False}
                  ]),
                  _patch_stream(tv.port),
                  patch.object(cable_install, 'ANDROID_CERT_SHA256', cert_sha),
                  patch.object(handoff, 'download', _fake_download_fn(apk, cert_sha, apk_name))):
                from proxy_workbench.unblock.service import jobs as jobs_mod
                action, fields = jobs_mod.read({'action': 'tvinstall.find', 'consent': True})
                found = await asyncio.to_thread(jobs_mod.perform, svc, action, fields)
                self.assertEqual(found['devices'][0]['address'], TV_IP)
                token = found['confirm']

                action, fields = jobs_mod.read({'action': 'tvinstall.install', 'address': TV_IP, 'confirm': token})
                started = await asyncio.to_thread(jobs_mod.perform, svc, action, fields)
                row = svc.jobs.get(started['job'])
                await asyncio.wait_for(tv.auth_received.wait(), 5)
                approved.set()
                self.assertTrue(await asyncio.to_thread(svc.jobs.wait, row, 10))
                self.assertEqual(row.state, 'done')
                self.assertEqual(row.result, {'installed': True, 'version': branding.PRODUCT_VERSION})
                self.assertEqual(bytes(tv.received_apk), apk)


class WirelessPairingTests(unittest.IsolatedAsyncioTestCase):
    def _write_fake_adb(self, folder: Path, state: dict) -> Path:
        import json
        state_file = folder / 'state.json'
        state_file.write_text(json.dumps(state), encoding='utf-8')
        script = folder / 'fake_adb.py'
        script.write_text(_FAKE_PAIRING_ADB, encoding='utf-8')
        return script

    def setUp(self):
        # Launch the same real child without a POSIX shell or a detached cmd.exe wrapper.
        spawn = asyncio.create_subprocess_exec

        async def fake_adb(script, *args, **kwargs):
            return await spawn(sys.executable, script, str(Path(script).with_name('state.json')), *args, **kwargs)

        self.enterContext(patch.object(asyncio, 'create_subprocess_exec', fake_adb))

    async def test_wireless_pairing_happy_path_and_cleanup(self):
        apk, cert_sha = _build_signed_apk('arm64-v8a')
        apk_name = cable_install.apk_name(branding.PRODUCT_VERSION, 'arm64-v8a')
        expected_ver = cable_install.version_code(branding.PRODUCT_VERSION)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            log_file = folder / 'adb.log'
            apk_out = folder / 'installed.apk'
            adb_bin = self._write_fake_adb(folder, {
                'log': str(log_file),
                'apk_out': str(apk_out),
                'serial': f'{TV_IP}:39999',
                'post_pkg': f'package:{cable_install.PACKAGE_ID} versionCode:{expected_ver}',
            })
            svc = _FakeService()
            with (patch.object(android_tv, '_place', return_value=PLACE),
                  patch.object(android_tv, 'discover', return_value=[
                      {'address': TV_IP, 'name': 'Google TV', 'port': 39999, 'pairing': True}
                  ]),
                  patch.object(cable_install, 'find_adb', return_value=adb_bin),
                  patch.object(cable_install, 'ANDROID_CERT_SHA256', cert_sha),
                  patch.object(handoff, 'download', _fake_download_fn(apk, cert_sha, apk_name))):
                fj = _FakeJob()
                await android_tv.find(svc, fj, True)
                result = await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 41234, '654321')
            self.assertEqual(result, {'installed': True, 'version': branding.PRODUCT_VERSION})
            self.assertEqual(apk_out.read_bytes(), apk)
            log_text = log_file.read_text(encoding='utf-8')
            self.assertIn('"code": "654321"', log_text)
            self.assertIn(f'"addr": "{TV_IP}:41234"', log_text)
            # Pairing code must never appear on argv.
            self.assertNotIn('"args": ["654321"', log_text)

    async def test_wireless_pairing_error_cases(self):
        expected_ver = cable_install.version_code(branding.PRODUCT_VERSION)
        device = {'address': TV_IP, 'name': 'Google TV', 'port': 39999, 'pairing': True}

        # no_adb.
        svc = _FakeService()
        with (patch.object(android_tv, '_place', return_value=PLACE),
              patch.object(android_tv, 'discover', return_value=[device]),
              patch.object(cable_install, 'find_adb', return_value=None)):
            fj = _FakeJob()
            await android_tv.find(svc, fj, True)
            with self.assertRaisesRegex(UnblockError, '^no_adb$'):
                await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 41234, '123456')

        # invalid_pin (bad code or pair_port == connect port).
        for port, code in ((39999, '123456'), (41234, '12ab56'), (80, '123456')):
            fj = _FakeJob()
            with (patch.object(android_tv, '_place', return_value=PLACE),
                  patch.object(android_tv, 'discover', return_value=[device])):
                await android_tv.find(svc, fj, True)
                with self.assertRaisesRegex(UnblockError, '^invalid_pin$'):
                    await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], port, code)

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            # Old adb version (< 41) -> unsupported_adb.
            adb_old = self._write_fake_adb(folder, {
                'log': str(folder / 'old.log'), 'apk_out': str(folder / 'old.apk'),
                'serial': f'{TV_IP}:39999', 'version': '0028',
                'post_pkg': f'package:{cable_install.PACKAGE_ID} versionCode:{expected_ver}',
            })
            with (patch.object(android_tv, '_place', return_value=PLACE),
                  patch.object(android_tv, 'discover', return_value=[device]),
                  patch.object(cable_install, 'find_adb', return_value=adb_old)):
                fj = _FakeJob()
                await android_tv.find(svc, fj, True)
                with self.assertRaisesRegex(UnblockError, '^unsupported_adb$'):
                    await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 41234, '123456')

            # Exiting non-zero -> unsupported_adb.
            adb_exit = self._write_fake_adb(folder, {
                'log': str(folder / 'exit.log'), 'apk_out': str(folder / 'exit.apk'),
                'serial': f'{TV_IP}:39999', 'exit_code': 1,
                'post_pkg': f'package:{cable_install.PACKAGE_ID} versionCode:{expected_ver}',
            })
            with (patch.object(android_tv, '_place', return_value=PLACE),
                  patch.object(android_tv, 'discover', return_value=[device]),
                  patch.object(cable_install, 'find_adb', return_value=adb_exit)):
                fj = _FakeJob()
                await android_tv.find(svc, fj, True)
                with self.assertRaisesRegex(UnblockError, '^unsupported_adb$'):
                    await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 41234, '123456')

            # Pair failed -> unauthorized.
            adb_refuse = self._write_fake_adb(folder, {
                'log': str(folder / 'ref.log'), 'apk_out': str(folder / 'ref.apk'),
                'serial': f'{TV_IP}:39999', 'pair_ok': False,
                'post_pkg': f'package:{cable_install.PACKAGE_ID} versionCode:{expected_ver}',
            })
            with (patch.object(android_tv, '_place', return_value=PLACE),
                  patch.object(android_tv, 'discover', return_value=[device]),
                  patch.object(cable_install, 'find_adb', return_value=adb_refuse)):
                fj = _FakeJob()
                await android_tv.find(svc, fj, True)
                with self.assertRaisesRegex(UnblockError, '^unauthorized$'):
                    await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 41234, '123456')

            # GUID mismatch -> device_changed.
            adb_guid = self._write_fake_adb(folder, {
                'log': str(folder / 'guid.log'), 'apk_out': str(folder / 'guid.apk'),
                'serial': f'{TV_IP}:39999', 'pair_guid': 'guid-a', 'device_guid': 'guid-b',
                'post_pkg': f'package:{cable_install.PACKAGE_ID} versionCode:{expected_ver}',
            })
            with (patch.object(android_tv, '_place', return_value=PLACE),
                  patch.object(android_tv, 'discover', return_value=[device]),
                  patch.object(cable_install, 'find_adb', return_value=adb_guid)):
                fj = _FakeJob()
                await android_tv.find(svc, fj, True)
                with self.assertRaisesRegex(UnblockError, '^device_changed$'):
                    await android_tv.install(svc, _FakeJob(), TV_IP, fj.answer['confirm'], 41234, '123456')


class UiAndDocsContractTests(unittest.TestCase):
    def test_tvinstall_keys_exist_in_en_and_ru(self):
        html = (ROOT / 'frontend/index/unblock.html').read_text(encoding='utf-8')
        js = (ROOT / 'proxy_workbench/ui/home-devices.js').read_text(encoding='utf-8')
        en = (ROOT / 'frontend/app/en.mjs').read_text(encoding='utf-8')
        ru = (ROOT / 'frontend/app/ru.mjs').read_text(encoding='utf-8')

        html_keys = set(re.findall(r'data-i18n="workspace\.unblock\.(tvinstall\.[a-z]+)"', html))
        js_keys = set(re.findall(r"say\('([a-z]+)'\)", js))
        js_keys |= {f'tvinstall.{k}' for k in js_keys}
        js_keys = {k for k in js_keys if k.startswith('tvinstall.')}
        failures_block = re.search(r'const failures = \{(.*?)\};', js, re.S)[1]
        js_keys |= {f'tvinstall.{k}' for k in re.findall(r": '([a-z]+)'", failures_block)}
        js_keys |= {'tvinstall.checking', 'tvinstall.sending', 'tvinstall.looking', 'tvinstall.pairing',
                    'tvinstall.allow', 'tvinstall.found', 'tvinstall.empty', 'tvinstall.done',
                    'tvinstall.unknown', 'tvinstall.failed', 'tvinstall.manual'}
        all_keys = html_keys | js_keys
        self.assertGreaterEqual(len(all_keys), 30)
        for key in sorted(all_keys):
            self.assertIn(f"'workspace.unblock.{key}':", en, f'missing in en: {key}')
            self.assertIn(f"'workspace.unblock.{key}':", ru, f'missing in ru: {key}')

    def test_android_tv_guides_en_and_ru(self):
        for rel, markers in (
            ('docs/start/android-tv.md', ('entrance: open', 'order: 20', 'Find a TV', 'approve', 'turn debugging off', 'SHA-256')),
            ('docs/start/android-tv.ru.md', ('entrance: open', 'order: 20', 'Найти телевизор', 'подтвердите', 'выключите отладку', 'SHA-256')),
        ):
            text = (ROOT / rel).read_text(encoding='utf-8')
            self.assertNotIn('\u2014', text, f'em dash in {rel}')
            self.assertNotIn('!', text, f'exclamation in {rel}')
            for marker in markers:
                self.assertIn(marker, text, f'missing {marker!r} in {rel}')
        self.assertIn('Ask an AI or write to the project', (ROOT / 'docs/start/android-tv.md').read_text(encoding='utf-8'))
        self.assertIn('Спросите ИИ или напишите проекту', (ROOT / 'docs/start/android-tv.ru.md').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
