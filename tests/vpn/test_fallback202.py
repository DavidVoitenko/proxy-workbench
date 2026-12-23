"""Public Desktop fetch over two loopback HTTPS origins with deliberately interrupted bodies."""
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import ssl
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import distribution as dist
from tests.delivery import test_update_mirrors170 as fixtures
from tests.vpn.sharing.test_vpn_share_tls135 import _material


class Bucket(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        suite = self.server.suite
        fx = suite.fx
        name = self.path.rsplit('/', 1)[-1]
        span = self.headers.get('Range')
        suite.requests.append((self.server.provider, name, span))
        if name == 'updates.json':
            if self.server.provider == suite.unavailable_catalog:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Length', str(len(fx.catalog)))
            self.end_headers()
            self.wfile.write(fx.catalog)
            return
        mode = suite.actions.pop(0)
        data = fx.assets[name]
        start = int(span[6:-1]) if span and mode != 'full' else 0
        self.send_response(206 if start else 200)
        if start:
            first = start + (mode == 'wrong-offset')
            total = len(data) + (mode == 'wrong-size')
            self.send_header('Content-Range', f'bytes {first}-{len(data) - 1}/{total}')
        self.send_header('Content-Length', str(len(data) - start))
        self.end_headers()
        if mode in ('wrong-offset', 'wrong-size'):
            return
        body = data[start:]
        if isinstance(mode, int):
            body = body[:mode]  # Deliberately close before Content-Length.
        if mode == 'corrupt':
            body = bytes([body[0] ^ 1]) + body[1:]
        self.wfile.write(body)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class MirrorResume(unittest.TestCase):
    def setUp(self):
        real_response = dist._response
        self.fx = fx = fixtures.UpdateMirrors()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.transport.side_effect = real_response
        cert, key, client = _material(fx.home, '127.0.0.1')
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        ports = {}
        for provider, host in dist._BUCKET_HOSTS.items():
            server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Bucket))
            server.suite, server.provider = self, provider
            server.socket = tls.wrap_socket(server.socket, server_side=True)
            ports[host] = server.server_port
            worker = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            worker.start()
            self.addCleanup(worker.join)
            self.addCleanup(server.shutdown)

        def connect(host, timeout):
            return HTTPSConnection('127.0.0.1', ports[host], timeout=timeout, context=client)

        self.enterContext(patch.object(dist, 'HTTPSConnection', side_effect=connect))
        self.unavailable_catalog = None
        self.actions, self.requests = [], []
        self.large()

    def large(self):
        fx = self.fx
        self.raw = bytes(range(251)) * 12000 + fx.assets[fx.name]
        fx.assets[fx.name] = self.raw
        fx.fields['entries'][fx.name].update(size=len(self.raw), sha256=fixtures.digest(self.raw))
        fx.sign()

    def fetch(self, *actions):
        self.actions = list(actions)
        self.requests.clear()
        report = self.fx.fetch()
        self.assertEqual(self.actions, [])
        self.assertEqual(self.requests[0], ('gcs', 'updates.json', None))
        return report['code']

    def partial(self):
        files = list(self.fx.cache.glob('.pwb-*.part'))
        self.assertEqual(len(files), 1)
        return files[0]

    def test_both_origins_break_then_restart_and_finish_on_backup(self):
        fx = self.fx
        self.assertEqual(self.fetch('ok'), 'update_fetched')
        old = fx.target / fx.name
        original = old.read_bytes()
        fx.prepare(fixtures.release(1))
        self.large()
        self.assertEqual(self.fetch(1100003, 30011), 'download_failed')
        self.assertEqual(self.requests[1:], [('gcs', fx.name, None), ('s3', fx.name, 'bytes=1100003-')])
        self.assertFalse(fx.target.exists())
        part = self.partial()
        self.assertEqual(part.read_bytes(), self.raw[:1130014])
        self.assertEqual(old.read_bytes(), original)
        self.assertEqual(self.fetch(50003, 'ok'), 'update_fetched')
        self.assertEqual(self.requests[1:], [('gcs', fx.name, 'bytes=1130014-'), ('s3', fx.name, 'bytes=1180017-')])
        self.assertFalse(part.exists())
        self.assertEqual((fx.target / fx.name).read_bytes(), self.raw)
        self.assertEqual(old.read_bytes(), original)

    def test_crash_residue_is_never_used_as_a_catalog_and_sources_retry_per_object(self):
        fx = self.fx
        self.assertEqual(self.fetch(12000, 7000), 'download_failed')
        leftover = fx.cache / ('.pwb-kit-' + 'a' * 32)
        leftover.mkdir(mode=0o700)
        with os.fdopen(os.open(leftover / 'updates.json', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as out:
            out.write(b'truncated')
        self.unavailable_catalog = 'gcs'
        self.assertEqual(self.fetch('ok'), 'update_fetched')
        self.assertEqual(self.requests[1:], [('s3', 'updates.json', None), ('gcs', fx.name, 'bytes=19000-')])
        self.assertEqual((fx.target / 'updates.json').read_bytes(), fx.catalog)
        self.assertEqual((fx.target / fx.name).read_bytes(), self.raw)

    def test_ignored_range_restarts_without_concatenation(self):
        self.assertEqual(self.fetch(12345, 'full'), 'update_fetched')
        self.assertEqual(self.requests[-1], ('s3', self.fx.name, 'bytes=12345-'))
        self.assertEqual((self.fx.target / self.fx.name).read_bytes(), self.raw)

    def test_wrong_range_or_hash_never_reaches_a_release(self):
        for mode in ('wrong-offset', 'wrong-size', 'corrupt'):
            with self.subTest(mode=mode):
                self.assertEqual(self.fetch(65003, mode), 'artifact_mismatch')
                self.assertFalse(self.fx.target.exists())
                self.assertFalse(list(self.fx.cache.glob('*.part')))

    def test_restart_authenticates_again_and_binds_prefix_to_catalog(self):
        fx = self.fx
        self.assertEqual(self.fetch(20000, 30000), 'download_failed')
        part = self.partial()
        catalog = fx.catalog
        fx.catalog = json.dumps(dict(json.loads(catalog), signature='invalid')).encode()
        self.assertEqual(self.fetch(), 'invalid_publisher_signature')
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(part.read_bytes(), self.raw[:50000])
        fx.catalog = catalog + b'\n'
        self.assertEqual(self.fetch('ok'), 'update_fetched')
        self.assertEqual(self.requests[1], ('gcs', fx.name, None))

    def test_untrusted_partial_and_linked_file_cannot_be_published(self):
        self.assertEqual(self.fetch(50000, 4000), 'download_failed')
        part = self.partial()
        part.write_bytes(b'X' * 54000)
        self.assertEqual(self.fetch(), 'artifact_mismatch')
        self.assertEqual(self.requests, [('gcs', 'updates.json', None)])
        self.assertFalse(self.fx.target.exists())
        self.assertFalse(part.exists())
        owner = self.fx.home / 'keep'
        owner.write_bytes(b'owner file')
        os.link(owner, part)
        self.assertEqual(self.fx.fetch()['code'], 'unsafe_path')
        self.fx.transport.assert_not_called()
        self.assertEqual(owner.read_bytes(), b'owner file')
