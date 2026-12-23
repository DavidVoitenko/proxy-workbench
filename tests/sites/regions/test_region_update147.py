"""Offline local updates using only temporary releases, operator keys and data."""
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as app
from proxy_workbench.sites.regions import presets
from tests.support.offline_guard import offline_network


class RegionUpdateTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / 'PRIVATE'
        self.source.mkdir()
        self.data = self.root / 'data'
        self.signer = Ed25519PrivateKey.generate()
        self.key = self.signer.public_key().public_bytes_raw().hex()
        self.now = int(time.time())
        self.command = ['region-presets', 'update', '--source', str(self.source), '--data', str(self.data),
                        '--public-key', self.key]

    def release(self, revision, name='release.json', *, signer=None, code='DE', rate=12, **dates):
        options = dict(timeout=4, rate=rate, workers=2, max_bytes=65536, request_profile='standard')
        country = dict(warning=dict(en='Review.', ru='Проверьте.'), options=options)
        doc = dict(schema=1, revision=revision, issued_at=self.now - 60, expires_at=self.now + 600,
                   countries={code: country})
        doc.update(dates)
        signature = (signer or self.signer).sign(presets.signing_bytes(doc))
        doc['signature'] = base64.b64encode(signature).decode('ascii')
        stage = self.root / 'pending'
        stage.write_text(json.dumps(doc), encoding='utf-8')
        return stage.replace(self.source / name)

    def cli(self, *args, error=None):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(app.main([*self.command, *args]), 2 if error else 0)
        for marker in ('PRIVATE', str(self.root), self.key, 'signature'):
            self.assertNotIn(marker, output.getvalue())
        result = json.loads(output.getvalue())
        if error:
            self.assertEqual(result, dict(error=error))
        return result

    def test_selects_by_signed_revision_and_reuses_the_existing_store(self):
        self.release(4, 'z.json')
        latest = self.release(9, 'a.json')
        self.release(10, 'another-country.json', code='NL')
        self.release(11, 'expired.json', expires_at=self.now)
        self.release(12, 'future.json', issued_at=self.now + 300)
        self.release(13, 'untrusted.json', signer=Ed25519PrivateKey.generate())
        self.release(14, 'unsafe.json', rate=101)
        (self.source / 'broken.json').write_bytes(b'{')
        self.release(20, 'pending.tmp')
        self.cli(error='confirmation_required')
        self.assertFalse(self.data.exists())
        result = self.cli('--confirm', '--country', 'de')
        self.assertEqual((result['status'], result['revision'], result['rejected']), ('installed', 9, 6))
        self.assertEqual(presets.show(self.data, 'DE', self.key)['revision'], 9)
        self.assertEqual(self.cli('--confirm', '--country', 'DE')['status'], 'unchanged')
        self.assertEqual([p.read_bytes() for p in (self.data / 'region-presets').glob('*.json')],
                         [latest.read_bytes()])
        with self.assertRaisesRegex(presets.PresetError, 'revision_not_newer'):
            presets.install(self.data, latest, self.key, confirmed=True)
        self.assertEqual(self.cli('--confirm')['revision'], 10)

    def test_tampering_rollback_conflicts_and_write_failures_preserve_installed_release(self):
        presets.install(self.data, self.release(7), self.key, confirmed=True)
        altered = self.release(8)
        altered.write_bytes(altered.read_bytes().replace(b'"rate": 12', b'"rate": 13'))
        self.cli('--confirm', error='no_matching_release')
        self.release(6)
        self.cli('--confirm', error='revision_not_newer')
        self.release(7, rate=13)
        self.cli('--confirm', error='revision_conflict')
        self.release(8)
        self.release(8, 'conflict.json', rate=13)
        self.cli('--confirm', error='revision_conflict')
        self.release(9)
        with patch.object(presets.os, 'replace', side_effect=OSError('PRIVATE')):
            self.cli('--confirm', error='storage_error')
        self.assertEqual(presets.show(self.data, 'DE', self.key)['revision'], 7)
        self.assertEqual(self.cli('--confirm')['revision'], 9)

    def test_reports_a_visible_release_if_directory_sync_fails_after_rename(self):
        self.release(4)
        with patch.object(presets, '_sync_directory', side_effect=OSError('PRIVATE')):
            result = self.cli('--confirm')
        self.assertEqual((result['status'], result['warning']), ('installed', 'directory_sync_failed'))
        self.assertEqual(presets.show(self.data, 'DE', self.key)['revision'], 4)

    def test_expired_floor_and_expiry_while_staging(self):
        old = self.release(5, expires_at=self.now)
        presets.install(self.data, old, self.key, confirmed=True, now=self.now - 1)
        self.release(4)
        self.cli('--confirm', error='revision_not_newer')
        self.release(6, expires_at=self.now + 10)
        with patch.object(presets, '_clock', side_effect=[self.now, self.now + 10]):
            self.cli('--confirm', error='expired')
        self.assertEqual(len(list((self.data / 'region-presets').glob('*.json'))), 1)
        self.assertEqual(self.cli('--confirm')['revision'], 6)

    def test_unsafe_inputs_fail_before_installation(self):
        self.release(4)
        for args, error in [
            (['--watch', '0'], 'invalid_interval'), (['--watch', '86401'], 'invalid_interval'),
            (['--country', 'ZZ'], 'invalid_country'), (['--public-key', 'invalid'], 'invalid_public_key'),
            (['--source', 'https://PRIVATE.invalid'], 'invalid_source'),
            (['--source', '//PRIVATE/share'], 'invalid_source'),
            (['--source', ''], 'invalid_source'), (['--data', '//PRIVATE/share'], 'unsafe_storage'),
        ]:
            with self.subTest(args=args):
                self.cli('--confirm', *args, error=error)
        for number in range(128):
            (self.source / f'{number}.json').touch()
        self.cli('--confirm', error='too_many_releases')
        self.assertFalse(self.data.exists())

    @unittest.skipIf(os.name == 'nt', 'Creating Windows symlinks may require privileges')
    def test_links_cannot_substitute_an_update_directory_or_release(self):
        outside = self.release(5).replace(self.root / 'outside.json')
        (self.source / 'link.json').symlink_to(outside)
        self.cli('--confirm', error='no_matching_release')
        link = self.root / 'link'
        link.symlink_to(self.source, target_is_directory=True)
        self.cli('--confirm', '--source', str(link), error='invalid_source')
        self.assertFalse(self.data.exists())

    @unittest.skipIf(os.name == 'nt', 'POSIX termination signals')
    def test_foreground_watch_retries_and_stops_cleanly(self):
        output = self.root / 'output'

        def wait_for_line(proc, field, value):
            deadline = time.monotonic() + 15
            while proc.poll() is None and time.monotonic() < deadline:
                for line in output.read_bytes().splitlines(keepends=True):
                    if line.endswith(b'\n') and json.loads(line).get(field) == value:
                        return
                time.sleep(0.05)
            self.fail(output.read_text())

        with output.open('wb') as stdout, subprocess.Popen(
                [sys.executable, '-B', '-m', 'proxy_workbench', *self.command, '--confirm', '--watch', '1'],
                cwd=Path(__file__).resolve().parents[3], stdout=stdout, stderr=subprocess.PIPE) as proc:
            try:
                wait_for_line(proc, 'error', 'no_matching_release')
                self.release(1)
                wait_for_line(proc, 'revision', 1)
                self.release(2)
                wait_for_line(proc, 'revision', 2)
                proc.send_signal(signal.SIGTERM)
                self.assertEqual(proc.wait(timeout=5), 0)
                self.assertEqual(proc.stderr.read(), b'')
            finally:
                if proc.poll() is None:
                    proc.kill()
        self.assertEqual(presets.select(self.data, 'DE', self.key, confirmed=True)['revision'], 2)
