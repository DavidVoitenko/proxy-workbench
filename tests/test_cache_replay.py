"""Pure in-memory unit tests for HttpAssetCache developer replay mode."""
import asyncio
import json
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proxy_workbench.http_asset_cache import (
    CacheCapture,
    HttpAssetCache,
    LookupResult,
)

ORIGIN = 'http://static.invalid'
UPSTREAM = 'http://127.0.0.1:19000'


class FakeClock:
    def __init__(self, initial=1000.0):
        self.now = float(initial)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += float(seconds)


def _lookup_args(
    *,
    method=b'GET',
    origin=ORIGIN,
    path='/app.css',
    host='static.invalid',
    port=80,
    version=b'HTTP/1.1',
    body_size=0,
    fields=None,
    scope_key='scope-a',
    policy_stamp=('stamp-1',),
):
    if fields is None:
        fields = [(b'host', b'Host: ' + host.encode('ascii'))]
    return dict(
        method=method,
        url=f'{origin}{path}',
        authority=host if port == 80 else f'{host}:{port}',
        path=path,
        host=host,
        port=port,
        version=version,
        body_size=body_size,
        fields=fields,
        scope_key=scope_key,
        policy_stamp=policy_stamp,
    )


def _response_head(body: bytes, *, content_type=b'text/css', max_age=60):
    return (
        b'HTTP/1.1 200 OK\r\n'
        + b'Content-Type: ' + content_type + b'\r\n'
        + b'Cache-Control: public, max-age=' + str(max_age).encode('ascii') + b'\r\n'
        + b'Content-Length: ' + str(len(body)).encode('ascii') + b'\r\n'
        + b'Connection: close\r\n\r\n'
    )


class CacheReplayUnitTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock(1000.0)
        self.wall = FakeClock(1_700_000_000.0)

    def make_cache(self, **overrides):
        params = dict(
            enabled=True,
            allowed_origins=[ORIGIN],
            pinned_upstream=UPSTREAM,
            exit_country='DE',
            owner_id='owner-1',
            owner_session='sess-1',
            clock=self.clock,
            wall_clock=self.wall,
        )
        params.update(overrides)
        return HttpAssetCache(**params)

    def warm_entry(self, cache, path='/app.css', body=b'body{color:red}', *, max_age=60,
                   scope_key='scope-a', policy_stamp=('stamp-1',)):
        async def _warm():
            lookup = cache.begin_lookup(**_lookup_args(path=path, scope_key=scope_key, policy_stamp=policy_stamp))
            self.assertEqual(lookup.action, 'leader')
            cap = lookup.capture
            cap.mark_request_sent()
            head = _response_head(body, max_age=max_age)
            self.assertTrue(cap.inspect_head(200, head, UPSTREAM))
            cap.feed(body)
            self.assertTrue(cap.finish(lambda: (scope_key, policy_stamp)))

        asyncio.run(_warm())

    def test_enter_replay_preconditions_and_irreversibility(self):
        disabled = HttpAssetCache(enabled=False, clock=self.clock, wall_clock=self.wall)
        self.assertFalse(disabled.replay_only)
        self.assertFalse(disabled.enter_replay())
        self.assertFalse(disabled.replay_only)

        cache = self.make_cache()
        self.assertFalse(cache.replay_only)
        self.assertFalse(cache.enter_replay())  # empty cache
        self.assertFalse(cache.replay_only)
        with self.assertRaises(AttributeError):
            cache.replay_only = True

        # Only expired entries -> rejected, expired entry pruned.
        self.warm_entry(cache, path='/expired.css', max_age=10)
        self.clock.advance(10.0)
        self.assertFalse(cache.enter_replay())
        self.assertFalse(cache.replay_only)
        self.assertEqual(cache.snapshot()['entries'], 0)
        self.assertEqual(cache.snapshot()['expirations'], 1)

        # Active inflight prevents transition even with another live entry.
        self.warm_entry(cache, path='/live.css', max_age=60)
        self.warm_entry(cache, path='/stale.css', max_age=5)
        self.clock.advance(6.0)  # /stale.css is now expired, /live.css still has 54s left

        async def _hold_inflight():
            leader = cache.begin_lookup(**_lookup_args(path='/inflight.css'))
            self.assertEqual(leader.action, 'leader')
            self.assertFalse(cache.enter_replay())
            self.assertFalse(cache.replay_only)
            leader.capture.abort()

        asyncio.run(_hold_inflight())

        # Mixed live + expired without inflight -> succeeds, prunes expired, keeps live.
        self.assertTrue(cache.enter_replay())
        self.assertTrue(cache.replay_only)
        snap = cache.snapshot()
        self.assertTrue(snap['replay_only'])
        self.assertIs(type(snap['replay_only']), bool)
        self.assertEqual(snap['entries'], 1)
        self.assertEqual(snap['expirations'], 2)

        # Second call returns False while remaining replay_only.
        self.assertFalse(cache.enter_replay())
        self.assertTrue(cache.replay_only)
        with self.assertRaises(AttributeError):
            cache.replay_only = False

        # invalidate() and clear() drop entries but NEVER reset replay_only.
        self.assertTrue(cache.invalidate())
        self.assertTrue(cache.replay_only)
        self.assertEqual(cache.snapshot()['entries'], 0)
        res = cache.begin_lookup(**_lookup_args(path='/live.css'))
        self.assertEqual(res, LookupResult('offline_miss'))
        self.assertFalse(cache.enter_replay())
        self.assertTrue(cache.replay_only)

        cache.clear()
        self.assertTrue(cache.replay_only)
        self.assertEqual(cache.snapshot()['entries'], 0)
        self.assertFalse(cache.enter_replay())

    def test_normal_mode_and_replay_lookup_semantics(self):
        cache = self.make_cache()
        snap_before = cache.snapshot()
        self.assertIs(snap_before['replay_only'], False)
        self.assertEqual(snap_before['offline_misses'], 0)

        # Normal mode keeps bypass / leader / wait / hit behavior.
        bypass_res = cache.begin_lookup(**_lookup_args(method=b'POST'))
        self.assertEqual(bypass_res, LookupResult('bypass'))

        async def _normal_coalesce():
            l1 = cache.begin_lookup(**_lookup_args(path='/bundle.css'))
            l2 = cache.begin_lookup(**_lookup_args(path='/bundle.css'))
            self.assertEqual(l1.action, 'leader')
            self.assertEqual(l2.action, 'wait')
            cap = l1.capture
            cap.mark_request_sent()
            body = b'/* bundle */'
            self.assertTrue(cap.inspect_head(200, _response_head(body, max_age=60), UPSTREAM))
            cap.feed(body)
            self.assertTrue(cap.finish(lambda: ('scope-a', ('stamp-1',))))
            entry = await cache.wait_for_inflight(l2.inflight)
            self.assertIsNotNone(entry)
            self.assertIn(body, cache.render_coalesced_hit(entry, 'scope-a', ('stamp-1',)))

        asyncio.run(_normal_coalesce())
        self.assertEqual(cache.snapshot()['bypasses'], 1)
        self.assertEqual(cache.snapshot()['misses'], 1)
        self.assertEqual(cache.snapshot()['coalesced_hits'], 1)
        self.assertEqual(cache.snapshot()['offline_misses'], 0)

        self.assertTrue(cache.enter_replay())

        # Hit on cached key.
        hit = cache.begin_lookup(**_lookup_args(path='/bundle.css'))
        self.assertEqual(hit.action, 'hit')
        self.assertIsNotNone(hit.response)
        self.assertTrue(hit.response.endswith(b'/* bundle */'))

        # Any miss, scope mismatch, or bypass/invalid request returns offline_miss,
        # creates no inflight, writes no entries, and preserves valid entries.
        miss_cases = [
            _lookup_args(path='/missing.css'),
            _lookup_args(path='/bundle.css', scope_key='scope-b'),
            _lookup_args(method=b'POST', path='/bundle.css'),
            _lookup_args(path='/bundle.css', body_size=12),
            _lookup_args(path='/bundle.css', fields=[
                (b'host', b'Host: static.invalid'),
                (b'cookie', b'Cookie: sid=synthetic'),
            ]),
            _lookup_args(path='/bundle.css', fields=[
                (b'host', b'Host: static.invalid'),
                (b'authorization', b'Authorization: Bearer synthetic'),
            ]),
            _lookup_args(origin='http://other.invalid', host='other.invalid', path='/bundle.css'),
            _lookup_args(path='/bundle.css?v=1'),
            _lookup_args(path='/index.html'),
        ]
        for kwargs in miss_cases:
            res = cache.begin_lookup(**kwargs)
            self.assertEqual(res.action, 'offline_miss')
            self.assertIsNone(res.response)
            self.assertIsNone(res.inflight)
            self.assertIsNone(res.capture)

        # Cached entry still hits cleanly after offline_misses.
        hit_again = cache.begin_lookup(**_lookup_args(path='/bundle.css'))
        self.assertEqual(hit_again.action, 'hit')

        snap = cache.snapshot()
        self.assertIs(snap['replay_only'], True)
        self.assertEqual(snap['offline_misses'], len(miss_cases))
        self.assertEqual(snap['hits'], 2)
        self.assertEqual(snap['bypasses'], 1)
        self.assertEqual(snap['misses'], 1)
        self.assertEqual(snap['inflight'], 0)
        self.assertEqual(snap['entries'], 1)
        snap_text = json.dumps(snap)
        for secret in ('static.invalid', '/bundle.css', 'scope-a', UPSTREAM):
            self.assertNotIn(secret, snap_text)

    def test_ttl_preserved_and_expiration_in_replay(self):
        cache = self.make_cache()
        self.warm_entry(cache, path='/timed.css', body=b'timed', max_age=60)
        entry = next(iter(cache._entries.values()))
        orig_ttl = (entry.stored_at, entry.expires_at, entry.initial_age, entry.max_age_limit)

        self.clock.advance(25.0)
        self.assertTrue(cache.enter_replay())
        self.assertEqual(
            (entry.stored_at, entry.expires_at, entry.initial_age, entry.max_age_limit),
            orig_ttl,
        )

        hit_25 = cache.begin_lookup(**_lookup_args(path='/timed.css'))
        self.assertEqual(hit_25.action, 'hit')
        self.assertIn(b'Age: 25\r\n', hit_25.response)

        self.clock.advance(34.0)  # t = 1059
        hit_59 = cache.begin_lookup(**_lookup_args(path='/timed.css'))
        self.assertEqual(hit_59.action, 'hit')
        self.assertIn(b'Age: 59\r\n', hit_59.response)

        self.clock.advance(1.0)  # t = 1060 -> expired
        expired_res = cache.begin_lookup(**_lookup_args(path='/timed.css'))
        self.assertEqual(expired_res, LookupResult('offline_miss'))
        snap = cache.snapshot()
        self.assertEqual(snap['entries'], 0)
        self.assertEqual(snap['expirations'], 1)
        self.assertEqual(snap['offline_misses'], 1)
        self.assertTrue(cache.replay_only)

    def test_access_and_policy_checks_before_and_after_replay(self):
        # 1) Denied admission before enter_replay clears cache and stays non-replay.
        state = {'admitted': True, 'version': 1}
        cache1 = self.make_cache(
            admission_check=lambda: state['admitted'],
            policy_version=lambda: state['version'],
        )
        self.warm_entry(cache1, path='/a.css')
        state['admitted'] = False
        self.assertFalse(cache1.enter_replay())
        self.assertFalse(cache1.replay_only)
        self.assertEqual(cache1.snapshot()['entries'], 0)

        # 2) Policy version drift before enter_replay clears cache and stays non-replay.
        state = {'admitted': True, 'version': 1}
        cache2 = self.make_cache(
            admission_check=lambda: state['admitted'],
            policy_version=lambda: state['version'],
        )
        self.warm_entry(cache2, path='/a.css')
        state['version'] = 2
        self.assertFalse(cache2.enter_replay())
        self.assertFalse(cache2.replay_only)
        self.assertEqual(cache2.snapshot()['entries'], 0)

        # 3) Exception in policy callback before enter_replay fails closed.
        def _boom():
            raise RuntimeError('policy error')

        cache3 = self.make_cache(admission_check=lambda: True)
        self.warm_entry(cache3, path='/a.css')
        cache3._admission_check = _boom
        self.assertFalse(cache3.enter_replay())
        self.assertFalse(cache3.replay_only)
        self.assertEqual(cache3.snapshot()['entries'], 0)

        # 4) After enter_replay: policy_stamp change invalidates and returns offline_miss while staying replay_only.
        cache4 = self.make_cache()
        self.warm_entry(cache4, path='/a.css', policy_stamp=('s1',))
        self.assertTrue(cache4.enter_replay())
        self.assertEqual(cache4.begin_lookup(**_lookup_args(path='/a.css', policy_stamp=('s2',))),
                         LookupResult('offline_miss'))
        self.assertEqual(cache4.snapshot()['entries'], 0)
        self.assertEqual(cache4.snapshot()['invalidations'], 1)
        self.assertEqual(cache4.snapshot()['offline_misses'], 1)
        self.assertTrue(cache4.replay_only)

        # 5) After enter_replay: admission_check False (or raising) or policy_version change invalidates
        #    and returns offline_miss, and replay_only remains True even if admission later recovers.
        state5 = {'admitted': True, 'version': 1}
        cache5 = self.make_cache(
            admission_check=lambda: state5['admitted'],
            policy_version=lambda: state5['version'],
        )
        self.warm_entry(cache5, path='/a.css')
        self.assertTrue(cache5.enter_replay())
        self.assertEqual(cache5.begin_lookup(**_lookup_args(path='/a.css')).action, 'hit')

        state5['version'] = 2
        self.assertEqual(cache5.begin_lookup(**_lookup_args(path='/a.css')), LookupResult('offline_miss'))
        self.assertEqual(cache5.snapshot()['entries'], 0)
        self.assertTrue(cache5.replay_only)

        # Re-warm is impossible; admission denial stays offline_miss and replay_only never resets.
        state5['admitted'] = False
        self.assertEqual(cache5.begin_lookup(**_lookup_args(path='/a.css')), LookupResult('offline_miss'))
        state5['admitted'] = True
        self.assertTrue(cache5.replay_only)
        self.assertEqual(cache5.begin_lookup(**_lookup_args(path='/a.css')), LookupResult('offline_miss'))

    def test_refuses_writes_and_capture_after_transition(self):
        cache = self.make_cache()
        self.warm_entry(cache, path='/initial.css', body=b'init')
        before_snap = cache.snapshot()
        self.assertTrue(cache.enter_replay())

        # Any lookup for a new path must not return leader/wait or create inflight.
        res = cache.begin_lookup(**_lookup_args(path='/new.css'))
        self.assertEqual(res, LookupResult('offline_miss'))
        self.assertEqual(cache.snapshot()['inflight'], 0)

        # Even if a CacheCapture existed or was constructed, inspect_head / feed / finish / _commit refuse to store.
        body = b'injected'
        head = _response_head(body, max_age=60)
        meta = cache.validate_response_head(
            200, head, 'css', request_time=self.clock(), response_time=self.clock(),
        )
        self.assertIsNotNone(meta)

        async def _attempt_writes():
            loop = asyncio.get_running_loop()
            dummy_key = (ORIGIN, '/new.css', 'scope-a')
            from proxy_workbench.http_asset_cache import _InFlight
            inflight = _InFlight(key=dummy_key, epoch=cache._policy_epoch, future=loop.create_future(), loop=loop)
            cap = CacheCapture(cache, dummy_key, cache._policy_epoch, 'css', inflight)
            cap.mark_request_sent()
            self.assertFalse(cap.inspect_head(200, head, UPSTREAM))
            cap.feed(body)
            self.assertFalse(cap.finish(lambda: ('scope-a', ('stamp-1',))))

            # Direct _commit in replay_only must also refuse without storing.
            inflight2 = _InFlight(key=dummy_key, epoch=cache._policy_epoch, future=loop.create_future(), loop=loop)
            self.assertFalse(cache._commit(dummy_key, cache._policy_epoch, meta, body, inflight2, ('stamp-1',)))
            self.assertIsNone(inflight2.future.result())

        asyncio.run(_attempt_writes())
        snap = cache.snapshot()
        self.assertEqual(snap['entries'], before_snap['entries'])
        self.assertEqual(snap['bytes'], before_snap['bytes'])
        self.assertEqual(snap['inflight'], 0)
        self.assertEqual(cache.begin_lookup(**_lookup_args(path='/new.css')), LookupResult('offline_miss'))

    def test_concurrent_enter_replay_race(self):
        cache = self.make_cache()
        self.warm_entry(cache, path='/race.css')
        n_threads = 8
        barrier = threading.Barrier(n_threads)
        results = []
        res_lock = threading.Lock()

        def worker():
            barrier.wait(timeout=5)
            ok = cache.enter_replay()
            with res_lock:
                results.append(ok)

        threads = [threading.Thread(target=worker) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
            self.assertFalse(t.is_alive())

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), n_threads - 1)
        self.assertTrue(cache.replay_only)

    def test_concurrent_enter_replay_vs_begin_lookup_miss_race(self):
        # Repeatedly race enter_replay() against a concurrent miss in begin_lookup().
        # Mutual exclusion invariant: never both (enter_replay() == True and lookup.action == 'leader').
        for _ in range(30):
            cache = self.make_cache()
            self.warm_entry(cache, path='/existing.css')
            barrier = threading.Barrier(2)
            outcome = {}

            def do_enter():
                barrier.wait(timeout=5)
                outcome['entered'] = cache.enter_replay()

            def do_miss():
                loop = asyncio.new_event_loop()
                try:
                    async def _run():
                        barrier.wait(timeout=5)
                        res = cache.begin_lookup(**_lookup_args(path='/miss.css'))
                        outcome['lookup'] = res
                    loop.run_until_complete(_run())
                finally:
                    loop.close()

            t1 = threading.Thread(target=do_enter)
            t2 = threading.Thread(target=do_miss)
            t1.start()
            t2.start()
            t1.join(timeout=5)
            t2.join(timeout=5)
            self.assertFalse(t1.is_alive() or t2.is_alive())

            entered = outcome['entered']
            lookup = outcome['lookup']
            if lookup.capture is not None:
                lookup.capture.abort()
            self.assertFalse(entered and lookup.action == 'leader')
            if entered:
                self.assertEqual(lookup.action, 'offline_miss')
                self.assertTrue(cache.replay_only)
            elif lookup.action == 'leader':
                self.assertFalse(cache.replay_only)
            else:
                self.fail(f'Unexpected outcome: entered={entered}, lookup={lookup}')
            self.assertEqual(cache.snapshot()['inflight'], 0)

    def test_concurrent_enter_replay_vs_invalidate_and_clear(self):
        for method_name in ('invalidate', 'clear'):
            for _ in range(20):
                cache = self.make_cache()
                self.warm_entry(cache, path='/item.css')
                barrier = threading.Barrier(2)
                outcome = {}

                def do_enter():
                    barrier.wait(timeout=5)
                    outcome['entered'] = cache.enter_replay()

                def do_reset():
                    barrier.wait(timeout=5)
                    getattr(cache, method_name)()

                t1 = threading.Thread(target=do_enter)
                t2 = threading.Thread(target=do_reset)
                t1.start()
                t2.start()
                t1.join(timeout=5)
                t2.join(timeout=5)
                self.assertFalse(t1.is_alive() or t2.is_alive())

                # Either reset ran before enter_replay (entered=False, replay_only=False)
                # or enter_replay ran first (entered=True, replay_only=True even after reset).
                self.assertEqual(cache.replay_only, outcome['entered'])
                self.assertEqual(cache.snapshot()['entries'], 0)
                self.assertEqual(cache.snapshot()['inflight'], 0)

    def test_concurrent_hits_and_offline_misses_in_replay(self):
        cache = self.make_cache()
        self.warm_entry(cache, path='/hot.css', body=b'hot-css')
        self.assertTrue(cache.enter_replay())

        n_threads = 6
        iters = 25
        barrier = threading.Barrier(n_threads)
        errors = []

        def worker(idx):
            try:
                barrier.wait(timeout=5)
                for step in range(iters):
                    if (idx + step) % 2 == 0:
                        res = cache.begin_lookup(**_lookup_args(path='/hot.css'))
                        if res.action != 'hit' or not res.response.endswith(b'hot-css'):
                            errors.append(f'unexpected hit result: {res}')
                    else:
                        res = cache.begin_lookup(**_lookup_args(path=f'/miss-{idx}-{step}.css'))
                        if res != LookupResult('offline_miss'):
                            errors.append(f'unexpected miss result: {res}')
            except Exception as exc:
                errors.append(repr(exc))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
            self.assertFalse(t.is_alive())

        self.assertEqual(errors, [])
        snap = cache.snapshot()
        self.assertEqual(snap['hits'] + snap['offline_misses'], n_threads * iters)
        self.assertEqual(snap['hits'], (n_threads * iters) // 2)
        self.assertEqual(snap['offline_misses'], (n_threads * iters) // 2)
        self.assertEqual(snap['inflight'], 0)
        self.assertTrue(snap['replay_only'])


if __name__ == '__main__':
    unittest.main()
