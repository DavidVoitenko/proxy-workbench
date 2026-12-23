"""Resumable pair previews through the public CLI with temporary keys and fake buckets."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import releases as catalog
from tests.delivery.catalog import test_asset196 as pairs, test_asset_catalog149 as fixtures


_PREVIEW = ('--preview', '--resume', *pairs._MIRRORS)
_FIRST = 'storage.googleapis.com'
_BACKUP = 's3.amazonaws.com'


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class ResumablePreview(unittest.TestCase):
    def setUp(self):
        pair = pairs.PairUpdate()
        self.addCleanup(pair.doCleanups)
        pair.setUp()
        self.app = pair.app
        self.update = pair.update
        self.app.select(7)
        self.before = self.app.selection.read_bytes()
        pair.publish(8)
        self.pending = self.app.cache / ('.pwb-resume-' + self.app.pins[8])
        self.final = self.app.cache / 'v8'

    def interrupt(self):
        def reply(host, path, deadline):
            if path.endswith('/source_bundle.json'):
                return fixtures.Response(status=503)
            return fixtures.Response((self.app.home / 'v8' / path.split('/')[-1]).read_bytes())

        self.app.http.side_effect = reply
        self.assertEqual(self.update(8, *_PREVIEW)['code'], 'download_failed')
        self.assertEqual([call.args[0] for call in self.app.http.call_args_list], [_FIRST] * 4 + [_BACKUP])
        self.assertEqual({path.name for path in self.pending.iterdir()},
                         {'catalog.json', 'catalog.sig', 'check_bundle.json'})
        self.assertFalse(self.final.exists())
        self.assertEqual(self.app.selection.read_bytes(), self.before)
        self.app.http.reset_mock()
        self.app.http.side_effect = self.app.reply

    def test_resume_only_missing_file_then_select_and_restore_whole_pair(self):
        self.interrupt()
        app = self.app
        plan = self.update(8, *_PREVIEW)
        self.assertEqual(plan['code'], 'bundle_selection_planned')
        self.assertEqual(plan['reused_assets'], ['check_bundle'])
        self.assertEqual([(call.args[0], call.args[1].split('/')[-1]) for call in app.http.call_args_list],
                         [(_FIRST, 'source_bundle.json'), (_BACKUP, 'source_bundle.json')])
        self.assertFalse(self.pending.exists())
        self.assertEqual(app.selection.read_bytes(), self.before)
        app.http.reset_mock()
        cached = self.update(8, *_PREVIEW)
        self.assertEqual(cached['reused_assets'], ['check_bundle', 'source_bundle'])
        self.assertEqual(cached['select_sha256'], plan['select_sha256'])
        token = plan['select_sha256']
        with patch.object(os, 'replace', side_effect=OSError):
            self.assertFalse(self.update(8, '--select-bundles', token)['ok'])
        self.assertEqual(app.selection.read_bytes(), self.before)
        self.assertEqual(self.update(8, '--select-bundles', token)['current']['version'], 8)
        self.assertEqual(self.update(8, *_PREVIEW)['code'], 'bundles_current')
        restored = app.choose(7, '--restore-bundles', app.choose(7)['restore_sha256'])
        self.assertEqual(restored['current']['version'], 7)
        self.assertEqual(restored['highest_version'], 8)
        for command in ('source-bundle', 'check-bundle'):
            self.assertEqual(app.invoke(command, 'preview', '@signed', '--data', app.data)[0], 0)
        self.assertEqual(self.update(8, *_PREVIEW)['code'], 'version_not_newer')
        app.http.assert_not_called()

    def test_interrupted_publication_retries_without_http(self):
        publish = catalog.files._publish

        def stop(fd, source, target):
            if str(target).endswith('v8'):
                raise KeyboardInterrupt
            publish(fd, source, target)

        with patch.object(catalog.files, '_publish', side_effect=stop), self.assertRaises(KeyboardInterrupt):
            self.update(8, *_PREVIEW)
        self.assertFalse(self.final.exists())
        self.assertEqual(self.app.selection.read_bytes(), self.before)
        self.app.http.reset_mock()
        self.assertEqual(self.update(8, *_PREVIEW)['reused_assets'], ['check_bundle', 'source_bundle'])
        self.app.http.assert_not_called()

    def test_reauthenticate_before_any_further_requests(self):
        self.interrupt()
        for name, code in [('catalog.sig', 'invalid_catalog_signature'), ('check_bundle.json', 'asset_mismatch')]:
            path = self.pending / name
            raw = path.read_bytes()
            for corrupt in (raw[:-1], raw[:-1] + bytes([raw[-1] ^ 1])):
                path.write_bytes(corrupt)
                self.assertEqual(self.update(8, *_PREVIEW)['code'], code)
            path.write_bytes(raw)
        expires = json.loads((self.pending / 'catalog.json').read_bytes())['expires_at']
        with patch.object(catalog.time, 'time', return_value=expires):
            self.assertEqual(self.update(8, *_PREVIEW)['code'], 'catalog_expired')
        self.assertEqual(self.update(9, *_PREVIEW, pin=self.app.pins[8])['code'], 'version_mismatch')
        (self.pending / 'extra').write_bytes(b'unknown')
        self.assertEqual(self.update(8, *_PREVIEW)['code'], 'unexpected_mirror_file')
        self.assertFalse(self.final.exists())
        self.assertEqual(self.app.selection.read_bytes(), self.before)
        self.app.http.assert_not_called()

    def test_bad_mirror_object_never_advances_or_publishes(self):
        self.interrupt()
        raw = (self.app.home / 'v8' / 'source_bundle.json').read_bytes()
        for invalid in (raw[:-1], raw + b'!', b'!' + raw[1:]):
            self.app.http.side_effect = [fixtures.Response(invalid)]
            self.assertEqual(self.update(8, *_PREVIEW)['code'], 'asset_mismatch')
            self.app.http.assert_called_once()
            self.assertEqual(self.app.http.call_args.args[0], _FIRST)
            self.app.http.reset_mock()
            self.assertFalse((self.pending / 'source_bundle.json').exists())
            self.assertFalse(self.final.exists())
            self.assertEqual(self.app.selection.read_bytes(), self.before)

    def test_requires_pinned_preview_and_newer_release(self):
        self.assertEqual(self.update(8, *_PREVIEW, pin='')['code'], 'catalog_pin_required')
        self.assertEqual(self.update(8, '--preview', '--resume')['code'], 'invalid_mirrors')
        self.assertEqual(self.update(8, '--select-bundles', '0' * 64, '--resume')['code'], 'preview_required')
        self.assertEqual(self.update(8, '--preview', '--resume', '--mirror', 'github')['code'], 'invalid_mirrors')
        self.app.http.assert_not_called()
        self.assertEqual(self.update(8, *_PREVIEW, pin='0' * 64)['code'], 'catalog_mismatch')
        self.assertFalse(list(self.app.cache.glob('.pwb-resume-*')))
        self.app.http.reset_mock()
        self.interrupt()
        self.app.fetch(9)
        self.assertEqual(self.update(8, *_PREVIEW)['code'], 'version_not_newer')
        self.assertFalse(self.final.exists())
        self.assertEqual(self.app.selection.read_bytes(), self.before)
        self.app.http.assert_not_called()
