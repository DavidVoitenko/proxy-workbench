"""Private service control from a Jobs row, with loopback-only browser and transport."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import ssl
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx
from httpcore._backends.auto import AutoBackend

from proxy_workbench.reports import doctor_connectivity
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.own.search import service_control as control
from tests.proxies.health import test_control179 as direct, test_digest_desktop165 as desktop
from tests.proxies.own.search import test_private_service_control180 as source
from tests.web.api.test_apiv1_service import ADMIN, get
from tests.proxies.jobs.test_history228 import _reply
from tests.desktop.updates.test_inspection_browser import chrome
from tests.support.web_support import ServerFixture


class _Private(unittest.TestCase):
    setUp = source.PrivateControl.setUp
    client = source.PrivateControl.client
    start = source.PrivateControl.start
    segment = source.PrivateControl.segment
    check = source.PrivateControl.check
    seed = source.PrivateControl.seed
    cli = source.PrivateControl.cli
    approve = source.PrivateControl.approve
    https = source.PrivateControl.https
    serve = source.PrivateControl.serve


class DesktopControl(_Private):
    def setUp(self):
        super().setUp()
        self.key = self.seed()
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.http = self.tab()
        self.digest = dict(job_id=self.key, collection_id=self.group, digest=True)
        self.preview = dict(job_id=self.key, collection_id=self.group, service=2, action='preview_private',
                            direct_service=self.url)

    def tab(self):
        base = str(self.server.client.base_url).rstrip('/')
        client = self.enterContext(httpx.Client(base_url=base, trust_env=False, headers={
            'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty',
            'Origin': base, 'X-Workbench-Request': 'gui'}))
        client.headers['X-Workbench-Session'] = client.post('/api/session').raise_for_status().json()['session']
        return client

    def request(self, body, status=200, *, client=None, path=direct.PATH, **kwargs):
        reply = (client or self.http).post(path, json=body, **kwargs)
        self.assertEqual(reply.status_code, status, reply.text)
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        for marker in ('://', 'PRIVATE', 'invalid/', '192.0.2.', direct.IP, self.group, self.key,
                       'fixture', 'comparison_sha256', 'binding', 'X-Workbench-', *self.keys):
            self.assertNotIn(marker, reply.text)
        return reply.json()

    def review(self, **kwargs):
        return self.request(self.digest, path=desktop.PATH, **kwargs).get('private_comparison')

    def confirm(self):
        data = self.request(self.preview)
        self.assertEqual(data['service'], 2)
        self.assertTrue(0 < data['expires_ms'] <= 30000)
        return dict(self.preview, action='run_private', preview_token=data['preview_token'],
                    owner=True, confirm_direct=True)

    def test_strict_primary_browser_session_and_private_result(self):
        self.assertEqual(self.review()['state'], 'available')
        self.assertIsNone(self.review(client=self.server.client))
        before = list(self.conn.iterdump())
        self.request(self.preview, 403, client=self.server.client)
        self.request(self.preview, 403, headers={'Authorization': 'Bearer TEST'})
        self.request(self.preview, 403, headers={'Sec-Fetch-Site': 'cross-site'})
        with patch.object(self.server.app, '_gui_port', 0):
            self.request(self.preview, 403)
            self.assertIsNone(self.review())
        with patch.object(self.server.server, 'server_address', ('0.0.0.0', self.server.server.server_port)):
            self.request(self.preview, 403)
        self.request(self.preview, 400, path=direct.PATH + '?other')
        self.request(dict(self.preview, service=True), 400)
        self.request(dict(self.preview, direct_service='https://other.invalid/private'), 409)
        self.request(dict(self.preview, collection_id='public-base'), 409)
        self.request(dict(self.preview, url=self.url), 400)
        run = self.confirm()
        for change in (dict(owner=1), dict(confirm_direct=False), dict(confirm_direct=1),
                       dict(confirm_comparison='f' * 64), dict(item=1), dict(preview_token=1)):
            self.request(dict(run, **change), 400)
        duplicate = json.dumps(run)[:-1] + ', "owner":true}'
        self.assertEqual(self.http.post(direct.PATH, content=duplicate,
                                        headers={'Content-Type': 'application/json'}).status_code, 400)
        self.request(run, 409, client=self.tab())
        self.assertEqual(before, list(self.conn.iterdump()))
        self.lookup.assert_not_called()
        self.get.assert_not_called()
        self.assertEqual(self.request(run), dict(saved=True, service=2))
        self.request(run, 409)
        self.request(self.preview, 409)
        self.assertIsNone(self.review(client=self.server.client))
        result = self.review()
        self.assertEqual((result['finding'], result['direct_status']), ('same_response', 500))
        result.pop('fresh_ms')
        self.assertEqual(self.cli(*self.options), result)
        public = get(self.api, '/v1/jobs/' + self.key, key=ADMIN.key_id, query='digest=true')
        self.assertEqual(public.status_code, 200)
        self.assertNotIn('private_comparison', public.json()['digest'])
        self.lookup.assert_called_once()
        self.get.assert_awaited_once()

    def test_reselection_expiry_and_exact_url_invalidate_consent(self):
        first = self.confirm()
        second = self.confirm()
        self.request(first, 409)
        self.review()
        self.request(second, 409)
        for change in (dict(direct_service=self.url + '/changed'), dict(collection_id='other'),
                       dict(service=1), dict(job_id='job-0000000000000000')):
            run = self.confirm()
            self.request(dict(run, **change), 409)
            self.request(run, 409)
        for wall, clock in ((-1, 0), (0, 31), (31, 0)):
            run = self.confirm()
            with patch.object(control, 'time', SimpleNamespace(time=lambda: time.time() + wall,
                                                              monotonic=lambda: time.monotonic() + clock)):
                self.request(run, 409)
        run = self.confirm()
        self.seed()
        self.request(run, 409)
        self.lookup.assert_not_called()
        self.get.assert_not_called()
        self.assertIsNone(self.store.checkpoint(self.key, control._NAME))

    def test_only_one_reservation_across_duplicate_click_and_cli(self):
        started, release = threading.Event(), threading.Event()

        def resolve(host, timeout):
            started.set()
            release.wait(5)
            return [direct.address()]

        self.lookup.side_effect = resolve
        run = self.confirm()
        cli_run = self.approve(self.cli(*self.options))
        with ThreadPoolExecutor(1) as pool:
            first = pool.submit(self.request, run)
            try:
                self.assertTrue(started.wait(5))
                self.request(run, 409)
                self.cli(*cli_run, error='control_exists')
                self.assertEqual(self.review()['finding'], 'unconfirmed')
                self.request(self.preview, 409)
                self.get.assert_not_called()
            finally:
                release.set()
            self.assertTrue(first.result()['saved'])
        self.assertEqual(self.review()['direct_status'], 500)
        self.lookup.assert_called_once()
        self.get.assert_awaited_once()

    def test_change_during_resolution_stops_get_and_can_only_be_read(self):
        def resolve(host, timeout):
            self.conn.execute("UPDATE profiles SET archived_at=? WHERE id='fixture'", (time.time(),))
            self.conn.commit()
            return [direct.address()]

        self.lookup.side_effect = resolve
        self.request(self.confirm(), 503)
        self.conn.execute("UPDATE profiles SET archived_at=NULL WHERE id='fixture'")
        self.conn.commit()
        self.assertEqual(self.review()['finding'], 'unconfirmed')
        self.request(self.preview, 409)
        self.get.assert_not_called()
        self.lookup.assert_called_once()

    def test_a_check_made_below_a_linked_folder_is_the_same_check(self):
        link = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'home'
        try:
            link.symlink_to(self.home.parent, target_is_directory=True)
        except OSError:
            self.skipTest('This account may not create links.')
        self.options[1] = link / self.home.name
        saved = self.cli(*self.approve(self.cli(*self.options)))
        seen = self.review()
        self.assertEqual((seen['finding'], seen['direct_status']), (saved['finding'], saved['direct_status']))
        self.assertEqual(saved['finding'], 'same_response')

    def test_owner_lost_after_dns_and_older_receipt_without_dispatch_permission(self):
        run = self.confirm()

        def change_port(host, timeout):
            self.server.app._gui_port = 0
            return [direct.address()]

        with patch.object(self.server.app, '_gui_port', self.server.server.server_port):
            self.lookup.side_effect = change_port
            self.assertEqual(self.request(run, 409)['code'], 'control_preview')
            self.assertIsNone(self.review())
        self.assertEqual(self.review()['finding'], 'unconfirmed')
        self.get.assert_not_called()
        self.lookup.side_effect = None
        key = self.seed()
        saved = self.cli(*self.approve(self.cli(*self.options)))
        self.digest['job_id'] = self.preview['job_id'] = key
        with patch.object(time, 'time', return_value=time.time() + 61):
            old = self.review()
            self.assertEqual((old['finding'], old['fresh'], old['fresh_ms']), (saved['finding'], False, 0))
            self.request(self.preview, 409)
        self.get.assert_awaited_once()

    def test_ambiguous_path_evidence_never_offers_a_form(self):
        for answer, state in ((lambda i, s: 500, 'succeeded'),
                              (lambda i, s: _reply('tls') if s == 2 else 200, 'succeeded'),
                              (lambda i, s: 429 if s == 2 else 200, 'partial')):
            key = self.start(protect=False)
            self.segment(answer, state)
            self.digest['job_id'] = self.preview['job_id'] = key
            self.assertIsNone(self.review())
            self.request(self.preview, 409)
        self.lookup.assert_not_called()
        self.get.assert_not_called()

    def test_timeout_and_certificate_remain_separate_from_status_and_legacy_unknown(self):
        for error, direct_result in [(httpx.ReadTimeout('PRIVATE'), 'timeout'),
                                     (httpx.ConnectError('PRIVATE'), 'no_response'),
                                     (ssl.SSLCertVerificationError('PRIVATE'), 'certificate_verification')]:
            key = self.seed(lambda i, s: httpx.ConnectTimeout('PRIVATE') if (i, s) == (1, 2) else 200)
            self.digest.update(job_id=key, recurrence=True)
            self.preview.update(job_id=key)
            self.get.side_effect = error
            self.request(self.confirm())
            saved = self.review()
            self.assertEqual((saved['path_result'], saved['failed_paths']), ('timeout', 1))
            self.assertEqual((saved['direct_result'], saved['direct_status']), (direct_result, None))
            self.assertEqual(self.cli(*self.options)['direct_result'], direct_result)
        self.conn.execute("UPDATE checkpoint SET state_json=json_set(state_json,'$.direct_result','timeout') "
                          "WHERE name=? AND job_id=?", (control._NAME, key))
        self.conn.commit()
        self.assertEqual(self.review(), {'state': 'unavailable'})
        self.request(self.preview, 409)
        self.assertEqual(self.get.await_count, 3)


@desktop.browser
class Browser(_Private):
    def test_direct_certificate_error_after_http_500_rereads_same_queue(self):
        from playwright.sync_api import expect

        key = self.seed()
        self.get.side_effect = ssl.SSLCertVerificationError('PRIVATE')
        page = chrome(self, 'pools')
        page.evaluate("setLang('ru')")
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        direct_check = panel.locator('[data-private-comparison]')
        expect(direct_check).to_contain_text('HTTP 500')
        direct_check.get_by_role('textbox').fill(self.url)
        direct_check.get_by_role('button', name='Посмотреть условия прямой проверки').click()
        expect(direct_check).to_contain_text('прямой IP')
        for box in direct_check.get_by_role('checkbox').all():
            box.check()
        direct_check.get_by_role('button', name='Проверить напрямую один раз').click()
        expect(direct_check).to_have_attribute('data-private-comparison', 'recorded')
        expect(direct_check).to_contain_text('Сохранённая прямая проверка · Проверка сертификата не удалась')
        expect(direct_check).to_contain_text('HTTP 500')
        expect(direct_check.get_by_role('textbox')).to_have_count(0)
        for marker in ('workspace.', 'PRIVATE', 'undefined', '{', self.url):
            self.assertNotIn(marker, panel.inner_text())
        self.lookup.assert_called_once()
        self.get.assert_awaited_once()

    def test_confirm_exact_service_read_saved_result_after_response_loss(self):
        from playwright.sync_api import expect

        key = self.seed(lambda i, s: _reply('cert') if (i, s) == (2, 2) else 200)
        server, trust, replies, names = self.https('owner2.invalid')
        original = AutoBackend.connect_tcp

        async def route(backend, host, port, **kwargs):
            self.assertEqual((host, port), (direct.IP, 443))
            return await original(backend, '127.0.0.1', server.server_port, **kwargs)

        self.enterContext(patch.object(AutoBackend, 'connect_tcp', route))
        self.enterContext(patch.object(doctor_connectivity, '_context', return_value=trust))
        page = chrome(self, 'pools')
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        comparison = panel.locator('[data-private-comparison]')
        expect(comparison).to_contain_text('Certificate verification failed')
        field = comparison.get_by_role('textbox')
        preview = comparison.get_by_role('button', name='Preview a direct check')
        run = comparison.get_by_role('button', name='Check directly once')
        expect(preview).to_be_disabled()
        field.fill(self.url + '/other')
        preview.click()
        expect(comparison).to_contain_text('does not match')
        field.fill(self.url)
        preview.click()
        expect(comparison).to_contain_text('direct IP')
        expect(comparison).to_contain_text('one direct HTTPS GET')
        expect(run).to_be_disabled()
        comparison.get_by_role('checkbox').first.check()
        expect(run).to_be_disabled()
        comparison.get_by_role('checkbox').last.check()
        expect(run).to_be_enabled()
        field.fill(self.url + '/changed')
        expect(run).to_have_count(0)
        field.fill(self.url)
        preview.click()
        expect(run).to_be_disabled()
        self.lookup.assert_not_called()
        comparison.get_by_role('checkbox').first.check()
        comparison.get_by_role('checkbox').last.check()
        self.assertEqual(names, [])

        respond = gui.Handler.respond

        def lose_reply(handler, code, payload, *args, **kwargs):
            if handler.path == direct.PATH and code == 200 and payload == {'saved': True, 'service': 2}:
                handler.close_connection = True
                return
            return respond(handler, code, payload, *args, **kwargs)

        with patch.object(gui.Handler, 'respond', lose_reply):
            run.click()
            expect(comparison).to_contain_text('Refresh')
        expect(run).to_have_count(0)
        panel.get_by_role('button', name='Refresh').click()
        expect(comparison).to_contain_text('Saved direct check · HTTP 500')
        expect(preview).to_have_count(0)
        page.keyboard.press('Escape')
        page.locator(f'[data-job-digest="{key}"]').click()
        expect(comparison).to_have_attribute('data-private-comparison', 'recorded')
        for marker in ('owner2.', 'workspace.', 'job-', self.group, '192.0.2.', 'PRIVATE'):
            self.assertNotIn(marker, panel.inner_text())
        self.lookup.assert_called_once()
        self.assertEqual(replies, [('owner2.invalid', '/check')])
        self.assertEqual(names, ['owner2.invalid'])

    def test_timeout_preview_expiry_and_reselect(self):
        from playwright.sync_api import expect

        passed = self.seed(lambda i, s: 200)
        key = self.seed(lambda i, s: httpx.ConnectTimeout('PRIVATE') if (i, s) == (2, 2) else 200)
        page = chrome(self, 'pools')
        page.clock.install()
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        section = panel.locator('[data-private-comparison]')
        expect(section).to_contain_text('Timeout')
        field = section.get_by_role('textbox')
        field.fill(self.url)
        preview = section.get_by_role('button', name='Preview a direct check')
        preview.click()
        expect(section.get_by_role('checkbox')).to_have_count(2)
        page.clock.fast_forward(31000)
        expect(section.get_by_role('checkbox')).to_have_count(0)
        page.keyboard.press('Escape')
        page.locator(f'[data-job-digest="{passed}"]').click()
        expect(panel.locator('[data-digest-service]')).to_have_count(2)
        expect(section).to_have_count(0)
        self.lookup.assert_not_called()
        self.get.assert_not_called()
