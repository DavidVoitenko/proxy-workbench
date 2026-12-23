"""Entire approved HAR series through the real CLI and in-memory HTTPX clients."""
import asyncio
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch_cli as cli
from tests.sites import test_replay242
from tests.sites.test_archive232 import diagnostic
from tests.sites.test_har234 import FIRST, SECOND, digest
from tests.sites.test_har240 import PLAIN, selection


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class ReplaySeries(unittest.TestCase):
    setUp = test_replay242.OfflineReplay.setUp
    save = test_replay242.OfflineReplay.save
    invoke = test_replay242.OfflineReplay.invoke

    def store(self, name, data):
        path = self.home / ('PRIVATE-' + name)
        if 'log' in data:
            raw, fmt, pin = json.dumps(data), 'diagnostic', '-'
        else:
            raw = data['har']
            fmt = 'text' if 'text_sha256' in data else 'json'
            pin = data.get('text_sha256') or data['fixture_sha256']
        path.write_bytes(raw.encode())
        path.chmod(0o600)
        return path, digest(raw), fmt, pin

    def sequence(self):
        timeout = diagnostic(2, 0)
        row = timeout['log']['entries'][0]
        row['_result'] = 'timeout'
        row['response']['httpVersion'] = ''
        return [self.store(str(i), x) for i, x in enumerate([
            selection(), selection(wait=6), selection(FIRST.rstrip()),
            diagnostic(1, 503), timeout, diagnostic(3, 407, proxy=True), selection(PLAIN, plain=True)])]

    @staticmethod
    def command(items):
        return [arg for row in items for arg in ('--replay-series', *row)] + ['--replay-all', '--confirm-replay']

    def test_cli_numbered_changes_exact_requests_and_redaction(self):
        items = self.sequence()
        before = list(self.home.iterdir())
        handle = httpx.MockTransport.handle_request
        requests = []

        def capture(mock, request):
            requests.append((mock, request.method, str(request.url)))
            return handle(mock, request)

        with patch.object(httpx.MockTransport, 'handle_request', capture):
            report = self.invoke(0, *self.command(items))
        self.assertEqual(requests, [(requests[0][0], 'GET', cli.REPLAY_URL)] * len(items))
        self.assertCountEqual(before, self.home.iterdir())
        self.assertEqual(set(report), {'kind', 'schema', 'entries'})
        self.assertEqual(report['kind'], 'offline_series_replay')
        rows = report['entries']
        self.assertEqual([r['entry'] for r in rows], list(range(1, 8)))
        self.assertEqual([r['status'] for r in rows], [200, 200, 200, 503, 0, 407, 200])
        self.assertEqual([r['change'] for r in rows],
                         ['initial', 'unchanged', 'changed', 'failed', 'missing', 'changed', 'recovered'])
        self.assertEqual([r['delivered'] for r in rows], [True] * 4 + [False, False, True])
        self.assertEqual(rows[2]['fields'], ['body'])
        self.assertEqual(rows[4]['result'], 'timeout')
        self.assertEqual(rows[5]['source'], 'proxy')
        self.assertEqual([r['bytes'] for r in rows], [len(FIRST), len(FIRST), len(FIRST) - 1,
                                                       None, None, None, len(PLAIN)])
        for secret in ['headers', 'url', 'retry-after', '1765432', 'text/plain', 'application/json',
                       'cache', 'en-US', 'replay.invalid', *[r[1] for r in items], digest(FIRST), digest(PLAIN)]:
            self.assertNotIn(secret, json.dumps(report))

    def test_httpx_exact_snapshots_and_failure_steps(self):
        items = self.sequence()
        transport = cli.replay_series_transport(items, confirm_replay=True)
        self.assertIsInstance(transport, httpx.MockTransport)
        for path, *_ in items:
            path.write_bytes(b'PRIVATE')
        items.clear()
        with httpx.Client(transport=transport, trust_env=False) as client:
            for body in (FIRST, FIRST, FIRST.rstrip()):
                self.assertEqual(client.get(cli.REPLAY_URL).content, body.encode())
            unavailable = client.get(cli.REPLAY_URL)
            self.assertEqual((unavailable.status_code, unavailable.content), (503, b''))
            self.assertEqual(dict(unavailable.headers), {'cache-control': 'no-store', 'content-length': '0'})
            for exc in (httpx.ReadTimeout, httpx.ProxyError):
                with self.assertRaises(exc):
                    client.get(cli.REPLAY_URL)
            response = client.get(cli.REPLAY_URL, headers={'Accept': 'text/plain', 'Accept-Language': 'en'})
            self.assertEqual(response.content, PLAIN.encode())
            with self.assertRaises(ValueError):
                client.get(cli.REPLAY_URL)

    def test_preflight_all_or_nothing_including_last_entry(self):
        first, *_, last = self.sequence()
        bad = self.store('bad', selection('{"ok":true,"secret":"PRIVATE"}'))
        duplicate = self.store('dup', dict(self.data, har=json.dumps(json.loads(self.data['har']), sort_keys=True)))
        a = self.store('a', diagnostic(6, 404))
        b = self.store('b', diagnostic(4, 404))
        other = self.store('other', diagnostic(7, 404, scope='d' * 64))
        extra = diagnostic(1, 404)
        extra['log']['entries'][0]['response']['content']['text'] = 'PRIVATE'
        unsafe = self.store('unsafe', selection(SECOND))
        unsafe[0].chmod(0o644)
        with patch('httpx.MockTransport') as build:
            for rows in ([first], [first] * 33, [first, duplicate], [first, bad], [first, unsafe],
                         [first, a, b], [a, first, other], [a, last, a], [first, self.store('x', extra)],
                         [first, (*last[:2], 'diagnostic', '-')], [first, (*a[:2], 'text', digest(PLAIN))],
                         [first, (*a[:3], digest(FIRST))], [first, (*last[:3], digest(FIRST))],
                         [first, (last[0], '0' * 64, *last[2:])], [first, (*last[:2], 'json', last[-1])]):
                self.invoke(2, *self.command(rows))
                with self.assertRaisesRegex(ValueError, 'check each private recording'):
                    cli.replay_series_transport(rows, confirm_replay=True)
            build.assert_not_called()

    def test_requires_exclusive_confirmation_and_rejects_bad_delivery(self):
        items = self.sequence()
        command = self.command(items)
        with patch.object(cli, '_read') as read:
            for consent in (1, False, 'yes', None):
                with self.assertRaises(ValueError):
                    cli.replay_series_transport(items, confirm_replay=consent)
            self.invoke(2, '--replay-all', '--confirm-replay')
            self.invoke(2, *command[:-1])
            for extra in (['--entry', '1'], ['--confirm-get'], ['--monitor'], ['--output', self.output],
                          ['--review-exchange', self.path, self.data['har_sha256']], ['--port', '1']):
                self.invoke(2, *command, *extra)
            read.assert_not_called()
        with patch.object(httpx.MockTransport, 'handle_request', return_value=httpx.Response(200, content=b'PRIVATE')):
            self.invoke(2, *command)
        self.assertFalse(self.output.exists())

    def test_mismatch_discards_all_remaining_permissions(self):
        rows = self.sequence()
        for request in [httpx.Request('GET', cli.REPLAY_URL, headers={'Authorization': 'PRIVATE'}),
                        httpx.Request('GET', cli.REPLAY_URL, headers={'Accept': 'text/plain'}),
                        httpx.Request('GET', cli.REPLAY_URL, content=b'PRIVATE'),
                        httpx.Request('GET', 'https://owner.invalid/'), httpx.Request('POST', cli.REPLAY_URL)]:
            transport = cli.replay_series_transport(rows, confirm_replay=True)
            with httpx.Client(transport=transport, trust_env=False) as client:
                self.assertEqual(client.get(cli.REPLAY_URL).content, FIRST.encode())
                with self.assertRaises(ValueError):
                    client.send(request)
                with self.assertRaises(ValueError):
                    client.get(cli.REPLAY_URL)

    def test_equal_size_changes_and_incomplete_200_without_body(self):
        broken = diagnostic(1)
        row = broken['log']['entries'][0]
        row['_result'] = 'incomplete_body'
        row['response']['bodySize'] = row['response']['content']['size'] = -1
        rows = [self.store(str(i), x) for i, x in enumerate([
            selection(), selection(SECOND), broken, diagnostic(2)])]
        result = self.invoke(0, *self.command(rows))['entries']
        self.assertEqual(len(FIRST), len(SECOND))
        self.assertEqual([r['change'] for r in result], ['initial', 'changed', 'missing', 'recovered'])
        self.assertEqual([r['status'] for r in result], [200] * 4)
        transport = cli.replay_series_transport(rows[2:], confirm_replay=True)
        with httpx.Client(transport=transport, trust_env=False) as client:
            with self.assertRaises(httpx.ReadError):
                client.get(cli.REPLAY_URL)
            self.assertEqual(client.get(cli.REPLAY_URL).content, b'')
        self.invoke(2, *self.command(rows)[:-2], '--entry', '1', '--output', self.output, '--confirm-replay')
        self.assertFalse(self.output.exists())

    def test_32_entries_async_and_shared_across_threads(self):
        rows = [self.store(str(i), selection(wait=i)) for i in range(1, 33)]
        self.assertEqual(len(self.invoke(0, *self.command(rows))['entries']), 32)

        async def run():
            transport = cli.replay_series_transport(rows, confirm_replay=True)
            async with httpx.AsyncClient(transport=transport, trust_env=False) as client:
                for _ in rows:
                    self.assertEqual((await client.get(cli.REPLAY_URL)).content, FIRST.encode())
                with self.assertRaises(ValueError):
                    await client.get(cli.REPLAY_URL)

        asyncio.run(run())
        transport = cli.replay_series_transport([rows[0], self.store('last', selection(SECOND))], confirm_replay=True)
        with httpx.Client(transport=transport, trust_env=False) as client:
            def attempt(_):
                try:
                    return client.get(cli.REPLAY_URL).content
                except ValueError:
                    return None

            with ThreadPoolExecutor(max_workers=4) as pool:
                self.assertCountEqual(pool.map(attempt, range(8)), [FIRST.encode(), SECOND.encode()] + [None] * 6)
