"""Owner-only, consent-bound risk checks with fake providers and real loopback listeners."""
from contextlib import closing
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

import httpx

from proxy_workbench.gateway import exit_pauses, exit_screen, server as gateway, group_ports
from proxy_workbench.desktop.updates import version_notice
from tests.gateway import test_group_ports as ports
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


EXIT = '45.67.89.101'
OTHER = '2600:abcd::150'
API = '/api/connection-review'


class ScreenTests(unittest.TestCase):
    upstream = ports.GroupPortTests.upstream
    request = ports.GroupPortTests.request

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.server = self.enterContext(closing(ws.ServerFixture(self.home)))
        self.tick = 12300
        self.enterContext(patch.object(exit_screen, 'time', SimpleNamespace(monotonic=lambda: self.tick)))
        self.calls = []
        self.answers = []
        client = httpx.AsyncClient

        def create(**args):
            self.assertIs(args['trust_env'], False)
            self.assertIs(args['follow_redirects'], False)
            self.assertTrue(args['verify'].check_hostname)
            return client(transport=httpx.MockTransport(self.response), **args)

        self.enterContext(patch.object(exit_screen.httpx, 'AsyncClient', side_effect=create))
        self.sequence = 0

    def response(self, request):
        self.calls.append((str(request.url), request.method, request.content))
        self.assertNotIn('cookie', request.headers)
        self.assertNotIn('authorization', request.headers)
        self.assertNotIn(self.server.app.token, str(request.headers))
        self.assertNotIn('private.invalid', str(request.headers))
        if str(request.url) == exit_screen._ECHO:
            return httpx.Response(200, json=dict(ip=OTHER), headers={'Set-Cookie':'untrusted=1; Domain=ipify.org'})
        self.assertEqual(str(request.url), 'https://proxycheck.io/v3/?tag=0')
        self.assertEqual(request.method, 'POST')
        return self.answers.pop(0)

    def publish(self, records):
        self.sequence += 1
        rows = [dict(ws.measurement(proxy, country='DE'), exit_ip=ip) for proxy, ip in records]
        ws.publish_generation(self.home, rows, ws.profile_id(), name=f'.generation-{self.sequence:08x}',
                              extra=dict(scope_digest='a' * 64))

    def reply(self, ip=EXIT, **detections):
        return httpx.Response(200, json={'status': 'ok', ip: {'detections': detections,
                                   'network': {'type': 'Residential'}}})

    def post(self, action, **options):
        reply = self.server.client.post(API, json=dict(action=action, **options))
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        for marker in (EXIT, OTHER, 'private.invalid', str(self.home)):
            self.assertNotIn(marker, reply.text)
        return reply.json()

    def token(self):
        return self.post('risk-page', page=0)['items'][0]['token']

    def test_self_requires_explicit_consent_and_no_arbitrary_ip_or_url(self):
        self.assertFalse(self.post('risk-self', consent=1)['ok'])
        self.assertFalse(self.post('risk-self', consent=True, ip=EXIT)['ok'])
        self.assertFalse(self.post('risk-exit', consent=True, token='made-up')['ok'])
        self.assertFalse(self.post('risk-self', consent=True, url='https://private.invalid')['ok'])
        self.assertEqual(self.calls, [])
        self.answers.append(self.reply('2600:abcd:0:0:0:0:0:150', proxy=True, compromised=True))
        result = self.post('risk-self', consent=True)
        self.assertEqual(result, dict(ok=True, finding='flagged', family=6, paused=False))
        self.assertEqual(self.calls[0][:2], (exit_screen._ECHO, 'GET'))
        self.assertEqual(parse_qs(self.calls[1][2].decode()), {'ips':[OTHER]})
        self.assertFalse(exit_screen.for_folder(self.home).snapshot())

    def test_expired_replaced_or_replayed_ticket_sends_nothing(self):
        proxy = 'http://192.0.2.1:8080'
        self.publish([(proxy, EXIT)])
        stale = self.token()
        self.tick += 61
        self.assertFalse(self.post('risk-exit', consent=True, token=stale)['ok'])
        token = self.token()
        self.publish([(proxy, OTHER)])
        self.assertFalse(self.post('risk-exit', consent=True, token=token)['ok'])
        self.assertEqual(self.calls, [])
        self.answers.append(self.reply(OTHER, proxy=False, compromised=False))
        token = self.token()
        self.assertEqual(self.post('risk-exit', consent=True, token=token)['finding'], 'clear')
        self.assertFalse(self.post('risk-exit', consent=True, token=token)['ok'])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(parse_qs(self.calls[0][2].decode()), {'ips':[OTHER]})

    def test_local_lookup_allowance_and_one_review_at_a_time(self):
        screen = exit_screen.for_folder(self.home)
        with screen._review:
            self.assertEqual(self.post('risk-self', consent=True), dict(ok=False, code='busy'))
        screen._attempts.extend([self.tick] * 100)
        self.assertEqual(self.post('risk-self', consent=True), dict(ok=False, code='quota'))
        self.assertEqual(self.calls, [])
        self.tick += 86400
        self.answers.append(self.reply(OTHER, proxy=False, compromised=False))
        self.assertEqual(self.post('risk-self', consent=True)['finding'], 'clear')
        self.assertEqual(len(screen._attempts), 1)

    def test_limit_mismatch_malformed_and_partial_reports_never_certify_safety(self):
        proxy = 'http://192.0.2.1:8080'
        self.publish([(proxy, EXIT)])
        for response, code in (
                (httpx.Response(429), 'quota'),
                (self.reply(OTHER, proxy=True, compromised=True), 'unavailable'),
                (self.reply(proxy=1, compromised=True), 'unavailable'),
                (httpx.Response(302, headers={'Location': 'https://private.invalid'}), 'unavailable'),
                (httpx.Response(200, content=b'x' * 65537), 'unavailable'),
                (httpx.Response(200, content=b'{"status":"ok","status":"ok"}'), 'unavailable')):
            self.answers.append(response)
            self.assertEqual(self.post('risk-exit', consent=True, token=self.token()), dict(ok=False, code=code))
        for marks, finding in (({}, 'unknown'), ({'proxy': True}, 'proxy'),
                               ({'compromised': True}, 'compromised')):
            self.answers.append(self.reply(**marks))
            result = self.post('risk-exit', consent=True, token=self.token())
            self.assertEqual((result['finding'], result['paused']), (finding, False))
        self.assertEqual(len(self.calls), 9)

    def test_one_hour_hold_all_published_rows_with_same_exit_only(self):
        a, b = self.upstream(b'a'), self.upstream(b'b')
        self.publish([(a, EXIT), (b, EXIT)])
        listener = self.enterContext(closing(gateway.Background(self.home, port=0)))
        manager = self.enterContext(closing(group_ports.GroupPorts(self.home)))
        group, = manager.action(dict(action='save', name='Lab', port=ports.free_port(), country='DE'))['groups']
        manager.action(dict(action='start', id=group['id']))
        pool = listener.gateway.pool
        pool.bind_session('strict', a)
        self.assertCountEqual(pool.matching(dict(countries=('DE',))), [a, b])
        for number in (listener.port, group['port']):
            self.assertIn(b' 200 ', self.request(number))
        self.answers.append(self.reply(proxy=True, compromised=True))
        self.assertTrue(self.post('risk-exit', consent=True, token=self.token())['paused'])
        self.assertTrue(all(i['paused'] for i in self.post('risk-page', page=0)['items']))
        self.assertFalse(pool.allowed(a))
        self.assertIsNone(pool.reserve(session='strict', sticky='strict'))
        self.assertEqual(pool.matching(dict(countries=('DE',))), [])
        self.assertIsNone(pool.row_for(b))
        self.assertFalse(exit_screen.for_folder(self.home / 'elsewhere').snapshot())
        for number in (listener.port, group['port']):
            self.assertIn(b' 502 ', self.request(number))
        self.answers.append(httpx.Response(503))
        self.assertFalse(self.post('risk-exit', consent=True, token=self.token())['ok'])
        self.publish([(a, OTHER), (b, EXIT)])
        self.assertEqual(pool.refresh(), [a])
        self.assertEqual(gateway.Pool(self.home).refresh(), [a])
        self.tick += 3600
        self.assertCountEqual(pool.refresh(), [a, b])
        self.assertEqual(len(self.calls), 2)

    def test_exclude_unmeasured_and_nonpublic_addresses_before_paging(self):
        addresses = [(f'http://192.0.2.1:{7000+i}', None if i < 50 else EXIT) for i in range(90)]
        self.publish(addresses)
        first = self.post('risk-page', page=0)
        self.assertEqual(len(first['items']), 32)
        second = self.post('risk-page', page=first['next'])
        self.assertEqual(len(second['items']), 8)
        self.assertIsNone(second['next'])
        self.assertFalse(self.post('risk-exit', consent=True, token=first['items'][0]['token'])['ok'])
        self.assertEqual(self.calls, [])
        for bad in ('127.0.0.1', '224.0.0.1', '169.254.169.254', '::ffff:127.0.0.1', '::1', '192.0.2.1', 'host'):
            self.assertIsNone(exit_screen._ip(bad))

    def test_sleep_ends_a_pause_and_does_not_refuse_the_next_one(self):
        # On a Mac and on Linux the monotonic clock stands still while the computer sleeps.
        wall, tick = 1_700_000_000.0, 100.0
        cache = exit_pauses.Cache(self.home)
        with patch.object(exit_pauses.time, 'time', side_effect=lambda: wall):
            cache.pause_many(['1.1.1.1'], lambda: tick)
            self.assertIn('1.1.1.1', cache.blocked)
            wall, tick = wall + 7200, tick + 5
            cache.pause_many(['2.2.2.2'], lambda: tick)
            self.assertIn('2.2.2.2', cache.blocked)
            self.assertNotIn('1.1.1.1', cache.blocked)
            # A clock set back neither ends the hour nor starts it again.
            wall -= 3600
            cache.refresh(lambda: tick)
            self.assertIn('2.2.2.2', cache.blocked)
            tick += 3600
            cache.refresh(lambda: tick)
            self.assertNotIn('2.2.2.2', cache.blocked)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_cancel_self_and_measurement_on_private_desktop(self):
        from playwright.sync_api import expect, sync_playwright
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True,
                 args=['--disable-background-networking', '--disable-sync', '--disable-component-update',
                       '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        ctx = self.enterContext(closing(browser.new_context(locale='en-US', service_workers='block')))
        base = f'http://127.0.0.1:{self.server.server.server_port}/'
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        self.publish([('http://192.0.2.2:8080', EXIT)])
        page = ctx.new_page()
        page.goto(base + '#gateway')
        card = page.locator('#exit-screen')
        me = card.get_by_role('button', name='Check my IP')
        page.once('dialog', lambda d: d.dismiss())
        me.click()
        self.assertEqual(self.calls, [])
        page.on('dialog', lambda d: d.accept())
        self.answers.extend((self.reply(OTHER, proxy=True, compromised=False),
                             self.reply(proxy=True, compromised=True)))
        me.click()
        expect(card).to_contain_text('Proxy use reported')
        card.get_by_role('button', name='Show measured exits').click()
        card.get_by_role('button', name='Check selected exit').click()
        expect(card).to_contain_text('Paused in the public gateway and group ports')
        expect(card).not_to_contain_text(EXIT)
        self.assertEqual(len(self.calls), 3)
