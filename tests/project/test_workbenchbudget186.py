"""One session against the saved per-provider quota watch. Loopback and RAM only."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.proxies.providers import test_budgets245 as fixture
from tests.proxies.checks import test_personal_browser as browser


ROUTE = '/api/provider-ledger'
WATCH = dict(action='quota-watch', storage='session')
GB = 1_000_000_000


def seed(server):
    desk = server.app.personal
    scope = dict(provider='Alpha', storage='session')
    ids = {}

    def add(name, label='Alpha', **fields):
        text = f'http://user:hidden-marker@{name}.invalid:8080'
        ticket = desk.handle('preview', dict(text=text))['ticket']
        rows = desk.handle('import', dict(ticket=ticket, storage='session', provider=label, **fields))['items']
        key, = {r['id'] for r in rows} - set(ids.values())
        ids[name] = key

    add('plain')
    add('monthly', 'alpha')
    add('tie', limit_mb=2000)
    add('small', limit_mb=1000)
    add('held', limit_mb=1000)
    add('expired', expires='2001-01-01')
    add('huge', limit_mb=10**12)
    add('zero')
    add('uncapped', 'Beta')
    add('max', 'Gamma')
    desk.handle('provider-budget', dict(scope, limit_bytes=3 * GB, period='day', confirm=True))
    desk.handle('provider-budget', dict(scope, provider='Gamma', limit_bytes=2**53-1, period='day', confirm=True))
    conn = desk._db['session']
    with conn:
        conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY,bytes INTEGER NOT NULL)')
        conn.execute('INSERT INTO private_traffic VALUES(?,1)', (ids['small'],))
        conn.execute('CREATE TABLE private_holds(id TEXT PRIMARY KEY,ceiling INTEGER NOT NULL)')
        conn.execute('INSERT INTO private_holds VALUES(?,?)', (ids['held'], GB // 2))
        conn.execute('UPDATE private_provider_budget SET used_bytes=? WHERE limit_bytes=?', (GB, 3 * GB))

    body = dict(scope, days=1)
    accounts = server.client.post(ROUTE, json=body).json()['accounts']
    for name, amount in [('monthly', GB), ('tie', 2 * GB), ('zero', 0)]:
        row = next(r for r in accounts if r['entry_code'] == ids[name][-12:])
        fields = {k: row[k] for k in ('account_id', 'revision', 'version', 'expires')}
        reply = server.client.post(ROUTE, json=dict(body, **fields, limit_bytes=amount, period='month', confirm=True))
        assert reply.status_code == 200, reply.text
    return conn, ids


class SessionReport(unittest.TestCase):
    setUp = fixture.Readings.setUp

    def test_partial_hold_unsafe_lifetime_and_live_account_do_not_hide_other_logins(self):
        desk = self.server.app.personal
        conn, ids = seed(self.server)
        changes = conn.total_changes
        live = SimpleNamespace(access_id=ids['plain'], storage='session', provider_budget=None)
        with patch.object(desk, 'listener', live):
            reply = self.server.client.post(ROUTE, json=WATCH)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertNotIn('hidden-marker', reply.text)
        self.assertNotIn('.invalid', reply.text)
        alpha, beta, gamma = reply.json()['groups']
        self.assertEqual(alpha['shared']['remaining_bytes'], 2 * GB)
        self.assertIsNone(beta['shared'])
        self.assertEqual(gamma['shared']['remaining_bytes'], 2**53-1)
        rows = {r['entry_code']: r for r in alpha['accounts']}
        self.assertTrue(rows[ids['plain'][-12:]]['running'])
        self.assertTrue(rows[ids['expired'][-12:]]['expired'])
        held, = rows[ids['held'][-12:]]['meters']
        self.assertEqual((held['state'], held['remaining_bytes']), ('unconfirmed', GB // 2))
        huge, = rows[ids['huge'][-12:]]['meters']
        self.assertEqual(huge['state'], 'unconfirmed')
        for field in ('limit_bytes', 'used_bytes', 'remaining_bytes', 'exhaust_at'):
            self.assertIsNone(huge[field])
        self.assertEqual(conn.total_changes, changes)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SessionBrowser(unittest.TestCase):
    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.conn, self.ids = seed(self.server)
        self.area = self.page.locator('#personal-providers')
        self.area.get_by_role('button', name='Account readiness and quota alerts').click()
        self.plan = self.area.locator('section').filter(has=self.page.locator('[name=quota-session-gb]'))
        self.volume = self.plan.get_by_label('Planned traffic in both directions (GB)')
        self.volume.wait_for()

    def test_minimum_ties_exact_fit_no_history_no_mutation_or_plan_request(self):
        from playwright.sync_api import expect
        def row(name):
            return self.plan.locator('li').filter(has_text='personal-' + self.ids[name][-12:])

        requests = []
        self.page.on('request', lambda r: requests.append(r.post_data_json) if r.url.endswith(ROUTE) else None)
        before = self.conn.total_changes
        self.volume.fill('1')
        expect(self.plan.locator('li')).to_have_count(8)
        expect(self.plan).to_contain_text('Shared provider limit · 2 GB')
        expect(row('plain')).to_contain_text('2 GB until the first limit · Shared provider limit · Fits local limits · 1 GB left')
        expect(row('tie')).to_contain_text('Shared provider limit + Login limit for the period + Cumulative login limit')
        expect(row('monthly')).to_contain_text('Login limit for the period · Fits local limits · 0 GB left')
        expect(row('small')).to_contain_text('0.999999999 GB until the first limit · Cumulative login limit · Short by 0.000000001 GB')
        expect(row('zero')).to_contain_text('0 GB until the first limit · Login limit for the period · Short by 1 GB')
        for name in ('held', 'huge'):
            expect(row(name)).to_contain_text('Balance needs verification · Cumulative login limit')
            expect(row(name)).not_to_contain_text('Fits')
        expect(row('expired')).to_contain_text('Recorded access has expired 2001-01-01')
        expect(row('expired')).not_to_contain_text('Fits')
        self.volume.fill('2,000000001')
        expect(row('plain')).to_contain_text('Short by 0.000000001 GB')
        self.plan.locator('select').select_option(label='Beta')
        expect(self.plan.locator('li')).to_have_count(1)
        expect(row('uncapped')).to_contain_text('No local traffic limit')
        expect(self.plan).not_to_contain_text('Fits')
        self.plan.locator('select').select_option(label='Gamma')
        for bad in ['0', '1e3', '-1', '0.0000000001', '9007199.254740992']:
            self.volume.fill(bad)
            expect(self.plan.locator('li')).to_have_count(0)
            expect(self.plan).to_contain_text('9 decimal places')
        self.volume.fill('9007199.254740991')
        expect(row('max')).to_contain_text('9007199.254740991 GB until the first limit')
        expect(row('max')).to_contain_text('Fits local limits · 0 GB left')
        self.volume.fill('')
        expect(self.plan.locator('li')).to_have_count(0)
        self.assertEqual([r for r in requests if r.get('action') != 'quota-alerts'], [])
        self.assertEqual(self.conn.total_changes, before)
        self.assertNotIn('hidden-marker', self.area.inner_html())

    def test_invalidate_refresh_shared_reservation_and_store_change(self):
        from playwright.sync_api import expect
        self.volume.fill('1')
        expect(self.plan).to_contain_text('Fits local limits')
        self.page.evaluate("document.dispatchEvent(new Event('pwb:personal-change'))")
        expect(self.volume).to_be_disabled()
        expect(self.plan).not_to_contain_text('Fits')
        with self.conn:
            self.conn.execute('UPDATE private_provider_budget SET hold=? WHERE limit_bytes=?', (b'h' * 16, 3 * GB))
        self.area.get_by_role('button', name='Refresh', exact=True).click()
        expect(self.volume).to_be_enabled()
        expect(self.volume).to_have_value('')
        self.volume.fill('1')
        expect(self.plan).not_to_contain_text('Fits')
        expect(self.plan.locator('li').filter(has_text='Balance needs verification · Shared provider limit')).to_have_count(8)
        self.area.locator('select').first.select_option('system')
        expect(self.plan).to_have_count(0)

    def test_old_snapshot_rechecked_on_input(self):
        from playwright.sync_api import expect
        self.volume.fill('1')
        expect(self.plan).to_contain_text('Fits local limits')
        self.page.evaluate('() => { const old = Date.now(); Date.now = () => old + 600000; }')
        self.volume.fill('2')
        expect(self.volume).to_be_disabled()
        expect(self.plan).to_contain_text('Refresh the report')
        expect(self.plan.locator('li')).to_have_count(0)

    def test_running_gateway_prevents_fit_for_shared_group_only(self):
        from playwright.sync_api import expect
        live = SimpleNamespace(access_id=self.ids['plain'], storage='session', provider_budget=None)
        with patch.object(self.server.app.personal, 'listener', live):
            self.area.get_by_role('button', name='Refresh', exact=True).click()
            self.volume.fill('1')
            expect(self.plan.locator('li').filter(has_text='Gateway in use')).to_have_count(8)
            expect(self.plan).not_to_contain_text('Fits')
            self.plan.locator('select').select_option(label='Gamma')
            expect(self.plan).to_contain_text('Fits local limits')
