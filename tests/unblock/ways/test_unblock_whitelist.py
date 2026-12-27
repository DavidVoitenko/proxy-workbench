import asyncio
from contextlib import closing, suppress
from dataclasses import replace
import http.client
import ipaddress
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import socketserver
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.servers import server
from proxy_workbench.unblock.ways import whitelist, whitelist_relay
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.ways.whitelist import Lists, Probe, Scan, Source


REAL_SLEEP = asyncio.sleep
LISTED, FOREIGN = '87.228.101.7', '45.76.10.20'
VLESS = {'type': 'vless', 'server': FOREIGN, 'port': 443, 'uuid': 'secret-uuid', 'tls': True, 'udp': True,
         'servername': 'vk.com', 'reality-opts': {'public-key': 'secret-key', 'short-id': '01'}}


def node(name='node', **changes):
    options = dict(VLESS, **{key.replace('_', '-'): value for key, value in changes.items()})
    return Node.build(options, name)


def small_lists():
    row = dict(kind='subnets', operators=())
    return Lists([
        Source('sim', evidence='sim', date='2026-07-10', entries=('45.1.0.0/24',), **row),
        Source('live', evidence='community', date='2026-12-22', entries=('45.1.0.0/16', '45.2.0.0/24'),
               update='https://lists.test/open', **row),
        Source('gone', 'withdrawn', 'community', '2026-12-21', ('45.2.0.0/24', '45.3.0.0/24')),
        Source('names', 'names', 'official', '2026-12-16', ('bank.ru', 'shop.com'),
               update='https://lists.test/names', format='sing-box'),
        Source('tried', 'names', 'sim', '2026-11-27', ('www.bank.ru',)),
    ])


def scan(kind='sni', passed=(), failed=(), controls=(False, False), address=None, outcome='tls_silent', **changes):
    rows = [(item, 'passed') for item in passed] + [(item, outcome) for item in failed]
    probes = tuple(Probe(item, address or item, None, code, 1) for item, code in rows)
    control = tuple(Probe('c', 'c', 'c', 'passed' if ok else 'no_tcp', 1) for ok in controls)
    return Scan(kind, 443, probes, control, changes.pop('finished', 1000), address=address, **changes)


