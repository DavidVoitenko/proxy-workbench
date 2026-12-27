"""Run the workflow's Python steps on local GitHub job, Git and installer fixtures."""
from collections import Counter
from contextlib import chdir, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
from textwrap import dedent
import tomllib
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

from tests.project.test_test_runner import cases, runner


GITHUB = Path(__file__).resolve().parents[2] / '.github'
with patch.object(sys, 'path', [str(GITHUB.parent / 'packaging'), *sys.path]):
    import ci_appimage

MATRIX_SMOKES = {
    'package': ('ubuntu-latest', 'macos-15-intel', 'windows-latest'),
    'docker-image': ('amd64', 'arm64'),
    'macos-artifact': ('x86_64',),
}
PYTHONS = ('3.11', '3.12', '3.14')
# Test jobs per system and Python version. GitHub drops Apple silicon macOS
# jobs when arm64 capacity is exhausted, and Intel Macs are few. So a PR runs the newest
# Python in thirds on Intel Macs, and nightly.yml runs all three versions.
CI_PASSES = {**{('ubuntu', version): 2 for version in PYTHONS}, ('macos', '3.14'): 3,
             **{('windows', version): 3 for version in PYTHONS}}
NIGHTLY_PASSES = {**{('macos', version): 3 for version in PYTHONS}, ('ubuntu', '3.14'): 2, ('windows', '3.14'): 3}
TEST_ROWS = {
    f"{system}-{version.replace('.', '')}-{index}": (system, version, index, count)
    for (system, version), count in CI_PASSES.items() for index in range(count)
}
MATRIX_RESULTS = {**MATRIX_SMOKES, 'local-mock-unit-tests': tuple(TEST_ROWS)}
CI = (GITHUB / 'workflows/ci.yml').read_text(encoding='utf-8')
NIGHTLY = (GITHUB / 'workflows/nightly.yml').read_text(encoding='utf-8')
WINDOWS = (GITHUB / 'workflows/windows.yml').read_text(encoding='utf-8')


def jobs_of(workflow):
    return dict(re.findall(r'^  ([a-zA-Z0-9_-]+):\n(.*?)(?=^  [a-zA-Z0-9_-]+:\n|\Z)',
                           workflow.split('\njobs:\n', 1)[1], re.M | re.S))


JOBS = jobs_of(CI)
GATE = JOBS['pr-ready']
NEEDS = re.findall(r'^      - ([a-zA-Z0-9_-]+)$', GATE.split('    if:', 1)[0], re.M)


def python_step(job):
    """Use the embedded script, without requiring a YAML package on every OS."""
    script, = re.findall(r'^        shell: python\n        run: \|\n((?:          .*\n|\n)+)', job, re.M)
    return compile(dedent(script), '<workflow>', 'exec')


def matrix_rows(job):
    """Read every test row. A line this does not understand is an error, never a skipped row."""
    lines = [line.strip() for line in re.search(r'^      matrix:\n((?:        .*\n)+)', job, re.M)[1].splitlines()]
    head, *rows = [line for line in lines if not line.startswith('#')]
    if head != 'include:':
        raise AssertionError(f'Unexpected matrix: {head}')
    pattern = r'- \{os: (\w+)-(?:latest|15-intel), python-version: "([\d.]+)", shard-index: (\d+), shard-count: (\d+)\}'
    return [(system, version, int(index), int(count))
            for system, version, index, count in (re.fullmatch(pattern, row).groups() for row in rows)]


def green_checks():
    """What GitHub passes to PR ready after a full run without problems."""
    checks = {name: dict(result='success', outputs=dict.fromkeys(MATRIX_RESULTS.get(name, ()), 'success'))
              for name in NEEDS}
    for name in MATRIX_SMOKES:
        checks[name]['outputs'].update({'outcome-' + target: 'success' for target in MATRIX_SMOKES[name]})
    checks['classify']['outputs']['scope'] = 'full'
    checks['docs-checks']['result'] = 'skipped'
    return checks


