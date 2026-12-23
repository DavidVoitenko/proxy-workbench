"""Private offline rendering from a synthetic Fresh download. Never open a proxy link."""
import base64
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.integrations.telegram import profile
from tests.support import web_support as web
from tests.support.offline_guard import offline_network


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.script = ''
        self.in_script = False
        self.policy = ''
        self.feed(path.read_text(encoding='utf-8'))
        self.close()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if 'src' in fields or (tag != 'a' and 'href' in fields):
            raise AssertionError('external resource')
        if tag == 'a':
            self.links.append(fields['href'])
        if tag == 'script':
            self.in_script = True
        if fields.get('http-equiv') == 'Content-Security-Policy':
            self.policy = fields['content']

    def handle_data(self, data):
        if self.in_script:
            self.script += data

    def handle_endtag(self, tag):
        if tag == 'script':
            self.in_script = False


class TelegramProfileTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.folder / 'PRIVATE-fresh.json'
        self.target = self.folder / 'PRIVATE-profile.html'
        self.now = int(time.time())
        self.row = dict(proxy='socks5://owned.invalid:1080', country='DE', checked_at=self.now - 10,
                        valid_until=self.now + 300, latency_ms=27, min_target_reliability=1)
        self.source.write_text(exportsvc.render_current_results([self.row], 'json'), encoding='utf-8')

    def cli(self, *args, error=None):
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.integrations.telegram.profile',
                               '--file', self.source, '--output', self.target, *args],
                              capture_output=True, timeout=15, cwd=Path(__file__).resolve().parents[3])
        self.assertEqual(proc.returncode, 2 if error else 0)
        for marker in (b'PRIVATE', b'owned.invalid', b'1080', b'socks5://', b'tg://'):
            self.assertNotIn(marker, proc.stdout + proc.stderr)
        if error:
            self.assertEqual(proc.stdout, b'')
            self.assertEqual(json.loads(proc.stderr), dict(error=error))
        else:
            self.assertEqual(proc.stderr, b'')
            self.assertEqual(json.loads(proc.stdout), dict(written=True, format='html', telegram_tested=False))

    def test_explicit_consent_private_output_and_no_overwrite(self):
        self.cli(error='confirmation_required')
        self.cli('--confirm', '--file', self.source, error='invalid_arguments')
        self.assertFalse(self.target.exists())
        self.cli('--confirm')
        self.assertEqual(Page(self.target).links, ['tg://socks?server=owned.invalid&port=1080'])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        content = self.target.read_bytes()
        self.cli('--confirm', error='output_exists')
        self.assertEqual(self.target.read_bytes(), content)

    @unittest.skipUnless(shutil.which('node'), 'node needed to run the bundled browser encoder')
    def test_decode_the_qr_generated_by_the_final_page(self):
        for index, (server, expected) in enumerate((
                ('192.0.2.1', '192.0.2.1'), ('[2001:db8::1]', '2001%3Adb8%3A%3A1'),
                ('owned.invalid', 'owned.invalid'))):
            self.target = self.folder / f'private-{index}.html'
            row = dict(self.row, proxy=f'socks5://{server}:1080')
            self.source.write_text(exportsvc.render_current_results([row], 'json'), encoding='utf-8')
            profile.export(self.source, self.target, confirmed=True)
            page = Page(self.target)
            digest = base64.b64encode(hashlib.sha256(page.script.encode()).digest()).decode()
            self.assertIn("default-src 'none'", page.policy)
            self.assertIn("script-src 'sha256-" + digest + "'", page.policy)
            self.assertEqual(page.links, [f'tg://socks?server={expected}&port=1080'])
            # Node receives only the page script and synthetic DOM via stdin.
            script = 'const href = ' + json.dumps(page.links[0]) + ';' + """
              const elements = {telegram:{getAttribute(name) { if (name === 'href') return href; }}, qr:{}};
              const document = {getElementById(id) { return elements[id]; }};
            """ + page.script + "\nprocess.stdout.write(elements.qr.innerHTML);"
            self.assertEqual(web.decode_qr(web.node_ok(script)), page.links[0])

    def test_incomplete_ambiguous_stale_or_unsafe_inputs_never_publish(self):
        bad_rows = [[], [self.row, self.row], [self.row, dict(self.row, min_target_reliability=None)]]
        for edit in (dict(checked_at=self.now + 90), dict(checked_at=self.now - 900),
                     dict(valid_until=self.now), dict(checked_at=True), dict(checked_at=0),
                     dict(min_target_reliability=None), dict(min_target_reliability=0),
                     dict(min_target_reliability=float('nan')), dict(min_target_reliability=True),
                     dict(password='PRIVATE'), dict(country='PRIVATE')):
            bad_rows.append([dict(self.row, **edit)])
        for uri in ('http://owned.invalid:80', 'socks5h://owned.invalid:1080', 'socks5://127.1:8888',
                    'socks5://user:PRIVATE@owned.invalid:1080', 'socks5://owned.invalid:1080/#PRIVATE',
                    'socks5://[::ffff:192.0.2.1]:1080', 'socks5://owned.invalid:1080?secret=PRIVATE',
                    'socks5://' + ('a' * 61 + '.') * 3 + 'invalid:1080'):
            bad_rows.append([dict(self.row, proxy=uri)])
        for index, rows in enumerate(bad_rows):
            self.source.write_text(json.dumps(rows), encoding='utf-8')
            with self.subTest(case=index), self.assertRaises(profile.ProfileError):
                profile.export(self.source, self.target, confirmed=True)
            self.assertFalse(self.target.exists())
        self.source.write_text(json.dumps([self.row]).replace('"proxy":', '"proxy":"PRIVATE","proxy":'))
        self.cli('--confirm', error='invalid_result')
        self.assertFalse(self.target.exists())

    def test_expiry_during_render_and_non_boolean_consent(self):
        with self.assertRaisesRegex(profile.ProfileError, 'confirmation_required'):
            profile.export(self.source, self.target, confirmed=1)
        with patch.object(profile, 'time') as clock:
            clock.time.side_effect = [self.now, self.row['valid_until']]
            with self.assertRaisesRegex(profile.ProfileError, 'stale_result'):
                profile.export(self.source, self.target, confirmed=True)
        self.assertFalse(self.target.exists())
