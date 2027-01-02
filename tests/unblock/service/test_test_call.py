"""Tests for the 10-second trial voice call and STUN mapped_address helper."""
from __future__ import annotations

import asyncio
import socket
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import test_call as tc
from proxy_workbench.unblock.ways import stun


def _start_stun_reflector(testcase):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(('127.0.0.1', 0))
    sock.settimeout(0.1)
    stop = threading.Event()
    count = [0]
    testcase.addCleanup(stop.set)
    testcase.addCleanup(sock.close)

    def serve():
        while not stop.is_set():
            try:
                data, client = sock.recvfrom(2048)
            except (TimeoutError, OSError):
                continue
            try:
                msg = stun.decode(data)
            except stun.StunError:
                continue
            if (msg.method, msg.kind) == (stun.BINDING, stun.REQUEST):
                count[0] += 1
                reply = stun.encode(
                    stun.BINDING, stun.SUCCESS,
                    attributes=((stun.ATTR_XOR_MAPPED_ADDRESS, client),),
                    transaction=msg.transaction,
                )
                sock.sendto(reply, client)

    threading.Thread(target=serve, daemon=True).start()
    return sock.getsockname(), count


class _ImpairedUdpSocket:
    """Wraps a loopback UDP socket with optional drop rate, delay, and inbound block."""

    def __init__(self, inner, *, drop_every=0, delay_ms=0, block_inbound=False):
        self._inner = inner
        self._drop_every = drop_every
        self._delay_ms = delay_ms
        self._block_inbound = block_inbound
        self._seq = 0

    def settimeout(self, t):
        return self._inner.settimeout(t)

    def sendto(self, data, addr):
        if self._block_inbound:
            return len(data)
        self._seq += 1
        if self._drop_every and self._seq % self._drop_every == 0:
            return len(data)
        if self._delay_ms > 0:
            time.sleep(self._delay_ms / 1000.0)
        return self._inner.sendto(data, addr)

    def recvfrom(self, n):
        return self._inner.recvfrom(n)


class StunMappedAddressTests(unittest.TestCase):
    def test_xor_and_plain_mapped_address(self):
        tx = b'\x01' * 12
        msg_xor = stun.decode(stun.encode(
            stun.BINDING, stun.SUCCESS,
            attributes=((stun.ATTR_XOR_MAPPED_ADDRESS, ('203.0.113.10', 41234)),),
            transaction=tx,
        ))
        self.assertEqual(stun.mapped_address(msg_xor), ('203.0.113.10', 41234))

        plain_val = stun.encode_plain_address('198.51.100.7', 5000)
        msg_plain = stun.decode(stun.encode(
            stun.BINDING, stun.SUCCESS,
            attributes=((stun.ATTR_PLAIN_MAPPED_ADDRESS, plain_val),),
            transaction=tx,
        ))
        self.assertEqual(stun.mapped_address(msg_plain), ('198.51.100.7', 5000))

        empty = stun.decode(stun.encode(stun.BINDING, stun.SUCCESS, transaction=tx))
        self.assertIsNone(stun.mapped_address(empty))


