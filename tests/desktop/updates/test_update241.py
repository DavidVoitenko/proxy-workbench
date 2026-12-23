"""Desktop prepares the CLI plan with temporary signing keys and simulated HTTPS only."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import socket
import sys
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.delivery.catalog import releases as asset_catalog, panel as asset_catalog_panel
from proxy_workbench.desktop.updates import desktop as desktop_updates
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.delivery import update_preflight
from tests.delivery import test_prepare236
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_ui169 import ROUTE


ALL = dict(action='prepare-plan', desktop=True, core=True, data_set=True, with_filter=True, parallel=True)


class Fixture:
    def prepare(self):
        # The CLI fixture blocks even loopback. Retain the suite's loopback-only guard for Desktop.
        lookup, connect = socket.getaddrinfo, socket.socket.connect
        self.fx = fx = test_prepare236.Preparation()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        self.enterContext(patch.object(socket, 'getaddrinfo', lookup))
        self.enterContext(patch.object(socket.socket, 'connect', connect))
        if hasattr(self, 'server'):
            for path in (fx.assets_path, fx.software_path, fx.app.public, fx.data / desktop_updates.PUBLIC_KEY):
                (self.server.app.data / path.name).write_bytes(path.read_bytes())
        else:
            self.server = web_support.ServerFixture(fx.data)
            self.addCleanup(self.server.close)
        self.app = self.server.app
        self.host = SimpleNamespace(app=self.app, server=self.server.server, _quitting=False, quit=Mock())
        self.service = self.app.version_notice.catalog
        self.service.bind_installer(self.host)
        self.http = fx.app.http
        self.enterContext(patch.object(desktop_updates, '_verify_native', side_effect=AssertionError('native')))
        self.addCleanup(self.host.quit.assert_not_called)

    def unchanged(self):
        for name in ('vpn-core', 'signed-bundles.json', 'signed-filter.json', desktop_updates.DIRECTORY):
            self.assertFalse((self.app.data / name).exists())
        self.assertFalse(geoip.default_path(self.app.data).exists())
        self.host.quit.assert_not_called()


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class Preparation(Fixture, unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.prepare()

    def post(self, payload, code):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, 200)
        for marker in (str(self.fx.home), self.fx.desktop.public, self.fx.app.key.private_bytes_raw().hex(),
                       'install_sha256', 'set_sha256', 'install_token', 'stage_token', 'service.invalid'):
            self.assertNotIn(marker, response.text)
        result = response.json()
        self.assertEqual(result['code'], code, result)
        self.assertFalse(result.get('applied'))
        if not result['ok']:
            for key in ('ticket', 'verified', 'plan'):
                self.assertNotIn(key, result)
        return result

    def approval(self, options=ALL):
        plan = self.post(options, 'preparation_planned')
        return dict(action='prepare-download', confirm=True, ticket=plan['ticket'],
                    download_sha256=plan['download_sha256'])

    def test_owner_only_exact_single_use_confirmation(self):
        self.assertEqual(self.server.client.post(ROUTE, json=ALL, headers={'X-Workbench-Token':'bad'}).status_code, 403)
        for change in (dict(desktop=1), dict(with_filter='false'), dict(download=True), dict(mirror='gcs:bad'),
                       dict(public_key='bad'), dict(data='/'), dict(install_core='bad')):
            self.post(dict(ALL, **change), 'invalid_request')
        self.post(dict(ALL, data_set=False), 'data_set_required')
        self.post(dict(ALL, desktop=False), 'parallel_components_required')
        stale, approval = self.approval(), self.approval()
        self.post(stale, 'download_plan_mismatch')
        for change in (dict(confirm=1), dict(parallel=False), dict(ticket=None), dict(action='prepare-cache')):
            self.post(dict(approval, **change), 'invalid_request')
        self.post(dict(approval, download_sha256='0' * 64), 'download_plan_mismatch')
        self.post(approval, 'download_plan_mismatch')
        for clock in ('wall', 'mono'):
            approval = self.approval()
            pending = self.app._asset_prepare_review
            setattr(pending, clock, getattr(pending, clock) - asset_catalog_panel._TTL)
            self.post(approval, 'download_plan_mismatch')
        approval = self.approval()
        self.post(dict(action='prepare-cancel', ticket=approval['ticket']), 'cancel_requested')
        self.post(approval, 'download_plan_mismatch')
        approval = self.approval()
        self.fx.software_path.write_text(json.dumps(dict(self.fx.software, mirrors=['s3:test-backup'])))
        self.post(approval, 'download_plan_mismatch')
        self.http.assert_not_called()
        self.unchanged()

    def test_embedded_publishers_match_cli_and_cached_data_is_reverified(self):
        fx = self.fx
        self.enterContext(patch.object(asset_catalog, '_BUILTIN_PUBLISHER', bytes.fromhex(fx.app.public.read_text())))
        self.enterContext(patch.object(update_preflight, '_BUILTIN_PUBLISHER', bytes.fromhex(fx.desktop.public)))
        fx.flags.append('--parallel')
        cli_digest = fx.cli()['download_sha256']
        fx.app.public.unlink()
        (fx.data / desktop_updates.PUBLIC_KEY).unlink()
        approval = self.approval()
        self.assertEqual(approval['download_sha256'], cli_digest)
        self.http.assert_not_called()
        ready = self.post(approval, 'updates_cached')
        self.post(approval, 'download_plan_mismatch')
        self.assertEqual(self.http.call_count, 10)
        self.http.reset_mock()
        self.assertEqual(set(ready['verified']), {'desktop', 'core', 'data_set'})
        self.assertEqual(self.post(dict(ALL, action='prepare-cache'), 'updates_cached'), ready)
        self.assertEqual(self.post(self.approval(), 'updates_cached'), ready)
        approval = self.approval()
        fx.app.public.write_text(fx.desktop.public)
        self.post(approval, 'publisher_changed')
        fx.app.public.unlink()
        (fx.data / desktop_updates.PUBLIC_KEY).write_text('ab' * 32)
        self.post(ALL, 'publisher_key_mismatch')
        (fx.data / desktop_updates.PUBLIC_KEY).unlink()
        (fx.desktop.target / fx.desktop.name).write_bytes(b'broken')
        self.post(dict(ALL, action='prepare-cache'), 'artifact_mismatch')
        self.http.assert_not_called()
        self.unchanged()

    def test_unsupported_platform_and_desktop_source_change_leave_data_available(self):
        approval = self.approval()
        with patch.dict(self.service._state, remote=True):
            self.post(approval, 'desktop_mirror_unavailable')
            self.post(ALL, 'desktop_mirror_unavailable')
        with patch.object(update_preflight, 'sys', SimpleNamespace(platform='linux')):
            options = self.post(dict(action='prepare-options'), 'preparation_options')
            self.assertFalse(options['desktop'])
            self.assertTrue(options['core'])
            self.post(ALL, 'unsupported_desktop_target')
            self.fx.software_path.unlink()
            request = self.approval(dict(ALL, desktop=False, with_filter=False, parallel=False))
            self.http.assert_not_called()
            result = self.post(request, 'updates_cached')
            self.assertEqual(set(result['verified']), {'core', 'data_set'})
            self.assertEqual(len(result['verified']['data_set']['assets']), 3)
        self.unchanged()

    def test_cancel_while_both_mirrors_are_in_flight(self):
        desktop, assets, release = Event(), Event(), Event()

        def wait(host, path, deadline, **kwargs):
            (desktop if '/desktop/' in path else assets).set()
            self.assertTrue(release.wait(8))
            return self.fx.reply(host, path, deadline, **kwargs)

        self.http.side_effect = wait
        request = self.approval()
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.post, request, 'download_cancelled')
            try:
                self.assertTrue(desktop.wait(5) and assets.wait(5))
                self.post(dict(action='core-plan'), 'core_busy')
                self.post(ALL, 'prepare_busy')
                self.post(dict(action='prepare-cancel', ticket='0' * 64), 'download_plan_mismatch')
                self.post(dict(action='prepare-cancel', ticket=request['ticket']), 'cancel_requested')
            finally:
                release.set()
            pending.result()
        self.assertEqual(self.http.call_count, 2)
        self.post(request, 'download_plan_mismatch')
        self.unchanged()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(Fixture, unittest.TestCase):
    def test_review_cancel_and_verify_parallel_package(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        self.prepare()
        area = self.page.locator('#asset-review')
        status = area.get_by_role('status')
        button = lambda name: PersonalBrowser.button(area, name)
        button('Prepare updates').click()
        plan = button('Review download plan')
        cache = button('Verify selected caches offline')
        fetch = button('Download or resume and verify')
        parallel = area.get_by_label('Download the installer in parallel with signed assets')
        expect(plan).to_be_disabled()
        expect(parallel).to_be_disabled()
        for label in ('Desktop installer', 'Mihomo archive', 'Sources, checks and GeoIP', 'Include the domain filter'):
            area.get_by_label(label).check()
        plan.click()
        expect(fetch).to_be_visible()
        parallel.check()
        expect(fetch).to_have_count(0)
        cache.click()
        expect(status).to_contain_text('Offline verification failed')
        plan.click()
        for marker in (self.fx.assets['catalog_sha256'], self.fx.software['catalog_sha256'],
                       self.fx.desktop.fields['key_id'], self.fx.desktop.name, 'gcs:test-first',
                       'gcs:first-bucket', 'source_bundle', 'download_sha256'):
            expect(area).to_contain_text(marker)
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        fetch.click()
        self.http.assert_not_called()
        release = Event()

        def waiting(*args, **kwargs):
            self.assertTrue(release.wait(8))
            return self.fx.reply(*args, **kwargs)

        self.http.side_effect = waiting
        self.page.on('dialog', lambda dialog: dialog.accept())
        fetch.click()
        try:
            expect(button('Cancel download')).to_be_visible()
            with self.page.expect_response(lambda r: r.url.endswith(ROUTE)
                                           and r.request.post_data_json['action'] == 'prepare-cancel'):
                button('Cancel download').click()
        finally:
            release.set()
        expect(status).to_contain_text('Download cancelled')
        self.assertLessEqual(self.http.call_count, 2)
        self.http.reset_mock()
        self.http.side_effect = self.fx.reply
        plan.click()
        fetch.click()
        expect(status).to_contain_text('All selected files passed offline verification')
        self.assertEqual(self.http.call_count, 10)
        self.http.reset_mock()
        with self.page.expect_response(lambda r: r.url.endswith(ROUTE)
                                       and r.request.post_data_json['action'] == 'prepare-cache'):
            cache.click()
        expect(status).to_contain_text('All selected files passed offline verification')
        expect(fetch).to_have_count(0)
        self.http.assert_not_called()
        self.unchanged()
