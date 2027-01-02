# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_servers.py and .github/workflows/fresh-servers.yml."""
from __future__ import annotations

import base64
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
from textwrap import dedent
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
        self.assertEqual(
            fresh.format_title('DE', 120, life_hours=36, kbps=14_000),
            '🇩🇪 Germany 120 ms · 36 h · 14 Mbps',
        )
        self.assertEqual(
            fresh.format_title('NL', 90, life_hours=12, kbps=2_500),
            '🇳🇱 Netherlands 90 ms · 12 h · 2.5 Mbps',
        )
        self.assertEqual(
            fresh.format_title('FR', 80, life_hours=0, kbps=640),
            '🇫🇷 France 80 ms · 640 kbps',
        )
        self.assertEqual(
            fresh.format_title('DE', 120, life_hours=6),
            '🇩🇪 Germany 120 ms · 6 h',
        )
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

    def test_default_limits_and_country_files(self):
        self.assertEqual((fresh.PER_COUNTRY, fresh.MAX_TOTAL, fresh.COUNTRY_FILE_LIMIT), (100, 3000, 400))
        measured = [
            fresh.Measured(make_node('trojan', f'{10 + i // 200}.{i % 200}.1.1'), 'DE', 50 + i)
            for i in range(450)
        ] + [
            fresh.Measured(make_node('trojan', f'90.{i}.1.1'), 'AL', 400 + i)
            for i in range(3)
        ]
        chosen, counts = fresh.select_servers(measured)
        self.assertEqual((counts['DE'], counts['AL'], len(chosen)), (100, 3, 103))
        files = fresh.select_country_files(measured)
        self.assertEqual((len(files['DE']), len(files['AL'])), (400, 3))
        self.assertEqual([r.delay for r in files['DE']], sorted(r.delay for r in files['DE']))

    def test_rank_formula_prefers_life_then_speed_class_then_delay(self):
        self.assertEqual(
            [fresh.life_tier(c) for c in (1, 2, 4, 5, 8, 9, 16, 17, 50)],
            [4, 3, 3, 2, 2, 1, 1, 0, 0],
        )
        self.assertEqual(
            [fresh.speed_class(k) for k in (15_000, 10_000, 5_000, 3_000, 1_500, 1_000, 0, 999, 100)],
            [0, 0, 1, 1, 2, 2, 3, 4, 4],
        )
        rows = [
            fresh.Measured(make_node('trojan', '10.1.0.1'), 'DE', 30, kbps=20_000, checks=1, life_hours=0),
            fresh.Measured(make_node('trojan', '10.2.0.1'), 'DE', 200, kbps=500, checks=17, life_hours=48),
            fresh.Measured(make_node('trojan', '10.3.0.1'), 'DE', 250, kbps=12_000, checks=10, life_hours=27),
            fresh.Measured(make_node('trojan', '10.4.0.1'), 'DE', 90, kbps=0, checks=10, life_hours=27),
            fresh.Measured(make_node('trojan', '10.5.0.1'), 'DE', 150, kbps=4_000, checks=10, life_hours=27),
            fresh.Measured(make_node('trojan', '10.6.0.1'), 'DE', 80, kbps=11_000, checks=10, life_hours=27),
        ]
        chosen = fresh.choose_for_country(rows, limit=10, per_subnet=3)
        self.assertEqual(
            [r.node.server for r in chosen],
            ['10.2.0.1', '10.6.0.1', '10.3.0.1', '10.5.0.1', '10.4.0.1', '10.1.0.1'],
        )
        # Subnet cap still applies with ranking.
        same_net = [
            fresh.Measured(make_node('trojan', f'198.51.100.{i}'), 'DE', 50 + i, kbps=12_000, checks=12, life_hours=30)
            for i in range(1, 5)
        ]
        other_net = [
            fresh.Measured(make_node('trojan', '203.0.113.10'), 'DE', 180, kbps=0, checks=1, life_hours=0),
        ]
        limited = fresh.choose_for_country(same_net + other_net, limit=4, per_subnet=3)
        self.assertEqual(len(limited), 4)
        self.assertEqual(sum(1 for r in limited if fresh.subnet(r.node.server) == '198.51.100.0/24'), 3)
        self.assertEqual(limited[-1].node.server, '203.0.113.10')


