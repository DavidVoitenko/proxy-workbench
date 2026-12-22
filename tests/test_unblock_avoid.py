"""Countries that the automatic choice leaves out. What sites see decides, and the hand of the person wins."""
from ipaddress import ip_address
from urllib.parse import quote

from tests import test_unblock_auto, test_unblock_service
from tests.test_unblock_service import link, until


def place(country, address='198.51.100.9'):
    class Address(str):
        pass
    found = Address(ip_address(address))
    found.country = country
    return found


class AvoidTests(test_unblock_service.Case):
    def add(self, *titles):
        self.alive(*titles)
        self.ok('add', text='\n'.join(link(quote(title), 443 + n, host=f'198.51.100.{n + 1}') for n, title in enumerate(titles)))

    @staticmethod
    def alive(*names):
        test_unblock_service.Session.alive = set(names)

    def names(self):
        connection = self.service.connection
        return [node.name for node in connection.candidates(self.service.options())]

    def test_known_places_are_left_out_and_unknown_ones_are_tried(self):
        self.add('Berlin', 'Paris', 'No place')
        self.assertEqual(self.names(), ['Berlin', 'Paris', 'No place'])
        self.ok('save_options', avoid_countries=[' de ', 'DE', ''])
        self.assertEqual((self.ok('state')['options']['avoid_countries'], self.names()), (['DE'], ['Paris', 'No place']))
        self.service.private.set(seen={self.ident('No place'): 'DE'})       # A check has seen it now.
        self.assertEqual(self.names(), ['Paris'])
        self.assertEqual(self.act('save_options', avoid_countries=['Germany'])['code'], 'invalid_country')

    def test_what_is_picked_by_hand_wins(self):
        self.add('Berlin', 'Paris')
        self.ok('save_options', avoid_countries=['DE', 'FR'])
        self.assertEqual(self.act('start', system_proxy=False)['code'], 'countries_avoided')
        self.ok('select', id=self.ident('Berlin'))
        self.assertEqual(self.names(), ['Berlin'])
        self.ok('save_options', country='FR')                               # And the country leaves the list.
        options = self.ok('state')['options']
        self.assertEqual((options['country'], options['avoid_countries']), ('FR', ['DE']))
        self.ok('save_options', avoid_countries=['DE', 'FR'])               # The last word counts.
        options = self.ok('state')['options']
        self.assertEqual((options['country'], options['avoid_countries']), ('', ['DE', 'FR']))
        pair = [self.ident('Berlin'), self.ident('Paris')]
        settings = dict(self.service.options(), chain=pair)
        self.assertEqual(len(self.service.connection.candidates(settings)), 2)

    def test_a_running_connection_leaves_a_country_at_once(self):
        self.add('Berlin', 'Paris')
        self.ok('start', system_proxy=False)
        self.phase('connected')
        first = self.view()['current']['name']
        code = {'Berlin': 'DE', 'Paris': 'FR'}
        self.ok('save_options', avoid_countries=[code[first]])
        until(lambda: self.view()['current']['name'] != first)
        self.assertEqual((len(self.sessions), self.view()['phase']), (1, 'connected'))
        self.ok('save_options', avoid_countries=['DE', 'FR'])               # Nothing is left: the connection stays.
        until(lambda: 'countries_avoided' in self.codes())
        self.assertEqual(self.view()['phase'], 'connected')


class SeenTests(test_unblock_auto.Case):
    def test_a_server_that_turns_out_to_be_there_is_dropped_and_the_search_goes_on(self):
        self.lists = [test_unblock_auto.stranger('Alpha', 444), test_unblock_auto.stranger('Beta', 445)]
        self.opens |= {'Alpha', 'Beta'}
        self.exits.update({None: place('PL', '192.0.2.9'), 'Alpha': place('DE'), 'Beta': place('NL')})
        self.ok('save_options', avoid_countries=['DE'])
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual(self.view()['current']['name'], 'Beta')
        self.assertFalse(self.ok('state')['options']['hide_address'])
        # Now the other one turns out to be in a country that is left out as well.
        self.exits['Alpha'] = place('FR')
        self.service.private.set(seen={})
        self.ok('save_options', avoid_countries=['NL'])
        until(lambda: self.view()['phase'] == 'connected' and self.view()['current']['name'] == 'Alpha')

    def test_the_way_without_a_server_has_no_country(self):
        self.bypass.add(test_unblock_auto.desync.DEFAULTS[0].name)
        self.exits[None] = place('DE')
        self.ok('save_options', avoid_countries=['DE'])
        self.assertEqual(self.start()['result'], dict(way='without_server'))
