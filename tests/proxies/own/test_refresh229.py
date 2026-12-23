"""Provider review uses local fixtures only. No live provider or password store."""
import os
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.providers import test_provider_lists as fixture
from tests.proxies.own import test_proxyseller as seller
from tests.proxies.providers.test_provider_lists import cheap
from tests.proxies.own.test_provider_sync import page, row


class ReviewCounts(unittest.TestCase):
    setUp = fixture.ProviderListTests.setUp
    start = fixture.ProviderListTests.start
    response = fixture.ProviderListTests.response
    private = fixture.ProviderListTests.private
    call = fixture.ProviderListTests.call
    connect = fixture.ProviderListTests.connect
    records = fixture.ProviderListTests.records

    def test_same_size_split_by_id_including_country_and_combined_change(self):
        self.connect([cheap(i) for i in range(1, 7)], storage='session')
        before = self.records()
        self.pages.append([cheap(7), cheap(5), dict(cheap(4), countryCode='FR'),
                           cheap(3, login='new-login', password='new-password'),
                           cheap(2, protocol='HTTPS'), cheap(1, password='only-password')])
        plan = self.call('refresh', storage='session')
        self.assertTrue(plan['review'])
        self.assertEqual(self.records(), before)
        expected = dict(added=1, removed=1, changed=3, unchanged=2, skipped=0)
        self.assertEqual({k: v for k, v in plan.items() if k not in ('review', 'ticket')},
                         dict(expected, review_counts=dict(before=6, after=6, missing=1, collision_removals=0,
                              password_only=1, parameters_only=1, both=1, country_only=1, unchanged=1)))
        applied = self.call('apply', storage='session', confirm=True, ticket=plan['ticket'])
        self.assertEqual({k: applied[k] for k in expected}, expected)
        self.assertEqual(applied['count'], 6)
        self.assertEqual(len(self.requests), 2)
        self.assertNotIn('review_counts', self.call('status', storage='session'))
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('apply', storage='session', confirm=True, ticket=plan['ticket'])

    def test_colliding_move_is_a_removal_but_the_id_was_not_missing(self):
        self.connect([cheap(1), cheap(2), cheap(3)], storage='session')
        preview = self.desk.handle('preview', dict(text='11.22.33.45:8001:manual:synthetic'))
        self.desk.handle('import', dict(ticket=preview['ticket'], storage='session'))
        before = self.records()
        self.pages.append([cheap(1, host='11.22.33.45', login='manual'), cheap(2)])
        plan = self.call('refresh', storage='session')
        self.assertEqual((plan['removed'], plan['changed'], plan['skipped']), (2, 0, 1))
        self.assertEqual(plan['review_counts'], dict(before=3, after=1, missing=1, collision_removals=1,
                         password_only=0, parameters_only=0, both=0, country_only=0, unchanged=1))
        self.call('discard', storage='session', ticket=plan['ticket'])
        self.assertEqual(self.records(), before)
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('apply', storage='session', confirm=True, ticket=plan['ticket'])

    def test_multipage_replacement_still_requires_the_original_revision(self):
        self.connect(page(row(1), row(2)), source='webshare', storage='session')
        self.pages.extend([page(row(1, user='changed-user'), count=2, more='next'), page(row(3), count=2)])
        plan = self.call('refresh', source='webshare', storage='session')
        self.assertEqual(plan['review_counts'], dict(before=2, after=2, missing=1, collision_removals=0,
                         password_only=0, parameters_only=1, both=0, country_only=0, unchanged=0))
        self.desk.handle('update', dict(ids=[self.records()[0]['id']], note='private-note'))
        before = self.records()
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('apply', source='webshare', storage='session', confirm=True, ticket=plan['ticket'])
        self.assertEqual(self.records(), before)
        self.assertEqual(len(self.requests), 3)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DesktopReview(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_review_and_dialog_show_same_counts_before_commit(self):
        from playwright.sync_api import expect
        replies = [seller.account(*(seller.record(i) for i in range(1, 5))),
                   seller.account(seller.record(5), seller.record(2, password='password-change'),
                                  seller.record(3, login='login-change'), seller.record(4))]

        def reply(request):
            self.assertEqual(request.method, 'GET')
            self.assertEqual(request.url.host, 'proxy-seller.com')
            return httpx.Response(200, json=replies.pop(0))

        desk = self.server.app.personal
        desk.sync.transport = httpx.MockTransport(reply)
        panel = self.page.locator('#personal-providers')
        def button(name):
            return panel.get_by_role('button', name=name, exact=True)

        panel.get_by_role('button', name='Providers · Webshare').click()
        panel.locator('select:has(option[value=proxyseller])').select_option('proxyseller')
        panel.get_by_label('Proxy-Seller API key', exact=True).fill(seller.KEY)
        button('Preview list').click()
        button('Connect and import').click()
        expect(panel).to_contain_text('Managed entries 4')
        before = desk.handle('list', {})['items']
        button('Refresh Proxy-Seller').click()
        apply = button('Apply changes')
        expect(apply).to_be_visible()
        prompts = []

        def cancel(dialog):
            prompts.append(dialog.message)
            dialog.dismiss()

        self.page.once('dialog', cancel)
        apply.click()
        self.assertEqual(desk.handle('list', {})['items'], before)
        for text in (panel.inner_text(), prompts[0]):
            for label in ('Managed entries 4 → 4', 'added 1', 'removed 1', 'Missing from list 1',
                          'Access changes 2', 'password only 1', 'endpoint or username only 1',
                          'both 0', 'unchanged 1'):
                self.assertIn(label, text)
            for marker in (seller.LOGIN, seller.KEY, seller.PASSWORD, '11.22.33.44', 'password-change',
                           'login-change', 'fewer active entries', 'workspace.'):
                self.assertNotIn(marker, text)
        self.page.once('dialog', lambda dialog: dialog.accept())
        apply.click()
        expect(apply).to_have_count(0)
        self.assertNotEqual(desk.handle('list', {})['items'], before)
        self.assertFalse(replies)

    def test_russian_review_of_equal_size_proxycheap_list(self):
        from playwright.sync_api import expect
        replies = [[cheap(1), cheap(2)], [cheap(2, password='password-change'), cheap(3)]]

        def reply(request):
            self.assertEqual(request.method, 'GET')
            self.assertEqual(request.url.host, 'api.proxy-cheap.com')
            return httpx.Response(200, json=replies.pop(0))

        desk = self.server.app.personal
        desk.sync.transport = httpx.MockTransport(reply)
        fields = dict(source='proxycheap', storage='session')
        plan = desk.handle('provider-preview', dict(fields, key=fixture.KEY, secret=fixture.SECRET))
        desk.handle('provider-connect', dict(fields, ticket=plan['ticket'], confirm=True))
        self.page.locator('#sidebar-lang-toggle').click()
        self.page.locator('#lang-menu').get_by_text('Русский', exact=True).click()
        panel = self.page.locator('#personal-providers')
        panel.get_by_role('button', name='Провайдеры · Webshare').click()
        panel.locator('select:has(option[value=proxycheap])').select_option('proxycheap')
        panel.get_by_role('button', name='Обновить Proxy-Cheap').click()
        expect(panel.get_by_role('button', name='Применить изменения')).to_be_visible()
        expect(panel).to_contain_text('Записей поставщика 2 → 2')
        expect(panel).to_contain_text('Пропало из списка 1')
        expect(panel).to_contain_text('только пароль 1')
        expect(panel).not_to_contain_text('меньше активных записей')
        self.assertFalse(replies)
