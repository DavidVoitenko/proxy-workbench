"""What a phone in the same Wi-Fi gets while the computer is on: the connection itself, and a list that renews itself."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import socket
import subprocess
import time
from types import SimpleNamespace
import unittest
import urllib.error
import urllib.request
from unittest import mock

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.sharing import handoff_page, ios_profile, share, share_home, share_page
from proxy_workbench.unblock.service import service, devices as service_devices
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.sharing.share_words import WORDS
from tests.unblock.service import test_unblock_service as base


HERE = dict(host='127.0.0.1', network='127.0.0.0/24')
KEY = ('vless://11111111-2222-4333-8444-555555555555@192.0.2.9:443?encryption=none&flow=xtls-rprx-vision&type=tcp'
       '&security=reality&sni=www.example.com&fp=chrome&pbk=AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8&sid=ab12#')


def stranger(name='A', port=443):
    return Node.build(parse_link(KEY.replace(':443', f':{port}') + name).options, name, 'public')


class Local:
    """The local port of a connection: answers tunnels with an echo and pages with what was asked."""

    async def start(self):
        self.heads, self.rest = [], []
        self.server = await asyncio.start_server(self.serve, '127.0.0.1', 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def serve(self, reader, writer):
        with contextlib.suppress(asyncio.IncompleteReadError, OSError):
            head = (await reader.readuntil(b'\r\n\r\n')).decode()
            self.heads.append(head)
            if head.startswith('CONNECT refused'):
                writer.write(b'HTTP/1.1 502 Bad Gateway\r\n\r\n')
            elif head.startswith('CONNECT'):
                writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                while data := await reader.read(1000):
                    writer.write(b'<' + data + b'>')
            else:
                size = next((int(row[15:]) for row in head.split('\r\n') if row.lower().startswith('content-length')), 0)
                body = await reader.readexactly(size)
                writer.write(b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\npage' + body)
                await writer.drain()
                writer.write_eof()
                self.rest.append(await asyncio.wait_for(reader.read(), 5))
        writer.close()


class Case(unittest.IsolatedAsyncioTestCase):
    async def say(self, port, data, *, more=b'', size=None):
        reader, writer = await asyncio.open_connection('127.0.0.1', port)
        try:
            writer.write(data)
            if size is not None:
                found = await asyncio.wait_for(reader.readexactly(size), 5)
                writer.write(more)
                return found, await asyncio.wait_for(reader.read(100), 5)
            return await asyncio.wait_for(reader.read(), 5)
        finally:
            writer.close()

    async def get(self, port, path, host=None, method='GET'):
        raw = await self.say(port, f'{method} {path} HTTP/1.1\r\nHost: {host or f"127.0.0.1:{port}"}\r\n\r\n'.encode())
        head, _, body = raw.partition(b'\r\n\r\n')
        return int(head.split()[1]), head.decode(), body


class WifiTests(Case):
    async def asyncSetUp(self):
        self.local = await Local().start()
        self.addCleanup(self.local.server.close)
        self.now, self.up = 0.0, (self.local.port, True)
        self.proxy = share_home.WifiProxy(lambda: self.up, minutes=5, clock=lambda: self.now, **HERE)
        await self.proxy.start()
        self.proxy.invite()
        self.addAsyncCleanup(self.proxy.close)

    async def open(self):
        self.assertEqual(200, (await self.get(self.proxy.port, '/' + self.proxy.token))[0])

    async def test_the_page_learns_that_only_sites_pass(self):
        for up, only in ((self.up, False), ((self.local.port, False), True), (None, False)):
            self.up = up
            self.assertIs(self.proxy.view()['sites_only'], only)

    async def test_the_first_phone_that_opens_the_code_is_the_only_one(self):
        port, tunnel = self.proxy.port, b'CONNECT example.org:443 HTTP/1.1\r\nHost: x\r\n\r\n'
        self.assertIn(b' 403 ', await self.say(port, tunnel))
        for path in ('/x', '/' + self.proxy.token[:-1], '/' + self.proxy.token + '/x'):
            self.assertEqual(404, (await self.get(port, path))[0])
        self.assertEqual(404, (await self.get(port, '/' + self.proxy.token, host='evil.example'))[0])
        self.assertEqual(403, (await self.get(port, '/' + self.proxy.token + '.pac'))[0])   # not before the page
        self.assertEqual(([], 'waiting'), (self.proxy.view()['devices'], self.proxy.view()['state']))
        await self.open()
        self.assertEqual([dict(address='127.0.0.1', state='opened', by='code', says=None)], self.proxy.view()['devices'])
        head, echo = await self.say(port, tunnel, size=39, more=b'hello')
        self.assertEqual((b'HTTP/1.1 200 Connection established\r\n\r\n', b'<hello>'), (head, echo))
        self.assertEqual('working', self.proxy.view()['state'])
        self.other('127.0.0.9')
        self.assertIn(b' 403 ', await self.say(port, tunnel))
        for path in ('.pac', '.json'):
            self.assertEqual((403, b''), (await self.get(port, '/' + self.proxy.token + path))[::2])
        # The second phone sees the page, which says what happened, and nothing of the first one.
        status, head, body = await self.get(port, '/' + self.proxy.token)
        self.assertEqual((403, share_home._PAGE), (status, body))
        self.assertNotIn(self.proxy._check, head)
        self.assertEqual(b'\x05\xff', await self.say(port, b'\x05\x01\x00'))

    def other(self, address):
        """The phone that this test has been so far lives at another address now, as if it were somebody else."""
        self.proxy.devices = {address: self.proxy.devices.pop('127.0.0.1')}
        self.proxy._codes = dict.fromkeys(self.proxy._codes, address)

    async def test_several_phones_each_with_a_code_of_its_own(self):
        port, first = self.proxy.port, self.proxy.token
        self.assertEqual(self.proxy.url, self.proxy.invite())           # nobody has used it yet
        await self.open()
        self.other('127.0.0.9')
        self.proxy.invite()
        self.assertEqual((port, False), (self.proxy.port, first == self.proxy.token))
        self.assertEqual('waiting', self.proxy.view()['state'])         # The state is that of the new code.
        await self.open()
        self.assertEqual({'127.0.0.9', '127.0.0.1'}, set(self.proxy.devices))
        self.assertIn(self.proxy.token.encode(), (await self.get(port, f'/{self.proxy.token}.json'))[2])
        # A code that nobody used in time ends: somebody may have photographed it.
        self.proxy.invite()
        self.now += share_home.INVITE + 1
        self.assertEqual(404, (await self.get(port, '/' + self.proxy.token))[0])
        for number in range(20, 26):
            self.proxy.devices[f'127.0.0.{number}'] = dict(state='opened', by='hand', says=None)
        with self.assertRaisesRegex(UnblockError, 'too_many_devices'):
            self.proxy.invite()

    async def test_a_console_asks_and_a_person_lets_it_in(self):
        port, tunnel = self.proxy.port, b'CONNECT example.org:443 HTTP/1.1\r\nUser-Agent: Mozilla/5.0 (PlayStation 5)\r\n\r\n'
        self.assertEqual([], self.proxy.view()['asking'])
        with self.assertRaisesRegex(UnblockError, 'unknown_device'):
            self.proxy.allow('127.0.0.1')                               # Nobody has asked from there.
        self.assertIn(b' 403 ', await self.say(port, tunnel))
        self.assertEqual([dict(address='127.0.0.1', says='PlayStation')], self.proxy.view()['asking'])
        self.assertEqual([], self.local.heads)
        self.proxy.allow('127.0.0.1')
        self.assertEqual(([], ['hand']), (self.proxy.view()['asking'], [row['by'] for row in self.proxy.view()['devices']]))
        self.assertEqual(b'<x>', (await self.say(port, tunnel, size=39, more=b'x'))[1])
        self.assertEqual('working', self.proxy.view()['devices'][0]['state'])
        # Without the access its open connections end as well.
        reader, writer = await asyncio.open_connection('127.0.0.1', port)
        writer.write(tunnel)
        await reader.readexactly(39)
        await self.proxy.remove('127.0.0.1')
        self.assertEqual(b'', await asyncio.wait_for(reader.read(), 2))
        writer.close()
        # A no is a no: the same device is not shown again.
        self.assertIn(b' 403 ', await self.say(port, tunnel))
        self.assertEqual(1, len(self.proxy.view()['asking']))
        await self.proxy.remove('127.0.0.1')
        self.assertIn(b' 403 ', await self.say(port, tunnel))
        self.assertEqual([], self.proxy.view()['asking'])
        # But a no by mistake is not the end: the page still shows the device, and one press lets it in.
        self.assertEqual([dict(address='127.0.0.1', says='PlayStation')], self.proxy.view()['refused'])
        self.proxy.allow('127.0.0.1')
        self.assertEqual(([], ['PlayStation']), (self.proxy.view()['refused'], [row['says'] for row in self.proxy.view()['devices']]))
        self.assertIn(b' 200 ', (await self.say(port, tunnel, size=39, more=b'x'))[0])

    async def test_a_port_of_another_program_is_left_alone(self):
        async def answer(reader, writer):
            writer.write(b'another program')
            writer.close()
        # It listens on every address, and the system would let us take over one of them.
        other = await asyncio.start_server(answer, '0.0.0.0', 0)
        self.addAsyncCleanup(other.wait_closed)
        self.addCleanup(other.close)
        port = other.sockets[0].getsockname()[1]
        proxy = share_home.WifiProxy(lambda: self.up, minutes=None, ports=(port,), **HERE)
        await proxy.start()
        self.addAsyncCleanup(proxy.close)
        self.assertNotEqual(port, proxy.port)
        reader, writer = await asyncio.open_connection('127.0.0.1', port)
        self.assertEqual(b'another program', await reader.read())
        writer.close()

    async def test_the_page_knows_when_a_code_or_the_address_is_over(self):
        self.assertTrue(self.proxy.view()['invited'])
        self.now += share_home.INVITE + 1
        self.assertFalse(self.proxy.view()['invited'])
        self.proxy.invite()
        await self.open()
        self.assertEqual((False, 'opened'), (self.proxy.view()['invited'], self.proxy.view()['state']))
        # The computer has another address now. The devices would call the old one for ever.
        real_sleep = asyncio.sleep
        async def fast_sleep(delay, *args, **kwargs):
            return await real_sleep(0.02 if delay == 1 else delay, *args, **kwargs)
        proxy = share_home.WifiProxy(lambda: self.up, minutes=None, clock=lambda: self.now, **HERE)
        with mock.patch.object(share_home.WifiProxy, '_here', return_value=False), \
                mock.patch.object(share_home.asyncio, 'sleep', fast_sleep):
            await proxy.start(wait=True)
            self.addAsyncCleanup(proxy.close)
            for _ in range(50):
                await real_sleep(.01)
                if proxy.view()['moved']:
                    break
        self.assertEqual((True, 'paused', False), (proxy.view()['moved'], proxy.view()['state'], proxy.open))

    async def test_a_phone_without_a_camera_types_the_address(self):
        port = self.proxy.port
        status, _, body = await self.get(port, '/')
        self.assertEqual((200, share_home._PAGE, [], ['127.0.0.1']), (
            status, body, list(self.proxy.devices), list(self.proxy.asking)))
        self.assertEqual(404, (await self.get(port, '/', host='evil.example'))[0])
        self.proxy.allow('127.0.0.1')
        status, head, _ = await self.get(port, '/')
        path = head.partition('Location: ')[2].partition('\r\n')[0]
        self.assertEqual((302, 200), (status, (await self.get(port, path))[0]))
        self.assertIn(path + '.pac', (await self.get(port, path + '.json'))[2].decode())
        self.assertEqual(path, '/' + self.proxy._own_code('127.0.0.1'))
        self.assertNotEqual(path, '/' + self.proxy.token)       # The code on the screen still waits for its phone.

    async def test_it_stays_on_and_opens_again_under_the_same_number(self):
        # Synchronize on a full watch cycle. The Windows port probe itself can take a second.
        await self.proxy.close()
        turn, ready = asyncio.Event(), asyncio.Event()

        async def tick(delay):
            self.assertEqual(delay, 1)
            ready.set()
            await turn.wait()
            turn.clear()

        async def cycle():
            ready.clear()
            turn.set()
            await asyncio.wait_for(ready.wait(), 5)

        self.enterContext(mock.patch.object(share_home, 'asyncio', SimpleNamespace(**(vars(asyncio) | {'sleep': tick}))))
        saved, tunnel = [], b'CONNECT example.org:443 HTTP/1.1\r\n\r\n'
        proxy = share_home.WifiProxy(lambda: self.up, minutes=None, clock=lambda: self.now,
                                     changed=lambda: saved.append(proxy.memory()), **HERE)
        await proxy.start()
        self.addAsyncCleanup(proxy.close)
        await asyncio.wait_for(ready.wait(), 5)
        port = proxy.port
        proxy.invite()
        self.assertEqual(200, (await self.get(port, '/' + proxy.token))[0])
        self.assertEqual((True, None), (proxy.view()['running'], proxy.view()['seconds']))
        self.now, self.up = 1e6, None
        await cycle()
        # Closed, and not forgotten: the phone goes on with its usual internet meanwhile.
        self.assertEqual((True, 'paused', False), (proxy.view()['running'], proxy.view()['state'], proxy.open))
        self.up = self.local.port, True
        await cycle()
        self.assertEqual((True, port), (proxy.open, proxy.port))
        self.assertIn(b' 200 ', (await self.say(port, tunnel, size=39, more=b'x'))[0])
        await proxy.close()
        # The next start of the application knows the phone, its code and the port.
        again = share_home.WifiProxy(lambda: self.up, minutes=None, clock=lambda: self.now, saved=saved[-1],
                                     ports=(saved[-1]['port'],), **HERE)
        ready.clear()
        await again.start(wait=True)
        self.addAsyncCleanup(again.close)
        self.assertEqual((False, 'paused'), (again.open, again.view()['state']))
        await asyncio.wait_for(ready.wait(), 5)
        await cycle()
        self.assertEqual((True, port), (again.open, again.port))
        self.assertEqual(200, (await self.get(port, f'/{proxy.token}.pac'))[0])

    async def test_nothing_of_this_computer_or_of_the_home_is_lent(self):
        await self.open()
        for place in ('127.0.0.1:80', 'localhost:80', '192.168.1.1:80', '[::1]:80', '[::ffff:127.0.0.1]:80', '127.1:80',
                      '2130706433:80', '0x7f.1:80', 'printer:80', 'nas.local:80', 'a.home.arpa:80', '169.254.1.1:80',
                      'localhost.:80', 'x.localhost:80', '100.64.0.1:80', '224.0.0.1:80', '[2606:4700::1%en0]:80'):
            with self.subTest(place):
                self.assertIn(b' 403 ', await self.say(self.proxy.port, f'CONNECT {place} HTTP/1.1\r\n\r\n'.encode()))
                self.assertIn(b' 403 ', await self.say(self.proxy.port, f'GET http://{place}/ HTTP/1.1\r\n\r\n'.encode()))
        self.assertEqual([], self.local.heads)
        zone = b'2606:4700::1%x\r\nX-More: 1'         # over SOCKS a name may hold any byte
        answer = await self.say(self.proxy.port, b'\x05\x01\x00\x05\x01\x00\x03' + bytes([len(zone)]) + zone + b'\x01\xbb')
        self.assertEqual((2, []), (answer[3], self.local.heads))
        # Some names go out directly in this mode, and a name can lead back here.
        self.up = self.local.port, False
        self.assertIn(b' 403 ', await self.say(self.proxy.port, b'CONNECT example.org:8080 HTTP/1.1\r\n\r\n'))
        self.assertIn(b' 200 ', (await self.say(self.proxy.port, b'CONNECT example.org:443 HTTP/1.1\r\n\r\n', size=39,
                                                more=b'x'))[0])

    async def test_a_second_request_on_the_same_line_is_not_passed_on(self):
        await self.open()
        first = (b'POST http://example.org/a HTTP/1.1\r\nHost: example.org\r\nProxy-Connection: keep-alive\r\n'
                 b'Proxy-Authorization: Basic eA==\r\nX: 1\r\nContent-Length: 3\r\n\r\nabc')
        answer = await self.say(self.proxy.port, first + b'GET http://127.0.0.1:1/ HTTP/1.1\r\n\r\n')
        self.assertTrue(answer.endswith(b'pageabc'), answer)
        self.assertEqual(1, len(self.local.heads))
        self.assertNotIn('Proxy-', self.local.heads[0])
        self.assertIn('\r\nX: 1\r\n', self.local.heads[0])
        self.assertIn('\r\nConnection: close\r\n', self.local.heads[0])
        await asyncio.sleep(.05)
        self.assertEqual([b''], self.local.rest)
        for bad in (b'GET ftp://example.org/ HTTP/1.1\r\n\r\n', b'GET / x HTTP/1.1\r\n\r\n', b'\x16\x03\x01\r\n\r\n',
                    b'GET http://example.org/ HTTP/1.1\r\nContent-Length: 1\r\nContent-Length: 2\r\n\r\n'):
            self.assertIn(b' 400 ', await self.say(self.proxy.port, bad))
        self.assertIn(b' 411 ', await self.say(
            self.proxy.port, b'POST http://example.org/ HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n'))

    async def test_telegram_comes_over_socks(self):
        await self.open()
        name = b'\x05\x01\x00\x03\x0bexample.org\x01\xbb'
        found, echo = await self.say(self.proxy.port, b'\x05\x01\x00' + name, size=12, more=b'hi')
        self.assertEqual((b'\x05\x00\x05\x00', b'<hi>'), (found[:4], echo))
        self.assertTrue(self.local.heads[-1].startswith('CONNECT example.org:443 '))
        for request, code in ((b'\x05\x01\x00\x01\x7f\x00\x00\x01\x00\x50', 2), (b'\x05\x03\x00\x01\x01\x01\x01\x01\x00\x50', 7),
                              (b'\x05\x01\x00\x03\x0frefused.example\x01\xbb', 5)):
            answer = await self.say(self.proxy.port, b'\x05\x01\x00' + request)
            self.assertEqual((2 + 10, code), (len(answer), answer[3]))

    async def test_the_phone_can_check_itself(self):
        await self.open()
        body = json.loads((await self.get(self.proxy.port, f'/{self.proxy.token}.json'))[2])
        self.assertEqual(self.proxy.url + '.pac', body['pac'])
        self.assertEqual(f'tg://socks?server=127.0.0.1&port={self.proxy.port}', body['telegram'])
        self.assertTrue(body['check'].endswith('.invalid/'))
        answer = await self.say(self.proxy.port, f'GET {body["check"]}0.5 HTTP/1.1\r\n\r\n'.encode())
        self.assertIn(b' 204 ', answer)
        self.assertIn(f'Access-Control-Allow-Origin: {self.proxy.address}'.encode(), answer)
        self.assertEqual([], self.local.heads)
        status, head, _ = await self.get(self.proxy.port, '/' + self.proxy.token)
        self.assertIn("connect-src 'self' " + body['check'].rstrip('/'), head)

    async def test_the_automatic_setting(self):
        from tests.support.web_support import node_ok
        await self.open()
        status, head, body = await self.get(self.proxy.port, f'/{self.proxy.token}.pac')
        self.assertIn('application/x-ns-proxy-autoconfig', head)
        asked = ['example.org', '1.1.1.1', '192.168.1.7', '172.16.0.1', '172.32.0.1', '10.example.org', 'nas.local', 'router',
                 'fe80::1', '127.0.0.1', 'captive.apple.com']
        found = json.loads(node_ok(
            "const isPlainHostName = host => !host.includes('.') && !host.includes(':');\n" + body.decode()
            + f'process.stdout.write(JSON.stringify({json.dumps(asked)}.map(host => FindProxyForURL("", host))));'))
        ours = f'PROXY 127.0.0.1:{self.proxy.port}; DIRECT'
        self.assertEqual([ours, ours, 'DIRECT', 'DIRECT', ours, ours, 'DIRECT', 'DIRECT', 'DIRECT', 'DIRECT',
                          'DIRECT'], found)

    async def test_it_ends_by_itself(self):
        real_sleep = asyncio.sleep
        async def fast_sleep(delay, *args, **kwargs):
            return await real_sleep(0.02 if delay == 1 else delay, *args, **kwargs)
        await self.proxy.close()
        self.proxy = share_home.WifiProxy(lambda: self.up, minutes=5, clock=lambda: self.now, **HERE)
        with mock.patch.object(share_home.asyncio, 'sleep', fast_sleep):
            await self.proxy.start()
            self.now = 299
            await real_sleep(.06)
            self.assertTrue(self.proxy.open)
            self.now = 301
            for _ in range(50):
                await real_sleep(.01)
                if not self.proxy.open:
                    break
        self.assertEqual((False, 'expired', 0), tuple(self.proxy.view()[key] for key in ('running', 'state', 'seconds')))
        with self.assertRaises(OSError):
            await self.get(self.proxy.port, '/')

    async def test_it_ends_with_the_connection(self):
        real_sleep = asyncio.sleep
        async def fast_sleep(delay, *args, **kwargs):
            return await real_sleep(0.02 if delay == 1 else delay, *args, **kwargs)
        await self.proxy.close()
        self.proxy = share_home.WifiProxy(lambda: self.up, minutes=5, clock=lambda: self.now, **HERE)
        with mock.patch.object(share_home.asyncio, 'sleep', fast_sleep):
            await self.proxy.start()
            self.proxy.invite()
            await self.open()
            self.up = None
            self.assertIn(b' 503 ', await self.say(self.proxy.port, b'CONNECT example.org:443 HTTP/1.1\r\n\r\n'))
            self.now = share_home.GONE + 1
            for _ in range(50):
                await real_sleep(.01)
                if self.proxy.view()['state'] == 'lost':
                    break
        self.assertEqual('lost', self.proxy.view()['state'])

    async def test_a_silent_visitor_and_the_end(self):
        reader, writer = await asyncio.open_connection('127.0.0.1', self.proxy.port)
        await asyncio.sleep(.05)
        await asyncio.wait_for(self.proxy.close(), 2)
        self.assertEqual(b'', await asyncio.wait_for(reader.read(), 2))
        writer.close()

    def test_only_at_home(self):
        for place in (dict(host='8.8.8.8', network='8.8.8.0/24'), dict(host='192.168.1.5', network='10.0.0.0/8')):
            with self.assertRaisesRegex(UnblockError, 'not_a_home_address'):
                share_home.WifiProxy(lambda: None, **place)
        for minutes in (0, 721, True):
            with self.assertRaisesRegex(UnblockError, 'invalid_lifetime'):
                share_home.WifiProxy(lambda: None, minutes=minutes, **HERE)


class FeedTests(Case):
    async def test_the_list_renews_itself_and_an_empty_one_is_no_answer(self):
        nodes = [stranger('A')]

        def make(client, group):
            self.assertEqual('strangers', group)
            if not nodes:
                raise UnblockError('no_working_node')
            return share.export(nodes, client, allow_public=True)
        feed = share_home.Feed(make, title='Список', **HERE)
        await feed.start()
        self.addAsyncCleanup(feed.close)
        path = feed.url('karing').removeprefix(feed.address)
        status, head, body = await self.get(feed.port, path)
        self.assertEqual(200, status)
        self.assertIn('Profile-Title: base64:', head)
        self.assertIn('Profile-Update-Interval: 1', head)
        self.assertIn('192.0.2.9', json.dumps(json.loads(body)))
        nodes.append(stranger('B', 8443))
        self.assertIn('8443', (await self.get(feed.port, path))[2].decode())
        self.assertEqual((2, 2), (feed.view()['asked'], feed.view()['count']))
        self.assertEqual(200, (await self.get(feed.port, feed.url('hiddify').removeprefix(feed.address)))[0])
        nodes.clear()
        self.assertEqual(503, (await self.get(feed.port, path))[0])         # the application keeps what it has
        for wrong in ('/', '/x/karing', path + '/x', path.replace('karing', 'nope'),
                      '/' + feed.token):
            self.assertEqual(404, (await self.get(feed.port, wrong))[0])
        self.assertEqual(404, (await self.get(feed.port, path, host='evil.example'))[0])
        port, token = feed.port, feed.token
        await feed.close()
        again = await share_home.Feed(make, token=token, port=port, **HERE).start()
        self.addAsyncCleanup(again.close)
        self.assertEqual(feed.url('karing'), again.url('karing'))
        other = await share_home.Feed(make, token=token, port=port, **HERE).start()     # taken: any other port
        self.addAsyncCleanup(other.close)
        self.assertNotEqual(port, other.port)


class PageTests(unittest.TestCase):
    def test_every_language_says_everything(self):
        self.assertEqual({'en', 'ru', 'uk', 'de', 'es', 'fr', 'it', 'pt', 'pl', 'tr', 'zh', 'ja', 'fa', 'ar', 'hi', 'id', 'vi', 'ko', 'ur', 'bn', 'uz', 'kk',
                          'az', 'my'}, WORDS.keys())
        for language, words in WORDS.items():
            for name, text in words.items():
                with self.subTest(language=language, name=name):
                    self.assertTrue(text.strip())
                    self.assertEqual('{app}' in WORDS['en'][name], '{app}' in text)
        self.assertIn('w_allow', WORDS['ru'])

    def test_karing_is_told_to_ask_every_hour(self):
        export = share.export([stranger()], 'karing', allow_public=True)
        for client, tail in (('karing', '&update-interval=1'), ('clash-mi', '&name=Workbench')):
            page = share_page.SharePage(share.export([stranger()], client, allow_public=True), feed='http://192.168.1.5:5/t/x',
                                        **HERE)
            self.assertTrue(page._payload()['deeplink']['url'].endswith(tail), client)
        self.assertNotIn('update-interval', share_page.SharePage(export, **HERE)._payload()['deeplink']['url'])

    def test_the_page_for_the_wifi_setting(self):
        from tests.support.web_support import node_ok
        answer = dict(pac='http://192.168.1.5:5000/abc.pac', check='http://check-1.invalid/', seconds=60,
                      telegram='tg://socks?server=192.168.1.5&port=5000')
        out = json.loads(node_ok(r"""
