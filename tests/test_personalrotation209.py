"""Owner Desktop and loopback only. No external country, DNS or proxy requests."""
import base64
import socket
import time
import unittest
from unittest.mock import patch

from proxy_workbench import personal_check
from tests.loopback_ports import async_port
from tests import test_groupcheck202 as group
from tests import test_vpn_country_binding134 as binding
from tests.test_quick_start_browser import QuickStartFixture
from tests.test_vpn_private_port194 import basic


def spare_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class GroupPort(unittest.TestCase):
    setUp = group.GroupCheck.setUp
    post = group.GroupCheck.post
    compare = group.GroupCheck.compare
    observe = binding.CountryBinding.observe

    def test_exact_fresh_exit_only_confirmation_staleness_and_collision(self):
        plan = group.GroupCheck.prepare(self)
        self.assertEqual(plan['exits'], [])
        self.now = time.time()
        first, second, unauthenticated = self.desk.listing()['items']
        self.observe(first, age=1000)
        self.observe(second, evidence=('single', 'DE', None))
        self.observe(unauthenticated)
        batch = plan['batch']
        self.assertEqual(self.post('review-group', batch=batch)['exits'], [])
        self.observe(first, age=4)
        one, = self.post('review-group', batch=batch)['exits']
        self.assertEqual((one['line'], one['country']), (1, 'DE'))
        with socket.socket() as taken:
            taken.bind(('127.0.0.1', 0))
            taken.listen()
            request = dict(one, batch=batch, port=taken.getsockname()[1], confirm=True)
            for change in (dict(ids=[]), dict(port=True), dict(port=1023), dict(port=65536), dict(line=True),
                           dict(hard_limit=False), dict(host='0.0.0.0')):
                self.post('start-group-port', 400, **dict(request, **change))
            for change in (dict(confirm=1), dict(country='PL'), dict(line=2), dict(batch='stale')):
                self.post('start-group-port', 409, **dict(request, **change))
            self.assertEqual(self.post('start-group-port', 409, **request)['code'], 'scrapoxy_port_busy')
            self.assertIsNone(self.desk.listener)
        self.observe(first, age=2)
        self.post('start-group-port', 409, **request)
        self.assertIsNone(self.desk.listener)

    def test_denylist_replay_and_stale_stop_do_not_replace_an_active_session(self):
        plan = group.GroupCheck.prepare(self)
        self.now = time.time()
        self.observe(self.desk.listing()['items'][0])
        batch = plan['batch']
        request = dict(self.post('review-group', batch=batch)['exits'][0],
                       batch=batch, port=async_port(self), confirm=True)
        rules = self.home / 'denylist.txt'
        rules.write_text('https://edge.invalid:8443\n')
        self.assertEqual(self.post('start-group-port', 409, **request)['code'], 'blocked')
        self.assertIsNone(self.desk.listener)
        rules.write_text('')
        first = self.post('start-group-port', **request)
        self.post('stop-group-port', binding=first['binding'], confirm=True)
        self.post('start-group-port', 409, **request)
        request.update(self.post('review-group', batch=batch)['exits'][0])
        second = self.post('start-group-port', **request)
        self.post('stop-group-port', 409, binding=first['binding'], confirm=True)
        self.assertEqual(self.desk.listener.token, second['password'])
        self.post('stop-group-port', binding=second['binding'], confirm=True)

    def test_owner_auth_pinned_across_connections_and_stop_after_expiry(self):
        upstream = self.enterContext(socket.socket())
        upstream.bind(('127.0.0.1', 0))
        upstream.listen()
        upstream.settimeout(3)
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        text = '\n'.join(f'http://user{n}:provider-sample@edge.invalid:{upstream.getsockname()[1]}' for n in (1, 2))
        self.post('import', **self.compare(text), confirm=True)
        self.now = time.time()
        for row in self.desk.listing()['items']:
            self.observe(row)
        review = self.post('review-group', **self.compare(text))
        port = async_port(self)
        request = dict(review['exits'][1], batch=review['batch'], port=port, confirm=True)
        current = self.post('start-group-port', **request)
        self.assertEqual(current['port'], port)
        self.assertNotIn(current['password'], str(self.desk.listing()))
        self.post('start-group-port', 409, **request)
        for token in ('wrong', current['password'], current['password']):
            with socket.create_connection(('127.0.0.1', port), timeout=3) as client:
                client.sendall(b'CONNECT site.invalid:443 HTTP/1.1\r\nHost: site.invalid:443\r\n'
                               b'Proxy-Authorization: ' + basic(token) + b'\r\n\r\n')
                if token == 'wrong':
                    self.assertIn(b' 407 ', client.recv(4096))
                    continue
                with upstream.accept()[0] as proxy:
                    proxy.settimeout(3)
                    headers = proxy.recv(4096)
                    self.assertIn(base64.b64encode(b'user2:provider-sample'), headers)
                    self.assertNotIn(basic(token), headers)
                    proxy.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                    self.assertIn(b' 200 ', client.recv(4096))
        self.desk.scrapoxy_batch.deadline = 0
        self.post('stop-group-port', binding=current['binding'], confirm=True)
        self.post('start-group-port', 409, **request)
        self.assertIsNone(self.desk.listener)


class DesktopGateway(QuickStartFixture):
    def test_check_start_stop_and_restart_on_same_port_with_new_password(self):
        from playwright.sync_api import expect

        self.app.personal.handle('profile-save', dict(name='Exit', storage='session',
                                                      target='https://owner.example.org/ip', exit_lookup=True))
        measurement = personal_check._Measurement(('passed', 10, 'DE', 'passed', 0, 4))
        measurement.country_evidence = ('confirmed', 'DE', 'DE')
        self.enterContext(patch.object(personal_check, 'check_one', return_value=measurement))
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')

        def click(name, confirm=False):
            if confirm:
                self.page.once('dialog', lambda d: d.accept())
            card.get_by_role('button', name=name).click()

        click('Import my exported list')
        card.locator('input[type=file]').set_input_files(
            dict(name='list.txt', mimeType='text/plain', buffer=b'http://login:sample@edge.invalid:8080'))
        click('Review records')
        card.locator('select').first.select_option('session')
        card.get_by_role('checkbox').check()
        click('Import to My proxies', True)
        click('Review all matching accounts')
        card.get_by_label('Saved check profile').select_option(index=1)
        click('Check all matching accounts', True)
        port = async_port(self)
        field = card.get_by_label('Fixed local port')
        field.fill(str(port))
        previous = None
        for _ in range(2):
            expect(field).to_have_value(str(port))
            click('Start protected group gateway', True)
            expect(card).to_contain_text('127.0.0.1:' + str(port))
            click('Show temporary password')
            token = card.locator('code').last.inner_text()
            self.assertEqual(len(token), 32)
            self.assertNotEqual(token, previous)
            for password, status in ((previous or 'bad', b' 407 '), (token, b' 200 ')):
                with socket.create_connection(('127.0.0.1', port), timeout=3) as client:
                    client.sendall(b'GET /status HTTP/1.1\r\nHost: local\r\nProxy-Authorization: '
                                   + basic(password) + b'\r\n\r\n')
                    self.assertIn(status, client.recv(4096))
            previous = token
            click('Stop private gateway', True)
            expect(field).to_be_visible()
            self.assertIsNone(self.app.personal.listener)
            self.assertNotIn(token, card.inner_text())
