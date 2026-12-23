"""Discover the isolated Rust socket tests in the normal offline suite.

Cargo runs with an empty, temporary CARGO_HOME and target directory, so the
build proves it needs no network, registry index or cached crate.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from tests.support.offline_guard import offline_network

CRATE = Path(__file__).resolve().parents[2] / 'native' / 'vpn-helper'
SEAM = CRATE / 'peer' / 'src' / 'lib.rs'


def cargo(command, *tool_args, home, target, timeout=180):
    env = dict(os.environ, CARGO_HOME=home, CARGO_TARGET_DIR=target, CARGO_NET_OFFLINE='true')
    return subprocess.run(
        ['cargo', command, '--offline', '--locked', '--workspace', '--all-targets', '--', *tool_args],
        cwd=CRATE, env=env, timeout=timeout,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


class HelperSourceTests(unittest.TestCase):
    def test_lockfile_has_only_local_path_packages(self):
        lock = (CRATE / 'Cargo.lock').read_text(encoding='utf-8')
        self.assertEqual(sorted(re.findall(r'^name = "(.+)"$', lock, re.M)), ['vpn-helper', 'vpn-helper-peer'])
        self.assertNotIn('source =', lock)
        self.assertNotIn('checksum =', lock)

    def test_unsafe_code_is_confined_to_the_documented_seam(self):
        for path in [*CRATE.glob('src/**/*.rs'), *CRATE.glob('tests/**/*.rs')]:
            text = path.read_text(encoding='utf-8')
            self.assertIn('#![forbid(unsafe_code)]', text, path)
            self.assertEqual(text.count('unsafe'), text.count('forbid(unsafe_code)'), path)
        seam = SEAM.read_text(encoding='utf-8')
        # Two foreign blocks and two calls, each call justified.
        self.assertEqual(seam.count('unsafe extern "C"'), 2)
        self.assertEqual(seam.count('unsafe {'), 2)
        self.assertEqual(seam.count('// SAFETY:'), 2)
        code = '\n'.join(line.split('//')[0] for line in seam.splitlines())
        self.assertIsNone(re.search(r'\b(libc|nix|Command|exec\w*|set\w*id|chmod|chown)\b', code))


@unittest.skipUnless(os.name == 'posix' and shutil.which('cargo'), 'requires Unix and Cargo')
class HelperProtocolTests(unittest.TestCase):
    def run_cargo(self, *args):
        # Cargo's CARGO_TARGET_TMPDIR is part of the Unix socket path.
        # Shard workspaces can exceed sockaddr_un.sun_path on macOS and Linux.
        with offline_network(), tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory(dir='/tmp') as target:
            return cargo(*args, home=home, target=target)

    def test_command_admission_and_real_peer_identity(self):
        result = self.run_cargo('test')
        self.assertEqual(result.returncode, 0, result.stdout)
        for name in ('socket_pair_with_the_real_uid_is_admitted',
                     'socket_pair_with_a_wrong_uid_is_refused_without_consuming_the_attempt',
                     'kernel_uid_matches_an_independent_source',
                     'unconnected_socket_and_non_socket_fail_closed'):
            self.assertRegex(result.stdout, rf'test (tests::)?{name} \.\.\. ok')

    def test_clippy_is_clean(self):
        if subprocess.run(['cargo', 'clippy', '--version'], capture_output=True).returncode != 0:
            self.skipTest('requires cargo clippy')
        result = self.run_cargo('clippy', '-D', 'warnings')
        self.assertEqual(result.returncode, 0, result.stdout)
