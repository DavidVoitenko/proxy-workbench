"""A list of this project from a mirror counts only with our signature, also when the network has cut it."""
import asyncio
import base64
from pathlib import Path
import sys
import tempfile
import time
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

    def test_an_old_or_shortened_list_is_not_whole(self):
        made = 1798048800       # 2026-12-23T18:00:00Z
        half = signed_list.proved('fresh.txt', SIGNED[:len(SIGNED) * 2 // 3], (PUBLIC,))
        for name, sure, now, whole in (('new', BODY, made + 3600, True), ('a clock behind', BODY, made - 2 * 86400, True),
                                       ('last month', BODY, made + 30 * 86400, False), ('its beginning', half, made + 3600, False),
                                       ('nothing', b'', made + 3600, False)):
            with self.subTest(name):
                self.assertIs(signed_list.whole(SIGNED, sure, now), whole)

    def test_a_fresh_list_of_another_mirror_is_better_than_an_old_one(self):
        source = public_nodes.Source('ours', public_nodes.FRESH_URL, 'links', 'https://github.com/DavidVoitenko/proxy-workbench', '2026-12-23', mirrors=(MIRROR,))
        stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        body = b'trojan://word@today.example:443\n'
        fresh = signed_list.head('fresh.txt', body, stamp, SECRET.sign) + body
        old = signed_list.head('fresh.txt', BODY, '2026-01-01T00:00:00Z', SECRET.sign) + BODY

        async def fetch(url):
            if url == public_nodes.FRESH_URL:
                raise public_nodes.UnblockError('source_timeout')
            return fresh if 'gcore' in url and only_old is False else old

        for only_old, count in ((False, 1), (True, 120)):
            with self.subTest(only_old), mock.patch.object(signed_list.proved, '__defaults__', ((PUBLIC,),)):
                result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=(source,)))
                self.assertAlmostEqual(len(result.nodes), count, delta=only_old)    # the last line of a list that is not whole is left out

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
        # Signed now: three days after its date the shared sample is an old list, and an old list gives up its last line.
        ours = signed_list.head('fresh.txt', BODY, time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), SECRET.sign) + BODY

        async def fetch(url):
            if url == public_nodes.FRESH_URL:
                raise public_nodes.UnblockError('source_timeout')
            return ours if 'gcore' in url else forged

        with (mock.patch.object(signed_list, 'KEYS', (PUBLIC,)), mock.patch.object(signed_list.proved, '__defaults__', ((PUBLIC,),)),
              mock.patch.object(signed_list, 'time') as clock):
            clock.time.return_value = 1798048800 + 3600  # one hour after the shared Android fixture
            result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=(source,)))
        self.assertEqual(len(result.nodes), 120)
        self.assertNotIn('forged.example', {node.options['server'] for node in result.nodes})

    def test_the_last_server_of_a_proved_list_is_not_lost(self):
        # The list of a country with one server, from a mirror that forgot us. Its part is whole lines already.
        body = b'trojan://word@only-one.example:443\n'
        old = signed_list.head('servers/IS.txt', body, '2026-01-01T00:00:00Z', SECRET.sign) + body
        source = public_nodes.fresh_country('IS')

        async def fetch(url):
            if url == source.url:
                raise public_nodes.UnblockError('source_timeout')
            return old

        with mock.patch.object(signed_list.proved, '__defaults__', ((PUBLIC,),)):
            result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=(source,)))
        self.assertEqual([node.server for node in result.nodes], ['only-one.example'])
        self.assertEqual([report.code for report in result.reports], ['source_cut'])
        for raw, whole in ((b'a://b\nc://d\n', b'a://b\nc://d'), (b'a://b\nc://', b'a://b'), (b'a://', b''), (b' \n', b''),
                           (base64.b64encode(b'a://b\nc://d\n') + b'\n', b'a://b\nc://d'),
                           (base64.b64encode(b'a://b\nc://d\n')[:-5], b'a://b')):
            with self.subTest(raw=raw):
                self.assertEqual(public_nodes._whole(raw), whole)


if __name__ == '__main__':
    unittest.main()
