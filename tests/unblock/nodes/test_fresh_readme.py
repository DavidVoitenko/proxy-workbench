# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_readme.py."""
from __future__ import annotations

import base64
import importlib.util
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from xml.etree import ElementTree
from tests.support.unix_text import setUpModule  # noqa: F401  unittest calls it

ROOT = Path(__file__).resolve().parents[3]
SAMPLE_DIR = Path('/private/tmp/claude-503/s/237261393012/scratchpad/fresh2/fresh-servers')


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_readme = _load('fresh_readme', 'packaging/fresh_readme.py')


def _make_vmess(ps: str) -> str:
    payload = json.dumps({'v': '2', 'ps': ps, 'add': '198.51.100.2', 'port': '443', 'id': 'abc'}).encode('utf-8')
    return 'vmess://' + base64.b64encode(payload).decode('ascii')


class ParsingAndSplitting(unittest.TestCase):
    def test_parse_server_entry_handles_vmess_and_fragment_links(self):
        self.assertEqual(
            fresh_readme.parse_server_entry('ss://YWJj@198.51.100.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20140%20ms'),
            ('DE', 140),
        )
        self.assertEqual(
            fresh_readme.parse_server_entry('vless://u@198.51.100.1:443#%F0%9F%87%BA%F0%9F%87%B8%20United%20States%2024%20ms'),
            ('US', 24),
        )
        self.assertEqual(
            fresh_readme.parse_server_entry('trojan://pw@198.51.100.1:443#%F0%9F%87%AF%F0%9F%87%B5%20Japan%2088%20ms'),
            ('JP', 88),
        )
        self.assertEqual(
            fresh_readme.parse_server_entry('hysteria2://pw@198.51.100.1:443#%F0%9F%87%AC%F0%9F%87%A7%20United%20Kingdom%2060%20ms'),
            ('GB', 60),
        )
        self.assertEqual(
            fresh_readme.parse_server_entry(_make_vmess('🇩🇰 Denmark 434 ms')),
            ('DK', 434),
        )
        self.assertEqual(fresh_readme.parse_server_entry(_make_vmess('no flag here')), (None, None))
        self.assertEqual(fresh_readme.parse_server_entry('vmess://!!!not-base64!!!'), (None, None))
        self.assertEqual(fresh_readme.parse_server_entry('vless://u@198.51.100.1:443#%F0%9F%87%BD%F0%9F%87%BD%20Unknown%2010%20ms'), (None, 10))
        self.assertEqual(fresh_readme.parse_server_entry(''), (None, None))
        self.assertEqual(
            fresh_readme.parse_server_marks(
                'vless://u@198.51.100.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20120%20ms%20%C2%B7%2036%20h%20%C2%B7%2014%20Mbps'
            ),
            ('DE', 120, 36, 14000),
        )
        self.assertEqual(
            fresh_readme.parse_server_marks(_make_vmess('🇳🇱 Netherlands 85 ms · 12 h · 2.5 Mbps')),
            ('NL', 85, 12, 2500),
        )
        self.assertEqual(
            fresh_readme.parse_server_marks(_make_vmess('🇫🇷 France 70 ms · 640 kbps')),
            ('FR', 70, 0, 640),
        )

    def test_split_servers_by_country_keeps_the_order_of_the_collector(self):
        text = '\n'.join([
            'ss://a@1.1.1.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2030%20ms%20%C2%B7%2020%20Mbps',
            _make_vmess('🇩🇪 Germany 220 ms · 48 h · 500 kbps'),
            'trojan://p@1.1.1.2:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2090%20ms%20%C2%B7%2024%20h%20%C2%B7%2012%20Mbps',
            'trojan://p@1.1.1.3:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2060%20ms%20%C2%B7%2024%20h',
        ])
        by_country, best_ms = fresh_readme.split_servers_by_country(text)
        self.assertEqual(best_ms, {'DE': 30})
        self.assertEqual(
            [fresh_readme.parse_server_marks(line) for line in by_country['DE']],
            [
                ('DE', 30, 0, 20000),
                ('DE', 220, 48, 500),
                ('DE', 90, 24, 12000),
                ('DE', 60, 24, 0),
            ],
        )

    def test_build_branch_files_sanitizes_life_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, out_dir = root / 'new', root / 'out'
            new_dir.mkdir()
            (new_dir / 'fresh.txt').write_text(
                'vless://u@198.51.100.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2080%20ms\n',
                encoding='utf-8',
            )
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1,
                'checked_at': '2026-12-23T12:00:00Z',
                'asked': 10, 'opened': 2, 'answered': 1, 'published': 1,
                'countries': {'DE': 1},
            }), encoding='utf-8')
            (new_dir / 'life.json').write_text(json.dumps({
                'schema': 1,
                'updated_at': '<script>evil</script>',
                'entries': {
                    '0123456789abcdef': [4, 1766400000, 0],
                    '1123456789abcdef': [4, 1766400000, 0, 1766410000],
                    '../bad': [2, 1766400000, 0],
                    'fedcba9876543210': [True, 1766400000, 0],
                },
            }), encoding='utf-8')
            (new_dir / 'stability.json').write_text(json.dumps({
                'schema': 1, 'updated_at': '2026-12-23T12:00:00Z', 'runs': [1766400000],
                'entries': {'0123456789abcdef': [1, 1766400000]},
                'false_pages': {'2123456789abcdef': 1766400000, '<b>': 1766400000},
            }), encoding='utf-8')
            fresh_readme.build_branch_files(new_dir, None, out_dir)
            stability = json.loads((out_dir / 'stability.json').read_text(encoding='utf-8'))
            self.assertEqual(stability['false_pages'], {'2123456789abcdef': 1766400000})
            life_doc = json.loads((out_dir / 'life.json').read_text(encoding='utf-8'))
            self.assertEqual(life_doc, {
                'schema': 1,
                'updated_at': '2026-12-23T12:00:00Z',
                'entries': {'0123456789abcdef': [4, 1766400000, 0], '1123456789abcdef': [4, 1766400000, 0, 1766410000]},
            })

    def test_split_servers_by_country_reads_every_kind_of_title(self):
        text = '\n'.join([
            'ss://a@1.1.1.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20220%20ms',
            _make_vmess('🇩🇪 Germany 95 ms'),
            'trojan://p@1.1.1.2:443#%F0%9F%87%B3%F0%9F%87%B1%20Netherlands%20120%20ms',
            '   ',
            'broken line',
        ])
        by_country, best_ms = fresh_readme.split_servers_by_country(text)
        self.assertEqual(set(by_country), {'DE', 'NL'})
        self.assertEqual(len(by_country['DE']), 2)
        self.assertTrue(by_country['DE'][1].startswith('vmess://'))
        self.assertEqual(best_ms, {'DE': 95, 'NL': 120})

    def test_split_proxies_by_kind(self):
        text = '\n'.join([
            'http://45.10.1.1:8080',
            'socks5://45.10.1.2:1080',
            'HTTP://45.10.1.3:3128',
            'ignored://45.10.1.4:9000',
            '',
        ])
        split = fresh_readme.split_proxies_by_kind(text)
        self.assertEqual(split['http'], ['http://45.10.1.1:8080', 'HTTP://45.10.1.3:3128'])
        self.assertEqual(split['socks5'], ['socks5://45.10.1.2:1080'])


