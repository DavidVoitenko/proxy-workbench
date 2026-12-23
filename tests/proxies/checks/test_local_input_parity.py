"""The collect and test commands should read the same local proxy lists."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p


A, B, C, D = ('http://192.0.2.1:8080', 'socks5://edge.invalid:1080',
              'http://192.0.2.3:8080', 'http://192.0.2.4:8080')
MARKER = 'private-fixture-marker'


class LocalInputParityTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.calls = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)

    def client(self, proxy, config):
        def respond(request):
            self.calls.append(proxy)
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

    def cli(self, command, files, *options, expected=0):
        args = [command, '--data', str(self.data), '--allow-private-endpoints', '--json', *options]
        for path in files:
            args.extend(['--input', str(path)])
        if command == 'collect':
            args.append('--no-sources')
        else:
            args.extend(['--url', 'https://service.invalid/check', '--workers', '1', '--rate', '0',
                         '--attempts', '1', '--prefilter', '0'])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(args)
        self.assertNotIn(MARKER, out.getvalue() + err.getvalue())
        self.assertEqual(code, expected, err.getvalue())
        return json.loads(out.getvalue())

    def collected(self):
        with closing(p.open_db(self.data / db.DB_FILENAME)) as conn:
            return [r[0] for r in p.collection_candidates(conn, db.PUBLIC_COLLECTION_ID)]

    def test_a_person_learns_what_happened_to_the_list(self):
        listed, out, err = self.home / 'own.txt', io.StringIO(), io.StringIO()
        listed.write_text(f'{A}\nnot a proxy\nhttp://me:word@192.0.2.9:3128\n')
        with redirect_stdout(out), redirect_stderr(err):
            __main__.main(['collect', '--data', str(self.data), '--allow-private-endpoints', '--no-sources',
                           '--input', str(listed)])
            self.assertRegex(err.getvalue(), '(Lines skipped in your list|пропущено строк): 2')
            self.assertRegex(err.getvalue(), '(without a login|без логина)')
            # `scan` does not read a list, and "0/0" alone does not say what to do instead.
            __main__.main(['scan', '--data', str(self.home / 'empty'), '--input', str(listed),
                           '--url', 'https://service.invalid/check'])
        self.assertIn('run --no-sources --input', err.getvalue())

    def test_multiple_lists_keep_first_addresses_and_strip_only_separated_comments(self):
        first = self.home / f'{MARKER}.txt'
        first.write_bytes((
            '192.0.2.1:08080\r\n'
            f'  # {MARKER}\r\n \t\r\n'
            f'socks5://EDGE.invalid.:01080\t# {MARKER}\r\n'
            f'http://user:{MARKER}@192.0.2.8:8080\r\n'
            f'http://192.0.2.9:8080#{MARKER}\r\n'
        ).encode('utf-8-sig'))
        second = self.home / 'second.txt'
        second.write_bytes((f'{C} # примечание\r\n\r\n{B}\r\n{D}\t# {MARKER}\r\n'
                            f'192.0.2.4:8080 # repeat\r\n').encode('utf-8-sig'))
        files = [first, second]
        direct = self.cli('test', files)
        self.assertEqual([item['proxy'] for item in direct['items']], [A, B, C, D])
        self.assertEqual((direct['unique'], direct['duplicates'], direct['invalid']), (4, 2, 2))
        self.assertCountEqual(self.calls, [A, B, C, D])
        summary = self.cli('collect', files)
        self.assertCountEqual(self.collected(), self.calls)
        self.assertEqual((summary['raw_rows'], summary['added'], summary['collection_size']), (8, 4, 4))
        self.assertEqual(summary['budget']['bytes'], sum(path.stat().st_size for path in files))
        saved = (self.data / 'sources-report.json').read_text(encoding='utf-8')
        self.assertNotIn(MARKER, saved)
        self.assertEqual([(s['rows'], s['invalid']) for s in json.loads(saved)['sources']], [(4, 2), (4, 0)])

    def test_duplicates_between_files_do_not_spend_the_item_budget(self):
        first, second = self.home / 'a.txt', self.home / 'b.txt'
        first.write_bytes(f'{A} # first\r\n'.encode('utf-8-sig'))
        prefix = f'192.0.2.1:08080\t# same\r\n# comment\r\n{B} # next\r\n{C}\r\n'.encode('utf-8-sig')
        second.write_bytes(prefix + D.encode())
        summary = self.cli('collect', [first, second], '--max-items', '2')
        self.assertEqual(summary['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
        self.assertEqual(summary['budget']['bytes'], first.stat().st_size + len(prefix))
        self.assertEqual(summary['budget']['items'], 2)
        self.assertCountEqual(self.collected(), [A, B])

    def test_byte_budget_counts_bom_comments_and_both_crlf_bytes(self):
        path = self.home / 'budget.txt'
        prefix = f'# список\r\n\r\n{A}\t# {MARKER}\r\n'.encode('utf-8-sig')
        path.write_bytes(prefix + f'{C}\r\n'.encode())
        for cap, expected in ((len(prefix) - 1, []), (len(prefix), [A])):
            with self.subTest(cap=cap):
                summary = self.cli('collect', [path], '--collect-max-bytes', str(cap))
                self.assertEqual(summary['budget']['bytes'], cap)
                self.assertEqual(summary['budget']['exhausted'], ['SOURCE_BYTE_BUDGET'])
                self.assertEqual(self.collected(), expected)
        # A direct check validates the entire file before sending its first request.
        bad = self.cli('test', [path], '--source-max-bytes', str(path.stat().st_size - 1), expected=2)
        self.assertEqual(bad['error'], 'INVALID_INPUT')
        self.assertEqual(self.calls, [])
