"""Two servers instead of one: who may be a pair, what the core gets, and what each of the two sees on the way."""
from __future__ import annotations

import asyncio
import base64
from contextlib import nullcontext, suppress
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import ssl
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.connection import controller, elevated_host, runtime
from proxy_workbench.unblock.nodes import profile, public_nodes
from proxy_workbench.unblock.service import (
    service, auto as service_auto, connection as service_connection, files as service_files,
    programs as service_programs, shield as service_shield, sites as service_sites,
)
from proxy_workbench.unblock.ways import tor
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service.shield import Pair, Seen, signs
from proxy_workbench.unblock.service.tools import Tool
from tests.unblock.service import test_unblock_auto as auto_base, test_unblock_service as base
from tests.unblock.service.test_unblock_auto import stranger
from tests.unblock.nodes.test_unblock_proxies import certificate
from tests.unblock.service.test_unblock_service import link, until
from tests.unblock.ways.test_unblock_tor import DONE, FAKE_TOR


LOOK = service_sites.Sites._look         # The real one: the tests of the ladder imagine it.


def socks(name, server, port=1080, source='public', **options):
    return Node.build(dict(type='socks5', server=server, port=port, **options), name, source)


def closed(name, server, port=8388):
    """A server with an encryption of its own."""
    return Node.build(dict(type='trojan', server=server, port=port, password=f'w-{name}'), name, 'public')


def key(first, second):
    return f'{first.key[:16]}:{second.key[:16]}'


def seen(node, address, country, delay=50):
    return Seen(node, delay, None, address, country)


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = socks('First', '198.51.100.7'), closed('Second', '203.0.113.7')
        self.c, self.d = closed('Third', '192.0.2.7'), closed('Fourth', '198.18.5.7')

    def build(self, *nodes, **options):
        return profile.build(nodes, profile.Options(allow_public=True, strategy='fallback', **options), mixed_port=1, control_port=2, secret='-')

    def test_only_second_servers_can_be_chosen_and_each_has_its_first_one(self):
        found = self.build(self.a, self.b, self.c, self.d, pairs=[key(self.a, self.b), key(self.c, self.d)])
        self.assertEqual({row['name']: row.get('dialer-proxy') for row in found['proxies']},
                         dict(First=None, Third=None, Second='First', Fourth='Third'))
        for group in found['proxy-groups']:                     # The core tests what is in a group, so nothing else is.
            self.assertFalse({'First', 'Third', 'DIRECT'} & {*group['proxies']}, group)
        self.assertFalse([rule for rule in found['rules'] if rule.startswith('MATCH,DIRECT')])
        self.assertTrue(all('#Open' in item for item in found['dns']['nameserver']), 'names of sites go through both')

    def test_what_is_no_pair(self):
        udp = Node.build(dict(type='hysteria2', server='203.0.113.9', port=443, password='x'), 'Fast', 'public')
        unchecked = Node.build(dict(type='trojan', server='203.0.113.9', port=443, password='x', **{'skip-cert-verify': True}), 'Loose', 'public')
        for nodes, pairs, code in (
                ((self.a, self.b), ['x:y'], 'chain_unknown_node'), ((self.a, self.b), [self.a.key[:16]], 'chain_unknown_node'),
                ((self.a, self.b), [key(self.b, self.b)], 'chain_repeats'),
                ((self.a, self.b, self.c), [key(self.a, self.b), key(self.c, self.b)], 'chain_repeats'),
                ((self.a, self.b, self.c), [key(self.a, self.b), key(self.b, self.c)], 'chain_repeats'),
                ((self.a, closed('Same', '198.51.100.7', 99)), None, 'chain_repeats'),
                # The first server would read the names of the sites on the way to these two.
                ((self.a, socks('Plain', '203.0.113.8')), None, 'exit_not_encrypted'), ((self.a, unchecked), None, 'exit_not_encrypted'),
                # Its password is published, so whoever reads the same list can open the traffic.
                ((self.a, stranger('Known', host='203.0.113.8')), None, 'exit_not_encrypted'),
                ((self.a, socks('Here', '127.0.0.1')), None, 'chain_local_not_first'), ((self.a, udp), None, 'chain_needs_udp')):
            with self.subTest(code=code, pairs=pairs), self.assertRaises(UnblockError) as caught:
                self.build(*nodes, pairs=pairs or [key(*nodes)])
            self.assertEqual(caught.exception.code, code)
        with self.assertRaisesRegex(UnblockError, 'invalid_option'):
            self.build(self.a, self.b, pairs=[key(self.a, self.b)], chain=[self.a.key, self.b.key])


    def test_datagrams_make_nobody_look_up_the_name_of_a_second_server(self):
        """The core asks a DNS server from here for the name of a Shadowsocks server, also behind another one. Tried with
        the real one: a datagram of a program, and the questions A and AAAA came past the first server."""
        def second(server, **options):
            node = Node.build(dict(type='ss', server=server, port=8388, cipher='aes-128-gcm', password='x', **options), 'Far', 'personal')
            made = profile.build([mine, node], profile.Options(strategy='fallback', pairs=[key(mine, node)]),
                                 mixed_port=1, control_port=2, secret='-')
            return {row['name']: row for row in made['proxies']}
        mine = Node.build(dict(type='ss', server='near.example.org', port=8388, cipher='aes-128-gcm', password='y'), 'Mine', 'personal')
        rows = second('far.example.org')
        self.assertEqual((rows['Far']['udp'], rows['Mine']['udp']), (False, True), 'the first one is asked for anyway')
        self.assertTrue(second('203.0.113.7')['Far']['udp'])
        self.assertTrue(second('far.example.org', **{'udp-over-tcp': True})['Far']['udp'], 'it goes to the first server as a name')


