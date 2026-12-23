"""Synthetic loopback controller only. No real core, exits, URLs or proxies."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.controller import (PROVIDER_FILE, Controller, ControllerError, Counters, Peer,
                                            UpdateStatus)
from proxy_workbench.vpn.core import Bindings
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support import offline_guard


def exits(*hosts, source=Source.OWNER_APPROVED):
    return [parse_exit(f'http://PRIVATE-login:PRIVATE-password@{host}:8080', source=source) for host in hosts]


class FakeCore(BaseHTTPRequestHandler):
    """Mimics the documented contract of the pinned mihomo controller."""
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def reply(self, status, document=None, headers=()):
        body = b'' if document is None else (document if type(document) is bytes else
                                             json.dumps(document).encode())
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def handle_one(self, method):
        core = self.server.core
        length = int(self.headers.get('Content-Length') or 0)
        payload = self.rfile.read(length) if length else b''
        auth = self.headers.get('Authorization')
        core.requests.append((method, self.path, auth is not None, self.headers.get('Content-Length'), payload))
        if core.delay:
            time.sleep(core.delay)
        if core.redirect and auth is not None:
            return self.reply(302, headers=[('Location', f'http://127.0.0.1:{core.redirect}/version')])
        if auth != 'Bearer ' + core.secret and not (core.anonymous and auth is None):
            return self.reply(401, {'message': 'PRIVATE-core-message'})
        if method == 'GET' and self.path == '/version':
            return self.reply(200, core.version_body or {'meta': True, 'version': core.version})
        if self.path == '/providers/proxies/Approved':
            if method == 'GET':
                return self.reply(200, {'name': 'Approved', 'type': 'Proxy', 'vehicleType': 'File',
                                        'proxies': [{'name': n, 'type': 'Http', 'history': []}
                                                    for n in core.loaded]})
            if method == 'PUT':
                core.puts += 1
                if core.put_status(core.puts) != 204:
                    return self.reply(core.put_status(core.puts), {'message': 'PRIVATE-core-message'})
                document = json.loads((core.directory / PROVIDER_FILE).read_bytes())
                core.loaded = [p['name'] for p in document['proxies']] + core.extra(core.puts)
                return self.reply(204)
        if method == 'GET' and self.path == '/connections':
            return self.reply(200, {'downloadTotal': 2048, 'uploadTotal': 512, 'memory': 1,
                                    'connections': [{'metadata': {'host': 'PRIVATE-site.invalid'},
                                                     'chains': ['exit-PRIVATE']}]})
        return self.reply(404, {'message': 'PRIVATE-core-message'})

    def do_GET(self):
        self.handle_one('GET')

    def do_PUT(self):
        self.handle_one('PUT')


class Core:
    def __init__(self, directory, secret):
        self.directory, self.secret = directory, secret
        self.requests, self.loaded, self.puts = [], [], 0
        self.version, self.version_body = '1.19.35', None
        self.anonymous, self.delay, self.redirect = False, 0, None
        self.put_status = lambda n: 204
        self.extra = lambda n: []


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'requires POSIX private modes')
class ControllerTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_guard.offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        # A configured environment proxy must never be used.
        self.enterContext(patch.dict(os.environ, HTTP_PROXY='http://127.0.0.1:9', http_proxy='http://127.0.0.1:9',
                                     ALL_PROXY='socks5://127.0.0.1:9', NO_PROXY=''))
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pwb-ctl-')))
        self.dir.chmod(0o700)
        server = ThreadingHTTPServer(('127.0.0.1', 0), FakeCore)
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        port = server.server_port
        self.bindings = Bindings(port + 1 if port < 65535 else port - 1, port)
        self.core = server.core = Core(self.dir, self.bindings.secret)
        self.peers = []
        self.old = exits('old-a.invalid', 'old-b.invalid')
        self.write_file(self.old)
        self.core.loaded = self.names(self.old)

    def write_file(self, pool):
        path = self.dir / PROVIDER_FILE
        fd = os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(vpn_core.render_provider(pool).to_bytes())

    @staticmethod
    def names(pool):
        return ['exit-' + item.id for item in sorted(pool, key=lambda item: item.id)]

    def owner(self, peer):
        self.peers.append(peer)
        return True

    def controller(self, owner=None, **options):
        return Controller(self.bindings, self.dir, owner or self.owner, **options)

    def assertCode(self, code, call, *args, **kwargs):
        with self.assertRaises(ControllerError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn(self.bindings.secret, repr(caught.exception))
        self.assertNotIn('PRIVATE', json.dumps(caught.exception.public()))
        return caught.exception

    def test_verify_requires_anonymous_refusal_and_exact_version(self):
        controller = self.controller()
        self.assertIsNone(controller.verify())
        (m1, p1, a1, _, _), (m2, p2, a2, _, _) = self.core.requests
        self.assertEqual((m1, p1, a1, m2, p2, a2), ('GET', '/version', False, 'GET', '/version', True))
        self.assertEqual(self.peers[0].remote_port, self.bindings.control_port)
        self.assertEqual(len(self.peers), 2)
        self.assertNotIn(self.bindings.secret, repr(controller))
        self.core.version_body = {'version': '1.19.35'}
        controller.verify()
        for version in ('1.19.34', 'v1.19.36', 'PRIVATE-build', None, 119):
            self.core.version_body = {'version': version}
            self.assertCode('wrong_version', controller.verify)
        self.core.version_body = b'{"version":"1.19.35","version":"1.19.35"}'
        self.assertCode('unexpected_response', controller.verify)
        self.core.version_body = b'x' * (70 * 1024)
        self.assertCode('response_too_large', controller.verify)

    def test_anonymous_access_or_wrong_secret_is_refused(self):
        self.core.anonymous = True
        self.assertCode('auth_not_enforced', self.controller().verify)
        self.core.anonymous = False
        self.core.secret = 'PRIVATE-other-secret'
        self.assertCode('auth_rejected', self.controller().verify)

    def test_no_byte_is_sent_before_ownership_is_confirmed(self):
        def explode(peer):
            raise RuntimeError('PRIVATE')

        # Drain each refused socket before the next connection. The HTTP
        # fixture may not accept a burst of 16 immediately closed sockets
        # under load, and a partial request wouldn't reach its handler.
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            listener.settimeout(3)
            port = listener.getsockname()[1]
            self.bindings = Bindings(port + 1 if port < 65535 else port - 1, port)
            for owner in (lambda peer: False, lambda peer: 1, lambda peer: 'yes', explode):
                with self.subTest(owner=owner):
                    controller = self.controller(owner)
                    for call in (controller.verify, controller.provider_ids, controller.counters,
                                 lambda: controller.replace(exits('new.invalid'))):
                        self.assertCode('not_owned', call)
                        connection, _ = listener.accept()
                        with connection:
                            connection.settimeout(3)
                            self.assertEqual(connection.recv(1), b'')
        self.assertEqual(self.core.requests, [])
        self.assertEqual(self.core.loaded, self.names(self.old))
        with self.assertRaises(ControllerError):
            Controller(self.bindings, self.dir, None)

    def test_redirects_are_not_followed(self):
        self.core.redirect = 9
        self.assertCode('redirect_refused', self.controller().verify)
        self.assertEqual(len(self.core.requests), 2)

    def test_slow_controller_times_out(self):
        self.core.delay = 1.5
        start = time.monotonic()
        self.assertCode('timeout', self.controller(timeout=0.3).verify)
        self.assertLess(time.monotonic() - start, 1.4)

    def test_provider_ids_and_counters_without_connection_details(self):
        controller = self.controller()
        self.assertEqual(controller.provider_ids(), tuple(sorted(item.id for item in self.old)))
        counters = controller.counters()
        self.assertEqual(counters, Counters(512, 2048, 1))
        self.assertNotIn('PRIVATE', repr(counters) + json.dumps(counters.public()))
        for loaded in (['DIRECT'], [], self.names(self.old) * 2, ['exit-PRIVATE']):
            with self.subTest(loaded=loaded):
                self.core.loaded = loaded
                self.assertCode('unexpected_provider', controller.provider_ids)

    def test_replace_writes_atomically_and_checks_composition(self):
        new = exits('new-a.invalid', 'old-b.invalid', 'new-c.invalid')
        controller = self.controller()
        self.assertIs(controller.replace(new), UpdateStatus.APPLIED)
        self.assertEqual(self.core.loaded, self.names(new))
        self.assertEqual((self.dir / PROVIDER_FILE).read_bytes(), vpn_core.render_provider(new).to_bytes())
        self.assertEqual((self.dir / PROVIDER_FILE).stat().st_mode & 0o777, 0o600)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), [PROVIDER_FILE])
        put, = [r for r in self.core.requests if r[0] == 'PUT']
        self.assertEqual(put, ('PUT', '/providers/proxies/Approved', True, '0', b''))
        self.assertEqual({r[1] for r in self.core.requests},
                         {'/version', '/providers/proxies/Approved'})
        self.assertEqual(controller.provider_ids(), tuple(sorted(item.id for item in new)))
        # The same pool again changes nothing.
        self.assertIs(controller.replace(new), UpdateStatus.APPLIED)
        self.assertEqual(self.core.puts, 1)

    def test_refused_update_is_rolled_back_and_verified(self):
        previous = (self.dir / PROVIDER_FILE).read_bytes()
        cases = {
            'put_error': dict(put_status=lambda n: 500 if n == 1 else 204),
            'wrong_composition': dict(extra=lambda n: ['exit-' + 'f' * 64] if n == 1 else []),
            'auth_lost': dict(put_status=lambda n: 401 if n == 1 else 204),
        }
        for case, behaviour in cases.items():
            with self.subTest(case=case):
                self.core.puts = 0
                self.core.loaded = self.names(self.old)
                vars(self.core).update(behaviour)
                self.assertIs(self.controller().replace(exits('new.invalid')), UpdateStatus.ROLLED_BACK)
                self.assertEqual(self.core.puts, 2)
                self.assertEqual(self.core.loaded, self.names(self.old))
                self.assertEqual((self.dir / PROVIDER_FILE).read_bytes(), previous)
                self.assertEqual(sorted(p.name for p in self.dir.iterdir()), [PROVIDER_FILE])
                vars(self.core).update(put_status=lambda n: 204, extra=lambda n: [])

    def test_unconfirmed_rollback_is_reported(self):
        previous = (self.dir / PROVIDER_FILE).read_bytes()
        self.core.put_status = lambda n: 500
        self.assertCode('rollback_failed', self.controller().replace, exits('new.invalid'))
        self.assertEqual(self.core.puts, 2)
        self.assertEqual((self.dir / PROVIDER_FILE).read_bytes(), previous)

    def test_unknown_state_or_invalid_pool_changes_nothing(self):
        previous = (self.dir / PROVIDER_FILE).read_bytes()
        controller = self.controller()
        self.core.loaded = self.names(exits('elsewhere.invalid'))
        self.assertCode('state_mismatch', controller.replace, exits('new.invalid'))
        self.core.loaded = self.names(self.old)
        self.assertCode('unapproved_exit', controller.replace, exits('new.invalid', source=Source.IMPORT))
        self.assertCode('invalid_pool', controller.replace, [])
        self.assertEqual(self.core.puts, 0)
        self.assertEqual((self.dir / PROVIDER_FILE).read_bytes(), previous)

    def test_provider_file_and_directory_must_be_private(self):
        controller = self.controller()
        target = self.dir / PROVIDER_FILE
        target.chmod(0o644)
        self.assertCode('provider_file_invalid', controller.replace, exits('new.invalid'))
        target.chmod(0o600)
        other = Path(self.enterContext(tempfile.TemporaryDirectory()))
        moved = other / 'real.json'
        target.rename(moved)
        target.symlink_to(moved)
        self.assertCode('provider_file_invalid', controller.replace, exits('new.invalid'))
        target.unlink()
        moved.rename(target)
        self.dir.chmod(0o755)
        self.assertCode('untrusted_directory', controller.replace, exits('new.invalid'))
        self.assertCode('untrusted_directory', self.controller)
        self.dir.chmod(0o700)
        link = other / 'link'
        link.symlink_to(self.dir)
        for path in (link, 'relative', Path('/'), str(Path.home()), 42):
            with self.subTest(path=path):
                self.assertCode('untrusted_directory', Controller, self.bindings, path, self.owner)
        self.assertEqual(self.core.puts, 0)

    def test_constructor_accepts_only_session_bindings_and_a_pinned_version(self):
        self.assertCode('invalid_bindings', Controller, ('127.0.0.1', self.bindings.control_port),
                        self.dir, self.owner)
        for version in ('latest', '', None, '1.19'):
            self.assertCode('invalid_version_pin', Controller, self.bindings, self.dir, self.owner,
                            expected_version=version)
        for timeout in (0, 31, True, float('nan')):
            self.assertCode('invalid_timeout', Controller, self.bindings, self.dir, self.owner, timeout=timeout)
        self.controller(expected_version='v1.19.35').verify()
        self.assertIsInstance(self.peers[0], Peer)


if __name__ == '__main__':
    unittest.main()
