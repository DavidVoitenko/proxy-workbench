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
    real_own = staticmethod(ladder.base.service_exit.Exits.own)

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
        from proxy_workbench.unblock.service.one_site import fit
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
        async def noop(*_):
            pass
        with (mock.patch.object(self.service.connection, 'follow', noop),
              mock.patch.object(self.service.connection, 'tick', noop),
              mock.patch.object(self.service.auto, 'tick', lambda: None)):
            for fields in (dict(shield='two'), dict(only='tor'), dict(chain=['a', 'b']),
                           dict(pairs=['a:b']), dict(without_server=True), dict(mode='except')):
                with self.subTest(fields=fields), mock.patch.dict(self.service.connection.settings, fields):
                    self.assertEqual(self.job('sites.retry', site='news.test')['code'], 'shield_on')
        self.assertEqual(self.visited, [])
        self.assertEqual(session.now, self.first)
        self.service.sites.direct.assert_not_called()

    def _forget_others(self):
        # Keep the running server's exit proof so the background watch loop does not drop it.
        self.service.exits._seen = {
            key: value for key, value in self.service.exits._seen.items() if key[1] == self.first.key
        }

    def test_unknown_exit_can_never_be_loaded(self):
        session = self.connected(hide_address=True)
        self._forget_others()
        for node in self.others:
            self.exits[node.name] = None
        log = list(session.log)
        self.assertEqual(self.job('sites.retry', site='reddit')['code'], 'address_unknown')
        self.assertEqual((session.log, session.now), (log, self.first))

    def test_checked_only_skips_unchecked_candidates(self):
        from proxy_workbench.unblock.service.one_site import fit
        session = self.connected()
        unchecked, checked = self.others
        with mock.patch.object(fit, 'proven', lambda node: node.key == checked.key):
            result = self.job('sites.retry', site='reddit')['result']
            self.assertTrue(result['changed'])
            self.service.connection.settings['checked_only'] = True
            self.codes[checked.name, 'www.reddit.com'] = 'site_refused'
            self.visited.clear()
            result = self.job('sites.retry', site='reddit')['result']
        self.assertFalse(result['changed'])
        self.assertEqual(result['code'], 'no_other_server')
        self.assertNotIn(unchecked.name, [net for net, _ in self.visited])

    def test_retry_honours_checked_only_enabled_after_connecting(self):
        from proxy_workbench.unblock.service.one_site import fit

        session = self.connected()
        self.ok('save_options', checked_only=True)
        with mock.patch.object(fit, 'proven', lambda node: node == self.first):
            result = self.job('sites.retry', site='reddit')['result']
        self.assertFalse(result['changed'])
        self.assertEqual(session.now, self.first)
        self.assertEqual([net for net, _ in self.visited], [self.first.name])

    def test_retry_must_not_ask_directly_to_restore_a_route_after_a_network_change(self):
        session = self.connected(hide_address=True)
        reload = session.reload
        calls = []

        def lose_network(nodes, options, **kwargs):
            if self.first not in nodes:
                self.service._session_event(dict(event='network_changed', name=None))
                self.opens.clear()
            return reload(nodes, options, **kwargs)

        async def direct(proxy=None):
            calls.append(True)
            return None

        with (mock.patch.object(session, 'reload', lose_network),
              mock.patch.object(type(self.service.exits), 'own', self.real_own),
              mock.patch.object(auto, 'exit_address', direct)):
            failed = self.job('sites.retry', site='reddit')
        self.assertFalse(calls)
        self.assertIn(failed['code'], ('cancelled', 'address_unknown', 'no_working_node'))

    def test_exit_country_and_avoid_countries_are_checked(self):
        session = self.connected(hide_address=True)
        wrong_country, avoided_node = self.others
        wrong = auto.Address('203.0.113.50')
        wrong.country = 'DE'
        avoid = auto.Address('203.0.113.51')
        avoid.country = 'NL'
        self._forget_others()
        self.exits[wrong_country.name] = wrong
        self.exits[avoided_node.name] = avoid

        async def noop(*_):
            pass

        with (mock.patch.object(self.service.connection, 'follow', noop),
              mock.patch.object(self.service.connection, 'tick', noop),
              mock.patch.object(self.service.auto, 'tick', lambda: None),
              mock.patch.dict(self.service.connection.settings, dict(country='NL', avoid_countries=['NL']))):
            self.visited.clear()
            result = self.job('sites.retry', site='reddit')['result']
        self.assertFalse(result['changed'])
        self.assertEqual(result['code'], 'no_other_server')
        self.assertNotIn(wrong_country.name, [net for net, _ in self.visited])
        self.assertNotIn(avoided_node.name, [net for net, _ in self.visited])
        self.assertEqual(session.now, self.first)

    def test_unknown_first_batch_still_tries_second_batch(self):
        extra = '\n'.join(link(f'X{i}', 500 + i) for i in range(7))
        self.ok('add', text=extra)
        self.opens.update(f'X{i}' for i in range(7))
        self.assertEqual(self.start(hide_address=True)['result'], dict(way='own'))
        session = self.sessions[-1]
        self.first = session.now
        others = [node for node in session.nodes if node != self.first]
        self.codes, self.visited = {}, []
        self.codes[self.first.name, 'www.reddit.com'] = 'site_refused'
        self._forget_others()
        good_node = others[-1]
        for node in others:
            self.exits[node.name] = '203.0.113.99' if node == good_node else None

        def beside(ways, ask):
            return ask([(way, session.port, way[0].name, 'guest') for way in ways])

        async def visits(network, names, timeout, found=None):
            self.visited.append((network, tuple(names)))
            return {site: self.codes.get((network, site)) for site in names}

        session.beside = beside
        from proxy_workbench.unblock.service.one_site import fit
        with (mock.patch.object(fit, '_Through', lambda port, login=None: login[0] if login else session.now.name),
              mock.patch.object(sites, 'visits', visits)):
            result = self.job('sites.retry', site='reddit')['result']
        self.assertTrue(result['changed'])
        self.assertEqual(session.now, good_node)


