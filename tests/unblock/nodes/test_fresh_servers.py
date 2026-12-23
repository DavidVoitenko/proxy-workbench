# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_servers.py and .github/workflows/fresh-servers.yml."""
from __future__ import annotations

import base64
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import types
import unittest

from proxy_workbench.unblock.nodes import links, public_nodes
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service import countries

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('fresh_servers', ROOT / 'packaging/fresh_servers.py')
fresh = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = fresh
SPEC.loader.exec_module(fresh)

WORKFLOW = (ROOT / '.github/workflows/fresh-servers.yml').read_text(encoding='utf-8')
UUID = '11111111-1111-4111-8111-111111111111'


def make_node(kind, server, port=443, name='', **extra):
    if kind == 'vless':
        opts = {'type': 'vless', 'server': server, 'port': port, 'uuid': UUID, 'tls': True, 'servername': 'sni.example'}
    elif kind == 'vmess':
        opts = {'type': 'vmess', 'server': server, 'port': port, 'uuid': UUID, 'cipher': 'auto', 'tls': True}
    elif kind == 'trojan':
        opts = {'type': 'trojan', 'server': server, 'port': port, 'password': 'pw', 'sni': 'sni.example'}
    elif kind == 'ss':
        opts = {'type': 'ss', 'server': server, 'port': port, 'cipher': 'aes-128-gcm', 'password': 'pw'}
    elif kind == 'hysteria2':
        opts = {'type': 'hysteria2', 'server': server, 'port': port, 'password': 'pw', 'sni': 'sni.example'}
    else:
        opts = {'type': kind, 'server': server, 'port': port}
    opts.update(extra)
    return Node.build(opts, name, 'public')


def ip_for(index):
    return f'{23 + (index // 65025) % 100}.{(index // 255) % 255}.{index % 255}.{(index % 200) + 1}'


class TitlesAndCountries(unittest.TestCase):
    def test_valid_country_and_title_format(self):
        self.assertEqual(fresh.valid_country('de'), 'DE')
        self.assertEqual(fresh.valid_country(' US '), 'US')
        for bad in ('', None, 'XX', 'T1', 'AP', 'EU', 'UN', 'ZZ', 'DEU', 42):
            self.assertIsNone(fresh.valid_country(bad), bad)
        self.assertEqual(fresh.format_title('de', 140), '🇩🇪 Germany 140 ms')
        self.assertEqual(fresh.format_title('US', 0), '🇺🇸 United States 1 ms')
        self.assertEqual(fresh.format_title('JP', 87.6), '🇯🇵 Japan 88 ms')
        with self.assertRaises(ValueError):
            fresh.format_title('XX', 100)
        with self.assertRaises(ValueError):
            fresh.country_name('ZZ')
        with self.assertRaises(ValueError):
            fresh.flag('EU')

    def test_country_names_are_neutral_english(self):
        self.assertGreaterEqual(len(fresh.COUNTRY_NAMES), 240)
        for code, name in fresh.COUNTRY_NAMES.items():
            self.assertRegex(code, r'^[A-Z]{2}$')
            self.assertTrue(name.strip())
            self.assertIsNone(re.search(r'[А-Яа-я]', name), (code, name))


