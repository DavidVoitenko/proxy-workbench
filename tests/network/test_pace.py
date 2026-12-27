"""The pace of new connections. No test here leaves this computer: routers, addresses and clocks are imitated."""
import asyncio
import heapq
import itertools
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

import httpcore
import httpx

from proxy_workbench.network import pace, pace_http
from proxy_workbench.proxies.checks import pipeline, probe_http, probe_transport, socks4
from proxy_workbench.unblock.connection import controller


def until(ready, timeout=5):
    end = time.monotonic() + timeout
    while not (found := ready()):
        if time.monotonic() > end:
            raise AssertionError('timeout')
        time.sleep(.005)
    return found


class Case(unittest.TestCase):
    def setUp(self):
        self.now, self.answers, self.asked, self.real_knock = 1000.0, {}, [], pace.knock
        self.others = 'open', .05               # What an address says that is not in `answers`.

        def knock(addresses, timeout):
            self.asked.append(tuple(addresses))
            found = {address: self.answers.get(address, self.others) for address in addresses}
            self.now += max(took for _, took in found.values())
            return found
        for patch in (mock.patch.object(pace, 'knock', knock),
                      mock.patch.object(pace, 'surroundings', lambda: ('192.168.1.1', False)),
                      mock.patch.object(pace, 'answer_time', lambda gateway, timeout=.7: .002)):
            patch.start()
            self.addCleanup(patch.stop)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def pace(self, **options):
        found = pace.Pace(lambda: self.now, threads=False)
        found._watch = lambda: None             # The thread is tested on its own.
        found._control = []                     # Most of these tests are about proxies as witnesses.
        for name, value in options.items():
            setattr(found, name, value)
        return found

    def dial(self, item, how, took=.1, address=None, wait=True):
        while wait and (delay := item._ask(1)):
            self.now += delay
        began = item.begin()
        self.now += took
        near = item.end(began, how, address)
        if how == 'open':
            item.closed()
        return began, near


class AccountTests(Case):
    def test_only_connections_through_the_router_count(self):
        for host in ('127.0.0.1', '::1', 'localhost', '192.168.1.1', '10.1.2.3', '100.64.0.1', 'fe80::1%en0', '[::1]'):
            self.assertFalse(pace.outside(host), host)
        for host in ('8.8.8.8', '2606:4700:4700::1111', '[2606:4700:4700::1111]', 'example.org'):
            self.assertTrue(pace.outside(host), host)
        self.assertTrue(pace.proxy_outside('socks5://user:pass@8.8.8.8:1080'))
        self.assertFalse(pace.proxy_outside('http://127.0.0.1:8080'))

    def test_a_silent_address_keeps_its_row_for_two_minutes_and_a_reset_one_for_ten_seconds(self):
        item = self.pace()
        self.dial(item, 'silent', 2)
        self.dial(item, 'open')
        self.dial(item, 'refused')
        self.assertEqual(item.state()['rows'], 3)
        self.now += 11
        self.assertEqual(item.state()['rows'], 1)
        self.now += 110
        self.assertEqual(item.state()['rows'], 0)

    def test_an_unknown_router_gets_a_moderate_number_and_then_no_more_than_comes_back(self):
        item, began = self.pace(), self.now
        for _ in range(pace.START):
            self.dial(item, 'silent', 0)
        self.assertLess(self.now - began, 20)
        self.assertGreater(item._ask(1), 0)
        self.now = began + 125                  # The first ones are gone from the table.
        self.assertLess(item.state()['rows'], pace.START)
        self.assertEqual(item._ask(1), 0)

    def test_it_rises_while_addresses_answer_and_rows_come_back(self):
        item, began = self.pace(), self.now
        for number in range(4000):
            self.dial(item, 'open' if number % 3 == 0 else 'silent', 0, ('8.8.8.8', number))
        self.assertGreater(item.room, 2 * pace.START)
        self.assertLess(self.now - began, 70)
        self.assertGreater(item.rate, pace.RATE)
        self.assertLessEqual(item.rate, pace.RATE_MOST)
        self.assertEqual(item.falls, 0)

    def test_traffic_of_the_person_never_waits_and_the_checks_leave_it_room(self):
        item = self.pace()
        for number in range(200):
            self.dial(item, 'open', 0, ('8.8.8.8', number))
        self.now += 3
        for _ in range(100):
            item.end(item.begin(own=True), 'open', own=True)
        self.assertEqual(item._ask(1, first=True), 0)           # Nor does an address that has answered already.
        began = self.now
        for _ in range(90):
            while delay := item._ask(1):
                self.now += delay
                for _ in range(1 + int(4 * item.rate * delay)):         # Far more than the line carries.
                    item.end(item.begin(own=True), 'open', own=True)
        self.assertGreater(self.now - began, 2 * 90 / item.rate, 'a third of the speed beside it')
        self.assertFalse(item.strange)

    def test_the_persons_own_connection_goes_first(self):
        item, began = self.pace(quiet_here=True), self.now
        for number in range(60):
            self.dial(item, 'open', 0, ('8.8.8.8', number))
        self.assertGreater(self.now - began, 4)
        waiting = [item.begin() for _ in range(pace.QUIET['half'])]
        self.now += 1
        self.assertGreater(item._ask(1), 0)
        item.end(waiting[0], 'silent')
        self.assertEqual(item._ask(1), 0)

    def test_a_busy_router_answers_late_and_nothing_rises(self):
        item = self.pace()
        item._best = .002
        for took in (.003, .4, .5, .6):
            item._answers.append(took)
        self.assertTrue(item._slow())
        item._answers.append(.004)
        self.assertFalse(item._slow())


