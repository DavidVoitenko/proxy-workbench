"""Service, runtime, UI, and documentation tests for per-site country rules (idea-162)."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import re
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
        self.wait(lambda: not session.country_exits() and 'From-DE' not in session._groups)
        self.assertEqual(session._loaded.site_countries, {})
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
