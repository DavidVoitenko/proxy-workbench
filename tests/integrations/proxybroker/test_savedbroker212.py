"""Existing ProxyBroker scripts can match any protocol from one saved check."""
import asyncio
import json
from pathlib import Path
import sys
import unittest

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker_match185 as fixtures


EXAMPLE = Path(__file__).resolve().parents[3] / 'examples' / 'proxybroker' / 'queue_app.py'
SCRIPT = """import asyncio
from proxybroker import Broker
from proxybroker.proxy import Proxy

async def show(queue):
    while True:
        item = await queue.get()
        queue.task_done()
        if item is None:
            break
        assert isinstance(item, Proxy)
        if ('HTTPS' in item.types and item.is_working and item.error_rate == 0
                and item.avg_resp_time is not None and item.avg_resp_time <= .099):
            print(item.host, item.geo.code, sorted(item.types))

queue = asyncio.Queue(maxsize=1)
broker = Broker(queue)
loop = asyncio.get_event_loop()
loop.run_until_complete(asyncio.gather(
    broker.find(types=['HTTPS', ('HTTP', None)], countries=['DE'], limit=10),
    show(queue)))
loop.run_until_complete(queue.join())
"""


class VerifiedQueue(unittest.TestCase):
    add = fixtures.StrictTypes.add
    cli = fixtures.StrictTypes.cli

    def setUp(self):
        # Same admitted HTTP, tunnel and SOCKS5 samples as the strict command.
        fixtures.StrictTypes.setUp(self)
        self.add(9)
        self.add(10)
        self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.samples[0].headers_sent') "
                          "WHERE proxy='http://192.0.2.9:8080'")
        self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.samples') "
                          "WHERE proxy='http://192.0.2.10:8080'")
        self.conn.commit()

    def scope(self, **options):
        return proxybroker.local_proxybroker(source=self.source, confirm_owner=True, verified_types=True, **options)

    def test_existing_queue_example_and_legacy_consumer_without_rewriting(self):
        output = self.cli('run', '--verified-types', str(EXAMPLE))
        self.assertEqual(output.splitlines(), ['192.0.2.1 8080 DE', '192.0.2.2 8080 NL',
                                               '192.0.2.3 8080 DE', '192.0.2.9 8080 DE'])
        script = self.home / 'consumer.py'
        script.write_text(SCRIPT, encoding='ascii')
        self.assertEqual(self.cli('run', str(script)), "192.0.2.4 DE ['HTTPS']\n")
        self.assertEqual(self.cli('run', '--verified-types', str(script)).splitlines(),
                         ["192.0.2.1 DE ['HTTP', 'HTTPS']", "192.0.2.9 DE ['HTTPS']"])
        self.assertEqual(script.read_text(), SCRIPT)
        self.assertNotIn('proxybroker', sys.modules)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_typed_hints_at_both_boundaries_and_strict_intersection(self):
        async def run():
            first = ('192.0.2.1', 8080)
            second = ('192.0.2.2', 8080)
            third = ('192.0.2.3', 8080)
            both = ['HTTP', 'HTTPS']
            launch = [(*first, ['HTTPS']), (*second, both), third]
            with self.scope(data=launch):
                from proxybroker import Broker
                b = Broker()
                split = [(*first, ['HTTP']), (*second, ['HTTP']), (*second, ['HTTPS']), (*third, ['HTTPS'])]
                await b.find(both, split)
                self.assertEqual(b.queue.get_nowait().types, dict.fromkeys(both))
                self.assertIsNone(b.queue.get_nowait())
                await b.find(both, split, strict=True)
                self.assertIsNone(b.queue.get_nowait())
                await b.find(both, launch, strict=True)
                self.assertEqual(b.queue.get_nowait().host, second[0])
                self.assertIsNone(b.queue.get_nowait())
                await b.find(both, ['https://192.0.2.1:8080'])
                self.assertIsNone(b.queue.get_nowait())
                await b.grab(['DE'], 1)
                item = b.queue.get_nowait()
                self.assertEqual((item.host, item.types), (first[0], {'HTTPS': None}))
                self.assertIsNone(b.queue.get_nowait())
        asyncio.run(run())

    def test_ordered_output_and_stream_recheck_measurement(self):
        async def run():
            output = self.home / 'checked.json'
            with self.scope(max_latency_ms=98):
                from proxybroker import Broker
                b = Broker()
                await b.find(types=['HTTPS', 'SOCKS5'], outfile=output, format='json', sort='speed')
                rows = [b.queue.get_nowait() for _ in range(3)]
                self.assertIsNone(b.queue.get_nowait())
                self.assertEqual([(i.host, i.types) for i in rows],
                                 [('192.0.2.9', {'HTTPS': None}), ('192.0.2.5', {'SOCKS5': None}),
                                  ('192.0.2.2', {'HTTPS': None})])
                self.assertEqual(json.loads(output.read_text()), [i.as_json() for i in rows])
                self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.samples[1].wire') "
                                  "WHERE proxy='http://192.0.2.9:8080'")
                self.add(11)
                await b.find(types='HTTPS', countries='DE')
                self.assertIsNone(b.queue.get_nowait())
        asyncio.run(run())

    def test_refuse_unsupported_sources_filters_and_checks(self):
        for options in (dict(file=self.home / 'fresh.json', verified_types=True),
                        dict(app=object(), port=8080, verified_types=True), dict(source=self.source, verified_types=1)):
            with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                with proxybroker.local_proxybroker(confirm_owner=True, **options):
                    self.fail('unexpected import')

        async def run():
            with self.scope() as module:
                b = module.Broker()
                for bad in (dict(types=['SOCKS5H', 'HTTPS']), dict(types=[('HTTP', 'High')]),
                            dict(post=True), dict(strict=True), dict(data=[('192.0.2.1', 8080, ['SOCKS5H'])])):
                    with self.assertRaisesRegex(module.BrokerError, '^(unsupported_mode|invalid_filter)$'):
                        await b.find(**bad)
                    self.assertIsNone(b.queue.get_nowait())
                    self.assertTrue(b.queue.empty())
        asyncio.run(run())
