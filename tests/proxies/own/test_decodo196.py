"""One real Desktop and one synthetic Decodo account. No provider traffic."""
import json
import os
from pathlib import Path
import tempfile
import unittest

import httpx

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import secrets
from tests.proxies.checks import test_personal_browser as browser
from tests.support.offline_guard import offline_network


KEY = 'fake-api-token-decodo'
LOGIN = 'synthetic_customer'
PASSWORD = 'local-only !proxy-password'
FORM = dict(key=KEY, username=LOGIN, secret=PASSWORD)
USER = dict(id=14, username=LOGIN, status='active', service_type='residential_proxies',
            traffic=1.13, traffic_limit=10, traffic_count_from=None, created_at='2026-03-23 13:08:00')
GATE = dict(location='Random', hostname='gate.decodo.com', port_range='7000')


def simulate(case):
    case.users = [dict(USER, id=22, username='different'), USER.copy()]
    case.gates = [dict(location='Canada', hostname='ca.decodo.com', port_range='20000'), GATE.copy()]
    case.calls = []

    def respond(request):
        case.calls.append(request.url.path)
        case.assertEqual(request.method, 'GET')
        case.assertEqual(request.content, b'')
        case.assertNotIn('cookie', request.headers)
        for marker in (LOGIN, PASSWORD):
            case.assertNotIn(marker, str(dict(request.headers)))
        if request.url.path == '/v2/sub-users':
            case.assertEqual(str(request.url), 'https://api.decodo.com/v2/sub-users')
            case.assertEqual(request.headers.get('authorization'), KEY)
            body = case.users
        else:
            case.assertEqual(str(request.url), 'https://api.decodo.com/v2/endpoints/random')
            case.assertNotIn('authorization', request.headers)
            body = case.gates
        if isinstance(body, httpx.Response):
            return body
        return httpx.Response(200, json=body, headers={'Set-Cookie':'account=private; Path=/'})

    case.desk.sync.transport = httpx.MockTransport(respond)


