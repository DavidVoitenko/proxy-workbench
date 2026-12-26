"""Packaged update checks against a memory-only GitHub release."""
from contextlib import redirect_stdout
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.branding import PROJECT_URL
from proxy_workbench.delivery import release_provenance as origin, rollout
from proxy_workbench.desktop.updates import self_update as updates, self_install as install, version_notice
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

    def test_signed_catalog_lookup_observes_stop_but_provenance_remains_verifiable(self):
        digests = {name: '0' * 64 for name in origin.asset_names(TAG)}
        digests[origin.INDEX] = hashlib.sha256(origin.checksum_bytes(digests)).hexdigest()
        digests[origin.CATALOG] = 'a' * 64
        assets = [dict(name=name, digest='sha256:' + digest, state='uploaded', uploader={'login': 'github-actions[bot]'})
                  for name, digest in digests.items()]
        release = dict(metadata('stop'), assets=assets)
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
