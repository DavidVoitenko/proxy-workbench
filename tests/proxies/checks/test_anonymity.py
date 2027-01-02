import asyncio
import contextlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx

from tests.support.workbench_support import add_candidate, store_result  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from proxy_workbench.proxies.checks import anonymity
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as p
from proxy_workbench.proxies.checks.reputation import result_allowed

#: A result fixture describes a measurement that just happened; the
#: admission contract has no "fresh forever" state.
_NOW = time.time()


def setUpModule():
    """The rows expire, and this module may start long after it was imported."""
    global _NOW
    _NOW = time.time()


# Synthetic public address standing in for "this machine"; no traffic leaves loopback.
OWN_IP = '93.184.216.34'
JUDGE = 'http://judge.invalid/get'


def echo(origin, headers=None):
    return json.dumps({'origin': origin, 'headers': dict({'Host': 'judge.invalid'}, **(headers or {}))})


def scan_config(judge=JUDGE):
    cfg = dict(version=2, targets=[dict(url='http://service.invalid/check', method='GET', statuses=[200],
                                        headers={}, contains='healthy', sha256=None)],
               attempts=2, timeout=0.5, max_bytes=4096, request_profile='workbench')
    if judge:
        cfg['anonymity'] = {'judge_url': judge}
    return cfg


def result_row(proxy, level=None):
    row = dict(proxy=proxy, reliability=1, min_target_reliability=1, latency_ms=10, jitter_ms=1,
               score=90, successes=2, requests=2, checked_at=_NOW, samples=[])
    if level:
        row['anonymity'] = {'level': level, 'signals': []}
    return row


class ClassifyTests(unittest.TestCase):
    def test_levels_from_json_echo(self):
        own = {OWN_IP}
        self.assertEqual(anonymity.classify(echo(OWN_IP), own)['level'], 'transparent')
        leaked = anonymity.classify(echo('11.0.0.1', {'X-Forwarded-For': OWN_IP}), own)
        self.assertEqual(leaked, {'level': 'transparent', 'signals': ['real_ip']})
        revealed = anonymity.classify(echo('11.0.0.1', {'Via': '1.1 squid', 'X-Forwarded-For': 'unknown'}), own)
        self.assertEqual(revealed['level'], 'anonymous')
        self.assertEqual(revealed['signals'], ['via', 'x-forwarded-for'])
        self.assertEqual(anonymity.classify(echo('11.0.0.1'), own), {'level': 'elite', 'signals': []})

    def test_levels_from_cgi_style_echo(self):
        own = {OWN_IP}
        body = b'REMOTE_ADDR = 11.0.0.1\nHTTP_PROXY_CONNECTION = keep-alive\nSERVER_ADDR = 11.0.0.9\n'
        self.assertEqual(anonymity.classify(body, own), {'level': 'anonymous', 'signals': ['proxy-connection']})
        self.assertEqual(anonymity.classify(b'REMOTE_ADDR = 11.0.0.1\n', own)['level'], 'elite')

    def test_exit_ip_from_labeled_fields(self):
        self.assertEqual(anonymity.exit_ip(b'REMOTE_ADDR = 11.0.0.1\nSERVER_ADDR = 11.0.0.9\n'), '11.0.0.1')
        self.assertEqual(anonymity.exit_ip(echo('11.0.0.2')), '11.0.0.2')
        self.assertEqual(anonymity.exit_ip(b'{"ip": "2001:4860:4860::8888"}'), '2001:4860:4860::8888')
        self.assertIsNone(anonymity.exit_ip(b'SERVER_ADDR = 11.0.0.9\nREMOTE_ADDR = 10.0.0.1'))
        row = {'anonymity': {'exit_ip': '11.0.0.2'}}
        self.assertEqual(p.exit_country(row, lambda proxy: 'NL' if proxy == 'http://11.0.0.2:1' else None), 'NL')
        self.assertIsNone(p.exit_country({'anonymity': {}}, lambda proxy: 'NL'))

    def test_plain_words_are_not_header_signals(self):
        text = '<p>Sent via our gateway. Forwarded to support.</p><p>origin 11.0.0.1</p>'
        self.assertEqual(anonymity.classify(text, {OWN_IP})['level'], 'elite')

    def test_public_ip_extraction_skips_private_ranges(self):
        text = 'a 10.0.0.1 b 192.168.1.1 c 11.0.0.1 d 2001:4860:4860::8888 e 127.0.0.1 f 1.1'
        self.assertEqual(anonymity.extract_public_ips(text), {'11.0.0.1', '2001:4860:4860::8888'})

    def test_validation_and_filters(self):
        self.assertIsNone(anonymity.validate_judge(None))
        self.assertIsNone(anonymity.validate_judge({'judge_url': ''}))
        self.assertEqual(anonymity.validate_judge({'judge_url': JUDGE}), {'judge_url': JUDGE})
        for bad in ('ftp://judge.invalid/', 'http://user:pw@judge.invalid/', 'http://judge.invalid:0/', 42):
            with self.assertRaises(ValueError):
                anonymity.validate_judge({'judge_url': bad})
        with self.assertRaises(ValueError):
            anonymity.validate_min_level('paranoid')
        elite, plain = result_row('http://11.0.0.1:80', 'elite'), result_row('http://11.0.0.2:80', 'anonymous')
        self.assertTrue(anonymity.allows(plain, 'any'))
        self.assertTrue(anonymity.allows(plain, 'anonymous'))
        self.assertFalse(anonymity.allows(plain, 'elite'))
        self.assertTrue(result_allowed(elite, 1, min_anonymity='elite'))
        self.assertFalse(result_allowed(result_row('http://11.0.0.3:80'), 1, min_anonymity='anonymous'))

    def test_profile_identity_is_unchanged_without_judge(self):
        args = SimpleNamespace(config=None, url='http://service.invalid/', attempts=3, timeout=8,
                               max_bytes=1024, request_profile=None, judge_url=None)
        self.assertNotIn('anonymity', p.target_config(args))
        args.judge_url = JUDGE
        self.assertEqual(p.target_config(args)['anonymity'], {'judge_url': JUDGE})

    def test_gui_settings_validation(self):
        settings = gui.defaults()
        settings.update(anonymity={'judge_url': ' ' + JUDGE + ' '}, min_anonymity='elite')
        clean = gui.validate(settings)
        self.assertEqual(clean['anonymity'], {'judge_url': JUDGE})
        self.assertEqual(clean['min_anonymity'], 'elite')
        for bad in ({'anonymity': {'judge_url': 'file:///etc/hosts'}}, {'anonymity': 'x'}, {'min_anonymity': 'max'}):
            with self.assertRaises(ValueError):
                gui.validate(dict(gui.defaults(), **bad))


