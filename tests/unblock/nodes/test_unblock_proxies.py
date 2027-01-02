"""Found and own proxies, and the sites a person needs: checked first, connected only then, and watched."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import socket
import ssl
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from proxy_workbench.web import app as gui
from proxy_workbench.base import paths
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.connection import controller, runtime
from proxy_workbench.unblock.nodes import formats, proxy_check
from proxy_workbench.unblock.service import service, proxies as service_proxies, sites as service_sites
from proxy_workbench.unblock.diagnosis.diagnose_net import HTTP, Visit
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_unblock_service import link, until


SITE = 'needed.test'
NAMES = (SITE, 'other.test', 'check.test')


def certificate(*names):
    """(certificate, key) of all sites of the lab, signed by itself."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'lab')])
    now = datetime.now(timezone.utc)
    built = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
             .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
             .not_valid_after(now + timedelta(days=30))
             .add_extension(x509.SubjectAlternativeName([x509.DNSName('*.test'), *map(x509.DNSName, NAMES)]), False)
             .add_extension(x509.BasicConstraints(ca=True, path_length=None), True).sign(key, hashes.SHA256()))
    return (built.public_bytes(serialization.Encoding.PEM).decode(), key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode())


class Lab:
    """HTTP and SOCKS5 proxies of strangers, and the sites behind them. Every name leads to this computer."""

    def __init__(self, folder):
        self.hits, self.mode, self._open, self._servers = {}, {}, set(), {}
        real, forged = certificate(), certificate()
        self.root = real[0]
        for name, pair in (('real', real), ('forged', forged)):
            (folder / name).write_text(''.join(pair))
        self.folder, self.loop = folder, asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self._thread.start()
        self.ports = self.run(self._sites())

    def run(self, work):
        return asyncio.run_coroutine_threadsafe(work, self.loop).result(10)

    async def _sites(self):
        ports = {}
        for name in ('real', 'forged'):
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(self.folder / name)
            found = await asyncio.start_server(self._site, '127.0.0.1', 0, ssl=context)
            self._servers[name] = found
            ports[name] = found.sockets[0].getsockname()[1]
        return ports

    async def _site(self, reader, writer):
        with suppress(OSError, EOFError, asyncio.LimitOverrunError):
            while True:
                head = await reader.readuntil(b'\r\n\r\n')
                method, path = head.split()[:2]
                body = b'' if path == b'/generate_204' else b'the target'
                writer.write(b'HTTP/1.1 %s\r\nContent-Length: %d\r\n\r\n' % (b'200 OK' if body else b'204 No Content',
                                                                             len(body)) + (body if method == b'GET' else b''))
                await writer.drain()
        writer.close()

    async def _pipe(self, reader, writer, passed, limit=None):
        with suppress(OSError):
            while data := await reader.read(4096):
                passed.append(len(data))
                if limit and sum(passed) > limit:
                    await asyncio.sleep(60)     # The freeze after 16-20 KB: nothing comes and nothing is closed.
                writer.write(data)
                await writer.drain()
        writer.close()

    async def _through(self, name, target, reader, writer):
        self.hits.setdefault(name, []).append(target)
        mode = self.mode.get((name, target), self.mode.get(name))
        if mode == 'refuse':
            return writer.close()
        there, back = await asyncio.open_connection('127.0.0.1', self.ports['forged' if mode == 'forge' else 'real'])
        limit, passed = 17_000 if mode == 'freeze' else None, []         # Both directions count.
        await asyncio.gather(self._pipe(reader, back, passed, limit), self._pipe(there, writer, passed, limit))

    async def _http(self, name, reader, writer):
        head = await reader.readuntil(b'\r\n\r\n')
        if not head.startswith(b'CONNECT '):
            writer.write(b'HTTP/1.1 405 Not Allowed\r\nContent-Length: 0\r\n\r\n')
            return writer.close()
        writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
        await self._through(name, head.split()[1].decode().partition(':')[0], reader, writer)

    async def _socks(self, name, reader, writer):
        version, count = await reader.readexactly(2)
        if version != 5:
            return writer.close()
        await reader.readexactly(count)
        writer.write(b'\5\0')
        kind = (await reader.readexactly(4))[3]
        size = {1: 4, 4: 16}.get(kind) or (await reader.readexactly(1))[0]
        target = await reader.readexactly(size)
        await reader.readexactly(2)
        writer.write(b'\5\0\0\1\0\0\0\0\0\0')
        await self._through(name, target.decode() if kind == 3 else 'address', reader, writer)

    def proxy(self, name, kind, port=0):
        async def serve(reader, writer):
            self._open.add((name, writer))
            with suppress(OSError, EOFError, ValueError, asyncio.LimitOverrunError):
                await {'http': self._http, 'socks5': self._socks}[kind](name, reader, writer)

        async def start():
            return await asyncio.start_server(serve, '127.0.0.1', port)
        found = self._servers[name] = self.run(start())
        return f'{kind}://127.0.0.1:{found.sockets[0].getsockname()[1]}'

    def kill(self, name):
        async def stop():
            self._servers.pop(name).close()
            for owner, writer in list(self._open):
                if owner == name:
                    writer.transport.abort()
        self.run(stop())

    def close(self):
        async def stop():
            for found in self._servers.values():
                found.close()
            for _, writer in self._open:
                writer.transport.abort()
            rest = asyncio.all_tasks() - {asyncio.current_task()}
            for task in rest:
                task.cancel()
            await asyncio.gather(*rest, return_exceptions=True)
        self.run(stop())
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(10)
        self.loop.close()


def page(**fields):
    return Visit('ok', 'ok', HTTP(**{'status': 200, 'size': 20_000, 'outcome': 'sample', **fields}))


