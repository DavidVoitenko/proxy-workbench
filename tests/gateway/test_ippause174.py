"""One private Desktop decision for a page of synthetic PX10 observations."""
from contextlib import closing, contextmanager
import ipaddress
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.gateway import exit_pauses, exit_screen, group_ports
from tests.gateway import test_exitscreen208 as checks, test_exitscreen220 as remote
from tests.gateway import test_group_ports as ports, test_ip154 as single
from tests.support import web_support


FIRST, SECOND, THIRD = checks.EXIT, '45.67.89.102', '45.67.89.103'
MAPPED = '::ffff:' + FIRST


def record(ip, kind='RES', days=4, threat='BOTNET'):
    number = int(ipaddress.IPv4Address(ip))
    return f'{number},{number},{kind},,,,,,,,,,{days},{threat}\n'.encode()


def rows(*ips):
    return [(f'http://192.0.2.1:{8000+i}', ip) for i, ip in enumerate(ips)]


class PagePause(unittest.TestCase):
    response = checks.ScreenTests.response
    upstream = checks.ScreenTests.upstream
    request = checks.ScreenTests.request
    post = checks.ScreenTests.post
    publish = checks.ScreenTests.publish
    listeners = remote.OtherProcess.listeners
    install = single.LocalReview.install

    def setUp(self):
        checks.ScreenTests.setUp(self)
        self.raw = record(FIRST) + record(SECOND, 'WEB', 255) + record(THIRD, 'TOR', 1)
        self.install(self.raw)
        self.active = self.home / '.exit-pauses' / 'active'
        self.addCleanup(self.assertEqual, self.calls, [])

    def page(self, page=0):
        result = self.post('risk-page', page=page)
        for marker in (SECOND, THIRD, self.home.joinpath('ip2proxy-px10.sha256').read_text()):
            self.assertNotIn(marker, str(result))
        return result

    def confirm(self, token, consent=True, **extra):
        return self.post('risk-pause-page', token=token, consent=consent, **extra)

    def test_exact_page_scope_no_raw_input_and_no_implicit_or_replayed_consent(self):
        ips = [f'45.67.89.{i}' for i in range(101, 134)]
        self.install(b''.join(record(ip, 'PUB') for ip in ips))
        self.publish(rows(*ips, MAPPED))
        first = self.page()
        batch = first['batch']
        self.assertEqual(batch['groups'], [[i] for i in range(1, 33)])
        self.assertEqual(batch['affected'], 33)
        self.assertEqual(self.page(first['next'])['batch']['groups'], [[33], [34]])
        self.assertFalse(self.confirm(batch['token'])['ok'])
        first = self.page()
        token = first['batch']['token']
        item = first['items'][0]['token']
        for consent in (1, False, 'yes', None):
            self.assertFalse(self.confirm(token, consent)['ok'])
        self.assertFalse(self.confirm(token, ips=[FIRST])['ok'])
        self.assertFalse(self.confirm(item)['ok'])
        self.assertFalse(self.post('risk-pause', token=token, consent=True)['ok'])
        self.assertFalse(self.post('risk-exit', token=token, consent=True)['ok'])
        self.assertFalse(self.active.parent.exists())
        with patch.object(exit_pauses, '_save', wraps=exit_pauses._save) as save:
            self.assertEqual(self.confirm(token), dict(ok=True, manual=True, paused=True, exits=32))
            save.assert_called_once()
        self.assertFalse(self.confirm(token)['ok'])
        self.assertFalse(self.post('risk-exit', token=item, consent=True)['ok'])
        result = self.page(first['next'])
        self.assertNotIn('batch', result)
        self.assertFalse(result['items'][0]['paused'])
        self.assertTrue(result['items'][1]['manual'])
        self.assertEqual(self.active.read_bytes(), self.active.with_name('backup').read_bytes())
        snapshot = exit_screen.Screen(self.home).snapshot()
        self.assertEqual(len(snapshot.manual_fingerprints), 32)
        for ip in ips[:32]:
            self.assertTrue(snapshot.manual(ip))
            self.assertNotIn(ip.encode(), self.active.read_bytes())
        self.assertNotIn(ips[32], snapshot)

    def test_only_eligible_rows_and_no_renewal_of_an_existing_pause(self):
        rejected = [('VPN', 1, 'BOTNET'), ('DCH', 1, 'BOTNET'), ('PUB', 0, 'BOTNET'),
                    ('PUB', 256, 'BOTNET'), ('TOR', '', 'BOTNET'), ('RES', 1, 'NOTBOTNET')]
        ips = [f'45.67.89.{104+i}' for i in range(len(rejected))]
        self.install(self.raw + b''.join(record(ip, *r) for ip, r in zip(ips, rejected)))
        self.publish(rows(FIRST, SECOND, MAPPED, THIRD, *ips, checks.OTHER))
        exit_screen.Screen(self.home)._pause(SECOND)
        self.tick += 100
        batch = self.page()['batch']
        self.assertEqual(batch['groups'], [[1, 3], [4]])
        self.assertEqual(batch['affected'], 3)
        self.assertEqual(self.confirm(batch['token'])['exits'], 2)
        self.tick += 3500
        state = exit_screen.Screen(self.home).snapshot()
        self.assertEqual(len(state.fingerprints), 2)
        self.assertNotIn(SECOND, state)
        self.assertTrue(state.manual(FIRST))
        self.assertTrue(state.manual(THIRD))

    def test_no_partial_pause_on_writer_conflict_or_insufficient_capacity(self):
        self.publish(rows(FIRST, SECOND, THIRD))
        token = self.page()['batch']['token']
        exit_screen.Screen(self.home)._pause(THIRD)
        original = self.active.read_bytes()
        self.assertFalse(self.confirm(token)['ok'])
        self.assertEqual(self.active.read_bytes(), original)
        batch = self.page()['batch']
        with patch.object(exit_pauses, '_LIMIT', 4):
            self.assertFalse(self.confirm(batch['token'])['ok'])
        self.assertEqual(self.active.read_bytes(), original)
        self.assertFalse(self.confirm(batch['token'])['ok'])
        self.assertEqual(len(exit_screen.Screen(self.home).snapshot().fingerprints), 1)

    def test_interrupted_second_copy_preserves_one_complete_unacknowledged_group(self):
        self.publish(rows(FIRST, SECOND, MAPPED))
        batch = self.page()['batch']
        publish = exit_pauses._publish

        def interrupted(path, *args):
            if path.name == 'active':
                raise OSError
            publish(path, *args)

        with patch.object(exit_pauses, '_publish', interrupted):
            self.assertFalse(self.confirm(batch['token'])['ok'])
        self.assertFalse(self.active.exists())
        self.tick += 3599
        recovered = exit_screen.Screen(self.home).snapshot()
        self.assertTrue(recovered.manual(FIRST))
        self.assertTrue(recovered.manual(SECOND))
        self.assertEqual(self.active.read_bytes(), self.active.with_name('backup').read_bytes())
        self.tick += 1
        self.assertFalse(exit_screen.Screen(self.home).snapshot())

    def test_recheck_the_file_pin_publication_and_time_under_the_writer_lock(self):
        records = rows(FIRST, SECOND)
        self.publish(records)
        writer = exit_pauses._writer

        @contextmanager
        def delayed(*args):
            with writer(*args):
                change()
                yield

        replacement = self.home / 'replacement.csv'
        replacement.write_bytes(self.raw)
        for change in (lambda: replacement.replace(self.home / 'ip2proxy-px10.csv'),
                       lambda: self.install(self.raw.replace(b'RES', b'PUB')),
                       lambda: self.home.joinpath('ip2proxy-px10.sha256').write_text('0' * 64),
                       lambda: self.publish(records),
                       lambda: setattr(self, 'tick', self.tick + 60)):
            self.install(self.raw)
            token = self.page()['batch']['token']
            with patch.object(exit_pauses, '_writer', delayed):
                self.assertFalse(self.confirm(token)['ok'])
            self.assertFalse(self.active.exists())
            self.assertFalse(self.active.with_name('backup').exists())

    def test_expiry_of_an_unmarked_row_invalidates_the_page(self):
        now = 1800000000
        records = [dict(web_support.measurement(proxy, now=now, country='DE', age=age), exit_ip=ip)
                   for (proxy, ip), age in zip(rows(checks.OTHER, FIRST, SECOND), [899, 60, 60])]
        web_support.publish_generation(self.home, records, web_support.profile_id(), now=now,
                                       extra=dict(scope_digest='a' * 64))
        with patch.object(api, 'time', SimpleNamespace(time=lambda: now)):
            token = self.page()['batch']['token']
            now += 2
            self.assertFalse(self.confirm(token)['ok'])
            self.assertFalse(self.active.parent.exists())
            self.assertEqual(self.page()['batch']['groups'], [[1], [2]])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_preview_cancel_confirm_listener_refresh_and_restart(self):
        from playwright.sync_api import expect, sync_playwright
        records = [(self.upstream(bytes([i])), ip) for i, ip in enumerate((FIRST, MAPPED, SECOND))]
        self.publish(records)
        with closing(group_ports.GroupPorts(self.home)) as groups:
            groups.action(dict(action='save', name='Lab', port=ports.free_port(), country='DE'))
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True,
                 args=['--disable-background-networking', '--disable-sync', '--disable-component-update',
                       '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        ctx = self.enterContext(closing(browser.new_context(locale='en-US', service_workers='block')))
        base = f'http://127.0.0.1:{self.server.server.server_port}/'
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        page = ctx.new_page()
        page.goto(base + '#gateway')
        card = page.locator('#exit-screen')
        show = card.get_by_role('button', name='Show measured exits')
        show.click()
        preview = card.locator('details')
        expect(preview).to_contain_text('Marked rows on this page · 3. Distinct exits · 2.')
        preview.locator('summary').click()
        expect(preview.locator('li')).to_have_count(2)
        for proxy, ip in records:
            expect(preview.locator('li').nth(int(ip == SECOND))).to_contain_text(proxy)
            expect(card).not_to_contain_text(ip)
        expect(preview).to_contain_text('BOTNET')
        expect(preview).to_contain_text('Last seen relative to the snapshot (days) · 255')
        pause = preview.get_by_role('button', name='Pause marked exits offline for 1 hour')
        page.once('dialog', lambda d: d.dismiss())
        pause.click()
        self.assertFalse(self.active.parent.exists())
        questions = []

        def accept(dialog):
            questions.append(dialog.message)
            dialog.accept()

        page.on('dialog', accept)
        with self.listeners() as listeners:
            for port in listeners:
                self.assertIn(b' 200 ', self.request(port))
            pause.click()
            expect(card).to_contain_text('Manual pause based on PX10')
            expect(preview).to_have_count(0)
            self.assertIn('Distinct exits · 2', questions[0])
            self.assertIn('No address is sent', questions[0])
            self.assertNotIn(FIRST, questions[0])
            for port in listeners:
                self.request(port, '/status')
                self.assertIn(b' 502 ', self.request(port))
        self.assertFalse(exit_screen.for_folder(self.home)._attempts)
        show.click()
        expect(card.locator('option')).to_have_count(3)
        expect(preview).to_have_count(0)
        self.tick += 3599
        with self.listeners() as (common, group):
            self.assertIsNone(group)
            self.assertIn(b' 502 ', self.request(common))
        self.tick += 1
        with self.listeners() as listeners:
            for port in listeners:
                self.assertIn(b' 200 ', self.request(port))
