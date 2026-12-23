"""Desktop, its automatic watcher and real private CONNECT ports. No host Wi-Fi or public DNS."""
from http.server import ThreadingHTTPServer
import socket
import ssl
import threading
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.desktop.updates import version_notice
from tests.project import test_trust_selection169 as selection
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _ConnectHandler, _leaf_cert
from tests.desktop.test_trust_resume185 import DesktopSignals


class NetworkReturn(DesktopSignals):
    trust = selection.PortSelection.trust
    choose = selection.PortSelection.choose

    def setUp(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.relays = []
        super().setUp()

    def policy(self, _):
        # Allow several complete certificate handshakes, even with TLS 1.3 tickets.
        super().policy(65536)

    def check(self, ids):
        # Use the same non-forwarding TLS endpoints for Desktop's checks and the application.
        if not self.relays:
            self.root = issue('Synthetic network test')
            self.trust_tls = ssl.create_default_context(cadata=pem(self.root).decode())
            self.enterContext(patch.object(proxytool, 'TLS', self.trust_tls))
        name = f'exit{len(self.relays) + 1}.example.test'
        leaf = _leaf_cert(self.root, name)
        cert, key = self.home / (name + '.pem'), self.home / (name + '.key')
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        relay = self.enterContext(ThreadingHTTPServer(self.upstream.getsockname(), _ConnectHandler,
                                                      bind_and_activate=False))
        relay.socket.close()
        relay.socket = self.upstream
        relay.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        relay.tls.load_cert_chain(cert, key)
        relay.requests, relay.tunnels, relay.lock = [], [], threading.Lock()
        relay.answers = [(200, name.encode())] * 8
        self.relays.append(relay)
        worker = threading.Thread(target=relay.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(relay.shutdown)
        self.post('personal/check', ids=ids, target=f'https://{name}/ready')
        self.desk.worker.join(5)
        items = self.post('personal/list')['items']
        self.assertEqual([item['status'] for item in items if item['id'] in ids], ['passed'])
        self.assertEqual([path for path, _ in relay.requests], ['/ready'])

    def configure(self):
        def remember(view):
            return self.action('save-exit', confirm=True, revision=view['revision'], port=view['port']['number'])

        remember(self.trusted)
        self.post('personal/disconnect')
        self.trust(selection.OTHER)  # Home, where the application must stay disconnected.
        self.trust(selection.OFFICE)
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        text = f'http://other:private-pass@private.invalid:{self.upstream.getsockname()[1]}'
        ticket = self.post('personal/preview', text=text)['ticket']
        rows = self.post('personal/import', ticket=ticket, storage='session', provider='Other')['items']
        second, = [item['id'] for item in rows if item['id'] not in self.ids]
        self.check([second])
        device = self.issue([second])
        self.store.set_policy(device, limit_bytes=32768, confirm=True)
        self.post('personal/connect', ids=[second], device_id=device, confirm=True)
        saved = remember(self.action('status'))
        self.port = saved['port']['number']
        restricted = self.choose(saved, [0, 1, 2])
        view = self.action('route-port', revision=restricted['revision'], confirm=True, port=self.port,
                           rules=[0, 1, 2], exits=[1, 'home', 2])
        self.assertEqual(view['port']['returns'], [0, 2])
        self.signal('network', dict(status='satisfied'))

    def remaining(self):
        return self.desk.listener.info()['device_budget']['remaining_bytes']

    def marker(self, number):
        name = f'exit{number}.example.test'
        with httpx.Client(proxy=f'http://127.0.0.1:{self.port}', verify=self.trust_tls,
                          trust_env=False, timeout=3) as client:
            response = client.get(f'https://{name}/marker')
            self.assertEqual((response.status_code, response.text), (200, name))
        self.wait_for(lambda: not self.desk.listener.gateway.tasks)

    def transition(self, link, status='satisfied', *, paused=False):
        # No panel refresh, observation or second confirmation after setup.
        with self.panel.lock:
            seq = self.panel.seen
            self.link = link
            self.signal('network', dict(status=status))
        self.wait_for(lambda: self.panel.seen > seq)
        with self.panel.lock:
            limit = self.desk.listener.gateway.network_limit
        if paused:
            self.assertTrue(limit.paused)
            self.assertFalse(limit.allowed())
            with socket.create_connection(('127.0.0.1', self.port), timeout=2) as client:
                self.assert_closed(client)
        else:
            self.wait_for(lambda: not limit.paused)
        self.assertEqual(self.desk.listener.port, self.port)

    def test_auto_switch_home_portal_sleep_and_same_quota(self):
        self.configure()
        self.marker(2)
        left = self.remaining()
        self.assertTrue(0 < left < 32768)
        self.transition(selection.OTHER, paused=True)
        self.transition(dict(name='unreviewed', anchors=['02:00:5e:10:02:ff']), paused=True)
        self.transition(dict(selection.OFFICE, anchors=['02:00:5e:10:02:ff']), paused=True)
        self.transition(dict(medium='cellular', name=None, anchors=[]), paused=True)
        self.transition({}, 'captive_portal', paused=True)
        self.transition({})
        self.assertEqual(self.remaining(), left)
        self.marker(1)
        listener = self.desk.listener
        left = self.remaining()
        self.signal('sleep')
        self.assertTrue(listener.gateway.network_limit.paused)
        self.signal('wake')
        self.wait_for(lambda: not listener.gateway.network_limit.paused)
        self.assertIs(listener, self.desk.listener)
        self.assertEqual(self.remaining(), left)
        self.marker(1)
        self.assertLess(self.remaining(), left)
        left = self.remaining()
        self.transition(selection.OFFICE)
        self.assertEqual(self.remaining(), left)
        self.marker(2)
        left = self.remaining()
        self.post('personal/disconnect')
        self.assertEqual(sum(row['total_bytes'] for row in self.store.sessions(state='settled')), 32768 - left)
        for number, relay in enumerate(self.relays, 1):
            self.assertEqual([path for path, _ in relay.requests], ['/ready', '/marker', '/marker'])
            self.assertEqual([path for path, _ in relay.tunnels], [f'exit{number}.example.test:443'] * 3)

    def test_broken_policy_cannot_recover_consent_after_wake(self):
        self.limit()
        listener = self.desk.listener
        original = self.panel.path.read_bytes()
        self.panel.path.write_bytes(b'{')
        self.action('status', status=409)
        self.assertTrue(listener.gateway.network_limit.paused)
        self.panel.path.write_bytes(original)
        self.assertEqual(self.action('status')['port']['remaining'], 0)
        self.signal('sleep')
        self.signal('wake')
        self.assertFalse(listener.gateway.network_limit.auto)
        self.assertTrue(listener.gateway.network_limit.paused)
        with socket.create_connection(('127.0.0.1', listener.port), timeout=2) as client:
            self.assert_closed(client)
