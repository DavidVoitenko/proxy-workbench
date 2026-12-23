"""Fake GitHub including a real preparation round trip with ephemeral test keys."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import sys
import unittest
from unittest.mock import patch, MagicMock
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery import release_provenance as origin
from tests.delivery import test_update_catalog154 as prepare
from tests.delivery.test_update_catalog154 import COMMIT, ROOT, TAG, digest

with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import attach_update_catalog as attach


def encoded(data):
    return json.dumps(data).encode()


class Attach(unittest.TestCase):
    def setUp(self):
        # The preparation fixture also installs the offline socket guard and a fake gh.
        self.ci = prepare.CatalogCI()
        self.addCleanup(self.ci.doCleanups)
        self.ci.setUp()
        self.ci.stage('fetch')
        self.ci.stage('sign')
        self.ci.attested.clear()
        self.raw = self.ci.output.read_bytes()
        self.enterContext(patch.dict(os.environ, GITHUB_ACTOR=attach.OWNER, GITHUB_TRIGGERING_ACTOR=attach.OWNER,
                                     GITHUB_RUN_ID='999', GITHUB_RUN_ATTEMPT='1', ATTACH_UPDATE_CATALOG='true',
                                     PREPARE_RUN_ID='123', GH_TOKEN='FAKE_TOKEN'))
        repo = dict(id=45, full_name=origin.REPOSITORY)
        self.run = dict(id=123, path='.github/workflows/update-catalog.yml', event='workflow_dispatch',
                        status='completed', conclusion='success', actor=dict(login=attach.OWNER),
                        triggering_actor=dict(login=attach.OWNER), head_sha=COMMIT, head_branch='main',
                        run_attempt=1, repository=repo, head_repository=repo)
        self.artifact = dict(id=456, name='desktop-update-catalog-123-1', expired=False,
                             workflow_run=dict(id=123, repository_id=45, head_repository_id=45,
                                               head_branch='main', head_sha=COMMIT))
        self.listing = dict(total_count=1, artifacts=[self.artifact])
        self.approvals = [dict(state='approved', environments=[dict(name='desktop-update-attachment')])]
        self.archive(self.raw)
        self.release = self.ci.release
        self.release['id'] = 789
        for index, item in enumerate(self.release['assets'], 1):
            item.update(id=index, size=len(self.ci.assets[item['name']]))
        self.uploaded = dict(name='updates.json', id=100, size=len(self.raw), state='uploaded',
                             digest='sha256:' + digest(self.raw), uploader=dict(login='github-actions[bot]'))
        self.posts = []
        self.failure = None
        self.location = 'https://store.blob.core.windows.net/path?token=FAKE_STORAGE'
        self.ci.gh.side_effect = self.github
        self.enterContext(patch.object(attach, 'HTTPSConnection', side_effect=self.connect))

    def archive(self, raw, *, name='updates.json', extra=False, mode=stat.S_IFREG):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            item = zipfile.ZipInfo(name)
            item.external_attr = mode << 16
            archive.writestr(item, raw, compress_type=zipfile.ZIP_DEFLATED)
            if extra:
                archive.writestr('extra', b'bad')
        self.zip = stream.getvalue()
        self.artifact.update(size_in_bytes=len(self.zip), digest='sha256:' + digest(self.zip))
        os.environ['CATALOG_SHA256'] = digest(raw)

    def github(self, *args, **kwargs):
        if args[0] == 'api':
            resources = {'999/approvals': self.approvals, '123': self.run, '123/artifacts': self.listing}
            for path, data in resources.items():
                if args[-1] == f'repos/{origin.REPOSITORY}/actions/runs/{path}':
                    return encoded(data)
        if args[:2] == ('release', 'download'):
            self.assertEqual(args[2:6], (TAG, '--repo', origin.REPOSITORY, '--dir'))
            self.assertEqual(set(args[8::2]), self.ci.names | {origin.INDEX})
            for name in args[8::2]:
                (Path(args[6]) / name).write_bytes(self.ci.assets[name])
            return b''
        return self.ci.github(*args, **kwargs)

    def connect(self, host, timeout):
        self.assertIn(host, ('api.github.com', 'uploads.github.com', 'store.blob.core.windows.net'))
        conn = MagicMock()
        response = conn.getresponse.return_value.__enter__.return_value

        def request(method, path, *, body, headers):
            if host == 'store.blob.core.windows.net':
                self.assertNotIn('Authorization', headers)
                self.assertEqual((method, path, body), ('GET', '/path?token=FAKE_STORAGE', None))
                response.status = 200
                response.read.return_value = self.zip
                return
            self.assertEqual(headers['Authorization'], 'Bearer FAKE_TOKEN')
            if host == 'api.github.com':
                self.assertEqual((method, path, body),
                                 ('GET', f'/repos/{origin.REPOSITORY}/actions/artifacts/456/zip', None))
                response.status = 302
                response.getheader.return_value = self.location
                return
            self.assertEqual((method, path), ('POST', f'/repos/{origin.REPOSITORY}/releases/789/assets?name=updates.json'))
            self.assertEqual(headers['Content-Type'], 'application/json')
            self.posts.append(body)
            if self.failure in (302, 422, 502):
                response.status = self.failure
                return
            self.release['assets'].append(self.uploaded)
            if self.failure == 'timeout':
                raise TimeoutError('FAKE_TOKEN')
            response.status = 201
            response.read.return_value = encoded(self.uploaded)
            if self.failure == 'swapped':
                self.release['assets'][-1] = dict(self.uploaded, id=101)
        conn.request.side_effect = request
        return conn

    def execute(self, *, success=False, posted=False):
        self.posts.clear()
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(attach.main(), int(not success), err.getvalue())
        self.assertEqual(self.posts, [self.raw] if posted else [])
        for private in ('FAKE_STORAGE', 'FAKE_TOKEN', self.ci.seed):
            self.assertNotIn(private, out.getvalue() + err.getvalue())
        if not success:
            self.assertIn('Do not retry' if posted else 'No upload attempted', err.getvalue())
        return out.getvalue()

    def test_round_trip_once_no_replacement(self):
        output = self.execute(success=True, posted=True)
        for expected in (TAG, COMMIT, '123', digest(self.raw)):
            self.assertIn(expected, output)
        self.assertCountEqual(self.ci.attested, self.ci.names | {origin.INDEX})
        self.execute()

    def test_manual_gates_before_network(self):
        self.ci.gh.reset_mock()
        for key, value in dict(GITHUB_REPOSITORY='fork/repo', GITHUB_ACTOR='outsider', GITHUB_TRIGGERING_ACTOR='other',
                               GITHUB_EVENT_NAME='push', GITHUB_RUN_ATTEMPT='2', ATTACH_UPDATE_CATALOG='false',
                               GITHUB_REF='refs/heads/another', PREPARE_RUN_ID='123/../run', RELEASE_TAG=TAG + 'b1',
                               CATALOG_SHA256='short', UPDATE_PUBLIC_KEY='').items():
            with self.subTest(key=key), patch.dict(os.environ, {key: value}):
                self.execute()
        self.ci.gh.assert_not_called()
        for reviews in ([], [dict(state='approved', environments=[dict(name='wrong')])],
                        [dict(state='rejected', environments=[dict(name=attach.ENVIRONMENT)])]):
            with patch.object(self, 'approvals', reviews):
                self.execute()

    def test_other_run_attempt_or_artifact(self):
        for changed in (dict(id=111), dict(event='push'), dict(path='.github/workflows/other.yml'),
                        dict(status='queued'), dict(conclusion='failure'), dict(run_attempt=2), dict(head_branch='pr'),
                        dict(head_sha='a' * 40), dict(head_repository=dict(id=45, full_name='other/project')),
                        dict(actor=dict(login='other')), dict(triggering_actor=dict(login='other'))):
            with self.subTest(changed=changed), patch.dict(self.run, changed):
                self.execute()
        for changed in (dict(id='../456'), dict(expired=True), dict(name='desktop-update-catalog-123-2'),
                        dict(size_in_bytes=attach.MAX_ZIP + 1), dict(digest='sha256:' + '0' * 64)):
            with self.subTest(changed=changed), patch.dict(self.artifact, changed):
                self.execute()
        with patch.dict(self.listing, total_count=2):
            self.execute()
        with patch.dict(self.artifact['workflow_run'], head_repository_id=90):
            self.execute()
        with patch.object(self, 'location', 'https://store.blob.core.windows.net@evil.test/path'):
            self.execute()

    def test_archive_members_and_reviewed_digest(self):
        with patch.dict(os.environ, CATALOG_SHA256='0' * 64):
            self.execute()
        for kwargs in (dict(name='../updates.json'), dict(extra=True), dict(mode=stat.S_IFLNK)):
            self.archive(self.raw, **kwargs)
            self.execute()
        self.archive(b'x' * (attach.check.MAX_MANIFEST + 1))
        self.execute()

    def test_signatures_and_complete_catalog(self):
        with patch.dict(os.environ, UPDATE_PUBLIC_KEY='ab' * 32):
            self.execute()
        self.archive(b'{"version":"1.0.0",' + self.raw[1:])
        self.execute()
        payload = json.loads(self.raw)
        key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(self.ci.seed))
        payload['signature'] = 'bad'
        self.archive(encoded(payload))
        self.execute()
        name = next(iter(self.ci.names))
        payload['entries'][name]['signature'] = 'bad'
        for incomplete in (False, True):
            if incomplete:
                payload['entries'].pop(name)
            message = attach.check._signed_fields(payload, catalog=True)
            payload['signature'] = base64.b64encode(key.sign(message)).decode()
            self.archive(encoded(payload))
            self.execute()

    def test_release_checks_before_upload(self):
        assets = self.release['assets']
        for changed in (dict(prerelease=True), dict(draft=True), dict(published_at=None), dict(immutable=True),
                        dict(tag_name='v1.0.0'), dict(assets=assets[:-1]), dict(assets=assets + [self.uploaded]),
                        dict(assets=assets + [dict(self.uploaded, state='starter')])):
            with patch.dict(self.release, changed):
                self.execute()
        with patch.dict(next(a for a in assets if a['name'] in self.ci.names), size=1):
            self.execute()
        with patch.dict(assets[0], uploader=dict(login='other')):
            self.execute()
        with patch.dict(self.run, head_sha='a' * 40), patch.dict(self.artifact['workflow_run'], head_sha='a' * 40), \
                patch.dict(os.environ, GITHUB_SHA='a' * 40):
            self.execute()
        with patch.object(origin, 'verify_files', side_effect=origin.VerificationError('attestation')):
            self.execute()
        for obj, change in ((self.release, dict(id=998)), (self.run, dict(run_attempt=2)), (self.artifact, dict(id=57)),
                            (self.release, dict(assets=assets + [self.uploaded]))):
            with patch.dict(obj), patch.object(origin, 'verify_files', side_effect=lambda *args: obj.update(change)):
                self.execute()

    def test_no_retry_or_cleanup_on_uncertain_result(self):
        for failure in (302, 422, 502, 'swapped', 'timeout'):
            with self.subTest(failure=failure), patch.object(self, 'failure', failure), \
                    patch.dict(self.release, assets=list(self.release['assets'])):
                self.execute(posted=True)
                if failure == 'timeout':
                    self.execute()

    def test_wrong_upload_metadata_is_unconfirmed(self):
        for changed in (dict(uploader=dict(login='other')), dict(state='starter'), dict(id=None),
                        dict(name='updates-2.json'), dict(digest='sha256:' + '0' * 64), dict(size=1)):
            with self.subTest(changed=changed), patch.dict(self.uploaded, changed), \
                    patch.dict(self.release, assets=list(self.release['assets'])):
                self.execute(posted=True)

    def test_separate_owner_dispatch_and_no_signing_secret(self):
        workflow = (ROOT / '.github/workflows/attach-update-catalog.yml').read_text(encoding='utf-8')
        for required in ('workflow_dispatch:', 'github.actor == github.repository_owner', 'github.triggering_actor',
                         'github.event.repository.default_branch', "vars.ATTACH_UPDATE_CATALOG == 'true'",
                         "github.run_attempt == '1'", 'environment: desktop-update-attachment', 'permissions: {}',
                         'actions: read', 'attestations: read', 'contents: write', 'ref: ${{ github.sha }}',
                         'persist-credentials: false', 'vars.UPDATE_PUBLIC_KEY', 'inputs.tag', 'inputs.prepare_run_id',
                         'inputs.catalog_sha256', '/usr/bin/python3 -I packaging/attach_update_catalog.py'):
            self.assertIn(required, workflow)
        for forbidden in ('secrets.', 'SIGNING_SEED', 'workflow_run:', 'release:', 'push:', 'pull_request', 'schedule:'):
            self.assertNotIn(forbidden, workflow)
