"""Owner-only review with a synthetic connected account. No network or real vault."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.own import history
from proxy_workbench.proxies.providers import replacement as review
from tests.proxies.own import test_provider_sync as fixture
from tests.support.offline_guard import offline_network


TARGET = 'https://owned.invalid/private-path'
OTHER = 'https://owned.invalid/another'
PROFILE = history.profile_id(TARGET)


class ProviderReplacementTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.account = fixture.ProviderTests()
        self.addCleanup(lambda: self.assertTrue(self.account.doCleanups()))
        self.account.setUp()
        self.account.connect(*(fixture.row(i, host=f'11.22.33.{i}') for i in range(1, 5)))
        self.conn = self.account.desk._db['system']
        self.home = self.account.home
        self.file = self.home / 'policy.json'
        self.now = int(time.time()) + 3600
        self.today = datetime.fromtimestamp(self.now, timezone.utc).date()
        self.rows = sorted(self.account.listing(), key=lambda row: row['proxy'])
        self.ids = [row['id'] for row in self.rows]
        entries = [dict(id=row['id'], revision=row['revision']) for row in self.rows]
        self.policy = dict(schema='provider-replacement-policy/1', source='webshare',
                           static=entries[:3], controls=entries[3:], owned_profiles=[PROFILE],
                           limit=2, already_submitted=[], prior_used=0,
                           period_start=str(self.today), period_end=str(self.today + timedelta(days=7)))
        self.enterContext(patch.object(self.account.vault, 'get', side_effect=AssertionError('vault read')))
        self.enterContext(patch.object(review.time, 'time', side_effect=lambda: self.now))

    def event(self, i, age, status, target=TARGET):
        self.assertTrue(history.record(self.conn, self.ids[i], 1, target, status, 15, self.now - age))

    def series(self, *, ages=(1200, 600, 0), control='passed', target=TARGET):
        for age in ages:
            for index in range(3):
                self.event(index, age, 'proxy_timeout' if index == 0 else 'proxy_error')
            self.event(3, age + 5, control, target)

    def cli(self, *args, error=None, raw=None):
        self.file.write_text(raw if raw is not None else json.dumps(self.policy), encoding='utf-8')
        out = StringIO()
        with redirect_stdout(out):
            rc = __main__.main(['provider-replacement', '--data', str(self.home), '--policy', str(self.file), *args])
        value = out.getvalue()
        self.account.redacted(value)
        for marker in ('acc_', 'sec_', PROFILE, 'owned.invalid', '11.22.', 'private-path', str(self.home)):
            self.assertNotIn(marker, value)
        result = json.loads(value)
        self.assertEqual(rc, 2 if error else 0, result)
        self.assertEqual(result.get('error'), error, result)
        self.assertEqual(result['provider_changes'], 0)
        return result

    def decide(self, response, decision='submitted', number=1, **options):
        return self.cli('--record', decision, '--item', str(number), '--revision', response['revision'], **options)

    def states(self, response=None):
        return [row['state'] for row in (response or self.cli())['rows']]

    def test_preview_is_read_only_and_anonymous_and_default_matches_explicit(self):
        self.series()
        before = self.account.desk.path.read_bytes()
        result = self.cli('--dry-run')
        self.assertEqual(result, self.cli())
        self.assertTrue(result['dry_run'])
        self.assertEqual(self.states(result), ['review', 'review', 'limit_reached'])
        self.assertEqual(result['rows'][0]['failures'], 3)
        self.assertEqual(result['planned'], 2)
        self.assertEqual(before, self.account.desk.path.read_bytes())
        self.decide(result, number=3, error='not_eligible')
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='provider_replacement'").fetchone())

    def test_decisions_are_append_only_survive_restart_and_do_not_remove_history(self):
        self.series()
        before = self.conn.execute('SELECT * FROM personal_history ORDER BY id').fetchall()
        plan = self.cli()
        saved = self.decide(plan)
        self.assertEqual(saved['used'], 1)
        self.decide(plan, error='revision_conflict')
        self.decide(saved, error='not_eligible')
        kept = self.decide(saved, 'kept', 2)
        self.assertEqual(kept['remaining'], 1)
        self.assertEqual(self.states(), ['already_submitted', 'kept', 'review'])
        self.assertEqual(self.decide(kept, number=3)['remaining'], 0)
        self.assertEqual(before, self.conn.execute('SELECT * FROM personal_history ORDER BY id').fetchall())
        self.assertEqual(self.conn.execute('SELECT count(*) FROM provider_replacement').fetchone()[0], 3)
        self.account.desk.close()
        self.assertEqual(self.states(), ['already_submitted', 'kept', 'already_submitted'])

    def test_period_limit_prior_usage_and_duplicate_prevention(self):
        self.series()
        self.policy.update(prior_used=1, already_submitted=[self.ids[1]])
        plan = self.cli()
        self.assertEqual(self.states(plan), ['review', 'already_submitted', 'limit_reached'])
        saved = self.decide(plan)
        self.assertEqual(saved['remaining'], 0)
        self.policy.update(limit=3)
        self.cli(error='period_conflict')
        self.policy.update(limit=2, period_start=str(self.today - timedelta(days=1)))
        self.cli(error='period_conflict')
        self.policy.update(period_start=str(self.today), prior_used=0, already_submitted=[])
        self.cli(error='period_conflict')
        self.now += 7 * history.DAY
        self.cli(error='outside_period')
        self.policy.update(period_start=str(self.today + timedelta(days=7)),
                           period_end=str(self.today + timedelta(days=14)))
        self.series()
        self.assertEqual(self.states(), ['already_submitted', 'review', 'review'])

    def test_network_loss_and_failure_of_another_target_are_not_proof(self):
        self.series(control='network_down')
        self.assertEqual(self.states(), ['missing_control'] * 3)
        self.now += 1800
        self.series(target=OTHER)
        self.assertEqual(self.states(), ['missing_control'] * 3)

    def test_nearby_failed_control_contradicts_pass_and_invalidates_review(self):
        self.series()
        valid = self.cli()
        self.event(3, 0, 'network_down', OTHER)
        self.assertEqual(self.states(), ['missing_control'] * 3)
        self.decide(valid, error='revision_conflict')

    def test_non_owned_target_and_only_future_pass_are_excluded(self):
        self.series()
        self.policy['owned_profiles'] = [history.profile_id(OTHER)]
        self.assertEqual(self.states(), ['outside_scope'] * 3)
        self.policy['owned_profiles'] = [PROFILE]
        self.now += 600
        self.event(0, 0, 'proxy_error')
        self.event(3, -1, 'passed')
        self.assertEqual(self.states()[0], 'missing_control')

    def test_same_address_cannot_act_as_a_control_even_with_a_different_login(self):
        self.conn.execute('UPDATE accesses SET endpoint_id=(SELECT endpoint_id FROM accesses WHERE id=?) '
                          'WHERE id=?', (self.ids[0], self.ids[3]))
        self.cli(error='duplicate_address')

    def test_tied_profiles_each_require_an_exact_matching_control(self):
        self.series()
        self.policy['owned_profiles'].append(history.profile_id(OTHER))
        self.event(0, 0, 'proxy_error', OTHER)
        self.assertEqual(self.states()[0], 'missing_control')
        self.event(3, 5, 'passed', OTHER)
        self.assertEqual(self.cli()['rows'][0]['failures'], 3)
        self.assertEqual(self.states()[0], 'review')

    def test_latest_ambiguous_checks_and_success_break_the_series(self):
        self.series()
        original = self.cli()
        for status in ('blocked', 'verification_required', 'service_error', 'content_mismatch', 'rate_limited',
                       'auth_failed', 'auth_required', 'network_down', 'timeout', 'dns_error', 'unknown'):
            self.now += 1
            self.event(0, 0, status)
            self.assertEqual(self.states()[0], 'inconclusive', status)
        self.now += 1
        self.event(0, 0, 'passed', OTHER)
        self.assertEqual(self.states()[0], 'recovered')
        self.decide(original, error='revision_conflict')

    def test_time_spacing_freshness_cap_and_control_reuse(self):
        self.series(ages=(100, 50, 0))
        self.assertEqual(self.states(), ['short_series'] * 3)
        self.now += 5000
        self.series(ages=(1000, 30))
        self.event(0, 0, 'proxy_error')
        self.assertEqual(self.cli()['rows'][0]['failures'], 1)
        self.now += 5000
        self.series()
        plan = self.cli()
        self.assertEqual(plan['planned'], 2)
        self.now += 901
        self.assertEqual(self.states(), ['stale'] * 3)
        self.decide(plan, error='revision_conflict')

    def test_revision_and_source_check_even_if_the_label_is_unchanged(self):
        self.series()
        plan = self.cli()
        self.conn.execute("UPDATE personal SET note='manual' WHERE id=?", (self.ids[0],))
        self.decide(plan, error='revision_conflict')
        self.conn.execute('UPDATE personal SET revision=revision+1 WHERE id=?', (self.ids[0],))
        self.cli(error='revision_conflict')
        self.conn.execute('DELETE FROM provider_link WHERE access_id=?', (self.ids[1],))
        self.cli(error='ownership_conflict')

    def test_invalid_or_extra_arguments_fail_closed(self):
        self.cli('--record', 'submitted', error='invalid_arguments')
        self.cli('--apply', 'acc_canary', error='invalid_arguments')
        self.cli('--data', str(self.home), error='invalid_arguments')
        self.cli(raw='{"source":"redacted","source":"bad"}', error='invalid_policy')
        self.policy.update(limit=True)
        self.cli(error='invalid_policy')
        self.policy.update(limit=1, controls=self.policy['static'][:1])
        self.cli(error='invalid_policy')
