"""Tests for open proxy list discovery and proposal-only workflow."""
from __future__ import annotations

import asyncio
import gzip
import httpx
import json
import os
from pathlib import Path
import socketserver
import tempfile
import threading
import unittest

from unittest import mock

from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.sources import discovery, polite


def _try_symlink(link: Path, target: Path) -> bool:
    try:
        link.symlink_to(target)
        return True
    except OSError as exc:
        if os.name == 'nt' and getattr(exc, 'winerror', None) == 1314:
            return False
        raise


class _ListServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        self.robots = b'User-agent: *\nDisallow: /deny.txt\n'
        self.lists = {
            '/open.txt': (200, {}, (
                b'# MIT License\n'
                b'http://198.51.100.1:8080\n'
                b'http://198.51.100.2:8080\n'
                b'http://198.51.100.3:8080\n'
            )),
            '/deny.txt': (200, {}, b'http://198.51.100.4:8080\n'),
            '/huge.txt': (200, {}, b'http://198.51.100.5:8080\n' * 200),
            '/retry.txt': (429, {'Retry-After': '60'}, b'too many'),
        }
        self.hits: list[str] = []
        super().__init__(('127.0.0.1', 0), self.Handler)

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            req = self.request.recv(4096).decode('latin-1', errors='replace')
            path = req.split(' ')[1] if ' ' in req else '/'
            self.server.hits.append(path)
            if path == '/robots.txt':
                status, headers, body = 200, {}, self.server.robots
            else:
                status, headers, body = self.server.lists.get(path, (404, {}, b''))
            extra = ''.join(f'{k}: {v}\r\n' for k, v in headers.items())
            self.request.sendall(
                f'HTTP/1.1 {status} OK\r\nContent-Length: {len(body)}\r\n{extra}Connection: close\r\n\r\n'.encode('latin-1')
                + body
            )


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = _ListServer()
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f'http://127.0.0.1:{self.server.server_address[1]}'

    def test_proposes_without_enabling_and_records_license_alive_forged(self):
        async def probe(proxy):
            if proxy.endswith('1:8080'):
                return {'alive': True, 'forged': False}
            if proxy.endswith('2:8080'):
                return {'alive': False, 'forged': True}
            return {'alive': False, 'forged': False}

        policy = polite.PolitePolicy(min_interval_s=0.0, respect_robots=True)
        found = asyncio.run(discovery.discover_candidates(
            self.home,
            [
                {'url': f'{self.base}/open.txt', 'name': 'Open Demo'},
                {'url': f'{self.base}/deny.txt', 'name': 'Blocked Demo'},
                {'url': f'{self.base}/huge.txt', 'name': 'Huge Demo'},
            ],
            sample_size=10,
            probe=probe,
            polite=policy,
            allow_private_sources=True,
            allow_private_endpoints=True,
            max_bytes=512,
            known_urls=set(),
        ))
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertEqual(item['license'], 'MIT')
        self.assertEqual(item['unique_candidates'], 3)
        self.assertEqual(item['sampled'], 3)
        self.assertEqual(item['alive'], 1)
        self.assertEqual(item['forged'], 1)
        self.assertEqual(item['status'], 'proposed')
        self.assertIs(item['enabled'], False)
        self.assertNotIn('/deny.txt', self.server.hits)
        self.assertFalse((self.home / 'sources.json').exists())

        proposals_file = self.home / discovery.PROPOSALS_FILE
        if os.name == 'posix':
            self.assertEqual(proposals_file.stat().st_mode & 0o777, 0o600)

        # Deduplicates against already-saved proposals and dismissed ones.
        again = asyncio.run(discovery.discover_candidates(
            self.home, [f'{self.base}/open.txt'], probe=probe, polite=policy,
            allow_private_sources=True, allow_private_endpoints=True, known_urls=set(),
        ))
        self.assertEqual(again, [])

        approved = discovery.approve_proposal(self.home, item['id'])
        self.assertEqual(approved['proposal']['status'], 'approved')
        self.assertIs(approved['source']['enabled'], False)
        self.assertEqual(len(discovery.list_proposals(self.home, status='approved')), 1)

        dismissed = discovery.dismiss_proposal(self.home, item['id'])
        self.assertEqual(dismissed['status'], 'dismissed')
        self.assertEqual(discovery.list_proposals(self.home, status='approved'), [])

    def test_blocks_private_url_by_default_and_skips_catalog_urls(self):
        policy = polite.PolitePolicy(min_interval_s=0.0, respect_robots=False)
        found = asyncio.run(discovery.discover_candidates(
            self.home,
            [f'{self.base}/open.txt'],
            polite=policy,
            allow_private_sources=False,
            known_urls=set(),
        ))
        self.assertEqual(found, [])
        self.assertEqual(self.server.hits, [])

        skipped = asyncio.run(discovery.discover_candidates(
            self.home,
            [f'{self.base}/open.txt'],
            polite=policy,
            allow_private_sources=True,
            known_urls={f'{self.base}/open.txt'},
        ))
        self.assertEqual(skipped, [])
        self.assertEqual(self.server.hits, [])

    def test_failed_fetch_does_not_discard_other_proposals(self):
        fetch = discovery._fetch_text

        async def interrupted(client, url, **kwargs):
            if url.endswith('/silent.txt'):
                raise httpx.ReadTimeout('no response')
            return await fetch(client, url, **kwargs)

        with mock.patch.object(discovery, '_fetch_text', interrupted):
            proposals = asyncio.run(discovery.discover_candidates(
                self.home, [self.base + '/open.txt', self.base + '/silent.txt'], sample_size=0,
                polite=polite.PolitePolicy(min_interval_s=0), allow_private_sources=True,
                allow_private_endpoints=True, known_urls=set(),
            ))
        self.assertEqual([item['url'] for item in proposals], [self.base + '/open.txt'])
        self.assertEqual(discovery.list_proposals(self.home), proposals)

    def test_compressed_source_uses_bounded_decoder(self):
        self.server.lists['/compressed'] = (200, {'Content-Encoding': 'gzip'}, gzip.compress(b'x' * 4096))
        with mock.patch.object(httpx.Response, 'aiter_bytes', side_effect=AssertionError('unbounded decoder')):
            result = asyncio.run(discovery.discover_candidates(
                self.home, [self.base + '/compressed'], sample_size=0, max_bytes=128,
                polite=polite.PolitePolicy(respect_robots=False), allow_private_sources=True, known_urls=set(),
            ))
        self.assertEqual(result, [])

    def test_bundled_sources_and_fallbacks_are_skipped_before_dns(self):
        catalog = discovery.catalog.load_bundled()
        feeds = {u for item in catalog['sources'] for u in item['data_urls'] + item['fallback_urls']}
        self.assertTrue(feeds)
        with mock.patch.object(discovery.source_http, '_validate_source_destination',
                               side_effect=AssertionError('catalog URL fetched twice')):
            self.assertEqual(asyncio.run(discovery.discover_candidates(self.home, feeds)), [])

    def test_discovery_does_not_probe_locally_denied_endpoints(self):
        (self.home / 'denylist.txt').write_text('198.51.100.0/24\n', encoding='utf-8')
        probe = mock.AsyncMock(return_value={'alive': True})
        items = asyncio.run(discovery.discover_candidates(
            self.home, [self.base + '/open.txt'], probe=probe, allow_private_sources=True,
            allow_private_endpoints=True, known_urls=set(),
        ))
        probe.assert_not_awaited()
        self.assertEqual(items[0]['sampled'], 0)

    def test_detect_license_returns_known_or_unknown(self):
        self.assertEqual(discovery.detect_license('SPDX-License-Identifier: Apache-2.0'), 'Apache-2.0')
        self.assertEqual(discovery.detect_license({'license': 'BSD-3-Clause'}), 'BSD-3-Clause')
        self.assertEqual(discovery.detect_license('no license header here'), 'unknown')

    def test_default_probe_passes_max_bytes_and_detects_forged_cert(self):
        async def fake_check_proxy(proxy, config, rate, own_ips=None):
            _ = config['max_bytes']
            if getattr(rate, 'cert_forgery_warn_only', False):
                return {'is_working': True, 'cert_check': 'forged',
                        'cert_warning': 'TLS_CERT_FORGED', 'warnings': ['TLS_CERT_FORGED']}
            return {'is_working': False, 'cert_check': 'forged', 'error': 'TLS_CERT_FORGED'}

        with mock.patch.object(engine, 'check_proxy', side_effect=fake_check_proxy):
            verdict = asyncio.run(discovery._default_probe('http://198.51.100.1:8080'))
        self.assertEqual(verdict, {'alive': False, 'forged': True})

    def test_load_proposals_rejects_broken_symlink_and_corrupt_json(self):
        path = self.home / discovery.PROPOSALS_FILE
        if _try_symlink(path, self.home / 'does-not-exist.json'):
            with self.assertRaises(ValueError) as ctx:
                discovery._load_proposals(self.home)
            self.assertEqual(str(ctx.exception), 'proposals_symlink')
            path.unlink()

            target = self.home / 'target.json'
            target.write_text('{"schema_version": 1, "proposals": []}', encoding='utf-8')
            if _try_symlink(path, target):
                real_open = os.open
                nofollow = getattr(os, 'O_NOFOLLOW', 0)
                with mock.patch.object(discovery.os, 'open', lambda p, flags, *args: real_open(p, flags & ~nofollow, *args)):
                    with self.assertRaises(ValueError) as ctx:
                        discovery._load_proposals(self.home)
                self.assertEqual(str(ctx.exception), 'proposals_symlink')
                path.unlink()

        path.write_text('{corrupt', encoding='utf-8')
        with self.assertRaises(ValueError):
            discovery._load_proposals(self.home)

    def test_save_proposals_uses_binary_flag_on_open(self):
        seen_flags = []
        real_open = os.open

        def spy_open(path, flags, *args):
            seen_flags.append(flags)
            return real_open(path, flags & ~0x8000 if not hasattr(os, 'O_BINARY') else flags, *args)

        with mock.patch.object(discovery.os, 'O_BINARY', 0x8000, create=True), \
                mock.patch.object(discovery.os, 'open', spy_open):
            discovery._save_proposals(self.home, [{'url': self.base + '/open.txt'}])
        write_flags = [f for f in seen_flags if f & os.O_CREAT]
        self.assertTrue(write_flags)
        self.assertTrue(all(f & 0x8000 for f in write_flags))

    def test_new_proposals_cannot_make_the_saved_list_unreadable(self):
        first = {'url': self.base + '/open.txt'}
        discovery._save_proposals(self.home, [first])
        with mock.patch.object(discovery, 'MAX_PROPOSALS_BYTES', 256):
            with self.assertRaisesRegex(ValueError, 'proposals_too_large'):
                discovery._save_proposals(self.home, [first, {'url': self.base + '/' + 'x' * 256}])
            self.assertEqual(discovery.list_proposals(self.home), [first])

    def test_concurrent_discovery_cannot_revert_an_approval(self):
        policy = polite.PolitePolicy(min_interval_s=0, respect_robots=False)
        opts = dict(polite=policy, allow_private_sources=True, allow_private_endpoints=True, known_urls=set())
        first, = asyncio.run(discovery.discover_candidates(
            self.home, [self.base + '/open.txt'], sample_size=0, **opts))

        async def approve_while_sampling(proxy):
            discovery.approve_proposal(self.home, first['id'])
            return {'alive': False}

        asyncio.run(discovery.discover_candidates(
            self.home, [self.base + '/huge.txt'], sample_size=1, probe=approve_while_sampling, **opts))
        items = discovery.list_proposals(self.home)
        self.assertEqual([item['status'] for item in items], ['approved', 'proposed'])

    def test_detect_license_avoids_gpl2_false_positive(self):
        self.assertNotEqual(
            discovery.detect_license('GNU General Public License v2; updated 3 days ago'),
            'GPL-3.0',
        )

    def test_probe_returning_none_does_not_abort_discovery(self):
        async def broken_probe(proxy):
            return None

        policy = polite.PolitePolicy(min_interval_s=0.0, respect_robots=False)
        found = asyncio.run(discovery.discover_candidates(
            self.home, [f'{self.base}/open.txt'], sample_size=1, probe=broken_probe,
            polite=policy, allow_private_sources=True, allow_private_endpoints=True,
            known_urls=set(),
        ))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['alive'], 0)
        self.assertEqual(found[0]['forged'], 0)


if __name__ == '__main__':
    unittest.main()
