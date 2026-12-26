"""Offline tests for `proxy-workbench where` inventory, drift detection and new VPN guides."""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n, project_sign
from proxy_workbench.cli import where
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]


class WhereInventoryTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def test_real_package_has_no_unexplained_hosts(self):
        data = where.inventory()
        self.assertEqual(data['unexplained'], [])
        hosts = {row['host'] for row in data['entries']}
        non_contacted = {row['host'] for row in data['not_contacted']}
        for expected in ('api.github.com', '1.1.1.1', 'speed.cloudflare.com', 'download.db-ip.com', 'bash.ws'):
            self.assertIn(expected, hosts)
        for excluded in ('explorer.ooni.org', 'metadata.google.internal', 'fixture.invalid',
                         'use-application-dns.net', 'www.vpngate.net'):
            self.assertNotIn(excluded, hosts)
            self.assertIn(excluded, non_contacted)
        for row in data['entries']:
            self.assertTrue(row['host'])
            self.assertTrue(row['group'])
            self.assertIn(row['when'], ('background', 'on_demand'))
            self.assertTrue(row['purpose'])
            self.assertTrue(row['sources'])

    def test_new_undocumented_host_is_reported_as_unexplained(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (tmp / 'sample.py').write_text("URL = 'https://new-host.where-test.net/api'\n", encoding='utf-8')
        data = where.inventory(package=tmp)
        self.assertIn('new-host.where-test.net', data['unexplained'])

    def test_frozen_inventory_includes_compiled_destinations_and_background_downloads(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (tmp / 'sources.json').write_text('["https://github.com/list"]')
        with patch.object(sys, 'frozen', True, create=True):
            data = where.inventory(package=tmp)
        hosts = {row['host']: row for row in data['entries']}
        for name in ('api.github.com', 'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'):
            self.assertEqual(hosts[name]['when'], 'background')
        self.assertIn('bash.ws', hosts)
        self.assertIn('explorer.ooni.org', {row['host'] for row in data['not_contacted']})

    def test_a_list_cannot_hide_automatic_update_requests(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (tmp / 'sources.json').write_text('["https://github.com/list"]')
        (tmp / 'source.py').write_text("URL = 'https://github.com/releases/latest'")
        data = where.inventory(package=tmp)
        row, = data['entries']
        self.assertEqual(row['when'], 'background')
        self.assertEqual(set(row['sources']), {'source.py', 'sources.json'})

    def test_untrusted_files_cannot_inject_terminal_controls(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        data = tmp / 'data'
        data.mkdir()
        (data / 'dns-regions.json').write_text(json.dumps({'resolvers': [{'dot': 'dns.example.org\x1b[2J'}]}))
        with self.assertRaises(ValueError):
            where.inventory(package=tmp)

    def test_package_file_size_is_bounded(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        big = tmp / 'large.py'
        big.write_text('#' * (3 * 1024 * 1024))
        with self.assertRaises(ValueError):
            where.inventory(package=tmp)

    @unittest.skipUnless(sys.platform != 'win32', 'creating symbolic links may require Windows developer mode')
    def test_symlink_is_not_read_as_package_source(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        package = tmp / 'folder'
        package.mkdir()
        target = tmp / 'outside.py'
        target.write_text("URL = 'https://outside.example.org/list'")
        (package / 'sample.py').symlink_to(target)
        with self.assertRaises(ValueError):
            where.inventory(package=package)

    def test_cli_where_text_and_json_in_both_languages(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for lang in ('ru', 'en'):
            with patch.object(i18n, 'LANG', lang):
                out, err = io.StringIO(), io.StringIO()
                with (patch.object(project_sign, 'use'),
                      contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
                    status = entry.main(['where', '--data', str(home)])
                self.assertEqual(status, 0, err.getvalue())
                text = out.getvalue()
                self.assertIn('api.github.com', text)
                self.assertNotIn('\u2014', text)
                if lang == 'ru':
                    self.assertIn('Всего постоянных адресов', text)
                else:
                    self.assertIn('Total permanent addresses', text)

        out, err = io.StringIO(), io.StringIO()
        with (patch.object(project_sign, 'use'),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            status = entry.main(['where', '--json', '--data', str(home)])
        self.assertEqual(status, 0, err.getvalue())
        body = json.loads(out.getvalue())
        self.assertEqual(body['unexplained'], [])
        self.assertTrue(body['entries'])

        out, err = io.StringIO(), io.StringIO()
        with (patch.object(project_sign, 'use'),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            status = entry.main(['where', 'unexpected', '--data', str(home)])
        self.assertEqual(status, 2)


class NewGuidesTests(unittest.TestCase):
    def test_new_vpn_guides_follow_frontmatter_and_style_rules(self):
        en_end = 'Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'
        ru_end = 'Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'
        pairs = (
            ('certificate-errors.md', 'certificate-errors.ru.md', 'both', '6.7'),
            ('trust-and-checks.md', 'trust-and-checks.ru.md', 'open', '13.5'),
        )
        for en_name, ru_name, entrance, order in pairs:
            for name, lang, end in ((en_name, 'en', en_end), (ru_name, 'ru', ru_end)):
                path = ROOT / 'docs' / 'vpn' / name
                text = path.read_text(encoding='utf-8')
                self.assertNotIn('\u2014', text, name)
                self.assertTrue(text.rstrip().endswith(end), name)
                fm = text.split('---', 2)[1]
                self.assertIn('layout: guide', fm)
                self.assertIn(f'lang: {lang}', fm)
                self.assertIn(f'entrance: {entrance}', fm)
                self.assertIn(f'order: {order}', fm)
                # Ensure unique order across docs/start and docs/vpn for the same entrance & lang
                hits = []
                for folder in ('start', 'vpn'):
                    for other in (ROOT / 'docs' / folder).glob('*.md'):
                        raw = other.read_text(encoding='utf-8')
                        if not raw.startswith('---\n'):
                            continue
                        other_fm = dict(re.findall(r'^(lang|entrance|order):\s*(.+?)\s*$', raw.split('---', 2)[1], re.M))
                        if (other_fm.get('lang'), other_fm.get('entrance'), other_fm.get('order')) == (lang, entrance, order):
                            hits.append(other.name)
                self.assertEqual(hits, [name], hits)