const made = [], byId = {};
class El { constructor(tag) { this.tag = tag; this.children = []; this.textContent = this.value = ''; made.push(this); }
  append(...items) { this.children.push(...items); } replaceChildren(...items) { this.children = items; }
  addEventListener(name, action) { this.click = action; } focus() {} select() {} setSelectionRange() {} }
globalThis.document = {documentElement: {}, getElementById: id => byId[id] ||= new El(id),
  createElement: tag => new El(tag), execCommand: () => true};
Object.defineProperty(globalThis, 'navigator', {configurable: true, value: {languages: ['kk-KZ', 'en'], language: 'kk-KZ'}});
globalThis.location = {pathname: '/abc'};
let through = false, code = 200;
globalThis.fetch = async path => { if (path === '/abc.json') return {status: code, json: async () => (ANSWER)};
  if (!through) throw new TypeError('no such name'); return {ok: true}; };
""".replace('ANSWER', json.dumps(answer)) + share_home._ASSETS['/wifi.js'][1].decode() + r"""
setTimeout(async () => {
  const [copy, check] = made.filter(item => item.tag === 'button');
  const said = [];
  await copy.click(); said.push(byId.status.textContent);
  await check.click(); said.push(byId.status.textContent);
  through = true;
  await check.click(); said.push(byId.status.textContent);
  code = 403;                           // what another phone gets for the same code
  await receive(); said.push(byId.status.textContent);
  process.stdout.write(JSON.stringify({said, steps: byId.steps.children.length, lang: document.documentElement.lang,
    texts: made.map(item => item.textContent), hrefs: made.map(item => item.href).filter(Boolean)}));
}, 20);"""))
        words = WORDS['ru']                 # a phone in Kazakh gets Russian before English
        self.assertEqual([words['w_copied'], words['w_no'], words['w_ok'], words['already_used']], out['said'])
        self.assertEqual((3, 'ru', [answer['telegram']]), (out['steps'], out['lang'], out['hrefs']))
        self.assertIn(answer['pac'], out['texts'])


class ServiceTests(base.Case):
    """The actions of the interface. The home network is the loopback address here, so nothing is opened to anybody."""

    def setUp(self):
        super().setUp()
        for target, value in ((share_page, [dict(host='127.0.0.1', name='lo', network='127.0.0.0/24')]),):
            patch = mock.patch.object(target, 'addresses', return_value=value)
            patch.start()
            self.addCleanup(patch.stop)

    def strangers(self, *names, ok=True):
        nodes = [stranger(name, 443 + index) for index, name in enumerate(names)]
        self.service.store.save_public(nodes)
        self.service.remember([dict(id=node.key[:16], delay=100 - index if ok else None, code=None if ok else 'timeout')
                               for index, node in enumerate(nodes)])
        return nodes

    def test_the_best_application_comes_first(self):
        self.ok('add', text=KEY + 'Mine')
        rows = self.ok('share.advise', ids=[self.ident('Mine')])['clients']
        self.assertEqual(('karing', True, 1), tuple(rows[0][key] for key in ('id', 'one_tap', 'count')))
        # Hiddify takes a key from the clipboard or the code: its present version fails with the link of a single key.
        self.assertEqual([False], [row['one_tap'] for row in rows if row['id'] == 'hiddify'])
        self.assertTrue(rows[0]['install_qr'].startswith('<svg'))
        rows = self.ok('share.advise', ids=[self.ident('Mine')], country='RU')['clients']
        self.assertEqual('karing', rows[0]['id'])
        self.assertFalse({'happ', 'streisand', 'hiddify', 'amneziavpn'} & {row['id'] for row in rows})
        self.assertEqual('invalid_request', self.act('share.advise', group='own', country='RUS')['code'])
        self.assertEqual(1, len(self.ok('share', group='own', country='ru')['links']))

    def test_strangers_need_the_consent_and_a_proof_of_life(self):
        self.strangers('Dead', ok=False)
        self.assertEqual('public_nodes_need_consent', self.act('share', group='strangers')['code'])
        self.ok('save_options', allow_public=True)
        self.assertEqual('no_working_node', self.act('share', group='strangers')['code'])
        self.assertEqual('no_free_proxies', self.act('share', group='proxies')['code'])
        self.assertEqual('reserve_empty', self.act('share', group='reserve')['code'])
        self.strangers('A', 'B', 'C')
        reply = self.ok('share', group='strangers')
        # Several servers in one tap: only Karing takes them, and the fastest is the first.
        self.assertEqual(('karing', 3, True), (reply['client'], reply['count'], reply['strangers']))
        self.assertTrue(reply['deeplink'].startswith('karing://install-config?url='))
        self.assertIn(':445', reply['links'][0])

    def test_a_list_that_renews_itself(self):
        self.ok('save_options', allow_public=True)
        self.strangers('A', 'B')
        self.assertEqual('invalid_request', self.act('share.page', group='own', updates=True)['code'])
        self.assertEqual('no_subscription', self.act('share.page', group='servers', client='happ', updates=True)['code'])
        page = self.ok('share.page', group='servers', updates=True)
        self.assertEqual(('karing', True, True, 2), tuple(page[key] for key in ('client', 'updates', 'strangers', 'count')))
        tools = self.ok('state')['tools']
        self.assertTrue(tools['feed']['running'] and tools['page']['running'])
        feed = self.service.tools['feed'].feed
        address = feed.url('karing')
        self.ok('share.page_stop')
        self.assertTrue(feed.open)                      # the page has gone, the list stays
        self.ok('share.page', group='servers', updates=True, client='clash-mi@ios')
        self.assertIs(feed, self.service.tools['feed'].feed)
        self.ok('share.updates_stop')
        self.assertFalse(feed.open)
        self.ok('share.page', group='servers', updates=True)
        self.assertEqual(address, self.service.tools['feed'].feed.url('karing'))
        self.assertNotIn(feed.token, json.dumps(self.ok('state')))

    def test_the_servers_behind_the_address_are_tested_again(self):
        from proxy_workbench.unblock.nodes import public_nodes
        self.service.tick = .02
        self.service.private.set(phone_public=True)
        nodes, dead, tested = self.strangers('Old', 'New'), {'Old'}, []
        found = SimpleNamespace(nodes=nodes, reports=(), complete=True, removed=0, public=lambda: {})

        def check(data, pool, *, on_result, **options):
            tested.append(len(pool))
            return [SimpleNamespace(node=node, key=node.key, ok=node.name not in dead, delay=9,
                                    code='timeout' if node.name in dead else None) for node in pool]
        with mock.patch.object(controller, 'check', side_effect=check), mock.patch.object(
                public_nodes, 'collect', mock.AsyncMock(return_value=found)) as collect:
            self.assertEqual(2, self.ok('share.page', group='strangers', updates=True)['count'])
            tool = self.service.tools['feed']
            time.sleep(.2)
            self.assertEqual([], tested)            # tested a moment ago
            tool.due = 0
            base.until(lambda: self.ok('state')['jobs'] and self.ok('state')['jobs'][0]['state'] == 'done')
            # The saved ones first. So few are left that the lists are downloaded again.
            self.assertEqual(([0, 2, 2], 1), (tested, collect.await_count))
            self.assertGreater(tool.due, time.monotonic() + 3000)
        self.assertEqual(1, self.ok('share', group='strangers')['count'])

    def test_the_address_gives_the_chosen_group_and_never_the_own_keys(self):
        self.ok('save_options', allow_public=True)
        self.ok('add', text=KEY.replace('192.0.2.9', '192.0.2.77') + 'Mine')
        self.strangers('Server')
        proxy = Node.build(dict(type='socks5', server='198.51.100.7', port=1080), 'Proxy', 'public')
        self.service.store.save_group('found', [proxy])
        self.service.remember([dict(id=proxy.key[:16], delay=5, code=None)])
        reply = self.ok('share', group='proxies', client='karing')          # no link carries a proxy: a file
        self.assertEqual((1, None, None, True), (reply['count'], reply['links'], reply['deeplink'], bool(reply['file'])))
        self.assertTrue(self.ok('share.page', group='proxies', country='ru')['url'])
        found = {}
        for group in ('servers', 'proxies', 'strangers', 'own'):
            if group != 'own':
                self.ok('share.page', group=group, updates=True, client='sing-box')
            address = self.service.tools['feed'].feed.url('sing-box', group)
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(address, timeout=5) as answer:
                    body = answer.read().decode()
            except urllib.error.HTTPError as exc:
                exc.close()
                found[group] = exc.code
                continue
            found[group] = [name for name in ('192.0.2.9', '198.51.100.7', '192.0.2.77') if f'"{name}"' in body]
        self.assertEqual(dict(servers=['192.0.2.9'], proxies=['198.51.100.7'], strangers=['192.0.2.9', '198.51.100.7'],
                              own=503), found)

    def test_a_server_that_answered_long_ago_comes_last(self):
        self.service.private.set(phone_public=True)
        with mock.patch.object(self.service.store, '_clock', return_value=time.time() - 7200):
            self.strangers('A', 'B')                # B is the fastest
        a, b = (node.key[:16] for node in (stranger('A', 443), stranger('B', 444)))
        self.service.remember([dict(id=a, delay=900, code=None)])
        self.assertEqual([':443', ':444'], [link[link.index('@') + 10:][:4] for link in self.ok(
            'share', group='strangers')['links']])

    def test_the_address_of_a_subscription_goes_to_the_phone(self):
        address = 'https://provider.example/sub/secret-token'
        saved = self.service.store.add_subscription(address)
        self.assertEqual('no_subscription', self.act('share', subscription=saved.id if hasattr(saved, 'id') else saved,
                                                     client='sing-box')['code'])
        ident = self.ok('state')['subscriptions'][0]['id']
        reply = self.ok('share', subscription=ident, client='shadowrocket')
        self.assertEqual(([address], 'shadowrocket://add/' + address), (reply['links'], reply['deeplink']))
        self.assertTrue(reply['qr_svg'].startswith('<svg'))
        self.assertEqual('invalid_request', self.act('share', subscription=ident, group='own', client='happ')['code'])

    def test_the_connection_is_lent_only_while_there_is_one(self):
        self.assertEqual('not_running', self.act('share.wifi')['code'])
        self.connect('One')
        with mock.patch.object(handoff_page, 'network_state', return_value=dict(kind='public', reasons=['open_wifi'])):
            reply = self.act('share.wifi')
            self.assertEqual(('public_network', 'open_wifi'), (reply['code'], reply['reason']))
        reply = self.ok('share.wifi', minutes=5)
        self.assertTrue(reply['qr_svg'].startswith('<svg') and reply['url'].startswith('http://127.0.0.1:'))
        found = self.ok('state')['tools']['wifi']
        self.assertEqual((True, 'waiting', []), (found['running'], found['state'], found['devices']))
        self.assertNotIn(reply['url'].rpartition('/')[2], json.dumps(self.ok('state')))
        port = int(reply['address'].rpartition(':')[2])
        self.ok('share.wifi_stop')
        self.assertFalse((self.ok('state')['tools'].get('wifi') or {}).get('running'))
        with socket.socket() as probe:
            self.assertNotEqual(0, probe.connect_ex(('127.0.0.1', port)))

    def test_the_second_phone_and_a_console_join_the_first(self):
        self.connect('One')
        with mock.patch.object(share_home, 'PORTS', (0,)):
            first = self.ok('share.wifi')
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            self.assertEqual(200, opener.open(first['url'], timeout=5).status)
            second, home = self.ok('share.wifi'), self.ok('share.home')
        self.assertEqual(first['address'], second['address'])
        self.assertNotEqual(first['url'], second['url'])
        self.assertEqual(first['address'], f'{home["host"]}:{home["port"]}')
        tools = lambda: self.ok('state')['tools']['wifi']           # noqa: E731
        self.assertEqual((1, None), (len(tools()['devices']), tools()['seconds']))
        self.assertEqual('unknown_device', self.act('share.allow', address='127.0.0.7')['code'])
        self.ok('share.forget', address='127.0.0.1')
        proxied = urllib.request.build_opener(urllib.request.ProxyHandler({'http': 'http://' + first['address']}))
        with self.assertRaisesRegex(urllib.error.HTTPError, '403'):
            proxied.open('http://example.org/', timeout=5)
        self.assertEqual(['127.0.0.1'], [row['address'] for row in tools()['asking']])
        self.ok('share.allow', address='127.0.0.1')
        saved = self.service.private.get('home', {})
        self.assertEqual((['127.0.0.1'], True, home['port']), (saved['devices'], saved['on'], saved['port']))
        # The same numbers in another network are other devices: there everybody asks again.
        elsewhere = [dict(host='127.0.0.2', name='', network='127.0.0.0/24')]
        with mock.patch.object(share_page, 'addresses', return_value=elsewhere), \
                mock.patch.object(service_devices, '_keep', mock.AsyncMock()) as keep:
            self.assertEqual('127.0.0.2', self.ok('share.home')['host'])
            self.assertEqual({}, keep.await_args.args[1].devices)
        # After a restart it is back by itself, and after the person has turned it off it is not.
        self.service.loop.run(self.service.drop('wifi'))
        self.service.loop.run(service_devices.come_back(self.service))
        base.until(lambda: tools()['state'] != 'paused', 10)
        self.assertEqual((home['port'], 1), (tools()['port'], len(tools()['devices'])))
        self.ok('share.wifi_stop')
        self.service.loop.run(service_devices.come_back(self.service))
        self.assertNotIn('wifi', self.service.tools)
        self.assertEqual(dict(port=home['port']), self.service.private.get('home', {}))

    def test_a_router_gets_a_file(self):
        self.ok('add', text=KEY + 'One')
        ident = self.ok('state')['nodes'][0]['id']
        reply = self.ok('share', ids=[ident], client='router-openclash')
        body = json.loads(reply['file']['content'])
        self.assertEqual((1, None, None), (len(body['proxies']), reply['qr_svg'], reply['deeplink']))
        self.assertNotIn('external-controller', body)
        # A server of another kind says why there is no file, and AmneziaWG is not plain WireGuard.
        self.assertEqual('unsupported_protocol', self.ok('share', ids=[ident], client='router-wireguard')['skipped'][0]['code'])
        tunnel = dict(type='wireguard', server='192.0.2.5', port=51820, ip='10.0.0.2', udp=True,
                      **{'private-key': 'A' * 43 + '=', 'public-key': 'B' * 43 + '='})
        text = share.export([Node.build(tunnel, 'Home', 'personal')], 'router-wireguard').file
        self.assertTrue(text.name.endswith('.conf') and b'[Peer]' in text.content)
        with self.assertRaisesRegex(UnblockError, 'nothing_supported'):
            share.export([Node.build(dict(tunnel, **{'amnezia-wg-option': dict(jc=4, jmin=40, jmax=70)}), 'Home', 'personal')],
                         'router-wireguard')

    def test_servers_are_found_for_a_person_without_a_key(self):
        from proxy_workbench.unblock.nodes import public_nodes
        nodes = [stranger(name, 443 + index) for index, name in enumerate('ABC')]
        found = SimpleNamespace(nodes=nodes, reports=(), complete=True, removed=0, public=lambda: {})
        self.assertEqual('consent_required', self.job('share.find')['code'])
        self.assertFalse(self.ok('state')['options']['allow_public'])

        def check(data, pool, *, on_result, **options):
            rows = [SimpleNamespace(node=node, key=node.key, ok=node.name != 'B', delay=9 if node.name != 'B' else None,
                                    code=None if node.name != 'B' else 'timeout') for node in pool]
            for row in rows:
                on_result(row)
            return rows
        with mock.patch.object(public_nodes, 'collect', mock.AsyncMock(return_value=found)) as collect, \
                mock.patch.object(controller, 'check', side_effect=check):
            row = self.job('share.find', consent=True)
            self.assertEqual(('done', dict(count=2), 3), (row['state'], row['result'], row['total']), row)
            # The yes was about the phone: the computer does not begin to connect through strangers.
            self.assertFalse(self.ok('state')['options']['allow_public'])
            self.assertEqual([], self.service.connection.candidates(self.service.options()))
            ident = nodes[0].key[:16]
            self.assertEqual(1, self.ok('share', ids=[ident], client='karing')['count'])
            self.assertEqual(2, self.ok('share', group='strangers')['count'])
            self.assertEqual(2, self.job('share.find', consent=True, want=2)['result']['count'])
            self.assertEqual(1, collect.await_count)            # tested a moment ago: nobody is asked again
            with mock.patch.object(self.service, 'limits', return_value=True):
                self.assertEqual('whitelist_only', self.job('share.find', consent=True)['code'])

    def test_encrypted_dns_reaches_the_phone(self):
        page = self.ok('share.dns_page', resolver='quad9')
        self.assertTrue(page['url'].startswith('https://127.0.0.1:') and page['steps'])
        self.assertEqual('unknown_resolver', self.act('share.dns_page', resolver='x')['code'])


@unittest.skipUnless(base.LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA')
class LiveTests(unittest.TestCase):
    """The phone, the lent port, the pinned Mihomo and a server at the other end."""

    setUpClass, setUp = classmethod(base.LiveTests.setUpClass.__func__), base.LiveTests.setUp
    mihomo, request = base.LiveTests.mihomo, base.LiveTests.request

    def test_a_phone_goes_through_the_connection(self):
        _, key = self.mihomo('A')
        # Never the real settings of this computer, as in the tests of the service.
        found = service.Service(self.data, extra=self.extra, manager=base.runtime._Manager(
            None, self.data / 'system-proxy', base.system_proxy.MacOS, base.Adapter()))
        self.addCleanup(found.close)

        def ok(action, **fields):
            reply = found.act({'action': action, **fields})
            self.assertTrue(reply['ok'], reply)
            return reply
        ok('add', text=key)
        ok('start', system_proxy=False)
        base.until(lambda: ok('state')['session']['phase'] == 'connected', 30)
        with mock.patch.object(share_page, 'addresses', return_value=[
                dict(host='127.0.0.1', name='lo', network='127.0.0.0/24')]):
            reply = ok('share.wifi', minutes=1)
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(reply['url'], timeout=5) as page:
            self.assertEqual(200, page.status)
        port = int(reply['address'].rpartition(':')[2])
        # target.test exists only at the other end.
        self.assertEqual(b'the target', self.request(port))
        proxied = urllib.request.build_opener(urllib.request.ProxyHandler({'http': f'http://{reply["address"]}'}))
        with proxied.open(f'http://target.test:{self.ports[0]}/', timeout=10) as answer:
            self.assertEqual(b'the target', answer.read())
        if program := os.environ.get('PAC_CLIENT'):         # a program with the network code of Apple, see the report
            print(subprocess.run([program, reply['url'] + '.pac', f'http://target.test:{self.ports[0]}/',
                                  'http://' + found.tools['wifi'].view.__self__._check + '/'],
                                 capture_output=True, text=True, timeout=40).stdout)
        self.assertEqual('working', ok('state')['tools']['wifi']['state'])

    def test_a_console_asks_goes_through_and_is_known_after_a_restart(self):
        _, key = self.mihomo('A')

        def start():
            # Never the real settings of this computer.
            found = service.Service(self.data, extra=self.extra, manager=base.runtime._Manager(
                None, self.data / 'system-proxy', base.system_proxy.MacOS, base.Adapter()))
            self.addCleanup(found.close)
            return found

        def ok(found, action, **fields):
            reply = found.act({'action': action, **fields})
            self.assertTrue(reply['ok'], reply)
            return reply

        def fetch(address):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({'http': 'http://' + address}))
            with opener.open(f'http://target.test:{self.ports[0]}/', timeout=10) as answer:
                return answer.read()
        self.enterContext(mock.patch.object(share_page, 'addresses', return_value=[
            dict(host='127.0.0.1', name='lo', network='127.0.0.0/24')]))
        first = start()
        ok(first, 'add', text=key)
        ok(first, 'start', system_proxy=False)
        base.until(lambda: ok(first, 'state')['session']['phase'] == 'connected', 30)
        with mock.patch.object(share_home, 'PORTS', (0,)):
            reply = ok(first, 'share.home')
        address = f'{reply["host"]}:{reply["port"]}'
        with self.assertRaisesRegex(urllib.error.HTTPError, '403'):
            fetch(address)
        ok(first, 'share.allow', address='127.0.0.1')
        self.assertEqual(b'the target', fetch(address))
        self.assertEqual('working', ok(first, 'state')['tools']['wifi']['devices'][0]['state'])
        first.close()
        with self.assertRaises(OSError):                # Nothing listens for the home network when the application is closed.
            socket.create_connection((reply['host'], reply['port']), 2).close()
        second = start()
        second.loop.run(service_devices.come_back(second))
        with self.assertRaises(OSError):                # and nothing until there is a connection to lend
            socket.create_connection((reply['host'], reply['port']), 2).close()
        ok(second, 'start', system_proxy=False)
        base.until(lambda: ok(second, 'state')['tools']['wifi']['state'] != 'paused', 40)
        self.assertEqual(b'the target', fetch(address))     # the same address and port, and no new question


class GapTests(unittest.TestCase):
    def test_a_wireguard_key_goes_to_an_application_that_scans_it(self):
        node = Node.build({'type': 'wireguard', 'server': '192.0.2.5', 'port': 51820, 'ip': '10.0.0.2',
                           'private-key': 'AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=',
                           'public-key': 'AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA='}, 'Mine')
        first = ios_profile.recommend([node], country='ru')[0]      # Karing would get a file to look for
        self.assertEqual(('amneziawg', True), (first['id'], first['qr']))

    def test_a_store_without_an_application(self):
        own = [parse_link(KEY + 'Mine')]
        self.assertEqual([], ios_profile.recommend(own, country='CN'))
        everywhere = {row['id'] for row in ios_profile.recommend(own, country='tr')}
        self.assertEqual({'happ', 'streisand', 'hiddify', 'amneziavpn'},
                         everywhere - {row['id'] for row in ios_profile.recommend(own, country='ru')})


if __name__ == '__main__':
    unittest.main()
