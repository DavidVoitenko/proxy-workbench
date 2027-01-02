"""Tests for game mode, NAT/UDP detection, before/after ping comparison and Minecraft rule preset."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
import hashlib
from pathlib import Path
import re
from runpy import run_path
import shutil
import socket
import struct
import subprocess
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service import game as service_game
from proxy_workbench.unblock.service import rules as service_rules
from proxy_workbench.unblock.service import truth as service_truth
from proxy_workbench.unblock.ways import stun
from tests.unblock.service import test_unblock_service as base


ROOT = Path(__file__).resolve().parents[3]
UI = ROOT / 'proxy_workbench' / 'ui'
GAME_UI = ROOT / 'frontend' / 'app' / 'game-ui.js'


def _udp_node(name, port=443, host='192.0.2.1'):
    return Node.build(dict(type='hysteria2', server=host, port=port, password='sample'), name)


def _tcp_node(name, port=443, host='192.0.2.2'):
    return Node.build(dict(type='http', server=host, port=port), name)


def _web_node(name, port=443, host='192.0.2.1'):
    return Node.build(dict(type='trojan', server=host, port=port, password='sample'), name)


def _document(options):
    return profile.encode(profile.build([_web_node('One'), _web_node('Two', 80)], options, mixed_port=1234))


def _start_socks_stun_relay(testcase, handlers):
    """Loopback SOCKS5 UDP relay dispatching ATYP=3 domain names to STUN handlers."""
    server = socket.create_server(('127.0.0.1', 0))
    line = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    line.bind(('127.0.0.1', 0))
    testcase.addCleanup(server.close)
    testcase.addCleanup(line.close)
    seen = []

    def serve():
        while True:
            try:
                stream, _ = server.accept()
            except OSError:
                return
            with stream:
                try:
                    if not stream.recv(3):
                        continue
                    stream.sendall(b'\5\0')
                    if len(stream.recv(10)) < 4:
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
                        seen.append(name)
                        payload = packet[7 + size:]
                        try:
                            asked = stun.decode(payload)
                        except stun.StunError:
                            continue
                        handler = handlers.get(name)
                        if handler is None:
                            continue
                        reply = handler(asked)
                        if reply is not None:
                            line.sendto(packet[:7 + size] + reply, client)
                except OSError:
                    continue

    threading.Thread(target=serve, daemon=True).start()
    return server.getsockname()[1], seen


def _start_direct_stun(testcase, handler=None):
    """Loopback direct UDP STUN responder."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(('127.0.0.1', 0))
    testcase.addCleanup(sock.close)
    received = []

    def serve():
        while True:
            try:
                packet, client = sock.recvfrom(2048)
            except OSError:
                return
            received.append(client)
            try:
                asked = stun.decode(packet)
            except stun.StunError:
                continue
            reply = handler(asked) if handler is not None else stun.encode(
                stun.BINDING, stun.SUCCESS, transaction=asked.transaction)
            if reply is not None:
                try:
                    sock.sendto(reply, client)
                except OSError:
                    return

    threading.Thread(target=serve, daemon=True).start()
    return ('127.0.0.1', sock.getsockname()[1]), received


def _xor_reply(asked, ip='198.51.100.10', port=40000):
    return stun.encode(
        stun.BINDING,
        stun.SUCCESS,
        attributes=[(stun.ATTR_MAPPED_ADDRESS, (ip, port))],
        transaction=asked.transaction,
    )


def _plain_reply(asked, ip='198.51.100.10', port=40000):
    return stun.encode(
        stun.BINDING,
        stun.SUCCESS,
        attributes=[(service_game.ATTR_PLAIN_MAPPED_ADDRESS, stun.encode_plain_address(ip, port))],
        transaction=asked.transaction,
    )


