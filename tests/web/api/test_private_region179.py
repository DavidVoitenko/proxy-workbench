"""Authenticated private plans with synthetic releases, a real job runner and simulated HTTPS."""
import hashlib
import json
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.sites.regions import presets as region_presets
from tests.proxies.sources import test_collection_find_region170 as desktop
from tests.proxies.health import test_private_pause163 as private
from tests.web.api.test_apiv1_service import ADMIN, get


class SignedPlan(unittest.TestCase):
    client = desktop.DesktopRegional.client
    write = desktop.DesktopRegional.write
    payload = desktop.DesktopRegional.payload
    install = desktop.DesktopRegional.install
    segment = desktop.DesktopRegional.segment
    send = private.SearchInterruption.send

    def setUp(self):
        desktop.DesktopRegional.setUp(self)
        self.body = {
            'private_find': True, 'no_sources': True, 'profile_id': 'fixture', 'profile_revision': 1,
            'collection_id': self.group, 'workers': 3, 'rate': 100, 'want': 3, 'max_seconds': 15,
            'budget': {'max_items': 5, 'max_requests': 32, 'max_seconds': 18, 'max_bytes': 32768},
            'region': {'country': 'DE', 'revision': 7},
        }

    def preview(self):
        return self.send('checks/plan', self.body, 'preview')

    def confirm(self, plan):
        return dict(self.body, plan_id=plan['plan_id'], confirm_plan=True, confirm_region=True)

    def start(self):
        self.approved = self.confirm(self.preview())
        receipt = self.send('checks/run', self.approved, 'submit', 202)
        self.job = receipt['job_id']
        return receipt

    def restart(self):
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), self.api.keys)
        self.addCleanup(self.api.service._progress_version.close)

    def test_preview_worker_limits_and_matches(self):
        plan = self.preview()
        self.assertEqual((plan['selected'], plan['countries']), (5, []))
        self.assertEqual(plan['budget'], dict(self.body['budget'], workers=1, rate=60, max_seconds=15))
        region = plan['region']
        self.assertEqual(region['effective'], self.options)
        self.assertEqual(region['warning'], {'en': 'Review the limits.', 'ru': 'Проверьте лимиты.'})
        self.assertEqual(region['publisher_sha256'], hashlib.sha256(bytes.fromhex(self.key)).hexdigest())
        self.assertEqual(len(region['release_sha256']), 64)
        self.assertFalse(self.calls or self.store.jobs())
        approved = self.confirm(plan)
        receipt = self.send('checks/run', approved, 'submit', 202)
        self.job = receipt['job_id']
        self.assertTrue(receipt['plan_confirmed'])
        self.assertEqual(receipt['budget'], plan['budget'])
        self.assertEqual(receipt['region'], {k: v for k, v in region.items() if k not in ('effective', 'warning')})
        scope = self.store.job(self.job).scope.canonical()
        self.assertNotIn('Review the limits.', scope)
        for marker in (self.key, 'owner1.', '192.0.2.', str(self.home)):
            self.assertNotIn(marker, scope + json.dumps([plan, receipt, self.api.keys.audit_log]))
        self.restart()
        result = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual(self.calls, [(i, s) for i in range(3) for s in (1, 2)])
        self.assertEqual(set(self.seen), {(2, 2048, 'workbench')})
        self.assertEqual((result['requests'], result['budget_remaining']['requests']), (6, 26))
        self.assertEqual(result['budget_remaining']['bytes'], 32768 - result['bytes'])
        reply = get(self.api, '/v1/jobs/' + self.job, key=ADMIN.key_id, query='matches=true&progress=true')
        self.assertEqual(reply.status_code, 200, reply.json())
        self.assertEqual([x['proxy'] for x in reply.json()['matches']['items']], self.proxies[:3])
        self.assertEqual(reply.json()['budget_remaining'], result['budget_remaining'])
        raw, = self.conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()
        self.assertEqual((json.loads(raw)['timeout'], json.loads(raw)['max_bytes']), (6, 8192))

    def test_limits_are_independent_and_do_not_change_country_selection(self):
        self.options.update(timeout=30, max_bytes=32768, workers=32, rate=100)
        self.install(8)
        self.conn.execute("INSERT INTO candidate_meta(proxy,country) VALUES (?,'NL')", (self.proxies[-1],))
        self.conn.commit()
        self.body.update(countries='NL', region={'country': 'DE', 'revision': 8},
                         rate=5, want=1, budget={'max_requests': 1, 'max_bytes': 1024})
        plan = self.preview()
        self.assertEqual(plan['region']['effective'], dict(self.options, timeout=6, max_bytes=8192, workers=1, rate=5))
        self.assertEqual(plan['budget']['max_items'], 500)
        self.assertEqual(plan['selected'], 1)
        self.start()
        self.segment(lambda i, s: 200, 'partial')
        self.assertEqual(self.calls, [(5, 1)])

    def test_signed_and_ordinary_plans_cannot_be_interchanged(self):
        ordinary = {k: v for k, v in self.body.items() if k != 'region'}
        signed = self.preview()
        self.send('checks/run', dict(ordinary, plan_id=signed['plan_id'], confirm_plan=True), 'drop', 409)
        unsigned = self.send('checks/plan', ordinary, 'ordinary')
        self.assertNotIn('region', unsigned)
        self.send('checks/run', self.confirm(unsigned), 'add', 409)
        self.assertFalse(self.calls or self.store.jobs())
        plan = self.send('checks/plan', ordinary, 'ordinary')
        approval = dict(ordinary, plan_id=plan['plan_id'], confirm_plan=True)
        receipt = self.send('checks/run', approval, 'plain', 202)
        self.assertNotIn('region', receipt)
        self.assertEqual(receipt['budget'], dict(self.body['budget'], workers=3, rate=100, max_seconds=15))

    def test_preview_requires_owner_and_current_local_trust(self):
        self.api.keys.principals[ADMIN.key_id] = replace(ADMIN, permissions=frozenset({'jobs.submit'}))
        self.send('checks/plan', self.body, 'missing', 403)
        self.api.keys.principals[ADMIN.key_id] = replace(ADMIN, collections=('elsewhere',))
        self.send('checks/plan', self.body, 'scope', 404)
        self.api.keys.principals[ADMIN.key_id] = ADMIN
        self.pin.rename(self.home / 'unavailable')
        self.send('checks/plan', self.body, 'missing-key', 409)
        self.pin.write_text('0' * 64)
        self.send('checks/plan', self.body, 'wrong-key', 409)
        self.pin.write_text(self.key)
        release = region_presets._latest(self.home / 'region-presets')
        release.write_bytes(release.read_bytes().replace(b'Review', b'Change'))
        self.send('checks/plan', self.body, 'tampered', 409)
        self.assertFalse(self.calls or self.store.jobs())

    def test_closed_selection_and_explicit_confirmation(self):
        for field in ('public_key', 'key', 'file', 'url', 'options', 'release_sha256', 'warning'):
            extra = {field: 'invalid'}
            self.send('checks/plan', dict(self.body, region=dict(self.body['region'], **extra)), field, 400)
            self.send('checks/run', dict(self.body, **extra), field, 400)
        for invalid in (None, {}, {'country': 'DE'}, {'revision': 7}, {'country': '1!', 'revision': 7},
                        *({'country': 'DE', 'revision': r} for r in ('7', 7.0, False, 0, 2**53))):
            self.send('checks/plan', dict(self.body, region=invalid), 'invalid', 400)
        for override in ({'budget': {'max_items': 501}}, {'confirm_region': True},
                         {'advance_from': 'job-' + '0' * 16}, {'no_sources': False}, {'private_find': False}):
            self.send('checks/plan', dict(self.body, **override), 'invalid', 400)
        approved = self.confirm(self.preview())
        for field in ('plan_id', 'confirm_region', 'confirm_plan', 'private_find', 'region'):
            self.send('checks/run', {k: v for k, v in approved.items() if k != field}, field, 400)
        for override in ({'confirm_region': 1}, {'confirm_region': False}, {'confirm_region': 'true'},
                         {'require_robots': True}, {'no_sources': False}, {'private_find': False}):
            self.send('checks/run', dict(approved, **override), 'invalid', 400)
        self.send('checks/run', self.body, 'direct', 400)
        self.assertFalse(self.calls or self.store.jobs())

    def test_single_use_distinct_operator_and_idempotent_replays(self):
        plan = self.preview()
        approved = self.confirm(plan)
        self.api.keys.principals[ADMIN.key_id] = replace(ADMIN, key_id='other-owner')
        self.send('checks/run', approved, 'same', 409)
        self.api.keys.principals[ADMIN.key_id] = ADMIN
        receipt = self.send('checks/run', approved, 'same', 202)
        self.assertEqual(self.send('checks/run', approved, 'same', 202), receipt)
        self.send('checks/run', approved, 'new', 409)
        self.api.keys.principals[ADMIN.key_id] = replace(ADMIN, permissions=frozenset({'jobs.submit'}))
        self.send('checks/run', approved, 'same', 403)
        self.api.keys.principals[ADMIN.key_id] = ADMIN
        self.install(8)
        self.restart()
        self.assertEqual(self.send('checks/run', approved, 'same', 202), receipt)
        self.send('checks/run', dict(approved, rate=99), 'same', 409)
        self.assertEqual(len(self.store.jobs()), 1)
        self.job = receipt['job_id']
        self.segment(lambda i, s: 200, 'paused')
        self.assertFalse(self.calls)

    def test_pending_plan_rejects_changes_restart_and_same_revision_replacement(self):
        for change in ({'rate': 99}, {'region': {'country': 'NL', 'revision': 7}}):
            approval = self.confirm(self.preview())
            self.send('checks/run', dict(approval, **change), 'changed', 409)
            self.send('checks/run', approval, 'used', 409)
        approval = self.confirm(self.preview())
        self.restart()
        self.send('checks/run', approval, 'lost', 409)
        approval = self.confirm(self.preview())
        (self.home / 'region-presets').rename(self.home / 'previous')
        self.options.update(timeout=1)
        self.install(7)
        self.send('checks/run', approval, 'changed-release', 409)
        self.assertFalse(self.calls or self.store.jobs())

    def test_release_expiry_and_change_at_the_end_of_submit(self):
        self.write(dict(self.payload(8), expires_at=self.now + 30))
        region_presets.install(self.home, self.package, self.key, confirmed=True)
        self.body['region']['revision'] = 8
        plan = self.preview()
        self.assertEqual(plan['expires_at'], self.now + 30)
        with patch.object(time, 'time', return_value=plan['expires_at']):
            self.send('checks/run', self.confirm(plan), 'expired', 409)
            self.send('checks/plan', self.body, 'expired', 409)
        original = collection_find.seal_plan

        def update(*args):
            original(*args)
            self.install(9)

        with patch.object(collection_find, 'seal_plan', update):
            self.send('checks/run', self.confirm(self.preview()), 'late', 409)
        self.assertFalse(self.calls or self.store.jobs())

    def test_release_changes_between_targets_and_generic_recovery_cannot_dispatch(self):
        self.start()

        def change(i, s):
            self.install(8)
            return 200

        stopped = self.segment(change, 'paused')
        self.assertEqual((stopped['requests'], self.calls), (1, [(0, 1)]))
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))
        self.restart()
        for action in ('resume', 'retry'):
            self.send(f'jobs/{self.job}/{action}', {}, action, 409)
        batch = self.send('jobs/batch', {'action': 'resume', 'job_ids': [self.job]}, 'batch')
        self.assertEqual(batch['items'][0]['status'], 409)
        self.store.resume(self.job)
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), stopped)
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_exclusions_are_the_same_in_the_preview_and_the_worker(self):
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (self.keys[0],))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (self.keys[1],))
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.reputation.local_enabled',json('false'))")
        self.conn.commit()
        (self.home / 'denylist.txt').write_text(self.proxies[2], encoding='utf-8')
        plan = self.preview()
        self.assertEqual({k: v for k, v in plan['excluded'].items() if v},
                         {'origin': 1, 'restricted_access': 1, 'denied': 1})
        self.job = self.send('checks/run', self.confirm(plan), 'selected', 202)['job_id']
        self.segment(lambda i, s: 200, 'succeeded')
        self.assertEqual({i for i, s in self.calls}, {3, 4, 5})

    def test_recovered_job_cannot_gain_another_dispatch_even_with_the_same_signature(self):
        receipt = self.start()
        self.store.start(self.job)
        recovered = self.store.recover(now=time.time() + 1, heartbeat_timeout_s=0)
        self.assertEqual(recovered.jobs, (self.job,))
        before = self.store.checkpoint(self.job, 'execution')
        self.restart()
        replay = self.send('checks/run', self.approved, 'submit', 202)
        self.assertEqual(replay, dict(receipt, state='paused'))
        self.send(f'jobs/{self.job}/resume', {}, 'proceed', 409)
        self.store.resume(self.job)
        self.segment(lambda i, s: 200, 'paused')
        self.assertEqual(self.store.checkpoint(self.job, 'execution'), before)
        self.assertFalse(self.calls)

    def test_service_pause_survives_new_approval_and_restart(self):
        self.start()
        self.segment(lambda i, s: httpx.Response(429, headers={'Retry-After': '60'}), 'partial')
        self.assertEqual(self.calls, [(0, 1)])
        self.restart()
        self.send('checks/run', self.confirm(self.preview()), 'new', 409)
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertEqual(self.calls, [(0, 1)])

    def test_incompatible_profile_and_missing_checkpoint(self):
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.targets[0].min_body_bytes',4096)")
        self.conn.commit()
        self.send('checks/plan', self.body, 'bad', 400)
        self.conn.execute("UPDATE profiles SET config=json_remove(config,'$.targets[0].min_body_bytes')")
        self.conn.commit()
        self.start()
        self.store.drop_checkpoint(self.job, 'find_pause')
        self.segment(lambda i, s: 200, 'paused')
        self.assertFalse(self.calls)
