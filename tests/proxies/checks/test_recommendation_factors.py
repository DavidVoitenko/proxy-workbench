"""The recommendation detail must reproduce the published ranking exactly."""

import json
import math
import random
import unittest

from proxy_workbench.proxies.checks import engine as core


PROXY = 'http://192.0.2.1:8080'
FACTORS = {'quality', 'checks', 'passes', 'history_estimated', 'families', 'known_sources',
           'source_relative', 'uptime_factor', 'rarity_factor', 'source_factor', 'score'}


def previous_score(row, quality, families, sources):
    """Independent reference from the original algorithm on valid measurements."""
    rates = {name: (sample['passed'] + 1) / (sample['checked'] + 10)
             for name, sample in quality.items()}
    best = max(rates.values(), default=0) or 1
    known = [rates[key] for key in sources.get(row['proxy'], ()) if key in rates]
    source = (sum(known) / len(known) if known else best / 2) / best
    history = row['history']
    uptime = history['passes'] / history['checks'] if history['checks'] else 0
    rarity = 1 / math.sqrt(max(1, families.get(row['proxy'], 1)))
    return round((row.get('score') or 0) * (0.5 + 0.5 * uptime) *
                 (0.5 + 0.5 * rarity) * (0.5 + 0.5 * source), 5)


