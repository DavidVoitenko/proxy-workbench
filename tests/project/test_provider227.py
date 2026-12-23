"""Encrypted Webshare refresh after a saved validator stops working. Offline only."""
from dataclasses import replace
import unittest

import httpx

from tests.proxies.own import test_provider_restart171 as fixture
from tests.proxies.own.test_provider_restart171 import ETAG, first, unchanged
from tests.proxies.providers.test_provider_sync_recovery import KEY, PASSWORD, page, row


SECOND = '"opaque-tag-2"'


def second(number=2):
    reply = page(row(number), count=2)
    reply.headers['ETag'] = SECOND
    return reply


class ResumeValidatorTests(unittest.TestCase):
    setUp = fixture.FileResumeTests.setUp
    open_desk = fixture.FileResumeTests.open_desk
    restart = fixture.FileResumeTests.restart
    call = fixture.FileResumeTests.call
    expect_failure = fixture.FileResumeTests.expect_failure

    def respond(self, request):
        self.assertEqual((request.method, request.url.path), ('GET', '/api/v2/proxy/list/'))
        self.assertNotIn('cookie', request.headers)
        return fixture.FileResumeTests.respond(self, request)

    def resume(self, *responses):
        prior = self.call('status')['sync_progress']
        self.responses.extend(responses)
        return self.call('refresh', progress_id=prior['progress_id'], confirm=True)

    def test_rejection_rereads_only_that_page_then_reviews_a_removal(self):
        self.expect_failure(first(), httpx.Response(503))
        self.restart()
        rejected = httpx.Response(412, headers={'Set-Cookie': 'plan=other; Path=/'})
        result = self.resume(second(3), rejected, first())
        self.assertEqual(self.requests, [(1, None), (2, None), (2, None), (1, ETAG), (1, None)])
        self.assertTrue(result['review'])
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        self.assertEqual(self.call('apply', ticket=result['ticket'], confirm=True)['removed'], 1)

    def test_rate_limited_fallback_never_resends_rejected_tag_after_unlock(self):
        self.expect_failure(first(), httpx.Response(503))
        self.expect_failure(second(), unchanged('"other"'), httpx.Response(429, headers={'Retry-After': '7100'}),
                            code='provider_rate')
        self.restart()
        self.now += 7099
        self.expect_failure(code='provider_rate')
        self.assertEqual(self.requests[-2:], [(1, ETAG), (1, None)])
        self.now += 1
        self.assertEqual(self.resume(first(), unchanged(SECOND))['unchanged'], 2)
        self.assertEqual(self.requests[5:], [(1, None), (2, SECOND)])
        self.assertNotIn('sync_progress', self.call('status'))

    def test_inconsistent_metadata_cannot_validate_changed_credentials(self):
        for headers in ({'Content-Length': '1'}, {'Content-Encoding': 'gzip'}, {'Cache-Control': 'no-store'}):
            with self.subTest(headers=headers):
                self.requests.clear()
                self.expect_failure(first(), httpx.Response(503))
                reply = unchanged()
                reply.headers.update(headers)
                self.expect_failure(second(), reply, first(row(1, password='changed')), code='provider_format')
                self.assertEqual(self.requests[2:], [(2, None), (1, ETAG), (1, None)])
                self.assertNotIn('sync_progress', self.call('status'))

    def test_interrupted_replacement_body_forgets_old_tag_but_keeps_proof(self):
        def broken():
            yield b'{"count":'
            raise httpx.ReadError(KEY)

        self.expect_failure(first(), httpx.Response(503))
        self.expect_failure(second(), httpx.Response(200, headers={'ETag': '"new"'}, content=broken()))
        self.restart()
        self.expect_failure(first(row(9)), code='provider_format')
        self.assertEqual(self.requests[2:], [(2, None), (1, ETAG), (1, None)])
        self.assertNotIn('sync_progress', self.call('status'))

    def test_credential_revision_changed_during_conditional_read_blocks_fallback(self):
        self.expect_failure(first(), httpx.Response(503))

        def rotate():
            ref, = self.desk._db['file'].execute('SELECT ref FROM provider_account').fetchone()
            vault = self.desk._file
            vault.stage(ref, replace(vault.get(ref), revision=2))
            vault.mark_ready(ref)
            return httpx.Response(412)

        self.expect_failure(second(), rotate, code='provider_conflict')
        self.assertEqual(self.requests[2:], [(2, None), (1, ETAG)])
        self.assertNotIn('sync_progress', self.call('status'))

    def test_never_retries_twice_or_retries_a_permission_failure(self):
        for code, replies, attempts in (
                ('provider_format', [httpx.Response(412), httpx.Response(412)], [(1, ETAG), (1, None)]),
                ('provider_format', [unchanged(None), unchanged()], [(1, ETAG), (1, None)]),
                ('provider_key', [httpx.Response(403)], [(1, ETAG)])):
            with self.subTest(code=code):
                self.requests.clear()
                self.expect_failure(first(), httpx.Response(503))
                self.expect_failure(second(), *replies, code=code)
                self.assertEqual(self.requests[3:], attempts)
                self.assertNotIn('sync_progress', self.call('status'))

    def test_never_echoes_proxy_credentials_in_a_conditional_request(self):
        for secret in (PASSWORD, 'fixture-user-1', KEY):
            self.expect_failure(first(tag='"prefix-' + secret + '"'), httpx.Response(503))
            self.restart()
            self.assertEqual(self.resume(second(), first())['unchanged'], 2)
            self.assertEqual(self.requests[-1], (1, None))
