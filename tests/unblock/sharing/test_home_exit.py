"""The way out through one's own home. Loopback and stand-ins only: no real router, no core, no outside server."""
import ipaddress
import json
from pathlib import Path
import secrets
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.nodes import links
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import portmap
from proxy_workbench.unblock.servers.portmap import Mapping
from proxy_workbench.unblock.service import undo
from proxy_workbench.unblock.sharing import friend, home_exit, home_exit_actions
from tests.support import web_support
from tests.unblock.service import test_unblock_service as fixture
from tests.unblock.sharing.test_unblock_friend import LOCAL, PUBLIC, Case, FakeCore, FakePorts, Igd, Router


OTHER = '9.9.9.10'


class Look(Case):
    """What the check learns from a router, and that it leaves nothing there."""

    def setUp(self):
        self.patch(portmap, 'ipv6_address', lambda: None)
        self.patch(portmap, 'tunnelled', lambda local: False)
        self.seen = PUBLIC
        self.patch(portmap, 'stun_address', lambda server: self.seen)
        self.patch(home_exit, 'by_hand_port', lambda known=None: known or 8443)

    def look(self, router=None, igd=None, gateways=None, **known):
        for thing in filter(None, (router, igd)):
            self.addCleanup(thing.close)
        with friend.socket.socket(type=friend.socket.SOCK_DGRAM) as sock:
            sock.bind((LOCAL, 0))
            closed = sock.getsockname()[1]
        ports = portmap.PortMap(gateways={4: LOCAL} if gateways is None else gateways, timeout=.4, stun=('stun', 1),
                                pmp_port=router.port if router else closed, ssdp=igd.ssdp if igd else (LOCAL, 9))
        found = home_exit.look(ports, **known)
        self.assertEqual(ports.mappings, [])
        return found

    def test_a_router_that_opens_ports_makes_the_home_ready_and_gets_no_rule(self):
        router = Router('pmp')
        found = self.look(router)
        self.assertEqual((found['state'], found['why'], found['opens'], found['address'], found['port']),
                         ('ready', None, True, PUBLIC, 8443))
        self.assertEqual((set(router.packets), router.rules), ({b'\0\0'}, {}))
        igd = Igd()
        self.assertEqual(self.look(igd=igd)['state'], 'ready')
        self.assertEqual((igd.rules, 'AddPortMapping' in igd.actions), ({}, False))

    def test_the_reason_is_named_when_nobody_gets_in(self):
        for address, why in (('100.72.1.2', 'shared'), ('192.168.7.2', 'private'), ('0.0.0.0', 'behind')):
            with self.subTest(why):
                self.assertEqual({key: self.look(igd=Igd(address=address))[key] for key in ('state', 'why')},
                                 dict(state='no', why=why))
        self.assertEqual(self.look(Router('pmp', refuse=3))['why'], 'behind')
        self.seen = None                                # Without an outside address of any kind it is the provider.
        self.assertEqual(self.look(Router('pmp', refuse=3))['why'], 'none')
        self.seen = OTHER                               # The router has a good address, and the provider changes it.
        found = self.look(Router('pmp'))
        self.assertEqual((found['state'], found['why'], found['address']), ('no', 'translated', OTHER))

    def test_ipv6_is_a_way_only_for_networks_that_have_it(self):
        self.patch(portmap, 'ipv6_address', lambda: '2606:4700::5')
        found = self.look(igd=Igd(address='100.72.1.2'))
        self.assertEqual((found['state'], found['why'], found['ipv6']), ('ipv6', 'shared', True))

    def test_a_router_that_names_no_address_before_a_rule_is_still_one_that_opens_ports(self):
        found = dict(router=True, local=LOCAL, method='pcp', kind=None, address=None, seen=PUBLIC, tunnel=False, ipv6=False)
        self.assertEqual(home_exit.verdict(found), ('ready', None))
        self.assertEqual(home_exit.verdict(found | dict(method=None)), ('by_hand', None))
        self.assertEqual(home_exit.verdict(found | dict(seen=None, ipv6=True)), ('ipv6', 'none'))
        router = Router()
        router.pmp = lambda data: b'\2\x80\0\1' + bytes(20)         # RFC 6887: only the newer protocol is spoken here.
        found = self.look(router)
        self.assertEqual((found['state'], found['opens'], router.rules), ('ready', True, {}))

    def test_a_silent_router_leaves_the_answer_to_its_owner(self):
        found = self.look()
        self.assertEqual((found['state'], found['opens'], found['address'], found['computer']),
                         ('by_hand', False, PUBLIC, LOCAL))
        self.seen = None
        self.assertEqual(self.look()['state'], 'offline')
        self.assertEqual(self.look(gateways={})['state'], 'offline')

    def test_a_vpn_of_this_computer_makes_every_answer_worthless(self):
        self.patch(portmap, 'tunnelled', lambda local: True)
        self.assertEqual(self.look(Router('pmp'))['state'], 'vpn')

    def test_a_tunnel_is_another_way_out_than_the_router(self):
        for current, expected in (('192.168.7.5', False), ('198.18.0.1', True), (None, False)):
            with patch.object(portmap, 'local_address', lambda target, current=current: current):
                self.assertIs(self._tunnelled('192.168.7.5'), expected)
        with patch.object(portmap, 'local_address', side_effect=AssertionError('there is nothing to compare')):
            self.assertFalse(self._tunnelled(None))
            self.assertFalse(self._tunnelled('fe80::1'))

    def test_no_router_never_reports_by_hand_or_ready_and_vpn_without_gateway_is_caught(self):
        found = dict(router=False, local=None, method=None, kind=None, address=None, seen=PUBLIC, tunnel=False, ipv6=False)
        self.assertEqual(home_exit.verdict(found), ('no', 'none'))
        self.assertEqual(home_exit.verdict(found | dict(ipv6=True)), ('ipv6', 'none'))
        with patch.object(portmap, 'default_gateways', lambda: {}), \
                patch.object(portmap, 'local_address', lambda target: '198.18.0.1'):
            ports = portmap.PortMap(timeout=.2, stun=('stun', 1))
            self.assertEqual(home_exit.look(ports)['state'], 'vpn')

    def test_look_prefers_the_known_manual_port(self):
        seen_known = []
        with patch.object(home_exit, 'by_hand_port', lambda known=None: (seen_known.append(known), known or 8443)[1]):
            found = self.look(known=2053)
        self.assertEqual((seen_known, found['port']), ([2053], 2053))

    _tunnelled = staticmethod(portmap.tunnelled)