class RenderingAndSummary(unittest.TestCase):
    def test_render_links_round_trips_supported_protocols(self):
        measured = [
            fresh.Measured(make_node('vless', '198.51.100.1'), 'DE', 140, kbps=14_200, checks=13, life_hours=36),
            fresh.Measured(make_node('vmess', '198.51.100.2'), 'NL', 85, kbps=2_500, checks=5, life_hours=12),
            fresh.Measured(make_node('trojan', '198.51.100.3'), 'JP', 210, kbps=0, checks=1, life_hours=0),
            fresh.Measured(make_node('ss', '198.51.100.4'), 'SG', 175, kbps=850, checks=2, life_hours=3),
            fresh.Measured(make_node('hysteria2', '198.51.100.5'), 'GB', 60, kbps=10_000, checks=17, life_hours=48),
        ]
        chosen, counts = fresh.select_servers(measured)
        text = fresh.render_links(chosen)
        lines = text.strip().splitlines()
        self.assertEqual(len(lines), 5)
        parsed = [links.parse_link(line) for line in lines]
        self.assertEqual({p.kind for p in parsed}, {'vless', 'vmess', 'trojan', 'ss', 'hysteria2'})
        by_kind = {p.kind: p for p in parsed}
        self.assertEqual(by_kind['vless'].name, '🇩🇪 Germany 140 ms · 36 h · 14 Mbps')
        self.assertEqual(countries.from_title(by_kind['vless'].name), 'DE')
        self.assertEqual(by_kind['vmess'].name, '🇳🇱 Netherlands 85 ms · 12 h · 2.5 Mbps')
        self.assertEqual(by_kind['trojan'].name, '🇯🇵 Japan 210 ms')
        self.assertEqual(by_kind['ss'].name, '🇸🇬 Singapore 175 ms · 3 h · 850 kbps')
        self.assertEqual(by_kind['hysteria2'].name, '🇬🇧 United Kingdom 60 ms · 48 h · 10 Mbps')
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
            'machines': {'DE': 1, 'GB': 1, 'JP': 1, 'NL': 1, 'SG': 1},
            'median_ms': {'DE': 140, 'GB': 60, 'JP': 210, 'NL': 85, 'SG': 175},
            'median_life_h': {'DE': 36, 'GB': 48, 'JP': 0, 'NL': 12, 'SG': 3},
            'median_kbps': {'DE': 14200, 'GB': 10000, 'NL': 2500, 'SG': 850},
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
        self.assertEqual(calls[0][0], [str(Path('/fake/engine')), '--placed'])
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
                {'at': i, 'delay': 100 + i * 10, 'country': 'DE' if i % 2 == 0 else 'NL', 'kbps': 12_000 if i == 0 else 0}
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
            self.assertEqual(summary['median_kbps'], {'DE': 12000})
            self.assertTrue((out_dir / 'life.json').is_file())
            self.assertTrue((out_dir / 'servers' / 'DE.txt').is_file())
            self.assertTrue((out_dir / 'servers' / 'NL.txt').is_file())
            self.assertEqual(len((out_dir / 'servers' / 'DE.txt').read_text(encoding='utf-8').splitlines()), 3)
            self.assertEqual(len((out_dir / 'servers' / 'NL.txt').read_text(encoding='utf-8').splitlines()), 2)

            # Second run 3 hours later using --prev-dir increments checks and adds life mark.
            out_dir2 = Path(tmp) / 'out2'
            with contextlib.redirect_stdout(io.StringIO()):
                rc2 = fresh.main(
                    ['--engine', '/fake/engine', '--prev-dir', str(out_dir), '--out-dir', str(out_dir2), '--least', '3'],
                    fetch=ok_fetch,
                    runner=ok_runner,
                    now='2026-12-23T15:00:00Z',
                )
            self.assertEqual(rc2, 0)
            summary2 = json.loads((out_dir2 / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(summary2['median_life_h'], {'DE': 3, 'NL': 3})
            life2 = json.loads((out_dir2 / 'life.json').read_text(encoding='utf-8'))
            self.assertEqual(len(life2['entries']), 5)
            self.assertTrue(all(v[0] == 2 and v[2] == 0 for v in life2['entries'].values()))
            self.assertIn('%203%20h', (out_dir2 / 'fresh.txt').read_text(encoding='utf-8'))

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
    @unittest.skipIf(os.name == 'nt', 'the workflow runs on Linux')
    def test_a_young_list_is_left_alone_and_an_old_or_missing_one_is_renewed(self):
        due = WORKFLOW.split('\n  due:\n', 1)[1].split('\n  collect:\n', 1)
        self.assertIn("needs: due\n    if: needs.due.outputs.run == 'true'\n", due[1])
        script = textwrap.dedent(due[0].split('        run: |\n', 1)[1])
        now = 1_800_000_000

        def run(event, age, chain=''):
            with tempfile.TemporaryDirectory() as tmp:
                tools, told = Path(tmp), Path(tmp) / 'output'
                answer = 'exit 1' if age is None else f'echo 2027-{age}'       # The stand-in for `date` takes the age from it.
                (tools / 'gh').write_text(f'#!/bin/sh\n{answer}\n')
                (tools / 'date').write_text(f'#!/bin/sh\nif [ "$1" = -d ]; then echo $(({now} - ${{2#2027-}})); else echo {now}; fi\n')
                for tool in ('gh', 'date'):
                    (tools / tool).chmod(0o755)
                env = dict(PATH=f'{tmp}:/usr/bin:/bin', EVENT=event, CHAIN=chain, GITHUB_REPOSITORY='o/r', GITHUB_OUTPUT=str(told))
                subprocess.run(['bash', '-c', script], env=env, check=True, capture_output=True, timeout=10)
                return told.read_text().strip()

        self.assertEqual([run('schedule', age) for age in (60, 9899, 9901, 40000, None)],
                         ['run=false', 'run=false', 'run=true', 'run=true', 'run=true'])
        self.assertEqual([run('workflow_dispatch', 60, chain) for chain in ('', 'false', 'true')], ['run=true', 'run=true', 'run=false'])
        self.assertEqual(run('workflow_dispatch', 9901, 'true'), 'run=true')

    def test_each_renewal_starts_the_next_one_and_only_one_waits(self):
        # GitHub lets its own token start a workflow in no other way than by hand. Without the wait timer of the
        # environment the list is still young: `due` says no, `next` does not run, and nothing turns in a circle.
        job = WORKFLOW.split('\n  next:\n', 1)[1]
        self.assertIn("if: ${{ !cancelled() && needs.due.outputs.run == 'true' }}", job)
        self.assertIn('needs: [due, collect, publish]', job)
        self.assertIn('gh workflow run fresh-next.yml ', job)
        waits = (ROOT / '.github/workflows/fresh-next.yml').read_text(encoding='utf-8')
        self.assertIn('    environment: server-list\n', waits)
        self.assertRegex(waits, r'concurrency:\n  group: fresh-next\n  cancel-in-progress: true\n')
        self.assertIn('gh workflow run fresh-servers.yml ', waits)
        self.assertIn('--raw-field chain=true', waits)
        self.assertEqual(re.findall(r'(?m)^on:\n(.*)\n\n', waits), ['  workflow_dispatch:'])
        for text in (job, waits):
            self.assertEqual(re.findall(r'(?m)^ +(\w+): write$', text), ['actions'])

    def test_schedule_limits_permissions_and_pins(self):
        self.assertIn("cron: '13,43 * * * *'", WORKFLOW)
        self.assertIn('workflow_dispatch:', WORKFLOW)
        secret_refs = re.findall(r'secrets\.[A-Za-z0-9_]+', WORKFLOW)
        self.assertEqual(secret_refs, ['secrets.LIST_SIGNING_KEY'])
        timeouts = [int(x) for x in re.findall(r'timeout-minutes:\s*(\d+)', WORKFLOW.split('\n  next:\n', 1)[0])]
        self.assertEqual(len(timeouts), 4)  # due, collect, sign and publish
        self.assertLessEqual(sum(timeouts), 51)

        head, publish = WORKFLOW.split('\n  publish:\n', 1)
        collect, sign = head.split('\n  collect:\n', 1)[1].split('\n  sign:\n', 1)
        self.assertNotIn('secrets.', collect)
        self.assertNotIn('secrets.', publish)
        self.assertIn('SEEDTOOL_SPEED_BUDGET=0', collect)
        self.assertIn('--prev-dir "$RUNNER_TEMP/prev-survival"', collect)
        self.assertIn('permissions:\n  contents: read', head.split('\njobs:\n', 1)[0])
        self.assertIn('contents: read', collect)
        self.assertNotIn('contents: write', collect)
        self.assertIn('persist-credentials: false', collect)
        self.assertIn('::notice::', collect)
        self.assertIn('uses: actions/setup-go@d8cbb8045d7f43706b9177cceb36c1f91a6644d5', collect)
        self.assertIn('packaging/fresh_history.py', collect)
        self.assertIn('--sample 300', collect)
        self.assertLess(collect.index('Check survival of previous list'), collect.index('Collect and check public servers'))
        # The proxies take a quarter of an hour. A list of servers must not wait for them after its own check.
        for name in ('Collect and check free proxies', 'Compare the open proxy lists'):
            self.assertLess(collect.index(name), collect.index('Collect and check public servers'), name)
        self.assertLess(collect.index('Collect and check public servers'), collect.index('Check where services open'))
        self.assertIn('packaging/fresh_readme.py', collect)
        self.assertIn('test -s "$OUT/history.json"', collect)
        self.assertIn('actions: read', collect)
        self.assertIn('--workflow live-check.yml --event schedule', collect)
        self.assertIn('--status completed', collect)
        self.assertIn('--name live-check', collect)
        self.assertIn('--live "$RUNNER_TEMP/nightly/live.json"', collect)
        self.assertLess(collect.index('packaging/fresh_readme.py'), collect.index('packaging/fresh_report.py'))
        self.assertLess(head.index('packaging/fresh_report.py'), head.index('packaging/fresh_sign.py sign'))
        self.assertIn('needs: collect', sign)
        self.assertIn('contents: read', sign)
        self.assertNotIn(': write', sign)
        self.assertIn('persist-credentials: false', sign)
        self.assertIn('packaging/fresh_sign.py sign', sign)
        self.assertIn('Sign branch manifest', sign)
        sign_block = sign.split('- name: Sign branch manifest\n', 1)[1].split('      - uses:', 1)[0]
        self.assertIn('LIST_SIGNING_KEY: ${{ secrets.LIST_SIGNING_KEY }}', sign_block)
        self.assertNotIn('secrets.', sign_block.split('run: |', 1)[1])
        for file in ('manifest.txt', 'manifest.sig'):
            self.assertIn(f'test -s "$RUNNER_TEMP/publish/{file}"', sign_block)
            self.assertIn(f'test -s "$WORK/{file}"', publish.split('git init', 1)[0])
        self.assertIn('uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9', collect)

        self.assertIn('needs: [collect, sign]', publish)
        self.assertIn('contents: write', publish)
        self.assertNotIn('actions/checkout', publish)
        self.assertIn('uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333', publish)
        self.assertIn('git init -b servers', publish)
        self.assertIn('git push --force', publish)
        files = re.search(r'for f in (.+?); do', publish)[1].split()
        self.assertCountEqual(files, ('fresh.txt', 'reliable.txt', 'iphone.json', 'iphone.yaml', 'proxies.txt', 'fresh.json', 'proxies.json', 'proxy-lists.json', 'history.json',
                                      'life.json', 'stability.json', 'opens.json', 'report.json', 'manifest.txt', 'manifest.sig',
                                      'README.md', 'servers', 'proxies'))

    @staticmethod
    def _step_script(step_name: str) -> str:
        pattern = rf'      - name: {re.escape(step_name)}\n(?:        (?!run:).*\n)*        run: \|\n((?:          .*\n|\n)+)'
        match = re.search(pattern, WORKFLOW)
        if not match:
            raise AssertionError(f'Missing bash step: {step_name}')
        return dedent(match.group(1))

    @unittest.skipIf(os.name == 'nt', 'runs the workflow shell step')
    def test_prepare_snapshot_fails_on_transient_git_error_and_allows_first_run(self):
        script = self._step_script('Prepare branch snapshot')
        cases = [
            ('ls-remote transient error', {'LS_REMOTE_RC': '128', 'FETCH_RC': '0'}, False, False),
            ('fetch transient error', {'LS_REMOTE_RC': '0', 'FETCH_RC': '128'}, False, False),
            ('branch does not exist yet', {'LS_REMOTE_RC': '2', 'FETCH_RC': '0'}, True, False),
            ('branch exists and preserves previous fresh.txt', {'LS_REMOTE_RC': '0', 'FETCH_RC': '0'}, True, True),
        ]
        for label, extra_env, should_pass, expect_prev in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                fake_bin = root / 'bin'
                runner_temp = root / 'runner'
                fake_bin.mkdir()
                (runner_temp / 'fresh').mkdir(parents=True)
                (runner_temp / 'fresh' / 'proxies.txt').write_text('http://45.10.1.1:8080\n', encoding='utf-8')
                (runner_temp / 'fresh' / 'proxies.json').write_text(json.dumps({
                    'checked_at': '2026-12-23T12:00:00Z',
                    'asked': 1, 'opened': 1, 'answered': 1, 'published': 1,
                    'kinds': {'http': 1, 'socks5': 0}, 'countries': {'DE': 1},
                }), encoding='utf-8')

                fake_git = fake_bin / 'git'
                fake_git.write_text(
                    '#!/bin/sh\n'
                    'cmd="$1"\n'
                    'if [ "$cmd" = "init" ] || [ "$cmd" = "config" ]; then\n'
                    '  exit 0\n'
                    'fi\n'
                    'if [ "$cmd" = "ls-remote" ]; then\n'
                    '  exit "${LS_REMOTE_RC:-0}"\n'
                    'fi\n'
                    'if [ "$cmd" = "fetch" ]; then\n'
                    '  exit "${FETCH_RC:-0}"\n'
                    'fi\n'
                    'if [ "$cmd" = "checkout" ]; then\n'
                    '  printf "vless://u@198.51.100.1:443#%%F0%%9F%%87%%A9%%F0%%9F%%87%%AA%%20Germany%%2050%%20ms\\n" > fresh.txt\n'
                    '  printf \'{"schema":1,"checked_at":"2026-12-23T11:00:00Z","published":1,"countries":{"DE":1}}\\n\' > fresh.json\n'
                    '  exit 0\n'
                    'fi\n'
                    'exit 1\n',
                    encoding='utf-8',
                )
                fake_git.chmod(0o755)
                fake_python = fake_bin / 'python'
                fake_python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding='utf-8')
                fake_python.chmod(0o755)
                fake_timeout = fake_bin / 'timeout'         # Not every Mac has one.
                fake_timeout.write_text('#!/bin/sh\nshift\nexec "$@"\n', encoding='utf-8')
                fake_timeout.chmod(0o755)

                env = {
                    **os.environ,
                    **extra_env,
                    'PATH': f'{fake_bin}:{os.environ.get("PATH", "")}',
                    'RUNNER_TEMP': str(runner_temp),
                    'GITHUB_REPOSITORY': 'DavidVoitenko/proxy-workbench',
                    'GH_TOKEN': 'dummy',
                }
                proc = subprocess.run(['bash', '-c', script], cwd=ROOT, env=env, capture_output=True, text=True)
                if should_pass:
                    self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                    out_dir = runner_temp / 'publish'
                    self.assertTrue((out_dir / 'fresh.json').is_file())
                    self.assertTrue((out_dir / 'history.json').is_file())
                    self.assertTrue((out_dir / 'report.json').is_file())
                    self.assertTrue((out_dir / 'README.md').is_file())
                    self.assertTrue((out_dir / 'servers' / 'badge.svg').is_file())
                    self.assertEqual((out_dir / 'fresh.txt').is_file(), expect_prev)
                else:
                    self.assertNotEqual(proc.returncode, 0, proc.stdout)

    @unittest.skipIf(os.name == 'nt', 'runs the workflow shell step')
    def test_a_broken_report_never_stops_the_lists(self):
        script = self._step_script('Prepare branch snapshot')
        for label, end, saved in (('crash', 'exit 1', True), ('crash before the first report', 'exit 1', False),
                                  ('half a file', 'printf "{" > "$out/report.json"; exit 1', True),
                                  ('no file', 'exit 0', True), ('empty file', ': > "$out/report.json"', True)):
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'bin').mkdir()
                (root / 'fresh').mkdir()
                (root / 'fresh/proxies.txt').write_text('http://45.10.1.1:8080\n', encoding='utf-8')
                (root / 'fresh/proxies.json').write_text(json.dumps({
                    'checked_at': '2026-12-23T12:00:00Z', 'asked': 1, 'opened': 1, 'answered': 1, 'published': 1,
                    'kinds': {'http': 1, 'socks5': 0}, 'countries': {'DE': 1},
                }), encoding='utf-8')
                before = '{"schema":1,"rows":[{"t":"2026-12-23T09:00:00Z","servers":5}]}\n'
                (root / 'before.json').write_text(before, encoding='utf-8')
                for name, body in {
                    'git': f'[ "$1" != checkout ] || {"cp ../before.json report.json" if saved else ":"}',
                    'timeout': 'shift\nexec "$@"',
                    # Only the report is broken. Its folder stands behind --out-dir.
                    'python': 'if [ "$1" != packaging/fresh_report.py ]; then exec "$REAL_PYTHON" "$@"; fi\n'
                              f'while [ "$1" != --out-dir ]; do shift; done\nout=$2\n{end}',
                }.items():
                    file = root / 'bin' / name
                    file.write_text(f'#!/bin/sh\n{body}\n', encoding='utf-8')
                    file.chmod(0o755)
                done = subprocess.run(['bash', '-c', script], cwd=ROOT, capture_output=True, text=True, env={
                    **os.environ, 'PATH': f'{root / "bin"}:{os.environ.get("PATH", "")}', 'RUNNER_TEMP': tmp,
                    'GITHUB_REPOSITORY': 'DavidVoitenko/proxy-workbench', 'GH_TOKEN': 'dummy', 'REAL_PYTHON': sys.executable})
                self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
                self.assertIn('::warning::The report failed', done.stdout)
                out = root / 'publish'
                self.assertTrue((out / 'proxies.txt').stat().st_size and (out / 'history.json').stat().st_size)
                self.assertEqual((out / 'report.json').read_text(encoding='utf-8') if saved else
                                 (out / 'report.json').exists(), before if saved else False)

    @unittest.skipIf(os.name == 'nt', 'runs the workflow shell step')
    def test_hard_failure_turns_run_red_after_publishing_healthy_half(self):
        head, publish = WORKFLOW.split('\n  publish:\n', 1)
        collect = head.split('\n  collect:\n', 1)[1]
        timeouts = [int(x) for x in re.findall(r'timeout-minutes:\s*(\d+)', WORKFLOW.split('\n  next:\n', 1)[0])]
        budgets = [int(x) for x in re.findall(r'--(?:honest-)?budget (\d+)', collect)]
        self.assertEqual(budgets, [90, 540, 240, 840, 90, 240])        # survival, proxies, lists, servers, pages, services
        self.assertGreaterEqual(timeouts[1] * 60, sum(budgets))
        self.assertLessEqual(sum(timeouts), 51)
        self.assertIn('hard_fail: ${{ steps.check.outputs.hard_fail }}', collect)
        self.assertLess(publish.index('git push --force'), publish.index("needs.collect.outputs.hard_fail == 'true'"))
        fail_block = publish.split("needs.collect.outputs.hard_fail == 'true'", 1)[1]
        self.assertIn('exit 1', fail_block)

        decide_script = self._step_script('Decide whether to publish')
        expected = {
            ('0', '0'): (0, 'true', 'false'),
            ('0', '2'): (0, 'true', 'false'),
            ('2', '0'): (0, 'true', 'false'),
            ('2', '2'): (0, 'false', 'false'),
            ('0', '1'): (0, 'true', 'true'),
            ('1', '0'): (0, 'true', 'true'),
            ('1', '2'): (1, 'false', 'true'),
            ('2', '1'): (1, 'false', 'true'),
            ('1', '1'): (1, 'false', 'true'),
        }
        for (srv_rc, prx_rc), (want_exit, want_pub, want_hard) in expected.items():
            with self.subTest(srv_rc=srv_rc, prx_rc=prx_rc), tempfile.TemporaryDirectory() as tmp:
                out_file = Path(tmp) / 'github_output'
                out_file.write_text('', encoding='utf-8')
                env = {
                    **os.environ,
                    'GITHUB_OUTPUT': str(out_file),
                    'SRV_RC': srv_rc,
                    'SRV_OK': 'true' if srv_rc == '0' else 'false',
                    'PRX_RC': prx_rc,
                    'PRX_OK': 'true' if prx_rc == '0' else 'false',
                }
                proc = subprocess.run(['bash', '-c', decide_script], env=env, capture_output=True, text=True)
                self.assertEqual(proc.returncode, want_exit, proc.stderr + proc.stdout)
                parsed = dict(
                    line.split('=', 1)
                    for line in out_file.read_text(encoding='utf-8').splitlines()
                    if '=' in line
                )
                self.assertEqual(parsed.get('publish'), want_pub)
                self.assertEqual(parsed.get('hard_fail'), want_hard)


if __name__ == '__main__':
    unittest.main()
