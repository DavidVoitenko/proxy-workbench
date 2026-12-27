"""Public Telegram lists. Loopback sockets, synthetic inputs and the regular snapshot builder."""
from __future__ import annotations

import asyncio
import gzip
import importlib.util
import io
import ipaddress
import json
import struct
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from tests.integrations.telegram import test_telegram_secrets as mt
from tests.unblock.ways.test_unblock_telegram import answer
from tests.support.unix_text import setUpModule  # noqa: F401  unittest calls it

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('telegram_readme', ROOT / 'packaging/fresh_readme.py')
readme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(readme)
tg = readme._load_sibling('fresh_telegram', 'fresh_telegram.py')
fresh = readme.fresh_proxies
STAMP = '2026-12-26T14:00:00Z'
NOW = datetime.fromisoformat(STAMP)


class Protocol(unittest.IsolatedAsyncioTestCase):
    async def open_socks(self, mode):
        self.sent = []
        self.ready, self.closed = asyncio.Event(), asyncio.Event()

        async def handler(reader, writer):
            try:
                self.sent.append(await reader.readexactly(3))
                writer.write(b'\x05\x00')
                self.sent.append(await reader.readexactly(10))
                writer.write(b'\x05\x00\x00\x01' + bytes(6))
                self.sent.append(await reader.readexactly(48))
                reply = answer(self.sent[-1][8:])
                self.ready.set()
                if mode == 'wrong nonce':
                    reply = reply[:24] + bytes(16) + reply[40:]
                if mode == 'oversized':
                    writer.write(b'\xff' * 4)
                elif mode == 'partial':
                    writer.write(b'\x08\x00')
                    return
                elif mode != 'silent':
                    writer.write(struct.pack('<I', len(reply)) + reply)
                await reader.read()
            finally:
                writer.close()
                await writer.wait_closed()
                self.closed.set()

        server = await self.enterAsyncContext(await asyncio.start_server(handler, '127.0.0.1', 0))
        return tg.Proxy('127.0.0.1', server.sockets[0].getsockname()[1])

    async def test_socks_connects_only_to_production_dc_and_sends_req_pq_multi(self):
        nonces = set()
        for dc, address in [(2, '149.154.167.51'), (4, '149.154.167.91')]:
            item = await self.open_socks('ok')
            passed, limited = await tg.measure([item], dc)
            await asyncio.wait_for(self.closed.wait(), 5)
            self.assertFalse(limited)
            self.assertGreater(passed[item], 0)
            greeting, connect, request = self.sent
            self.assertEqual(greeting, b'\x05\x01\x00')
            self.assertEqual(connect, b'\x05\x01\x00\x01' + ipaddress.ip_address(address).packed + b'\x01\xbb')
            tag, length, auth, msg, size, op, nonce = struct.unpack('<IIQQII16s', request)
            self.assertEqual((tag, length, auth, msg % 4, size, op), (0xeeeeeeee, 40, 0, 0, 20, 0xbe7e8ef1))
            nonces.add(nonce)
        self.assertEqual(len(nonces), 2)

    async def test_connect_alone_wrong_nonce_short_and_oversized_replies_do_not_pass(self):
        for mode in ('wrong nonce', 'partial', 'oversized'):
            with self.subTest(mode=mode):
                item = await self.open_socks(mode)
                self.assertEqual(await tg.measure([item], 2), ({}, False))
                await asyncio.wait_for(self.closed.wait(), 5)

    async def test_cancellation_closes_a_silent_connection(self):
        item = await self.open_socks('silent')
        task = asyncio.create_task(tg.measure([item], 2))
        try:
            await asyncio.wait_for(self.ready.wait(), 5)
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        await asyncio.wait_for(self.closed.wait(), 5)

    async def test_two_sources_to_two_rounds_on_loopback(self):
        socks = await self.open_socks('ok')
        server = mt.Exchange.serve(self, mt.DD)
        proxy = tg.Proxy('45.2.2.2', 443, mt.DD)
        local = {('45.1.1.1', 1080): (socks.server, socks.port), (proxy.server, proxy.port): server.server_address}
        open_connection = asyncio.open_connection

        async def route(host, port, **kwargs):
            return await open_connection(*local[host, port], **kwargs)

        async def download(url, *, limit):
            if url == tg.SOURCES['mtproto']:
                return proxy.link().encode()
            return b'45.1.1.1:1080\n'

        with (patch.object(tg, 'get_bytes', download), patch.object(tg, 'PAUSE', 0),
              patch.object(asyncio, 'open_connection', route)):
            results = await tg.check()
        self.assertEqual({p for p, _, _ in results}, {tg.Proxy('45.1.1.1', 1080), proxy})
        self.assertEqual([call[1] for call in server.calls], [2, 2])
        self.assertEqual(len(self.sent), 6)
        self.assertNotEqual(self.sent[2][-16:], self.sent[5][-16:])
        self.assertEqual([str(ipaddress.ip_address(packet[4:8])) for packet in self.sent[1::3]],
                         ['149.154.167.51', '149.154.167.91'])

    async def test_mtproxy_plain_padded_and_fake_tls_use_real_exchange(self):
        for secret in (mt.PLAIN, mt.DD, mt.EE):
            server = mt.Exchange.serve(self, secret)
            item = tg.Proxy(*server.server_address, secret)
            passed, limited = await tg.measure([item], 2)
            self.assertFalse(limited)
            self.assertGreater(passed[item], 0)
            self.assertEqual(server.calls[0][1], 2)
            server.mode = 'stale'
            self.assertEqual(await tg.measure([item], 2), ({}, False))
            server.mode = 'rate'
            self.assertEqual(await tg.measure([item], 2), ({}, True))


