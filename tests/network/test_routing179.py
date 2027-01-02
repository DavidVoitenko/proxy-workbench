"""Private GUI routing with real group ports and two non-forwarding loopback exits."""
import json
import os
from pathlib import Path
import socket
import socketserver
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network import route_listener
from proxy_workbench.desktop.updates import version_notice
from tests.support import web_support
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_ports import free_port


class ClientRoutes(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.visits = []
        exits = [self.exit(value) for value in (b'A', b'B')]
        write_export(self.home, exits)
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        first = second = free_port()
        while second == first:                              # The system may offer the same one twice.
            second = free_port()
        self.groups = [self.post('save', name=name, port=port, members=[proxy])['groups'][-1]
                       for name, port, proxy in zip('AB', (first, second), exits)]
        first, second = [group['id'] for group in self.groups]
        self.post('policy-set', id=second, policy=dict(schema=1, rules=[
            dict(match='second.example.test', action='allow')]))
        for group in self.groups:
            self.post('start', id=group['id'])
        self.rules = [
            dict(match='denied.example.test', action='block'),
            dict(match='second.example.test', action='group', group=second),
            dict(match='restricted.example.test', action='group', group=second),
            dict(match='*.example.test', action='group', group=first)]
        self.args = dict(id=first, target='https://second.example.test/path', own_targets=True,
                         approved_group=[f"{g['id']}:{g['port']}" for g in self.groups],
                         approved_local=[], approved_direct=[], approved_address={},
                         policy=json.dumps(dict(schema=1, rules=self.rules)))

    def exit(self, marker):
        visits = self.visits

        class Echo(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(4)
                head = []
                while (line := self.rfile.readline()) not in (b'\r\n', b''):
                    head.append(line)
                visits.append((marker, head))
                self.wfile.write(b'HTTP/1.1 200 OK\r\n\r\n')
                while data := self.connection.recv(4096):
                    for _ in range(12 if data == b'slowly' else 0):
                        self.wfile.write(marker)
                        time.sleep(.1)
                    self.wfile.write(marker + data)

        server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Echo)
        thread = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return 'http://127.0.0.1:%d' % server.server_address[1]

    def post(self, action, error=None, **fields):
        response = self.server.client.post('/api/group-ports', json=dict(action=action, **fields))
        self.assertEqual(response.status_code, 400 if error else 200, response.text[:200])
        if error:
            self.assertEqual(response.json()['code'], error)
        self.assertNotIn('example.test', response.text)
        self.assertNotIn('printer.local', response.text)
        return response.json()

    def start(self):
        review = self.post('router-preview', **self.args)
        self.assertEqual(self.visits, [])
        self.assertEqual(review['decision']['rule'], 2)
        started = self.post('router-start', **self.args, confirm=review['confirm'])
        self.router = started['router']
        self.assertEqual(self.router['host'], '127.0.0.1')
        self.assertNotIn(self.router['port'], [group['port'] for group in self.groups])
        self.assertEqual(self.server.client.get('/api/group-ports').json()['router'], self.router)
        return review['confirm']

    def connect(self, name, headers='', status=200, port=443):
        sock = self.enterContext(socket.create_connection(('127.0.0.1', self.router['port']), timeout=3))
        sock.sendall(f'CONNECT {name}:{port} HTTP/1.1\r\nHost: {name}:{port}\r\n{headers}\r\n'.encode())
        reply = sock.recv(4096)
        self.assertTrue(reply.startswith(f'HTTP/1.1 {status} '.encode()), reply)
        return sock

    def closed(self):
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', self.router['port']), timeout=1)

    def test_two_exits_default_deny_group_floor_headers_and_stop(self):
        confirm = self.start()
        self.post('router-start', 'router_active', **self.args, confirm=confirm)
        for host in ['denied.example.test', 'restricted.example.test', 'example.test', 'mail.google.com',
                     'localhost', '127.0.0.1', 'missing.test']:
            with self.subTest(host=host):
                self.connect(host, status=403)
        for header in ['Host: different.test', 'Content-Length: 4', 'Transfer-Encoding: chunked',
                       'Trailer: Host', ' Extra: value']:
            self.connect('second.example.test', header + '\r\n', status=400)
        self.assertEqual(self.visits, [])
        self.assertEqual(self.post('router-preview', **dict(self.args, target='restricted.example.test'))
                         ['decision']['reason'], 'group_refusal')
        for host, marker in [('Second.Example.Test.', b'B'), ('a.b.example.test', b'A')]:
            sock = self.connect(host, 'Proxy-Authorization: Basic c2FtcGxl\r\nCookie: sample\r\n')
            sock.sendall(b'sample')
            self.assertEqual(sock.recv(7), marker + b'sample')
            authority = host.lower().rstrip('.').encode() + b':443'
            self.assertEqual(self.visits[-1], (marker, [b'CONNECT ' + authority + b' HTTP/1.1\r\n',
                                                        b'Host: ' + authority + b'\r\n']))
        self.post('router-stop', 'confirmation_mismatch', session='old')
        self.post('router-stop', session=self.router['session'])
        self.assertEqual(sock.recv(1), b'')
        self.closed()
        self.assertNotIn('router', self.server.client.get('/api/group-ports').json())

    def test_a_long_download_outlasts_the_silence_of_its_client(self):
        self.enterContext(patch.object(route_listener, '_IDLE', .5))
        self.start()
        sock = self.connect('second.example.test')
        sock.sendall(b'slowly')
        received = b''
        while len(received) < 19 and (data := sock.recv(64)):
            received += data
        self.assertEqual(received, b'B' * 13 + b'slowly')
        self.assertEqual(sock.recv(1), b'')         # Nobody sends any more, so it ends.

    def test_approval_scope_restart_and_manager_shutdown(self):
        for changes, error in [
            (dict(own_targets=1), 'owner_approval_required'),
            (dict(approved_group=[]), 'group_approval_required'),
            (dict(host='127.0.0.1'), 'invalid_client_policy'),
            (dict(target='https://user@own.example.test'), 'invalid_target'),
        ]:
            self.post('router-preview', error, **dict(self.args, **changes))
        confirm = self.start()
        idle = self.enterContext(socket.create_connection(('127.0.0.1', self.router['port']), timeout=3))
        self.post('stop', id=self.args['id'])
        self.closed()
        self.assertEqual(idle.recv(1), b'')
        self.post('start', id=self.args['id'])
        self.post('router-start', 'confirmation_mismatch', **self.args, confirm=confirm)
        self.start()
        self.server.app.groups().close()
        self.closed()

    def test_no_retargeting_on_replaced_binding_or_changed_file(self):
        self.start()
        manager = self.server.app.groups()
        with patch.object(route_listener.Router, '_owned', return_value=False):
            self.connect('second.example.test', status=502)
        self.assertEqual(self.visits, [])
        manager.path.write_bytes(manager.path.read_bytes() + b' ')
        manager._router._thread.join(timeout=2)
        self.closed()
        self.assertEqual(self.visits, [])

    def test_direct_requires_separate_address_and_no_unapproved_dial(self):
        self.rules[:0] = [dict(match='printer.local', action='local-direct'),
                          dict(match='own.example.test', action='direct')]
        self.args.update(policy=json.dumps(dict(schema=1, rules=self.rules)),
                         approved_local=['printer.local'], approved_direct=['own.example.test'])
        self.post('router-preview', 'address_approval_required', **self.args)
        pins = {'printer.local':'192.168.8.9:8443', 'own.example.test':'93.184.216.34:443'}
        self.args['approved_address'] = pins
        for address in ['127.0.0.1:443', '169.254.169.254:443', '168.63.129.16:443', '10.0.0.1:443',
                        'example.test:443', '010.0.0.1:443', '93.184.216.34:0', '::1:443']:
            bad = dict(pins, **{'own.example.test': address})
            self.post('router-preview', 'address_approval_required', **dict(self.args, approved_address=bad))
        review = self.post('router-preview', **self.args)
        changed = dict(pins, **{'printer.local':'192.168.8.8:8443'})
        self.post('router-start', 'confirmation_mismatch', confirm=review['confirm'],
                  **dict(self.args, approved_address=changed))
        self.assertEqual(self.post('router-preview', **dict(self.args, target='printer.local:8443'))
                         ['decision']['action'], 'direct')
        self.assertEqual(self.post('router-preview', **dict(self.args, target='printer.local'))
                         ['decision']['reason'], 'unapproved_port')
        self.args.update(target='printer.local:8443')
        self.router = self.post('router-start', **self.args,
                                confirm=self.post('router-preview', **self.args)['confirm'])['router']
        with patch.object(route_listener.asyncio, 'open_connection', side_effect=OSError) as dial:
            self.connect('printer.local', status=403)
            self.connect('own.example.test', port=8443, status=403)
            dial.assert_not_called()
            self.connect('printer.local', port=8443, status=502)
            self.assertEqual(dial.await_args.args, ('192.168.8.9', 8443))
            self.connect('own.example.test', status=502)
            self.assertEqual(dial.await_args.args, ('93.184.216.34', 443))
            self.assertEqual(dial.await_count, 2)
        self.assertEqual(self.visits, [])

    def test_pac_token_cannot_start_router_and_no_unexpected_protocols(self):
        fields = {k:v for k,v in self.args.items() if k not in ('own_targets', 'approved_address')}
        pac = self.post('pac-preview', **fields)
        self.post('router-start', 'confirmation_mismatch', **self.args, confirm=pac['confirm'])
        self.start()
        self.post('save', 'duplicate_port', name='reserved', port=self.router['port'])
        for line in ['GET /status HTTP/1.1', 'CONNECT second.example.test HTTP/1.1',
                     'CONNECT user@second.example.test:443 HTTP/1.1',
                     'CONNECT second.example.test:443 HTTP/1.1\r\nHost: another.example.test:443']:
            with socket.create_connection(('127.0.0.1', self.router['port']), timeout=3) as sock:
                sock.sendall((line + '\r\n\r\n').encode())
                self.assertIn(b'400 Bad Request', sock.recv(256))
        self.assertEqual(self.visits, [])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_import_preview_start_and_stop(self):
        from playwright.sync_api import expect, sync_playwright

        runtime = self.enterContext(sync_playwright())
        flags = ['--disable-background-networking', '--disable-sync', '--disable-component-update',
                 '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server']
        browser = runtime.chromium.launch(channel='chrome', headless=True, args=flags)
        self.addCleanup(browser.close)
        ui = browser.new_page(locale='en-US', service_workers='block')
        ui.set_default_timeout(10000)
        url = f'http://127.0.0.1:{self.server.server.server_port}/'
        ui.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
        ui.goto(url + '#gateway')
        ui.locator('button.nav[data-tab=gateway]').click()
        ui.locator(f'[data-group-action="policy:{self.groups[0]["id"]}"]').click()
        panel = ui.locator('#group-ports details').filter(has_text='Client routes and PAC export')
        panel.locator('summary').click()
        panel.locator('input[type=file]').set_input_files(
            dict(name='client.json', mimeType='application/json', buffer=self.args['policy'].encode()))
        expect(panel.locator('li')).to_have_count(len(self.rules))
        for checkbox in panel.get_by_role('checkbox').all():
            checkbox.check()
        target = panel.get_by_label('Test domain, IP or URL')
        target.fill('denied.example.test')
        preview = panel.get_by_role('button', name='Preview CONNECT route')
        start = panel.get_by_role('button', name='Start CONNECT port')
        preview.click()
        expect(start).to_be_enabled()
        target.fill('second.example.test')
        expect(start).to_be_disabled()
        preview.click()
        expect(panel.get_by_role('status')).to_contain_text(f'127.0.0.1:{self.groups[1]["port"]}')
        start.click()
        stop = ui.get_by_role('button', name='Stop CONNECT port')
        expect(stop).to_be_visible()
        self.router = self.server.client.get('/api/group-ports').json()['router']
        self.assertIn(f'127.0.0.1:{self.router["port"]}', stop.locator('..').inner_text())
        sock = self.connect('second.example.test')
        sock.sendall(b'ui')
        self.assertEqual(sock.recv(3), b'Bui')
        stop.click()
        expect(stop).not_to_be_visible()
        self.closed()
