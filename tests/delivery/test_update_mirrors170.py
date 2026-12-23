"""Desktop fetch through the public CLI with disposable fixtures and a memory-only transport."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as entry
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.vpn import distribution as dist
from tests.support.offline_guard import offline_network
from tests.delivery.test_sign_update import VERSION, dmg, pe, signer


def release(number):
    return f"{VERSION.rsplit('.', 1)[0]}.{number}"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class Reply(io.BytesIO):
    def __init__(self, raw=b'', status=200, **headers):
        super().__init__(raw)
        self.status = status
        self.headers = headers

    def getheader(self, name, default=None):
        return self.headers.get(name, default)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class UpdateMirrors(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.cache = self.home / 'cache'
        self.key = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
        self.public = self.key.public_key().public_bytes_raw().hex()
        self.enterContext(patch.object(check, 'sys', SimpleNamespace(platform='darwin')))
        self.enterContext(patch.object(check, '_windows_x64_available', return_value=True))
        self.machine = self.enterContext(patch.object(check.platform, 'machine', return_value='arm64'))
        self.transport = self.enterContext(patch.object(dist, '_response', side_effect=self.reply))
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.enterContext(patch.object(desktop, 'apply_update', side_effect=AssertionError('unexpected install')))
        self.prepare()

    def prepare(self, version=VERSION):
        self.version = version
        self.target = self.cache / ('v' + version)
        self.name = check._target(version)
        self.assets = {}
        entries = {}
        for suffix in check.TARGETS:
            path = self.home / f'proxy-workbench-{version}-{suffix}'
            self.assets[path.name] = pe() if suffix.endswith('.exe') else suffix.encode() + dmg()
            path.write_bytes(self.assets[path.name])
            entries[path.name], _ = signer.describe(path, min_data_schema=1, max_data_schema=db.SCHEMA_VERSION,
                                                   target_data_schema=db.SCHEMA_VERSION, public_key=self.public)
        self.fields = dict(format=check.CATALOG, version=version, entries=entries,
                           key_id=digest(bytes.fromhex(self.public)))
        self.sign()

    def sign(self):
        signed = signer.sign(self.fields, self.key.private_bytes_raw().hex(), self.public)
        self.catalog = json.dumps(signed).encode()
        return signed

    def reply(self, host, path, deadline):
        self.assertIn(host, ('storage.googleapis.com', 's3.amazonaws.com'))
        bucket = 'test-first' if host == 'storage.googleapis.com' else 'test-backup'
        self.assertFalse(self.target.exists())
        name = path.rsplit('/', 1)[1]
        self.assertIn(name, ('updates.json', self.name))
        self.assertEqual(path, f'/{bucket}/proxy-workbench/desktop/v{self.version}/{name}')
        raw = self.catalog if name == 'updates.json' else self.assets[name]
        return Reply(raw, **{'Content-Length': str(len(raw))})

    def cli(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            code = entry.main(['update-preflight', *map(str, args)])
        for marker in (str(self.home), self.public, self.key.private_bytes_raw().hex(), 'PRIVATE'):
            self.assertNotIn(marker, out.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual(code, int(not result['ok']))
        self.assertFalse(result['applied'])
        return result

    def fetch(self, *, version=None, public=None, pin=None, mirror='gcs:test-first'):
        self.transport.reset_mock()
        return self.cli('--fetch-version', version or self.version, '--cache', self.cache,
                        '--publisher-key', public or self.public, '--confirm-sha256', pin or digest(self.catalog),
                        '--mirror', mirror, '--mirror', 's3:test-backup')

    def test_round_trip_only_host_artifact_and_offline_preview(self):
        report = self.fetch()
        self.assertEqual(report['code'], 'update_fetched')
        self.assertEqual(report['artifact'], self.name)
        self.assertEqual(report['key_id'], self.fields['key_id'])
        self.assertEqual(report['catalog_sha256'], digest(self.catalog))
        self.assertEqual(report['sha256'], digest(self.assets[self.name]))
        self.assertEqual(report['size'], len(self.assets[self.name]))
        self.assertTrue(report['publisher_verified'] and report['package_verified'])
        self.assertEqual({p.name: p.read_bytes() for p in self.target.iterdir()},
                         {'updates.json': self.catalog, self.name: self.assets[self.name]})
        data = self.home / 'stopped'
        data.mkdir()
        result = self.cli('--catalog', self.target / 'updates.json', '--release-dir', self.target,
                          '--publisher-key', self.public, '--data', data)
        self.assertEqual(result['code'], 'preview_only')
        self.assertEqual(self.transport.call_count, 2)

    def test_windows_uses_same_catalog_and_local_pe_check(self):
        check.sys.platform = 'win32'
        self.machine.return_value = 'AMD64'
        self.name = check._target(self.version)
        self.assertEqual(self.fetch()['artifact'], self.name)
        self.assertEqual((self.target / self.name).read_bytes(), pe())

    def test_unavailable_package_uses_only_backup_package_and_same_pin(self):
        def fallback(host, path, deadline):
            if host == 'storage.googleapis.com' and path.endswith(self.name):
                return Reply(status=404)
            return self.reply(host, path, deadline)

        self.transport.side_effect = fallback
        with patch.object(dist, 'monotonic', return_value=100):
            self.assertTrue(self.fetch()['ok'])
        calls = self.transport.call_args_list
        self.assertEqual([(c.args[0], c.args[1].split('/')[-1]) for c in calls],
                         [('storage.googleapis.com', 'updates.json'), ('storage.googleapis.com', self.name),
                          ('s3.amazonaws.com', self.name)])
        self.assertEqual([c.args[2] for c in calls], [160, 160, 220])

    def test_failover_discards_partial_object_and_never_uses_another_catalog(self):
        class Interrupted(Reply):
            def read(self, size):
                if self.tell():
                    raise TimeoutError
                return super().read(size)

        self.transport.side_effect = [Reply(self.catalog), Interrupted(b'bad partial'), Reply(self.assets[self.name])]
        self.assertTrue(self.fetch()['ok'])
        self.assertEqual((self.target / self.name).read_bytes(), self.assets[self.name])
        self.assertEqual(self.transport.call_count, 3)

    def test_rejects_bad_options_before_network(self):
        args = ['--fetch-version', VERSION, '--cache', str(self.cache), '--publisher-key', self.public,
                '--mirror', 'gcs:test-first']
        for values in (args, [*args, '--confirm-sha256', digest(self.catalog), '--data', 'PRIVATE'],
                       ['--catalog', 'PRIVATE', '--data', 'unused', '--release-dir', '.', '--mirror', 'gcs:bucket']):
            with self.assertRaises(SystemExit) as exc, redirect_stderr(io.StringIO()) as err:
                entry.main(['update-preflight', *values])
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn('PRIVATE', err.getvalue())
        for bad in ('github', 's3:test-backup', 'gcs:bucket/file', 'https://PRIVATE.invalid', 's3:x?y'):
            self.assertEqual(self.fetch(mirror=bad)['code'], 'invalid_mirrors')
        for bad in ('1.0.0', '01.0.0', 'v' + VERSION, VERSION + '/PRIVATE', check.PRODUCT_VERSION):
            self.assertEqual(self.fetch(version=bad)['code'], 'newer_stable_version_required')
        self.assertEqual(self.fetch(public='PRIVATE')['code'], 'trusted_public_key_required')
        self.assertEqual(self.fetch(pin='PRIVATE')['code'], 'invalid_digest')
        self.machine.return_value = 'other'
        self.assertEqual(self.fetch()['code'], 'unsupported_desktop_target')
        self.transport.assert_not_called()
        self.assertFalse(self.cache.exists())

    def test_catalog_binding_and_all_signatures_precede_package_request(self):
        def refused(expected, **options):
            self.assertEqual(self.fetch(**options)['code'], expected)
            self.assertEqual(self.transport.call_count, 1)
            self.assertFalse(self.target.exists())

        refused('publisher_key_mismatch', public='ab' * 32)
        refused('catalog_mismatch', pin=digest(self.catalog + b'\n'))
        self.version = release(1)
        refused('version_mismatch')
        self.version = VERSION
        original = self.catalog
        self.catalog = b'{'
        refused('invalid_manifest')
        self.catalog = b'{"version":"0.0.1",' + original[1:]
        refused('duplicate_manifest_key')
        signed = self.sign()
        self.catalog = json.dumps(dict(signed, signature='invalid')).encode()
        refused('invalid_publisher_signature')
        other = next(k for k in signed['entries'] if k != self.name)
        signed['entries'][other]['size'] += 1
        signed['signature'] = base64.b64encode(self.key.sign(check._signed_fields(signed, catalog=True))).decode()
        self.catalog = json.dumps(signed).encode()
        refused('invalid_publisher_signature')
        self.fields['entries'][self.name]['url'] = 'https://PRIVATE.invalid/path'
        self.sign()
        refused('wrong_artifact_pointer')
        del self.fields['entries'][self.name]
        self.sign()
        refused('target_not_in_catalog')

    def test_signed_schema_downgrade_stops_before_installer(self):
        for pointer in self.fields['entries'].values():
            pointer['target_data_schema'] = db.SCHEMA_VERSION - 1
        self.sign()
        self.assertEqual(self.fetch()['code'], 'unsafe_schema_transition')
        self.assertEqual(self.transport.call_count, 1)
        self.assertFalse(self.target.exists())

    def test_bad_headers_bytes_and_container_never_published_or_retried(self):
        raw = self.assets[self.name]
        for make in (lambda: Reply(status=302, Location='https://PRIVATE.invalid'),
                     lambda: Reply(raw, status=206), lambda: Reply(raw, **{'Content-Range': 'bytes 1-3/4'}),
                     lambda: Reply(raw, **{'Content-Encoding': 'gzip'}),
                     lambda: Reply(raw, **{'Content-Length': '1'}),
                     lambda: Reply(raw, **{'Transfer-Encoding': 'chunked', 'Content-Length': str(len(raw))}),
                     lambda: Reply(raw[:-1]), lambda: Reply(raw + b'x'), lambda: Reply(b'x' * len(raw))):
            self.transport.side_effect = [Reply(self.catalog), make()]
            self.assertFalse(self.fetch()['ok'])
            self.assertEqual(self.transport.call_count, 2)
            self.assertEqual([p.name for p in self.cache.iterdir()], ['.lock'])
        self.transport.side_effect = [Reply(b'a' * (check.MAX_MANIFEST + 1))]
        self.assertEqual(self.fetch()['code'], 'catalog_mismatch')
        self.transport.side_effect = self.reply
        self.assets[self.name] = b'x' * len(raw)
        self.fields['entries'][self.name]['sha256'] = digest(self.assets[self.name])
        self.sign()
        self.assertEqual(self.fetch()['code'], 'unexpected_container')
        self.assertFalse(self.target.exists())

    def test_highest_authenticated_version_prevents_replay_and_downgrade(self):
        self.prepare(release(10))
        self.assertTrue(self.fetch()['ok'])
        previous = self.target
        self.assertEqual(self.fetch()['code'], 'version_not_newer')
        self.transport.assert_not_called()
        self.prepare(release(2))
        self.assertEqual(self.fetch()['code'], 'version_not_newer')
        self.transport.assert_not_called()
        self.prepare(release(11))
        self.assertTrue(self.fetch()['ok'])
        (self.target / 'updates.json').write_bytes((previous / 'updates.json').read_bytes())
        self.prepare(release(12))
        self.assertEqual(self.fetch()['code'], 'invalid_cache')
        self.transport.assert_not_called()

    def test_cache_link_is_rejected_before_fetch(self):
        actual = self.home / 'elsewhere'
        actual.mkdir(mode=0o700)
        try:
            self.cache.symlink_to(actual, target_is_directory=True)
        except OSError:
            self.skipTest('directory symlinks unavailable')
        self.assertEqual(self.fetch()['code'], 'unsafe_path')
        self.transport.assert_not_called()
        self.assertEqual(list(actual.iterdir()), [])

    def test_replacing_history_during_fetch_prevents_publication(self):
        self.assertTrue(self.fetch()['ok'])
        previous = self.target
        self.prepare(release(1))

        def change(host, path, deadline):
            if path.endswith(self.name):
                old = previous / 'updates.json'
                old.write_bytes(old.read_bytes() + b'\n')
            return self.reply(host, path, deadline)

        self.transport.side_effect = change
        self.assertEqual(self.fetch()['code'], 'changed_during_check')
        self.assertFalse(self.target.exists())

    def test_late_catalog_substitution_and_competing_destination(self):
        def replace(host, path, deadline):
            response = self.reply(host, path, deadline)
            if path.endswith(self.name):
                staged = next(self.cache.glob('.pwb-kit-*/updates.json'))
                staged.write_bytes(self.catalog + b'\n')
            return response

        self.transport.side_effect = replace
        self.assertFalse(self.fetch()['ok'])
        self.assertFalse(self.target.exists())

        def compete(host, path, deadline):
            response = self.reply(host, path, deadline)
            if path.endswith(self.name):
                self.target.mkdir()
                (self.target / 'keep').write_bytes(b'existing')
            return response

        self.transport.side_effect = compete
        self.assertFalse(self.fetch()['ok'])
        self.assertEqual({p.name: p.read_bytes() for p in self.target.iterdir()}, {'keep': b'existing'})