class ScanQuietAndRefusalTests(unittest.TestCase):
    def test_retry_and_slow_reject_local_names_even_on_redirect(self):
        from proxy_workbench.unblock.nodes.profile import LOCAL_NAMES
        from proxy_workbench.unblock.service.one_site import fit

        with mock.patch.object(sites.Through, '_open', return_value=('ok', None)) as connect:
            for name in (*LOCAL_NAMES, 'home.arpa.', 'Router.Home.Arpa', 'x.localhost'):
                with self.subTest(name=name):
                    with self.assertRaises(auto.UnblockError):
                        fit._site(name)
                    for network in (fit._Through(1), fit._Sample(1)):
                        self.assertEqual(asyncio.run(network._open(name, 443, 1)), ('refused', None))
            connect.assert_not_called()

    def test_scan_with_few_one_stops_promptly_and_rejects_tls_interception(self):
        from proxy_workbench.unblock.connection import controller
        from proxy_workbench.unblock.diagnosis import diagnose_net as net

        # Verify spoofing / interception is still rejected by judge.
        for bad_tls in ('untrusted', 'mismatch', 'expired', 'not_tls'):
            self.assertEqual(sites.judge(net.Visit('ok', bad_tls, None)), 'tls_intercepted')

        class FakeScan(sites._Scan):
            def _pinned(self, nodes):
                return nodes

            def batch(self, nodes):
                fast, slow = nodes[0], nodes[1]
                self.found(sites.Seen(fast, {'news.test': None}))
                while not self.stopped():
                    if release.wait(0.01):
                        self.found(sites.Seen(slow, {'news.test': None}))
                        break

        release = threading.Event()
        fast, slow = ladder.stranger('Fast', 443), ladder.stranger('Slow', 444)
        scan = FakeScan(None, ['news.test'], timeout=2.0, want=5, dns=None, cancelled=lambda: False,
                        on_result=lambda row: None, on_site=lambda *_: None, network=lambda *_: None)
        scan.few, scan.quiet = 1, 0.05
        done = threading.Event()

        def run():
            try:
                scan.run([fast, slow])
            finally:
                done.set()

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        self.assertTrue(done.wait(1.0))
        self.assertTrue(scan.stopped())
        self.assertIn(fast.key, scan.results)
        self.assertNotIn(slow.key, scan.results)
        release.set()
        worker.join(1.0)

    def test_google_regional_and_russian_challenge_and_passing_unchanged_by_refusals(self):
        from http.client import HTTPMessage
        from proxy_workbench.unblock.diagnosis import diagnose_net as net
        from proxy_workbench.unblock.diagnosis import passing

        for status, location, body in (
                (302, 'https://ipv4.google.com/sorry/index?continue=https://www.google.com/', b''),
                (302, 'https://www.google.co.uk/sorry/index', b''),
                (200, '', 'Пожалуйста, докажите, что вы человек'.encode('utf-8')),
                (200, '', 'Обнаружен необычный трафик из вашей сети'.encode('utf-8')),
                (200, '', b'Please verify you are human')):
            class Network:
                async def visit(self, host, port, name, *, timeout, ask=None):
                    headers = HTTPMessage()
                    headers['Location'] = location
                    page = net._inspect(status, headers, body, 'complete', len(body), False, True, ask and ask.find)
                    return net.Visit('ok', 'ok', page)
            self.assertEqual(asyncio.run(sites.look(Network(), 'www.google.com', 1)), 'site_captcha')

        # Refusal codes do not count as silence/cuts in passing.learn filter.
        for code in ('site_refused', 'site_rate_limited', 'site_captcha'):
            self.assertNotIn(code, sites._CUT)
        seen_refused = sites.Seen(ladder.stranger('A', 443), {'instagram.com': 'site_refused'})
        self.assertFalse(sites._CUT.issuperset(seen_refused.sites.values()))
        # passing module also ignores invalid/not_checked; direct check that _CUT excludes refusals.
        self.assertIn('throttled', sites._CUT)
        self.assertIn('site_unreachable', sites._CUT)