class NatUnitTests(unittest.TestCase):
    def test_classify_nat_cases_without_leaking_addresses(self):
        blocked = service_game.classify_nat([])
        self.assertEqual(blocked, dict(udp=False, nat_type='blocked', suitable=False, servers_replied=0))

        unknown = service_game.classify_nat([('198.51.100.1', 40000)])
        self.assertEqual(unknown, dict(udp=True, nat_type='unknown', suitable=True, servers_replied=1))

        cone = service_game.classify_nat([('198.51.100.1', 40000), ('198.51.100.1', 40000)])
        self.assertEqual(cone, dict(udp=True, nat_type='cone', suitable=True, servers_replied=2))

        symmetric = service_game.classify_nat([('198.51.100.1', 40000), ('198.51.100.1', 40001)])
        self.assertEqual(symmetric, dict(udp=True, nat_type='symmetric', suitable=False, servers_replied=2))

        for row in (blocked, unknown, cone, symmetric):
            self.assertNotIn('198.51.100.1', str(row))

    def test_probe_nat_cone_symmetric_unknown_blocked_and_plain_fallback(self):
        echoes = (('s1.example', 3478), ('s2.example', 19302))

        port_cone, seen = _start_socks_stun_relay(self, {
            's1.example': lambda a: _xor_reply(a, '198.51.100.5', 45000),
            's2.example': lambda a: _plain_reply(a, '198.51.100.5', 45000),
        })
        cone = service_game.probe_nat(port_cone, echoes, timeout=2.0)
        self.assertEqual((cone['udp'], cone['nat_type'], cone['suitable'], cone['servers_replied']), (True, 'cone', True, 2))
        self.assertEqual(set(seen), {'s1.example', 's2.example'})
        self.assertNotIn('198.51.100.5', str(cone))

        port_sym, _ = _start_socks_stun_relay(self, {
            's1.example': lambda a: _xor_reply(a, '198.51.100.5', 45000),
            's2.example': lambda a: _xor_reply(a, '198.51.100.5', 45001),
        })
        sym = service_game.probe_nat(port_sym, echoes, timeout=2.0)
        self.assertEqual((sym['udp'], sym['nat_type'], sym['suitable']), (True, 'symmetric', False))

        port_one, _ = _start_socks_stun_relay(self, {
            's1.example': lambda a: _xor_reply(a, '198.51.100.5', 45000),
            's2.example': lambda a: None,
        })
        one = service_game.probe_nat(port_one, echoes, timeout=0.6)
        self.assertEqual((one['udp'], one['nat_type'], one['suitable'], one['servers_replied']), (True, 'unknown', True, 1))

        port_bad, _ = _start_socks_stun_relay(self, {
            's1.example': lambda a: b'not-stun-garbage',
            's2.example': lambda a: None,
        })
        blocked = service_game.probe_nat(port_bad, echoes, timeout=0.5)
        self.assertEqual((blocked['udp'], blocked['nat_type'], blocked['suitable'], blocked['servers_replied']), (False, 'blocked', False, 0))

    def test_probe_nat_timeout_clamped_and_closed_port(self):
        with socket.create_server(('127.0.0.1', 0)) as sock:
            closed = sock.getsockname()[1]
        self.assertIsNone(service_game.probe_nat(closed, (('s1.example', 3478),), timeout=99.0))


class PingComparisonTests(unittest.TestCase):
    def test_compare_ping_verdicts(self):
        good_base = dict(ok=True, delay_ms=60, spread_ms=5, loss_pct=0)
        self.assertEqual(service_game.compare_ping(good_base, dict(ok=True, delay_ms=45, spread_ms=5, loss_pct=0))[0], 'better')
        self.assertEqual(service_game.compare_ping(good_base, dict(ok=True, delay_ms=80, spread_ms=5, loss_pct=0))[0], 'worse')
        self.assertEqual(service_game.compare_ping(good_base, dict(ok=True, delay_ms=62, spread_ms=6, loss_pct=0))[0], 'same')
        self.assertEqual(service_game.compare_ping(good_base, dict(ok=True, delay_ms=60, spread_ms=5, loss_pct=10))[0], 'worse')
        self.assertEqual(service_game.compare_ping(good_base, dict(ok=False, delay_ms=None, spread_ms=None, loss_pct=100))[0], 'worse')
        self.assertEqual(service_game.compare_ping(dict(ok=True, delay_ms=60, spread_ms=5, loss_pct=10), dict(ok=True, delay_ms=60, spread_ms=5, loss_pct=0))[0], 'better')
        self.assertEqual(service_game.compare_ping(good_base, dict(ok=True, delay_ms=62, spread_ms=70, loss_pct=0))[0], 'worse')
        self.assertEqual(service_game.compare_ping(None, good_base)[0], 'unknown')
        self.assertEqual(service_game.compare_ping(good_base, None)[0], 'unknown')


