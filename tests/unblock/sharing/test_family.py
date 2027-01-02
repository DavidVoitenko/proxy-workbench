"""Family actions in disposable profiles. No core, router or system proxy."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import lan
from proxy_workbench.unblock.nodes import links
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import server
from proxy_workbench.unblock.service.tools import Tool
from proxy_workbench.unblock.sharing import family_lan, family_links, friend, share, share_page
from tests.support import web_support
from tests.unblock.service import test_unblock_service as fixture
from tests.unblock.sharing.test_unblock_share import reality, vmess


def item(host='first.example.org', public=False):
    return replace(links.parse_link(fixture.link('PrivateLabel', host=host)),
                   source='public' if public else 'personal')


class Links(unittest.TestCase):
    def test_one_standard_link_for_the_existing_importers_and_qr(self):
        plan = server.create_plan('relay.example.org', cover='cover.example.org')
        trojan = links.parse_link('trojan://secret@trojan.example.org:443?sni=trojan.example.org#PrivateLabel')
        tuic = links.parse_link(
            'tuic://11111111-2222-3333-4444-555555555555:secret@tuic.example.org:443'
            '?sni=tuic.example.org&alpn=h3&congestion_control=bbr#PrivateLabel'
        )
        for node in (item(), reality(), vmess(), trojan, tuic, *server.client_nodes(plan)):
            with self.subTest(kind=node.kind):
                result = family_links.delivery(node)
                text = result['link']
                self.assertNotIn('PrivateLabel', text)
                self.assertEqual(family_links.decode(text), links.parse_link(links.to_link(node)))
                self.assertEqual(links.parse_link(text), family_links.decode(text))
                self.assertEqual(result['qr_svg'], share.qr_svg(text))

    def test_rejects_damage_lists_plaintext_and_local_addresses(self):
        link = family_links.encode(item())
        for text in (link[:-1], link.replace('first', 'second'), link + '\n' + link, link + '?extra',
                     'https://example.org/feed', 'ss://' + 'X' * 2048, 'ss://\ud800', 5, None,
                     family_links.encode(item(public=True))):
            with self.assertRaises(UnblockError):
                family_links.decode(text)
        for node in (item('localhost'), item('127.1'), item('192.168.3.2'), item('10.0.0.2'),
                     item('home.local'), reality(skip_cert_verify=True), item().replace(cipher='none'),
                     item().replace(password='x' * 2048)):
            with self.assertRaises(UnblockError):
                family_links.encode(node)


class Actions(fixture.Case):
    def setUp(self):
        super().setUp()
        self.service.network = lambda: 'test'
        self.service.core = lambda: dict(installed=True)

    def test_preview_consent_undo_and_unchanged_old_settings(self):
        old = item('old.example.org')
        self.service.save_nodes([old])
        self.service.store.enable(old, enabled=False)
        self.service.private.set(options={'hide_address': True, 'shield': 'two', 'kill_switch': True})
        before = self.service.options()
        self.assertNotIn('family', self.ok('state')['tools'])
        source = family_links.encode(item())
        shown = self.ok('family.preview', text=source)
        self.assertEqual(shown['servers'], [dict(server=item().server, port=443, kind='ss')])
        self.assertNotIn('ss://', json.dumps(shown))
        self.assertEqual(self.service.store.nodes(enabled=None), (old,))
        self.assertFalse(self.act('family.apply', confirm='wrong')['ok'])
        applied = self.ok('family.apply', confirm=shown['confirm'])
        self.assertFalse(self.act('family.apply', confirm=shown['confirm'])['ok'])
        self.assertEqual(self.service.store.nodes(), (item(),))
        self.assertIsNone(self.ok('family.preview', text=source)['confirm'])
        self.assertIsNone(self.ok('family.preview', text=family_links.encode(old))['confirm'])
        self.assertEqual(self.ok('family.undo', confirm=applied['undo'])['removed'], 1)
        self.assertFalse(self.act('family.undo', confirm=applied['undo'])['ok'])
        self.assertEqual(self.service.store.nodes(enabled=None), (old,))
        self.assertFalse(self.service.store.nodes())
        self.assertEqual(self.service.options(), before)
        self.assertEqual((self.adapter.writes, self.sessions), ([], []))

    def test_undo_never_deletes_a_later_reimport_or_changed_record(self):
        for changed in ('disable', 'replace'):
            source = family_links.encode(item())
            shown = self.ok('family.preview', text=source)
            undo = self.ok('family.apply', confirm=shown['confirm'])['undo']
            if changed == 'disable':
                self.service.store.enable(item(), enabled=False)
            else:
                self.service.store.remove(item())
                self.service.store.add_text(source)
            self.assertEqual(self.act('family.undo', confirm=undo)['code'], 'review_changed')
            self.assertEqual(self.service.store.nodes(enabled=None), (item(),))
            self.service.store.remove(item())

    def test_no_promotion_no_old_preview_no_capacity_eviction(self):
        self.service.store.save_public([item(public=True)])
        self.assertFalse(self.ok('family.preview', text=family_links.encode(item()))['confirm'])
        other = family_links.encode(item('other.example.org'))
        confirm = self.ok('family.preview', text=other)['confirm']
        with patch('proxy_workbench.unblock.sharing.family_actions.MAX_NODES', 1):
            self.assertEqual(self.act('family.apply', confirm=confirm)['code'], 'too_many_nodes')
        confirm = self.ok('family.preview', text=other)['confirm']
        self.service.store.add_text(other)
        self.assertEqual(self.act('family.apply', confirm=confirm)['code'], 'review_changed')
        self.assertEqual(len(self.service.store.nodes(source='public')), 1)

    def test_send_only_one_own_server_with_consent_and_no_shield_conflict(self):
        self.service.save_nodes([item()])
        other = item('other.example.org', True)
        self.service.store.save_public([other])
        self.assertFalse(self.act('family.link', id=other.key[:16], consent=True)['ok'])
        ident = item().key[:16]
        self.assertFalse(self.act('family.link', id=ident)['ok'])
        with patch.object(self.service.shield, 'unseen', return_value=[]):
            self.assertEqual(self.act('family.link', id=ident, consent=True)['code'], 'shield_on')
        reply = self.ok('family.link', id=ident, consent=True)
        self.assertEqual(family_links.decode(reply['link']), item())
        self.assertNotIn(reply['link'], json.dumps(self.ok('state')))

    def test_guest_invitation_limits_and_new_address_use_the_existing_account(self):
        sharing = self.service.friend()
        ident = sharing.add_guest('First', friend.Limits(mbit=8))
        other = sharing.add_guest('Other')
        sharing.settings = friend.Settings()
        sharing.plan = server.create_plan('old.example.org', users=[ident, other], cover='cover.example.org')
        # No listener. Only the running flag and phase stand in for the router.
        self.enterContext(patch.object(sharing, 'state', side_effect=lambda: dict(
            sharing._view(), phase='running', running=True)))
        self.service.tools['sharing'] = Tool(sharing.state, self._noop)
        self.addCleanup(self.service.tools.pop, 'sharing', None)
        first = self.ok('family.link', guest=ident, consent=True)
        old = family_links.decode(first['link'])
        self.assertEqual(old, server.client_nodes(sharing.plan, ident)[0])
        settings = dict(guest=ident, days=4, mb=250, devices=3)
        self.assertFalse(self.act('family.limits', **settings)['ok'])
        self.assertFalse(self.act('family.limits', **dict(settings, devices=0), consent=True)['ok'])
        self.ok('family.limits', **settings, consent=True)
        sharing.plan = replace(sharing.plan, address='next.example.org')
        self.assertTrue(sharing.state()['guests'][0]['invite_outdated'])
        new = self.ok('family.link', guest=ident, consent=True)
        self.assertEqual(new['limits'], dict(days=4, mb_per_day=250, devices=3, mbit=8))
        self.assertEqual(family_links.decode(new['link']), old.replace(server='next.example.org'))
        self.assertFalse(sharing.state()['guests'][0]['invite_outdated'])
        self.assertEqual(sharing.guests[other]['limits'], friend.Limits())
        sharing.revoke(ident)
        self.assertFalse(self.act('family.link', guest=ident, consent=True)['ok'])

    def test_guest_action_reads_and_recovers_expired_guest_without_secret(self):
        self.assertEqual(self.act('family.guest', guest='missing')['code'], 'not_running')
        sharing = self.service.friend()
        sharing.settings = friend.Settings()
        ident = sharing.add_guest('Expired', friend.Limits(mb_per_day=500, days=1, devices=2, mbit=6))
        sharing.plan = server.create_plan('old.example.org', users=[ident], cover='cover.example.org')
        sharing.guests[ident]['expires'] = int(sharing.clock()) - 10
        self.enterContext(patch.object(sharing, 'state', side_effect=lambda: dict(
            sharing._view(), phase='running', running=True)))
        self.service.tools['sharing'] = Tool(sharing.state, self._noop)
        self.addCleanup(self.service.tools.pop, 'sharing', None)
        self.assertEqual(self.act('family.guest', guest='missing')['code'], 'guest_not_found')
        self.assertEqual(self.act('family.link', guest=ident, consent=True)['code'], 'expired')
        info = self.ok('family.guest', guest=ident)
        self.assertEqual(info['status'], 'expired')
        self.assertEqual(info['limits'], dict(days=1, mb_per_day=500, devices=2, mbit=6))
        self.assertNotIn('link', info)
        self.assertNotIn('vless://', json.dumps(info))
        self.ok('family.limits', guest=ident, mb=750, days=7, devices=3, consent=True)
        refreshed = self.ok('family.guest', guest=ident)
        self.assertEqual(refreshed['status'], 'active')
        self.assertEqual(refreshed['limits'], dict(days=7, mb_per_day=750, devices=3, mbit=6))
        self.assertTrue(self.act('family.link', guest=ident, consent=True)['ok'])

    def test_undo_guards_stop_first_in_use_and_none_names(self):
        source = family_links.encode(item())
        shown = self.ok('family.preview', text=source)
        undo = self.ok('family.apply', confirm=shown['confirm'])['undo']
        key = item().key[:16]
        with patch.object(self.service.connection, 'view', return_value=dict(phase='paused')):
            self.assertEqual(self.ok('family.report')['phase'], 'paused')
        with patch.object(self.service.connection, 'view', return_value=dict(phase='connected')):
            self.assertEqual(self.act('family.undo', confirm=undo)['code'], 'stop_first')
        for patch_fields in (dict(selected=key), dict(names={key: 'Saved'})):
            self.service.private.set(**patch_fields)
            self.assertEqual(self.act('family.undo', confirm=undo)['code'], 'in_use')
            self.service.private.set(selected=None, names=None)
        with patch.object(self.service, 'options', return_value=dict(self.service.options(), chain=[key])):
            self.assertEqual(self.act('family.undo', confirm=undo)['code'], 'in_use')
        self.service.private.set(names=None)
        # Error checks must not burn the single-use confirmation token.
        self.assertEqual(self.ok('family.undo', confirm=undo)['removed'], 1)

    async def _noop(self):
        pass

    def test_report_contains_only_closed_categories_and_counts(self):
        self.service.save_nodes([item()])
        self.service.store.record([dict(node=item(), delay=60)], network='test')
        hostile = dict(phase='10.1.1.1', code='ss://private', reason='someone.example.org', current={'name': 'name'})
        with patch.object(self.service.connection, 'view', return_value=hostile):
            self.assertEqual(self.ok('family.report'), dict(ok=True, phase='unknown', issue='other',
                                                          enabled=1, checked=1, passed=1))
            for code, expected in (('auth', 'login'), ('offline', 'offline'), ('dns_failed', 'sites'),
                                   ('timeout', 'server'), (None, 'none')):
                hostile.update(phase='blocked', code=code)
                self.assertEqual(self.ok('family.report')['issue'], expected)
        self.service.core = lambda: dict(installed=False)
        self.assertEqual(self.ok('family.report')['issue'], 'core')
        self.service.core = lambda: dict(installed=True)
        self.service.store.remove(item())
        with patch.object(self.service.connection, 'view', return_value=dict(phase='stopped', code=None)):
            self.assertEqual(self.ok('family.report')['issue'], 'empty')


class Home(fixture.Case):
    def setUp(self):
        super().setUp()
        self.service.network = lambda: 'test'
        self.place = ('127.0.0.1', lan.Interface('en0', '127.0.0.0/24', (1,)))
        self.inventory = self.enterContext(patch.object(lan, 'interfaces', return_value=dict([self.place])))
        self.peer = self.make_peer()
        self.good = item(public=True)
        self.service.store.save_public([self.good])
        self.service.store.record([dict(node=self.good, delay=1)], network='test')

    def make_peer(self):
        from proxy_workbench.unblock.service.service import Service
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        peer = Service(data, manager=self.manager())
        peer.network = lambda: 'test'
        peer.guard.known = ()
        self.addCleanup(peer.close)
        return peer

    def setup_pair(self):
        self.enterContext(patch.object(family_lan, '_place', return_value=self.place))
        self.enterContext(patch.object(share_page, '_is_home', side_effect=lambda host: host == self.place[0]))
        for service in (self.peer, self.service):
            service.private.set(options=dict(allow_public=True))

    def get(self, code, consent=True):
        return self.peer.act(dict(action='family.receive', consent=consent, code=code))

    def test_subnet_and_code_checked_before_any_connection(self):
        self.inventory.return_value = {'192.168.7.3': lan.Interface('en0', '192.168.7.0/24', ())}
        with patch.object(family_lan.handoff_page, 'network_state', return_value={'kind': 'unknown'}):
            self.assertEqual(family_lan._place('192.168.7.2')[0], '192.168.7.3')
            for host in ('192.168.8.2', '192.168.7.3', '192.168.7.255', '127.0.0.1'):
                with self.assertRaises(UnblockError):
                    family_lan._place(host)
        with patch.object(family_lan.handoff_page, 'network_state', return_value={'kind': 'public'}):
            with self.assertRaises(UnblockError):
                family_lan._place()
        self.peer.private.set(options=dict(allow_public=True))
        with patch.object(asyncio, 'open_connection') as connect:
            for code in ('bogus', '1' * 8192, 'PW1-' + 'A' * 66):
                self.assertFalse(self.get(code)['ok'])
            connect.assert_not_called()

    def test_both_consents_pin_one_delivery_and_undo_preserve_public_origin(self):
        self.assertFalse(self.act('family.offer', consent=True)['ok'])
        self.setup_pair()
        self.assertFalse(self.act('family.offer')['ok'])
        self.assertNotIn('family', self.service.tools)
        self.service.save_nodes([item('mine.example.org')])
        self.service.store.record([dict(node=item('mine.example.org'), delay=1)], network='test')
        self.service.store.save_public([item('unchecked.example.org', True)], replace=False)
        offered = self.ok('family.offer', consent=True)
        code = offered['pairing']
        self.assertEqual(offered['count'], 1)
        self.assertNotIn(code, json.dumps(self.ok('state')))
        self.assertFalse(self.get(code, consent=False)['ok'])
        altered = code[:20] + ('B' if code[20] == 'A' else 'A') + code[21:]
        self.assertEqual(self.get(altered)['code'], 'fingerprint_mismatch')
        shown = self.get(code)
        self.assertTrue(shown['ok'], shown)
        self.assertTrue(shown['public'])
        self.assertEqual(shown['servers'], [dict(server=self.good.server, port=443, kind='ss')])
        self.assertFalse(self.peer.store.nodes())
        self.assertFalse(self.get(code)['ok'])
        applied = self.peer.act(dict(action='family.apply', confirm=shown['confirm']))
        self.assertTrue(applied['ok'], applied)
        self.assertEqual(self.peer.store.nodes(source='public'), (self.good,))
        self.assertFalse(self.peer.store.nodes(source='personal'))
        self.assertTrue(self.peer.act(dict(action='family.undo', confirm=applied['undo']))['ok'])
        self.assertFalse(self.peer.store.unwanted())
        self.assertFalse(self.peer.store.nodes())

    def test_stop_and_protection_win(self):
        self.setup_pair()
        code = self.ok('family.offer', consent=True)['pairing']
        self.ok('family.stop')
        self.assertNotIn('family', self.service.tools)
        self.assertFalse(self.get(code)['ok'])
        for option in ({'kill_switch': True}, {'hide_address': True}, {'shield': 'two'}, {'shield': 'tor'}):
            self.service.private.set(options=dict(allow_public=True, **option))
            self.assertEqual(self.act('family.offer', consent=True)['code'], 'shield_on')
        self.assertFalse(self.sessions or self.adapter.writes)

    def test_only_recent_successful_finds(self):
        with patch.object(family_lan.time, 'time', return_value=time.time() + 86401):
            with self.assertRaises(UnblockError):
                family_lan._finds(self.service)
        self.service.store.record([dict(node=self.good, code='timeout')], network='test')
        with self.assertRaises(UnblockError):
            family_lan._finds(self.service)

    def test_max_finds_transfer_over_4kb(self):
        self.setup_pair()
        padding = 'x' * 500
        batch = [links.parse_link(fixture.link('P', host=f'node-{i}.example.org')).replace(password=padding)
                 for i in range(family_lan.MAX_FINDS)]
        batch = [replace(node, source='public') for node in batch]
        self.service.store.save_public(batch, replace=True)
        self.service.store.record([dict(node=node, delay=1) for node in batch], network='test')
        offered = self.ok('family.offer', consent=True)
        self.assertEqual(offered['count'], family_lan.MAX_FINDS)
        shown = self.get(offered['pairing'])
        self.assertTrue(shown['ok'], shown)
        self.assertEqual(len(shown['servers']), family_lan.MAX_FINDS)

    def test_receive_enforces_protection_and_public_consent_and_rejects_bad_reply(self):
        self.setup_pair()
        self.peer.private.set(options=dict(allow_public=False))
        code = self.ok('family.offer', consent=True)['pairing']
        self.assertEqual(self.get(code)['code'], 'public_nodes_need_consent')
        for option in ({'shield': 'sealed'}, {'chain': ['a' * 16]}):
            self.peer.private.set(options=dict(allow_public=True, **option))
            self.assertEqual(self.get(code)['code'], 'shield_on')
            self.service.private.set(options=dict(allow_public=True, **option))
            self.assertEqual(self.act('family.offer', consent=True)['code'], 'shield_on')
            self.service.private.set(options=dict(allow_public=True))
        self.peer.private.set(options=dict(allow_public=True))
        self.ok('family.stop')
        with patch.object(family_lan, '_fetch', side_effect=ValueError('bad json')):
            self.assertEqual(self.get(code)['code'], 'invalid_reply')


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class FamilyUi(unittest.TestCase):
    def test_ui_guest_limits_report_apply_undo_lan_and_errors(self):
        folder = Path(__file__).resolve().parents[3] / 'frontend' / 'app'
        source = ''.join((folder / name).read_text(encoding='utf-8') for name in ('meeting.js', 'family.js'))
        web_support.node_ok(r"""
