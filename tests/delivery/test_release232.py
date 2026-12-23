"""Run the package workflow and offline transfer CLIs against a synthetic tagged release."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from proxy_workbench.delivery import release_provenance as origin
from tests.delivery import test_package_manager_release147 as published
from tests.native import test_packaging205 as fixture

# Import after the fixtures install packaging/ on sys.path.
# isort: split
import package_managers_release as ci


class ReleaseProofTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.proof = self.home / 'release-attestations.json'
        self.dist = self.home / 'release-files'
        self.dist.mkdir()
        self.checked = []
        self.offline = False
        self.reject = None
        github = published.PublishedReleaseTests.github
        main = ci.main

        def command():
            flags = ['--require-proof'] if '--out' in sys.argv else ['--proof', str(self.proof)]
            with mock.patch.object(sys, 'argv', [*sys.argv, *flags]):
                return main()

        def gh(job, *args, **kwargs):
            if self.offline:
                self.assertTrue(kwargs.get('offline'), 'Unexpected online call during transfer')
            if args == ('attestation', 'trusted-root'):
                return b'fixture root'
            if args[:2] == ('attestation', 'download'):
                path = Path(args[2])
                digest = published.sha(path.read_bytes())
                Path(f'sha256-{digest}.jsonl').write_text(path.name)
                return b''
            if kwargs.get('offline'):
                self.assertEqual(args[:2], ('attestation', 'verify'))
                path = Path(args[2])
                policy = dict(zip(args[3::2], args[4::2]))
                self.assertEqual(policy['--repo'], origin.REPOSITORY)
                self.assertEqual(policy['--signer-workflow'], origin.WORKFLOW)
                self.assertEqual(policy['--source-digest'], published.COMMIT)
                self.assertEqual(policy['--source-ref'], 'refs/tags/' + published.TAG)
                self.assertEqual(policy['--predicate-type'], origin.PREDICATE)
                self.assertEqual(Path(policy['--custom-trusted-root']).read_bytes(), b'fixture root')
                self.assertEqual(Path(policy['--bundle']).read_text(), path.name)
                self.checked.append(path.name)
                if self.reject and self.reject(job, path.name):
                    raise origin.VerificationError('attestation', path.name)
                return b''
            return github(job, *args, **kwargs)

        self.enterContext(mock.patch.object(ci, 'main', command))
        self.enterContext(mock.patch.object(published.PublishedReleaseTests, 'github', gh))

    def setup_fixture(self, case):
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        return case

    def prepare(self):
        fx = self.setup_fixture(fixture.TransferTests())
        fx.finish()
        for name, data in fx.job.job.data.items():
            (self.dist / name).write_bytes(data)
        self.assets = sorted(origin.asset_names(published.TAG) | {origin.INDEX})
        self.assertEqual(self.checked, self.assets * 2)
        self.checked.clear()
        self.offline = True
        self.evidence = ['--dist', self.dist, '--proof', self.proof]
        return fx

    def test_complete_ci_and_offline_transfer_recheck_every_attachment(self):
        fx = self.prepare()
        pin = published.sha(self.proof.read_bytes())
        for path in [fx.report, *(fx.kits.glob('*/package-managers.json')),
                     fx.job.build.review / 'package-managers.json']:
            self.assertEqual(json.loads(path.read_bytes())['release']['proof_sha256'], pin)
        for flags in [[], ['--apply'], ['--check-applied']]:
            plan = fx.command(*fx.targets, *self.evidence, *flags)
            self.assertEqual(plan['verified_files'], self.assets)
            self.assertEqual(self.checked, self.assets)
            self.assertFalse(plan['submitted'])
            self.checked.clear()
        self.assertTrue(plan['verified'])

    def test_no_writes_on_missing_or_replaced_evidence_or_unrelated_asset(self):
        fx = self.prepare()
        before = fx.snapshot()
        args = ['--bucket', fx.bucket, '--apply']
        fx.command(*args, error='--dist and --proof')
        raw = self.proof.read_bytes()
        self.proof.write_bytes(raw + b' ')
        fx.command(*args, *self.evidence, error='SHA-256')
        self.proof.write_bytes(raw)
        wheel, = self.dist.glob('*.whl')
        original = wheel.read_bytes()
        wheel.write_bytes(b'x' * len(original))
        fx.command(*args, *self.evidence, error=wheel.name)
        wheel.write_bytes(original)
        extra = self.dist / 'extra'
        extra.touch()
        fx.command(*args, *self.evidence, error='Catalog transfer failed')
        extra.unlink()
        self.assertFalse(self.checked)
        self.reject = lambda job, name: name == wheel.name
        fx.command(*args, *self.evidence, error=wheel.name)
        self.assertIn(wheel.name, self.checked)
        self.assertEqual(fx.snapshot(), before)

    def test_valid_proof_does_not_authorize_another_index_or_payload(self):
        fx = self.prepare()
        release = json.loads(fx.report.read_bytes())['release']
        args = [self.dist, self.proof, published.TAG, published.COMMIT, release['proof_sha256']]
        with self.assertRaisesRegex(ci.pm.PackageManagerError, 'Release index differs'):
            ci.catalog.check_proof(*args, '0' * 64)
        with self.assertRaisesRegex(ci.pm.PackageManagerError, 'Catalog artifacts disagree'):
            ci.catalog.check_proof(*args, release['index_sha256'], {ci.pm.GUI_EXE: '0' * 64})

    @unittest.skipUnless(os.name == 'posix', 'The test gh executable uses /bin/sh')
    def test_transfer_process_calls_only_offline_gh_before_apply(self):
        fx = self.prepare()
        gh = fx.job.runner / 'gh'
        gh.write_text("""#!/bin/sh