class GameServiceTests(base.Case):
    def test_nat_job_filters_unsuitable_and_tcp_only_nodes(self):
        self.service.save_nodes([_udp_node('Good'), _udp_node('Sym', 444), _tcp_node('TcpOnly', 445)])
        base.Session.alive = {'Good', 'Sym', 'TcpOnly'}
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertEqual(self.ok('state')['game']['enabled'], False)

        # Non-UDP node reports blocked immediately without invoking network probe.
        self.ok('select', id=self.ident('TcpOnly'))
        until_id = self.ident('TcpOnly')
        base.until(lambda: (self.view().get('current') or {}).get('id') == until_id)
        with mock.patch.object(service_game, 'probe_nat') as probe:
            row = self.job('game.nat')
        probe.assert_not_called()
        self.assertEqual(row['result']['nat_type'], 'blocked')
        self.assertFalse(row['result']['suitable'])

        # Symmetric NAT node is recorded and excluded in game mode.
        self.ok('select', id=self.ident('Sym'))
        sym_id = self.ident('Sym')
        base.until(lambda: (self.view().get('current') or {}).get('id') == sym_id)
        sym_result = dict(udp=True, nat_type='symmetric', suitable=False, servers_replied=2, elapsed_ms=10, checked_at=1)
        with mock.patch.object(service_game, 'probe_nat', return_value=sym_result):
            self.assertEqual(self.job('game.nat')['result']['nat_type'], 'symmetric')

        self.ok('save_options', game_mode=True)
        allowed = [n.name for n in self.service.connection.candidates(self.service.options())]
        self.assertEqual(allowed, ['Good'])
        self.ok('start', system_proxy=False, game_mode=True)
        base.until(lambda: {n.name for n in self.sessions[-1].nodes} == {'Good'})
        self.phase('connected')
        self.assertEqual(self.act('select', id=self.ident('Sym'))['code'], 'invalid_selection')
        self.assertEqual(self.act('select', id=self.ident('TcpOnly'))['code'], 'invalid_selection')

        # Disabling game mode restores all nodes.
        self.ok('save_options', game_mode=False)
        allowed_all = sorted(n.name for n in self.service.connection.candidates(self.service.options()))
        self.assertEqual(allowed_all, ['Good', 'Sym', 'TcpOnly'])
        self.ok('start', system_proxy=False, game_mode=False)
        base.until(lambda: len(self.sessions[-1].nodes) == 3)
        self.assertEqual({n.name for n in self.sessions[-1].nodes}, {'Good', 'Sym', 'TcpOnly'})

    def test_nat_job_prepare_raises_no_calls_server_when_all_filtered(self):
        self.service.save_nodes([_tcp_node('TcpOnly')])
        self.ok('save_options', game_mode=True)
        self.assertEqual(self.act('start', system_proxy=False)['code'], 'no_calls_server')

    def test_game_server_job_picks_suitable_and_skips_symmetric(self):
        self.service.save_nodes([_udp_node('Start'), _udp_node('Sym', 444), _udp_node('Cone', 445)])
        base.Session.alive = {'Start', 'Sym', 'Cone'}
        self.ok('start', system_proxy=False)
        self.phase('connected')
        sym_id = self.ident('Sym')
        cone_id = self.ident('Cone')
        self.service.game.record_nat((sym_id, self.service.network()),
                                     dict(udp=True, nat_type='symmetric', suitable=False, servers_replied=2))
        cone_res = dict(udp=True, nat_type='cone', suitable=True, servers_replied=2, elapsed_ms=12, checked_at=1)
        with mock.patch.object(service_game, 'probe_nat', return_value=cone_res):
            row = self.job('game.server')
        self.assertEqual(row['state'], 'done')
        self.assertEqual(row['result']['id'], cone_id)
        self.assertEqual(row['result']['nat']['nat_type'], 'cone')

    def test_ping_consent_baseline_and_protection_rules(self):
        direct_addr, direct_seen = _start_direct_stun(self)
        port_relay, _ = _start_socks_stun_relay(self, {'op1.example': lambda a: stun.encode(
            stun.BINDING, stun.SUCCESS, transaction=a.transaction)})
        self.service.save_nodes([_udp_node('Game')])

        # Disconnected without consent fails without sending direct packets.
        self.assertEqual(self.job('game.ping', agree=False)['code'], 'consent_required')
        self.assertEqual(direct_seen, [])

        # Disconnected with consent saves baseline without storing IP.
        with mock.patch.object(service_game, 'NAT_SERVERS', (direct_addr,)):
            res = self.job('game.ping', agree=True)['result']
        self.assertEqual(res['before_source'], 'live')
        self.assertIsNone(res['after'])
        self.assertTrue(res['before']['ok'])
        self.assertNotIn('127.0.0.1', str(self.service.private.get(service_game.PING_KEY, {})))
        self.assertGreater(len(direct_seen), 0)

        # Connected without consent never sends direct packets, uses saved baseline honestly.
        direct_seen.clear()
        base.Session.alive = {'Game'}
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.sessions[-1].port = port_relay
        orig_probe_loss = service_game.service_loss.probe_loss
        fast_tunnel_loss = lambda port, *a, **kw: orig_probe_loss(
            port, echoes=(('op1.example', 3478),), probes=10, window=1.0, interval=0.015, tail=0.15)
        with mock.patch.object(service_game, 'NAT_SERVERS', (direct_addr,)), \
                mock.patch.object(service_game.service_loss, 'probe_loss', side_effect=fast_tunnel_loss):
            res = self.job('game.ping', agree=False)['result']
        self.assertEqual(direct_seen, [])
        self.assertEqual(res['before_source'], 'previous')
        self.assertTrue(res['after']['ok'])
        self.assertIn(res['verdict'], ('better', 'worse', 'same'))

        # With Always hide my address, direct consent is refused and zero direct packets leave.
        self.ok('save_options', hide_address=True)
        self.assertEqual(self.job('game.ping', agree=True)['code'], 'shows_address')
        self.assertEqual(direct_seen, [])

        # With whole-computer capture, direct probe is skipped with device note.
        self.ok('save_options', hide_address=False)
        with mock.patch.object(self.service.connection, 'captured', return_value=True), \
                mock.patch.object(service_game, 'NAT_SERVERS', (direct_addr,)), \
                mock.patch.object(service_game.service_loss, 'probe_loss', side_effect=fast_tunnel_loss):
            res = self.job('game.ping', agree=True)['result']
        self.assertEqual(direct_seen, [])
        self.assertEqual(res['direct_note'], 'device')
        self.assertEqual(res['before_source'], 'previous')

    def test_direct_game_check_stops_between_dns_and_the_first_packet(self):
        def resolve(*args):
            self.service.private.set(options={'kill_switch': True})
            return [(socket.AF_INET, socket.SOCK_DGRAM, 0, '', ('192.0.2.1', 3478))]

        network = mock.Mock(wraps=socket, AF_INET=socket.AF_INET, SOCK_DGRAM=socket.SOCK_DGRAM)
        network.getaddrinfo.side_effect = resolve
        network.socket = mock.MagicMock()
        with mock.patch.object(service_game, 'socket', network):
            reply = self.job('game.ping', agree=True)
        self.assertEqual(network.getaddrinfo.call_count, 1)
        network.socket.return_value.__enter__.return_value.sendto.assert_not_called()
        self.assertEqual(reply['code'], 'cancelled')
        with mock.patch.object(service_game, 'probe_direct_loss') as probe:
            self.assertEqual(self.job('game.ping', agree=True)['code'], 'shows_address')
            probe.assert_not_called()

    def test_game_mode_old_settings_defaults_and_identical_disabled_document(self):
        self.service.private.set(options={'tell_lost': False, 'unknown_before': True, 'game_mode': 'yes', 'minecraft_direct': 1})
        opts = self.ok('state')['options']
        self.assertFalse(opts['game_mode'])
        self.assertFalse(opts['minecraft_direct'])
        self.assertEqual(opts['minecraft_servers'], [])
        self.assertEqual(self.act('save_options', game_mode=1)['code'], 'invalid_request')
        self.assertEqual(self.act('save_options', minecraft_direct=True)['code'], 'invalid_request')

        self.ok('save_options', game_mode=True)
        self.assertTrue(self.ok('state')['options']['game_mode'])
        self.ok('save_options', game_mode=False)
        saved = self.service.private.get('options')
        self.assertTrue(saved['unknown_before'])
        self.assertFalse(saved['tell_lost'])

        restored = self.service.connection.options(self.service.options())
        self.assertEqual(_document(restored), _document(profile.Options()))
        self.assertEqual(
            hashlib.sha256(_document(restored)).hexdigest(),
            '54fde18173753f8d686d7b946e59bfa168af0d431c62cc3a92529483408e62d8',
        )

    def test_game_mode_cannot_run_without_server(self):
        self.assertEqual(self.act('start', without_server=True, game_mode=True, domains=['example.org'])['code'], 'invalid_mode')

    def test_game_mode_silent_server_holds_protection_and_answers(self):
        self.service.save_nodes([_udp_node('One'), _udp_node('Two', 444)])
        self.connect('One', 'Two', game_mode=True)
        base.until(self.service.connection.steady)
        session = self.sessions[-1]
        self.service.game.tick()
        self.assertTrue(self.ok('state')['game']['active'])
        self.assertFalse(self.service.game.holds)
        self.assertTrue(self.service.promise.back())

        # Server falls completely silent: protection stays closed and choice is exposed.
        base.Session.alive.clear()
        session.look()
        self.assertEqual(session.state()['state'], 'no_node')
        self.service.game.tick()
        self.assertTrue(self.service.game.holds)
        self.assertFalse(self.service.promise.back())
        silent = self.ok('state')['game']['silent']
        self.assertIsNotNone(silent)
        self.assertEqual(silent['name'], 'One')
        self.assertFalse(silent['waiting'])

        # Wait keeps protection closed.
        res = self.ok('game.answer', choice='wait')
        self.assertTrue(res['holds'])
        self.assertTrue(self.ok('state')['game']['silent']['waiting'])
        self.assertFalse(self.service.promise.back())

        # Server answers again: hold clears automatically.
        base.Session.alive.add('One')
        session.look()
        self.service.game.tick()
        self.assertFalse(self.service.game.holds)
        self.assertIsNone(self.ok('state')['game']['silent'])

        # Silent again, then user chooses switch -> hold released and lock cleared.
        base.Session.alive.clear()
        session.look()
        self.service.game.tick()
        self.assertTrue(self.service.game.holds)
        release = mock.Mock()
        session.release_game_lock = release
        self.assertEqual(self.ok('game.answer', choice='switch')['holds'], False)
        release.assert_called_once()
        self.assertFalse(self.service.game.holds)
        self.assertIsNone(self.ok('state')['game']['silent'])
        self.assertEqual(self.act('game.answer', choice='bad')['code'], 'invalid_request')

        # Stop clears state cleanly.
        self.ok('stop')
        self.assertFalse(self.service.game.holds)
        self.assertIsNone(self.ok('state')['game']['silent'])

    def test_minecraft_preset_consent_protection_and_rollback(self):
        self.assertEqual(self.act('game.minecraft', enabled=True, agree=False)['code'], 'consent_required')
        self.assertFalse(self.service.options()['minecraft_direct'])
        self.assertEqual(self.act('game.minecraft', enabled=True, agree=True, servers=['not a domain'])['code'], 'invalid_domain')
        self.assertEqual(
            self.act('game.minecraft', enabled=True, agree=True, servers=[f's{i}.example.org' for i in range(21)])['code'],
            'too_many_domains',
        )

        # User's own lists stay untouched.
        self.service.private.set(options={'direct_apps': ['/opt/custom-app'], 'direct_domains': ['keep.example.org']})
        with mock.patch.object(service_rules, 'told_apart', return_value=True):
            mc = self.ok('game.minecraft', enabled=True, agree=True, servers=['mc.example.org'])
            self.assertTrue(mc['enabled'])
            self.assertTrue(mc['active'])
            self.assertIsNone(mc['waits'])
            given = service_rules.given(self.service)
            self.assertIn('/opt/custom-app', given['direct_apps'])
            for name in service_game.minecraft_apps():
                self.assertIn(name, given['direct_apps'])
            self.assertEqual(given['mode'], 'except')
            self.assertIn('keep.example.org', given['direct_domains'])
            self.assertIn('mc.example.org', given['direct_domains'])

            # Protection always wins: Always hide my address, shield != one, chain, apps_mode='only'.
            for override, expected in (
                (dict(hide_address=True), 'hide'),
                (dict(shield='two'), 'shield'),
                (dict(chain=['a' * 64, 'b' * 64]), 'chain'),
                (dict(apps_mode='only'), 'only'),
            ):
                opts = self.service.options(override)
                self.assertEqual(service_game.minecraft_waits(opts, opts['minecraft_servers']), expected)
                self.assertEqual(service_game.minecraft_rules(self.service, opts), {})

            # Turning off restores exact user lists and emits no Minecraft bypass rules. What stands in the field never stops it.
            for wrong in ([f's{i}.example.org' for i in range(21)], ['not a domain']):
                self.ok('game.minecraft', enabled=True, agree=True, servers=['mc.example.org'])
                mc_off = self.ok('game.minecraft', enabled=False, servers=wrong)
                self.assertFalse(mc_off['enabled'])
                self.assertEqual(mc_off['servers'], ['mc.example.org'])
            after = service_rules.given(self.service)
            self.assertEqual(after.get('direct_apps'), ('/opt/custom-app',))
            self.assertNotIn('direct_domains', after)
            self.assertNotIn('mode', after)

    def test_minecraft_invite_defaults_inert_and_validates_protection(self):
        import json as _json
        peers_file = self.service.data / 'vpn-peers' / 'peers.json'
        state = self.ok('state')
        invite_view = state['game']['invite']
        self.assertFalse(invite_view['running'])
        self.assertEqual(invite_view['peers'], [])
        self.assertEqual(invite_view['connected_count'], 0)
        self.assertFalse(peers_file.exists())

        # Requires explicit consent and allows only Minecraft presets.
        self.assertEqual(self.act('game.invite.create', preset='minecraft_java', agree=False)['code'], 'consent_required')
        self.assertEqual(self.act('game.invite.create', preset='home_exit', agree=True)['code'], 'invalid_preset')
        self.assertEqual(self.act('game.invite.create', preset='minecraft_java', port=0, agree=True)['code'], 'invalid_port')
        self.assertFalse(peers_file.exists())

        # Active protection modes always block invitations.
        for protection in (
            dict(kill_switch=True),
            dict(hide_address=True),
            dict(strict_network=True),
            dict(shield='two'),
            dict(shield='sealed'),
            dict(use_tor=True),
        ):
            with self.subTest(protection=protection):
                self.service.private.set(options=protection)
                self.assertTrue(self.ok('state')['game']['invite']['blocked_by_protection'])
                self.assertEqual(
                    self.act('game.invite.create', preset='minecraft_java', agree=True)['code'],
                    'blocked_by_protection',
                )
        self.service.private.set(options={})

        # Active one-shot connection settings and running Tor tool also block invitations.
        orig_conn = self.service.connection
        orig_session, orig_settings = orig_conn.session, orig_conn.settings
        try:
            orig_conn.session = object()
            orig_conn.settings = dict(hide_address=True)
            self.assertEqual(
                self.act('game.invite.create', preset='minecraft_java', agree=True)['code'],
                'blocked_by_protection',
            )
            orig_conn.settings = dict(chain=['a', 'b'])
            self.assertEqual(
                self.act('game.invite.create', preset='minecraft_java', agree=True)['code'],
                'blocked_by_protection',
            )
        finally:
            orig_conn.session, orig_conn.settings = orig_session, orig_settings
        self.service.tools['tor'] = object()
        try:
            self.assertEqual(
                self.act('game.invite.create', preset='minecraft_java', agree=True)['code'],
                'blocked_by_protection',
            )
        finally:
            self.service.tools.pop('tor', None)
        self.assertFalse(peers_file.exists())

        # If starting the session fails after claiming, the invite is rolled back cleanly.
        with mock.patch.object(self.service.game, '_ensure_peer_session', side_effect=UnblockError('blocked_by_protection')):
            self.assertEqual(
                self.act('game.invite.create', preset='minecraft_java', port=51234, endpoint='198.51.100.8:51820', agree=True)['code'],
                'blocked_by_protection',
            )
        self.assertEqual(self.ok('state')['game']['invite']['peers'], [])

        # Verify no secrets leak in state() after creating a real invite.
        reply = self.ok('game.invite.create', preset='minecraft_java', port=51234, endpoint='198.51.100.8:51820', agree=True)
        self.addCleanup(lambda: self.act('game.invite.close'))
        self.assertTrue(peers_file.exists())
        self.assertNotIn('gate_token', reply)
        self.assertEqual(reply['game_address'], '10.66.0.1:51234')
        self.assertEqual(reply['ports'], [{'protocol': 'tcp', 'port': 51234}])
        self.assertIn('<svg', reply['qr_svg'])
        self.assertIn('AllowedIPs = 10.66.0.1/32', reply['client_wg'])
        self.assertNotIn('0.0.0.0/0', reply['client_wg'])

        from proxy_workbench.unblock.nodes import links as node_links
        from proxy_workbench.vpn.wireguard import profile as wg_profile
        wg_profile.parse(reply['client_wg'])
        parsed = node_links.parse_link(reply['link'])
        self.assertEqual(parsed.kind, 'wireguard')
        self.assertEqual(parsed.server, '198.51.100.8')
        self.assertEqual(parsed.port, 51820)
        self.assertEqual(parsed.options['allowed-ips'], ['10.66.0.1/32'])
        self.assertNotIn('0.0.0.0/0', parsed.options['allowed-ips'])
        self.assertEqual(parsed.options['persistent-keepalive'], 25)

        dumped_state = _json.dumps(self.ok('state'))
        self.assertNotIn('wireguard://', dumped_state)
        self.assertNotIn('PrivateKey', dumped_state)
        self.assertNotIn(reply['link'], dumped_state)
        self.assertNotIn(parsed.options['private-key'], dumped_state)
        self.assertNotIn(parsed.options['pre-shared-key'], dumped_state)

    def test_minecraft_invite_live_connection_protection_stop_and_close(self):
        import time as _time
        from proxy_workbench.vpn import peer_tunnel, peers as vpn_peers

        # Add an unrelated CLI peer first to ensure game.invite.close never touches it.
        cli_store = vpn_peers.PeerStore(self.service.data)
        preview = cli_store.preview('single', label='CLI Desk', port=3389, endpoint='198.51.100.9:51820')
        cli_issued = cli_store.create_invite(preview['confirm'])
        cli_claimed = cli_store.claim(cli_issued.take())

        # Start loopback fake Minecraft TCP server.
        game_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        game_srv.bind(('127.0.0.1', 0))
        game_srv.listen(4)
        self.addCleanup(game_srv.close)
        game_port = game_srv.getsockname()[1]
        stop_srv = threading.Event()

        def serve():
            game_srv.settimeout(0.2)
            while not stop_srv.is_set():
                try:
                    conn, _ = game_srv.accept()
                except TimeoutError:
                    continue
                except OSError:
                    break
                try:
                    while not stop_srv.is_set():
                        data = conn.recv(1024)
                        if not data:
                            break
                        conn.sendall(data)
                except OSError:
                    pass
                finally:
                    conn.close()

        threading.Thread(target=serve, daemon=True).start()
        self.addCleanup(stop_srv.set)

        created = self.ok('game.invite.create', preset='minecraft_java', port=game_port,
                          endpoint='198.51.100.8:51820', agree=True)
        peer_id = created['peer_id']
        inv = created['invite']
        self.assertTrue(inv['running'])
        gate_tcp = inv['gate_tcp_port']

        # Read gate token from store solely for the loopback PeerClientBridge fixture.
        store = self.service.game._get_peer_store(create=False)
        token = store._peers[peer_id].gate_token

        with peer_tunnel.PeerClientBridge('127.0.0.1', gate_tcp, peer_id, token, game_port, protocol='tcp') as bridge:
            with socket.create_connection(('127.0.0.1', bridge.local_port), timeout=2.0) as sock:
                sock.sendall(b'mc-ping')
                self.assertEqual(sock.recv(32), b'mc-ping')
                live = self.ok('state')['game']['invite']
                self.assertEqual(live['connected_count'], 1)
                self.assertTrue(live['peers'][0]['connected'])
                self.assertEqual(live['peers'][0]['game_address'], f'10.66.0.1:{game_port}')

                # Enabling protection stops the running session immediately.
                self.ok('save_options', hide_address=True)
                stopped = self.ok('state')['game']['invite']
                self.assertFalse(stopped['running'])
                self.assertTrue(stopped['stopped_by_protection'])

        # Clear protection, verify close stops the gate while CLI peer stays active,
        # and no host private key is returned by revoke/close.
        self.service.private.set(options={})
        restarted = self.ok('game.invite.create', preset='minecraft_java', port=game_port,
                            endpoint='198.51.100.8:51820', agree=True)
        self.assertTrue(restarted['invite']['running'])
        self.assertEqual(self.act('game.invite.revoke', peer_id=cli_claimed.peer_id)['code'], 'peer_not_found')
        revoked_one = self.ok('game.invite.revoke', peer_id=peer_id)
        self.assertTrue(revoked_one['revoked'])
        self.assertNotIn('host_wg', revoked_one)
        self.assertNotIn('PrivateKey', str(revoked_one))
        self.assertTrue(revoked_one['invite']['running'])

        closed = self.ok('game.invite.close')
        self.assertEqual(closed['revoked'], 1)
        self.assertNotIn('host_wg', closed)
        self.assertNotIn('PrivateKey', str(closed))
        self.assertFalse(closed['invite']['running'])
        self.assertFalse(closed['invite']['stopped_by_protection'])
        self.assertEqual(closed['invite']['peers'], [])

        # tick() sweeps expired active peers and stops an idle session.
        expiring = self.ok('game.invite.create', preset='minecraft_java', port=game_port,
                           endpoint='198.51.100.8:51820', agree=True)
        self.assertTrue(expiring['invite']['running'])
        with self.service.game._peer_lock:
            self.service.game._peer_store._peers[expiring['peer_id']].expires_at = 0.0
        self.service.game.tick()
        after_tick = self.ok('state')['game']['invite']
        self.assertFalse(after_tick['running'])
        self.assertEqual(after_tick['peers'], [])

        # Unrelated CLI peer remains active.
        reloaded = vpn_peers.PeerStore(self.service.data)
        cli_row = next(r for r in reloaded.status()['peers'] if r['peer_id'] == cli_claimed.peer_id)
        self.assertEqual(cli_row['state'], 'active')
        _time.sleep(0.01)


