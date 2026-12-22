"""Opt-in desktop checks. Only the disposable loopback Workbench is reachable."""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from tests import web_support
from tests.offline_guard import offline_network


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PersonalBrowser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.server.app.personal._factory = lambda: None
        self.server.app.personal.schedule.background = False
        url = f'http://127.0.0.1:{self.server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block', accept_downloads=True)
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        self.page = context.new_page()
        self.page.set_default_timeout(10000)
        failures = []
        self.page.on('pageerror', lambda error: failures.append(type(error).__name__))
        self.page.on('response', lambda response: failures.append(response.status) if response.status >= 400 else None)
        self.addCleanup(self.assertEqual, failures, [])
        self.page.goto(url + '#sources')
        web_support.unfold(self.page, 'sources')        # The own lists stand behind "More settings".

    @staticmethod
    def button(root, name):
        return root.get_by_role('button', name=name, exact=True)

    def test_gallery_import_and_safe_reuse(self):
        from playwright.sync_api import expect
        from proxy_workbench import profiles
        area = self.page.locator('#profile-gallery')
        self.button(area, 'Browse profiles').click()
        area.get_by_label('Bundled profile').select_option('demo-status-page')
        expect(area).to_contain_text('Example with test addresses')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        self.button(area, 'Import profile').click()
        expect(area.get_by_role('status')).to_be_empty()
        self.page.on('dialog', lambda dialog: dialog.accept())
        self.button(area, 'Import profile').click()
        expect(area.get_by_role('status')).to_contain_text('Profile saved')
        identifier = area.get_by_role('status').locator('code').inner_text()
        self.button(area, 'Import profile').click()
        expect(area.get_by_role('status')).to_contain_text('An identical profile is already installed')
        store = profiles.open_store(self.home)
        try:
            self.assertEqual(len(store.list()), 1)
            self.assertEqual(store.get(identifier).revision, 1)
        finally:
            store.close()

    def test_renew_and_label_an_existing_local_subscription(self):
        from playwright.sync_api import expect
        from proxy_workbench import personal_history
        import httpx
        desk = self.server.app.personal
        ticket = desk.handle('preview', dict(text='http://owner.invalid:8123'))['ticket']
        row = desk.handle('import', dict(ticket=ticket, storage='session', provider='Local'))['items'][0]
        conn = desk._db['session']
        stamp = time.time()
        self.assertTrue(personal_history.record(conn, row['id'], row['revision'],
                                                'https://service.invalid/ready','passed',10,stamp))
        conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?", (stamp,row['id']))
        panel = self.page.locator('#vpn-preview')
        self.button(panel, 'VPN setup').click()
        self.button(panel, 'Check component files').click()
        expect(panel).to_contain_text('Selected version')
        panel.get_by_role('checkbox', name=f"Local · {row['id'][-10:]} · 10 ms", exact=True).check()
        panel.get_by_label('I trust these personal proxies for this operation.').check()
        self.button(panel, 'Check export formats').click()
        expect(panel).to_contain_text('Compatible entries 1')
        expect(panel).to_contain_text('Skipped entries 0')
        expect(panel).to_contain_text('These counts describe profile compatibility.')
        panel.get_by_label('I trust these personal proxies for this operation.').check()
        self.page.on('dialog', lambda dialog: dialog.accept())
        self.button(panel, 'Create local subscription').click()
        link = panel.get_by_label('Copy this link now. It will not be shown again.')
        expect(link).to_be_visible()
        original = link.input_value()
        panel.get_by_label('Device name ·').fill('Kitchen tablet')
        panel.get_by_role('button', name='Save name ·').click()
        expect(panel).to_contain_text('Device name saved')
        panel.get_by_label('Minutes from now ·').fill('75')
        panel.get_by_role('button', name='Change lifetime ·').click()
        expect(panel).to_contain_text('Lifetime updated')
        self.assertEqual(link.input_value(), original)
        state = self.server.client.post('/api/personal/vpn-preview', json={'action':'status'}).json()
        served, = state['devices']['served']
        self.assertEqual(served['device_name'], 'Kitchen tablet')
        self.assertGreater(served['grant']['expires_at'], stamp + 74 * 60)
        with httpx.Client(timeout=3, trust_env=False) as reader:
            delivery = reader.get(original)
            self.assertEqual(delivery.status_code, 200)
            self.assertNotIn('Kitchen tablet', delivery.text)
        history = panel.locator('details').filter(has_text='Subscription activity').last
        history.locator('summary').first.click()
        self.button(history, 'Read activity').click()
        expect(history).to_contain_text('Profiles sent 1')
        self.button(panel, 'Revoke all subscriptions').click()
        expect(link).to_have_count(0)
        expect(panel).to_contain_text('No active subscriptions.')

    def test_separate_leak_files_require_one_observation_pair_and_policy(self):
        from playwright.sync_api import expect
        from tests.test_vpn_leak_pair import documents
        panel = self.page.locator('#vpn-preview')
        self.button(panel, 'VPN setup').click()
        area = panel.locator('details').filter(has_text='Compare two separate snapshots').last
        area.locator('summary').first.click()
        files = area.locator('input[type=file]')
        analyze = self.button(area, 'Analyze selected files')
        for i, doc in enumerate(documents(time.time())):
            expect(analyze).to_be_disabled()
            files.nth(i).set_input_files(dict(name=f'{i}.json', mimeType='application/json',
                                              buffer=json.dumps(doc).encode()))
        analyze.click()
        expect(area).to_contain_text('Synthetic observations only')
        with self.page.expect_download() as downloading:
            self.button(area, 'Download redacted checks').click()
        report = downloading.value.path().read_text()
        self.assertNotIn('PRIVATE', report)
        self.assertFalse(json.loads(report)['can_enable_tunnel'])
        files.first.set_input_files([])
        expect(analyze).to_be_disabled()
        expect(self.button(area, 'Download redacted checks')).to_have_count(0)

    def test_separate_browser_observations_fill_only_missing_channels_for_the_same_run(self):
        from playwright.sync_api import expect
        from tests.test_vpn_leak_pair import split_documents

        panel = self.page.locator('#vpn-preview')
        self.button(panel, 'VPN setup').click()
        area = panel.locator('details').filter(has_text='Compare two separate snapshots').last
        area.locator('summary').first.click()
        files = area.locator('input[type=file]')
        analyze = self.button(area, 'Analyze selected files')

        def upload(index, document):
            files.nth(index).set_input_files(dict(name=f'{index}.json', mimeType='application/json',
                                                  buffer=json.dumps(document).encode()))

        def compare():
            with self.page.expect_response(lambda r: r.url.endswith('/api/personal/vpn-preview')
                                           and r.request.post_data_json.get('action') == 'paired-evidence') as result:
                analyze.click()
            self.assertEqual(result.value.status, 200)
            report = result.value.json()
            self.assertFalse(report['can_enable_tunnel'])
            for marker in ('PRIVATE', '192.0.', '198.51.', '203.0.', '2001:'):
                self.assertNotIn(marker, json.dumps(report))
            return report['checks']['leaks']

        *required, browser_before, browser_after = split_documents(time.time())
        for index, document in enumerate(required):
            upload(index, document)
        upload(3, browser_before)
        partial = compare()
        self.assertEqual(partial['channels']['webrtc']['after_state'], 'unknown')
        self.assertFalse(partial['complete'])
        expect(area).to_contain_text('No confirmed observation')
        upload(4, browser_after)
        complete = compare()
        self.assertTrue(complete['complete'])
        self.assertEqual(complete['channels']['webrtc']['state'], 'passed')
        expect(area).to_contain_text('WebRTC · No leak observed in this sample')
        upload(4, dict(browser_after, run_id='other'))
        expect(self.button(area, 'Download redacted checks')).to_have_count(0)
        self.assertEqual(compare()['code'], 'invalid_input')

    def test_redacted_export_is_invalidated_by_a_new_file(self):
        from playwright.sync_api import expect
        from tests.test_vpn_conflicts import LINUX_CONFLICT
        from tests.test_vpn_leaks import paired
        panel = self.page.locator('#vpn-preview')
        self.button(panel, 'VPN setup').click()
        area = panel.locator('details').filter(has_text='Review leak and route evidence').last
        area.locator('summary').first.click()
        analyze = self.button(area, 'Analyze selected files')
        expect(analyze).to_be_disabled()
        files = area.locator('input[type=file]')
        files.first.set_input_files(dict(name='evidence.json', mimeType='application/json',
                                         buffer=json.dumps(paired()).encode()))
        files.last.set_input_files(dict(name='routes.txt', mimeType='text/plain', buffer=LINUX_CONFLICT.encode()))
        analyze.click()
        expect(area).to_contain_text('Synthetic observations only')
        expect(area).to_contain_text('Route conflict detected')
        download = self.button(area, 'Download redacted checks')
        with self.page.expect_download() as downloading:
            download.click()
        raw = downloading.value.path().read_bytes()
        self.assertNotIn(b'192.0.2.', raw)
        self.assertNotIn(b'routes.txt', raw)
        result = json.loads(raw)
        self.assertFalse(result['can_enable_tunnel'])
        self.assertEqual(result['checks']['conflicts']['code'], 'conflict_signal')
        files.first.set_input_files([])
        expect(download).to_have_count(0)
        files.last.set_input_files([])
        expect(analyze).to_be_disabled()

    def test_device_log_and_platform_review_never_enable_a_tunnel(self):
        from playwright.sync_api import expect
        from tests.test_vpn_platform_evidence import document, run
        panel = self.page.locator('#vpn-preview')
        self.button(panel, 'VPN setup').click()
        history = panel.locator('details').filter(has_text='Subscription activity').last
        history.locator('summary').first.click()
        self.button(history, 'Read activity').click()
        expect(history).to_contain_text('No recorded subscriptions.')
        self.assertFalse((self.home / 'vpn-grants').exists())
        area = panel.locator('details').filter(has_text='Review platform tests').last
        area.locator('summary').first.click()
        analyze = self.button(area, 'Analyze selected files')
        expect(analyze).to_be_disabled()
        payload = document([run('macos', 'route_conflicts')])
        file = area.locator('input[type=file]')
        file.set_input_files(dict(name='evidence.json', mimeType='application/json', buffer=json.dumps(payload).encode()))
        analyze.click()
        expect(area).to_contain_text('Required observations are missing')
        expect(area).to_contain_text('Windows')
        expect(area).to_contain_text('macOS')
        expect(area).to_contain_text('Linux')
        download = self.button(area, 'Download redacted checks')
        with self.page.expect_download() as downloading:
            download.click()
        report = downloading.value.path().read_text()
        self.assertFalse(json.loads(report)['can_enable_tunnel'])
        self.assertNotIn('iface-private', report)
        self.assertNotIn(payload['subject']['app_revision'], report)
        file.set_input_files([])
        expect(download).to_have_count(0)

    def test_seller_preview_sync_and_removal_review_from_sources(self):
        import httpx
        from playwright.sync_api import expect
        from tests.test_proxyseller import KEY, LOGIN, PASSWORD, account, record
        replies = [account(record(1), record(2)), account(record(1))]
        calls = []

        def respond(request):
            self.assertEqual(request.method, 'GET')
            self.assertEqual(request.url.host, 'proxy-seller.com')
            calls.append(request.url.host)
            return httpx.Response(200, json=replies.pop(0))

        self.server.app.personal.sync.transport = httpx.MockTransport(respond)
        panel = self.page.locator('#personal-providers')
        providers = panel.get_by_role('button', name='Providers · Webshare')
        expect(providers).to_contain_text('Proxy-Seller')
        providers.click()
        panel.locator('select:has(option[value=proxyseller])').select_option('proxyseller')
        field = panel.get_by_label('Proxy-Seller API key', exact=True)
        expect(panel).to_contain_text('HTTPS path')
        field.fill(KEY)
        self.button(panel, 'Preview list').click()
        expect(self.button(panel, 'Connect and import')).to_be_visible()
        expect(field).to_have_value('')
        self.assertEqual(self.server.app.personal.handle('list', {})['items'], [])
        self.button(panel, 'Connect and import').click()
        expect(panel).to_contain_text('Managed entries 2')
        self.button(panel, 'Refresh Proxy-Seller').click()
        apply = self.button(panel, 'Apply changes')
        expect(apply).to_be_visible()
        self.assertEqual(len(self.server.app.personal.handle('list', {})['items']), 2)
        self.page.once('dialog', lambda dialog: dialog.accept())
        apply.click()
        expect(panel).to_contain_text('Managed entries 1')
        self.assertEqual(calls, ['proxy-seller.com'] * 2)
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(panel, 'Disconnect account').click()
        expect(self.button(panel, 'Preview list')).to_be_visible()
        root = self.page.locator('#personal-proxies')
        self.button(root, 'My proxies').click()
        expect(root.locator('tbody tr')).to_have_count(1)
        root.locator('tbody tr details').filter(has_text='Coverage over 7 days').first.locator('summary').first.click()
        expect(root).to_contain_text('Longest gap between checks')
        for marker in (KEY, LOGIN, PASSWORD):
            self.assertNotIn(marker, root.inner_html() + panel.inner_html())

    def test_purchase_uses_saved_entries_and_exports_only_numbered_items(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        ticket = desk.handle('preview', dict(text='http://demo-user:demo-pass@fixture.invalid:8123'))['ticket']
        saved = desk.handle('import', dict(ticket=ticket, storage='session', provider='Private supplier'))
        area = self.page.locator('#provider-comparison')
        self.button(area, 'Review a purchase').click()
        deadline = area.get_by_label('Refund deadline (UTC)', exact=True)
        until = area.get_by_label('Added through (UTC)', exact=True)
        future = datetime.now(timezone.utc) + timedelta(days=1)
        # Include the entire current second, even for an entry added a moment ago.
        until.fill(web_support.datetime_input(future - timedelta(hours=23)))
        deadline.fill(web_support.datetime_input(future))
        self.button(area, 'Build report').click()
        expect(area).to_contain_text('No checks')
        save = self.button(area, 'Save report as JSON')
        with self.page.expect_download() as downloading:
            save.click()
        raw = downloading.value.path().read_text()
        data = json.loads(raw)
        self.assertEqual(data['summary']['unchecked'], 1)
        self.assertEqual(data['items'][0]['item'], 1)
        for marker in ('Private supplier', 'demo-user', 'demo-pass', 'fixture.invalid', saved['items'][0]['id']):
            self.assertNotIn(marker, raw)
        area.get_by_label('Expected country code, optional').fill('DE')
        expect(save).to_have_count(0)

    def test_multiline_provider_paste_uses_one_private_ticket_and_clears_the_field(self):
        from playwright.sync_api import expect
        from tests.test_personal_import_blocks import BOTH, CREDENTIALS

        root = self.page.locator('#personal-proxies')
        self.button(root, 'Add my proxies').click()
        paste = root.locator('textarea')
        # Exercise the paste listener with fixture text only, leaving the OS
        # clipboard untouched. The page consumes it before inserting any text.
        paste.evaluate('''(field, text) => {
            const transfer = new DataTransfer();
            transfer.setData('text/plain', text);
            field.dispatchEvent(new ClipboardEvent('paste', {clipboardData:transfer, cancelable:true}));
        }''', BOTH)
        expect(root.locator('.imp-counter b')).to_have_text(['2', '2', '0', '0'])
        expect(paste).to_have_value('')
        for login, password in CREDENTIALS:
            self.assertNotIn(password, root.inner_html())
            self.assertNotIn(login, root.inner_html())
        root.locator('select:has(option[value=session])').select_option('session')
        with self.page.expect_response(lambda r:r.url.endswith('/api/personal/import')) as done:
            self.button(root, 'Import valid lines').click()
        result = done.value.json()
        self.assertEqual(result['added'], 2)
        expect(root.get_by_role('status')).to_contain_text('Added 2')
        for index, row in enumerate(result['items']):
            with self.server.app.personal._store('session').resolve(row['id']) as access:
                self.assertEqual(access.auth, CREDENTIALS[index])
            self.assertNotIn(CREDENTIALS[index][1], root.inner_html())

    def test_encrypted_limits_survive_lock_without_leaving_names_visible(self):
        from playwright.sync_api import expect
        root = self.page.locator('#personal-proxies')
        providers = self.page.locator('#personal-providers')
        sample = 'local-only-test-passphrase'
        self.button(root, 'Encrypted file').click()
        root.get_by_label('Passphrase', exact=True).fill(sample)
        root.get_by_label('Repeat passphrase', exact=True).fill(sample)
        self.button(root, 'Create encrypted file').click()
        lock, unlock = self.button(root, 'Lock file'), self.button(root, 'Unlock file')
        expect(lock).to_be_visible(timeout=15000)
        self.button(root, 'Add my proxies').click()
        root.locator('input[type=file]').set_input_files(dict(
            name='fixture.csv', mimeType='text/csv',
            buffer=b'host,port,username,password\nfixture.invalid,8111,probe,example-only\n'))
        root.locator('select:has(option[value=file])').select_option('file')
        root.get_by_label('Provider', exact=True).fill('Local tester')
        self.button(root, 'Import valid lines').click()
        expect(root.get_by_role('status')).to_contain_text('Added')
        choice = providers.locator('select:has(option[value=file])')
        self.button(providers, 'Provider limits').click()
        choice.select_option('file')
        field = providers.locator('input[aria-label="Local tester"]')
        field.fill('2')
        self.button(providers, 'Save limits in the encrypted file').click()
        expect(providers).to_contain_text('Limits saved in the encrypted file.')
        choice.select_option('session')
        field.fill('3')
        self.button(providers, 'Save limits').click()
        expect(providers).to_contain_text('Limits saved for this session.')
        expect(providers).to_contain_text('Effective limit 2')
        self.button(providers, 'Reset limits').click()
        expect(field).to_have_value('')
        self.button(root, 'Encrypted file').click()
        lock.click()
        expect(unlock).to_be_visible()
        expect(providers).not_to_contain_text('Local tester')
        reply = self.server.client.post('/api/personal/provider-limits', json={})
        self.assertEqual(reply.status_code, 200)
        self.assertNotIn('Local tester', reply.text)
        root.get_by_label('Passphrase', exact=True).fill(sample)
        unlock.click()
        expect(lock).to_be_visible(timeout=15000)
        self.button(providers, 'Provider limits').click()
        choice.select_option('file')
        expect(field).to_have_value('2')
        self.button(providers, 'Reset limits in the encrypted file').click()
        expect(field).to_have_value('')
        self.assertEqual(self.server.client.post('/api/personal/provider-limits', json={}).json()['file_limits'], {})
