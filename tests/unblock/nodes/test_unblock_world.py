"""The first press from any network: imitated networks that close, cut or silence the usual hosts.

Real here: TLS downloads over loopback, the order of the hosts, the ladder with its watch. Not real: which hosts and
servers a certain network closes today, and how long the packed servers live. Only a computer there can tell.
"""
import asyncio
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import ssl
import struct
import sys
import time
import unittest
from unittest import mock

from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.unblock.ways import desync, whitelist
from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.nodes import public_nodes, seed
from proxy_workbench.unblock.service import (
    auto as service_auto, files as service_files, reserve as service_reserve, steps as service_steps,
)
from proxy_workbench.unblock.ways.desync import DnsServer, Resolver
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from tests.unblock.service.test_unblock_auto import Case, stranger
from tests.unblock.ways.test_unblock_desync import ResolverTests as Resolvers
from tests.unblock.service.test_unblock_service import until
from tests.unblock.nodes.test_unblock_sources import Case as Lists, Download, lines, servers, sources


ROOT = Path(__file__).resolve().parents[3]


class CutDownloads(Download):
    """A host behind a network that stops every connection after its first bytes. Only these tests, not the inherited."""

    async def freeze(self, reader, writer):
        with contextlib.suppress(OSError, asyncio.IncompleteReadError):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(self.reply)
            await writer.drain()
            if self.silent:
                await reader.read()
        writer.close()

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.silent = False

    async def test_what_came_before_the_cut_is_used_and_a_subscription_is_refused(self):
        body = lines(*(f'{n}.example' for n in range(50)))
        trust = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        trust.load_cert_chain(self.pem)
        server = await asyncio.start_server(self.freeze, '127.0.0.1', 0, ssl=trust)
        self.addCleanup(server.close)
        url = f'https://localhost:{server.sockets[0].getsockname()[1]}/list/secret'
        self.reply = self.answer(body)[:-700]
        for self.silent in (False, True):               # Ended by a reset, or simply no more bytes.
            with mock.patch.object(public_nodes, 'SILENCE', .2):
                found = await self.fetch(partial=True)(url)
                self.assertTrue(found.cut)
                self.assertEqual(found, body[:-700])
            with self.assertRaises(UnblockError):       # Or servers of the person would disappear without a word.
                await self.fetch(timeout=.3)(url)
        self.reply = self.answer(body)
        self.assertFalse((await self.fetch(partial=True)(url)).cut)


for _name in dir(Download):                             # The inherited ones have run in their own module.
    if _name.startswith('test_') and _name not in vars(CutDownloads):
        setattr(CutDownloads, _name, None)


