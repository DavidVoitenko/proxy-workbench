"""Reusing a saved check must respect its scope, time and original verdict."""
import asyncio
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import pipeline as pl, engine as p
from tests.proxies.checks import test_pipeline_support as support
from tests.support.workbench_support import add_candidate, store_profile, store_result


class WorkbenchPriorTests(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = support.FakeClock(start=1000)
        self.wb = self.enterContext(p.Workbench(self.home, clock=self.clock.time))
        self.conn = self.wb.conn
        self.scope = db.PUBLIC_COLLECTION_ID
        self.profile = 'saved'
        self.config = dict(targets=[dict(url='https://service.invalid/')],
                           fail_fast=dict(min_success=.8), request_profile_digest='local')
        store_profile(self.conn, self.profile, self.config)

    def save(self, tag, *, member=True, collection=None, revision=1, access=p.PUBLIC_ACCESS_ID, **fields):
        proxy = f'http://{tag}.invalid:8000'
        if member:
            add_candidate(self.conn, proxy, collection_id=collection or self.scope)
        row = dict(min_target_reliability=1, checked_at=990, valid_until=1100, network_id='local')
        row.update(fields)
        store_result(self.conn, (self.profile, proxy, row), collection_id=collection or self.scope,
                     profile_revision=revision, access_id=access)
        return proxy

    def index(self):
        return self.wb.pipeline_priors(self.scope, self.profile, 60)

    def test_only_matching_members_with_a_current_success_can_be_carried(self):
        other = db.create_collection(self.conn, 'Other')
        good = self.save('good', anonymity={'exit_ip': '192.0.2.7'})
        second = self.save('second', min_target_reliability=.8, valid_until=5000)
        self.save('removed', member=False)
        self.save('other', collection=other)
        shared = self.save('shared', collection=other)
        add_candidate(self.conn, shared, collection_id=self.scope)
        self.save('revision', revision=2)
        self.save('access', access='other')
        self.save('network', network_id='other')
        self.save('expired', valid_until=1000)
        self.save('future', checked_at=1001)
        self.save('failed', error='UNREACHABLE')
        self.save('below', min_target_reliability=.79)
        self.save('listed', reputation=dict(status='listed'))
        denied = self.save('denied')
        (self.home / 'denylist.txt').write_text(denied + '\n', encoding='utf-8')
        index = self.index()
        self.assertEqual(index.ranked_endpoints(), (good, second))
        self.assertEqual(index.get(good).checked_at, 990)
        self.assertEqual(index.get(good).exit_ip, '192.0.2.7')
        self.assertEqual(index.get(good).valid_until, 1100)
        self.assertEqual(index.get(second).value, .8)
        self.assertFalse(self.wb.pipeline_priors(self.scope, 'unknown', 60))

    def test_profile_revision_supersedes_base_entry_and_uses_its_own_network(self):
        self.save('old')
        store_profile(self.conn, 'saved@2', dict(self.config, request_profile_digest='updated'), revision=2)
        self.save('wrong-network', revision=2)
        good = self.save('current', revision=2, network_id='updated')
        self.assertEqual(self.index().ranked_endpoints(), (good,))

    def test_exit_goal_reuses_only_confirmed_exit_addresses(self):
        self.save('a')
        self.save('b', exit_ip='192.0.2.7')
        self.save('c', anonymity={'exit_ip': '192.0.2.7'})
        self.save('d', exit_ip='192.0.2.9')
        calls = []
        cfg = support.config([], pl.Runners(basic=support.recording_runner(calls=calls)),
                             priors=self.index(), find=pl.FindPolicy(2, 'exit'),
                             budgets=pl.Budgets(max_inflight=1, max_queue_items=1))
        result = asyncio.run(asyncio.wait_for(pl.Pipeline(cfg, clock=self.clock).run(), timeout=2))
        self.assertEqual((result.reason, result.find.met), ('want_reached', 2))
        self.assertEqual((result.counters.carried, calls), (4, []))

    def test_age_and_deadline_are_rechecked_when_a_worker_takes_the_item(self):
        first = self.save('a')
        expiring = self.save('b', valid_until=1005)
        aging = self.save('c', checked_at=944)
        priors = self.index()
        self.assertTrue(all(priors.is_fresh(addr) for addr in [first, expiring, aging]))
        calls = []

        async def measure(item, *, stage, limit):
            calls.append(item.endpoint)
            return pl.StageOutcome(stage, True, requests=1)

        def advance(item):
            if item.endpoint == first:
                self.clock.advance(5)

        cfg = support.config([], pl.Runners(basic=measure), priors=priors,
                             budgets=pl.Budgets(max_inflight=1), on_result=advance)
        result = asyncio.run(pl.Pipeline(cfg, clock=self.clock).run())
        self.assertEqual((result.state, result.counters.carried, result.resources.requests), ('complete', 1, 2))
        self.assertEqual(calls, [expiring, aging])

    def test_future_timestamp_does_not_authorize_reuse(self):
        entry = pl.PriorItem('http://clock.invalid:80', checked_at=1001)
        priors = pl.PriorIndex([entry], now=1000, max_age_s=300)
        self.assertFalse(priors.is_fresh(entry.endpoint))
        self.assertFalse(priors.is_fresh(entry.endpoint, now=1002))
