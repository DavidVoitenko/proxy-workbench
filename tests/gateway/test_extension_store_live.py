"""Opt-in: the store package in a real Chromium reads the public list without a permission for its addresses.

Nothing connects to a proxy here: the browser only downloads the list from GitHub and both mirrors. It runs on GitHub in
.github/workflows/extension-try.yml with PWB_EXTENSION_NETWORK=1.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / 'packaging' / 'stores' / 'packages' / 'proxy-workbench-extension-chrome-store.zip'


@unittest.skipUnless(os.environ.get('PWB_EXTENSION_NETWORK') == '1', 'Needs a browser and the network, opt-in')
class StorePackageReadsTheList(unittest.TestCase):
    def test_every_address_of_the_list_answers_without_a_permission(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            unpacked = Path(tmp).resolve() / 'extension'
            with zipfile.ZipFile(PACKAGE) as archive:
                archive.extractall(unpacked)
            manifest = json.loads((unpacked / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['host_permissions'], ['https://www.gstatic.com/generate_204'])
            context = pw.chromium.launch_persistent_context(
                Path(tmp).resolve() / 'profile',
                executable_path=os.environ.get('PWB_EXTENSION_CHROMIUM') or pw.chromium.executable_path,
                ignore_default_args=['--disable-extensions'], chromium_sandbox=True,
                args=['--headless=new', '--no-first-run', f'--disable-extensions-except={unpacked}', f'--load-extension={unpacked}'],
            )
            try:
                page = context.new_page()
                page.goto('chrome://extensions/')
                ident = page.locator('extensions-item').filter(has_text='Proxy Workbench').get_attribute('id', timeout=20000)
                page.goto(f'chrome-extension://{ident}/shared/popup.html')
                asked = page.evaluate('chrome.permissions.getAll()')
                self.assertEqual(asked['origins'], ['https://www.gstatic.com/*'])
                self.assertEqual(sorted(asked['permissions']), sorted(manifest['permissions']))
                read = page.evaluate("""async () => Object.fromEntries(await Promise.all(
                    [...PwbConstants.PROXY_LIST_URLS, ...PwbConstants.COUNTRY_URLS, ...PwbConstants.METADATA_URLS].map(async (url) => {
                      try {
                        const answer = await fetch(url, { cache: 'no-store', credentials: 'omit', redirect: 'error' });
                        return [url, answer.ok ? (await answer.text()).length : answer.status * -1];
                      } catch (error) { return [url, String(error)]; }
                    })))""")
                print(json.dumps(read, indent=1), flush=True)
                self.assertEqual({url: size for url, size in read.items() if not isinstance(size, int) or size < 50}, {})
                answer = page.evaluate("chrome.runtime.sendMessage({ action: 'refreshList' })")
                self.assertGreater(answer['state']['listCount'], 0)
                self.assertEqual(answer['state']['status'], 'off')
            finally:
                context.close()


if __name__ == '__main__':
    unittest.main()