class Mirrors(Lists):
    """Lists whose hosts are silent, dead or slow."""

    def setUp(self):
        super().setUp()
        for name, value in (('NEXT_MIRROR', .05), ('EARLY', .05)):
            self.enterContext(mock.patch.object(public_nodes, name, value))

    def collect(self, answers, chosen, **options):
        """`answers`: host -> (seconds, reply)."""
        self.asked = []

        async def fetch(url):
            host = url.split('/')[2].split('.')[0]
            self.asked.append(host)
            seconds, reply = answers[host]
            await asyncio.sleep(seconds)
            if isinstance(reply, BaseException):
                raise reply
            return reply
        return asyncio.run(public_nodes.collect(fetch, consent=True, sources=chosen, **options))

    def test_a_silent_host_costs_a_moment_and_not_its_whole_timeout(self):
        chosen = sources('aa', mirrors=('https://bb.example/x', 'https://cc.example/x'))
        begun = time.monotonic()
        result = self.collect({'aa': (30, b''), 'bb': (30, b''), 'cc': (0, lines('good.example'))}, chosen)
        self.assertLess(time.monotonic() - begun, 2)
        self.assertEqual((servers(result.nodes), result.reports[0].mirror, result.complete), (['good.example'], 2, True))

    def test_the_first_host_may_still_win(self):
        chosen = sources('aa', mirrors=('https://bb.example/x',))
        result = self.collect({'aa': (.1, lines('first.example')), 'bb': (30, b'')}, chosen)
        self.assertEqual((servers(result.nodes), self.asked), (['first.example'], ['aa', 'bb']))

    def test_a_slow_line_is_not_asked_for_the_same_list_twice(self):
        async def fetch(url):
            self.asked.append(url)
            for _ in range(10):                         # Two seconds in all, longer than the wait for a mirror.
                await asyncio.sleep(.2)
                public_nodes.Ear.of_this_task().at = time.monotonic()
            return lines('slow.example')
        self.asked = []
        chosen = sources('aa', 'bb', mirrors=('https://cc.example/x', 'https://dd.example/x'))
        # A machine that stumbles for a second must not look like a silent host.
        with mock.patch.object(public_nodes, 'NEXT_MIRROR', 1.5):
            result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=chosen))
        self.assertEqual((len(self.asked), result.complete), (2, True))

    def test_a_slow_computer_does_not_load_a_list_again_that_it_still_reads(self):
        usable = public_nodes._usable

        def slowly(*args):
            time.sleep(.4)
            return usable(*args)
        with mock.patch.object(public_nodes, '_usable', slowly):
            result = self.collect({'aa': (0, lines('good.example')), 'bb': (0, lines('copy.example'))},
                                  sources('aa', mirrors=('https://bb.example/x',)))
        self.assertEqual((servers(result.nodes), self.asked), (['good.example'], ['aa']))

    def test_the_other_lists_learn_which_host_is_silent(self):
        chosen = [public_nodes.Source(name, f'https://main.example/{name}', 'links', 'https://main.example/', '2026-12-22',
                                      mirrors=(f'https://{name}.example/x',)) for name in ('aa', 'bb')]
        with mock.patch.object(public_nodes, 'PARALLEL', 1):
            self.collect({'main': (30, b''), 'aa': (0, lines('a.example')), 'bb': (0, lines('b.example'))}, chosen)
        self.assertEqual(self.asked, ['main', 'aa', 'bb'])

    def test_a_cut_list_counts_only_without_a_whole_one(self):
        cut = public_nodes.Fetched(lines('a.example', 'b.example') + b'\nnode c.exam')
        cut.cut = True
        chosen = sources('aa', mirrors=('https://bb.example/x',))
        result = self.collect({'aa': (0, cut), 'bb': (0, UnblockError('source_timeout'))}, chosen)
        self.assertEqual((servers(result.nodes), result.reports[0].code, result.complete),
                         (['a.example', 'b.example'], 'source_cut', False))     # So nothing older is deleted.
        result = self.collect({'aa': (0, cut), 'bb': (0, lines('whole.example'))}, chosen)
        self.assertEqual((servers(result.nodes), result.complete), (['whole.example'], True))

    def test_the_beginning_of_an_encoded_list_can_be_read(self):
        whole = b'\n'.join(b'vless://%d' % n for n in range(9))
        for encode in (base64.b64encode, base64.urlsafe_b64encode):
            text = encode(whole)
            for size in range(40, 60):
                self.assertTrue(whole.startswith(public_nodes._whole(text[:size]) + b'\n'), size)
        self.assertEqual(public_nodes._whole(b'vless://a\nvless://b\nvle'), b'vless://a\nvless://b')

    def test_the_first_lists_do_not_wait_for_the_last_one(self):
        early = []

        async def report(nodes):
            early.append((time.monotonic() - begun, servers(nodes)))
        begun = time.monotonic()
        result = self.collect({'aa': (0, lines('a.example')), 'bb': (.4, lines('b.example')), 'cc': (30, b'')},
                              sources('aa', 'bb', 'cc'), timeout=.7, early=report)
        self.assertEqual([found for _, found in early], [['a.example'], ['a.example', 'b.example']])
        self.assertLess(early[0][0], .3)
        self.assertEqual((servers(result.nodes), result.complete), (['a.example', 'b.example'], False))

    def test_expanded_mirrors_include_independent_cdns_without_mutating_source(self):
        raw_url = 'https://raw.githubusercontent.com/org/repo/main/list.txt'
        jsd_url = 'https://cdn.jsdelivr.net/gh/org/repo@main/list.txt'
        src = public_nodes.Source('ex', raw_url, 'links', 'https://github.com/org/repo', '2026-12-23',
                                  mirrors=(jsd_url,))
        before = src.mirrors
        expanded = public_nodes._expanded_mirrors((src.url, *src.mirrors))
        self.assertEqual(src.mirrors, before)
        self.assertEqual(len(expanded), len(set(expanded)))
        for expected in (
            'https://fastly.jsdelivr.net/gh/org/repo@main/list.txt',
            'https://gcore.jsdelivr.net/gh/org/repo@main/list.txt',
            'https://testingcf.jsdelivr.net/gh/org/repo@main/list.txt',
            'https://cdn.statically.io/gh/org/repo/main/list.txt',
        ):
            self.assertIn(expected, expanded)

        asked = []

        async def fetch(url):
            asked.append(url)
            if url.startswith('https://cdn.statically.io/gh/'):
                return lines('statically.example')
            raise UnblockError('source_timeout')

        result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=(src,)))
        self.assertEqual((servers(result.nodes), result.complete), (['statically.example'], True))
        self.assertIn('https://cdn.statically.io/gh/org/repo/main/list.txt', asked)


