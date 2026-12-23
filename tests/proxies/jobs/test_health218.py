"""Saved transfer sequences, including real TLS reads over isolated CONNECT relays."""
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import socket
import ssl
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import history as target_health_history
from tests.proxies.checks import test_proxymeter214 as saved
from tests.base.storage import test_target_health_peers as peers
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.own.test_echo203 import _Tunnel
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.support.workbench_support import add_candidate, store_profile


class _IPv6(ThreadingHTTPServer):
    address_family = socket.AF_INET6


class _Service(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        size = self.server.size if self.path == '/download' else 24
        self.server.requests.append((self.path, size))
        self.send_response(200)
        self.send_header('Content-Length', str(max(size, 24576) if self.path == '/download' else size))
        self.end_headers()
        self.wfile.write(b'x' * size)


class LiveTransfers(unittest.TestCase):
    def serve(self, server):
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = issue('Temporary transfer CA')
        ca = self.home / 'ca.pem'
        ca.write_bytes(pem(root))

        def identity(leaf):
            cert = self.home / 'server.pem'
            cert.write_bytes(private_key(leaf) + pem(leaf))
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert)
            return context

        # Only the test CA and loopback control destinations change. Both
        # HTTP clients, TLS verification, job writer and CLI run normally.
        self.enterContext(patch.object(proxytool, 'TLS', ssl.create_default_context(cafile=str(ca))))
        self.enterContext(patch('certifi.where', return_value=str(ca)))
        service = self.service = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Service))
        service.requests = []
        main = identity(issue('Loopback', root, is_ca=False))
        other = identity(_leaf_cert(root, 'localhost'))

        def select_certificate(sock, name, context):
            if name == 'localhost':
                sock.context = other

        main.sni_callback = select_certificate
        service.socket = main.wrap_socket(service.socket, server_side=True)
        self.serve(service)
        first = f'127.0.0.1:{service.server_port}'
        second = f'localhost:{service.server_port}'
        self.enterContext(patch.object(diagnostics, 'CONTROL_CHECKS', (
            diagnostics.ControlProbe('resolve', 'localhost', 'Loopback'),
            diagnostics.ControlProbe('connect', first, 'Loopback'))))
        self.workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.workbench.conn
        self.config = proxytool.validate_targets(
            [dict(url=f'https://{first}/download'), dict(url=f'https://{second}/other')],
            SimpleNamespace(attempts=2, timeout=4, max_bytes=32768))
        profile = store_profile(self.conn, 'transfer-test', self.config)
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, profile, 1, budgets={'workers': 1})
        self.relays = []
        for name in ('127.0.0.1', 'localhost', '[::1]'):
            cls = _IPv6 if name == '[::1]' else ThreadingHTTPServer
            try:
                relay = self.enterContext(cls((name.strip('[]'), 0), _Tunnel))
            except OSError:
                if cls == _IPv6:
                    self.skipTest('IPv6 loopback unavailable')
                raise
            relay.routes = {first: '127.0.0.1', second: '127.0.0.1'}
            relay.port = service.server_port
            self.relays.append(relay)
            self.serve(relay)
            add_candidate(self.conn, f'http://{name}:{relay.server_port}')
        self.conn.commit()

    def measure(self, size, *, split=False):
        self.service.size = size
        self.service.requests.clear()
        items = jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)
        job = self.workbench.jobs().submit('check', self.scope, items)
        result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['state'], 'succeeded', result)
        started = time.time()
        control = diagnostics.check_control(targets=self.config['targets']).to_dict()
        self.assertEqual(control['state'], 'ok', control)
        target_health_history.save_control(self.conn, self.config, self.scope.profile_id, 1,
                                           control, started, time.time())
        downloads = [size] * 5 + [16384 if split else size] * 2
        self.assertCountEqual(self.service.requests, [('/download', n) for n in downloads] + [('/other', 24)] * 6)
        before = list(self.conn.iterdump())
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(__main__.main(['service-evidence', '--data', str(self.home),
                                            '--batch', '--job-id', job.id]), 0)
        self.assertEqual(before, list(self.conn.iterdump()))
        self.assertEqual(len(self.service.requests), 13)
        self.assertNotIn('127.0.0.1', out.getvalue())
        return json.loads(out.getvalue())['service_review']

    def test_repeat(self):
        first = self.measure(16384)
        self.assertEqual(first['finding'], 'interrupted_transfer')
        self.assertEqual(first['sequence']['finding'], 'insufficient_control_times')
        result = self.measure(16384)
        self.assertEqual(result['sequence'], dict(finding='repeated_threshold', jobs=2, control_times=2,
                                                  start_offset_s=0, target=0, attempts=12, min_bytes=16384,
                                                  max_bytes=16384, tolerance_bytes=163, limit_bytes=32768))
        self.assertIn('16384 bytes (16 KiB)', result['summary'])
        self.assertIn('headers only', result['summary'])
        mixed = self.measure(32769)
        self.assertNotIn('sequence', mixed)
        self.assertEqual(mixed['finding'], 'unknown')

    def test_limit(self):
        result = self.measure(32769)
        self.assertEqual(result['finding'], 'client_limit', result)
        self.assertEqual(result['limit_bytes'], 32768)
        self.assertNotIn('sequence', result)

    def test_only_one_route_stops_early(self):
        # One relay reaches the short-reading instance of our local service.
        short = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Service))
        short.socket = self.service.socket.context.wrap_socket(short.socket, server_side=True)
        short.requests, short.size = self.service.requests, 16384
        self.serve(short)
        self.relays[1].port = short.server_port
        result = self.measure(24576, split=True)
        self.assertEqual(result['finding'], 'path_interruption', result)
        self.assertEqual(result['windows'][0]['min_completed_bytes'], 24576)
        self.assertNotIn('sequence', result)
        self.relays[1].port = self.service.server_port
        self.relays[0].port = short.server_port
        self.assertEqual(self.measure(24576, split=True)['finding'], 'unstable')


