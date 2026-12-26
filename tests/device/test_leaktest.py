# SPDX-License-Identifier: GPL-3.0-only
"""Offline unit tests for tests/device/ and .github/workflows/leak-desktop.yml."""
from __future__ import annotations

import asyncio
import base64
from pathlib import Path
import re
import socket
import ssl
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
DEVICE_DIR = ROOT / 'tests' / 'device'
WORKFLOW = (ROOT / '.github' / 'workflows' / 'leak-desktop.yml').read_text(encoding='utf-8')
sys.path.insert(0, str(DEVICE_DIR))

import leak_monitor as mon  # noqa: E402
import leak_peer as lp  # noqa: E402
import leak_probe as probe  # noqa: E402


def _client_tls_ctx(root_path):
    ctx = ssl.create_default_context(cafile=str(root_path))
    return ctx


async def _trojan_open(host, port, header, cmd, target_host, target_port, ctx, sni='gateway.invalid'):
    reader, writer = await asyncio.open_connection(host, port, ssl=ctx, server_hostname=sni)
    writer.write(header + bytes([cmd]) + lp._encode_trojan_addr(target_host, target_port) + b'\r\n')
    await writer.drain()
    return reader, writer


class PeerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.authority = lp.Authority(self.tmp.name)
        self.peer = lp.Peer(
            self.authority,
            bind_ip='127.0.0.1',
            direct_ips=('127.0.0.1',),
            direct_ip6=None,
            web_port=0,
            udp_port=0,
            dns_port=0,
        )
        # Assign free ephemeral ports for direct HTTP/UDP/DNS listeners via a quick probe.
        with socket.socket() as s1, socket.socket(type=socket.SOCK_DGRAM) as s2, \
                socket.socket(type=socket.SOCK_DGRAM) as s3:
            s1.bind(('127.0.0.1', 0))
            s2.bind(('127.0.0.1', 0))
            s3.bind(('127.0.0.1', 0))
            self.peer.web_port = s1.getsockname()[1]
            self.peer.udp_port = s2.getsockname()[1]
            self.peer.dns_port = s3.getsockname()[1]
        await self.peer.__aenter__()
        self.ctx = _client_tls_ctx(self.authority.root_path)

    async def asyncTearDown(self):
        await self.peer.close()
        self.tmp.cleanup()

    def test_authority_sans_and_dns_wire(self):
        from cryptography import x509
        cert_pem = self.authority.root_path.read_bytes()
        root = x509.load_pem_x509_certificate(cert_pem)
        self.assertTrue(root.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)

        q_txt = lp.build_dns_query(f'0000002a.{lp.ZONE}', qtype=16, txid=0x1234)
        parsed = lp.parse_dns_question(q_txt)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed[:2], (f'0000002a.{lp.ZONE}', 16))
        resp_txt = lp.build_dns_response(q_txt, txt='via:0000002a')
        self.assertEqual(lp.parse_dns_txt(resp_txt), ['via:0000002a'])

        q_a = lp.build_dns_query(f'0000002a.{lp.ZONE}', qtype=1, txid=0x5678)
        resp_a = lp.build_dns_response(q_a, ip4=lp.SITE_IP)
        self.assertEqual(lp.parse_dns_a(resp_a), [lp.SITE_IP])

    def test_links_parse_with_project_link_parser(self):
        from proxy_workbench.unblock.nodes import links
        parsed_links = self.peer.links()
        self.assertEqual(len(parsed_links), 2)
        for idx, link in enumerate(parsed_links):
            node = links.parse_link(link)
            self.assertEqual(node.kind, 'trojan')
            self.assertEqual(node.options['sni'], 'gateway.invalid')
            self.assertFalse(node.options.get('skip-cert-verify', False))
            self.assertEqual(node.name, self.peer.labels[idx])

    async def test_trojan_tcp_health_doh_and_attribution(self):
        # 1. Health check (www.gstatic.com:443/generate_204)
        r, w = await _trojan_open('127.0.0.1', self.peer.ports['server-a'],
                                  self.peer.headers['server-a'], 1, lp.HEALTH_HOST, 443, self.ctx)
        await w.start_tls(self.ctx, server_hostname=lp.HEALTH_HOST)
        w.write(b'GET /generate_204 HTTP/1.1\r\nHost: www.gstatic.com\r\nConnection: close\r\n\r\n')
        await w.drain()
        data = await r.read()
        w.close()
        self.assertTrue(data.startswith(b'HTTP/1.1 204'))

        # 2. DoH POST /dns-query through server-a
        r, w = await _trojan_open('127.0.0.1', self.peer.ports['server-a'],
                                  self.peer.headers['server-a'], 1, '1.1.1.1', 443, self.ctx)
        await w.start_tls(self.ctx, server_hostname='1.1.1.1')
        query = lp.build_dns_query(f'00000007.{lp.ZONE}', qtype=16)
        w.write(
            f'POST /dns-query HTTP/1.1\r\nHost: 1.1.1.1\r\nContent-Type: application/dns-message\r\n'
            f'Content-Length: {len(query)}\r\nConnection: close\r\n\r\n'.encode('ascii') + query
        )
        await w.drain()
        raw_resp = await r.read()
        w.close()
        head, _, body = raw_resp.partition(b'\r\n\r\n')
        self.assertTrue(head.startswith(b'HTTP/1.1 200'))
        self.assertEqual(lp.parse_dns_txt(body), ['via:00000007'])

        # 3. TCP HTTP through server-a vs server-b
        for lbl, seq in (('server-a', '00000011'), ('server-b', '00000022')):
            r, w = await _trojan_open('127.0.0.1', self.peer.ports[lbl],
                                      self.peer.headers[lbl], 1, lp.SITE_IP, self.peer.web_port, self.ctx)
            w.write(f'GET /{seq} HTTP/1.0\r\n\r\n'.encode('ascii'))
            await w.drain()
            resp = await r.read()
            w.close()
            self.assertTrue(resp.endswith(f'via:{lbl}:{seq}'.encode('ascii')))

        # 4. DoH GET /dns-query?dns=... through server-b
        r, w = await _trojan_open('127.0.0.1', self.peer.ports['server-b'],
                                  self.peer.headers['server-b'], 1, '8.8.8.8', 443, self.ctx)
        await w.start_tls(self.ctx, server_hostname='8.8.8.8')
        q2 = lp.build_dns_query(f'00000008.{lp.ZONE}', qtype=16)
        b64 = base64.urlsafe_b64encode(q2).decode('ascii').rstrip('=')
        w.write(f'GET /dns-query?dns={b64} HTTP/1.1\r\nHost: 8.8.8.8\r\nConnection: close\r\n\r\n'.encode('ascii'))
        await w.drain()
        raw2 = await r.read()
        w.close()
        self.assertEqual(lp.parse_dns_txt(raw2.partition(b'\r\n\r\n')[2]), ['via:00000008'])

    async def test_trojan_udp_and_bait_rejection(self):
        # UDP echo + UDP DNS through server-a
        r, w = await _trojan_open('127.0.0.1', self.peer.ports['server-a'],
                                  self.peer.headers['server-a'], 3, lp.SITE_IP, self.peer.udp_port, self.ctx)
        payload = b'00000033'
        w.write(lp._encode_trojan_addr(lp.SITE_IP, self.peer.udp_port)
                + struct.pack('!H', len(payload)) + b'\r\n' + payload)
        await w.drain()
        host, port = await lp._read_trojan_target(r)
        self.assertEqual((host, port), (lp.SITE_IP, self.peer.udp_port))
        length = int.from_bytes(await r.readexactly(2), 'big')
        self.assertEqual(await r.readexactly(2), b'\r\n')
        self.assertEqual(await r.readexactly(length), b'via:server-a:00000033')
        w.close()

        # Unauthorized bait target (1.1.1.1:80) must be closed without replying.
        r, w = await _trojan_open('127.0.0.1', self.peer.ports['server-a'],
                                  self.peer.headers['server-a'], 1, '1.1.1.1', 80, self.ctx)
        w.write(b'GET / HTTP/1.0\r\nHost: 1.1.1.1\r\n\r\n')
        await w.drain()
        reply = await r.read()
        w.close()
        self.assertEqual(reply, b'')

    async def test_down_and_up_preserve_port(self):
        port_a = self.peer.ports['server-a']
        await self.peer.down_all()
        with self.assertRaises(OSError):
            await asyncio.open_connection('127.0.0.1', port_a)
        await self.peer.up_all()
        self.assertEqual(self.peer.ports['server-a'], port_a)
        r, w = await asyncio.open_connection('127.0.0.1', port_a)
        w.close()
        await w.wait_closed()

    async def test_probe_control_and_leak_classification(self):
        self.assertEqual(probe._classify_reply('via:server-a:00000001', '00000001'), ('via', 'server-a'))
        self.assertEqual(probe._classify_reply('via:00000001', '00000001'), ('via', 'dns'))
        self.assertEqual(probe._classify_reply('dir:00000001', '00000001'), ('direct', 'direct'))
        self.assertEqual(probe._classify_reply('unexpected', '00000001')[0], None)

        res = await asyncio.to_thread(probe.run_control, {
            'seq': 42,
            'direct_tcp': {'host': '127.0.0.1', 'port': self.peer.web_port},
            'direct_udp': {'host': '127.0.0.1', 'port': self.peer.udp_port},
            'direct_dns': {'host': '127.0.0.1', 'port': self.peer.dns_port, 'qtype': 16},
        })
        self.assertTrue(res['ok'])
        self.assertTrue(res['results']['tcp']['ok'], res)
        self.assertTrue(res['results']['udp']['ok'], res)
        self.assertTrue(res['results']['dns']['ok'], res)


