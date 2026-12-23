"""One confirmed offline replay from Desktop, with synthetic files and loopback only."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch_har_series as series
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.sites.test_archive232 import URL
from tests.sites.test_har234 import FIRST, SECOND, digest
from tests.sites.test_har240 import PLAIN, selection


def replay(item):
    return dict(mode='replay', before=item, confirm_replay=True)


class DesktopReplay(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(server.close)
        self.client = server.client
        self.assertIsNone(server.app.owner_fetch)

    def test_one_mock_get_exact_download_and_no_metadata(self):
        requests = []
        handle = httpx.MockTransport.handle_request

        def capture(transport, request):
            requests.append((transport, request))
            return handle(transport, request)

        with patch.object(httpx.MockTransport, 'handle_request', capture):
            for body, media, suffix in [(FIRST, 'application/json', 'json'),
                                         (FIRST.rstrip(), 'application/json', 'json'), (PLAIN, 'text/plain', 'txt')]:
                item = selection(body, plain=body == PLAIN)
                reply = self.client.post(URL, json=replay(item))
                self.assertEqual(reply.status_code, 200)
                self.assertEqual(reply.headers['cache-control'], 'no-store')
                self.assertEqual(reply.headers['content-type'], media)
                self.assertEqual(reply.headers['content-disposition'], f'attachment; filename="response.{suffix}"')
                self.assertEqual(reply.headers['content-length'], str(len(body)))
                self.assertEqual(reply.content, body.encode())
                for field in (digest(body), item['har_sha256'], 'a' * 32, 'owner.invalid'):
                    self.assertNotIn(field, str(reply.headers))
        self.assertEqual(len(requests), 3)
        for transport, request in requests:
            self.assertEqual((request.method, str(request.url), request.content), ('GET', series.REPLAY_URL, b''))
            self.assertFalse({'authorization', 'cookie', 'signature'} & set(request.headers))
            with self.assertRaises(ValueError):
                series.replay_once(transport)
        with self.assertRaises(ValueError):
            series.replay_once(None)

    def test_auth_confirmation_strict_selection_and_private_errors(self):
        first = selection()
        valid = replay(first)
        self.assertEqual(self.client.post(URL, json=valid, headers={'X-Workbench-Token': ''}).status_code, 403)
        bad = [dict(mode='replay', before=first), dict(valid, confirm_replay=1), dict(valid, confirm_replay=False),
               dict(valid, confirm_get=True), dict(valid, after=first), dict(valid, output='PRIVATE'),
               dict(valid, url='https://owner.invalid/'), dict(valid, headers={}), dict(valid, mode='exchange')]
        bad += [replay(v) for v in (dict(first, path='PRIVATE'), dict(first, har_sha256='0' * 64),
                                    dict(first, fixture_sha256=digest(SECOND)), dict(first, text_sha256=digest(PLAIN)),
                                    dict(har=first['har'], har_sha256=first['har_sha256']),
                                    selection(FIRST, plain=True), selection('{"ok":true,"secret":"PRIVATE"}'))]
        raw = first['har']
        for altered in (raw.replace('owner.invalid', 'PRIVATE'), raw.replace('Accept-Language', 'Authorization'),
                        raw.replace('"log":', '"log":"PRIVATE","log":'), raw + ' ' * 4096):
            bad.append(replay(dict(first, har=altered, har_sha256=digest(altered))))
        with patch.object(series, 'replay_once') as run:
            for payload in bad:
                reply = self.client.post(URL, json=payload)
                self.assertEqual(reply.status_code, 400)
                self.assertEqual(reply.json(), {'code': 'invalid_archive'})
                self.assertNotIn('content-disposition', reply.headers)
            run.assert_not_called()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ReplayBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_verify_cancel_replay_and_discard(self):
        from playwright.sync_api import expect
        page = self.page
        requests, downloads = [], []
        page.on('request', lambda r: requests.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        page.on('download', lambda d: downloads.append(d))
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#owner-exchange-panel')
        panel.locator('summary').click()
        view = panel.get_by_role('button', name='Verify and inspect')
        run = panel.get_by_role('button', name='Replay offline and download')
        status = panel.get_by_role('status')
        pins = panel.locator('input[type=password]')
        picker = panel.locator('input[type=file]').first
        compare = panel.get_by_role('checkbox')
        path = self.home / 'PRIVATE.har'

        for body, suffix in [(FIRST, 'json'), (PLAIN, 'txt')]:
            item = selection(body, plain=suffix == 'txt')
            path.write_bytes(item['har'].encode())
            path.chmod(0o600)
            picker.set_input_files(path)
            expect(picker).to_have_value('')
            pins.first.fill(item['har_sha256'])
            mode = 'text_sha256' if suffix == 'txt' else 'fixture_sha256'
            panel.locator('select').first.select_option(mode)
            pins.nth(1).fill('0' * 64)
            view.click()
            expect(status).to_contain_text('Verification failed')
            expect(run).to_have_count(0)
            self.assertFalse(requests)
            pins.nth(1).fill(item[mode])
            view.click()
            expect(run).to_be_visible()
            page.once('dialog', lambda dialog: dialog.dismiss())
            run.click()
            self.assertEqual(len(requests), 1)
            self.assertFalse(downloads)
            page.once('dialog', lambda dialog: dialog.accept())
            with page.expect_download() as result:
                run.click()
            expect(status).to_contain_text('SHA-256 verified')
            self.assertEqual(result.value.suggested_filename, 'response.' + suffix)
            self.assertEqual(result.value.path().read_bytes(), body.encode())
            self.assertEqual(len(downloads), 1)
            self.assertEqual(len(requests), 2)
            self.assertEqual(requests[-1].post_data_json, replay(item))
            for request in requests:
                self.assertTrue(request.url.endswith(URL))
                self.assertEqual(request.method, 'POST')
                self.assertNotIn('PRIVATE', request.post_data)
            for marker in ('PRIVATE', item['har_sha256'], item[mode]):
                self.assertNotIn(marker, panel.inner_html())
                self.assertNotIn(marker, page.evaluate('() => JSON.stringify([localStorage,sessionStorage])'))
            compare.check()
            expect(run).to_have_count(0)
            compare.uncheck()
            expect(run).to_have_count(0)
            requests.clear()
            downloads.clear()

        # Even a successful reply with the right length and wrong body cannot start a download.
        view.click()
        expect(run).to_be_visible()
        page.route('**' + URL, lambda route: route.fulfill(status=200, content_type='text/plain',
                                                            body=PLAIN.replace('hit', 'bad')))
        page.once('dialog', lambda dialog: dialog.accept())
        run.click()
        expect(status).to_contain_text('Offline replay failed')
        expect(run).to_have_count(0)
        self.assertFalse(downloads)
        page.unroute('**' + URL)
        view.click()
        expect(run).to_be_visible()

        # A reply arriving after Clear must not restore the report or start a download.
        pending = []
        page.route('**' + URL, lambda route: pending.append(route))
        page.once('dialog', lambda dialog: dialog.accept())
        run.click()
        expect(run).to_be_disabled()
        panel.get_by_role('button', name='Clear').click()
        expect(run).to_have_count(0)
        with page.expect_response('**' + URL):
            pending[0].fulfill(status=200, content_type='text/plain', body=PLAIN)
        expect(pins.first).to_have_value('')
        expect(status).to_be_empty()
        self.assertFalse(downloads)
