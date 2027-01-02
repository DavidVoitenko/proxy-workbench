"""Offline redirect report from fictional HAR 1.2 files: no network, no URL in the output."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.sites.regions import redirect_report as rr
from tests.support.offline_guard import offline_network


SITE = 'https://shop.own-site.invalid'
SECRETS = ('own-site', 'other-site', 'private-path', 'token=', 'fixture-cookie', 'fixture-secret',
           'private-body', '192.0.2.', '2001:db8', 'x-private-header', 'invalid/')


def entry(url, status, *, location=None, redirect_url='', method='GET', started=None, extra_headers=()):
    headers = [{'name': 'X-Private-Header', 'value': 'fixture-secret'}, *extra_headers]
    if location is not None:
        headers.append({'name': 'Location', 'value': location})
    item = {
        'request': {'method': method, 'url': url, 'httpVersion': 'HTTP/1.1',
                    'headers': [{'name': 'Cookie', 'value': 'session=fixture-cookie'}],
                    'cookies': [{'name': 'session', 'value': 'fixture-cookie'}], 'queryString': [],
                    'headersSize': -1, 'bodySize': 0},
        'response': {'status': status, 'statusText': '', 'httpVersion': 'HTTP/1.1', 'headers': headers,
                     'cookies': [], 'content': {'size': 12, 'mimeType': 'text/html', 'text': 'private-body'},
                     'redirectURL': redirect_url, 'headersSize': -1, 'bodySize': 12},
        'cache': {}, 'timings': {'send': 0, 'wait': 1, 'receive': 0}, 'time': 1,
        'serverIPAddress': '192.0.2.10',
    }
    if started is not None:
        item['startedDateTime'] = started
    return item


def har(*entries, version='1.2'):
    return {'log': {'version': version, 'creator': {'name': 'fixture', 'version': '1'}, 'entries': list(entries)}}


class RedirectReportTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.count = 0

    def file(self, document, raw=None):
        self.count += 1
        path = self.dir / f'run-{self.count}.har'
        path.write_bytes(raw if raw is not None else json.dumps(document).encode())
        return str(path)

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rr.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def report(self, *documents, domain='own-site.invalid', extra=()):
        argv = ['--domain', domain, *extra]
        for region, document in documents:
            argv += ['--run', region, self.file(document)]
        code, out, err = self.cli(*argv)
        self.assertEqual(err, '')
        for secret in SECRETS:
            self.assertNotIn(secret, out.lower())
        return code, json.loads(out)

    def single(self, *entries, **kwargs):
        code, report = self.report(('de', har(*entries)), **kwargs)
        return code, report['runs'][0]

    def test_relative_and_absolute_chain_ends_at_final_status(self):
        code, run = self.single(
            entry(f'{SITE}/private-path?token=fixture-secret', 301, location='/private-path/'),
            entry(f'{SITE}/private-path/', 302, location=f'{SITE}/private-path/de#frag'),
            entry(f'{SITE}/private-path/de', 200),
            entry(f'{SITE}/static/app.css', 200))
        self.assertEqual(code, rr.EXIT_CLEAN)
        [chain] = run['chains']
        self.assertEqual(chain['outcome'], 'final')
        self.assertEqual(chain['final_status'], 200)
        self.assertEqual(chain['signature'], '301>302>200')
        self.assertEqual([hop['location'] for hop in chain['hops']], ['relative', 'absolute'])
        self.assertEqual(run['summary']['unrelated'], 1)
        self.assertEqual(run['summary']['in_scope'], 4)

    def test_redirect_url_field_is_used_without_location_header(self):
        _, run = self.single(entry(f'{SITE}/a', 308, redirect_url='b'), entry(f'{SITE}/b', 204))
        self.assertEqual(run['chains'][0]['signature'], '308>204')
        self.assertEqual(run['chains'][0]['hops'][0]['location'], 'relative')

    def test_default_port_case_and_fragment_are_normalized(self):
        _, run = self.single(entry(f'{SITE}/a', 301, location='HTTPS://SHOP.Own-Site.invalid:443/b#x'),
                             entry(f'{SITE}/b', 200))
        self.assertEqual(run['chains'][0]['outcome'], 'final')
        self.assertEqual(run['chains'][0]['hops'][0]['host'], 'same')

    def test_only_listed_redirect_statuses_are_followed(self):
        _, run = self.single(entry(f'{SITE}/a', 304, location='/b'), entry(f'{SITE}/c', 300, location='/b'),
                             entry(f'{SITE}/b', 200))
        self.assertEqual(run['chains'], [])
        self.assertEqual(run['summary']['unrelated'], 3)

    def test_loop_is_detected(self):
        code, run = self.single(
            entry(f'{SITE}/a', 302, location='/b'), entry(f'{SITE}/b', 302, location='/a'),
            entry(f'{SITE}/a', 302, location='/b'), entry(f'{SITE}/b', 302, location='/a'))
        self.assertEqual(code, rr.EXIT_PROBLEMS)
        [chain] = run['chains']
        self.assertEqual(chain['outcome'], 'loop')
        self.assertEqual(chain['steps'], 2)
        self.assertEqual(run['summary']['unrelated'], 0)

    def test_self_redirect_is_a_loop(self):
        _, run = self.single(entry(f'{SITE}/a', 307, location='/a'))
        self.assertEqual(run['chains'][0]['outcome'], 'loop')

    def test_a_form_that_returns_to_its_own_page_is_no_loop(self):
        code, run = self.single(entry(f'{SITE}/form', 303, method='POST', location='/form'),
                                entry(f'{SITE}/form', 200, method='GET'))
        self.assertEqual(code, rr.EXIT_CLEAN)
        self.assertEqual([(chain['outcome'], chain['final_status']) for chain in run['chains']], [('final', 200)])
        code, run = self.single(entry(f'{SITE}/form', 303, method='POST', location='/form'),
                                entry(f'{SITE}/form', 302, method='GET', location='/form'),
                                entry(f'{SITE}/form', 302, method='GET', location='/form'))
        self.assertEqual((code, [chain['outcome'] for chain in run['chains']]), (rr.EXIT_PROBLEMS, ['loop']))

    def test_step_limit(self):
        entries = [entry(f'{SITE}/s{i}', 301, location=f'/s{i + 1}') for i in range(4)] + [entry(f'{SITE}/s4', 200)]
        code, report = self.report(('de', har(*entries)), extra=('--max-steps', '3'))
        self.assertEqual(code, rr.EXIT_PROBLEMS)
        chain = report['runs'][0]['chains'][0]
        self.assertEqual((chain['outcome'], chain['steps']), ('step_limit', 3))
        _, report = self.report(('de', har(*entries)), extra=('--max-steps', '4'))
        self.assertEqual(report['runs'][0]['chains'][0]['signature'], '301>301>301>301>200')

    def test_missing_target_missing_location_and_no_response(self):
        _, run = self.single(
            entry(f'{SITE}/gone', 301, location='/never-requested'),
            entry(f'{SITE}/nolocation', 302),
            entry(f'{SITE}/aborted', 303, location='/next'), entry(f'{SITE}/next', 0),
            entry(f'{SITE}/bad', 302, location='javascript:alert(1)'))
        outcomes = [chain['outcome'] for chain in run['chains']]
        self.assertEqual(outcomes, ['target_not_observed', 'missing_location', 'no_response', 'invalid_location'])
        self.assertEqual(run['summary']['problem_chains'], 4)

    def test_target_must_be_a_later_request(self):
        _, run = self.single(entry(f'{SITE}/b', 200), entry(f'{SITE}/a', 301, location='/b'))
        self.assertEqual(run['chains'][0]['outcome'], 'target_not_observed')
        self.assertEqual(run['summary']['unrelated'], 1)

    def test_timestamps_reorder_entries(self):
        _, run = self.single(entry(f'{SITE}/b', 200, started='2026-01-01T00:00:02.000Z'),
                             entry(f'{SITE}/a', 301, location='/b', started='2026-01-01T00:00:01.000Z'))
        self.assertEqual(run['chains'][0]['outcome'], 'final')

    def test_leaving_the_allowed_domain_stops_and_counts_out_of_scope(self):
        code, run = self.single(
            entry(f'{SITE}/login', 302, location='https://sso.other-site.invalid/private-path?token=fixture-secret'),
            entry('https://sso.other-site.invalid/private-path?token=fixture-secret', 302,
                  location=f'{SITE}/back'),
            entry(f'{SITE}/back', 200),
            entry('https://cdn.own-site.invalid/x.js', 200),
            entry('data:text/plain,private-body', 200))
        self.assertEqual(code, rr.EXIT_CLEAN)
        # The hop back from the outside host is not in scope, so /back is no chain start.
        [chain] = run['chains']
        self.assertEqual((chain['outcome'], chain['hops'][0]['host']), ('left_domain', 'outside'))
        self.assertEqual(chain['signature'], '302>left_domain')
        summary = run['summary']
        self.assertEqual((summary['out_of_scope'], summary['not_http'], summary['in_scope']), (1, 1, 3))
        self.assertEqual(summary['unrelated'], 2)

    def test_subdomain_hop_and_https_downgrade(self):
        code, run = self.single(entry(f'{SITE}/a', 301, location='http://www.own-site.invalid/a'),
                                entry('http://www.own-site.invalid/a', 200))
        self.assertEqual(code, rr.EXIT_PROBLEMS)
        chain = run['chains'][0]
        self.assertEqual(chain['hops'][0]['host'], 'allowed_other')
        self.assertEqual(chain['hops'][0]['scheme'], 'downgrade')
        self.assertEqual(chain['issues'], ['https_downgrade'])
        self.assertEqual(chain['outcome'], 'final')

    def test_method_preservation_and_final_error(self):
        _, run = self.single(entry(f'{SITE}/form', 307, method='POST', location='/form2'),
                             entry(f'{SITE}/form2', 404, method='GET'))
        self.assertEqual(run['chains'][0]['issues'], ['method_not_preserved', 'final_error_status'])

    def test_regions_are_grouped_and_patterns_compared(self):
        de = har(entry(f'{SITE}/', 302, location='/de/'), entry(f'{SITE}/de/', 200))
        fr = har(entry(f'{SITE}/', 302, location='/fr/'), entry(f'{SITE}/fr/', 200))
        fr_missing = har(entry(f'{SITE}/', 302, location='/fr/'))
        code, report = self.report(('de', de), ('fr', fr), ('fr', fr_missing), ('de', de))
        self.assertEqual(code, rr.EXIT_PROBLEMS)
        self.assertEqual(report['regions']['de']['runs'], 2)
        self.assertEqual(report['regions']['fr']['outcomes'], {'final': 1, 'target_not_observed': 1})
        [pattern] = report['patterns']
        self.assertEqual(pattern['regions'], {'de': ['302>200'], 'fr': ['302>200', '302>target_not_observed']})
        self.assertTrue(pattern['regions']['de'])
        self.assertTrue(pattern['consistent'] is False)
        self.assertEqual(report['totals']['inconsistent_patterns'], 1)

    def test_identical_regions_are_consistent_and_exit_clean(self):
        de = har(entry(f'{SITE}/', 302, location='/home'), entry(f'{SITE}/home', 200))
        only_de = har(entry(f'{SITE}/x', 301, location='/home'), entry(f'{SITE}/home', 200))
        code, report = self.report(('de', de), ('fr', de), ('de', only_de))
        self.assertEqual(code, rr.EXIT_CLEAN)
        first, second = report['patterns']
        self.assertTrue(first['consistent'])
        self.assertEqual(second['not_seen_in'], ['fr'])

    def test_malformed_entries_are_counted(self):
        _, run = self.single({'request': {}}, 'x', entry(f'{SITE}/a', 200),
                             {'request': {'url': f'{SITE}/z'}, 'response': {'status': '301'}})
        self.assertEqual(run['summary']['malformed'], 3)

    def test_unlabeled_input_and_output_file(self):
        target = self.dir / 'report.json'
        path = self.file(har(entry(f'{SITE}/a', 301, location='/b'), entry(f'{SITE}/b', 200)))
        code, out, err = self.cli('--domain', 'own-site.invalid', '--input', path, '--output', str(target))
        self.assertEqual((code, out, err), (rr.EXIT_CLEAN, '', ''))
        report = json.loads(target.read_text())
        self.assertEqual(list(report['regions']), ['unlabeled'])
        code, _, err = self.cli('--domain', 'own-site.invalid', '--input', path, '--output', str(target))
        self.assertEqual(code, rr.EXIT_INPUT)
        self.assertIn('already exists', err)

    def test_input_errors_are_clear_and_contain_no_file_content(self):
        cases = {
            'not valid JSON': b'{"log": private-body',
            'not a HAR file': b'[]',
            'unsupported HAR version': json.dumps(har(version='0.9')).encode(),
            'must be a list': b'{"log": {"version": "1.2", "entries": {}}}',
            'is empty': b'  ',
            'not UTF-8': b'\xff\xfe\x00private-body',
        }
        for expected, raw in cases.items():
            with self.subTest(expected):
                code, out, err = self.cli('--domain', 'own-site.invalid', '--run', 'de', self.file(None, raw))
                self.assertEqual((code, out), (rr.EXIT_INPUT, ''))
                self.assertIn(expected, err)
                self.assertIn('run r1 (de)', err)
                self.assertNotIn('private-body', err)
                self.assertNotIn(str(self.dir), err)
        big = self.file(har(entry(f'{SITE}/a', 200)))
        code, _, err = self.cli('--domain', 'own-site.invalid', '--input', big, '--max-bytes', '10')
        self.assertEqual(code, rr.EXIT_INPUT)
        self.assertIn('larger than --max-bytes', err)
        for argv, expected in (
                (['--input', str(self.dir / 'absent.har')], 'cannot open'),
                (['--input', str(self.dir)], 'cannot open the HAR file' if os.name == 'nt' else 'not a regular file'),
                ([], 'at least one local HAR'),
                (['--run', 'bad label!', big], 'region label'),
                (['--input', big, '--max-steps', '0'], '--max-steps'),
        ):
            with self.subTest(argv):
                code, _, err = self.cli('--domain', 'own-site.invalid', *argv)
                self.assertEqual(code, rr.EXIT_INPUT)
                self.assertIn(expected, err)

    def test_domain_validation(self):
        for value in ('https://own-site.invalid', '*.own-site.invalid', '192.0.2.1', 'own-site.invalid/x',
                      'own-site.invalid:443', '', '-bad.invalid', '::1'):
            with self.subTest(value):
                with self.assertRaises(rr.InputError):
                    rr.normalize_domain(value)
        self.assertEqual(rr.normalize_domain('Own-Site.Invalid.'), 'own-site.invalid')
        self.assertEqual(rr.normalize_domain('bücher.invalid'), 'xn--bcher-kva.invalid')

    def test_domain_suffix_does_not_match_lookalike_hosts(self):
        self.assertTrue(rr.host_allowed('a.own-site.invalid', ['own-site.invalid']))
        self.assertFalse(rr.host_allowed('evilown-site.invalid', ['own-site.invalid']))
        _, run = self.single(entry('https://evilown-site.invalid/a', 301, location='/b'))
        self.assertEqual((run['chains'], run['summary']['out_of_scope']), ([], 1))

    def test_module_entry_point_runs_offline(self):
        path = self.file(har(entry(f'{SITE}/a', 301, location='/b'), entry(f'{SITE}/b', 200)))
        root = Path(__file__).resolve().parents[3]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (str(root), os.environ.get('PYTHONPATH')))))
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.redirect_report', '--domain',
                                 'own-site.invalid', '--run', 'de', path],
                                capture_output=True, text=True, env=env, cwd=root, timeout=60)
        self.assertEqual(result.returncode, rr.EXIT_CLEAN, result.stderr)
        self.assertEqual(json.loads(result.stdout)['totals']['chains'], 1)

    def test_module_has_no_network_imports(self):
        source = Path(rr.__file__).read_text(encoding='utf-8')
        for name in ('socket', 'http.client', 'urllib.request', 'httpx', 'ssl', 'subprocess'):
            self.assertNotIn(f'import {name}', source)


if __name__ == '__main__':
    unittest.main()