class BadgesAndReadme(unittest.TestCase):
    def test_render_badges_produces_valid_escaped_svg(self):
        svg = fresh_readme.render_badge_svg('a & b', '<10>')
        root = ElementTree.fromstring(svg)
        self.assertTrue(root.tag.endswith('svg'))
        self.assertIn('a &amp; b', svg)
        self.assertIn('&lt;10&gt;', svg)

        fresh_summary = {
            'checked_at': '2026-12-23T13:15:03Z',
            'published': 1308,
            'countries': {'DE': 40, 'US': 40},
        }
        badges = fresh_readme.render_badges(fresh_summary, {'published': 149})
        self.assertEqual(set(badges), {
            'servers/badge.svg',
            'servers/countries.svg',
            'servers/checked.svg',
            'servers/badge.ru.svg',
            'servers/countries.ru.svg',
            'servers/checked.ru.svg',
        })
        for path, body in badges.items():
            parsed = ElementTree.fromstring(body)
            self.assertTrue(parsed.tag.endswith('svg'), path)
        self.assertIn('1308', badges['servers/badge.svg'])
        self.assertIn('13:15 UTC', badges['servers/checked.svg'])
        self.assertIn('серверов сейчас', badges['servers/badge.ru.svg'])
        self.assertIn('2', badges['servers/countries.ru.svg'])

    def test_render_readme_content_and_tone(self):
        countries = {f'{chr(65 + i // 26)}{chr(65 + i % 26)}': 1 for i in range(54)}
        valid_codes = sorted(fresh_readme.fresh_servers.COUNTRY_NAMES)[:54]
        countries = {code: (40 if i < 2 else 10) for i, code in enumerate(valid_codes)}
        countries['DE'] = 40
        fresh_summary = {
            'schema': 1,
            'checked_at': '2026-12-23T13:15:03Z',
            'published': 1308,
            'countries': countries,
        }
        proxies_summary = {
            'checked_at': '2026-12-23T13:22:29Z',
            'published': 149,
            'kinds': {'http': 109, 'socks5': 40},
            'countries': {'DE': 2},
        }
        md = fresh_readme.render_readme(
            fresh_summary,
            proxies_summary,
            best_ms={'DE': 45},
            proxy_kinds={'http': 109, 'socks5': 40},
        )
        first_line = md.splitlines()[0]
        self.assertIn('Proxy Workbench', first_line)
        self.assertIn('free VPN with one button', first_line)
        self.assertIn('a star helps others to find the list', first_line.lower())
        self.assertIn('https://proxyworkbench.com/servers.html', first_line)
        self.assertIn(f'1308 servers, {len(countries)} countries, 149 proxies', md)
        self.assertIn('2026-12-23 13:15 UTC', md)
        self.assertIn('raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt', md)
        self.assertIn('cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt', md)
        self.assertIn('proxies/http.txt', md)
        self.assertIn('proxies/socks5.txt', md)
        self.assertIn('servers/DE.txt', md)
        self.assertIn('🇩🇪 Germany', md)
        self.assertIn('45 ms', md)
        for app in ('Proxy Workbench', 'Hiddify', 'v2rayN', 'Clash', 'curl'):
            self.assertIn(app, md)
        self.assertIn('Strangers own these servers', md)
        self.assertIn('passwords', md)
        self.assertIn('bank', md)
        self.assertNotIn('!', md)
        self.assertNotIn('—', md)

    def test_readme_counts_machines_and_names_the_open_lists(self):
        def row(named, asked, answered):
            return {'named': named, 'asked': asked, 'answered': answered, 'alone': 0, 'alone_answered': 0}
        summary = {
            'checked_at': '2027-01-02T12:00:00Z', 'published': 9, 'countries': {'DE': 9}, 'machines': {'DE': 4, 'XX': 7},
            'sources': {'f0rc3run': row(900, 890, 870), 'openproxylist': row(0, 0, 0), 'v2go': row(1600, 1500, 1400),
                        'mahsa-mci': row(29, 27, 19), 'mahsa-mtn': row(28, 26, 18),
                        'nobody-knows-it': row(5, 5, 5), 'barabama': 'broken', 'ss-collector': row(1, 1, 2)},
        }
        md = fresh_readme.render_readme(summary, None)
        self.assertIn('Behind them are 4 different machines.', md)
        table = md.split('## Where the servers come from\n', 1)[1].split('## How to use', 1)[0]
        self.assertEqual([line for line in table.splitlines() if line.startswith('| [')], [
            '| [Danialsamadi/v2go](https://github.com/Danialsamadi/v2go) | 1600 | 1500 | 1400 |',
            '| [F0rc3Run/F0rc3Run](https://github.com/F0rc3Run/F0rc3Run) | 900 | 890 | 870 |',
            '| [mahsanet/MahsaFreeConfig](https://github.com/mahsanet/MahsaFreeConfig), mahsa-mci | 29 | 27 | 19 |',
            '| [mahsanet/MahsaFreeConfig](https://github.com/mahsanet/MahsaFreeConfig), mahsa-mtn | 28 | 26 | 18 |',
            '| [roosterkid/openproxylist](https://github.com/roosterkid/openproxylist) | did not arrive | 0 | 0 |',
        ])
        self.assertNotIn('!', md)
        self.assertNotIn('—', md)
        for broken in ({}, {'machines': [], 'sources': []}, {'machines': {'DE': True}, 'sources': {'v2go': {'named': -1}}}):
            plain = fresh_readme.render_readme({'published': 1, 'countries': {'DE': 1}, **broken}, None)
            self.assertNotIn('different machine', plain)
            self.assertNotIn('Where the servers come from', plain)

    def test_render_readme_handles_partial_snapshots(self):
        only_servers = fresh_readme.render_readme(
            {'checked_at': '2026-12-23T12:00:00Z', 'published': 1, 'countries': {'DE': 1}},
            None,
        )
        self.assertIn('1 server, 1 country, 0 proxies', only_servers)
        self.assertNotIn('!', only_servers)
        self.assertNotIn('—', only_servers)

        only_proxies = fresh_readme.render_readme(
            None,
            {'checked_at': '2026-12-23T12:00:00Z', 'published': 1, 'kinds': {'http': 1, 'socks5': 0}, 'countries': {'US': 1}},
        )
        self.assertIn('0 servers, 0 countries, 1 proxy', only_proxies)
        self.assertNotIn('!', only_proxies)
        self.assertNotIn('—', only_proxies)

    def test_build_branch_files_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, out_dir = root / 'new', root / 'out'
            new_dir.mkdir()
            (new_dir / 'fresh.txt').write_text(
                '\n'.join([
                    'ss://a@1.1.1.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20110%20ms',
                    _make_vmess('🇩🇪 Germany 65 ms'),
                    'vless://u@1.1.1.2:443#%F0%9F%87%AF%F0%9F%87%B5%20Japan%20180%20ms',
                ]) + '\n',
                encoding='utf-8',
            )
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1,
                'checked_at': '2026-12-23T13:15:00Z',
                'asked': 10, 'opened': 4, 'answered': 3, 'published': 3,
                'countries': {'DE': 2, 'JP': 1},
            }), encoding='utf-8')
            (new_dir / 'proxies.txt').write_text(
                'http://45.1.1.1:8080\nsocks5://45.1.1.2:1080\n',
                encoding='utf-8',
            )
            (new_dir / 'proxies.json').write_text(json.dumps({
                'checked_at': '2026-12-23T13:22:00Z',
                'asked': 10, 'opened': 2, 'answered': 2, 'published': 2,
                'kinds': {'http': 1, 'socks5': 1},
                'countries': {'DE': 1, 'JP': 1},
            }), encoding='utf-8')

            info = fresh_readme.build_branch_files(new_dir, None, out_dir)
            self.assertEqual(info['countries'], 2)
            self.assertEqual(info['proxy_kinds'], {'http': 1, 'socks5': 1})
            self.assertEqual(info['badges'], 6)
            self.assertTrue((out_dir / 'README.md').is_file())
            self.assertTrue((out_dir / 'proxies.json').is_file())
            self.assertTrue((out_dir / 'servers' / 'DE.txt').is_file())
            self.assertTrue((out_dir / 'servers' / 'JP.txt').is_file())
            self.assertTrue((out_dir / 'proxies' / 'http.txt').is_file())
            self.assertTrue((out_dir / 'proxies' / 'socks5.txt').is_file())
            self.assertTrue((out_dir / 'servers' / 'badge.svg').is_file())
            merged = json.loads((out_dir / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(merged['best_ms'], {'DE': 65, 'JP': 180})
            de_lines = (out_dir / 'servers' / 'DE.txt').read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(de_lines), 2)
            self.assertTrue(de_lines[1].startswith('vmess://'))

    def test_build_branch_files_merges_full_country_files_and_caps_at_400(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, prev_dir, out_dir = root / 'new', root / 'prev', root / 'out'
            (new_dir / 'servers').mkdir(parents=True)
            (prev_dir / 'servers').mkdir(parents=True)
            fresh_lines = [
                f'trojan://pw@45.10.{i}.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20{100 + i}%20ms'
                for i in range(100)
            ]
            full_de = [
                f'trojan://pw@46.{i // 200}.{i % 200}.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20{50 + i}%20ms'
                for i in range(420)
            ]
            (new_dir / 'fresh.txt').write_text('\n'.join(fresh_lines) + '\n', encoding='utf-8')
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1, 'checked_at': '2026-12-23T13:15:00Z',
                'asked': 500, 'opened': 420, 'answered': 420, 'published': 100,
                'countries': {'DE': 100},
            }), encoding='utf-8')
            (new_dir / 'servers' / 'DE.txt').write_text('\n'.join(full_de) + '\n', encoding='utf-8')
            (new_dir / 'servers' / 'XX.txt').write_text(full_de[0] + '\n', encoding='utf-8')
            (new_dir / 'servers' / 'evil.txt').write_text(full_de[0] + '\n', encoding='utf-8')
            fresh_readme.build_branch_files(new_dir, None, out_dir)
            de_out = (out_dir / 'servers' / 'DE.txt').read_text(encoding='utf-8').splitlines()
            self.assertEqual(de_out, full_de[:400])
            self.assertFalse((out_dir / 'servers' / 'XX.txt').exists())
            self.assertFalse((out_dir / 'servers' / 'evil.txt').exists())
            readme = (out_dir / 'README.md').read_text(encoding='utf-8')
            self.assertIn('| 🇩🇪 Germany | 400 | 50 ms |', readme)

            # When new_dir has no servers update, previous country files stay intact.
            only_prx = root / 'only_prx'
            only_prx.mkdir()
            (only_prx / 'proxies.txt').write_text('http://45.1.1.1:8080\n', encoding='utf-8')
            (only_prx / 'proxies.json').write_text(json.dumps({
                'checked_at': '2026-12-23T13:30:00Z',
                'asked': 1, 'opened': 1, 'answered': 1, 'published': 1,
                'kinds': {'http': 1, 'socks5': 0}, 'countries': {'DE': 1},
            }), encoding='utf-8')
            out_prev = root / 'out_prev'
            fresh_readme.build_branch_files(only_prx, out_dir, out_prev)
            self.assertEqual(len((out_prev / 'servers' / 'DE.txt').read_text(encoding='utf-8').splitlines()), 400)

    @unittest.skipUnless(SAMPLE_DIR.is_dir(), 'local fresh2 example data not present')
    def test_build_branch_files_with_real_example_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'out'
            fresh_readme.build_branch_files(SAMPLE_DIR, None, out_dir)
            readme = (out_dir / 'README.md').read_text(encoding='utf-8')
            self.assertIn('1308 servers, 54 countries, 149 proxies', readme)
            self.assertNotIn('!', readme)
            self.assertNotIn('—', readme)
            country_files = list((out_dir / 'servers').glob('[A-Z][A-Z].txt'))
            self.assertEqual(len(country_files), 54)
            total_lines = sum(len(p.read_text(encoding='utf-8').splitlines()) for p in country_files)
            self.assertEqual(total_lines, 1308)
            http_lines = (out_dir / 'proxies' / 'http.txt').read_text(encoding='utf-8').splitlines()
            socks_lines = (out_dir / 'proxies' / 'socks5.txt').read_text(encoding='utf-8').splitlines()
            self.assertEqual((len(http_lines), len(socks_lines)), (109, 40))

    def test_hostile_titles_never_reach_readme_badges_or_file_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, out_dir = root / 'new', root / 'out'
            new_dir.mkdir()
            (new_dir / 'fresh.txt').write_text(
                '\n'.join([
                    'vless://u@198.51.100.1:443#%F0%9F%87%A9%F0%9F%87%AA%20%3Cscript%3Ealert(1)%3C%2Fscript%3E%20BUY%20VIP%20t.me%2Fspam%20..%2F..%2Fevil%2042%20ms',
                    _make_vmess('🇯🇵 [click](https://evil.example) | ![x](https://evil.example/a.png) <svg onload=alert(1)> 77 ms'),
                    'trojan://pw@198.51.100.3:443#%F0%9F%87%BD%F0%9F%87%BD%20../../etc/passwd%2010%20ms',
                    'ss://a@198.51.100.4:443#%F0%9F%87%AA%F0%9F%87%BA%20BUY%20VIP%2011%20ms',
                    'vless://u@198.51.100.5:443#%F0%9F%87%A9%F0%9F%87%AA%20BUY%20VIP%0D%0A%3Cscript%3Ealert(2)%3C%2Fscript%3E',
                ]) + '\n',
                encoding='utf-8',
            )
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1,
                'checked_at': '<script>alert(1)</script>',
                'asked': 5,
                'opened': 5,
                'answered': 5,
                'published': 2,
                'countries': {
                    'DE': 1,
                    'JP': 1,
                    '../../pwn': 5,
                    '<svg onload=1>': 3,
                    'XX': 9,
                    'EU': 4,
                    'US': True,
                },
                'best_ms': {
                    '../../pwn': 10,
                    'DE': True,
                },
            }), encoding='utf-8')
            (new_dir / 'proxies.txt').write_text('http://45.1.1.1:8080\n', encoding='utf-8')
            (new_dir / 'proxies.json').write_text(json.dumps({
                'checked_at': '2026-12-23T13:22:00Z',
                'asked': 1,
                'opened': 1,
                'answered': 1,
                'published': True,
                'kinds': {'http': 1, 'socks5': 0},
                'countries': {'DE': 1, 'XX': True},
            }), encoding='utf-8')

            fresh_readme.build_branch_files(new_dir, None, out_dir)

            allowlist = {
                'README.md', 'fresh.txt', 'fresh.json', 'proxies.txt', 'proxies.json', 'history.json',
                'proxies/http.txt', 'proxies/socks5.txt',
                'servers/badge.svg', 'servers/countries.svg', 'servers/checked.svg',
                'servers/badge.ru.svg', 'servers/countries.ru.svg', 'servers/checked.ru.svg',
            }
            rel_files = {p.relative_to(out_dir).as_posix() for p in out_dir.rglob('*') if p.is_file()}
            country_files = set()
            for rel in rel_files:
                if rel in allowlist:
                    continue
                match = re.fullmatch(r'servers/([A-Z]{2})\.txt', rel)
                self.assertIsNotNone(match, f'Unexpected file name: {rel}')
                code = match.group(1)
                self.assertIn(code, fresh_readme.fresh_servers.COUNTRY_NAMES, f'Invalid country file: {rel}')
                country_files.add(code)
            self.assertEqual(country_files, {'DE', 'JP'})

            readme = (out_dir / 'README.md').read_text(encoding='utf-8')
            self.assertIn('🇩🇪 Germany', readme)
            self.assertIn('🇯🇵 Japan', readme)
            self.assertIn('42 ms', readme)
            self.assertIn('77 ms', readme)
            for forbidden in ('<script', 'alert(', 'BUY VIP', 't.me/spam', '../', 'evil.example',
                              'onload', 'passwd', 'pwn', '[click]', 'True', 'XX', 'EU'):
                self.assertNotIn(forbidden, readme, f'Hostile token leaked into README: {forbidden!r}')

            svg_files = sorted((out_dir / 'servers').glob('*.svg'))
            self.assertEqual(len(svg_files), 6)
            for svg_path in svg_files:
                body = svg_path.read_text(encoding='utf-8')
                ElementTree.fromstring(body)
                for forbidden in ('<script', 'alert', 'BUY VIP', 't.me', '../', 'evil', 'onload', 'True'):
                    self.assertNotIn(forbidden, body, f'Hostile token leaked into {svg_path.name}: {forbidden!r}')

            history_body = (out_dir / 'history.json').read_text(encoding='utf-8')
            history_doc = json.loads(history_body)
            self.assertEqual(history_doc['schema'], 1)
            for forbidden in ('<script', 'alert(', 'BUY VIP', 't.me/spam', '../', 'evil.example',
                              'onload', 'passwd', 'pwn', '[click]', 'True', 'XX', 'EU'):
                self.assertNotIn(forbidden, history_body, f'Hostile token leaked into history.json: {forbidden!r}')

    def test_readme_survival_line_and_history_merge(self):
        md_with = fresh_readme.render_readme(
            {'checked_at': '2026-12-23T12:00:00Z', 'published': 10, 'countries': {'DE': 10}},
            None,
            survival={'tested': 300, 'alive': 216},
        )
        self.assertIn('Of the servers checked three hours ago 72 % still work.', md_with)
        self.assertIn('history.json', md_with)
        self.assertNotIn('!', md_with)
        self.assertNotIn('—', md_with)

        md_without = fresh_readme.render_readme(
            {'checked_at': '2026-12-23T12:00:00Z', 'published': 10, 'countries': {'DE': 10}},
            None,
        )
        self.assertNotIn('checked three hours ago', md_without)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, prev_dir, out_dir = root / 'new', root / 'prev', root / 'out'
            new_dir.mkdir(); prev_dir.mkdir()
            (new_dir / 'fresh.txt').write_text(
                'vless://u@198.51.100.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2080%20ms\n',
                encoding='utf-8',
            )
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1,
                'checked_at': '2026-12-23T12:00:00Z',
                'asked': 100, 'opened': 40, 'answered': 30, 'published': 1,
                'countries': {'DE': 1},
            }), encoding='utf-8')
            (new_dir / 'survival.json').write_text(json.dumps({
                'checked_at': '2026-12-23T12:00:00Z',
                'tested': 200, 'alive': 150, 'pct': 75,
            }), encoding='utf-8')
            (prev_dir / 'history.json').write_text(json.dumps({
                'schema': 1,
                'rows': [{
                    't': '2026-12-23T09:00:00Z',
                    'asked': 90, 'opened': 35, 'servers': 1, 'proxies': 0, 'countries': 1,
                    'protocols': {'vless': 1},
                }],
            }), encoding='utf-8')
            info = fresh_readme.build_branch_files(new_dir, prev_dir, out_dir)
            self.assertEqual(info['history_rows'], 2)
            summary = json.loads((out_dir / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(summary['protocols'], {'vless': 1})
            self.assertEqual(summary['survival'], {'tested': 200, 'alive': 150, 'pct': 75})
            history = json.loads((out_dir / 'history.json').read_text(encoding='utf-8'))
            self.assertEqual(len(history['rows']), 2)
            self.assertEqual(history['rows'][1]['survival'], {'tested': 200, 'alive': 150})
            readme = (out_dir / 'README.md').read_text(encoding='utf-8')
            self.assertIn('Of the servers checked three hours ago 75 % still work.', readme)

            # Corrupt previous history.json still produces a valid single-row history.json.
            corrupt_dir, out2 = root / 'corrupt', root / 'out2'
            corrupt_dir.mkdir()
            (corrupt_dir / 'history.json').write_text('{not json', encoding='utf-8')
            info2 = fresh_readme.build_branch_files(new_dir, corrupt_dir, out2)
            self.assertEqual(info2['history_rows'], 1)


if __name__ == '__main__':
    unittest.main()
