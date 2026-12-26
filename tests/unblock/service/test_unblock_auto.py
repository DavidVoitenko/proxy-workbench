"""The way without a key: imitated networks for each step of the ladder, its memory, its watch and the reserve."""
from __future__ import annotations

import asyncio
import itertools
import json
import os
from pathlib import Path
import re
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.diagnosis import blocked_sites, diagnose
from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.ways import desync, whitelist
from proxy_workbench.unblock.sharing import handoff, share
from proxy_workbench.unblock.nodes import public_nodes
from proxy_workbench.unblock.service import (
    service, auto as service_auto, files as service_files, guard as service_guard, proxies as service_proxies,
    programs as service_programs, reserve as service_reserve, sites as service_sites, truth as service_truth,
)
from proxy_workbench.unblock.terminal import texts as service_texts
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service.tools import Tool
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_unblock_service import link, until


ROOT = Path(service.__file__).resolve().parents[3]


def stranger(name, port=443, host='198.51.100.7'):
    return Node(name, parse_link(link(name, port, host=host)).options, 'public')


class Case(base.Case):
    """`opens`: names of the nodes that open every site. `bypass`: strategies that do."""

    def setUp(self):
        super().setUp()
        self.opens, self.bypass, self.active, self.asked = set(), set(), False, []
        self.lists, self.publication, self.slow = [stranger('Public', 444)], [], 0
        self.first = []                                         # Servers of the lists that come before the others.
        self.portal = self.resolves = False

        async def portal(network):
            return self.portal

        async def names_answer(network):
            return self.resolves
        base.Session.alive = self.opens

        def look(found, nodes, sites, options, stopped, want, in_order=False):
            self.asked.append(sorted(node.name for node in nodes))
            for node in nodes:
                found.keep(node, dict.fromkeys(sites, None if node.name in self.opens else 'throttled'))
                found._show(found._recent(node))
            return [node for node in nodes if node.name in self.opens]

        async def probe(auto, strategy, sites):
            self.asked.append(strategy and strategy.name)
            return dict.fromkeys(sites, None if (strategy and strategy.name) in self.bypass else 'site_unreachable')

        async def whitelist(network=None):
            self.asked.append('network')
            names = () if self.active is None else ('vk.com',)
            return diagnose.WhitelistReport(self.active, 'high', names=names)

        async def collect(fetch, *, consent, limit=0, exclude=(), sources=None, early=None):
            self.asked.append(('collect', consent, sources))
            if early is not None and self.first:
                await early(self.first)
            await asyncio.sleep(self.slow)
            if not self.lists:
                raise UnblockError('public_sources_unavailable')
            return public_nodes.Collected(tuple(self.lists), ())

        async def search(found, sites, country, want, stopped, progress=None, seconds=180):
            self.asked.append(('search', tuple(sites)))
            await asyncio.sleep(self.slow)
            if stopped():
                self.asked.append('search stopped')
            self.publication = [dict(protocol='http', host='1.1.1.9', port=80, country='DE')]

        self.exits = {}                                         # What 1.1.1.1 would see: a node, or None for direct.

        async def exit_address(proxy=None):
            self.asked.append('address')
            session = self.sessions[-1] if proxy else None
            found = self.exits.get(session.now.name if session else None) if self.exits else (
                '203.0.113.200' if proxy else '203.0.113.5')
            return service_auto.Address(found) if type(found) is str else found     # The real answer has a country, or None for it.

        self.real_look, self.real_whitelist = service_sites.Sites._look, diagnose.whitelist
        for patch in (mock.patch.object(service_auto, 'exit_address', exit_address),
                      mock.patch.object(service_sites.Sites, '_look', look),
                      mock.patch.object(service_auto.Auto, 'probe', probe),
                      mock.patch.object(diagnose, 'whitelist', whitelist),
                      mock.patch.object(diagnose, 'portal', portal),
                      mock.patch.object(diagnose, 'names_answer', names_answer),
                      mock.patch.object(public_nodes, 'collect', collect),
                      mock.patch.object(service_proxies, 'search', search),
                      mock.patch.object(service_proxies.Found, 'rows', lambda found: (
                          self.publication, list(self.publication), 'one')),
                      # The addresses of documentation stand for the internet here.
                      mock.patch.object(public_nodes, 'public_host', lambda name: not name.startswith(('192.168.', '127.'))),
                      mock.patch.object(service_auto, 'PATIENCE', .1)):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.service.close)     # Before the patches end: its watch would ask the real internet.

    def start(self, **fields):
        return self.job('auto.start', **{'system_proxy': False, **fields})

    def steps(self):
        return {row['way']: (row['state'], row['code']) for row in self.ok('state')['auto']['steps']}