class JudgeTransportTests(unittest.IsolatedAsyncioTestCase):
    async def serve(self, respond):
        async def handler(reader, writer):
            try:
                request = await reader.readuntil(b'\r\n\r\n')
                body = respond(request).encode()
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body)
                await writer.drain()
            finally:
                writer.close()
                with contextlib.suppress(OSError):
                    await writer.wait_closed()
        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        return server, f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}'

    async def test_check_proxy_rates_each_mock_proxy(self):
        mode = ['elite']

        def respond(request):
            if request.startswith(b'GET http://service.invalid/'):
                return 'healthy'
            assert request.startswith(b'GET ' + JUDGE.encode())
            return {'transparent': echo('11.0.0.5', {'X-Forwarded-For': OWN_IP}),
                    'anonymous': echo('11.0.0.5', {'Via': '1.1 mock'}),
                    'elite': echo('11.0.0.5')}[mode[0]]

        server, proxy = await self.serve(respond)
        # On a loaded Windows runner the first proactor callback can take
        # over a second. This fixture checks two successful responses and
        # their classification, not the mock server's startup latency.
        self.assertTrue(server.is_serving())
        await asyncio.sleep(0)
        async with server:
            for level in ('transparent', 'anonymous', 'elite'):
                mode[0] = level
                row = await p.check_proxy(proxy, dict(scan_config(), timeout=3), p.Rate(0), own_ips={OWN_IP})
                self.assertEqual(row['successes'], 2)
                self.assertEqual(row['anonymity']['level'], level)
            row = await p.check_proxy(proxy, dict(scan_config(judge=None), timeout=3), p.Rate(0), own_ips={OWN_IP})
            self.assertNotIn('anonymity', row)

    async def test_dead_proxy_is_not_judged_and_judge_errors_are_unknown(self):
        def respond(request):
            return 'healthy' if request.startswith(b'GET http://service.invalid/') else 'x' * (anonymity.MAX_JUDGE_BYTES + 1)

        server, proxy = await self.serve(respond)
        async with server:
            row = await p.check_proxy(proxy, scan_config(), p.Rate(0), own_ips={OWN_IP})
            self.assertEqual(row['anonymity']['level'], 'unknown')
            self.assertEqual(row['anonymity']['error'], 'BODY_TOO_LARGE')
        dead = await p.check_proxy(proxy, scan_config(), p.Rate(0), own_ips={OWN_IP})
        self.assertEqual(dead['successes'], 0)
        self.assertNotIn('anonymity', dead)

    async def test_detect_own_ips_from_direct_judge(self):
        """A self-hosted judge echoes loopback and LAN addresses, and they count.

        This test used to assert that a judge echoing only ``10.1.2.3`` raises,
        because ``extract_public_ips`` was called with the default
        ``global_only=True``.  That default is right for a public judge and
        wrong for a self-hosted one: a judge on the same machine answers with
        the loopback address it saw, and dropping it left the baseline empty --
        which then made every endpoint look ``elite`` for want of a comparison
        (or ``unknown``, because the judge could not be verified).  The call
        now passes ``global_only=False`` and the judge's own addresses are still
        subtracted, so its server address never becomes ours.
        """
        body = [f'REMOTE_ADDR = {OWN_IP}\nSERVER_ADDR = 127.0.0.1\n']
        server, url = await self.serve(lambda request: body[0])
        async with server:
            self.assertEqual(await p.detect_own_ips(scan_config(judge=url + '/azenv')), {OWN_IP})
            # A LAN-only echo is now a baseline, not a refusal.
            body[0] = 'REMOTE_ADDR = 10.1.2.3\n'
            self.assertEqual(await p.detect_own_ips(scan_config(judge=url + '/azenv')),
                             {'10.1.2.3'})
            # A judge that shows no address at all still refuses: an empty
            # baseline would make every leak undetectable.
            body[0] = 'nothing here\n'
            with self.assertRaises(ValueError):
                await p.detect_own_ips(scan_config(judge=url + '/azenv'))

    async def test_both_addresses_of_this_computer_are_learnt(self):
        """One request shows one address, and a proxy may pass on the other."""
        own = {4: OWN_IP, 6: '2606:2800:220:1::34'}
        asked = []

        async def judge(client, url, headers):
            local = client._transport._pool._local_address
            asked.append(local)
            if local == broken:
                raise httpx.ConnectError('no route')
            return echo(own[4 if local == '0.0.0.0' or local is None and first == 4 else 6]).encode()

        def names(*versions):
            hosts = {4: (socket.AF_INET, '11.0.0.9'), 6: (socket.AF_INET6, '2606:4700::9')}
            return [(hosts[v][0], socket.SOCK_STREAM, 6, '', (hosts[v][1], 0)) for v in versions]

        for first, offered, broken, expected, requests in (
                (6, (4, 6), 'none', set(own.values()), [None, '0.0.0.0']),
                (4, (4, 6), 'none', set(own.values()), [None, '::']),
                (4, (4, 6), '::', {own[4]}, [None, '::']),
                (4, (4,), 'none', {own[4]}, [None])):
            asked.clear()
            with (self.subTest(first=first, offered=offered, broken=broken),
                  patch.object(anonymity, 'fetch_judge', judge),
                  patch.object(asyncio.get_running_loop(), 'getaddrinfo', AsyncMock(return_value=names(*offered)))):
                found = await p.detect_own_ips(scan_config())
                self.assertEqual((found, asked), (expected, requests))
        leak = echo('11.0.0.1', {'X-Cluster-Client-Ip': OWN_IP})
        self.assertEqual(anonymity.classify(leak, {own[6]})['level'], 'elite')      # What was said before.
        self.assertEqual(anonymity.classify(leak, set(own.values()))['level'], 'transparent')


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.db = p.open_db(self.home / 'test.sqlite3')

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def store(self, profile, cfg, rows):
        self.db.execute('INSERT INTO profiles(id, config) VALUES (?, ?)', (profile, json.dumps(cfg)))
        for row in rows:
            add_candidate(self.db, (row['proxy']))
            store_result(self.db, (profile, row['proxy'], json.dumps(row)))
        self.db.commit()

    def test_min_anonymity_and_protocol_files(self):
        rows = [result_row('http://11.0.0.1:8080', 'elite'), result_row('socks5://11.0.0.2:1080', 'anonymous'),
                result_row('socks5h://[2001:db8::1]:1080', 'elite'), result_row('https://11.0.0.4:443', 'transparent'),
                result_row('http://11.0.0.5:3128', 'unknown')]
        self.store('judged', scan_config(), rows)
        out = self.home / 'out'
        report = p.export(self.db, 'judged', out, min_success=1)
        self.assertEqual(report['exported'], 5)
        self.assertEqual(report['anonymity']['counts'],
                         {'elite': 2, 'anonymous': 1, 'transparent': 1, 'unknown': 1})
        self.assertEqual((out / 'http.txt').read_text(encoding='utf-8').split(), ['11.0.0.1:8080', '11.0.0.5:3128'])
        self.assertEqual(sorted((out / 'socks5.txt').read_text(encoding='utf-8').split()),
                         ['11.0.0.2:1080', '[2001:db8::1]:1080'])
        self.assertEqual((out / 'https.txt').read_text(encoding='utf-8').split(), ['11.0.0.4:443'])
        self.assertIn('anonymity', (out / 'ranked.csv').read_text(encoding='utf-8').splitlines()[0])
        self.assertEqual(p.export(self.db, 'judged', out, min_success=1, min_anonymity='anonymous')['exported'], 3)
        elite = p.export(self.db, 'judged', out, min_success=1, min_anonymity='elite')
        self.assertEqual(elite['exported'], 2)
        self.assertEqual(elite['anonymity']['min_level'], 'elite')

    def test_min_anonymity_is_ignored_without_judge(self):
        self.store('plain', scan_config(judge=None), [result_row('http://11.0.0.1:8080')])
        report = p.export(self.db, 'plain', self.home / 'out', min_success=1, min_anonymity='elite')
        self.assertEqual(report['exported'], 1)
        self.assertFalse(report['anonymity']['enabled'])


if __name__ == '__main__':
    unittest.main()
