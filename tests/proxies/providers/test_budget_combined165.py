"""One owner-declared quota through the actual Desktop route, using disposable stores."""
from datetime import datetime, timezone
import os
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.providers import (
    budget_combined as combined, ledger as provider_ledger, sync as provider_sync,
)
from tests.proxies.providers import test_budgets245 as fixture
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support


ROUTE = '/api/provider-ledger'
NOW = fixture.START + 100
GB = 1_000_000_000


def seed(desk, storage, start, offset, volume, label='Same label'):
    with patch('time.time', return_value=start - 60):
        ticket = desk.handle('preview', dict(text=f'http://{storage}.invalid:8001\nhttp://unused.invalid:8002'))['ticket']
        desk.handle('import', dict(ticket=ticket, storage=storage, provider=label))
    conn = desk._db[storage]
    conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY,bytes INTEGER NOT NULL)')
    a, b = list(provider_ledger._logins(conn, storage))
    fixture.session(conn, a, start + offset, start + offset + 5, volume, storage)
    fixture.session(conn, b, start + offset + 10, start + offset + 15, 20 * GB, storage)
    return a


def pair(data):
    return [dict(storage=row['storage'], key=row['key']) for row in data['accounts'][::2]]


class Combined(unittest.TestCase):
    def setUp(self):
        fixture.Readings.setUp(self)
        self.desk = self.server.app.personal
        self.clock = NOW
        self.enterContext(patch.object(combined, 'time', SimpleNamespace(time=lambda: self.clock)))
        self.login = seed(self.desk, 'session', fixture.START, 0, GB)
        self.system = seed(self.desk, 'system', fixture.START, 30, 2 * GB)
        self.conn = self.desk._db['session']
        self.enterContext(patch.object(self.vault, 'get', side_effect=AssertionError))
        self.enterContext(patch.object(secrets, '_import_keyring', side_effect=AssertionError))
        self.options = self.post(dict(action='combined-options'))
        self.body = dict(action='combined-forecast', issued_at=self.options['issued_at'],
                         start=fixture.START, reset_at=NOW + 100, limit_bytes=6 * GB,
                         accounts=pair(self.options), remaining_bytes=2 * GB)

    def post(self, payload, expected=200):
        reply = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(reply.status_code, expected, reply.text)
        for marker in ('acc_', 'sec_', '.invalid', self.login['account_id'], str(self.home)):
            self.assertNotIn(marker, reply.text)
        return reply.json()

    def test_owner_only_no_writes_exact_rate_one_balance_two_modes(self):
        self.assertEqual(self.server.client.post(ROUTE, json=self.body,
                         headers={'X-Workbench-Token':''}).status_code, 403)
        self.assertEqual(len(self.options['accounts']), 4)
        self.assertEqual(self.options['unavailable'], ['file'])
        self.desk._db.pop('system').close()
        previous = self.desk.path.read_bytes(), self.conn.total_changes
        report = self.post(self.body)
        self.assertEqual(report['totals'], dict(gateway_bytes=3 * GB, external_bytes=GB,
                                                used_bytes=4 * GB, remaining_bytes=2 * GB))
        self.assertEqual(report['forecast'], dict(state='at_risk', daily_bytes=3456 * GB,
                         projected_bytes=8 * GB, remaining_at_reset_bytes=0, excess_bytes=2 * GB, exhaust_at=NOW + 50))
        self.assertFalse(report['billing_period_verified'])
        self.assertEqual(report['payment_status'], 'unknown')
        external = dict(self.body, external_bytes=GB)
        del external['remaining_bytes']
        self.assertEqual(self.post(external), report)
        self.assertEqual(self.post(dict(external, external_bytes=0))['forecast']['state'], 'within_limit')
        empty = self.post(dict(external, external_bytes=4 * GB))['forecast']
        self.assertEqual((empty['state'], empty['exhaust_at'], empty['excess_bytes']), ('exhausted', None, 8*GB))
        self.assertEqual(previous, (self.desk.path.read_bytes(), self.conn.total_changes))
        self.assertNotIn('system', self.desk._db)

    def test_duplicate_selection_invalid_number_period_and_conflicting_balance(self):
        a, b = self.body['accounts']
        for fields in (dict(accounts=[a, a, b]), dict(accounts=[a]), dict(accounts=[a, dict(a, key='a'*32)]),
                       dict(accounts=[a, dict(b, start=NOW-1)]), dict(limit_bytes=True), dict(remaining_bytes=None),
                       dict(remaining_bytes=-1), dict(limit_bytes=2**53), dict(start=NOW), dict(reset_at=NOW),
                       dict(reset_at=NOW+366*86400), dict(external_bytes=0), dict(confirm=True), dict(token='wrong')):
            self.post(dict(self.body, **fields), 400)
        report = self.post(dict(self.body, remaining_bytes=4 * GB))
        self.assertEqual(report['reasons'], ['conflict'])
        self.assertIsNone(report['totals'])
        self.assertIsNone(report['forecast'])

    def test_copied_windows_no_double_charge_gaps_unsettled_or_unattributed(self):
        for sql, reason in (
                ('UPDATE private_gateway_usage SET started=started+30, ended=ended+30 WHERE seq=1', 'duplicate'),
                ('UPDATE private_gateway_usage SET started=started-1 WHERE seq=1', 'session_overlap'),
                ('UPDATE private_gateway_usage SET ended=NULL WHERE seq=1', 'unfinished_session'),
                ('UPDATE private_gateway_usage SET verified=0 WHERE seq=1', 'unverified_session'),
                ('DELETE FROM private_gateway_usage WHERE seq=1', 'no_sessions'),
                ('DELETE FROM private_gateway_session_account WHERE seq=1', 'unassigned'),
                ('UPDATE private_gateway_session_account SET revision=3 WHERE seq=1', 'login_changed'),
                ('UPDATE private_traffic SET bytes=bytes+1', 'history_gap')):
            with self.subTest(sql=sql):
                self.conn.execute('SAVEPOINT baseline')
                self.conn.execute(sql)
                result = self.post(self.body)
                self.assertIn(reason, result['reasons'])
                self.assertIsNone(result['forecast'])
                self.assertIsNone(result['totals'])
                self.conn.execute('ROLLBACK TO baseline')
                self.conn.execute('RELEASE baseline')

    def test_stale_selection_expired_removed_and_locked(self):
        self.clock += 600
        self.post(dict(self.body, reset_at=self.clock+100), 409)
        self.clock = NOW
        self.desk._session.lock()
        self.assertEqual(self.post(self.body, 409)['code'], 'vault_locked')
        self.desk._session.unlock()
        for change in ("expires='2000-01-01'", "status='delete_pending'", 'revision=revision+1'):
            self.conn.execute('SAVEPOINT prior')
            self.conn.execute('UPDATE personal SET ' + change)
            self.assertEqual(self.post(self.body, 409)['code'], 'invalid_selection')
            self.assertEqual(len(self.post({'action':'combined-options'})['accounts']), 2)
            self.conn.execute('ROLLBACK TO prior')
            self.conn.execute('RELEASE prior')

    def test_managed_connection_changes_or_revocation_invalidate_only_that_choice(self):
        provider_sync._setup(self.conn)
        source = 'decodo'
        ref = 'sec_' + '1' * 32
        self.conn.execute('INSERT INTO provider_account VALUES(?,?,0,?,?,?)', (source, ref, NOW-100, NOW+3600, ''))
        self.conn.execute('INSERT INTO provider_link VALUES(?,?,NULL)', (source + ':row', self.login['entry']))
        self.conn.execute('UPDATE private_gateway_session_account SET source=?,source_account_id=? WHERE seq=1',
                          (source, provider_sync._account_id('session', source, ref)))
        self.post(self.body, 409)
        options = self.post(dict(action='combined-options'))
        body = dict(self.body, accounts=pair(options))
        self.assertEqual(self.post(body)['totals']['gateway_bytes'], 3 * GB)
        for sql in ("UPDATE provider_account SET failure='provider_key'",
                    'UPDATE provider_account SET last_sync=last_sync+1',
                    "UPDATE provider_account SET ref='sec_'||lower(hex(randomblob(16)))",
                    'DELETE FROM provider_account', 'DELETE FROM provider_link'):
            with self.subTest(sql=sql):
                self.conn.execute('SAVEPOINT prior')
                self.conn.execute(sql)
                self.assertEqual(self.post(body, 409)['code'], 'invalid_selection')
                self.conn.execute('ROLLBACK TO prior')
                self.conn.execute('RELEASE prior')

    def test_boundary_hold_and_closed_desk(self):
        exact = self.post(dict(self.body, reset_at=NOW + 50))['forecast']
        self.assertEqual((exact['exhaust_at'], exact['state']), (None, 'within_limit'))
        self.conn.execute('CREATE TABLE private_holds(id TEXT PRIMARY KEY,ceiling INTEGER)')
        self.conn.execute('INSERT INTO private_holds VALUES(?,?)', (self.login['entry'], GB))
        self.assertIn('history_gap', self.post(self.body)['reasons'])
        self.conn.execute('DELETE FROM private_holds')
        fixture.session(self.conn, self.login, NOW, None, 100)
        self.assertIn('unfinished_session', self.post(self.body)['reasons'])
        self.desk.close()
        self.assertEqual(self.post(self.body, 409)['code'], 'unavailable')

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_file_lock_unlock_does_not_restore_old_selection(self):
        password = 'only a test file password'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        seed(self.desk, 'file', fixture.START, 60, GB, 'Another name')
        options = self.post(dict(action='combined-options'))
        body = dict(self.body, accounts=pair(options))
        self.assertEqual(self.post(body)['totals']['gateway_bytes'], 4 * GB)
        self.desk.handle('vault-lock', {})
        self.assertEqual(self.post(body, 409)['code'], 'vault_locked')
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual(self.post(body, 409)['code'], 'invalid_selection')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop')
class CombinedBrowser(unittest.TestCase):
    def test_my_proxies_explicit_selection_reading_and_cleanup(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        desk = self.server.app.personal
        desk._factory = secrets.MemoryVault
        now = int(time.time())
        start = now - 3600
        seed(desk, 'session', start, 1, GB)
        seed(desk, 'system', start, 40, 2 * GB)
        area = self.page.locator('#personal-proxies')
        button = lambda name: area.get_by_role('button', name=name, exact=True)
        button('My proxies').click()
        button('Shared quota across stores').click()
        submit = button('Usage forecast')
        expect(submit).to_be_disabled()
        area.get_by_role('checkbox', name='This session').first.check()
        expect(submit).to_be_disabled()
        area.get_by_role('checkbox', name='System password store').first.check()
        expect(area.locator('input:checked')).to_have_count(2)
        for field, stamp in (('From (UTC, inclusive)', start), ('Until (UTC, exclusive)', now + 3600)):
            area.get_by_label(field).fill(web_support.datetime_input(datetime.fromtimestamp(stamp, timezone.utc)))
        area.get_by_label('Limit in GB').fill('6')
        reading = area.get_by_label('Amount (GB)')
        reading.fill('2')
        submit.click()
        expect(area).to_contain_text('Remaining · 2 GB')
        expect(area).to_contain_text('Estimated limit date')
        area.get_by_role('combobox').select_option('external_bytes')
        expect(reading).to_have_value('')
        expect(area).not_to_contain_text('Estimated limit date')
        reading.fill('0,5')
        submit.click()
        expect(area).to_contain_text('Remaining · 2.5 GB')
        self.page.evaluate("document.dispatchEvent(new Event('pwb:vault-change'))")
        expect(reading).to_have_count(0)
        expect(area).not_to_contain_text('Remaining · 2.5 GB')
        button('My proxies').click()
        button('Shared quota across stores').click()
        expect(reading).to_have_value('')
        expect(area.locator('input:checked')).to_have_count(0)
        button('Close').click()
        expect(reading).to_have_count(0)

        # Closing the panel while a real owner reply is in flight must win.
        button('My proxies').click()
        held = []

        def intercept(route):
            if route.request.post_data_json.get('action') == 'combined-options':
                held.append(route)
            else:
                route.fallback()

        self.page.route('**' + ROUTE, intercept)
        with self.page.expect_request(lambda r: r.url.endswith(ROUTE) and
                                     r.post_data_json.get('action') == 'combined-options'):
            button('Shared quota across stores').click()
        button('Close').click()
        route = held.pop()
        with self.page.expect_response('**' + ROUTE):
            route.continue_()
        expect(area).not_to_contain_text('Same label')
        expect(reading).to_have_count(0)
