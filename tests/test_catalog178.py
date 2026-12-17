"""Drive the Actions commands with synthetic release, signature and manager responses."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest import mock

from tests import test_distribution171 as distribution
from tests import test_package_managers as fixtures
from tests.test_package_managers_catalog import contents
import package_managers_native as native


class NativeCatalogTests(unittest.TestCase):
    def setUp(self):
        self.build = distribution.DistributionTests()
        self.addCleanup(lambda: self.assertTrue(self.build.doCleanups()))
        self.build.setUp()
        self.job = self.build.job
        self.root = self.build.kits
        self.tools = self.root.parent / 'tools'
        self.tools.mkdir()
        for exe in ('winget.exe', 'pwsh.exe', 'brew'):
            (self.tools / exe).touch()
        self.enterContext(mock.patch.object(Path, 'home', return_value=self.tools))
        self.enterContext(mock.patch.dict(os.environ, PATH=str(self.tools)))

    def prepare(self):
        self.job.first_stage()
        self.build.assemble()
        evidence = self.outputs()
        os.environ.update(WINGET_SHA256=evidence['winget_sha256'], TAP_SHA256=evidence['tap_sha256'])
        self.invoke_tool = self.job.signatures
        self.invoke_tool.reset_mock()
        self.invoke_tool.side_effect = self.validator

    def outputs(self):
        return dict(line.split('=', 1) for line in self.job.output.read_text().splitlines())

    def validator(self, command, **options):
        self.assertFalse(options.get('shell'))
        self.assertEqual(options['timeout'], 120)
        if command[0] == self.tools / 'winget.exe':
            folder = self.root / f'winget/manifests/p/ProxyWorkbench/ProxyWorkbench/{fixtures.VERSION}'
            self.assertEqual(command[1:], ['validate', '--manifest', str(folder.resolve()), '--disable-interactivity'])
            self.assertEqual(len(list(folder.glob('*.yaml'))), 3)
            return fixtures.done(stdout=b'OK')
        if command[0] == self.tools / 'pwsh.exe':
            self.assertIn('Test-Json', command[-1])
            self.assertEqual(options['input'], (self.root / native.SCOOP).read_bytes())
            return fixtures.done(stdout=b'')
        self.assertEqual(command[0], self.tools / 'brew')
        self.assertEqual(command[1], 'ruby')
        self.assertEqual(Path(command[2]), fixtures.ROOT / 'packaging/package_managers_native.rb')
        self.assertEqual(options['input'], (self.root / native.CASK).read_bytes())
        self.assertEqual(options['env']['HOMEBREW_NO_AUTO_UPDATE'], '1')
        resolved = {}
        for arch in native.pm.MAC_ARCHES:
            name = f'proxy-workbench-{fixtures.VERSION}-macos-{arch}.dmg'
            resolved[arch] = ['proxy-workbench', fixtures.VERSION, native.pm.release_url(fixtures.VERSION, name),
                              native.catalog.sha(self.job.data[name]), ['Proxy Workbench.app']]
        return fixtures.done(stdout=json.dumps(resolved).encode())

    def command(self, platform, expected=0):
        with (io.StringIO() as log, redirect_stdout(log),
              mock.patch.object(native, 'sys', platform=platform, stderr=log)):
            self.assertEqual(native.main([str(self.root)]), expected, log.getvalue())
            return log.getvalue()

    def windows(self):
        self.command('win32')
        evidence = self.outputs()
        os.environ.update(VALIDATED_SHA256=evidence['validated_sha256'], SCOOP_STATUS=evidence['scoop'])

    def test_exact_native_results_and_log_pin_cover_every_file(self):
        self.prepare()
        original = contents(self.root)
        self.windows()
        log = self.command('darwin')
        files = contents(self.root)
        sums = files.pop('SHA256SUMS')
        self.assertEqual(sums, native.origin.checksum_bytes({k: native.catalog.sha(v) for k, v in files.items()}))
        raw = files.pop(native.REPORT)
        self.assertIn('Native validation report SHA-256: ' + native.catalog.sha(raw), log)
        self.assertEqual(original, files)
        result = json.loads(raw)
        self.assertFalse(result['submitted'])
        self.assertEqual(result['files'], {k: native.catalog.sha(v) for k, v in files.items()})
        self.assertEqual(result['release']['commit'], distribution.workflow.COMMIT)
        self.assertEqual(result['review_sha256'], native.catalog.sha((self.build.review / 'package-managers.json').read_bytes()))
        self.assertEqual(result['checks']['homebrew']['architectures'], ['arm64', 'x86_64'])
        self.assertEqual({k: v['status'] for k, v in result['checks'].items()},
                         dict(winget='passed', homebrew='passed', scoop='not_checked'))

    def test_unnotarized_cask_skipped_and_local_scoop_schema_checked(self):
        self.job.release.macos('arm64', notarized=False)
        self.job.index_release()
        schema = self.tools / 'scoop/apps/scoop/current/schema.json'
        schema.parent.mkdir(parents=True)
        schema.touch()
        self.prepare()
        self.windows()
        self.command('darwin')
        self.assertEqual(self.invoke_tool.call_count, 2)
        checks = json.loads((self.root / native.REPORT).read_bytes())['checks']
        self.assertEqual(checks['scoop']['status'], 'passed')
        self.assertEqual(checks['homebrew']['status'], 'not_checked')
        self.assertFalse((self.root / native.CASK).exists())

    def test_failed_or_unavailable_validator_cannot_emit_a_pass(self):
        self.prepare()
        for failure in (fixtures.done(1, stderr=b'bad manifest'), subprocess.TimeoutExpired('winget', 120)):
            self.invoke_tool.side_effect = [failure]
            self.command('win32', expected=1)
        with mock.patch.dict(os.environ, PATH=''):
            self.assertIn('unavailable', self.command('win32', expected=1))
        self.assertNotIn('validated_sha256', self.outputs())
        self.assertFalse((self.root / native.REPORT).exists())

    def test_changed_files_during_validation_do_not_get_a_receipt(self):
        self.prepare()

        def change(*args, **kwargs):
            result = self.validator(*args, **kwargs)
            (self.root / native.SCOOP).write_bytes(b'changed')
            return result

        self.invoke_tool.side_effect = change
        self.assertIn('differs', self.command('win32', expected=1))
        self.assertNotIn('validated_sha256', self.outputs())

    def test_rewritten_cask_report_and_checksums_never_supply_ruby_code(self):
        self.prepare()
        self.windows()
        folder = self.root / 'tap-and-bucket'
        report = json.loads((folder / native.catalog.REPORT).read_bytes())
        files = {path: (folder / path).read_text() for path in report['files']}
        files[distribution.CASK] += 'abort "must never run"\n'
        _, digest = native.catalog.write_bundle(self.root.parent / 'changed', files, report)
        folder.rename(self.root.parent / 'original')
        (self.root.parent / 'changed').rename(folder)
        self.assertIn('prepare job', self.command('darwin', expected=1))
        # Even with substituted job outputs, only generator-produced text is eligible.
        os.environ['TAP_SHA256'] = digest
        self.assertIn('Windows validation', self.command('darwin', expected=1))
        self.windows()
        self.assertIn('trusted generator', self.command('darwin', expected=1))
        self.assertEqual(self.invoke_tool.call_count, 2)
        self.assertFalse((self.root / native.REPORT).exists())

    def test_wrong_native_resolution_blocks_the_validated_bundle(self):
        self.prepare()
        self.windows()
        self.invoke_tool.side_effect = [fixtures.done(stdout=b'{"arm64": []}')]
        self.assertIn('Homebrew resolved', self.command('darwin', expected=1))
        self.assertFalse((self.root / native.REPORT).exists())

    def test_same_artifact_and_trusted_tools_with_no_writer(self):
        workflow = (fixtures.ROOT / '.github/workflows/package-managers.yml').read_text()
        self.assertIn('needs: [macos, prepare, validate-windows]', workflow)
        self.assertIn('runs-on: windows-2025', workflow)
        for setting in ('artifact-ids: ${{ needs.prepare.outputs.artifact }}',
                        'run: python packaging/package_managers_native.py catalogs',
                        'WINGET_SHA256: ${{ needs.prepare.outputs.winget }}',
                        'TAP_SHA256: ${{ needs.prepare.outputs.tap }}'):
            self.assertEqual(workflow.count(setting), 2)
        self.assertEqual(workflow.count('ref: ${{ needs.macos.outputs.tools }}'), 3)
        self.assertIn('VALIDATED_SHA256: ${{ needs.validate-windows.outputs.validated }}', workflow)
        self.assertIn('package-validated-${{ needs.macos.outputs.tag }}', workflow)
        self.assertNotIn(': write', workflow)