class Bypass(Case):
    """The download of a list where the network drops the name of its host without a word."""

    def get(self, direct, through, url='https://lists.example.org/a', partial=True):
        self.asked = []

        def fetcher(proxy=None, partial=False):
            async def fetch(url):
                self.asked.append((bool(proxy), partial))
                seconds, reply = through if proxy else direct
                await asyncio.sleep(seconds)
                if isinstance(reply, BaseException):
                    raise reply
                return reply
            return fetch
        with mock.patch.object(public_nodes, 'fetcher', fetcher), \
                mock.patch('proxy_workbench.unblock.service.service._PATIENT', .05):
            return asyncio.run(asyncio.wait_for(self.service.fetch(partial=partial)(url), 3))

    def test_it_begins_beside_a_silent_download(self):
        self.assertEqual(self.get((30, b''), (0, b'the list')), b'the list')
        self.assertEqual(self.asked, [(False, True), (True, True)])

    def test_the_first_one_that_arrives_wins(self):
        blocked = UnblockError('source_unreachable')
        self.assertEqual(self.get((.2, b'slow'), (30, b'')), b'slow')
        self.assertEqual(self.get((.2, b'slow'), (0, blocked)), b'slow')
        self.assertEqual(self.get((.2, blocked), (.4, b'around')), b'around')
        with self.assertRaisesRegex(UnblockError, 'source_timeout'):    # The plain one tells why.
            self.get((.2, UnblockError('source_timeout')), (0, blocked))
        with self.assertRaisesRegex(UnblockError, 'source_not_found'):
            self.get((0, UnblockError('source_not_found')), (0, b'never asked'))
        self.assertEqual(len(self.asked), 1)

    def test_a_subscription_is_not_asked_for_twice_at_once(self):
        self.assertEqual(self.get((.2, b'mine'), (0, b'other'), partial=False), b'mine')
        self.assertEqual(self.asked, [(False, False)])
        self.assertEqual(self.get((0, UnblockError('source_timeout')), (0, b'around'), partial=False), b'around')

    def test_a_list_that_comes_slowly_does_not_need_it(self):
        async def fetch(url):
            for _ in range(8):
                await asyncio.sleep(.03)
                public_nodes.Ear.of_this_task().at = time.monotonic()
            return b'slow'
        with mock.patch.object(public_nodes, 'fetcher', lambda **_: fetch), \
                mock.patch.object(desync, 'Proxy', side_effect=AssertionError), \
                mock.patch('proxy_workbench.unblock.service.service._PATIENT', .05):
            self.assertEqual(asyncio.run(self.service.fetch(partial=True)('https://lists.example.org/a')), b'slow')

    def test_an_address_of_this_network_never_takes_the_bypass(self):
        self.assertEqual(self.get((.2, b'mine'), (0, b'other'), 'https://192.168.1.1/a'), b'mine')
        self.assertEqual(self.asked, [(False, True)])


class Names(Resolvers):
    """Encrypted DNS that a network closes."""

    async def test_the_network_is_asked_only_while_every_encrypted_resolver_is_closed(self):
        asked, answers = [], ['93.184.216.34']

        async def system(name, *_, **__):
            asked.append(name)
            return [(2, 1, 6, '', (item, 0)) for item in answers]
        server = await self.doh()
        dead = DnsServer('127.0.0.1', port=1)
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', system):
            good = self.resolver(dead, server, system='closed')
            self.assertEqual((await good.resolve('example.org'), asked), (('93.184.216.34',), []))
            closed = self.resolver(dead, system='closed')
            for name in ('example.org', 'example.net'):
                self.assertEqual(await closed.resolve(name), ('93.184.216.34',))
            self.assertEqual(asked, ['example.org', 'example.net'])
            answers[:] = ['10.10.34.34']                        # A stub that leads into this network.
            with self.assertRaisesRegex(UnblockError, 'dns_failed'):
                await closed.resolve('example.com')
            for name in ('router', 'nas.local'):
                with self.assertRaisesRegex(UnblockError, 'dns_not_found'):
                    await closed.resolve(name)
            self.assertNotIn('router', asked)
            missing = self.resolver(server, system='closed')
            self.reply = lambda query, kind: struct.pack('!2s5H', query[:2], 0x8183, 1, 0, 0, 0) + query[12:]
            asked.clear()
            with self.assertRaisesRegex(UnblockError, 'dns_not_found'):     # That is an answer.
                await missing.resolve('example.org')
            self.assertEqual(asked, [])

    async def test_silent_resolvers_do_not_hold_up_every_name(self):
        async def silent(reader, _):
            await reader.read()
        blocked = DnsServer('127.0.0.1', kind='dot', port=await self.listen(silent))

        async def system(name, *_, **__):
            return [(2, 1, 6, '', ('93.184.216.34', 0))]
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', system), \
                mock.patch.object(desync, '_CLOSED', .3):
            resolver = self.resolver(blocked, system='closed')
            begun = time.monotonic()
            for number in range(20):
                await resolver.resolve(f'n{number}.example.org')
        self.assertLess(time.monotonic() - begun, 1.5)

    def test_single_addresses_and_ipv6_only_networks_have_a_spare(self):
        addresses = [server.address for server in desync.DNS_SERVERS]
        self.assertEqual(len(set(addresses)), len(addresses))
        self.assertGreaterEqual(sum(':' in item for item in addresses), 2)
        self.assertEqual(desync.Proxy()._resolver._system, 'closed')
        # Independent unfiltered operators sit early enough to join inside the first closed window.
        self.assertIn('94.140.14.140', addresses[:5])
        self.assertIn('185.222.222.222', addresses[:5])
        self.assertLess(4 * desync._STAGGER, desync._CLOSED)

    async def test_fourth_resolver_answers_when_first_three_fail_without_system_dns(self):
        async def silent(reader, _):
            await reader.read()
        dead = DnsServer('127.0.0.1', kind='dot', port=await self.listen(silent))
        fourth = await self.doh()
        asked = []

        async def system(name, *_, **__):
            asked.append(name)
            return [(2, 1, 6, '', ('93.184.216.34', 0))]

        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', system), \
                mock.patch.object(desync, '_STAGGER', .05), \
                mock.patch.object(desync, '_CLOSED', 1.0):
            resolver = self.resolver(dead, dead, dead, fourth, system='closed')
            self.assertEqual(await resolver.resolve('example.org'), ('93.184.216.34',))
            self.assertEqual(asked, [])

    async def test_sinkhole_addresses_are_rejected_and_reset_deaf(self):
        answers = ['d0::11']
        hits = 0

        async def system(name, *_, **__):
            return [(10 if ':' in item else 2, 1, 6, '', (item, 0)) for item in answers]

        async def silent(reader, _):
            nonlocal hits
            hits += 1
            await reader.read()
        dead = DnsServer('127.0.0.1', kind='dot', port=await self.listen(silent))
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', system), \
                mock.patch.object(desync, '_CLOSED', .2):
            resolver = self.resolver(dead, system='closed')
            resolver._deaf = time.monotonic() + 60
            with self.assertRaisesRegex(UnblockError, 'dns_failed'):
                await resolver.resolve('example.org')
            self.assertEqual(hits, 1)
            self.assertEqual(resolver._public(('d0::11', '10.10.34.35', '93.184.216.34')), ('93.184.216.34',))


