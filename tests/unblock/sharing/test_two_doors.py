"""The computer at home and Minecraft with a friend are open at the same time and share one list of devices."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.unblock.service import undo
from proxy_workbench.unblock.service.service import Service
from proxy_workbench.vpn import peer_tunnel, peers


ROOT = Path(__file__).resolve().parents[3]


def _echo(case):
    server = socket.create_server(('127.0.0.1', 0))
    case.addCleanup(server.close)

    def serve():
        while True:
            try:
                line, _ = server.accept()
            except OSError:
                return
            with line:
                while data := line.recv(1024):
                    line.sendall(data)
    threading.Thread(target=serve, daemon=True).start()
    return server.getsockname()[1]


class TwoDoorsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.service = Service(self.data)
        self.addCleanup(self.service.close)

    def ok(self, action, **fields):
        reply = self.service.act({'action': action, **fields})
        self.assertTrue(reply.get('ok'), reply)
        return reply

    def home(self, port=3389, label='Laptop'):
        shown = self.ok('homepc.preview', scope=['custom'], port=port, ttl_seconds=3600, label=label)
        device = self.ok('homepc.enable', confirm=shown['confirm'])
        self.ok('homepc.claim', ticket=device['ticket'])
        return device['peer_id']

    def friend(self, port=25565):
        return self.ok('game.invite.create', preset='minecraft_java', port=port, agree=True)['peer_id']

    def saved(self):
        """What the next start of the program finds."""
        return {row['peer_id']: row['state'] for row in peers.PeerStore(self.data).status()['peers']}

    def token(self, ident):
        return next(row['gate_token'] for row in json.loads(
            (self.data / 'vpn-peers' / 'peers.json').read_text('utf-8'))['peers'] if row['peer_id'] == ident)

    def test_a_removed_laptop_does_not_come_back_with_the_next_friend(self):
        laptop, friend = self.home(), self.friend()
        token = self.token(laptop)
        self.ok('homepc.revoke', peer_id=laptop)
        gate = self.service.game._peer_session.state()['tcp_port']
        with socket.create_connection(('127.0.0.1', gate), 5) as line:
            line.sendall(peer_tunnel._encode_header(b'T', 3389, laptop, token))
            self.assertEqual(line.recv(2), b'NO')
            self.assertFalse(self.service.game._peer_session.store.authorize_gate(laptop, token, 'tcp', 3389))
        second = self.ok('game.invite.create', preset='minecraft_java', agree=True)
        self.assertEqual(second['host_wg'].count('[Peer]'), 2)          # The two friends and nobody else.
        self.assertEqual(self.saved(), {laptop: 'revoked', friend: 'active', second['peer_id']: 'active'})

    def test_a_new_laptop_is_not_lost_and_has_an_address_of_its_own(self):
        friend, laptop = self.friend(), self.home()
        other = self.friend(25566)
        rows = peers.PeerStore(self.data).status()['peers']
        self.assertEqual({row['peer_id'] for row in rows}, {friend, laptop, other})
        self.assertEqual(len({row['peer_ip'] for row in rows}), 3)

    def test_each_window_shows_and_closes_only_its_own_devices(self):
        laptop, friend = self.home(), self.friend()
        shown = self.ok('homepc.status')
        self.assertEqual([row['peer_id'] for row in shown['peers']], [laptop])
        self.assertEqual(shown['counts']['active'], 1)
        self.assertEqual(self.ok('homepc.stop')['revoked_count'], 1)
        self.assertEqual(self.saved(), {laptop: 'revoked', friend: 'active'})
        self.assertFalse(self.ok('homepc.status')['running'])
        self.assertFalse(self.ok('homepc.status')['enabled'])
        self.assertTrue(self.ok('state')['game']['invite']['running'])
        laptop = self.home()
        self.ok('game.invite.close')
        self.assertEqual(self.saved()[laptop], 'active')
        self.assertTrue(self.ok('homepc.status')['running'])

    def test_a_command_in_the_terminal_ends_the_open_line(self):
        port = _echo(self)
        friend = self.friend(port)
        gate = self.service.game._peer_session.state()['tcp_port']
        with socket.create_connection(('127.0.0.1', gate), 5) as line:
            line.settimeout(5)
            line.sendall(peer_tunnel._encode_header(b'T', port, friend, self.token(friend)))
            self.assertEqual(line.recv(2), b'OK')
            peers.PeerStore(self.data).revoke(friend)
            self.service.game.tick()
            self.assertEqual(line.recv(2), b'')
        self.assertEqual(self.saved(), {friend: 'revoked'})
        self.assertFalse(self.service.game._peer_session.running)

    def test_the_time_of_a_friend_ends_without_any_connection(self):
        """Nothing else runs, so only the invitation itself keeps the watch awake."""
        self.service.tick = .05
        port = _echo(self)
        friend = self.friend(port)
        gate = self.service.game._peer_session.state()['tcp_port']
        with socket.create_connection(('127.0.0.1', gate), 5) as line:
            line.settimeout(5)
            line.sendall(peer_tunnel._encode_header(b'T', port, friend, self.token(friend)))
            self.assertEqual(line.recv(2), b'OK')
            time.sleep(.3)
            store = self.service.game._peer_session.store
            with store._lock:
                store._peers[friend].expires_at = store._now()
            self.assertEqual(line.recv(2), b'')
        deadline = time.monotonic() + 5
        while self.service.game._peer_session.running and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertFalse(self.service.game._peer_session.running)

    def test_a_list_that_cannot_be_read_keeps_no_door_open(self):
        """The time of an open line goes on, and the buttons that close still work."""
        port = _echo(self)
        self.home()
        friend = self.friend(port)
        gate = self.service.game._peer_session.state()['tcp_port']
        with socket.create_connection(('127.0.0.1', gate), 5) as line:
            line.settimeout(3)
            line.sendall(peer_tunnel._encode_header(b'T', port, friend, self.token(friend)))
            self.assertEqual(line.recv(2), b'OK')
            (self.data / 'vpn-peers' / 'peers.json').write_text('{broken', 'utf-8')
            store = self.service.game._peer_session.store
            with store._lock:
                store._peers[friend].expires_at = store._now()
            self.service.game.tick()
            self.assertEqual(line.recv(2), b'')
        self.friend(port)
        (self.data / 'vpn-peers' / 'peers.json').write_text('{broken', 'utf-8')
        self.ok('game.invite.close')
        self.assertFalse(self.service.game._peer_session.running)
        (self.data / 'vpn-peers' / 'peers.json').write_text('{broken', 'utf-8')
        self.assertEqual(self.ok('homepc.stop')['revoked_count'], 1)
        self.assertNotIn('homepc', self.service.tools)

    def test_a_chain_for_one_time_closes_both_doors(self):
        self.home()
        self.friend()
        connection = self.service.connection
        with mock.patch.object(connection, 'session', object()), mock.patch.object(
                connection, 'settings', dict(connection.settings, chain=['a', 'b'])):
            self.service.tools['homepc'].refresh()
            with mock.patch.object(connection, 'look'):
                self.service.game.enforce_invite_protection()
            self.assertNotIn('homepc', self.service.tools)
            self.assertFalse(self.service.game._peer_session.running)

    def test_removing_everything_closes_both_doors(self):
        laptop, friend = self.home(), self.friend()
        self.assertEqual(undo._sharing_now(self.service)[0], 'on')
        for step in ('connection', 'sharing'):
            asyncio.run_coroutine_threadsafe(undo._DO[step](self.service), self.service.loop._ready()).result(30)
        self.assertEqual(undo._sharing_now(self.service), ('off', None))
        self.assertFalse(self.service.game._peer_session.running)
        self.assertEqual(self.saved(), {laptop: 'revoked', friend: 'revoked'})

    def test_both_windows_say_that_the_tunnel_itself_stays(self):
        """The program writes the profile and does not run it, so its buttons cannot stop WireGuard."""
        page = (ROOT / 'proxy_workbench' / 'ui' / 'index.html').read_text('utf-8')
        for start, end in (('id="ob-homepc"', 'id="ob-homepc-form"'), ('id="ob-game-invite-card"', 'id="ob-game-invite-create"')):
            part = page[page.index(start):]
            self.assertIn('data-i18n="workspace.unblock.homepc.tunnelStays"', part[:part.index(end)])


if __name__ == '__main__':
    unittest.main()
