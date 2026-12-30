"""Browser test for the one-click travel kit section (#ob-tripkit) and All Tools tile."""
from __future__ import annotations

import os
import unittest

from tests.unblock.servers import test_unblock_ui as internet


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TripKitBrowserTests(unittest.TestCase):
    route, until, open, section, last = (
        internet.Desktop.route,
        internet.Desktop.until,
        internet.Desktop.open,
        internet.Desktop.section,
        internet.Desktop.last,
    )

    def setUp(self):
        internet.Desktop.setUp(self)
        self.stub.replies['tripkit.plan'] = lambda data: dict(
            ok=True,
            country=data['country'],
            format=data['format'],
            language=data.get('language', 'en'),
            include_iphone=data.get('iphone', True),
            total_bytes=12_345_678,
            download_bytes=12_000_000,
            exact=False,
            verification='ed25519+release_checksum+sha256',
            items=[
                dict(kind='servers', name='servers/DE.txt + fresh.txt + trip-de.pwopen', bytes=184_320, cached=False),
                dict(kind='installer', platform='windows-x64', name='proxy-workbench-test-windows-x64-setup.exe', bytes=12_000_000, cached=False),
                dict(kind='iphone', name='iphone/iphone-de-singbox.json + clash.yaml', bytes=98_304, cached=False),
                dict(kind='memo', name='README-en.html + README-en.txt + SHA256SUMS.txt', bytes=24_576, cached=False),
            ],
        )
        self.stub.replies['tripkit.build'] = lambda data: dict(
            ok=True,
            path='/data/unblock/handoff/trip-kit-de-abcd.zip',
            format=data['format'],
            country=data['country'],
            size=12_100_000,
            servers=4,
            country_servers=2,
            memo='README-en.html',
            password='ABCDE-FGHIJ-KLMNP-QRSTV',
            verified=True,
        )

    def test_tripkit_preview_invalidation_build_and_all_tools_tile(self):
        from playwright.sync_api import expect

        self.open()
        area = self.section('tripkit')
        expect(area.locator('#ob-tripkit-review')).to_be_hidden()
        expect(area.locator('#ob-tripkit-build')).to_be_disabled()

        review = area.locator('#ob-tripkit-review')
        # Submitting without a country shows in-app error message
        area.locator('#ob-tripkit-preview').click()
        expect(area.locator('#ob-tripkit-message')).to_contain_text('Choose a valid two-letter country code.')
        expect(review).to_be_hidden()

        # Select country and Windows installer
        area.locator('#ob-tripkit-country').select_option('DE')
        area.locator('#ob-tripkit-apps input[value="windows-x64"]').check()
        area.locator('#ob-tripkit-preview').click()

        expect(review).to_be_visible()
        expect(review).to_contain_text('12 MB')
        expect(review).to_contain_text('Digital signatures and checksums')
        expect(review).not_to_contain_text('ed25519+')
        expect(review).to_contain_text('Windows')
        expect(review).to_contain_text('Fresh signed server list')
        expect(review).to_contain_text('iPhone setup files')
        expect(area.locator('#ob-tripkit-build')).to_be_enabled()
        self.assertEqual(self.last('tripkit.plan')['country'], 'DE')
        self.assertEqual(self.last('tripkit.plan')['platforms'], ['windows-x64'])

        # Changing any option clears the preview so stale settings cannot build
        area.locator('#ob-tripkit-format').select_option('folder')
        expect(review).to_be_hidden()
        expect(area.locator('#ob-tripkit-build')).to_be_disabled()

        # Re-preview and build
        area.locator('#ob-tripkit-preview').click()
        expect(review).to_be_visible()
        area.locator('#ob-tripkit-build').click()

        result = area.locator('#ob-tripkit-result')
        expect(result).to_be_visible()
        expect(result).to_contain_text('trip-kit-de-abcd.zip')
        expect(result).to_contain_text('ABCDE-FGHIJ-KLMNP-QRSTV')
        expect(result.get_by_role('button', name='Show in folder')).to_be_visible()
        self.assertTrue(self.last('tripkit.build')['consent'])
        self.assertEqual(self.last('tripkit.build')['format'], 'folder')

        # Copy button reports status inside #ob-tripkit-message, NOT #ob-handoff-message
        self.page.evaluate("() => { Object.defineProperty(navigator.clipboard, 'writeText', {value: async () => {}, configurable: true}); }")
        result.get_by_role('button', name='Copy').first.click()
        expect(area.locator('#ob-tripkit-message')).to_contain_text('Copied')
        expect(self.page.locator('#ob-handoff-message')).to_be_empty()

        # In-flight race condition: changing country while plan runs discards stale preview
        import threading
        entered = threading.Event()
        release = threading.Event()
        def slow_plan(data):
            entered.set()
            release.wait(5)
            return dict(
                ok=True, country=data['country'], format=data['format'],
                language='en', include_iphone=True, total_bytes=1000, download_bytes=1000,
                exact=False, verification='ed25519+release_checksum+sha256', items=[],
            )
        self.stub.replies['tripkit.plan'] = slow_plan
        area.locator('#ob-tripkit-preview').click()
        self.assertTrue(entered.wait(5))
        area.locator('#ob-tripkit-country').select_option('NL')
        release.set()
        self.page.wait_for_timeout(300)
        expect(review).to_be_hidden()
        expect(area.locator('#ob-tripkit-build')).to_be_disabled()

        # Verify All Tools tile navigates to #ob-tripkit
        self.page.goto(self.url + '#tools', timeout=30000)
        tile = self.page.locator('#tools-groups [data-tool="tripkit"]')
        expect(tile).to_be_visible()
        tile.click()
        self.until("currentTab === 'unblock' && document.querySelector('#ob-tripkit').open")


if __name__ == '__main__':
    unittest.main()
