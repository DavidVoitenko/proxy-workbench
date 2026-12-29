"""Addresses that left the published list do not stay in the memory of the proxy port for ever."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import pool as gateway_pool
from tests.support.gateway_support import write_export


class DepartedAddresses(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(gateway_pool, 'DEPARTED_LIMIT', 40))

    def publish(self, turn, proxies):
        write_export(self.home, proxies, generation=f'.generation-{turn:08d}')

    def test_a_day_of_new_lists_keeps_a_bounded_memory(self):
        stays = 'http://192.0.2.1:8080'
        self.publish(0, [stays])
        pool = gateway_pool.Pool(self.home)
        pool.refresh()
        pool.ok(stays)
        pool.acquire('http://198.51.100.0:1')           # Still in use, although its list is long gone.
        pool.failed('http://198.51.100.0:1')
        last = []
        for turn in range(1, 60):
            last = [f'http://203.0.113.{n}:{8000 + turn}' for n in range(5)]
            self.publish(turn, [stays, *last])
            pool.refresh()
            for proxy in last:
                pool.outcome(proxy, 'handshake_failed', 'refused')
                pool.failed(proxy)
        for memory in (pool.usage, pool.health, pool.reasons, pool.resting):
            self.assertLessEqual(len(memory), 40 + 7)
        self.assertEqual(pool.report(stays)['ok'], 1)
        self.assertEqual(pool.report('http://198.51.100.0:1')['failed'], 1)
        for proxy in last:
            self.assertEqual(pool.report(proxy)['failed'], 2)
            self.assertGreater(pool.resting[proxy], 0)
        self.assertEqual(pool.report('http://203.0.113.0:8001')['failed'], 0, 'the oldest are forgotten first')

    def test_an_address_that_comes_back_soon_is_still_known(self):
        proxy = 'http://192.0.2.1:8080'
        self.publish(0, [proxy])
        pool = gateway_pool.Pool(self.home)
        pool.refresh()
        pool.failed(proxy)
        for turn, proxies in enumerate((['http://192.0.2.2:8080'], [proxy]), 1):
            self.publish(turn, proxies)
            pool.refresh()
        self.assertEqual(pool.report(proxy)['failed'], 1)


if __name__ == '__main__':
    unittest.main()