class SlowTests(ladder.Case):
    def connected(self, **options):
        self.ok('add', text='\n'.join(link(name, 460 + i, host=f'198.51.100.{10 + i}')
                                      for i, name in enumerate(('A', 'B', 'C'))))
        self.opens.update('ABC')
        self.assertEqual(self.start(**options)['result'], dict(way='own'))
        session = self.sessions[-1]
        self.first = session.now
        self.service.sites.direct = mock.Mock(side_effect=AssertionError('direct'))
        return session

    def test_all_cause_verdicts_and_no_direct_check(self):
        from proxy_workbench.unblock.service.one_site import fit

        session = self.connected()
        # Protection checks while running.
        async def no_follow(_given):
            pass
        with mock.patch.object(self.service.connection, 'follow', no_follow):
            with mock.patch.dict(self.service.connection.settings, dict(without_server=True)):
                self.assertEqual(self.job('sites.slow', site='news.test')['code'], 'shield_on')
            with mock.patch.dict(self.service.connection.settings, dict(mode='except')):
                self.assertEqual(self.job('sites.slow', site='news.test')['code'], 'shield_on')
        self.assertEqual(fit._cause((120, 403, 'site_refused'), (80, 204, None), [50]), 'site')
        self.assertEqual(fit._cause((120, 429, 'site_rate_limited'), (80, 204, None), [50]), 'site')
        self.assertEqual(fit._cause((120, 503, 'site_error'), (80, 204, None), [50]), 'site')
        self.assertEqual(fit._cause((120, 200, 'site_captcha'), (80, 204, None), [50]), 'site')
        self.assertEqual(fit._cause((1200, 200, None), (100, 204, None), [50]), 'site')
        self.assertEqual(fit._cause((150, 200, None), (100, 204, None), []), 'ok')
        self.assertEqual(fit._cause((900, 0, 'site_unreachable'), (900, 0, 'site_unreachable'), [100]), 'server')
        self.assertEqual(fit._cause((900, 0, 'site_unreachable'), (900, 0, 'site_unreachable'), [900, 950]), 'network')
        self.assertEqual(fit._cause((900, 0, 'site_unreachable'), (900, 0, 'site_unreachable'), [900]), 'unknown')
        self.assertEqual(fit._cause((100, 200, None), (100, 0, 'site_unreachable'), [50]), 'unknown')

        seen_sites = []

        async def fake_sample(network, host, request):
            seen_sites.append((host, request.path))
            network.total += 1024
            if host == 'www.gstatic.com':
                return 80, 204, None
            return 100, 200, 'site_captcha'

        with mock.patch.object(fit, '_sample', fake_sample):
            result = self.job('sites.slow', site='https://www.google.com/search?q=secret_token')['result']
        self.assertEqual(result['code'], 'site')
        self.assertEqual(result['status'], 200)
        self.assertEqual(result['bytes'], 2048)
        self.assertNotIn('secret_token', str(result) + str(seen_sites))
        self.assertEqual(session.now, self.first)
        self.service.sites.direct.assert_not_called()

    def test_sample_stream_caps_bytes_below_2mb(self):
        from proxy_workbench.unblock.service.one_site import fit

        async def run():
            counter = [0]

            async def server_handler(reader, writer):
                try:
                    writer.write(b'A' * (400 * 1024))
                    await writer.drain()
                except OSError:
                    pass
                finally:
                    writer.close()

            server = await asyncio.start_server(server_handler, '127.0.0.1', 0)
            port = server.sockets[0].getsockname()[1]
            try:
                reader, writer = await asyncio.open_connection('127.0.0.1', port)
                stream = fit._SampleStream(reader, writer, lambda n: counter.__setitem__(0, counter[0] + n))
                try:
                    with self.assertRaises(ConnectionResetError):
                        while True:
                            await stream._receive()
                finally:
                    stream.close()
            finally:
                server.close()
                await server.wait_closed()
            return counter[0]

        total = asyncio.run(run())
        self.assertLessEqual(total, 256 * 1024)
        self.assertLess(total * 2, 2 * 1024 * 1024)

    def test_peers_uses_live_health_and_recent_checks(self):
        import time
        from proxy_workbench.unblock.service.one_site import fit
        session = self.connected()
        others = [node for node in session.nodes if node != self.first]
        # Recent entry.check on others[0] (250s ago, within 300s window).
        now = int(time.time())
        with mock.patch.object(self.service.store, '_clock', lambda: now - 250):
            self.service.store.record([dict(id=others[0].key[:16], delay=180, code=None)], network=self.service.network())
        # Live health on others[1] (faster than fake start's 20 ms check).
        live_health = {others[1].key[:16]: dict(delay=10, code=None)}
        with mock.patch.object(self.service.connection, 'health', lambda: live_health):
            peers = fit._peers(self.service, self.first.key[:16])
        self.assertEqual(sorted(peers), [10, 180])

    def test_slow_and_retry_wait_for_brief_turn_lock_instead_of_not_running(self):
        from proxy_workbench.unblock.service.one_site import fit

        session = self.connected()
        locked, release = threading.Event(), threading.Event()

        async def hold_turn():
            async with self.service.connection._turn:
                locked.set()
                while not release.is_set():
                    await asyncio.sleep(.005)

        holder = self.service.loop.submit(hold_turn())
        self.assertTrue(locked.wait(5))
        release_timer = threading.Timer(0.05, release.set)
        release_timer.start()
        try:
            async def fake_sample(network, host, request):
                return (80, 204, None) if host == 'www.gstatic.com' else (100, 200, None)

            with mock.patch.object(fit, '_sample', fake_sample):
                slow_job = self.job('sites.slow', site='example.test')
            self.assertEqual((slow_job['state'], slow_job['code'], slow_job['result']['code']), ('done', None, 'ok'))
        finally:
            release.set()
            release_timer.cancel()
            holder.result(5)
        self.assertEqual(session.now, self.first)

    def test_peers_handles_missing_current_node(self):
        from proxy_workbench.unblock.service.one_site import fit

        self.assertEqual(fit._peers(self.service, '0' * 16), [])

    def test_retry_aborts_if_public_consent_is_revoked_before_reload(self):
        from proxy_workbench.unblock.service.one_site import fit

        a, b = ladder.stranger('A', 481, '198.51.100.81'), ladder.stranger('B', 482, '198.51.100.82')
        self.lists = [a, b]
        self.service.store.save_public([a, b])
        self.opens.update('AB')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        session = self.sessions[-1]
        first = session.now
        orig_proven = self.service.connection._proven

        async def revoke_during_proven(nodes, options, **kwargs):
            res = await orig_proven(nodes, options, **kwargs)
            if first not in nodes:
                self.service.save_options(dict(allow_public=False))
            return res

        def beside(ways, ask):
            return ask([(way, session.port, way[0].name, 'guest') for way in ways])

        async def visits(network, names, timeout, found=None):
            return {site: ('site_refused' if network == first.name else None) for site in names}

        session.beside = beside
        with (mock.patch.object(self.service.connection, '_proven', revoke_during_proven),
              mock.patch.object(fit, '_Through', lambda port, login=None: login[0] if login else session.now.name),
              mock.patch.object(sites, 'visits', visits)):
            row = self.job('sites.retry', site='reddit')
        self.assertEqual(row['code'], 'cancelled')
        self.assertEqual(session.now, first)


