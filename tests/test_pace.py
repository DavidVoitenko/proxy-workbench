"""The pace of new connections. No test here leaves this computer: routers, addresses and clocks are imitated."""
import asyncio
import json
from pathlib import Path
import socket
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

import httpcore
import httpx

from proxy_workbench import pace, pipeline, probe_http, probe_transport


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

        def knock(addresses, timeout):
            self.asked.append(tuple(addresses))
            return {address: self.answers.get(address, ('open', .05)) for address in addresses}
        for patch in (mock.patch.object(pace, 'knock', knock),
                      mock.patch.object(pace, 'surroundings', lambda: ('192.168.1.1', False)),
                      mock.patch.object(pace, 'answer_time', lambda gateway, timeout=.7: .002)):
            patch.start()
            self.addCleanup(patch.stop)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def pace(self, **options):
        found = pace.Pace(lambda: self.now)
        found._watch = lambda: None             # The thread is tested on its own.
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
        self.assertLess(self.now - began, 45)   # Close to the highest rate all the time.
        self.assertGreater(item.rate, pace.RATE)
        self.assertLessEqual(item.rate, pace.RATE_MOST)
        self.assertEqual(item.falls, 0)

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
            self.dial(item, 'open' if number % 3 == 0 else 'silent', .01, ('8.8.8.8', number))
        return item

    def test_a_refusal_faster_than_the_way_out_comes_from_the_router(self):
        item = self.filled()
        began, near = self.dial(item, 'refused', .001)
        self.assertTrue(near)
        self.answers = dict.fromkeys(item._good, ('refused', .001))
        result = []
        thread = threading.Thread(target=lambda: result.append(item.lost_blocking(began, near)))
        thread.start()
        until(lambda: item.full)
        self.assertEqual((item._ask(1), result), (.1, []))      # Everything stops, and the caller waits.
        self.answers = {}
        thread.join(5)
        self.assertEqual(result, [True])
        self.assertFalse(item.full)
        self.assertLess(item.room, 300)
        self.assertEqual(self.dial(item, 'silent', 2, wait=False)[1], False)

    def test_an_ordinary_refusal_and_an_ordinary_silence_are_about_the_address(self):
        item = self.filled()
        began, near = self.dial(item, 'refused', .08)
        self.assertEqual((near, item.lost_blocking(began, near)), (False, False))
        began, _ = self.dial(item, 'silent', 2)
        self.assertFalse(item.lost_blocking(began))             # The controls were asked, and they answer.
        self.assertTrue(self.asked)
        self.assertEqual(item.falls, 0)

    def test_what_failed_long_before_the_trouble_is_not_repeated(self):
        item = self.filled()
        item._troubles.append([self.now + 50, self.now + 60])
        self.assertIs(item._judge(self.now, False, self.now + 2), None)
        self.assertTrue(item._judge(self.now + 49, False, self.now + 51))
        self.assertIsNot(item._judge(self.now + 61, False, self.now + 63), True)

    def test_many_addresses_silent_at_once_are_a_sign(self):
        item = self.filled()
        for _ in range(pace.WINDOW):
            item.begin()
        self.now += 1
        self.assertTrue(item._hush)
        self.answers = dict.fromkeys(item._good, ('silent', 1.5))
        self.assertGreater(item._ask(1), 0)     # Nobody else starts until the controls have answered.
        until(lambda: item.full)
        self.answers = {}
        until(lambda: not item.full)

    def test_one_control_that_has_gone_is_no_sign(self):
        item = self.filled()
        gone = list(item._good)[-1]
        self.answers = {gone: ('silent', 1.5)}
        self.assertTrue(item._controls())
        self.assertNotIn(gone, item._good)

    def test_the_router_is_remembered_and_another_one_starts_anew(self):
        item = self.filled()
        item._fall()
        until(lambda: not item.full)
        saved = json.loads((Path(self.folder.name) / 'pace.json').read_text())
        self.assertNotIn('192.168.1.1', json.dumps(saved))
        later = self.pace()
        later.share(self.folder.name)
        later._place('192.168.1.1', False)
        self.assertEqual((later.limit, later.room), (item.limit, max(pace.LEAST, .8 * item.limit)))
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
        self.assertGreater(second._ask(1), 0)
        self.assertGreater(second._others[0], pace.START - 60)
        first.full = first.quiet_here = True
        self.now += 1
        first._ask(1)
        second._ask(1)
        self.assertEqual((second._others[2], second.quiet), (True, True))


class ReachTests(Case):
    """One address, asked through `reach`. `script` is what the network answers in turn."""

    def ask(self, script, item=None, control=('open', .05), **options):
        item, began = item or pace.Pace(), []
        item._watch = lambda: None
        item._good[('8.8.4.4', 53)] = item._good[('8.8.4.4', 80)] = 0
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
            return await pace.reach('8.8.8.8', 80, .1, pace=item, **options)
        with mock.patch.object(pace.asyncio, 'open_connection', open_connection):
            return asyncio.run(run()), began, item

    def test_open_refused_and_silent(self):
        found, began, item = self.ask(['open'])
        self.assertEqual((found, len(began), item.state()['rows']), (True, 1, 1))
        self.sock.setsockopt.assert_called_once_with(*pace.LINGER)
        self.assertEqual(self.ask(['refused'])[:2], (False, ['8.8.8.8']))
        self.assertEqual(self.ask(['silent'])[:2], (False, ['8.8.8.8']))

    def test_a_refusal_by_the_router_is_repeated(self):
        def recover(item):
            until(lambda: item.full)
            self.answers = {}
        item = pace.Pace()
        threading.Thread(target=recover, args=(item,), daemon=True).start()
        found, began, _ = self.ask(['router', 'open'], item, control=('refused', .0005))
        self.assertEqual((found, len(began), item.falls), (True, 2, 1))

    def test_a_router_that_never_has_room_is_no_verdict(self):
        async def lost(began, near=False):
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
        item.full = True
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
            found = self.real_knock([server.getsockname(), closed], 2)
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

        async def verdict(began, near=False):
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


class CoreTests(Case):
    def test_connections_of_a_core_leave_rows_and_are_repeated(self):
        item, runs = pace.Pace(), []
        item._watch = lambda: None

        def work():
            runs.append(item.open)
            return SimpleNamespace(ok=len(runs) == 2)
        item.lost_blocking = lambda began, stopped=None: True
        with mock.patch.object(pace, 'CURRENT', item):
            self.assertTrue(pace.through_core(work, '8.8.8.8', 5, lambda: False).ok)
            self.assertEqual((runs, item.open, item.state()['rows']), ([5, 5], 0, 10))
            pace.through_core(work, '127.0.0.1', 5, lambda: False)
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
