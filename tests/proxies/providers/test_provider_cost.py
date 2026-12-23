"""Offline tests for proxy_workbench.proxies.providers.cost CLI, Decimal math, validation, and privacy."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check, history
from proxy_workbench.proxies.providers import cost, report, trial
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network


NOW = 1_765_850_100
TRIAL_START = '2026-12-15T10:00:00Z'
TRIAL_END = '2026-12-15T10:15:00Z'
SECRET_NAMES = ('SecretVendorOne', 'SecretVendorTwo', 'SecretVendorThree', 'SecretVendorFour', 'SecretVendorFive')
SECRET_MARKERS = (
    'SecretVendor', 'secret.invalid', 'qa.invalid', 'owned.invalid',
    'private-note', 'synthetic-login', 'non-secret-marker', '192.0.2.1',
)
ROUTING_KEYS = ('recommended_provider', 'recommended', 'routing', 'route_to', 'best_provider', 'winner_advice')


def _make_export(
    specs,
    *,
    sample=10,
    state='completed',
    progress=None,
    rates=None,
    truncated_set=(),
):
    """Build a genuine provider-trial-export/1 JSON using provider_trial._anonymized_export."""
    providers = [SECRET_NAMES[i] for i in range(len(specs))]
    rows = []
    row_shares = []
    for idx, spec in enumerate(specs):
        name = providers[idx]
        passed = spec.get('passed', sample)
        proxy_err = spec.get('proxy', 0)
        site_err = spec.get('site', 0)
        net_err = spec.get('network', 0)
        other_err = spec.get('other', 0)
        traffic = spec.get('traffic_bytes', 1000)
        accesses = spec.get('accesses')

        picked = []
        statuses = (
            ['passed'] * passed
            + ['proxy_error'] * proxy_err
            + ['blocked'] * site_err
            + ['timeout'] * net_err
            + ['target_unavailable'] * other_err
        )
        obs = len(statuses)
        if accesses is None:
            accesses = obs
        bytes_each, rem = (traffic // obs, traffic % obs) if obs else (0, 0)
        for j, st in enumerate(statuses):
            ev_bytes = bytes_each + (1 if j < rem else 0)
            ev = history._event(NOW - 300 + j * 10, 'https://secret.invalid', 'a' * 24, st, 25.0, None, ev_bytes)
            acc_id = f'acc-{idx}-{j % max(accesses, 1)}'
            picked.append((ev, (0, acc_id), name in truncated_set and j == 0))

        cell = report._cell(picked, sample, None)
        for k in ('rate_usd_per_gb', 'cost_usd', 'cost_per_success_usd'):
            cell.pop(k, None)
        rows.append(dict(profile_id='a' * 24, provider=name, **cell))
        row_shares.append(report._largest_share(picked))

    rel = report.reliability(rows, [dict(r) for r in rows], row_shares, list(row_shares), providers, ['a' * 24])
    short = sum(1 for r in rows if r['insufficient'])
    results = dict(
        schema=trial.RESULT_SCHEMA,
        profile_id='a' * 24,
        storage='session',
        sample=sample,
        providers=providers,
        comparable=not short,
        insufficient_cells=short,
        rows=rows,
        reliability=rel,
    )
    if progress is None:
        total_obs = sum(r['observations'] for r in rows)
        progress = dict(checked=total_obs, total=sample * len(specs), skipped=0)
    rate_map = {}
    if rates:
        for i, val in rates.items():
            rate_map[providers[i]] = report._rate(val)
    return trial._anonymized_export(state, results, progress, rate_map)


def _bills_doc(trial_bytes, provider_count, entries, *, start=TRIAL_START, end=TRIAL_END):
    return dict(
        schema=cost.BILLS_SCHEMA,
        trial_export_sha256=hashlib.sha256(trial_bytes).hexdigest(),
        provider_count=provider_count,
        trial_period=dict(start=start, end=end),
        providers=entries,
    )


def _bill_entry(order, *, exclusive=True, start=TRIAL_START, end=TRIAL_END, billed_bytes=10_000, billed_usd='0.10',
                declared_rate=None):
    item = dict(
        alias=f'provider-{order}',
        order=order,
        exclusive_to_trial=exclusive,
        bill_period=dict(start=start, end=end),
        billed_bytes=billed_bytes,
        billed_usd=billed_usd,
    )
    if declared_rate is not None:
        item['declared_rate_usd_per_gb'] = declared_rate
    return item


class ProviderCostTest(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def _write_bytes(self, name, raw):
        path = self.tmp / name
        path.write_bytes(raw)
        return path

    def _write_json(self, name, payload):
        raw = (json.dumps(payload, separators=(',', ':')) + '\n').encode('utf-8')
        return self._write_bytes(name, raw), raw

    def _run_cli(self, argv):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cost.main(argv)
        return code, out.getvalue(), err.getvalue()

    def _assert_clean_output(self, text, extra_markers=()):
        lowered = text.lower()
        for marker in (*SECRET_MARKERS, *extra_markers):
            self.assertNotIn(marker, text)
        for key in ROUTING_KEYS:
            self.assertNotIn(f'"{key}"', lowered)

    def test_reference_comparison_reverses_declared_price_and_breaks_down_overhead(self):
        # provider-1: lower declared rate ($5/GB) and smaller observed body (4 MB),
        # but high actual bill ($0.12) due to overhead and billing variance.
        # provider-2: higher declared rate ($10/GB) and 5 MB body, actual bill $0.08, 10/20 passed.
        export = _make_export(
            [
                dict(passed=8, proxy=12, traffic_bytes=4_000_000),
                dict(passed=10, proxy=10, traffic_bytes=5_000_000),
            ],
            sample=20,
            rates={0: '5', 1: '10'},
        )
        t_path, t_raw = self._write_json('trial.json', export)
        bills = _bills_doc(t_raw, 2, [
            _bill_entry(1, billed_bytes=12_000_000, billed_usd='0.12', declared_rate='5'),
            _bill_entry(2, billed_bytes=6_000_000, billed_usd='0.08', declared_rate='10'),
        ])
        b_path, _ = self._write_json('bills.json', bills)
        out_path = self.tmp / 'out.json'
        html_path = self.tmp / 'out.html'

        rc, stdout, stderr = self._run_cli([
            '--trial', str(t_path),
            '--bills', str(b_path),
            '--output', str(out_path),
            '--html', str(html_path),
        ])
        self.assertEqual((rc, stdout, stderr), (0, '', ''))
        self.assertEqual(stat.S_IMODE(out_path.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)
        self.assertEqual(stat.S_IMODE(html_path.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)

        doc = json.loads(out_path.read_text('utf-8'))
        self.assertEqual(doc['schema'], 'provider-cost/1')
        self.assertEqual(doc['trial_export_sha256'], hashlib.sha256(t_raw).hexdigest())
        self.assertEqual(doc['ranking']['state'], 'ranked')
        self.assertFalse(doc['ranking']['ties_present'])

        # provider-2 wins on actual cost per success (0.008 vs 0.015), even though
        # provider-1 had lower declared body cost per success (0.0025 vs 0.005).
        self.assertEqual([r['alias'] for r in doc['ranking']['ordered']], ['provider-2', 'provider-1'])
        p1, p2 = doc['providers']
        self.assertEqual(p1['declared']['body_cost_usd'], '0.02')
        self.assertEqual(p1['declared']['body_cost_per_success_usd'], '0.0025')
        self.assertEqual(p1['actual']['cost_usd'], '0.12')
        self.assertEqual(p1['actual']['cost_per_success_usd'], '0.015')
        self.assertEqual(p1['actual']['effective_usd_per_billed_gb'], '10')
        self.assertEqual(p1['actual']['effective_usd_per_observed_gb'], '30')
        self.assertEqual(p1['overhead']['overhead_bytes'], 8_000_000)
        self.assertEqual(p1['overhead']['overhead_percent'], '200')
        self.assertEqual(p1['overhead']['billed_to_body_ratio'], '3')
        self.assertEqual(p1['overhead']['overhead_share_of_billed_percent'], '66.67')
        self.assertEqual(p1['overhead']['declared_billed_volume_cost_usd'], '0.06')
        self.assertEqual(p1['overhead']['traffic_overhead_cost_at_declared_rate_usd'], '0.04')
        self.assertEqual(p1['overhead']['billing_variance_vs_declared_rate_usd'], '0.06')
        self.assertEqual(p1['overhead']['actual_minus_declared_body_cost_usd'], '0.1')
        self.assertEqual(p1['overhead']['actual_minus_declared_per_success_usd'], '0.0125')
        self.assertEqual(p1['overhead']['effective_minus_declared_rate_usd_per_gb'], '5')
        # Exact additive identity: traffic_overhead_cost + billing_variance == actual - declared_body
        self.assertEqual(
            Decimal(p1['overhead']['traffic_overhead_cost_at_declared_rate_usd'])
            + Decimal(p1['overhead']['billing_variance_vs_declared_rate_usd']),
            Decimal(p1['overhead']['actual_minus_declared_body_cost_usd']),
        )

        self.assertEqual(p2['declared']['body_cost_per_success_usd'], '0.005')
        self.assertEqual(p2['actual']['cost_per_success_usd'], '0.008')
        self.assertEqual(doc['ranking']['ordered'][1]['delta_vs_lowest_per_success_usd'], '0.007')
        self.assertEqual(doc['ranking']['ordered'][1]['ratio_vs_lowest'], '1.875')
        self.assertEqual(doc['limits'][0], 'no_routing_recommendation')

        html_text = html_path.read_text('utf-8')
        self.assertIn("default-src 'none'", html_text)
        self.assertIn('не содержит рекомендаций по маршрутизации', html_text)
        self._assert_clean_output(out_path.read_text('utf-8'), extra_markers=(str(self.tmp),))
        self._assert_clean_output(html_text, extra_markers=(str(self.tmp),))

    def test_exact_rational_tie_and_near_tie_up_to_five_providers(self):
        # provider-1: 1.00 / 3 = 1/3
        # provider-2: 2.00 / 6 = 1/3 (exact rational tie)
        # provider-3: 0.333333 / 1 (strictly less than 1/3 -> rank 1, ties are rank 2)
        # provider-4: 0.50 / 1 = 0.5 (rank 4)
        # provider-5: 1.00 / 1 = 1.0 (rank 5)
        export = _make_export(
            [
                dict(passed=3, site=3, traffic_bytes=3000),
                dict(passed=6, traffic_bytes=6000),
                dict(passed=1, proxy=5, traffic_bytes=1000),
                dict(passed=1, proxy=5, traffic_bytes=1000),
                dict(passed=1, proxy=5, traffic_bytes=1000),
            ],
            sample=6,
        )
        t_path, t_raw = self._write_json('trial5.json', export)
        bills = _bills_doc(t_raw, 5, [
            _bill_entry(1, billed_bytes=4000, billed_usd='1.00', declared_rate='0'),
            _bill_entry(2, billed_bytes=8000, billed_usd='2.00'),
            _bill_entry(3, billed_bytes=1500, billed_usd='0.333333'),
            _bill_entry(4, billed_bytes=2000, billed_usd='0.50'),
            _bill_entry(5, billed_bytes=3000, billed_usd='1.00'),
        ])
        b_path, _ = self._write_json('bills5.json', bills)
        rc, stdout, stderr = self._run_cli(['--trial', str(t_path), '--bills', str(b_path)])
        self.assertEqual((rc, stderr), (0, ''))
        doc = json.loads(stdout)
        self.assertEqual(doc['ranking']['state'], 'ranked')
        self.assertTrue(doc['ranking']['ties_present'])
        self.assertEqual(
            [(r['alias'], r['rank'], r['tied']) for r in doc['ranking']['ordered']],
            [
                ('provider-3', 1, False),
                ('provider-1', 2, True),
                ('provider-2', 2, True),
                ('provider-4', 4, False),
                ('provider-5', 5, False),
            ],
        )
        self.assertIn('nonzero_bill_at_zero_declared_rate', doc['providers'][0]['cautions'])

    def test_real_trial_workflow_completed_and_stopped_exports_via_cli(self):
        desk = personal.PersonalDesk(self.tmp / 'desk', system_vault_factory=secrets.MemoryVault)
        self.addCleanup(desk.close)
        clock = [time.time()]
        desk.trial.clock = lambda: clock[0]
        desk.trial.monotonic = lambda: clock[0]

        for idx, name in enumerate(SECRET_NAMES[:2]):
            lines = [f'owned.invalid:{8600 + idx * 10 + j}:synthetic-login{idx}{j}:non-secret-marker'
                     for j in range(2)]
            ticket = desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
            desk.handle('import', dict(ticket=ticket, storage='session', provider=name, note='private-note'))
        pid = desk.handle('profile-save', dict(
            storage='session', name='trial-https', target='https://qa.invalid/ready',
            expected_status=200, interval_min=0, contains='OK',
        ))['profiles'][0]['id']

        replies = {
            8600: (200, b'OK' + b'a' * 198),
            8601: (200, b'OK' + b'b' * 198),
            8610: (200, b'OK' + b'c' * 298),
            8611: (200, b'NO' + b'd' * 298),
        }

        def client(endpoint, address, auth, config):
            def respond(request):
                code, body = replies[endpoint.port]
                return httpx.Response(code, content=body)
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        with patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'), \
             patch.object(personal_check, 'private_client', side_effect=client):
            pv = desk.trial.action(dict(
                action='preview', storage='session', providers=list(SECRET_NAMES[:2]), profile_id=pid, sample=2,
            ))
            st = desk.trial.action(dict(
                action='start', ticket=pv['ticket'], selection_digest=pv['selection_digest'], confirm=True,
            ))
            desk.worker.join(5)
            exported = desk.trial.action(dict(
                action='export',
                trial_id=st['trial_id'],
                rates={SECRET_NAMES[0]: '4', SECRET_NAMES[1]: '8'},
            ))['export']

        t_path, t_raw = self._write_json('real_completed.json', exported)
        bills = _bills_doc(t_raw, 2, [
            _bill_entry(1, billed_bytes=1200, billed_usd='0.01', declared_rate='4'),
            _bill_entry(2, billed_bytes=1500, billed_usd='0.02', declared_rate='8'),
        ])
        b_path, _ = self._write_json('real_bills.json', bills)
        rc, stdout, stderr = self._run_cli(['--trial', str(t_path), '--bills', str(b_path)])
        self.assertEqual((rc, stderr), (0, ''))
        doc = json.loads(stdout)
        self.assertEqual(doc['ranking']['state'], 'ranked')
        self.assertEqual([r['alias'] for r in doc['ranking']['ordered']], ['provider-1', 'provider-2'])
        self._assert_clean_output(stdout, extra_markers=(pid, st['trial_id']))

        # Now produce a genuine stopped/incomplete export from Trial and verify it blocks ranking.
        entered = threading.Event()
        release = threading.Event()

        async def slow_check(store, access, endpoint, config, limiter, rules):
            entered.set()
            while not release.is_set():
                await __import__('asyncio').sleep(0.005)
            return 'passed', 5.0, None, 'passed', 100, None

        clock[0] += 10
        with patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'), \
             patch.object(personal_check, 'check_one', slow_check):
            pv2 = desk.trial.action(dict(
                action='preview', storage='session', providers=list(SECRET_NAMES[:2]), profile_id=pid, sample=2,
            ))
            self.assertTrue(pv2['ready'])
            st2 = desk.trial.action(dict(action='start', ticket=pv2['ticket'], confirm=True))
            self.assertTrue(entered.wait(3))
            desk.trial.action(dict(action='stop', trial_id=st2['trial_id']))
            release.set()
            desk.worker.join(5)
            stopped_exp = desk.trial.action(dict(action='export', trial_id=st2['trial_id']))['export']

        s_path, s_raw = self._write_json('real_stopped.json', stopped_exp)
        s_bills = _bills_doc(s_raw, 2, [
            _bill_entry(1, billed_bytes=1200, billed_usd='0.01'),
            _bill_entry(2, billed_bytes=1200, billed_usd='0.01'),
        ])
        sb_path, _ = self._write_json('stopped_bills.json', s_bills)
        rc, stdout, stderr = self._run_cli(['--trial', str(s_path), '--bills', str(sb_path)])
        self.assertEqual((rc, stderr), (0, ''))
        stopped_doc = json.loads(stdout)
        self.assertEqual(stopped_doc['ranking']['state'], 'not_comparable')
        self.assertIn('trial_not_completed', stopped_doc['ranking']['reasons'])
        self.assertIn('trial_incomplete', stopped_doc['ranking']['reasons'])

    def test_exclusions_and_equal_condition_blockers(self):
        # 1) provider-3 has zero passed checks -> excluded, while provider-1 & provider-2 remain ranked
        export = _make_export(
            [
                dict(passed=4, traffic_bytes=400),
                dict(passed=4, traffic_bytes=400),
                dict(passed=0, proxy=4, traffic_bytes=400),
            ],
            sample=4,
        )
        t_path, t_raw = self._write_json('excl.json', export)
        bills = _bills_doc(t_raw, 3, [
            _bill_entry(1, billed_bytes=1000, billed_usd='0.04'),
            _bill_entry(2, billed_bytes=1000, billed_usd='0.08'),
            _bill_entry(3, billed_bytes=1000, billed_usd='0.02'),
        ])
        b_path, _ = self._write_json('excl_bills.json', bills)
        rc, stdout, _ = self._run_cli(['--trial', str(t_path), '--bills', str(b_path)])
        self.assertEqual(rc, 0)
        doc = json.loads(stdout)
        self.assertEqual(doc['ranking']['state'], 'ranked')
        self.assertEqual([r['alias'] for r in doc['ranking']['ordered']], ['provider-1', 'provider-2'])
        self.assertEqual(doc['providers'][2]['status'], 'excluded')
        self.assertIn('zero_passed', doc['providers'][2]['exclusion_reasons'])

        # 2) zero_observed_bytes, zero_billed_bytes, zero_billed_usd exclude providers
        export2 = _make_export(
            [
                dict(passed=4, traffic_bytes=0),
                dict(passed=4, traffic_bytes=400),
                dict(passed=4, traffic_bytes=400),
            ],
            sample=4,
        )
        t2_path, t2_raw = self._write_json('zeros.json', export2)
        bills2 = _bills_doc(t2_raw, 3, [
            _bill_entry(1, billed_bytes=100, billed_usd='0.01'),
            _bill_entry(2, billed_bytes=0, billed_usd='0.01'),
            _bill_entry(3, billed_bytes=1000, billed_usd='0'),
        ])
        b2_path, _ = self._write_json('zeros_bills.json', bills2)
        rc, stdout, _ = self._run_cli(['--trial', str(t2_path), '--bills', str(b2_path)])
        self.assertEqual(rc, 0)
        doc2 = json.loads(stdout)
        self.assertEqual(doc2['ranking']['state'], 'insufficient_eligible')
        self.assertIn('zero_observed_bytes', doc2['providers'][0]['exclusion_reasons'])
        self.assertIn('billed_below_observed_body_bytes', doc2['providers'][1]['contradiction_reasons'])
        self.assertIn('zero_billed_bytes', doc2['providers'][1]['exclusion_reasons'])
        self.assertIn('zero_billed_usd', doc2['providers'][2]['exclusion_reasons'])

        # 3) Unknown share differs (> 0.2) + reliability pair not_comparable -> not_comparable
        export3 = _make_export(
            [
                dict(passed=4, network=6, traffic_bytes=1000),  # unknown share = 0.6
                dict(passed=10, traffic_bytes=1000),            # unknown share = 0.0
            ],
            sample=10,
        )
        t3_path, t3_raw = self._write_json('unk.json', export3)
        bills3 = _bills_doc(t3_raw, 2, [
            _bill_entry(1, billed_bytes=2000, billed_usd='0.04'),
            _bill_entry(2, billed_bytes=2000, billed_usd='0.05'),
        ])
        b3_path, _ = self._write_json('unk_bills.json', bills3)
        rc, stdout, _ = self._run_cli(['--trial', str(t3_path), '--bills', str(b3_path)])
        self.assertEqual(rc, 0)
        doc3 = json.loads(stdout)
        self.assertEqual(doc3['ranking']['state'], 'not_comparable')
        self.assertIn('unknown_share_differs', doc3['ranking']['reasons'])
        self.assertIn('reliability_not_comparable', doc3['ranking']['reasons'])

        # 4) Unequal access counts (pooled logins) -> not_comparable
        export4 = _make_export(
            [
                dict(passed=4, traffic_bytes=1000, accesses=2),
                dict(passed=4, traffic_bytes=1000, accesses=4),
            ],
            sample=4,
        )
        t4_path, t4_raw = self._write_json('acc.json', export4)
        bills4 = _bills_doc(t4_raw, 2, [
            _bill_entry(1, billed_bytes=2000, billed_usd='0.04'),
            _bill_entry(2, billed_bytes=2000, billed_usd='0.05'),
        ])
        b4_path, _ = self._write_json('acc_bills.json', bills4)
        rc, stdout, _ = self._run_cli(['--trial', str(t4_path), '--bills', str(b4_path)])
        self.assertEqual(rc, 0)
        doc4 = json.loads(stdout)
        self.assertEqual(doc4['ranking']['state'], 'not_comparable')
        self.assertIn('unequal_access_counts', doc4['ranking']['reasons'])

    def test_uncertain_and_contradictory_bills_never_rank(self):
        export = _make_export(
            [
                dict(passed=5, traffic_bytes=1000),
                dict(passed=5, traffic_bytes=1000),
                dict(passed=5, traffic_bytes=1000),
                dict(passed=5, traffic_bytes=1000),
                dict(passed=5, traffic_bytes=1000),
            ],
            sample=5,
            rates={3: '5'},
        )
        t_path, t_raw = self._write_json('uncert.json', export)
        # provider-1: non-exclusive bill -> uncertain
        # provider-2: period mismatch (1s gap) -> uncertain
        # provider-3: disjoint period -> uncertain
        # provider-4: declared rate mismatch + billed_bytes < observed -> contradictory
        # provider-5: missing from bills -> uncertain
        bills = _bills_doc(t_raw, 5, [
            _bill_entry(1, exclusive=False, billed_bytes=2000, billed_usd='0.10'),
            _bill_entry(2, start='2026-12-15T10:00:01Z', billed_bytes=2000, billed_usd='0.10'),
            _bill_entry(3, start='2026-12-15T10:15:00Z', end='2026-12-15T10:30:00Z',
                        billed_bytes=2000, billed_usd='0.10'),
            _bill_entry(4, billed_bytes=999, billed_usd='0.10', declared_rate='6'),
        ])
        b_path, _ = self._write_json('uncert_bills.json', bills)
        rc, stdout, stderr = self._run_cli(['--trial', str(t_path), '--bills', str(b_path)])
        self.assertEqual((rc, stderr), (0, ''))
        doc = json.loads(stdout)
        self.assertEqual(doc['ranking']['state'], 'insufficient_eligible')
        p1, p2, p3, p4, p5 = doc['providers']
        self.assertEqual(p1['status'], 'uncertain')
        self.assertIn('bill_not_exclusive', p1['uncertainty_reasons'])
        self.assertIsNone(p1['actual']['cost_usd'])
        self.assertIsNone(p1['overhead']['overhead_bytes'])

        self.assertEqual(p2['status'], 'uncertain')
        self.assertIn('period_mismatch', p2['uncertainty_reasons'])
        self.assertEqual(p2['bill']['gap_seconds'], 1)

        self.assertEqual(p3['status'], 'uncertain')
        self.assertIn('period_disjoint', p3['uncertainty_reasons'])

        self.assertEqual(p4['status'], 'contradictory')
        self.assertIn('declared_rate_mismatch', p4['contradiction_reasons'])
        self.assertIn('billed_below_observed_body_bytes', p4['contradiction_reasons'])
        self.assertIsNone(p4['actual']['cost_usd'])

        self.assertEqual(p5['status'], 'uncertain')
        self.assertIn('missing_bill', p5['uncertainty_reasons'])
        self.assertFalse(p5['bill']['present'])

    def test_rejects_tampered_and_invalid_exports(self):
        base = _make_export([dict(passed=2, traffic_bytes=200), dict(passed=2, traffic_bytes=200)],
                            sample=2, rates={0: '4'})

        def run_bad_trial(mutator, expected_code=None):
            bad = deepcopy(base)
            mutator(bad)
            tp, tr = self._write_json('bad_trial.json', bad)
            bp, _ = self._write_json('bad_trial_bills.json', _bills_doc(tr, bad.get('provider_count', 2), [
                _bill_entry(1, billed_bytes=500, billed_usd='0.10'),
                _bill_entry(2, billed_bytes=500, billed_usd='0.10'),
            ]))
            rc, _, stderr = self._run_cli(['--trial', str(tp), '--bills', str(bp)])
            self.assertEqual(rc, 2)
            err = json.loads(stderr)
            if expected_code:
                self.assertEqual(err['error'], expected_code)
            for m in (*SECRET_MARKERS, str(self.tmp)):
                self.assertNotIn(m, stderr)
            tp.unlink()
            bp.unlink()

        run_bad_trial(lambda d: d.update(schema='wrong/1'), 'invalid_trial')
        run_bad_trial(lambda d: d.update(cost_basis='gateway_bytes'), 'invalid_trial')
        run_bad_trial(lambda d: d['providers'].__setitem__(0, dict(d['providers'][0], alias='SecretVendorOne')),
                      'invalid_trial')
        run_bad_trial(lambda d: d['providers'][0].update(extra_secret='leak'), 'invalid_trial')
        run_bad_trial(lambda d: d['providers'][0].update(passed=99), 'invalid_trial_counts')
        run_bad_trial(lambda d: d.update(incomplete=True), 'invalid_trial_counts')
        run_bad_trial(lambda d: d.update(has_rates=False), 'invalid_trial_counts')
        run_bad_trial(lambda d: d['providers'][0].update(cost_usd=99.0), 'invalid_trial_cost')
        run_bad_trial(lambda d: d['reliability'].update(confidence=0.9), 'invalid_trial_reliability')

        # Duplicate JSON key & NaN
        dup_path = self._write_bytes('dup.json', b'{"schema":"provider-trial-export/1","schema":"x"}')
        bp, _ = self._write_json('dup_b.json', _bills_doc(dup_path.read_bytes(), 2, [_bill_entry(1)]))
        rc, _, stderr = self._run_cli(['--trial', str(dup_path), '--bills', str(bp)])
        self.assertEqual((rc, json.loads(stderr)['error']), (2, 'duplicate_field'))

        nan_path = self._write_bytes('nan.json', b'{"a": NaN}')
        rc, _, stderr = self._run_cli(['--trial', str(nan_path), '--bills', str(bp)])
        self.assertEqual((rc, json.loads(stderr)['error']), (2, 'invalid_number'))

    def test_rejects_invalid_bills_sha_mismatch_and_unsafe_paths(self):
        base = _make_export([dict(passed=2, traffic_bytes=200), dict(passed=2, traffic_bytes=200)], sample=2)
        t_path, t_raw = self._write_json('good_t.json', base)

        def run_bad_bills(doc, expected_code):
            bp, _ = self._write_json('bad_b.json', doc)
            rc, _, stderr = self._run_cli(['--trial', str(t_path), '--bills', str(bp)])
            self.assertEqual(rc, 2)
            self.assertEqual(json.loads(stderr)['error'], expected_code)
            bp.unlink()

        # SHA-256 mismatch
        wrong_sha = _bills_doc(t_raw + b' ', 2, [_bill_entry(1), _bill_entry(2)])
        run_bad_bills(wrong_sha, 'report_sha256_mismatch')

        # Bad SHA format
        bad_sha = _bills_doc(t_raw, 2, [_bill_entry(1)])
        bad_sha['trial_export_sha256'] = 'not-a-sha'
        run_bad_bills(bad_sha, 'invalid_bills_sha256')

        # Provider count mismatch
        run_bad_bills(_bills_doc(t_raw, 3, [_bill_entry(1)]), 'provider_count_mismatch')

        # Extra secret key in bill entry
        extra = _bill_entry(1)
        extra['raw_name'] = 'SecretVendorOne'
        run_bad_bills(_bills_doc(t_raw, 2, [extra]), 'invalid_bill_entry')

        # Duplicate order/alias
        run_bad_bills(_bills_doc(t_raw, 2, [_bill_entry(1), _bill_entry(1)]), 'duplicate_bill_provider')

        # Bad identity
        bad_id = _bill_entry(1)
        bad_id['alias'] = 'provider-2'
        run_bad_bills(_bills_doc(t_raw, 2, [bad_id]), 'invalid_bill_identity')

        # Float / bool / negative money, invalid exclusivity, invalid period
        run_bad_bills(_bills_doc(t_raw, 2, [_bill_entry(1, billed_usd=0.10)]), 'invalid_bill_usd')
        run_bad_bills(_bills_doc(t_raw, 2, [_bill_entry(1, billed_usd=True)]), 'invalid_bill_usd')
        run_bad_bills(_bills_doc(t_raw, 2, [_bill_entry(1, billed_usd='-1.00')]), 'invalid_bill_usd')
        run_bad_bills(_bills_doc(t_raw, 2, [_bill_entry(1, exclusive='yes')]), 'invalid_bill_exclusivity')
        run_bad_bills(_bills_doc(t_raw, 2, [_bill_entry(1, billed_bytes=True)]), 'invalid_bill_bytes')
        run_bad_bills(_bills_doc(t_raw, 2, [_bill_entry(1, start=TRIAL_END, end=TRIAL_START)]), 'invalid_bill_period')
        run_bad_bills(_bills_doc(t_raw, 2, [_bill_entry(1, declared_rate=1.25)]), 'invalid_declared_rate')

        # Symlink, URL, UNC, oversize, existing output, duplicate output paths
        good_b, _ = self._write_json('good_b.json', _bills_doc(t_raw, 2, [_bill_entry(1), _bill_entry(2)]))
        sym = self.tmp / 'link.json'
        sym.symlink_to(t_path)
        for bad_arg in (str(sym), 'https://example.invalid/t.json', '//server/share/t.json'):
            rc, _, stderr = self._run_cli(['--trial', bad_arg, '--bills', str(good_b)])
            self.assertEqual((rc, json.loads(stderr)['error']), (2, 'local_file_required'))

        big = self._write_bytes('big.json', b'{' + b' ' * (cost.TRIAL_LIMIT + 5) + b'}')
        rc, _, stderr = self._run_cli(['--trial', str(big), '--bills', str(good_b)])
        self.assertEqual((rc, json.loads(stderr)['error']), (2, 'input_too_large'))

        existing = self._write_bytes('exists.json', b'keep')
        rc, _, stderr = self._run_cli(['--trial', str(t_path), '--bills', str(good_b), '--output', str(existing)])
        self.assertEqual((rc, json.loads(stderr)['error']), (2, 'invalid_destination'))
        self.assertEqual(existing.read_bytes(), b'keep')

        same_out = self.tmp / 'same.out'
        rc, _, stderr = self._run_cli([
            '--trial', str(t_path), '--bills', str(good_b),
            '--output', str(same_out), '--html', str(same_out),
        ])
        self.assertEqual((rc, json.loads(stderr)['error']), (2, 'invalid_destination'))
        self.assertFalse(same_out.exists())

    def test_parser_signature_and_help(self):
        parser = cost._parser()
        flags = {opt for action in parser._actions for opt in action.option_strings}
        self.assertTrue({'--trial', '--bills', '--output', '--html'} <= flags)
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            cost.main(['--help'])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn('--trial', out.getvalue())

        rc, _, stderr = self._run_cli(['--unknown-flag'])
        self.assertEqual((rc, json.loads(stderr)['error']), (2, 'invalid_arguments'))


if __name__ == '__main__':
    unittest.main()
