"""Offline fallback checks and an opt-in click through the built macOS app."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.reports import local_explanation as model
from tests.proxies.health import test_service_result_acceptance as services


class ReferenceTests(unittest.TestCase):
    def test_reference_is_distinct_from_an_apple_answer(self):
        for lang, label in [('en', 'App reference without model assistance'),
                            ('ru', 'Справочник приложения без участия модели')]:
            result = model.explain('HTTP_503', lang=lang, platform_name='linux')
            self.assertFalse(result['ok'])
            self.assertFalse(result['network_used'])
            self.assertIsNone(result['explanation'])
            self.assertEqual(result['reason'], 'unsupported_platform')
            rendered = model.render(result)
            for part in (result['message'], label, result['fallback']['safe_hint']):
                self.assertIn(part, rendered)
            self.assertNotIn('fallback', model.status(lang=lang, platform_name='linux'))
            self.assertNotIn('fallback', model.explain('unknown', lang=lang, platform_name='linux'))


APP = os.environ.get('PROXY_WORKBENCH_TEST_LOCAL_APP')


@unittest.skipUnless(sys.platform == 'darwin' and APP and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'Requires an explicitly selected macOS app and local Chrome')
class PackagedHelperTests(unittest.TestCase):
    setUp = services.ServiceResults.setUp
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job

    def test_manual_explanation_of_saved_503(self):
        from playwright.sync_api import expect, sync_playwright
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'packaging'))
        try:
            import verify_delivery as delivery
        finally:
            sys.path.pop(0)

        # A short HOME keeps the macOS control socket under its path limit.
        home = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp')))
        env = delivery.child_environment(home, {'PROXY_WORKBENCH_SYSTEM_PROXY': '0'})
        data = delivery.per_user_folders(home, env)['data']
        data.mkdir(parents=True)
        job = self.run_job(503)
        database = data / 'proxies.sqlite3'
        with closing(sqlite3.connect(database)) as conn:
            self.conn.backup(conn)

        def saved_attempt():
            with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as reader:
                return reader.execute('SELECT r.payload,o.verdict FROM results r JOIN observations o '
                                      'ON r.observation_id=o.id').fetchall()

        before = saved_attempt()
        self.assertEqual(len(before), 1)
        program = delivery.executable(Path(APP).resolve(strict=True))
        helper = program.parent / model.BUNDLE_SUBFOLDER / model.HELPER_NAME
        status = json.loads(subprocess.check_output([helper, 'status', '--lang', 'en'], env=env, timeout=20))
        self.assertEqual(status['schema'], model.HELPER_SCHEMA)
        self.assertIs(status['framework_compiled'], True)
        self.assertIs(status['os_supported'], True)
        process, address = delivery.launch(program, env, data=data, extra=['--no-tray'])
        self.addCleanup(delivery.stop, process)
        port = json.loads(address.read_text(encoding='utf-8'))['port']
        base = f'http://127.0.0.1:{port}/'
        pw = self.enterContext(sync_playwright())
        browser = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(browser.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        requests = []
        page.on('request', lambda r: requests.append(r.post_data_json)
                if r.url == base + 'api/results/local-explanation' else None)
        page.goto(base + '#results')
        page.locator('#open-local-failures').click()
        page.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])').click()
        detail = page.locator('#local-attempt-detail')
        ask = detail.get_by_role('button', name='Why did this check fail?', exact=True)
        expect(ask).to_be_visible()
        expect(detail).to_contain_text('503')
        self.assertEqual(requests, [])
        with page.expect_response('**/api/results/local-explanation') as reply:
            ask.click()
        self.assertEqual(requests, [dict(job_id=job['job_id'], item=1, attempt=1, lang='en')])
        self.assertEqual(reply.value.status, 200)
        result = reply.value.json()
        self.assertEqual(result['backend'], model.BACKEND_NAME)
        self.assertEqual(result['code'], 'HTTP_503')
        self.assertIs(result['network_used'], False)
        if status['available']:
            self.assertIs(result['ok'], True, result['reason'])
            self.assertNotIn('fallback', result)
            for field in ('probable_cause', 'safe_hint'):
                expect(detail).to_contain_text(result['explanation'][field])
        else:
            self.assertIs(result['ok'], False)
            self.assertIsNone(result['explanation'])
            self.assertEqual(result['status'], 'unavailable')
            self.assertEqual(result['reason'], status['reason'])
            expect(detail).to_contain_text(result['message'])
            expect(detail).to_contain_text('App reference without model assistance')
            expect(detail).to_contain_text(result['fallback']['safe_hint'])
            expect(detail).not_to_contain_text('Possible cause')
        expect(detail.get_by_role('button', name='Try explaining again', exact=True)).to_be_enabled()
        expect(detail).to_contain_text('503')
        self.assertEqual(before, saved_attempt())
        self.assertEqual(len(self.calls), 1)
        print(json.dumps(dict(helper=status['reason'], desktop=result['reason'], code=result['code'],
                              generated=result['ok'], reference='fallback' in result, saved_unchanged=True)))