class PlainTests(unittest.TestCase):
    def test_the_forms_people_paste(self):
        for text, wanted in (
                ('1.2.3.4:8080', ('1.2.3.4', 8080, None, None)), ('p.example.org:1080', ('p.example.org', 1080, None, None)),
                ('1.2.3.4:8080:bob:se:cr@et', ('1.2.3.4', 8080, 'bob', 'se:cr@et')),
                ('bob:p@ss:w@rd@1.2.3.4:99', ('1.2.3.4', 99, 'bob', 'p@ss:w@rd')),
                ('[2001:db8::1]:1080:u:p', ('2001:db8::1', 1080, 'u', 'p')),
                ('1.2.3.4:80:user:p@h.example.org:99', ('1.2.3.4', 80, 'user', 'p@h.example.org:99'))):
            found = formats.plain(text)
            self.assertEqual((found.host, found.port, found.username, found.password), wanted, text)
        self.assertNotIn('se:cr@et', repr(formats.plain('1.2.3.4:8080:bob:se:cr@et')))

    def test_ordinary_text_is_not_a_proxy(self):
        for text in ('12:30', 'note: 5', 'v1.2:80', '300.1.1.1:80', '1.2.3.4:99999', '1.2.3.4:0',
                     'Meet at 12:30', 'see example.org:80 there', 'https://a.example/list', 'a@b.example:22', 'key:value', ''):
            self.assertIsNone(formats.plain(text), text)
        with self.assertRaisesRegex(UnblockError, 'ipv6_brackets'):
            formats.plain('2001:db8::1:1080')

    def test_other_lines_keep_their_numbers(self):
        rows, skipped, rest = formats.split_plain('hello\r\n1.2.3.4:80\nss://x\nsocks4://h.example.org:99')
        self.assertEqual(([row.line for row in rows], [(row.line, row.code) for row in skipped], rest),
                         ([2], [(4, 'socks4_unsupported')], 'hello\n\nss://x\n'))

    def test_a_proxy_asks_for_a_login_that_nobody_offered(self):
        near, far = socket.socketpair()
        with near, far:
            far.sendall(b'\5\2')
            self.assertEqual(proxy_check._socks5(near, None, None), 'proxy_login_needed')

    def test_one_proxy_in_json_with_other_names_of_the_port(self):
        for text, expected in (
                ('{"IP": "1.2.3.4", "Port": 8080, "Login": "bob", "Password": "word"}', [(None, 8080, 'bob')]),
                ('{"host": "1.2.3.4", "http_port": 8080, "socks5_port": "1080", "user": "bob", "pass": "word"}',
                 [('http', 8080, 'bob'), ('socks5', 1080, 'bob')]),
                ('{"proxy": {"ip": "1.2.3.4", "port": 80}}', [(None, 80, None)]),
                ('{"http": "1.2.3.4:8080"}', [(None, 8080, None)]),
                ('{"server": "http://bob:word@1.2.3.4:8080"}', [])):
            with self.subTest(text=text):
                rows, skipped, _ = formats.split_plain(text)
                self.assertEqual(([(row.kind, row.port, row.username) for row in rows], skipped), (expected, []))
                self.assertEqual({row.host for row in rows}, {'1.2.3.4'} if expected else set())