class Selection(unittest.TestCase):
    def test_explicit_public_ipv4_only_exclusions_limits_and_canonical_links(self):
        excluded = tg.fresh_servers.left_out
        unwanted = frozenset([excluded._digest(excluded.canonical('45.2.2.0/24'))])
        raw = (b'1.2.3.4:80\n1.2.3.4:81\n127.0.0.1:1080\n45.2.2.1:8000\n192.168.1.1:1\n'
               b'1.1.1.1:65536\n1.1.1.1:0\nu:p@1.2.3.9:1080\nexample.com:443\n\xff\n')
        self.assertEqual(tg.candidates('socks5', raw, unwanted), [tg.Proxy('1.2.3.4', 80)])
        self.assertFalse(tg.candidates('socks5', raw + bytes(tg.MAX_SOURCE), unwanted))
        raw = ''.join(f'45.10.1.{i}:80\n' for i in range(1, 200)).encode()
        self.assertEqual(len(tg.candidates('socks5', raw, unwanted)), tg.PER_SOURCE)
        link = 'https://t.me/proxy?port=443&server=45.4.4.4&secret=' + mt.EE.hex()
        lines = [link, link.replace('45.4.4.4', 'localhost'), link.replace('45.4.4.4', '10.0.0.1'),
                 link.replace('45.4.4.4', '45.2.2.5'), link.replace('45.4.4.4', 'host.example'),
                 link.replace('45.4.4.4', '45.4.4.9') + '&port=80', link.replace(mt.EE.hex(), 'invalid')]
        item, = tg.candidates('mtproto', '\n'.join(lines).encode(), unwanted)
        self.assertEqual(item, tg.Proxy('45.4.4.4', 443, mt.EE))
        self.assertEqual(item.link(), 'tg://proxy?server=45.4.4.4&port=443&secret=' + tg.probe.encode_secret(mt.EE))
        self.assertNotIn('secret', repr(item))

    def test_only_first_pass_successes_retried_after_pause_and_only_two_successes_published(self):
        events = []

        async def get(url, *, limit):
            self.assertEqual(limit, tg.MAX_SOURCE)
            if url == tg.SOURCES['mtproto']:
                return tg.Proxy('45.2.2.1', 443, mt.DD).link().encode()
            self.assertEqual(url, tg.SOURCES['socks5'])
            return b'45.1.1.1:80\n45.1.1.2:81\n45.1.1.3:82\n'

        async def measure(items, dc):
            events.append((dc, [item.server for item in items]))
            return {p: p.port for p in items if p.port != (81 if dc == 2 else 82)}, False

        async def pause(seconds):
            events.append(seconds)

        with patch.object(tg, 'get_bytes', get), patch.object(tg, 'measure', measure), patch.object(tg.asyncio, 'sleep', pause):
            results = asyncio.run(tg.check())
        self.assertEqual(events, [(2, ['45.1.1.1', '45.2.2.1', '45.1.1.2', '45.1.1.3']),
                                  10, (4, ['45.1.1.1', '45.2.2.1', '45.1.1.3'])])
        self.assertEqual([p.server for p, _, _ in results], ['45.1.1.1', '45.2.2.1'])

    def test_failed_source_isolated_and_rate_limit_stops_new_probes(self):
        result = AsyncMock(side_effect=[b'45.1.1.1:80\n45.1.1.2:81', None])
        with patch.object(tg, 'get_bytes', result), patch.object(tg, 'socks_exchange', return_value='rate_limited') as send:
            self.assertEqual(asyncio.run(tg.check()), [])
            self.assertEqual(send.await_count, 1)

    def test_report_counts_both_rounds_and_looks_up_hosts_offline(self):
        from proxy_workbench.proxies.checks.geography import geoip

        proxy = tg.Proxy('45.2.2.1', 443, mt.DD)
        database = gzip.compress(b'45.1.1.0,45.1.1.255,NL\n45.2.2.0,45.2.2.255,DE\n')
        fetched = []

        async def get(url, *, limit):
            if url == tg.SOURCES['mtproto']:
                return proxy.link().encode()
            if url == tg.SOURCES['socks5']:
                return b'45.1.1.1:80\n45.1.1.2:81\n45.1.1.3:82\n45.1.1.1:80\n'
            fetched.append((url, limit))
            return database

        async def measure(items, dc):
            return {item: 1 for item in items if item.port != (81 if dc == 2 else 82)}, False

        log = io.StringIO()
        with (patch.object(tg, 'get_bytes', get), patch.object(tg, 'measure', measure),
              patch.object(tg, 'PAUSE', 0), patch.object(geoip, 'candidate_months', return_value=['2026-01']),
              redirect_stdout(log), redirect_stderr(log)):
            self.assertEqual(len(asyncio.run(tg.check())), 2)
            self.assertFalse(fetched)
            self.assertEqual(len(asyncio.run(tg.check(report=True))), 2)
        self.assertEqual(fetched, [(geoip.DOWNLOAD_URL.format(month='2026-01'), geoip.MAX_DOWNLOAD_BYTES)])
        self.assertIn('Telegram found=4 answered=3 passed_twice=2 rate_limited=0', log.getvalue())
        self.assertIn('socks5 found=3 answered=2 passed_twice=1', log.getvalue())
        self.assertIn('mtproto found=1 answered=1 passed_twice=1', log.getvalue())
        self.assertIn('DE=1 NL=1', log.getvalue())
        self.assertIn(geoip.ATTRIBUTION, log.getvalue())
        for value in ('45.1.1.', proxy.server, tg.probe.encode_secret(mt.DD), 'tg://'):
            self.assertNotIn(value, log.getvalue())

    def test_report_handles_missing_or_corrupt_countries_and_counts_empty_runs(self):
        log = io.StringIO()
        broken = gzip.compress(b'45.1.1.0,45.1.1.255,NL\n45.2.2.0,45.2.2.255,wrong\n')
        with patch.object(tg, 'get_bytes', return_value=broken) as get, redirect_stdout(log):
            asyncio.run(tg.report_countries([tg.Proxy('45.1.1.1', 80)]))
            self.assertEqual(get.await_count, 2)
            get.return_value = None
            self.assertEqual(asyncio.run(tg.check(report=True)), [])
            self.assertEqual(get.await_count, 2 + len(tg.SOURCES))
        self.assertIn('host country: unknown=1', log.getvalue())
        self.assertIn('found=0 answered=0 passed_twice=0', log.getvalue())
        self.assertIn('host country: 0', log.getvalue())
        self.assertNotIn('45.1.', log.getvalue())


