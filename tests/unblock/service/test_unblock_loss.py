"""Tests for bounded UDP packet loss measurement, wording borders, and truth integration."""
from __future__ import annotations

from pathlib import Path
import re
import socket
import struct
import threading
import time
from types import SimpleNamespace
import unittest

from proxy_workbench.unblock.service.quality import loss as service_loss
from proxy_workbench.unblock.service import truth as service_truth
from proxy_workbench.unblock.ways import stun

ROOT = Path(__file__).resolve().parents[3]


def _start_socks_stun_relay(testcase, handlers):
    """Loopback SOCKS5 UDP relay dispatching ATYP=3 domain names to handler functions."""
    server = socket.create_server(('127.0.0.1', 0))
    line = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    line.bind(('127.0.0.1', 0))
    testcase.addCleanup(server.close)
    testcase.addCleanup(line.close)
    seen_names = []

    def serve():
        while True:
            try:
                stream, _ = server.accept()
            except OSError:
                return
            with stream:
                try:
                    greeting = stream.recv(3)
                    if not greeting:
                        continue
                    stream.sendall(b'\5\0')
                    req = stream.recv(10)
                    if len(req) < 4:
                        continue
                    stream.sendall(b'\5\0\0\1\0\0\0\0' + struct.pack('!H', line.getsockname()[1]))
                    line.settimeout(3.0)
                    while True:
                        try:
                            packet, client = line.recvfrom(2048)
                        except OSError:
                            break
                        if len(packet) < 7 or packet[3] != 3:
                            continue
                        size = packet[4]
                        name = packet[5:5 + size].decode('ascii', errors='replace')
                        seen_names.append(name)
                        payload = packet[7 + size:]
                        asked = stun.decode(payload)
                        handler = handlers.get(name)
                        if handler is None:
                            continue
                        reply = handler(asked)
                        if reply is not None:
                            line.sendto(packet[:7 + size] + reply, client)
                except OSError:
                    continue

    threading.Thread(target=serve, daemon=True).start()
    return server.getsockname()[1], seen_names


def _success(asked):
    return stun.encode(stun.BINDING, stun.SUCCESS, transaction=asked.transaction)


