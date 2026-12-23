"""Replay synthetic exchanges through ordinary HTTPX clients with all networking blocked."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch_cli as cli
from tests.sites.test_har234 import FIRST, digest
from tests.sites.test_har240 import PLAIN, selection


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class OfflineReplay(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / 'PRIVATE.har'
        self.output = self.home / 'PRIVATE.body'
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        for target in ('socket.getaddrinfo', 'socket.socket.connect', 'socket.socket.bind',
                       'proxy_workbench.sites.owner_fetch_cli._header_token', 'proxy_workbench.sites.owner_fetch_cli._post',
                       'proxy_workbench.sites.web_bot_keys.load'):
            self.enterContext(patch(target, side_effect=AssertionError(target)))
        self.save(selection())

    def save(self, data):
        self.path.write_bytes(data['har'].encode())
        self.path.chmod(0o600)
        self.data = data
        self.options = {key: value for key, value in data.items() if key != 'har'}
        self.options['confirm_replay'] = True
        pin = 'text_sha256' if 'text_sha256' in data else 'fixture_sha256'
        self.args = ['--replay-exchange', self.path, data['har_sha256'],
                     '--' + pin.replace('_', '-'), data[pin], '--confirm-replay', '--output', self.output]

    def invoke(self, expected, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(['owner-har', *map(str, args)])
        self.assertEqual(code, expected, err.getvalue())
        for secret in ('PRIVATE', 'database', self.data['har_sha256'], 'a' * 32, str(self.home), 'owner.invalid'):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        if expected:
            self.assertEqual(out.getvalue(), '')
            self.assertIn('error:', err.getvalue())
            self.assertNotIn('GET may have been sent', err.getvalue())
            return
        self.assertFalse(err.getvalue())
        return json.loads(out.getvalue())

    def test_cli_exact_private_bytes_and_no_replacement(self):
        for body, media in [(FIRST, 'application/json'), (FIRST.rstrip(), 'application/json'), (PLAIN, 'text/plain')]:
            self.output = self.home / digest(body)
            self.save(selection(body, plain=body == PLAIN))
            self.assertEqual(self.invoke(0, *self.args), dict(kind='offline_replay', status=200,
                             content_type=media, bytes=len(body), body_sha256=digest(body)))
            self.assertEqual(self.output.read_bytes(), body.encode())
            self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)
            self.output.write_bytes(b'untouched')
            self.invoke(2, *self.args)
            self.assertEqual(self.output.read_bytes(), b'untouched')

    def test_httpx_uses_verified_snapshot_once(self):
        transport = cli.replay_transport(self.path, **self.options)
        self.assertIsInstance(transport, httpx.MockTransport)
        self.path.write_bytes(b'PRIVATE')
        with httpx.Client(transport=transport, trust_env=False) as client:
            with client.stream('GET', cli.REPLAY_URL) as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(dict(response.headers), {'content-type': 'application/json',
                                 'content-length': str(len(FIRST)), 'cache-control': 'no-store'})
                self.assertEqual(b''.join(response.iter_raw()), FIRST.encode())
            with self.assertRaises(ValueError):
                client.get(cli.REPLAY_URL)

    def test_async_and_concurrent_clients(self):
        self.save(selection(PLAIN, 'de', plain=True))

        async def replay():
            transport = cli.replay_transport(self.path, **self.options)
            async with httpx.AsyncClient(transport=transport, trust_env=False) as client:
                result = await client.get(cli.REPLAY_URL, headers={'Accept': 'text/plain', 'Accept-Language': 'de'})
                self.assertEqual(result.headers['content-type'], 'text/plain')
                self.assertEqual(result.content, PLAIN.encode())

        asyncio.run(replay())
        transport = cli.replay_transport(self.path, **self.options)
        with httpx.Client(transport=transport, trust_env=False) as client:
            def attempt(_):
                try:
                    return client.get(cli.REPLAY_URL).content
                except ValueError:
                    return None
            with ThreadPoolExecutor(max_workers=4) as pool:
                self.assertCountEqual(pool.map(attempt, range(8)), [PLAIN.encode()] + [None] * 7)

    def test_rejected_request_consumes_permission_without_fallback(self):
        url = cli.REPLAY_URL
        for method, target, options in [
                ('POST', url, {}), ('GET', url, {'content': b'PRIVATE'}),
                ('GET', 'https://owner.invalid/', {}), ('GET', url + '?PRIVATE', {}),
                ('GET', url + 'other', {}), ('GET', url + '#PRIVATE', {}),
                *[('GET', url, {'headers': {name: 'PRIVATE'}}) for name in
                  ('Authorization', 'Proxy-Authorization', 'Cookie', 'Signature', 'X-Token', 'Host',
                   'Accept', 'Accept-Language')]]:
            with self.subTest(method=method, target=target, options=options):
                transport = cli.replay_transport(self.path, **self.options)
                with httpx.Client(transport=transport, trust_env=False) as client:
                    with self.assertRaises(ValueError) as error:
                        client.request(method, target, **options)
                    self.assertNotIn('PRIVATE', str(error.exception))
                    with self.assertRaises(ValueError):
                        client.get(url)

    def test_required_approval_and_exclusive_operation(self):
        for changes in (dict(confirm_replay=1), dict(confirm_replay=False), dict(fixture_sha256=None),
                        dict(text_sha256=digest(PLAIN)), dict(har_sha256='0' * 64), dict(fixture_sha256='0' * 64)):
            with self.assertRaises(ValueError):
                cli.replay_transport(self.path, **dict(self.options, **changes))
        a = self.args
        for args in (a[:5] + a[6:], a[:-2], a[:3] + a[5:], a[3:], a + ['--text-sha256', digest(PLAIN)],
                     a + ['--exchange'], a + ['--review-exchange', *a[1:3]], a + ['--confirm-get'],
                     a + ['--header-file', 'PRIVATE'], a + ['--port', '1234'], a + ['--monitor'],
                     a + ['--repeat', self.path], a + ['--session-file', 'PRIVATE']):
            self.invoke(2, *args)
        self.assertFalse(self.output.exists())

    def test_unsafe_paths_and_tamper_even_with_new_file_digest(self):
        self.path.chmod(0o644)
        self.invoke(2, *self.args)
        self.path.chmod(0o600)
        link = self.home / 'link'
        link.symlink_to(self.path)
        self.invoke(2, self.args[0], link, *self.args[2:])
        self.invoke(2, *self.args[:-1], link)
        raw = self.data['har']
        self.assertEqual(self.path.read_text(), raw)
        self.path.write_bytes((raw + ' ').encode())
        self.invoke(2, *self.args)
        for change in (raw.replace('owner.invalid', 'PRIVATE'), raw.replace('Accept-Language', 'Authorization'),
                       raw.replace('"log":', '"log":0,"log":'), raw.replace('no-store', 'PRIVATE'),
                       raw.replace('true', 'false'), raw + ' ' * 4096):
            self.assertNotEqual(change, raw)
            self.save(dict(self.data, har=change, har_sha256=digest(change)))
            self.invoke(2, *self.args)
        self.save(selection('{"ok":true,"token":"PRIVATE"}'))
        self.invoke(2, *self.args)
        self.assertFalse(self.output.exists())
