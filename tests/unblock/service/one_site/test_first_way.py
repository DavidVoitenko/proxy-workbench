"""The first opening of a site compares the direct way with the VPN: what may be asked, where a page goes, what is kept."""
from __future__ import annotations

import asyncio
import base64
from dataclasses import replace
import json
import socket
import threading
import time
from unittest import TestCase, mock

from proxy_workbench.unblock.connection.controller import Controller
from proxy_workbench.unblock.diagnosis.diagnose_net import HTTP, Visit
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.one_site import first_way
from proxy_workbench.unblock.service import sites
from tests.unblock.connection import test_unblock_runtime as fake
from tests.unblock.nodes import test_unblock_profile as model
from tests.unblock.service.test_unblock_service import Case, link, until


LOGIN = 'first-0123456789'
OPEN = Visit('ok', 'ok', HTTP(200, 50000))
SILENT, REFUSED = Visit('timeout'), Visit('ok', 'ok', HTTP(403, 900))


def send(config, *args, **more):
    """The model of the core, without the rules for our own login: no program knows it."""
    return model.send({**config, 'rules': [rule for rule in config['rules'] if not rule.startswith('IN-USER,')]}, *args, **more)


class Document(TestCase):
    def test_only_the_compared_name_and_only_its_pages_go_directly(self):
        config = model.make([model.reality()], profile.Options(first_login=LOGIN, first_direct=('shop.example',)))
        self.assertEqual(send(config, 'shop.example'), 'DIRECT')
        for host, port in (('www.shop.example', 443), ('other.example', 443), ('shop.example', 80), ('shop.example', 8443),
                           ('203.0.113.9', 443)):
            self.assertEqual(send(config, host, port), 'Open', (host, port))
        # A browser has to leave HTTP/3 for the way that was compared, and no other datagram goes past the server.
        self.assertEqual(send(config, 'shop.example', network='udp'), 'REJECT')
        self.assertEqual(send(config, 'shop.example', 3478, 'udp'), 'Open')

    def test_the_lists_of_the_person_have_the_last_word(self):
        one = model.reality()
        config = model.make([one], profile.Options(
            mode='except', domains=('shop.example',), direct_domains=('bank.example',),
            first_direct=('shop.example', 'news.example')))
        self.assertEqual([send(config, host) for host in ('shop.example', 'bank.example', 'news.example', 'x.example')],
                         ['Open', 'DIRECT', 'DIRECT', 'Open'])
        pinned = model.make([one], profile.Options(site_pins={'shop.example': one.key[:16]},
                                                   pin_exits=(f'{one.key[:16]}>{one.key}',), first_direct=('shop.example',)))
        first = [next(place for place, rule in enumerate(pinned['rules']) if part in rule)
                 for part in ('DOMAIN-SUFFIX,shop.example,Pin-', 'first-sites')]
        self.assertLess(*first)

    def test_where_only_listed_sites_use_the_server(self):
        config = model.make([model.reality()], profile.Options(
            mode='blocked', domains=('listed.example',), direct_domains=('own.example',), first_vpn=('shop.example', 'own.example')))
        self.assertEqual([send(config, host) for host in ('listed.example', 'shop.example', 'own.example', 'x.example')],
                         ['Open', 'Open', 'DIRECT', 'DIRECT'])
        self.assertEqual(send(config, 'shop.example', network='udp'), 'REJECT')
        # The other list means nothing in this mode, so a mistake cannot open a listed site directly.
        config = model.make([model.reality()], profile.Options(mode='blocked', domains=('a.example',), first_direct=('a.example',)))
        self.assertEqual(send(config, 'a.example'), 'Open')

    def test_our_own_questions_have_a_way_each_and_a_password_of_their_own(self):
        rules = model.make([model.reality()], profile.Options(first_login=LOGIN), password='p')
        self.assertEqual(rules['rules'][:3], [f'IN-USER,{LOGIN}-direct,DIRECT', f'IN-USER,{LOGIN}-vpn,Open', f'IN-USER,{LOGIN}-vpn,REJECT'])
        self.assertEqual(rules['authentication'], ['workbench:p', f'{LOGIN}-direct:{LOGIN}-direct', f'{LOGIN}-vpn:{LOGIN}-vpn'])

    def test_without_it_the_document_is_the_same_and_wrong_values_are_refused(self):
        self.assertFalse([rule for rule in model.make([model.reality()])['rules'] if 'first' in rule or 'IN-USER' in rule])
        self.assertFalse(model.make([model.reality()])['sniffer']['enable'])
        self.assertTrue(model.make([model.reality()], profile.Options(first_login=LOGIN))['sniffer']['enable'])
        self.assertTrue(model.make([model.reality()], profile.Options(first_direct=('shop.example',)))['sniffer']['enable'])
        two = [f's{number}.example' for number in range(201)]
        for wrong in (dict(first_login='short'), dict(first_login='a,DIRECT-and-more'), dict(first_direct=('A.example',)),
                      dict(first_direct=('192.0.2.1',)), dict(first_vpn=('a.example),DIRECT',)), dict(first_direct=('local',)),
                      dict(first_direct=two), dict(first_direct=('a.example', 'a.example')),
                      dict(first_login=LOGIN, chain=('a', 'b')), dict(first_login=LOGIN, lan=True),
                      dict(first_direct=('a.example',), tun=True, gateway=True)):
            with self.subTest(wrong=wrong), self.assertRaises(UnblockError):
                profile.Options(**wrong)


