"""Range recovery of validated Decodo records through Desktop, offline only."""
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import decodo as provider_decodo
from tests.proxies.own import test_decodo196 as fixture
from tests.proxies.own import test_provider228 as recovery
from tests.proxies.own import test_providerfirst213 as timers
from tests.proxies.own.test_providerfirst213 import TAG, catalog, users


def encode(row):
    return json.dumps(row, ensure_ascii=False).encode()


ONE = b'\xef\xbb\xbf [ ' + encode(dict(fixture.USER, id=33, username='other-кириллица')) + b','
TWO = b'\n' + encode(dict(fixture.USER, traffic=6)) + b' ,'
LAST = encode(dict(fixture.USER, id=34, username='third')) + b']'
FULL = ONE + TWO + LAST
FIRST = len(ONE)
SECOND = FIRST + len(TWO)


def response(start=0, stop=None, *, body=FULL, **changes):
    headers = {'ETag': TAG, 'Accept-Ranges': 'bytes', 'Content-Length': str(len(body) - start)}
    if start:
        headers['Content-Range'] = f'bytes {start}-{len(body) - 1}/{len(body)}'

    def broken():
        yield body[start:stop]
        raise httpx.ReadError(fixture.KEY)

    reply = httpx.Response(206 if start else 200, headers=headers, content=broken() if stop else body[start:])
    reply.headers.update(changes)
    return reply


