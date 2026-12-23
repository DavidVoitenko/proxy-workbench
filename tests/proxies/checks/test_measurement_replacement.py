"""Fresh evidence is mandatory and old records remain available until replacement."""
import asyncio
import json
import socket
import time
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, resume, tracked_job


class ReplacementTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))

    def test_explicit_measurement_identity_and_saved_history_win_over_payload_fields(self):
        previous = dict(endpoint_id='old', job_id='old-job', observation_id='old-observation',
                        network_id='old-network', tags=['mine'], samples=[{'ok': False}],
                        history=dict(checks=8, passes=6, first_checked=100, last_ok=200))
        measure = core.Measurement('current', checked_at=250, network_id='office', job_id='new',
                                   verdict=dict(endpoint_id='incorrect', job_id='other', profile_id='incorrect',
                                                access_revision=89, min_target_reliability=1, checked_at=1,
                                                history={'checks': 0, 'passes': 0}))
        actual = core.apply_measurement(previous, measure, core.Policy(max_age_seconds=600),
                                        access=core.Access('public', 1), profile=('profile', 2))
        self.assertEqual((actual['endpoint_id'], actual['job_id'], actual['network_id'],
                          actual['profile_id'], actual['access_revision']), ('current', 'new', 'office', 'profile', 1))
        self.assertEqual(actual['history'], dict(checks=9, passes=7, first_checked=100, last_ok=250))
        self.assertEqual((actual['checked_at'], actual['valid_until']), (250, 850))
        self.assertEqual(actual['tags'], ['mine'])
        self.assertNotIn('samples', actual)
        self.assertNotIn('observation_id', actual)
        self.assertEqual(previous['samples'], [{'ok': False}])
        self.assertEqual(previous['history']['checks'], 8)

    def test_invalid_fractions_and_explicit_errors_never_pass(self):
        for value in (True, False, None, 'NaN', 'Infinity', -1, 1.01, 10**400):
            with self.subTest(value=value):
                row = dict(min_target_reliability=value, checked_at=900, valid_until=1500,
                           proxy='http://192.0.2.1:8080', endpoint_id='ep')
                self.assertFalse(p.result_allowed(row, 0))
                self.assertFalse(p._worked(row))
                self.assertFalse(core.Measurement('ep', checked_at=900, verdict=row).succeeded)
                self.assertFalse(core.admit(row, core.Scope('group', 'p', 1), core.Access('public', 1),
                                            core.Policy(allow_missing_identity=True), 1000).admitted)
        for key in ('error', 'error_code'):
            row = dict(min_target_reliability=1, **{key: 'UNREACHABLE'})
            self.assertFalse(p.result_allowed(row, 0))
            self.assertFalse(p._worked(row))
            self.assertFalse(core.Measurement('ep', checked_at=900, verdict=row, ok=True).succeeded)

    def test_strict_check_requires_a_current_clean_verdict(self):
        for status in (None, {}, {'status': 'unknown'}, {'status': 'unexpected'}, 'clean'):
            with self.subTest(status=status):
                row = dict(min_target_reliability=1, reputation=status)
                self.assertFalse(p.result_allowed(row, 1, strict=True))
        clean = dict(min_target_reliability=1, reputation={'status': 'clean'})
        self.assertTrue(p.result_allowed(clean, 1, strict=True))

    def test_bad_screen_cannot_reuse_clean_or_spend_a_target_request_in_strict_mode(self):
        with database(1) as (conn, proxies):
            conn.execute("UPDATE results SET payload=json_set(payload,'$.reputation',json_object('status','clean'))")
            state = {}
            probe = AsyncMock()
            asyncio.run(p.scan(conn, dict(CONFIG, reputation={'strict': True}), profile_id=PROFILE,
                               probe=probe, screen=AsyncMock(return_value=None), recheck=True,
                               workers=1, rate=0, progress=False, run_state=state))
            probe.assert_not_awaited()
            self.assertEqual((state['passed'], state['checked'], state['requests']), (0, 1, 0))
            row = json.loads(conn.execute('SELECT payload FROM results').fetchone()[0])
            self.assertEqual(row['reputation']['status'], 'unknown')
            self.assertEqual(row['reputation']['error'], 'SCREEN_ERROR')

    def test_bad_probe_cannot_count_as_success_or_erase_a_prior_row(self):
        for changes in (dict(checked_at=None), dict(checked_at=True), dict(checked_at=float('nan')),
                        dict(checked_at=0), dict(proxy='http://wrong.invalid:8080'),
                        dict(min_target_reliability=1.5), dict(min_target_reliability=None)):
            with self.subTest(changes=changes), database(1) as (conn, proxies):
                original = conn.execute('SELECT payload FROM results').fetchone()[0]
                job = tracked_job(conn, proxies)
                state = {}
                response = dict(proxy=proxies[0], checked_at=time.time(), requests=1, successes=1,
                                min_target_reliability=1, samples=[{'ok': True}])
                response.update(changes)
                asyncio.run(p.scan(conn, CONFIG, profile_id=PROFILE, probe=AsyncMock(return_value=response),
                                   workers=1, progress=False, rate=0, run_state=state, recheck=True, want=1, **job))
                self.assertEqual((state['checked'], state['passed'], state['pending'], state['found']), (0, 0, 1, 0))
                self.assertEqual((state['state'], state['stop_reason'], state['incomplete_probes']),
                                 ('partial', 'E_STATE_NO_OBSERVATION', 1))
                self.assertEqual(conn.execute('SELECT payload FROM results').fetchone()[0], original)
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 0)
                self.assertEqual(job['job_store'].item(job['job_id'], db.endpoint_id(proxies[0])).state, 'pending')

    def test_recheck_does_not_decode_old_attempts_even_for_replaced_rows(self):
        with database(75) as (conn, proxies):
            expanded = []
            decode = json.loads
            def observe(raw, *args, **kwargs):
                row = decode(raw, *args, **kwargs)
                if isinstance(row, dict) and len(row.get('samples', ())) == 24:
                    expanded.append(row['proxy'])
                return row

            with patch.object(p.json, 'loads', observe):
                calls, state = resume(conn, recheck=True)
            self.assertEqual(expanded, [])
            self.assertEqual((len(calls), state['passed']), (75, 75))
            for raw, in conn.execute('SELECT payload FROM results'):
                row = decode(raw)
                self.assertEqual((len(row['samples']), row['history']['checks']), (1, 8))