class SpellingTests(base.Case):
    """What sellers and friends really send. The kind is found by the proxy itself, here always `socks5`."""

    def pasted(self, text):
        with mock.patch.object(proxy_check, 'kind_of', lambda row, likely=None: 'socks5'):
            reply = self.ok('add', text=text)
            until(lambda: all(row['state'] != 'running' for row in self.ok('state')['jobs']))
        nodes = [entry.node.options for entry, _ in self.service.entries()]
        self.service.store.remove(*[public['id'] for _, public in self.service.entries()])
        return [(row['type'], row['server'], row['port'], row.get('username'), row.get('password')) for row in nodes], reply

    def test_every_usual_spelling_becomes_the_same_proxy(self):
        for text in (
                '1.2.3.4:80:bob:word', 'bob:word@1.2.3.4:80', '1.2.3.4:80@bob:word', 'bob:word:1.2.3.4:80',
                '1.2.3.4 80 bob word', '1.2.3.4\t80\tbob\tword', '1.2.3.4;80;bob;word', '1.2.3.4,80,bob,word',
                '1.2.3.4|80|bob|word', '1.2.3.4:80 bob:word', '1.2.3.4:80;bob;word', '1.2.3.4:80/bob:word',
                '1.2.3.4 : 80 : bob : word', '"1.2.3.4:80:bob:word"', '1. 1.2.3.4:80:bob:word', '1.2.3.4:80:bob:word # home',
                '1.2.3.4:80:bob:word[https://change.test/key]', 'socks5://1.2.3.4:80:bob:word', 'SOCKS5 1.2.3.4:80:bob:word',
                '1.2.3.4:80:bob:word:socks5', 'tg://socks?server=1.2.3.4&port=80&user=bob&pass=word',
                'https://t.me/socks?server=1.2.3.4&port=80&user=bob&pass=word',
                '1.2.3.4\n80\nbob\nword', '1.2.3.4:80\nbob\nword', '1.2.3.4:80\nbob:word',
                'IP: 1.2.3.4\nPort: 80\nLogin: bob\nPassword: word', 'Host: 1.2.3.4 Port: 80 User: bob Pass: word',
                'Адрес: 1.2.3.4\nПорт: 80\nЛогин: bob\nПароль: word\nТип: SOCKS5',
                'Прокси: 1.2.3.4:80\nЛогин: bob\nПароль: word', '{"ip": "1.2.3.4", "port": "80", "login": "bob", "password": "word"}',
                'Ваш прокси 1.2.3.4:80:bob:word работает до 1.1.2027',
                '1.2.3.4:80\nЛогин: bob\nПароль: word', 'Ваш прокси\n\nsocks5://1.2.3.4:80\nlogin: bob\npassword: word\nСпасибо!',
                'Login: bob\nPassword: word\n1.2.3.4:80', 'user: bob\npass: word\nip: 1.2.3.4\nport: 80',
                'Прокси 1.2.3.4:80 логин: bob пароль: word', '1.2.3.4:80\nЛогин bob\nПароль word',
                'IP 1.2.3.4\nPort 80\nLogin bob\nPassword word', 'IP: 1.2.3.4\nPort: 80\nHost: Germany\nLogin: bob\nPassword: word',
                'ip:1.2.3.4,port:80,login:bob,password:word'):
            nodes, reply = self.pasted(text)
            self.assertEqual((nodes, reply['skipped'], reply['subscriptions']),
                             ([('socks5', '1.2.3.4', 80, 'bob', 'word')], [], []), text)

    def test_a_kind_in_the_text_is_not_asked(self):
        for text in ('http://1.2.3.4:80:bob:word', 'HTTP 1.2.3.4 80 bob word', '1.2.3.4:80:bob:word:http',
                     'curl -x http://bob:word@1.2.3.4:80 https://example.test', 'Прокси: http://bob:word@1.2.3.4:80'):
            nodes, reply = self.pasted(text)
            self.assertEqual((nodes, reply['detecting'], reply['added']),
                             ([('http', '1.2.3.4', 80, 'bob', 'word')], None, 1), text)
        nodes, _ = self.pasted('IP: 1.2.3.4\nПорт HTTP/HTTPS: 80\nПорт SOCKS5: 81\nЛогин: bob\nПароль: word')
        self.assertEqual(sorted(nodes), [('http', '1.2.3.4', 80, 'bob', 'word'), ('socks5', '1.2.3.4', 81, 'bob', 'word')])

    def test_the_page_takes_a_link_of_telegram_for_a_subscription(self):
        with mock.patch.object(self.service, 'fetch', side_effect=AssertionError('nobody is asked')):
            row = self.job('subscribe', url='https://t.me/socks?server=1.2.3.4&port=80&user=bob&pass=word')
            self.assertEqual(row['result'], dict(id=None, added=1, total=1))
            self.assertEqual(self.job('subscribe', url='https://t.me/proxy?server=1.2.3.4&port=443&secret=ab')['code'],
                             'telegram_proxy')
        state = self.ok('state')
        self.assertEqual(([node['kind'] for node in state['nodes']], state['subscriptions']), (['socks5'], []))

    def test_an_unclear_kind_names_all_lines_of_the_proxy(self):
        with mock.patch.object(proxy_check, 'kind_of', lambda row, likely=None: None):
            reply = self.ok('add', text='\nIP: 1.2.3.4\nPort: 80\nLogin: bob\nPassword: word')
            row = until(lambda: next((row for row in self.ok('state')['jobs'] if row['id'] == reply['detecting']
                                      and row['state'] != 'running'), None))
        self.assertEqual(row['result']['unknown'], [dict(line=2, last=5, code='proxy_kind_needed')])

    def test_two_cards_are_two_proxies(self):
        nodes, _ = self.pasted('IP: 1.2.3.4\nPort: 80\nLogin: bob\nPassword: word\n\nIP: 1.2.3.5\nPort: 81\nLogin: eve\nPassword: more')
        self.assertEqual(nodes, [('socks5', '1.2.3.4', 80, 'bob', 'word'), ('socks5', '1.2.3.5', 81, 'eve', 'more')])

        for text in ('1.2.3.4:80\nbob:word\n\n1.2.3.5:81\neve:more', '1.2.3.4:80\nLogin: bob\nPassword: word\n1.2.3.5:81\nLogin: eve\nPassword: more',
                     'Login: bob\nPassword: word\n1.2.3.4:80\n\nLogin: eve\nPassword: more\n1.2.3.5:81'):
            self.assertEqual(self.pasted(text)[0], nodes, text)

    def test_a_password_is_kept_whole(self):
        for text, word in (('IP: 1.2.3.4\nPort: 80\nLogin: bob\nPassword: wo,rd;x', 'wo,rd;x'), ('1.2.3.4:80 bob wo:rd', 'wo:rd'),
                           ('{"ip": "1.2.3.4", "port": 80, "login": "bob", "password": "wo, r\'d"}', "wo, r'd"),
                           ('IP: 1.2.3.4; Port: 80; Login: bob; Password: wo"rd;', 'wo"rd'), ('1.2.3.4:80;bob;wo:rd', 'wo:rd')):
            self.assertEqual(self.pasted(text)[0], [('socks5', '1.2.3.4', 80, 'bob', word)], text)

    def test_keys_stay_beside_a_card(self):
        nodes, reply = self.pasted(link('One') + '\n\n1.2.3.4:80\nLogin: bob\nPassword: word')
        self.assertEqual((sorted(node[0] for node in nodes), nodes[-1][3:], reply['skipped']), (['socks5', 'ss'], ('bob', 'word'), []))

    def test_a_long_text_does_not_hold_the_application(self):
        cards = ''.join(f'IP: 1.2.{i // 250}.{i % 250}\nPort: 80\nLogin: b\nPassword: w\n' for i in range(8000))
        begin = time.monotonic()
        for text in ('a' + ' ' * 60000 + 'b', 'password' + '\t' * 60000, 'port' + ' ' * 60000 + '(', cards):
            formats.split_plain(text)
        self.assertLess(time.monotonic() - begin, 5)

    def test_a_row_of_a_public_list_has_no_login(self):
        self.assertEqual(self.pasted('1.2.3.4 80 US elite 120ms')[0], [('socks5', '1.2.3.4', 80, None, None)])

    def test_keys_beside_proxies_and_what_cannot_work(self):
        nodes, reply = self.pasted('the key\n' + link('One') + '\n1.2.3.4;80;bob;word')
        self.assertEqual(([node[0] for node in nodes], reply['skipped']), (['ss', 'socks5'], [dict(line=1, code='not_a_link')]))
        for text, code in (('socks4://1.2.3.4:80', 'socks4_unsupported'),
                           ('https://t.me/proxy?server=1.2.3.4&port=443&secret=ab', 'telegram_proxy')):
            nodes, reply = self.pasted(text)
            self.assertEqual((nodes, [row['code'] for row in reply['skipped']], reply['subscriptions']),
                             ([], [code], []), text)
        for text in ('hello world', 'Meet at 12:30, room 5', 'server: 1.2.3.4\nport: 443\ntype: ss\npassword: x',
                     'type: ss\nserver: 1.2.3.4\nport: 443\npassword: x', 'Server: 1.2.3.4\nPort: 443\nPassword: x\nMethod: aes-256-gcm',
                     'login: bob\npassword: word', '1.2.3.4:80:bob:'):
            self.assertEqual(self.act('add', text=text)['reason'], 'nothing_recognized', text)


