"""Review and apply the configured snapshot on a disposable local gateway."""
import hashlib
import json
import os
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import blocklist as personal_blocklist, check as personal_check
from tests.proxies.own import test_personal_blocklist as sample
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own.test_provider_limits import PASSED, TARGET


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class BlocklistBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_explicit_preview_invalid_refresh_pinned_session_and_stop(self):
        from playwright.sync_api import expect

        configured = self.home / 'Private-list.json'
        content = json.dumps(sample.DOCUMENT).encode()
        configured.write_bytes(content)
        self.enterContext(patch.dict(os.environ, {personal_blocklist.ENV_NAME:str(configured)}))
        self.addCleanup(personal_blocklist._clear_cache)
        desk = self.server.app.personal
        ticket = desk.handle('preview',dict(text='http://user:Private-Marker@one.invalid:8080'))['ticket']
        item, = desk.handle('import',dict(ticket=ticket,provider='Alpha',storage='session'))['items']
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            desk.handle('check',dict(ids=[item['id']],target=TARGET))
            desk.worker.join(3)
        self.assertFalse(desk.running)
        area = self.page.locator('#personal-proxies')
        self.button(area, 'My proxies').click()
        area.locator('tbody input[type=checkbox]').first.check()
        review = self.button(area,'Review domain blocklist')
        start = self.button(area,'Start private gateway')
        accept = area.get_by_role('checkbox', name='Use this list until the private gateway stops')
        expect(accept).to_have_count(0)
        review.click()
        expect(area).to_contain_text(hashlib.sha256(content).hexdigest()[:16])
        expect(area).to_contain_text('Block rules3')
        expect(area).to_contain_text('Exceptions2')
        expect(accept).not_to_be_checked()
        accept.check()
        configured.write_text('{broken')
        review.click()
        expect(area).to_contain_text('The list could not be verified')
        expect(accept).to_be_checked()
        start.click()
        expect(review).to_be_focused()
        self.assertIsNone(desk.listener)
        configured.write_bytes(content)
        review.click()
        expect(area).to_contain_text(hashlib.sha256(content).hexdigest()[:16])
        expect(accept).to_be_checked()
        self.page.once('dialog',lambda dialog:dialog.dismiss())
        start.click()
        self.assertIsNone(desk.listener)
        messages = []
        def consent(dialog):
            messages.append(dialog.message)
            dialog.accept()
        self.page.once('dialog',consent)
        start.click()
        expect(area).to_contain_text('Domain blocklist is active')
        self.assertIn(hashlib.sha256(content).hexdigest()[:16],messages[0])
        configured.write_text('{broken')
        with patch.object(personal_check,'resolve_address', side_effect=AssertionError('unexpected DNS')) as dns:
            with socket.create_connection(('127.0.0.1',desk.listener.port), timeout=3) as client:
                client.sendall(sample.tunnel(sample.EXACT_BLOCKED))
                self.assertTrue(client.recv(512).startswith(b'HTTP/1.1 403'))
            dns.assert_not_called()
        expect(area).to_contain_text('Requests blocked by the domain list1', timeout=9000)
        self.assertEqual(desk.listener.total_bytes(),0)
        for marker in ('Private-Marker',configured.name,sample.EXACT_BLOCKED,sample.EXCEPT_EXACT):
            self.assertNotIn(marker, area.inner_html()+messages[0])
        self.button(area,'Stop private gateway').click()
        expect(review).to_be_visible()
        expect(accept).to_have_count(0)
        expect(area).not_to_contain_text('Domain blocklist is active')
