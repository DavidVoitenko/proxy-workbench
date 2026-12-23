"""A list of this project from a mirror counts only with our signature, also when the network has cut it."""
import asyncio
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.nodes import public_nodes, signed_list  # noqa: E402

SECRET = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
PUBLIC = SECRET.public_key().public_bytes_raw().hex()
BODY = ''.join(f'trojan://word@server{n}.example:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20{n}%20ms\n' for n in range(1, 121)).encode()
SIGNED = signed_list.head('fresh.txt', BODY, '2026-12-23T18:00:00Z', SECRET.sign) + BODY
MIRROR = 'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt'


class SignedList(unittest.TestCase):
    def test_the_phone_reads_the_same_file(self):
        shared = ROOT / 'native/android-vpn/engine/testdata/signed_list.txt'
        self.assertEqual(shared.read_bytes(), SIGNED)

    def test_whole_and_cut_lists(self):
        def sure(raw, path='fresh.txt', keys=(PUBLIC,)):
            return signed_list.proved(path, raw, keys)
        self.assertEqual(sure(SIGNED), BODY)
        half = sure(SIGNED[:len(SIGNED) * 2 // 3])
        self.assertTrue(BODY.startswith(half))
        self.assertIn(half.count(b'\n'), (50, 100))
        self.assertEqual(sure(SIGNED[:SIGNED.index(b'\n') + 900]), b'')
        for name, raw in {
            'no signature': BODY,
            'nothing': b'',
            'a server of somebody else': SIGNED.replace(b'server7.example', b'serverX.example'),
            'another time': SIGNED.replace(b'18:00:00Z', b'19:00:00Z', 1),
            'more servers behind ours': SIGNED + BODY[:600] * 9,
            'half of the first line': SIGNED[:80],
        }.items():
            with self.subTest(name):
                self.assertIsNone(sure(raw))
        self.assertIsNone(sure(SIGNED, 'servers/DE.txt'))       # one list cannot stand for another
        self.assertIsNone(sure(SIGNED, keys=signed_list.KEYS))

    def test_which_addresses_have_to_prove_themselves(self):
        for url in public_nodes._expanded_mirrors((public_nodes.FRESH.url, *public_nodes.FRESH.mirrors)):
            with self.subTest(url):
                self.assertEqual(signed_list.path_of(url), None if url == public_nodes.FRESH_URL else 'fresh.txt')
        country = public_nodes.fresh_country('de')
        self.assertEqual([signed_list.path_of(url) for url in country.mirrors], ['servers/DE.txt'] * 2)
        self.assertIsNone(signed_list.path_of('https://cdn.jsdelivr.net/gh/other/lists@main/fresh.txt'))
        self.assertIsNone(signed_list.path_of(MIRROR.replace('fresh.txt', 'proxies.txt')))

    def test_a_forged_mirror_loses_to_the_next_one(self):
        source = public_nodes.Source('ours', public_nodes.FRESH_URL, 'links', 'https://github.com/DavidVoitenko/proxy-workbench', '2026-12-23', mirrors=(MIRROR,))
        forged = b'trojan://word@forged.example:443\n'

        async def fetch(url):
            if url == public_nodes.FRESH_URL:
                raise public_nodes.UnblockError('source_timeout')
            return SIGNED if 'gcore' in url else forged

        with mock.patch.object(signed_list, 'KEYS', (PUBLIC,)), mock.patch.object(signed_list.proved, '__defaults__', ((PUBLIC,),)):
            result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=(source,)))
        self.assertEqual(len(result.nodes), 120)
        self.assertNotIn('forged.example', {node.options['server'] for node in result.nodes})


if __name__ == '__main__':
    unittest.main()
