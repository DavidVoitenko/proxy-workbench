"""One disposable encrypted account, a synthetic PAC and loopback sockets only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import hashlib
from io import StringIO
import json
import select
import socket
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.proxies.own import test_broker_serve168 as fixture


@unittest.skipUnless(file_vault.supported(), 'file vault support required')
class PersonalPAC(unittest.TestCase):
    free_port = staticmethod(fixture.Serve.free_port)
    command = fixture.Serve.command

    def setUp(self):
        fixture.Serve.setUp(self)
        self.file = self.data / 'synthetic.pac'
        self.address = ('127.0.0.1', self.port)
        self.proxy = f'private.invalid:{self.upstream.getsockname()[1]}'
        self.condition = 'dnsDomainIs(name, ".owned.example")'
        self.rule = f'if ({self.condition}) return "PROXY {self.proxy}";'

    def options(self, rule=None, *, host='app.owned.example', approved=None, pin=None):
        raw = ('\ufefffunction FindProxyForURL(link, name) {\r\n'
               + (self.rule if rule is None else rule) + '\r\n}').encode()
        self.file.write_bytes(raw)
        return ['--pac', str(self.file), '--confirm-sha256', pin or hashlib.sha256(raw).hexdigest(),
                '--approved-proxy', approved or 'http://' + self.proxy, '--confirm-owned-host', host]

    def test_preview_confirms_file_account_without_binding_or_resolving(self):
        with patch.object(personal.PersonalDesk, '_open_listener') as start, \
                patch.object(personal_check, 'resolve_address') as resolve:
            result = self.command(*self.select, *self.options(), '--preview-pac',
                                  '--confirm-owned-host', 'two.owned.example')
            self.assertFalse(result['applied'])
            self.assertTrue(result['upstream_pinned'])
            self.assertEqual(result['pac_sha256'], hashlib.sha256(self.file.read_bytes()).hexdigest())
            self.assertEqual(result['rows'], [dict(position=i, rule_line=2, action='allow') for i in (1, 2)])
            self.assertNotIn('owned.example', str(result))
            self.assertNotIn('private.invalid', str(result))
            start.assert_not_called()
            resolve.assert_not_called()

    def test_partial_or_mixed_flags_cannot_open_an_unrestricted_listener(self):
        opts = self.options()
        for args in (opts[:2], opts[2:], opts[:-2], [*opts, *opts[4:6]], [*opts, '--confirm-udp'],
                     [*opts, '--confirm-dns'], [*opts, *opts[-2:]], ['--preview-pac']):
            self.command(*self.select, *args, error='invalid_arguments')
        self.command('--list-accounts', *opts, error='invalid_arguments')

    def test_refusals_even_in_unreachable_branches(self):
        for changes, error in (
                (dict(host='elsewhere.example'), 'no_matching_rule'),
                (dict(host='*.owned.example'), 'unsupported_destination_name'),
                (dict(host='127.0.0.1'), 'unsupported_destination_name'),
                (dict(pin='0' * 64), 'pac_pin_mismatch'),
                (dict(approved='https://' + self.proxy), 'proxy_not_approved'),
                (dict(rule=self.rule + ' if(false) return "DIRECT";'), 'direct_not_allowed'),
                (dict(rule=self.rule + ' return "PROXY other.example:80";'), 'proxy_not_approved'),
                (dict(rule=self.rule.replace(self.condition, 'shExpMatch(link, "*")')),
                 'pac_url_condition_forbidden'),
                (dict(rule=self.rule.replace(self.condition, 'isResolvable(name)')), 'unsupported_function')):
            with self.subTest(error=error), patch.object(personal.PersonalDesk, '_open_listener') as start:
                self.command(*self.select, *self.options(**changes), error=error)
                start.assert_not_called()

    @contextmanager
    def serving(self, *, seconds=10, error=None):
        ready = threading.Event()

        class Output(StringIO):
            def flush(self):
                if 'http://127.0.0.1' in self.getvalue():
                    ready.set()

        output, errors = Output(), StringIO()
        args = [*self.args, *self.select, *self.options(), '--port', str(self.port), '--seconds', str(seconds)]
        with (patch.object(personal_check, 'resolve_address', return_value='127.0.0.1') as resolver,
              patch.object(sys, 'stdin', StringIO(fixture.PASSWORD+'\n')), redirect_stdout(output),
              redirect_stderr(errors), ThreadPoolExecutor(max_workers=1) as pool):
            result = pool.submit(__main__.main, args)
            self.assertTrue(ready.wait(5), errors.getvalue())
            self.assertEqual(output.getvalue(), f'http://127.0.0.1:{self.port}\n')
            yield resolver
            self.assertEqual(result.result(timeout=4), 2 if error else 0)
            self.assertEqual(json.loads(errors.getvalue()) if error else errors.getvalue(),
                             dict(error=error) if error else '')
        with self.assertRaises(OSError):
            socket.create_connection(self.address, timeout=1).close()

    def test_only_exact_connect_and_revocation_of_active_tunnel(self):
        with self.serving(error='pac_changed') as resolver:
            for request, header in (
                    ('CONNECT other.owned.example:443', 'other.owned.example'),
                    ('CONNECT app.owned.example:443', 'wrong.example'),
                    ('CONNECT app.owned.example:444', 'app.owned.example:444'),
                    ('CONNECT app.owned.example:443', 'app.owned.example\r\nHost: app.owned.example'),
                    ('GET http://app.owned.example:443/x', 'app.owned.example:443')):
                with socket.create_connection(self.address, timeout=2) as client:
                    client.sendall(f'{request} HTTP/1.1\r\nHost: {header}\r\n\r\n'.encode())
                    self.assertTrue(client.recv(1024).startswith(b'HTTP/1.1 403'))
            with socket.create_connection(self.address, timeout=2) as client:
                client.sendall(b'\x05\x01\x00')
                self.assertEqual(client.recv(2), b'\x05\x00')
                client.sendall(b'\x05\x01\x00\x03\x11app.owned.example\x01\xbb')
                self.assertEqual(client.recv(2), b'\x05\x02')
            resolver.assert_not_awaited()
            with socket.create_connection(self.address, timeout=3) as client:
                client.sendall(b'CONNECT app.owned.example:443 HTTP/1.1\r\nHost: app.owned.example:443\r\n\r\n')
                with self.upstream.accept()[0] as upstream:
                    upstream.settimeout(3)
                    with upstream.makefile('rb') as lines:
                        self.assertEqual(lines.readline(), b'CONNECT app.owned.example:443 HTTP/1.1\r\n')
                        self.assertEqual(lines.readline(), b'Host: app.owned.example:443\r\n')
                        self.assertTrue(lines.readline().lower().startswith(b'proxy-authorization: basic '))
                        self.assertEqual(lines.readline(), b'\r\n')
                        upstream.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                        self.assertTrue(client.recv(1024).startswith(b'HTTP/1.1 200'))
                        client.sendall(b'marker')
                        self.assertEqual(lines.read(6), b'marker')
                        self.file.write_bytes(self.file.read_bytes() + b' ')
                        for sock in (client, upstream):
                            try:
                                self.assertEqual(sock.recv(1), b'')
                            except ConnectionResetError:
                                pass
            resolver.assert_awaited_once()
            self.assertEqual(resolver.await_args.args[0].canonical, 'http://' + self.proxy)

    def test_change_during_upstream_lookup_never_sends_a_handshake(self):
        def change(endpoint):
            self.file.rename(self.file.with_suffix('.revoked'))
            return '127.0.0.1'

        with self.serving(error='pac_changed') as resolver:
            resolver.side_effect = change
            with socket.create_connection(self.address, timeout=3) as client:
                client.sendall(b'CONNECT app.owned.example:443 HTTP/1.1\r\nHost: app.owned.example\r\n\r\n')
                try:
                    self.assertFalse(client.recv(1024).startswith(b'HTTP/1.1 200'))
                except ConnectionResetError:
                    pass
            resolver.assert_awaited_once()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    def test_expiry(self):
        with self.serving(seconds=1) as resolver:
            resolver.assert_not_awaited()
