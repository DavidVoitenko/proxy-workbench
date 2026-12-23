"""One shared provider balance over several verified System counter intervals."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import json
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.providers import invoice as provider_invoice, ledger as provider_ledger
from proxy_workbench.base import secrets
from tests.proxies.providers import test_budgets245 as fixture, test_provider_invoice160 as saved


AT = fixture.END + 120
RESET = AT + 100
MAX = 2**53 - 1


class BalanceForecast(unittest.TestCase):
    write = saved.SavedCounters.write

    def setUp(self):
        saved.SavedCounters.setUp(self)
        self.third = self.home / 'private-third.csv'
        self.files = [self.first, self.last, self.third]
        fixture.session(self.conn, self.logins[0], fixture.END, fixture.END + 5, 20, 'system')
        fixture.session(self.conn, self.logins[1], fixture.END + 10, AT, 30, 'system')
        self.snapshot(self.third, AT, 247, 553)

    def snapshot(self, path, at, a, b):
        self.write(path, [[code, str(at), 'B', str(n)] for code, n in zip(self.ids, (a, b))])

    def run_cli(self, remaining=60, reset=RESET, *, files=None, flags=None, process=False, error=None):
        args = ['readings', '--data-dir', str(self.home), '--provider', saved.LABEL]
        for path in files or self.files:
            args.extend(['--snapshot', str(path)])
        args.extend(flags if flags is not None else ['--remaining-bytes', str(remaining), '--reset-at', str(reset)])
        if process:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'provider-invoice', *args],
                                  text=True, capture_output=True, timeout=30)
            output, stderr, status = proc.stdout, proc.stderr, proc.returncode
        else:
            out, err = io.StringIO(), io.StringIO()
            with (redirect_stdout(out), redirect_stderr(err),
                  patch.object(self.vault, 'get', side_effect=AssertionError),
                  patch.object(secrets, '_import_keyring', side_effect=AssertionError)):
                status = provider_invoice.main(args)
            output, stderr = out.getvalue(), err.getvalue()
        self.assertEqual(stderr, '')
        for token in (*self.ids, saved.LABEL, str(self.home), 'private-', 'one.invalid', 'acc_', 'sec_', 'hidden'):
            self.assertNotIn(token, output)
        self.assertEqual(status, 2 if error else 0, output)
        result = json.loads(output)
        self.assertEqual(result.get('error'), error)
        if error:
            self.assertLessEqual(result.keys(), {'error', 'period', 'snapshot', 'warning'})
        return result

    def test_public_cli_weighted_forecast_and_opposite_differences(self):
        def files():
            return {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.home.iterdir()}

        before = files()
        stamp = datetime.fromtimestamp(RESET, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        result = self.run_cli(reset=stamp, process=True)
        self.assertEqual(self.run_cli(), result)
        self.assertEqual(result['schema'], 'provider-readings-forecast/1')
        self.assertEqual((result['start'], result['as_of'], result['reset_at'], result['remaining_bytes']),
                         (fixture.START, AT, RESET, 60))
        self.assertEqual((result['invoice'], result['payment_status'], result['billing_period_verified']),
                         (False, 'unknown', False))
        self.assertEqual(result['warnings'], ['billing_period_unverified', 'balance_user_supplied',
                                              'provider_gateway_difference'])
        self.assertEqual(result['totals'], dict(provider_change_bytes=200, gateway_bytes=200, failed_bytes=12,
                                               sessions=4, provider_minus_gateway_bytes=0,
                                               absolute_period_differences_bytes=14,
                                               absolute_login_differences_bytes=54))
        # The average is 200/180 B/s. Averaging the two rates instead would give 149 bytes.
        self.assertEqual(result['average'], dict(state='at_risk', projected_bytes=112, remaining_at_reset_bytes=0,
                                                excess_bytes=52, exhaust_at=AT + 54))
        self.assertEqual(result['slowest'], dict(period=2, state='within_limit', projected_bytes=36,
                                                remaining_at_reset_bytes=24, excess_bytes=0, exhaust_at=None))
        self.assertEqual(result['fastest'], dict(period=1, state='at_risk', projected_bytes=262,
                                                remaining_at_reset_bytes=0, excess_bytes=202, exhaust_at=AT + 23))
        original = self.run_cli(flags=[])
        self.assertEqual(original['schema'], 'provider-readings-series/1')
        for period in result['periods']:
            self.assertEqual(period['totals'].pop('absolute_difference_bytes'), 7)
            self.assertEqual(period['totals'].pop('absolute_login_differences_bytes'), 27)
        self.assertEqual(result['periods'], original['periods'])
        self.assertEqual(files(), before)

    def test_shortest_period_has_smallest_change_but_fastest_rate(self):
        fourth = self.home / 'private-fourth.csv'
        self.snapshot(fourth, AT + 5, 257, 563)
        fixture.session(self.conn, self.logins[0], AT, AT + 2, 10, 'system')
        fixture.session(self.conn, self.logins[1], AT + 2, AT + 5, 10, 'system')
        result = self.run_cli(files=[*self.files, fourth], reset=AT + 105)
        self.assertEqual(result['fastest']['period'], 3)
        self.assertEqual(result['slowest']['period'], 2)
        self.assertEqual(result['fastest']['exhaust_at'], AT + 20)
        self.assertEqual(result['average']['projected_bytes'], 119)
        self.assertEqual(result['totals']['sessions'], 6)
        self.assertEqual(result['totals']['absolute_period_differences_bytes'], 14)

    def test_reset_boundary_zero_balance_and_no_provider_change(self):
        for remaining, seconds, state, hit in ((60, 54, 'within_limit', None), (60, 55, 'at_risk', AT + 54),
                                               (0, 100, 'exhausted', None), (MAX, 100, 'within_limit', None)):
            result = self.run_cli(remaining, AT + seconds)['average']
            self.assertEqual((result['state'], result['exhaust_at']), (state, hit))
        self.snapshot(self.third, AT, 217, 540)
        self.assertEqual(self.run_cli()['slowest']['projected_bytes'], 0)
        self.snapshot(self.last, fixture.END, 100, 500)
        self.snapshot(self.third, AT, 100, 500)
        result = self.run_cli()
        self.assertIn('no_provider_change', result['warnings'])
        for key in ('average', 'slowest', 'fastest'):
            self.assertIsNone(result[key]['exhaust_at'])
            self.assertEqual(result[key]['projected_bytes'], 0)

    def test_reject_incomplete_or_changed_group_even_in_last_period(self):
        original = sqlite3.connect(':memory:')
        self.addCleanup(original.close)
        self.conn.backup(original)
        for sql, error in (
                ('UPDATE private_gateway_usage SET verified=0 WHERE seq=4', 'unverified_session'),
                ('UPDATE private_gateway_usage SET ended=NULL WHERE seq=4', 'history_gap'),
                ('UPDATE private_gateway_usage SET ended=ended+1 WHERE seq=4', 'session_overlap'),
                ('UPDATE private_gateway_session_account SET revision=2 WHERE seq=4', 'login_changed'),
                ('DELETE FROM private_gateway_session_account WHERE seq=1', 'unassigned'),
                ('DELETE FROM private_gateway_usage WHERE seq=4', 'history_gap')):
            with self.subTest(sql=sql):
                self.conn.execute(sql)
                try:
                    result = self.run_cli(error=error)
                    self.assertEqual(result['warning'], 'incomplete_series')
                finally:
                    original.backup(self.conn)
        fixture.session(self.conn, self.logins[0], AT - 1, None, 0, 'system')
        self.assertEqual(self.run_cli(error='unfinished_session')['period'], 2)
        original.backup(self.conn)
        with patch.object(provider_ledger, '_source', side_effect=[('manual', None), ('decodo', 'a' * 32)]):
            self.run_cli(error='mixed_sources')
        self.snapshot(self.third, AT, 800, 539)
        self.assertEqual(self.run_cli(process=True, error='counter_reset'),
                         dict(error='counter_reset', warning='incomplete_series', period=2))
        self.write(self.third, [[code, str(AT), 'B', '700'] for code in (self.ids[0], 'b' * 32)])
        self.assertEqual(self.run_cli(error='counter_mapping')['period'], 2)

    def test_exact_large_rates_aggregate_and_projected_overflows(self):
        self.snapshot(self.first, fixture.START, 0, 0)
        self.snapshot(self.last, fixture.END, MAX - 1, 0)
        self.snapshot(self.third, AT, MAX - 1, 1)
        result = self.run_cli(MAX, AT + 60)
        self.assertEqual(result['average']['projected_bytes'], (MAX + 2) // 3)
        self.assertEqual(result['fastest']['projected_bytes'], MAX - 1)
        self.run_cli(MAX, AT + 61, error='invalid_number')
        self.snapshot(self.third, AT, MAX - 1, 2)
        self.run_cli(MAX, AT + 1, error='invalid_number')
        # Net and both usage totals still fit, but the login magnitudes do not.
        self.snapshot(self.last, fixture.END, 0, 0)
        self.snapshot(self.third, AT, MAX, 0)
        self.run_cli(MAX, AT + 1, error='invalid_number')

    def test_flags_are_a_pair_and_bound_to_last_snapshot(self):
        self.run_cli(files=self.files[:2], error='invalid_arguments')
        for flags in (['--remaining-bytes', '1'], ['--reset-at', str(RESET)],
                      ['--remaining-bytes', '1', '--reset-at', str(RESET), '--reset-at', str(RESET)],
                      ['--remaining-bytes', '1', '--reset-at', str(RESET), '--remaining-bytes', '2']):
            self.run_cli(flags=flags, error='invalid_arguments')
        for n in ('-1', '1.0', '1e4', '+1', 'hidden', str(MAX + 1)):
            self.run_cli(n, error='invalid_number')
        for t in (AT, AT - 1, AT + 366 * 86400 + 1, 'hidden', '2025-08-12T12:00:00'):
            self.run_cli(reset=t, error='invalid_time')
