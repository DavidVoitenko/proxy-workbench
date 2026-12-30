"""Service, runtime, UI, and documentation tests for per-site country rules (idea-162)."""
from __future__ import annotations

import asyncio
from dataclasses import replace
import json
from pathlib import Path
import re
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import controller, runtime
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.service import moving as service_moving, rules as service_rules
from proxy_workbench.unblock.service.service import Service
from tests.unblock.connection import test_unblock_runtime as fake
from tests.unblock.service.test_unblock_service import Case, Session, link, until


ROOT = Path(__file__).resolve().parents[3]


class ServiceSiteCountryTests(Case):
    def test_country_rule_replaces_live_two_paths_until_removed(self):
        self.connect('One', 'Two', two_paths=True)
        session = self.sessions[-1]
        self.assertTrue(session.loaded.two_paths)
        self.ok('save_options', site_countries={'a.test': 'DE'})
        until(lambda: session.loaded.site_countries == {'a.test': 'DE'})
        self.assertFalse(session.loaded.two_paths)
        self.ok('save_options', site_countries={})
        until(lambda: not session.loaded.site_countries)
        self.assertTrue(session.loaded.two_paths)

    def test_stopped_site_check_needs_permission_with_kill_switch(self):
        from proxy_workbench.unblock.service import sites
        self.ok('save_options', kill_switch=True)
        with mock.patch.object(sites, 'visits', return_value={'a.test': None}) as visits, \
                mock.patch.object(sites, 'exit_country', return_value=None) as country:
            row = self.job('sites.check', sites=['a.test'])
        visits.assert_not_called()
        country.assert_not_called()
        self.assertEqual(row['code'], 'shows_address')

    def test_a_one_time_pin_or_chain_blocks_an_independent_country_search(self):
        self.add_server('One', 443, country='DE')
        self.add_server('Two', 444)
        self.ok('start', system_proxy=False, remember=False, chain=[self.ident('One'), self.ident('Two')])
        self.phase('connected')
        with mock.patch.object(controller, 'Cores') as cores, mock.patch.object(controller, 'check', return_value=[]):
            row = self.job('site_countries.find', country='DE')
        cores.assert_not_called()
        self.assertEqual(row['code'], 'not_allowed')

    def test_snapshot_cannot_promote_a_country_only_exit_on_rollback(self):
        self.connect('One', 'Two')
        session = self.sessions[-1]
        other = next(node for node in session.nodes if node != session.now)
        session.options = replace(session.options, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + other.key,))
        self.assertEqual(self.service.auto._running_nodes(), [session.now])

    def test_choosing_a_main_country_does_not_remove_another_country_rule(self):
        _, one = self.add_server('One', 443, country='US', seen=True, check_ok=True)
        _, two = self.add_server('Two', 444, country='DE', seen=True, check_ok=True)
        self.ok('save_options', site_countries={'a.test': 'DE'}, country='US')
        conn = self.service.connection
        settings = self.service.options(dict(hide_address=True, country_only=True, ladder=True))
        nodes, options = conn._with_country_exits([one], settings, conn.options(settings))
        self.assertEqual(options.country_exits, ('DE>!' + two.key,))
        self.assertEqual([node.key for node in nodes], [one.key, two.key])

    def test_retry_cannot_send_a_country_site_to_arbitrary_guests(self):
        from proxy_workbench.unblock.service.one_site import fit
        self.connect('One', 'Two', site_countries={'a.test': 'DE'})
        with mock.patch.object(fit, '_ask', return_value={'www.a.test': 'site_unreachable'}), \
                mock.patch.object(fit, '_beside', return_value=[]) as attempt:
            row = self.job('sites.retry', site='www.a.test')
        attempt.assert_not_called()
        self.assertEqual(row['code'], 'shield_on')

    def test_a_press_right_after_connected_waits_for_the_end_of_the_start(self):
        # The page says "connected" before the start has written everything down. "Not running" would be wrong there.
        from proxy_workbench.unblock.service.one_site import fit
        recorded, release = self.service.connected, threading.Event()
        self.addCleanup(release.set)

        async def finish(port):
            if port:
                await asyncio.to_thread(release.wait, 10)
            await recorded(port)

        self.enterContext(mock.patch.object(self.service, 'connected', finish))
        self.connect('One', 'Two', site_countries={'a.test': 'DE'})
        connection = self.service.connection
        self.assertTrue(connection.starting)
        acquire = connection._turn.acquire

        async def attempted():
            release.set()
            return await acquire()

        with mock.patch.object(connection._turn, 'acquire', attempted), \
                mock.patch.object(fit, '_ask', return_value={'www.a.test': 'site_unreachable'}):
            self.assertEqual(self.job('sites.retry', site='www.a.test')['code'], 'shield_on')

    def test_check_attributes_a_subdomain_to_its_country_and_ignores_a_closed_route(self):
        from proxy_workbench.unblock.service import sites
        self.connect('One', 'Two', site_countries={'a.test': 'DE', 'b.a.test': 'PL'})
        session = self.sessions[-1]
        other = next(node for node in session.nodes if node != session.now)
        session.country_exits = lambda: {'DE': other.key[:16]}
        answers = {'www.a.test': 'site_refused', 'b.a.test': 'site_refused'}
        with mock.patch.object(sites, 'visits', return_value=answers), \
                mock.patch.object(sites, 'exit_country', return_value=None):
            self.assertEqual(self.job('sites.check', sites=list(answers))['state'], 'done')
        self.assertEqual(self.service.sites.declined(['www.a.test']), {other.key})
        self.assertEqual(self.service.sites.declined(['b.a.test']), set())

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(service_rules, 'told_apart', lambda: True))

    def add_server(self, name, port, *, country=None, seen=False, public=False, check_ok=None):
        text = link(name, port)
        if public:
            from proxy_workbench.unblock.nodes.links import parse_link
            parsed = replace(parse_link(text), source='public')
            self.service.store.save_public([parsed], replace=False)
            ident = parsed.key[:16]
            node = self.service.find(ident)
        else:
            self.ok('add', text=text)
            ident = self.ident(name)
            node = self.service.find(ident)
        if country:
            if seen:
                self.service.private.merge('seen', **{ident: country})
            else:
                self.service.private.merge('promised', **{ident: country})
        if check_ok is not None:
            row = controller.Result(node, 40) if check_ok else controller.Result(node, code='timeout')
            self.service.remember([row])
        return ident, node

    def test_default_empty_validation_and_round_trip(self):
        self.assertEqual(self.ok('state')['options']['site_countries'], {})
        self.assertEqual(self.ok('state')['saved']['rules']['site_countries'], [])
        self.assertIsNone(self.ok('state')['saved']['rules']['site_countries_waits'])

        # Old settings without site_countries read cleanly.
        self.service.private.set(options=dict(mode='all', allow_public=False))
        self.assertEqual(self.service.options()['site_countries'], {})

        for bad in (
            {'localhost': 'DE'},
            {'a.test': 'X'},
            {'a.test': 'DE,DIRECT'},
            {f's{i}.test': 'DE' for i in range(21)},
            {f'{c}.test': c for c in ('DE', 'PL', 'FR', 'IT', 'NL')},
            {'a.test': 'DE', 'A.TEST': 'PL'},
        ):
            with self.subTest(bad=bad):
                self.assertFalse(self.act('save_options', site_countries=bad)['ok'])

        self.ok('save_options', site_countries={'Example.ORG.': 'de', 'sub.test': 'pl'})
        self.assertEqual(self.ok('state')['options']['site_countries'], {'example.org': 'DE', 'sub.test': 'PL'})
        self.ok('save_options', site_countries={})
        self.assertEqual(self.ok('state')['options']['site_countries'], {})
        self.assertEqual(self.ok('state')['saved']['rules']['site_countries'], [])

    def test_persistence_and_moving_export_import(self):
        self.ok('save_options', site_countries={'a.test': 'DE', 'b.test': 'PL'})
        self.service.close()
        restarted = Service(self.data)
        self.addCleanup(restarted.close)
        self.assertEqual(restarted.options()['site_countries'], {'a.test': 'DE', 'b.test': 'PL'})

        part = service_moving._part(restarted, [])
        self.assertEqual(part['private']['options']['site_countries'], {'a.test': 'DE', 'b.test': 'PL'})
        other = Service(self.data / 'imported')
        self.addCleanup(other.close)
        service_moving._take_private(other, part['private'])
        self.assertEqual(other.options()['site_countries'], {'a.test': 'DE', 'b.test': 'PL'})

    def test_verified_selection_and_missing_server_blocks(self):
        de_id, de_node = self.add_server('DE-One', 443, country='DE', seen=True, check_ok=True)
        _, dead_pl = self.add_server('PL-Dead', 444, country='PL', seen=True, check_ok=False)
        self.ok('save_options', site_countries={'a.test': 'DE', 'b.test': 'PL'})

        # When main nodes exclude DE, DE exit gets '!' and PL has no working server (omitted -> REJECT).
        extra, exits = service_rules.resolve_country_exits(self.service, self.service.options(), ())
        self.assertEqual([n.key for n in extra], [de_node.key])
        self.assertEqual(exits, (f'DE>!{de_node.key}',))

        # When DE is already in main nodes, no '!' prefix and no extra node.
        extra, exits = service_rules.resolve_country_exits(self.service, self.service.options(), [de_node])
        self.assertEqual(extra, ())
        self.assertEqual(exits, (f'DE>{de_node.key}',))

        # Public server with title/promised only (no seen) is NEVER used.
        pub_id, pub_node = self.add_server('PL-Pub', 445, country='PL', seen=False, public=True, check_ok=True)
        self.ok('save_options', allow_public=True)
        extra, exits = service_rules.resolve_country_exits(self.service, self.service.options(), [de_node])
        self.assertEqual(exits, (f'DE>{de_node.key}',))

        # Once verified in `seen` and `allow_public=True`, it is selected.
        self.service.private.merge('seen', **{pub_id: 'PL'})
        extra, exits = service_rules.resolve_country_exits(self.service, self.service.options(), [de_node])
        self.assertEqual(exits, (f'DE>{de_node.key}', f'PL>!{pub_node.key}'))

        # With allow_public=False, the public server is not used.
        self.ok('save_options', allow_public=False)
        extra, exits = service_rules.resolve_country_exits(self.service, self.service.options(), [de_node])
        self.assertEqual(exits, (f'DE>{de_node.key}',))

        # avoid_countries blocks using that country as exit.
        self.ok('save_options', avoid_countries=['DE'])
        extra, exits = service_rules.resolve_country_exits(self.service, self.service.options(), [de_node])
        self.assertEqual(exits, ())
        self.ok('save_options', avoid_countries=[])

        # Connected view shows active for DE and missing for PL.
        self.ok('save_options', system_proxy=False)
        Session.alive = {'DE-One'}
        self.ok('start')
        self.phase('connected')
        rows = {row['site']: row for row in self.ok('state')['saved']['rules']['site_countries']}
        self.assertEqual(rows['a.test']['state'], 'active')
        self.assertEqual(rows['a.test']['server']['id'], de_id)
        self.assertEqual(rows['b.test']['state'], 'missing')
        self.assertIsNone(rows['b.test']['server'])

    def test_stronger_settings_win_over_site_countries(self):
        one_id, one = self.add_server('One', 443, country='DE', seen=True, check_ok=True)
        two_id, two = self.add_server('Two', 444, country='PL', seen=True, check_ok=True)
        self.ok('save_options', site_countries={'a.test': 'DE', 'b.test': 'PL'})

        self.assertIsNone(service_rules.site_countries_waits(self.service, self.service.options()))
        for patch_opts, expected in (
            (dict(hide_address=True), 'hide'),
            (dict(shield='two'), 'shield'),
            (dict(shield='sealed'), 'shield'),
            (dict(shield='tor'), 'tor'),
            (dict(only='tor'), 'tor'),
            (dict(chain=[one_id, two_id]), 'chain'),
            (dict(pairs=[f'{one_id}:{two_id}']), 'chain'),
            (dict(strategy='manual'), 'pinned'),
            (dict(without_server=True), 'without_server'),
        ):
            with self.subTest(patch_opts=patch_opts):
                opts = {**self.service.options(), **patch_opts}
                self.assertEqual(service_rules.site_countries_waits(self.service, opts), expected)
                self.assertEqual(service_rules.resolve_country_exits(self.service, opts, [one, two]), ((), ()))

        # Pinned server via private selected.
        self.service.private.set(selected=one_id)
        self.assertEqual(service_rules.site_countries_waits(self.service, self.service.options()), 'pinned')
        self.service.private.forget('selected')

        # apps_mode='only' with direct_apps waits.
        prog = self.data.resolve() / 'app'
        prog.write_bytes(b'\x7fELF' + bytes(12))
        opts = {**self.service.options(), 'apps_mode': 'only', 'direct_apps': [str(prog)], 'device': True}
        self.assertEqual(service_rules.site_countries_waits(self.service, opts), 'apps')

        # mode='blocked' ignores unlisted sites; mode='except' ignores direct_domains.
        self.ok('save_options', mode='blocked', domains=['a.test'])
        rows = {row['site']: row for row in self.ok('state')['saved']['rules']['site_countries']}
        self.assertEqual(rows['b.test']['state'], 'ignored')
        self.ok('save_options', mode='except', direct_domains=['b.test'])
        rows = {row['site']: row for row in self.ok('state')['saved']['rules']['site_countries']}
        self.assertEqual(rows['b.test']['state'], 'ignored')

    def test_game_filter_only_applies_to_the_main_route_and_site_choices_disable_two_paths(self):
        _, main = self.add_server('One', 443, country='PL', seen=True, check_ok=True)
        ident, other = self.add_server('Two', 444, country='DE', seen=True, check_ok=True)
        self.ok('save_options', site_countries={'site.test': 'DE'}, game_mode=True, weak_link=True, two_paths=True)
        service = self.service
        service.game.record_nat((ident, service.network()), {'suitable': False})
        settings = service.options()
        connection = service.connection
        self.assertNotIn(other, connection.candidates(settings))
        opts = connection.options(settings, nodes=[main])
        self.assertTrue(opts.game_mode and opts.weak_link)
        self.assertFalse(opts.two_paths)
        nodes, opts = connection._with_country_exits([main], settings, opts)
        self.assertEqual(opts.country_exits, ('DE>!' + other.key,))
        groups = {g['name']: g['proxies'] for g in profile.build(nodes, opts, mixed_port=1234)['proxy-groups']}
        self.assertEqual(groups['From-DE'], ['Two'])
        self.assertNotIn('Two', groups['Open'])
        self.assertFalse(service_rules.country_candidates(service, dict(settings, strict_network=True), 'DE'))

    def test_game_country_search_never_probes_a_pinned_domain_on_another_server(self):
        ident, candidate = self.add_server('One', 443, country='DE')
        pin, _ = self.add_server('Two', 444)
        self.ok('site.pin', site='a.test', id=pin)
        self.ok('save_options', game_mode=True, site_countries={'www.a.test': 'DE', 'b.test': 'DE'})
        self.service.game.record_nat((ident, self.service.network()), {'suitable': False})
        with mock.patch.object(controller, 'Cores'), \
                mock.patch.object(controller, 'check', return_value=[controller.Result(candidate, 25)]), \
                mock.patch('proxy_workbench.unblock.service.sites._Scan') as scan:
            self.assertEqual(self.job('site_countries.find', country='DE')['state'], 'done')
            self.assertEqual(list(scan.call_args.args[1]), ['b.test'])

    def test_live_failure_beats_a_saved_public_success(self):
        ident, node = self.add_server('Public', 443, country='DE', seen=True, public=True, check_ok=True)
        settings = self.service.options(dict(allow_public=True, site_countries={'a.test': 'DE'}))
        with mock.patch.object(self.service.connection, 'health', return_value={ident: dict(code='timeout')}):
            self.assertEqual(service_rules.resolve_country_exits(self.service, settings, [node]), ((), ()))

    def test_runtime_extra_stays_separate_and_is_recorded_for_double_protection(self):
        _, one = self.add_server('One', 443)
        ident, two = self.add_server('Public', 444, country='DE', seen=True, public=True, check_ok=True)
        conn = self.service.connection
        self.ok('save_options', allow_public=True, site_countries={'a.test': 'DE'})
        session = runtime.Session(None)
        session._options = session._loaded = profile.Options(
            allow_public=True, site_countries={'a.test': 'DE'}, country_exits=('DE>!' + two.key,))
        session._live = (one, two)
        state = dict(current=one.public(), nodes=[one.public(), two.public()])
        with mock.patch.object(conn, 'session', session), mock.patch.object(self.service.shield, 'carried') as carried:
            with self.subTest('main'):
                self.assertEqual([node.key for node in conn.live_main()], [one.key])
            with self.subTest('second hop'):
                self.service.loop.run(conn._carried(state))
                carried.assert_called_once_with(ident)

    def test_new_site_rule_uses_the_same_settings_for_renewal_and_for_build(self):
        _, one = self.add_server('One', 443)
        _, two = self.add_server('Two', 444, country='DE', seen=True, check_ok=True)
        conn = self.service.connection
        initial = self.service.options()
        self.ok('save_options', site_countries={'a.test': 'DE'})
        nodes, options = conn._with_country_exits([one], initial, conn.options(initial))
        self.assertEqual(options.country_exits, ('DE>!' + two.key,))
        self.assertEqual([node.key for node in nodes], [one.key, two.key])

    def test_follow_keeps_the_running_group_and_strict_filter(self):
        _, one = self.add_server('One', 443, country='DE', seen=True, check_ok=True)
        self.ok('save_options', site_countries={'a.test': 'DE'})
        for changes in (dict(only='public'), dict(strict_network=True), dict(without_server=True)):
            with self.subTest(changes=changes):
                settings = self.service.options(changes)
                wishes = service_rules._wishes(self.service, settings)
                self.assertEqual(service_rules.resolve_country_exits(self.service, wishes, [one]), ((), ()))

    def test_live_add_and_remove_extra_exit_renews_without_leaking(self):
        one_id, one = self.add_server('One', 443, country='US', seen=True, check_ok=True)
        de_id, de = self.add_server('DE-Extra', 444, country='DE', seen=True, check_ok=True)
        Session.alive = {'One', 'DE-Extra'}
        self.ok('save_options', system_proxy=False)
        self.ok('start')
        self.phase('connected')
        starts = self.sessions[-1].log.count('start') + self.sessions[-1].log.count('reload')

        # Simulate adding a site country whose exit is not in live_main.
        with mock.patch.object(self.service.connection, 'live_main', return_value=(one,)):
            with mock.patch.object(self.service.connection, '_session_nodes', return_value=(one,)):
                self.ok('save_options', site_countries={'a.test': 'DE'})
                until(lambda: self.sessions[-1].log.count('start') + self.sessions[-1].log.count('reload') > starts
                      or self.sessions[-1].options.site_countries == {'a.test': 'DE'})

        self.ok('save_options', site_countries={})
        until(lambda: self.sessions[-1].options.site_countries == {})
        self.assertEqual(self.sessions[-1].options.country_exits, ())

    def test_find_for_site_job_and_need_public(self):
        # No personal server and public disabled -> need_public=True.
        reply = self.job('site_countries.find', country='DE')
        self.assertEqual(reply['state'], 'done')
        self.assertTrue(reply['result']['need_public'])
        self.assertEqual(reply['result']['found'], 0)

        # Personal server verified by mock check + _Scan -> records seen and renews.
        de_id, de = self.add_server('DE-Check', 443, country='DE', seen=False, check_ok=None)
        self.ok('save_options', site_countries={'a.test': 'DE'})

        def fake_check(data, nodes, on_result=None, **kw):
            rows = [controller.Result(n, 25) for n in nodes]
            if on_result:
                for row in rows:
                    on_result(row)
            return rows

        class FakeScan:
            def __init__(self, cores, sites, on_result=None, **kw):
                self.on_result = on_result
                self.spoken = {}

            def run(self, nodes):
                from proxy_workbench.unblock.service.sites import Seen
                for n in nodes:
                    self.on_result(Seen(n, sites={'a.test': None}, place='DE', wanted='DE'))

        with (mock.patch('proxy_workbench.unblock.connection.controller.check', side_effect=fake_check),
              mock.patch('proxy_workbench.unblock.connection.controller.Cores') as cores_cls,
              mock.patch('proxy_workbench.unblock.service.sites._Scan', FakeScan)):
            cores_cls.return_value.__enter__.return_value = mock.Mock()
            reply = self.job('site_countries.find', country='DE')
        self.assertEqual(reply['state'], 'done')
        self.assertEqual(reply['result']['found'], 1)
        self.assertFalse(reply['result']['need_public'])
        self.assertEqual(self.service.private.get('seen', {}).get(de_id), 'DE')

        # Stronger wish blocks job.
        self.ok('save_options', shield='two')
        bad = self.job('site_countries.find', country='DE')
        self.assertEqual(bad['code'], 'shield_on')

    def test_find_for_site_obeys_strict_network_and_kill_switch_before_the_first_check(self):
        self.add_server('Raw', 8443, country='DE')
        for settings in (dict(strict_network=True), dict(kill_switch=True)):
            with self.subTest(settings=settings), mock.patch.object(controller, 'Cores') as cores, \
                    mock.patch.object(controller, 'check', return_value=[]) as check:
                self.service.private.set(options=settings)
                self.job('site_countries.find', country='DE')
                check.assert_not_called()
                cores.assert_not_called()

    def test_find_for_site_stops_when_consent_is_withdrawn(self):
        self.add_server('Public', 443, country='DE', public=True)
        self.ok('save_options', allow_public=True)
        self.service.lists.nodes = (fake.node('unused'),)
        stopped = []

        def check(*args, cancelled, **kwargs):
            self.service.private.set(options={'allow_public': False})
            stopped.append(cancelled())
            return []

        with mock.patch.object(self.service.lists, 'left', return_value=(50, 50)), \
                mock.patch.object(controller, 'Cores'), mock.patch.object(controller, 'check', check):
            self.job('site_countries.find', country='DE')
        self.assertEqual(stopped, [True])

    def test_a_pending_public_list_read_stops_with_the_country_job(self):
        for change in (dict(allow_public=False), dict(kill_switch=True), None):
            with self.subTest(change=change):
                self.ok('save_options', allow_public=True, kill_switch=False)
                started = threading.Event()

                async def pending(**kwargs):
                    started.set()
                    await asyncio.Event().wait()

                with mock.patch.object(self.service.lists, 'read', side_effect=pending):
                    ident = self.ok('site_countries.find', country='DE')['job']
                    job = self.service.jobs.get(ident)
                    try:
                        self.assertTrue(started.wait(5))
                        if change is None:
                            self.ok('stop')
                        else:
                            self.ok('save_options', **change)
                        self.assertTrue(job.stopped())
                    finally:
                        self.service.jobs.cancel(ident)
                        self.assertTrue(self.service.jobs.wait(job, 5))

    def test_country_search_uses_weak_link_timeouts_at_both_stages(self):
        _, node = self.add_server('One', 443, country='DE')
        self.ok('save_options', weak_link=True)
        with mock.patch.object(controller, 'Cores'), \
                mock.patch.object(controller, 'check', return_value=[controller.Result(node, 25)]) as check, \
                mock.patch('proxy_workbench.unblock.service.sites._Scan') as scan:
            self.assertEqual(self.job('site_countries.find', country='DE')['state'], 'done')
            self.assertEqual(check.call_args.kwargs.get('timeout'), 12)
            self.assertEqual(scan.call_args.kwargs['timeout'], 12)

    def test_a_site_refusal_is_not_overwritten_by_a_successful_ping(self):
        from proxy_workbench.unblock.service.sites import Seen
        _, node = self.add_server('One', 443, country='DE')
        self.ok('save_options', site_countries={'a.test': 'DE'})

        def check(*args, on_result, **kwargs):
            row = controller.Result(node, 12)
            on_result(row)
            return [row]

        with mock.patch.object(controller, 'Cores'), mock.patch.object(controller, 'check', check), \
                mock.patch('proxy_workbench.unblock.service.sites._Scan') as scan:
            scan.return_value.run.side_effect = lambda nodes: scan.call_args.kwargs['on_result'](
                Seen(node, {'a.test': 'site_refused'}, wanted='DE'))
            self.assertEqual(self.job('site_countries.find', country='DE')['result']['found'], 0)
        self.assertEqual(service_rules.resolve_country_exits(self.service, self.service.options(), [node]), ((), ()))


