"""Install synthetic cores through the normal CLI, with no network or child processes."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import distribution as dist
from tests.delivery.catalog import test_asset_bundles192 as fixture
from tests.vpn import test_vpn_distribution as core
from tests.delivery.catalog.test_asset_catalog149 import Response


_MIRRORS = ('--mirror', 'gcs:first-bucket', '--mirror', 's3:backup-bucket')
_FETCH = ('--preview', '--resume', *_MIRRORS)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class SignedCore(unittest.TestCase):
    release = core.Distribution.release

    def setUp(self):
        for call in ('socket.getaddrinfo', 'socket.socket.connect', 'subprocess.Popen'):
            self.enterContext(patch(call, side_effect=AssertionError(call)))
        self.app = fixture.SignedBundles()
        self.addCleanup(self.app.doCleanups)
        self.app.setUp()
        self.archive = self.app.home / 'archive'
        self.manifest = self.app.home / 'package.json'
        self.cache = self.app.data / 'signed-core'
        self.live = self.app.data / 'vpn-core'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.target = self.enterContext(patch.object(dist, '_target'))
        self.config = self.release()
        self.app.http.side_effect = self.reply

    def publish(self, version=7, config=None):
        metadata = self.app.home / 'metadata'
        metadata.write_text(json.dumps(config or self.config))
        report = self.app.asset('create', version, '--output', self.app.home / f'v{version}',
                                '--key-stdin', '--asset', 'mihomo', metadata)
        self.assertEqual(report['code'], 'catalog_created')
        self.app.pins[version] = report['catalog_sha256']

    def reply(self, host, path, deadline, *, offset=0):
        bucket = {'storage.googleapis.com': 'first-bucket', 's3.amazonaws.com': 'backup-bucket'}[host]
        if '/mihomo/' not in path:
            self.assertTrue(path.startswith(f'/{bucket}/proxy-workbench/assets/v'))
            return Response((self.app.home / path.split('/')[-2] / path.split('/')[-1]).read_bytes())
        pin = next(iter(dist._pins(self.target.return_value).values()))
        self.assertEqual(path, f'/{bucket}/mihomo/{pin.version}/{pin.archive}')
        body = self.archive.read_bytes()
        if offset:
            return Response(body[offset:], 206, **{'Content-Range': f'bytes {offset}-{len(body)-1}/{len(body)}'})
        return Response(body)

    def update(self, *args, version=7, digest=None):
        rc, text = self.app.invoke('asset-catalog', 'update-core', '--data', self.app.data, '--version', version,
                                   '--confirm-sha256', digest or self.app.pins[version], *args)
        for marker in (str(self.app.home), 'PRIVATE', 'first-bucket', 'backup-bucket'):
            self.assertNotIn(marker, text)
        result = json.loads(text)
        self.assertEqual(rc, 0 if result['ok'] else 1)
        return result

    def interrupt(self):
        def stop(host, path, deadline, **kwargs):
            if '/mihomo/' not in path:
                return self.reply(host, path, deadline)
            if host == 's3.amazonaws.com':
                self.assertEqual(kwargs, {'offset': 13})
                return Response(status=503)
            data = self.archive.read_bytes()
            return Response(data[:13], **{'Content-Length': str(len(data))})

        self.app.http.side_effect = stop
        self.assertEqual(self.update(*_FETCH)['code'], 'download_failed')
        self.assertFalse(self.live.exists())
        self.app.http.side_effect = self.reply
        self.app.http.reset_mock()
        partial, = self.cache.glob('*.part')
        self.assertEqual(partial.read_bytes(), self.archive.read_bytes()[:13])
        return partial

    def test_interrupted_transfer_resumes_exact_range_then_offline_install(self):
        self.publish()
        partial = self.interrupt()
        plan = self.update(*_FETCH)
        self.assertEqual(plan['code'], 'core_planned')
        self.assertFalse(plan['applied'])
        self.assertFalse(partial.exists())
        self.assertEqual(plan['resume_offset'], 13)
        self.assertFalse(self.live.exists())
        self.assertEqual(self.app.http.call_count, 1)
        self.assertEqual(self.app.http.call_args.kwargs, {'offset': 13})
        self.app.http.reset_mock()
        digest = plan['install_sha256']
        self.assertEqual(self.update('--preview')['install_sha256'], digest)
        approve = ('--install-core', digest)
        self.assertEqual(self.update(*approve, *_MIRRORS)['code'], 'preview_required')
        self.assertEqual(self.update('--install-core', self.app.pins[7])['code'], 'install_plan_mismatch')
        self.assertFalse(self.live.exists())
        done = self.update(*approve)
        self.assertEqual(done['code'], 'core_installed')
        self.assertTrue(done['applied'])
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), core.BODY)
        status, text = self.app.invoke('vpn', '--data', self.app.data, '--status')
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(text), done['current'])
        self.assertEqual(self.update(*approve)['code'], 'install_plan_mismatch')
        self.app.http.assert_not_called()

    def test_windows_zip_and_shared_fallback(self):
        self.config = self.release(target=core.WIN)
        self.publish()

        def fallback(host, *args, **kwargs):
            return Response(status=503) if host == 'storage.googleapis.com' else self.reply(host, *args, **kwargs)

        self.app.http.side_effect = fallback
        plan = self.update('--preview', *_MIRRORS)
        self.assertEqual(plan['core']['target'], core.WIN)
        self.assertEqual([call.args[0] for call in self.app.http.call_args_list],
                         ['storage.googleapis.com'] + ['s3.amazonaws.com'] * 4)
        self.assertTrue(self.update('--install-core', plan['install_sha256'])['ok'])
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), core.BODY)

    def test_wrong_range_and_corrupted_prefix_fail_closed(self):
        self.publish()
        partial = self.interrupt()
        self.app.http.side_effect = None
        self.app.http.return_value = Response(b'bad', 206, **{'Content-Range': 'bytes 0-2/3'})
        self.assertEqual(self.update(*_FETCH)['code'], 'archive_mismatch')
        self.assertEqual(self.app.http.call_count, 1)
        self.assertFalse(partial.exists())
        partial = self.interrupt()
        partial.write_bytes(b'X' * 13)
        self.assertEqual(self.update(*_FETCH)['code'], 'archive_mismatch')
        self.assertFalse(partial.exists())
        self.assertFalse(self.live.exists())
        self.assertEqual(self.update(*_FETCH)['code'], 'core_planned')

    def test_release_and_cached_archive_rechecked_before_apply(self):
        self.publish()
        self.assertEqual(self.update(*_FETCH, digest='a'*64)['code'], 'catalog_mismatch')
        self.assertFalse(self.cache.exists())
        plan = self.update(*_FETCH)
        approve = ('--install-core', plan['install_sha256'])
        self.app.http.reset_mock()
        archive, = self.cache.glob('*.archive')
        root = self.app.cache / 'v7'
        for path, code in ((root / 'catalog.sig', 'invalid_catalog_signature'),
                           (root / 'mihomo.json', 'asset_mismatch'), (archive, 'archive_mismatch')):
            original = path.read_bytes()
            path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
            self.assertEqual(self.update(*approve)['code'], code)
            path.write_bytes(original)
        self.assertFalse(self.live.exists())
        self.app.http.assert_not_called()
        self.publish(8)
        self.assertTrue(self.update(*_FETCH, version=8)['ok'])
        self.assertEqual(self.update(*approve)['code'], 'version_not_newer')
        self.assertFalse(self.live.exists())

    def test_even_signed_metadata_cannot_override_local_pins(self):
        row = self.config['targets'][core.UNIX]
        for version, key in enumerate(('archive_size', 'size', 'archive_sha256', 'sha256'), 7):
            change = {key: 1 if key.endswith('size') else '0' * 64}
            self.publish(version, dict(self.config, targets={core.UNIX: dict(row, **change)}))
            self.assertEqual(self.update(*_FETCH, version=version)['code'], 'core_pin_mismatch')
        self.publish(11)
        self.release(version='v2.0.0')
        self.assertEqual(self.update(*_FETCH, version=11)['code'], 'version_mismatch')
        self.release(target=core.WIN)
        self.assertEqual(self.update(*_FETCH, version=11)['code'], 'platform_mismatch')
        self.assertFalse(any('/mihomo/' in call.args[1] for call in self.app.http.call_args_list))
        self.assertFalse(self.live.exists())

    def test_binary_verification_precedes_activation(self):
        self.config = self.release(binary=b'wrong', content=self.archive.read_bytes())
        self.publish()
        self.assertEqual(self.update(*_FETCH)['code'], 'binary_mismatch')
        self.assertFalse(self.live.exists())
        self.assertFalse(list(self.cache.glob('*.archive')))

    def test_interrupted_install_preserves_previous_selection_and_rollback(self):
        rc, _ = self.app.invoke('vpn', '--data', self.app.data, '--archive', self.archive)
        self.assertEqual(rc, 0)
        previous = dict(version=self.config['version'], targets=self.config['targets'])
        self.config = self.release(version='v2.0.0', binary=b'next', previous=previous)
        self.publish()
        plan = self.update(*_FETCH)
        approve = ('--install-core', plan['install_sha256'])
        self.app.http.reset_mock()
        with patch.object(dist, '_select', side_effect=OSError):
            self.assertFalse(self.update(*approve)['ok'])
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), core.BODY)
        self.assertTrue(self.update(*approve)['current']['rollback_available'])
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), b'next')
        self.assertEqual(self.app.invoke('vpn', '--data', self.app.data, '--rollback')[0], 0)
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), core.BODY)
        self.assertEqual(self.update(*approve)['code'], 'install_plan_mismatch')
        self.app.http.assert_not_called()

    def test_unsafe_partial_and_invalid_mirror_rejected_before_io(self):
        self.publish()
        partial = self.interrupt()
        os.link(partial, self.app.home / 'other')
        self.assertEqual(self.update(*_FETCH)['code'], 'unsafe_path')
        self.assertEqual(self.update('--preview', '--mirror', 'github')['code'], 'invalid_mirrors')
        self.assertFalse(self.live.exists())
        self.app.http.assert_not_called()
