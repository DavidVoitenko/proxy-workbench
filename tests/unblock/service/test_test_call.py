"""The trial call: what it says about servers that lose, shut out or pass nothing, and whom it asks."""
from __future__ import annotations

import asyncio
import socket
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.quality import test_call as trials
from proxy_workbench.unblock.ways import stun
from tests.unblock.service.datagram_port import ECHOES, Port, Server


class AddressTests(unittest.TestCase):
    def test_both_kinds_of_an_address(self):
        ident = b'\x01' * 12

        def told(*attributes):
            return stun.mapped_address(stun.decode(stun.encode(stun.BINDING, stun.SUCCESS, attributes, transaction=ident)))
        self.assertEqual(told((stun.ATTR_MAPPED_ADDRESS, ('203.0.113.10', 41234))), ('203.0.113.10', 41234))
        self.assertEqual(told((stun.ATTR_PLAIN_ADDRESS, stun.encode_plain_address('198.51.100.7', 5000))), ('198.51.100.7', 5000))
        self.assertIsNone(told())
        self.assertIsNone(told((stun.ATTR_MAPPED_ADDRESS, b'12')))


class WordTests(unittest.TestCase):
    def test_three_words(self):
        for numbers, word in (((0, 40, 5), 'clean'), ((1, 150, 30), 'clean'), ((0, 40, None), 'clean'),
                              ((1.1, 40, 5), 'rough'), ((0, 151, 5), 'rough'), ((0, 40, 31), 'rough'), ((20, 900, 200), 'rough'),
                              ((20.1, 40, 5), 'broken'), ((0, 1001, 5), 'broken'), ((None, None, None), 'broken'), ((100, None, None), 'broken')):
            self.assertEqual(trials.word(*numbers), word, numbers)