class OwnerTests(unittest.TestCase):
    def test_signs_of_one_owner(self):
        def tls(name, server, **options):
            return Node.build(dict(dict(type='trojan', server=server, port=443, password='p-' + name), **options), name, 'public')
        one = tls('One @some_list', '198.51.100.7', sni='a.example.org')
        for other, shared in (
                (tls('Address', '198.51.100.7'), True), (tls('Network', '198.51.7.7'), True),
                (tls('Name', '203.0.113.7', sni='b.example.org'), True), (tls('Account', '203.0.113.7', password='p-One @some_list'), True),
                (tls('t.me/Some_List', '203.0.113.7'), True), (tls('Other @another', '203.0.113.7', sni='example.net'), False)):
            self.assertEqual(bool(signs(one) & signs(other)), shared, other.name)
        # Strangers hide behind the same well-known site: that is no sign of one owner, and the phone says the same.
        covers = [tls(name, server, sni='www.example.com', **{'reality-opts': {'public-key': key}})
                  for name, server, key in (('Cover', '198.51.100.7', 'a' * 43), ('Cover too', '203.0.113.7', 'b' * 43))]
        self.assertFalse(signs(covers[0]) & signs(covers[1]))
        cloudflare = tls('Front', '104.16.1.1'), tls('Front too', '172.64.1.1')
        self.assertTrue(signs(cloudflare[0]) & signs(cloudflare[1]), 'one company would see both ends')
        self.assertFalse(signs(tls('UK', 'a.one.co.uk')) & signs(tls('UK too', 'b.two.co.uk')))

        class Providers:
            def lookup(self, address):
                return dict(asn=64500)
        self.assertIn(('provider', 64500), signs(one, Providers()) & signs(tls('Far', '203.0.113.7'), Providers()))

    def test_only_what_sites_see_makes_a_pair(self):
        first = seen(socks('First', '198.51.100.7'), '198.51.100.8', 'PL')
        search = service_shield.Search.__new__(service_shield.Search)
        search.asn, search._signs, search.own_address, avoid = None, {}, '192.0.2.50', []
        search.service = mock.Mock(options=lambda: dict(avoid_countries=avoid), private={})
        search.settings = dict(country='', entry_country='')
        node = socks('Second', '203.0.113.7')
        for address, country, code in (
                ('203.0.113.7', 'JP', None), ('192.0.2.50', 'JP', 'address_visible'), ('198.51.100.8', 'JP', 'one_owner'),
                ('198.51.9.9', 'JP', 'one_owner'), ('203.0.113.7', 'PL', 'other_country'), ('203.0.113.7', None, 'other_country')):
            self.assertEqual(search._second(first, seen(node, address, country)), code, (address, country))
        search.settings = dict(country='DE', entry_country='NL')
        self.assertEqual(search._second(first, seen(node, '203.0.113.7', 'JP')), 'other_country')
        self.assertEqual([search._first(seen(node, '203.0.113.7', place)) for place in ('NL', 'DE', 'PL', None)],
                         [None, 'other_country', 'other_country', 'address_unknown'])
        # A country that the person leaves out is none for either of the two.
        avoid.append('JP')
        search.settings = dict(country='', entry_country='')
        self.assertEqual(search._second(first, seen(node, '203.0.113.7', 'JP')), 'other_country')
        self.assertEqual([search._first(seen(node, '203.0.113.7', place)) for place in ('JP', 'SE')], ['other_country', None])


    def test_who_was_asked_directly_owns_no_second_server_whatever_he_answered(self):
        """A server in the wrong country, a silent one and one that came too late have seen the address like the others."""
        firsts = [closed(name, address) for name, address in (('Good', '198.51.100.7'), ('Elsewhere @one_owner', '192.0.2.7'), ('Silent @two_owner', '198.18.5.7'))]
        seconds = [closed(name, address) for name, address in (('Same @one_owner', '203.0.113.7'), ('Too @two_owner', '198.19.5.7'), ('Fine @three_owner', '198.88.5.7'))]
        answers = {firsts[0].key: ('198.51.100.7', 'PL'), firsts[1].key: ('192.0.2.7', 'DE'),
                   **{node.key: (node.server, 'DE') for node in seconds}}
        asked, met = [], []

        def run(look, nodes):
            for node in nodes:
                direct = look.via.get(node.key) or node
                look.spoken[direct.key] = direct
                asked.append((node.name, look.via[node.key].name if node.key in look.via else None))
                if node.key in answers:
                    found = Seen(node, 50, None, *answers[node.key])
                    look.results[node.key] = Seen(node, 50, look.judge(found), found.address, found.country)
        service_ = mock.Mock(data='.', extra={}, private={}, options=lambda: dict(avoid_countries=[]),
                             sites=mock.Mock(ours=lambda settings: ()))
        shield = mock.Mock(_service=service_, asn=lambda: None, met=mock.Mock(ask=lambda nodes: met.extend(node.name for node in nodes)))
        with mock.patch.object(service_shield._Look, 'run', run), mock.patch.object(controller, 'Cores', lambda data: nullcontext()), \
                mock.patch.object(service_shield.service_countries, 'of', return_value=None):
            found = service_shield.Search(shield, dict(country='DE', entry_country=''), dns=None, stopped=lambda: False,
                                          address=None, own_address='192.0.2.50').run(firsts, seconds)
        self.assertEqual([(pair.first.node.name, pair.second.node.name) for pair in found], [('Good', 'Fine @three_owner')])
        self.assertEqual([name for name, through in asked if through is None], [node.name for node in firsts])
        self.assertEqual([row for row in asked if row[1]], [('Fine @three_owner', 'Good')])
        self.assertEqual(met, [node.name for node in firsts], 'and they are remembered for another day')

    def test_the_administrators_part_takes_pairs_as_they_are(self):
        """The whole computer: the parts go through a channel as JSON, and the other side builds the document."""
        a, b, c, d = socks('First', '198.51.100.7'), closed('Second', '203.0.113.7'), closed('Third', '192.0.2.7'), closed('Fourth', '198.18.5.7')
        options = profile.Options(tun=True, platform=elevated_host.PLATFORM, allow_public=True, strategy='fallback', pairs=[key(a, b), key(c, d)])
        message = json.loads(json.dumps(dict(
            port=5000, listen=0, password=None, kill_switch=True, options={name: getattr(options, name) for name in options.__dataclass_fields__},
            nodes=[dict(name=node.name, options=node.options, source=node.source) for node in (a, b, c, d)])))
        found, _ = elevated_host.configuration(message)
        self.assertEqual({row['name']: row.get('dialer-proxy') for row in found['proxies']}, dict(First=None, Third=None, Second='First', Fourth='Third'))
        self.assertTrue(found['tun']['enable'])
        for group in found['proxy-groups']:
            self.assertFalse({'First', 'Third', 'DIRECT'} & {*group['proxies']}, group)
        self.assertFalse([rule for rule in found['rules'] if rule.startswith('MATCH,DIRECT')])

    def test_an_owner_on_both_ends_of_two_pairs_is_noticed(self):
        nodes = [closed(name, address) for name, address in (('A', '198.51.100.7'), ('B', '203.0.113.7'), ('C', '192.0.2.7'), ('D @the_same', '198.18.5.7'))]
        pairs = [Pair(seen(nodes[0], '198.51.100.7', 'PL'), seen(nodes[1], '203.0.113.7', 'JP')), Pair(seen(nodes[2], '192.0.2.7', 'NL'), seen(nodes[3], '198.18.5.7', 'CA'))]
        self.assertFalse(service_shield.mixed(pairs))
        self.assertTrue(service_shield.mixed([pairs[0], Pair(seen(nodes[2], '203.0.99.1', 'NL'), pairs[1].second)]), 'the first one of the other pair comes out beside this second one')
        self.assertTrue(service_shield.mixed([pairs[1], Pair(seen(closed('E @the_same', '192.0.33.7'), '192.0.33.7', 'NL'), pairs[0].second)]))


class Levels(auto_base.Case):
    """The ladder with an imagined search for pairs. `pairs`: what it finds."""

    def setUp(self):
        super().setUp()
        self.entry, self.exit = stranger('First', 1, '198.51.100.7'), closed('Second', '203.0.113.7')
        self.third, self.fourth = stranger('Third', 3, '192.0.2.7'), closed('Fourth', '198.18.5.7')
        self.pairs = [Pair(seen(self.entry, '198.51.100.7', 'PL'), seen(self.exit, '203.0.113.7', 'JP')),
                      Pair(seen(self.third, '192.0.2.7', 'NL'), seen(self.fourth, '198.18.5.7', 'CA'))]
        self.opens |= {'Public', 'Second', 'Fourth'}
        self.searches, self.apart = [], True
        self.exits.update({None: service_auto.Address('192.0.2.50'), 'Second': self.seen('203.0.113.7', 'JP'),
                           'Fourth': self.seen('198.18.5.7', 'CA'), 'Public': self.seen('198.51.100.9', 'DE')})

        def run(search, firsts, seconds, want=4):
            self.searches.append(([node.name for node in firsts], [node.name for node in seconds]))
            found = [pair for pair in self.pairs if not search.shield.away(pair.second.node)]
            if not found:
                raise UnblockError('no_pair')
            return found

        async def live(sites, wanted, port, account=None):
            return dict.fromkeys(wanted, None if self.sessions[-1].now else 'site_unreachable')

        async def separate(auto):
            return self.apart
        self.lists += [closed(f'Listed {number}', f'198.{number}.3.4') for number in range(60)]
        for patch in (mock.patch.object(service_shield.Search, 'run', run), mock.patch.object(service_sites.Sites, 'live', live),
                      mock.patch.object(service_auto.Auto, '_separate', separate)):
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def seen(text, country):
        found = service_auto.Address(text)
        found.country = country
        return found

    def shield(self):
        return self.ok('state')['shield']

    def tor(self):
        """An imagined Tor. Returns the ports of its starts: every start gives it another one."""
        ports, view = [], {}

        def tor_start(found, **options):
            if view.get('refuses'):
                raise UnblockError('tor_failed')

            async def close():
                pass
            ports.append(9000 + len(ports))
            view['now'] = dict(status='ready')
            tool = Tool(lambda: view['now'], close)
            found.loop.run(found.hold('tor', tool))
            tool.node = Node.build(dict(type='socks5', server='127.0.0.1', port=ports[-1]), f'Tor {ports[-1]}')
        self.view_of_tor = view
        self.opens |= {'Tor 9000', 'Tor 9001'}
        self.exits.update({name: self.seen('198.18.9.9', 'SE') for name in ('Tor 9000', 'Tor 9001')})
        self.enterContext(mock.patch.object(self.service, 'tor_available', return_value=True))
        self.enterContext(mock.patch.object(service_programs, 'tor_start', tor_start))
        return ports

    def takes_over(self, name='Fourth'):
        """The second server of the present pair dies, and the core goes on with another pair by itself."""
        self.opens.discard(self.view()['current']['name'])
        self.sessions[-1].settle()


