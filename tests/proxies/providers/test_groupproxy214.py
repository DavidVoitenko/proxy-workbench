"""Owner Desktop, real encrypted file, two local clients and synthetic upstream."""
import base64
import socket
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.proxies.providers import forecast as provider_forecast, ledger as provider_ledger
from proxy_workbench.vpn import personal as vpn_personal
from tests.proxies.own import test_vaultqueue213 as saved
from tests.proxies.own.test_personalrotation209 import spare_port
from tests.web.test_quick_start_browser import QuickStartFixture


def fixture(case):
    case.upstream = case.enterContext(socket.socket())
    case.upstream.bind(('127.0.0.1', 0))
    case.upstream.listen()
    case.upstream.settimeout(4)
    case.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
    text = '\n'.join(f'http://user{n}:test-only@edge.invalid:{case.upstream.getsockname()[1]}' for n in (1, 2, 3))
    plan = saved.SavedGroup.review(case, text)
    case.now = time.time()
    case.rows = case.desk.listing()['items']
    for row, country in zip(case.rows, ('DE', 'NL', 'GB'), strict=True):
        case.observe(row, code=country)
    case.post('save-group', **saved.save_request(plan))
    return case.post('open-group')


def http(case, port, profile):
    client = case.enterContext(socket.create_connection(('127.0.0.1', port), timeout=4))
    basic = base64.b64encode((profile['username'] + ':' + profile['password']).encode())
    client.sendall(b'CONNECT site.invalid:443 HTTP/1.1\r\nHost: site.invalid:443\r\n'
                   b'Proxy-Authorization: Basic ' + basic + b'\r\n\r\n')
    return client