const assert = require('node:assert/strict');
let lang = 'en';
const wordsNow = () => lang;
const elements = new Map();
function makeEl(id) {
  const listeners = new Map();
  const node = {
    id, value: '', textContent: '', hidden: false, open: false, disabled: false, files: [], children: [], dataset: {}, setAttribute() {}, dispatchEvent(event) { this.dispatch(event.type); },
    addEventListener(type, fn) { listeners.set(type, [...(listeners.get(type) || []), fn]); },
    dispatch(type, extra = {}) {
      const event = {preventDefault() {}, ...extra};
      for (const fn of listeners.get(type) || []) fn(event);
    },
    replaceChildren(...items) { this.children = items; },
    append(...items) { this.children.push(...items); },
    prepend(...items) { this.children.unshift(...items); },
    matches(sel) { return sel === ':empty' ? this.children.length === 0 && !this.textContent : false; },
    scrollIntoView() {},
    after() {}, before() {},
    querySelector() { return makeEl('sub-' + id); }
  };
  return node;
}
const el = id => { if (!elements.has(id)) elements.set(id, makeEl(id)); return elements.get(id); };
const node = (tag, cls, text) => {
  const item = makeEl(tag);
  item.tag = tag; item.cls = cls; item.textContent = text || '';
  return item;
};
const button = (key, run, cls) => {
  const item = node('button', cls, key);
  item.onClick = run;
  return item;
};
const calls = [], notices = [], copies = [], saved = [];
let guestStatus = 'expired', limitsCalls = 0, nextError = null, saved_nodes = [], meets = [], because = 'home_away';
const task = async (action, args = {}) => {
  calls.push([action, args]);
  if (nextError) { const err = nextError; nextError = null; throw err; }
  if (action === 'family.guest') {
    return {limits: {mb_per_day: limitsCalls ? 900 : 500, days: limitsCalls ? 7 : 1, devices: 2}, expires: 1800000000, status: guestStatus, outdated: false, undo: limitsCalls === 1};
  }
  if (action === 'family.limits') { limitsCalls++; guestStatus = 'active'; return {}; }
  if (action === 'family.restore') { limitsCalls = 0; return {}; }
  if (action === 'family.homes') return {homes: meets};
  if (action === 'family.why') return {state: because, host: 'realm.hy2.io'};
  if (action === 'family.report') return {phase: 'blocked', issue: 'server', enabled: 2, checked: 2, passed: 0};
  if (action === 'family.preview' && args.text.startsWith('PWADDR1-')) return {servers: [{kind: 'vless', server: 'next.example.org', port: 443}], skipped: 0, public: false, confirm: 'tok-move', move: {old: ['old.example.org'], new: 'next.example.org:443', at: 5}};
  if (action === 'family.address') return {text: 'PWADDR1-ALL', guests: 2, left: 0, qr_svg: '<svg></svg>'};
  if (action === 'family.members') { membersRunning = true; return {url: 'https://192.168.1.2:4000/#CODE', qr_svg: '<svg></svg>', address: 'https://192.168.1.2:4000', code: 'CODE'}; }
  if (action === 'family.members_stop') membersRunning = false;
  if (action === 'family.preview') return {servers: [{kind: 'vless', server: 'a.example.org', port: 443}], skipped: 0, public: false, confirm: 'tok-apply'};
  if (action === 'family.apply') return {added: 1, undo: 'tok-undo'};
  if (action === 'family.undo') return {removed: 1};
  if (action === 'family.offer') return {pairing: 'PW1-TEST', count: 1, qr_svg: '<svg></svg>'};
  return {};
};
const thrown = [];
const work = async (area, fn) => { try { await fn(); } catch (error) { thrown.push(error.code); } };
const notice = (area, payload) => notices.push(payload);
const copy = (area, text) => copies.push(text);
const saveFile = payload => saved.push(payload);
const label = (key, values) => values ? key + ':' + JSON.stringify(values) : key;
let lanRunning = false, membersRunning = false;
const tools = () => ({
  sharing: {list: [{id: 'g1', name: 'Alex', outdated: false}]},
  family: {running: lanRunning, seconds: 250, count: 1}, members: {running: membersRunning}
});
globalThis.Option = class { constructor(text, value) { this.text = text; this.value = value; } };
globalThis.window = { confirm: () => true };
""" + source + r"""
const page = createFamilyPage({
  el, label, node, button, picture: (svg, alt) => node('img', '', alt),
  nameOf: row => row.name, named: s => s, nodes: () => saved_nodes, tools, task, work,
  notice, copy, saveFile, openSection() {}, day: ts => '2027-01-01'
});
const flush = () => new Promise(resolve => setImmediate(resolve));