class JudgeTests(unittest.TestCase):
    def test_what_counts_as_open(self):
        for visit, code in ((page(), None), (page(outcome='complete', status=404), None),
                            (Visit('timeout'), 'site_unreachable'), (Visit('ok', 'reset'), 'site_unreachable'),
                            (Visit('ok', 'untrusted'), 'tls_intercepted'), (Visit('ok', 'mismatch'), 'tls_intercepted'),
                            (page(status=0), 'site_unreachable'), (page(block_page=True), 'block_page'),
                            (page(captcha=True), 'site_captcha'), (page(status=403), 'site_refused'),
                            (page(status=451), 'site_refused'), (page(status=429), 'site_rate_limited'),
                            (page(status=503), 'site_error'), (page(outcome='stalled'), 'throttled'),
                            (page(outcome='truncated'), 'throttled')):
            self.assertEqual(service_sites.judge(visit), code, visit)

    def test_names_of_sites(self):
        self.assertEqual(service_sites.clean([' https://WWW.Example.org/a?b ', 'www.example.org:443', 'x.test']),
                         ['www.example.org', 'x.test'])
        for text, code in (('localhost', 'invalid_domain'), ('1.2.3.4', 'invalid_domain'), ('a b', 'invalid_server')):
            with self.assertRaisesRegex(UnblockError, code):
                service_sites.clean([text])
        with self.assertRaisesRegex(UnblockError, 'too_many_sites'):
            service_sites.clean([f'n{number}.test' for number in range(9)])


class PastedTests(base.Case):
    def setUp(self):
        super().setUp()
        self.lab = Lab(self.data)
        self.addCleanup(self.lab.close)

    def test_the_kind_is_asked_from_the_proxy_itself(self):
        async def mute(reader, writer):
            await reader.read(1)
            writer.close()
        silent = self.lab.run(asyncio.wait_for(asyncio.start_server(mute, '127.0.0.1', 0), 5))
        self.lab._servers['mute'] = silent
        with socket.socket() as closed:
            closed.bind(('127.0.0.1', 0))
            rows = [self.lab.proxy('one', 'http'), self.lab.proxy('two', 'socks5'),
                    'x://127.0.0.1:%d' % silent.sockets[0].getsockname()[1], 'x://127.0.0.1:%d' % closed.getsockname()[1]]
            text = '\n'.join(row.partition('://')[2] + ':bob:se:cret' for row in rows)
            reply = self.ok('add', text=text + '\n' + link('One'))
            self.assertEqual((reply['added'], reply['skipped']), (1, []))
            row = until(lambda: next((row for row in self.ok('state')['jobs'] if row['id'] == reply['detecting']
                                      and row['state'] != 'running'), None), 30)
        self.assertEqual(len(row['result'].pop('ids')), 2)
        self.assertEqual(row['result'], dict(added=2, unknown=[
            dict(line=3, code='proxy_kind_needed'), dict(line=4, code='proxy_silent')]))
        kinds = {node['port']: node['kind'] for node in self.ok('state')['nodes'] if node['server'] == '127.0.0.1'}
        self.assertEqual(sorted(kinds.values()), ['http', 'socks5'])
        self.assertNotIn('se:cret', json.dumps(self.ok('state')))
        found = {entry.node.options.get('password') for entry, _ in self.service.entries() if entry.node.kind != 'ss'}
        self.assertEqual((found, self.lab.hits), ({'se:cret'}, {'one': ['www.gstatic.com']}))    # No login was sent.

    def test_an_http_proxy_that_waits_for_more_is_known_at_once(self):
        async def patient(reader, writer):
            if (await reader.read(1)) == b'C':
                await reader.readuntil(b'\r\n\r\n')
                writer.write(b'HTTP/1.1 407 Proxy Authentication Required\r\n\r\n')
            await reader.read()
            writer.close()
        waits = self.lab.run(asyncio.wait_for(asyncio.start_server(patient, '127.0.0.1', 0), 5))
        self.lab._servers['patient'] = waits
        begin = time.monotonic()
        row = formats.plain('127.0.0.1:%d' % waits.sockets[0].getsockname()[1])
        self.assertEqual(proxy_check.kind_of(row), 'http')
        self.assertLess(time.monotonic() - begin, 2)

    def test_a_slow_or_a_closed_connection_leaves_time_for_the_other_greeting(self):
        def pairs(first):
            near, far = zip(socket.socketpair(), socket.socketpair())
            for sock in (*near, *far):
                self.addCleanup(sock.close)
            far[0].close() if first == 'closed' else None
            waiting = list(near)

            def connect(address, timeout):
                time.sleep(.2 if first == 'slow' else 0)
                if len(waiting) == 1:
                    threading.Timer(.1, far[1].sendall, [b'HTTP/1.1 407 No\r\n\r\n']).start()
                return waiting.pop(0)
            return connect
        for first in ('closed', 'slow'):
            with mock.patch.object(socket, 'create_connection', pairs(first)):
                self.assertEqual(proxy_check.kind_of(formats.plain('192.0.2.5:3128'), timeout=.4), 'http', first)

    def test_the_person_names_the_kind(self):
        reply = self.ok('add', text='192.0.2.5:3128:bob:pw', kind='https')
        self.assertEqual((reply['added'], reply['detecting']), (1, None))
        node = next(entry.node for entry, _ in self.service.entries())
        self.assertEqual((node.kind, node.options['tls'], node.options['username']), ('http', True, 'bob'))
        self.assertEqual(self.ok('add', text='192.0.2.5:3128:bob:pw', kind='https')['duplicates'], 1)
        self.assertFalse(self.act('add', text='just words')['ok'])
        self.assertEqual(self.act('add', text='1.2.3.4:5', kind='ftp')['code'], 'invalid_request')