class Sequence(unittest.TestCase):
    # Saved historical windows exercise timing and contradictory evidence
    # without changing clocks or waiting for the real network test to age.
    setUp = saved.ServiceReview.setUp
    cli = saved.ServiceReview.cli
    seed = saved.ServiceReview.seed
    journal = saved.ServiceReview.journal
    series = saved.ServiceReview.series
    add = saved.ServiceReview.add
    insert = saved.ServiceReview.insert
    fill = saved.ServiceReview.fill
    direct = saved.ServiceReview.direct
    batch = saved.ServiceReview.batch
    bodies = saved.ServiceReview.bodies

    def test_whole_range_and_recovery(self):
        self.series()
        self.bodies(0, [506] * 3, cut=True)
        self.bodies(90, [503] * 3, cut=True, reverse=True)
        self.assertEqual(self.batch()['service_review']['sequence']['finding'], 'repeated_threshold')
        self.bodies(180, [500] * 3, cut=True)
        result = self.batch()['service_review']
        self.assertEqual(result['sequence']['finding'], 'different_lengths')
        self.assertEqual(result['sequence']['attempts'], 18)
        self.bodies(270, [506] * 3)
        self.assertEqual(self.batch()['service_review']['event'], 'unconfirmed')

    def test_separate_intervals_and_controls(self):
        self.series()
        self.bodies(0, [500] * 3, cut=True, delay=30)
        self.bodies(20, [500] * 3, cut=True)
        self.assertEqual(self.batch()['service_review']['sequence']['finding'], 'insufficient_control_times')
        self.bodies(145, [500] * 3, cut=True)
        self.assertEqual(self.batch()['service_review']['sequence']['jobs'], 1)
        self.bodies(245, [500] * 3, cut=True, status=503)
        self.assertNotIn('sequence', self.batch()['service_review'])
        self.bodies(345, [500] * 3, cut=True)
        self.assertEqual(self.batch()['service_review']['sequence']['jobs'], 1)
        self.bodies(445, [501] * 3, cut=True)
        self.bodies(545, [502] * 3)
        self.assertEqual(self.batch()['service_review']['recovered_from'], 'interrupted_transfer')

    def test_network_loss_recovery_and_service_response_are_separate(self):
        self.series()
        self.bodies(0, [500] * 3, cut=True)
        self.add(100, peers._NETWORK, 'offline')
        self.add(200, peers._NETWORK, 'offline')
        self.add(300, peers._OK, 200)
        self.add(400, peers._SERVICE, 503)
        self.bodies(500, [500] * 3, cut=True)
        result = self.batch()['service_review']
        self.assertEqual(result['sequence']['jobs'], 1)
        self.assertEqual(result['windows'][3]['recovered_from'], 'internet_connection')
        self.assertEqual(result['windows'][4]['finding'], 'target')