class FullTests(Case):
    def filled(self, **options):
        item = self.pace(**options)
        item.share(self.folder.name)
        item._place('192.168.1.1', False)
        for number in range(300):
            self.dial(item, 'open' if number % 3 == 0 else 'silent', .01, ('8.8.8.8', number % 150))
        self.now += 1
        self.asked.clear()
        return item

    def lost(self, item, began, near=False, after=3):
        """The verdict, when the line is well again after so many looks at it."""
        looks, real = [], item._witnesses

        def witnesses(*args):
            looks.append(1)
            if len(looks) > after:
                self.others, self.answers = ('open', .05), {}
            return real(*args)
        item._witnesses = witnesses
        with mock.patch.object(pace.time, 'sleep', lambda seconds: setattr(self, 'now', self.now + seconds)):
            return item.lost_blocking(began, near)

    def test_a_refusal_faster_than_the_way_out_comes_from_the_router(self):
        item = self.filled()
        rows = item.state()['rows']
        began, near = self.dial(item, 'refused', .001)
        self.assertTrue(near)
        self.others = 'refused', .001
        self.assertTrue(self.lost(item, began, near))
        self.assertEqual((item.full, item.falls), (False, 1))
        self.assertLessEqual(item.limit, rows)          # Its table was full, so the account has an end now.
        self.assertLess(item.room, .81 * rows)

    def test_everything_stops_while_nothing_gets_through(self):
        item = self.filled()
        self.others = 'silent', 1.5
        item._fall(1.0, False)
        self.assertEqual((item._ask(1), item._ask(1, first=True)), (.05, .05))
        self.now += 1
        self.assertEqual(item._ask(1), .05)
        self.others = 'open', .05
        self.now += 1
        item._ask(1)
        self.assertFalse(item.full)

    def test_an_ordinary_refusal_and_an_ordinary_silence_are_about_the_address(self):
        item = self.filled()
        began, near = self.dial(item, 'refused', .08)
        self.assertEqual((near, item.lost_blocking(began, near)), (False, False))
        began, _ = self.dial(item, 'silent', 2)
        self.assertFalse(item.lost_blocking(began))
        self.assertEqual(item.falls, 0)
        self.assertLessEqual(len(self.asked), 1, 'one glance at most')

    def test_what_failed_long_before_the_trouble_is_not_repeated(self):
        item = self.filled()
        item._troubles.append([self.now + 50, self.now + 60])
        self.assertFalse(item._judge(self.now, False, self.now + 2))
        self.assertTrue(item._judge(self.now + 49, False, self.now + 51))
        self.assertFalse(item._judge(self.now + 61, False, self.now + 63))

    def many(self, item, how, count=pace.WINDOW, took=.1):
        times = [item.begin() for _ in range(count)]
        self.now += took
        for began in times:
            item.end(began, how)
        self.now += 1
        return times[0]

    def test_many_refusals_from_afar_mean_that_it_was_too_fast(self):
        """A provider refuses a few hops away. The rate falls to what got through, and the account of rows stays."""
        item = self.filled()
        began = self.many(item, 'refused')
        self.assertTrue(item.strange)
        self.others = 'refused', .02
        rate = item.rate
        self.assertTrue(self.lost(item, began, after=1))
        self.assertLess(item.rate, rate / 1.3)
        self.assertGreaterEqual(item.rate, pace.RATE_LEAST)
        self.assertEqual((item.limit, item.room), (None, pace.START))
        self.assertGreater(item.knee, 0)

    def test_many_silent_at_once_are_a_sign_too(self):
        item = self.filled()
        began = self.many(item, 'silent')
        self.assertTrue(item.strange)
        self.others = 'silent', 1.5
        self.assertTrue(self.lost(item, began))
        self.assertIsNotNone(item.limit)                # It took its time, so a table was full.

    def test_addresses_that_refuse_by_themselves_cost_no_time(self):
        item = self.filled()
        began = self.many(item, 'refused')
        self.assertFalse(item.lost_blocking(began))     # The witnesses are well.
        asked = len(self.asked)
        for _ in range(5):
            self.assertFalse(item.lost_blocking(self.many(item, 'refused')))
        self.assertEqual((item.falls, len(self.asked)), (0, asked))

    def test_without_witnesses_going_slowly_in_vain_ends(self):
        item = self.pace()
        for _ in range(12):
            began = self.many(item, 'refused')
            item._ask(1)
            while item.full:
                self.now += 1
                item._ask(1)
        self.assertGreaterEqual(item.falls, 1)
        falls = item.falls
        for _ in range(5):
            self.many(item, 'refused')
            item._ask(1)
        self.assertEqual(item.falls, falls)
        self.assertGreater(began, 0)

    def test_an_address_has_a_say_after_its_second_answer(self):
        item = self.filled()
        item._good = type(item._good)((('8.8.8.8', number), 1) for number in range(20))
        self.assertEqual(item._witnesses(), (0.0, False))
        self.assertEqual(sorted(item._good.values())[-pace.ASKED:], [2] * pace.ASKED)
        for name, count in item._good.items():          # Those that have answered once are gone, the others are well.
            if count == 1:
                self.answers[name] = 'silent', 1.5
        self.assertEqual(item._witnesses()[0], 0)

    def test_a_witness_that_has_gone_by_itself_is_forgotten(self):
        item = self.filled()
        gone = list(item._good)[-1]
        item._good = type(item._good)((name, 2) for name in list(item._good)[-pace.ASKED:])
        self.answers = {gone: ('silent', 1.5)}
        self.assertLess(item._witnesses()[0], pace.LOST)
        self.assertNotIn(gone, item._good)

    def test_witnesses_that_have_all_gone_do_not_stop_the_search(self):
        item = self.filled()
        began = self.many(item, 'silent')
        self.others, start = ('silent', 1.5), self.now
        self.assertTrue(self.lost(item, began, after=999))
        self.assertLess(self.now - start, pace.PATIENCE + 8)    # The last look may begin just before the end.
        self.assertEqual((item.full, len(item._good)), (False, 0))

    def test_the_router_is_remembered_and_another_one_starts_anew(self):
        item = self.filled()
        item._fall(1.0, True)
        self.now += 1
        item._ask(1)
        saved = json.loads((Path(self.folder.name) / 'pace.json').read_text())
        self.assertNotIn('192.168.1.1', json.dumps(saved))
        later = self.pace()
        later.share(self.folder.name)
        later._place('192.168.1.1', False)
        self.assertEqual((later.limit, later.room), (item.limit, max(pace.LEAST, .8 * item.limit)))
        self.assertEqual((later.knee, later.rate), (round(item.knee, 1), max(pace.RATE_LEAST, .9 * round(item.rate, 1))))
        later._place('10.0.0.1', False)
        self.assertEqual((later.limit, later.room), (None, pace.START))

    def test_a_good_router_is_remembered_too(self):
        item = self.filled()
        item.proven = 5000
        item.flush()
        later = self.pace()
        later.share(self.folder.name)
        later._place('192.168.1.1', False)
        self.assertEqual(later.room, 5000)

    def test_damaged_files_do_no_harm(self):
        for name, content in (('pace.json', b'{"routers": [1]}'), ('pace.json', b'\xff'), ('pace.bin', b'\xff' * 5000)):
            (Path(self.folder.name) / name).write_bytes(content)
            item = self.pace()
            item.share(self.folder.name)
            item._place('192.168.1.1', False)
            self.assertEqual(item._ask(1), 0, name)
            item.flush()

    def test_processes_keep_one_account(self):
        first, second = self.pace(), self.pace()
        for item in (first, second):
            item.share(self.folder.name)
            item._ask(1)
        for _ in range(pace.START):
            self.dial(first, 'silent', 0)
        self.now += 1
        first._ask(1)
        self.assertEqual(second._ask(1), 0, 'rows without any trouble are no reason to refuse a start')
        self.assertGreater(second._others[0], pace.START - 60)
        first.quiet_here, first._witnesses = True, lambda: (1.0, False)
        first._fall(1.0, False)
        self.now += 1
        first._ask(1)
        second._ask(1)
        self.assertEqual((second._others[2], second.quiet), (True, True))


