"""One real engine row per check, local fixed replies, then offline inspection."""
import asyncio
import json
import os
import ssl
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.reports import attempt_report, check_explanation
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.reports import test_tunnel_loopback132 as refusals
from tests.support import web_support


class SavedCheck(unittest.TestCase):
    # The TLS fixture creates a disposable CA and leaf certificate. Both
    # responders stay on loopback and never resolve or forward the request.
    setUp = tls.ExitSampleTLSTests.setUp
    command = refusals.DirectTunnelCheck.command

    def measure(self, endpoint):
        config = proxytool.validate_targets(
            [dict(url=tls.ECHO_URL, method='GET', statuses=[200])],
            SimpleNamespace(attempts=1, timeout=3, max_bytes=1024))
        row = asyncio.run(proxytool.check_proxy(endpoint, config, proxytool.Rate(0)))
        self.assertFalse(row['is_working'])
        self.assertEqual(row['requests'], 1)
        return row

    def refused(self, scheme, code):
        with refusals.rejecting_proxy(scheme, code) as (endpoint, events):
            row = self.measure(endpoint)
        self.assertEqual(events, [code])
        return row

    def service(self):
        server = tls.ExitSampleTLSTests._serve(self, [(503, refusals.SECRET.encode())])
        with patch.object(proxytool, 'TLS', ssl.create_default_context(cafile=str(self.ca))):
            row = self.measure(f'http://127.0.0.1:{server.server_port}')
        self.assertEqual([path for path, _ in server.tunnels], ['echo.example.test:443'])
        self.assertEqual([path for path, _ in server.requests], ['/ip'])
        return row

    def private(self, text):
        for marker in ('127.0.0.1', 'echo.example.test', refusals.SECRET, 'X-Private', '<script', 'src=', 'href='):
            self.assertNotIn(marker, text)

    def verify(self, row, wire, layer, origin, failed, fields):
        self.assertEqual(row['samples'][0]['wire'], wire)
        saved = self.home / 'check.json'
        saved.write_text(json.dumps(row), encoding='utf-8')
        lesson = attempt_report._lesson(check_explanation.load_report(saved), {}, 1)
        self.private(json.dumps(lesson))
        step, = lesson['attempts']
        self.assertEqual((step['layer'], step['origin'], step['wire']), (layer, origin, wire))
        self.assertEqual(step['sent'], 'sentHeaders' if layer == 'service' else 'sendStopped')
        self.assertEqual(step['status'], 503 if layer == 'service' else None)
        self.assertEqual(step['proxy_status'], wire.get('status'))
        self.assertEqual([s['stage'] for s in step['stages']], list(check_explanation.STAGES))
        for stage in step['stages']:
            self.assertIsNone(stage['duration_ms'])
            if stage['stage'] == failed:
                self.assertEqual((stage['status'], stage['timing_source']), ('failed', 'attempt_total_only'))
                self.assertEqual(stage['elapsed_ms'], row['samples'][0]['ms'])
            else:
                self.assertIsNone(stage['elapsed_ms'])
        for lang, dash in [('ru', 'Прочерк означает'), ('en', 'A dash means')]:
            args = ('explain-check', str(saved), '--attempt', '1', '--evidence', '--lang', lang)
            raw = self.command(*args, '--json')
            self.private(raw)
            result = json.loads(raw)
            self.assertFalse(result['network_used'])
            ev = result['evidence_report']
            self.assertEqual(ev['failure_separation']['decisive_layer'], layer)
            trace, = ev['stage_trace']['attempts']
            self.assertEqual(trace['handshake']['observed'], wire)
            self.assertEqual(trace['stages'], step['stages'])
            path = self.home / f'{lang}.html'
            self.command(*args, '--html', str(path))
            html = path.read_text(encoding='utf-8')
            self.private(html)
            for value in (f'<html lang="{lang}">', "default-src 'none'", dash, result['reason'], *fields):
                self.assertIn(value, html)
            self.assertEqual(html.count('<th scope="row">'), 7)

    def test_proxy_503(self):
        self.verify(self.refused('http', 503), dict(connect=True, status=503, version='HTTP/1.1'),
                    'transport', 'proxy', 'handshake', ['HTTP/1.1 503'])

    def test_service_503_after_connect_200(self):
        self.verify(self.service(), dict(connect=True, status=200, version='HTTP/1.1'),
                    'service', 'site_via_tls', 'response', ['HTTP/1.1 200', 'HTTP 503', 'GET'])

    def test_socks5_rep_5(self):
        self.verify(self.refused('socks5', 5), dict(hello=[5, 1, 0], selection=[5, 0], command=[5, 1], reply=[5, 5]),
                    'transport', 'no_response', 'handshake',
                    ['VER NMETHODS METHODS = 0x05 0x01 0x00', 'VER METHOD = 0x05 0x00',
                     'VER CMD = 0x05 0x01', 'VER REP = 0x05 0x05'])

    def test_invalid_socks_reply_cannot_establish_tls_or_a_service_failure(self):
        row = self.refused('socks5', 255)
        lesson = attempt_report._lesson(row, {}, 1)
        item, = lesson['attempts']
        self.assertNotIn('reply', item['wire'])
        self.assertIsNone(item['handshake']['reply_byte'])
        self.assertIn('REP', item['handshake']['unrecorded_fields'])
        self.assertEqual([stage['status'] for stage in item['stages']], ['passed'] * 2 + ['unknown'] * 5)
        self.assertEqual((item['sent'], item['layer']), ('sendUnknown', 'undetermined'))
        self.assertIn('no_per_stage_timings', lesson['warnings'])
        self.assertNotIn('no_timings_recorded', lesson['warnings'])

    def test_incomplete_connect_timeout_with_and_without_a_total(self):
        row = self.refused('http', 503)
        row['samples'] = [dict(target=0, attempt=1, ok=False, error='ReadTimeout', error_code='TIMEOUT',
                               error_stage='target', wire=dict(connect=True), ms=100)]
        for total, warning in [(100, 'no_per_stage_timings'), (None, 'no_timings_recorded')]:
            row['samples'][0]['ms'] = total
            lesson = attempt_report._lesson(row, {}, 1)
            item, = lesson['attempts']
            self.assertEqual((item['kind'], item['total_ms']), ('timeout', total))
            self.assertIsNone(item['handshake']['proxy_status'])
            self.assertEqual(item['handshake']['step'], 'unknown')
            self.assertIn(warning, lesson['warnings'])
            self.assertTrue(all(stage['elapsed_ms'] is None for stage in item['stages']))

    def test_connect_alone_cannot_confirm_a_service_error(self):
        row = self.service()
        row['samples'][0].pop('status')
        lesson = attempt_report._lesson(row, {}, 1)
        self.assertEqual(lesson['layer'], 'undetermined')
        for lang, phrase in [('en', 'No separate service status'), ('ru', 'Отдельный статус ответа сервиса')]:
            self.assertIn(phrase, check_explanation.explain(row, lang=lang)['reason'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_results_dialog_and_local_download(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        incomplete = self.service()
        incomplete['samples'][0].pop('status')
        rows = [self.refused('socks5', 5), self.refused('http', 503), self.service(), incomplete]
        config = dict(web_support.PROFILE_CONFIG, targets=[dict(url=tls.ECHO_URL, method='GET', statuses=[200])],
                      attempts=1)
        for row in rows:
            row.update(profile_id=web_support.profile_id(config), profile_revision=1, collection_id='public-base',
                       network_id='default', access_id='default', access_revision=1)
        self.home = web_support.build_data(rows, config=config, publish=False, case=self)
        page = chrome(self, 'results')
        page.locator('#results-view-tabs [data-view="all"]').click()
        offline = page.context.new_page()
        offline.route('**/*', lambda route: route.continue_() if route.request.url.startswith('file:') else route.abort())
        for lang, dash, transport, service, unverified in (
            ('en', 'A dash means', 'Failure during connection or transfer',
             'Failure when evaluating the service response', 'The saved marks do not confirm this result'),
            ('ru', 'Прочерк означает', 'Сбой при соединении или передаче',
             'Сбой при оценке ответа сервиса', 'Сохранённые отметки не подтверждают этот результат'),
        ):
            if lang == 'ru':
                page.locator('#sidebar-lang-toggle').click()
                page.locator('#lang-menu [data-code=ru]').click()
                expect(page.locator('html')).to_have_attribute('lang', lang)
            for index, (row, fields, layer) in enumerate(zip(
                    rows, ['VER REP = 0x05 0x05', 'HTTP/1.1 503', 'HTTP/1.1 200', 'HTTP/1.1 200'],
                    [transport, transport, service, unverified], strict=True)):
                page.locator('#result-rows tr').filter(has_text=row['proxy'].split('://')[1]).locator('[data-details]').click()
                page.locator('#attempt-report-open').click()
                body = page.locator('#attempt-report-body')
                for value in (fields, dash, layer):
                    expect(body).to_contain_text(value)
                expect(body.locator('tbody tr')).to_have_count(7)
                with page.expect_download() as downloaded:
                    page.locator('#attempt-report-save').click()
                path = self.home / f'{lang}-{index}.html'
                downloaded.value.save_as(path)
                self.private(path.read_text(encoding='utf-8'))
                offline.goto(path.as_uri())
                self.assertEqual(offline.locator('html').get_attribute('lang'), lang)
                self.assertEqual(offline.locator('main section').all_text_contents(),
                                 body.locator('section').all_text_contents())
                page.locator('#attempt-report-close').click()
                page.keyboard.press('Escape')
