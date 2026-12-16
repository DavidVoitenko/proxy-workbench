"""Offline regression checks for the optional macOS AdGuard Home verification."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.offline_guard import offline_network

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'packaging'), *sys.path]):
    import verify_adguard as lab


class AdGuardLiveChecks(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.spawn = self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')))

    def test_require_sandbox_and_pinned_bytes_before_unpacking(self):
        archive = self.root / 'archive.zip'
        archive.write_bytes(b'wrong release')
        with patch.object(sys, 'platform', 'linux'), self.assertRaisesRegex(RuntimeError, 'sandbox_unavailable'):
            lab.run(archive)
        with patch.object(lab, 'ZipFile', side_effect=AssertionError('must check digest first')):
            with self.assertRaisesRegex(ValueError, 'archive_mismatch'):
                lab.unpack(archive, self.root)
        self.assertEqual(list(self.root.iterdir()), [archive])

    def test_cli_changes_exception_and_checks_server_copy(self):
        cache = self.root / 'data/filters'
        cache.mkdir(parents=True)
        copy = cache / '1.txt'
        for exception, expected in (('next', b'ads.lab.test\nexact.lab.test\n|*.ads.lab.test|\n'),
                                    ('ads', b'exact.lab.test\nnext.lab.test\n|*.ads.lab.test|\n')):
            export, digest = lab.export(self.root, exception)
            self.assertEqual(export.read_bytes(), expected)
            self.assertEqual(digest, hashlib.sha256(expected).hexdigest())
            with self.assertRaisesRegex(RuntimeError, 'import_mismatch'):
                lab.verify_import(self.root, digest)
            copy.write_bytes(export.read_bytes())
            lab.verify_import(self.root, digest)

    def test_server_uses_only_fixture_and_private_file(self):
        self.spawn.side_effect = OSError('sandbox refused')
        with self.assertRaisesRegex(OSError, 'sandbox refused'):
            with lab.serve(self.root, self.root / 'AdGuardHome', 65321):
                self.fail('unexpected server')
        self.spawn.assert_called_once()
        command = self.spawn.call_args.args[0]
        self.assertEqual(command[:4], ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(self.root), '-p'])
        self.assertIn('(deny network*)', command[4])
        self.assertEqual([line for line in command[4].splitlines() if 'network-outbound' in line],
                         ['(allow network-outbound (remote ip "localhost:65321"))'])
        self.assertIn('--no-check-update', command)
        config = json.loads((self.root / 'AdGuardHome.yaml').read_text())
        self.assertTrue(config['http']['address'].startswith('127.0.0.1:'))
        self.assertEqual(config['dns']['bind_hosts'], ['127.0.0.1'])
        for key in ('upstream_dns', 'bootstrap_dns', 'local_ptr_upstreams'):
            self.assertEqual(config['dns'][key], ['127.0.0.1:65321'])
        self.assertEqual(config['dns']['fallback_dns'], [])
        self.assertEqual(config['filters'], [])
        self.assertEqual(config['filtering']['safe_fs_patterns'], [str(self.root / lab.RULES_PATH)])
