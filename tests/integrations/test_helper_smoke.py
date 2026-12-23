"""A separate Rust consumer checks the Python wire format over an inherited Unix socket."""
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.native.test_vpn_helper import CRATE


# Test-only observer. No peer override, listener or privileged command.
OBSERVER = r"""
#![forbid(unsafe_code)]
use std::os::fd::AsFd;
use std::os::unix::net::UnixStream;
use vpn_helper::{Command, Gate, Role};

fn main() {
    let uid = std::env::args().nth(1).unwrap().parse().unwrap();
    let mut gate = Gate::new(uid, Role::Observer, None);
    let id = gate.confirm(Command::Status, [0x5a; 32]).unwrap();
    let stream = UnixStream::from(std::io::stdin().as_fd().try_clone_to_owned().unwrap());
    match gate.receive(stream) {
        Ok(op) if op.id() == id && op.command() == Command::Status => println!("status"),
        Err(_) => println!("denied"),
        _ => panic!("unexpected operation"),
    }
}
"""


@unittest.skipUnless(sys.platform == 'darwin' or
                     (sys.platform == 'linux' and platform.machine() in ('x86_64', 'aarch64')),
                     'requires macOS or Linux x86_64/aarch64')
@unittest.skipUnless(shutil.which('cargo'), 'requires Cargo')
class HelperSmokeTests(unittest.TestCase):
    def test_external_observer_reads_one_python_frame(self):
        with offline_network(), tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            root = Path(tmp)
            target = root / 'target'
            # Let Cargo locate both library crates. Their hashed output
            # directories depend on the Cargo version and the build layout.
            crate = root / 'helper'
            shutil.copytree(CRATE, crate, ignore=shutil.ignore_patterns('target', '.git'))
            (crate / 'examples' / 'observer.rs').write_text(OBSERVER, encoding='utf-8')
            built = subprocess.run(
                ['cargo', 'build', '--offline', '--locked', '--example', 'observer',
                 '--message-format=json'],
                cwd=crate, env=dict(os.environ, CARGO_HOME=root / 'home', CARGO_TARGET_DIR=target,
                                    CARGO_NET_OFFLINE='true'),
                capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(built.returncode, 0, built.stderr + built.stdout)
            artifacts = (json.loads(line) for line in built.stdout.splitlines())
            observer, = (Path(item['executable']) for item in artifacts
                         if item.get('reason') == 'compiler-artifact' and item.get('executable')
                         and item['target']['name'] == 'observer' and 'example' in item['target']['kind'])
            self.assertTrue(observer.resolve(strict=True).is_relative_to(target.resolve(strict=True)))

            uid = os.geteuid()
            for expected_uid, token, verdict in (
                (uid, b'Z' * 32, 'status'),
                (uid ^ 1, b'Z' * 32, 'denied'),
                (uid, b'Z' * 31 + b'X', 'denied'),
            ):
                with self.subTest(verdict=verdict, same_uid=uid == expected_uid):
                    client, server = socket.socketpair()
                    with client, server:
                        client.sendall(struct.pack('!4sQB64x32s', b'PWH1', 1, 4, token))
                        client.shutdown(socket.SHUT_WR)
                        result = subprocess.run(
                            [observer, str(expected_uid)], stdin=server, capture_output=True,
                            cwd=root, text=True, timeout=10, check=True,
                        )
                    self.assertEqual(result.stdout, verdict + '\n')
                    self.assertEqual(result.stderr, '')