class SelectionAndOrdering(unittest.TestCase):
    def test_upstream_sources_exclude_fresh_list(self):
        sources = fresh.upstream_sources()
        ids = {s.id for s in sources}
        self.assertNotIn(public_nodes.FRESH.id, ids)
        self.assertIn('au1rxx-countries', ids)
        self.assertTrue(any(s.late for s in sources))

    def test_order_candidates_dedups_filters_and_puts_rare_countries_first(self):
        large = [make_node('trojan', f'45.1.{i}.1', name='🇺🇸 US node') for i in range(10)]
        dup = make_node('trojan', '45.1.0.1', name='🇺🇸 US duplicate')
        rare = [make_node('trojan', '45.2.0.1', name='🇦🇱 AL node')]
        mid = [make_node('trojan', f'45.3.{i}.1', name='🇯🇵 JP node') for i in range(3)]
        unnamed = [make_node('trojan', f'45.4.{i}.1', name='server') for i in range(2)]
        unsupported = Node.build({'type': 'snell', 'server': '45.5.0.1', 'port': 443, 'psk': 'pw'}, '🇩🇪 DE', 'public')
        ordered = fresh.order_candidates([*large, dup, *unnamed, unsupported, *mid, *rare])
        self.assertEqual(len(ordered), 16)
        self.assertNotIn(unsupported.key, {n.key for n in ordered})
        # First round picks one from each country in ascending group size: AL, JP, US.
        self.assertEqual([n.server for n in ordered[:3]], ['45.2.0.1', '45.3.0.1', '45.1.0.1'])
        # Unnamed entries come after all claimed-country groups.
        self.assertEqual([n.server for n in ordered[-2:]], ['45.4.0.1', '45.4.1.1'])
        self.assertEqual(len(fresh.order_candidates([*large, *rare], limit=4)), 4)

    def test_choose_for_country_prefers_subnet_diversity_and_keeps_rare_servers(self):
        same_subnet = [
            fresh.Measured(make_node('trojan', f'198.51.100.{i}'), 'AL', 10 + i)
            for i in range(1, 6)
        ]
        # Only one subnet available: rare country keeps all 5 servers.
        chosen = fresh.choose_for_country(same_subnet, limit=40, per_subnet=3)
        self.assertEqual(len(chosen), 5)
        self.assertEqual([r.delay for r in chosen], [11, 12, 13, 14, 15])

        # Diverse subnets available: at most 3 from the same subnet when 40 others exist.
        others = [
            fresh.Measured(make_node('trojan', f'203.{i}.1.1'), 'DE', 100 + i)
            for i in range(1, 41)
        ]
        dup_slow = fresh.Measured(make_node('trojan', '198.51.100.1'), 'DE', 999)
        chosen = fresh.choose_for_country([*same_subnet, dup_slow, *others], limit=40, per_subnet=3)
        self.assertEqual(len(chosen), 40)
        self.assertEqual(sum(1 for r in chosen if fresh.subnet(r.node.server) == '198.51.100.0/24'), 3)
        self.assertEqual([r.delay for r in chosen], sorted(r.delay for r in chosen))

    def test_allocate_limits_never_cuts_rare_countries_for_large_ones(self):
        measured = []
        # 60 rare countries with 2 servers each (120 total)
        rare_codes = [c for c in sorted(fresh.COUNTRY_NAMES) if c not in ('US', 'DE')][:60]
        for ci, code in enumerate(rare_codes):
            for j in range(2):
                measured.append(fresh.Measured(make_node('trojan', f'10.{ci}.{j}.1'), code, 500 + j))
        # 40 large countries with 40 servers each (1600 total)
        large_codes = [c for c in sorted(fresh.COUNTRY_NAMES) if c not in rare_codes][:40]
        for ci, code in enumerate(large_codes):
            for j in range(40):
                measured.append(fresh.Measured(make_node('trojan', f'{50 + ci}.{j}.1.1'), code, 20 + j))

        chosen, counts = fresh.select_servers(measured, per_country=40, total=1500)
        self.assertEqual(len(chosen), 1500)
        self.assertEqual(sum(counts.values()), 1500)
        for code in rare_codes:
            self.assertEqual(counts[code], 2, f'rare country {code} was cut')
        large_counts = [counts[code] for code in large_codes]
        self.assertTrue(all(34 <= n <= 35 for n in large_counts), large_counts)
        self.assertEqual(sum(large_counts), 1380)

        # Within each country, order in fresh.txt is strictly non-decreasing latency.
        by_country = {}
        for row in chosen:
            by_country.setdefault(row.country, []).append(row.delay)
        for code, delays in by_country.items():
            self.assertEqual(delays, sorted(delays), code)
        # First 100 entries include every country once (round-robin).
        self.assertEqual(len({row.country for row in chosen[:100]}), 100)


