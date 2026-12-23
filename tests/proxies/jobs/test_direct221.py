"""A real direct HTTPS body check on loopback and subsequent offline CLI review."""
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import history
from tests.support.offline_guard import offline_network
from tests.proxies.health.test_control179 import address, IP
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.proxies.checks import test_health_history171 as native
from tests.proxies.checks.test_health_history171 import BrokenStream, URL
from tests.support.workbench_support import add_candidate, store_profile


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.gets.append((self.headers['host'], self.path))
        self.wfile.write(self.server.response)
        self.server.hold.wait(10)


class DirectBody(unittest.TestCase):
    cli = native.HealthHistory.cli

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.workbench.conn
        self.config = proxytool.validate_targets([dict(url=URL, max_body_bytes=512), dict(url='https://two.invalid/')],
                                                 SimpleNamespace(attempts=2, timeout=2, max_bytes=1024))
        profile = store_profile(self.conn, 'PRIVATE-service', self.config)
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, profile, 1, budgets={'workers': 1})
        for i in range(1, 4):
            add_candidate(self.conn, f'http://192.0.2.{i}:8080')
        self.conn.commit()
        root = issue('Temporary loopback CA')
        leaf = _leaf_cert(root, 'private.invalid')
        cert = self.home / 'cert.pem'
        ca = self.home / 'ca.pem'
        ca.write_bytes(pem(root))
        cert.write_bytes(private_key(leaf) + pem(leaf))
        self.enterContext(patch('certifi.where', return_value=str(ca)))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert)
        self.server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Handler))
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.server.gets, self.server.hold = [], threading.Event()
        self.server.hold.set()
        self.server.response = b'HTTP/1.1 200 OK\r\nContent-Length: 512\r\n\r\n' + b'PRIVATE!' * 64
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)
        self.dns = self.enterContext(patch.object(history, '_lookup', return_value=[address()]))
        self.tcp = self.enterContext(patch.object(diagnostics, '_default_control_check', return_value={'ok': True}))
        original = httpx.AsyncHTTPTransport.handle_async_request

        async def loopback(transport, request):
            # Substitute only the final connection destination, retaining Host, SNI and TLS checks.
            self.assertEqual((request.url.host, request.extensions['sni_hostname']), (IP, 'private.invalid'))
            request.url = request.url.copy_with(host='127.0.0.1', port=self.server.server_port)
            return await original(transport, request)

        self.enterContext(patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', loopback))

    def job(self, *, all_cut=False):
        def client(proxy, config):
            def reply(request):
                if request.url.path == '/one' and (all_cut or proxy.endswith('1:8080')):
                    return httpx.Response(200, stream=BrokenStream())
                return httpx.Response(200, content=b'x' * 384)
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        items = jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)
        job = self.workbench.jobs().submit('check', self.scope, items)
        with patch.object(proxytool, 'proxy_client', client):
            result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['state'], 'succeeded', result)
        self.id = job.id
        item = self.conn.execute("""SELECT position FROM (
            SELECT row_number() OVER (ORDER BY rowid) AS position, endpoint_id FROM job_item WHERE job_id=?
            ) WHERE endpoint_id=?""", (self.id, db.endpoint_id('http://192.0.2.1:8080'))).fetchone()[0]
        self.args = ('--data', self.home, '--job-id', self.id, '--item', item,
                     '--direct-body', URL, '--confirm-owner', '--confirm-direct')

    def review(self):
        before = list(self.conn.iterdump())
        report = self.cli('--data', self.home, '--job-id', self.id, '--batch')
        self.assertEqual(before, list(self.conn.iterdump()))
        return report['service_review']

    def test_exact_cap_private_checkpoint_and_replay(self):
        self.job()
        result = self.cli(*self.args)
        body = dict(state='complete', bytes=512, limit_bytes=512)
        self.assertEqual(result, dict(saved=True, http_status=200, direct_body=body))
        self.cli(*self.args, error='control_exists')
        report = self.review()
        self.assertEqual(report['finding'], 'path_interruption')
        self.assertEqual(report['direct_comparison'], 'direct_read_further')
        self.assertEqual(report['windows'][0]['controls'][0]['direct_body'], body)
        self.assertNotIn('headers only', report['summary'])
        self.assertEqual(self.server.gets, [('private.invalid', '/one')])
        payload, = self.conn.execute('SELECT state_json FROM checkpoint WHERE name=?', (history._CONTROL,)).fetchone()
        for marker in ('PRIVATE', 'invalid', '://', IP, '/one', 'job-', '192.0.2.', '127.0.0.1'):
            self.assertNotIn(marker, payload)
        self.conn.execute("""UPDATE checkpoint SET state_json=json_set(state_json, '$.facts.direct_body.bytes', 100)
                             WHERE name=?""", (history._CONTROL,))
        self.conn.commit()
        self.assertEqual(self.review()['reason'], 'control_unusable')

    def test_short_read_is_shared_even_with_longer_peers(self):
        self.job()
        self.server.response = b'HTTP/1.1 200 OK\r\nContent-Length: 512\r\n\r\n' + b'x' * 101
        body = self.cli(*self.args)['direct_body']
        self.assertEqual(body, dict(state='interrupted', bytes=101, limit_bytes=512))
        report = self.review()
        self.assertEqual((report['finding'], report['reason']), ('unknown', 'direct_same_threshold'))
        self.assertNotIn('failed_item', report)

    def test_all_paths_and_direct_control_interrupted(self):
        self.job(all_cut=True)
        self.server.response = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n65\r\n' + b'x' * 101 + b'\r\n'
        self.assertEqual(self.cli(*self.args)['direct_body']['state'], 'interrupted')
        result = self.review()
        self.assertEqual((result['finding'], result['reason']), ('interrupted_transfer', 'direct_same_threshold'))

    def test_confirm_before_dns(self):
        self.job()
        args = self.args
        self.cli(*args[:-4])
        for invalid in (args[:-1], args[:-2] + args[-1:], args[:-4] + args[-2:],
                        args[2:], args[:2] + args[4:], args[:4] + args[6:],
                        args + ('--confirm-owner',), args + ('--batch',), args + ('--recovery',),
                        args + ('--control', 'PRIVATE', '--control-at', 1)):
            self.cli(*invalid, error='invalid_arguments')
        self.cli(*args[:-3], URL + '?token=PRIVATE', *args[-2:], error='control_target')
        self.dns.assert_not_called()
        self.dns.return_value = [address(), address('127.0.0.1')]
        self.cli(*args, error='control_address')
        self.tcp.assert_not_called()
        self.assertEqual(self.server.gets, [])

    def test_oversize_read_is_never_a_complete_body(self):
        self.job()
        self.server.response = b'HTTP/1.1 200 OK\r\nContent-Length: 513\r\n\r\n' + b'x' * 513
        self.assertEqual(self.cli(*self.args)['direct_body'], dict(state='limit', bytes=512, limit_bytes=512))
        self.assertEqual(self.review()['reason'], 'direct_unconfirmed')

    def test_chunked_eof_can_be_shorter(self):
        self.job()
        self.server.response = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n0\r\n\r\n'
        self.assertEqual(self.cli(*self.args)['direct_body'], dict(state='complete', bytes=3, limit_bytes=512))
        self.assertEqual(self.review()['reason'], 'direct_shorter')

    def test_deadline_keeps_counter_but_cannot_confirm_an_interruption(self):
        self.job()
        self.server.hold.clear()  # the body never ends by itself
        self.addCleanup(self.server.hold.set)
        self.server.response = b'HTTP/1.1 200 OK\r\nContent-Length: 400\r\n\r\nabc'
        limits, timeout, read = diagnostics.ControlLimits, asyncio.timeout, httpx.Response.aiter_raw
        deadlines = []

        def limited(delay):
            deadlines.append((delay, timeout(delay)))
            return deadlines[-1][1]

        async def expire_after_first_bytes(response, *args):
            # A real short deadline can also pass during the TLS handshake of a
            # busy machine. Move the same deadline once the bytes are counted.
            async for chunk in read(response, *args):
                yield chunk
                (delay, deadline), = deadlines
                self.assertTrue(0 < delay <= 4, delay)
                deadline.reschedule(asyncio.get_running_loop().time())

        with (patch.object(diagnostics, 'ControlLimits', lambda **kw: limits(per_check_timeout_s=4, **kw)),
              patch.object(asyncio, 'timeout', limited),
              patch.object(httpx.Response, 'aiter_raw', expire_after_first_bytes)):
            self.assertEqual(self.cli(*self.args)['direct_body'], dict(state='unknown', bytes=3, limit_bytes=512))
        self.assertTrue(deadlines[0][1].expired())
        self.assertEqual(self.review()['reason'], 'direct_unconfirmed')

    def test_untrusted_certificate_never_reaches_get(self):
        self.job()
        other = self.home / 'other.pem'
        other.write_bytes(pem(issue('Different CA')))
        with patch('certifi.where', return_value=str(other)):
            result = self.cli(*self.args)
        self.assertEqual(self.server.gets, [])
        self.assertIsNone(result['http_status'])
        self.assertEqual(result['direct_body'], dict(state='unknown', bytes=0, limit_bytes=512))
        self.assertEqual(self.review()['finding'], 'unknown')

    def test_redirect_cannot_supply_a_body(self):
        self.job()
        self.server.response = b'HTTP/1.1 302 Found\r\nLocation: https://PRIVATE.invalid/other\r\n\r\n'
        result = self.cli(*self.args)
        self.assertEqual(result['http_status'], 302)
        self.assertEqual(result['direct_body']['state'], 'unknown')
        self.assertEqual(self.server.gets, [('private.invalid', '/one')])
        self.assertEqual(self.review()['finding'], 'unknown')

    def test_recheck_before_get(self):
        self.job()

        def change(*args):
            self.conn.execute("UPDATE profiles SET config=json_set(config, '$.timeout', 9)")
            self.conn.commit()
            return {'ok': True}

        self.tcp.side_effect = change
        self.cli(*self.args, error='control_changed')
        self.assertEqual(self.server.gets, [])
        self.assertIsNone(self.conn.execute('SELECT 1 FROM checkpoint WHERE name=?', (history._CONTROL,)).fetchone())

    def test_compression_is_unknown(self):
        self.job()
        self.server.response = b'HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: 3\r\n\r\nabc'
        self.assertEqual(self.cli(*self.args)['direct_body'], dict(state='unknown', bytes=0, limit_bytes=512))
        self.assertEqual(self.review()['reason'], 'direct_unconfirmed')