class Case(unittest.IsolatedAsyncioTestCase):
    def fails(self, code, call, *args, **kwargs):
        with self.assertRaises(UnblockError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    async def afails(self, code, awaitable):
        with self.assertRaises(UnblockError) as caught:
            await awaitable
        self.assertEqual(caught.exception.code, code)


class Bundled(Case):
    def test_every_list_is_dated_licensed_and_already_in_its_final_form(self):
        data = whitelist._data()
        self.assertEqual(data['schema'], 1)
        self.assertEqual(len({row['id'] for row in data['sources']}), len(data['sources']))
        for row, source in zip(data['sources'], Lists().sources, strict=True):
            with self.subTest(row['id']):
                self.assertIn(row['license'], ('MIT', 'BSD-3-Clause'))
                self.assertTrue(row['copyright'].startswith('(c) '))
                self.assertLessEqual(whitelist._day(row['date']), data['date'])
                self.assertIn(row['evidence'], whitelist.EVIDENCE)
                self.assertTrue(row['origin'].startswith('https://github.com/'))
                self.assertTrue(row['update'] is None
                                or row['update'].startswith('https://raw.githubusercontent.com/'))
                self.assertEqual(whitelist._entries(source.kind, source.entries), source.entries)

    def test_published_phone_measurements_are_reproduced(self):
        """The pilot of 3 June 2026: one AS passes with one block and fails with another."""
        lists = Lists()
        code = {address: whitelist.address_evidence(address, lists).code for address in (
            '178.248.238.9', '81.161.98.9', '81.200.148.9', '185.211.170.9', '46.8.209.9', '1.1.1.1')}
        self.assertEqual(list(code.values()), ['listed_sim', 'withdrawn', 'listed_sim', 'withdrawn', 'listed_sim',
                                               'unlisted'])

    def test_the_modems_of_december_agree_with_the_lists(self):
        """10 December 2026, 35 modems: services of a cloud pass, servers rented in the same cloud do not."""
        lists = Lists()
        code = {address: whitelist.address_evidence(address, lists).code for address in (
            '213.180.193.243', '185.73.194.82', '51.250.33.153', '84.201.160.9', '84.201.181.9', '1.1.1.1')}
        self.assertEqual(list(code.values()), ['listed_sim', 'listed_sim', 'withdrawn', 'withdrawn', 'withdrawn',
                                               'unlisted'])
        servers = whitelist.advise_hosting(lists, kind='server')
        self.assertEqual([(item.id, item.public()['closed']) for item in servers if item.measured],
                         [('yandex-cloud', True)])
        self.assertEqual(servers[-1].id, 'yandex-cloud', 'the last one to pay for')

    def test_a_published_list_covering_most_of_the_country_is_not_bundled(self):
        blocks = sum(ipaddress.ip_network(entry).num_addresses for source in Lists().sources
                     if source.kind == 'subnets' for entry in source.entries)
        self.assertLess(blocks, 3_000_000)          # the popular list claims 36 million addresses

    def test_candidates_put_tested_names_of_different_sites_first(self):
        lists = Lists()
        names = lists.candidates(50)
        self.assertEqual(len({name.split('.', 1)[-1] if name.count('.') > 1 else name for name in names}), 50)
        self.assertIn('max.ru', names)
        self.assertTrue(all(whitelist.name_evidence(name, lists).code == 'listed_sim' for name in names[:20]))


class Entries(Case):
    def test_own_entries_replace_the_previous_ones_and_are_validated(self):
        text = '45.9.0.0/24, *.mine.ru # note\ndomain:other.ru:443\n2a00:1450::/32'
        lists = small_lists().with_user(['old.ru'])
        lists = lists.with_user(**whitelist.split_entries(text))
        self.assertEqual(lists.source('user-names').entries, ('mine.ru', 'other.ru'))
        self.assertEqual(lists.source('user-subnets').entries, ('45.9.0.0/24', '2a00:1450::/32'))
        self.assertEqual(whitelist.address_evidence('45.9.0.1', lists).code, 'listed_user')
        self.assertEqual(whitelist.name_evidence('a.mine.ru', lists).code, 'listed_user')
        self.assertEqual(whitelist.name_evidence('old.ru', lists).code, 'unlisted')
        for bad in ('10.0.0.0/8', '0.0.0.0/0', '127.0.0.1', '224.0.0.0/24', 'nonsense'):
            self.fails('invalid_range', lists.with_user, subnets=[bad])
            self.fails('invalid_name', lists.with_user, **whitelist.split_entries(bad))
        with mock.patch.object(whitelist, 'MAX_USER_ENTRIES', 1):
            self.fails('too_many_entries', lists.with_user, ['a.ru', 'b.ru'])

    def test_lookup_reports_every_source_and_the_widest_match_last(self):
        found, closed = small_lists().find_address(ipaddress.ip_address('45.1.0.7'))
        self.assertEqual([(item.source, item.entry, item.exact) for item in found],
                         [('sim', '45.1.0.0/24', False), ('live', '45.1.0.0/16', False)])
        self.assertEqual(closed, ())
        self.assertEqual(small_lists().find_address(ipaddress.ip_address('2a00::1')), ((), ()))

    async def test_refresh_keeps_the_old_copy_when_a_download_is_wrong(self):
        good = {'https://lists.test/open': b'45.1.0.0/16\n45.1.0.0/24 # inside\n45.8.0.0/24\n',
                'https://lists.test/names': json.dumps({'rules': [{'domain_suffix': ['bank.ru', 'new.ru']}]})}
        asked = []
        async def fetch(url):
            asked.append(url)
            return good[url]
        result = await small_lists().refresh(fetch, today='2026-12-23')
        self.assertEqual((result.changed, result.failed, asked), (('live', 'names'), (), list(good)))
        live = result.lists.source('live')
        self.assertEqual((live.entries, live.date, live.checked),
                         (('45.1.0.0/16', '45.8.0.0/24'), '2026-12-23', '2026-12-23'))
        again = await result.lists.refresh(fetch, today='2026-12-24')
        self.assertEqual((again.changed, again.lists.source('live').date, again.lists.source('live').checked),
                         ((), '2026-12-23', '2026-12-24'))
        big = small_lists()
        big.sources = tuple(replace(s, entries=tuple(f'45.{n}.0.0/24' for n in range(1, 9)))
                            if s.id == 'live' else s for s in big.sources)
        for body, code in ((b'<html>Access is limited</html>', 'list_invalid'), (b'', 'list_invalid'),
                           (b'10.0.0.0/8 45.1.0.0/24', 'list_invalid'), (b'45.1.0.0/24', 'list_shrunk'),
                           (b'0' * (whitelist.MAX_LIST_BYTES + 1), 'list_invalid'),
                           (OSError('secret path'), 'list_unavailable'), (UnblockError('offline'), 'offline')):
            broken = mock.AsyncMock(side_effect=[body, good['https://lists.test/names']])
            result = await big.refresh(broken, today='2026-12-23')
            self.assertEqual((result.failed, result.changed), ((('live', code),), ('names',)))
            self.assertEqual(result.lists.source('live'), big.source('live'))
        with self.assertRaises(asyncio.CancelledError):
            await big.refresh(mock.AsyncMock(side_effect=asyncio.CancelledError))

    async def test_refresh_reads_every_shape_of_a_rule_set_and_survives_a_hostile_one(self):
        for body, names, failed in (
                ('{"rules":[{"domain":"one.ru"},{"domain_suffix":["two.ru"]}]}', ('one.ru', 'two.ru'), ()),
                ('[' * 200_000, ('bank.ru', 'shop.com'), (('names', 'list_invalid'),)),
                ('{"rules":["bank.ru"]}', ('bank.ru', 'shop.com'), (('names', 'list_invalid'),))):
            fetch = mock.AsyncMock(side_effect=[b'45.1.0.0/16 45.2.0.0/24', body])
            result = await small_lists().refresh(fetch, today='2026-12-23')
            self.assertEqual((result.lists.source('names').entries, result.failed), (names, failed))

    async def test_saved_copies_survive_a_restart_but_not_a_newer_release(self):
        source = next(item for item in Lists().sources if item.id == 'community-daily')
        body = ' '.join(source.entries[1:])
        async def fetch(url):
            if url == source.update:
                return body
            raise OSError
        lists = (await Lists().refresh(fetch, today='2099-01-01')).lists.with_user(['mine.ru'], ['45.9.0.0/24'])
        saved = json.loads(json.dumps(lists.to_dict()))
        self.assertEqual([row['id'] for row in saved['sources']], ['community-daily'])
        restored = Lists.from_dict(saved)
        self.assertEqual(restored.sources, lists.sources)
        saved['sources'][0]['date'] = '2026-01-01'
        self.assertEqual(Lists.from_dict(saved).source('community-daily'), source)
        for change in ({'schema': 2}, {'user': {}}, {'sources': [{'id': 'community-daily', 'date': 'x'}]}):
            self.fails('invalid_lists', Lists.from_dict, dict(saved, **change))


class Handshake(Case):
    """The real probe against loopback servers. Each filter behaviour has its own outcome."""

    async def outcome(self, serve, name='vk.com', timeout=5):
        listener = await asyncio.start_server(serve, '127.0.0.1', 0)
        async with listener:
            return await whitelist.handshake('127.0.0.1', listener.sockets[0].getsockname()[1], name, timeout)

    async def test_outcomes(self):
        alert, half = b'\x15\x03\x03\x00\x02\x02\x70', b'\x16\x03\x03\x00\x40\x02'    # unrecognized_name
        for data, end, expected in ((alert, 'close', 'passed'), (b'', 'hold', 'tls_silent'),
                                    (b'', 'close', 'tls_reset'), (b'', 'reset', 'tls_reset'),
                                    (b'HTTP/1.1 302 Found\r\n\r\n', 'close', 'not_tls'),
                                    (half, 'close', 'tls_partial'), (half, 'hold', 'tls_partial')):
            async def serve(reader, writer):
                await reader.read(4096)
                writer.write(data)
                if end == 'hold':
                    await reader.read()             # until the client gives up
                elif end == 'reset':
                    writer.get_extra_info('socket').setsockopt(
                        socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('hh' if os.name == 'nt' else 'ii', 1, 0))
                    writer.transport.abort()
                writer.close()
            with self.subTest(expected, data=data, end=end):
                self.assertEqual(await self.outcome(serve, timeout=0.15 if end == 'hold' else 5), expected)
        with socket.socket() as closed:
            closed.bind(('127.0.0.1', 0))
            self.assertIn(await whitelist.handshake('127.0.0.1', closed.getsockname()[1], 'vk.com', 5),
                          ('refused', 'no_tcp'))

    async def test_a_real_server_sees_the_requested_name(self):
        seen = []
        with tempfile.TemporaryDirectory() as folder:
            context = cover_context(Path(folder), seen)
        listener = await asyncio.start_server(lambda reader, writer: writer.close(), '127.0.0.1', 0, ssl=context)
        async with listener:
            port = listener.sockets[0].getsockname()[1]
            self.assertEqual(await whitelist.handshake('127.0.0.1', port, 'www.gosuslugi.ru', 10), 'passed')
            result = await whitelist.scan_sni(whitelist.handshake, '127.0.0.1', ['ok.ru'], port=port, control=(),
                                              timeout=10, rate=1000)
        self.assertEqual(seen, ['www.gosuslugi.ru', 'ok.ru'])
        self.assertEqual((result.passed, result.filtered), (('ok.ru',), None))

    async def test_cancelling_closes_the_socket(self):
        gone, opened = asyncio.Event(), asyncio.Event()
        async def serve(reader, writer):
            await reader.read(4096)
            opened.set()
            with suppress(OSError):
                await reader.read(1)
            writer.close()
            gone.set()
        listener = await asyncio.start_server(serve, '127.0.0.1', 0)
        async with listener:
            port = listener.sockets[0].getsockname()[1]
            task = asyncio.create_task(whitelist.scan_sni(whitelist.handshake, '127.0.0.1', ['vk.com'], port=port,
                                                          control=(), timeout=30))
            await asyncio.wait_for(opened.wait(), 10)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            await asyncio.wait_for(gone.wait(), 10)


class Scans(Case):
    def connect(self, answer):
        self.calls = []
        async def probe(address, port, name, timeout):
            self.calls.append((address, port, name, timeout))
            await asyncio.sleep(0)
            return answer(address, name)
        return probe

    async def test_names_are_compared_with_controls_and_failures_get_a_patient_repeat(self):
        lost = {'mail.ru'}
        def answer(address, name):
            if name in lost:
                lost.discard(name)
                return 'tls_silent'
            return 'passed' if name in ('vk.com', 'mail.ru') else 'tls_reset'
        progress = []
        result = await whitelist.scan_sni(
            self.connect(answer), LISTED, ['VK.com', 'vk.com', 'mail.ru', 'other.ru'], rate=1000, timeout=2,
            network='sim', on_progress=lambda done, total, probe: progress.append((done, total, probe.target)))
        self.assertEqual((result.passed, result.silent), (('vk.com', 'mail.ru'), ('other.ru',)))
        self.assertIs(result.filtered, True)
        self.assertEqual({probe.target: probe.tries for probe in result.probes},
                         {'vk.com': 1, 'mail.ru': 2, 'other.ru': 2})
        self.assertEqual({call[3] for call in self.calls if call[2] == 'mail.ru'}, {2, 4})
        self.assertEqual([row[:2] for row in progress], [(n, 5) for n in range(1, 6)])
        self.assertTrue(result.current('sim', now=result.finished + 60))
        self.assertFalse(result.current('wifi', now=result.finished + 60))
        self.assertFalse(result.current('sim', now=result.finished + 7200))
        self.assertNotIn('probes', result.public())
        # Controls that were lost before their name was sent prove nothing about names.
        result = await whitelist.scan_sni(self.connect(lambda _, name: 'passed' if name == 'vk.com' else 'no_tcp'),
                                          LISTED, ['vk.com'], rate=1000)
        self.assertEqual((result.passed, result.filtered), (('vk.com',), None))
        # An answer to a name on no list means that names are not judged here.
        result = await whitelist.scan_sni(self.connect(lambda address, name: 'passed'), LISTED, ['vk.com'], rate=1000)
        self.assertIs(result.filtered, False)

    async def test_a_closed_address_and_enough_names_stop_early(self):
        names = [f'n{n}.ru' for n in range(50)]
        result = await whitelist.scan_sni(self.connect(lambda *_: 'no_tcp'), FOREIGN, names, rate=1000)
        self.assertEqual((result.stopped, result.passed, result.filtered), ('address_closed', (), None))
        self.assertLessEqual(len(self.calls), 5)
        self.assertGreaterEqual(len(result.untried), 47)
        result = await whitelist.scan_sni(self.connect(lambda *_: 'passed'), LISTED, names, want=2, parallel=1,
                                          rate=1000)
        self.assertEqual((result.stopped, result.passed), ('enough', ('n0.ru', 'n1.ru')))

    async def test_budget_counts_repeats_and_never_exceeds_a_thousand(self):
        names = [f'n{n}.ru' for n in range(700)]
        with mock.patch.object(asyncio, 'sleep', new=lambda delay: REAL_SLEEP(0)):
            result = await whitelist.scan_sni(self.connect(lambda *_: 'tls_silent'), LISTED, names, rate=1000)
            self.assertEqual((len(self.calls), result.stopped), (1000, None))
            result = await whitelist.scan_sni(self.connect(lambda *_: 'passed'), LISTED, names, limit=10, rate=1000)
        self.assertEqual((len(self.calls), result.stopped, len(result.untried)), (10, 'limit', 692))
        for option in (dict(limit=1001), dict(rate=0), dict(parallel=99), dict(timeout=True)):
            await self.afails('invalid_scan_option', whitelist.scan_sni(None, LISTED, names, **option))
        await self.afails('address_required', whitelist.scan_sni(None, 'my.server.ru', names))
        await self.afails('no_names', whitelist.scan_sni(None, LISTED, []))
        await self.afails('invalid_probe', whitelist.scan_sni(self.connect(lambda *_: True), LISTED, names))

    async def test_pace_and_parallelism(self):
        from tests.network.test_pace import Clock
        clock = Clock()
        starts, active, most = [], 0, 0

        async def probe(address, port, name, timeout):
            nonlocal active, most
            starts.append(clock())
            active += 1
            most = max(most, active)
            await clock.sleep(0.03)
            active -= 1
            return 'passed'

        # Python 3.14 gives no return_value to a wrapped function, so the virtual loop is named here.
        timer = mock.Mock(wraps=asyncio, sleep=clock.sleep,
                          get_running_loop=mock.Mock(return_value=mock.Mock(time=clock)))
        with mock.patch.object(whitelist, 'asyncio', timer):
            scan = whitelist.scan_sni(probe, LISTED, [f'n{n}.ru' for n in range(6)], control=(), rate=50, parallel=2)
            await clock.drive(asyncio.create_task(scan))
        self.assertEqual(most, 2)
        self.assertEqual(len(starts), 6)
        self.assertGreaterEqual(starts[-1] - starts[0], 5 / 50 * 0.95)

    async def test_an_error_in_a_probe_stops_the_others(self):
        cancelled = []
        async def probe(address, port, name, timeout):
            if name == 'a.ru':
                raise ZeroDivisionError
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                cancelled.append(name)
                raise
        with self.assertRaises(ZeroDivisionError):
            await whitelist.scan_sni(probe, LISTED, ['b.ru', 'a.ru'], control=(), rate=1000)
        self.assertEqual(cancelled, ['b.ru'])

    async def test_subnets_need_one_answer_and_controls_tell_whether_limits_are_on(self):
        ranges = ['45.1.0.0/24', '45.2.0.0/24', '45.3.0.5']
        def answer(address, name):
            return 'passed' if address.startswith('45.1.') or address == '45.3.0.5' else 'no_tcp'
        result = await whitelist.scan_cidr(self.connect(answer), ranges, per_range=3, rate=1000, seed=1)
        self.assertEqual((result.passed, result.silent), (('45.1.0.0/24', '45.3.0.5/32'), ('45.2.0.0/24',)))
        self.assertIs(result.filtered, True)
        tried = [call[0] for call in self.calls]
        controls = [address for address, _ in whitelist.CONTROL_ADDRESSES]
        self.assertCountEqual(tried[:4], controls)     # Several at once, so their order may change on a busy computer.
        self.assertEqual([sum(a.startswith(p) for a in tried) for p in ('45.1.', '45.2.', '45.3.')], [1, 3, 1])
        self.assertEqual(len(set(tried)), len(tried))
        self.assertGreater(len({call[2] for call in self.calls[4:]}), 1)
        # Closed resolvers alone are not an approved list: some countries block them everywhere.
        for opened, filtered in ((controls[:1], True), (controls[1::2], None), (controls[:3], False)):
            result = await whitelist.scan_cidr(self.connect(
                lambda address, _, opened=opened: 'passed' if address in ('45.3.0.5', *opened) else 'no_tcp'),
                ranges, rate=1000)
            self.assertEqual((result.passed, result.filtered), (('45.3.0.5/32',), filtered))
        result = await whitelist.scan_cidr(self.connect(lambda *_: 'passed'), ranges, rate=1000)
        self.assertIs(result.filtered, False)
        result = await whitelist.scan_cidr(self.connect(lambda *_: 'no_tcp'), ranges, rate=1000)
        self.assertIsNone(result.filtered)
        result = await whitelist.scan_cidr(self.connect(lambda *_: 'no_tcp'), ranges, limit=5, rate=1000)
        self.assertEqual((result.stopped, len(result.untried), len(self.calls)), ('limit', 2, 5))
        for bad in ('192.168.1.0/24', '127.0.0.1', '45.0.0.0/7'):
            await self.afails('invalid_range', whitelist.scan_cidr(None, [bad]))
        await self.afails('no_ranges', whitelist.scan_cidr(None, []))

    def test_picked_addresses_are_hosts_inside_the_subnet(self):
        for text, count in (('45.1.0.0/22', 8), ('45.1.0.4/30', 2), ('2a00:1450::/32', 4)):
            network = ipaddress.ip_network(text)
            for seed in range(20):
                picked = whitelist._pick(network, count, whitelist.random.Random(seed))
                chosen = [ipaddress.ip_address(address) for address in picked]
                self.assertEqual(len(chosen), count)
                self.assertTrue(all(address in network for address in chosen))
                if network.prefixlen <= 24 and network.version == 4:
                    self.assertFalse({int(address) & 255 for address in chosen} & {0, 255})


class Decisions(Case):
    def test_a_test_here_outweighs_every_list(self):
        lists, address = small_lists(), whitelist.address_evidence
        self.assertEqual([address(a, lists).code for a in ('45.1.0.1', '45.1.9.1', '45.2.0.1', '45.4.0.1')],
                         ['listed_sim', 'listed_community', 'withdrawn', 'unlisted'])
        here = address('45.2.0.1', lists, scan(passed=['vk.com'], address='45.2.0.1'))
        self.assertEqual((here.code, here.at, here.tried_here), ('passed_here', 1000, True))
        self.assertEqual(address('45.1.0.1', lists, scan(failed=['vk.com'], address='45.1.0.1',
                                                       outcome='no_tcp')).code, 'no_answer_here')
        # A silent greeting blames the name. The address keeps what the lists say.
        silent = address('45.1.0.1', lists, scan(failed=['vk.com'], address='45.1.0.1'))
        self.assertEqual((silent.code, silent.tried_here), ('listed_sim', False))
        # An answer while everything is open does not prove a place on the approved list.
        free = scan('cidr', passed=['45.4.0.1'], controls=(True, True, True))
        result = address('45.4.0.1', lists, free)
        self.assertEqual((result.code, result.open_network, result.tried_here), ('unlisted', True, True))
        self.assertEqual(address('45.4.0.1', lists, [free, scan('cidr', ['45.4.0.9'])]).code, 'unlisted')
        self.fails('address_required', address, 'my.server.ru', lists)

    def test_the_newest_scan_decides_and_an_open_network_never_hides_a_proof(self):
        lists, there = small_lists(), '45.4.0.1'
        def code(*scans):
            result = whitelist.address_evidence(there, lists, scans)
            return result.code, result.at, result.open_network
        passed = scan(passed=['vk.com'], address=there, finished=1000)
        failed = scan(failed=['vk.com'], address=there, outcome='no_tcp', finished=2000)
        self.assertEqual(code(passed, failed), ('no_answer_here', 2000, False))
        self.assertEqual(code(failed, replace(passed, finished=3000)), ('passed_here', 3000, False))
        free = scan('cidr', passed=[there], controls=(True, True, True), finished=4000)
        self.assertEqual(code(passed, free), ('passed_here', 1000, False))
        def name(*scans):
            result = whitelist.name_evidence('vk.com', lists, scans, there)
            return result.code, result.at
        silent = scan(failed=['vk.com'], address=there, finished=2000)
        self.assertEqual((name(passed, silent), name(silent, passed)), (('no_answer_here', 2000),) * 2)
        self.assertEqual(name(silent, replace(passed, finished=3000)), ('passed_here', 3000))

    def test_a_later_phone_test_or_own_entry_outweighs_an_older_removal(self):
        lists = small_lists()
        newer = replace(lists.source('sim'), entries=('45.3.0.0/24',), date='2026-12-22')
        code = whitelist.address_evidence
        older = replace(newer, date='2026-12-20')
        self.assertEqual(code('45.3.0.1', Lists([*lists.sources, older])).code, 'withdrawn')
        self.assertEqual(code('45.3.0.1', Lists([*lists.sources, newer])).code, 'listed_sim')
        self.assertEqual(code('45.3.0.1', lists.with_user(subnets=['45.3.0.0/24'])).code, 'listed_user')

    def test_a_phone_test_of_one_name_does_not_cover_its_subdomains(self):
        lists, name = small_lists(), whitelist.name_evidence
        self.assertEqual([name(n, lists).code for n in ('www.bank.ru', 'a.www.bank.ru', 'a.shop.com', 'abank.ru')],
                         ['listed_sim', 'listed_official', 'listed_official', 'unlisted'])
        result = scan(passed=['shop.com'], failed=['www.bank.ru'], address=LISTED)
        self.assertEqual([name(n, lists, result, LISTED).code for n in ('shop.com', 'www.bank.ru')],
                         ['passed_here', 'no_answer_here'])
        self.assertEqual(name('shop.com', lists, result, FOREIGN).code, 'listed_official')
        self.assertEqual(name('shop.com', lists, scan(failed=['shop.com'], address=LISTED, outcome='no_tcp'),
                              LISTED).code, 'listed_official')

    def test_rank_puts_address_before_name_before_port_and_protocol(self):
        lists = small_lists()
        nodes = [node('foreign', servername='shop.com'),
                 node('other name', server='45.1.0.2', servername='my.example.net'),
                 node('port', server='45.1.0.2', port=8443, servername='shop.com'),
                 node('good', server='45.1.0.2', servername='shop.com'),
                 Node.build({'type': 'hysteria2', 'server': '45.1.0.2', 'port': 443, 'password': 'p',
                             'sni': 'shop.com'}, 'udp'),
                 node('community', server='45.1.9.2', servername='shop.com'),
                 node('gone', server='45.2.0.2', servername='shop.com'),
                 node('dead', server='45.1.0.3', servername='shop.com'),
                 node('proved', server='45.4.0.9', servername='shop.com'),
                 node('host', server='my.server.ru', servername='shop.com'),
                 node('bridge', server='127.0.0.1', port=9000, servername='shop.com')]
        scans = [scan(passed=['shop.com'], address='45.4.0.9'), scan(failed=['shop.com'], address='45.1.0.3',
                                                                    outcome='no_tcp')]
        ranked = whitelist.rank(nodes, lists, scans)
        self.assertEqual(' '.join(item.node.name for item in ranked),
                         'proved good udp port other name community bridge gone foreign host dead')
        self.assertEqual({item.node.name: item.address.code for item in ranked}['host'], 'unresolved')
        ranked = whitelist.rank(nodes, lists, addresses={'my.server.ru': ['45.4.0.1', '45.1.0.9']})
        self.assertEqual({item.node.name: item.address.code for item in ranked}['host'], 'listed_sim')
        self.assertNotIn('secret', json.dumps([item.public() for item in ranked]))

    def test_the_protocol_that_carries_a_node_is_the_one_the_core_uses(self):
        ss = {'type': 'ss', 'server': '45.1.0.2', 'port': 443, 'cipher': 'aes-128-gcm', 'password': 'p', 'udp': True}
        mieru = {'type': 'mieru', 'server': LISTED, 'port': 9, 'transport': 'TCP', 'udp': True}
        http3 = node('h3', server='45.1.0.2', reality_opts=None, network='xhttp', alpn=['h3'])
        for item, expected in ((node(), ('tcp',)), (http3, ('udp',)), (http3.replace(alpn=['h2']), ('tcp',)),
                               (Node.build(ss), ('tcp', 'udp')), (Node.build(dict(ss, udp=False)), ('tcp',)),
                               (Node.build(dict(ss, **{'udp-over-tcp': True})), ('tcp',)),
                               (Node.build(dict(ss, plugin='kcptun')), ('udp',)),
                               (Node.build(dict(ss, type='ssr', obfs='plain', protocol='origin')), ('tcp', 'udp')),
                               (Node.build(dict(mieru, transport='UDP')), ('udp',)), (Node.build(mieru), ('tcp',)),
                               (node(type='vmess', network='mkcp', reality_opts=None), ('udp',)),
                               (Node.build(dict(ss, plugin='obfs')), ('tcp', 'udp'))):
            self.assertEqual(whitelist.networks(item), expected, item.options)
        ranked = whitelist.rank([http3, http3.replace(name='h2', alpn=['h2'])], small_lists())
        self.assertEqual([item.node.name for item in ranked], ['h2', 'h3'])

    def test_a_name_is_chosen_only_from_those_the_server_accepts(self):
        choose, mine = whitelist.choose_sni, node(server=LISTED, servername='old.example.net')
        result = scan(passed=['ok.ru', 'vk.com'], address=LISTED)
        chosen = choose(mine, result, ['mail.ru', 'vk.com', 'ok.ru'])
        self.assertEqual((chosen.sni, chosen.options['reality-opts'], chosen.server),
                         ('vk.com', mine.options['reality-opts'], LISTED))
        self.assertIs(choose(mine, ['old.example.net', 'vk.com'], ['vk.com']), mine)
        self.assertEqual(self.fails('name_not_on_server', choose, mine, result).detail, 'ok.ru')
        self.fails('no_name_passed', choose, mine, scan(failed=['vk.com'], address=LISTED), ['vk.com'])
        self.fails('scan_of_another_server', choose, mine, scan(passed=['vk.com'], address=FOREIGN), ['vk.com'])
        self.fails('reality_required', choose, mine.replace(reality_opts=None), result)
        # A current name that no list could hold does not hide the others.
        self.assertEqual(choose(mine.replace(servername='myserver'), result, ['ok.ru']).sni, 'ok.ru')
        trojan = Node.build({'type': 'trojan', 'server': LISTED, 'port': 443, 'password': 'p', 'sni': 'a.net',
                             'reality-opts': {'public-key': 'k'}})
        self.assertEqual(choose(trojan, ['vk.com'], ['vk.com']).options['sni'], 'vk.com')

    def test_hosting_counts_blocks_and_never_calls_a_provider_open(self):
        lists = Lists()
        providers = {item.id: item for item in whitelist.advise_hosting(lists)}
        timeweb, yandex = providers['timeweb'], providers['yandex-cloud']
        self.assertIn('81.200.148.0/24', timeweb.examples)
        self.assertLess(sum(timeweb.listed.values()), timeweb.blocks)
        self.assertGreater(yandex.withdrawn, sum(yandex.listed.values()))
        self.assertIn('check_the_issued_address', timeweb.public()['notes'])
        half = Lists([replace(lists.sources[0], entries=('81.200.148.0/22',)),
                      replace(lists.source('community-removed'), entries=('81.200.149.0/24',))])
        only, = whitelist.advise_hosting(half)
        self.assertEqual((only.id, only.listed, only.withdrawn), ('timeweb', {'sim': 3}, 1))
        self.assertEqual((timeweb.date, timeweb.lists_date), ('2026-11-01', lists.date))
        for item in providers.values():
            for block in item.examples:
                evidence = whitelist.address_evidence
                self.assertTrue(any(evidence(address, lists).listed
                                    for address in ipaddress.ip_network(block)), (item.id, block))
        self.assertEqual({item.kind for item in whitelist.advise_hosting(lists, kind='server')}, {'server'})
        first = whitelist.advise_hosting(lists, scan('cidr', ['94.131.121.0/24'], controls=(False,)))[0]
        self.assertEqual((first.id, first.passed_here), ('ufo', ('94.131.121.0/24',)))
        # One answer inside a wide range speaks for one block of one provider.
        wide = scan('cidr', ['94.0.0.0/8'], controls=(False,))
        wide = replace(wide, probes=(replace(wide.probes[0], address='94.131.121.9'),))
        self.assertEqual({item.id: item.passed_here for item in whitelist.advise_hosting(lists, wide)
                          if item.passed_here}, {'ufo': ('94.131.121.0/24',)})
        first = whitelist.advise_hosting(lists, scan('cidr', ['94.131.121.0/24'], controls=(True,)))[0]
        self.assertEqual(first.passed_here, ())
        every, some = whitelist.dense_ranges(), whitelist.dense_ranges('vk-cloud')
        self.assertTrue(some and set(some) < set(every))
        self.fails('unknown_provider', whitelist.dense_ranges, 'nobody')

    def test_direct_domains_fit_the_profile(self):
        lists = small_lists()
        zones = whitelist.direct_domains(lists)
        self.assertLessEqual({'ru', 'xn--p1ai', 'shop.com'}, set(zones))
        self.assertFalse([name for name in zones if name.endswith('.ru')])
        listed = whitelist.direct_domains(lists, country=False)
        self.assertIn('bank.ru', listed)
        self.assertNotIn('ru', listed)
        self.assertNotIn('www.bank.ru', listed)
        self.assertIn('vtb.ru', listed)                 # a bank, on no list here
        # Outside the tunnel these would show the person's own address, as if the tunnel did not work.
        echo = {'ifconfig.me', 'ipify.org', 'checkip.amazonaws.com'}
        self.assertTrue(all(Lists().find_name(name) for name in echo))
        self.assertFalse(echo & set(whitelist.direct_domains()))
        self.assertIn('ifconfig.me', whitelist.direct_domains(lists.with_user(['ifconfig.me'])))
        config = profile.build([node()], profile.Options(mode='except', direct_domains=zones), mixed_port=1080)
        self.assertIn('+.ru', config['rule-providers']['direct-domains']['payload'])
        self.assertIn('RULE-SET,direct-domains,DIRECT', config['rules'])
        self.assertFalse([rule for rule in config['rules'] if rule.startswith('MATCH,DIRECT')])


class Relay(Case):
    def plan(self, mode='reality', exit_node=None, **options):
        if mode == 'reality':
            options.setdefault('sni', 'max.ru')
        return whitelist_relay.relay_plan(LISTED, exit_node or node('exit'), mode, **options)

    def config(self, plan):
        return json.loads({item.name: item.data for item in whitelist_relay.render(plan)}['config.yaml'])

    def test_reality_entry_is_a_door_to_the_exit_only(self):
        plan = self.plan(users=2)
        config = self.config(plan)
        listener, = config['listeners']
        self.assertEqual((listener['type'], listener['port'], len(listener['users'])), ('vless', 443, 2))
        self.assertEqual(listener['reality-config']['server-names'], ['max.ru'])
        self.assertEqual(config['rules'], [
            f'AND,((NETWORK,TCP),(IP-CIDR,{FOREIGN}/32,no-resolve),(DST-PORT,443)),DIRECT', 'MATCH,REJECT'])
        self.assertNotIn('secret-uuid', json.dumps(config))         # the entry never learns the exit's account
        first, _, last = whitelist_relay.client_nodes(plan)
        self.assertEqual((first.server, first.sni, last), (LISTED, 'max.ru', plan.exit))
        built = profile.build([first, last], profile.Options(chain=whitelist_relay.chain(plan)), mixed_port=1080)
        proxies = {item['server']: item for item in built['proxies'] if 'server' in item}
        self.assertEqual(proxies[FOREIGN]['dialer-proxy'], proxies[LISTED]['name'])
        self.assertNotIn('dialer-proxy', proxies[LISTED])

    def test_rules_follow_the_exit_protocol_and_address(self):
        self.assertEqual(self.config(self.plan(exit_node=node(server='exit.example.net')))['rules'][0],
                         'AND,((NETWORK,TCP),(DOMAIN,exit.example.net),(DST-PORT,443)),DIRECT')
        udp = Node.build({'type': 'hysteria2', 'server': FOREIGN, 'port': 8443, 'password': 'p',
                          'ports': '20000-30000', 'hop-interval': 30, 'sni': 'a.net'}, 'hy')
        plan = self.plan(exit_node=udp)
        self.assertEqual(self.config(plan)['rules'], [
            f'AND,((NETWORK,UDP),(IP-CIDR,{FOREIGN}/32,no-resolve),(DST-PORT,8443)),DIRECT', 'MATCH,REJECT'])
        self.assertNotIn('ports', plan.exit.options)
        # The core always asks the entry for UDP by address, so a rule by name would never match.
        named = udp.replace(server='exit.example.net')
        self.fails('address_required', self.plan, exit_node=named)
        self.assertEqual(self.config(self.plan('mihomo', named))['tunnels'][0]['target'], 'exit.example.net:8443')
        self.assertEqual(plan.open_ports, (('tcp', 443),))
        both = Node.build({'type': 'ss', 'server': '2a00:1450::9', 'port': 8388, 'cipher': 'aes-128-gcm',
                           'password': 'p', 'udp': True})
        self.assertEqual(self.config(self.plan(exit_node=both))['rules'][1],
                         'AND,((NETWORK,UDP),(IP-CIDR6,2a00:1450::9/128,no-resolve),(DST-PORT,8388)),DIRECT')

    def test_udp_of_the_entry_is_held_to_the_exit_by_the_firewall(self):
        """The core checks its rules once per UDP session, so nftables checks the other packets."""
        files = {item.name: item for item in whitelist_relay.render(self.plan())}
        self.assertNotIn('limits.nft', files)
        self.assertNotIn(b'nft', files['proxy-workbench-relay.service'].data.replace(b'nftables.service', b''))
        for server, family in ((FOREIGN, 'ip'), ('2a00:1450::9', 'ip6')):
            udp = Node.build({'type': 'hysteria2', 'server': server, 'port': 8443, 'password': 'p'})
            plan = self.plan(exit_node=udp)
            files = {item.name: item.data.decode() for item in whitelist_relay.render(plan)}
            self.assertEqual([line.strip() for line in files['limits.nft'].splitlines()[4:8]], [
                'type filter hook output priority -10; policy accept;', 'udp dport 53 accept',
                f'{family} daddr {server} udp dport 8443 accept', 'meta skuid "pwb-relay" meta l4proto udp drop'])
            unit = files['proxy-workbench-relay.service']
            self.assertLess(unit.index(f'ExecStartPre=+/usr/sbin/nft -f {whitelist_relay.LIMITS}\n'),
                            unit.index('\nExecStart='))
            self.assertIn('ExecStopPost=-+/usr/sbin/nft delete table inet proxy_workbench_relay\n', unit)
            steps = whitelist_relay.commands(plan)
            self.assertIn(('nft', '--check', '--file', whitelist_relay.LIMITS), [step.argv for step in steps])
            self.assertIn('nftables', next(step.argv for step in steps if step.argv[:2] == ('apt-get', 'install')))
        self.assertNotIn('%', files['proxy-workbench-relay.service'])
        self.assertNotIn('limits.nft', [item.name for item in whitelist_relay.render(self.plan('mihomo', udp))])

    def test_an_exit_with_its_own_dial_address_or_a_second_endpoint(self):
        tuic = Node.build({'type': 'tuic', 'server': 'exit.example.net', 'port': 443, 'uuid': 'u', 'password': 'p',
                           'ip': FOREIGN})
        plan = self.plan('dnat', tuic)                  # the core dials `ip`, `server` is only the TLS name
        self.assertIn(f'udp dport 443 dnat to {FOREIGN}:443', whitelist_relay.render(plan)[0].data.decode())
        client, = whitelist_relay.client_nodes(plan)
        self.assertEqual((client.server, client.sni, client.options.get('ip')), (LISTED, 'exit.example.net', None))
        many = Node.build({'type': 'mieru', 'server': FOREIGN, 'port': 2000, 'port-range': '2000-2010',
                           'transport': 'TCP', 'username': 'u', 'password': 'p'})
        self.assertEqual(self.config(self.plan('mihomo', many))['tunnels'][0]['target'], f'{FOREIGN}:2000')
        self.assertNotIn('port-range', self.plan(exit_node=many).exit.options)
        realm = Node.build({'type': 'hysteria2', 'server': FOREIGN, 'port': 443, 'password': 'p',
                            'realm-opts': {'enable': True, 'server-url': 'https://realm.example'}})
        for mode in whitelist_relay.MODES:
            self.fails('exit_has_second_address', self.plan, mode, realm)
        self.fails('same_server', self.plan, 'dnat', tuic.replace(ip=LISTED))
        self.fails('public_address_required', self.plan, 'mihomo', tuic.replace(ip='10.0.0.5'))
        def split(**settings):
            return node(server='exit.example.net', network='xhttp', reality_opts=None,
                        xhttp_opts={'path': '/x', 'download-settings': settings})
        for settings in (dict(server='other.net'), dict(port=8443), dict(alpn=['h3'])):
            self.fails('exit_has_second_address', self.plan, 'mihomo', split(**settings))
        same = self.plan('mihomo', split(server='exit.example.net', port=443, path='/down'))
        client, = whitelist_relay.client_nodes(same)
        self.assertEqual(client.options['xhttp-opts'], {'path': '/x', 'download-settings': {'path': '/down'}})
        http3 = split().replace(alpn=['h3'], xhttp_opts={'path': '/x'})
        self.assertEqual(self.plan('mihomo', http3).open_ports, (('udp', 443),))

    def test_tunnel_copies_bytes_and_the_client_keeps_the_exit_identity(self):
        plan = self.plan('mihomo', node('exit', port=8443))
        self.assertEqual(self.config(plan)['tunnels'], [
            {'network': ['tcp'], 'address': '0.0.0.0:443', 'target': f'{FOREIGN}:8443', 'proxy': 'DIRECT'}])
        client, = whitelist_relay.client_nodes(plan)
        self.assertEqual((client.server, client.port, client.sni), (LISTED, 443, 'vk.com'))
        self.assertEqual(client.options['reality-opts'], plan.exit.options['reality-opts'])
        self.assertEqual(whitelist_relay.chain(plan), ())

    def test_names_taken_from_the_address_are_written_before_it_changes(self):
        def moved(**options):
            base = {'server': 'cdn.example.net', 'port': 443}
            return whitelist_relay.through(Node.build(dict(base, **options)), LISTED, 443).options
        ws = {'type': 'vless', 'uuid': 'u', 'tls': True, 'network': 'ws'}
        result = moved(**ws)
        self.assertEqual((result['servername'], result['ws-opts']['headers']),
                         ('cdn.example.net', {'Host': 'cdn.example.net'}))
        result = moved(**ws, **{'ws-opts': {'headers': {'host': 'front.net'}}})
        self.assertEqual((result['servername'], result['ws-opts']['headers']), ('front.net', {'host': 'front.net'}))
        result = moved(type='trojan', password='p', network='ws', sni='front.net')
        self.assertEqual((result['sni'], result['ws-opts']['headers']), ('front.net', {'Host': 'front.net'}))
        result = moved(type='vmess', uuid='u', network='http', **{'ip-version': 'ipv6'})
        self.assertEqual(result['http-opts']['headers'], {'Host': ['cdn.example.net']})
        self.assertNotIn('ip-version', result)
        self.assertNotIn('servername', result)
        self.assertEqual(moved(type='tuic', uuid='u', password='p')['sni'], 'cdn.example.net')
        for transport in ('grpc', 'xhttp'):             # the core puts `servername` into their requests
            result = moved(type='vless', uuid='u', network=transport)
            self.assertEqual((result['servername'], result['server']), ('cdn.example.net', LISTED))
        self.assertNotIn('servername', moved(type='vless', uuid='u'))
        old = dict(type='ssr', cipher='none', password='p', protocol='origin')
        self.assertEqual(moved(**old, obfs='http_simple')['obfs-param'], 'cdn.example.net')
        self.assertEqual(moved(**old, obfs='http_simple', **{'obfs-param': 'a.net'})['obfs-param'], 'a.net')
        self.assertNotIn('obfs-param', moved(**old, obfs='plain'))
        self.fails('exit_name_cannot_move', moved, type='socks5', tls=True)

    def test_nftables_rules_relay_one_port_and_replace_only_their_table(self):
        plan = self.plan('dnat', node('exit', port=8443), port=8080)
        rules, unit = whitelist_relay.render(plan)
        text, clamp = rules.data.decode(), 'tcp flags & (syn | rst) == syn tcp option maxseg size set rt mtu'
        self.assertTrue(text.startswith(f'table ip {whitelist_relay.TABLE}\ndelete table ip {whitelist_relay.TABLE}\n'))
        self.assertNotIn('flush ruleset', text)
        self.assertEqual([line.strip() for line in text.splitlines() if 'dnat' in line], [
            f'fib daddr type local tcp dport 8080 dnat to {FOREIGN}:8443',
            *(f'ct status dnat ip {side} {FOREIGN} {clamp}' for side in ('daddr', 'saddr')),
            f'ct status dnat ip daddr {FOREIGN} tcp dport 8443 masquerade'])
        self.assertEqual(text.count('{'), text.count('}'))
        self.assertIn(b'After=network-pre.target nftables.service', unit.data)
        udp = Node.build({'type': 'hysteria2', 'server': FOREIGN, 'port': 443, 'password': 'p'})
        text = whitelist_relay.render(self.plan('dnat', udp))[0].data.decode()
        self.assertIn('udp dport 443 dnat', text)
        self.assertNotIn('chain forward', text)

    def test_warnings_separate_lists_from_tests_in_this_network(self):
        self.assertEqual(self.plan().warnings, ('entry_not_tried_here', 'name_not_tried_here'))
        tested = scan(passed=['max.ru'], address=LISTED)
        plan = whitelist_relay.relay_plan(LISTED, node('exit'), scan=tested)
        self.assertEqual((plan.entry.cover, plan.warnings), ('max.ru', ()))
        failed = scan(failed=['max.ru'], address=LISTED, outcome='no_tcp')
        self.assertIn('entry_no_answer_here', self.plan(scan=failed).warnings)
        own = node('exit', servername='my.example.net')
        plan = whitelist_relay.relay_plan('45.77.1.2', own, 'mihomo', port=8443)
        self.assertEqual(plan.warnings, ('entry_not_listed', 'name_not_listed', 'port_not_443'))
        plain = Node.build({'type': 'socks5', 'server': FOREIGN, 'port': 1080})
        self.assertEqual(self.plan('dnat', plain).warnings[1:], ('no_tls_name', 'exit_not_encrypted'))
        # What the network sees may come from the address of the exit, and that one may be listed too.
        derived = self.plan('mihomo', node('exit', server='vk.com', servername=None, reality_opts=None))
        self.assertEqual((derived.warnings, derived.public()['name']),
                         (('entry_not_tried_here', 'name_not_tried_here'), 'vk.com'))
        self.assertIn('name_not_listed', self.plan('mihomo', node(servername='myserver')).warnings)
        readable, ss = dict(type='vless', server=FOREIGN, port=443, uuid='u'), dict(type='ss', password='p')
        for options, expected in ((readable, True), (dict(readable, encryption='none'), True),
                                  (dict(readable, encryption='mlkem768x25519plus.native.0rtt.key'), False),
                                  (dict(readable, tls=True), False),
                                  (dict(ss, server=FOREIGN, port=443, cipher='none'), True),
                                  (dict(ss, type='ssr', server=FOREIGN, port=443, cipher='none', obfs='plain',
                                        protocol='auth_chain_a'), False),
                                  (dict(ss, server=FOREIGN, port=443, cipher='aes-128-gcm'), False)):
            plan = self.plan(exit_node=Node.build(options))
            self.assertEqual('exit_not_encrypted' in plan.warnings, expected, options)
        udp = Node.build({'type': 'hysteria2', 'server': FOREIGN, 'port': 443, 'password': 'p', 'sni': 'vk.com'})
        self.assertIn('udp_often_closed', self.plan('mihomo', udp).warnings)
        self.assertNotIn('udp_often_closed', self.plan(exit_node=udp).warnings)

    def test_impossible_plans(self):
        plan = whitelist_relay.relay_plan
        self.fails('name_required', plan, LISTED, node())
        self.fails('name_required', plan, LISTED, node(), scan=scan(passed=['vk.com'], address=FOREIGN))
        self.fails('name_belongs_to_exit', plan, LISTED, node(), 'dnat', sni='vk.com')
        self.fails('invalid_mode', plan, LISTED, node(), 'magic')
        self.fails('same_server', plan, FOREIGN, node(), 'dnat')
        self.fails('dnat_needs_ipv4', plan, LISTED, node(server='exit.example.net'), 'dnat')
        self.fails('dnat_needs_ipv4', plan, LISTED, node(server='2a00:1450::9'), 'dnat')
        for address in ('127.0.0.1', '10.0.0.5', '169.254.169.254', 'localhost'):
            self.fails('public_address_required', plan, LISTED, node(server=address), 'mihomo')
        self.fails('exit_name_cannot_move', plan, LISTED,
                   Node.build({'type': 'socks5', 'server': FOREIGN, 'port': 443, 'tls': True}), 'mihomo')
        self.fails('invalid_architecture', whitelist_relay.render, self.plan(), 'mips')

    def test_commands_carry_no_secret_verify_before_start_and_undo_themselves(self):
        for mode in whitelist_relay.MODES:
            plan = self.plan(mode)
            steps = whitelist_relay.commands(plan, arch='arm64')
            with self.subTest(mode):
                self.assertTrue(all(type(word) is str for step in steps for word in step.argv))
                text = whitelist_relay.script(steps, *dict.fromkeys(step.phase for step in steps))
                secrets = ['secret-uuid', 'secret-key']
                if plan.entry:
                    secrets += [plan.entry.private_key, *(user.uuid for user in plan.entry.users)]
                for secret in secrets:
                    self.assertNotIn(secret, text + repr(plan) + json.dumps(plan.public()))
                    self.assertNotIn(secret, repr(whitelist_relay.render(plan)))
                phases = [step.phase for step in steps]
                self.assertLess(max(i for i, p in enumerate(phases) if p == 'check'), phases.index('start'))
                made = {step.argv[-1] for step in steps if step.argv[0] == 'install' and '-d' not in step.argv}
                removed = {path for step in steps if step.argv[:2] == ('rm', '-f') for path in step.argv[2:]}
                self.assertEqual(made, {item.path for item in whitelist_relay.render(plan)})
                self.assertLessEqual(made, removed)
                # The server may have had another mode before: undo its rules while systemd still knows how.
                self.assertLessEqual({whitelist_relay.RULES, whitelist_relay.LIMITS, whitelist_relay.CONFIG}, removed)
                start = [step.argv[1] for step in steps if step.phase == 'start']
                self.assertEqual(start, ['stop', 'daemon-reload', 'enable', 'restart'])
                self.assertTrue(all('proxy-workbench-relay' in path for path in removed))
                opened = [step.argv for step in steps if step.phase == 'ufw']
                self.assertEqual(len(opened), sum(step.phase == 'remove' and step.argv[0] == 'ufw' for step in steps))
                if mode != 'dnat':
                    program = whitelist_relay.core('arm64')
                    checksum = {item.name: item.data for item in whitelist_relay.render(plan, 'arm64')}['core.sha256']
                    self.assertEqual(checksum.decode(), f'{program.sha256}  {program.archive}\n')
                    self.assertLessEqual({program.path, program.archive}, removed)
                    order = [step.argv[0] for step in steps if step.phase == 'check']
                    self.assertLess(order.index('sha256sum'), order.index('gzip'))

    def test_saved_plan_is_restored_and_a_damaged_one_refused(self):
        for mode in whitelist_relay.MODES:
            plan = self.plan(mode)
            saved = json.loads(json.dumps(plan.to_dict()))
            self.assertEqual(whitelist_relay.RelayPlan.from_dict(saved), plan)
            for change in ({'schema': 2}, {'mode': 'x'}, {'port': 0}, {'exit': None}, {'address': '10.0.0.1'},
                           {'entry': None if plan.entry else {}, 'mode': 'reality'}):
                self.fails('invalid_plan', whitelist_relay.RelayPlan.from_dict, dict(saved, **change))
        # This exit takes its TLS name from the address that the relay changes.
        saved['exit']['options'] = {'type': 'socks5', 'server': FOREIGN, 'port': 443, 'tls': True}
        self.fails('invalid_plan', whitelist_relay.RelayPlan.from_dict, saved)


def cover_context(folder, seen=None):
    """A TLS 1.3 server that can also stand behind Reality."""
    certificate, key = server._certificate('cover.example', time.time())
    for name, text in (('c.pem', certificate), ('k.pem', key)):
        (folder / name).write_text(text)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / 'c.pem', folder / 'k.pem')
    context.set_alpn_protocols(['h2', 'http/1.1'])
    with suppress(ValueError):
        context.set_ecdh_curve('X25519')
    if seen is not None:
        context.sni_callback = lambda connection, name, _: seen.append(name)
    return context


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


