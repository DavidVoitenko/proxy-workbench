"""Export the current private HTTP gateway. No extension changes or external requests."""
from contextlib import closing
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.gateway import omega_profile
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_personal_gateway_limits as gateway
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_limits import PASSED


class OmegaDesktop(unittest.TestCase):
    add = gateway.ListenerLimits.add
    check = gateway.ListenerLimits.check
    def connect(self):
        reply = self.server.client.post('/api/personal/connect', json={'ids': [self.access], 'confirm': True})
        self.assertEqual(reply.status_code, 200, reply.text[:120])
        self.listener = self.desk.listener
        self.assertEqual(self.listener.info(), reply.json()['listener'])

    def disconnect(self):
        reply = self.server.client.post('/api/personal/disconnect', json={})
        self.assertEqual(reply.status_code, 200)

    def start_gateway(self):
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.desk = self.server.app.personal
        self.access = self.add('Local', 'sample-user')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(self.access)
            self.desk.worker.join(3)
        self.connect()

    def post(self, action, code=200, **values):
        reply = self.server.client.post('/api/developer-export', json=dict(action=action, **values))
        self.assertEqual(reply.status_code, code, reply.text[:120])
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        for marker in ('private-password', 'sample-user', 'private.invalid', self.access):
            self.assertNotIn(marker, reply.text)
        return reply.json()

    def test_owner_consent_port_binding_and_expiry(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        self.server.app.personal._factory = lambda: None
        self.start_gateway()
        self.post('omega-plan', 400, port=8899)
        plan = self.post('omega-plan')
        revision = plan['revision']
        self.assertEqual(plan['port'], self.listener.port)
        self.post('omega-download', 400, confirm=1, revision=revision)
        self.post('omega-download', 400, confirm=True, revision=revision, profile='not-a-file')
        self.post('omega-download', 409, confirm=True, revision='0' * 64)
        self.disconnect()
        self.connect()
        self.post('omega-download', 409, confirm=True, revision=revision)
        expired = self.post('omega-plan')['revision']
        self.server.app._omega_plan = (expired, 0, *self.server.app._omega_plan[2:])
        self.post('omega-download', 409, confirm=True, revision=expired)
        token = self.post('omega-plan')['revision']
        result = self.post('omega-download', confirm=True, revision=token)
        self.assertEqual(result['content'].encode(), omega_profile.render(self.listener.port, confirm_local=True))
        self.post('omega-download', 409, confirm=True, revision=token)
        self.disconnect()
        self.post('omega-plan', 409)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_download_the_approved_backup_in_chrome(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        self.start_gateway()
        page = self.page
        page.locator('.nav[data-tab="gateway"]').click()
        area = page.locator('#developer-export')
        tools = area.locator('#developer-export-tool')
        route = area.locator('#developer-export-gateway')
        route.select_option('public')
        tools.select_option('zeroomega')
        expect(route).to_have_value('personal')
        expect(route).to_be_disabled()
        expect(area.locator('#developer-export-copy')).to_be_hidden()
        expect(area).to_contain_text('replaces all extension settings')
        button = area.get_by_role('button', name='Download ZeroOmega backup')
        requests = []
        page.on('request', lambda r: requests.append(r.post_data_json['action'])
                if r.url.endswith('/api/developer-export') else None)
        page.once('dialog', lambda d: d.dismiss())
        button.click()
        expect(button).to_be_enabled()
        self.assertEqual(requests, ['omega-plan'])
        prompts = []
        page.once('dialog', lambda d: (prompts.append(d.message), d.accept()))
        with page.expect_download() as downloaded:
            button.click()
        self.assertIn('127.0.0.1:' + str(self.listener.port), prompts[0])
        self.assertEqual(requests, ['omega-plan', 'omega-plan', 'omega-download'])
        self.assertEqual(downloaded.value.suggested_filename, 'workbench-zeroomega.bak')
        raw = downloaded.value.path().read_bytes()
        self.assertEqual(raw, omega_profile.render(self.listener.port, confirm_local=True))
        tools.select_option('curl')
        expect(route).to_be_enabled()
        expect(area.locator('#developer-export-copy')).to_be_visible()
        self.disconnect()
