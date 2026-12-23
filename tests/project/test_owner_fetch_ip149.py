"""Exit address reported by the configured service, via the loopback TLS fixture."""
import os
import unittest
from unittest.mock import patch

from tests.proxies.providers import test_exit_sample_tls as tls_fixture
from tests.sites import test_owner_fetch_integrated as integrated


_HEADER = 'X-Workbench-Client-IP'
_ENV = 'PROXY_WORKBENCH_FETCH_EXIT_IP'
_BASE = dict(status=200, headers={'content-type': 'text/plain'}, body_base64='T0s=', bytes=2)


class _Origin(tls_fixture._QuietHandler):
    def do_GET(self):
        with self.server.lock:
            self.server.requests.append((self.path, dict(self.headers)))
        self.send_response(self.server.status)
        for value in self.server.addresses:
            self.send_header(_HEADER, value)
        self.send_header('X-Forwarded-For', '192.0.2.99')
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', '2')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(b'OK')


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class OwnerFetchIP(unittest.TestCase):
    post = integrated.LiveGroupFetch.post

    def start(self, setting='1'):
        self.enterContext(patch.dict(os.environ))
        if setting is None:
            os.environ.pop(_ENV, None)
        else:
            os.environ[_ENV] = setting
        self.enterContext(patch.object(tls_fixture, '_EchoHandler', _Origin))
        integrated.LiveGroupFetch.setUp(self)
        self.server.status = 200
        self.server.addresses = ['192.0.2.20']

    def test_owner_permission_is_required_at_startup(self):
        self.start(None)
        os.environ[_ENV] = '1'
        denied = self.post(include_exit_ip=True)
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.json(), {'code': 'scope_refused'})
        self.assertFalse(self.server.tunnels)
        self.assertEqual(self.post().json(), _BASE)

    def test_explicit_caller_opt_in_and_per_response_source(self):
        self.start()
        self.assertEqual(self.post().json(), _BASE)
        for raw, expected in [('192.0.2.20', '192.0.2.20'), ('2001:DB8:0::2', '2001:db8::2')]:
            self.server.addresses = [raw]
            reply = self.post(include_exit_ip=True)
            self.assertEqual(reply.headers['cache-control'], 'no-store')
            self.assertEqual(reply.json(), dict(_BASE, exit_ip=expected,
                                                exit_ip_source='response_header:x-workbench-client-ip'))
        self.assertEqual(self.post(include_exit_ip=False).json(), _BASE)
        self.assertEqual(len(self.server.tunnels), 4)
        self.assertEqual([path for path, _ in self.server.requests], ['/ready'] * 4)
        for _, fields in self.server.requests:
            self.assertNotIn(_HEADER.lower(), {name.lower() for name in fields})
        for path in (self.home / 'desktop').rglob('*'):
            if path.is_file():
                data = path.read_bytes()
                for address in (b'192.0.2.20', b'2001:db8::2', b'2001:DB8:0::2'):
                    self.assertFalse(address in data, path.name)

    def test_invalid_or_missing_address_does_not_replace_the_response(self):
        self.start()
        cases = [[], [''], ['192.0.2.20', '192.0.2.20'], ['192.0.2.1, 192.0.2.2'],
                 ['192.0.2.256'], ['192.0.2.20:443'], ['[2001:db8::1]'], ['fe80::a%en0'], ['private']]
        for values in cases:
            with self.subTest(values=values):
                self.server.addresses = values
                self.assertEqual(self.post(include_exit_ip=True).json(), _BASE)
        self.assertEqual(len(self.server.requests), len(cases))
        self.assertEqual(len(self.server.tunnels), len(cases))

    def test_scope_and_type_checked_before_connect(self):
        self.start()
        for value in (1, 0, 'true', None, [_HEADER]):
            self.assertEqual(self.post(include_exit_ip=value).status_code, 400)
        self.assertEqual(self.post(include_exit_ip=True, url=self.target + '/else').status_code, 403)
        self.assertEqual(self.post(include_exit_ip=True, retries=1).status_code, 400)
        self.assertEqual(self.desktop.client.post('/api/fetch', headers={'X-Workbench-Token': ''},
                                                 json=dict(self.body, include_exit_ip=True)).status_code, 403)
        self.assertFalse(self.server.tunnels)

    def test_refusal_suppresses_ip_and_keeps_pause(self):
        self.start()
        self.server.status = 429
        self.assertEqual(self.post(include_exit_ip=True).json(), dict(status=429, headers={}, body_base64='', bytes=0))
        self.assertEqual(self.post(include_exit_ip=True).json(), {'code': 'service_pause'})
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(len(self.server.tunnels), 1)
