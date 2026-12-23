"""Cross-check saved interrupted GETs against the owner's DNS records and direct reads."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import history
from proxy_workbench.base.diagnostics import check_control
from tests.proxies.checks import test_diagnosis242 as desktop
from tests.proxies.health import test_diag241 as dns


class Partial(httpx.AsyncByteStream):
    def __init__(self, size):
        self.size = size

    async def __aiter__(self):
        yield b'x' * self.size
        raise httpx.RemoteProtocolError('PRIVATE interrupted')


class Findings(unittest.TestCase):
    setUp = desktop.DesktopEvidence.setUp
    cli = desktop.DesktopEvidence.cli
    read = desktop.DesktopEvidence.read
    body = desktop.DesktopEvidence.body
    private = desktop.DesktopEvidence.private
    server = desktop.DesktopEvidence.server
    compare = desktop.DesktopEvidence.compare
    edit = dns.Combined.edit

    def save(self, offset, sizes=(500, 501, 502), *, direct=800, state='complete', delay=5):
        at = self.start + offset
        self.now = at + 7

        paths = {f'http://192.0.2.{i}:8080': size for i, size in enumerate(sizes, 1)}

        def client(proxy, config):
            def reply(request):
                size = paths[proxy]
                if size == 'connection':
                    raise httpx.ConnectError('PRIVATE connection refused')
                if request.url.host == 'one.invalid' and size:
                    return httpx.Response(200, stream=Partial(size))
                return httpx.Response(200, content=b'x' * 900)
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, self.profile, 1, budgets={'workers': 1})
        items = jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)
        with (patch('time.time', return_value=at), patch.object(jobs.JobStore, '_now', return_value=at),
              patch.object(proxytool, 'proxy_client', client)):
            self.key = self.workbench.jobs().submit('check', scope, items).id
            result, = jobrunner.JobRunner(self.home).run_pending()
            self.assertEqual(result['state'], 'succeeded', result)
        scope, _ = history._profile(self.conn, self.key)
        control = check_control(targets=self.config['targets'], checker=lambda item, limits:
                                           diagnostics._control_http_status(200) if item.kind == 'http' else dict(ok=True))
        facts = dict(history._facts(self.config, control.to_dict()), started=at + 2)
        if direct is not None:
            facts['direct_body'] = dict(state=state, bytes=direct, limit_bytes=1024)
        history._write_control(self.conn, scope, self.config, at + delay, facts)
        self.conn.commit()
        self.args = ('--data', self.home, '--batch', '--job-id', self.key)
        self.entry = dict(job_id=self.key, network_id=self.network, checked_at=at + 2,
                          A=dns.reply('192.0.2.42'), AAAA=dns.reply('2001:db8::42'))
        self.document = dict(version=1, history=[self.entry])

    def test_repeated_across_paths_and_cli_parity(self):
        self.save(0)
        self.save(20, (503, 504, 505), direct=700)
        result = self.read(age=27)
        self.assertEqual(result['finding'], 'proxy_paths', result)
        self.assertEqual(result['stage'], 'transfer')
        self.assertEqual(result['transfer'], dict(attempts=12, min_bytes=500, max_bytes=505, limit_bytes=1024,
                                                 tolerance_bytes=5, jobs=2, control_times=2, min_direct_bytes=700,
                                                 paths=3))
        self.server()
        result.pop('summary')
        result.pop('recommendation')
        self.assertEqual(self.compare(), dict(combined_diagnosis=result))

    def test_single_path_with_longer_peers(self):
        self.save(0, (None, 500, None))
        self.save(90, (None, 505, None))
        result = self.read(age=97)
        self.assertEqual(result['finding'], 'path', result)
        self.assertEqual(result['stage'], 'transfer')
        self.assertEqual(result['transfer']['min_completed_bytes'], 900)
        self.assertEqual(result['transfer']['attempts'], 4)
        self.assertEqual(result['transfer']['jobs'], 2)
        self.assertEqual(result['transfer']['control_times'], 2)
        self.assertIn('failed_item', result)

    def test_one_connection_failure_is_separate_from_the_dns_comparison(self):
        self.save(0, (None, 'connection', None), direct=None)
        self.server()
        result = self.compare()
        self.assertEqual(result['combined_diagnosis']['finding'], 'unknown')
        self.assertIn('connection_failed_item', result)
        self.assertNotIn('network_finding', result)
        self.now = self.start + 61
        self.assertNotIn('connection_failed_item', self.compare())

    def test_disagreement_inside_a_window_retains_only_read_facts(self):
        self.save(0)
        self.save(20, (503, 504, 506))
        result = self.read(age=27)
        self.assertEqual(result['reasons'], ['different_lengths'])
        self.assertEqual(result['transfer']['max_bytes'], 506)
        self.assertEqual(result['transfer']['jobs'], 2)
        self.assertNotIn('stage', result)

    def test_one_job_or_bad_dns_withholds_advice(self):
        self.save(0)
        self.assertEqual(self.read()['reasons'], ['insufficient_control_times'])
        self.save(20)
        self.entry['A'] = dns.reply('192.0.2.44')
        result = self.read(age=27)
        self.assertEqual(result['reasons'], ['A_different'])
        self.assertEqual(result['transfer']['attempts'], 12)
        self.assertNotIn('failed_item', result)
        self.entry['A'] = dns.reply('192.0.2.42')
        self.assertIn('service_expired', self.read(age=61)['reasons'])
        self.entry['AAAA'] = dns.reply('2001:db8::42', ttl=5)
        self.assertIn('AAAA_expired', self.read(age=27)['reasons'])

    def test_headers_alone_never_confirm_a_longer_body(self):
        self.save(0, direct=None)
        self.save(90)
        result = self.read(age=97)
        self.assertEqual(result['reasons'], ['direct_progress_unconfirmed'])
        self.assertNotIn('min_direct_bytes', result['transfer'])

    def test_direct_must_exceed_largest_interruption_in_entire_sequence(self):
        self.save(0, direct=505)
        self.save(90, (503, 504, 505))
        result = self.read(age=97)
        self.assertEqual(result['reasons'], ['direct_progress_unconfirmed'])
        self.assertEqual(result['transfer']['min_direct_bytes'], 505)

    def test_interruption_on_the_direct_path_does_not_support_a_proxy_finding(self):
        self.save(0, direct=500, state='interrupted')
        self.save(20)
        result = self.read(age=27)
        self.assertIn('direct_progress_unconfirmed', result['reasons'])
        self.assertNotIn('failed_item', result)

    def test_tunnel_conflict_in_earlier_job(self):
        self.save(0)
        self.edit(self.key, lambda row: row['samples'][0].update(tls_verified=True, tls_binding='PRIVATE'))
        self.save(90)
        result = self.read(age=97)
        self.assertEqual(result['finding'], 'unknown', result)

    def test_distinct_job_ids_with_one_control_time(self):
        self.save(0, delay=25)
        self.save(20)
        result = self.read(age=27)
        self.assertEqual(result['reasons'], ['insufficient_control_times'])

    def test_no_pairwise_chaining(self):
        self.save(0, (500,) * 3)
        self.save(90, (505,) * 3)
        self.save(180, (506,) * 3)
        self.owner['valid_until'] += 180
        result = self.read(age=187)
        self.assertEqual(result['reasons'], ['different_lengths'])

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_desktop_transfer_and_ambiguity_in_both_languages(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.save(0)
        self.save(20, (503, 504, 505), direct=700)
        page = chrome(self, 'results')
        dialog = page.locator('#local-failures-dialog')
        area = dialog.locator('#local-attempt-detail')

        def choose(kind, document):
            area.locator('#local-dns-' + kind).set_input_files(dict(
                name='PRIVATE.json', mimeType='application/json', buffer=json.dumps(document).encode()))

        for language, button, signal, shortest, unknown in (
                ('en', 'Compare saved data', 'Reads repeatedly stopped', '700 bytes', 'differs from the approved'),
                ('ru', 'Сопоставить сохранённые данные', 'Обрывы повторялись', '700 байт', 'одобренных')):
            if language == 'ru':
                page.locator('#lang-toggle').click()
                page.locator('#lang-menu [data-code=ru]').click()
            page.locator('#open-local-failures').click()
            dialog.locator('select').first.select_option(self.key)
            dialog.locator('#compare-local-dns').click()
            run = area.get_by_role('button', name=button)
            self.entry['A'] = dns.reply('192.0.2.42')
            choose('history', self.document)
            choose('approved', self.owner)
            run.click()
            result = area.locator('[data-combined-diagnosis="proxy_paths"]')
            for part in (signal, shortest, '500–505'):
                expect(result).to_contain_text(part)
            for marker in ('PRIVATE', 'workspace.', '192.0.2.', 'job-', self.network):
                expect(area).not_to_contain_text(marker)
            self.entry['A'] = dns.reply('192.0.2.43')
            choose('history', self.document)
            run.click()
            gap = area.locator('[data-combined-diagnosis="unknown"]')
            expect(gap).to_contain_text(unknown)
            expect(gap).to_contain_text('500–505')
            expect(gap).not_to_contain_text(signal)
            page.keyboard.press('Escape')
