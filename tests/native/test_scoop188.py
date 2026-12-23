"""Simulate release transport and Windows commands. No installs or network."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock
import zipfile

from tests.native import test_distribution171 as distribution
from tests.project import test_package_managers as fixtures
import package_managers_native as native
import package_managers_release as release
import package_managers_scoop as scoop


class ScoopTests(unittest.TestCase):
    def setUp(self):
        self.build = distribution.DistributionTests()
        self.addCleanup(lambda: self.assertTrue(self.build.doCleanups()))
        self.build.setUp()
        self.job = self.build.job
        self.job.first_stage()
        self.kits = self.build.kits
        runner = self.kits.parent / 'runner'
        runner.mkdir()
        self.portable = self.kits.parent / 'portable'
        self.archive = self.portable / distribution.PORTABLE
        command = ['package_managers_release.py', '--out', str(self.build.review), '--catalogs', str(self.kits),
                   '--scoop-input', str(self.portable)]
        with (mock.patch.object(sys, 'argv', command), mock.patch.object(release, 'sys', platform='win32'),
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            self.assertEqual(release.main(), 0)
        evidence = self.outputs()
        self.enterContext(mock.patch.dict(
            os.environ, WINGET_SHA256=evidence['winget_sha256'], TAP_SHA256=evidence['tap_sha256'],
            RUNNER_TEMP=str(runner), ProgramFiles=str(runner), SystemRoot=str(runner),
            RUNNER_ENVIRONMENT='github-hosted', RUNNER_OS='Windows', ComSpec='cmd.exe', PATHEXT='.EXE',
            SCOOP_INPUT=str(self.portable), GH_TOKEN='must-not-be-passed'))
        self.enterContext(mock.patch.object(native, 'run_tool', return_value=b'OK'))
        self.enterContext(mock.patch.object(native, 'homebrew', return_value={'status': 'passed'}))
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as tool:
            tool.writestr(f'Scoop-{scoop.COMMIT}/schema.json', '{}')
        raw = stream.getvalue()
        self.enterContext(mock.patch.object(scoop, 'ARCHIVE', native.catalog.sha(raw)))
        self.download = self.enterContext(mock.patch.object(scoop.urllib.request, 'urlopen',
                                                            side_effect=lambda *a, **kw: io.BytesIO(raw)))
        self.invoke = self.job.signatures
        self.invoke.reset_mock()
        self.invoke.side_effect = self.validator
        self.enterContext(redirect_stdout(io.StringIO()))

    def outputs(self):
        return dict(line.split('=', 1) for line in self.job.output.read_text().splitlines())

    def validator(self, command, **options):
        root, env = options['cwd'], options['env']
        self.assertEqual(root.parent, Path(os.environ['RUNNER_TEMP']).resolve())
        self.assertFalse(options.get('shell'))
        self.assertEqual(options['timeout'], 180)
        self.assertEqual(command, [root.parent / 'PowerShell/7/pwsh.exe', '-NoProfile', '-NonInteractive',
                                   '-File', fixtures.ROOT / 'packaging/package_managers_scoop.ps1'])
        for key in ('SCOOP', 'SCOOP_GLOBAL', 'SCOOP_CACHE', 'HOME', 'USERPROFILE', 'XDG_CONFIG_HOME',
                    'LOCALAPPDATA', 'APPDATA', 'PROXY_WORKBENCH_DATA', 'TEMP', 'TMP'):
            self.assertTrue(Path(env[key]).is_relative_to(root), key)
        self.assertFalse({'GH_TOKEN', 'GITHUB_TOKEN', 'GITHUB_OUTPUT', 'GITHUB_ENV'} & env.keys())
        self.assertEqual((root / 'input.zip').read_bytes(), self.job.data[distribution.PORTABLE])
        self.assertTrue((root / 'scoop/apps/scoop/current/schema.json').is_file())
        self.assertEqual((root / 'scoop/buckets/review/bucket/proxy-workbench.json').read_bytes(),
                         (self.kits / native.SCOOP).read_bytes())
        return fixtures.done(stdout=f'Scoop removed: Proxy Workbench {fixtures.VERSION}\r\n'.encode())

    def test_exact_input_and_proof_pass_to_the_final_job(self):
        self.assertEqual(self.job.attested.count(distribution.PORTABLE), 1)
        native.validate(self.kits, 'win32')
        self.download.assert_called_once_with(f'https://codeload.github.com/ScoopInstaller/Scoop/zip/{scoop.COMMIT}',
                                              timeout=60)
        self.invoke.assert_called_once()
        self.assertFalse(self.invoke.call_args.kwargs['cwd'].exists())
        outputs = self.outputs()
        os.environ.update(VALIDATED_SHA256=outputs['validated_sha256'], SCOOP_SHA256='not_checked')
        with self.assertRaisesRegex(native.pm.PackageManagerError, 'Scoop install'):
            native.validate(self.kits, 'darwin')
        self.assertFalse((self.kits / native.REPORT).exists())
        os.environ['SCOOP_SHA256'] = outputs['scoop_sha256']
        native.validate(self.kits, 'darwin')
        receipt = json.loads((self.kits / native.REPORT).read_bytes())['checks']['scoop']
        self.assertEqual(native.catalog.sha(native.pm.report_bytes(receipt)), outputs['scoop_sha256'])
        self.assertEqual(receipt['sha256'], native.catalog.sha(self.archive.read_bytes()))
        self.assertEqual(receipt['scoop_archive_sha256'], scoop.ARCHIVE)
        self.assertEqual(receipt['cli_version'], 'Proxy Workbench ' + fixtures.VERSION)
        self.assertFalse(list(self.kits.rglob('*.zip')))

    def test_wrong_zip_or_tool_digest_blocks_execution(self):
        original = self.archive.read_bytes()
        self.archive.write_bytes(original + b'!')
        with self.assertRaisesRegex(native.pm.PackageManagerError, 'changed'):
            native.validate(self.kits, 'win32')
        self.download.assert_not_called()
        self.archive.write_bytes(original)
        self.download.side_effect = lambda *a, **kw: io.BytesIO(b'changed')
        with self.assertRaisesRegex(native.pm.PackageManagerError, 'archive SHA-256'):
            native.validate(self.kits, 'win32')
        self.invoke.assert_not_called()
        self.assertNotIn('scoop_sha256', self.outputs())

    def test_rewritten_bucket_cannot_add_commands_even_with_rewritten_pin(self):
        folder = self.kits / 'tap-and-bucket'
        report = json.loads((folder / native.catalog.REPORT).read_bytes())
        files = {path: (folder / path).read_text() for path in report['files']}
        manifest = json.loads(files[distribution.SCOOP])
        files[distribution.SCOOP] = json.dumps(dict(manifest, pre_install='throw "unexpected"'))
        folder.rename(self.kits.parent / 'saved')
        _, digest = native.catalog.write_bundle(folder, files, report)
        os.environ['TAP_SHA256'] = digest
        with self.assertRaisesRegex(native.pm.PackageManagerError, 'trusted generator'):
            native.validate(self.kits, 'win32')
        self.download.assert_not_called()
        self.invoke.assert_not_called()

    def test_failed_install_wrong_version_missing_uninstall_or_timeout_blocks_receipt(self):
        for result in (fixtures.done(1, stderr=b'install failed'), fixtures.done(stdout=b'installed'),
                       fixtures.done(stdout=b'Scoop removed: Proxy Workbench 1.0.0'),
                       subprocess.TimeoutExpired('pwsh', 180)):
            self.invoke.side_effect = [result]
            with self.assertRaises(native.pm.PackageManagerError):
                native.validate(self.kits, 'win32')
            self.assertFalse(self.invoke.call_args.kwargs['cwd'].exists())
            self.assertNotIn('scoop_sha256', self.outputs())
            self.assertNotIn('validated_sha256', self.outputs())

    def test_no_local_install_or_automatic_download_fallback(self):
        os.environ['RUNNER_ENVIRONMENT'] = 'self-hosted'
        with self.assertRaisesRegex(native.pm.PackageManagerError, 'hosted Windows'):
            native.validate(self.kits, 'win32')
        self.download.assert_not_called()
        self.invoke.assert_not_called()
        script = Path(scoop.__file__).with_suffix('.ps1').read_text()
        for text in ('Test-Json', 'cache_path', 'Set-Alias -Name Start-Download -Value Stop-ExternalChange',
                     'install --no-update-scoop --independent --arch 64bit review/proxy-workbench',
                     'CreateShortcut($link).TargetPath', '& "$shim.exe" --version', 'finally {',
                     '& $scoop uninstall proxy-workbench', 'Scoop left $item behind'):
            self.assertIn(text, script)
        for text in ('Invoke-Expression', 'Invoke-WebRequest', '--skip-hash-check', 'Set-ExecutionPolicy'):
            self.assertNotIn(text, script)
        workflow = (fixtures.ROOT / '.github/workflows/package-managers.yml').read_text()
        self.assertIn('--scoop-input portable', workflow)
        self.assertIn('artifact-ids: ${{ needs.prepare.outputs.portable }}', workflow)
        self.assertIn('SCOOP_SHA256: ${{ needs.validate-windows.outputs.scoop }}', workflow)
        self.assertNotIn('GH_TOKEN', workflow.split('  validate-windows:\n')[1])
