"""One private two-hop route. No external traffic or platform changes."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn import two_hop as vpn_two_hop
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture


def add(desk, provider, address, *, host='owner.invalid', scheme='https', password=''):
    auth = 'user:' + password + '@' if password else ''
    ticket = desk.handle('preview', dict(text=f'{scheme}://{auth}{address}:8443'))['ticket']
    rows = desk.handle('import', dict(ticket=ticket, storage='session', provider=provider))['items']
    item, = (r for r in rows if r['provider'] == provider)
    db = desk._db['session']
    stamp = time.time()
    if not personal_history.record(db, item['id'], item['revision'], 'https://' + host + '/ready',
                                   'passed', 10., stamp):
        raise AssertionError('check fixture')
    db.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?", (stamp, item['id']))
    return {k: item[k] for k in ('id', 'storage', 'revision')}


class Desktop(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.client = fixture.DesktopPreview.start(self)
        self.first = add(self.desk, 'Office', '93.184.216.34', password='first-secret')
        self.second = add(self.desk, 'Service', '93.184.216.35', password='second-secret')
        self.body = dict(action='two-hop-export', host='owner.invalid', selection=[self.first, self.second],
                         step='review', confirm=True)

    def send(self, body, expected=200):
        response = self.client.post(fixture.URL, json=body)
        self.assertEqual(response.status_code, expected, response.json().get('code'))
        if expected != 200 or body.get('step') != 'save':
            for marker in ('93.184.', 'first-secret', 'second-secret', 'dialer-proxy'):
                self.assertNotIn(marker, response.text)
        else:
            self.assertIn('no-store', response.headers['Cache-Control'])
        return response.json()

    def approved(self):
        review = self.send(self.body)
        self.assertTrue(review['credentials'])
        self.assertEqual(set(review), {'credentials', 'token', 'expires_in'})
        return dict(self.body, step='save', token=review['token'], confirm_service=True, confirm_credentials=True)

    def test_order_and_single_use(self):
        for order in (['93.184.216.34', '93.184.216.35'], ['93.184.216.35', '93.184.216.34']):
            body = self.approved()
            doc = json.loads(self.send(body)['content'])
            first, last = doc['proxies']
            self.assertEqual([first['server'], last['server']], order)
            self.assertEqual(last['dialer-proxy'], first['name'])
            self.assertNotIn('dialer-proxy', first)
            self.assertTrue(all(p['tls'] and not p['skip-cert-verify'] for p in doc['proxies']))
            self.assertEqual(doc['rules'], ['NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve',
                'AND,((NETWORK,TCP),(DOMAIN,owner.invalid),(DST-PORT,443)),' + last['name'], 'MATCH,REJECT'])
            self.send(body, 409)
            self.body['selection'].reverse()

    def test_cannot_repurpose_review(self):
        for change in (dict(confirm_service=1), dict(confirm_credentials=False), dict(token='0'*64),
                       dict(selection=[self.second, self.first]), dict(host='different.invalid'),
                       dict(destination_policy={}), dict(country_routes=[])):
            body = self.approved()
            self.send(dict(body, **change), 409 if 'token' in change or 'selection' in change else 400)
            self.send(body, 409)
        body = self.approved()
        with patch.object(vpn_two_hop.time, 'monotonic', return_value=10**14):
            self.send(body, 409)

    def test_exact_service_and_current_owned_https_accounts(self):
        for host in ('different.invalid', 'owner.invalid:443', '*.invalid', 'localhost', '1.2.3.4', [], None):
            self.send(dict(self.body, host=host), 400)
        for label, address, scheme in [('Other', '93.184.216.36', 'http'), ('ByName', 'owned.invalid', 'https'),
                                       ('SameHost', '93.184.216.34', 'https')]:
            row = add(self.desk, label, address, scheme=scheme)
            self.send(dict(self.body, selection=[self.first, row]), 400)
        self.send(dict(self.body, selection=[self.first]), 400)
        pending = self.approved()
        (self.home/'denylist.txt').write_text('93.184.216.35')
        self.send(pending, 400)

    def test_changed_during_render(self):
        body = self.approved()
        original = vpn_two_hop._render

        def changed(*args):
            result = original(*args)
            self.desk._db['session'].execute("UPDATE personal SET status='failed' WHERE id=?", (self.first['id'],))
            return result
        with patch.object(vpn_two_hop, '_render', changed):
            self.send(body, 400)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    def test_order_confirmation_and_download(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        desk = self.server.app.personal
        add(desk, 'Office', '93.184.216.34', password='first-secret')
        add(desk, 'Second', '93.184.216.35', password='second-secret')
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        for name in ('Office', 'Second'):
            panel.get_by_role('checkbox', name=name).check()
        area = panel.locator('#vpn-two-hop')
        area.locator('summary').click()
        area.get_by_role('textbox').fill('owner.invalid')
        button(area, 'Reverse order').click()
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        review = button(area, 'Review route')
        expect(review).to_be_disabled()
        trust.check()
        dialogs = []

        def accept(dialog):
            dialogs.append(dialog.message)
            dialog.accept()
        self.page.on('dialog', accept)
        with self.page.expect_download() as save:
            review.click()
        self.assertEqual(len(dialogs), 2)
        self.assertLess(dialogs[0].index('Second'), dialogs[0].index('Office'))
        self.assertIn('owner.invalid:443', dialogs[0])
        self.assertIn('passwords', dialogs[1])
        self.assertEqual(save.value.suggested_filename, 'private-route.yaml')
        doc = json.loads(save.value.path().read_bytes())
        self.assertEqual(doc['proxies'][0]['server'], '93.184.216.35')
        self.assertEqual(doc['proxies'][1]['password'], 'first-secret')
        expect(trust).not_to_be_checked()
