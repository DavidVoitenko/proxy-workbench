"""NetworkManager changes are synthetic. Both checked exits terminate on loopback."""
import socket
from unittest.mock import patch

from proxy_workbench.network import trust_routes as network_trust_routes
from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn import wake as vpn_wake
from tests.vpn.sharing.test_network_trust_port164 import PortFixture


WIRED = dict(medium='ethernet', name=None, anchors=['02:00:5e:10:02:ff'])
OFFLINE = dict(medium='none', name=None, anchors=[], online=False, captive='unknown')
ROUTE = b'synthetic-wired-route'


class MixedExits(PortFixture):
    def setUp(self):
        super().setUp()
        self.panel = self.server.app._network_trust
        self.action('save-exit', confirm=True, revision=self.trusted['revision'], port=self.desk.listener.port)
        self.post('personal/disconnect')
        self.link, self.route = WIRED, ROUTE
        view = self.action('observe-live', confirm=True)
        self.action('trust', confirm=True, revision=view['revision'], vpn='optional')
        self.wired = self.enterContext(socket.socket())
        self.wired.bind(('127.0.0.1', 0))
        self.wired.listen()
        self.wired.settimeout(3)
        text = f'http://wired:private-pass@private.invalid:{self.wired.getsockname()[1]}'
        ticket = self.post('personal/preview', text=text)['ticket']
        rows = self.post('personal/import', ticket=ticket, storage='session', provider='Wired')['items']
        self.other, = [row['id'] for row in rows if row['id'] not in self.ids]
        self.check([self.other])
        device = self.issue([self.other])
        self.store.set_policy(device, limit_bytes=4096, confirm=True)
        self.post('personal/connect', ids=[self.other], device_id=device, confirm=True)
        self.original = self.desk.listener
        self.port = self.original.port
        saved = self.action('save-exit', confirm=True, revision=self.action('status')['revision'], port=self.port)
        selection = dict(confirm=True, port=self.port, rules=[0, 1])
        restricted = self.action('limit-port', revision=saved['revision'], **selection)
        self.view = self.action('route-port', revision=restricted['revision'], exits=[1, 2], **selection)
        self.restriction = self.original.gateway.network_limit

    def poll(self, link, route=None):
        # Exercise the running observer without waiting ten seconds per change.
        with self.panel.lock:
            seq = self.panel.seen
            self.link, self.route = link, route
            self.panel.refresh.set()
        self.wait_for(lambda: self.panel.seen > seq)
        with self.panel.lock:
            self.assertEqual(self.desk.listener.port, self.port)

    def held(self, listener):
        port = self.action('status')['port']
        self.assertTrue(port['paused'])
        self.assertIs(self.desk.listener, listener)
        self.assertFalse(self.restriction.allowed())
        self.assertFalse(self.restriction.permits(resume=self.panel.observation))
        with socket.create_connection(('127.0.0.1', self.port), timeout=2) as client:
            self.assert_closed(client)

    def test_flapping_interfaces_cannot_move_a_meter_or_reopen_the_previous_exit(self):
        for link, route in [(OFFLINE, None), ({}, None), (WIRED, ROUTE), ({}, None),
                            (dict(name='unknown'), None), ({}, None), (dict(captive='yes'), None), ({}, None)]:
            self.poll(link, route)
            self.held(self.original)
        with patch.object(trusted_networks, 'current_network', side_effect=OSError):
            self.assertTrue(self.action('observe-live', confirm=True)['failed'])
        self.poll({})
        self.held(self.original)
        self.assertEqual(len(self.store.sessions(state='settled')), 1)
        self.poll({})
        self.wait_for(lambda: not self.restriction.paused)
        wifi = self.desk.listener
        self.assertEqual(wifi.access_id, self.ids[0])
        used = sum(self.transfer())
        self.wait_for(lambda: not wifi.gateway.tasks)
        for link, route in [(WIRED, ROUTE), (WIRED, b'other-route'), (WIRED, ROUTE)]:
            self.poll(link, route)
            self.held(wifi)
        self.poll(WIRED, ROUTE)
        self.wait_for(lambda: not self.restriction.paused)
        self.assertEqual(self.desk.listener.access_id, self.other)
        self.assertEqual(self.desk.listener.info()['device_budget']['remaining_bytes'], 4096 - used)
        self.assertLessEqual(self.action('status')['port']['remaining'], self.view['port']['remaining'])
        self.upstream = self.wired
        self.transfer()

    def test_interface_loss_during_target_verification_preserves_paused_meter(self):
        self.poll({})
        self.held(self.original)
        resolve = network_trust_routes.Exit.resolve

        def interrupted(target, desk, *, opening):
            item = resolve(target, desk, opening=opening)
            vpn_wake.interrupt(self.server.app, 'network', route_available=False)
            return item

        with patch.object(network_trust_routes.Exit, 'resolve', interrupted):
            self.poll({})
        self.held(self.original)
        self.assertFalse(self.action('status')['route_failed'])
        with self.panel.lock:
            seq = self.panel.seen
            vpn_wake.interrupt(self.server.app, 'network', route_available=True)
        self.wait_for(lambda: self.panel.seen > seq)
        self.held(self.original)
        self.poll({})
        self.wait_for(lambda: not self.restriction.paused)
        self.assertEqual(self.desk.listener.access_id, self.ids[0])
        self.transfer()
