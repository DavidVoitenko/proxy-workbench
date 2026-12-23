"""Encrypted Webshare checkpoints with synthetic data and a local mock transport."""
from dataclasses import replace
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal
from tests.support.offline_guard import offline_network
from tests.proxies.providers.test_provider_sync_recovery import HOST, KEY, PASSWORD, page, row


PHRASE = 'synthetic file password only'
ETAG = '"opaque-tag-1"'


def first(*rows, tag=ETAG, count=2):
    reply = page(*(rows or (row(1),)), count=count, more='https://unused.invalid/never-follow')
    if tag:
        reply.headers['ETag'] = tag
    return reply


def unchanged(tag=ETAG):
    return httpx.Response(304, headers={'ETag': tag} if tag else {})


class FileResumeTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.now = 1800000000
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        blocked = personal.engine._is_blocked_source_ip
        self.enterContext(patch.object(personal.engine, '_is_blocked_source_ip',
                                       lambda ip: str(ip) != HOST and blocked(ip)))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / file_vault.FILENAME
        self.requests, self.responses = [], []
        self.open_desk()
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.responses.append(page(row(1), row(2)))
        self.call('connect', ticket=self.call('preview', key=KEY)['ticket'], confirm=True)
        self.requests.clear()
        self.original = self.desk.handle('list', {})['items']

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport = httpx.MockTransport(self.respond)

    def restart(self):
        self.desk.close()
        self.open_desk()
        self.assertNotIn('sync_progress', self.call('status'))
        self.desk.handle('vault-unlock', dict(password=PHRASE))

    def respond(self, request):
        self.assertEqual(request.url.host, 'proxy.webshare.io')
        self.requests.append((int(request.url.params['page']), request.headers.get('if-none-match')))
        response = self.responses.pop(0)
        return response() if callable(response) else response

    def call(self, operation, **kwargs):
        result = self.desk.handle('provider-' + operation, dict(source='webshare', storage='file', **kwargs))
        for marker in (KEY, PASSWORD, PHRASE, HOST, ETAG, 'fixture-user-', 'sec_'):
            self.assertNotIn(marker, str(result))
        return result

    def expect_failure(self, *responses, code='provider_unavailable'):
        self.responses.extend(responses)
        with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
            self.call('refresh')
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)

    def test_restart_after_rate_limit_revalidates_and_does_not_download_confirmed_body(self):
        self.expect_failure(first(), httpx.Response(429, headers={'Retry-After': '9000'}), code='provider_rate')
        prior = self.call('status')['sync_progress']
        self.assertEqual(list(self.home.iterdir()), [self.path])
        raw = self.path.read_bytes()
        sealed, = self.desk._db['file'].execute('SELECT sealed FROM provider_webshare_pages').fetchone()
        for marker in (KEY, PASSWORD, PHRASE, HOST, ETAG, 'fixture-user-', 'unused.invalid', 'sec_'):
            self.assertNotIn(marker.encode(), raw + sealed)
        self.restart()
        with patch.object(self.desk._file, 'get', side_effect=AssertionError('unexpected credential read')):
            result = self.desk.handle('provider-calendar', {})['items'][0]
            progress = self.call('status')['sync_progress']
        self.assertEqual(progress, result['sync_progress'])
        self.assertEqual((progress['state'], progress['page'], progress['records']), ('paused', 2, 1))
        self.assertNotEqual(progress['progress_id'], prior['progress_id'])
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('reset-pages', progress_id=prior['progress_id'], confirm=True)
        self.now += 8999
        self.expect_failure(code='provider_rate')
        self.now += 1
        self.responses.extend([page(row(2), count=2), unchanged()])
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.assertEqual(self.requests, [(1, None), (2, None), (2, None), (1, ETAG)])
        self.restart()
        self.assertNotIn('sync_progress', self.call('status'))

    def test_read_failure_and_second_interruption_advance_without_replaying_prefix(self):
        def broken():
            raise httpx.ReadError(KEY)
        self.expect_failure(first(count=3), broken)
        self.restart()
        self.expect_failure(first(row(2), tag='"second"', count=3), httpx.Response(503))
        self.restart()
        self.assertEqual(self.call('status')['sync_progress']['page'], 3)
        self.responses.extend([page(row(3), count=3), unchanged(), unchanged('"second"')])
        self.assertEqual(self.call('refresh')['added'], 1)
        self.assertEqual(self.requests, [(1, None), (2, None), (2, None), (3, None),
                                         (3, None), (1, ETAG), (2, '"second"')])

    def test_checkpoint_already_sealed_while_next_response_is_in_flight(self):
        def stop():
            self.desk.close()
            return page(row(2), count=2)
        self.responses.extend([first(), stop])
        with self.assertRaises(personal.PersonalError):
            self.call('refresh')
        self.open_desk()
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        self.assertEqual(self.call('status')['sync_progress']['page'], 2)

    def test_uncertain_validator_falls_back_and_changed_page_cannot_remove_an_entry(self):
        self.expect_failure(first(), httpx.Response(503))
        self.restart()
        self.expect_failure(page(row(3), count=2), unchanged('"other"'), first(row(7)), code='provider_format')
        self.assertEqual(self.requests[-2:], [(1, ETAG), (1, None)])
        self.restart()
        self.assertNotIn('sync_progress', self.call('status'))
        self.expect_failure(first(tag='W/"weak"'), httpx.Response(503))
        self.responses.extend([page(row(3), count=2), first()])
        preview = self.call('refresh')
        self.assertTrue(preview['review'])
        self.assertEqual(self.requests[-1], (1, None))
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        self.assertEqual(self.call('apply', ticket=preview['ticket'], confirm=True)['removed'], 1)

    def test_discard_is_durable_and_keeps_original_deadline(self):
        self.expect_failure(first(), httpx.Response(429), code='provider_rate')
        self.restart()
        self.call('reset-pages', progress_id=self.call('status')['sync_progress']['progress_id'], confirm=True)
        self.restart()
        self.assertNotIn('sync_progress', self.call('status'))
        self.expect_failure(code='provider_rate')
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 3600)
        self.assertEqual(len(self.requests), 2)

    def test_revision_and_credential_mismatch_refuse_resume_before_request(self):
        for kind in ('credential', 'access', 'corrupt'):
            with self.subTest(kind=kind):
                self.expect_failure(first(), httpx.Response(503))
                conn = self.desk._db['file']
                if kind == 'credential':
                    ref, = conn.execute('SELECT ref FROM provider_account').fetchone()
                    vault = self.desk._file
                    vault.stage(ref, replace(vault.get(ref), revision=2))
                    vault.mark_ready(ref)
                    conn.execute('UPDATE provider_account SET automatic=0')
                elif kind == 'access':
                    conn.execute('UPDATE personal SET revision=revision+1')
                    conn.execute('UPDATE accesses SET access_revision=access_revision+1')
                    self.original = self.desk.handle('list', {})['items']
                else:
                    conn.execute('UPDATE provider_webshare_pages SET sealed=zeroblob(20)')
                self.restart()
                prior = len(self.requests)
                self.expect_failure(code='provider_conflict')
                self.assertEqual(len(self.requests), prior)
                self.assertNotIn('sync_progress', self.call('status'))

    def test_failed_seal_keeps_last_confirmed_page_and_stops_before_next_request(self):
        self.expect_failure(first(count=3), httpx.Response(503))
        self.responses.append(first(row(2), count=3))
        with patch.object(self.desk._file, 'save', side_effect=OSError(KEY)):
            with self.assertRaisesRegex(personal.PersonalError, '^vault_write$'):
                self.call('refresh')
        self.assertFalse(self.desk.handle('vault-status', {})['unlocked'])
        self.restart()
        self.assertEqual(self.call('status')['sync_progress']['page'], 2)
        self.assertEqual(self.requests, [(1, None), (2, None), (2, None)])
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)

    def test_stop_during_retry_keeps_new_provider_wait_and_rejects_stale_reset(self):
        self.expect_failure(first(), httpx.Response(503))
        old = self.call('status')['sync_progress']['progress_id']
        self.expect_failure(httpx.Response(503))
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('reset-pages', progress_id=old, confirm=True)

        def stop():
            progress = self.call('status')['sync_progress']
            self.call('reset-pages', progress_id=progress['progress_id'], confirm=True)
            return httpx.Response(429, headers={'Retry-After': '9900'})

        self.expect_failure(stop, code='provider_rate')
        self.restart()
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 9900)
        self.assertNotIn('sync_progress', self.call('status'))

    def test_duplicate_identity_across_revalidated_page_is_rejected(self):
        self.expect_failure(first(), httpx.Response(503))
        self.restart()
        self.expect_failure(page(row(1), count=2), unchanged(), code='provider_format')
        self.assertNotIn('sync_progress', self.call('status'))

    def test_confirmed_batch_retry_uses_checkpoint_and_keeps_removal_for_review(self):
        def completed():
            for _ in range(300):
                view = self.desk.handle('provider-calendar', {})
                if not view['busy']:
                    return view
                time.sleep(.01)
            self.fail('batch did not finish')

        self.call('configure', automatic=True, confirm=True)
        self.now += 3601
        self.responses.extend([first(), httpx.Response(503)])
        self.desk.handle('provider-refresh-overdue', dict(confirm=True))
        offer = completed()['retry']
        self.responses.extend([page(row(3), count=2), unchanged()])
        self.desk.handle('provider-retry-failed', dict(confirm=True, run=offer['run'], retry_id=offer['retry_id']))
        self.assertEqual(completed()['batch']['review'], 1)
        self.assertEqual(self.requests, [(1, None), (2, None), (2, None), (1, ETAG)])
        self.restart()
        self.responses.append(page(row(1), row(3)))
        self.assertTrue(self.call('refresh')['review'])
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)

    def test_disconnect_removes_checkpoint_and_untrusted_ranges_never_count(self):
        partial = first()
        partial.headers['Content-Range'] = 'items 0-0/2'
        self.expect_failure(partial, code='provider_format')
        self.assertNotIn('sync_progress', self.call('status'))
        self.expect_failure(first(), httpx.Response(503))
        self.call('disconnect', confirm=True)
        self.restart()
        self.assertFalse(self.call('status')['connected'])
        count, = self.desk._db['file'].execute('SELECT count(*) FROM provider_webshare_pages').fetchone()
        self.assertEqual(count, 0)
