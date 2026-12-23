"""Offline import and private MTProto setup pages. Only synthetic secrets and hosts."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations.telegram import profile as telegram_profile
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.support import web_support as web
from tests.support.offline_guard import offline_network
from tests.integrations.telegram.test_telegram_profile139 import Page


SECRET = '1234AbCd' * 4
ROW = dict(server='owned.invalid', port=9443, secret=SECRET)
OTHER = dict(server='2001:db8::1', port=443, secret='cafe' * 8)
STATUS = dict(protocol='mtproto', handshake_tested=False, telegram_tested=False)
CONFIRM = ['--confirm', '--confirm-credentials']


class TelegramMTProto(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home / 'PRIVATE-mt.json'
        self.target = self.home / 'PRIVATE-phone.html'
        self.save([ROW, OTHER])

    def save(self, entries):
        self.source.write_text(json.dumps(entries), encoding='utf-8')
        self.source.chmod(0o600)

    def cli(self, *args, error=None, child=False):
        argv = ['telegram-profile', '--mtproto', str(self.source), *args]
        if child:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *argv],
                                  capture_output=True, text=True, cwd=Path(__file__).resolve().parents[2],
                                  stdin=subprocess.DEVNULL, timeout=20)
            code, out, err = proc.returncode, proc.stdout, proc.stderr
        else:
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = __main__.main(argv)
            out, err = stdout.getvalue(), stderr.getvalue()
        for marker in ('PRIVATE', ROW['server'], OTHER['server'], SECRET, SECRET.lower(), OTHER['secret'], 'tg://'):
            self.assertNotIn(marker, out + err)
        self.assertEqual(code, 2 if error else 0, err)
        if error:
            self.assertEqual(out, '')
            self.assertEqual(json.loads(err), dict(error=error))
        else:
            self.assertEqual(err, '')
            return json.loads(out)

    def tokens(self, **options):
        result = self.cli(**options)
        rows = result.pop('rows')
        self.assertEqual(result, STATUS)
        for i, row in enumerate(rows, 1):
            self.assertEqual(set(row), {'token', 'file_row'})
            self.assertEqual(row['file_row'], i)
            self.assertRegex(row['token'], '^mt-[0-9a-f]{32}$')
        return [row['token'] for row in rows]

    def write(self, *tokens, **options):
        return self.cli('--select', *tokens, '--output', str(self.target), *CONFIRM, **options)

    def test_cli_preview_selection_and_private_output(self):
        original = self.source.read_bytes()
        first, second = self.tokens(child=True)
        self.assertNotEqual(first, second)
        self.assertEqual(list(self.home.iterdir()), [self.source])
        self.assertEqual(self.write(first, child=True), dict(STATUS, count=1, written=True, format='html'))
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        text = self.target.read_text(encoding='utf-8')
        self.assertIn('plaintext MTProto secrets', text)
        self.assertIn('did not test the MTProto handshake, the Telegram app', text)
        self.assertNotIn('Recorded latency', text)
        self.assertNotIn(OTHER['secret'], text)
        page = Page(self.target)
        self.assertEqual(page.links, ['tg://proxy?server=owned.invalid&port=9443&secret=' + SECRET.lower()])
        self.assertNotIn(SECRET.lower(), page.script)
        self.assertIn("default-src 'none'", page.policy)
        digest = base64.b64encode(hashlib.sha256(page.script.encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + digest + "'", page.policy)
        self.write(second, error='output_exists')
        self.assertEqual(self.target.read_text(encoding='utf-8'), text)
        self.assertEqual(self.source.read_bytes(), original)

    @unittest.skipUnless(shutil.which('node'), 'requires Node for the bundled QR script')
    def test_decode_every_generated_qr_in_selection_order(self):
        self.save([ROW, OTHER, dict(ROW, server='192.0.2.9', port=65535)])
        first, second, third = self.tokens()
        self.assertEqual(self.write(second, third, first), dict(STATUS, count=3, written=True, format='html'))
        page = Page(self.target)
        self.assertEqual(page.links, [
            'tg://proxy?server=2001%3Adb8%3A%3A1&port=443&secret=' + OTHER['secret'],
            'tg://proxy?server=192.0.2.9&port=65535&secret=' + SECRET.lower(),
            'tg://proxy?server=owned.invalid&port=9443&secret=' + SECRET.lower(),
        ])
        script = 'const links = ' + json.dumps(page.links) + ';' + """
          const sections = links.map(href => ({
            qr: {}, querySelector(tag) {
              if (tag === 'a') return {getAttribute(name) { if (name === 'href') return href; }};
              if (tag === 'div') return this.qr;
            }
          }));
          const document = {querySelectorAll(tag) { if (tag === 'section') return sections; }};
        """ + page.script + "\nprocess.stdout.write(JSON.stringify(sections.map(s => s.qr.innerHTML)));"
        self.assertEqual([web.decode_qr(svg) for svg in json.loads(web.node_ok(script))], page.links)

    def test_explicit_ownership_disclosure_and_mode_separation(self):
        first, _ = self.tokens()
        with patch.object(telegram_profile, '_mtproto_source', side_effect=AssertionError):
            for flags in ([], CONFIRM[:1], CONFIRM[1:]):
                self.cli('--select', first, '--output', str(self.target), *flags, error='confirmation_required')
            for flags in (['--batch'], ['--passphrase-stdin'], ['--data', 'PRIVATE'], ['--file', 'PRIVATE'],
                          ['--mtproto', 'PRIVATE'], ['--confirm'], ['--confirm-credentials'],
                          ['--output', str(self.target)], ['--select', first], ['--secret', 'PRIVATE']):
                self.cli(*flags, error='invalid_arguments')
            self.write(first, first, error='invalid_arguments')
            self.write('0' * 32, error='invalid_arguments')
        self.write('mt-' + '0' * 32, error='selection_changed')
        self.assertFalse(self.target.exists())

    def test_strict_shape_and_secret_reject_whole_input(self):
        for edit in (
            dict(server=12), dict(server='127.1'), dict(server='localhost'), dict(server='[2001:db8::1]'),
            dict(server='::ffff:c000:201'), dict(server='fe80::1%eth0'), dict(server='OWNED.invalid.'),
            dict(server='owned.invalid?secret=PRIVATE'), dict(server='x@owned.invalid'), dict(server='127.0.0.01'),
            dict(port=True), dict(port='443'), dict(port=1.5), dict(port=65536), dict(port=0), dict(port=-1),
            dict(secret=123), dict(secret=SECRET[:-1]), dict(secret=SECRET[:-1] + 'g'),
            dict(secret='dd' + SECRET), dict(secret='ee' + SECRET + 'abcd'), dict(secret=SECRET + '\n'),
            dict(secret='Z' * 32), dict(tls=True), dict(url='PRIVATE'),
        ):
            self.save([OTHER, dict(ROW, **edit)])
            self.cli(error='invalid_mtproto')
        for raw in (b'\xff', b'[null]', b'[{}]', b'[{"server":"PRIVATE","server":"other.invalid",'
                    b'"port":443,"secret":"0123456789abcdef0123456789abcdef"}]'):
            self.source.write_bytes(raw)
            self.cli(error='invalid_mtproto')
        self.save([ROW, dict(ROW, secret=OTHER['secret'])])
        self.cli(error='duplicate_endpoint')
        self.save([ROW, dict(OTHER, server='ab.' * 50 + 'invalid')])
        self.cli(error='qr_too_long')
        self.assertFalse(self.target.exists())

    def test_bounded_batch_and_source(self):
        entries = [dict(ROW, port=i) for i in range(1, 34)]
        for bad in (ROW, [], entries):
            self.save(bad)
            self.cli(error='invalid_batch_size')
        self.source.write_bytes(b' ' * (64 * 1024 + 1))
        self.cli(error='too_large')
        self.save(entries[:32])
        self.write(*self.tokens())
        self.assertEqual(len(Page(self.target).links), 32)

    def test_replacement_or_edit_of_unselected_row_voids_preview(self):
        token, _ = self.tokens()
        other = self.home / 'replacement'
        other.write_bytes(self.source.read_bytes())
        other.chmod(0o600)
        other.replace(self.source)
        self.write(token, error='selection_changed')
        token, _ = self.tokens()
        self.save([ROW, dict(OTHER, secret='beef' * 8)])
        self.write(token, error='selection_changed')
        self.assertFalse(self.target.exists())

    def test_recheck_source_before_publication_and_refuse_overwrite_race(self):
        write = workspace_transfer._write_exclusive

        def change(*args):
            write(*args)
            if action == 'replace':
                other = self.home / 'replacement'
                other.write_bytes(self.source.read_bytes())
                other.chmod(0o600)
                other.replace(self.source)
            elif action == 'edit':
                self.save([ROW, dict(OTHER, port=1)])
            else:
                self.target.write_bytes(b'PRIVATE')

        for action in ('replace', 'edit', 'race'):
            with self.subTest(action=action), patch.object(workspace_transfer, '_write_exclusive', change):
                self.write(*self.tokens(), error='output_exists' if action == 'race' else 'source_changed')
                if action == 'race':
                    self.assertEqual(self.target.read_bytes(), b'PRIVATE')
                else:
                    self.assertEqual(list(self.home.iterdir()), [self.source])

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions and directory descriptors')
    def test_abort_if_destination_directory_becomes_writable_by_others(self):
        folder = self.home / 'output'
        folder.mkdir(mode=0o700)
        self.target = folder / self.target.name
        write = workspace_transfer._write_exclusive

        def change(*args):
            write(*args)
            folder.chmod(0o777)

        with patch.object(workspace_transfer, '_write_exclusive', change):
            self.write(*self.tokens(), error='unsafe_path')
        self.assertEqual(list(folder.iterdir()), [])

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions and links')
    def test_private_source_and_safe_paths(self):
        self.source.chmod(0o644)
        with patch.object(workspace_transfer, '_read_regular_file', side_effect=AssertionError):
            self.cli(error='source_not_private')
        self.source.chmod(0o400)
        token, _ = self.tokens()
        self.target = self.home / 'PRIVATE.txt'
        self.write(token, error='html_required')
        self.target = self.home / 'PRIVATE.html'
        self.target.symlink_to(self.source)
        self.write(token, error='unsafe_path')
        self.source = self.target
        self.cli(error='unsafe_path')
        self.source = self.home / 'hardlink'
        os.link(self.target.resolve(), self.source)
        self.cli(error='hardlink_refused')
        self.source = self.home / 'fifo'
        os.mkfifo(self.source)
        self.cli(error='unsafe_path')
        self.source = 'https://owned.invalid/PRIVATE'
        self.cli(error='invalid_path')
        self.source = '//owned.invalid/PRIVATE'
        self.cli(error='invalid_path')
