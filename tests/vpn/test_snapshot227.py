"""Owner profile checkpoints, real HTTPS on loopback and optional isolated clients."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.vpn.devices import bundle_check as check
from proxy_workbench.vpn import controller as vpn_controller, core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.exits import VpnError
from tests.project import test_handoff225 as fixture
from tests.vpn import test_rollover202 as core
from tests.proxies.own.test_country_export_flow134 import HOSTS


class ProfileRefresh(unittest.TestCase):
    setUp = fixture.Handoff.setUp
    start = fixture.Handoff.start
    grant = fixture.Handoff.grant
    post = fixture.Handoff.post
    claim = fixture.Handoff.claim
    record = fixture.Handoff.record
    activate = fixture.Handoff.activate
    compose = fixture.Handoff.compose
    counts = fixture.Handoff.counts
    interrupt = fixture.Handoff.interrupt
    devices = fixture.Handoff.devices
    change = core.Rollover.change
    panel = core.Rollover.panel

    def snapshot(self, key):
        return self.devices()[key]['profile_refresh']

    def test_owner_http_wait_remains_interruptible_by_revocation(self):
        key, url = self.activate()
        opts = dict(id=key, revision=0, after=0, timeout=0)
        self.assertEqual(self.post('wait-profile', **opts)['result'], 'waiting')
        for fields in (dict(timeout=True), dict(timeout=11), dict(after=False), dict(url=url)):
            self.assertEqual(self.post('wait-profile', 400, **dict(opts, **fields))['code'], 'invalid_request')
        # A recipient with a valid Origin and its own token is still not
        # authorized for this operation. Let the handler read the full body.
        recipient = self.remote.post('/invite/status', headers={'Origin': self.tls.origin},
                                     json=dict(opts, action='wait-profile', token=url.rsplit('/', 1)[1]))
        self.assertEqual((recipient.status_code, recipient.content), (404, b''))
        seen = Event()
        status = type(self.subs._refresh_reports[key])
        original = status.profile_status

        def mark(*args):
            result = original(*args)
            seen.set()
            return result

        with patch.object(status, 'profile_status', mark), ThreadPoolExecutor(1) as worker:
            opts['timeout'] = 4
            waiting = worker.submit(self.post, 'wait-profile', **opts)
            self.assertTrue(seen.wait(2))
            first = self.remote.get(url)
            self.assertEqual(first.status_code, 200)
            written = waiting.result(timeout=4)
            self.assertEqual(written['full']['number'], 1)
            self.assertNotIn(url, json.dumps(written))
            opts['after'] = 1
            self.assertEqual(self.remote.get(url, headers={'If-None-Match': first.headers['etag']}).status_code, 304)
            unchanged = self.post('wait-profile', **opts)
            self.assertEqual((unchanged['result'], unchanged['full']), ('not_modified', None))
            opts['after'] = unchanged['number']
            seen.clear()
            waiting = worker.submit(self.post, 'wait-profile', **opts)
            self.assertTrue(seen.wait(2))
            self.post('revoke', id=key, confirm=True)
            self.assertEqual(waiting.result(timeout=4)['result'], 'revoked')

    def test_owner_checkpoint_ignores_other_files_and_separates_304_and_failed_writes(self):
        key, url = self.activate(include_credentials=True, confirm_credentials=True)
        _, other = self.activate()
        wait = self.subs.wait_for_profile
        for target, headers in ((url, fixture.PAGE), (url, fixture.STARTUP), (other, {})):
            self.assertEqual(self.remote.get(target, headers=headers).status_code, 200)
        self.assertEqual(self.snapshot(key)['number'], 0)
        before = self.counts(key)
        with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError):
            start = time.monotonic()
            report = wait(key, revision=0, timeout=.05)
            self.assertLess(time.monotonic() - start, 1)
            self.assertEqual((report['result'], report['full']), ('waiting', None))
        self.assertEqual(self.counts(key), before)

        first = self.remote.get(url)
        tag = first.headers['etag']
        self.assertEqual(self.snapshot(key)['full']['number'], 1)
        self.compose(key, 0, [1, 2], 2)
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': tag}).status_code, 304)
        obs = wait(key, revision=1, after=1, timeout=2)
        self.assertEqual((obs['result'], obs['http'], obs['full']), ('not_modified', 304, None))
        with self.interrupt(), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(url)
        failed = wait(key, revision=1, after=obs['number'], timeout=2)
        self.assertEqual((failed['result'], failed['full']), ('write_failed', None))
        self.assertEqual(self.remote.get(url).status_code, 200)
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': tag}).status_code, 304)
        recent = wait(key, revision=1, after=failed['number'], timeout=2)
        self.assertEqual((recent['number'], recent['result'], recent['full']['number']), (5, 'not_modified', 4))
        self.assertIsNone(wait(key, revision=1, after=4, timeout=1)['full'])
        for marker in ('pwg_', url, tag.strip('"'), 'fixture-password', 'fixture-login', '127.0.0.1',
                       *HOSTS, 'acc_', 'grt_'):
            self.assertNotIn(marker, json.dumps([self.snapshot(key), recent, failed, obs]))
        page = self.remote.post('/invite/status', headers={'Origin': self.tls.origin},
                                json={'token': url.split('/')[-1]})
        self.assertEqual(page.status_code, 200)
        self.assertNotIn('profile_refresh', page.json())

    def test_inflight_request_is_excluded_and_stale_wait_cannot_pass(self):
        key, url = self.activate(format='base64')
        started, finish = Event(), Event()

        def pause(_):
            started.set()
            if not finish.wait(5):
                raise TimeoutError

        wait = self.subs.wait_for_profile
        with patch.object(self.subs, '_device_traffic', pause), ThreadPoolExecutor(2) as worker:
            pending = worker.submit(self.remote.get, url)
            try:
                self.assertTrue(started.wait(3))
                obs = wait(key, revision=0)
                self.assertEqual((obs['number'], obs['result'], obs['client']), (1, 'started', None))
                later = worker.submit(wait, key, revision=0, after=obs['number'], timeout=3)
            finally:
                finish.set()
            self.assertEqual(pending.result(timeout=3).status_code, 200)
            self.assertEqual(self.snapshot(key)['full']['number'], 1)
            self.compose(key, 0, [1], 1)
            with self.assertRaisesRegex(VpnError, 'plan_changed'):
                later.result(timeout=4)
        self.assertEqual(wait(key, revision=1)['result'], 'waiting')
        self.assertIsNone(wait(key, revision=1)['full'])

    def test_wait_survives_last_device_shutdown_without_retaining_session_history(self):
        key, _ = self.activate()
        entered = Event()
        report = self.subs._refresh_reports[key]
        status = type(report).profile_status

        def reading(*args):
            observation = status(*args)
            entered.set()
            return observation

        with patch.object(type(report), 'profile_status', reading), ThreadPoolExecutor(1) as worker:
            pending = worker.submit(self.subs.wait_for_profile, key, revision=0, timeout=4)
            self.assertTrue(entered.wait(2))
            self.post('revoke', id=key, confirm=True)
            self.assertEqual(pending.result(timeout=5)['result'], 'revoked')
        self.assertFalse(self.subs._refresh_reports)
        with self.assertRaisesRegex(VpnError, 'not_active'):
            self.preview.subscriptions.wait_for_profile(key, revision=0)

    def test_wait_tolerates_brief_lock_hold_and_refuses_long_hold(self):
        key, _ = self.activate()
        held, release = Event(), Event()

        def hold():
            with self.subs._lock:
                held.set()
                release.wait(2)

        def release_soon():
            time.sleep(0.05)
            release.set()

        with ThreadPoolExecutor(2) as worker:
            task = worker.submit(hold)
            self.assertTrue(held.wait(2))
            try:
                releaser = worker.submit(release_soon)
                self.assertEqual(self.subs.wait_for_profile(key, revision=0)['result'], 'waiting')
                releaser.result(timeout=2)
                task.result(timeout=2)
            finally:
                release.set()

        held.clear()
        release.clear()
        with ThreadPoolExecutor(1) as worker:
            task = worker.submit(hold)
            self.assertTrue(held.wait(2))
            try:
                with self.assertRaisesRegex(VpnError, '^busy$'):
                    self.subs.wait_for_profile(key, revision=0)
            finally:
                release.set()
                task.result(timeout=2)

    def test_gate_refusal_revoke_expiry_and_strict_scope(self):
        wait = self.subs.wait_for_profile
        local = self.post('issue', **self.options)
        pending = self.post('invite', **self.options, confirm_share=True)
        for item in (local, pending):
            key = item['grant']['id']
            self.assertNotIn('profile_refresh', self.devices()[key])
            with self.assertRaisesRegex(VpnError, 'not_active'):
                wait(key, revision=0)
        key, url = self.activate(format='sing-box')
        for name, values in [('timeout', [-1, 31, float('nan'), float('inf'), True]),
                             ('after', [-1, True, 1.0]), ('revision', [False, -1, '0'])]:
            for value in values:
                with self.assertRaisesRegex(VpnError, 'invalid_request'):
                    wait(key, **{'revision': 0, name: value})
        with self.assertRaisesRegex(VpnError, 'plan_changed'):
            wait(key, revision=0, after=1)
        self.change(key, dict(program='sing-box', minimum='1.13.0', version='1.12.0'))
        self.assertEqual(self.remote.get(url).status_code, 503)
        denied = wait(key, revision=1, timeout=1)
        self.assertEqual((denied['result'], denied['reason'], denied['http']), ('refused', 'core_old', 503))
        self.assertIsNone(denied['full'])
        with ThreadPoolExecutor(1) as worker:
            later = worker.submit(wait, key, revision=1, after=1, timeout=3)
            self.post('revoke', id=key, confirm=True)
            self.assertEqual(later.result(timeout=4)['result'], 'revoked')
        key, url = self.activate()
        self.assertEqual(self.remote.get(url).status_code, 200)
        expiry = self.devices()[key]['grant']['expires_at']
        with patch.object(self.subs._store, '_clock', return_value=expiry + 1):
            report = wait(key, revision=0)
            self.assertEqual((report['result'], report['full']), ('expired', None))

    def pin(self, key, options):
        plan = self.subs.rollover_client(key, **options)
        return self.subs.rollover_client(key, **options, confirm=plan['confirmation'])['revision']

    @unittest.skipUnless(os.environ.get(core._SING), 'requires a local pinned sing-box')
    def test_pinned_sing_box_validates_delivered_bytes_and_reports_replacement(self):
        key, url = self.activate(format='sing-box')
        executable = self.home.resolve() / 'local-core'
        shutil.copy(os.environ[core._SING], executable)
        pin = check.Pin(str(executable), os.environ[core._SING + '_SHA256'])
        version = os.environ[core._SING + '_VERSION']
        revision = self.pin(key, dict(pin=pin, version=version, minimum='1.13.0'))
        response = self.remote.get(url)
        wait = self.subs.wait_for_profile
        obs = wait(key, revision=revision, timeout=2)
        self.assertTrue(obs['pinned'])
        self.assertEqual((obs['client']['status'], obs['client']['version']), ('compatible', version))
        self.assertEqual(obs['full']['revision'], revision)
        self.assertEqual(check.check('sing-box', version, pin, response.content)['status'], 'passed')
        executable.rename(executable.with_suffix('.old'))
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': response.headers['etag']}).status_code, 503)
        blocked = wait(key, revision=revision, after=obs['number'], timeout=2)
        self.assertEqual((blocked['reason'], blocked['full']), ('core_profile', None))

    @unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(core._MIHOMO),
                         'requires a local pinned macOS Mihomo archive')
    def test_running_mihomo_reloads_only_after_reapproval_on_same_url(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
            import vpn_core_lab as lab

        key, url = self.activate()
        initial = self.remote.get(url).json()['proxies']
        startup = self.remote.get(url, headers=fixture.STARTUP).json()
        startup['proxy-providers']['Approved']['interval'] = 1
        root, = self.tls.client.get_ca_certs(binary_form=True)
        startup['tls'] = {'custom-certifactes': [ssl.DER_cert_to_PEM_cert(root)]}
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = folder / 'data'
        vpn_distribution.install(data, archive=Path(os.environ[core._MIHOMO]))
        binary, sha, version = vpn_distribution.resolve_pinned(data)
        options = dict(pin=check.Pin(str(binary), sha), version=version[1:], minimum='1.19.35')
        revision = self.pin(key, options)
        checkpoint = self.snapshot(key)['number']
        with vpn_core.reserve_ports() as ports:
            startup.update({'external-controller': f'127.0.0.1:{ports.control_port}', 'secret': ports.secret})
        sandbox = lab.PROFILE + f'(allow network-outbound (remote tcp "localhost:{self.tls.port}"))\n'
        command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(folder), '-p', sandbox,
                   binary, '-d', folder, '-f', '-']
        env = {name: str(folder) for name in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
        log = self.enterContext(tempfile.TemporaryFile(dir=folder))
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log,
                                 env=env, cwd=folder, umask=0o077)
        self.addCleanup(lab._stop, child)
        with child.stdin:
            child.stdin.write(json.dumps(startup).encode())
        controller = vpn_controller.Controller(ports, folder, lambda peer: lab.owns(child, peer),
                                               expected_version=version)
        wait = self.subs.wait_for_profile
        first = wait(key, revision=revision, after=checkpoint, timeout=8)
        self.assertTrue(first['pinned'])
        self.assertEqual(len(first['full']['members']), 2)
        cached = wait(key, revision=revision, after=first['number'], timeout=8)
        self.assertEqual((cached['result'], cached['full']), ('not_modified', None))
        ids = [row['name'][5:] for row in initial]
        self.assertCountEqual(controller.provider_ids(), ids)
        row = self.panel(key)
        position = row['members'].index(self.entries[1]['id'][-10:]) + 1
        changed = self.compose(key, revision, [position], 1)
        blocked = wait(key, revision=changed['revision'], timeout=8)
        self.assertEqual((blocked['reason'], blocked['full']), ('core_profile', None))
        self.assertCountEqual(controller.provider_ids(), ids)
        revision = self.pin(key, options)
        updated = wait(key, revision=revision, after=blocked['number'], timeout=8)
        self.assertEqual(updated['full']['members'], (self.entries[1]['id'][-10:],))
        cached = wait(key, revision=revision, after=updated['number'], timeout=8)
        self.assertEqual(cached['result'], 'not_modified')
        retained = next(row['name'][5:] for row in initial if row['server'] == HOSTS[1])
        self.assertEqual(controller.provider_ids(), (retained,))
        self.post('revoke', id=key, confirm=True)
        self.assertIsNot(self.preview.subscriptions, self.subs)
        with self.assertRaisesRegex(VpnError, 'not_active'):
            wait(key, revision=revision)
        lab._stop(child)
        log.seek(0)
        self.assertFalse(b'pwg_' in log.read())