class LevelTests(Levels):
    def test_two_servers_and_nothing_else(self):
        row = self.start(allow_public=True, shield='two')
        self.assertEqual((row['state'], row['result']), ('done', dict(way='double')), row)
        view, shield = self.view(), self.shield()
        self.assertEqual((view['way'], view['phase'], view['kill_switch'], view['address_hidden']), ('double', 'connected', True, True))
        self.assertEqual((shield['level'], shield['now']), ('two', 'two'))
        self.assertEqual([shield['pair'][end]['country'] for end in ('entry', 'exit')], ['PL', 'JP'])
        self.assertNotIn('198.51.100', json.dumps(shield), 'the page gets no address')
        self.assertEqual({way: state for way, (state, _) in self.steps().items()}, dict(double='chosen'))
        self.assertEqual(self.sessions[-1].options.pairs, tuple(pair.ident for pair in self.pairs))
        firsts, seconds = self.searches[0]
        self.assertTrue(firsts and seconds and not {*firsts} & {*seconds}, 'a server has one of the two roles')

    def test_without_a_pair_nothing_weaker_starts(self):
        self.pairs = []
        self.bypass.add(None)
        row = self.start(allow_public=True, shield='two')
        self.assertEqual((row['code'], self.sessions, self.view()['running']), ('no_pair', [], False))
        self.assertEqual(self.act('start', without_server=True, domains=['a.test'])['code'], 'shield_on')
        self.assertEqual(self.act('start', only='found')['code'], 'shield_on')
        self.assertEqual(self.sessions, [])
        # The choice of the person ends it, and then one server is what was asked for.
        self.assertEqual(self.start(shield='one')['result'], dict(way='public'))
        self.assertEqual((self.shield()['level'], self.shield()['now']), ('one', 'one'))

    def test_the_button_and_the_command_find_a_pair_too(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.ok('save_options', shield='two', allow_public=True)
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertEqual(self.view()['way'], 'double')
        self.assertEqual(self.act('select', id=self.ident('Mine'))['code'], 'shield_on')
        self.assertIn('Mine', self.searches[0][0], 'an own server is the first choice, and the first of the two')

    def test_an_own_server_takes_the_place_the_person_wants(self):
        self.ok('add', text=link('Mine'))
        self.start(allow_public=True, shield='two', own_place='exit')
        self.assertIn('Mine', self.searches[0][1])
        self.assertNotIn('Mine', self.searches[0][0])

    def test_strangers_need_the_consent(self):
        self.assertEqual(self.start(allow_public=False, shield='two')['code'], 'public_nodes_need_consent')
        self.assertEqual((self.sessions, self.searches), ([], []))

    def test_a_change_builds_the_new_way_first(self):
        self.start(allow_public=True)
        self.assertEqual(self.view()['way'], 'public')
        found, self.pairs = self.pairs, []
        self.assertEqual(self.start(shield='two')['code'], 'no_pair')
        shield = self.shield()
        self.assertEqual((shield['level'], shield['now'], self.view()['kill_switch']), ('two', None, True), 'one is not two')
        self.assertIsNone(self.sessions[0].now, 'the old server is still there, and nothing gets to it')
        self.pairs = found
        self.assertEqual(self.start(shield='two')['result'], dict(way='double'))
        self.assertEqual(len(self.sessions), 1)
        self.assertNotIn('stop', self.sessions[0].log)

    def test_a_dead_pair_is_followed_by_another_and_never_by_one_server(self):
        self.start(allow_public=True, shield='two')
        self.opens -= {'Second', 'Fourth'}
        self.pairs = []
        self.sessions[0].settle()
        until(lambda: 'no_pair' in self.codes())
        self.assertEqual(self.view()['phase'], 'blocked', 'closed, and not past the servers')
        self.assertTrue(self.sessions[0].serving())
        self.assertNotIn('Public', [node.name for node in self.sessions[0].nodes])
        self.assertEqual(self.shield()['now'], None)

    def test_an_own_key_that_appears_does_not_replace_the_pair(self):
        self.start(allow_public=True, shield='two')
        self.opens.add('Mine')
        self.ok('add', text=link('Mine'))
        until(lambda: self.service.connection._seen is not None)
        for _ in range(20):
            self.ok('state')
        self.assertEqual((self.view()['way'], self.sessions[0].log.count('reload')), ('double', 0))

    def test_what_is_not_proved_in_use_is_not_called_connected(self):
        for change in (dict(apart=False), dict(exits={None: self.exits[None]}), dict(exits={**self.exits, 'Second': self.exits[None]}),
                       dict(exits={**self.exits, 'Second': self.seen('203.0.113.7', 'PL')})):
            with self.subTest(change=change), mock.patch.multiple(self, **change):
                self.pairs = self.pairs[:1]
                row = self.start(allow_public=True, shield='two')
                self.assertEqual((row['state'], self.view()['running']), ('failed', False), row)
                self.service.shield._away.clear()

    def test_another_pair(self):
        self.start(allow_public=True, shield='two')
        self.assertEqual(self.job('shield.other')['result'], dict(way='double'))
        self.assertEqual(self.shield()['pair']['exit']['country'], 'CA')
        self.assertEqual(len(self.searches), 1, 'a ready pair takes over at once')
        row = self.job('shield.other')
        self.assertEqual((row['code'], self.view()['phase'], self.view()['way']), ('no_pair', 'connected', 'double'))
        self.assertEqual(self.ok('state')['auto']['code'], None)

    def test_only_the_tor_way_for_tor(self):
        self.assertEqual(self.start(allow_public=True, shield='tor')['code'], 'tor_missing')
        self.assertEqual(({*self.steps()}, self.sessions), ({'tor'}, []))

    def test_a_server_chosen_before_does_not_take_the_place_of_tor(self):
        self.tor()
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.ok('select', id=self.ident('Mine'))
        self.assertEqual(self.start(allow_public=True, shield='tor')['result'], dict(way='tor'))
        self.assertEqual(([node.name for node in self.sessions[-1].nodes], self.view()['current']['name']), (['Tor 9000'], 'Tor 9000'))
        self.assertEqual(self.shield()['now'], 'tor')

    def test_when_tor_ends_nothing_goes_past_it_until_it_is_back(self):
        ports = self.tor()
        self.start(allow_public=True, shield='tor')
        self.view_of_tor['refuses'] = True
        self.opens.discard('Tor 9000')
        self.service.loop.run(self.service.drop('tor'))
        self.sessions[0].settle()
        until(lambda: self.ok('state')['auto']['code'] == 'tor_failed')
        self.assertEqual((self.view()['phase'], self.view()['kill_switch']), ('blocked', True))
        self.assertNotIn('stop', self.sessions[0].log)
        self.view_of_tor['refuses'] = False
        self.assertEqual(self.start(shield='tor')['result'], dict(way='tor'))
        self.assertEqual((ports, self.view()['current']['name'], len(self.sessions)), ([9000, 9001], 'Tor 9001', 1))

    def test_a_tor_whose_program_has_ended_is_started_again(self):
        ports = self.tor()
        self.start(allow_public=True, shield='tor')
        self.view_of_tor['now'] = dict(status='failed')
        self.opens.discard('Tor 9000')
        self.sessions[0].settle()
        until(lambda: (self.view()['current'] or {}).get('name') == 'Tor 9001')
        self.assertEqual((len(ports), self.shield()['now'], len(self.sessions)), (2, 'tor', 1))

    def test_a_change_that_is_cancelled_leaves_the_old_way_on(self):
        for before, after in (('one', 'two'), ('two', 'one')):
            with self.subTest(before=before):
                self.service.sites.clear()
                self.start(allow_public=True, shield=before)
                way, wait, real = self.view()['way'], threading.Event(), service_sites.Sites._look

                def run(search, *_, **__):
                    wait.wait(5)
                    raise UnblockError('cancelled')

                def look(*arguments, **options):
                    wait.wait(5)
                    return real(*arguments, **options)
                self.service.sites.clear()
                with mock.patch.object(service_shield.Search, 'run', run), mock.patch.object(service_sites.Sites, '_look', look):
                    ident = self.ok('auto.start', shield=after, system_proxy=False)['job']
                    until(lambda: self.steps() and any(state == 'trying' for state, _ in self.steps().values()))
                    self.ok('cancel', job=ident)
                    wait.set()
                    until(lambda: not self.ok('state')['auto']['running'])
                    time.sleep(.3)              # The watch looks at what became of the last press.
                self.assertEqual((self.view()['phase'], self.view()['way']), ('connected', way))
                self.assertNotIn('stop', self.sessions[-1].log)
                self.assertEqual((self.shield()['level'], self.shield()['now']), (before, before), 'the choice is given up with it')
                self.ok('stop')
                self.phase('stopped')

    def test_a_level_that_was_saved_before_the_press_is_not_given_up_with_it(self):
        """The server that was left is less than what the person has chosen. Nothing gets to it, and the search goes on."""
        self.start(allow_public=True, system_proxy=True)
        self.ok('save_options', shield='two')
        until(lambda: self.sessions[0].now is None)
        wait = threading.Event()

        def run(search, *_, **__):
            wait.wait(5)
            raise UnblockError('cancelled')
        with mock.patch.object(service_shield.Search, 'run', run):
            ident = self.ok('auto.start', system_proxy=True)['job']
            until(lambda: self.steps() and any(state == 'trying' for state, _ in self.steps().values()))
            self.ok('cancel', job=ident)
            wait.set()
            until(lambda: not self.ok('state')['auto']['running'])
        # One answer for all three: the search goes on by itself, and a pair may be found between two questions.
        state = self.ok('state')
        self.assertIn((state['shield']['level'], state['shield']['now'], state['session']['sites']),
                      (('two', None, 'closed'), ('two', 'two', 'connection')))
        self.assertEqual(self.start(system_proxy=True)['result'], dict(way='double'))

    def taken_out(self, second, first):
        """What the two calls take away ends at once: the pair with that second server, then the one with that first."""
        self.start(allow_public=True, shield='two')
        self.service.store.save_public([self.entry, self.exit, self.third, self.fourth])
        self.assertEqual(self.view()['current']['name'], 'Second')
        second()
        until(lambda: (self.view()['current'] or {}).get('name') == 'Fourth' and self.shield()['now'] == 'two')
        self.assertNotIn('Second', [node.name for node in self.sessions[-1].nodes])
        self.assertEqual(len(self.searches), 1, 'the pair in reserve is enough')
        self.pairs = []
        first()
        until(lambda: self.view()['phase'] == 'blocked' and self.ok('state')['auto']['code'] == 'no_pair')
        self.assertEqual([node.key for node in self.sessions[-1].nodes], [service_connection.CLOSED.key], 'a server that nobody has')

    def test_a_server_that_the_person_removes_carries_nothing_more(self):
        self.taken_out(lambda: self.ok('remove', ids=[self.exit.key[:16]]), lambda: self.ok('remove', ids=[self.third.key[:16]]))

    def test_a_server_that_the_person_switches_off_carries_nothing_more(self):
        self.taken_out(lambda: self.ok('enable', ids=[self.exit.key[:16]], enabled=False),
                       lambda: self.ok('enable', ids=[self.third.key[:16]], enabled=False))

    def test_a_country_that_the_person_leaves_out_ends_its_pairs(self):
        self.taken_out(lambda: self.ok('save_options', avoid_countries=['JP']), lambda: self.ok('save_options', avoid_countries=['JP', 'NL']))

    def test_a_refreshed_list_without_them_leaves_a_pair_alone(self):
        self.start(allow_public=True, shield='two')
        self.service.store.save_public([stranger('Newer', 9, '198.88.1.1')])
        until(lambda: 'Newer' in [node['name'] for node in self.ok('state')['nodes']])
        self.assertEqual(self.service.shield.taken_apart(), [])
        self.assertEqual((self.view()['current']['name'], self.sessions[0].log.count('reload')), ('Second', 0))

    def test_the_address_by_the_clock_waits_at_a_stronger_level(self):
        """It takes another single server, and the connection refuses that. A page that says "next at 14:05" would lie."""
        self.start(allow_public=True, shield='two')
        self.ok('address.every', minutes=5)
        turn = self.ok('state')['many']['turn']
        self.assertEqual((turn['why'], turn['at']), ('shield', None))
        self.service.many.turn._due = 0.0
        with mock.patch.object(service_connection.Connection, 'select', side_effect=AssertionError('one server')):
            self.service.loop.run(self.service.many.turn.tick())
            self.service.many.turn._due = 0.0
            self.service.loop.run(self.service.many.turn.tick())

    def test_the_saved_servers_of_one_country_are_too_few(self):
        """A pair needs two countries. After a search for one country the saved servers can be those of it alone."""
        self.service.store.save_public([closed(f'Saved {number}', f'198.{number + 80}.3.4') for number in range(60)])
        places, auto = {}, self.service.auto
        auto._settings = dict(country='', entry_country='')
        with mock.patch.object(service_shield.service_countries, 'of', lambda service_, node: places.get(int(node.name.split()[1]), 'DE')):
            self.assertTrue(auto._few(), 'all of them in Germany')
            places.update(dict.fromkeys(range(12), 'NL'))
            self.assertFalse(auto._few())
            for wanted, few in (('NL', False), ('DE', False), ('JP', True)):
                auto._settings['country'] = wanted
                self.assertEqual(auto._few(), few, wanted)
            auto._settings.update(country='NL', entry_country='JP')
            self.assertTrue(auto._few())

    def test_for_a_pair_the_lists_give_servers_of_both_countries(self):
        """The portion for a chosen country has only its own servers, and no first one can be among them."""
        self.lists = [closed(f'{place} {number}', f'198.{number + start}.3.4') for place, start in (('JP', 0), ('SE', 100), ('PL', 200))
                      for number in range(20)]
        real_run = service_shield.Search.run
        real_save = self.service.store.save_public
        replaced = threading.Event()

        def save_public(nodes, *args, **kwargs):
            result = real_save(nodes, *args, **kwargs)
            if kwargs.get('replace'):
                replaced.set()
            return result

        def wait_run(search, *args, **kwargs):
            # When the store already has enough servers of both countries, the search does not wait for the lists.
            self.assertTrue(replaced.wait(5))
            return real_run(search, *args, **kwargs)

        with (mock.patch.object(service_shield.service_countries, 'of', lambda service_, node: node.name[:2]),
              mock.patch.object(self.service.store, 'save_public', save_public),
              mock.patch.object(service_shield.Search, 'run', wait_run)):
            for near, others in (('', {'SE', 'PL'}), ('PL', {'PL'})):
                replaced.clear()
                self.service.lists.nodes, self.service.lists.at = (), None
                self.start(allow_public=True, shield='two', country='JP', entry_country=near)
                saved = {node.name[:2] for node in self.service.store.nodes(source='public')}
                self.assertEqual(saved, {'JP', *others})
                self.ok('stop')
                self.phase('stopped')

    def test_a_first_server_whose_password_everybody_knows_has_its_turn_later(self):
        """Whoever listens before it has the same list, and could read the address of the second server."""
        def open_(name, number):
            return Node.build(dict(type='ss', server=f'198.{number}.3.4', port=8388, cipher='aes-128-gcm', password='published'), name, 'public')
        self.service.store.save_public([*(open_(f'Known {number}', number) for number in range(100, 130)),
                                        *(closed(f'Own key {number}', f'198.{number}.3.4') for number in range(130, 160))])
        self.service.auto._settings, self.service.auto._consent = {**service_connection.OPTIONS, 'shield': 'two'}, True
        with mock.patch.object(service_auto.Auto, '_second_half', return_value=False):
            firsts, _, _ = self.service.auto._roles([])[-1]
        kinds = [node.kind for node in firsts]
        self.assertEqual((len(kinds), kinds), (60, sorted(kinds, reverse=True)))

    def test_a_consent_that_is_taken_back_ends_the_pair_of_strangers(self):
        self.start(allow_public=True, shield='two')
        self.ok('start', allow_public=False, system_proxy=False)
        until(lambda: self.view()['code'] == 'public_nodes_need_consent')
        self.phase('stopped')

    def test_two_own_servers_need_nobody_else_whichever_was_added_first(self):
        """The one that was added first has an encryption, and the other one can only be the first of a pair."""
        def run(search, firsts, seconds, want=4):
            self.searches.append(([node.name for node in firsts], [node.name for node in seconds]))
            raise UnblockError('no_first_server')
        self.ok('add', text=link('Mine') + '\nsocks5://203.0.113.9:1080#Plain\n' + link('Mine too', 445, host='192.0.2.40'))
        with mock.patch.object(service_shield.Search, 'run', run):
            self.assertEqual(self.start(allow_public=False, shield='two')['code'], 'no_first_server')
        self.assertEqual([firsts for firsts, _ in self.searches], [['Plain'], ['Mine'], ['Mine too']], 'any of them may be down')
        self.assertEqual([{*seconds} for _, seconds in self.searches], [{'Mine', 'Mine too'}, {'Mine too'}, {'Mine'}])

    def test_a_slow_start_of_the_core_gets_a_second_chance(self):
        real, asked = service_shield.Search.run, []

        def run(search, *arguments, **options):
            asked.append(1)
            if len(asked) == 1:
                raise UnblockError('core_timeout')
            return real(search, *arguments, **options)
        with mock.patch.object(service_shield.Search, 'run', run):
            self.assertEqual(self.start(allow_public=True, shield='two')['result'], dict(way='double'))
        self.ok('stop')
        self.phase('stopped')
        connect, begun = service_auto.Auto._connect, []

        async def once(auto, way, extra):       # Seen with public servers, on a computer with a load of 80.
            begun.append(way)
            if len(begun) == 1:
                raise UnblockError('port_unavailable')
            return await connect(auto, way, extra)
        with mock.patch.object(service_auto.Auto, '_connect', once):
            self.assertEqual(self.start(allow_public=True, shield='two')['result'], dict(way='double'))
        self.ok('stop')
        self.phase('stopped')
        with mock.patch.object(service_shield.Search, 'run', side_effect=UnblockError('core_timeout')), \
                mock.patch.object(service_shield.Double, '_patiently', lambda auto, work: work()):
            row = self.start(allow_public=True, shield='two')
        self.assertEqual((row['code'], row['reason']), ('no_pair', 'core_timeout'), 'the page has one answer to every such end')

    def test_after_a_restart_it_is_tried_more_than_once(self):
        self.service.application, self.service.returns = object(), (0, .1, .1)
        self.ok('save_options', shield='two', allow_public=True, system_proxy=False)
        self.service.private.set(resume=dict(action='auto.start'))
        found, self.pairs = self.pairs, []
        self.service.network = lambda: 'home'
        work = self.service.loop.submit(self.service._come_back())
        until(lambda: self.searches)
        self.pairs = found
        self.phase('connected')
        self.assertEqual(self.view()['way'], 'double')
        until(work.done)

    # A pair in use that breaks its promise

    def test_a_pair_that_takes_over_and_breaks_its_promise_leaves_at_once(self):
        found = self.pairs
        for change, code in (('address_visible',) * 2, ('second_server_seen',) * 2, ('same_country', 'other_country'), ('no_answer', 'address_visible')):
            with self.subTest(change):
                self.start(allow_public=True, shield='two')
                self.assertEqual(self.shield()['now'], 'two')
                self.pairs = []
                self.exits['Fourth'] = {'address_visible': self.exits[None], 'same_country': self.seen('198.18.5.7', 'NL'),
                                        'no_answer': None}.get(change, self.exits['Fourth'])
                self.apart = change != 'second_server_seen'
                self.takes_over()
                until(lambda: self.ok('state')['auto']['code'] == 'no_pair')
                view, shield = self.view(), self.shield()
                self.assertEqual((view['phase'], view['kill_switch'], view['current']), ('blocked', True, None), view)
                self.assertEqual((shield['now'], shield['pair'], view['address_hidden']), (None, None, None))
                self.assertNotIn('Fourth', [node.name for node in self.sessions[-1].nodes], 'nothing can go through it any more')
                self.assertNotIn('stop', self.sessions[-1].log)
                self.assertIn(code, self.codes())
                self.ok('stop')
                self.phase('stopped')
                self.pairs, self.apart = found, True
                self.opens.add('Second')
                self.exits['Fourth'] = self.seen('198.18.5.7', 'CA')
                self.service._events.clear()
                self.service.shield._away.clear()

    def test_after_a_bad_pair_the_next_one_is_asked_too(self):
        sixth = closed('Sixth', '192.88.5.7')
        self.pairs.append(Pair(seen(stranger('Fifth', 5, '198.19.7.7'), '198.19.7.7', 'SE'), seen(sixth, '192.88.5.7', 'FR')))
        self.opens.add('Sixth')
        self.exits.update(Fourth=self.exits[None], Sixth=self.seen('192.88.5.7', 'FR'))
        self.start(allow_public=True, shield='two')
        self.takes_over()
        until(lambda: (self.shield()['pair'] or {}).get('exit', {}).get('country') == 'FR')
        self.assertEqual((self.view()['phase'], self.ok('state')['auto']['code'], len(self.searches)), ('connected', None, 1))
        self.assertNotIn('Fourth', [node.name for node in self.sessions[-1].nodes])

    def test_a_pair_is_proved_after_a_search_in_vain_as_well(self):
        """The person asks for something that cannot be found. The old pairs stay on, and the watch over them too."""
        self.start(allow_public=True, shield='two')
        self.pairs = []
        self.assertEqual(self.start(country='FR')['code'], 'no_pair')
        self.assertEqual((self.view()['phase'], self.shield()['now']), ('connected', 'two'))
        self.exits['Fourth'] = self.exits[None]
        self.takes_over()
        until(lambda: 'address_visible' in self.codes() and self.view()['phase'] == 'blocked')

    def test_nothing_is_claimed_and_no_program_is_sent_before_the_proof(self):
        gate = []

        async def separate(auto):
            while not gate:
                await asyncio.sleep(.01)
            return True
        with mock.patch.object(service_auto.Auto, '_separate', separate):
            ident = self.ok('auto.start', system_proxy=True, allow_public=True, shield='two')['job']
            until(lambda: self.shield()['proving'])
            view, shield = self.view(), self.shield()
            self.assertEqual((shield['now'], shield['pair']), (None, None), view)
            # The programs of this computer are sent to our port since the press, and nobody but the question gets in.
            self.assertTrue(self.adapter.fields)
            self.assertRegex(self.sessions[-1].options.proving, '^proof-[0-9a-f]{24}$')
            self.assertIn(self.sessions[-1].options.proving + '@127.0.0.1:', self.service.connection.through())
            self.assertEqual((view['phase'], view['way'], view['address_hidden']), ('checking', None, None))
            gate.append(1)
            until(lambda: next(row['state'] for row in self.ok('state')['jobs'] if row['id'] == ident) == 'done')
            self.assertEqual((self.sessions[-1].options.proving, self.service.connection.door), ('', None))
            self.assertEqual((self.shield()['now'], self.shield()['proving'], self.view()['system_proxy_wanted']), ('two', False, True))
            gate.clear()
            self.takes_over()                       # The next pair of the core is a new promise.
            until(lambda: self.shield()['proving'])
            self.assertEqual((self.shield()['now'], self.shield()['pair']), (None, None))
            view = self.view()
            self.assertEqual((view['phase'], view['way'], view['address_hidden']), ('checking', None, None))
            gate.append(1)
            until(lambda: self.shield()['now'] == 'two')
            self.assertEqual(self.shield()['pair']['exit']['country'], 'CA')

    def test_a_spare_connection_does_not_prove_the_current_pair(self):
        self.start(allow_public=True, shield='two')
        session = self.sessions[0]
        session.live = lambda: session.nodes
        routes = [(True, self.fourth.server, str(self.fourth.port), self.third.name)]
        session.routes = lambda: routes
        self.assertIsNone(self.service.shield.separate())
        routes.append((True, self.exit.server, str(self.exit.port), self.entry.name))
        self.assertTrue(self.service.shield.separate())
        routes.append((True, '::ffff:' + self.exit.server, str(self.exit.port), 'DIRECT'))
        self.assertFalse(self.service.shield.separate())

    def test_a_new_network_and_a_restarted_core_each_need_a_new_proof(self):
        self.service.network = lambda: 'before'
        self.start(allow_public=True, shield='two')
        self.assertTrue(self.view()['address_hidden'])
        for event in ('network_changed', 'core_restarted', 'woke'):
            gate = threading.Event()
            async def separate(auto):
                while not gate.is_set():
                    await asyncio.sleep(.01)
                return True
            with mock.patch.object(service_auto.Auto, '_separate', separate):
                try:
                    if event == 'network_changed':
                        self.service.network = lambda: 'after'
                    self.sessions[0].on_event(dict(event=event, name=None))
                    state = self.ok('state')
                    self.assertEqual((state['session']['phase'], state['session']['address_hidden'],
                                      state['shield']['now'], state['shield']['pair']), ('checking', None, None, None), event)
                finally:
                    gate.set()
                until(lambda: self.shield()['now'] == 'two')
        self.assertEqual(len(self.searches), 1)

    def test_a_changed_exit_must_still_be_independent_and_in_the_measured_country(self):
        for address, country in (('198.19.5.2', 'SE'), ('192.0.3.7', 'CA')):
            with self.subTest(address=address):
                self.exits['Fourth'] = self.seen(address, country)
                self.start(allow_public=True, shield='two')
                self.takes_over()
                until(lambda: self.view()['phase'] == 'blocked')
                self.assertIsNone(self.shield()['pair'])
                self.assertNotIn('Fourth', [node.name for node in self.sessions[-1].nodes])
                self.ok('stop')
                self.phase('stopped')
                self.opens.add('Second')
                self.service.shield._away.clear()

    def test_another_pair_that_fails_its_proof_cannot_be_kept(self):
        self.start(allow_public=True, shield='two')
        self.pairs, self.apart = [], False
        self.job('shield.other')
        self.phase('blocked')
        self.assertNotIn('Fourth', [node.name for node in self.sessions[-1].nodes])

    def test_withdrawal_in_saved_settings_also_ends_public_pairs(self):
        self.start(allow_public=True, shield='two')
        self.ok('save_options', allow_public=False)
        # Closed at once, and ended a moment later with the reason: only the port was open, and no program is sent to it.
        until(lambda: self.view()['phase'] == 'stopped')
        self.assertEqual(self.view()['code'], 'public_nodes_need_consent')
        self.assertFalse(self.service.connection.settings['pairs'])
        self.assertEqual(len(self.searches), 1)
        until(lambda: not self.service.auto._consent)

    def test_withdrawal_leaves_a_computer_closed_that_goes_through_the_pair(self):
        self.start(allow_public=True, shield='two', system_proxy=True)
        self.ok('save_options', allow_public=False)
        # The reason comes with the end of the search, so nothing changes after it by itself.
        until(lambda: 'public_nodes_need_consent' in self.codes() and self.view()['phase'] == 'blocked')
        view = self.view()
        self.assertEqual((view['kill_switch'], view['current'], view['sites']), (True, None, 'closed'), view)
        self.assertNotIn('stop', self.sessions[-1].log)
        self.assertFalse([node for node in self.sessions[-1].nodes if node.source == 'public'])

    def test_a_change_of_pairs_that_comes_after_the_withdrawal_brings_no_stranger_back(self):
        self.start(allow_public=True, shield='two')
        connection = self.service.connection
        before, first = connection.settings, self.pairs[0].second.node.key[:16]
        self.assertEqual(len(before['pairs']), 2)
        self.ok('save_options', allow_public=False)
        until(lambda: self.view()['phase'] in ('blocked', 'stopped') and not self.service.auto.running)
        begun = len(self.sessions)
        self.service.loop.run(connection.without(first, before, ()))    # It has waited for its turn with the old settings.
        self.assertEqual(connection.settings['pairs'], [], 'not even until the next look')
        self.assertFalse([node for session in self.sessions[begun:] for node in session.nodes if node.source == 'public'])
        until(lambda: not connection.settings['pairs'] and self.view()['phase'] in ('blocked', 'stopped'))

    def test_lists_and_subscription_updates_never_fall_back_to_direct_inside_a_pair(self):
        self.start(allow_public=True, shield='two')
        asked = []
        def fetcher(proxy=None, **options):
            async def get(url):
                asked.append(proxy)
                raise UnblockError('download_failed')
            return get
        with mock.patch.object(public_nodes, 'fetcher', fetcher):
            for blocked in (False, True):
                if blocked:
                    self.opens.clear()
                    self.sessions[-1].settle()
                with self.assertRaises(UnblockError):
                    self.service.loop.run(self.service.fetch(partial=True)('https://list.invalid/'))
                self.assertEqual(asked, ['http://127.0.0.1:41234'])

    # Who knows the address already

    def test_a_server_that_carried_everything_alone_is_no_second_server_later(self):
        alone, beside = closed('Alone', '198.77.3.4'), closed('Beside', '198.77.9.9')
        self.lists[:] = [node for node in self.lists if node.name.startswith('Listed')] + [alone, beside]
        self.opens.add('Alone')
        self.exits['Alone'] = self.seen('198.77.3.4', 'DE')
        self.enterContext(mock.patch.object(service_auto.Auto, '_second_half', lambda auto, node: node.name in ('Alone', 'Beside', 'Listed 7')))
        self.assertEqual(self.start(allow_public=True, shield='one')['result'], dict(way='public'))
        self.assertEqual(self.view()['current']['name'], 'Alone')
        self.start(shield='two')
        self.assertNotIn('Alone', self.searches[-1][1], 'it has seen who opens these sites')
        self.assertNotIn('Beside', self.searches[-1][1], 'and it may have the same owner')
        self.assertIn('Listed 7', self.searches[-1][1])
        text = (self.service.folder / 'met.json').read_text()
        self.assertNotIn('198.77', text)
        # A restart does not forget it.
        met = service_shield.Met(self.service.folder / 'met.json')
        self.assertEqual(met.split([alone, beside, self.exit], signs), ([self.exit], []))

    def test_servers_that_were_only_tested_are_taken_last_and_named_so(self):
        rows = []

        def run(search, firsts, seconds, want=4):
            rows.append((search.met, {node.name for node in seconds}))
            raise UnblockError('no_pair')
        self.enterContext(mock.patch.object(service_auto.Auto, '_second_half', lambda auto, node: node.name in ('Second', 'Fourth')))
        self.lists += [self.exit, self.fourth]
        self.service.shield.met.ask([self.exit])
        with mock.patch.object(service_shield.Search, 'run', run):
            self.assertEqual(self.start(allow_public=True, shield='two')['code'], 'no_pair')
            self.assertEqual(rows, [(False, {'Fourth'}), (True, {'Second'})])
            rows.clear()
            with mock.patch.object(service_shield, 'PART', 1):
                self.start(shield='two')
            self.assertEqual(rows, [(False, {'Fourth'})], 'there are enough others')

    def test_what_is_asked_from_here_is_remembered_and_what_a_pair_asks_is_not(self):
        self.lists += [self.exit, self.third]
        self.service.store.save_public([self.exit, self.third])

        def known(node):
            return self.service.shield.met.split([node], signs) == ([], [node])
        with mock.patch.object(controller, 'check', lambda data, nodes, **options: []):
            self.job('test', ids=[self.third.key[:16]])
        self.assertEqual((known(self.third), known(self.exit)), (True, False))
        # A search for the sites stops when it has enough. Only those that got a connection count.
        rows, reached = [closed(f'Row {number}', f'198.{number}.8.8') for number in range(70, 130)], []

        def check(data, nodes, spoken=None, **options):
            spoken.update((node.key, node) for node in nodes[:3])
            reached.extend(nodes[:3])
            return [controller.Result(node, code='timeout') for node in nodes]
        with mock.patch.object(controller, 'check', check), mock.patch.object(controller, 'Cores', lambda data: nullcontext()):
            LOOK(self.service.sites, rows, ['a.test'], profile.Options(allow_public=True), lambda: False, 1)
        self.assertEqual([node.name for node in self.service.shield.met.split(rows, signs)[1]], [node.name for node in reached])
        self.start(allow_public=True, shield='two')
        self.ok('stop')
        self.phase('stopped')
        self.assertFalse(known(self.exit))
        self.assertIsNone(next(entry.check for entry, _ in self.service.entries() if entry.node.key == self.exit.key), 'it was asked through another server')

    def test_no_owner_gets_the_other_role_beside_a_running_pair(self):
        self.start(allow_public=True, shield='two')
        same_as_second, same_as_first = closed('Near the second', '203.0.9.9'), closed('Near the first', '198.51.9.9')
        self.service.store.save_public([same_as_second, same_as_first, closed('Other', '198.88.1.1')], replace=False)
        for half in (True, False):
            with mock.patch.object(service_auto.Auto, '_second_half', return_value=half):
                firsts, seconds, _ = self.service.auto._roles([])[-1]
            names = {node.name for node in (seconds if half else firsts)}
            self.assertIn('Other', names)
            self.assertNotIn('Near the first' if half else 'Near the second', names)

    def test_a_question_about_the_name_of_a_second_server_goes_to_nobody(self):
        def ech(**options):
            return Node.build(dict(type='trojan', server='198.90.1.1', port=443, password='x', sni='a.test', **{'ech-opts': dict(enable=True, **options)}), 'Ech', 'public')
        self.assertFalse(service_shield.quiet(ech()))
        self.assertTrue(service_shield.quiet(ech(config='AAAA')))
        self.assertTrue(service_shield.quiet(self.exit))

    # The whole computer

    def test_the_whole_computer_is_proved_without_any_proxy_settings(self):
        with mock.patch.object(service_connection.Connection, 'captured', lambda found, settings=None: found.session is not None), \
                mock.patch.object(service_shield, 'CARD', (0,)):
            own = self.exits[None]
            for seen_there, code in ((own, 'address_visible'), (None, 'no_working_node'), (self.seen('192.0.77.1', 'BR'), 'no_working_node')):
                with self.subTest(code):
                    self.pairs = self.pairs[:1]
                    answers = []

                    async def address(proxy=None, real=service_auto.exit_address):
                        if proxy is None and self.sessions and self.sessions[-1].serving():
                            answers.append(seen_there)
                            return seen_there
                        return await real(proxy)
                    with mock.patch.object(service_auto, 'exit_address', address):
                        row = self.start(allow_public=True, shield='two')
                    self.assertEqual((row['state'], self.view()['running'], bool(answers)), ('failed', False, True), row)
                    self.assertIn(code, (row['code'], row.get('reason'), *self.codes(), 'no_pair' and code))
                    self.service.shield._away.clear()
            self.exits[None] = own

    def test_a_closed_connection_of_the_whole_computer_starts_no_search_that_the_kill_switch_stops(self):
        self.start(allow_public=True, shield='two')
        count = len(self.searches)
        with mock.patch.object(service_connection.Connection, 'captured', lambda found, settings=None: found.session is not None):
            self.opens -= {'Second', 'Fourth'}
            self.sessions[0].settle()
            until(lambda: self.ok('state')['auto']['code'] == 'no_pair')
            self.assertEqual((len(self.searches), self.view()['phase'], self.shield()['now']), (count, 'blocked', None))
            self.assertTrue(self.shield()['walled'], 'the page does not say that anybody is looking')
            # The servers are back: the same pair is asked again, and then it counts again.
            self.exits[None] = self.exits['Second']     # A question without a proxy goes through the card.
            self.opens |= {'Second', 'Fourth'}
            self.sessions[0].settle()
            until(lambda: self.shield()['now'] == 'two')
            until(lambda: self.ok('state')['auto']['code'] is None)
            self.assertEqual(len(self.searches), count)
            self.assertFalse(self.shield()['walled'])

    def test_a_whole_computer_can_close_during_preparation_of_a_search(self):
        self.start(allow_public=True, shield='two')
        calls, real = len(self.searches), self.service.auto._roles
        def roles(own):
            found = real(own)
            self.opens.clear()
            self.sessions[-1].settle()
            return found
        with mock.patch.object(service_connection.Connection, 'captured', lambda found, settings=None: found.session is not None), \
                mock.patch.object(self.service.auto, '_roles', roles):
            self.assertEqual(self.start(shield='two')['code'], 'no_pair')
            self.assertEqual(len(self.searches), calls)
            self.assertTrue(self.shield()['walled'])

    def test_an_own_chain_at_this_level_keeps_its_promises(self):
        self.ok('add', text=link('Mine') + '\n' + link('Mine too', 444, host='203.0.113.50'))
        self.opens |= {'Mine', 'Mine too'}
        chain = [self.ident('Mine'), self.ident('Mine too')]
        self.ok('save_options', shield='two')
        self.service.auto._direct = self.service.network(), service_auto.Address('192.0.2.50')
        self.exits['Mine too'] = '203.0.113.50'
        self.assertEqual(self.act('start', chain=chain, without_server=True, domains=['a.test'])['code'], 'shield_on')
        self.ok('start', chain=chain, mode='blocked', domains=['a.test'], system_proxy=False)
        self.phase('connected')
        view = self.view()
        self.assertEqual((view['way'], view['mode'], view['kill_switch'], view['address_hidden']), ('chain', 'all', True, True))
        self.assertEqual((self.shield()['now'], self.shield()['pair']), ('chain', None), 'nobody has compared these two')

    def test_nothing_from_here_comes_to_a_second_server_in_use(self):
        self.start(allow_public=True, shield='two')
        self.service.store.save_public([self.entry, self.exit, self.third])
        idents = {node.name: node.key[:16] for node in (self.entry, self.exit, self.third)}
        asked = []

        def check(data, nodes, **options):
            asked.extend(node.name for node in nodes)
            return []
        with mock.patch.object(controller, 'check', check):
            self.assertEqual(self.job('test')['state'], 'done')
            self.assertEqual(self.job('test', ids=[idents['Second']])['code'], 'shield_on')
        self.assertLessEqual({'First', 'Third'}, {*asked})
        self.assertNotIn('Second', asked)
        # A phone at home has the address of this computer, so it does not get the second server either.
        self.assertEqual(self.act('share', ids=[idents['Second']])['code'], 'shield_on')
        self.assertTrue(self.act('share', ids=[idents['First']])['ok'])
        with mock.patch.object(self.service.reserve, 'nodes', return_value=[self.exit, self.third]):
            self.assertEqual(service_files._group(self.service, 'reserve'), [self.third])
        self.ok('stop')
        self.phase('stopped')
        self.assertTrue(self.act('share', ids=[idents['Second']])['ok'])

    def test_settings_that_cannot_be(self):
        self.assertEqual(self.act('save_options', shield='three')['code'], 'invalid_request')
        self.assertEqual(self.act('save_options', own_place='middle')['code'], 'invalid_request')
        self.ok('save_options', country='JP')
        self.assertEqual(self.act('save_options', entry_country='JP')['code'], 'same_country')
        self.ok('save_options', entry_country='PL')
        self.ok('save_options', country='PL')
        self.assertEqual(self.ok('state')['options']['entry_country'], '')


class Strangers:
    """Loopback only: the sites, and proxies of strangers that write down who came and where he wanted to go."""

    def __init__(self, folder):
        self.seen, self.servers, self.where, self.writers = {}, {}, {}, set()
        self.root, private = certificate()
        (folder / 'site').write_text(self.root + private)
        self.pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(self.root)).hexdigest()
        self.folder, self.loop = folder, asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.site = self.run(self._listen(self._site, True))

    def run(self, work):
        return asyncio.run_coroutine_threadsafe(work, self.loop).result(10)

    async def _listen(self, serve, encrypted=False):
        context = None
        if encrypted:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(self.folder / 'site')
        found = await asyncio.start_server(serve, '127.0.0.1', 0, ssl=context)
        self.servers[len(self.servers)] = found
        return found.sockets[0].getsockname()[1]

    async def _site(self, reader, writer):
        self.writers.add(writer)
        with suppress(OSError, EOFError, asyncio.LimitOverrunError):
            while True:
                head = await reader.readuntil(b'\r\n\r\n')
                method, path = head.split()[:2]
                body = b'' if path == b'/generate_204' else b'the target'
                writer.write(b'HTTP/1.1 %s\r\nContent-Length: %d\r\n\r\n' % (
                    b'200 OK' if body else b'204 No Content', len(body)) + (body if method == b'GET' else b''))
                await writer.drain()
        writer.close()

    def second(self, name, address, country, server=None, **options):
        """The node of a second server: the same with an encryption of its own."""
        self.where[server or address, 1080] = self.proxy(name, address, country, encrypted=True)
        return socks(name, server or address, tls=True, fingerprint=self.pin, **options)

    def proxy(self, name, address, country, encrypted=False):
        """A SOCKS5 server of a stranger at `address`. Only another server can come to that address here."""
        self.seen[name] = []

        async def pipe(reader, writer):
            with suppress(OSError):
                while data := await reader.read(65536):
                    writer.write(data)
                    await writer.drain()
            writer.close()

        async def serve(reader, writer):
            self.writers.add(writer)
            with suppress(OSError, EOFError):
                await reader.readexactly((await reader.readexactly(2))[1])
                writer.write(b'\5\0')
                kind = (await reader.readexactly(4))[3]
                if kind == 3:
                    host = (await reader.readexactly((await reader.readexactly(1))[0])).decode()
                else:
                    host = socket.inet_ntop(*{1: (socket.AF_INET, await reader.readexactly(4))}.get(kind) or (
                        socket.AF_INET6, await reader.readexactly(16)))
                port = struct.unpack('>H', await reader.readexactly(2))[0]
                self.seen[name].append((host, port))
                writer.write(b'\5\0\0\1\0\0\0\0\0\0')
                if host == 'whoami.test':       # What a site would see: the server that asks.
                    writer.write(f'{address} {country}\n'.encode())
                    return writer.close()
                there, back = await asyncio.open_connection('127.0.0.1', self.where.get((host, port), self.site))
                await asyncio.gather(pipe(reader, back), pipe(there, writer))
        port = self.run(self._listen(serve, encrypted))
        self.where[address, 1080] = port
        return port

    def close(self):
        async def stop():
            for found in self.servers.values():
                found.close()
            for writer in self.writers:
                writer.transport.abort()
            rest = asyncio.all_tasks() - {asyncio.current_task()}
            for task in rest:
                task.cancel()
            await asyncio.gather(*rest, return_exceptions=True)
        self.run(stop())
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(10)
        self.loop.close()


