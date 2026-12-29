"""One signed message moves a shared server for all its members. No network, router or core."""
import base64
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import time
import unittest

from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.servers import server
from proxy_workbench.unblock.service.tools import Tool
from proxy_workbench.unblock.sharing import family_address, friend
from tests.unblock.service import test_unblock_service as fixture

ROOT = Path(__file__).resolve().parents[3]
PHONE = ROOT / 'native' / 'android-vpn' / 'tests' / 'desktop' / 'family.json'


def shared(*names):
    return server.create_plan('old.example.org', users=list(names), cover='cover.example.org')


class Message(unittest.TestCase):
    def setUp(self):
        self.plan = shared('a', 'b', 'gone')
        self.moved = replace(self.plan, address='next.example.org', port=8443, hysteria_port=8444)
        self.nodes = server.client_nodes(self.plan, 'a')

    def refused(self, code, text, nodes=None):
        with self.assertRaises(UnblockError) as caught:
            family_address.read(text, self.nodes if nodes is None else nodes)
        self.assertEqual(caught.exception.code, code)

    def test_one_message_opens_for_every_member_and_for_nobody_else(self):
        text = family_address.write(self.moved, {'a', 'b'}, now=1798000000)
        self.assertLess(len(text), 2048)
        for name in ('a', 'b'):
            nodes = server.client_nodes(self.plan, name)
            change = family_address.read(f'Hello! {text} See you.', nodes)
            self.assertEqual((change.place, change.at), ('next.example.org:8443', 1798000000))
            self.assertEqual([(old.server, new.server, new.port) for old, new in change.pairs],
                             [('old.example.org', 'next.example.org', 8443), ('old.example.org', 'next.example.org', 8444)])
            for old, new in change.pairs:       # Keys, camouflage and names stay as they were.
                self.assertEqual({**new.options, 'server': old.server, 'port': old.port}, old.options)
            self.assertFalse(family_address.read(text, [new for _, new in change.pairs]).pairs)
        self.refused('server_not_found', text, server.client_nodes(self.plan, 'gone'))      # Signed, and closed for them.
        self.refused('server_not_found', text, server.client_nodes(shared('a'), 'a'))
        self.refused('server_not_found', text, [])

    def test_nothing_private_can_be_read_in_it(self):
        text = family_address.write(self.moved, {'a', 'b'})
        raw = base64.urlsafe_b64decode(text.removeprefix('PWADDR1-') + '==')
        for secret in ('next.example.org', *(user.uuid for user in self.plan.users), 'hysteria'):
            self.assertNotIn(secret.encode(), raw)
        self.assertEqual(raw[16], 4)            # Two members, and two empty places that look the same.

    def test_a_changed_message_and_another_signature_are_refused(self):
        text = family_address.write(self.moved, {'a', 'b'})
        for place in (40, len(text) // 2, len(text) - 20):
            self.refused('server_not_found', text[:place] + ('A' if text[place] != 'A' else 'B') + text[place + 1:])
        self.refused('invalid_link', 'PWADDR1-' + 'A' * 200)
        self.refused('invalid_link', 'PWADDR1-short')
        # A member knows the public key and an account of their own, and still cannot send others elsewhere.
        forged = replace(self.moved, private_key=server._encode(os.urandom(32)))
        self.refused('server_not_found', family_address.write(forged, {'a', 'b'}))

    def test_the_new_address_is_never_this_computer_or_the_home_network(self):
        for address in ('127.0.0.1', '192.168.1.5', 'router.local'):
            text = family_address.write(replace(self.moved, address=address), {'a'})
            self.refused('local_server', text)

    def test_a_signature_belongs_to_one_key_and_one_text(self):
        for _ in range(8):
            private = os.urandom(32)
            public, text = server.x25519(private), os.urandom(50)
            signature = family_address.sign(private, text)
            self.assertTrue(family_address.verify(public, text, signature))
            self.assertFalse(family_address.verify(public, text + b'x', signature))
            self.assertFalse(family_address.verify(server.x25519(os.urandom(32)), text, signature))

    def test_the_example_of_the_phone_is_read_here_too(self):
        example = json.loads(PHONE.read_text(encoding='utf-8'))
        nodes = {name: [Node.build(row) for row in rows] for name, rows in example['nodes'].items()}
        change = family_address.read(example['message'], nodes['a'])
        self.assertEqual((change.place, change.at, len(change.pairs)), ('next.example.org:8443', example['at'], 2))
        self.refused('server_not_found', example['message'], nodes['gone'])


class Actions(fixture.Case):
    def setUp(self):
        super().setUp()
        self.service.network = lambda: 'test'
        self.service.core = lambda: dict(installed=True)
        self.plan = shared('a', 'b')
        self.mine = server.client_nodes(self.plan, 'a')
        self.service.save_nodes(self.mine)

    def message(self, at=None, **changes):
        return family_address.write(replace(self.plan, address='next.example.org', **changes), {'a'}, now=at or time.time())

    def test_review_change_and_the_way_back_keep_the_choices_of_the_person(self):
        ident, before = self.mine[0].key[:16], self.service.store.nodes()
        self.service.private.set(names={ident: 'Grandma'}, selected=ident, options=dict(kill_switch=True, chain=[ident]),
                                 site_pins={'example.org': ident})
        shown = self.ok('family.preview', text='New: ' + self.message())
        self.assertEqual((shown['move']['old'], shown['move']['new'], len(shown['servers'])),
                         (['old.example.org'], 'next.example.org:443', 2))
        self.assertEqual({node.server for node in self.service.store.nodes()}, {'old.example.org'})
        self.assertNotIn(self.plan.users[0].uuid, json.dumps(shown))
        applied = self.ok('family.apply', confirm=shown['confirm'])
        self.assertEqual(applied['moved'], 2)
        self.assertEqual([node.server for node in self.service.store.nodes()], ['next.example.org'] * 2)
        new = self.service.store.nodes()[0].key[:16]
        self.assertNotEqual(new, ident)
        private = self.service.private
        self.assertEqual((private.get('names'), private.get('selected'), private.get('site_pins')),
                         ({new: 'Grandma'}, new, {'example.org': new}))
        self.assertEqual(private.get('options'), dict(kill_switch=True, chain=[new]))
        self.assertEqual(self.ok('family.undo', confirm=applied['undo'])['restored'], 2)
        self.assertEqual(self.service.store.nodes(), before)
        self.assertEqual((private.get('names'), private.get('selected')), ({ident: 'Grandma'}, ident))
        self.assertIsNone(private.get('family_moves'))
        self.assertFalse(self.act('family.undo', confirm=applied['undo'])['ok'])

    def test_an_old_message_never_leads_back(self):
        new, old = self.message(2000), self.message(1000, port=9443)
        self.ok('family.apply', confirm=self.ok('family.preview', text=new)['confirm'])
        self.assertEqual(self.act('family.preview', text=old)['code'], 'plan_outdated')
        self.assertIsNone(self.ok('family.preview', text=new)['confirm'])       # The same one again changes nothing.
        self.assertTrue(self.ok('family.preview', text=self.message(3000, port=9443))['confirm'])

    def test_a_server_of_a_subscription_waits_for_its_subscription(self):
        store = self.service.store
        with store._edit() as state:
            for record in state.nodes.values():
                record.owners = ['own']
        self.assertEqual(self.act('family.preview', text=self.message())['code'], 'server_not_found')

    def test_a_list_that_changed_in_between_is_left_alone(self):
        shown = self.ok('family.preview', text=self.message())
        self.service.store.remove(self.mine[0])
        self.assertEqual(self.act('family.apply', confirm=shown['confirm'])['code'], 'review_changed')
        self.assertEqual({node.server for node in self.service.store.nodes()}, {'old.example.org'})

    def test_two_old_copies_of_the_same_server_do_not_lose_one_on_move_or_undo(self):
        copy = self.mine[0].replace(server='older.example.org')
        self.service.save_nodes([copy])
        before = self.service.store.nodes()
        self.assertEqual(len(before), 3)
        # Store.move itself must refuse duplicate target keys.
        target = self.mine[0].replace(server='next.example.org')
        with self.assertRaises(UnblockError) as caught:
            self.service.store.move([(self.mine[0], target), (copy, target)])
        self.assertEqual(caught.exception.code, 'review_changed')
        shown = self.ok('family.preview', text=self.message())
        self.assertEqual(len(shown['servers']), 2)
        applied = self.ok('family.apply', confirm=shown['confirm'])
        self.assertEqual(applied['moved'], 2)
        self.assertEqual(len(self.service.store.nodes()), 3)
        self.assertEqual(self.ok('family.undo', confirm=applied['undo'])['restored'], 2)
        self.assertEqual(self.service.store.nodes(), before)


class Owner(fixture.Case):
    def setUp(self):
        super().setUp()
        self.sharing = self.service.friend()
        self.first, self.second = self.sharing.add_guest('First'), self.sharing.add_guest('Second')
        self.sharing.settings = friend.Settings()
        self.sharing.plan = server.create_plan('old.example.org', users=[self.first, self.second, 'spare'],
                                               cover='cover.example.org')

    def run_sharing(self):
        self.sharing._stack = object()          # Stands in for the router and the core, which are not started here.
        self.addCleanup(setattr, self.sharing, '_stack', None)

        async def close():
            pass
        self.service.tools['sharing'] = Tool(self.sharing.state, close)
        self.addCleanup(self.service.tools.pop, 'sharing', None)

    def test_one_message_brings_every_invitation_up_to_date(self):
        self.assertEqual(self.act('family.address', consent=True)['code'], 'not_running')
        self.run_sharing()
        invited = {ident: self.sharing.invite(ident) for ident in (self.first, self.second)}
        nodes = {ident: server.client_nodes(self.sharing.plan, ident) for ident in invited}
        self.sharing.plan = replace(self.sharing.plan, address='next.example.org')
        self.assertTrue(all(row['invite_outdated'] for row in self.sharing.state()['guests']))
        self.assertFalse(self.act('family.address')['ok'])
        made = self.ok('family.address', consent=True)
        self.assertEqual((made['guests'], made['left']), (2, 0))
        self.assertRegex(made['qr_svg'], '<svg')
        self.assertNotIn('vless://', json.dumps(made))
        for ident in invited:
            self.assertEqual(family_address.read(made['text'], nodes[ident]).place, 'next.example.org:443')
        self.assertFalse(any(row['invite_outdated'] for row in self.sharing.state()['guests']))

    def test_a_removed_or_never_invited_guest_is_not_in_the_message(self):
        self.run_sharing()
        self.sharing.invite(self.first)
        self.sharing.invite(self.second)
        gone = server.client_nodes(self.sharing.plan, self.first)
        self.sharing.revoke(self.first)
        self.sharing.add_guest('Third')
        self.sharing.plan = replace(self.sharing.plan, address='next.example.org')
        made = self.ok('family.address', consent=True)
        self.assertEqual((made['guests'], made['left']), (1, 1))
        with self.assertRaises(UnblockError):
            family_address.read(made['text'], gone)

    def test_other_keys_need_new_invitations(self):
        self.run_sharing()
        self.sharing.invite(self.first)
        self.sharing.plan = replace(self.sharing.plan, created=self.sharing.plan.created + 1, address='next.example.org')
        self.assertEqual(self.act('family.address', consent=True)['code'], 'nothing_to_share')
        self.assertTrue(self.sharing.state()['guests'][0]['invite_outdated'])

    def test_limits_can_be_taken_back_with_the_earlier_term(self):
        self.run_sharing()
        self.sharing.state = lambda state=self.sharing.state: dict(state(), phase='running')
        before = dict(self.sharing.guests[self.first])
        self.assertEqual(self.act('family.restore', guest=self.first)['code'], 'nothing_to_restore')
        self.ok('family.limits', guest=self.first, mb=100, days=2, devices=1, consent=True)
        self.assertTrue(self.ok('family.guest', guest=self.first)['undo'])
        self.ok('family.restore', guest=self.first)
        after = self.sharing.guests[self.first]
        self.assertEqual((after['limits'], after['expires']), (before['limits'], before['expires']))
        self.assertFalse(self.ok('family.guest', guest=self.first)['undo'])
        self.ok('family.limits', guest=self.first, mb=100, days=2, devices=1, consent=True)
        late = self.sharing.clock() + 601
        self.sharing.clock = lambda: late
        self.assertEqual(self.act('family.restore', guest=self.first)['code'], 'nothing_to_restore')
        self.ok('family.limits', guest=self.first, mb=200, days=3, devices=1, consent=True)
        self.sharing._reset()
        self.sharing._stack = object()
        self.assertEqual(self.act('family.restore', guest=self.first)['code'], 'nothing_to_restore')


class Phone(unittest.TestCase):
    def test_both_sides_name_the_same_format(self):
        java = (ROOT / 'native/android-vpn/src/servers/FamilyAddress.java').read_text(encoding='utf-8')
        self.assertIn(f'"{family_address._CONTEXT.decode()[:-1]}\\0"', java)
        self.assertIn(f'"{family_address._TOKEN.pattern}"', java)
        self.assertRegex(java, rf'HEAD = {family_address._HEAD}, SLOT = {family_address._SLOT}, '
                               rf'SIGNATURE = {family_address._SIGNATURE}, MOST = {family_address.MAX_SLOTS};')
        build = (ROOT / 'native/android-vpn/build.sh').read_text(encoding='utf-8')
        self.assertTrue(re.search(r'\bservers\.FamilyTest\b', build))


if __name__ == '__main__':
    unittest.main()
