"""Family actions in disposable profiles. No core, router or system proxy."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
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
from tests.unblock.service import test_unblock_service as fixture
from tests.unblock.sharing.test_unblock_share import reality, vmess


def item(host='first.example.org', public=False):
    return replace(links.parse_link(fixture.link('PrivateLabel', host=host)),
                   source='public' if public else 'personal')


class Links(unittest.TestCase):
    def test_one_standard_link_for_the_existing_importers_and_qr(self):
        plan = server.create_plan('relay.example.org', cover='cover.example.org')
        for node in (item(), reality(), vmess(), *server.client_nodes(plan)):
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

    async def _noop(self):
        pass

    def test_report_contains_only_closed_categories_and_counts(self):
        self.service.save_nodes([item()])
        self.service.store.record([dict(node=item(), delay=60)], network='test')
        hostile = dict(phase='10.1.1.1', code='ss://private', reason='someone.example.org', current={'name': 'name'})
        with patch.object(self.service.connection, 'view', return_value=hostile):
            self.assertEqual(self.ok('family.report'), dict(ok=True, phase='unknown', issue='other',
                                                          enabled=1, checked=1, passed=1))
            hostile.update(phase='blocked', code='auth')
            self.assertEqual(self.ok('family.report')['issue'], 'login')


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