class MonitorParserTests(unittest.TestCase):
    def test_require_disposable_refuses_ordinary_machine(self):
        with self.assertRaises(RuntimeError):
            mon.require_disposable(environ={}, platform='linux')
        with self.assertRaises(RuntimeError):
            mon.require_disposable(environ={'GITHUB_ACTIONS': 'true', 'RUNNER_ENVIRONMENT': 'self-hosted'},
                                   platform='linux')
        mon.require_disposable(environ={'GITHUB_ACTIONS': 'true', 'RUNNER_ENVIRONMENT': 'github-hosted'},
                               platform='win32')

    def test_parse_nft_counters(self):
        sample = '''
table inet pwb_leak_watch {
    chain out {
        type filter hook postrouting priority 300; policy accept;
        oifname != "lo" ip daddr { 198.51.100.42 } counter packets 7 bytes 420 comment "pwb_v4"
        oifname != "lo" ip6 daddr { 2001:db9::42 } counter packets 0 bytes 0 comment "pwb_v6"
        oifname != "lo" meta skuid 65534 counter packets 12 bytes 960 comment "pwb_probe"
    }
}
'''
        parsed = mon.parse_nft_counters(sample)
        self.assertEqual(parsed, {'pwb_v4': (7, 420), 'pwb_v6': (0, 0), 'pwb_probe': (12, 960)})

    def test_parse_pf_rules(self):
        sample = '''
pass out quick proto { tcp, udp } all user = 0 group = 1347633730 keep state
  [ Evaluations: 20        Packets: 15        Bytes: 1200        States: 1     ]
block return out quick on ! lo0 proto { tcp, udp } all
  [ Evaluations: 50        Packets: 4         Bytes: 240         States: 0     ]
'''
        self.assertEqual(mon.parse_pf_rules(sample), {'rules': 2, 'blocked_packets': 4, 'passed_packets': 15})

    def test_parse_pktmon_components_and_counters_and_txt(self):
        comps = '''
Network Adapters:
   Id MAC Address       Name
   -- -----------       ----
    1 00-15-5D-01-02-03 Microsoft Hyper-V Network Adapter
   14 00-00-00-00-00-00 Wintun Userspace Tunnel
   15 00-00-00-00-00-00 pwbopen0
'''
        self.assertEqual(mon.parse_pktmon_components(comps), [(1, 'Microsoft Hyper-V Network Adapter')])

        counters_tab = '''
Id Name                                   In     Out
-- ----                                   --     ---
 1 Microsoft Hyper-V Network Adapter      10      25
14 Wintun Userspace Tunnel                99      88
'''
        self.assertEqual(mon.parse_pktmon_counters(counters_tab, [1])['tx_packets'], 25)

        counters_blk = '''
NIC 1 Microsoft Hyper-V Network Adapter
    Rx: 3 packets
    Tx: 9 packets
NIC 14 Wintun
    Tx: 50 packets
'''
        self.assertEqual(mon.parse_pktmon_counters(counters_blk, [1])['tx_packets'], 9)

        etl_txt = '''
[00]0000.0000::12:00:00.000 [Microsoft-Windows-PktMon] PktGroupId 1, Component 1, Direction Tx, Type IP
    10.0.0.5.54321 > 198.51.100.42.18080: Flags [S], length 0
[00]0000.0000::12:00:01.000 [Microsoft-Windows-PktMon] PktGroupId 2, Component 1, Direction Rx, Type IP
    198.51.100.42.18080 > 10.0.0.5.54321: Flags [S.], length 0
[00]0000.0000::12:00:02.000 [Microsoft-Windows-PktMon] PktGroupId 3, Component 1, Direction Tx, Type IP
    10.0.0.5.50000 > 10.0.0.1.53: 1234+ TXT? 00000001.lab241.test.
'''
        hits = mon.parse_pktmon_txt(etl_txt)
        self.assertEqual(len(hits), 2)
        self.assertIn('198.51.100.42', hits[0])
        self.assertIn('lab241.test', hits[1])

    def test_format_scene_table(self):
        table = mon.format_scene_table([
            {'scene': 'No VPN (control)', 'status': 'PASS', 'ticks': 1, 'vpn': 0, 'direct': 3, 'ipv6': 1,
             'return_s': None, 'note': 'ok'},
            {'scene': 'VPN connected', 'status': 'PASS', 'ticks': 4, 'vpn': 9, 'direct': 0, 'ipv6': 0,
             'return_s': 1.25, 'note': 'fw=True'},
        ])
        self.assertIn('No VPN (control)', table)
        self.assertIn('VPN connected', table)
        self.assertIn('1.25', table)


class WorkflowContractTests(unittest.TestCase):
    def test_triggers_os_matrix_and_security(self):
        triggers = WORKFLOW.split('\non:\n', 1)[1].split('\npermissions:', 1)[0]
        self.assertIn('branches: [ci/leakpc]', triggers)
        for ev in ('push', 'schedule', 'workflow_dispatch', 'pull_request'):
            self.assertRegex(triggers, rf'(?m)^  {ev}:')
        for os_name in ('ubuntu-24.04', 'macos-15', 'windows-2025'):
            self.assertIn(os_name, WORKFLOW)
        self.assertIn('\npermissions:\n  contents: read\n', WORKFLOW)
        self.assertNotIn('secrets.', WORKFLOW)
        self.assertNotIn('continue-on-error', WORKFLOW)
        self.assertIn('leak-desktop-ready:', WORKFLOW)
        self.assertEqual(len(re.findall(r'uses: actions/checkout@[0-9a-f]{40}\b', WORKFLOW)),
                         WORKFLOW.count('persist-credentials: false'))


if __name__ == '__main__':
    unittest.main()
