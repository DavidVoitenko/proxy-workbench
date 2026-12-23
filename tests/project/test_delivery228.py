"""Batch observation through the authenticated owner endpoint and loopback HTTPS."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import sqlite3
from threading import Event
import time
import unittest
from unittest.mock import patch

import httpx

from tests.vpn import test_snapshot227 as fixture
from tests.proxies.own.test_country_export_flow134 import HOSTS
from tests.project.test_handoff225 import PAGE, STARTUP
from tests.vpn.test_vpn_preview import URL


class BatchDelivery(unittest.TestCase):
    setUp = fixture.ProfileRefresh.setUp
    start = fixture.ProfileRefresh.start
    grant = fixture.ProfileRefresh.grant
    post = fixture.ProfileRefresh.post
    claim = fixture.ProfileRefresh.claim
    record = fixture.ProfileRefresh.record
    activate = fixture.ProfileRefresh.activate
    compose = fixture.ProfileRefresh.compose
    counts = fixture.ProfileRefresh.counts
    interrupt = fixture.ProfileRefresh.interrupt
    devices = fixture.ProfileRefresh.devices
    change = fixture.ProfileRefresh.change
    panel = fixture.ProfileRefresh.panel

    def checkpoints(self, *keys):
        current = self.devices()
        return [dict(id=key, revision=current[key]['profile_refresh']['revision'],
                     after=current[key]['profile_refresh']['number']) for key in keys]

    def wait(self, devices, timeout=0):
        return self.post('wait-profiles', devices=devices, timeout=timeout)

    def observing(self, worker, checkpoints):
        ready = Event()
        snapshot = self.subs._profile_batch

        def read(*args):
            rows = snapshot(*args)
            ready.set()
            return rows

        self.enterContext(patch.object(self.subs, '_profile_batch', read))
        result = worker.submit(self.wait, checkpoints, 4)
        self.assertTrue(ready.wait(2))
        return result

    def test_mixed_refreshes_separate_full_body_from_latest_attempt(self):
        first, url = self.activate(include_credentials=True, confirm_credentials=True)
        second, conditional = self.activate()
        third, partial = self.activate()
        fourth, old = self.activate(format='sing-box')
        self.change(fourth, dict(program='sing-box', minimum='1.13.0', version='1.12.0'))
        self.assertEqual(self.remote.get(url).status_code, 200)
        self.compose(first, 0, [1], 1)
        tag = self.remote.get(conditional).headers['etag']
        checkpoints = self.checkpoints(second, first, third, fourth)
        self.assertEqual(self.remote.get(conditional, headers={'If-None-Match': tag}).status_code, 304)
        refreshed = self.remote.get(url)
        self.assertEqual(refreshed.status_code, 200)
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': refreshed.headers['etag']}).status_code, 304)
        with self.interrupt(), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(partial)
        self.assertEqual(self.remote.get(old).status_code, 503)
        before = self.counts(first)
        with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError):
            reply = self.wait(checkpoints, 2)
        self.assertEqual(self.counts(first), before)
        self.assertEqual(reply['counts'], dict(total=4, pending=0, full=1,
                                               by_result=dict(not_modified=2, write_failed=1, refused=1)))
        rows = reply['devices']
        self.assertEqual([r['id'] for r in rows], [second, first, third, fourth])
        self.assertEqual([r['result'] for r in rows], ['not_modified', 'not_modified', 'write_failed', 'refused'])
        self.assertEqual((rows[1]['full']['number'], rows[1]['full']['revision']), (2, 1))
        self.assertEqual(len(rows[1]['full']['members']), 1)
        self.assertEqual((rows[3]['reason'], rows[3]['http']), ('core_old', 503))
        self.assertTrue(all(rows[i]['full'] is None for i in (0, 2, 3)))
        for secret in (url, tag.strip('"'), 'fixture-login-', 'fixture-password-', '127.0.0.1',
                       'acc_', 'pwg_', 'inv_', *HOSTS):
            self.assertNotIn(secret, json.dumps(reply))

    def test_recheck_earlier_writes_when_owner_changes_or_revokes_another_link(self):
        first, url = self.activate()
        second, other = self.activate()
        third, last = self.activate(format='base64')
        checkpoints = self.checkpoints(first, second, third)
        for target in (url, other):
            self.assertEqual(self.remote.get(target).status_code, 200)
        with ThreadPoolExecutor(1) as worker:
            pending = self.observing(worker, checkpoints)
            self.compose(first, 0, [1], 1)
            self.post('revoke', id=second, confirm=True)
            self.assertEqual(self.remote.get(other).status_code, 404)
            self.assertEqual(self.remote.get(url).status_code, 200)
            self.assertFalse(pending.done())
            self.assertEqual(self.remote.get(last).status_code, 200)
            reply = pending.result(timeout=3)
        self.assertEqual([r['result'] for r in reply['devices']], ['superseded', 'revoked', 'sent'])
        self.assertEqual([bool(r['full']) for r in reply['devices']], [False, False, True])
        self.assertEqual(reply['counts']['full'], 1)

    def test_expiry_hides_a_previous_write_and_new_device_starts_empty(self):
        first, url = self.activate(minutes=2)
        second, _ = self.activate()
        checkpoints = self.checkpoints(first, second)
        expiry = self.devices()[first]['grant']['expires_at']
        self.assertEqual(self.remote.get(url).status_code, 200)
        self.post('revoke', id=second, confirm=True)
        replacement, _ = self.activate()
        checkpoints += self.checkpoints(replacement)
        with patch.object(self.subs._store, '_clock', return_value=expiry + 1):
            reply = self.wait(checkpoints)
        self.assertEqual([r['result'] for r in reply['devices']], ['expired', 'revoked', 'waiting'])
        self.assertEqual(reply['devices'][-1]['number'], 0)
        self.assertTrue(all(r['full'] is None for r in reply['devices']))

    def test_revoke_all_closes_listener_during_batch(self):
        checkpoints = self.checkpoints(self.activate()[0], self.activate()[0])
        with ThreadPoolExecutor(1) as worker:
            pending = self.observing(worker, checkpoints)
            self.post('revoke-all', confirm=True)
            reply = pending.result(timeout=3)
        self.assertEqual(reply['counts']['by_result'], {'revoked': 2})
        self.assertIsNot(self.subs, self.preview.subscriptions)
        self.assertEqual(self.post('wait-profiles', 400, devices=checkpoints, timeout=0)['code'], 'not_active')

    def test_shared_deadline_ignores_other_files(self):
        first, url = self.activate()
        keys = [first] + [self.activate()[0] for _ in range(3)]
        checkpoints = self.checkpoints(*keys)
        for headers in (PAGE, STARTUP):
            self.assertEqual(self.remote.get(url, headers=headers).status_code, 200)
        # HTTP body receipt can precede recording the write. Wait for the
        # handoff before starting the deadline for the unrelated batch.
        files = self.devices()[first]['handoff']['files']
        self.assertEqual(set(files), {'page_profile', 'startup'})
        self.assertTrue(all(entry['full']['current'] for entry in files.values()))
        with patch.object(self.subs, 'wait_for_profile', side_effect=AssertionError):
            start = time.monotonic()
            reply = self.wait(checkpoints, 1)
            elapsed = time.monotonic() - start
        self.assertGreaterEqual(elapsed, .9)
        self.assertLess(elapsed, 2.5)
        self.assertEqual(reply['counts'], dict(total=4, full=0, pending=4, by_result=dict(waiting=4)))
        self.assertTrue(all(r['number'] == 0 for r in reply['devices']))

    def test_strict_owner_scope_and_invalid_checkpoints(self):
        first, url = self.activate()
        second, _ = self.activate()
        one, two = self.checkpoints(first, second)
        valid = dict(action='wait-profiles', devices=[one, two], timeout=0)
        self.assertEqual(self.owner.post(URL, headers={'X-Workbench-Token': ''}, json=valid).status_code, 403)
        recipient = self.remote.post('/invite/status', headers={'Origin': self.tls.origin},
                                     json=dict(valid, token=url.split('/')[-1]))
        self.assertEqual((recipient.status_code, recipient.content), (404, b''))
        local = self.post('issue', **self.options)
        invited = self.post('invite', **self.options, confirm_share=True)
        for key in ('grt_' + '0' * 24, local['grant']['id'], invited['grant']['id']):
            reply = self.post('wait-profiles', 400, devices=[one, dict(two, id=key)], timeout=0)
            self.assertEqual(reply['code'], 'not_active')
            self.assertNotIn(first, json.dumps(reply))
        for fields in (dict(timeout=False), dict(timeout=-1), dict(timeout=11), dict(timeout=1.5),
                       dict(url=url), dict(devices=[one]), dict(devices=[one, one]),
                       dict(devices=[one] * 33), dict(devices=None)):
            reply = self.owner.post(URL, json=valid | fields)
            self.assertEqual((reply.status_code, reply.json()['code']), (400, 'invalid_request'))
        for fields in (dict(after=True), dict(after=-1), dict(after=1.0), dict(revision=False),
                       dict(id=[]), dict(id=url), dict(timeout=0)):
            reply = self.post('wait-profiles', 400, devices=[one, two | fields], timeout=0)
            self.assertEqual(reply['code'], 'invalid_request')
        for fields in (dict(after=1), dict(revision=1)):
            reply = self.post('wait-profiles', 400, devices=[one, two | fields], timeout=0)
            self.assertEqual(reply['code'], 'plan_changed')

    def test_listener_store_and_shared_request_capacity_are_bounded(self):
        checkpoints = self.checkpoints(self.activate()[0], self.activate()[0])

        def busy():
            reply = self.post('wait-profiles', 409, devices=checkpoints, timeout=0)
            self.assertEqual(reply['code'], 'busy')

        with self.subs._lock:
            busy()
        with closing(sqlite3.connect(self.subs._store._path, timeout=0)) as conn:
            conn.execute('BEGIN EXCLUSIVE')
            busy()
        with self.preview._profile_waits, self.preview._profile_waits, self.preview._profile_waits:
            self.assertEqual(self.wait(checkpoints)['counts']['pending'], 2)
            with self.preview._profile_waits:
                busy()
                self.assertEqual(self.post('wait-profile', 409, **checkpoints[0], timeout=0)['code'], 'busy')
                self.post('revoke', id=checkpoints[0]['id'], confirm=True)
