"""Packaged update checks against a memory-only GitHub release."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.branding import PROJECT_URL
from proxy_workbench.delivery import release_provenance as origin, rollout
from proxy_workbench.desktop.updates import desktop_catalog, self_update as updates, self_install as install, version_notice
from tests.delivery.test_sign_update import VERSION


ROOT = Path(__file__).resolve().parents[2]
LAUNCH = runpy.run_path(str(ROOT / 'packaging/desktop_launcher.py'))
TAG = 'v' + VERSION
START = '2026-12-26T10:42:17Z'


def metadata(share='5'):
    return dict(tag_name=TAG, draft=False, prerelease=False, html_url=f'{PROJECT_URL}/releases/tag/{TAG}',
                body=f'<!-- pwb-rollout-v1 {TAG} {share} -->\r\nNotes', published_at=START)


class Rollout(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.now = datetime.fromisoformat(START).timestamp()
        self.release = metadata()
        self.place = install.Installation('other')
        self.requests = []

        def github(request):
            self.requests.append(str(request.url))
            return httpx.Response(200, json=self.release)

        self.enterContext(patch.object(updates.release.Release, '_client',
                                       lambda owner, proxy: httpx.Client(transport=httpx.MockTransport(github))))
        self.updater = rollout._packaged(updates)

    def app(self, **args):
        app = self.updater(self.home, self.home, place=self.place, clock=lambda: self.now, **args)
        self.addCleanup(app.close)
        return app

    def test_group_survives_restart_boundary_is_exact_and_nothing_is_sent(self):
        with patch.object(rollout.secrets, 'randbelow', return_value=5) as random:
            app = self.app()
            app.look()
            self.assertEqual(app.status()['phase'], 'current')
            app = self.app()
            self.now += 48 * 3600 - 1
            app.look()
            self.assertEqual(app.available(), ('', False))
            self.now += 1
            app.look()
            self.assertEqual((app.status()['version'], app.status()['notes']), (VERSION, 'Notes'))
            random.assert_called_once_with(100)
        self.assertEqual(self.requests, [version_notice.LATEST_URL] * 3)

    def test_early_group_and_immediate_withdrawal_even_after_two_days(self):
        with patch.object(rollout.secrets, 'randbelow', return_value=4):
            app = self.app()
            app.look()
            self.assertEqual(app.status()['version'], VERSION)
        app.folder.mkdir()
        (app.folder / 'fixture').write_bytes(b'unused')
        app._save(ready=dict(file='fixture', version=VERSION, digest='a' * 64))
        self.now += 7 * 86400
        self.release = metadata('stop')
        app.look(fetch=False)
        self.assertEqual(app.available(), ('', False))
        self.assertFalse(app.wanted())
        self.assertFalse((app.folder / 'fixture').exists())
        app.look()
        self.assertEqual(app.status()['phase'], 'current')

    def test_manual_check_through_the_packaged_entry_only_applies_once(self):
        original = updates.SelfUpdate
        done = threading.Event()

        def run(args):
            self.updater = updates.SelfUpdate
            app = self.app()
            step = app._step

            def signal(name, share=0):
                step(name, share)
                if not name:
                    done.set()

            with patch.object(app, '_step', signal), patch.object(updates, 'FIRST', 1000):
                app.action(dict(action='self-check'))
                self.assertTrue(done.wait(5))
            self.assertEqual(app.status()['version'], VERSION)
            self.assertFalse((self.home / rollout.LOCAL).exists())
            with patch.object(rollout.secrets, 'randbelow', return_value=99):
                app.look()
            self.assertEqual(app.status()['phase'], 'current')
            app.close()
            app._worker.join(5)
            self.assertFalse(app._worker.is_alive())

        with patch.object(sys, 'frozen', True, create=True), patch.dict(LAUNCH['main'].__globals__, route=run):
            LAUNCH['main']([])
        self.assertIs(updates.SelfUpdate, original)

    def test_press_install_bypasses_the_delay_but_cannot_bypass_a_stop(self):
        self.place = install.Installation('appimage', self.home / 'fixture.AppImage', 'linux-x86_64.AppImage')
        for share, expected in [('5', 1), ('stop', 0)]:
            self.release = metadata(share)
            app = self.app()
            done = threading.Event()
            step = app._step

            def signal(name, share=0):
                step(name, share)
                if not name:
                    done.set()

            with patch.object(app, '_step', signal), patch.object(updates, 'FIRST', 1000), \
                    patch.object(app, '_fetch') as fetch, patch.object(rollout.secrets, 'randbelow', return_value=99):
                app.action(dict(action='self-install'))
                self.assertTrue(done.wait(5))
                app.close()
                app._worker.join(5)
                self.assertFalse(app._worker.is_alive())
                self.assertEqual(fetch.call_count, expected)

    def test_broken_connection_blocks_the_manual_check(self):
        def disconnected():
            raise updates.Problem('offline')

        app = self.app(port=disconnected)
        app.look(fetch=False)
        self.assertEqual(app.status()['code'], 'offline')
        self.assertEqual(self.requests, [])

    def test_packaged_check_never_goes_direct_during_protection_or_recovery(self):
        service = SimpleNamespace(connection=SimpleNamespace(view=lambda: dict(phase='stopped')),
                                  promise=SimpleNamespace(closed_wish=lambda: True, disconnected=True),
                                  guard=SimpleNamespace(holds=False), marks={}, restoring=False, coming=False,
                                  returning=None, dns_recovery=False)
        host = SimpleNamespace(_unblock=SimpleNamespace(service=service))
        original = updates.connection_port

        def run(args):
            app = self.app(port=lambda: updates.connection_port(host))
            app.look()
            service.promise.closed_wish = lambda: False
            service.coming = True
            app.look()
            self.assertEqual(self.requests, [])
            service.coming = False
            app.look()
            self.assertEqual(self.requests, [version_notice.LATEST_URL])

        rollout.launch(run, [])
        self.assertIs(updates.connection_port, original)

    def prepared(self, *, by_hand=False, **kwargs):
        self.place = install.Installation('appimage', self.home / 'fixture.AppImage', 'linux-x86_64.AppImage')
        app = self.app(**kwargs)
        name = self.place.file(VERSION)
        digest = hashlib.sha256(b'new').hexdigest()

        def download(*args, **kw):
            app.folder.mkdir(exist_ok=True)
            (app.folder / name).write_bytes(b'new')
            return app.folder / name

        with (patch.object(rollout.secrets, 'randbelow', return_value=0),
              patch.object(app.source, 'digests', return_value={name: digest}),
              patch.object(app.source, 'fetch', side_effect=download),
              patch.object(os, 'access', return_value=not by_hand)):
            app.look()
        self.assertEqual(app.available(), (VERSION, not by_hand))
        return app

    def test_stop_after_download_blocks_one_click_and_opening_by_hand(self):
        for by_hand in (False, True):
            with self.subTest(by_hand=by_hand):
                self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
                self.release = metadata()
                left = []
                app = self.prepared(by_hand=by_hand, leave=lambda: left.append(True))
                self.release = metadata('stop')
                with patch.object(updates, 'open_file') as opened:
                    app.action(dict(action='self-install'))
                    opened.assert_not_called()
                self.assertEqual(left, [])
                self.assertFalse(app.hold())
                self.assertEqual(app.available(), ('', False))

    def test_notice_stop_also_blocks_an_unstaged_download_at_login_and_manual_open(self):
        for by_hand in (False, True):
            with self.subTest(by_hand=by_hand):
                self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
                self.release = dict(metadata(), body='Notes')
                app = self.prepared(by_hand=by_hand)
                self.assertEqual(app.available(), (VERSION, not by_hand))
                notice = version_notice.VersionNotice(
                    self.home, transport=httpx.MockTransport(lambda request: httpx.Response(200, json=metadata('stop'))))
                self.addCleanup(notice.close)
                self.assertFalse(notice.action({'action': 'refresh'})['available'])
                self.assertEqual(app.available(), ('', False))
                other = self.app()
                with patch.object(updates.desktop, 'interface_holder', return_value=False):
                    self.assertIsNone(other.before_start(quiet=True))
                with patch.object(updates, 'open_file') as opened:
                    app.action(dict(action='self-install'))
                    opened.assert_not_called()
                self.assertFalse(app.hold())
                self.assertFalse(other.wanted())
        self.assertEqual(len(self.requests), 2)

    def test_pipx_command_and_cached_notice_follow_stop_and_republication(self):
        app = updates.SelfUpdate(self.home, self.home, place=install.Installation('pipx'))
        self.addCleanup(app.close)
        notice = version_notice.VersionNotice(
            self.home, transport=httpx.MockTransport(lambda request: httpx.Response(200, json=self.release)))
        self.addCleanup(notice.close)
        self.release = dict(metadata(), body='Notes')
        self.assertTrue(notice.action({'action': 'refresh'})['available'])
        app.look()
        self.assertIn('pipx install', app.status()['command'])
        self.release = metadata('stop')
        app.look()
        self.assertEqual(app.status()['command'], '')
        self.assertFalse(notice.status()['available'] or notice.status()['url'])
        self.assertEqual(notice.status()['error'], '')
        self.release = dict(metadata(), body='Published again')
        app.look()
        self.assertIn('pipx install', app.status()['command'])

    def test_mid_download_stop_drops_file_and_observe_without_data_is_safe(self):
        self.assertIsNone(rollout.observe(None, dict(metadata(), body='Notes'), prior=(VERSION,)))
        self.place = install.Installation('appimage', self.home / 'fixture.AppImage', 'linux-x86_64.AppImage')
        self.release = dict(metadata(), body='Notes')
        app = self.app()
        name = self.place.file(VERSION)
        digest = hashlib.sha256(b'new').hexdigest()

        def download_then_stop(*args, **kw):
            app.folder.mkdir(exist_ok=True)
            path = app.folder / name
            path.write_bytes(b'new')
            rollout.observe(self.home, metadata('stop'))
            return path

        with (patch.object(app.source, 'digests', return_value={name: digest}),
              patch.object(app.source, 'fetch', side_effect=download_then_stop)):
            app.look()
        self.assertIsNone(app._state['ready'])
        self.assertFalse((app.folder / name).exists())
        self.assertEqual(app.available(), ('', False))

    def test_only_a_valid_answer_for_the_same_version_can_lift_a_stop(self):
        notice = version_notice.VersionNotice(
            self.home, transport=httpx.MockTransport(lambda request: httpx.Response(200, json=self.release)))
        self.addCleanup(notice.close)
        self.release = metadata('stop')
        self.assertFalse(notice.action({'action': 'refresh'})['available'])
        for change in (dict(html_url='other', body='Notes'), dict(body=metadata('99')['body']),
                       dict(body=None), dict(draft=True)):
            self.release = dict(metadata(), **change)
            self.assertFalse(notice.action({'action': 'refresh'})['available'])
        self.release = dict(metadata(), tag_name='v999.0.0', html_url=f'{PROJECT_URL}/releases/tag/v999.0.0',
                            body='Other version')
        self.assertTrue(notice.action({'action': 'refresh'})['available'])
        self.assertTrue(rollout.stopped(self.home, VERSION))
        self.release = dict(metadata(), body='Notes')
        self.assertTrue(notice.action({'action': 'refresh'})['available'])
        self.assertFalse(rollout.stopped(self.home, VERSION))

    def test_notice_already_in_flight_cannot_lift_a_newer_stop(self):
        app = self.app()
        self.release = metadata('stop')

        def late(request):
            app.look(fetch=False)
            return httpx.Response(200, json=dict(metadata(), body='Previous notes'))

        notice = version_notice.VersionNotice(self.home, transport=httpx.MockTransport(late))
        self.addCleanup(notice.close)
        self.assertFalse(notice.action({'action': 'refresh'})['available'])
        self.assertTrue(rollout.stopped(self.home, VERSION))

    def test_stop_during_backup_blocks_the_exchange(self):
        self.release = dict(metadata(), body='Notes')
        app = self.prepared()
        app.close()
        self.assertTrue(app.hold())
        with patch.object(install, 'copy_data', side_effect=lambda *args: rollout.observe(self.home, metadata('stop'))), \
                patch.object(install.Exchange, 'apply') as exchange:
            self.assertEqual(app.finish(), 0)
        exchange.assert_not_called()
        self.assertEqual(app.available(), ('', False))

    def test_manual_open_rechecks_the_bytes_after_download(self):
        app = self.prepared(by_hand=True)
        (app.folder / self.place.file(VERSION)).write_bytes(b'changed')
        with patch.object(updates, 'open_file') as opened:
            app.install()
        opened.assert_not_called()
        self.assertEqual(app.status()['code'], 'wrong_checksum')

    def test_cache_cannot_point_the_installer_outside_its_directory(self):
        app = self.prepared()
        other = self.home / 'outside'
        other.write_bytes(b'new')
        app._save(ready=dict(app._state['ready'], file='../outside'))
        restarted = self.app()
        self.assertIsNone(restarted._state['ready'])
        self.assertEqual(other.read_bytes(), b'new')

    def test_staged_file_cannot_install_at_login_or_after_a_stop_on_exit(self):
        app = self.prepared()
        self.release = metadata('stop')
        other = self.app()
        with patch.object(updates.desktop, 'interface_holder', return_value=False):
            self.assertIsNone(other.before_start(quiet=True))
        self.assertEqual(self.requests, [version_notice.LATEST_URL])
        app.close()
        self.assertFalse(app.hold())
        self.assertFalse(app.wanted())

    def test_quit_during_lookup_of_another_release_does_not_approve_the_old_file(self):
        app = self.prepared()
        self.release = dict(metadata(), tag_name='v999.0.0', html_url=f'{PROJECT_URL}/releases/tag/v999.0.0',
                            body='<!-- pwb-rollout-v1 v999.0.0 5 -->')
        latest = app.source.latest

        def quit_during_lookup(proxy):
            answer = latest(proxy)
            app.close()
            return answer

        with patch.object(app.source, 'latest', side_effect=quit_during_lookup):
            app.look()
        self.assertFalse(app.wanted())

    def test_stop_survives_a_failed_cache_write_in_the_running_app(self):
        self.release = dict(metadata(), body='Notes')
        app = self.prepared()
        notice = version_notice.VersionNotice(
            self.home, transport=httpx.MockTransport(lambda request: httpx.Response(200, json=metadata('stop'))))
        self.addCleanup(notice.close)
        with patch.object(updates.desktop, '_write_json', side_effect=OSError('full')):
            self.assertFalse(notice.action({'action': 'refresh'})['available'])
            self.assertFalse(app.wanted())
        self.assertEqual(app.available(), ('', False))
        app.look()
        self.assertTrue(app.wanted())

    def test_bad_rollout_cache_does_not_authorize_login_or_block_a_fresh_check(self):
        app = self.prepared()
        (self.home / 'update-rollout.json').write_bytes(b'{')
        other = self.app()
        self.assertFalse(other.wanted())
        self.release = dict(metadata(), body='Notes')
        other.look()
        self.assertTrue(other.wanted())
        app.close()

    def test_failed_confirm_does_not_reuse_an_abandoned_install_approval(self):
        app = self.prepared(leave=lambda: False)
        app.install()
        with patch.object(app.source, '_client', side_effect=updates.Problem('offline')):
            app.close()
        self.assertFalse(app.wanted())

    def test_stop_at_start_of_notes_is_not_cancelled_by_quoted_marker(self):
        self.release = metadata('stop')
        self.release['body'] += '\n' + metadata()['body']
        app = self.app()
        app.look(fetch=False)
        self.assertEqual(app.available(), ('', False))

    def test_staged_exit_rechecks_the_same_route_and_never_falls_back_to_direct(self):
        port = [7777]
        app = self.prepared(port=lambda: port[0])
        port[0] = None
        app.close()
        self.assertFalse(app.hold())
        self.assertEqual(len(self.requests), 1)

    def test_staged_auto_install_when_still_published_and_no_extra_lookup_without_rule(self):
        app = self.prepared()
        app.close()
        self.assertEqual(self.requests, [version_notice.LATEST_URL] * 2)
        self.assertTrue(app.wanted())
        self.release = dict(metadata(), body='Notes')
        normal = self.prepared()
        normal.close()
        self.assertTrue(normal.wanted())
        self.assertEqual(len(self.requests), 3)

    def test_redirect_without_metadata_cannot_undo_a_known_stop_even_after_restart(self):
        self.release = metadata('stop')
        self.app().look()

        def limited(request):
            if str(request.url) == version_notice.LATEST_URL:
                return httpx.Response(403)
            return httpx.Response(302, headers={'location': self.release['html_url']})

        app = self.app()
        with patch.object(app.source, '_client', return_value=httpx.Client(transport=httpx.MockTransport(limited))):
            app.look(fetch=False)
        self.assertEqual(app.available(), ('', False))
        self.release = dict(metadata(), body='Notes')
        app.look()
        self.assertEqual(app.available(), (VERSION, False))

    def test_redirect_alone_cannot_authorize_install_of_a_withdrawn_release(self):
        self.release = metadata('stop')
        left = []

        def limited(request):
            if str(request.url) == version_notice.LATEST_URL:
                return httpx.Response(403)
            return httpx.Response(302, headers={'location': self.release['html_url']})

        with patch.object(updates.release.Release, '_client',
                          lambda owner, proxy: httpx.Client(transport=httpx.MockTransport(limited))):
            app = self.prepared(leave=lambda: left.append(True))
        app.install()
        self.assertEqual(left, [])
        self.assertFalse(app.wanted())

    def test_future_timestamp_does_not_postpone_updates_for_years(self):
        self.release['published_at'] = '9999-12-31T23:59:59Z'
        app = self.app()
        with patch.object(rollout.secrets, 'randbelow', return_value=99):
            app.look()
        self.assertEqual(app.available(), (VERSION, False))

    def test_appimage_entry_uses_same_policy_and_restores_the_original_on_error(self):
        linux = runpy.run_path(str(ROOT / 'packaging/linux_portable.py'))
        original = updates.SelfUpdate

        def fail(args):
            self.assertIsNot(updates.SelfUpdate, original)
            raise RuntimeError('interrupted')

        with (patch.object(sys, 'executable', str(self.home / 'usr/bin/proxy-workbench')),
              patch.object(os, 'geteuid', return_value=1000, create=True), patch.object(os, 'umask'),
              patch.dict(os.environ, APPDIR=str(self.home), APPIMAGE='', DISPLAY='', WAYLAND_DISPLAY=''),
              patch('proxy_workbench.desktop.updates.portable_profile.transfer', return_value=None),
              patch('proxy_workbench.desktop.updates.portable_profile.prepare', return_value=False),
              patch('proxy_workbench.__main__.main', fail), self.assertRaisesRegex(RuntimeError, 'interrupted')):
            linux['frozen_main']([])
        self.assertIs(updates.SelfUpdate, original)

    def test_invalid_or_absent_and_disabled_rule_restore_old_behavior(self):
        app = self.app()
        with patch.object(rollout.secrets, 'randbelow', return_value=99):
            app.look()
        self.assertEqual(app.status()['phase'], 'current')
        for change in (dict(body='Notes'), dict(body=None), dict(body=metadata()['body'] * 2),
                       dict(published_at='bad'), dict(html_url='other'), dict(body=metadata('99')['body']),
                       dict(body=metadata()['body'].replace(TAG, 'v1.0.0'))):
            self.release = dict(metadata(), **change)
            app.look()
            self.assertEqual(app.status()['version'], VERSION)
        self.assertIsNone(rollout.read('{"draft":true,"draft":false}'))
        self.assertIsNone(rollout.read('{'))
        self.assertIsNone(rollout.read(' ' * 524289))

    def test_malformed_local_group_does_not_opt_in_or_block_manual_checks(self):
        path = self.home / rollout.LOCAL
        for raw in (b'', b'\xff', b'\0\0'):
            path.write_bytes(raw)
            self.assertFalse(rollout.allowed(rollout.policy(self.release), VERSION, data=self.home, clock=lambda: self.now))
            self.assertTrue(rollout.allowed(rollout.policy(self.release), VERSION, data=self.home, manual=True))
            self.assertEqual(path.read_bytes(), raw)

    def catalog_release(self, share):
        digests = {name: '0' * 64 for name in origin.asset_names(TAG)}
        digests[origin.INDEX] = hashlib.sha256(origin.checksum_bytes(digests)).hexdigest()
        digests[origin.CATALOG] = 'a' * 64
        assets = [dict(name=name, digest='sha256:' + digest, state='uploaded', uploader={'login': 'github-actions[bot]'})
                  for name, digest in digests.items()]
        return dict(metadata(share), assets=assets)

    def test_catalog_uses_the_same_group_as_the_active_profile(self):
        other = self.home / 'default'
        other.mkdir()
        (other / rollout.LOCAL).write_bytes(bytes([0]))
        (self.home / rollout.LOCAL).write_bytes(bytes([99]))
        release = self.catalog_release('5')
        release['published_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=release))
        with patch.object(rollout.paths, 'default_data', return_value=other):
            with self.assertRaisesRegex(rollout.check.Refusal, 'catalog_unpublished'):
                desktop_catalog.publication(transport, '1.0.0', '', lambda: None, data=self.home)
            (self.home / rollout.LOCAL).write_bytes(bytes([0]))
            (other / rollout.LOCAL).write_bytes(bytes([99]))
            self.assertEqual(desktop_catalog.publication(
                transport, '1.0.0', '', lambda: None, data=self.home)[0], TAG)

    def test_signed_catalog_lookup_observes_stop_but_provenance_remains_verifiable(self):
        release = self.catalog_release('stop')
        self.assertIsNone(origin._release_digests(TAG, release)[1])
        with patch.object(origin, 'PRODUCT_VERSION', VERSION + 'rc1'):
            self.assertIsNone(origin._release_digests(TAG, release)[1])
        self.assertEqual(origin._release_digests(TAG, release, for_update=False)[1], 'a' * 64)

    def test_release_tool_opt_in(self):
        tool = runpy.run_path(str(ROOT / 'packaging/community/release_text.py'))
        for share in ('', 'stop', '5'):
            with patch.dict(os.environ, PWB_ROLLOUT=share), redirect_stdout(io.StringIO()) as output:
                tool['main']([TAG])
            policy = rollout.policy(dict(metadata(), body=output.getvalue()))
            self.assertEqual(policy[1] if policy else None, {'stop': 0, '5': 5, '': None}[share])
        with patch.dict(os.environ, PWB_ROLLOUT='5'), redirect_stdout(io.StringIO()) as output:
            tool['main']([TAG + 'b1'])
        self.assertNotIn('pwb-rollout-v1', output.getvalue())

    def test_failed_spawn_restores_the_program_without_waiting(self):
        target = self.home / 'fixture.AppImage'
        target.write_bytes(b'old')
        self.place = install.Installation('appimage', target, 'linux-x86_64.AppImage')
        starts = []
        app = self.app(start=lambda *args: starts.append(target.read_bytes()), leave=lambda: True)
        app.folder.mkdir()
        (app.folder / 'candidate').write_bytes(b'new')
        app._save(ready=dict(file='candidate', version=VERSION, digest=hashlib.sha256(b'new').hexdigest()))
        app.install()
        self.assertTrue(app.hold())
        with patch.object(install.sys, 'platform', 'linux'), patch.object(install, 'answers', return_value=True), \
                patch.object(updates, 'word', return_value=None), \
                patch.object(updates.SelfUpdate, '_came_up', side_effect=AssertionError('no child to wait for')), \
                patch.object(install, 'end'), patch.object(install, 'list_version'):
            self.assertEqual(app.finish(), 0)
        self.assertEqual(starts, [b'new', b'old'])
        self.assertEqual(target.read_bytes(), b'old')
        self.assertEqual(app.status()['code'], 'does_not_start')
