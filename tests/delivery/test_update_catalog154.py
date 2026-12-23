"""Exercise both CI steps offline with disposable keys and a synthetic release."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery import release_provenance as origin
from tests.support.offline_guard import offline_network
from tests.delivery.test_sign_update import VERSION, dmg, pe


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('update_catalog', ROOT / 'packaging/update_catalog.py')
ci = importlib.util.module_from_spec(spec)
with patch.object(sys, 'path', sys.path.copy()):
    spec.loader.exec_module(ci)
TAG = 'v' + VERSION
COMMIT = 'f' * 40


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class CatalogCI(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.directory = self.home / 'desktop-update'
        self.output = self.directory / 'updates.json'
        self.report = self.home / 'outputs'
        key = Ed25519PrivateKey.generate()
        self.seed = key.private_bytes_raw().hex()
        self.public = key.public_key().public_bytes_raw().hex()
        self.enterContext(patch.dict(os.environ, GITHUB_REPOSITORY=origin.REPOSITORY, GITHUB_SHA=COMMIT,
                                     GITHUB_EVENT_NAME='workflow_dispatch', RELEASE_TAG=TAG,
                                     GITHUB_REF='refs/heads/main', DEFAULT_BRANCH='main',
                                     MIN_DATA_SCHEMA='1', RUNNER_TEMP=str(self.home), GITHUB_OUTPUT=str(self.report),
                                     UPDATE_PUBLIC_KEY=self.public))
        self.enterContext(patch.object(ci.branding, 'PRODUCT_VERSION', VERSION))
        self.gh = self.enterContext(patch.object(origin, 'gh', side_effect=self.github))
        self.assets = {name: b'other assets' for name in origin.asset_names(TAG)}
        self.names = {f'proxy-workbench-{VERSION}-{target}' for target in ci.check.TARGETS}
        for name in self.names:
            self.assets[name] = pe() if name.endswith('.exe') else name.encode() + dmg()
        self.assets[origin.INDEX] = origin.checksum_bytes({k: digest(v) for k, v in self.assets.items()})
        self.release = dict(tag_name=TAG, draft=False, prerelease=False, published_at='2026-01-01T00:00:00Z',
                            assets=[dict(name=k, state='uploaded', digest='sha256:' + digest(v),
                                         uploader=dict(login='github-actions[bot]')) for k, v in self.assets.items()])
        self.attested = []

    def github(self, *args, **kwargs):
        if args[0] == 'api':
            if args[-1] == f'repos/{origin.REPOSITORY}/releases/tags/{TAG}':
                return json.dumps(self.release).encode()
            self.assertEqual(args[-1], f'repos/{origin.REPOSITORY}/git/ref/tags/{TAG}')
            return json.dumps(dict(ref='refs/tags/' + TAG, object=dict(type='commit', sha=COMMIT))).encode()
        if args[:2] == ('release', 'download'):
            self.assertEqual(args[2:7], (TAG, '--repo', origin.REPOSITORY, '--dir', str(self.directory)))
            self.assertEqual(set(args[8::2]), self.names | {origin.INDEX})
            for name in args[8::2]:
                (self.directory / name).write_bytes(self.assets[name])
            return b''
        self.assertEqual(args[:2], ('attestation', 'verify'))
        self.assertEqual(args[3:], ('--repo', origin.REPOSITORY, '--signer-workflow', origin.WORKFLOW,
                                    '--source-digest', COMMIT))
        self.attested.append(Path(args[2]).name)
        return b''

    def stage(self, stage, *, failed=False):
        stdin = io.StringIO(self.seed + '\n' if stage == 'sign' else '')
        self.gh.reset_mock()
        with patch.object(sys, 'stdin', stdin), redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(ci.main([stage]), int(failed), err.getvalue())
        self.assertNotIn(self.seed, out.getvalue() + err.getvalue())
        if stage == 'fetch':
            self.assertFalse(self.output.exists())
            self.assertEqual(self.report.exists(), not failed)
            if not failed:
                os.environ['VERIFIED_DIGESTS'] = self.report.read_text().strip().removeprefix('digests=')
        else:
            self.gh.assert_not_called()
        return stdin.tell()

    def test_round_trip(self):
        self.stage('fetch')
        self.assertCountEqual(self.attested, self.names | {origin.INDEX})
        self.stage('sign')
        raw = self.output.read_text()
        self.assertNotIn(self.seed, raw)
        entries = ci.check._verify_catalog(json.loads(raw), self.public, require_newer=True)
        self.assertEqual(entries.keys(), self.names)
        for name, entry in entries.items():
            self.assertEqual(entry.sha256, digest(self.assets[name]))
            self.assertEqual(entry.extra['target_data_schema'], ci.db.SCHEMA_VERSION)

    def test_untrusted_or_unpublished_release_never_reaches_signing(self):
        for env in (dict(RELEASE_TAG=TAG + 'b1'), dict(RELEASE_TAG='v1.0.0'), dict(GITHUB_REPOSITORY='fork/repo'),
                    dict(GITHUB_EVENT_NAME='push'), dict(GITHUB_REF='refs/heads/Main'), dict(MIN_DATA_SCHEMA='0')):
            with patch.dict(os.environ, env):
                self.stage('fetch', failed=True)
                self.gh.assert_not_called()
        with patch.dict(os.environ, GITHUB_SHA='a' * 40):
            self.stage('fetch', failed=True)
        for change in (dict(draft=True), dict(prerelease=True), dict(published_at=None),
                       dict(assets=self.release['assets'][:-1])):
            with patch.dict(self.release, change):
                self.stage('fetch', failed=True)
        self.assertFalse(self.directory.exists())

    def test_bad_download(self):
        self.assets[next(iter(self.names))] += b'changed'
        self.stage('fetch', failed=True)
        self.assertEqual(self.attested, [])

    def test_missing_attestation(self):
        def refuse(*args, **kwargs):
            if args[0] == 'attestation':
                raise origin.VerificationError('attestation')
            return self.github(*args, **kwargs)
        self.gh.side_effect = refuse
        self.stage('fetch', failed=True)

    def test_changed_inputs_and_wrong_key(self):
        self.stage('fetch')
        path = self.directory / next(iter(self.names))
        raw = path.read_bytes()
        path.write_bytes(raw + b'changed')
        self.assertEqual(self.stage('sign', failed=True), 0)
        path.write_bytes(raw)
        with patch.dict(os.environ, UPDATE_PUBLIC_KEY='ab' * 32):
            self.stage('sign', failed=True)
        self.assertFalse(self.output.exists())

    def test_invalid_signature_on_disk_refused_even_when_signer_succeeded(self):
        write = ci.sign_update.write_new

        def tamper(path, raw):
            payload = json.loads(raw)
            payload['signature'] = payload['entries'][next(iter(self.names))]['signature']
            write(path, json.dumps(payload).encode())
        with patch.object(ci.sign_update, 'write_new', side_effect=tamper):
            self.stage('fetch')
            self.stage('sign', failed=True)
        self.assertTrue(self.output.exists())

    def test_workflow_only_prepares_a_review_artifact(self):
        workflow = (ROOT / '.github/workflows/update-catalog.yml').read_text(encoding='utf-8')
        for value in ('workflow_dispatch:', 'github.actor == github.repository_owner',
                      "vars.PREPARE_UPDATE_CATALOG == 'true'", 'github.event.repository.default_branch',
                      'environment: desktop-update-catalog', 'contents: read', 'attestations: read',
                      'ref: ${{ github.sha }}', 'persist-credentials: false', 'vars.UPDATE_PUBLIC_KEY',
                      'steps.verify.outputs.digests', 'path: ${{ runner.temp }}/desktop-update/updates.json'):
            self.assertIn(value, workflow)
        for value in (': write', 'release:', 'push:', 'pull_request', 'workflow_run:', 'gh release upload'):
            self.assertNotIn(value, workflow)
        self.assertEqual(workflow.count('secrets.'), 1)
        self.assertLess(workflow.index('update_catalog.py fetch'), workflow.index('secrets.UPDATE_SIGNING_SEED'))
        self.assertLess(workflow.index('update_catalog.py sign'), workflow.index('actions/upload-artifact@'))