class Clock:
    """Virtual time: sleeping costs nothing and wakes in order."""

    def __init__(self):
        self.now, self.waiting, self._events = 0.0, [], 0

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self._events += 1
        done = asyncio.get_running_loop().create_future()
        heapq.heappush(self.waiting, (self.now + max(0, seconds), next(self.numbers), done))
        await done

    numbers = itertools.count()

    async def drive(self, task):
        while not task.done():
            idle = 0
            while idle < 4 and not task.done():
                before = self._events
                await asyncio.sleep(0)
                idle = 0 if self._events != before else idle + 1
            if self.waiting and not task.done():
                self.now = max(self.now, self.waiting[0][0])
                while self.waiting and self.waiting[0][0] <= self.now:
                    _, _, done = heapq.heappop(self.waiting)
                    if not done.done():
                        done.set_result(None)
        return task.result()


class Line:
    """The way out of a home: `rate` new connections a second with a burst, and a table of `table` rows.

    What is too much is refused after `after` seconds, or lost in silence when `after` is None.
    """

    def __init__(self, clock, rate=1e9, burst=60, table=10 ** 9, after=.02):
        self.clock, self.rate, self.burst, self.left, self.at = clock, rate, burst, burst, 0.0
        self.table, self.after, self.rows, self.lost, self.tries = table, after, [], 0, 0

    def through(self, stays):
        now = self.clock()
        self.left, self.at = min(self.burst, self.left + (now - self.at) * self.rate), now
        while self.rows and self.rows[0] <= now:
            heapq.heappop(self.rows)
        if self.left < 1 or len(self.rows) >= self.table:
            self.lost += 1
            return False
        self.left -= 1
        heapq.heappush(self.rows, now + stays)
        return True

    async def dial(self, address, kind):
        self.tries += 1
        if not self.through(pace.SILENT if kind == 'silent' else pace.RESET):
            await self.clock.sleep(2 if self.after is None else self.after)
            return False if self.after is None else None
        await self.clock.sleep(2 if kind == 'silent' else .1)
        return address if kind == 'open' else None if kind == 'refused' else False

    def knock(self, addresses, timeout):
        found = {}
        for address in addresses:
            fine = self.through(pace.RESET)
            found[address] = ('open', .1) if fine else ('silent', timeout) if self.after is None else ('refused', self.after)
        self.clock.now += max(took for _, took in found.values())
        return found


