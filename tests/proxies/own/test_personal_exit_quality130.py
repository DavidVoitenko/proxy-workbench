"""Private exit labels from the existing HTTPS check, using only synthetic fixtures."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.own import history, trial_exit_quality
from proxy_workbench.proxies.providers import purchase_denylist
from tests.proxies.own import test_purchase_country_evidence as echo, test_trial_exit_quality as sample


class PersonalExitQuality(unittest.TestCase):
    check = echo.CountryEvidenceTest.check
    private = echo.CountryEvidenceTest.private

    def setUp(self):
        echo.CountryEvidenceTest.setUp(self)
        self.csv = self.home / 'private-data.csv'
        self.rules = self.home / 'private-list.txt'
        self.csv.write_text(sample.DATA)
        self.rules.write_text(sample.LIST)
        self.enterContext(patch.dict(os.environ, {sample.NETWORK: str(self.csv), sample.DENYLIST: str(self.rules)}))
        self.addCleanup(network_facts._cached.cache_clear)

    def test_exact_echo_only_and_no_read_on_listing(self):
        result = self.check('{"ip":"::ffff:11.22.33.44"}')
        expected = dict(network='mobile', denylist='listed')
        self.assertEqual(result['history']['exit_quality'], expected)
        self.csv.write_text('broken')
        self.rules.write_text('broken')
        with patch.object(trial_exit_quality.Snapshot, 'configured', side_effect=AssertionError):
            again = self.desk.handle('list', {})['items'][0]
        self.assertEqual(again['history']['exit_quality'], expected)
        raw = json.dumps(again) + '\n'.join(self.conn.iterdump())
        for marker in ('Private-Company', self.csv.name, self.rules.name, echo.EXIT, 'exit_tags', 'exit_key'):
            self.assertNotIn(marker, raw)
        facts = json.loads(self.conn.execute('SELECT facts FROM personal_evidence').fetchone()[0])
        self.assertEqual(facts[0][5:], [['mobile', 'listed']])
        self.assertEqual(self.check()['history']['exit_quality'], dict(network='unknown', denylist='unknown'))

    def test_missing_source_and_invalid_or_failed_echo(self):
        os.environ[sample.NETWORK] = ''
        self.assertEqual(self.check(sample.V6.decode())['history']['exit_quality'],
                         dict(network='unknown', denylist='not_listed'))
        os.environ[sample.DENYLIST] = ''
        os.environ[sample.NETWORK] = str(self.csv)
        self.assertEqual(self.check(sample.V6.decode())['history']['exit_quality'],
                         dict(network='residential', denylist='unknown'))
        for opts in (dict(status=403), dict(body='127.0.0.1'), dict(body='{"ip":"11.22.33.44","origin":"11.22.33.44"}'),
                     dict(enabled=False)):
            self.assertNotIn('exit_quality', self.check(**opts)['history'])
        os.environ[sample.NETWORK] = ''
        os.environ[purchase_denylist.ENV_NAME] = str(self.rules)
        self.assertNotIn('exit_quality', self.check()['history'])
        raw = self.conn.execute('SELECT facts FROM personal_evidence').fetchone()[0]
        self.assertEqual(len(json.loads(raw)[-1]), 5)

    def test_retention_and_duplicate_ambiguity(self):
        now = time.time()

        def record(at, quality, target=echo.TARGET):
            return history.record(self.conn, self.key, 1, target, 'passed', 2, at, family=6,
                                  country_evidence=('confirmed', 'FR', 'FR'), https_connect=True,
                                  exit_quality=quality)
        quality = ('residential', 'not_listed')
        for offset in range(132):
            self.assertTrue(record(now - 132 + offset, quality))
        raw, facts = self.conn.execute('SELECT events,facts FROM personal_history JOIN personal_evidence USING(id)').fetchone()
        self.assertEqual((len(json.loads(raw)), len(json.loads(facts))), (128, 128))
        self.assertLessEqual(len(facts), history.MAX_HISTORY_BYTES)
        self.assertEqual(history.summary(self.conn, now)[self.key]['exit_quality']['network'], 'residential')
        self.assertNotIn('exit_quality', history.summary(self.conn, now + history.WEEK)[self.key])
        self.assertFalse(record(now - 1, ('hosting', 'listed')))
        row = history.summary(self.conn, now)[self.key]
        self.assertNotIn('exit_quality', row)
        self.assertEqual(row['country_evidence']['status'], 'confirmed')
        self.assertTrue(record(now, quality))
        self.assertTrue(record(now, quality, 'https://other.invalid/'))
        self.assertNotIn('exit_quality', history.summary(self.conn, now)[self.key])
        for bad in (('invalid-private-name', 'listed'), ('isp', 'invalid'), ('isp', 'listed', 'extra')):
            with self.assertRaisesRegex(ValueError, 'invalid_history'):
                record(now + 1, bad)


class TrialHistoryBinding(unittest.TestCase):
    add_accounts = sample.TrialExitQuality.add_accounts
    _assert_no_leaks = sample.TrialExitQuality._assert_no_leaks
    wait_trial = sample.TrialExitQuality.wait_trial
    plan = sample.TrialExitQuality.plan
    preview = sample.TrialExitQuality.preview
    start = sample.TrialExitQuality.start
    finish = sample.TrialExitQuality.finish
    setUp = sample.TrialExitQuality.setUp
    trial = sample.TrialExitQuality.trial

    def test_trial_reuses_its_snapshot_without_cross_run_labels(self):
        with patch.object(trial_exit_quality.Snapshot, 'configured',
                          wraps=trial_exit_quality.Snapshot.configured) as load:
            self.finish(self.plan(1))
        self.assertEqual(load.call_count, 1)
        for row in self.desk.handle('list', {})['items']:
            self.assertEqual(row['history']['exit_quality'], dict(network='mobile', denylist='listed'))
        os.environ[sample.NETWORK] = os.environ[sample.DENYLIST] = ''
        self.finish(self.preview(1))
        for row in self.desk.handle('list', {})['items']:
            self.assertNotIn('exit_quality', row['history'])
