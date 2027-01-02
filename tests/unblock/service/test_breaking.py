"""A break of the connection is tried out: what gets out is told, and everything is as before afterwards."""
from __future__ import annotations

import asyncio
from contextlib import suppress
import socket
import struct
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import service
from proxy_workbench.unblock.service.checkup import breaking
from tests.unblock.connection.test_unblock_runtime import Options, SessionCase, kill, node, request


def listener(case, answer=None):
    """A site on this computer. Without an `answer` it takes connections and says nothing, like a network card of a VPN."""
    found, seen = socket.create_server(('127.0.0.1', 0)), []
    case.addCleanup(found.close)

    def serve():
        with suppress(OSError):
            while True:
                sock, _ = found.accept()
                seen.append(sock)
                if answer:
                    sock.recv(1024)
                    sock.sendall(answer)
                    sock.close()
    threading.Thread(target=serve, daemon=True).start()
    return found.getsockname(), seen


def resolver(case, rows=(), code=0):
    """A names service on this computer that gives these addresses and this code."""
    found, seen = socket.socket(socket.AF_INET, socket.SOCK_DGRAM), []
    found.bind(('127.0.0.1', 0))
    case.addCleanup(found.close)

    def serve():
        with suppress(OSError):
            while True:
                packet, whence = found.recvfrom(1500)
                seen.append(packet)
                answer = packet[:2] + struct.pack('!5H', 0x8180 | code, 1, len(rows), 0, 0) + packet[12:] + b''.join(
                    b'\xc0\x0c' + struct.pack('!2HIH', 1, 1, 60, 4) + socket.inet_aton(row) for row in rows)
                found.sendto(answer, whence)
    threading.Thread(target=serve, daemon=True).start()
    return found.getsockname(), seen


class HoleTests(SessionCase):
    def begin(self, **health):
        self.health(**(health or dict(a=1, b=30)))
        session = self.session()
        port = session.start([node('a'), node('b')], Options())['port']
        self.wait(lambda: self.current(session) == 'a')
        return session, port

    def refused(self, port):
        with suppress(OSError):
            return request(port) not in ('a', 'b')
        return True

    def test_nothing_gets_to_a_server_and_then_all_is_as_before(self):
        session, port = self.begin()
        sock, before = self.hold(port), (session._pool, session._live, session._options, session._reloads, session._target)
        hole = breaking.Hole(session).start()
        try:
            self.assertTrue(hole.open)
            self.assertTrue(self.closed(sock), 'an open page ends, as with a dead server')
            self.assertTrue(self.refused(port))
            time.sleep(.6)                      # The supervisor of this test asks every few hundredths of a second.
            self.assertTrue(self.refused(port), 'nobody opens the way before its time')
        finally:
            hole.close()
        self.assertFalse(hole.open)
        self.assertEqual(request(port), 'a')
        self.assertEqual((session._pool, session._live, session._options, session._reloads, session._target), before)
        time.sleep(.5)
        self.assertEqual((session.state()['state'], self.current(session)), ('on', 'a'))
        self.assertNotIn('node_failed', self.names(session), 'the break says nothing about the server')
        self.assertEqual(self.starts(), 1, 'the same core goes on')

    def test_the_person_can_disconnect_in_the_middle(self):
        session, _ = self.begin()
        hole = breaking.Hole(session).start()
        began = time.monotonic()
        self.assertEqual(session.stop()['state'], 'off')
        self.assertLess(time.monotonic() - began, 5)
        hole.close()
        self.assertIsNone(hole.error)
        self.assertEqual(session.state()['state'], 'off')

    def test_a_core_that_dies_meanwhile_comes_back_open(self):
        session, port = self.begin()
        hole = breaking.Hole(session).start()
        kill(session._core.pid)
        self.wait(lambda: not hole.open)
        hole.close()
        self.wait(lambda: session.state()['state'] == 'on' and session.state()['restarts'] == 1)
        self.wait(lambda: request(port) in ('a', 'b'))

    def test_the_way_opens_by_itself_when_nobody_says_so(self):
        session, port = self.begin()
        hole = breaking.Hole(session, limit=.3).start()
        self.wait(lambda: not hole.open)
        self.wait(lambda: request(port) == 'a')
        hole.close()

    def test_without_a_working_server_there_is_nothing_to_break(self):
        session, _ = self.begin()
        session.stop()
        with self.assertRaises(UnblockError) as caught:
            breaking.Hole(session).start()
        self.assertEqual(caught.exception.code, 'not_running')


class QuestionTests(unittest.TestCase):
    def test_an_open_connection_alone_is_no_leak(self):
        place, seen = listener(self)
        self.assertEqual(breaking.site(place, .3), 'closed')
        self.assertEqual(len(seen), 1, 'the card of a VPN takes every connection itself')

    def test_an_answer_is_a_leak(self):
        place, seen = listener(self, b'HTTP/1.1 301 Moved\r\n\r\n')
        self.assertEqual(breaking.site(place, 2), 'leaked')
        self.assertEqual(len(seen), 1)

    def test_a_computer_without_such_a_network_says_so(self):
        with mock.patch.object(breaking, '_way', lambda *_: False):
            self.assertEqual(breaking.site(('127.0.0.1', 9), .3), 'unavailable')

    def test_only_a_public_address_proves_that_a_name_went_out(self):
        for rows, code, leaked in (((), 2, False), ((), 3, False), ((), 0, False), (('198.18.0.7',), 0, False),
                                   (('10.0.0.1',), 0, False), (('185.199.108.153',), 0, True)):
            place, seen = resolver(self, rows, code)
            with self.subTest(rows=rows, code=code):
                self.assertIs(breaking._asks(place, 1), leaked)
                self.assertEqual(len(seen), 1)

    def test_the_way_of_ordinary_programs_counts_too(self):
        silent, _ = resolver(self, (), 2)
        for address, told in (('185.199.108.153', 'leaked'), ('198.18.0.9', 'closed')):
            rows = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 0))]
            with mock.patch.object(breaking, '_near', lambda: []), mock.patch.object(
                    socket, 'getaddrinfo', lambda *_, **__: rows):
                self.assertEqual(breaking.names(silent, 1), told)


