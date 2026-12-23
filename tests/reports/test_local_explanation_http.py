"""Saved public failures are the only GUI input to the local explainer."""
from contextlib import closing
from http.client import HTTPMessage
import io
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.reports import local_explanation as model
from proxy_workbench.proxies.health import local_failures
from proxy_workbench.web.strict_post import StrictPostMixin
from tests.desktop.updates import test_inspection_browser as inspection
from tests.proxies.health import test_service_result_acceptance as services
from tests.support.web_support import ServerFixture


PATH = '/api/results/local-explanation'


def response():
    return dict(schema=model.SCHEMA, version=1, lang='en', backend=model.BACKEND_NAME,
                action='explain', ok=True, available=True, status='ok', network_used=False,
                explanation=dict(probable_cause='The proxy needs authentication.',
                                 safe_hint='Review the saved access with the provider.'))


class LocalExplanationHTTP(unittest.TestCase):
    setUp = services.ServiceResults.setUp
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job

    def request_fixture(self):
        job = self.run_job(407)
        server = self.enterContext(closing(ServerFixture(self.home)))
        return server, dict(job_id=job['job_id'], item=1, attempt=1, lang='en')

    def test_only_approved_code_reaches_helper(self):
        server, body = self.request_fixture()
        with patch.object(model, 'desktop', return_value=response()) as explain:
            answer = server.client.post(PATH, json=body)
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(answer.json(), response())
        self.assertEqual(answer.headers['cache-control'], 'no-store')
        explain.assert_called_once_with(dict(action='explain', code='HTTP_407', category='proxy_auth', lang='en'))
        self.assertEqual(len(self.calls), 1)

    def test_invalid_missing_busy_and_overrides_do_not_trigger_generation(self):
        server, body = self.request_fixture()
        with patch.object(model, 'desktop', side_effect=AssertionError('unexpected model call')):
            for extra in ({'category':'blocked'}, {'helper':'private-marker'}, {'prompt':'private-marker'},
                          {'item':True}, {'attempt':0}, {'lang':'fr'}, {'lang':[]}, {'job_id':None}):
                answer = server.client.post(PATH, json=dict(body, **extra))
                self.assertEqual(answer.status_code, 400, answer.text)
                self.assertNotIn('private-marker', answer.text)
            self.assertEqual(server.client.post(PATH, json=dict(body, item=500)).status_code, 409)
            self.assertEqual(server.client.post(PATH+'?helper=1', json=body).status_code, 400)
            duplicate = json.dumps(body)[:-1] + ', "lang":"en"}'
            self.assertEqual(server.client.post(PATH, content=duplicate).status_code, 400)
            self.assertEqual(server.client.post(PATH, content=' '*1025).status_code, 413)
            with server.app._local_explanation:
                busy = server.client.post(PATH, json=body)
            self.assertEqual(busy.status_code, 409)
            self.assertEqual(busy.json()['code'], 'explanation_busy')
            self.assertEqual(server.client.post(PATH, json=body, headers={'Origin':'https://example.invalid'}).status_code, 403)

    def test_helper_error_does_not_disclose_a_path_or_lock_the_next_call(self):
        server, body = self.request_fixture()
        with patch.object(model, 'desktop', side_effect=[OSError('private-marker'), response()]):
            answer = server.client.post(PATH, json=body)
            self.assertEqual(answer.status_code, 409)
            self.assertNotIn('private-marker', answer.text)
            self.assertEqual(server.client.post(PATH, json=body).json(), response())

    def test_error_responses_release_lock_before_respond(self):
        server, body = self.request_fixture()
        raw = json.dumps(body).encode('utf-8')
        invalid = local_failures.LocalFailureError.__new__(local_failures.LocalFailureError)
        invalid.code = 'invalid_request'

        def call():
            recorded = []
            headers = HTTPMessage()
            headers['Content-Length'] = str(len(raw))
            headers['Content-Type'] = 'application/json'

            class Handler(StrictPostMixin):
                path = PATH
                app = server.app

                def __init__(self):
                    self.headers = headers
                    self.rfile = io.BytesIO(raw)

                def respond(self, status, data):
                    free = self.app._local_explanation.acquire(blocking=False)
                    if free:
                        self.app._local_explanation.release()
                    recorded.append((status, data['code'], free))
                    return status, data

            Handler()._strict_post(PATH)
            return recorded

        with patch.object(model, 'desktop', side_effect=OSError('private-marker')):
            self.assertEqual(call(), [(409, 'explanation_unavailable', True)])
        with patch.object(model, 'from_saved_attempt', return_value=None):
            self.assertEqual(call(), [(409, 'attempt_unavailable', True)])
        with patch.object(local_failures, 'explain', side_effect=invalid):
            self.assertEqual(call(), [(400, 'invalid_request', True)])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class LocalExplanationBrowser(unittest.TestCase):
    setUp = services.ServiceResults.setUp
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job

    def test_user_click_only_and_invalidation(self):
        from playwright.sync_api import expect
        self.run_job(407)
        with patch.object(model, 'desktop', return_value=response()) as explain:
            page = inspection.chrome(self, 'results')
            page.locator('#open-local-failures').click()
            dialog = page.locator('#local-failures-dialog')
            dialog.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])').click()
            detail = dialog.locator('#local-attempt-detail')
            ask = detail.get_by_role('button', name='Why did this check fail?', exact=True)
            expect(ask).to_be_visible()
            explain.assert_not_called()
            with page.expect_response('**' + PATH) as reply:
                ask.click()
            self.assertEqual(set(reply.value.request.post_data_json), {'item','attempt','job_id','lang'})
            expect(detail).to_contain_text('Review the saved access with the provider.')
            explain.assert_called_once()
            dialog.locator('[data-reason="blocked"]').click()
            expect(detail).to_be_empty()
            self.assertEqual(len(self.calls), 1)

    def test_no_model_reports_unavailability_and_keeps_saved_details(self):
        from playwright.sync_api import expect
        self.run_job(407)
        page = inspection.chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        dialog.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])').click()
        detail = dialog.locator('#local-attempt-detail')
        detail.get_by_role('button', name='Why did this check fail?', exact=True).click()
        expect(detail.get_by_role('button', name='Try explaining again', exact=True)).to_be_enabled()
        expect(detail).to_contain_text('407')
        expect(detail).not_to_contain_text('Possible cause')
        self.assertEqual(len(self.calls), 1)