for _name in dir(Resolvers):
    if _name.startswith('test_'):
        setattr(Names, _name, None)


class FirstPress(Case):
    """The button in networks where the lists do not arrive."""

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(service_steps, 'LISTS', .05))

    def test_the_packed_servers_are_there_when_no_list_can_be_downloaded(self):
        self.lists, self.packed = [], [stranger('Packed', 1)]
        self.opens.add('Packed')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'), self.steps())
        self.assertEqual(self.view()['current']['name'], 'Packed')

    def test_the_servers_of_a_file_from_a_stick_are_tried_where_github_is_closed(self):
        """Other sites open here, so this is no network with an approved list, and the reserve had no turn."""
        self.opens.add('Stick')
        for saved in ([], [stranger('Yesterday', 2)]):
            with self.subTest(saved=len(saved)):
                self.lists, self.packed = [], [stranger('Packed', 1)]
                self.service.store.save_public(saved)
                self.service.reserve.merge([stranger('Stick', 3)], time.time(), first=True)
                self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'), self.steps())
                self.assertEqual(self.view()['current']['name'], 'Stick')
                self.ok('stop')

    def test_they_wait_for_the_consent(self):
        self.lists, self.packed = [], [stranger('Packed', 1)]
        self.opens.add('Packed')
        self.assertEqual(self.start(allow_public=False)['code'], 'nothing_worked')
        self.assertEqual(self.steps()['public'], ('skipped', 'consent_required'))
        self.assertEqual(self.sessions, [])
        self.assertFalse(self.ok('state')['nodes'])

    def test_a_fresh_list_comes_before_them(self):
        self.packed = [stranger('Packed', 1)]
        self.opens |= {'Packed', 'Public'}
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual(self.view()['current']['name'], 'Public')
        self.assertNotIn(['Packed'], self.asked)

    def test_they_bridge_a_slow_line_and_a_complete_list_takes_their_place(self):
        self.packed, self.slow = [stranger('Packed', 1)], .4
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        looks = [item for item in self.asked if type(item) is list and item[0] in ('Packed', 'Public')]
        self.assertEqual(looks, [['Packed'], ['Public']])
        self.assertEqual([row['name'] for row in self.ok('state')['nodes']], ['Public'])

    def test_the_first_lists_are_enough_to_begin(self):
        self.first, self.slow = [stranger('Early', 2)], 5
        self.opens.add('Early')
        begun = time.monotonic()
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertLess(time.monotonic() - begun, 3)
        self.assertEqual(self.view()['current']['name'], 'Early')

    def test_a_list_of_dead_servers_does_not_hold_them_up(self):
        # Found by packaging/closed_networks: the list had arrived, and nobody asked the servers of the package any more.
        self.packed = [stranger('Packed', 1)]
        self.opens.add('Packed')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'), self.steps())
        self.assertEqual(self.view()['current']['name'], 'Packed')
        looks = [item for item in self.asked if type(item) is list and set(item) & {'Packed', 'Public'}]
        self.assertEqual(looks, [['Public'], ['Packed']], 'a fresh list comes first, and its dead servers are not asked again')

    def test_servers_with_names_wait_for_those_with_addresses(self):
        # Where encrypted DNS is closed, the search for one name takes the whole time of its wave.
        self.packed = [stranger(f'Packed {number}', number, f'cdn{number}.example.com') for number in range(1, 15)]
        self.packed += [stranger(f'Packed {number}', number, f'9.9.{number}.9') for number in range(15, 30)]
        self.assertNotEqual(self.start(allow_public=True).get('result'), dict(way='public'))
        waves = [{int(name.rpartition(' ')[2]) < 15 for name in item} for item in self.asked
                 if type(item) is list and item[0].startswith('Packed')]
        self.assertEqual(waves, [{False}, {False}, {True}, {True}])

    def test_dead_ones_in_the_package_change_nothing(self):
        self.packed = [stranger(f'Packed {number}', number, f'9.9.{number}.9') for number in range(1, 31)]
        self.assertNotEqual(self.start(allow_public=True).get('result'), dict(way='public'))
        self.assertEqual(self.steps()['public'], ('failed', 'sites_not_open'))
        self.assertFalse([row['name'] for row in self.ok('state')['nodes'] if 'Packed' in row['name']], 'none of them is saved')
        asked = [name for item in self.asked if type(item) is list for name in item if name.startswith('Packed')]
        self.assertEqual(len(asked), len(set(asked)), 'nobody is asked twice')
        self.assertEqual(len(asked), 30)

    def test_cancelling_during_package_stops_immediately(self):
        from proxy_workbench.unblock.nodes.model import UnblockError
        self.packed = [stranger(f'Packed {number}', number, f'9.9.{number}.9') for number in range(1, 31)]
        original = self.service.sites.choose
        packed_waves = 0

        def choose(nodes, *args, **kwargs):
            nonlocal packed_waves
            if any(node.name.startswith('Packed') for node in nodes):
                packed_waves += 1
                raise UnblockError('cancelled')
            return original(nodes, *args, **kwargs)

        with mock.patch.object(self.service.sites, 'choose', side_effect=choose):
            self.assertNotEqual(self.start(allow_public=True).get('result'), dict(way='public'))
        self.assertEqual(packed_waves, 1, 'must not try more packed waves after cancellation')
        self.assertEqual(self.steps()['public'], ('failed', 'cancelled'))

    def test_lists_that_come_after_their_turn_get_another_one(self):
        self.slow = 1.0
        self.opens.add('Public')
        real = service_steps.Steps._wait

        async def impatient(auto, way, seconds):
            return await real(auto, way, .05 if way == 'public' else seconds)
        with mock.patch.object(service_steps.Steps, '_wait', impatient), \
                mock.patch.object(service_auto.Auto, '_step_proxies', self.nothing):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'), self.steps())
            # A reserve in which nobody lives any more does not take that second turn away.
            self.ok('stop')
            self.service.store.save_public([])
            self.service.reserve.merge([stranger('Dead', 9)], time.time())
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'), self.steps())

    async def nothing(self, *_):
        await asyncio.sleep(1.2)
        raise UnblockError('no_free_proxies')