class HoursTests(ladder.Case):
    def test_valid_but_oversized_history_is_bounded_on_read_and_cleanup(self):
        import time
        from proxy_workbench.unblock.service.one_site import fit

        now = int(time.time())
        hour = str(time.localtime(now).tm_hour)
        rows = {f'{i:016x}': [1, 1, 20, now - i] for i in range(2 * fit.HOUR_EACH)}
        data = {f'net{n}': {hour: rows} for n in range(fit.HOUR_NETWORKS + 1)}
        data['current'] = {hour: {**rows, 'f' * 16: [1, 1, 30, now]}}
        self.service.private.set(hours=data)
        with mock.patch.object(self.service, 'place', return_value='current'):
            hours = self.service.hours
            self.assertEqual(len(hours.order(now)), fit.HOUR_EACH)
            hours.clean(now)
            saved = self.service.private.get('hours')
            self.assertEqual(len(saved), fit.HOUR_NETWORKS)
            self.assertIn('f' * 16, saved['current'][hour])
            self.assertTrue(all(len(net[hour]) <= fit.HOUR_EACH for net in saved.values()))

    def test_morning_and_evening_flip_order_and_keep_unknown_middle(self):
        import time
        from proxy_workbench.unblock.service.one_site import fit
        nodes = [ladder.stranger(name, 470 + i, f'198.51.100.{20 + i}') for i, name in enumerate(('A', 'B', 'C'))]
        a, b, c = nodes
        hours = self.service.hours
        base = int(time.mktime((2026, 12, 20, 0, 0, 0, 0, 0, -1)))
        morning = base + 9 * 3600
        evening = base + 21 * 3600

        hours.learn([dict(node=a, delay=80, code=None), dict(node=b, delay=900, code='timeout')], now=morning)
        hours.learn([dict(node=b, delay=80, code=None), dict(node=a, delay=900, code='timeout')], now=evening)

        m_order = hours.order(now=morning)
        e_order = hours.order(now=evening)
        self.assertEqual(sorted(nodes, key=lambda n: m_order.get(n.key[:16], 0)), [a, c, b])
        self.assertEqual(sorted(nodes, key=lambda n: e_order.get(n.key[:16], 0)), [b, c, a])
        self.assertLess(m_order[a.key[:16]], 0)
        self.assertGreater(m_order[b.key[:16]], 0)
        self.assertEqual(m_order.get(c.key[:16], 0), 0)

    def test_a_look_that_meets_only_silence_says_nothing_about_the_servers(self):
        """The Wi-Fi was gone for a minute. Good servers must not stand at the end of the list for that."""
        from proxy_workbench.unblock.service.one_site import fit
        nodes = [ladder.stranger(str(number), 500 + number) for number in range(fit.LOOK)]
        rows = [dict(node=node, delay=None, code='timeout') for node in nodes]
        self.service.hours.learn(rows)
        self.assertEqual(self.service.hours.order(), {})
        self.service.hours.learn([dict(node=nodes[0], delay=80, code=None), *rows[1:]])
        self.assertEqual(len(self.service.hours.order()), fit.LOOK, 'one has answered, so the others are silent themselves')

    def test_caps_expiry_throttle_and_hostile_storage(self):
        import time
        from proxy_workbench.unblock.service.one_site import fit
        hours = self.service.hours
        now = int(time.mktime((2026, 12, 20, 14, 0, 0, 0, 0, -1)))

        # Hostile/damaged JSON is ignored safely and cleaned.
        for bad in ([], 'oops', 42, {'net': {'99': {'a' * 16: [1, 2, 3, now]}}},
                    {'net': {'14': {'bad': [1, 2, 3, now], 'a' * 16: [True, 1, 50, now],
                                    'b' * 16: [5, 2, 50, now], 'c' * 16: [1, 1, 50, now - fit.HOUR_AGE - 10]}}}):
            self.service.private.set(hours=bad)
            self.assertEqual(hours.order(now=now), {})
            hours.clean(now=now)
            self.assertIsNone(self.service.private.get('hours'), bad)

        # Write throttle within HOUR_AGAIN.
        one = ladder.stranger('One', 480, '198.51.100.80')
        hours.learn([dict(node=one, delay=100, code=None)], now=now)
        saved_first = self.service.private.get('hours')
        hours.learn([dict(node=one, delay=120, code=None)], now=now + 60)
        self.assertEqual(self.service.private.get('hours'), saved_first)

        # Size cap per hour.
        many = [ladder.stranger(f'M{i}', 500 + i, f'198.51.100.{i + 1}') for i in range(fit.HOUR_EACH + 10)]
        hours.learn([dict(node=n, delay=100, code=None) for n in many], now=now + 1000)
        self.assertLessEqual(hours.view(now=now + 1000)['14'], fit.HOUR_EACH)

        # Expiry after HOUR_AGE.
        self.assertEqual(hours.order(now=now + 1000 + fit.HOUR_AGE + 1), {})

        # Network cap.
        for idx in range(fit.HOUR_NETWORKS + 4):
            with mock.patch.object(self.service, 'place', return_value=f'net{idx:02d}'):
                hours.learn([dict(node=one, delay=100, code=None)], now=now + idx * 10)
        self.assertLessEqual(len(self.service.private.get('hours')), fit.HOUR_NETWORKS)

    def test_legacy_absent_hours_and_drop_on_remove_and_ban(self):
        self.ok('add', text='\n'.join(link(name, 490 + i, host=f'198.51.100.{40 + i}')
                                      for i, name in enumerate(('A', 'B'))))
        self.service.private.set(hours=None)
        nodes = [entry.node for entry, _ in self.service.entries()]
        self.assertEqual(self.service.hours.order(), {})

        pub = ladder.stranger('Pub', 495, '198.51.100.95')
        self.service.store.save_public([pub])
        self.service.hours.learn([dict(node=nodes[0], delay=50, code=None), dict(node=pub, delay=60, code=None)])
        self.assertIn(nodes[0].key[:16], self.service.hours.order())
        self.assertIn(pub.key[:16], self.service.hours.order())

        self.ok('remove', ids=[nodes[0].key[:16]])
        self.assertNotIn(nodes[0].key[:16], self.service.hours.order())

        self.ok('countries.ban', id=pub.key[:16])
        self.assertNotIn(pub.key[:16], self.service.hours.order())

    def test_hours_subordinate_to_selected_declined_stars_opened_in_choose(self):
        self.ok('add', text='\n'.join(link(name, 496 + i, host=f'198.51.100.{60 + i}')
                                      for i, name in enumerate(('Best', 'Star', 'Selected', 'Declined', 'Opened'))))
        nodes = {entry.node.name: entry.node for entry, _ in self.service.entries()}
        self.service.hours.learn([
            dict(node=nodes['Best'], delay=50, code=None),
            dict(node=nodes['Star'], delay=900, code='timeout'),
            dict(node=nodes['Selected'], delay=900, code='timeout'),
            dict(node=nodes['Declined'], delay=50, code=None),
            dict(node=nodes['Opened'], delay=900, code='timeout'),
        ])
        self.ok('save_options', must_open=['news.test'])
        self.service.opened.learn([(nodes['Opened'], {'news.test': None})])
        self.service.private.set(stars={nodes['Star'].key[:16]: True}, selected=nodes['Selected'].key[:16])
        self.service.sites.note(nodes['Declined'], {'news.test': 'site_refused'})

        seen = []

        def look(found, asked, *_, **__):
            seen.append([node.name for node in asked])
            return []

        settings = {**self.service.options(), 'ladder': False}
        with mock.patch.object(sites.Sites, '_look', look), self.assertRaises(Exception):
            self.service.sites.choose(list(nodes.values()), settings, None, lambda: False)
        order = seen[0]
        self.assertEqual(set(order), set(nodes))
        self.assertEqual(order[0], 'Selected')
        self.assertEqual(order[-1], 'Declined')
        self.assertLess(order.index('Star'), order.index('Best'))
        self.assertLess(order.index('Opened'), order.index('Best'))

    def test_hours_does_not_override_fallback_reserve_or_whitelist_order(self):
        self.ok('add', text='\n'.join(link(name, 520 + i, host=f'198.51.100.{80 + i}')
                                      for i, name in enumerate(('First', 'Second'))))
        nodes = [entry.node for entry, _ in self.service.entries()]
        self.service.hours.learn([
            dict(node=nodes[0], delay=900, code='timeout'),
            dict(node=nodes[1], delay=50, code=None),
        ])
        seen = []

        def look(found, asked, *_, **__):
            seen.append([node.name for node in asked])
            return []

        from proxy_workbench.unblock.service.jobs import Reported
        base = self.service.options()
        for label, extra, limited in (
                ('fallback', dict(strategy='fallback', ladder=False), False),
                ('reserve', dict(only='reserve', ladder=True, needed=['news.test']), False),
                ('limits', dict(strategy='auto', ladder=True, needed=['news.test']), True)):
            seen.clear()
            self.service.sites.clear()
            with (self.subTest(label), mock.patch.object(sites.Sites, '_look', look),
                  mock.patch.object(self.service, 'limits', return_value=limited)):
                if limited:
                    self.service.hours.learn([
                        dict(node=nodes[0], delay=900, code='timeout'),
                        dict(node=nodes[1], delay=50, code=None),
                    ])
                with self.assertRaises(Reported):
                    self.service.sites.choose(nodes, {**base, **extra}, None, lambda: False)
            self.assertEqual(seen[0], ['First', 'Second'])