class Home(Case):
    """The door itself with a core and a router that only pretend."""

    def setUp(self):
        self.patch(portmap, 'own_networks', lambda outside: (ipaddress.ip_network(outside),))
        self.patch(portmap, 'tunnelled', lambda local: False)
        self.patch(portmap, '_ORDINARY', ())
        self.patch(portmap, 'default_gateways', lambda: {4: LOCAL})
        self.outside = PUBLIC
        self.patch(portmap, 'stun_address', lambda server: self.outside)
        self.data, self.now, self.ports, self.cores = self.folder(), [1_800_000_000.0], FakePorts(), []
        self.home = self.make()

    def make(self):
        def core(data):
            self.cores.append(FakeCore())
            return self.cores[-1]
        home = home_exit.HomeExit(self.data, ports=self.ports, core=core, clock=lambda: self.now[0], tick=3600)
        self.addCleanup(home.close)
        return home

    def start(self, **terms):
        return self.home.start(self.home.terms(**dict(dict(name='Phone'), **terms))['confirm'])

    def test_own_devices_have_no_quota_and_are_kept_apart_from_the_friends(self):
        friends = friend.Sharing(self.data, ports=FakePorts(), core=None)
        guest = friends.add_guest('Anna')
        invite, = self.start(title='My home')['invites']
        self.assertEqual(self.home.guests[invite['guest']]['limits'], home_exit.OWN)
        self.assertEqual((links.parse_link(invite['link']).server, links.parse_link(invite['link']).name),
                         (PUBLIC, 'My home'))
        self.assertIsNone(invite['expires'])
        self.assertEqual(list(friend.Sharing(self.data, ports=FakePorts(), core=None).guests), [guest])
        # An earlier version of the program must still be able to read this file.
        self.assertNotIn('forwarded', json.loads(self.home.path.read_text(encoding='utf-8'))['settings'])
        self.fails('already_running', self.home.terms, name='Laptop')

    def test_a_port_opened_by_hand_is_the_same_on_both_sides_and_asks_nothing_of_the_router(self):
        self.patch(home_exit, 'BY_HAND', (free_port(),))
        number = home_exit.BY_HAND[0]
        shown = self.home.terms(name='Phone', forwarded=True)
        self.assertEqual({row['port'] for row in shown['ports']}, {number})
        invite, = self.home.start(shown['confirm'])['invites']
        self.assertEqual((links.parse_link(invite['link']).server, links.parse_link(invite['link']).port), (PUBLIC, number))
        self.assertEqual({listener['port'] for listener in self.cores[-1].documents[-1]['listeners']}, {number})
        self.assertEqual(self.ports.log, ['recover'])           # Only a rule from an earlier time is taken back.
        self.assertTrue(self.home.view()['by_hand'])
        self.assertFalse(self.home.ports.moved())
        self.outside = OTHER                                    # The provider gave the home another address.
        self.assertTrue(self.home.ports.moved())
        self.home._look = 0
        self.home.check()
        self.assertTrue(self.home.view()['devices'][0]['outdated'])
        self.assertEqual(links.parse_link(self.home.invite(invite['guest'])['link']).server, OTHER)
        self.patch(portmap, 'tunnelled', lambda local: True)
        self.outside = '9.9.9.11'                               # That is the address of a VPN and not of the home.
        self.assertFalse(self.home.ports.moved())

    def test_a_port_by_hand_is_refused_when_it_cannot_work(self):
        ports = home_exit.Forwarded(gateways={4: LOCAL})
        self.fails('port_busy', ports.open, [('tcp', 9000, 8443)])
        for outside in (None, '100.72.1.2'):
            self.outside = outside
            self.fails('no_public_address', ports.open, [('tcp', 8443, 8443)])
        self.fails('no_router', home_exit.Forwarded(gateways={}).open, [('tcp', 8443, 8443)])
        self.patch(portmap, 'tunnelled', lambda local: True)
        self.fails('vpn_is_on', ports.open, [('tcp', 8443, 8443)])
        with patch.object(portmap, 'is_free', lambda protocol, number: False):
            self.fails('port_busy', self.home.terms, name='Phone', forwarded=True)

    def test_a_name_that_follows_the_address_keeps_the_invitation_valid(self):
        invite, = self.start(host='home.example.org')['invites']
        self.assertEqual(links.parse_link(invite['link']).server, 'home.example.org')
        self.fails('invalid_server', home_exit.HomeExit(self.folder(), ports=FakePorts()).terms, name='Phone', host='a b')

    def test_a_device_counts_as_seen_from_outside_only_when_it_came_from_there(self):
        invite, = self.start()['invites']
        row = dict(id='c1', metadata=dict(inboundUser=invite['guest'], sourceIP='192.168.7.9'), upload=1, download=1)
        for source, online, away in (('192.168.7.9', True, False), (PUBLIC, True, False), ('::ffff:' + PUBLIC, True, False),
                                     ('::ffff:' + OTHER, True, True), (OTHER, True, True)):
            row['metadata']['sourceIP'] = source
            self.cores[-1].table = [row]
            self.home.check()
            shown = self.home.view()
            self.assertEqual((shown['online'] > 0, shown['devices'][0]['online'], shown['away'], shown['devices'][0]['away']),
                             (online, online, away, away), source)
        self.assertNotIn(OTHER, json.dumps(shown))
        self.assertNotIn('vless://', json.dumps(shown))

    def test_it_comes_back_after_the_application_only_when_that_was_agreed(self):
        for autostart in (False, True):
            self.start(autostart=autostart)
            self.home.close()
            self.assertEqual(home_exit.wanted(self.data), autostart)
            self.home = self.make()
            self.assertEqual((self.home.wanted, bool(self.home.resume())), (autostart, autostart))
            self.home.stop()
            self.assertFalse(home_exit.wanted(self.data))
        self.assertFalse(home_exit.wanted(self.folder()))

    def test_only_ipv6_is_said(self):
        self.ports.address = '2606:4700::5'
        self.start()
        self.assertTrue(self.home.view()['only_ipv6'])

    def test_direct_public_mapping_still_detects_vpn_and_reopen_clears_away(self):
        invite, = self.start()['invites']
        row = dict(id='c1', metadata=dict(inboundUser=invite['guest'], sourceIP=OTHER), upload=1, download=1)
        self.cores[-1].table = [row]
        self.home.check()
        self.assertTrue(self.home.view()['away'])
        self.home._reopen()
        self.assertFalse(self.home.view()['away'])
        self.home.ports.mappings = [Mapping('tcp', 50000, 443, PUBLIC, 'direct', confirmed=False, handle={})]
        with patch.object(portmap, 'tunnelled', lambda local: local == PUBLIC):
            self.assertTrue(self.home.view()['vpn'])

    def test_failed_terms_leaves_internal_ports_unchanged(self):
        self.patch(home_exit, 'BY_HAND', (free_port(),))
        self.home.internal = dict(tcp=50001, udp=50002)
        self.fails('invalid_server', self.home.terms, name='Phone', forwarded=True, host='bad host')
        self.assertEqual(self.home.internal, dict(tcp=50001, udp=50002))

    def test_forwarded_open_restores_the_saved_manual_port(self):
        number = free_port()
        self.patch(home_exit, 'BY_HAND', (number,))
        self.start(forwarded=True)
        self.home._core.close()
        self.home.internal = dict(tcp=50001, udp=50002)
        self.home._core = None
        self.home._outside = None
        self.home._open()
        self.assertEqual((self.home._outside, self.home.internal), (number, dict(tcp=number, udp=number)))


