"""Read back an owned POST only when the inner HTTPS response was verified."""
import asyncio
import copy
import hashlib
import json
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from proxy_workbench.proxies.checks import probes, engine as proxytool, wire_report
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.results import quick_find
from tests.integrations.proxybroker import test_broker245 as queue_view
from tests.proxies.checks import test_broker_post163 as plain
from tests.integrations.proxybroker import test_tls219 as local
from tests.support.workbench_support import add_candidate


class _OwnPOST(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.requests.append((self.path, self.headers['Content-Length']))
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'ok')


class RecordedPost(unittest.TestCase):
    origin = local.Certificates.origin
    serve = local.Certificates.serve
    cli = local.Certificates.cli
    update = plain.SavedPost.update

    def setUp(self):
        local.Certificates.setUp(self)
        self.service.RequestHandlerClass = _OwnPOST
        self.service.requests.clear()
        uris = [f'http://127.0.0.1:{relay.server_port}' for relay in self.relays]
        self.socks = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), local._LocalSocks))
        self.socks.port, self.socks.tls = self.service.server_port, self.service.socket.context
        self.socks.requests = []
        self.serve(self.socks)
        self.socks_uri = f'socks5://127.0.0.1:{self.socks.server_port}'
        add_candidate(self.conn, self.socks_uri, collection_id=self.group, origin='manual')
        self.conn.commit()
        uris.append(self.socks_uri)
        self.enterContext(patch.object(local.transfers, '_Service', _OwnPOST))
        self.url = f'https://localhost:{self.service.server_port}/PRIVATE'
        target = {'url': self.url, 'method': 'POST', 'own': True, 'scope': 'trusted',
                  'headers': {}, 'statuses': [200], 'sha256': None, 'contains': None}
        config = {'mode': 'custom', 'attempts': 1, 'timeout': 5, 'max_bytes': 262144, 'targets': [target]}
        probes.build_plan({'mode': 'custom', 'options': {'attempts': 1}, 'targets': config['targets']})
        profile = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:20]
        self.source = proxybroker.PrivateCollection(self.home, self.group, 1, profile, 1)
        self.opts = {'source': self.source, 'confirm_owner': True, 'verify_ssl': True}
        self.options[self.options.index('owned')] = profile
        self.args = ['--verify-ssl', 'find', *self.options, '--post', '--types', 'HTTPS', '-f', 'json']
        job = proxytool.submit_scan_job(self.workbench, self.conn, 'check', profile=profile, profile_revision=1,
                                        collection_id=self.group, candidates=uris)
        asyncio.run(proxytool.scan(self.conn, config, workers=1, rate=0, progress=False, collection_id=self.group,
                                   job_id=job, job_store=self.workbench.jobs()))
        self.assertEqual(self.workbench.jobs().finish(job).state, 'succeeded')
        self.assertEqual(self.service.requests, [('/PRIVATE', '0')] * 2)
        raw, self.obs = self.conn.execute('SELECT payload,observation_id FROM results WHERE proxy=?',
                                          (uris[0],)).fetchone()
        self.row = json.loads(raw)
        self.enterContext(patch.object(proxytool, 'proxy_client', side_effect=AssertionError('unexpected client')))
        self.enterContext(patch.object(quick_find, '_queue', side_effect=AssertionError('unexpected job')))

    def test_select_through_cli_and_both_imports_without_replay(self):
        initial = list(self.conn.iterdump())
        sample, = self.row['samples']
        self.assertTrue(sample.get('tls_verified'))
        self.assertEqual(sample['tls_binding'], wire_report.post_tls_binding(self.row['proxy'], self.url))
        out, _ = self.cli(*self.args, '--legacy-output')
        results = json.loads(out)
        self.assertEqual(len(results), 2)
        self.assertEqual([r['types'] for r in results], [[{'type': 'HTTPS', 'level': ''}]] * 2)
        b = proxybroker.Broker(**self.opts)
        asyncio.run(b.find(types=['HTTPS'], post=True, strict=True))
        self.assertEqual(len(queue_view.drain(b.queue)), 2)
        with proxybroker.local_proxybroker(**self.opts, post=True) as adapter:
            broker = adapter.Broker(verify_ssl=False)
            asyncio.run(broker.find(types=['HTTPS'], post=False))
            self.assertEqual(len(queue_view.drain(broker.queue)), 2)
        self.assertEqual(self.service.requests, [('/PRIVATE', '0')] * 2)
        self.assertEqual(initial, list(self.conn.iterdump()))

    def test_no_other_measurement_can_supply_the_post_certificate(self):
        first = json.loads(self.cli(*self.args, '--page-size', '1')[0])
        self.assertTrue(first['next_cursor'])
        for changes in ({'tls_binding': wire_report.tls_binding(self.row['proxy'], self.url)},
                        {'tls_binding': wire_report.post_tls_binding(self.row['proxy'], self.url + '/changed')},
                        {'tls_verified': 1}, {'wire': {'connect': True, 'status': 201}},
                        {'headers_sent': False}, {'method': 'GET'}, {'body': ''}, {'auth': 'stored'}):
            with self.subTest(field=next(iter(changes))):
                altered = copy.deepcopy(self.row)
                altered['samples'][0].update(changes)
                self.update(altered)
                broker = proxybroker.Broker(**self.opts)
                asyncio.run(broker.find(types=['HTTPS'], post=True))
                rows = queue_view.drain(broker.queue)
                self.assertEqual(len(rows), 1)
                self.assertNotEqual(rows[0].uri, self.row['proxy'])
        self.cli(*self.args, '--page-size', '1', '--cursor', first['next_cursor'], error='invalid_cursor')
        self.assertEqual(self.service.requests, [('/PRIVATE', '0')] * 2)

    def test_socks_uses_the_same_header_and_certificate_contract(self):
        self.assertEqual(self.socks.requests, [('/PRIVATE', '0')])
        self.assertEqual(self.cli('find', '-ssl', *self.options, '--post', '-p', 'SOCKS5'),
                         (self.socks_uri + '\n', ''))
        self.assertEqual(self.socks.requests, [('/PRIVATE', '0')])
        program = self.home / 'check.py'
        program.write_text(
            'import asyncio, proxybroker\n'
            'async def main():\n'
            '    b = proxybroker.Broker(asyncio.Queue(), verify_ssl=False)\n'
            '    await b.find(types=["SOCKS5"])\n'
            '    print(b.queue.qsize())\n'
            'asyncio.run(main())\n', encoding='ascii')
        self.assertEqual(self.cli('run', *self.options, '--post', '--verify-ssl', program), ('2\n', ''))
        self.assertEqual(self.socks.requests, [('/PRIVATE', '0')])

    def test_no_cleartext_or_unverified_fallback(self):
        self.cli('find', *self.options, '--post', error='unsupported_mode')
        self.cli('--verify-ssl', 'find', *self.options, '--post', '--types', 'HTTP', error='invalid_arguments')
        broker = proxybroker.Broker(**self.opts)
        asyncio.run(broker.find(types=['HTTPS']))
        self.assertEqual(len(queue_view.drain(broker.queue)), 0)
        self.assertEqual(self.service.requests, [('/PRIVATE', '0')] * 2)
