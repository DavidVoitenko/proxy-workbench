"""Desktop and recipient HTTP paths with synthetic grants and loopback sockets only."""
import asyncio
from io import BytesIO
import os
import socket
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from tests.vpn.sharing import test_invite_flow135 as invite
from tests.project import test_phone_country149 as country


class PhonePower(unittest.TestCase):
    start = invite.InvitationFlow.start
    grant = invite.InvitationFlow.grant
    post = invite.InvitationFlow.post
    claim = invite.InvitationFlow.claim
    activate = country.PhoneCountry.activate
    desktop = country.PhoneCountry.desktop
    phone = country.PhoneCountry.phone

    def setUp(self):
        invite.InvitationFlow.setUp(self)
        self.preview = self.server.app.vpn_preview
        self.key, self.url = self.activate(device_limit_mb=12, destination_policy={
            'schema': 1, 'rules': [{'match': 'shop.invalid', 'action': 'allow'}]})
        self.connect()

    def connect(self):
        response = self.owner.post('/api/personal/connect', json=dict(
            ids=[self.selection[0]['id']], confirm=True, hard_limit=True, device_id=self.key,
            save_traffic=True, media_domains=['video.invalid']))
        self.assertEqual(response.status_code, 200, response.json().get('code'))
        self.listener = self.desk.listener
        self.address = ('127.0.0.1', self.listener.port)

    def port_options(self):
        model = self.desktop()
        row = next(item for item in model['devices'] if item['id'] == self.key)
        return dict(id=self.key, confirm=True, binding=row['port_control']['binding'], revision=model['revision'])

    def open(self, action='allow-power'):
        issued = self.desktop(action, **self.port_options())
        ticket = urlsplit(issued['link']).fragment
        opened = self.phone('open', ticket=ticket)
        self.phone('open', 404, ticket=ticket)
        self.assertFalse(opened['can_revoke'])
        self.assertIsNone(opened['country'])
        return issued['permission'], opened

    def stop(self):
        permission, opened = self.open()
        self.assertEqual(opened['power']['state'], 'running')
        stopped = self.phone('stop', proof=opened['proof'], confirm=True)
        self.assertEqual(stopped['power']['state'], 'stopped')
        return permission, stopped['proof']

    def assert_off(self):
        self.assertFalse(self.listener.server.is_serving())
        sock, = self.listener.server.sockets
        self.assertEqual(sock.getsockname(), self.address)
        # macOS can silently drop SYNs on a bound, non-listening socket.
        with self.assertRaises((ConnectionRefusedError, TimeoutError)):
            socket.create_connection(self.address, timeout=.2)
        with socket.socket() as other, self.assertRaises(OSError):
            other.bind(self.address)

    def test_stop_disconnects_and_restart_preserves_socket_address_meter_and_restrictions(self):
        _, other = self.activate(device_limit_mb=12)
        gateway = self.listener.gateway
        usage = self.desk._listener_usage
        guard, policy, media = gateway._grant_guard, gateway.pool.route_policy, gateway._media_filter
        self.assertIsNotNone(policy)
        self.assertIsNotNone(media)
        budget = gateway.traffic_budget

        async def debit():
            transfer = budget.attach()
            try:
                self.assertEqual(transfer.write(BytesIO(), b'abc'), 3)
            finally:
                transfer.close()

        asyncio.run_coroutine_threadsafe(debit(), self.listener.loop).result(2)
        with socket.create_connection(self.address, timeout=2) as client:
            client.sendall(b'GET ')
            _, proof = self.stop()
            try:
                self.assertEqual(client.recv(1), b'')
            except ConnectionResetError:
                pass
        self.assert_off()
        self.assertEqual(self.remote.get(other).status_code, 200)
        self.assertEqual(self.remote.get(self.url).status_code, 200)
        status = self.phone('status', proof=proof)
        self.assertEqual(status['power'], dict(state='stopped', remaining=11_999_997, exhausted=False))
        self.phone('start', 404, proof=proof, confirm=True)
        self.assert_off()
        started = self.phone('start', proof=status['proof'], confirm=True)
        self.assertEqual(started['power'], dict(state='running', remaining=11_999_997, exhausted=False))
        self.assertIsNone(started['port_paused'])
        self.assertIs(self.desk._listener_usage, usage)
        self.assertIs(self.desk.listener.gateway, gateway)
        self.assertIs(gateway._grant_guard, guard)
        self.assertIs(gateway.pool.route_policy, policy)
        self.assertIs(gateway._media_filter, media)
        self.assertIs(gateway.traffic_budget, budget)
        self.assertIs(gateway._grant_server, self.listener.server)
        with socket.create_connection(self.address, timeout=2) as client:
            client.sendall(b'CONNECT denied.invalid:443 HTTP/1.1\r\nHost: denied.invalid:443\r\n\r\n')
            self.assertIn(b'403', client.recv(128))

    def test_distinct_roles_confirmation_replay_and_cross_device_denial(self):
        other, _ = self.activate(device_limit_mb=12)
        options = self.port_options()
        self.desktop('allow-power', 409, **dict(options, confirm=False))
        self.desktop('allow-power', 409, **dict(options, id=other))
        self.desktop('allow-power', 400, **options, can_revoke=True)
        permission, opened = self.open('allow-port')
        self.assertIsNone(opened['power'])
        self.phone('stop', 404, proof=opened['proof'], confirm=True)
        paused = self.phone('pause', proof=opened['proof'], confirm=True)
        self.assertTrue(paused['port_paused'])
        self.assertTrue(self.listener.server.is_serving())
        self.phone('start', 404, proof=paused['proof'], confirm=True)
        self.phone('resume', proof=paused['proof'], confirm=True)
        self.desktop('cancel', id=self.key, permission=permission, confirm=True)
        _, opened = self.open()
        proof = opened['proof']
        self.phone('stop', 404, proof=proof, confirm=False)
        self.phone('stop', 404, proof=proof, confirm=True, id=other)
        self.phone('stop', 404, proof=proof, confirm=True, port=self.listener.port)
        self.phone('pause', 404, proof=proof, confirm=True)
        self.phone('revoke', 404, proof=proof, confirm=True)
        self.assertTrue(self.listener.server.is_serving())
        self.phone('stop', proof=proof, confirm=True)
        self.phone('start', 404, proof=proof, confirm=True)
        self.assert_off()

    def test_withdrawal_owner_restart_and_replacement(self):
        permission, proof = self.stop()
        options = self.port_options()
        self.desktop('cancel', id=self.key, permission=permission, confirm=True)
        self.phone('start', 404, proof=proof, confirm=True)
        self.desktop('resume-port', 409, **options)
        self.desktop('allow-port', 409, **options)
        self.assert_off()
        self.desktop('start-port', **options)
        self.assertTrue(self.listener.server.is_serving())
        _, proof = self.stop()
        self.assertEqual(self.owner.post('/api/personal/disconnect', json={}).status_code, 200)
        self.connect()
        self.phone('start', 404, proof=proof, confirm=True)
        self.desktop('allow-power', 409, **options)
        self.assertTrue(self.listener.server.is_serving())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_owner_consent_and_mobile_stop_then_restart(self):
        from playwright.sync_api import expect, sync_playwright
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        owner = str(self.owner.base_url).rstrip('/')

        def browser(origin, **options):
            context = chrome.new_context(service_workers='block', **options)
            self.addCleanup(context.close)
            context.set_default_timeout(12000)
            context.route('**/*', lambda route: route.continue_()
                          if route.request.url.startswith(origin + '/') else route.abort())
            return context.new_page()

        page = browser(owner, locale='en-US')
        page.goto(owner + '/#sources')
        panel = page.locator('#phone-control')
        panel.locator('summary').click()
        allow = panel.get_by_role('button', name='Allow stopping and starting this device port', exact=True)
        expect(allow).to_be_visible()
        page.once('dialog', lambda dialog: dialog.accept())
        with page.expect_response(lambda response: response.url.endswith('/api/phone-control') and
                                  response.request.post_data_json.get('action') == 'allow-power') as issued:
            allow.click()
        self.assertEqual(issued.value.status, 200)
        expect(panel.locator('svg')).to_be_visible()
        phone = browser(self.tls.origin, locale='en-US', is_mobile=True, has_touch=True,
                        viewport={'width': 375, 'height': 800})
        phone.goto(issued.value.json()['link'])
        phone.locator('#open').click()
        expect(phone.locator('#port')).to_contain_text('Device port listening')
        expect(phone.locator('#revoke')).to_be_hidden()
        expect(phone.locator('#pause')).to_be_hidden()
        phone.once('dialog', lambda dialog: dialog.dismiss())
        phone.locator('#stop').click()
        self.assertTrue(self.listener.server.is_serving())
        phone.once('dialog', lambda dialog: dialog.accept())
        phone.locator('#stop').click()
        expect(phone.locator('#port')).to_contain_text('Device port stopped')
        self.assertFalse(self.listener.server.is_serving())
        phone.locator('#language').select_option('ru')
        expect(phone.locator('#start')).to_have_text('Включить мой порт')
        phone.once('dialog', lambda dialog: dialog.accept())
        phone.locator('#start').click()
        expect(phone.locator('#port')).to_contain_text('Порт устройства принимает подключения')
        self.assertTrue(self.listener.server.is_serving())
        self.assertEqual(self.listener.server.sockets[0].getsockname(), self.address)
        phone.locator('#close').click()
        expect(phone.locator('#stop')).to_be_hidden()
        expect(phone.locator('#start')).to_be_hidden()

    def test_expired_permission_cannot_start(self):
        _, proof = self.stop()
        owner = self.preview.subscriptions
        with patch.object(owner, '_monotonic', return_value=owner._monotonic() + 301):
            self.phone('start', 404, proof=proof, confirm=True)
        self.assert_off()

    def test_budget_exhaustion_cannot_restart(self):
        _, proof = self.stop()
        budget = self.listener.gateway.traffic_budget
        with patch.object(type(budget), 'exhausted', property(lambda _: True)):
            status = self.phone('status', proof=proof)
            self.assertTrue(status['power']['exhausted'])
            self.phone('start', 404, proof=status['proof'], confirm=True)
            self.assert_off()

    def test_revocation_prevents_restart(self):
        _, proof = self.stop()
        self.activate(device_limit_mb=12)
        self.post('revoke', id=self.key, confirm=True)
        self.phone('start', 404, proof=proof, confirm=True)
        self.assertFalse(self.listener.server.is_serving())
