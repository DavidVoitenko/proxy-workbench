"""Live 0.3.2 checks against loopback judges, proxies, mail greetings and directories. No external traffic."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import errno
from functools import partial
import gzip
from io import StringIO
import json
from pathlib import Path
import re
import signal
import socket
import sqlite3
import ssl
import sys
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.integrations.proxybroker import (
    queue as proxybroker, directories as live, selection as proxybroker_selection,
)
from proxy_workbench.proxies.checks import engine as proxytool, reputation
from proxy_workbench.proxies.sources import catalog as source_catalog
from proxy_workbench.integrations.proxybroker.queue import BrokerError
from tests.proxies.own import test_broker_serve168 as vault
from tests.integrations.proxybroker import test_broker_serve184 as desktop
from tests.support.offline_guard import offline_network

OWN, EXIT = '203.0.113.7', '198.51.100.9'
#: What the judge sees behind each kind of proxy.
REVEALS = {'High': '', 'Anonymous': 'HTTP_VIA = 1.1 squid\n', 'Transparent': f'HTTP_X_FORWARDED_FOR = {OWN}\n'}


def read_head(conn):
    data = b''
    while not data.endswith(b'\r\n\r\n'):
        block = conn.recv(1)
        if not block:
            raise ConnectionError
        data += block
    return data


def reply(body, status='200 OK'):
    body = body.encode() if isinstance(body, str) else body
    return (f'HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n').encode() + body


def echo(head, address, extra=''):
    agent = re.search(rb'(?im)^user-agent: (.*)\r$', head)[1].decode()
    return reply(f'REMOTE_ADDR = {address}\nHTTP_USER_AGENT = {agent}\n{extra}')


class Peer:
    """One loopback listener. Every accepted connection runs `handle` in its own thread."""

    def __init__(self, case, handle, sock=None, context=None):
        self.handle, self.context, self.seen, self.open = handle, context, [], []
        self.sock = sock or socket.create_server(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.address = f'127.0.0.1:{self.port}'
        threading.Thread(target=self.accept, daemon=True).start()
        case.addCleanup(self.close)

    def accept(self):
        while True:
            try:
                conn = self.sock.accept()[0]
            except TimeoutError:
                continue
            except OSError:
                return
            self.open.append(conn)
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        try:
            conn.settimeout(5)
            if self.context:
                conn = self.context.wrap_socket(conn, server_side=True)
            with conn:
                self.handle(self, conn)
        except OSError:
            pass

    def close(self):
        # shutdown wakes accept() on Linux, close does on macOS and Windows.
        for sock in (self.sock, *self.open):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()

    def lines(self):
        return [head.split(b'\r\n', 1)[0].decode() for head in self.seen]


def judge(peer, conn):
    head = read_head(conn)
    peer.seen.append(head)
    conn.sendall(echo(head, OWN))


def relay(source, target):
    try:
        while block := source.recv(65536):
            target.sendall(block)
    except OSError:
        pass


def proxy(level='High', *, smtp=None, tunnel=False, static=None):
    """An HTTP, SOCKS4 and SOCKS5 proxy with exactly the abilities a test names."""
    def handle(peer, conn):
        first = conn.recv(1, socket.MSG_PEEK)
        if first == b'\x05':
            peer.seen.append(conn.recv(3))
            conn.sendall(b'\x05\x00')
            peer.seen.append(conn.recv(10))
            conn.sendall(b'\x05\x00\x00\x01' + bytes(6))
        elif first == b'\x04':
            peer.seen.append(conn.recv(9))
            conn.sendall(b'\x00\x5a' + bytes(6))
        head = read_head(conn)
        peer.seen.append(head)
        method, target = head.split(b' ', 2)[:2]
        if method == b'CONNECT':
            port = int(target.rpartition(b':')[2])
            if port == 25 and smtp:
                conn.sendall(b'HTTP/1.1 200 OK\r\n\r\n' + smtp)
                peer.seen.append(conn.recv(100))
            elif port == 80 and tunnel:
                conn.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                head = read_head(conn)
                peer.seen.append(head)
                conn.sendall(echo(head, EXIT))
            elif port > 1024 and tunnel:
                with socket.create_connection(('127.0.0.1', port), timeout=5) as service:
                    conn.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                    back = threading.Thread(target=relay, args=(service, conn), daemon=True)
                    back.start()
                    relay(conn, service)
            else:
                conn.sendall(reply('', '403 Forbidden'))
        elif static is not None:
            conn.sendall(reply(static))
        elif level is None:
            conn.sendall(reply('', '503 Unavailable'))
        else:
            conn.sendall(echo(head, EXIT, REVEALS[level]))
    return handle


def silent(peer, conn):
    peer.seen.append(b'connected\r\n')
    conn.recv(65536)
    conn.recv(1)


def refusing(peer, conn):
    peer.seen.append(b'connected\r\n')


class Loopback(unittest.TestCase):
    """Peers and a queue reader shared by the async and command tests."""

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def peer(self, handle, **options):
        return Peer(self, handle, **options)

    def judge(self):
        peer = self.peer(judge)
        return peer, f'http://{peer.address}/azenv'

    def cli(self, *args, error=None, stdin=''):
        with (patch.object(sys, 'stdin', StringIO(stdin)), redirect_stdout(StringIO()) as out,
              redirect_stderr(StringIO()) as err):
            code = __main__.main(['proxybroker', *map(str, args)])
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual((json.loads(err.getvalue()), out.getvalue()), ({'error': error}, ''))
        return out.getvalue()


async def rows(broker, call):
    """Every delivered row, and exactly one end marker."""
    await call
    found = []
    while (row := broker.queue.get_nowait()) is not None:
        found.append(row)
    if not broker.queue.empty():
        raise AssertionError('rows after the end marker')
    return found


class LiveTypes(Loopback, unittest.IsolatedAsyncioTestCase):
    def broker(self, url, **options):
        return proxybroker.Broker(public=True, judges=[url] if type(url) is str else url, **options)

    async def test_levels_are_measured_and_an_invented_page_never_passes(self):
        page, url = self.judge()
        proxies = {level: self.peer(proxy(level)) for level in REVEALS}
        fake = self.peer(proxy(static=f'REMOTE_ADDR = {EXIT}\nHTTP_USER_AGENT = proxy-workbench\n'))
        listed = [peer.address for peer in (*proxies.values(), fake)]
        broker = self.broker(url)
        found = await rows(broker, broker.find([('HTTP', ('High', 'Anonymous'))], data=listed))
        self.assertEqual({row.port: row.types for row in found},
                         {proxies['High'].port: {'HTTP': 'High'}, proxies['Anonymous'].port: {'HTTP': 'Anonymous'}})
        for row in found:
            self.assertTrue(row.is_working)
            self.assertEqual((row.schemes, row.stat, row.error_rate), (('HTTP',), dict(requests=1, errors={}), 0))
            self.assertGreater(row.avg_resp_time, 0)
        found = await rows(broker, broker.find({'HTTP': 'Transparent'}, data=listed))
        self.assertEqual([row.port for row in found], [proxies['Transparent'].port])
        # The proxy receives the absolute form, with a marker the judge page has to repeat.
        self.assertEqual(proxies['High'].lines(), [f'GET {url} HTTP/1.1'] * 2)
        markers = {re.search(rb'(?i)user-agent: \S+ ([0-9a-f]{16})\r', head)[1]
                   for peer in (*proxies.values(), fake) for head in peer.seen}
        self.assertEqual(len(markers), 8)
        self.assertNotIn(OWN, repr(broker) + repr(vars(broker)) + repr(vars(broker._public)))
        self.assertEqual(len(page.seen), 4)  # Two direct requests before each search. Never one per proxy.

    async def test_smtp_port_is_its_own_type_and_starts_no_message(self):
        _, url = self.judge()
        self.enterContext(patch.object(live, '_resolved', AsyncMock(return_value=['192.0.2.25'])))
        good = self.peer(proxy(smtp=b'220 mx.test ESMTP\r\n'))
        busy = self.peer(proxy(smtp=b'554 no\r\n'))
        closed = self.peer(proxy())
        listed = '\n'.join(peer.address for peer in (good, busy, closed))
        broker = self.broker([url, 'smtp://mx.test'])
        row, = await rows(broker, broker.find(['CONNECT:25'], data=listed))
        self.assertEqual((row.port, row.types, row.schemes), (good.port, {'CONNECT:25': None}, ()))
        self.assertEqual(good.lines()[0], 'CONNECT mx.test:25 HTTP/1.1')
        async with asyncio.timeout(10):
            while len(good.seen) < 2:           # The farewell travels after the answer is known.
                await asyncio.sleep(.01)
        self.assertEqual(good.seen[1], b'QUIT\r\n')
        row, = await rows(broker, broker.find(['CONNECT:25', 'HTTP'], data=listed, strict=True))
        self.assertEqual((row.port, row.types), (good.port, {'HTTP': 'High', 'CONNECT:25': None}))
        self.assertEqual(str(proxybroker._output_rows([row], True)[0]).split('[')[1],
                         f'HTTP: High, CONNECT:25] 127.0.0.1:{good.port}>')
        found = await rows(broker, broker.find(['CONNECT:25', 'HTTP'], data=listed))
        self.assertEqual({row.port for row in found}, {good.port, busy.port, closed.port})
        # The release keeps SMTP judges separate. Without one the type is refused, not dropped.
        broker = self.broker(url)
        with self.assertRaisesRegex(BrokerError, '^judge_unavailable$'):
            await broker.find(['HTTP', 'CONNECT:25'], data=listed)
        self.assertIsNone(broker.queue.get_nowait())
        # A server that has not finished its greeting lists the address of a client that talks first.
        slow = self.peer(proxy(smtp=b'220-mx.test\r\n'))
        broker = self.broker('smtp://mx.test')
        row, = await rows(broker, broker.find(['CONNECT:25'], data=[slow.address]))
        self.assertEqual(row.port, slow.port)
        async with asyncio.timeout(5):
            while len(slow.seen) < 2:
                await asyncio.sleep(.01)
        self.assertEqual(slow.seen[1], b'')

    async def test_mail_host_without_an_address_is_not_a_judge(self):
        async def resolved(host):
            if host != 'mx.test':
                raise socket.gaierror(socket.EAI_NONAME, 'unknown')
            return ['192.0.2.25']

        good = self.peer(proxy(smtp=b'220 mx.test\r\n'))
        with patch.object(live, '_resolved', resolved):
            broker = self.broker(['smtp://gone.test', 'smtp://mx.test', 'smtp://gone.test:25'])
            for _ in range(6):
                self.assertEqual(len(await rows(broker, broker.find(['CONNECT:25'], data=[good.address]))), 1)
            with self.assertRaisesRegex(BrokerError, '^judge_unavailable$'):
                await self.broker('smtp://gone.test').find(['CONNECT:25'], data=[good.address])

    async def test_leaked_address_of_the_other_family_is_transparent(self):
        # One judge is reached over IPv6 and knows only that address of this device.
        six = self.peer(lambda peer, conn: conn.sendall(echo(read_head(conn), '2001:db8::7')))
        _, four = self.judge()
        leak = self.peer(proxy('Transparent'))
        url = f'http://{six.address}/'
        broker = self.broker([url, four])
        with patch.object(live.secrets, 'choice', lambda judges: next(one for one in judges if one.url == url)):
            row, = await rows(broker, broker.find(['HTTP'], data=[leak.address]))
        self.assertEqual(leak.lines(), [f'GET {url} HTTP/1.1'])
        self.assertEqual(row.types, {'HTTP': 'Transparent'})

    async def test_compressed_answer_is_never_expanded(self):
        _, url = self.judge()

        def squeezed(peer, conn):
            body = gzip.compress(echo(read_head(conn), EXIT).partition(b'\r\n\r\n')[2])
            peer.seen.append(body)
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: %d\r\n\r\n' % len(body) + body)

        peer = self.peer(squeezed)
        broker = self.broker(url)
        self.assertEqual(await rows(broker, broker.find(['HTTP'], data=[peer.address])), [])
        self.assertEqual(len(peer.seen), 1)

    async def test_unusable_judge_name_is_a_fixed_error(self):
        for url in ('http://\u2603.test/', 'http://-\u00fc.test/'):  # httpx refuses these with its own error class.
            with self.assertRaisesRegex(BrokerError, '^judge_unavailable$'):
                await self.broker(url).find(['HTTP'], data=['127.0.0.1:1'])

    async def test_missing_ipv6_skips_only_the_ipv6_entries(self):
        async def probe(search, uri, *_):
            if uri in broken:
                raise httpx.ConnectError('') from OSError(errno.EADDRNOTAVAIL, 'Cannot assign requested address')
            return 'High'

        self.enterContext(patch.object(
            live, '_verify_judge', AsyncMock(return_value=live._Judge('http://j.test/', {OWN}))))
        broker = self.broker('http://j.test/')
        listed = ['[2001:db8::1]:80', '192.0.2.1:80']
        broken = {'http://[2001:db8::1]:80'}
        with patch.object(live.PublicSearch, '_probe', probe):
            row, = await rows(broker, broker.find(['HTTP'], data=listed))
            self.assertEqual(row.uri, 'http://192.0.2.1:80')
            broken = {'http://192.0.2.1:80'}  # Without a free local port no IPv4 address can be judged.
            with self.assertRaisesRegex(BrokerError, '^local_network$'):
                await broker.find(['HTTP'], data=listed)

    async def test_socks_and_connect_80_use_their_own_handshakes(self):
        _, url = self.judge()
        peer = self.peer(proxy(tunnel=True))
        broker = self.broker(url)
        found = await rows(broker, broker.find(['SOCKS4', 'SOCKS5'], data=[peer.address]))
        self.assertEqual({row.uri: row.types for row in found}, {
            f'socks4://{peer.address}': {'SOCKS4': None}, f'socks5://{peer.address}': {'SOCKS5': None}})
        self.assertEqual({row.schemes for row in found}, {('HTTP', 'HTTPS')})
        port = int(url.split(':')[2].split('/')[0]).to_bytes(2, 'big')
        self.assertIn(b'\x04\x01' + port + socket.inet_aton('127.0.0.1') + b'\0', peer.seen)
        self.assertIn(b'\x05\x01\x00', peer.seen)
        # The judge must really listen on port 80 for this protocol.
        with self.assertRaisesRegex(BrokerError, '^judge_unavailable$'):
            await broker.find(['CONNECT:80'], data=[peer.address])
        self.assertIsNone(broker.queue.get_nowait())
        peer.seen.clear()
        verified = live._Judge('http://judge.test/', {OWN})
        with patch.object(live, '_verify_judge', AsyncMock(return_value=verified)):
            row, = await rows(broker := self.broker('http://judge.test/'),
                              broker.find(['CONNECT:80'], data=[f'http://{peer.address}']))
        self.assertEqual((row.types, row.schemes), ({'CONNECT:80': None}, ('HTTP',)))
        self.assertEqual(peer.lines(), ['CONNECT judge.test:80 HTTP/1.1', 'GET / HTTP/1.1'])

    async def test_https_requires_a_trusted_judge_certificate(self):
        from tests.network.corporate import test_corporate_ca as authority
        root = authority.issue('Temporary root')
        leaf = authority.issue('Temporary service', root, is_ca=False)
        chain = self.home / 'service.pem'
        chain.write_bytes(authority.pem(leaf) + authority.private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain)
        url = f'https://{self.peer(judge, context=context).address}/get'
        peer = self.peer(proxy(tunnel=True))
        with self.assertRaisesRegex(BrokerError, '^judge_unavailable$'):
            await self.broker(url).find(['HTTPS'], data=[peer.address])
        self.assertEqual(peer.seen, [])
        trusted = ssl.create_default_context(cadata=authority.pem(root).decode())
        with patch.object(proxytool, 'TLS', trusted):
            broker = self.broker(url, verify_ssl=True)
            row, = await rows(broker, broker.find(['HTTPS'], data=[peer.address]))
        self.assertEqual((row.types, row.schemes), ({'HTTPS': None}, ('HTTPS',)))
        self.assertEqual(peer.lines(), [f'CONNECT {url[8:-4]} HTTP/1.1'])

    async def test_only_a_timeout_is_retried_and_local_exhaustion_is_not_a_verdict(self):
        _, url = self.judge()
        stuck, broken = self.peer(silent), self.peer(refusing)
        broker = self.broker(url, max_tries=2)
        self.assertEqual(await rows(broker, broker.find(['HTTP'], data=[broken.address])), [])
        self.assertEqual(len(broken.seen), 1)
        verify = live._find_judges

        async def then_hurry(*args):
            judges = await verify(*args)
            broker._public._timeout = .15
            return judges

        with patch.object(live, '_find_judges', then_hurry):
            async with asyncio.timeout(15):
                self.assertEqual(await rows(broker, broker.find(['HTTP'], data=[stuck.address])), [])
        broker._public._timeout = 8
        for error, attempts in ((TimeoutError(), 2), (httpx.ReadTimeout(''), 2), (ValueError(), 1), (EOFError(), 1)):
            with patch.object(live.PublicSearch, '_probe', side_effect=error) as probe:
                self.assertEqual(await rows(broker, broker.find(['HTTP'], data=[stuck.address])), [])
            self.assertEqual(probe.await_count, attempts, repr(error))
        broker = self.broker(url)
        with (patch.object(live.PublicSearch, '_probe', side_effect=OSError(errno.EMFILE, 'too many files')),
              self.assertRaisesRegex(BrokerError, '^local_network$')):
            await broker.find(['HTTP'], data=[broken.address])

    async def test_a_judge_is_verified_before_any_proxy_is_contacted(self):
        peer = self.peer(proxy())
        plain = self.peer(lambda peer, conn: (read_head(conn), conn.sendall(reply(f'REMOTE_ADDR = {OWN}'))))
        # The page itself shows a proxy header that cannot be compared, so it cannot tell Anonymous from High.
        marked = self.peer(lambda peer, conn: conn.sendall(echo(read_head(conn), OWN, 'HTTP_VIA = [\n1.1 front\n]')))
        # Without this device's own address a leak could never be recognised.
        blind = self.peer(lambda peer, conn: conn.sendall(reply(read_head(conn))))
        for handle, types in ((plain, ['HTTP']), (blind, ['HTTP']), (marked, [('HTTP', 'High')])):
            with self.assertRaisesRegex(BrokerError, '^judge_unavailable$'):
                await self.broker(f'http://{handle.address}/').find(types, data=[peer.address])
        self.assertEqual(peer.seen, [])
        broker = self.broker(f'http://{marked.address}/')
        row, = await rows(broker, broker.find(['HTTP'], data=[peer.address]))
        self.assertEqual(row.types, {'HTTP': None})
        # Another judge that can tell the level is preferred, also when no level was requested.
        _, url = self.judge()
        broker = self.broker([f'http://{marked.address}/', url])
        for _ in range(6):
            row, = await rows(broker, broker.find(['HTTP'], data=[peer.address]))
            self.assertEqual(row.types, {'HTTP': 'High'})

    async def test_headers_of_the_judges_own_front_end_are_not_the_proxys(self):
        # httpbin.org answers behind a balancer that appends the peer address to X-Forwarded-For.
        front = self.peer(lambda peer, conn: conn.sendall(
            echo(read_head(conn), OWN, f'"X-Forwarded-For": "{OWN}", \n')))
        shown = f'"X-Forwarded-For": "{EXIT}"\n'
        cases = {'High': [shown],
                 'Anonymous': [f'"X-Forwarded-For": "unknown, {EXIT}"\n', f'"X-Forwarded-For": "10.0.0.1,{EXIT}"\n',
                               shown * 2, shown + '"Via": "1.1 squid"\n', shown + '"X-Real-Ip": "10.0.0.1"\n'],
                 'Transparent': [f'"X-Forwarded-For": "{OWN}, {EXIT}"\n']}
        broker = self.broker(f'http://{front.address}/')
        for level, pages in cases.items():
            for extra in pages:
                peer = self.peer(lambda peer, conn: conn.sendall(echo(read_head(conn), EXIT, extra)))
                with self.subTest(level=level, extra=extra):
                    row, = await rows(broker, broker.find(['HTTP'], data=[peer.address]))
                    self.assertEqual(row.types, {'HTTP': level})
        # One line with the whole request always differs. That is no evidence of a proxy header.
        whole = self.peer(lambda peer, conn: conn.sendall(
            reply(f'REMOTE_ADDR = {OWN}, HTTP_VIA = 1.1 front, ' + read_head(conn).decode().replace('\r\n', ', '))))
        broker = self.broker(f'http://{whole.address}/')
        with self.assertRaisesRegex(BrokerError, '^judge_unavailable$'):
            await broker.find([('HTTP', 'High')], data=[whole.address])
        self.assertIsNone(broker.queue.get_nowait())
        leak = self.peer(proxy('Transparent'))
        row, = await rows(broker, broker.find(['HTTP'], data=[leak.address]))
        self.assertEqual(row.types, {'HTTP': 'Transparent'})

    async def test_judge_check_survives_one_refused_connection_and_learns_the_ipv4_address(self):
        page, url = self.judge()
        opened, connect = [], asyncio.open_connection

        async def dial(host, port, *, family=0, **options):
            opened.append(family)
            if refuse:
                raise ConnectionRefusedError
            return await connect(host, port, family=family, **options)

        refuse = False
        with (patch.object(proxytool, 'detect_own_ips', AsyncMock(
                  side_effect=[httpx.ConnectError(''), {'2001:db8::7'}])) as detect,
              patch.object(live.asyncio, 'open_connection', dial)):
            known = await live._verify_judge(url, 'GET', 5)
        self.assertEqual((detect.await_count, opened, len(page.seen)), (2, [socket.AF_INET], 1))
        # A proxy that is reached over IPv4 leaks the second one.
        self.assertEqual(known.own, {'2001:db8::7', OWN})
        # Without IPv4 the ordinary connection still verifies the judge.
        refuse = True
        with (patch.object(proxytool, 'detect_own_ips', AsyncMock(return_value={'2001:db8::7'})),
              patch.object(live.asyncio, 'open_connection', dial)):
            self.assertIsNotNone(await live._verify_judge(url, 'GET', 5))
        self.assertEqual((len(opened), len(page.seen)), (2, 2))
        with (patch.object(proxytool, 'detect_own_ips', AsyncMock(return_value={OWN})),
              patch.object(live, '_resolved', AsyncMock(return_value=['192.0.2.1'])),
              patch.object(live, '_echo', AsyncMock(side_effect=[httpx.ConnectError(''), b'page'])) as echoed):
            self.assertIsNotNone(await live._verify_judge('https://judge.test/', 'GET', 5))
        self.assertEqual(echoed.await_count, 2)
        with patch.object(proxytool, 'detect_own_ips', AsyncMock(side_effect=httpx.ConnectError(''))) as detect:
            self.assertIsNone(await live._verify_judge(url, 'GET', 5))
        self.assertEqual(detect.await_count, 2)

    async def test_default_judges_accept_the_requested_method(self):
        asked = []

        async def verify(url, method, timeout):
            asked.append((url, method))
            return live._Judge(url, {OWN})

        with patch.object(live, '_verify_judge', verify):
            await live._find_judges({'HTTP', 'HTTPS'}, None, (), 8)
            plain, asked[:] = asked[:], []
            await live._find_judges({'HTTP', 'HTTPS'}, None, (), 8, True)
        self.assertEqual([url for url, _ in plain], [url for url in live.DEFAULT_JUDGES if url.startswith('http')])
        # httpbin.org refuses POST to /get and refuses the GET for this device's address at /post.
        self.assertEqual(asked, [(url.replace('/get?', '/anything?'), 'POST') for url, _ in plain])
        self.assertIn(('https://httpbin.org/anything?show_env', 'POST'), asked)

    async def test_dnsbl_is_asked_first_and_silence_clears_nothing(self):
        _, url = self.judge()
        peer = self.peer(proxy())
        answers = {}

        async def lookup(query, timeout):
            asked.append(query)
            answer = answers[query.partition('.127.')[0] and query.split('.', 4)[4]]
            if isinstance(answer, Exception):
                raise answer
            return answer

        listed = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.2', 0))]
        for second, passes in (([], True), (listed, False), (TimeoutError(), False)):
            asked, peer.seen[:] = [], []
            answers.update({'one.test': [], 'two.test': second})
            broker = self.broker(url)
            with patch.object(reputation, '_lookup_dnsbl', lookup):
                found = await rows(broker, broker.find(['HTTP'], data=[peer.address], dnsbl=['two.test', 'One.TEST.']))
            self.assertEqual([row.port for row in found], [peer.port] * passes)
            self.assertEqual(asked, ['1.0.0.127.one.test', '1.0.0.127.two.test'])
            self.assertEqual(bool(peer.seen), passes)

    async def test_dns_checks_never_wait_for_a_thread_inside_their_timeout(self):
        active = peak = 0

        async def lookup(query, timeout):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(.001)
            active -= 1
            return []

        self.enterContext(patch.object(
            live, '_verify_judge', AsyncMock(return_value=live._Judge('http://j.test/', {OWN}))))
        self.enterContext(patch.object(live.PublicSearch, '_probe', AsyncMock(return_value='High')))
        broker = self.broker('http://j.test/')
        with patch.object(reputation, '_lookup_dnsbl', lookup):
            found = await rows(broker, broker.find(
                ['HTTP'], data=[f'192.0.2.{last}:80' for last in range(1, 151)], dnsbl=['zone.test']))
        self.assertEqual(len(found), 150)
        self.assertGreater(peak, 1)
        # asyncio gives lookups this many threads. Waiting longer in their queue would read as a timeout.
        self.assertLess(peak, min(32, (getattr(live.os, 'process_cpu_count', live.os.cpu_count)() or 1) + 4))
        for processors, slots in ((1, 4), (4, 6), (64, 24), (None, 4)):
            with patch.object(live.os, 'process_cpu_count', lambda: processors, create=True):
                self.assertEqual(live._lookup_slots(), slots)
        broker._public._timeout = .05
        with patch.object(live, '_resolved', lambda host: asyncio.sleep(30)):
            async with asyncio.timeout(10):  # A name server that never answers holds no slot for longer.
                self.assertEqual(await rows(broker, broker.find(
                    ['HTTP'], data=['own.test:80'], dnsbl=['zone.test'])), [])

    async def test_limit_order_stop_and_reuse(self):
        _, url = self.judge()
        stuck = [self.peer(silent) for _ in range(2)]
        fast = [self.peer(proxy()) for _ in range(3)]
        broker = self.broker(url)
        # Silent entries come first by address family. A finished row does not wait for them.
        listed = [f'http://{peer.address}' for peer in (*stuck, *fast)]
        async with asyncio.timeout(15):  # Three attempts at a silent entry alone would take 24 seconds.
            found = await rows(broker, broker.find(['HTTP'], data=listed, limit=2))
        self.assertEqual(len(found), 2)
        self.assertLessEqual({row.port for row in found}, {peer.port for peer in fast})
        self.assertEqual(set(broker.unique_proxies), {(row.host, row.port) for row in found})
        task = asyncio.create_task(broker.find(['HTTP'], data=[stuck[0].address]))
        async with asyncio.timeout(15):
            while len(stuck[0].seen) < 2:
                await asyncio.sleep(.01)
            broker.stop()
            await task
        self.assertIsNone(broker.queue.get_nowait())
        self.assertTrue(broker.queue.empty())
        self.assertEqual(asyncio.all_tasks(), {asyncio.current_task()})
        self.assertEqual(broker.unique_proxies, {})

    async def test_refused_settings(self):
        for options in (dict(timeout=0), dict(max_conn=501), dict(max_tries=True), dict(judges=[]),
                        dict(judges=['smtp://user@mx.test']), dict(judges=['smtp://mx.test:26']),
                        dict(judges=['ftp://mx.test/']), dict(providers=['http://user:PRIVATE@list.test/'])):
            with self.subTest(options=options), self.assertRaisesRegex(BrokerError, '^invalid_arguments$'):
                proxybroker.Broker(public=True, **options)
        for options in (dict(file='x.json'), dict(app=object()), dict(public=1)):
            with self.assertRaisesRegex(BrokerError, '^invalid_source$'):
                proxybroker.Broker(**{'public': True} | options)
        with self.assertRaisesRegex(BrokerError, '^invalid_source$'):
            proxybroker.Broker(file='x.json', workbench_data=self.home)
        with self.assertRaisesRegex(BrokerError, '^invalid_database$'):
            proxybroker.Broker(public=True, workbench_data=self.home / 'missing')
        # Deprecated 0.3.2 names now set the real limits.
        search = proxybroker.Broker(public=True, max_concurrent_conn=7, attempts_conn=1)._public
        self.assertEqual((search._max_conn, search._max_tries), (7, 1))
        broker = proxybroker.Broker(public=True)
        for call, code in ((lambda: broker.find(), 'types_required'),
                           (lambda: broker.find(['SOCKS5H']), 'invalid_filter'),
                           (lambda: broker.find(['HTTPS', ('SOCKS5', 'High')]), 'invalid_filter'),
                           (lambda: broker.find(['HTTP'], limit=-1), 'invalid_limit'),
                           (lambda: broker.find(['HTTP'], sort='speed'), 'unsupported_mode'),
                           (lambda: broker.find(['HTTP'], dnsbl=[]), 'invalid_filter'),
                           (lambda: broker.grab(['DE'], 1, 2), 'unsupported_mode'),
                           (lambda: broker.grab(dnsbl=['zone.test']), 'unsupported_mode')):
            with self.assertRaisesRegex(BrokerError, f'^{code}$'):
                await call()
            self.assertIsNone(broker.queue.get_nowait())
            self.assertTrue(broker.queue.empty())


class Directories(Loopback, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        super().setUp()
        self.pages = {}
        self.lists = self.peer(self.page)
        # Only the location of the synthetic directory is private. Listed addresses stay public.
        self.enterContext(patch.object(proxytool, 'collect', partial(proxytool.collect, allow_private_sources=True)))

    def page(self, peer, conn):
        head = read_head(conn)
        peer.seen.append(head)
        body = self.pages.get(head.split(b' ')[1].decode())
        conn.sendall(reply('', '404 Not Found') if body is None else reply(body))

    def sources(self, *names, kind='http'):
        return [f'{kind} http://{self.lists.address}/{name}' for name in names]

    async def test_grab_reads_only_as_many_directories_as_it_needs(self):
        self.pages.update({f'/{name}': f'8.8.{index}.1:80\n8.8.{index}.2:80\n10.0.0.1:80\n'
                           for index, name in enumerate('abcdefg')})
        with patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources(*'abcdefg')):
            broker = proxybroker.Broker(public=True)
            first = await rows(broker, broker.grab(limit=4))
            self.assertEqual({line.split()[1] for line in self.lists.lines()}, {'/a', '/b', '/c'})
            every = await rows(broker, broker.grab())
        self.assertEqual(len(first), 4)
        self.assertEqual({row.uri for row in every}, {f'http://8.8.{i}.{j}:80' for i in range(7) for j in (1, 2)})
        self.assertEqual(broker._stats['selected'], 14)
        for row in first:
            # Nothing about an unchecked listing may look like a measurement.
            self.assertFalse(row.is_working)
            self.assertEqual((row.types, row.schemes, row.avg_resp_time), ({}, (), None))
            self.assertEqual({key for key, value in row.as_json().items() if value is None},
                             {'country', 'avg_resp_time', 'checked_at', 'valid_until'})

    async def test_workspace_adds_countries_and_denylist_without_writing(self):
        (self.home / 'geoip').mkdir()
        (self.home / 'geoip/dbip-country-lite.csv.gz').write_bytes(
            gzip.compress(b'8.8.1.0,8.8.1.255,DE\n8.8.2.0,8.8.2.255,NL\n'))
        (self.home / 'denylist.txt').write_text('8.8.1.9\n')
        before = sorted(path.relative_to(self.home) for path in self.home.rglob('*'))
        self.pages['/a'] = '8.8.1.1:80\n8.8.1.9:80\n8.8.2.1:80\n8.8.3.1:80\n'
        with patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources('a')) as chosen:
            broker = proxybroker.Broker(public=True, workbench_data=self.home)
            row, = await rows(broker, broker.grab(countries=['DE']))
        self.assertEqual((row.uri, row.geo.code, row.geo.name), ('http://8.8.1.1:80', 'DE', 'Germany'))
        options, = chosen.call_args.args
        self.assertEqual((options.data, options.persist_selection), (self.home, False))
        self.assertEqual(sorted(path.relative_to(self.home) for path in self.home.rglob('*')), before)

    async def test_find_checks_only_kinds_that_can_answer(self):
        self.pages.update({'/http': '8.8.1.1:80\n', '/socks': '8.8.2.1:1080\n'})
        asked = []

        async def probe(search, uri, name, judge, method):
            asked.append((uri, name, method))
            return None

        with (patch.object(proxytool, 'resolve_collect_sources',
                           return_value=[*self.sources('http'), *self.sources('socks', kind='socks5')]),
              patch.object(live, '_verify_judge', AsyncMock(return_value=live._Judge('http://j.test/', {OWN}))),
              patch.object(live.PublicSearch, '_probe', probe)):
            broker = proxybroker.Broker(public=True, judges=['http://j.test/'])
            row, = await rows(broker, broker.find(['SOCKS5'], post=True))
            self.assertEqual(asked, [('socks5://8.8.2.1:1080', 'SOCKS5', 'POST')])
            self.assertEqual(row.uri, 'socks5://8.8.2.1:1080')
            # One listed endpoint cannot be both an HTTP and a SOCKS5 proxy. Say so before any request.
            self.lists.seen.clear()
            with self.assertRaisesRegex(BrokerError, '^invalid_filter$'):
                await broker.find(['HTTP', 'SOCKS5'], strict=True)
            self.assertEqual((len(asked), self.lists.seen), (1, []))

    async def test_failed_directories_are_an_error_and_partial_failure_is_not(self):
        with patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources('gone')):
            broker = proxybroker.Broker(public=True)
            with self.assertRaisesRegex(BrokerError, '^directories_unavailable$'):
                await broker.grab()
        self.assertIsNone(broker.queue.get_nowait())
        self.pages['/a'] = '8.8.1.1:80\n'
        with patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources('gone', 'a')):
            row, = await rows(broker := proxybroker.Broker(public=True), broker.grab())
        self.assertEqual(row.host, '8.8.1.1')

    async def test_an_address_named_twice_is_checked_once(self):
        self.pages.update({'/bare': '8.8.1.1:1080 socks5://8.8.1.1:1080', '/other': 'socks5://8.8.1.1:1080'})
        probe = self.enterContext(patch.object(live.PublicSearch, '_probe', AsyncMock(return_value=None)))
        self.enterContext(patch.object(
            live, '_verify_judge', AsyncMock(return_value=live._Judge('http://j.test/', {OWN}))))
        broker = proxybroker.Broker(public=True, judges=['http://j.test/'],
                                    providers=[f'http://{self.lists.address}/{name}' for name in ('bare', 'other')])
        found = await rows(broker, broker.find(['SOCKS4', 'SOCKS5']))
        expected = ['socks4://8.8.1.1:1080', 'socks5://8.8.1.1:1080']
        self.assertEqual(sorted(row.uri for row in found), expected)
        found = await rows(broker, broker.find(['SOCKS4', 'SOCKS5'], data=['8.8.1.1:1080', 'socks5://8.8.1.1:1080']))
        self.assertEqual(sorted(row.uri for row in found), expected)
        self.assertEqual(probe.await_count, 4)
        # A denylist entry with a protocol also covers an address whose page names none.
        (self.home / 'denylist.txt').write_text('socks5://8.8.1.1:1080\n')
        broker = proxybroker.Broker(public=True, judges=['http://j.test/'], workbench_data=self.home,
                                    providers=[f'http://{self.lists.address}/bare'])
        row, = await rows(broker, broker.find(['SOCKS4', 'SOCKS5']))
        self.assertEqual(row.uri, 'socks4://8.8.1.1:1080')

    async def test_temporary_disk_failure_is_a_fixed_error(self):
        temporary = self.home / 'temporary'
        temporary.mkdir()
        with patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources('a')), \
                patch.object(live.tempfile, 'tempdir', str(temporary)):
            for name in ('open_db', 'collect'):
                for error in (sqlite3.OperationalError('disk is full'), OSError(errno.ENOSPC, 'PRIVATE')):
                    with patch.object(proxytool, name, side_effect=error):
                        with self.assertRaisesRegex(BrokerError, '^directories_unavailable$'):
                            await proxybroker.Broker(public=True).grab()
        self.assertEqual(list(temporary.iterdir()), [])

    def test_bundled_and_saved_selections(self):
        chosen = live.PublicSearch()._sources({'socks4'})
        self.assertGreater(len(chosen), 20)
        self.assertTrue(all(not item['protocols'] or 'socks4' in item['protocols'] for item in chosen))
        quick = ['quick' in item['sets'] for item in chosen]
        self.assertTrue(quick[0])
        self.assertEqual(quick, sorted(quick, reverse=True))
        settings = source_catalog.default_settings()
        settings['source_selection']['selected_ids'] = ['cur-02', 'cur-46']
        settings['source_selection']['download_disabled_ids'] = ['cur-46']
        path = self.home / 'gui-settings.json'
        path.write_text(json.dumps(settings))
        content = path.read_bytes()
        chosen = live.PublicSearch(data=self.home)._sources({'http', 'socks5'})
        self.assertEqual([item['id'] for item in chosen], ['cur-02'])
        self.assertEqual(path.read_bytes(), content)

    def test_lists_for_a_live_check_accept_every_032_shape(self):
        read = partial(proxybroker_selection._addresses, live=True)
        self.assertEqual(read([('192.0.2.1', 80, ('HTTPS', 'CONNECT:25')),
                               ('192.0.2.2', '1080', ('SOCKS4', 'SOCKS5'))]),
                         {'http://192.0.2.1:80', 'socks4://192.0.2.2:1080', 'socks5://192.0.2.2:1080'})
        self.assertEqual(read('192.0.2.1 80\n<Proxy DE 0.10s [SOCKS4, CONNECT:25] 192.0.2.3:81>\n'
                              'socks4://192.0.2.4:82\n'), {'192.0.2.1:80', '192.0.2.3:81', 'socks4://192.0.2.4:82'})
        for bad in ('socks4://user@192.0.2.4:82', 'socks4://192.0.2.4:82/path', [('192.0.2.1', 80, ('SMTP',))],
                    [('192.0.2.1', 80, ())]):
            with self.assertRaisesRegex(BrokerError, '^invalid_filter$'):
                read(bad)
        # A report of `grab --public` is easily longer than any saved selection.
        many = '\n'.join(f'192.0.{last // 250}.{last % 250}:80' for last in range(1200))
        self.assertEqual(len(read(many)), 1200)
        with (patch.object(proxybroker_selection, '_LIVE_ROWS', 1199),
              self.assertRaisesRegex(BrokerError, '^invalid_filter$')):
            read(many)
        with self.assertRaisesRegex(BrokerError, '^invalid_filter$'):
            proxybroker_selection._addresses(many)
        # A saved selection still knows no SOCKS4.
        with self.assertRaisesRegex(BrokerError, '^invalid_filter$'):
            proxybroker_selection._addresses('socks4://192.0.2.4:82')

    def test_command_grab_named_pages_and_local_filters(self):
        self.pages['/page'] = '<td>8.8.1.1</td><td>8080</td> socks5://8.8.2.1:1080 text'
        url = f'http://{self.lists.address}/page'
        out = self.cli('--provider', url, 'grab', '--public', '-f', 'text')
        self.assertEqual(set(out.splitlines()), {'http://8.8.1.1:8080', 'socks5://8.8.2.1:1080'})
        # A check tries an address from such a page as every requested kind of proxy.
        with (patch.object(live, '_verify_judge', AsyncMock(return_value=live._Judge('http://j.test/', {OWN}))),
              patch.object(live.PublicSearch, '_probe', AsyncMock(return_value=None))):
            out = self.cli('--provider', url, '--judge', 'http://j.test/', 'find', '--public',
                           '--types', 'SOCKS4', 'SOCKS5')
        self.assertEqual(set(out.splitlines()), {
            'socks4://8.8.1.1:8080', 'socks5://8.8.1.1:8080', 'socks5://8.8.2.1:1080'})
        only = self.home / 'only.txt'
        only.write_text('8.8.2.1:1080\n')
        report = self.home / 'grabbed.json'
        self.assertEqual(self.cli('grab', '--public', '--provider', url, only, '-f', 'json', '-o', report), '')
        row, = json.loads(report.read_text())
        self.assertEqual((row['host'], row['scheme'], row['checked_at']), ('8.8.2.1', 'socks5', None))
        # An unchecked report is a valid list for a live check and never saved evidence.
        self.assertEqual(proxybroker_selection._addresses(report.read_text(), live=True), {'socks5://8.8.2.1:1080'})
        with self.assertRaisesRegex(BrokerError, '^invalid_filter$'):
            proxybroker_selection._addresses(report.read_text())

    def test_command_wrapper_reports_more_than_a_saved_selection_can_hold(self):
        self.pages['/long'] = '\n'.join(f'8.8.{last // 250}.{last % 250 + 1}:80' for last in range(1200))
        script = self.home / 'old.py'
        script.write_text('from proxybroker.cli import cli\ncli(["grab"])\n')
        with patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources('long')):
            self.assertEqual(len(self.cli('run', '--public', '--confirm-owner', script).splitlines()), 1200)

    def test_sigterm_reports_the_rows_and_leaves_no_temporary_folder(self):
        temporary = self.home / 'temporary'
        temporary.mkdir()
        collect, batches = proxytool.collect, []

        async def stopped(*args, **options):
            batches.append(list(temporary.iterdir()))
            if len(batches) == 2:
                signal.raise_signal(signal.SIGTERM)
                await asyncio.sleep(30)
            return await collect(*args, **options)

        self.pages.update({f'/{name}': f'8.8.{index}.1:80\n' for index, name in enumerate('abcd')})
        before = signal.signal(signal.SIGTERM, lambda *_: self.fail('the search has not taken over SIGTERM'))
        self.addCleanup(signal.signal, signal.SIGTERM, before)
        ours = signal.getsignal(signal.SIGTERM)
        with (patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources(*'abcd')),
              patch.object(proxytool, 'collect', stopped), patch.object(live.tempfile, 'tempdir', str(temporary)),
              redirect_stdout(StringIO()) as out):
            self.assertEqual(__main__.main(['proxybroker', 'grab', '--public', '--json']), 143)
        self.assertEqual({row['host'] for row in json.loads(out.getvalue())}, {'8.8.0.1', '8.8.1.1', '8.8.2.1'})
        self.assertEqual([len(folders) for folders in batches], [1, 1])
        self.assertEqual(list(temporary.iterdir()), [])
        self.assertIs(signal.getsignal(signal.SIGTERM), ours)

    def test_closed_or_full_output(self):
        class Output(StringIO):
            def write(self, text):
                raise error

        self.pages['/a'] = '8.8.1.1:80\n8.8.1.2:80\n'
        with patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources('a')):
            for format in ('text', 'json'):
                for error, code in ((BrokenPipeError(), 0), (OSError(errno.ENOSPC, 'PRIVATE'), 2)):
                    with redirect_stdout(Output()), redirect_stderr(StringIO()) as err:
                        self.assertEqual(__main__.main(['proxybroker', 'grab', '--public', '-f', format]), code)
                    self.assertEqual(err.getvalue(), '{"error": "output_unavailable"}\n' if code else '')
        error = OSError(errno.EINVAL, 'Invalid argument')  # Windows reports a closed pipe this way.
        with patch.object(live.os, 'name', 'nt'), redirect_stdout(Output()):
            self.assertFalse(live._print('row'))
        with patch.object(live.os, 'name', 'posix'), redirect_stdout(Output()), \
                self.assertRaisesRegex(BrokerError, '^output_unavailable$'):
            live._print('row')

    async def test_legacy_report_keeps_every_live_row(self):
        self.pages['/a'] = '8.8.1.1:80\n'
        with patch.object(proxytool, 'resolve_collect_sources', return_value=self.sources('a')):
            row, = await rows(broker := proxybroker.Broker(public=True), broker.grab())
        old = replace(row, checked_at=1.0, valid_until=2.0)
        for item, kept in ((old, 1), (replace(old, _live=False), 0)):
            queue = asyncio.Queue()
            queue.put_nowait(item)
            queue.put_nowait(None)
            self.assertEqual(len(await proxybroker._legacy_rows(queue)), kept)


class Command(Loopback):
    def test_find_formats_stats_and_exact_limit(self):
        _, url = self.judge()
        good, other = self.peer(proxy()), self.peer(proxy('Transparent'))
        saved = self.home / 'list.txt'
        saved.write_text(f'{good.address}\n{other.address}\n')
        common = ['--judge', url, 'find', '--public', '--types', 'HTTP', '--data', saved]
        line = self.cli(*common, '--lvl', 'high', '--legacy-output')
        self.assertRegex(line, rf'^<Proxy \? [0-9]\.[0-9]{{2}}s \[HTTP: High\] {re.escape(good.address)}>\n$')
        self.assertEqual(self.cli(*common, '--lvl', 'High', '-f', 'txt'), good.address + '\n')
        row, = json.loads(self.cli(*common, '--lvl', 'High', '--json'))
        self.assertEqual((row['types'], row['port']), ({'HTTP': 'High'}, good.port))
        self.assertLess(row['checked_at'], row['valid_until'])
        with redirect_stderr(StringIO()):
            self.assertEqual(len(self.cli(*common, '-l', '1', '--timeout', '4', '--max-conn', '1').splitlines()), 1)
        target = self.home / 'found.json'
        self.assertEqual(self.cli(*common, '--lvl', 'High', '-f', 'json', '-o', target), '')
        # A live report is itself a list for the next search.
        self.assertEqual(self.cli('--judge', url, 'find', '--public', '--types', 'HTTP', '-i', target),
                         f'http://{good.address}\n')
        self.cli(*common, '-o', target, error='output_exists')

    def test_combinations_that_cannot_be_honoured_are_refused(self):
        for extra, error in ((['--file', 'x.json'], 'invalid_arguments'), (['--page-size', '5'], 'invalid_arguments'),
                             (['--sort', 'speed'], 'invalid_arguments'), (['--verified-types'], 'invalid_arguments'),
                             (['--limit', '-1'], 'invalid_limit'), (['--timeout', '61'], 'invalid_arguments'),
                             (['--timeout', '0'], 'invalid_arguments'),
                             (['--dnsbl', 'zone'], 'invalid_arguments'), (['--judge', 'PRIVATE'], 'invalid_arguments')):
            self.cli('find', '--public', '--types', 'HTTP', *extra, error=error)
        self.cli('find', '--public', error='types_required')
        self.cli('find', '--public', '--types', 'HTTPS', '--lvl', 'High', error='invalid_arguments')
        self.cli('grab', '--public', '-i', 'x.txt', error='invalid_arguments')
        # Without the explicit switch nothing changed for the saved-result commands.
        self.cli('find', '--types', 'HTTP', error='invalid_arguments')
        self.cli('find', '--file', 'x.json', '--timeout', '4', error='invalid_arguments')
        self.cli('find', '--file', 'x.json', '--types', 'CONNECT:25', error='invalid_filter')

    def test_unchanged_script_and_command_wrapper_search_live(self):
        _, url = self.judge()
        good = self.peer(proxy())
        script = self.home / 'old.py'
        script.write_text(f'''import asyncio
from proxybroker import Broker
from proxybroker.cli import cli
async def show(proxies):
    while True:
        proxy = await proxies.get()
        if proxy is None: break
        print('Found proxy: %s' % proxy)
proxies = asyncio.Queue()
broker = Broker(proxies, judges=[{url!r}], timeout=5, max_conn=10)
tasks = asyncio.gather(broker.find(types=[('HTTP', 'High')], data=[{good.address!r}], limit=10), show(proxies))
asyncio.get_event_loop().run_until_complete(tasks)
broker.show_stats(verbose=False)
cli(['--judge', {url!r}, 'find', '--types', 'HTTP', '--lvl', 'High', '--data', {str(self.home / "list.txt")!r}])
''')
        (self.home / 'list.txt').write_text(good.address + '\n')
        out = self.cli('run', '--public', '--confirm-owner', '--legacy-output', script).splitlines()
        self.assertRegex(out[0], rf'^Found proxy: <Proxy \? \S+ \[HTTP: High\] {re.escape(good.address)}>$')
        self.assertEqual(json.loads(out[1]), {'selected': 1})
        self.assertIn(f'[HTTP: High] {good.address}>', out[2])
        good.seen.clear()
        # Launch settings replace dead judges in an old script and can require POST for all of its checks.
        script.write_text(script.read_text().replace(url, 'http://127.0.0.1:1/'))
        self.cli('run', '--public', '--confirm-owner', '--post', '--judge', url, script)
        self.assertEqual(good.lines(), [f'POST {url} HTTP/1.1'] * 2)
        # A workspace names the country of a script's results and keeps its denylist in force.
        (self.home / 'geoip').mkdir()
        (self.home / 'geoip/dbip-country-lite.csv.gz').write_bytes(gzip.compress(b'127.0.0.0,127.0.0.255,DE\n'))
        launch = ['run', '--public', '--confirm-owner', '--legacy-output', '--workbench-data', self.home,
                  '--judge', url]
        self.assertIn('<Proxy DE ', self.cli(*launch, script))
        (self.home / 'denylist.txt').write_text('127.0.0.1\n')
        good.seen.clear()
        self.assertEqual(self.cli(*launch, script), '{"selected": 0}\n')
        self.assertEqual(good.seen, [])
        self.cli('run', '--file', 'x.json', '--confirm-owner', '--workbench-data', self.home, script,
                 error='invalid_arguments')
        self.cli('run', '--public', script, error='invalid_arguments')
        self.cli('run', '--public', '--confirm-owner', '--sort', 'speed', script, error='unsupported_mode')
        self.assertNotIn('proxybroker', sys.modules)

    def test_serve_and_find_options_reach_completion(self):
        from proxy_workbench.cli import completion
        flags = {}
        parser = proxybroker._parser()
        for name, command in parser._subparsers._group_actions[0].choices.items():
            flags[name] = {flag for action in command._actions for flag in action.option_strings}
        self.assertLessEqual({'--lvl', '--level', '--dnsbl'}, flags['serve'])
        for name in ('find', 'grab', 'run'):
            self.assertIn('--public', flags[name])
        self.assertTrue(callable(completion.main))


class ServeAccount(Loopback):
    """The encrypted-file command. The account upstream is the same scripted peer."""

    select_account = vault.Serve.setUp
    free_port = staticmethod(vault.Serve.free_port)
    command = vault.Serve.command

    def setUp(self):
        self.select_account()
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        # A private listener never forwards to a local address, so the judge has a public name.
        self.url = 'http://judge.test/azenv'
        self.verify = self.enterContext(patch.object(
            live, '_verify_judge', AsyncMock(return_value=live._Judge(self.url, {OWN}))))

    def account(self, level='High', **options):
        self.proxy = Peer(self, proxy(level, **options), sock=self.upstream)
        return self.proxy

    def serve(self, *args, error=None, before=()):
        with patch.object(self, 'args', ['proxybroker', *before, *self.args[1:]]):
            return self.command(*self.select, '--types', 'HTTP', '--port', str(self.port), '--seconds', '1',
                                '--json', *args, error=error)

    def spent(self):
        desk = personal.PersonalDesk(self.data, file_only=True)
        try:
            desk.handle('vault-unlock', dict(password=vault.PASSWORD))
            item, = desk._items()
            return item['traffic_bytes']
        finally:
            desk.close()

    def test_measured_level_then_the_ordinary_listener(self):
        peer = self.account()
        with patch.object(reputation, '_lookup_dnsbl', AsyncMock(return_value=[])) as lookup:
            result = self.serve('--lvl', 'High', 'Anonymous', '--dnsbl', 'zone.test', before=['--judge', self.url])
        self.assertEqual(result, dict(address=f'http://127.0.0.1:{self.port}', seconds=1))
        self.assertEqual([call.args[0] for call in lookup.call_args_list], ['1.0.0.127.zone.test'])
        head, = peer.seen  # One request, sent with the account's own login.
        self.assertTrue(head.startswith(f'GET {self.url} HTTP/1.1\r\n'.encode()))
        self.assertIn(b'proxy-authorization: basic ', head.lower())
        self.verify.assert_awaited_once_with(self.url, 'GET', 8)
        self.assertGreater(self.spent(), len(head))

    def test_another_level_or_no_proof_opens_no_port(self):
        self.account('Transparent')
        with patch.object(live.AccountScreen, 'run', autospec=True, side_effect=live.AccountScreen.run) as run, \
                patch.object(personal.PersonalDesk, '_open_listener', autospec=True,
                             side_effect=personal.PersonalDesk._open_listener) as opened:
            self.serve('--lvl', 'High', error='account_filter_mismatch', before=['--judge', self.url])
        run.assert_called_once()
        call, = opened.call_args_list
        self.assertEqual(call.kwargs, {'protected': True})  # Never the requested public port.
        with socket.socket() as sock:
            self.assertNotEqual(sock.connect_ex(('127.0.0.1', self.port)), 0)
        self.assertGreater(self.spent(), 0)
        self.proxy.handle = proxy(static='REMOTE_ADDR = 198.51.100.9')
        self.serve('--lvl', 'High', error='level_unconfirmed', before=['--judge', self.url])
        self.proxy.seen.clear()
        self.verify.return_value = None
        self.serve('--lvl', 'High', error='judge_unavailable', before=['--judge', self.url])
        self.assertEqual(self.proxy.seen, [])

    def test_listed_or_unanswered_address_never_uses_the_account(self):
        peer = self.account()
        listed = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.2', 0))]
        for answer, error in ((dict(return_value=listed), 'account_filter_mismatch'),
                              (dict(side_effect=TimeoutError), 'dnsbl_unconfirmed')):
            with patch.object(reputation, '_lookup_dnsbl', AsyncMock(**answer)):
                self.serve('--dnsbl', 'zone.test', '--lvl', 'High', before=['--judge', self.url], error=error)
        self.assertEqual(peer.seen, [])
        self.verify.assert_not_awaited()

    def test_options_that_the_screen_cannot_cover(self):
        for args, before in ((['--lvl', 'High', '--confirm-preflight', 'a' * 64], ()), (['--dnsbl', 'zone'], ()),
                             (['--dnsbl', 'zone.test'], ['--judge', self.url]), ([], ['--judge', self.url]),
                             (['--lvl', 'High'], ['--judge', 'https://judge.test/']), (['--lvl', 'elite'], ()),
                             (['--dnsbl', 'zone.test', '--dns-profile', 'a', 'b'], ())):
            with self.subTest(args=args):
                self.serve(*args, error='invalid_arguments', before=before)
        self.command(*self.select, '--types', 'SOCKS5', '--lvl', 'High', error='invalid_arguments')
        self.command('--list-accounts', '--dnsbl', 'zone.test', error='invalid_arguments')
        # A SOCKS account has no HTTP level, even when SOCKS5 is an accepted alternative.
        screen = live.AccountScreen({'High'})
        self.assertEqual([screen.accepts(f'{scheme}://192.0.2.1:80') for scheme in ('http', 'https', 'socks5')],
                         [True, True, False])


class ServeDesktop(Loopback, unittest.IsolatedAsyncioTestCase):
    """Broker.serve on a listener that Desktop already runs."""

    add, check, connect = (getattr(desktop.ScopedServe, name) for name in ('add', 'check', 'connect'))
    scope, marker = desktop.ScopedServe.scope, desktop.ScopedServe.marker

    def setUp(self):
        desktop.ScopedServe.setUp(self)
        self.url = 'http://judge.test/azenv'
        self.enterContext(patch.object(
            live, '_verify_judge', AsyncMock(return_value=live._Judge(self.url, {OWN}))))

    async def test_lease_is_published_only_after_the_measurement(self):
        peer = Peer(self, proxy('Anonymous'), sock=self.upstream)
        with self.scope() as module, patch.object(reputation, '_lookup_dnsbl', AsyncMock(return_value=[])) as lookup:
            broker = module.Broker(self.queue)
            task = asyncio.create_task(broker.serve(types=[('HTTP', ('Anonymous', 'High'))], judges=[self.url],
                                                    dnsbl=['zone.test'], seconds=10))
            lease = await asyncio.wait_for(self.queue.get(), 15)
            self.queue.task_done()
            self.assertTrue(lease.active)
            self.assertEqual((len(peer.seen), lookup.await_count), (1, 1))
            broker.stop()
            self.assertEqual(await asyncio.wait_for(task, 3), 'stopped')
            await self.marker()
            for options, error in ((dict(types={'HTTP': 'High'}, judges=[self.url]), 'account_filter_mismatch'),
                                   (dict(types=['HTTP'], judges=[self.url]), 'unsupported_mode'),
                                   (dict(dnsbl=[]), 'unsupported_mode'),
                                   (dict(types=[('HTTPS', 'High')]), 'invalid_filter')):
                with self.subTest(options=options), self.assertRaisesRegex(module.BrokerError, f'^{error}$'):
                    await broker.serve(**options)
                await self.marker()
        self.assertTrue(self.listener.server.is_serving())

    async def test_stop_interrupts_a_silent_measurement(self):
        peer = Peer(self, silent, sock=self.upstream)
        with self.scope() as module:
            broker = module.Broker(self.queue)
            task = asyncio.create_task(broker.serve(types=[('HTTP', 'High')], judges=[self.url], seconds=30))
            async with asyncio.timeout(15):
                while not peer.seen:
                    await asyncio.sleep(.01)
            async with asyncio.timeout(5):  # The judge itself would be given eight seconds.
                broker.stop()
                self.assertEqual(await task, 'stopped')
            await self.marker()


if __name__ == '__main__':
    unittest.main()
