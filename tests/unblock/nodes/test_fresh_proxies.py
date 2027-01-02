# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_proxies.py, the updated workflow, and device integration."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import httpx

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import catalog as source_catalog
from proxy_workbench.web import app as gui
from tests.support.unix_text import setUpModule  # noqa: F401  unittest calls it

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_proxies = _load('fresh_proxies', 'packaging/fresh_proxies.py')
fresh_servers = _load('fresh_servers', 'packaging/fresh_servers.py')
proxy_lists = _load('android_proxy_lists', 'native/android-vpn/release/proxy_lists.py')

WORKFLOW = (ROOT / '.github/workflows/fresh-servers.yml').read_text(encoding='utf-8')
FRESH_URL = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt'
FRESH_MIRRORS = (
    'https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/proxies.txt',
    'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt',
)


def pub_ip(a: int, b: int, c: int = 1, d: int = 1) -> str:
    return f'{45 + a}.{b % 250}.{c % 250}.{max(1, d % 250)}'


class ParsingAndValidation(unittest.TestCase):
    def test_accepts_public_global_http_and_socks5_without_login(self):
        cases = [
            ('45.10.1.1:8080', 'http', ('45.10.1.1:8080', '45.10.1.1', 8080, 'http')),
            ('45.10.1.2:1080', '', ('45.10.1.2:1080', '45.10.1.2', 1080, '')),
            ('http://45.10.1.3:3128', '', ('45.10.1.3:3128', '45.10.1.3', 3128, 'http')),
            ('https://45.10.1.4:443', '', ('45.10.1.4:443', '45.10.1.4', 443, 'http')),
            ('socks5://45.10.1.5:1080', '', ('45.10.1.5:1080', '45.10.1.5', 1080, 'socks5')),
            ('socks5h://45.10.1.6:1080', '', ('45.10.1.6:1080', '45.10.1.6', 1080, 'socks5')),
            ('93.184.216.34:80', 'HTTP', ('93.184.216.34:80', '93.184.216.34', 80, 'http')),
        ]
        for raw, default_kind, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(fresh_proxies.parse_global_proxy(raw, default_kind), expected)

    def test_rejects_private_logins_socks4_ipv6_and_broken_strings(self):
        bad = [
            '', '   ', None, 123,
            '127.0.0.1:8080', '10.0.0.1:8080', '172.16.0.1:8080', '192.168.1.1:8080',
            '100.64.0.1:8080', '169.254.1.1:8080', '0.0.0.0:8080',
            '192.0.2.1:8080', '198.51.100.1:8080', '203.0.113.1:8080', '198.18.0.1:8080',
            '224.0.0.1:8080', '240.0.0.1:8080', '255.255.255.255:8080',
            'http://user:pass@45.10.1.1:8080', 'socks5://a:b@45.10.1.1:1080', 'user:pass@45.10.1.1:8080',
            'socks4://45.10.1.1:1080', 'socks4a://45.10.1.1:1080', 'ftp://45.10.1.1:21',
            '[2001:db8::1]:8080', 'http://[2606:4700:4700::1111]:80',
            'example.com:8080', '45.10.1.1:0', '45.10.1.1:65536', '45.10.1.1:abc',
            '45.10.1.1', '45.10.1.1:8080:extra', 'http://45.10.1.1:8080/path',
            'http://45.10.1.1:8080?a=1', 'http://45.10.1.1:8080#tag',
            'http://45.10.1.1:8080 junk',
        ]
        for raw in bad:
            with self.subTest(raw=raw):
                self.assertIsNone(fresh_proxies.parse_global_proxy(raw))
        self.assertIsNone(fresh_proxies.parse_global_proxy('45.10.1.1:1080', 'socks4'))
        self.assertIsNone(fresh_proxies.parse_global_proxy('45.10.1.1:1080', 'unknown'))


