"""Offline exit audit on synthetic logs with documentation addresses only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.proxies.providers import exit_audit as audit
from proxy_workbench.proxies.providers.audit import Invalid
from tests.support.offline_guard import offline_network


NOW = 1_700_000_000
T0 = NOW - 3600
V4A, V4B, V4C = '203.0.113.10', '203.0.113.11', '198.51.100.7'
V6A, V6B = '2001:db8::10', '2001:db8::11'
SECRETS = (V4A, V4B, V4C, V6A, V6B, '203.0.113', '2001:db8', 'sess-private', 'exit-private')


def obs(at, ip=None, session='sess-private-1', **extra):
    item = dict(at=at, **{k: v for k, v in extra.items() if v is not None})
    if session is not None:
        item['session'] = session
    if ip is not None:
        item['ip'] = ip
    return item


def every(start, stop, step, ip, **extra):
    return [obs(t, ip, **extra) for t in range(start, stop + 1, step)]


class ExitAudit(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.terms = dict(schema='exit-terms/1', max_gap_seconds=30, sticky_seconds=600,
                          sessions=[dict(session='sess-private-1', start=T0)])

    def run_build(self, observations, **kwargs):
        return audit.build(dict(schema='exit-log/1', observations=observations), self.terms, now=NOW, **kwargs)

    def session(self, observations, **kwargs):
        return self.run_build(observations, **kwargs)['sessions'][0]

    def test_full_coverage_without_change_is_held(self):
        row = self.session(every(T0, T0 + 600, 20, V4A))
        self.assertEqual(row['verdict'], 'held')
        self.assertEqual((row['covered_seconds'], row['coverage']), (600, 1.0))
        self.assertEqual(row['families']['ipv4']['longest_confirmed_hold_seconds'], 600)
        self.assertIsNone(row['first_change'])

    def test_missing_edges_gaps_and_unknown_points_are_not_confirmed(self):
        # First check 20 s after the start: the first 20 s stay unknown.
        row = self.session(every(T0 + 20, T0 + 600, 20, V4A))
        self.assertEqual((row['verdict'], row['covered_seconds']), ('not_contradicted', 580))
        gap = [o for o in every(T0, T0 + 600, 20, V4A) if not T0 + 200 < o['at'] < T0 + 300]
        row = self.session(gap)
        self.assertEqual((row['verdict'], row['gaps'], row['covered_seconds']), ('not_contradicted', 1, 500))
        self.assertEqual(row['families']['ipv4']['longest_confirmed_hold_seconds'], 300)
        failed = every(T0, T0 + 600, 20, V4A) + [obs(T0 + 110)]
        row = self.session(failed)
        self.assertEqual((row['verdict'], row['unknown_observations'], row['covered_seconds']),
                         ('not_contradicted', 1, 580))

    def test_change_before_promised_end_is_bounded_by_observations(self):
        log = every(T0, T0 + 240, 20, V4A) + every(T0 + 260, T0 + 600, 20, V4B)
        result = self.run_build(log)
        row = result['sessions'][0]
        self.assertEqual(row['verdict'], 'changed')
        self.assertEqual(row['first_change'], dict(from_at=T0 + 240, to_at=T0 + 260,
                                                   after_seconds_min=240, after_seconds_max=260))
        self.assertEqual(row['families']['ipv4']['distinct_exits'], 2)
        # A change across a long gap is still certain; its time is just wider.
        row = self.session([obs(T0, V4A), obs(T0 + 500, V4B)])
        self.assertEqual((row['verdict'], row['gaps'], row['covered_seconds']), ('changed', 0, 0))
        # A change observed exactly at the promised end is not a breach.
        row = self.session(every(T0, T0 + 580, 20, V4A) + [obs(T0 + 600, V4B)])
        self.assertEqual(row['verdict'], 'not_contradicted')
        self.assertEqual(row['families']['ipv4']['changes'], 1)
        # After the promised end the exit may change legitimately.
        row = self.session(every(T0, T0 + 600, 20, V4A) + [obs(T0 + 700, V4B)])
        self.assertEqual((row['verdict'], row['outside_window']), ('held', 1))

    def test_ipv4_ipv6_streams_are_compared_separately(self):
        log = every(T0, T0 + 600, 20, V4A) + every(T0 + 10, T0 + 590, 20, V6A)
        row = self.session(log)
        # The IPv6 stream misses both window edges, so the session is not fully confirmed.
        self.assertEqual(row['verdict'], 'not_contradicted')
        self.assertEqual(row['families']['ipv4']['changes'] + row['families']['ipv6']['changes'], 0)
        self.assertEqual(row['family_switches'], 60)
        log = every(T0, T0 + 600, 20, V4A) + every(T0, T0 + 600, 20, V6A)
        self.assertEqual(self.session(log)['verdict'], 'held')
        log = every(T0, T0 + 600, 20, V4A) + every(T0, T0 + 300, 20, V6A) + every(T0 + 320, T0 + 600, 20, V6B)
        self.assertEqual(self.session(log)['verdict'], 'changed')
        # An IPv4-mapped IPv6 text is the same IPv4 exit.
        mapped = [obs(t, V4A if t % 40 else '::ffff:' + V4A) for t in range(T0, T0 + 601, 20)]
        row = self.session(mapped)
        self.assertEqual((row['verdict'], list(row['families'])), ('held', ['ipv4']))

    def test_period_clipping_and_declared_sessions(self):
        log = every(T0, T0 + 600, 20, V4A) + [obs(T0 + 5, V4C, session='sess-private-extra')]
        self.terms['sessions'].append(dict(session='sess-private-missing', start=T0, sticky_seconds=60))
        result = self.run_build(log, since=T0 + 100)
        rows = result['sessions']
        self.assertEqual([r['session_index'] for r in rows], [1, 2])
        self.assertEqual((rows[0]['verdict'], rows[0]['clipped']), ('not_contradicted', True))
        self.assertEqual((rows[1]['verdict'], rows[1]['declared']), ('no_observations', True))
        self.assertEqual(result['observations']['in_period'], 26)
        result = self.run_build(log)
        extra = result['sessions'][2]
        self.assertEqual((extra['declared'], extra['start_source'], extra['start']),
                         (False, 'first_observation', T0 + 5))
        self.assertEqual(result['verdicts'], dict(held=1, changed=0, not_contradicted=1, no_observations=1,
                                                   no_claim=0))
        self.terms.pop('sticky_seconds')
        self.terms['sessions'] = [dict(session='sess-private-1', start=T0, sticky_seconds=600)]
        result = self.run_build(log)
        self.assertEqual([r['verdict'] for r in result['sessions']], ['held', 'no_claim'])
        self.assertEqual(result['coverage'], dict(promised_seconds=600, covered_seconds=600, ratio=1.0))

    def test_repetition_counts_assignments_not_sticky_repeats(self):
        self.terms.update(pool_size=1000, country='DE')
        rotating = [obs(T0 + i, ip, session=None, country=c) for i, (ip, c) in enumerate(
            [(V4A, 'DE'), (V4B, 'DE'), (V4A, 'DE'), (V4C, 'NL'), (V4A, 'FR'), (V6A, None)])]
        sticky = every(T0, T0 + 600, 20, V4B, country='DE') + [obs(T0 + 610, V4C)]
        result = self.run_build(rotating + sticky + [obs(T0 + 50, session=None)])
        rep, places = result['repetition'], result['countries']
        self.assertEqual((rep['assignments'], rep['unique_exits'], rep['repeated_assignments']), (8, 4, 4))
        self.assertEqual(rep['exits_by_assignments'], {'1': 1, '2': 2, '3-5': 1, '6-10': 0, '11+': 0})
        self.assertEqual(rep['families'], dict(ipv4=dict(assignments=7, unique_exits=3),
                                               ipv6=dict(assignments=1, unique_exits=1)))
        self.assertEqual(rep['top_exit_share'], 0.375)
        self.assertEqual(rep['pool']['claimed'], 1000)
        self.assertAlmostEqual(rep['pool']['expected_unique_if_uniform'], 7.97, places=2)
        self.assertFalse(rep['pool']['exceeds_claimed'])
        self.assertEqual(places['observations'], dict(DE=34, NL=1, FR=1))
        self.assertEqual((places['without_country'], places['exits_seen_in_several'], places['mismatched']),
                         (2, 1, 2))
        self.assertEqual(result['observations']['unknown'], 1)
        self.terms['pool_size'] = 2
        self.assertTrue(self.run_build(rotating)['repetition']['pool']['exceeds_claimed'])

    def test_opaque_ids_and_rejected_input(self):
        self.terms['sessions'] = []
        ids = [dict(at=T0 + i, exit_id=f'exit-private-{i % 2}', family='ipv6') for i in range(4)]
        self.assertEqual(self.run_build(ids)['repetition']['families'], dict(ipv6=dict(assignments=4, unique_exits=2)))
        bad = [
            [dict(at=T0, ip=V4A), dict(at=T0, exit_id='exit-private-1')],
            [dict(at=T0, exit_id='x', family='ipv4'), dict(at=T0 + 1, exit_id='x', family='ipv6')],
            [dict(at=T0, ip='not an address exit-private')],
            [dict(at=T0, ip=V4A, family='ipv4')],
            [dict(at=NOW + 1, ip=V4A)],
            [dict(at=float(T0), ip=V4A)],
            [dict(at=T0, ip=V4A, country='de')],
            [dict(at=T0, ip=V4A, extra=1)],
            [dict(at=T0, country='DE')],
        ]
        for observations in bad:
            with self.subTest(observations=observations), self.assertRaises(Invalid) as caught:
                self.run_build(observations)
            for secret in SECRETS:
                self.assertNotIn(secret, str(caught.exception))
        with self.assertRaises(Invalid):
            self.run_build([], since=T0, until=NOW + 1)
        self.terms['max_gap_seconds'] = 0
        with self.assertRaises(Invalid):
            self.run_build([])

    def test_cli_writes_new_files_without_addresses_or_labels(self):
        log = (every(T0, T0 + 240, 20, V4A) + every(T0 + 260, T0 + 600, 20, V4B)
               + [obs(T0 + 5, V6B, session='sess-private-2', country='DE'),
                  dict(at=T0 + 7, ip=V4C), dict(at=T0 + 8, ip='::ffff:' + V4C)])
        paths = {}
        for name, data in [('log', dict(schema='exit-log/1', observations=log)), ('terms', self.terms)]:
            paths[name] = self.home / f'{name}.json'
            paths[name].write_text(json.dumps(data), encoding='utf-8')
        output, shared = self.home / 'report.json', self.home / 'share.json'
        args = ['--log', str(paths['log']), '--terms', str(paths['terms']), '--until', str(T0 + 3000)]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(audit.main([*args, '--output', str(output), '--share', str(shared)]), 0)
        self.assertEqual((out.getvalue(), err.getvalue()), ('', ''))
        report = json.loads(output.read_text(encoding='utf-8'))
        provider = json.loads(shared.read_text(encoding='utf-8'))
        self.assertEqual(report['schema'], 'exit-audit/1')
        self.assertEqual(provider['schema'], 'exit-audit-share/1')
        self.assertEqual(provider['sessions_changed'], [dict(
            session_index=1, start=T0, promised_seconds=600, change_after_seconds_min=240,
            change_after_seconds_max=260, change_from_at=T0 + 240, change_to_at=T0 + 260)])
        self.assertNotIn('sessions', provider)
        # Two exits of session 1, one of session 2 and two sessionless checks;
        # the IPv4-mapped text is the same exit as the plain IPv4 one.
        self.assertEqual((report['repetition']['assignments'], report['repetition']['unique_exits']), (5, 4))
        for text in (output.read_text(encoding='utf-8'), shared.read_text(encoding='utf-8')):
            for secret in SECRETS:
                self.assertNotIn(secret, text)
        # Outputs are never overwritten; errors are fixed codes.
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(audit.main([*args, '--output', str(output)]), 2)
        self.assertEqual(json.loads(err.getvalue()), dict(error='invalid_destination'))
        paths['log'].write_text(json.dumps(dict(schema='exit-log/1', observations=[
            dict(at=T0, ip='203.0.113.999', session='sess-private-1')])), encoding='utf-8')
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.exit_audit', *args],
                              capture_output=True, text=True, timeout=60,
                              cwd=Path(__file__).resolve().parents[3])
        self.assertEqual((proc.returncode, proc.stdout), (2, ''))
        self.assertEqual(json.loads(proc.stderr), dict(error='invalid_exit'))
        for secret in SECRETS:
            self.assertNotIn(secret, proc.stderr)


if __name__ == '__main__':
    unittest.main()
