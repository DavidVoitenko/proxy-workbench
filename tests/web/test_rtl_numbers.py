"""A number whose digits roll one by one reads the same way on an Arabic, a Persian and an Urdu page."""
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / 'frontend/app/kit-micro.js'


class RtlNumbers(unittest.TestCase):
    def test_the_digits_have_a_direction_of_their_own(self):
        source = KIT.read_text(encoding='utf-8')
        body = source[source.index('function createRollingNumber('):source.index('function createTimer(')]
        self.assertLess(body.index("el.dir = 'ltr'"), body.index('function makeSlot'))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'needs Chrome')
    def test_twenty_is_no_zero_two(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            chrome = playwright.chromium.launch(channel='chrome', headless=True)
            page = chrome.new_page(reduced_motion='reduce')
            page.set_content('<html lang="ar" dir="rtl"><style>.pw-num { display: inline-flex }</style><p><span id="number"></span></p>')
            page.add_script_tag(content=KIT.read_text(encoding='utf-8'))
            seen = page.evaluate("""() => {
              const number = document.querySelector('#number');
              PWKit.createRollingNumber(number, {initial: 0}).set(1204);
              return [...number.querySelectorAll('.pw-num-slot')].sort((one, two) => one.getBoundingClientRect().left - two.getBoundingClientRect().left)
                .map(slot => slot.textContent).join('');
            }""")
            chrome.close()
        self.assertEqual(seen, '1204')


if __name__ == '__main__':
    unittest.main()
