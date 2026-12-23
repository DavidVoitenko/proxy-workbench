"""Personal gateway compiled domain blocklist: review, opt-in pinning, filtering and limits."""
from contextlib import closing
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.proxies.own import desk as personal, blocklist as personal_blocklist, check as personal_check
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.own import test_personal_gateway_limits as fixture
from tests.proxies.own.test_provider_limits import PASSED
from tests.support.web_support import ServerFixture


EXACT_BLOCKED = 'tracker.example.test'
WILD_PARENT = 'ads.example.test'
WILD_BLOCKED = 'sub.ads.example.test'
EXCEPT_EXACT = 'ok.ads.example.test'
EXCEPT_EXACT_CHILD = 'deep.ok.ads.example.test'
EXCEPT_WILD_CHILD = 'a.safe.ads.example.test'
IDN_BLOCKED = 'xn--bcher-kva.example'
ALLOWED_HOST = 'service.invalid'
CANARY = 'sensitive-blocklist-canary'
IPV4_LITERAL = '93.184.216.34'
IPV6_LITERAL = '2606:4700:ffff::1'

DOCUMENT = {
    'schema': 1,
    'kind': 'proxy-workbench-domain-blocklist',
    'block': [
        EXACT_BLOCKED,
        IDN_BLOCKED,
        '*.ads.example.test',
    ],
    'exceptions': [
        EXCEPT_EXACT,
        '*.safe.ads.example.test',
    ],
}


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def get(path, host=ALLOWED_HOST):
    return f'GET http://{host}{path} HTTP/1.1\r\nHost: {host}\r\n\r\n'.encode()


def tunnel(host, port=443):
    target = f'[{host}]:{port}' if ':' in host and not host.startswith('[') else f'{host}:{port}'
    return f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n'.encode()


def socks_domain(host, port=443):
    encoded = host.encode('ascii')
    return b'\x05\x01\x00\x05\x01\x00\x03' + bytes([len(encoded)]) + encoded + port.to_bytes(2, 'big')


def socks_ip(address, port=443):
    ip = ipaddress.ip_address(address)
    atyp = b'\x01' if ip.version == 4 else b'\x04'
    return b'\x05\x01\x00\x05\x01\x00' + atyp + ip.packed + port.to_bytes(2, 'big')


