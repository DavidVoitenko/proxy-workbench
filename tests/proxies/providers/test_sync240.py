"""Exercise byte-range list recovery via offline Desktop actions and an encrypted file."""
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists
from tests.proxies.own import (
    test_account230 as account, test_provider228 as recovery, test_providerfirst213 as timers,
)
from tests.proxies.providers import test_provider_lists as cheap
from tests.proxies.own import test_proxyseller as seller


TAG = '"synthetic-list-version"'
NEW_PASSWORD = 'new-private-login-password'


def encode(doc):
    return b'\xef\xbb\xbf' + json.dumps(doc, ensure_ascii=False).encode()


CHEAP = encode([dict(cheap.cheap(1, password=NEW_PASSWORD), label='Я'), cheap.cheap(2)])
SELLER = encode(seller.account(seller.record(1), seller.record(2)))
CUT = CHEAP.index('Я'.encode()) + 1


def reply(body, start=0, stop=None, **changes):
    headers = {'Content-Length': str(len(body) - start), 'ETag': TAG, 'Accept-Ranges': 'bytes'}
    if start:
        headers['Content-Range'] = f'bytes {start}-{len(body)-1}/{len(body)}'

    def interrupted():
        yield body[start:stop]
        raise httpx.ReadError(seller.KEY)

    response = httpx.Response(206 if start else 200, headers=headers,
                              content=interrupted() if stop else body[start:])
    response.headers.update(changes)
    return response


