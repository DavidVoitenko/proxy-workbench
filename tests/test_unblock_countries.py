"""A choice of a country: where a server is, what the page gets, and that only servers there are used."""
from __future__ import annotations

from types import SimpleNamespace
from urllib.parse import quote

from proxy_workbench.unblock import controller, service_auto, service_countries
from proxy_workbench.unblock.links import parse_link
from proxy_workbench.unblock.model import Node
from tests.test_unblock_service import Case, link


class Countries(Case):
    def add(self, *titles):
        self.ok('add', text='\n'.join(link(quote(title), 443 + n, host=f'198.51.100.{n + 1}') for n, title in enumerate(titles)))
        return {row['name']: row for row in self.ok('state')['nodes']}

    def public(self, title, number, host='203.0.113.5'):
        node = Node(title, parse_link(link('x', 1000 + number, host=host)).options, 'public')
        self.service.store.save_public([node], replace=False)
        return node

    def test_a_title_is_read_as_a_flag_a_word_or_a_code(self):
        for title, code in (('🇳🇱 Fast 1', 'NL'), ('Амстердам, Нидерланды', 'NL'), ('Frankfurt #2', 'DE'), ('US-east 3', 'US'), ('[PL] warsaw', 'PL'),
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
        slow, fast = self.public('Finland 1', 1), self.public('Helsinki 2', 2)
        self.public('Tokyo', 3)
        self.service.remember([controller.Result(slow, 300), controller.Result(fast, 40)])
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

    def test_another_country_is_another_address(self):
        options = self.service.options()
        self.assertFalse(service_auto._tuned(options)['hide_address'])
        chosen = service_auto._tuned({**options, 'country': 'NL', 'mode': 'blocked'})
        self.assertEqual((chosen['hide_address'], chosen['mode']), (True, 'all'))
