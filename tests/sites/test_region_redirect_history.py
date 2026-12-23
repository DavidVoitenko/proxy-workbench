"""Analyze scheduled reports with a synthetic browser runner and no sockets."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import os
import stat
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.sites import browser_check
from proxy_workbench.sites.regions import run as region_run
from tests.sites.regions import test_region_run as fixtures


class RegionRedirectHistory(fixtures.BaseCase):
    def schedule(self):
        plan = fixtures._make_plan_doc([('one', 8901, 'DE'), ('two', 8902, 'FR'), ('three', 8903, 'GB')],
                                       limits={'delay_ms': 0})
        planfile = self.write_json('plan.json', plan)
        country_db = self.write_country_db('geo.csv.gz', [('DE', '5.9.10.1'), ('FR', '5.9.10.2'), ('GB', '5.9.10.3')])
        files = [self.tmp / name for name in ('site.json', 'site-02.json', 'site-03.json')]
        runs = iter((False, True, False))

        def scripted_browser(config, run, traces):
            changed = next(runs)

            def visit(port, slot, timeout):
                response = fixtures._ok_slot()
                if slot == 1:
                    path = '/alternate' if changed else '/landing'
                    traces[0].append(dict(path='/checkout', status=302, location=path))
                elif slot == 2:
                    traces[1].append(dict(path='/checkout', status=307 if changed else 301, location='/landing'))
                    if changed:
                        traces[1].append(dict(path='/landing', status=302, location='/end'))
                elif changed:
                    response.update(status='failed', code='http_error')
                    response['http'].update(ok=False, status=404)
                    response['dom'].update(checked=False, ready=False, latency_ms=None)
                return response

            run(visit)

        with patch.object(browser_check, '_default_runner', scripted_browser):
            err = io.StringIO()
            status = region_run.main([
                '--plan', str(planfile), '--country-db', str(country_db), '--runs', '3',
                '--interval-minutes', '15', '--trace-redirects', '--viewport', 'phone',
                '--confirm-owner', plan['domain'], '--output', str(files[0]),
            ], now=fixtures.NOW, sleep=lambda _: None, connect=lambda *_: True,
                fetch=lambda port, *_: (200, f'5.9.10.{port-8900}'.encode()), stderr=err)
            self.assertEqual(status, 1, err.getvalue())
        return files

    def cli(self, files, *options, expected=1):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = entry.main(['region-report', '--compare', *map(str, files), *options])
        self.assertEqual(status, expected, err.getvalue())
        for marker in ('checkout', '/landing', 'alternate', 'site-owner', 'PRIVATE', str(self.tmp), '8901'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertEqual(out.getvalue(), '')
            return json.loads(err.getvalue())['error']
        self.assertEqual(err.getvalue(), '')
        return out.getvalue()

    def test_route_only_extra_hop_changed_final_and_recovery(self):
        files = self.schedule()
        a, b, c = [json.loads(path.read_bytes()) for path in files]
        self.assertEqual(len({r['run_id'] for r in (a, b, c)}), 3)
        self.assertEqual(len({r['page_id'] for r in (a, b, c)}), 1)
        report = json.loads(self.cli(files))
        self.assertEqual(report['page_binding'], 'linked')
        self.assertEqual(report['viewport'], 'phone')
        rows = {r['country']: r for r in report['countries']}
        route = rows['DE']['changes']
        self.assertEqual([r['result'] for r in route], ['different', 'different'])
        self.assertEqual(route[0]['steps'][0], {'step': 1, 'fields': ['to']})
        self.assertEqual(rows['FR']['changes'][0]['steps'][:2],
                         [{'step': 1, 'fields': ['status']}, {'step': 2, 'fields': ['added']}])
        self.assertEqual(rows['FR']['changes'][1]['steps'][1]['fields'], ['removed'])
        self.assertEqual(rows['GB']['changes'][0]['first_different_step'], 'final')
        self.assertEqual(rows['GB']['history'][1]['final']['http_status'], 404)
        self.assertEqual(rows['GB']['history'][1]['final']['break_step'], 1)
        text = self.cli(files, '--format', 'text')
        self.assertIn('final 404 http_error', text)
        self.assertIn('step 2 added', text)
        output = self.tmp / 'comparison.json'
        self.cli([files[0], files[-1]], '--output', str(output), expected=0)
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)
        self.assertFalse(json.loads(output.read_text())['review_required'])
        self.assertEqual(self.cli(files, '--output', str(output), expected=2), 'output_exists')

    def test_missing_redacted_and_conflicting_evidence_cannot_claim_equality(self):
        files = self.schedule()
        first, last = files[0], files[-1]
        after = json.loads(last.read_bytes())
        ports = after['ports']
        ports[0]['browser']['redirects'][0]['location'] = '/[redacted]'
        del ports[1]['browser']['redirects']
        extra = deepcopy(ports[2])
        extra['name'] = 'gb-2'
        extra['browser']['redirects'] = [dict(path='/checkout', status=302, location='/other')]
        ports.append(extra)
        after['totals']['ports'] += 1
        after['countries'][2].update(ports=2, verified_ports=2, open_ports=2, port_names=['gb-main', 'gb-2'])
        report = json.loads(self.cli([first, self.write_json('after.json', after)]))
        self.assertEqual([r['changes'][0]['result'] for r in report['countries']],
                         ['incomplete', 'incomplete', 'ambiguous'])

    def test_rejects_mixed_pages_viewports_tampering_and_unsafe_input(self):
        files = self.schedule()
        first = files[0]
        self.assertEqual(self.cli([first, first], expected=2), 'incompatible_reports')
        with patch('pathlib.Path.expanduser', side_effect=RuntimeError('PRIVATE')):
            self.assertEqual(self.cli(files, expected=2), 'input_missing')
        doc = json.loads(files[-1].read_bytes())
        doc['page_id'] = 'page_' + 'e' * 24
        pair = [first, self.write_json('PRIVATE.json', doc)]
        self.assertEqual(self.cli(pair, expected=2), 'different_pages')
        self.assertEqual(json.loads(self.cli(pair, '--confirm-same-page', expected=0))['page_binding'],
                         'operator_confirmed')
        del doc['sources']['viewport']
        self.write_json('PRIVATE.json', doc)
        self.assertEqual(self.cli(pair, '--confirm-same-page', expected=2), 'incompatible_reports')
        doc['sources']['viewport'] = 'phone'
        for key, value in (('code', 'PRIVATE'), ('http_status', 503), ('tls_verified', False),
                           ('redirects', [dict(path='/start', status=302, location='/token/PRIVATE')])):
            bad = deepcopy(doc)
            bad['ports'][0]['browser'][key] = value
            self.write_json('PRIVATE.json', bad)
            self.assertEqual(self.cli(pair, '--confirm-same-page', expected=2), 'invalid_saved_report')