class ResumeList(unittest.TestCase):
    setUp = recovery.EncryptedRefresh.setUp
    open_desk = recovery.EncryptedRefresh.open_desk
    restart = recovery.EncryptedRefresh.restart
    failure = recovery.EncryptedRefresh.failure
    call = account.FileListRetry.call
    connect = account.FileListRetry.connect

    def respond(self, request):
        self.assertEqual(request.method, 'GET')
        self.assertEqual(request.headers['accept-encoding'], 'identity')
        for field in ('if-none-match', 'cookie', 'referer', 'authorization'):
            self.assertNotIn(field, request.headers)
        if self.source == 'proxyseller':
            self.assertEqual(str(request.url), provider_lists.SELLER_BASE + seller.KEY + '/proxy/list')
            self.assertNotIn('x-api-key', request.headers)
        else:
            self.assertEqual(str(request.url), provider_lists.CHEAP_LIST)
            self.assertEqual(request.headers['x-api-key'], cheap.KEY)
            self.assertEqual(request.headers['x-api-secret'], cheap.SECRET)
        self.requests.append((request.headers.get('range'), request.headers.get('if-range')))
        response = self.replies.pop(0)
        return response() if callable(response) else response

    def private(self):
        raw = self.desk._db['file'].serialize() + (self.home / 'personal.pwv').read_bytes()
        for value in (cheap.KEY, cheap.SECRET, cheap.LOGIN, cheap.PASSWORD, seller.KEY, seller.LOGIN,
                      seller.PASSWORD, NEW_PASSWORD, TAG, 'never-follow.invalid', '/personal/api/v2/'):
            self.assertNotIn(value.encode(), raw)
            self.assertNotIn(value, str(self.call('status')))

    def test_torn_utf8_then_second_interruption_then_review_before_replacement(self):
        self.connect()
        self.failure('provider_unavailable', reply(CHEAP, stop=CUT))
        self.private()
        self.restart()
        self.failure('provider_unavailable', reply(CHEAP, CUT, CUT + 13))
        self.restart()
        self.replies.append(reply(CHEAP, CUT + 13))
        plan = self.call('refresh')
        self.assertEqual(self.requests, [(None, None), (f'bytes={CUT}-', TAG), (f'bytes={CUT+13}-', TAG)])
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        self.assertEqual(plan['review_counts']['password_only'], 1)
        self.assertEqual(self.call('apply', ticket=plan['ticket'], confirm=True)['count'], 2)
        self.replies.append(reply(CHEAP))
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.assertEqual(self.requests[-1], (None, None))

    def test_seller_pauses_and_timer_keep_private_suffix_across_restart(self):
        with self.assertNoLogs('httpx', level='INFO'):
            recovery.EncryptedRefresh.connect(self, 'proxyseller', automatic=True, interval_minutes=15)
            self.failure('provider_unavailable', reply(SELLER, stop=300))
            self.private()
            self.failure('provider_rate', httpx.Response(429))
            self.restart()
            self.now += 3599
            self.failure('provider_rate')
            self.now += 1
            self.failure('provider_rate', httpx.Response(503, headers={'Retry-After': '120'}))
            self.restart()
            self.now += 120
            timers.DecodoRecovery.tick(self)
            self.assertEqual(len(self.requests), 3)
            self.now += 780
            self.replies.append(reply(SELLER, 300))
            timers.DecodoRecovery.tick(self)
            self.assertEqual(self.call('status')['count'], 2)
            self.assertEqual(self.requests, [(None, None)] + [('bytes=300-', TAG)] * 3)

    def test_bad_suffix_is_discarded_and_cannot_bypass_review(self):
        self.connect()
        for bad in ({'ETag': '"other"'}, {'ETag': 'W/' + TAG}, {'Content-Range': 'bytes 0-1/2'},
                    {'Content-Length': '12'}, {'Content-Encoding': 'gzip'}, {'Link': '<next>'},
                    {'Cache-Control': 'no-store'}, {'Vary': '*'}, {'Transfer-Encoding': 'chunked'},
                    {'Accept-Ranges': 'none'}, {'Content-Type': 'multipart/byteranges'}):
            with self.subTest(bad=bad):
                self.failure('provider_unavailable', reply(CHEAP, stop=CUT))
                self.failure('provider_format', reply(CHEAP, CUT, **bad))
                self.assertEqual(self.requests[-2:], [(None, None), (f'bytes={CUT}-', TAG)])
        self.restart()
        self.failure('provider_format', reply(CHEAP, CUT))
        self.assertEqual(self.requests[-1], (None, None))
        self.replies.append(reply(CHEAP))
        self.assertTrue(self.call('refresh')['review'])

    def test_complete_document_limits_and_duplicate_checks_span_the_boundary(self):
        recovery.EncryptedRefresh.connect(self, 'proxyseller')
        for body in (encode(seller.account(seller.record(1), seller.record(2, id='001'))),
                     encode(dict(seller.account(seller.record(1)), has_more=True)),
                     encode(seller.account(seller.record(1, login=seller.KEY), seller.record(2)))):
            self.failure('provider_unavailable', reply(body, stop=255))
            self.failure('provider_format', reply(body, 255))
        with patch.object(personal, 'MAX_ROWS', 1):
            self.failure('provider_unavailable', reply(SELLER, stop=300))
            self.failure('provider_limit', reply(SELLER, 300))
        self.failure('provider_limit', reply(SELLER, stop=300, **{'Content-Length': '4194305'}))
        self.assertEqual(self.requests[-1], (None, None))

    def test_storage_permission_and_validator_are_required(self):
        self.connect()
        for bad in ({'Accept-Ranges': 'none'}, {'ETag': 'W/' + TAG}, {'ETag': '"' + cheap.SECRET + '"'},
                    {'Cache-Control': 'no-store'}, {'Vary': '*'}, {'Transfer-Encoding': 'chunked'}):
            self.failure('provider_unavailable', reply(CHEAP, stop=CUT, **bad))
        for name in ('accept-ranges', 'etag', 'content-length'):
            response = reply(CHEAP, stop=CUT)
            del response.headers[name]
            self.failure('provider_unavailable', response)
        self.failure('provider_format', reply(CHEAP, CUT))
        self.assertEqual(self.requests, [(None, None)] * len(self.requests))

    def test_range_refusal_revokes_before_full_retry_and_never_follows_redirect(self):
        recovery.EncryptedRefresh.connect(self, 'proxyseller')
        self.failure('provider_unavailable', reply(SELLER, stop=300))
        self.failure('provider_unavailable', httpx.Response(307, headers={'Location': 'https://never.invalid/'}))
        self.failure('provider_rate', httpx.Response(416), httpx.Response(429))
        self.restart()
        self.now += 3600
        self.failure('provider_unavailable', reply(SELLER, stop=110))
        self.replies.append(httpx.Response(200, json=seller.account(seller.record(1))))
        self.assertEqual(self.call('refresh')['unchanged'], 1)
        self.assertEqual(self.requests, [(None, None), ('bytes=300-', TAG), ('bytes=300-', TAG),
                                         (None, None), (None, None), ('bytes=110-', TAG)])

    def test_config_target_and_ciphertext_changes_stop_before_request(self):
        self.connect()
        for change in ('schedule', 'entries', 'damaged', 'target'):
            self.failure('provider_unavailable', reply(CHEAP, stop=CUT))
            conn = self.desk._db['file']
            if change == 'schedule':
                self.call('configure', confirm=True, interval_minutes=15)
            elif change == 'entries':
                conn.execute('UPDATE personal SET revision=revision+1')
                self.original = self.desk.handle('list', {})['items']
            elif change == 'damaged':
                conn.execute('UPDATE provider_list_prefix SET sealed=zeroblob(99)')
            self.restart()
            before = len(self.requests)
            endpoint = 'https://never.invalid/' if change == 'target' else provider_lists.CHEAP_LIST
            with patch.object(provider_lists, 'CHEAP_LIST', endpoint):
                self.failure('provider_conflict')
            self.assertEqual(len(self.requests), before)
            self.assertIsNone(self.desk._db['file'].execute('SELECT * FROM provider_list_prefix').fetchone())

    def test_deadline_and_short_suffix_never_commit_a_partial_document(self):
        self.connect()
        response = httpx.Response(200, headers=reply(CHEAP).headers, content=iter((CHEAP[:CUT], CHEAP[CUT:])))
        with patch.object(provider_lists, 'time') as clock:
            clock.monotonic.side_effect = [0, 0, 1, 31]
            self.failure('provider_unavailable', response)
        self.restart()
        truncated = httpx.Response(206, headers=reply(CHEAP, CUT).headers, content=CHEAP[CUT:-1])
        self.failure('provider_format', truncated)
        self.failure('provider_format', reply(CHEAP, CUT))
        self.assertEqual(self.requests, [(None, None), (f'bytes={CUT}-', TAG), (None, None)])

    def test_range_refusal_does_not_repeat_a_fresh_request(self):
        self.connect()
        self.failure('provider_unavailable', reply(CHEAP, stop=CUT))
        self.failure('provider_format', httpx.Response(412), httpx.Response(412))
        self.assertEqual(self.requests, [(None, None), (f'bytes={CUT}-', TAG), (None, None)])
        self.restart()
        self.replies.append(reply(CHEAP))
        self.assertTrue(self.call('refresh')['review'])
        self.assertEqual(self.requests[-1], (None, None))

    def test_key_rotation_during_fallback_prevents_second_request(self):
        self.connect()
        self.failure('provider_unavailable', reply(CHEAP, stop=CUT))

        def rotate():
            ref, = self.desk._db['file'].execute('SELECT ref FROM provider_account').fetchone()
            vault = self.desk._file
            vault.stage(ref, replace(vault.get(ref), revision=2))
            vault.mark_ready(ref)
            return httpx.Response(412)

        self.failure('provider_conflict', rotate)
        self.assertEqual(self.requests, [(None, None), (f'bytes={CUT}-', TAG)])