class StreamTests(unittest.TestCase):
    """The real sockets and the real port protocol. Only the losses decide here: a busy computer makes its own delays."""

    def setUp(self):
        self.enterContext(mock.patch.dict(trials.CLEAN, delay=60000, jitter=60000))
        self.enterContext(mock.patch.multiple(trials, SLOW=60000, LATE=5.0))

    def trial(self, port, guest=None, **options):
        if guest is not None:
            line = trials.own_line()
            self.addCleanup(line.close)
            port.lines[line.getsockname()[1]] = guest
            guest = port.number, None, line
        return trials.trial(port.number, guest=guest, **dict(dict(echoes=ECHOES, seconds=.6, again=.4, meeting=3), **options))

    def test_through_one_server(self):
        port, seen = Port(self), []
        found = self.trial(port, progress=lambda done, total: seen.append((done, total)))
        self.assertEqual((found['verdict'], found['mode'], found['closed'], found['loss_pct']), ('clean', 'one_server', False, 0))
        self.assertEqual((found['sent'], found['got'], len(found['ways'])), (60, 60, 2))
        self.assertGreaterEqual(found['bytes_total'], 2 * 60 * 160)
        self.assertLess(found['bytes_total'], trials.MOST)
        self.assertEqual(len(port.server.asked), 2, 'one question for each channel, and the stream goes to nobody else')
        self.assertTrue(all(0 <= done <= total == .6 for done, total in seen) and seen)

    def test_the_far_end_is_behind_the_other_server(self):
        port, other = Port(self), Server()
        found = self.trial(port, other)
        self.assertEqual((found['verdict'], found['mode']), ('clean', 'two_servers'))
        self.assertEqual((len(port.server.asked), len(other.asked)), (1, 1))

    def test_losses_of_either_direction(self):
        found = self.trial(Port(self, Server(lose=10)), seconds=1)
        self.assertEqual((found['verdict'], found['mode']), ('rough', 'one_server'))
        self.assertAlmostEqual(found['loss_pct'], 10, delta=2)
        found = self.trial(Port(self, Server(lose=3)), seconds=1)
        self.assertEqual(found['verdict'], 'broken')

    def test_a_bad_second_server_is_not_held_against_the_first(self):
        found = self.trial(Port(self), Server(lose=4))
        self.assertEqual((found['verdict'], found['mode'], found['loss_pct']), ('clean', 'one_server', 0))
        found = self.trial(Port(self), Server(passes=False))
        self.assertEqual((found['verdict'], found['mode']), ('clean', 'one_server'))
        found = self.trial(Port(self, Server(lose=5)), Server())
        self.assertEqual(found['verdict'], 'rough', 'the first one itself loses')

    def test_a_server_that_lets_nobody_in(self):
        """Packets from outside come in only after one has gone there. Two servers can meet that way, as apps do it."""
        found = self.trial(Port(self, Server(opened=False)), Server(opened=False))
        self.assertEqual((found['verdict'], found['mode'], found['closed']), ('clean', 'two_servers', False))
        # Every receiver sees another address of it, so nobody can know where to send the first packet.
        strict = Server(opened=False, one_address=False)
        port = Port(self, strict)
        found = self.trial(port, meeting=.5)
        self.assertEqual((found['mode'], found['closed'], found['jitter_ms']), ('short', True, None))
        self.assertEqual(found['verdict'], 'clean', 'answers come back, and most apps have servers of their own for that')
        self.assertLessEqual(len(strict.asked), 2 + 2 + 20)        # Two addresses, a greeting, and the twenty that count.
        # Somebody who is open still hears it, from an address that the packet itself tells.
        found = self.trial(port, Server())
        self.assertEqual((found['verdict'], found['mode']), ('clean', 'two_servers'))

    def test_a_server_without_datagrams(self):
        with mock.patch.object(trials, 'ASKING', .4):
            found = self.trial(Port(self, Server(passes=False)), Server())
        self.assertEqual((found['verdict'], found['mode'], found['closed'], found['got']), ('broken', 'short', False, 0))
        self.assertEqual(found['loss_pct'], 100)

    def test_strangers_and_old_packets_do_not_count(self):
        one, other = trials.Channel(trials.own_line()), trials.Channel(trials.own_line())
        for channel in (one, other):
            self.addCleanup(channel.close)
            channel.address = channel.line.getsockname()
        before = trials.Talk(one, other)
        stop = threading.Event()
        self.addCleanup(stop.set)

        def disturb():
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
                number = 0
                while not stop.wait(.005):
                    number += 1
                    for channel in (one, other):
                        for side in (0, 1):
                            line.sendto(before._pack(trials._DATA, side, number, 160), channel.address)
                        line.sendto(b'junk', channel.address)
                        line.sendto(b'', channel.address)
        threading.Thread(target=disturb, daemon=True).start()
        talk = trials.Talk(one, other)
        self.assertTrue(talk.run(.5))
        for way in talk.ways:
            self.assertEqual((way.sent, len(way.came)), (25, 25))
            self.assertLess(max(way.came), 25)

    def test_windows_tells_of_a_refused_packet(self):
        class Refused:
            def __init__(self, line):
                self._line, self._told = line, 0

            def recvfrom(self, size):
                self._told += 1
                if self._told % 3 == 1:
                    raise ConnectionResetError(10054, 'refused')
                return self._line.recvfrom(size)

            def __getattr__(self, name):
                return getattr(self._line, name)
        ends = [trials.Channel(Refused(trials.own_line())) for _ in range(2)]
        for end in ends:
            self.addCleanup(end.close)
            end.address = end.line.getsockname()
        talk = trials.Talk(*ends)
        self.assertTrue(talk.run(.4))
        self.assertEqual([len(way.came) for way in talk.ways], [20, 20])

    def test_a_limit_on_the_traffic(self):
        ends = [trials.Channel(trials.own_line()) for _ in range(2)]
        for end in ends:
            self.addCleanup(end.close)
            end.address = end.line.getsockname()
        talk = trials.Talk(*ends, most=10_000)
        talk.run(5)
        self.assertLessEqual(talk.bytes, 10_000)
        self.assertLess(talk.ways[0].sent, 15)

    def test_a_press_on_stop(self):
        stop = threading.Event()
        threading.Timer(.5, stop.set).start()
        began = time.monotonic()
        with self.assertRaises(UnblockError) as caught:
            self.trial(Port(self), Server(), seconds=60, stop=stop)
        self.assertEqual(caught.exception.code, 'cancelled')
        self.assertLess(time.monotonic() - began, 20)

    def test_a_port_that_is_gone(self):
        with socket.create_server(('127.0.0.1', 0)) as free:
            number = free.getsockname()[1]
        with self.assertRaises(UnblockError) as caught:
            trials.trial(number, seconds=.2)
        self.assertEqual(caught.exception.code, 'connection_failed')

    def test_a_password_of_the_port(self):
        port = Port(self)
        port.login = 'workbench', 'secret'
        self.assertEqual(trials.trial(port.number, port.login, echoes=ECHOES, seconds=.2)['verdict'], 'clean')
        with self.assertRaises(UnblockError):
            trials.trial(port.number, ('workbench', 'wrong'), echoes=ECHOES, seconds=.2)