class RuntimeGameLockTests(unittest.TestCase):
    def _make_session(self, game_mode=True):
        session = runtime.Session(None)
        one = _udp_node('One')
        two = _udp_node('Two', 444)
        session._options = profile.Options(strategy='auto', game_mode=game_mode)
        session._loaded = session._options
        session._live = (one, two)
        session._named = {'One': one, 'Two': two}
        session._groups = {
            profile.OPEN: SimpleNamespace(members=(profile.AUTO, 'One', 'Two', runtime.REJECT)),
            profile.AUTO: SimpleNamespace(members=('One', 'Two')),
        }
        session._state = 'on'
        session._current = 'One'
        session._game_locked = one.key
        controller = mock.Mock()
        controller.current.return_value = 'One'
        controller.proxy.return_value = {'now': 'One'}
        session._core = SimpleNamespace(controller=controller, alive=lambda: True)
        return session, one, two, controller

    def test_game_mode_locks_server_and_refuses_auto_switch(self):
        session, one, two, controller = self._make_session(game_mode=True)
        self.assertFalse(session._may_auto('One'))
        # Faster second server must not replace locked server during _choose.
        rows = [
            runtime.Result(two, delay=5),
            runtime.Result(one, delay=120),
        ]
        session._choose(rows, session._epoch, complete=True)
        controller.select.assert_called_with(profile.OPEN, 'One')

        # If locked server disappears completely, _lost selects REJECT instead of switching to Two.
        controller.select.reset_mock()
        session._choose([runtime.Result(two, delay=5)], session._epoch, complete=True)
        controller.select.assert_called_with(profile.OPEN, runtime.REJECT)
        self.assertEqual(session._state, 'no_node')

        # Releasing the lock allows switching to Two.
        controller.select.reset_mock()
        session._state = 'on'
        session.release_game_lock()
        self.assertIsNone(session._game_locked)
        session._choose([runtime.Result(two, delay=5)], session._epoch, complete=True)
        controller.select.assert_called_with(profile.OPEN, 'Two')


