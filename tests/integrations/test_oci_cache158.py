"""Offline OCI layout transfer through the product entry point, without a listener."""
from contextlib import redirect_stderr
import io
import json
import os
import shutil
from unittest import skipUnless
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations import oci_cache as oci
from tests.integrations.test_oci_cache140 import LayoutFixture, encode, sha


class TransferTests(LayoutFixture):
    def setUp(self):
        super().setUp()
        self.transfer = self.base / 'offline copy'
        self.receiving = self.base / 'second cache'
        self.name = 'ci/team/base'
        self.digest = self.one['digest']
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network access')))

    def export(self, *, name=None, digest=None, layout=None, ok=True):
        return self.cli('export', '--layout', layout or self.transfer, '--name', name or self.name,
                        '--digest', digest or self.digest, ok=ok)

    def receive(self, ok=True):
        return self.cli('add', '--layout', self.transfer, '--name', 'local/base',
                        '--digest', self.digest, cache=self.receiving, ok=ok)

    def test_only_selected_root_and_no_cache_metadata(self):
        first = self.add(self.one)
        self.add(self.two, 'private/unrelated')
        self.export(name='private/unrelated', ok=False)
        self.export(digest=self.two['digest'], ok=False)
        self.export(digest='latest', ok=False)
        self.assertFalse(self.transfer.exists())
        shutil.rmtree(self.layout)
        result = self.export()
        self.assertEqual(result, dict(ok=True, bytes=first['bytes'], objects=3))
        self.assertEqual(json.loads((self.transfer / 'oci-layout').read_bytes()), {'imageLayoutVersion': '1.0.0'})
        self.assertEqual(json.loads((self.transfer / 'index.json').read_bytes()),
                         dict(schemaVersion=2, mediaType=oci.INDEX, manifests=[self.one]))
        blobs = self.transfer / 'blobs/sha256'
        expected = {self.transfer / 'oci-layout', self.transfer / 'index.json', blobs.parent, blobs}
        for desc in (self.one, self.config, self.layer):
            file = blobs / desc['digest'][7:]
            expected.add(file)
            self.assertEqual(sha(file.read_bytes()), desc['digest'])
            self.assertEqual(file.stat().st_size, desc['size'])
            self.assertFalse(file.samefile(self.cache / file.name))
        self.assertEqual(set(self.transfer.rglob('*')), expected)
        if os.name == 'posix':
            for path in expected | {self.transfer}:
                self.assertEqual(path.stat().st_mode & 0o077, 0)
        shutil.rmtree(self.cache)
        self.assertEqual(self.receive(), first)
        self.assertEqual(self.receive()['reused_bytes'], first['bytes'])
        self.assertEqual(self.cli('verify', '--allow', 'local/base@' + self.digest, cache=self.receiving), result)

    def test_pinned_index_round_trip_and_unadmitted_child(self):
        inner = self.blob(encode(dict(schemaVersion=2, manifests=[self.one, self.two])), oci.INDEX)
        self.digest = self.index(inner)
        first = self.add(dict(digest=self.digest))
        self.export(digest=self.one['digest'], ok=False)
        self.assertFalse(self.transfer.exists())
        self.assertEqual(self.export()['objects'], 8)
        self.assertEqual(self.receive(), first)
        self.assertEqual((self.receiving / self.digest[7:]).read_bytes(), (self.layout / 'index.json').read_bytes())
        self.cli('verify', '--allow', 'local/base@' + self.one['digest'], cache=self.receiving, ok=False)

    def test_damaged_missing_or_wrong_reference_never_publishes(self):
        self.add(self.one)
        for desc in (self.one, self.config, self.layer):
            file = self.cache / desc['digest'][7:]
            original = file.read_bytes()
            file.write_bytes(b'X' * len(original))
            self.assertEqual(self.export(ok=False)['code'], 'digest_mismatch')
            self.assertFalse(self.transfer.exists())
            saved = file.rename(self.base / file.name)
            self.export(ok=False)
            saved.rename(file).write_bytes(original)
        ref = next(self.cache.glob('ref-*'))
        ref.write_bytes(encode(self.two))
        self.assertEqual(self.export(ok=False)['code'], 'wrong_reference')
        self.assertFalse(self.transfer.exists())
        self.assertFalse(list(self.base.glob('.export-*')))

    def test_changed_transfer_fails_even_on_cache_hits(self):
        self.add(self.one)
        self.export()
        self.receive()
        for desc in (self.one, self.config, self.layer):
            file = self.transfer / 'blobs/sha256' / desc['digest'][7:]
            file.write_bytes(b'X' * desc['size'])
            self.assertEqual(self.receive(ok=False)['code'], 'digest_mismatch')
            file.unlink()
            self.receive(ok=False)
            file.write_bytes((self.cache / file.name).read_bytes())
        index = self.transfer / 'index.json'
        index.write_bytes(encode(dict(schemaVersion=2, manifests=[self.one, dict(self.one, size=1)])))
        self.assertEqual(self.receive(ok=False)['code'], 'conflicting_descriptor')

    @skipUnless(os.name == 'posix', 'needs local links')
    def test_links_in_cache_output_and_transfer_are_refused(self):
        self.add(self.one)
        alias = self.base / 'alias'
        alias.symlink_to(self.base)
        self.export(layout=alias / self.transfer.name, ok=False)
        self.transfer.symlink_to(self.base / 'missing')
        self.export(ok=False)
        self.transfer.unlink()
        for file in (next(self.cache.glob('ref-*')), self.cache / self.layer['digest'][7:]):
            saved = file.rename(self.base / file.name)
            file.symlink_to(saved)
            self.export(ok=False)
            file.unlink()
            saved.rename(file)
        self.export()
        layer = self.transfer / 'blobs/sha256' / self.layer['digest'][7:]
        layer.unlink()
        layer.symlink_to(self.cache / layer.name)
        self.receive(ok=False)
        self.assertFalse(list(self.receiving.iterdir()))

    def test_no_overwrite_even_if_another_process_wins(self):
        self.add(self.one)
        self.export(layout=self.cache / 'layout', ok=False)
        publish = oci.corporate_bundle._publish

        def race(fd, source, target):
            if str(target) in (str(self.transfer), self.transfer.name):
                self.transfer.mkdir()
            publish(fd, source, target)

        with patch.object(oci.corporate_bundle, '_publish', race):
            self.assertEqual(self.export(ok=False)['code'], 'layout_exists')
        self.assertFalse(list(self.transfer.iterdir()))
        marker = self.transfer / 'keep'
        marker.write_bytes(b'original')
        self.assertEqual(self.export(ok=False)['code'], 'layout_exists')
        self.assertEqual(marker.read_bytes(), b'original')
        self.assertFalse(list(self.base.glob('.export-*')))

    def test_incomplete_or_unexpected_staged_content_is_not_published(self):
        self.add(self.one)
        write = oci.corporate_bundle.publish_private_file

        def change(path, data):
            write(path, data)
            if path.name == 'index.json':
                (path.parent / relative).write_bytes(b'changed')

        with patch.object(oci.corporate_bundle, 'publish_private_file', change):
            for relative in ('index.json', 'blobs/sha256/' + self.layer['digest'][7:], 'private'):
                self.export(ok=False)
                self.assertFalse(self.transfer.exists())
                self.assertFalse(list(self.base.glob('.export-*')))

    def test_no_duplicate_selection_or_registry_options(self):
        self.add(self.one)
        args = ['oci-cache', 'export', '--cache', str(self.cache), '--layout', str(self.transfer),
                '--name', self.name, '--digest', self.digest]
        for extra in (['--digest', self.two['digest']], ['--name', 'other'], ['--allow-registry', 'invalid']):
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit) as exc:
                __main__.main(args + extra)
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code='invalid_arguments'))
        self.assertFalse(self.transfer.exists())
