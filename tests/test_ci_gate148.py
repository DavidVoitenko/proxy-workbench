"""Run the workflow's Python steps on local GitHub job and installer fixtures."""
from contextlib import chdir, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import sys
import tempfile
from textwrap import dedent
import unittest
from unittest.mock import patch


GITHUB = Path(__file__).resolve().parents[1] / '.github'
with patch.object(sys, 'path', [str(GITHUB.parent / 'packaging'), *sys.path]):
    import ci_appimage

MATRIX_SMOKES = {
    'package': ('ubuntu-latest', 'macos-latest', 'windows-latest'),
    'docker-image': ('amd64', 'arm64'),
    'macos-artifact': ('arm64', 'x86_64'),
}
TEST_ROWS = {
    f"{system}-{version.replace('.', '')}-{index}": (system, version, index, count)
    for version in ('3.11', '3.12', '3.14')
    for system, count in (('ubuntu', 2), ('macos', 2), ('windows', 3))
    for index in range(count)
}
MATRIX_RESULTS = {**MATRIX_SMOKES, 'local-mock-unit-tests': tuple(TEST_ROWS)}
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
        for job in JOBS.keys() - {'classify', 'docs-checks', 'pr-ready'}:
            self.assertIn("    needs: classify\n    if: needs.classify.outputs.scope == 'full'", JOBS[job])
        docs = JOBS['docs-checks']
        self.assertIn("    needs: classify\n    if: needs.classify.outputs.scope == 'docs'", docs)
        self.assertIn('    runs-on: ubuntu-latest', docs)
        self.assertIn('--shard-index 0 --shard-count 1', docs)
        self.assertIn("Require Windows launches from this run\n        if: needs.classify.outputs.scope == 'full'", GATE)
        self.assertNotIn('continue-on-error', CI + WINDOWS)
        for job in ('local-mock-unit-tests', 'package', 'macos-artifact', 'docker-image'):
            self.assertIn('fail-fast: false', JOBS[job])
            self.assertIn('matrix:', JOBS[job])
        for os_name in ('ubuntu-latest', 'macos-latest', 'windows-latest'):
            self.assertIn(os_name, JOBS['local-mock-unit-tests'])
            self.assertIn(os_name, JOBS['package'])
        unit = JOBS['local-mock-unit-tests']
        self.assertIn('shard-index: [0, 1]\n        shard-count: [2]', unit)
        self.assertIn("--workers ${{ runner.os == 'Windows' && 3 || 4 }}", unit)
        for version in ('3.11', '3.12', '3.14'):
            for index in range(3):
                self.assertIn(f'windows-latest, python-version: "{version}", shard-index: {index}, shard-count: 3',
                              JOBS['local-mock-unit-tests'])

    def test_each_test_row_exports_only_its_own_runner_outcome(self):
        job = JOBS['local-mock-unit-tests']
        outputs = job.split('    outputs:\n', 1)[1].split('    strategy:', 1)[0]
        names = re.findall(r'^      ([\w-]+):', outputs, re.M)
        self.assertCountEqual(names, TEST_ROWS.keys())
        folded = ' '.join(outputs.split())
        for key, (system, version, index, count) in TEST_ROWS.items():
            with self.subTest(row=key):
                row = (f"matrix.os == '{system}-latest' && matrix.python-version == '{version}' && "
                       f"matrix.shard-index == {index} && matrix.shard-count == {count}")
                self.assertIn(key + ': >- ${{ ' + row + " && steps.tests.outcome || '' }}", folded)
        step = job.split('        id: tests\n', 1)[1].split('      - name:', 1)[0]
        self.assertIn('run: python packaging/run_tests.py --shard-index ${{ matrix.shard-index }} '
                      '--shard-count ${{ matrix.shard-count }}', step)
        self.assertNotIn('steps.tests.outputs', outputs)
        self.assertNotIn('uses:', GATE)
        self.assertIn('    permissions: {}', GATE)

    def test_only_complete_success_passes(self):
        gate = python_step(GATE)
        checks = {name: dict(result='success', outputs=dict.fromkeys(MATRIX_RESULTS.get(name, ()), 'success'))
                  for name in NEEDS}

        checks['classify']['outputs']['scope'] = 'full'
        checks['docs-checks']['result'] = 'skipped'

        def run(results):
            with patch.dict(os.environ, CHECKS=json.dumps(results), GITHUB_EVENT_NAME='merge_group'), redirect_stdout(io.StringIO()):
                exec(gate, {})

        def reject(results):
            with self.assertRaises(SystemExit) as failure:
                run(results)
            self.assertTrue(failure.exception.code)

        run(checks)
        for name in checks:
            for status in ('success', 'failure', 'cancelled', 'skipped', 'unknown', None):
                if status == checks[name]['result']:
                    continue
                with self.subTest(job=name, status=status):
                    reject({**checks, name: {**checks[name], 'result': status}})
            with self.subTest(missing=name):
                reject({key: value for key, value in checks.items() if key != name})

        for name, targets in MATRIX_RESULTS.items():
            for target in targets:
                for status in ('skipped', 'failure', 'cancelled', 'unknown', '', None):
                    with self.subTest(job=name, target=target, status=status):
                        outputs = checks[name]['outputs'].copy()
                        if status is None:
                            del outputs[target]
                        else:
                            outputs[target] = status
                        reject({**checks, name: dict(result='success', outputs=outputs)})

        # Retrying one failed shard can reuse successful rows from an earlier attempt.
        job = 'local-mock-unit-tests'
        rows = checks[job]['outputs'].copy()
        rows['windows-314-3'] = rows.pop('windows-314-2')
        with patch.dict(os.environ, GITHUB_RUN_ATTEMPT='2'):
            reject({**checks, job: dict(result='success', outputs=rows)})
            run(checks)

    def test_docs_route_requires_docs_success_and_only_skips_full_jobs_on_a_pr(self):
        gate = python_step(GATE)
        checks = {name: dict(result='skipped', outputs={}) for name in NEEDS}
        checks['classify'] = dict(result='success', outputs={'scope': 'docs'})
        checks['docs-checks']['result'] = 'success'

        def run(results, event='pull_request'):
            with patch.dict(os.environ, CHECKS=json.dumps(results), GITHUB_EVENT_NAME=event):
                with self.assertRaises(SystemExit) as outcome:
                    exec(gate, {})
                return outcome.exception.code

        self.assertEqual(run(checks), 0)
        for event in ('push', 'merge_group', 'workflow_dispatch'):
            with self.subTest(event=event):
                self.assertNotEqual(run(checks, event), 0)
        for name, result in checks.items():
            for status in ('failure', 'cancelled', 'skipped', 'success', None):
                if status != result['result']:
                    with self.subTest(job=name, status=status):
                        self.assertNotEqual(run({**checks, name: {**result, 'result': status}}), 0)
        for outputs in ({}, {'scope': 'unknown'}, {'scope': 'full'}):
            self.assertNotEqual(run({**checks, 'classify': {**checks['classify'], 'outputs': outputs}}), 0)

    def test_each_native_runner_reports_after_its_own_launch(self):
        for name, targets in MATRIX_SMOKES.items():
            job = JOBS[name]
            for target in targets:
                self.assertIn(target + ': ${{ steps.smoke.outputs.' + target + ' }}', job)
            step = job.split('        id: smoke\n')[1].split('      - name:', 1)[0]
            key = 'os' if name == 'package' else 'arch'
            marker = 'echo "${{ matrix.' + key + ' }}=success" >> "$GITHUB_OUTPUT"'
            commands = {
                'package': ['packaging/smoke.py "$INSTALLED"', 'packaging/smoke.py python -m proxy_workbench'],
                'docker-image': ['packaging/build_linux_appimage.py --appimage', '--runtime-sha256',
                                 'packaging/ci_appimage.py "$image" "$receipt"'],
                'macos-artifact': ['packaging/verify_release.py', 'ditto -x -k', 'app="$extracted/',
                                   'binary="$app/Contents/MacOS/', 'codesign --verify --deep --strict',
                                   'packaging/smoke.py "$binary"', 'packaging/verify_https.py "$binary"'],
            }
            positions = [step.index(cmd) for cmd in [*commands[name], marker]]
            self.assertEqual(positions, sorted(positions))
        for runtime in ('x86_64', 'aarch64'):
            self.assertRegex(JOBS['docker-image'], rf'runtime: {runtime}\s+sha256: [0-9a-f]{{64}}\n')
        self.assertNotIn('packaging/proxy-workbench.spec', CI)
        self.assertIn('packaging/smoke.py dist/proxy-workbench-cli.exe', WINDOWS)
        self.assertIn('packaging/locale_coverage.py --strict', JOBS['accessibility'])
        self.assertNotIn('node --check', JOBS['local-mock-unit-tests'])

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


