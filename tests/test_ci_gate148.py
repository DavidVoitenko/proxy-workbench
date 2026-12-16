"""Run the workflow's Python steps on local GitHub job and installer fixtures."""
from contextlib import chdir, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import tempfile
from textwrap import dedent
import unittest
from unittest.mock import patch


GITHUB = Path(__file__).resolve().parents[1] / '.github'
CI = (GITHUB / 'workflows/ci.yml').read_text(encoding='utf-8')
WINDOWS = (GITHUB / 'workflows/windows.yml').read_text(encoding='utf-8')
JOBS = dict(re.findall(r'^  ([a-zA-Z0-9_-]+):\n(.*?)(?=^  [a-zA-Z0-9_-]+:\n|\Z)',
                       CI.split('jobs:\n', 1)[1], re.M | re.S))
GATE = JOBS['pr-ready']
NEEDS = re.findall(r'^      - ([a-zA-Z0-9_-]+)$', GATE.split('    if:', 1)[0], re.M)


def python_step(job):
    """Use the embedded script, without requiring a YAML package on every OS."""
    script, = re.findall(r'^        shell: python\n        run: \|\n((?:          .*\n|\n)+)', job, re.M)
    return compile(dedent(script), '<workflow>', 'exec')


class CIGateTests(unittest.TestCase):
    def test_all_jobs_and_platforms_are_required_for_pr_and_queue(self):
        self.assertIn('  pull_request:\n  merge_group:\n    types: [checks_requested]', CI)
        self.assertCountEqual(NEEDS, JOBS.keys() - {'pr-ready'})
        self.assertIn('    if: ${{ always() }}', GATE)
        self.assertIn('CHECKS: ${{ toJSON(needs) }}', GATE)
        self.assertIn('if: ${{ cancelled() }}\n        run: exit 1', GATE)
        self.assertNotIn('continue-on-error', CI + WINDOWS)
        for job in ('local-mock-unit-tests', 'package', 'macos-artifact', 'docker-image'):
            self.assertIn('fail-fast: false', JOBS[job])
            self.assertIn('matrix:', JOBS[job])
        for os_name in ('ubuntu-latest', 'macos-latest', 'windows-latest'):
            self.assertIn(os_name, JOBS['local-mock-unit-tests'])
            self.assertIn(os_name, JOBS['package'])
        for version in ('3.11', '3.12', '3.14'):
            for index in range(3):
                self.assertIn(f'windows-latest, python-version: "{version}", shard-index: {index}, shard-count: 3',
                              JOBS['local-mock-unit-tests'])

    def test_only_complete_success_passes(self):
        gate = python_step(GATE)
        checks = {name: {'result': 'success', 'outputs': {}} for name in NEEDS}

        def run(results):
            with patch.dict(os.environ, CHECKS=json.dumps(results)), redirect_stdout(io.StringIO()):
                exec(gate, {})

        def reject(results):
            with self.assertRaises(SystemExit) as failure:
                run(results)
            self.assertTrue(failure.exception.code)

        run(checks)
        for name in checks:
            for status in ('failure', 'cancelled', 'skipped', 'unknown', None):
                with self.subTest(job=name, status=status):
                    reject({**checks, name: {'result': status}})
            with self.subTest(missing=name):
                reject({key: value for key, value in checks.items() if key != name})

    def test_single_native_installer_build_and_verified_manifest(self):
        self.assertEqual(CI.count('uses: ./.github/workflows/windows.yml'), 1)
        self.assertIn('  workflow_call:', WINDOWS)
        self.assertIn("    tags: ['v*']", WINDOWS)
        self.assertIn('  workflow_dispatch:', WINDOWS)
        for extra in ('  pull_request:', '  merge_group:', '    branches:'):
            self.assertNotIn(extra, WINDOWS)
        self.assertIn('runs-on: windows-2022', WINDOWS)
        self.assertEqual((CI + WINDOWS).count('packaging/build_windows.py --dist dist --installer'), 1)
        self.assertLess(WINDOWS.index('Require the Windows installer'),
                        WINDOWS.index('python packaging/verify_release.py'))
        installer = python_step(WINDOWS)
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            Path('dist').mkdir()
            path = Path('dist/proxy-workbench-1.0-windows-x64.manifest.json')
            setup = 'proxy-workbench-1.0-windows-x64-setup.exe'

            def run(built, name):
                manifest = dict(version='1.0', installer=dict(built=built), artifacts=[dict(name=name)])
                path.write_text(json.dumps(manifest), encoding='utf-8')
                exec(installer, {})

            run(True, setup)
            for built, name in ((False, setup), ('true', setup), (True, 'proxy-workbench-cli.exe')):
                with self.subTest(built=built, name=name):
                    with self.assertRaises(SystemExit) as failure:
                        run(built, name)
                    self.assertTrue(failure.exception.code)

    def test_import_only_targets_main_and_the_actual_actions_names(self):
        ruleset = json.loads((GITHUB / 'rulesets/main-ci.json').read_text(encoding='utf-8'))
        self.assertEqual(ruleset['target'], 'branch')
        self.assertEqual(ruleset['enforcement'], 'disabled')
        self.assertEqual(ruleset['conditions'], {'ref_name': {'include': ['refs/heads/main'], 'exclude': []}})
        self.assertEqual(ruleset['bypass_actors'], [])
        rule, = ruleset['rules']
        self.assertEqual(rule['type'], 'required_status_checks')

        def job_name(job):
            return re.search(r'^    name: (.+)$', job, re.M).group(1)

        contexts = [job_name(GATE), job_name(JOBS['windows-artifact']) + ' / ' + job_name(WINDOWS)]
        self.assertCountEqual(rule['parameters']['required_status_checks'],
                              [dict(context=name, integration_id=15368) for name in contexts])
