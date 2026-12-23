# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_history.py."""
from __future__ import annotations

import contextlib
import datetime
import importlib.util
import io
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_history = _load('fresh_history', 'packaging/fresh_history.py')


def _sample_links(count: int) -> str:
    return '\n'.join(
        f'trojan://pw@45.20.{i // 250}.{1 + (i % 250)}:443?sni=sni.example#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20{50 + i}%20ms'
        for i in range(count)
    ) + '\n'


class ProtocolAndSampling(unittest.TestCase):
    def test_count_server_protocols_normalizes_aliases_and_ignores_junk(self):
        text = '\n'.join([
            'vless://u@198.51.100.1:443#a',
            'VLESS://u@198.51.100.2:443#b',
            'vmess://abc',
            'trojan://pw@198.51.100.3:443#c',
            'ss://YWJj@198.51.100.4:443#d',
            'hysteria2://pw@198.51.100.5:443#e',
            'hy2://pw@198.51.100.6:443#f',
            'wg://key@198.51.100.7:51820#g',
            'http://198.51.100.8:8080',
            'javascript:alert(1)',
            '',
            'broken line',
        ])
        self.assertEqual(
            fresh_history.count_server_protocols(text),
            {'hysteria2': 2, 'ss': 1, 'trojan': 1, 'vless': 2, 'vmess': 1, 'wireguard': 1},
        )
        self.assertEqual(fresh_history.count_server_protocols(None), {})

    def test_load_and_sample_previous_servers(self):
        text = _sample_links(350) + 'trojan://pw@45.20.0.1:443?sni=sni.example#dup\nbroken://bad\n'
        nodes = fresh_history.load_previous_servers(text)
        self.assertEqual(len(nodes), 350)

        rng = random.Random(42)
        sampled = fresh_history.sample_previous_servers(nodes, limit=300, rng=rng)
        self.assertEqual(len(sampled), 300)
        self.assertEqual(len({n.key for n in sampled}), 300)

        small = fresh_history.sample_previous_servers(nodes[:12], limit=300, rng=rng)
        self.assertEqual(len(small), 12)
        self.assertEqual(fresh_history.sample_previous_servers(nodes, limit=0, rng=rng), [])
        self.assertEqual(fresh_history.sample_previous_servers([], limit=300, rng=rng), [])


class SurvivalChecks(unittest.TestCase):
    def test_sanitize_and_pct_reject_booleans_and_bad_bounds(self):
        self.assertEqual(fresh_history.sanitize_survival({'tested': 300, 'alive': 216}), {'tested': 300, 'alive': 216})
        self.assertEqual(fresh_history.survival_pct({'tested': 300, 'alive': 216}), 72)
        for bad in (
            None, [], '72',
            {'tested': 0, 'alive': 0},
            {'tested': -5, 'alive': 1},
            {'tested': 10, 'alive': -1},
            {'tested': 10, 'alive': 11},
            {'tested': True, 'alive': True},
            {'tested': 10, 'alive': True},
            {'tested': '10', 'alive': 5},
        ):
            self.assertIsNone(fresh_history.sanitize_survival(bad), bad)
            self.assertIsNone(fresh_history.survival_pct(bad), bad)

    def test_measure_survival_and_cli_behavior(self):
        text = _sample_links(400)
        seen_batch_sizes = []
        seen_speed_env = []

        def ok_runner(cmd, *, input, capture_output, text, timeout, check):
            batch = json.loads(input)
            seen_batch_sizes.append(len(batch))
            seen_speed_env.append(os.environ.get('SEEDTOOL_SPEED_BUDGET'))
            self.assertEqual(cmd, [str(Path('/fake/engine')), '--placed'])
            rows = [{'at': i, 'delay': 120, 'country': 'DE'} for i in range(180)]
            return types.SimpleNamespace(stdout=json.dumps(rows))

        old_env = os.environ.get('SEEDTOOL_SPEED_BUDGET')
        os.environ['SEEDTOOL_SPEED_BUDGET'] = '99'
        try:
            res = fresh_history.measure_survival(
                Path('/fake/engine'),
                text,
                prev_checked_at='2026-12-23T09:00:00Z',
                sample_size=300,
                runner=ok_runner,
                rng=random.Random(7),
                checked_at='2026-12-23T12:00:00Z',
            )
            self.assertEqual(os.environ.get('SEEDTOOL_SPEED_BUDGET'), '99')
        finally:
            if old_env is None:
                os.environ.pop('SEEDTOOL_SPEED_BUDGET', None)
            else:
                os.environ['SEEDTOOL_SPEED_BUDGET'] = old_env
        self.assertEqual(seen_batch_sizes, [300])
        self.assertEqual(seen_speed_env, ['0'])
        self.assertEqual(res, {
            'checked_at': '2026-12-23T12:00:00Z',
            'prev_checked_at': '2026-12-23T09:00:00Z',
            'tested': 300,
            'alive': 180,
            'pct': 60,
        })

        # Empty previous list returns None.
        self.assertIsNone(fresh_history.measure_survival(Path('/fake/engine'), '', runner=ok_runner))

        # CLI writes survival.json when previous list exists, skips when missing, and stays exit 0 on engine failure.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prev_dir, out_dir = root / 'prev', root / 'out'
            prev_dir.mkdir()
            (prev_dir / 'fresh.txt').write_text(_sample_links(20), encoding='utf-8')
            (prev_dir / 'fresh.json').write_text(json.dumps({'checked_at': '2026-12-23T09:00:00Z'}), encoding='utf-8')

            def small_runner(cmd, *, input, **kwargs):
                return types.SimpleNamespace(stdout=json.dumps([
                    {'at': i, 'delay': 80, 'country': 'DE'} for i in range(15)
                ]))

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                rc = fresh_history.main(
                    ['--engine', '/fake/engine', '--prev-dir', str(prev_dir), '--out-dir', str(out_dir)],
                    runner=small_runner,
                    rng=random.Random(1),
                    now='2026-12-23T12:00:00Z',
                )
            self.assertEqual(rc, 0)
            saved = json.loads((out_dir / 'survival.json').read_text(encoding='utf-8'))
            self.assertEqual((saved['tested'], saved['alive'], saved['pct']), (20, 15, 75))

            # Missing fresh.txt exits 0 and writes nothing.
            missing_dir, empty_out = root / 'missing', root / 'empty_out'
            rc = fresh_history.main(['--engine', '/fake/engine', '--prev-dir', str(missing_dir), '--out-dir', str(empty_out)])
            self.assertEqual(rc, 0)
            self.assertFalse(empty_out.exists())

            # Engine failure exits 0 cleanly and writes nothing.
            fail_out = root / 'fail_out'
            def boom(*args, **kwargs):
                raise subprocess.CalledProcessError(1, args[0])

            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                rc = fresh_history.main(
                    ['--engine', '/fake/engine', '--prev-dir', str(prev_dir), '--out-dir', str(fail_out)],
                    runner=boom,
                )
            self.assertEqual(rc, 0)
            self.assertFalse(fail_out.exists())


