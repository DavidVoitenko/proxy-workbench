"""Offline publication, release and refresh of the first public servers."""
from __future__ import annotations

import asyncio
import contextlib
import datetime
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.unblock.nodes import links, opens, public_nodes, reliable, seed, signed_list
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service import countries
from tests.unblock.nodes.test_android_seeds import seeds as android
from tests.unblock.nodes.test_fresh_quality import _load, fresh_sign

packed = _load('packaging_seed_servers', 'packaging/seed_servers.py')


def node(i, country='NL', kind='trojan', **extra):
    return Node.build(dict(type=kind, server=f'45.{i // 250 + 1}.{i % 250}.3', port=443,
                           password=f'example-{i}', **extra), f'{country} example {i}', 'public')


def stamp(seconds=0):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=seconds)).strftime('%Y-%m-%dT%H:%M:%SZ')


class Publication(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.folder / reliable.NAME
        self.signer = Ed25519PrivateKey.generate()
        self.enterContext(mock.patch.object(signed_list, 'KEYS', (self.signer.public_key().public_bytes_raw().hex(),)))
        self.enterContext(mock.patch.object(seed, 'PATH', self.folder / 'seed_servers.json'))
        seed._data.cache_clear()
        self.addCleanup(seed._data.cache_clear)

    def publication(self, nodes, seconds=0, *, name=reliable.NAME):
        body = fresh_sign.RENEW + ''.join(links.to_link(n) + '\n' for n in nodes).encode()
        return signed_list.head(name, body, stamp(seconds), self.signer.sign) + body

    def test_real_publisher_at_limit_and_republishing_does_not_make_old_probes_new(self):
        nodes = [node(i) for i in range(reliable.MAX_NODES)]
        self.path.write_text(''.join(links.to_link(n) + '\n' for n in nodes), encoding='utf-8')
        checked = stamp(-3600)
        fresh_sign.sign_lists(self.folder, self.signer, checked)
        raw = self.path.read_bytes()
        self.assertEqual(reliable.verified(raw).nodes, tuple(nodes))
        fresh_sign.sign_lists(self.folder, self.signer, stamp())
        self.assertEqual(reliable.verified(self.path.read_bytes()).stamp, checked)
        self.assertIsNone(reliable.verified(raw, now=opens.parse_utc(checked) + signed_list.FRESH))
        self.assertIsNone(reliable.verified(self.publication(nodes + [node(101)])))

    def test_only_a_whole_signed_fresh_file_for_this_path(self):
        raw = self.publication([node(i) for i in range(55)])
        prefix = b''.join(raw.splitlines(keepends=True)[:51])
        self.assertTrue(signed_list.proved(reliable.NAME, prefix, signed_list.KEYS))
        cut = public_nodes.Fetched(raw)
        cut.cut = True
        for bad in (cut, prefix, raw[:-2], raw.partition(b'\n')[2], raw + b'junk',
                    self.publication([node(1)], name='fresh.txt'), self.publication([node(1)], -signed_list.FRESH),
                    self.publication([node(1)], opens.FUTURE_SKEW_SECONDS + 100), b'x' * (reliable.MAX_BYTES + 1), {}):
            self.assertIsNone(reliable.verified(bad))

    def test_signing_does_not_override_public_node_safety(self):
        raw = self.publication([node(0), node(1).replace(server='127.0.0.1'), node(2, **{'skip-cert-verify': True})])
        self.assertEqual(reliable.verified(raw).nodes, (node(0),))
        self.assertEqual(reliable.verified(raw).nodes[0].source, 'public')

    def test_release_and_signed_updates_check_secondary_tls_settings(self):
        plugin = node(1, kind='ss', cipher='aes-128-gcm', plugin='v2ray-plugin',
                      **{'plugin-opts': {'mode': 'websocket', 'host': 'test.example', 'tls': True, 'skip-cert-verify': True}})
        unchecked = Node.build(dict(type='tuic', server='45.12.2.3', port=443, token='example',
                                    **{'disable-sni': True}), 'test', 'public')
        candidates = [node(0), plugin, unchecked]
        self.assertEqual(reliable.verified(self.publication(candidates)).nodes, (node(0),))
        packed.write(packed.build({'barabama': candidates}), seed.PATH)
        self.assertEqual(seed.nodes(), [node(0)])

    def test_age_check_applies_the_package_reader_limits(self):
        path = seed.PATH
        args = ['--age', '--out', str(path), '--least', '1']
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            packed.write(packed.build({'barabama': [node(1)]}), path)
            self.assertEqual(packed.main(args), 0)
            path.write_bytes(b' ' * seed.MAX_BYTES + path.read_bytes())
            self.assertEqual(packed.main(args), 1)
            for value in ([], {'date': False}, {'schema': True, 'date': stamp()[:10], 'nodes': [{}], 'tested': True}):
                path.write_text(json.dumps(value), 'utf-8')
                self.assertEqual(packed.main(args), 1)

    def test_release_uses_only_licensed_matching_entries_that_passed_its_check(self):
        dead, unknown, good = node(1), node(2), node(290, 'JP').replace(port=8443)
        found = {'barabama': [node(i) for i in range(3, 289)] + [dead, good.replace(name='Advert')]}
        raw = self.publication([unknown, dead, good])
        fetch = mock.AsyncMock(return_value=raw)
        with (mock.patch.object(packed, '_collect', mock.AsyncMock(return_value=found)),
              mock.patch.object(public_nodes, 'fetcher', return_value=fetch),
              mock.patch.object(packed, '_alive', lambda nodes, seconds: [n for n in nodes if n != dead]),
              contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())):
            self.assertEqual(packed.main(['--check-alive', '--out', str(seed.PATH)]), 0)
        # The ages of the servers and the signed short list. Here the first one is broken, and the release goes on.
        self.assertEqual([call.args[0] for call in fetch.await_args_list],
                         [public_nodes.FRESH.url.removesuffix('fresh.txt') + name for name in ('life.json', reliable.NAME)])
        self.assertEqual(len(seed.nodes()), packed.SERVERS)
        self.assertNotIn(dead, seed.nodes())
        self.assertNotIn(unknown, seed.nodes())
        self.assertEqual(seed.shortlist().nodes, (good,))
        self.assertEqual(countries.from_title(seed.shortlist().nodes[0].name), 'JP')
        self.assertNotIn('Advert', seed.PATH.read_text('utf-8'))
        with mock.patch.object(reliable.time, 'time', return_value=opens.parse_utc(seed.shortlist().stamp) + signed_list.FRESH):
            self.assertIsNone(seed.shortlist())
            self.assertEqual(len(seed.nodes()), packed.SERVERS)

    def test_android_keeps_its_own_licences_and_probe_results(self):
        source = next(s for s in public_nodes.catalog() if s.id == 'barabama')
        first, second, dead = node(1), node(2).replace(port=8443), node(3)
        short = reliable.verified(self.publication([node(4), dead, second]))
        with (mock.patch.object(seed, 'shortlist', return_value=short),
              mock.patch.object(android, 'tested', return_value=[first, second])):
            result = android.document({source: [first, second, dead]}, engine='mock')
        self.assertEqual([row['server'] for row in result['open']], [second.server, first.server])

    def test_both_release_builders_reserve_places_before_truncating_the_mix(self):
        ranked = [node(i) for i in range(3)]
        others = [node(i, kind='hysteria2') for i in range(40, 48)]
        priority = {item.key: at for at, item in enumerate(ranked)}
        for builder in (packed, android):
            with self.subTest(builder=builder.__name__):
                result = builder.choose([*others, *ranked], 4, priority)
                self.assertEqual(result, [ranked[0], others[0], *ranked[1:]])

    def test_older_release_without_ranking_and_invalid_metadata(self):
        body = packed.build({'barabama': [node(1)]})
        for meta in (None, 42, {'checked_at': stamp(), 'servers': []},
                     {'checked_at': stamp(), 'servers': {node(1).key[:16]: 'bad'}},
                     {'checked_at': stamp(), 'servers': {node(2).key[:16]: 'US'}}):
            seed.PATH.write_text(json.dumps({**body, **({'reliable': meta} if meta is not None else {})}), 'utf-8')
            seed._data.cache_clear()
            self.assertIsNone(seed.shortlist())
            self.assertEqual(seed.nodes(), [node(1)])
        seed.PATH.write_bytes(b' ' * seed.MAX_BYTES + b'{}')
        seed._data.cache_clear()
        self.assertFalse(seed.nodes())

    def test_cache_survives_tampering_rollback_and_loss_of_consent(self):
        older, new = self.publication([node(1)], -60), self.publication([node(2)])
        bundled = reliable.verified(self.publication([node(3)], -30))
        packed.write(packed.build({'barabama': [node(3)]}, shortlist=bundled), seed.PATH)
        self.path.write_bytes(older)
        self.assertEqual(reliable.current(self.folder).nodes, bundled.nodes)
        fetch = mock.AsyncMock(side_effect=[b'unsigned', older, new])
        asyncio.run(reliable.refresh(self.folder, fetch, lambda: True))
        self.assertEqual(fetch.await_count, 3)
        self.assertEqual(reliable.current(self.folder).nodes, (node(2),))
        if os.name == 'posix':
            self.assertEqual(self.path.stat().st_mode & 0o077, 0)
        for response in (older, b'broken', UnblockError('source_unreachable')):
            fetch = mock.AsyncMock(side_effect=response) if isinstance(response, Exception) else mock.AsyncMock(return_value=response)
            asyncio.run(reliable.refresh(self.folder, fetch, lambda: True))
            self.assertEqual(self.path.read_bytes(), new)
        self.path.write_bytes(new[:-1])
        self.assertEqual(reliable.current(self.folder).nodes, bundled.nodes)
        allowed = True

        async def revoked(url):
            nonlocal allowed
            allowed = False
            return new
        asyncio.run(reliable.refresh(self.folder, revoked, lambda: allowed))
        self.assertEqual(self.path.read_bytes(), new[:-1])

    def test_expired_cache_does_not_outlive_a_long_session(self):
        self.path.write_bytes(self.publication([node(4)]))
        now = opens.parse_utc(reliable.current(self.folder).stamp)
        with mock.patch.object(reliable.time, 'time', return_value=now + signed_list.FRESH):
            self.assertIsNone(reliable.current(self.folder))

    def test_cancel_during_download_leaves_no_writer(self):
        async def run():
            started, finished = asyncio.Event(), asyncio.Event()

            async def waiting(url):
                started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    finished.set()
            task = asyncio.create_task(reliable.refresh(self.folder, waiting, lambda: True))
            await asyncio.wait_for(started.wait(), 5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(finished.is_set())
            self.assertFalse(list(self.folder.iterdir()))
        asyncio.run(run())

    def test_nearby_owners_and_protocols_within_the_robot_order(self):
        home = node(1, 'NL')
        same_owner = node(2, 'NL', 'hysteria2')
        far = node(251, 'JP')
        near = node(501, 'DE', 'hysteria2')
        tail = [node(i * 250 + 1, 'JP') for i in range(3, 20)]
        ranked = [home, far, near, *tail[:5], same_owner, *tail[5:]]
        wave = reliable.first(ranked, 'NL', 11)
        self.assertEqual(len(wave), reliable.WAVE)
        self.assertEqual(wave[:2], [home, near])
        self.assertNotIn(same_owner, wave)
        self.assertEqual(len({n.server.split('.')[1] for n in wave}), len(wave))
        self.assertEqual(wave, reliable.first(ranked, 'NL', 11))
        self.assertNotEqual(wave, reliable.first(ranked, 'NL', 15))


if __name__ == '__main__':
    unittest.main()