CORE_DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


@unittest.skipUnless(CORE_DATA, 'needs a folder with the verified core')
class Live(unittest.TestCase):
    """The rendered files in the pinned core, on loopback only."""

    @classmethod
    def setUpClass(cls):
        cls.core = str(vpn_distribution.resolve_pinned(Path(CORE_DATA))[0])

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        page = b'HTTP/1.1 200 OK\r\nContent-Length: 6\r\nConnection: close\r\n\r\nopened'
        self.origin = self.serve(lambda raw: (raw.recv(4096), raw.sendall(page)))

    def accepted(self, path):
        checked = subprocess.run([self.core, '-t', '-d', str(path.parent), '-f', str(path)], capture_output=True,
                                 timeout=60)
        self.assertEqual(checked.returncode, 0, checked.stdout.decode(errors='replace')[-2000:])

    def start(self, name, config):
        """The core opens its ports before it accepts traffic, so wait for a direct request to pass."""
        ready, home = free_port(), self.folder / name
        home.mkdir()
        listener = {'name': 'ready', 'type': 'mixed', 'listen': '127.0.0.1', 'port': ready, 'proxy': 'DIRECT'}
        path = home / 'config.yaml'
        path.write_text(json.dumps(dict(config, listeners=[*config.get('listeners', ()), listener])))
        self.accepted(path)
        log = self.enterContext((home / 'log').open('wb'))
        process = subprocess.Popen([self.core, '-d', str(home), '-f', str(path)], stdout=log, stderr=log)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.kill)
        deadline = time.monotonic() + 30
        while self.get(ready) != (200, b'opened'):
            if time.monotonic() > deadline or process.poll() is not None:
                self.fail((home / 'log').read_text(errors='replace')[-2000:])
            time.sleep(0.05)

    def cover(self):
        context = cover_context(self.folder)
        def greet(raw):
            with context.wrap_socket(raw, server_side=True) as secure:
                secure.recv(1024)
        return self.serve(greet)

    def serve(self, answer):
        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.settimeout(20)
                with suppress(OSError):
                    answer(self.request)
        service = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Handler)
        service.daemon_threads = True
        self.addCleanup(lambda: (service.shutdown(), service.server_close()))
        threading.Thread(target=service.serve_forever, args=(0.05,), daemon=True).start()
        return service.server_address[1]

    def get(self, proxy):
        with closing(http.client.HTTPConnection('127.0.0.1', proxy, timeout=20)) as connection:
            try:
                connection.request('GET', f'http://127.0.0.1:{self.origin}/')
                answer = connection.getresponse()
                return answer.status, answer.read()
            except (OSError, http.client.HTTPException) as exc:
                return repr(exc)                    # a failed check then names its cause

    def exit(self, dest, udp=False):
        """A complete exit server, with only its loopback ban lifted for this test."""
        port = free_port()
        plan = server.create_plan('127.0.0.1', port=port, cover='cover.example', hysteria=udp)
        config = json.loads(server.render_server(plan)['config.yaml'])
        for listener in config['listeners']:
            listener['listen'] = '127.0.0.1'
        config['listeners'][0]['reality-config']['dest'] = f'127.0.0.1:{dest}'
        config['rules'] = ['MATCH,DIRECT']
        self.start('exit', config)
        return server.client_nodes(plan)[-1]

    def relay(self, mode, exit_node, dest=None):
        port = free_port()
        entry = server.create_plan('127.0.0.1', port=port, cover='entry.example', hysteria=False) if dest else None
        plan = whitelist_relay.RelayPlan(mode, '127.0.0.1', port, exit_node, entry)
        config = json.loads({item.name: item.data for item in whitelist_relay.render(plan)}['config.yaml'])
        if dest:
            config['listeners'][0]['listen'] = '127.0.0.1'
            config['listeners'][0]['reality-config']['dest'] = f'127.0.0.1:{dest}'
        else:
            config['tunnels'][0]['address'] = f'127.0.0.1:{port}'
        return plan, config, port

    def client(self, proxies, ways):
        ports = {way: free_port() for way in ways}
        self.start('client', {
            'mode': 'rule', 'log-level': 'warning', 'ipv6': False, 'proxies': proxies, 'rules': ['MATCH,REJECT'],
            'listeners': [{'name': way, 'type': 'mixed', 'listen': '127.0.0.1', 'port': port, 'proxy': way}
                          for way, port in ports.items()]})
        return ports

    def test_two_reality_hops_and_a_closed_door_to_everything_else(self):
        dest = self.cover()
        plan, config, port = self.relay('reality', self.exit(dest), dest)
        self.start('entry', config)
        entry, last = whitelist_relay.client_nodes(plan)
        ways = self.client([entry.outbound('entry'), last.outbound('exit', via='entry')], ['exit', 'entry'])
        self.assertEqual(self.get(ways['exit']), (200, b'opened'))
        self.assertNotEqual(self.get(ways['entry']), (200, b'opened'))
        # A stranger who greets the entry gets the cover site, under any name.
        self.assertEqual(asyncio.run(whitelist.handshake('127.0.0.1', port, 'stranger.example', 20)), 'passed')

    def test_an_exit_on_udp_behind_the_reality_entry(self):
        dest = self.cover()
        plan, config, _ = self.relay('reality', self.exit(dest, udp=True), dest)
        self.assertEqual((plan.networks, plan.open_ports[0][0]), (('udp',), 'tcp'))
        self.start('entry', config)
        entry, last = whitelist_relay.client_nodes(plan)
        ways = self.client([entry.outbound('entry'), last.outbound('exit', via='entry')], ['exit'])
        self.assertEqual(self.get(ways['exit']), (200, b'opened'))

    def test_tunnel_carries_the_whole_exit_protocol(self):
        dest = self.cover()
        plan, config, port = self.relay('mihomo', self.exit(dest))
        self.start('entry', config)
        moved, = whitelist_relay.client_nodes(plan)
        self.assertEqual(moved.port, port)
        ways = self.client([moved.outbound('moved')], ['moved'])
        self.assertEqual(self.get(ways['moved']), (200, b'opened'))

    def test_udp_tunnel(self):
        udp = socket.AF_INET, socket.SOCK_DGRAM
        with socket.socket(*udp) as echo, socket.socket(*udp) as client:
            echo.bind(('127.0.0.1', 0))
            echo.settimeout(0.2)
            client.settimeout(0.2)
            target = Node.build({'type': 'hysteria2', 'server': '127.0.0.1', 'port': echo.getsockname()[1],
                                 'password': 'p'})
            _, config, port = self.relay('mihomo', target)
            self.assertEqual(config['tunnels'][0]['network'], ['udp'])
            self.start('entry', config)
            for _ in range(100):
                with suppress(OSError):
                    client.sendto(b'question', ('127.0.0.1', port))
                    data, sender = echo.recvfrom(100)
                    echo.sendto(data + b' answer', sender)
                    self.assertEqual(client.recvfrom(100)[0], b'question answer')
                    return
            self.fail('no datagram came back')

    def test_every_profile_shape_is_accepted_by_the_core(self):
        keys = {'public-key': server._encode(server.x25519(b'\x11' * 32)), 'short-id': '01'}
        last = node('exit', uuid='b831381d-6324-4d53-ad4f-8cda48b30811', reality_opts=keys)
        plan = whitelist_relay.relay_plan(LISTED, last, sni='max.ru')
        nodes = whitelist_relay.client_nodes(plan)
        options = profile.Options(mode='except', chain=whitelist_relay.chain(plan),
                                  direct_domains=whitelist.direct_domains())
        config = self.folder / 'config.yaml'
        config.write_bytes(profile.encode(profile.build(nodes, options, mixed_port=free_port())))
        self.accepted(config)


