"""One private HTTPS trial, synthetic accounts and in-memory transport only."""
import asyncio
import gzip
import json
import os
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import exit_country, desk as personal, check as personal_check
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.providers import cost as provider_cost, trial as provider_trial
from tests.proxies.providers import test_provider_trial as fixture


IP = b'11.22.33.44'
V6 = b'2606:4700:4700::1111'
ZERO = dict(observations=0, unique_exits=0, repeated_assignments=0)


class TrialExitDiversity(unittest.TestCase):
    add_accounts = fixture.ProviderTrialTest.add_accounts
    _assert_no_leaks = fixture.ProviderTrialTest._assert_no_leaks
    trial = fixture.ProviderTrialTest.trial
    wait_trial = fixture.ProviderTrialTest.wait_trial

    def setUp(self):
        fixture.ProviderTrialTest.setUp(self)
        self.enterContext(patch.dict(os.environ, {exit_country.ENV_NAME: ''}))
        self.enterContext(patch.object(personal, 'CHECK_WORKERS', 1))
        self.desk.trial.clock = personal.time.time
        path = geoip.default_path(self.home)
        path.parent.mkdir()
        path.write_bytes(gzip.compress(IP + b',' + IP + b',DE\n'))

    def plan(self, count, enabled=True, storage='session'):
        self.add_accounts('Alpha', count, storage=storage)
        self.add_accounts('Beta', count, offset=10, storage=storage)
        saved = self.desk.handle('profile-save', dict(storage=storage, name='test', exit_lookup=enabled,
                                                       target=fixture.HTTPS_TARGET, expected_status=200))
        self.profile = saved['profiles'][0]['id']
        return self.preview(count, storage)

    def preview(self, count, storage='session'):
        return self.trial(action='preview', storage=storage, providers=['Alpha', 'Beta'],
                          profile_id=self.profile, sample=count)

    def start(self, plan):
        return self.trial(action='start', ticket=plan['ticket'], confirm=True)

    def assert_cleared(self):
        self.assertNotIn('exit_key', self.desk.trial._run)
        self.assertNotIn('exit_tags', self.desk.trial._run)

    def test_normalized_counts_by_provider_only_no_extra_requests_or_identifiers(self):
        plan = self.plan(4)
        self.assertEqual(self.requests, [])
        self.replies = [
            (200, IP), (200, V6),
            (200, b'{"origin":"::ffff:11.22.33.44"}'), (200, b'2606:4700:4700:0:0:0:0:1111'),
            (200, b'{"ip":"2606:4700:4700::1111"}'), (403, IP),
            (200, b'127.0.0.1'), (200, b'{"ip":"11.22.33.44","origin":"11.22.33.44"}'),
        ]
        self.start(plan)
        result = self.wait_trial()
        self.assertEqual(result['state'], 'completed')
        self.assert_cleared()
        expected = [dict(observations=3, unique_exits=2, repeated_assignments=1),
                    dict(observations=2, unique_exits=1, repeated_assignments=1)]
        rows = result['results']['rows']
        self.assertEqual([row['exit_diversity'] for row in rows], expected)
        prices = self.trial(action='cost', trial_id=result['trial_id'], rates={})
        prices['rows'][0]['exit_diversity']['observations'] = -1
        rows[0]['exit_diversity']['observations'] = -1
        self.assertEqual(self.trial(action='status')['results']['rows'][0]['exit_diversity'], expected[0])
        for timed in (False, True):
            exported = self.trial(action='export', trial_id=result['trial_id'], include_period=timed)['export']
            self.assertEqual([r['exit_diversity'] for r in exported['providers']], expected)
            provider_cost._validate_trial(exported)
            dump = json.dumps([exported, result]) + '\n'.join(self.desk._db['session'].iterdump())
            for marker in (IP.decode(), V6.decode(), 'exit_key', 'exit_tags'):
                self.assertNotIn(marker, dump)
        self.assertEqual(self.requests, [fixture.HTTPS_TARGET] * 8)

    def test_missing_database_and_fresh_key_each_run(self):
        geoip.default_path(self.home).rename(self.home / 'unused')
        self.default_reply = (200, IP)
        tags = []
        collect = provider_trial.Trial._collect_results

        def capture(trial, run):
            tags.append(set(run['exit_tags'].values()))
            return collect(trial, run)

        with patch.object(provider_trial.Trial, '_collect_results', capture):
            for i in range(2):
                self.start(self.preview(1) if i else self.plan(1))
                result = self.wait_trial()
                self.assert_cleared()
                for row in result['results']['rows']:
                    self.assertEqual(row['exit_diversity'], dict(observations=1, unique_exits=1, repeated_assignments=0))
        self.assertTrue(tags[0] and tags[1] and tags[0].isdisjoint(tags[1]))
        for tag in tags[0] | tags[1]:
            self.assertNotIn(tag.hex(), json.dumps(result) + '\n'.join(self.desk._db['session'].iterdump()))

    def test_disabled_profile_does_not_observe_or_add_fields(self):
        self.default_reply = (200, IP)
        with patch.object(self.desk.trial, 'prepare_exit_observer', side_effect=AssertionError):
            self.start(self.plan(1, enabled=False))
            result = self.wait_trial()
        self.assertEqual(result['state'], 'completed')
        self.assertNotIn('exit_diversity', json.dumps(result))
        exported = self.trial(action='export', trial_id=result['trial_id'])['export']
        self.assertNotIn('exit_diversity', json.dumps(exported))
        provider_cost._validate_trial(exported)

    def test_uncommitted_echo_excluded_on_stop(self):
        entered = threading.Event()
        check = personal_check.check_one
        self.default_reply = (200, IP)

        async def hold(*args, **kwargs):
            result = await check(*args, **kwargs)
            if len(self.requests) == 2:
                entered.set()
                await asyncio.sleep(10)
            return result

        with patch.object(personal_check, 'check_one', hold):
            trial_id = self.start(self.plan(1))['trial_id']
            self.assertTrue(entered.wait(3))
            self.trial(action='stop', trial_id=trial_id)
            result = self.wait_trial()
        self.assertEqual(result['state'], 'stopped')
        self.assert_cleared()
        self.assertEqual([r['exit_diversity']['observations'] for r in result['results']['rows']], [1, 0])
        self.assertEqual(result['results']['rows'][1]['exit_diversity'], ZERO)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_vault_loss_discards_keys_and_counts(self):
        self.desk.handle('vault-create', dict(password='synthetic local passphrase', confirm=True))
        plan = self.plan(1, storage='file')
        self.default_reply = (200, IP)
        with patch.object(file_vault.FileVault, 'save', side_effect=OSError):
            self.start(plan)
            self.desk.worker.join(5)
        self.assert_cleared()
        self.assertIsNone(self.trial(action='status')['results'])

    def test_only_bounded_integer_counts_allowed_in_export(self):
        self.start(self.plan(1))
        result = self.wait_trial()
        payload = self.trial(action='export', trial_id=result['trial_id'])['export']
        self.assertEqual(payload['providers'][0]['exit_diversity'], ZERO)
        provider_cost._validate_trial(payload)
        for values in (dict(ZERO, address='private'), dict(ZERO, unique_exits=False),
                       dict(ZERO, observations=1), dict(ZERO, observations=1, repeated_assignments=1),
                       dict(ZERO, observations=2, unique_exits=2)):
            payload['providers'][0]['exit_diversity'] = values
            with self.assertRaises(provider_cost.Invalid):
                provider_cost._validate_trial(payload)