def run_step(step, checks, event='merge_group', MACOS_TESTED='', SKIP_ARM64='', ATTEMPT='1'):
    """Return the exit code or message and the log of an embedded gate."""
    log = io.StringIO()
    with patch.dict(os.environ, CHECKS=json.dumps(checks), GITHUB_EVENT_NAME=event,
                    MACOS_TESTED=MACOS_TESTED, SKIP_ARM64=SKIP_ARM64,
                    ATTEMPT=ATTEMPT), redirect_stdout(log):
        try:
            exec(step, {})
        except SystemExit as outcome:
            return outcome.code, log.getvalue()
    return 0, log.getvalue()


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
        for os_name in ('ubuntu-latest', 'macos-15-intel', 'windows-latest'):
            self.assertIn(os_name, JOBS['package'])
        unit = JOBS['local-mock-unit-tests']
        self.assertCountEqual(matrix_rows(unit), TEST_ROWS.values())
        self.assertIn("--workers ${{ runner.os == 'Windows' && 3 || 4 }}", unit)

    def test_a_pr_spends_the_few_macs_on_the_newest_python_only(self):
        project = tomllib.loads((GITHUB.parent / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        versions = {system: sorted({row[1] for row in TEST_ROWS.values() if row[0] == system},
                                   key=lambda version: tuple(map(int, version.split('.'))))
                    for system in ('ubuntu', 'macos', 'windows')}
        self.assertEqual(versions['ubuntu'], list(PYTHONS))
        self.assertEqual(versions['windows'], list(PYTHONS))
        self.assertEqual(versions['macos'], [PYTHONS[-1]], 'the older ones run at night')
        self.assertEqual(project['requires-python'], '>=' + PYTHONS[0])
        self.assertEqual([row for row in matrix_rows(JOBS['local-mock-unit-tests']) if row[0] == 'macos'],
                         [('macos', PYTHONS[-1], index, 3) for index in range(3)])

    def test_only_a_pr_cancels_its_own_running_checks(self):
        block = CI.split('\nconcurrency:\n', 1)[1].split('\n\n', 1)[0]
        self.assertEqual(block, "  group: ci-${{ github.ref }}\n"
                                "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}")
        # A job-level group could still cancel a job of the running main checks.
        self.assertEqual(CI.count('concurrency:'), 1)

    def test_each_test_row_exports_only_its_own_runner_outcome(self):
        job = JOBS['local-mock-unit-tests']
        outputs = job.split('    outputs:\n', 1)[1].split('    strategy:', 1)[0]
        names = re.findall(r'^      ([\w-]+):', outputs, re.M)
        self.assertCountEqual(names, TEST_ROWS.keys())
        folded = ' '.join(outputs.split())
        for key, (system, version, index, count) in TEST_ROWS.items():
            with self.subTest(row=key):
                os_name = 'macos-15-intel' if system == 'macos' else f'{system}-latest'
                row = (f"matrix.os == '{os_name}' && matrix.python-version == '{version}' && "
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
        checks = green_checks()

        def run(results):
            self.assertEqual(run_step(gate, results)[0], 0)

        def reject(results):
            self.assertTrue(run_step(gate, results)[0])

        run(checks)
        for name in checks:
            for status in ('success', 'failure', 'cancelled', 'abandoned', 'skipped', 'unknown', None):
                if status == checks[name]['result']:
                    continue
                with self.subTest(job=name, status=status):
                    reject({**checks, name: {**checks[name], 'result': status}})
            with self.subTest(missing=name):
                reject({key: value for key, value in checks.items() if key != name})

        for name, targets in MATRIX_RESULTS.items():
            for target in targets:
                for status in ('skipped', 'failure', 'cancelled', 'abandoned', 'unknown', '', None):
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

    def test_a_job_without_a_machine_is_not_reported_as_a_failed_test(self):
        gate = python_step(GATE)
        unit, package = 'local-mock-unit-tests', 'package'

        def lose(checks, job, target):
            # Taken from the log of run 50954640477: the job is "abandoned" and
            # the row that never started exports nothing at all.
            checks[job]['result'] = 'abandoned'
            for key in (target, 'outcome-' + target):
                checks[job]['outputs'].pop(key, None)

        checks = green_checks()
        lose(checks, unit, 'macos-314-0')
        lose(checks, package, 'macos-15-intel')
        code, log = run_step(gate, checks)
        self.assertRegex(code, r'^GitHub gave no machine, so these checks never started: '
                               r'local-mock-unit-tests/macos-314-0, package/macos-15-intel\. .*Re-run failed jobs')
        self.assertNotIn('did not succeed', code)
        self.assertRegex(log, r'(?m)^::warning title=GitHub gave no machine::Not a test failure\. .*macos-314-0')
        self.assertNotIn('::error', log)

        # A missing machine must not hide the row whose tests really failed.
        checks[unit]['outputs']['windows-314-1'] = 'failure'
        checks[package]['outputs'].pop('ubuntu-latest')
        checks[package]['outputs']['outcome-ubuntu-latest'] = 'failure'
        code, log = run_step(gate, checks)
        failed, lost = code.split('\n')
        self.assertEqual(failed, 'Required CI checks did not succeed: '
                                 'local-mock-unit-tests/windows-314-1, package/ubuntu-latest')
        self.assertIn('never started: local-mock-unit-tests/macos-314-0, package/macos-15-intel.', lost)
        self.assertRegex(log, r'(?m)^::error title=CI checks failed::.*windows-314-1')

        # A job without rows, the reusable Windows workflow and the first job.
        for name in ('client-matrix', 'windows-artifact', 'classify'):
            checks = green_checks()
            checks[name] = dict(result='abandoned', outputs={})
            with self.subTest(job=name):
                self.assertRegex(run_step(gate, checks)[0], rf'^GitHub gave no machine.* never started: {name}\b')
        # One result stands for several Windows jobs, so do not acquit them all.
        self.assertGreater(len(jobs_of(WINDOWS)), 1)
        checks = green_checks()
        checks['windows-artifact'] = dict(result='abandoned', outputs={})
        self.assertIn('another may have failed', run_step(gate, checks)[0])

    def test_a_cancelled_run_and_a_broken_setup_keep_their_own_reason(self):
        gate = python_step(GATE)
        checks = green_checks()
        checks['local-mock-unit-tests'] = dict(result='cancelled', outputs=dict(
            checks['local-mock-unit-tests']['outputs'], **{'windows-311-2': 'cancelled'}))
        del checks['local-mock-unit-tests']['outputs']['macos-314-0']
        checks['client-matrix'] = dict(result='cancelled', outputs={})
        code, log = run_step(gate, checks)
        self.assertRegex(code, '^Stopped before the end by a newer commit, a manual cancel or the time limit: ')
        for name in ('macos-314-0', 'windows-311-2', 'client-matrix'):
            self.assertIn(name, code)
        self.assertNotIn('no machine', code + log)
        self.assertNotIn('\n', code)

        # The runner started, but pip failed and the test step was skipped.
        checks = green_checks()
        checks['local-mock-unit-tests']['result'] = 'failure'
        checks['local-mock-unit-tests']['outputs']['ubuntu-312-1'] = 'skipped'
        self.assertEqual(run_step(gate, checks)[0],
                         'Required CI checks did not succeed: local-mock-unit-tests/ubuntu-312-1')

        # Every row passed, but a later step of the job did not.
        checks = green_checks()
        checks['macos-artifact']['result'] = 'failure'
        self.assertEqual(run_step(gate, checks)[0], 'Required CI checks did not succeed: macos-artifact')

    def test_docs_route_requires_docs_success_and_only_skips_full_jobs_on_a_pr_or_main(self):
        gate = python_step(GATE)
        checks = {name: dict(result='skipped', outputs={}) for name in NEEDS}
        checks['classify'] = dict(result='success', outputs={'scope': 'docs'})
        checks['docs-checks']['result'] = 'success'

        def run(results, event='pull_request'):
            return run_step(gate, results, event)[0]

        self.assertIn('  push:\n    branches:\n      - main\n  pull_request:\n', CI)
        self.assertEqual(run(checks), 0)
        self.assertEqual(run(checks, 'push'), 0)
        for event in ('merge_group', 'workflow_dispatch', 'schedule'):
            with self.subTest(event=event):
                self.assertNotEqual(run(checks, event), 0)
        for name, result in checks.items():
            for status in ('failure', 'cancelled', 'abandoned', 'skipped', 'success', None):
                if status != result['result']:
                    with self.subTest(job=name, status=status):
                        self.assertNotEqual(run({**checks, name: {**result, 'result': status}}), 0)
        for outputs in ({}, {'scope': 'unknown'}, {'scope': 'full'}):
            self.assertNotEqual(run({**checks, 'classify': {**checks['classify'], 'outputs': outputs}}), 0)
        self.assertRegex(run({**checks, 'docs-checks': dict(result='abandoned', outputs={})}), '^GitHub gave no machine')

    def test_each_native_runner_reports_after_its_own_launch(self):
        for name, targets in MATRIX_SMOKES.items():
            job = JOBS[name]
            key = 'os' if name == 'package' else 'arch'
            for target in targets:
                self.assertIn(target + ': ${{ steps.smoke.outputs.' + target + ' }}', job)
                # The outcome only explains a missing report, it never replaces one.
                self.assertIn(f"      outcome-{target}: ${{{{ matrix.{key} == '{target}' "
                              "&& steps.smoke.outcome || '' }}\n", job)
            step = job.split('        id: smoke\n')[1].split('      - name:', 1)[0]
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

        # Only the final job reports on every PR. The Windows build is skipped for documentation,
        # and GitHub then never creates "Windows desktop / Windows x64 artifact" (run 51032230967).
        self.assertEqual(rule['parameters']['required_status_checks'],
                         [dict(context=job_name(GATE), integration_id=15368)])
        self.assertIn('      - windows-artifact\n', GATE)


class ScopeTests(unittest.TestCase):
    """Run the classify step against a real repository and a local list of CI runs."""

    GREEN = {'docs/a.md': 'a', 'docs/b.md': 'b', 'README.md': 'r', 'CHANGELOG.md': 'c', 'app.py': '1'}
    PROSE = {
        'guide': {'docs/a.md': 'new'},
        'root files': {'CHANGELOG.md': 'new', 'README.md': 'new', 'README.uk.md': 'new', 'docs/deep/new.md': 'new'},
        'integration': {'integrations/n8n/README.md': 'new', 'integrations/ha/app/CHANGELOG.md': 'new'},
        'deleted guide': {'docs/a.md': None},
    }
    CODE = {
        'python': {'app.py': '2'},
        'guide and python': {'docs/a.md': 'new', 'app.py': '2'},
        'workflow': {'.github/workflows/ci.yml': 'on: push'},
        'script in docs': {'docs/conf.py': 'x'},
        'yaml in docs': {'docs/site.yml': 'x'},
        'readme script': {'README.py': 'x'},
        'readme yaml': {'README.md.yml': 'x'},
        'readme folder': {'README.new.md/run.py': 'x'},
        'changelog yaml': {'CHANGELOG.yml': 'x'},
        'other changelog': {'proxy_workbench/CHANGELOG.md': 'x'},
        'packaged readme': {'proxy_workbench/README.md': 'x'},
        'gallery readme': {'examples/gallery/README.md': 'x'},
        'integration code': {'integrations/n8n/index.js': 'x'},
        'missing readme': {'README.md': None},
        'code moved to docs': {'app.py': None, 'docs/app.md': '1'},
        'symlink': {'docs/link.md': ('120000', '../app.py')},
        'mode': {'docs/a.md': ('100755', 'a')},
        'nothing': {},
    }

    @classmethod
    def setUpClass(cls):
        cls.repo = cls.enterClassContext(tempfile.TemporaryDirectory())
        cls.enterClassContext(patch.dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull))
        for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE'):
            os.environ.pop(name, None)
        cls.stream, cls.names = [], {}
        cls.commit('green', cls.GREEN)
        for name, files in {**cls.PROSE, **cls.CODE}.items():
            cls.commit(name, files, 'green')
        cls.commit('guide after python', {'docs/b.md': 'new'}, 'python')
        cls.commit('merged', {'docs/a.md': 'new'}, 'python', 'guide')
        cls.commit('merged with extra', {'docs/a.md': 'new', 'app.py': '3'}, 'python', 'guide')
        cls.commit('merged code', {'app.py': '2'}, 'guide', 'python')
        cls.git('init', '--bare', '--quiet')
        cls.git('fast-import', '--quiet', '--export-marks=marks', input=b''.join(cls.stream))
        marks = dict(line.split() for line in (Path(cls.repo) / 'marks').read_text().splitlines())
        cls.sha = {name: marks[f':{mark}'] for name, mark in cls.names.items()}
        cls.step = python_step(JOBS['classify'])

    @classmethod
    def git(cls, *args, **options):
        subprocess.run(('git', *args), cwd=cls.repo, check=True, timeout=30, **options)

    @classmethod
    def commit(cls, name, files, *parents):
        mark = cls.names[name] = len(cls.names) + 1
        out = [f'commit refs/heads/c{mark}\nmark :{mark}\ncommitter T <t@example.invalid> {mark} +0000\ndata 1\nx\n']
        out += [f'{word} :{cls.names[parent]}\n' for word, parent in zip(('from', 'merge'), parents)]
        for path, value in files.items():
            mode, data = value if isinstance(value, tuple) else ('100644', value)
            out.append(f'D {path}\n' if data is None else f'M {mode} inline {path}\ndata {len(data)}\n{data}\n')
        cls.stream.append(''.join(out).encode())

    def classify(self, event, head, *, base='', pr='', ref='refs/heads/main', runs=()):
        """Return the scope and the requested API addresses. Runs go newest first, as GitHub sends them."""
        asked = []

        def api(request, timeout):
            self.assertLessEqual(timeout, 30)
            self.assertEqual(request.get_header('Authorization'), 'Bearer fixture')
            asked.append(request.full_url)
            if isinstance(runs, Exception):
                raise runs
            if isinstance(runs, bytes):
                return io.BytesIO(runs)
            wanted = dict(parse_qsl(urlsplit(request.full_url).query))
            found = [run for run in runs if run['head_branch'] == wanted['branch'] and run['event'] == wanted['event']
                     and wanted['status'] == run['conclusion']]
            return io.BytesIO(json.dumps(dict(workflow_runs=found[:int(wanted['per_page'])])).encode())

        output = Path(self.repo) / 'output'
        output.write_text('')
        env = dict(GITHUB_EVENT_NAME=event, GITHUB_REF=ref, GITHUB_SHA=self.sha.get(head, head),
                   BASE_SHA=self.sha.get(base, base), HEAD_SHA=self.sha.get(pr, pr), GITHUB_OUTPUT=str(output),
                   GITHUB_API_URL='https://api.example.invalid', GITHUB_REPOSITORY='owner/project', GH_TOKEN='fixture')
        with chdir(self.repo), patch.dict(os.environ, env), redirect_stdout(io.StringIO()), \
                patch('urllib.request.urlopen', side_effect=api):
            exec(self.step, {})
        scope, = re.fullmatch(r'scope=(\w+)\n', output.read_text()).groups()
        return scope, asked

    def run_of(self, name, conclusion='success', branch='main', event='push'):
        return dict(head_sha=self.sha.get(name, name), head_branch=branch, event=event, conclusion=conclusion)

    def test_a_push_to_main_with_prose_only_takes_the_short_path(self):
        self.assertRegex(
            JOBS['classify'],
            r"        if: github\.event_name == 'pull_request' \|\| github\.event_name == 'push'\n"
            r'        uses: actions/checkout@[0-9a-f]{40}  # v\d+\.\d+\.\d+\n'
            r'        with:\n          fetch-depth: 0\n          persist-credentials: false\n',
        )
        self.assertIn('      actions: read ', JOBS['classify'])
        for scope, changes in (('docs', self.PROSE), ('full', self.CODE)):
            for name in changes:
                with self.subTest(change=name):
                    found, asked = self.classify('push', name, runs=[self.run_of('green')])
                    self.assertEqual(found, scope)
                    self.assertEqual([urlsplit(url).path for url in asked],
                                     ['/repos/owner/project/actions/workflows/ci.yml/runs'])

    def test_prose_never_hides_code_that_has_no_green_run_on_main(self):
        green = self.run_of('green')
        after = 'guide after python'
        for conclusion in ('failure', 'cancelled', None):
            with self.subTest(code=conclusion):
                runs = [self.run_of('python', conclusion), green]
                self.assertEqual(self.classify('push', after, runs=runs)[0], 'full')
        self.assertEqual(self.classify('push', after, runs=[self.run_of('python'), green])[0], 'docs')
        # The run of a fork's own "main" branch, or of a PR, proves nothing.
        for run in (self.run_of('python', event='pull_request'), self.run_of('python', branch='topic')):
            self.assertEqual(self.classify('push', after, runs=[run, green])[0], 'full')
        # History was rewritten: the green commit is no longer an ancestor.
        self.assertEqual(self.classify('push', 'guide', runs=[self.run_of('deleted guide')])[0], 'full')

    def test_an_unclear_answer_means_full_ci(self):
        for runs in ((), OSError('offline'), TimeoutError(), b'', b'[]', b'{}', b'{"workflow_runs": [{}]}',
                     b'{"workflow_runs": null}', [self.run_of('--output=x')], [self.run_of('0' * 40)],
                     json.dumps(dict(workflow_runs=[self.run_of('green', 'failure')])).encode()):
            with self.subTest(runs=runs):
                self.assertEqual(self.classify('push', 'guide', runs=runs)[0], 'full')
        for event, ref in (('merge_group', 'refs/heads/gh-readonly-queue/main/pr-1'), ('push', 'refs/heads/topic'),
                           ('workflow_dispatch', 'refs/heads/main'), ('schedule', 'refs/heads/main')):
            with self.subTest(event=event, ref=ref):
                self.assertEqual(self.classify(event, 'guide', ref=ref, runs=[self.run_of('green')]), ('full', []))

    def test_a_pr_is_judged_by_its_changes_and_by_the_merge_that_is_tested(self):
        ref = 'refs/pull/1/merge'

        def scope(base, pr, merged):
            found, asked = self.classify('pull_request', merged, base=base, pr=pr, ref=ref)
            self.assertEqual(asked, [])
            return found

        self.assertEqual(scope('python', 'guide', 'merged'), 'docs')
        self.assertEqual(scope('python', 'guide', 'merged with extra'), 'full')
        self.assertEqual(scope('guide', 'python', 'merged code'), 'full')
        self.assertEqual(scope('green', 'guide', 'merged'), 'full')
        self.assertEqual(scope('python', 'guide', 'guide'), 'full')
        self.assertEqual(scope('', '', 'merged'), 'full')


class NightlyTests(unittest.TestCase):
    def setUp(self):
        self.jobs = jobs_of(NIGHTLY)
        shared = self.jobs['macos-tests'].split('    steps: &test-steps\n', 1)[1]
        self.unit = {name: self.jobs[name].replace('    steps: &test-steps\n', '    steps:\n')
                     .replace('    steps: *test-steps\n', '    steps:\n' + shared)
                     for name in ('macos-tests', 'linux-windows-tests')}

    def suite(self):
        tests = []
        for index in range(240):
            def scenario():
                pass
            scenario.__name__ = f'scenario_{index}'
            tests.append(unittest.FunctionTestCase(scenario))
        return unittest.TestSuite(tests)

    def check_passes(self, rows, expected):
        """Send a sample suite through the real sharder with the rows and workers of a workflow."""
        passes = {}
        for system, version, index, count in rows:
            passes.setdefault((system, version), []).append((index, count))
        self.assertEqual({key: len(shards) for key, shards in passes.items()}, expected)
        once = Counter(case.id() for case in cases(self.suite()))
        for (system, version), shards in passes.items():
            with self.subTest(system=system, python=version):
                workers = 3 if system == 'windows' else 4
                ran = Counter(case.id() for index, count in shards
                              for part, total in runner.worker_shards(index, count, workers)
                              for case in cases(runner.shard_suite(self.suite(), part, total)))
                self.assertEqual(ran, once)

    def test_every_test_runs_on_every_system_at_least_nightly(self):
        self.assertRegex(NIGHTLY, r"(?m)^on:\n  schedule:\n    - cron: '\d+ \d+ \* \* \*'\n")
        rows = [row for job in self.unit.values() for row in matrix_rows(job)]
        self.check_passes(rows, NIGHTLY_PASSES)
        self.assertEqual({system for system, _ in NIGHTLY_PASSES}, {'ubuntu', 'macos', 'windows'})
        self.assertEqual({version for system, version in NIGHTLY_PASSES if system == 'macos'}, set(PYTHONS))
        self.check_passes(matrix_rows(JOBS['local-mock-unit-tests']), CI_PASSES)
        # Whatever a PR leaves out must come back at night.
        self.assertLessEqual({(system, version) for system in ('ubuntu', 'macos', 'windows') for version in PYTHONS},
                             CI_PASSES.keys() | NIGHTLY_PASSES.keys())

    def test_nightly_rows_run_the_unfiltered_suite_of_ci(self):
        def command(job):
            step = job.split('      - name: Run local mock unit tests\n', 1)[1].split('      - name:', 1)[0]
            return [line for line in step.splitlines() if line.strip() and not line.strip().startswith(('#', 'id:'))]

        expected = command(JOBS['local-mock-unit-tests'])
        self.assertEqual(expected[-1], '        run: python packaging/run_tests.py --shard-index '
                                       '${{ matrix.shard-index }} --shard-count ${{ matrix.shard-count }} '
                                       "--workers ${{ runner.os == 'Windows' && 3 || 4 }}")
        for name, job in self.unit.items():
            with self.subTest(job=name):
                self.assertEqual(command(job), expected)
                self.assertIn('    runs-on: ${{ matrix.os }}\n', job)
                self.assertIn('      fail-fast: false\n', job)
                own_mac = '    if: ${{ inputs.macos-tested != github.sha }}\n'
                self.assertEqual(own_mac in job, name == 'macos-tests')
                self.assertNotRegex(job.replace(own_mac, ''), r'(?m)^ +(if|continue-on-error|exclude|needs):')
        # Discovery enters packages only. A test file elsewhere would never run.
        tests = GITHUB.parent / 'tests'
        lost = [path for path in tests.rglob('test*.py')
                if not all((folder / '__init__.py').is_file() for folder in path.parents
                           if folder != tests and folder.is_relative_to(tests))]
        self.assertEqual(lost, [])

    def test_nightly_can_only_read_and_can_block_a_release(self):
        self.assertRegex(NIGHTLY, r'\n  workflow_dispatch:\n  workflow_call:\n    inputs:\n      macos-tested:\n(?:        .+\n)+'
                                  r'      skip-arm64:\n(?:        .+\n)+\npermissions:\n  contents: read\n\n')
        self.assertRegex(NIGHTLY, r'\n      skip-arm64:\n        description: .+\n        type: boolean\n        default: false\n')
        self.assertIn('  cancel-in-progress: false\n', NIGHTLY)
        # A manual run must not hold back or replace the waiting tests of a release.
        self.assertIn("  group: nightly-tests-${{ github.event_name == 'schedule' && 'schedule' || github.run_id }}\n",
                      NIGHTLY)
        self.assertEqual(NIGHTLY.count('concurrency:'), 1)
        for word in ('secrets.', 'write', 'pull_request'):
            self.assertNotIn(word, NIGHTLY)
        self.assertIn('      max-parallel: 5\n', self.jobs['macos-tests'])

    def test_an_incomplete_night_is_red_and_names_the_reason(self):
        job = self.jobs['nightly-ready']
        self.assertCountEqual(re.findall(r'^      - ([\w-]+)$', job.split('    if:', 1)[0], re.M),
                              self.jobs.keys() - {'nightly-ready'})
        self.assertIn('    if: ${{ always() }}\n', job)
        self.assertIn('    permissions: {}\n', job)
        gate = python_step(job)
        good = {name: dict(result='success', outputs={}) for name in (*self.unit, 'macos-arm64-artifact')}
        self.assertEqual(run_step(gate, good, event='schedule')[0], 0)
        for name in good:
            for status, reason in (('abandoned', 'GitHub gave no machine'), ('failure', 'a row failed'),
                                   ('cancelled', 'stopped before the end'), ('skipped', 'skipped'), (None, 'None')):
                with self.subTest(job=name, status=status):
                    code = run_step(gate, {**good, name: dict(result=status, outputs={})}, event='schedule')[0]
                    self.assertIn(f'{name}: {reason}', code)
            self.assertTrue(run_step(gate, {key: value for key, value in good.items() if key != name}, event='schedule')[0])

    def test_macos_arm64_app_runs_nightly_and_is_skipped_only_for_releases(self):
        arm = self.jobs['macos-arm64-artifact']
        self.assertIn('    runs-on: macos-15\n', arm)
        self.assertIn('    if: ${{ !inputs.skip-arm64 }}\n', arm)
        self.assertNotIn('workflow_call', arm)
        self.assertNotIn('workflow_call', self.jobs['nightly-ready'])
        for required in ('packaging/build_macos.py --dist dist --arch arm64 --no-dmg --no-tray',
                         'packaging/verify_release.py', 'packaging/smoke.py "$binary"',
                         'packaging/verify_https.py "$binary"', '/usr/bin/sandbox-exec'):
            self.assertIn(required, arm)
        gate = python_step(self.jobs['nightly-ready'])
        base = {name: dict(result='success', outputs={}) for name in (*self.unit, 'macos-arm64-artifact')}
        skipped = {**base, 'macos-arm64-artifact': dict(result='skipped', outputs={})}
        for event in ('push', 'workflow_dispatch'):
            with self.subTest(caller_event=event):
                self.assertEqual(run_step(gate, skipped, event=event, SKIP_ARM64='1')[0], 0)
        for event in ('schedule', 'workflow_dispatch', 'push'):
            with self.subTest(event=event):
                self.assertIn('macos-arm64-artifact: skipped', run_step(gate, skipped, event=event, SKIP_ARM64='')[0])
        for bad in ('failure', 'abandoned', 'cancelled'):
            with self.subTest(status=bad):
                broken = {**base, 'macos-arm64-artifact': dict(result=bad, outputs={})}
                self.assertIn('macos-arm64-artifact', run_step(gate, broken, event='push', SKIP_ARM64='1')[0])

    def test_the_mac_rows_are_left_out_only_for_a_commit_that_the_owner_has_tested(self):
        gate = python_step(self.jobs['nightly-ready'])
        checks = {'macos-tests': dict(result='skipped', outputs={}),
                  'linux-windows-tests': dict(result='success', outputs={}),
                  'macos-arm64-artifact': dict(result='skipped', outputs={})}
        self.assertEqual(run_step(gate, checks, event='push', MACOS_TESTED='a' * 40, SKIP_ARM64='1')[0], 0)
        self.assertIn('macos-tests: skipped', run_step(gate, checks, event='push', SKIP_ARM64='1')[0])
        for name, result in (('macos-tests', 'failure'), ('macos-tests', 'cancelled'), ('linux-windows-tests', 'skipped')):
            broken = {**checks, name: dict(result=result, outputs={})}
            self.assertIn(name, run_step(gate, broken, event='push', MACOS_TESTED='a' * 40, SKIP_ARM64='1')[0])

    def test_a_failed_row_is_named_even_if_another_row_got_no_machine(self):
        # GitHub reported run 50963941118 as "abandoned" although two rows failed.
        for name, job in self.unit.items():
            with self.subTest(job=name):
                outputs = re.search(r'^    outputs: (?:&row-report\n((?:      .*\n)+)|\*row-report\n)', job, re.M)
                self.assertTrue(outputs)
                self.assertIn('        id: tests\n', job)
        report = ' '.join(re.search(r'^    outputs: &row-report\n((?:      .*\n)+)', NIGHTLY, re.M)[1].split())
        self.assertEqual(report, "failed: >- ${{ steps.tests.outcome != 'success' && "
                                 "format('Python {0} / {1} / shard {2}: {3}', matrix.python-version, matrix.os, "
                                 "matrix.shard-index, steps.tests.outcome || 'not started') || '' }}")
        gate = python_step(self.jobs['nightly-ready'])
        good = {name: dict(result='success', outputs={}) for name in (*self.unit, 'macos-arm64-artifact')}
        row = 'Python 3.14 / macos-latest / shard 1: failure'
        for status, lost in (('abandoned', True), ('failure', False), ('success', False)):
            with self.subTest(status=status):
                code = run_step(gate, {**good, 'macos-tests': dict(result=status, outputs=dict(failed=row))},
                                event='schedule')[0]
                self.assertIn('macos-tests: did not pass, for example ' + row, code)
                self.assertEqual('GitHub gave no machine' in code, lost)
                self.assertNotIn('linux-windows-tests', code)
        # The release of 4.6.0: the row had passed when it was asked again, and its first report was still there.
        for status, passes in (('success', True), ('failure', False)):
            code = run_step(gate, {**good, 'macos-tests': dict(result=status, outputs=dict(failed=row))},
                            event='schedule', ATTEMPT='2')[0]
            self.assertEqual(not code, passes, status)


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
