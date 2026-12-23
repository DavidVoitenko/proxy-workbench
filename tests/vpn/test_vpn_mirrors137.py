"""Public bucket selection with an injected HTTPS transport and synthetic archives."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.exits import VpnError


TARGET = 'linux-amd64'
BODY = b'synthetic fixture'
ASSET = 'mihomo-linux-amd64-v1.2.3.gz'
CDN = 'https://release-assets.githubusercontent.com/github-production-release-asset/42/one?sig=PRIVATE'


class Response(io.BytesIO):
    def __init__(self, status, data=b'', **headers):
        super().__init__(data)
        self.status = status
        self.getheader = headers.get


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class MirrorTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.archive = gzip.compress(BODY)
        self.manifest = self.home / 'pins.json'
        self.pin = dict(archive=ASSET, archive_size=len(self.archive),
                        archive_sha256=hashlib.sha256(self.archive).hexdigest(),
                        size=len(BODY), sha256=hashlib.sha256(BODY).hexdigest(), member=None)
        self.enterContext(patch.object(dist, '_target', return_value=TARGET))
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.http = self.enterContext(patch.object(dist, 'HTTPSConnection'))
        self.enterContext(patch.dict(os.environ, HTTPS_PROXY='http://PRIVATE:PRIVATE@127.0.0.1:1',
                                     AWS_SECRET_ACCESS_KEY='PRIVATE', GITHUB_TOKEN='PRIVATE'))

    def download(self, *sources):
        self.manifest.write_text(json.dumps(dict(version='v1.2.3', targets={TARGET: self.pin})))
        output = io.StringIO()
        with redirect_stdout(output):
            args = ['vpn', '--data', str(self.data), '--download']
            for source in sources:
                args.extend(['--mirror', source])
            code = __main__.main(args)
        result = json.loads(output.getvalue())
        self.assertNotIn('PRIVATE', output.getvalue())
        self.assertNotIn('bucket', output.getvalue())
        self.assertEqual(code, 0 if result['ok'] else 1)
        return result

    @staticmethod
    def connection(reply):
        conn = Mock()
        conn.getresponse.return_value = reply
        return conn

    def test_only_selected_buckets_in_order_with_the_same_pinned_file(self):
        a = self.connection(Response(503))
        b = self.connection(Response(200, self.archive))
        self.http.side_effect = [a, b]
        self.assertTrue(self.download('gcs:bucket-a', 's3:bucket-b')['ok'])
        self.assertEqual([call.args[0] for call in self.http.call_args_list],
                         ['storage.googleapis.com', 's3.amazonaws.com'])
        for client, name in ((a, 'bucket-a'), (b, 'bucket-b')):
            client.request.assert_called_once_with('GET', f'/{name}/mihomo/v1.2.3/{ASSET}',
                                                   headers={'Accept-Encoding': 'identity',
                                                            'User-Agent': 'ProxyWorkbench'})
            client.close.assert_called_once()
        self.assertEqual(dist.resolve(self.data).read_bytes(), BODY)

    def test_github_signature_is_never_reused_after_transport_failure(self):
        cdn = self.connection(Response(302, Location=CDN))
        failed = Mock()
        failed.getresponse.side_effect = TimeoutError('PRIVATE')
        good = self.connection(Response(200, self.archive))
        self.http.side_effect = [cdn, failed, good]
        self.assertTrue(self.download('github', 'gcs:bucket-a')['ok'])
        self.assertIn('?sig=PRIVATE', failed.request.call_args.args[1])
        self.assertNotIn('PRIVATE', repr(good.request.call_args))

    def test_invalid_selection_refused_before_transport_or_storage(self):
        for mirrors in ('github', [], ['github'] * 2, ['s3:bucket', 'github', 'gcs:bucket', 's3:extra'],
                        ['gcs:../file'], ['gcs:user@host'], ['s3:bucket?sig=PRIVATE'],
                        ['s3:bucket.example'], ['https://PRIVATE'], ['gcs:' + 'a' * 64]):
            with self.subTest(mirrors=mirrors), self.assertRaisesRegex(VpnError, '^invalid_mirrors$'):
                dist.install(self.data, download=True, mirrors=mirrors)
        with self.assertRaisesRegex(VpnError, '^invalid_mirrors$'):
            dist.install(self.data, archive=self.manifest, mirrors=['github'])
        for action in ('--status', '--rollback', '--inventory', '--download'):
            output = io.StringIO()
            source = 'https://PRIVATE' if action == '--download' else 'github'
            with redirect_stderr(output), self.assertRaises(SystemExit) as stopped:
                dist.main(['--data', str(self.data), action, '--mirror', source])
            self.assertEqual(stopped.exception.code, 2)
            self.assertNotIn('PRIVATE', output.getvalue())
        self.http.assert_not_called()
        self.assertFalse(self.data.exists())

    def test_redirect_is_never_a_new_mirror(self):
        for source, url in [('gcs:bucket-a', CDN), ('s3:bucket-b', 'https://s3.amazonaws.com/other'),
                            ('github', CDN.replace('42/one', '42/../other')),
                            ('github', CDN.replace('42/one', '42/%2e%2e')),
                            ('github', CDN.replace('42/one', '42/one\n'))]:
            with self.subTest(source=source, url=url):
                self.http.side_effect = [self.connection(Response(302, Location=url))]
                self.assertEqual(self.download(source, 'gcs:backup')['code'], 'download_refused')
        self.assertFalse(dist.status(self.data)['ok'])

    def test_corruption_stops_before_publication(self):
        for data in (self.archive[:-1], self.archive + b'!', b'x' + self.archive[1:]):
            self.http.side_effect = [self.connection(Response(200, data))]
            self.assertEqual(self.download('s3:bucket-a', 'github')['code'], 'archive_mismatch')
        for change in (dict(sha256='0' * 64), dict(size=len(BODY) + 1)):
            with patch.dict(self.pin, change):
                self.http.side_effect = [self.connection(Response(200, self.archive))]
                self.assertEqual(self.download('gcs:bucket-a')['code'], 'binary_mismatch')
        self.assertFalse(dist.status(self.data)['ok'])
        self.assertFalse((self.data / 'vpn-core' / 'active.json').exists())

    def test_late_short_body_releases_time_for_second_source(self):
        now = [0]

        class Expired(Response):
            def read(self, size):
                now[0] = dist._DOWNLOAD_SECONDS / 2 + 1
                return b''

        self.http.side_effect = [self.connection(Expired(200)), self.connection(Response(200, self.archive))]
        with patch.object(dist, 'monotonic', side_effect=lambda: now[0]):
            self.assertTrue(self.download('s3:bucket-a', 'gcs:bucket-b')['ok'])
        self.assertEqual(self.http.call_count, 2)

    def test_global_deadline_prevents_another_request_or_late_acceptance(self):
        for reply in (Response(503), Response(200, self.archive)):
            now = [0]
            def slow():
                now[0] += dist._DOWNLOAD_SECONDS + 1
                return reply
            late = Mock()
            late.getresponse.side_effect = slow
            self.http.side_effect = [late]
            with patch.object(dist, 'monotonic', side_effect=lambda: now[0]):
                self.assertEqual(self.download('github', 'gcs:bucket-a')['code'], 'download_timeout')
            late.close.assert_called_once()
        self.assertFalse(dist.status(self.data)['ok'])