class Limited(Case):
    """Networks where only approved sites open."""

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(service_steps, 'LISTS', .05))
        self.active = True

    def test_the_first_start_there_has_something_to_try(self):
        self.lists, self.packed = [], [stranger('Packed', 1)]
        self.opens.add('Packed')
        row = self.start(allow_public=True)
        self.assertEqual(row['result'], dict(way='reserve'), self.steps())
        # It has carried a connection, so it stays for the next time, whatever a later package brings.
        until(lambda: self.service.reserve.path.exists())       # It is written beside the connection.
        self.packed = []
        self.assertEqual([node.name for node in self.service.reserve.nodes()], ['Packed'])
        self.assertTrue(self.service.reserve.due(), 'its age is unknown, so fresh ones are collected soon')

    def test_nobody_gets_them_without_a_consent(self):
        self.packed = [stranger('Packed', 1)]
        self.opens.add('Packed')
        self.assertEqual(self.start(allow_public=False)['code'], 'entry_needed')
        self.assertEqual((self.steps()['reserve'], self.sessions), (('skipped', 'consent_required'), []))
        self.assertIsNone(self.service.reserve.view())

    def test_they_are_tried_once_there(self):
        self.lists, self.packed = [], [stranger('Packed', 1)]
        self.assertEqual(self.start(allow_public=True)['code'], 'entry_needed')
        self.assertEqual(self.asked.count(['Packed']), 1)

    def test_downloads_begin_only_where_github_is_approved(self):
        auto = self.service.auto
        for opened, begins in (((), False), (('8.8.8.8',), False), (('github.com',), True)):
            self.service.found(diagnose.WhitelistReport(True, 'medium', names=('vk.com',), opened=opened))
            auto.network = 'limited'
            self.assertIs(auto._shut, not begins)
        auto.network = 'offline'
        self.service.finding = None
        self.assertTrue(auto._shut)
        auto.network = 'open'
        self.assertFalse(auto._shut)

    def test_the_likely_ones_come_first(self):
        listed = whitelist.Lists().source('sim-2026-11').entries[0].partition('/')[0]
        self.packed = [stranger('Far', 1), stranger('Near', 443, listed)]
        self.assertEqual([node.name for node in self.service.reserve.nodes(packed=True)], ['Near', 'Far'])

    def test_a_friend_gets_only_servers_that_have_answered(self):
        self.packed = [stranger('Packed', 1), stranger('Public', 444)]
        self.service.save_options(dict(allow_public=True))
        for group in ('strangers', 'reserve'):
            with self.assertRaises(UnblockError):               # Then the page looks for some and tests them.
                service_files._group(self.service, group)
        self.active = False
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual([node.name for node in service_files._group(self.service, 'strangers')], ['Public'])
        self.assertEqual({node.name for node in self.service.reserve.nodes(packed=True)}, {'Public', 'Packed'})


