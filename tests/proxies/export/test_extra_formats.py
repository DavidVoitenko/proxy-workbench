"""Structural parse, security and fail-closed tests for the 5 extra export formats."""
from __future__ import annotations

import configparser
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from proxy_workbench.proxies.export import formats, service

ROOT = Path(__file__).resolve().parents[3]
CONVERTERS = ROOT / 'examples' / 'converters'
LABEL_RE = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')

SAMPLE_ROWS = [
    {'proxy': 'http://alice:secret@198.51.100.1:8080', 'country': 'de'},
    {'proxy': 'socks5h://203.0.113.2:1080', 'country': 'NL'},
    {'proxy': 'socks4://192.0.2.3:4145', 'country': 'invalid'},
    {'proxy': 'http://[2001:db8::1]:3128', 'country': 'JP'},
    {'proxy': 'http://198.51.100.9:80;deny all;'},
    {'proxy': 'http://198.51.100.9:80\nserver evil:1'},
    {'proxy': 'ftp://198.51.100.9:21'},
]


def _load_converter(name: str):
    path = CONVERTERS / f'{name}.py'
    spec = importlib.util.spec_from_file_location(f'conv_{name}', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ExtraFormatsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, {'PROXY_WORKBENCH_SIGN': 'off'}))

    def test_playwright_format_and_empty_fail_closed(self):
        data = json.loads(service.render_playwright(SAMPLE_ROWS))
        self.assertEqual(data, [
            {'server': 'http://198.51.100.1:8080'},
            {'server': 'socks5://203.0.113.2:1080'},
            {'server': 'http://[2001:db8::1]:3128'},
        ])
        self.assertNotIn('secret', json.dumps(data))
        # `launch(proxy=list[0])` of an empty list would start a browser without a proxy.
        self.assertEqual(json.loads(service.render_playwright([])), [{'server': 'http://127.0.0.1:9'}])

    def test_prometheus_file_sd_format_and_labels(self):
        data = json.loads(service.render_prometheus_sd(SAMPLE_ROWS))
        self.assertEqual(len(data), 4)
        for group in data:
            self.assertEqual(set(group), {'targets', 'labels'})
            self.assertIsInstance(group['targets'], list)
            self.assertEqual(len(group['targets']), 1)
            for key, value in group['labels'].items():
                self.assertRegex(key, LABEL_RE)
                self.assertIsInstance(value, str)
        self.assertEqual(data[0]['labels'], {'proxy_protocol': 'http', 'proxy_country': 'DE'})
        self.assertEqual(data[1]['labels'], {'proxy_protocol': 'socks5', 'proxy_country': 'NL'})
        self.assertEqual(data[2]['labels'], {'proxy_protocol': 'socks4'})
        self.assertEqual(data[3]['targets'], ['[2001:db8::1]:3128'])
        self.assertNotIn('secret', json.dumps(data))
        self.assertEqual(json.loads(service.render_prometheus_sd([])), [])

    def test_surge_format_parses_as_ini_and_fails_closed(self):
        text = service.render_surge(SAMPLE_ROWS)
        self.assertNotIn('DIRECT', text)
        self.assertNotIn('secret', text)
        self.assertNotIn('deny all', text)
        parser = configparser.ConfigParser(allow_no_value=True, delimiters=('=',))
        parser.optionxform = str
        parser.read_string(text)
        self.assertEqual(set(parser.sections()), {'Proxy', 'Proxy Group', 'Rule'})
        self.assertEqual(len(parser['Proxy']), 3)
        self.assertIn('FINAL,auto', text)
        empty = service.render_surge([])
        self.assertIn('FINAL,REJECT', empty)
        self.assertNotIn('DIRECT', empty)

    def test_threeproxy_format_parses_directives_and_fails_closed(self):
        text = service.render_threeproxy(SAMPLE_ROWS)
        self.assertNotIn('secret', text)
        self.assertNotIn('evil', text)
        parents = [line for line in text.splitlines() if line.startswith('parent ')]
        self.assertEqual(parents, [
            'parent 250 http 198.51.100.1 8080',
            'parent 250 socks5 203.0.113.2 1080',
            'parent 250 socks4 192.0.2.3 4145',
            'parent 250 http 2001:db8::1 3128',
        ])
        self.assertEqual(sum(int(line.split()[1]) for line in parents), 1000)
        self.assertIn('proxy -p3128 -i127.0.0.1', text)
        empty = service.render_threeproxy([])
        self.assertIn('deny *', empty)
        self.assertNotIn('allow *', empty)

    def test_threeproxy_one_group_even_at_weight_boundary(self):
        convert = _load_converter('threeproxy').convert
        for size in (1, 2, 3, 7, 1000, 1001):
            with self.subTest(size=size):
                rows = [f'http://192.0.2.1:{i + 1}' for i in range(size)]
                text = formats.threeproxy(rows, limit=size)
                self.assertEqual(text, convert(rows) + '\n')
                self.assertEqual(text, formats.threeproxy(rows))
                weights = [int(line.split()[1]) for line in text.splitlines() if line.startswith('parent ')]
                self.assertEqual(len(weights), min(size, 1000))
                self.assertGreaterEqual(min(weights), 1)
                self.assertEqual(sum(weights), 1000)

    def test_threeproxy_deduplicates_before_limiting(self):
        rows = ['socks5h://192.0.2.8:1080', 'socks5://192.0.2.8:1080',
                'http://[2001:0db8::1]:80', 'http://[2001:db8::1]:80', 'http://192.0.2.9:80']
        parents = [line for line in formats.threeproxy(rows, limit=2).splitlines() if line.startswith('parent ')]
        self.assertEqual(parents, ['parent 500 socks5 192.0.2.8 1080', 'parent 500 http 2001:db8::1 80'])

    def test_threeproxy_rejects_ambiguous_and_unsafe_parents(self):
        empty = 'nscache 65536\nauth iponly\ndeny *\nproxy -p3128 -i127.0.0.1\n'
        self.assertEqual(formats.threeproxy([]), empty)
        self.assertEqual(formats.threeproxy(['http://192.0.2.1:80'], limit=-1), empty)
        for host in ('0.0.0.0', '::', '[::]', '[::ffff:0.0.0.0]', '0x0', '0', '0.0', '[fe80::1%25en0]',
                     'a:b@example.org', 'a..b', 'a-.b', '-a', 'a' * 64, '$file', '999.0.0.1', '[::1]junk'):
            with self.subTest(host=host):
                self.assertEqual(formats.threeproxy([f'http://{host}:80']), empty)

    def test_threeproxy_enables_acl_and_does_not_downgrade_https_parents(self):
        convert = _load_converter('threeproxy').convert
        for proxies in ([], ['http://192.0.2.1:8080'], ['https://192.0.2.1:443']):
            for text in (service.render_threeproxy([{'proxy': p} for p in proxies]), convert(proxies)):
                with self.subTest(proxies=proxies, text=text):
                    lines = text.splitlines()
                    self.assertIn('auth iponly', lines)
                    rule = 'allow *' if proxies and proxies[0].startswith('http://') else 'deny *'
                    self.assertLess(lines.index('auth iponly'), lines.index(rule))
                    self.assertNotIn('parent 1000 http 192.0.2.1 443', lines)

    def test_nginx_stream_balanced_braces_and_fail_closed(self):
        text = service.render_nginx_stream(SAMPLE_ROWS)
        self.assertNotIn('secret', text)
        self.assertNotIn('evil', text)
        self.assertEqual(text.count('{'), text.count('}'))
        depth = 0
        for ch in text:
            depth += (ch == '{') - (ch == '}')
            self.assertGreaterEqual(depth, 0)
        self.assertEqual(depth, 0)
        # A port that gives now an HTTP and now a SOCKS proxy works with no client at all.
        groups = dict(re.findall(r'upstream proxy_workbench_(\w+) \{\n((?:        server \S+;\n)+)    \}', text))
        self.assertEqual({kind: re.findall(r'server (\S+);', body) for kind, body in groups.items()}, {
            'http': ['198.51.100.1:8080', '[2001:db8::1]:3128'],
            'socks5': ['203.0.113.2:1080'], 'socks4': ['192.0.2.3:4145']})
        self.assertEqual(re.findall(r'listen (\S+);\n\s+proxy_pass proxy_workbench_(\w+);', text), [
            ('127.0.0.1:3128', 'http'), ('127.0.0.1:1080', 'socks5'), ('127.0.0.1:1081', 'socks4')])
        empty = service.render_nginx_stream([])
        self.assertEqual(empty.count('{'), empty.count('}'))
        self.assertIn('        deny all;\n        return "";\n', empty)
        self.assertNotIn('proxy_pass', empty)

    def test_example_converters_match_and_run_cli(self):
        raw_lines = [row['proxy'] for row in SAMPLE_ROWS]
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'proxies.txt'
            src.write_text('\n'.join(raw_lines) + '\n', encoding='utf-8')
            for name in ('playwright', 'prometheus_sd', 'surge', 'threeproxy', 'nginx_stream'):
                with self.subTest(converter=name):
                    mod = _load_converter(name)
                    converted = mod.convert(raw_lines)
                    file_converted = mod.convert(src.read_text(encoding='utf-8').splitlines())
                    self.assertNotIn('evil', converted)
                    self.assertNotIn('evil', file_converted)
                    proc = subprocess.run(
                        [sys.executable, str(CONVERTERS / f'{name}.py'), str(src)],
                        capture_output=True, text=True, encoding='utf-8', check=True, timeout=15,
                    )
                    self.assertEqual(proc.stdout.strip(), file_converted.strip())
                    if name == 'playwright':
                        self.assertEqual(len(json.loads(converted)), 3)
                    elif name == 'prometheus_sd':
                        self.assertEqual(len(json.loads(converted)), 4)
                    elif name == 'surge':
                        self.assertIn('FINAL,auto', converted)
                    elif name == 'threeproxy':
                        parents = [line for line in converted.splitlines() if line.startswith('parent ')]
                        self.assertEqual(parents, [
                            'parent 334 socks5 203.0.113.2 1080',
                            'parent 333 socks4 192.0.2.3 4145',
                            'parent 333 http 2001:db8::1 3128',
                        ])
                    elif name == 'nginx_stream':
                        self.assertEqual(converted.count('{'), converted.count('}'))

    def test_formats_limit_respected(self):
        self.assertEqual(len(json.loads(formats.playwright(SAMPLE_ROWS, limit=1))), 1)
        self.assertEqual(len(json.loads(formats.prometheus_sd(SAMPLE_ROWS, limit=2))), 2)

    def test_zero_limit_stays_fail_closed(self):
        self.assertEqual(json.loads(formats.playwright(SAMPLE_ROWS, limit=0)), [{'server': 'http://127.0.0.1:9'}])
        self.assertEqual(json.loads(formats.prometheus_sd(SAMPLE_ROWS, limit=0)), [])
        self.assertIn('FINAL,REJECT', formats.surge(SAMPLE_ROWS, limit=0))
        self.assertIn('deny *', formats.threeproxy(SAMPLE_ROWS, limit=0))
        self.assertIn('deny all;', formats.nginx_stream(SAMPLE_ROWS, limit=0))


class SignTests(unittest.TestCase):
    def test_files_with_comments_lead_to_the_project_and_json_stays_clean(self):
        from proxy_workbench.proxies.export import programs
        signed = {'3proxy', 'squid', 'nginx', 'glider', 'proxychains', 'surge', 'curl'}
        for rows in ([], ['http://192.0.2.1:80']):
            for key in programs.PROGRAM_MAP:
                with self.subTest(key=key, rows=rows):
                    with mock.patch.dict(os.environ, {'PROXY_WORKBENCH_SIGN': 'on'}):
                        text = programs.render_program(key, rows).content
                    with mock.patch.dict(os.environ, {'PROXY_WORKBENCH_SIGN': 'off'}):
                        plain = programs.render_program(key, rows).content
                    self.assertNotIn('github.com', plain)
                    found = [line for line in text.splitlines() if 'github.com' in line]
                    self.assertEqual(len(found), int(key in signed))
                    self.assertTrue(all(line.startswith('# ') for line in found))
                    self.assertEqual([line for line in text.splitlines() if line not in found], plain.splitlines())


if __name__ == '__main__':
    unittest.main()
