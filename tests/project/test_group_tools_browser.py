"""Desktop controls against synthetic group responses, with no proxy listeners."""
import json
import os
import unittest

from tests.proxies.checks import test_personal_browser as browser


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class GroupToolsBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        # Shared fixture uses offline_network, disposable storage, isolated
        # Chrome and a request allowlist limited to the local UI server.
        browser.PersonalBrowser.setUp(self)
        self.groups = [
            dict(id='a' * 16, port=8801, name='Private Alpha', running=False),
            dict(id='b' * 16, port=8802, name='Private Beta', running=True),
        ]
        for g in self.groups:
            g.update(host='127.0.0.1', available=1, protocol='all')
        self.rows = [dict(id=g['id'], port=g['port'], revision=g['id'] * 4) for g in self.groups]
        self.binding = '1' * 32
        self.session = None
        self.calls = []
        self.page.route('**/api/group-ports', self.ports)
        self.page.route('**/api/browser-groups', self.export)
        self.page.route('**/api/group-network-lab', self.lab)
        self.area = self.page.locator('#group-ports')
        self.page.locator('button.nav[data-tab=gateway]').click()
        self.area.get_by_text('Private Beta', exact=True).wait_for()

    def ports(self, route):
        self.assertEqual(route.request.method, 'GET')
        route.fulfill(json=dict(groups=self.groups, pools=[], protocols=['all']))

    def export(self, route):
        body = route.request.post_data_json
        self.calls.append(body)
        if body['action'] == 'list':
            route.fulfill(json=dict(groups=[dict(row, label=g['name']) for row,g in zip(self.rows,self.groups)]))
        else:
            exit_ip = None
            if body.get('include_exit'):
                exit_ip = dict(confirmed=True, address='192.0.2.10', source='local_measurement',
                               measured_at='2026-12-15T10:15:00Z')
            route.fulfill(json=dict(schema='proxy-workbench-browser-groups/1', groups=[
                dict(id=r['id'], host='127.0.0.1', name=f"Local {r['port']}", port=r['port'],
                     country='', scheme='http', exit_ip=exit_ip) for r in body['selection']]))

    def lab(self, route):
        body = route.request.post_data_json
        self.calls.append(body)
        if body['action'] in ('start', 'switch'):
            self.session = dict(group_id=body['group_id'], group_port=body['expected_port'],
                                host='127.0.0.1', listen_port=18802, profile=body['profile'],
                                binding=('2' if body['action'] == 'start' else '3') * 32)
        elif body['action'] == 'stop':
            self.session = None
        groups = [dict(g, selectable=True, binding=self.binding) for g in self.groups]
        route.fulfill(json=dict(groups=groups, running=bool(self.session), session=self.session))

    def test_explicit_export_only_and_reset_on_navigation(self):
        from playwright.sync_api import expect
        opener = self.button(self.area, 'Export for extension')
        opener.click()
        dialog = self.area.get_by_role('dialog')
        save = self.button(dialog, 'Save JSON')
        expect(save).to_be_disabled()
        dialog.get_by_label('Private Beta · 127.0.0.1:8802').check()
        self.assertEqual(self.calls, [dict(action='list')])
        self.page.locator('button.nav[data-tab=sources]').click()
        self.page.locator('button.nav[data-tab=gateway]').click()
        expect(dialog).to_be_hidden()
        opener.click()
        expect(save).to_be_disabled()
        dialog.get_by_label('Private Alpha · 127.0.0.1:8801').check()
        with self.page.expect_download() as downloaded:
            save.click()
        self.assertEqual(self.calls, [dict(action='list'), dict(action='list'),
                                      dict(action='export', selection=[self.rows[0]])])
        doc = json.loads(downloaded.value.path().read_bytes())
        self.assertEqual(doc['groups'], [dict(id='a' * 16, host='127.0.0.1', name='Local 8801',
                                             port=8801, country='', scheme='http', exit_ip=None)])
        expect(opener).to_be_focused()
        self.rows[0]['port'] += 1
        opener.click()
        expect(dialog).to_contain_text('Data changed')
        expect(save).to_have_count(0)
        self.rows[0]['port'] -= 1
        self.button(self.area, 'Refresh').click()
        expect(save).to_be_disabled()
        expect(dialog.get_by_role('checkbox')).to_have_count(3)
        expect(dialog.locator('input[name=include_exit]')).not_to_be_checked()

    def test_measured_ip_is_opt_in_for_each_download(self):
        from playwright.sync_api import expect
        opener = self.button(self.area, 'Export for extension')
        opener.click()
        dialog = self.area.get_by_role('dialog')
        toggle = dialog.locator('input[name=include_exit]')
        expect(toggle).not_to_be_checked()
        dialog.get_by_label('Private Beta · 127.0.0.1:8802').check()
        toggle.check()
        with self.page.expect_download() as downloaded:
            self.button(dialog, 'Save JSON').click()
        entry, = json.loads(downloaded.value.path().read_bytes())['groups']
        self.assertEqual(entry['exit_ip']['address'], '192.0.2.10')
        self.assertEqual(entry['exit_ip']['measured_at'], '2026-12-15T10:15:00Z')
        self.assertTrue(self.calls[-1]['include_exit'])
        opener.click()
        expect(toggle).not_to_be_checked()

    def test_explicit_start_switch_stop_and_binding_changes(self):
        from playwright.sync_api import expect
        self.assertFalse(self.calls)
        self.button(self.area, 'Unstable network test').click()
        start = self.button(self.area, 'Start test')
        expect(start).to_be_enabled()
        expect(self.area.get_by_role('combobox', name='Group', exact=True).locator('option')).to_have_count(1)
        self.assertTrue(all(call == {'action': 'status'} for call in self.calls))
        self.binding = '4' * 32
        start.click()
        expect(self.area).to_contain_text('Data changed')
        expect(start).to_be_disabled()
        self.assertTrue(all(call == {'action': 'status'} for call in self.calls))
        self.button(self.area, 'Refresh').click()
        start.click()
        expect(self.area).to_contain_text('127.0.0.1:18802 · 3G')
        switch = self.button(self.area, 'Switch test')
        expect(switch).to_be_disabled()
        self.area.get_by_label('Network profile').select_option(value='poor-wifi')
        switch.click()
        expect(self.area).to_contain_text('127.0.0.1:18802 · Weak Wi-Fi')
        self.page.locator('#sidebar-lang-toggle').click()
        self.page.locator('#lang-menu [data-code=ru]').click()
        expect(self.area).to_contain_text('127.0.0.1:18802 · Слабый Wi-Fi')
        stop = self.button(self.area, 'Отключить тест')
        self.session['binding'] = '5' * 32
        stop.click()
        expect(self.area).to_contain_text('Данные изменились')
        expect(stop).to_be_disabled()
        self.page.locator('button.nav[data-tab=sources]').click()
        self.page.locator('button.nav[data-tab=gateway]').click()
        stop.click()
        expect(self.button(self.area, 'Запустить тест')).to_be_enabled()
        expect(self.area).not_to_contain_text('127.0.0.1:18802')
        target = dict(group_id='b' * 16, expected_port=8802, expected_binding='4' * 32)
        self.assertEqual([body for body in self.calls if body['action'] != 'status'], [
            dict(action='start', profile='3g', **target),
            dict(action='switch', profile='poor-wifi', expected_session='2' * 32, **target),
            dict(action='stop', expected_port=18802, expected_session='5' * 32),
        ])