class Decodo(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        self.start()

    def start(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(self.desk.close)
        simulate(self)
        self.desk.sync.start()

    def call(self, operation, storage='system', **fields):
        result = self.desk.handle('provider-' + operation, dict(source='decodo', storage=storage, **fields))
        for marker in (KEY, LOGIN, PASSWORD):
            self.assertNotIn(marker, json.dumps(result))
        return result

    def connect(self, storage='system', **options):
        plan = self.call('preview', storage, **FORM)
        self.assertEqual(plan['added'], 1)
        return self.call('connect', storage, ticket=plan['ticket'], confirm=True, **options)

    def test_persistent_scheduled_sync_then_disconnect(self):
        reply = self.connect(automatic=True)
        self.assertEqual(reply['usage_gb'], dict(used=1.13, limit=10))
        self.assertEqual(self.calls, ['/v2/sub-users', '/v2/endpoints/random'])
        row, = self.desk.handle('list', {})['items']
        self.assertEqual((row['proxy'], row['managed_by']), ('https://gate.decodo.com:7000', 'Decodo'))
        self.assertNotIn(LOGIN, str(row))
        self.assertEqual(len(self.vault.refs()), 2)
        self.desk.close()
        self.start()
        self.assertEqual(self.call('status')['usage_gb'], dict(used=1.13, limit=10))
        self.assertEqual(self.calls, [])
        self.users[1].update(traffic=2, traffic_limit=None)
        conn = self.desk._db['system']
        conn.execute("UPDATE provider_account SET next_sync=1 WHERE source='decodo'")
        self.desk.sync._fetch('system', None, scheduled=True, source='decodo')
        self.assertEqual(self.call('status')['usage_gb'], dict(used=2, limit=None))
        self.assertEqual(self.desk.handle('list', {})['items'], [row])
        self.assertFalse(self.call('disconnect', confirm=True)['connected'])
        self.assertEqual(conn.execute('SELECT count(*) FROM provider_usage_snapshot').fetchone()[0], 0)
        self.assertEqual(len(self.vault.refs()), 1)
        self.assertNotIn('managed', self.desk.handle('list', {})['items'][0])

    def test_errors_never_relink_a_recreated_login_or_drop_the_previous_reading(self):
        self.connect()
        before = self.desk.handle('list', {})['items']
        for users, error in (
                ([], 'decodo_unavailable'), ([dict(USER, id=81)], 'provider_conflict'),
                ([USER, dict(USER, id=92)], 'provider_format'),
                ([dict(USER, traffic_limit=1)], 'decodo_exhausted'),
                ([dict(USER, traffic=True)], 'provider_format'),
                ([dict(USER, status='unknown')], 'provider_format'),
                (httpx.Response(401, text=KEY), 'provider_key'),
                (httpx.Response(200, content=b'[{"id":1,"id":2}]'), 'provider_format'),
                (httpx.Response(302, headers={'location':'https://other.invalid'}), 'provider_unavailable')):
            with self.subTest(error=error):
                self.users = users
                with self.assertRaises(personal.PersonalError) as caught:
                    self.call('refresh')
                self.assertEqual(caught.exception.code, error)
                self.assertEqual(self.call('status')['usage_gb']['used'], 1.13)
                self.assertEqual(self.desk.handle('list', {})['items'], before)
        self.assertEqual(len(self.vault.refs()), 2)

    def test_wrong_gateway_or_partial_response_cannot_receive_a_login(self):
        for gates in ([dict(GATE, hostname='wrong.invalid')], [GATE, GATE], [dict(GATE, port_range='1234')],
                      httpx.Response(200, json=[GATE], headers={'Content-Range':'bytes 0-5/10'})):
            self.gates = gates
            with self.assertRaisesRegex(personal.PersonalError, 'provider_format'):
                self.call('preview', **FORM)
        self.assertEqual(self.desk.handle('list', {})['items'], [])
        self.assertFalse(self.vault.refs())

    def test_private_ticket_and_encrypted_storage(self):
        phrase = 'private-test-vault-password'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        plan = self.call('preview', 'file', **FORM)
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
            self.call('connect', 'file', ticket=plan['ticket'], username=LOGIN, confirm=True)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('connect', 'file', ticket=plan['ticket'], confirm=True)
        self.connect('file')
        self.desk.handle('vault-lock', {})
        for marker in (KEY, LOGIN, PASSWORD):
            self.assertNotIn(marker.encode(), (self.home / 'personal.pwv').read_bytes())
        self.desk.handle('vault-unlock', dict(password=phrase))
        self.assertEqual(self.call('refresh', 'file')['unchanged'], 1)
        self.assertTrue(backup_guard.contains_credential({'source':'decodo', 'key':KEY}))

    def test_invalid_key_or_password_never_reaches_transport(self):
        for fields in (dict(key=KEY+'\n'), dict(username=''), dict(secret=KEY), dict(secret='\n')):
            with self.assertRaisesRegex(personal.PersonalError, 'provider_key'):
                self.call('preview', **(FORM | fields))
        self.assertEqual(self.calls, [])

    def test_retry_after_applies_to_the_api_key_even_with_another_login(self):
        self.users = httpx.Response(429, headers={'Retry-After':'7200'})
        for login in (LOGIN, 'second_customer'):
            with self.assertRaisesRegex(personal.PersonalError, 'provider_rate'):
                self.call('preview', **dict(FORM, username=login))
        self.assertEqual(self.calls, ['/v2/sub-users'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_sync_in_sources(self):
        from playwright.sync_api import expect
        self.desk = self.server.app.personal
        simulate(self)
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Providers · Webshare').click()
        area.locator('select:has(option[value=decodo])').select_option('decodo')
        inputs = [('Decodo API key', KEY), ('Residential proxy username', LOGIN),
                  ('Residential proxy password', PASSWORD)]
        for label, value in inputs:
            area.get_by_label(label, exact=True).fill(value)
        area.get_by_role('button', name='Preview list').click()
        connect = area.get_by_role('button', name='Connect and import')
        expect(connect).to_be_visible()
        for label, value in inputs:
            expect(area.get_by_label(label, exact=True)).to_have_value('')
            self.assertNotIn(value, area.inner_text())
        self.assertEqual(self.desk.handle('list', {})['items'], [])
        connect.click()
        expect(area).to_contain_text('Managed entries 1')
        expect(area).to_contain_text('Decodo traffic used · 1.13 GB')
        self.users[1].update(traffic=2.5)
        area.get_by_role('button', name='Refresh Decodo').click()
        expect(area).to_contain_text('Decodo traffic used · 2.5 GB')
        self.assertEqual(len(self.calls), 4)
