"""The local owner may report an incomplete response without causing any new request."""
from concurrent.futures import ThreadPoolExecutor
import os
import unittest
from unittest.mock import patch

import httpx

from tests.sites import test_owner_pause177 as pause
from tests.sites.test_owner_fetch_gui import REQUEST, ROUTE, URL


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class Feedback(unittest.TestCase):
    setUp = pause.OwnerPause.setUp
    desktop = pause.OwnerPause.desktop
    paused = pause.OwnerPause.paused

    def receipt(self, client):
        self.send.return_value = httpx.Response(200, headers={'Content-Length':'7'}, stream=httpx.ByteStream(b'partial'))
        response = client.post(ROUTE, json=dict(REQUEST, request_receipt=True))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        token = response.json()['receipt']
        self.assertRegex(token, '^[0-9a-f]{64}$')
        return dict(receipt=token, feedback='incomplete')

    def test_consumes_one_receipt_and_persists_only_deadline(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='1'), self.desktop() as client:
            info = self.receipt(client)
            for extra in ({'url':URL}, {'seconds':1}, {'feedback':'retry'}, {'feedback':['refused']}):
                self.assertEqual(client.post(ROUTE, json=dict(info, **extra)).status_code, 400)
            denied = client.post(ROUTE, json=info, headers={'X-Workbench-Token':'wrong'})
            self.assertEqual(denied.status_code, 403)
            answer = client.post(ROUTE, json=info)
            self.assertEqual(answer.status_code, 200)
            self.assertEqual(answer.json(), {'paused':True,'retry_after':300})
            self.assertEqual(answer.headers['Retry-After'], '300')
            self.assertEqual(client.post(ROUTE, json=info).status_code, 403)
            self.paused(client,300)
        record, = (self.home / '.owner-fetch').iterdir()
        self.assertEqual(record.read_text(), '1800000300.25\n')
        with self.desktop() as client:
            self.paused(client,300)
        self.send.assert_awaited_once()

    def test_no_opt_in_no_receipt_and_no_network(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='0'), self.desktop() as client:
            self.assertEqual(client.post(ROUTE,json=dict(REQUEST,request_receipt=True)).status_code,403)
            self.assertEqual(client.post(ROUTE,json=dict(feedback='refused',receipt='0'*64)).status_code,403)
        self.send.assert_not_awaited()

    def test_expiry_duplicate_sends_and_invalidating_other_receipts(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='1'), self.desktop() as client:
            info = self.receipt(client)
            self.clock.sleep(120)
            self.assertEqual(client.post(ROUTE,json=info).status_code,403)
            info = self.receipt(client)
            older = self.receipt(client)
            with ThreadPoolExecutor(4) as executor:
                statuses = list(executor.map(lambda _:client.post(ROUTE,json=info).status_code,range(4)))
            self.assertEqual(statuses.count(200),1)
            self.assertLessEqual(set(statuses),{200,403,409})
            self.assertEqual(client.post(ROUTE,json=older).status_code,403)
            self.paused(client,300)
            self.assertEqual(self.send.await_count,3)

    def test_service_pause_wins_and_har_cannot_receive_a_receipt(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='1'), self.desktop() as client:
            info=self.receipt(client)
            self.assertEqual(client.post(ROUTE,json=dict(REQUEST,request_receipt=True,record_har=True)).status_code,400)
            self.send.return_value=httpx.Response(429,headers={'Retry-After':'960'})
            response=client.post(ROUTE,json=dict(REQUEST,request_receipt=True))
            self.assertEqual(response.headers['Retry-After'],'960')
            self.assertNotIn('receipt',response.json())
            self.assertEqual(client.post(ROUTE,json=info).headers['Retry-After'],'960')
            self.paused(client,960)
