"""Encrypted Oxylabs refreshes. Synthetic accounts and offline Desktop actions only."""
from dataclasses import replace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import (
    lists as provider_lists, oxylabs as provider_oxylabs, sync as provider_sync, sync_pages as provider_sync_pages,
)
from proxy_workbench.base import secrets
from tests.proxies.own import test_oxy246 as oxy, test_provider228 as recovery, test_providerfirst213 as timers
from tests.proxies.providers.test_sync240 import TAG, encode, reply


DATA = encode([oxy.row(password=oxy.KEY, user=oxy.BASIC), oxy.row(2, city='Łódź'), oxy.row(3)])
FIRST = DATA.index(b'},') + 2
TORN = DATA.index('Ł'.encode()) + 1
SECOND = DATA.index(b'},', FIRST) + 2
FULL = (None, None)
RANGE = (f'bytes={FIRST}-', TAG)


def index(**headers):
    return httpx.Response(200, json=oxy.index(3), headers=headers)


class Resume(unittest.TestCase):
    open_desk = recovery.EncryptedRefresh.open_desk
    restart = recovery.EncryptedRefresh.restart
    failure = recovery.EncryptedRefresh.failure
    tick = timers.DecodoRecovery.tick
    source = 'oxylabs'

    def setUp(self):
        recovery.EncryptedRefresh.setUp(self)
        self.replies.extend([oxy.index(), [oxy.row()]])
        preview = self.call('preview', **oxy.FORM)
        self.call('connect', ticket=preview['ticket'], confirm=True, automatic=True, interval_minutes=15)
        self.original = self.desk.listing()['items']
        self.requests.clear()

    def call(self, action, **args):
        return oxy.Adapter.call(self, action, 'file', **args)

    def respond(self, request):
        self.assertIn(str(request.url), ['https://api.oxylabs.io' + path for path in oxy.PATHS])
        self.assertEqual(request.method, 'GET')
        self.assertEqual(request.headers.get('authorization'), oxy.BASIC)
        self.assertEqual(request.headers.get('accept-encoding'), 'identity')
        self.assertFalse(set(request.headers) & {'cookie', 'referer', 'proxy-authorization', 'if-none-match'})
        wire = (request.headers.get('range'), request.headers.get('if-range'))
        if request.url.path == oxy.LISTS:
            self.assertEqual(wire, FULL)
            self.requests.append('index')
        else:
            self.requests.append(wire)
        data = self.replies.pop(0)
        if callable(data):
            return data()
        return data if isinstance(data, httpx.Response) else httpx.Response(200, json=data)

    def interrupt(self, first=None, **headers):
        self.failure('provider_unavailable', first or index(), reply(DATA, stop=TORN, **headers))

    def test_only_validated_fields_survive_repeated_breaks_and_review(self):
        self.interrupt()
        self.restart()
        store = self.desk._store('file')
        account = provider_sync._account(store.conn, self.source)
        _, pending, prefix = provider_sync_pages.begin_list(store, account, store.vault.get(account['ref']))
        self.assertTrue(pending)
        self.assertEqual(len(prefix.raw), FIRST)
        oxy.private(self, prefix.raw)
        raw = store.conn.serialize() + (self.home / 'personal.pwv').read_bytes()
        oxy.private(self, raw)
        self.assertNotIn(TAG.encode(), raw)
        self.failure('provider_unavailable', index(), reply(DATA, FIRST, TORN))
        self.failure('provider_unavailable', index(), reply(DATA, FIRST, SECOND + 4))
        self.restart()
        self.replies.extend([index(), reply(DATA, SECOND)])
        plan = self.call('refresh')
        self.assertEqual(self.requests, ['index', FULL, 'index', RANGE, 'index', RANGE,
                                         'index', (f'bytes={SECOND}-', TAG)])
        self.assertTrue(plan['review'])
        self.assertEqual(plan['added'], 2)
        self.assertEqual(self.desk.listing()['items'], self.original)
        self.assertEqual(self.call('apply', ticket=plan['ticket'], confirm=True)['count'], 3)
        self.replies.extend([index(), reply(DATA)])
        self.assertEqual(self.call('refresh')['unchanged'], 3)
        self.assertEqual(self.requests[-1], FULL)

    def test_authorization_and_index_identity_are_rechecked_before_detail(self):
        self.interrupt()
        self.failure('provider_key', [oxy.index()[0]])
        self.assertEqual(self.requests, ['index', FULL, 'index'])
        for changed in (httpx.Response(200, json=oxy.index(3, key='rotated'), headers={'ETag': '"index"'}),
                        oxy.index(2), index(ETag='"version-2"'),
                        index(ETag='W/"index"'), index(**{'Cache-Control': 'no-store'})):
            self.interrupt(index(ETag='"index"'))
            self.failure('provider_unavailable', changed, httpx.Response(502))
            self.assertEqual(self.requests[-4:], ['index', FULL] * 2)

    def test_fresh_get_when_storage_or_strong_validator_is_unavailable(self):
        self.interrupt(index(ETag='W/"weak"'))
        for headers in ({'ETag': 'W/' + TAG}, {'ETag': '"' + oxy.FORM['proxy_password'] + '"'},
                        {'ETag': '"' + oxy.BASIC.split()[1] + '"'}, {'Accept-Ranges': 'none'},
                        {'Cache-Control': 'no-store'}):
            self.interrupt(**headers)
        self.failure('provider_unavailable', index(), reply(DATA, stop=FIRST - 1))
        self.failure('provider_format', index(), reply(DATA, FIRST))
        self.assertEqual(self.requests, ['index', FULL] * (len(self.requests) // 2))

    def test_invalid_ranges_duplicates_and_budget_leave_original_unchanged(self):
        for response in (reply(DATA, FIRST, ETag='"changed"'), reply(DATA, FIRST, ETag='W/' + TAG),
                         reply(DATA, FIRST, **{'Content-Range': 'bytes 1-2/3'}),
                         reply(DATA.replace(b'11.55.77.3', b'11.55.77.1'), FIRST),
                         reply(DATA.replace(b'11.55.77.3', b'10.55.77.3'), FIRST)):
            self.interrupt()
            self.failure('provider_format', index(), response)
            self.assertEqual(self.requests[-4:], ['index', FULL, 'index', RANGE])
        self.interrupt()
        with patch.object(provider_lists, '_LIMIT', len(index().content) + len(DATA) - 1):
            self.failure('provider_limit', index(), reply(DATA, FIRST))

    def test_retry_after_survives_restart_and_timer_resumes_into_review(self):
        self.interrupt()
        self.failure('provider_rate', index(), httpx.Response(429))
        self.restart()
        self.now += 3599
        self.failure('provider_rate')
        self.now += 1
        self.failure('provider_rate', httpx.Response(503, headers={'Retry-After': '120'}))
        self.restart()
        self.now += 120
        self.tick()
        self.assertEqual(self.requests, ['index', FULL, 'index', RANGE, 'index'])
        self.now += 780
        self.replies.extend([index(), reply(DATA, FIRST)])
        self.tick()
        self.assertEqual(self.requests[-2:], ['index', RANGE])
        self.assertEqual(self.call('status')['error'], 'provider_reduced')
        self.assertEqual(self.desk.listing()['items'], self.original)

    def test_durable_revocation_on_fallback_and_local_changes(self):
        self.interrupt()
        self.failure('provider_unavailable', index(), httpx.Response(416), httpx.Response(502))
        self.assertEqual(self.requests[-3:], ['index', RANGE, FULL])
        self.restart()
        self.interrupt()
        self.assertEqual(self.requests[-2:], ['index', FULL])
        self.call('configure', interval_minutes=28, confirm=True)
        self.failure('provider_conflict')
        self.interrupt()
        with patch.object(provider_oxylabs, 'LISTS', 'https://never.invalid'):
            self.failure('provider_conflict')
        self.interrupt()
        self.desk._db['file'].execute('UPDATE personal SET revision=revision+1')
        self.original = self.desk.listing()['items']
        self.failure('provider_conflict')
        self.assertEqual(self.requests[-6:], ['index', FULL] * 3)

    def test_credential_rotation_between_requests_stops_the_detail_get(self):
        self.interrupt()

        def rotate():
            vault = self.desk._file
            ref, = self.desk._db['file'].execute('SELECT ref FROM provider_account').fetchone()
            vault.stage(ref, replace(vault.get(ref), revision=2))
            vault.mark_ready(ref)
            return index()

        self.failure('provider_conflict', rotate)
        self.assertEqual(self.requests, ['index', FULL, 'index'])

    def test_timeout_then_full_response_replaces_saved_addresses(self):
        def slow():
            yield DATA[:FIRST]
            clock.monotonic.return_value = 31
            yield DATA[FIRST:]

        with patch.object(provider_oxylabs, 'time') as clock, patch.object(provider_lists, 'time', clock):
            clock.monotonic.return_value = 0
            self.failure('provider_unavailable', index(), httpx.Response(200, headers=reply(DATA).headers, content=slow()))
        self.restart()
        self.replies.extend([index(), httpx.Response(200, json=[oxy.row(4), oxy.row(2), oxy.row(3)])])
        plan = self.call('refresh')
        self.assertEqual(self.requests, ['index', FULL, 'index', RANGE])
        self.assertEqual((plan['added'], plan['removed']), (3, 1))
        self.assertEqual(self.desk.listing()['items'], self.original)
        self.call('discard', ticket=plan['ticket'])

    def test_session_and_preview_never_reuse_bytes(self):
        call = oxy.Adapter.call
        for _ in range(2):
            self.replies.extend([index(), reply(DATA, stop=TORN)])
            with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
                call(self, 'preview', **oxy.FORM)
        self.replies.extend([oxy.index(), [oxy.row()]])
        plan = call(self, 'preview', **oxy.FORM)
        call(self, 'connect', ticket=plan['ticket'], confirm=True)
        self.replies.extend([index(), reply(DATA, stop=TORN)])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            call(self, 'refresh')
        self.replies.extend([index(), reply(DATA)])
        self.assertTrue(call(self, 'refresh')['review'])
        self.assertEqual(self.requests, ['index', FULL] * 5)

    def test_same_revision_with_different_uuid_invalidates_recovery_before_get(self):
        self.interrupt()
        ref, = self.desk._db['file'].execute('SELECT ref FROM provider_account').fetchone()
        vault = self.desk._file
        original = vault.get(ref)
        new = provider_oxylabs.credentials(**dict(oxy.FORM, list_uuid=oxy.OTHER))
        vault.stage(ref, replace(original, password=new, verifier=secrets.make_verifier(new)))
        vault.mark_ready(ref)
        self.failure('provider_conflict')
        self.assertEqual(self.requests, ['index', FULL])
