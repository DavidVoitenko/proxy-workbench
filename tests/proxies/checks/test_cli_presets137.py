"""A signed preset reaches the actual CLI and transports keep their original destinations."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from proxy_workbench import __main__ as app
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.results import test_check_bundle as fixtures


class PresetCLI(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw().hex()
        self.source = self.home / 'package.json'
        self.options = dict(timeout=4, rate=8, workers=2, max_bytes=65536, request_profile='standard')
        self.base = ['--data', str(self.data), '--region-preset', 'DE', '--region-key', self.public,
                     '--region-revision', '1', '--confirm-region']
        self.install(1)

    def install(self, revision):
        now = int(time.time())
        country = dict(warning=dict(en='Test.', ru='Тест.'), options=self.options)
        doc = dict(schema=1, revision=revision, issued_at=now-60, expires_at=now+3600, countries={'DE':country})
        unsigned = self.home / 'unsigned.json'
        unsigned.write_text(json.dumps(doc))
        self.source = self.home / f'release-{revision}.json'
        seed = self.key.private_bytes_raw().hex()
        out = io.StringIO()
        with patch('sys.stdin', io.TextIOWrapper(io.BytesIO(seed.encode()))), contextlib.redirect_stdout(out):
            self.assertEqual(app.main(['region-presets', 'sign', str(unsigned), '--public-key', self.public,
                                      '--output', str(self.source), '--key-stdin']), 0, out.getvalue())
        self.assertNotIn(seed, self.source.read_text()+out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(app.main(['region-presets', 'install', str(self.source), '--data', str(self.data),
                                       '--public-key', self.public, '--confirm']), 0)

    def test_signed_review_and_check_with_recorded_response(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(app.main(['region-presets', 'show', '--data', str(self.data), '--country', 'DE',
                                       '--public-key', self.public, '--language', 'en']), 0)
        self.assertIn('Test.', out.getvalue())
        out = io.StringIO()
        seen = []

        def answer(request):
            seen.append(str(request.url))
            return httpx.Response(200, text='healthy')

        with fixtures._fake_http(answer), patch.object(proxytool, '_direct_checks',
                wraps=proxytool._direct_checks) as runner, contextlib.redirect_stdout(out):
            self.assertEqual(app.main(['test', fixtures.PROXY, '--allow-private-endpoints',
                                       '--url', 'https://service.invalid/ok', '--attempts', '1',
                                       '--json', *self.base]), 0, out.getvalue())
        self.assertEqual(seen, ['https://service.invalid/ok'])
        _, config, args = runner.call_args.args
        self.assertEqual({name:getattr(args, name) for name in self.options}, self.options)
        self.assertEqual(config['request_profile'], 'standard')
        self.assertTrue(json.loads(out.getvalue())['items'])
        self.assertNotIn(self.public, out.getvalue())

    def test_stale_review_or_conflicting_options_stop_before_check(self):
        def refused(args):
            with self.assertRaises(SystemExit) as exc, contextlib.redirect_stderr(io.StringIO()):
                app.main(args)
            self.assertEqual(exc.exception.code, 2)
        with patch.object(proxytool, 'test_proxies', side_effect=AssertionError):
            refused(['test', *self.base[:-1]])
            refused(['test', *self.base, '--workers=128'])
            refused(['test', '--timeout', '8', *self.base])
            refused(['export', *self.base])
            self.install(2)
            refused(['test', *self.base])

    def test_default_and_explicit_arguments_keep_resume_identity(self):
        p = proxytool.parser()
        for argv in (['run', '--no-sources'], ['--rate', '0', 'scan', '--workers=8'],
                     ['test', '--request-profile', 'standard', fixtures.PROXY]):
            self.assertEqual(vars(proxytool._check_arguments(p, argv)), vars(p.parse_intermixed_args(argv)))
