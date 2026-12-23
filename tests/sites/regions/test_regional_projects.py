"""Playwright projects artifact for regional QA. Fake echoes only; Node runs the adapter offline."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

from proxy_workbench.sites.regions import qa as region_qa, projects as regional_projects
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3]
ADAPTER = ROOT / 'examples' / 'regional-qa.cjs'
ECHO = 'https://echo.example.test/ip'
NOW = 1_800_000_000
# Synthetic DB-IP rows for the tests only.
GEOIP_CSV = '5.9.0.0,5.9.255.255,DE\n23.0.0.0,23.0.0.255,US\n'
PROFILE = {'schema': 1, 'host': '127.0.0.1', 'ports': [
    {'name': 'de', 'port': 8901, 'country': 'DE'},
    {'name': 'us', 'port': 8902, 'country': 'US'}]}


class FakeEcho:
    def __init__(self, answers):
        self.answers = {port: list(items) for port, items in answers.items()}
        self.calls = []

    def __call__(self, port, url, timeout):
        self.calls.append(port)
        return self.answers[port].pop(0)


def fake_verifier(echo, open_ports=(8901, 8902)):
    """The real RegionVerifier with injected transport, as the CLI would build it."""
    def factory(entries, **kwargs):
        kwargs.pop('cafile')
        return region_qa.RegionVerifier(entries, fetch=echo, connect=lambda port, timeout: port in open_ports,
                                        **kwargs)
    return factory


class Base(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.home / 'qa.json').write_text(json.dumps(PROFILE), encoding='utf-8')
        (self.home / 'geo.csv').write_text(GEOIP_CSV, encoding='utf-8')
        self.out = self.home / 'regional-projects.json'

    def cli(self, echo, *extra, open_ports=(8901, 8902), profile='qa.json'):
        stdout = io.StringIO()
        argv = ['--profile', str(self.home / profile), '--echo', ECHO, '--geoip', str(self.home / 'geo.csv'),
                '--out', str(self.out), *extra]
        code = regional_projects.main(argv, now=NOW, verifier=fake_verifier(echo, open_ports), stdout=stdout)
        return code, stdout.getvalue()

    def artifact(self):
        return json.loads(self.out.read_text(encoding='utf-8'))


class BuildTests(Base):
    def test_only_verified_ports_become_projects_and_skips_keep_reasons(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(403, b'')]})
        code, output = self.cli(echo)
        self.assertEqual(code, 0)
        doc = self.artifact()
        self.assertEqual(doc['projects'], [{'name': 'de', 'country': 'DE', 'port': 8901}])
        self.assertEqual(doc['skipped'], [{'name': 'us', 'country': 'US', 'reason': 'echo_blocked'}])
        self.assertEqual((doc['schema'], doc['kind'], doc['generated_at'], doc['max_age_seconds'],
                          doc['strict'], doc['error']),
                         (1, regional_projects.KIND, NOW, 3600, False, None))
        text = self.out.read_text(encoding='utf-8')
        for secret in ('5.9.1.2', 'echo.example.test', 'http', '@', 'password'):
            self.assertNotIn(secret, text)
        self.assertIn('regional projects: 1 ready, 1 skipped', output)
        self.assertIn('skip  us US: echo_blocked', output)
        self.assertIn('DB-IP', output)
        self.assertEqual(echo.calls, [8901, 8902])

    def test_strict_fails_on_any_skip_and_records_strict(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(200, b'5.9.7.7')]})
        code, output = self.cli(echo, '--strict')
        self.assertEqual(code, 1)
        doc = self.artifact()
        self.assertTrue(doc['strict'])
        self.assertEqual(doc['skipped'][0]['reason'], 'country_mismatch')
        self.assertIn('FAILED: --strict', output)
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(200, b'23.0.0.9')]})
        self.assertEqual(self.cli(echo, '--strict')[0], 0)
        self.assertEqual(len(self.artifact()['projects']), 2)

    def test_no_verified_port_fails_even_without_strict(self):
        code, output = self.cli(FakeEcho({}), open_ports=())
        self.assertEqual(code, 1)
        doc = self.artifact()
        self.assertEqual(doc['projects'], [])
        self.assertEqual({row['reason'] for row in doc['skipped']}, {'port_closed'})
        self.assertIn('FAILED: no verified port', output)

    def test_profile_error_replaces_an_older_fresh_artifact(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(200, b'23.0.0.9')]})
        self.assertEqual(self.cli(echo)[0], 0)
        bad = dict(PROFILE, host='0.0.0.0')
        (self.home / 'bad.json').write_text(json.dumps(bad), encoding='utf-8')
        code, output = self.cli(FakeEcho({}), profile='bad.json')
        self.assertEqual(code, 1)
        doc = self.artifact()
        self.assertEqual((doc['error'], doc['projects'], doc['skipped']), ('host_not_loopback', [], []))
        self.assertIn('error: host_not_loopback', output)

    def test_missing_geoip_contacts_nothing(self):
        (self.home / 'geo.csv').unlink()
        echo = FakeEcho({})
        self.assertEqual(self.cli(echo)[0], 1)
        self.assertEqual({row['reason'] for row in self.artifact()['skipped']}, {'geoip_missing'})
        self.assertEqual(echo.calls, [])

    def test_group_ports_cross_check(self):
        (self.home / 'group-ports.json').write_text(json.dumps({'schema': 1, 'groups': [
            {'port': 8901, 'country': 'DE'}]}), encoding='utf-8')
        echo = FakeEcho({8901: [(200, b'5.9.1.2')]})
        self.assertEqual(self.cli(echo, '--data', str(self.home))[0], 0)
        self.assertEqual(self.artifact()['skipped'], [{'name': 'us', 'country': 'US',
                                                       'reason': 'port_not_in_group_ports'}])

    def test_unexpected_failure_invalidates_artifact_and_surfaces(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(200, b'23.0.0.9')]})
        self.cli(echo)

        def broken(entries, **kwargs):
            raise RuntimeError('boom')
        argv = ['--profile', str(self.home / 'qa.json'), '--echo', ECHO, '--geoip', str(self.home / 'geo.csv'),
                '--out', str(self.out)]
        with self.assertRaises(RuntimeError):
            regional_projects.main(argv, now=NOW, verifier=broken, stdout=io.StringIO())
        self.assertEqual((self.artifact()['error'], self.artifact()['projects']), ('verification_failed', []))
        self.assertEqual(sorted(p.name for p in self.home.iterdir()),
                         ['geo.csv', 'qa.json', 'regional-projects.json'])

    def test_bad_arguments_and_symlink_output(self):
        target = self.home / 'elsewhere.json'
        target.write_text('{}', encoding='utf-8')
        self.out.symlink_to(target)
        for extra in ((), ('--max-age', '10')):
            with self.subTest(extra=extra), self.assertRaises(SystemExit) as caught, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.cli(FakeEcho({}), *extra)
            self.assertEqual(caught.exception.code, 2)
        self.assertEqual(target.read_text(encoding='utf-8'), '{}')
        with self.assertRaises(region_qa.RegionQAError):
            regional_projects.write(self.out, {})

    def test_build_accepts_only_verifier_results(self):
        with self.assertRaises(TypeError):
            regional_projects.build([{'name': 'de', 'port': 8901, 'country': 'DE'}])
        for age in (59, 86401, True, 600.0):
            with self.subTest(age=age), self.assertRaises(region_qa.RegionQAError):
                regional_projects.build((), max_age=age)


NODE_HARNESS = r"""
const adapter = require(process.argv[1]);
const cases = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const out = cases.map(([file, options]) => {
  try {
    return { ok: true, projects: adapter.regionalProjects(file, { log: null, ...options }) };
  } catch (error) {
    return { ok: false, code: error.code, name: error.name };
  }
});
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class AdapterTests(Base):
    def write(self, name, doc):
        path = self.home / name
        path.write_text(json.dumps(doc) if not isinstance(doc, str) else doc, encoding='utf-8')
        return str(path)

    def run_cases(self, cases):
        done = subprocess.run(['node', '-e', NODE_HARNESS, str(ADAPTER)], input=json.dumps(cases),
                              capture_output=True, text=True, timeout=60, check=True)
        return json.loads(done.stdout)

    def doc(self, **changes):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(429, b'')]})
        self.cli(echo)
        return {**self.artifact(), **changes}

    def test_projects_use_only_loopback_proxy(self):
        good = self.write('good.json', self.doc())
        (result,) = self.run_cases([[good, {'now': NOW * 1000}]])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['projects'], [{
            'name': 'region-de-DE',
            'use': {'proxy': {'server': 'http://127.0.0.1:8901'}},
            'metadata': {'regionQa': {'name': 'de', 'country': 'DE', 'port': 8901}}}])

    def test_base_project_is_kept_but_cannot_set_proxy(self):
        good = self.write('good.json', self.doc())
        base = {'testDir': './regional', 'use': {'baseURL': 'https://shop.your-site.example'}}
        ok, refused = self.run_cases([[good, {'now': NOW * 1000, 'project': base}],
                                      [good, {'now': NOW * 1000, 'project': {'use': {'proxy': {'server': 'x'}}}}]])
        self.assertEqual(ok['projects'][0]['testDir'], './regional')
        self.assertEqual(ok['projects'][0]['use'], {'baseURL': 'https://shop.your-site.example',
                                                    'proxy': {'server': 'http://127.0.0.1:8901'}})
        self.assertEqual(refused['code'], 'invalid_option')

    def test_refusals(self):
        now = NOW * 1000
        doc = self.doc()
        project = doc['projects'][0]
        cases = {
            'stale': ([self.write('a.json', doc), {'now': now + 3601_000}], 'artifact_stale'),
            'lowered_age': ([self.write('a.json', doc), {'now': now + 120_000, 'maxAgeSeconds': 60}],
                            'artifact_stale'),
            'future': ([self.write('b.json', doc), {'now': now - 3600_000}], 'artifact_from_future'),
            'empty': ([self.write('c.json', dict(doc, projects=[])), {'now': now}], 'no_verified_ports'),
            'error': ([self.write('d.json', dict(doc, projects=[], error='host_not_loopback')), {'now': now}],
                      'host_not_loopback'),
            'strict_doc': ([self.write('e.json', dict(doc, strict=True)), {'now': now}], 'unverified_ports'),
            'strict_option': ([self.write('f.json', doc), {'now': now, 'strict': True}], 'unverified_ports'),
            'extra_key': ([self.write('g.json', dict(doc, echo_url=ECHO)), {'now': now}], 'invalid_schema'),
            'url_in_project': ([self.write('h.json', dict(doc, projects=[dict(project, url='http://1.2.3.4:80')])),
                                {'now': now}], 'invalid_schema'),
            'port_string': ([self.write('i.json', dict(doc, projects=[dict(project, port='8901')])),
                             {'now': now}], 'invalid_schema'),
            'port_range': ([self.write('j.json', dict(doc, projects=[dict(project, port=70000)])),
                            {'now': now}], 'invalid_schema'),
            'duplicate': ([self.write('k.json', dict(doc, projects=[project, dict(project, name='de2')])),
                           {'now': now}], 'invalid_schema'),
            'name': ([self.write('l.json', dict(doc, projects=[dict(project, name='de:pass@x')])),
                      {'now': now}], 'invalid_schema'),
            'attribution': ([self.write('p.json', dict(doc, attribution='https://db-ip.com')), {'now': now}],
                            'invalid_schema'),
            'kind': ([self.write('m.json', dict(doc, kind='other')), {'now': now}], 'invalid_schema'),
            'skip_ok': ([self.write('n.json', dict(doc, skipped=[dict(doc['skipped'][0], reason='ok')])),
                         {'now': now}], 'invalid_schema'),
            'broken_json': ([self.write('o.json', '{broken'), {'now': now}], 'invalid_schema'),
            'missing': ([str(self.home / 'none.json'), {'now': now}], 'artifact_missing'),
        }
        link = self.home / 'link.json'
        link.symlink_to(self.home / 'a.json')
        cases['symlink'] = ([str(link), {'now': now}], 'artifact_missing')
        names = list(cases)
        results = self.run_cases([cases[name][0] for name in names])
        for name, result in zip(names, results):
            with self.subTest(case=name):
                self.assertFalse(result['ok'], result)
                self.assertEqual((result['name'], result['code']), ('RegionalProjectsError', cases[name][1]))

    def test_command_line_precheck_exit_codes(self):
        empty = self.write('empty.json', dict(self.doc(), projects=[], generated_at=int(time.time())))
        done = subprocess.run(['node', str(ADAPTER), empty], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 1)
        self.assertIn('no_verified_ports', done.stderr)
        self.assertIn('us US: echo_blocked', done.stderr)
        done = subprocess.run(['node', str(ADAPTER)], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 1)
        self.assertIn('usage', done.stderr)


if __name__ == '__main__':
    unittest.main()
