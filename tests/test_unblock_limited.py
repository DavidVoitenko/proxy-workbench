"""Limits that come and go several times a day: the ladder, its memory, the own entry and the way back.

The network is imitated by `Case` of the ladder tests: `active` says whether only approved sites open now.
"""
from __future__ import annotations

import asyncio
import time
import unittest
from unittest import mock

from proxy_workbench.unblock import desync, entry_wizard, service_auto, service_sites, whitelist
from proxy_workbench.unblock.model import Node, UnblockError
from proxy_workbench.unblock.links import parse_link
from proxy_workbench.unblock.profile import Options
from tests import test_unblock_auto as ladder, test_unblock_service as base
from tests.test_unblock_auto import stranger
from tests.test_unblock_service import link, until


class Case(ladder.Case):
    def setUp(self):
        super().setUp()
        for name, value in dict(LOOK_AGAIN=.2, TWICE=.1).items():
            if hasattr(service_auto, name):
                patch = mock.patch.object(service_auto, name, value)
                patch.start()
                self.addCleanup(patch.stop)

    def reserve(self, *names):
        self.service.reserve.save([stranger(name, 1000 + index) for index, name in enumerate(names)], 1000)

    def stop(self):
        self.ok('stop')
        self.phase('stopped')

    def own_entry(self, delay=80):
        """Two servers of the person, ready in the wizard. `delay` is the answer through both."""
        near, far = (Node(name, parse_link(link(name, port, host=host)).options, 'personal')
                     for name, port, host in (('Entry', 443, '87.228.101.7'), ('Exit', 443, '198.51.100.9')))
        options = Options(mode='except', chain=(near.key, far.key), direct_domains=('vk.com',))
        test = self

        class Wizard:
            relay = 'relay'

            def connection(self):
                return (near, far), options

            async def watch(self):
                return
                yield

        def chain_delay(data, relay, **options):
            test.asked.append('entry')
            return test.delay
        self.delay = delay
        self.service.folder.mkdir(parents=True, exist_ok=True)
        (self.service.folder / 'entry.json').write_text('{}')
        self.service.wizard = Wizard()
        patch = mock.patch.object(entry_wizard, 'chain_delay', chain_delay)
        patch.start()
        self.addCleanup(patch.stop)

        class Alive:
            def __contains__(self, name):               # The exit answers only behind the entry.
                return name in test.opens or name == 'Exit' and bool(test.sessions[-1].options.chain)

        async def visits(network, sites, timeout, found=None):
            for site in sites:
                found and found(site, None)
            return dict.fromkeys(sites)
        for patch in (mock.patch.object(base.Session, 'alive', Alive()),
                      mock.patch.object(service_sites, 'visits', visits)):
            patch.start()
            self.addCleanup(patch.stop)
        return near, far


