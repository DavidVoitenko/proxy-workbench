"""Tests for single-purpose WireGuard peer invitations, NAT assessment, and loopback port gate."""
from __future__ import annotations

import asyncio
from contextlib import redirect_stderr, redirect_stdout, suppress
import errno
import io
import ipaddress
import json
import os
from pathlib import Path
import pickle
import socket
import struct
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench import __main__ as main_entry
from proxy_workbench.unblock.servers.portmap import Mapping, Opened
from proxy_workbench.vpn import peer_tunnel, peers
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wireguard import profile as wg_profile


PUBLIC = '198.51.100.7' if ipaddress.ip_address('198.51.100.7').is_global else '9.9.9.7'
PUBLIC_RELAY = '198.51.100.20:51820' if ipaddress.ip_address('198.51.100.20').is_global else '9.9.9.20:51820'


class FakeClock:
    def __init__(self, start=1_800_000_000.0):
        self.wall = float(start)
        self.mono = 100.0

    def time(self) -> float:
        return self.wall

    def monotonic(self) -> float:
        return self.mono

    def advance(self, seconds: float) -> None:
        self.wall += seconds
        self.mono += seconds


class FakePortMap:
    def __init__(self):
        self.opened = []
        self.closed_calls = 0

    def open(self, wanted):
        mappings = tuple(
            Mapping(proto, internal, external, '198.51.100.10', 'pcp', 3600)
            for proto, internal, external in wanted
        )
        self.opened.extend(mappings)
        return Opened('198.51.100.10', mappings)

    def close(self):
        self.closed_calls += 1
        self.opened.clear()
        return ()


class PeerCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        self.clock = FakeClock()

    def store(self) -> peers.PeerStore:
        return peers.PeerStore(self.data_dir, clock=self.clock.time, monotonic=self.clock.monotonic)

    def fails(self, code: str, fn, *args, **kwargs):
        with self.assertRaises(VpnError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def issue(self, store, preset='single', **kwargs):
        shown = store.preview(preset, **kwargs)
        issued = store.create_invite(shown['confirm'])
        return shown, issued, issued.take()


class PresetsAndConfigsTests(PeerCase):
    def test_exact_preset_ports_and_validation(self):
        self.assertEqual(
            {(r.protocol, r.port) for r in peers.PRESETS['moonlight'].default_ports},
            {('tcp', 47984), ('tcp', 47989), ('tcp', 48010), ('udp', 47998), ('udp', 47999), ('udp', 48000)},
        )
        self.assertEqual(
            {(r.protocol, r.port) for r in peers.PRESETS['steam_link'].default_ports},
            {('tcp', 27036), ('udp', 27031), ('udp', 27036)},
        )
        self.assertEqual(peers.resolve_ports('minecraft_java'), (peers.PortRule('tcp', 25565),))
        self.assertEqual(peers.resolve_ports('minecraft_java', port=51234), (peers.PortRule('tcp', 51234),))
        self.assertEqual(peers.resolve_ports('minecraft_bedrock'), (peers.PortRule('udp', 19132),))
        self.assertEqual(peers.resolve_ports('desktop'), (peers.PortRule('tcp', 3389),))
        self.assertEqual(peers.resolve_ports('desktop', port=5900), (peers.PortRule('tcp', 5900),))
        self.assertEqual(peers.resolve_ports('files'), (peers.PortRule('tcp', 22),))
        self.assertEqual(peers.resolve_ports('files', port=445), (peers.PortRule('tcp', 445),))
        self.assertEqual(
            peers.resolve_ports('single', ports=[peers.PortRule('tcp', 3389), peers.PortRule('tcp', 22)]),
            (peers.PortRule('tcp', 3389), peers.PortRule('tcp', 22)),
        )
        self.assertEqual(peers.resolve_ports('single', port=8080, protocol='both'),
                         (peers.PortRule('tcp', 8080), peers.PortRule('udp', 8080)))
        self.assertEqual(peers.resolve_ports('home_exit'), ())

        self.fails('invalid_preset', peers.resolve_ports, 'unknown')
        self.fails('invalid_port', peers.resolve_ports, 'single')
        self.fails('invalid_port', peers.resolve_ports, 'single', port=0)
        self.fails('invalid_port', peers.resolve_ports, 'single', port=70000)
        self.fails('invalid_protocol', peers.resolve_ports, 'single', port=443, protocol='icmp')
        self.fails('invalid_ports', peers.resolve_ports, 'moonlight', port=1234)
        self.fails('invalid_ports', peers.resolve_ports, 'home_exit', port=80)
        self.fails('invalid_ports', peers.resolve_ports, 'single',
                   ports=[peers.PortRule('tcp', 1000 + i) for i in range(peers.MAX_PORTS_PER_PEER + 1)])

    def test_generated_wireguard_configs_pass_profile_audit(self):
        store = self.store()
        for preset, kwargs, expected_allowed in (
            ('single', {'port': 3389, 'endpoint': '198.51.100.5:51820'}, '10.66.0.1/32'),
            ('moonlight', {'endpoint': '[2001:db8::5]:51820'}, '10.66.0.1/32'),
            ('home_exit', {'endpoint': '198.51.100.9:51820'}, '0.0.0.0/0'),
        ):
            with self.subTest(preset=preset):
                _, _, ticket = self.issue(store, preset, **kwargs)
                claimed = store.claim(ticket)
                parsed = wg_profile.parse(claimed.client_wg)
                report = wg_profile.audit(claimed.client_wg)
                self.assertTrue(report['importable'], report)
                self.assertEqual(parsed.allowed_ips, (expected_allowed,))
                if preset == 'home_exit':
                    self.assertEqual(parsed.dns_servers, (peers.HOST_TUNNEL_IP,))
                else:
                    self.assertEqual(parsed.dns_servers, ())
        host_cfg = store.active_wg_config()
        self.assertEqual(host_cfg.count('[Peer]'), 3)

    def test_minecraft_lan_motd_formatting(self):
        self.assertEqual(
            peer_tunnel.format_minecraft_lan_motd('My [Cool] World\n!', 25565),
            b'[MOTD]My Cool World![/MOTD][AD]25565[/AD]',
        )
        self.fails('invalid_port', peer_tunnel.format_minecraft_lan_motd, 'World', 0)


class InviteSecurityAndNatTests(PeerCase):
    def test_one_time_invite_claim_replay_expiry_and_clock_rollback(self):
        store = self.store()
        shown = store.preview('minecraft_java', label='Friend PC', invite_ttl_seconds=120, ttl_seconds=600)
        self.assertEqual(shown['ports'], [{'protocol': 'tcp', 'port': 25565}])
        self.assertEqual(shown['closed_scope'], ['other_ports', 'home_network', 'internet'])

        # Preview confirmation token works only once.
        issued = store.create_invite(shown['confirm'])
        self.fails('confirmation_required', store.create_invite, shown['confirm'])

        ticket = issued.take()
        self.fails('invite_already_used', issued.take)

        # Tampered ticket fails.
        bad_ticket = ticket[:-1] + ('A' if ticket[-1] != 'A' else 'B')
        self.fails('invalid_invite', store.claim, bad_ticket)

        # Valid claim works once and returns Minecraft hint.
        claimed = store.claim(ticket)
        self.assertEqual(claimed.minecraft_lan_hint, '10.66.0.1:25565')
        self.fails('invite_already_used', store.claim, ticket)

        # Expired invite cannot be claimed even if wall clock moves backward.
        _, _, expiring_ticket = self.issue(store, 'single', port=9000, invite_ttl_seconds=60)
        self.clock.advance(61)
        self.clock.wall -= 120  # wall-clock rollback attack
        self.fails('invite_expired', store.claim, expiring_ticket)

        # Access expires and disappears from active host WireGuard config.
        self.clock.advance(700)
        self.assertEqual(store.active_wg_config().count('[Peer]'), 0)
        self.assertFalse(store.authorize_gate(claimed.peer_id, claimed.gate_token, 'tcp', 25565))

    def test_no_secrets_in_status_journal_repr_pickle_or_storage(self):
        store = self.store()
        _, issued, ticket = self.issue(store, 'single', port=8080, label='Laptop')
        claimed = store.claim(ticket)

        raw_file = store.path.read_text(encoding='utf-8')
        self.assertNotIn(ticket, raw_file)

        status_text = json.dumps(store.status())
        journal_text = json.dumps(store.journal())
        for secret in (ticket, claimed.gate_token):
            self.assertNotIn(secret, status_text)
            self.assertNotIn(secret, journal_text)
            self.assertNotIn(secret, repr(issued))
            self.assertNotIn(secret, repr(claimed))
            self.assertNotIn(secret, repr(store))
        self.assertNotIn('PrivateKey', status_text)
        self.assertNotIn('PresharedKey', status_text)

        with self.assertRaises(TypeError):
            pickle.dumps(store)
        with self.assertRaises(TypeError):
            pickle.dumps(claimed)

        # Secret-like labels are rejected.
        self.fails('invalid_label', store.preview, 'single', port=8080, label='my secret token')
        self.fails('invalid_label', store.preview, 'single', port=8080, label='a' * 30)

    def test_honest_nat_assessment(self):
        direct = peers.assess_nat(PUBLIC, mapped=True)
        self.assertEqual((direct.mode, direct.direct_possible, direct.needs_relay), ('direct', True, False))

        cgnat = peers.assess_nat('100.64.0.12', mapped=False)
        self.assertEqual((cgnat.mode, cgnat.reason, cgnat.recommendation), ('relay_needed', 'carrier_nat', 'own_server'))

        double_nat = peers.assess_nat('192.168.1.1', mapped=False)
        self.assertEqual((double_nat.mode, double_nat.reason, double_nat.recommendation), ('relay_needed', 'double_nat', 'own_server'))

        refused = peers.assess_nat(PUBLIC, mapped=False)
        self.assertEqual((refused.mode, refused.reason), ('relay_needed', 'router_refused'))

        relay = peers.assess_nat('100.64.0.12', relay_endpoint=PUBLIC_RELAY)
        self.assertEqual((relay.mode, relay.needs_relay, relay.relay_endpoint), ('own_relay', False, PUBLIC_RELAY))

        self.fails('invalid_relay', peers.assess_nat, relay_endpoint='127.0.0.1:51820')

    def test_max_peers_limit(self):
        store = self.store()
        for idx in range(peers.MAX_PEERS):
            self.issue(store, 'single', port=10000 + idx, label=f'P{idx}')
        shown = store.preview('single', port=20000)
        self.fails('too_many_peers', store.create_invite, shown['confirm'])

    def test_storage_backward_compatibility_and_corruption_errors(self):
        store_path = self.data_dir / 'vpn-peers' / 'peers.json'
        store_path.parent.mkdir(parents=True, exist_ok=True)
        store_path.write_text(json.dumps({'schema': 1}), encoding='utf-8')
        store = self.store()
        status = store.status()
        self.assertFalse(status['enabled'])
        self.assertEqual(status['counts']['active'], 0)

        store_path.write_text('{broken json', encoding='utf-8')
        self.fails('storage_failed', self.store)

        store_path.write_text(' ' * (peers.MAX_FILE_BYTES + 10), encoding='utf-8')
        self.fails('storage_failed', self.store)


class ProtectionPrecedenceTests(PeerCase):
    def test_protection_blocks_invite_and_stops_running_session(self):
        store = self.store()
        for flag in (
            {'kill_switch': True},
            {'always_hide': True},
            {'strict_network': True},
            {'shield': 'two'},
            {'chain': ['srv1']},
            {'use_tor': True},
        ):
            with self.subTest(flag=flag):
                shown = store.preview('single', port=8080, protection=flag)
                self.assertTrue(shown['protection_conflicts'])
                self.fails('blocked_by_protection', store.create_invite, shown['confirm'])

                fake_ports = FakePortMap()
                session = peer_tunnel.PeerSession(store, ports=fake_ports)
                self.fails('blocked_by_protection', session.start, protection=flag, open_router_ports=True)
                self.assertFalse(session.running)
                self.assertEqual(fake_ports.opened, [])

        fake_ports = FakePortMap()
        session = peer_tunnel.PeerSession(store, ports=fake_ports)
        state = session.start(open_router_ports=True)
        self.assertTrue(state['running'])
        self.assertEqual(len(fake_ports.opened), 1)

        stopped = session.enforce_protection({'kill_switch': True})
        self.assertTrue(stopped)
        self.assertFalse(session.running)
        self.assertTrue(session.stopped_by_protection)
        self.assertEqual(fake_ports.closed_calls, 1)


class LoopbackGateTests(PeerCase):
    def _start_tcp_echo(self):
        stop = threading.Event()
        accepted_closed = threading.Event()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(('127.0.0.1', 0))
        srv.listen(4)
        srv.settimeout(0.2)
        port = srv.getsockname()[1]

        def serve():
            while not stop.is_set():
                try:
                    conn, _ = srv.accept()
                except TimeoutError:
                    continue
                except OSError:
                    break
                conn.settimeout(5.0)
                try:
                    while not stop.is_set():
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        conn.sendall(chunk)
                except OSError:
                    pass
                finally:
                    conn.close()
                    accepted_closed.set()
            srv.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.addCleanup(lambda: (stop.set(), thread.join(3.0)))
        return port, accepted_closed

    def _start_udp_echo(self):
        stop = threading.Event()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(('127.0.0.1', 0))
        sock.settimeout(0.2)
        port = sock.getsockname()[1]

        def serve():
            while not stop.is_set():
                try:
                    data, addr = sock.recvfrom(4096)
                except TimeoutError:
                    continue
                except OSError:
                    break
                sock.sendto(b'echo:' + data, addr)
            sock.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.addCleanup(lambda: (stop.set(), thread.join(3.0)))
        return port

    def test_tcp_single_port_isolation_hostile_handshake_and_instant_revoke(self):
        allowed_port, server_saw_close = self._start_tcp_echo()
        forbidden_port, _ = self._start_tcp_echo()

        store = self.store()
        _, _, ticket = self.issue(store, 'minecraft_java', port=allowed_port, ttl_seconds=600)
        claimed = store.claim(ticket)

        session = peer_tunnel.PeerSession(store)
        state = session.start()
        self.addCleanup(session.stop)
        gate_port = state['tcp_port']

        # Disallowed port refused even with valid token.
        with socket.create_connection(('127.0.0.1', gate_port), timeout=5.0) as sock:
            sock.sendall(peer_tunnel._encode_header(b'T', forbidden_port, claimed.peer_id, claimed.gate_token))
            self.assertEqual(sock.recv(2), b'NO')

        # Wrong token refused.
        with socket.create_connection(('127.0.0.1', gate_port), timeout=5.0) as sock:
            sock.sendall(peer_tunnel._encode_header(b'T', allowed_port, claimed.peer_id, 'wrong_' + 'x' * 30))
            self.assertEqual(sock.recv(2), b'NO')

        # Hostile malformed handshakes do not crash the gate.
        for bad in (b'BAD1T\x00\x50\x01a\x01b', b'PWP1T\x00\x50\xff' + b'a' * 20, b'\x00\x01'):
            with socket.create_connection(('127.0.0.1', gate_port), timeout=5.0) as sock:
                sock.settimeout(5.0)
                sock.sendall(bad)
                sock.shutdown(socket.SHUT_WR)
                self.assertIn(sock.recv(16), (b'NO', b''))

        # Allowed port passes data through PeerClientBridge, then drops immediately on revoke.
        with peer_tunnel.PeerClientBridge(
            '127.0.0.1', gate_port, claimed.peer_id, claimed.gate_token, allowed_port, protocol='tcp'
        ) as bridge:
            with socket.create_connection(('127.0.0.1', bridge.local_port), timeout=5.0) as sock:
                sock.settimeout(5.0)
                sock.sendall(b'hello-minecraft')
                self.assertEqual(sock.recv(64), b'hello-minecraft')

                live = session.connected_peers()
                self.assertIn(claimed.peer_id, live)
                self.assertTrue(live[claimed.peer_id]['connected'])
                self.assertGreaterEqual(live[claimed.peer_id]['tcp'], 1)
                self.assertIsNotNone(live[claimed.peer_id]['last_seen'])

                self.assertTrue(session.revoke(claimed.peer_id))
                self.assertTrue(server_saw_close.wait(5.0))
                self.assertEqual(sock.recv(64), b'')
                self.assertNotIn(claimed.peer_id, session.connected_peers())

            # Reconnect after revoke is rejected.
            with socket.create_connection(('127.0.0.1', bridge.local_port), timeout=5.0) as sock:
                sock.settimeout(5.0)
                self.assertEqual(sock.recv(64), b'')

        # Stopping restores clean disabled state.
        session.stop()
        self.assertFalse(session.running)
        self.assertIsNone(session.state()['tcp_port'])

    def test_a_long_transfer_one_way_is_not_cut_for_silence_on_the_other_side(self):
        srv = socket.create_server(('127.0.0.1', 0))
        self.addCleanup(srv.close)
        port = srv.getsockname()[1]

        def serve():
            conn, _ = srv.accept()
            with conn, suppress(OSError):
                for _ in range(20):         # A file from the home computer: the visitor only listens.
                    conn.sendall(b'x')
                    time.sleep(0.1)

        threading.Thread(target=serve, daemon=True).start()
        store = self.store()
        claimed = store.claim(self.issue(store, 'minecraft_java', port=port, ttl_seconds=600)[2])
        session = peer_tunnel.PeerSession(store)
        gate = session.start()['tcp_port']
        self.addCleanup(session.stop)
        with mock.patch.object(peer_tunnel, '_TCP_IDLE', 1.0), peer_tunnel.PeerClientBridge(
                '127.0.0.1', gate, claimed.peer_id, claimed.gate_token, port, protocol='tcp') as bridge, \
                socket.create_connection(('127.0.0.1', bridge.local_port), timeout=10.0) as sock:
            seen = b''
            while chunk := sock.recv(64):
                seen += chunk
        self.assertEqual(seen, b'x' * 20)

    def test_a_connection_that_the_system_has_given_up_ends_at_once(self):
        async def given_up():
            reader = asyncio.StreamReader()
            reader.set_exception(TimeoutError(errno.ETIMEDOUT, 'x'))
            began = time.monotonic()
            with self.assertRaises(TimeoutError):
                await peer_tunnel.PortGate._pump(reader, None, [began])
            return time.monotonic() - began

        with mock.patch.object(peer_tunnel, '_TCP_IDLE', 3.0):
            self.assertLess(asyncio.run(given_up()), 2)

    def test_half_closed_stream_closes_at_idle_deadline_after_last_activity(self):
        async def run():
            idle = 0.25
            done_c2s = asyncio.Event()

            class DummyWriter:
                def write(self, _data):
                    pass

                async def drain(self):
                    pass

                def can_write_eof(self):
                    return True

                def write_eof(self):
                    pass

            c2s = asyncio.StreamReader()
            s2c = asyncio.StreamReader()
            moved = [time.monotonic()]
            began = moved[0]

            async def send_once():
                await asyncio.sleep(0.08)
                c2s.feed_data(b'a')
                c2s.feed_eof()
                done_c2s.set()

            with mock.patch.object(peer_tunnel, '_TCP_IDLE', idle):
                sender = asyncio.create_task(send_once())
                with self.assertRaises(TimeoutError):
                    await asyncio.gather(
                        peer_tunnel.PortGate._pump(c2s, DummyWriter(), moved),
                        peer_tunnel.PortGate._pump(s2c, DummyWriter(), moved),
                    )
                await sender
            return time.monotonic() - began

        # Last byte arrived at ~0.08s; stream must close near 0.33s, not ~0.50s.
        self.assertLess(asyncio.run(run()), 0.40)

    def test_udp_allowed_port_and_revoke(self):
        allowed_port = self._start_udp_echo()
        forbidden_port = self._start_udp_echo()

        store = self.store()
        _, _, ticket = self.issue(store, 'minecraft_bedrock', port=allowed_port, ttl_seconds=600)
        claimed = store.claim(ticket)

        session = peer_tunnel.PeerSession(store)
        state = session.start()
        self.addCleanup(session.stop)
        gate_udp = state['udp_port']

        with peer_tunnel.PeerClientBridge(
            '127.0.0.1', gate_udp, claimed.peer_id, claimed.gate_token, allowed_port, protocol='udp'
        ) as bridge:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.settimeout(3.0)
                client.sendto(b'ping', ('127.0.0.1', bridge.local_port))
                reply, _ = client.recvfrom(2048)
                self.assertEqual(reply, b'echo:ping')
                live_udp = session.connected_peers()
                self.assertIn(claimed.peer_id, live_udp)
                self.assertTrue(live_udp[claimed.peer_id]['connected'])
                self.assertGreaterEqual(live_udp[claimed.peer_id]['udp'], 1)
                self.assertIsNotNone(live_udp[claimed.peer_id]['last_seen'])

        # Disallowed UDP port is dropped silently.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw:
            raw.settimeout(0.3)
            raw.sendto(
                peer_tunnel._encode_header(b'U', forbidden_port, claimed.peer_id, claimed.gate_token) + b'nope',
                ('127.0.0.1', gate_udp),
            )
            with self.assertRaises(TimeoutError):
                raw.recvfrom(2048)

        # Revoke stops subsequent UDP forwarding.
        self.assertTrue(session.revoke(claimed.peer_id))
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw:
            raw.settimeout(0.3)
            raw.sendto(
                peer_tunnel._encode_header(b'U', allowed_port, claimed.peer_id, claimed.gate_token) + b'after',
                ('127.0.0.1', gate_udp),
            )
            with self.assertRaises(TimeoutError):
                raw.recvfrom(2048)

    def test_failed_tcp_dial_does_not_report_connected(self):
        # Find an unused loopback port by binding then closing.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(('127.0.0.1', 0))
            closed_port = probe.getsockname()[1]

        store = self.store()
        _, _, ticket = self.issue(store, 'single', port=closed_port, protocol='tcp', ttl_seconds=600)
        claimed = store.claim(ticket)

        session = peer_tunnel.PeerSession(store)
        state = session.start()
        self.addCleanup(session.stop)
        with socket.create_connection(('127.0.0.1', state['tcp_port']), timeout=5.0) as sock:
            sock.settimeout(5.0)
            sock.sendall(peer_tunnel._encode_header(b'T', closed_port, claimed.peer_id, claimed.gate_token))
            self.assertEqual(sock.recv(2), b'NO')
        self.assertNotIn(claimed.peer_id, session.connected_peers())

    def test_protection_conflicts_owner_only_expiry_and_reload(self):
        from unittest import mock

        self.assertIn('double_protection', peers.protection_conflicts({'shield': 'sealed'}))
        self.assertIn('tor', peers.protection_conflicts({'shield': 'tor'}))

        saved_flags = []
        orig_save = peers.portmap.save_private

        def spy_save(path, doc, *, owner_only=False):
            saved_flags.append(owner_only)
            return orig_save(path, doc, owner_only=owner_only)

        store = self.store()
        with mock.patch.object(peers.portmap, 'save_private', side_effect=spy_save):
            self.issue(store, 'desktop', ttl_seconds=60, invite_ttl_seconds=60)
        self.assertTrue(saved_flags and all(saved_flags), f'expected owner_only=True, got {saved_flags}')

        # Reload picks up an external CLI write.
        other = self.store()
        _, ext_inv, _ = self.issue(other, 'files', ttl_seconds=600, label='External')
        store.reload()
        self.assertIn(ext_inv.peer_id, {p['peer_id'] for p in store.status()['peers']})

        # Automatic expiry of both pending and active peers turns enabled back to False.
        self.clock.advance(901)
        self.assertEqual(store.sweep(), ())
        self.assertFalse(store.status()['enabled'])

        # Active peer expiry also resets enabled to False.
        _, act_inv, act_ticket = self.issue(store, 'desktop', ttl_seconds=60, invite_ttl_seconds=60)
        store.claim(act_ticket)
        self.assertTrue(store.status()['enabled'])
        self.clock.advance(61)
        self.assertEqual(store.sweep(), (act_inv.peer_id,))
        self.assertFalse(store.status()['enabled'])


class CliTests(PeerCase):
    def test_the_window_and_the_terminal_lose_nothing_of_each_other(self):
        """Both write one file at the same moment. Without a common lock a device that was removed would come back."""
        first = self.store()
        idents = [self.issue(first, port=3389)[1].peer_id for _ in range(12)]
        start, failures = threading.Barrier(2), []

        def remove(store, mine):
            start.wait()
            for ident in mine:
                try:
                    store.revoke(ident)
                except Exception as exc:
                    failures.append(exc)
        others = [threading.Thread(target=remove, args=(self.store(), idents[part::2])) for part in range(2)]
        for thread in others:
            thread.start()
        for thread in others:
            thread.join(30)
        self.assertEqual(failures, [])
        self.assertEqual({row['state'] for row in self.store().status()['peers']}, {'revoked'})

    def test_a_look_brings_nothing_back(self):
        """A term runs out while the window only looks. What it knows is older than what the terminal has written."""
        window = self.store()
        removed = self.issue(window, port=3389, ttl_seconds=86400)[1].peer_id
        token = window._peers[self.issue(window, port=22, ttl_seconds=3600)[1].peer_id]
        window.claim(self.issue(window, port=80, ttl_seconds=3600)[2])
        terminal = self.store()
        terminal.revoke(removed)
        later = self.issue(terminal, port=5900, ttl_seconds=86400, invite_ttl_seconds=86400)[1].peer_id
        self.clock.advance(3700)
        for look in (window.status, window.active_wg_config, lambda: window.authorize_gate(token.peer_id, token.gate_token, 'tcp', 22)):
            look()
            states = {row['peer_id']: row['state'] for row in self.store().status()['peers']}
            self.assertEqual((states[removed], states[later]), ('revoked', 'pending'))
        window.sweep()
        self.assertEqual({row['state'] for row in json.loads(window.path.read_text('utf-8'))['peers']}, {'revoked', 'expired', 'pending'})

    def _run_cli(self, *args, stdin_text=''):
        out, err = io.StringIO(), io.StringIO()
        old_stdin = os.sys.stdin
        try:
            os.sys.stdin = io.StringIO(stdin_text)
            with redirect_stdout(out), redirect_stderr(err):
                code = main_entry.main(['peers', '--data', str(self.data_dir), *args, '--json'])
        finally:
            os.sys.stdin = old_stdin
        return code, json.loads(out.getvalue() or '{}'), err.getvalue()

    def test_cli_full_lifecycle_and_errors(self):
        code, data, _ = self._run_cli('presets')
        self.assertEqual(code, 0)
        ids = {row['id'] for row in data['presets']}
        self.assertTrue({'single', 'desktop', 'files', 'moonlight', 'steam_link', 'minecraft_java', 'minecraft_bedrock', 'home_exit'} <= ids)

        code, desk, _ = self._run_cli('preview', '--preset', 'desktop', '--label', 'Work PC')
        self.assertEqual(code, 0)
        self.assertEqual(desk['ports'], [{'protocol': 'tcp', 'port': 3389}])

        code, files_prev, _ = self._run_cli('preview', '--preset', 'files', '--port', '445', '--label', 'Shared')
        self.assertEqual(code, 0)
        self.assertEqual(files_prev['ports'], [{'protocol': 'tcp', 'port': 445}])

        code, nat, _ = self._run_cli('nat-check', '--outside-address', '100.64.1.2')
        self.assertEqual(code, 0)
        self.assertEqual(nat['nat']['reason'], 'carrier_nat')

        code, preview, _ = self._run_cli('preview', '--preset', 'moonlight', '--label', 'Living Room')
        self.assertEqual(code, 0)

        code, invite, _ = self._run_cli('invite', '--confirm', preview['confirm'])
        self.assertEqual(code, 0)
        ticket = invite['ticket']
        peer_id = invite['peer_id']

        code, claimed, _ = self._run_cli('claim', '--ticket-stdin', stdin_text=ticket + '\n')
        self.assertEqual(code, 0, claimed)
        self.assertIn('[Interface]', claimed['client_wg'])

        code, replay, _ = self._run_cli('claim', '--ticket-stdin', stdin_text=ticket + '\n')
        self.assertEqual(code, 1)
        self.assertEqual(replay['code'], 'invite_already_used')
        self.assertNotIn(ticket, json.dumps(replay))

        code, status, _ = self._run_cli('status')
        self.assertEqual(code, 0)
        self.assertEqual(status['counts']['active'], 1)
        self.assertNotIn(ticket, json.dumps(status))

        code, host_wg, _ = self._run_cli('wg-host')
        self.assertEqual(code, 0)
        self.assertEqual(host_wg['config'].count('[Peer]'), 1)

        code, rev, _ = self._run_cli('revoke', '--peer', peer_id)
        self.assertEqual(code, 0)
        self.assertTrue(rev['revoked'])

        code, rev_all, _ = self._run_cli('revoke-all')
        self.assertEqual(code, 0)
        self.assertEqual(rev_all['revoked_count'], 0)

        with self.assertRaises(SystemExit) as caught:
            with redirect_stderr(io.StringIO()):
                main_entry.main(['peers', 'claim'])
        self.assertEqual(caught.exception.code, 2)


class LinkAndActivityTests(PeerCase):
    def test_client_link_parses_and_stays_out_of_public_output(self):
        from proxy_workbench.unblock.nodes import links as node_links

        store = self.store()
        _, _, ticket = self.issue(
            store,
            'minecraft_java',
            label='My World',
            port=51234,
            endpoint='198.51.100.5:51820',
        )
        claimed = store.claim(ticket)
        self.assertTrue(claimed.client_link.startswith('wireguard://'))
        self.assertNotIn(claimed.client_link, json.dumps(claimed.public()))
        self.assertNotIn('wireguard://', repr(claimed))

        parsed = node_links.parse_link(claimed.client_link)
        self.assertEqual(parsed.kind, 'wireguard')
        self.assertEqual(parsed.server, '198.51.100.5')
        self.assertEqual(parsed.port, 51820)
        self.assertIn(f'address={claimed.peer_tunnel_ip}/32', claimed.client_link)
        self.assertEqual(parsed.options['ip'], claimed.peer_tunnel_ip)
        self.assertEqual(parsed.options['allowed-ips'], ['10.66.0.1/32'])
        self.assertNotIn('0.0.0.0/0', parsed.options['allowed-ips'])
        self.assertEqual(parsed.options['persistent-keepalive'], 25)
        self.assertTrue(parsed.options['private-key'])
        self.assertTrue(parsed.options['public-key'])
        self.assertTrue(parsed.options['pre-shared-key'])

        # Full-tunnel link explicitly sets 0.0.0.0/0 and invalid keepalive is rejected.
        full_link = peers.render_client_link(
            parsed.options['private-key'],
            claimed.peer_tunnel_ip,
            parsed.options['public-key'],
            parsed.options['pre-shared-key'],
            '198.51.100.5:51820',
            full_tunnel=True,
            keepalive=15,
        )
        full_parsed = node_links.parse_link(full_link)
        self.assertEqual(full_parsed.options['allowed-ips'], ['0.0.0.0/0'])
        self.assertEqual(full_parsed.options['persistent-keepalive'], 15)
        with self.assertRaises(peers.VpnError) as bad_ka:
            peers.render_client_link(
                parsed.options['private-key'],
                claimed.peer_tunnel_ip,
                parsed.options['public-key'],
                parsed.options['pre-shared-key'],
                '198.51.100.5:51820',
                keepalive=70000,
            )
        self.assertEqual(bad_ka.exception.code, 'invalid_wg_config')

    def test_activity_tracks_tcp_and_udp_and_clears_on_revoke(self):
        import time

        # Start loopback TCP server (Java) and UDP echo server (Bedrock).
        tcp_server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        tcp_server.bind(('127.0.0.1', 0))
        tcp_server.listen(4)
        self.addCleanup(tcp_server.close)
        tcp_port = tcp_server.getsockname()[1]

        tcp_accepted = []
        stop_tcp = threading.Event()

        def accept_tcp():
            tcp_server.settimeout(0.2)
            while not stop_tcp.is_set():
                try:
                    conn, _ = tcp_server.accept()
                except TimeoutError:
                    continue
                except OSError:
                    break
                tcp_accepted.append(conn)
                try:
                    while not stop_tcp.is_set():
                        chunk = conn.recv(1024)
                        if not chunk:
                            break
                        conn.sendall(chunk)
                except OSError:
                    pass
                finally:
                    conn.close()

        threading.Thread(target=accept_tcp, daemon=True).start()
        self.addCleanup(stop_tcp.set)

        udp_server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_server.bind(('127.0.0.1', 0))
        self.addCleanup(udp_server.close)
        udp_port = udp_server.getsockname()[1]
        stop_udp = threading.Event()

        def echo_udp():
            udp_server.settimeout(0.2)
            while not stop_udp.is_set():
                try:
                    data, addr = udp_server.recvfrom(2048)
                except TimeoutError:
                    continue
                except OSError:
                    break
                udp_server.sendto(b'pong:' + data, addr)

        threading.Thread(target=echo_udp, daemon=True).start()
        self.addCleanup(stop_udp.set)

        store = self.store()
        _, _, java_ticket = self.issue(store, 'minecraft_java', port=tcp_port, endpoint='198.51.100.5:51820')
        java_claimed = store.claim(java_ticket)
        _, _, bedrock_ticket = self.issue(store, 'minecraft_bedrock', port=udp_port, endpoint='198.51.100.5:51820')
        bedrock_claimed = store.claim(bedrock_ticket)

        session = peer_tunnel.PeerSession(store)
        state = session.start()
        self.addCleanup(session.stop)
        gate_tcp, gate_udp = state['tcp_port'], state['udp_port']

        # Non-game port is refused.
        with peer_tunnel.PeerClientBridge('127.0.0.1', gate_tcp, java_claimed.peer_id,
                                          java_claimed.gate_token, udp_port, protocol='tcp') as bad_bridge:
            with socket.create_connection(('127.0.0.1', bad_bridge.local_port), timeout=2.0) as sock:
                sock.sendall(b'nope')
                self.assertEqual(sock.recv(16), b'')

        # Live Java TCP connection shows connected=True and clears immediately on revoke.
        with peer_tunnel.PeerClientBridge('127.0.0.1', gate_tcp, java_claimed.peer_id,
                                          java_claimed.gate_token, tcp_port, protocol='tcp') as java_bridge:
            with socket.create_connection(('127.0.0.1', java_bridge.local_port), timeout=2.0) as sock:
                sock.sendall(b'hello-mc')
                self.assertEqual(sock.recv(32), b'hello-mc')
                act = session.state()['peers'][java_claimed.peer_id]
                self.assertTrue(act['connected'])
                self.assertGreaterEqual(act['active_streams'], 1)
                self.assertGreaterEqual(act['connections'], 1)

                self.assertTrue(session.revoke(java_claimed.peer_id))
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    act_after = session.state()['peers'][java_claimed.peer_id]
                    if not act_after['connected']:
                        break
                    time.sleep(0.05)
                self.assertFalse(session.state()['peers'][java_claimed.peer_id]['connected'])
                self.assertEqual(session.state()['peers'][java_claimed.peer_id]['active_streams'], 0)

        # Live Bedrock UDP connection shows connected=True and clears immediately on revoke.
        with peer_tunnel.PeerClientBridge('127.0.0.1', gate_udp, bedrock_claimed.peer_id,
                                          bedrock_claimed.gate_token, udp_port, protocol='udp') as udp_bridge:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(2.0)
                sock.sendto(b'hi', ('127.0.0.1', udp_bridge.local_port))
                self.assertEqual(sock.recvfrom(1024)[0], b'pong:hi')
                act = session.state()['peers'][bedrock_claimed.peer_id]
                self.assertTrue(act['connected'])
                self.assertGreaterEqual(act['udp_sessions'], 1)
                self.assertGreaterEqual(act['connections'], 1)

                self.assertTrue(session.revoke(bedrock_claimed.peer_id))
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    if not session.state()['peers'][bedrock_claimed.peer_id]['connected']:
                        break
                    time.sleep(0.05)
                self.assertFalse(session.state()['peers'][bedrock_claimed.peer_id]['connected'])
                self.assertEqual(session.state()['peers'][bedrock_claimed.peer_id]['udp_sessions'], 0)


if __name__ == '__main__':
    unittest.main()
