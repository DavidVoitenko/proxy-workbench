"""The memory of the servers that opened a needed site: what it keeps, what it forgets, and where a search begins."""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
import time
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes.model import Node
from proxy_workbench.unblock.service.one_site import opened as service_opened
from proxy_workbench.unblock.service import sites as service_sites
from tests.unblock.service import test_unblock_auto as auto
from tests.unblock.service.test_unblock_service import link, until


def server(number):
    return Node.build(dict(type='ss', server=f'198.51.100.{number}', port=443, cipher='aes-128-gcm', password='pw'), f'n{number}')


class Memory(unittest.TestCase):
    def setUp(self):
        self.saved, self.needed, self.writes = {}, ['news.test', 'mail.test'], 0

        def put(**changes):
            self.writes += 1
            self.saved = {name: value for name, value in {**self.saved, **changes}.items() if value is not None}
        self.memory = service_opened.Opened(SimpleNamespace(
            options=lambda: dict(must_open=self.needed), private=SimpleNamespace(
                get=lambda name, default=None: self.saved.get(name, default), set=put)))

    def order(self, *sites):
        found = self.memory.order(sites or None)
        return sorted(found, key=found.get)

    def test_who_opened_most_comes_first_and_then_the_latest(self):
        one, two, three = map(server, (1, 2, 3))
        with mock.patch.object(service_opened.time, 'time', return_value=time.time() - 7200):
            self.memory.learn([(one, {'news.test': None}), (two, {'news.test': None, 'mail.test': None})])
        self.memory.learn([(three, {'news.test': None, 'mail.test': 'throttled'})])
        self.assertEqual(self.order(), [node.key[:16] for node in (two, three, one)])
        self.assertEqual(self.order('mail.test'), [two.key[:16]])
        self.assertEqual(self.memory.view(), {'news.test': 3, 'mail.test': 1})

    def test_equal_servers_share_a_place(self):
        """A search meets several of them at once. The country and the seed of this computer decide between them."""
        self.memory.learn([(server(number), {'news.test': None}) for number in (1, 2, 3)])
        self.assertEqual({*self.memory.order().values()}, {0})

    def test_a_refusal_ends_it_and_silence_does_not(self):
        one = server(1)
        self.memory.learn([(one, {'news.test': None, 'mail.test': None})])
        self.memory.learn([(one, {'news.test': 'site_unreachable', 'mail.test': 'site_unreachable'})])
        self.assertEqual(self.memory.view(), {'news.test': 1, 'mail.test': 1})
        for code in ('site_refused', 'site_captcha', 'site_country', 'tls_intercepted'):
            with self.subTest(code):
                self.memory.learn([(one, {'news.test': None})])
                self.memory.learn([(one, {'news.test': code})])
                self.assertNotIn('news.test', self.memory.view())

    def test_only_sites_of_the_list_and_only_while_they_stand_there(self):
        self.memory.learn([(server(1), {'news.test': None, 'www.wikipedia.org': None})])
        self.assertEqual({*self.saved['opened']}, {'news.test'})
        self.needed = ['mail.test']
        self.assertEqual(self.order(), [])
        self.memory.clean()
        self.assertNotIn('opened', self.saved)

    def test_it_stays_small_and_grows_old(self):
        self.memory.learn([(server(number), {'news.test': None}) for number in range(1, 40)])
        self.assertEqual(self.memory.view(), {'news.test': service_opened.EACH})
        with mock.patch.object(service_opened.time, 'time', return_value=time.time() + service_opened.AGE + 1):
            self.assertEqual(self.order(), [])

    def test_the_same_answer_is_not_written_with_every_look(self):
        one = server(1)
        for _ in range(5):
            self.memory.learn([(one, {'news.test': None})])
        self.assertEqual(self.writes, 1)

    def test_a_damaged_file_is_an_empty_one(self):
        now = int(time.time())
        for value in ([], {'news.test': 3}, {'news.test': {'x': now, '0' * 16: 'soon', '1' * 16: now + 10 ** 6, '2' * 16: True}}):
            with self.subTest(value):
                self.saved = dict(opened=value) if type(value) is dict else {}
                self.assertEqual(self.order(), [])
                self.memory.learn([(server(1), {'news.test': None})])
                self.assertEqual(self.memory.view(), {'news.test': 1})

    def test_a_deleted_server_is_forgotten(self):
        one, two = server(1), server(2)
        self.memory.learn([(one, {'news.test': None}), (two, {'news.test': None})])
        self.memory.drop([one.key[:16]])
        self.assertEqual(self.order(), [two.key[:16]])


