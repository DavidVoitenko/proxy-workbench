"""Recognize historical release attachments without claiming an attestation."""
from contextlib import redirect_stdout, redirect_stderr
import dataclasses
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.delivery import release_inventory as inv
from tests.support.offline_guard import offline_network


class Snapshot(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.home / 'metadata.json'
        self.folder = self.home / 'assets'
        self.folder.mkdir()
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.tag = 'v3.2.0'

    def document(self):
        ref = inv._RELEASES[self.tag]
        sums = inv._checksums(self.tag, ref)
        actors = dict(id=ref.uploader[0], type=ref.uploader[1], login='unused-private-label')
        return dict(id=ref.number, tag_name=self.tag, target_commitish=ref.commit, draft=False, prerelease=False,
                    url=f'{inv._BASE}/releases/{ref.number}', html_url=f'{inv.PROJECT_URL}/releases/tag/{self.tag}',
                    body='untrusted-private-note', assets=[
                        dict(id=number, name=name, size=size, digest='sha256:' + sums[name],
                             state='uploaded', uploader=actors, url=f'{inv._BASE}/releases/assets/{number}',
                             browser_download_url=f'{inv.PROJECT_URL}/releases/download/{self.tag}/{name}')
                        for name, (number, size) in ref.assets.items()])

    def command(self, data, *args, status=0):
        self.path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        with (redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err,
              patch.object(httpx, 'Client', side_effect=AssertionError('unexpected HTTP client'))):
            code = __main__.main(['verify-release', 'inventory', self.tag, '--metadata', str(self.path),
                                  *map(str, args), '--json'])
        self.assertEqual((code, err.getvalue()), (status, ''), out.getvalue())
        for marker in ('private', 'github.com/', str(self.home)):
            self.assertNotIn(marker, out.getvalue())
        result = json.loads(out.getvalue())
        self.assertFalse(result['publisher_verified'] or result['origin_verified'])
        return result

    def test_offline_metadata_only_has_no_trust_or_download_claim(self):
        for self.tag, count in (('v3.1.0', 20), ('v3.2.0', 12)):
            doc = self.document()
            doc['assets'].reverse()
            meta = self.command(doc)
            self.assertEqual(meta['code'], 'snapshot_match')
            self.assertEqual(meta['downloads'], 'not_checked')
            self.assertEqual(meta['matched_assets'], count)

    def test_same_bytes_new_asset_number_and_other_changes(self):
        for key, value, reason in (('id', 1, 'asset_id_changed'), ('id', False, 'asset_id_changed'),
                                    ('size', 1, 'content_changed'), ('digest', 'sha256:' + '0'*64, 'content_changed'),
                                    ('url', 'https://private.invalid/', 'asset_changed'),
                                    ('browser_download_url', 'https://private.invalid/', 'asset_changed'),
                                    ('uploader', {}, 'uploader_changed'), ('state', 'open', 'asset_changed')):
            data = self.document()
            first = data['assets'][0]
            first[key] = value
            with self.subTest(field=key):
                report = self.command(data, status=1)
                self.assertEqual(report['differences'], {first['name']: reason})
        data = self.document()
        data['assets'].pop()
        data['assets'].append({'name': '../private-unknown'})
        failed = self.command(data, status=1)
        self.assertEqual(failed['unexpected_assets'], 1)
        self.assertEqual(list(failed['differences'].values()), ['missing'])

    def test_no_unknown_releases_mixed_sources_or_malformed_input(self):
        for data in (b'{"id":2,"id":2}', b' ' * (inv.version_notice.MAX_RESPONSE + 1), b'{}', b'[]'):
            self.assertFalse(self.command(data, status=1)['ok'])
        data = self.document()
        data['assets'].append(data['assets'][0])
        self.assertEqual(self.command(data, status=1)['code'], 'invalid_metadata')
        for change in (dict(id=11), dict(target_commitish='f'*40), dict(draft=True),
                       dict(prerelease=0), dict(tag_name='v3.1.0'), dict(url='private')):
            self.assertEqual(self.command(dict(self.document(), **change), status=1)['code'], 'release_changed')
        with patch.object(httpx, 'Client', side_effect=AssertionError('unexpected network')):
            with self.assertRaises(ValueError):
                inv.compare(self.tag)
            for args in (['v4.0.0', '--github'], [self.tag], [self.tag, '--github', '--metadata', 'unknown']):
                with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                    __main__.main(['verify-release', 'inventory', *args])

    def test_explicit_fixed_https_origin_no_authentication_or_redirects(self):
        data = self.document()
        calls = []
        def answer(request):
            calls.append(str(request.url))
            self.assertEqual(request.method, 'GET')
            self.assertNotIn('Authorization', request.headers)
            self.assertNotIn('Cookie', request.headers)
            return httpx.Response(200, json=data)
        report = inv.compare(self.tag, github=True, transport=httpx.MockTransport(answer))
        self.assertEqual(calls, [f'{inv._BASE}/releases/tags/{self.tag}'])
        self.assertTrue(report['ok'])
        self.assertEqual(report['downloads'], 'not_checked')
        def redirected(request):
            self.assertEqual(str(request.url), calls[0])
            return httpx.Response(302, headers={'Location':'https://private.invalid/'})
        report = inv.compare(self.tag, github=True, transport=httpx.MockTransport(redirected))
        self.assertEqual(report['code'], 'github_unavailable')

    def test_all_files_are_local_and_must_still_match_at_the_end(self):
        payload = b'local synthetic build'
        name = 'Workbench.test'
        expected = hashlib.sha256(payload).hexdigest()
        ref = dataclasses.replace(inv._RELEASES[self.tag], assets={name: (145, len(payload))})
        self.enterContext(patch.dict(inv._RELEASES, {self.tag:ref}))
        self.enterContext(patch.object(inv, '_checksums', return_value={name: expected}))
        current = self.folder / name
        current.write_bytes(payload)
        data = self.document()
        self.assertEqual(self.command(data, '--all', self.folder)['downloads'], 'match')
        current.write_bytes(b'changed')
        self.assertEqual(self.command(data, '--all', self.folder, status=1)['mismatched'], [name])
        current.write_bytes(payload)
        extra = self.folder / 'private-unexpected'
        extra.write_bytes(b'irrelevant')
        self.assertEqual(self.command(data, '--all', self.folder, status=1)['unexpected_files'], 1)
        extra.unlink()
        original = inv.proof.file_digest
        def changed(path, stamp):
            result = original(path, stamp)
            self.path.write_bytes(b'changed')
            return result
        with patch.object(inv.proof, 'file_digest', side_effect=changed):
            failed = self.command(data, '--all', self.folder, status=1)
        self.assertEqual(failed['code'], 'changed_during_check')
        self.assertFalse(failed['ok'])