class Again(Case):
    """After a press in vain the search goes on by itself when the network changes."""

    def setUp(self):
        super().setUp()
        self.place = 'cafe'
        for patch in (mock.patch.object(self.service, 'network', lambda: self.place),
                      mock.patch.object(service_auto, 'SETTLED', .1), mock.patch.object(service_auto, 'SIGNED_IN', .1)):
            self.enterContext(patch)
        self.lists, self.active = [], None
        self.enterContext(mock.patch.object(diagnose, 'whitelist', self.look))

    async def look(self, network=None):
        self.asked.append('network')
        return diagnose.WhitelistReport(self.active, 'low')

    def searches(self):
        return self.asked.count('network')

    def test_another_network(self):
        row = self.start(allow_public=True)
        self.assertEqual((row['code'], row['reason']), ('nothing_worked', 'offline'))
        time.sleep(.3)
        self.assertEqual(self.searches(), 1)
        self.lists, self.active = [stranger('Public', 444)], False
        self.opens.add('Public')
        self.place = ''                                         # Between two networks there is none.
        time.sleep(.3)
        self.assertEqual(self.searches(), 1)
        self.place = 'home'
        until(lambda: self.view()['way'] == 'public' and not self.ok('state')['auto']['running'])

    def test_not_after_a_stop_and_not_for_ever(self):
        self.start(allow_public=True)
        self.ok('stop')
        self.place = 'home'
        time.sleep(.3)
        self.assertEqual(self.searches(), 1)
        with mock.patch.object(service_auto, 'HOPE', .2):
            self.start(allow_public=True)
            time.sleep(.4)
            self.place = 'office'
            time.sleep(.3)
        self.assertEqual(self.searches(), 2)

    def test_it_keeps_what_was_agreed(self):
        self.start(allow_public=False)
        self.lists, self.active = [stranger('Public', 444)], False
        self.opens.add('Public')
        self.place = 'home'
        until(lambda: self.searches() == 2 and not self.ok('state')['auto']['running'])
        self.assertEqual((self.steps()['public'], self.sessions), (('skipped', 'consent_required'), []))

    def test_a_consent_that_is_taken_back_meanwhile_counts(self):
        self.start(allow_public=True)
        self.ok('save_options', allow_public=False)
        self.lists, self.active = [stranger('Public', 444)], False
        self.opens.add('Public')
        self.place = 'home'
        until(lambda: self.searches() == 2 and not self.ok('state')['auto']['running'])
        self.assertEqual((self.steps()['public'], self.sessions), (('skipped', 'consent_required'), []))

    def test_a_consent_that_is_taken_back_during_a_search_ends_its_use(self):
        self.lists, self.active, self.slow = [stranger('Public', 444)], False, 1
        self.opens.add('Public')
        self.service.act(dict(action='auto.start', system_proxy=False, allow_public=True))
        until(lambda: any(type(item) is tuple and item[0] == 'collect' for item in self.asked))
        self.ok('save_options', allow_public=False)
        until(lambda: not self.ok('state')['auto']['running'])
        self.assertEqual((self.steps()['public'], self.sessions), (('skipped', 'consent_required'), []))

    def test_who_wants_to_hide_the_address_by_then_gets_no_way_that_shows_it(self):
        self.start(allow_public=False)
        self.ok('save_options', hide_address=True)
        self.active = False
        self.bypass.add(desync.DEFAULTS[0].name)
        self.place = 'home'
        until(lambda: self.searches() == 2 and not self.ok('state')['auto']['running'])
        self.assertEqual((self.steps()['without_server'], self.view()['way']), (('skipped', 'address_visible'), None))

    def downloads(self, seconds, works):
        """A computer without the component: `works()` tells whether it can be downloaded now."""
        installed, tries = [False], []
        self.service.core = lambda: dict(installed=installed[0], version='v1', download_bytes=5)

        def install(*_):
            tries.append(works())
            time.sleep(seconds)
            if not tries[-1]:
                raise UnblockError('download_failed')
            installed[0] = True
        self.enterContext(mock.patch.object(service_files, 'install_core', install))
        return tries

    def test_the_very_first_press_behind_a_page_to_sign_in(self):
        self.portal, tries = True, self.downloads(.2, lambda: not self.portal)
        row = self.start(allow_public=True)
        self.assertEqual((row['code'], row['reason']), ('nothing_worked', 'sign_in_first'))     # Not "download failed".
        self.lists, self.active = [stranger('Public', 444)], False
        self.opens.add('Public')
        self.portal, self.resolves = False, True
        until(lambda: self.view()['way'] == 'public')
        self.assertEqual(tries, [False, True])

    def test_other_networks_in_vain_do_not_make_the_half_hour_longer(self):
        self.downloads(.05, lambda: False)
        self.assertEqual(self.start(allow_public=True)['code'], 'download_failed')
        auto = self.service.auto
        end = auto._until
        for self.place in ('home', 'office'):
            until(lambda: auto._vain is not None and auto._vain.place == self.place)
            self.assertEqual(auto._until, end)

    def test_a_network_that_asks_to_sign_in_first(self):
        self.portal = True
        row = self.start(allow_public=True)
        self.assertEqual((row['code'], row['reason']), ('nothing_worked', 'sign_in_first'))
        time.sleep(.3)
        self.assertEqual(self.searches(), 1)
        self.lists, self.active = [stranger('Public', 444)], False
        self.opens.add('Public')
        self.portal, self.resolves = False, True                # Signed in, in the same network.
        until(lambda: self.view()['way'] == 'public')

    def test_a_network_that_lets_only_names_through(self):
        self.resolves = True
        self.assertEqual(self.start(allow_public=True)['reason'], 'names_only')
        for reason in ('names_only', 'sign_in_first', 'offline'):
            from proxy_workbench.unblock.terminal.texts import TEXT
            self.assertEqual(len(TEXT[reason]), 2)

    def test_same_network_recovers_after_an_outage_or_shutdown(self):
        with mock.patch.object(service_auto, 'SHUTDOWN_RETRY', (.05, .1)):
            row = self.start(allow_public=True)
            self.assertEqual((row['code'], row['reason']), ('nothing_worked', 'offline'))
            time.sleep(.2)
            self.assertEqual(self.searches(), 1)
            self.lists, self.active = [stranger('Public', 444)], False
            self.opens.add('Public')
            self.resolves = True
            until(lambda: self.view()['way'] == 'public')
            self.assertGreaterEqual(self.searches(), 2)