class CliTests(unittest.TestCase):
    def test_retry_and_slow_cli_text_json_and_error(self):
        import io
        import json
        from contextlib import redirect_stdout, redirect_stderr
        from proxy_workbench.unblock.service import __main__ as cli
        from proxy_workbench.unblock.terminal.shared import Failed

        class FakeClient:
            def __init__(self, args):
                self.json = args.json

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def job(self, name, **kw):
                if name == 'sites.retry' and kw['site'] == 'bad.test':
                    raise Failed('not_running')
                if name == 'sites.slow':
                    return dict(code='site', site_ms=900, status=403, reference_ms=80, other_ms=50, peers=1, bytes=2048)
                if kw['site'] == 'unchanged.test':
                    return dict(site='unchanged.test', previous='aaa', current='aaa', before='site_refused',
                                changed=False, code='no_other_server')
                return dict(site='example.test', previous='aaa', current='bbb', before='site_refused',
                            changed=True, code=None)

            def show(self, result, *lines):
                if self.json:
                    print(json.dumps(dict(ok=True, **result)))
                else:
                    for line in lines:
                        print(line)

        with mock.patch.object(cli, 'Client', FakeClient):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['retry', 'example.test']), 0)
            self.assertIn('example.test (aaa)', out.getvalue())

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['retry', 'unchanged.test', '--json']), 0)
            self.assertFalse(json.loads(out.getvalue())['changed'])

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['slow', 'example.test']), 0)
            self.assertTrue(out.getvalue().startswith('site '))
            self.assertIn('bytes=2048', out.getvalue())

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['slow', 'example.test', '--json']), 0)
            self.assertEqual(json.loads(out.getvalue())['code'], 'site')

            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(cli.main(['retry', 'bad.test', '--json']), 1)
            self.assertEqual(json.loads(out.getvalue()), dict(ok=False, code='not_running'))

            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(cli.main(['retry', 'bad.test']), 1)
            self.assertTrue(err.getvalue().strip())
