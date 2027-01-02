import asyncio
import base64
from collections import namedtuple
import contextlib
from dataclasses import replace
import datetime
import gzip
import http.client
import http.server
import importlib.util
import ipaddress
import json
import logging
import os
from pathlib import Path
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import types
import unittest
from unittest import mock
import zlib

from proxy_workbench.unblock.nodes import public_nodes, store as store_module
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.nodes.public_nodes import Fetched, Source, collect, fetcher
from proxy_workbench.unblock.nodes.store import Store, subscription_url, userinfo


ROOT = Path(__file__).resolve().parents[3]
CORE_DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
SUB = 'https://panel.example/sub/top-secret-token'
Parsed = namedtuple('Parsed', 'nodes skipped kind')
Skip = namedtuple('Skip', 'line code')


def fake_parse(raw, source='personal'):
    """Stands in for formats.parse: one `node <server> <port> <uuid> [name]` in a line."""
    text = raw if isinstance(raw, str) else bytes(raw).decode()
    nodes, skipped = [], []
    for number, line in enumerate(text.splitlines(), 1):
        word = line.split(' ', 4)
        if word[0] == 'node':
            nodes.append(make(word[1], int(word[2]), word[3], *word[4:], source=source))
        elif line and not line.startswith('#'):
            skipped.append(Skip(number, 'invalid_link'))
    if not nodes:
        raise UnblockError('nothing_recognized')
    return Parsed(tuple(nodes), tuple(skipped), 'links')


def make(server, port=443, uuid='u', name='', source='personal', **options):
    return Node.build({'type': 'vless', 'server': server, 'port': port, 'uuid': uuid, 'tls': True, **options},
                      name, source)


def lines(*servers):
    return '\n'.join(f'node {server} 443 {server}-secret' for server in servers).encode()


def servers(nodes):
    return [node.server for node in nodes]


class Case(unittest.TestCase):
    real_parser = False

    def setUp(self):
        public_nodes.reset_http_state()
        self.addCleanup(public_nodes.reset_http_state)
        if not self.real_parser:
            patch = mock.patch.object(public_nodes, 'parse', fake_parse)
            patch.start()
            self.addCleanup(patch.stop)

    @contextlib.contextmanager
    def fails(self, code):
        with self.assertRaises(UnblockError) as caught:
            yield caught
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn('secret', repr(caught.exception))


