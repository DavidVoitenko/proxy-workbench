"""Desktop owner route and UDP client over synthetic, loopback-only relays."""
from concurrent.futures import ThreadPoolExecutor
import os
import shutil
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from tests.proxies.own import test_gateway_udp177 as udp
from tests.web import test_personal_ui as ui
from tests.support import web_support


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class DesktopUdp(unittest.TestCase):
    free_port = staticmethod(udp.UdpServe.free_port)
    open_desk = udp.UdpServe.open_desk
    datagram = udp.UdpServe.datagram
    upstream_control = udp.UdpServe.upstream_control
    measure = udp.UdpServe.measure
    associate = udp.UdpServe.associate

    def setUp(self):
        udp.UdpServe.setUp(self)
        self.server = web_support.ServerFixture(self.data)
        self.addCleanup(self.server.close)
        self.server.app.personal._factory = lambda: None
        self.post('vault-unlock', dict(password=udp.broker.PASSWORD))
        self.start = dict(ids=[self.select[1]], expected_accesses=[['file', int(self.select[3])]],
                          confirm=True, confirm_udp=True, udp_target=self.options[1], seconds=45)

    def post(self, action, body=None, *, status=200):
        response = self.server.client.post('/api/personal/' + action, json=body or {})
        self.assertEqual(response.status_code, status, response.text)
        for secret in (udp.KEY.hex(), udp.broker.PASSWORD, 'local-test-secret'):
            self.assertNotIn(secret, response.text)
        return response.json()

    def test_strict_owner_request_without_probe(self):
        self.assertTrue(self.post('list')['udp_probe_ready'])
        for changes in (dict(confirm_udp=1), dict(confirm=False), dict(seconds=True), dict(seconds=901),
                        dict(seconds=0), dict(udp_target=udp.LOCAL + ':4321'), dict(udp_target=udp.TARGET + ':53'),
                        dict(udp_target=[self.options[1]]), dict(echo_key='browser-input'), dict(hard_limit=False),
                        dict(ids=[self.http[1]]), dict(expected_accesses=[['file', 999]])):
            self.post('connect-udp', dict(self.start, **changes), status=400)
        self.post('connect', self.start, status=400)
        with patch.dict(os.environ, PROXY_WORKBENCH_UDP_ECHO_KEY=''):
            self.assertFalse(self.post('list')['udp_probe_ready'])
            self.post('connect-udp', self.start, status=400)
        self.resolve.assert_not_called()
        self.assertIsNone(self.post('listener-status')['listener'])

    def test_signed_reply_then_exact_destination_and_stop(self):
        account = dict(provider='Local', storage='file')
        packet = udp.APP + b'owner'
        self.post('provider-budget', dict(account, limit_bytes=2 * len(packet)+3, period='day', confirm=True))
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.measure)
            result = self.post('connect-udp', self.start)['listener']
            probe.result()
        self.assertRegex(result['url'], r'^socks5://127\.0\.0\.1:[1-9][0-9]{0,4}$')
        state = result['udp']
        self.assertEqual((state['state'], state['source'], state['target']), ('passed', 'probe', self.options[1]))
        self.assertLessEqual(state['measured_at'], time.time())
        self.assertTrue(time.time() < state['expires_at'] <= time.time() + 45)
        port = int(result['url'].rsplit(':', 1)[1])
        client = self.datagram()
        control, peer, relay = self.associate(port, client.getsockname())
        client.sendto(udp.ECHO + b'wrong port', relay)
        client.sendto(packet, relay)
        data, source = self.relay.recvfrom(1024)
        self.assertEqual(data, packet)
        self.relay.sendto(packet, source)
        self.assertEqual(client.recvfrom(1024), (packet, relay))
        self.assertEqual(self.post('listener-status')['listener']['udp']['bytes'], 2 * len(packet))
        final = self.post('disconnect')
        self.assertIsNone(final['listener'])
        self.assertEqual(self.post('provider-budget', account)['budget']['remaining_bytes'], 3)
        self.assertEqual(next(row['traffic_bytes'] for row in final['items'] if row['id'] == self.select[1]),
                         2 * len(packet))
        for conn in (control, peer):
            self.assertEqual(conn.recv(1), b'')

    def test_no_address_before_verification_or_after_bad_reply(self):
        with ThreadPoolExecutor(1) as pool:
            attempt = pool.submit(self.post, 'connect-udp', self.start, status=400)
            with self.upstream_control():
                data, source = self.relay.recvfrom(1024)
                status = self.post('listener-status')['listener']
                self.assertEqual(status['udp'], dict(state='checking'))
                self.assertIsNone(status['url'])
                self.relay.sendto(data, source)
                self.assertEqual(attempt.result()['code'], 'udp_unavailable')
        self.assertIsNone(self.post('listener-status')['listener'])

    def test_stopped_probe_cannot_publish_or_close_a_replacement(self):
        with ThreadPoolExecutor(1) as pool:
            attempt = pool.submit(self.post, 'connect-udp', self.start, status=400)
            with self.upstream_control():
                data, source = self.relay.recvfrom(1024)
                self.assertIsNone(self.post('disconnect')['listener'])
                tcp = self.post('connect', dict(ids=[self.http[1]], confirm=True))['listener']
                reply = udp.vpn_udp._reply(data[10:], udp.KEY, time.time())
                self.relay.sendto(udp.ECHO + reply, source)
                self.assertEqual(attempt.result()['code'], 'udp_unavailable')
        self.assertEqual(self.post('listener-status')['listener'], tcp)
        self.post('disconnect')

    def test_automatic_expiry_settles_without_polling(self):
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.measure)
            self.post('connect-udp', dict(self.start, seconds=1))
            probe.result()
        listener = self.server.app.personal.listener
        listener.thread.join(4)
        self.assertFalse(listener.thread.is_alive())
        self.assertIsNone(self.post('listener-status')['listener'])


@unittest.skipUnless(shutil.which('node'), 'node is required')
class Panel(unittest.TestCase):
    run_js = ui.PersonalBrowserTest.run_js

    def test_explicit_approval_status_and_stop(self):
        self.run_js(r"""
data.items[1].storage = 'file';
data.items[1].checked_at = Date.now()/1000;
data.udp_probe_ready = true;
answer(data);
await click('My proxies');
const panel = root.tree.find(el => el.id === 'personal-udp');
const launch = panel.tree.find(el => el.tag === 'button');
const owner = panel.tree.find(el => el.type === 'checkbox');
assert.ok(launch.disabled && owner.disabled);
select(accountBox(1));
assert.ok(launch.disabled && !owner.disabled);
const target = '93.184.216.34:4321';
panel.tree.find(el => el.type === 'text').value = target;
select(owner);
launch.click();
assert.equal(calls.length, 1);
accepted = true;
const now = Date.now()/1000;
const listener = {id:'b',url:'socks5://127.0.0.1:12345',
  udp:{state:'passed',source:'probe',measured_at:now,expires_at:now+120,target,bytes:0}};
answer({...data,listener});
launch.click();
await tick();
assert.deepEqual(calls.at(-1),['/api/personal/connect-udp',{ids:['b'],expected_accesses:[['file',3]],
  confirm:true,confirm_udp:true,udp_target:target,seconds:120}]);
assert.ok(root.textContent.includes(listener.url));
assert.ok(!button('Chrome') && !button('Playwright') && !button('PAC'));
answer(data);
await click('Stop private gateway');
assert.deepEqual(calls.at(-1), ['/api/personal/disconnect',{}]);
assert.ok(!root.textContent.includes(listener.url));
""")