class RenderingAndSummary(unittest.TestCase):
    def test_render_links_round_trips_supported_protocols(self):
        measured = [
            fresh.Measured(make_node('vless', '198.51.100.1'), 'DE', 140),
            fresh.Measured(make_node('vmess', '198.51.100.2'), 'NL', 85),
            fresh.Measured(make_node('trojan', '198.51.100.3'), 'JP', 210),
            fresh.Measured(make_node('ss', '198.51.100.4'), 'SG', 175),
            fresh.Measured(make_node('hysteria2', '198.51.100.5'), 'GB', 60),
        ]
        chosen, counts = fresh.select_servers(measured)
        text = fresh.render_links(chosen)
        lines = text.strip().splitlines()
        self.assertEqual(len(lines), 5)
        parsed = [links.parse_link(line) for line in lines]
        self.assertEqual({p.kind for p in parsed}, {'vless', 'vmess', 'trojan', 'ss', 'hysteria2'})
        by_kind = {p.kind: p for p in parsed}
        self.assertEqual(by_kind['vless'].name, '🇩🇪 Germany 140 ms')
        self.assertEqual(countries.from_title(by_kind['vless'].name), 'DE')
        self.assertEqual(by_kind['hysteria2'].name, '🇬🇧 United Kingdom 60 ms')
        self.assertEqual(countries.from_title(by_kind['hysteria2'].name), 'GB')
        summary = fresh.build_summary(chosen, asked=20, opened=7, answered=5, checked_at='2026-12-23T12:00:00Z')
        self.assertEqual(summary, {
            'schema': 1,
            'checked_at': '2026-12-23T12:00:00Z',
            'asked': 20,
            'opened': 7,
            'answered': 5,
            'published': 5,
            'countries': counts,
        })