class JobTests(unittest.TestCase):
    """Which servers take part, and when there is nothing to try."""

    def setUp(self):
        def node(name, server=None, **more):
            return SimpleNamespace(key=name * 16 + 'k' * 48, name=name, server=server or name, source='personal', **more)
        self.nodes = {item.key[:16]: item for item in (node('a'), node('b'), node('c'), node('d'))}
        self.delays = dict(a=10, b=20, c=30, d=40)
        self.now, self.visits, self.calls, self.recorded = 'a', [], [], []
        self.settings = dict(mode='all', strategy='auto', shield='one')
        self.silent, self.forbidden, self.choose = set(), set(), True
        session = SimpleNamespace(
            port=1080, options=None, credentials=lambda: None, permitted=lambda item, options: item.name not in self.forbidden,
            beside=self.beside, state=lambda: dict(
                current=dict(id=self.now * 16), nodes=[dict(id=item.key[:16], code=None, delay=self.delays[item.name]) for item in self.nodes.values()]))
        truth = SimpleNamespace(_asks=lambda settings: settings['mode'] != 'blocked', record_trial=lambda *row: self.recorded.append(row))
        self.service = SimpleNamespace(
            connection=SimpleNamespace(session=session, settings=self.settings), truth=truth, network=lambda: 'home',
            find=lambda ident: self.nodes[ident], options=lambda: dict(checked_only=False, shield='one'),
            exits=SimpleNamespace(needed=lambda settings: False, lately=lambda item: None), private={})
        self.answer = dict(verdict='clean', mode='two_servers')
        from proxy_workbench.unblock.service.quality import purpose
        self.enterContext(mock.patch.object(purpose, 'may_choose', lambda service: self.choose))
        self.enterContext(mock.patch.object(purpose, 'talks', lambda service, item: item.name not in self.silent))
        self.enterContext(mock.patch('proxy_workbench.unblock.service.rules.avoided', lambda *row: False))
        self.enterContext(mock.patch('proxy_workbench.unblock.nodes.profile.proven', lambda item: True))
        self.enterContext(mock.patch.object(trials, 'trial', self.trial))

    def beside(self, ways, ask, lines=None):
        self.visits.append([way[0].name for way in ways])
        self.assertEqual([*lines], [way[0].key for way in ways], 'the core has to know the datagrams of the far end')
        return ask([(way, 1080, 'guest', 'guest') for way in ways])

    def trial(self, port, login, *, guest=None, stop=None, progress=None):
        self.calls.append(guest and guest[:2])
        return dict(self.answer)

    def press(self, **fields):
        job = SimpleNamespace(progress=lambda *row: None, stopped=lambda: False)
        return asyncio.run(trials.calls_trial(self.service, job, **dict(dict(two_servers=True), **fields)))

    def fails(self, code):
        with self.assertRaises(UnblockError) as caught:
            self.press()
        self.assertEqual(caught.exception.code, code)

    def test_the_nearest_other_server_is_the_far_end(self):
        found = self.press()
        self.assertEqual((self.visits, self.calls), ([['b']], [(1080, ('guest', 'guest'))]))
        self.assertEqual((found['offer_other'], found['real_call_tried']), (False, False))
        self.assertEqual(self.recorded, [(('a' * 16, 'home'), found)])
        self.silent, self.forbidden = {'b'}, {'c'}
        self.visits.clear()
        self.press()
        self.assertEqual(self.visits, [['d']])

    def test_alone(self):
        self.nodes['b' * 16].server = self.nodes['c' * 16].server = self.nodes['d' * 16].server = 'a'
        self.press()
        self.assertEqual((self.visits, self.calls), ([], [None]), 'another door of the same machine is no far end')

    def test_a_fixed_server_is_tried_alone_and_nobody_offers_another(self):
        self.choose, self.answer = False, dict(verdict='rough', mode='one_server')
        self.assertFalse(self.press()['offer_other'])
        self.assertEqual(self.calls, [None])
        self.choose = True
        self.assertTrue(self.press()['offer_other'])
        self.silent = {'b', 'c', 'd'}
        self.assertFalse(self.press()['offer_other'], 'none of them can call')

    def test_when_there_is_nothing_to_try(self):
        self.settings['mode'] = 'blocked'
        self.fails('invalid_mode')              # It would go past the server.
        self.settings.update(mode='all', without_server=True)
        self.fails('not_running')
        self.service.connection.session = None
        self.fails('not_running')
        self.assertEqual((self.calls, self.recorded), ([], []))

    def test_the_server_changes_in_the_middle(self):
        def moved(*args, **options):
            self.now = 'b'
            return dict(self.answer)
        with mock.patch.object(trials, 'trial', moved):
            self.fails('cancelled')
        self.assertEqual(self.recorded, [], 'the numbers belong to nobody')

    def test_a_visit_that_is_ended(self):
        self.service.connection.session.beside = lambda ways, ask, lines: None
        self.press()
        self.assertEqual(self.calls, [None], 'then the server in use is tried alone')


if __name__ == '__main__':
    unittest.main()
