"""Private reference checks through the authenticated GUI, with synthetic responses only."""
import gzip
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import check as personal_check, history as personal_history
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_ca_integration import Connect, service_cert
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.sites.test_integrity_append import Stream
from tests.support.web_support import ServerFixture


SITE = 'https://site.test/assets/version.js'
JS = b'const build = "fixture-only-marker";\nexport default build;\n'
INSERT = b'// inserted-marker\n'
ALTERED = JS.replace(b'export', INSERT + b'export')
LOGIN = 'synthetic-reference-user'
PASSWORD = 'synthetic-reference-password'
FILENAME = 'private-local-file.js'


def fingerprint(body):
    return {'sha256': hashlib.sha256(body).hexdigest(), 'bytes': len(body)}


def response(body, *, status=200, **headers):
    headers.setdefault('Content-Length', str(len(body)))
    headers.setdefault('Content-Disposition', f'inline; filename="{FILENAME}"')
    return httpx.Response(status, headers=headers, stream=Stream(body[:7], body[7:]))


class PersonalReferenceTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.spec = dict(target=SITE, reference=fingerprint(JS))

    def masked(self, data):
        for marker in (LOGIN, PASSWORD, 'fixture-only-marker', 'inserted-marker', FILENAME, 'private fixture body'):
            self.assertNotIn(marker, data)

    def api(self, action, code=200, **body):
        reply = self.server.client.post('/api/personal/' + action, json=body)
        self.assertEqual(reply.status_code, code, reply.text[:120])
        self.assertEqual(reply.headers['Cache-Control'], 'no-store')
        self.masked(str(reply.headers))
        self.masked(reply.text)
        return reply.json()

    def add(self, endpoint='http://proxy.test:8041', *, auth=False):
        line = endpoint.replace('://', f'://{LOGIN}:{PASSWORD}@') if auth else endpoint
        ticket = self.api('preview', text=line)['ticket']
        result = self.api('import', storage='session', ticket=ticket)
        self.assertEqual(result['added'], 1)
        item = next(row for row in result['items'] if row['proxy'] == endpoint)
        self.assertIs(item['auth'], auth)
        return item['id']

    def save(self, name, spec):
        result = self.api('profile-save', storage='session', name=name, **spec)
        profile = next(p for p in result['profiles'] if p['name'] == name)
        self.assertEqual(profile['spec'], spec)
        return profile['id']

    def run_check(self, key, spec, *, deferred=False):
        self.assertTrue(self.api('check', ids=[key], **spec)['started'])
        self.desk.worker.join(5)
        result = self.api('list')
        self.assertFalse(result['running'])
        progress = result['progress']
        if deferred:
            self.assertEqual(progress['error'], 'target_unavailable')
            self.assertEqual(progress['reference_skipped'], 1)
        else:
            self.assertNotIn('error', progress)
        self.assertEqual(progress['checked'], 0 if deferred else 1)
        return next(item for item in result['items'] if item['id'] == key)

    def measure(self, key, reply, spec=None, *, deferred=False):
        spec = self.spec if spec is None else spec
        requests = []

        def respond(request):
            requests.append(request)
            if isinstance(reply, Exception):
                raise reply
            return reply

        def client(endpoint, address, auth, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        with patch.object(personal_check, 'private_client', side_effect=client) as factory:
            item = self.run_check(key, spec, deferred=deferred)
        factory.assert_called_once()
        self.assertEqual([(r.method, str(r.url), r.content) for r in requests], [('GET', spec['target'], b'')])
        headers = requests[0].headers
        self.masked(str(dict(headers)))
        self.assertNotIn('proxy-authorization', headers)
        self.assertNotIn('authorization', headers)
        target, = factory.call_args.args[3]['targets']
        self.assertEqual(target.get('reference'), spec.get('reference'))
        if 'reference' in spec:
            self.assertNotIn(spec['reference']['sha256'], str(headers))
            self.assertNotIn(spec['reference']['sha256'], json.dumps(item))
        return item

    def evidence(self, item, state, connect=True):
        history = item['history']
        latest = history['sites'][0]
        self.assertEqual(latest['checked_at'], item['checked_at'])
        for record in (history, latest):
            self.assertEqual(record['reference_status'], state)
            self.assertIs(record['https_connect'], connect)
        return latest

    def test_static_files_single_get_exact_traffic_and_no_body_in_history(self):
        key = self.add(auth=True)
        text = 'проверка\r\nверсия 1\r\n'.encode()
        total = 0
        for path, mime, original, changed in (
                ('version.js', 'application/javascript', JS, ALTERED),
                ('readme.txt', 'text/plain', text, INSERT + text)):
            spec = dict(target='https://site.test/assets/' + path, reference=fingerprint(original))
            cost = 0
            for data, state in ((original, 'matched'), (changed, 'changed'), (original[:-1], 'changed')):
                with self.subTest(path=path, state=state, length=len(data)):
                    item = self.measure(key, response(data, **{'Content-Type': mime}), spec)
                    self.assertEqual(item['status'], 'passed')
                    total += len(data)
                    cost += len(data)
                    site = self.evidence(item, state)
                    self.assertEqual(item['history']['traffic_bytes_7d'], total)
                    self.assertEqual(site['traffic_bytes'], cost)
        providers = self.api('compare')['providers']
        self.assertEqual(sum(p['traffic_bytes'] for p in providers), total)
        self.assertEqual(sum(p['passed'] for p in providers), 6)
        self.assertNotIn(fingerprint(JS)['sha256'], str(providers))
        self.masked('\n'.join(self.desk._db['session'].iterdump()))

    def test_gzip_requires_a_complete_member_and_counts_decoded_bytes(self):
        key = self.add()
        compressed = gzip.compress(JS)
        total = 0
        for data, state, cost in ((compressed, 'matched', len(JS)),
                                  (gzip.compress(ALTERED), 'changed', len(ALTERED)),
                                  (compressed[:-8], 'unverified', len(JS))):
            with self.subTest(state=state):
                item = self.measure(key, response(data, **{'Content-Encoding': 'gzip'}))
                self.evidence(item, state)
                total += cost
                self.assertEqual(item['history']['traffic_bytes_7d'], total)

        # A decoder that silently discards a second member would report a false match.
        joined = compressed + gzip.compress(INSERT)
        item = self.measure(key, response(joined, **{'Content-Encoding': 'gzip'}))
        self.assertEqual(item['history']['reference_status'], 'unverified')
        bad_crc = compressed[:-8] + bytes([compressed[-8] ^ 1]) + compressed[-7:]
        for data in (compressed + b'junk', bad_crc):
            item = self.measure(key, response(data, **{'Content-Encoding': 'gzip'}))
            self.assertEqual(item['history']['reference_status'], 'unverified')

    def test_upper_bound_is_inclusive_and_an_appended_line_is_still_counted(self):
        key = self.add()
        body = b'x' * 131072
        spec = dict(target=SITE, reference=fingerprint(body))
        self.evidence(self.measure(key, response(body), spec), 'matched')
        item = self.measure(key, response(body + INSERT), spec)
        self.evidence(item, 'changed')
        self.assertEqual(item['history']['traffic_bytes_7d'], 2 * len(body) + len(INSERT))

    def test_overflow_or_truncated_at_the_read_cap_cannot_prove_a_difference(self):
        key = self.add()
        limit = 262144
        full = b'x' * limit
        for name, reply in (
                ('overflow', response(full + INSERT)),
                ('gzip overflow', response(gzip.compress(full + INSERT), **{'Content-Encoding': 'gzip'})),
                ('false length', httpx.Response(200, headers={'Content-Length': str(limit)},
                                                stream=Stream(full, INSERT))),
                ('late error', httpx.Response(200, headers={'Content-Length': str(limit)},
                                              stream=Stream(full, httpx.ReadError('cut'))))):
            with self.subTest(case=name):
                stream = reply.stream
                before = self.desk.handle('list', {})['items'][0]['history']['traffic_bytes_7d']
                item = self.measure(key, reply)
                self.assertEqual(item['history']['traffic_bytes_7d'] - before, limit)
                if name in ('false length', 'late error'):
                    self.assertEqual(stream.reads, 1)
                self.assertEqual(item['history']['reference_status'], 'unverified')

    def test_complete_chunked_and_http2_responses_can_prove_the_last_byte(self):
        key = self.add()
        for protocol, reply in (
                ('chunked', httpx.Response(200, headers={'Transfer-Encoding': 'chunked'}, stream=Stream(JS))),
                ('http2', httpx.Response(200, extensions={'http_version': b'HTTP/2'}, stream=Stream(JS)))):
            with self.subTest(protocol=protocol):
                self.evidence(self.measure(key, reply), 'matched')

    def test_partial_or_ambiguous_responses_never_establish_a_comparison(self):
        key = self.add()
        size = str(len(JS))
        for name, reply in (
                ('refusal', response(JS, status=403)),
                ('partial', response(JS, status=206)),
                ('range', response(JS, **{'Content-Range': 'bytes 0-9/30'})),
                ('unknown coding', response(JS, **{'Content-Encoding': 'unknown'})),
                ('challenge', response(JS, **{'Content-Type': 'text/html', 'CF-Mitigated': 'challenge'})),
                ('duplicate encoding', response(JS, **{'Content-Encoding': 'identity, identity'})),
                ('gzip length mismatch', response(gzip.compress(JS), **{'Content-Encoding': 'gzip',
                                                                        'Content-Length': size})),
                ('missing length', httpx.Response(200, stream=Stream(JS))),
                ('underreported', response(ALTERED, **{'Content-Length': size})),
                ('overreported', response(JS[:-1], **{'Content-Length': size})),
                ('non-numeric', response(JS, **{'Content-Length': size + 'x'})),
                ('duplicate', httpx.Response(200, headers=[('Content-Length', size)] * 2, stream=Stream(JS))),
                ('conflict', response(JS, **{'Transfer-Encoding': 'chunked'})),
                ('read error', httpx.Response(200, headers={'Content-Length': size},
                                              stream=Stream(JS[:8], httpx.ReadError('fixture-only-marker'))))):
            with self.subTest(case=name):
                item = self.measure(key, reply)
                for record in (item['history'], item['history']['sites'][0]):
                    self.assertEqual(record['reference_status'], 'unverified')
                self.assertTrue(reply.is_closed)

    def test_rate_limit_and_service_unavailable_leave_previous_history_intact(self):
        key = self.add()
        saved = self.measure(key, response(JS))
        self.evidence(saved, 'matched')
        for status in (429, 503):
            for source, reply in (('target', response(ALTERED, status=status)),
                                  ('proxy', httpx.ProxyError(f'{status} fixture-only-marker'))):
                with self.subTest(status=status, source=source):
                    item = self.measure(key, reply, deferred=True)
                    self.assertEqual(item, saved)

    def test_profile_selection_and_export_follow_the_latest_attempt_per_profile(self):
        good, changed = self.add(), self.add('https://proxy.test:8042')
        ids = [good, changed]
        alternate = dict(target=SITE, reference=fingerprint(JS.replace(b'build', b'BUILD')))
        a, b = self.save('original', self.spec), self.save('same length', alternate)
        ordinary = self.save('no reference', dict(target=SITE))
        self.assertEqual(len({a, b, ordinary}), 3)
        self.evidence(self.measure(good, response(JS)), 'matched')
        self.evidence(self.measure(changed, response(ALTERED)), 'changed')
        self.evidence(self.measure(good, response(JS), alternate), 'changed')
        self.evidence(self.measure(good, response(JS), dict(target=SITE)), None)

        def exported(task, state, expected):
            result = self.api('export', ids=ids, profile_id=task, reference_status=state)
            self.assertEqual(result['content'].splitlines(), expected)
            self.assertEqual(result['skipped'], len(ids) - len(expected))

        exported(a, 'matched', ['http://proxy.test:8041'])
        exported(a, 'changed', ['https://proxy.test:8042'])
        exported(b, 'matched', [])
        exported(b, 'changed', ['http://proxy.test:8041'])
        exported(ordinary, 'matched', [])
        self.assertEqual(self.api('export', ids=ids)['skipped'], 0)
        # Age only the history reader and check both the desk and the HTTP export.
        stamp = self.desk.handle('list', {})['items'][0]['checked_at']
        with patch.object(personal_history, 'time') as clock:
            clock.time.return_value = stamp + 2 * personal_history.WEEK
            for item in self.desk.handle('list', {})['items']:
                self.assertIsNone(item['history']['reference_status'])
                self.assertIsNone(item['history']['https_connect'])
            exported(a, 'matched', [])
            exported(a, 'changed', [])
        self.evidence(self.measure(good, httpx.ConnectError('fixture-only-marker')), 'unverified', None)
        exported(a, 'matched', [])
        self.api('export', code=400, ids=ids, reference_status='changed')
        self.api('export', code=400, ids=ids, profile_id=a, reference_status='unverified')

    def test_content_rule_failure_does_not_make_a_matching_digest_exportable(self):
        key = self.add()
        spec = dict(self.spec, contains='missing keyword')
        task = self.save('with keyword', spec)
        for body, state, skipped in ((JS, 'matched', 1), (ALTERED, 'changed', 0)):
            item = self.measure(key, response(body), spec)
            self.assertEqual(item['status'], 'failed')
            self.assertEqual(self.evidence(item, state)['status'], 'content_mismatch')
            result = self.api('export', ids=[key], profile_id=task, reference_status=state)
            self.assertEqual(result['skipped'], skipped)
            self.assertEqual(self.api('export', ids=[key], profile_id=task)['skipped'], 1)

    def test_invalid_references_rejected_before_save_or_dispatch(self):
        key = self.add()
        ref = fingerprint(JS)
        with patch.object(personal_check, 'private_client') as factory:
            for rules in (dict(reference=None), dict(reference=dict(ref, bytes=0)),
                          dict(reference=dict(ref, bytes=True)), dict(reference=dict(ref, bytes=131073)),
                          dict(reference=dict(ref, sha256=ref['sha256'].upper())),
                          dict(reference=dict(ref, name=FILENAME)), dict(reference=ref, expected_status=201),
                          dict(reference=dict(ref, body=JS.decode())),
                          dict(reference=ref, exit_lookup=True)):
                with self.subTest(rules=rules):
                    self.api('profile-save', code=400, name='invalid', storage='session', target=SITE, **rules)
                    self.api('check', code=400, ids=[key], target=SITE, **rules)
            factory.assert_not_called()
        self.assertEqual(self.api('list')['profiles'], [])

    def test_no_tunnel_claim_for_socks_http_target_or_refused_connect(self):
        for scheme in ('socks5', 'socks5h'):
            key = self.add(f'{scheme}://proxy.test:8041')
            self.evidence(self.measure(key, response(JS)), 'matched', None)
        key = self.add()
        spec = dict(self.spec, target=SITE.replace('https:', 'http:'))
        self.evidence(self.measure(key, response(JS), spec), 'matched', None)
        self.evidence(self.measure(key, httpx.ProxyError('407 fixture-only-marker')), 'unverified', None)

    def test_real_loopback_connect_and_tls_get_without_credentials_or_reference(self):
        # The existing CONNECT fixture terminates TLS locally and never forwards.
        root = issue('Temporary test CA')
        leaf = service_cert(root)
        cert, key = self.home / 'target.pem', self.home / 'target.key'
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        trust = ssl.create_default_context(cadata=pem(root).decode())
        self.enterContext(patch.object(proxytool, 'TLS', trust))
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Connect))
        server.tls = tls
        server.requests, server.tunnels = [], []
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        access = self.add(f'http://proxy.test:{server.server_port}')
        item = self.run_check(access, dict(target=SITE))
        self.assertEqual(item['status'], 'passed')
        self.evidence(item, None, True)
        self.assertEqual([path for path, _ in server.tunnels], ['site.test:443'])
        self.assertEqual([path for path, _ in server.requests], ['/assets/version.js'])
        for _, headers in server.requests + server.tunnels:
            self.assertNotIn('Proxy-Authorization', headers)
            self.assertNotIn('Authorization', headers)

        # A 200 from CONNECT alone is insufficient if target TLS fails before the GET.
        failed = self.run_check(access, dict(target='https://wrong.test/assets/version.js'))
        self.assertEqual(failed['status'], 'failed')
        self.evidence(failed, None, None)
        self.assertEqual([path for path, _ in server.tunnels], ['site.test:443', 'wrong.test:443'])
        self.assertEqual(len(server.requests), 1)

        # The target names another origin, which must receive no follow-up request.
        redirected = self.run_check(access, dict(self.spec, target='https://site.test/redirect'))
        self.evidence(redirected, 'unverified')
        self.assertEqual([path for path, _ in server.tunnels], ['site.test:443', 'wrong.test:443', 'site.test:443'])
        self.assertEqual([path for path, _ in server.requests], ['/assets/version.js', '/redirect'])
