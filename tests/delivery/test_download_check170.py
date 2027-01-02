"""Desktop compares selected bytes against the two bundled release lists."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from zipfile import ZipFile

from proxy_workbench.delivery import portable_verify
from tests.support import web_support as web
from tests.support.offline_guard import offline_network
from tests.project.test_check_download import checker
from tests.project.test_package_files import SPECS, packed_by
from tests.web.test_wheel_tools131 import sample_wheel


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (ROOT / 'proxy_workbench/ui/version-notice.js').read_text(encoding='utf-8')
RELEASES = {'3.2.0': 12, '3.1.0': 20}


def snapshot(version):
    return (ROOT / 'docs' / f'checksums-v{version}.txt').read_bytes()


class DownloadChecks(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def test_packaged_and_served_lists_match_the_originals(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = self.enterContext(closing(web.ServerFixture(folder)))
        wheel = self.enterContext(ZipFile(sample_wheel()))
        packed = {spec: packed_by(spec) for spec in SPECS}
        self.assertEqual({spec.stem for spec in (ROOT / 'packaging').glob('*.spec')}, set(SPECS))
        for version, count in RELEASES.items():
            name = f'checksums-v{version}.txt'
            original = snapshot(version)
            error, entries = checker._entries(original)
            self.assertIsNone(error)
            self.assertEqual(len(entries), count)
            self.assertEqual(len(set(entries.values())), count)
            pin = hashlib.sha256(original.replace(b'\r\n', b'\n')).hexdigest()
            self.assertIn(f"['{version}', '{pin}']", SCRIPT)
            self.assertIn(f'docs/{name}', portable_verify.STATIC)
            self.assertEqual(wheel.read(f'proxy_workbench/demo/{name}'), original)
            for spec in SPECS:
                self.assertEqual(packed[spec][f'proxy_workbench/demo/{name}'], ROOT / 'docs' / name)
            reply = server.client.get('/' + name, headers={'X-Workbench-Token': ''})
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.content, original)
        self.assertEqual(server.client.get('/checksums-v4.0.0.txt', headers={'X-Workbench-Token': ''}).status_code, 403)

    def test_portable_packages_keep_both_lists_or_legacy_layout(self):
        def inspect(files):
            archive = portable_verify.archive_bytes({**files, portable_verify.MANIFEST: portable_verify.manifest_for(files)})
            return portable_verify.inspect_zip(archive)

        files = {name: b'fixture' for name in portable_verify.REQUIRED}
        for version in RELEASES:
            files[f'proxy_workbench/demo/checksums-v{version}.txt'] = snapshot(version)
        self.assertEqual(inspect(files)['files'], len(files))
        del files['proxy_workbench/demo/checksums-v3.1.0.txt']
        with self.assertRaises(ValueError):
            inspect(files)
        del files['proxy_workbench/demo/checksums-v3.2.0.txt']
        self.assertEqual(inspect(files)['files'], len(files))

    def test_exact_inventory_or_selection(self):
        web.node_ok(web.js_slice('function compareDownloads(', '// Keep the dialog', SCRIPT) + """
