"""Optional end-to-end checks for Desktop controls and locally installed DNS clients."""
import os
import sys
import time
import unittest

from tests.vpn import test_dns218 as dns
from tests.proxies.health import test_ssl230 as control
from tests.desktop.updates.test_inspection_browser import chrome


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
class ServiceChoice(unittest.TestCase):
    setUp = control.SelectedControl.setUp
    job = control.SelectedControl.job

    def test_switching_service_drops_approval_and_checks_only_the_selected_endpoint(self):
        from playwright.sync_api import expect

        self.at = int(time.time()) - 3
        self.job(['cert'] * 3, None, sibling=503)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        dialog.locator('[data-recovery="1"]').click()
        preview = dialog.get_by_role('button', name='Preview a direct check', exact=True)
        choice = dialog.get_by_label('Service to check directly')
        preview.click()
        expect(dialog.get_by_text('https://one.invalid/', exact=True)).to_be_visible()
        dialog.get_by_role('checkbox').check()
        choice.select_option('2')
        run = dialog.get_by_role('button', name='Check directly once')
        expect(run).to_have_count(0)
        expect(dialog.get_by_role('button', name='Preview a direct body check')).to_be_disabled()
        preview.click()
        expect(dialog.get_by_text('https://two.invalid/', exact=True)).to_be_visible()
        expect(run).to_be_disabled()
        self.dns.assert_not_called()
        self.get.assert_not_called()
        dialog.get_by_role('checkbox').check()
        run.click()
        expect(dialog).to_contain_text('HTTP 200 · Direct result saved')
        self.get.assert_awaited_once()
        self.assertEqual(self.get.await_args.args[0].headers['host'], 'two.invalid')
        expect(dialog).not_to_contain_text('workspace.')


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')
                     and os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX'), 'requires both installed macOS clients')
class RegionalDelivery(unittest.TestCase):
    free_port = staticmethod(dns.RegionalBatch.free_port)
    answers = staticmethod(dns.RegionalBatch.answers)
    post = dns.RegionalBatch.post
    prepare = dns.RegionalBatch.prepare
    approved = dns.RegionalBatch.approved
    owner = dns.RegionalBatch.owner
    apply = dns.RegionalBatch.apply
    select_dns = dns.RegionalBatch.select_dns
    request = dns.RegionalBatch.request
    serve = dns.RegionalBatch.serve
    batch = dns.RegionalBatch.batch
    setUp = dns.RegionalBatch.setUp
    check_delivery = dns.RegionalBatch.check_delivery
    live_query = dns.RegionalBatch.live_query
    live_mihomo = dns.RegionalBatch.live_mihomo

    def test_two_consecutive_dns_revisions_on_two_clients_and_preserved_links(self):
        clash, sing = self.client.get(self.clash), self.client.get(self.url)
        plain = sing
        batch = self.batch()
        for revision, protocol in ((7, 'tls'), (8, 'https')):
            if revision == 8:
                self.prepare(8, 'doh', previous_revision=7,
                             previous_binding_sha256=batch['approval']['binding_sha256'])
                batch = self.batch()
            wait = self.owner(dict(batch, observe=True))['wait']
            self.assertEqual(wait['dns_revision'], revision)
            self.assertEqual(self.owner(dict(wait, timeout=0))['counts']['full'], 0)
            clash = self.client.get(self.clash, headers={'If-None-Match': clash.headers['etag']})
            self.assertEqual(clash.status_code, 200)
            # A client may finish receiving before the server records the write.
            # Wait for its completion without refreshing either link again.
            self.assertEqual(self.owner(dict(wait, timeout=1))['counts']['full'], 1)
            sing = self.check_delivery(plain, sing.headers['etag'], protocol)
            self.live_mihomo(clash.content)
            result = self.owner(wait)
            self.assertEqual(result['counts']['full'], 2)
            self.assertEqual(result['dns_revision'], revision)
            self.assertNotIn('dns', self.client.get(self.unselected).json())