class Catalog(Case):
    def test_bundled_lists_are_complete(self):
        items = public_nodes.catalog()
        self.assertTrue(10 <= len(items) <= 30)
        self.assertEqual(items[0], public_nodes.FRESH)
        self.assertEqual(items[0].url, 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt')
        urls = [url for item in items for url in (item.url, *item.mirrors)]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertFalse([url for url in urls if '@' in url.split('/')[2]])     # no sign-in
        for item in items:
            with self.subTest(item.id):
                self.assertLess(datetime.date(2026, 12, 1), datetime.date.fromisoformat(item.checked))
                self.assertGreater(item.nodes, 0)
                self.assertTrue(item.mirrors, 'one blocked host must not switch the list off')
        self.assertTrue(any(item.purpose == 'whitelist' and item.region == 'ru' for item in items))
        # The first press reads no more than before: what was added for a choice of a country comes last and is marked.
        late = [item.late for item in items]
        self.assertEqual(late, sorted(late))
        self.assertLessEqual([item.late for item in items[1:]].count(False), 19)

    def test_fresh_list_follows_the_same_rules_and_falls_back_when_missing_or_damaged(self):
        with self.fails('public_nodes_need_consent'):
            asyncio.run(collect(lambda url: b'', consent=False, sources=[public_nodes.FRESH]))
        unsafe = Parsed((
            make('127.0.0.1', name='local'),
            make('a.example', tls=False, name='plain'),
            make('93.184.216.34', name='🇩🇪 Germany 140 ms'),
        ), (), 'links')
        with mock.patch.object(public_nodes, 'parse', lambda raw, source: unsafe):
            found = asyncio.run(collect(lambda url: b'x', consent=True, sources=[public_nodes.FRESH]))
        self.assertEqual([(n.server, n.source) for n in found.nodes], [('93.184.216.34', 'public')])
        self.assertEqual(found.reports[0].skipped, {'local_server': 1, 'not_encrypted': 1})
        backup = Source('backup', 'https://backup.example/list', 'links', 'https://backup.example/', '2026-12-22')
        for broken in (UnblockError('source_not_found', 404), b'<html>not a list</html>', b''):
            async def fetch(url, broken=broken):
                if 'backup.example' in url:
                    return lines('good.example')
                if isinstance(broken, BaseException):
                    raise broken
                return broken

            found = asyncio.run(collect(fetch, consent=True, sources=[public_nodes.FRESH, backup]))
            self.assertEqual(servers(found.nodes), ['good.example'])
            self.assertEqual(found.reports[0].state, 'failed')
            self.assertFalse(found.complete)

    def test_the_lists_by_country_are_hidden_from_a_reader_that_does_not_know_them(self):
        data = json.loads(public_nodes.CATALOG.read_text(encoding='utf-8'))
        self.assertEqual(data['schema'], 1)
        self.assertNotIn('{CC}', json.dumps(data['sources']))
        self.assertFalse([row['id'] for row in data['sources'] if 'places' in row])
        for item in public_nodes.catalog():
            if not item.places:
                continue
            with self.subTest(item.id):
                self.assertTrue(item.late, 'one request for each country is too much for a first press')
                self.assertTrue(all('{CC}' in url for url in (item.url, *item.mirrors)))
                self.assertEqual(list(item.places), sorted(set(item.places)))
                one = item.of('NZ')
                self.assertEqual((one.places, '{CC}' in ''.join((one.url, *one.mirrors))), ((), False))
                self.assertIn('/NZ/', one.url)

    def test_a_source_needs_https_and_a_known_format(self):
        good = dict(id='mine', url='https://a.example/x', format='links', homepage='https://a.example/',
                    checked='2026-12-22')
        Source(**good)
        Source(**dict(good, url='https://a.example/{CC}/x', places=('NZ', 'UA')))
        for change in ({'url': 'http://a.example/x'}, {'format': 'exe'}, {'id': 'A b'}, {'mirrors': ('ftp://a/x',)},
                       {'url': 'https://a.example/{CC}/x'}, {'places': ('nz',)}, {'places': ('../..',)}):
            with self.subTest(change), self.assertRaises(UnblockError):
                Source(**dict(good, **change))

    def test_warning_names_the_facts(self):
        warning = public_nodes.warning()
        self.assertEqual(warning['code'], 'public_nodes_risk')
        self.assertLessEqual({'owner_sees_sites', 'owner_reads_plain_http', 'no_passwords_or_banks'},
                             {fact['code'] for fact in warning['facts']})
        self.assertTrue(all(fact['text'] for fact in warning['facts']))


def sources(*names, mirrors=()):
    return [Source(name, f'https://{name}.example/list', 'links', f'https://{name}.example/', '2026-12-22',
                   mirrors=mirrors) for name in names]


class Collect(Case):
    def collect(self, answers, chosen, **options):
        self.asked = []

        async def fetch(url):
            self.asked.append(url)
            answer = answers[url.split('/')[2].split('.')[0]]
            if isinstance(answer, BaseException):
                raise answer
            return answer

        return asyncio.run(collect(fetch, consent=True, sources=chosen, **options))

    def test_nothing_is_downloaded_without_literal_consent(self):
        for consent in (False, None, 1, 'yes'):
            asked = []
            with self.subTest(consent), self.fails('public_nodes_need_consent'):
                asyncio.run(collect(asked.append, consent=consent))
            self.assertEqual(asked, [])

    def test_lists_take_turns_and_copies_count_once(self):
        big = lines(*(f'big{n}.example' for n in range(50)))
        small = lines('big0.example', 'small.example', 'last.example')
        result = self.collect({'aa': big, 'bb': small}, sources('aa', 'bb'), limit=3)
        self.assertEqual(servers(result.nodes), ['big0.example', 'small.example', 'big1.example'])
        self.assertEqual({node.source for node in result.nodes}, {'public'})
        self.assertEqual([(r.id, r.state, r.nodes) for r in result.reports], [('aa', 'ok', 50), ('bb', 'ok', 3)])

    def test_a_broken_list_does_not_stop_the_others(self):
        answers = {'aa': RuntimeError('secret'), 'bb': b'<html>blocked</html>', 'cc': lines('good.example'),
                   'dd': UnblockError('source_http_error', 503), 'ee': 'text instead of bytes',
                   'ff': b'x' * (public_nodes.MAX_BYTES + 1)}
        result = self.collect(answers, sources(*answers))
        self.assertEqual(servers(result.nodes), ['good.example'])
        self.assertEqual({r.id: r.code for r in result.reports},
                         {'aa': 'source_failed', 'bb': 'nothing_recognized', 'cc': None, 'dd': 'source_http_error',
                          'ee': 'source_invalid', 'ff': 'source_too_large'})
        self.assertNotIn('secret', json.dumps(result.public()))
        self.assertFalse(result.complete)
        self.assertTrue(self.collect({'cc': lines('good.example')}, sources('cc')).complete)

    def test_mirrors_are_tried_in_order(self):
        chosen = sources('aa', mirrors=('https://bb.example/x', 'https://cc.example/x', 'https://dd.example/x'))
        answers = {'aa': UnblockError('source_timeout'), 'bb': b'', 'cc': lines('good.example'), 'dd': b''}
        result = self.collect(answers, chosen)
        self.assertEqual(self.asked, ['https://aa.example/list', 'https://bb.example/x', 'https://cc.example/x'])
        self.assertEqual(result.reports[0].mirror, 2)

    def test_a_silent_host_is_asked_last_by_the_other_lists(self):
        chosen = [Source(name, f'https://main.example/{name}', 'links', 'https://main.example/', '2026-12-22',
                         mirrors=(f'https://{name}.example/x',)) for name in ('aa', 'bb')]
        good = {'aa': lines('a.example'), 'bb': lines('b.example')}
        with mock.patch.object(public_nodes, 'PARALLEL', 1):
            for code in ('source_timeout', 'source_unreachable', 'source_private_address'):
                result = self.collect({'main': UnblockError(code), **good}, chosen)
                self.assertEqual(self.asked,
                                 ['https://main.example/aa', 'https://aa.example/x', 'https://bb.example/x'])
                self.assertEqual([(r.state, r.mirror) for r in result.reports], [('ok', 1), ('ok', 1)])
            # It is still the last hope, and a missing file says nothing about the host.
            self.collect({'main': UnblockError('source_timeout'), **good, 'bb': b''}, chosen)
            self.assertEqual(self.asked[2:], ['https://bb.example/x', 'https://main.example/bb'])
            self.collect({'main': UnblockError('source_not_found', 404), **good}, chosen)
            self.assertEqual(self.asked[2], 'https://main.example/bb')

    def test_nothing_anywhere_is_one_error(self):
        with self.fails('public_sources_unavailable'):
            self.collect({'aa': OSError('secret'), 'bb': b''}, sources('aa', 'bb'))

    def test_unwanted_servers_take_no_place_in_the_result(self):
        answers = {'aa': lines('a.example', 'b.example', 'c.example'), 'bb': lines('b.example', 'd.example')}
        first = self.collect(answers, sources('aa', 'bb'), limit=2)
        self.assertEqual((sorted(node.server for node in first.nodes), first.removed), (['a.example', 'b.example'], 0))
        away = frozenset(node.key for node in first.nodes)
        # Somebody who deletes the dead ones gets others, not a shorter list each time.
        second = self.collect(answers, sources('aa', 'bb'), limit=2, exclude=away)
        self.assertEqual((sorted(node.server for node in second.nodes), second.removed), (['c.example', 'd.example'], 2))
        # Lists that answered are not a failure, even when nothing in them is wanted.
        rest = self.collect(answers, sources('aa', 'bb'), exclude=away | {node.key for node in second.nodes})
        self.assertEqual((rest.nodes, rest.removed, rest.complete), ((), 4, True))

    def test_a_silent_list_is_dropped_at_the_deadline(self):
        ended = []

        async def fetch(url):
            if 'aa' in url:
                try:
                    await asyncio.sleep(60)
                finally:
                    ended.append(url)
            return lines('good.example')

        result = asyncio.run(collect(fetch, consent=True, sources=sources('aa', 'bb'), timeout=0.15))
        self.assertEqual([(r.id, r.code) for r in result.reports], [('aa', 'source_timeout'), ('bb', None)])
        self.assertEqual(len(ended), 1)

    def test_cancelling_stops_every_download(self):
        started, ended = [], []

        async def fetch(url):
            started.append(url)
            try:
                await asyncio.sleep(60)
            finally:
                ended.append(url)

        async def run():
            task = asyncio.create_task(collect(fetch, consent=True, sources=sources('aa', 'bb')))
            while len(started) < 2:
                await asyncio.sleep(0.01)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(sorted(ended), sorted(started))

        asyncio.run(run())

    def test_a_stranger_cannot_point_at_this_network_or_offer_readable_links(self):
        unsafe = [make('127.0.0.1'), make('192.168.1.1'), make('::1'), make('localhost'), make('nas.lan'),
                  make('::ffff:10.0.0.1'), make('169.254.169.254'), make('router'), make('pc.localdomain'),
                  self.xhttp(server='192.168.1.1')]
        readable = [make('a.example', tls=False), Node.build({'type': 'socks5', 'server': 'b.example', 'port': 1080}),
                    Node.build({'type': 'http', 'server': 'b.example', 'port': 80}), self.xhttp(tls=False)]
        fine = [make('93.184.216.34'), make('c.example', tls=False, encryption='mlkem768x25519plus.native.0rtt.x'),
                Node.build({'type': 'http', 'server': 'd.example', 'port': 443, 'tls': True}),
                self.xhttp(server='e.example')]
        parsed = Parsed(tuple(unsafe + readable + fine), (Skip(3, 'invalid_link'),), 'links')
        with mock.patch.object(public_nodes, 'parse', lambda raw, source: parsed):
            result = self.collect({'aa': b'x'}, sources('aa'))
            self.assertEqual([(n.server, n.source) for n in result.nodes],
                             [('93.184.216.34', 'public'), ('c.example', 'public'), ('d.example', 'public'),
                              ('up.example', 'public')])
            self.assertEqual(result.reports[0].skipped, {'invalid_link': 1, 'local_server': 10, 'not_encrypted': 4})
            result = self.collect({'aa': b'x'}, sources('aa'), allow_plain=True)
            self.assertEqual(len(result.nodes), 8)

    @staticmethod
    def xhttp(**download):
        """The core takes replies of such a node from a second server with TLS settings of its own."""
        return make('up.example', network='xhttp', **{'xhttp-opts': {'path': '/', 'download-settings': download}})

    def test_late_lists_are_read_only_when_many_servers_are_wanted(self):
        answers = {name: lines(f'{name}.example') for name in ('aa', 'bb')}
        first, second = sources('aa', 'bb')
        with mock.patch.object(public_nodes, 'catalog', lambda: (first, replace(second, late=True))):
            for limit, asked in ((600, 1), (public_nodes.MAX_NODES - 1, 1), (public_nodes.MAX_NODES, 2)):
                with self.subTest(limit):
                    result = self.collect(answers, None, limit=limit)
                    self.assertEqual((len(self.asked), len(result.reports), result.complete), (asked, asked, True))
            self.collect(answers, ['bb'], limit=1)              # Chosen by name it is always read.
            self.assertEqual(self.asked, ['https://bb.example/list'])

    def test_a_list_by_country_names_the_country_of_its_servers(self):
        """The country is in the address only. Whoever wrote the title elsewhere has not looked, so it gives way."""
        places = Source('aa', 'https://aa.example/{CC}', 'links', 'https://aa.example/', '2026-12-22',
                        mirrors=('https://bb.example/{CC}',), late=True, places=('CZ', 'NZ', 'UA'))
        plain, = sources('cc')
        pages = {'https://aa.example/CZ': b'', 'https://bb.example/CZ': UnblockError('source_not_found', 404),
                 'https://aa.example/NZ': UnblockError('source_timeout'),
                 'https://bb.example/NZ': b'node one.example 443 a vmess-1\nnode two.example 443 b vmess-2',
                 'https://aa.example/UA': b'node three.example 443 c ' + b'x' * 200,
                 'https://bb.example/UA': b'node three.example 443 c ' + b'x' * 200,
                 'https://cc.example/list': b'node two.example 443 b DE-1\nnode four.example 443 d FR-1'}

        async def fetch(url):
            if isinstance(pages[url], BaseException):
                raise pages[url]
            return pages[url]

        result = asyncio.run(collect(fetch, consent=True, sources=[plain, places]))
        self.assertEqual({node.server: node.name[:10] for node in result.nodes}, {
            'one.example': '\U0001F1F3\U0001F1FF vmess-1', 'two.example': '\U0001F1F3\U0001F1FF vmess-2',
            'three.example': '\U0001F1FA\U0001F1E6 xxxxxxx', 'four.example': 'FR-1'})
        self.assertTrue(all(len(node.name) <= 128 and node.source == 'public' for node in result.nodes))
        # A country without servers today is no failure, and the whole list has one report.
        self.assertEqual([(row.id, row.state, row.nodes) for row in result.reports], [('cc', 'ok', 2), ('aa', 'ok', 3)])
        self.assertTrue(result.complete)
        pages.update(dict.fromkeys([url for url in pages if '/cc.' not in url], UnblockError('source_timeout')))
        result = asyncio.run(collect(fetch, consent=True, sources=[plain, places]))
        self.assertEqual([(row.id, row.state, row.code) for row in result.reports],
                         [('cc', 'ok', None), ('aa', 'failed', 'source_timeout')])

    def test_countries_that_do_not_answer_take_nothing_away(self):
        """What has arrived is used, and the rest is not taken for countries without servers."""
        places = Source('aa', 'https://aa.example/{CC}', 'links', 'https://aa.example/', '2026-12-22', late=True,
                        places=('CZ', 'NZ', 'UA'))

        async def fetch(url):
            if url.endswith('CZ'):
                raise UnblockError('source_not_found', 404)
            if url.endswith('UA'):
                if refused:
                    raise UnblockError('source_http_error', 429)
                await asyncio.sleep(60)
            return lines('one.example')

        for refused, code in ((True, 'source_http_error'), (False, 'source_timeout')):
            with self.subTest(code):
                result = asyncio.run(collect(fetch, consent=True, sources=[places], timeout=.3))
                self.assertEqual(servers(result.nodes), ['one.example'])
                self.assertEqual([(row.state, row.code, row.nodes) for row in result.reports], [('ok', code, 1)])
                self.assertFalse(result.complete)       # So the servers of yesterday stay.

    def test_a_cancelled_reading_of_countries_ends(self):
        places = Source('aa', 'https://aa.example/{CC}', 'links', 'https://aa.example/', '2026-12-22', late=True,
                        places=('NZ', 'UA'))
        ended = []

        async def fetch(url):
            try:
                await asyncio.sleep(60)
            finally:
                ended.append(url)

        async def scenario():
            task = asyncio.create_task(collect(fetch, consent=True, sources=[places]))
            await asyncio.sleep(.1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        asyncio.run(scenario())
        self.assertEqual(len(ended), 2)

    def test_choice_and_limit_are_checked(self):
        for options, code in (({'sources': ['nope']}, 'unknown_source'), ({'sources': []}, 'unknown_source'),
                              ({'limit': 0}, 'invalid_limit'), ({'limit': True}, 'invalid_limit')):
            with self.subTest(options), self.fails(code):
                asyncio.run(collect(lambda url: b'', consent=True, **options))
        asked = []
        asyncio.run(collect(lambda url: asked.append(url) or lines('a.example'), consent=True, sources='v2go'))
        self.assertEqual(asked, [next(s.url for s in public_nodes.catalog() if s.id == 'v2go')])


def certificate(folder):
    """A throwaway self-signed certificate for localhost and 127.0.0.1."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'localhost')])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([
                x509.DNSName('localhost'), x509.DNSName('panel.example'),
                x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), False)
            .sign(key, hashes.SHA256()))
    path = Path(folder) / 'server.pem'
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return path


class Download(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.pem = certificate(folder.name)

    async def asyncSetUp(self):
        self.requests, self.names, self.reply = [], [], b''
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.pem)
        context.sni_callback = lambda sock, name, ctx: self.names.append(name)
        self.server = await asyncio.start_server(self.serve, '127.0.0.1', 0, ssl=context)
        self.port = self.server.sockets[0].getsockname()[1]
        self.url = f'https://localhost:{self.port}/sub/secret'

    async def asyncTearDown(self):
        self.server.close()

    async def serve(self, reader, writer):
        with contextlib.suppress(OSError, asyncio.IncompleteReadError):
            head = (await reader.readuntil(b'\r\n\r\n')).decode()
            self.requests.append(head)
            reply = self.reply(head.split(' ')[1]) if callable(self.reply) else self.reply
            if reply is None:
                await reader.read()
            else:
                writer.write(reply)
                await writer.drain()
        writer.close()

    def answer(self, body=b'', status='200 OK', **headers):
        rows = {'Content-Length': len(body), 'Connection': 'close',
                **{k.replace('_', '-'): v for k, v in headers.items()}}
        return b'HTTP/1.1 ' + status.encode() + b'\r\n' + ''.join(
            f'{k}: {v}\r\n' for k, v in rows.items()).encode() + b'\r\n' + body

    def fetch(self, **options):
        return fetcher(allow_private=True, verify=ssl.create_default_context(cafile=self.pem), **options)

    @contextlib.asynccontextmanager
    async def fails(self, code, detail=None):
        with self.assertRaises(UnblockError) as caught:
            yield
        self.assertEqual((caught.exception.code, caught.exception.detail), (code, detail))
        # Neither the error nor what it was raised from may show the address.
        self.assertIsNone(caught.exception.__context__)
        self.assertNotIn('secret', repr(caught.exception))

    async def test_body_headers_and_the_checked_address(self):
        self.reply = self.answer(b'one\ntwo', Subscription_Userinfo='total=5', Set_Cookie='a=b')
        with self.assertNoLogs('httpx', logging.INFO):
            body = await self.fetch()(self.url)
        self.assertEqual(body, b'one\ntwo')
        self.assertEqual(body.headers, {'subscription-userinfo': 'total=5'})
        self.assertNotIn('one', repr(body))
        self.assertEqual(self.names, ['localhost'])
        head = self.requests[0].lower()
        self.assertTrue(head.startswith('get /sub/secret http/1.1\r\n'))
        self.assertIn(f'\r\nhost: localhost:{self.port}\r\n', head)
        self.assertEqual(head.count('\r\nhost:'), 1)
        self.assertIn('\r\nuser-agent: proxy-workbench\r\n', head)

    async def test_a_redirect_address_stays_out_of_the_debug_log(self):
        self.reply = lambda path: (self.answer(b'x') if path == '/next-secret'
                                   else self.answer(status='302 Found', Location='/next-secret'))
        with self.assertNoLogs('httpcore', logging.DEBUG):
            self.assertEqual(await self.fetch()(self.url), b'x')

    async def test_other_requests_still_reach_the_log(self):
        self.reply = self.answer(b'x')
        await self.fetch()(self.url)
        with self.assertLogs('httpx', logging.INFO):
            logging.getLogger('httpx').info('another request')

    async def test_local_addresses_are_refused_before_connecting(self):
        fetch = fetcher(verify=ssl.create_default_context(cafile=self.pem))
        for host in ('localhost', '127.0.0.1', '10.0.0.1', '[::1]', 'router.lan'):
            with self.subTest(host):
                async with self.fails('source_private_address'):
                    await fetch(f'https://{host}:{self.port}/secret')
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo',
                               mock.AsyncMock(return_value=[(2, 1, 6, '', ('127.0.0.1', self.port))])):
            async with self.fails('source_private_address'):
                await fetch(f'https://poisoned.example:{self.port}/secret')
            async with self.fails('source_private_address'):
                await fetch(f'https://127.1:{self.port}/secret')
        # A running TUN core answers with fake addresses, which lead into the tunnel.
        rows = [(2, 1, 6, '', (ip, 443)) for ip in ('10.0.0.1', '198.18.0.7', '93.184.216.34')]
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', mock.AsyncMock(return_value=rows)):
            self.assertEqual(await public_nodes._resolve('a.example', 443, False), ['198.18.0.7', '93.184.216.34'])
        # Our own TUN with IPv6, where the core invents both answers, and a printer that is not one of them.
        own = [(30, 1, 6, '', (ip, 443, 0, 0)) for ip in ('fdfe:dcba:9877::5', 'fc00::9', 'fd00::1', 'fdfe:dcba:9876::1')]
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', mock.AsyncMock(return_value=own)):
            self.assertEqual(await public_nodes._resolve('a.example', 443, False), ['fdfe:dcba:9877::5', 'fc00::9'])
        # A computer with a broken IPv6 network still reaches a site with many IPv6 addresses.
        rows = [(30, 1, 6, '', (f'2606:50c0:800{n}::154', 443, 0, 0)) for n in range(4)] + rows[2:]
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', mock.AsyncMock(return_value=rows)):
            self.assertEqual(await public_nodes._resolve('a.example', 443, False),
                             ['2606:50c0:8000::154', '93.184.216.34', '2606:50c0:8001::154'])
        self.assertEqual(self.requests, [])

    async def test_the_next_address_is_used_when_one_refuses(self):
        self.reply = self.answer(b'ok')
        rows = [(30, 1, 6, '', ('::1', self.port, 0, 0)),       # nothing listens there
                (2, 1, 6, '', ('127.0.0.1', self.port))]
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', mock.AsyncMock(return_value=rows)):
            self.assertEqual(await self.fetch()(self.url), b'ok')

    async def test_an_untrusted_certificate_is_refused(self):
        # The server side reports the broken handshake to the loop, which is expected here.
        asyncio.get_running_loop().set_exception_handler(lambda loop, context: None)
        async with self.fails('source_tls_error'):
            await fetcher(allow_private=True)(self.url)
        self.assertEqual(self.requests, [])

    async def test_size_is_limited_with_and_without_a_declared_length(self):
        self.reply = self.answer(b'x' * 101)
        async with self.fails('source_too_large'):
            await self.fetch(max_bytes=100)(self.url)
        self.reply = b'HTTP/1.1 200 OK\r\nContent-Length: 101\r\n\r\n'      # refused without waiting for the body
        async with self.fails('source_too_large'):
            await self.fetch(max_bytes=100, timeout=5)(self.url)
        self.reply = b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n' + b'x' * 101
        async with self.fails('source_too_large'):
            await self.fetch(max_bytes=100)(self.url)
        self.reply = self.answer(b'x' * 100)
        self.assertEqual(len(await self.fetch(max_bytes=100)(self.url)), 100)

    async def test_a_compressed_body_is_unpacked_within_the_limit(self):
        body = lines(*(f'{n}.example' for n in range(50)))
        for packed, name in ((gzip.compress(body), 'gzip'), (zlib.compress(body), 'deflate'),
                             (gzip.compress(body) + b'x' * 1000, 'gzip')):
            self.reply = self.answer(packed, Content_Encoding=name)
            self.assertEqual(await self.fetch(max_bytes=len(body))(self.url), body)
        self.assertIn('\r\naccept-encoding: gzip\r\n', self.requests[0].lower())
        # Nothing is awaited after the end of the packed data, because it would only fill the memory.
        self.reply = self.answer(gzip.compress(body), Content_Encoding='gzip', Content_Length=10 ** 6)
        self.assertEqual(await self.fetch()(self.url), body)
        # A cut list, an unknown packing and one packed twice are refused, not read as they are.
        for packed, name in ((gzip.compress(body)[:-9], 'gzip'), (b'secret', 'gzip'), (b'\x1b\0\0', 'br'),
                             (gzip.compress(gzip.compress(body)), 'gzip, gzip')):
            self.reply = self.answer(packed, Content_Encoding=name)
            async with self.fails('source_invalid'):
                await self.fetch()(self.url)
        self.reply = self.answer(gzip.compress(bytes(32 * 1024 * 1024)), Content_Encoding='gzip')
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        async with self.fails('source_too_large'):
            await self.fetch(max_bytes=100_000)(self.url)
        self.assertLess(tracemalloc.get_traced_memory()[1], 4 * 1024 * 1024)

    async def test_redirects_are_followed_but_never_to_plain_http(self):
        self.reply = lambda path: (self.answer(b'done') if path == '/next'
                                   else self.answer(status='302 Found', Location='/next'))
        self.assertEqual(await self.fetch()(self.url), b'done')
        self.reply = self.answer(status='301 Moved', Location='http://localhost/secret')
        async with self.fails('https_required'):
            await self.fetch()(self.url)
        self.requests.clear()
        self.reply = self.answer(status='302 Found', Location='/sub/secret')
        async with self.fails('source_redirects'):
            await self.fetch()(self.url)
        self.assertEqual(len(self.requests), public_nodes.MAX_REDIRECTS + 1)

    async def test_refusals_silence_and_a_closed_port(self):
        for status, code in ((403, 'source_forbidden'), (404, 'source_not_found'), (502, 'source_http_error')):
            self.reply = self.answer(b'secret', status=f'{status} No')
            async with self.fails(code, status):
                await self.fetch()(self.url)
        self.reply = lambda path: None
        async with self.fails('source_timeout'):
            await self.fetch(timeout=0.2)(self.url)
        self.server.close()
        async with self.fails('source_unreachable'):
            await self.fetch()(self.url)
        for url, code in (('http://a.example/secret', 'https_required'), ('nothing secret', 'invalid_url'),
                          (None, 'invalid_url'), ('https://a.example/' + 'x' * 5000, 'invalid_url')):
            async with self.fails(code):
                await self.fetch()(url)

    async def test_a_proxy_receives_the_name_unresolved(self):
        seen = []

        async def proxy(reader, writer):
            seen.append((await reader.readuntil(b'\r\n\r\n')).split(b'\r\n')[0])
            writer.write(b'HTTP/1.1 502 Bad\r\n\r\n')
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(proxy, '127.0.0.1', 0)
        address = f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}'
        async with self.fails('source_unreachable'):
            await fetcher(proxy=address)('https://panel.example/secret')
        async with self.fails('source_private_address'):
            await fetcher(proxy=address)('https://192.168.0.1/secret')
        server.close()
        self.assertEqual(seen, [b'CONNECT panel.example:443 HTTP/1.1'])


class Saved(Case):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.now = 1_800_000_000
        self.store = self.open()
        self.path = self.data / 'unblock' / 'nodes.json'

    def open(self):
        return Store(self.data, clock=lambda: self.now)

    def refresh(self, answers, **options):
        async def fetch(url):
            answer = answers[url] if isinstance(answers, dict) else answers
            if isinstance(answer, BaseException):
                raise answer
            return answer
        return asyncio.run(self.store.refresh(fetch, **options))


class Nodes(Saved):
    def test_pasted_nodes_survive_a_restart_and_stay_private(self):
        result = self.store.add_text('node a.example 443 secret-a Дом 🏠\nbroken\nnode b.example 443 secret-b\n')
        self.assertEqual((result.added, result.known, result.kind), (2, 0, 'links'))
        self.assertEqual(result.skipped, (Skip(2, 'invalid_link'),))
        again = self.store.add_text('node a.example 443 secret-a\nnode c.example 443 secret-c')
        self.assertEqual((again.added, again.known), (1, 1))
        other = self.open()
        self.assertEqual([(n.server, n.name) for n in other.nodes()],
                         [('a.example', 'Дом 🏠'), ('b.example', 'vless b.example'),
                          ('c.example', 'vless c.example')])
        self.assertEqual(other.nodes()[0].options['uuid'], 'secret-a')
        shown = json.dumps(other.public()) + repr(other.entries()) + repr(result)
        self.assertNotIn('secret-', shown)
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)
        self.assertEqual([p.name for p in self.path.parent.glob('.nodes-*')], [])

    def test_a_failed_write_keeps_the_old_file(self):
        self.store.add_text('node a.example 443 secret')
        before = self.path.read_bytes()
        with mock.patch.object(store_module.os, 'replace', side_effect=OSError('disk')):
            with self.fails('store_unwritable'):
                self.store.add_text('node b.example 443 secret')
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(servers(self.store.nodes()), ['a.example'])
        self.assertEqual([p.name for p in self.path.parent.glob('.nodes-*')], [])

    def test_a_copy_left_by_a_killed_process_is_removed(self):
        self.path.parent.mkdir()
        (self.path.parent / '.nodes-new.tmp').write_text('secret' * 1000, encoding='utf-8')
        self.store.add_text('node a.example 443 s')
        self.assertEqual(sorted(p.name for p in self.path.parent.iterdir()), ['nodes.json', 'nodes.lock'])
        self.assertEqual(servers(self.open().nodes()), ['a.example'])

    def test_a_file_that_could_not_be_read_again_is_not_written(self):
        self.store.add_text('node a.example 443 secret')
        with mock.patch.object(store_module, 'MAX_FILE', self.path.stat().st_size + 10):
            with self.fails('too_many_nodes'):
                self.store.add_text('node b.example 443 secret')
            self.assertEqual(servers(self.open().nodes()), ['a.example'])

    def test_damaged_details_do_not_take_the_nodes_along(self):
        self.store.add_text('node a.example 443 secret')
        self.store.record([dict(key=self.store.nodes()[0].key, delay=5)], network='x')
        self.store.add_subscription(SUB)
        good = json.loads(self.path.read_text(encoding='utf-8'))
        network, = good['nodes'][0]['checks']
        for change in ({'at': 'x'}, {'history': ''}, {'history': 5}, {'delay': 'x'}, {'more': 1}):
            document = json.loads(json.dumps(good))
            document['nodes'][0]['checks'][network].update(change)
            self.path.write_text(json.dumps(document), encoding='utf-8')
            with self.subTest(change):
                entry, = self.open().entries(network='x', order='best')
                self.assertEqual((entry.node.server, entry.enabled, entry.check), ('a.example', True, None))
        for change in ({'added': float('inf')}, {'checks': []}, {'owners': None}):
            document = json.loads(json.dumps(good))
            document['nodes'][0].update(change)
            self.path.write_text(json.dumps(document), encoding='utf-8')
            with self.subTest(change):
                self.assertEqual(self.open().public()['unreadable'], 1)
        for change in ({'interval': '5'}, {'failures': None}, {'attempted': 1.5}, {'userinfo': {'total': 'x'}},
                       {'name': 5}, {'id': 7}, {'url': 'http://a.example/x'}):
            document = json.loads(json.dumps(good))
            document['subscriptions'][0].update(change)
            self.path.write_text(json.dumps(document), encoding='utf-8')
            with self.subTest(change), self.fails('store_damaged'):
                self.open().public()

    def test_a_damaged_or_newer_file_is_never_overwritten(self):
        self.store.add_text('node a.example 443 secret')
        good = self.path.read_bytes()
        for raw, code in ((good[:-20], 'store_damaged'), (b'[]', 'store_damaged'),
                          (good.replace(b'"schema":1', b'"schema":2'), 'store_newer')):
            self.path.write_bytes(raw)
            with self.subTest(code):
                for action in (self.open().nodes, lambda: self.open().add_text('node b.example 443 secret')):
                    with self.fails(code):
                        action()
                self.assertEqual(self.path.read_bytes(), raw)

    def test_a_damaged_file_is_put_aside_and_its_readable_rows_stay(self):
        reference = self.store.add_subscription('https://a.example/secret')
        self.store.add_text('node a.example 443 secret\nnode b.example 443 secret\nnode c.example 443 secret')
        good = self.path.read_bytes()
        broken = json.loads(good)
        broken['subscriptions'][0]['failures'] = None
        broken['nodes'][0]['owners'] = [reference]
        for name, raw, left, subscriptions in (
                ('cut', good[:good.index(b'c.example')], ['a.example', 'b.example'], 1), ('empty', b'', [], 0),
                ('zeros', bytes(len(good)), [], 0), ('list', b'[]', [], 0),
                ('one bad row', json.dumps(broken).encode(), ['a.example', 'b.example', 'c.example'], 0)):
            with self.subTest(name):
                for old in self.path.parent.glob('nodes.damaged-*'):
                    old.unlink()
                self.path.write_bytes(raw)
                self.assertTrue(self.open().repair())
                self.assertEqual(servers(self.open().nodes()), left)
                self.assertEqual(len(self.open().subscriptions()), subscriptions)
                self.assertEqual([item.read_bytes() for item in self.path.parent.glob('nodes.damaged-*')], [raw])
                self.assertFalse(self.open().repair())
                self.open().add_text('node d.example 443 secret')

    def test_a_newer_file_is_not_repaired(self):
        self.store.add_text('node a.example 443 secret')
        raw = self.path.read_bytes().replace(b'"schema":1', b'"schema":2')
        self.path.write_bytes(raw)
        with self.fails('store_newer'):
            self.open().repair()
        self.assertEqual(self.path.read_bytes(), raw)

    def test_a_row_of_another_version_is_kept(self):
        self.store.add_text('node a.example 443 secret')
        document = json.loads(self.path.read_text(encoding='utf-8'))
        strange = dict(document['nodes'][0], options={'type': 'future', 'key': 'x'})
        document['nodes'].append(strange)
        self.path.write_text(json.dumps(document), encoding='utf-8')
        other = self.open()
        self.assertEqual((servers(other.nodes()), other.public()['unreadable']), (['a.example'], 1))
        other.add_text('node b.example 443 secret')
        self.assertIn(strange, json.loads(self.path.read_text(encoding='utf-8'))['nodes'])

    def test_parallel_writers_lose_nothing(self):
        code = ('import sys\n'
                'from proxy_workbench.unblock.nodes.store import Store\n'
                'from tests.unblock.nodes.test_unblock_sources import make\n'
                'store = Store(sys.argv[1])\n'
                'sub = store.add_subscription("https://child.example/x")\n'
                'for n in range(8): store.edit_subscription(sub, name=f"round {n}")\n')
        child = subprocess.Popen([sys.executable, '-c', code, str(self.data)], cwd=ROOT)
        errors = []

        def write(name):
            try:
                own = self.open()
                for n in range(8):
                    own.add_text(f'node {name}{n}.example 443 secret')
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=write, args=(name,)) for name in 'abc']
        for thread in threads:
            thread.start()
        while child.poll() is None:         # keep writing for as long as the other process does
            self.store.add_text('node main.example 443 secret')
        for thread in threads:
            thread.join()
        self.assertEqual((child.returncode, errors), (0, []))
        self.assertEqual(set(servers(self.open().nodes())),
                         {'main.example'} | {f'{x}{n}.example' for x in 'abc' for n in range(8)})
        self.assertEqual([row['name'] for row in self.open().subscriptions()], ['round 7'])

    def test_switching_and_removing_by_public_id(self):
        self.store.add_text('node a.example 443 s same')
        self.store.add_text('node b.example 443 s same')
        first, second = [row['id'] for row in self.store.public()['nodes']]
        self.assertEqual([n.name for n in self.store.nodes()], ['same', 'same (2)'])
        self.store.enable(first, enabled=False)
        # The label stays the same when a filter hides the first copy.
        self.assertEqual([(n.server, n.name) for n in self.store.nodes()], [('b.example', 'same (2)')])
        self.assertEqual(len(self.store.nodes(enabled=None)), 2)
        self.store.enable(first)
        self.assertEqual(self.store.remove(first), 1)
        self.assertEqual(servers(self.open().nodes()), ['b.example'])
        key = self.store.nodes()[0].key
        for wrong in (first, key[:15], key[:20], key[:16] + '0' * 48, '', None):
            with self.fails('unknown_id'):
                self.store.remove(second, wrong)
        self.assertEqual(servers(self.open().nodes()), ['b.example'])

    def test_public_list_is_replaced_and_yields_to_own_nodes(self):
        self.store.add_text('node own.example 443 s')
        self.store.save_public([make('own.example', uuid='s', source='public'), make('a.example', source='public')])
        self.assertEqual([(n.server, n.source) for n in self.open().nodes()],
                         [('own.example', 'personal'), ('a.example', 'public')])
        with mock.patch.object(store_module, 'MAX_NODES', 3):
            self.assertEqual(self.store.save_public([make(f'{x}.example', source='public') for x in 'bcde']), 2)
        self.assertEqual(servers(self.store.nodes(source='public')), ['b.example', 'c.example'])
        self.store.add_text('node b.example 443 u')         # now it is a choice of the person
        self.assertEqual(self.store.save_public([]), 0)
        self.assertEqual([(n.server, n.source) for n in self.open().nodes()],
                         [('own.example', 'personal'), ('b.example', 'personal')])

    def test_the_public_list_gives_way_to_own_nodes(self):
        public = [make(f'{x}.example', source='public') for x in 'abcd']
        with mock.patch.object(store_module, 'MAX_NODES', 4):
            self.store.save_public(public)
            self.store.add_text('node own.example 443 s')
            self.assertEqual(servers(self.store.nodes()), ['a.example', 'b.example', 'c.example', 'own.example'])
            self.store.add_subscription(SUB)
            self.assertEqual(self.refresh(lines('x.example', 'y.example'))[0].total, 2)
            self.assertEqual(servers(self.open().nodes()), ['a.example', 'own.example', 'x.example', 'y.example'])
            self.assertEqual(self.refresh(lines('1.example', '2.example', '3.example', '4.example'))[0].code,
                             'too_many_nodes')
            self.assertEqual(len(self.open().nodes()), 4)

    def test_an_incomplete_public_list_adds_to_the_saved_one(self):
        first, second = ([make(f'{x}.example', source='public') for x in names] for names in ('abc', 'cd'))
        self.store.save_public(first)
        self.assertEqual(self.store.save_public(second, replace=False), 4)
        with mock.patch.object(store_module, 'MAX_NODES', 3):       # the older entries leave first
            self.assertEqual(self.store.save_public(second, replace=False), 3)
        self.assertEqual(servers(self.open().nodes()), ['a.example', 'c.example', 'd.example'])
        self.assertEqual(self.store.save_public(second), 2)

    def test_a_removed_public_server_does_not_come_back_with_the_next_collection(self):
        lists = [make(f'{x}.example', source='public') for x in 'abc']
        self.store.save_public(lists)
        self.assertEqual(self.store.remove(lists[1].key[:16]), 1)
        again = self.open()                                 # The choice outlives the application.
        self.assertEqual(again.removed(lists), 1)
        for replace in (True, False):
            self.assertEqual(again.save_public(lists, replace=replace), 2)
            self.assertEqual(servers(again.nodes()), ['a.example', 'c.example'])
        renamed = Node('another label', lists[1].options, 'public')     # Lists rename their entries every day.
        again.save_public([renamed, lists[0]])
        self.assertEqual(servers(again.nodes()), ['a.example'])
        # Pasted by hand it is the person's own key, and the list does not claim it.
        again.add_text('node b.example 443 11111111-1111-1111-1111-111111111111')
        own = make('b.example', uuid='11111111-1111-1111-1111-111111111111', source='public')
        self.assertEqual(servers(again.nodes(source='personal')), ['b.example'])
        again.save_public([own])
        again.remove(own.key)
        self.assertEqual((again.save_public([own]), again.save_public(lists, restore=True)), (0, 3))
        self.assertEqual(self.open().removed([*lists, own]), 0)

    def test_emptying_the_public_list_is_not_a_verdict_on_its_servers(self):
        lists = [make(f'{x}.example', source='public') for x in 'abc']
        self.store.save_public(lists)
        # A server that is also the person's own does not belong to the list any more.
        self.store.add_text('node a.example 443 s')
        self.store.save_public([make('a.example', uuid='s', source='public'), *lists])
        whole = [node.key for node in self.store.nodes(source='public')]
        self.assertEqual(self.store.remove(*whole), 3)
        self.assertEqual((self.store.unwanted(), self.store.save_public(lists)), (frozenset(), 3))
        # The button that deletes what did not answer is a verdict, even when nothing answered.
        for code, back in ((None, 3), ('timeout', 0)):
            self.now += 1
            self.store.record([dict(key=node.key, delay=20, code=code if node is lists[0] else 'timeout')
                               for node in lists])
            self.store.remove(*[node.key for node in lists])
            self.assertEqual(self.store.save_public(lists), back)
        self.assertEqual(self.store.unwanted(), {node.key for node in lists})

    def test_the_memory_of_removed_servers_is_bounded_and_survives_damage(self):
        lists = [make(f'{x}.example', source='public') for x in 'abcd']
        self.store.save_public(lists)
        with mock.patch.object(store_module, 'MAX_REMOVED', 2):
            self.store.remove(*[node.key for node in lists[:3]])
        self.assertEqual(self.collected(lists), ['a.example', 'd.example'])       # The oldest is forgotten.
        document = json.loads(self.path.read_text(encoding='utf-8'))
        document['removed'] += [5, 'x', None]
        self.path.write_text(json.dumps(document), encoding='utf-8')
        self.assertEqual(self.collected(lists), ['a.example', 'd.example'])
        del document['removed']                             # A file of an earlier version.
        self.path.write_text(json.dumps(document), encoding='utf-8')
        self.assertEqual(len(self.collected(lists)), 4)

    def collected(self, lists):
        store = self.open()
        store.save_public(lists)
        return sorted(servers(store.nodes()))

    def test_checks_are_kept_per_network_without_its_name(self):
        self.store.add_text('\n'.join(f'node {x}.example 443 s' for x in 'abcd'))
        a, b, c, d = self.store.nodes()
        for number in range(25):
            self.now += 1
            self.store.record([dict(key=a.key, delay=120.4 if number >= 5 else None),
                               dict(node=b, delay=30 if number % 5 else None),
                               dict(id=c.key[:16], error='timeout'), dict(key='0' * 64, delay=1)], network='Home WiFi')
        self.assertEqual(self.store.record([types.SimpleNamespace(node=a, delay=None, code='No Such: secret')],
                                           network='Mobile'), 1)
        self.assertEqual(self.store.record([dict(key=b.key, delay=None, code='not_checked')], network='Mobile'), 0)
        raw = self.path.read_text(encoding='utf-8')
        self.assertNotIn('Home', raw)
        self.assertNotIn('Mobile', raw)
        home = {e.node.server[0]: e.check for e in self.open().entries(network='Home WiFi')}
        self.assertEqual((home['a']['ok'], home['a']['delay'], home['a']['success'], home['a']['at']),
                         (True, 120, 1.0, self.now))
        self.assertEqual((home['b']['success'], home['b']['delay']), (0.8, 30))
        self.assertEqual((home['c']['ok'], home['c']['success'], home['c']['code']), (False, 0.0, 'timeout'))
        self.assertIsNone(home['d'])
        mobile = {e.node.server[0]: e.check for e in self.store.entries(network='Mobile')}
        self.assertEqual((mobile['a']['code'], mobile['a']['delay']), ('unknown', None))
        self.assertIsNone(mobile['b'])
        best = self.store.nodes(network='Home WiFi', order='best')
        self.assertEqual([s[0] for s in servers(best)], ['a', 'b', 'd', 'c'])
        self.assertEqual([s[0] for s in servers(self.store.nodes(network='Mobile', order='best'))][-1], 'a')

    def test_only_recent_networks_are_remembered(self):
        self.store.add_text('node a.example 443 s')
        key = self.store.nodes()[0].key
        for number in range(store_module.NETWORKS + 2):
            self.now += 1
            self.store.record([dict(key=key, delay=1)], network=f'n{number}')
        self.assertIsNone(self.store.entries(network='n1')[0].check)
        self.assertIsNotNone(self.store.entries(network='n2')[0].check)


class Subscriptions(Saved):
    def setUp(self):
        super().setUp()
        self.id = self.store.add_subscription(SUB)

    def row(self):
        return self.store.subscriptions()[0]

    def test_the_address_is_a_secret(self):
        self.assertEqual(self.store.add_subscription(SUB), self.id)
        self.assertEqual((self.row()['host'], self.row()['name']), ('panel.example', 'panel.example'))
        self.refresh(RuntimeError(SUB))
        self.assertNotIn('top-secret', json.dumps(self.store.public()) + repr(self.store._load()))
        self.assertEqual(self.store.secret_url(self.id), SUB)
        for url, code in (('http://panel.example/secret', 'https_required'), ('secret', 'invalid_url')):
            with self.fails(code):
                self.store.add_subscription(url)

    def test_refresh_replaces_its_own_nodes_only(self):
        self.store.add_text('node manual.example 443 s\nnode b.example 443 b.example-secret')
        first, = self.refresh(lines('a.example', 'b.example'))
        self.assertEqual((first.state, first.added, first.removed, first.total), ('updated', 1, 0, 2))
        self.assertEqual(self.refresh(lines('a.example', 'b.example'))[0].state, 'unchanged')
        self.store.enable(next(e.node for e in self.store.entries() if e.node.server == 'a.example'), enabled=False)
        second, = self.refresh(lines('c.example', 'a.example'))
        self.assertEqual((second.added, second.removed, second.total), (1, 0, 2))
        self.assertEqual({e.node.server: (e.enabled, e.manual) for e in self.open().entries()},
                         {'manual.example': (True, True), 'b.example': (True, True), 'a.example': (False, False),
                          'c.example': (True, False)})
        third, = self.refresh(lines('c.example'))
        self.assertEqual((third.added, third.removed), (0, 1))

    def test_a_new_label_from_the_provider_is_shown(self):
        self.store.add_text('node b.example 443 s My own')
        self.refresh(b'node a.example 443 s Old\nnode b.example 443 s Old')
        result, = self.refresh(b'node a.example 443 s New\nnode b.example 443 s New')
        self.assertEqual((result.state, result.added, result.removed), ('updated', 0, 0))
        self.assertEqual([n.name for n in self.open().nodes()], ['My own', 'New'])
        other = self.store.add_subscription('https://second.example/x')
        self.refresh(b'node a.example 443 s Other', only=other)     # the first owner names it
        self.assertEqual([n.name for n in self.store.nodes()], ['My own', 'New'])

    def test_removing_the_same_subscription_twice_in_one_call(self):
        self.refresh(lines('a.example'))
        self.assertEqual(self.store.remove(self.id, self.id), 1)
        self.assertEqual(self.store.subscriptions(), ())

    def test_every_failure_keeps_the_previous_nodes(self):
        self.refresh(Fetched(lines('a.example', 'b.example'), {'Subscription-Userinfo': 'download=1; total=9'}))
        good = self.row()
        for answer, code in ((UnblockError('source_http_error', 500), 'source_http_error'),
                             (b'', 'nothing_recognized'),
                             (b'<html>sign in</html>', 'nothing_recognized'), (ValueError(SUB), 'source_failed'),
                             (b'node 127.0.0.1 1 s Expired\nnode 0.0.0.0 1 s', 'subscription_inactive')):
            self.now += 100
            with self.subTest(code):
                result, = self.refresh(answer)
                self.assertEqual((result.state, result.code, result.total), ('failed', code, 2))
                self.assertEqual(servers(self.open().nodes()), ['a.example', 'b.example'])
                self.assertEqual((self.row()['error'], self.row()['updated'], self.row()['traffic']),
                                 (code, good['updated'], good['traffic']))
        with mock.patch.object(store_module, 'MAX_NODES', 2):
            self.assertEqual(self.refresh(lines('x.example', 'y.example', 'z.example'))[0].code, 'too_many_nodes')
        self.assertEqual(servers(self.open().nodes()), ['a.example', 'b.example'])
        self.assertEqual(self.row()['failures'], 6)
        self.refresh(lines('a.example'))
        self.assertEqual((self.row()['error'], self.row()['failures']), (None, 0))

    def test_one_failing_subscription_does_not_stop_another(self):
        other = self.store.add_subscription('https://second.example/x', name='Second')
        results = self.refresh({SUB: OSError(), 'https://second.example/x': lines('a.example', 'b.example')})
        self.assertEqual([(r.id, r.state) for r in results], [(self.id, 'failed'), (other, 'updated')])
        self.refresh({SUB: lines('a.example')}, only=self.id)
        self.assertEqual(self.store.remove(other), 1)        # a.example still belongs to the first one
        self.assertEqual(servers(self.store.nodes()), ['a.example'])

    def test_traffic_expiry_title_and_interval_come_from_headers_or_comments(self):
        title = 'base64:' + base64.b64encode('Мой VPN'.encode()).decode()
        self.refresh(Fetched(lines('a.example'), {
            'subscription-userinfo': 'upload=10; download=20.0; total=100; expire=1900000000; junk=x',
            'Profile-Title': title, 'profile-update-interval': '2'}))
        row = self.row()
        self.assertEqual(row['traffic'], dict(used=30, total=100, left=70))
        self.assertEqual((row['expires'], row['name'], row['interval']), (1900000000, 'Мой VPN', 7200))
        self.store.edit_subscription(self.id, name='Mine', interval=3600)
        self.refresh(b'#profile-title: Other\n#subscription-userinfo: upload=0; download=5; total=0; expire=0\n'
                     + lines('a.example'))
        row = self.row()
        self.assertEqual((row['traffic'], row['expires']), (dict(used=5, total=None, left=None), None))
        self.assertEqual((row['name'], row['interval']), ('Mine', 3600))
        self.assertEqual(userinfo('upload=-1; total=nan; download=1e999; expire'), {})
        with self.fails('invalid_interval'):
            self.store.edit_subscription(self.id, interval=5)

    def test_due_follows_the_interval_and_backs_off_after_failures(self):
        self.store.edit_subscription(self.id, interval=3600)
        self.assertEqual(len(self.refresh(lines('a.example'), due=True)), 1)
        self.now += 3599
        self.assertEqual(self.refresh(lines('a.example'), due=True), ())
        self.now += 1
        self.assertEqual(len(self.refresh(OSError(), due=True)), 1)
        for pause in (900, 1800, 3600, 3600):
            self.now += pause - 1
            self.assertEqual(self.refresh(OSError(), due=True), ())
            self.now += 1
            self.assertEqual(len(self.refresh(OSError(), due=True)), 1)
        self.now -= 10 * 86400      # the clock was wrong and has been corrected
        self.assertEqual(len(self.refresh(OSError(), due=True)), 1)

    def test_a_disabled_subscription_is_not_downloaded_and_hides_its_nodes(self):
        self.refresh(lines('a.example'))
        self.store.enable(self.id, enabled=False)
        self.assertEqual((self.store.nodes(), self.refresh(lines('b.example'))), ((), ()))
        self.store.enable(self.id)
        self.assertEqual(servers(self.store.nodes()), ['a.example'])

    def test_a_removed_node_stays_removed(self):
        self.refresh(lines('a.example', 'b.example'))
        self.store.remove(self.store.nodes()[0])
        self.refresh(lines('a.example', 'b.example', 'c.example'))
        self.assertEqual(servers(self.store.nodes()), ['b.example', 'c.example'])
        self.refresh(lines('b.example'))        # the provider dropped it, so the mark is dropped too
        self.assertEqual(self.store._load().subscriptions[self.id].ignored, [])

    def test_removing_or_cancelling_during_a_download_changes_nothing(self):
        async def run(action):
            started, answer = asyncio.Event(), asyncio.Event()

            async def fetch(url):
                started.set()
                await answer.wait()
                return lines('late.example')

            task = asyncio.create_task(self.store.refresh(fetch))
            await started.wait()
            action(task)
            answer.set()
            return await task

        before = self.path.read_bytes()
        with self.assertRaises(asyncio.CancelledError):
            asyncio.run(run(lambda task: task.cancel()))
        self.assertEqual(self.path.read_bytes(), before)
        result, = asyncio.run(run(lambda task: self.store.remove(self.id)))
        self.assertEqual((result.state, result.code), ('failed', 'unknown_id'))
        self.assertEqual((self.store.nodes(), self.store.subscriptions()), ((), ()))

    def test_storage_errors_are_not_hidden(self):
        with mock.patch.object(store_module.os, 'replace', side_effect=OSError('disk')):
            with self.fails('store_unwritable'):
                self.refresh(lines('a.example'))

    def test_pasted_addresses_become_subscriptions(self):
        plain = 'https://two.example/sub?token=1&b=2'
        for text in (plain, 'clash://install-config?url=https%3A%2F%2Ftwo.example%2Fsub%3Ftoken%3D1%26b%3D2&name=x',
                     'sing-box://import-remote-profile?url=https%3A%2F%2Ftwo.example%2Fsub%3Ftoken%3D1%26b%3D2#My',
                     f'hiddify://import/{plain}#Name', f'happ://add/{plain}',
                     plain.replace('https', 'ssconf', 1) + '#My',
                     f'sub://{base64.urlsafe_b64encode(plain.encode()).decode()}#My',
                     f'shadowrocket://add/sub://{base64.b64encode(plain.encode()).decode().rstrip("=")}?remark=x'):
            with self.subTest(text):
                self.assertEqual(subscription_url(text), plain)
        converter = 'https://converter.example/sub?target=clash&url=https%3A%2F%2Ftwo.example%2Fsub&list=true'
        self.assertEqual(subscription_url(converter), converter)       # the converter was asked for, not its source
        for text in ('https://two.example:2096/?token=1', 'https://u:p@two.example/?abc',
                     'https://two.example/x?sni=1'):
            self.assertEqual(subscription_url(text), text)
        for text in ('https://user:pass@proxy.example:443', 'https://proxy.example:443/#name', 'sub://AAAA', 'sub://x',
                     'https://u:p@proxy.example:8443?sni=a.example&insecure=1#n', 'https://proxy.example:443/?peer=a',
                     'vless://u@a.example:443', 'http://a.example/sub', 'node a.example 443 s', '', None):
            with self.subTest(text):
                self.assertIsNone(subscription_url(text))
        result = self.store.add_text(f'node a.example 443 s\n{SUB}\nbroken\n{plain}\n{plain}')
        self.assertEqual((result.added, result.skipped), (1, (Skip(3, 'invalid_link'),)))
        self.assertEqual(result.subscriptions[0], self.id)
        self.assertEqual([row['host'] for row in self.store.subscriptions()], ['panel.example', 'two.example'])
        self.assertEqual(self.store.add_text(b'\xef\xbb\xbf' + plain.encode()).kind, 'subscription')
        self.assertEqual(self.store.add_text(f'{plain}\nbroken').skipped, ((None, 'nothing_recognized'),))

    def test_a_paste_is_saved_whole_or_not_at_all(self):
        with mock.patch.object(store_module, 'MAX_SUBSCRIPTIONS', 2), self.fails('too_many_subscriptions'):
            self.store.add_text('node a.example 443 s\nhttps://two.example/x\nhttps://three.example/x')
        self.assertEqual((self.store.nodes(), len(self.store.subscriptions())), ((), 1))


class Export(Saved):
    def setUp(self):
        super().setUp()
        self.store.save_public([
            make('a.example', uuid='11111111-1111-1111-1111-111111111111', name='Имя', source='public',
                 network='ws', **{'ws-opts': {'path': '/x', 'headers': {'Host': 'h.example'}}}),
            Node.build({'type': 'trojan', 'server': '2001:db8::1', 'port': 443, 'password': 'p@ss/#'}, 'T', 'public'),
            Node.build({'type': 'ss', 'server': 'c.example', 'port': 8388, 'cipher': 'aes-128-gcm', 'password': 'x'},
                       'S', 'public')])

    def test_links_and_base64_parse_back(self):
        from proxy_workbench.unblock.nodes import links

        def to_link(node, real=links.to_link):
            if node.kind == 'ss':
                raise UnblockError('unsupported_link')
            return real(node)

        patch = mock.patch.object(links, 'to_link', to_link)
        patch.start()
        self.addCleanup(patch.stop)
        parse_link, nodes = links.parse_link, self.store.nodes()
        result = self.store.export('links')
        self.assertEqual((result.count, result.skipped), (2, ((nodes[2].key[:16], 'unsupported_link'),)))
        self.assertNotIn('p@ss', repr(result))
        parsed = [parse_link(line) for line in result.data.decode().splitlines()]
        self.assertEqual(parsed, list(nodes[:2]))
        self.assertEqual(parsed[0].name, 'Имя')
        self.assertEqual(base64.b64decode(self.store.export('base64').data), result.data)
        self.store.enable(nodes[0], enabled=False)
        self.assertEqual(self.store.export('links').count, 1)
        with self.fails('unknown_export'):
            self.store.export('pdf')

    def test_mihomo_document_holds_every_node(self):
        result = self.store.export('mihomo')
        self.assertEqual(json.loads(result.data), {'proxies': [n.outbound() for n in self.store.nodes()]})
        self.assertEqual((result.count, result.skipped), (3, ()))

    def test_a_node_may_not_take_the_name_of_a_built_in_proxy(self):
        self.store.add_text('node x.example 443 s DIRECT\nnode y.example 443 s direct')
        names = [proxy['name'] for proxy in json.loads(self.store.export('mihomo').data)['proxies']]
        self.assertEqual((names[3][:7], len(names[3]), names[4]), ('DIRECT ', 13, 'direct'))

    @unittest.skipUnless(CORE_DATA, 'needs PROXY_WORKBENCH_TEST_CORE_DATA')
    def test_the_real_core_accepts_the_mihomo_document(self):
        from proxy_workbench.vpn.distribution import resolve_pinned
        core = resolve_pinned(Path(CORE_DATA))[0]
        self.store.save_public([make(f'{n}.example', uuid='11111111-1111-1111-1111-111111111111', name=name,
                                     source='public') for n, name in enumerate(sorted(store_module.BUILT_IN))],
                               replace=False)
        self.assertEqual(self.store.export('mihomo').count, 3 + len(store_module.BUILT_IN))
        config = self.data / 'config.json'
        config.write_bytes(self.store.export('mihomo').data)
        check = [str(core), '-t', '-d', str(self.data), '-f', str(config)]
        done = subprocess.run(check, capture_output=True, text=True, timeout=15)
        self.assertEqual(done.returncode, 0, done.stdout[-500:])
        config.write_text(json.dumps({'proxies': [{'name': 'x', 'type': 'vless', 'server': 'a.example'}]}))
        self.assertNotEqual(subprocess.run(check, capture_output=True, timeout=15).returncode, 0)


@unittest.skipUnless(importlib.util.find_spec('proxy_workbench.unblock.nodes.formats'), 'the parser is not there yet')
class RealParser(Saved):
    """The same paths with the real `formats.parse` instead of the stand-in."""

    real_parser = True

    def test_exports_come_back_as_the_same_nodes(self):
        links = 'vless://11111111-1111-1111-1111-111111111111@a.example:443?security=tls&sni=s.example#Имя\n' \
                'trojan://pass@b.example:443#B\nhttps://u:p@c.example:8443?sni=s.example&insecure=1#C\n'
        self.assertEqual(self.store.add_text(links + 'vless://broken\n').added, 3)
        self.assertEqual(self.store.subscriptions(), ())
        nodes = self.store.nodes()
        for kind in ('links', 'base64', 'mihomo'):
            with self.subTest(kind), tempfile.TemporaryDirectory() as folder:
                other = Store(folder)
                self.assertEqual(other.add_text(self.store.export(kind).data).added, 3)
                self.assertEqual([(n.key, n.name) for n in other.nodes()], [(n.key, n.name) for n in nodes])

    def test_lists_and_subscriptions(self):
        body = base64.b64encode(b'trojan://pass@93.184.216.34:443#A\ntrojan://pass@10.0.0.1:443#B\n')
        result = asyncio.run(collect(lambda url: body, consent=True, sources=sources('aa')))
        self.assertEqual([(n.server, n.source) for n in result.nodes], [('93.184.216.34', 'public')])
        self.store.add_subscription(SUB)
        self.assertEqual(self.refresh(body)[0].total, 2)
        self.assertEqual(self.refresh(b'<!doctype html><title>secret</title>')[0].code, 'nothing_recognized')


@unittest.skipUnless(CORE_DATA, 'needs PROXY_WORKBENCH_TEST_CORE_DATA')
class LiveCore(Saved):
    """The real Mihomo core between this module and servers of 127.0.0.1."""

    real_parser = True

    def setUp(self):
        super().setUp()
        self.pem = certificate(self.data)

    def ports(self, count):
        with contextlib.ExitStack() as stack:
            opened = [stack.enter_context(socket.create_server(('127.0.0.1', 0))) for _ in range(count)]
            return [item.getsockname()[1] for item in opened]

    def core(self, port, **config):
        from proxy_workbench.vpn.distribution import resolve_pinned
        folder = self.data / 'core'
        folder.mkdir(exist_ok=True)
        (folder / 'config.json').write_text(json.dumps({'allow-lan': False, 'ipv6': False, **config}), encoding='utf-8')
        log = open(folder / 'log', 'wb')
        self.addCleanup(log.close)
        process = subprocess.Popen([str(resolve_pinned(Path(CORE_DATA))[0]), '-d', str(folder), '-f',
                                    str(folder / 'config.json')], stdout=log, stderr=log)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        # The ports open before the core starts to forward, so only an answer proves that it is ready.
        site, deadline = self.serve(lambda request: (b'ready', {})), time.monotonic() + 12
        while time.monotonic() < deadline and process.poll() is None:
            if self.through(port, site) == b'ready':
                return
            time.sleep(0.05)
        self.fail((folder / 'log').read_text(encoding='utf-8')[-800:])

    @staticmethod
    def through(port, site):
        client = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        with contextlib.closing(client), contextlib.suppress(OSError, http.client.HTTPException):
            client.request('GET', f'http://127.0.0.1:{site}/')
            return client.getresponse().read()

    def serve(self, reply, tls=False):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body, headers = reply(self)
                self.send_response(200)
                for name, value in {'Content-Length': len(body), **headers}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        if tls:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(self.pem)
            server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def test_a_subscription_arrives_through_the_core_and_only_the_core_knows_its_name(self):
        seen, asked = [], []

        def reply(request):
            seen.append((request.path, request.headers['Host']))
            return gzip.compress(b'trojan://pass@a.example:443#A\n'), {
                'Content-Encoding': 'gzip', 'Subscription-Userinfo': 'upload=1; download=2; total=10'}

        site, (port,) = self.serve(reply, tls=True), self.ports(1)
        self.core(port, **{'mixed-port': port, 'mode': 'direct', 'hosts': {'panel.example': '127.0.0.1'}})
        self.store.add_subscription(f'https://panel.example:{site}/sub/top-secret')
        trust = ssl.create_default_context(cafile=self.pem)
        real = socket.getaddrinfo

        def lookup(host, *args, **options):
            asked.append(host)
            return real(host, *args, **options)

        with mock.patch.object(socket, 'getaddrinfo', lookup):
            for scheme in ('http', 'socks5'):
                fetch = fetcher(proxy=f'{scheme}://127.0.0.1:{port}', verify=trust)
                result, = asyncio.run(self.store.refresh(fetch))
                self.assertEqual((result.code, result.total), (None, 1))
        self.assertEqual(seen, [('/sub/top-secret', f'panel.example:{site}')] * 2)
        self.assertNotIn('panel.example', asked)
        self.assertEqual(self.store.subscriptions()[0]['traffic'], dict(used=3, total=10, left=7))
        self.assertNotIn(b'top-secret', (self.data / 'core' / 'log').read_bytes())

    def test_the_exported_document_carries_traffic(self):
        site = self.serve(lambda request: (b'through the node', {}))
        ss, trojan, *entries = self.ports(5)
        self.store.add_text(f'ss://{base64.b64encode(b"aes-128-gcm:right").decode()}@127.0.0.1:{ss}#SS\n'
                            f'trojan://right@127.0.0.1:{trojan}?sni=panel.example&allowInsecure=1#Дом\n'
                            f'trojan://wrong@127.0.0.1:{trojan}?sni=panel.example&allowInsecure=1#Wrong\n')
        (self.data / 'core').mkdir()
        exported = self.store.export('mihomo')
        (self.data / 'core' / 'saved.json').write_bytes(exported.data)
        names = [node.name for node in self.store.nodes()]
        self.assertEqual((exported.count, names), (3, ['SS', 'Дом', 'Wrong']))
        local, pem = {'listen': '127.0.0.1'}, self.pem.read_text(encoding='ascii')
        clients = [{'name': f'client-{n}', 'type': 'http', 'port': port, **local} for n, port in enumerate(entries)]
        self.core(entries[0], mode='rule', **{
            'proxy-providers': {'saved': {'type': 'file', 'path': './saved.json'}},
            'proxy-groups': [{'name': f'use-{n}', 'type': 'select', 'use': ['saved'], 'filter': f'^{name}$'}
                             for n, name in enumerate(names)],
            'listeners': [
                {'name': 'ss-in', 'type': 'shadowsocks', 'port': ss, 'cipher': 'aes-128-gcm', 'password': 'right',
                 **local},
                {'name': 'trojan-in', 'type': 'trojan', 'port': trojan, 'certificate': pem, 'private-key': pem,
                 'users': [{'username': 'u', 'password': 'right'}], **local}, *clients],
            'rules': [*(f'IN-NAME,client-{n},use-{n}' for n in range(3)), 'IN-NAME,ss-in,DIRECT',
                      'IN-NAME,trojan-in,DIRECT', 'MATCH,REJECT']})
        answers = [self.through(port, site) == b'through the node' for port in entries]
        self.assertEqual(answers, [True, True, False])


class RegressionTests(Case):
    real_parser = True

    def _fake_response(self, payload, encoding, chunk_size=64):
        class _Resp:
            headers = {'content-encoding': encoding}

            async def aiter_raw(self_inner):
                for offset in range(0, len(payload), chunk_size):
                    yield payload[offset:offset + chunk_size]

        return _Resp()

    def test_read_supports_raw_deflate_response(self):
        compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        raw_deflate = compressor.compress(b'node a.example 443 s1\n') + compressor.flush()
        out = asyncio.run(public_nodes._read(self._fake_response(raw_deflate, 'deflate'), 4096, bytearray()))
        self.assertEqual(bytes(out), b'node a.example 443 s1\n')

    def test_add_text_reads_utf16_subscription_url(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            for encoding in ('utf-16', 'utf-16-be'):
                with self.subTest(encoding=encoding):
                    payload = 'https://panel.example/sub/token\n'.encode(encoding)
                    if encoding == 'utf-16-be':
                        payload = b'\xfe\xff' + payload
                    added = store.add_text(payload)
                    self.assertEqual(len(added.subscriptions), 1)
                    self.assertEqual(store.secret_url(added.subscriptions[0]), 'https://panel.example/sub/token')


if __name__ == '__main__':
    unittest.main()