class Flapping(Case):
    def test_the_second_press_in_the_same_limited_network_uses_the_reserve_again(self):
        self.active = True
        self.reserve('Kept')
        self.opens.add('Kept')
        for _ in range(2):
            self.service.finding = None                         # An hour later, or after a restart.
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'), self.steps())
            self.stop()

    def test_limits_that_begin_during_a_connection_are_seen_at_once(self):
        self.reserve('Kept')
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.active = True                                      # The look of the start said `open` a moment ago.
        self.opens.clear()
        self.opens.add('Kept')
        self.sessions[0].phase = 'no_node'
        until(lambda: (self.view()['current'] or {}).get('name') == 'Kept', 20)
        self.assertEqual(self.ok('state')['auto']['network'], 'limited')
        self.assertEqual(len(self.sessions), 1, 'the port and the settings of the computer stay')

    def test_what_works_is_remembered_for_each_state_of_one_network(self):
        self.reserve('Kept')
        self.bypass.add(desync.DEFAULTS[0].name)
        self.opens.add('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='without_server'))
        self.stop()
        self.active, self.service.finding = True, None
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        self.stop()
        self.active, self.service.finding = False, None
        self.asked.clear()
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='without_server'))
        self.assertNotIn(['Kept'], self.asked)

    def test_a_step_that_cannot_work_under_limits_ends_when_they_are_seen(self):
        self.reserve('Kept')
        self.bypass.add(desync.DEFAULTS[0].name)
        self.start(allow_public=True)
        self.stop()
        self.active, self.service.finding = True, None
        self.opens.add('Kept')

        async def silent(auto, strategy, sites):
            await service_auto.asyncio.sleep(5)
            return dict.fromkeys(sites, 'site_unreachable')
        with mock.patch.object(service_auto.Auto, 'probe', silent):
            begun = time.monotonic()
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        self.assertLess(time.monotonic() - begun, 3)

    def test_it_returns_to_the_ordinary_way_when_the_limits_end(self):
        self.active = True
        self.reserve('Kept')
        self.bypass.add(desync.DEFAULTS[0].name)
        self.opens.add('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        time.sleep(.6)
        self.assertEqual(self.view()['way'], 'public', 'the limits are still there')
        self.active = False
        until(lambda: self.view()['way'] == 'without_server', 20)
        self.assertEqual(self.sessions[0].log.count('stop'), 0, 'there was no gap')
        self.assertEqual(self.ok('state')['auto']['network'], 'open')
        until(lambda: self.steps()['without_server'][0] == 'chosen')
        self.assertIn('whitelist_off', self.codes())

    def test_one_open_look_or_no_ordinary_way_changes_nothing(self):
        self.active = True
        self.reserve('Kept')
        self.opens.add('Kept')
        self.start(allow_public=True)
        self.active = False
        time.sleep(1.5)
        view = self.view()
        self.assertEqual((view['phase'], view['current']['name'], view['code']), ('connected', 'Kept', None))
        self.assertNotIn('nothing_worked', self.codes())


class Bypass(Case):
    def test_programs_that_get_nothing_through_the_bypass_cause_a_look_at_once(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.reserve('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='without_server'))
        count = dict(self.service.connection._helper[0].state(), total=4, bytes_down=900)
        opened = [True]

        async def visits(network, sites, timeout, found=None):
            row = dict.fromkeys(sites, None if opened[0] else 'site_unreachable')
            for site, code in row.items():
                found and found(site, code)
            return row
        with mock.patch.object(service_sites, 'visits', visits), mock.patch.object(service_auto, 'SILENCE', .5), \
                mock.patch.object(desync.Proxy, 'state', lambda proxy: dict(count)):
            time.sleep(2.5)
            count.update(total=5)                               # One request without an answer proves nothing.
            time.sleep(2.5)
            self.assertNotIn('looking_for_another_way', self.codes())
            self.active, opened[0] = True, False
            self.bypass.clear()
            self.opens.add('Kept')
            count.update(total=9)
            until(lambda: self.view()['way'] == 'public', 20)
        self.assertEqual(self.ok('state')['auto']['network'], 'limited')


class ReserveOrder(Case):
    def likely(self, *rows):
        lists = whitelist.Lists([
            whitelist.Source('phone', 'subnets', 'sim', '2026-12-01', ('5.8.0.0/24',)),
            whitelist.Source('people', 'subnets', 'community', '2026-12-01', ('5.9.0.0/24', '5.9.1.0/24')),
            whitelist.Source('names', 'names', 'sim', '2026-12-01', ('vk.com',))])
        nodes = [Node.build(dict(type='vless', server=server, port=port, uuid='u', tls=True, servername=name), label)
                 for label, server, port, name in rows]
        with mock.patch.object(whitelist, 'Lists', return_value=lists):
            found, approved = service_auto._likely(nodes)
        return [node.name for node in found], len(approved)

    def test_evidence_first_then_one_of_each_subnet(self):
        self.assertEqual(self.likely(
            ('unknown', '1.1.1.1', 443, 'vk.com'), ('people', '5.9.0.1', 443, 'vk.com'),
            ('people again', '5.9.0.2', 443, 'vk.com'), ('phone', '5.8.0.1', 443, 'a.com'),
            ('phone again', '5.8.0.2', 443, 'a.com'), ('best', '5.8.0.3', 443, 'vk.com'),
            ('neighbour', '5.9.1.1', 8443, 'a.com')),
            (['best', 'people', 'neighbour', 'phone', 'people again', 'phone again', 'unknown'], 6))

    def test_a_server_name_becomes_an_address_while_the_network_is_open(self):
        class Resolver:
            async def resolve(self, name):
                if name != 'known.example.org':
                    raise UnblockError('dns_not_found')
                return ('2001:4860:4860::8888', '8.8.8.8')

            async def close(self):
                pass
        rows = [Node.build(dict(type='vless', server=server, port=443, uuid='u', tls=True, network='ws'), server)
                for server in ('known.example.org', 'lost.example.org', '8.8.4.4')]
        found = asyncio.run(service_auto._pinned(rows, Resolver()))
        self.assertEqual([node.server for node in found], ['8.8.8.8', 'lost.example.org', '8.8.4.4'])
        self.assertEqual((found[0].sni, found[0].options['ws-opts']['headers'], found[0].source),
                         ('known.example.org', {'Host': 'known.example.org'}, rows[0].source))


class OwnEntry(Case):
    def test_one_button_uses_the_two_servers_of_the_person(self):
        near, far = self.own_entry()
        self.active = True
        self.assertEqual(self.start()['result'], dict(way='own'), self.steps())
        view = self.view()
        self.assertEqual((view['way'], view['phase']), ('chain', 'connected'))
        self.assertEqual(list(self.sessions[0].options.chain), [near.key[:16], far.key[:16]])
        self.assertEqual((self.sessions[0].options.mode, list(self.sessions[0].options.direct_domains)),
                         ('except', ['vk.com']))

    def test_in_an_open_network_one_server_is_enough(self):
        self.own_entry()
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.assertEqual(self.start()['result'], dict(way='own'))
        self.assertEqual(self.view()['way'], 'key')

    def test_a_dead_entry_leads_to_the_reserve(self):
        self.own_entry(delay=None)
        self.active = True
        self.reserve('Kept')
        self.opens.add('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))

    def test_to_hide_the_address_no_site_goes_around_the_entry(self):
        self.own_entry()
        self.active = True
        self.assertEqual(self.start(hide_address=True)['result'], dict(way='own'))
        self.assertEqual((self.sessions[0].options.mode, list(self.sessions[0].options.direct_domains)), ('all', []))

    def test_it_returns_to_the_key_and_comes_back(self):
        self.own_entry()
        self.ok('add', text=link('Mine'))
        self.active = True
        self.assertEqual(self.start()['result'], dict(way='own'))
        self.assertEqual(self.view()['way'], 'chain')
        self.opens.add('Mine')
        self.active = False
        until(lambda: self.view()['way'] == 'key', 20)
        self.active = True
        self.opens.clear()
        self.sessions[0].phase = 'no_node'
        until(lambda: self.view()['way'] == 'chain', 20)
        self.assertEqual(self.sessions[0].log.count('stop'), 0)


if __name__ == '__main__':
    unittest.main()