class PersonalBlocklistTests(unittest.TestCase):
    def setUp(self):
        fixture.ListenerLimits.setUp(self)
        personal_blocklist._clear_cache()
        self.addCleanup(personal_blocklist._clear_cache)
        self.blocklist_path = self.home / 'compiled-blocklist.json'
        self.raw_bytes = self._write_document(DOCUMENT)

    add = fixture.ListenerLimits.add
    check = fixture.ListenerLimits.check
    wait = fixture.ListenerLimits.wait

    def _write_document(self, doc, path=None):
        target = path or self.blocklist_path
        raw = (json.dumps(doc, indent=2) + '\n').encode('utf-8')
        target.write_bytes(raw)
        return raw

    def _env(self, path=None):
        value = os.fspath(self.blocklist_path if path is None else path)
        return patch.dict(os.environ, {personal_blocklist.ENV_NAME: value})

    def _unset_env(self):
        env = os.environ.copy()
        env.pop(personal_blocklist.ENV_NAME, None)
        return patch.dict(os.environ, env, clear=True)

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
        for secret in (EXACT_BLOCKED, WILD_BLOCKED, IDN_BLOCKED, ALLOWED_HOST, CANARY,
                       'private-password', str(self.home), self.blocklist_path.name):
            self.assertNotIn(secret.encode(), response)

    def forwarded(self, request, *, expect_line_prefix=None):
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
                expected = expect_line_prefix or request.split(b'\r\n', 1)[0]
                self.assertEqual(incoming.split(b'\r\n', 1)[0], expected)
                self.assertIn(b' 200 ', client.recv(4096))
        self.wait(active=0)

    def test_review_states_and_strict_body(self):
        with self._unset_env():
            self.assertEqual(self.desk.handle('blocklist-review', {}), {'state': 'disabled'})
        with patch.dict(os.environ, {personal_blocklist.ENV_NAME: ''}):
            self.assertEqual(self.desk.handle('blocklist-review', {}), {'state': 'disabled'})
        with self._env():
            reviewed = self.desk.handle('blocklist-review', {})
            self.assertEqual(reviewed, {
                'state': 'ready',
                'blocked': 3,
                'exceptions': 2,
                'digest': _sha256_bytes(self.raw_bytes),
            })
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.desk.handle('blocklist-review', {'path': str(self.blocklist_path)})
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.desk.handle('blocklist-review', {'unexpected': True})

    def test_review_unavailable_for_invalid_files_paths_symlinks_fifo_and_timeout(self):
        broken_dir = self.home / 'dir-not-file'
        broken_dir.mkdir()
        symlink_path = self.home / 'link.json'
        symlink_path.symlink_to(self.blocklist_path)
        fifo_path = self.home / 'fifo.json'
        if hasattr(os, 'mkfifo'):
            os.mkfifo(fifo_path)

        bad_files = []
        for name, content in (
            ('nul.json', b'{"schema":1}\x00'),
            ('utf8.json', b'\xff\xfe\x00'),
            ('bad-json.json', b'{not json'),
            ('dup-keys.json', b'{"schema":1,"schema":1,"kind":"proxy-workbench-domain-blocklist","block":[],"exceptions":[]}'),
            ('unsorted.json', json.dumps(dict(DOCUMENT, block=['z.example.test', 'a.example.test'])).encode()),
            ('covered.json', json.dumps(dict(DOCUMENT, block=['a.ads.example.test', '*.ads.example.test'])).encode()),
            ('bad-schema.json', json.dumps(dict(DOCUMENT, schema=2)).encode()),
            ('bad-kind.json', json.dumps(dict(DOCUMENT, kind='other')).encode()),
            ('nan.json', b'{"schema":1,"kind":"proxy-workbench-domain-blocklist","block":[NaN],"exceptions":[]}'),
        ):
            p = self.home / name
            p.write_bytes(content)
            bad_files.append(p)

        candidates = [
            'relative/blocklist.json',
            self.home / 'missing.json',
            broken_dir,
            symlink_path,
            *([fifo_path] if hasattr(os, 'mkfifo') else []),
            *bad_files,
        ]
        for candidate in candidates:
            with self.subTest(candidate=str(candidate)), self._env(candidate):
                personal_blocklist._clear_cache()
                reply = self.desk.handle('blocklist-review', {})
                self.assertEqual(reply, {'state': 'unavailable'})
                self.assertNotIn(str(self.home), json.dumps(reply))

        with self._env(), patch.object(personal_blocklist, 'MAX_BYTES', len(self.raw_bytes) - 1):
            personal_blocklist._clear_cache()
            self.assertEqual(self.desk.handle('blocklist-review', {}), {'state': 'unavailable'})

        with self._env(), patch.object(personal_blocklist, 'MAX_SECONDS', 0.0):
            personal_blocklist._clear_cache()
            self.assertEqual(self.desk.handle('blocklist-review', {}), {'state': 'unavailable'})

        # Transient timeout must not poison the cache once normal time limit returns.
        with self._env():
            self.assertEqual(self.desk.handle('blocklist-review', {})['state'], 'ready')

    def test_cached_parse_not_repeated_on_hot_path(self):
        with self._env(), patch.object(domain_blocklist.Blocklist, 'from_document',
                                       wraps=domain_blocklist.Blocklist.from_document) as parser:
            first = self.desk.handle('blocklist-review', {})
            second = self.desk.handle('blocklist-review', {})
            self.assertEqual(first, second)
            self.connect(blocklist_digest=first['digest'])
            self.assertEqual(parser.call_count, 1)
            self.refused(get('/x', EXACT_BLOCKED))
            self.forwarded(get('/y', ALLOWED_HOST))
            self.assertEqual(parser.call_count, 1)

    def test_opt_in_is_explicit_and_mismatch_causes_zero_reservations(self):
        self.desk.handle('update', dict(ids=[self.access], provider='Alpha West', limit_mb=1))
        self.desk.handle('provider-budget', dict(storage='session', provider='Alpha West',
                                                 period='day', limit_bytes=5000, confirm=True))

        # Without blocklist_digest, env blocklist does NOT activate (even if env file is broken).
        broken = self.home / 'broken.json'
        broken.write_bytes(b'{bad')
        with self._env(broken):
            info = self.connect()
            self.assertFalse({'blocklist_active', 'blocklist_blocked'}.intersection(info))
            self.forwarded(get('/a', EXACT_BLOCKED))
            self.desk.handle('disconnect', {})

        conn = self.desk._db['session']
        usage_before = conn.execute('SELECT COUNT(*) FROM private_gateway_usage').fetchone()[0]
        resolve_before = self.resolve.await_count

        # Reject any client-supplied path field.
        with self._env():
            digest = self.desk.handle('blocklist-review', {})['digest']
            for field in ('blocklist_path', 'path', 'file', 'blocklist'):
                with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                    self.connect(**{field: str(self.blocklist_path), 'blocklist_digest': digest})
                self.assertIsNone(self.desk.listener)

        # Bad/stale digests and changed/deleted/symlinked/disabled files must fail with blocklist_changed & zero holds.
        other_bytes = self._write_document(dict(DOCUMENT, block=['other.example.test']), self.home / 'other.json')
        other_digest = _sha256_bytes(other_bytes)
        bad_digests = (
            '0' * 64,
            digest.upper(),
            digest[:-1],
            digest + '0',
            None,
            123,
            other_digest,
        )
        with self._env():
            for bad in bad_digests:
                with self.subTest(bad=bad), self.assertRaisesRegex(personal.PersonalError, '^blocklist_changed$'):
                    self.connect(blocklist_digest=bad)
                self.assertIsNone(self.desk.listener)

            # Mutate file with identical size between review and connect.
            same_size = self.raw_bytes.replace(b'tracker.example.test', b'trackez.example.test')
            self.assertEqual(len(same_size), len(self.raw_bytes))
            self.blocklist_path.write_bytes(same_size)
            with self.assertRaisesRegex(personal.PersonalError, '^blocklist_changed$'):
                self.connect(blocklist_digest=digest)
            self.assertIsNone(self.desk.listener)

            # Replace with symlink or delete.
            self.blocklist_path.unlink()
            with self.assertRaisesRegex(personal.PersonalError, '^blocklist_changed$'):
                self.connect(blocklist_digest=digest)
            (self.home / 'target.json').write_bytes(self.raw_bytes)
            self.blocklist_path.symlink_to(self.home / 'target.json')
            with self.assertRaisesRegex(personal.PersonalError, '^blocklist_changed$'):
                self.connect(blocklist_digest=digest)

        with self._unset_env():
            with self.assertRaisesRegex(personal.PersonalError, '^blocklist_changed$'):
                self.connect(blocklist_digest=digest)

        self.assertEqual(conn.execute('SELECT COUNT(*) FROM private_holds').fetchone()[0], 0)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM private_gateway_usage').fetchone()[0], usage_before)
        self.assertIsNone(conn.execute('SELECT hold FROM private_provider_budget').fetchone()[0])
        self.assertEqual(self.resolve.await_count, resolve_before)

    def test_session_pins_immutable_snapshot_even_if_file_changes_or_disappears(self):
        with self._env():
            digest = self.desk.handle('blocklist-review', {})['digest']
            info = self.connect(blocklist_digest=digest)
        self.assertEqual((info['blocklist_active'], info['blocklist_blocked']), (True, 0))

        # Mutate and delete the file and clear env while connected; listener must keep original snapshot.
        self._write_document({'schema': 1, 'kind': 'proxy-workbench-domain-blocklist',
                              'block': [ALLOWED_HOST], 'exceptions': []})
        self.blocklist_path.unlink()
        with self._unset_env():
            self.refused(get('/1', EXACT_BLOCKED))
            self.forwarded(get('/2', EXCEPT_EXACT))
            self.forwarded(get('/3', ALLOWED_HOST))
            self.assertEqual(self.listener.info()['blocklist_blocked'], 1)

        # Reconnect without blocklist_digest restores unfiltered mode.
        self.desk.handle('disconnect', {})
        with self._unset_env():
            info2 = self.connect()
            self.assertFalse({'blocklist_active', 'blocklist_blocked'}.intersection(info2))
            self.forwarded(get('/4', EXACT_BLOCKED))

    def test_http_connect_socks5_exceptions_ip_literals_and_zero_leak_before_upstream(self):
        self.desk.handle('update', dict(ids=[self.access], provider='Alpha West', limit_mb=1))
        self.desk.handle('provider-budget', dict(storage='session', provider='Alpha West',
                                                 period='day', limit_bytes=5000, confirm=True))
        with self._env():
            digest = self.desk.handle('blocklist-review', {})['digest']
            before = self.connect(blocklist_digest=digest)
        self.assertEqual((before['blocklist_active'], before['blocklist_blocked']), (True, 0))

        denied = [
            b'GET http://service.invalid/ HTTP/1.1\r\nHost: tracker.example.test\r\n\r\n',
            b'GET http://service.invalid/ HTTP/1.1\r\nHost: service.invalid\r\nHost: service.invalid\r\n\r\n',
            b'CONNECT service.invalid:443 HTTP/1.1\r\nHost: tracker.example.test:443\r\n\r\n',
            get('/pixel?' + CANARY, EXACT_BLOCKED),
            get('/pixel', EXACT_BLOCKED.upper() + '.'),
            get('?q=' + CANARY, EXACT_BLOCKED + ':8080'),
            get('/ad', WILD_BLOCKED),
            get('/nested', EXCEPT_EXACT_CHILD),
            tunnel(EXACT_BLOCKED),
            tunnel(WILD_BLOCKED.upper() + '.'),
            tunnel(EXCEPT_EXACT_CHILD),
            socks_domain(EXACT_BLOCKED),
            socks_domain(WILD_BLOCKED),
            socks_domain(IDN_BLOCKED.upper() + '.'),
            socks_domain(EXCEPT_EXACT_CHILD),
        ]
        with patch.object(self.listener.gateway, '_read_access') as auth, \
                patch.object(self.listener.gateway.pool, 'reserve') as reserve:
            for request in denied:
                with self.subTest(request=request):
                    self.refused(request)
            auth.assert_not_called()
            reserve.assert_not_called()
        self.resolve.assert_not_awaited()

        observed = self.desk.handle('list', {})['listener']
        self.assertEqual(observed, dict(before, blocklist_blocked=len(denied)))
        self.assertEqual(self.listener.total_bytes(), 0)
        snapshot = self.listener.gateway.traffic_snapshot()
        self.assertEqual(snapshot['total']['requests'], 0)
        self.assertEqual(snapshot['recent'], [])

        # Allowed: exact exception, subdomain exception, unlisted parent of *.ads.example.test,
        # regular host, and IPv4/IPv6 literals across HTTP, CONNECT, SOCKS5.
        allowed = [
            get('?q=1/2', ALLOWED_HOST + ':8080'),
            get('/ok', EXCEPT_EXACT),
            tunnel(EXCEPT_EXACT),
            socks_domain(EXCEPT_EXACT),
            get('/cdn', EXCEPT_WILD_CHILD),
            socks_domain(EXCEPT_WILD_CHILD),
            get('/parent', WILD_PARENT),
            tunnel(WILD_PARENT),
            get('/ip4', IPV4_LITERAL),
            tunnel(IPV4_LITERAL),
            tunnel(IPV6_LITERAL),
            socks_ip(IPV4_LITERAL),
            socks_ip(IPV6_LITERAL),
        ]
        for request in allowed:
            with self.subTest(allowed=request):
                self.forwarded(request)
        self.assertEqual(self.listener.info()['blocklist_blocked'], len(denied))
        self.assertGreater(self.listener.total_bytes(), 0)

        for route in ('/status', '/metrics'):
            with self.send(f'GET {route} HTTP/1.1\r\n\r\n'.encode()) as client:
                self.assertIn(b' 200 ', client.recv(1024))

        dumped = json.dumps([snapshot, observed, self.listener.info()]).lower()
        for secret in (EXACT_BLOCKED, WILD_BLOCKED, EXCEPT_EXACT, IDN_BLOCKED, CANARY,
                       'private-password', str(self.home).lower(), self.blocklist_path.name):
            self.assertNotIn(secret, dumped)
        self.desk.handle('disconnect', {})
        for statement in self.desk._db['session'].iterdump():
            for secret in (EXACT_BLOCKED, WILD_BLOCKED, EXCEPT_EXACT, CANARY):
                self.assertNotIn(secret, statement.lower())

    def test_denial_never_waits_behind_an_active_provider_slot(self):
        self.desk.handle('provider-limits', dict(limits={'Alpha West': 1}))
        with self._env():
            digest = self.desk.handle('blocklist-review', {})['digest']
            self.connect(blocklist_digest=digest)
        with self.send(get('/page', ALLOWED_HOST)) as first, self.upstream.accept()[0] as upstream:
            upstream.settimeout(3)
            self.assertTrue(upstream.recv(2048).startswith(b'GET '))
            self.wait(active=1)
            self.refused(get('/ad', EXACT_BLOCKED))
            self.wait(active=1, queued=0)
            self.assertEqual(self.resolve.await_count, 1)
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
            self.assertIn(b' 200 ', first.recv(1024))

    def test_compatibility_with_save_traffic_and_single_counting(self):
        with self._env():
            digest = self.desk.handle('blocklist-review', {})['digest']
            info = self.connect(blocklist_digest=digest, save_traffic=True,
                                media_domains=[EXACT_BLOCKED, 'media.example.org'])
        self.assertTrue(info['blocklist_active'])
        self.assertTrue(info['save_traffic'])
        self.assertEqual((info['blocklist_blocked'], info['media_blocked']), (0, 0))

        # Overlap: blocked by domain blocklist AND media_domains/suffix -> counted ONCE (in blocklist_blocked).
        self.refused(get('/banner.jpg', EXACT_BLOCKED))
        self.refused(socks_domain(EXACT_BLOCKED))
        state = self.listener.info()
        self.assertEqual((state['blocklist_blocked'], state['media_blocked']), (2, 0))

        # Blocklist exception does NOT bypass MediaFilter.
        self.refused(get('/video.mp4', EXCEPT_EXACT))
        self.refused(get('/hero.png', ALLOWED_HOST))
        self.refused(tunnel('media.example.org'))
        state = self.listener.info()
        self.assertEqual((state['blocklist_blocked'], state['media_blocked']), (2, 3))

        # Allowed non-media on excepted and ordinary hosts forwards cleanly.
        self.forwarded(get('/api/data', EXCEPT_EXACT))
        self.forwarded(get('/api/data', ALLOWED_HOST))
        self.assertGreater(self.listener.total_bytes(), 0)

    def test_desktop_api_review_connect_and_status(self):
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(self.home)))
        self.desk = server.app.personal
        self.desk._factory = lambda: None
        self.access = self.add('Alpha West', 'user')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(self.access)
            self.desk.worker.join(3)

        self.assertEqual(server.client.post('/api/personal/blocklist-review', json={},
                                            headers={'X-Workbench-Token': ''}).status_code, 403)
        with self._unset_env():
            disabled = server.client.post('/api/personal/blocklist-review', json={})
            self.assertEqual((disabled.status_code, disabled.json()), (200, {'state': 'disabled'}))
            self.assertEqual(disabled.headers['cache-control'], 'no-store')

        with self._env():
            bad_review = server.client.post('/api/personal/blocklist-review',
                                            json={'path': str(self.blocklist_path)})
            self.assertEqual((bad_review.status_code, bad_review.json()['code']), (400, 'invalid_request'))

            review = server.client.post('/api/personal/blocklist-review', json={})
            self.assertEqual(review.status_code, 200)
            self.assertEqual(review.headers['cache-control'], 'no-store')
            digest = review.json()['digest']
            self.assertEqual(review.json(), {
                'state': 'ready',
                'blocked': 3,
                'exceptions': 2,
                'digest': _sha256_bytes(self.raw_bytes),
            })

            stale = server.client.post('/api/personal/connect',
                                       json=dict(ids=[self.access], confirm=True, blocklist_digest='a' * 64))
            self.assertEqual((stale.status_code, stale.json()['code']), (400, 'blocklist_changed'))

            bad_path = server.client.post('/api/personal/connect',
                                          json=dict(ids=[self.access], confirm=True,
                                                    blocklist_path=str(self.blocklist_path),
                                                    blocklist_digest=digest))
            self.assertEqual((bad_path.status_code, bad_path.json()['code']), (400, 'invalid_request'))

            connected = server.client.post('/api/personal/connect',
                                           json=dict(ids=[self.access], confirm=True, blocklist_digest=digest))
            self.assertEqual(connected.status_code, 200)
            self.assertEqual(connected.headers['cache-control'], 'no-store')
            self.assertTrue(connected.json()['listener']['blocklist_active'])
            self.listener = self.desk.listener

            self.refused(tunnel(EXACT_BLOCKED))
            status = server.client.post('/api/personal/listener-status', json={})
            self.assertEqual(status.status_code, 200)
            self.assertEqual(status.json()['listener']['blocklist_blocked'], 1)
            for secret in (EXACT_BLOCKED, WILD_BLOCKED, EXCEPT_EXACT, str(self.home), self.blocklist_path.name,
                           'private-password'):
                self.assertNotIn(secret, review.text + stale.text + bad_path.text + connected.text + status.text)
