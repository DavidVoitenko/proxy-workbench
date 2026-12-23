"""Pause and resume an approved, fixed queue after the worker seals a stored-only run."""
from __future__ import annotations

import json
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.health import outage_retry
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.api import test_outage323 as check
from tests.web.api.test_apiv1_service import ADMIN, get
from tests.support.workbench_support import add_candidate


class StoredInterruption(unittest.TestCase):
    setUp = check.Recovery.setUp
    client = check.Recovery.client
    segment = check.Recovery.segment
    review = check.Recovery.review

    def send(self, path, body, key, status=200):
        response = self.api.handle(apiv1.Request(
            'POST', '/v1/' + path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': key, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(response.status_code, status, response.json())
        return response.json()

    def start(self, *, workers=1, protect=True, cap=32, **kwargs):
        if protect:
            outage_retry.handler(self.app, {'action': 'protection', 'enabled': True})
        body = {'profile_id': 'fixture', 'profile_revision': 1, 'collection_id': self.group,
                'workers': workers, 'rate': 100, 'max_seconds': 15, 'no_sources': True,
                'reuse_fresh': False, 'budget': {'max_requests': cap, 'max_bytes': 32768}, **kwargs}
        self.job = self.send('checks/run', body, 'stored-' + str(len(self.store.jobs())), 202)['job_id']
        return self.job

    def recovery(self):
        response = get(self.api, '/v1/jobs/' + self.job, key=ADMIN.key_id, query='recovery=true')
        self.assertEqual(response.status_code, 200, response.json())
        summary = response.json()['recovery']
        for marker in ('192.0.2.', 'owner1.', 'owner2.', 'digest', 'approval', 'resume_seq'):
            self.assertNotIn(marker, json.dumps(summary))
        return summary

    def test_interruption_resumes_the_original_queue_and_keeps_both_clocks(self):
        with patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError):
            key = self.start()
            self.assertEqual(self.recovery(), {'status': 'not_recorded'})
            original = self.store.job(key).input_digest
            first = self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private'), 'paused')
            sealed = self.store.checkpoint(key, 'collection')['state']
            self.assertTrue(sealed['queue_ready'])
            self.assertNotEqual(sealed['queue_digest'], original)
            self.assertEqual(self.review()['remaining']['requests'], 24)
            self.assertAlmostEqual(self.review()['remaining']['seconds'], 15 - first['seconds'] - sealed['seconds'])
            self.assertEqual(self.review()['windows'][0]['reason'], 'NETWORK_UNCERTAIN')
            add_candidate(self.conn, 'http://192.0.2.19:8080', collection_id=self.group, origin='manual')
            self.conn.commit()
            time.sleep(.025)
            self.assertEqual(self.recovery()['status'], 'eligible')
            self.send(f'jobs/{key}/resume', {}, 'proceed')
            done = self.segment(lambda i, s: 200, 'succeeded')
            self.assertEqual((done['checked'], done['requests']), (6, 18))
            self.assertEqual(self.store.job(key).input_digest, original)
            self.assertEqual(self.store.checkpoint(key, 'collection')['state'], sealed)
            self.assertCountEqual(self.calls, [(i, s) for i in range(1, 6) for s in (1, 2)])
            self.assertEqual(len(self.review()['windows']), 2)
            self.assertEqual(self.recovery()['status'], 'history')
            self.assertEqual(self.recovery()['services'], self.review()['service_history'])

    def test_invalid_frozen_queue_proof_prevents_a_second_check(self):
        key = self.start()
        first = self.segment(lambda i, s: 503, 'paused')
        sealed = self.store.checkpoint(key, 'collection')['state']
        self.store.save_checkpoint(key, 'collection', dict(sealed, queue_digest='0' * 64))
        self.assertEqual(self.recovery(), {'status': 'changed'})
        self.send(f'jobs/{key}/resume', {}, 'invalidated')
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), first)
        self.assertFalse(self.calls)

    def test_api_read_reports_delay_and_requires_the_original_visibility(self):
        key = self.start()
        state = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        calls = self.calls.copy()
        result = self.recovery()
        self.assertEqual((result['status'], result['until']), ('wait', state['next_attempt_at']))
        self.assertEqual(result['services'][0]['windows'][0]['finding'], 'http_503')
        self.assertEqual(self.calls, calls)
        for query in ('recovery=true&progress=true', 'recovery=true&matches=true',
                      'recovery=true&eta=true', 'recovery=true&recovery=true'):
            self.assertEqual(get(self.api, '/v1/jobs/' + key, key=ADMIN.key_id, query=query).status_code, 400)
        self.assertNotIn('recovery', get(self.api, '/v1/jobs/' + key, key=ADMIN.key_id).json())
        self.assertEqual(self.store.job(key).state, 'paused')

    def test_opt_out_and_reuse_still_take_the_ordinary_path(self):
        for options in ({'protect': False}, {'reuse_fresh': True}, {'want': 3}):
            with self.subTest(**options):
                self.start(**options)
                state = self.segment(lambda i, s: 503 if s == 1 else 200, 'partial')
                self.assertNotIn('interruption', state)
                self.assertEqual(state['target_status'], 503)

    test_held_delay = check.Recovery.test_retry_after_is_checked_again_during_dispatch_and_429_is_not_resumed
    test_spent_requests = check.Recovery.test_spent_requests_cannot_be_renewed
    test_returned_member = check.Recovery.test_removed_and_readded_member_cannot_resume
    test_changed_profile = check.Recovery.test_changed_profile_while_paused_is_not_dispatched
    test_interval_and_cap = check.Recovery.test_early_resume_enforces_interval_and_after_resume_does_not_restore_budget
    test_inflight_reply = check.Recovery.test_late_answer_after_silence_remains_complete
