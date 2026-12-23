"""Desktop PAC replacement and rollback through the real loopback site."""
import base64
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.support import web_support
from tests.support.offline_guard import offline_network

OFFICE = 'https://office.corp.example:8443'
REMOTE = 'https://remote.corp.example:9443'
APP, DOCS = 'app.team.example', 'docs.team.example'
OLD = (b'\xef\xbb\xbffunction FindProxyForURL(url,host){\r\n'
       b' if(host==="docs.team.example") return "DIRECT";\r\n'
       b' return "HTTPS office.corp.example:8443";\r\n}')
NEW = b'function FindProxyForURL(url,host){\n return "HTTPS remote.corp.example:9443";\n}'


def pin(data):
    return hashlib.sha256(data).hexdigest()


def upload(data):
    return dict(pac_base64=base64.b64encode(data).decode('ascii'), confirm_sha256=pin(data))


class DesktopRotation(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.data / 'corporate-pac' / 'proxy.pac'
        self.path.parent.mkdir(mode=0o700)
        self.path.write_bytes(OLD)
        self.path.chmod(0o600)
        self.backup = self.path.with_name(f'previous-{pin(OLD)}.pac')
        self.web = web_support.ServerFixture(self.data)
        self.addCleanup(self.web.close)
        self.desk = self.web.app.personal
        self.desk._factory = lambda: None
        self.preview = dict(action='rotation-preview', restore=False, expect_proxy=OFFICE, approved_proxy=REMOTE,
                            confirm_owned_host=[APP, DOCS], previous_direct_positions=[2], direct_positions=[],
                            expect_pac_sha256=pin(OLD), **upload(NEW))
        self.restore = dict(action='rotation-preview', restore=True, expect_proxy=REMOTE, approved_proxy=OFFICE,
                            confirm_owned_host=[APP, DOCS], previous_direct_positions=[], direct_positions=[2],
                            expect_pac_sha256=pin(NEW), confirm_sha256=pin(OLD))

    def post(self, payload, status=200):
        response = self.web.client.post('/api/personal/corporate-pac', json=payload)
        self.assertEqual(response.status_code, status, response.text)
        for marker in ('FindProxyForURL', str(self.data), 'team.example', 'corp.example', 'secret',
                       self.preview['pac_base64']):
            self.assertNotIn(marker, response.text)
        return response.json()

    def approve(self, body):
        result = self.post(body)
        self.assertFalse(result['applied'])
        self.assertEqual(result['rows'][0]['change'], 'proxy_changed')
        self.assertEqual(result['rows'][1]['change'], 'new_direct' if body['restore'] else 'to_proxy')
        self.assertNotIn(APP, repr(self.desk._pac_rotation))
        return dict(body, action='rotation-apply', review=result['review'], confirm=True)

    def test_strict_offline_review_and_unique_approval(self):
        for changes in (dict(path=str(self.backup)), dict(pac_url='https://pac.corp.example/'),
                        dict(approved_proxy='https://secret@remote.corp.example:9443'),
                        dict(approved_proxy=OFFICE), dict(expect_pac_sha256='0'*64), dict(confirm_sha256='../proxy'),
                        dict(confirm_owned_host=[APP, APP]), dict(previous_direct_positions=[]),
                        dict(previous_direct_positions=[True]), dict(direct_positions=[1]),
                        dict(restore=True), dict(restore=0), dict(pac_base64='%%%'),
                        upload(NEW.replace(b'return', b'if(isResolvable(host))return')),
                        upload(NEW.replace(b'return', b'if(host==="app.team.example") return')),
                        upload(NEW.replace(b'return', b'if(false)return "PROXY other.example:80"; return')),
                        upload(NEW.ljust(65537))):
            self.post(dict(self.preview, **changes), 400)
        for change in (dict(confirm=1), dict(review='wrong')):
            self.post(dict(self.approve(self.preview), **change), 400)
        for change in (upload(NEW + b' '), dict(confirm_owned_host=['other.team.example', DOCS])):
            self.post(dict(self.approve(self.preview), **change), 409)
        token = self.approve(self.preview)
        with patch.object(self.desk, 'listener', object()):
            self.post(token, 409)
        self.post(token, 400)
        token = self.approve(self.preview)
        self.path.rename(self.path.with_suffix('.orig'))
        self.path.write_bytes(OLD)
        self.path.chmod(0o600)
        self.post(token, 409)
        self.post(token, 400)
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.path.read_bytes(), OLD)
        self.assertIsNone(self.desk.listener)

    def test_backup_cannot_be_overwritten_or_substituted(self):
        self.backup.write_bytes(b'wrong')
        self.backup.chmod(0o600)
        self.post(self.approve(self.preview), 400)
        self.assertEqual(self.backup.read_bytes(), b'wrong')
        self.assertEqual(self.path.read_bytes(), OLD)
        self.backup.write_bytes(OLD)
        approved = self.approve(self.preview)
        self.assertEqual(self.post(approved)['backup_sha256'], pin(OLD))
        self.post(approved, 400)
        self.post(dict(self.restore, pac_base64=self.preview['pac_base64']), 400)
        self.post(dict(self.restore, confirm_sha256='../proxy'), 400)
        rollback = self.approve(self.restore)
        original = self.backup.rename(self.backup.with_suffix('.original'))
        self.backup.write_bytes(OLD)
        self.backup.chmod(0o600)
        self.post(rollback, 409)
        self.backup.write_bytes(NEW)
        self.post(self.restore, 400)
        if os.name == 'posix':
            self.backup.rename(self.backup.with_suffix('.invalid'))
            self.backup.symlink_to(original)
            self.post(self.restore, 400)
        self.assertEqual(self.path.read_bytes(), NEW)
        self.assertFalse(self.path.with_name(f'previous-{pin(NEW)}.pac').exists())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_replace_max_size_and_restore_exact_bytes(self):
        from playwright.sync_api import expect, sync_playwright
        url = f'http://127.0.0.1:{self.web.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(url + '#gateway')
        panel = page.locator('#corporate-pac')
        panel.get_by_role('button', name='Check port and accounts').click()
        candidate = NEW.ljust(65536)
        for restore in (False, True):
            before, after = (candidate, OLD) if restore else (OLD, candidate)
            current, replacement = (REMOTE, OFFICE) if restore else (OFFICE, REMOTE)
            panel.get_by_role('button', name='Restore a PAC backup' if restore else 'Change corporate proxy').click()
            panel.get_by_label('Current proxy (').fill(current)
            panel.get_by_label('Installed PAC SHA-256').fill(pin(before))
            panel.get_by_label('Replacement proxy (').fill(replacement)
            panel.get_by_label('Backup PAC SHA-256' if restore else 'Replacement PAC SHA-256').fill(pin(after))
            if not restore:
                panel.get_by_label('Approved local PAC file').set_input_files(
                    dict(name='local.pac', mimeType='application/octet-stream', buffer=candidate))
            panel.get_by_label('Your DNS names').fill(APP + '\n' + DOCS)
            panel.get_by_label('Replacement DIRECT names' if restore else 'Current DIRECT names').fill(DOCS)
            panel.get_by_role('button', name='Review offline').click()
            expect(panel.locator('.field-grid code').first).to_have_text(current)
            expect(panel).to_contain_text(replacement)
            expect(panel.locator('li').nth(1)).to_contain_text('DIRECT')
            self.assertEqual(self.path.read_bytes(), before)
            backup = self.path.with_name(f'previous-{pin(before)}.pac')
            self.assertFalse(backup.exists())
            apply = panel.get_by_role('button', name='Back up and replace PAC')
            expect(apply).to_be_disabled()
            panel.get_by_role('checkbox', name='I control these names').check()
            apply.click()
            expect(panel.get_by_role('status')).to_contain_text('Backup restored' if restore else 'PAC replaced')
            expect(panel).not_to_contain_text(APP)
            self.assertEqual(self.path.read_bytes(), after)
            self.assertEqual(backup.read_bytes(), before)
            self.assertIsNone(self.desk.listener)
