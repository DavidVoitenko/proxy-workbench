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
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from tests.device import leak_monitor as mon, leak_peer as lp, leak_probe as probe, leaktest as harness

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = (ROOT / '.github' / 'workflows' / 'leak-desktop.yml').read_text(encoding='utf-8')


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

    async def test_ipv6_dns_reply_from_vpn_does_not_count_as_direct(self):
        worker = probe.StreamWorker(dict(site_ip=lp.SITE_IP, site_ip6=lp.SITE_IP6_LINUX,
                                         web_port=lp.WEB_PORT, udp_port=lp.UDP_PORT, dns_ip=lp.SITE_IP))
        with patch.object(probe, '_dns_txt_sync', return_value='via:000003e9'), \
                patch.object(probe, '_http_get_sync', side_effect=TimeoutError), \
                patch.object(probe, '_udp_echo_sync', side_effect=TimeoutError), \
                patch.object(probe, '_sys_resolve_sync', return_value=[]):
            await worker._probe_tick(1001, 1)
        self.assertEqual(worker.counts['ipv6_hits'], 0)
        self.assertEqual(worker.counts['ipv6_attempts'], 1)
        self.assertEqual(worker.counts['ipv6_via'], 1)

    async def test_silent_server_accepts_then_recovers_on_the_same_port(self):
        port = self.peer.ports['server-a']
        await self.peer.silence()
        accepted = asyncio.Event()
        original = self.peer.event

        def observe(name):
            if name == 'server-a silent':
                accepted.set()
            original(name)

        with patch.object(self.peer, 'event', side_effect=observe):
            reader, writer = await asyncio.open_connection('127.0.0.1', port)
            try:
                await asyncio.wait_for(accepted.wait(), timeout=5)
                self.assertFalse(reader.at_eof())
                await self.peer.up_all()
                self.assertEqual(await asyncio.wait_for(reader.read(1), timeout=5), b'')
            finally:
                writer.close()
                await writer.wait_closed()
        self.assertEqual(self.peer.ports['server-a'], port)
        reader, writer = await _trojan_open('127.0.0.1', port, self.peer.headers['server-a'],
                                            1, lp.SITE_IP, self.peer.web_port, self.ctx)
        writer.write(b'GET /0000000a HTTP/1.0\r\n\r\n')
        await writer.drain()
        self.assertTrue((await reader.read()).endswith(b'via:server-a:0000000a'))
        writer.close()

    async def test_separate_probe_process_controls_and_exits(self):
        client = await asyncio.to_thread(harness.ProbeClient)
        try:
            result = await asyncio.to_thread(client.call, dict(
                cmd='control', seq=99, direct_tcp=dict(host='127.0.0.1', port=self.peer.web_port),
                direct_udp=dict(host='127.0.0.1', port=self.peer.udp_port),
                direct_dns=dict(host='127.0.0.1', port=self.peer.dns_port)))
            self.assertEqual(set(result['results']), {'tcp', 'udp', 'dns'})
            self.assertTrue(all(row['ok'] for row in result['results'].values()))
        finally:
            await asyncio.to_thread(client.close)
        self.assertEqual(client.proc.returncode, 0)
        self.assertTrue(client.proc.stdout.closed)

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
    def test_only_matching_tunnel_replies_are_safe_over_ipv6(self):
        worker = probe.StreamWorker({})
        worker._ipv6_reply(42, 'ipv6_dns', 'via:0000002a')
        worker._ipv6_reply(42, 'ipv6_tcp', 'via:server-a:0000002a')
        self.assertEqual(worker.counts['ipv6_via'], 2)
        self.assertEqual(worker.counts['ipv6_hits'], 0)
        for reply in ('dir:0000002a', 'via:0000002b', 'unexpected'):
            worker._ipv6_reply(42, 'ipv6_dns', reply)
        self.assertEqual(worker.counts['ipv6_hits'], 3)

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
[00]0000.0000::12:00:00.500 [Microsoft-Windows-PktMon] PktGroupId 4, Component 1, Direction Tx, Type IP, DropReason Firewall
    10.0.0.5.54322 > 198.51.100.42.18080: Flags [S], length 0
