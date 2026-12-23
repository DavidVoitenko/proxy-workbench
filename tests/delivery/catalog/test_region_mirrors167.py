"""Approved regional roots through the real CLI and disposable loopback TLS."""
import hashlib
from http.server import ThreadingHTTPServer
import json
import socket
import ssl
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import mirrors
from proxy_workbench.sites.regions import presets
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites.regions import test_region_delivery168 as delivery


HOST = 'files.team.example'
OWNER = f'https://{HOST}/public'
COMMIT = 'a3' * 20
TREE = 'github:Team-A/Regions@' + COMMIT
RAW = 'raw.githubusercontent.com'
OBJECT = '/proxy-workbench/assets/v1/region-presets.json'


class RegionMirrors(unittest.TestCase):
    def setUp(self):
        fx = self.fx = delivery.RegionDeliveryTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        self.addCleanup(fx.http.assert_not_called)
        self.cli = fx.cli

    def serve(self, host, *answers):
        issuer = tls.issue('Test regional operator')
        leaf = tls._leaf_cert(issuer, host)
        cert = self.fx.root / 'test.pem'
        cert.write_bytes(tls.pem(leaf) + tls.private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert)
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), tls._EchoHandler))
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.lock, server.answers, server.requests = threading.Lock(), list(answers), []
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        trust = ssl.create_default_context(cadata=tls.pem(issuer).decode())
        self.enterContext(patch.object(ssl, 'create_default_context', return_value=trust))
        # Substitute only the endpoint. Keep certificate and hostname verification on.
        self.lookup = self.enterContext(patch.object(mirrors, '_address', return_value='127.0.0.1'))
        connect = socket.socket.connect

        def local(sock, address):
            self.assertEqual(address, ('127.0.0.1', 443))
            return connect(sock, server.server_address)

        self.enterContext(patch.object(socket.socket, 'connect', local))
        return server.requests

    def test_owner_preview_bound_install_and_rollback_over_tls(self):
        raw = self.fx.release(8)
        requests = self.serve(HOST, (200, raw), (200, raw), (200, self.fx.release(9)),
                              (200, raw), (200, self.fx.release(7)))
        args = ['--mirror', OWNER, '--allow-download', '--country', 'DE']
        self.cli(*args, '--country', 'NL', '--confirm', error='no_matching_release')
        review, = self.cli(*args, '--preview')
        self.assertEqual(review['release_sha256'], hashlib.sha256(raw).hexdigest())
        install = [*args, '--confirm', '--sha256', review['release_sha256']]
        self.cli(*install, error='release_digest_mismatch')
        self.assertFalse(self.fx.data.exists())
        self.assertEqual(self.cli(*install)[0]['status'], 'installed')
        self.cli(*args, '--confirm', error='revision_not_newer')
        self.assertEqual(presets.show(self.fx.data, 'DE', self.fx.key)['revision'], 8)
        headers = {'Host': HOST, 'Accept-Encoding': 'identity', 'User-Agent': 'ProxyWorkbench'}
        self.assertEqual(requests, [('/public' + OBJECT, headers)] * 5)

    def test_pinned_github_watch_retries_and_checks_each_response_locally(self):
        raw = self.fx.release(8)
        requests = self.serve(RAW, (503, b''), (200, raw), (200, raw), (200, self.fx.release(7)))
        with patch.object(presets, 'threading') as threads:
            event = threads.Event.return_value
            event.is_set.side_effect = [False] * 4 + [True]
            rows = self.cli('--mirror', TREE, '--allow-download', '--country', 'DE', '--confirm', '--watch', '1')
        self.assertEqual(rows[0], {'error': 'download_failed'})
        self.assertEqual([row['status'] for row in rows[1:3]], ['installed', 'unchanged'])
        self.assertEqual(rows[3], {'error': 'revision_not_newer'})
        self.assertEqual(self.lookup.call_count, 4)
        headers = {'Host': RAW, 'Accept-Encoding': 'identity', 'User-Agent': 'ProxyWorkbench'}
        self.assertEqual(requests, [('/Team-A/Regions/' + COMMIT + OBJECT, headers)] * 4)

    def test_all_approvals_checked_before_dns(self):
        with patch.object(socket, 'getaddrinfo', side_effect=AssertionError):
            self.cli('--mirror', OWNER, '--preview', error='download_confirmation_required')
            self.cli('--mirror', TREE, '--allow-download', error='confirmation_required')
            for bad in ([OWNER], [TREE, TREE.lower()], [TREE, 's3:backup', 'gcs:more'],
                        ['gcs:backup', 'https://storage.googleapis.com/backup'],
                        ['github:team/files@main'], [TREE[:-1]], ['https://' + RAW + '/team/files/main'],
                        ['http://files.team.example/public'], [OWNER + '?token=PRIVATE'], [OWNER + '/../path'],
                        ['https://127.0.0.1/public'], ['tun+' + OWNER], ['jsdelivr:' + TREE[7:]]):
                with self.subTest(bad=bad):
                    rest = [arg for item in bad for arg in ('--mirror', item)]
                    self.cli('--mirror', OWNER, *rest, '--allow-download', '--confirm', error='invalid_mirrors')
        self.assertFalse(self.fx.data.exists())

    def test_mixed_plan_checks_bucket_dns_and_uses_only_listed_roots(self):
        args = ['--mirror', 's3:backup', '--mirror', TREE, '--mirror', OWNER, '--allow-download', '--preview']
        rows = [(socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', ('::1', 443, 0, 0))]
        with (patch.object(socket, 'getaddrinfo', return_value=rows) as dns,
              patch.object(socket.socket, 'connect') as dial):
            self.cli(*args, error='download_refused')
            dns.assert_called_once_with('s3.amazonaws.com.', 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
            dial.assert_not_called()
        replies = [delivery.Response(status=503), delivery.Response(status=404), delivery.Response(self.fx.release(8))]
        with patch.object(mirrors, '_https', side_effect=replies) as request:
            self.assertEqual(self.cli(*args)[0]['revision'], 8)
        self.assertEqual([c.args[:2] for c in request.call_args_list], [
            ('s3.amazonaws.com', '/backup' + OBJECT), (RAW, '/Team-A/Regions/' + COMMIT + OBJECT),
            (HOST, '/public' + OBJECT)])

    def test_certificate_failure_is_terminal(self):
        requests = self.serve('wrong.team.example')
        self.cli('--mirror', OWNER, '--mirror', TREE, '--allow-download', '--confirm', error='download_refused')
        self.lookup.assert_called_once_with(HOST)
        self.assertFalse(requests)

    def test_invalid_content_stops_before_backup_and_preserves_signed_schema(self):
        raw = self.fx.release(8)
        countries = json.loads(raw)['countries']
        countries['DE']['asset_mirrors'] = [OWNER]
        for reply, error in (
                (delivery.Response(status=302, Location=OWNER), 'download_refused'),
                (delivery.Response(raw.ljust(262145)), 'asset_mismatch'),
                (delivery.Response(raw.replace(b'"rate": 8', b'"rate": 9')), 'invalid_signature'),
                (delivery.Response(self.fx.release(8, countries=countries)), 'invalid_asset_mirrors')):
            with self.subTest(error=error), patch.object(mirrors, '_https', return_value=reply) as request:
                self.cli('--mirror', TREE, '--mirror', OWNER, '--allow-download', '--confirm', error=error)
                request.assert_called_once()
                self.assertFalse(self.fx.data.exists())