class SelectionAndFormat(unittest.TestCase):
    def test_order_candidates_dedups_spreads_ports_and_filters(self):
        items = [
            fresh_proxies.ProxyCandidate('127.0.0.1:8080', '127.0.0.1', 8080, ('http',), quick=True),
            fresh_proxies.ProxyCandidate('http://u:p@45.1.1.1:8080', '45.1.1.1', 8080, ('http',), quick=True),
            fresh_proxies.ProxyCandidate('45.1.1.2:1080', '45.1.1.2', 1080, ('socks4',), quick=True),
            fresh_proxies.ProxyCandidate('45.1.1.3:80', '45.1.1.3', 80, ('http',), country='DE', witnesses=1, quick=True),
            fresh_proxies.ProxyCandidate('45.1.1.3:80', '45.1.1.3', 80, ('socks5',), country='DE', witnesses=2, quick=False),
            fresh_proxies.ProxyCandidate('45.1.1.3:81', '45.1.1.3', 81, ('http',), witnesses=5, quick=True),
            fresh_proxies.ProxyCandidate('45.1.1.4:80', '45.1.1.4', 80, ('http',), witnesses=1, quick=False),
        ]
        ordered = fresh_proxies.order_proxy_candidates(items, limit=10)
        self.assertEqual([c.address for c in ordered], ['45.1.1.3:81', '45.1.1.4:80', '45.1.1.3:80'])
        self.assertEqual(ordered[2].kinds, ('http', 'socks5'))
        self.assertEqual(ordered[2].witnesses, 3)
        self.assertTrue(ordered[2].quick)
        self.assertEqual(ordered[2].country, 'DE')

    def test_select_proxies_limits_mixes_and_sorts_fastest_first_per_country(self):
        measured = []
        rare_codes = [c for c in sorted(fresh_servers.COUNTRY_NAMES) if c not in ('US', 'DE')][:40]
        for ci, code in enumerate(rare_codes):
            for j in range(2):
                ip = pub_ip(ci % 100, ci + 1, j + 1, 1)
                measured.append(fresh_proxies.MeasuredProxy(
                    kind='socks5' if j == 0 else 'http',
                    address=f'{ip}:1080',
                    ip=ip,
                    port=1080,
                    country=code,
                    delay=600 + j * 10,
                    exit_ip=ip,
                ))
        large_codes = [c for c in sorted(fresh_servers.COUNTRY_NAMES) if c not in rare_codes][:40]
        for ci, code in enumerate(large_codes):
            for j in range(35):  # 35 available per country -> capped at 30
                ip = pub_ip(40 + ci, j + 1, 1, 2)
                measured.append(fresh_proxies.MeasuredProxy(
                    kind='http' if j % 2 else 'socks5',
                    address=f'{ip}:8080',
                    ip=ip,
                    port=8080,
                    country=code,
                    delay=30 + j * 5,
                    exit_ip=ip,
                ))
        # Duplicate exit IP with slower delay should be dropped.
        dup_ip = pub_ip(40, 2, 1, 2)
        measured.append(fresh_proxies.MeasuredProxy(
            kind='http', address='45.250.250.1:9999', ip='45.250.250.1', port=9999,
            country=large_codes[0], delay=9999, exit_ip=dup_ip,
        ))
        chosen, counts = fresh_proxies.select_proxies(measured, per_country=30, total=1000)
        self.assertEqual(len(chosen), 1000)
        self.assertEqual(sum(counts.values()), 1000)
        for code in rare_codes:
            self.assertEqual(counts[code], 2, f'rare country {code} was cut')
        for code in large_codes:
            self.assertLessEqual(counts[code], 30)
            self.assertGreaterEqual(counts[code], 23)
        # First 100 lines contain all 80 distinct countries.
        self.assertGreaterEqual(len({row.country for row in chosen[:100]}), 80)
        # Fastest first strictly inside every country.
        by_country = {}
        for row in chosen:
            by_country.setdefault(row.country, []).append(row.delay)
        for code, delays in by_country.items():
            self.assertEqual(delays, sorted(delays), code)
        # Duplicate slower exit was dropped.
        self.assertNotIn('45.250.250.1:9999', {row.address for row in chosen})

        # Format check: kind://ip:port on every line.
        rendered = fresh_proxies.render_proxies(chosen)
        lines = rendered.splitlines()
        self.assertEqual(len(lines), 1000)
        for line in lines:
            self.assertRegex(line, r'^(http|socks5)://\d{1,3}(?:\.\d{1,3}){3}:\d{1,5}$')
        summary = fresh_proxies.build_proxy_summary(
            chosen, asked=2500, opened=1400, answered=1200, checked_at='2026-12-23T12:00:00Z'
        )
        self.assertEqual(summary['published'], 1000)
        self.assertEqual(summary['asked'], 2500)
        self.assertEqual(summary['opened'], 1400)
        self.assertEqual(summary['answered'], 1200)
        self.assertEqual(summary['checked_at'], '2026-12-23T12:00:00Z')
        self.assertEqual(sum(summary['kinds'].values()), 1000)
        self.assertEqual(summary['countries'], counts)

    def test_subnet_diversity_keeps_rare_country_entries(self):
        rows = [
            fresh_proxies.MeasuredProxy('http', f'45.50.1.{i}:8080', f'45.50.1.{i}', 8080, 'AL', 10 + i, f'45.50.1.{i}')
            for i in range(1, 6)
        ]
        chosen, _ = fresh_proxies.select_proxies(rows, per_country=30, total=100, per_subnet=3)
        self.assertEqual(len(chosen), 5)

        de_same_subnet = [
            fresh_proxies.MeasuredProxy('http', r.address, r.ip, r.port, 'DE', r.delay, r.exit_ip)
            for r in rows
        ]
        diverse = [
            fresh_proxies.MeasuredProxy('http', f'45.{i}.1.1:8080', f'45.{i}.1.1', 8080, 'DE', 100 + i, f'45.{i}.1.1')
            for i in range(1, 32)
        ]
        chosen, _ = fresh_proxies.select_proxies([*de_same_subnet, *diverse], per_country=30, total=100, per_subnet=3)
        self.assertEqual(len(chosen), 30)
        self.assertEqual(sum(1 for r in chosen if fresh_servers.subnet(r.ip) == '45.50.1.0/24'), 3)