class GameUiAndDocsContractTests(unittest.TestCase):
    def catalogs(self):
        tool = ROOT / 'packaging' / 'locale_coverage.py'
        return {code: values for code, (values, _) in run_path(str(tool))['catalogs'](UI).items()}

    def test_game_ui_no_html_sinks_and_valid_syntax(self):
        if shutil.which('node'):
            subprocess.run(['node', '--check', str(UI / 'app.js')], check=True, capture_output=True, timeout=60)
        source = GAME_UI.read_text(encoding='utf-8')
        for sink in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write'):
            self.assertNotIn(sink, source)

    def test_game_panel_uses_the_same_state_as_network_controls(self):
        script = (UI / 'unblock.js').read_text(encoding='utf-8')
        self.assertIn('gameUi?.applyState(view)', script)
        self.assertEqual(script.count('setupGameUi(refresh)'), 1)
        if shutil.which('node'):
            setup = '''
const currentTab = 'unblock', document = {addEventListener() {}}, window = document;
const mode = {addEventListener() {}}, section = {};
const $ = id => ({'page-unblock': {}, 'ob-game': section, 'ob-game-mode': mode})[id];
'''
            run = '''
const panel = setupGameUi(() => {});
panel.applyState({game: {enabled: true}});
if (section.hidden || !mode.checked) throw Error('missing game setting');
panel.applyState({game: {enabled: false}});
if (mode.checked) throw Error('stale game setting');
'''
            subprocess.run(['node'], input=setup + GAME_UI.read_text(encoding='utf-8') + run,
                           check=True, text=True, timeout=30)

    def test_unique_dom_ids(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        ids = Counter(re.findall(r'\sid="([^"]+)"', html))
        self.assertEqual([name for name, count in ids.items() if count > 1], [])
        self.assertNotIn('id="ob-game-invite-link"', html)
        self.assertIn('id="ob-game-invite-open-guard"', html)
        self.assertIn('id="ob-game-invite-secret"', html)

    def test_game_ui_keys_parity_placeholders_and_no_em_dash(self):
        cats = self.catalogs()
        en = {k: v for k, v in cats['en'].items() if k.startswith('workspace.gameUi.')}
        ru = {k: v for k, v in cats['ru'].items() if k.startswith('workspace.gameUi.')}
        self.assertGreaterEqual(len(en), 50)
        self.assertEqual(set(en), set(ru))
        placeholders = lambda text: set(re.findall(r'\{(\w+)\}', text))
        for key in en:
            with self.subTest(key=key):
                self.assertTrue(en[key].strip())
                self.assertTrue(ru[key].strip())
                self.assertEqual(placeholders(en[key]), placeholders(ru[key]))
                self.assertNotIn('\u2014', en[key])
                self.assertNotIn('\u2014', ru[key])

    def test_docs_frontmatter_links_and_style(self):
        en_doc = (ROOT / 'docs' / 'vpn' / 'game-mode.md').read_text(encoding='utf-8')
        ru_doc = (ROOT / 'docs' / 'vpn' / 'game-mode.ru.md').read_text(encoding='utf-8')
        for text, other in ((en_doc, 'game-mode.ru.md'), (ru_doc, 'game-mode.md')):
            self.assertIn('layout: guide', text)
            self.assertIn('entrance: open', text)
            self.assertIn('order: 13.8', text)
            self.assertIn(other, text)
            self.assertNotIn('\u2014', text)
        self.assertIn('Telegram', en_doc)
        self.assertIn('Telegram', ru_doc)
        self.assertIn('GitHub', en_doc)
        self.assertIn('GitHub', ru_doc)


if __name__ == '__main__':
    unittest.main()
