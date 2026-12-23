import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

import httpx
from tests.support.workbench_support import add_candidate, store_result  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from proxy_workbench.web.api import server as api
from proxy_workbench.proxies.checks import engine as p

#: A result fixture describes a measurement that just happened; the
#: admission contract has no "fresh forever" state.
_NOW = time.time()


def setUpModule():
    """The rows expire, and this module may start long after it was imported."""
    global _NOW
    _NOW = time.time()


def result_row(proxy, latency, score, level=None):
    row = dict(proxy=proxy, reliability=1, min_target_reliability=1, latency_ms=latency, jitter_ms=5,
               score=score, successes=3, requests=3, checked_at=_NOW, samples=[])
    if level:
        row['anonymity'] = {'level': level, 'signals': []}
    return row


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        db = p.open_db(self.home / 'proxies.sqlite3')
        cfg = dict(targets=[dict(url='https://one.invalid/')], anonymity={'judge_url': 'https://judge.invalid/'})
        db.execute('INSERT INTO profiles(id, config) VALUES (?, ?)', ('fx', json.dumps(cfg)))
        rows = [result_row('http://11.0.0.1:8080', 900, 50, 'transparent'),
                result_row('socks5://11.0.0.2:1080', 200, 90, 'elite'),
                result_row('https://11.0.0.3:443', 400, 70, 'anonymous')]
        for row in rows:
            add_candidate(db, (row['proxy']))
            store_result(db, ('fx', row['proxy'], json.dumps(row)))
        db.execute("INSERT INTO candidate_meta(proxy, country) VALUES ('socks5://11.0.0.2:1080', 'DE')")
        db.commit()
        self.db = db
        self.export()

    def export(self):
        p.export(self.db, 'fx', self.home / 'exports', min_success=1, country_of=p.country_resolver(self.db))

    def start(self, **options):
        self.server = api.make_api_server(self.home, port=0, **options)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return httpx.Client(base_url=f'http://127.0.0.1:{self.server.server_port}', trust_env=False, timeout=5)

    def tearDown(self):
        if hasattr(self, 'server'):
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
        self.db.close()
        self.temp.cleanup()

    def test_filters_formats_and_random(self):
        with self.start() as client:
            status = client.get('/status').json()
            self.assertEqual((status['available'], status['version']), (3, p.PRODUCT_VERSION))
            self.assertIn('unknown', status['source_quality'])
            body = client.get('/proxies').json()
            self.assertEqual([row['proxy'] for row in body['proxies']],
                             ['socks5://11.0.0.2:1080', 'https://11.0.0.3:443', 'http://11.0.0.1:8080'])
            first = body['proxies'][0]
            self.assertEqual((first['protocol'], first['host'], first['port'], first['country'], first['anonymity']),
                             ('socks5', '11.0.0.2', 1080, 'DE', 'elite'))
            self.assertEqual(first['reputation_status'], 'unknown')
            self.assertEqual(client.get('/proxies?country=de&format=txt').text, 'socks5://11.0.0.2:1080\n')
            self.assertEqual(client.get('/proxies?protocol=https&format=hostport').text, '11.0.0.3:443\n')
            self.assertEqual(client.get('/proxies?max_latency=500&limit=1&format=txt').text, 'socks5://11.0.0.2:1080\n')
            self.assertEqual(client.get('/proxies?anonymity=anonymous').json()['count'], 2)
            picked = client.get('/random?protocol=http&format=txt').text
            self.assertEqual(picked, 'http://11.0.0.1:8080\n')
            self.assertEqual(len(client.get('/random?limit=2').json()['proxies']), 2)
            self.assertEqual(client.get('/random?country=US').status_code, 404)
            for bad in ('protocol=ftp', 'country=Germany', 'limit=-1', 'format=xml', 'anonymity=max',
                        'max_latency=abc'):
                self.assertEqual(client.get('/proxies?' + bad).status_code, 400, bad)
            self.assertEqual(client.get('/nope').status_code, 404)
            self.assertEqual(client.get('/status', headers={'Host': 'evil.example'}).status_code, 403)

    def test_pac_and_clash(self):
        with self.start() as client:
            pac = client.get('/pac?anonymity=anonymous')
            self.assertEqual(pac.headers['content-type'], 'application/x-ns-proxy-autoconfig')
            self.assertIn('return "SOCKS5 11.0.0.2:1080; HTTPS 11.0.0.3:443";', pac.text)
            clash = client.get('/clash').text
            self.assertIn('{"name": "DE socks5 11.0.0.2:1080", "type": "socks5", "server": "11.0.0.2", "port": 1080}', clash)
            self.assertIn('"type": "url-test"', clash)
            self.assertNotIn('11.0.0.3', clash)  # Clash has no plain HTTPS proxy type here
            self.assertIn('return "PROXY 127.0.0.1:9";', client.get('/pac?country=US').text)
        exported = (self.home / 'exports' / 'proxy.pac').read_text()
        self.assertIn('SOCKS5 11.0.0.2:1080; HTTPS 11.0.0.3:443; PROXY 11.0.0.1:8080', exported)
        status = json.loads((self.home / 'exports' / 'status.json').read_text())
        self.assertEqual(status['breakdown'], {'protocols': {'http': 1, 'socks5': 1, 'https': 1},
                                               'countries': {'??': 2, 'DE': 1}})

    def test_no_clash_file_that_would_block_everything(self):
        with self.start() as client:
            refused = client.get('/clash?protocol=https')
            self.assertEqual((refused.status_code, refused.json()['code']), (409, 'clash_unsupported'))
            self.assertIn('SOCKS5', refused.json()['error'])
            self.assertIn('# Left out: 1.', client.get('/clash').text)

    def test_picks_up_a_new_export_without_restart(self):
        with self.start() as client:
            self.assertEqual(client.get('/status').json()['available'], 3)
            self.db.execute("DELETE FROM results WHERE proxy='http://11.0.0.1:8080'")
            self.db.commit()
            self.export()
            self.assertEqual(client.get('/status').json()['available'], 2)

    def test_snapshot_contract_ttl_and_deleted_current_file(self):
        with self.start() as client:
            status = client.get('/status').json()
            self.assertEqual(status['schema_version'], 2)
            self.assertEqual(status['state'], 'complete')
            self.assertEqual(status['scope_candidates'], 3)
            self.assertIn('valid_until', status)
            generation = p.current_generation_name(self.home / 'exports')
            ranked_path = p.export_file(self.home / 'exports', 'ranked.json')
            status_path = p.export_file(self.home / 'exports', 'status.json')
            # A generation carries a manifest with a checksum per file.  Editing
            # one after publication is not "an expired snapshot", it is a
            # publication that no longer verifies, and the reader refuses it
            # instead of serving what it finds.
            ranked = json.loads(ranked_path.read_text(encoding='utf-8'))
            for row in ranked:
                row['valid_until'] = time.time() - 1
            # This fixture intentionally corrupts an immutable publication.
            # Windows enforces the read-only file bit even for replacement.
            ranked_path.chmod(0o600)
            p.atomic(ranked_path, json.dumps(ranked))
            tampered = client.get('/status').json()
            self.assertEqual(tampered['available'], 0)
            self.assertEqual(tampered['reader_state'], 'broken')
            self.assertEqual(client.get('/proxies').json()['count'], 0)
            # An expired row is a different situation and stays visible: only a
            # whole-set expiry removes the rows.
            p.atomic(ranked_path, json.dumps([r for r in ranked]))
            ranked_path.unlink()
            self.assertEqual(client.get('/status').json()['available'], 0)
            self.assertIsNotNone(generation)

    def test_legacy_status_is_partial_instead_of_contradictory(self):
        legacy = self.home / 'legacy-exports'
        legacy.mkdir()
        (legacy / 'ranked.json').write_text(json.dumps([result_row('http://11.0.0.9:80', 10, 10)]),
                                             encoding='utf-8')
        (legacy / 'status.json').write_text(json.dumps({'state': 'complete', 'complete': True,
                                                         'valid_until': time.time() + 3600}), encoding='utf-8')
        rows, status = api.Exports(legacy).load()
        self.assertEqual(len(rows), 1)
        # A pre-generation installation has no scope counts of its own, so the
        # state says "partial" instead of claiming a completed export it cannot
        # prove.
        self.assertEqual(status['state'], 'partial')
        self.assertEqual(status['stop_reason'], 'legacy')
        self.assertIsNone(status['scope_candidates'])

    def test_token_and_network_binding(self):
        with self.assertRaises(ValueError):
            api.make_api_server(self.home, host='0.0.0.0', port=0)
        with self.start(token='secret') as client:
            self.assertEqual(client.get('/proxies').status_code, 401)
            self.assertEqual(client.get('/proxies', headers={'Authorization': 'Bearer wrong'}).status_code, 401)
            self.assertEqual(client.get('/proxies', headers={'Authorization': 'Bearer secret'}).status_code, 200)
            self.assertEqual(client.get('/proxies?token=secret').status_code, 200)

    def test_empty_data_folder(self):
        empty = self.home / 'empty'
        server = api.make_api_server(empty, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{server.server_port}', trust_env=False, timeout=5) as client:
                body = client.get('/proxies').json()
            self.assertEqual((body['count'], body['proxies'], body['generated_at']), (0, [], None))
            self.assertEqual((body['state'], body['state_detail']), (None, None))
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_cli_rejects_open_bind_without_token(self):
        self.assertEqual(p.main(['serve', '--data', str(self.home), '--host', '0.0.0.0', '--port', '0']), 2)


if __name__ == '__main__':
    unittest.main()
