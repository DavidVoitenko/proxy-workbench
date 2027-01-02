"""The limits of the first page on a slow phone line: what the line has to carry, and how many strangers are asked.

Before the servers took turns the first time cost 3,000 to 4,000 KB and the next day 1,000 to 1,500, see `first_round`.
Seconds would depend on the computer that runs the tests. Kilobytes before the connection are what made the seconds.
"""
from __future__ import annotations

import asyncio
import time
from unittest import mock

from proxy_workbench.unblock.nodes import reliable
from proxy_workbench.unblock.service import steps
from tests.unblock.service import test_unblock_auto as ladder
from tests.unblock.service.test_first_page import Scene, tell


class Limits(Scene):
    def setUp(self):
        super().setUp()
        # On a busy computer everything takes longer than the three seconds that the lists wait. Here they wait for a word.
        self.enterContext(mock.patch.object(steps, 'LISTS_LATER', 300.0))

    def checked(self, name, row, kilobytes, servers):
        tell('limit, ' + name, row)
        self.assertNotIn('lists', row['kilobytes'], 'a list was asked for although a server at hand works')
        self.assertLessEqual(row['servers'], servers)
        self.assertLess(sum(row['kilobytes'].values()), kilobytes, row['kilobytes'])

    def test_the_first_time(self):
        self.warm()
        self.checked('the first time', self.press(), 1300, reliable.WAVE)

    def test_the_next_day(self):
        self.checked('the next day', self.days(used=True), 1000, reliable.WAVE)

    def test_yesterdays_servers_are_silent(self):
        """A short visit has left one server, and it is dead. Some of the fresh selection are asked beside it."""
        # On a busy computer their greetings come too late, and then the whole selection has its turn.
        self.checked('the saved one is dead', self.days(used=False, dead=True), 1000, 1 + steps.LONELY + reliable.WAVE)

    def test_spare_servers_are_found_without_filling_the_line(self):
        """Somebody is reading his first pages meanwhile. Twelve servers at once took 3,000 KB for this."""
        self.warm()
        self.press()
        before = sum(self.line.bytes.values())
        self.use()
        carried = sum(self.line.bytes.values()) - before - 2 * self.list_bytes
        tell('limit, the spare servers', dict(kilobytes=carried // 1000))
        self.assertLess(carried, 1_900_000)


class AppointmentTests(ladder.Case):
    def test_a_change_of_the_servers_does_not_forget_the_look_that_was_asked_for(self):
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        found, connection = self.service.sites, self.service.connection
        with mock.patch.object(found, 'tick'):                  # Only our own calls count here.
            real, looks = type(found).tick, []

            async def look():
                looks.append(True)

            async def tick():
                real(found)
                await asyncio.sleep(0)
            with mock.patch.object(found, '_round', look):
                found.soon(0)
                with mock.patch.object(connection, 'steady', lambda: False):
                    self.service.loop.run(tick())
                self.assertFalse(looks)
                self.service.loop.run(tick())
                self.assertEqual(looks, [True], 'the look was put off for five minutes')
                # An ordinary one waits for its period again after a change, because the start has just looked.
                found._due = time.monotonic() - 1
                with mock.patch.object(connection, 'steady', lambda: False):
                    self.service.loop.run(tick())
                self.service.loop.run(tick())
                self.assertEqual(looks, [True])
