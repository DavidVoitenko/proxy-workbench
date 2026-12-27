# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_proxy_countries.py and its integrations."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from tests.support.unix_text import setUpModule  # noqa: F401  unittest calls it

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_proxies = _load('fresh_proxies', 'packaging/fresh_proxies.py')
fresh_proxy_countries = _load('fresh_proxy_countries', 'packaging/fresh_proxy_countries.py')
fresh_readme = _load('fresh_readme', 'packaging/fresh_readme.py')
fresh_sign = _load('fresh_sign', 'packaging/fresh_sign.py')

NOW = '2026-12-26T10:00:00Z'


class CountryProxyGroupingTests(unittest.TestCase):
    def test_groups_validates_dedups_and_sorts_fastest_first(self):
        rows = [
            fresh_proxies.MeasuredProxy('http', '45.10.1.1:8080', '45.10.1.1', 8080, 'DE', 200),
            fresh_proxies.MeasuredProxy('socks5', '45.10.1.2:1080', '45.10.1.2', 1080, 'DE', 90),
            fresh_proxies.MeasuredProxy('http', '45.10.1.1:8080', '45.10.1.1', 8080, 'DE', 150),
            fresh_proxies.MeasuredProxy('http', '45.20.1.1:8080', '45.20.1.1', 8080, 'NL', 60),
            # Invalid rows dropped silently:
            fresh_proxies.MeasuredProxy('socks4', '45.30.1.1:1080', '45.30.1.1', 1080, 'DE', 20),
            fresh_proxies.MeasuredProxy('http', '127.0.0.1:8080', '127.0.0.1', 8080, 'DE', 10),
            fresh_proxies.MeasuredProxy('http', 'http://u:p@45.30.1.2:8080', '45.30.1.2', 8080, 'DE', 10),
            fresh_proxies.MeasuredProxy('http', '45.30.1.3:8080', '45.30.1.3', 8080, 'XX', 10),
            fresh_proxies.MeasuredProxy('http', '45.30.1.4:8080', '45.30.1.4', 8080, 'DE', 0),
        ]
        doc = fresh_proxy_countries.build_countries_doc(rows, checked_at=NOW, per_country=30)
        self.assertEqual(doc['schema'], 1)
        self.assertEqual(doc['checked_at'], NOW)
        self.assertEqual(list(doc['countries']), ['DE', 'NL'])
        self.assertEqual(doc['countries']['DE'], [
            {'kind': 'socks5', 'address': '45.10.1.2:1080', 'ms': 90},
            {'kind': 'http', 'address': '45.10.1.1:8080', 'ms': 150},
        ])
        self.assertEqual(
            fresh_proxy_countries.render_country_proxies(doc['countries']['DE']),
            'socks5://45.10.1.2:1080\nhttp://45.10.1.1:8080\n',
        )

    def test_sanitize_countries_doc_rejects_hostile_input(self):
        self.assertIsNone(fresh_proxy_countries.sanitize_countries_doc({'schema': 2, 'checked_at': NOW, 'countries': {}}))
        self.assertIsNone(fresh_proxy_countries.sanitize_countries_doc({'schema': 1, 'checked_at': 'bad', 'countries': {}}))
        clean = fresh_proxy_countries.sanitize_countries_doc({
            'schema': 1,
            'checked_at': NOW,
            'countries': {
                '../bad': [{'kind': 'http', 'address': '45.10.1.1:8080', 'ms': 50}],
                'XX': [{'kind': 'http', 'address': '45.10.1.1:8080', 'ms': 50}],
                'DE': [
                    {'kind': 'http', 'address': '45.10.1.1:8080', 'ms': True},
                    {'kind': 'http', 'address': '192.168.1.1:8080', 'ms': 20},
                    {'kind': 'socks5', 'address': '45.10.1.2:1080', 'ms': 80, 'extra': 'drop'},
                ],
            },
        })
        self.assertEqual(clean, {
            'schema': 1,
            'checked_at': NOW,
            'countries': {'DE': [{'kind': 'socks5', 'address': '45.10.1.2:1080', 'ms': 80}]},
        })

    def test_stale_country_files_removed_while_protocol_files_stay(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            proxies_dir = out / 'proxies'
            proxies_dir.mkdir(parents=True)
            (proxies_dir / 'http.txt').write_text('http://45.1.1.1:8080\n', encoding='utf-8')
            (proxies_dir / 'socks5.txt').write_text('socks5://45.1.1.2:1080\n', encoding='utf-8')
            (proxies_dir / 'JP.txt').write_text('http://45.2.2.2:8080\n', encoding='utf-8')

            rows = [fresh_proxies.MeasuredProxy('http', '45.10.1.1:8080', '45.10.1.1', 8080, 'DE', 100)]
            fresh_proxy_countries.write_country_proxies(rows, out, checked_at=NOW)
            self.assertTrue((proxies_dir / 'DE.txt').is_file())
            self.assertTrue((proxies_dir / 'countries.json').is_file())
            self.assertFalse((proxies_dir / 'JP.txt').exists())
            self.assertTrue((proxies_dir / 'http.txt').is_file())
            self.assertTrue((proxies_dir / 'socks5.txt').is_file())

    def test_fresh_proxies_main_writes_country_files_only_on_success(self):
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
            out_fail = Path(tmp) / 'fail'
            rc_fail = fresh_proxies.main(
                ['--engine', '/fake', '--out-dir', str(out_fail), '--least', '5'],
                collector=ok_collector, runner=ok_runner, now=NOW,
            )
            self.assertEqual(rc_fail, 2)
            self.assertFalse((out_fail / 'proxies').exists())

            out_ok = Path(tmp) / 'ok'
            rc_ok = fresh_proxies.main(
                ['--engine', '/fake', '--out-dir', str(out_ok), '--least', '2'],
                collector=ok_collector, runner=ok_runner, now=NOW,
            )
            self.assertEqual(rc_ok, 0)
            self.assertTrue((out_ok / 'proxies' / 'DE.txt').is_file())
            self.assertTrue((out_ok / 'proxies' / 'NL.txt').is_file())
            doc = json.loads((out_ok / 'proxies' / 'countries.json').read_text(encoding='utf-8'))
            self.assertEqual(sorted(doc['countries']), ['DE', 'NL'])

    def test_fresh_readme_and_fresh_sign_support_country_proxies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, out_dir = root / 'new', root / 'out'
            (new_dir / 'proxies').mkdir(parents=True)
            (new_dir / 'fresh.txt').write_text(
                'vless://u@198.51.100.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2080%20ms\n',
                encoding='utf-8',
            )
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1, 'checked_at': NOW, 'asked': 1, 'opened': 1, 'answered': 1, 'published': 1,
                'countries': {'DE': 1},
            }), encoding='utf-8')
            (new_dir / 'proxies.txt').write_text('socks5://45.10.1.1:1080\n', encoding='utf-8')
            (new_dir / 'proxies.json').write_text(json.dumps({
                'checked_at': NOW, 'asked': 1, 'opened': 1, 'answered': 1, 'published': 1,
                'kinds': {'http': 0, 'socks5': 1}, 'countries': {'DE': 1},
            }), encoding='utf-8')
            (new_dir / 'proxies' / 'countries.json').write_text(json.dumps({
                'schema': 1,
                'checked_at': NOW,
                'countries': {'DE': [{'kind': 'socks5', 'address': '45.10.1.1:1080', 'ms': 75}]},
            }), encoding='utf-8')

            info = fresh_readme.build_branch_files(new_dir, None, out_dir, now=NOW)
            self.assertEqual(info['proxy_countries'], 1)
            de_proxy = out_dir / 'proxies' / 'DE.txt'
            self.assertEqual(de_proxy.read_text(encoding='utf-8'), 'socks5://45.10.1.1:1080\n')

            key_path = root / 'key.priv'
            pub_buf = io.StringIO()
            with contextlib.redirect_stdout(pub_buf):
                self.assertEqual(fresh_sign.main(['new-key', str(key_path)]), 0)
            pub = pub_buf.getvalue().strip()
            with unittest.mock.patch.dict('os.environ', {fresh_sign.ENV_KEY: key_path.read_text(encoding='ascii')}):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(fresh_sign.main(['sign', '--dir', str(out_dir), '--time', NOW]), 0)
                    self.assertEqual(fresh_sign.main(['verify', '--dir', str(out_dir), '--public-key', pub]), 0)
            manifest = (out_dir / 'manifest.txt').read_text(encoding='utf-8')
            self.assertIn('proxies/DE.txt', manifest)
            self.assertEqual(de_proxy.read_text(encoding='utf-8'), 'socks5://45.10.1.1:1080\n')


if __name__ == '__main__':
    unittest.main()
