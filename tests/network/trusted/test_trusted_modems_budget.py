"""One reviewed USB group with a common cap. Synthetic modems and loopback TLS."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
import io
import json
import socket
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.network.trusted import modems_port as port
from tests.network.trusted import test_modems236 as group
from tests.network.trusted import test_modems245 as recovery


class SharedAllowance(unittest.TestCase):
    event = recovery.Recovery.event
    trigger = recovery.Recovery.trigger

    def setUp(self):
        self.case = c = group.Group()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.data['group_max_bytes'] = 30017

    def check_balance(self, balance, used):
        cap = self.case.data['group_max_bytes']
        self.assertEqual((balance['max_bytes'], balance['used_bytes'], balance['remaining_bytes']),
                         (cap, used, cap - used))

    def summary(self, used):
        c = self.case
        final = c.events.get(timeout=4)
        c.private(final)
        self.assertEqual(final['state'], 'group_stopped')
        self.check_balance(final, used)
        self.assertEqual(c.events.get(timeout=4), 0)

    def exhausted(self, pairs):
        c = self.case
        cap = c.data['group_max_bytes']
        used = {}
        for _ in pairs:
            row = c.events.get(timeout=4)
            c.private(row)
            self.assertEqual((row['state'], row['reason']), ('stopped', 'group_traffic_limit'))
            self.check_balance(row['group_budget'], cap)
            used[row['selected']] = row['used_bytes']
        self.assertEqual(set(used), {1, 2})
        self.assertEqual(sum(used.values()), cap)
        self.summary(cap)
        for number, _ in pairs:
            with self.assertRaises(OSError):
                socket.create_connection((group.LOCAL, number), timeout=1).close()
        return used

    def test_strict_group_input_before_route_reads(self):
        c = self.case
        with patch.object(port, '_route', side_effect=AssertionError):
            for value in (0, -1, True, 1.0, '10', None, 131073):
                self.assertEqual(c.rejected(dict(c.data, group_max_bytes=value)), 'invalid_mobile_service')
            duplicate = io.StringIO(json.dumps(c.data)[:-1] + ', "group_max_bytes": 1}')
            self.assertEqual(c.rejected(duplicate), 'invalid_mobile_service')
            self.assertEqual(c.rejected(dict(c.service, group_max_bytes=1), group.fixture.arguments()),
                             'invalid_mobile_service')
            self.assertEqual(c.rejected(dict(c.pin, group_max_bytes=1), group.preflight.CHECK),
                             'invalid_mobile_service')
            self.assertEqual(c.rejected(c.data, group.START[:-1]), 'confirmation_required')
            with patch.dict(c.specs['1'], group_max_bytes=1):
                self.assertEqual(c.rejected(c.data), 'invalid_mobile_service')

    def test_public_cli_reports_initial_and_unspent_budget(self):
        c = self.case
        c.data['group_max_bytes'] = 2 * 65536
        for spec in c.specs.values():
            spec['seconds'] = 1
        with patch.object(port, '_bound', side_effect=lambda route: socket.socket()):
            code, events = c.cli(group.START, c.data)
        self.assertEqual(code, 0)
        self.assertEqual([e['state'] for e in events], ['listening', 'stopped', 'stopped', 'group_stopped'])
        for event in events[:-1]:
            self.check_balance(event['group_budget'], 0)
        self.check_balance(events[-1], 0)

    def test_local_limit_then_neighbor_expires_with_a_balance(self):
        c = self.case
        c.specs['1']['max_bytes'] = 27
        c.specs['2']['seconds'] = 2
        first, second = c.run_group()
        with self.assertRaises((OSError, HTTPException)):
            c.fetch(c.session(*first))
        self.assertEqual(c.stopped(1, 'traffic_limit', first[0]), 27)
        c.fetch(c.session(*second))
        other = c.stopped(2, 'expired', second[0])
        self.assertGreater(other, 27)
        self.summary(27 + other)

    def test_concurrent_tls_writes_across_ports_and_clients(self):
        c = self.case
        writes = []
        original = asyncio.StreamWriter.write

        def measure(writer, data):
            original(writer, data)
            if not data.startswith(b'HTTP/1.1 200 Connection Established'):
                writes.append((writer.get_extra_info('sockname')[1], len(data)))

        pairs = c.run_group()
        sessions = [c.session(*pair) for pair in pairs * 2]
        barrier = threading.Barrier(len(sessions))

        def fetch_large(conn):
            barrier.wait(timeout=4)
            try:
                conn.request('GET', '/', headers={'X-Test': 'x' * 8192})
                with conn.getresponse() as result:
                    result.read()
            except (OSError, HTTPException):
                pass  # The final TLS record may be cut short by the byte limit.

        with patch.object(asyncio.StreamWriter, 'write', measure):
            for session in sessions:
                c.fetch(session)
            with ThreadPoolExecutor(max_workers=len(sessions)) as pool:
                list(pool.map(fetch_large, sessions))
            used = self.exhausted(pairs)
        self.assertTrue(all(used.values()))
        # Count actual StreamWriter input independently, including ClientHello
        # and both directions, excluding just the local CONNECT confirmation.
        numbers = {number for number, _ in pairs}
        down = sum(size for number, size in writes if number in numbers)
        up = sum(size for number, size in writes if number not in numbers)
        self.assertGreater(min(up, down), 0)
        self.assertEqual(up + down, c.data['group_max_bytes'])

    def test_no_refill_after_pause_and_other_port_activity(self):
        c = self.case
        c.specs['1']['resume_seconds'] = 4
        pairs = first, second = c.run_group()
        c.fetch(c.session(*first))
        c.devices[1]['Ip4Connectivity'] = 1
        paused = self.trigger(first)
        self.assertGreater(paused['used_bytes'], 0)
        self.check_balance(paused['group_budget'], paused['used_bytes'])
        c.fetch(c.session(*second))
        c.devices[1]['Ip4Connectivity'] = 4
        resumed = self.event('resumed', first[0])
        self.assertEqual(resumed['used_bytes'], paused['used_bytes'])
        self.assertGreater(resumed['group_budget']['used_bytes'], paused['used_bytes'])
        conn = c.session(*first)
        c.fetch(conn)
        with self.assertRaises((OSError, HTTPException)):
            for _ in range(4):
                conn.request('GET', '/', headers={'X-Test': 'x' * 8192})
                with conn.getresponse() as result:
                    result.read()
        used = self.exhausted(pairs)
        self.assertGreater(used[1], paused['used_bytes'])
        self.check_balance(resumed['group_budget'], paused['used_bytes'] + used[2])

    def test_one_byte_stops_paused_port_and_pending_client(self):
        c = self.case
        c.data['group_max_bytes'] = 1
        c.specs['1']['resume_seconds'] = 12
        pairs = first, second = c.run_group()
        c.devices[1]['Ip4Connectivity'] = 1
        self.trigger(first)
        with socket.create_connection((group.LOCAL, second[0]), timeout=2) as pending:
            pending.sendall(b'CONNECT ')
            with self.assertRaises((OSError, HTTPException)):
                c.fetch(c.session(*second))
            self.assertEqual(self.exhausted(pairs), {1: 0, 2: 1})
            try:
                self.assertFalse(pending.recv(1))
            except ConnectionResetError:
                pass
        self.assertEqual(c.dials, [('wwan2', c.pin['address'])])
