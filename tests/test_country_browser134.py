"""Opt-in loopback Chrome checks for two synthetic country-bound session exits."""
import json
import os
import time
import unittest

import httpx

from proxy_workbench import personal_history
from proxy_workbench.vpn_exits import Source, parse_exit
from tests import test_personal_browser as browser, test_vpn_restore_browser as restore


ROUTES = [dict(domain='shop.invalid', country='DE'), dict(domain='news.invalid', country='NL')]


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class CountryBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    request = restore.RestoreBrowser.request
    status = restore.RestoreBrowser.status
    read = restore.RestoreBrowser.read

    def setUp(self):
        # The fixture restricts Chrome to the local UI and guards Python sockets.
        browser.PersonalBrowser.setUp(self)
        self.reader = self.enterContext(httpx.Client(timeout=3, trust_env=False, follow_redirects=False))
        self.panel = self.page.locator('#vpn-preview')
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

    def test_sing_box_subscription_routes_and_revocation(self):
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
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(self.panel, 'Revoke all subscriptions').click()
        expect(self.panel).to_contain_text('No active subscriptions.')
        expect(self.link).to_have_count(0)
        self.read(url, revoked=True)
        self.assertFalse(self.status()['devices']['listening'])