class LineTests(unittest.TestCase):
    """The whole behaviour in virtual time, on lines that were measured or imitated by three people."""

    def run_line(self, kinds, workers=300, control=True, **options):
        async def main():
            clock = Clock()
            line = Line(clock, **options)
            item = pace.Pace(clock, clock.sleep, threads=False)
            item._watch, item._best = lambda: None, .002
            item._control = list(pace.CONTROL) if control else []
            gate, found = asyncio.Semaphore(workers), []

            async def one(number, kind):
                async with gate:
                    try:
                        answer = await item.connect(lambda: line.dial((f'8.8.{number // 250}.{number % 250}', 80), kind))
                    except pace.RouterFull:
                        answer = 'nobody knows'
                    found.append((kind, answer))

            async def everything():
                await asyncio.gather(*(one(number, kind) for number, kind in enumerate(kinds)))
            with mock.patch.object(pace, 'knock', line.knock):
                await clock.drive(asyncio.ensure_future(everything()))
            return item, line, found, clock.now
        return asyncio.run(main())

    def kept(self, found):
        alive = [answer for kind, answer in found if kind == 'open']
        return sum(bool(answer) and answer != 'nobody knows' for answer in alive) / len(alive)

    MIXED = ['open' if number % 4 == 0 else 'refused' if number % 9 == 0 else 'silent' for number in range(1200)]

    def test_a_provider_that_refuses_what_is_too_fast(self):
        """Measured on a real line: 60 a second pass, and of 200 two of three are refused."""
        item, line, found, seconds = self.run_line(self.MIXED, rate=60)
        self.assertGreater(self.kept(found), .97)       # Without a pace such a line keeps one of five.
        self.assertLess(item.rate, 72)
        self.assertIsNone(item.limit)                   # It was the speed and no table.
        self.assertLess(seconds, 2.2 * len(found) / 60)
        self.assertLess(line.lost, .35 * line.tries)

    def test_a_router_that_loses_what_is_too_fast_in_silence(self):
        item, line, found, seconds = self.run_line(self.MIXED, rate=90, after=None)
        self.assertGreater(self.kept(found), .95)
        self.assertLess(seconds, 3 * len(found) / 90)

    def test_a_router_with_a_small_table(self):
        item, line, found, _ = self.run_line(self.MIXED, table=700, after=.001)
        self.assertGreater(self.kept(found), .97)
        self.assertLess(line.lost, 120)
        self.assertLess(item.limit, 720)

    def test_a_light_loss_is_noticed_before_a_whole_check_goes_on_with_it(self):
        """A line that carries 60 a second, under a ceiling of 75: one in five was lost, for everybody at home."""
        item, line, found, seconds = self.run_line(self.MIXED * 3, rate=60)
        self.assertGreater(self.kept(found), .99)
        self.assertLess(line.lost, .04 * line.tries)
        self.assertLess(item.rate, 66)

    def test_a_free_line_is_never_slowed_down(self):
        item, line, found, seconds = self.run_line(self.MIXED)
        self.assertEqual((item.falls, line.lost, self.kept(found)), (0, 0, 1.0))
        self.assertLess(seconds, 25)
        self.assertLessEqual(item.rate, pace.RATE_MOST)

    def test_servers_that_all_refuse_cost_seconds_and_not_minutes(self):
        """A firewall, or a list of closed ports: nobody has ever answered, and going slowly changes nothing."""
        item, line, found, seconds = self.run_line(['refused'] * 1200, workers=256)
        self.assertEqual({answer for _, answer in found}, {None})
        self.assertLess(line.tries, 1700)
        self.assertLess(seconds, 30)

    def test_a_list_that_refuses_by_itself_is_read_at_full_speed(self):
        item, line, found, seconds = self.run_line(['refused' if number % 10 else 'open' for number in range(1200)])
        self.assertEqual((item.falls, self.kept(found)), (0, 1.0))
        self.assertLess(seconds, 25)


class ReachTests(Case):
    """One address, asked through `reach`. `script` is what the network answers in turn."""

    def ask(self, script, item=None, control=('open', .05), **options):
        item, began = item or pace.Pace(), []
        item._watch = lambda: None
        item._good[('8.8.4.4', 53)] = item._good[('8.8.4.4', 80)] = 2
        self.answers = {name: control for name in item._good}

        async def open_connection(host, port, **_):
            began.append(host)
            how = script.pop(0)
            if how == 'router':
                raise ConnectionRefusedError
            await asyncio.sleep(.03)
            if how == 'refused':
                raise ConnectionRefusedError
            if how == 'silent':
                await asyncio.sleep(9)
            writer = SimpleNamespace(get_extra_info=lambda name: ('8.8.8.8', 80) if name == 'peername' else self.sock,
                                     transport=SimpleNamespace(abort=lambda: None))
            return None, writer
        self.sock = mock.Mock()

        async def run():
            return await pace.reach('8.8.8.8', 80, .8, pace=item, **options)     # Enough for a busy computer.
        with mock.patch.object(pace.asyncio, 'open_connection', open_connection):
            return asyncio.run(run()), began, item

    def test_open_refused_and_silent(self):
        found, began, item = self.ask(['open'])
        self.assertEqual((found, len(began), item.state()['rows']), (True, 1, 1))
        self.sock.setsockopt.assert_called_once_with(*pace.LINGER)
        self.assertEqual(self.ask(['refused'])[:2], (None, ['8.8.8.8']))
        self.assertEqual(self.ask(['silent'])[:2], (False, ['8.8.8.8']))

    def test_a_refusal_by_the_router_is_repeated(self):
        def recover(item):
            until(lambda: item.full)
            self.answers = {}
        item = pace.Pace()
        threading.Thread(target=recover, args=(item,), daemon=True).start()
        with mock.patch.object(pace.Pace, 'nearness', 1.0):     # A busy computer needs its time for a refusal.
            found, began, _ = self.ask(['router', 'open'], item, control=('refused', .0005))
        self.assertEqual((found, len(began), item.falls), (True, 2, 1), item.state())

    def test_a_router_that_never_has_room_is_no_verdict(self):
        async def lost(began, near=False, check=None):
            return True
        item = pace.Pace()
        item.lost = lost
        with self.assertRaises(pace.RouterFull):
            self.ask(['router'] * 9, item)
        with mock.patch.object(pace, 'reach', mock.AsyncMock(side_effect=pace.RouterFull)), \
                self.assertRaises(pipeline.MeasurementDeferred):
            asyncio.run(probe_transport.reachable('http://8.8.8.8:80', 1))

    def test_who_waits_can_give_up(self):
        class Enough(Exception):
            pass

        def check():
            raise Enough
        item = pace.Pace()
        item._witnesses = lambda: (1.0, False)
        item._fall(1.0, False)
        with self.assertRaises(Enough):
            self.ask([], item, check=check)
        self.assertFalse(item.turn_blocking(1, lambda: True))

    def test_the_home_is_not_counted(self):
        with socket.create_server(('127.0.0.1', 0)) as server, \
                mock.patch.object(pace.CURRENT, '_ask', side_effect=AssertionError):
            address = server.getsockname()
            self.assertTrue(asyncio.run(pace.reach(*address, 2)))
            pace.connect(address, 2).close()
        self.assertFalse(asyncio.run(pace.reach(*address, 2)))
        self.assertIsNone(pace.CURRENT._watcher)

    def test_knock_tells_open_from_refused(self):
        with socket.create_server(('127.0.0.1', 0)) as server, socket.create_server(('127.0.0.1', 0)) as gone:
            closed = gone.getsockname()
            gone.close()
            # Windows asks a closed port three times, half a second apart, before it says so.
            found = self.real_knock([server.getsockname(), closed], 5)
            self.assertEqual([found[server.getsockname()][0], found[closed][0]], ['open', 'refused'])


