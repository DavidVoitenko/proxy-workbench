"""Offline reconciliation of a strict provider-invoice/1 CSV with gateway counters."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.proxies.providers import audit
from tests.proxies.providers import test_provider_audit as base
from tests.support.offline_guard import offline_network


NOW, BOUGHT, A, B = base.NOW, base.BOUGHT, base.A, base.B
HEADER = 'provider,period_start,period_end,unit,billed_quantity,billed_usd\n'
MID = BOUGHT + 100


def stamp(value):
    return datetime.fromtimestamp(value, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def row(provider=A, start=BOUGHT, end=NOW, unit='GB', quantity='1.2', usd='3.20'):
    return f'{provider},{stamp(start)},{stamp(end)},{unit},{quantity},{usd}\n'


class InvoiceImport(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = base.sample([('first', 'passed', NOW - 50, base.P)])
        self.usage = dict(start=BOUGHT, end=NOW, uploaded_bytes=400_000_000, downloaded_bytes=600_000_000,
                          failed_bytes=175_000_000, billed_bytes=1_200_000_000, billed_usd='3.20',
                          rate_usd_per_gb='2.50')
        self.spec = dict(provider=A, ordered=6, purchased_at=BOUGHT, usage=self.usage)
        self.terms = dict(schema='provider-terms/1', providers=[self.spec])

    def run_csv(self, *rows):
        invoice = audit.parse_invoice_csv(HEADER + ''.join(rows), now=NOW)
        return audit.build(self.data, self.terms, now=NOW, invoice=invoice)

    def invoice(self, *rows):
        return self.run_csv(*rows)['providers'][0]['invoice']

    def rejects(self, code, line, *rows, header=HEADER):
        with self.assertRaises(audit.Invalid) as caught:
            audit.build(self.data, self.terms, now=NOW,
                        invoice=audit.parse_invoice_csv(header + ''.join(rows), now=NOW))
        self.assertEqual((str(caught.exception), caught.exception.line), (code, line))

    def test_default_json_is_unchanged_without_invoice(self):
        plain = audit.build(self.data, self.terms, now=NOW)
        self.assertNotIn('invoice_rows', plain)
        self.assertNotIn('invoice', plain['providers'][0])
        self.assertNotIn('invoice_detail_unverified', plain['limits'])
        result = self.run_csv(row())
        self.assertEqual(result['invoice_rows'], 1)
        self.assertIn('invoice_detail_unverified', result['limits'])

    def test_exact_period_split_in_mixed_units_is_summed_once(self):
        self.usage['failed_bytes'] = 200_000_000
        inv = self.invoice(row(end=MID, unit='MB', quantity='700', usd='1.50'),
                           row(start=MID, unit='B', quantity='500000000', usd='1.70'))
        self.assertEqual(inv['state'], 'compared')
        self.assertEqual((inv['invoice_bytes'], inv['gateway_bytes']), (1_200_000_000, 1_000_000_000))
        self.assertEqual((inv['invoice_minus_gateway_bytes'], inv['difference_percent']), (200_000_000, '20.00'))
        self.assertEqual((inv['invoice_minus_terms_billed_bytes'], inv['invoice_usd']), (0, '3.2'))
        self.assertEqual((inv['gap_seconds'], inv['outside_seconds']), (0, 0))
        # The difference fits into failed requests, a known possible cause.
        self.assertEqual(inv['reasons'], ['not_above_failed_bytes'])

    def test_known_causes_and_unexplained_difference(self):
        self.assertEqual(self.invoice(row(quantity='1'))['reasons'], ['equal', 'detail_differs_from_terms_billed'])
        gib = self.invoice(row(unit='GiB', quantity='1', usd='3.30'))
        self.assertEqual(gib['invoice_bytes'], 2**30)
        self.assertEqual(gib['reasons'], ['detail_differs_from_terms_billed', 'detail_usd_differs_from_terms',
                                          'not_above_failed_bytes', 'binary_decimal_unit_ratio'])
        self.usage['failed_bytes'] = 0
        self.assertEqual(self.invoice(row(quantity='1.5', usd=''))['reasons'],
                         ['detail_differs_from_terms_billed', 'unexplained'])

    def test_absent_quantity_or_price_is_not_zero(self):
        inv = self.invoice(row(end=MID, quantity='0'), row(start=MID, quantity='', usd=''))
        self.assertEqual((inv['state'], inv['invoice_bytes'], inv['invoice_usd']), ('incomplete_quantity', None, None))
        self.assertEqual((inv['rows_without_quantity'], inv['reasons']), (1, ['missing_quantity']))
        self.assertNotIn('invoice_minus_gateway_bytes', inv)
        zero = self.invoice(row(quantity='0', usd='0'))
        self.assertEqual((zero['invoice_bytes'], zero['invoice_usd'], zero['difference_percent']), (0, '0', '-100.00'))

    def test_mismatched_periods_are_not_compared(self):
        for rows, gap, outside in (([row(end=MID)], NOW - MID, 0),
                                   ([row(start=BOUGHT - 60)], 0, 60),
                                   ([row(end=MID), row(start=MID + 10)], 10, 0)):
            with self.subTest(gap=gap, outside=outside):
                inv = self.invoice(*rows)
                self.assertEqual((inv['state'], inv['reasons']), ('period_mismatch', ['period_mismatch']))
                self.assertEqual((inv['gap_seconds'], inv['outside_seconds']), (gap, outside))
                self.assertNotIn('invoice_minus_gateway_bytes', inv)

    def test_several_providers_and_missing_rows_or_counters(self):
        self.terms['providers'].append(dict(provider=B, ordered=1, purchased_at=BOUGHT))
        first, second = self.run_csv(row(provider=B, quantity='2'))['providers']
        self.assertEqual(first['invoice'], dict(state='no_rows', rows=0, reasons=[]))
        self.assertEqual(second['invoice']['state'], 'no_gateway_usage')
        self.assertEqual(second['invoice']['invoice_bytes'], 2 * 10**9)
        self.assertEqual([p['provider_index'] for p in (first, second)], [1, 2])

    def test_duplicates_overlaps_unknown_labels_and_bad_cells_are_rejected(self):
        self.rejects('duplicate_invoice_row', 3, row(), row(quantity='2'))
        self.rejects('overlapping_invoice_rows', 3, row(end=MID), row(start=MID - 1))
        self.rejects('overlapping_invoice_rows', 3, row(), row(end=MID))
        self.rejects('unknown_invoice_provider', 2, row(provider='Gamma secret'))
        self.rejects('invalid_invoice_header', 1, row(), header='provider,start,end,unit,quantity,usd\n')
        self.rejects('invalid_invoice_header', 1, header=HEADER.replace('\n', ',note\n'))
        for bad, code in ((row(quantity='1e3'), 'invalid_invoice_quantity'),
                          (row(quantity='-1'), 'invalid_invoice_quantity'),
                          (row(quantity=' 1'), 'invalid_invoice_row'),
                          (row(unit='gb'), 'invalid_invoice_unit'),
                          (row(unit='KB'), 'invalid_invoice_unit'),
                          (row(unit='GiB', quantity='0.1'), 'inexact_invoice_quantity'),
                          (row(quantity='0.0000000001'), 'invalid_invoice_quantity'),
                          (row(usd='1,5'), 'invalid_invoice_row'),
                          (row(usd='1.1234567'), 'invalid_invoice_usd'),
                          (row(end=NOW + 1), 'invalid_invoice_period'),
                          (row(start=NOW), 'invalid_invoice_period'),
                          (row().replace('Z,', '+03:00,', 1), 'invalid_invoice_time'),
                          (row().replace('T', ' ', 1), 'invalid_invoice_time'),
                          ('\n', 'invalid_invoice_row'),
                          (row(provider=''), 'invalid_invoice_row')):
            with self.subTest(code=code, bad=bad):
                self.rejects(code, 2, bad)
        with self.assertRaises(audit.Invalid) as caught:
            audit.parse_invoice_csv(HEADER, now=NOW)
        self.assertEqual(str(caught.exception), 'empty_invoice_csv')
        with self.assertRaises(audit.Invalid):
            audit.parse_invoice_csv(HEADER + 'a,"b\n', now=NOW)

    def files(self, body):
        report, terms, invoice = self.home / 'report.json', self.home / 'terms.json', self.home / 'detail.csv'
        report.write_text(json.dumps(self.data))
        terms.write_text(json.dumps(self.terms))
        invoice.write_bytes(body)
        return ['--report', str(report), '--terms', str(terms), '--invoice-csv', str(invoice)]

    def test_real_cli_reports_without_labels_and_errors_without_cells(self):
        # The CLI uses the wall clock, so bills must end in the past relative to it.
        body = ('﻿' + HEADER + row(end=MID, quantity='600', unit='MB') + row(start=MID, quantity='600', unit='MB'))
        page = self.home / 'print.html'
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.provider_audit',
                               *self.files(body.encode()), '--html', str(page)], text=True, capture_output=True,
                              cwd=Path(__file__).resolve().parents[3], timeout=15)
        self.assertEqual((proc.returncode, proc.stderr), (0, ''))
        inv = json.loads(proc.stdout)['providers'][0]['invoice']
        self.assertEqual((inv['state'], inv['invoice_bytes']), ('compared', 1_200_000_000))
        html = page.read_text(encoding='utf-8')
        self.assertIn('Детализация провайдера', html)
        for word in ('secret', 'Alpha', str(self.home)):
            self.assertNotIn(word, html + proc.stdout)

        args = self.files((HEADER + row(provider='Gamma secret') + row()).encode())
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(audit.main(args), 2)
        self.assertEqual(out.getvalue(), '')
        self.assertEqual(json.loads(err.getvalue()), dict(error='unknown_invoice_provider', line=2))
        for body in (b'\xff\xfe' + HEADER.encode('utf-16-le'), b'x' * (audit.INVOICE_LIMIT + 1)):
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                self.assertEqual(audit.main(self.files(body)), 2)
            self.assertEqual(list(json.loads(err.getvalue())), ['error'])


if __name__ == '__main__':
    unittest.main()
