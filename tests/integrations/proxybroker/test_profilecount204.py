"""Existing ProxyBroker consumers over a private measurement, with no network."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker_match185 as private


# A trusted, ordinary queue consumer. No Workbench imports or network clients.
SCRIPT = """import asyncio
from proxybroker import Broker, Proxy

async def report(queue):
    while True:
        p = await queue.get()
        if p is None:
            return
        assert isinstance(p, Proxy)
        if p.is_working and p.error_rate <= 0.4:
            print(p.host, p.port, p.geo.code, p.geo.name, sorted(p.types), p.priority)
            print(p.stat['requests'], sum(p.stat['errors'].values()), p.get_log())

q = asyncio.Queue(maxsize=1)
broker = Broker(q)
data = {('192.0.2.1', '8080', ('HTTP', 'HTTPS')), ('192.0.2.2', 8080, ('HTTP',)),
        ('192.0.2.3', 8080, ('HTTPS',)), ('192.0.2.6', 8080, ('HTTP', 'HTTPS'))}
loop = asyncio.get_event_loop()
loop.run_until_complete(asyncio.gather(
    broker.find(types=['HTTPS'], countries=['DE', 'NL'], strict=True, data=data, limit=10),
    report(q)))
loop.run_until_complete(asyncio.gather(broker.grab(countries=['NL'], limit=1), report(q)))
"""


class SavedChecks(unittest.TestCase):
    setUp = private.StrictTypes.setUp
    add = private.StrictTypes.add

    def test_existing_consumer_with_typed_addresses_and_saved_counts(self):
        self.conn.execute("""UPDATE results SET payload=json_set(payload,
            '$.requests',4,'$.successes',3,'$.reliability',0.75,'$.min_target_reliability',2.0/3,
            '$.samples[#]',json('{"ok":true,"ms":99,"target":0,"attempt":2}'),
            '$.samples[#]',json('{"ok":false,"ms":125,"target":0,"attempt":3,"error":"PRIVATE"}'))
            WHERE proxy='http://192.0.2.1:8080' AND profile_revision=2""")
        self.conn.commit()
        script = self.home / 'consumer.py'
        script.write_text(SCRIPT, encoding='ascii')
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', 'run', *self.options, script]
        result = subprocess.run(cmd, cwd=Path(__file__).resolve().parents[3], capture_output=True, timeout=15, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(result.stdout.splitlines(), [
            "192.0.2.1 8080 DE Germany ['HTTPS'] (0.25, 0.099)",
            "4 1 (('HTTP', 'passed', 0.099), ('HTTP', 'passed', 0.099), "
            "('HTTP', 'passed', 0.099), ('HTTP', 'failed', 0.125))",
            "192.0.2.2 8080 NL Netherlands ['HTTP'] (0.0, 0.098)",
            "2 0 (('HTTP', 'passed', 0.098), ('HTTP', 'passed', 0.098))"])
        self.assertEqual(script.read_text(), SCRIPT)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_selection_rechecks_counts_without_exposing_unverified_stats(self):
        async def run():
            opts = dict(source=self.source, confirm_owner=True)
            data = [('192.0.2.1', 8080, ('HTTP',))]
            with proxybroker.local_proxybroker(**opts) as module:
                broker = module.Broker()
                await broker.find(types=['HTTP', 'HTTPS'], strict=True, data=data)
                self.assertIsNone(broker.queue.get_nowait())
                await broker.grab(data=data)
                row = broker.queue.get_nowait()
                self.assertIsNone(broker.queue.get_nowait())
                row.stat['errors']['failed'] = 1
                self.assertEqual(row.error_rate, 0)
                self.assertEqual(row.stat['errors'], {})
                self.assertTrue(row.is_working)
                with patch.object(proxybroker.time, 'time', return_value=row.valid_until):
                    self.assertFalse(row.is_working)
                self.conn.execute("UPDATE results SET payload=json_set(payload,'$.successes',1) "
                                  "WHERE proxy='http://192.0.2.1:8080'")
                self.conn.commit()
                await broker.find(data=data)
                self.assertIsNone(broker.queue.get_nowait())
            broker = proxybroker.Broker(**opts)
            await broker.find(data=data, page_size=1)
            row = broker.queue.get_nowait()
            self.assertIsNone(row.stat)
            self.assertIsNone(row.error_rate)
            self.assertEqual(row.get_log(), ())
            self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(run())

    def test_file_hints_narrow_same_authority_and_unknowns_stay_unknown(self):
        file = self.home / 'fresh.json'
        file.write_text(json.dumps([dict(proxy=f'{s}://192.0.2.1:8080', country='ZZ', checked_at=self.now - 5,
                                         valid_until=self.now + 300, latency_ms=None, min_target_reliability=0.5)
                                    for s in ('https', 'http')]), encoding='ascii')

        async def run():
            with proxybroker.local_proxybroker(file=file, confirm_owner=True) as module:
                for broker in (module.Broker(), proxybroker.Broker(file=file)):
                    address = ('192.0.2.1', 8080, ('http',))
                    await broker.grab(data=[address], limit=1)
                    row = broker.queue.get_nowait()
                    self.assertEqual(row.scheme, 'http')
                    self.assertFalse(row.is_working)
                    self.assertIsNone(row.geo.name)
                    self.assertIsNone(row.stat)
                    self.assertEqual(row.priority, (None, None))
                    self.assertEqual(row.get_log(), ())
                    self.assertIsNone(broker.queue.get_nowait())
                    for bad in ((), 'HTTP', ('HTTP', 'CONNECT:25'), [('HTTP', 'High')], ('SOCKS4',)):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                            await broker.find(data=[address, ('192.0.2.2', 8080, bad)])
                        self.assertIsNone(broker.queue.get_nowait())
                        self.assertTrue(broker.queue.empty())
        asyncio.run(run())
