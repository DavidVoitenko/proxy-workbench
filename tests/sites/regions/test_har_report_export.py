"""Offline HAR export from synthetic saved country traces."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

from proxy_workbench import __main__
from proxy_workbench.sites.regions import har_report_export, report as region_report
from tests.support.offline_guard import offline_network


def saved_run(index, destination='/alice'):
    rows = []
    for country in ('DE', 'FR'):
        hops = [dict(status=302, path='/order', location=destination)] if country == 'DE' else []
        browser = dict(status='ok', code='ok', http_reached=True, http_status=200, http_ok=True,
                       dom_ready=True, latency_ms=142, tls_verified=True, isolated_context=True,
                       redirects=hops, headers={'Cookie': 'customer-value'}, body='customer-value')
        rows.append(dict(country=country, verdict='open', name='customer-' + country, reasons=[],
                         latency_ms=142, geo=dict(status='verified', observed_country=country),
                         browser=browser))
    doc = dict(schema='region-report/1', run_id='run_' + str(index) * 16, page_id='page_' + 'e' * 16,
               generated_at=1800000000 + index, sources=dict(linked=True, stopped_early=False),
               freshness=dict(fresh=True), thresholds=dict(slow_ms=3000), ports=rows,
               debug='https://customer:password@192.0.2.1/order?token=customer')
    summarize(doc)
    return doc


def summarize(doc):
    doc['countries'] = region_report._aggregate_countries([row['country'] for row in doc['ports']], doc['ports'])
    groups = {v: [row['country'] for row in doc['countries'] if row['verdict'] == v] for v in region_report.VERDICTS}
    doc['comparison'] = {'by_verdict': groups}
    doc['totals'] = dict(countries=2, ports=2, **{v: len(codes) for v, codes in groups.items()})


class HarExportTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.first = self.root / 'customer-first.json'
        self.second = self.root / 'customer-second.json'
        self.before = self.root / 'customer-before.har'
        self.after = self.root / 'customer-after.har'
        self.first.write_text(json.dumps(saved_run(1)), encoding='utf-8')
        self.second.write_text(json.dumps(saved_run(2, '/bob')), encoding='utf-8')
        self.export = ['har-export', '--input', self.first, '--output', self.before]
        self.pair = self.export + ['--after', self.second, '--after-output', self.after]
        self.compare = ['har-compare', '--before', self.before, '--after', self.after, '--domain', 'trace.invalid']

    def private(self, text):
        for value in ('customer', '/order', '/alice', '/bob', '192.0.2.1', 'password', '?token',
                      'run_', 'page_', '1800000001', '1800000002', str(self.root), '"DE"', '"FR"'):
            self.assertNotIn(value, text)

    def cli(self, args, expected=0):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            result = __main__.main(list(map(str, args)))
        self.private(out.getvalue() + err.getvalue())
        self.assertEqual(result, expected, err.getvalue())
        if expected == 2:
            self.assertTrue(err.getvalue().startswith('error: '))
            self.assertEqual(out.getvalue(), '')
            return err.getvalue()
        self.assertEqual(err.getvalue(), '')
        return out.getvalue()

    def test_paired_cli_export_and_route_only_change(self):
        self.cli(self.pair)
        for file in (self.before, self.after):
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
            text = file.read_text(encoding='utf-8')
            self.private(text)
            log = json.loads(text)['log']
            self.assertEqual(log['version'], '1.2')
            hop, landed, direct = log['entries']
            self.assertEqual(hop['response']['redirectURL'], landed['request']['url'])
            self.assertNotEqual(direct['request']['url'], landed['request']['url'])
            self.assertEqual([e['response']['status'] for e in log['entries']], [302, 200, 200])
            for entry in log['entries']:
                self.assertTrue(entry['_timingsUnavailable'])
                self.assertTrue(entry['request']['url'].startswith('https://trace.invalid/'))
                self.assertEqual(entry['request']['queryString'], [])
                self.assertNotIn('postData', entry['request'])
                self.assertNotIn('text', entry['response']['content'])
                for side in ('request', 'response'):
                    self.assertEqual(entry[side]['headers'], [])
                    self.assertEqual(entry[side]['cookies'], [])
        comparison = json.loads(self.cli(self.compare, 1))
        totals = comparison['totals']
        self.assertEqual(comparison['before']['missing_time'], 3)
        self.assertEqual(comparison['after']['broken_chains'], 0)
        self.assertEqual([totals[k] for k in ('changed', 'added', 'removed', 'unchanged')], [1, 1, 1, 1])
        change = comparison['changes'][0]
        self.assertTrue(change['redirect_target_changed'])
        self.assertIsNone(change['before']['time_ms'])
        self.assertIsNone(change['delta_ms'])

    def test_separate_exports_cannot_make_unrelated_aliases_look_equal(self):
        self.cli(self.export)
        self.cli(['har-export', '--input', self.second, '--output', self.after])
        self.assertIn('incompatible aliases', self.cli(self.compare, 2))

    def test_stopped_navigation_has_no_fabricated_terminal_response(self):
        doc = saved_run(1, None)
        row = doc['ports'][0]
        row.update(verdict='unavailable', latency_ms=None)
        row['browser'].update(status='failed', code='third_party_redirect', http_status=302, http_ok=False)
        summarize(doc)
        [har] = har_report_export.build_hars([doc])
        hop, direct = har['log']['entries']
        self.assertEqual(hop['response']['status'], 302)
        self.assertEqual(hop['response']['redirectURL'], '')
        self.assertEqual(direct['response']['status'], 200)

    def test_invalid_or_incompatible_reports_never_publish_the_first_file(self):
        missing = saved_run(2)
        del missing['ports'][0]['browser']['redirects']
        for doc in (missing, saved_run(1), saved_run(2, '/[redacted]'), saved_run(2, '/alice?token=customer'),
                    dict(saved_run(2), page_id='page_' + 'f' * 16), {'kind': 'redirect_report'}):
            self.second.write_text(json.dumps(doc), encoding='utf-8')
            self.cli(self.pair, 2)
            self.assertFalse(self.before.exists() or self.after.exists())

    def test_preserve_existing_files_and_reject_malformed_input(self):
        self.cli(self.pair[:-1] + [self.before], 2)
        self.cli(self.pair[:-2], 2)
        self.after.write_text('keep', encoding='utf-8')
        self.cli(self.pair, 2)
        self.assertFalse(self.before.exists())
        self.assertEqual(self.after.read_text(encoding='utf-8'), 'keep')
        for data in (b'{"customer":0,"customer":1}', b' ' * (region_report.MAX_INPUT_BYTES + 1), b'\xff'):
            self.first.write_bytes(data)
            self.cli(self.export, 2)
            self.assertFalse(self.before.exists())