class BrokenInputAndEngine(unittest.TestCase):
    def test_parse_proxy_rows_rejects_broken_json_and_skips_bad_items(self):
        batch = [
            fresh_proxies.ProxyCandidate('45.10.1.1:8080', '45.10.1.1', 8080, ('http',)),
            fresh_proxies.ProxyCandidate('45.10.1.2:1080', '45.10.1.2', 1080, ('socks5',)),
        ]
        with self.assertRaises(ValueError):
            fresh_proxies._parse_proxy_rows('{not json', batch)
        with self.assertRaises(ValueError):
            fresh_proxies._parse_proxy_rows('{}', batch)

        raw = json.dumps([
            'junk',
            {'at': 0, 'kind': 'socks4', 'address': '45.10.1.1:8080', 'delay': 10, 'country': 'DE'},
            {'at': 99, 'kind': 'http', 'address': '45.10.1.1:8080', 'delay': 10, 'country': 'DE'},
            {'at': 0, 'kind': 'http', 'address': '127.0.0.1:8080', 'delay': 10, 'country': 'DE'},
            {'at': 0, 'kind': 'http', 'address': 'http://u:p@45.10.1.1:8080', 'delay': 10, 'country': 'DE'},
            {'at': 0, 'kind': 'http', 'address': '45.10.1.1:8080', 'delay': 0, 'country': 'DE'},
            {'at': 0, 'kind': 'http', 'address': '45.10.1.1:8080', 'delay': 120, 'country': 'XX'},
            {'at': 1, 'kind': 'socks5', 'address': '45.10.1.2:1080', 'delay': 95, 'country': 'nl', 'exit': '45.10.1.2'},
        ])
        measured, opened = fresh_proxies._parse_proxy_rows(raw, batch)
        self.assertEqual(opened, 2)
        self.assertEqual(len(measured), 1)
        self.assertEqual((measured[0].kind, measured[0].country, measured[0].delay), ('socks5', 'NL', 95))

    def test_run_proxy_engine_batches_budget_and_partial_failure(self):
        candidates = [
            fresh_proxies.ProxyCandidate(f'45.20.{i}.1:8080', f'45.20.{i}.1', 8080, ('http',))
            for i in range(4)
        ]
        calls = []
        clock_val = [0.0]

        def runner(cmd, *, input, capture_output, text, timeout, check):
            batch = json.loads(input)
            calls.append((cmd, len(batch)))
            clock_val[0] += 40.0
            return types.SimpleNamespace(stdout=json.dumps([
                {'at': 0, 'kind': 'http', 'address': batch[0]['address'], 'delay': 80, 'country': 'DE'},
            ]))

        measured, asked, opened, stats = fresh_proxies.run_proxy_engine(
            Path('/fake/engine'), candidates, batch_size=2, budget=60, runner=runner, clock=lambda: clock_val[0]
        )
        self.assertEqual(calls, [([str(Path('/fake/engine')), '--proxies'], 2)])
        self.assertEqual((asked, opened, len(measured)), (2, 1, 1))
        self.assertEqual(stats, {})  # An older engine has no count of forgeries.

        answers = [
            types.SimpleNamespace(stderr='tested=2 forged=1\n', stdout=json.dumps([
                {'at': 0, 'kind': 'socks5', 'address': '45.20.0.1:8080', 'delay': 70, 'country': 'NL'},
            ])),
            subprocess.TimeoutExpired('engine', 1),
        ]
        measured, asked, _, stats = fresh_proxies.run_proxy_engine(
            Path('/fake/engine'), candidates, batch_size=2, budget=600,
            runner=lambda *a, **kw: answers.pop(0) if not isinstance(answers[0], Exception) else (_ for _ in ()).throw(answers.pop(0)),
            clock=lambda: 0.0,
        )
        self.assertEqual((asked, len(measured)), (2, 1))
        self.assertEqual(stats, {'tested': 2, 'forged': 1})

        for line, expected in [('tested=2 forged=1', {'tested': 4, 'forged': 2}),
                               ('tested=1 forged=0', {'tested': 2, 'forged': 0}),
                               ('tested=1 forged=1', {}), ('tested=3 forged=0', {}), ('unknown', {})]:
            def counted(*args, **kwargs):
                answer = runner(*args, **kwargs)
                answer.stderr = line
                return answer

            result = fresh_proxies.run_proxy_engine(
                Path('/fake/engine'), candidates, batch_size=2, runner=counted, clock=lambda: 0.0,
            )
            self.assertEqual(result[-1], expected)

    def test_main_exit_codes(self):
        async def empty_collector():
            return []

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            rc = fresh_proxies.main(['--engine', '/fake/engine', '--out-dir', str(out)], collector=empty_collector)
            self.assertEqual(rc, 2)
            self.assertFalse(out.exists())

        sample = [
            fresh_proxies.ProxyCandidate(f'45.30.{i}.1:8080', f'45.30.{i}.1', 8080, ('http',))
            for i in range(4)
        ]

        async def ok_collector():
            return sample

        def ok_runner(cmd, *, input, **kwargs):
            batch = json.loads(input)
            return types.SimpleNamespace(stderr='tested=4 forged=0\n', stdout=json.dumps([
                {'at': i, 'kind': 'http' if i % 2 else 'socks5', 'address': row['address'],
                 'delay': 100 + i * 10, 'country': 'DE' if i % 2 else 'NL', 'exit': row['address'].split(':')[0]}
                for i, row in enumerate(batch)
            ]))

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            rc = fresh_proxies.main(
                ['--engine', '/fake/engine', '--out-dir', str(out), '--least', '2'],
                collector=ok_collector, runner=ok_runner, now='2026-12-23T12:00:00Z',
            )
            self.assertEqual(rc, 0)
            lines = (out / 'proxies.txt').read_text(encoding='utf-8').splitlines()
            summary = json.loads((out / 'proxies.json').read_text(encoding='utf-8'))
            self.assertEqual(len(lines), 4)
            self.assertEqual(summary['published'], 4)
            self.assertEqual((summary['tested'], summary['forged']), (4, 0))
            self.assertEqual(summary['countries'], {'DE': 2, 'NL': 2})

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            rc = fresh_proxies.main(
                ['--engine', '/fake/engine', '--out-dir', str(out), '--least', '5'],
                collector=ok_collector, runner=ok_runner, now='2026-12-23T12:00:00Z',
            )
            self.assertEqual(rc, 2)
            self.assertFalse((out / 'proxies.txt').exists())
            self.assertFalse((out / 'proxies.json').exists())
            batch = json.loads((out / 'proxy-check.json').read_text(encoding='utf-8'))
            self.assertEqual((batch['tested'], batch['forged']), (4, 0))

        def boom(*args, **kwargs):
            raise subprocess.CalledProcessError(1, args[0])

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            rc = fresh_proxies.main(['--engine', '/fake/engine', '--out-dir', str(out)], collector=ok_collector, runner=boom)
            self.assertEqual(rc, 1)


