"""Remote preset CLI with synthetic catalogs and a fake HTTPS connection."""
import base64
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import call, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as app
from proxy_workbench.sites.regions import presets
from proxy_workbench.vpn import distribution as dist
from tests.support.offline_guard import offline_network


class Response(io.BytesIO):
    def __init__(self, raw=b'', status=200, **headers):
        super().__init__(raw)
        self.status = status
        self.getheader = headers.get


class RegionDeliveryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.root / 'data'
        self.signer = Ed25519PrivateKey.generate()
        self.key = self.signer.public_key().public_bytes_raw().hex()
        self.now = int(time.time())
        self.http = self.enterContext(patch.object(dist, 'HTTPSConnection'))
        self.connection = self.http.return_value
        self.origin = ['--mirror', 'gcs:bucket-a']
        self.remote = [*self.origin, '--allow-download', '--confirm']

    def release(self, revision, *, signer=None, rate=8, extra_options=None, **changes):
        options = dict(timeout=4, rate=rate, workers=2, max_bytes=65536, request_profile='standard')
        options.update(extra_options or {})
        country = dict(warning=dict(en='Review.', ru='Проверьте.'), options=options)
        doc = dict(schema=1, revision=revision, issued_at=self.now - 60, expires_at=self.now + 600,
                   countries={'DE': country})
        doc.update(changes)
        signature = (signer or self.signer).sign(presets.signing_bytes(doc))
        return json.dumps(dict(doc, signature=base64.b64encode(signature).decode('ascii'))).encode()

    def cli(self, *args, error=None):
        output = io.StringIO()
        with redirect_stdout(output):
            rc = app.main(['region-presets', 'update', '--data', str(self.data), '--public-key', self.key, *args])
        self.assertEqual(rc, 2 if error else 0, output.getvalue())
        for marker in ('PRIVATE', str(self.root), 'bucket-a', self.key):
            self.assertNotIn(marker, output.getvalue())
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        if error:
            self.assertEqual(rows, [dict(error=error)])
        return rows

    def test_explicit_download_and_installation_consent_before_any_connection(self):
        self.cli(*self.origin, '--confirm', '--watch', '1', error='download_confirmation_required')
        self.cli(*self.origin, '--allow-download', error='confirmation_required')
        self.cli(*self.remote, '--source', str(self.root), error='invalid_arguments')
        self.cli('--source', str(self.root), '--confirm', '--allow-download', error='invalid_arguments')
        self.cli(*self.remote, '--public-key', 'bad', error='invalid_public_key')
        self.cli(*self.remote, '--country', 'ZZ', error='invalid_country')
        self.cli(*self.remote, '--watch', '0', error='invalid_interval')
        for mirror in ('github', 'https://PRIVATE', 'gcs:bucket-a', 'gcs:bucket/../../', 's3:bucket?key'):
            self.cli(*self.remote, '--mirror', mirror, error='invalid_mirrors')
        self.http.assert_not_called()
        self.assertFalse(self.data.exists())

    def test_mirror_order_fixed_path_and_local_store_interoperation(self):
        raw = self.release(9)
        self.connection.getresponse.side_effect = [TimeoutError('PRIVATE'), Response(raw), Response(raw)]
        result, = self.cli(*self.remote, '--mirror', 's3:bucket-b', '--country', 'de')
        self.assertEqual((result['status'], result['revision'], result['rejected']), ('installed', 9, 0))
        self.assertEqual([c.args[0] for c in self.http.call_args_list], ['storage.googleapis.com', 's3.amazonaws.com'])
        headers = {'Accept-Encoding': 'identity', 'User-Agent': 'ProxyWorkbench'}
        self.assertEqual(self.connection.request.call_args_list, [
            call('GET', f'/{bucket}/proxy-workbench/assets/v1/region-presets.json', headers=headers)
            for bucket in ('bucket-a', 'bucket-b')])
        self.assertEqual(self.cli(*self.remote)[0]['status'], 'unchanged')
        self.assertEqual([p.read_bytes() for p in (self.data / 'region-presets').glob('*.json')], [raw])
        (self.root / 'update.json').write_bytes(self.release(8))
        self.cli('--source', str(self.root), '--confirm', error='revision_not_newer')
        self.assertEqual(self.http.call_count, 3)
        self.assertEqual(presets.show(self.data, 'DE', self.key)['revision'], 9)

    def test_invalid_response_or_signature_never_uses_backup(self):
        raw = self.release(5)
        for response, code in [
            (Response(status=302, Location='https://PRIVATE'), 'download_refused'),
            (Response(raw, status=206), 'asset_mismatch'),
            (Response(raw, **{'Content-Range': 'bytes 1-3/42'}), 'asset_mismatch'),
            (Response(raw, **{'Content-Encoding': 'gzip'}), 'asset_mismatch'),
            (Response(raw, **{'Content-Length': '262145'}), 'asset_mismatch'),
            (Response(raw, **{'Content-Length': '20'}), 'asset_mismatch'),
            (Response(raw.ljust(262145)), 'asset_mismatch'),
            (Response(raw.replace(b'"rate": 8', b'"rate": 9')), 'invalid_signature'),
            (Response(self.release(6, rate=101)), 'invalid_options'),
            (Response(self.release(6, extra_options={'proxy': 'PRIVATE'})), 'invalid_options'),
        ]:
            with self.subTest(code=code):
                self.http.reset_mock()
                self.connection.getresponse.return_value = response
                self.cli(*self.remote, '--mirror', 's3:bucket-b', error=code)
                self.http.assert_called_once()
                self.assertFalse(self.data.exists())

    def test_local_revision_and_key_survive_replay_conflict_expiry_and_failed_publish(self):
        previous = self.root / 'old.json'
        previous.write_bytes(self.release(7, expires_at=self.now))
        presets.install(self.data, previous, self.key, now=self.now - 1, confirmed=True)
        other = Ed25519PrivateKey.generate()
        other_key = other.public_key().public_bytes_raw().hex()
        for raw, code, args in [
            (self.release(6), 'revision_not_newer', []),
            (self.release(7, rate=9), 'revision_conflict', []),
            (self.release(8, expires_at=self.now), 'expired', []),
            (self.release(8, issued_at=self.now + 300), 'not_yet_valid', []),
            (self.release(8), 'no_matching_release', ['--country', 'NL']),
            (self.release(8, signer=other), 'invalid_signature', []),
            (self.release(8, signer=other), 'invalid_signature', ['--public-key', other_key]),
        ]:
            with self.subTest(code=code):
                self.connection.getresponse.return_value = Response(raw)
                self.cli(*self.remote, *args, error=code)
        self.connection.getresponse.return_value = Response(self.release(8))
        with patch.object(presets, '_clock', side_effect=[self.now, self.now + 600]):
            self.cli(*self.remote, error='expired')
        self.connection.getresponse.return_value = Response(self.release(8))
        with patch.object(presets.os, 'replace', side_effect=OSError('PRIVATE')):
            self.cli(*self.remote, error='storage_error')
        self.assertEqual([p.read_bytes() for p in (self.data / 'region-presets').glob('*.json')], [previous.read_bytes()])

    def test_watch_retries_unavailability_and_accepts_new_signed_revisions(self):
        self.connection.getresponse.side_effect = [Response(status=503), Response(self.release(3)),
                                                   Response(self.release(3)), Response(self.release(4))]
        with patch.object(presets, 'threading') as threads:
            event = threads.Event.return_value
            event.is_set.side_effect = [False] * 4 + [True]
            rows = self.cli(*self.remote, '--watch', '3600')
            self.assertEqual(event.wait.call_args_list, [call(3600)] * 4)
        self.assertEqual(rows[0], {'error': 'download_failed'})
        self.assertEqual([(row['status'], row['revision']) for row in rows[1:]],
                         [('installed', 3), ('unchanged', 3), ('installed', 4)])
        self.assertEqual(presets.show(self.data, 'DE', self.key)['revision'], 4)