def free_port():
    # Not always the same first one: several copies of the tests may run on one machine.
    numbers = (18443 + secrets.randbelow(12000) for _ in range(200))
    return next(n for n in numbers if portmap.is_free('tcp', n) and portmap.is_free('udp', n))


class Actions(fixture.Case):
    def setUp(self):
        super().setUp()
        for name, value in dict(own_networks=lambda outside: (ipaddress.ip_network(outside),), _ORDINARY=(),
                                tunnelled=lambda local: False).items():
            self.enterContext(patch.object(portmap, name, value))
        self.ports = FakePorts()
        self.service._home_exit = self.home = home_exit.HomeExit(
            self.data, ports=self.ports, core=lambda data: FakeCore(), tick=3600)

    def begin(self, **terms):
        shown = self.ok('homeexit.preview', name='Phone', **terms)
        return shown, self.ok('homeexit.start', confirm=shown['confirm'])

    def tool(self):
        return self.ok('state')['tools']['homeexit']

    def test_nothing_is_open_until_the_owner_has_confirmed(self):
        self.assertEqual(self.tool(), dict(running=False, waiting=False))
        self.assertEqual(self.ok('homeexit.saved'), dict(
            ok=True, devices=[], forwarded=False, autostart=False, host=None, meeting=dict(on=False, own=''), asks=False))
        self.assertEqual(self.act('homeexit.start', confirm='x')['code'], 'confirm_expired')
        shown = self.ok('homeexit.preview', name='Phone')
        self.assertEqual((shown['router'], shown['devices']), (['443/tcp', '443/udp'], ['Phone']))
        self.assertEqual((self.ports.log, self.tool()['running']), ([], False))
        self.assertEqual(self.act('homeexit.add', name='Laptop')['code'], 'not_running')

    def test_the_whole_way_from_the_code_to_the_end(self):
        _, reply = self.begin(title='Дом')
        code = reply['code']
        self.assertEqual((code['name'], links.parse_link(code['link']).name), ('Phone', 'Дом'))
        self.assertIn('<svg', code['qr_svg'])
        self.assertTrue(self.service.marks.get('homeexit'))
        laptop = self.ok('homeexit.add', name='Laptop')
        self.assertNotEqual(laptop['link'], code['link'])
        self.assertEqual(self.ok('homeexit.code', device=code['device'])['link'], code['link'])
        shown = self.tool()
        self.assertEqual((shown['running'], [row['name'] for row in shown['devices']]), (True, ['Phone', 'Laptop']))
        self.assertNotIn('vless://', json.dumps(self.ok('state')))
        self.ok('homeexit.remove', device=laptop['device'])
        self.assertEqual(self.act('homeexit.code', device=laptop['device'])['code'], 'guest_not_found')
        self.ok('homeexit.stop')
        self.assertEqual((self.tool(), self.service.marks.get('homeexit')), (dict(running=False, waiting=False), None))
        self.assertEqual((self.ports.log.count('close'), self.ports.mappings), (1, []))
        self.assertEqual(self.ok('homeexit.saved')['devices'], ['Phone'])      # The key of the phone waits for the next time.
        self.assertIsNone(self.begin()[1]['code'])

    def test_a_home_that_cannot_be_reached_leaves_nothing_behind(self):
        self.ports.error = 'carrier_nat'
        shown = self.ok('homeexit.preview', name='Phone')
        self.assertEqual(self.act('homeexit.start', confirm=shown['confirm'])['code'], 'carrier_nat')
        self.assertEqual((self.tool()['running'], self.service.marks.get('homeexit'), self.home.enabled), (False, None, False))

    def test_the_check_answers_without_a_confirmation(self):
        found = dict(router=True, local=LOCAL, method=None, kind='shared', address='100.72.1.2', seen=PUBLIC, tunnel=False,
                     ipv6=False, pinhole=False)
        with patch.object(portmap.PortMap, 'look', lambda ports: found):
            reply = self.ok('homeexit.check')
        self.assertEqual((reply['state'], reply['why'], reply['address']), ('no', 'shared', PUBLIC))
        self.assertEqual(self.ports.log, [])

    def test_after_a_restart_it_opens_by_itself_also_when_the_router_is_late(self):
        self.begin(autostart=True)
        self.assertEqual(undo._sharing_now(self.service)[0], 'on')
        self.service.loop.run(self.service.drop('homeexit'))        # The application ends.
        self.assertTrue(self.tool()['waiting'])
        self.assertTrue(self.service.waiting())
        attempts = []

        def resume():
            attempts.append(1)
            if len(attempts) < 3:
                raise UnblockError('no_router')
            return type(self.home).resume(self.home)
        with patch.object(self.home, 'resume', resume), patch.object(home_exit_actions, '_AGAIN', (0, 0, 0)):
            self.service.loop.run(home_exit_actions.come_back(self.service))
        self.assertEqual((len(attempts), self.tool()['running'], self.tool()['waiting']), (3, True, False))
        self.service.loop.run(undo._sharing(self.service))
        self.assertEqual((undo._sharing_now(self.service), self.home.wanted), (('off', None), False))

    def test_check_respects_hide_address_and_own_vpn(self):
        self.service.save_options(dict(hide_address=True))
        self.assertEqual(self.act('homeexit.check')['code'], 'shows_address')
        found = dict(router=True, local=LOCAL, method='pmp', kind='public', address=PUBLIC, seen=PUBLIC, tunnel=False,
                     ipv6=False, pinhole=False)
        with patch.object(portmap.PortMap, 'look', lambda ports: found):
            self.assertEqual(self.ok('homeexit.check', agree=True)['state'], 'ready')
        with patch.object(self.service.connection, 'view', lambda: dict(device=True, phase='connected')):
            with patch.object(portmap.PortMap, 'look', side_effect=AssertionError('STUN must not run')):
                reply = self.ok('homeexit.check', agree=True)
        self.assertEqual((reply['state'], reply['router']), ('vpn', False))

    def test_stop_while_waiting_and_close_ports_keep_mark_when_left_open(self):
        self.service.marks.set(homeexit=True)
        self.home._router._stale = [Mapping('tcp', 50000, 443, PUBLIC, 'upnp')]
        with patch.object(self.home, 'recover', lambda: 0):
            self.ok('homeexit.stop')
        self.assertTrue(self.service.marks.get('homeexit'))
        self.service.loop.run(self.service.close_ports())
        self.assertTrue(self.service.marks.get('homeexit'))
        self.assertEqual(undo._sharing_now(self.service), ('on', 'port_map_failed'))
        def clear():
            self.home._router._stale = []
            return 1
        with patch.object(self.home, 'recover', clear):
            self.ok('homeexit.stop')
        self.assertIsNone(self.service.marks.get('homeexit'))

    def test_begin_clears_mark_when_run_returns_none(self):
        self.service.loop.run(home_exit_actions._begin(self.service, self.home, lambda: None))
        self.assertIsNone(self.service.marks.get('homeexit'))


