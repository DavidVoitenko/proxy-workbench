"""Simulate Actions transport, WinGet, the registry and Inno without network or installation."""
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from tests.native import test_distribution171 as distribution
from tests.project import test_package_managers as fixtures

# Fixtures add packaging/ to sys.path before these imports.
# isort: split
import package_managers_native as native
import package_managers_release as release


class WinGetInstallTests(unittest.TestCase):
    def setUp(self):
        self.build = distribution.DistributionTests()
        self.addCleanup(lambda: self.assertTrue(self.build.doCleanups()))
        self.build.setUp()
        self.job = self.build.job
        self.job.first_stage()
        self.kits = self.build.kits
        parent = self.kits.parent
        self.source = parent / 'setup'
        self.setup = self.source / distribution.SETUP
        self.runner = parent / 'runner'
        self.runner.mkdir()
        self.exe = self.runner / 'winget.exe'
        self.exe.touch()
        argv = ['package_managers_release.py', '--out', str(self.build.review), '--catalogs', str(self.kits),
                '--scoop-input', str(parent / 'portable'), '--winget-input', str(self.source)]
        with (mock.patch.object(sys, 'argv', argv), mock.patch.object(release, 'sys', platform='win32'),
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            self.assertEqual(release.main(), 0)
        pins = self.outputs()
        self.enterContext(mock.patch.dict(
            os.environ, WINGET_SHA256=pins['winget_sha256'], TAP_SHA256=pins['tap_sha256'],
            WINGET_INPUT=str(self.source), PATH=str(self.runner), RUNNER_ENVIRONMENT='github-hosted',
            RUNNER_OS='Windows', RUNNER_TEMP=str(self.runner), SystemRoot=str(self.runner),
            ProgramFiles=str(parent), USERPROFILE=str(parent), APPDATA=str(parent), LOCALAPPDATA=str(parent),
            ComSpec='cmd.exe', PATHEXT='.EXE', GH_TOKEN='private'))
        self.scoop = self.enterContext(mock.patch.object(native.scoop, 'check'))
        self.enterContext(mock.patch.object(native, 'homebrew', return_value={'status': 'passed'}))
        self.registration = None
        self.enterContext(mock.patch.object(native.winget, 'registration', side_effect=self.registry))
        self.invoke = self.job.signatures
        self.invoke.reset_mock()
        self.invoke.side_effect = self.validator
        self.enabled = True
        self.failure = None
        self.calls = []
        self.version = fixtures.VERSION
        self.folder = self.kits / f'winget/manifests/p/ProxyWorkbench/ProxyWorkbench/{self.version}'

    def registry(self, code):
        self.assertEqual(code, native.pm.installer_facts()['product_code'])
        return self.registration

    def outputs(self):
        return dict(line.split('=', 1) for line in self.job.output.read_text().splitlines())

    def validator(self, command, **options):
        exe, *args = command
        self.assertEqual(options['timeout'], 120)
        self.assertFalse(options.get('shell'))
        if args[0] == 'validate':
            self.assertEqual(exe, self.exe)
            self.assertEqual(args, ['validate', '--manifest', str(self.folder.resolve()), '--disable-interactivity'])
            return fixtures.done()
        root, env = options['cwd'], options['env']
        self.assertEqual(root.parent, self.runner.resolve())
        self.assertFalse({'GH_TOKEN', 'GITHUB_TOKEN', 'GITHUB_OUTPUT', 'GITHUB_ENV'} & env.keys())
        self.assertEqual(Path(env['TEMP']), root)
        self.assertEqual(Path(env['TMP']), root)
        app = root / 'app'
        self.calls.append(args[0])
        if exe == self.exe:
            if args[0] == 'settings':
                self.assertEqual(args, ['settings', 'export', '--disable-interactivity'])
                return fixtures.done(stdout=json.dumps({'adminSettings': {'LocalManifestFiles': self.enabled}}).encode())
            self.assertEqual(args, ['install', '--manifest', str(root / 'manifests'), '--scope', 'user',
                                    '--silent', '--disable-interactivity', '--skip-dependencies', '--location', str(app),
                                    '--custom', '/NOICONS /MERGETASKS=!addtopath,!desktopicon'])
            cache = root / 'WinGet' / f'ProxyWorkbench.ProxyWorkbench.{self.version}' / self.setup.name
            self.assertEqual(cache.read_bytes(), self.job.data[self.setup.name])
            url = native.pm.release_url(self.version, self.setup.name)
            for original in self.folder.glob('*.yaml'):
                actual = (root / 'manifests' / original.name).read_text()
                self.assertEqual(actual, original.read_text().replace(url, 'https://127.0.0.1:1/' + self.setup.name))
                self.assertNotIn(url, actual)
            if self.failure == 'install':
                return fixtures.done(1, stderr=b'install failed')
            app.mkdir()
            for name in (native.pm.GUI_EXE, native.pm.CLI_EXE):
                (app / name).write_bytes(self.job.data[name] if self.failure != name else b'tampered')
            (app / 'unins000.exe').write_bytes(b'local uninstaller')
            self.registration = self.version, app
            return fixtures.done()
        if exe == app / native.pm.CLI_EXE:
            self.assertEqual(args, ['--version'])
            if self.failure == 'timeout':
                raise subprocess.TimeoutExpired('cli', 120)
            version = '0.0.0' if self.failure == 'version' else self.version
            return fixtures.done(stdout=f'Proxy Workbench {version}\r\n'.encode())
        self.assertEqual(exe, app / 'unins000.exe')
        self.assertEqual(args, ['/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'])
        if self.failure != 'registry':
            self.registration = None
        if self.failure != 'files':
            shutil.rmtree(app)
        return fixtures.done()

    def command(self, platform='win32', expected=0):
        with (io.StringIO() as log, redirect_stdout(log), mock.patch.object(native, 'sys', platform=platform, stderr=log)):
            self.assertEqual(native.main([str(self.kits), '--winget-install']), expected, log.getvalue())
            return log.getvalue()

    def finish(self):
        pins = self.outputs()
        os.environ.update(VALIDATED_SHA256=pins['validated_sha256'], SCOOP_SHA256=pins['scoop_sha256'],
                          WINGET_INSTALL_SHA256='0' * 64)
        self.assertIn('WinGet install result', self.command('darwin', expected=1))
        self.assertFalse((self.kits / native.REPORT).exists())
        os.environ['WINGET_INSTALL_SHA256'] = pins['winget_install_sha256']
        self.command('darwin')
        checks = json.loads((self.kits / native.REPORT).read_bytes())['checks']
        self.assertEqual(checks['winget']['status'], 'passed')
        result = checks['winget_install']
        self.assertEqual(native.catalog.sha(native.pm.report_bytes(result)), pins['winget_install_sha256'])
        self.assertEqual(result['catalog_sha256'], pins['winget_sha256'])
        self.assertEqual(result['sha256'], native.catalog.sha(self.setup.read_bytes()))
        self.assertFalse(list(self.kits.rglob('*.exe')))
        self.scoop.assert_called_once()
        return result

    def test_native_install_cli_and_uninstall_receipt(self):
        self.assertEqual(self.job.attested.count(self.setup.name), 1)
        self.command()
        self.assertEqual(self.calls, ['settings', 'install', '--version', '/VERYSILENT'])
        self.assertFalse(self.invoke.call_args.kwargs['cwd'].exists())
        receipt = self.finish()
        self.assertEqual(receipt['status'], 'passed')
        self.assertEqual(receipt['cli_version'], 'Proxy Workbench ' + self.version)
        self.assertEqual(receipt['payload'][native.pm.CLI_EXE], native.catalog.sha(self.job.data[native.pm.CLI_EXE]))

    def test_disabled_local_manifests_do_not_change_settings_or_claim_installation(self):
        self.enabled = False
        self.assertIn('LocalManifestFiles is disabled', self.command())
        self.assertEqual(self.calls, ['settings'])
        receipt = self.finish()
        self.assertEqual(receipt['status'], 'not_checked')
        self.assertNotIn('cli_version', receipt)
        self.assertIn('LocalManifestFiles', receipt['reason'])

    def test_unknown_policy_nonhosted_runner_and_existing_registration_fail_closed(self):
        self.enabled = 'false'
        self.assertIn('Unknown WinGet', self.command(expected=1))
        self.enabled = True
        with mock.patch.dict(os.environ, RUNNER_ENVIRONMENT='self-hosted'):
            self.assertIn('hosted Windows', self.command(expected=1))
        self.registration = self.version, self.runner
        self.assertIn('clean runner', self.command(expected=1))
        self.assertNotIn('install', self.calls)
        self.assertNotIn('validated_sha256', self.outputs())

    def test_setup_tampering_and_extras_block_even_when_disabled(self):
        self.enabled = False
        self.setup.write_bytes(self.setup.read_bytes() + b'!')
        self.command(expected=1)
        (self.source / 'other').touch()
        self.assertIn('only the verified', self.command(expected=1))
        self.assertFalse(self.calls)
        self.assertNotIn('winget_install_sha256', self.outputs())

    def test_rewritten_catalog_with_new_pin_cannot_supply_install_switches(self):
        root = self.kits / 'winget'
        report = json.loads((root / native.catalog.REPORT).read_bytes())
        files = {path: (root / path).read_text() for path in report['files']}
        files[next(p for p in files if p.endswith('.installer.yaml'))] += 'InstallerSwitches: {}\n'
        root.rename(self.kits.parent / 'old')
        _, digest = native.catalog.write_bundle(root, files, report)
        os.environ['WINGET_SHA256'] = digest
        self.assertIn('trusted generator', self.command(expected=1))
        self.invoke.assert_not_called()

    def test_any_attempted_failure_blocks_output_and_cli_errors_still_uninstall(self):
        for failure in ('install', 'version', 'timeout', 'files', 'registry', native.pm.GUI_EXE, native.pm.CLI_EXE):
            with self.subTest(failure=failure):
                self.calls.clear()
                self.registration = None
                self.failure = failure
                self.command(expected=1)
                self.assertNotIn('validated_sha256', self.outputs())
                self.assertNotIn('winget_install_sha256', self.outputs())
                if failure in ('version', 'timeout'):
                    self.assertEqual(self.calls[-1], '/VERYSILENT')
                if failure.endswith('.exe'):
                    self.assertEqual(self.calls[-1], 'install')

    def test_workflow_binds_the_windows_result_in_both_jobs(self):
        workflow = (fixtures.ROOT / '.github/workflows/package-managers.yml').read_text()
        self.assertIn('--winget-input setup', workflow)
        self.assertIn('path: |\n            portable/\n            setup/', workflow)
        self.assertIn('WINGET_INPUT: windows-inputs/setup', workflow)
        self.assertIn('WINGET_INSTALL_SHA256: ${{ needs.validate-windows.outputs.install }}', workflow)
        self.assertEqual(workflow.count('catalogs --winget-install'), 2)