const assert = require('node:assert/strict');
const entries = new Map([['a', 'one'], ['b', 'two']]);
const first = {name:'a', actual:'one'}, second = {name:'b', actual:'two'};
const check = (files, whole = true) => compareDownloads(entries, files, whole);
assert.equal(check([]).ok, false);
assert.equal(check([], false).ok, false);
assert.equal(check([second, first]).ok, true);
assert.equal(check([first], false).ok, true);
assert.equal(check([first]).ok, false);
assert.equal(check([first]).rows[1].code, 'missing');
for (const [file, code] of [
  [{name:'A', actual:'one'}, 'renamed'], [{name:'a', actual:'two'}, 'renamed'],
  [{name:'a', actual:'wrong'}, 'changed'], [{name:'other', actual:'wrong'}, 'unknown'],
  [{name:'a', code:'unreadable'}, 'unreadable'], [{name:'a', code:'duplicate'}, 'duplicate']
]) {
  const report = check([file], false);
  assert.equal(report.ok, false);
  assert.equal(report.rows[0].code, code);
  assert.equal(check([first, second, file]).ok, false);
}
""")

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_desktop_checks_locally_and_rejects_replaced_list(self):
        from playwright.sync_api import expect, sync_playwright
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = home / 'data'
        env = dict(os.environ, HOME=str(home), CFFIXED_USER_HOME=str(home), PROXY_WORKBENCH_LANG='en',
                   PROXY_WORKBENCH_DATA=str(data), PROXY_WORKBENCH_CACHE=str(home / 'cache'),
                   PROXY_WORKBENCH_LOGS=str(home / 'logs'), PROXY_WORKBENCH_SYSTEM_PROXY='0',
                   PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring')
        launch = ("from proxy_workbench.base import local_network; local_network.route_addresses=lambda: (); "
                  "from proxy_workbench.__main__ import main; raise SystemExit(main())")
        desktop = self.enterContext(subprocess.Popen(
            [sys.executable, '-B', '-c', launch, '--no-browser', '--no-tray', '--no-api', '--no-gateway',
             '--port', '0', '--data', str(data)], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL))
        self.addCleanup(desktop.terminate)
        marker = data / 'gui-address.json'
        deadline = time.monotonic() + 30
        while not marker.exists() and desktop.poll() is None and time.monotonic() < deadline:
            time.sleep(.05)
        base = f"http://127.0.0.1:{json.loads(marker.read_text())['port']}/"
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        failures = []
        page.on('pageerror', lambda error: failures.append(str(error)))
        page.on('download', lambda download: failures.append('download'))
        page.goto(base + '#help')
        if not page.get_by_role('button', name='Check downloads offline').is_visible():     # One fold deeper now.
            page.locator('summary', has_text='Signed catalog and file check').first.click()
        page.get_by_role('button', name='Check downloads offline').click()
        panel = page.locator('#download-check')
        expect(panel).to_contain_text('build attestation')
        files = panel.locator('input[type=file]')
        whole = panel.get_by_role('checkbox')
        status = panel.get_by_role('status')
        expect(files).to_be_enabled()
        # The original SHA256SUMS attachment can be reconstructed without binaries.
        _, entries = checker._entries(snapshot('3.2.0'))
        pin = entries.pop('SHA256SUMS')
        content = ''.join(f'{entries[name]}  {name}\n' for name in sorted(entries)).encode()

        def file(name, body=content):
            return dict(name=name, mimeType='application/octet-stream', buffer=body)

        sent = []
        page.on('request', lambda request: sent.append((request.url, request.post_data_buffer)))
        with page.expect_file_chooser() as picker:
            files.click()
        picker.value.set_files(file('SHA256SUMS'))
        expect(status).to_contain_text('Selected files match')
        whole.check()
        expect(status).to_contain_text('Check failed')
        expect(panel.locator('li')).to_have_count(12)
        expect(panel.locator('li').filter(has_text='Missing')).to_have_count(11)
        whole.uncheck()
        files.set_input_files([file('sha256sums'), file('SHA256SUMS', b'changed-bytes-canary'),
                               file('<img src=x>', b'unknown')])
        expect(panel).to_contain_text('Renamed. Contents match SHA256SUMS')
        expect(panel).to_contain_text('SHA-256 mismatch')
        expect(panel).to_contain_text('Name absent')
        expect(panel.locator('img')).to_have_count(0)
        expect(panel.locator('li').nth(1)).to_contain_text(pin)
        files.set_input_files([file('SHA256SUMS'), file('SHA256SUMS')])
        expect(panel.locator('li').filter(has_text='Duplicate name')).to_have_count(2)
        panel.locator('select').select_option('3.1.0')
        expect(files).to_be_enabled()
        expect(panel.locator('li')).to_have_count(0)
        whole.check()
        expect(panel.locator('li')).to_have_count(20)
        files.set_input_files(file('proxy-workbench-cli.exe', b'changed-bytes-canary'))
        expect(status).to_contain_text('Check failed')
        expect(panel).to_contain_text('SHA-256 mismatch')
        self.assertNotIn('changed-bytes-canary', str(sent))
        self.assertNotIn('sha256sums', str(sent).lower())
        self.assertNotIn(pin, str(sent))
        self.assertNotIn(hashlib.sha256(b'changed-bytes-canary').hexdigest(), str(sent))
        self.assertNotIn(content, [body for _, body in sent])
        page.route('**/checksums-v3.2.0.txt', lambda route: route.fulfill(body='0' * 64 + '  fake\n'))
        panel.locator('select').select_option('3.2.0')
        expect(status).to_contain_text('The files could not be checked.')
        expect(files).to_be_disabled()
        expect(panel.locator('li')).to_have_count(0)
        panel.get_by_role('button', name='Close').click()
        expect(panel).to_have_count(0)
        self.assertEqual(failures, [])