class Publication(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.folder / 'source'
        self.out = self.folder / 'snapshot'

    def test_top_twenty_by_worse_reply_deduplication_txt_matches_json(self):
        results = [(tg.Proxy('45.10.1.1', 443, mt.EE), 2, 55), (tg.Proxy('45.10.1.1', 80), 1, 95)]
        results += [(tg.Proxy(f'45.10.2.{i}', 1080), i, i + 50) for i in range(25, 0, -1)]
        self.assertEqual(tg.write_lists(self.source, results, STAMP), 20)
        (self.source / 'telegram.txt').write_text('tg://socks?server=127.0.0.1&port=80\n')
        self.assertEqual(tg.sync(self.source, self.out, NOW), 20)
        doc = json.loads((self.out / 'proxies/telegram.json').read_text())
        self.assertEqual(doc['checked_at'], STAMP)
        self.assertEqual(doc['sources'], tg.SOURCES)
        self.assertEqual(doc['licenses'], {'socks5': 'MIT', 'mtproto': 'MIT'})
        rows = doc['proxies']
        self.assertEqual([r['latency_ms'] for r in rows], [51, 52, 53, 54, 55, *range(55, 70)])
        self.assertEqual(rows[4]['kind'], 'mtproto')
        txt = (self.out / 'proxies/telegram.txt').read_text().splitlines()
        self.assertEqual(txt[4], results[0][0].link())
        self.assertEqual(txt[0], 'tg://socks?server=45.10.2.1&port=1080')
        self.assertEqual(len(txt), 20)
        self.assertNotIn('127.0.0.1', str(txt))

    def test_invalid_snapshots_cannot_inject_links_or_refresh_stale_measurements(self):
        self.source.mkdir()
        path = self.source / 'telegram.json'
        valid = {'kind': 'socks5', 'server': '45.1.1.1', 'port': 80, 'first_ms': 2, 'second_ms': 12}
        doc = {'schema': 1, 'checked_at': STAMP, 'proxies': [valid]}
        for raw in [b'[]', b'{' * 3000, bytes(tg.MAX_SNAPSHOT + 1), b'{"schema":1,"schema":1}',
                    json.dumps(dict(doc, schema=True)).encode(), json.dumps(dict(doc, proxies=[valid]*21)).encode()]:
            path.write_bytes(raw)
            self.assertEqual(tg.sync(self.source, self.out, NOW), 0)
            self.assertFalse(self.out.exists())
        path.write_text(json.dumps(doc))
        for offset in (-2, 2):
            self.assertEqual(tg.sync(self.source, self.out, NOW + timedelta(hours=offset)), 0)
        changes = [{'server': ip} for ip in ('10.4.5.6', 'https://1.1.1.1', '0.0.0.0', '1.2.3.4&secret=foo')]
        changes += [{'port': True}, {'port': 65536}, {'kind': 'mtproto', 'secret': 'bad'}, {'first_ms': True},
                    {'second_ms': 0}, {'secret': 'bad'}, {'kind': []}]
        doc['proxies'] = [dict(valid, **changed) for changed in changes] + [dict(valid, url='javascript:alert(1)')]
        path.write_text(json.dumps(doc))
        self.assertEqual(tg.sync(self.source, self.out, NOW), 1)
        self.assertNotIn('javascript:', (self.out / 'proxies/telegram.json').read_text())

    def test_regular_collector_and_branch_builder_on_off_and_failure(self):
        sample = fresh.ProxyCandidate('45.120.1.1:80', '45.120.1.1', 80, ('socks5',))

        def runner(*args, **kwargs):
            return SimpleNamespace(stdout=json.dumps([{'at': 0, 'kind': 'socks5', 'delay': 18, 'country': 'NL'}]), stderr='')

        async def collect():
            return [sample]

        baseline, previous = None, None
        for n, mode in enumerate(('off', 'on', 'off', 'error')):
            source, out = self.folder / f'new{n}', self.folder / f'out{n}'
            args = ['--engine', '/fake', '--least', '1', '--out-dir', str(source)]
            if mode != 'off':
                args.append('--telegram')
            with patch.object(tg, 'check', return_value=[(tg.Proxy('45.120.1.2', 80), 8, 29)]) as check:
                if mode == 'error':
                    check.side_effect = TimeoutError
                self.assertEqual(fresh.main(args, collector=collect, runner=runner, now=STAMP), 0)
                self.assertEqual(check.await_count, int(mode != 'off'))
            self.assertEqual(readme.main(['--new-dir', str(source), '--out-dir', str(out)] +
                                         (['--prev-dir', str(previous)] if previous else [])), 0)
            previous = out
            for suffix in ('json', 'txt'):
                self.assertEqual((out / f'proxies/telegram.{suffix}').exists(), mode == 'on')
            other = [(out / path).read_bytes() for path in ('proxies.txt', 'proxies.json', 'proxies/socks5.txt')]
            baseline = baseline or other
            self.assertEqual(other, baseline)

    def test_optional_check_runs_alongside_collection_and_cannot_change_its_result(self):
        item = fresh.ProxyCandidate('45.1.1.1:80', '45.1.1.1', 80, ('socks5',))

        async def collect():
            started.set()
            await asyncio.wait_for(telegram_started.wait(), 5)
            return [item]

        async def failing_check(folder):
            telegram_started.set()
            await asyncio.wait_for(started.wait(), 5)
            raise RuntimeError('sensitive failure details')

        started, telegram_started = asyncio.Event(), asyncio.Event()
        log = io.StringIO()
        with patch.object(tg, 'run_async', failing_check), redirect_stderr(log):
            self.assertEqual(asyncio.run(fresh._collect_lists(collect, self.source)), [item])
        self.assertIn('RuntimeError', log.getvalue())
        self.assertNotIn('sensitive failure details', log.getvalue())

        async def upstream():
            return [item]

        with patch.object(fresh.fresh_servers, '_load_sibling', side_effect=ImportError):
            self.assertEqual(asyncio.run(fresh._collect_lists(upstream, self.source)), [item])
        with patch.object(tg, 'run_async', side_effect=asyncio.CancelledError):
            self.assertEqual(asyncio.run(fresh._collect_lists(upstream, self.source)), [item])

    def test_empty_check_write_failure_and_size_limit_leave_other_branch_files_identical(self):
        self.source.mkdir()
        (self.source / 'proxies.txt').write_text('socks5://45.1.1.1:80\n')
        (self.source / 'proxies.json').write_text(json.dumps({'checked_at': STAMP, 'published': 1}))

        def build(mode):
            folder = self.folder / mode
            info = readme.build_branch_files(self.source, None, folder, now=STAMP)
            self.assertEqual(info['branch_bytes'], readme.fresh_quality.branch_size_bytes(folder))
            return {path.relative_to(folder).as_posix(): path.read_bytes()
                    for path in folder.rglob('*') if path.is_file()}

        baseline = build('off')
        self.assertIn('proxies/socks5.txt', baseline)
        with patch.object(tg, 'check', return_value=[]), patch.object(tg, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = NOW
            self.assertEqual(tg.run(self.source), 2)
        empty = build('empty')
        self.assertEqual(json.loads(empty.pop('proxies/telegram.json'))['proxies'], [])
        self.assertEqual(empty.pop('proxies/telegram.txt'), b'')
        self.assertEqual(empty, baseline)

        tg.write_lists(self.source, [(tg.Proxy('45.2.2.2', 80), 5, 7)], STAMP)
        with patch.object(readme.fresh_quality, 'BRANCH_MAX_BYTES', sum(map(len, baseline.values()))):
            self.assertEqual(build('full'), baseline)
        with patch.object(tg, 'sync', side_effect=RuntimeError('snapshot unavailable')):
            self.assertEqual(build('sync_failed'), baseline)
        write = tg.fresh_servers._atomic_write

        def fail_json(path, text):
            if path.name == 'telegram.json':
                raise OSError('write failed')
            write(path, text)

        with patch.object(tg.fresh_servers, '_atomic_write', fail_json):
            self.assertEqual(build('write_failed'), baseline)


class Workflows(unittest.TestCase):
    def test_scheduled_collector_opts_in_and_trial_cannot_publish(self):
        workflows = ROOT / '.github/workflows'
        regular = (workflows / 'fresh-servers.yml').read_text()
        self.assertRegex(regular, r'python packaging/fresh_proxies\.py [^\n]*--telegram\b')
        trial = (workflows / 'telegram-try.yml').read_text()
        triggers = trial.split('\non:\n')[1].split('\n\n')[0]
        self.assertEqual(triggers.splitlines(), ['  workflow_dispatch:', '  push:', '    branches: [ci/tglive]'])
        self.assertIn('permissions:\n  contents: read', trial)
        self.assertIn('persist-credentials: false', trial)
        self.assertIn('python -u packaging/fresh_telegram.py --report', trial)
        for forbidden in (': write', 'secrets.', 'upload-artifact', 'git push', 'cat '):
            self.assertNotIn(forbidden, trial)