class LadderTests(Case):
    def test_an_own_key_comes_first(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.assertFalse(self.ok('state')['auto']['asked'])
        row = self.start(allow_public=True)
        self.assertEqual((row['state'], row['result']), ('done', dict(way='own')), row)
        self.assertEqual((self.view()['way'], self.view()['phase']), ('key', 'connected'))
        state = self.ok('state')
        self.assertEqual({key: state['auto'][key] for key in ('asked', 'running', 'code')},
                         dict(asked=True, running=False, code=None))
        self.assertEqual((state['options']['auto'], state['options']['allow_public']), (True, True))
        self.assertEqual({way: found for way, (found, _) in self.steps().items()}, dict(
            own='chosen', without_server='skipped', public='skipped', warp='skipped', proxies='skipped', reserve='skipped',
            tor='skipped'))
        self.assertNotIn(('search', ('telegram.org',)), self.asked)

    def test_without_a_server_when_the_bypass_opens_everything(self):
        self.bypass.add(desync.DEFAULTS[3].name)
        self.assertEqual(self.start()['result'], dict(way='without_server'))
        view = self.view()
        self.assertEqual((view['way'], view['mode']), ('without_server', 'blocked'))
        # Only listed names take the bypass. Without a choice of the person that is everything known to be blocked.
        self.assertLessEqual({'googlevideo.com', 'gstatic.com', *blocked_sites.BLOCKED, *blocked_sites.COMPANIONS,
                              *itertools.chain(*blocked_sites.COMPANIONS.values())}, set(view['domains']))
        self.assertEqual(self.service.strategy().name, desync.DEFAULTS[3].name)
        self.assertEqual(self.steps()['own'], ('skipped', 'no_nodes'))
        self.assertEqual(self.ok('state')['options']['mode'], 'all')

    def test_a_chosen_site_joins_the_bypass_and_closes_no_other(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.start(must_open=['news.example.org'])
        self.assertEqual(self.view()['domains'][0], 'news.example.org')
        self.assertLessEqual({'youtube.com', 'instagram.com', 'fbcdn.net'}, set(self.view()['domains']))

    def test_the_blocked_sites_are_those_of_the_phone(self):
        source = (ROOT / 'native/android-vpn/engine/policy.go').read_text('utf-8')
        self.assertEqual(re.search(r'const listed = `([^`]*)`', source).group(1).split(), list(blocked_sites.BLOCKED))

    def test_every_ai_service_that_is_checked_is_in_the_list(self):
        presets = json.loads((ROOT / 'proxy_workbench/data/service_sets.json').read_text('utf-8'))['presets']
        checked = {host for preset in presets for host in preset.get('access', {}).get('hosts', ())}
        named = {'grok.com', 'x.ai', 'perplexity.ai', 'deepseek.com', 'midjourney.com', 'mistral.ai', 'copilot.microsoft.com', 'copilot.com'}
        for host in checked | named:
            self.assertTrue(any(('.' + host).endswith('.' + name) for name in blocked_sites.BLOCKED), host)

    def test_an_open_network_needs_no_stranger(self):
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.start(allow_public=True)
        self.assertEqual(self.steps()['without_server'], ('chosen', 'already_open'))

    def test_after_the_yes_to_servers_the_way_without_one_is_a_fallback(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.opens.add('Public')
        for _ in range(2):                                      # Also when the other way has worked here before.
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
            self.ok('stop')
            self.phase('stopped')
        self.opens.clear()
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='without_server'))
        self.assertEqual(self.steps()['public'][0], 'failed')
        self.ok('stop')
        self.phase('stopped')
        self.opens.add('Public')
        self.service.sites.clear()
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'), 'a fallback is not remembered')
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.start(allow_public=False)['result'], dict(way='without_server'))

    def refusing(self, site, direct='site_refused', opens=()):
        """Eight public servers open everything but `site`, which refuses those that are not in `opens`."""
        self.lists = [stranger(f'Public {number}', 443, f'5.0.0.{number}') for number in range(1, 9)]
        self.opens |= {node.name for node in self.lists}        # They answer. What a site says is another matter.
        looks = self.looks = []

        def look(found, nodes, sites, options, stopped, want, in_order=False):
            looks.append(tuple(sites))
            good = []
            for node in nodes:
                if stopped():
                    break
                codes = {name: 'site_refused' if name == site and node.name not in opens else None for name in sites}
                found.keep(node, codes)
                found._show(codes)
                good += [] if any(codes.values()) else [node]
            return good

        async def visits(network, sites, timeout, found=None):
            return {name: direct if name == site else None for name in sites}
        self.enterContext(mock.patch.object(service_sites.Sites, '_look', look))
        self.enterContext(mock.patch.object(service_sites, 'visits', visits))

    def test_a_site_of_ours_that_refuses_everybody_condemns_no_server(self):
        """Wikipedia once refused every request of an Ubuntu, and 119 working servers were thrown away."""
        self.refusing('www.wikipedia.org')
        row = self.start(allow_public=True)
        self.assertEqual((row['state'], row['result']), ('done', dict(way='public')), row)
        instead = (*blocked_sites.SITES[1:], blocked_sites.SPARE[0])
        self.assertEqual(self.looks, [blocked_sites.SITES, instead])
        self.assertEqual([row['site'] for row in self.view()['checks']], list(instead))
        # The watch asks the same sites, or the connection would be given up a few minutes later.
        self.assertEqual(self.service.sites.wanted(self.service.connection.settings), instead)

    def test_a_site_that_opens_here_or_through_one_server_stays_required(self):
        self.refusing('www.wikipedia.org', direct=None)         # It looks at the address of the server.
        self.assertEqual(self.start(allow_public=True)['code'], 'nothing_worked')
        self.assertEqual({looked for looked in self.looks}, {blocked_sites.SITES})
        from proxy_workbench.unblock.nodes import spread
        seed = self.service.spread_seed()
        third = sorted(self.lists, key=lambda node: spread.hash_key(seed, node.key))[2].name
        self.refusing('www.wikipedia.org', opens={third})
        self.service.sites.clear()
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual(self.view()['current']['name'], third)

    def test_a_site_of_the_person_stays_required_and_is_named_as_the_reason(self):
        self.refusing('picky.test')
        row = self.start(allow_public=True, must_open=['picky.test', 'news.test'])
        self.assertEqual((row['code'], row['reason']), ('sites_not_open', 'site_refuses_all'))
        self.assertEqual({looked for looked in self.looks}, {('picky.test', 'news.test')})

    def test_a_refusal_of_a_site_of_ours_is_an_answer_without_a_server(self):
        async def probe(auto, strategy, sites):
            return {site: 'site_refused' if site == 'www.wikipedia.org' else None for site in sites}
        with mock.patch.object(service_auto.Auto, 'probe', probe):
            self.assertEqual(self.start(allow_public=False)['result'], dict(way='without_server'))
            self.assertEqual(self.steps()['without_server'], ('chosen', 'already_open'))
            self.ok('stop')
            self.phase('stopped')
            self.assertEqual(self.start(allow_public=False, must_open=['www.wikipedia.org'])['code'], 'sites_not_open')

    def test_public_servers_only_with_a_consent(self):
        self.opens.add('Public')
        row = self.start(allow_public=False)
        self.assertEqual((row['code'], self.ok('state')['auto']['code']), ('nothing_worked', 'nothing_worked'))
        self.assertEqual([self.steps()[way] for way in ('public', 'proxies', 'reserve')], [('skipped', 'consent_required')] * 3)
        self.assertFalse([item for item in self.asked if type(item) is tuple], 'something was downloaded')
        self.assertEqual((self.view()['running'], self.adapter.writes, self.sessions), (False, [], []))
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual((self.view()['way'], self.view()['current']['name']), ('public', 'Public'))
        self.assertIn(('collect', True, None), self.asked)

    def test_found_proxies_are_the_next_step(self):
        self.opens.add('DE · 1.1.1.9')
        row = self.start(allow_public=True, must_open=['needed.test'])
        self.assertEqual(row['result'], dict(way='proxies'))
        self.assertEqual(self.steps()['public'], ('failed', 'sites_not_open'))
        self.assertIn(('search', ('needed.test',)), self.asked)
        self.assertEqual([row['site'] for row in self.view()['checks']], ['needed.test'])

    def test_a_limited_network_uses_the_reserve_first(self):
        self.active = True
        self.service.reserve.save([stranger('Kept')], 1000)
        self.opens.add('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        self.assertEqual((self.view()['way'], self.view()['current']['name']), ('public', 'Kept'))
        self.assertFalse([item for item in self.asked if item[:1] == ('search',)], 'nothing can be searched here')
        # The reserve is not a part of the person's list.
        self.assertNotIn('Kept', [node['name'] for node in self.ok('state')['nodes']])

    def test_a_limited_network_without_a_way_leads_to_the_wizard(self):
        self.active = True
        self.assertEqual(self.start(allow_public=True)['code'], 'entry_needed')
        steps = self.steps()
        self.assertEqual((steps['reserve'], steps['without_server']), (('failed', 'reserve_empty'), ('skipped', 'whitelist_only')))
        self.assertEqual((self.view()['code'], self.view()['running']), ('entry_needed', False))

    def test_the_needed_sites_decide_the_code(self):
        self.assertEqual(self.start(allow_public=True, must_open=['needed.test'])['code'], 'sites_not_open')
        self.active = None
        self.service.finding = None
        row = self.start(allow_public=True)
        self.assertEqual((row['code'], row['reason']), ('nothing_worked', 'offline'))

    def test_tor_is_the_last_and_not_started_before(self):
        node = Node.build(dict(type='socks5', server='127.0.0.1', port=9), 'Tor')
        started = []

        def tor_start(found, **options):
            started.append(list(self.asked))

            async def close():
                pass
            tool = Tool(lambda: dict(progress=100), close)
            found.loop.run(found.hold('tor', tool))
            tool.node = node
        self.opens.add('Tor')
        with mock.patch.object(self.service, 'tor_available', return_value=True), \
                mock.patch.object(service_programs, 'tor_start', tor_start):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='tor'))
        self.assertIn(['DE · 1.1.1.9'], started[0])             # Everything else had been tried by then.
        self.assertEqual(self.view()['current']['tool'], 'tor')

    def test_the_next_step_gets_ready_during_the_test_of_this_one(self):
        self.slow = .3
        begun = time.monotonic()
        self.start(allow_public=True)
        order = [item for item in self.asked if type(item) is tuple or item == 'network' or type(item) is list]
        self.assertLess(order.index(('collect', True, None)), order.index(['Public']))
        self.assertLess(order.index(('search', ('telegram.org',))), len(order) - 1)
        self.assertLess(time.monotonic() - begun, 6)

    def test_a_cancelled_search_leaves_nothing(self):
        self.slow = 30
        ident = self.ok('auto.start', allow_public=True, system_proxy=False)['job']
        until(lambda: self.steps().get('public', ('',))[0] == 'trying')
        self.assertEqual((self.view()['phase'], self.view()['running']), ('checking', True))
        self.ok('cancel', job=ident)
        until(lambda: not self.ok('state')['auto']['running'])
        until(lambda: not self.view()['running'])
        self.assertEqual((self.sessions, self.adapter.writes), ([], []))
        self.ok('auto.start', allow_public=True, system_proxy=False)
        until(lambda: self.steps().get('public', ('',))[0] == 'trying')
        self.ok('stop')
        until(lambda: self.ok('state')['jobs'][-1]['state'] == 'cancelled')
        self.assertFalse(self.view()['running'])

    def test_the_component_is_installed_by_the_same_press(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        installed = [False]
        self.service.core = lambda: dict(installed=installed[0], version='v1', download_bytes=5)

        def install(found, job, path=None):
            installed[0] = True
            return 'v1'
        with mock.patch.object(service_files, 'install_core', install):
            self.assertEqual(self.start()['state'], 'done')
        self.assertTrue(installed[0])

    def test_the_download_shows_its_bytes_on_the_search_and_ends_with_it(self):
        """The real installer runs here, only the network is imitated: a stand-in once hid a missing method."""
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        installed, seen = [False], []
        self.service.core = lambda: dict(installed=installed[0], version='v1', download_bytes=5)

        def install(data, *, guard, progress, **more):
            guard(None)
            progress(3, 5)
            seen.append([(row['done'], row['total']) for row in self.ok('state')['jobs'] if row['action'] == 'auto.start'])
            installed[0] = True
            return dict(ok=True, version='v1')
        with mock.patch('proxy_workbench.vpn.distribution.install', install):
            self.assertEqual(self.start()['state'], 'done')
        self.assertEqual(seen, [[(3, 5)]])
        self.assertEqual([row['done'] for row in self.ok('state')['jobs'] if row['action'] == 'auto.start'], [0])

    def test_an_ordinary_start_climbs_when_there_is_no_key(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.ok('save_options', auto=True)
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertEqual(self.view()['way'], 'without_server')
        self.ok('stop')
        self.phase('stopped')
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.ok('start', system_proxy=False)                    # With a key it is an ordinary start.
        self.phase('connected')
        self.assertEqual((self.view()['way'], self.ok('state')['auto']['steps']), ('key', []))


    def test_a_server_that_dies_after_its_test_is_replaced_in_the_same_step(self):
        self.lists = [stranger('First', 1), stranger('Second', 2)]
        self.opens |= {'First', 'Second'}
        tried, start = [], base.Session.start

        def fragile(session, nodes, options):
            tried.append([node.name for node in nodes])
            if len(tried) == 1:
                raise UnblockError('no_working_node')
            return start(session, nodes, options)

        def look(found, nodes, sites, options, stopped, want, in_order=False):      # One server at a time.
            node = nodes[0]
            found.keep(node, dict.fromkeys(sites))
            return [node]
        with mock.patch.object(base.Session, 'start', fragile), mock.patch.object(service_sites.Sites, '_look', look):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual(sorted(name for names in tried for name in names), ['First', 'Second'])


class AddressTests(Case):
    def setUp(self):
        super().setUp()
        self.exits = {None: '203.0.113.5', 'Public': '203.0.113.9', 'Mine': '203.0.113.8'}

    def hidden(self):
        return self.view()['address_hidden']

    def test_an_open_network_does_not_end_the_search(self):
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.opens.add('Public')
        self.assertIsNone(self.hidden())
        self.start()
        self.assertEqual((self.view()['way'], self.hidden()), ('without_server', False))
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.start(allow_public=True, hide_address=True)['result'], dict(way='public'))
        self.assertEqual(self.steps()['without_server'][0], 'skipped')
        until(self.hidden)
        self.assertTrue(self.ok('state')['options']['hide_address'])
        self.ok('stop')
        self.phase('stopped')
        # Two memories, and who has agreed to servers expects one, however open the network is.
        self.assertEqual(self.start(hide_address=False)['result'], dict(way='public'))

    def test_where_nothing_is_closed_and_no_server_works_it_is_no_failure(self):
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='without_server'))
        steps = self.steps()
        self.assertEqual(list(steps), list(service_auto.WITH_SERVERS))
        self.assertEqual((steps['without_server'], steps['public'][0], steps['proxies'][0], steps['tor'][0]),
                         (('chosen', 'already_open'), 'failed', 'failed', 'skipped'))
        self.assertFalse(self.ok('state')['auto']['address_open'], 'the person has just pressed the button')

    def test_without_another_way_nothing_stays_on(self):
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.assertEqual(self.start(hide_address=True)['code'], 'nothing_worked')
        self.assertFalse(self.view()['running'])
        self.assertNotIn('already_open', json.dumps(self.ok('state')['auto']))

    def test_a_change_while_connected_looks_again(self):
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.start(allow_public=True)
        self.assertEqual(self.view()['way'], 'without_server')
        self.opens.add('Public')
        self.service.sites.clear()
        port = self.view()['port']
        self.ok('save_options', hide_address=True)
        until(lambda: self.view()['way'] == 'public' and not self.ok('state')['auto']['running'])
        until(self.hidden)
        self.assertEqual((self.view()['port'], len(self.sessions)), (port, 1))
        self.asked.clear()
        self.ok('save_options', hide_address=True)
        time.sleep(.2)
        self.assertNotIn('network', self.asked, 'the same value is not a change')
        self.ok('save_options', hide_address=False)
        time.sleep(.3)
        self.assertEqual((self.view()['way'], self.hidden()), ('public', True), 'what hides and works is not taken away')

    def test_a_change_during_the_search_does_not_end_the_job(self):
        self.slow = .5
        self.opens.add('Public')
        self.bypass.add(None)
        ident = self.ok('auto.start', allow_public=True, system_proxy=False, must_open=['needed.test'])['job']
        until(lambda: self.steps())
        self.ok('save_options', hide_address=True)
        row = until(lambda: next((row for row in self.ok('state')['jobs'] if row['id'] == ident
                                  and row['state'] != 'running'), None))
        self.assertEqual(row['result'], dict(way='public'), row)

    def test_a_present_way_that_hides_is_kept(self):
        self.opens.add('Public')
        self.start(allow_public=True)
        until(lambda: self.hidden() is True)                    # Measured a moment after the connection.
        self.asked.clear()
        self.ok('save_options', hide_address=True)
        time.sleep(.3)
        self.assertNotIn('network', self.asked)
        self.assertEqual((self.view()['phase'], self.view()['way']), ('connected', 'public'))

    def test_a_server_in_the_same_network_does_not_count(self):
        self.ok('add', text='\n'.join((link('Home'), link('Abroad', 444))))
        self.opens |= {'Home', 'Abroad'}
        self.exits = {None: '203.0.113.5', 'Home': '203.0.113.5', 'Abroad': '203.0.113.99'}
        self.assertEqual(self.start(hide_address=True)['result'], dict(way='own'))
        self.assertEqual((self.view()['current']['name'], self.hidden()), ('Abroad', True))
        checks = {node['name']: node['checks'][0]['code'] for node in self.ok('state')['nodes']}
        self.assertEqual(checks, dict(Home='address_visible', Abroad=None))
        self.assertNotIn('203.0.113', json.dumps(self.ok('state')) + (self.data / 'unblock/service.json').read_text())

    def test_it_is_measured_without_the_wish_too(self):
        self.ok('add', text=link('Home'))
        self.opens.add('Home')
        self.exits = {None: '203.0.113.5', 'Home': '203.0.113.5'}
        self.start()
        until(lambda: self.hidden() is False)
        self.assertEqual((self.view()['phase'], self.view()['way']), ('connected', 'key'))      # It was not asked for.

    def test_a_new_node_is_measured_and_replaced(self):
        self.ok('add', text='\n'.join((link('Abroad'), link('Home', 444), link('Other', 445))))
        self.opens |= {'Abroad', 'Home', 'Other'}
        self.exits = {None: '203.0.113.5', 'Abroad': '203.0.113.9', 'Home': '203.0.113.5', 'Other': '203.0.113.7'}
        self.start(hide_address=True)
        self.assertEqual(self.view()['current']['name'], 'Abroad')
        self.opens.discard('Abroad')
        self.sessions[0].settle()                               # The core moves on by itself.
        until(lambda: (self.view()['current'] or {}).get('name') == 'Other' and self.hidden())

    def test_only_listed_sites_leave_the_address_visible(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.ok('start', mode='blocked', domains=['needed.test'], system_proxy=False)
        self.phase('connected')
        self.assertIs(self.hidden(), False)
        with mock.patch.object(service_guard, 'FIRST', .05):
            self.ok('start', mode='all', system_proxy=False)
            until(lambda: self.hidden() is True)
        self.assertIn('address', self.asked, 'hidden is said only after a look')
        self.ok('stop')
        self.phase('stopped')
        self.start(hide_address=True)
        self.ok('save_options', mode='blocked')
        self.start(hide_address=True)
        self.assertEqual((self.view()['mode'], self.hidden()), ('all', True))

    def test_nothing_is_said_before_somebody_has_looked(self):
        self.ok('add', text=link('Abroad', host='198.51.100.9'))
        self.opens.add('Abroad')
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertIsNone(self.hidden(), 'a public address of the server is no proof')

    def test_an_unknown_answer_is_no_yes(self):
        self.ok('add', text='\n'.join((link('Silent'), link('Abroad', 444))))
        self.opens |= {'Silent', 'Abroad'}
        self.exits = {None: '203.0.113.5', 'Abroad': '203.0.113.99', 'Silent': None}
        self.assertEqual(self.start(hide_address=True)['result'], dict(way='own'))
        self.assertEqual((self.view()['current']['name'], self.hidden()), ('Abroad', True))
        self.ok('stop')
        self.phase('stopped')
        self.exits['Abroad'] = None
        self.assertEqual(self.start(hide_address=True)['state'], 'failed')
        self.assertFalse(self.view()['running'])
        checks = {node['name']: node['checks'][0]['code'] for node in self.ok('state')['nodes']}
        self.assertEqual(checks, dict(Silent='address_unknown', Abroad='address_unknown'))
        self.assertEqual(self.start(hide_address=False)['result'], dict(way='own'))
        self.assertIsNone(self.hidden())
        until(lambda: self.ok('state')['truth']['address'] == 'checking')
        with mock.patch.object(service_truth, 'PATIENCE', 0):
            self.assertEqual(self.ok('state')['truth']['address'], 'unknown')
        # What may be expected of a server decides something, but it is never shown.
        for server, known in (('162.159.193.7', None), ('engage.cloudflareclient.com', None), ('198.51.100.9', True)):
            node = Node('Tunnel', parse_link('wireguard://'
                        'YWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE%3D@' + server + ':2408?publickey='
                        'YmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmI%3D&address=172.16.0.2/32#Tunnel').options, 'personal')
            with mock.patch.object(self.service, 'find', return_value=node):
                self.assertIs(self.service.connection.presumed(), known, server)
                self.assertIsNone(self.hidden())

    def test_the_address_of_a_strangers_server_is_proof_enough(self):
        self.opens.add('Public')
        self.exits = {'Public': '198.51.100.7'}                 # Nothing tells the own address in this network.
        self.assertEqual(self.start(allow_public=True, hide_address=True)['result'], dict(way='public'))
        self.assertTrue(self.hidden())


class ExitAddressTests(unittest.TestCase):
    def ask(self, text, status=200):
        class Client:
            def __init__(self, **options):
                self.options = options

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                pass

            async def get(self, url):
                asked.append((url, self.options['proxy'], self.options['trust_env']))
                return SimpleNamespace(status_code=status, text=text)
        asked = []
        with mock.patch('httpx.AsyncClient', Client):
            found = asyncio.run(service_auto.exit_address('http://127.0.0.1:1'))
        self.assertEqual(asked[0], ('https://1.1.1.1/cdn-cgi/trace', 'http://127.0.0.1:1', False))
        self.assertEqual(len(asked), 1 if 'fl=' in text or 'warp=on' in text else 2)
        return found

    def test_the_answer(self):
        self.assertEqual(self.ask('fl=1\nip=203.0.113.5\nwarp=off\n'), '203.0.113.5')
        self.assertIsNone(self.ask('ip=203.0.113.5\nwarp=on\n'))
        self.assertIsNone(self.ask('ip=203.0.113.5\nwarp=off\n', 403))
        self.assertIsNone(self.ask('<html>sign in</html>'))

    def test_a_silent_door_does_not_hold_up_the_other(self):
        async def door(host, proxy, allow_warp):
            asked.append(host)
            if host == '1.1.1.1':
                await asyncio.sleep(30)
            return (service_auto.Address('203.0.113.5'),)
        asked, begun = [], time.monotonic()
        with mock.patch.object(service_auto, '_door', door), mock.patch.object(service_auto, '_NEXT_DOOR', .05):
            self.assertEqual(asyncio.run(service_auto.exit_address('http://127.0.0.1:9')), '203.0.113.5')
        self.assertLess(time.monotonic() - begun, 10)
        self.assertEqual(asked, ['1.1.1.1', 'www.cloudflare.com'])

    def test_an_address_of_the_other_kind_never_wins_by_being_quicker(self):
        """The own address is compared with that behind a server. IPv4 against IPv6 says nothing, and a pair of two
        servers would take the person's own address for a strange one."""
        def ask(proxy, slow):
            async def door(host, proxy, allow_warp):
                asked.append(host)
                if host == '1.1.1.1':
                    await asyncio.sleep(.2)
                    return (service_auto.Address(slow),) if slow else None
                return (service_auto.Address('2001:4860:4860::8844'),)
            asked = []
            with mock.patch.object(service_auto, '_door', door), mock.patch.object(service_auto, '_NEXT_DOOR', .02):
                return asyncio.run(service_auto.exit_address(proxy)), asked
        self.assertEqual(ask(None, '203.0.113.5'), ('203.0.113.5', ['1.1.1.1']), 'the own address is not in a hurry')
        self.assertEqual(ask('http://127.0.0.1:9', '203.0.113.5')[0], '203.0.113.5', 'the slower IPv4 answer counts')
        self.assertEqual(ask('http://127.0.0.1:9', '')[0], '2001:4860:4860::8844', 'better than nothing')
        self.assertEqual(ask(None, '')[0], '2001:4860:4860::8844')


class WatchTests(Case):
    def test_the_next_start_begins_with_what_worked_here(self):
        self.service.network = lambda: 'this network'           # A computer of a test run may not know its own.
        self.opens.add('Public')
        self.start(allow_public=True)
        self.ok('stop')
        self.phase('stopped')
        self.asked.clear()
        self.assertEqual(self.start()['result'], dict(way='public'))
        self.assertEqual([item for item in self.asked if type(item) is list][0], ['Public'])
        self.assertNotIn(desync.DEFAULTS[0].name, self.asked)
        saved = json.dumps(self.service.private.get('auto_ways'))
        self.assertNotIn(self.service.network(), saved)
        self.service.network = lambda: 'another network'
        self.assertIsNone(self.service.auto._remembered())

    def test_a_connection_with_one_server_looks_for_a_second_at_once(self):
        """The quick start takes the first server that opens the sites. A stranger's one may be gone in a minute."""
        asked = []
        self.service.sites.soon = asked.append
        self.opens.add('Public')
        for size, wanted in ((1, 2), (3, 20)):
            with self.subTest(size), mock.patch.object(self.service.connection, 'health', lambda: dict.fromkeys(range(size))):
                asked.clear()
                self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
                self.assertIn(wanted, asked)
                self.assertNotIn({2: 20, 20: 2}[wanted], asked)
                self.ok('stop')
                self.phase('stopped')

    def test_it_goes_on_when_the_way_dies(self):
        self.opens.add('Public')
        self.start(allow_public=True)
        self.opens.clear()
        self.opens.add('DE · 1.1.1.9')
        self.sessions[0].phase = 'no_node'
        until(lambda: (self.view()['current'] or {}).get('name') == 'DE · 1.1.1.9', 20)
        self.assertIn('looking_for_another_way', self.codes())
        until(lambda: not self.ok('state')['auto']['running'])
        self.assertEqual((len(self.sessions), self.steps()['proxies']), (1, ('chosen', None)))     # The same port.

    def test_it_waits_for_the_network(self):
        self.opens.add('Public')
        self.start(allow_public=True)
        self.sessions[0].phase = 'offline'
        time.sleep(.5)
        self.assertNotIn('looking_for_another_way', self.codes())

    def test_the_bypass_is_watched_too(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.start()
        answers = [dict.fromkeys(service_auto.SITES)]

        async def visits(network, sites, timeout, found=None):
            for site in sites:
                found and found(site, answers[-1].get(site))
            return {site: answers[-1].get(site) for site in sites}
        with mock.patch.object(service_sites, 'visits', visits):
            self.assertTrue(all(row['ok'] for row in self.job('recheck')['result']['checks']))
            self.assertNotIn('looking_for_another_way', self.codes())
            answers.append({service_auto.SITES[0]: 'throttled'})
            self.ok('add', text=link('Mine'))
            until(lambda: self.service.auto._task and self.service.auto._task.done())
            self.assertEqual(self.view()['way'], 'without_server')      # The new key opens nothing yet.
            self.opens.add('Mine')
            self.bypass.clear()
            self.job('recheck')
            until(lambda: self.view()['way'] == 'key', 20)

    def test_a_new_key_takes_over_from_a_stranger(self):
        self.opens |= {'Public', 'Mine'}
        self.start(allow_public=True)
        self.ok('add', text=link('Mine'))
        until(lambda: self.view()['way'] == 'key')
        until(lambda: self.steps()['own'] == ('chosen', None))


class PromiseTests(Case):
    """"Stay offline if the connection drops" and "Entire computer" need a server. Nobody loses them in silence."""

    REASONS = dict(kill_switch='kill_switch_needs_server', device='device_needs_server', hide_address='address_visible')

    def test_the_button_leaves_out_the_way_that_cannot_keep_them(self):
        self.bypass |= {None, desync.DEFAULTS[0].name}
        for name, reason in self.REASONS.items():
            for consent in (False, True):
                for given in (True, False):                     # In the press itself, or saved before.
                    with self.subTest(name, consent=consent, given=given):
                        self.ok('save_options', **{**dict.fromkeys(self.REASONS, False), name: not given})
                        row = self.start(allow_public=consent, **({name: True} if given else {}))
                        self.assertEqual((row['code'], self.steps()['without_server']), ('nothing_worked', ('skipped', reason)))
                        self.assertFalse(self.view()['running'])
                        self.assertNotIn(desync.DEFAULTS[0].name, self.asked)
                        self.assertNotIn('already_open', json.dumps(self.ok('state')['auto']))
                        self.assertIn(reason, service_texts.TEXT)

    def test_a_server_keeps_them(self):
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True, kill_switch=True)['result'], dict(way='public'))
        self.assertTrue(self.view()['kill_switch'] and self.sessions[-1].closes)

    def test_when_the_server_dies_they_are_not_given_up(self):
        for name in ('kill_switch', 'device'):
            with self.subTest(name):
                self.bypass |= {None, desync.DEFAULTS[0].name}
                self.opens.add('Public')
                self.service.sites.clear()
                self.assertEqual(self.start(allow_public=True, **{name: True})['result'], dict(way='public'))
                before = self.codes().count('nothing_worked')
                self.opens.clear()
                self.sessions[-1].phase = 'no_node'
                until(lambda before=before: self.codes().count('nothing_worked') > before, 20)
                self.assertNotEqual(self.view()['way'], 'without_server')
                self.assertNotIn('address_open', self.codes())
                self.ok('stop')
                self.phase('stopped')
                self.ok('save_options', **{name: False})

    def test_beside_a_vpn_for_the_whole_computer_the_next_servers_are_tried(self):
        """Nothing can be tested outside of it, so every server is tried in it, and a dead one is not chosen again."""
        self.lists = [stranger(name, 440 + index) for index, name in enumerate(('Public', *(f'Dead {n}' for n in range(30)), 'Last'))]
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True, device=True)['result'], dict(way='public'))
        self.assertTrue(self.service.connection.captured())
        self.opens.clear()
        self.opens.add('Last')
        self.sessions[-1].phase = 'no_node'
        until(lambda: (self.view()['current'] or {}).get('name') == 'Last', 20)
        until(lambda: not self.ok('state')['auto']['running'])
        self.assertEqual((self.view()['phase'], self.view()['device'], self.codes().count('looking_for_another_way')),
                         ('connected', True, 1))

    def test_a_tick_while_the_way_without_a_server_is_on_looks_for_one(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.start(allow_public=True)
        self.assertEqual(self.view()['way'], 'without_server')
        self.opens.add('Public')
        self.service.sites.clear()
        self.ok('save_options', kill_switch=True)
        until(lambda: self.view()['way'] == 'public' and not self.ok('state')['auto']['running'])
        self.assertTrue(self.view()['kill_switch'])
        self.asked.clear()
        self.ok('save_options', kill_switch=False)              # The server stays, whatever is ticked now.
        time.sleep(.3)
        self.assertEqual(self.view()['way'], 'public')
        self.assertNotIn('network', self.asked, 'no new search')     # The address of a new server is looked at anyway.

    def test_a_wish_that_comes_while_a_search_in_vain_ends_is_looked_for(self):
        """The consent was given a moment after the last step. The person must not have to press the button once more."""
        connection, end = self.service.connection, self.service.connection.give_up
        for hidden in (False, True):
            with self.subTest(hidden=hidden):
                begun, told = threading.Event(), threading.Event()

                async def give_up(begun=begun, told=told):
                    begun.set()
                    while not told.is_set():
                        await asyncio.sleep(.005)
                    await end()
                self.opens.add('Public')
                self.service.sites.clear()
                self.ok('save_options', allow_public=False)
                with mock.patch.object(connection, 'give_up', give_up):
                    self.addCleanup(told.set)
                    self.ok('auto.start', allow_public=False, hide_address=hidden, system_proxy=True)
                    self.assertTrue(begun.wait(20))
                    self.ok('save_options', allow_public=True)
                    until(lambda: self.service.auto._changed, 20)
                    told.set()
                    self.assertEqual(self.phase('connected', 20)['way'], 'public')
                until(lambda: not self.ok('state')['auto']['running'])
                self.assertNotIn('nothing_worked', self.codes(), 'nobody is told of a failure that is none')
                self.ok('stop')
                self.phase('stopped')

    def test_one_click_in_the_tray_keeps_them_too(self):
        sent = []
        fake = SimpleNamespace(options=lambda: self.service.options(), usable=self.service.usable, act=sent.append)
        switch = next(value.switch for value in vars(service).values() if hasattr(value, 'switch') and hasattr(value, 'brief'))
        for wish, alone in ((False, True), (True, False)):
            self.ok('save_options', auto=False, kill_switch=wish)
            switch(SimpleNamespace(service=fake), True)
            self.assertEqual(sent[-1], dict(action='start', without_server=alone))


class CountryTests(Case):
    def setUp(self):
        super().setUp()
        self.lists = [stranger('🇳🇱 One', 444), stranger('🇩🇪 Two', 445), stranger('🇳🇱 Three', 446)]
        self.opens |= {'🇳🇱 One', '🇩🇪 Two', '🇳🇱 Three', 'Berlin'}

    def seen(self, name, country, address='198.51.100.200'):
        self.exits[name] = service_auto.Address(address)
        self.exits[name].country = country

    def test_only_servers_of_the_country_and_never_silently_another_one(self):
        self.ok('add', text=link('Berlin'))
        self.seen('🇳🇱 One', 'FR')                              # Its title is wrong: sites see it in France.
        self.seen('🇳🇱 Three', 'NL')
        self.assertEqual(self.start(allow_public=True, country='nl')['result'], dict(way='public'))
        self.assertEqual(self.view()['current']['name'], '🇳🇱 Three')
        looked = {name for item in self.asked if type(item) is list for name in item}
        self.assertEqual(looked, {'🇳🇱 One', '🇳🇱 Three'})
        self.assertEqual(self.steps()['without_server'][0], 'skipped')
        self.assertEqual(self.ok('state')['options']['country'], 'NL')

    def test_the_country_of_a_free_server_is_always_told(self):
        """Also without a choice, when the own address is not known, and when the first answer is lost."""
        self.lists = [stranger('No name', 444)]
        self.opens.add('No name')
        real, answers = service_auto.exit_address, []

        async def lost(proxy=None):
            found = await real(proxy)
            answers.append(proxy)
            return None if proxy is None or sum(map(bool, answers)) == 1 else found
        self.seen('No name', 'NL')
        with mock.patch.object(service_auto, 'exit_address', lost), mock.patch.object(service_auto, 'LEARN', (0, .2, .5)):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
            until(lambda: self.ok('state')['nodes'][0]['country'] == 'NL')
        row = self.ok('state')['nodes'][0]
        self.assertTrue(row['country_checked'])
        asked = len(answers)
        time.sleep(.6)
        self.assertEqual(len(answers), asked, 'what is known is not asked again')

    def test_a_country_where_nothing_works_says_so(self):
        self.seen('🇳🇱 One', 'FR')
        self.seen('🇳🇱 Three', 'DE')
        self.bypass |= {None, desync.DEFAULTS[0].name}
        row = self.start(allow_public=True, country='NL')
        self.assertEqual((row['code'], row['reason']), ('nothing_worked', 'no_server_there'))
        self.assertIn(self.steps()['public'], (('failed', 'other_country'), ('failed', 'no_nodes')))
        self.assertFalse(self.view()['running'])

    def test_own_servers_of_the_country_come_first(self):
        self.ok('add', text=link('Berlin'))
        self.seen('Berlin', 'DE')
        self.assertEqual(self.start(allow_public=True, country='DE')['result'], dict(way='own'))


class BehindTests(Case):
    """Half of the web stands behind one company, and it refuses many servers of strangers."""

    def scan(self, nodes, lesser, closed=(), want=3, few=0):
        """The real scan with an imitated core. `lesser` do not open the site behind the company."""
        visited = {}

        class Core:
            def listen(self, port):
                pass

        async def visits(network, sites, timeout, found=None):
            visited[network] = list(sites)
            rows = {site: 'site_refused' if network in closed or network in lesser and site == service_sites.BEHIND else None
                    for site in sites}
            for site, code in rows.items():
                found(site, code)
            return rows
        shown = []
        scan = service_sites._Scan(None, ['a.test', 'b.test'], timeout=1, want=want, dns=None, cancelled=None,
                                   on_result=None, on_site=lambda node, site, code: shown.append(site),
                                   network=lambda port, login: named[login[0]].name)
        named = {f'n{index}': node for index, node in enumerate(nodes)}
        scan._load, scan.parallel, scan.few = lambda core, nodes, password: named, 1, few
        with mock.patch.object(service_sites, 'visits', visits):
            scan._run(Core(), nodes)
        self.assertEqual(set(shown), {'a.test', 'b.test'}, 'the page shows only what the person needs')
        return {row.node.name: (row.ok, row.behind) for row in scan.results.values()}, visited

    def test_it_is_asked_of_strangers_and_is_no_condition(self):
        mine = Node('Mine', parse_link(link('Mine')).options, 'personal')
        found, visited = self.scan([mine, stranger('Good'), stranger('Lesser', 444)], {'Lesser'})
        self.assertEqual(found, dict(Mine=(True, None), Good=(True, True), Lesser=(True, False)))
        self.assertEqual((len(visited['Mine']), len(visited['Good'])), (2, 3))

    def test_a_lesser_server_does_not_end_the_scan(self):
        nodes = [stranger(name, 440 + index) for index, name in enumerate(('L1', 'L2', 'G1', 'G2', 'G3', 'Late'))]
        found, _ = self.scan(nodes, {'L1', 'L2'}, want=3)
        self.assertEqual(sum(behind for ok, behind in found.values()), 3)
        self.assertNotIn('Late', found)
        many = [stranger(f'L{index}', 440 + index) for index in range(40)]
        found, _ = self.scan(many, {node.name for node in many}, want=3)
        self.assertLessEqual(len(found), 3 * service_sites.WANT + 1, 'it has an end where nobody opens it')

    def test_two_good_servers_do_not_wait_for_a_third_and_lesser_ones_do_not_count(self):
        nodes = [stranger(name, 440 + index) for index, name in enumerate(('L1', 'L2', 'G1', 'G2', 'Late'))]
        with mock.patch.object(controller, 'QUIET', -1):
            found, _ = self.scan(nodes, {'L1', 'L2'}, want=5, few=2)
        self.assertEqual(list(found), ['L1', 'L2', 'G1', 'G2'])

    def test_those_that_open_it_come_first_and_the_others_only_without_a_choice(self):
        nodes = [stranger(name, 440 + index) for index, name in enumerate(('L1', 'G1', 'L2', 'G2', 'G3'))]
        self.opens |= {node.name for node in nodes}
        sites, settings = self.service.sites, {**self.service.options(), 'ladder': True, 'needed': ['a.test']}

        def choose(lesser):
            sites.clear()
            sites._behind = {node.key: node.name not in lesser for node in nodes}
            return [node.name for node in sites.choose(nodes, settings, None, lambda: False, budget=5, want=3)]
        self.assertEqual(choose({'L1', 'L2'}), ['G1', 'G2', 'G3'])
        self.assertEqual(choose({'L1', 'L2', 'G2', 'G3'}), ['G1', 'L1', 'L2', 'G2', 'G3'])
        self.assertEqual(choose(set()), ['L1', 'G1', 'L2', 'G2', 'G3'])


class ReserveTests(Case):
    def refresh(self, nodes, alive):
        self.lists = nodes

        def check(data, given, **options):
            return [controller.Result(node, alive.get(node.name), None if node.name in alive else 'timeout')
                    for node in given]
        with mock.patch.object(controller, 'check', check), \
                mock.patch.object(desync.Resolver, 'resolve', side_effect=UnblockError('dns_failed')):
            return self.job('reserve.refresh')

    def approved(self, *starts):
        listed = whitelist.Listed('one', 'sim', '2026-12-01', '5.0.0.0/8', False)
        lists = SimpleNamespace(find_name=lambda name: (), find_address=lambda address: (
            (listed,) if str(address).startswith(starts) else (), ()))
        return mock.patch('proxy_workbench.unblock.ways.whitelist.Lists', return_value=lists)

    def names(self):
        return [node.name for node in self.service.reserve.nodes()]

    def test_every_live_server_with_the_likely_ones_first(self):
        delays = dict(Slow=90, Fast=5, Approved=50, Name=20)
        nodes = [stranger('Slow', 1, '1.1.1.1'), stranger('Fast', 2, '1.1.1.2'), stranger('Dead', 3, '5.255.255.70'),
                 stranger('Approved', 4, '5.255.255.71'), stranger('Name', 5, 'example.org')]
        self.assertIsNone(self.ok('state')['reserve'])
        self.assertEqual(self.refresh(nodes, delays)['code'], 'consent_required')
        self.ok('save_options', allow_public=True)
        with self.approved('5.'):
            self.assertEqual(self.refresh(nodes, delays)['result'], dict(count=4))
            self.assertEqual(self.names(), ['Approved', 'Fast', 'Name', 'Slow'])
            self.assertIn(('collect', True, service_reserve.RESERVE_SOURCES), self.asked)
            shown = self.ok('state')
            self.assertEqual((shown['reserve']['count'], shown['reserve']['approved']), (4, 1))
            self.assertLess(abs(shown['reserve']['checked_at'] - time.time()), 60)
            self.assertNotIn(base.PASSWORD, json.dumps(shown))
            self.service.reserve.mark(nodes[0].key[:16])
            self.assertEqual(self.names(), ['Approved', 'Slow', 'Fast', 'Name'])
            self.refresh(nodes, delays)
            self.assertEqual(self.names(), ['Approved', 'Slow', 'Fast', 'Name'], 'what has worked is not forgotten')
            self.assertEqual(self.refresh([], {})['code'], 'public_sources_unavailable')
            self.assertEqual(self.refresh(nodes, {})['code'], 'no_working_node')
        self.assertEqual(self.ok('state')['reserve']['count'], 4, 'a failure must not empty it')
        if os.name == 'posix':
            self.assertEqual(self.service.reserve.path.stat().st_mode & 0o777, 0o600)
        self.active = True
        self.service.found(diagnose.WhitelistReport(True, 'high'))
        self.assertEqual(self.refresh(nodes, delays)['code'], 'whitelist_only')

    def test_it_is_bounded(self):
        with self.approved('5.'):
            self.service.reserve.save([*(stranger(f'N{number}', 1000 + number) for number in range(250)),
                                       stranger('Approved', 4, '5.255.255.71')], 1000)
        self.assertEqual((len(self.names()), self.names()[0]), (service_reserve.RESERVE_SIZE, 'Approved'))

    def test_a_limited_network_tries_them_in_that_order(self):
        self.active = True
        with self.approved('5.'):
            self.service.reserve.save([stranger('Unknown', 1, '1.1.1.1'), stranger('Approved', 2, '5.255.255.71')], 1000)
        self.opens.add('Unknown')                               # It gets through for a reason nobody knows.
        order = []
        choose = service_sites.Sites.choose

        def watched(found, nodes, *args, **options):
            order.append([node.name for node in found._service.ranked(nodes, args[0])])
            return choose(found, nodes, *args, **options)
        with mock.patch.object(service_sites.Sites, 'choose', watched), self.approved('5.'):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        self.assertEqual(order[0], ['Approved', 'Unknown'])
        self.assertEqual(self.view()['current']['name'], 'Unknown')
        self.assertEqual(self.service.reserve._worked(), [self.view()['current']['id']])

    def test_a_long_reserve_keeps_its_order_in_the_first_test(self):
        nodes = [stranger(f'N{number}', 1000 + number) for number in range(40)]
        rows = [controller.Result(node, 100 - number, None) for number, node in enumerate(nodes)]
        seen = []

        class Scan:
            results = {}

            def __init__(self, *args, **options):
                pass

            def stopped(self):
                return False

            def run(self, part):
                seen.append([node.name for node in part])
        sites = service_sites.Sites(self.service)
        with mock.patch.object(controller, 'check', return_value=rows), mock.patch.object(controller, 'Cores'), \
                mock.patch.object(service_sites, '_Scan', Scan):
            options = self.service.connection.options(self.service.options())
            for in_order in (True, False):
                self.real_look(sites, nodes, ('a.test',), options, lambda: False, 3, in_order=in_order)
        expected = [row.node.name for row in controller.rank(rows, seed=self.service.spread_seed())]
        self.assertEqual((seen[0][:2], seen[1]), (['N0', 'N1'], expected))

    def test_the_known_sources_exist(self):
        rows = {item.id: item for item in public_nodes.catalog()}
        self.assertLessEqual(set(service_reserve.RESERVE_SOURCES), rows.keys())

    def test_it_is_renewed_once_a_day_while_the_consent_stands(self):
        reserve = self.service.reserve
        self.assertFalse(reserve.due() or self.service.waiting())
        self.ok('save_options', allow_public=True)
        self.assertFalse(reserve.due(), 'public servers alone are not a wish for a reserve')
        reserve.save([stranger('Kept')], time.time() - 90000)
        self.assertTrue(reserve.due() and self.service.waiting())
        reserve.save([stranger('Kept')], time.time() - 100)
        self.assertFalse(reserve.due())
        reserve.save([stranger('Kept')], time.time() - 90000)
        self.ok('save_options', allow_public=False)
        self.assertFalse(reserve.due() or self.service.waiting())

    def test_it_travels_and_stays_a_strangers_server(self):
        self.ok('add', text=link('Mine'))
        self.assertEqual(self.act('handoff.create', reserve=True)['code'], 'consent_required')
        self.ok('save_options', allow_public=True)
        self.assertEqual(self.act('handoff.create', reserve=True)['code'], 'reserve_empty')
        self.service.reserve.save([stranger('Kept'), stranger('Other', 445)], 1000)
        made = self.ok('handoff.create', ids=[self.ident('Mine')], reserve=True)
        self.assertEqual(made['nodes'], 3)
        self.service.reserve.path.unlink()
        taken = self.ok('handoff.open', path=made['path'], password=made['password'], keep=True)
        self.assertEqual((taken['added'], taken['duplicates'], taken['reserve']), (0, 1, 2))
        self.assertEqual([node['name'] for node in self.ok('state')['nodes']], ['Mine'])
        self.assertEqual({node.source for node in self.service.reserve.nodes()}, {'public'})

    def test_a_running_tor_alone_does_not_hold_the_reserve_back(self):
        self.ok('add', text='socks5://127.0.0.1:9050#Tor\n' + link('Mine'))
        self.ok('save_options', allow_public=True)
        self.service.reserve.save([stranger('Kept')], 1000)
        tor, left = [self.ident('Tor')], [dict(id=self.ident('Tor'), code='local_only')]
        made = self.ok('handoff.create', ids=tor, reserve=True)
        self.assertEqual((made['nodes'], made['skipped']), (1, left))
        pages = []

        def page(sources, export, **options):
            pages.append((sources, export))
            return SimpleNamespace(warnings=[], network={})

        async def show(found, page):
            return dict(url='http://192.0.2.1/')
        with mock.patch('proxy_workbench.unblock.sharing.handoff_page.HandoffPage', page), \
                mock.patch.object(service_files, '_show', show):
            alone = self.ok('handoff.page', ids=tor, reserve=True)
            both = self.ok('handoff.page', ids=[*tor, self.ident('Mine')], reserve=True)
        self.assertEqual((alone['skipped'], both['skipped']), (left, left))
        self.assertIsNone(pages[0][1])                          # No key for another application, only `pool.pwb`.
        self.assertEqual(pages[1][1].count, 1)
        counts = [len(handoff.unpack_nodes(sources[0].content, reply['password']).nodes)
                  for (sources, _), reply in zip(pages, (alone, both), strict=True)]
        self.assertEqual(counts, [1, 2])


class PhoneTests(Case):
    def test_our_application_is_the_first_row(self):
        rows = self.ok('share.clients')['clients']
        self.assertEqual((rows[0]['id'], rows[0]['platform']), ('workbench-vpn', 'android'))
        self.assertRegex(rows[0]['install_url'], r'/releases/download/v([\d.]+)/workbench-vpn-\1-android-arm64\.apk$')
        self.assertTrue(all(row['install_qr'] is None or row['install_qr'].startswith('<svg') for row in rows))
        self.assertTrue(rows[0]['install_qr'])

    def test_the_kinds_are_those_of_the_phone(self):
        source = (ROOT / 'native/android-vpn/src/servers/OpenNodes.java').read_text('utf-8')
        self.assertEqual(sorted(set(re.findall(r'\n\s+accept\("([a-z0-9]+)"', source))), list(service_files._PHONE_KINDS))

    def test_a_proxy_of_a_stranger_stays_here(self):
        """The phone would use it by itself, and its owner and the network could read along."""
        self.ok('save_options', allow_public=True)
        proxy = dict(type='socks5', port=1080)
        own, foreign = (Node.build(dict(proxy, server=host), host, source)
                        for host, source in (('198.51.100.8', 'personal'), ('198.51.100.9', 'public')))
        self.service.save_nodes([own])
        self.service.store.save_public([foreign])
        ids = [node.key[:16] for node in (own, foreign)]
        texts = []
        with mock.patch.object(share, 'qr_svg', lambda text: texts.append(text) or '<svg'):
            made = self.ok('share', ids=ids, client='workbench-vpn')
        self.assertEqual((made['count'], made['skipped']), (1, [dict(id=ids[1], code='unsupported_node')]))
        self.assertEqual([node.server for node in handoff.unpack_nodes(handoff.join_chunks(texts)).nodes], ['198.51.100.8'])

    def test_codes_for_our_application(self):
        self.ok('add', text='\n'.join(link(f'Key {number}', 1000 + number) for number in range(12)))
        ids = [node['id'] for node in self.ok('state')['nodes']]
        texts = []
        draw = share.qr_svg
        with mock.patch.object(share, 'qr_svg', lambda text: texts.append(text) or draw(text)):
            one = self.ok('share', ids=ids[:1], client='workbench-vpn')
            self.assertEqual((one['count'], one['codes'], one['qr_svg'][:4]), (1, None, '<svg'))
            self.assertEqual(self.act('share', client='workbench-vpn', reserve=True)['code'], 'consent_required')
            self.ok('save_options', allow_public=True)
            self.service.reserve.save([stranger('Kept')], 1000)
            texts.clear()
            many = self.ok('share', ids=ids, client='workbench-vpn', reserve=True)
        self.assertEqual((many['count'], many['qr_svg'], len(many['codes'])), (13, None, len(texts)))
        found = handoff.unpack_nodes(handoff.join_chunks(texts[::-1])).nodes
        self.assertEqual(([node.source for node in found].count('public'), len(found)), (1, 13))
        self.assertEqual(self.act('share', ids=ids, client='happ', reserve=True)['code'], 'invalid_request')


if __name__ == '__main__':
    unittest.main()
