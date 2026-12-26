"""Two allowed servers, the first answer and the address kept by a site."""
import threading
from dataclasses import replace
from unittest import mock

from proxy_workbench.unblock.connection import controller, runtime
from proxy_workbench.unblock.nodes import profile
from tests.unblock.connection import test_unblock_runtime as fake
from tests.unblock.service import test_unblock_service as base


class Choices(base.Case):
    def test_stronger_wishes_never_use_two_paths(self):
        service = self.service
        both = [fake.node('A'), fake.node('B')]

        def chosen(**changes):
            settings = service.options(dict(two_paths=True, **changes))
            return service.connection.options(settings, nodes=both).two_paths

        self.assertTrue(chosen())
        for fields in ({'country': 'DE'}, {'avoid_countries': ['DE']}, {'hide_address': True},
                       {'only': 'tor'}, {'shield': 'two'}, {'shield': 'sealed'}, {'shield': 'tor'},
                       {'strategy': 'manual'}, {'strategy': 'fallback'}, {'chain': ['a', 'b']},
                       {'pairs': ['a:b']}, {'without_server': True}):
            with self.subTest(fields=fields):
                self.assertFalse(chosen(**fields))
        service.private.set(selected=both[0].key[:16])
        self.assertFalse(chosen())
        service.private.set(selected=None, options={'hide_address': True})
        self.assertFalse(chosen(hide_address=False))

    def test_button_and_manual_pin(self):
        self.connect('One', 'Two', two_paths=True)
        self.assertTrue(self.sessions[-1].loaded.two_paths)
        self.ok('select', id=self.ident('Two'))
        base.until(lambda: self.view()['current']['name'] == 'Two')
        self.ok('start', two_paths=True, system_proxy=False)
        base.until(lambda: not self.sessions[-1].loaded.two_paths)
        self.assertEqual(self.view()['current']['name'], 'Two')


