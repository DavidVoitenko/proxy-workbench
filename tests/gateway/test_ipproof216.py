"""Read the vendor's original PX10 samples through Desktop, offline."""
from contextlib import closing
import csv
import hashlib
import ipaddress
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import exit_screen
from proxy_workbench.desktop.updates import version_notice
from tests.gateway import test_exitscreen208
from tests.support import web_support
from tests.support.offline_guard import offline_network


SAMPLES = os.environ.get('PWB_TEST_IP2PROXY')
CSV = '720e8e1419b84d6fc1b80c746f6d841b7588746895b0a467558cab6232bb2645'
CIDR = '345a796f17a8aeba5d44b86bfc437db3f21d9bd9e5b9f6b2c4df58251376380c'


class OfflineReview(unittest.TestCase):
    publish = test_exitscreen208.ScreenTests.publish
    post = test_exitscreen208.ScreenTests.post

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        self.sequence = 0
        self.pin = self.home / 'ip2proxy-px10.sha256'
        self.csv = self.pin.with_suffix('.csv')

    def page(self, addresses):
        self.publish([(f'http://192.0.2.1:{8000+i}', ip) for i, ip in enumerate(addresses)])
        reply = self.post('risk-page', page=0)
        self.assertEqual(len(reply['items']), len(addresses))
        self.assertFalse(any(row['paused'] for row in reply['items']))
        self.assertFalse(exit_screen.for_folder(self.home).snapshot())
        return reply['items']

    def install(self):
        raw = (Path(SAMPLES) / 'ip2proxy-px10-sample.ipv4.csv').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), CSV)
        self.csv.write_bytes(raw)
        self.pin.write_text(CSV + '\n')

    def test_absent_pin_bad_hash_and_damaged_csv_do_not_change_gateway(self):
        self.assertNotIn('local', self.page(['1.0.0.1'])[0])
        self.pin.write_text(CSV)
        self.csv.write_bytes(b'wrong format')
        for pin in (CSV, hashlib.sha256(self.csv.read_bytes()).hexdigest()):
            self.pin.write_text(pin)
            self.assertEqual(self.page(['1.0.0.1'])[0]['local'], {'signal':'error'})

    def test_digest_cache_never_shares_results_or_accepts_a_changed_file(self):
        from proxy_workbench.gateway import exit_ip2proxy
        raw = b'16777217,16777218,RES,' + b',' * 10 + b'BOTNET\n'
        self.csv.write_bytes(raw)
        self.pin.write_text(hashlib.sha256(raw).hexdigest())
        with (patch.object(exit_ip2proxy, '_cached', None),
              patch.object(exit_ip2proxy, '_build_index', wraps=exit_ip2proxy._build_index) as build):
            for address, expected in [('1.0.0.0', 'none'), ('1.0.0.1', 'RES'),
                                      ('1.0.0.2', 'RES'), ('1.0.0.3', 'none')]:
                self.assertEqual(self.page([address])[0]['local']['signal'], expected)
            self.assertEqual(build.call_count, 1)
            raw = raw.replace(b'RES', b'PUB')
            self.csv.write_bytes(raw)
            self.assertEqual(self.page(['1.0.0.1'])[0]['local']['signal'], 'error')
            self.pin.write_text(hashlib.sha256(raw).hexdigest())
            self.assertEqual(self.page(['1.0.0.1'])[0]['local']['signal'], 'PUB')
            self.assertEqual(build.call_count, 2)

    @unittest.skipUnless(SAMPLES, 'set PWB_TEST_IP2PROXY to the pinned PX10 samples directory')
    def test_official_ranges_against_separate_cidr_sample(self):
        self.install()
        cidr = Path(SAMPLES) / 'ip2proxy-px10-sample.ipv4.cidr.csv'
        self.assertEqual(hashlib.sha256(cidr.read_bytes()).hexdigest(), CIDR)
        with cidr.open(encoding='utf-8', newline='') as stream:
            # The samples cover different subsets. Only compare common /32s.
            singles = {row[0].split('/')[0]: row[1] for row in csv.reader(stream)
                       if row[0].endswith('/32') and row[1] in ('RES', 'PUB')}
        shared = {}
        with self.csv.open(encoding='utf-8', newline='') as stream:
            for row in csv.reader(stream):
                ip = str(ipaddress.IPv4Address(int(row[0])))
                if row[0] == row[1] and ip in singles:
                    shared[ip] = singles[ip]
        self.assertIn('RES', shared.values())
        self.assertIn('PUB', shared.values())
        rows = self.page(shared)
        for ip, row in zip(shared, rows):
            self.assertEqual(row['local']['signal'], shared[ip])
            self.assertNotIn(ip, str(row))
        # PX10 decimal file only. These are sample labels, never live claims.
        ips = ['88.213.223.96', '88.213.223.96', '1.0.0.255', '1.241.129.177',
               '104.218.62.219', '104.218.62.227', '104.218.62.228', '88.222.222.87',
               '2600:abcd::150']
        rows = self.page(ips)
        self.assertEqual([row['local']['signal'] for row in rows],
                         ['RES', 'RES', 'none', 'none', 'TOR', 'TOR', 'none', 'WEB', 'ipv6'])
        self.assertEqual([i for i, row in enumerate(rows) if row['local'].get('botnet')], [0, 1])
        self.pin.write_text('0' * 64)
        self.assertEqual(self.page(ips[:1])[0]['local'], {'signal': 'error'})
        self.csv.write_bytes(self.csv.read_bytes() + b'broken\n')
        self.pin.write_text(hashlib.sha256(self.csv.read_bytes()).hexdigest())
        self.assertEqual(self.page(ips[:1])[0]['local'], {'signal': 'error'})

    @unittest.skipUnless(SAMPLES and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                         'opt-in Chrome with pinned PX10 samples')
    def test_desktop_show_exits_offline(self):
        from playwright.sync_api import expect, sync_playwright
        self.install()
        ips = ['104.172.57.46', '88.213.223.96', '1.0.0.255']
        self.page(ips)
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
        card.get_by_role('button', name='Show measured exits').click()
        expect(card).to_contain_text('Residential proxy (RES)')
        expect(card).not_to_contain_text('BOTNET')
        card.locator('select').select_option(index=1)
        expect(card).to_contain_text('BOTNET')
        card.locator('select').select_option(index=2)
        expect(card).to_contain_text('No RES, PUB, WEB or TOR match')
        expect(card).not_to_contain_text('BOTNET')
        for ip in ips:
            expect(card).not_to_contain_text(ip)