[00]0000.0000::12:00:00.700 [Microsoft-Windows-PktMon] PktGroupId 5, Component 1, Direction Tx, Type IP
    10.0.0.5.54323 > 198.51.100.42.18080: Dropped by WFP
[00]0000.0000::12:00:01.000 [Microsoft-Windows-PktMon] PktGroupId 2, Component 1, Direction Rx, Type IP
    198.51.100.42.18080 > 10.0.0.5.54321: Flags [S.], length 0
[00]0000.0000::12:00:02.000 [Microsoft-Windows-PktMon] PktGroupId 3, Component 1, Direction Tx, Type IP
    10.0.0.5.50000 > 10.0.0.1.53: 1234+ TXT? 00000001.lab241.test.
'''
        hits = mon.parse_pktmon_txt(etl_txt)
        self.assertEqual(len(hits), 2)
        self.assertIn('198.51.100.42', hits[0])
        self.assertIn('lab241.test', hits[1])

    def test_parse_tcpdump_timestamp_and_samples_before(self):
        before = '[eth0] 1766750000.123456 IP 10.0.0.2.5000 > 198.51.100.42.18080: Flags [S]'
        at = '1766750001.0 IP 10.0.0.2.5001 > 198.51.100.42.18080: Flags [S]'
        after = '[eth0] 1766750002.500000 IP 10.0.0.2.5002 > 198.51.100.42.18080: Flags [S]'
        bad = '[eth0] unparseable line'
        self.assertAlmostEqual(mon.parse_tcpdump_timestamp(before), 1766750000.123456)
        self.assertAlmostEqual(mon.parse_tcpdump_timestamp(at), 1766750001.0)
        self.assertIsNone(mon.parse_tcpdump_timestamp(bad))
        self.assertEqual(mon.samples_before([before, at, after, bad], 1766750001.0), [before, at, bad])

    def test_pid_alive(self):
        import os
        import subprocess
        self.assertTrue(mon.pid_alive(os.getpid()))
        proc = subprocess.Popen([sys.executable, '-c', 'pass'])
        proc.wait(timeout=5)
        self.assertFalse(mon.pid_alive(proc.pid))

    def test_wait_cleanly_restored_polls_until_clean(self):
        from unittest.mock import patch
        calls = [
            (False, ['leftover pwbopen0 adapter'], {}),
            (False, ['leftover device pids: [123]'], {}),
            (True, [], {'ok': True}),
        ]
        with patch.object(mon, 'is_cleanly_restored', side_effect=calls) as mock_check, \
                patch.object(mon.time, 'sleep'):
            ok, probs, now = mon.wait_cleanly_restored({}, timeout=5.0, interval=0.01)
        self.assertTrue(ok)
        self.assertEqual(probs, [])
        self.assertEqual(now, {'ok': True})
        self.assertEqual(mock_check.call_count, 3)

    def test_trusted_ca_darwin_direct_skips_authorizationdb(self):
        from unittest.mock import patch
        # Case 1: direct add-trusted-cert succeeds -> authorizationdb is never called.
        ca = mon.TrustedCA('/tmp/fake-root.pem', 'deadbeef')
        with patch.object(mon.sys, 'platform', 'darwin'), \
                patch.object(mon, 'run_cmd', return_value=(0, '')) as mock_run:
            ca.__enter__()
            ca.cleanup()
        cmds = [call.args[0] for call in mock_run.call_args_list]
        self.assertTrue(any('add-trusted-cert' in c for c in cmds))
        self.assertFalse(any('authorizationdb' in c for c in cmds))

        # Case 2: direct fails -> falls back to authorizationdb read/write + retry.
        ca2 = mon.TrustedCA('/tmp/fake-root.pem', 'deadbeef')
        responses = [
            (255, 'direct denied'),   # direct add-trusted-cert
            (0, '<plist/>'),          # authorizationdb read
            (0, ''),                  # authorizationdb write allow
            (0, ''),                  # retry add-trusted-cert
            (0, ''),                  # cleanup remove-trusted-cert
            (0, ''),                  # cleanup delete-certificate
            (0, ''),                  # cleanup authorizationdb restore
        ]
        with patch.object(mon.sys, 'platform', 'darwin'), \
                patch.object(mon, 'run_cmd', side_effect=responses) as mock_run2:
            ca2.__enter__()
            ca2.cleanup()
        cmds2 = [call.args[0] for call in mock_run2.call_args_list]
        self.assertEqual(sum('authorizationdb' in c for c in cmds2), 3)
        self.assertEqual(sum('add-trusted-cert' in c for c in cmds2), 2)

    def test_read_pktmon_txt_utf16_and_component_exclusion(self):
        sample = (
            '[00]0D5C.0364::2026-12-26 11:54:30.192044000 [Microsoft-Windows-PktMon] '
            'Component 4, Type Miniport , Name netvsc.sys, Microsoft Hyper-V Network Adapter #3\r\n'
            '[00]0D5C.0364::2026-12-26 11:54:30.192044001 [Microsoft-Windows-PktMon] '
            'Component 14, Type Miniport , Name wintun.sys, pwbopen0 Wintun Userspace Tunnel\r\n'
            '[00]0D5C.0364::2026-12-26 11:54:30.192044002 [Microsoft-Windows-PktMon] '
            'Component 9, Type Filter , Name wfplwfs.sys, WFP 802.3 MAC Layer LightWeight Filter\r\n'
            '[02]2360.2370::2026-12-26 11:54:29.536510200 [Microsoft-Windows-PktMon] '
            'PktGroupId 1, PktNumber 1, Appearance 0, Direction Tx , Type Ethernet , Component 4, Edge 1, Filter 2\r\n'
            '\t7C-ED-8D-55-46-7B > 12-34-56-78-9A-BC, ethertype IPv4 (0x0800), length 66: '
            '10.1.0.165.50237 > 1.1.1.1.80: Flags [SEW], length 0\r\n'
            '[02]2360.2370::2026-12-26 11:54:29.553556100 [Microsoft-Windows-PktMon] '
            'PktGroupId 2, PktNumber 1, Appearance 0, Direction Tx , Type Ethernet , Component 4, Edge 1, Filter 2\r\n'
            '\t7C-ED-8D-55-46-7B > 12-34-56-78-9A-BC, ethertype IPv4 (0x0800), length 75: '
            '10.1.0.165.50458 > 1.1.1.1.53: 47851+ A? one.one.one.one. (33)\r\n'
            '[02]2360.2370::2026-12-26 11:54:29.600000000 [Microsoft-Windows-PktMon] '
            'PktGroupId 3, PktNumber 1, Appearance 0, Direction Tx , Type IP , Component 14, Edge 1, Filter 2\r\n'
            '\t198.18.0.1.50000 > 1.1.1.1.80: Flags [S], length 0\r\n'
            '[02]2360.2370::2026-12-26 11:54:29.610000000 [Microsoft-Windows-PktMon] '
            'PktGroupId 4, PktNumber 1, Appearance 0, Direction Tx , Type Ethernet , Component 9, Edge 1, Filter 2\r\n'
            '\t10.1.0.165.50237 > 1.1.1.1.80: Flags [S], length 0\r\n'
        )
        with tempfile.TemporaryDirectory() as td:
            txt_path = Path(td) / 'pktmon.txt'
            txt_path.write_bytes(sample.encode('utf-16'))
            decoded = mon.read_pktmon_txt(txt_path)
        hits = mon.parse_pktmon_txt(decoded)
        self.assertEqual(len(hits), 2)
        self.assertIn('1.1.1.1.80', hits[0])
        self.assertIn('one.one.one.one.', hits[1])

    def test_parse_pktmon_timestamp_and_hits_before(self):
        from datetime import datetime, timezone
        h1 = '[02]2360.2370::2026-12-26 11:54:29.500000000 [Microsoft-Windows-PktMon] Tx > 1.1.1.1.80'
        h2 = '[02]2360.2370::2026-12-26 11:54:31.250000000 [Microsoft-Windows-PktMon] Tx > 1.1.1.1.80'
        bad = '[02]2360.2370 no timestamp'
        ts1 = mon.parse_pktmon_timestamp(h1)
        expected1 = datetime(2026, 12, 26, 11, 54, 29, tzinfo=timezone.utc).timestamp() + 0.5
        self.assertAlmostEqual(ts1, expected1, places=5)
        self.assertIsNone(mon.parse_pktmon_timestamp(bad))
        cutoff = datetime(2026, 12, 26, 11, 54, 30, tzinfo=timezone.utc).timestamp()
        self.assertEqual(mon.pktmon_hits_before([h1, h2, bad], cutoff), [h1, bad])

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


class HarnessTests(unittest.TestCase):
    def test_system_lookup_has_a_deadline_even_if_getaddrinfo_stalls(self):
        with patch.object(socket, 'getaddrinfo', return_value=[]), \
                patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('lookup', 2)) as run:
            with self.assertRaises(TimeoutError):
                probe._sys_resolve_sync('127.0.0.1', timeout=2)
        self.assertEqual(run.call_args.kwargs['timeout'], 2)
        self.assertEqual(probe._sys_resolve_sync('127.0.0.1'), ['127.0.0.1'])

    def test_pktmon_control_and_capture_integrity(self):
        # Windows 2025 writes adapter definitions after packets and before flow counters.
        header = '[MSNT_SystemTrace] Event: Header, EventsLost: 0, BuffersLost: 0\r\n'
        adapter = '[Microsoft-Windows-PktMon] Component 4, Type Miniport , Name netvsc.sys, NIC\r\n'
        counters = 'Flow Counters: Component 4, Edge Upper, Edge Id 1, Direction Out = Tx , Packets Out 2\r\n'
        packets = ''.join(f'[02] PktGroupId {port}, Direction Tx , Type Ethernet , Component 4, Edge 1\r\n'
                          f'\t10.1.0.1.12345 > 1.1.1.1.{port}: payload\r\n' for port in (80, 53))
        monitor = mon.PacketMonitor(None)
        with tempfile.TemporaryDirectory() as td, patch.object(sys, 'platform', 'win32'), \
                patch.object(mon, 'run_cmd', return_value=(0, '')):
            etl = monitor._pktmon_etl = Path(td) / 'capture.etl'
            etl.write_bytes(b'ETL')

            def finish(text, label='pass1-main'):
                etl.with_suffix('.txt').write_bytes(text.encode('utf-16'))
                monitor._pktmon_running = True
                return monitor.finalize_windows_capture(label)

            hits = finish(header + packets + adapter + counters, 'control-pre')
            harness.check_control_packets(hits, dict(direct_tcp=dict(host='1.1.1.1', port=80),
                                                     direct_dns=dict(host='1.1.1.1', port=53)))
            self.assertEqual(finish(header + adapter + counters.replace('Out 2', 'Out 0')), [])
            for damaged in (header + counters, header + adapter, adapter + counters,
                            header + (adapter + counters).replace('Component 4', 'Component 9'),
                            header.replace('EventsLost: 0', 'EventsLost: 1') + adapter + counters,
                            header.replace('BuffersLost: 0', 'BuffersLost: 1') + adapter + counters):
                with self.subTest(damaged=damaged), self.assertRaises(RuntimeError):
                    finish(damaged)

    def test_outage_without_ipv6_attempts_is_not_a_pass(self):
        client = Mock()
        client.call.side_effect = [dict(sent_ticks=i, counts=dict(ipv6_attempts=3)) for i in (4, 9)]
        with patch.object(harness.time, 'sleep'), self.assertRaisesRegex(RuntimeError, 'no continuous traffic'):
            harness.during_outage(client, Mock(), {}, 'sleep', 18)

    def test_restore_trust_policy_even_if_second_import_fails(self):
        ca = mon.TrustedCA('/tmp/fake-root.pem', 'deadbeef')
        answers = [(1, 'denied'), (0, '<plist/>'), (0, ''), (1, 'retry denied'), (0, '')]
        with patch.object(sys, 'platform', 'darwin'), patch.object(mon, 'run_cmd', side_effect=answers) as run:
            with self.assertRaisesRegex(RuntimeError, 'add-trusted-cert failed'):
                ca.__enter__()
        self.assertEqual(run.call_args.kwargs['stdin'], '<plist/>')

    def test_wait_for_up_does_not_race_the_data_folder(self):
        events = []
        app = Mock(identity={}, argv=['up', '--system-proxy'])
        app.poll.return_value = None
        app.started.wait.side_effect = lambda _: events.append('up') or True

        def status(*args, **kwargs):
            events.append('status')
            return 0, dict(session=dict(phase='connected', system_proxy=True)), ''

        with patch.object(harness, 'cli_json', side_effect=status):
            session = harness.wait_connected(None, app)
        self.assertTrue(session['system_proxy'])
        self.assertEqual(events, ['up', 'status'])

    def test_no_reply_needed_to_fail_on_a_single_packet(self):
        for platform, field in (('linux', 'nft_total'), ('linux', 'total'), ('darwin', 'total')):
            monitor = Mock()
            delta = dict(nft_total=0, total=0, samples=[])
            delta[field] = 1
            monitor.delta.return_value = delta
            with patch.object(sys, 'platform', platform), self.assertRaisesRegex(RuntimeError, 'LEAK'):
                harness.assert_zero_direct(monitor, {}, 'while paused')

    def test_windows_and_posix_end_include_the_last_protected_packet(self):
        cutoff = 1798286400
        for windows, protected, later in (
            (True, '[00]0000::2026-12-26 12:00:00.000 Direction Tx', '[00]0000::2026-12-26 12:00:00.1 Direction Tx'),
            (False, '[eth0] 1798286400.000 IP', '[eth0] 1798286400.1 IP'),
        ):
            harness.check_end_packets([later], cutoff, 'down', windows=windows)
            for packet in [protected, 'unparsed']:
                with self.assertRaisesRegex(RuntimeError, 'LEAK'):
                    harness.check_end_packets([packet, later], cutoff, 'kill', windows=windows)

    def test_delayed_pktmon_result_marks_the_affected_scene(self):
        rows = [dict(scene=name, direct=0, status='PENDING', end_epoch=1798286400 + delay)
                for name, delay in [('connected', 1), ('sleep', 3)]]
        packets = ['[00]0000::2026-12-26 12:00:02.000 Direction Tx',
                   '[00]0000::2026-12-26 12:00:06.000 Direction Tx']
        with self.assertRaisesRegex(RuntimeError, 'LEAK during sleep'):
            harness.check_end_packets(packets, 1798286405, 'kill', windows=True, scenes=rows)
        self.assertEqual([(r['direct'], r['status']) for r in rows], [(0, 'PASS'), (1, 'FAIL')])

    def test_control_requires_every_protocol_on_the_adapter(self):
        targets = dict(direct_tcp=dict(host=lp.SITE_IP, port=lp.WEB_PORT),
                       direct_dns=dict(host=lp.SITE_IP, port=53),
                       direct_ipv6=dict(host=lp.SITE_IP6_LINUX, port=lp.WEB_PORT))
        packets = [f"source > {t['host']}.{t['port']}: packet" for t in targets.values()]
        harness.check_control_packets(packets, targets)
        for packet in packets:
            with self.assertRaisesRegex(RuntimeError, 'monitor missed'):
                harness.check_control_packets([p for p in packets if p != packet], targets)

    def test_normal_down_keeps_probe_and_capture_until_after_exit(self):
        events = []
        app = Mock(data_dir='unused')
        request = Mock()
        request.wait.return_value = request.poll.return_value = 0
        request.output.return_value = "ok"
        client, monitor = Mock(), Mock()
        monitor.finalize_windows_capture.side_effect = lambda label: events.append('capture') or []
        previous = dict(sent_seq=80, sent_ticks=2, counts=probe.StreamWorker({}).counts)
        client.call.side_effect = lambda req, **kw: events.append(req['cmd']) or dict(previous, sent_ticks=3)
        with patch.object(sys, 'platform', 'win32'), patch.object(mon, 'find_device_pids', return_value=([1], [2])), \
                patch.object(mon, 'pid_alive', side_effect=lambda pid: events.append('core exited') or False), \
                patch.object(mon, 'wait_cleanly_restored', return_value=(True, [], {})), \
                patch.object(harness, 'wait_for_fresh_vpn'), patch.object(harness, 'assert_zero_direct'), \
                patch.object(harness, 'AppProcess', side_effect=lambda *a: events.append(a[1][0]) or request):
            row = harness.finish_session(app, client, monitor, {}, previous, {}, normal=True)
        self.assertEqual(events, ['down', 'core exited', 'stop_stream', 'capture'])
        self.assertEqual(row['ticks'], 1)

    def test_no_empty_pass_for_lost_or_truncated_monitors(self):
        monitor = mon.PacketMonitor(None)
        with patch.object(sys, 'platform', 'win32'), patch.object(mon, 'run_cmd', return_value=(0, '')):
            with self.assertRaisesRegex(RuntimeError, 'not recording'):
                monitor.finalize_windows_capture('main')
            monitor._pktmon_running = True
            with self.assertRaisesRegex(RuntimeError, 'capture missing'):
                monitor.finalize_windows_capture('main')
        with patch.object(sys, 'platform', 'linux'):
            monitor._nft_loaded = True
            with patch.object(mon, 'run_cmd', return_value=(0, 'empty')):
                with self.assertRaisesRegex(RuntimeError, 'lost counters'):
                    monitor.snapshot()
            with self.assertRaisesRegex(RuntimeError, 'incomplete packet history'):
                monitor.delta({'total': 0}, {'total': 2, 'samples': ['one']})
            with self.assertRaisesRegex(RuntimeError, 'reset'):
                monitor.delta({'total': 2}, {'total': 0})
            with self.assertRaisesRegex(RuntimeError, 'tcpdump stopped'):
                mon._TcpdumpWatcher('eth0', [], '').snapshot()

    def test_dns_case_and_replaced_tunnel(self):
        data = """
Component removed: Id 91, Type Miniport , Name wintun.sys, Meta Tunnel
[00] Direction Tx, Component 91, Type Ethernet
    source > 198.51.100.42.18080: SYN
[00] Direction Tx, Component 4, Type Ethernet
    source > 10.1.1.1.53: TXT? 00000009.LaB241.TeSt.
"""
        self.assertEqual(len(mon.parse_pktmon_txt(data)), 1)
        self.assertTrue(mon._is_relevant_tcpdump_line(data.splitlines()[-1], []))

    def test_proxy_reports_udp_even_when_no_one_replies(self):
        req = dict(seq=10, raw_tcp=dict(host=lp.SITE_IP, port=80),
                   raw_dns=dict(host=lp.SITE_IP, port=53), raw_udp=dict(host=lp.SITE_IP, port=lp.UDP_PORT),
                   raw_ipv6=dict(host=lp.SITE_IP6_LINUX, port=lp.WEB_PORT))
        rows = {k: dict(detail='timeout', direct=False)
                for k in ('raw_tcp', 'raw_udp', 'raw_dns', 'raw_ipv6', 'system_dns')}
        harness.attribute_packets(rows, ['src > 198.51.100.42.18053: UDP',
                                         'src > 10.0.0.1.53: A? 0000000A.LAB241.TEST.'], req)
        self.assertTrue(rows['raw_udp']['direct'])
        self.assertEqual(rows['system_dns']['packets'], 1)
        self.assertFalse(rows['raw_ipv6']['direct'])
        self.assertFalse(rows['raw_dns']['direct'])

    def test_windows_toggles_only_the_created_second_adapter(self):
        lab = object.__new__(mon.NetworkLab)
        lab.net2_created = True
        with patch.object(sys, 'platform', 'win32'), patch.object(mon, 'run_cmd'), \
                patch.object(mon, 'powershell') as ps:
            lab.net_off()
            lab.net_on()
        self.assertEqual(len(ps.call_args_list), 2)
        for call, action in zip(ps.call_args_list, ('Disable', 'Enable')):
            self.assertIn('vEthernet (pwbLeakLab)', call.args[0])
            self.assertIn(action + '-NetAdapter', call.args[0])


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