class GroupTests(base.Case):
    ROWS = [dict(protocol=protocol, host=host, port=port, country=country, checked_at=at, latency_ms=5) for
            protocol, host, port, country, at in (
                ('http', '1.1.1.1', 80, 'DE', 5), ('socks5', '1.1.1.2', 1080, None, 9), ('socks4', '1.1.1.3', 1080, None, 7),
                ('http', '192.168.1.1', 80, None, 8), ('https', '1.1.1.4', 443, 'NL', 6))]

    def setUp(self):
        super().setUp()
        (self.data / 'exports').mkdir()
        self.pool = SimpleNamespace(refresh=lambda: None, rows=list(self.ROWS), generation='one', status=dict(
            generated_at=1_700_000_000.5, targets=[dict(url='https://needed.test/')]))
        self.dead, self.asked = set(), []

        def check(data, nodes, **options):
            self.asked.append(options.get('url', controller.TEST_URL))
            return [controller.Result(node, None if node.server in self.dead else 9,
                                      'timeout' if node.server in self.dead else None) for node in nodes]
        for patch in (mock.patch('proxy_workbench.gateway.pool.Pool', return_value=self.pool),
                      mock.patch.object(controller, 'check', check)):
            patch.start()
            self.addCleanup(patch.stop)

    def names(self):
        return [node['server'] for node in self.ok('state')['nodes']]

    def test_the_group_is_replaced_and_the_working_ones_come_first(self):
        self.dead = {'1.1.1.2'}
        self.assertEqual(self.job('proxies.use')['code'], 'consent_required')
        row = self.job('proxies.use', consent=True)
        self.assertEqual(row['result'], dict(added=3, tested=3, working=2, skipped=dict(socks4=1, local_server=1)))
        self.assertTrue(all(url.startswith('https://') for url in self.asked))
        self.assertEqual(self.names(), ['1.1.1.4', '1.1.1.1', '1.1.1.2'])
        nodes = self.ok('state')['nodes']
        self.assertEqual([(node['country'], node['group'], node['source']) for node in nodes],
                         [('NL', 'found', 'public'), ('DE', 'found', 'public'), (None, 'found', 'public')])
        shown = self.ok('state')['tools']['proxies']
        self.assertEqual(shown, dict(fresh=5, usable=4, checked_at=1_700_000_000, used=3, finding=False, low=False))
        self.ok('add', text=link('Mine'))
        self.pool.rows, self.pool.generation = self.ROWS[:1], 'two'
        self.job('proxies.use', consent=True)
        self.assertEqual(sorted(self.names()), ['1.1.1.1', '192.0.2.1'])
        self.ok('proxies.clear')
        self.assertEqual(self.names(), ['192.0.2.1'])

    def test_plain_checks_say_nothing_about_https(self):
        self.pool.status['targets'] = [dict(url='http://needed.test/')]
        self.assertEqual(self.job('proxies.use', consent=True)['result']['added'], 1)
        self.assertEqual(self.names(), ['1.1.1.2'])             # SOCKS5 carries anything.

    def test_a_removed_proxy_stays_away(self):
        self.job('proxies.use', consent=True)
        self.ok('remove', ids=[next(node['id'] for node in self.ok('state')['nodes'] if node['server'] == '1.1.1.1')])
        self.job('proxies.use', consent=True)
        self.assertNotIn('1.1.1.1', self.names())

    def test_running_low(self):
        self.job('proxies.use', consent=True)
        self.ok('add', text=link('Mine'))
        names = {node['name'] for node in self.ok('state')['nodes'] if node['group']}
        base.Session.alive = names
        self.assertEqual(self.act('start', only='found')['code'], 'public_nodes_need_consent')
        self.ok('start', only='found', allow_public=True, system_proxy=False)
        self.phase('connected')
        self.assertNotIn('Mine', [node.name for node in self.sessions[0].nodes])
        base.time.sleep(.2)
        self.assertNotIn('proxies_running_low', self.codes())
        self.service.proxies._followed = 0
        self.pool.rows, self.pool.generation = [dict(self.ROWS[0], host=f'1.1.2.{n}') for n in range(3)], 'two'
        base.Session.alive = {'NL · 1.1.1.4', 'DE · 1.1.2.0', 'DE · 1.1.2.1', 'DE · 1.1.2.2'}
        self.sessions[0].settle()
        until(lambda: '1.1.2.0' in self.names())                # The newest publication, without a new search.
        self.assertNotIn('proxies_running_low', self.codes())
        base.Session.alive = {'DE · 1.1.2.0'}
        self.sessions[0].settle()
        self.service.proxies._followed = 0
        until(lambda: 'proxies_running_low' in self.codes())
        self.assertTrue(self.ok('state')['tools']['proxies']['low'])

    def test_no_warning_right_after_the_connection(self):
        self.job('proxies.use', consent=True)
        base.Session.alive = {'NL · 1.1.1.4'}
        base.Session.answer = 'timeout'

        def quiet(session):                                     # Only one node of the session has a result so far.
            found = real(session)
            for row in found['nodes']:
                row['code'] = None if row['name'] in session.alive else 'not_checked'
            return found
        real = base.Session.state
        with mock.patch.object(base.Session, 'state', quiet):
            self.ok('start', only='found', allow_public=True, system_proxy=False)
            self.phase('connected')
            self.service.proxies._followed = 0
            base.time.sleep(.3)
            self.assertNotIn('proxies_running_low', self.codes())
            self.assertFalse(self.ok('state')['tools']['proxies']['low'])

    def test_the_warning_counts_what_passed_the_sites(self):
        self.job('proxies.use', consent=True)
        nodes = [entry.node for entry, _ in self.service.entries()]
        base.Session.alive = {node.name for node in nodes}
        opened = [set(node.key for node in nodes)]

        def look(found, given, sites, options, stopped, want, in_order=False):
            for node in given:
                found.keep(node, dict.fromkeys(sites, None if node.key in opened[0] else 'throttled'))
            return [node for node in given if node.key in opened[0]]
        with mock.patch.object(service_sites.Sites, '_look', look):
            self.ok('start', only='found', allow_public=True, system_proxy=False, must_open=[SITE])
            self.phase('connected')
            self.service.proxies._followed = 0
            base.time.sleep(.2)
            self.assertNotIn('proxies_running_low', self.codes())
            self.service.sites.keep(nodes[0], {SITE: 'throttled'})      # It answers, but the site has closed there.
            self.service.proxies._followed = 0
            until(lambda: 'proxies_running_low' in self.codes())

    def test_own_proxies_come_with_a_consent(self):
        asked = []
        content = json.dumps(dict(proxies=[dict(name='personal-1', type='socks5', server='192.0.2.9', port=1080,
                                                username='bob', password='very-secret')]))

        def handle(action, body):
            asked.append((action, body))
            if body['ids'] == ['gone']:
                raise personal.PersonalError('invalid_selection')
            return dict(content=content)
        rows = [dict(id='acc_1', proxy='socks5://192.0.2.9:1080', auth=True, status='passed'),
                dict(id='acc_2', proxy='http://192.0.2.8:80', auth=False, status='expired')]
        self.service.application = SimpleNamespace(personal=SimpleNamespace(handle=handle, listing=lambda: dict(items=rows)))
        self.assertEqual(self.ok('proxies.own')['rows'],
                         [dict(id='acc_1', proxy='socks5://192.0.2.9:1080', login=True, status='passed')])
        self.assertEqual(self.job('proxies.use', source='own', ids=['acc_1'])['code'], 'consent_required')
        self.assertEqual(asked, [])
        self.assertEqual(self.job('proxies.use', source='own', consent=True)['code'], 'invalid_request')
        self.assertEqual(self.job('proxies.use', source='own', ids=['gone'], consent=True)['code'], 'unknown_node')
        self.assertEqual(self.job('proxies.use', source='own', ids=['acc_1'], consent=True)['result']['added'], 1)
        node, = self.ok('state')['nodes']
        self.assertEqual((node['group'], node['source']), ('own', 'personal'))
        self.assertNotIn('very-secret', json.dumps(self.ok('state')))
        self.ok('proxies.clear', source='own')
        self.assertEqual(self.names(), [])


