"""One reviewed OCI selection delivered to independent offline caches via the CLI."""
from contextlib import redirect_stderr
import io
import json
import os
from unittest import skipUnless
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations import oci_cache as oci
from tests.integrations.test_oci_cache140 import LayoutFixture


def snapshot(folder):
    return {path.relative_to(folder): path.read_bytes() for path in folder.rglob('*') if path.is_file()}


class OfflineSetTests(LayoutFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network access')))
        self.first = self.add(self.one)
        self.second = self.add(self.two, 'ci/test')
        self.base_ref = 'ci/team/base@' + self.one['digest']
        self.test_ref = 'ci/test@' + self.two['digest']
        self.allow = ('--allow', self.base_ref, '--allow', self.test_ref)
        self.transfer = self.base / 'offline set'
        self.receiver = self.base / 'runner one'

    def pack(self, *allow, ok=True):
        return self.cli('pack', '--layout', self.transfer, *(allow or self.allow), ok=ok)

    def unpack(self, *allow, cache=None, ok=True):
        return self.cli('unpack', '--layout', self.transfer, *(allow or self.allow),
                        cache=cache or self.receiver, ok=ok)

    def test_one_layout_two_runners_shared_layer_and_no_unselected_content(self):
        index = self.index(self.one, self.two)
        self.add(dict(digest=index), 'ci/private')
        source = snapshot(self.cache)
        receipt = self.pack()
        logical = self.first['bytes'] + self.second['bytes']
        shared = self.layer['size']
        self.assertEqual(receipt, dict(ok=True, roots=2, objects=6, logical_bytes=logical,
                                       shared_bytes=shared, saved_bytes=shared, bytes=logical - shared))
        blobs = self.transfer / 'blobs/sha256'
        self.assertEqual(len(list(blobs.iterdir())), 6)
        self.assertFalse((blobs / index[7:]).exists())
        self.assertNotIn(b'ci/team', (self.transfer / 'index.json').read_bytes())
        self.assertFalse(list(self.transfer.rglob('ref-*')))
        for blob in blobs.iterdir():
            self.assertFalse(blob.samefile(self.cache / blob.name))
        packed = snapshot(self.transfer)
        for runner in (self.receiver, self.base / 'runner two'):
            self.assertEqual(self.unpack('--allow', self.test_ref, '--allow', self.base_ref, cache=runner), receipt)
            self.assertEqual(self.cli('verify', *self.allow, cache=runner),
                             dict(ok=True, bytes=receipt['bytes'], objects=6))
            self.cli('verify', '--allow', 'ci/private@' + index, cache=runner, ok=False)
            self.assertEqual(len(list(runner.iterdir())), 8)
            for path in runner.iterdir():
                self.assertEqual(path.read_bytes(), source[path.relative_to(runner)])
                if not path.name.startswith('ref-'):
                    self.assertFalse(path.samefile(blobs / path.name))
                if os.name == 'posix':
                    self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.assertEqual(snapshot(self.transfer), packed)
        self.assertEqual(snapshot(self.cache), source)

    def test_index_and_two_repositories_for_one_digest(self):
        index = self.index(self.one, self.two)
        self.add(dict(digest=index), 'ci/all')
        self.add(self.one, 'ci/alias')
        allow = ('--allow', 'ci/all@' + index, '--allow', self.base_ref,
                 '--allow', 'ci/alias@' + self.one['digest'])
        packed = self.pack(*allow)
        self.assertEqual(packed['roots'], 3)
        self.assertEqual(packed['objects'], 7)
        self.assertEqual(len(json.loads((self.transfer / 'index.json').read_bytes())['manifests']), 2)
        self.assertEqual(self.unpack(*allow), packed)
        self.cli('verify', *allow, cache=self.receiver)
        self.cli('verify', '--allow', self.test_ref, cache=self.receiver, ok=False)
        self.cli('verify', '--allow', 'ci/all@' + self.two['digest'], cache=self.receiver, ok=False)

    def test_must_match_local_pins_and_names_exactly(self):
        self.pack('--allow', self.base_ref, '--allow', 'unknown@' + self.two['digest'], ok=False)
        self.assertFalse(self.transfer.exists())
        self.pack()
        for allow in (('--allow', self.base_ref), ('--allow', self.base_ref, '--allow', self.base_ref),
                      ('--allow', self.test_ref, '--allow', 'alias@' + self.one['digest']),
                      ('--allow', 'ci/test:latest'), tuple(['--allow', self.base_ref] * 65)):
            self.unpack(*allow, ok=False)
            self.assertFalse(self.receiver.exists())
        args = ['oci-cache', 'unpack', '--layout', str(self.transfer), '--cache', str(self.receiver)]
        for extra in ([], [*self.allow, '--cache', str(self.cache)], [*self.allow, '--upstream', 'other']):
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit) as exc:
                __main__.main(args + extra)
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code='invalid_arguments'))
        self.assertFalse(self.receiver.exists())

    def test_bad_second_graph_or_metadata_fails_before_staging(self):
        self.pack()
        self.unpack()
        old = snapshot(self.receiver)
        target = self.base / 'replacement'
        with patch.object(oci, '_publication', side_effect=AssertionError('incomplete preflight')):
            for filename in ('index.json', 'oci-layout', 'blobs/sha256/' + self.other['digest'][7:],
                             'blobs/sha256/' + self.layer['digest'][7:]):
                path = self.transfer / filename
                raw = path.read_bytes()
                path.write_bytes(b'X' * len(raw))
                self.unpack(cache=target, ok=False)
                path.unlink()
                self.unpack(cache=target, ok=False)
                path.write_bytes(raw)
            extra = self.transfer / 'blobs/sha256' / ('a' * 64)
            extra.write_bytes(b'unapproved')
            self.assertEqual(self.unpack(cache=target, ok=False)['code'], 'unexpected_layout')
            self.assertEqual(self.unpack(ok=False)['code'], 'cache_exists')
            self.assertEqual(self.pack(ok=False)['code'], 'layout_exists')
        self.assertFalse(target.exists())
        self.assertEqual(snapshot(self.receiver), old)
        self.cli('verify', *self.allow, cache=self.receiver)

    def test_cross_graph_descriptor_conflict_and_damaged_cache_stop_pack(self):
        conflict = self.image(self.config, dict(self.layer, mediaType=oci.LAYERS[1]))
        self.index(conflict)
        self.add(conflict, 'ci/conflict')
        result = self.pack('--allow', self.base_ref, '--allow', 'ci/conflict@' + conflict['digest'], ok=False)
        self.assertEqual(result['code'], 'conflicting_descriptor')
        (self.cache / self.other['digest'][7:]).write_bytes(b'X' * self.other['size'])
        self.assertEqual(self.pack(ok=False)['code'], 'digest_mismatch')
        self.assertFalse(self.transfer.exists())

    def test_source_changes_after_preflight_are_checked_again(self):
        self.pack()
        stage = oci._stage_cache

        def mutate(*args, **kwargs):
            path.write_bytes(b'X' * path.stat().st_size)
            stage(*args, **kwargs)

        with patch.object(oci, '_stage_cache', mutate):
            for path in (self.transfer / 'blobs/sha256' / self.other['digest'][7:], self.transfer / 'index.json'):
                original = path.read_bytes()
                self.unpack(ok=False)
                self.assertFalse(self.receiver.exists())
                self.assertFalse(list(self.base.glob('.unpack-*')))
                path.write_bytes(original)

    @skipUnless(os.name == 'posix', 'needs local links')
    def test_links_and_nested_destinations(self):
        self.cli('pack', '--layout', self.cache / 'child', *self.allow, ok=False)
        self.pack()
        self.unpack(cache=self.transfer / 'child', ok=False)
        self.assertFalse((self.transfer / 'child').exists())
        path = self.transfer / 'blobs/sha256' / self.other['digest'][7:]
        path.unlink()
        path.symlink_to(self.cache / path.name)
        self.unpack(ok=False)
        self.assertFalse(self.receiver.exists())

    def test_damaged_staging_or_late_destination_cannot_replace_data(self):
        self.pack()
        write = oci.corporate_bundle.publish_private_file

        def corrupt(path, raw):
            write(path, raw)
            (path.parent / self.other['digest'][7:]).write_bytes(b'X' * self.other['size'])

        with patch.object(oci.corporate_bundle, 'publish_private_file', corrupt):
            self.assertEqual(self.unpack(ok=False)['code'], 'digest_mismatch')
        self.assertFalse(self.receiver.exists())
        publish = oci.corporate_bundle._publish

        def race(fd, source, target):
            if str(target) in (str(self.receiver), self.receiver.name):
                self.receiver.mkdir()
                (self.receiver / 'keep').write_bytes(b'previous data')
            publish(fd, source, target)

        with patch.object(oci.corporate_bundle, '_publish', race):
            self.assertEqual(self.unpack(ok=False)['code'], 'cache_exists')
        self.assertEqual(list(snapshot(self.receiver).values()), [b'previous data'])
        self.assertFalse(list(self.base.glob('.unpack-*')))
