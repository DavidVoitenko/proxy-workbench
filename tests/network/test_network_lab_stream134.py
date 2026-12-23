"""Reproducible stream delays on real loopback sockets, without external traffic."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import socket
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.gateway import group_network_lab as groups
from proxy_workbench.network import lab
from tests.network import test_network_lab as tcp
from tests.gateway import test_group_network_lab as fixtures
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network


class StreamCli(unittest.TestCase):
    def test_self_check_repeats_byte_boundaries_and_confirms_recovery(self):
        with offline_network() as problems:
            plans = []
            for _ in range(2):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = __main__.main(['network-lab', '--self-check', '--profile', 'stream-stalls'])
                self.assertEqual(code, 0, out.getvalue())
                self.assertIn('65536/65536 bytes back', out.getvalue())
                self.assertIn('stream_stalls=2, stream_stall_ms=360', out.getvalue())
                self.assertNotIn('tcp_recovery_pauses=', out.getvalue())
                plans.append(int(out.getvalue().split('stream_jitter_ms=')[1].splitlines()[0]))
            self.assertEqual(plans[0], plans[1])
            self.assertGreater(plans[0], 0)
            self.assertFalse(problems)

    def test_recovery_counters_in_text_only_when_enabled(self):
        with offline_network() as problems, redirect_stdout(io.StringIO()) as out:
            code = __main__.main(['network-lab', '--self-check', '--profile', 'stream-stalls',
                                  '--loss-percent', '2'])
        self.assertFalse(problems)
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn('stream_stalls=2, stream_stall_ms=360', out.getvalue())
        self.assertIn('tcp_recovery_pauses=2', out.getvalue())
        counts = lab.LabCounters()
        summary = dict(group_id='fixture', listen_port=1234, group_port=5678,
                       counters=counts.snapshot(), settings={'loss_percent': 0})
        self.assertNotIn('tcp_recovery_', groups._format_summary_line(summary))
        summary['settings']['loss_percent'] = 2
        self.assertIn('tcp_recovery_pauses=0 tcp_recovery_ms=0 ', groups._format_summary_line(summary))

    def test_validate_stream_limits_before_binding(self):
        cases = [['--self-check', '--udp', '--profile', 'stream-stalls'],
                 ['--self-check', '--udp', '--stall-ms', '0', '--delay-ms', '2'],
                 ['--recovery-check', '--stream-jitter-ms', '4'],
                 ['--self-check', '--stall-ms', '-1'],
                 ['--self-check', '--delay-ms', '5000', '--jitter-ms', '1',
                  '--stream-jitter-ms', '1000', '--stall-ms', '4000']]
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected bind')):
            for options in cases:
                with self.subTest(options=options), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    __main__.main(['network-lab', *options])
                self.assertEqual(exc.exception.code, 2)
        with self.assertRaises(groups.GroupNetworkLabError):
            groups.build_settings(1, overrides={'stall_ms': True})
        self.assertEqual(groups.build_settings(1, profile='stream-stalls',
                                               overrides={'stall_ms': 0}).stream_jitter_ms, 45)


class StreamDuplex(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = tcp.NetworkLabTests.asyncSetUp
    close_peers = tcp.NetworkLabTests.close_peers
    connect = tcp.NetworkLabTests.connect

    async def test_stall_starts_at_exact_offset_then_short_writes_continue(self):
        settings = lab.Settings(self.gateway_port, stream_jitter_ms=15, stall_ms=180)
        counters = lab.LabCounters()
        async with asyncio.timeout(5), lab.listen(settings, counters=counters) as port:
            reader, writer = await self.connect(port)
            peer, response = await self.accepted.get()
            # Neither a partial block nor a split framing byte can advance the pattern.
            writer.write(b'X')
            self.assertEqual(await peer.readexactly(1), b'X')
            marker = bytes(range(256)) * 128
            writer.write(marker[1:])
            self.assertEqual(await peer.readexactly(len(marker) - 1), marker[1:])
            self.assertEqual(counters.snapshot()['stream_stalls'], 0)
            now = asyncio.get_running_loop().time
            started = now()
            writer.write(b'Y')
            self.assertEqual(await peer.readexactly(1), b'Y')
            self.assertGreaterEqual(now() - started, .16)
            writer.write(b'Z')
            writer.write_eof()
            self.assertEqual(await peer.read(), b'Z')
            response.write(marker + b'YZ')
            response.write_eof()
            self.assertEqual(await reader.read(), marker + b'YZ')
            report = counters.snapshot()
            self.assertEqual((report['bytes_up'], report['bytes_down']), (len(marker) + 2,) * 2)
            self.assertEqual((report['stream_stalls'], report['stream_stall_ms']), (2, 360))
            planned = [settings.stream_delays(0, d, n)[0] for d in ('up', 'down') for n in (1, 2, 3)]
            self.assertGreater(len(set(planned)), 1)
            self.assertEqual(report['stream_jitter_ms'], sum(planned))


class GroupStream(unittest.TestCase):
    setUp = fixtures.GroupNetworkLabTests.setUp
    _save_group = fixtures.GroupNetworkLabTests._save_group
    _start_upstream = fixtures.GroupNetworkLabTests._start_upstream
    _publish = fixtures.GroupNetworkLabTests._publish
    _http_get = fixtures.GroupNetworkLabTests._http_get
    _wait_idle = fixtures.GroupNetworkLabTests._wait_idle

    def test_desktop_switch_restarts_pattern_and_leaves_group_unchanged(self):
        marker = b''.join(bytes([n]) * 1024 for n in range(64))
        self._publish([export_row(self._start_upstream(marker), country='DE')])
        group = self._save_group(country='DE')
        self.manager.action({'action': 'start', 'id': group['id']})
        status = self.lab.desktop({'action': 'status'})
        selection = dict(group_id=group['id'], expected_port=group['port'],
                         expected_binding=status['groups'][0]['binding'])
        state = self.lab.desktop(dict(selection, action='start', profile='stream-stalls'))
        self.assertFalse(state['ip_packet_loss_emulated'])
        first = state['session']
        self.assertEqual(first['settings']['stall_ms'], 180)
        for port in (first['listen_port'], group['port']):
            self.assertEqual(self._http_get(port).split(b'\r\n\r\n', 1)[1], marker)
        counts = self._wait_idle()['session']['counters']
        self.assertEqual((counts['connections_accepted'], counts['stream_stalls']), (1, 1))
        next_state = self.lab.desktop(dict(selection, action='switch', expected_session=first['binding'],
                                          profile='periodic-outage'))
        self.assertEqual(next_state['last_summary']['counters']['stream_stalls'], 1)
        self.assertEqual(next_state['session']['settings']['stall_ms'], 0)
        self.assertEqual(self._http_get(next_state['session']['listen_port']).split(b'\r\n\r\n', 1)[1], marker)
        self.assertEqual(self._wait_idle()['session']['counters']['stream_stalls'], 0)
        final = self.lab.desktop(dict(selection, action='switch', expected_session=next_state['session']['binding'],
                                      profile='stream-stalls'))
        self.assertEqual(self._http_get(final['session']['listen_port']).split(b'\r\n\r\n', 1)[1], marker)
        restarted = self._wait_idle()['session']['counters']
        for field in ('stream_stalls', 'stream_stall_ms', 'stream_jitter_ms'):
            self.assertEqual(restarted[field], counts[field])
        self.lab.stop()
        self.assertEqual(self._http_get(group['port']).split(b'\r\n\r\n', 1)[1], marker)

    def test_switch_during_stall_cancels_wait_without_counting_a_complete_stream(self):
        marker = b'fixture' * 10000
        self._publish([export_row(self._start_upstream(marker), country='DE')])
        group = self._save_group(country='DE')
        self.manager.action({'action': 'start', 'id': group['id']})
        session = self.lab.start(group['id'], overrides={'stall_ms': 10000})['session']
        with socket.create_connection(('127.0.0.1', session['listen_port']), timeout=3) as client:
            client.sendall(b'GET http://fixture.invalid/test HTTP/1.1\r\nHost: fixture.invalid\r\nConnection: close\r\n\r\n')
            with client.makefile('rb') as data:
                self.assertEqual(len(data.read(2 * lab.BLOCK)), 2 * lab.BLOCK)
                state = self.lab.switch(group['id'], profile='stream-stalls')
                self.assertEqual(data.read(1), b'')
        counts = state['last_summary']['counters']
        self.assertEqual((counts['connections_completed'], counts['stream_stalls']), (0, 0))
        self.assertEqual(self._http_get(group['port']).split(b'\r\n\r\n', 1)[1], marker)
