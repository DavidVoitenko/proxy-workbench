"""Offline comparison of two complete provider readings via Desktop."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import usage as personal_usage
from proxy_workbench.proxies.providers import invoice as provider_invoice, ledger as provider_ledger
from tests.proxies.own import test_provider_usage as gateway, test_royal241 as royal
from tests.support import web_support
from tests.support.offline_guard import offline_network


ROUTE = '/api/provider-invoice'
PROVIDER = 'IPRoyal Residential'
START = 1755000000
END = START + 60


def session(conn, login, began, ended, size, storage='session'):
    with patch('time.time', return_value=began):
        seq = personal_usage.begin(conn, login['label'], access_id=login['entry'], storage=storage,
                                   revision=login['revision'])
    if ended is not None:
        with patch('time.time', return_value=ended - 1):
            personal_usage.settle(conn, seq, dict(bytes_up=4, bytes_down=size - 4, failed_bytes=3,
                                                  requests=2, errors=1, verified=True), size)
        conn.execute('INSERT INTO private_traffic VALUES(?,?) ON CONFLICT(id) DO UPDATE SET bytes=bytes+excluded.bytes',
                     (login['entry'], size))


def prepare(test, *, provider=PROVIDER, storage='session'):
    desk = test.server.app.personal
    with patch('time.time', return_value=START - 100):
        if provider == PROVIDER:
            reply = royal.page(royal.row(1), royal.row(2))
            desk.sync.transport = httpx.MockTransport(lambda req: httpx.Response(200, json=reply))
            options = dict(source='iproyalresi', storage=storage)
            result = desk.handle('provider-preview', dict(options, key=royal.TOKEN, protocol='http'))
            desk.handle('provider-connect', dict(options, ticket=result['ticket'], confirm=True))
            desk.sync.transport = httpx.MockTransport(lambda req: test.fail('unexpected provider request'))
        else:
            ticket = desk.handle('preview', dict(text='http://one.invalid:8001\nhttp://two.invalid:8001'))['ticket']
            desk.handle('import', dict(ticket=ticket, provider=provider, storage=storage))
    conn = test.conn = desk._db[storage]
    conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY,bytes INTEGER NOT NULL)')
    a, b = test.logins = list(provider_ledger._logins(conn, storage))
    session(conn, a, START, START + 10, 100, storage)
    session(conn, b, START + 12, END, 50, storage)
    test.ids = [a['account_id'], b['account_id']]
    test.base = dict(storage=storage, provider=provider, start=START, end=END)
    test.body = dict(test.base, action='readings', unit='B', decimal='.', rows=[
        [test.ids[0], str(START), 'B', '100'], [test.ids[1], str(START), 'B', '500'],
        [test.ids[1], str(END), 'B', '540'], [test.ids[0], str(END), 'B', '217']])


class Readings(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.vault = secrets.MemoryVault()
        self.server.app.personal._factory = lambda: self.vault
        self.server.app.personal.schedule.background = False

    def post(self, error=None, **changes):
        with patch.object(self.vault, 'get', side_effect=AssertionError):
            reply = self.server.client.post(ROUTE, json=dict(self.body, **changes))
        self.assertEqual(reply.status_code, 200)
        result = reply.json()
        royal.redacted(self, result)
        self.assertEqual(result.get('code'), error, result)
        self.assertEqual(result['ok'], error is None)
        if error:
            self.assertFalse(set(result) - {'ok', 'code', 'row'})
            return
        report = result['report']
        for marker in [*self.ids, self.base['provider'], 'acc_', 'sec_', str(self.home)]:
            self.assertNotIn(marker, json.dumps(report))
        return report

    def test_iproyal_per_login_not_shared_endpoint_inclusive_start_exclusive_end(self):
        prepare(self)
        session(self.conn, self.logins[1], END, END + 4, 12)
        changes = self.conn.total_changes
        report = self.post()
        self.assertEqual(report['schema'], 'provider-readings/1')
        self.assertEqual((report['invoice'], report['billing_period_verified'], report['payment_status']),
                         (False, False, 'unknown'))
        self.assertEqual(report['totals'], dict(provider_change_bytes=157, gateway_bytes=150, failed_bytes=6,
                                               sessions=2, provider_minus_gateway_bytes=7, different=2))
        self.assertEqual([r['provider_minus_gateway_bytes'] for r in report['accounts']], [17, -10])
        self.assertEqual(self.post(rows=self.body['rows'][::-1]), report)
        self.assertEqual(self.conn.total_changes, changes)
        self.post('vault_locked', storage='file')

    def test_other_provider_system_index_decimal_binary_exact_and_invoice_regression(self):
        prepare(self, provider='Local example', storage='system')
        self.server.app.personal._db.pop('system').close()
        rows = deepcopy(self.body['rows'])
        for row, value in zip(rows, ['0,5', '0', '1', '0,5']):
            row[2:] = ['KiB', value]
        report = self.post(unit='KiB', decimal=',', rows=rows)
        self.assertEqual(report['totals']['provider_change_bytes'], 1024)
        for row in rows:
            row[2] = 'GB'
        rows[2][3] = '0,000000001'
        self.assertEqual(self.post(unit='GB', decimal=',', rows=rows)['totals']['provider_change_bytes'], 1)
        report = self.post(action='compare', timed=False, currency=None, rows=[[self.ids[0], '100', None, None]])
        self.assertEqual(report['schema'], 'provider-invoice/1')

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_encrypted_readings_require_an_open_store(self):
        desk = self.server.app.personal
        desk.handle('vault-create', dict(password='temporary fixture phrase', confirm=True))
        prepare(self, provider='Local example', storage='file')
        result = self.post()
        self.assertEqual(result['totals']['gateway_bytes'], 150)
        desk.handle('vault-lock', {})
        self.post('vault_locked')

    def test_empty_or_pruned_history_foreign_logins_and_overflow(self):
        prepare(self)
        rows = deepcopy(self.body['rows'])
        rows[0][0] = rows[3][0] = 'c' * 32
        self.post('counter_mapping', rows=rows)
        rows = deepcopy(self.body['rows'])
        rows[2][3] = rows[3][3] = str(2**53 - 1)
        self.post('invalid_number', rows=rows)
        self.conn.execute('UPDATE private_traffic SET bytes=bytes+1')
        self.post('history_gap')
        self.conn.execute('DELETE FROM private_gateway_usage')
        self.post('history_gap')

    def test_strict_endpoints_ids_units_fractional_bytes_resets_and_shape(self):
        prepare(self)
        for changes in (dict(start=True), dict(end=START), dict(end=10**10), dict(start=START - 366 * 86400)):
            self.post('invalid_time', **changes)
        self.post('invalid_request', token='secret')
        self.post('invalid_request', unit='gb')
        self.post('invalid_request', decimal=' ')
        self.post('counter_mapping', rows=self.body['rows'][1:])
        self.post('counter_mapping', rows=[self.body['rows'][0], self.body['rows'][3]])
        for column, value, error in [(0, 'a' * 32, 'counter_mapping'), (0, self.ids[0], 'counter_mapping'),
                                     (0, 'username', 'counter_mapping'), (1, str(END - 1), 'invalid_time'),
                                     (1, '2025-08-12T12:00:00', 'invalid_time'), (2, 'GB', 'unit_mismatch'),
                                     (3, '499', 'counter_reset'),
                                     *((3, value, 'invalid_number') for value in (
                                         '9007199254740992', '-3', '0.1', '5e2', ' 540', 'NaN', 540, True, None))]:
            with self.subTest(column=column, value=value):
                rows = deepcopy(self.body['rows'])
                rows[2][column] = value
                self.post(error, rows=rows)
        self.assertEqual(self.post()['totals']['provider_minus_gateway_bytes'], 7)

    def test_missing_unattributed_unverified_and_changed_history_reject_all_accounts(self):
        prepare(self)
        session(self.conn, self.logins[0], END - 8, END - 4, 30)
        for sql, reason in (
                ('DELETE FROM private_gateway_usage WHERE seq=1', 'history_gap'),
                ('DELETE FROM private_gateway_session_account WHERE seq=1', 'unassigned'),
                ('UPDATE private_gateway_session_account SET revision=2', 'login_changed'),
                ("UPDATE private_gateway_session_account SET source='manual'", 'login_changed'),
                ("UPDATE provider_account SET ref='sec_'||lower(hex(randomblob(16)))", 'login_changed'),
                ('UPDATE private_gateway_usage SET verified=0 WHERE seq=1', 'unverified_session'),
                ('UPDATE private_gateway_usage SET started=started-1 WHERE seq=1', 'session_overlap'),
                ('UPDATE private_gateway_usage SET ended=ended+1 WHERE seq=2', 'session_overlap'),
                ('UPDATE private_gateway_usage SET ended=NULL WHERE seq=1', 'unfinished_session'),
                ('DELETE FROM private_traffic', 'history_gap')):
            with self.subTest(sql=sql):
                self.conn.execute('SAVEPOINT mutate')
                try:
                    self.conn.execute(sql)
                    self.post(reason)
                finally:
                    self.conn.execute('ROLLBACK TO mutate')
                    self.conn.execute('RELEASE mutate')


class LocalGateway(unittest.TestCase):
    setUp = gateway.ProviderUsage.setUp
    check = gateway.ProviderUsage.check
    add = gateway.ProviderUsage.add
    connect = gateway.ProviderUsage.connect
    client = gateway.ProviderUsage.client
    wait = gateway.ProviderUsage.wait
    relay = gateway.ProviderUsage.relay
    disconnect = gateway.ProviderUsage.disconnect

    def test_live_loopback_meter_first_session_failed_bytes_count_once(self):
        conn = self.desk._db['session']
        conn.execute('UPDATE accesses SET created_at=?', (START - 30,))
        self.now = START + 2
        self.connect()
        sent = sum(self.relay())
        failed = sum(self.relay(403))
        self.disconnect()
        code = next(provider_ledger._logins(conn, 'session'))['account_id']
        payload = dict(action='readings', provider='Alpha West', storage='session', start=START, end=END,
                       unit='B', decimal='.', rows=[[code, str(START), 'B', '0'],
                                                   [code, str(END), 'B', str(sent + failed)]])
        reply = provider_invoice.handler(SimpleNamespace(personal=self.desk), payload)
        self.assertTrue(reply['ok'], reply)
        total = reply['report']['totals']
        self.assertEqual(total['provider_minus_gateway_bytes'], 0)
        self.assertEqual(total['failed_bytes'], failed)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(unittest.TestCase):
    def test_manual_import_reversed_rows_reset_failure_and_download(self):
        from datetime import datetime, timezone
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        prepare(self)
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Compare provider counters').click()
        area.get_by_label('Provider', exact=True).fill(PROVIDER)
        for i, at in enumerate([START, END]):
            area.locator('input[type=datetime-local]').nth(i).fill(
                web_support.datetime_input(datetime.fromtimestamp(at, timezone.utc)))
        area.get_by_role('button', name='Load account IDs').click()
        for i, (first, last) in enumerate([('100', '217'), ('500', '540')], 1):
            area.get_by_label(f'Initial reading #{i}').fill(first)
            area.get_by_label(f'Final reading #{i}').fill(last)
        compare = area.get_by_role('button', name='Compare with local traffic')
        download = area.get_by_role('button', name='Download anonymous JSON')
        compare.click()
        expect(area).to_contain_text('Provider minus gateway, bytes 7')
        expect(area).to_contain_text('cannot verify a billing period')
        expect(download).to_be_visible()
        area.get_by_label('Final reading #2').fill('499')
        expect(download).to_have_count(0)
        compare.click()
        expect(area).to_contain_text('A counter fell')

        def upload(side, at, values):
            csv = 'account_id,at,unit,used\n' + ''.join(
                f'{code},{at},B,{value}\n' for code, value in reversed(list(zip(self.ids, values))))
            area.locator('input[type=file]').nth(side).set_input_files(
                dict(name='fixture.csv', mimeType='text/csv', buffer=csv.encode()))

        upload(1, END - 1, [217, 540])
        expect(area).to_contain_text('Check the timestamps')
        expect(area.get_by_label('Final reading #1')).to_have_value('')
        upload(1, END, [217, 540])
        expect(area.get_by_label('Final reading #1')).to_have_value('217')
        upload(0, START, [103, 501])
        expect(area.get_by_label('Initial reading #1')).to_have_value('103')
        compare.click()
        expect(area).to_contain_text('Provider minus gateway, bytes 3')
        with self.page.expect_download() as saved:
            download.click()
        report = json.loads(saved.value.path().read_text())
        self.assertEqual(report['totals']['provider_minus_gateway_bytes'], 3)
        for marker in [*self.ids, PROVIDER, 'fixture.csv']:
            self.assertNotIn(marker, json.dumps(report))
        royal.redacted(self, area.inner_text())
        area.get_by_label('Traffic unit').select_option('GB')
        expect(download).to_have_count(0)

        self.page.locator('#lang-toggle').click()
        self.page.locator('#lang-menu [data-code=ru]').click()
        area.get_by_role('button', name='Расход по аккаунтам').click()
        area.get_by_label('Провайдер', exact=True).fill(PROVIDER)
        area.get_by_role('button', name='Сверить счётчики провайдера').click()
        expect(area.get_by_label('Провайдер', exact=True)).to_have_value(PROVIDER)
        expect(area).to_contain_text('Загрузить ID доступов')
        expect(area).not_to_contain_text('workspace.')
