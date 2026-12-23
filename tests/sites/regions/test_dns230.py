"""Atomic Desktop DNS checkpoints, authenticated owner requests and loopback GETs."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys
from threading import Event
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from proxy_workbench.sites.regions import presets as region_presets
from tests.vpn import test_dns218 as fixture
from tests.vpn.test_vpn_preview import URL


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class DNSDelivery(unittest.TestCase):
    free_port = staticmethod(fixture.RegionalBatch.free_port)
    answers = staticmethod(fixture.RegionalBatch.answers)
    post = fixture.RegionalBatch.post
    prepare = fixture.RegionalBatch.prepare
    approved = fixture.RegionalBatch.approved
    owner = fixture.RegionalBatch.owner
    apply = fixture.RegionalBatch.apply
    select_dns = fixture.RegionalBatch.select_dns
    request = fixture.RegionalBatch.request
    serve = fixture.RegionalBatch.serve
    batch = fixture.RegionalBatch.batch

    def setUp(self):
        fixture.RegionalBatch.setUp(self)
        self.desktop = self.web.app.vpn_preview
        self.subs = self.desktop.subscriptions

    def test_early_refresh_before_owner_response_uses_exact_counters(self):
        for url in (self.url, self.url, self.clash):
            self.assertNotIn('dns', self.client.get(url).json())
        batch = self.batch()
        batch['devices'].reverse()
        saved = self.desktop.restore.forget_active
        written = []

        def during_reply(key):
            if key == self.key_id:
                written.append(self.client.get(self.url))
            return saved(key)

        with patch.object(self.desktop.restore, 'forget_active', during_reply):
            response = self.owner(dict(batch, observe=True))
        self.assertEqual(written[0].json()['dns']['final'], 'dns-lab')
        wait = response['wait']
        self.assertEqual((wait['action'], wait['dns_revision'], wait['timeout']), ('wait-profiles', 7, 3))
        self.assertEqual(wait['devices'], [dict(id=self.key_id, revision=1, after=2),
                                           dict(id=self.mihomo, revision=1, after=1)])
        self.assertEqual(self.client.get(self.unselected).status_code, 200)
        with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError):
            report = self.owner(dict(wait, timeout=1))
        self.assertEqual(report['dns_revision'], 7)
        self.assertEqual(report['counts'], dict(total=2, full=1, pending=1, by_result=dict(sent=1, waiting=1)))
        self.assertEqual(report['devices'][0]['full']['number'], 3)
        self.assertIsNone(report['devices'][1]['full'])
        self.assertEqual(len(self.server.received), 2)
        for secret in (self.url, self.clash, written[0].headers['etag'].strip('"'), self.server.address,
                       *[v for k, v in batch['approval'].items() if k.endswith('sha256')], 'acc_', 'pwg_'):
            self.assertNotIn(secret, json.dumps([response, report]))
        self.assertTrue(all('profile_refresh' not in item and 'handoff' not in item
                            for item in self.owner(dict(action='status'))['devices']['served']))

    def test_inflight_old_request_cannot_satisfy_new_revision(self):
        batch = self.batch()
        prepared, resume = Event(), Event()
        original = self.subs._device_traffic

        def pause(key):
            prepared.set()
            resume.wait(5)
            return original(key)

        with patch.object(self.subs, '_device_traffic', pause), ThreadPoolExecutor(1) as worker:
            old = worker.submit(self.client.get, self.clash)
            try:
                self.assertTrue(prepared.wait(2))
                wait = self.owner(dict(batch, observe=True))['wait']
                self.assertEqual(wait['devices'][0]['after'], 1)
            finally:
                resume.set()
            self.assertEqual(old.result(timeout=3).status_code, 503)
        self.assertEqual(self.owner(dict(wait, timeout=1))['counts']['by_result'], dict(waiting=2))
        self.assertIn('dns', self.client.get(self.clash).json())
        self.assertIn('dns', self.client.get(self.url).json())
        report = self.owner(wait)
        self.assertEqual([r['full']['number'] for r in report['devices']], [2, 1])

    def test_conditional_and_interrupted_writes_need_a_full_body(self):
        wait = self.owner(dict(self.batch(), observe=True))['wait']
        conditional = {'If-None-Match': '*'}
        self.assertEqual(self.client.get(self.clash, headers=conditional).status_code, 304)
        handler = self.subs._server.RequestHandlerClass
        reply = handler._reply

        def truncate(request, status, body=b'', *args, **kwargs):
            write = request.wfile.write

            def short(data):
                return write(data[:5] if data == body else data)

            with patch.object(request.wfile, 'write', short):
                return reply(request, status, body, *args, **kwargs)

        with patch.object(handler, '_reply', truncate), self.assertRaises(httpx.RemoteProtocolError):
            self.client.get(self.url)
        report = self.owner(wait)
        self.assertEqual(report['counts'], dict(total=2, full=0, pending=0,
                                                by_result=dict(not_modified=1, write_failed=1)))
        self.assertTrue(all(row['full'] is None for row in report['devices']))
        for url in (self.url, self.clash):
            self.assertIn('dns', self.client.get(url).json())
            self.assertEqual(self.client.get(url, headers=conditional).status_code, 304)
        report = self.owner(wait)
        self.assertEqual(report['counts']['full'], 2)
        self.assertEqual(report['counts']['by_result'], dict(not_modified=2))
        self.assertEqual([r['full']['number'] for r in report['devices']], [2, 2])
        with patch.object(region_presets, '_clock', return_value=self.now + 601):
            self.assertEqual(self.owner(wait)['counts']['by_result'], dict(superseded=2))
        (self.folder / 'lab-ca.pem').write_bytes(b'changed')
        self.assertEqual(self.owner(wait)['counts']['full'], 0)

    def test_authenticated_exact_list_only(self):
        batch = self.batch()
        for invalid in ('yes', 1, None):
            self.owner(dict(batch, observe=invalid), 400)
        wait = self.owner(dict(batch, observe=True))['wait']
        self.assertEqual(self.web.client.post(URL, json=wait, headers={'X-Workbench-Token': ''}).status_code, 403)
        first, second = wait['devices']
        for fields in (dict(dns_revision=True), dict(dns_batch=None), dict(dns_revision=None),
                       dict(timeout=11), dict(dns_batch='é' * 64), dict(url=self.url)):
            self.assertEqual(self.owner(dict(wait, **fields), 400)['code'], 'invalid_request')
        for fields in (dict(dns_revision=8), dict(devices=[second, first]),
                       dict(devices=[dict(first, after=1), second]), dict(devices=[dict(first, revision=0), second])):
            self.assertEqual(self.owner(dict(wait, **fields), 400)['code'], 'plan_changed')
        unsigned = dict(action='wait-profiles', timeout=0, devices=wait['devices'])
        self.assertEqual(self.owner(unsigned, 400)['code'], 'not_active')
        with self.desktop._profile_waits, self.desktop._profile_waits, self.desktop._profile_waits, self.desktop._profile_waits:
            self.assertEqual(self.owner(wait, 409)['code'], 'busy')

    def test_revoke_during_wait_invalidates_earlier_full_write(self):
        wait = self.owner(dict(self.batch(), observe=True))['wait']
        self.assertIn('dns', self.client.get(self.clash).json())
        ready = Event()
        read = self.subs._profile_batch

        def observed(*args):
            result = read(*args)
            ready.set()
            return result

        with patch.object(self.subs, '_profile_batch', observed), ThreadPoolExecutor(1) as worker:
            pending = worker.submit(self.owner, dict(wait, timeout=4))
            self.assertTrue(ready.wait(2))
            self.owner(dict(action='revoke', confirm=True, id=self.mihomo))
            self.assertIn('dns', self.client.get(self.url).json())
            report = pending.result(timeout=3)
        self.assertEqual(report['counts'], dict(total=2, full=1, pending=0, by_result=dict(revoked=1, sent=1)))
        self.assertIsNone(report['devices'][0]['full'])

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic exchange')
    def test_new_measurement_then_rebinding_never_reuses_a_previous_write(self):
        first = self.batch()
        old = self.owner(dict(first, observe=True))['wait']
        for url in (self.url, self.clash):
            self.assertIn('dns', self.client.get(url).json())
        self.assertEqual(self.owner(old)['counts']['full'], 2)
        self.prepare(8, 'doh', previous_revision=7, previous_binding_sha256=first['approval']['binding_sha256'])
        self.assertEqual(self.owner(old)['counts']['full'], 0)
        batch = self.batch()
        self.assertEqual(self.owner(old)['counts']['by_result'], dict(superseded=2))
        self.assertEqual(self.client.get(self.url).status_code, 503)
        new = self.owner(dict(batch, observe=True))['wait']
        self.assertEqual(new['devices'], [dict(id=self.mihomo, revision=2, after=1),
                                          dict(id=self.key_id, revision=2, after=2)])
        self.assertEqual(self.owner(dict(new, timeout=0))['counts']['pending'], 2)
        for url in (self.url, self.clash):
            self.assertIn('dns', self.client.get(url).json())
        self.assertEqual(self.owner(old)['counts']['full'], 0)
        self.assertEqual(self.owner(new)['counts']['full'], 2)