class TrialCallTests(unittest.TestCase):
    def test_classify_three_word_verdicts(self):
        self.assertEqual(tc.classify_trial(True, 0.0, 40.0, 5.0, 12.0), 'clean')
        self.assertEqual(tc.classify_trial(True, 1.0, 200.0, 30.0, 60.0), 'clean')
        self.assertEqual(tc.classify_trial(True, 3.0, 80.0, 10.0, 25.0), 'rough')
        self.assertEqual(tc.classify_trial(True, 0.0, 240.0, 10.0, 25.0), 'rough')
        self.assertEqual(tc.classify_trial(True, 8.0, 40.0, 5.0, 10.0), 'broken')
        self.assertEqual(tc.classify_trial(True, 0.0, 400.0, 5.0, 10.0), 'broken')
        self.assertEqual(tc.classify_trial(True, 0.0, 40.0, 90.0, 10.0), 'broken')
        self.assertEqual(tc.classify_trial(False, None, None, None), 'broken')

    def test_discover_reflexive_sends_single_request_per_echo(self):
        addr, count = _start_stun_reflector(self)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1', 0))
            found = tc.discover_reflexive(sock, None, echoes=(addr, addr), timeout=1.0)
            self.assertEqual(found, sock.getsockname())
            self.assertEqual(count[0], 1)

    def test_clean_stream_and_traffic_cap(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sa, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sb:
            sa.bind(('127.0.0.1', 0))
            sb.bind(('127.0.0.1', 0))
            res = tc.run_voice_stream(
                (sa, None, sb.getsockname()),
                (sb, None, sa.getsockname()),
                duration=0.6,
                interval=0.02,
                payload_size=160,
                max_bytes=tc.MAX_TRAFFIC_BYTES,
                handshake_timeout=0.5,
                tail=0.2,
            )
            self.assertTrue(res['ok'])
            self.assertFalse(res['inbound_blocked'])
            self.assertEqual(res['verdict'], 'clean')
            self.assertLessEqual(res['loss_pct'], 1.0)
            self.assertLessEqual(res['bytes_total'], tc.MAX_TRAFFIC_BYTES)
            self.assertGreaterEqual(res['sent'], 20)

    def test_lossy_stream_reports_broken(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw_a, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw_b:
            raw_a.bind(('127.0.0.1', 0))
            raw_b.bind(('127.0.0.1', 0))
            sa = _ImpairedUdpSocket(raw_a, drop_every=5)  # ~20% loss
            res = tc.run_voice_stream(
                (sa, None, raw_b.getsockname()),
                (raw_b, None, raw_a.getsockname()),
                duration=0.6,
                interval=0.02,
                handshake_timeout=0.5,
                tail=0.2,
            )
            self.assertTrue(res['ok'])
            self.assertGreater(res['loss_pct'], 10.0)
            self.assertEqual(res['verdict'], 'broken')

    def test_inbound_blocked_detected(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw_a, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw_b:
            raw_a.bind(('127.0.0.1', 0))
            raw_b.bind(('127.0.0.1', 0))
            sa = _ImpairedUdpSocket(raw_a, block_inbound=True)
            res = tc.run_voice_stream(
                (sa, None, raw_b.getsockname()),
                (raw_b, None, raw_a.getsockname()),
                duration=0.4,
                handshake_timeout=0.35,
                tail=0.1,
            )
            self.assertTrue(res['inbound_blocked'])
            self.assertFalse(res['ok'])
            self.assertEqual(res['verdict'], 'broken')

    def test_windows_connection_reset_and_strict_max_bytes_cap(self):
        class ResetOnceSocket:
            def __init__(self, inner):
                self._inner = inner
                self._raised = False

            def settimeout(self, t):
                return self._inner.settimeout(t)

            def sendto(self, data, addr):
                return self._inner.sendto(data, addr)

            def recvfrom(self, n):
                if not self._raised:
                    self._raised = True
                    raise ConnectionResetError('simulated WinError 10054')
                return self._inner.recvfrom(n)

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw_a, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw_b:
            raw_a.bind(('127.0.0.1', 0))
            raw_b.bind(('127.0.0.1', 0))
            sa = ResetOnceSocket(raw_a)
            sb = ResetOnceSocket(raw_b)
            res = tc.run_voice_stream(
                (sa, None, raw_b.getsockname()),
                (sb, None, raw_a.getsockname()),
                duration=0.6,
                interval=0.02,
                payload_size=160,
                max_bytes=1200,
                handshake_timeout=0.5,
                tail=0.1,
            )
            self.assertLessEqual(res['bytes_total'], 1200)
            self.assertFalse(res['inbound_blocked'])

    def test_calls_trial_rejects_blocked_mode(self):
        session = SimpleNamespace(
            port=41234,
            state=lambda: {'current': {'id': 'a' * 16}, 'nodes': []},
        )
        svc = SimpleNamespace(
            connection=SimpleNamespace(session=session, settings={'mode': 'blocked', 'chain': False, 'without_server': False}),
            truth=SimpleNamespace(),
        )
        job = SimpleNamespace(progress=lambda *a: None, stopped=lambda: False)
        with self.assertRaises(UnblockError) as ctx:
            asyncio.run(tc.calls_trial(svc, job, 1.0, True))
        self.assertEqual(ctx.exception.code, 'not_running')

    def test_calls_trial_filters_second_node_by_checked_only_permitted_and_exits(self):
        n_cur = SimpleNamespace(key='a' * 64, name='Cur')
        n_unv = SimpleNamespace(key='b' * 64, name='Unverified')
        n_blocked = SimpleNamespace(key='c' * 64, name='BlockedExit')
        n_ok = SimpleNamespace(key='d' * 64, name='Allowed')
        nodes = {n.key[:16]: n for n in (n_cur, n_unv, n_blocked, n_ok)}
        picked = []

        def fake_beside(ways, ask):
            picked.append([w[0].key[:16] for w in ways])
            return ask([(ways[0], 41235, 'u', 'p')])

        session = SimpleNamespace(
            port=41234,
            _options=object(),
            permitted=lambda node, opts: node.key != n_blocked.key,
            credentials=lambda: None,
            beside=fake_beside,
            state=lambda: {
                'current': {'id': n_cur.key[:16]},
                'nodes': [
                    {'id': n_cur.key[:16], 'code': None, 'delay': 10},
                    {'id': n_unv.key[:16], 'code': None, 'delay': 15},
                    {'id': n_blocked.key[:16], 'code': None, 'delay': 20},
                    {'id': n_ok.key[:16], 'code': None, 'delay': 25},
                ],
            },
        )
        recorded = []
        svc = SimpleNamespace(
            connection=SimpleNamespace(session=session, settings={'mode': 'all', 'chain': False, 'without_server': False, 'shield': 'one', 'strategy': 'auto'}),
            private=SimpleNamespace(get=lambda k, d=None: None),
            options=lambda: {'checked_only': True, 'shield': 'one'},
            find=lambda ident: nodes[ident],
            network=lambda: 'net1',
            truth=SimpleNamespace(record_trial=lambda seen, res: recorded.append((seen, res))),
        )
        job = SimpleNamespace(progress=lambda *a: None, stopped=lambda: False)
        with mock.patch('proxy_workbench.unblock.nodes.profile.carries_udp', return_value=True), \
                mock.patch('proxy_workbench.unblock.nodes.profile.proven', side_effect=lambda node: node.key != n_unv.key), \
                mock.patch('proxy_workbench.unblock.service.purpose._filter_exits', side_effect=lambda s, ns: [n for n in ns if n.key == n_ok.key]), \
                mock.patch.object(tc, 'run_trial_call', return_value={'ok': True, 'verdict': 'clean', 'mode': 'two_servers'}):
            res = asyncio.run(tc.calls_trial(svc, job, 1.0, True))
        self.assertEqual(picked, [[n_ok.key[:16]]])
        self.assertEqual(res['verdict'], 'clean')
        self.assertEqual(len(recorded), 1)


if __name__ == '__main__':
    unittest.main()