def page(ident, host, chain, rule='Match', **about):
    return dict(id=f'00000000-0000-4000-8000-{ident:012d}', chains=chain, rule=rule,
                metadata={'host': host, 'network': 'tcp', 'destinationPort': '443', 'type': 'HTTP', **about})


class Core(fake.SessionCase):
    def test_a_name_that_is_taken_back_leaves_the_direct_way_at_once(self):
        self.health(one=1)
        session = self.session(profile=profile)
        session.start([fake.node('one')], profile.Options(test_url=fake.URL, first_login=LOGIN, first_direct=('shop.example', 'b.example')))
        rows = [page(1, 'shop.example', ['DIRECT']), page(2, 'b.example', ['DIRECT']), page(3, 'www.shop.example', ['DIRECT'])]
        (self.folder / 'next.json').write_text(json.dumps({'one.test': 1, 'visits.test': rows}), encoding='utf-8')
        self.wait(lambda: self.replaced(self.folder / 'next.json', self.folder / 'health.json'))
        self.assertEqual(session.open_pages(), {'shop.example': True, 'b.example': True, 'www.shop.example': True})
        session.change(first_direct=('b.example',))
        self.assertEqual(session.loaded.first_direct, ('b.example',))
        self.assertEqual(session.open_pages(), {'b.example': True, 'www.shop.example': True})

    def test_a_name_that_is_taken_back_from_first_vpn_closes_its_open_pages(self):
        self.health(one=1)
        session = self.session(profile=profile)
        session.start([fake.node('one')], profile.Options(
            test_url=fake.URL, mode='blocked', domains=('listed.example',), first_login=LOGIN,
            first_vpn=('shop.example', 'b.example')))
        rows = [page(1, 'shop.example', ['one', 'Open']), page(2, 'b.example', ['one', 'Open'])]
        (self.folder / 'next.json').write_text(json.dumps({'one.test': 1, 'visits.test': rows}), encoding='utf-8')
        self.wait(lambda: self.replaced(self.folder / 'next.json', self.folder / 'health.json'))
        session.change(first_vpn=('b.example',))
        self.assertEqual(session.loaded.first_vpn, ('b.example',))
        self.assertEqual(session.open_pages(), {'b.example': True})

    def test_a_change_is_not_taken_back_by_the_supervisor_that_looks_meanwhile(self):
        """It compares the options of the session with those of the core. In the middle of a change the two differ."""
        self.health(one=1)
        session = self.session(profile=profile)
        session.start([fake.node('one')], profile.Options(test_url=fake.URL, first_login=LOGIN, first_direct=('shop.example',)))
        confirm, looked = session._confirm, []

        def slow(core, options):
            if not looked:                      # The core has the new document, and the session still has the old options.
                looked.append(threading.Thread(target=session._obey, args=(core,), daemon=True))
                looked[0].start()
                time.sleep(.3)
            return confirm(core, options)
        with mock.patch.object(session, '_confirm', slow):
            session.change(first_direct=())
            looked[0].join(20)
            self.assertFalse(looked[0].is_alive())
        self.assertEqual((session.loaded.first_direct, session.options.first_direct), ((), ()))

    def test_a_look_at_other_servers_may_take_longer_than_a_tick(self):
        """"Another server for this site" asks candidates for some seconds. The supervisor must not end that as a strange change."""
        self.health(one=1, two=2)
        session = self.session(profile=profile)
        session.rule = mock.Mock(**{'past.return_value': True, 'back.return_value': True, 'server.return_value': True})
        one, two = fake.node('one'), fake.node('two')
        session.start([one], profile.Options(test_url=fake.URL))
        self.wait(lambda: session.state()['state'] == 'on')

        def ask(rows):
            time.sleep(session.timing.tick * 10 + .2)
            return [way[0].name for way, *_ in rows]
        self.assertEqual(session.beside([(two,)], ask), ['two'])
        self.assertEqual(session.loaded.guests, ())

    def test_a_promise_to_hide_the_address_takes_all_of_it_out_of_the_core(self):
        self.health(one=1)
        session, rule = self.session(profile=profile), mock.Mock(**{
            'past.return_value': True, 'back.return_value': True, 'server.return_value': True})
        session.rule = rule
        session.start([fake.node('one')], profile.Options(test_url=fake.URL, first_login=LOGIN, first_direct=('shop.example',)))
        self.assertEqual(session.loaded.first_direct, ('shop.example',))
        rule.past.return_value = False
        session.look()
        self.wait(lambda: not session.loaded.first_direct and not session.loaded.first_login)

    def test_only_pages_of_programs_that_no_rule_names_are_new(self):
        rows = [page(1, 'Shop.Example.', ['one', 'Open']), page(2, 'inner.example', ['one'], type='Inner'),
                page(3, 'ours.example', ['one', 'Open'], inboundUser=LOGIN + '-vpn'), page(4, 'call.example', ['one'], network='udp'),
                page(5, 'plain.example', ['one', 'Open'], destinationPort='80'), page(6, 'bank.example', ['DIRECT'], 'RuleSet'),
                page(7, '', ['one', 'Open']), page(8, 'mixed.example', ['one', 'Open']), page(9, 'mixed.example', ['DIRECT'], 'AND'),
                page(10, '', ['one', 'Open'], sniffHost='Sniffed.Example.')]
        with mock.patch.object(Controller, '_object', return_value={'connections': rows}):
            self.assertEqual(Controller(1, 's').pages(),
                             {'shop.example': True, 'bank.example': False, 'mixed.example': False, 'sniffed.example': True})