class EngineAndCli(unittest.TestCase):
    def test_run_engine_batches_and_respects_budget(self):
        nodes = [make_node('trojan', ip_for(i)) for i in range(5)]
        calls = []
        clock_value = [0.0]

        def clock():
            return clock_value[0]

        def runner(cmd, *, input, capture_output, text, timeout, check):
            batch = json.loads(input)
            calls.append((cmd, len(batch), timeout))
            clock_value[0] += 40.0
            return types.SimpleNamespace(stdout=json.dumps([
                {'at': 0, 'delay': 120, 'country': 'DE'},
                {'at': 1, 'delay': 150, 'country': ''},
            ]))

        measured, asked, opened = fresh.run_engine(
            Path('/fake/engine'), nodes, batch_size=2, budget=60, runner=runner, clock=clock
        )
        # First batch advances clock to 40s (20s remaining < 30s), so second batch does not start.
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], ['/fake/engine', '--placed'])
        self.assertEqual(calls[0][1], 2)
        self.assertEqual((asked, opened, len(measured)), (2, 2, 1))
        self.assertEqual(measured[0].country, 'DE')

    def test_a_batch_that_hangs_keeps_what_the_others_have_found(self):
        nodes = [make_node('trojan', ip_for(i)) for i in range(4)]
        answers = [types.SimpleNamespace(stdout='[{"at": 0, "delay": 120, "country": "DE"}]'), subprocess.TimeoutExpired('engine', 1)]

        def runner(cmd, **options):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        measured, asked, _ = fresh.run_engine(Path('/fake/engine'), nodes, batch_size=2, budget=600, runner=runner, clock=lambda: 0.0)
        self.assertEqual((asked, len(measured)), (2, 1))
        answers[:] = [subprocess.TimeoutExpired('engine', 1)]
        with self.assertRaises(subprocess.TimeoutExpired):
            fresh.run_engine(Path('/fake/engine'), nodes, batch_size=2, budget=600, runner=runner, clock=lambda: 0.0)

    def test_main_keeps_previous_list_when_too_few_answer_or_upstream_fails(self):
        async def empty_fetch(url):
            raise UnblockError('source_unreachable')

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'out'
            with contextlib.redirect_stderr(io.StringIO()):
                rc = fresh.main(['--engine', '/fake/engine', '--out-dir', str(out_dir)], fetch=empty_fetch)
            self.assertEqual(rc, 2)
            self.assertFalse(out_dir.exists())

        sample_links = '\n'.join(
            f'trojan://pw@{ip_for(i)}:443?sni=sni.example#%F0%9F%87%A9%F0%9F%87%AA%20DE{i}' for i in range(4)
        ).encode()

        async def ok_fetch(url):
            return sample_links

        def few_runner(cmd, *, input, **kwargs):
            return types.SimpleNamespace(stdout=json.dumps([{'at': 0, 'delay': 90, 'country': 'DE'}]))

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'out'
            with contextlib.redirect_stderr(io.StringIO()):
                rc = fresh.main(
                    ['--engine', '/fake/engine', '--out-dir', str(out_dir), '--least', '3'],
                    fetch=ok_fetch,
                    runner=few_runner,
                )
            self.assertEqual(rc, 2)
            self.assertFalse((out_dir / 'fresh.txt').exists())
            self.assertFalse((out_dir / 'fresh.json').exists())

    def test_main_writes_fresh_txt_and_json_on_success(self):
        sample_links = '\n'.join(
            f'trojan://pw@45.10.{i}.1:443?sni=sni.example#n{i}' for i in range(5)
        ).encode()

        async def ok_fetch(url):
            return sample_links

        def ok_runner(cmd, *, input, **kwargs):
            batch = json.loads(input)
            return types.SimpleNamespace(stdout=json.dumps([
                {'at': i, 'delay': 100 + i * 10, 'country': 'DE' if i % 2 == 0 else 'NL'}
                for i in range(len(batch))
            ]))

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'out'
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                rc = fresh.main(
                    ['--engine', '/fake/engine', '--out-dir', str(out_dir), '--least', '3'],
                    fetch=ok_fetch,
                    runner=ok_runner,
                    now='2026-12-23T12:00:00Z',
                )
            self.assertEqual(rc, 0)
            lines = (out_dir / 'fresh.txt').read_text(encoding='utf-8').strip().splitlines()
            summary = json.loads((out_dir / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(len(lines), 5)
            self.assertEqual(summary['published'], 5)
            self.assertEqual(summary['checked_at'], '2026-12-23T12:00:00Z')
            self.assertEqual(summary['countries'], {'DE': 3, 'NL': 2})
            self.assertEqual(summary['asked'], 5)
            self.assertEqual(summary['opened'], 5)
            self.assertEqual(summary['answered'], 5)

    def test_main_returns_1_on_engine_failure(self):
        async def ok_fetch(url):
            return b'trojan://pw@45.10.1.1:443?sni=sni.example#n1'

        def boom(*args, **kwargs):
            raise subprocess.CalledProcessError(1, args[0])

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'out'
            with contextlib.redirect_stderr(io.StringIO()):
                rc = fresh.main(['--engine', '/fake/engine', '--out-dir', str(out_dir)], fetch=ok_fetch, runner=boom)
            self.assertEqual(rc, 1)


class WorkflowContract(unittest.TestCase):
    def test_schedule_limits_permissions_and_pins(self):
        self.assertIn("cron: '17 */3 * * *'", WORKFLOW)
        self.assertIn('workflow_dispatch:', WORKFLOW)
        self.assertNotIn('secrets.', WORKFLOW)
        timeouts = [int(x) for x in re.findall(r'timeout-minutes:\s*(\d+)', WORKFLOW)]
        self.assertEqual(len(timeouts), 2)
        self.assertLessEqual(sum(timeouts), 40)

        head, publish = WORKFLOW.split('\n  publish:\n', 1)
        collect = head.split('\n  collect:\n', 1)[1]
        self.assertIn('permissions:\n  contents: read', head.split('\njobs:\n', 1)[0])
        self.assertIn('contents: read', collect)
        self.assertNotIn('contents: write', collect)
        self.assertIn('persist-credentials: false', collect)
        self.assertIn('::notice::', collect)
        self.assertIn('uses: actions/setup-go@d8cbb8045d7f43706b9177cceb36c1f91a6644d5', collect)
        self.assertIn('packaging/fresh_readme.py', collect)
        self.assertIn('uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9', collect)

        self.assertIn('needs: collect', publish)
        self.assertIn('contents: write', publish)
        self.assertNotIn('actions/checkout', publish)
        self.assertIn('uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333', publish)
        self.assertIn('git init -b servers', publish)
        self.assertIn('git push --force', publish)
        for item in ('fresh.txt', 'proxies.txt', 'fresh.json', 'proxies.json', 'README.md', 'servers', 'proxies'):
            self.assertIn(item, publish)


if __name__ == '__main__':
    unittest.main()