class ChoiceTests(base.Case):
    def look(self, answers):
        def fake(found, nodes, sites, options, stopped, want, in_order=False):
            for node in nodes:
                found.keep(node, answers[node.name])
                found._show(answers[node.name])
            return [node for node in nodes if not any(answers[node.name].values())]
        return mock.patch.object(service_sites.Sites, '_look', fake)

    def test_only_what_opens_every_site_is_used(self):
        self.ok('add', text='\n'.join((link('One'), link('Two', 444))))
        with self.look(dict(One={SITE: 'throttled'}, Two={SITE: None})):
            self.ok('start', must_open=[SITE], system_proxy=False)
            self.phase('connected')
        self.assertEqual([node.name for node in self.sessions[0].nodes], ['Two'])
        self.assertEqual(self.ok('state')['options']['must_open'], [SITE])
        shown = {node['name']: node['checks'] for node in self.ok('state')['nodes']}
        self.assertEqual(shown, dict(One=[dict(site=SITE, ok=False, code='throttled')],
                                     Two=[dict(site=SITE, ok=True, code=None)]))

    def test_nothing_is_switched_on_when_nothing_opens_them(self):
        self.ok('add', text=link('One'))
        with self.look(dict(One={SITE: 'site_refused'})), mock.patch.object(self.service, 'limits', return_value=True):
            self.ok('start', must_open=[SITE], system_proxy=True)
            until(lambda: self.view()['code'] == 'sites_not_open')
        view = self.view()
        self.assertEqual((view['running'], view['reason'], view['checks']),
                         (False, 'whitelist_only', [dict(site=SITE, ok=False, code='site_refused')]))
        self.assertEqual((self.sessions, self.adapter.writes), ([], []))

    def test_approved_addresses_are_tried_first(self):
        nodes = [Node.build(dict(type='http', server=host, port=443), host) for host in ('1.1.1.1', '5.255.255.70')]
        settings = self.service.options()
        self.assertEqual(self.service.ranked(nodes, settings), nodes)
        order = [SimpleNamespace(node=nodes[1]), SimpleNamespace(node=nodes[0])]
        with mock.patch.object(self.service, 'limits', return_value=True), \
                mock.patch('proxy_workbench.unblock.ways.whitelist.rank', return_value=order):
            self.assertEqual(self.service.ranked(nodes, settings), nodes[::-1])

    def test_the_whole_computer_goes_without_a_system_proxy(self):
        self.ok('add', text=link('One'))
        self.assertFalse(self.view()['device'])
        self.ok('start', device=True)
        view = self.phase('connected')
        until(lambda: self.service.connection.steady())
        self.assertEqual((view['device'], view['sites'], self.view()['system_proxy']), (True, 'connection', False))
        self.assertTrue(self.sessions[0].options.tun)
        self.assertEqual(self.adapter.writes, [])
        self.ok('stop')
        self.phase('stopped')
        with mock.patch.object(base.Session, 'start', side_effect=UnblockError('device_refused')):
            self.ok('start')
            until(lambda: self.view()['code'] == 'device_refused')
        self.assertEqual((self.view()['running'], self.adapter.writes), (False, []))