class IndependenceAndMerge(unittest.TestCase):
    def test_merge_published_preserves_each_part_independently(self):
        srv_old = {'schema': 1, 'checked_at': 'old', 'published': 10, 'countries': {'DE': 10}}
        srv_new = {'schema': 1, 'checked_at': 'new', 'published': 12, 'countries': {'NL': 12}}
        prx_old = {'checked_at': 'old', 'published': 20, 'kinds': {'http': 20, 'socks5': 0}, 'countries': {'DE': 20}}
        prx_new = {'checked_at': 'new', 'published': 25, 'kinds': {'http': 10, 'socks5': 15}, 'countries': {'JP': 25}}

        # 1. Both new
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_d, prev_d, out_d = root / 'new', root / 'prev', root / 'out'
            new_d.mkdir(); prev_d.mkdir()
            (new_d / 'fresh.txt').write_text('vless://new\n', encoding='utf-8')
            (new_d / 'fresh.json').write_text(json.dumps(srv_new), encoding='utf-8')
            (new_d / 'proxies.txt').write_text('socks5://45.1.1.1:1080\n', encoding='utf-8')
            (new_d / 'proxies.json').write_text(json.dumps(prx_new), encoding='utf-8')
            (prev_d / 'fresh.txt').write_text('vless://old\n', encoding='utf-8')
            (prev_d / 'proxies.txt').write_text('http://45.2.2.2:8080\n', encoding='utf-8')
            (prev_d / 'fresh.json').write_text(json.dumps({**srv_old, 'proxies': prx_old}), encoding='utf-8')
            res = fresh_proxies.merge_published(new_d, prev_d, out_d)
            self.assertEqual(res, {'servers_updated': True, 'proxies_updated': True, 'has_servers': True, 'has_proxies': True})
            merged = json.loads((out_d / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(merged['published'], 12)
            self.assertEqual(merged['proxies'], prx_new)
            self.assertEqual((out_d / 'fresh.txt').read_text(encoding='utf-8'), 'vless://new\n')
            self.assertEqual((out_d / 'proxies.txt').read_text(encoding='utf-8'), 'socks5://45.1.1.1:1080\n')

        # 2. Servers new, proxies failed -> old proxies kept
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_d, prev_d, out_d = root / 'new', root / 'prev', root / 'out'
            new_d.mkdir(); prev_d.mkdir()
            (new_d / 'fresh.txt').write_text('vless://new\n', encoding='utf-8')
            (new_d / 'fresh.json').write_text(json.dumps(srv_new), encoding='utf-8')
            (prev_d / 'fresh.txt').write_text('vless://old\n', encoding='utf-8')
            (prev_d / 'proxies.txt').write_text('http://45.2.2.2:8080\n', encoding='utf-8')
            (prev_d / 'fresh.json').write_text(json.dumps({**srv_old, 'proxies': prx_old}), encoding='utf-8')
            res = fresh_proxies.merge_published(new_d, prev_d, out_d)
            self.assertEqual(res, {'servers_updated': True, 'proxies_updated': False, 'has_servers': True, 'has_proxies': True})
            merged = json.loads((out_d / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(merged['published'], 12)
            self.assertEqual(merged['proxies'], prx_old)
            self.assertEqual((out_d / 'proxies.txt').read_text(encoding='utf-8'), 'http://45.2.2.2:8080\n')

        # 3. Servers failed, proxies new -> old servers kept
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_d, prev_d, out_d = root / 'new', root / 'prev', root / 'out'
            new_d.mkdir(); prev_d.mkdir()
            (new_d / 'proxies.txt').write_text('socks5://45.1.1.1:1080\n', encoding='utf-8')
            (new_d / 'proxies.json').write_text(json.dumps(prx_new), encoding='utf-8')
            (prev_d / 'fresh.txt').write_text('vless://old\n', encoding='utf-8')
            (prev_d / 'proxies.txt').write_text('http://45.2.2.2:8080\n', encoding='utf-8')
            (prev_d / 'fresh.json').write_text(json.dumps({**srv_old, 'proxies': prx_old}), encoding='utf-8')
            res = fresh_proxies.merge_published(new_d, prev_d, out_d)
            self.assertEqual(res, {'servers_updated': False, 'proxies_updated': True, 'has_servers': True, 'has_proxies': True})
            merged = json.loads((out_d / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(merged['published'], 10)
            self.assertEqual(merged['proxies'], prx_new)
            self.assertEqual((out_d / 'fresh.txt').read_text(encoding='utf-8'), 'vless://old\n')

        # 4. First run with only proxies
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_d, out_d = root / 'new', root / 'out'
            new_d.mkdir()
            (new_d / 'proxies.txt').write_text('socks5://45.1.1.1:1080\n', encoding='utf-8')
            (new_d / 'proxies.json').write_text(json.dumps(prx_new), encoding='utf-8')
            res = fresh_proxies.merge_published(new_d, None, out_d)
            self.assertEqual(res, {'servers_updated': False, 'proxies_updated': True, 'has_servers': False, 'has_proxies': True})
            merged = json.loads((out_d / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(merged['proxies'], prx_new)
            self.assertFalse((out_d / 'fresh.txt').exists())

        # 5. Corrupt previous fresh.json does not break publish
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_d, prev_d, out_d = root / 'new', root / 'prev', root / 'out'
            new_d.mkdir(); prev_d.mkdir()
            (new_d / 'fresh.txt').write_text('vless://new\n', encoding='utf-8')
            (new_d / 'fresh.json').write_text(json.dumps(srv_new), encoding='utf-8')
            (prev_d / 'fresh.json').write_text('{corrupt', encoding='utf-8')
            res = fresh_proxies.merge_published(new_d, prev_d, out_d)
            self.assertTrue(res['servers_updated'])
            self.assertEqual(json.loads((out_d / 'fresh.json').read_text(encoding='utf-8'))['published'], 12)


class WorkflowAndCatalogIntegration(unittest.TestCase):
    def test_the_job_outlasts_the_limits_of_its_own_steps(self):
        # GitHub cuts a job that is too slow, and then nothing of it is published, not even the finished lists.
        import inspect

        collect = WORKFLOW.split('\n  collect:\n', 1)[1].split('\n  sign:\n', 1)[0]
        budgets = [int(x) for x in re.findall(r'packaging/\w+\.py [^\n]*--budget (\d+)', collect)]
        self.assertEqual(budgets, [90, 540, 240, 840, 240])
        budgets += [int(x) for x in re.findall(r' --honest-budget (\d+)', collect)]
        self.assertEqual(len(budgets), 6)
        lists = fresh_servers._load_sibling('fresh_proxy_lists', 'fresh_proxy_lists.py')
        # The downloads before a check have a limit of their own, on top of --budget.
        downloads = sum(inspect.signature(what).parameters['timeout'].default for what in (
            fresh_servers.collect_upstream, fresh_proxies.collect_upstream_proxies, lists.collect_repo_candidates))
        machine = 180           # Python, Go, the engine, the last nightly result and the build of the branch
        limit = int(re.search(r'(?m)^    timeout-minutes: (\d+)$', collect)[1])
        self.assertGreaterEqual(limit * 60, sum(budgets) + downloads + machine)

    def test_workflow_budgets_sequence_and_independence(self):
        timeouts = [int(x) for x in re.findall(r'timeout-minutes:\s*(\d+)', WORKFLOW.split('\n  next:\n', 1)[0])]
        self.assertEqual(re.findall(r'^  (\w+):$', WORKFLOW.split('jobs:', 1)[1], re.M),
                         ['due', 'collect', 'sign', 'publish', 'next'])
        self.assertEqual(len(timeouts), 4)
        self.assertTrue(all(t > 0 for t in timeouts))
        self.assertLessEqual(sum(timeouts), 51)
        self.assertIn('packaging/fresh_servers.py', WORKFLOW)
        self.assertIn('packaging/fresh_proxies.py', WORKFLOW)
        # The servers are checked last, so that their list is young when it is published.
        self.assertLess(WORKFLOW.index('packaging/fresh_proxies.py'), WORKFLOW.index('packaging/fresh_servers.py'))
        self.assertIn('--budget 840', WORKFLOW)
        self.assertIn('--budget 540', WORKFLOW)
        self.assertIn('proxies.txt', WORKFLOW)
        self.assertIn('proxies.json', WORKFLOW)
        self.assertIn('packaging/fresh_readme.py', WORKFLOW)
        self.assertIn('prev-servers', WORKFLOW)

    def test_catalogue_upstream_and_desktop_phone_lists(self):
        cat = source_catalog.load_bundled()
        self.assertEqual(cat['sources'][0]['id'], 'proxy-workbench-fresh')
        self.assertEqual(cat['sources'][0]['data_urls'], [FRESH_URL])
        self.assertEqual(cat['sources'][0]['fallback_urls'], list(FRESH_MIRRORS))
        self.assertEqual(cat['sources'][0]['evidence']['proxy_liveness']['state'], 'not_run')
        self.assertEqual(source_catalog.DEFAULT_QUICK[0], 'proxy-workbench-fresh')
        self.assertEqual(source_catalog.default_members(cat)[0], 'proxy-workbench-fresh')
        self.assertEqual(gui.defaults()['source_selection']['selected_ids'][0], 'proxy-workbench-fresh')

        # Upstream sources used by the GitHub workflow exclude our own list and socks4-only lists.
        upstream = fresh_proxies.upstream_proxy_sources(cat)
        upstream_ids = {s['id'] for s in upstream}
        self.assertNotIn('proxy-workbench-fresh', upstream_ids)
        self.assertTrue(upstream_ids <= {s['id'] for s in cat['sources']})
        for s in upstream:
            protos = {str(p).lower() for p in (s.get('protocols') or ()) if p}
            self.assertFalse(protos and protos <= {'socks4'}, s['id'])

        # Android release/proxy_lists.py puts proxies.txt first with GitHub + jsDelivr mirrors.
        android_lists = proxy_lists.lists(cat)
        self.assertEqual(android_lists[0]['id'], 'proxy-workbench-fresh')
        self.assertEqual(android_lists[0]['kind'], '')
        self.assertEqual(android_lists[0]['addresses'], [
            FRESH_URL,
            *FRESH_MIRRORS,
            'https://fastly.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt',
            'https://gcore.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt',
        ])

    def test_desktop_collect_parses_proxies_tries_all_mirrors_and_falls_back(self):
        cat = source_catalog.load_bundled()
        fresh_plan = source_catalog.source_by_id(cat, 'proxy-workbench-fresh')
        seen_urls = []
        body = (
            b'http://45.10.1.1:8080\n'
            b'socks5://45.10.1.2:1080\n'
            b'http://user:pass@45.10.1.3:8080\n'
            b'http://127.0.0.1:8080\n'
        )

        @asynccontextmanager
        async def mirror_stream(client, url, *args, **kwargs):
            seen_urls.append(url)
            if 'cdn.jsdelivr.net' in url:
                yield httpx.Response(200, content=body, request=httpx.Request('GET', url))
            else:
                yield httpx.Response(404, content=b'missing', request=httpx.Request('GET', url))

        with tempfile.TemporaryDirectory() as tmp:
            db = proxytool.open_db(Path(tmp) / 'test.sqlite3')
            try:
                with mock.patch.object(proxytool, '_source_stream', mirror_stream):
                    report = asyncio.run(proxytool.collect(db, [fresh_plan], [], quiet=True))
                stored = {row[0] for row in db.execute('SELECT proxy FROM candidates')}
            finally:
                db.close()

        self.assertEqual(stored, {'http://45.10.1.1:8080', 'socks5://45.10.1.2:1080'})
        self.assertEqual(report['sources'][0]['accepted'], 2)
        self.assertTrue(any('raw.githubusercontent.com' in u for u in seen_urls))
        self.assertTrue(any('raw.githack.com' in u for u in seen_urls))
        self.assertTrue(any('cdn.jsdelivr.net' in u for u in seen_urls))

        # When proxies.txt is missing/empty/broken, the next list still yields proxies.
        backup = source_catalog.source_by_id(cat, 'new-101')
        backup_url = backup['endpoints'][0]['url']

        @asynccontextmanager
        async def fallback_stream(client, url, *args, **kwargs):
            if url == backup_url:
                yield httpx.Response(200, content=b'45.20.1.1:8080\n', request=httpx.Request('GET', url))
            else:
                yield httpx.Response(404, content=b'', request=httpx.Request('GET', url))

        with tempfile.TemporaryDirectory() as tmp:
            db = proxytool.open_db(Path(tmp) / 'fallback.sqlite3')
            try:
                with mock.patch.object(proxytool, '_source_stream', fallback_stream):
                    asyncio.run(proxytool.collect(db, [fresh_plan, backup], [], quiet=True))
                stored = {row[0] for row in db.execute('SELECT proxy FROM candidates')}
            finally:
                db.close()
        self.assertEqual(stored, {'http://45.20.1.1:8080'})


if __name__ == '__main__':
    unittest.main()
