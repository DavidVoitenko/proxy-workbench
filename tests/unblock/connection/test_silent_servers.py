"""No server answers any more, and no machine says "no" either: the worst line there is. What the session does and says.

On Windows every refused connection looks like this for two seconds, and behind a dead router all of them do for ever. The
window went on saying "connected" for 27 seconds then, while no page opened.
"""
from dataclasses import replace
import os
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.profile import Options
from tests.unblock.connection import test_unblock_elevated as card_tests, test_unblock_runtime as runtime_tests
from tests.unblock.service import test_unblock_service as service_tests

FAST, node = runtime_tests.FAST, runtime_tests.node


class Silent(runtime_tests.SessionCase):
    def begin(self, **timing):
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, probe=3600, hesitate=.2, retry=1.5, hush=1, **timing))
        session.start([node('a'), node('b')], Options())
        self.wait(lambda: self.current(session) == 'a' and session._heard)
        return session

    def test_the_first_silence_counts_and_the_session_says_so(self):
        session = self.begin(failures=3, timeout=1)
        self.assertFalse(session.state()['silent'])
        before = len(self.asked())
        self.health(traffic='silent')                   # Both time out from now on.
        self.wait(lambda: session.state()['silent'])
        self.assertEqual(session.state()['state'], 'on', 'it has not been given up yet')
        self.assertIn('probe_failed', self.names(session))
        self.wait(lambda: session.state()['state'] == 'no_node', 12)
        # The question that raised the doubt and two more, not that one and three more.
        self.assertLessEqual(self.asked()[before:].count('Open'), 4)
        self.assertEqual(self.names(session).count('probe_failed'), 1)
        self.health(a=1, b=30)
        self.wait(lambda: session.state()['state'] == 'on' and not session.state()['silent'])

    def test_a_question_without_an_answer_says_nothing_while_bytes_come_back(self):
        session = self.begin(failures=3, timeout=1)
        with session._lock:
            session._failed, session._heard = 1, time.monotonic()
            self.assertFalse(session.state()['silent'])
            session._heard -= 60
            self.assertTrue(session.state()['silent'])
            session._failed = 0
            self.assertFalse(session.state()['silent'])


@unittest.skipUnless(os.name == 'posix', 'the stand-in for the administrator speaks over a Unix socket')
class Card(card_tests.DeviceCase):
    """The whole computer goes through a card, and every server behind it is gone."""

    def begin(self, **more):
        self.health(tun='up', a=1)
        session = self.session(**more)
        session.rule = SimpleNamespace(back=lambda: self.open, past=lambda: True, server=lambda *_: True, paused=False)
        session.start([node('a')], Options(tun=True))
        self.assertEqual((session.state()['state'], session.state()['direct']), ('on', False))
        return session

    def lose(self, session):
        self.health(tun='up')
        self.wait(lambda: session.state()['state'] == 'no_node')

    def test_without_a_promise_the_computer_goes_directly_until_a_server_answers(self):
        self.open = True
        session = self.begin(kill_switch=False)
        self.lose(session)
        self.wait(lambda: session.state()['direct'])
        self.assertEqual(session.state()['device'], 'on', 'the card stays, or its return would need a password')
        self.health(tun='up', a=1)
        self.wait(lambda: session.state()['state'] == 'on' and not session.state()['direct'])
        self.assertEqual(self.questions, 1)

    def test_the_card_itself_is_no_reason_to_give_up(self):
        """Windows tells of a new network when our own card comes up, here at the worst moment: together with the first
        answer. The connection was ended with "no server works" then, and it worked."""
        self.health(tun='up', a=1)
        session = self.session(on_event=lambda row: row['event'] == 'node_found' and session.notify('network'))
        self.assertEqual(session.start([node('a')], Options(tun=True))['state'], 'on')
        self.assertEqual(session.reload([node('a')], Options(tun=True, block_quic=True))['state'], 'on')

    def test_a_promise_keeps_it_closed(self):
        for name, more in (('the lock of the card', dict(kill_switch=True)), ('the rule', dict(kill_switch=False))):
            with self.subTest(name):
                self.open = more['kill_switch']
                session = self.begin(**more)
                self.lose(session)
                time.sleep(.3)
                self.assertFalse(session.state()['direct'])
                # Taking the promise back opens the way, and giving it again closes it.
                session.kill_switch, self.open = False, True
                self.wait(lambda: session.state()['direct'])
                self.open = False
                self.wait(lambda: not session.state()['direct'])
                session.stop()

    def test_a_search_for_another_way_keeps_it_closed(self):
        self.open = True
        session = self.begin(kill_switch=False)
        session.waits = lambda: True
        self.lose(session)
        time.sleep(.3)
        self.assertFalse(session.state()['direct'])


