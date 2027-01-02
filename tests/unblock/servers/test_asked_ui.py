# SPDX-License-Identifier: GPL-3.0-only
"""The page "What the program contacted": grouping, bidi, copy, mounts, Arabic RTL at 390px."""
import os
import unittest

from tests.unblock.servers import test_unblock_ui as ui


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class AskedUiTests(unittest.TestCase):
    route, until, last = ui.Desktop.route, ui.Desktop.until, ui.Desktop.last

    def setUp(self):
        ui.Desktop.setUp(self)
        self.stub.state.update(
            auto=dict(asked=True, running=False, steps=[], code=None, network=None, installing=False, address_open=False),
            truth=dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False),
            capabilities=dict(device=True),
        )
        self.reply = dict(
            ok=True,
            started_at=1790000000,
            more=3,
            search_included=True,
            core_check_host='www.gstatic.com',
            rows=[
                dict(host='raw.githubusercontent.com', count=2, first=1790000010, last=1790000050, direct=True, reason='lists'),
                dict(host='api.github.com', count=1, first=1790000020, last=1790000060, direct=False, reason='updates'),
                dict(host='unlisted.example', count=4, first=1790000030, last=1790000070, direct=True, reason='unknown'),
            ],
        )
        self.stub.replies['asked'] = lambda body: self.reply

    def open(self, place='?ob=asked', lang='ru', width=1280, height=800):
        self.page.set_viewport_size(dict(width=width, height=height))
        self.page.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-lang', '{lang}') }} catch {{}}")
        self.page.goto(self.url + place + '#unblock')
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        return self.page.locator('#ob-asked')

    def test_russian_page_groups_marks_notes_and_copy(self):
        from playwright.sync_api import expect
        sheet = self.open(lang='ru')
        expect(sheet.locator('#ob-asked-lead')).to_contain_text('Список лежит в памяти и исчезает, когда программа закрывается.')
        groups = sheet.locator('.ob-asked-group')
        expect(groups).to_have_count(3)
        expect(groups.nth(0).locator('h3')).to_have_text('Списки серверов и прокси')
        expect(groups.nth(1).locator('h3')).to_have_text('Обновления программы')
        expect(groups.nth(2).locator('h3')).to_have_text('Причина не записана')

        first_host = groups.nth(0).locator('bdi.ob-asked-host')
        expect(first_host).to_have_text('raw.githubusercontent.com')
        expect(first_host).to_have_attribute('dir', 'ltr')
        expect(groups.nth(0)).to_contain_text('напрямую')
        expect(groups.nth(1)).to_contain_text('через VPN')
        expect(groups.nth(2)).to_contain_text('×4')

        expect(sheet.locator('#ob-asked-more')).to_contain_text('3')
        expect(sheet.locator('#ob-asked-core-note')).to_contain_text('Ядро VPN (Mihomo) работает отдельно.')
        expect(sheet.locator('#ob-asked-core-note bdi')).to_have_text('www.gstatic.com')
        expect(sheet.locator('#ob-asked-core-note bdi')).to_have_attribute('dir', 'ltr')
        expect(sheet.locator('#ob-asked-search-note')).to_be_hidden()

        sheet.locator('#ob-asked-copy').click()
        self.until('typeof window.fixtureCopy === "string"')
        copied = self.page.evaluate('window.fixtureCopy')
        self.assertIn('raw.githubusercontent.com', copied)
        self.assertIn('Причина не записана', copied)
        self.assertIn('через VPN', copied)
        self.assertNotIn('workspace.', copied)

    def test_tile_after_safe_and_link_inside_safe_open_page(self):
        from playwright.sync_api import expect
        self.open('?ob=ways', lang='ru')
        adjacent = self.page.evaluate("""() => {
            const safe = document.querySelector('.ob-tiles [data-ob-open="safe"]');
            return safe && safe.nextElementSibling ? safe.nextElementSibling.id : '';
        }""")
        self.assertEqual(adjacent, 'ob-asked-tile')
        self.page.locator('#ob-asked-tile').click()
        expect(self.page.locator('#ob-asked')).to_be_visible()

        self.open('?ob=safe', lang='ru')
        link = self.page.locator('#ob-safe #ob-asked-from-safe')
        expect(link).to_be_visible()
        link.click()
        expect(self.page.locator('#ob-asked')).to_be_visible()

    def test_arabic_rtl_at_390px_has_no_overflow(self):
        from playwright.sync_api import expect
        sheet = self.open(place='?ob=asked', lang='ar', width=390, height=844)
        expect(sheet.locator('.ob-asked-row')).to_have_count(3)
        self.assertEqual(self.page.evaluate('document.documentElement.dir'), 'rtl')
        hosts_ltr = self.page.evaluate("""() =>
            [...document.querySelectorAll('#ob-asked bdi.ob-asked-host')].every(el => el.getAttribute('dir') === 'ltr')
        """)
        self.assertTrue(hosts_ltr)
        overflow = self.page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
        self.assertLessEqual(overflow, 0)
        sheet_overflow = sheet.evaluate('el => el.scrollWidth - el.clientWidth')
        self.assertLessEqual(sheet_overflow, 0)
        self.assertNotRegex(sheet.inner_text(), r'workspace\.|undefined')

    def test_dark_theme_vpn_contrast_and_arabic_rtl_390px_host_alignment(self):
        from playwright.sync_api import expect
        sheet = self.open(place='?ob=asked', lang='ru', width=1280, height=800)
        expect(sheet.locator('.ob-asked-vpn')).to_be_visible()
        self.page.evaluate("document.documentElement.dataset.theme = 'dark'")
        vpn_color = sheet.locator('.ob-asked-vpn').evaluate("el => getComputedStyle(el).color")
        parts = [int(x) for x in vpn_color.replace('rgba(', '').replace('rgb(', '').rstrip(')').split(',')[:3]]
        self.assertGreaterEqual(parts[1], 180, f'Dark theme .ob-asked-vpn color too dark: {vpn_color}')

        self.page.goto('about:blank')
        sheet = self.open(place='?ob=asked', lang='ar', width=390, height=844)
        expect(sheet.locator('.ob-asked-row')).to_have_count(3)
        self.assertEqual(self.page.evaluate('document.documentElement.dir'), 'rtl')
        offsets = self.page.evaluate("""() =>
            [...document.querySelectorAll('#ob-asked .ob-asked-row')].map(row => {
                const host = row.querySelector('bdi.ob-asked-host');
                return row.getBoundingClientRect().right - host.getBoundingClientRect().right;
            })
        """)
        for gap in offsets:
            self.assertLessEqual(gap, 4, f'Host not right-aligned in Arabic RTL 390px: offsets={offsets}')


if __name__ == '__main__':
    unittest.main()
