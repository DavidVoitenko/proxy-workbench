"""Opt-in Desk check. Only the local GUI and a disposable group listen on sockets."""
import gzip
from http.client import HTTPMessage
import os
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from proxy_workbench.sites import connection_review
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.vpn import observe as vpn_observe
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_ports import free_port
from tests.support.web_support import ServerFixture


# Public-shaped literals for the real observer parser. Never resolved or dialed.
HOST = 'review.example.org'
ORIGIN = 'https://' + HOST
EXIT = '45.67.89.101'
DIRECT = '2600:abcd::150'
RESOLVER = '45.67.89.102'


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ConnectionReviewBrowser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        write_export(home, ['http://127.0.0.1:8080'])
        database = geoip.default_path(home)
        database.parent.mkdir()
        database.write_bytes(gzip.compress(f'{EXIT},{EXIT},GB\n'.encode()))
        server = ServerFixture(home)
        self.addCleanup(server.close)
        self.client = server.client
        self.port = free_port()
        group = self.client.post('/api/group-ports', json=dict(action='save', name='Lab', port=self.port))
        self.group = group.json()['groups'][0]['id']
        self.group_action('start')
        self.base = f'http://127.0.0.1:{server.server.server_port}/'
        self.calls, self.failures = [], []
        self.addCleanup(self.assertEqual, self.failures, [])
        self.sources = [[RESOLVER], [RESOLVER]]
        self.reader = Mock(side_effect=lambda name: self.sources.pop(0))
        self.missing_echo = False
        self.handler = vpn_observe.observer_handler(ORIGIN, dns_sources=self.reader, desktop_review=True)
        self.enterContext(patch.object(connection_review, '_get', self.port_get))
        self.resolve = self.enterContext(patch.object(vpn_observe, '_resolve', return_value={'ipv6': DIRECT}))
        self.direct = self.enterContext(patch.object(vpn_observe, '_request', return_value=(DIRECT, [])))
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-GB', timezone_id='Europe/London')
        self.addCleanup(context.close)
        context.route('**/*', self.route)
        # No ICE collection on this machine, including in child frames.
        context.add_init_script("""
            window.RTCPeerConnection = class {
                createDataChannel() {}
                async createOffer() { return {}; }
                setLocalDescription() {
                    this.onicecandidate({candidate:{type:'host', address:'%s'}});
                    if (window.syntheticPartial)
                        this.onicecandidate({candidate:{type:'host', address:'opaque.local'}});
                    if (window.syntheticExtra)
                        this.onicecandidate({candidate:{type:'host', address:'%s'}});
                    this.onicecandidate({candidate:null});
                }
                close() {}
            };
        """ % (EXIT, DIRECT))
        self.page = context.new_page()
        self.page.set_default_timeout(20000)
        self.page.on('pageerror', lambda error: self.failures.append(error.message[:160]))
        self.page.on('response', lambda r: self.failures.append((urlsplit(r.url).path, r.status))
                     if r.status >= 400 else None)
        self.page.goto(self.base + '#sources')
        self.page.locator('button.nav[data-tab=gateway]').click()
        self.panel = self.page.locator('#connection-review')
        self.open()
        checks = self.panel.get_by_role('checkbox')
        self.dns, self.ipv6, self.consent = (checks.nth(i) for i in range(3))
        self.run_once = self.button('Run once')
        self.select = self.panel.get_by_role('combobox')
        self.url = self.panel.locator('input[type=url]')
        self.owner = self.panel.locator('input[type=text]')
        self.select.select_option(label=f'Lab · 127.0.0.1:{self.port}')
        self.url.fill(ORIGIN)
        self.owner.fill(HOST)

    def group_action(self, action):
        self.client.post('/api/group-ports', json=dict(action=action, id=self.group)).raise_for_status()

    def observe(self, target, peer, browser=False):
        """Run the shipped observer with synthetic TLS and peer metadata, entirely in memory."""
        url = urlsplit(target)
        handler = self.handler.__new__(self.handler)
        handler.connection = Mock(spec=ssl.SSLSocket)
        handler.client_address = (peer, 1234)
        handler.path = url.path or '/'
        handler.headers = HTTPMessage()
        handler.headers['Host'] = url.netloc
        if browser:
            handler.headers['Origin'] = 'null'
        handler._reply = Mock()
        handler.do_GET()
        self.assertEqual(handler._reply.call_args.args[0], 200)
        return handler._reply.call_args.args[1]

    async def port_get(self, port, target, verify, limit):
        verify()
        self.calls.append(('port', port, target))
        if self.missing_echo:
            raise TimeoutError
        return self.observe(target, EXIT)

    def route(self, route):
        request = route.request
        if request.url.startswith(self.base):
            return route.continue_()
        url = urlsplit(request.url)
        if (url.scheme != 'https' or not url.netloc.endswith('.' + HOST)
                or request.method != 'GET' or request.headers.get('origin') != 'null'
                or 'referer' in request.headers or 'cookie' in request.headers):
            self.failures.append('unexpected browser request')
            return route.abort()
        ipv6 = url.hostname == 'v6.' + HOST
        self.calls.append(('v6' if ipv6 else 'dns', None, request.url))
        body = self.observe(request.url, DIRECT if ipv6 else EXIT, browser=True)
        route.fulfill(status=200, body=body, content_type='application/json',
                      headers={'Access-Control-Allow-Origin': 'null'})

    def button(self, name):
        return self.panel.get_by_role('button', name=name, exact=True)

    def open(self):
        self.button('Check setup').click()
        self.panel.get_by_role('combobox').wait_for()

    def capture(self, message='One observation.'):
        from playwright.sync_api import expect
        self.consent.check()
        self.run_once.click()
        expect(self.panel.get_by_role('status')).to_contain_text(message, timeout=15000)
        expect(self.run_once).to_be_disabled()
        for checkbox in (self.dns, self.ipv6, self.consent):
            expect(checkbox).not_to_be_checked()
        expect(self.panel.locator('iframe')).to_have_count(0)

    def test_check_setup(self):
        from playwright.sync_api import expect
        expect(self.panel).to_contain_text('Clients supplied an IP in 0 of 0 destinations')
        expect(self.run_once).to_be_disabled()
        self.dns.check()
        self.consent.check()
        self.ipv6.check()
        expect(self.run_once).to_be_disabled()
        self.consent.check()
        self.url.fill(ORIGIN + '/')
        for checkbox in (self.dns, self.ipv6, self.consent):
            expect(checkbox).not_to_be_checked()
        self.owner.fill('other.example.org')
        self.dns.check()
        self.ipv6.check()
        self.capture('Check the HTTPS URL and repeat its hostname')
        self.assertEqual(self.calls, [])
        self.resolve.assert_not_called()
        self.owner.fill(HOST)
        self.dns.check()
        self.ipv6.check()
        self.capture()
        expect(self.panel).to_contain_text('Time zone · Europe/London · Matches')
        expect(self.panel).to_contain_text('Tab language and country reference · en-GB / en-GB · Matches')
        expect(self.panel).to_contain_text('The visible public address matches the exit IP')
        expect(self.panel).to_contain_text('The same sources queried both names')
        expect(self.panel).to_contain_text('This tab used the same IPv6 source as the direct request')
        self.assertCountEqual([c[0] for c in self.calls], ['port', 'dns', 'v6'])
        self.assertEqual(self.calls[0][1], self.port)
        names = [c.args[0] for c in self.reader.call_args_list]
        self.assertEqual(len(set(names)), 2)
        self.direct.assert_called_once_with(ORIGIN, HOST, 443, 'ipv6', DIRECT, None)
        for literal in (EXIT, DIRECT, RESOLVER):
            expect(self.panel).not_to_contain_text(literal)

        # A partial response must not reuse either comparison from the last run.
        self.sources = [[RESOLVER], None]
        self.resolve.return_value = {}
        self.dns.check()
        self.ipv6.check()
        self.capture()
        expect(self.panel).to_contain_text('Comparison incomplete. Check wildcard DNS')
        expect(self.panel).to_contain_text('Comparison incomplete. Check the AAAA records')
        expect(self.panel).not_to_contain_text('The same sources queried both names')
        expect(self.panel).not_to_contain_text('same IPv6 source as the direct request')
        self.direct.assert_called_once()

        # Without another opt-in, only the ordinary port echo may run.
        self.calls.clear()
        self.page.evaluate('window.syntheticPartial = true')
        self.capture()
        self.assertEqual(self.calls, [('port', self.port, ORIGIN + '/')])
        self.assertEqual(self.resolve.call_count, 2)
        expect(self.panel).to_contain_text('No direct probe was made')
        expect(self.panel).to_contain_text('Insufficient observations · IPv4 1 · IPv6 0')
        expect(self.panel).to_contain_text('Some candidates could not be compared')
        expect(self.panel).not_to_contain_text('The visible public address matches the exit IP')

        # A hidden candidate must not erase a visible additional address either.
        self.page.evaluate('window.syntheticExtra = true')
        self.sources = [[RESOLVER], ['45.67.89.103']]
        self.dns.check()
        self.capture()
        expect(self.panel).to_contain_text('The sources differ.')
        expect(self.panel).to_contain_text('The exit IP and other public addresses are visible')
        expect(self.panel).not_to_contain_text('IPv6 paths')
        self.assertEqual(self.resolve.call_count, 2)

        self.calls.clear()
        self.missing_echo = True
        self.ipv6.check()
        self.capture()
        self.assertEqual([c[0] for c in self.calls], ['port', 'v6'])
        expect(self.panel).to_contain_text('Could not confirm an exit')
        expect(self.panel).to_contain_text('Observed, port exit unconfirmed')
        expect(self.panel).not_to_contain_text('DNS at your authoritative server')
        expect(self.panel).not_to_contain_text('Source matches the port exit')
        self.button('Close and clear').click()
        self.open()
        expect(self.owner).to_have_value('')
        expect(self.url).to_have_value('')
        expect(self.select).to_have_value('')
        expect(self.panel).not_to_contain_text('Observed, port exit unconfirmed')

    def test_stopped_group_clears_stale_counters_and_selection(self):
        from playwright.sync_api import expect
        self.group_action('stop')
        self.group_action('start')
        self.dns.check()
        self.ipv6.check()
        self.capture('The port stopped or changed.')
        expect(self.select).to_have_value('')
        expect(self.panel).not_to_contain_text('Clients supplied an IP')
        self.consent.check()
        expect(self.run_once).to_be_disabled()
        self.assertEqual(self.calls, [])
        self.resolve.assert_not_called()
        self.button('Refresh ports').click()
        self.select.select_option(label=f'Lab · 127.0.0.1:{self.port}')
        expect(self.panel).to_contain_text('Clients supplied an IP')
        expect(self.consent).not_to_be_checked()
        expect(self.owner).to_have_value('')
        self.dns.check()
        self.page.locator('button.nav[data-tab=sources]').click()
        self.page.locator('button.nav[data-tab=gateway]').click()
        self.open()
        expect(self.dns).not_to_be_checked()
        expect(self.select).to_have_value('')