class PacketLossTests(unittest.TestCase):
    def test_drops_every_third_packet(self):
        counter = [0]

        def drop_third(asked):
            counter[0] += 1
            if counter[0] % 3 == 0:
                return None
            return _success(asked)

        port, names = _start_socks_stun_relay(self, {'op1.example': drop_third})
        began = time.monotonic()
        stats = service_loss.probe_loss(
            port,
            echoes=(('op1.example', 3478),),
            probes=20,
            window=2.0,
            interval=0.02,
            tail=0.25,
        )
        took = time.monotonic() - began
        self.assertIsNotNone(stats)
        self.assertTrue(stats['ok'])
        self.assertEqual(stats['sent'], 20)
        self.assertIn(stats['got'], (13, 14))
        self.assertGreaterEqual(stats['loss_pct'], 30)
        self.assertLessEqual(stats['loss_pct'], 35)
        self.assertEqual(stats['level'], 'poor')
        self.assertGreaterEqual(stats['delay_ms'], 1)
        self.assertGreaterEqual(stats['spread_ms'], 0)
        self.assertLess(took, 2.2)
        self.assertTrue(all(name == 'op1.example' for name in names))

    def test_zero_and_single_drop_levels(self):
        port_clean, _ = _start_socks_stun_relay(self, {'op1.example': _success})
        clean = service_loss.probe_loss(
            port_clean, echoes=(('op1.example', 3478),), probes=20, window=2.0, interval=0.015, tail=0.2,
        )
        self.assertEqual((clean['sent'], clean['got'], clean['loss_pct'], clean['level']), (20, 20, 0, 'good'))

        seq = [0]

        def drop_one(asked):
            seq[0] += 1
            return None if seq[0] == 10 else _success(asked)

        port_one, _ = _start_socks_stun_relay(self, {'op1.example': drop_one})
        one = service_loss.probe_loss(
            port_one, echoes=(('op1.example', 3478),), probes=20, window=2.0, interval=0.015, tail=0.2,
        )
        self.assertEqual((one['sent'], one['got'], one['loss_pct'], one['level']), (20, 19, 5, 'fair'))

    def test_two_operators_one_silent_no_false_loss(self):
        port, names = _start_socks_stun_relay(self, {
            'silent.example': lambda asked: None,
            'good.example': _success,
        })
        stats = service_loss.probe_loss(
            port,
            echoes=(('silent.example', 3478), ('good.example', 3478)),
            probes=20,
            window=2.0,
            interval=0.015,
            tail=0.2,
        )
        self.assertIsNotNone(stats)
        self.assertTrue(stats['ok'])
        self.assertEqual(stats['loss_pct'], 0)
        self.assertEqual(stats['level'], 'good')
        self.assertGreaterEqual(stats['got'], 10)
        self.assertEqual(set(names), {'silent.example', 'good.example'})

    def test_closed_port_and_all_silent(self):
        with socket.create_server(('127.0.0.1', 0)) as free:
            closed_port = free.getsockname()[1]
        self.assertIsNone(service_loss.probe_loss(closed_port, echoes=(('op1.example', 3478),), window=0.4))

        port_silent, _ = _start_socks_stun_relay(self, {'op1.example': lambda asked: None})
        silent = service_loss.probe_loss(
            port_silent, echoes=(('op1.example', 3478),), probes=6, window=0.4, interval=0.02, tail=0.15,
        )
        self.assertIsNotNone(silent)
        self.assertFalse(silent['ok'])
        self.assertEqual((silent['loss_pct'], silent['got'], silent['level']), (100, 0, 'poor'))

    def test_classify_borders_and_score(self):
        for pct, expected in (
            (None, None), (-1, None), (0, 'good'), (1, 'good'),
            (2, 'fair'), (5, 'fair'), (6, 'poor'), (33, 'poor'), (100, 'poor'),
        ):
            self.assertEqual(service_loss.classify(pct), expected, f'pct={pct}')
        self.assertLess(service_loss.score(60, 0), service_loss.score(40, 10))
        self.assertLess(service_loss.score(50, 0), service_loss.score(50, 5))

    def test_truth_record_and_forget(self):
        fake = SimpleNamespace(
            connection=SimpleNamespace(settings={'mode': 'all', 'without_server': False}, session=None, goes_on=True),
            auto=SimpleNamespace(hidden=lambda ident: True),
            promise=SimpleNamespace(hidden=lambda: False),
            options=lambda: {'device': False}, private={},
        )
        truth = service_truth.Truth(fake)
        truth._seen = ('n1', 'net1')
        truth._since = time.monotonic()
        truth.calls = True
        stats = dict(ok=True, delay_ms=42, spread_ms=8, loss_pct=5, sent=20, got=19, level='fair')
        truth.record_loss(('n1', 'net1'), stats)
        view = truth.view()
        self.assertEqual(view['calls'], 'pass')
        self.assertEqual(view['calls_loss']['loss_pct'], 5)
        self.assertEqual(view['calls_loss']['level'], 'fair')
        truth.forget()
        self.assertIsNone(truth.view()['calls_loss'])

    def test_frontend_texts_and_wiring(self):
        expected_en = {
            'loss.good': 'good',
            'loss.fair': 'fair',
            'loss.poor': 'poor',
            'loss.line': 'Lost packets: {pct}% · {word}',
        }
        expected_ru = {
            'loss.good': 'хорошо',
            'loss.fair': 'терпимо',
            'loss.poor': 'плохо',
            'loss.line': 'Потери пакетов: {pct}% · {word}',
        }
        for filename, expected in (('frontend/app/en.mjs', expected_en), ('frontend/app/ru.mjs', expected_ru)):
            content = (ROOT / filename).read_text(encoding='utf-8')
            for key, value in expected.items():
                self.assertIn(f"'{key}': \"{value}\"", content, f'{filename} missing {key}')
                self.assertNotIn('!', value)
                self.assertNotIn('\u2014', value)
                self.assertFalse(key.startswith('workspace.unblock.'))
        app_js = (ROOT / 'proxy_workbench/ui/app.js').read_text(encoding='utf-8')
        for key in expected_en:
            self.assertEqual(len(re.findall(rf"'{re.escape(key)}':", app_js)), 2, f'built app.js count for {key}')
        unblock_js = (ROOT / 'proxy_workbench/ui/unblock.js').read_text(encoding='utf-8')
        self.assertIn('truth().calls_loss', unblock_js)
        self.assertIn("t('loss.line'", unblock_js)


if __name__ == '__main__':
    unittest.main()
