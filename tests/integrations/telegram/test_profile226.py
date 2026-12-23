"""Private Telegram links. Only synthetic input and offline checks."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import ANY, patch

from proxy_workbench import __main__
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.integrations.telegram import probe as telegram_probe, profile as telegram_profile
from tests.support.offline_guard import offline_network
from tests.integrations.telegram.test_telegram_profile139 import Page


HEX = '1234abCD' * 4
OTHER = 'fbff' * 8
ENCODED = base64.urlsafe_b64encode(bytes.fromhex(OTHER)).decode('ascii')
FIRST = 'tg://proxy?server=owned.invalid&port=443&secret=' + HEX
SECOND = 'https://t.me/proxy?secret=' + ENCODED[:-2] + '&port=9443&server=2001%3Adb8%3A%3A1'
CONFIRM = ('--confirm', '--confirm-credentials')


class PrivateLinks(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home / 'PRIVATE-links.txt'
        self.target = self.home / 'PRIVATE-phone.html'
        self.save(FIRST.replace('12', '%31%32') + '\r\n' + SECOND + '\r\n')

    def save(self, text):
        self.source.write_bytes(text.encode('ascii'))
        self.source.chmod(0o600)

    def cli(self, *args, error=None, child=False):
        argv = ['telegram-profile', '--mtproto-links', str(self.source), *args]
        if child:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *argv],
                                  capture_output=True, text=True, cwd=Path(__file__).resolve().parents[3],
                                  stdin=subprocess.DEVNULL, timeout=20)
            code, out, err = proc.returncode, proc.stdout, proc.stderr
        else:
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = __main__.main(argv)
            out, err = stdout.getvalue(), stderr.getvalue()
        for marker in ('PRIVATE', 'owned.invalid', '2001:', '2001%3A', 'tg://', 'https://', HEX, HEX.lower(),
                       '%31%32', OTHER, ENCODED[:-2]):
            self.assertNotIn(marker, out + err)
        self.assertEqual(code, 2 if error else 0, err)
        if error:
            self.assertEqual(out, '')
            self.assertEqual(json.loads(err), dict(error=error))
        else:
            self.assertEqual(err, '')
            return json.loads(out)

    def test_cli_preview_export_and_reimport_canonical_links(self):
        original = self.source.read_bytes()
        preview = self.cli(child=True)
        rows = preview.pop('rows')
        self.assertEqual(preview, dict(protocol='mtproto', telegram_tested=False, handshake_tested=False))
        self.assertEqual([row['file_row'] for row in rows], [1, 2])
        for row in rows:
            self.assertEqual(set(row), {'file_row', 'token'})
            self.assertRegex(row['token'], '^mt-[a-f0-9]{32}$')
        first, second = (row['token'] for row in rows)
        args = ('--select', second, first, '--output', str(self.target), *CONFIRM)
        self.assertEqual(self.cli(*args, child=True), dict(preview, format='html', written=True, count=2))
        self.assertEqual(self.source.read_bytes(), original)
        links = Page(self.target).links
        self.assertEqual(links, ['tg://proxy?server=2001%3Adb8%3A%3A1&port=9443&secret=' + OTHER, FIRST.lower()])
        self.cli(*args, error='output_exists')
        self.save('\n'.join(links))
        self.assertEqual(len(self.cli()['rows']), 2)
        self.save(SECOND.replace(ENCODED[:-2], ENCODED.replace('=', '%3D')))
        self.assertEqual(len(self.cli()['rows']), 1)

    def test_only_selected_endpoint_checked_after_both_confirmations(self):
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1') as resolve, \
                patch.object(telegram_probe, '_exchange', return_value='response_received') as exchange:
            token = self.cli()['rows'][1]['token']
            args = ('--select', token, '--check-mtproto', '--output', str(self.target))
            for missing in ('--confirm', '--confirm-credentials', '--confirm-network'):
                flags = [flag for flag in (*CONFIRM, '--confirm-network') if flag != missing]
                self.cli(*args, *flags, error='confirmation_required')
            resolve.assert_not_awaited()
            exchange.assert_not_awaited()
            report = self.cli(*args, *CONFIRM, '--confirm-network')
            resolve.assert_awaited_once()
            self.assertEqual(resolve.await_args.args[0].host, '2001:db8::1')
            exchange.assert_awaited_once_with('127.0.0.1', 9443, bytes.fromhex(OTHER), ANY)
            self.assertEqual((report['passed'], report['rows'][0]['file_row']), (1, 2))
            self.assertEqual(len(Page(self.target).links), 1)
            self.assertNotIn(HEX.lower(), self.target.read_text(encoding='utf-8'))

    def test_mixed_unsupported_and_ambiguous_links_fail_as_one(self):
        for bad in (
            'tg://socks?server=owned.invalid&port=1080', '[]', '# comment', ' ', '\n' + FIRST,
            FIRST + '#', FIRST + '?', ' ' + FIRST, FIRST + '\t', FIRST + '&', FIRST + '&secret=' + HEX,
            FIRST + '&url=https://owned.invalid', FIRST.replace('port=', '%70ort='),
            FIRST.replace('port=443', 'server=192.0.2.1'), FIRST.replace('port=443', 'port='),
            FIRST.replace('port=443', 'port=0443'), FIRST.replace('port=443', 'port=65536'),
            FIRST.replace('owned.invalid', '127.1'), FIRST.replace('owned.invalid', 'foo%40owned.invalid'),
            FIRST.replace('owned.invalid', 'foo%00.invalid'), FIRST.replace('owned.invalid', 'localhost'),
            FIRST.replace('owned.invalid', 'owned.invalid%26other%3D1'),
            SECOND.replace('t.me', 't.me@owned.invalid'), SECOND.replace('t.me', 't.me:443'),
            SECOND.replace('t.me', 't.me.invalid'), SECOND.replace('/proxy?', '/proxy/?'),
            SECOND.replace('https:', 'http:'), SECOND.replace('https:', 'file:'),
            *(FIRST.replace(HEX, secret) for secret in ('', '%', '%XX', '%FF', '%2531' + HEX[1:], HEX + '%0A',
              HEX[:-1], HEX + '00', 'dd' + HEX, 'ee' + HEX + 'abcd', ENCODED[:-1], ENCODED[:-3] + 'x',
              base64.urlsafe_b64encode(b'\xdd' + bytes.fromhex(HEX)).decode('ascii'))),
        ):
            self.save(SECOND.replace('9443', '10443') + '\n' + bad)
            self.cli(error='invalid_mtproto_link')
        self.source.write_bytes(b'\xff')
        self.cli(error='invalid_mtproto_link')
        self.assertFalse(self.target.exists())

    def test_modes_path_privacy_and_bounded_input(self):
        with patch.object(telegram_profile, '_mtproto_source', side_effect=AssertionError):
            for args in (['--mtproto', 'PRIVATE'], ['--file', 'PRIVATE'], ['--data', 'PRIVATE'],
                         ['--mtproto-links', 'PRIVATE'], ['--batch'], ['--confirm-network'], ['--passphrase-stdin']):
                self.cli(*args, error='invalid_arguments')
        self.save(FIRST + '\n' + FIRST.replace(HEX, OTHER).replace('tg://', 'https://t.me/'))
        self.cli(error='duplicate_endpoint')
        self.save('\n'.join(FIRST.replace('443', str(i)) for i in range(1, 34)))
        self.cli(error='invalid_batch_size')
        self.save(' ' * 65537)
        self.cli(error='too_large')
        if os.name == 'posix':
            self.source.chmod(0o644)
            self.cli(error='source_not_private')
        self.source = SECOND
        self.cli(error='invalid_path')

    def test_changed_unselected_link_blocks_check_and_export(self):
        token = self.cli()['rows'][0]['token']
        self.save(FIRST.replace('12', '%31%32') + '\r\n' + SECOND.replace('9443', '9444') + '\r\n')
        with patch.object(telegram_probe, 'check', side_effect=AssertionError):
            self.cli('--select', token, '--check-mtproto', '--confirm-network', '--output', str(self.target),
                     *CONFIRM, error='selection_changed')
        self.assertFalse(self.target.exists())