class DecodoTransfer(unittest.TestCase):
    setUp = recovery.EncryptedRefresh.setUp
    open_desk = recovery.EncryptedRefresh.open_desk
    restart = recovery.EncryptedRefresh.restart
    call = recovery.EncryptedRefresh.call
    failure = recovery.EncryptedRefresh.failure

    def connect(self, **schedule):
        self.ranges = []
        recovery.EncryptedRefresh.connect(self, **schedule)
        self.ranges.clear()

    def respond(self, request):
        self.assertEqual(request.headers['accept-encoding'], 'identity')
        self.ranges.append((request.headers.get('range'), request.headers.get('if-range')))
        return recovery.EncryptedRefresh.respond(self, request)

    def complete(self, reply, used):
        self.replies.extend((reply, catalog()))
        self.assertEqual(self.call('refresh')['usage_gb']['used'], used)
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        self.assertFalse(self.replies)

    def test_two_interruptions_skip_validated_rows_across_restarts(self):
        self.connect()
        self.failure('provider_unavailable', response(stop=FIRST + 11))
        self.restart()
        self.failure('provider_unavailable', response(FIRST, SECOND + 20))
        raw = (self.home / 'personal.pwv').read_bytes() + self.desk._db['file'].serialize()
        for marker in (fixture.LOGIN, fixture.PASSWORD, fixture.KEY, TAG, 'other-кириллица'):
            self.assertNotIn(marker.encode(), raw)
        self.restart()
        self.complete(response(SECOND), 6)
        self.assertEqual(self.ranges, [(None, None), (f'bytes={FIRST}-', TAG), (f'bytes={SECOND}-', TAG),
                                       (None, None)])
        self.restart()
        self.complete(users(3), 3)
        self.assertEqual(self.ranges[-2:], [(None, None)] * 2)

    def test_wait_survives_restart_and_timer_uses_suffix(self):
        self.connect(automatic=True, interval_minutes=15)
        self.failure('provider_unavailable', response(stop=FIRST))
        self.failure('provider_rate', httpx.Response(429))
        self.restart()
        self.now += 3599
        self.failure('provider_rate')
        self.assertEqual(len(self.requests), 2)
        self.now += 1
        self.replies.extend((response(FIRST), catalog()))
        timers.DecodoRecovery.tick(self)
        self.assertEqual(self.call('status')['usage_gb']['used'], 6)
        self.assertEqual(self.ranges[1:3], [(f'bytes={FIRST}-', TAG)] * 2)

    def test_binding_change_clears_before_get(self):
        self.connect()
        for change in ('schedule', 'entry', 'record', 'credential'):
            with self.subTest(change=change):
                self.failure('provider_unavailable', response(stop=SECOND))
                conn = self.desk._db['file']
                if change == 'schedule':
                    self.call('configure', confirm=True, interval_minutes=15)
                elif change == 'entry':
                    conn.execute('UPDATE personal SET revision=revision+1')
                    self.original = self.desk.handle('list', {})['items']
                elif change == 'record':
                    conn.execute('UPDATE provider_decodo_gateway SET sealed=zeroblob(99)')
                else:
                    ref, = conn.execute('SELECT ref FROM provider_account').fetchone()
                    vault = self.desk._file
                    vault.stage(ref, replace(vault.get(ref), revision=2))
                    vault.mark_ready(ref)
                    conn.execute("UPDATE provider_account SET last_sync=last_sync")
                self.restart()
                before = len(self.requests)
                self.failure('provider_conflict')
                self.assertEqual(len(self.requests), before)
                self.assertFalse(self.desk._db['file'].execute('SELECT * FROM provider_decodo_gateway').fetchone())

    def test_range_refusal_replaces_whole_response_or_forgets_before_retry(self):
        self.connect()
        self.failure('provider_unavailable', response(stop=SECOND))
        self.complete(users(2), 2)
        self.assertEqual(self.ranges[-2], (f'bytes={SECOND}-', TAG))
        self.original = self.desk.handle('list', {})['items']
        self.replies.extend((response(stop=SECOND), httpx.Response(416), httpx.Response(503)))
        for _ in range(2):
            with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
                self.call('refresh')
        self.restart()
        self.complete(users(4), 4)
        self.assertEqual(self.ranges[-4:], [(f'bytes={SECOND}-', TAG), (None, None), (None, None), (None, None)])

    def test_reject_mixed_representations_and_duplicates_across_boundary(self):
        self.connect()
        for bad in ({'ETag': '"other"'}, {'Content-Length': '1'}, {'Content-Range': 'bytes 0-9/10'},
                    {'Cache-Control': 'no-store'}, {'Link': '<https://never.invalid/>'},
                    {'Content-Encoding': 'gzip'}, {'Content-Type': 'multipart/byteranges'}):
            with self.subTest(bad=bad):
                self.failure('provider_unavailable', response(stop=SECOND))
                self.failure('provider_format', response(SECOND, **bad))
                self.assertEqual(self.ranges[-2:], [(None, None), (f'bytes={SECOND}-', TAG)])
        for row in (dict(fixture.USER, id=33, username='different'),
                    dict(fixture.USER, id=75, username='other-кириллица')):
            body = ONE + TWO + encode(row) + b']'
            self.failure('provider_unavailable', response(stop=SECOND, body=body))
            self.failure('provider_format', response(SECOND, body=body))

    def test_requires_permission_and_a_complete_record(self):
        self.connect()
        for bad in ({'ETag': 'W/' + TAG}, {'ETag': '"' + fixture.LOGIN + '"'}, {'Cache-Control': 'no-store'},
                    {'Accept-Ranges': 'none'}, {'Vary': '*'}):
            self.failure('provider_unavailable', response(stop=SECOND, **bad))
        self.failure('provider_unavailable', response(stop=FIRST - 1))
        self.failure('provider_format', response(FIRST))
        self.assertEqual(self.ranges, [(None, None)] * len(self.ranges))

    def test_record_budget_and_trailing_comma_are_checked_across_ranges(self):
        self.connect()
        with patch.object(personal, 'MAX_ROWS', 2):
            self.failure('provider_unavailable', response(stop=FIRST))
            self.failure('provider_limit', response(FIRST))
        malformed = ONE + TWO + b']'
        self.failure('provider_unavailable', response(stop=SECOND, body=malformed))
        self.failure('provider_format', response(SECOND, body=malformed))
        self.complete(users(3), 3)
        self.assertEqual(self.ranges[-2:], [(None, None)] * 2)

    def test_deadline_keeps_progress_and_gateway_revalidates_complete_list(self):
        self.connect()
        reply = httpx.Response(200, headers=response().headers, content=iter((ONE, TWO, LAST)))
        with patch.object(provider_decodo, 'time') as clock:
            clock.monotonic.side_effect = [0, 0, 5, 31]
            self.failure('provider_unavailable', reply)
        self.restart()
        self.failure('provider_unavailable', response(FIRST), httpx.Response(503))
        self.assertEqual(self.ranges[-2], (f'bytes={FIRST}-', TAG))
        self.restart()
        self.replies.extend((catalog(), httpx.Response(304, headers={'ETag': TAG, 'Content-Length': str(len(FULL))})))
        self.assertEqual(self.call('refresh')['usage_gb']['used'], 6)
        self.assertEqual(self.requests[-1], (timers.USERS, TAG))

    def test_invalidated_credential_during_fallback_cannot_send_another_request(self):
        self.connect()
        self.failure('provider_unavailable', response(stop=SECOND))

        def rotate():
            ref, = self.desk._db['file'].execute('SELECT ref FROM provider_account').fetchone()
            vault = self.desk._file
            vault.stage(ref, replace(vault.get(ref), revision=2))
            vault.mark_ready(ref)
            return httpx.Response(412)

        self.failure('provider_conflict', rotate)
        self.assertEqual(self.ranges, [(None, None), (f'bytes={SECOND}-', TAG)])

    def test_concurrent_schedule_change_before_restoring_user_progress(self):
        self.connect()
        self.failure('provider_unavailable', response(stop=FIRST))
        conn = self.desk._db['file']
        ref, = conn.execute('SELECT ref FROM provider_account').fetchone()
        get = self.desk._file.get

        def change_schedule(requested):
            if requested == ref:
                conn.execute("UPDATE provider_account SET automatic=1 WHERE ref=?", (ref,))
            return get(requested)

        with patch.object(self.desk._file, 'get', side_effect=change_schedule):
            self.failure('provider_conflict')
        self.assertEqual(len(self.requests), 1)