class RecommendationFactorTests(unittest.TestCase):
    def test_numeric_contract_average_weighting_and_no_private_fields(self):
        quality = {'CANARY-a': dict(passed=3, checked=7), 'CANARY-b': dict(passed=5, checked=19),
                   'CANARY-best': dict(passed=93, checked=95)}
        row = dict(proxy=PROXY, score=81.123456, history=dict(checks=11, passes=7, last_ok=123),
                   secret='CANARY', note='CANARY', samples=[dict(target='CANARY')])
        sources = {PROXY: ('CANARY-a', 'CANARY-a', 'CANARY-b', 'CANARY-unknown')}
        scorer = core.recommender(quality, {PROXY: 3}, sources)
        explanation = scorer.explain(row)
        relative = (sum([4 / 17, 4 / 17, 6 / 29]) / 3) / (94 / 105)
        self.assertEqual(explanation, dict(quality=81.123456, checks=11, passes=7,
                                          history_estimated=False, families=3, known_sources=3,
                                          source_relative=relative, uptime_factor=0.5 + 0.5 * (7 / 11),
                                          rarity_factor=0.5 + 0.5 * (1 / math.sqrt(3)),
                                          source_factor=0.5 + 0.5 * relative, score=scorer(row)))
        encoded = json.dumps(explanation, allow_nan=False)
        self.assertNotIn('CANARY', encoded)
        self.assertNotIn(PROXY, encoded)

    def test_legacy_history_applies_threshold_and_zero_checks_are_explicit(self):
        scorer = core.recommender(None, {}, {}, min_success=0.75)
        row = dict(proxy=PROXY, score=80, min_target_reliability=0.75)
        for legacy in (row, dict(row, history=None), dict(row, history={})):
            info = scorer.explain(legacy)
            self.assertIs(info['history_estimated'], True)
            self.assertEqual((info['checks'], info['passes'], info['uptime_factor']), (1, 1, 1))
            self.assertEqual((info['families'], info['rarity_factor']), (0, 1))
            self.assertEqual((info['known_sources'], info['source_relative'], info['source_factor']), (0, 0.5, 0.75))
            self.assertEqual(scorer(legacy), 60)
        failed = dict(row, min_target_reliability=0.74)
        self.assertEqual(scorer.explain(failed)['passes'], 0)
        self.assertEqual(scorer(failed), 30)
        zero = scorer.explain(dict(row, history=dict(checks=0, passes=0)))
        self.assertIs(zero['history_estimated'], False)
        self.assertEqual((zero['checks'], zero['passes'], zero['uptime_factor']), (0, 0, 0.5))

    def test_batched_lookups_use_current_membership_and_never_reuse_a_row_score(self):
        families, sources = {}, {}
        quality = {'good': dict(checked=20, passed=17), 'weak': dict(checked=10, passed=0)}
        scorer = core.recommender(quality, families, sources)
        row = dict(proxy=PROXY, score=80, history=dict(checks=1, passes=1))
        self.assertEqual(scorer(row), 60)
        families[PROXY], sources[PROXY] = 4, 'good'
        self.assertEqual(scorer.explain(row)['source_relative'], 1)
        self.assertEqual(scorer.explain(row)['families'], 4)
        second = dict(row, history=dict(checks=4, passes=0))
        self.assertEqual(scorer(second), 30)
        sources[PROXY] = ['weak', 'missing']
        self.assertEqual(scorer.explain(row)['known_sources'], 1)
        self.assertEqual(scorer(row), 32.5)
        families.clear()
        sources.clear()
        self.assertEqual(scorer.explain(row)['families'], 0)
        self.assertEqual(scorer(row), 60)

    def test_every_score_and_sort_key_match_the_original_formula(self):
        rng = random.Random(612)
        quality = {str(i): dict(checked=100 + i, passed=i * 3) for i in range(25)}
        rows, families, sources = [], {}, {}
        for i in range(512):
            key = f'fixture-{i}'
            checks = rng.randint(0, 1000)
            rows.append(dict(proxy=key, score=rng.choice([rng.random() * 100, 91.234565, 0, 100]),
                             history=dict(checks=checks, passes=rng.randint(0, checks))))
            if i % 7:
                families[key] = rng.randint(0, 100)
            if i % 9:
                sources[key] = tuple(str(rng.randint(0, 27)) for _ in range(rng.randint(0, 8)))
        scorer = core.recommender(quality, families, sources)
        expected = [previous_score(row, quality, families, sources) for row in rows]
        measured = [scorer(row) for row in rows]
        self.assertEqual(measured, expected)
        self.assertEqual([scorer.explain(row)['score'] for row in rows], expected)
        ordered = core.sort_rows([dict(row, recommended=n) for row, n in zip(rows, measured)], 'recommended')
        indices = sorted(range(len(rows)), key=lambda i: (-expected[i], -rows[i]['score'], rows[i]['proxy']))
        self.assertEqual([row['proxy'] for row in ordered], [rows[i]['proxy'] for i in indices])

    def test_many_revisions_reuse_only_the_immutable_source_rate(self):
        class Keys(tuple):
            reads = 0

            def __iter__(self):
                self.reads += 1
                return super().__iter__()

        quality = {'a': dict(passed=5, checked=10), 'b': dict(passed=2, checked=10)}
        repeated = Keys(['a'] * 1000)
        sources = {PROXY: repeated}
        scorer = core.recommender(quality, {}, sources)
        row = dict(proxy=PROXY, score=75, history=dict(checks=1, passes=1))
        for i in range(1000):
            self.assertEqual(scorer(dict(row, score=i)), i)
        self.assertEqual(scorer.explain(row)['known_sources'], 1000)
        self.assertEqual(repeated.reads, 1)
        sources[PROXY] = ['a', 'a']
        self.assertEqual(scorer(row), 75)
        sources[PROXY][:] = ['b', 'b']
        self.assertEqual(scorer.explain(row)['source_relative'], 0.5)
        self.assertEqual(scorer(row), 56.25)

    def test_malformed_statistics_cannot_affect_other_sources_or_escape_as_text(self):
        row = dict(proxy=PROXY, score=64, history={'checks': 1, 'passes': 1})
        for bad in (None, True, 'CANARY', [], {}, float('nan'), float('inf'), 10**400):
            with self.subTest(value=bad):
                quality = {'a': dict(passed=3, checked=6), 'b': dict(passed=bad, checked=12),
                           'c': dict(passed=5, checked=bad), 'd': 'CANARY'}
                scorer = core.recommender(quality, {PROXY: bad}, {PROXY: ('a', 'b', 'c', 'd')})
                result = scorer.explain(row)
                self.assertEqual((result['known_sources'], result['source_relative'], result['families']), (1, 1, 0))
                self.assertEqual(scorer(row), 64)
                damaged = dict(row, score=bad, history=dict(checks=bad, passes=bad))
                info = scorer.explain(damaged)
                self.assertEqual(set(info), FACTORS)
                self.assertEqual(info['score'], 0)
                self.assertEqual(info['score'], scorer(damaged))
                self.assertNotIn('CANARY', json.dumps(info, allow_nan=False))
        scorer = core.recommender(['CANARY'], None, None)
        self.assertEqual(scorer.explain(row)['known_sources'], 0)
        self.assertEqual(scorer(dict(row, history='CANARY')), 24)
