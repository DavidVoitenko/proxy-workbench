"""Network choices, ordinary service entry points with an imitated network."""
import hashlib
from dataclasses import replace
from unittest import mock

from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import Node
from proxy_workbench.unblock.service.one_site import fit
from proxy_workbench.unblock.service import rules, sites
from tests.unblock.service import test_unblock_auto as ladder
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service import test_unblock_shield as shield


def web(name, port=443, **options):
    return Node.build(dict(type='trojan', server='192.0.2.1', port=port, password='sample', **options), name)


def document(options):
    return profile.encode(profile.build([web('One'), web('Two', 80)], options, mixed_port=1234))


class Choices(base.Case):
    def test_retry_that_fails_on_arrival_restores_the_original_site_paths(self):
        self.connect('One', 'Two', 'Closed', two_paths=True)
        session = self.sessions[-1]
        saved = ('a.test>' + self.ident('One'), 'b.test>' + self.ident('Two'))
        session.options = replace(session.options, site_paths=saved)
        session.site_paths = lambda: dict(item.split('>') for item in session.loaded.site_paths)
        closed = self.service.find(self.ident('Closed'))
        with mock.patch.object(fit, '_ask', return_value={'b.test': 'site_refused'}), \
                mock.patch.object(fit, '_beside', return_value=[(closed, {'b.test': None})]):
            row = self.job('sites.retry', site='b.test')
        self.assertEqual(row['code'], 'no_working_node')
        self.assertEqual(session.loaded.site_paths, saved)

    def test_retry_uses_the_site_winner_as_the_previous_server(self):
        self.connect('One', 'Two', two_paths=True)
        session = self.sessions[-1]
        other = next(node for node in session.nodes if node != session.now)
        session.site_paths = lambda: {'news.test': other.key[:16]}
        with mock.patch.object(fit, '_ask', return_value={'news.test': 'site_refused'}), \
                mock.patch.object(fit, '_beside', return_value=[]) as attempt:
            row = self.job('sites.retry', site='news.test')
        self.assertEqual(row['result']['previous'], other.key[:16])
        self.assertEqual(attempt.call_args.args[1], [session.now])
        self.assertEqual(self.service.sites.declined(['news.test']), {other.key})

    def test_different_paths_do_not_produce_a_false_speed_comparison(self):
        self.connect('One', 'Two', two_paths=True)
        session = self.sessions[-1]
        other = next(node for node in session.nodes if node != session.now)
        session.site_paths = lambda: {'news.test': other.key[:16]}
        with mock.patch.object(fit, '_sample', side_effect=[(3500, 200, None), (50, 204, None)]):
            row = self.job('sites.slow', site='news.test')
        self.assertEqual(row['result']['code'], 'unknown')

    def test_upgrade_from_44_and_45_without_opt_ins_keeps_the_same_routes(self):
        # The saved defaults of each release, independent of today's OPTIONS.
        old = dict(mode='all', strategy='auto', domains=[], direct_domains=[], chain=[], system_proxy=True,
                   kill_switch=False, allow_public=False, use_desync=False, must_open=[], device=False,
                   auto=False, hide_address=False, country='', tell_lost=True, direct_apps=[], apps_mode='direct',
                   block_ads=False, avoid_countries=[], use_tor=False, use_warp=False, shield='one', entry_country='',
                   own_place='', checked_only=False, strange_on=False, home_off=False)
        later = dict(old, weak_link=False, strict_network=False, two_paths=False, site_countries={})
        for release, saved in [('4.4', old), ('4.5', later)]:
            with self.subTest(release):
                self.service.private.set(options=saved)
                current = self.ok('state')['options']
                self.assertEqual({key: current[key] for key in saved}, saved)
                for key in ('weak_link', 'strict_network', 'two_paths', 'game_mode', 'minecraft_direct'):
                    self.assertIs(current[key], False, key)
                self.assertEqual(current['site_countries'], {})
                self.assertEqual(current['minecraft_servers'], [])
                self.assertEqual(self.service.private.get('options'), saved)
                self.assertEqual(self.sessions, [])
                options = self.service.connection.options(self.service.options())
                self.assertEqual(document(options), document(profile.Options()))
                self.assertEqual(hashlib.sha256(document(options)).hexdigest(),
                                 '54fde18173753f8d686d7b946e59bfa168af0d431c62cc3a92529483408e62d8')

    def test_old_settings_round_trip_bad_values_and_identical_disabled_document(self):
        names = ('weak_link', 'strict_network', 'two_paths')
        self.service.private.set(options={'tell_lost': False, 'unknown_before': True, 'weak_link': 'yes'})
        self.assertTrue(all(self.ok('state')['options'][name] is False for name in names))
        for name in names:
            self.assertEqual(self.act('save_options', **{name: 1})['code'], 'invalid_request')
        self.ok('save_options', **dict.fromkeys(names, True))
        self.assertTrue(all(self.ok('state')['options'][name] for name in names))
        self.ok('save_options', **dict.fromkeys(names, False))
        saved = self.service.private.get('options')
        self.assertTrue(saved['unknown_before'])
        self.assertFalse(saved['tell_lost'])
        restored = self.service.connection.options(self.service.options())
        self.assertEqual(document(restored), document(profile.Options()))
        self.assertEqual(hashlib.sha256(document(restored)).hexdigest(), '54fde18173753f8d686d7b946e59bfa168af0d431c62cc3a92529483408e62d8')

    def test_weak_link_controls_regular_checks_but_not_protection(self):
        conn = self.service.connection
        normal = conn.options(self.service.options())
        weak = conn.options(self.service.options({'weak_link': True}))
        self.assertNotEqual(document(weak), document(normal))
        self.assertEqual((weak.interval, normal.interval), (1200, 300))
        self.assertEqual(runtime.Timing().for_link(True).timeout, 12)
        self.assertEqual(runtime.Timing().for_link(True).probe, 90)
        self.assertEqual(runtime.Timing().for_link(True).spare, 300)
        self.assertEqual(runtime.Timing().for_link(False), runtime.Timing())
        self.assertEqual(self.ok('network.suggest')['hourly'], {
            'normal': {'probes': 180, 'site_checks': 12, 'sample_bytes': 491520},
            'weak_link': {'probes': 40, 'site_checks': 3, 'sample_bytes': 122880}})
        self.connect(weak_link=True, remember=False, kill_switch=True)
        self.assertTrue(self.sessions[-1].held)
        self.assertEqual(self.sessions[-1].loaded.interval, 1200)
        self.assertTrue(self.view()['weak_link'])
        self.assertEqual(profile.build([web('One')], weak, mixed_port=1234)['proxy-groups'][1]['timeout'], 12000)
        self.assertFalse(self.service.options()['weak_link'])
        self.ok('start', weak_link=False, system_proxy=False, kill_switch=True)
        self.phase('connected')
        base.until(lambda: self.sessions[-1].loaded.interval == 300)
        self.assertTrue(self.sessions[-1].held)

    def test_scheduled_visits_and_reserve_resume_after_return_to_normal(self):
        service, watch = self.service, self.service.sites
        service.private.set(auto_asked=True, options={'allow_public': True})
        with mock.patch.object(service.connection, 'session', mock.Mock()), \
                mock.patch.object(service.connection, 'steady', return_value=True), \
                mock.patch.object(watch, 'wanted', return_value=('example.org',)), \
                mock.patch.object(sites, 'time') as clock:
            clock.monotonic.return_value = 10
            for weak, period in ((False, 300), (True, 1200), (False, 300)):
                service.connection.settings['weak_link'] = weak
                watch.tick()
                self.assertEqual(watch._due, 10 + period)
                self.assertIs(service.reserve.due(), not weak)

    def test_slow_measurements_must_continue_and_offer_is_consumed_only_once(self):
        self.connect()
        base.until(self.service.connection.steady)
        session = runtime.Session(None)
        self.sessions[-1].weak_line = session.weak_line
        with mock.patch.object(runtime, 'time') as clock:
            now = clock.monotonic
            for age, delay in [(0, 1300), (40, 1000), (60, 120), (80, 1200), (100, 1300), (140, 1500)]:
                now.return_value = 1000 + age
                session.measured(delay)
            self.assertIsNone(self.ok('network.suggest')['suggestion'])
            for age in (160, 180, 200):
                now.return_value = 1000 + age
                session.measured(1300)
            self.assertEqual(self.ok('network.suggest')['suggestion'], 'weak_link')
            self.assertFalse(self.service.options()['weak_link'])
            self.assertIsNone(self.ok('network.suggest')['suggestion'])
        self.service.close()
        self.service = self.make()
        self.connect()
        base.until(self.service.connection.steady)
        self.sessions[-1].weak_line = lambda: True
        self.assertIsNone(self.ok('network.suggest')['suggestion'])

    def test_strict_filter_applies_to_manual_selection_and_restores_all(self):
        nodes = [web('One'), web('Port', 8443), web('Two', 80), base.parse_link(base.link('Raw')),
                 Node.build({'type': 'hysteria2', 'password': 'sample', 'server': '192.0.2.4', 'port': 443}, 'UDP')]
        self.service.save_nodes(nodes)
        self.ok('save_options', strict_network=True)
        self.assertEqual([n.name for n in self.service.connection.candidates(self.service.options())], ['One', 'Two'])
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertEqual({n.name for n in self.sessions[-1].nodes}, {'One', 'Two'})
        self.assertEqual(self.act('select', id=self.ident('Port'))['code'], 'invalid_selection')
        self.assertTrue(self.view()['strict_network'])
        self.ok('start', system_proxy=False, strict_network=False)
        base.until(lambda: len(self.sessions[-1].nodes) == 5)
        self.assertEqual(set(self.sessions[-1].nodes), set(nodes))

    def test_web_transports_and_alternate_ports(self):
        node = Node.build({'type': 'vless', 'server': '192.0.2.9', 'port': 80, 'network': 'ws'}, 'WS')
        self.assertTrue(rules.web_like(node))
        self.assertFalse(rules.web_like(node.replace(port=81)))
        self.assertFalse(rules.web_like(node.replace(network='tcp')))
        self.assertFalse(rules.web_like(node.replace(network='xhttp', tls=True,
                                                    xhttp_opts={'download-settings': {'port': 8888}})))
        self.assertFalse(rules.web_like(node.replace(network='grpc', tls=True, alpn=['h3'])))
        self.assertFalse(rules.web_like(node.replace(network='tcp', tls='no')))
        self.assertFalse(rules.web_like(node.replace(network='grpc', tls=True, alpn=['h3', 'h3-29'])))
        self.assertFalse(rules.web_like(node.replace(network='grpc', tls=True, alpn=['h2', None])))
        self.assertFalse(rules.web_like(Node.build(dict(type='mieru', server='192.0.2.9', port=80, transport=42))))

    def test_web_filter_does_not_trust_options_ignored_by_the_transport(self):
        proxy = Node.build(dict(type='socks5', server='192.0.2.4', port=443))
        self.assertFalse(rules.web_like(proxy))
        self.assertTrue(rules.web_like(proxy.replace(tls=True)))
        raw = Node.build(dict(type='vless', server='192.0.2.4', port=443, **{'reality-opts': {'unused': True}}))
        self.assertFalse(rules.web_like(raw))

    def test_timeout_offers_strict_mode_but_clock_and_login_errors_do_not(self):
        connection = self.service.connection
        connection.code = 'no_working_node'
        for reason in ('sign_in_first', 'clock_wrong', 'offline'):
            connection.reason = reason
            self.assertIsNone(self.ok('network.suggest')['suggestion'])
        connection.reason = 'timeout'
        self.assertEqual(self.ok('network.suggest')['suggestion'], 'strict_network')

    def test_strict_cannot_fall_back_to_a_direct_connection(self):
        result = self.act('start', strict_network=True, without_server=True, domains=['example.org'], system_proxy=False)
        self.assertEqual(result['code'], 'invalid_mode')
        self.assertFalse(self.sessions)


