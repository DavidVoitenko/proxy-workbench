"""Opt-in loopback Chrome tests for provider-trial cost calculation and anonymized JSON export."""
import asyncio
from datetime import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import check as personal_check, history as personal_history
from proxy_workbench.proxies.providers import report as provider_report
from tests.proxies.checks import test_personal_browser as browser


TARGET = 'https://private-site.invalid/hidden-path'
TRIAL = '**/api/personal/provider-trial'
ALPHA_BODY = b'OK-BODY' + b'a' * 493
BETA_BODY = b'b' * 250


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TrialCostBrowserTest(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.area = self.page.locator('#provider-trial')
        self.called = []
        self.pending = threading.Event()
        self.port_replies = {}

        def client(endpoint, address, auth, config):
            port = endpoint.port

            async def respond(request):
                self.called.append((port, str(request.url)))
                while self.pending.is_set():
                    await asyncio.sleep(.01)
                code, body = self.port_replies.get(port, (200, b'synthetic-body'))
                return httpx.Response(code, content=body)

            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))
        self.enterContext(patch.object(personal_check, 'private_client', side_effect=client))
        self.addCleanup(self.pending.clear)

        desk = self.desk
        ports_by_provider = {}
        for idx, provider in enumerate(('AlphaSecret', 'BetaSecret')):
            ports = [8123 + idx * 10 + i for i in range(2)]
            ports_by_provider[provider] = ports
            lines = '\n'.join(f'http://{provider}-{i}.invalid:{port}' for i, port in enumerate(ports))
            ticket = desk.handle('preview', dict(text=lines))['ticket']
            result = desk.handle('import', dict(ticket=ticket, storage='session', provider=provider,
                                                note='private-note'))
            self.assertEqual(result['added'], 2)

        for p in ports_by_provider['AlphaSecret']:
            self.port_replies[p] = (200, ALPHA_BODY)
        for p in ports_by_provider['BetaSecret']:
            self.port_replies[p] = (200, BETA_BODY)

        saved = desk.handle('profile-save', dict(storage='session', name='Health', target=TARGET, contains='OK-BODY'))
        self.profile = personal_history.profile_id(dict(url=TARGET, contains='OK-BODY'))
        self.ids = [entry['id'] for entry in saved['items']]
        # Seed large historical traffic so any cross-contamination would be obvious.
        stamp = int(time.time()) - 3600
        for entry in saved['items']:
            self.assertTrue(personal_history.record(desk._db['session'], entry['id'], entry['revision'],
                                                    TARGET, 'passed', 10, stamp, traffic_bytes=999999))

    def assert_private(self, text, *, forbid_providers=False):
        markers = ['private-site', 'hidden-path', '.invalid', 'private-note', 'synthetic-body', '999999', *self.ids]
        if forbid_providers:
            markers.extend(['AlphaSecret', 'BetaSecret', self.profile, 'session'])
        for marker in markers:
            self.assertNotIn(marker, text)

    def control(self, text):
        return self.button(self.area, text)

    def start_and_finish_trial(self):
        from playwright.sync_api import expect
        self.control('Plan a comparison').click()
        profile = self.area.get_by_role('combobox', name='Saved HTTPS profile', exact=True)
        profile.select_option(self.profile)
        self.area.get_by_role('checkbox', name='AlphaSecret', exact=True).check()
        self.area.get_by_role('checkbox', name='BetaSecret', exact=True).check()
        with self.page.expect_response(TRIAL):
            self.control('Preview checks').click()
        self.page.once('dialog', lambda d: d.accept())
        with self.page.expect_response(TRIAL) as started:
            self.control('Start comparison').click()
        expect(self.area).to_contain_text('Checks completed · 2 / 2')
        return started.value.json()['trial_id']

    def test_cost_calculation_zero_success_and_anonymized_exports(self):
        from playwright.sync_api import expect
        trial_id = self.start_and_finish_trial()
        calls_after_trial = len(self.called)
        self.assertEqual(calls_after_trial, 2)

        # User sees explicit distinction between measured response bodies and provider tariff bill.
        expect(self.area).to_contain_text('measured response bodies from this trial')
        expect(self.area).to_contain_text('If you enter rates, the file includes them.')
        expect(self.area).to_contain_text('Your actual bill may differ')
        expect(self.area.locator('table')).to_have_count(1)

        # Export anonymized JSON WITHOUT entering rates.
        with self.page.expect_download() as dl_no_rates:
            self.control('Export anonymized JSON').click()
        download1 = dl_no_rates.value
        self.assertEqual(download1.suggested_filename, 'provider-trial-anonymized.json')
        exp1 = json.loads(Path(download1.path()).read_text(encoding='utf-8'))
        self.assertEqual(exp1['schema'], 'provider-trial-export/1')
        self.assertFalse(exp1['has_rates'])
        self.assertFalse(exp1['incomplete'])
        self.assertEqual(exp1['cost_basis'], 'response_bodies_only')
        self.assertEqual([p['alias'] for p in exp1['providers']], ['provider-1', 'provider-2'])
        self.assertEqual([p['traffic_bytes'] for p in exp1['providers']], [500, 250])
        self.assertEqual([p['passed'] for p in exp1['providers']], [1, 0])
        self.assertIsNone(exp1['providers'][0]['cost_usd'])
        self.assert_private(json.dumps(exp1), forbid_providers=True)
        self.assertNotIn(trial_id, json.dumps(exp1))

        # Invalid rate rejected locally without hitting the network.
        alpha_input = self.area.get_by_label('AlphaSecret · USD per GB (optional)', exact=True)
        beta_input = self.area.get_by_label('BetaSecret · USD per GB (optional)', exact=True)
        alpha_input.fill('0.0000001')
        self.control('Calculate cost').click()
        expect(self.area).to_contain_text('Enter a rate of 0 or between 0.0000005 and 100000 USD per GB.')

        # Valid rates calculate exact response-body cost in place, with dash for 0-success provider.
        alpha_input.fill('10')
        beta_input.fill('20')
        with self.page.expect_response(TRIAL) as cost_resp:
            self.control('Calculate cost').click()
        self.assertEqual(cost_resp.value.request.post_data_json, dict(
            action='cost', trial_id=trial_id, storage='session',
            rates={'AlphaSecret': '10', 'BetaSecret': '20'},
        ))
        expect(self.area.locator('table')).to_have_count(1)
        alpha_row = self.area.locator('tbody tr').nth(0)
        beta_row = self.area.locator('tbody tr').nth(1)
        expected_alpha_cost = f"{provider_report._cost(500, Decimal(10), 1):.6f}".rstrip('0').rstrip('.')
        expected_beta_cost = f"{provider_report._cost(250, Decimal(20), 1):.6f}".rstrip('0').rstrip('.')
        expect(alpha_row).to_contain_text(expected_alpha_cost)
        expect(beta_row).to_contain_text(expected_beta_cost)
        expect(beta_row.locator('td').last).to_have_text('—')

        # Export WITH rates preserves exact values and remains anonymized.
        with self.page.expect_download() as dl_with_rates:
            self.control('Export anonymized JSON').click()
        exp2 = json.loads(Path(dl_with_rates.value.path()).read_text(encoding='utf-8'))
        self.assertTrue(exp2['has_rates'])
        self.assertEqual(exp2['providers'][0]['cost_usd'], provider_report._cost(500, Decimal(10), 1))
        self.assertEqual(exp2['providers'][0]['cost_per_success_usd'], provider_report._cost(500, Decimal(10), 1))
        self.assertEqual(exp2['providers'][1]['cost_usd'], provider_report._cost(250, Decimal(20), 1))
        self.assertIsNone(exp2['providers'][1]['cost_per_success_usd'])
        self.assert_private(json.dumps(exp2), forbid_providers=True)

        # Editing rate clears previously rendered cost columns.
        alpha_input.fill('5')
        expect(self.area.locator('thead th')).to_have_count(7)

        # Rates are not persisted across Close -> Last comparison, and zero extra proxy requests fired.
        self.control('Close').click()
        self.control('Last comparison').click()
        expect(self.area).to_contain_text('Checks completed · 2 / 2')
        self.assertEqual(alpha_input.input_value(), '')
        self.assertEqual(beta_input.input_value(), '')
        self.assertEqual(len(self.called), calls_after_trial)

    def test_explicit_trial_period_is_frozen_and_ordinary_download_never_includes_it(self):
        from playwright.sync_api import expect
        trial_id = self.start_and_finish_trial()
        start = int(self.desk.trial._run['started_at'] * 1000)
        end = int(self.desk.trial._run['finished_at'] * 1000)
        label = 'Export JSON with trial start and end times (UTC)'
        with self.page.expect_download() as downloaded, self.page.expect_response(TRIAL) as response:
            self.control(label).click()
        self.assertIs(response.value.request.post_data_json['include_period'], True)
        self.assertEqual(downloaded.value.suggested_filename, 'provider-trial-timed.json')
        raw = Path(downloaded.value.path()).read_bytes()
        doc = json.loads(raw)
        self.assert_private(raw.decode(), forbid_providers=True)
        self.assertNotIn(trial_id, raw.decode())
        self.assertEqual(doc['schema'], 'provider-trial-export/2')
        self.assertEqual(doc['duration_ms'], end - start)
        self.assertGreater(doc['duration_ms'], 0)
        for key, ms in [('start', start), ('end', end)]:
            stamp = doc['trial_period'][key]
            self.assertEqual(round(datetime.fromisoformat(stamp.replace('Z', '+00:00')).timestamp() * 1000), ms)
            self.assertNotIn(stamp, self.area.inner_text())

        self.page.reload()
        self.control('Last comparison').click()
        with self.page.expect_download() as again:
            self.control(label).click()
        self.assertEqual(Path(again.value.path()).read_bytes(), raw)
        with self.page.expect_download() as plain, self.page.expect_response(TRIAL) as response:
            self.control('Export anonymized JSON').click()
        self.assertNotIn('include_period', response.value.request.post_data_json)
        legacy = json.loads(Path(plain.value.path()).read_bytes())
        self.assertEqual(legacy['schema'], 'provider-trial-export/1')
        self.assertNotIn('trial_period', legacy)
        self.assertNotIn('duration_ms', legacy)
        self.assertEqual(doc, dict(legacy, schema='provider-trial-export/2', duration_ms=end - start,
                                   trial_period=doc['trial_period']))

        # Even a same-trial timed response must not be saved by the ordinary button.
        def unexpected_period(route):
            route.fulfill(status=200, json=dict(action='export', trial_id=trial_id,
                                                filename='provider-trial-anonymized.json', export=doc))

        self.page.route(TRIAL, unexpected_period, times=1)
        self.control('Export anonymized JSON').click()
        expect(self.area).to_contain_text('Could not complete the operation')
        self.assertEqual(len(self.called), 2)

    def test_in_flight_dedup_edit_cancellation_foreign_replies_and_resets(self):
        from playwright.sync_api import expect
        trial_id = self.start_and_finish_trial()
        alpha_input = self.area.get_by_label('AlphaSecret · USD per GB (optional)', exact=True)
        alpha_input.fill('10')

        # 1. Hold first cost request: duplicate click ignored; editing price invalidates delayed reply.
        pending = []
        self.page.route(TRIAL, lambda route: pending.append(route), times=1)
        with self.page.expect_request(TRIAL):
            self.control('Calculate cost').click()
        expect(self.control('Calculate cost')).to_be_disabled()
        expect(self.control('Export anonymized JSON')).to_be_disabled()
        self.control('Calculate cost').click(force=True)
        self.assertEqual(len(pending), 1)
        alpha_input.fill('12')
        expect(self.control('Calculate cost')).to_be_enabled()
        expect(self.control('Export anonymized JSON')).to_be_enabled()
        with self.page.expect_response(TRIAL):
            pending[0].continue_()
        expect(self.area.locator('thead th')).to_have_count(7)

        # 2. Foreign trial_id in cost response is rejected.
        def forge_cost(route):
            payload = dict(
                schema='provider-trial/1', action='cost', trial_id='foreign-id', state='completed',
                storage='session', profile_id=self.profile, providers=['AlphaSecret', 'BetaSecret'],
                sample=1, comparable=True, incomplete=False, insufficient_cells=0,
                cost_basis='response_bodies_only', rows=[],
            )
            route.fulfill(status=200, content_type='application/json', body=json.dumps(payload))

        self.page.route(TRIAL, forge_cost, times=1)
        self.control('Calculate cost').click()
        expect(self.area).to_contain_text('Could not complete the operation')
        expect(self.area.locator('thead th')).to_have_count(7)

        # 3. Foreign trial_id in export response is rejected without download.
        def forge_export(route):
            payload = dict(
                schema='provider-trial/1', action='export', trial_id='foreign-id',
                filename='provider-trial-anonymized.json', export={},
            )
            route.fulfill(status=200, content_type='application/json', body=json.dumps(payload))

        self.page.route(TRIAL, forge_export, times=1)
        self.control('Export anonymized JSON').click()
        expect(self.area).to_contain_text('Could not complete the operation')

        # 4. Vault change resets panel and discards delayed cost reply.
        pending_vault = []
        self.page.route(TRIAL, lambda route: pending_vault.append(route), times=1)
        with self.page.expect_request(TRIAL):
            self.control('Calculate cost').click()
        self.page.evaluate("document.dispatchEvent(new Event('pwb:vault-change'))")
        with self.page.expect_response(TRIAL):
            pending_vault[0].continue_()
        expect(self.control('Plan a comparison')).to_be_visible()

        # 5. Tab switch resets panel and discards delayed cost reply.
        self.control('Last comparison').click()
        expect(self.area).to_contain_text('Checks completed · 2 / 2')
        self.area.get_by_label('AlphaSecret · USD per GB (optional)', exact=True).fill('15')
        pending_tab = []
        self.page.route(TRIAL, lambda route: pending_tab.append(route), times=1)
        with self.page.expect_request(TRIAL):
            self.control('Calculate cost').click()
        self.page.locator('.nav[data-tab="scan"]').click()
        with self.page.expect_response(TRIAL):
            pending_tab[0].continue_()
        self.page.locator('.nav[data-tab="sources"]').click()
        expect(self.control('Plan a comparison')).to_be_visible()
        self.assertEqual(len(self.called), 2)

    def test_stopped_trial_export_marks_incomplete(self):
        from playwright.sync_api import expect
        self.pending.set()
        self.control('Plan a comparison').click()
        self.area.get_by_role('combobox', name='Saved HTTPS profile', exact=True).select_option(self.profile)
        self.area.get_by_role('checkbox', name='AlphaSecret', exact=True).check()
        self.area.get_by_role('checkbox', name='BetaSecret', exact=True).check()
        with self.page.expect_response(TRIAL):
            self.control('Preview checks').click()
        self.page.once('dialog', lambda d: d.accept())
        with self.page.expect_response(TRIAL):
            self.control('Start comparison').click()
        with self.page.expect_response(lambda r: r.url.endswith('/provider-trial') and
                                       r.request.post_data_json['action'] == 'stop'):
            self.control('Stop check').click()
        expect(self.area).to_contain_text('Checks stopped')

        with self.page.expect_download() as dl:
            self.control('Export anonymized JSON').click()
        exp = json.loads(Path(dl.value.path()).read_text(encoding='utf-8'))
        self.assertEqual(exp['state'], 'stopped')
        self.assertTrue(exp['incomplete'])
        self.assert_private(json.dumps(exp), forbid_providers=True)
