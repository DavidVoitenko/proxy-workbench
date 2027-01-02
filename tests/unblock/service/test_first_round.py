"""Who loads the pages first in the first round, and what a quick start reads afterwards."""
from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import afterwards, first_round, steps
from tests.unblock.nodes.test_reliable import node
from tests.unblock.service import test_unblock_auto as ladder


class TurnsTests(unittest.TestCase):
    """Each server is a thread with a loop of its own, as in the real look."""

    def run_servers(self, turns, *servers):
        """servers: (key, seconds to the greeting, seconds of its pages). Returns the keys in the order of their beginning."""
        began, threads = [], []

        def one(key, greeting, pages):
            async def work():
                await asyncio.sleep(greeting)
                await asyncio.gather(turns.turn(key), turns.turn(key))      # Two visits of one server.
                began.append((key, time.monotonic()))
                await asyncio.sleep(pages)
            try:
                asyncio.run(work())
            finally:
                turns.over(key)
        for row in servers:
            threads.append(threading.Thread(target=one, args=row, daemon=True))
            threads[-1].start()
        for thread in threads:
            thread.join(20)
            self.assertFalse(thread.is_alive(), 'a server waits for ever')
        return began

    def test_the_first_to_greet_loads_and_the_next_follows_when_it_is_over(self):
        with mock.patch.multiple(first_round, LEAST=10.0, MOST=10.0):
            began = self.run_servers(first_round.Turns(), ('slow', .3, .1), ('quick', .05, .6), ('middle', .15, .1))
        self.assertEqual([key for key, _ in began], ['quick', 'middle', 'slow'])
        self.assertGreater(began[1][1] - began[0][1], .5)       # It has waited for the end, and not for the ten seconds.
        self.assertLess(began[2][1] - began[0][1], 5)

    def test_a_server_that_loads_slowly_holds_up_nobody(self):
        with mock.patch.multiple(first_round, LEAST=.1, MOST=.1):
            began = self.run_servers(first_round.Turns(), ('endless', .01, 3), ('good', .1, .1))
        self.assertEqual([key for key, _ in began], ['endless', 'good'])
        self.assertLess(began[1][1] - began[0][1], 2)

    def test_only_a_greeting_waits_and_a_script_is_left_alone(self):
        turns, heard = first_round.Turns(greeted=lambda: heard.append(True)), []

        class Network:
            async def _handshake(self, name):
                return name
        network = turns.paced(Network(), 'one')
        self.assertEqual(asyncio.run(network._handshake('timeout')), 'timeout')
        self.assertFalse(heard or turns._loading, 'a failed greeting took a turn')
        self.assertEqual(asyncio.run(network._handshake('ok')), 'ok')
        self.assertTrue(heard and 'one' in turns._loading)
        script = SimpleNamespace()
        self.assertIs(turns.paced(script, 'two'), script)


class PatienceTests(unittest.TestCase):
    def test_by_what_the_servers_needed_yesterday(self):
        known = [dict(ok=True, delay=1200), None, dict(ok=False, delay=100), dict(ok=True, delay=1900)]
        self.assertAlmostEqual(first_round.patience(known), 1.8)
        self.assertEqual(first_round.patience([dict(ok=True, delay=90)]), first_round.SOON)
        self.assertEqual(first_round.patience([dict(ok=True, delay=9000)]), first_round.SILENT)
        self.assertEqual(first_round.patience([None, dict(ok=True, delay=None)]), first_round.SILENT)


class ListsLaterTests(ladder.Case):
    """How long the download lets the servers at hand go first."""

    def waited(self, need):
        """Seconds of `_later` in a task of its own. `need`: seconds until somebody asks for the lists, None for never."""
        owner = self.service.auto

        async def run():
            owner._lists_due = owner._lists_urgent = None
            began = time.monotonic()
            owner._ready['public'] = task = asyncio.ensure_future(owner._later())
            if need == 0:
                owner._need_lists()             # Before the task has had its first turn.
            elif need is not None:
                await asyncio.sleep(need)
                owner._need_lists()
            await task
            if need is None:
                self.assertFalse(owner._lists_due.is_set(), 'the wait ended by a signal instead of its time')
            owner._ready.clear()
            return time.monotonic() - began
        with (mock.patch.object(owner, '_plain_search', lambda: True), mock.patch.object(owner, '_at_hand', lambda: True),
              mock.patch.object(steps, 'LISTS_LATER', 30.0 if need is not None else .3)):
            return self.service.loop.run(run(), 60)

    def test_it_ends_with_its_time_or_at_the_first_word(self):
        self.assertGreaterEqual(self.waited(None), .25)
        self.assertLess(self.waited(.1), 20)
        self.assertLess(self.waited(0), 20, 'the word came before the task, and was lost')

    def test_nobody_at_hand_and_other_searches_do_not_wait(self):
        owner = self.service.auto
        for name, value in (('_at_hand', False), ('_plain_search', False)):
            with self.subTest(name), mock.patch.object(steps, 'LISTS_LATER', 30.0), \
                    mock.patch.object(owner, '_plain_search', lambda: True), mock.patch.object(owner, '_at_hand', lambda: True), \
                    mock.patch.object(owner, name, lambda: value):
                began = time.monotonic()
                self.service.loop.run(owner._later(), 60)
                self.assertLess(time.monotonic() - began, 20)


class AfterwardsTests(ladder.Case):
    def connected(self):
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.service.private.forget('lists_read')
        self.asked.clear()

    def tick(self, settled=0.0):
        with mock.patch.object(afterwards, 'SETTLED', settled):
            return self.service.loop.run(self.service.reserve._afterwards.tick())

    def collected(self):
        return [row for row in self.asked if type(row) is tuple and row[0] == 'collect']

    def test_the_lists_come_after_the_first_page_and_not_again(self):
        self.connected()
        self.lists = [node(i) for i in range(afterwards.FEW)]
        self.assertFalse(self.tick(settled=20.0), 'the person still opens his first page')
        self.assertTrue(self.tick())
        self.assertEqual(len(self.collected()), 1)
        self.assertNotIn('reload', self.sessions[-1].log)
        saved = {row['name'] for row in self.ok('state')['nodes']}
        self.assertTrue({item.name for item in self.lists} <= saved)
        self.assertFalse(afterwards.due(self.service))
        self.assertTrue(afterwards.due(self.service, time.time() + afterwards.OLD + 5))

    def test_a_reading_in_vain_waits_for_the_next_one(self):
        self.connected()
        self.lists = []
        with self.assertRaises(UnblockError):
            self.tick()
        self.assertFalse(self.tick())
        self.assertEqual(len(self.collected()), 1)

    def test_never_without_a_connection_a_yes_or_on_a_weak_line(self):
        self.assertFalse(afterwards.due(self.service))          # Nothing is connected.
        self.connected()
        self.assertTrue(afterwards.due(self.service))
        for name, value in dict(allow_public=False, weak_link=True, country='DE', strict_network=True, game_mode=True).items():
            with self.subTest(name), mock.patch.dict(self.service.connection.settings, {name: value}):
                self.assertFalse(afterwards.due(self.service))

    def test_it_goes_through_the_connection_only(self):
        self.connected()
        asked = []
        with mock.patch.object(self.service, 'fetch', lambda **options: asked.append(options)):
            self.tick()
        self.assertEqual(asked, [dict(partial=True, strict=True)])


if __name__ == '__main__':
    unittest.main()