class Packed(unittest.TestCase):
    """The file that is in the package, and the script that fills it."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('seed_servers', ROOT / 'packaging/seed_servers.py')
        cls.script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.script)

    def test_the_file_holds_servers_of_every_kind_that_a_stranger_may_hand_over(self):
        body = json.loads(seed.PATH.read_text('utf-8'))
        nodes = seed.nodes()
        self.assertEqual(len(nodes), len(body['nodes']))        # Nothing in it is refused.
        self.assertGreaterEqual(len(nodes), 40)
        self.assertLess(seed.PATH.stat().st_size, 400_000)
        self.assertEqual({node.source for node in nodes}, {'public'})
        self.assertFalse([node.name for node in nodes if public_nodes.plain(node)])
        kinds = [self.script.kind(node) for node in nodes]
        self.assertLessEqual({'reality', 'web', 'tls', 'udp'}, set(kinds))
        self.assertGreater(len({self.script._near(node) for node in nodes}), len(nodes) / 2)
        limited = sum('limited' in row for row in body['nodes'])
        # The kinds take turns while each has servers left, so the first tries meet all of them.
        self.assertLessEqual({'reality', 'web', 'tls', 'udp'}, {self.script.kind(node) for node in nodes[limited:limited + 40]})
        self.assertTrue(limited and all('limited' in row for row in body['nodes'][:limited]))
        for item in body['lists']:
            self.assertEqual((item['license'], item['copyright']), ('MIT', self.script.LISTS[item['id']]))

    def test_it_is_part_of_every_package(self):
        self.assertIn('"seed_servers.json"', (ROOT / 'pyproject.toml').read_text('utf-8'))

    def test_a_damaged_file_is_an_empty_one(self):
        for text in ('', '{}', '[]', '{"nodes": 5, "date": 1}', '{"nodes": [{"options": 7}, 5], "date": "2026-12-22"}'):
            path = mock.Mock(read_text=lambda _, text=text: text)
            with mock.patch.object(seed, 'PATH', path):
                seed._data.cache_clear()
                self.assertEqual(seed.nodes(), [], text)
        seed._data.cache_clear()

    def test_the_script_mixes_and_keeps_what_answers(self):
        def node(kind, number, port=443, **more):
            return Node.build({'type': kind, 'server': f'5.{number // 200}.{number % 200}.7', 'port': port, 'password': 'x',
                               **more}, '🇩🇪 BUY HERE', 'public')
        found = {'barabama': [node('trojan', n) for n in range(300)] + [node('trojan', 5, 444), node('trojan', 5, 445)],
                 'fastnodes-hysteria2': [node('hysteria2', 1000 + n) for n in range(300)],
                 'myappvpn-mobile': [node('trojan', 2000 + n) for n in range(3)]}
        dead = found['myappvpn-mobile'][0]
        body = self.script.build(found, alive=lambda nodes: [item for item in nodes if item.key != dead.key], today='2026-12-22')
        self.assertEqual([row.get('limited') for row in body['nodes'][:3]], [True, True, None])
        self.assertEqual([row['options']['type'] for row in body['nodes'][2:6]], ['trojan', 'hysteria2'] * 2)
        self.assertEqual(len(body['nodes']), self.script.SERVERS + 2)
        self.assertTrue(body['tested'])
        self.assertEqual(body['nodes'][0]['name'], 'DE · 5.10.1.7')         # No advertisement gets in.
        self.assertEqual({item['id'] for item in body['lists']}, set(found))

    def test_servers_that_have_worked_for_days_come_before_those_on_a_better_port(self):
        nodes = [Node.build({'type': 'trojan', 'server': f'5.1.{n}.7', 'port': 8443 if n > 20 else 443, 'password': 'x'}, 'x', 'public')
                 for n in range(25)]
        seen = {node.key[:16]: days for node, days in zip(nodes[21:], (1, 7, 7, 3))}
        with mock.patch.dict(self.script.SEEN, seen):
            self.assertEqual([node.server for node in self.script.choose(nodes, 5)],
                             ['5.1.22.7', '5.1.23.7', '5.1.24.7', '5.1.21.7', '5.1.0.7'])
        self.assertEqual(self.script.choose(nodes, 1)[0].port, 443)

    def test_too_few_servers_leave_the_old_file(self):
        out = mock.Mock(spec=Path)
        with mock.patch.object(self.script, '_collect', mock.AsyncMock(return_value={})), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.script.main(['--out', '/nowhere/file']), 1)
        out.write_text.assert_not_called()


class Whole(Case):
    """Everything of GitHub is closed: no list and no component from there."""

    def test_a_build_can_bring_the_component_with_its_licence_and_source(self):
        sys.path.insert(0, str(ROOT / 'packaging'))
        self.addCleanup(sys.path.remove, str(ROOT / 'packaging'))
        import pack_core
        folder, unpacked = self.data / 'core', []
        with mock.patch.object(vpn_distribution, '_watched', lambda pin, *_: io.BytesIO(pin.archive.encode())), \
                mock.patch.object(vpn_distribution, '_unpack', lambda raw, pin, out: unpacked.append(raw.read().decode())):
            pack_core.pack('linux-amd64', folder)
            (folder / 'notes.txt').write_text('mine')
            path = pack_core.pack('windows-amd64', folder)
        self.assertEqual({item.name for item in folder.iterdir()},
                         {path.name, 'mihomo-LICENSE.txt', 'mihomo-SOURCE.txt', 'notes.txt'})        # Never two systems.
        self.assertEqual(unpacked[-1], path.name)                       # The program in it was checked as well.
        self.assertIn('GNU GENERAL PUBLIC LICENSE', (folder / 'mihomo-LICENSE.txt').read_text('utf-8'))
        source, pin = (folder / 'mihomo-SOURCE.txt').read_text('utf-8'), next(iter(vpn_distribution._pins('windows-amd64').values()))
        for words in ('/mihomo/tree/' + pin.version, pin.archive_sha256, pack_core.COMMITS[pin.version], 'AGPL-3.0-only'):
            self.assertIn(words, source)
        self.assertEqual({item.name for item in pack_core.packed_files(folder)}, {path.name, *pack_core.NOTICES})
        path.unlink()
        with self.assertRaises(ValueError):
            pack_core.packed_files(folder)

    def test_a_ready_archive_is_only_checked_and_a_wrong_one_is_fetched(self):
        sys.path.insert(0, str(ROOT / 'packaging'))
        self.addCleanup(sys.path.remove, str(ROOT / 'packaging'))
        import pack_core
        body = b'component'
        pin = vpn_distribution._Pin('linux-arm64', 'v1.19.35', 'mihomo-linux-arm64-v1.19.35.gz', len(body),
                                    hashlib.sha256(body).hexdigest(), None, 1, '0' * 64)
        fetch = mock.Mock(side_effect=lambda *_: io.BytesIO(body))
        with mock.patch.object(vpn_distribution, '_pins', lambda target: {pin.version: pin}), \
                mock.patch.object(vpn_distribution, '_unpack'), mock.patch.object(vpn_distribution, '_watched', fetch):
            path = pack_core.pack('linux-arm64', self.data / 'core')
            pack_core.pack('linux-arm64', self.data / 'core')
            self.assertEqual(fetch.call_count, 1)
            path.write_bytes(b'another')
            pack_core.pack('linux-arm64', self.data / 'core')
        self.assertEqual((fetch.call_count, path.read_bytes()), (2, body))

    def test_the_component_of_the_package_needs_no_size_on_the_button(self):
        del self.service.core
        for there, size in ((False, True), (True, False)):
            self.service._core = None, {}
            with mock.patch.object(vpn_distribution, 'packed', lambda name, there=there: there):
                self.assertEqual(bool(self.service.core()['download_bytes']), size)


if __name__ == '__main__':
    unittest.main()
