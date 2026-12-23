"""Measured exit classification from synthetic local sources, with no external requests."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.providers import purchase_denylist
from proxy_workbench.proxies.own import trial_exit_quality
from tests.proxies.providers import test_trial_exit_diversity as fixture


IP, V6 = fixture.IP, fixture.V6
DATA = """network,asn,as_name,network_type
11.22.33.0/24,64496,Private-Company,mobile
2606:4700:4700::/48,64497,Private-Company,residential
192.0.2.0/24,64498,Entry-Only,hosting
"""
LIST = '11.22.33.0/24\n192.0.2.1\n'
NETWORK = network_facts.ENV_NAME
DENYLIST = trial_exit_quality.DENYLIST_ENV


def quality(*, mobile=0, residential=0, unknown=0, listed=0, not_listed=0, unavailable=0):
    return dict(network=dict(mobile=mobile, hosting=0, residential=residential, isp=0, unknown=unknown),
                denylist=dict(listed=listed, not_listed=not_listed, unknown=unavailable))


class TrialExitQuality(unittest.TestCase):
    add_accounts = fixture.TrialExitDiversity.add_accounts
    _assert_no_leaks = fixture.TrialExitDiversity._assert_no_leaks
    trial = fixture.TrialExitDiversity.trial
    wait_trial = fixture.TrialExitDiversity.wait_trial
    plan = fixture.TrialExitDiversity.plan
    preview = fixture.TrialExitDiversity.preview
    start = fixture.TrialExitDiversity.start

    def setUp(self):
        fixture.TrialExitDiversity.setUp(self)
        self.csv = self.home / 'private-network.csv'
        self.rules = self.home / 'private-rules.txt'
        self.csv.write_text(DATA)
        self.rules.write_text(LIST)
        self.enterContext(patch.dict(os.environ, {NETWORK: str(self.csv), DENYLIST: str(self.rules)}))
        self.default_reply = 200, IP
        self.addCleanup(network_facts._cached.cache_clear)

    def finish(self, plan):
        self.start(plan)
        result = self.wait_trial()
        self.assertEqual(result['state'], 'completed')
        self.assertNotIn('exit_quality', self.desk.trial._run)
        return result

    def assert_counts(self, rows, expected):
        self.assertEqual([r['exit_quality'] for r in rows], expected)
        for row in rows:
            for counts in row['exit_quality'].values():
                self.assertEqual(sum(counts.values()), row['exit_diversity']['unique_exits'])

    def test_only_unique_successful_echoes_in_results_cost_and_export(self):
        plan = self.plan(4)
        self.replies = [
            (200, IP), (200, V6),
            (200, b'::ffff:11.22.33.44'), (200, b'2606:4700:4700:0:0:0:0:1111'),
            (200, V6), (403, IP),
            (200, b'1.1.1.1'), (200, b'{"ip":"11.22.33.44","origin":"11.22.33.44"}'),
        ]
        load = network_facts.NetworkFacts.from_file
        read = purchase_denylist._read_file
        with patch.object(network_facts.NetworkFacts, 'from_file', wraps=load) as network, \
                patch.object(purchase_denylist, '_read_file', wraps=read) as rules, \
                patch.object(network_facts, 'network_type', wraps=network_facts.network_type) as classify:
            result = self.finish(plan)
        self.assertEqual((network.call_count, rules.call_count, classify.call_count), (1, 1, 3))
        expected = [quality(mobile=1, residential=1, unknown=1, listed=1, not_listed=2),
                    quality(residential=1, not_listed=1)]
        rows = result['results']['rows']
        self.assert_counts(rows, expected)
        rows[0]['exit_quality']['network']['unknown'] = -1
        self.rules.write_text('broken')
        self.csv.write_text('broken')
        prices = self.trial(action='cost', trial_id=result['trial_id'], rates={})
        self.assert_counts(prices['rows'], expected)
        prices['rows'][0]['exit_quality']['denylist']['listed'] = -1
        for timed in (False, True):
            exported = self.trial(action='export', trial_id=result['trial_id'], include_period=timed)['export']
            self.assert_counts(exported['providers'], expected)
            raw = json.dumps([exported, prices, result]) + '\n'.join(self.desk._db['session'].iterdump())
            for value in (IP.decode(), V6.decode(), '1.1.1.1', self.csv.name, self.rules.name, 'Private-Company'):
                self.assertNotIn(value, raw)
            exported['providers'][0]['exit_quality']['network']['mobile'] = -1
        self.assert_counts(self.trial(action='status')['results']['rows'], expected)
        self.assertEqual(len(self.requests), 8)

    def test_disabling_echo_or_both_sources_preserves_old_rows(self):
        with patch.object(network_facts.NetworkFacts, 'from_file', side_effect=AssertionError), \
                patch.object(purchase_denylist, '_read_file', side_effect=AssertionError):
            result = self.finish(self.plan(1, enabled=False))
            self.assertNotIn('exit_quality', json.dumps(result))
            os.environ[NETWORK] = os.environ[DENYLIST] = ''
            os.environ[purchase_denylist.ENV_NAME] = str(self.rules)
            self.desk.handle('profile-save', dict(storage='session', name='test', exit_lookup=True,
                                                  target='https://qa.invalid/ready', expected_status=200))
            result = self.finish(self.preview(1))
            self.assertIn('exit_diversity', json.dumps(result))
            self.assertNotIn('exit_quality', json.dumps(result))

    def test_exit_list_is_independent_and_unavailable_sources_stay_unknown(self):
        os.environ[purchase_denylist.ENV_NAME] = str(self.rules)
        os.environ[DENYLIST] = ''
        self.assert_counts(self.finish(self.plan(1))['results']['rows'], [quality(mobile=1, unavailable=1)] * 2)
        os.environ[NETWORK] = ''
        os.environ[DENYLIST] = str(self.rules)
        self.assert_counts(self.finish(self.preview(1))['results']['rows'], [quality(unknown=1, listed=1)] * 2)
        os.environ[NETWORK] = str(self.csv)
        self.csv.write_text('broken')
        for rule in ('# only a comment', 'broken', 'http://example.invalid:8000'):
            self.rules.write_text(rule)
            self.assert_counts(self.finish(self.preview(1))['results']['rows'], [quality(unknown=1, unavailable=1)] * 2)

    def test_changed_source_invalidated_for_all_providers(self):
        observe = trial_exit_quality.Snapshot.observe
        for i, (name, path, expected) in enumerate((
                (NETWORK, self.csv, quality(unknown=1, listed=1)),
                (DENYLIST, self.rules, quality(mobile=1, unavailable=1)))):
            self.csv.write_text(DATA)
            self.rules.write_text(LIST)

            def replace(snapshot, tag, packed):
                observe(snapshot, tag, packed)
                path.write_text('replaced')

            with self.subTest(source=name), patch.object(trial_exit_quality.Snapshot, 'observe', replace):
                self.assert_counts(self.finish(self.preview(1) if i else self.plan(1))['results']['rows'],
                                   [expected] * 2)

    def test_reuse_one_network_index_without_carrying_over_exits_or_stale_labels(self):
        plan = self.plan(1)
        with patch.object(network_facts.NetworkFacts, 'from_file', wraps=network_facts.NetworkFacts.from_file) as load:
            self.assert_counts(self.finish(plan)['results']['rows'], [quality(mobile=1, listed=1)] * 2)
            self.default_reply = 200, V6
            self.assert_counts(self.finish(self.preview(1))['results']['rows'],
                               [quality(residential=1, not_listed=1)] * 2)
            self.assertEqual(load.call_count, 1)
            self.csv.write_text(DATA.replace('residential', 'hosting'))
            updated = quality(not_listed=1)
            updated['network']['hosting'] = 1
            self.assert_counts(self.finish(self.preview(1))['results']['rows'], [updated] * 2)
            self.assertEqual(load.call_count, 2)

    def test_zero_counts_when_there_are_no_usable_echoes(self):
        self.default_reply = 200, b'not an address'
        self.assert_counts(self.finish(self.plan(1))['results']['rows'], [quality()] * 2)

    def test_change_during_load_and_untrusted_paths_never_fall_back_to_entry_rules(self):
        plan = self.plan(1)
        read = network_facts.NetworkFacts.from_file

        def load(path):
            database = read(path)
            self.rules.write_text('12.0.0.0/8\n')
            return database

        with patch.object(network_facts.NetworkFacts, 'from_file', side_effect=load):
            result = self.finish(plan)
        self.assert_counts(result['results']['rows'], [quality(mobile=1, unavailable=1)] * 2)
        os.environ[NETWORK] = 'relative.csv'
        os.environ[DENYLIST] = 'https://private.invalid/list'
        with patch.object(network_facts.NetworkFacts, 'from_file', side_effect=AssertionError), \
                patch.object(purchase_denylist, '_read_file', side_effect=AssertionError):
            result = self.finish(self.preview(1))
        self.assert_counts(result['results']['rows'], [quality(unknown=1, unavailable=1)] * 2)
