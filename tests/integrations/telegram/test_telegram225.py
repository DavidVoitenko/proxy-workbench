"""First-response Telegram checks using private data and a loopback-only protocol fixture."""
import hashlib
import io
import json
import secrets
import socket
import socketserver
import struct
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from proxy_workbench import __main__
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.integrations.telegram import probe as telegram_probe
from tests.workspace import test_telegram223 as exports


class Reply(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(3)
        init = self.rfile.read(64)
        if len(init) != 64:
            return
        key = self.server.secret

        def cipher(seed):
            return Cipher(algorithms.AES(hashlib.sha256(seed[:32] + key).digest()), modes.CTR(seed[32:]))

        seed = init[8:56]
        clear = cipher(seed).decryptor().update(init + self.rfile.read(44))
        if clear[56:62] != b'\xee\xee\xee\xee\x02\x00':
            return
        length, auth, msg, size, op, nonce = struct.unpack('<IQQII16s', clear[64:])
        if (length, auth, msg % 4, size, op) != (40, 0, 0, 20, 0xbe7e8ef1):
            return
        self.server.calls.append(nonce)
        mode = self.server.mode
        if mode == 'drop':
            return
        if mode == 'stale':
            nonce = bytes(16)
        body = struct.pack('<I16s16s', 0x05162463, nonce, secrets.token_bytes(16))
        body += b'\x08abcdefgh\x00\x00\x00' + struct.pack('<IIQ', 0x1cb5c415, 1, 123)
        payload = struct.pack('<QQI', 0, int(time.time()) * 2**32 + 1, len(body)) + body
        if mode == 'slow':
            time.sleep(.15)
        if mode == 'rate':
            payload = struct.pack('<i', -429)
        if mode == 'malformed':
            payload = payload[:-4]
        packet = struct.pack('<I', 2**24 if mode == 'oversize' else len(payload)) + payload
        encrypted = cipher(seed[::-1]).encryptor().update(packet)
        self.wfile.write(encrypted[:2])
        self.wfile.write(encrypted[2:])


class MTProxy(unittest.TestCase):
    setUp = exports.TelegramMTProto.setUp
    save = exports.TelegramMTProto.save
    tokens = exports.TelegramMTProto.tokens
    cli = exports.TelegramMTProto.cli

    def prepare(self, *modes):
        self.servers = []
        inputs = []
        for mode in modes:
            server = self.enterContext(socketserver.ThreadingTCPServer(('127.0.0.1', 0), Reply))
            server.secret = secrets.token_bytes(16)
            server.mode, server.calls = mode, []
            thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
            thread.start()
            self.addCleanup(thread.join, 2)
            self.addCleanup(server.shutdown)
            self.servers.append(server)
            inputs.append(dict(server='owned.invalid', port=server.server_address[1], secret=server.secret.hex()))
        self.save(inputs)
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        return self.tokens()

    def run_check(self, tokens, *extra, code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = __main__.main(['telegram-profile', '--mtproto', str(self.source), '--check-mtproto',
                                    '--select', *tokens, '--confirm', '--confirm-network', *extra])
        self.assertEqual(result, code, err.getvalue())
        for marker in ('owned.invalid', 'tg://', str(self.home), *tokens, *(s.secret.hex() for s in self.servers)):
            self.assertNotIn(marker, out.getvalue()+err.getvalue())
        return json.loads(err.getvalue() if code == 2 else out.getvalue())

    def test_rank_only_correlated_responses_and_skip_refusals_in_export(self):
        tokens = self.prepare('slow', 'ok', 'stale', 'drop', 'malformed', 'oversize')
        report = self.run_check(tokens, '--output', str(self.target), '--confirm-credentials', code=1)
        self.assertEqual((report['passed'], report['count'], report['checked']), (2, 2, 6))
        self.assertEqual([row['file_row'] for row in report['rows'][:2]], [2, 1])
        self.assertEqual({r['result'] for r in report['rows'][2:]}, {'incomplete', 'invalid_reply'})
        self.assertTrue(report['handshake_tested'])
        self.assertTrue(all(row['tcp_connected'] and row['checked_at'] for row in report['rows']))
        self.assertFalse(report['telegram_tested'])
        links = exports.Page(self.target).links
        self.assertEqual(len(links), 2)
        for link, server in zip(links, (self.servers[1], self.servers[0])):
            self.assertIn(server.secret.hex(), link)
        self.assertEqual(len({n for server in self.servers for n in server.calls}), 6)

    def test_offline_by_default_and_fresh_selection_required(self):
        token, = self.prepare('ok')
        self.cli('--select', token, '--confirm', '--check-mtproto', error='confirmation_required')
        self.cli('--confirm-network', error='invalid_arguments')
        self.cli('--select', token, '--confirm', '--confirm-network', '--check-mtproto',
                 '--output', str(self.target), error='confirmation_required')
        self.resolve.assert_not_awaited()
        result = self.run_check([token])
        self.assertEqual(result['passed'], 1)
        self.assertFalse(result['written'])
        self.assertFalse(self.target.exists())
        self.save([exports.ROW])
        self.assertEqual(self.run_check([token], code=2)['error'], 'selection_changed')
        self.assertEqual(len(self.servers[0].calls), 1)

    def test_stop_queued_work_on_flood_response(self):
        tokens = self.prepare('rate', 'rate', 'ok', 'ok')
        report = self.run_check(tokens, '--output', str(self.target), '--confirm-credentials', code=1)
        self.assertEqual(report['passed'], 0)
        self.assertFalse(self.target.exists())
        self.assertIn('rate_limited', [row['result'] for row in report['rows']])
        self.assertFalse(any(s.calls for s in self.servers[2:]))

    def test_local_and_mixed_dns_are_rejected_before_tcp(self):
        with patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected connection')):
            for host in ('127.0.0.1', 'owned.invalid'):
                self.save([dict(exports.ROW, server=host)])
                with patch('asyncio.BaseEventLoop.getaddrinfo', return_value=[
                        (socket.AF_INET, 1, 6, '', ('93.184.216.34', 9443)),
                        (socket.AF_INET, 1, 6, '', ('127.0.0.1', 9443))]):
                    self.servers = []
                    report = self.run_check(self.tokens(), code=1)
                    self.assertEqual(report['rows'][0]['result'], 'unavailable')

    def test_published_initial_reply_matches_its_request_only(self):
        # Telegram's public plain-message example, Step 1 (not a live network test).
        # https://core.telegram.org/mtproto/samples-auth_key
        response = bytes.fromhex(
            '0000000000000000 01F4CCC26170466A 50000000 63241605 '
            '51A1143FC7A3666BE4BE54D6890A02DC 63248F6748214EAB8A2F4CC876E11974 '
            '082E9CDB98C80CDA4B000000 15c4b51c 03000000 '
            '85FD64DE851D9DD0 A5B7F709355FC30B 216BE86C022BB4C3')
        nonce = bytes.fromhex('51A1143FC7A3666BE4BE54D6890A02DC')
        self.assertEqual(telegram_probe._response(response, nonce), 'response_received')
        self.assertEqual(telegram_probe._response(response, bytes(16)), 'invalid_reply')

    def test_bad_transport_never_means_success(self):
        for raw in (b'', bytes(80), struct.pack('<i', -403), struct.pack('<i', -444)):
            self.assertNotEqual(telegram_probe._response(raw, bytes(16)), 'response_received')
