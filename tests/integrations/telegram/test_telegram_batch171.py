"""Offline CLI and page checks for the owner's saved SOCKS5 results."""
import base64
import hashlib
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
from tests.integrations.telegram.test_telegram_profile139 import Page


class TelegramBatchTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = folder / 'PRIVATE-fresh.json'
        self.target = folder / 'PRIVATE-page.html'
        self.now = int(time.time())
        row = dict(proxy='socks5://owned.invalid:1080', country='DE', checked_at=self.now - 10,
                   valid_until=self.now + 300, latency_ms=127, min_target_reliability=1)
        self.rows = [
            row,
            dict(row, proxy='socks5://[2001:db8::1]:8090', latency_ms=9.5,
                 checked_at=self.now - 300, valid_until=self.now + 1000),
            dict(row, proxy='socks5://192.0.2.1:8080', latency_ms=9.5),
        ]
        self.source.write_text(exportsvc.render_current_results(self.rows, 'json'), encoding='utf-8')

    def cli(self, *args, error=None):
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'telegram-profile',
                               '--file', self.source, '--output', self.target, *args],
                              capture_output=True, timeout=15, cwd=Path(__file__).resolve().parents[3])
        self.assertEqual(proc.returncode, 2 if error else 0)
        if error:
            self.assertEqual(proc.stdout, b'')
            self.assertEqual(json.loads(proc.stderr), dict(error=error))
        else:
            self.assertEqual(proc.stderr, b'')
            self.assertEqual(json.loads(proc.stdout), dict(written=True, format='html',
                                                           telegram_tested=False, count=3))

    def test_explicit_opt_in_and_no_overwrite(self):
        self.cli('--confirm', error='one_result_required')
        self.cli('--batch', error='confirmation_required')
        self.assertFalse(self.target.exists())
        self.cli('--batch', '--confirm')
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        content = self.target.read_bytes()
        self.cli('--batch', '--confirm', error='output_exists')
        self.assertEqual(self.target.read_bytes(), content)

    @unittest.skipUnless(shutil.which('node'), 'node needed to run the bundled browser encoder')
    def test_cli_sorted_links_times_and_every_qr(self):
        self.cli('--batch', '--confirm')
        page = Page(self.target)
        self.assertEqual(page.links, [
            'tg://socks?server=2001%3Adb8%3A%3A1&port=8090',
            'tg://socks?server=192.0.2.1&port=8080',
            'tg://socks?server=owned.invalid&port=1080',
        ])
        digest = base64.b64encode(hashlib.sha256(page.script.encode()).digest()).decode()
        self.assertIn("default-src 'none'", page.policy)
        self.assertIn("script-src 'sha256-" + digest + "'", page.policy)
        html = self.target.read_text(encoding='utf-8')
        self.assertNotIn('PRIVATE', html)
        sections = [text.split('</section>')[0] for text in html.split('<section>')[1:]]
        self.assertEqual(len(sections), 3)
        for section, index in zip(sections, (1, 2, 0)):
            row = self.rows[index]
            self.assertIn(row['proxy'].removeprefix('socks5://'), section)
            self.assertIn(f"{row['latency_ms']} ms", section)
            self.assertEqual(section.count('<div '), 1)
            self.assertEqual(section.count('<a '), 1)
            for label, stamp in [('Checked', row['checked_at']),
                                 ('Measurement expires', min(row['valid_until'], row['checked_at'] + 900))]:
                self.assertIn(label + time.strftime(' %Y-%m-%d %H:%M:%S UTC', time.gmtime(stamp)), section)
        script = 'const links = ' + json.dumps(page.links) + ';' + """
          const sections = links.map(href => ({
            qr: {},
            querySelector(tag) {
              if (tag === 'a') return { getAttribute(name) { if (name === 'href') return href; } };
              if (tag === 'div') return this.qr;
            }
          }));
          const document = {querySelectorAll(tag) { if (tag === 'section') return sections; }};
        """ + page.script + "\nprocess.stdout.write(JSON.stringify(sections.map(s => s.qr.innerHTML)));"
        self.assertEqual([web.decode_qr(svg) for svg in json.loads(web.node_ok(script))], page.links)

    def test_one_bad_row_aborts_the_whole_export(self):
        for edit in [
            dict(proxy='socks5://user:PRIVATE@owned.invalid:1234'), dict(proxy='http://owned.invalid:8080'),
            dict(proxy='socks5://127.1:80'), dict(proxy='socks5://' + 'a.' * 95 + 'invalid:1080'),
            dict(password='PRIVATE'), dict(min_target_reliability=0), dict(checked_at=self.now + 100),
            dict(valid_until=self.now), dict(checked_at=self.now - 900),
            dict(latency_ms=None), dict(latency_ms=False), dict(latency_ms=-1), dict(latency_ms=float('inf')),
            dict(proxy=self.rows[0]['proxy']),
        ]:
            rows = [*self.rows[:2], dict(self.rows[2], **edit)]
            self.source.write_text(json.dumps(rows), encoding='utf-8')
            with self.subTest(edit=edit), self.assertRaises(profile.ProfileError):
                profile.export(self.source, self.target, confirmed=True, batch=True)
            self.assertFalse(self.target.exists())
        self.source.write_text(json.dumps(rows).replace('"country":', '"country":"PRIVATE","country":'),
                               encoding='utf-8')
        self.cli('--batch', '--confirm', error='invalid_result')
        self.assertFalse(self.target.exists())

    def test_batch_limit_and_single_mode_without_latency(self):
        rows = [dict(self.rows[0], proxy=f'socks5://owned.invalid:{1080 + i}') for i in range(33)]
        for invalid in [[], rows]:
            self.source.write_text(json.dumps(invalid), encoding='utf-8')
            with self.assertRaisesRegex(profile.ProfileError, 'invalid_batch_size'):
                profile.export(self.source, self.target, confirmed=True, batch=True)
        self.source.write_text(json.dumps(rows[:32]), encoding='utf-8')
        profile.export(self.source, self.target, confirmed=True, batch=True)
        self.assertEqual(len(Page(self.target).links), 32)
        self.source.write_text(json.dumps([dict(rows[0], latency_ms=None)]), encoding='utf-8')
        single = self.target.with_name('single.html')
        profile.export(self.source, single, confirmed=True)
        self.assertEqual(Page(single).links, ['tg://socks?server=owned.invalid&port=1080'])

    def test_source_replaced_edited_or_expired_during_render(self):
        render = profile._page

        def change(results):
            page = render(results)
            if replace:
                other = self.source.with_suffix('.new')
                other.write_bytes(self.source.read_bytes())
                other.replace(self.source)
            else:
                self.source.write_bytes(self.source.read_bytes().replace(b'1080', b'1081'))
            return page

        for replace in [True, False]:
            with patch.object(profile, '_page', change), self.assertRaisesRegex(profile.ProfileError, 'source_changed'):
                profile.export(self.source, self.target, confirmed=True, batch=True)
            self.assertFalse(self.target.exists())
        with patch.object(profile, 'time') as clock:
            clock.time.side_effect = [self.now, self.now + 300]
            with self.assertRaisesRegex(profile.ProfileError, 'stale_result'):
                profile.export(self.source, self.target, confirmed=True, batch=True)
        self.assertFalse(self.target.exists())
