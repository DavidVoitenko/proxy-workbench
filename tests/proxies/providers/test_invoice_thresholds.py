"""Optional overuse threshold in provider-terms/1: strict input, exact condition, unknowns kept apart."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.proxies.providers import audit
from tests.proxies.providers import test_invoice_import as inv
from tests.proxies.providers import test_provider_audit as base
from tests.support.offline_guard import offline_network


NOW, BOUGHT, A, B = base.NOW, base.BOUGHT, base.A, base.B
row, HEADER, MID = inv.row, inv.HEADER, inv.MID


class OveruseThreshold(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = base.sample([('first', 'passed', NOW - 50, base.P)])
        # Gateway 1,000,000,000 bytes, provider 1,200,000,000: +200,000,000 bytes, exactly +20%.
        self.usage = dict(start=BOUGHT, end=NOW, uploaded_bytes=400_000_000, downloaded_bytes=600_000_000,
                          billed_bytes=1_200_000_000)
        self.spec = dict(provider=A, ordered=6, purchased_at=BOUGHT, usage=self.usage)
        self.terms = dict(schema='provider-terms/1', providers=[self.spec])

    def build(self, *rows):
        invoice = audit.parse_invoice_csv(HEADER + ''.join(rows), now=NOW) if rows else None
        return audit.build(self.data, self.terms, now=NOW, invoice=invoice)

    def alert(self, *rows, **settings):
        self.spec['overuse_alert'] = settings
        return self.build(*rows)['providers'][0]['overuse_alert']

    def test_documents_without_threshold_are_unchanged(self):
        plain = self.build()
        self.assertNotIn('overuse_alert', plain['providers'][0])
        before = json.dumps(self.build(row()), sort_keys=True)
        self.assertNotIn('overuse_alert', before)
        self.assertNotIn('Порог предупреждения', audit.html(plain))
        # Adding the threshold changes nothing else in the output.
        self.spec['overuse_alert'] = dict(max_excess_bytes=0)
        result = self.build(row())
        self.assertEqual(result['limits'], plain['limits'] + ['invoice_detail_unverified'])
        result['providers'][0].pop('overuse_alert')
        self.assertEqual(json.dumps(result, sort_keys=True), before)

    def test_condition_is_strictly_greater_in_bytes(self):
        at = self.alert(max_excess_bytes=200_000_000)['terms_billed']
        self.assertEqual(at, dict(state='within', excess_bytes=200_000_000, bytes='within', percent='not_set'))
        below = self.alert(max_excess_bytes=199_999_999)['terms_billed']
        self.assertEqual((below['state'], below['bytes']), ('exceeded', 'exceeded'))

    def test_percent_is_exact_not_the_rounded_display(self):
        self.assertEqual(self.alert(max_excess_percent='20')['terms_billed']['percent'], 'within')
        self.assertEqual(self.alert(max_excess_percent=19)['terms_billed']['percent'], 'exceeded')
        # +200,000,001 bytes is 20.0000001%: shown as 20.00, yet strictly above a 20% threshold.
        self.usage['billed_bytes'] = 1_200_000_001
        result = self.build()['providers'][0]
        self.assertEqual(result['usage']['difference_percent'], '20.00')
        self.spec['overuse_alert'] = dict(max_excess_percent='20.00')
        check = self.build()['providers'][0]['overuse_alert']
        self.assertEqual(check['max_excess_percent'], '20')
        self.assertEqual(check['terms_billed']['percent'], 'exceeded')

    def test_either_criterion_raises_the_alert_and_underbilling_is_within(self):
        both = self.alert(max_excess_bytes=10**12, max_excess_percent='5')['terms_billed']
        self.assertEqual((both['state'], both['bytes'], both['percent']), ('exceeded', 'within', 'exceeded'))
        self.usage['billed_bytes'] = 900_000_000
        under = self.alert(max_excess_bytes=0, max_excess_percent='0')['terms_billed']
        self.assertEqual(under, dict(state='within', excess_bytes=-100_000_000, bytes='within', percent='within'))

    def test_zero_gateway_is_an_unknown_denominator_not_zero_percent(self):
        self.usage.update(uploaded_bytes=0, downloaded_bytes=0, billed_bytes=0)
        only = self.alert(max_excess_percent='10')['terms_billed']
        self.assertEqual(only, dict(state='undetermined', excess_bytes=0, bytes='not_set',
                                    percent='unknown_denominator'))
        both = self.alert(max_excess_bytes=0, max_excess_percent='10')['terms_billed']
        self.assertEqual((both['state'], both['bytes']), ('undetermined', 'within'))
        self.usage['billed_bytes'] = 5
        billed = self.alert(max_excess_bytes=0, max_excess_percent='10')['terms_billed']
        self.assertEqual((billed['state'], billed['bytes'], billed['percent']),
                         ('exceeded', 'exceeded', 'unknown_denominator'))

    def test_missing_counters_are_not_evaluated(self):
        del self.spec['usage']
        check = self.alert(max_excess_bytes=0)
        self.assertEqual(check['terms_billed'], dict(state='no_gateway_usage', excess_bytes=None, bytes=None,
                                                     percent=None))
        self.assertNotIn('invoice_detail', check)

    def test_invoice_detail_only_for_complete_rows_over_the_same_period(self):
        cases = [
            ((row(),), 'exceeded', 200_000_000),
            ((row(quantity='1'),), 'within', 0),
            ((row(end=MID),), 'period_mismatch', None),
            ((row(end=MID, quantity='0.1'), row(start=MID, quantity='')), 'incomplete_quantity', None),
            ((row(provider=B),), 'no_rows', None),
        ]
        for rows, state, excess in cases:
            with self.subTest(state=state):
                self.terms['providers'] = [self.spec, dict(provider=B, ordered=1, purchased_at=BOUGHT)]
                if state == 'no_rows':
                    self.spec['overuse_alert'] = dict(max_excess_bytes=0)
                    check = self.build(*rows)['providers'][0]['overuse_alert']['invoice_detail']
                else:
                    check = self.alert(*rows, max_excess_bytes=0)['invoice_detail']
                self.assertEqual((check['state'], check['excess_bytes']), (state, excess))
                if excess is None:
                    self.assertEqual((check['bytes'], check['percent']), (None, None))
        del self.spec['usage']
        self.terms['providers'] = [self.spec]
        check = self.alert(row(), max_excess_percent='1')['invoice_detail']
        self.assertEqual(check['state'], 'no_gateway_usage')

    def test_strict_validation(self):
        bad = [{}, [], None, dict(max_excess_bytes=None), dict(max_excess_bytes=-1), dict(max_excess_bytes=True),
               dict(max_excess_bytes=1.0), dict(max_excess_bytes=2**53), dict(max_excess_percent=1.5),
               dict(max_excess_percent='1.555'), dict(max_excess_percent='-1'), dict(max_excess_percent='10001'),
               dict(max_excess_percent=' 1'), dict(max_excess_percent='1e2'), dict(max_excess_percent=False),
               dict(max_excess_percent=''), dict(max_excess_bytes=1, extra=1)]
        for value in bad:
            with self.subTest(value=value):
                self.spec['overuse_alert'] = deepcopy(value)
                with self.assertRaises(audit.Invalid) as caught:
                    self.build()
                self.assertEqual(str(caught.exception), 'invalid_overuse_alert')
        self.assertEqual(self.alert(max_excess_percent='10000', max_excess_bytes=0)['max_excess_percent'], '10000')
        self.assertEqual(self.alert(max_excess_percent='07.50')['max_excess_percent'], '7.5')

    def test_cli_json_and_html(self):
        report, terms = self.home / 'report.json', self.home / 'terms.json'
        report.write_text(json.dumps(self.data))
        self.spec['overuse_alert'] = dict(max_excess_bytes=150_000_000, max_excess_percent='25')
        terms.write_text(json.dumps(self.terms))
        detail = self.home / 'detail.csv'
        detail.write_text(HEADER + row(quantity='1'))
        out, page = self.home / 'audit.json', self.home / 'audit.html'
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = audit.main(['--report', str(report), '--terms', str(terms), '--invoice-csv', str(detail),
                               '--output', str(out), '--html', str(page)])
        self.assertEqual((code, stdout.getvalue(), stderr.getvalue()), (0, '', ''))
        alert = json.loads(out.read_text())['providers'][0]['overuse_alert']
        self.assertEqual((alert['terms_billed']['state'], alert['terms_billed']['bytes'],
                          alert['terms_billed']['percent']), ('exceeded', 'exceeded', 'within'))
        self.assertEqual(alert['invoice_detail']['state'], 'within')
        text = page.read_text(encoding='utf-8')
        for part in ('Порог предупреждения о перерасходе', '150000000 байт или на 25% от шлюза', 'порог превышен',
                     'По детализации', 'в пределах порога'):
            self.assertIn(part, text)
        for word in ('secret', 'Alpha', str(self.home)):
            self.assertNotIn(word, text + out.read_text())
        bad = self.home / 'bad.json'
        self.spec['overuse_alert'] = dict(max_excess_percent=1.5)
        bad.write_text(json.dumps(self.terms))
        stderr = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(stderr):
            self.assertEqual(audit.main(['--report', str(report), '--terms', str(bad)]), 2)
        self.assertEqual(json.loads(stderr.getvalue()), {'error': 'invalid_overuse_alert'})


if __name__ == '__main__':
    unittest.main()
