"""Fixed samples across saved services. All transports are synthetic and guarded."""
import json
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from tests.proxies.providers import test_provider_trial as single
from tests.proxies.own import test_provider_trial_browser as chrome


class Series(unittest.TestCase):
    add_accounts = single.ProviderTrialTest.add_accounts
    save_profile = single.ProviderTrialTest.save_profile
    trial = single.ProviderTrialTest.trial
    _assert_no_leaks = single.ProviderTrialTest._assert_no_leaks

    def setUp(self):
        single.ProviderTrialTest.setUp(self)
        self.desk.trial.clock = time.time
        self.desk.trial.monotonic = time.monotonic
        self.providers = ['Alpha', 'Beta']
        self.targets = [f'https://qa.invalid/service-{i}/private' for i in range(4)]

    def seed(self, *, stages=2, count=2, storage='session', interval=0, limit_mb=0):
        self.accounts = [self.add_accounts(name, count, storage=storage, offset=50*i, limit_mb=limit_mb)
                         for i, name in enumerate(self.providers)]
        self.profiles = [self.save_profile(storage, name=f'private-service-{i}', target=target,
                                           interval_min=interval)
                         for i, target in enumerate(self.targets[:stages])]
        self.args = dict(action='series-preview', providers=self.providers, profile_ids=self.profiles,
                         sample=1, storage=storage)

    def plan(self, **args):
        return self.trial(**dict(self.args, **args))

    def start(self, plan, **changes):
        request = dict(action='start', ticket=plan['ticket'], selection_digest=plan['selection_digest'], confirm=True)
        return self.trial(**dict(request, **changes))

    def finish(self, plan):
        started = self.start(plan)
        result = single.ProviderTrialTest.wait_trial(self)
        self.assertEqual(started['trial_id'], result['trial_id'])
        self.assertEqual(started['series']['stage'], result['series']['stage'])
        # Include the pacing interval between independent checker runs.
        time.sleep(1 / personal.CHECK_RATE + 0.01)
        return result

    def next(self, done):
        return self.trial(action='series-next', trial_id=done['trial_id'])

    def export(self, done):
        result = self.trial(action='series-export', trial_id=done['trial_id'])
        self.assertEqual(result['filename'], 'provider-series-anonymized.json')
        payload = result['export']
        self.assertEqual(payload['schema'], 'provider-series-export/1')
        encoded = json.dumps(payload)
        for marker in (*self.providers, *self.profiles, done['trial_id'], done['series']['sample_digest'],
                       'private-service-', 'started_at', 'finished_at', 'profile_id', 'ticket', 'storage'):
            self.assertNotIn(marker, encoded)
        return payload

    def test_intersection_deterministic_sample_and_frozen_four_service_metrics(self):
        self.seed(stages=4, count=3, interval=60)
        conn = self.desk._db['session']
        excluded = set()
        for i, ids in enumerate(self.accounts):
            # A different future profile excludes an access for each provider.
            excluded.add(ids[0])
            self.assertTrue(personal_history.record(conn, ids[0], 1, dict(url=self.targets[i+1], statuses=[200]),
                                                    'passed', 1234.0, time.time() - 3, traffic_bytes=99999))
        unavailable = self.plan(sample=3)
        self.assertFalse(unavailable['ready'])
        self.assertEqual(unavailable['max_equal_sample'], 2)
        self.assertEqual([row['skipped']['cooldown'] for row in unavailable['per_provider']], [1, 1])
        self.assertIsNone(unavailable['ticket'])
        first = self.plan(sample=2)
        plan = self.plan(sample=2)
        self.assertEqual(plan['series'], first['series'])
        self.assertEqual(plan['series']['estimates']['total_requests'], 16)
        self.assertEqual(plan['series']['estimates']['max_total_bytes'], 16 * 262144)
        self.assertEqual(plan['estimates']['total_requests'], 4)
        sample = self.desk.trial._pending['selected_ids']
        self.assertTrue(excluded.isdisjoint(sample))
        self.assertEqual(len(set(sample)), 4)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.start(first)
        self.assertFalse(self.requests)
        self.replies = [(404, b'')] + [(200, b'x' * i) for i in range(2, 17)]
        for i in range(4):
            self.assertEqual(plan['series']['sample_digest'], first['series']['sample_digest'])
            self.assertEqual(plan['series']['stage'], i + 1)
            self.assertEqual(self.desk.trial._pending['selected_ids'], sample)
            self.assertEqual(len(self.requests), 4*i)
            with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                self.start(plan, confirm=False)
            with self.assertRaisesRegex(personal.PersonalError, 'selection_changed'):
                self.trial(action='start', ticket=plan['ticket'], confirm=True)
            if i:
                with self.assertRaisesRegex(personal.PersonalError, 'selection_changed'):
                    self.start(plan, selection_digest=first['selection_digest'])
            done = self.finish(plan)
            series = done['series']
            self.assertEqual(series['insufficient_cells'], (3-i)*2)
            self.assertEqual(series['rows'][0]['traffic_bytes'], 3)
            self.assertEqual(series['services'][0]['success_rate'], .75)
            self.assertEqual(self.requests, [url for url in self.targets[:i+1] for _ in range(4)])
            if i == 3:
                break
            self.assertEqual(series['state'], 'awaiting_confirmation')
            self.assertTrue(self.export(done)['incomplete'])
            series['rows'][0]['latency_ms']['samples'] = 9999
            series['profile_ids'].clear()
            plan = self.next(done)
        self.assertEqual(series['state'], 'completed')
        self.assertEqual([row['checks'] for row in series['totals']], [8, 8])
        self.assertEqual([row['passed'] for row in series['totals']], [7, 8])
        self.assertEqual([row['latency_ms']['samples'] for row in series['totals']], [7, 8])
        self.assertEqual(sum(row['traffic_bytes'] for row in series['totals']), sum(range(2,17)))
        self.assertEqual([row['traffic_bytes'] for row in series['services']], [9, 26, 42, 58])
        self.assertFalse(self.export(done)['incomplete'])
        with self.assertRaisesRegex(personal.PersonalError, 'stale_trial'):
            self.next(done)
        self.desk.handle('delete', dict(ids=list(sample), confirm=True))
        self.assertEqual(self.trial(action='status')['series'], series)

    def test_hard_aggregate_caps_and_reject_target_or_access_injection(self):
        self.providers.extend(('Gamma','Delta','Epsilon'))
        self.seed(stages=4, count=10)
        for changes, error in [
            ({'profile_ids': self.profiles[:1]}, 'invalid_selection'),
            ({'profile_ids': self.profiles + ['1'*24]}, 'invalid_selection'),
            ({'profile_ids': [self.profiles[0]]*2}, 'invalid_selection'),
            ({'profile_ids': [self.profiles[0], '1'*24]}, 'invalid_selection'),
            ({'profile_ids': [self.profiles[0], {}]}, 'invalid_selection'),
            ({'profile_ids': [self.profiles[0], self.save_profile(target=single.HTTP_TARGET)]}, 'invalid_target'),
            ({'storage': 'system'}, 'select_storage'), ({'ids': self.accounts[0]}, 'invalid_request'),
            ({'target': single.HTTPS_TARGET}, 'invalid_request'), ({'profile_id': self.profiles[0]}, 'invalid_request'),
            ({'retry_quarantined': True}, 'invalid_request'), ({'max_bytes': 52428801}, 'invalid_limits'),
            ({'max_bytes': 52428799, 'sample': 10}, 'budget_exhausted'), ({'sample': 11}, 'invalid_sample'),
        ]:
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(personal.PersonalError, error):
                    self.plan(**changes)
        valid = self.plan(sample=10, max_bytes=52428800)
        self.assertTrue(valid['ready'])
        self.assertEqual(valid['series']['estimates']['total_requests'], 200)
        self.assertEqual(valid['series']['estimates']['max_total_bytes'], 52428800)
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
            self.start(valid, ids=self.accounts[0])
        self.assertFalse(self.requests)

    def test_provider_and_access_limits_cover_all_profiles(self):
        self.seed(stages=4, limit_mb=1)
        with self.assertRaisesRegex(personal.PersonalError, 'budget_exhausted'):
            self.plan()
        self.desk.handle('provider-budget', dict(storage='session', provider='Alpha', period='day',
                                                 limit_bytes=524287, confirm=True))
        with self.assertRaisesRegex(personal.PersonalError, 'budget_exhausted'):
            self.plan(profile_ids=self.profiles[:2])
        self.assertFalse(self.requests)

    def test_budget_revoked_during_second_confirmation_does_not_replace_sample(self):
        self.seed(stages=3)
        done = self.finish(self.plan())
        plan = self.next(done)
        self.desk.handle('provider-budget', dict(storage='session', provider='Alpha', period='day',
                                                 limit_bytes=524287, confirm=True))
        with self.assertRaisesRegex(personal.PersonalError, 'budget_exhausted'):
            self.start(plan)
        self.assertEqual(self.requests, [self.targets[0]] * 2)
        self.assertEqual(self.export(done)['state'], 'partial')
        with self.assertRaisesRegex(personal.PersonalError, 'stale_trial'):
            self.next(done)

    def test_no_substitution_after_auth_or_profile_change(self):
        self.seed(stages=3)
        done = self.finish(self.plan())
        self.save_profile(name='modified', target=self.targets[2], interval_min=60)
        with self.assertRaisesRegex(personal.PersonalError, 'profile_changed'):
            self.next(done)
        self.assertEqual(self.export(done)['insufficient_cells'], 4)
        second = self.finish(self.plan())
        pending = self.next(second)
        access_id = self.desk.trial._pending['selected_ids'][0]
        self.desk.handle('update', dict(ids=[access_id], provider='Alpha', expires='2000-01-01'))
        with self.assertRaisesRegex(personal.PersonalError, 'revision_changed'):
            self.start(pending)
        self.assertEqual(self.requests, [self.targets[0]] * 4)

    def test_secret_becomes_unavailable_while_waiting_for_confirmation(self):
        self.seed()
        done = self.finish(self.plan())
        pending = self.next(done)
        key = self.desk.trial._pending['selected_ids'][0]
        store = self.desk._store('session')
        store.vault.delete(store.require(key).secret_ref)
        with self.assertRaisesRegex(personal.PersonalError, 'vault_unavailable'):
            self.start(pending)
        self.assertEqual(self.export(done)['state'], 'partial')
        self.assertEqual(self.requests, [self.targets[0]] * 2)

    def test_stop_between_stages_expires_any_open_ticket(self):
        self.seed()
        done = self.finish(self.plan())
        pending = self.next(done)
        self.trial(action='stop', trial_id=done['trial_id'])
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.start(pending)
        with self.assertRaisesRegex(personal.PersonalError, 'stale_trial'):
            self.next(done)
        self.assertEqual(self.export(done)['insufficient_cells'], 2)
        self.assertEqual(self.export(done)['state'], 'stopped')
        self.assertEqual(self.requests, [self.targets[0]] * 2)

    def test_expiry_duplicate_and_stale_trial_isolation(self):
        self.seed()
        done = self.finish(self.plan())
        pending = self.next(done)
        with patch.object(self.desk.trial, '_elapsed', return_value=time.monotonic()+121):
            with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
                self.start(pending)
        pending = self.next(done)
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
            self.trial(action='series-next', trial_id=done['trial_id'], profile_id=self.profiles[1])
        end = self.finish(pending)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.start(pending)
        for action in ('stop','series-next','series-export'):
            with self.assertRaisesRegex(personal.PersonalError, 'stale_trial'):
                self.trial(action=action, trial_id=done['trial_id'])
        self.assertEqual(end['series']['state'], 'completed')

    def test_retry_after_hides_future_stages_but_keeps_partial_report(self):
        self.seed(stages=3)
        first = self.finish(self.plan())
        self.replies = [(200,b'good'), ((429, {'Retry-After':'120'}), b'private reply')]
        done = self.finish(self.next(first))
        self.assertEqual(done['progress']['error'], 'target_unavailable')
        self.assertGreater(done['progress']['retry_at'], time.time())
        for action in (lambda: self.next(done), lambda: self.plan()):
            with self.assertRaisesRegex(personal.PersonalError, 'stale_trial|interval_active'):
                action()
        report = self.export(done)
        self.assertEqual(report['state'], 'partial')
        self.assertEqual([row['observations'] for row in report['services']], [2,1,0])
        self.assertEqual([row['shortfall'] for row in report['totals']], [1,2])
        self.assertEqual([row['service'] for row in report['services']], ['service-1','service-2','service-3'])
        self.assertEqual([row['provider'] for row in report['totals']], ['provider-1','provider-2'])
        self.assertEqual(self.requests, [self.targets[0]] * 2 + [self.targets[1]] * 2)

    def test_network_failure_does_not_enable_next(self):
        self.seed()
        with patch.object(single.personal_check, 'check_one', return_value=('timeout', None,None,'unknown',0,None)):
            done = self.finish(self.plan())
        self.assertEqual(done['series']['state'], 'partial')
        self.assertEqual(done['series']['services'][0]['unknown'], 2)
        self.assertIsNone(done['series']['services'][0]['success_rate'])
        with self.assertRaisesRegex(personal.PersonalError, 'stale_trial'):
            self.next(done)
        self.assertFalse(self.requests)

    @unittest.skipUnless(file_vault.supported(), 'file vault unavailable')
    def test_vault_relock_revokes_series_without_disclosure(self):
        password = 'synthetic file passphrase'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        self.seed(storage='file')
        done = self.finish(self.plan())
        pending = self.next(done)
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=password))
        for action in (lambda: self.next(done), lambda: self.start(pending), lambda: self.export(done)):
            with self.assertRaisesRegex(personal.PersonalError, 'vault_locked'):
                action()
        status = self.trial(action='status')
        self.assertEqual(status['state'], 'vault_locked')
        self.assertNotIn('series', status)
        self.assertNotIn('Alpha', json.dumps(status))
        self.assertEqual(self.requests, [self.targets[0]] * 2)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SeriesBrowser(unittest.TestCase):
    button = staticmethod(chrome.ProviderTrialBrowser.button)
    control = chrome.ProviderTrialBrowser.control
    assert_private = chrome.ProviderTrialBrowser.assert_private
    target = 'https://other.invalid/private-job'

    def setUp(self):
        chrome.ProviderTrialBrowser.setUp(self)
        self.desk.handle('profile-save', dict(storage='session', name='Secret task', target=self.target))
        self.second = personal_history.profile_id(self.target)

    def choose(self):
        from playwright.sync_api import expect
        self.control('Plan a comparison').click()
        first = self.area.get_by_role('combobox', name='Saved HTTPS profile', exact=True)
        other = self.area.get_by_role('combobox', name='Saved HTTPS profile · 2', exact=True)
        expect(other).to_be_disabled()
        first.select_option(self.profile)
        expect(other.locator(f'option[value="{self.profile}"]')).to_have_js_property('disabled', True)
        other.select_option(self.second)
        for label in ('Alpha','Beta'):
            self.area.get_by_role('checkbox', name=label, exact=True).check()
        with self.page.expect_response(chrome.TRIAL) as reply:
            self.control('Preview checks').click()
        self.assertEqual(reply.value.request.post_data_json, dict(
            action='series-preview', storage='session', profile_ids=[self.profile, self.second],
            sample=1, providers=['Alpha','Beta']))
        self.assertEqual(reply.value.headers['cache-control'], 'no-store')
        plan = reply.value.json()
        self.assert_private(reply.value.text())
        expect(self.area).to_contain_text('Planned requests · 4')
        expect(self.area).to_contain_text('Maximum response body bytes · 1,048,576')
        self.assertFalse(self.called)
        return plan

    def start(self, plan):
        dialogs = []

        def accept(dialog):
            dialogs.append(dialog.message)
            dialog.accept()

        self.page.once('dialog', accept)
        with self.page.expect_response(chrome.TRIAL) as reply:
            self.control('Start this stage').click()
        self.assertEqual(reply.value.request.post_data_json, dict(action='start', ticket=plan['ticket'],
                        selection_digest=plan['selection_digest'],confirm=True))
        self.assertIn(plan['series']['sample_digest'], dialogs[0])
        self.assertIn(plan['profile_id'], dialogs[0])
        self.assertNotIn(plan['ticket'], dialogs[0])
        self.assert_private(dialogs[0])
        return reply.value.json()

    def download(self):
        with self.page.expect_download() as downloaded:
            self.control('Export anonymized JSON').click()
        self.assertEqual(downloaded.value.suggested_filename, 'provider-series-anonymized.json')
        text = downloaded.value.path().read_text()
        self.assert_private(text)
        for marker in ('Alpha', 'Beta', 'Secret task', self.profile, self.second, 'trial_id', 'ticket', 'storage'):
            self.assertNotIn(marker, text)
        return json.loads(text)

    def test_confirm_separately_and_save_only_verified_anonymous_cells(self):
        from playwright.sync_api import expect
        plan = self.choose()
        self.page.once('dialog', lambda d: d.dismiss())
        self.control('Start this stage').click()
        self.assertFalse(self.called)
        first = self.start(plan)
        preview = self.control('Preview next stage')
        expect(preview).to_be_visible()
        self.assertEqual(self.called, [chrome.TARGET]*2)
        partial = self.download()
        self.assertEqual(partial['insufficient_cells'], 2)
        self.assertTrue(partial['incomplete'])
        self.control('Close').click()
        self.control('Last comparison').click()
        with self.page.expect_response(lambda r: r.url.endswith('/provider-trial') and
                                       r.request.post_data_json['action'] == 'series-next') as reply:
            preview.click()
        self.assertEqual(reply.value.request.post_data_json, dict(action='series-next', trial_id=first['trial_id']))
        next_plan = reply.value.json()
        self.assertEqual(next_plan['series']['sample_digest'], plan['series']['sample_digest'])
        self.assertNotEqual(next_plan['selection_digest'], plan['selection_digest'])
        self.page.once('dialog', lambda d: d.dismiss())
        self.control('Start this stage').click()
        self.assertEqual(self.called, [chrome.TARGET]*2)
        self.start(next_plan)
        expect(self.area).to_contain_text('All pairs reached N checks.')
        expect(self.area).to_contain_text('Stage · 2 / 2')
        expect(preview).to_have_count(0)
        expect(self.area.locator('table')).to_have_count(4)
        self.assert_private(self.area.inner_html())
        complete = self.download()
        self.assertEqual(complete['insufficient_cells'], 0)
        self.assertFalse(complete['incomplete'])
        self.assertEqual([row['traffic_bytes'] for row in complete['totals']], [28, 28])
        self.assertEqual(self.called, [chrome.TARGET]*2 + [self.target]*2)
        # Reject nested non-numeric fields, even if the outer response matches.
        downloads = []
        self.page.on('download', lambda item: downloads.append(item))
        complete['rows'][0]['latency_ms']['extra'] = 'private'
        self.page.route(chrome.TRIAL, lambda route: route.fulfill(json=dict(
            schema='provider-trial/1', action='series-export', filename='provider-series-anonymized.json',
            trial_id=self.desk.trial._run['id'], export=complete)), times=1)
        self.control('Export anonymized JSON').click()
        expect(self.area).to_contain_text('Could not complete the operation')
        self.assertFalse(downloads)

    def test_site_denial_freezes_partial_series(self):
        from playwright.sync_api import expect

        def respond(request):
            self.called.append(str(request.url))
            return httpx.Response(403)

        def client(*args):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        with patch.object(single.personal_check, 'private_client', side_effect=client):
            self.start(self.choose())
            expect(self.area).to_contain_text('Checks ended early')
        expect(self.control('Preview next stage')).to_have_count(0)
        report = self.download()
        self.assertEqual(report['state'], 'partial')
        self.assertEqual(report['services'][0]['success_rate'], 0)
        self.assertEqual(report['services'][1]['shortfall'], 2)
        self.assertEqual(self.called, [chrome.TARGET]*2)

    def test_stop_active_stage_reports_unstarted_cells(self):
        from playwright.sync_api import expect
        self.pending.set()
        self.start(self.choose())
        self.control('Stop check').click()
        expect(self.area).to_contain_text('Checks stopped')
        expect(self.control('Preview next stage')).to_have_count(0)
        report = self.download()
        self.assertEqual(report['state'], 'stopped')
        self.assertEqual(report['insufficient_cells'], 4)
        self.assertNotIn(self.target, self.called)