def stage():
    """The panel with stand-ins for the page around it. A script of a check goes after it."""
    folder = Path(__file__).resolve().parents[3] / 'frontend' / 'app'
    source = ''.join((folder / name).read_text(encoding='utf-8') for name in ('meeting.js', 'home-exit.js'))
    return r"""
const assert = require('node:assert/strict');
let lang = 'en';
const elements = new Map();
function make(id) {
  const listeners = new Map();
  return {id, value: '', textContent: '', hidden: false, open: false, checked: false, required: false, children: [], attributes: {}, dataset: {},
    addEventListener(type, run) { listeners.set(type, [...(listeners.get(type) || []), run]); },
    async fire(type) { for (const run of listeners.get(type) || []) await run({preventDefault() {}}); },
    replaceChildren(...items) { this.children = items; }, append(...items) { this.children.push(...items); },
    setAttribute(name, value) { this.attributes[name] = value; }, scrollIntoView() {}, focus() {}, before() {},
    words() { return [this.textContent, ...this.children.flatMap(item => item.words())].filter(Boolean); }};
}
const el = id => { if (!elements.has(id)) elements.set(id, make(id)); return elements.get(id); };
const node = (tag, cls, text) => Object.assign(make(tag), {tag, textContent: text || ''});
const button = (key, run) => Object.assign(node('button', '', key), {run});
const label = (key, values) => values ? key + ':' + JSON.stringify(values) : key;
const calls = [], failed = [], copied = [], opened = [];
let answers = {}, home = {running: false, waiting: false};
const task = async (action, fields = {}) => {
  calls.push([action, fields]);
  const answer = answers[action];
  if (answer instanceof Error) throw answer;
  return answer || {};
};
const work = async (area, run) => { try { await run(); } catch (error) { failed.push(error.code); } page.render(); };
const questions = [];
globalThis.window = {confirm: words => { questions.push(words); return true; }};
""" + source + r"""
const part = name => el('homeexit-' + name);
const page = createHomeExitPage({el, label, node, button, write: (item, text) => { item.textContent = text; },
  picture: (svg, alt) => node('img', '', svg), tools: () => ({homeexit: home}), task, look: work, work, notice() {},
  copy: (area, text) => copied.push(text), openSection: id => opened.push(id), moment: stamp => 'at ' + stamp, size: bytes => bytes + ' B'});
const press = (box, key) => {
  const found = [];
  const walk = item => { if (item.run && item.textContent === key) found.push(item); item.children.forEach(walk); };
  walk(box);
  return found[0].run();
};
const said = () => part('verdict').words().join('\n');

"""


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class Window(unittest.TestCase):
    """What the panel says, asks for and forgets."""

    def test_the_way_in_the_window(self):
        web_support.node_ok(stage() + r"""
(async () => {
  const panel = el('homeexit');
  answers['homeexit.saved'] = {devices: [], forwarded: false, autostart: false, host: null};
  panel.open = true;
  await panel.fire('toggle');
  // Nothing is offered before the check has answered.
  assert.deepEqual([part('verdict').hidden, part('form').hidden, part('live').hidden, part('name').value], [true, true, true, 'devices.aPhone']);

  // A home behind the address of the provider: the reason, what else works, and no switch that can only fail.
  answers['homeexit.check'] = {state: 'no', why: 'shared', ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('check').fire('click');
  assert.ok(said().includes('homeexit.s.no') && said().includes('homeexit.why.shared') && said().includes('homeexit.do.provider') && said().includes('homeexit.do.other'));
  assert.equal(part('form').hidden, true);
  press(part('verdict'), 'ways.w.own');
  assert.deepEqual(opened, ['buy']);

  // A silent router: the numbers for a rule by hand, and the box is a condition.
  answers['homeexit.check'] = {state: 'by_hand', why: null, ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('check').fire('click');
  assert.ok(said().includes('homeexit.do.forward:{"port":8443,"computer":"192.168.7.5"}') && said().includes('homeexit.do.compare:{"address":"9.9.9.7"}'));
  assert.deepEqual([part('form').hidden, part('myself-box').hidden, part('myself').required], [false, false, true]);

  // The router opens the port: no box, and nothing starts before the review.
  answers['homeexit.check'] = {state: 'ready', why: null, ipv6: true, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  part('myself').checked = true;
  await part('check').fire('click');
  assert.deepEqual([part('form').hidden, part('myself-box').hidden, part('myself').required], [false, true, false]);
  answers['homeexit.preview'] = {confirm: 'token', router: ['443/tcp'], computer: ['50000/tcp'], devices: ['My phone']};
  part('name').value = 'My phone';
  part('host').value = ' home.example.org ';
  await part('form').fire('submit');
  assert.deepEqual(calls.at(-1), ['homeexit.preview', {name: 'My phone', title: 'homeexit.place', forwarded: false, autostart: false, host: 'home.example.org'}]);
  assert.deepEqual([part('review').hidden, calls.some(([action]) => action === 'homeexit.start')], [false, false]);
  assert.ok(part('ports').textContent.includes('\u206650000/tcp\u2069') && part('ports').textContent.includes('\u2066443/tcp\u2069'));

  // A start that fails because of the network is explained by a new check.
  answers['homeexit.start'] = Object.assign(new Error(), {code: 'carrier_nat'});
  answers['homeexit.check'] = {state: 'no', why: 'private', ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('start').fire('click');
  assert.deepEqual(failed, ['carrier_nat']);
  // Double NAT: shows the port/computer to forward and requires ticking the manual checkbox when no IPv6.
  answers['homeexit.check'] = {state: 'no', why: 'private', ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('check').fire('click');
  assert.ok(said().includes('homeexit.why.private') && said().includes('homeexit.do.bridge') && said().includes('homeexit.do.forward:{"port":8443,"computer":"192.168.7.5"}'));
  assert.deepEqual([part('review').hidden, part('myself-box').hidden, part('myself').required, part('form').hidden], [true, false, true, false]);

  // The router does not say what stands in front of it: both reasons, and the numbers for somebody with two routers.
  answers['homeexit.check'] = {state: 'no', why: 'behind', ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('check').fire('click');
  assert.ok(said().includes('homeexit.why.behind') && said().includes('homeexit.do.behind') && said().includes('homeexit.do.forward:{"port":8443,"computer":"192.168.7.5"}'));
  assert.deepEqual([part('myself-box').hidden, part('myself').required, part('form').hidden], [false, true, false]);

  // Started: the code is on the page although the state is still an old one.
  answers['homeexit.preview'].confirm = 'second';
  await part('form').fire('submit');
  answers['homeexit.start'] = {code: {device: 'g1', name: 'My phone', link: 'vless://one', invite: 'vless://one\nhysteria2://two', qr_svg: '<svg>'}};
  await part('start').fire('click');
  assert.deepEqual(calls.at(-1), ['homeexit.start', {confirm: 'second'}]);
  assert.equal(part('code').hidden, false);
  press(part('code'), 'help.copy');
  assert.deepEqual(copied, ['vless://one\nhysteria2://two']);

  const phone = {id: 'g1', name: 'My phone', online: false, used: 0, seen: null, away: false, outdated: false};
  home = {running: true, waiting: false, phase: 'running', online: 0, vpn: false, only_ipv6: false, away: false, devices: [phone]};
  page.render();
  assert.deepEqual([part('setup').hidden, part('live').hidden, part('code').hidden, part('now').textContent], [true, false, false, 'homeexit.on:{"count":0}']);
  assert.deepEqual(part('notes').words(), ['homeexit.notAway']);
  assert.ok(part('list').words().includes('homeexit.never'));
  home = {...home, online: 1, away: true, vpn: true, devices: [{...phone, online: true, used: 7}, {...phone, id: 'g2', name: 'Laptop', seen: 5}]};
  page.render();
  assert.deepEqual(part('notes').words(), ['homeexit.vpnOn', 'homeexit.away']);
  assert.ok(part('list').words().includes('homeexit.online · 7 B') && part('list').words().includes('homeexit.seen:{"time":"at 5"}'));

  // Clicking Show QR code while state still has outdated=true keeps the fresh code visible and re-translates on language switch.
  home = {...home, devices: [{...phone, outdated: true}]};
  page.render();
  assert.deepEqual([part('code').hidden, part('list').words().includes('help.outdated')], [true, true]);
  answers['homeexit.code'] = {...answers['homeexit.start'].code, link: 'vless://new'};
  await press(part('list'), 'phone.show');
  assert.equal(part('code').hidden, false);
  page.render();
  assert.equal(part('code').hidden, false);
  lang = 'ru';
  page.render();
  assert.equal(part('code').hidden, false);
  lang = 'en';
  home = {...home, devices: [phone]};
  page.render();
  assert.equal(part('code').hidden, false);
  home = {...home, devices: [{...phone, outdated: true}]};
  page.render();
  assert.equal(part('code').hidden, true);
  home = {...home, devices: [phone]};
  page.render();
  await press(part('list'), 'phone.show');
  assert.deepEqual([calls.at(-1), part('code').hidden], [['homeexit.code', {device: 'g1'}], false]);
  await press(part('list'), 'devices.remove');
  assert.deepEqual([calls.at(-1), part('code').hidden], [['homeexit.remove', {device: 'g1'}], true]);

  // Off, and the devices keep their codes for the next time.
  answers['homeexit.saved'] = {devices: ['My phone'], forwarded: false, autostart: true, host: null};
  home = {running: false, waiting: false};
  await part('stop').fire('click');
  assert.ok(calls.some(([action]) => action === 'homeexit.stop'));
  assert.deepEqual([part('setup').hidden, part('live').hidden, part('form').hidden, part('name-box').hidden, part('auto').checked], [false, true, false, true, true]);
  // Returning user whose check says no/vpn must not see the setup form.
  answers['homeexit.check'] = {state: 'no', why: 'shared', ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('check').fire('click');
  assert.equal(part('form').hidden, true);
  answers['homeexit.check'] = {state: 'vpn', why: null, ipv6: false, port: 8443, computer: '192.168.7.5', address: null};
  await part('check').fire('click');
  assert.equal(part('form').hidden, true);
  home = {running: false, waiting: true};
  page.render();
  assert.deepEqual([part('live').hidden, part('add').hidden, part('now').textContent], [false, true, 'homeexit.waiting']);
  lang = 'zh';
  page.render();
  assert.equal(part('guide').href, 'https://proxyworkbench.com/start/home-exit.zh-CN.html');
})().catch(error => { console.error(error); process.exit(1); });
""")
