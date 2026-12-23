"""Owner Desktop export with synthetic files, pinned lists and loopback-only Chrome."""
import base64
import os
from pathlib import Path
import secrets
import subprocess
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import android_pool, node_port
from proxy_workbench.vpn import core as vpn_core
from tests.vpn.clients import test_androidpool160 as cli, test_androidpool219 as pool
from tests.vpn.clients import test_node230 as files, test_pool239 as mixed


def check_android_reader(home, path, phrase):
    # Use the same Android reader and tamper checks as the CLI fixture. Neither
    # the phrase nor the reference TXT is placed in a file or a command line.
    tools = Path(os.environ['JAVA_HOME']) / 'bin'
    src = Path(__file__).resolve().parents[3] / 'native' / 'android-vpn'
    invalid = home / 'duplicate.pwb'
    invalid.write_bytes(android_pool.encrypt(vpn_core.PrivateConfig(pool.EXPORT * 2), phrase).to_bytes())
    subprocess.run([tools / 'javac', '-encoding', 'UTF-8', '-d', home, src / 'src/state/Lang.java', src / 'src/servers/Pool.java',
                    src / 'src/servers/PoolFile.java', src / 'tests/unit/servers/PoolFileTest.java'], check=True, timeout=60)
    subprocess.run([tools / 'java', '-cp', home, 'org.proxyworkbench.vpn.servers.PoolFileTest', path, invalid],
                   input=phrase.encode() + b'\n' + pool.EXPORT, check=True, timeout=60)


@unittest.skipUnless(cli.POSIX, 'non-root POSIX')
class Files(unittest.TestCase):
    attach = files.Exports.attach
    request = files.Exports.request
    begin = files.Exports.begin
    finish = files.Exports.finish

    def setUp(self):
        files.Exports.setUp(self)
        self.finish(self.request('preview', **self.spec))
        self.source = {k: self.spec[k] for k in ('path', 'target', 'add_conf')}
        self.source.update(batch=self.request('results')['results']['batch'], rows='3,1')
        self.phrase = secrets.token_urlsafe(24)
        self.grants = dict(confirm=True, confirm_credentials=True, confirm_device_pool=True)
        self.protection = dict(passphrase=self.phrase, confirm_encryption=True)
        self.probe.reset_mock()
        prompt = self.enterContext(patch.object(node_port, '_android_passphrase', side_effect=AssertionError))
        self.addCleanup(prompt.assert_not_called)

    def plan(self):
        review = self.request('android_preview', **self.source, encrypt_android_pool=True)
        self.assertEqual((review['encrypted'], review['filename']), (True, 'pool.pwb'))
        return review['confirmation']

    def test_strict_grants_format_and_secret_only_in_final_post(self):
        for fields in (dict(passphrase=self.phrase), dict(confirm_encryption=True),
                       dict(encrypt_android_pool=1), dict(encrypt_android_pool=False)):
            self.assertFalse(self.request('android_preview', **self.source, **fields)['ok'])
        plain = self.request('android_preview', **self.source)
        self.assertEqual((plain['encrypted'], plain['filename']), (False, 'pool.txt'))
        self.assertFalse(self.request('android_download', confirmation=plain['confirmation'],
                                      **self.grants, **self.protection)['ok'])
        accept = self.grants | self.protection
        for key in accept:
            token = self.plan()
            bad = accept.copy()
            del bad[key]
            self.assertFalse(self.request('android_download', confirmation=token, **bad)['ok'])
            self.assertFalse(self.request('android_download', confirmation=token, **accept)['ok'])
        for value in (None, True, 1, [], 'x' * 15, 'x' * 129, ' ' * 20, self.phrase + '\n'):
            result = self.request('android_download', confirmation=self.plan(), **self.grants,
                                  passphrase=value, confirm_encryption=True)
            self.assertEqual(result, dict(ok=False, state='error', code='invalid_passphrase'))
        token = self.plan()
        self.request('discard', confirmation=token)
        self.assertFalse(self.request('android_download', confirmation=token, **accept)['ok'])
        token = self.plan()
        self.panel.review[1].encrypt_android_pool = False
        self.assertEqual(self.request('android_download', confirmation=token, **self.grants)['code'], 'review_changed')
        self.probe.assert_not_called()

    def test_failure_does_not_issue_plaintext_or_retain_secret(self):
        with patch.object(android_pool, 'encrypt', side_effect=ValueError(self.phrase)):
            result = self.request('android_download', confirmation=self.plan(), **self.grants, **self.protection)
        self.assertEqual(result, dict(ok=False, state='error', code='unavailable'))
        self.probe.assert_not_called()
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        self.assertEqual(self.request('android_download', confirmation=self.plan(), **self.grants, **self.protection),
                         dict(ok=False, state='android_failed'))
        self.assertIsNone(self.panel.password)
        self.assertIsNone(self.panel.review)
        self.assertNotIn(self.phrase, str(vars(self.panel.batch)))
        self.assertFalse(list(self.home.glob('**/pool.*')))

    def test_multiple_local_files_and_one_use_ciphertext(self):
        token = self.plan()
        result = self.request('android_download', confirmation=token, **self.grants, **self.protection)
        data = base64.b64decode(result.pop('profile_base64'), validate=True)
        self.assertEqual(result, dict(ok=True, state='android_exported', encrypted=True))
        self.assertEqual(cli.decrypt(data, self.phrase), pool.EXPORT)
        self.assertFalse(self.request('android_download', confirmation=token, **self.grants, **self.protection)['ok'])
        for action in ('status', 'results'):
            snapshot = self.request(action)
            self.assertFalse({'profile', 'profile_base64', 'passphrase'} & snapshot.keys())
            self.assertNotIn(self.phrase, str(snapshot))
        self.assertEqual(self.probe.call_count, 2)


