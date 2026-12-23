"""Owner-only comparison of saved paths via the local Jobs dialog."""
from contextlib import closing
import json
import unittest

from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.health import test_digest_desktop165 as desktop, test_path_recovery174 as paths
from tests.web.api.test_apiv1_service import ADMIN, get
from tests.desktop.updates.test_inspection_browser import chrome
from tests.support.web_support import ServerFixture
from tests.support.workbench_support import add_candidates


class DesktopPaths(unittest.TestCase):
    setUp = desktop.Private.setUp
    client = desktop.Private.client
    start = desktop.Private.start
    segment = desktop.Private.segment
    resume = paths.Paths.resume

    def test_owner_receives_only_numbered_paths_with_current_permissions(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: 200, 'succeeded')
        client = self.enterContext(closing(ServerFixture(self.home))).client
        body = dict(digest=True, job_id=key, collection_id=self.group)
        before = list(self.conn.iterdump())
        reply = client.post(desktop.PATH, json=body)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json()['path_recovery'], dict(
            recovered=[dict(service=s, item=i, first_run=1, first_failure='http_503',
                            last_run=2, last_result='passed', last_pass_run=2)
                       for s in (1, 2) for i in (1, 2, 3)],
            unconfirmed=[], still_failing=[], unavailable_runs=[]))
        for marker in ('summary', 'recommendation', '192.0.2.', '://', 'owner1.', 'job-', self.group,
                       'paths_digest', 'fixture', 'Owners'):
            self.assertNotIn(marker, reply.text)
        self.assertEqual(before, list(self.conn.iterdump()))
        api = get(self.api, '/v1/jobs/' + key, key=ADMIN.key_id, query='digest=true')
        self.assertEqual(api.status_code, 200)
        self.assertNotIn('path_recovery', api.json()['digest'])
        rules = self.home / 'denylist.txt'
        rules.write_text('192.0.2.1\n')
        self.assertEqual(client.post(desktop.PATH, json=body).status_code, 409)
        rules.write_text('')
        self.assertEqual(client.post(desktop.PATH, json=body).status_code, 200)
        self.conn.execute('UPDATE accesses SET access_revision=2 WHERE endpoint_id=?', (self.keys[0],))
        self.conn.commit()
        revoked = client.post(desktop.PATH, json=body)
        self.assertEqual(revoked.status_code, 409)
        self.assertNotIn('path_recovery', revoked.text)

    @desktop.browser
    def test_relapse_on_one_service_then_missing_history_on_refresh(self):
        from playwright.sync_api import expect

        key = self.start()
        self.segment(lambda i, s: 502 if s == 1 else 504, 'paused')
        self.resume(lambda i, s: 200 if s == 1 else 503)
        saved = self.resume(lambda i, s: 503 if s == 1 else 200)
        page = chrome(self, 'pools')
        page.evaluate("setLang('ru')")
        sent = []
        page.on('request', lambda r: sent.append(r.post_data_json) if r.url.endswith(desktop.PATH) else None)
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        summary = panel.locator('.digest-paths')
        expect(summary).to_contain_text('Проверка пройдена · 3 · Повторный сбой · 3 · Нет подтверждения · 0')
        first = panel.locator('[data-digest-service="1"] [data-digest-paths="still_failing"]')
        first.locator('summary').click()
        expect(first.locator('li')).to_have_count(3)
        expect(first.locator('li').first).to_have_text(
            'Строка задания 1 · Запуск 1 · HTTP 502 → Запуск 2 · Успешно → Запуск 3 · HTTP 503')
        second = panel.locator('[data-digest-service="2"] [data-digest-paths="recovered"]')
        second.locator('summary').click()
        expect(second.locator('li').last).to_have_text('Строка задания 3 · Запуск 1 · HTTP 504 → Запуск 3 · Успешно')
        self.assertEqual(sent, [dict(digest=True, job_id=key, collection_id=self.group)])
        self.assertEqual(self.store.job(key).state, 'paused')
        saved['interruption']['paths'][0][0] = 'PRIVATE'
        self.store.save_checkpoint(key, 'execution', saved, emit=False)
        panel.get_by_role('button', name='Обновить', exact=True).click()
        expect(summary).to_contain_text('Номера записей недоступны для запусков 1, 2, 3')
        expect(summary).to_contain_text('не удалось определить маршруты')
        expect(panel.locator('[data-digest-paths]')).to_have_count(0)
        expect(panel).not_to_contain_text('PRIVATE')

    @desktop.browser
    def test_large_queue_pages_are_local_and_lazy(self):
        from playwright.sync_api import expect

        extra = [f'http://{net}.{i}:8080' for net in ('198.51.100', '203.0.113') for i in range(1, 248)]
        add_candidates(self.conn, extra, collection_id=self.group, origin='manual')
        self.proxies.extend(extra)
        config, = self.conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()
        target = json.loads(config)['targets'][0]
        targets = [dict(target, url=f'https://owner{i}.invalid/check') for i in range(1, 21)]
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.targets',json(?)) WHERE id='fixture'",
                          (json.dumps(targets),))
        self.conn.commit()
        key = self.start(cap=12000)
        saved = self.segment(lambda i, s: 503, 'paused')
        # Populate the maximum-size saved interruption without dispatching 10,000 attempts.
        event = saved['interruption']
        window = event['windows'][0]
        for counts, codes in zip(window['services'], window['refusals']):
            counts['service'] = codes['503'] = 500
        event['paths'] = [['C' * 500] * 20]
        event['paths_digest'] = jobs._digest(key, event['digest'], event['windows'], event['paths'])
        saved['requests'] = 10000
        saved['budget_remaining']['requests'] = 2000
        self.store.save_checkpoint(key, 'execution', saved, emit=False)
        page = chrome(self, 'pools')
        sent = []
        page.on('request', lambda r: sent.append(r.url) if r.url.endswith(desktop.PATH) else None)
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        expect(panel.locator('[data-digest-paths]')).to_have_count(20)
        expect(panel.locator('li')).to_have_count(0)
        page.set_viewport_size(dict(width=375, height=800))
        last = panel.locator('[data-digest-service="20"] [data-digest-paths="unconfirmed"]')
        last.locator('summary').click()
        expect(panel.locator('li')).to_have_count(25)
        expect(last.locator('li').first).to_have_text('Row in job 1 · Run 1 · HTTP 503 → No later attempt')
        last.get_by_role('button', name='Next').click()
        expect(last).to_contain_text('26–50 / 500')
        expect(last.locator('li').first).to_contain_text('Row in job 26')
        self.assertTrue(panel.evaluate('el => el.scrollWidth <= el.clientWidth'))
        last.get_by_role('button', name='Previous').click()
        expect(last).to_contain_text('1–25 / 500')
        last.locator('summary').click()
        expect(panel.locator('li')).to_have_count(0)
        self.assertEqual(len(sent), 1)
