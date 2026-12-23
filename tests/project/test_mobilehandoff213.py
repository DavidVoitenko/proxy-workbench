"""One automatic recovery of a lost invitation profile over loopback HTTPS."""
from contextlib import contextmanager
import json
import os
import unittest
from unittest.mock import patch

from tests.project import test_paired211 as browser, test_rollover211 as protocol


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class MobileHandoff(unittest.TestCase):
    start = browser.StalledInvite.start
    grant = browser.StalledInvite.grant
    post = browser.StalledInvite.post
    record = browser.StalledInvite.record
    issue = browser.StalledInvite.issue
    counts = protocol.LostRefresh.counts

    def setUp(self):
        browser.StalledInvite.setUp(self)
        self.subs = self.preview.subscriptions
        self.requests = []
        self.page.on('request', lambda r: self.requests.append(r) if '/sub/' in r.url else None)
        issued = self.issue('clash')
        self.key = issued['grant']['id']
        self.page.goto(issued['invitation'])
        self.page.select_option('#platform', 'android')
        with self.page.expect_response('**/claim') as claim:
            self.page.locator('#claim').click()
        self.snapshot = claim.value.json()['snapshot']

    @contextmanager
    def interrupt(self, *, twice=False):
        """The server has authorized and sent 200 headers, but the body breaks."""
        handler = self.preview.share._server.RequestHandlerClass
        original = handler._reply
        profiles = []

        def send(request, status, body=b'', mime=None, **options):
            if status != 200:
                return original(request, status, body, mime, **options)
            profiles.append(body)
            if len(profiles) > 1 and not twice:
                return original(request, status, body, mime, **options)
            write = request.wfile.write

            def partial(data):
                if data == body:
                    write(data[:5])
                    raise BrokenPipeError
                return write(data)

            with patch.object(request.wfile, 'write', partial):
                return original(request, status, body, mime, **options)

        with patch.object(handler, '_reply', send):
            yield profiles

    def verify_pair(self, kind):
        start, retry = self.requests[-2:]
        self.assertTrue(start.url == retry.url)
        initial = start.headers['x-pwb-refresh']
        self.assertTrue(initial.startswith('start ') and len(initial) == 38)
        self.assertTrue(retry.headers['x-pwb-refresh'] == 'retry ' + initial[6:])
        for request in (start, retry):
            self.assertTrue(request.headers['if-match'] == self.snapshot[kind])
            self.assertEqual(request.headers.get('x-pwb-invite-check'), '1')
            self.assertEqual(request.headers.get('x-pwb-mihomo-profile'), '1' if kind == 'startup' else None)
        self.assertFalse(self.errors)
        self.assertNotIn(initial[6:], self.page.content() + json.dumps(self.subs._store.journal()))
        self.assertTrue(self.page.evaluate('!history.state && !localStorage.length && !sessionStorage.length'))
        return initial

    def test_check_and_confirmed_download_recover_separately(self):
        from playwright.sync_api import expect
        page = self.page
        with self.interrupt() as profiles:
            page.locator('#check').click()
            expect(page.locator('#copy')).to_be_enabled()
        self.assertEqual(len(profiles), 2)
        self.assertTrue(profiles[0] == profiles[1])
        self.assertEqual(self.counts(self.key), (1, 1))
        first = self.verify_pair('profile')
        page.locator('#startup summary').click()
        page.once('dialog', lambda d: d.accept())
        with self.interrupt() as files, page.expect_download() as downloaded:
            page.locator('#download').click()
        self.assertEqual(len(files), 2)
        self.assertTrue(files[0] == files[1] == downloaded.value.path().read_bytes())
        self.assertEqual(self.counts(self.key), (2, 2))
        self.assertEqual(len(self.requests), 4)
        self.assertTrue(first != self.verify_pair('startup'))
        self.assertEqual(self.preview.share.delivery(self.key)['reply'], 'waiting')
        self.assertEqual(self.remote.get(self.requests[-1].url, headers={
            k: v for k, v in self.requests[-1].headers.items() if k.startswith('x-pwb-') or k == 'if-match'
        }).status_code, 404)

    def test_revoke_after_partial_write_before_browser_retry(self):
        from playwright.sync_api import expect
        self.issue('sing-box')  # Keep the listener open.
        statuses = []
        self.page.on('response', lambda r: statuses.append(r.status) if '/sub/' in r.url else None)

        def revoke(route):
            if route.request.headers.get('x-pwb-refresh', '').startswith('retry '):
                self.assertEqual(self.counts(self.key), (1, 0))
                self.post('revoke', id=self.key, confirm=True)
            route.continue_()

        self.page.route('**/sub/*', revoke)
        with self.interrupt() as profiles:
            self.page.locator('#check').click()
            expect(self.page.locator('#status')).to_contain_text('Не удалось сверить')
        self.assertEqual(statuses, [200, 404])
        self.assertEqual(len(profiles), 1)
        self.assertEqual(self.counts(self.key), (1, 0))
        expect(self.page.locator('#copy')).to_be_disabled()
        expect(self.page.locator('#open')).to_be_disabled()

    def test_second_interruption_is_final(self):
        from playwright.sync_api import expect
        with self.interrupt(twice=True):
            self.page.locator('#check').click()
            expect(self.page.locator('#status')).to_contain_text('Не удалось сверить')
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.counts(self.key), (1, 0))
        expect(self.page.locator('#copy')).to_be_disabled()


class PageScope(unittest.TestCase):
    setUp = protocol.LostRefresh.setUp
    start = protocol.LostRefresh.start
    grant = protocol.LostRefresh.grant
    post = protocol.LostRefresh.post
    claim = protocol.LostRefresh.claim
    record = protocol.LostRefresh.record
    activate = protocol.LostRefresh.activate
    counts = protocol.LostRefresh.counts
    refused = protocol.LostRefresh.refused

    def test_receipt_requires_same_active_page_and_snapshot(self):
        key, url = self.activate()
        tag = self.remote.get(url).headers['etag']
        page = {'X-PWB-Invite-Check': '1'}
        self.refused(url, protocol.START | page)
        page['If-Match'] = tag
        self.refused(url, protocol.START | page | {'If-None-Match': tag})
        self.assertEqual(self.remote.get(url, headers=protocol.START | page).status_code, 200)
        retry = protocol.RETRY | page
        self.refused(url, protocol.RETRY)
        self.refused(url, retry | {'If-Match': '"' + '0' * 64 + '"'})
        with patch.dict(self.preview.share.phone._peers, {key: b'wrong peer'}):
            self.refused(url, retry)
        self.assertEqual(self.remote.get(url, headers=retry).status_code, 200)
        self.assertEqual(self.counts(key), (2, 3))
        with patch.object(self.subs, '_monotonic', return_value=self.subs._monotonic() + 61):
            self.refused(url, protocol.START | page)
        self.assertEqual(self.counts(key), (2, 3))