class SearchTests(auto.Case):
    """Through the ladder: which servers are asked first the next time."""

    def test_the_next_search_begins_with_those_that_opened_the_site(self):
        self.lists = [auto.stranger(f'Public {number}', 443, f'5.0.0.{number}') for number in range(1, 31)]
        self.opens.add('Public 17')
        self.assertEqual(self.start(allow_public=True, must_open=['needed.test'])['result'], dict(way='public'))
        until(lambda: self.service.opened.view())
        self.ok('stop')
        self.phase('stopped')
        # Days later: nothing is left in the memory of the process, and the list is as long as before.
        self.service.sites.clear()
        self.service.private.set(auto_ways=None)
        self.asked.clear()
        self.assertEqual(self.start(allow_public=True, must_open=['needed.test'])['result'], dict(way='public'))
        first = next(names for names in self.asked if type(names) is list)
        self.assertIn('Public 17', first)
        self.assertLessEqual(len(first), 12)

    def test_the_order_of_a_look_and_a_site_that_leaves_the_list(self):
        self.ok('add', text='\n'.join(link(name, 443 + place) for place, name in enumerate(('A', 'B', 'C', 'D'))))
        self.ok('save_options', must_open=['needed.test'])
        nodes = {node.name: node for node in self.service.usable(False)}
        self.service.opened.learn([(nodes['C'], {'needed.test': None})])
        seen = []

        def look(found, asked, *_, **__):
            seen.append([node.name for node in asked])
            return []
        settings = {**self.service.options(), 'ladder': False}
        with mock.patch.object(service_sites.Sites, '_look', look), self.assertRaises(Exception):
            self.service.sites.choose(list(nodes.values()), settings, None, lambda: False)
        self.assertEqual(seen[0][0], 'C')
        self.assertIn(nodes['C'].key[:16], json.dumps(self.service.private.get('opened')))
        self.assertNotIn('needed.test', json.dumps(self.ok('state').get('events')))
        self.ok('save_options', must_open=[])
        self.assertIsNone(self.service.private.get('opened'))

    def old(self, days):
        """A server that opened the site so many days ago, as the file has it."""
        self.ok('save_options', must_open=['needed.test'])
        self.service.private.set(opened={'needed.test': {'a' * 16: int(time.time()) - days * 86400}})

    def on_the_disk(self):
        return json.loads((self.data / 'unblock' / 'service.json').read_text('utf-8')).get('opened')

    def test_what_has_grown_old_leaves_the_file_with_the_next_start(self):
        for days, left in ((13, True), (15, False), (90, False)):
            with self.subTest(days):
                self.old(days)
                self.assertTrue(self.on_the_disk())
                self.service.close()
                self.service = self.make()
                self.ok('state')
                self.assertEqual(bool(self.on_the_disk()), left)

    def test_what_has_grown_old_leaves_the_file_of_a_running_application(self):
        """Nobody searches, saves or looks at the page for weeks."""
        self.service.close()
        self.service = self.make(control=True)
        self.service._listen, pause = lambda: None, asyncio.sleep
        with mock.patch.object(service_opened.asyncio, 'sleep', lambda seconds: pause(.01 if seconds == 3600 else seconds)):
            self.service.open()
            self.old(15)
            until(lambda: self.on_the_disk() is None)

    def test_a_deleted_subscription_takes_its_servers_out_of_the_memory(self):
        async def fetch(url):
            return link('Theirs').encode()
        self.ok('add', text=link('Mine', 444))
        ident = self.service.store.add_subscription('https://provider.test/list')
        self.service.fetch = lambda **_: fetch
        self.assertEqual(self.job('refresh', id=ident)['state'], 'done')
        self.ok('save_options', must_open=['needed.test'])
        nodes = {node.name: node for node in self.service.usable(False)}
        reserved = auto.stranger('Reserved', 445)
        self.service.store.save_public([reserved])
        self.service.reserve.save([reserved], time.time())
        self.service.opened.learn([(node, {'needed.test': None}) for node in (*nodes.values(), reserved)])
        self.ok('remove', subscription=ident)
        self.assertEqual({*self.service.private.get('opened')['needed.test']}, {nodes['Mine'].key[:16], reserved.key[:16]})

    def test_a_server_that_is_never_to_be_used_again_is_forgotten(self):
        node = auto.stranger('Public', 444)
        self.service.store.save_public([node])
        self.ok('save_options', must_open=['needed.test'], allow_public=True)
        self.service.opened.learn([(node, {'needed.test': None})])
        self.ok('countries.ban', id=node.key[:16])
        self.assertIsNone(self.service.private.get('opened'))

    def test_a_deleted_key_is_forgotten(self):
        self.ok('add', text=link('Mine'))
        self.ok('save_options', must_open=['needed.test'])
        node, = self.service.usable(False)
        self.service.opened.learn([(node, {'needed.test': None})])
        self.ok('remove', ids=[node.key[:16]])
        self.assertIsNone(self.service.private.get('opened'))


if __name__ == '__main__':
    unittest.main()
