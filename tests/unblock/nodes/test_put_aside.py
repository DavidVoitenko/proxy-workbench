"""Back from a version that does not know a locked list of servers. The key store is one in the memory."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.base import vault
from proxy_workbench.unblock.nodes.store import Store

UUID = '7d9c9c2e-3f0b-4f59-9d0c-4f2a5f0a1b2c'
URL = 'https://seller.invalid/sub/1?token=secret'


def link(number, name):
    return f'vless://{UUID}@203.0.113.{number}:443?security=tls&sni=www.example.com&type=tcp#{name}'


class PutAside(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.backend = vault.MemoryBackend()
        self.store = self.open()
        self.store.add_text(link(1, 'One') + '\n' + link(2, 'Two'))
        self.store.add_subscription(URL, name='Seller')
        self.store.enable(self.names()['Two'], enabled=False)
        vault.ProfileVault(self.data, backend=self.backend).enable()
        self.locked = self.store.path.read_bytes()
        self.assertTrue(vault.is_sealed(self.locked))

    def open(self, backend=None):
        return Store(self.data, vault=vault.ProfileVault(self.data, backend=backend or self.backend))

    def names(self, store=None):
        return {node.name: node.key for node in (store or self.store).nodes(enabled=None)}

    def old_version(self, *links):
        """What 4.5.0 does with such a file: see `Store.repair` there."""
        self.store.path.rename(self.store.folder / 'nodes.damaged-0011aabb.json')
        (self.data / vault.STATE_FILE).rename(self.data / 'state')      # It does not know the lock and writes a plain file.
        old = self.open()
        old.add_text('\n'.join(links) or link(9, 'Nine'))
        (self.data / 'state').rename(self.data / vault.STATE_FILE)

    def aside(self):
        return [path.name for path in self.store.folder.glob('nodes.damaged-*')]

    def test_the_servers_come_back_beside_those_of_the_old_version(self):
        self.old_version(link(3, 'Three'), link(1, 'One'))
        store = self.open()
        self.assertEqual(set(self.names(store)), {'Three', 'One'})
        self.assertFalse(store.repair())                                # Nothing was damaged, so nobody is told so.
        self.assertEqual(set(self.names(store)), {'One', 'Two', 'Three'})
        self.assertEqual({node.name for node in store.nodes()}, {'One', 'Three'})    # Two was switched off.
        self.assertEqual([row['name'] for row in store.subscriptions()], ['Seller'])
        self.assertEqual(self.aside(), [])
        self.assertTrue(vault.is_sealed(store.path.read_bytes()))       # And the list is locked as the person wanted.
        again = self.open()
        self.assertFalse(again.repair())
        self.assertEqual(set(self.names(again)), {'One', 'Two', 'Three'})

    def test_a_subscription_that_was_added_again_stays_one(self):
        self.old_version()
        plain = self.open()
        plain.add_subscription(URL)
        plain.repair()
        self.assertEqual(len(plain.subscriptions()), 1)

    def test_without_the_key_the_file_waits(self):
        self.old_version()
        other = self.open(vault.MemoryBackend())                        # The key store is locked, or another account.
        vault_state = (self.data / vault.STATE_FILE).read_bytes()
        other.path.write_bytes(json.dumps(dict(schema=1, salt='0' * 32, subscriptions=[], nodes=[], removed=[])).encode())
        other.repair()
        self.assertEqual(len(self.aside()), 1)
        self.assertEqual((self.data / vault.STATE_FILE).read_bytes(), vault_state)
        store = self.open()
        store.repair()
        self.assertEqual(set(self.names(store)), {'One', 'Two'})

    def test_a_file_that_is_really_damaged_stays_where_it_is(self):
        damaged = self.store.folder / 'nodes.damaged-00000000.json'
        damaged.write_bytes(b'{"nodes": [{"name": "half')
        broken = self.store.folder / 'nodes.damaged-11111111.json'
        broken.write_bytes(self.locked[:-20] + os.urandom(20))
        before = self.store.path.read_bytes()
        self.assertFalse(self.open().repair())
        self.assertEqual(sorted(self.aside()), [damaged.name, broken.name])
        self.assertEqual(self.store.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
