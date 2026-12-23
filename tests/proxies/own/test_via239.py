"""Two loopback hops and an independent TLS origin. No DNS or real credentials."""
import base64
import os
import socket
from socketserver import BaseRequestHandler, ThreadingTCPServer
import ssl
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import check as personal_check, history as personal_history
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as preview

PATH = '/api/personal/check-via'


def relay(reader, writer):
    try:
        while data := reader.recv(8192):
            writer.sendall(data)
    except OSError:
        pass
    finally:
        try:
            writer.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class Relay(BaseRequestHandler):
    def handle(self):
        server = self.server
        stream = self.request
        stream.settimeout(5)
        if server.context:
            stream = server.context.wrap_socket(stream, server_side=True)
        with stream:
            raw = b''
            while not raw.endswith(b'\r\n\r\n'):
                part = stream.recv(1)
                if not part or len(raw) > 8192:
                    return
                raw += part
            server.seen.append(raw)
            if not raw.startswith(server.prefix):
                return
            if server.next is None or server.reject:
                code = 503 if server.reject else 204
                stream.sendall(f'HTTP/1.1 {code} Response\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'.encode())
                return
            with socket.create_connection(server.next.server_address, timeout=5) as peer:
                stream.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                thread = threading.Thread(target=relay, args=(stream, peer), daemon=True)
                thread.start()
                relay(peer, stream)
                thread.join(5)


def prepare(case):
    ca = tls.issue('Temporary test root')
    context = ssl.create_default_context(cadata=tls.pem(ca).decode())
    case.enterContext(patch.object(proxytool, 'TLS', context))
    case.context = context

    def start(name, prefix, target=None):
        service = ThreadingTCPServer(('127.0.0.1', 0), Relay)
        case.addCleanup(service.server_close)
        service.seen, service.prefix, service.next, service.reject = [], prefix, target, False
        service.context = None
        if name:
            path = case.home / name
            pair = tls._leaf_cert(ca, name)
            path.write_bytes(tls.pem(pair) + tls.private_key(pair))
            service.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            service.context.load_cert_chain(path)
        thread = threading.Thread(target=service.serve_forever, args=(.02,), daemon=True)
        thread.start()
        case.addCleanup(thread.join, 2)
        case.addCleanup(service.shutdown)
        return service

    case.origin = start('owner.invalid', b'HEAD / HTTP/1.1\r\n')
    case.exit = start(None, b'CONNECT owner.invalid:443 HTTP/1.1\r\n', case.origin)
    case.entry = start('entry.invalid', b'CONNECT 93.184.216.35:8443 HTTP/1.1\r\n', case.exit)
    case.resolved = []

    async def resolve(endpoint, **options):
        case.resolved.append(endpoint.host)
        if endpoint.host != 'entry.invalid':
            raise AssertionError('only the first proxy can be resolved')
        return '127.0.0.1'

    case.enterContext(patch.object(personal_check, 'resolve_address', resolve))
    spec = f'https://user:test-pass@entry.invalid:{case.entry.server_address[1]}\nhttp://93.184.216.35:8443'
    ticket = case.desk.handle('preview', dict(text=spec))['ticket']
    rows = case.desk.handle('import', dict(ticket=ticket, storage='session', provider='Fixture'))['items']
    first, second = sorted(rows, key=lambda row: not row['auth'])
    now = time.time()
    conn = case.desk._db['session']
    assert personal_history.record(conn, first['id'], first['revision'], 'https://owner.invalid/status',
                                   'passed', 10., now)
    conn.execute("UPDATE personal SET status='passed',checked_at=? WHERE id=?", (now, first['id']))
    case.body = dict(ids=[first['id'], second['id']], expected_accesses=[['session', first['revision']],
                      ['session', second['revision']]], host='owner.invalid', confirm=True, confirm_owned=True,
                      keep_open=False)


