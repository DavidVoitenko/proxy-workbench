"""One authorized Desktop control via loopback, with a fully synthetic transport."""
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.health import history
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.checks import test_health_history171 as native
from tests.support import web_support
from tests.support.offline_guard import offline_network


PATH = '/api/results/direct-control'
HISTORY = '/api/results/local-failures'
IP = '8.8.8.8'


def address(ip=IP):
    return socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (ip, 443)


class DirectControl(unittest.TestCase):
    seed = native.HealthHistory.seed
    cli = native.HealthHistory.cli

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.key = self.seed(503)
        self.server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        self.http = self.server.client
        self.selection = dict(job_id=self.key, item=1)
        self.dns = self.enterContext(patch.object(history, '_lookup', return_value=[address()]))
        self.get = self.enterContext(patch.object(httpx.AsyncHTTPTransport, 'handle_async_request',
                                                 return_value=httpx.Response(503)))
        self.check = self.enterContext(patch.object(diagnostics, '_default_control_check', return_value={'ok': True}))

    def preview(self):
        response = self.http.post(PATH, json=dict(self.selection, action='preview'))
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['target'], native.URL)
        self.assertEqual(data['revision'], 1)
        self.assertTrue(0 < data['expires_ms'] <= 30000)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        return dict(self.selection, action='run', owner=True, confirm=True, preview_token=data['preview_token'])

    def test_explicit_run_pairs_selected_history_and_cli(self):
        before = list(self.conn.iterdump())
        consent = self.preview()
        self.assertEqual(before, list(self.conn.iterdump()))
        self.dns.assert_not_called()
        self.get.assert_not_called()
        result = self.http.post(PATH, json=consent)
        self.assertEqual(result.json(), {'saved': True, 'status': 503})
        self.assertEqual(self.http.post(PATH, json=consent).status_code, 409)
        self.assertEqual(self.http.post(PATH, json=dict(self.selection, action='preview')).json()['code'],
                         'control_exists')
        self.get.assert_awaited_once()
        request, = self.get.await_args.args
        self.assertEqual((request.method, request.url.host, request.url.path), ('GET', IP, '/one'))
        self.assertEqual(request.headers['host'], 'private.invalid')
        self.assertEqual(request.extensions['sni_hostname'], 'private.invalid')
        self.assertEqual([x.args[0] for x in self.dns.call_args_list], ['private.invalid', 'example.com'])
        self.check.assert_called_once()
        self.assertEqual(self.check.call_args.args[0].target, '1.1.1.1:443')
        history_view = self.http.post(HISTORY, json=dict(self.selection, recovery=True))
        self.assertEqual(history_view.json()['targets'][0]['windows'][0]['cause'], 'target')
        report = self.cli('--data', self.home, '--item', 1, '--recovery')
        self.assertEqual(report['targets'][0]['service']['windows'][0]['cause'], 'target')
        payload, = self.conn.execute('SELECT state_json FROM checkpoint WHERE name=?', (history._CONTROL,)).fetchone()
        for marker in ('PRIVATE', '.invalid', '://', IP, '192.0.2.', 'example.com', 'job-', consent['preview_token']):
            self.assertNotIn(marker, history_view.text + result.text + payload)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_browser_preview_consent_and_history(self):
        from playwright.sync_api import sync_playwright
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        base = str(self.http.base_url).rstrip('/') + '/'
        ctx = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        page = ctx.new_page()
        page.set_default_timeout(10000)
        page.goto(base)
        page.locator('[data-tab=results]').first.click()
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        dialog.locator('[data-recovery="1"]').click()
        dialog.get_by_role('button', name='Preview a direct check').click()
        dialog.get_by_text(native.URL, exact=True).wait_for()
        self.assertIn('direct IP', dialog.inner_text())
        self.dns.assert_not_called()
        run = dialog.get_by_role('button', name='Check directly once')
        self.assertTrue(run.is_disabled())
        dialog.get_by_role('checkbox').check()
        self.get.assert_not_called()
        run.click()
        dialog.get_by_text('HTTP 503 · Direct result saved.', exact=False).wait_for()
        self.assertIn('Same refusal on the direct path', dialog.inner_text())
        self.get.assert_awaited_once()

    def test_owner_only_strict_consent_single_use_and_expiry(self):
        preview = dict(self.selection, action='preview')
        self.assertEqual(self.http.post(PATH, json=preview, headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        self.assertEqual(self.http.post(PATH+'?x', json=preview).status_code, 400)
        self.assertEqual(self.http.post(PATH, json=dict(preview, url=native.URL)).status_code, 400)
        self.assertEqual(self.http.post(PATH, json=dict(preview, item=True)).status_code, 400)
        self.assertEqual(self.http.post(PATH, json=dict(preview, item=2)).status_code, 409)
        consent = self.preview()
        for change in (dict(owner=1), dict(confirm=1), dict(owner=False), dict(confirm=False),
                       dict(url='https://private.invalid/one'), dict(profile='PRIVATE'), dict(item=True),
                       dict(preview_token=''), dict(target=1)):
            self.assertEqual(self.http.post(PATH, json=dict(consent, **change)).status_code, 400)
        self.assertEqual(self.http.post(PATH, json=dict(consent, item=2)).status_code, 409)
        self.assertEqual(self.http.post(PATH, json=consent).status_code, 409)
        consent = self.preview()
        preview_state = self.server.app.direct_control
        preview_state._pending = (*preview_state._pending[:-1], 0)
        self.assertEqual(self.http.post(PATH, json=consent).json()['code'], 'control_preview')
        self.dns.assert_not_called()
        self.get.assert_not_called()

    def test_revalidate_profile_observation_and_revision(self):
        consent = self.preview()
        config = json.loads(self.conn.execute('SELECT config FROM profiles').fetchone()[0])
        config['timeout'] = 7
        self.conn.execute('UPDATE profiles SET config=?', (json.dumps(config),))
        self.conn.commit()
        self.assertEqual(self.http.post(PATH, json=consent).json()['code'], 'control_changed')
        consent = self.preview()
        self.conn.execute('UPDATE job SET profile_revision=2')
        self.conn.commit()
        self.assertEqual(self.http.post(PATH, json=consent).status_code, 409)
        self.conn.execute('UPDATE job SET profile_revision=1')
        self.conn.commit()
        consent = self.preview()
        self.conn.execute('UPDATE observations SET verdict=json_set(verdict, "$.network_id", "foreign")')
        self.conn.commit()
        self.assertEqual(self.http.post(PATH, json=consent).status_code, 409)
        self.dns.assert_not_called()

    def test_private_or_ambiguous_dns_blocks_target_and_device_probes(self):
        for rows in ([], [address('127.0.0.1')], [address('147.75.207.207')], [address(), address('192.168.1.1')],
                     [address(), address('8.8.4.4')], [(socket.AF_INET6, 1, 6, '', ('::ffff:127.0.0.1',443,0,0))]):
            self.dns.return_value = rows
            consent = self.preview()
            result = self.http.post(PATH, json=consent)
            self.assertEqual(result.json()['code'], 'control_address' if rows else 'control_dns')
            self.assertEqual(self.http.post(PATH, json=consent).status_code, 409)
        self.check.assert_not_called()
        self.get.assert_not_called()

    def test_reject_unsafe_destinations_before_dns(self):
        config = json.loads(self.conn.execute('SELECT config FROM profiles').fetchone()[0])
        row = json.loads(self.conn.execute('SELECT verdict FROM observations').fetchone()[0])
        for url in ('https://localhost/', 'https://127.1', 'https://metadata.goog/', 'https://host.internal/',
                    'https://user@unsafe.invalid/', 'http://site.invalid/', 'https://site.invalid/x?token=leak',
                    'https://site.invalid/a#leak', 'https://site.invalid:8888/', 'https://site.invalid/%2f',
                    'https://site.invalid/../x','https://site.invalid/reset/secret'):
            row['probe_targets'][0]['url'] = config['targets'][0]['url'] = url
            self.conn.execute('UPDATE profiles SET config=?', (json.dumps(config),))
            self.conn.execute('UPDATE observations SET verdict=?', (json.dumps(row),))
            self.conn.commit()
            result = self.http.post(PATH, json=dict(self.selection, action='preview'))
            self.assertEqual(result.status_code, 409, url)
            self.assertNotIn(url, result.text)
        self.dns.assert_not_called()

    def test_no_redirect_followed_and_no_extra_attempt(self):
        self.get.return_value = httpx.Response(302, headers={'Location':'https://PRIVATE.local/'})
        result = self.http.post(PATH, json=self.preview())
        self.assertEqual(result.json(), {'saved':True, 'status':302})
        self.get.assert_awaited_once()
        data = self.http.post(HISTORY, json=dict(self.selection, recovery=True)).json()
        self.assertEqual(data['targets'][0]['windows'][0]['cause'], 'unknown')

    def test_expired_observation_never_reaches_transport(self):
        consent = self.preview()
        self.conn.execute("UPDATE observations SET verdict=json_set(verdict, '$.valid_until', started_at)")
        self.conn.commit()
        self.assertEqual(self.http.post(PATH, json=consent).json()['code'], 'control_expired')
        self.dns.assert_not_called()
        self.get.assert_not_called()

    def test_no_lock_during_network_and_recheck_before_get(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        entered = threading.Event()
        resume = threading.Event()

        def wait(*args):
            entered.set()
            resume.wait(5)
            return {'ok': True}

        self.check.side_effect = wait
        consent = self.preview()
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.http.post, PATH, json=consent)
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(self.http.post(PATH, json=consent).json()['code'], 'control_busy')
                self.assertEqual(self.http.post(HISTORY, json={}).status_code, 200)
                with self.server.app.data_lock():
                    self.conn.execute("UPDATE profiles SET config=json_set(config, '$.timeout', 8)")
                    self.conn.commit()
            finally:
                resume.set()
            self.assertEqual(result.result().json()['code'], 'control_changed')
        self.get.assert_not_called()

    def test_midflight_replacement_cannot_receive_the_result(self):
        def replace_profile(request):
            with self.server.app.collection_write() as conn, conn:
                conn.execute("UPDATE profiles SET config=json_set(config, '$.timeout', 9)")
            return httpx.Response(503)

        self.get.side_effect = replace_profile
        self.assertEqual(self.http.post(PATH, json=self.preview()).json()['code'], 'control_unsaved')
        self.get.assert_awaited_once()
        self.assertIsNone(self.conn.execute('SELECT 1 FROM checkpoint WHERE name=?', (history._CONTROL,)).fetchone())
