"""Diagnostics of unconfirmed time in the offline exit audit, on synthetic documentation addresses."""
import json
import unittest

from proxy_workbench.proxies.providers import exit_audit as audit
from tests.support.offline_guard import offline_network


NOW = 1_700_000_000
T0 = NOW - 3600
V4A, V4B, V6A = '203.0.113.10', '203.0.113.11', '2001:db8::10'
SECRETS = (V4A, V4B, V6A, '203.0.113', '2001:db8', 'sess-private')
ZERO = {reason: dict(intervals=0, seconds=0) for reason in audit.REASONS}


def obs(at, ip=None, session='sess-private-1'):
    item = dict(at=at, session=session)
    if ip is not None:
        item['ip'] = ip
    return item


def every(start, stop, step, ip, session='sess-private-1'):
    return [obs(t, ip, session) for t in range(start, stop + 1, step)]


def reasons(**values):
    result = {reason: dict(value) for reason, value in ZERO.items()}
    for reason, (intervals, seconds) in values.items():
        result[reason] = dict(intervals=intervals, seconds=seconds)
    return result


class ExitCoverage(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.terms = dict(schema='exit-terms/1', max_gap_seconds=30, sticky_seconds=600,
                          sessions=[dict(session='sess-private-1', start=T0)])

    def run_build(self, observations, **kwargs):
        return audit.build(dict(schema='exit-log/1', observations=observations), self.terms, now=NOW, **kwargs)

    def assertAccounted(self, session):
        """Confirmed and unconfirmed seconds of every family add up to the promised window."""
        for family in session['families'].values():
            lost = sum(v['seconds'] for v in family['unconfirmed']['by_reason'].values())
            self.assertEqual(family['covered_seconds'] + lost, session['promised_seconds'])

    def test_fully_confirmed_session_has_no_unconfirmed_time(self):
        result = self.run_build(every(T0, T0 + 600, 20, V4A))
        family = result['sessions'][0]['families']['ipv4']
        self.assertEqual(family['confirmed_share'], 1.0)
        self.assertEqual(family['unconfirmed'], dict(by_reason=ZERO, longest=None))
        self.assertIsNone(result['sessions'][0]['longest_unconfirmed'])
        self.assertEqual(result['unconfirmed'], dict(sessions_incomplete=0, intervals=dict.fromkeys(audit.REASONS, 0),
                                                     longest=None))

    def test_each_hole_gets_its_reason_and_the_longest_is_named(self):
        # Starts 20 s late, misses 220..280 (gap 100 s > 30 s), one failed check
        # at 410 and stops 40 s before the promised end.
        log = [o for o in every(T0 + 20, T0 + 560, 20, V4A) if not T0 + 200 < o['at'] < T0 + 300]
        log.append(obs(T0 + 410))
        session = self.run_build(log)['sessions'][0]
        family = session['families']['ipv4']
        self.assertEqual(family['unconfirmed']['by_reason'], reasons(
            before_first_observation=(1, 20), max_gap_exceeded=(1, 100), unknown_result=(1, 20),
            after_last_observation=(1, 40)))
        self.assertEqual((family['covered_seconds'], family['confirmed_share']), (420, 0.7))
        self.assertEqual(family['unconfirmed']['longest'],
                         dict(reason='max_gap_exceeded', from_at=T0 + 200, to_at=T0 + 300, seconds=100))
        self.assertEqual(session['longest_unconfirmed'],
                         dict(family='ipv4', reason='max_gap_exceeded', from_at=T0 + 200, to_at=T0 + 300,
                              seconds=100))
        self.assertAccounted(session)

    def test_a_gap_is_never_counted_as_a_hold(self):
        session = self.run_build([obs(T0, V4A), obs(T0 + 600, V4A)])['sessions'][0]
        family = session['families']['ipv4']
        self.assertEqual(session['verdict'], 'not_contradicted')
        self.assertEqual((family['covered_seconds'], family['confirmed_share'],
                          family['longest_confirmed_hold_seconds']), (0, 0.0, 0))
        self.assertEqual(family['unconfirmed']['by_reason'], reasons(max_gap_exceeded=(1, 600)))
        # Many short gaps in a row are still no confirmation.
        session = self.run_build(every(T0, T0 + 600, 31, V4A))['sessions'][0]
        family = session['families']['ipv4']
        self.assertEqual((family['covered_seconds'], family['unconfirmed']['by_reason']['max_gap_exceeded']),
                         (0, dict(intervals=19, seconds=589)))
        self.assertAccounted(session)

    def test_change_and_families_are_reported_separately(self):
        log = (every(T0, T0 + 240, 20, V4A) + every(T0 + 300, T0 + 600, 20, V4B)
               + every(T0 + 10, T0 + 450, 20, V6A))
        session = self.run_build(log)['sessions'][0]
        self.assertEqual(session['verdict'], 'changed')
        v4, v6 = session['families']['ipv4'], session['families']['ipv6']
        self.assertEqual(v4['unconfirmed']['by_reason'], reasons(exit_changed=(1, 60)))
        self.assertEqual(v6['unconfirmed']['by_reason'], reasons(before_first_observation=(1, 10),
                                                                 after_last_observation=(1, 150)))
        self.assertEqual((v4['confirmed_share'], v6['confirmed_share']), (0.9, 0.7333))
        # The session's longest hole is the IPv6 tail, not the shorter IPv4 change.
        self.assertEqual(session['longest_unconfirmed'], dict(
            family='ipv6', reason='after_last_observation', from_at=T0 + 450, to_at=T0 + 600, seconds=150))
        self.assertAccounted(session)

    def test_period_cut_and_missing_sessions(self):
        self.terms['sessions'].append(dict(session='sess-private-missing', start=T0, sticky_seconds=60))
        result = self.run_build(every(T0, T0 + 600, 20, V4A), since=T0 + 100)
        first, missing = result['sessions']
        self.assertEqual(first['families']['ipv4']['unconfirmed']['by_reason'], reasons(outside_period=(1, 100)))
        self.assertAccounted(first)
        # The whole promise of the second session lies before the period.
        self.assertEqual(missing['verdict'], 'no_observations')
        self.assertEqual(missing['longest_unconfirmed'], dict(
            family=None, reason='outside_period', from_at=T0, to_at=T0 + 60, seconds=60))
        result = self.run_build(every(T0, T0 + 600, 20, V4A) + [obs(T0 + 30, session='sess-private-missing')])
        self.assertEqual(result['sessions'][1]['longest_unconfirmed'], dict(
            family=None, reason='no_exit_observed', from_at=T0, to_at=T0 + 60, seconds=60))
        self.assertEqual(result['unconfirmed']['sessions_incomplete'], 1)

    def test_report_totals_skip_sessions_without_a_promise(self):
        self.terms['sessions'] = [dict(session=f'sess-private-{n}', start=T0, sticky_seconds=600) for n in (1, 2)]
        log = ([o for o in every(T0, T0 + 600, 20, V4A) if o['at'] != T0 + 300]
               + every(T0, T0 + 500, 20, V4B, session='sess-private-2')
               + [obs(T0, V4A, session='sess-private-free'), obs(T0 + 900, V4A, session='sess-private-free')])
        self.terms.pop('sticky_seconds')
        result = self.run_build(log)
        free = result['sessions'][2]
        self.assertEqual(free['verdict'], 'no_claim')
        self.assertIsNone(free['families']['ipv4']['confirmed_share'])
        # The 900 s gap of the session without a promise is not in the totals.
        self.assertEqual(result['unconfirmed'], dict(
            sessions_incomplete=2,
            intervals=dict(dict.fromkeys(audit.REASONS, 0), max_gap_exceeded=1, after_last_observation=1),
            longest=dict(session_index=2, family='ipv4', reason='after_last_observation',
                         from_at=T0 + 500, to_at=T0 + 600, seconds=100)))
        self.assertEqual(free['longest_unconfirmed']['seconds'], 900)
        provider = audit.share(result)
        self.assertEqual(provider['unconfirmed'], result['unconfirmed'])
        for text in (json.dumps(result), json.dumps(provider)):
            for secret in SECRETS:
                self.assertNotIn(secret, text)

    def test_equal_holes_pick_the_earliest(self):
        log = [obs(T0, V4A), obs(T0 + 100, V4A), obs(T0 + 120, V4A), obs(T0 + 220, V4A),
               *every(T0 + 240, T0 + 600, 20, V4A)]
        longest = self.run_build(log)['sessions'][0]['longest_unconfirmed']
        self.assertEqual((longest['from_at'], longest['seconds']), (T0, 100))


if __name__ == '__main__':
    unittest.main()
