# SPDX-License-Identifier: GPL-3.0-only
"""The servers that come with the Android app: native/android-vpn/release/seeds.py. No network."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

from proxy_workbench.unblock.nodes import public_nodes
from proxy_workbench.unblock.nodes.model import UnblockError

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('android_seeds', ROOT / 'native/android-vpn/release/seeds.py')
seeds = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(seeds)

UUID = '11111111-1111-4111-8111-111111111111'


def text(source):
    """A small list of its own for every source."""
    at = [item.id for item in public_nodes.catalog()].index(source.id) + 1
    rows = [f'trojan://x@23.{at}.{n // 8}.{n % 8 + 1}:{443 if n % 2 else 8443}?sni=a.example#%F0%9F%87%A9%F0%9F%87%AA%20Join%20our%20channel%20{n}' for n in range(80)]
    rows += [f'hysteria2://x@45.{at}.{n}.1:443?sni=a.example#udp{n}' for n in range(40)]
    rows += [f'hysteria://41.{at}.{n}.1:443?peer=a.example&auth=x&upmbps=10&downmbps=10#old' for n in range(5)]
    rows += [f'vless://{UUID}@51.{at}.{n}.1:443?security=tls&type=ws&path=/x&sni=a.example#ws' for n in range(40)]
    return '\n'.join([*rows, 'socks5://9.9.9.9:1080', 'trojan://x@192.168.1.1:443#home']).encode()


class Seeds(unittest.TestCase):
    def build(self, fetch, *more):
        with tempfile.TemporaryDirectory() as work, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            target = Path(work, 'seeds.json')
            seeds.main([str(target), *more], fetch)
            return json.loads(target.read_text(encoding='ascii'))

    def fetch(self, asked=None):
        known = {url: source for source in public_nodes.catalog() for url in (source.url, *source.mirrors)}

        async def fetch(url):
            if asked is not None:
                asked.append(known[url].id)
            return text(known[url])
        return fetch

    def test_only_lists_that_allow_a_copy(self):
        asked = []
        found = self.build(self.fetch(asked))
        self.assertEqual(set(asked), set(seeds.LICENCES))
        self.assertLessEqual(set(seeds.LICENCES), {source.id for source in public_nodes.catalog()})
        self.assertEqual({row['id'] for row in found['sources']}, set(seeds.LICENCES))
        self.assertEqual({name for name, licence in seeds.LICENCES.items() if licence == 'MIT'}, set(seeds.OWNERS))
        self.assertTrue(all(row.get('copyright') for row in found['sources'] if row['licence'] == 'MIT'))
        self.assertIn('this permission notice shall be included', found['notice'])
        self.assertTrue(all(row['homepage'].startswith('https://') and row['licence'] in ('MIT', 'GPL-3.0') for row in found['sources']))

    def test_mix(self):
        found = self.build(self.fetch())
        self.assertEqual((found['schema'], found['tested'], len(found['open'])), (1, False, seeds.OPEN))
        self.assertEqual({region: len(rows) for region, rows in found['limited'].items()}, {'ru': seeds.LIMITED})
        kinds = [row['type'] for row in found['open']]
        for kind in ('trojan', 'hysteria2', 'vless'):
            self.assertGreater(kinds.count(kind), 60)
        self.assertEqual(len(set(kinds[:3])), 3)                # the first tests of a phone see every kind
        places = [seeds.subnet(row['server']) for row in found['open']]
        self.assertLessEqual(max(map(places.count, places)), seeds.OF_SUBNET)
        self.assertNotIn('hysteria', kinds)                     # the app does not read this kind
        self.assertNotIn('192.168.1.1', [row['server'] for row in found['open']])
        self.assertFalse([row for row in found['open'] if 'channel' in row['name']])
        self.assertTrue([row for row in found['open'] if row['name'].startswith('\U0001F1E9\U0001F1EA trojan')])

    def test_servers_that_have_worked_for_days_come_first_also_from_the_end_of_a_long_list(self):
        # A package lasts for weeks. Of the servers known for a day 77 of 100 worked eight days later, of new ones 28.
        from proxy_workbench.unblock.nodes import links
        source = next(source for source in public_nodes.catalog() if source.id == 'barabama')
        old = [f'trojan://x@77.{n}.1.1:8443?sni=a.example#old{n}' for n in range(30)]
        long = '\n'.join([*(f'trojan://x@78.{n // 200}.{n % 200}.1:443?sni=a.example#new{n}' for n in range(seeds.OF_LIST + 100)), *old])
        now = int(time.time())
        entries = {links.parse_link(line).key[:16]: [50, now - 90 * 3600, 0] for line in old}
        # It missed the last check, so nobody knows whether it still works.
        entries[links.parse_link(long.splitlines()[0]).key[:16]] = [50, now - 90 * 3600, 1]

        async def fetch(url):
            if url.endswith('/life.json'):
                return json.dumps({'schema': 1, 'updated_at': '', 'entries': entries}).encode()
            if url in (source.url, *source.mirrors):
                return long.encode()
            raise UnblockError('source_not_found')
        found = self.build(fetch)['open']
        self.assertEqual({row['server'] for row in found[:30]}, {f'77.{n}.1.1' for n in range(30)})
        self.assertEqual(len(found), seeds.OPEN)

    @unittest.skipIf(os.name == 'nt', 'a script stands for the engine')
    def test_only_servers_that_answer(self):
        with tempfile.TemporaryDirectory() as work:
            engine = Path(work, 'engine')
            engine.write_text(f'#!{sys.executable}\nimport json, sys\nassert sys.argv[1:] == ["--alive"]\n'
                              'nodes = json.load(sys.stdin)\nprint(json.dumps([[n, 900 - n % 800] for n, row in enumerate(nodes) if row["type"] == "vless"]))\n')
            engine.chmod(0o700)
            found = self.build(self.fetch(), '--engine', str(engine))
            self.assertTrue(found['tested'])
            self.assertEqual({row['type'] for row in found['open']}, {'vless'})
            # Those for approved networks may be closed from abroad, so the silent ones only stand behind the others.
            limited = [row['type'] for row in found['limited']['ru']]
            self.assertEqual(len(limited), seeds.LIMITED)
            self.assertIn('trojan', limited)
            engine.write_text('#!/bin/sh\nexit 1\n')
            broken = self.build(self.fetch(), '--engine', str(engine))
            self.assertEqual((broken['tested'], len(broken['open'])), (False, seeds.OPEN))

    def test_release_goes_on_without_lists(self):
        async def closed(url):
            raise UnblockError('source_unreachable')
        for found in (self.build(closed), self.build(None, '--empty')):
            self.assertEqual((found['schema'], found['open'], found['limited'], found['sources']), (1, [], {}, []))


if __name__ == '__main__':
    unittest.main()
