"""Offline comparison of two provider-audit/1 results built by the real audit code."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import Decimal
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.providers import audit_compare as cmp, audit, report as provider_report
from proxy_workbench.proxies.own import history
from tests.support.offline_guard import offline_network


NOW = 1_700_000_000
LATER = NOW + history.WEEK
A, B = 'Alpha secret', 'Beta'
P, Q = 'a' * 24, 'b' * 24
SECRETS = (A, 'Beta', 'secret.invalid', P, Q, 'https://')


def saved_report(now, events, *, profiles=(P, Q), size=6):
    by_key = {}
    for key, provider, status, at, profile in events:
        event = history._event(at, 'https://secret.invalid', profile, status, 15, None, 271)
        by_key.setdefault((key, provider), []).append(event)
    rows = [(key, None, provider, None, None, None, None, group) for (key, provider), group in by_key.items()]
    with patch.object(history, '_rows', return_value=rows):
        return provider_report.build([object()], dict(providers=[A, B], profiles=list(profiles), sample=size),
                                     now=now)


def usage(start, end, *, billed, failed=None, usd=None, rate=None):
    value = dict(start=start, end=end, uploaded_bytes=400_000_000, downloaded_bytes=600_000_000, billed_bytes=billed)
    for key, item in (('failed_bytes', failed), ('billed_usd', usd), ('rate_usd_per_gb', rate)):
        if item is not None:
            value[key] = item
    return value


class Compare(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.before_events = [('k1', A, 'passed', NOW - 500, P), ('k2', A, 'passed', NOW - 400, Q),
                              ('k3', A, 'auth_failed', NOW - 300, P), ('k4', A, 'dns_error', NOW - 200, Q)]
        self.after_events = [('k1', A, 'passed', LATER - 500, P), ('k2', A, 'passed', LATER - 400, Q),
                             ('k3', A, 'passed', LATER - 300, P), ('k4', A, 'blocked', LATER - 200, Q)]
        self.bought = NOW - 1000
        self.before_spec = dict(provider=A, ordered=4, purchased_at=self.bought, exclusive_batch=True,
                                renewal_at=LATER + 100,
                                usage=usage(self.bought, NOW, billed=1_200_000_000, failed=100_000_000,
                                            usd='3.00', rate='2.50'),
                                forecast=dict(days=30, sample_runs=2, sample_bytes=10**9, runs=8, per_gb='2.25',
                                              per_ip='0.5'))
        self.after_spec = dict(deepcopy(self.before_spec),
                               usage=usage(NOW, NOW + 1000, billed=1_100_000_000, failed=0, usd='2.75',
                                           rate='2.50'))
        self.after_spec['forecast'].update(sample_bytes=12 * 10**8, per_gb='2.00')

    def audits(self, *, before_extra=(), after_extra=(), invoice=None, after_now=LATER, after_size=6,
               after_profiles=(P, Q), before_as_of=NOW + 60):
        before = audit.build(saved_report(NOW, self.before_events),
                             dict(schema='provider-terms/1', providers=[self.before_spec, *before_extra]),
                             now=before_as_of, invoice=None if invoice is None else invoice[0])
        after = audit.build(saved_report(after_now, self.after_events, size=after_size, profiles=after_profiles),
                            dict(schema='provider-terms/1', providers=[self.after_spec, *after_extra]),
                            now=after_now + 60, invoice=None if invoice is None else invoice[1])
        return json.loads(json.dumps(before)), json.loads(json.dumps(after))

    def pair(self, **kw):
        same = kw.pop('same_profiles', True)
        matches = kw.pop('matches', ['1:1'])
        return cmp.compare(*self.audits(**kw), matches, same_profiles=same)

    def test_confirmed_pair_compares_reliability_spend_and_forecast_with_formulas(self):
        result = self.pair()
        self.assertEqual(result['schema'], 'provider-audit-compare/1')
        self.assertEqual(result['report_shift_seconds'], history.WEEK)
        self.assertFalse(result['windows_overlap'])
        item = result['pairs'][0]
        rel = item['reliability']
        self.assertEqual(rel['state'], 'compared')
        # 2 of 3 conclusive checks before (one auth failure), 3 of 4 after (one site refusal).
        self.assertEqual(rel['rows']['success_percent'], dict(before='66.67', after='75.00', change='8.33',
                                                              comparable=True))
        self.assertEqual(rel['rows']['proxy_error_percent']['change'], '-33.33')
        self.assertEqual(rel['rows']['unknown_percent']['before'], '25.00')
        self.assertEqual(rel['rows']['unknown_percent']['after'], '0.00')
        self.assertEqual([p['profile_index'] for p in rel['profiles']], [1, 2])
        self.assertEqual(item['purchase']['state'], 'compared')
        self.assertEqual(item['purchase']['rows']['unsampled_entries']['change'], 0)
        spend = item['spend']
        self.assertEqual(spend['state'], 'compared')
        self.assertEqual(spend['notes'], [])
        self.assertEqual(spend['rows']['billed_bytes']['change'], -100_000_000)
        self.assertEqual(spend['rows']['difference_percent'], dict(before='20.00', after='10.00', change='-10.00',
                                                                   comparable=True))
        self.assertEqual(spend['rows']['billed_usd']['change'], '-0.25')
        self.assertEqual(spend['rows']['failed_bytes'], dict(before=100_000_000, after=0, change=-100_000_000,
                                                             comparable=True))
        self.assertEqual(spend['rows']['billed_usd_per_billed_gb']['before'], '2.5')
        self.assertEqual(spend['rows']['gateway_bytes_per_day']['before'], 86_400_000_000)
        fc = item['forecast']['rows']
        self.assertEqual(fc['bytes_per_run'], dict(before='500000000.00', after='600000000.00',
                                                   change='100000000', comparable=True))
        self.assertEqual(fc['rate_per_gb']['change'], '-0.25')
        self.assertEqual(fc['cost_per_gb']['change'], '0.6')
        self.assertIsNone(fc['rate_unlimited']['before'])
        deadline = item['time']['deadlines']
        self.assertEqual(deadline['renewal_at']['state'], 'same')
        self.assertEqual(deadline['refund_until']['state'], 'absent')
        page = cmp.html(result)
        self.assertIn('Формулы', page)
        self.assertIn('Доля успеха, % = Успех × 100', page)
        self.assertIn('<td>Доля успеха, %</td><td>66.67</td><td>75.00</td><td>8.33</td>', page)

    def test_numbers_are_never_paired_without_explicit_confirmation(self):
        second = dict(provider=B, ordered=2, purchased_at=self.bought)
        before, after = self.audits(after_extra=[second])
        with self.assertRaises(cmp.Invalid) as caught:
            cmp.compare(before, after, None)
        self.assertEqual(str(caught.exception), 'match_required')
        for bad in (['1-1'], ['1:9'], ['1:1', '1:2'], ['1:1', '2:1'], ['01:1'], [' 1:1']):
            with self.assertRaises(cmp.Invalid, msg=bad) as caught:
                cmp.compare(before, after, bad)
            self.assertEqual(str(caught.exception), 'invalid_match')
        result = cmp.compare(before, after, ['1:1'], same_profiles=True)
        self.assertEqual(result['unmatched_after'], [2])
        self.assertEqual(result['unmatched_before'], [])
        self.assertIn('новые или не сопоставлены', cmp.html(result))
        # A confirmed pair across different numbers is honoured as given.
        crossed = cmp.compare(before, after, ['1:2'], same_profiles=True)
        self.assertEqual((crossed['pairs'][0]['before_index'], crossed['pairs'][0]['after_index']), (1, 2))
        self.assertEqual(crossed['pairs'][0]['purchase']['reasons'], ['different_purchase'])
        self.assertEqual(crossed['unmatched_after'], [1])

    def test_sample_requires_confirmed_profiles_equal_shape_and_separate_windows(self):
        rel = self.pair(same_profiles=False)['pairs'][0]['reliability']
        self.assertEqual((rel['state'], rel['reasons']), ('not_comparable', ['profiles_unconfirmed']))
        self.assertEqual(rel['rows']['passed'], dict(before=2, after=3, change=None, comparable=False))
        self.assertEqual(rel['profiles'], [])
        page = cmp.html(self.pair(same_profiles=False))
        self.assertIn('не подтверждено, что профили те же', page)
        self.assertIn('не сравнивается', page)
        self.after_events = [(k, p, s, at - history.WEEK + 3000, f) for k, p, s, at, f in self.after_events]
        self.after_spec['usage'] = usage(NOW, NOW + 1000, billed=1)
        result = self.pair(after_now=NOW + 3000, after_size=5)
        self.assertTrue(result['windows_overlap'])
        self.assertEqual(result['pairs'][0]['reliability']['reasons'], ['sample_size_differs', 'overlapping_windows'])
        self.assertEqual(result['pairs'][0]['purchase']['state'], 'not_comparable')

    def test_profile_count_change_blocks_sample_comparison(self):
        self.after_events = [e for e in self.after_events if e[4] == P]
        rel = self.pair(after_profiles=(P,))['pairs'][0]['reliability']
        self.assertEqual(rel['reasons'], ['profile_count_differs'])

    def test_unknown_zero_incomplete_and_absent_are_distinct(self):
        self.before_events = [('k1', A, 'timeout', NOW - 500, P)]
        result = self.pair()
        rel = result['pairs'][0]['reliability']
        self.assertEqual(rel['rows']['success_percent'], dict(before=None, after='75.00', change=None,
                                                              comparable=True))
        self.assertEqual(rel['rows']['proxy']['before'], 0)
        self.assertIn('incomplete_before', rel['notes'])
        self.assertEqual(rel['before_state'], 'inconclusive')
        page = cmp.html(result)
        self.assertIn('<td>Доля успеха, %</td><td>неизвестно</td><td>75.00</td><td>неизвестно</td>', page)
        self.assertIn('<td>Ошибки прокси</td><td>0</td>', page)
        del self.before_spec['forecast']
        self.before_spec['usage'].pop('billed_usd')
        item = self.pair()['pairs'][0]
        self.assertEqual(item['forecast'], dict(state='absent', reasons=['missing_before'], rows={}))
        self.assertEqual(item['spend']['rows']['billed_usd'], dict(before=None, after='2.75', change=None,
                                                                   comparable=True))
        self.assertEqual(item['invoice']['reasons'], ['missing_both'])

    def test_usage_periods_must_be_ordered_and_equal_for_absolute_totals(self):
        self.after_spec['usage'] = usage(NOW, NOW + 2000, billed=2_000_000_000, usd='5')
        spend = self.pair()['pairs'][0]['spend']
        self.assertEqual((spend['state'], spend['notes']), ('compared', ['different_durations']))
        self.assertFalse(spend['rows']['billed_bytes']['comparable'])
        self.assertIsNone(spend['rows']['billed_usd']['change'])
        self.assertEqual(spend['rows']['billed_bytes_per_day']['change'], 86_400_000_000 - 103_680_000_000)
        self.assertEqual(spend['rows']['billed_usd_per_day']['change'], str(Decimal('216') - Decimal('259.2')))
        self.after_spec['usage'] = usage(NOW - 10, NOW + 990, billed=1)
        spend = self.pair()['pairs'][0]['spend']
        self.assertEqual((spend['state'], spend['reasons']), ('not_comparable', ['usage_periods_overlap']))
        self.assertTrue(all(not row['comparable'] for row in spend['rows'].values()))
        self.after_spec['usage'] = usage(self.bought - 500, self.bought, billed=1)
        self.after_spec['purchased_at'] = self.bought - 500
        item = self.pair()['pairs'][0]
        self.assertEqual(item['spend']['reasons'], ['usage_periods_reversed'])
        self.assertEqual(item['purchase']['reasons'], ['different_purchase'])
        self.assertIsNone(item['purchase']['rows']['unsampled_entries']['change'])

    def test_invoice_is_compared_only_when_both_sides_reconciled(self):
        def row(start, end, billed, usd):
            return dict(provider=A, start=start, end=end, billed_bytes=billed, usd=Decimal(usd), line=2)
        invoice = ([row(self.bought, NOW, 1_200_000_000, '3')], [row(NOW, NOW + 1000, 1_000_000_000, '2.75')])
        item = self.pair(invoice=invoice)['pairs'][0]['invoice']
        self.assertEqual(item['state'], 'compared')
        self.assertEqual(item['rows']['invoice_minus_gateway_bytes'], dict(before=200_000_000, after=0,
                                                                           change=-200_000_000, comparable=True))
        self.assertEqual(item['after_reasons'], ['equal', 'detail_differs_from_terms_billed'])
        invoice = ([row(self.bought, NOW - 1, 1_200_000_000, '3')], invoice[1])
        result = self.pair(invoice=invoice)
        item = result['pairs'][0]['invoice']
        self.assertEqual((item['state'], item['reasons']), ('not_comparable', ['invoice_not_compared_before']))
        self.assertEqual(item['before_state'], 'period_mismatch')
        self.assertIn('в «до» детализация не сверена', cmp.html(result))

    def test_thresholds_are_checked_without_treating_them_as_observations(self):
        baseline = self.pair()
        self.before_spec['overuse_alert'] = {'max_excess_percent': '10.25'}
        self.after_spec['overuse_alert'] = {'max_excess_bytes': 0}
        self.assertEqual(self.pair(), baseline)
        before, after = self.audits()
        changed = before['providers'][0]['overuse_alert']
        changed['terms_billed']['state'] = 'within'
        with self.assertRaises(cmp.Invalid):
            cmp.compare(before, after, ['1:1'], same_profiles=True)

    def test_order_must_be_unambiguous(self):
        before, after = self.audits()
        for first, second, code in ((after, before, 'before_is_newer'), (before, before, 'ambiguous_order')):
            with self.assertRaises(cmp.Invalid) as caught:
                cmp.compare(first, second, ['1:1'], same_profiles=True)
            self.assertEqual(str(caught.exception), code)

    def test_stale_summary_is_flagged(self):
        # The older history was audited more than a week after it was saved.
        before, after = self.audits(before_as_of=NOW + history.WEEK + 1)
        self.assertEqual(before['providers'][0]['renewal_at']['seconds_left'], 99)
        result = cmp.compare(before, after, ['1:1'], same_profiles=True)
        self.assertTrue(result['before']['stale'])
        self.assertFalse(result['after']['stale'])
        self.assertIn('<td>да</td>', cmp.html(result))

    def test_tampered_or_foreign_audits_are_rejected_without_echo(self):
        before, after = self.audits()
        tampers = [
            lambda d: d.update(note=A),
            lambda d: d['providers'][0].update(name=A),
            lambda d: d['providers'][0]['sample'].update(state='passes_observed'),
            lambda d: d['providers'][0]['sample'].update(passed=3),
            lambda d: d['providers'][0]['profiles'][0].update(passed=True),
            lambda d: d['providers'][0].update(provider_index=6),
            lambda d: d['providers'][0]['usage'].update(billed_usd='3.0'),
            lambda d: d['providers'][0]['usage'].update(difference_percent='21.00'),
            lambda d: d['providers'][0]['forecast']['costs_usd'].update(per_gb='1'),
            lambda d: d['providers'][0].update(unsampled_entries=3),
            lambda d: d['providers'][0]['renewal_at'].update(reached=True),
            lambda d: d['limits'].append(A),
            lambda d: d.update(schema='provider-report/1'),
            lambda d: d.update(as_of=float('nan')),
            lambda d: d['providers'].append(deepcopy(d['providers'][0])),
        ]
        for index, tamper in enumerate(tampers):
            broken = deepcopy(before)
            tamper(broken)
            with self.assertRaises(cmp.Invalid, msg=index) as caught:
                cmp.compare(broken, after, ['1:1'])
            self.assertEqual(str(caught.exception), 'invalid_before', index)
        broken = deepcopy(after)
        broken['providers'][0]['sample']['newest_at'] += history.WEEK
        with self.assertRaises(cmp.Invalid) as caught:
            cmp.compare(before, broken, ['1:1'])
        self.assertEqual(str(caught.exception), 'invalid_after')

    def write(self, name, data):
        path = self.home / name
        path.write_text(json.dumps(data), encoding='utf-8')
        return str(path)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cmp.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_cli_writes_new_files_without_labels_sites_or_profile_ids(self):
        before, after = self.audits()
        files = [self.write('before.json', before), self.write('after.json', after)]
        page, out = self.home / 'cmp.html', self.home / 'cmp.json'
        code, stdout, stderr = self.run_main('--before', files[0], '--after', files[1], '--match', '1:1',
                                             '--same-profiles', '--html', str(page), '--output', str(out))
        self.assertEqual((code, stdout, stderr), (0, '', ''))
        self.assertEqual(oct(page.stat().st_mode & 0o777), '0o666' if os.name == 'nt' else '0o600')
        body = page.read_text(encoding='utf-8') + out.read_text(encoding='utf-8')
        for secret in (*SECRETS, str(self.home)):
            self.assertNotIn(secret, body)
        self.assertEqual(json.loads(out.read_text(encoding='utf-8'))['pairs'][0]['reliability']['state'], 'compared')
        code, stdout, _ = self.run_main('--before', files[0], '--after', files[1], '--match', '1:1',
                                        '--html', str(self.home / 'other.html'))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout)['pairs'][0]['reliability']['reasons'], ['profiles_unconfirmed'])
        parser = cmp._parser()
        self.assertEqual(parser.parse_args(['--before', 'a', '--after', 'b', '--html', 'c']).match, None)

    def test_cli_refuses_overwrites_links_remote_paths_oversize_and_bad_input(self):
        before, after = self.audits()
        first, second = self.write('before.json', before), self.write('after.json', after)
        existing = self.home / 'exists.html'
        existing.write_text('keep', encoding='utf-8')
        link = self.home / 'link.json'
        os.symlink(first, link)
        (self.home / 'big.json').write_bytes(b' ' * (cmp.INPUT_LIMIT + 1))
        (self.home / 'dup.json').write_text('{"schema": "x", "schema": "y"}', encoding='utf-8')
        private = self.home / 'private name.json'
        private.write_text(json.dumps(dict(before, note=A)), encoding='utf-8')
        html = str(self.home / 'new.html')
        cases = [
            (['--before', first, '--after', second, '--match', '1:1', '--html', str(existing)], 'invalid_destination'),
            (['--before', first, '--after', second, '--match', '1:1', '--html', html, '--output', html],
             'invalid_destination'),
            (['--before', first, '--after', second, '--match', '1:1', '--html', first], 'invalid_destination'),
            (['--before', first, '--after', second, '--match', '1:1', '--html',
              str(self.home / 'missing' / 'x.html')], 'invalid_destination'),
            (['--before', str(link), '--after', second, '--match', '1:1', '--html', html], 'local_file_required'),
            (['--before', 'https://example.invalid/a.json', '--after', second, '--match', '1:1', '--html', html],
             'local_file_required'),
            (['--before', '//server/share/a.json', '--after', second, '--match', '1:1', '--html', html],
             'local_file_required'),
            (['--before', str(self.home / 'big.json'), '--after', second, '--match', '1:1', '--html', html],
             'input_too_large'),
            (['--before', str(self.home / 'dup.json'), '--after', second, '--match', '1:1', '--html', html],
             'invalid_before'),
            (['--before', str(private), '--after', second, '--match', '1:1', '--html', html], 'invalid_before'),
            (['--before', first, '--after', second, '--html', html], 'match_required'),
            (['--before', first, '--after', second, '--match', 'Alpha:1', '--html', html], 'invalid_match'),
            (['--before', first, '--after', second, '--match', '1:1', '--html', html, '--unknown', A],
             'invalid_arguments'),
            (['--before', second, '--after', first, '--match', '1:1', '--html', html], 'before_is_newer'),
        ]
        for args, code in cases:
            status, stdout, stderr = self.run_main(*args)
            self.assertEqual((status, stdout), (2, ''), args)
            self.assertEqual(json.loads(stderr), {'error': code}, args)
            for secret in (A, 'private name', str(self.home), 'example.invalid'):
                self.assertNotIn(secret, stderr)
        self.assertEqual(existing.read_text(encoding='utf-8'), 'keep')
        self.assertFalse(Path(html).exists())

    def test_module_entry_point_runs_offline(self):
        before, after = self.audits()
        files = [self.write('before.json', before), self.write('after.json', after)]
        page = self.home / 'cmp.html'
        run = subprocess.run([sys.executable, '-m', 'proxy_workbench.audit_compare', '--before', files[0],
                              '--after', files[1], '--match', '1:1', '--html', str(page)],
                             text=True, capture_output=True, timeout=60,
                             cwd=Path(__file__).resolve().parents[3])
        self.assertEqual((run.returncode, run.stderr), (0, ''))
        self.assertEqual(json.loads(run.stdout)['schema'], 'provider-audit-compare/1')
        self.assertTrue(page.read_text(encoding='utf-8').startswith('<!doctype html>'))


if __name__ == '__main__':
    unittest.main()