class Paths(fake.SessionCase):
    def test_a_server_named_like_a_site_group_cannot_displace_the_winner(self):
        self.health(one=1, two=2)
        two = fake.node('two')
        group = 'Site-' + two.key[:16]
        one = replace(fake.node('one'), name=group)
        session = self.session(profile=profile)
        session.start([one, two], profile.Options(test_url=fake.URL, two_paths=True,
                                                 site_paths=('a.test>' + two.key[:16],)))
        self.assertEqual(session.site_paths(), {'a.test': two.key[:16]})
        self.assertEqual(session._core.controller.current(group + '+'), 'two')

    def test_large_pool_inside_the_tunnel_still_uses_two_paths(self):
        session = self.session(profile=profile, port=12345)
        nodes = tuple(fake.node(f'n{n}') for n in range(runtime.LIVE_MAX + 1))
        with mock.patch.object(session, '_captured', return_value=True):
            self.assertEqual(len(session._pick(nodes, profile.Options(two_paths=True))), 2)

    def test_a_new_candidate_cannot_displace_a_site_winner_on_reload(self):
        self.health(one=2, two=3, three=1)
        pair = [fake.node('one'), fake.node('two')]
        winners = {site: node.key[:16] for site, node in zip(('a.test', 'b.test'), pair)}
        options = profile.Options(test_url=fake.URL, two_paths=True,
                                  site_paths=tuple(f'{name}>{ident}' for name, ident in winners.items()))
        session = self.session(profile=profile)
        session.start(pair, options)
        session.reload([fake.node('three'), *pair], options)
        self.assertEqual(session.site_paths(), winners)
        self.assertEqual({row['name'] for row in session.state()['nodes']}, {'one', 'two'})
        session.reload([fake.node('three'), *pair], profile.Options(test_url=fake.URL))
        self.assertFalse(session.site_paths())
        self.assertEqual(len(session.state()['nodes']), 3)

    def test_silent_initial_pair_does_not_hide_the_working_replacement(self):
        self.health(three=1)
        options = profile.Options(test_url=fake.URL, two_paths=True)
        session = self.session(profile=profile)
        nodes = [fake.node(name) for name in ('one', 'two', 'three')]
        with mock.patch.object(runtime, 'check', return_value=[controller.Result(nodes[2], 1)]):
            state = session.start(nodes, options)
        self.assertEqual(state['state'], 'on')
        self.assertFalse(state['two_paths'])
        self.assertEqual(fake.request(session.port), 'three')

    def test_sites_keep_different_winners_until_a_pin_or_failure(self):
        self.health(one=2, two=3)
        nodes = [fake.node('one'), fake.node('two')]
        winners = {site: node.key[:16] for site, node in zip(('a.test', 'b.test'), nodes)}
        options = profile.Options(test_url=fake.URL, two_paths=True,
                                  site_paths=tuple(f'{name}>{ident}' for name, ident in winners.items()))
        doc = profile.build(nodes, options, mixed_port=1234)
        self.assertTrue(doc['sniffer']['enable'])
        for name, ident in winners.items():
            self.assertIn(f'DOMAIN,{name},Site-{ident}', doc['rules'])
        session = self.session(profile=profile, timing=runtime.Timing(tick=.03, probe=90))
        session.start(nodes, options)
        core = session._core
        self.assertEqual(session.site_paths(), winners)
        self.assertNotIn('a.test', str(session.state()))
        for node in nodes:
            self.assertEqual(core.controller.current('Site-' + node.key[:16]), node.name)
        session.reload(nodes, options)
        self.assertEqual(session.site_paths(), winners)
        session.select('one')
        self.assertEqual(session.site_paths(), {})
        self.assertEqual(core.controller.current('Site-' + nodes[1].key[:16]), 'one')
        session.select()
        self.assertEqual(session.site_paths(), winners)
        self.health(one=1)
        session.test()
        self.wait(lambda: not session.site_paths())
        self.assertEqual(core.controller.current('Site-' + nodes[1].key[:16]), 'one')
        self.assertFalse(session.state()['two_paths'])

    def test_old_site_winner_cannot_override_a_new_promise(self):
        self.health(one=1, two=2)
        nodes = [fake.node('one'), fake.node('two')]
        options = profile.Options(test_url=fake.URL, two_paths=True, site_paths=('a.test>' + nodes[1].key[:16],))
        session = self.session(profile=profile)
        session.start(nodes, options)
        self.assertTrue(session.site_paths())
        session.rule = mock.Mock()
        session.rule.past.return_value = session.rule.back.return_value = False
        session.rule.server.side_effect = lambda node, *args: node.name == 'one'
        session.look()
        self.wait(lambda: not session.site_paths() and self.current(session) == 'one')
        self.assertFalse(session.state()['two_paths'])
        self.assertEqual(fake.request(session.port), 'one')

    def test_forbidden_or_duplicate_host_rules_are_rejected(self):
        for name in ('a.test,DIRECT', 'b..test', 'bad\nname', '127.0.0.1'):
            with self.subTest(name=name), self.assertRaises(fake.UnblockError):
                profile.Options(two_paths=True, site_paths=(name + '>' + 'a' * 16,))
        with self.assertRaises(fake.UnblockError):
            profile.Options(two_paths=True, site_paths=('a.test>' + 'a' * 16, 'a.test>' + 'b' * 16))

    def test_document_closes_first_and_only_two_are_in_url_test(self):
        nodes = [fake.node(n) for n in ('one', 'two', 'three')]
        groups = profile.build(nodes, profile.Options(two_paths=True), mixed_port=1234)['proxy-groups']
        self.assertEqual(groups[0]['proxies'][0], 'REJECT')
        self.assertEqual((groups[1]['type'], groups[1]['proxies']), ('url-test', ['one', 'two']))
        self.assertNotIn('DIRECT', groups[0]['proxies'])

    def test_weak_timing_reaches_the_watcher_and_is_reversible(self):
        self.health(one=2)
        normal = runtime.Timing(tick=.05)
        session = self.session(profile=profile, timing=normal)
        options = profile.Options(test_url=fake.URL, weak_link=True, interval=1200)
        session.start([fake.node('one')], options)
        self.assertEqual(session.timing, normal.for_link(True))
        after_weak = session._warm_at
        after_country = session._country_probe_at
        session.reload([fake.node('one')], profile.Options(test_url=fake.URL))
        self.assertEqual(session.timing, normal)
        self.assertLess(session._warm_at, after_weak)
        self.assertLess(session._country_probe_at, after_country)

    def test_first_to_answer_keeps_new_connections_and_reloads_until_failure(self):
        self.health(one=2, two=10, three=1)
        options = profile.Options(test_url=fake.URL, two_paths=True)
        session = self.session(profile=profile, timing=runtime.Timing(tick=.03, probe=90))
        nodes = [fake.node(n) for n in ('one', 'two', 'three')]
        asked, release = threading.Event(), threading.Event()
        real = controller.Controller.delay

        def delay(core, name, *args):
            if name == 'one':
                asked.set()
                if not release.wait(5):
                    raise AssertionError('the second path did not get its turn')
            if name == 'two' and not asked.wait(5):
                raise AssertionError('the first path never began')
            return real(core, name, *args)

        with mock.patch.object(controller.Controller, 'delay', delay):
            try:
                state = session.start(nodes, options)
                self.assertEqual(fake.request(state['port']), 'two')
                self.assertEqual(len(state['nodes']), 2)
            finally:
                release.set()
            self.wait(lambda: all(row['code'] is None for row in session.state()['nodes']))
            self.assertTrue(session.state()['two_paths'])
        self.assertEqual(fake.request(session.port), 'two')
        self.assertEqual(session.reload(nodes, options)['current']['name'], 'two')
        self.assertEqual(fake.request(session.port), 'two')
        self.health(one=2, three=1)
        self.assertEqual(session.reload(nodes, options)['current']['name'], 'one')
        self.assertEqual(fake.request(session.port), 'one')
        session.reload(nodes, replace(options, two_paths=False))
        self.assertEqual(len(session.state()['nodes']), 3)
        self.assertFalse(session.state()['two_paths'])
        self.assertEqual(fake.request(session.port), 'three')

    def test_unproved_server_cannot_win_and_no_answer_stays_closed(self):
        self.health(one=1, two=10)
        session = self.session(profile=profile)
        nodes = [fake.node('one'), fake.node('two')]
        options = profile.Options(test_url=fake.URL, two_paths=True)
        with mock.patch.object(session, 'permitted', lambda node, options: node.name == 'two'):
            state = session.start(nodes, options)
            self.assertEqual(fake.request(state['port']), 'two')
            self.wait(lambda: all(row['code'] is None for row in session.state()['nodes']))
            self.assertFalse(session.state()['two_paths'])
            self.health(one=1)
            self.assertEqual(session.reload(nodes, options)['state'], 'no_node')
            self.assertEqual(fake.request(state['port']), '')
