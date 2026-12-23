# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_life.py."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

from proxy_workbench.unblock.nodes.model import Node

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_life = _load('fresh_life', 'packaging/fresh_life.py')


class LifeTrackingTests(unittest.TestCase):
    def test_server_key_uses_model_hash_prefix(self):
        node = Node.build(
            {'type': 'trojan', 'server': '198.51.100.1', 'port': 443, 'password': 'pw', 'sni': 'sni.example'},
            'test',
            'public',
        )
        self.assertEqual(fresh_life.server_key(node), node.key[:16])
        self.assertRegex(fresh_life.server_key(node), r'^[0-9a-f]{16}$')

    def test_increment_halve_recover_and_clear(self):
        t0 = 1_766_400_000
        step = 3 * 3600
        key_a = '000000000000000a'
        key_b = '000000000000000b'

        # First run: both appear with count 1 and 0 hours.
        state = fresh_life.update_life({}, {key_a, key_b}, t0)
        self.assertEqual(state[key_a], fresh_life.LifeEntry(1, t0, 0))
        self.assertEqual(state[key_b], fresh_life.LifeEntry(1, t0, 0))
        self.assertEqual(fresh_life.life_hours(1, t0, t0), 0)

        # Runs 2..5: count grows and life_hours matches elapsed time capped by (checks - 1) * 3.
        for i in range(1, 5):
            state = fresh_life.update_life(state, {key_a}, t0 + i * step)
        # key_b missed check 2 with count 1 -> halved to 0 -> dropped.
        self.assertNotIn(key_b, state)
        self.assertEqual(state[key_a], fresh_life.LifeEntry(5, t0, 0))
        self.assertEqual(fresh_life.life_hours(5, t0, t0 + 4 * step), 12)
        self.assertEqual(fresh_life.life_hours(5, t0, t0 + 100 * step), 12)

        # First miss on count 5 halves to 2 and marks misses=1.
        state = fresh_life.update_life(state, set(), t0 + 5 * step)
        self.assertEqual(state[key_a], fresh_life.LifeEntry(2, t0, 1))

        # Recovery resets misses to 0 and increments count from 2 to 3.
        recovered = fresh_life.update_life(state, {key_a}, t0 + 6 * step)
        self.assertEqual(recovered[key_a], fresh_life.LifeEntry(3, t0, 0))

        # Second miss in a row removes it completely.
        cleared = fresh_life.update_life(state, set(), t0 + 6 * step)
        self.assertNotIn(key_a, cleared)

    def test_prospective_returns_expected_display_values(self):
        t0 = 1_766_400_000
        key = '1111111111111111'
        self.assertEqual(fresh_life.prospective({}, key, t0), (1, t0, 0))
        prev = {key: fresh_life.LifeEntry(4, t0, 0)}
        self.assertEqual(fresh_life.prospective(prev, key, t0 + 12 * 3600), (5, t0, 12))

    def test_bounds_drop_lowest_priority_entries(self):
        t0 = 1_766_400_000
        entries = {
            f'{i:016x}': fresh_life.LifeEntry(checks=1 + (i % 5), since=t0 + i, misses=1 if i < 5 else 0)
            for i in range(40)
        }
        published = {f'{i:016x}' for i in range(5, 40)}
        trimmed = fresh_life.update_life(entries, published, t0 + 100, max_entries=10)
        self.assertLessEqual(len(trimmed), 10)
        # Entry 39 passed and has highest check count; missed entries (0..4) are dropped.
        self.assertIn('0000000000000027', trimmed)
        self.assertTrue(all(e.misses == 0 for e in trimmed.values()))

        # Byte bound check.
        tiny = fresh_life.update_life(entries, {'0000000000000027'}, t0 + 100, max_entries=40, max_bytes=200)
        self.assertLessEqual(len(fresh_life.format_life(tiny, '').encode('utf-8')), 200)

    def test_load_handles_missing_unknown_broken_and_hostile_files(self):
        t0 = 1_766_400_000
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(fresh_life.load_life(None), {})
            self.assertEqual(fresh_life.load_life(root / 'missing.json'), {})

            for name, content in (
                ('bad_json.json', b'{nope'),
                ('bad_utf8.json', b'\xff\xfe'),
                ('wrong_schema.json', b'{"schema":2,"entries":{}}'),
                ('bool_schema.json', b'{"schema":true,"entries":{}}'),
                ('bad_entries.json', b'{"schema":1,"entries":[]}'),
            ):
                p = root / name
                p.write_bytes(content)
                self.assertEqual(fresh_life.load_life(p, now_ts=t0), {}, name)

            mixed = root / 'mixed.json'
            mixed.write_text(json.dumps({
                'schema': 1,
                'entries': {
                    '0123456789abcdef': [3, t0 - 3600, 0],
                    'UPPERCASE0000000': [3, t0, 0],
                    'short': [3, t0, 0],
                    '0123456789abcde0': [True, t0, 0],
                    '0123456789abcde1': [0, t0, 0],
                    '0123456789abcde2': [2, -1, 0],
                    '0123456789abcde3': [2, t0, 2],
                    '0123456789abcde4': [2, t0],
                },
            }), encoding='utf-8')
            self.assertEqual(
                fresh_life.load_life(mixed, now_ts=t0),
                {'0123456789abcdef': fresh_life.LifeEntry(3, t0 - 3600, 0)},
            )

            # Save and reload round-trip.
            out = root / 'life.json'
            fresh_life.save_life(out, {'0123456789abcdef': fresh_life.LifeEntry(7, t0 - 7200, 0)}, '2026-12-23T12:00:00Z')
            self.assertEqual(
                fresh_life.load_life(out, now_ts=t0),
                {'0123456789abcdef': fresh_life.LifeEntry(7, t0 - 7200, 0)},
            )


if __name__ == '__main__':
    unittest.main()
