"""A choice of a country: where a server is, what the page gets, and that only servers there are used."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace
from unittest import mock
from urllib.parse import quote

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import public_nodes
from proxy_workbench.unblock.service import (
    auto as service_auto, countries as service_countries, service as service_service, sites as service_sites, steps as service_steps,
)
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from tests.unblock.service import test_unblock_auto as auto
from tests.unblock.service.test_unblock_service import Case, Session, link, until


class Countries(Case):
    def add(self, *titles):
        self.ok('add', text='\n'.join(link(quote(title), 443 + n, host=f'198.51.100.{n + 1}') for n, title in enumerate(titles)))
        return {row['name']: row for row in self.ok('state')['nodes']}

    def public(self, title, number, host='203.0.113.5'):
        node = Node(title, parse_link(link('x', 1000 + number, host=host)).options, 'public')
        self.service.store.save_public([node], replace=False)
        return node

    def test_a_title_is_read_as_a_flag_a_word_or_a_code(self):
        for title, code in (('🇳🇱 Fast 1', 'NL'), ('🇪🇺 🇫🇮 Fast', 'FI'), ('🇪🇺 Fast', None), ('🇺🇸_US_美国->🇫🇷_FR_法国', 'FR'), ('德国_DBD265', 'DE'), ('Амстердам, Нидерланды', 'NL'), ('Frankfurt #2', 'DE'), ('US-east 3', 'US'), ('[PL] warsaw', 'PL'),
                            ('Hong Kong 1', 'HK'), ('Южная Корея', 'KR'), ('WS in TLS', None), ('My server', None), ('PLUS plan', None)):
            with self.subTest(title=title):
                self.assertEqual(service_countries.from_title(title), code)

    def test_the_database_counts_more_than_a_title_and_the_check_more_than_both(self):
        node = self.public('🇳🇱 says so', 1)
        self.assertEqual(service_countries.of(self.service, node), 'NL')
        database = SimpleNamespace(lookup=lambda address: 'DE' if address == '203.0.113.5' else None)
        self.service.application = SimpleNamespace(geo=lambda: database, geo_cache=('stamp', database))
        self.assertEqual(service_countries.of(self.service, node), 'DE')
        self.service.private.set(countries={node.key[:16]: 'FR'})
        self.assertEqual(service_countries.of(self.service, node), 'FR')

    def test_the_page_gets_countries_with_the_best_speed_and_own_ones_first(self):
        nodes = self.add('Berlin', 'No place')
        self.assertEqual((nodes['Berlin']['country'], nodes['No place']['country']), ('DE', None))
        slow, fast, claim = self.public('Finland 1', 1), self.public('Helsinki 2', 2), self.public('Tokyo', 3)
        self.service.remember([controller.Result(slow, 300), controller.Result(fast, 40), controller.Result(claim, 10)])
        # Tokyo answers, but nobody has seen it in Japan: that is no working server of the country.
        service_countries.seen(self.service, {node.key[:16]: 'FI' for node in (slow, fast)})
        self.ok('save_options', allow_public=True)
        reply = self.ok('countries')
        self.assertEqual([(row['country'], row['own'], row['working'], row['latency_ms']) for row in reply['countries']],
                         [('DE', 1, 0, None), ('FI', 0, 2, 40), ('JP', 0, 0, None)])
        self.assertNotIn('DE', reply['usual'])
        self.assertIn('NL', reply['usual'])

    def test_only_servers_of_the_chosen_country_are_used(self):
        self.add('Berlin', 'Paris', 'No place')
        self.public('Germany free', 1)
        self.ok('save_options', country=' de ')
        self.assertEqual(self.ok('state')['options']['country'], 'DE')
        self.assertEqual([node.name for node in self.service.usable(True)], ['Berlin', 'Germany free'])
        self.assertEqual([node.name for node in self.service.usable(False)], ['Berlin'])
        self.ok('save_options', country='')
        self.assertEqual(len(self.service.usable(True)), 4)
        self.assertEqual(self.act('save_options', country='Germany')['code'], 'invalid_country')

    def test_another_country_leaves_the_server_that_was_picked_by_hand(self):
        Session.alive = {'Germany', 'Netherlands'}
        self.connect('Germany', 'Netherlands')
        current = lambda: (self.view()['current'] or {}).get('name')        # noqa: E731
        for way in ('start', 'save_options'):
            with self.subTest(way=way):
                self.ok('select', id=self.ident('Germany'))
                until(lambda: current() == 'Germany')
                self.ok(way, country='NL')
                self.ok('start')
                until(lambda: current() == 'Netherlands')
                self.ok('select', id=self.ident('Netherlands'))
                self.ok('start', country='NL')
                self.assertEqual(self.view()['selected'], self.ident('Netherlands'), 'the same country changes nothing')
                self.ok('start', country='')
                until(lambda: self.view()['phase'] == 'connected' and self.view()['selected'] is None)

    def test_another_country_is_another_address(self):
        options = self.service.options()
        self.assertFalse(service_auto._tuned(options)['hide_address'])
        chosen = service_auto._tuned({**options, 'country': 'NL', 'mode': 'blocked'})
        self.assertEqual((chosen['hide_address'], chosen['mode']), (True, 'all'))


def server(title, number, host=None):
    return Node(title, parse_link(link('x', 1000 + number, host=host or f'203.0.113.{number}')).options, 'public')


class ListsTests(Case):
    """What the public lists hold, read once for all countries."""

    def setUp(self):
        super().setUp()
        self.found, self.complete, self.asked = [], True, 0

        async def collect(fetch, *, consent, limit=0, exclude=(), sources=None, early=None):
            self.asked += 1
            self.limit = limit
            if not self.found:
                raise UnblockError('public_sources_unavailable')
            state = 'ok' if self.complete else 'failed'
            await early(self.found[:1])
            self.first = len(self.service.lists.nodes)
            return public_nodes.Collected(tuple(self.found), (public_nodes.Report('one', state, None, 1, {}),))
        patch = mock.patch.object(public_nodes, 'collect', collect)
        patch.start()
        self.addCleanup(patch.stop)

    def counts(self, reply):
        return {row['country']: row['count'] for row in reply['countries']}

    def test_every_country_of_the_lists_with_its_number_and_only_after_the_consent(self):
        self.found = [server('🇳🇱 a', 1), server('🇳🇱 b', 2), server('🇳🇱 same server', 2), server('🇰🇭 c', 3), server('Who knows', 4)]
        reply = self.ok('countries')
        self.assertEqual((reply['countries'], reply['due'], reply['read_at']), ([], False, None))
        self.assertGreaterEqual(set(reply['usual']), set(service_countries.NAMES), 'every one can be found before that')
        self.assertEqual(self.job('countries.read')['code'], 'consent_required')
        self.assertEqual(self.asked, 0)
        self.ok('save_options', allow_public=True)
        self.assertTrue(self.ok('countries')['due'])
        reply = self.job('countries.read')['result']
        self.assertEqual((self.counts(reply), reply['unnamed'], reply['due']), (dict(NL=2, KH=1), 1, False))
        self.assertEqual(self.limit, public_nodes.MAX_LISTED)
        self.assertNotIn('KH', reply['usual'])
        self.assertTrue(all(row['working'] == 0 and row['latency_ms'] is None for row in reply['countries']))
        self.job('countries.read')
        self.assertEqual(self.asked, 1, 'a second look needs no second download')
        # After a restart the numbers are still here, without a single address in the file.
        text = self.service.lists.path.read_text('utf-8')
        self.assertNotIn('203.0.113', text)
        self.assertEqual(json.loads(text)['counts'], {'NL': 2, 'KH': 1, '': 1})
        self.service.close()
        self.service = self.make()
        self.assertEqual(self.counts(self.ok('countries')), dict(NL=2, KH=1))

    def test_a_failure_keeps_what_was_known(self):
        self.ok('save_options', allow_public=True)
        self.assertEqual(self.job('countries.read')['code'], 'public_sources_unavailable')
        self.found = [server('🇳🇱 a', 1), server('🇫🇮 b', 2)]
        self.job('countries.read')
        self.service.lists.at = 0
        self.found, self.complete = [server('🇳🇱 c', 3)], False
        self.assertEqual(self.counts(self.job('countries.read')['result']), dict(NL=2, FI=1))
        self.assertEqual(self.first, 3, 'the first lists join what is known and do not replace it')
        self.service.lists.at, self.found = 0, []
        self.assertEqual(self.counts(self.job('countries.read')['result']), dict(NL=2, FI=1))

    def test_a_reading_that_got_few_lists_is_repeated_soon_and_old_servers_do_not_pile_up(self):
        self.ok('save_options', allow_public=True)
        self.found, self.complete = [server('🇳🇱 a', 1)], False
        self.assertFalse(self.job('countries.read')['result']['due'])
        lists = self.service.lists
        lists.at -= lists.AGAIN + 1
        self.assertTrue(self.ok('countries')['due'], 'a few lists do not count for six hours')
        self.found = [server('🇫🇮 b', 2)]
        self.assertEqual(self.counts(self.job('countries.read')['result']), dict(NL=1, FI=1))
        lists.at, lists._named = 0, {key: at - lists.GONE - 1 for key, at in lists._named.items()}
        self.assertEqual(self.counts(self.job('countries.read')['result']), dict(FI=1), 'no list has named the other one for a day')

    def test_whoever_stays_hidden_is_not_shown_to_the_sites_with_the_lists(self):
        asked = []

        def fetcher(proxy=None, partial=False):
            async def fetch(url):
                asked.append(proxy)
                if proxy:
                    raise UnblockError('timeout')
                return b'direct'
            return fetch
        view = dict(phase='connected', port=1)
        with mock.patch.object(public_nodes, 'fetcher', fetcher), mock.patch.object(self.service.connection, 'view', lambda: view):
            self.assertEqual(self.service.loop.run(self.service.fetch(partial=True)('https://a.test/')), b'direct')
            with self.assertRaises(UnblockError):
                self.service.loop.run(self.service.fetch(partial=True, strict=True)('https://a.test/'))
        self.assertEqual(asked, ['http://127.0.0.1:1', None, 'http://127.0.0.1:1'])

    def test_the_next_portion_goes_on_where_the_last_one_has_ended(self):
        lists = self.service.lists
        named = [server(f'🇳🇱 {number}', number) for number in range(1, 5)]
        twice = Node('🇳🇱 second key', {**named[0].options, 'password': 'another'}, 'public')
        lists.nodes, lists.at = (server('Who knows', 9), twice, *named, server('🇫🇮 b', 8)), 1
        self.assertEqual([node.name for node in lists.portion('NL', 10)],
                         ['🇳🇱 second key', '🇳🇱 2', '🇳🇱 3', '🇳🇱 4', '🇳🇱 1', 'Who knows'], 'every server before a second key of one')
        first = lists.portion('NL', 3)
        lists.note(first)
        self.assertEqual([node.name for node in lists.portion('NL', 3)], ['🇳🇱 1', '🇳🇱 4', 'Who knows'])
        self.assertEqual(lists.left('NL'), (4, 2))
        with mock.patch.object(self.service, 'network', lambda: 'another'):
            self.assertEqual(lists.portion('NL', 3), first, 'silent in one network says nothing about another')
        with mock.patch.object(lists, 'AGAIN', 0):
            self.assertEqual(lists.portion('NL', 3), first)

    def test_a_server_that_the_person_removed_stays_away(self):
        node = server('🇳🇱 a', 1)
        self.service.lists.nodes, self.service.lists.at = (node, server('🇳🇱 b', 2)), 1
        self.service.store.save_public([node])
        self.ok('remove', ids=[node.key[:16]])
        self.assertEqual([item.name for item in self.service.lists.portion('NL')], ['🇳🇱 b'])

    def test_the_servers_of_a_country_the_favourites_first(self):
        nodes = [server(f'🇳🇱 {number}', number) for number in range(1, 5)]
        self.service.store.save_public(nodes)
        self.service.remember([controller.Result(nodes[0], 90), controller.Result(nodes[1], 40), controller.Result(nodes[2], None, 'timeout')])
        service_countries.seen(self.service, {nodes[0].key[:16]: 'NL'})
        self.ok('countries.star', id=nodes[2].key[:16], on=True)
        reply = self.ok('countries.servers', country='nl')
        self.assertEqual([(row['star'], row['ok'], row['latency_ms'], row['checked']) for row in reply['servers']],
                         [(True, False, None, False), (False, True, 90, True), (False, True, 40, False)])
        self.assertTrue(all(row['name'] is None for row in reply['servers']), 'a stranger has chosen that name')
        self.assertEqual({node.key for node in service_countries.kept(self.service)}, {node.key for node in nodes[:3]})
        self.ok('countries.star', id=nodes[2].key[:16], on=False)
        self.assertEqual(len(self.ok('countries.servers', country='NL')['servers']), 2)
        self.assertEqual(self.act('countries.star', id='0' * 16, on=True)['code'], 'unknown_node')

    def test_the_memory_of_places_is_bounded(self):
        with mock.patch.object(service_countries, '_PLACES', 3):
            service_countries.seen(self.service, {f'{number:016}': 'NL' for number in range(3)})
            service_countries.seen(self.service, {'a' * 16: 'FI', f'{2:016}': 'NL'})
        self.assertEqual(list(self.service.private.get('seen')), [f'{1:016}', f'{2:016}', 'a' * 16])


class ProofTests(auto.Case):
    """A title is a claim. The test of a chosen country looks where sites see the server."""

    def scan(self, nodes, places, country='NL'):
        asked = []

        class Core:
            def listen(self, port):
                pass

        async def visits(network, sites, timeout, found=None):
            return dict.fromkeys(sites, 'site_refused' if network == 'Closed' else None)

        async def exit_country(network, timeout):
            asked.append(network)
            return places.get(network)
        named = {f'n{index}': node for index, node in enumerate(nodes)}
        scan = service_sites._Scan(None, ['a.test'], timeout=1, want=None, dns=None, cancelled=None, on_result=None,
                                   on_site=lambda *_: None, network=lambda port, login: named[login[0]].name, country=country)
        scan._load = lambda core, nodes, password: named
        with mock.patch.object(service_sites, 'visits', visits), mock.patch.object(service_sites, 'exit_country', exit_country):
            scan._run(Core(), nodes)
        return {row.node.name for row in scan.results.values() if row.ok}, asked

    def test_only_a_server_that_sites_see_there_passes(self):
        mine = Node('Mine', parse_link(link('Mine')).options, 'personal')
        nodes = [server('🇳🇱 true', 1), server('🇳🇱 lie', 2), server('🇳🇱 silent', 3), server('Nameless', 4), server('Closed', 5), mine]
        places = {'🇳🇱 true': 'NL', '🇳🇱 lie': 'DE', 'Nameless': 'NL'}
        good, asked = self.scan(nodes, places)
        self.assertEqual(good, {'🇳🇱 true', 'Nameless', 'Mine'}, 'an own server is known to its owner')
        self.assertNotIn('Closed', asked, 'who opens no site is not asked where it is')
        self.assertEqual(self.scan(nodes[:3], places, '')[1], [], 'without a choice nobody is asked')

    def test_a_server_without_a_named_country_is_tried_and_used_when_it_is_there(self):
        self.lists = [auto.stranger('🇩🇪 Two', 445), auto.stranger('Nameless', 446)]
        self.opens |= {'🇩🇪 Two', 'Nameless'}
        look = service_sites.Sites._look

        def proven(sites, nodes, *rest, **more):
            service_countries.seen(self.service, {node.key[:16]: 'NL' for node in nodes if node.name == 'Nameless'})
            return look(sites, nodes, *rest, **more)
        with mock.patch.object(service_sites.Sites, '_look', proven):
            self.assertEqual(self.start(allow_public=True, country='NL')['result'], dict(way='public'))
        self.assertEqual(self.view()['current']['name'], 'Nameless')
        self.assertNotIn('🇩🇪 Two', {name for item in self.asked if type(item) is list for name in item})


class AnotherCountryTests(auto.Case):
    def setUp(self):
        super().setUp()
        self.lists = [auto.stranger('🇳🇱 One', 444), auto.stranger('🇳🇱 Two', 445), auto.stranger('🇫🇮 Far', 446)]
        self.opens |= {'🇳🇱 One', '🇳🇱 Two'}
        self.assertEqual(self.start(allow_public=True, country='NL')['result'], dict(way='public'))
        self.session, self.name = self.sessions[-1], self.view()['current']['name']

    def test_the_connection_stays_when_another_country_has_no_working_server(self):
        row = self.start(allow_public=True, country='FI')
        self.assertEqual((row['state'], row['code'], row['reason']), ('failed', 'nothing_worked', 'no_server_there'))
        state = self.ok('state')
        self.assertEqual((state['session']['phase'], state['session']['current']['name']), ('connected', self.name))
        self.assertEqual((state['options']['country'], state['auto']['running'], state['auto']['code']), ('NL', False, None))
        self.assertEqual({key: state['auto']['country'][key] for key in ('country', 'known', 'left')}, dict(country='FI', known=1, left=1))
        self.assertEqual((self.sessions, self.service.auto.way), ([self.session], 'public'))
        self.assertNotIn('stop', self.session.log)

    def test_the_menu_next_to_the_clock_keeps_the_choice_too(self):
        panel = service_service.Panel(SimpleNamespace(app=SimpleNamespace()))
        panel.service = self.service
        self.assertTrue(panel.go('FI')['ok'])
        until(lambda: any(job['state'] == 'failed' for job in self.ok('state')['jobs']))
        until(lambda: not self.service.auto._gate.locked())
        state = self.ok('state')
        self.assertEqual((state['session']['phase'], state['session']['current']['name'], state['options']['country']), ('connected', self.name, 'NL'))
        self.assertNotIn('stop', self.session.log)

    def test_the_fastest_one_does_not_end_it_either(self):
        self.lists, self.opens = [], self.opens - {'🇳🇱 One', '🇳🇱 Two'}
        self.assertEqual(self.start(allow_public=True, country='')['state'], 'failed')
        self.assertEqual((self.ok('state')['options']['country'], self.sessions), ('NL', [self.session]))
        self.assertNotIn('stop', self.session.log)

    def test_a_cancelled_search_leaves_it_on_too(self):
        self.slow, self.service.lists.at = 5, 0
        job = self.service.jobs.get(self.ok('auto.start', system_proxy=False, allow_public=True, country='FI')['job'])
        until(lambda: self.ok('state')['auto']['keeps'])
        self.ok('cancel', job=job.id)
        until(lambda: self.service.auto.way == 'public')
        time.sleep(.3)                                          # The watch must not take the cancelled job for a reason to end.
        self.assertEqual((self.view()['phase'], self.ok('state')['options']['country'], self.sessions), ('connected', 'NL', [self.session]))
        self.assertNotIn('stop', self.session.log)

    def searching(self, country='FI'):
        """A search for another country that is still reading the lists."""
        self.slow, self.service.lists.at = .5, 0
        job = self.ok('auto.start', system_proxy=False, allow_public=True, country=country)['job']
        until(lambda: self.ok('state')['auto']['keeps'])
        return job

    def test_a_second_press_during_the_search_is_what_counts(self):
        self.lists.append(auto.stranger('🇯🇵 Second', 447))
        self.opens.add('🇯🇵 Second')
        self.ok('cancel', job=self.searching())
        self.assertEqual(self.start(allow_public=True, country='JP')['result'], dict(way='public'))
        self.assertEqual((self.view()['current']['name'], self.ok('state')['options']['country']), ('🇯🇵 Second', 'JP'))

    def test_two_searches_in_vain_lead_back_to_the_country_of_the_connection(self):
        self.ok('cancel', job=self.searching())
        self.assertEqual(self.start(allow_public=True, country='JP')['code'], 'nothing_worked')
        self.assertEqual((self.view()['phase'], self.ok('state')['options']['country']), ('connected', 'NL'))
        self.assertNotIn('stop', self.session.log)

    def test_a_lost_network_and_a_cancel_do_not_end_the_connection(self):
        job = self.searching()
        self.session.phase = 'offline'                          # The session waits for the network by itself.
        self.ok('cancel', job=job)
        until(lambda: not self.service.auto._gate.locked())
        self.assertEqual((self.ok('state')['options']['country'], self.service.auto.way), ('NL', 'public'))
        self.assertNotIn('stop', self.session.log)

    def test_the_fastest_one_is_not_the_server_that_was_taken_by_hand(self):
        self.ok('countries.other')
        until(lambda: self.service.private.get('selected'))
        self.start(allow_public=True, country='')
        self.assertIsNone(self.service.private.get('selected'))

    def test_after_a_country_the_fastest_one_is_looked_for_among_all(self):
        self.assertEqual(self.service.private.get('listed'), 'NL')
        self.lists.append(auto.stranger('🇫🇮 Fast', 448))
        self.opens.add('🇫🇮 Fast')
        self.asked.clear()
        self.assertEqual(self.start(allow_public=True, country='')['result'], dict(way='public'))
        looked = [item for item in self.asked if type(item) is list]
        self.assertTrue(looked and all('🇫🇮 Fast' in item for item in looked), looked)
        self.assertIsNone(self.service.private.get('listed'))
        self.assertFalse(self.service.auto._anew, 'the next ordinary press begins with what worked here last, as before')

    def test_a_proven_server_takes_over(self):
        self.opens.add('🇫🇮 Far')
        self.assertEqual(self.start(allow_public=True, country='FI')['result'], dict(way='public'))
        self.assertEqual((self.view()['current']['name'], self.ok('state')['options']['country']), ('🇫🇮 Far', 'FI'))
        self.assertNotIn('stop', self.session.log)

    def test_another_server_of_the_same_country_and_none(self):
        found = self.ok('countries.other')
        self.assertEqual(found['country'], 'NL')
        until(lambda: self.view()['current']['name'] not in (self.name, None))
        self.ok('countries.other')
        until(lambda: self.view()['current']['name'] == self.name)
        self.opens -= {'🇳🇱 One', '🇳🇱 Two'} - {self.name}
        self.assertEqual(self.act('countries.other')['code'], 'no_other_server')
        # The search that follows looks for another one, and without it nothing changes.
        self.assertEqual(self.start(allow_public=True, country='NL')['code'], 'nothing_worked')
        self.assertEqual((self.view()['phase'], self.view()['current']['name']), ('connected', self.name))
        self.assertFalse(self.service.lists.skip)

    def test_a_server_chosen_by_hand_does_not_come_along(self):
        self.ok('select', id=self.view()['current']['id'])
        self.opens.add('🇫🇮 Far')
        self.start(allow_public=True, country='FI')
        self.assertIsNone(self.service.private.get('selected'))
        self.assertEqual([node.name for node in self.session.nodes], ['🇫🇮 Far'])

    def test_a_favourite_is_tried_first(self):
        other = next(row for row in self.ok('state')['nodes'] if row['name'] == '🇳🇱 Two')
        self.ok('stop')
        self.ok('countries.star', id=other['id'], on=True)
        self.start(allow_public=True, country='NL')
        self.assertEqual((self.view()['current']['name'], self.sessions[-1].options.strategy), ('🇳🇱 Two', 'fallback'))


class LostNetworkTests(auto.Case):
    def test_servers_that_were_silent_without_a_network_have_another_chance_at_once(self):
        self.lists, lists = [auto.stranger('🇫🇮 Far', 446)], self.service.lists
        look, dead = service_sites.Sites._look, [True]

        def silent(sites, nodes, *rest, **more):
            lists.note(nodes)
            return look(sites, nodes, *rest, **more)

        async def network(found, fresh=1):
            return 'open' if fresh or not dead[0] else 'offline'    # The first look has still seen it.
        with mock.patch.object(service_sites.Sites, '_look', silent), mock.patch.object(service_auto.Auto, '_look', network):
            row = self.start(allow_public=True, country='FI')
            self.assertEqual((row['code'], row['reason'], lists.left('FI')), ('nothing_worked', 'offline', (1, 1)))
            dead[0] = False
            row = self.start(allow_public=True, country='FI')
            self.assertEqual((row['code'], row['reason'], lists.left('FI')), ('nothing_worked', 'no_server_there', (1, 0)))


class ProxyTests(auto.Case):
    def test_found_proxies_of_another_country_are_not_enough(self):
        self.publication, self.lists = [dict(protocol='http', host='1.1.1.7', port=80, country='FR')], []
        self.opens.add('DE · 1.1.1.9')
        self.assertEqual(self.start(allow_public=True, country='DE')['result'], dict(way='proxies'))
        self.assertTrue([item for item in self.asked if type(item) is tuple and item[0] == 'search'], 'nobody looked for proxies there')

    def test_a_country_gets_more_time(self):
        self.service.auto._settings = dict(country='DE')
        self.assertEqual((self.service.auto._budget('public'), self.service.auto._budget('own')),
                         (service_steps.COUNTRY, service_steps.BUDGET['own']))


class PlacesTests(auto.Case):
    def test_country_order_is_remembered_and_validated(self):
        self.assertEqual(self.ok('countries')['order'], 'speed')
        self.assertEqual(self.ok('countries.order', order='region'), dict(ok=True, order='region'))
        self.assertEqual(self.ok('countries')['order'], 'region')
        self.assertEqual(self.act('countries.order', order='random')['code'], 'invalid_option')

    def test_ban_excludes_even_last_server_and_pardon_restores(self):
        only = auto.stranger('🇳🇱 Alone', 444, host='203.0.113.10')
        self.service.store.save_public([only])
        self.service.lists.nodes, self.service.lists.at = (only,), int(time.time())
        self.ok('save_options', allow_public=True)
        self.assertEqual(self.ok('countries.ban', id=only.key[:16])['banned'], 1)
        self.assertEqual(self.ok('countries')['banned'], 1)
        self.assertEqual(self.ok('countries.servers', country='NL')['banned'], 1)
        self.assertEqual(self.service.lists.portion('NL'), [])
        self.assertEqual(self.service.lists.left('NL'), (0, 0))
        self.assertEqual(self.ok('countries.pardon'), dict(ok=True, restored=1, banned=0))
        self.assertEqual(self.ok('countries')['banned'], 0)
        self.assertEqual([node.name for node in self.service.lists.portion('NL')], ['🇳🇱 Alone'])

    def test_country_search_asks_named_first_then_nameless_even_with_fresh_lists(self):
        named = auto.stranger('🇯🇵 Tokyo', 444, host='203.0.113.20')
        nameless = auto.stranger('Plain server', 445, host='203.0.113.21')
        self.service.lists.nodes, self.service.lists.at = (named, nameless), int(time.time())
        self.opens.add('Plain server')
        calls, states = [], []
        look = service_sites.Sites._look

        def record(sites, nodes, *rest, **more):
            calls.append([node.name for node in nodes])
            states.append(self.ok('countries.now'))
            if any(node.name == 'Plain server' for node in nodes):
                service_countries.seen(self.service, {nameless.key[:16]: 'JP'})
            return look(sites, nodes, *rest, **more)
        with mock.patch.object(service_sites.Sites, '_look', record):
            self.assertEqual(self.start(allow_public=True, country='JP')['result'], dict(way='public'))
        self.assertEqual(calls, [['🇯🇵 Tokyo'], ['Plain server']])
        self.assertFalse(states[0]['widened'])
        self.assertEqual(states[0]['step'], 'named')
        self.assertTrue(states[1]['widened'])
        self.assertEqual(states[1]['step'], 'rest')

    def test_countries_servers_returns_more_than_twelve_and_can_more(self):
        nodes = [server(f'🇳🇱 {i}', i) for i in range(1, 17)]
        self.service.store.save_public(nodes)
        self.service.remember([controller.Result(n, 50 + i) for i, n in enumerate(nodes)])
        service_countries.seen(self.service, {n.key[:16]: 'NL' for n in nodes})
        self.service.lists.nodes, self.service.lists.at = tuple(nodes) + (server('🇳🇱 Extra', 30),), int(time.time())
        self.ok('save_options', allow_public=True)
        reply = self.ok('countries.servers', country='NL')
        self.assertEqual(len(reply['servers']), 16)
        self.assertFalse(reply['can_more'])
        # Start a connection so can_more becomes true
        self.lists = nodes[:1]
        self.opens.add(nodes[0].name)
        self.assertEqual(self.start(allow_public=True, country='NL')['result'], dict(way='public'))
        self.assertTrue(self.ok('countries.servers', country='NL')['can_more'])

    def test_countries_more_runs_beside_connection_without_touching_it(self):
        first = auto.stranger('🇳🇱 One', 444, host='203.0.113.40')
        extra = auto.stranger('🇳🇱 Two', 445, host='203.0.113.41')
        self.lists = [first]
        self.opens.update({'🇳🇱 One', '🇳🇱 Two'})
        self.assertEqual(self.start(allow_public=True, country='NL')['result'], dict(way='public'))
        session = self.sessions[-1]
        log_before = list(session.log)
        self.service.lists.nodes, self.service.lists.at = (first, extra), int(time.time())

        def fake_check(data, nodes, want=24, dns=None, cancelled=None, on_result=None, cores=None, **url):
            rows = [controller.Result(n, 75) for n in nodes]
            for r in rows:
                if on_result:
                    on_result(r)
            return rows

        def fake_scan_run(scan, nodes):
            for n in nodes:
                scan.results[n.key] = service_sites.Seen(n, {'a.test': None}, place='NL', wanted='NL')
                scan.on_result(scan.results[n.key])

        class FakeCores:
            def __init__(self, data):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass

        with mock.patch.object(controller, 'Cores', FakeCores), \
             mock.patch.object(controller, 'check', fake_check), \
             mock.patch.object(service_sites._Scan, 'run', fake_scan_run):
            reply = self.job('countries.more', country='NL')
        self.assertEqual(reply['state'], 'done', reply)
        self.assertEqual(reply['result']['found'], 1)
        self.service.loop.run(self.service.connection.tick())
        self.assertEqual(self.sessions, [session])
        self.assertEqual(session.log, log_before)
        found = [row for row in self.ok('countries.servers', country='NL')['servers'] if row.get('extra')]
        self.assertEqual([row['id'] for row in found], [extra.key[:16]])
        self.assertEqual(self.ok('countries.pick', id=extra.key[:16])['id'], extra.key[:16])
        self.assertIn(extra.key[:16], {row['id'] for row in self.ok('state')['nodes']})

    def test_countries_more_refuses_when_stopped_or_shielded_or_without_consent(self):
        self.assertEqual(self.job('countries.more', country='NL')['code'], 'consent_required')
        self.ok('save_options', allow_public=True)
        self.assertEqual(self.job('countries.more', country='NL')['code'], 'not_running')
        self.assertEqual(self.job('countries.more', country='')['code'], 'invalid_country')
        self.lists = [auto.stranger('🇳🇱 One', 444)]
        self.opens.add('🇳🇱 One')
        self.start(allow_public=True, country='NL')
        with mock.patch.object(self.service, 'options', return_value={**self.service.options(), 'shield': 'two'}):
            self.assertEqual(self.job('countries.more', country='NL')['code'], 'shield_on')
        with mock.patch.object(self.service.connection, 'captured', return_value=True):
            self.assertEqual(self.job('countries.more', country='NL')['code'], 'not_allowed')

    # -- Finding 2: countries.read / fetch strict leak when hidden and not connected

    def test_finding2_hidden_disconnected_does_not_auto_read_and_asks_first(self):
        asked = []

        async def collect(fetch, *, consent, limit=0, exclude=(), sources=None, early=None):
            asked.append(await fetch('https://list.test/nodes.txt'))
            return public_nodes.Collected((server('🇳🇱 a', 1),), (public_nodes.Report('one', 'ok', None, 1, {}),))

        def fetcher(proxy=None, partial=False):
            async def fetch(url):
                return b'direct'
            return fetch

        for changes in (dict(hide_address=True), dict(shield='two')):
            with self.subTest(changes=changes):
                opts = dict(allow_public=True, hide_address=False, shield='one') | changes
                self.ok('save_options', **opts)
                reply = self.ok('countries')
                self.assertFalse(reply['due'])
                self.assertTrue(reply['read_asks'])
                with mock.patch.object(public_nodes, 'collect', collect), \
                     mock.patch.object(public_nodes, 'fetcher', fetcher):
                    self.assertEqual(self.job('countries.read')['code'], 'shows_address')
                    self.assertEqual(asked, [])
                    with self.assertRaises(UnblockError) as ctx:
                        self.service.loop.run(self.service.fetch(partial=True, strict=True)('https://list.test/'))
                    self.assertEqual(ctx.exception.code, 'download_failed')
                    # Search (strict=False) keeps its present rule.
                    self.assertEqual(self.service.loop.run(self.service.fetch(partial=True, strict=False)('https://list.test/')), b'direct')
                    # Explicit consent allows reading lists.
                    done = self.job('countries.read', agree=True)
                    self.assertEqual(done['state'], 'done', done)
                    self.assertEqual(asked, [b'direct'])
                    asked.clear()
                    self.service.lists.nodes, self.service.lists.at = (), None
                    self.service.lists._saved = None
                    self.service.lists.path.unlink(missing_ok=True)

    def test_finding2_fetch_strict_blocks_non_connected_session(self):
        asked = []

        def fetcher(proxy=None, partial=False):
            async def fetch(url):
                asked.append(proxy)
                return b'direct'
            return fetch

        fake_session = SimpleNamespace(state=lambda: dict(state='restarting', code=None, current=None, nodes=[], traffic={}, started_at=0))
        view = dict(phase='reconnecting', port=1)
        with mock.patch.object(self.service.connection, 'session', fake_session), \
             mock.patch.object(self.service.connection, 'view', lambda: view), \
             mock.patch.object(public_nodes, 'fetcher', fetcher):
            with self.assertRaises(UnblockError) as ctx:
                self.service.loop.run(self.service.fetch(partial=True, strict=True)('https://list.test/'))
            self.assertEqual(ctx.exception.code, 'download_failed')
            self.assertEqual(asked, [])

    # -- Finding 3: countries.more obeys shield, guard, shield.met, exits

    def test_finding3_more_obeys_one_time_shield_and_excludes_guard_bad(self):
        first = auto.stranger('🇳🇱 One', 444, host='203.0.113.40')
        bad = auto.stranger('🇳🇱 Bad', 445, host='203.0.113.41')
        good = auto.stranger('🇳🇱 Good', 446, host='203.0.113.42')
        self.lists = [first]
        self.opens.update({'🇳🇱 One'})
        self.start(allow_public=True, country='NL')
        # One-time shield (saved option remains 'one', promise/connection are 'two').
        self.service.promise.press({'shield': 'two'}, once=True)
        self.assertFalse(self.ok('countries.servers', country='NL')['can_more'])
        self.assertEqual(self.job('countries.more', country='NL')['code'], 'shield_on')
        self.service.promise.press({'shield': 'one'}, once=True)
        self.service.lists.nodes, self.service.lists.at = (bad, good), int(time.time())
        with mock.patch.object(self.service.guard, 'bad', lambda node: node.key == bad.key):
            self.assertEqual([n.name for n in service_countries._more_candidates(self.service, 'NL')], ['🇳🇱 Good'])

    def test_finding3_more_records_spoken_and_checks_exit_under_hide_address(self):
        first = auto.stranger('🇳🇱 One', 444, host='203.0.113.50')
        own_ip_exit = auto.stranger('🇳🇱 OwnExit', 445, host='203.0.113.51')
        good_exit = auto.stranger('🇳🇱 GoodExit', 446, host='203.0.113.52')
        self.lists = [first]
        self.opens.update({'🇳🇱 One'})
        self.start(allow_public=True, country='NL', hide_address=True)
        self.service.lists.nodes, self.service.lists.at = (first, own_ip_exit, good_exit), int(time.time())
        checked_spoken = []
        scan_hidden = []
        met_asked = []
        kept_exits = []

        def fake_check(data, nodes, want=24, dns=None, cancelled=None, on_result=None, cores=None, spoken=None, **url):
            checked_spoken.append(spoken)
            rows = []
            for n in nodes:
                if spoken is not None:
                    spoken[n.key] = n
                r = controller.Result(n, 60)
                rows.append(r)
                if on_result:
                    on_result(r)
            return rows

        def fake_scan_run(scan, nodes):
            scan_hidden.append(scan.hidden)
            for n in nodes:
                if scan.spoken is not None:
                    scan.spoken[n.key] = n
                addr = service_auto.Address('198.51.100.1' if n.key == own_ip_exit.key else '203.0.113.99')
                addr.country = 'NL'
                verdict = 'address_visible' if n.key == own_ip_exit.key else None
                seen_row = service_sites.Seen(n, {'a.test': None}, place='NL', wanted='NL', exit=verdict, address=(addr,))
                scan.results[n.key] = seen_row
                scan.on_result(seen_row)

        class FakeCores:
            def __init__(self, data):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass

        async def fake_own():
            return service_auto.Address('198.51.100.1')

        def fake_keep(way, seen_addr, asked=None):
            kept_exits.append((way[0].name, seen_addr))

        orig_ask = self.service.shield.met.ask

        def track_ask(nodes):
            met_asked.extend(n.name for n in nodes)
            return orig_ask(nodes)

        with mock.patch.object(controller, 'Cores', FakeCores), \
             mock.patch.object(controller, 'check', fake_check), \
             mock.patch.object(service_sites._Scan, 'run', fake_scan_run), \
             mock.patch.object(self.service.exits, 'own', fake_own), \
             mock.patch.object(self.service.exits, 'keep', fake_keep), \
             mock.patch.object(self.service.shield.met, 'ask', track_ask):
            reply = self.job('countries.more', country='NL')
        self.assertEqual(reply['state'], 'done', reply)
        self.assertIsNotNone(checked_spoken[0], 'controller.check must receive spoken dict')
        self.assertIsNotNone(scan_hidden[0], '_Scan must receive hidden callback when hide_address is on')
        self.assertIn('🇳🇱 OwnExit', met_asked)
        self.assertIn('🇳🇱 GoodExit', met_asked)
        self.assertEqual(sorted(name for name, _ in kept_exits), ['🇳🇱 GoodExit', '🇳🇱 OwnExit'])
        self.assertEqual([n['node'].name for n in self.service.lists._found.values()], ['🇳🇱 GoodExit'])
        self.assertEqual(reply['result']['found'], 1)

    # -- Finding 6: ban rejects personal servers and blocks extra/reserve/collect

    def test_finding6_ban_rejects_personal_and_excludes_extra_everywhere(self):
        self.ok('add', text=link('MyPersonal', 443, host='198.51.100.9'))
        mine = next(row for row in self.ok('state')['nodes'] if row['source'] == 'personal')
        self.assertEqual(self.act('countries.ban', id=mine['id'])['code'], 'not_allowed')
        self.assertIn(mine['id'], {row['id'] for row in self.ok('state')['nodes']})
        # Ban an extra server not in store
        extra = auto.stranger('🇳🇱 ExtraBan', 447, host='203.0.113.60')
        self.service.lists._found[extra.key] = dict(node=extra, latency_ms=55, at=int(time.time()))
        self.service.reserve.save([extra], time.time())
        self.ok('save_options', allow_public=True)
        self.assertEqual(self.ok('countries.ban', id=extra.key[:16])['banned'], 1)
        # Re-saving via save_public directly simulates a stale store, usable/_rows/reserve must still filter it.
        self.service.store.save_public([extra], replace=False)
        self.assertNotIn(extra.key, {n.key for n in self.service.usable(True)})
        self.assertNotIn(extra.key, {n.key for n in self.service.usable(True, only='reserve')})
        nl_row = next((r for r in self.ok('countries')['countries'] if r['country'] == 'NL'), None)
        self.assertIsNone(nl_row)
        # public.collect passes banned keys in exclude
        seen_exclude = []

        async def fake_collect(fetch, *, consent, limit=0, exclude=(), sources=None, early=None):
            seen_exclude.append(set(exclude))
            return public_nodes.Collected((), (public_nodes.Report('one', 'ok', None, 0, {}),))

        with mock.patch.object(public_nodes, 'collect', fake_collect):
            self.job('public.collect', consent=True)
        self.assertIn(extra.key, seen_exclude[0])

    # -- Finding 7: ban current server & pick validation / country update

    def test_finding7_pick_validates_before_promoting_and_updates_country(self):
        first = auto.stranger('🇩🇪 One', 444, host='203.0.113.70')
        extra_fr = auto.stranger('🇫🇷 Two', 445, host='203.0.113.71')
        self.lists = [first]
        self.opens.update({'🇩🇪 One'})
        self.start(allow_public=True, country='DE')
        self.service.lists._found[extra_fr.key] = dict(node=extra_fr, latency_ms=40, at=int(time.time()))
        service_countries.seen(self.service, {extra_fr.key[:16]: 'FR'})
        # Shield on must fail without mutating store or popping _found
        with mock.patch.object(self.service, 'options', return_value={**self.service.options(), 'shield': 'two'}):
            self.assertEqual(self.act('countries.pick', id=extra_fr.key[:16])['code'], 'shield_on')
        self.assertIn(extra_fr.key, self.service.lists._found)
        self.assertNotIn(extra_fr.key[:16], {r['id'] for r in self.ok('state')['nodes']})
        # Valid pick of FR server while connected to DE updates country so auto doesn't undo it
        self.ok('countries.pick', id=extra_fr.key[:16])
        self.assertEqual(self.service.connection.settings['country'], 'FR')
        self.assertEqual(self.service.auto._settings['country'], 'FR')
        self.assertEqual(self.service.options()['country'], 'FR')
        self.assertFalse(self.service.auto._elsewhere())

    def test_finding7_ban_current_server_switches_once(self):
        first = auto.stranger('🇳🇱 One', 444, host='203.0.113.72')
        second = auto.stranger('🇳🇱 Two', 445, host='203.0.113.73')
        self.lists = [first, second]
        self.opens.update({'🇳🇱 One', '🇳🇱 Two'})
        self.start(allow_public=True, country='NL')
        current_id = self.view()['current']['id']
        self.ok('countries.ban', id=current_id)
        until(lambda: self.view()['current'] is not None and self.view()['current']['id'] != current_id)
        self.assertEqual(self.view()['phase'], 'connected')

    # -- Finding 8: stop cancels more, skips note/_found when stopped, _turn doesn't abort, clears _found

    def test_finding8_stop_cancels_more_skips_note_and_clears_found(self):
        import threading
        first = auto.stranger('🇳🇱 One', 444, host='203.0.113.80')
        cand = auto.stranger('🇳🇱 Cand', 445, host='203.0.113.81')
        stale = auto.stranger('🇳🇱 Stale', 446, host='203.0.113.89')
        self.lists = [first]
        self.opens.update({'🇳🇱 One', '🇳🇱 Cand'})
        self.start(allow_public=True, country='NL')
        self.service.lists.nodes, self.service.lists.at = (first, cand), int(time.time())
        self.service.lists._found[stale.key] = dict(node=stale, latency_ms=10, at=int(time.time()))
        started = threading.Event()
        release = threading.Event()
        noted = []

        def fake_check(data, nodes, want=24, dns=None, cancelled=None, on_result=None, cores=None, spoken=None, **url):
            started.set()
            release.wait(2)
            rows = [controller.Result(n, None, 'timeout') for n in nodes]
            for r in rows:
                if on_result:
                    on_result(r)
            return rows

        class FakeCores:
            def __init__(self, data):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass

        orig_note = self.service.lists.note

        def track_note(nodes):
            noted.extend(n.name for n in nodes)
            return orig_note(nodes)

        with mock.patch.object(controller, 'Cores', FakeCores), \
             mock.patch.object(controller, 'check', fake_check), \
             mock.patch.object(self.service.lists, 'note', track_note):
            job_id = self.ok('countries.more', country='NL')['job']
            self.assertTrue(started.wait(2))
            self.ok('stop')
            release.set()
            job_obj = self.service.jobs.get(job_id)
            self.service.jobs.wait(job_obj, 5)
        self.assertEqual(job_obj.state, 'cancelled')
        self.assertEqual(noted, [])
        self.assertEqual(self.service.lists._found, {})

    def test_finding8_more_survives_connection_turn_lock_and_clears_found_on_network_change(self):
        first = auto.stranger('🇳🇱 One', 444, host='203.0.113.82')
        cand = auto.stranger('🇳🇱 Cand', 445, host='203.0.113.83')
        self.lists = [first]
        self.opens.update({'🇳🇱 One', '🇳🇱 Cand'})
        self.start(allow_public=True, country='NL')
        self.service.lists.nodes, self.service.lists.at = (first, cand), int(time.time())
        lock_seen = []

        def fake_check(data, nodes, want=24, dns=None, cancelled=None, on_result=None, cores=None, spoken=None, **url):
            async def hold_turn():
                async with self.service.connection._turn:
                    lock_seen.append(cancelled())
            self.service.loop.run(hold_turn())
            rows = [controller.Result(n, 50) for n in nodes]
            for r in rows:
                if on_result:
                    on_result(r)
            return rows

        def fake_scan_run(scan, nodes):
            for n in nodes:
                seen_row = service_sites.Seen(n, {'a.test': None}, place='NL', wanted='NL')
                scan.results[n.key] = seen_row
                scan.on_result(seen_row)

        class FakeCores:
            def __init__(self, data):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass

        with mock.patch.object(controller, 'Cores', FakeCores), \
             mock.patch.object(controller, 'check', fake_check), \
             mock.patch.object(service_sites._Scan, 'run', fake_scan_run):
            reply = self.job('countries.more', country='NL')
        self.assertEqual(lock_seen, [False], 'connection._turn must not abort countries.more')
        self.assertEqual(reply['state'], 'done', reply)
        self.assertEqual(reply['result']['found'], 1)
        # Network event clears _found
        self.service._session_event(dict(event='network_changed', name='x'))
        self.assertEqual(self.service.lists._found, {})
        # Turning off allow_public clears _found
        self.service.lists._found[cand.key] = dict(node=cand, latency_ms=50, at=int(time.time()))
        self.ok('save_options', allow_public=False)
        self.assertEqual(self.service.lists._found, {})

    def test_finding8_more_finally_does_not_clear_newer_run(self):
        import threading
        first = auto.stranger('🇳🇱 One', 444, host='203.0.113.84')
        cand = auto.stranger('🇳🇱 Cand', 445, host='203.0.113.85')
        self.lists = [first]
        self.opens.update({'🇳🇱 One'})
        self.start(allow_public=True, country='NL')
        self.service.lists.nodes, self.service.lists.at = (first, cand), int(time.time())
        entered = threading.Event()
        release = threading.Event()
        call_no = [0]

        def fake_check(data, nodes, want=24, dns=None, cancelled=None, on_result=None, cores=None, spoken=None, **url):
            call_no[0] += 1
            if call_no[0] == 1:
                entered.set()
                release.wait(2)
            rows = [controller.Result(n, 50) for n in nodes]
            for r in rows:
                if on_result:
                    on_result(r)
            return rows

        def fake_scan_run(scan, nodes):
            for n in nodes:
                seen_row = service_sites.Seen(n, {'a.test': None}, place='NL', wanted='NL')
                scan.results[n.key] = seen_row
                scan.on_result(seen_row)

        class FakeCores:
            def __init__(self, data):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass

        with mock.patch.object(controller, 'Cores', FakeCores), \
             mock.patch.object(controller, 'check', fake_check), \
             mock.patch.object(service_sites._Scan, 'run', fake_scan_run):
            j1 = self.ok('countries.more', country='NL')['job']
            self.assertTrue(entered.wait(2))
            self.ok('cancel', job=j1)
            j2 = self.ok('countries.more', country='NL')['job']
            # Give j2 a moment to set _more to its progress dict
            until(lambda: self.service.lists._more is not None and self.service.lists._more['country'] == 'NL')
            j2_progress = self.service.lists._more
            release.set()
            self.service.jobs.wait(self.service.jobs.get(j1), 5)
            # j2 runs sequentially behind _more_lock and finishes cleanly
            self.service.jobs.wait(self.service.jobs.get(j2), 5)
        self.assertEqual(self.service.jobs.get(j1).state, 'cancelled')
        self.assertEqual(self.service.jobs.get(j2).state, 'done')
        self.assertIsNotNone(j2_progress)
        self.assertEqual(call_no[0], 2)

    # -- Finding 9: stale widened/step/done/total and pure untried()

    def test_finding9_search_resets_widened_and_untried_is_pure(self):
        lists = self.service.lists
        de_node = auto.stranger('🇩🇪 Named', 444, host='203.0.113.90')
        nameless = auto.stranger('Plain', 445, host='203.0.113.91')
        lists.nodes, lists.at = (de_node, nameless), int(time.time())
        lists._step, lists._widened, lists._last_done, lists._last_total = 'rest', True, 17, 30
        seen_at_start = []
        orig_climb = service_auto.Auto._climb

        async def capture_climb(auto_self, first=None):
            seen_at_start.append((lists._step, lists._widened, lists._last_done, lists._last_total))
            return await orig_climb(auto_self, first)

        with mock.patch.object(service_auto.Auto, '_climb', capture_climb):
            self.start(allow_public=True, country='FR')
        self.assertEqual(seen_at_start[0], ('', False, 0, 0))
        # Calling left()/portion() while auto is searching must NOT mutate _widened/_step.
        self.service.auto.running = True
        self.service.auto._settings = {**self.service.options(), 'country': 'DE'}
        try:
            lists._step, lists._widened, lists._last_done, lists._last_total = 'rest', True, 5, 10
            lists.left('DE')
            lists.portion('DE')
            self.assertEqual((lists._step, lists._widened, lists._last_done, lists._last_total), ('rest', True, 5, 10))
        finally:
            self.service.auto.running = False
            self.service.auto._settings = None