@unittest.skipUnless(base.LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class LiveTests(unittest.TestCase):
    """The real core with servers on loopback. The second ones have addresses that nothing here can reach directly."""

    def setUp(self):
        base.strangers_at_home(self, '198.18.5.7')
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.lab = Strangers(self.folder)
        self.addCleanup(self.lab.close)
        self.data = self.folder / 'data'
        self.data.mkdir(mode=0o700)
        shutil.copytree(Path(base.LIVE) / 'vpn-core', self.data / 'vpn-core')
        trust, load = ssl.create_default_context(cadata=self.lab.root), controller.Controller.load
        trust.set_alpn_protocols(['http/1.1'])

        class Network(service_sites.Through):
            def _context(self, kind):
                return trust

        def with_root(found, payload, **options):
            document = json.loads(payload)
            document['tls'] = {'custom-certifactes': [self.lab.root]}
            return load(found, json.dumps(document).encode(), **options)

        async def exit_address(proxy=None):
            """The real way of the question, answered by the last server on it."""
            if proxy is None:
                return LevelTests.seen('192.0.2.50', 'AT')
            login, _, port = proxy.removeprefix('http://').rpartition('@')[0], None, int(proxy.rpartition(':')[2])
            token = f'Proxy-Authorization: Basic {base64.b64encode(login.encode()).decode()}\r\n' if login else ''
            with suppress(OSError, EOFError, TimeoutError, ValueError):
                async with asyncio.timeout(5):
                    reader, writer = await asyncio.open_connection('127.0.0.1', port)
                    writer.write(f'CONNECT whoami.test:443 HTTP/1.1\r\nHost: whoami.test:443\r\n{token}\r\n'.encode())
                    head = await reader.readuntil(b'\r\n\r\n')
                    line = (await reader.readline()).decode().split() if b' 200 ' in head else []
                    writer.close()
                    return LevelTests.seen(*line) if line else None
            return None
        for patch in (mock.patch.object(controller.Controller, 'load', with_root),
                      mock.patch.object(service_sites.Sites, 'network', Network),
                      mock.patch.object(service_auto, 'exit_address', exit_address),
                      mock.patch.object(service_auto.Auto, '_second_half', lambda auto, node: node.server != '127.0.0.1'),
                      mock.patch.object(service_auto, 'PATIENCE', .5)):
            patch.start()
            self.addCleanup(patch.stop)

        async def open_network(auto, fresh=0):
            return 'open'

        async def collect(auto):
            return None
        for name, function in (('_look', open_network), ('_collect', collect)):
            patch = mock.patch.object(service_auto.Auto, name, function)
            patch.start()
            self.addCleanup(patch.stop)
        self.adapter = base.Adapter()
        self.service = service.Service(self.data, extra=dict(test_url='https://check.test/generate_204'),
                                       timing=runtime.Timing(probe=.5, retry=.1, timeout=3),
                                       manager=runtime._Manager(None, self.data / 'system-proxy', system_proxy.MacOS, self.adapter))
        self.service.tor_available = lambda: False
        self.addCleanup(self.service.close)

    def ok(self, action, **fields):
        reply = self.service.act({'action': action, **fields})
        self.assertTrue(reply['ok'], reply)
        return reply

    def start(self, **fields):
        ident = self.ok('auto.start', system_proxy=False, must_open=['needed.test'], **fields)['job']
        return until(lambda: next((row for row in self.ok('state')['jobs'] if row['id'] == ident and row['state'] != 'running'), None), 90)

    def public(self, *nodes):
        self.service.store.save_public(nodes)

    def test_neither_of_the_two_knows_both(self):
        lab = self.lab
        nodes = [socks('Near', '127.0.0.1', lab.proxy('near', '198.51.100.7', 'PL')),
                 socks('Near too', '127.0.0.1', lab.proxy('near too', '192.0.2.77', 'NL'), username='b', password='b')]
        nodes += [lab.second('far', '203.0.113.7', 'JP'), lab.second('far too', '198.18.5.7', 'CA')]
        with mock.patch.object(public_nodes, 'public_host', return_value=True):
            self.public(*nodes)
        row = self.start(allow_public=True, shield='two')
        self.assertEqual(row['result'], dict(way='double'), (row, lab.seen))
        state = self.ok('state')
        self.assertEqual((state['session']['way'], state['shield']['now']), ('double', 'two'))
        self.assertIn((state['shield']['pair']['entry']['country'], state['shield']['pair']['exit']['country']),
                      [*itertools.product(('PL', 'NL'), ('JP', 'CA'))])
        port = state['session']['port']
        with socket.create_connection(('127.0.0.1', port), 5) as raw:
            raw.sendall(b'CONNECT private.test:443 HTTP/1.1\r\nHost: private.test\r\n\r\n')
            self.assertIn(b' 200 ', raw.recv(4096))
            self.assertTrue(until(self.service.shield.separate))
            # The second servers get the site. The core dials after its yes, and a busy computer takes a while for it.
            until(lambda: 'private.test' in {host for name in ('far', 'far too') for host, _ in lab.seen[name]}, 20)
        # The first servers: only the addresses of the second ones, and where they themselves come out.
        for name in ('near', 'near too'):
            self.assertLessEqual({host for host, _ in lab.seen[name]}, {'203.0.113.7', '198.18.5.7', 'whoami.test', 'check.test'}, name)
        # Each visit to a second server was one of a first server before.
        arrived = sum(len(lab.seen[name]) for name in ('far', 'far too'))
        self.assertGreaterEqual(sum(host in ('203.0.113.7', '198.18.5.7') for name in ('near', 'near too') for host, _ in lab.seen[name]), arrived)
        # "Another pair": the ready one takes over in the running core.
        before = self.ok('state')['shield']['pair']['id']
        until(lambda: self.ok('state')['shield']['spare'], 20)
        ident = self.ok('shield.other')['job']
        row = until(lambda: next((row for row in self.ok('state')['jobs'] if row['id'] == ident and row['state'] != 'running'), None), 60)
        after = self.ok('state')['shield']
        self.assertEqual((row['state'], after['now']), ('done', 'two'), row)
        self.assertFalse({*before.split(':')} & {*after['pair']['id'].split(':')}, 'two other servers')

    def test_when_a_half_dies_the_other_pair_takes_over_and_then_nothing_goes_out(self):
        lab = self.lab
        ports = {name: lab.proxy(name, address, place) for name, address, place in (
            ('near', '198.51.100.7', 'PL'), ('near too', '192.0.2.77', 'NL'))}
        self.public(socks('Near', '127.0.0.1', ports['near']), lab.second('far', '203.0.113.7', 'JP'),
                    socks('Near too', '127.0.0.1', ports['near too'], username='b', password='b'), lab.second('far too', '198.18.5.7', 'CA'))
        self.assertEqual(self.start(allow_public=True, shield='two')['result'], dict(way='double'))
        before = self.ok('state')['shield']['pair']['exit']['country']
        dead = dict(JP=('203.0.113.7', 1080), CA=('198.18.5.7', 1080))
        closed = socket.socket()
        self.addCleanup(closed.close)
        closed.bind(('127.0.0.1', 0))
        lab.where[dead[before]] = closed.getsockname()[1]       # Its port refuses from now on.
        other = {'JP': 'CA', 'CA': 'JP'}[before]
        until(lambda: ((self.ok('state')['shield']['pair'] or {}).get('exit') or {}).get('country') == other, 40)
        lab.where[dead[other]] = closed.getsockname()[1]
        until(lambda: self.ok('state')['session']['phase'] != 'connected', 40)
        count = len(lab.seen['near']) + len(lab.seen['near too'])
        port = self.ok('state')['session']['port']
        with socket.create_connection(('127.0.0.1', port), 5) as raw:
            raw.settimeout(10)
            raw.sendall(b'CONNECT secret.test:443 HTTP/1.1\r\nHost: secret.test\r\n\r\n')
            with suppress(OSError):             # The core says yes at once, and then there is no way out.
                self.assertEqual(raw.recv(4096).partition(b'\r\n\r\n')[2] + raw.recv(4096), b'')
        self.assertNotIn('secret.test', {host for rows in lab.seen.values() for host, _ in rows})
        self.assertGreaterEqual(len(lab.seen['near']) + len(lab.seen['near too']), count)

    def test_a_second_server_that_begins_to_show_the_person_carries_nothing(self):
        """The core goes on with another pair by itself, and that one passes on the address of the person."""
        lab = self.lab
        ports = {name: lab.proxy(name, address, place) for name, address, place in (
            ('near', '198.51.100.7', 'PL'), ('near too', '192.0.2.77', 'NL'))}
        self.public(socks('Near', '127.0.0.1', ports['near']), lab.second('far', '203.0.113.7', 'JP'),
                    socks('Near too', '127.0.0.1', ports['near too'], username='b', password='b'), lab.second('far too', '198.18.5.7', 'CA'))
        self.assertEqual(self.start(allow_public=True, shield='two')['result'], dict(way='double'))
        before, address = self.ok('state')['shield']['pair']['exit']['country'], dict(JP='203.0.113.7', CA='198.18.5.7')
        bad, real = address[dict(JP='CA', CA='JP')[before]], service_auto.exit_address

        async def exit_address(proxy=None):
            found = await real(proxy)
            return LevelTests.seen('192.0.2.50', 'AT') if found == bad else found
        closed = socket.socket()
        self.addCleanup(closed.close)
        closed.bind(('127.0.0.1', 0))
        with mock.patch.object(service_auto, 'exit_address', exit_address):
            lab.where[address[before], 1080] = closed.getsockname()[1]
            until(lambda: 'address_visible' in [row['code'] for row in self.ok('state')['events']], 40)
            until(lambda: self.ok('state')['session']['phase'] == 'blocked', 40)
            state = self.ok('state')
            self.assertEqual((state['shield']['now'], state['shield']['pair']), (None, None))
            self.assertEqual(self.reached('secret.test', state['session']['port']), set())

    def reached(self, name, port):
        """The servers that somebody who opens this site now would show it to."""
        with suppress(OSError), socket.create_connection(('127.0.0.1', port), 5) as raw:
            raw.settimeout(5)
            raw.sendall(f'CONNECT {name}:443 HTTP/1.1\r\nHost: {name}\r\n\r\n'.encode())
            raw.recv(4096)
            raw.sendall(b'hello')
            with suppress(OSError):
                raw.recv(4096)
        return {server for server, rows in self.lab.seen.items() if name in {host for host, _ in rows}}

    def test_tor_ends_and_comes_back(self):
        """A process with the control port of Tor and a way out over the lab, killed from outside."""
        lab, folder = self.lab, self.folder / 'Tor Browser' / 'tor'
        folder.mkdir(parents=True)
        out = lab.proxy('tor', '198.18.9.9', 'SE')
        program = folder / tor._EXE
        program.write_text(FAKE_TOR)
        plan = {'phases': [DONE], 'listeners': f'"127.0.0.1:{out}"'}
        (folder / 'fake.json').write_text(json.dumps(plan))
        (folder.parent / 'data').mkdir()
        (folder.parent / 'data' / 'geoip').write_text('')
        self.service.tor_available = lambda: True
        self.enterContext(mock.patch.object(tor, '_command', lambda path: [sys.executable, '-I', '-S', str(path)]))
        self.enterContext(mock.patch.object(tor, 'find', lambda: [str(program)]))

        def pid():
            return int([line for line in (folder / 'commands.log').read_text().splitlines() if line.startswith('PID')][-1].split()[1])
        self.assertEqual(self.start(allow_public=False, shield='tor')['result'], dict(way='tor'))
        state = self.ok('state')
        self.assertEqual((state['shield']['now'], state['session']['kill_switch']), ('tor', True))
        port, first = state['session']['port'], pid()
        self.assertEqual(self.reached('before.test', port), {'tor'})
        # It is gone, and it cannot start again at first: nothing goes out meanwhile.
        (folder / 'fake.json').write_text(json.dumps(dict(plan, exit=1)))
        for writer in list(lab.writers):
            lab.loop.call_soon_threadsafe(writer.transport.abort)
        server = next(found for found in lab.servers.values() if found.sockets and found.sockets[0].getsockname()[1] == out)
        lab.loop.call_soon_threadsafe(server.close)
        os.kill(first, getattr(signal, 'SIGKILL', signal.SIGTERM))      # Windows has one way to end a process, and it is hard.
        until(lambda: self.ok('state')['auto']['code'] == 'tor_failed', 60)
        # While the port passes from the dead way to the closed door, the view has no session for a moment.
        until(lambda: self.ok('state')['session']['phase'] == 'blocked', 10)
        self.assertIsNone(self.ok('state')['shield']['now'])
        self.assertEqual(self.reached('between.test', port), set())
        out = lab.proxy('tor again', '198.18.9.9', 'SE')
        (folder / 'fake.json').write_text(json.dumps(dict(plan, listeners=f'"127.0.0.1:{out}"')))
        with mock.patch.object(service_auto, 'PAUSE', (0.0, 0.0, 0.0)):
            self.service.auto._again = min(self.service.auto._again, time.monotonic())      # It would try in a minute.
            until(lambda: self.ok('state')['shield']['now'] == 'tor', 60)
        state = self.ok('state')
        self.assertNotEqual(pid(), first)
        self.assertEqual(self.reached('after.test', state['session']['port']), {'tor again'})

    def test_the_name_of_an_own_second_server_is_asked_only_by_the_first(self):
        lab = self.lab
        first, far = lab.proxy('mine', '198.51.100.7', 'PL'), lab.second('mine too', '203.0.113.7', 'JP', server='far.example.invalid')
        self.service.save_nodes([socks('Mine', '127.0.0.1', first), far])
        row = self.start(allow_public=False, shield='two')
        self.assertEqual(row['result'], dict(way='double'), (row, lab.seen))
        self.assertIn(('far.example.invalid', 1080), lab.seen['mine'], 'the core gave the name to the first server')
        pair = self.ok('state')['shield']['pair']
        self.assertEqual((pair['entry']['own'], pair['exit']['own'], pair['entry']['name']), (True, True, 'Mine'))


if __name__ == '__main__':
    unittest.main()
