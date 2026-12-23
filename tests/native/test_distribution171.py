"""Both native jobs and the exact offline handoff paths, with synthetic assets only."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

from tests.delivery import test_package_manager_release147 as workflow
from tests.project import test_package_managers as fixtures
from tests.project.test_package_managers_catalog import contents
import package_managers_release as ci


VERSION = fixtures.VERSION
SETUP = f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
PORTABLE = f'proxy-workbench-{VERSION}-windows-x64-portable.zip'
CASK = 'homebrew-tap/Casks/proxy-workbench.rb'
SCOOP = 'scoop-bucket/bucket/proxy-workbench.json'


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.job = workflow.PublishedReleaseTests()
        self.addCleanup(lambda: self.assertTrue(self.job.doCleanups()))
        self.job.setUp()
        build = self.job.release
        self.review = build.out
        self.kits = build.root / 'catalogs'
        self.dist = build.dist
        # The offline WinGet check also checks the executable bit and the Inno PE32 header.
        setup = self.dist / SETUP
        data = bytearray(setup.read_bytes())
        data[0x80 + 22:0x80 + 26] = b'\x02\x00\x0b\x01'
        setup.write_bytes(data)
        path = self.dist / f'proxy-workbench-{VERSION}-windows-x64.manifest.json'
        manifest = json.loads(path.read_bytes())
        manifest['artifacts'][-1]['sha256'] = workflow.sha(data)
        build.write(path.name, manifest)
        self.job.index_release()

    def assemble(self, expected=0):
        argv = ['package_managers_release.py', '--out', str(self.review), '--catalogs', str(self.kits)]
        with (mock.patch.object(sys, 'argv', argv), redirect_stdout(io.StringIO()), io.StringIO() as log,
              mock.patch.object(ci, 'sys', platform='win32', stderr=log)):
            self.assertEqual(ci.main(), expected, log.getvalue())
            if expected:
                self.assertFalse(self.kits.exists())
            return log.getvalue()

    def checked(self, root):
        data = contents(root)
        sums = data.pop('SHA256SUMS')
        self.assertEqual(sums, ci.origin.checksum_bytes({k: workflow.sha(v) for k, v in data.items()}))
        raw = data.pop('package-managers.json')
        report = json.loads(raw)
        self.assertIs(report['submitted'], False)
        self.assertEqual(report['files'], {k: workflow.sha(v) for k, v in data.items()})
        return report, workflow.sha(raw), data

    def test_published_release_produces_two_compatible_kits_without_new_downloads(self):
        os.environ.update(GITHUB_EVENT_NAME='workflow_run', RELEASE_SHA=workflow.COMMIT, RELEASE_TAG='')
        self.job.first_stage()
        log = self.assemble()
        self.assertEqual(self.job.attested.count('SHA256SUMS'), 2)
        self.assertEqual(self.job.attested.count(PORTABLE), 1)
        review, pin, originals = self.checked(self.review)
        self.assertIn('Review report SHA-256: ' + pin, log)
        self.assertEqual({p.name for p in self.kits.iterdir()}, {'winget', 'tap-and-bucket'})
        winget, _, yaml = self.checked(self.kits / 'winget')
        other, digest, files = self.checked(self.kits / 'tap-and-bucket')
        self.assertIn('Tap and bucket report SHA-256: ' + digest, log)
        for kit in (winget, other):
            self.assertEqual(kit['release'], review['release'])
            self.assertEqual(kit['review_sha256'], pin)
        self.assertEqual(winget['targets'] | other['targets'], review['targets'])
        self.assertIs(winget['targets']['winget']['signed'], False)
        self.assertIs(other['targets']['scoop']['signed'], False)
        self.assertEqual(other['targets']['scoop']['sha256'], workflow.sha(self.job.data[PORTABLE]))
        self.assertEqual(files, {CASK: originals['homebrew/proxy-workbench.rb'],
                                 SCOOP: originals['scoop/proxy-workbench.json']})
        for arch in ci.pm.MAC_ARCHES:
            name = f'proxy-workbench-{VERSION}-macos-{arch}.dmg'
            self.assertIn(workflow.sha(self.job.data[name]).encode(), files[CASK])
        folder = f'manifests/p/ProxyWorkbench/ProxyWorkbench/{VERSION}'
        self.assertEqual(winget['manifest_dir'], folder)
        self.assertEqual(yaml, {folder + '/' + name.split('/')[-1]: raw
                                for name, raw in originals.items() if name.startswith('winget/')})
        (self.dist / 'SHA256SUMS').write_bytes(self.job.data['SHA256SUMS'])
        with mock.patch.object(ci.origin, 'gh', side_effect=AssertionError('unexpected gh')):
            self.assertEqual(winget, ci.winget.prepare(self.review, pin, self.dist, VERSION, workflow.COMMIT,
                                                       'x64', ci.pm.DEFAULT_PACKAGE_ID, check=self.kits / 'winget'))
            self.assertEqual(ci.catalog.baseline(self.kits / 'tap-and-bucket', '4.0.0'), (VERSION, other['files']))

    def test_one_unnotarized_architecture_keeps_only_the_two_windows_trees(self):
        self.job.release.macos('arm64', notarized=False)
        self.job.index_release()
        self.job.first_stage()
        self.assemble()
        report, _, files = self.checked(self.kits / 'tap-and-bucket')
        self.assertEqual(set(files), {SCOOP})
        self.assertIn('homebrew', report['skipped'])
        self.assertNotIn('homebrew', report['targets'])
        self.assertTrue((self.kits / 'winget/manifests').is_dir())

    def test_unsigned_portable_files_or_wrong_publisher_block_a_signed_release(self):
        manifest = self.dist / f'proxy-workbench-{VERSION}-windows-x64.manifest.json'
        data = json.loads(manifest.read_bytes())
        signature = dict(signed=True, kind='authenticode', authority='')
        data['artifacts'][-1]['signature'] = signature
        self.job.release.write(manifest.name, data)
        self.job.index_release()
        self.job.first_stage()
        publisher = 'A' * 40
        signed = {SETUP}
        observed = set()
        wrong_publisher = True

        def verify(command, **options):
            if command[0] == str(self.dist / 'signtool.exe'):
                self.assertEqual(command[1:3], ['verify', '/pa'])
                return fixtures.done(0 if Path(command[-1]).name in signed else 1)
            self.assertTrue(command[0].endswith('powershell.exe'))
            path = Path(options['env']['PWB_EXE'])
            observed.add(path.name)
            identity = 'B' * 40 if wrong_publisher and path.name == ci.pm.CLI_EXE else publisher
            digest = workflow.sha(path.read_bytes()).upper()
            return fixtures.done(stdout=f'{identity}\n{digest}\n1\n'.encode(), stderr=b'')

        self.enterContext(mock.patch.object(ci.pm.verify_release.windows_signing, 'tools',
                                            return_value=(self.dist, self.dist / 'signtool.exe')))
        self.job.signatures.side_effect = verify
        self.assertIn('signing or installer record', self.assemble(expected=1))
        self.assertFalse(self.review.exists())

        signed.update([ci.pm.GUI_EXE, ci.pm.CLI_EXE])
        records = {}
        for entry in data['artifacts']:
            if entry['name'] in signed:
                entry['signature'] = signature
                records[entry['name']] = dict(signature, sha256=entry['sha256'])
        data['signing'] = dict(per_executable=records, thumbprint=publisher, timestamped=True)
        self.job.release.write(manifest.name, data)
        self.job.index_release()
        self.job.probes()
        self.job.first_stage()
        self.job.signatures.side_effect = verify
        self.assertIn('cannot confirm the publisher', self.assemble(expected=1))
        self.assertFalse(self.review.exists())

        wrong_publisher = False
        observed.clear()
        self.assemble()
        self.assertEqual(observed, signed)
        winget, _, _ = self.checked(self.kits / 'winget')
        other, _, _ = self.checked(self.kits / 'tap-and-bucket')
        self.assertIs(winget['targets']['winget']['signed'], True)
        self.assertIs(other['targets']['scoop']['signed'], True)

    def test_missing_or_changed_native_evidence_cannot_be_substituted(self):
        self.job.first_stage()
        stage = json.loads(os.environ['MACOS_REPORT'])
        for bad in (None, dict(stage, commit=None), dict(stage, images={}), dict(stage, images=None),
                    {k: v for k, v in stage.items() if k != 'images'}, dict(stage, index_sha256='0' * 64)):
            with self.subTest(stage=bad), mock.patch.dict(os.environ, MACOS_REPORT=json.dumps(bad)):
                self.assemble(expected=1)
                self.assertFalse(self.review.exists())

    def test_changed_review_between_generation_and_handoff_stops_all_catalogs(self):
        self.job.first_stage()
        write = ci.catalog.write_bundle

        def swap(out, files, report):
            result = write(out, files, report)
            if out == self.review:
                (out / 'scoop/proxy-workbench.json').write_bytes(b'changed')
            return result

        with mock.patch.object(ci.catalog, 'write_bundle', side_effect=swap):
            self.assertIn('differs', self.assemble(expected=1))

    def test_failure_after_winget_staging_leaves_no_partial_catalogs(self):
        self.job.first_stage()
        write = ci.pm.write_bytes

        def swap(out, data):
            write(out, data)
            if out.name == 'tap-and-bucket':
                (out / CASK).write_bytes(b'changed')

        with mock.patch.object(ci.pm, 'write_bytes', side_effect=swap):
            self.assertIn('differs', self.assemble(expected=1))

    def test_workflow_uses_the_same_job_and_retention_for_both_downloads(self):
        workflow_text = (fixtures.ROOT / '.github/workflows/package-managers.yml').read_text()
        prepare = workflow_text.split('  prepare:\n', 1)[1].split('  validate-windows:\n', 1)[0]
        self.assertIn('python packaging/package_managers_release.py --out review --catalogs catalogs', prepare)
        self.assertIn('package-catalogs-${{ needs.macos.outputs.tag }}-attempt-${{ github.run_attempt }}', prepare)
        self.assertIn('path: catalogs/', prepare)
        self.assertEqual(prepare.count('retention-days: 30'), 2)
        self.assertEqual(prepare.count('if-no-files-found: error'), 3)
        for forbidden in ('git push', 'gh pr create', 'gh release upload', ': write', 'secrets.'):
            self.assertNotIn(forbidden, workflow_text)
