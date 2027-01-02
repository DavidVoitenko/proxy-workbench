"""Chrome against the real page and the real check of the file: the kit of the project, a changed one, a travel kit, a dropped one."""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.unblock.sharing import open_kit
from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support import web_support
from tests.unblock.servers import test_unblock_ui as ui
from tests.unblock.service import test_unblock_service as service_base
from tests.unblock.sharing.test_open_kit import DAY, Kits, NEWER

DROP = '''([target, name, data]) => {
  const bytes = Uint8Array.from(atob(data), letter => letter.charCodeAt(0)), transfer = new DataTransfer();
  transfer.items.add(new File([bytes], name));
  const at = document.querySelector(target);
  for (const kind of ['dragenter', 'dragover', 'drop']) at.dispatchEvent(new DragEvent(kind, {bubbles: true, cancelable: true, dataTransfer: transfer}));
}'''


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class OpenKitWindow(Kits, service_base.Case):
    route = ui.Desktop.route
    open = ui.Desktop.open
    until = ui.Desktop.until
    begin = ui.Desktop.home

    def setUp(self):
        from playwright.sync_api import sync_playwright
        super().setUp()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.keys()
        self.now = int(time.time())
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.enterContext(mock.patch.object(open_kit, '_for_here', lambda names: next(name for name in names if 'macos-arm64' in name or 'windows' in name)))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        self.browser = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
        self.addCleanup(self.browser.close)

    def start(self, width, lang, **options):
        context = self.browser.new_context(locale=lang, viewport=dict(width=width, height=900), service_workers='block', **options)
        self.addCleanup(context.close)
        self.stub = ui.Stub()
        for action in ('upload.begin', 'upload.part', 'upload.cancel', 'kit.look', 'kit.take'):
            self.stub.replies[action] = lambda body: self.service.act({key: value for key, value in body.items()})
        context.route('**/*', self.route)
        self.page = context.new_page()
        self.page.set_default_timeout(8000)
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        return self.page

    def to_the_file(self):
        """From the start page: my own proxy, what else fits, the file."""
        self.page.locator('#ob-home-own').click()
        self.page.locator('#ob-own-else > summary').click()
        self.page.locator('#ob-own-open').click()

    def give(self, path):
        self.page.locator('#ob-receive-file').set_input_files(str(path))
        self.page.locator('#ob-receive-form button[type=submit]').click()

    def no_overflow(self):
        self.assertFalse(self.page.evaluate('document.querySelector("#ob-panel").scrollWidth > document.querySelector("#ob-panel").clientWidth + 1'))

    def shot(self, name):
        folder = os.environ.get('PWB_KIT_SHOTS')
        if folder:
            self.page.screenshot(path=f'{folder}/{name}.png')

    def flow(self, width, lang, words):
        from playwright.sync_api import expect
        page = self.start(width, lang)
        self.begin()
        self.to_the_file()
        expect(page.locator('#ob-receive-file')).to_be_focused()
        self.give(self.pack(stamp=self.now - 60))
        result = page.locator('#ob-kit-result')
        expect(result).to_be_visible()
        expect(page.locator('#ob-kit-title')).to_have_text(words['genuine'])
        expect(page.locator('#ob-kit-title')).to_be_focused()
        facts = page.locator('#ob-kit-facts')
        expect(facts).to_contain_text(NEWER)
        for system in ('Windows', 'Mac (Apple M)', 'Mac (Intel)', 'Linux (x86_64)', 'Linux (ARM64)', 'Android'):
            expect(facts).to_contain_text(system)
        expect(page.locator('#ob-kit-warnings')).to_be_empty()
        self.no_overflow()
        self.shot(f'genuine-{width}-{lang}')
        page.locator('#ob-kit-actions button', has_text=words['servers']).click()
        expect(page.locator('#ob-receive-message')).to_contain_text(words['added'])
        expect(page.locator('#ob-receive-message')).to_be_in_viewport()     # The button is far below it in a narrow window.
        self.assertEqual(len(self.service.reserve.nodes()), 3)
        page.locator('#ob-kit-files label', has_text='Android').locator('input').check()
        page.locator('#ob-kit-save').click()
        expect(page.locator('#ob-kit-saved code')).to_contain_text(f'workbench-vpn-{NEWER}-android-arm64.apk')
        self.assertTrue((self.data / f'unblock/received/workbench-vpn-{NEWER}-android-arm64.apk').is_file())
        self.no_overflow()

        broken = self.home / 'broken.pwpack'
        broken.write_bytes(self.pack(stamp=self.now - 60).read_bytes().replace(NEWER.encode(), b'9.9.9', 1))
        self.give(broken)
        expect(page.locator('#ob-receive-message')).to_contain_text(words['foreign'])
        expect(result).to_be_hidden()
        self.give(self.pack('them.pwpack', key=Ed25519PrivateKey.generate(), stamp=self.now - 60))
        expect(page.locator('#ob-receive-message')).to_contain_text(words['foreign'])
        half = self.home / 'half.pwpack'
        half.write_bytes(self.pack(stamp=self.now - 60).read_bytes()[:-40])
        self.give(half)
        expect(page.locator('#ob-receive-message')).to_contain_text(words['damaged'])
        self.shot(f'damaged-{width}-{lang}')
        self.give(self.pack('old.pwpack', version='3.9.0', stamp=self.now - 5 * DAY))
        expect(page.locator('#ob-kit-warnings')).to_contain_text(words['older'])
        expect(page.locator('#ob-kit-warnings')).to_contain_text(words['expired'])
        expect(page.locator('#ob-kit-actions button')).to_have_count(0)
        expect(page.locator('#ob-kit-others')).to_be_hidden()
        self.shot(f'old-{width}-{lang}')

    def test_the_file_of_the_project_in_a_wide_window(self):
        self.flow(1440, 'en', dict(genuine='This file is from the developers', servers='Add the servers', added='Added to your reserve: 3', foreign='not from the developers',
                                   damaged='not complete', older='older than yours', expired='older than three days'))

    def test_the_file_of_the_project_in_a_narrow_window(self):
        self.flow(390, 'ru', dict(genuine='Этот файл от разработчиков', servers='Добавить серверы в запас', added='Добавлено в запас: 3', foreign='не от разработчиков',
                                  damaged='не полностью', older='старее вашей', expired='больше трёх дней'))

    def test_a_travel_kit_as_a_folder_and_a_dropped_file(self):
        from playwright.sync_api import expect
        with ThreadPoolExecutor(1) as other:            # Playwright has a loop of its own in this thread.
            other.submit(self.trip, 'kit', output='folder', stamp=self.now - 60).result()
        page = self.start(1000, 'en')
        self.begin()
        self.to_the_file()
        page.locator('#ob-kit-folder > summary').click()
        page.locator('#ob-kit-path').fill(f'"{self.home / "kit"}"')
        page.locator('#ob-kit-folder-form button').click()
        expect(page.locator('#ob-kit-title')).to_have_text('The travel kit is complete')
        # Its installer is not proved without the signed note, so it needs a second yes.
        page.locator('#ob-kit-files input').check()
        expect(page.locator('#ob-kit-save')).to_be_disabled()
        page.locator('#ob-kit-anyway').check()
        page.locator('#ob-kit-save').click()
        expect(page.locator('#ob-kit-saved code')).to_contain_text(f'proxy-workbench-{PRODUCT_VERSION}-windows-x64-setup.exe')
        self.shot('trip-1000-en')
        page.locator('#ob-close').click()
        expect(page.locator('#ob-panel')).to_be_hidden()
        # A messenger has changed the name. The first bytes say what it is.
        raw = base64.b64encode(self.pack(stamp=self.now - 30).read_bytes()).decode()
        page.evaluate(DROP, ['#ob-connect', 'kit (1).pwpack', raw])
        expect(page.locator('#ob-kit-title')).to_have_text('This file is from the developers')
        page.evaluate(DROP, ['#ob-receive', 'file.bin', raw])
        expect(page.locator('#ob-kit-title')).to_have_text('This file is from the developers')

    def test_the_own_servers_of_a_kit_need_its_password_and_a_kit_may_have_any_name(self):
        from playwright.sync_api import expect
        from tests.unblock.service.test_unblock_auto import stranger
        mine = stranger('Mine', 444)
        with ThreadPoolExecutor(1) as other:
            secret = other.submit(self.trip, 'for the sea.zip', stamp=self.now - 60, own=[type(mine)(mine.name, mine.options, 'personal')]).result()['password']
        page = self.start(1000, 'en')
        self.begin()
        raw = base64.b64encode((self.home / 'for the sea.zip').read_bytes()).decode()
        page.evaluate(DROP, ['#ob-connect', 'for the sea.zip', raw])
        expect(page.locator('#ob-kit-title')).to_have_text('The travel kit is complete')
        expect(page.locator('#ob-kit-locked')).to_be_visible()
        self.shot('locked-1000-en')
        page.locator('#ob-receive-password').fill(secret + 'x')
        page.locator('#ob-receive-form button[type=submit]').click()
        expect(page.locator('#ob-receive-message')).to_contain_text('password')
        expect(page.locator('#ob-kit-result')).to_be_hidden()
        page.locator('#ob-receive-password').fill(secret)
        page.locator('#ob-receive-form button[type=submit]').click()
        expect(page.locator('#ob-kit-facts')).to_contain_text('4, fresh')
        expect(page.locator('#ob-kit-locked')).to_be_hidden()
        self.assertEqual(page.locator('#ob-receive-password').input_value(), '')
        page.locator('#ob-kit-actions button', has_text='Add the servers').click()
        expect(page.locator('#ob-receive-message')).to_contain_text('Servers added: 1')
        expect(page.locator('#ob-receive-message')).to_contain_text('Added to your reserve: 3')
        self.assertEqual([node.source for node in self.service.store.nodes()], ['personal'])
        page.locator('#ob-kit-actions button', has_text='Add the servers').click()
        expect(page.locator('#ob-receive-message')).to_contain_text('already has these servers or newer ones')

    def test_the_program_updates_itself_out_of_the_file(self):
        from playwright.sync_api import expect
        page = self.start(1000, 'en')
        self.begin()
        page.evaluate('''() => { window.asked = []; window.pwbKitUpdate = {can: () => true, run: async version => { window.asked.push(version); return ['', 'by_hand', 'ready'][window.asked.length - 1]; }}; }''')
        self.to_the_file()
        self.give(self.pack(stamp=self.now - 60))
        go = page.locator('#ob-kit-actions button', has_text='Update the program to')
        self.shot('update-1000-en')
        go.click()
        expect(page.locator('#ob-receive-message')).to_contain_text('The update did not start')
        expect(page.locator('#ob-kit-saved code')).to_contain_text('macos-arm64.dmg')
        go.click()
        expect(page.locator('#ob-receive-message')).to_contain_text(f'Version {NEWER} is open')
        go.click()
        self.until('window.asked.length === 3')
        self.assertEqual(page.evaluate('window.asked'), [NEWER] * 3)


if __name__ == '__main__':
    unittest.main()