@unittest.skipUnless(base.LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class LiveTests(unittest.TestCase):
    """The owner's order of things with the real worker and the real core: find, check, connect, move on, stop."""

    def setUp(self):
        base.strangers_at_home(self)
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.lab = Lab(self.folder)
        self.addCleanup(self.lab.close)
        self.data = self.folder / 'data'
        self.data.mkdir(mode=0o700)
        shutil.copytree(Path(base.LIVE) / 'vpn-core', self.data / 'vpn-core')
        roots = self.folder / 'roots.pem'
        roots.write_text(self.lab.root)
        trust, command, load = self.context(), paths.worker_command, controller.Controller.load

        class Network(service_sites.Through):
            def _context(self, kind):
                return trust

        def worker(name, *args):
            # The proxies of the lab lead every name to the lab, like one that forges websites.
            return [*command(name, *args), *(['--allow-private-endpoints', '--no-check-certificates'] if name == 'run' else [])]

        def with_root(found, payload, **options):
            document = json.loads(payload)
            document['tls'] = {'custom-certifactes': [self.lab.root]}       # The core spells it this way.
            return load(found, json.dumps(document).encode(), **options)
        for patch in (mock.patch.dict(gui.CHILD_ENV, SSL_CERT_FILE=str(roots)),
                      mock.patch.object(paths, 'worker_command', worker),
                      mock.patch.object(controller.Controller, 'load', with_root),
                      mock.patch.object(service_sites.Sites, 'network', Network),
                      mock.patch.object(service_proxies, 'public_address', return_value=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def context(self):
        found = ssl.create_default_context(cadata=self.lab.root)
        found.set_alpn_protocols(['http/1.1'])
        return found

    def request(self, port, name=SITE):
        with socket.create_connection(('127.0.0.1', port), 5) as raw:
            raw.sendall(f'CONNECT {name}:443 HTTP/1.1\r\nHost: {name}\r\n\r\n'.encode())
            self.assertIn(b' 200 ', raw.recv(4096))
            with self.context().wrap_socket(raw, server_hostname=name) as secure:
                secure.sendall(f'GET / HTTP/1.1\r\nHost: {name}\r\nConnection: close\r\n\r\n'.encode())
                return secure.recv(4096).rpartition(b'\r\n')[2] or secure.recv(4096)

    def open(self, application=None):
        self.adapter = base.Adapter()
        found = service.Service(self.data, extra=dict(test_url='https://check.test/generate_204'),
                                timing=runtime.Timing(probe=.5, retry=.1, timeout=3),
                                manager=runtime._Manager(None, self.data / 'system-proxy', system_proxy.MacOS, self.adapter))
        found.application = application
        self.addCleanup(found.close)
        self.service = found

    def ok(self, action, **fields):
        reply = self.service.act({'action': action, **fields})
        self.assertTrue(reply['ok'], reply)
        return reply

    def job(self, action, **fields):
        ident = self.ok(action, **fields)['job']
        return until(lambda: next((row for row in self.ok('state')['jobs']
                                   if row['id'] == ident and row['state'] != 'running'), None), 60)

    def view(self):
        return self.ok('state')['session']

    def application(self, *proxies):
        app = gui.App(self.data)
        self.addCleanup(app.close)
        app.save(dict(app.settings(), proxies='\n'.join(proxies), use_sources=False))
        return app

    def test_found_proxies_from_the_click_to_the_stop(self):
        with socket.socket() as reserved:
            reserved.bind(('127.0.0.1', 0))
            rows = [self.lab.proxy('one', 'http'), self.lab.proxy('two', 'socks5'), self.lab.proxy('forger', 'http'),
                    f'http://127.0.0.1:{reserved.getsockname()[1]}']
        self.lab.mode['forger'] = 'forge'
        self.open(self.application(*rows))
        self.assertEqual(self.job('proxies.find')['code'], 'consent_required')
        self.assertEqual(self.job('proxies.use', consent=True)['code'], 'no_free_proxies')
        self.assertEqual(self.lab.hits, {})
        self.ok('save_options', must_open=[f'https://{SITE}/page'])
        row = self.job('proxies.find', consent=True)
        self.assertEqual((row['state'], row['result'], row['done'], row['total']), ('done', dict(found=2), 4, 4), row)
        self.assertEqual({target for name in ('one', 'two') for target in self.lab.hits[name]}, {SITE})
        shown = until(lambda: (found := self.ok('state')['tools']['proxies'])['usable'] and found)
        self.assertEqual((shown['fresh'], shown['usable'], shown['used'], shown['finding']), (2, 2, 0, False))
        self.assertGreater(shown['checked_at'], 1_700_000_000)
        self.assertEqual(self.job('proxies.use', consent=True)['result'],
                         dict(added=2, tested=2, working=2, skipped={}))
        self.assertEqual({(node['source'], node['group']) for node in self.ok('state')['nodes']}, {('public', 'found')})
        self.assertEqual(self.service.act(dict(action='start'))['code'], 'public_nodes_need_consent')
        self.ok('start', allow_public=True)
        view = until(lambda: (found := self.view())['phase'] == 'connected' and found, 30)
        self.assertEqual((view['way'], view['checks']), ('public', [dict(site=SITE, ok=True, code=None)]))
        self.lab.hits.clear()
        self.assertEqual(self.request(view['port']), b'the target')
        until(lambda: self.view()['system_proxy'])
        used = 'one' if SITE in self.lab.hits.get('one', ()) else 'two'
        self.lab.kill(used)
        until(lambda: self.view()['phase'] == 'connected' and self.view()['current']['id'] != view['current']['id'], 40)
        self.lab.hits.clear()
        self.assertEqual(self.request(view['port']), b'the target')
        self.assertIn(SITE, self.lab.hits['two' if used == 'one' else 'one'])
        self.ok('stop')
        until(lambda: self.view()['phase'] == 'stopped')
        self.assertEqual(self.adapter.fields, {})

    def test_a_terminal_searches_without_the_application(self):
        app = gui.App(self.data)
        app.save(dict(app.settings(), proxies=self.lab.proxy('one', 'http'), use_sources=False))
        self.open()
        self.assertEqual(self.job('proxies.find', consent=True, site=SITE)['code'], 'busy')     # Its owner is still open.
        app.close()
        row = self.job('proxies.find', consent=True, site=SITE)
        self.assertEqual(row['result'], dict(found=1), row)
        self.assertEqual(set(self.lab.hits['one']), {SITE})
        self.lab.kill('one')
        # The quick check keeps a fresh result for a while. The real core does not take its word.
        self.assertEqual(self.job('proxies.use', consent=True)['result']['working'], 0)
        ident = self.ok('proxies.find', consent=True, site=SITE)['job']
        self.ok('cancel', job=ident)
        until(lambda: not self.ok('state')['tools']['proxies']['finding'], 30)

    def test_a_proxy_that_answers_but_does_not_open_the_site_is_not_used(self):
        self.open()
        self.lab.mode.update({('bad', SITE): 'freeze', ('forger', SITE): 'forge'})
        rows = [self.lab.proxy('bad', 'http'), self.lab.proxy('forger', 'socks5')]
        self.ok('add', text='\n'.join(rows))
        self.ok('start', must_open=[SITE, 'other.test'], system_proxy=True)
        view = until(lambda: (found := self.view())['code'] and found, 60)
        self.assertEqual((view['running'], view['code']), (False, 'sites_not_open'))
        failed = {row['site']: row['code'] for row in view['checks'] if row['ok'] is False}
        self.assertIn(failed.get(SITE), ('throttled', 'tls_intercepted'))
        self.assertNotIn('other.test', failed)
        self.assertEqual(self.adapter.writes, [])               # Nothing was switched on.
        codes = {tuple((row['site'], row['code']) for row in node['checks']) for node in self.ok('state')['nodes']}
        self.assertEqual(codes, {((SITE, 'throttled'), ('other.test', None)),
                                 ((SITE, 'tls_intercepted'), ('other.test', None))})
        self.ok('add', text=self.lab.proxy('good', 'http'))
        self.ok('start')
        view = until(lambda: (found := self.view())['phase'] == 'connected' and found, 60)
        self.assertEqual(self.request(view['port']), b'the target')
        self.assertIn(SITE, self.lab.hits['good'])

    def test_it_moves_on_when_the_site_stops_opening(self):
        self.open()
        self.ok('add', text='\n'.join((self.lab.proxy('first', 'http'), self.lab.proxy('second', 'socks5'))))
        self.ok('start', must_open=[SITE], system_proxy=False)
        view = until(lambda: (found := self.view())['phase'] == 'connected' and found, 60)
        self.assertEqual(self.job('recheck')['result'], dict(checks=[dict(site=SITE, ok=True, code=None)]))
        self.lab.hits.clear()
        self.request(view['port'])
        used = next(iter(self.lab.hits))
        self.lab.mode[used, SITE] = 'freeze'                    # It still answers every test of the core.
        self.job('recheck')
        until(lambda: (found := self.view())['phase'] == 'connected' and found['current']['id'] != view['current']['id'], 40)
        event = next(row for row in self.ok('state')['events'] if row['code'] == 'site_stopped_opening')
        self.assertEqual((event['site'], event['reason']), (SITE, 'throttled'))
        self.lab.hits.clear()
        self.assertEqual(self.request(view['port']), b'the target')
        self.assertNotIn(used, self.lab.hits)


if __name__ == '__main__':
    unittest.main()