@unittest.skipUnless(os.name == 'posix', 'the stand-in for the administrator speaks over a Unix socket')
class PortOfTheAdministrator(card_tests.DeviceCase):
    """macOS keeps a port for half a minute after a core of the administrator has used it, and gives it to him alone. Every
    return of a dead core took 38 seconds there, and the whole computer was without internet meanwhile.
    """

    def begin(self, **more):
        self.health(tun='up', a=1)
        session = self.session(kill_switch=True, **more)
        session.start([node('a')], Options(tun=True))
        self.assertEqual(session.state()['state'], 'on')
        taken, real = session.port, runtime.Barrier

        def barrier(port=0, **options):
            if port == taken:
                raise UnblockError('port_unavailable')
            return real(port, **options)
        self.enterContext(mock.patch.object(runtime, 'Barrier', barrier))
        return session, taken

    def test_a_dead_core_is_replaced_at_once_on_the_same_port(self):
        session, port = self.begin(timing=replace(FAST, restart=(.1, 60)))
        os.kill(self.core_pid(), 9)
        self.wait(lambda: session.state()['restarts'] == 1 and session.state()['state'] == 'on', 20)
        self.assertEqual((session.port, runtime_tests.request(port)), (port, 'a'))
        self.assertEqual(self.questions, 1)

    def test_the_next_start_with_a_card_keeps_the_port(self):
        session, port = self.begin()
        session.stop()
        session.start([node('a')], Options(tun=True))
        self.assertEqual((session.port, runtime_tests.request(port)), (port, 'a'))

    def test_without_the_card_the_connection_goes_on_at_another_port(self):
        session, port = self.begin()
        session.reload([node('a')], Options())
        self.assertNotEqual(session.port, port)
        self.assertEqual((session.state()['state'], session.state()['device']), ('on', None))
        self.assertEqual(runtime_tests.request(session.port), 'a')
        self.wait(lambda: not [item for item in self.left() if item == 'process'])

    def test_a_closed_internet_moves_before_the_card_goes(self):
        """The browser is sent to the new port first, so there is no moment in which it is sent nowhere."""
        session, port = self.begin()
        with mock.patch.object(runtime.sys, 'platform', 'darwin'):
            session.part_port()
        moved = session.port
        self.assertNotEqual(moved, port)
        self.assertIn(b'503', runtime_tests.refusal(moved))
        session.reload([node('a')], Options())
        self.assertEqual((session.port, runtime_tests.request(moved)), (moved, 'a'))

    def test_a_wall_that_cannot_be_built_gives_the_computer_back(self):
        session, _ = self.begin()
        device = session._device
        with mock.patch.object(session, '_drop_core', side_effect=UnblockError('port_unavailable')):
            with session._op, self.assertRaises(UnblockError):
                session._wall(Options())
        self.assertTrue(device._ended.is_set(), 'the process of the administrator would keep everything closed')


class Window(service_tests.Case):
    def test_the_window_does_not_say_connected_while_nothing_answers(self):
        self.connect('One', system_proxy=True)
        service_tests.until(lambda: self.view()['sites'] == 'connection')
        service_tests.until(self.service.connection.steady)
        state = self.sessions[-1].state
        with mock.patch.object(self.sessions[-1], 'state', lambda: dict(state(), silent=True)):
            view = self.view()
            self.assertEqual((view['phase'], view['sites'], view['address_hidden']), ('reconnecting', 'closed', None))
        with mock.patch.object(self.sessions[-1], 'state', lambda: dict(state(), state='no_node', direct=True)):
            self.assertEqual((self.view()['phase'], self.view()['sites']), ('reconnecting', 'direct'))
        self.assertEqual(self.view()['phase'], 'connected')

    def test_nothing_is_closed_while_the_system_still_asks_for_a_password(self):
        """Sites go directly until the person has answered, and the window said that they are closed."""
        self.connect('One', device=True)
        self.assertEqual(self.view()['sites'], 'connection')
        state = self.sessions[-1].state
        for device, sites in ((None, 'direct'), ('asking', 'direct'), ('on', 'closed')):
            with mock.patch.object(self.sessions[-1], 'state', lambda: dict(state(), state='starting', device=device)):
                self.assertEqual(self.view()['sites'], sites, device)


if __name__ == '__main__':
    unittest.main()
