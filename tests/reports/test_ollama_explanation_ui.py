"""Opt-in Chrome click through the saved failure UI to a resident local model."""
import json
import os
import unittest

from proxy_workbench.reports import local_ollama
from tests.desktop.updates import test_inspection_browser as inspection
from tests.proxies.health import test_service_result_acceptance as services
from tests.reports.test_ollama_live153 import MODEL


@unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1' and
                     os.getenv('PWB_OLLAMA_UI') == '1', 'requires Chrome and a trusted resident lab model')
class OllamaExplanationUI(unittest.TestCase):
    setUp = services.ServiceResults.setUp
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job

    def saved(self):
        return self.conn.execute(
            'SELECT r.payload, o.verdict FROM results r JOIN observations o ON r.observation_id=o.id'
        ).fetchall()

    def test_saved_503(self):
        from playwright.sync_api import expect

        job = self.run_job(503)
        before = self.saved()
        self.assertEqual(len(before), 1)
        page = inspection.chrome(self, 'results')
        requests = []
        path = '/api/results/local-explanation'
        page.on('request', lambda r: requests.append(r.post_data_json) if r.url.endswith(path) else None)
        for lang, ask, selected in (
            ('en', 'Ask local Ollama', 'Ollama selected this guidance from the app reference.'),
            ('ru', 'Спросить локальную Ollama', 'Ollama выбрала подсказку из справочника приложения.'),
        ):
            page.evaluate("lang => localStorage.setItem('proxy-workbench-lang', lang)", lang)
            page.reload()
            page.locator('#open-local-failures').click()
            page.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])').click()
            detail = page.locator('#local-attempt-detail')
            expect(detail).to_contain_text('503')
            engine = detail.get_by_role('combobox')
            tag = detail.locator('input[type="text"]')
            expect(engine).to_have_value('apple_foundation_models')
            expect(tag).to_be_hidden()
            expect(tag).to_be_disabled()
            engine.select_option('ollama')
            expect(tag).to_be_empty()
            button = detail.get_by_role('button', name=ask, exact=True)
            tag.fill('smollm2:cloud')
            button.click()
            expect(tag).to_be_focused()
            self.assertEqual(requests, [])
            tag.fill(MODEL)
            expect(button).to_be_enabled()
            self.assertEqual(requests, [])
            with page.expect_response('**' + path) as reply:
                button.click()
            self.assertEqual(requests, [dict(job_id=job['job_id'], item=1, attempt=1, lang=lang,
                                             backend='ollama', model=MODEL)])
            requests.clear()
            self.assertEqual(reply.value.status, 200)
            result = reply.value.json()
            self.assertEqual(result['reason'], 'ollama_ok')
            self.assertIs(result['ok'], True)
            self.assertEqual(result['lang'], lang)
            self.assertEqual(result['backend'], 'ollama')
            self.assertEqual(result['transport'], 'loopback')
            self.assertIs(result['network_used'], True)
            self.assertIs(result['external_network_used'], False)
            self.assertEqual(result['code'], 'HTTP_503')
            self.assertEqual(result['category'], 'target_unavailable')
            self.assertNotIn('fallback', result)
            choices = local_ollama.options('HTTP_503', 'target_unavailable', lang)
            self.assertIn(result['explanation'], choices.values())
            output = detail.locator('section').get_by_role('status')
            expect(output).to_contain_text(selected)
            for field in ('probable_cause', 'safe_hint'):
                expect(output).to_contain_text(result['explanation'][field])
            expect(detail).to_contain_text('503')
            displayed = output.inner_text()
            detail.get_by_role('button', name='Close' if lang == 'en' else 'Закрыть', exact=True).click()
            page.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])').click()
            expect(engine).to_have_value('apple_foundation_models')
            expect(tag).to_be_hidden()
            expect(tag).to_be_empty()
            expect(output).to_be_empty()
            self.assertEqual(requests, [])
            self.assertEqual(before, self.saved())
            self.assertEqual(len(self.calls), 1)
            print(json.dumps(dict(lang=lang, code=result['code'], reason=result['reason'],
                                  saved_unchanged=True, displayed=displayed), ensure_ascii=False))
