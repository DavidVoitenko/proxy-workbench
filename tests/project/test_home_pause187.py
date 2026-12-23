"""Desktop exit assignments with synthetic observations and loopback traffic."""
import json
import shutil
import socket
import unittest

from tests.project import test_trust_routes175 as routes, test_trust_selection169 as selection
from tests.support import web_support as web
from tests.vpn.sharing.test_network_trust_port164 import PortFixture
from tests.web.test_personal_ui import HARNESS
from tests.project.test_trust_selection169 import OFFICE, OTHER


class HomePause(PortFixture):
    def setUp(self):
        super().setUp()
        selection.PortSelection.trust(self, OTHER)
        view = selection.PortSelection.trust(self, OFFICE)
        self.listener = self.desk.listener
        self.port = self.listener.port
        saved = self.action('save-exit', confirm=True, revision=view['revision'], port=self.port)
        self.view = self.action('limit-port', confirm=True, port=self.port, rules=[0, 1, 2], revision=saved['revision'])
        self.assertTrue(self.view['port']['can_route'])
        self.body = dict(confirm=True, revision=self.view['revision'], port=self.port,
                         rules=[0, 1, 2], exits=['home', 'home', 1])

    def test_return_home_closes_both_ends_and_can_only_resume_at_work(self):
        port = self.action('route-port', **self.body)['port']
        self.assertEqual(port['returns'], [2])
        self.assertEqual(port['routes'], self.body['exits'])
        limit = self.listener.gateway.network_limit
        used = sum(self.transfer())
        with socket.create_connection(('127.0.0.1', self.port), timeout=3) as client:
            client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
            with self.upstream.accept()[0] as upstream:
                upstream.settimeout(3)
                with upstream.makefile('rb') as raw:
                    self.assertIn(b'/marker ', raw.readline())
                    while (header := raw.readline()) != b'\r\n':
                        self.assertTrue(header)
                    self.assertTrue(self.observe()['paused'])
                    self.assert_closed(client)
                    self.assertEqual(raw.read(), b'')
        for link in (OTHER, {}, dict(name='unknown'), dict(OFFICE, captive='yes')):
            self.assertTrue(self.observe(**link)['paused'])
            self.assertFalse(limit.allowed())
            self.assertFalse(limit.permits(resume=True))
            with socket.create_connection(('127.0.0.1', self.port), timeout=3) as client:
                self.assert_closed(client)
        self.observe(**OFFICE)
        self.wait_for(lambda: not limit.paused)
        self.assertIs(self.desk.listener, self.listener)
        self.assertGreaterEqual(self.listener.info()['device_budget']['used_bytes'], used)
        self.assertLessEqual(limit.remaining(), port['remaining'])
        self.transfer()
        forgotten = self.action('forget', index=0, confirm=True, revision=self.action('status')['revision'])
        self.assertFalse(forgotten['port']['auto'])
        self.assertTrue(self.observe(**OFFICE)['paused'])

    def test_no_implicit_pause_or_unreviewed_exit(self):
        for exits in (['home'] * 3, ['home', None, 1], ['home', False, 1], ['home', 'direct', 1]):
            self.action('route-port', status=400, **dict(self.body, exits=exits))
        for change in (dict(exits=['home', 2, 1]), dict(rules=[0, 1, 3]), dict(revision=self.trusted['revision'])):
            self.action('route-port', status=409, **dict(self.body, **change))
        self.assertFalse(self.listener.gateway.network_limit.auto)
        self.assertFalse(self.listener.gateway.network_limit.paused)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_review_each_assignment_and_pause_here(self):
        routed = self.action('route-port', **self.body)
        script = HARNESS + r"""
const t = key => key, prompts = [];
window.confirm = text => { prompts.push(text); return accepted; };
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => { element.isConnected = true; root.append(element); };
""" + web.panel_script(web.APP_JS.with_name('network-trust.js'))
        script += '\nconst [initial, routed, body] = ' + json.dumps([self.view, routed, self.body]) + ';\n' + r"""
(async () => {
  const panel = byTag('details')[0], label = 'Confirm exits and automatic return';
  answer(initial); panel.open = true; panel.events.toggle(); await tick();
  const [a,b,current] = byTag('select'), boxes = byType('checkbox');
  assert.equal(current.value, '1');
  assert.ok(a.children.some(opt => opt.value === 'home' && opt.textContent === 'Pause at home'));
  for (const field of [a,b]) {field.value = 'home'; field.events.change();}
  select(boxes[0]);
  assert.ok(button('Allow automatic return').disabled);
  const here = boxes.at(-1);
  select(here);
  assert.equal(current.value, 'home');
  assert.ok(button(label).disabled);
  here.checked = false; here.events.change();
  await click(label);
  assert.equal(calls.length, 1);
  for (const part of ['#1 → Pause at home', '#2 → Pause at home', '#3 → Exit #1', 'system proxy',
                      'application network settings', '127.0.0.1:' + body.port]) assert.ok(prompts[0].includes(part));
  accepted = true; answer(routed); await click(label);
  assert.deepEqual(calls[1][1], {action:'route-port', ...body});
  assert.ok(root.textContent.includes('Automatic return on #3'));
  assert.ok(root.textContent.includes('#1 → Pause at home'));
  assert.equal(byTag('select').length, 0);
})().catch(err=>{console.error(err); process.exitCode=1;});
"""
        web.node_ok(script)


@unittest.skipIf(getattr(PortFixture, '__unittest_skip__', False), 'requires private grant storage')
class HomeSwitch(unittest.TestCase):
    def test_pause_current_network_immediately_and_switch_to_another_checked_exit(self):
        case = routes.NetworkExits()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        paused = case.action('route-port', **dict(case.body, exits=[1, 'home']))['port']
        self.assertTrue(paused['paused'])
        self.assertEqual(paused['returns'], [0])
        limit = case.listener.gateway.network_limit
        self.assertFalse(limit.permits(resume=True))
        self.assertEqual(case.observe()['exit'], 1)
        case.wait_for(lambda: not limit.paused)
        self.assertEqual(case.desk.listener.access_id, case.ids[0])
        case.transfer()
        self.assertTrue(case.observe(**OFFICE)['paused'])
