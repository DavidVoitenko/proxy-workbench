"""One private host, temporary TLS and exclusively loopback phone exchanges."""
import json
import os
import socket
import unittest
from urllib.parse import urlsplit
from unittest.mock import patch

from proxy_workbench.vpn import wake as vpn_wake
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.reach import Reach
from tests.vpn import test_reach_flow140 as flow, test_vpn_preview as fixture
from tests.vpn.sharing import test_vpn_share_tls135 as tls


class Config(unittest.TestCase):
    setUp = tls.ShareTLS.setUp
    settings = tls.ShareTLS.settings
    refused = tls.ShareTLS.refused

    def test_only_one_or_two_distinct_canonical_extra_ports(self):
        if os.name == 'nt':
            # Exercise the port parser independently of Windows service permissions.
            # Still parse the real test certificates and match the key in OpenSSL.
            def load(address, cert, key):
                self.assertEqual((cert, key), (str(self.cert), str(self.secret)))
                tls_info = tls.share._server_context(address, self.cert.read_bytes(),
                                                     self.secret.read_bytes(), cert, key)
                return (self.cert, None), (self.secret, None), *tls_info
            self.enterContext(patch.object(tls.share, '_load', load))
        for value in ('0', '8443', '8444,8443', '8444,8444', '65536', '1023', '08444', '8444,',
                      ',8444', '8444, 8445', '8444,8445,8446', 'https://other.invalid:8445'):
            self.refused(self.settings, CHECK_PORTS=value)
        for value in ('', '1024', '8444,65535'):
            settings = self.settings(CHECK_PORTS=value)
            self.assertEqual(settings.check_ports, tuple(int(p) for p in value.split(',') if p))

    def test_same_peer_only_and_short_deadline(self):
        now = 0
        ledger = Reach(clock=lambda: now, monotonic=lambda: now)
        issued = ledger.issue(ports=(8443, 8444))
        challenge = ledger.begin(issued['ticket'], peer='one', variants=True)
        with self.assertRaises(VpnError):
            ledger.proof(issued['id'], 8444, 'two')
        proof = ledger.proof(issued['id'], 8444, 'one')
        with self.assertRaises(VpnError):
            ledger.finish(challenge, peer='two', proofs=[proof])
        now = 20
        with self.assertRaises(VpnError):
            ledger.finish(challenge, peer='one', proofs=[proof])
        self.assertEqual([r['state'] for r in ledger.status()['entries']], ['expired'] * 2)


