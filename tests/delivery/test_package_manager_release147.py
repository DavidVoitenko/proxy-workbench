"""Offline publication fixture. Real generator and provenance checks, no gh or signing tools."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

from tests.project import test_package_managers as fixtures

import package_managers_release as ci
from proxy_workbench.delivery import release_provenance as origin


TAG = 'v' + fixtures.VERSION
COMMIT = 'f' * 40


def sha(data):
    return hashlib.sha256(data).hexdigest()


class PublishedReleaseTests(fixtures.PackageManagerTestCase):
    def setUp(self):
        super().setUp()
        self.release.windows()
        for arch in ci.pm.MAC_ARCHES:
            self.release.macos(arch)
        self.index_release()
        self.source = f'[project]\nversion = "{fixtures.VERSION}"\ndescription = "Tagged build"\n'.encode()
        self.output = self.release.root / 'outputs'
        self.attested = []
        self.enterContext(mock.patch.dict(os.environ, GITHUB_REPOSITORY=origin.REPOSITORY,
                                          GITHUB_OUTPUT=str(self.output), RELEASE_TAG=TAG,
                                          RELEASE_SHA='', GITHUB_EVENT_NAME='workflow_dispatch'))
        self.enterContext(mock.patch.object(origin, 'gh', side_effect=self.github))
        self.enterContext(mock.patch.object(ci.pm.desktop, '_which', return_value=True))
        self.signatures = self.enterContext(mock.patch.object(ci.pm.desktop.subprocess, 'run'))
        self.probes()

    def probes(self, **kwargs):
        runner = fixtures.mac_runner(**kwargs)
        self.signatures.side_effect = lambda command, **options: runner(command)

    def index_release(self):
        self.data = {name: b'other assets' for name in origin.asset_names(TAG)}
        self.data.update({path.name: path.read_bytes() for path in self.release.dist.iterdir()})
        self.data[origin.INDEX] = origin.checksum_bytes({k: sha(v) for k, v in self.data.items()})
        self.remote = dict(tag_name=TAG, draft=False, prerelease=False, published_at='2026-01-01T00:00:00Z',
                           assets=[dict(name=k, digest='sha256:' + sha(v), state='uploaded',
                                        uploader=dict(login='github-actions[bot]')) for k, v in self.data.items()])

    def github(self, *args, **kwargs):
        if args[0] == 'api':
            path = args[-1].removeprefix('repos/' + origin.REPOSITORY + '/')
            if path == f'git/ref/tags/{TAG}':
                return json.dumps(dict(ref=f'refs/tags/{TAG}', object=dict(type='commit', sha=COMMIT))).encode()
            if path == f'releases/tags/{TAG}':
                return json.dumps(self.remote).encode()
            if path.startswith('contents/'):
                self.assertTrue(path.endswith('?ref=' + COMMIT))
                name = path.split('?')[0].removeprefix('contents/')
                if name == 'pyproject.toml':
                    return self.source
                self.assertIn(name, ('LICENSE', 'packaging/windows-installer.iss'))
                return (fixtures.ROOT / name).read_bytes()
        if args[:2] == ('release', 'download'):
            self.assertEqual(args[2:6], (TAG, '--repo', origin.REPOSITORY, '--dir'))
            for name in args[8::2]:
                (Path(args[6]) / name).write_bytes(self.data[name])
            return b''
        if args[:2] == ('attestation', 'verify'):
            self.assertEqual(args[3:], ('--repo', origin.REPOSITORY, '--signer-workflow', origin.WORKFLOW,
                                        '--source-digest', COMMIT))
            self.attested.append(Path(args[2]).name)
            return b''
        self.fail(f'unexpected gh call {args!r}')

    def run_stage(self, platform, expected=0):
        argv = ['package_managers_release.py']
        if platform == 'win32':
            argv += ['--out', str(self.release.out)]
        with (mock.patch.object(sys, 'argv', argv), redirect_stdout(io.StringIO()),
              redirect_stderr(io.StringIO()) as stderr, mock.patch.object(ci, 'sys', platform=platform, stderr=stderr)):
            self.assertEqual(ci.main(), expected, stderr.getvalue())
        if expected:
            self.assertFalse(self.release.out.exists())
        return stderr.getvalue()

    def first_stage(self):
        self.run_stage('darwin')
        outputs = dict(line.split('=', 1) for line in self.output.read_text().splitlines())
        self.assertEqual(outputs['tag'], TAG)
        os.environ['MACOS_REPORT'] = outputs['report']

    def test_complete_source_run_binds_every_input_and_output(self):
        os.environ.update(GITHUB_EVENT_NAME='workflow_run', RELEASE_SHA=COMMIT, RELEASE_TAG='')
        self.first_stage()
        self.run_stage('win32')
        out = self.release.out
        summary = json.loads((out / 'package-managers.json').read_bytes())
        self.assertEqual(set(summary['targets']), {'winget', 'scoop', 'homebrew'})
        self.assertFalse(summary['submitted'])
        self.assertFalse(summary['targets']['winget']['signed'])
        self.assertEqual(summary['release']['commit'], COMMIT)
        self.assertEqual(summary['release']['index_sha256'], sha(self.data[origin.INDEX]))
        self.assertEqual(self.attested.count(origin.INDEX), 2)
        self.assertEqual(set(self.attested), {path.name for path in self.release.dist.iterdir()} | {origin.INDEX})
        self.assertEqual(len(summary['files']), 5)
        for name, digest in summary['files'].items():
            self.assertEqual(sha((out / name).read_bytes()), digest)
        checksums = {path.relative_to(out).as_posix(): sha(path.read_bytes())
                     for path in out.rglob('*') if path.is_file() and path.name != 'SHA256SUMS'}
        self.assertEqual((out / 'SHA256SUMS').read_bytes(), origin.checksum_bytes(checksums))
        self.assertIn('Tagged build', (out / 'scoop/proxy-workbench.json').read_text())
        self.assertIn('Tagged build', (out / 'homebrew/proxy-workbench.rb').read_text())

    def test_unsigned_or_unnotarized_skips_only_the_cask(self):
        for arch in ci.pm.MAC_ARCHES:
            self.release.macos(arch, signed=False)
        self.index_release()
        self.probes(signed=False)
        self.first_stage()
        self.run_stage('win32')
        summary = json.loads((self.release.out / 'package-managers.json').read_bytes())
        self.assertEqual(set(summary['targets']), {'winget', 'scoop'})
        self.assertIn('homebrew', summary['skipped'])
        self.assertFalse((self.release.out / 'homebrew').exists())

    def test_ticket_failure_cannot_be_downgraded_to_skip(self):
        self.probes(notarized=False)
        self.assertIn('notarization', self.run_stage('darwin', expected=1))
        self.assertFalse(self.output.exists())

    def test_tampered_windows_bytes_fail_before_any_output(self):
        self.first_stage()
        self.data[ci.pm.CLI_EXE] += b'changed'
        self.run_stage('win32', expected=1)

    def test_changed_release_between_runners_is_refused(self):
        self.first_stage()
        self.release.windows(zip_cli=b'different')
        self.index_release()
        self.assertIn('between runners', self.run_stage('win32', expected=1))

    def test_rejects_bad_tag_unpublished_or_prerelease(self):
        for tag in ('v3.1.0rc1', 'v3.1.0\nother=bad', '../v3.1.0'):
            os.environ['RELEASE_TAG'] = tag
            self.run_stage('darwin', expected=1)
        os.environ['RELEASE_TAG'] = TAG
        for changes in (dict(draft=True), dict(prerelease=True), dict(published_at=None)):
            with mock.patch.dict(self.remote, changes):
                self.run_stage('darwin', expected=1)
        self.assertEqual(self.attested, [])

    def test_nonstable_automatic_run_skips_without_outputs(self):
        os.environ.update(GITHUB_EVENT_NAME='workflow_run', RELEASE_SHA=COMMIT)
        self.source = b'[project]\nversion = "3.2.0b6"\n'
        self.run_stage('darwin')
        self.assertFalse(self.output.exists())

    def test_wrong_event_commit_or_missing_index_is_refused(self):
        os.environ.update(GITHUB_EVENT_NAME='release', RELEASE_SHA='a' * 40)
        self.run_stage('darwin', expected=1)
        os.environ['RELEASE_SHA'] = COMMIT
        self.remote['assets'].pop()
        self.run_stage('darwin', expected=1)
        self.assertEqual(self.attested, [])

    def test_attestation_failure_or_nonstable_manifest_stops_run(self):
        def missing(*args, **kwargs):
            if args[0] == 'attestation':
                raise origin.VerificationError('attestation')
            return self.github(*args, **kwargs)

        with mock.patch.object(origin, 'gh', side_effect=missing):
            self.run_stage('darwin', expected=1)
        manifest = self.release.macos()
        manifest['channel'] = 'beta'
        self.release.write(f'proxy-workbench-{fixtures.VERSION}-macos-arm64.manifest.json', manifest)
        self.index_release()
        self.assertIn('Expected a stable build manifest', self.run_stage('darwin', expected=1))
        self.assertFalse(self.output.exists())

    def test_workflow_read_only_and_native(self):
        workflow = (fixtures.ROOT / '.github/workflows/package-managers.yml').read_text()
        for text in ('types: [published]', 'workflows: [Source release]', 'workflow_dispatch:',
                     'contents: read', 'attestations: read', 'runs-on: macos-15', 'runs-on: windows-2022',
                     'actions/upload-artifact@', 'path: review/', 'needs.macos.outputs.tools'):
            self.assertIn(text, workflow)
        for text in (': write', 'secrets.', 'gh release upload', 'pull_request_target'):
            self.assertNotIn(text, workflow)