class ClientTests(Case):
    """The HTTP clients of the checks behind an imitated network."""

    def setUp(self):
        super().setUp()
        case = self
        self.script, self.options, self.item = [], [], pace.Pace()
        self.item._watch = lambda: None

        class Network(httpcore.AsyncMockBackend):
            async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
                case.options.append(list(socket_options or ()))
                if (case.script.pop(0) if case.script else 'open') == 'router':
                    try:
                        raise ConnectionRefusedError
                    except ConnectionRefusedError as exc:
                        raise httpcore.ConnectError('refused') from exc
                return httpcore.AsyncMockStream([b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok'])
        self.network = Network([])

    def client(self, proxy, config=None):
        found = httpx.AsyncClient(proxy=proxy, trust_env=False)
        next(iter(found._mounts.values()))._pool._network_backend = self.network
        return pace.paced(found, self.item)

    def test_a_connection_is_counted_once_and_closed_with_a_reset(self):
        async def run():
            async with self.client('http://8.8.8.8:80') as client:
                self.assertEqual((await client.get('http://example.org/')).text, 'ok')
                self.assertEqual(self.item.open, 1)
        asyncio.run(run())
        self.assertEqual((self.item.open, self.item.half, len(self.item._ends[pace.RESET])), (0, 0, 1))
        self.assertIn(pace.LINGER, self.options[0])

    def test_a_local_proxy_stays_as_it_was(self):
        async def run():
            async with self.client('http://127.0.0.1:80') as client:
                await client.get('http://example.org/')
        asyncio.run(run())
        self.assertEqual((self.item.state()['rows'], pace.LINGER in self.options[0]), (0, False))

    def check(self, lost):
        target = dict(name='', url='http://example.org/', method='GET', headers={}, statuses=[200], contains='',
                      sha256='')
        config = dict(timeout=5, connect_timeout=2, max_bytes=1000)

        async def verdict(began, near=False, check=None):
            self.assertTrue(near)
            return lost
        self.item.lost = verdict
        with mock.patch.object(pace, 'CURRENT', self.item):
            return asyncio.run(probe_http.request_once('http://8.8.8.8:80', target, config, None,
                                                       client_factory=self.client))

    def test_a_request_that_the_router_refused_is_repeated(self):
        self.script = ['router', 'open']
        found = self.check(True)
        self.assertTrue(found['ok'], found)
        self.assertEqual(len(self.options), 2)
        self.script = ['router', 'open']
        found = self.check(False)
        self.assertEqual((found['ok'], found['error']), (False, 'ConnectError'))
        self.script = ['router'] * 9
        with self.assertRaises(pipeline.MeasurementDeferred):
            self.check(True)


class ControlTests(Case):
    """Two addresses that answer always say whether the line keeps up. Proxies fall silent by themselves."""

    def many(self, item, speed=1.0):
        for number in range(200):
            self.dial(item, 'open' if number % 4 == 0 else 'silent', 0, ('8.8.4.1', 80 + number))
            self.now += speed / 75

    def test_proxies_that_fall_silent_do_not_stop_a_check(self):
        """Three of eight were enough, while a program beside it lost nothing: 275 addresses in a minute, not 1,480."""
        item = self.pace()
        item._control = list(pace.CONTROL)
        self.others = 'silent', 1.2                             # Every proxy that has answered is gone now.
        self.answers = dict.fromkeys(pace.CONTROL, ('open', .02))
        self.many(item)
        self.assertEqual((item.falls, item.rate), (0, pace.RATE_MOST))
        self.assertTrue(self.asked)
        self.assertTrue(all(set(names) <= set(pace.CONTROL) for names in self.asked))

    def test_they_are_asked_only_when_many_connections_are_made(self):
        item = self.pace()
        item._control = list(pace.CONTROL)
        for number in range(pace.WATCHED - 1):
            self.dial(item, 'refused', .001)
        self.assertEqual(self.asked, [])

    def test_a_network_that_blocks_them_asks_the_proxies(self):
        for open_ones, sure in ((0, False), (2, False), (4, True), (8, True)):
            with self.subTest(open=open_ones):
                item = self.pace()
                item._control, self.asked = list(pace.CONTROL), []
                self.others = 'open', .05
                self.answers = {name: ('open', .02) if index < open_ones else ('silent', 1.2)
                                for index, name in enumerate(pace.CONTROL)}
                self.many(item)
                self.assertEqual((item._sure, item.falls), (sure, 0))
                self.assertEqual(len(item._control), open_ones if sure else 0)
                self.assertEqual(set(self.asked[-1]) <= set(pace.CONTROL), sure)

    def test_a_few_refusals_are_enough(self):
        """A provider refused one connection in nine, for a program beside the check too, and the check went on."""
        item = self.pace()
        item._control = list(pace.CONTROL)
        self.answers = dict.fromkeys(pace.CONTROL, ('open', .02))
        self.many(item)
        self.assertEqual(item.rate, pace.RATE_MOST)
        refusing, real = itertools.cycle([0, 0, 0, 0, 1, 0, 0, 0, 0]), pace.knock

        def knock(addresses, timeout):
            found = real(addresses, timeout)
            return {name: ('refused', .03) if next(refusing) else said for name, said in found.items()}
        with mock.patch.object(pace, 'knock', knock):
            began = self.now
            while item.rate > .85 * pace.RATE_MOST and self.now < began + 60:
                self.many(item, 0)
        self.assertLess(self.now - began, 15)
        self.assertEqual(item.falls, 0, 'nobody stops for that')
        rate = item.rate
        self.many(item)
        self.assertLessEqual(item.rate, 1.02 * rate, 'and it stays there')

    def test_a_line_that_loses_connections_is_noticed_by_them(self):
        item = self.pace()
        item._control = list(pace.CONTROL)
        self.answers = dict.fromkeys(pace.CONTROL, ('open', .02))
        self.many(item)
        self.answers = dict.fromkeys(pace.CONTROL, ('silent', 1.2))
        self.now += 3
        for _ in range(5):
            self.dial(item, 'silent', 0, wait=False)
            item._ask(1)
        self.assertEqual((item.full, item.falls), (True, 1))


class LeakTests(Case):
    def test_a_proxy_that_fails_at_the_greeting_of_tls_leaves_no_open_connection(self):
        """Each one stayed counted for ever, and a long check stopped when the room was full of them."""
        async def serve(reader, writer):
            head = await reader.read(1)
            if head == b'\5':                                    # SOCKS5: a greeting, a request, "connected".
                await reader.readexactly((await reader.readexactly(1))[0])
                writer.write(b'\5\0')
                await reader.readexactly(4)
                await reader.readexactly((await reader.readexactly(1))[0] + 2)
                writer.write(b'\5\0\0\1\0\0\0\0\0\0')
            elif head == b'\4':
                await reader.readexactly(7)
                await reader.readuntil(b'\0')
                writer.write(b'\0\x5a\0\0\0\0\0\0')
            else:
                await reader.readuntil(b'\r\n\r\n')
                writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            await writer.drain()
            if self.forged:                                     # Something that is no TLS, or nothing at all.
                await reader.read(1)
                writer.write(b'HTTP/1.1 400 Bad Request\r\n\r\n')
            writer.close()

        async def ask(scheme):
            server = await asyncio.start_server(serve, '127.0.0.1', 0)
            async with server:
                port = server.sockets[0].getsockname()[1]
                with self.assertRaises(httpx.HTTPError):
                    async with probe_transport.proxy_client(f'{scheme}://127.0.0.1:{port}', dict(timeout=3, connect_timeout=2)) as client:
                        await client.get('https://example.org/')
        for scheme in ('socks5', 'socks4', 'http'):
            for self.forged in (False, True):
                item = pace.Pace()
                item._watch = lambda: None
                with self.subTest(scheme, forged=self.forged), mock.patch.object(pace, 'CURRENT', item), \
                        mock.patch.object(pace_http, 'outside', lambda host: True), \
                        mock.patch.object(socks4, 'resolve_ipv4', mock.AsyncMock(return_value=bytes((192, 0, 2, 1)))):
                    asyncio.run(ask(scheme))
                    state = item.state()
                    self.assertEqual((item.open, item.half, state['rows']), (0, 0, 1))


class OwnTrafficTests(Case):
    """The gateway and its many attempts never wait. The checks get less then, but never nothing."""

    def beside(self, speed, seconds, **options):
        """The seconds until each of ten checks had its turn, beside own connections at this speed."""
        item, turns, due, next_own = self.pace(**options), [], self.now + seconds, self.now
        opened = []

        def own():
            nonlocal next_own
            while next_own <= self.now:
                opened.append(item.begin(own=True))
                item.end(opened[-1], 'open', own=True)
                item.closed(reset=False, own=True)
                next_own += 1 / speed
        while self.now < due:
            self.now += .1
            own()
        for _ in range(10):
            began = self.now
            while delay := item._ask(1):
                self.now += min(delay, .25)
                own()
                if self.now - began > 60:
                    self.fail(f'no turn in a minute: {item.state()}')
            turns.append(self.now - began)
            item.end(item.begin(), 'silent')
        return item, turns

    def test_a_busy_gateway_leaves_the_checks_a_part(self):
        for speed in (2, 4, 30, 100):
            for quiet in (False, True):
                with self.subTest(speed=speed, quiet=quiet):
                    item, turns = self.beside(speed, 200, quiet_power=quiet)
                    self.assertLess(max(turns), 1)

    def test_no_debt_is_left_when_the_gateway_becomes_quiet(self):
        item, _ = self.beside(100, 600)
        self.now += 5
        self.assertLess(item._ask(1), 1)

    def test_half_open_connections_of_the_gateway_do_not_stop_the_checks(self):
        item = self.pace(quiet_power=True)
        for _ in range(200):
            item.begin(own=True)
        self.now += 2
        self.assertEqual(item._ask(1), 0)

    def test_the_other_process_gets_its_part_beside_a_gateway_too(self):
        item, _ = self.beside(100, 200)
        item.share(self.folder.name)
        item.tell()
        there = self.pace()
        there.share(self.folder.name)
        there.tell()
        self.assertGreater(there._others[0], 1000)
        self.now += 1
        self.assertEqual(there._ask(1), 0)


class WaitingPersonTests(Case):
    """Whoever presses the button waits in front of the screen. A check of thousands of proxies steps back for that."""

    def servers(self, item, seconds=20, sites=5, others=(), alive=4):
        """How many servers the button tests in the time of one step, like `through_core` with these sites."""
        end, tested, open_ones = self.now + seconds, 0, []
        while self.now < end:
            for other in others:
                other.tell()
            if delay := item._ask(sites, urgent=True):
                self.now += min(delay, .25)
                continue
            how = 'open' if tested % alive == 0 else 'silent'
            open_ones.append((self.now + (.4 if how == 'open' else 2), item.begin(), how))
            with item.batch(sites - 1):
                pass
            tested += 1
            while open_ones and open_ones[0][0] <= self.now:
                _, began, said = open_ones.pop(0)
                item.end(began, said)
                if said == 'open':
                    item.closed(reset=False)
        for _, began, said in open_ones:
            item.end(began, said)
        return tested

    def check(self, rows, half=0, **options):
        """The process of a check with so many rows in the router."""
        item = self.pace(**options)
        item.share(self.folder.name)
        item._ends[pace.SILENT].extend([self.now + pace.SILENT] * rows)
        for _ in range(half):
            item.begin()
        item.tell()
        return item

    def button(self, **options):
        item = self.pace(**options)
        item.share(self.folder.name)
        item.tell()
        return item

    def test_beside_a_check_of_a_long_list(self):
        for rows, half in ((600, 150), (5000, 150), (8000, 512)):
            for battery in (False, True):
                with self.subTest(rows=rows, half=half, battery=battery):
                    there = self.check(rows, half, quiet_power=battery)
                    self.now += .3
                    self.assertGreater(self.servers(self.button(quiet_power=battery), others=[there]), 100)
                    (Path(self.folder.name) / 'pace.bin').unlink()

    def test_after_a_check_that_has_ended(self):
        self.check(5000)
        self.now += 30
        with mock.patch.object(pace.time, 'time', lambda real=pace.time.time: real() + 30):
            self.assertGreater(self.servers(self.button()), 100)

    def test_pressed_again_and_again(self):
        """The first search has filled the room, and its rows stay for two minutes. The router is not known yet."""
        for battery in (False, True):
            with self.subTest(battery=battery):
                item = self.button(quiet_power=battery)
                found = []
                for _ in range(4):
                    found.append(self.servers(item))
                    self.now += 5
                self.assertGreater(min(found), 100, found)
                self.assertGreater(min(found), .7 * max(found), found)

    def test_a_check_steps_back_while_somebody_waits(self):
        there, item = self.check(100), self.button()
        self.now += .3
        item._ask(5, urgent=True)
        self.now += .3
        item.tell()
        there.tell()
        turns, began = 0, self.now
        while self.now < began + 10:
            if delay := there._ask(1):
                self.now += min(delay, .1)
                item._ask(5, urgent=True)
            else:
                turns += 1
                there.end(there.begin(), 'silent')
        self.assertLess(turns, 10 * pace.RATE_MOST / 3 + pace.RATE_MOST)
        self.assertGreater(turns, 50)

    def test_a_second_check_does_not_wait_for_the_rows_of_the_first(self):
        self.check(3000)
        item, turns, began = self.button(), 0, self.now
        self.now += 3
        with mock.patch.object(pace.time, 'time', lambda real=pace.time.time: real() + 3):
            item.tell()
            while self.now < began + 13:
                if delay := item._ask(1):
                    self.now += min(delay, .25)
                else:
                    item.end(item.begin(), 'silent')
                    turns += 1
        self.assertGreater(turns, 350)

    def test_only_a_limit_that_the_router_has_shown_holds_for_them_too(self):
        item = self.button(limit=500.0)
        self.servers(item, seconds=60)
        self.assertLessEqual(item._rows(self.now), 505)
        self.assertGreater(item._rows(self.now), 450)

    def test_everything_that_a_person_waits_for_is_urgent(self):
        asked = []
        item = self.pace()
        item._ask = lambda count, first=False, urgent=False: asked.append(urgent) or 0
        with mock.patch.object(pace, 'CURRENT', item), mock.patch.object(pace.socket, 'create_connection', side_effect=TimeoutError):
            pace.through_core(lambda: 1, '8.8.8.8', lambda found: 'open', lambda: False)
            with self.assertRaises(TimeoutError):
                pace.connect(('8.8.8.8', 80), 1)
        self.assertEqual(asked, [True, True])


class ThreadTests(Case):
    def test_every_question_can_be_asked_while_others_connect(self):
        """One thread counted the latest beginnings while others added theirs, and a whole check was lost."""
        item, over, failed = pace.Pace(), threading.Event(), []
        item._watch, item._look = lambda: None, lambda: None
        item.share(self.folder.name)
        questions = [lambda: item.speed, lambda: item.strange, lambda: item.quiet, lambda: item.nearness, item.state,
                     item.tell, lambda: item.lost_since(0), lambda: item._judge(0, False, 1), lambda: item._ask(1),
                     lambda: item._ask(1, urgent=True), lambda: item._known, lambda: item._slow(), item.flush]
        min_iters = 200
        total_threads = 4 + len(questions)
        counts = [0] * total_threads

        def connect(slot, own):
            try:
                while not over.is_set():
                    began = item.begin(own)
                    item.end(began, 'open', None if own else ('8.8.8.8', int(began * 1e6) % 500), own=own)
                    item.closed(own=own)
                    counts[slot] += 1
                    if counts[slot] == min_iters and all(c >= min_iters for c in counts):
                        over.set()
            except Exception as exc:
                failed.append(exc)
                over.set()

        def ask(slot, question):
            try:
                while not over.is_set():
                    question()
                    counts[slot] += 1
                    if counts[slot] == min_iters and all(c >= min_iters for c in counts):
                        over.set()
            except Exception as exc:
                failed.append(exc)
                over.set()
        threads = [threading.Thread(target=connect, args=(i, own)) for i, own in enumerate((False, False, False, True))]
        threads += [threading.Thread(target=ask, args=(4 + i, question)) for i, question in enumerate(questions)]
        before = sys.getswitchinterval()
        sys.setswitchinterval(1e-4)
        try:
            for thread in threads:
                thread.start()
            over.wait(0.8)
        finally:
            over.set()
            for thread in threads:
                thread.join(20)
            sys.setswitchinterval(before)
        self.assertEqual(failed, [])


class EndTests(Case):
    """Somebody who waits for the pace ends: it is his end only, and it comes at once."""

    def troubled(self):
        item = pace.Pace(sleep=asyncio.sleep)
        item._watch = lambda: None
        for number in range(20):
            item._good[('8.8.8.8', number)] = 2
        return item

    def test_one_who_is_cancelled_does_not_cancel_the_others(self):
        """They share one question to the witnesses. A search that has found enough cancels some of them."""
        item, gate = self.troubled(), threading.Event()

        def witnesses(timeout=1.5):
            gate.wait(5)
            return 0.0, False
        item._witnesses = witnesses

        async def run():
            began, _ = [item.begin() for _ in range(2)]
            near = [asyncio.ensure_future(item.lost(began, near=True)) for _ in range(5)]
            await asyncio.sleep(.05)
            near[0].cancel()
            await asyncio.sleep(.05)
            gate.set()
            return await asyncio.gather(*near, return_exceptions=True)
        found = asyncio.run(run())
        self.assertIsInstance(found[0], asyncio.CancelledError)
        self.assertEqual(found[1:], [False] * 4)
        self.assertIsNone(item._looking)

    def test_the_end_of_a_run_ends_also_the_wait_for_a_line_that_is_lost(self):
        class Over(Exception):
            pass
        item, over = self.troubled(), []
        item._witnesses = lambda timeout=1.5: (1.0, False)      # It stays lost for a long time.
        item._fall(1.0, False)

        def check():
            if over:
                raise Over

        async def dial():
            return False

        async def run():
            began = item.begin()
            waits = [asyncio.ensure_future(work) for work in (
                item.lost(began, check=check), item.turn(check=check), item.turn(check=check, first=True),
                item.connect(dial, check))]
            await asyncio.sleep(.1)
            over.append(True)
            async with asyncio.timeout(1):
                return await asyncio.gather(*waits, return_exceptions=True)
        self.assertEqual({type(end) for end in asyncio.run(run())}, {Over})

    def test_connections_of_a_search_that_has_found_enough_are_no_sign_of_a_lost_line(self):
        item = self.troubled()

        async def dial():
            await asyncio.sleep(30)

        async def run():
            waits = [asyncio.ensure_future(item.connect(dial)) for _ in range(30)]
            while item.half < 5:
                await asyncio.sleep(.01)
            rows = item.half
            for wait in waits:
                wait.cancel()
            await asyncio.gather(*waits, return_exceptions=True)
            return rows
        rows = asyncio.run(run())
        self.assertEqual((item.half, len(item._starts)), (0, 0))
        self.assertGreaterEqual(len(item._ends[pace.SILENT]), rows, 'the router still has a row for each')
        began = item.begin()
        with mock.patch.object(item, '_clock', lambda: began + pace.SOON + .1):
            item.end(began, 'ended')                            # It had its time, so this is silence.
        self.assertEqual(item._starts, {began: 'silent'})

    def test_a_thread_that_no_longer_has_to_wait_is_no_failure(self):
        """Two batches: one finds enough, and threads of the other still wait for their turn."""
        item, ended = self.troubled(), []
        item._ask = lambda count, first=False, urgent=False: .01              # Nobody gets a turn any more.
        nodes = {name: SimpleNamespace(server='8.8.8.8') for name in 'abc'}
        threading.Timer(.1, ended.append, (True,)).start()
        with mock.patch.object(pace, 'CURRENT', item):
            controller.measure(list(nodes), lambda name: pace.through_core(
                lambda: 1 / 0, nodes[name].server, lambda found: 'open', lambda: bool(ended)),
                parallel=3, stopped=lambda: bool(ended), found=self.fail)


class CoreTests(Case):
    def test_a_search_that_has_found_enough_does_not_fail_for_those_who_still_waited(self):
        """Two batches run at once. One finds enough, and the threads of the other end while they wait for their turn."""
        from proxy_workbench.unblock.connection import controller
        ended, found = threading.Event(), []

        def work(name):
            with mock.patch.object(pace.CURRENT, 'turn_blocking', lambda count, stopped, **_: False):
                return pace.through_core(lambda: name, '8.8.8.8', lambda _: 'open', ended.is_set)

        def look(futures, **_):
            done = {future for future in futures if future.exception(5)}
            ended.set()                     # The other batch is ready in this very moment.
            return done, futures - done
        with mock.patch.object(controller, 'wait', look):
            controller.measure(['a', 'b'], work, parallel=2, stopped=ended.is_set, found=found.append)
        self.assertEqual(found, [])
        # While the search goes on, the same error is a fault and stays one.
        with self.assertRaises(InterruptedError):
            controller.measure(['a'], work, parallel=1, stopped=lambda: False, found=found.append)

    def test_connections_of_a_core_leave_rows_and_teach_the_pace(self):
        item, runs = self.pace(), []

        def work():
            runs.append(item.open + item.half)
            self.now += .1
            return SimpleNamespace(code='refused' if len(runs) == 1 else None)
        lost = [True]
        item.lost_blocking = lambda began, stopped=None: bool(lost and lost.pop())
        with mock.patch.object(pace, 'CURRENT', item):
            how = lambda found: found.code or 'open'                            # noqa: E731
            self.assertIsNone(pace.through_core(work, '8.8.8.8', how, lambda: False, 5).code)
            self.assertEqual((runs, item.open, item.half, item.state()['rows']), ([5, 5], 0, 0, 10))
            pace.through_core(work, '127.0.0.1', how, lambda: False, 5)
        self.assertEqual((runs[-1], item.state()['rows']), (0, 10))

    def test_the_watcher_ends_by_itself(self):
        item = pace.Pace(lambda: self.now)
        with mock.patch.object(pace.time, 'sleep', lambda seconds: setattr(self, 'now', self.now + 10)):
            for _ in range(pace.WATCHED - 1):
                item.begin()
            self.assertIsNone(item._watcher)     # So few need no watch.
            item.begin()
            until(lambda: item._watcher is None and item._best == .002)
        self.assertEqual(item.state()['room'], pace.START)


if __name__ == '__main__':
    unittest.main()