class RuntimeSiteCountryTests(fake.SessionCase):
    def test_wake_rechecks_a_pinned_exit_before_the_site_can_use_it(self):
        main, pin = fake.node('one'), fake.node('two')
        self.health(one=1, two=2)
        ident = pin.key[:16]
        options = profile.Options(test_url=fake.URL, site_pins={'ai.test': ident},
                                  pin_exits=(f'{ident}>!{pin.key}',))
        allowed = {main.key, pin.key}
        def forget_proof(row):
            if row['event'] == 'woke':
                allowed.discard(pin.key)

        session = self.session(profile=profile, on_event=forget_proof)
        session.rule = mock.Mock()
        session.rule.options.return_value = {'shield': 'one'}
        session.rule.past.return_value = session.rule.back.return_value = False
        session.rule.server.side_effect = lambda node, *args: node.key in allowed
        session.start([main, pin], options)
        group = 'Pin-' + ident
        self.assertIn(group, session._groups)
        session.notify('wake')
        self.wait(lambda: 'woke' in self.names(session) and group not in session._groups)
        with session._op:
            self.assertNotIn(group, session._groups)
            self.assertNotIn('two', session._groups['Open'].members)
            self.assertEqual(session.loaded.site_pins, options.site_pins)
            self.assertFalse(session.loaded.pin_exits)
            self.assertEqual(self.current(session), 'one')
            allowed.add(pin.key)
        session.look()
        self.wait(lambda: group in session._groups)

    def test_game_wake_keeps_site_selectors_closed_until_each_answers(self):
        one, two, three = (fake.node(name) for name in ('one', 'two', 'three'))
        self.health(one=1, two=2, three=3)
        ident = three.key[:16]
        opts = profile.Options(test_url=fake.URL, game_mode=True, site_countries={'a.test': 'DE'},
                               country_exits=('DE>!' + two.key,), site_pins={'b.test': ident},
                               pin_exits=(f'{ident}>!{three.key}',))
        session = self.session(profile=profile, timing=runtime.Timing(tick=90))
        session.start([one, two, three], opts)
        control = session._core.controller
        pin = 'Pin-' + ident
        self.wait(lambda: control.current('From-DE') == 'two' and control.current(pin) == 'three')
        with session._op:
            self.health(one=1, three=3)
            session._signal = 'wake'
            session._step(True)
            self.assertEqual(control.current('Open'), 'one')
            self.assertEqual([control.groups()[name].now for name in ('From-DE', pin)], ['REJECT', 'REJECT'])
        self.wait(lambda: session.pin_exits() == {ident})
        self.assertEqual(control.groups()['From-DE'].now, 'REJECT')
        self.assertEqual(control.current(pin), 'three')
        self.assertEqual(session.country_exits(), {})

    def test_chain_pauses_both_site_choices_and_does_not_inherit_their_servers(self):
        one, two, extra = (fake.node(name) for name in ('one', 'two', 'extra'))
        ident = extra.key[:16]
        opts = profile.Options(chain=(one.key, two.key), site_countries={'a.test': 'DE'},
                               country_exits=('DE>!' + extra.key,), site_pins={'b.test': ident},
                               pin_exits=(f'{ident}>!{extra.key}',))
        doc = profile.build([one, two, extra], opts, mixed_port=1234)
        bare = profile.Options(chain=opts.chain)
        self.assertEqual(profile.encode(doc), profile.encode(profile.build([one, two], bare, mixed_port=1234)))

    def test_network_change_closes_country_selector_before_the_new_measurements(self):
        one, two = fake.node('one'), fake.node('two')
        self.health(one=1, two=2)
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + two.key,))
        session = self.session(profile=profile, timing=runtime.Timing(tick=90))
        session.start([one, two], options)
        control = session._core.controller
        self.wait(lambda: control.current('From-DE') == 'two')
        opening = []

        def before_check(core):
            opening.append(control.groups()['From-DE'].now)
            return True

        with mock.patch.object(session, '_answers', before_check):
            session._signal = 'network'
            session._step(True)
        self.assertEqual(opening, ['REJECT'])
        self.assertEqual(control.current('From-DE'), 'two')

    def test_auxiliary_exit_at_the_end_does_not_hide_the_rest_of_a_large_tunnel_pool(self):
        session = self.session(profile=profile)
        main = tuple(fake.node(f'n{i}') for i in range(7))
        extra = fake.node('extra')
        session._pool = (*main, extra)
        session._options = profile.Options(site_countries={'a.test': 'DE'}, country_exits=('DE>!' + extra.key,))
        session._live = (*main[2:4], extra)
        with mock.patch.object(runtime, 'LIVE_MAX', 3), mock.patch.object(session, '_captured', return_value=True), \
                mock.patch.object(session, '_apply') as apply:
            session._refill()
        self.assertEqual(apply.call_args.args[1], (*main[4:6], extra))
        self.assertTrue(session._sweep_now)

    def test_loss_of_main_cannot_return_country_sites_to_the_system_route(self):
        one = fake.node('one')
        self.health(one=1)
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'})
        session = self.session(profile=profile, kill_switch=False)
        session.start([one], options)
        self.health()
        self.assertEqual(session.reload([one], options)['state'], 'no_node')
        self.assertTrue(session.serving())
        session.change(site_countries={})
        self.assertFalse(session.serving())

    def test_new_missing_country_closes_an_already_open_page(self):
        one = fake.node('one')
        self.health(one=1)
        session = self.session(profile=profile)
        session.start([one], profile.Options(test_url=fake.URL))
        self.hold(session.port)
        control = session._core.controller
        self.wait(control.connections)
        session.change(site_countries={'unrelated.example': 'PL'})
        self.assertTrue(control.connections())
        session.change(site_countries={'visited.example': 'PL'})
        self.assertEqual(control.connections(), [])

    def test_country_connection_cannot_survive_replacement_with_the_same_label(self):
        one, two = fake.node('one'), fake.node('two')
        other = replace(fake.node('other'), name='two')
        self.health(one=1, two=2, other=3)
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + two.key,))
        session = self.session(profile=profile)
        session.start([one, two], options)
        control = session._core.controller
        with mock.patch.object(control, 'close_connections', wraps=control.close_connections) as close:
            session.reload([one, other], replace(options, country_exits=('DE>!' + other.key,)))
            close.assert_any_call('From-DE')

    def test_country_selector_closes_when_kill_switch_loses_main(self):
        one, two = fake.node('one'), fake.node('two')
        self.health(one=1, two=2)
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + two.key,))
        session = self.session(profile=profile, kill_switch=True)
        session.start([one, two], options)
        control = session._core.controller
        self.wait(lambda: control.current('From-DE') == 'two')
        self.health(two=2)
        self.assertEqual(session.reload([one, two], options)['state'], 'no_node')
        self.assertEqual(control.groups()['From-DE'].now, 'REJECT')
        self.assertEqual(session.country_exits(), {})
        self.health(one=1, two=2)
        session.reload([one, two], options)
        self.wait(lambda: control.current('From-DE') == 'two')

    def test_country_probe_closes_the_failed_route_and_its_connections(self):
        one, two = fake.node('one'), fake.node('two')
        self.health(one=1, two=2)
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + two.key,))
        session = self.session(profile=profile, timing=runtime.Timing(tick=.05, probe=90))
        session.start([one, two], options)
        control = session._core.controller
        self.wait(lambda: all(row['code'] is None for row in session.state()['nodes']))
        self.health(one=1)
        with mock.patch.object(control, 'close_connections', wraps=control.close_connections) as close:
            session._country_probe_at = 0
            session._probe_country_exits(session._core)
            self.wait(lambda: not session.country_exits())
            self.assertEqual(control.groups()['From-DE'].now, 'REJECT')
            close.assert_any_call('From-DE')
        self.assertEqual(fake.request(session.port), 'one')

    def test_stronger_rule_does_not_promote_an_extra_to_the_main_group(self):
        one, two = fake.node('one'), fake.node('two')
        self.health(one=1, two=2)
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + two.key,))
        session = self.session(profile=profile)
        session.start([one, two], options)
        session.rule = mock.Mock()
        session.rule.past.return_value = False
        session.rule.server.return_value = True
        session.look()
        self.wait(lambda: not session._loaded.site_countries)
        groups = session._core.controller.groups()
        for name in ('Open', 'Auto'):
            self.assertNotIn('two', groups[name].members)

    def test_strict_clears_site_countries(self):
        one, two = fake.node('one'), fake.node('two')
        self.health(one=1, two=2)
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + two.key,))
        session = self.session(profile=profile)
        session.start([one, two], options)
        self.assertEqual(session.country_exits(), {'DE': two.key[:16]})

        session.rule = mock.Mock()
        session.rule.past.return_value = False
        session.rule.back.return_value = True
        session.rule.server.return_value = True
        session.look()
        self.wait(lambda: not session._loaded.site_countries and 'From-DE' not in session._groups)
        self.assertEqual(session._loaded.site_countries, {})
        self.assertEqual(session.country_exits(), {})
        self.assertEqual(session._loaded.country_exits, ())
        self.assertNotIn('two', session._groups['Open'].members)
        self.assertNotIn('two', session._groups['Auto'].members)

    def test_pick_preserves_country_exits_in_long_pool(self):
        nodes = [fake.node(f'n{i}') for i in range(runtime.LIVE_MAX + 5)]
        exit_node = nodes[-1]
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + exit_node.key,))
        session = self.session(profile=profile, port=12345)
        with mock.patch.object(runtime, 'check', return_value=[controller.Result(nodes[0], 1)]):
            picked = session._pick(tuple(nodes), options)
        self.assertIn(exit_node, picked)

    def test_turn_closes_changed_from_group(self):
        one, two = fake.node('one'), fake.node('two')
        self.health(one=1, two=2)
        ident = two.key[:16]
        options = profile.Options(test_url=fake.URL, site_countries={'a.test': 'DE'},
                                  country_exits=('DE>!' + two.key,), site_pins={'ai.test': ident},
                                  pin_exits=(f'{ident}>!{two.key}',))
        session = self.session(profile=profile)
        session.start([one, two], options)
        closed = []
        orig_close = session._core.controller.close_connections
        def spy_close(group, **kw):
            closed.append(group)
            return orig_close(group, **kw)
        with mock.patch.object(session._core.controller, 'close_connections', side_effect=spy_close):
            session.reload([one], profile.Options(test_url=fake.URL))
        self.assertIn('From-DE', closed)
        self.assertIn('Pin-' + ident, closed)

    def test_removing_a_live_pin_does_not_promote_its_site_only_server(self):
        main, pin = fake.node('one'), fake.node('two')
        self.health(one=2, two=1)
        ident = pin.key[:16]
        opts = profile.Options(test_url=fake.URL, site_pins={'ai.test': ident}, pin_exits=(f'{ident}>!{pin.key}',))
        session = self.session(profile=profile)
        session.start([main, pin], opts)
        self.assertEqual(session.live_main(), (main,))
        session.change(site_pins={}, pin_exits=())
        self.assertEqual(session.live(), (main,))
        self.assertNotIn('two', session._groups['Auto'].members)
        self.assertNotIn('two', session._groups['Open'].members)