class AppImageAcceptanceTests(unittest.TestCase):
    def test_only_the_frozen_native_image_from_the_receipt_can_run(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / 'test.AppImage'
            image.write_bytes(b'local sample')
            build = dict(format='AppImage type 2', python_bundled=True, arch=platform.machine(),
                         sha256=hashlib.sha256(image.read_bytes()).hexdigest())
            ci_appimage.check_build(image, build)
            for change in (dict(format='AppDir'), dict(python_bundled=False), dict(arch='other')):
                with self.assertRaises(ValueError):
                    ci_appimage.check_build(image, {**build, **change})
            image.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                ci_appimage.check_build(image, build)

    def test_require_the_sibling_profile_and_an_offline_frozen_resource_check(self):
        profile = Path('Test.AppImage.profile')
        layout = dict(mode='portable', root=str(profile), data=str(profile / 'data'))
        paths = dict(layout=layout, frozen=True, writable=True)
        doctor = dict(ok=True, internet_checked=False, checks=[dict(name='resources', ok=True, detail='frozen')])
        ci_appimage.check_reports(profile, paths, doctor)
        for change in (dict(frozen=False), dict(writable=False), dict(layout=dict(layout, root='/elsewhere'))):
            with self.assertRaises(ValueError):
                ci_appimage.check_reports(profile, {**paths, **change}, doctor)
        for change in (dict(ok=False), dict(internet_checked=True), dict(checks=[]),
                       dict(checks=[dict(name='resources', ok=True, detail='source')])):
            with self.assertRaises(ValueError):
                ci_appimage.check_reports(profile, paths, {**doctor, **change})
