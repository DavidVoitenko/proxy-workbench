"""One fixed series, synthetic measurements and a real offline Desktop download."""
import base64
import gzip
import hashlib
import json
import os
import re
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.proxies.own import test_multitrial188 as fixture
from tests.proxies.own import test_trial_exit_quality as quality
from tests.proxies.own.test_trial_html_browser import READ_REPORT


class SeriesBill(unittest.TestCase):
    setUp = fixture.Series.setUp
    add_accounts = fixture.Series.add_accounts
    save_profile = fixture.Series.save_profile
    trial = fixture.Series.trial
    _assert_no_leaks = fixture.Series._assert_no_leaks
    seed = fixture.Series.seed
    plan = fixture.Series.plan
    start = fixture.Series.start
    finish = fixture.Series.finish
    next = fixture.Series.next
    export = fixture.Series.export

    def bill(self, done, **changes):
        request = dict(action='series-report', trial_id=done['trial_id'], sample_digest=done['series']['sample_digest'])
        response = self.trial(**dict(request, **changes))
        self.assertEqual(response['trial_id'], request['trial_id'])
        self.assertEqual(response['sample_digest'], request['sample_digest'])
        report = response['report']
        self.assertEqual(report['schema'], 'provider-series-report/1')
        self.assertEqual(report['cost_basis'], 'response_bodies_only')
        for marker in (*self.providers, *self.profiles, request['trial_id'], request['sample_digest'],
                       'private-service-', 'started_at', 'finished_at', 'profile_id', 'ticket', 'storage'):
            self.assertNotIn(marker, json.dumps(report))
        return report

    def test_pooled_timings_and_weighted_prices_from_committed_checks_only(self):
        self.seed()
        self.desk.trial.monotonic = self.clock
        timings = iter([(1, 100), (10, 200), (None, 300), (300, 400),
                        (-1, 5), (9, 10), (-1, 15), (100, 20)])

        async def measured(*args, **kwargs):
            latency, size = next(timings)
            self.clock.now += 0.25
            status = 'content_mismatch' if latency == -1 else 'passed'
            return status, 9000 if latency == -1 else latency, None, status, size, None

        with patch.object(personal_check, 'check_one', side_effect=measured) as check:
            first = self.finish(self.plan(sample=2))
            self.clock.now += 45
            done = self.finish(self.next(first))
            self.assertEqual(check.call_count, 8)
        with self.assertRaisesRegex(personal.PersonalError, 'stale_trial'):
            self.bill(first)
        rates = dict(Alpha='1000', Beta=2000)
        out = self.bill(done, rates=rates)
        self.assertEqual(out['state'], 'completed')
        self.assertFalse(out['incomplete'])
        summary = out['summary']
        self.assertEqual(summary['duration_ms'], 2000)
        self.assertEqual([s['duration_ms'] for s in out['services']], [1000, 1000])
        self.assertEqual((summary['checks'], summary['passed'], summary['traffic_bytes']), (8, 6, 1050))
        self.assertEqual(summary['latency_ms'], dict(samples=5, median=10, p95=300))
        self.assertEqual(summary['cost_usd'], 0.00168)
        self.assertEqual(summary['cost_per_success_usd'], 0.00028)
        self.assertEqual([row['cost_usd'] for row in out['totals']], [0.00042, 0.00126])
        self.assertEqual([row['cost_usd'] for row in out['services']], [0.0016, 0.00008])
        self.assertEqual([row['cost_usd'] for row in out['rows']], [0.0004, 0.0012, 0.00002, 0.00006])
        self.assertIsNone(out['rows'][2]['cost_per_success_usd'])
        self.assertIsNone(out['rows'][2]['latency_ms']['p95'])
        self.assertEqual(out['services'][1]['cost_per_success_usd'], .00004)
        self.assertEqual(self.trial(action='cost', trial_id=done['trial_id'], rates=rates)['rows'][0]['traffic_bytes'], 20)
        self.desk.handle('delete', dict(ids=self.accounts[0], confirm=True))
        self.assertEqual(out, self.bill(done, rates=rates))
        unpriced = self.bill(done)
        self.assertIsNone(unpriced['summary']['cost_usd'])
        self.assertNotIn('rate_usd_per_gb', json.dumps(self.trial(action='status')))
        self.assertFalse(self.requests)

    def test_stopped_with_missing_rates_zero_rate_tiny_price_and_original_json(self):
        self.seed(stages=3)
        done = self.finish(self.plan())
        self.trial(action='stop', trial_id=done['trial_id'])
        partial = self.bill(done, rates={'Alpha': 0})
        self.assertEqual(partial['state'], 'stopped')
        self.assertTrue(partial['incomplete'])
        self.assertEqual(partial['insufficient_cells'], 4)
        self.assertEqual(partial['summary']['shortfall'], 4)
        self.assertEqual(partial['totals'][0]['cost_per_success_usd'], 0)
        self.assertIsNone(partial['totals'][1]['cost_usd'])
        self.assertIsNone(partial['summary']['cost_usd'])
        self.assertIsNone(partial['services'][0]['cost_usd'])
        result = self.bill(done, rates={'Alpha': '0.0000005', 'Beta': 0})
        self.assertEqual(result['summary']['cost_usd'], 2e-15)
        self.assertEqual(result['summary']['cost_per_success_usd'], 1e-15)
        for key in ('success_rate', 'cost_usd', 'cost_per_success_usd', 'duration_ms'):
            self.assertIsNone(result['services'][1][key])
        original = self.export(done)
        self.assertEqual(set(original), {'schema', 'rows', 'totals', 'services', 'sample', 'state',
                                         'incomplete', 'insufficient_cells'})
        self.assertNotRegex(json.dumps(original), 'cost_|duration_ms|rate_usd|exit_')
        for changes, error in [
            ({'rates': {'Gamma': 1}}, 'invalid_rates'), ({'rates': {'Alpha': -1}}, 'invalid_rates'),
            ({'rates': {'Beta': '0.0000004'}}, 'invalid_rates'), ({'rates': {'Alpha': True}}, 'invalid_rates'),
            ({'sample_digest': 'stale'}, 'selection_changed'), ({'sample_digest': None}, 'invalid_request'),
            ({'profile_id': self.profiles[0]}, 'invalid_request'), ({'include_period': True}, 'invalid_request'),
            ({'action': 'series-export', 'rates': {'Beta': 3}}, 'invalid_request'),
        ]:
            with self.subTest(changes=changes), self.assertRaisesRegex(personal.PersonalError, error):
                self.bill(done, **changes)
        self.assertEqual(self.requests, [self.targets[0]] * 2)

    def test_no_conclusive_measurements(self):
        self.seed()
        with patch.object(personal_check, 'check_one', return_value=('timeout', None, None, 'unknown', 0, None)):
            done = self.finish(self.plan())
        report = self.bill(done, rates={'Alpha': 0, 'Beta': 1})
        self.assertEqual(report['state'], 'partial')
        self.assertEqual(report['summary']['unknown'], 2)
        self.assertIsNone(report['summary']['success_rate'])
        self.assertIsNone(report['summary']['latency_ms']['median'])
        self.assertIsNone(report['summary']['cost_usd'])
        self.assertIsNone(report['summary']['cost_per_success_usd'])

    @unittest.skipUnless(file_vault.supported(), 'file vault unavailable')
    def test_vault_change_revokes_even_a_partial_report(self):
        password = 'synthetic file passphrase'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        self.seed(storage='file')
        done = self.finish(self.plan())
        self.assertTrue(self.bill(done)['incomplete'])
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=password))
        with self.assertRaisesRegex(personal.PersonalError, 'vault_locked'):
            self.bill(done)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SeriesBillBrowser(unittest.TestCase):
    setUp = fixture.SeriesBrowser.setUp
    target = fixture.SeriesBrowser.target
    control = fixture.SeriesBrowser.control
    assert_private = fixture.SeriesBrowser.assert_private
    button = staticmethod(fixture.SeriesBrowser.button)
    choose = fixture.SeriesBrowser.choose
    start = fixture.SeriesBrowser.start
    download = fixture.SeriesBrowser.download

    def rates(self, a, b):
        for provider, price in (('Alpha', a), ('Beta', b)):
            self.area.get_by_label(provider + ' · USD per GB (optional)', exact=True).fill(price)

    def save(self, *forbidden):
        with self.page.expect_response(fixture.chrome.TRIAL) as reply, self.page.expect_download() as downloaded:
            self.control('Save anonymized HTML').click()
        request = reply.value.request.post_data_json
        self.assertEqual(request['action'], 'series-report')
        payload = reply.value.json()
        self.assertEqual(downloaded.value.suggested_filename, 'provider-series.html')
        filename = self.home / downloaded.value.suggested_filename
        downloaded.value.save_as(filename)
        raw = filename.read_text(encoding='utf-8')
        self.assert_private(raw)
        for marker in ('Alpha', 'Beta', 'Health', 'Secret task', self.profile, self.second, '11.22.33.',
                       'Private-', 'trial_id', 'ticket', request['sample_digest'], request['trial_id'], *forbidden):
            self.assertNotIn(marker, raw)
        self.assertNotRegex(raw, r'(?i)@import\b|url\s*\(|https?://|unsafe-inline|<script')
        css, = re.findall(r'<style>(.*?)</style>', raw, re.S)
        digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
        self.assertIn("style-src 'sha256-" + digest + "'", raw)
        parsed = self.page.evaluate(READ_REPORT, raw)
        self.assertIsNone(parsed['unsafe'])
        self.assertFalse(parsed['handlers'])
        view = self.page.context.new_page()
        self.addCleanup(view.close)
        view.set_viewport_size({'width': 965, 'height': 700})
        view.emulate_media(media='print')
        view.set_content(raw)
        self.assertTrue(view.evaluate("""() => [...document.querySelectorAll('table')].every(
          t => t.scrollWidth <= document.body.clientWidth && getComputedStyle(t.parentNode).overflow === 'visible'
        )"""))
        return payload, parsed['tables'], view.locator('body').inner_text()

    def test_completed_series_download_contains_only_pair_exit_counts_and_current_prices(self):
        from playwright.sync_api import expect

        countries = geoip.default_path(self.home)
        countries.parent.mkdir(exist_ok=True)
        countries.write_bytes(gzip.compress(b'11.22.33.1,11.22.33.99,DE\n'))
        csv, rules = self.home / 'Private-network.csv', self.home / 'Private-rules.txt'
        csv.write_text(quality.DATA)
        rules.write_text(quality.LIST)
        self.enterContext(patch.dict(os.environ, {quality.NETWORK: str(csv), quality.DENYLIST: str(rules)}))
        for name, target in (('Health', fixture.chrome.TARGET), ('Secret task', self.target)):
            self.desk.handle('profile-save', dict(storage='session', name=name, target=target, exit_lookup=True))

        def respond(request):
            self.called.append(str(request.url))
            return httpx.Response(200, content=quality.IP)

        def client(*args):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        with patch.object(personal_check, 'private_client', side_effect=client):
            first = self.choose()
            started = self.start(first)
            with self.page.expect_response(lambda r: r.url.endswith('/provider-trial') and
                                           r.request.post_data_json['action'] == 'series-next') as reply:
                self.control('Preview next stage').click()
            second = reply.value.json()
            self.start(second)
            expect(self.area).to_contain_text('All pairs reached N checks.')
        self.rates('1000', '2000')
        self.control('Calculate cost').click()
        expect(self.area.locator('.summary')).to_contain_text('0.000066')
        self.rates('2000', '4000')
        expect(self.area.locator('.summary')).not_to_contain_text('0.000066')
        payload, tables, text = self.save(started['trial_id'], first['ticket'], second['ticket'])
        report = payload['report']
        self.assertEqual(report['summary']['cost_usd'], .000132)
        self.assertEqual(report['summary']['cost_per_success_usd'], .000033)
        self.assertIn('0.000132', text)
        self.assertIn('0.000033', text)
        self.assertIn('Duration, ms', text)
        self.assertIn('P95 latency, ms', text)
        self.assertNotIn('workspace.', text)
        bills = [table for table in tables if 'Est. USD per success' in table[0]]
        self.assertEqual([row[-2:] for row in bills[0][1:]], [['0.000044', '0.000022'], ['0.000088', '0.000044']])
        self.assertEqual(bills[1][1][-2:], ['0.000066', '0.000033'])
        self.assertEqual(bills[2][1][-2:], ['0.000022', '0.000022'])
        self.assertEqual(bills[3][2][-2:], ['0.000044', '0.000044'])
        self.assertEqual(bills[1][1][0], 'service-1')
        self.assertEqual(bills[3][2][0], 'provider-2')
        for section in ('totals', 'services', 'summary'):
            self.assertNotIn('exit_', json.dumps(report[section]))
        self.assertEqual([row['exit_diversity']['unique_exits'] for row in report['rows']], [1] * 4)
        self.assertEqual([row['exit_quality'] for row in report['rows']], [quality.quality(mobile=1, listed=1)] * 4)
        for title in ('Unique exit IPs', 'Mobile', 'Local denylist matches'):
            matching = [table for table in tables if title in table[0]]
            self.assertEqual(len(matching), 2)
            for table in matching:
                self.assertEqual([row[table[0].index(title)] for row in table[1:]], ['1', '1'])
        self.assertNotRegex(json.dumps(self.download()), 'exit_|cost_usd|duration_ms')
        downloads = []
        self.page.on('download', lambda item: downloads.append(item))
        report['rows'][0]['exit_quality']['network']['address'] = 'private-leak.invalid'
        self.page.route(fixture.chrome.TRIAL, lambda route: route.fulfill(json=payload), times=1)
        self.control('Save anonymized HTML').click()
        expect(self.area).to_contain_text('Could not complete the operation')
        self.assertFalse(downloads)
        self.assertEqual(len(self.called), 4)

    def test_stopped_export_and_no_download_for_changed_sample_or_late_reply(self):
        from playwright.sync_api import expect

        self.start(self.choose())
        self.control('End series').click()
        expect(self.area).to_contain_text('Checks stopped')
        self.rates('1000', '')
        reply, tables, text = self.save()
        self.assertIn('Checks stopped', text)
        self.assertIn('Pairs below N · 2', text)
        self.assertIn('service-2', text)
        self.assertIn('0.000014', text)
        by_service = next(t for t in tables if 'Duration, ms' in t[0])
        self.assertEqual(by_service[2][1:3], ['0 / 2', '2'])
        self.assertEqual(by_service[2][-4:], ['—'] * 4)
        self.assertIsNone(reply['report']['summary']['cost_usd'])
        downloads = []
        self.page.on('download', lambda item: downloads.append(item))
        save = self.control('Save anonymized HTML')
        reply['sample_digest'] = 'stale'
        self.page.route(fixture.chrome.TRIAL, lambda route: route.fulfill(json=reply), times=1)
        save.click()
        expect(self.area).to_contain_text('Could not complete the operation')
        pending = []
        self.page.route(fixture.chrome.TRIAL, lambda item: pending.append(item), times=1)
        with self.page.expect_request(fixture.chrome.TRIAL):
            save.click()
        self.rates('3000', '4000')
        with self.page.expect_response(fixture.chrome.TRIAL):
            pending[0].continue_()
        expect(self.area.locator('.summary')).not_to_contain_text('Est. cost')
        self.assertFalse(downloads)
        self.assertEqual(len(self.called), 2)