(async () => {
  // Open panel and send section, select expired guest: loads limits via family.guest without calling family.link.
  el('family').open = true;
  el('family-send').open = true;
  page.render();
  el('family-source').value = 'guest:g1';
  el('family-source').dispatch('change');
  await flush();
  assert.equal(calls.some(([a]) => a === 'family.link'), false);
  assert.equal(el('family-limits').hidden, false);
  assert.equal(el('family-mb').value, 500);
  assert.equal(el('family-until').hidden, false);

  // Submit new limits: sends consent, keeps limits open and refreshed.
  el('family-mb').value = '900'; el('family-days').value = '7'; el('family-devices').value = '2';
  el('family-limits').dispatch('submit');
  await flush();
  const lim = calls.find(([a]) => a === 'family.limits');
  assert.deepEqual(lim, ['family.limits', {guest: 'g1', mb: 900, days: 7, devices: 2, consent: true}]);
  assert.equal(el('family-limits').hidden, false);
  assert.equal(el('family-mb').value, 900);
  assert.equal(notices.at(-1).key, 'family.changedLimits');

  // Ask for help: renders report and wires copy + saveFile buttons.
  el('family-ask').dispatch('click');
  await flush();
  const row = el('family-report').children.at(-1);
  assert.equal(row.children.length, 3);
  row.children[0].onClick();
  row.children[1].onClick();
  assert.equal(copies.length, 1);
  assert.equal(saved[0].name, 'help-report.txt');
  assert.equal(saved[0].content, copies[0]);

  // Preview -> Apply -> Undo flow.
  el('family-text').value = 'vless://x@a.example.org:443';
  el('family-form').dispatch('submit');
  await flush();
  const reviewActions = el('family-review').children.at(-1);
  reviewActions.children[0].onClick();
  await flush();
  assert.equal(el('family-saved').hidden, false);
  el('family-undo').dispatch('click');
  await flush();
  assert.deepEqual(calls.find(([a]) => a === 'family.apply'), ['family.apply', {confirm: 'tok-apply'}]);
  assert.deepEqual(calls.find(([a]) => a === 'family.undo'), ['family.undo', {confirm: 'tok-undo'}]);
  assert.equal(el('family-saved').hidden, true);

  // Changed limits can be taken back.
  assert.equal(el('family-restore').hidden, false);
  el('family-restore').dispatch('click');
  await flush();
  assert.deepEqual(calls.find(([a]) => a === 'family.restore'), ['family.restore', {guest: 'g1'}]);
  assert.equal(el('family-mb').value, 500);
  assert.equal(el('family-restore').hidden, true);
  assert.equal(notices.at(-1).key, 'family.limitsUndone');

  // A message about a new address: other words, its own way back.
  el('family-text').value = 'PWADDR1-ALL';
  el('family-form').dispatch('submit');
  await flush();
  assert.match(el('family-review').children[0].textContent, /^family\.moveReview:.*next\.example\.org:443/);
  assert.equal(el('family-review').children.at(-1).children[0].textContent, 'family.moveApply');
  el('family-review').children.at(-1).children[0].onClick();
  await flush();
  assert.deepEqual([el('family-moved').hidden, el('family-saved').hidden], [false, true]);
  el('family-move-undo').dispatch('click');
  await flush();
  assert.deepEqual([el('family-moved').hidden, notices.at(-1).key], [true, 'family.moveUndone']);
  nextError = {code: 'plan_outdated'};
  el('family-text').value = 'PWADDR1-OLD';
  el('family-form').dispatch('submit');
  await flush();
  assert.equal(notices.at(-1).key, 'family.moveOld');

  // One message for all guests, and the page for a phone, which closes with the section.
  page.render();
  assert.equal(el('family-guests').hidden, false);
  el('family-move').dispatch('click');
  await flush();
  assert.deepEqual(calls.find(([a]) => a === 'family.address'), ['family.address', {consent: true}]);
  el('family-note').children[1].children[0].onClick();
  assert.equal(copies.at(-1), 'PWADDR1-ALL');
  el('family-members').dispatch('click');
  await flush();
  assert.equal(el('family-note').children.at(-1).textContent, 'https://192.168.1.2:4000 · CODE');
  assert.equal(el('family-note').children.at(-1).dir, 'ltr');
  assert.equal(el('family-members-stop').hidden, false);
  el('family-send').open = false;
  el('family-send').dispatch('toggle');
  await flush();
  assert.ok(calls.some(([a]) => a === 'family.members_stop'));
  assert.equal(el('family-note').hidden, true);

  // Stop works even when the window was reloaded while membersRunning is true.
  el('family-send').open = true;
  membersRunning = true;
  calls.length = 0;
  el('family-members-stop').dispatch('click');
  await flush();
  assert.ok(calls.some(([a]) => a === 'family.members_stop'));

  // A move message note stays visible when members stops elsewhere.
  el('family-move').dispatch('click');
  await flush();
  assert.equal(el('family-note').hidden, false);
  membersRunning = false;
  page.render();
  assert.equal(el('family-note').hidden, false);

  // nothing_to_share from family.address shows moveCount (not public noneFound).
  nextError = {code: 'nothing_to_share'};
  el('family-move').dispatch('click');
  await flush();
  assert.equal(notices.at(-1).key, 'family.moveCount');
  assert.deepEqual(notices.at(-1).values, {guests: 0, left: 1});

  // nothing_to_restore hides the restore button and rethrows confirm_expired for the shell.
  el('family-restore').hidden = false;
  nextError = {code: 'nothing_to_restore'};
  el('family-restore').dispatch('click');
  await flush();
  assert.equal(el('family-restore').hidden, true);
  assert.equal(thrown.at(-1), 'confirm_expired');

  // not_encrypted maps to badLink.
  nextError = {code: 'not_encrypted'};
  el('family-text').value = 'http://plain';
  el('family-form').dispatch('submit');
  await flush();
  assert.equal(notices.at(-1).key, 'family.badLink');

  // Closing panel during active LAN offer sends family.stop.
  el('family').open = true;
  el('family-lan').open = true;
  lanRunning = true;
  el('family-offer').dispatch('click');
  await flush();
  assert.equal(el('family-code-qr').children.length, 1);
  el('family').open = false;
  el('family').dispatch('toggle');
  await flush();
  assert.ok(calls.some(([a]) => a === 'family.stop'));

  // A home that is reached through a meeting point says why it does not answer. Without one there is no such part.
  assert.equal(el('family-homes').hidden, true);
  saved_nodes = [{id: 'n1', name: 'Home', kind: 'hysteria2', enabled: true, source: 'personal'}, {id: 'n2', name: 'Other', kind: 'vless', enabled: true, source: 'personal'}];
  meets = ['n1'];
  el('family').open = true;
  el('family').dispatch('toggle');
  await flush();
  assert.deepEqual([el('family-homes').hidden, el('family-home').children.map(item => item.value)], [false, ['n1']]);
  el('family-home').value = 'n1';
  el('family-why').dispatch('submit');
  await flush();
  assert.deepEqual(calls.at(-1), ['family.why', {id: 'n1'}]);
  assert.deepEqual([el('family-because').hidden, el('family-because').textContent], [false, 'err.homeAway']);
  because = 'ready';
  el('family-why').dispatch('submit');
  await flush();
  assert.equal(el('family-because').textContent, 'family.whyReady');
  because = 'same_address';
  el('family-why').dispatch('submit');
  await flush();
  assert.equal(el('family-because').textContent, 'family.whySame');
  page.render();
  assert.equal(el('family-because').hidden, false);
})().catch(err => { console.error(err); process.exit(1); });
""")