class UiAndDocsTests(unittest.TestCase):
    def test_built_ui_contains_site_country_controls(self):
        html = (ROOT / 'proxy_workbench' / 'ui' / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'proxy_workbench' / 'ui' / 'unblock.js').read_text(encoding='utf-8')
        for ident in ('ob-site-countries', 'ob-site-countries-list', 'ob-site-country-host',
                      'ob-site-country-code', 'ob-site-country-add', 'ob-site-countries-wait'):
            self.assertIn(f'id="{ident}"', html)
        for token in ('renderSiteCountries', 'addSiteCountry', 'removeSiteCountry', 'site_countries.find'):
            self.assertIn(token, js)

    def test_i18n_keys_parity_and_no_em_dash(self):
        pat = re.compile(r"'(workspace\.unblock\.siteCountry\.[^']+)':\s*\"([^\"]*)\"")
        en = dict(pat.findall((ROOT / 'frontend' / 'app' / 'en.mjs').read_text(encoding='utf-8')))
        ru = dict(pat.findall((ROOT / 'frontend' / 'app' / 'ru.mjs').read_text(encoding='utf-8')))
        self.assertGreaterEqual(len(en), 25)
        self.assertEqual(set(en), set(ru))
        for code, table in (('en', en), ('ru', ru)):
            for key, text in table.items():
                self.assertNotIn('—', text, f'{code}:{key}')

    def test_docs_front_matter_and_closing_lines(self):
        en = (ROOT / 'docs' / 'vpn' / 'site-country.md').read_text(encoding='utf-8')
        ru = (ROOT / 'docs' / 'vpn' / 'site-country.ru.md').read_text(encoding='utf-8')
        self.assertIn('entrance: open', en)
        self.assertIn('entrance: open', ru)
        order_en = re.search(r'^order:\s*(.+)$', en, re.M).group(1).strip()
        order_ru = re.search(r'^order:\s*(.+)$', ru, re.M).group(1).strip()
        self.assertEqual(order_en, order_ru)
        self.assertNotIn('—', en)
        self.assertNotIn('—', ru)
        self.assertTrue(en.strip().endswith('GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'))
        self.assertTrue(ru.strip().endswith('GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'))