class StrictSearch(ladder.Case):
    def test_quick_proxy_search_never_uses_country_domains_as_probes(self):
        self.start(allow_public=True, site_countries={'a.test': 'DE'}, must_open=['www.a.test', 'free.test'])
        searched = [row[1] for row in self.asked if isinstance(row, tuple) and row[0] == 'search']
        self.assertEqual(searched, [('free.test',)])

    def test_auto_refreshes_country_rules_before_a_new_search(self):
        self.service.save_nodes([web('One')])
        self.opens.add('One')
        self.assertEqual(self.start()['result'], {'way': 'own'})
        self.ok('save_options', site_countries={'a.test': 'DE'})
        self.service.auto._read_wishes()
        self.assertNotIn('without_server', self.service.auto._order())
        self.ok('save_options', site_countries={})
        self.service.auto._read_wishes()
        self.assertIn('without_server', self.service.auto._order())

    def test_main_candidates_never_probe_a_site_reserved_for_a_country(self):
        self.service.save_nodes([web('One')])
        self.opens.add('One')
        watch = self.service.sites
        with mock.patch.object(watch, '_look', wraps=watch._look) as look:
            row = self.start(must_open=['www.a.test', 'free.test'], site_countries={'a.test': 'DE'})
        self.assertEqual(row['result'], {'way': 'own'})
        self.assertTrue(look.called)
        for call in look.call_args_list:
            self.assertEqual(tuple(call.args[1]), ('free.test',))

    def test_auto_does_not_probe_or_fall_back_to_direct_for_a_country_site(self):
        self.bypass.add(None)
        settings = dict(allow_public=False, must_open=['www.a.test'])
        row = self.start(site_countries={'a.test': 'DE'}, **settings)
        self.assertEqual(row['state'], 'failed')
        self.assertNotIn('without_server', self.steps())
        self.assertNotIn(None, self.asked)
        self.assertEqual(self.start(site_countries={}, **settings)['result'], {'way': 'without_server'})

    def test_no_direct_confirmation_of_refusals_while_protected(self):
        watch = self.service.sites
        with mock.patch.object(watch, 'suspects', return_value=['a.test']), \
                mock.patch.object(sites, 'visits', return_value={'a.test': None}) as visits:
            for wish in (dict(kill_switch=True), dict(hide_address=True), dict(shield='two'), dict(shield='tor')):
                with self.subTest(wish=wish):
                    self.service.private.set(options=wish)
                    watch._hear(self.service.options())
                    visits.assert_not_called()

    def test_a_failure_on_one_path_does_not_invent_a_failure_for_the_other_site(self):
        one, two = web('One'), web('Two', 80)
        self.service.save_nodes([one, two])
        self.opens.update(('One', 'Two'))
        self.assertEqual(self.start(two_paths=True, must_open=['a.test', 'b.test'])['state'], 'done')
        watch = self.service.sites
        paths = {'a.test': one.key[:16], 'b.test': two.key[:16]}
        result = {'a.test': None, 'b.test': 'site_refused'}
        with mock.patch.object(watch, 'active_paths', return_value=paths), \
                mock.patch.object(watch, 'live', return_value=result), \
                mock.patch.object(self.service.connection, 'replace') as change:
            self.service.loop.run(watch.recheck())
        change.assert_awaited_once()
        self.assertEqual(watch._recent(two), result)
        self.assertEqual(watch._recent(one), dict.fromkeys(result))

    def test_a_new_candidate_does_not_displace_a_checked_site_winner(self):
        old = [web('One'), web('Two', 80)]
        third = Node.build(dict(type='trojan', server='192.0.2.3', port=443, password='sample'), 'Three')
        names = ['a.test', 'b.test']
        self.opens.update(('One', 'Two', 'Three'))
        settings = self.service.options(dict(two_paths=True, must_open=names))
        watch, options = self.service.sites, self.service.connection.options(settings)
        paths = {name: node.key[:16] for name, node in zip(names, old)}
        with mock.patch.object(watch, 'active_paths', return_value=paths):
            chosen = watch.choose([third, *old], settings, options, lambda: False)
            self.assertEqual(set(chosen[:2]), set(old))
            self.assertEqual(dict(item.split('>') for item in watch.paths(chosen, names)), paths)

    def test_turning_every_mode_off_restores_the_public_search_and_document(self):
        names = ('weak_link', 'strict_network', 'two_paths')
        self.ok('save_options', **dict.fromkeys(names, True))
        self.lists = [Node('Public', web('Public', 80).options, 'public')]
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True, **dict.fromkeys(names, False))['result'], {'way': 'public'})
        self.assertEqual(list(self.steps()), ['own', 'public', 'without_server', 'warp', 'proxies', 'reserve', 'tor'])
        self.assertEqual(self.steps()['own'], ('skipped', 'no_nodes'))
        self.assertEqual(self.steps()['public'], ('chosen', None))
        session = self.sessions[-1]
        self.assertEqual(session.log, ['start'])
        self.assertTrue(all(not self.view()[name] for name in names))
        self.assertEqual(session.loaded.strategy, 'fallback')
        self.assertIsNotNone(session.loaded.plain_port)
        # 4.4.0 with fixed local ports. The HTTP guard gets an ephemeral port on each start.
        config = profile.build(session.nodes, replace(session.loaded, plain_port=1235), mixed_port=1234)
        self.assertEqual(hashlib.sha256(profile.encode(config)).hexdigest(),
                         '5f3d7786f9a4f43fef41f46f159c0d844ded526710c97e95f06598d452dc83d6')

    def test_a_personal_server_does_not_forget_the_last_public_carrier(self):
        connection = self.service.connection
        public = ladder.stranger('Public').public()
        with mock.patch.object(self.service.shield, 'carried') as remember:
            for node in (public, web('One').public(), public):
                self.service.loop.run(connection._carried({'current': node}))
        remember.assert_called_once_with(public['id'])

    def test_one_remembered_server_does_not_end_the_search_for_two(self):
        nodes = [web('One'), web('Two', 80)]
        self.service.save_nodes(nodes)
        self.opens.update(('One', 'Two'))
        self.ok('save_options', must_open=['news.test'])
        self.service.opened.learn([(nodes[0], {'news.test': None})])
        self.assertEqual(self.start(two_paths=True)['state'], 'done')
        self.assertTrue(self.sessions[-1].loaded.two_paths)
        self.assertEqual(set(self.sessions[-1].nodes), set(nodes))

    def test_enabling_two_paths_compares_sites_even_after_an_ordinary_check(self):
        nodes = [web('One'), web('Two', 80)]
        watch, settings = self.service.sites, self.service.options({'must_open': ['news.test']})
        self.opens.update(('One', 'Two'))
        for enabled in (False, True):
            settings['two_paths'] = enabled
            watch.choose(nodes, settings, self.service.connection.options(settings), lambda: False)
        self.assertEqual(self.asked.count(['One', 'Two']), 2)

    def test_no_race_when_a_device_could_not_check_sites_beside_the_tunnel(self):
        nodes = [web('One'), web('Two', 80)]
        settings = self.service.options({'two_paths': True, 'must_open': ['news.test']})
        conn = self.service.connection
        with mock.patch.object(conn, 'captured', return_value=True), mock.patch.object(conn, '_open') as opened:
            self.service.loop.run(conn._connect(nodes, settings, None, ['news.test'], lambda: False, False, shut=True))
            self.assertFalse(opened.call_args.args[1].two_paths)

    def test_weak_link_also_reaches_the_reserve_scan(self):
        conn = self.service.connection
        for weak in (False, True, False):
            conn.settings['weak_link'] = weak
            with mock.patch.object(sites.controller, 'check', return_value=[]) as check:
                self.service.loop.run(conn._shorter(self.lists, lambda: False))
            self.assertEqual(check.call_args.kwargs.get('timeout', 5), 12 if weak else 5)

    def test_both_public_site_winners_are_excluded_from_future_second_hops(self):
        self.lists = [ladder.stranger('First', 443), ladder.stranger('Second', 444)]
        self.opens.update(('First', 'Second'))
        names = ['a.test', 'b.test']
        paths = {name: node.key[:16] for name, node in zip(names, self.lists)}
        with mock.patch.object(base.Session, 'site_paths', return_value=paths, create=True), \
                mock.patch.object(self.service.shield, 'carried') as remember:
            row = self.start(two_paths=True, allow_public=True, must_open=names)
            self.assertEqual(row['result'], {'way': 'public'})
            self.assertEqual({call.args[0] for call in remember.call_args_list}, set(paths.values()))

    def test_two_paths_does_not_replace_a_missing_pair_with_direct_access(self):
        self.bypass.add(None)
        self.assertEqual(self.start(two_paths=True, allow_public=False)['state'], 'failed')
        self.assertNotIn('without_server', self.steps())
        self.assertEqual(self.start(two_paths=False, allow_public=False)['result'], {'way': 'without_server'})

    def test_auto_compares_real_site_results_and_rechecks_only_their_own_server(self):
        names = ['a.test', 'b.test']
        one, two = web('One'), web('Two', 80)
        self.service.save_nodes([one, two])
        self.opens.update(('One', 'Two'))

        def replies(nodes, scan):
            for name, first, second in [(names[0], one, two), (names[1], two, one)]:
                scan.on_site(first, name, None)
                scan.on_site(second, name, None)
            for node in nodes:
                scan.found(sites.Seen(node, dict.fromkeys(names)))

        watch = self.service.sites
        with mock.patch.object(sites.controller, 'Cores'), mock.patch.object(sites.Sites, '_look', self.real_look), \
                mock.patch.object(watch, '_open', replies), \
                mock.patch.object(sites.time, 'monotonic_ns', return_value=15_625_000):
            self.assertEqual(self.start(two_paths=True, must_open=names)['state'], 'done')
        session = self.sessions[-1]
        winners = {names[0]: one.key[:16], names[1]: two.key[:16]}
        self.assertEqual(dict(item.split('>') for item in session.loaded.site_paths), winners)
        session.site_paths = lambda: winners
        self.assertEqual(watch.paths([two, one], names), session.loaded.site_paths)
        result = {'a.test': None, 'b.test': 'tls_intercepted'}
        with mock.patch.object(watch, 'live', return_value=result), \
                mock.patch.object(self.service.connection, 'replace') as replace, \
                mock.patch.object(self.service.guard, 'certificates') as alert:
            self.service.loop.run(watch.recheck())
            replace.assert_awaited_once()
            alert.assert_awaited_once_with(two, ['b.test'])
        self.assertTrue(watch.passed(one))
        self.assertFalse(watch.passed(two))
        self.assertEqual(self.service.opened.view(), {'a.test': 2, 'b.test': 1})

    def test_weak_link_waits_longer_at_both_stages_of_a_long_list(self):
        nodes = [web('A', 1000 + number) for number in range(sites.MANY + 1)]
        for weak, ping, visit in ((False, 5, 8), (True, 12, 12), (False, 5, 8)):
            settings = self.service.options({'weak_link': weak})
            watch = sites.Sites(self.service)
            with mock.patch.object(sites.controller, 'Cores'), mock.patch.object(
                    sites.controller, 'check', return_value=[]) as ask, mock.patch.object(
                    sites, '_Scan', wraps=sites._Scan) as scan:
                self.real_look(watch, nodes, ('a.test',), self.service.connection.options(settings), lambda: False, 3)
            self.assertEqual(ask.call_args.kwargs.get('timeout', 5), ping)
            self.assertEqual(scan.call_args.kwargs['timeout'], visit)

    def test_two_paths_share_site_checks_and_never_admit_a_failed_server(self):
        self.service.save_nodes([web('One'), web('Two', 80), web('Closed', 8443)])
        self.opens.update(('One', 'Two'))
        row = self.start(two_paths=True, must_open=['example.org'])
        self.assertEqual(row['result'], {'way': 'own'})
        self.assertIn(['Closed', 'One', 'Two'], self.asked)
        self.assertTrue(self.sessions[-1].loaded.two_paths)
        self.assertEqual({n.name for n in self.sessions[-1].nodes}, {'One', 'Two'})
        self.assertTrue(all(self.service.sites.passed(n) for n in self.sessions[-1].nodes))

    def test_no_bypass_or_other_transports_or_unapproved_servers(self):
        self.service.save_nodes([web('Right'), web('Bad', 8443), base.parse_link(base.link('Raw'))])
        self.opens.update(('Right', 'Bad', 'Raw'))
        row = self.start(strict_network=True, use_tor=True)
        self.assertEqual(row['result'], {'way': 'own'})
        self.assertEqual(set(self.steps()), {'own', 'public', 'reserve'})
        self.assertEqual([n.name for n in self.sessions[-1].nodes], ['Right'])
        self.assertNotIn(['Bad', 'Raw', 'Right'], self.asked)
        self.assertEqual(self.service.auto._order(), ('own', 'public', 'reserve'))
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.start(strict_network=False)['result'], {'way': 'own'})
        self.assertIn('without_server', self.steps())

    def test_failure_offers_without_enabling_the_filter(self):
        self.service.save_nodes([web('Silent')])
        self.assertEqual(self.start()['state'], 'failed')
        self.assertEqual(self.ok('network.suggest')['suggestion'], 'strict_network')
        self.assertFalse(self.service.options()['strict_network'])
        self.assertIsNone(self.ok('network.suggest')['suggestion'])


class Protection(shield.Levels):
    def test_tor_can_prepare_even_in_strict_mode(self):
        self.tor()
        with mock.patch.object(self.service.auto, '_bring_tor', new_callable=mock.AsyncMock) as prepare:
            row = self.start(shield='tor', use_tor=True, strict_network=True, two_paths=True)
            self.assertEqual(row['result'], {'way': 'tor'})
            prepare.assert_awaited_once()
        self.assertFalse(self.view()['strict_network'])
        self.assertFalse(self.sessions[-1].loaded.two_paths)