def upstream(case, line):
    proxy = case.enterContext(case.upstream.accept()[0])
    proxy.settimeout(4)
    head = proxy.recv(4096)
    case.assertIn(base64.b64encode(f'user{line}:test-only'.encode()), head)
    proxy.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
    return proxy


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class GroupProfiles(unittest.TestCase):
    setUp = saved.SavedGroup.setUp
    observe = saved.SavedGroup.observe
    post = saved.SavedGroup.post

    def test_exact_membership_and_atomic_start(self):
        plan = fixture(self)
        first, second, _ = plan['exits']
        options = dict(batch=plan['batch'], port=spare_port(), confirm=True, profiles=[first, second])
        for change in (dict(profiles=[first, first]), dict(profiles=[second]), dict(port=True),
                       dict(hard_limit=False), dict(profiles=[first, dict(second, url='x')])):
            self.post('start-group-port', 400, **dict(options, **change))
        for change in (dict(confirm=False), dict(profiles=[first, dict(second, country='GB')]),
                       dict(profiles=[first, dict(second, proof=first['proof'])])):
            self.post('start-group-port', 409, **dict(options, **change))
        taken = self.upstream.getsockname()[1]
        self.assertEqual(self.post('start-group-port', 409, **dict(options, port=taken))['code'], 'scrapoxy_port_busy')
        self.assertEqual(self.desk._db['file'].execute('SELECT count(*) FROM private_gateway_usage').fetchone()[0], 0)
        self.observe(self.rows[1], code='NL', age=1)
        self.post('start-group-port', 409, **options)
        self.assertIsNone(self.desk.listener)

    def test_http_and_socks_stay_on_distinct_logins_and_share_limits(self):
        plan = fixture(self)
        scope = dict(provider='Scrapoxy', storage='file')
        self.desk.handle('provider-budget', dict(scope, limit_bytes=9, period='day', confirm=True))
        self.desk.handle('provider-limits', dict(storage='file', limits={'Scrapoxy':2}))
        ledger = provider_ledger.handler(self.server.app, dict(scope, days=1))
        login = next(r for r in ledger['accounts'] if r['entry_code'] == self.rows[1]['id'][-12:])
        edit = dict(scope, days=1, limit_bytes=4, period='day', confirm=True,
                    **{k:login[k] for k in ('account_id', 'revision', 'version', 'expires')})
        result = provider_ledger.handler(self.server.app, edit)
        edit['version'] = next(r['version'] for r in result['accounts'] if r['account_id'] == edit['account_id'])
        port = spare_port()
        current = self.post('start-group-port', profiles=plan['exits'][:2], port=port, batch=plan['batch'], confirm=True)
        a, b = current['profiles']
        self.assertNotEqual(a['password'], b['password'])
        self.assertNotIn(a['password'], str(self.desk.listing()))
        self.assertEqual(self.desk.listener.info()['provider_queue']['limit'], 2)
        with self.assertRaisesRegex(personal.PersonalError, 'disconnect_first'):
            self.desk.handle('delete', dict(ids=[self.rows[1]['id']]))
        with self.assertRaisesRegex(personal.PersonalError, 'disconnect_first'):
            provider_ledger.handler(self.server.app, edit)
        wrong = http(self, port, dict(a, username=b['username']))
        self.assertIn(b' 407 ', wrong.recv(4096))
        left = http(self, port, a)
        first = upstream(self, 1)
        self.assertIn(b' 200 ', left.recv(4096))
        right = self.enterContext(socket.create_connection(('127.0.0.1', port), timeout=4))
        right.sendall(b'\x05\x01\x02')
        self.assertEqual(right.recv(2), b'\x05\x02')
        def field(value):
            return bytes([len(value)]) + value.encode()
        right.sendall(b'\x01' + field(b['username']) + field(b['password']))
        self.assertEqual(right.recv(2), b'\x01\x00')
        right.sendall(b'\x05\x01\x00\x03' + field('site.invalid') + b'\x01\xbb')
        second = upstream(self, 2)
        self.assertEqual(right.recv(10)[:2], b'\x05\x00')
        second.sendall(b'second')
        self.assertEqual(right.recv(20), b'seco')
        first.sendall(b'first-login')
        self.assertEqual(left.recv(20), b'first')
        # The socket can become readable before the relay commits its meter.
        end = time.monotonic() + 3
        while (usage := [r['traffic_bytes'] for r in self.desk.listing()['items']]) != [5, 4, 0]:
            if time.monotonic() >= end:
                self.fail(f'Incorrect persisted traffic counters: {usage}')
            time.sleep(.01)
        forecast = provider_forecast.handler(self.server.app, dict(action='quota-watch', storage='file'))
        group = next(group for group in forecast['groups'] if group['provider'] == 'Scrapoxy')
        active = next(item for item in group['accounts'] if item['account_id'] == login['account_id'])
        meter = next(item for item in active['meters'] if item['scope'] == 'individual')
        self.assertEqual((meter['state'], meter['used_bytes'], group['shared']['used_bytes']), ('exhausted', 4, 9))
        self.assertIn(b' 429 ', http(self, port, a).recv(4096))
        self.post('stop-group-port', binding=current['binding'], confirm=True)
        self.assertEqual([r['traffic_bytes'] for r in self.desk.listing()['items']], [5, 4, 0])
        self.assertEqual(self.desk.handle('provider-budget', scope)['budget']['used_bytes'], 9)
        saved_counts = self.desk._db['file'].execute('SELECT downloaded FROM private_gateway_usage ORDER BY seq')
        self.assertEqual([row[0] for row in saved_counts], [5, 4])

    def test_time_and_denied_connection_never_change_account(self):
        plan = fixture(self)
        port = spare_port()
        current = self.post('start-group-port', profiles=plan['exits'][1:], port=port, batch=plan['batch'], confirm=True)
        last = current['profiles'][1]
        client = http(self, port, last)
        with self.upstream.accept()[0] as proxy:
            self.assertIn(base64.b64encode(b'user3:test-only'), proxy.recv(4096))
            proxy.sendall(b'HTTP/1.1 403 Forbidden\r\n\r\n')
        self.assertIn(b' 502 ', client.recv(4096))
        with patch.object(vpn_personal, 'MAX_AGE', 1):
            self.assertIn(b' 407 ', http(self, port, last).recv(4096))
        self.upstream.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.upstream.accept()
        self.desk.handle('disconnect', {})
        self.assertIsNone(self.desk.listener)


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class Desktop(QuickStartFixture):
    observe = saved.SavedGroup.observe
    post = saved.SavedGroup.post

    def test_choose_profiles_and_use_displayed_local_login(self):
        from playwright.sync_api import expect

        self.desk = self.app.personal
        self.desk.handle('vault-create', dict(password=saved.PHRASE, confirm=True))
        fixture(self)
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        card.get_by_role('button', name='Open saved Scrapoxy group').click()
        card.get_by_label('Assign clients to different accounts').check()
        start = card.get_by_role('button', name='Start protected group gateway')
        card.get_by_role('checkbox', name='Line 1 · DE').check()
        expect(start).to_be_disabled()
        card.get_by_role('checkbox', name='Line 3 · GB').check()
        port = spare_port()
        card.get_by_label('Fixed local port').fill(str(port))
        self.page.once('dialog', lambda d: d.accept())
        start.click()
        line = card.get_by_role('group', name='Line 3 · GB')
        expect(line).to_contain_text('workbench-3')
        line.get_by_role('button', name='Show temporary password').click()
        password = line.locator('code').inner_text()
        client = http(self, port, dict(username='workbench-3', password=password))
        upstream(self, 3)
        self.assertIn(b' 200 ', client.recv(4096))
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Stop private gateway').click()
        expect(card.get_by_label('Fixed local port')).to_be_visible()
        self.assertNotIn(password, card.inner_text())
        self.assertIsNone(self.desk.listener)
