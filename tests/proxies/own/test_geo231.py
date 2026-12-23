"""Private IPv6 exports from one reviewed Desktop run. Only disposable loopback fixtures."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_network
from proxy_workbench.proxies.own import desk as personal, check as personal_check, check_ipv6 as ipv6
from proxy_workbench.proxies.own import history_family as family
from tests.proxies.own import test_ipv6desk219 as desktop


class DesktopExport(unittest.TestCase):
    setUp = desktop.DesktopSite.setUp
    _serve = desktop.DesktopSite._serve
    access = desktop.DesktopSite.access
    preview = desktop.DesktopSite.preview
    approved = desktop.DesktopSite.approved
    run_pair = desktop.DesktopSite.run_pair
    history = desktop.DesktopSite.history

    def saved(self, *cases, run='b' * 32):
        started = time.time() - 5
        for item, (peer, site) in zip(self.desk._selected(self.selection), cases, strict=True):
            args = self.desk._db[item['storage']], item, run, started, 'c' * 12
            tag = ipv6.route_tag(run)
            family.save_attempt(*args, family.ECHO_SIDE, 'passed', 10, 20, echo=(peer, tag))
            if site:
                family.save_attempt(*args, 6, site, 10, 20, echo=(None, tag))
        return next(entry for entry in self.history() if entry['run'] == run)

    def request(self, report, mode, *positions):
        return dict(self.selection, run=report['run'], require=mode, confirm_credentials=True,
                    select=[report['rows'][i-1]['export_tokens'][mode] for i in positions])

    def export(self, body, **fields):
        return self.desk.handle('family-export', dict(body, **fields))

    def test_only_selected_proofs_in_order_and_no_silent_credential_export(self):
        self.access(8041, 4)
        with patch.object(personal_check, 'resolve_address') as lookup:
            report = self.saved((6, 'passed'), (4, 'passed'), (6, 'interrupted'), (6, None))
            self.assertNotIn('hidden', json.dumps(report))
            self.assertNotIn('proxy.invalid', json.dumps(report))
            tokens = [row['export_tokens'] for row in report['rows']]
            self.assertEqual(list(map(set, tokens)), [{'both', 'exit', 'site'}, {'site'}, {'exit'}, {'exit'}])
            self.assertEqual(len(set(tokens[0].values())), 3)
            body = self.request(report, 'exit', 4, 3)
            with patch.object(self.desk, 'export') as render:
                with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                    self.export(body, confirm_credentials=False)
                for fields in (dict(confirm_credentials=1), dict(select=body['select'][:1] * 2),
                               dict(select=[]), dict(require='any'), dict(require='both'),
                               dict(select=[tokens[0]['site']]), dict(format='clash'),
                               dict(expected_accesses=[['session', 2]] * 4),
                               dict(ids=body['ids'][::-1]), dict(run='d' * 32)):
                    with self.assertRaises(personal.PersonalError):
                        self.export(body, **fields)
                render.assert_not_called()
            urls = self.desk.handle('export', dict(self.selection, include_credentials=True, confirm=True))
            lines = urls['content'].splitlines()
            for mode, choices in [('exit', [4, 3]), ('site', [2, 1]), ('both', [1])]:
                result = self.export(self.request(report, mode, *choices))
                self.assertEqual(result['content'].splitlines(), [lines[i-1] for i in choices])
                self.assertEqual(result['filename'], 'my-proxies-ipv6-' + mode + '.txt')
            lookup.assert_not_called()

    def test_access_network_policy_and_time_checked_again_after_credentials(self):
        self.access(8042)
        report = self.saved((6, 'passed'))
        body = self.request(report, 'both', 1)
        other = self.saved((6, 'passed'), run='e' * 32)
        with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
            self.export(body, run=other['run'])
        with patch.object(local_network, 'route_addresses', return_value=('192.0.2.71',)):
            with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                self.export(body)
        original = self.desk.export
        now = time.time()
        with patch.object(time, 'time', return_value=now) as clock:
            def expire(*args):
                content = original(*args)
                clock.return_value = now + 3601
                return content

            with patch.object(self.desk, 'export', expire):
                with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                    self.export(body)
            self.assertFalse(self.history()[0]['rows'][0]['export_tokens'])

        def deny(*args):
            content = original(*args)
            (self.home / 'denylist.txt').write_text('http://proxy.invalid:8042')
            return content

        with patch.object(self.desk, 'export', deny):
            with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                self.export(body)
        self.assertNotIn('export_tokens', self.history()[0]['rows'][0])
        (self.home / 'denylist.txt').write_text('')
        self.desk.handle('rotate', dict(self.selection, password='updated-fixture'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.export(body)

    @unittest.skipUnless(personal.file_vault.supported(), 'Encrypted store unavailable')
    def test_changed_vault_before_release_refuses_all_rows(self):
        self.desk.handle('vault-create', dict(password='disposable-fixture', confirm=True))
        self.access(8044, storage='file')
        report = self.saved((6, 'passed'))
        self.desk._save_file()
        body = self.request(report, 'both', 1)
        self.assertIn('hiddenpw', self.export(body)['content'])
        original = self.desk.export

        def replace(*args):
            result = original(*args)
            path = self.desk._file.path
            copy = path.with_suffix('.copy')
            copy.write_bytes(path.read_bytes())
            copy.replace(path)
            return result

        with patch.object(self.desk, 'export', replace):
            with self.assertRaisesRegex(personal.PersonalError, 'vault_changed'):
                self.export(body)

    def test_no_login_and_no_combining_other_runs_or_reversed_times(self):
        plan = self.desk.handle('preview', dict(text='http://proxy.invalid:8043'))
        item, = self.desk.handle('import', dict(ticket=plan['ticket'], storage='session'))['items']
        self.selection = dict(ids=[item['id']], expected_accesses=[['session', 1]])
        before = self.saved((6, 'blocked'))
        after = self.saved((None, 'passed'), run='a' * 32)
        self.assertEqual(set(before['rows'][0]['export_tokens']), {'exit'})
        self.assertEqual(set(after['rows'][0]['export_tokens']), {'site'})
        body = self.request(after, 'site', 1)
        del body['confirm_credentials']
        self.assertEqual(self.export(body)['content'], 'http://proxy.invalid:8043\n')
        with self.desk._db['session'] as conn:
            conn.execute('UPDATE private_family_checks SET stamp=started WHERE version=6')
        self.assertFalse(any(r['rows'][0]['export_tokens'] for r in self.history()))
        with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
            self.export(body)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_filter_select_reset_cancel_and_download_without_new_requests(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        server = self._serve([(200, ipv6.PEER_FAMILY[6]), (200, b'page'),
                              (200, ipv6.PEER_FAMILY[4]), (200, b'page'),
                              (200, ipv6.PEER_FAMILY[6]), (404, b'')])
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port, 3)
        self.run_pair()
        area = self.page.locator('#personal-proxies')

        def click(name):
            PersonalBrowser.button(area, name).click()

        click('My proxies')
        for i in range(1, 4):
            area.get_by_label(str(i), exact=True).check()
        click('Check site and IPv6 exit')
        click('Paired check history')
        picker = area.get_by_label('Filter results')
        all_rows = area.get_by_label('Select all eligible rows')
        download = PersonalBrowser.button(area, 'Download selected IPv6 matches (.txt)')
        picker.select_option('exit_ipv4')
        expect(download).to_have_count(0)
        picker.select_option('exit_ipv6')
        all_rows.check()
        expect(download).to_be_enabled()
        picker.select_option('target_ipv6')
        expect(download).to_be_disabled()
        all_rows.check()
        area.get_by_label('Export list row 1', exact=True).uncheck()
        actions = []
        self.page.on('request', lambda r: actions.append(r.post_data_json) if r.url.endswith('/family-export') else None)
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        download.click()
        self.assertFalse(actions)
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.page.expect_download() as event:
            download.click()
        file = event.value
        self.assertEqual(file.suggested_filename, 'my-proxies-ipv6-site.txt')
        expected = self.desk.handle('export', dict(ids=self.selection['ids'][1:2], include_credentials=True, confirm=True))
        self.assertEqual(file.path().read_text(), expected['content'])
        self.assertEqual(len(actions), 1)
        self.assertTrue(actions[0]['confirm_credentials'])
        self.assertNotIn('hidden', json.dumps(actions))
        picker.select_option('both_ipv6')
        expect(download).to_be_disabled()
        expect(area.get_by_label('Export list row 1')).to_be_visible()
        self.assertEqual(len(server.requests), 6)
        self.assertEqual(len(server.tunnels), 6)
