"""Tests for purpose-aware server selection and parity with Android engine/task.go."""
from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import socket
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import fast as service_fast
from proxy_workbench.unblock.service import loss as service_loss
from proxy_workbench.unblock.service import purpose as service_purpose
from proxy_workbench.unblock.service import truth as service_truth
from proxy_workbench.unblock.ways import stun


def _start_throttled_http(testcase, payload_size=256 * 1024, delay_s=0.0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def do_GET(self):
            chunk = b'x' * min(payload_size, 32768)
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(payload_size))
            self.end_headers()
            sent = 0
            chunks = max(1, (payload_size + len(chunk) - 1) // len(chunk))
            while sent < payload_size:
                if delay_s > 0:
                    time.sleep(delay_s / chunks)
                take = min(len(chunk), payload_size - sent)
                self.wfile.write(chunk[:take])
                self.wfile.flush()
                sent += take

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    testcase.addCleanup(server.shutdown)
    testcase.addCleanup(server.server_close)
    return f'http://127.0.0.1:{server.server_address[1]}/__down?bytes={{bytes}}'


def _start_auth_socks_stun(testcase, expected_login, handler):
    server = socket.create_server(('127.0.0.1', 0))
    line = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    line.bind(('127.0.0.1', 0))
    testcase.addCleanup(server.close)
    testcase.addCleanup(line.close)

    def serve():
        while True:
            try:
                stream, _ = server.accept()
            except OSError:
                return
            with stream:
                try:
                    greeting = stream.recv(3)
                    if expected_login is not None:
                        if greeting != b'\5\1\2':
                            continue
                        stream.sendall(b'\5\2')
                        ver = stream.recv(1)
                        ulen = stream.recv(1)[0]
                        user = stream.recv(ulen).decode('utf-8')
                        plen = stream.recv(1)[0]
                        pw = stream.recv(plen).decode('utf-8')
                        ok = (user, pw) == expected_login
                        stream.sendall(b'\1' + (b'\0' if ok else b'\1'))
                        if not ok:
                            continue
                    else:
                        stream.sendall(b'\5\0')
                    req = stream.recv(10)
                    if len(req) < 4:
                        continue
                    stream.sendall(b'\5\0\0\1\0\0\0\0' + struct.pack('!H', line.getsockname()[1]))
                    line.settimeout(2.0)
                    while True:
                        try:
                            packet, client = line.recvfrom(2048)
                        except OSError:
                            break
                        if len(packet) < 7 or packet[3] != 3:
                            continue
                        size = packet[4]
                        payload = packet[7 + size:]
                        asked = stun.decode(payload)
                        reply = handler(asked)
                        if reply is not None:
                            line.sendto(packet[:7 + size] + reply, client)
                except OSError:
                    continue

    threading.Thread(target=serve, daemon=True).start()
    return server.getsockname()[1]


class PurposeParityTests(unittest.TestCase):
    def test_clean_and_defaults(self):
        self.assertEqual(service_purpose.clean(None), 'everything')
        self.assertEqual(service_purpose.clean(''), 'everything')
        for item in ('everything', 'video', 'calls', 'games', 'ai'):
            self.assertEqual(service_purpose.clean(item), item)
        self.assertEqual(service_purpose.clean(' CALLS '), 'calls')
        with self.assertRaises(UnblockError):
            service_purpose.clean('downloads')

    def test_fits_matches_android_task_go(self):
        # Video threshold: >= 2000 kbps
        self.assertFalse(service_purpose.fits('video', kbps=1999))
        self.assertTrue(service_purpose.fits('video', kbps=2000))
        # Calls threshold: udp <= 250, spread <= 80, loss <= 5
        self.assertTrue(service_purpose.fits('calls', udp_ms=250, spread_ms=80, loss_pct=5))
        self.assertFalse(service_purpose.fits('calls', udp_ms=251, spread_ms=10, loss_pct=0))
        self.assertFalse(service_purpose.fits('calls', udp_ms=50, spread_ms=81, loss_pct=0))
        self.assertFalse(service_purpose.fits('calls', udp_ms=50, spread_ms=10, loss_pct=6))
        self.assertFalse(service_purpose.fits('calls', udp_ms=0, spread_ms=0, loss_pct=0))
        # Games threshold: udp <= 180, spread <= 60, loss <= 5
        self.assertTrue(service_purpose.fits('games', udp_ms=180, spread_ms=60, loss_pct=5))
        self.assertFalse(service_purpose.fits('games', udp_ms=181, spread_ms=10, loss_pct=0))
        self.assertFalse(service_purpose.fits('games', udp_ms=50, spread_ms=61, loss_pct=0))
        self.assertFalse(service_purpose.fits('games', udp_ms=50, spread_ms=10, loss_pct=6))
        # Unknown loss (-1) matches Go taskFits (<= 5 is True)
        self.assertTrue(service_purpose.fits('calls', udp_ms=50, spread_ms=10, loss_pct=-1))

    def test_rank_video_unverified_85_pct_penalty(self):
        metrics = {
            'unv': dict(kbps=5000, udp_ms=0, spread_ms=-1, loss_pct=-1),  # effective 4250
            'ver': dict(kbps=4500, udp_ms=0, spread_ms=-1, loss_pct=-1),  # effective 4500
            'slow': dict(kbps=1000, udp_ms=0, spread_ms=-1, loss_pct=-1),
        }
        ordered, matched = service_purpose.rank_candidates(
            'video', ['slow', 'unv', 'ver'], metrics, unverified_fn=lambda x: x == 'unv',
        )
        self.assertTrue(matched)
        self.assertEqual(ordered, ['ver', 'unv', 'slow'])

    def test_rank_calls_vs_games_spread_weight_and_loss_penalty(self):
        # a: udp=50, spread=40, loss=0 -> calls score = 50 + 80 = 130; games score = 50 + 40 = 90
        # b: udp=80, spread=10, loss=0 -> calls score = 80 + 20 = 100; games score = 80 + 10 = 90
        # tie-break for games on equal score=90: loss(0==0), then udp(50 < 80) -> a wins for games, b wins for calls!
        metrics = {
            'a': dict(kbps=0, udp_ms=50, spread_ms=40, loss_pct=0),
            'b': dict(kbps=0, udp_ms=80, spread_ms=10, loss_pct=0),
            'lossy': dict(kbps=0, udp_ms=40, spread_ms=5, loss_pct=4),  # penalty +60
        }
        calls_ord, matched = service_purpose.rank_candidates('calls', ['a', 'b', 'lossy'], metrics)
        self.assertTrue(matched)
        self.assertEqual(calls_ord[0], 'b')
        games_ord, matched = service_purpose.rank_candidates('games', ['a', 'b', 'lossy'], metrics)
        self.assertTrue(matched)
        self.assertEqual(games_ord[0], 'a')

    def test_unverified_udp_penalty_and_fallback(self):
        metrics = {
            'unv': dict(kbps=0, udp_ms=40, spread_ms=5, loss_pct=0),  # +120 => 170
            'ver': dict(kbps=0, udp_ms=100, spread_ms=5, loss_pct=0),  # 110
        }
        ordered, matched = service_purpose.rank_candidates(
            'calls', ['unv', 'ver'], metrics, unverified_fn=lambda x: x == 'unv',
        )
        self.assertTrue(matched)
        self.assertEqual(ordered, ['ver', 'unv'])

        # Fallback when nothing fits preserves order and returns matched=False.
        bad = {'x': dict(kbps=500, udp_ms=0, spread_ms=-1, loss_pct=100), 'y': dict(kbps=800, udp_ms=0, spread_ms=-1, loss_pct=100)}
        ordered, matched = service_purpose.rank_candidates('video', ['x', 'y'], bad)
        self.assertFalse(matched)
        self.assertEqual(ordered, ['x', 'y'])

    def test_measure_video_and_authenticated_udp_probe(self):
        fast_url = _start_throttled_http(self, payload_size=256 * 1024, delay_s=0.0)
        slow_url = _start_throttled_http(self, payload_size=128 * 1024, delay_s=0.45)
        fast_kbps = service_purpose.measure_video(
            None, sources=((fast_url, False),), limit_bytes=256 * 1024, timeout=3.0, allow_loopback_http=True,
        )
        slow_kbps = service_purpose.measure_video(
            None, sources=((slow_url, False),), limit_bytes=128 * 1024, timeout=3.0, allow_loopback_http=True,
        )
        self.assertGreater(fast_kbps, 2000)
        self.assertGreater(slow_kbps, 0)
        self.assertGreater(fast_kbps, slow_kbps)

        port = _start_auth_socks_stun(
            self, ('guest', 'secret'),
            lambda asked: stun.encode(stun.BINDING, stun.SUCCESS, transaction=asked.transaction),
        )
        res = service_purpose.measure_udp(
            port, login=('guest', 'secret'), echoes=(('op1.example', 3478),), probes=6, window=1.0, interval=0.02, tail=0.2,
        )
        self.assertGreater(res['udp_ms'], 0)
        self.assertEqual(res['loss_pct'], 0)

        bad_res = service_purpose.measure_udp(
            port, login=('guest', 'wrong'), echoes=(('op1.example', 3478),), probes=4, window=0.6, interval=0.02, tail=0.1,
        )
        self.assertEqual(bad_res['udp_ms'], 0)

    def test_summarize_loss_drops_worst_outlier(self):
        # 8 samples: worst outlier (999) should be ignored in spread
        summary = service_loss.summarize_loss(8, [10, 12, 13, 14, 15, 16, 18, 999])
        self.assertTrue(summary['ok'])
        self.assertEqual(summary['spread_ms'], 8)
        self.assertEqual(summary['loss_pct'], 0)

    def test_fast_rank_nodes_unchanged_without_purpose(self):
        nodes = [
            SimpleNamespace(key='a' * 64, source='public'),
            SimpleNamespace(key='b' * 64, source='public'),
            SimpleNamespace(key='c' * 64, source='public'),
        ]
        svc = SimpleNamespace(private={})
        base = service_fast.rank_nodes(
            svc, nodes, only='public', last=None, before={}, hours={}, country_ranks={}, stars={}, seed=42,
        )
        same = service_fast.rank_nodes(
            svc, nodes, only='public', last=None, before={}, hours={}, country_ranks={}, stars={}, seed=42,
            purpose_ranks=None,
        )
        self.assertEqual([n.key for n in base], [n.key for n in same])
        boosted = service_fast.rank_nodes(
            svc, nodes, only='public', last=None, before={}, hours={}, country_ranks={}, stars={}, seed=42,
            purpose_ranks={'c' * 16: 1},
        )
        self.assertEqual(boosted[0].key, 'c' * 64)

    def test_switch_checked_fallback_does_not_pin_selected(self):
        saved = {'selected': None}

        class FakePrivate:
            def get(self, key, default=None):
                return saved.get(key, default)

            def set(self, **kw):
                saved.update(kw)

        selected_calls = []
        session = SimpleNamespace(state=lambda: {'current': {'id': 'a' * 16}})
        node_b = SimpleNamespace(key='b' * 64, name='B')
        connection = SimpleNamespace(
            session=session,
            settings={'hide_address': False, 'shield': 'one', 'strategy': 'auto'},
            starting=False,
            _turn=SimpleNamespace(locked=lambda: False),
            select=lambda ident: (selected_calls.append(ident), saved.update(selected=ident)),
        )
        svc = SimpleNamespace(
            connection=connection,
            auto=SimpleNamespace(_measure=lambda: None, _refused=lambda x: False),
            private=FakePrivate(),
            options=lambda: {'shield': 'one'},
            find=lambda ident: node_b,
        )
        ok = asyncio.run(service_purpose._switch_checked(svc, 'b' * 16, expected_current='a' * 16))
        self.assertTrue(ok)
        self.assertEqual(selected_calls, ['b' * 16])
        self.assertIsNone(saved['selected'])

    def test_purpose_persists_across_server_change(self):
        saved = {'purpose': 'calls'}
        private = SimpleNamespace(
            get=lambda key, default=None: saved.get(key, default),
            set=lambda **kw: saved.update(kw),
        )
        svc = SimpleNamespace(private=private, connection=SimpleNamespace(session=None))
        t = service_truth.Truth(svc)
        t._seen = ('a' * 16, 'net1')
        self.assertEqual(t._purpose_view()['purpose'], 'calls')
        t._seen = ('b' * 16, 'net1')
        self.assertEqual(t._purpose_view()['purpose'], 'calls')

    def test_purpose_apply_ai_switches_or_falls_back_or_held(self):
        saved = {'purpose': 'ai', 'selected': None}

        class FakePrivate:
            def get(self, key, default=None):
                return saved.get(key, default)

            def set(self, **kw):
                saved.update(kw)

        node_a = SimpleNamespace(key='a' * 64, name='A')
        node_b = SimpleNamespace(key='b' * 64, name='B')
        nodes = {node_a.key[:16]: node_a, node_b.key[:16]: node_b}
        switched = []

        def fake_beside(ways, ask):
            return ask([(ways[0], 41235, 'u', 'p')])

        session = SimpleNamespace(
            port=41234,
            credentials=lambda: None,
            beside=fake_beside,
            state=lambda: {
                'current': {'id': node_a.key[:16]},
                'nodes': [
                    {'id': node_a.key[:16], 'code': None, 'delay': 10},
                    {'id': node_b.key[:16], 'code': None, 'delay': 20},
                ],
            },
        )
        svc = SimpleNamespace(
            private=FakePrivate(),
            options=lambda: {'shield': 'one', 'checked_only': False},
            connection=SimpleNamespace(session=session, settings={'mode': 'all', 'shield': 'one', 'strategy': 'auto'}),
            sites=SimpleNamespace(network=lambda port, login=None: (port, login)),
            find=lambda ident: nodes[ident],
        )
        svc.truth = service_truth.Truth(svc)
        job = SimpleNamespace()

        # 1) Current fails AI, spare B passes -> switches to B.
        async def fake_visits(net, hosts, timeout):
            return {'chat.openai.com': None if net[0] == 41235 else 'site_country'}

        async def fake_switch(s, target_id, expected_current=None):
            switched.append((target_id, expected_current))
            return True

        with mock.patch('proxy_workbench.unblock.service.sites.visits', side_effect=fake_visits), \
                mock.patch.object(service_purpose, '_switch_checked', side_effect=fake_switch):
            res = asyncio.run(service_purpose.purpose_apply(svc, job, 'ai'))
        self.assertTrue(res['matched'])
        self.assertTrue(res['switched'])
        self.assertEqual(switched, [(node_b.key[:16], node_a.key[:16])])

        # 2) Neither opens AI -> honest fallback note.
        async def fail_visits(net, hosts, timeout):
            return {'chat.openai.com': 'site_country'}

        with mock.patch('proxy_workbench.unblock.service.sites.visits', side_effect=fail_visits):
            res_fb = asyncio.run(service_purpose.purpose_apply(svc, job, 'ai'))
        self.assertFalse(res_fb['matched'])
        self.assertEqual(res_fb['note'], 'fallback')

        # 3) Switching disallowed (pinned) -> note='held'.
        saved['selected'] = node_a.key[:16]
        res_held = asyncio.run(service_purpose.purpose_apply(svc, job, 'ai'))
        self.assertEqual(res_held['note'], 'held')

    def test_truth_tick_zero_purpose_probes_for_everything(self):
        session = SimpleNamespace(
            port=41234,
            state=lambda: {'state': 'on', 'current': {'id': 'a' * 16}, 'nodes': []},
        )
        svc = SimpleNamespace(
            private=SimpleNamespace(get=lambda k, d=None: 'everything' if k == 'purpose' else d),
            connection=SimpleNamespace(
                session=session,
                settings={'mode': 'all', 'without_server': False, 'device': False, 'chain': False},
                starting=False,
                door=False,
                captured=lambda: True,
            ),
            auto=SimpleNamespace(active=False, unmeasured=lambda: None, hidden=lambda i: '1.2.3.4'),
            network=lambda: 'net1',
            options=lambda: {'device': False},
        )
        t = service_truth.Truth(svc)
        with mock.patch.object(service_purpose, 'apply_after_connect') as apply_mock:
            asyncio.run(t.tick())
        apply_mock.assert_not_called()


if __name__ == '__main__':
    unittest.main()
