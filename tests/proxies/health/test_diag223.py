"""Explicit Desktop body consent, one loopback HTTPS request and offline history."""
from contextlib import closing
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.health import history
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.jobs import test_direct221 as direct
from tests.support import web_support
from tests.proxies.health.test_control179 import HISTORY, PATH
from tests.desktop.updates.test_inspection_browser import chrome


class DesktopBody(unittest.TestCase):
    setUp = direct.DirectBody.setUp
    cli = direct.DirectBody.cli
    review = direct.DirectBody.review

    def job(self, *, all_cut=False):
        direct.DirectBody.job(self, all_cut=all_cut)
        self.item = self.args[self.args.index('--item') + 1]

    def api(self, *, all_cut=False):
        self.job(all_cut=all_cut)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.desktop = self.enterContext(closing(web_support.ServerFixture(self.home)))
        self.post = self.desktop.client.post
        self.selection = dict(job_id=self.id, item=self.item)

    def preview(self, measure=True):
        response = self.post(PATH, json=dict(self.selection, action='preview_body' if measure else 'preview'))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        data = response.json()
        self.assertEqual(data['target'], direct.URL)
        run = dict(self.selection, preview_token=data['preview_token'], owner=True, confirm=True, action='run')
        if measure:
            self.assertEqual(data['limit_bytes'], 512)
            run.update(action='run_body', confirm_body=True, limit_bytes=data['limit_bytes'])
        else:
            self.assertNotIn('limit_bytes', data)
        return run

    def recovery(self):
        result = self.post(HISTORY, json=dict(self.selection, recovery=True))
        self.assertEqual(result.status_code, 200, result.text)
        for marker in ('PRIVATE', '://', '.invalid', 'job-', '192.0.2.', '127.0.0.1', direct.IP):
            self.assertNotIn(marker, result.text)
        return result.json()

    def test_explicit_consent_is_bound_to_preview_mode_limit_and_item(self):
        self.api()
        before = list(self.conn.iterdump())
        regular = self.preview(False)
        self.assertEqual(self.post(PATH, json=dict(regular, action='run_body', confirm_body=True,
                                                   limit_bytes=512)).status_code, 409)
        run = self.preview()
        self.assertEqual(self.post(PATH, json=dict(regular, preview_token=run['preview_token'])).status_code, 409)
        run = self.preview()
        for key in run:
            self.assertEqual(self.post(PATH, json={k: v for k, v in run.items() if k != key}).status_code, 400, key)
        for change in (dict(confirm_body=False), dict(confirm_body=1), dict(confirm=1), dict(owner=1),
                       dict(limit_bytes=True), dict(limit_bytes=512.0), dict(target=direct.URL)):
            self.assertEqual(self.post(PATH, json=dict(run, **change)).status_code, 400, change)
        for change in (dict(limit_bytes=513), dict(limit_bytes=511), dict(item=self.item % 3 + 1)):
            run = self.preview()
            self.assertEqual(self.post(PATH, json=dict(run, **change)).status_code, 409)
            self.assertEqual(self.post(PATH, json=run).status_code, 409)
        run = self.preview()
        self.assertEqual(before, list(self.conn.iterdump()))
        self.conn.execute("UPDATE profiles SET config=json_set(config, '$.targets[0].max_body_bytes', 300)")
        self.conn.commit()
        self.assertEqual(self.post(PATH, json=run).status_code, 409)
        self.dns.assert_not_called()
        self.tcp.assert_not_called()
        self.assertEqual(self.server.gets, [])

    def test_matching_cut_on_all_paths_and_invalidated_checkpoint(self):
        self.api(all_cut=True)
        self.server.response = b'HTTP/1.1 200 OK\r\nContent-Length: 512\r\n\r\n' + b'x' * 101
        run = self.preview()
        body = dict(state='interrupted', bytes=101, limit_bytes=512)
        self.assertEqual(self.post(PATH, json=run).json(), dict(saved=True, status=200, direct_body=body))
        self.assertEqual(self.post(PATH, json=run).status_code, 409)
        self.assertEqual(self.post(PATH, json=dict(self.selection, action='preview')).json()['code'], 'control_exists')
        self.assertEqual(self.recovery()['selected_read'], dict(direct_body=body, direct_status=200,
                         min_bytes=101, max_bytes=101, direct_comparison='direct_same_threshold'))
        batch = self.post(HISTORY, json=dict(job_id=self.id, batch=True)).json()
        read = batch['windows'][0]['targets'][0]['interruption']
        self.assertEqual((read['direct_body'], read['direct_comparison']), (body, 'direct_same_threshold'))
        self.assertEqual(self.review()['reason'], 'direct_same_threshold')
        self.conn.execute("""UPDATE checkpoint SET state_json=json_set(state_json, '$.facts.direct_body.bytes', 99)
                             WHERE name=?""", (history._CONTROL,))
        self.conn.commit()
        self.assertNotIn('selected_read', self.recovery())
        self.assertEqual(self.server.gets, [('private.invalid', '/one')])

    def test_limit_keeps_cause_unknown_and_cli_can_supply_saved_result(self):
        self.api()
        self.server.response = b'HTTP/1.1 200 OK\r\nContent-Length: 513\r\n\r\n' + b'x' * 513
        self.cli(*self.args)
        saved = self.recovery()
        self.assertEqual(saved['selected_read']['direct_comparison'], 'direct_unconfirmed')
        self.assertEqual(saved['selected_read']['direct_body'], dict(state='limit', bytes=512, limit_bytes=512))
        self.assertEqual(saved['targets'][0]['windows'][0]['cause'], 'unknown')
        # The direct GET is shared. A longer successful peer does not turn
        # an incomplete direct transfer into a confirmed service recovery.
        peer = self.cli('--data', self.home, '--job-id', self.id, '--item', self.item % 3 + 1, '--recovery')
        self.assertEqual(peer['targets'][0]['service']['windows'][0]['finding'], 'unknown')
        self.assertEqual(self.server.gets, [('private.invalid', '/one')])

    def test_existing_preview_never_counts_a_body(self):
        self.api()
        with patch('proxy_workbench.proxies.health.direct.count_response') as count:
            self.assertEqual(self.post(PATH, json=self.preview(False)).json(), dict(saved=True, status=200))
            count.assert_not_called()
        self.assertNotIn('selected_read', self.recovery())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_ui_whole_job_recognizes_interrupted_direct_read_offline(self):
        from playwright.sync_api import expect
        self.job(all_cut=True)
        self.server.response = b'HTTP/1.1 200 OK\r\nContent-Length: 512\r\n\r\n' + b'x' * 101
        self.cli(*self.args)
        self.dns.reset_mock()
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        page.locator('#compare-local-job').click()
        detail = page.locator('#local-attempt-detail')
        expect(detail).to_contain_text('101 bytes counted')
        expect(detail).to_contain_text('Read interrupted')
        expect(detail).to_contain_text('also stopped in the same byte range')
        expect(detail).not_to_contain_text('The amount read is unknown')
        self.dns.assert_not_called()
        self.assertEqual(self.server.gets, [('private.invalid', '/one')])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_ui_consent_switch_and_reopen_in_russian(self):
        from playwright.sync_api import expect
        self.job()
        page = chrome(self, 'results')
        dialog = page.locator('#local-failures-dialog')
        detail = dialog.locator('#local-attempt-detail')

        def open_history():
            page.locator('#open-local-failures').click()
            dialog.locator(f'[data-recovery="{self.item}"]').click()

        open_history()
        detail.get_by_role('button', name='Preview a direct check').click()
        detail.get_by_role('checkbox').check()
        detail.get_by_role('button', name='Preview a direct body check').click()
        expect(detail).to_contain_text('512 response body bytes')
        expect(detail).to_contain_text('direct IP')
        expect(detail).to_contain_text(direct.URL)
        boxes = detail.get_by_role('checkbox')
        run = detail.get_by_role('button', name='Measure directly once')
        expect(boxes).to_have_count(2)
        expect(boxes.first).not_to_be_checked()
        boxes.last.check()
        expect(run).to_be_disabled()
        boxes.last.uncheck()
        boxes.first.check()
        expect(run).to_be_disabled()
        boxes.last.check()
        self.dns.assert_not_called()
        self.assertEqual(self.server.gets, [])
        run.click()
        expect(detail).to_contain_text('512 bytes counted')
        expect(detail).to_contain_text('Response complete')
        expect(detail).to_contain_text('Proxy reads stopped at 101 bytes')
        expect(detail).to_contain_text('completed beyond the interrupted reads')
        expect(detail).not_to_contain_text(direct.URL)
        self.assertEqual(self.review()['direct_comparison'], 'direct_read_further')
        page.keyboard.press('Escape')
        page.locator('#lang-toggle').click()
        page.locator('#lang-menu [data-code=ru]').click()
        open_history()
        expect(detail).to_contain_text('Ответ получен полностью')
        expect(detail).to_contain_text('длиннее всех прерванных')
        expect(detail).not_to_contain_text('workspace.')
        expect(detail.get_by_role('checkbox')).to_have_count(0)
        self.assertEqual(self.server.gets, [('private.invalid', '/one')])