class Better(TestCase):
    def test_the_usual_way_stays_unless_the_other_one_is_clearly_better(self):
        for usual, direct, vpn, way in (
                ('vpn', (None, 100), (None, 600), 'direct'), ('vpn', (None, 500), (None, 600), 'vpn'),
                ('vpn', (None, 20), (None, 100), 'vpn'), ('vpn', (None, 5000), ('site_captcha', 90), 'direct'),
                ('vpn', ('site_unreachable', 10), (None, 900), 'vpn'), ('vpn', ('site_refused', 9), ('site_refused', 900), 'vpn'),
                ('direct', ('throttled', 9000), (None, 700), 'vpn'), ('direct', (None, 100), (None, 90), 'direct'),
                ('direct', (None, 2000), (None, 400), 'vpn'), ('direct', ('site_error', 5), ('site_error', 5), 'direct')):
            with self.subTest(usual=usual, direct=direct, vpn=vpn):
                self.assertEqual(first_way.better(usual, direct, vpn), way)

    def test_the_names_of_one_site_belong_together(self):
        self.assertEqual([first_way.family(name) for name in ('example.org', 'a.b.example.org', 'www.shop.co.uk', 'a.example.de')],
                         ['example.org', 'example.org', 'shop.co.uk', 'example.de'])

    def test_names_of_different_owners_are_kept_apart(self):
        for together in (('vk.ru', 'www.vk.ru', 'm.vk.ru'), ('olx.ua', 'www.olx.ua'), ('alice.github.io', 'sub.alice.github.io'),
                         ('a.pages.dev', 'sub.a.pages.dev'), ('shop.com.ua', 'www.shop.com.ua'), ('web.t.me', 't.me')):
            with self.subTest(together=together):
                self.assertEqual(len({first_way.family(name) for name in together}), 1)
        for apart in (('alice.github.io', 'bob.github.io'), ('a.pages.dev', 'b.pages.dev'), ('a.co.uk', 'b.co.uk'),
                      ('one.s3.eu-west-1.amazonaws.com', 'two.s3.eu-west-1.amazonaws.com'), ('a.kh.ua', 'b.kh.ua'),
                      ('a.fra1.digitaloceanspaces.com', 'b.fra1.digitaloceanspaces.com'), ('a.com.br', 'b.com.br'),
                      ('one.storage.googleapis.com', 'two.storage.googleapis.com'), ('a.up.railway.app', 'b.up.railway.app')):
            with self.subTest(apart=apart):
                self.assertEqual(len({first_way.family(name) for name in apart}), len(apart))

    def test_a_name_loses_only_when_the_usual_way_serves_it_better(self):
        for usual, direct, vpn, loses in (
                ('vpn', None, None, False), ('vpn', 'site_refused', None, True), ('vpn', 'site_refused', 'site_refused', False),
                ('vpn', 'site_unreachable', 'site_refused', True), ('vpn', 'site_unreachable', 'site_unreachable', False),
                ('vpn', None, 'site_refused', False), ('direct', None, 'site_captcha', True), ('direct', 'block_page', None, False)):
            with self.subTest(usual=usual, direct=direct, vpn=vpn):
                self.assertEqual(first_way.worse(usual, (direct, 1), (vpn, 1)), loses)