class Variants(unittest.TestCase):
    start = fixture.DesktopPreview.start
    post = flow.PhoneCheck.post
    handshake = flow.PhoneCheck.handshake
    wait_closed = flow.PhoneCheck.wait_closed

    def setUp(self):
        flow.PhoneCheck.setUp(self)
        with socket.socket() as a, socket.socket() as b:
            for sock in (a, b):
                sock.bind((self.tls.host, 0))
            self.tls.check_ports = tuple(sock.getsockname()[1] for sock in (a, b))
        self.ports = [self.tls.port, *self.tls.check_ports]
        self.urls = [f'https://{self.tls.host}:{port}/check/proof' for port in self.tls.check_ports]
        self.origin = {'Origin': self.tls.origin}

    def issue(self, **args):
        result = self.post('reach-issue', confirm=True, confirm_variants=True, **args)
        self.assertEqual(result['entries'], [dict(port=p, state='pending') for p in self.ports])
        self.assertEqual(list(self.preview.share._checks), list(self.tls.check_ports))
        return result['id'], urlsplit(result['url']).fragment

    def begin(self, ticket):
        return self.handshake('begin', dict(ticket=ticket, confirm_variants=True))

    def proof(self, index, identifier, expected=200):
        response = self.remote.post(self.urls[index], headers=self.origin, json={'id': identifier})
        self.assertEqual(response.status_code, expected)
        if expected == 200:
            self.assertEqual(response.headers['Access-Control-Allow-Origin'], self.tls.origin)
            self.assertEqual(set(response.json()), {'proof'})
            return response.json()['proof']
        self.assertFalse(response.content)

    def test_default_does_not_open_extra_ports_and_busy_port_rolls_back(self):
        self.assertEqual(self.post('reach-status')['configured_ports'], self.ports)
        self.post('reach-issue', 400, confirm=True, confirm_variants=1)
        self.post('reach-issue', 400, confirm=True, confirm_variants=True, ports=self.ports)
        self.assertIsNone(self.preview.share._server)
        with socket.socket() as busy:
            busy.bind((self.tls.host, self.ports[-1]))
            busy.listen()
            self.post('reach-issue', 400, confirm=True, confirm_variants=True)
            self.assertIsNone(self.preview.share._server)
            self.assertFalse(self.preview.share._checks)
            single = self.post('reach-issue', confirm=True)
            self.assertNotIn('entries', single)
            self.assertFalse(self.preview.share._checks)
            self.assertNotIn(self.urls[0], self.remote.get('/check').text)

    def test_origins_routes_and_one_use_per_port(self):
        identifier, ticket = self.issue()
        landing = self.remote.get('/check')
        for url in self.urls:
            self.assertIn(url, landing.headers['Content-Security-Policy'])
            self.assertIn(url, landing.text)
            self.assertNotIn(ticket, landing.text)
            self.assertEqual(self.remote.get(url.replace('/check/proof', '/check')).status_code, 200)
            for path in ('/invite', '/api/state', '/sub/' + 'a' * 43, '/phone', '/claim'):
                self.assertEqual(self.remote.get(url.replace('/check/proof', path)).status_code, 403)
            headers = dict(self.origin, **{'Access-Control-Request-Method': 'POST',
                                           'Access-Control-Request-Headers': 'content-type'})
            preflight = self.remote.options(url, headers=headers)
            self.assertEqual(preflight.status_code, 204)
            self.assertEqual(preflight.headers['Access-Control-Allow-Origin'], self.tls.origin)
            self.assertNotIn('Access-Control-Allow-Credentials', preflight.headers)
            for change in ({'Origin': 'null'}, {'Host': urlsplit(self.tls.origin).netloc},
                           {'Sec-Fetch-Site': 'cross-site'}, {'Cookie': 'dummy=1'},
                           {'Origin': 'https://invalid.invalid'}, {'Authorization': 'dummy'}):
                for response in (self.remote.options(url, headers=headers | change),
                                 self.remote.post(url, headers=self.origin | change, json={'id': identifier})):
                    self.assertEqual(response.status_code, 403)
                    self.assertNotIn('Access-Control-Allow-Origin', response.headers)
            self.proof(0, identifier, 404)
        self.handshake('begin', {'ticket': ticket}, 404)
        first = self.begin(ticket)
        self.assertEqual(first['id'], identifier)
        self.proof(0, 'f' * 32, 404)
        proofs = [self.proof(i, identifier) for i in range(2)]
        self.proof(1, identifier, 404)
        self.assertNotEqual(*proofs)
        for invalid in ([], proofs[:1], proofs[::-1], [ticket, None], [None, first['challenge']]):
            self.handshake('finish', dict(challenge=first['challenge'], proofs=invalid), 404)
        self.handshake('finish', dict(challenge=first['challenge'], proofs=proofs))
        self.wait_closed()
        self.assertFalse(self.preview.share._checks)
        status = self.post('reach-status')
        self.assertEqual(status['entries'], [dict(port=p, state='confirmed') for p in self.ports])
        for marker in (ticket, first['challenge'], *proofs, self.tls.host):
            self.assertNotIn(marker, json.dumps(status))
        self.assertFalse(self.post('status')['devices']['served'])

    def test_request_received_is_only_an_observation_on_an_incomplete_round_trip(self):
        identifier, ticket = self.issue()
        challenge = self.begin(ticket)['challenge']
        proof = self.proof(0, identifier)
        self.proof(1, 'f' * 32, 404)
        pending = self.post('reach-status')
        self.assertTrue(pending['checking'])
        self.assertTrue(all('request_received' not in row for row in pending['entries']))
        body = dict(challenge=challenge, proofs=[None, None], recover=True)
        self.handshake('finish', body)
        for _ in range(2):
            status = self.post('reach-status')
            self.assertEqual(status['state'], 'partial')
            self.assertEqual(status['entries'], [
                dict(port=self.ports[0], state='confirmed'),
                dict(port=self.ports[1], state='failed', request_received=True),
                dict(port=self.ports[2], state='failed', request_received=False),
            ])
            self.assertNotIn(proof, json.dumps(status))
            self.assertNotIn('request_received', json.dumps(self.preview.share._reach.status()))
            self.handshake('finish', body)
        self.issue()
        self.assertNotIn('request_received', json.dumps(self.post('reach-status')))

    def test_partial_report_replacement_revoke_and_network_change(self):
        key, ticket = self.issue()
        first = self.begin(ticket)
        previous = self.proof(0, key)
        key, ticket = self.issue()
        second = self.begin(ticket)
        self.proof(0, first['id'], 404)
        proof = self.proof(0, key)
        self.handshake('finish', dict(challenge=second['challenge'], proofs=[previous, None]), 404)
        self.handshake('finish', dict(challenge=second['challenge'], proofs=[proof, None]))
        result = self.post('reach-status')
        self.assertEqual(result['state'], 'partial')
        self.assertEqual([r['state'] for r in result['entries']], ['confirmed', 'confirmed', 'failed'])
        key, ticket = self.issue()
        self.begin(ticket)
        cancelled = self.post('reach-revoke', confirm=True, id=key)
        self.assertEqual([r['state'] for r in cancelled['entries']], ['revoked'] * 3)
        self.assertFalse(self.preview.share._checks)
        key, ticket = self.issue()
        self.begin(ticket)
        old = self.preview.share
        vpn_wake.interrupt(self.server.app, 'network')
        self.assertFalse(old._checks)
        self.assertIsNone(old._server)
        self.assertTrue(self.post('reach-status')['interrupted'])
        self.post('reach-issue', 409, confirm=True, confirm_variants=True)
        self.issue(delivery_revision=self.post('status')['delivery']['revision'])
        self.proof(0, key, 404)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_owner_and_phone_real_cors(self):
        from playwright.sync_api import sync_playwright, expect
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        owner = str(self.owner.base_url).rstrip('/')
        desk = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(desk.close)
        desk.route('**/*', lambda r: r.continue_() if r.request.url.startswith(owner + '/') else r.abort())
        page = desk.new_page()
        page.set_default_timeout(10000)
        page.goto(owner + '/#sources')
        page.locator('#vpn-preview').get_by_role('button', name='VPN setup', exact=True).click()
        page.once('dialog', lambda d: d.dismiss())
        page.locator('#reach-variants').click()
        self.assertIsNone(self.preview.share._server)
        page.once('dialog', lambda d: d.accept())
        with page.expect_response(lambda r: r.url.endswith(fixture.URL)
                                  and r.request.post_data_json.get('action') == 'reach-issue') as result:
            page.locator('#reach-variants').click()
        link = result.value.json()['url']
        expect(page.locator('#reach-qr svg')).to_be_visible()
        mobile = chrome.new_context(locale='ru-RU', is_mobile=True, has_touch=True, service_workers='block')
        self.addCleanup(mobile.close)
        mobile.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/')
                     or r.request.url in self.urls else r.abort())
        phone = mobile.new_page()
        phone.set_default_timeout(9000)
        requests = []
        phone.on('request', lambda r: requests.append(r.url) if r.method == 'POST' else None)
        phone.goto(link)
        self.assertEqual(requests, [])
        for port in self.ports:
            expect(phone.locator('#scope')).to_contain_text(str(port))
        phone.locator('#check').tap()
        expect(phone.locator('#status')).to_have_text('Двусторонняя связь по HTTPS подтверждена.')
        self.assertCountEqual(requests, [self.tls.origin + '/check/begin', *self.urls,
                                         self.tls.origin + '/check/finish'])
        page.bring_to_front()
        expect(page.locator('#reach-status')).to_have_attribute('data-state', 'confirmed')
        expect(page.locator('#reach-entries li')).to_have_count(3)
        expect(page.locator('#reach-qr svg')).to_have_count(0)

        # Lose one reply after it reached the server and stop the other
        # request before dispatch. Neither listener is confirmed.
        phone.add_init_script('''{
            const original = window.fetch;
            window.fetch = async (...args) => {
                const response = await original(...args);
                if (response.url === %s && response.ok) throw new TypeError('reply lost');
                return response;
            };
        }''' % json.dumps(self.urls[0]))
        mobile.route(self.urls[-1], lambda route: route.abort())
        page.once('dialog', lambda d: d.accept())
        with page.expect_response(lambda r: r.url.endswith(fixture.URL)
                                  and r.request.post_data_json.get('action') == 'reach-issue') as result:
            page.locator('#reach-variants').click()
        phone.bring_to_front()
        phone.goto(result.value.json()['url'])
        phone.locator('#check').tap()
        expect(phone.locator('#status')).to_contain_text('Основной порт ответил')
        page.bring_to_front()
        expect(page.locator('#reach-status')).to_have_attribute('data-state', 'partial')
        self.assertEqual([r['state'] for r in self.post('reach-status')['entries']],
                         ['confirmed', 'failed', 'failed'])
        rows = page.locator('#reach-entries li')
        expect(rows.nth(1)).to_contain_text('Request received. Reply unconfirmed.')
        expect(rows.nth(2)).to_contain_text('No valid request received before the report.')

        page.once('dialog', lambda d: d.accept())
        page.locator('#reach-variants').click()
        expect(page.locator('#reach-qr svg')).to_be_visible()
        vpn_wake.interrupt(self.server.app, 'network')
        expect(page.locator('#reach-status')).to_have_attribute('data-state', 'interrupted')
        expect(page.locator('#reach-qr svg')).to_have_count(0)
