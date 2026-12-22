"""The way without a key: imitated networks for each step of the ladder, its memory, its watch and the reserve."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import re
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock import (controller, desync, diagnose, handoff, public_nodes, service, service_auto,
                                     service_files, service_proxies, service_programs, service_sites, share)
from proxy_workbench.unblock.links import parse_link
from proxy_workbench.unblock.model import Node, UnblockError
from proxy_workbench.unblock.service_tools import Tool
from tests import test_unblock_service as base
from tests.test_unblock_service import link, until


ROOT = Path(service.__file__).resolve().parents[2]


def stranger(name, port=443, host='198.51.100.7'):
    return Node(name, parse_link(link(name, port, host=host)).options, 'public')


class Case(base.Case):
    """`opens`: names of the nodes that open every site. `bypass`: strategies that do."""

    def setUp(self):
        super().setUp()
        self.opens, self.bypass, self.active, self.asked = set(), set(), False, []
        self.lists, self.publication, self.slow = [stranger('Public', 444)], [], 0
        base.Session.alive = self.opens

        def look(found, nodes, sites, options, stopped, want):
            self.asked.append(sorted(node.name for node in nodes))
            for node in nodes:
                found.keep(node, dict.fromkeys(sites, None if node.name in self.opens else 'throttled'))
                found._show(found._recent(node))
            return [node for node in nodes if node.name in self.opens]

        async def probe(auto, strategy, sites):
            self.asked.append(strategy and strategy.name)
            return dict.fromkeys(sites, None if (strategy and strategy.name) in self.bypass else 'site_unreachable')

        async def whitelist():
            self.asked.append('network')
            names = () if self.active is None else ('vk.com',)
            return diagnose.WhitelistReport(self.active, 'high', names=names)

        async def collect(fetch, *, consent, limit=0, exclude=(), sources=None):
            self.asked.append(('collect', consent, sources))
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

        for patch in (mock.patch.object(service_sites.Sites, '_look', look),
                      mock.patch.object(service_auto.Auto, 'probe', probe),
                      mock.patch.object(diagnose, 'whitelist', whitelist),
                      mock.patch.object(public_nodes, 'collect', collect),
                      mock.patch.object(service_proxies, 'search', search),
                      mock.patch.object(service_proxies.Found, 'rows', lambda found: (
                          self.publication, list(self.publication), 'one')),
                      mock.patch.object(service_auto, 'PATIENCE', .1)):
            patch.start()
            self.addCleanup(patch.stop)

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
            own='chosen', without_server='skipped', public='skipped', proxies='skipped', reserve='skipped', tor='skipped'))
        self.assertNotIn(('search', ('www.wikipedia.org',)), self.asked)

    def test_without_a_server_when_the_bypass_opens_everything(self):
        self.bypass.add(desync.DEFAULTS[3].name)
        self.assertEqual(self.start()['result'], dict(way='without_server'))
        view = self.view()
        self.assertEqual((view['way'], view['mode']), ('without_server', 'blocked'))
        self.assertIn('googlevideo.com', view['domains'])       # A page of YouTube without it has no video.
        self.assertEqual(self.service.strategy().name, desync.DEFAULTS[3].name)
        self.assertEqual(self.steps()['own'], ('skipped', 'no_nodes'))
        self.assertEqual(self.ok('state')['options']['mode'], 'all')

    def test_an_open_network_needs_no_stranger(self):
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.start(allow_public=True)
        self.assertEqual(self.steps()['without_server'], ('chosen', 'already_open'))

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
        self.assertLess(order.index(('search', ('www.wikipedia.org',))), len(order) - 1)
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

        def look(found, nodes, sites, options, stopped, want):      # One server at a time.
            node = nodes[0]
            found.keep(node, dict.fromkeys(sites))
            return [node]
        with mock.patch.object(base.Session, 'start', fragile), mock.patch.object(service_sites.Sites, '_look', look):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual(sorted(name for names in tried for name in names), ['First', 'Second'])


class WatchTests(Case):
    def test_the_next_start_begins_with_what_worked_here(self):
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
            until(lambda: self.service.auto._task.done())
            self.opens.add('Mine')
            self.job('recheck')
            until(lambda: self.view()['way'] == 'key', 20)

    def test_a_new_key_takes_over_from_a_stranger(self):
        self.opens |= {'Public', 'Mine'}
        self.start(allow_public=True)
        self.ok('add', text=link('Mine'))
        until(lambda: self.view()['way'] == 'key')
        until(lambda: self.steps()['own'] == ('chosen', None))


class ReserveTests(Case):
    def refresh(self, nodes, alive):
        self.lists = nodes

        def check(data, given, **options):
            return [controller.Result(node, 9 if node.name in alive else None, None if node.name in alive else 'timeout')
                    for node in given]
        with mock.patch.object(controller, 'check', check):
            return self.job('reserve.refresh')

    def test_only_approved_addresses_and_the_alive_first(self):
        nodes = [stranger('Foreign', 1, '1.1.1.1'), stranger('Dead', 2, '5.255.255.70'), stranger('Alive', 3, '5.255.255.71'),
                 stranger('Name', 4, 'example.org')]
        self.assertIsNone(self.ok('state')['reserve'])
        self.assertEqual(self.refresh(nodes, {'Alive'})['code'], 'consent_required')
        self.ok('save_options', allow_public=True)
        lists = SimpleNamespace(find_address=lambda address: (('listed',) if str(address).startswith('5.') else (), ()))
        with mock.patch('proxy_workbench.unblock.whitelist.Lists', return_value=lists):
            self.assertEqual(self.refresh(nodes, {'Alive'})['result'], dict(count=2))
            self.assertEqual([node.name for node in self.service.reserve.nodes()], ['Alive', 'Dead'])
            self.assertIn(('collect', True, service_auto.RESERVE_SOURCES), self.asked)
            shown = self.ok('state')
            self.assertEqual(shown['reserve']['count'], 2)
            self.assertLess(abs(shown['reserve']['checked_at'] - time.time()), 60)
            self.assertNotIn(base.PASSWORD, json.dumps(shown))
            self.assertEqual(self.refresh([], set())['code'], 'public_sources_unavailable')
        self.assertEqual(self.ok('state')['reserve']['count'], 2, 'a failure must not empty it')
        if os.name == 'posix':
            self.assertEqual(self.service.reserve.path.stat().st_mode & 0o777, 0o600)
        self.active = True
        self.service.found(diagnose.WhitelistReport(True, 'high'))
        self.assertEqual(self.refresh(nodes, {'Alive'})['code'], 'whitelist_only')

    def test_the_known_sources_exist(self):
        rows = {item.id: item for item in public_nodes.catalog()}
        self.assertLessEqual(set(service_auto.RESERVE_SOURCES), rows.keys())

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


class PhoneTests(Case):
    def test_our_application_is_the_first_row(self):
        rows = self.ok('share.clients')['clients']
        self.assertEqual((rows[0]['id'], rows[0]['platform']), ('workbench-vpn', 'android'))
        self.assertRegex(rows[0]['install_url'], r'/releases/download/v([\d.]+)/workbench-vpn-\1-android-arm64\.apk$')
        self.assertTrue(all(row['install_qr'] is None or row['install_qr'].startswith('<svg') for row in rows))
        self.assertTrue(rows[0]['install_qr'])

    def test_the_kinds_are_those_of_the_phone(self):
        source = (ROOT / 'native/android-vpn/src/OpenNodes.java').read_text('utf-8')
        self.assertEqual(sorted(set(re.findall(r'\n\s+accept\("([a-z0-9]+)"', source))), list(service_files._PHONE_KINDS))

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
