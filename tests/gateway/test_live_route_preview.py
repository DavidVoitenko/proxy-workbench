"""Preview the current group listener's rules without making a relay request."""
from contextlib import closing
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.checks import test_personal_browser as browser
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_ports import free_port
from tests.base.test_route_policy import RULES
from tests.support.web_support import ServerFixture


ROUTE = '/api/gateway/connections'


def setup_groups(server):
    write_export(server.home, ['http://192.0.2.1:8000'])
    def apply(**payload):
        response = server.client.post('/api/group-ports', json=payload)
        response.raise_for_status()
        return response.json()

    for name in ('Restricted', 'Open'):
        saved = apply(action='save', name=name, port=free_port())['groups'][-1]
        if name == 'Restricted':
            apply(action='policy-set', id=saved['id'], policy=RULES)
        apply(action='start', id=saved['id'])
    manager = server.app.groups()
    return manager, manager.active_groups()


class LiveRouteApi(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(closing(ServerFixture(home)))
        self.http = self.server.client
        self.manager, _ = setup_groups(self.server)
        self.restricted, self.open = self.http.post(ROUTE, json={'action': 'groups'}).json()['groups']

    def payload(self, group, address='private.example.test'):
        return dict(action='preview', gateway='group', group_id=group['id'], binding=group['binding'], target=address)

    def test_decisions_match_installed_policy_and_do_not_leak_or_select_a_proxy(self):
        before = self.manager.path.read_bytes()
        with patch.object(gateway.Pool, 'reserve', side_effect=AssertionError('selected a proxy')), \
                patch.object(gateway, 'open_tunnel', side_effect=AssertionError('connected')):
            for address, action, number, kind, reason in (
                ('private.example.test', 'block', 1, 'exact', 'matched'),
                ('docs.example.test', 'allow', 2, 'suffix', 'matched'),
                ('192.0.2.5', 'allow', 5, 'cidr', 'matched'),
                ('unknown.invalid', 'block', None, None, 'default_block'),
            ):
                answer = self.http.post(ROUTE, json=self.payload(self.restricted, address))
                self.assertEqual(answer.status_code, 200)
                self.assertIn('no-store', answer.headers['Cache-Control'])
                self.assertEqual(answer.json(), dict(decision=dict(action=action, rule=number,
                                                                    kind=kind, reason=reason)))
            open_result = self.http.post(ROUTE, json=self.payload(self.open)).json()
            self.assertEqual(open_result['decision'], dict(action='allow', rule=None, kind=None, reason='unrestricted'))
        self.assertEqual(self.manager.path.read_bytes(), before)
        for listener in self.manager._listeners.values():
            self.assertEqual(listener.gateway.traffic_snapshot()['total']['requests'], 0)

    def test_foreign_stale_and_unconfirmed_sources_cannot_produce_a_decision(self):
        body = self.payload(self.restricted)
        self.assertEqual(self.http.post(ROUTE, json=body, headers={'X-Workbench-Token': ''}).status_code, 403)
        for extra in (dict(gateway='pool'), dict(gateway='private'), dict(policy=RULES), dict(binding=None),
                      dict(target='https://private.invalid/secret'), dict(target='user:secret@example.test'),
                      dict(target='bad.invalid?secret'), dict(target=[]), dict(target='a' * 255)):
            answer = self.http.post(ROUTE, json=dict(body, **extra))
            self.assertEqual(answer.status_code, 400)
            self.assertNotIn('secret', answer.text)
        wrong = dict(body, binding=self.open['binding'])
        self.assertIsNone(self.http.post(ROUTE, json=wrong).json()['decision'])
        key = self.restricted['id']
        self.manager.action(dict(action='stop', id=key))
        self.assertIsNone(self.http.post(ROUTE, json=body).json()['decision'])
        self.manager.action(dict(action='policy-clear', id=key))
        self.manager.action(dict(action='start', id=key))
        self.assertIsNone(self.http.post(ROUTE, json=body).json()['decision'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class LiveRouteBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        self.manager, (self.restricted, self.open) = setup_groups(self.server)
        self.page.locator('button.nav[data-tab=gateway]').click()
        self.panel = self.page.locator('#gateway-connections')
        self.button(self.panel, 'Show connections').click()
        self.select = self.panel.get_by_role('combobox')
        self.address = self.panel.get_by_label('Domain or IP to check', exact=True)
        self.preview = self.button(self.panel, 'Preview decision')
        self.result = self.panel.locator('#live-route-decision')
        self.hint = self.panel.locator('#live-route-hint')
        expect(self.select).to_be_enabled()

    def choose(self, group):
        from playwright.sync_api import expect
        self.select.select_option(group['id'])
        expect(self.address).to_be_visible()

    def test_keyboard_decision_dismissal_and_group_isolation(self):
        from playwright.sync_api import expect
        expect(self.address).to_be_hidden()
        expect(self.hint).not_to_be_empty()
        expect(self.result).to_have_attribute('aria-live', 'polite')
        self.select.select_option('private')
        expect(self.select).to_be_enabled()
        expect(self.address).to_be_hidden()
        expect(self.hint).not_to_be_empty()
        self.choose(self.restricted)
        expect(self.address).to_have_attribute('autocomplete', 'off')
        expect(self.address).to_have_attribute('aria-describedby', 'live-route-hint')
        self.address.fill('https://private.invalid/secret')
        self.preview.click()
        expect(self.result).to_contain_text('Check the rules and destination.')
        expect(self.address).to_have_value('')
        self.address.fill('private.example.test')
        self.address.press('Tab')
        expect(self.preview).to_be_focused()
        self.preview.press('Enter')
        expect(self.result).to_contain_text('Blocked · Restricted')
        expect(self.result).to_contain_text('Rule 1 · Exact match')
        expect(self.address).to_have_value('')
        self.address.fill('docs.example.test')
        expect(self.result).to_be_empty()
        self.address.press('Enter')
        expect(self.result).to_contain_text('Rule 2 · Domain suffix')
        self.address.fill('192.0.2.4')
        self.preview.click()
        expect(self.result).to_contain_text('Rule 5 · Subnet')
        self.address.fill('unknown.invalid')
        self.preview.click()
        expect(self.result).to_contain_text('No matching rule')
        self.address.fill('draft.private.invalid')
        self.choose(self.open)
        expect(self.address).to_have_value('')
        expect(self.result).to_be_empty()
        self.address.fill('private.example.test')
        self.preview.click()
        expect(self.result).to_contain_text('Allowed in this group · Open')
        expect(self.result).to_contain_text('No access rules')
        self.address.fill('clear.invalid')
        self.address.press('Escape')
        expect(self.address).to_have_value('')
        expect(self.address).to_be_focused()
        self.address.fill('pending.invalid')
        old = self.address.element_handle()
        self.page.locator('button.nav[data-tab=sources]').click()
        self.assertEqual(old.input_value(), '')
        expect(self.panel.locator('form')).to_have_count(0)

    def test_an_answer_for_a_restarted_port_is_discarded(self):
        from playwright.sync_api import expect
        self.choose(self.restricted)
        original = self.manager.preview_route

        def restart(key, binding, target):
            result = original(key, binding, target)
            self.manager.action(dict(action='stop', id=key))
            self.manager.action(dict(action='policy-clear', id=key))
            self.manager.action(dict(action='start', id=key))
            return result

        with patch.object(self.manager, 'preview_route', side_effect=restart):
            self.address.fill('private.example.test')
            self.preview.click()
            expect(self.address).to_be_hidden()
        expect(self.result).to_be_empty()
        expect(self.hint).not_to_be_empty()
        self.button(self.panel, 'Refresh').click()
        expect(self.address).to_be_visible()
        self.address.fill('private.example.test')
        self.preview.click()
        expect(self.result).to_contain_text('No access rules')

    def test_late_answer_after_selecting_a_different_group_is_ignored(self):
        from playwright.sync_api import expect
        self.choose(self.restricted)
        release = threading.Event()
        original = self.manager.preview_route

        def slow(*args):
            result = original(*args)
            release.wait(5)
            return result

        with patch.object(self.manager, 'preview_route', side_effect=slow):
            with self.page.expect_response(lambda r: r.url.endswith(ROUTE)
                                            and r.request.post_data_json['action'] == 'preview'):
                try:
                    self.address.fill('private.example.test')
                    self.preview.click()
                    self.choose(self.open)
                finally:
                    release.set()
        expect(self.address).to_have_value('')
        expect(self.result).to_be_empty()
        self.address.fill('private.example.test')
        self.preview.click()
        expect(self.result).to_contain_text('No access rules')
