"""Desktop Check setup over real IPv4 and IPv6 loopback TLS, without public DNS."""
import base64
import errno
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import select
import socket
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization

from proxy_workbench.vpn import observe as vpn_observe
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network
from tests.vpn.test_connection_browser150 import DIRECT, EXIT, HOST, ORIGIN, RESOLVER
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.gateway.test_group_ports import free_port
from tests.support.web_support import ServerFixture


# Only labels for the desktop's address checks. The socket guard remains active.
DESTINATION = '2600:abcd::152'
V6_HOST = 'v6.' + HOST
WILDCARD = re.compile(r'pwb-[0-9a-f]{32}\.' + re.escape(HOST))
API = '/api/connection-review'


def certificates(home):
    root = issue('Temporary desktop review CA')
    ca = home / 'root.pem'
    ca.write_bytes(pem(root))

    def leaf(host, filename):
        pair = _leaf_cert(root, host)
        chain = home / filename
        with os.fdopen(os.open(chain, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
            stream.write(pem(pair) + private_key(pair))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain)
        return context, pair[0].public_key()

    base, _ = leaf(HOST, 'base.pem')
    wildcard, key = leaf('*.' + HOST, 'subdomains.pem')

    def choose(sock, name, context):
        if name == V6_HOST or WILDCARD.fullmatch(name or ''):
            sock.context = wildcard
        elif name != HOST:
            return ssl.ALERT_DESCRIPTION_UNRECOGNIZED_NAME

    base.sni_callback = choose
    spki = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return base, ca, base64.b64encode(hashlib.sha256(spki).digest()).decode('ascii')


class IPv6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


class Tunnel(BaseHTTPRequestHandler):
    """Two independent loopback upstreams. Neither can dial an arbitrary destination."""
    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        host, _, port = self.path.partition(':')
        lab = self.server.lab
        browser = self.server.browser
        if port != '443':
            return self.send_error(403)
        if WILDCARD.fullmatch(host):
            # Synthetic authoritative records keyed by the exact name actually
            # presented to this upstream, independent of the observer's reader.
            lab.records[host + '.'] = lab.tab_sources if browser else [RESOLVER]
            target = lab.v4
        elif host == (V6_HOST if browser else HOST):
            target = lab.v6 if browser else lab.v4
        else:
            return self.send_error(403)
        self.server.tunnels.append(host)
        with socket.create_connection(target.server_address[:2], timeout=5) as remote:
            self.send_response_only(200)
            self.end_headers()
            while ready := select.select([self.connection, remote], [], [], 5)[0]:
                for source in ready:
                    data = source.recv(65536)
                    if not data:
                        return
                    (remote if source is self.connection else self.connection).sendall(data)


class DualStack(unittest.TestCase):
    def listen(self, handler, *, ipv6=False, tls=None, browser=False):
        server = IPv6Server if ipv6 else ThreadingHTTPServer
        host = '::1' if ipv6 else '127.0.0.1'
        try:
            listener = self.enterContext(server((host, 0), handler))
        except OSError as exc:
            if ipv6 and exc.errno in (errno.EADDRNOTAVAIL, errno.EAFNOSUPPORT):
                self.skipTest('IPv6 loopback unavailable')
            raise
        if tls:
            listener.socket = tls.wrap_socket(listener.socket, server_side=True)
        listener.lab, listener.tunnels, listener.browser = self, [], browser
        thread = threading.Thread(target=listener.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(listener.shutdown)
        return listener

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        tls, ca, self.pin = certificates(home)
        self.enterContext(patch.dict(os.environ, SSL_CERT_FILE=str(ca)))
        self.events, self.lookups, self.records = [], [], {}
        self.tab_sources = [RESOLVER]
        self.answers = [EXIT, DESTINATION]
        self.dials = []

        def read(name):
            self.lookups.append(name)
            return self.records[name]

        class Observer(vpn_observe.observer_handler(ORIGIN, dns_sources=read, desktop_review=True)):
            def do_GET(handler):
                peer = handler.client_address[0]
                self.events.append((peer, handler.headers['Host'], handler.path, handler.headers.get('Origin')))
                # Supply synthetic public peer metadata only at the server boundary.
                address = {'127.0.0.1': EXIT, '::1': DIRECT}[peer]
                handler.client_address = (address, handler.client_address[1])
                super().do_GET()

        self.v4 = self.listen(Observer, tls=tls)
        self.v6 = self.listen(Observer, tls=tls, ipv6=True)
        self.direct_address = self.v6.server_address
        lookup, connect = socket.getaddrinfo, socket.socket.connect

        def resolve(host, port, *args, **kwargs):
            if (host, port) == (HOST + '.', 443):
                return [(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_STREAM,
                         socket.IPPROTO_TCP, '', (ip, port, 0, 0) if ':' in ip else (ip, port))
                        for ip in self.answers]
            return lookup(host, port, *args, **kwargs)

        def dial(sock, address):
            if address == (DESTINATION, 443):
                self.dials.append(sock.family)
                address = self.direct_address
            return connect(sock, address)

        self.enterContext(patch.object(socket, 'getaddrinfo', resolve))
        self.enterContext(patch.object(socket.socket, 'connect', dial))
        self.upstream = self.listen(Tunnel)
        write_export(home, [f'http://127.0.0.1:{self.upstream.server_port}'])
        server = ServerFixture(home)
        self.addCleanup(server.close)
        self.client = server.client
        self.port = free_port()
        groups = '/api/group-ports'
        saved = self.client.post(groups, json=dict(action='save', name='Lab', port=self.port))
        group = saved.json()['groups'][0]['id']
        self.client.post(groups, json=dict(action='start', id=group)).raise_for_status()
        row = self.client.post(API, json=dict(action='ports')).json()['ports'][0]
        self.payload = dict(action='capture', group=group, binding=row['binding'], consent=True,
                            url=ORIGIN, owner=HOST, dns_consent=True, ipv6_consent=True, evidence=None,
                            tab=dict(observed='UTC', offset_minutes=0, captured_at=int(time.time())))

    def capture(self, **changes):
        return self.client.post(API, json=dict(self.payload, **changes)).json()

    def test_binding_and_consent(self):
        stale = dict(self.payload['tab'], captured_at=int(time.time()) - 61)
        for changes in (dict(consent=False), dict(tab=stale), dict(binding='0' * 32)):
            self.assertFalse(self.capture(**changes)['ok'])
        self.assertEqual((self.events, self.dials, self.upstream.tunnels), ([], [], []))
        reply = self.capture()
        self.assertTrue(reply['ok'], reply)
        self.assertEqual(len(self.events), 2)
        port, direct = self.events
        salt = reply['exit']['salt']
        challenge = port[2].rsplit('/', 1)[1]
        name = f'pwb-{challenge}.{HOST}'
        self.assertEqual(port, ('127.0.0.1', name, f'{vpn_observe._REVIEW}/{salt}/{challenge}', None))
        self.assertEqual(self.upstream.tunnels, [name])
        self.assertEqual(self.lookups, [name + '.'])
        self.assertEqual((direct[0], direct[1], direct[3]), ('::1', HOST, None))
        self.assertRegex(direct[2], rf'^{vpn_observe._REVIEW}/ipv6/[a-f0-9]{{32}}$')
        self.assertEqual(self.dials, [socket.AF_INET6])
        for literal, digest in [(EXIT, reply['exit']['digest']), (RESOLVER, reply['live']['dns'][0]),
                                (DIRECT, reply['live']['direct'])]:
            self.assertEqual(digest, hashlib.sha256(f'{salt}:{literal}'.encode()).hexdigest())
            self.assertNotIn(literal, json.dumps(reply))
        ticket = '/connection-review-frame?' + reply['live']['frame']
        headers = {'Sec-Fetch-Dest': 'iframe', 'Sec-Fetch-Site': 'same-origin'}
        frame = self.client.get(ticket, headers=headers)
        self.assertEqual(frame.status_code, 200)
        self.assertEqual(frame.text.count('/' + salt + '/'), 2)
        self.assertNotIn(challenge, frame.text)
        self.assertEqual(self.client.get(ticket, headers=headers).status_code, 404)

    def test_no_trust_or_mixed_answers(self):
        with patch.dict(os.environ, SSL_CERT_FILE=os.devnull):
            reply = self.capture()
        self.assertIsNone(reply['exit'])
        self.assertIsNone(reply['live']['direct'])
        self.assertEqual(self.dials, [socket.AF_INET6])
        self.assertEqual(self.events, [])
        self.answers.append('::1')
        reply = self.capture(dns_consent=False)
        self.assertEqual(reply['exit']['family'], 4)
        self.assertIsNone(reply['live']['direct'])
        self.assertEqual(self.dials, [socket.AF_INET6])
        self.assertEqual(self.events, [('127.0.0.1', HOST, '/', None)])

    def test_refused_ipv6_does_not_retry_on_ipv4(self):
        # A bound socket without listen() reserves a port with no service.
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as closed:
            closed.bind(('::1', 0))
            self.direct_address = closed.getsockname()
            reply = self.capture(dns_consent=False)
        self.assertEqual(self.dials, [socket.AF_INET6])
        self.assertEqual(self.events, [('127.0.0.1', HOST, '/', None)])
        self.assertIsNone(reply['live']['direct'])
        self.assertIsNone(reply['live']['dns'])
        self.assertEqual(reply['exit']['family'], 4)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_check_setup(self):
        from playwright.sync_api import expect, sync_playwright

        tab = self.listen(Tunnel, browser=True)
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
            f'--proxy-server=http://127.0.0.1:{tab.server_port}',
            '--ignore-certificate-errors-spki-list=' + self.pin])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-GB', timezone_id='Europe/London')
        self.addCleanup(context.close)
        context.add_init_script('window.RTCPeerConnection = undefined')
        page = context.new_page()
        page.goto(str(self.client.base_url) + '/#sources')
        page.locator('button.nav[data-tab=gateway]').click()
        panel = page.locator('#connection-review')
        panel.get_by_role('button', name='Check setup').click()
        panel.get_by_role('combobox').select_option(label=f'Lab · 127.0.0.1:{self.port}')
        panel.locator('input[type=url]').fill(ORIGIN)
        panel.locator('input[type=text]').fill(HOST)
        boxes = panel.get_by_role('checkbox')
        run = panel.get_by_role('button', name='Run once')

        def once(*optional, message='One observation.'):
            for index in optional:
                boxes.nth(index).check()
            expect(run).to_be_disabled()
            boxes.nth(2).check()
            run.click()
            expect(panel.get_by_role('status')).to_contain_text(message, timeout=15000)
            expect(run).to_be_disabled()
            for index in range(3):
                expect(boxes.nth(index)).not_to_be_checked()
            expect(panel.locator('iframe')).to_have_count(0)

        self.assertEqual(self.events, [])
        once(0, 1)
        self.assertEqual(len(self.events), 4, self.events)
        port, direct, *browser = self.events
        self.assertEqual((port[0], direct[0]), ('127.0.0.1', '::1'))
        self.assertEqual(len(set(self.lookups)), 2)
        self.assertEqual(self.lookups[0], port[1] + '.')
        tab_host = self.lookups[1].removesuffix('.')
        self.assertCountEqual(tab.tunnels, [tab_host, V6_HOST])
        self.assertEqual(self.upstream.tunnels, [port[1]])
        self.assertCountEqual([(ip, host, origin) for ip, host, _, origin in browser],
                              [('127.0.0.1', tab_host, 'null'), ('::1', V6_HOST, 'null')])
        self.assertEqual(len({event[2].split('/')[-2] for event in [port, *browser]}), 1)
        self.assertEqual(len({event[2].split('/')[-1] for event in self.events}), 4)
        same = 'The same sources queried both names'
        direct = 'This tab used the same IPv6 source as the direct request'
        expect(panel).to_contain_text(same)
        expect(panel).to_contain_text(direct)
        for literal in (EXIT, DIRECT, RESOLVER):
            expect(panel).not_to_contain_text(literal)

        self.events.clear()
        self.tab_sources = None
        self.answers = [EXIT]
        once(0, 1)
        self.assertEqual(len(self.events), 3)
        self.assertEqual(len(set(self.lookups)), 4)
        self.assertEqual(self.dials, [socket.AF_INET6])
        expect(panel).to_contain_text('Comparison incomplete. Check wildcard DNS')
        expect(panel).to_contain_text('Comparison incomplete. Check the AAAA records')
        expect(panel).not_to_contain_text(same)
        expect(panel).not_to_contain_text(direct)

        self.events.clear()
        once()
        self.assertEqual(self.events, [('127.0.0.1', HOST, '/', None)])
        self.assertEqual(len(self.lookups), 4)
        expect(panel).to_contain_text('No direct probe was made')

        def evidence(until, exit_ip=EXIT):
            now = int(time.time())
            common = dict(version=1, revision=1, run_id='run', device_id='device')
            after = dict(ipv4=[exit_ip], dns=[RESOLVER], ipv6=[DIRECT])
            before = dict(ipv4=['45.67.89.111'], dns=['45.67.89.112'], ipv6=['2600:abcd::111'])
            files = [dict(common, phase='before', captured_at=now - 20, channels=before),
                     dict(common, phase='after', captured_at=now - 10, channels=after),
                     dict(common, valid_from=now - 30, valid_until=until, expected=after)]
            for index, doc in enumerate(files):
                panel.locator('input[type=file]').nth(index).set_input_files(
                    dict(name=f'{index}.json', mimeType='application/json', buffer=json.dumps(doc).encode()))

        self.events.clear()
        evidence(int(time.time()) - 1)
        once(0, 1, message='Check the three observation files')
        self.assertEqual(self.events, [])
        evidence(int(time.time()) + 60, exit_ip='45.67.89.115')
        once()
        expect(panel).to_contain_text('The observation window expired or the recorded exit differs')
        expect(panel).not_to_contain_text('The recorded addresses fit the policy')
        self.assertEqual(self.events, [('127.0.0.1', HOST, '/', None)])

        self.answers = [EXIT, DESTINATION]
        evidence(int(time.time()) + 6)
        once(1)
        expect(panel).to_contain_text('The files include this exit')
        expect(panel).to_contain_text('The recorded addresses fit the policy')
        expect(panel).to_contain_text('The observation window expired', timeout=9000)
        expect(panel).not_to_contain_text('The recorded addresses fit the policy')
        expect(panel).not_to_contain_text('Addresses before and after')
        expect(panel).to_contain_text(direct)
        self.assertEqual(len(self.events), 4)
        self.assertEqual(len(self.lookups), 4)
