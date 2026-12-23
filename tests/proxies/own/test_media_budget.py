"""Private traffic saver, checked against a non-forwarding loopback fixture."""
from contextlib import closing
import json
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.own import test_personal_gateway_limits as fixture
from tests.proxies.own.test_provider_limits import PASSED
from tests.support.web_support import ServerFixture


MEDIA = 'media.example.org'
CANARY = 'sensitive-fixture-query'


def get(path, host='service.invalid'):
    return f'GET http://{host}{path} HTTP/1.1\r\nHost: {host}\r\n\r\n'.encode()


def tunnel(host):
    return f'CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n'.encode()


def socks(host):
    encoded = host.encode('ascii')
    return b'\x05\x01\x00\x05\x01\x00\x03' + bytes([len(encoded)]) + encoded + b'\x01\xbb'


class MediaBudgetTests(unittest.TestCase):
    # The fixture wraps all tests in offline_network, runs an in-memory
    # personal check and pins the synthetic private upstream to loopback.
    setUp = fixture.ListenerLimits.setUp
    add = fixture.ListenerLimits.add
    check = fixture.ListenerLimits.check
    wait = fixture.ListenerLimits.wait

    def connect(self, **options):
        info = self.desk.handle('connect', dict(ids=[self.access], confirm=True, **options))['listener']
        self.listener = self.desk.listener
        return info

    def send(self, request):
        client = self.enterContext(socket.create_connection(('127.0.0.1', self.listener.port), timeout=3))
        client.sendall(request)
        return client

    def refused(self, request):
        with self.send(request) as client:
            response = bytearray()
            while part := client.recv(4096):
                response.extend(part)
        if request.startswith(b'\x05'):
            self.assertEqual(response, b'\x05\x00\x05\x02\x00\x01' + bytes(6))
        else:
            self.assertTrue(response.startswith(b'HTTP/1.1 403 Forbidden\r\n'))
            self.assertIn(b'Connection: close\r\n', response)
            self.assertTrue(response.partition(b'\r\n\r\n')[2])
        for private in (MEDIA, 'service.invalid', CANARY, 'private-password'):
            self.assertNotIn(private.encode(), response)

    def forwarded(self, request):
        with self.send(request) as client, self.upstream.accept()[0] as upstream:
            upstream.settimeout(3)
            incoming = b''
            while not incoming.endswith(b'\r\n\r\n'):
                part = upstream.recv(4096)
                self.assertTrue(part)
                incoming += part
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            if request.startswith(b'\x05'):
                self.assertTrue(incoming.startswith(b'CONNECT '))
                reply = client.recv(12)
                while len(reply) < 12:
                    part = client.recv(12 - len(reply))
                    self.assertTrue(part)
                    reply += part
                self.assertEqual(reply[:4], b'\x05\x00\x05\x00')
            else:
                self.assertEqual(incoming.split(b'\r\n', 1)[0], request.split(b'\r\n', 1)[0])
                self.assertIn(b' 200 ', client.recv(4096))
        self.wait(active=0)

    def test_denials_precede_dns_credentials_upstream_slots_and_both_charges(self):
        self.desk.handle('update', dict(ids=[self.access], provider='Alpha West', limit_mb=1))
        self.desk.handle('provider-budget', dict(storage='session', provider='Alpha West',
                                                period='day', limit_bytes=2500, confirm=True))
        before = self.connect(save_traffic=True, media_domains=[MEDIA.upper() + '.', 'xn--bcher-kva.example'])
        self.assertEqual((before['media_domain_count'], before['media_blocked']), (2, 0))
        denied = [get('/asset.' + suffix + '?key=' + CANARY) for suffix in
                  ('JpG', 'png', 'webp', 'AVIF', 'svg', 'gif', 'mp4', 'webm', 'm3u8', 'mp3', 'woff2', 'ttf')]
        denied += [get('/image%2Ejp%67'), get('/index', MEDIA), get('?q=/text', MEDIA + ':8080'),
                   tunnel(MEDIA), socks(MEDIA.upper() + '.'), socks('xn--bcher-kva.example')]
        with patch.object(self.listener.gateway, '_read_access') as auth, \
                patch.object(self.listener.gateway.pool, 'reserve') as reserve:
            for request in denied:
                self.refused(request)
            auth.assert_not_called()
            reserve.assert_not_called()
        self.resolve.assert_not_awaited()
        observed = self.desk.handle('list', {})['listener']
        self.assertEqual(observed, dict(before, media_blocked=len(denied)))
        self.assertEqual(self.listener.total_bytes(), 0)
        snapshot = self.listener.gateway.traffic_snapshot()
        self.assertEqual(snapshot['total']['requests'], 0)
        self.assertEqual(snapshot['recent'], [])
        for private in (MEDIA, CANARY, 'service.invalid', 'private-password'):
            self.assertNotIn(private, json.dumps([snapshot, observed]).lower())
        self.desk.handle('disconnect', {})
        for statement in self.desk._db['session'].iterdump():
            self.assertNotIn(CANARY, statement)
            self.assertNotIn(MEDIA, statement.lower())

    def test_no_inference_from_query_or_tunnel_names_and_exact_domains_only(self):
        self.connect(save_traffic=True, media_domains=[MEDIA])
        for request in (get('/item?download=/movie.mp4'), get('/foo.jpg/index'), get('/file.jpg.html'),
                        get('/index.js'), get('/index', 'child.' + MEDIA), tunnel('other.' + MEDIA),
                        tunnel('site.jpg'), socks('site.woff2'), socks('not' + MEDIA)):
            with self.subTest(request=request):
                self.forwarded(request)
        self.assertEqual(self.listener.info()['media_blocked'], 0)
        self.assertGreater(self.listener.total_bytes(), 0)

    def test_denial_never_waits_behind_an_active_provider_slot(self):
        self.desk.handle('provider-limits', dict(limits={'Alpha West': 1}))
        self.connect(save_traffic=True)
        with self.send(get('/document')) as first, self.upstream.accept()[0] as upstream:
            upstream.settimeout(3)
            self.assertTrue(upstream.recv(2048).startswith(b'GET '))
            self.wait(active=1)
            self.refused(get('/movie.webm'))
            self.wait(active=1, queued=0)
            self.assertEqual(self.resolve.await_count, 1)
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
            self.assertIn(b' 200 ', first.recv(1024))

    def test_default_and_reconnect_are_unfiltered_and_controls_still_work(self):
        self.assertNotIn('save_traffic', self.connect())
        self.forwarded(get('/x.png'))
        self.desk.handle('disconnect', {})
        self.connect(save_traffic=True)
        self.refused(get('/x.png'))
        self.forwarded(tunnel(MEDIA))
        for route in ('/status', '/metrics'):
            with self.send(f'GET {route} HTTP/1.1\r\n\r\n'.encode()) as client:
                self.assertIn(b' 200 ', client.recv(1024))
        self.assertEqual(self.listener.info()['media_blocked'], 1)
        self.desk.handle('disconnect', {})
        info = self.connect(save_traffic=False, media_domains=[])
        self.assertFalse({'save_traffic', 'media_domain_count', 'media_blocked'}.intersection(info))
        self.forwarded(get('/x.png'))

    def test_refuse_malformed_input_as_one_unit_before_creating_a_listener_or_usage(self):
        bad = (None, '', 'localhost', '*.example.org', '127.1', '127.0.0.1', '::1', '[::1]', 'a..b',
               'bad_underscore.org', 'site.example:8080', 'a.b/path', 'a.b?token=' + CANARY,
               'user:secret@media.example.org', 'тест.example', 'https://media.example.org',
               'example.org ', 'x' * 64 + '.test', 'bad%20name.org', '0x7f.0x1', 123)
        for option in (dict(save_traffic=1), dict(save_traffic='true'), dict(media_domains=[MEDIA]),
                       dict(save_traffic=True, media_domains=MEDIA), dict(save_traffic=True, media_domains=None),
                       dict(save_traffic=True, media_domains=[MEDIA, MEDIA.upper() + '.']),
                       dict(save_traffic=True, media_domains=[f'x{i}.example' for i in range(101)]),
                       *(dict(save_traffic=True, media_domains=[MEDIA, host]) for host in bad)):
            with self.subTest(option=option), self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.connect(**option)
            self.assertIsNone(self.desk.listener)
        self.assertFalse(self.desk._db['session'].execute(
            "SELECT name FROM sqlite_master WHERE name='private_gateway_usage'").fetchone())
        self.resolve.assert_not_awaited()

    def test_desktop_connect_returns_only_counts_and_refuses_bad_domains(self):
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(self.home)))
        self.desk = server.app.personal
        self.desk._factory = lambda: None
        self.access = self.add('Example', 'user')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(self.access)
            self.desk.worker.join(3)
        endpoint = '/api/personal/connect'
        body = dict(ids=[self.access], confirm=True, save_traffic=True, media_domains=[MEDIA])
        self.assertEqual(server.client.post(endpoint, json=body, headers={'X-Workbench-Token': ''}).status_code, 403)
        bad = server.client.post(endpoint, json=dict(body, media_domains=[MEDIA + '/' + CANARY]))
        self.assertEqual((bad.status_code, bad.json()['code']), (400, 'invalid_request'))
        response = server.client.post(endpoint, json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertTrue(response.json()['listener']['save_traffic'])
        self.listener = self.desk.listener
        self.refused(tunnel(MEDIA))
        result = server.client.post('/api/personal/list', json={})
        self.assertEqual(result.json()['listener']['media_blocked'], 1)
        for private in (MEDIA, CANARY, 'private-password'):
            self.assertNotIn(private, bad.text + response.text + result.text)
