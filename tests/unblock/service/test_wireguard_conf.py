"""Backend tests for previewing and importing WireGuard / AmneziaWG `.conf` files."""
from __future__ import annotations

import base64
import gzip
import http.client
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.service import service
from proxy_workbench.web import app as gui

PRIV_KEY = base64.b64encode(bytes(range(1, 33))).decode()
PUB_KEY = base64.b64encode(bytes(range(33, 65))).decode()
PSK_KEY = base64.b64encode(bytes(range(65, 97))).decode()
PRIV_KEY_2 = base64.b64encode(bytes(range(101, 133))).decode()
PUB_KEY_2 = base64.b64encode(bytes(range(133, 165))).decode()

WG_CONF = f"""[Interface]
PrivateKey = {PRIV_KEY}
Address = 10.7.0.2/32
DNS = 1.1.1.1

[Peer]
PublicKey = {PUB_KEY}
PresharedKey = {PSK_KEY}
AllowedIPs = 0.0.0.0/0, ::/0
Endpoint = 198.51.100.10:51820
"""

AWG_CONF = f"""[Interface]
PrivateKey = {PRIV_KEY}
Address = 10.8.0.2/32
Jc = 4
Jmin = 40
Jmax = 70
S1 = 15
S2 = 20
H1 = 123456
H2 = 234567
H3 = 345678
H4 = 456789

[Peer]
PublicKey = {PUB_KEY}
Endpoint = [2001:db8::10]:51821
AllowedIPs = 0.0.0.0/0
"""


class WireGuardConfServiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()
        self.server = gui.make_server(self.data)
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.app = self.server.app
        self.host = SimpleNamespace(server=self.server, app=self.app, _quitting=False)
        self.app._unblock = self.panel = service.Panel(self.host)
        self.panel.service.manager = runtime._Manager(None, self.data / 'proxy', None, None)

        def finish():
            self.server.shutdown()
            thread.join(5)
            self.app.close()
            self.server.server_close()
        self.addCleanup(finish)

        self.origin = f'http://127.0.0.1:{self.server.server_port}'
        self.headers = {
            'Content-Type': 'application/json',
            'Origin': self.origin,
            'X-Workbench-Request': 'gui',
            'Sec-Fetch-Site': 'same-origin',
            'Sec-Fetch-Mode': 'same-origin',
            'Sec-Fetch-Dest': 'empty',
        }
        _, reply = self.send({}, path='/api/session')
        self.headers['X-Workbench-Session'] = reply['session']

    def send(self, body, path='/api/unblock'):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=20)
        try:
            conn.request('POST', path, json.dumps(body), self.headers)
            reply = conn.getresponse()
            raw = reply.read()
        finally:
            conn.close()
        return reply.status, json.loads(raw)

    def _assert_no_secrets(self, payload, *secrets):
        blob = json.dumps(payload)
        for value in secrets:
            self.assertNotIn(value, blob)

    def test_preview_returns_country_and_address_without_keys(self):
        geo_dir = self.data / 'geoip'
        geo_dir.mkdir(parents=True, exist_ok=True)
        with gzip.open(geo_dir / geoip.DB_NAME, 'wt', encoding='utf-8') as handle:
            handle.write('198.51.100.0,198.51.100.255,NL\n')
        # Re-read the local database file without external access.
        status, preview = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'tunnel.conf'})
        self.assertEqual(status, 200)
        self.assertTrue(preview['ok'], preview)
        self.assertEqual(preview['kind'], 'wireguard')
        self.assertEqual(len(preview['servers']), 1)
        srv = preview['servers'][0]
        self.assertEqual(srv['address'], '198.51.100.10:51820')
        self.assertEqual(srv['server'], '198.51.100.10')
        self.assertEqual(srv['port'], 51820)
        self.assertEqual(srv['country'], 'NL')
        self.assertFalse(srv['amnezia'])
        self.assertFalse(srv['duplicate'])
        self._assert_no_secrets(preview, PRIV_KEY, PUB_KEY, PSK_KEY)

        # Preview alone does not save anything into the node store.
        self.assertEqual(self.panel.service.store.nodes(enabled=None), ())

    def test_preview_country_from_filename_and_unknown(self):
        _, named = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'Germany-home.conf'})
        self.assertTrue(named['ok'], named)
        self.assertEqual(named['servers'][0]['country'], 'DE')
        self.assertEqual(named['servers'][0]['name'], 'Germany-home')
        self._assert_no_secrets(named, PRIV_KEY, PUB_KEY, PSK_KEY)

        _, unknown = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'office.conf'})
        self.assertTrue(unknown['ok'], unknown)
        self.assertIsNone(unknown['servers'][0]['country'])
        self._assert_no_secrets(unknown, PRIV_KEY, PUB_KEY, PSK_KEY)

    def test_amneziawg_ipv6_preview_and_single_use_add(self):
        _, preview = self.send({'action': 'wireguard.preview', 'text': AWG_CONF, 'name': 'awg.conf'})
        self.assertTrue(preview['ok'], preview)
        self.assertEqual(preview['kind'], 'amneziawg')
        srv = preview['servers'][0]
        self.assertEqual(srv['address'], '[2001:db8::10]:51821')
        self.assertTrue(srv['amnezia'])
        self._assert_no_secrets(preview, PRIV_KEY, PUB_KEY)

        token = preview['confirm']
        _, added = self.send({'action': 'wireguard.add', 'confirm': token})
        self.assertTrue(added['ok'], added)
        self.assertEqual((added['added'], added['duplicates']), (1, 0))
        self.assertEqual(len(added['ids']), 1)
        self._assert_no_secrets(added, PRIV_KEY, PUB_KEY)

        # Confirmation token is single-use.
        _, reused = self.send({'action': 'wireguard.add', 'confirm': token})
        self.assertEqual(reused, {'ok': False, 'code': 'confirm_expired'})

        # Re-previewing reports duplicate=True and adding again reports duplicates=1.
        _, again = self.send({'action': 'wireguard.preview', 'text': AWG_CONF, 'name': 'awg.conf'})
        self.assertTrue(again['servers'][0]['duplicate'])
        _, dup_add = self.send({'action': 'wireguard.add', 'confirm': again['confirm']})
        self.assertEqual((dup_add['ok'], dup_add['added'], dup_add['duplicates']), (True, 0, 1))

        # State never exposes keys.
        _, state = self.send({'action': 'state'})
        self.assertEqual(len(state['nodes']), 1)
        self.assertEqual(state['nodes'][0]['kind'], 'wireguard')
        self._assert_no_secrets(state, PRIV_KEY, PUB_KEY)

    def test_cancel_and_failed_preview_clear_confirm_token(self):
        _, preview = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'one.conf'})
        self.assertTrue(preview['ok'])
        token = preview['confirm']
        _, cancelled = self.send({'action': 'wireguard.cancel'})
        self.assertEqual(cancelled, {'ok': True})
        _, after = self.send({'action': 'wireguard.add', 'confirm': token})
        self.assertEqual(after, {'ok': False, 'code': 'confirm_expired'})

        _, preview2 = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'two.conf'})
        token2 = preview2['confirm']
        _, bad = self.send({'action': 'wireguard.preview', 'text': '[Interface]\nPrivateKey = bad\n', 'name': 'bad.conf'})
        self.assertFalse(bad['ok'])
        _, after2 = self.send({'action': 'wireguard.add', 'confirm': token2})
        self.assertEqual(after2, {'ok': False, 'code': 'confirm_expired'})

    def test_multi_peer_and_select_start_uses_same_connection_path(self):
        multi = f"""[Interface]
PrivateKey = {PRIV_KEY}
Address = 10.9.0.2/32

[Peer]
# FirstPeer
PublicKey = {PUB_KEY}
Endpoint = 198.51.100.11:51820

[Peer]
# SecondPeer
PublicKey = {PUB_KEY_2}
Endpoint = 203.0.113.22:51822
"""
        _, preview = self.send({'action': 'wireguard.preview', 'text': multi, 'name': 'multi.conf'})
        self.assertTrue(preview['ok'], preview)
        self.assertEqual([s['address'] for s in preview['servers']], ['198.51.100.11:51820', '203.0.113.22:51822'])
        self._assert_no_secrets(preview, PRIV_KEY, PUB_KEY, PUB_KEY_2)

        _, added = self.send({'action': 'wireguard.add', 'confirm': preview['confirm']})
        self.assertEqual((added['ok'], added['added']), (True, 2))
        chosen = added['ids'][0]

        _, sel = self.send({'action': 'select', 'id': chosen})
        self.assertTrue(sel['ok'], sel)
        with mock.patch.object(self.panel.service.connection, 'start') as start:
            _, res = self.send({'action': 'start', 'country': '', 'strategy': 'manual'})
        self.assertTrue(res['ok'], res)
        start.assert_called_once()

    def test_error_codes_explain_broken_conf_without_leaking_keys(self):
        cases = [
            ('wrong extension', 'bad.txt', WG_CONF, 'conf_extension_required'),
            ('empty file', 'empty.conf', '   \n\t  ', 'empty_file'),
            ('too large', 'big.conf', WG_CONF + ('# padding\n' * 30_000), 'file_too_large'),
            ('binary nul', 'bin.conf', WG_CONF + '\x00', 'wg_not_conf'),
            ('not conf', 'plain.conf', f'vless://{PRIV_KEY}@example.org:443', 'wg_not_conf'),
            ('missing interface', 'nope.conf', f'[Peer]\nPublicKey = {PUB_KEY}\nEndpoint = 198.51.100.1:51820\n', 'wg_missing_interface'),
            ('missing peer', 'nope.conf', f'[Interface]\nPrivateKey = {PRIV_KEY}\nAddress = 10.0.0.2/32\n', 'wg_missing_peer'),
            ('bad private key', 'bad.conf', WG_CONF.replace(PRIV_KEY, 'not-a-valid-key'), 'invalid_private_key'),
            ('missing private key', 'bad.conf', WG_CONF.replace(f'PrivateKey = {PRIV_KEY}\n', ''), 'invalid_private_key'),
            ('bad address', 'bad.conf', WG_CONF.replace('10.7.0.2/32', '999.999.999.999/32'), 'invalid_address'),
            ('bad public key', 'bad.conf', WG_CONF.replace(PUB_KEY, 'bad-pub-key'), 'invalid_public_key'),
            ('bad preshared key', 'bad.conf', WG_CONF.replace(PSK_KEY, 'bad-psk-key'), 'wg_invalid_preshared_key'),
            ('missing endpoint', 'bad.conf', WG_CONF.replace('Endpoint = 198.51.100.10:51820\n', ''), 'wg_missing_endpoint'),
            ('bad endpoint port', 'bad.conf', WG_CONF.replace('51820', '99999'), 'invalid_port'),
            ('bad endpoint host', 'bad.conf', WG_CONF.replace('198.51.100.10:51820', 'invalid host:51820'), 'invalid_server'),
        ]
        for title, filename, text, expected_code in cases:
            with self.subTest(title=title):
                _, reply = self.send({'action': 'wireguard.preview', 'text': text, 'name': filename})
                self.assertFalse(reply['ok'], (title, reply))
                self.assertEqual(reply['code'], expected_code, (title, reply))
                self._assert_no_secrets(reply, PRIV_KEY, PUB_KEY, PSK_KEY, PRIV_KEY_2, PUB_KEY_2)

    def test_unexpected_error_does_not_log_keys(self):
        with mock.patch('proxy_workbench.unblock.service.incoming.wireguard_conf._parse_conf',
                        side_effect=RuntimeError(WG_CONF)), \
                self.assertLogs('proxy_workbench.unblock', 'WARNING') as logs:
            _, reply = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'boom.conf'})
        self.assertEqual(reply, {'ok': False, 'code': 'unavailable'})
        joined = ''.join(logs.output)
        self.assertNotIn(PRIV_KEY, joined)
        self.assertNotIn(PUB_KEY, joined)
        self.assertNotIn(PSK_KEY, joined)

    def test_cancel_with_stale_token_keeps_newer_preview(self):
        _, first = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'first.conf'})
        self.assertTrue(first['ok'], first)
        stale_token = first['confirm']

        _, second = self.send({'action': 'wireguard.preview', 'text': AWG_CONF, 'name': 'second.conf'})
        self.assertTrue(second['ok'], second)
        live_token = second['confirm']

        _, stale_cancel = self.send({'action': 'wireguard.cancel', 'confirm': stale_token})
        self.assertEqual(stale_cancel, {'ok': True})

        _, added = self.send({'action': 'wireguard.add', 'confirm': live_token})
        self.assertTrue(added['ok'], added)
        self.assertEqual(added['added'], 1)

        _, third = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'third.conf'})
        live_token_3 = third['confirm']
        _, matched_cancel = self.send({'action': 'wireguard.cancel', 'confirm': live_token_3})
        self.assertEqual(matched_cancel, {'ok': True})
        _, expired = self.send({'action': 'wireguard.add', 'confirm': live_token_3})
        self.assertEqual(expired, {'ok': False, 'code': 'confirm_expired'})

    def test_reimporting_disabled_duplicate_reenables_node(self):
        _, first = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'dup.conf'})
        _, added = self.send({'action': 'wireguard.add', 'confirm': first['confirm']})
        node_id = added['ids'][0]

        _, disabled = self.send({'action': 'enable', 'ids': [node_id], 'enabled': False})
        self.assertTrue(disabled['ok'], disabled)
        self.assertEqual(self.panel.service.store.nodes(enabled=True), ())

        _, second = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'dup.conf'})
        self.assertTrue(second['servers'][0]['duplicate'])
        _, readded = self.send({'action': 'wireguard.add', 'confirm': second['confirm']})
        self.assertEqual((readded['ok'], readded['added'], readded['duplicates']), (True, 0, 1))
        enabled_ids = [node.key[:16] for node in self.panel.service.store.nodes(enabled=True)]
        self.assertEqual(enabled_ids, [node_id])

    def test_offline_geoip_used_when_application_geo_cache_is_empty(self):
        geo_dir = self.data / 'geoip'
        geo_dir.mkdir(parents=True, exist_ok=True)
        with gzip.open(geo_dir / geoip.DB_NAME, 'wt', encoding='utf-8') as handle:
            handle.write('198.51.100.0,198.51.100.255,NL\n')

        self.panel.service.application = SimpleNamespace(geo_cache=(None, None), geo=lambda: None)
        _, preview = self.send({'action': 'wireguard.preview', 'text': WG_CONF, 'name': 'office.conf'})
        self.assertTrue(preview['ok'], preview)
        self.assertEqual(preview['servers'][0]['country'], 'NL')

    def test_key_in_comment_is_scrubbed_from_server_name(self):
        commented = (
            f"# note {PRIV_KEY}\n"
            f"[Interface]\n"
            f"PrivateKey = {PRIV_KEY}\n"
            f"Address = 10.7.0.2/32\n\n"
            f"# peer {PUB_KEY}\n"
            f"[Peer]\n"
            f"PublicKey = {PUB_KEY}\n"
            f"Endpoint = 198.51.100.10:51820\n"
        )
        _, preview = self.send({'action': 'wireguard.preview', 'text': commented, 'name': 'clean.conf'})
        self.assertTrue(preview['ok'], preview)
        self._assert_no_secrets(preview, PRIV_KEY, PUB_KEY)
        self.assertEqual(preview['servers'][0]['name'], 'clean')

        _, added = self.send({'action': 'wireguard.add', 'confirm': preview['confirm']})
        self.assertTrue(added['ok'], added)
        _, state = self.send({'action': 'state'})
        self._assert_no_secrets(state, PRIV_KEY, PUB_KEY)


if __name__ == '__main__':
    unittest.main()
