"""Several local node lists in Desktop. All peers, HTTPS requests and cores are simulated."""
import os
import sys
import time
import unittest

from tests.vpn.clients import test_node221 as clash, test_node_results202 as results, test_nodes201 as nodes


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class DesktopFiles(unittest.TestCase):
    attach = nodes.Commands.attach
    begin = results.Results.begin
    pause = results.Results.pause
    checked = results.Results.checked

    def setUp(self):
        nodes.Commands.setUp(self)
        results.Results.launch(self)
        self.conf.write_text(nodes._VLESS)
        self.second = self.home / 'other nodes.conf'
        self.second.write_bytes(clash.document([clash._VLESS, clash._TROJAN]))
        self.copy = self.home / 'duplicate.conf'
        self.copy.write_text(nodes._VLESS)
        for path in (self.second, self.copy):
            path.chmod(0o600)
        self.spec['add_conf'] = [str(self.second), str(self.copy)]

    def request(self, action, **fields):
        reply = results.Results.request(self, action, **fields)
        for marker in (clash._LABEL, self.second.name, self.copy.name):
            self.assertNotIn(marker, str(reply))
        return reply

    def finish(self, plan):
        self.assertTrue(self.begin(plan)['ok'])
        if worker := self.panel.job:
            worker.join(4)
            self.assertFalse(worker.is_alive())
        return self.request('status')

    def test_resume_preserves_origins_and_rechecks_only_the_selected_row(self):
        saved = self.pause()
        self.assertEqual(saved['files'], 3)
        self.assertEqual(saved['rows'][0]['duplicates'], [dict(source=i, source_row=1) for i in (2, 3)])
        fields = dict(self.spec, batch=saved['batch'])
        for paths in ([], self.spec['add_conf'][:1], self.spec['add_conf'][::-1]):
            other = fields.copy()
            if paths:
                other['add_conf'] = paths
            else:
                other.pop('add_conf')
            self.assertFalse(self.request('resume', **other)['ok'])
        review = self.request('resume', **fields)
        self.assertEqual(review['rows'], [dict(row=2, protocol='trojan', source=2, source_row=2)])
        self.assertEqual(review['requests'], 1)
        report = self.finish(review)
        self.assertEqual(report['rows'][:1], saved['rows'])
        self.assertEqual(report['rows'][1]['source'], 2)
        self.assertEqual(self.probe.call_count, 2)
        single = dict(path=str(self.conf), target='owner.invalid', batch=saved['batch'])
        self.assertFalse(self.request('android_preview', **single, rows='2')['ok'])
        self.assertFalse(self.request('tun_preview', **single, row=1, route_ip='93.184.216.35', platform='linux')['ok'])
        self.probe.return_value = dict(result='target_refused', http_status=429)
        chosen = self.request('from_row', **dict(fields, serve=2))
        self.assertEqual(chosen['rows'], review['rows'])
        self.assertEqual(self.finish(chosen)['rows'][0]['result'], 'target_refused')
        self.assertEqual(self.probe.call_count, 3)

    def test_changes_to_duplicate_only_file_invalidate_review_and_progress(self):
        plan = self.request('preview', **dict(self.spec, serve='2,1'))
        self.assertEqual([r['source'] for r in plan['rows']], [2, 1])
        self.copy.write_text(nodes._VLESS + '\n')
        self.assertEqual(self.finish(plan)['code'], 'review_changed')
        self.start.assert_not_called()
        saved = self.pause()
        self.copy.chmod(0o644)
        self.assertTrue(self.request('results')['results']['stale'])
        self.assertFalse(self.request('resume', **self.spec, batch=saved['batch'])['ok'])
        self.assertEqual(self.probe.call_count, 1)

    def test_live_port_stops_on_change_to_duplicate_only_file(self):
        self.begin(self.request('preview', **dict(self.spec, serve=2)))
        for _ in range(100):
            status = self.request('status')
            if status['state'] != 'checking':
                break
            time.sleep(.02)
        self.assertEqual(status['state'], 'listening')
        self.assertEqual(status['rows'][0]['source'], 2)
        worker = self.panel.job
        self.copy.write_text(nodes._VLESS + '\n')
        worker.join(4)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.request('status')['code'], 'profile_changed')
        self.assertTrue(self.request('results')['results']['stale'])

    def test_invalid_input_and_mixed_operations_do_not_start(self):
        for invalid in (None, [], [1], 'file', ['relative.conf'], [str(self.conf)], self.spec['add_conf'] * 4):
            self.assertFalse(self.request('preview', **dict(self.spec, add_conf=invalid))['ok'])
        feed = dict(self.spec, serve='1', subscription_host='publisher.invalid', fetch_sha256='1' * 64)
        self.assertFalse(self.request('subscription_preview', **feed)['ok'])
        self.copy.write_text('invalid')
        self.assertEqual(self.request('preview', **self.spec)['code'], 'invalid_node_list')
        self.start.assert_not_called()

    def test_multifile_body_limit_with_a_local_gui_session(self):
        import json
        from contextlib import closing
        import httpx
        from tests.support.web_support import ServerFixture
        from proxy_workbench.desktop.updates import version_notice
        from unittest.mock import patch
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        fixture = self.enterContext(closing(ServerFixture(self.home)))
        self.attach(fixture.app, fixture.server)
        origin = f'http://127.0.0.1:{fixture.server.server_port}'
        client = self.enterContext(httpx.Client(base_url=origin, trust_env=False, headers={
            'Origin': origin, 'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin',
            'Sec-Fetch-Dest': 'empty', 'X-Workbench-Request': 'gui'}))
        client.headers['X-Workbench-Session'] = client.post('/api/session').json()['session']
        client.headers['Content-Type'] = 'application/json'
        # Pad valid JSON so that the test does not depend on local path limits.
        data = json.dumps(dict(self.spec, action='preview')).encode()
        self.assertEqual(client.post('/api/node-port', content=data.ljust(65537)).status_code, 413)
        result = client.post('/api/node-port', content=data.ljust(65536))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(result.json()['rows']), 2)
        self.start.assert_not_called()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_review_reset_results_and_reload(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        panel = page.locator('#node-port')
        extra = panel.get_by_label('Additional .conf files')
        review = panel.get_by_role('button', name='Review nodes', exact=True)
        run = panel.get_by_role('button', name='Check all nodes', exact=True)
        consent = panel.get_by_label('I manage these')
        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        extra.fill('\n'.join(self.spec['add_conf']))
        panel.locator('select').select_option('subscription')
        expect(panel.get_by_role('button', name='Review subscription')).to_be_disabled()
        panel.locator('select').select_option('0')
        review.click()
        expect(panel.locator('ol li')).to_have_text([str(self.conf), *self.spec['add_conf']])
        expect(panel).to_contain_text('Also in File 2, row 1, File 3, row 1')
        consent.check()
        extra.fill(str(self.second))
        expect(run).to_be_hidden()
        review.click()
        expect(run).to_be_disabled()
        self.probe.assert_not_called()
        consent.check()
        run.click()
        expect(panel).to_contain_text('HTTP 204')
        expect(panel).to_contain_text('File 2, row 2')
        expect(panel.get_by_role('button', name='Android pool')).to_be_visible()
        expect(panel.get_by_role('button', name='Split TUN')).to_have_count(2)
        page.reload()
        expect(extra).to_have_value('')
        page.locator('.nav[data-tab="results"]').click()
        page.locator('#show-personal-nodes').check()
        rows = page.locator('#personal-node-rows')
        expect(rows).to_contain_text('File 2, row 2')
        expect(rows).not_to_contain_text(self.second.name)
        expect(rows.get_by_role('button', name='Split TUN')).to_have_count(0)
        self.assertEqual(self.probe.call_count, 2)
