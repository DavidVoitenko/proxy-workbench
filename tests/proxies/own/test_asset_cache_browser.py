"""Opt-in cache controls in Chrome, a real private listener and one inert HTTP responder."""
import os
import select
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import check as personal_check
from tests.proxies.own import test_personal_asset_cache as cache
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own.test_provider_limits import PASSED


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class AssetCacheBrowser(unittest.TestCase):
    # PersonalBrowser installs offline_network and allows Chrome to reach only this GUI.
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)
    add = cache.PrivateCacheTests.add
    check = cache.PrivateCacheTests.check
    send = cache.PrivateCacheTests.send
    upstream_request = cache.PrivateCacheTests.upstream_request
    reply = cache.PrivateCacheTests.reply
    read = cache.PrivateCacheTests.read
    wait = cache.PrivateCacheTests.wait
    forward = cache.PrivateCacheTests.forward

    def test_explicit_origins_confirmation_local_hit_and_stop(self):
        from playwright.sync_api import expect

        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        self.upstream.settimeout(3)
        resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.desk = self.server.app.personal
        access = self.add('Example', 'sample-user')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(access)
            self.desk.worker.join(3)
        self.assertFalse(self.desk.running)

        page = self.page
        area = page.locator('#personal-proxies')
        self.button(area, 'My proxies').click()
        selected = area.locator('tbody input[type=checkbox]').first
        selected.check()
        enable = area.get_by_role('checkbox', name='Cache public HTTP assets for this connection', exact=True)
        origins = area.get_by_label('My HTTP sites, one origin per line', exact=True)
        start = self.button(area, 'Start private gateway')
        stop = self.button(area, 'Stop private gateway')
        requests, dialogs = [], []
        accept = True

        def consent(dialog):
            dialogs.append(dialog.message)
            dialog.accept() if accept else dialog.dismiss()

        page.on('dialog', consent)
        page.on('request', lambda req: requests.append(req.post_data_json)
                if req.url.endswith('/api/personal/connect') else None)
        expect(enable).not_to_be_checked()
        expect(origins).to_be_hidden()
        enable.press('Space')
        expect(origins).to_be_visible()
        origins.fill(cache.ORIGIN)
        enable.uncheck()
        expect(origins).to_be_hidden()
        expect(origins).to_have_value('')
        with page.expect_response('**/api/personal/connect') as plain:
            start.click()
        expect(stop).to_be_visible()
        self.assertNotIn('asset_cache_origins', requests[0])
        self.assertNotIn('asset_cache', plain.value.json()['listener'])
        self.assertNotIn(cache.ORIGIN, dialogs[0])
        expect(area).not_to_contain_text('Cache hits')
        stop.click()
        expect(enable).to_be_visible()
        selected.check()
        enable.check()

        accept = False
        for invalid in ('', 'https://static.invalid', cache.ORIGIN + '\nhttp://STATIC.invalid:80',
                        'http://user:hidden-secret@static.invalid', cache.ORIGIN + '/logo.png',
                        cache.ORIGIN + '/', cache.ORIGIN + '?id=1',
                        '\n'.join(f'http://s{i}.invalid' for i in range(9))):
            with self.subTest(origin=invalid):
                origins.fill(invalid)
                start.click()
                expect(origins).to_be_focused()
                expect(area.get_by_role('status').filter(has_text='Enter 1–8 distinct HTTP origins')).to_be_visible()
                self.assertEqual((len(dialogs), len(requests)), (1, 1))
                self.assertIsNone(self.desk.listener)

        typed = 'http://STATIC.invalid:80'
        origins.fill(typed)
        start.click()
        self.assertEqual((len(dialogs), len(requests)), (2, 1))
        self.assertIn('Allow in-memory caching for these HTTP sites on this connection?', dialogs[-1])
        self.assertEqual(dialogs[-1].splitlines()[-1], cache.ORIGIN)
        expect(selected).to_be_checked()
        expect(enable).to_be_checked()
        expect(origins).to_have_value(typed)
        self.assertIsNone(self.desk.listener)
        resolve.assert_not_awaited()

        accept = True
        with page.expect_response('**/api/personal/connect') as approved:
            start.press('Enter')
        expect(stop).to_be_visible()
        self.assertEqual((len(dialogs), len(requests)), (3, 2))
        self.assertEqual(dialogs[-2], dialogs[-1])
        self.assertEqual(requests[-1], dict(ids=[access], confirm=True, asset_cache_origins=[cache.ORIGIN]))
        self.assertEqual(approved.value.json()['listener']['asset_cache'], cache.EMPTY)
        expect(enable).to_have_count(0)
        expect(origins).to_have_count(0)

        def counter(title, value):
            field = area.locator('.imp-counter').filter(has_text=title).locator('b')
            expect(field).to_have_text(str(value), timeout=9000)

        for title in ('Cache hits', 'Cache misses', 'Cached files'):
            counter(title, 0)
        counter('Cache size', '0 B')
        self.listener = self.desk.listener
        self.forward()
        self.assertEqual(self.read(self.send()), b'public-asset')
        resolve.assert_awaited_once()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        counter('Cache hits', 1)
        counter('Cache misses', 1)
        counter('Cached files', 1)
        size = self.listener.info()['asset_cache']['bytes']
        self.assertGreater(size, 0)
        counter('Cache size', f'{size} B')
        for marker in ('hidden-secret', 'private-password', 'static.invalid', '/logo.png', 'public-asset'):
            self.assertNotIn(marker, area.inner_html() + approved.value.text())
        replay = self.button(area, 'Replay offline')
        expect(replay).to_be_enabled()
        accept = False
        replay.click()
        self.assertFalse(self.listener.gateway.asset_cache.replay_only)
        accept = True
        with page.expect_response('**/api/personal/asset-replay') as frozen:
            replay.click()
        self.assertTrue(frozen.value.json()['entered'])
        expect(area).to_contain_text('Offline replay is on.')
        expect(replay).to_be_hidden()
        self.assertEqual(self.read(self.send()), b'public-asset')
        self.read(self.send('/missing.png'), 504)
        counter('Offline misses', 1)
        resolve.assert_awaited_once()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        stop.click()
        expect(enable).to_be_visible()
        expect(enable).not_to_be_checked()
        expect(origins).to_be_hidden()
        expect(origins).to_have_value('')
        expect(area).not_to_contain_text('Cache hits')
        self.assertIsNone(self.desk.listener)
