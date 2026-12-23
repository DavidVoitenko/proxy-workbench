"""Owner and recipient HTTP flows on disposable loopback listeners and synthetic accounts."""
import base64
import os
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from tests.proxies.own import test_country_export_flow134 as countries
from tests.vpn.sharing import test_invite_flow135 as invite


class PhoneCountry(unittest.TestCase):
    start = invite.InvitationFlow.start
    grant = invite.InvitationFlow.grant
    post = invite.InvitationFlow.post
    claim = invite.InvitationFlow.claim
    record = countries.CountryExportFlow.record

    def setUp(self):
        invite.InvitationFlow.setUp(self)
        lines = [f'https://fixture-login-{i}:fixture-password-{i}@{host}:8080'
                 for i, host in enumerate(countries.HOSTS)]
        ticket = self.desk.handle('preview', {'text': '\n'.join(lines)})['ticket']
        rows = self.desk.handle('import', {'ticket': ticket, 'storage': 'session'})['items']
        rows = {item['proxy']: item for item in rows}
        self.entries = [{k: rows[f'https://{host}:8080'][k] for k in ('id', 'revision', 'storage')}
                        for host in countries.HOSTS]
        self.now = time.time()
        for i, code in enumerate(('DE', 'NL', 'FR')):
            self.record(i, code)
        self.options.update(selection=self.entries[:2])
        self.preview = self.server.app.vpn_preview

    def activate(self, **overrides):
        reply = self.post('invite', **dict(self.options, **overrides), confirm_share=True)
        result = self.claim(urlsplit(reply['invitation']).fragment)
        self.assertEqual(result.status_code, 200)
        return reply['grant']['id'], result.json()['url']

    def desktop(self, action='status', expected=200, **payload):
        response = self.owner.post('/api/phone-control', json=dict(action=action, **payload))
        self.assertEqual(response.status_code, expected, response.json().get('code'))
        for marker in (*countries.HOSTS, 'fixture-login-', 'fixture-password-', 'acc_', 'pwg_'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def permission(self, key):
        status = self.desktop()
        row = next(item for item in status['devices'] if item['id'] == key)
        self.assertIsNone(row['permission'])
        return {'id': key, 'confirm': True, 'revision': status['revision'], 'binding': row['country_control']['binding']}

    def phone(self, path, expected=200, **payload):
        response = self.remote.post('/phone/' + path, headers={'Origin': self.tls.origin}, json=payload)
        self.assertEqual(response.status_code, expected)
        self.assertIn('no-store', response.headers['cache-control'])
        if expected != 200:
            self.assertFalse(response.content)
            return
        for marker in (*countries.HOSTS, 'fixture-login-', 'fixture-password-', 'acc_', 'pwg_', 'grt_',
                       'binding', 'positions', 'echo.invalid'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def open(self, key):
        issued = self.desktop('allow-country', **self.permission(key))
        ticket = urlsplit(issued['link']).fragment
        status = self.phone('open', ticket=ticket)
        self.assertFalse(status['can_revoke'])
        self.assertIsNone(status['port_paused'])
        self.phone('open', 404, ticket=ticket)
        return issued['permission'], status

    def compose(self, key, revision, positions, limit):
        result = self.owner.post('/api/grants-panel', json={'action': 'refresh-save', 'id': key,
                                 'revision': revision, 'positions': positions, 'limit': limit, 'hours': 4, 'confirm': True})
        self.assertEqual(result.status_code, 200, result.json().get('code'))
        return result.json()['row']

    def test_change_refresh_cancel_reauthorize_and_restore_only_this_subscription(self):
        key, url = self.activate(destination_policy={'schema': 1, 'rules': [{'match': 'shop.invalid', 'action': 'allow'}]})
        _, other = self.activate()
        original = self.remote.get(url)
        self.assertEqual(original.status_code, 200)
        permission, opened = self.open(key)
        self.assertEqual(opened['country'], {'selected': None, 'available': ['DE', 'NL']})
        proof = opened['proof']
        self.phone('revoke', 404, proof=proof, confirm=True)
        self.phone('pause', 404, proof=proof, confirm=True)
        chosen = self.phone('country', proof=proof, confirm=True, country='NL')
        self.assertEqual(chosen['country']['selected'], 'NL')
        self.phone('country', 404, proof=proof, confirm=True, country='DE')
        changed = self.remote.get(url, headers={'If-None-Match': original.headers['ETag']})
        self.assertEqual(changed.status_code, 200)
        self.assertEqual([x['server'] for x in changed.json()['proxies']], [countries.HOSTS[1]])
        self.assertIn('shop.invalid', changed.text)
        self.assertNotIn('fixture-password-', changed.text)
        self.assertEqual(len(self.remote.get(other).json()['proxies']), 2)
        self.desktop('cancel', id=key, permission=permission, confirm=True)
        self.phone('country', 404, proof=chosen['proof'], country=None, confirm=True)
        self.assertEqual(self.remote.get(url).content, changed.content)
        _, reopened = self.open(key)
        self.assertEqual(reopened['country'], chosen['country'])
        restored = self.phone('country', proof=reopened['proof'], country=None, confirm=True)
        self.assertIsNone(restored['country']['selected'])
        self.assertEqual(self.remote.get(url).content, original.content)

    def test_other_refreshable_formats_only_send_selected_members(self):
        for kind in ('base64', 'sing-box'):
            with self.subTest(kind=kind):
                key, url = self.activate(format=kind)
                _, opened = self.open(key)
                self.phone('country', proof=opened['proof'], country='DE', confirm=True)
                reply = self.remote.get(url)
                self.assertEqual(reply.status_code, 200)
                content = base64.b64decode(reply.content) if kind == 'base64' else reply.content
                self.assertIn(countries.HOSTS[0].encode(), content)
                self.assertNotIn(countries.HOSTS[1].encode(), content)
                self.assertNotIn(b'fixture-password-', content)

    def test_owner_subset_ranking_and_interval_bound_restore_and_selection(self):
        key, url = self.activate(selection=self.entries)
        row = self.owner.post('/api/grants-panel', json={'action':'refresh-status'}).json()['rows'][0]
        positions = [i for i, name in enumerate(row['members'], 1) if name != self.entries[2]['id'][-10:]]
        self.compose(key, 0, positions, 1)
        _, opened = self.open(key)
        self.assertEqual(opened['country']['available'], ['DE', 'NL'])
        changed = self.phone('country', proof=opened['proof'], country='DE', confirm=True)
        response = self.remote.get(url)
        self.assertEqual(response.headers['profile-update-interval'], '4')
        self.assertEqual([x['server'] for x in response.json()['proxies']], [countries.HOSTS[0]])
        self.phone('country', proof=changed['proof'], country=None, confirm=True)
        row = self.owner.post('/api/grants-panel', json={'action':'refresh-status'}).json()['rows'][0]
        self.assertEqual((row['positions'], row['limit'], row['revision']), (positions, 1, 3))
        self.assertEqual(len(self.remote.get(url).json()['proxies']), 1)

    def test_strict_scope_owner_confirmation_and_fresh_composition(self):
        key, url = self.activate()
        payload = self.permission(key)
        self.desktop('allow-country', 409, **dict(payload, confirm=False))
        self.desktop('allow-country', 400, **payload, can_revoke=True)
        read = self.desktop('allow', id=key, revision=payload['revision'], confirm=True, can_revoke=False)
        status = self.phone('open', ticket=urlsplit(read['link']).fragment)
        self.assertIsNone(status['country'])
        self.phone('country', 404, proof=status['proof'], confirm=True, country='NL')
        self.desktop('cancel', id=key, permission=read['permission'], confirm=True)
        _, opened = self.open(key)
        proof = opened['proof']
        self.phone('country', 404, proof=proof, confirm=False, country='DE')
        self.phone('country', 404, proof=proof, confirm=True, country='DE', id=key)
        self.phone('country', 404, proof=proof, confirm=True, country='FR')
        self.assertEqual(len(self.remote.get(url).json()['proxies']), 2)

    def test_reject_stale_owner_and_phone_and_fixed_country_routes(self):
        key, url = self.activate()
        payload = self.permission(key)
        self.record(0, 'NL', age=1)
        self.record(1, 'DE', age=1)
        self.desktop('allow-country', 409, **payload)
        _, opened = self.open(key)
        self.compose(key, 0, [1], 1)
        self.phone('country', 404, proof=opened['proof'], confirm=True, country='DE')
        self.assertEqual(len(self.remote.get(url).json()['proxies']), 1)
        self.activate(country_routes=countries.ROUTES)
        self.assertTrue(all(d['country_control'] is None for d in self.desktop()['devices']))

    def test_changed_evidence_blocks_old_proof_and_delivery_even_with_matching_etag(self):
        key, url = self.activate()
        _, opened = self.open(key)
        status = self.phone('country', proof=opened['proof'], country='NL', confirm=True)
        previous = self.remote.get(url)
        self.record(1, 'NL', evidence='single', age=1)
        self.phone('country', 404, proof=status['proof'], country='DE', confirm=True)
        blocked = self.remote.get(url, headers={'If-None-Match':previous.headers['ETag']})
        self.assertEqual(blocked.status_code, 503)
        self.assertFalse(blocked.content)
        self.assertNotIn('ETag', blocked.headers)

    def test_permission_expiry_during_change_does_not_commit(self):
        key, url = self.activate()
        _, opened = self.open(key)
        owner = self.preview.subscriptions
        original = owner._checked_group
        real_clock = owner._monotonic

        def delayed(served):
            result = original(served)
            owner._monotonic = lambda: real_clock() + 301
            return result

        with patch.object(owner, '_checked_group', delayed):
            self.phone('country', 404, proof=opened['proof'], country='DE', confirm=True)
        self.assertEqual(len(self.remote.get(url).json()['proxies']), 2)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_owner_confirmation_and_bilingual_recipient(self):
        from playwright.sync_api import expect, sync_playwright
        _, url = self.activate()
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        owner = str(self.owner.base_url).rstrip('/')
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(
            (owner + '/', self.tls.origin + '/')) else route.abort())
        context.set_default_timeout(10000)
        page = context.new_page()
        page.goto(owner + '/#sources')
        panel = page.locator('#phone-control')
        panel.locator('summary').click()
        expect(panel).to_contain_text('DE, NL')
        page.once('dialog', lambda d: d.accept())
        with page.expect_response(lambda r: r.url.endswith('/api/phone-control') and
                                  r.request.post_data_json.get('action') == 'allow-country') as response:
            panel.get_by_role('button', name='Allow choosing a country').click()
        expect(panel.locator('svg')).to_be_visible()
        phone = context.new_page()
        phone.set_viewport_size({'width': 375, 'height': 800})
        phone.goto(response.value.json()['link'])
        phone.locator('#open').click()
        expect(phone.locator('#selected')).to_contain_text('Owner’s selection')
        expect(phone.locator('#revoke')).to_be_hidden()
        phone.once('dialog', lambda d: d.accept())
        phone.get_by_role('button', name='Germany (DE)').click()
        expect(phone.locator('#selected')).to_contain_text('Germany (DE)')
        self.assertEqual([x['server'] for x in self.remote.get(url).json()['proxies']], [countries.HOSTS[0]])
        phone.locator('#language').select_option('ru')
        phone.once('dialog', lambda d: d.accept())
        phone.get_by_role('button', name='Набор владельца').click()
        expect(phone.locator('#selected')).to_contain_text('Набор владельца')
        self.assertEqual(len(self.remote.get(url).json()['proxies']), 2)
        phone.locator('#close').click()
        expect(phone.locator('#choices')).to_be_empty()
