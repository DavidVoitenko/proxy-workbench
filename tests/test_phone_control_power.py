"""Desktop and recipient HTTP paths with synthetic grants and loopback sockets only."""
import asyncio
from io import BytesIO
import socket
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from tests import test_invite_flow135 as invite, test_phone_country149 as country


class PhonePower(unittest.TestCase):
    start = invite.InvitationFlow.start
    grant = invite.InvitationFlow.grant
    post = invite.InvitationFlow.post
    claim = invite.InvitationFlow.claim
    activate = country.PhoneCountry.activate
    desktop = country.PhoneCountry.desktop
    phone = country.PhoneCountry.phone

    def setUp(self):
        invite.InvitationFlow.setUp(self)
        self.preview = self.server.app.vpn_preview
        self.key, self.url = self.activate(device_limit_mb=12, destination_policy={
            'schema': 1, 'rules': [{'match': 'shop.invalid', 'action': 'allow'}]})
        self.connect()

    def connect(self):
        response = self.owner.post('/api/personal/connect', json=dict(
            ids=[self.selection[0]['id']], confirm=True, hard_limit=True, device_id=self.key,
            save_traffic=True, media_domains=['video.invalid']))
        self.assertEqual(response.status_code, 200, response.json().get('code'))
        self.listener = self.desk.listener
        self.address = ('127.0.0.1', self.listener.port)

    def port_options(self):
        model = self.desktop()
        row = next(item for item in model['devices'] if item['id'] == self.key)
        return dict(id=self.key, confirm=True, binding=row['port_control']['binding'], revision=model['revision'])

    def open(self, action='allow-power'):
        issued = self.desktop(action, **self.port_options())
        ticket = urlsplit(issued['link']).fragment
        opened = self.phone('open', ticket=ticket)
        self.phone('open', 404, ticket=ticket)
        self.assertFalse(opened['can_revoke'])
        self.assertIsNone(opened['country'])
        return issued['permission'], opened

    def stop(self):
        permission, opened = self.open()
        self.assertEqual(opened['power']['state'], 'running')
        stopped = self.phone('stop', proof=opened['proof'], confirm=True)
        self.assertEqual(stopped['power']['state'], 'stopped')
        return permission, stopped['proof']

    def assert_off(self):
        self.assertFalse(self.listener.server.is_serving())
        sock, = self.listener.server.sockets
        self.assertEqual(sock.getsockname(), self.address)
        # macOS can silently drop SYNs on a bound, non-listening socket.
        with self.assertRaises((ConnectionRefusedError, TimeoutError)):
            socket.create_connection(self.address, timeout=.2)
        with socket.socket() as other, self.assertRaises(OSError):
            other.bind(self.address)

    def test_stop_disconnects_and_restart_preserves_socket_address_meter_and_restrictions(self):
        _, other = self.activate(device_limit_mb=12)
        gateway = self.listener.gateway
        usage = self.desk._listener_usage
        guard, policy, media = gateway._grant_guard, gateway.pool.route_policy, gateway._media_filter
        self.assertIsNotNone(policy)
        self.assertIsNotNone(media)
        budget = gateway.traffic_budget

        async def debit():
            transfer = budget.attach()
            try:
                self.assertEqual(transfer.write(BytesIO(), b'abc'), 3)
            finally:
                transfer.close()

        asyncio.run_coroutine_threadsafe(debit(), self.listener.loop).result(2)
        with socket.create_connection(self.address, timeout=2) as client:
            client.sendall(b'GET ')
            _, proof = self.stop()
            try:
                self.assertEqual(client.recv(1), b'')
            except ConnectionResetError:
                pass
        self.assert_off()
        self.assertEqual(self.remote.get(other).status_code, 200)
        self.assertEqual(self.remote.get(self.url).status_code, 200)
        status = self.phone('status', proof=proof)
        self.assertEqual(status['power'], dict(state='stopped', remaining=11_999_997, exhausted=False))
        self.phone('start', 404, proof=proof, confirm=True)
        self.assert_off()
        started = self.phone('start', proof=status['proof'], confirm=True)
        self.assertEqual(started['power'], dict(state='running', remaining=11_999_997, exhausted=False))
        self.assertIsNone(started['port_paused'])
        self.assertIs(self.desk._listener_usage, usage)
        self.assertIs(self.desk.listener.gateway, gateway)
        self.assertIs(gateway._grant_guard, guard)
        self.assertIs(gateway.pool.route_policy, policy)
        self.assertIs(gateway._media_filter, media)
        self.assertIs(gateway.traffic_budget, budget)
        self.assertIs(gateway._grant_server, self.listener.server)
        with socket.create_connection(self.address, timeout=2) as client:
            client.sendall(b'CONNECT denied.invalid:443 HTTP/1.1\r\nHost: denied.invalid:443\r\n\r\n')
            self.assertIn(b'403', client.recv(128))

    def test_distinct_roles_confirmation_replay_and_cross_device_denial(self):
        other, _ = self.activate(device_limit_mb=12)
        options = self.port_options()
        self.desktop('allow-power', 409, **dict(options, confirm=False))
        self.desktop('allow-power', 409, **dict(options, id=other))
        self.desktop('allow-power', 400, **options, can_revoke=True)
        permission, opened = self.open('allow-port')
        self.assertIsNone(opened['power'])
        self.phone('stop', 404, proof=opened['proof'], confirm=True)
        paused = self.phone('pause', proof=opened['proof'], confirm=True)
        self.assertTrue(paused['port_paused'])
        self.assertTrue(self.listener.server.is_serving())
        self.phone('start', 404, proof=paused['proof'], confirm=True)
        self.phone('resume', proof=paused['proof'], confirm=True)
        self.desktop('cancel', id=self.key, permission=permission, confirm=True)
        _, opened = self.open()
        proof = opened['proof']
        self.phone('stop', 404, proof=proof, confirm=False)
        self.phone('stop', 404, proof=proof, confirm=True, id=other)
        self.phone('stop', 404, proof=proof, confirm=True, port=self.listener.port)
        self.phone('pause', 404, proof=proof, confirm=True)
        self.phone('revoke', 404, proof=proof, confirm=True)
        self.assertTrue(self.listener.server.is_serving())
        self.phone('stop', proof=proof, confirm=True)
        self.phone('start', 404, proof=proof, confirm=True)
        self.assert_off()

    def test_withdrawal_owner_restart_and_replacement(self):
        permission, proof = self.stop()
        options = self.port_options()
        self.desktop('cancel', id=self.key, permission=permission, confirm=True)
        self.phone('start', 404, proof=proof, confirm=True)
        self.desktop('resume-port', 409, **options)
        self.desktop('allow-port', 409, **options)
        self.assert_off()
        self.desktop('start-port', **options)
        self.assertTrue(self.listener.server.is_serving())
        _, proof = self.stop()
        self.assertEqual(self.owner.post('/api/personal/disconnect', json={}).status_code, 200)
        self.connect()
        self.phone('start', 404, proof=proof, confirm=True)
        self.desktop('allow-power', 409, **options)
        self.assertTrue(self.listener.server.is_serving())

    def test_expired_permission_cannot_start(self):
        _, proof = self.stop()
        owner = self.preview.subscriptions
        with patch.object(owner, '_monotonic', return_value=owner._monotonic() + 301):
            self.phone('start', 404, proof=proof, confirm=True)
        self.assert_off()

    def test_budget_exhaustion_cannot_restart(self):
        _, proof = self.stop()
        budget = self.listener.gateway.traffic_budget
        with patch.object(type(budget), 'exhausted', property(lambda _: True)):
            status = self.phone('status', proof=proof)
            self.assertTrue(status['power']['exhausted'])
            self.phone('start', 404, proof=status['proof'], confirm=True)
            self.assert_off()

    def test_revocation_prevents_restart(self):
        _, proof = self.stop()
        self.activate(device_limit_mb=12)
        self.post('revoke', id=self.key, confirm=True)
        self.phone('start', 404, proof=proof, confirm=True)
        self.assertFalse(self.listener.server.is_serving())
