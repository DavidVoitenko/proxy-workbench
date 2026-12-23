"""Owner-only Desktop compatibility, local HTTP and optional real Chrome."""
from dataclasses import replace
import hashlib
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import compat
from proxy_workbench.vpn.clients.sing_box_pins import SING, SING_VERSION
from tests.vpn import test_vpn_preview as fixture


SERVER = json.dumps(dict(schema=1, serverVersion='1.19.35',
                         minClientVer={'mihomo': '1.19.35', 'sing-box': '1.13.0'}))
URL = fixture.URL


class ClientVersions(unittest.TestCase):
    def setUp(self):
        case = fixture.DesktopPreview()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.http = case.start()
        self.desktop = case.server.app.vpn_preview
        self.base = f'http://127.0.0.1:{case.server.server.server_port}/'
        self.issue = dict(action='issue', selection=case.grant(), minutes=15, confirm=True,
                          include_credentials=True, confirm_credentials=True,
                          delivery_revision=self.owner(dict(action='status'))['delivery']['revision'])
        self.urls = [self.owner(dict(self.issue, format=kind))['url']
                     for kind in ('sing-box', 'clash', 'sing-box')]
        self.store = self.desktop.subscriptions._store
        self.request = self.prepare()

    def owner(self, body, status=200):
        response = self.http.post(URL, json=body)
        self.assertEqual(response.status_code, status, response.json().get('code'))
        self.assertIn('no-store', response.headers['cache-control'])
        return response.json()

    def prepare(self):
        state = self.owner(dict(action='status'))
        data = state['devices']
        self.rows = data['client_requirements']['devices']
        clients = []
        for row in self.rows:
            program = row['client'] and row['client']['program']
            clients.append(dict(program=program, version='1.19.35' if program == 'mihomo' else '1.14.9')
                           if program else None)
        return dict(action='subscription-compat', delivery_revision=state['delivery']['revision'],
                    requirements_revision=data['requirements_revision'], server_json=SERVER, clients=clients)

    def test_current_owner_only_all_rows_no_delivery(self):
        self.assertEqual(self.http.post(URL, json=self.request, headers={'X-Workbench-Token': ''}).status_code, 403)
        before = self.store.journal()
        with patch.object(self.store, 'authorize', side_effect=AssertionError), \
                patch.object(self.desktop.subscriptions._pool, 'resolve', side_effect=AssertionError):
            result = self.owner(self.request)
            self.assertEqual(result['code'], 'versions_match')
            self.assertFalse(result['import_verified'])
            self.assertEqual([row['id'] for row in result['devices']], [row['id'] for row in self.rows])
            for marker in (*self.urls, fixture.HOST, fixture.USER, fixture.SECRET, 'acc_', 'pwg_', 'credentials'):
                self.assertNotIn(marker, json.dumps(result))
            clients = [None, dict(program='sing-box', version='1.14.9'), dict(program='sing-box', version='1.10.0')]
            report = self.owner(dict(self.request, clients=clients))
            self.assertEqual([row['reasons'] for row in report['devices']],
                             [['missing_client'], ['wrong_program'], ['version_too_old']])
            self.assertEqual(self.store.journal(), before)
        self.owner(dict(self.issue, format='links'))
        self.owner(self.request, 409)
        report = self.owner(self.prepare())
        self.assertEqual(report['devices'][-1]['reasons'], ['unversioned_format'])
        self.assertFalse(report['ok'])

    def test_reject_forgery_extra_fields_and_malformed_policy(self):
        for change in (dict(id=self.rows[0]['id']), dict(devices=self.rows), dict(confirm=True),
                       dict(import_verified=True), dict(path='/private/server.json')):
            self.assertEqual(self.owner(dict(self.request, **change), 400)['code'], 'invalid_request')
        for key in ('delivery_revision', 'requirements_revision'):
            self.owner(dict(self.request, **{key:'0' * 64}), 409)
        first = self.request['clients'][0]
        for clients in ([], [None] * 4, [dict(first, id=self.rows[0]['id']), None, None],
                        [dict(first, version='https://private.invalid/'), None, None], [True] * 3):
            error = self.owner(dict(self.request, clients=clients), 400)
            self.assertEqual(error['code'], 'invalid_client')
            self.assertNotIn('private.invalid', json.dumps(error))
        for raw in (None, SERVER + ' ' * 4096, SERVER.replace('1,', '1.0,'),
                    SERVER.replace('1,', '1, "schema":1,'), SERVER.replace('mihomo', 'private.invalid'),
                    SERVER.replace('1.13.0', '1.13.0+private.invalid'), json.loads(SERVER)):
            error = self.owner(dict(self.request, server_json=raw), 400)
            self.assertEqual(error['code'], 'invalid_server_requirements')
            self.assertNotIn('private.invalid', json.dumps(error))

    def test_known_digest_is_the_only_file_field_and_reuses_all_row_checks(self):
        pin = SING['linux-arm64']
        proposal = dict(observed_sha256=pin.sha256)
        request = dict(self.request, clients=[proposal, proposal, self.request['clients'][2]])
        report = self.owner(request)
        self.assertNotIn(pin.sha256, json.dumps(report))
        first, second, third = report['devices']
        self.assertEqual((first['proposed_program'], first['proposed_version'], first['proposed_platform']),
                         ('sing-box', SING_VERSION, 'linux-arm64'))
        self.assertFalse(first['reasons'])
        self.assertEqual(second['reasons'], ['wrong_program'])
        self.assertNotIn('proposed_platform', third)
        for forged in (dict(proposal, program='mihomo'), dict(proposal, version='1.12.0'),
                       dict(proposal, path='private'), dict(observed_sha256=pin.archive_sha256),
                       dict(observed_sha256=['x']), dict(observed_sha256='0' * 64)):
            error = self.owner(dict(request, clients=[forged, None, None]), 400)
            self.assertEqual(error['code'], 'invalid_client')
        self.store.revoke(first['id'])
        self.owner(request, 409)

    def test_renew_expire_and_revoke_during_comparison(self):
        key = self.rows[0]['id']
        self.owner(dict(action='renew', id=key, minutes=5, confirm=True,
                        delivery_revision=self.request['delivery_revision']))
        self.owner(self.request, 409)
        request = self.prepare()
        with patch.object(self.desktop, '_clock', lambda: time.time() + 301):
            self.owner(request, 409)
        original = compat.compare_active

        def revoke(*args):
            result = original(*args)
            self.store.revoke(key)
            return result

        with patch.object(compat, 'compare_active', revoke):
            self.assertEqual(self.owner(request, 409)['code'], 'preview_expired')
        self.assertEqual(len(self.owner(self.prepare())['devices']), 2)
        self.owner(dict(self.issue, format='sing-box'))
        # Even the same number of rows and same formats cannot reuse the old answers.
        self.owner(request, 409)
        self.assertTrue(self.owner(self.prepare())['ok'])

    def open_comparison(self):
        from playwright.sync_api import sync_playwright

        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_()
                      if route.request.url.startswith(self.base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(7000)
        requests = []
        page.on('request', lambda req: requests.append(req.post_data_json) if req.url.endswith(URL) else None)
        page.goto(self.base + '#sources')
        panel = page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        header = panel.get_by_text('Compare active client versions', exact=True)
        header.click()
        group = panel.locator('details').filter(has=page.get_by_text('Compare active client versions', exact=True))
        return page, group, header, requests

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome')
    def test_browser_core_selection_replacement_and_manual_return(self):
        from playwright.sync_api import expect

        page, group, _, requests = self.open_comparison()
        raw = b'synthetic-sing-box'
        digest = hashlib.sha256(raw).hexdigest()
        self.enterContext(patch.dict(SING, {'linux-arm64': replace(SING['linux-arm64'], sha256=digest)}))
        chosen = dict(name='private-mihomo.exe', mimeType='application/octet-stream', buffer=raw)
        all_posts = []
        page.on('request', lambda q: all_posts.append(q.post_data) if q.method == 'POST' else None)
        files = group.locator('input[type=file]')
        expect(files).to_have_count(4)
        files.first.set_input_files(dict(name='server.json', mimeType='application/json', buffer=SERVER.encode()))
        check = group.get_by_role('button', name='Check all versions')
        versions = group.get_by_role('textbox')
        for i, client in enumerate(self.request['clients']):
            versions.nth(i).fill(client['version'])
        files.nth(1).set_input_files(dict(chosen, buffer=b'unknown'))
        expect(versions.first).to_be_disabled()
        expect(versions.first).to_have_value('')
        check.click()
        expect(group).to_contain_text('Review the subscriptions marked above')
        self.assertFalse(any(q['action'] == 'subscription-compat' for q in requests))
        files.nth(1).set_input_files(chosen)
        files.nth(2).set_input_files(chosen)
        check.click()
        expect(group).to_contain_text('The selected core does not match this format')
        expect(group).to_contain_text('Release identified by SHA-256 · sing-box · ' + SING_VERSION + ' · linux-arm64')
        group.locator('button').filter(has_text=self.rows[1]['id'][-8:]).click()
        expect(versions.nth(1)).to_be_enabled()
        versions.nth(1).fill('1.19.35')
        check.click()
        expect(group).to_contain_text('All versions match')
        submitted = [q for q in requests if q['action'] == 'subscription-compat'][-1]
        self.assertEqual(submitted['clients'], [dict(observed_sha256=digest), *self.request['clients'][1:]])
        for marker in ('private-mihomo', raw.decode(), hashlib.sha256(b'unknown').hexdigest()):
            self.assertNotIn(marker, json.dumps(all_posts))

        # Change the selected bytes between the browser hash and the Desktop response.
        page.evaluate("""() => {
          const read = File.prototype.arrayBuffer;
          let reads = 0;
          File.prototype.arrayBuffer = async function() {
            const bytes = await read.call(this);
            if (this.name === 'private-mihomo.exe' && ++reads === 2) new Uint8Array(bytes)[0] ^= 1;
            return bytes;
          };
        }""")
        check.click()
        expect(group).to_contain_text('Selection changed or unreadable')
        expect(group).not_to_contain_text('All versions match')
        self.store.revoke(self.rows[0]['id'])
        expect(group).to_contain_text('Subscriptions have changed', timeout=8000)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome')
    def test_local_browser_rejects_secrets_and_invalidates_open_report(self):
        from playwright.sync_api import expect

        _, group, header, requests = self.open_comparison()
        file = group.get_by_label('Server requirements (server.json)', exact=True)
        check = group.get_by_role('button', name='Check all versions')
        for content in ('{"password":"private.invalid"}', SERVER.replace('1,', '"private.invalid", "schema":1,'),
                        SERVER + ' ' * 4096):
            file.set_input_files(dict(name='server.json', mimeType='application/json', buffer=content.encode()))
            check.click()
            expect(group).to_contain_text('Choose a valid UTF-8 server.json')
        file.set_input_files(dict(name='server.json', mimeType='application/json', buffer=SERVER.encode()))
        version = group.get_by_role('textbox')
        expect(version).to_have_count(3)
        version.first.fill('https://private.invalid/')
        check.click()
        expect(group).to_contain_text('Use X.Y.Z')
        self.assertNotIn('private.invalid', json.dumps(requests))
        self.assertFalse(any(req['action'] == 'subscription-compat' for req in requests))
        version.first.fill('1.12.0')
        check.click()
        expect(group).to_contain_text('Version below the minimum')
        expect(group).to_contain_text('Enter the version from the device')
        for i, value in enumerate(self.request['clients']):
            version.nth(i).fill(value['version'])
        expect(group).not_to_contain_text('Version below the minimum')
        check.click()
        expect(group).to_contain_text('All versions match')
        expect(group).to_contain_text('Import and connectivity are unverified')
        self.assertEqual([req for req in requests if req['action'] == 'subscription-compat'][-1], self.request)
        self.store.revoke(self.rows[0]['id'])
        expect(group).to_contain_text('Subscriptions have changed', timeout=8000)
        expect(group).not_to_contain_text('All versions match')
        group.get_by_role('button').click()
        header.click()
        expect(version).to_have_count(2)
        with patch.object(self.desktop, '_clock', lambda: time.time() + 901):
            expect(group).to_contain_text('Subscriptions have changed', timeout=8000)