class Service(Case):
    def setUp(self):
        super().setUp()
        self.service.network = lambda: self.place
        self.place, self.pages, self.asked, self.answers, self.pause = 'home', {}, [], {}, {}
        for name, value in dict(LOOK=.02, APPLY=0.0).items():
            self.enterContext(mock.patch.object(first_way, name, value))
        test = self

        class Asked:
            def __init__(self, port, login=None):
                self.way = login and login[0].rpartition('-')[2]

            async def visit(self, *args, **options):
                test.asked.append((args[2], self.way))
                test.last = args, options
                await asyncio.sleep(test.pause.get((args[2], self.way), 0))
                return test.answers.get((args[2], self.way), OPEN)
        self.service.sites.network = Asked

    def switch_on(self, *names, **options):
        self.connect(*names, **options)
        session = self.sessions[-1]
        session.open_pages = lambda: dict(self.pages)
        self.ok('save_options', first_way=True)
        until(lambda: session.options.first_login)
        return session

    def way(self, site):
        return next((row for row in self.ok('state')['first_way']['items'] if row['site'] == site), None)

    def slow(self, *names, way='vpn', seconds=.5):
        self.pause.update({(name, way): seconds for name in names})

    def test_nothing_happens_until_the_person_switches_it_on(self):
        self.connect()
        session, self.pages = self.sessions[-1], {'shop.example': True}
        session.open_pages = mock.Mock(side_effect=AssertionError('nobody has allowed a look'))
        time.sleep(.2)
        shown = self.ok('state')['first_way']
        self.assertEqual((shown['enabled'], shown['blocked'], shown['items'], self.asked), (False, False, [], []))
        self.assertEqual((session.options.first_login, session.options.first_direct), ('', ()))
        self.assertIs(self.ok('state')['options']['first_way'], False)

    def test_the_first_opening_is_compared_and_the_better_way_is_kept_and_shown(self):
        session = self.switch_on()
        self.slow('shop.example')
        self.pages = {'shop.example': True, 'news.example': True}
        until(lambda: session.options.first_direct == ('shop.example',))
        until(lambda: self.way('news.example'))
        time.sleep(.1)
        self.assertEqual(sorted(self.asked), [(name, way) for name in ('news.example', 'shop.example') for way in ('direct', 'vpn')])
        row = self.way('shop.example')
        self.assertEqual((row['way'], row['direct']['ok'], row['vpn']['ok']), ('direct', True, True))
        self.assertGreater(row['vpn']['ms'], row['direct']['ms'])
        self.assertEqual(self.way('news.example')['way'], 'vpn', 'a trifle does not move a site')
        self.assertLessEqual(row['left'], first_way.LASTS)
        self.assertNotIn('shop.example', (self.data / 'unblock' / 'service.json').read_text('utf-8'))
        # The questions are plain small visits, and a redirect is never followed to a site that nobody has checked.
        self.assertEqual((self.last[0][1], self.last[1].get('ask')), (443, None))

    def test_a_redirect_is_an_answer_and_its_target_is_not_asked(self):
        self.switch_on()
        self.answers['short.example', 'direct'] = Visit('ok', 'ok', HTTP(302, 300, target=('www.youtube.com', 443)))
        self.pages = {'short.example': True}
        until(lambda: self.way('short.example'))
        self.assertEqual({name for name, _ in self.asked}, {'short.example'})

    def test_sites_that_must_stay_in_the_vpn_are_never_asked_directly(self):
        self.ok('add', text=link('Zed', 460))
        self.service.private.set(first_way_keep=['mine.example'])
        self.service.private.set(site_pins={'pinned.example': self.ident('Zed')})
        session = self.switch_on('One', 'Two', domains=['listed.example'], site_countries={'land.example': 'DE'})
        self.ok('save_options', must_open=['needed.example'])
        stays = ('www.youtube.com', 'cdn.discordapp.com', 'chatgpt.com', 'api.openai.com', 'www.needed.example', 'needed.example',
                 'a.listed.example', 'land.example', 'pinned.example', 'www.mine.example', 'github.com', 'www.cloudflare.com',
                 'api.ipify.org', 'printer.local', 'nas', '192.0.2.7', 'www.gstatic.com')
        self.slow(*stays)
        self.pages = {**dict.fromkeys(stays, True), 'ruled.example': False, 'shop.example': True}
        until(lambda: self.way('shop.example'))
        time.sleep(.2)
        self.assertEqual({name for name, _ in self.asked}, {'shop.example'})
        self.assertEqual(session.options.first_direct, ())

    def test_often_blocked_sites_need_a_second_yes_and_ai_services_stay_even_then(self):
        session = self.switch_on()
        self.slow('www.instagram.com', 'chatgpt.com', 'shop.example')
        self.pages = {'www.instagram.com': True, 'chatgpt.com': True, 'shop.example': True}
        until(lambda: session.options.first_direct == ('shop.example',))
        self.assertNotIn(('www.instagram.com', 'direct'), self.asked)
        self.ok('save_options', first_way_blocked=True)
        until(lambda: session.options.first_direct == ('shop.example', 'www.instagram.com'))
        self.assertNotIn(('chatgpt.com', 'direct'), self.asked)
        self.ok('save_options', first_way_blocked=False)        # The yes is taken back, and the way with it.
        until(lambda: session.options.first_direct == ('shop.example',))

    def test_after_one_block_the_names_beside_it_are_not_shown_to_the_provider(self):
        self.switch_on()
        self.answers['a.closed.example', 'direct'] = SILENT
        self.pages = {f'{name}.closed.example': True for name in 'abc'}
        until(lambda: self.way('a.closed.example'))
        time.sleep(.2)
        self.assertEqual(self.asked, [('a.closed.example', 'direct'), ('a.closed.example', 'vpn')])
        row = self.way('a.closed.example')
        self.assertEqual((row['way'], row['direct']['code']), ('vpn', 'site_unreachable'))

    def test_a_site_that_refuses_the_server_opens_directly(self):
        session = self.switch_on()
        self.answers['bank.example', 'vpn'] = REFUSED
        self.pages = {'bank.example': True}
        until(lambda: session.options.first_direct == ('bank.example',))
        self.assertEqual(self.way('bank.example')['vpn']['code'], 'site_refused')

    def test_a_server_that_is_silent_altogether_moves_no_site(self):
        session = self.switch_on()
        self.answers['shop.example', 'vpn'] = SILENT
        with mock.patch.object(self.service.sites, '_silent', return_value=True) as silent:
            self.pages = {'shop.example': True}
            until(lambda: silent.await_count)
            time.sleep(.1)
            self.assertEqual((session.options.first_direct, self.way('shop.example')), ((), None))

    def test_a_stronger_wish_ends_it_at_once_and_says_why(self):
        for wish, why in ((dict(hide_address=True), 'protected'), (dict(kill_switch=True), 'protected')):
            with self.subTest(wish=wish):
                session = self.switch_on()
                self.slow('shop.example')
                self.pages = {'shop.example': True}
                until(lambda: session.options.first_direct == ('shop.example',))
                self.ok('save_options', **wish)
                until(lambda: not session.options.first_direct and not session.options.first_login)
                self.assertEqual(self.ok('state')['first_way']['paused'], why)
                self.pages, before = {'later.example': True}, len(self.asked)
                time.sleep(.15)
                self.assertEqual(len(self.asked), before)
                self.ok('stop')
                self.phase('stopped')
                self.ok('save_options', **{name: False for name in wish})
        ask = self.service.first_way.paused
        for settings, mode, why in (
                (dict(country='DE'), 'all', 'country'), (dict(country='DE'), 'blocked', None), (dict(shield='two'), 'all', 'protected'),
                (dict(kill_switch=True), 'all', 'protected'), (dict(proving='proof-0123456789'), 'all', 'protected'),
                (dict(chain=['a', 'b']), 'all', 'protected'), (dict(pairs=['a:b']), 'all', 'protected'), (dict(only='tor'), 'all', 'protected'),
                (dict(without_server=True), 'blocked', 'without_server'), (dict(use_desync=True), 'blocked', 'without_server'),
                (dict(use_desync=True), 'all', None), (dict(listen=dict(port=1)), 'all', 'others'),
                (dict(apps_mode='only'), 'all', 'programs'), (dict(weak_link=True), 'all', 'weak'), ({}, 'all', None)):
            with self.subTest(settings=settings, mode=mode):
                self.assertEqual(ask(settings, mode), why)
        # Proving must pause first_way so Options() does not reject the combination.
        self.ok('save_options', first_way=True)
        self.assertEqual(self.service.first_way.options(dict(proving='proof-0123456789'), 'all'), {})
        self.assertEqual(self.service.connection.options({**self.service.options(), 'proving': 'proof-0123456789'}).first_login, '')
        # Active Tor tool pauses first_way as protected.
        session = self.switch_on()
        tor_node = mock.Mock(key=session.state()['current']['id'] + '0' * 48)
        with mock.patch.dict(self.service.tools, {'tor': mock.Mock(node=tor_node)}):
            self.assertEqual(ask({}, 'all'), 'protected')
        # Live save of weak_link pauses immediately.
        self.ok('save_options', weak_link=True)
        until(lambda: not session.options.first_login and self.ok('state')['first_way']['paused'] == 'weak')
        self.ok('save_options', weak_link=False)
        until(lambda: session.options.first_login)
        # Live save of apps_mode='only' (with _only_apps options) pauses immediately.
        self.ok('save_options', apps_mode='only')
        until(lambda: not session.options.first_login and self.ok('state')['first_way']['paused'] == 'programs')
        # Disconnecting cancels in-flight comparisons.
        self.ok('save_options', apps_mode='direct')
        until(lambda: session.options.first_login)
        self.slow('hang.example', way='vpn', seconds=10.0)
        self.pages = {'hang.example': True}
        until(lambda: 'hang.example' in self.service.first_way._running)
        running_task = self.service.first_way._running['hang.example']
        self.ok('stop')
        self.phase('stopped')
        until(lambda: running_task.cancelled() or running_task.done())
        self.assertTrue(running_task.cancelled() or not self.service.first_way._running)

    def test_silent_uses_vpn_login_and_is_skipped_in_blocked_mode(self):
        session = self.switch_on()
        self.answers['shop.example', 'vpn'] = SILENT
        with mock.patch.object(self.service.sites, '_silent', return_value=True) as silent:
            self.pages = {'shop.example': True}
            until(lambda: silent.await_count)
            self.assertEqual(silent.call_args.kwargs.get('login'), (session.options.first_login + '-vpn',) * 2)
        self.ok('stop')
        self.phase('stopped')
        self.pages, self.answers = {}, {}
        self.switch_on(mode='blocked', domains=['listed.example'])
        self.answers['shop.example', 'vpn'] = SILENT
        with mock.patch.object(self.service.sites, '_silent', return_value=True) as silent:
            self.pages = {'shop.example': True}
            until(lambda: self.way('shop.example'))
            self.assertEqual(silent.await_count, 0)

    def test_keep_removes_site_and_subdomains_immediately_and_blocks_inflight_result(self):
        session = self.switch_on()
        self.slow('shop.example', 'www.shop.example', 'news.example')
        self.pages = {'shop.example': True, 'www.shop.example': True, 'news.example': True}
        until(lambda: session.options.first_direct == ('news.example', 'shop.example', 'www.shop.example'))
        shown = self.ok('first_way.keep', site='https://shop.example/cart')
        self.assertEqual(shown['kept'], ['shop.example'])
        self.assertEqual([row['site'] for row in shown['items']], ['news.example'])
        # An in-flight comparison must not re-add a site that was kept while it was running.
        self.slow('race.example', way='vpn', seconds=0.4)
        self.pages = {'race.example': True}
        until(lambda: ('race.example', 'direct') in self.asked)
        self.ok('first_way.keep', site='race.example')
        until(lambda: not self.service.first_way._running)
        self.assertIsNone(self.way('race.example'))

    def test_where_only_listed_sites_use_the_server_a_closed_site_moves_into_it(self):
        session = self.switch_on(mode='blocked', domains=['listed.example'])
        self.answers['closed.example', 'direct'] = SILENT
        self.slow('slow.example', way='direct')
        self.pages = {'closed.example': True, 'slow.example': True, 'www.youtube.com': True}
        until(lambda: session.options.first_vpn == ('closed.example', 'slow.example'))
        self.assertEqual(session.options.first_direct, ())
        until(lambda: self.way('www.youtube.com'))
        # Without a working server they have to open as before.
        session.alive = set()
        session.settle()
        until(lambda: not session.options.first_vpn)
        self.assertEqual(session.phase, 'no_node')

    def test_speed_alone_does_not_show_a_site_to_a_stranger(self):
        session = self.switch_on(mode='blocked', domains=['listed.example'])
        self.answers['closed.example', 'direct'] = SILENT
        self.slow('slow.example', way='direct')
        with mock.patch.object(self.service.first_way, '_stranger', return_value=True):
            self.pages = {'slow.example': True, 'closed.example': True}
            until(lambda: session.options.first_vpn == ('closed.example',) and self.way('slow.example'))
            self.assertEqual(self.way('slow.example')['way'], 'direct')

    def test_forgetting_keeping_another_network_and_switching_off(self):
        session = self.switch_on()
        self.slow('shop.example', 'news.example')
        self.pages = {'shop.example': True, 'news.example': True}
        both = ('news.example', 'shop.example')
        until(lambda: session.options.first_direct == both)
        shown = self.ok('first_way.keep', site='https://shop.example/cart')
        self.assertEqual(shown['kept'], ['shop.example'])
        until(lambda: session.options.first_direct == ('news.example',))
        self.assertIsNone(self.way('shop.example'))
        self.assertEqual(self.ok('first_way.keep', site='shop.example', keep=False)['kept'], [])
        until(lambda: session.options.first_direct == both)
        self.pages = {}
        self.assertEqual([row['site'] for row in self.ok('first_way.forget', site='news.example')['items']], ['shop.example'])
        until(lambda: session.options.first_direct == ('shop.example',))
        self.assertEqual(self.ok('first_way.forget')['items'], [])
        until(lambda: not session.options.first_direct)
        self.pages = {'shop.example': True}
        until(lambda: session.options.first_direct)
        self.pages, self.place = {}, 'cafe'
        until(lambda: not session.options.first_direct and not self.ok('state')['first_way']['items'])
        self.pages = {'shop.example': True}
        until(lambda: session.options.first_direct)
        self.ok('save_options', first_way=False)
        until(lambda: not session.options.first_direct and not session.options.first_login)
        self.assertEqual(self.ok('state')['first_way']['items'], [])
        self.assertFalse(self.act('first_way.keep', site='not a site')['ok'])

    def test_a_single_name_that_loses_takes_the_whole_site_back(self):
        session = self.switch_on()
        four = ('api.shop.example', 'cdn.shop.example', 'shop.example', 'www.shop.example')
        self.slow('shop.example')                               # One name is clearly better off. The others follow it.
        self.pages = dict.fromkeys(four, True)
        until(lambda: session.options.first_direct == four)
        self.assertEqual({self.way(name)['way'] for name in four}, {'direct'})
        self.answers['pay.shop.example', 'direct'] = REFUSED    # This one opens only through the server.
        self.pages['pay.shop.example'] = True
        until(lambda: self.way('pay.shop.example') and not session.options.first_direct)
        self.assertEqual({self.way(name)['way'] for name in (*four, 'pay.shop.example')}, {'vpn'})
        # It has left the list of the person's own accord: nothing holds the others back any more.
        self.pages.pop('pay.shop.example')
        self.ok('first_way.keep', site='pay.shop.example')
        until(lambda: session.options.first_direct == four)

    def test_a_block_beside_it_keeps_the_whole_site_in_the_vpn(self):
        session = self.switch_on()
        self.slow('shop.example')
        self.pages = {'shop.example': True}
        until(lambda: session.options.first_direct == ('shop.example',))
        for way in ('direct', 'vpn'):
            self.answers['dead.shop.example', way] = SILENT
        self.pages['dead.shop.example'] = True
        until(lambda: self.way('dead.shop.example') and not session.options.first_direct)
        self.pages['new.shop.example'] = True                   # It would not be asked, so it could not follow the others.
        time.sleep(.1)
        self.assertNotIn(('new.shop.example', 'direct'), self.asked)
        self.assertEqual(self.way('shop.example')['way'], 'vpn')

    def test_hosting_suffixes_stay_separate_on_failure(self):
        session = self.switch_on()
        self.slow('alice.github.io', way='vpn', seconds=.5)
        self.pages = {'alice.github.io': True}
        until(lambda: session.options.first_direct == ('alice.github.io',))
        self.answers['bob.github.io', 'direct'] = REFUSED
        self.pages = {'bob.github.io': True}
        until(lambda: self.way('bob.github.io'))
        # Alice stays direct because bob.github.io is a different hosting tenant.
        self.assertEqual(self.way('alice.github.io')['way'], 'direct')
        self.assertEqual(self.way('bob.github.io')['way'], 'vpn')
        self.assertEqual(session.options.first_direct, ('alice.github.io',))

    def test_family_unifies_and_rolls_back_in_blocked_mode(self):
        session = self.switch_on(mode='blocked', domains=['listed.example'])
        self.answers['news.example', 'direct'] = SILENT
        self.pages = {'news.example': True}
        until(lambda: session.options.first_vpn == ('news.example',))
        self.pages = {'news.example': True, 'img.news.example': True, 'api.news.example': True}
        until(lambda: set(session.options.first_vpn) == {'news.example', 'img.news.example', 'api.news.example'})
        self.answers['static.news.example', 'vpn'] = REFUSED
        self.pages = {'static.news.example': True}
        until(lambda: self.way('static.news.example'))
        until(lambda: session.options.first_vpn == ())
        for name in ('news.example', 'img.news.example', 'api.news.example', 'static.news.example'):
            self.assertEqual(self.way(name)['way'], 'direct')

    def test_a_name_that_answers_nobody_decides_nothing(self):
        """Names for pictures and data often refuse their front page whoever asks. That is no reason for either way."""
        session = self.switch_on()
        self.slow('shop.example')
        for way in ('direct', 'vpn'):
            self.answers['cdn.shop.example', way] = REFUSED
        self.pages = {'cdn.shop.example': True}
        until(lambda: self.way('cdn.shop.example'))
        self.assertEqual(self.way('cdn.shop.example')['way'], 'vpn')
        self.pages = {'cdn.shop.example': True, 'shop.example': True}
        until(lambda: session.options.first_direct == ('cdn.shop.example', 'shop.example'))
        self.answers['api.shop.example', 'direct'] = self.answers['api.shop.example', 'vpn'] = REFUSED
        self.pages['api.shop.example'] = True
        until(lambda: self.way('api.shop.example'))
        until(lambda: session.options.first_direct == ('api.shop.example', 'cdn.shop.example', 'shop.example'))

    def test_every_name_is_asked_itself_and_shows_its_own_answers(self):
        session = self.switch_on()
        self.pages = {'shop.example': True}
        until(lambda: self.way('shop.example'))
        self.answers['video.shop.example', 'vpn'] = REFUSED     # Only this name does not let the server in.
        self.pages = {'shop.example': True, 'video.shop.example': True}
        until(lambda: session.options.first_direct == ('shop.example', 'video.shop.example'))
        self.assertIn(('video.shop.example', 'direct'), self.asked)
        self.assertEqual(self.way('video.shop.example')['vpn']['code'], 'site_refused')
        self.assertTrue(self.way('shop.example')['vpn']['ok'])

    def test_a_site_does_not_swing_when_its_names_disagree(self):
        session = self.switch_on()
        self.answers['a.shop.example', 'vpn'] = self.answers['b.shop.example', 'direct'] = REFUSED
        changes, change = [], session.change
        session.change = lambda **options: changes.append(options.get('first_direct')) or change(**options)
        self.pages = {'a.shop.example': True, 'b.shop.example': True}
        until(lambda: self.way('a.shop.example') and self.way('b.shop.example'))
        first, age = self.service.first_way, first_way.RENEW + 1
        for _ in range(2):                      # Both are asked again after a while, and the answers are the same.
            count = len(self.asked)
            with first._lock:
                first._rows = {name: replace(row, began=row.began - age) for name, row in first._rows.items()}
            until(lambda: len(self.asked) >= count + 4 and not first._running and not first._waiting)
        time.sleep(.1)
        self.assertEqual([self.way(f'{name}.shop.example')['way'] for name in 'ab'], ['vpn', 'vpn'])
        self.assertEqual((session.options.first_direct, [names for names in changes if names]), ((), []))

    def test_the_names_of_an_open_page_move_together(self):
        session = self.switch_on()
        four = ('api.shop.example', 'cdn.shop.example', 'shop.example', 'www.shop.example')
        self.slow(*four, seconds=.2)
        seen, change = [], session.change
        session.change = lambda **options: seen.append(options.get('first_direct')) or change(**options)
        self.pages = dict.fromkeys(four, True)
        until(lambda: session.options.first_direct == four)
        self.assertEqual([names for names in seen if names], [four])
        # One more name of the same site does not take the others back while it is being asked.
        self.slow('new.shop.example', seconds=.2)
        self.pages['new.shop.example'] = True
        until(lambda: session.options.first_direct == tuple(sorted((*four, 'new.shop.example'))))
        self.assertEqual([names for names in seen if names], [four, tuple(sorted((*four, 'new.shop.example')))])

    def test_an_answer_that_comes_after_a_change_does_not_count(self):
        self.switch_on()
        self.slow('shop.example')
        self.pages = {'shop.example': True}
        until(lambda: self.asked)
        self.pages = {}
        self.ok('first_way.forget')
        until(lambda: not self.service.first_way._running)
        self.assertEqual(self.ok('state')['first_way']['items'], [])

    def test_a_result_ends_by_itself_and_a_site_in_use_is_asked_again(self):
        session = self.switch_on()
        self.slow('shop.example')
        with mock.patch.object(first_way, 'LASTS', 1.0):
            self.pages = {'shop.example': True}
            until(lambda: session.options.first_direct)
            self.pages = {}
            until(lambda: not session.options.first_direct)
        with mock.patch.object(first_way, 'RENEW', 0.0):
            self.pages, before = {'shop.example': True}, len(self.asked)
            until(lambda: len(self.asked) >= before + 4)


