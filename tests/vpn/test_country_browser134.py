"""Opt-in loopback Chrome checks for two synthetic country-bound session exits."""
import json
import os
import time
import unittest
from urllib.parse import urlsplit

import httpx

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn.exits import Source, parse_exit
from proxy_workbench.vpn.wake import interrupt
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_restore_browser as restore


URL = '/api/personal/vpn-preview'
MISMATCH = 'Check the countries and domains.'
ROUTES = [dict(domain='shop.invalid', country='DE'), dict(domain='news.invalid', country='NL')]


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class CountryBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    request = restore.RestoreBrowser.request
    status = restore.RestoreBrowser.status
    read = restore.RestoreBrowser.read
    review = restore.RestoreBrowser.review

    def setUp(self):
        # The fixture restricts Chrome to the local UI and guards Python sockets.
        browser.PersonalBrowser.setUp(self)
        self.reader = self.enterContext(httpx.Client(timeout=3, trust_env=False, follow_redirects=False))
        self.panel = self.page.locator('#vpn-preview')
        self.restore = self.panel.locator('#vpn-restore')
        self.link = self.panel.locator('input[type=password][readonly]')
        self.tags = {}
        self.servers = {}
        self.selection = []
        desk = self.server.app.personal
        for provider, country, host in (('Alpha', 'DE', 'first.invalid'), ('Beta', 'NL', 'second.invalid')):
            uri = f'http://{host}:8080'
            ticket = desk.handle('preview', dict(text=uri))['ticket']
            rows = desk.handle('import', dict(ticket=ticket, storage='session', provider=provider))['items']
            row = next(item for item in rows if item['provider'] == provider)
            at = time.time() - 1
            with desk.lock:
                conn = desk._db['session']
                self.assertTrue(personal_history.record(
                    conn, row['id'], row['revision'], 'https://echo.invalid/check', 'passed', 10, at,
                    country=country, family=4, country_evidence=('confirmed', country, country)))
                conn.execute("UPDATE personal SET checked_at=?,status='passed',country=?,latency_ms=10 WHERE id=?",
                             (at, country, row['id']))
            self.selection.append({key: row[key] for key in ('id', 'revision', 'storage')})
            tag = 'exit-' + parse_exit(uri, source=Source.OWNER_APPROVED).id
            self.tags[country] = tag
            self.servers[tag] = host

    def choose(self, kind, button_text):
        from playwright.sync_api import expect

        self.button(self.panel, 'VPN setup').click()
        for provider in ('Alpha', 'Beta'):
            self.panel.get_by_role('checkbox', name=provider).check()
        self.panel.get_by_label('Device profile format').select_option(kind)
        self.panel.get_by_label('Assign sites by exit country').check()
        field = self.panel.get_by_label('Country and site')
        trust = self.panel.get_by_label(restore.TRUST)
        submit = self.button(self.panel, button_text)
        field.fill('NL shop.invalid\nDE news.invalid')
        trust.check()
        expect(submit).to_be_enabled()
        field.fill('DE shop.invalid\nNL news.invalid')
        expect(trust).not_to_be_checked()
        expect(submit).to_be_disabled()
        trust.check()
        expect(submit).to_be_enabled()
        return submit

    def check_request(self, reply, kind):
        self.assertEqual(reply.status, 200)
        body = reply.request.post_data_json
        self.assertEqual(body['format'], kind)
        self.assertEqual(body['country_routes'], ROUTES)
        self.assertTrue(body['confirm'] and not body['include_credentials'] and not body['confirm_credentials'])
        self.assertTrue(body['selection'] == self.selection)

    def test_clash_download_routes_each_exact_site_to_its_confirmed_country(self):
        save = self.choose('clash', 'Save device profile')
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.request('country-export') as export, self.page.expect_download() as downloading:
            save.click()
        self.check_request(export.value, 'clash')
        data = json.loads(downloading.value.path().read_bytes())
        self.assertNotIn('proxy-groups', data)
        self.assertTrue({row['name']: row['server'] for row in data['proxies']} == self.servers)
        self.assertEqual(data['rules'], ['NETWORK,UDP,REJECT', 'DOMAIN,shop.invalid,' + self.tags['DE'],
                                         'DOMAIN,news.invalid,' + self.tags['NL'], 'MATCH,REJECT'])
        self.assertFalse(self.status()['devices']['listening'])

    def reject_swapped_countries(self):
        from playwright.sync_api import expect

        # A second local window submits an intentionally invalid request.
        # Keep the shared fixture's zero-error assertions on the original tab.
        other = self.page.context.new_page()
        self.addCleanup(other.close)
        errors = []
        other.on('pageerror', lambda error: errors.append(type(error).__name__))
        other.on('response', lambda reply: errors.append(reply.status) if reply.status >= 400 else None)
        other.goto(self.page.url)
        panel = other.locator('#vpn-preview')
        self.button(panel, 'VPN setup').click()
        area = panel.locator('#vpn-restore')
        self.button(area, restore.REVIEW).click()
        for provider in ('Alpha', 'Beta'):
            area.get_by_role('checkbox', name=provider).check()
        area.get_by_label('Country and site').fill('NL shop.invalid\nDE news.invalid')
        area.get_by_label(restore.TRUST).check()
        other.once('dialog', lambda dialog: dialog.accept())
        with other.expect_response(lambda r: r.url.endswith(URL) and
                                   r.request.post_data_json['action'] == 'restore-issue') as denied:
            self.button(area, restore.REPLACE).click()
        self.assertEqual(denied.value.status, 400)
        self.assertEqual(denied.value.json()['code'], 'invalid_policy')
        expect(area).to_contain_text('The list differs from the original.')
        self.assertEqual(errors, [400])
        self.assertFalse(self.status()['devices']['listening'])

    def test_sing_box_subscription_sleep_reapproval_and_revocation(self):
        from playwright.sync_api import expect

        create = self.choose('sing-box', 'Create local subscription')
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.request('issue') as issuance:
            create.click()
        self.check_request(issuance.value, 'sing-box')
        expect(self.link).to_be_visible()
        url = self.link.input_value()
        self.assertTrue(url == issuance.value.json()['url'])
        # The shared reader validates the loopback origin before making the GET.
        profile = json.loads(self.read(url))
        self.assertTrue({row['tag']: row['server'] for row in profile['outbounds']} == self.servers)
        self.assertEqual(profile['route'], dict(rules=[
            dict(network='udp', action='reject'),
            dict(domain=['shop.invalid'], action='route', outbound=self.tags['DE']),
            dict(domain=['news.invalid'], action='route', outbound=self.tags['NL']),
            dict(action='reject'),
        ]))
        expect(self.panel).to_contain_text('Fixed country routes')
        interrupt(self.server.app, 'sleep')
        self.read(url, revoked=True)
        self.button(self.panel, 'Refresh').click()
        expect(self.panel).to_contain_text('Delivery is paused while this device is asleep.')
        expect(self.link).to_have_count(0)
        interrupt(self.server.app, 'wake')
        self.reject_swapped_countries()
        report = self.review()
        entry, = report['entries']
        self.assertTrue(entry['can_resume'] and entry['country_routed'])
        self.assertFalse(any(row['domain'] in json.dumps(report) for row in ROUTES))
        field = self.restore.get_by_label('Country and site')
        expect(field).to_have_value('')
        expect(self.restore).to_contain_text('Enter the same country and domain pairs in the same order.')
        trust = self.restore.get_by_label(restore.TRUST, exact=True)
        replace = self.button(self.restore, restore.REPLACE)
        self.restore.get_by_role('checkbox', name='Alpha').check()
        trust.check()
        expect(replace).to_be_disabled()
        self.restore.get_by_role('checkbox', name='Beta').check()
        expect(trust).not_to_be_checked()
        trust.check()
        field.fill('DE shop.invalid\nNL news.invalid')
        expect(trust).not_to_be_checked()
        expect(replace).to_be_disabled()
        trust.check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.request('restore-issue') as restored:
            replace.click()
        self.check_request(restored.value, 'sing-box')
        issued = restored.value.json()
        self.assertTrue(issued['grant']['country_routed'])
        self.assertFalse(issued['reused_token'] or issued['auto_activated'] or issued['can_enable_tunnel'])
        expect(self.link).to_be_visible()
        new = self.link.input_value()
        self.assertTrue(new == issued['url'] and urlsplit(new).path != urlsplit(url).path)
        self.assertTrue(json.loads(self.read(new)) == profile)
        self.read(url, revoked=True)
        self.assertEqual(self.status()['restore']['pending_count'], 0)
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(self.panel, 'Revoke all subscriptions').click()
        expect(self.panel).to_contain_text('No active subscriptions.')
        expect(self.link).to_have_count(0)
        self.read(new, revoked=True)
        self.read(url, revoked=True)
        self.assertFalse(self.status()['devices']['listening'])

    def test_formats_and_mode_or_tab_changes_clear_the_review(self):
        from playwright.sync_api import expect

        check = self.choose('clash', 'Check export formats')
        with self.request('formats') as checked:
            check.click()
        reply = checked.value
        self.assertEqual(reply.status, 200)
        self.assertEqual(reply.request.post_data_json['country_routes'], ROUTES)
        self.assertFalse(any(row['domain'] in reply.text() for row in ROUTES))
        formats = reply.json()['formats']
        for kind in ('clash', 'sing-box'):
            self.assertEqual((formats[kind]['export'], formats[kind]['included']), ('ready', 2))
        for kind in ('links', 'base64'):
            self.assertEqual(formats[kind]['refusal'], 'unsupported_policy')
        expect(self.panel).to_contain_text('Compatible entries 2')
        expect(self.panel).to_contain_text('Rules require Clash or sing-box.')
        trust = self.panel.get_by_label(restore.TRUST)
        by_country = self.panel.get_by_label('Assign sites by exit country')
        limit = self.panel.get_by_label('Limit this device to specific sites')
        trust.check()
        limit.check()
        expect(by_country).not_to_be_checked()
        expect(trust).not_to_be_checked()
        expect(self.panel).not_to_contain_text('Compatible entries 2')
        expect(self.panel.get_by_label('Allowed sites')).to_have_value('')
        by_country.check()
        expect(limit).not_to_be_checked()
        field = self.panel.get_by_label('Country and site')
        expect(field).to_have_value('')
        field.fill('DE shop.invalid\nNL news.invalid')
        trust.check()
        self.page.locator('.nav[data-tab="results"]').click()
        self.page.locator('.nav[data-tab="sources"]').click()
        self.button(self.panel, 'VPN setup').click()
        expect(trust).not_to_be_checked()
        expect(by_country).not_to_be_checked()
        expect(self.panel.get_by_role('checkbox', name='Alpha')).not_to_be_checked()
        by_country.check()
        expect(field).to_have_value('')

    def test_duplicates_and_uncorroborated_country_stop_before_post(self):
        from playwright.sync_api import expect

        sent = []
        self.page.on('request', lambda r: sent.append(r.post_data_json['action'])
                     if r.url.endswith(URL) and r.method == 'POST' else None)
        check = self.choose('sing-box', 'Check export formats')
        field = self.panel.get_by_label('Country and site')
        trust = self.panel.get_by_label(restore.TRUST)
        field.fill('DE shop.invalid\nNL SHOP.INVALID.')
        trust.check()
        check.click()
        expect(self.panel).to_contain_text(MISMATCH)

        # The visible country is still NL but the latest result now comes
        # from a single source. The UI must use verified_country.
        desk = self.server.app.personal
        beta = self.selection[1]
        with desk.lock:
            at = time.time()
            conn = desk._db['session']
            self.assertTrue(personal_history.record(
                conn, beta['id'], beta['revision'], 'https://echo.invalid/check', 'passed', 10, at,
                country='NL', family=4, country_evidence=('single', 'NL', None)))
            conn.execute('UPDATE personal SET checked_at=? WHERE id=?', (at, beta['id']))
        self.button(self.panel, 'Refresh').click()
        for provider in ('Alpha', 'Beta'):
            self.panel.get_by_role('checkbox', name=provider).check()
        self.panel.get_by_label('Assign sites by exit country').check()
        field.fill('DE shop.invalid\nNL news.invalid')
        trust.check()
        check.click()
        expect(self.panel).to_contain_text(MISMATCH)
        # Background wake-status polling ticks every 2.5s while the panel is visible.
        self.assertEqual([action for action in sent if action != 'wake-status'], ['status', 'status'])
        self.assertFalse(self.status()['devices']['listening'])
