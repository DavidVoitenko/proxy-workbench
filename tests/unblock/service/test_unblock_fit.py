"""One press, site refusals and a change of server, with an imitated core."""
import asyncio
import threading
import unittest
from unittest import mock

from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.service import auto, sites
from tests.unblock.service import test_unblock_auto as ladder
from tests.unblock.service.test_unblock_service import link


class PressTests(ladder.Case):
    def test_public_sites_can_finish_while_the_network_is_still_being_classified(self):
        started, ended = threading.Event(), threading.Event()

        async def pending(network):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                ended.set()

        self.opens.add('Public')
        with mock.patch.object(diagnose, 'whitelist', pending):
            job = self.service.jobs.get(self.ok('auto.start', allow_public=True, system_proxy=False,
                                                hide_address=True)['job'])
            self.assertTrue(started.wait(5))
            try:
                self.assertTrue(self.service.jobs.wait(job, 5))
            finally:
                if job.state == 'running':
                    self.ok('cancel', job=job.id)
        self.assertTrue(ended.is_set())
        self.assertEqual(job.result, dict(way='public'))
        self.assertTrue(self.view()['address_hidden'])

    def test_first_and_repeat_press_report_their_own_phases_and_recheck_sites(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        for _ in range(2):
            self.asked.clear()
            self.assertEqual(self.start(hide_address=True)['result'], dict(way='own'))
            times = self.ok('state')['auto']['timings_ms']
            self.assertEqual(set(times), {'total', 'prepare', 'search', 'connect', 'verify', 'finish'})
            self.assertTrue(all(type(ms) is int and ms >= 0 for ms in times.values()))
            self.assertEqual(times['total'], sum(times.values()) - times['total'])
            self.assertIn(['Mine'], self.asked)
            self.assertTrue(self.view()['address_hidden'])
            self.ok('stop')
            self.phase('stopped')

    def test_one_success_is_enough_to_stop_waiting_for_silent_backups(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.assertEqual(self.start()['result'], dict(way='own'))
        self.service.sites.clear()
        settings = self.service.connection.settings
        with mock.patch.object(sites.Sites, '_look', autospec=True, return_value=[]):
            with self.assertRaises(auto.UnblockError):
                self.service.sites.choose(self.service.usable(False), settings, None, lambda: False, budget=10)
        self.assertEqual(self.service.sites._few, 1)


class RefusalTests(ladder.Case):
    def test_google_checks_search_and_recognises_a_challenge_even_on_redirect(self):
        from proxy_workbench.unblock.diagnosis import diagnose_net as net
        from http.client import HTTPMessage

        for status, location, body, expected in (
                (302, 'https://www.google.com/sorry/index?continue=...', b'', 'site_captcha'),
                (200, '', b'Our systems have detected unusual traffic from your computer network.', 'site_captcha'),
                (200, '', b'Google Search', None)):
            class Network:
                async def visit(self, host, port, name, *, timeout, ask=None):
                    headers = HTTPMessage()
                    headers['Location'] = location
                    page = net._inspect(status, headers, body, 'complete', len(body), False, True, ask and ask.find)
                    return net.Visit('ok', 'ok', page)
            self.assertEqual(asyncio.run(sites.look(Network(), 'www.google.com', 1)), expected)
        self.assertEqual(sites.clean(['instagram', 'reddit', 'google_search']),
                         ['www.instagram.com', 'www.reddit.com', 'www.google.com'])

    def test_refusals_survive_a_press_but_are_short_lived_and_specific_to_one_site(self):
        a, b = ladder.stranger('A'), ladder.stranger('B', 444)
        watch = self.service.sites

        def order(site):
            watch._sites = (site,)
            return watch._nearest([a, b])

        for code in ('site_refused', 'site_rate_limited', 'site_captcha'):
            watch._sites = ('instagram.com',)
            watch.keep(a, {'instagram.com': code})
            watch.clear()
            self.assertEqual(order('reddit.com'), [a, b])
            self.assertEqual(order('www.instagram.com'), [b, a])
            with mock.patch.object(sites.time, 'monotonic', return_value=sites.time.monotonic() + 601):
                self.assertEqual(order('instagram.com'), [a, b])
            watch.keep(a, {'instagram.com': None})
            self.assertEqual(order('instagram.com'), [a, b])
        watch.keep(a, {'instagram.com': 'site_unreachable'})
        self.assertEqual(order('instagram.com'), [a, b])

    def test_optional_robot_rows_order_all_three_sites_and_do_not_remove_any_server(self):
        import time
        watch = self.service.sites
        nodes = [ladder.stranger(name, 440 + i) for i, name in enumerate(('A', 'B', 'C'))]
        self.service.private.set(countries={node.key[:16]: code for node, code in zip(nodes, ('HK', 'MD', 'NL'))})
        for service, site in [('instagram', 'instagram.com'), ('reddit', 'www.reddit.com'),
                              ('google_search', 'www.google.com')]:
            watch._sites = (site,)
            self.assertEqual(watch._nearest(nodes), nodes)
            self.service.opens.save(dict(schema=1, checked_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                                         services=[dict(id=service, name=service)], countries={
                                             'HK': {service: dict(asked=1, opened=0, refused=1)},
                                             'NL': {service: dict(asked=1, opened=1, refused=0)}}))
            self.assertEqual(watch._nearest(nodes), nodes[::-1])
            watch._sites = ('unrelated.test',)
            self.assertEqual(watch._nearest(nodes), nodes)


class RetryTests(ladder.Case):
    def connected(self, **options):
        self.ok('add', text='\n'.join(link(name, 440 + i) for i, name in enumerate(('A', 'B', 'C'))))
        self.opens.update('ABC')
        self.assertEqual(self.start(**options)['result'], dict(way='own'))
        session = self.sessions[-1]
        self.first = session.now
        self.others = [node for node in session.nodes if node != self.first]
        self.codes, self.visited = {}, []

        def beside(ways, ask):
            self.assertTrue(all(len(way) == 1 for way in ways))
            return ask([(way, session.port, way[0].name, 'guest') for way in ways])

        async def visits(network, names, timeout, found=None):
            self.visited.append((network, tuple(names)))
            return {site: self.codes.get((network, site)) for site in names}

        session.beside = beside
        from proxy_workbench.unblock.service import fit
        self.enterContext(mock.patch.object(fit, '_Through', lambda port, login=None: login[0] if login else session.now.name))
        self.service.sites.direct = mock.Mock(side_effect=AssertionError('direct'))
        self.enterContext(mock.patch.object(sites, 'visits', visits))
        self.codes[self.first.name, 'www.reddit.com'] = 'site_refused'
        return session

    def test_only_a_proven_replacement_opening_every_needed_site_is_taken(self):
        session = self.connected(hide_address=True, must_open=['mail.test'])
        bad, good = self.others
        self.codes[bad.name, 'mail.test'] = 'tls_intercepted'
        before = self.ok('state')['options']
        self.assertEqual(self.job('sites.retry', site='reddit')['result'], dict(
            site='www.reddit.com', before='site_refused', previous=self.first.key[:16],
            current=good.key[:16], changed=True, code=None))
        self.assertEqual(session.now, good)
        self.assertTrue(self.view()['address_hidden'])
        self.assertEqual(self.ok('state')['options'], before)
        self.assertEqual(self.service.sites.declined(['reddit.com']), {self.first.key})
        self.assertEqual(self.service.sites.declined(['mail.test']), set())
        self.service.sites.direct.assert_not_called()

    def test_no_match_keeps_the_connection_and_reports_the_actual_answer(self):
        session = self.connected()
        for node in self.others:
            self.codes[node.name, 'www.reddit.com'] = 'site_rate_limited'
        log = list(session.log)
        result = self.job('sites.retry', site='https://www.reddit.com/private?text=private')['result']
        self.assertEqual((result['changed'], result['before'], result['code']), (False, 'site_refused', 'no_other_server'))
        self.assertEqual((session.now, session.log), (self.first, log))
        self.assertNotIn('private', str(result) + str(self.visited))

    def test_protection_cannot_be_shortened_and_no_direct_check_is_offered(self):
        for action in ('sites.retry', 'sites.slow'):
            self.assertEqual(self.job(action, site='news.test')['code'], 'not_running')
        session = self.connected()
        for fields in (dict(shield='two'), dict(only='tor'), dict(chain=['a', 'b']),
                       dict(pairs=['a:b']), dict(without_server=True), dict(mode='except')):
            with self.subTest(fields=fields), mock.patch.dict(self.service.connection.settings, fields):
                self.assertEqual(self.job('sites.retry', site='news.test')['code'], 'shield_on')
        self.assertEqual(self.visited, [])
        self.assertEqual(session.now, self.first)
        self.service.sites.direct.assert_not_called()

    def test_unknown_exit_can_never_be_loaded(self):
        session = self.connected(hide_address=True)
        self.service.exits._seen.clear()
        for node in self.others:
            self.exits[node.name] = None
        log = list(session.log)
        self.assertEqual(self.job('sites.retry', site='reddit')['code'], 'address_unknown')
        self.assertEqual((session.log, session.now), (log, self.first))
