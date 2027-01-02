"""The server that suits stays, and a faster one is offered once, only for a download that the server makes slow."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import re
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import runtime_faster
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.connection import test_unblock_runtime as base
from tests.unblock.connection.test_unblock_runtime import node


@dataclass(frozen=True)
class Options(base.Options):
    game_mode: bool = False
    guests: tuple = ()
    allow_public: bool = False


PROFILE = SimpleNamespace(**dict(vars(base.PROFILE), Options=Options))


class SuitingTests(base.SessionCase):
    """With the fake core: who suits carries the traffic, also after a look at all servers, and after the end of another one."""

    def connect(self, *names, **options):
        session = self.session(profile=PROFILE)
        nodes = [node(name) for name in names]
        session.start(nodes, Options(**options))
        self.wait(lambda: all(row['code'] != 'not_checked' for row in session.state()['nodes']))
        return session, {item.name: item.key[:16] for item in nodes}

    def look_again(self, session):
        """What a change of the network does: everybody is asked, and the traffic goes to the best one."""
        asked = len(self.asked())
        session._sweep_now = True
        session._kick.set()
        self.wait(lambda: len(self.asked()) >= asked + 3 and not session._sweep_now)
        time.sleep(.3)

    def test_who_suits_takes_over_and_stays(self):
        self.health(a=1, b=40, c=60)
        session, ids = self.connect('a', 'b', 'c')
        self.wait(lambda: self.current(session) == 'a')
        self.assertTrue(session.prefer({ids['c']: 1, ids['b']: 2}))
        self.assertEqual(self.current(session), 'c')
        self.look_again(session)
        self.assertEqual(self.current(session), 'c', 'the quickest answer has taken the traffic back')
        self.health(a=1, b=40)                                  # It dies. The next one that suits is slower than `a`.
        self.wait(lambda: self.current(session) == 'b')
        self.health(a=1, b=40, c=60)
        self.look_again(session)
        self.assertEqual(self.current(session), 'b', 'somebody who suits stays, also when the first one is back')
        session.prefer({})
        self.assertEqual(self.current(session), 'b', 'nothing is cut off by the end of the choice')
        self.look_again(session)
        self.assertEqual(self.current(session), 'a')

    def test_the_watch_shares_nothing_with_the_rest_of_the_session(self):
        """All parts of a session are one object. A name that two of them use ends the thread that reads the traffic."""
        from proxy_workbench.unblock.connection import runtime, runtime_apart, runtime_guests, runtime_wake
        self.health(a=1)
        session, _ = self.connect('a')
        mine = {name for name in runtime_faster.Faster._forget_speed.__code__.co_names if name.startswith('_')}
        self.assertIn('_offer', mine)
        for module in (runtime, runtime_apart, runtime_guests, runtime_wake):
            text = Path(module.__file__).read_text(encoding='utf-8')
            written = {name for name in mine if re.search(rf'self\.{name}\b[^=\n]*(?<![=!<>])=(?!=)', text)}
            self.assertEqual(written, set(), module.__name__)
        session.measured(1500)
        session._watch_download(session._core, 100_000)
        session.measured(None)
        session._watch_download(session._core, 100_000)
        self.assertEqual(session._crawl, [2, 200_000])

    def test_what_is_open_ends_on_the_old_server(self):
        self.health(a=1, b=40)
        session, ids = self.connect('a', 'b')
        self.wait(lambda: self.current(session) == 'a')
        sock = self.hold(session.port)
        session.timing = replace(session.timing, finish=.1)
        session.prefer({ids['b']: 1})
        self.assertEqual((self.current(session), base.request(session.port)), ('b', 'b'))
        self.assertFalse(self.closed(sock, 1.5), 'a download that is half done was cut')
        other = self.hold(session.port)
        session.select(ids['a'])                                # The person himself changes the server: as always.
        self.assertTrue(self.closed(other, 5))

    def fallen_silent(self, **rest):
        """`c` suits best, `b` too, and `a` only answers first. Then `c` dies. Who takes over, in order?"""
        self.health(a=1, b=5, c=60)
        # The usual request comes every hour here, so the silence of the traffic brings the change.
        session = self.session(profile=PROFILE, timing=replace(base.FAST, probe=3600, hesitate=.8, timeout=4))
        nodes = [node(name) for name in 'abc']
        session.start(nodes, Options())
        self.wait(lambda: all(row['code'] != 'not_checked' for row in session.state()['nodes']))
        session.prefer({node('c').key[:16]: 1, node('b').key[:16]: 2})
        self.assertEqual(self.current(session), 'c')
        self.wait(lambda: session.state()['traffic']['down_total'] >= 40)
        before = len(session.state()['events'])
        self.health(a=1, traffic='silent', **rest)
        def switched():
            return [row['name'] for row in session.state()['events'][before:] if row['event'] == 'switched']
        self.wait(lambda: self.current(session) == 'b' and 'b' in switched())
        return switched()

    def test_a_quicker_answer_does_not_win_against_one_that_suits(self):
        self.assertEqual(self.fallen_silent(b=250), ['b'])

    def test_a_very_slow_one_that_suits_comes_a_moment_later(self):
        self.assertEqual(self.fallen_silent(b=1800), ['a', 'b'])

    def test_the_first_answer_opens_the_way_and_then_comes_who_suits(self):
        """Without any server somebody is better than nobody. As soon as all have answered the suiting one takes over."""
        self.health(a=1, b=300, c=60)
        session, ids = self.connect('a', 'b', 'c')
        session.prefer({ids['c']: 1, ids['b']: 2})
        self.health()
        self.wait(lambda: session.state()['state'] == 'no_node')
        self.health(a=1, b=300)
        self.wait(lambda: self.current(session) == 'b')

    def test_nobody_who_suits_is_left(self):
        self.health(a=1, b=40, c=60)
        session, ids = self.connect('a', 'b', 'c')
        session.prefer({ids['c']: 1})
        self.health(a=1, b=40)
        self.wait(lambda: self.current(session) == 'a')

    def test_a_server_of_the_person_and_an_order_come_first(self):
        self.health(a=1, b=40, c=60)
        session, ids = self.connect('a', 'b', 'c')
        session.select(ids['b'])
        self.assertFalse(session.prefer({ids['c']: 1}))
        self.assertEqual(self.current(session), 'b')
        session.select(None)                                    # The choice is automatic again, and the purpose goes on.
        self.assertEqual(self.current(session), 'c')
        session, ids = self.connect('a', 'b', 'c', strategy='fallback')
        self.assertTrue(session.prefer({ids['c']: 1}))
        session._home_at = 0.0
        session._look_home(session._core)
        time.sleep(.3)
        self.assertEqual(self.current(session), 'c')

    def test_who_may_not_carry_the_traffic_never_suits(self):
        self.health(a=1, b=40, c=60)
        session, ids = self.connect('a', 'b', 'c')
        session.rule = mock.Mock(**{'server.side_effect': lambda node, route, pairs: node.name != 'c', 'back.return_value': True,
                                    'past.return_value': True})
        self.assertTrue(session.prefer({ids['c']: 1, ids['b']: 2}))
        self.assertEqual(self.current(session), 'b')


class VisitTests(base.SessionCase):
    def test_a_visit_is_as_long_as_its_question(self):
        """The rule of the session is looked at once a second. It must not take the visitors for a changed wish."""
        self.health(a=1, b=40)
        session = self.session(profile=PROFILE)
        session.rule = mock.Mock(**{'server.return_value': True, 'back.return_value': True, 'past.return_value': True})
        session.start([node('a')], Options())
        ticks = []
        obey = session._obey
        session._obey = lambda core: (ticks.append(1), obey(core))[1]

        def ask(rows):
            until = len(ticks) + 5
            self.wait(lambda: len(ticks) >= until)
            return [way[0].name for way, *_ in rows]
        self.assertEqual(session.beside([(node('b'),)], ask), ['b'])
        self.assertEqual(self.current(session), 'a')
        # A wish that really changes meanwhile does end it.
        self.assertIsNone(session.beside([(node('b'),)], lambda rows: (session.adjust(mode='all'), ask(rows))[1]))


class Line:
    """A session with only what the watch needs. `speeds` are kbit/s through each server while the download goes on."""

    def __init__(self, speeds, *, current='slow', loads=125_000, talk=False, **state):
        self.nodes = {name: SimpleNamespace(name=name, key=name * 8 + 'k' * 32, server=name, source='personal') for name in speeds}
        self.speeds, self.visits, self.talk, self.loads = speeds, [], talk, loads
        self._lock = self._op = threading.RLock()
        self._stop = mock.Mock(**{'wait.return_value': False, 'is_set.return_value': False})
        self._options = SimpleNamespace(strategy='auto', **state.pop('options', {}))
        self._state, self._current, self._chosen, self._metered = 'on', current, None, None
        self.moves = []
        for name, value in state.items():
            setattr(self, '_' + name, value)
        self._forget_speed()
        self._core = SimpleNamespace(controller=SimpleNamespace(flows=self.flows))
        self.turn = 0

    def flows(self):
        self.turn += 1
        rows = {'load': ('tcp', (self._current, 'Open'), 10, self.turn * self.loads)}
        if self.talk:
            rows['talk'] = 'udp', (self._current, 'Open'), self.turn * 8000, self.turn * 8000
        return rows

    def _node(self, name):
        return self.nodes.get(name)

    def _members(self):
        return [*self.nodes]

    def _others(self, name):
        return {key: node for key, node in self.nodes.items() if key != name}

    def _manual(self):
        return False

    def _sealed_keys(self):
        return frozenset()

    def _running(self):
        pass

    def permitted(self, node, options):
        return node.name != 'forbidden'

    def beside(self, ways, ask, lines=None):
        self.visits.append([way[0].name for way in ways])
        return ask([(way, 1, 'guest', str(self.speeds[way[0].name])) for way in ways])     # See `OfferTests.setUp`.

    def _route_to(self, name):
        self.moves.append(name)
        self._current = self._target = name

    _target, _health, _named = None, {}, property(lambda self: self.nodes)


class Session(Line, runtime_faster.Faster):
    def watch(self, seconds=20, down=125_000):
        for _ in range(seconds):
            self._watch_download(self._core, down)
        end = time.monotonic() + 5
        while self._comparing and time.monotonic() < end:
            time.sleep(.005)
        return self.faster_offer()


class OfferTests(unittest.TestCase):
    def setUp(self):
        def measured(url, limit_bytes, timeout):
            self.assertLessEqual((limit_bytes, timeout), (512_000, 3))
            return int(url.partition('guest:')[2].partition('@')[0])
        self.enterContext(mock.patch('proxy_workbench.unblock.service.quality.purpose.measure_video', measured))

    def test_a_slow_server(self):
        session = Session(dict(slow=400, other=9000, best=20000, forbidden=90000))
        self.assertIsNone(session.watch(19), 'not long enough')
        self.assertEqual(session.visits, [])
        offer = session.watch(1)
        self.assertEqual({name: offer[name] for name in ('name', 'current_kbps', 'spare_kbps')}, dict(name='best', current_kbps=1000, spare_kbps=20000))
        self.assertEqual(session.visits, [['slow', 'other', 'best']], 'the one in use is measured like the others')
        session._compare_at = 0.0
        session.dismiss_faster()
        self.assertIsNone(session.watch(60), 'once is enough')
        self.assertEqual((len(session.visits), session.moves), (1, []), 'nothing changes by itself')

    def test_everybody_is_slow_or_the_site_is(self):
        for speeds in (dict(slow=500, other=600, best=900),                 # The line of the person.
                       dict(slow=30000, other=20000, best=35000),           # The site: this server could do much more.
                       dict(slow=4200, other=3000, best=11700),             # The site again, though another one is quicker.
                       dict(slow=900, other=1900, best=2400),               # A little better is not worth a change.
                       dict(slow=900, other=0, best=0)):
            with self.subTest(speeds):
                session = Session(speeds)
                self.assertIsNone(session.watch())
                self.assertEqual(len(session.visits), 1)
                self.assertIsNone(session.watch(60), 'the next look comes much later')
                self.assertEqual(len(session.visits), 1)

    def test_what_is_no_slow_download(self):
        for down in (0, 31_000, 250_000, 5_000_000):
            session = Session(dict(slow=1, best=20000))
            self.assertIsNone(session.watch(60, down))
            self.assertEqual(session.visits, [], down)
        session = Session(dict(slow=1, best=20000))
        for _ in range(5):                                              # A page every few seconds is no download.
            session.watch(15)
            session.watch(1, 0)
        self.assertEqual(session.visits, [])
        session = Session(dict(slow=1, best=20000), loads=0)            # The bytes go past the server.
        self.assertIsNone(session.watch())
        self.assertEqual(session.visits, [])

    def test_nobody_is_disturbed(self):
        """A talk, a game, a fixed server, two servers in a row, and a network where megabytes cost."""
        for state in (dict(talk=True), dict(options=dict(game_mode=True)), dict(options=dict(two_paths=True)), dict(chosen='key'), dict(metered=True), dict(state='no_node'),
                      dict(options=dict(chain=('a',))), dict(options=dict(pairs=('a:b',))), dict(options=dict(proving='x'))):
            with self.subTest(state):
                session = Session(dict(slow=400, best=20000), **state)
                self.assertIsNone(session.watch())
                self.assertEqual(session.visits, [])
        session = Session(dict(slow=400, best=20000))                   # The talk begins during the comparison.
        beside = session.beside

        def and_then_a_call(*args):
            found = beside(*args)
            session.talk = True
            return found
        session.beside = and_then_a_call
        self.assertIsNone(session.watch())

    def test_only_servers_that_suit_are_offered(self):
        session = Session(dict(slow=400, other=5000, best=20000))
        session._places = {session.nodes[name].key[:16]: 1 for name in ('slow', 'other')}
        self.assertEqual(session.watch()['name'], 'other')
        self.assertEqual(session.visits, [['slow', 'other']])

    def test_an_offer_ends(self):
        session = Session(dict(slow=400, best=20000))
        self.assertIsNotNone(session.watch())
        for change, back in ((dict(_current='best'), dict(_current='slow')), (dict(_metered=True), dict(_metered=None)),
                             (dict(_chosen='key'), dict(_chosen=None))):
            for name, value in change.items():
                setattr(session, name, value)
            self.assertIsNone(session.faster_offer(), change)
            for name, value in back.items():
                setattr(session, name, value)
            self.assertIsNotNone(session.faster_offer())
        with mock.patch.object(runtime_faster.time, 'monotonic', lambda now=time.monotonic(): now + 901):
            self.assertIsNone(session.faster_offer())

    def test_the_press(self):
        session = Session(dict(slow=400, other=3000, best=20000))
        offer = session.watch()
        self.assertFalse(session.take_faster('somebody else'))
        session._places = {session.nodes['slow'].key[:16]: 1}
        self.assertTrue(session.take_faster(offer['id']))
        self.assertEqual((session.moves, session.faster_offer()), (['best'], None))
        self.assertEqual(session._places, {session.nodes['best'].key[:16]: 1, session.nodes['slow'].key[:16]: 2})
        self.assertFalse(session.take_faster(offer['id']), 'an offer is good for one press')

    def test_a_connection_that_ends_meanwhile(self):
        session = Session(dict(slow=400, best=20000))
        session.beside = mock.Mock(side_effect=UnblockError('not_running'))
        self.assertIsNone(session.watch())
        self.assertFalse(session._comparing)


if __name__ == '__main__':
    unittest.main()