@unittest.skipUnless(cli.POSIX, 'non-root POSIX')
class Mixed(unittest.TestCase):
    setUp = mixed.DesktopPool.setUp
    attach = mixed.DesktopPool.attach
    request = mixed.DesktopPool.request
    prepare = mixed.DesktopPool.prepare
    plan = mixed.DesktopPool.plan
    approve = mixed.DesktopPool.approve
    finish = mixed.DesktopPool.finish
    check = mixed.DesktopPool.check
    checked = mixed.DesktopPool.checked
    download = mixed.DesktopPool.download
    review = mixed.DesktopPool.review
    export = mixed.DesktopPool.export

    def test_both_approvals_bind_format_before_any_get(self):
        self.checked()
        first = self.plan('android_preview', encrypt_android_pool=True)
        self.assertEqual(first['filename'], 'pool.pwb')
        self.panel.review[1].encrypt_android_pool = False
        self.approve(first)
        self.finish()
        self.assertEqual(self.request('status')['code'], 'review_changed')
        self.get.assert_not_called()
        self.checked()
        second = self.review('android_preview', encrypt_android_pool=True)
        self.assertEqual(second['filename'], 'pool.pwb')
        self.get.reset_mock()
        self.panel.review[1].encrypt_android_pool = False
        self.assertEqual(self.export(second)['code'], 'review_changed')
        self.get.assert_not_called()
        second = self.review('android_preview', encrypt_android_pool=True)
        self.get.reset_mock()
        self.assertEqual(self.export(second, confirm_encryption=True, passphrase='short')['code'], 'invalid_passphrase')
        self.get.assert_not_called()
        self.probe.assert_not_called()

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_cancel_switch_format_and_import_exact_download(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.panel = self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        area = page.locator('#node-port')
        phrase = 'Фраза 🔒 ' + secrets.token_urlsafe(24)
        downloads, sent, leaked = [], [], []

        def observe(request):
            if phrase in request.url:
                leaked.append('url')
            if request.url.endswith('/api/node-port') and request.method == 'POST':
                body = request.post_data_json
                if 'passphrase' in body:
                    sent.append((body['action'], body['passphrase'] == phrase))
                if phrase in str({k: v for k, v in body.items() if k != 'passphrase'}):
                    leaked.append('other fields')

        page.on('request', observe)
        page.on('console', lambda message: leaked.append('console') if phrase in message.text else None)
        page.on('download', lambda item: downloads.append(item.suggested_filename))

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        consent = area.get_by_role('checkbox', name='I manage')
        area.locator('select').select_option('mixed_check')
        area.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        for i, entry in enumerate(self.sources):
            if i:
                button('Add subscription' if len(entry) == 3 else 'Add local node file').click()
            area.get_by_label('Full path to your private').nth(i).fill(entry[0])
            if len(entry) == 3:
                area.get_by_label(f'File {i+1} · Subscription · Subscription hostname').fill(entry[1])
                area.get_by_label(f'File {i+1} · Subscription · Expected SHA-256').fill(entry[2])
        button('Review sources').click()
        fetch = button('Fetch lists for review')
        consent.check()
        fetch.click()
        consent.check()
        button('Fetch again and check nodes').click()
        button('Android pool').click()
        encrypt = area.get_by_label('Encrypt the Android pool')
        expect(encrypt).to_be_checked()
        encrypt.uncheck()
        button('Cancel').click()
        button('Android pool').click()
        expect(encrypt).to_be_checked()
        area.get_by_label('Trojan row numbers in import order').fill('2,1')
        save = button('Recheck and download pool.pwb')
        fields = area.locator('input[type=password]')
        for step in ('cancel', 'toggle', 'save'):
            button('Review Android pool').click()
            expect(area).to_contain_text('Android pool.pwb · Row order 2 → 1')
            expect(fields).to_have_count(0)
            consent.check()
            fetch.click()
            expect(save).to_be_disabled()
            expect(fields).to_have_count(2)
            for field in (fields.first, fields.last):
                expect(field).to_have_value('')
                expect(field).to_have_attribute('autocomplete', 'new-password')
            consent.check()
            area.get_by_label('I understand that the Android').check()
            area.get_by_label('The file includes').check()
            fields.first.fill(phrase)
            fields.last.fill(phrase)
            expect(save).to_be_disabled()
            fields.last.fill(phrase + 'x')
            area.get_by_label('I approve saving the encrypted').check()
            expect(save).to_be_disabled()
            fields.last.fill(phrase)
            expect(save).to_be_enabled()
            if step == 'save':
                break
            with page.expect_response('**/api/node-port'):
                if step == 'cancel':
                    button('Cancel').click()
                else:
                    encrypt.uncheck()
                    expect(button('Recheck and download pool.txt')).to_be_hidden()
                    encrypt.check()
            expect(fields).to_have_count(0)
            self.assertEqual((sent, downloads), ([], []))
        with page.expect_download() as downloaded, page.expect_response('**/api/node-port') as response:
            save.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        self.assertEqual(downloads, ['pool.pwb'])
        self.assertEqual(sent, [('android_download', True)])
        self.assertEqual(leaked, [])
        expect(fields).to_have_count(0)
        expect(area.get_by_role('status')).to_contain_text('Download requested')
        stored = page.evaluate('JSON.stringify([localStorage, sessionStorage])')
        self.assertNotIn(phrase, stored + page.content() + response.value.text())
        path = downloaded.value.path()
        data = path.read_bytes()
        self.assertEqual(data[:8], android_pool.MAGIC)
        self.assertNotIn(b'trojan://', data)
        self.assertEqual(cli.decrypt(data, phrase), pool.EXPORT)
        for file in self.home.rglob('*'):
            if file.is_file():
                self.assertFalse(phrase.encode() in file.read_bytes())
        if os.getenv('JAVA_HOME'):
            check_android_reader(self.home, path, phrase)
