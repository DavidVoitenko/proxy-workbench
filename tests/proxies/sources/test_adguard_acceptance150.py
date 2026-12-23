"""Offline acceptance of the published-list CLI and AdGuard Home text export."""
from contextlib import closing, redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.__main__ import main
from tests.support.offline_guard import offline_network


SOURCE = (b'\xef\xbb\xbf! synthetic preset\r\n'
          b'||Ads.Example.TEST.^\r\n'
          b'0.0.0.0 exact.example.test skip.example.test\r\n'
          b'*.cdn.example.test\r\n'
          b'EXACT.example.test.\r\n'
          b'pixel.ads.example.test\r\n'
          b'@@||exact.example.test^\r\n'
          b'||ignored.example.test^$third-party\r\n')
SNAPSHOT = (b'{"block":["ads.example.test","exact.example.test","*.ads.example.test","*.cdn.example.test"],'
            b'"exceptions":[],"kind":"proxy-workbench-domain-blocklist","schema":1}\n')
RULES = (b'ads.example.test\nexact.example.test\n'
         b'|*.ads.example.test|\n|*.cdn.example.test|\n')


def sha(data):
    return hashlib.sha256(data).hexdigest()


class AdGuardAcceptance(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.exceptions = self.root / 'exceptions.txt'
        self.exceptions.write_bytes(b'skip.example.test\n')
        self.snapshot = self.root / 'blocklist.json'
        self.output = self.root / 'workbench-dns.txt'
        self.preset = ('preset', '--name', 'adguard', '--download', '--except-file', self.exceptions)
        self.export = ('dns-export', '--list', self.snapshot, '--output', self.output)
        self.body = SOURCE
        self.stream = self.enterContext(patch('httpx.stream', side_effect=self.reply))

    def reply(self, method, url, **options):
        self.assertEqual(method, 'GET')
        self.assertEqual(url, 'https://adguardteam.github.io/HostlistsRegistry/assets/filter_1.txt')
        self.assertFalse(options['follow_redirects'])
        self.assertFalse(options['trust_env'])
        return closing(httpx.Response(200, stream=httpx.ByteStream(self.body),
                                      headers={'Content-Type': 'text/plain; charset=utf-8',
                                               'Content-Length': str(len(self.body))}))

    def cli(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = main(['domain-blocklist', *map(str, args)])
        self.assertEqual(status, 2 if error else 0, (args, out.getvalue(), err.getvalue()))
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue())['error'], error)
        else:
            self.assertEqual(err.getvalue(), '')
            return json.loads(out.getvalue())

    def test_select_confirm_check_and_export_identical_bytes(self):
        catalog = self.cli('preset')
        self.assertEqual(set(catalog['presets']), {'adguard', 'lite', 'unified'})
        self.assertFalse(catalog['downloaded'])
        self.cli('preset', '--name', 'adguard', error='explicit_download_required')
        self.cli(*self.preset, '--output', self.snapshot, error='invalid_arguments')
        self.stream.assert_not_called()

        preview = self.cli(*self.preset)
        self.assertFalse(preview['written'])
        self.assertEqual(list(self.root.iterdir()), [self.exceptions])
        self.assertEqual(preview['sample'], json.loads(SNAPSHOT)['block'])
        self.assertEqual(preview['source_sha256'], sha(SOURCE))
        reviewed = preview['sha256']
        self.assertEqual(reviewed, sha(SNAPSHOT))
        self.assertEqual(preview['report']['result'], dict(patterns=4, exact=2, subdomain_patterns=2,
                                                           duplicates=1, redundant=1, excepted=1))
        self.assertEqual(preview['report']['sources'][0]['unsupported'], {
            'list_exception_ignored': {'count': 1, 'lines': [7]}, 'modifier': {'count': 1, 'lines': [8]}})
        self.assertEqual(preview['report']['exceptions']['removed_blocks'], 1)
        save = (*self.preset, '--confirm-sha256', reviewed, '--output', self.snapshot)
        self.assertEqual(self.cli(*save), dict(preview, written=True))
        self.assertEqual(self.snapshot.read_bytes(), SNAPSHOT)
        for label, blocked in (('exact', True), ('child.exact', False), ('ads', True), ('deep.a.ads', True),
                               ('cdn', False), ('a.cdn', True), ('skip', False), ('ignored', False)):
            target = label + '.example.test'
            self.assertIs(self.cli('check', target, '--list', self.snapshot)['blocked'], blocked, target)
        result = self.cli(*self.export, '--confirm-sha256', reviewed)
        self.assertEqual(result, dict(rules=4, sha256=sha(RULES), written=True))
        self.assertEqual(self.output.read_bytes(), RULES)
        copy = self.root / 'again.txt'
        self.assertEqual(self.cli('dns-export', '--list', self.snapshot, '--output', copy), result)
        self.assertEqual(copy.read_bytes(), RULES)
        self.assertEqual(self.stream.call_count, 2)

    def test_changed_rules_and_replaced_snapshot_require_review(self):
        reviewed = self.cli(*self.preset)['sha256']
        save = (*self.preset, '--confirm-sha256', reviewed, '--output', self.snapshot)
        self.body += b'new.example.test\n'
        self.cli(*save, error='preview_changed')
        self.body = SOURCE
        self.exceptions.write_bytes(b'exact.example.test\n')
        self.cli(*save, error='preview_changed')
        self.assertFalse(self.snapshot.exists())
        for data in (SNAPSHOT.replace(b'exact.', b'other.'), b'\xef\xbb\xbf' + SNAPSHOT):
            self.snapshot.write_bytes(data)
            self.cli(*self.export, '--confirm-sha256', reviewed, error='preview_changed')
        self.cli(*self.export, '--confirm-sha256', 'bad', error='invalid_digest')
        self.snapshot.write_bytes(SNAPSHOT.replace(b'exact.', b'@@exact.'))
        self.cli(*self.export, error='invalid_blocklist')
        self.assertFalse(self.output.exists())

    def test_no_global_allow_for_exception_under_wildcard(self):
        self.exceptions.write_bytes(b'images.ads.example.test\n')
        preview = self.cli(*self.preset)
        self.assertEqual(preview['report']['exceptions']['kept_inside_subdomain_blocks'], 1)
        self.cli(*self.preset, '--confirm-sha256', preview['sha256'], '--output', self.snapshot)
        check = self.cli('check', 'images.ads.example.test', '--list', self.snapshot)
        self.assertEqual(check['reason'], 'user_exception')
        self.assertTrue(self.cli('check', 'other.ads.example.test', '--list', self.snapshot)['blocked'])
        self.cli(*self.export, '--confirm-sha256', preview['sha256'], error='exception_inside_subdomain_block')
        self.assertFalse(self.output.exists())

    def test_existing_files_are_preserved(self):
        original = b'owner bytes\x00\r\n'
        self.snapshot.write_bytes(original)
        self.cli(*self.preset, '--confirm-sha256', sha(SNAPSHOT), '--output', self.snapshot, error='output_exists')
        self.assertEqual(self.snapshot.read_bytes(), original)
        self.snapshot.write_bytes(SNAPSHOT)
        self.output.write_bytes(original)
        self.cli(*self.export, '--confirm-sha256', sha(SNAPSHOT), error='output_exists')
        self.assertEqual(self.output.read_bytes(), original)
        self.assertEqual(self.snapshot.read_bytes(), SNAPSHOT)
        self.assertEqual(set(self.root.iterdir()), {self.exceptions, self.snapshot, self.output})

    def test_module_entry_point_reports_preset_errors_as_json(self):
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.domain_blocklist',
                                 'preset', '--name', 'adguard'], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b'')
        self.assertEqual(json.loads(result.stderr), {'error': 'explicit_download_required'})
