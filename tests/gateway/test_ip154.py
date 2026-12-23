"""Desktop to gateway, with a pinned historical PX10 sample and no external network."""
from collections import Counter
from contextlib import closing, contextmanager
import csv
import hashlib
import io
import ipaddress
import os
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import exit_pauses, exit_screen, server as gateway, group_ports
from tests.gateway import test_exitscreen208 as checks, test_exitscreen220 as remote
from tests.gateway import test_group_ports as ports, test_ipproof216 as px


class LocalReview(unittest.TestCase):
    setUp = checks.ScreenTests.setUp
    publish = checks.ScreenTests.publish
    response = checks.ScreenTests.response
    reply = checks.ScreenTests.reply
    upstream = checks.ScreenTests.upstream
    request = checks.ScreenTests.request
    post = checks.ScreenTests.post
    token = checks.ScreenTests.token
    listeners = remote.OtherProcess.listeners

    def install(self, raw):
        self.home.joinpath('ip2proxy-px10.csv').write_bytes(raw)
        self.home.joinpath('ip2proxy-px10.sha256').write_text(hashlib.sha256(raw).hexdigest())

    def sample(self):
        raw = (Path(px.SAMPLES) / 'ip2proxy-px10-sample.ipv4.csv').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), px.CSV)
        self.install(raw)
        # Independent, linear reference over all rows carrying the threat label.
        rows = list(csv.reader(io.StringIO(raw.decode('utf-8'))))
        self.assertEqual(len(rows), 19538)
        return [(str(ipaddress.IPv4Address(int(r[0]))), r[2], int(r[12])) for r in rows
                if 'BOTNET' in r[13].split('/')]

    def pause(self, token, **extra):
        return self.post('risk-pause', consent=True, token=token, **extra)

    def test_self_review_shows_disagreement_but_never_pauses_a_matching_exit(self):
        self.publish([(self.upstream(b'test'), checks.EXIT)])
        number = int(ipaddress.IPv4Address(checks.EXIT))
        self.install(f'{number},{number},RES,,,,,,,,,,6,BOTNET\n'.encode())
        # The in-memory echo and reports both refer to the synthetic exit.
        with patch.object(checks, 'OTHER', checks.EXIT):
            self.answers.append(self.reply(proxy=False, compromised=False))
            result = self.post('risk-self', consent=True)
            self.assertTrue(result['conflict'])
            self.assertEqual(result['finding'], 'unknown')
            self.assertFalse(result['paused'])
            self.answers.append(self.reply(proxy=True, compromised=True))
            result = self.post('risk-self', consent=True)
            self.assertEqual(result['finding'], 'flagged')
            self.assertTrue(result['local']['botnet'])
            self.assertFalse(result['paused'])
        self.assertFalse((self.home / '.exit-pauses').exists())
        self.assertFalse(self.post('risk-page', page=0)['items'][0]['paused'])

    def test_expiry_or_file_change_while_waiting_for_writer_cannot_pause(self):
        self.publish([(self.upstream(b'test'), checks.EXIT)])
        number = int(ipaddress.IPv4Address(checks.EXIT))
        raw = f'{number},{number},RES,,,,,,,,,,6,BOTNET\n'.encode()
        writer = exit_pauses._writer

        @contextmanager
        def delayed(*args):
            with writer(*args):
                if expire:
                    self.tick += 60
                else:
                    self.install(raw.replace(b'RES', b'WEB'))
                yield

        for expire in (True, False):
            self.install(raw)
            token = self.token()
            with patch.object(exit_pauses, '_writer', delayed):
                self.assertFalse(self.pause(token)['ok'])
            self.assertFalse(exit_screen.Screen(self.home).snapshot())
            self.assertFalse((self.home / '.exit-pauses' / 'active').exists())
        self.assertFalse(self.calls)

    def test_other_writer_wins_and_online_renewal_updates_the_reason(self):
        self.publish([(self.upstream(b'test'), checks.EXIT)])
        number = int(ipaddress.IPv4Address(checks.EXIT))
        self.install(f'{number},{number},WEB,,,,,,,,,,2,BOTNET\n'.encode())
        token = self.token()
        other = exit_screen.Screen(self.home)
        other._pause(checks.EXIT)
        path = self.home / '.exit-pauses' / 'active'
        original = path.read_bytes()
        self.assertFalse(self.pause(token)['ok'])
        self.assertEqual(original, path.read_bytes())
        self.assertFalse(self.calls)
        self.tick += 3600
        self.assertTrue(self.pause(self.token())['manual'])
        self.assertTrue(other.snapshot().manual(checks.EXIT))
        self.tick += 100
        self.answers.append(self.reply(proxy=True, compromised=True))
        result = self.post('risk-exit', token=self.token(), consent=True)
        self.assertEqual(result['finding'], 'flagged')
        self.assertNotIn('manual', result)
        self.assertFalse(other.snapshot().manual(checks.EXIT))
        self.assertNotIn('manual', self.post('risk-page', page=0)['items'][0])
        self.tick += 3500
        self.assertIn(checks.EXIT, other.snapshot())
        self.tick += 100
        self.assertFalse(other.snapshot())

    def test_only_the_reviewed_file_and_measurement_can_be_confirmed_once(self):
        upstream = self.upstream(b'test')
        self.publish([(upstream, checks.EXIT)])
        number = int(ipaddress.IPv4Address(checks.EXIT))

        def install(kind='PUB', days='4', threat='BOTNET'):
            self.install(f'{number},{number},{kind},,,,,,,,,,{days},{threat}\n'.encode())

        for kwargs in (dict(kind='DCH'), dict(kind='VPN'), dict(days=''), dict(days='invalid'),
                       dict(days='0'), dict(threat='-'), dict(threat='NOTBOTNET')):
            install(**kwargs)
            row, = self.post('risk-page', page=0)['items']
            self.assertNotIn('can_pause', row)
            self.assertFalse(self.pause(row['token'])['ok'])
        install()
        token = self.token()
        self.assertFalse(self.post('risk-pause', consent=1, token=token)['ok'])
        self.assertFalse(self.pause(token, ip='invalid')['ok'])
        install(days='2')
        self.assertFalse(self.pause(token)['ok'])
        token = self.token()
        self.home.joinpath('ip2proxy-px10.csv').write_bytes(b'changed')
        self.assertFalse(self.pause(token)['ok'])
        install()
        token = self.token()
        self.tick += 60
        self.assertFalse(self.pause(token)['ok'])
        token = self.token()
        self.publish([(upstream, checks.EXIT)])
        self.assertFalse(self.pause(token)['ok'])
        self.assertFalse((self.home / '.exit-pauses').exists())
        token = self.token()
        self.assertTrue(self.pause(token)['manual'])
        self.assertFalse(self.pause(token)['ok'])
        self.assertFalse(self.pause(self.token())['ok'])
        self.assertFalse(self.calls)

    @unittest.skipUnless(px.SAMPLES, 'set PWB_TEST_IP2PROXY to the pinned PX10 samples directory')
    def test_residential_sample_other_process_refresh_republication_and_restart(self):
        ip, = [ip for ip, kind, _ in self.sample() if kind == 'RES']
        direct, mapped = self.upstream(b'direct'), self.upstream(b'mapped')
        rows = [(direct, ip), (mapped, '::ffff:' + ip)]
        self.publish(rows)
        with closing(group_ports.GroupPorts(self.home)) as groups:
            groups.action(dict(action='save', name='Lab', port=ports.free_port(), country='DE'))
        with self.listeners() as listeners:
            for port in listeners:
                self.assertIn(b' 200 ', self.request(port))
            self.assertTrue(self.pause(self.token())['manual'])
            # Wait for the ordinary periodic refresh without forcing /status.
            deadline = time.monotonic() + 8
            for port in listeners:
                while b' 502 ' not in self.request(port):
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.1)
            # A new measurement on the same proxy must use its new IP.
            self.publish([(direct, checks.OTHER), rows[1]])
            for port in listeners:
                self.assertIn(b' 200 ', self.request(port, '/status'))
                for _ in range(2):
                    self.assertTrue(self.request(port).endswith(b'direct'))
            self.publish(rows)
            for port in listeners:
                self.assertIn(b' 200 ', self.request(port, '/status'))
                self.assertIn(b' 502 ', self.request(port))
        self.home.joinpath('ip2proxy-px10.sha256').unlink()
        self.tick += 3599
        self.publish(rows)
        with self.listeners() as (common, group):
            self.assertIsNone(group)
            self.assertIn(b' 502 ', self.request(common))
            for item in self.post('risk-page', page=0)['items']:
                self.assertTrue(item['manual'])
                self.assertNotIn('local', item)
        self.tick += 1
        with self.listeners() as listeners:
            for port in listeners:
                self.assertIn(b' 200 ', self.request(port))
        self.assertFalse(self.calls)

    @unittest.skipUnless(px.SAMPLES, 'set PWB_TEST_IP2PROXY to the pinned PX10 samples directory')
    def test_all_threat_labels_in_the_original_file(self):
        records = self.sample()
        self.assertEqual(Counter(kind for _, kind, _ in records),
                         dict(DCH=23, VPN=3, PUB=14, RES=1, TOR=1))
        self.publish([(f'http://192.0.2.1:{8000+i}', ip) for i, (ip, _, _) in enumerate(records)])
        first = self.post('risk-page', page=0)
        second = self.post('risk-page', page=first['next'])
        items = first['items'] + second['items']
        self.assertEqual(len(items), len(records))
        for row, (ip, kind, days) in zip(items, records):
            self.assertNotIn(ip, str(row))
            self.assertNotIn(px.CSV, str(row))
            self.assertFalse(row['paused'])
            if kind in ('PUB', 'RES', 'TOR'):
                self.assertEqual(row['local'], dict(signal=kind, days=days, botnet=True, sample=True))
                self.assertTrue(row['can_pause'])
            else:
                self.assertEqual(row['local'], dict(signal='none', sample=True))
                self.assertNotIn('can_pause', row)
        self.assertFalse(self.calls)
        self.assertFalse((self.home / '.exit-pauses').exists())

    @unittest.skipUnless(px.SAMPLES and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                         'opt-in Chrome with pinned PX10 samples')
    def test_sample_to_desktop_to_both_listeners_then_conflict_and_expiry(self):
        from playwright.sync_api import expect, sync_playwright
        records = self.sample()
        ip = next(ip for ip, kind, days in records if kind == 'PUB' and days == 30)
        upstream = self.upstream(b'test')
        self.publish([(upstream, ip), (self.upstream(b'mapped'), '::ffff:' + ip)])
        common = self.enterContext(closing(gateway.Background(self.home, port=0)))
        manager = self.enterContext(closing(group_ports.GroupPorts(self.home)))
        group, = manager.action(dict(action='save', name='Lab', port=ports.free_port(), country='DE'))['groups']
        manager.action(dict(action='start', id=group['id']))
        listeners = (common.port, group['port'])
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
        for text in ('IP2Proxy PX10', 'Publisher sample', 'Public proxy (PUB)', 'BOTNET',
                     'Last seen relative to the snapshot (days) · 30', 'current status unknown'):
            expect(card).to_contain_text(text)
        expect(card).not_to_contain_text(ip)
        pause = card.get_by_role('button', name='Pause offline for 1 hour')
        page.once('dialog', lambda d: d.dismiss())
        pause.click()
        self.assertFalse((self.home / '.exit-pauses').exists())
        for port in listeners:
            self.assertIn(b' 200 ', self.request(port))
        questions = []

        def accept(dialog):
            questions.append(dialog.message)
            dialog.accept()

        page.on('dialog', accept)
        pause.click()
        expect(card).to_contain_text('Manual pause based on PX10')
        self.assertIn('No address is sent', questions[0])
        self.assertNotIn(ip, questions[0])
        self.assertFalse(self.calls)
        self.assertFalse(exit_screen.for_folder(self.home)._attempts)
        state = exit_screen.Screen(self.home).snapshot()
        self.assertIn(ip, state)
        self.assertTrue(state.manual(ip))
        path = self.home / '.exit-pauses' / 'active'
        original = path.read_bytes()
        self.assertNotIn(ip.encode(), original)
        for port in listeners:
            self.assertIn(b' 502 ', self.request(port))
        self.tick += 3599
        show.click()
        expect(card.locator('select')).to_be_visible()
        expect(pause).not_to_be_visible()
        # Simulated contradictory online report. Never contact either provider.
        self.answers.append(self.reply(ip, proxy=False, compromised=False))
        card.get_by_role('button', name='Check selected exit').click()
        expect(card).to_contain_text('It differs from the local evidence')
        expect(card).to_contain_text('Manual pause based on PX10')
        expect(card).not_to_contain_text(ip)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(path.read_bytes(), original)
        for port in listeners:
            self.assertIn(b' 502 ', self.request(port))
        self.tick += 1
        for port in listeners:
            self.request(port, '/status')
            self.assertIn(b' 200 ', self.request(port))
        show.click()
        expect(pause).to_be_visible()
        expect(card).not_to_contain_text('Manual pause based on PX10')
        self.assertFalse(exit_screen.Screen(self.home).snapshot())
