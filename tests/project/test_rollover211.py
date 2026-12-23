"""One lost refresh on an activated subscription. Real desktop and loopback TLS routes."""
from concurrent.futures import ThreadPoolExecutor
import json
import socketserver
import unittest
from unittest.mock import patch

import httpx

from tests.vpn import test_subscription_client151 as fixture


HEADER = 'X-PWB-Refresh'
REQUEST_ID = '1234567890abcdef' * 2
START = {HEADER: 'start ' + REQUEST_ID}
RETRY = {HEADER: 'retry ' + REQUEST_ID}


class LostRefresh(unittest.TestCase):
    start = fixture.SubscriptionClient.start
    grant = fixture.SubscriptionClient.grant
    post = fixture.SubscriptionClient.post
    claim = fixture.SubscriptionClient.claim
    record = fixture.SubscriptionClient.record
    activate = fixture.SubscriptionClient.activate
    compose = fixture.SubscriptionClient.compose

    def setUp(self):
        fixture.SubscriptionClient.setUp(self)
        self.subs = self.preview.subscriptions

    def counts(self, key):
        self.subs.status()  # Wait for the journal write after the HTTP reply.
        rows = self.subs._store.activity(deliveries=True)['grants']
        row = next(item for item in rows if item['id'] == key)
        return row['uses'], row['sent']

    def refused(self, url, headers=RETRY):
        reply = self.remote.get(url, headers=headers)
        self.assertEqual((reply.status_code, reply.content), (404, b''))
        for name in ('etag', 'announce', 'profile-update-interval', 'subscription-userinfo'):
            self.assertNotIn(name, reply.headers)

    def test_interrupted_body_can_be_recovered_once_with_one_authorization(self):
        key, url = self.activate(destination_policy={'schema': 1, 'rules': [
            {'match': 'shop.invalid', 'action': 'allow'}]})
        write = socketserver._SocketWriter.write

        def break_body(writer, data):
            if b'proxy-groups' in data:
                raise BrokenPipeError
            return write(writer, data)

        with patch.object(socketserver._SocketWriter, 'write', break_body):
            with self.assertRaises(httpx.RemoteProtocolError):
                self.remote.get(url, headers=START)
        self.assertEqual(self.counts(key), (1, 0))
        self.assertEqual(self.subs._store.journal()[0]['event'], 'write_failed')
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(lambda _: self.remote.get(url, headers=RETRY), range(2)))
        good, bad = sorted(replies, key=lambda reply: reply.status_code)
        self.assertEqual((good.status_code, bad.status_code, bad.content), (200, 404, b''))
        self.assertEqual(good.json()['rules'][-1], 'MATCH,REJECT')
        self.assertNotIn(REQUEST_ID, str(good.headers) + good.text)
        self.assertEqual(self.counts(key), (1, 1))
        self.assertNotIn(REQUEST_ID, json.dumps([self.subs.status(), self.subs._store.journal()]))

    def test_conditional_recovery_binds_the_original_request_and_link(self):
        key, url = self.activate()
        second, other = self.activate()
        tag = self.remote.get(url).headers['etag']
        condition = {'If-None-Match': tag}
        self.assertEqual(self.remote.get(url, headers=START | condition).status_code, 304)
        self.refused(other, RETRY | condition)
        self.refused(url)
        self.refused(url, RETRY | condition | {'X-PWB-Mihomo-Profile': '1'})
        self.refused(url, [(HEADER, RETRY[HEADER])] * 2)
        self.refused(url, {HEADER: 'retry invalid'})
        self.refused(url, {HEADER: 'retry ' + 'f' * 32, **condition})
        again = self.remote.get(url, headers=RETRY | condition)
        self.assertEqual((again.status_code, again.content, again.headers['etag']), (304, b'', tag))
        self.assertEqual(self.counts(key), (2, 1))
        self.assertEqual(self.counts(second), (0, 0))
        self.refused(url, RETRY | condition)

    def test_replacement_and_revocation_never_replay_a_previous_response(self):
        key, url = self.activate()
        first = self.remote.get(url, headers=START)
        self.assertEqual(first.status_code, 200)
        self.compose(key, 0, [1], 1)
        self.refused(url)
        self.assertEqual(self.counts(key), (1, 1))
        current = self.remote.get(url, headers=START)
        self.assertEqual(len(current.json()['proxies']), 1)
        self.assertNotEqual(first.headers['etag'], current.headers['etag'])
        again = self.remote.get(url, headers=RETRY)
        self.assertEqual((again.status_code, again.content), (200, current.content))
        self.assertEqual(self.counts(key), (2, 3))
        other, replacement = self.activate()
        self.assertEqual(self.remote.get(url, headers=START).status_code, 200)
        self.post('revoke', id=key, confirm=True)
        self.refused(url)
        self.refused(replacement)
        self.assertEqual(self.remote.get(replacement).status_code, 200)
        self.assertEqual(self.counts(other), (1, 1))

    def test_deadline_and_intervening_download_do_not_start_another_use(self):
        key, url = self.activate()
        self.assertEqual(self.remote.get(url, headers=START).status_code, 200)
        with patch.object(self.subs, '_monotonic', return_value=self.subs._monotonic() + 31):
            self.refused(url)
        self.assertEqual(self.counts(key), (1, 1))
        self.assertEqual(self.remote.get(url, headers=START).status_code, 200)
        self.assertEqual(self.remote.get(url).status_code, 200)
        self.refused(url)
        self.assertEqual(self.counts(key), (3, 3))

    def test_revocation_at_retry_handoff_blocks_even_a_matching_etag(self):
        key, url = self.activate()
        tag = self.remote.get(url).headers['etag']
        condition = {'If-None-Match': tag}
        self.assertEqual(self.remote.get(url, headers=START | condition).status_code, 304)
        with patch.object(self.subs, '_device_traffic', side_effect=self.subs._store.revoke):
            self.refused(url, RETRY | condition)
        self.assertEqual(self.counts(key), (2, 1))

    def test_expired_record_cannot_be_recovered(self):
        key, url = self.activate()
        self.assertEqual(self.remote.get(url, headers=START).status_code, 200)
        self.assertEqual(self.counts(key), (1, 1))
        store = self.subs._store
        grant, = store.status()['grants']
        with patch.object(store, '_clock', return_value=grant['expires_at'] + 1):
            self.refused(url)
            self.assertEqual(self.counts(key), (1, 1))
