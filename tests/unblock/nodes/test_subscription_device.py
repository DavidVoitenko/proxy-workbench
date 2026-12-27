"""Random per-subscription device IDs over loopback TLS and CONNECT proxy only."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import socket
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid

from proxy_workbench.unblock.nodes import subscription_device as dev
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.store import Store
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.support.offline_guard import offline_network


NODE_LINE = 'socks5://node.example.test:1080#TestNode\n'


class _LoopbackProxy:
    """Minimal HTTP CONNECT tunnel forwarding strictly to one loopback HTTPS target."""

    def __init__(self, target_port):
        self.target_port = target_port
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(16)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        self._threads = []
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        while not self._stop.is_set():
            try:
                client, _ = self.sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            worker = threading.Thread(target=self._handle, args=(client,), daemon=True)
            self._threads.append(worker)
            worker.start()

    def _handle(self, client):
        upstream = None
        try:
            client.settimeout(5)
            buf = b''
            while b'\r\n\r\n' not in buf and len(buf) < 8192:
                chunk = client.recv(4096)
                if not chunk:
                    return
                buf += chunk
            first = buf.split(b'\r\n', 1)[0]
            if not first.startswith(b'CONNECT '):
                client.sendall(b'HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\n\r\n')
                return
            upstream = socket.create_connection(('127.0.0.1', self.target_port), timeout=5)
            upstream.settimeout(5)
            client.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            rest = buf.split(b'\r\n\r\n', 1)[1]
            if rest:
                upstream.sendall(rest)

            def pipe(src, dst):
                try:
                    while True:
                        data = src.recv(8192)
                        if not data:
                            break
                        dst.sendall(data)
                except OSError:
                    pass
                finally:
                    try:
                        dst.shutdown(socket.SHUT_WR)
                    except OSError:
                        pass

            t1 = threading.Thread(target=pipe, args=(client, upstream), daemon=True)
            t2 = threading.Thread(target=pipe, args=(upstream, client), daemon=True)
            t1.start()
            t2.start()
            t1.join(5)
            t2.join(5)
        except OSError:
            pass
        finally:
            if upstream is not None:
                upstream.close()
            client.close()

    def close(self):
        self._stop.set()
        self.sock.close()
        self._thread.join(2)
        for worker in self._threads:
            worker.join(2)


class _LoopbackHTTPS:
    """Loopback TLS HTTP/1.1 server recording requests and invoking a handler."""

    def __init__(self, tls_context, handler):
        self.tls = tls_context
        self.handler = handler
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(16)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.requests = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads = []
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        while not self._stop.is_set():
            try:
                raw, _ = self.sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            worker = threading.Thread(target=self._handle, args=(raw,), daemon=True)
            self._threads.append(worker)
            worker.start()

    def _handle(self, raw):
        try:
            raw.settimeout(5)
            with self.tls.wrap_socket(raw, server_side=True) as conn:
                conn.settimeout(5)
                buf = b''
                while b'\r\n\r\n' not in buf and len(buf) < 16384:
                    chunk = conn.recv(4096)
                    if not chunk:
                        return
                    buf += chunk
                head = buf.split(b'\r\n\r\n', 1)[0].decode('latin-1')
                lines = head.split('\r\n')
                _, path, _ = lines[0].split(' ', 2)
                headers = {}
                for line in lines[1:]:
                    name, _, value = line.partition(':')
                    headers[name.strip().lower()] = value.strip()
                with self._lock:
                    self.requests.append((path, headers))
                status, resp_headers, body = self.handler(path, headers)
                out = [f'HTTP/1.1 {status} Status']
                for key, value in resp_headers.items():
                    out.append(f'{key}: {value}')
                out.append(f'Content-Length: {len(body)}')
                out.append('Connection: close')
                conn.sendall(('\r\n'.join(out) + '\r\n\r\n').encode('latin-1') + body)
        except OSError:
            pass
        finally:
            raw.close()

    def close(self):
        self._stop.set()
        self.sock.close()
        self._thread.join(2)
        for worker in self._threads:
            worker.join(2)


class RequestedTests(unittest.TestCase):
    def test_header_detection_all_names_and_mixed_case(self):
        for name in ('x-hwid', 'x-device-id', 'x-hardware-id', 'hwid', 'device-id'):
            self.assertEqual(dev.requested({name.upper() + '-Required': 'True'}), name)
            self.assertEqual(dev.requested({name.title(): 'missing'}), name)
        self.assertEqual(dev.requested({'X-HWID-Error': 'missing_hwid'}), 'x-hwid')
        self.assertEqual(dev.requested({'X-Custom-Required': 'true'}), None)
        self.assertEqual(dev.requested({'X-HWID-Required': 'true'}, after_sent=True), None)
        self.assertEqual(dev.requested({'X-HWID': 'missing'}, after_sent=True), 'x-hwid')
        self.assertEqual(dev.requested({'X-HWID-Error': 'hwid_required'}, after_sent=True), 'x-hwid')

    def test_body_detection_underscores_limits_and_urls(self):
        self.assertEqual(dev.requested({}, b'{"error": "x_hwid_required"}'), 'x-hwid')
        self.assertEqual(dev.requested({}, b'{"error": "device_id is required"}'), 'device-id')
        self.assertEqual(dev.requested({}, b'Missing X-Device-Id header'), 'x-device-id')
        self.assertEqual(dev.requested({}, b'x-hardware-id header is missing'), 'x-hardware-id')
        self.assertEqual(dev.requested({}, b'provide hwid'), 'hwid')
        self.assertIsNone(dev.requested({}, b'x-hwid required ' + b'a' * 4096))
        self.assertIsNone(dev.requested({}, b'missing x-hwid https://example.test/doc'))
        self.assertIsNone(dev.requested({}, b'missing x-made-up header'))


class DeviceFlowTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.data = Path(self.temp).resolve()
        self.store = Store(self.data)
        self.devices = dev.Devices(self.store)

        root = issue('SubDevice CA')
        self.host = 'sub.example.test'
        leaf = _leaf_cert(root, self.host)
        cert_file = self.data / 'cert.pem'
        key_file = self.data / 'key.pem'
        cert_file.write_bytes(pem(leaf))
        key_file.write_bytes(private_key(leaf))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert_file, key_file)
        self.verify = ssl.create_default_context(cadata=pem(root).decode())

        self.responses = {}
        self.server = _LoopbackHTTPS(tls, self._respond)
        self.addCleanup(self.server.close)
        self.proxy = _LoopbackProxy(self.server.port)
        self.addCleanup(self.proxy.close)

    def _respond(self, path, headers):
        return self.responses[path](headers)

    def _url(self, path):
        return f'https://{self.host}:{self.server.port}{path}'

    def _refresh(self, ident, confirm):
        return asyncio.run(self.devices.refresh(
            ident,
            connected_port=lambda: self.proxy.port,
            confirm=confirm,
            allow_private=True,
            verify=self.verify,
        ))

    def test_decline_sends_no_header_saves_nothing_and_keeps_nodes(self):
        url = self._url('/sub-decline')
        ident = self.store.add_subscription(url)
        self.responses['/sub-decline'] = lambda h: (200, {}, NODE_LINE.encode())
        first = self._refresh(ident, lambda host, header: False)
        self.assertEqual(first.state, 'updated')
        self.assertEqual(first.total, 1)

        self.responses['/sub-decline'] = lambda h: (403, {'X-HWID-Required': 'true'}, b'need hwid')
        prompts = []
        second = self._refresh(ident, lambda host, header: (prompts.append((host, header)), False)[1])
        self.assertEqual(second.code, 'subscription_device_required')
        self.assertEqual(prompts, [(self.host, 'x-hwid')])
        self.assertFalse(self.devices.path.exists())
        self.assertEqual(self.devices.state(ident), dict(saved=False, header=None))
        self.assertNotIn('x-hwid', self.server.requests[-1][1])
        self.assertEqual(len(self.store.nodes(subscription=ident)), 1)

    def test_consent_saves_private_random_id_and_allows_static_required_on_200(self):
        url = self._url('/sub-ok')
        ident = self.store.add_subscription(url)

        def handler(headers):
            if 'x-hwid' not in headers:
                return 403, {'X-HWID-Required': 'true'}, b'{"error": "x_hwid_required"}'
            # Provider keeps sending static x-hwid-required: true even on 200.
            return 200, {'X-HWID-Required': 'true'}, NODE_LINE.encode()

        self.responses['/sub-ok'] = handler
        result = self._refresh(ident, lambda host, header: header == 'x-hwid')
        self.assertEqual(result.state, 'updated')
        self.assertEqual(result.total, 1)
        if os.name == 'nt':
            from proxy_workbench.base.storage.private_windows import _Windows
            with ExitStack() as stack:
                _Windows(self.devices.path).file(stack, self.devices.path, create=False)
        else:
            self.assertEqual(self.devices.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.devices.state(ident), dict(saved=True, header='x-hwid'))

        self.assertNotIn('x-hwid', self.server.requests[0][1])
        sent_id = self.server.requests[1][1]['x-hwid']
        self.assertRegex(sent_id, r'^[a-f0-9]{32}$')
        self.assertNotIn(f'{uuid.getnode():x}', sent_id)
        self.assertNotIn(socket.gethostname(), sent_id)

        nodes_json = self.store.path.read_text(encoding='utf-8')
        self.assertNotIn(sent_id, nodes_json)
        self.assertNotIn(sent_id, json.dumps(self.store.public()))
        self.assertNotIn(sent_id.encode(), self.store.export('links').data)

    def test_distinct_ids_per_subscription_rotate_and_forget(self):
        u1, u2 = self._url('/sub-1'), self._url('/sub-2')
        id1 = self.store.add_subscription(u1)
        id2 = self.store.add_subscription(u2)
        for path, hdr in (('/sub-1', 'x-hwid'), ('/sub-2', 'x-device-id')):
            self.responses[path] = (lambda name: lambda h: (
                (200, {}, NODE_LINE.encode()) if name in h else (401, {name + '-required': '1'}, b'')))(hdr)

        with self.assertRaisesRegex(UnblockError, 'subscription_device_required'):
            self.devices.rotate(id1)
        self.devices.forget(id1)
        self.assertFalse(self.devices.path.exists())

        self.assertEqual(self._refresh(id1, lambda h, hdr: True).state, 'updated')
        self.assertEqual(self._refresh(id2, lambda h, hdr: True).state, 'updated')
        val1 = self.server.requests[1][1]['x-hwid']
        val2 = self.server.requests[3][1]['x-device-id']
        self.assertNotEqual(val1, val2)
        self.assertNotIn('x-device-id', self.server.requests[1][1])
        self.assertNotIn('x-hwid', self.server.requests[3][1])

        self.devices.rotate(id1)
        self.assertEqual(self._refresh(id1, lambda h, hdr: False).state, 'unchanged')
        val1_new = self.server.requests[4][1]['x-hwid']
        self.assertRegex(val1_new, r'^[a-f0-9]{32}$')
        self.assertNotEqual(val1_new, val1)

        self.devices.forget(id1)
        self.assertEqual(self.devices.state(id1), dict(saved=False, header=None))
        prompts = []
        res = self._refresh(id1, lambda h, hdr: (prompts.append(hdr), False)[1])
        self.assertEqual(res.code, 'subscription_device_required')
        self.assertEqual(prompts, ['x-hwid'])
        self.assertNotIn('x-hwid', self.server.requests[5][1])

    def test_redirect_refused_without_leaking_device_id(self):
        url = self._url('/sub-redir')
        ident = self.store.add_subscription(url)
        self.responses['/sub-redir'] = lambda h: (
            (302, {'Location': '/other'}, b'') if 'x-hwid' in h else (403, {'x-hwid-required': 'true'}, b''))
        self.responses['/other'] = lambda h: (200, {}, NODE_LINE.encode())
        result = self._refresh(ident, lambda h, hdr: True)
        self.assertEqual(result.code, 'source_redirects')
        self.assertFalse(any(path == '/other' for path, _ in self.server.requests))

    def test_large_403_body_remains_source_forbidden(self):
        url = self._url('/sub-large-403')
        ident = self.store.add_subscription(url)
        self.responses['/sub-large-403'] = lambda h: (403, {}, b'denied ' * 1000)
        result = self._refresh(ident, lambda h, hdr: True)
        self.assertEqual(result.code, 'source_forbidden')

    def test_port_refuses_disconnected_and_unsafe_modes(self):
        for session in (
            dict(phase='blocked', stopping=False, way='key', mode='all', port=1080),
            dict(phase='connected', stopping=True, way='key', mode='all', port=1080),
            dict(phase='connected', stopping=False, way='key', mode='blocked', port=1080),
            dict(phase='connected', stopping=False, way='without_server', mode='all', port=1080),
        ):
            with patch('proxy_workbench.unblock.service.service.ask',
                       return_value=dict(ok=True, session=session)), \
                    self.assertRaisesRegex(UnblockError, 'disconnected'):
                dev._port(self.store.folder)
        with self.assertRaisesRegex(UnblockError, 'disconnected'):
            dev._Download(0, 'https://example.test/sub', None)

    def test_corrupted_storage_and_pruning_removed_subscriptions(self):
        id1 = self.store.add_subscription(self._url('/s1'))
        id2 = self.store.add_subscription(self._url('/s2'))
        self.devices._save(id1, self.store.secret_url(id1), 'allow', 'x-hwid')
        self.devices._save(id2, self.store.secret_url(id2), 'allow', 'x-device-id')
        self.assertEqual(len(self.devices._load()), 2)
        self.store.remove(id1)
        self.devices.rotate(id2)
        self.assertEqual(len(self.devices._load()), 1)

        self.devices.path.write_text('{"bad": [1, 2, 3]}', encoding='utf-8')
        with self.assertRaisesRegex(UnblockError, 'storage_failed'):
            self.devices._load()

    def test_cli_main_actions_without_leaking_secrets(self):
        url = self._url('/cli-sub')
        ident = self.store.add_subscription(url)
        self.responses['/cli-sub'] = lambda h: (
            (200, {}, NODE_LINE.encode()) if 'x-hwid' in h else (403, {'x-hwid-required': 'true'}, b''))

        out, err = io.StringIO(), io.StringIO()
        with patch.object(dev, '_port', return_value=self.proxy.port), \
                patch.object(dev, '_confirm', return_value=True), \
                patch.object(dev._Download, '__init__',
                             lambda me, p, u, a, **kw: dev.public_nodes._Fetcher.__init__(
                                 me, f'http://127.0.0.1:{p}', True, dev.public_nodes.MAX_BYTES,
                                 dev.public_nodes.FETCH_TIMEOUT, self.verify, dev.public_nodes.USER_AGENT)
                             or setattr(me, 'url', u) or setattr(me, 'accepted', a) or setattr(me, 'wanted', None)), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(dev.main(['--data', str(self.data), 'refresh', ident]), 0)
            self.assertEqual(dev.main(['--data', str(self.data), 'rotate', ident]), 0)
            self.assertEqual(dev.main(['--data', str(self.data), 'forget', ident]), 0)
        combined = out.getvalue() + err.getvalue()
        sent_id = self.server.requests[1][1]['x-hwid']
        self.assertNotIn(sent_id, combined)
        self.assertNotIn('/cli-sub', combined)
        self.assertEqual(self.devices.state(ident), dict(saved=False, header=None))
