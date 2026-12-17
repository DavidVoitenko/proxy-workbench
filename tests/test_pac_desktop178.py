"""Private GUI PAC export with disposable listeners and synthetic destinations."""
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import version_notice
from tests import web_support
from tests.gateway_support import write_export
from tests.offline_guard import offline_network
from tests import test_group_network_lab as lab
from tests.test_group_ports import free_port


class DesktopPAC(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.via = []
        upstream = lab.GroupNetworkLabTests._start_upstream(self, b'group route', visits=self.via)
        write_export(self.home, [upstream])
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.port = free_port()
        self.key = self.post('save', name='Lab', port=self.port)['groups'][0]['id']
        self.access = dict(schema=1, rules=[dict(match='docs.example.test', action='allow')])
        self.post('policy-set', id=self.key, policy=self.access)
        self.post('start', id=self.key)

    def post(self, action, error=None, **fields):
        response = self.server.client.post('/api/group-ports', json=dict(action=action, **fields))
        self.assertEqual(response.status_code, 400 if error else 200, response.text[:200])
        if error:
            self.assertEqual(response.json()['code'], error)
            self.assertNotIn('example.test', response.text)
        return response.json()

    def test_preview_approvals_and_restart(self):
        rows = [dict(match='own.example.test', action='direct'),
                dict(match='printer.local', action='local-direct'),
                dict(match='*.example.test', action='group', group=self.key)]
        policy = json.dumps(dict(schema=1, rules=rows))
        fields = dict(id=self.key, target='hidden.example.test', policy=policy,
                      approved_group=[f'{self.key}:{self.port}'], approved_direct=['own.example.test'],
                      approved_local=['printer.local'])
        for key in ('group', 'direct', 'local'):
            self.post('pac-preview', key + '_approval_required', **dict(fields, **{'approved_' + key: []}))
        self.post('pac-preview', 'group_port_mismatch', **dict(fields, approved_group=[self.key + ':8']))
        self.post('pac-preview', 'invalid_target', **dict(fields, target='https://owner@docs.example.test/'))
        for source in (policy.replace('own.', '*.'), policy.replace('own.example.test', 'mail.google.com'),
                       policy.replace('printer.local', 'localhost'), policy.replace('printer.local', '10.0.0.0/8'),
                       policy.replace('"schema":', '"schema":1,"schema":'), policy + ' ' * 131072):
            self.post('pac-validate', 'invalid_client_policy', id=self.key, policy=source)
        self.assertEqual(self.post('pac-validate', id=self.key, policy=policy)['policy'], json.loads(policy))
        review = self.post('pac-preview', **fields)
        self.assertNotIn('pac', review)
        self.assertEqual(review['decision']['rule'], 3)
        self.assertEqual(review['decision']['group_policy']['action'], 'block')
        for target, reason in [('printer.local', 'approved_local'), ('other.test', 'default_block')]:
            decision = self.post('pac-preview', **dict(fields, target=target))['decision']
            self.assertEqual(decision['reason'], reason)
        fields.update(confirm=review['confirm'])
        self.post('pac-export', 'confirmation_mismatch', **dict(fields, confirm=None))
        self.post('pac-export', 'confirmation_mismatch', **dict(fields, policy=policy + ' '))
        self.post('pac-export', 'confirmation_mismatch', **dict(fields, target='docs.example.test'))
        self.post('pac-export', 'invalid_client_policy', **fields, out='/tmp/no.pac')
        content = self.post('pac-export', **fields)['pac']
        self.assertEqual(hashlib.sha256(content.encode()).hexdigest(), review['pac_sha256'])
        self.assertNotIn('; DIRECT', content)
        self.assertEqual(self.post('policy-get', id=self.key)['policy'], self.access)
        self.post('stop', id=self.key)
        self.post('pac-export', 'group_not_running_or_mismatch', **fields)
        self.post('start', id=self.key)
        self.post('pac-export', 'confirmation_mismatch', **fields)
        self.assertEqual(self.via, [])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_download_and_use_in_independent_chrome(self):
        from playwright.sync_api import Error, expect, sync_playwright

        runtime = self.enterContext(sync_playwright())
        flags = ['--disable-background-networking', '--disable-sync', '--disable-component-update',
                 '--host-resolver-rules=MAP *.example.test 127.0.0.1, MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
        browser = runtime.chromium.launch(channel='chrome', headless=True, args=[*flags, '--no-proxy-server'])
        self.addCleanup(browser.close)
        ui = browser.new_page(locale='en-US', service_workers='block', accept_downloads=True)
        ui.set_default_timeout(10000)
        url = f'http://127.0.0.1:{self.server.server.server_port}/'
        ui.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
        ui.goto(url + '#gateway')
        ui.locator('button.nav[data-tab=gateway]').click()
        ui.locator(f'[data-group-action="policy:{self.key}"]').click()
        panel = ui.locator('#group-ports details').filter(has_text='Client routes and PAC export')
        panel.locator('summary').click()
        panel.get_by_label('Domain, *.domain or exact local device').fill('own.example.test')
        panel.get_by_label('Route or running group port').select_option('direct')
        panel.get_by_role('button', name='Add route').click()
        expect(panel.locator('li')).to_have_count(2)
        panel.get_by_label('Use this group', exact=False).check()
        panel.get_by_label('I own this destination', exact=False).check()
        target = panel.get_by_label('Test domain, IP or URL')
        test = panel.get_by_role('button', name='Preview PAC route')
        download = panel.get_by_role('button', name='Confirm and export PAC')
        target.fill('miss.example.test')
        test.click()
        expect(panel.get_by_role('status')).to_contain_text('No matching rule')
        target.fill('docs.example.test')
        expect(download).to_be_disabled()
        test.click()
        expect(panel.get_by_role('status')).to_contain_text(f'127.0.0.1:{self.port}')
        with ui.expect_download() as saved:
            download.click()
        self.assertEqual(saved.value.suggested_filename, 'workbench-routes.pac')
        pac = saved.value.path().read_bytes()
        self.assertEqual(self.via, [])
        self.assertEqual(self.post('policy-get', id=self.key)['policy'], self.access)

        # Chrome consumes the actual downloaded file in an ephemeral profile.
        # All three names have the same loopback origin, which also detects leaks.
        direct = []
        origin = lab.GroupNetworkLabTests._start_upstream(self, b'direct route', visits=direct)
        port = origin.rsplit(':', 1)[1]
        data = 'data:application/x-ns-proxy-autoconfig;base64,' + base64.b64encode(pac).decode()
        client = runtime.chromium.launch(channel='chrome', headless=True, args=[*flags, '--proxy-pac-url=' + data])
        self.addCleanup(client.close)
        page = client.new_page(service_workers='block')
        page.set_default_timeout(10000)
        urls = [f'http://{name}.example.test:{port}/probe' for name in ('docs', 'own', 'miss')]
        page.route('**/*', lambda r: r.continue_() if r.request.url in urls else r.abort())
        self.assertEqual(page.goto(urls[0]).body(), b'group route')
        self.assertEqual(page.goto(urls[1]).body(), b'direct route')
        with self.assertRaisesRegex(Error, 'ERR_PROXY_CONNECTION_FAILED'):
            page.goto(urls[2])
        self.assertIn('GET ' + urls[0] + ' HTTP/1.1', self.via)
        self.assertEqual(direct, ['GET /probe HTTP/1.1'])
