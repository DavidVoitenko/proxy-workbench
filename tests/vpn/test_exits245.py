"""Original device exits, with a real owner API and no external network."""
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.vpn import personal as vpn_personal
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_wake_restore as fixture


class Expiry(unittest.TestCase):
    setUp = fixture.LoopbackRestoreTests.setUp
    post = fixture.LoopbackRestoreTests.post
    issue = fixture.LoopbackRestoreTests._issue

    def test_oldest_measurement_in_original_selection_and_expired_member(self):
        prior = time.time() - 600
        row = fixture._add_session_access(self.desk, host=fixture.HOST_B, now=prior)
        self.issue(selection=fixture._selection([self.row, row]))

        def summary():
            reply = self.post(dict(action='status'))
            for value in (fixture.SECRET, fixture.USER, fixture.HOST, fixture.HOST_B, 'pwg_'):
                self.assertNotIn(value, reply.text)
            device, = reply.json()['devices']['served']
            self.assertEqual(device['grant']['uses'], 0)
            return device['exit_checks']

        self.assertEqual(summary(), dict(unavailable=0, earliest_expiry=int(prior + vpn_personal.MAX_AGE)))
        self.desk._db['session'].execute('UPDATE personal SET checked_at=? WHERE id=?',
                                         (int(time.time()) - vpn_personal.MAX_AGE - 1, row['id']))
        self.assertEqual(summary(), dict(unavailable=1, earliest_expiry=None))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class SelectExits(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.first = fixture._add_session_access(self.desk, provider='Alpha')
        other = fixture._add_session_access(self.desk, host=fixture.HOST_B, provider='Beta')
        self.keys = fixture._selection([self.first, other])
        fixture._add_session_access(self.desk, host='unrelated.invalid', provider='Third')
        body = dict(action='issue', selection=self.keys, format='links', minutes=60, include_credentials=False,
                    confirm_credentials=False, confirm=True)
        response = self.server.client.post(fixture.URL, json=body)
        self.assertEqual(response.status_code, 200, response.text[:100])
        self.grant = response.json()['grant']
        self.panel = self.page.locator('#vpn-preview')
        self.personal = self.page.locator('#personal-proxies')
        self.button(self.panel, 'VPN setup').click()
        self.review = self.button(self.panel, 'Review original exits · ' + self.grant['id'][-8:])
        self.review.wait_for(state='visible')
        self.checked = self.personal.locator('tbody input[type=checkbox]:checked')

    def test_select_all_originals_after_one_expires_and_use_ordinary_check(self):
        from playwright.sync_api import expect
        calls = []

        def client(endpoint, address, auth, config):
            async def respond(request):
                calls.append(str(request.url))
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        self.enterContext(patch.object(personal_check, 'private_client', side_effect=client))
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.10'))
        expect(self.panel).to_contain_text('The oldest exit check expires at')
        self.desk._db['session'].execute('UPDATE personal SET checked_at=? WHERE id=?',
                                         (int(time.time()) - vpn_personal.MAX_AGE - 1, self.first['id']))
        self.button(self.panel, 'Refresh').click()
        expect(self.panel).to_contain_text('1 of 2 original exits are ineligible')
        self.review.click()
        expect(self.personal).to_contain_text('Selected all 2 original exits')
        expect(self.checked).to_have_count(2)
        self.assertFalse(calls)
        target = 'https://service.invalid/ready'
        self.personal.locator('input[placeholder="https://example.org/"]').fill(target)
        with self.page.expect_response(lambda r: r.url.endswith('/api/personal/check')) as result:
            self.button(self.personal, 'Check selected').click()
        self.assertEqual(result.value.status, 200)
        sent = result.value.request.post_data_json
        self.assertEqual(set(sent['ids']), {x['id'] for x in self.keys})
        self.assertEqual(sent['expected_accesses'], [['session', 1]] * 2)
        expect(self.button(self.personal, 'Check selected')).to_be_enabled(timeout=15000)
        self.assertEqual(calls, [target, target])
        latest = self.server.client.post(fixture.URL, json={'action':'status'}).json()
        device, = latest['devices']['served']
        self.assertEqual(device['exit_checks']['unavailable'], 0)
        self.assertEqual(device['grant']['uses'], 0)
        self.assertEqual(device['grant']['expires_at'], self.grant['expires_at'])

    def test_revocation_before_click_cannot_select(self):
        from playwright.sync_api import expect
        result = self.server.client.post(fixture.URL, json=dict(action='revoke', confirm=True, id=self.grant['id']))
        self.assertEqual(result.status_code, 200)
        self.review.click()
        expect(self.panel).to_contain_text('The subscription or an original entry changed')
        expect(self.checked).to_have_count(0)
        expect(self.review).to_have_count(0)

    def test_mismatched_revision_does_not_select_another_member(self):
        from playwright.sync_api import expect
        event = [*self.keys]
        event[1] = dict(event[1], revision=2)
        self.page.evaluate("rows => document.dispatchEvent(new CustomEvent('pwb:review-vpn-exits', {detail:rows}))", event)
        expect(self.personal).to_contain_text('The subscription or an original entry changed')
        expect(self.checked).to_have_count(0)
        expect(self.button(self.personal, 'Check selected')).to_have_count(0)