class RunTests(SessionCase):
    """The whole check over a real session with an imaginary core."""

    def setUp(self):
        super().setUp()
        self.health(a=1)
        self.found = self.session(kill_switch=False)
        self.port = self.found.start([node('a')], Options(mode='all'))['port']
        self.wait(lambda: self.current(self.found) == 'a')
        self.device, self.saved, self.told = False, {}, dict(ipv4='closed', ipv6='unavailable', dns='closed')
        self.way, self.led = [], False

    def run_it(self, **more):
        async def go():
            connection = SimpleNamespace(
                session=self.found, stopping=False, _turn=asyncio.Lock(), captured=lambda: self.device,
                view=lambda: dict(phase='connected', way='key', system_proxy=self.led))
            self.connection = connection
            found = SimpleNamespace(connection=connection, private=SimpleNamespace(get=lambda name, default: self.saved))
            asks = {name: lambda name=name: self.answer(name) for name in breaking.CHANNELS}
            return await breaking.run(found, **dict(dict(seconds=.5, pause=.1, asks=asks), **more))
        return asyncio.run(go())

    def answer(self, name):
        with suppress(OSError):
            self.way.append(request(self.port) == 'a')
        self.locked = self.connection._turn.locked()
        return self.told[name]

    def test_nothing_went_out(self):
        self.found.kill_switch = self.device = True
        result = self.run_it()
        self.assertEqual((result['status'], result['fixes'], result['restored']), ('closed', [], True))
        self.assertGreater(result['rounds'], 1, 'it goes on asking until the time is over')
        self.assertFalse(any(self.way), 'a question during the break got to the server')
        self.assertTrue(self.locked, 'the watch of the connection would look for another server meanwhile')
        self.assertEqual(request(self.port), 'a')

    def test_a_long_break_is_told_apart(self):
        self.device = True
        result = self.run_it()
        self.assertEqual((result['status'], result['fixes']), ('later', ['kill_switch']))

    def test_a_leak_names_what_closes_it(self):
        self.told.update(ipv4='leaked', dns='leaked')
        result = self.run_it()
        self.assertEqual((result['status'], result['fixes'], result['browser']), ('leaked', ['device', 'kill_switch'], None))
        self.assertEqual(result['channels'], dict(ipv4='leaked', ipv6='unavailable', dns='leaked'))
        self.led = True
        self.assertIs(self.run_it()['browser'], False, 'the system gives its settings back when no server answers')
        self.found.kill_switch = True
        result = self.run_it()
        self.assertEqual((result['browser'], result['fixes']), (True, ['device']))
        self.saved = dict(kill_switch=False)    # The person has switched it off, so the whole computer does not bring it.
        self.assertEqual(self.run_it()['fixes'], ['device', 'kill_switch'])
        self.device, self.found.kill_switch = True, False
        self.assertEqual(self.run_it()['fixes'], ['kill_switch'])

    def test_one_leak_in_any_round_is_enough(self):
        answers = iter(['closed', 'leaked'])
        asks = dict(ipv4=lambda: next(answers, 'closed'), ipv6=lambda: 'closed', dns=lambda: 'closed')
        self.assertEqual(self.run_it(asks=asks)['channels']['ipv4'], 'leaked')

    def test_whoever_sends_only_some_sites_through_the_server_is_told_so(self):
        self.found.reload([node('a')], Options(mode='blocked'))
        self.wait(lambda: self.current(self.found) == 'a')
        result = self.run_it()
        self.assertEqual((result['status'], self.way), ('chosen', []))

    def test_a_break_that_was_cut_short_gives_no_answer(self):
        def ends():
            self.found.stop()
            return 'closed'
        with self.assertRaises(UnblockError) as caught:
            self.run_it(asks=dict.fromkeys(breaking.CHANNELS, ends))
        self.assertEqual(caught.exception.code, 'interrupted')

    def test_a_failure_opens_the_way_again(self):
        def fails():
            raise RuntimeError
        with self.assertRaises(RuntimeError):
            self.run_it(asks=dict.fromkeys(breaking.CHANNELS, fails))
        self.assertEqual(request(self.port), 'a')


class ActionTests(unittest.TestCase):
    def test_the_person_is_warned_first_and_nothing_runs_without_a_connection(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        found = service.Service(folder.name).open()
        self.addCleanup(found.close)
        self.assertEqual(found.act(dict(action='check.break'))['code'], 'confirmation_required')
        self.assertEqual(found.act(dict(action='check.break', confirm=True))['code'], 'not_running')


if __name__ == '__main__':
    unittest.main()
