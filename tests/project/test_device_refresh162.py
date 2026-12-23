"""One disposable Desktop, an activated HTTPS link and the normal owner UI."""
import os
import unittest
from unittest.mock import patch

from tests.vpn import test_subscription_client151 as fixture


PANEL = '/api/grants-panel'
VPN = '/api/personal/vpn-preview'
CHROME = os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'


class DeviceRefresh(unittest.TestCase):
    setUp = fixture.SubscriptionClient.setUp
    start = fixture.SubscriptionClient.start
    grant = fixture.SubscriptionClient.grant
    post = fixture.SubscriptionClient.post
    claim = fixture.SubscriptionClient.claim
    record = fixture.SubscriptionClient.record
    activate = fixture.SubscriptionClient.activate
    compose = fixture.SubscriptionClient.compose
    panel = fixture.SubscriptionClient.panel

    def test_only_exact_snapshot_can_overlap_preview_and_delivery_must_stay_current(self):
        key, _ = self.activate()
        read = {'action': 'refresh-status'}
        change = dict(action='refresh-save', id=key, revision=0, confirm=True, positions=[1], limit=1, hours=4)
        owner = self.preview.subscriptions
        owner.status()
        with self.preview.lock:
            reply = self.owner.post(PANEL, json=read)
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['rows'][0]['id'], key)
            for request in (change, dict(read, confirm=True)):
                reply = self.owner.post(PANEL, json=request)
                self.assertEqual((reply.status_code, reply.json()['code']), (409, 'busy'))
        with owner._lock:
            reply = self.owner.post(PANEL, json=read)
            self.assertEqual((reply.status_code, reply.json()['code']), (409, 'busy'))
        with patch.object(self.preview.delivery, 'matches_revision', side_effect=[True, False]):
            reply = self.owner.post(PANEL, json=read)
            self.assertEqual((reply.status_code, reply.json()['code']), (409, 'preview_expired'))
            self.assertNotIn(key, reply.text)
        self.assertEqual(self.panel(key)['revision'], 0)
        self.assertEqual(self.owner.post(PANEL, json=dict(read, confirm=True)).status_code, 400)

    def browser(self):
        from playwright.sync_api import sync_playwright
        self.key, url = self.activate()
        self.assertEqual(self.remote.get(url).status_code, 200)
        self.assertEqual(self.panel(self.key)['attempt']['number'], 1)
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(service_workers='block', locale='en-US')
        self.addCleanup(context.close)
        self.page = page = context.new_page()
        page.set_default_timeout(8000)
        self.actions = []
        errors = []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        self.addCleanup(self.assertEqual, errors, [])
        origin = str(self.owner.base_url).rstrip('/')

        def record(request):
            if not request.url.startswith(origin + '/'):
                errors.append('outside Desktop')
            elif request.url in (origin + PANEL, origin + VPN):
                self.actions.append((request.url[len(origin):], request.post_data_json['action']))

        page.on('request', record)
        context.route('**/*', lambda route: route.continue_()
                      if route.request.url.startswith(origin + '/') else route.abort())
        page.goto(origin + '/#sources')
        self.vpn = page.locator('#vpn-preview')
        self.updates = page.locator('#device-refresh')
        self.summary = self.updates.locator(':scope > summary')
        self.refresh = self.updates.get_by_role('button', name='Refresh devices')
        self.editor = self.updates.locator('summary').filter(has_text='Edit subscription')
        self.feedback = self.updates.get_by_role('status')

    def request(self, path, action):
        return self.page.expect_response(lambda r: r.url.endswith(path) and r.request.post_data_json['action'] == action)

    def save(self, hours='3'):
        self.editor.click()
        self.updates.get_by_label('Suggested refresh interval').fill(hours)
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.updates.get_by_role('button', name='Save for the next update').click()

    @unittest.skipUnless(CHROME, 'Chrome tests are opt-in')
    def test_open_panels_retry_real_contention_without_a_second_device_fetch(self):
        from playwright.sync_api import expect
        self.browser()
        with self.preview.lock, self.request(VPN, 'status') as conflict:
            self.vpn.get_by_role('button', name='VPN setup').click()
        self.assertEqual(conflict.value.status, 409)
        check = self.vpn.get_by_role('button', name='Check activation')
        expect(check).to_be_visible()
        with self.preview.subscriptions._lock, self.request(PANEL, 'refresh-status') as conflict:
            self.summary.click()
        self.assertEqual(conflict.value.status, 409)
        expect(self.editor).to_be_visible()
        self.assertEqual(self.actions.count((PANEL, 'refresh-status')), 2)
        with self.preview.lock, self.request(VPN, 'status') as conflict:
            check.click()
        self.assertEqual(conflict.value.status, 409)
        expect(check).to_be_enabled()
        expect(self.vpn).to_contain_text('Active settings · r0')
        self.assertEqual(self.actions.count((VPN, 'status')), 4)

        # The write succeeds. Only its follow-up snapshot finds the listener busy.
        def first_snapshot(route):
            if route.request.post_data_json['action'] == 'refresh-status':
                return route.fulfill(status=409, json={'code': 'busy'})
            route.fallback()

        self.page.route('**' + PANEL, first_snapshot, times=2)
        self.save()
        expect(self.feedback).to_contain_text('Settings saved')
        self.assertEqual(self.actions.count((PANEL, 'refresh-status')), 4)
        self.assertEqual(self.actions.count((PANEL, 'refresh-save')), 1)
        check.click()
        expect(self.vpn).to_contain_text('Active settings · r1')
        with self.preview.lock:
            self.save('4')
            expect(self.feedback).to_contain_text('VPN session is busy')
        expect(self.editor).to_have_count(0)
        self.refresh.click()
        expect(self.editor).to_contain_text('3 h')
        self.assertEqual(self.actions.count((PANEL, 'refresh-save')), 2)
        self.assertEqual(self.panel(self.key)['attempt']['number'], 1)

    @unittest.skipUnless(CHROME, 'Chrome tests are opt-in')
    def test_exhaustion_other_conflicts_and_hidden_screen(self):
        from playwright.sync_api import expect
        self.browser()
        self.summary.click()
        expect(self.editor).to_be_visible()
        self.actions.clear()
        with self.preview.subscriptions._lock:
            self.refresh.click()
            expect(self.feedback).to_contain_text('VPN session is busy')
        expect(self.editor).to_have_count(0)
        self.assertEqual(self.actions.count((PANEL, 'refresh-status')), 4)
        with patch.object(self.preview.delivery, 'matches_revision', return_value=False):
            self.refresh.click()
            expect(self.feedback).to_contain_text('preview expired')
        self.assertEqual(self.actions.count((PANEL, 'refresh-status')), 5)
        with self.preview.subscriptions._lock, self.request(PANEL, 'refresh-status'):
            self.refresh.click()
        self.page.evaluate("""() => {
          Object.defineProperty(document, 'hidden', {configurable:true, value:true});
          document.dispatchEvent(new Event('visibilitychange'));
        }""")
        self.page.wait_for_timeout(450)
        self.assertEqual(self.actions.count((PANEL, 'refresh-status')), 6)
        expect(self.editor).to_have_count(0)
        self.page.evaluate("""() => {
          delete document.hidden;
          document.dispatchEvent(new Event('visibilitychange'));
        }""")
        expect(self.editor).to_be_visible()
        self.assertEqual(self.actions.count((PANEL, 'refresh-status')), 7)

    @unittest.skipUnless(CHROME, 'Chrome tests are opt-in')
    def test_lost_write_reply_and_newer_revision_never_report_success(self):
        from playwright.sync_api import expect
        self.browser()
        self.summary.click()
        expect(self.editor).to_be_visible()
        handler = self.server.server.RequestHandlerClass
        respond = handler.respond
        writes = []

        def lost(request, code, payload, *args, **kwargs):
            if request.path == PANEL and code == 200 and 'row' in payload:
                writes.append(payload['row']['revision'])
                request.close_connection = True
                return
            return respond(request, code, payload, *args, **kwargs)

        with patch.object(handler, 'respond', lost):
            self.save()
            expect(self.feedback).to_contain_text('Could not confirm')
        expect(self.editor).to_have_count(0)
        self.assertEqual(writes, [1])
        self.assertEqual(self.actions.count((PANEL, 'refresh-save')), 1)
        self.assertEqual(self.panel(self.key)['revision'], 1)
        self.refresh.click()
        expect(self.editor).to_contain_text('3 h')

        def concurrent(route):
            if route.request.post_data_json['action'] == 'refresh-status':
                self.compose(self.key, 2, [1], 1)
                return route.fulfill(status=409, json={'code': 'busy'})
            route.fallback()

        self.page.route('**' + PANEL, concurrent, times=2)
        self.save('2')
        expect(self.feedback).to_contain_text('preview expired')
        expect(self.editor).to_have_count(0)
        self.assertEqual(self.actions.count((PANEL, 'refresh-save')), 2)
        self.refresh.click()
        expect(self.editor).to_contain_text('4 h')
        self.assertEqual(self.panel(self.key)['revision'], 3)

    @unittest.skipUnless(CHROME, 'Chrome tests are opt-in')
    def test_only_read_is_repeated_after_single_issue_and_closed_view_ignores_late_reply(self):
        from playwright.sync_api import expect
        self.browser()
        self.vpn.get_by_role('button', name='VPN setup').click()
        self.vpn.get_by_role('checkbox', name=self.entries[0]['id'][-10:]).first.check()
        self.vpn.get_by_label('I trust these personal proxies for this operation.').check()
        self.actions.clear()
        rejected = []

        def interfere(route):
            action = route.request.post_data_json['action']
            if (action == 'status' and not rejected) or action == 'revoke-all':
                rejected.append(action)
                return route.fulfill(status=409, json={'code': 'busy'})
            route.fallback()

        self.page.route('**' + VPN, interfere)
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.vpn.get_by_role('button', name='Create local subscription').click()
        link = self.vpn.locator('input[type=password][readonly]')
        expect(link).to_be_visible()
        self.assertEqual(self.actions.count((VPN, 'issue')), 1)
        self.assertEqual(self.actions.count((VPN, 'status')), 2)
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.vpn.get_by_role('button', name='Revoke all subscriptions').click()
        expect(link).to_have_count(0)
        expect(self.vpn).to_contain_text('Check the installation')
        self.assertEqual(rejected, ['status', 'revoke-all'])

        held = []
        self.page.route('**' + PANEL, lambda item: held.append(item), times=1)
        with self.page.expect_request(lambda r: r.url.endswith(PANEL) and
                                      r.post_data_json['action'] == 'refresh-status'):
            self.summary.click()
        self.summary.click()
        self.summary.click()
        expect(self.editor).to_be_visible()
        with self.request(PANEL, 'refresh-status'):
            held[0].fulfill(status=409, json={'code': 'busy'})
        self.page.wait_for_timeout(450)
        expect(self.editor).to_be_visible()
        self.assertEqual(self.actions.count((PANEL, 'refresh-status')), 2)
        self.assertEqual(rejected, ['status', 'revoke-all'])
