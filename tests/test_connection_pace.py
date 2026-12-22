"""A crowded line next to this computer must not be mistaken for dead proxies."""
import asyncio
import errno
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench import connection_pace, probe_transport, proxytool as p


class Clock:
    """Virtual time: sleeping costs nothing and wakes in order."""

    def __init__(self):
        self.now, self.waiting = 0.0, []

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        done = asyncio.get_running_loop().create_future()
        self.waiting.append((self.now + max(0, seconds), len(self.waiting), done))
        await done

    async def drive(self, task):
        while not task.done():
            for _ in range(20):
                await asyncio.sleep(0)
            if self.waiting and not task.done():
                self.waiting.sort(key=lambda item: item[:2])
                at, _, done = self.waiting.pop(0)
                self.now = max(self.now, at)
                done.set_result(None)
        return task.result()


class Line:
    """A router that lets `rate` new connections a second through and answers the others itself."""

    def __init__(self, clock, rate, burst=60):
        self.clock, self.rate, self.left, self.burst, self.at = clock, rate, burst, burst, 0.0
        self.tries = 0

    async def __call__(self, alive):
        self.tries += 1
        now = self.clock()
        self.left, self.at = min(self.burst, self.left + (now - self.at) * self.rate), now
        if self.left < 1:
            await self.clock.sleep(.02)
            return None
        self.left -= 1
        await self.clock.sleep(.1)
        return alive


class PaceTest(unittest.TestCase):
    def run_line(self, answers, rate=60, workers=300, burst=60):
        async def main():
            clock = Clock()
            pace = connection_pace.ConnectionPace(clock, clock.sleep)
            line, gate, found = Line(clock, rate, burst), asyncio.Semaphore(workers), []

            async def one(alive):
                async with gate:
                    found.append((alive, await pace.connect(lambda: line(alive))))

            async def everything():
                await asyncio.gather(*map(one, answers))
            await clock.drive(asyncio.ensure_future(everything()))
            return pace, line, found, clock.now
        return asyncio.run(main())

    def test_a_crowded_line_loses_few_working_proxies(self):
        answers = [i % 4 == 0 for i in range(1200)]
        pace, _, found, seconds = self.run_line(answers)
        self.assertGreater(pace.pauses, 0)
        kept = sum(got for alive, got in found if alive)
        self.assertGreater(kept, .9 * sum(answers))         # Without the pace the line keeps one of five.
        self.assertLess(seconds, 2.5 * len(answers) / 60)

    def test_a_free_line_is_never_slowed_down(self):
        pace, line, found, _ = self.run_line([True, False] * 400, workers=100, burst=1000)
        self.assertEqual((pace.pauses, pace.rate, line.tries), (0, None, 800))
        self.assertTrue(all(alive == got for alive, got in found))

    def test_a_server_that_refuses_is_asked_once(self):
        async def main():
            clock, asked = Clock(), []
            pace = connection_pace.ConnectionPace(clock, clock.sleep)

            async def refuse():
                asked.append(1)
            return await clock.drive(asyncio.ensure_future(pace.connect(refuse))), asked
        self.assertEqual(asyncio.run(main()), (False, [1]))

    def test_waiting_ends_with_the_run(self):
        async def main():
            clock = Clock()
            pace = connection_pace.ConnectionPace(clock, clock.sleep)
            pace._until = 60

            def ended():
                raise RuntimeError('stopped')
            with self.assertRaisesRegex(RuntimeError, 'stopped'):
                await clock.drive(asyncio.ensure_future(pace.connect(AsyncMock(), ended)))
            return clock.now
        self.assertLessEqual(asyncio.run(main()), 1)

    def test_only_a_refusal_is_reported_as_none(self):
        for error, answer in ((ConnectionRefusedError(errno.ECONNREFUSED, ''), None), (TimeoutError(), False),
                              (OSError(errno.EHOSTUNREACH, ''), False)):
            with self.subTest(error=error), patch('asyncio.open_connection', AsyncMock(side_effect=error)):
                self.assertIs(asyncio.run(probe_transport.reachable('http://192.0.2.1:80', 1)), answer)
        self.assertIs(p.reachable, probe_transport.reachable)


if __name__ == '__main__':
    unittest.main()
