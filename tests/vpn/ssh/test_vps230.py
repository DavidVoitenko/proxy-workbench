"""Optional monthly quotes through My SSH servers and the owner-only Desktop API."""

import base64
import json
import os
import sys
import unittest
from contextlib import closing
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn.ssh import port_batch as ssh_port_batch, port_cost as ssh_port_cost
from tests.vpn.ssh import test_desktopbatch213 as panel
from tests.vpn.ssh import test_shell228 as quotes
from tests.vpn.ssh import test_ssh223 as progress
from tests.support import web_support


def encoded(data):
    return base64.b64encode(data).decode('ascii')


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class DesktopQuote(unittest.TestCase):
    request = panel.DesktopBatch.request
    approval = panel.DesktopBatch.approval

    def setUp(self):
        panel.DesktopBatch.setUp(self)
        self.path = self.home / 'private-rates.json'
        self.item = quotes._item(profiles=self.names)
        quotes._save(self.path, self.item)
        self.raw = self.path.read_bytes()
        self.bookmark_data = self.bookmarks.path.read_bytes()
        self.addCleanup(self.command.assert_not_called)
        self.measured = self.enterContext(patch.object(ssh_port_batch, '_measure',
                                                       side_effect=progress.DesktopProgress.passed))

    def test_file_is_bound_even_when_totals_match_and_never_saved(self):
        self.preview['checkpoint'] = 'quote'
        plain = self.approval()
        self.assertEqual(self.request(dict(plain, quote_base64=encoded(self.raw)))['code'], 'review_changed')
        self.preview['quote_base64'] = encoded(self.raw)
        for change in ({}, {'quote_base64': encoded(self.raw + b' ')}, {'quote_base64': ''},
                       {'quote_base64': encoded(self.raw.replace(b'"5"', b'"7"'))}):
            approval = self.approval()
            self.assertFalse(self.request(dict(approval, **change))['ok'])
            self.assertEqual(self.request(dict(approval, quote_base64=encoded(self.raw)))['code'], 'stale_review')
        self.measured.assert_not_called()
        checkpoint = self.home / 'ssh-batch-quote.json'
        self.assertFalse(checkpoint.exists())
        # Accept the full 64 KiB limit. Both steps use the same exact arithmetic as the CLI.
        self.preview['quote_base64'] = encoded(self.raw.ljust(65536))
        with patch.object(ssh_port_cost, 'estimate', wraps=ssh_port_cost.estimate) as estimate:
            approval = self.approval()
            cost = self.transcript[-1][1]['monthly_cost']
            self.assertEqual(cost['monthly_by_currency'], {'USD': '11.885'})
            self.assertTrue(self.request(dict(approval, quote_base64=self.preview['quote_base64']))['ok'])
            self.assertEqual(estimate.call_count, 2)
        self.panel.batch.join(5)
        self.assertEqual(self.measured.call_count, len(self.names))
        self.assertEqual(self.bookmarks.path.read_bytes(), self.bookmark_data)
        report = json.dumps(self.request({'action': 'saved'})) + checkpoint.read_text()
        for token in ('monthly_cost', 'Example', '11.885', cost['quote_sha256'], self.path.name):
            self.assertNotIn(token, report)

    def test_invalid_and_incomplete_quotes_never_approve(self):
        def review(value):
            row = self.request(dict(self.preview, quote_base64=value))
            self.assertFalse(row['ok'])
            self.assertNotIn('confirmation', row)
            return row

        self.request(dict(self.preview, quote_base64=encoded(self.raw)), token='other', status=403)
        self.assertEqual(self.request(dict(self.preview, quote=str(self.path)))['code'], 'invalid_request')
        for value in (None, [], self.path.name, '???', encoded(b'\xff'), encoded(self.raw.ljust(65537)),
                      encoded(self.raw.replace(b'"count":', b'"count":2,"count":'))):
            self.assertEqual(review(value)['code'], 'invalid_quote')
        for names in (self.names[1:], self.names + ['other'], self.names * 2):
            quotes._save(self.path, dict(self.item, profiles=names))
            self.assertEqual(review(encoded(self.path.read_bytes()))['code'], 'quote_profiles')
        del self.item['ip_monthly']
        quotes._save(self.path, self.item)
        incomplete = encoded(self.path.read_bytes())
        row = review(incomplete)
        self.assertEqual(row['code'], 'incomplete_quote')
        self.assertEqual(row['monthly_cost']['items'][0]['missing'], ['ip_monthly'])
        self.preview['quote_base64'] = encoded(self.raw)
        approval = self.approval()
        self.assertEqual(self.request(dict(approval, quote_base64=incomplete))['code'], 'incomplete_quote')
        self.measured.assert_not_called()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_my_servers_rereads_file_before_approval_and_resume(self):
        from playwright.sync_api import expect, sync_playwright

        def partial(review, bookmarks, guard):
            if review.selection[0] == 'archive':
                return {'profile': 'archive', 'result': 'deadline'}
            return progress.DesktopProgress.passed(review, bookmarks, guard)

        self.measured.side_effect = partial
        self.panel.close()
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        with closing(web_support.ServerFixture(self.home)) as server:
            server.app.personal.schedule.background = False
            with patch.object(desktop, 'journal'):
                desktop.DesktopHost.adopt(self.host, server.server)
            url = f'http://127.0.0.1:{server.server.server_port}/'
            context = chrome.new_context(locale='en-US', service_workers='block')
            context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
            page = context.new_page()
            page.set_default_timeout(12000)
            page.goto(url + '#sources')
            card = page.locator('#page-sources #ssh-port')
            file = card.locator('#ssh-batch-quote')
            dialog = card.locator('dialog')
            start = dialog.locator('button.primary')
            review = card.locator('#ssh-batch-review')
            report = card.locator('#ssh-batch-report')
            for mode in ('checkpoint', 'resume'):
                card.locator('#ssh-batch-mode').select_option(mode)
                card.locator('#ssh-batch-name').fill('morning')
                for name in self.names:
                    card.locator(f'#ssh-saved-profiles input[value="{name}"]').check()
                expect(file).to_be_visible()
                expect(file).to_have_value('')
                if mode == 'checkpoint':
                    quotes._save(self.path, dict(provider='Example', profiles=self.names, count=1, currency='USD'))
                    file.set_input_files(self.path)
                    review.click()
                    expect(report).to_contain_text('Incomplete monthly estimate')
                    expect(report).to_contain_text('ip_monthly')
                    expect(dialog).not_to_be_visible()
                    self.path.write_bytes(self.raw)
                    file.set_input_files(self.path)
                    review.click()
                    expect(dialog).to_contain_text('11.885 USD')
                    dialog.get_by_role('checkbox').check()
                    self.path.write_bytes(self.raw + b' ')
                    start.click()
                    expect(card.get_by_text('Select a valid local JSON file').or_(
                        card.get_by_text('The review expired or the settings changed'))).to_be_visible()
                    self.measured.assert_not_called()
                    self.assertFalse((self.home / 'ssh-batch-morning.json').exists())
                quotes._save(self.path, dict(self.item, profiles=self.names[:2]),
                             quotes._item(profiles=['archive'], currency='EUR', count=1))
                file.set_input_files(self.path)
                review.click()
                expect(dialog).to_contain_text('11.885 USD · 5.9425 EUR')
                expect(dialog).to_contain_text('I reviewed the monthly estimate')
                expect(dialog).to_contain_text('0.1925')
                expect(dialog).to_contain_text('Expected 105.5 GB, included 100 GB')
                if mode == 'resume':
                    expect(dialog).to_contain_text('Passed earlier')
                    self.measured.side_effect = progress.DesktopProgress.passed
                expect(start).to_be_disabled()
                dialog.get_by_role('checkbox').check()
                start.click()
                expect(report).to_contain_text('2 of 3 passed' if mode == 'checkpoint' else '3 of 3 passed')
                expect(report).not_to_contain_text('11.885')
            self.assertEqual(self.measured.call_count, 4)
            self.assertEqual(self.measured.call_args.args[0].selection[0], 'archive')
            context.close()
        self.assertEqual(self.bookmarks.path.read_bytes(), self.bookmark_data)