class PrivateVia(unittest.TestCase):
    def setUp(self):
        preview.DesktopPreview.setUp(self)
        self.client = preview.DesktopPreview.start(self, False)
        prepare(self)

    def call(self, expected=200, **overrides):
        result = self.client.post(PATH, json=self.body | overrides)
        self.assertEqual(result.status_code, expected, result.text)
        for marker in ('test-pass', 'entry.invalid', '93.184.216.35'):
            self.assertNotIn(marker, result.text)
        self.assertIn('no-store', result.headers['cache-control'])
        return result.json()

    def test_probe_and_live_port_use_the_same_route(self):
        self.assertEqual(self.call(), dict(passed=True, http_status=204))
        self.assertIsNone(self.desk.listener)
        result = self.call(keep_open=True)
        self.assertTrue(result['passed'])
        self.assertEqual(result['http_status'], 204)
        uri = 'http://127.0.0.1:' + str(result['port'])
        proxy = httpx.Proxy(uri, auth=('workbench', result['password']))
        with httpx.Client(proxy=proxy, trust_env=False, verify=self.context, timeout=5) as client:
            self.assertEqual(client.head('https://owner.invalid/').status_code, 204)
            with self.assertRaises(httpx.ProxyError):
                client.head('https://unrelated.invalid/')
        with httpx.Client(proxy=uri, trust_env=False, timeout=5) as client:
            with self.assertRaises(httpx.ProxyError):
                client.head('https://owner.invalid/')
        self.assertEqual(self.resolved, ['entry.invalid'] * 3)
        self.assertEqual([len(s.seen) for s in (self.entry, self.exit, self.origin)], [3, 3, 3])
        for head in self.entry.seen:
            self.assertIn(b'Proxy-Authorization: Basic ' + base64.b64encode(b'user:test-pass'), head)
        for head in self.exit.seen + self.origin.seen:
            self.assertNotIn(b'authorization', head.lower())
        self.assertNotIn(result['password'], str(self.desk.listing()))
        response = self.client.post('/api/personal/delete', json=dict(ids=self.body['ids'][1:], confirm=True))
        self.assertEqual(response.json()['code'], 'disconnect_first')
        self.desk.handle('disconnect', {})
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', result['port']), timeout=1)

    def test_failed_entry_exit_and_target_give_no_individual_failure(self):
        for stage, relay_server in [('entry', self.entry), ('exit', self.exit), ('service', self.origin)]:
            relay_server.reject = True
            result = self.call(keep_open=True)
            self.assertFalse(result['passed'])
            self.assertEqual(result['stage'], stage)
            self.assertIsNone(self.desk.listener)
            relay_server.reject = False
        self.assertEqual([len(s.seen) for s in (self.entry, self.exit, self.origin)], [3, 2, 1])
        self.assertEqual(self.resolved, ['entry.invalid'] * 3)
        self.assertEqual(sorted(row['status'] for row in self.desk.listing()['items']), ['passed', 'unchecked'])

    def test_first_hostname_cannot_resolve_to_exit_even_as_an_alternate(self):
        from proxy_workbench.base.private_dial import Pair

        for address in ('93.184.216.35', '::ffff:93.184.216.35', Pair('::1', '93.184.216.35')):
            with patch.object(personal_check, 'resolve_address', return_value=address):
                self.assertEqual(self.call(keep_open=True), dict(passed=False, stage='entry'))
                self.assertIsNone(self.desk.listener)
        self.assertFalse(self.exit.seen)
        self.assertFalse(self.entry.seen)

    def test_selection_and_consent_before_network(self):
        for change in (dict(confirm_owned=False), dict(keep_open=1), dict(host='unknown.invalid'),
                       dict(expected_accesses=[['session', 2], ['session', 1]]),
                       dict(ids=self.body['ids'][::-1]), dict(extra=True)):
            self.call(400, **change)
        self.desk._db['session'].execute("UPDATE personal SET checked_at=1")
        self.call(400)
        self.assertEqual(self.resolved, [])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
class Browser(unittest.TestCase):
    def test_confirm_use_and_stop(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        prepare(self)
        panel = self.page.locator('#personal-proxies')
        panel.get_by_role('button', name='My proxies', exact=True).click()
        controls = panel.locator('#personal-check-via')
        controls.locator('summary').click()
        expect(controls.get_by_label('Your HTTPS service hostname')).to_have_value('owner.invalid')
        controls.get_by_role('checkbox').check()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        controls.get_by_role('button', name='Check this route').click()
        self.assertFalse(self.entry.seen)
        self.page.once('dialog', lambda dialog: dialog.accept())
        controls.get_by_role('button', name='Check this route').click()
        expect(panel).to_contain_text('HTTPS returned 204 through both proxies.')
        expect(panel).to_contain_text('workbench')
        panel.get_by_role('button', name='Stop the two-proxy route').click()
        expect(panel.locator('#personal-check-via')).to_be_attached()
        self.assertIsNone(self.desk.listener)
        self.assertEqual(len(self.origin.seen), 1)