NATIVE = (os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('PROXY_WORKBENCH_NATIVE_RELAY') == '1'
          and sys.platform == 'linux' and os.geteuid() == 0)


@unittest.skipUnless(NATIVE, 'changes services: only for a disposable GitHub machine')
class NativeRelay(unittest.TestCase):
    """Runs the documented commands as root. The service lives in its own network namespace."""

    CLIENT, INSIDE, OUTSIDE, EXIT = '10.91.1.2', '10.91.1.1', '198.18.7.1', '198.18.7.7'
    CLIENT_SPACE = 'pwbclient'
    SPACES = CLIENT_SPACE, 'pwbentry', 'pwbexit'
    ANSWER = ('import socket,threading\n'
              'def u(s):\n while True:\n  b,a=s.recvfrom(99);s.sendto(a[0].encode(),a)\n'
              'def t(s):\n while True:\n  c,a=s.accept();c.sendall(a[0].encode());c.close()\n'
              'for p in (443,444):\n'
              ' d=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);d.bind(("",p))\n'
              ' for f,s in ((u,d),(t,socket.create_server(("",p)))):threading.Thread(target=f,args=(s,)).start()\n'
              'print("ready",flush=True)\n')
    ASK = ('import socket,sys\n'
           'k=socket.SOCK_DGRAM if sys.argv[2]=="udp" else socket.SOCK_STREAM\n'
           's=socket.socket(socket.AF_INET,k);s.settimeout(3);s.connect((sys.argv[1],int(sys.argv[3])))\n'
           'k==socket.SOCK_DGRAM and s.send(b"x");print(s.recv(99).decode())\n')

    def run_(self, *argv, check=True, timeout=180):
        try:
            done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError:                   # Debian has no ufw, and a shell answers 127 then
            done = subprocess.CompletedProcess(argv, 127, '', 'not found')
        if check and done.returncode:
            self.fail(f'{argv}: {done.stdout[-1500:]} {done.stderr[-1500:]}')
        return done

    def setUp(self):
        signal.signal(signal.SIGALRM, lambda *_: self.fail('time is over'))
        signal.alarm(600)
        self.addCleanup(signal.alarm, 0)
        self.addCleanup(lambda: [self.run_('ip', 'netns', 'delete', name, check=False) for name in self.SPACES])
        client, entry, exit_ = self.SPACES
        for name in self.SPACES:
            self.run_('ip', 'netns', 'add', name)
            self.run_('ip', '-n', name, 'link', 'set', 'lo', 'up')
        for left, right, a, b, tag in ((client, entry, self.CLIENT, self.INSIDE, 'pwba'),
                                       (entry, exit_, self.OUTSIDE, self.EXIT, 'pwbb')):
            self.run_('ip', 'link', 'add', tag + '0', 'netns', left, 'type', 'veth', 'peer', 'name', tag + '1',
                      'netns', right)
            for space, link, address in ((left, tag + '0', a), (right, tag + '1', b)):
                self.run_('ip', '-n', space, 'address', 'add', address + '/24', 'dev', link)
                self.run_('ip', '-n', space, 'link', 'set', link, 'up')
        process = subprocess.Popen(['ip', 'netns', 'exec', exit_, sys.executable, '-I', '-c', self.ANSWER],
                                   stdout=subprocess.PIPE)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.kill)
        self.assertEqual(process.stdout.readline(), b'ready\n')

    def ask(self, protocol, port=443, *, space=CLIENT_SPACE, address=INSIDE, account=None):
        """The address that the answering side saw, or an empty string."""
        user = ['runuser', '-u', account, '--'] if account else []
        done = self.run_('ip', 'netns', 'exec', space, *user, sys.executable, '-I', '-c', self.ASK, address,
                         protocol, str(port), check=False)
        return done.stdout.strip()

    def phase(self, steps, name, *prefix):
        for step in steps:
            if step.phase == name:
                self.run_(*prefix, *step.argv, check=not step.may_fail)

    def install(self, plan):
        arch = {'x86_64': 'amd64', 'aarch64': 'arm64'}[os.uname().machine]
        staging = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, staging, True)
        for item in whitelist_relay.render(plan, arch):
            (staging / item.name).write_bytes(item.data)
        steps = whitelist_relay.commands(plan, arch=arch, staging=str(staging))
        self.addCleanup(self.phase, [replace(step, may_fail=True) for step in steps], 'remove')
        drop = Path(f'/run/systemd/system/{whitelist_relay.SERVICE}.service.d')
        drop.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, drop, True)
        (drop / 'space.conf').write_text(f'[Service]\nNetworkNamespacePath=/run/netns/{self.SPACES[1]}\n')
        for name in ('inspect', 'install', 'check', 'start'):
            self.phase(steps, name)
        self.phase(steps, 'verify', 'ip', 'netns', 'exec', self.SPACES[1])
        return steps

    def tables(self):
        return self.run_('ip', 'netns', 'exec', self.SPACES[1], 'nft', 'list', 'tables').stdout.split('\n')[:-1]

    def removed(self, steps):
        self.phase(steps, 'remove')
        self.assertEqual((self.ask('tcp'), self.tables()), ('', []))
        for path in (whitelist_relay.FOLDER, whitelist_relay.PROGRAMS, whitelist_relay.STATE, whitelist_relay.UNIT):
            self.assertFalse(Path(path).exists(), path)

    def answered(self):
        """What the exit saw by TCP and UDP, once the service had time to start."""
        deadline = time.monotonic() + 30
        while not self.ask('tcp') and time.monotonic() < deadline:
            time.sleep(0.2)
        return self.ask('tcp'), self.ask('udp')

    both = Node.build({'type': 'ss', 'server': EXIT, 'port': 443, 'cipher': 'aes-128-gcm', 'password': 'p',
                       'udp': True})

    def test_documented_commands(self):
        self.assertEqual(self.ask('tcp'), '')
        # The second mode replaces the first one in place: its kernel rules must not stay behind.
        for mode, tables in (('dnat', ['table ip proxy_workbench_relay']), ('mihomo', [])):
            with self.subTest(mode):
                steps = self.install(whitelist_relay.RelayPlan(mode, self.INSIDE, 443, self.both))
                # The exit sees the address of the entry, not of the client.
                self.assertEqual(self.answered(), (self.OUTSIDE, self.OUTSIDE))
                self.assertEqual((self.ask('tcp', 444), self.ask('udp', 444)), ('', ''))
                self.assertEqual(self.tables(), tables)
        self.removed(steps)
        self.removed(self.install(whitelist_relay.RelayPlan('dnat', self.INSIDE, 443, self.both)))

    @unittest.skipUnless(shutil.which('ufw'), 'needs ufw')
    def test_an_active_ufw_needs_its_steps_and_gets_its_rules_back(self):
        inside = 'ip', 'netns', 'exec', self.SPACES[1]
        self.run_(*inside, 'ufw', '--force', 'enable')
        self.addCleanup(self.run_, *inside, 'ufw', '--force', 'disable', check=False)
        before = self.run_(*inside, 'ufw', 'show', 'added').stdout
        for mode in ('dnat', 'mihomo'):
            with self.subTest(mode):
                steps = self.install(whitelist_relay.RelayPlan(mode, self.INSIDE, 443, self.both))
                self.assertEqual((self.ask('tcp'), self.ask('udp')), ('', ''))
                self.phase(steps, 'ufw', *inside)
                self.assertEqual(self.answered(), (self.OUTSIDE, self.OUTSIDE))
                self.phase(steps, 'remove', *inside)
                self.assertEqual(self.run_(*inside, 'ufw', 'show', 'added').stdout, before)

    def test_the_core_reaches_nothing_but_the_exit_by_udp(self):
        entry = server.create_plan(self.INSIDE, cover='cover.example', hysteria=False)
        steps = self.install(whitelist_relay.RelayPlan('reality', self.INSIDE, 443, self.both, entry))
        self.assertEqual(self.tables(), ['table inet proxy_workbench_relay'])
        out = dict(space=self.SPACES[1], address=self.EXIT)
        core = dict(out, account=whitelist_relay.ACCOUNT)
        self.assertEqual((self.ask('udp', **core), self.ask('udp', 444, **core)), (self.OUTSIDE, ''))
        self.assertEqual(self.ask('udp', 444, **out), self.OUTSIDE)     # other programs keep their traffic
        self.removed(steps)
