"""The sign-in page of a strange network gets a way out of its own, and nothing else does."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.gateway import launch_browser
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import service
from proxy_workbench.unblock.service.checkup import sign_in

PAGE = '<html><form method="post" action="{form}"><input name="room"></form>{more}</html>'


class Hotel:
    """The whole internet as a guest sees it. Before the sign-in each page without encryption is answered by the hotel."""

    def __init__(self, how='redirect', form='/login', more='', portal='wifi.harbor-hotel.example'):
        self.how, self.form, self.more, self.portal = how, form, more, portal
        self.signed, self.asked, self.pages, self.held = False, [], [], []

    async def dial(self, host, port):
        self.asked.append((host, port))
        if host == 'gone.example':
            raise OSError
        return await asyncio.open_connection('127.0.0.1', self.port)

    async def start(self):
        self.server = await asyncio.start_server(self.serve, '127.0.0.1', 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def serve(self, reader, writer):
        host = self.asked[-1][0]
        with suppress(EOFError, OSError):
            head = await reader.readuntil(b'\r\n\r\n')
            self.pages.append((host, head))
            path = head.split(b' ')[1].decode()
            size = next((int(row.split(b':')[1]) for row in head.lower().split(b'\r\n') if row.startswith(b'content-length')), 0)
            sent = await reader.readexactly(size)
            writer.write(self.answer(host, path, sent))
            await writer.drain()
        writer.close()

    def answer(self, host, path, sent):
        def page(text, status='200 OK', *heads):
            body = text.encode()
            return ('\r\n'.join([f'HTTP/1.1 {status}', 'Content-Type: text/html', f'Content-Length: {len(body)}', *heads, '', ''])
                    ).encode() + body
        if path == '/login' and b'room=12' in sent:
            self.signed = True
            return page('thank you')
        form = PAGE.format(form=self.form, more=self.more)
        if host in ('example.com', 'connectivitycheck.gstatic.com'):
            if self.signed:
                return page('<title>Example Domain</title>')
            return page('', '302 Found', f'Location: http://{self.portal}/start') if self.how == 'redirect' else page(self.how or form)
        return page(form)


class GateCase(unittest.IsolatedAsyncioTestCase):
    async def gate(self, **hotel):
        self.hotel = await Hotel(**hotel).start()
        self.addAsyncCleanup(self.end)
        self.way = sign_in.Gate(dial=self.hotel.dial)
        await self.way.start()
        return self.way

    async def end(self):
        await self.way.close()
        self.hotel.server.close()

    async def get(self, url, head='', method='GET', body=b''):
        reader, writer = await asyncio.open_connection('127.0.0.1', self.way.port)
        try:
            host = url.split('/')[2] if '://' in url else url
            writer.write(f'{method} {url} HTTP/1.1\r\nHost: {host}\r\n{head}Content-Length: {len(body)}\r\n\r\n'.encode() + body)
            async with asyncio.timeout(5):
                return await reader.read()
        finally:
            writer.close()

    def names(self):
        return {host for host, _ in self.hotel.asked}


class GateTests(GateCase):
    async def test_only_the_page_of_the_network_opens(self):
        way = await self.gate()
        self.assertIn(b'403', await self.get('http://wifi.harbor-hotel.example/start'), 'nothing is known about it yet')
        self.assertEqual(await way.look(), 'page')
        self.assertIn(b'<form', await self.get('http://wifi.harbor-hotel.example/start'))
        before = [*self.hotel.asked]
        for url in ('http://news.example/', 'http://wifi.harbor-hotel.example:8080/', 'http://example.com:8080/',
                    'http://mail.example.com/', 'https://news.example/', 'ftp://wifi.harbor-hotel.example/', '/start',
                    'http://127.0.0.1/', 'http://localhost/', 'http://0x7f.1/', 'http://[::1]/', 'http://198.18.0.1/'):
            self.assertTrue((await self.get(url)).startswith(b'HTTP/1.1 403 '), url)
        for name in ('news.example:443', 'example.com:443', 'wifi.harbor-hotel.example:22', '127.0.0.1:443'):
            self.assertTrue((await self.get(name, method='CONNECT')).startswith(b'HTTP/1.1 403 '), name)
        self.assertEqual(self.hotel.asked, before, 'a refused site was asked for all the same')

    async def test_the_sign_in_is_noticed(self):
        way = await self.gate()
        await way.look()
        self.assertIn(b'thank you', await self.get('http://wifi.harbor-hotel.example/login', method='POST', body=b'room=12'))
        self.assertEqual(await way.look(), 'open')

    async def test_a_network_without_a_redirect_leads_on_by_its_page(self):
        for text in ('<meta http-equiv="refresh" content="0; url=http://door.harbor.example/a?b=1&amp;c=2">',
                     "<script>window.location.href = 'http://door.harbor.example/'</script>",
                     '<script>location.replace("http://door.harbor.example/")</script>',
                     '<FORM METHOD=post ACTION=http://door.harbor.example/in>', '<iframe src="http://door.harbor.example/">'):
            with self.subTest(text=text):
                way = await self.gate(how=text)
                self.assertTrue((await self.get('http://door.harbor.example/')).startswith(b'HTTP/1.1 403 '))
                self.assertEqual(await way.look(), 'page')
                self.assertTrue((await self.get('http://door.harbor.example/')).startswith(b'HTTP/1.1 200 '))

    async def test_the_form_of_the_page_opens_before_the_window_can_press_it(self):
        way = await self.gate(form='http://192.168.88.1:8002/login')
        await way.look()
        reader, writer = await asyncio.open_connection('127.0.0.1', way.port)
        writer.write(b'GET http://wifi.harbor-hotel.example/start HTTP/1.1\r\nHost: wifi.harbor-hotel.example\r\n\r\n')
        found = b''
        while b'192.168.88.1' not in found:
            found += await reader.read(100)
        self.assertTrue(way.opens('192.168.88.1', 8002))
        writer.close()
        self.assertIn(b'thank you', await self.get('http://192.168.88.1:8002/login', method='POST', body=b'room=12'))

    async def test_a_frame_inside_of_the_page_is_no_part_of_it(self):
        way = await self.gate(more='<iframe src="https://frame.adverts.example/"></iframe>')
        await way.look()
        await self.get('http://wifi.harbor-hotel.example/start')
        self.assertFalse(way.opens('frame.adverts.example', 443))
        self.assertFalse(way.opens('track.adverts.example', 443), 'one frame would bring everything of its owner along')

    async def test_a_page_cannot_lead_to_this_computer(self):
        for place in ('http://127.0.0.1:8899/api', 'http://localhost/', 'http://0/', 'http://[::1]/', 'file:///etc/passwd',
                      'http://169.254.169.254/latest', 'http://[::ffff:127.0.0.1]/'):
            way = await self.gate(how=f'<form action="{place}">')
            await way.look()
            self.assertEqual(way.places.keys(), {'example.com', 'connectivitycheck.gstatic.com'}, place)

    async def test_a_name_that_leads_to_this_computer_is_refused_too(self):
        way, loop = sign_in.Gate(), asyncio.get_running_loop()
        with mock.patch.object(loop, 'getaddrinfo', mock.AsyncMock(return_value=[(2, 1, 6, '', ('127.0.0.1', 80))])):
            with self.assertRaises(OSError):
                await way._dial('wifi.harbor-hotel.example', 80)

    async def test_other_names_of_the_same_owner_belong_to_the_page(self):
        way = await self.gate()
        await way.look()
        self.assertTrue(way.opens('static.harbor-hotel.example', 443))
        self.assertFalse(way.opens('static.harbor-hotel.example', 8080))
        self.assertFalse(way.opens('www.example.com', 80), 'the check address brings nobody along')
        self.assertFalse(way.opens('fonts.gstatic.com', 443))
        for host, owner in (('a.b.example.com', 'example.com'), ('a.hotel.co.uk', 'hotel.co.uk'), ('co.uk', 'co.uk'),
                            ('192.168.1.1', None), ('fd00::1', None), ('router', None)):
            self.assertEqual(sign_in._owner(host), owner, host)

    async def test_what_the_page_wants_besides_waits_for_the_person(self):
        way = await self.gate()
        await self.get('cdn.scripts.example:443', method='CONNECT')
        self.assertEqual([*way.asked], [], 'before its page the network has asked for nothing')
        await way.look()
        for name in ('cdn.scripts.example', 'optimizationguide-pa.googleapis.com', 'login.provider.example'):
            await self.get(name + ':443', method='CONNECT')
        self.assertEqual([*way.asked], ['cdn.scripts.example', 'login.provider.example'])
        with self.assertRaises(UnblockError):
            way.allow('news.example')
        way.allow('cdn.scripts.example')
        self.assertTrue(way.opens('cdn.scripts.example', 443))
        self.assertEqual([*way.asked], ['login.provider.example'])

    async def test_a_page_of_endless_beginnings_holds_nobody_up(self):
        way = await self.gate()
        began = time.monotonic()
        for text in (b'<meta ' * 90000, b'<form action=' * 40000, b'location=' * 58000):
            way._learn('http://wifi.harbor-hotel.example/', 200, [], text[:16384 + sign_in.LINE])
        self.assertLess(time.monotonic() - began, 5)

    async def test_an_address_that_comes_in_two_parts_is_found(self):
        way = await self.gate()
        source, target = asyncio.StreamReader(), mock.Mock(drain=mock.AsyncMock())
        source.feed_data(b'x' * 16380 + b'<form action="http://door.harbor.example:8080/in">')
        source.feed_eof()
        await way._copy(source, target, ('http://wifi.harbor-hotel.example/', 200, []))
        self.assertTrue(way.opens('door.harbor.example', 8080))

    async def test_a_page_opens_only_so_many_sites_by_itself(self):
        way = await self.gate(how=''.join(f'<iframe src="http://door.site{number}.example/">' for number in range(40)))
        await way.look()
        self.assertEqual(len(way.places), sign_in.MOST + 2)

    async def test_a_tunnel_ends_with_the_window(self):
        way = await self.gate()
        await way.look()
        with mock.patch.object(self.hotel, 'answer', lambda *_: b'never'):
            reader, writer = await asyncio.open_connection('127.0.0.1', way.port)
            writer.write(b'CONNECT wifi.harbor-hotel.example:443 HTTP/1.1\r\n\r\n')
            self.assertIn(b' 200 ', await reader.readuntil(b'\r\n\r\n'))
            await asyncio.wait_for(way.close(), 3)
            self.assertEqual(await asyncio.wait_for(reader.read(), 3), b'')
            writer.close()

    async def test_the_second_address_counts_only_where_the_first_is_closed(self):
        way = await self.gate()
        self.hotel.signed = True
        dial = self.hotel.dial

        async def closed(host, port):
            if host == 'example.com':
                raise OSError
            return await dial(host, port)
        way._connect = closed
        with mock.patch.object(Hotel, 'answer', lambda *_: b'HTTP/1.1 204 No Content\r\n\r\n'):
            self.assertEqual(await way.look(), 'open')
        way._connect = dial                     # Some hotels let the second one out for everybody, without a sign-in.
        self.hotel.signed = False
        self.assertEqual(await way.look(), 'page')

    async def test_a_network_that_is_silent(self):
        way = await self.gate()
        way._connect = mock.AsyncMock(side_effect=OSError)
        self.assertIsNone(await way.look())


class Window:
    """The browser of a guest. `process` ends when he closes it."""

    def __init__(self):
        self.ended = None

    def poll(self):
        return self.ended

    def terminate(self):
        self.ended = 0

    def wait(self, _):
        return 0


class SignInTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.found = service.Service(Path(folder.name)).open()
        self.addCleanup(self.found.close)
        self.loop, self.attempt = self.found.loop, sign_in.attempt(self.found)
        self.hotel = self.loop.run(Hotel().start())
        self.window, self.profile = Window(), tempfile.TemporaryDirectory()
        self.addCleanup(self.profile.cleanup)
        self.installed = {'chrome': '/browser'}
        self.launched = mock.Mock(return_value=(self.window, self.profile))
        self.enterContext(mock.patch.object(launch_browser, 'installed', lambda: self.installed))
        self.enterContext(mock.patch.object(launch_browser, 'launch_isolated', self.launched))
        made = sign_in.Gate.__init__
        self.enterContext(mock.patch.object(sign_in.Gate, '__init__', lambda gate: made(gate, dial=self.hotel.dial)))
        self.enterContext(mock.patch.object(sign_in, 'LOOK', .05))
        self.enterContext(mock.patch.object(sign_in.SignIn.start, '__defaults__', (600, .05, sign_in.Gate, None)))

    def act(self, action, **fields):
        return self.found.act(dict(action=action, **fields))

    def until(self, state):
        end = time.monotonic() + 8
        while (view := self.act('sign_in.status'))['state'] != state:
            self.assertLess(time.monotonic(), end, view)
            time.sleep(.02)
        return view

    def test_it_closes_by_itself_after_the_sign_in(self):
        self.assertEqual(self.act('sign_in.status')['state'], 'idle')
        self.launched.assert_not_called()
        view = self.act('sign_in.start')
        self.assertEqual((view['ok'], view['state'], view['active'], view['own']), (True, 'running', True, False))
        self.assertGreater(view['left'], 590)
        path, way, page = self.launched.call_args.args
        self.assertEqual((path, page), ('/browser', 'http://example.com/'))
        self.assertRegex(way, r'^http://127\.0\.0\.1:\d+$')
        self.hotel.signed = True
        view = self.until('signed_in')
        self.assertEqual((view['active'], view['goes_on'], self.window.ended), (False, False, 0))
        self.assertFalse(Path(self.profile.name).exists(), 'the folder of the window is left')
        with self.assertRaises(OSError):
            self.loop.run(asyncio.open_connection('127.0.0.1', int(way.rpartition(':')[2])))

    def test_a_search_that_waits_goes_on_at_once(self):
        self.found.auto._vain = SimpleNamespace(ask=1e12, probe=1e12, place=self.found.network(), new=None, probes=0)
        self.act('sign_in.start')
        self.hotel.signed = True
        self.assertTrue(self.until('signed_in')['goes_on'])
        self.assertTrue(self.found.auto._vain is None or self.found.auto._vain.ask < 1e12)

    def test_the_time_ends(self):
        self.enterContext(mock.patch.object(sign_in.SignIn.start, '__defaults__', (.2, .05, sign_in.Gate, None)))
        self.act('sign_in.start')
        self.until('timeout')
        self.assertEqual(self.window.ended, 0)

    def test_the_person_closes_the_window_or_stops(self):
        self.act('sign_in.start')
        self.window.ended = 0
        self.until('closed')
        self.window.ended = None
        self.act('sign_in.start')
        self.assertEqual(self.act('sign_in.stop')['state'], 'stopped')
        self.assertEqual(self.window.ended, 0)

    def test_an_open_network_needs_no_window(self):
        self.hotel.signed = True
        self.assertEqual(self.act('sign_in.start')['state'], 'open')
        self.launched.assert_not_called()

    def test_without_such_a_browser_the_usual_one_helps_only_while_nothing_is_hidden(self):
        self.installed = {}
        with mock.patch('webbrowser.open', return_value=True) as usual:
            view = self.act('sign_in.start')
            self.assertEqual((view['state'], view['own']), ('running', True))
            usual.assert_called_once_with('http://example.com/')
            self.act('sign_in.stop')
            self.act('save_options', hide_address=True)
            self.assertEqual(self.act('sign_in.start')['code'], 'shows_address')
            self.assertEqual(self.act('sign_in.start', agree=True)['state'], 'no_browser')
            usual.assert_called_once()

    def test_a_hidden_address_needs_a_yes(self):
        self.act('save_options', hide_address=True)
        self.assertEqual(self.act('sign_in.start')['code'], 'shows_address')
        self.assertEqual(self.hotel.asked, [])
        self.assertEqual(self.act('sign_in.start', agree=True)['state'], 'running')

    def test_the_card_of_the_whole_computer_would_take_the_window_too(self):
        with mock.patch.object(self.found.connection, 'captured', lambda: True):
            self.assertEqual(self.act('sign_in.start')['state'], 'whole')
        self.assertEqual(self.hotel.asked, [])

    def test_one_more_site_opens_by_a_press(self):
        self.assertEqual(self.act('sign_in.allow', host='cdn.example')['code'], 'not_running')
        self.act('sign_in.start')
        self.attempt.gate._note('cdn.example')
        self.assertEqual(self.act('sign_in.status')['asked'], ['cdn.example'])
        self.assertEqual(self.act('sign_in.allow', host='news.example')['code'], 'invalid_request')
        self.assertEqual(self.act('sign_in.allow', host='cdn.example')['asked'], [])
        self.assertTrue(self.attempt.gate.opens('cdn.example', 443))


class WindowTests(unittest.TestCase):
    def test_the_window_has_no_way_past_the_port_and_leaves_no_folder(self):
        with mock.patch.dict('os.environ', {'HTTPS_PROXY': 'http://other.example:1', 'no_proxy': '*'}), mock.patch.object(
                launch_browser.subprocess, 'Popen', wraps=launch_browser.subprocess.Popen) as started:
            process, profile = launch_browser.launch_isolated(sys.executable, 'http://127.0.0.1:9', 'http://example.com/')
        command, env = started.call_args.args[0], started.call_args.kwargs['env']
        self.assertEqual(command[1], '--proxy-server=http://127.0.0.1:9')
        self.assertEqual(command[-1], '--app=http://example.com/')
        for flag in ('--proxy-bypass-list=<-loopback>', '--webrtc-ip-handling-policy=disable_non_proxied_udp', '--disable-quic'):
            self.assertIn(flag, command)
        # Chrome puts a warning about these over every page.
        self.assertFalse([flag for flag in command if flag.startswith(('--host-resolver-rules', '--no-sandbox', '--ignore-cert'))])
        self.assertIn('"translate": {"enabled": false}', (Path(profile.name) / 'Default/Preferences').read_text())
        self.assertFalse([key for key in env if key.lower().endswith('_proxy')])
        self.assertTrue(Path(profile.name).is_dir())
        launch_browser.close_isolated(process, profile)
        self.assertIsNotNone(process.poll())
        self.assertFalse(Path(profile.name).exists())


class BlockedTests(unittest.TestCase):
    def test_this_computer_in_every_form(self):
        for bad in ('', None, 'localhost', 'a.localhost', '127.0.0.1', '127.1', '0177.0.0.1', '0x7f.0.0.1', '2130706433', '0.0.0.0',
                    '169.254.169.254', '198.18.0.1', '[::1]', '::', 'fe80::1', 'fdfe:dcba::1', '[::ffff:127.0.0.1]', 'a b', 'a@b',
                    'a' * 256):
            self.assertTrue(sign_in.blocked_host(bad), bad)
        for good in ('wifi.hotel.example', '192.168.1.1', '10.0.0.1', '8.8.8.8', 'router', '2001:db8::1', 'my_portal.example'):
            self.assertFalse(sign_in.blocked_host(good), good)


if __name__ == '__main__':
    unittest.main()