set -eu
test "$1 $2" = 'attestation verify'
test "$HTTPS_PROXY" = 'http://127.0.0.1:0'
test -z "$NO_PROXY"
test "${14}" = '--bundle'
test -s "${15}"
test "${16}" = '--custom-trusted-root'
test -s "${17}"
echo "${3##*/}" >> "$0.log"
""")
        gh.chmod(0o700)
        argv = [sys.executable, '-B', ci.catalog.__file__, *fx.args, *fx.targets, *self.evidence, '--apply']
        env = dict(os.environ, PATH=str(fx.job.runner))
        with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as child:
            out, err = child.communicate(timeout=30)
        self.assertEqual(child.returncode, 0, err)
        self.assertEqual(gh.with_suffix('.log').read_text().splitlines(), self.assets)
        self.assertTrue(json.loads(out)['applied'])
        self.assertTrue(fx.command(*fx.targets, *self.evidence, '--check-applied')['verified'])

    def test_manual_reupload_during_save_blocks_ci_even_for_unchanged_bytes(self):
        job = self.setup_fixture(published.PublishedReleaseTests())
        asset = next(item for item in job.remote['assets'] if item['name'].endswith('.whl'))

        def replace(job, name):
            asset['uploader']['login'] = 'manual'

        self.reject = replace
        self.assertIn(asset['name'], job.run_stage('darwin', expected=1))
        self.assertTrue(self.checked)
        self.assertFalse(job.output.exists())
        self.assertFalse(self.proof.exists())

    def test_failed_replay_or_missing_job_pin_blocks_assembly(self):
        job = self.setup_fixture(published.PublishedReleaseTests())
        self.reject = lambda job, name: name.endswith('.sha256') and self.checked.count(name) == 2
        self.assertIn('.sha256', job.run_stage('darwin', expected=1))
        self.assertFalse(job.output.exists())
        self.assertTrue(self.proof.exists())
        stage = {'tag': published.TAG, 'commit': published.COMMIT, 'images': {},
                 'index_sha256': published.sha(job.data[origin.INDEX])}
        with mock.patch.dict(os.environ, MACOS_REPORT=json.dumps(stage)):
            self.assertIn('macOS verification report', job.run_stage('win32', expected=1))

    def test_workflow_preserves_read_only_permissions_and_requires_the_proof(self):
        workflow = (ci.pm.ROOT / '.github/workflows/package-managers.yml').read_text()
        mac, rest = workflow.split('  prepare:\n')
        self.assertIn('--proof release-attestations.json', mac)
        self.assertIn('path: release-attestations.json', mac)
        self.assertIn("if: steps.verify.outputs.tag != ''", mac)
        self.assertIn('--require-proof', rest.split('  validate-windows:\n')[0])
        self.assertNotIn(': write', workflow)
        self.assertNotIn('GH_TOKEN', rest.split('  validate-windows:\n')[1])
