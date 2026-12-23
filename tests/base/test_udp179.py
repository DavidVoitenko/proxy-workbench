"""Desktop renewal of a live UDP session. Only synthetic loopback peers."""
from concurrent.futures import ThreadPoolExecutor
import shutil
import time
import unittest

from proxy_workbench.base import file_vault
from tests.base import test_personal_udp178 as previous

udp = previous.udp


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class Renewal(unittest.TestCase):
    free_port = staticmethod(previous.DesktopUdp.free_port)
    setUp = previous.DesktopUdp.setUp
    open_desk = previous.DesktopUdp.open_desk
    datagram = previous.DesktopUdp.datagram
    upstream_control = previous.DesktopUdp.upstream_control
    measure = previous.DesktopUdp.measure
    associate = previous.DesktopUdp.associate
    post = previous.DesktopUdp.post

    def begin(self, seconds=45):
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.measure)
            listener = self.post('connect-udp', dict(self.start, seconds=seconds))['listener']
            probe.result()
        self.gateway = self.server.app.personal.listener
        self.approval = self.gateway._udp_associate
        self.request = dict(self.start, binding=listener['udp']['binding'], seconds=60)
        return listener

    def status(self):
        return self.post('listener-status')['listener']

    def test_in_place_across_original_deadline_with_same_client_and_budget(self):
        account = dict(provider='Local', storage='file')
        packet = udp.APP + b'client query'
        self.post('provider-budget', dict(account, limit_bytes=4*len(packet)+7, period='day', confirm=True))
        before = self.begin(5)
        self.assertGreater(before['udp']['cooldown'], 0)
        self.post('extend-udp', self.request, status=400)
        client = self.datagram()
        control, peer, relay = self.associate(self.gateway.port, client.getsockname())

        def exchange():
            client.sendto(packet, relay)
            data, source = self.relay.recvfrom(1024)
            self.assertEqual(data, packet)
            self.relay.sendto(data, source)
            self.assertEqual(client.recvfrom(1024), (packet, relay))
            return source

        source = exchange()
        time.sleep(3)
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.measure)
            after = self.post('extend-udp', self.request)['listener']
            probe.result()
        self.assertIs(self.gateway, self.server.app.personal.listener)
        self.assertEqual(after['url'], before['url'])
        self.assertNotEqual(after['udp']['binding'], before['udp']['binding'])
        self.assertEqual(after['udp']['limit_at'], before['udp']['limit_at'])
        self.assertGreater(after['udp']['measured_at'], before['udp']['measured_at'])
        self.assertEqual(after['udp']['expires_at'], before['udp']['expires_at'] + 60)
        self.assertEqual(after['udp']['bytes'], 2*len(packet))
        endpoint = self.resolve.await_args.args[0]
        self.assertEqual((endpoint.host, endpoint.ip_version), (udp.LOCAL, 4))
        time.sleep(max(0, before['udp']['expires_at'] - time.time() + .15))
        self.assertEqual(exchange(), source)
        self.assertEqual(self.status()['provider_budget']['remaining_bytes'], 7)
        self.post('disconnect')
        self.assertEqual(self.post('provider-budget', account)['budget']['remaining_bytes'], 7)
        for conn in (control, peer):
            self.assertEqual(conn.recv(1), b'')

    def test_explicit_same_approval_bound_to_one_attempt_and_hard_cap(self):
        before = self.begin()
        self.approval.measurements._last_send = 0
        for changes in (dict(confirm_udp=1), dict(confirm=False), dict(seconds=True), dict(seconds=901),
                        dict(seconds=0), dict(udp_target=udp.TARGET + ':4323'), dict(binding='stale'),
                        dict(ids=[self.http[1]]), dict(expected_accesses=[['file', 999]]), dict(port=12345)):
            self.post('extend-udp', dict(self.request, **changes), status=400)
        self.resolve.assert_awaited_once()
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.measure, bad=True)
            self.post('extend-udp', self.request, status=400)
            probe.result()
        state = self.status()['udp']
        self.assertEqual(state['expires_at'], before['udp']['expires_at'])
        self.assertFalse(state['renewing'])
        self.approval.measurements._last_send = 0
        self.post('extend-udp', self.request, status=400)
        self.assertEqual(self.resolve.await_count, 2)
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.measure)
            after = self.post('extend-udp', dict(self.request, binding=state['binding'], seconds=900))
            probe.result()
        status = after['listener']['udp']
        self.assertTrue(0 <= status['limit_at'] - status['expires_at'] < 1)
        self.assertEqual(status['extra_seconds'], 0)
        self.approval.measurements._last_send = 0
        self.post('extend-udp', dict(self.request, binding=status['binding']), status=400)
        self.assertEqual(self.resolve.await_count, 3)
        self.post('disconnect')

    def test_stop_and_replacement_during_probe(self):
        self.begin()
        self.approval.measurements._last_send = 0
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(self.post, 'extend-udp', self.request, status=400)
            with self.upstream_control():
                data, source = self.relay.recvfrom(1024)
                state = self.status()['udp']
                self.assertTrue(state['renewing'])
                self.post('extend-udp', dict(self.request, binding=state['binding']), status=400)
                self.post('disconnect')
                tcp = self.post('connect', dict(ids=[self.http[1]], confirm=True))['listener']
                reply = udp.vpn_udp._reply(data[10:], udp.KEY, time.time())
                self.relay.sendto(udp.ECHO + reply, source)
                self.assertEqual(pending.result()['code'], 'udp_extend_failed')
        self.assertEqual(self.status(), tcp)
        self.post('disconnect')

    def test_deadline_during_probe_is_final(self):
        self.begin(1)
        self.approval.measurements._last_send = 0
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(self.post, 'extend-udp', self.request, status=400)
            with self.upstream_control():
                data, source = self.relay.recvfrom(1024)
                self.gateway.thread.join(3)
                self.assertFalse(self.gateway.thread.is_alive())
                reply = udp.vpn_udp._reply(data[10:], udp.KEY, time.time())
                self.relay.sendto(udp.ECHO + reply, source)
                self.assertEqual(pending.result()['code'], 'udp_extend_failed')
        self.assertIsNone(self.status())

    def test_application_denial_revokes_even_an_idle_listener(self):
        self.begin()
        self.approval.measurements._last_send = 0
        (self.data / 'denylist.txt').write_text(f'socks5://{self.options[1]}\n')
        self.post('extend-udp', self.request, status=400)
        self.gateway.thread.join(4)
        self.assertIsNone(self.status())
        self.resolve.assert_awaited_once()

    def test_consumed_budget_during_probe_cannot_be_reset(self):
        packet = udp.APP + b'last packet'
        account = dict(provider='Local', storage='file')
        self.post('provider-budget', dict(account, limit_bytes=len(packet), period='day', confirm=True))
        self.begin()
        client = self.datagram()
        _, _, relay = self.associate(self.gateway.port, client.getsockname())
        self.approval.measurements._last_send = 0
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(self.post, 'extend-udp', self.request, status=400)
            with self.upstream_control():
                data, source = self.relay.recvfrom(1024)
                client.sendto(packet, relay)
                self.assertEqual(self.relay.recvfrom(1024)[0], packet)
                reply = udp.vpn_udp._reply(data[10:], udp.KEY, time.time())
                self.relay.sendto(udp.ECHO + reply, source)
                self.assertEqual(pending.result()['code'], 'udp_extend_failed')
        self.gateway.thread.join(4)
        self.assertIsNone(self.status())
        self.assertEqual(self.post('provider-budget', account)['budget']['remaining_bytes'], 0)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class Panel(unittest.TestCase):
    run_js = previous.Panel.run_js

    def test_explicit_extension_updates_deadline_and_stop_beats_late_reply(self):
        self.run_js(r"""
data.items[1].storage = 'file';
data.udp_probe_ready = true;
const now = Date.now()/1000, target = '93.184.216.34:4321';
const listener = {id:'b',url:'socks5://127.0.0.1:12345',
  udp:{state:'passed',source:'probe',measured_at:now,expires_at:now+120,target,bytes:17,
       limit_at:now+200, extra_seconds:80, binding:'current', cooldown:2}};
answer({...data,listener});
await click('My proxies');
const extend = button(uiLabel('personalUdp.extend'));
assert.ok(extend.disabled);
listener.udp.cooldown = 0;
answer({listener});
await click('Refresh');
assert.ok(!extend.disabled);
const seconds = byType('number').find(row => row.max === '80');
seconds.value = '15';
extend.click();
assert.equal(calls.length, 2);
accepted = true;
const updated = {...listener,udp:{...listener.udp,binding:'new',expires_at:now+135,extra_seconds:65,bytes:30}};
answer({...data,listener:updated});
answer({listener:updated});
extend.click();
await tick();
assert.deepEqual(calls[2],['/api/personal/extend-udp',{ids:['b'],expected_accesses:[['file',3]],
  binding:'current',confirm:true,confirm_udp:true,udp_target:target,seconds:15}]);
assert.equal(seconds.max,'65');
assert.equal(seconds.value,'15');
assert.ok(root.textContent.includes(listener.url));
let finish;
responses.push(()=>new Promise(resolve=>{finish=resolve;}));
extend.click();
assert.equal(calls.at(-1)[1].binding,'new');
assert.ok(extend.disabled);
answer(data);
await click('Stop private gateway');
finish({...data,listener:updated});
await tick();
assert.deepEqual(calls.at(-1),['/api/personal/disconnect',{}]);
assert.ok(!root.textContent.includes(listener.url));
""")
