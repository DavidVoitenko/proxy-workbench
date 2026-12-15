"""Desktop acceptance with two local non-forwarding targets and synthetic private rows."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import db, network_facts, proxytool
from tests import test_group_ports as ports, test_group_target_filter as targets
from tests import test_personal_browser as browser, test_purchase_network as purchases


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class GroupPurchaseBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)
    upstream = ports.GroupPortTests.upstream
    request = ports.GroupPortTests.request

    def test_select_verified_site_start_group_and_preserve_unavailable_target(self):
        from playwright.sync_api import expect
        with closing(proxytool.open_db(self.home / db.DB_FILENAME)) as conn, conn:
            conn.execute('INSERT INTO profiles(id, config) VALUES(?, ?)', (targets.PROFILE, json.dumps(targets.CONFIG)))
        first, second = self.upstream(b'first'), self.upstream(b'second')
        targets.publish(self.home, [targets.measured(first), targets.measured(second, 1)])
        self.page.locator('button.nav[data-tab=gateway]').click()
        area = self.page.locator('#group-ports')
        self.button(area, 'Add group').click()
        form = area.locator('#group-ports-form')
        form.locator('[name=name]').fill('Local fixture')
        port = ports.free_port()
        form.locator('[name=port]').fill(str(port))
        site = form.locator('[name=target_id]')
        site.select_option(label='second.invalid · #2')
        token = site.input_value()
        self.assertRegex(token, '^[a-f0-9]{64}$')
        self.assertNotIn(targets.PRIVATE, area.inner_html())
        self.button(form, 'Save group').click()
        start = self.button(area, f'Start port · Local fixture · {port}')
        expect(start).to_be_visible()
        expect(area.locator('tbody')).to_contain_text('second.invalid · #2')
        start.click()
        stop = self.button(area, f'Stop port · Local fixture · {port}')
        expect(stop).to_be_visible()
        self.assertTrue(self.request(port).endswith(b'second'))
        stop.click()
        expect(start).to_be_visible()
        with closing(proxytool.open_db(self.home / db.DB_FILENAME)) as conn, conn:
            conn.execute('UPDATE profiles SET config=? WHERE id=?', ('{}', targets.PROFILE))
        self.button(area,'Refresh').click()
        expect(area.locator('tbody')).to_contain_text('Saved check unavailable')
        self.button(area, f'Edit · Local fixture · {port}').click()
        expect(site).to_have_value(token)
        self.button(form, 'Save group').click()
        expect(form).to_be_hidden()
        info = self.server.client.get('/api/group-ports').json()
        self.assertEqual(info['groups'][0]['target_id'], token)
        self.assertEqual(info['groups'][0]['available'], 0)
        self.assertNotIn(targets.PRIVATE, json.dumps(info))

    def test_purchase_address_match_public_membership_and_anonymous_download(self):
        from playwright.sync_api import expect
        facts = self.home / 'Private-File.csv'
        facts.write_text(purchases.DATA)
        self.enterContext(patch.dict(os.environ, {network_facts.ENV_NAME: str(facts)}))
        self.addCleanup(network_facts._cached.cache_clear)
        desk = self.server.app.personal
        lines = ['http://Private-Login:Private-Password@192.0.2.5:8080',
                 'socks5://192.0.2.5:8080', 'http://192.0.2.161:8080', 'https://203.0.113.1:8080']
        ticket = desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
        saved = desk.handle('import', dict(ticket=ticket, storage='session', provider='Private-Supplier'))
        self.assertEqual(saved['added'], 4)
        with closing(proxytool.open_db(self.home / db.DB_FILENAME)) as conn, conn:
            endpoint = db.upsert_endpoint(conn,purchases.FIRST)
            db.add_member(conn, db.PUBLIC_COLLECTION_ID, endpoint)
        area = self.page.locator('#provider-comparison')
        self.button(area,'Review a purchase').click()
        until = area.get_by_label('Added through (UTC)',exact=True)
        until.fill((datetime.now(timezone.utc)+timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%S'))
        network = area.locator('select[name=network_type]')
        network.select_option('residential')
        area.locator('input[name=public_overlap]').check()
        self.button(area, 'Build report').click()
        details = area.locator('[role=region] tbody tr')
        expect(details).to_have_count(4)
        expect(details.filter(has_text='Different network type')).to_have_count(1)
        expect(details.filter(has_text='In the public list')).to_have_count(1)
        save = self.button(area, 'Save report as JSON')
        with self.page.expect_download() as downloading:
            save.click()
        raw = downloading.value.path().read_text()
        report = json.loads(raw)
        self.assertEqual(report['network'], dict(state='ready', matched=2, mismatched=1, unknown=1))
        self.assertEqual(report['public_overlap'], dict(state='ready', matched=1, not_listed=3, unknown=0))
        for marker in ('Private-', '192.0.2.', '203.0.113.', str(self.home), *[r['id'] for r in saved['items']]):
            self.assertNotIn(marker, raw)
        network.select_option('mobile')
        expect(save).to_have_count(0)
        expect(details).to_have_count(0)
