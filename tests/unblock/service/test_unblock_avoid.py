"""Countries that the automatic choice leaves out. What sites see decides, and the hand of the person wins."""
from ipaddress import ip_address
import time
from unittest.mock import patch
from urllib.parse import quote

from proxy_workbench.unblock.service import auto as service_auto, guard as service_guard
from tests.unblock.service import test_unblock_auto, test_unblock_service
from tests.unblock.service.test_unblock_service import link, until


def place(country, address='198.51.100.9'):
    class Address(str):
        pass
    found = Address(ip_address(address))
    found.country = country
    return found


class AvoidTests(test_unblock_service.Case):
    def setUp(self):
        super().setUp()

        async def nobody(proxy=None):
            return None
        self.enterContext(patch.object(service_auto, 'exit_address', nobody))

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

    def test_a_country_that_is_picked_by_hand_wins_at_the_start(self):
        self.add('Berlin', 'Paris')
        self.ok('save_options', avoid_countries=['DE'])
        self.ok('start', remember=False, system_proxy=False, country='DE')      # Only for this time.
        self.assertEqual(self.phase('connected')['current']['name'], 'Berlin')
        self.assertEqual(self.ok('state')['options']['avoid_countries'], ['DE'])
        self.ok('start', system_proxy=False, country='DE')
        self.assertEqual(self.ok('state')['options']['avoid_countries'], [])
        self.ok('save_options', country='FR', avoid_countries=['DE', 'FR'])     # Both at once: the choice counts.
        options = self.ok('state')['options']
        self.assertEqual((options['country'], options['avoid_countries']), ('FR', ['DE']))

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


    def test_a_dead_connection_comes_back_when_the_list_is_emptied(self):
        self.add('Berlin', 'Paris')
        self.ok('save_options', avoid_countries=['DE'])
        self.ok('start', system_proxy=False)
        self.assertEqual(self.phase('connected')['current']['name'], 'Paris')
        test_unblock_service.Session.alive = {'Berlin'}
        self.sessions[-1].settle()
        self.phase('reconnecting')
        self.ok('save_options', avoid_countries=[])
        self.assertEqual(self.phase('connected')['current']['name'], 'Berlin')
        self.assertEqual(len(self.sessions), 1)


class SeenTests(test_unblock_auto.Case):
    def own(self, *names):
        """Connected with keys of the person, which begins without a search."""
        self.opens |= set(names)
        self.ok('add', text='\n'.join(link(quote(name), 443 + n, host=f'198.51.100.{n + 1}') for n, name in enumerate(names)))
        self.ok('start', system_proxy=False)
        return self.phase('connected')['current']['name']

    def test_a_key_that_turns_out_to_be_there_is_left_as_well(self):
        self.exits.update({None: place('PL', '192.0.2.9'), 'First': place('DE'), 'Second': place('NL')})
        self.enterContext(patch.object(service_auto, 'LEARN', (0, .1, .2)))
        self.enterContext(patch.object(service_guard, 'FIRST', 999))      # The protection asks on its own account.
        self.assertEqual(self.own('First', 'Second'), 'First')
        time.sleep(.2)
        # Without such a list only the truth about the address is asked for: this computer once and the server once.
        self.assertLessEqual(self.asked.count('address'), 2)
        self.ok('save_options', avoid_countries=['DE'])
        until(lambda: self.view()['current']['name'] == 'Second')
        self.assertEqual((len(self.sessions), self.view()['phase']), (1, 'connected'))
        until(lambda: self.service.private.get('seen') == {self.ident('First'): 'DE', self.ident('Second'): 'NL'})
        time.sleep(.3)
        self.assertEqual(self.asked.count('address'), 3)        # This computer once and each server once.
        self.ok('save_options', avoid_countries=['DE', 'NL'])   # Nothing is left: it stays, and the page says so.
        until(lambda: self.view()['code'] == 'countries_avoided')
        self.assertEqual(self.view()['phase'], 'connected')

    def test_a_lost_answer_about_the_place_is_asked_for_again_and_not_for_ever(self):
        self.enterContext(patch.object(service_auto, 'LEARN', (0, .05, .1)))
        self.own('First')
        self.ok('save_options', avoid_countries=['DE'])
        time.sleep(.8)
        self.assertEqual((self.view()['phase'], self.service.private.get('seen', {})), ('connected', {}))
        self.assertLessEqual(self.asked.count('address'), 6)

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

    def test_when_only_avoided_countries_have_servers_the_search_says_so(self):
        self.lists = [test_unblock_auto.stranger('Alpha', 444), test_unblock_auto.stranger('Beta', 445)]
        self.opens |= {'Alpha', 'Beta'}
        self.exits.update({None: place('PL', '192.0.2.9'), 'Alpha': place('DE'), 'Beta': place('NL')})
        self.ok('save_options', avoid_countries=['DE', 'NL'])
        self.assertEqual(self.start(allow_public=True)['code'], 'nothing_worked')
        self.assertEqual((self.view()['phase'], self.view()['reason']), ('stopped', 'countries_avoided'))
        self.ok('save_options', avoid_countries=[])
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))

    def test_a_list_of_countries_that_left_nothing_out_is_not_blamed(self):
        self.ok('save_options', avoid_countries=['FR'])
        self.assertEqual(self.start(allow_public=True)['code'], 'nothing_worked')
        self.assertIsNone(self.view()['reason'])

    def test_the_way_without_a_server_has_no_country(self):
        self.bypass.add(test_unblock_auto.desync.DEFAULTS[0].name)
        self.exits[None] = place('DE')
        self.ok('save_options', avoid_countries=['DE'])
        self.assertEqual(self.start()['result'], dict(way='without_server'))
