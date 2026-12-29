"""Service actions (tripkit.plan/build/verify, handoff.reveal) and CLI tests."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.unblock.nodes import signed_list
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import files as service_files
from proxy_workbench.unblock.sharing import handoff
from proxy_workbench.unblock.terminal import cli
from tests.delivery.test_sign_update import pe
from tests.support.offline_guard import offline_network
from tests.unblock.service import test_unblock_service as base


class TripKitServiceTests(base.Case):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        super().setUp()
        self.list_key = Ed25519PrivateKey.generate()
        self.enterContext(mock.patch.object(
            signed_list, 'KEYS', (self.list_key.public_key().public_bytes_raw().hex(),)
        ))
        self.now = int(datetime.now(timezone.utc).timestamp())
        self.win_name = f'proxy-workbench-{PRODUCT_VERSION}-windows-x64-setup.exe'
        self.win_bytes = pe()
        self.sums = f'{hashlib.sha256(self.win_bytes).hexdigest()}  {self.win_name}\n'.encode('ascii')
        date = datetime.fromtimestamp(self.now - 60, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        body = (
            b'trojan://pw1@one.example.org:443?sni=one.example.org#DE%20One\n'
            b'trojan://pw2@two.example.org:443?sni=two.example.org#NL%20Two\n'
        )
        self.country_list = signed_list.head('servers/DE.txt', body, date, self.list_key.sign) + body
        self.fresh_list = signed_list.head('fresh.txt', body, date, self.list_key.sign) + body

        def fake_fetch(url: str) -> bytes:
            if url.endswith('servers/DE.txt'):
                return self.country_list
            if url.endswith('/fresh.txt'):
                return self.fresh_list
            if url.endswith('/SHA256SUMS'):
                return self.sums
            if url.endswith(self.win_name):
                return self.win_bytes
            raise UnblockError('source_not_found')

        self.enterContext(mock.patch.object(handoff, 'fetcher', return_value=fake_fetch))

    def test_service_plan_build_verify_and_reveal(self):
        plan = self.ok('tripkit.plan', country='DE', platforms=['windows-x64'], iphone=True, format='folder', language='ru', probe=False)
        self.assertEqual(plan['country'], 'DE')
        self.assertEqual(plan['format'], 'folder')
        self.assertGreater(plan['total_bytes'], 0)

        # Consent required to build
        refused = self.act('tripkit.build', country='DE', platforms=['windows-x64'], format='folder', language='ru')
        self.assertFalse(refused['ok'])
        self.assertEqual(refused['code'], 'consent_required')

        built = self.ok('tripkit.build', country='DE', platforms=['windows-x64'], format='folder', language='ru', consent=True)
        self.assertTrue(built['verified'])
        self.assertTrue(built['password'])
        path = Path(built['path'])
        self.assertTrue(path.is_dir())
        self.assertTrue(path.name.startswith('trip-kit-'))

        # Verify offline via service action
        verified = self.ok('tripkit.verify', path=str(path), password=built['password'])
        self.assertTrue(verified['ok'])
        self.assertEqual(verified['format'], 'folder')

        # Reveal allows trip-kit-* directory inside handoff/
        revealed = []
        with mock.patch.object(service_files, '_reveal', revealed.append):
            self.ok('handoff.reveal', path=str(path))
            self.assertEqual(revealed, [path.resolve()])

        # Reveal refuses arbitrary directory outside handoff/
        other_dir = self.data / 'unblock' / 'other-dir'
        other_dir.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(service_files, '_reveal'):
            denied = self.act('handoff.reveal', path=str(other_dir))
            self.assertEqual(denied['code'], 'not_allowed')

    def test_cli_tripkit_plan_build_verify(self):
        class FakeClient:
            def __init__(inner_self, args):
                inner_self.json = True

            def __enter__(inner_self):
                return inner_self

            def __exit__(inner_self, *exc):
                return False

            def act(inner_self, action, **kwargs):
                return self.ok(action, **kwargs)

            def show(inner_self, payload, *lines):
                inner_self.last = payload
                print(json.dumps(payload))

        with mock.patch.object(cli, 'Client', FakeClient):
            out = io.StringIO()
            with mock.patch('sys.stdout', out):
                cli.main(['tripkit', 'plan', 'DE', '--format', 'zip', '--lang', 'ru', '--json'])
            planned = json.loads(out.getvalue())
            self.assertEqual(planned['country'], 'DE')
            self.assertEqual(planned['format'], 'zip')

            out = io.StringIO()
            with mock.patch('sys.stdout', out):
                cli.main(['tripkit', 'build', 'DE', '--format', 'zip', '--lang', 'ru', '--yes', '--json'])
            built = json.loads(out.getvalue())
            self.assertTrue(built['verified'])
            self.assertTrue(built['path'].endswith('.zip'))

            out = io.StringIO()
            with mock.patch('sys.stdout', out):
                cli.main(['tripkit', 'verify', built['path'], '--json'])
            verified = json.loads(out.getvalue())
            self.assertEqual(verified['format'], 'zip')

            # Verify --password-stdin passes the password without putting it on argv
            out = io.StringIO()
            with mock.patch('sys.stdout', out), mock.patch('sys.stdin', io.StringIO(built['password'] + '\n')):
                cli.main(['tripkit', 'verify', built['path'], '--password-stdin', '--json'])
            verified_pw = json.loads(out.getvalue())
            self.assertEqual(verified_pw['format'], 'zip')

        # Russian exact label must print (точно), not ()
        class ExactFakeClient(FakeClient):
            def __init__(inner_self, args):
                inner_self.json = False

            def act(inner_self, action, **kwargs):
                return dict(
                    ok=True, country='DE', format='zip', total_bytes=100,
                    download_bytes=0, exact=True, items=[],
                )

            def show(inner_self, payload, *lines):
                print('\n'.join(lines))

        out = io.StringIO()
        with mock.patch.object(cli, 'Client', ExactFakeClient), \
                mock.patch.object(cli, 'tr', side_effect=lambda ru, en: ru), \
                mock.patch('sys.stdout', out):
            cli.main(['tripkit', 'plan', 'DE', '--format', 'zip', '--lang', 'ru'])
        self.assertIn('(точно)', out.getvalue())

    def test_head_size_rejects_http_and_private_targets_and_no_servers_code(self):
        import asyncio
        # http:// and loopback must be rejected before connecting
        self.assertIsNone(asyncio.run(service_files._head_size(None, 'http://example.org/file.exe')))
        self.assertIsNone(asyncio.run(service_files._head_size(None, 'https://127.0.0.1/file.exe')))
        self.assertIsNone(asyncio.run(service_files._head_size('http://127.0.0.1:8080', 'https://127.0.0.1/file.exe')))

        # When no signed list loads, service returns closed code tripkit_no_servers (not unavailable)
        def fail_fetch(url: str) -> bytes:
            raise UnblockError('source_not_found')

        with mock.patch.object(handoff, 'fetcher', return_value=fail_fetch):
            failed = self.act('tripkit.build', country='DE', format='zip', language='ru', consent=True)
        self.assertFalse(failed['ok'])
        self.assertEqual(failed['code'], 'tripkit_no_servers')


if __name__ == '__main__':
    unittest.main()
