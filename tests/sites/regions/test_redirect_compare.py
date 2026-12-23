"""Regional redirect comparison from fictional saved HAR files: offline, no URL in the output."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.sites.regions import redirect_compare as rc
from proxy_workbench.sites.regions import redirect_report as rr
from tests.support.offline_guard import offline_network
from tests.sites.regions.test_redirect_report import SECRETS, SITE, entry, har


class RedirectCompareTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.count = 0

    def file(self, document, raw=None):
        self.count += 1
        path = self.dir / f'region-{self.count}.har'
        path.write_bytes(raw if raw is not None else json.dumps(document).encode())
        return str(path)

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rc.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def compare(self, *regions, extra=(), domain='own-site.invalid', secrets=SECRETS):
        argv = ['--domain', domain, *extra]
        for label, document in regions:
            argv += ['--region', label, self.file(document)]
        code, out, err = self.cli(*argv)
        self.assertEqual(err, '')
        for secret in secrets:
            self.assertNotIn(secret, out.lower())
        return code, json.loads(out)

    def test_two_regions_diff_steps_and_final_host_without_urls(self):
        de = har(entry(f'{SITE}/private-path?token=fixture-secret', 302, location='/de/'),
                 entry(f'{SITE}/de/', 200))
        fr = har(entry(f'{SITE}/private-path?token=fixture-secret', 301, location='https://fr.own-site.invalid/x'),
                 entry('https://fr.own-site.invalid/x', 302, location='/y'),
                 entry('https://fr.own-site.invalid/y', 200))
        code, report = self.compare(('de', de), ('fr', fr))
        self.assertEqual(code, rc.EXIT_PROBLEMS)
        [start] = report['starts']
        self.assertEqual((start['id'], start['method'], start['result'], start['reference']),
                         ('s1', 'GET', 'different', 'de'))
        self.assertEqual(start['regions']['de']['signature'], '302>200')
        self.assertEqual(start['regions']['fr']['signature'], '301>302>200')
        self.assertEqual(start['regions']['de']['final_host'], {'id': 'h1', 'relation': 'start_host'})
        self.assertEqual(start['regions']['fr']['final_host'], {'id': 'h2', 'relation': 'allowed_other'})
        diff = start['differences']['fr']
        self.assertEqual(diff['fields'], ['steps', 'hop_status', 'hop_route', 'final_host', 'final_resource'])
        self.assertEqual((start['regions']['de']['final_resource'], start['regions']['fr']['final_resource']),
                         ('t1', 't2'))
        self.assertEqual(diff['first_different_step'], 1)
        self.assertEqual(start['step_diff'], [
            {'step': 1, 'regions': {'de': 302, 'fr': 301}, 'same': False},
            {'step': 2, 'regions': {'de': None, 'fr': 302}, 'same': False},
            {'step': 'final', 'regions': {'de': 200, 'fr': 200}, 'same': True}])
        totals = report['totals']
        self.assertEqual((totals['starts'], totals['different'], totals['final_host_changes']), (1, 1, 1))
        self.assertEqual(report['regions']['fr']['chains'], 1)

    def test_show_hosts_names_allowed_hosts_but_never_paths_or_outside_hosts(self):
        de = har(entry(f'{SITE}/a?token=fixture-secret', 302, location='https://de.own-site.invalid/p'),
                 entry('https://de.own-site.invalid/p', 200))
        fr = har(entry(f'{SITE}/a?token=fixture-secret', 302,
                       location='https://sso.other-site.invalid/private-path?token=fixture-secret'))
        secrets = [s for s in SECRETS if s not in ('own-site', 'invalid/')]
        code, report = self.compare(('de', de), ('fr', fr), extra=('--show-hosts',), secrets=secrets)
        self.assertTrue(report['host_names_shown'])
        start = report['starts'][0]
        self.assertEqual(start['regions']['de']['final_host'],
                         {'id': 'h1', 'relation': 'allowed_other', 'name': 'de.own-site.invalid'})
        self.assertEqual(start['regions']['fr']['final_host'], {'id': 'h2', 'relation': 'outside'})
        self.assertEqual(start['regions']['fr']['outcome'], 'left_domain')
        text = json.dumps(report)
        for hidden in ('/p', 'private-path', 'other-site', 'shop.own-site'):
            self.assertNotIn(hidden, text)

    def test_identical_regions_are_same_and_exit_clean(self):
        def region(day):
            return har(entry(f'{SITE}/', 301, location='/home', started=f'2026-01-0{day}T00:00:00Z'),
                       entry(f'{SITE}/home', 200, started=f'2026-01-0{day}T00:00:01Z'))
        code, report = self.compare(('de', region(1)), ('fr', region(2)), ('pl', region(3)))
        self.assertEqual(code, rc.EXIT_CLEAN)
        self.assertEqual(report['starts'][0]['result'], 'same')
        self.assertEqual(report['starts'][0]['differences'], {})
        self.assertTrue(all(row['same'] for row in report['starts'][0]['step_diff']))

    def test_break_reasons_are_compared(self):
        de = har(entry(f'{SITE}/a', 302, location='/b'), entry(f'{SITE}/b', 200))
        fr = har(entry(f'{SITE}/a', 302, location='/b'), entry(f'{SITE}/b', 0))
        pl = har(entry(f'{SITE}/a', 302, location='/b'), entry(f'{SITE}/b', 302, location='/a'),
                 entry(f'{SITE}/a', 302, location='/b'))
        code, report = self.compare(('de', de), ('fr', fr), ('pl', pl))
        self.assertEqual(code, rc.EXIT_PROBLEMS)
        start = report['starts'][0]
        self.assertEqual({label: state['break'] for label, state in start['regions'].items()},
                         {'de': None, 'fr': 'no_response', 'pl': 'loop'})
        self.assertIsNone(start['regions']['fr']['final_host'])
        self.assertEqual(start['differences']['fr']['fields'],
                         ['outcome', 'final_status', 'final_host', 'final_resource'])
        self.assertIsNone(start['regions']['fr']['final_resource'])
        self.assertEqual(start['differences']['fr']['first_different_step'], 2)
        self.assertIn('outcome', start['differences']['pl']['fields'])
        self.assertEqual(start['step_diff'][-1]['regions'], {'de': 200, 'fr': 'no_response', 'pl': 'loop'})
        self.assertEqual((report['totals']['break_changes'], report['totals']['starts_with_breaks']), (1, 1))

    def test_same_statuses_but_different_final_page_is_reported_without_path(self):
        de = har(entry(f'{SITE}/', 302, location='/private-path/de/'), entry(f'{SITE}/private-path/de/', 200))
        fr = har(entry(f'{SITE}/', 302, location='/private-path/fr/'), entry(f'{SITE}/private-path/fr/', 200))
        code, report = self.compare(('de', de), ('fr', fr))
        self.assertEqual(code, rc.EXIT_PROBLEMS)
        [start] = report['starts']
        self.assertEqual(start['regions']['de']['signature'], start['regions']['fr']['signature'])
        self.assertEqual(start['differences'], {'fr': {'fields': ['final_resource'], 'first_different_step': None}})
        self.assertTrue(all(row['same'] for row in start['step_diff']))

    def test_start_without_redirect_in_other_region_is_a_zero_step_difference(self):
        de = har(entry(f'{SITE}/', 302, location='/de/'), entry(f'{SITE}/de/', 200))
        fr = har(entry(f'{SITE}/', 200))
        _, report = self.compare(('de', de), ('fr', fr))
        [start] = report['starts']
        self.assertEqual((start['regions']['fr']['steps'], start['regions']['fr']['signature']), (0, '200'))
        self.assertEqual(start['differences']['fr']['fields'], ['steps', 'hop_status', 'hop_route', 'final_resource'])

    def test_different_resources_are_never_merged(self):
        de = har(entry(f'{SITE}/a?x=1', 302, location='/one'), entry(f'{SITE}/one', 200),
                 entry(f'{SITE}/a?x=2', 302, location='/two'), entry(f'{SITE}/two', 200),
                 entry(f'{SITE}/form', 303, method='POST', location='/done'), entry(f'{SITE}/done', 200),
                 entry('http://shop.own-site.invalid/a?x=1', 301, location=f'{SITE}/a?x=1'),
                 entry(f'{SITE}/a?x=1', 302, location='/one'), entry(f'{SITE}/one', 200))
        fr = har(entry(f'{SITE}/a?x=2', 302, location='/two'), entry(f'{SITE}/two', 200),
                 entry(f'{SITE}/form', 200, method='GET'),
                 entry(f'{SITE}/a?x=1/', 302, location='/one'), entry(f'{SITE}/one', 200))
        _, report = self.compare(('de', de), ('fr', fr))
        results = [(row['method'], row['result'], row['not_recorded_in']) for row in report['starts']]
        self.assertEqual(results, [
            ('GET', 'incomplete', ['fr']),   # /a?x=1: fr only has /a?x=1/
            ('GET', 'same', []),             # /a?x=2
            ('POST', 'incomplete', ['fr']),  # POST /form is not GET /form
            ('GET', 'incomplete', ['fr']),   # http:// start differs from https://
            ('GET', 'incomplete', ['de']),   # /a?x=1/ exists only in fr
        ])

    def test_host_case_default_port_and_fragment_still_match(self):
        de = har(entry(f'{SITE}/a#top', 301, location='/b'), entry(f'{SITE}/b', 200))
        fr = har(entry('HTTPS://SHOP.OWN-SITE.invalid:443/a', 301, location='/b'), entry(f'{SITE}/b', 200))
        code, report = self.compare(('de', de), ('fr', fr))
        self.assertEqual(code, rc.EXIT_CLEAN)
        self.assertEqual([row['result'] for row in report['starts']], ['same'])

    def test_repeated_start_with_different_results_is_ambiguous(self):
        de = har(entry(f'{SITE}/', 302, location='/de/'), entry(f'{SITE}/de/', 200),
                 entry(f'{SITE}/', 302, location='/en/'), entry(f'{SITE}/en/', 200),
                 entry(f'{SITE}/same', 301, location='/s'), entry(f'{SITE}/s', 200),
                 entry(f'{SITE}/same', 301, location='/s'), entry(f'{SITE}/s', 200))
        fr = har(entry(f'{SITE}/', 302, location='/fr/'), entry(f'{SITE}/fr/', 200),
                 entry(f'{SITE}/same', 301, location='/s'), entry(f'{SITE}/s', 200))
        code, report = self.compare(('de', de), ('fr', fr))
        self.assertEqual(code, rc.EXIT_PROBLEMS)
        first, second = report['starts']
        self.assertEqual((first['result'], first['ambiguous_in'], first['differences'], first['step_diff']),
                         ('ambiguous', ['de'], {}, []))
        self.assertEqual(first['regions']['de']['occurrences'], 2)
        self.assertEqual(len(first['regions']['de']['variants']), 2)
        self.assertEqual((second['result'], second['regions']['de']['occurrences']), ('same', 2))
        self.assertEqual(report['totals']['ambiguous'], 1)

    def test_baseline_choice(self):
        de = har(entry(f'{SITE}/', 302, location='/de/'), entry(f'{SITE}/de/', 200))
        fr = har(entry(f'{SITE}/', 301, location='/fr/'), entry(f'{SITE}/fr/', 200))
        _, report = self.compare(('de', de), ('fr', fr), extra=('--baseline', 'fr'))
        self.assertEqual(report['baseline'], 'fr')
        self.assertEqual(list(report['starts'][0]['differences']), ['de'])
        code, _, err = self.cli('--domain', 'own-site.invalid', '--baseline', 'xx',
                                '--region', 'de', self.file(de), '--region', 'fr', self.file(fr))
        self.assertEqual(code, rc.EXIT_INPUT)
        self.assertIn('--baseline', err)

    def test_region_count_labels_and_duplicate_inputs_are_refused(self):
        de = har(entry(f'{SITE}/', 302, location='/de/'), entry(f'{SITE}/de/', 200))
        fr = har(entry(f'{SITE}/', 302, location='/fr/'), entry(f'{SITE}/fr/', 200))
        one, two = self.file(de), self.file(fr)
        copy = self.file(de)
        thirteen = []
        for index in range(13):
            thirteen += ['--region', f'r{index}', self.file(har(entry(f'{SITE}/{index}', 200)))]
        cases = (
            (['--region', 'de', one], '2-12 regions'),
            (thirteen, '2-12 regions'),
            (['--region', 'de', one, '--region', 'DE', two], 'label is already used by region 1'),
            (['--region', 'de', one, '--region', 'fr', one], 'same HAR file'),
            (['--region', 'de', one, '--region', 'fr', copy], 'identical to region 1'),
            (['--region', 'bad label!', one, '--region', 'fr', two], 'region label'),
            (['--region', 'de', one, '--region', 'fr', two, '--max-total-bytes', '10'], '--max-total-bytes'),
            (['--region', 'de', one, '--region', 'fr', two, '--max-bytes', '10'], 'larger than --max-bytes'),
            (['--region', 'de', one, '--region', 'fr', str(self.dir / 'absent.har')], 'cannot open'),
            (['--region', 'de', one, '--region', 'fr', two, '--max-steps', '0'], '--max-steps'),
        )
        for argv, expected in cases:
            with self.subTest(expected):
                code, out, err = self.cli('--domain', 'own-site.invalid', *argv)
                self.assertEqual((code, out), (rc.EXIT_INPUT, ''))
                self.assertIn(expected, err)
                self.assertNotIn(str(self.dir), err)

    def test_input_errors_name_the_region_but_not_file_content(self):
        good = self.file(har(entry(f'{SITE}/a', 200)))
        bad = self.file(None, b'{"log": private-body')
        code, _, err = self.cli('--domain', 'own-site.invalid', '--region', 'de', good, '--region', 'fr', bad)
        self.assertEqual(code, rc.EXIT_INPUT)
        self.assertIn('region 2 (fr): the HAR file is not valid JSON', err)
        self.assertNotIn('private-body', err)

    def test_output_file_is_new_private_and_never_overwritten(self):
        de = har(entry(f'{SITE}/a', 301, location='/b'), entry(f'{SITE}/b', 200))
        fr = har(entry(f'{SITE}/a', 302, location='/b'), entry(f'{SITE}/b', 200))
        target = self.dir / 'compare.json'
        argv = ['--domain', 'own-site.invalid', '--region', 'de', self.file(de), '--region', 'fr', self.file(fr),
                '--output', str(target)]
        code, out, err = self.cli(*argv)
        self.assertEqual((code, out, err), (rc.EXIT_PROBLEMS, '', ''))
        self.assertTrue(stat.S_ISREG(target.lstat().st_mode))
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        report = json.loads(target.read_text())
        self.assertEqual(report['kind'], 'redirect_compare')
        before = target.read_bytes()
        code, _, err = self.cli(*argv)
        self.assertEqual(code, rc.EXIT_INPUT)
        self.assertIn('already exists', err)
        self.assertEqual(target.read_bytes(), before)

    def test_text_format(self):
        de = har(entry(f'{SITE}/private-path', 302, location='/de/'), entry(f'{SITE}/de/', 200))
        fr = har(entry(f'{SITE}/private-path', 302, location='https://fr.own-site.invalid/'),
                 entry('https://fr.own-site.invalid/', 200))
        code, out, err = self.cli('--domain', 'own-site.invalid', '--format', 'text',
                                  '--region', 'de', self.file(de), '--region', 'fr', self.file(fr))
        self.assertEqual((code, err), (rc.EXIT_PROBLEMS, ''))
        self.assertIn('s1 GET different: de 302>200 h1/start_host | fr 302>200 h2/allowed_other; '
                      'fr: hop_route, final_host, final_resource (from step 1)', out)
        for secret in SECRETS:
            self.assertNotIn(secret, out.lower())

    def test_redirect_report_output_is_unchanged_by_the_shared_helpers(self):
        domains = ['own-site.invalid']
        entries, _ = rr.parse_entries(
            har(entry(f'{SITE}/a', 301, location='/b'), entry(f'{SITE}/b', 200), entry(f'{SITE}/c', 200)),
            domains, 'x')
        chains, unrelated = rr.analyze_entries(entries, domains)
        self.assertEqual(unrelated, 1)
        self.assertEqual(sorted(chains[0]), ['_start', 'final_status', 'hops', 'issues', 'outcome', 'steps'])

    def test_module_entry_point_runs_offline(self):
        de = self.file(har(entry(f'{SITE}/a', 301, location='/b'), entry(f'{SITE}/b', 200)))
        fr = self.file(har(entry(f'{SITE}/a', 301, location='/b', started='2026-01-01T00:00:00Z'),
                           entry(f'{SITE}/b', 200, started='2026-01-01T00:00:01Z')))
        root = Path(__file__).resolve().parents[3]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (str(root), os.environ.get('PYTHONPATH')))))
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.redirect_compare', '--domain',
                                 'own-site.invalid', '--region', 'de', de, '--region', 'fr', fr],
                                capture_output=True, text=True, env=env, cwd=root, timeout=60)
        self.assertEqual(result.returncode, rc.EXIT_CLEAN, result.stderr)
        self.assertEqual(json.loads(result.stdout)['totals']['same'], 1)

    def test_module_has_no_network_imports(self):
        source = Path(rc.__file__).read_text(encoding='utf-8')
        for name in ('socket', 'http.client', 'urllib.request', 'httpx', 'ssl', 'subprocess'):
            self.assertNotIn(f'import {name}', source)


if __name__ == '__main__':
    unittest.main()
