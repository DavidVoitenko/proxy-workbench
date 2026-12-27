"""Retry rules (disconnect, 407, 429, 403), free rotation, paid fallback and saved-traffic counter."""
import asyncio
import json
import time
from unittest import mock

from proxy_workbench.gateway.rotation import automatic as rotation
from proxy_workbench.gateway.rotation.automatic import Budget, FixedPool, Ledger, Policy
from proxy_workbench.gateway.rotation import settings as rotation_settings
from tests.gateway.rotation.test_rotation_gateway import RotationCase, reply


class RetryAndSavingsTests(RotationCase):
    async def test_custom_http_method_is_not_stored_in_paid_events(self):
        paid = await self.exit()
        gate = await self.gate([], Policy(tiers=('paid',), budget=Budget(requests=1)),
                               pools={'paid': FixedPool(self.home, [paid.url])})
        self.assertIn(b' 200 ', await self.ask(method=b'PRIVATE-CLIENT-MARKER'))
        self.assertEqual(gate.rotation.paid_events()[0]['method'], 'OTHER')
        await self.settled()

    async def test_late_dial_failure_does_not_refund_the_next_days_request(self):
        paid = await self.exit()
        gate = await self.gate([], Policy(tiers=('paid',), budget=Budget(requests=1)),
                               pools={'paid': FixedPool(self.home, [paid.url])})
        ledger = gate.rotation.ledger
        tomorrow = ledger.snapshot()['reset_at'] + 1

        async def late_failure(*args, **kwargs):
            ledger._clock = lambda: tomorrow
            ledger.record_saved(requests_count=1)
            self.assertTrue(ledger.take())
            raise ConnectionError

        attempt = gate.rotation.begin(gate, 'site.example', 80, method=b'GET')
        with mock.patch.object(gate, 'connect', late_failure), self.assertRaises(ConnectionError):
            await gate._connect_rotating('site.example', 80, attempt=attempt)
        self.assertTrue(ledger.snapshot()['exhausted'])
        self.assertFalse(ledger.take())

    def test_ambiguous_or_excessive_budget_files_keep_paid_tier_closed(self):
        for i, raw in enumerate((
                '{"day":100,"bytes":0,"requests":10,"requests":0}',
                '{"day":100,"bytes":0,"requests":0}' + ' ' * 65536,
                '[' * 2000 + ']' * 2000)):
            with self.subTest(case=i):
                path = self.home / f'budget-{i}.json'
                path.write_text(raw, encoding='utf-8')
                self.assertFalse(Ledger(Budget(requests=10), path, lambda: 100 * 86400).take())
                self.assertEqual(path.read_text(encoding='utf-8'), raw)

    async def test_default_gateway_does_not_retry_and_turning_off_restores_it(self):
        # Default (rotation off): single attempt returns 407 directly.
        bad, good = await self.exit(reply(407, b'auth')), await self.exit(reply(200, b'ok'))
        await self.gate([bad, good])
        with self.prefer(bad):
            self.assertEqual(await self.ask(), reply(407, b'auth'))
            self.assertEqual(self.used(bad, good), [1, 0])
        await self.settled()

        # Turned on: retries safe GET across another proxy.
        bad2, good2 = await self.exit(reply(407, b'auth')), await self.exit(reply(200, b'ok'))
        gate2 = await self.gate([bad2, good2], Policy(on_proxy_auth=True))
        with self.prefer(bad2):
            self.assertEqual(await self.ask(), reply(200, b'ok'))
            self.assertEqual(self.used(bad2, good2), [1, 1])
        await self.settled()

        # Turned off again: returns to exact single-attempt behavior.
        gate2.set_rotation(None)
        bad3, good3 = await self.exit(reply(407, b'auth')), await self.exit(reply(200, b'ok'))
        await self.gate([bad3, good3])
        with self.prefer(bad3):
            self.assertEqual(await self.ask(), reply(407, b'auth'))
            self.assertEqual(self.used(bad3, good3), [1, 0])
        await self.settled()

    async def test_get_and_head_retry_on_407_429_403_and_disconnect(self):
        for status in (407, 429, 403):
            for method in (b'GET', b'HEAD'):
                with self.subTest(status=status, method=method):
                    bad, good = await self.exit(reply(status, b'no' if method == b'GET' else b'')), await self.exit()
                    policy = Policy(on_proxy_auth=True, on_status=frozenset({403, 429, 503}))
                    gate = await self.gate([bad, good], policy)
                    with self.prefer(bad):
                        answer = await self.ask(method=method)
                    self.assertIn(b' 200 ', answer)
                    self.assertEqual(self.used(bad, good), [1, 1])
                    self.assertEqual(gate.rotation.snapshot()['refusals'], {f'status_{status}': 1})
                    await self.settled()

        dead, good = await self.dead_upstream('http'), await self.exit()
        gate = await self.gate([dead, good], Policy())
        with self.prefer(dead):
            self.assertIn(b' 200 ', await self.ask(b'GET'))
        self.assertEqual(gate.rotation.snapshot()['causes'], {'connect_error': 1})
        await self.settled()

    async def test_unsafe_methods_and_started_responses_are_never_retried(self):
        for method in (b'POST', b'PUT', b'DELETE'):
            with self.subTest(method=method):
                bad, good = await self.exit(reply(407, b'no')), await self.exit()
                await self.gate([bad, good], Policy(on_proxy_auth=True))
                with self.prefer(bad):
                    self.assertIn(b' 407 ', await self.ask(method=method, body=b'payload'))
                self.assertEqual(self.used(bad, good), [1, 0])
                await self.settled()

        # GET with body must not be repeated either.
        bad, good = await self.exit(reply(429, b'wait')), await self.exit()
        await self.gate([bad, good], Policy(on_proxy_auth=True))
        with self.prefer(bad):
            self.assertIn(b' 429 ', await self.ask(b'GET', body=b'q=1'))
        self.assertEqual(self.used(bad, good), [1, 0])

        # Once interim bytes (1xx) reached the client, no retry happens.
        async def interim(up, reader, writer):
            writer.write(b'HTTP/1.1 103 Early Hints\r\nLink: </s.css>\r\n\r\n')
            await writer.drain()
            writer.write(reply(407, b'late'))

        bad, good = await self.exit(interim), await self.exit()
        await self.gate([bad, good], Policy(on_proxy_auth=True))
        with self.prefer(bad):
            answer = await self.ask(b'GET')
        self.assertTrue(answer.startswith(b'HTTP/1.1 103 '))
        self.assertEqual(self.used(bad, good), [1, 0])
        await self.settled()

    async def test_free_rotating_address_changes_every_request(self):
        first, second = await self.exit(reply(200, b'one')), await self.exit(reply(200, b'two'))
        gate = await self.gate([first, second], Policy(tiers=('public',), interval_requests=1))
        answers = [await self.ask(), await self.ask()]
        self.assertEqual(sorted(self.used(first, second)), [1, 1])
        self.assertEqual(sorted(a.partition(b'\r\n\r\n')[2] for a in answers), [b'one', b'two'])
        self.assertEqual(gate.rotation.snapshot()['causes'], {'interval': 1})
        await self.settled()

    async def test_paid_fallback_and_saved_traffic_counter_with_privacy(self):
        free_good = await self.exit(reply(200, b'f' * 4000))
        paid = await self.exit(reply(200, b'p' * 2000))
        policy = Policy(tiers=('public', 'paid'), budget=Budget(megabytes=5, requests=10), on_proxy_auth=True)
        gate = await self.gate([free_good], policy, pools={'paid': FixedPool(self.home, [paid.url])})
        self.assertEqual(await self.ask(host=b'secret-host.example'), reply(200, b'f' * 4000))
        self.assertEqual(self.used(free_good, paid), [1, 0])
        snap = gate.rotation.snapshot()
        self.assertGreater(snap['savings']['free_bytes'], 4000)
        self.assertEqual(snap['savings']['free_requests'], 1)
        self.assertEqual(snap['savings']['paid_bytes'], 0)
        self.assertEqual(snap['savings']['paid_requests'], 0)
        self.assertEqual(snap['savings']['saved_ratio'], 1.0)
        self.assertEqual(gate.rotation.paid_events(), [])

        # Free fails -> escalates to paid and records a privacy-safe event.
        free_good.answer = reply(403, b'denied')
        self.assertEqual(await self.ask(host=b'secret-host.example'), reply(200, b'p' * 2000))
        self.assertEqual(self.used(paid), [1])
        snap = gate.rotation.snapshot()
        self.assertGreater(snap['savings']['paid_bytes'], 2000)
        self.assertEqual(snap['savings']['paid_requests'], 1)
        self.assertGreater(snap['savings']['saved_ratio'], 0.0)
        self.assertLess(snap['savings']['saved_ratio'], 1.0)
        events = gate.rotation.paid_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['cause'], 'status_403')
        self.assertEqual(events[0]['method'], 'GET')
        self.assertGreater(events[0]['bytes'], 2000)
        serialized = json.dumps([snap, events])
        self.assertNotIn('secret-host.example', serialized)
        self.assertNotIn(str(paid.port), serialized)

        # Restart keeps both paid and saved counters.
        saved_bytes_before = snap['savings']['free_bytes']
        saved_requests_before = snap['savings']['free_requests']
        await self.settled()
        await gate.shutdown(0)
        rotation._usages.clear()
        restarted = Ledger(Budget(megabytes=5, requests=10), self.home / rotation.LEDGER_FILE)
        reloaded = restarted.snapshot()
        self.assertEqual(reloaded['used_requests'], 1)
        self.assertEqual(reloaded['saved_requests'], saved_requests_before)
        self.assertEqual(reloaded['saved_bytes'], saved_bytes_before)

    async def test_legacy_ledger_without_saved_keys_loads_cleanly(self):
        path = self.home / rotation.LEDGER_FILE
        today = int(time.time()) // 86400
        path.write_text(json.dumps({'day': today, 'bytes': 123, 'requests': 2}), encoding='utf-8')
        rotation._usages.clear()
        snap = Ledger(Budget(megabytes=1, requests=5), path).snapshot()
        self.assertEqual(snap['used_bytes'], 123)
        self.assertEqual(snap['used_requests'], 2)
        self.assertEqual(snap['saved_bytes'], 0)
        self.assertEqual(snap['saved_requests'], 0)

    def test_settings_of_an_older_version_mean_the_same_as_before(self):
        """The answer 407 has a switch of its own, `on_proxy_auth`. Whoever turned on the retries earlier did not ask for it."""
        cleaned = rotation_settings.clean(dict(rotation_settings.DEFAULTS, enabled=True, on_refusal=True))
        policy = rotation_settings.policy(cleaned)
        self.assertEqual((sorted(policy.on_status), policy.on_proxy_auth), ([403, 429, 503], False))

    def test_free_savings_flush_preserves_paid_reservation_and_does_not_inflate_bytes(self):
        path = self.home / rotation.LEDGER_FILE
        rotation._usages.clear()
        ledger = Ledger(Budget(megabytes=5, requests=10), path)
        # Paid traffic reserved 500_000 bytes on disk while only 100 bytes were spent so far.
        self.assertTrue(ledger.take())
        ledger.charge(100)
        self.assertGreater(ledger._use.saved, 100)
        reserved_before = ledger._use.saved
        ledger.record_saved(bytes_count=rotation.LEDGER_STEP, requests_count=1)
        saved_doc = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(saved_doc['bytes'], reserved_before)
        self.assertEqual(ledger._use.saved, reserved_before)

        # On disk error, subsequent small free chunks do not retry os.replace every time.
        calls = 0

        def fail_replace(src, dst):
            nonlocal calls
            calls += 1
            raise OSError('disk full')

        with mock.patch('proxy_workbench.gateway.rotation.automatic.os.replace', side_effect=fail_replace):
            ledger.record_saved(bytes_count=rotation.LEDGER_STEP)
            ledger.record_saved(bytes_count=10)
            ledger.record_saved(bytes_count=10)
        self.assertEqual(calls, 1)
