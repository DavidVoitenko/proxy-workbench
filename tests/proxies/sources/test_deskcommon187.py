"""One local selection from several frozen Desktop searches, through download."""
from contextlib import closing
import json
import os
import re
import sqlite3
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.jobs import test_find_desktop187 as desktop
from tests.support.web_support import ServerFixture
from tests.support.workbench_support import add_candidates, store_profile, store_result


class CommonSearches(unittest.TestCase):
    read_connection = desktop.DesktopAdvance.read_connection
    collection_write = desktop.DesktopAdvance.collection_write
    client = desktop.DesktopAdvance.client
    run_queue = desktop.DesktopAdvance.run_queue
    send = desktop.DesktopAdvance.send

    def setUp(self):
        desktop.DesktopAdvance.setUp(self)  # temporary workspace, loopback guard and mock worker
        self.now = int(time.time())
        config = json.loads(self.conn.execute("SELECT config FROM profiles WHERE id='personal'").fetchone()[0])
        self.network = proxytool.snapshot_network(config)
        config['targets'][0]['url'] = 'http://127.0.0.1:8081/'
        store_profile(self.conn, 'files', config, name='Files')

    def queue(self, profile, timings, *, want=3, paused=False, group=None):
        group = group or self.group
        reply = self.send(**dict(self.payload, profile_id=profile, collection_id=group,
                                 want=want, max_items=5000))
        self.assertTrue(reply['ok'], reply)
        key = reply['job_id']
        store = self.work.jobs()
        if paused:
            store.pause(key)
        else:
            store.start(key)
        self.conn.execute('BEGIN')
        for index, latency in timings.items():
            address = self.addresses[index]
            files = profile == 'files'
            measurement = dict(endpoint_id=db.endpoint_id(address), checked_at=self.now - (20 if files else 10),
                               valid_until=self.now + (300 if files else 600), check_passed=True,
                               min_target_reliability=1, job_id='previous' if files else key,
                               latency_ms=latency, samples=[{'detail': 'never-return'}])
            store_result(self.conn, (profile, address, measurement), collection_id=group,
                         job_id=measurement['job_id'], network_id=self.network)
        self.conn.execute("UPDATE job_item SET state='done' WHERE job_id=?", (key,))
        self.conn.commit()
        if not paused:
            store.finish(key)
        return key

    def pair(self):
        self.ids = [self.queue('personal', {0: 30, 1: 5, 2: 45}),
                    self.queue('files', {0: 15, 2: 25, 3: 5}, paused=True)]
        self._collection_find_job = None

    def read(self, **fields):
        return self.send(**dict(dict(action='common', job_ids=self.ids, want=2), **fields))

    def test_only_shared_addresses_including_protocol_and_worst_timing(self):
        self.addresses.append('socks5://127.0.0.1:10002')
        add_candidates(self.conn, self.addresses[-1:], collection_id=self.group, origin='manual')
        self.ids = [self.queue('personal', {0: 30, 1: 5, 2: 45}),
                    self.queue('files', {0: 15, 2: 25, -1: 5}, paused=True)]
        version = self.conn.execute('PRAGMA data_version').fetchone()
        with patch.object(jobrunner, 'notify_queued') as notify:
            result = self.read()
            self.assertTrue(result['ok'], result)
            self.assertTrue(result['ready'] and result['at_limit'])
            self.assertEqual([row['proxy'] for row in result['items']], self.addresses[:3:2])
            self.assertEqual([row['latency_ms'] for row in result['items']], [30, 45])
            self.assertTrue(all(row['checked_at'] == self.now-20 and row['valid_until'] == self.now+300
                                for row in result['items']))
            self.assertEqual(result['reused'], 2)
            for value in [*self.ids, 'never-return', self.addresses[1], self.addresses[-1]]:
                self.assertNotIn(value, json.dumps(result))
            for options, found in [({'want': 3}, 2), ({'max_latency_ms': 40}, 1),
                                   ({'want': 1, 'match_limit': 1}, 0), ({'min_valid_seconds': 300}, 0)]:
                short = self.read(**options)
                self.assertEqual(short['items'], [])
                self.assertFalse(short['ready'])
                self.assertEqual((short['found'], short['missing']), (found, options.get('want', 2) - found))
            notify.assert_not_called()
        self.assertEqual(version, self.conn.execute('PRAGMA data_version').fetchone())
        self.assertFalse(self.checked)

    def test_strict_group_goal_and_visibility(self):
        self.pair()
        for change in (dict(job_ids=[self.ids[0]]), dict(job_ids=self.ids[:1]*2), dict(job_ids=self.ids*5),
                       dict(job_ids='bad'), dict(job_ids=[True, False]), dict(want=True), dict(want=4),
                       dict(want=501), dict(want=0), dict(match_limit=1), dict(match_limit=1001),
                       dict(max_latency_ms=0), dict(min_valid_seconds=True), dict(min_valid_seconds=86401),
                       dict(confirm=True), dict(collection_id=self.group), dict(action='result')):
            with self.subTest(change=change):
                self.assertEqual(self.read(**change), dict(ok=False, code='invalid'))
        other = db.create_collection(self.conn, 'Another')
        add_candidates(self.conn, self.addresses, collection_id=other, origin='manual')
        mixed = self.queue('files', {}, group=other)
        for hidden in ('unknown', mixed):
            self.assertEqual(self.read(job_ids=[self.ids[0], hidden]), dict(ok=False, code='changed'))
        for field in ('find_request', 'cli_run', 'find_parent'):
            self.conn.execute('BEGIN')
            self.conn.execute("UPDATE job SET scope_json=json_set(scope_json,?,1) WHERE id=?",
                              ('$.filters.' + field, self.ids[1]))
            self.conn.commit()
            self.assertEqual(self.read(), dict(ok=False, code='changed'))
            self.assertNotIn(self.ids[1], [r['id'] for r in self.send(action='options')['recent']])
            self.conn.execute("UPDATE job SET scope_json=json_remove(scope_json,?) WHERE id=?",
                              ('$.filters.' + field, self.ids[1]))
        self.assertTrue(self.read()['ready'])
        ids = [self.queue('personal', {}) for _ in range(8)]
        self.assertTrue(self.read(job_ids=ids)['ok'])
        self.assertEqual(self.read(job_ids=ids + self.ids[:1]), dict(ok=False, code='invalid'))
        for _ in range(12):
            self.queue('personal', {})
        self._collection_find_job = self.ids[0]
        self.assertEqual(self.read(), dict(ok=False, code='changed'))

    def test_revalidate_both_queues_and_observations(self):
        changes = ["UPDATE job_item SET access_revision=2 WHERE job_id=?",
                   "DELETE FROM job_item WHERE job_id=? AND endpoint_id=(SELECT id FROM endpoints LIMIT 1)",
                   "UPDATE job SET state='running' WHERE id=?",
                   "UPDATE profiles SET config='{}' WHERE id='files'",
                   "UPDATE profiles SET archived_at=1 WHERE id='files'",
                   "UPDATE collections SET revision=revision+1 WHERE kind='private'",
                   "UPDATE collections SET archived_at=1 WHERE kind='private'",
                   "UPDATE membership SET origin='public'",
                   "INSERT INTO accesses(id,endpoint_id,mode,access_revision) SELECT 'x',id,'none',2 FROM endpoints LIMIT 1"]
        self.pair()
        backup = self.enterContext(closing(sqlite3.connect(':memory:')))
        self.conn.backup(backup)
        for sql in changes:
            with self.subTest(sql=sql):
                self.conn.execute(sql, (self.ids[1],) if '?' in sql else ())
                self.conn.commit()
                self.assertEqual(self.read(), dict(ok=False, code='changed'))
                backup.backup(self.conn)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.network_id','other') WHERE profile='files'")
        self.assertEqual(self.read()['found'], 0)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.network_id',?) WHERE profile='files'",
                          (self.network,))
        self.conn.execute("UPDATE job_item SET observation_id='replaced' WHERE job_id=?", (self.ids[1],))
        self.assertEqual(self.read()['found'], 0)

    def test_one_snapshot_then_refresh_and_refuse_expiry_during_read(self):
        self.pair()
        original = collection_find._results

        def read(*args, **kwargs):
            result = original(*args, **kwargs)
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',1) WHERE profile='files'")
            self.conn.commit()
            return result

        with patch.object(collection_find, '_results', read):
            self.assertTrue(self.read()['ready'])
        self.assertEqual(self.read()['found'], 0)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE profile='files'",
                          (self.now + 10,))
        with patch.object(collection_find.time, 'time', side_effect=[self.now, self.now + 10, self.now + 11]):
            self.assertFalse(self.read()['ready'])

    def test_actual_combined_limit_before_intersection(self):
        self.addresses.extend(f'http://127.0.0.1:{port}' for port in range(11000, 11500))
        add_candidates(self.conn, self.addresses[6:], collection_id=self.group, origin='manual')
        self.ids = [self.queue(name, dict.fromkeys(range(501), 10), want=700) for name in ('personal', 'files')]
        self.assertEqual(self.read(), dict(ok=False, code='commonLimit'))
        self.assertEqual(len(self.read(match_limit=500, want=500)['items']), 500)
        self.conn.execute("DELETE FROM results WHERE proxy=?", (self.addresses[500],))
        self.assertTrue(self.read()['ready'])

    def test_continuation_reads_earlier_approvals_only_and_validates_each(self):
        first = self.run_queue(self.send(**self.payload))
        child = self.run_queue(self.send(**desktop.DesktopAdvance.approval(first)))
        second = self.queue('files', {0: 15, 2: 25, 3: 10})
        self.ids = [child['job_id'], second]
        self.assertTrue(self.read()['ready'])
        self.assertEqual(self.read(job_ids=[first['job_id'], second])['found'], 1)
        self.conn.execute("UPDATE job_item SET access_revision=2 WHERE job_id=?", (first['job_id'],))
        self.assertEqual(self.read(), dict(ok=False, code='changed'))
        self.conn.execute("UPDATE job_item SET access_revision=1 WHERE job_id=?", (first['job_id'],))
        self.conn.execute("DELETE FROM checkpoint WHERE job_id=? AND name='quick_plan'", (first['job_id'],))
        self.assertEqual(self.read(), dict(ok=False, code='changed'))
        self.assertEqual(len(self.checked), 3)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_select_download_recheck_and_switch_back_in_chrome(self):
        from playwright.sync_api import expect, sync_playwright

        self.pair()
        other = db.create_collection(self.conn, 'Another')
        add_candidates(self.conn, self.addresses, collection_id=other, origin='manual')
        mixed = self.queue('files', {}, group=other)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        server = self.enterContext(closing(ServerFixture(self.data)))
        base = f'http://127.0.0.1:{server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async text => {window.copied = text;}}
        });""")
        page = context.new_page()
        page.set_default_timeout(10000)
        requests, downloads, errors = [], [], []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.on('download', lambda item: downloads.append(item))
        page.on('request', lambda req: requests.append(req.post_data_json)
                if req.url == base + 'api/collection-find' else None)
        page.goto(base)
        panel = page.locator('#collection-find')
        panel.locator('summary').first.click()
        mode = panel.get_by_label('Find addresses shared by several searches', exact=True)
        mode.check()
        choices = panel.get_by_role('group', name='Recent searches in private collections')
        run = panel.get_by_role('button', name='Show shared addresses')
        want = panel.locator('#find-desk-commonWant')
        result = panel.locator('textarea')
        choices.locator(f'input[value="{self.ids[0]}"]').check()
        expect(run).to_be_disabled()
        expect(choices.locator(f'input[value="{mixed}"]')).to_be_disabled()
        choices.locator(f'input[value="{self.ids[1]}"]').check()
        expect(want).to_have_attribute('max', '3')
        page.set_viewport_size(dict(width=375, height=800))
        self.assertTrue(choices.evaluate('e => e.scrollWidth <= e.clientWidth + 1'))
        want.fill('3')
        run.click()
        expect(panel).to_contain_text('Still needed 1.')
        expect(panel).to_contain_text('At least one list reached its limit')
        expect(result).to_be_hidden()
        want.fill('2')
        run.click()
        expect(result).to_have_value(re.compile(re.escape(self.addresses[0])))
        expected = self.addresses[:3:2]
        text = ''.join(value + '\n' for value in expected)
        panel.get_by_role('button', name='Copy', exact=True).click()
        expect(run).to_be_enabled()
        self.assertEqual(page.evaluate('window.copied'), text)
        for fmt in ('TXT', 'JSON'):
            with page.expect_download() as save:
                panel.get_by_role('button', name='Save as ' + fmt).click()
            content = save.value.path().read_text()
            if fmt == 'TXT':
                self.assertEqual(content, text)
            else:
                report = json.loads(content)
                self.assertEqual([row['proxy'] for row in report['items']], expected)
                self.assertTrue(report['ready'])
                self.assertNotIn('never-return', content)
        self.assertEqual(sum(body['action'] == 'common' for body in requests), 5)

        # A new winner still meets the goal, but requires a fresh review.
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',90) "
                          "WHERE profile='personal' AND proxy=?", (self.addresses[0],))
        panel.locator('#find-desk-saveText').click()
        expect(result).to_have_value(re.compile('^' + re.escape(self.addresses[2])))
        expect(panel).to_contain_text('Results changed or expired.')
        self.assertEqual(len(downloads), 2)

        # A change in one list clears the entire preview and cannot leak a partial file.
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',1) "
                          "WHERE profile='files' AND proxy=?", (self.addresses[0],))
        panel.locator('#find-desk-saveText').click()
        expect(result).to_be_hidden()
        expect(panel).to_contain_text('Still needed 1.')
        self.assertEqual(len(downloads), 2)
        want.fill('1')
        run.click()
        expect(result).to_have_value(re.compile(re.escape(self.addresses[2])))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?",
                          (db.endpoint_id(self.addresses[5]),))
        panel.locator('#find-desk-saveJson').click()
        expect(result).to_have_value('')
        expect(result).to_be_hidden()
        expect(panel).to_contain_text('Refresh the lists.')
        self.assertEqual(len(downloads), 2)
        mode.uncheck()
        expect(panel.locator('#find-desk-savedOnly')).to_be_visible()
        self.assertTrue(all(body['action'] in ('options', 'status', 'result', 'common') for body in requests))
        self.assertFalse(errors)