class HistoryMergeAndLimits(unittest.TestCase):
    def test_load_history_handles_missing_broken_and_hostile_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(fresh_history.load_history(None), [])
            self.assertEqual(fresh_history.load_history(root / 'missing.json'), [])

            for name, content in (
                ('bad_json.json', b'{broken'),
                ('bad_utf8.json', b'\xff\xfe\x00'),
                ('not_dict.json', b'[]'),
                ('bad_rows.json', b'{"schema":1,"rows":"nope"}'),
            ):
                p = root / name
                p.write_bytes(content)
                self.assertEqual(fresh_history.load_history(p), [], name)

            hostile = root / 'hostile.json'
            hostile.write_text(json.dumps({
                'schema': 1,
                'rows': [
                    'not-a-dict',
                    {'t': 'not-a-date', 'servers': 10},
                    {
                        't': '2026-12-23T12:00:00Z',
                        'asked': True,
                        'opened': -4,
                        'servers': 1200,
                        'proxies': 'bad',
                        'countries': 50,
                        'protocols': {'vless': 400, '<script>': 9, 'ss': True, 'trojan': -2, 'vmess': 100},
                        'proxy_kinds': {'http': 80, 'socks5': 40, 'ftp': 5, 'evil': True},
                        'survival': {'tested': 300, 'alive': 200},
                        'extra': '<script>alert(1)</script>',
                        '../path': 'evil',
                    },
                    {
                        't': '2026-12-23T15:00:00Z',
                        'servers': 1000,
                        'countries': 45,
                        'survival': {'tested': 10, 'alive': 99},
                    },
                ],
            }), encoding='utf-8')
            rows = fresh_history.load_history(hostile)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0], {
                't': '2026-12-23T12:00:00Z',
                'asked': 0,
                'opened': 0,
                'servers': 1200,
                'proxies': 0,
                'countries': 50,
                'protocols': {'vless': 400, 'vmess': 100},
                'proxy_kinds': {'http': 80, 'socks5': 40},
                'survival': {'tested': 300, 'alive': 200},
            })
            self.assertNotIn('survival', rows[1])
            dumped = fresh_history.format_history(rows)
            for forbidden in ('<script>', 'alert', '../path', 'ftp', 'evil'):
                self.assertNotIn(forbidden, dumped)

    def test_merge_dedups_preserves_survival_and_prunes_90_days(self):
        base = datetime.datetime(2026, 12, 23, 12, 0, tzinfo=datetime.timezone.utc)
        old = {
            't': fresh_history.format_utc(base - datetime.timedelta(days=91)),
            'asked': 5000, 'opened': 1200, 'servers': 900, 'proxies': 100, 'countries': 40,
            'protocols': {'vless': 500},
        }
        keep_edge = {
            't': fresh_history.format_utc(base - datetime.timedelta(days=90)),
            'asked': 5000, 'opened': 1250, 'servers': 950, 'proxies': 110, 'countries': 42,
            'protocols': {'vless': 520},
        }
        same_t_prev = {
            't': fresh_history.format_utc(base),
            'asked': 5000, 'opened': 1300, 'servers': 1000, 'proxies': 120, 'countries': 44,
            'protocols': {'vless': 550},
            'survival': {'tested': 300, 'alive': 210},
        }
        same_t_new = {
            't': fresh_history.format_utc(base),
            'asked': 5200, 'opened': 1350, 'servers': 1050, 'proxies': 125, 'countries': 45,
            'protocols': {'vless': 580},
        }
        merged = fresh_history.merge_history([old, same_t_prev, keep_edge], same_t_new)
        self.assertEqual(merged['schema'], 1)
        self.assertEqual([r['t'] for r in merged['rows']], [keep_edge['t'], same_t_new['t']])
        self.assertEqual(merged['rows'][1]['servers'], 1050)
        self.assertEqual(merged['rows'][1]['survival'], {'tested': 300, 'alive': 210})

    def test_720_realistic_rows_and_2000_rows_stay_under_200kb(self):
        start = datetime.datetime(2026, 9, 25, 0, 0, tzinfo=datetime.timezone.utc)
        rows_720 = []
        for i in range(720):
            ts = start + datetime.timedelta(hours=3 * i)
            rows_720.append({
                't': fresh_history.format_utc(ts),
                'asked': 10000,
                'opened': 2400 + (i % 200),
                'servers': 1200 + (i % 300),
                'proxies': 180 + (i % 90),
                'countries': 50 + (i % 15),
                'protocols': {'vless': 520, 'vmess': 260, 'trojan': 210, 'ss': 140, 'hysteria2': 70},
                'proxy_kinds': {'http': 120, 'socks5': 60},
                'survival': {'tested': 300, 'alive': 190 + (i % 60)},
            })
        doc_720 = fresh_history.merge_history(rows_720, None)
        self.assertEqual(len(doc_720['rows']), 720)
        encoded_720 = fresh_history.format_history(doc_720).encode('utf-8')
        self.assertLess(len(encoded_720), 200_000)
        self.assertEqual(json.loads(encoded_720.decode('utf-8')), doc_720)

        rows_2000 = []
        for i in range(2000):
            ts = start + datetime.timedelta(minutes=30 * i)
            rows_2000.append({
                't': fresh_history.format_utc(ts),
                'asked': 10000,
                'opened': 2500,
                'servers': 1300,
                'proxies': 200,
                'countries': 55,
                'protocols': {'vless': 500, 'vmess': 250, 'trojan': 200, 'ss': 150, 'hysteria2': 100, 'tuic': 50, 'wireguard': 30, 'anytls': 20},
                'proxy_kinds': {'http': 140, 'socks5': 60},
                'survival': {'tested': 300, 'alive': 210},
            })
        doc_2000 = fresh_history.merge_history(rows_2000, None)
        encoded_2000 = fresh_history.format_history(doc_2000).encode('utf-8')
        self.assertLessEqual(len(encoded_2000), fresh_history.MAX_BYTES)
        self.assertLess(len(encoded_2000), 200_000)
        self.assertEqual(doc_2000['rows'][-1]['t'], rows_2000[-1]['t'])

    def test_build_history_row(self):
        srv = {
            'checked_at': '2026-12-23T12:00:00Z',
            'asked': 1000,
            'opened': 400,
            'published': 250,
            'countries': {'DE': 100, 'JP': 150, 'XX': 5, 'US': True},
        }
        prx = {
            'checked_at': '2026-12-23T12:05:00Z',
            'published': 80,
            'kinds': {'http': 50, 'socks5': 30},
        }
        row = fresh_history.build_history_row(
            srv, prx, protocols={'vless': 150, 'trojan': 100}, survival={'tested': 200, 'alive': 150}
        )
        self.assertEqual(row, {
            't': '2026-12-23T12:05:00Z',
            'asked': 1000,
            'opened': 400,
            'servers': 250,
            'proxies': 80,
            'countries': 2,
            'protocols': {'trojan': 100, 'vless': 150},
            'proxy_kinds': {'http': 50, 'socks5': 30},
            'survival': {'tested': 200, 'alive': 150},
        })
        self.assertIsNone(fresh_history.build_history_row({}, {}))


if __name__ == '__main__':
    unittest.main()
