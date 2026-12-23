"""Desktop actions and a real metered loopback port, with synthetic network readings."""
import json
import shutil
import socket
import unittest

from tests.support import web_support as web
from tests.vpn.sharing.test_network_trust_port164 import PortFixture
from tests.web.test_personal_ui import HARNESS


OFFICE = dict(name='synthetic-office', anchors=['02:00:5e:10:02:01'])
OTHER = dict(name='synthetic-other', anchors=['02:00:5e:10:02:02'])


class PortSelection(PortFixture):
    def trust(self, link):
        self.link = link
        view = self.action('observe-live', confirm=True)
        view = self.action('trust', confirm=True, revision=view['revision'], vpn='optional')
        for marker in (link['name'], *link['anchors']):
            self.assertNotIn(marker, json.dumps(view))
        return view

    def choose(self, view, rules, *, resume=False, status=200):
        return self.action('resume-port' if resume else 'limit-port', confirm=True,
                           revision=view['revision'], port=view['port']['number'], rules=rules, status=status)

    def test_only_selected_networks_and_separate_return_subset(self):
        self.trust(OFFICE)
        self.trust(OTHER)
        self.link = {}
        view = self.action('observe-live', confirm=True)
        self.assertEqual(view['port']['choices'], [0, 1, 2])
        limited = self.choose(view, [0, 1])
        self.assertEqual(limited['port']['networks'], [0, 1])
        self.assertFalse(limited['port']['auto'])
        automatic = self.choose(limited, [1], resume=True)
        self.assertEqual(automatic['port']['returns'], [1])
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        used = sum(self.transfer())
        self.assertFalse(self.observe(**OFFICE)['paused'])
        self.transfer()
        self.assertTrue(self.observe(**OTHER)['paused'])
        self.assertTrue(self.observe()['paused'])
        self.assertFalse(limit.allowed())
        self.assertFalse(limit.permits(resume=True))
        with socket.create_connection(('127.0.0.1', listener.port), timeout=3) as client:
            self.assert_closed(client)
        self.assertTrue(self.observe(**OFFICE, captive='yes')['paused'])
        self.assertTrue(self.observe(name=OFFICE['name'], anchors=OFFICE['anchors'] + OTHER['anchors'])['paused'])
        self.assertFalse(limit.allowed())
        self.assertTrue(listener.set_phone_pause(True, lambda: True))
        self.assertTrue(self.observe(**OFFICE)['phone'])
        self.assertTrue(limit.paused)
        self.assertTrue(listener.set_phone_pause(False, lambda: True))
        self.wait_for(lambda: not limit.paused)
        self.assertIs(self.desk.listener, listener)
        self.assertGreater(listener.info()['device_budget']['used_bytes'], used)
        self.transfer()
        self.post('personal/disconnect')
        self.assertIsNone(self.observe(**OFFICE))
        self.assertEqual(len(self.store.sessions(state='settled')), 1)

    def test_invalid_inputs_stale_port_and_wider_return_are_rejected(self):
        self.trust(OFFICE)
        view = self.trust(OTHER)
        for rules in ([], [False, 2], [0, 0, 2], [2, 0], [-1, 2], '2'):
            self.choose(view, rules, status=400)
        self.choose(view, [0, 1], status=409)
        self.choose(view, [0, 2, 3], status=409)
        self.action('limit-port', confirm=True, revision=view['revision'], rules=[0, 2],
                    port=view['port']['number'] - 1, status=409)
        self.assertIsNone(self.desk.listener.gateway.network_limit)
        limited = self.choose(view, [0, 2])
        self.choose(limited, [1, 2], resume=True, status=409)
        self.action('resume-port', confirm=True, revision=limited['revision'], status=409)
        self.assertFalse(self.desk.listener.gateway.network_limit.auto)
        # A stale review cannot add automatic return after an interruption.
        self.assertEqual(self.observe(**OFFICE)['remaining'], 0)
        self.choose(limited, [0, 2], resume=True, status=409)
        self.assertTrue(self.observe(**OTHER)['paused'])

    def test_changed_route_at_confirmation_and_forgetting_any_member(self):
        view = self.trust(OFFICE)
        self.route = b'changed-route'
        self.choose(view, [0, 1], status=409)
        view = self.action('status')
        limited = self.choose(view, [0, 1])
        self.choose(limited, [0, 1], resume=True)
        self.route = None
        self.assertTrue(self.observe(**OFFICE)['paused'])
        limit = self.desk.listener.gateway.network_limit
        self.assertFalse(limit.allowed())
        self.observe()
        self.wait_for(lambda: not limit.paused)
        view = self.action('status')
        forgotten = self.action('forget', index=1, revision=view['revision'], confirm=True)
        self.assertEqual(forgotten['port']['remaining'], 0)
        self.assertEqual(forgotten['port']['returns'], [])
        self.assertTrue(self.trust(OFFICE)['port']['paused'])

    def test_prepared_before_start_new_rule_and_renumbering_never_expand_consent(self):
        self.post('personal/disconnect')
        self.assertIsNone(self.trust(OTHER)['port'])
        self.assertIsNone(self.trust(OFFICE)['port'])
        self.connect()
        view = self.action('status')
        self.assertEqual(view['port']['choices'], [0, 1, 2])
        limited = self.choose(view, [0, 2])
        view = self.choose(limited, [0], resume=True)
        view = self.action('forget', index=1, revision=view['revision'], confirm=True)
        self.assertEqual(view['port']['networks'], [0, 1])
        self.assertEqual(view['port']['returns'], [0])
        view = self.trust(OTHER)
        self.assertTrue(view['port']['paused'])
        self.assertEqual(view['port']['networks'], [0, 1])
        self.assertEqual(view['port']['returns'], [0])
        self.assertTrue(self.observe(**OFFICE)['paused'])
        self.observe()
        self.wait_for(lambda: not self.desk.listener.gateway.network_limit.paused)
        self.action('revoke-port', confirm=True, revocation=view['port']['revocation'])
        self.assertEqual(self.observe()['remaining'], 0)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_checkboxes_start_narrow_and_each_set_requires_confirmation(self):
        view = self.trust(OFFICE)
        limited = self.choose(view, [0, 1])
        returned = self.choose(limited, [0], resume=True)
        script = HARNESS + r"""
const t = key => key, prompts = [];
window.confirm = text => { prompts.push(text); return accepted; };
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => { element.isConnected = true; root.append(element); };
""" + web.panel_script(web.APP_JS.with_name('network-trust.js'))
        script += '\nconst [initial, limited, returned] = ' + json.dumps([view, limited, returned]) + ';\n' + r"""
(async () => {
  const panel = byTag('details')[0], boxes = () => byType('checkbox');
  answer(initial);
  panel.open = true;
  panel.events.toggle();
  await tick();
  assert.deepEqual(boxes().map(b => b.checked), [false, true]);
  assert.ok(boxes()[1].disabled);
  boxes()[0].checked = true;
  await click('Pause this port when I leave');
  assert.equal(calls.length, 1);
  assert.ok(prompts[0].includes('127.0.0.1:' + initial.port.number));
  assert.ok(prompts[0].includes('#1, #2'));
  accepted = true;
  answer(limited);
  await click('Pause this port when I leave');
  assert.deepEqual(calls[1][1], {action:'limit-port', confirm:true, revision:initial.revision,
    port:initial.port.number, rules:[0,1]});
  assert.deepEqual(boxes().map(b => b.checked), [false, false]);
  assert.ok(button('Allow automatic return').disabled);
  select(boxes()[0]);
  accepted = false;
  await click('Allow automatic return');
  assert.equal(calls.length, 2);
  assert.ok(prompts.at(-1).endsWith('#1'));
  accepted = true;
  answer(returned);
  await click('Allow automatic return');
  assert.deepEqual(calls[2][1], {action:'resume-port', confirm:true, revision:limited.revision,
    port:limited.port.number, rules:[0]});
  assert.equal(boxes().length, 0);
  assert.ok(button('Withdraw consent and pause'));
})().catch(err=>{console.error(err); process.exitCode=1;});
"""
        web.node_ok(script)