class Bytes(TestCase):
    """What really leaves: an imitated core records every byte. No TLS, so that it can be read."""

    def setUp(self):
        self.seen, self.server = [], socket.create_server(('127.0.0.1', 0))
        self.addCleanup(self.server.close)
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                sock, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self.talk, args=(sock,), daemon=True).start()

    def talk(self, sock):
        with sock, sock.makefile('rwb') as stream:
            try:
                head = self.head(stream)
                stream.write(b'HTTP/1.1 200 OK\r\n\r\n')
                stream.flush()
                while request := self.head(stream):
                    size = next((int(line[15:]) for line in request.lower().split('\r\n') if line.startswith('content-length:')), 0)
                    self.seen.append((head, request, stream.read(size)))
                    stream.write(b'HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello')
                    stream.flush()
            except OSError:
                pass

    @staticmethod
    def head(stream):
        lines = []
        while (line := stream.readline()).strip():
            lines.append(line.decode())
        return ''.join(lines)

    def test_the_request_of_the_person_goes_once_and_ours_carry_nothing_of_it(self):
        class Readable(sites.Through):
            async def _handshake(self, *args):
                return 'ok'

        with socket.create_connection(('127.0.0.1', self.port)) as sock, sock.makefile('rwb') as stream:
            stream.write(b'CONNECT shop.example:443 HTTP/1.1\r\nHost: shop.example:443\r\n\r\n')
            stream.flush()
            self.head(stream)
            stream.write(b'POST /pay HTTP/1.1\r\nHost: shop.example\r\nCookie: who=me\r\nContent-Length: 9\r\n\r\ncard=1234')
            stream.flush()
            self.head(stream)

        first = first_way.FirstWay(mock.Mock())
        first._place, first._login = ('home', 'vpn'), LOGIN
        service = first._service
        service.sites.network, connection = Readable, service.connection
        session = connection.session
        session.port, session.loaded.first_login = self.port, LOGIN
        connection.view.return_value = dict(current=dict(id='1' * 16, source='personal'))
        asyncio.run(first._compare('shop.example', session, False))

        self.assertEqual(first._rows['shop.example'].way, 'vpn')
        posts = [row for row in self.seen if row[1].startswith('POST')]
        self.assertEqual([body for *_, body in posts], [b'card=1234'])
        ours = [row for row in self.seen if row not in posts]
        self.assertEqual({row[1].partition(' ')[0] for row in ours} - {'HEAD'}, {'GET'})
        self.assertEqual({row[2] for row in ours}, {b''})
        logins = {base64.b64decode(line.split()[-1]).decode().partition(':')[0] for head, *_ in ours
                  for line in head.split('\r\n') if line.startswith('Proxy-Authorization')}
        self.assertEqual(logins, {LOGIN + '-direct', LOGIN + '-vpn'})
        for _, request, _ in ours:
            self.assertNotRegex(request.lower(), 'cookie|content-length|authorization|/pay|card')
