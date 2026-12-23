"""Validate the launcher's private command channel without booting any guest."""

from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest

from tests.support.offline_guard import offline_network


SOURCE = Path(__file__).resolve().parents[2] / 'packaging/vm_lab/IsolatedLinux.swift'


class LauncherContract(unittest.TestCase):
    def test_interactive_is_opt_in_and_does_not_add_devices(self):
        source = SOURCE.read_text()
        self.assertIn('args.count == 7 && args.last == "--interactive"', source)
        self.assertIn('interactive ? try CommandInput() : nil', source)
        self.assertIn('fileHandleForReading: commands?.guest, fileHandleForWriting: .standardOutput', source)
        self.assertIn('loader.commandLine = "console=hvc0 rdinit=/init panic=-1"', source)
        for group in ('network', 'storage', 'directorySharing', 'socket', 'graphics'):
            self.assertIn(f'config.{group}Devices = []', source)
        self.assertNotIn('FileHandle.standardInput', source)


# Compile only the actual command channel and a reader for its guest endpoint.
# There is deliberately no Virtualization import, boot input or VM in this test.
HARNESS = r"""
signal(SIGPIPE, SIG_IGN)
do {
    let input = try CommandInput()
    input.start { ok in
        let fd = input.guest.fileDescriptor
        guard fcntl(fd, F_SETFL, O_NONBLOCK) == 0 else { exit(70) }
        var bytes = [UInt8](repeating: 0, count: 512)
        let count = bytes.withUnsafeMutableBytes { Darwin.read(fd, $0.baseAddress, $0.count) }
        if count > 0 { FileHandle.standardOutput.write(Data(bytes.prefix(count))) }
        exit(ok ? 0 : 65)
    }
    dispatchMain()
} catch {
    exit(77)
}
"""


@unittest.skipUnless(sys.platform == 'darwin' and platform.machine() == 'arm64' and
                     Path('/usr/bin/swiftc').is_file(), 'requires local Apple Silicon Swift compiler')
class LauncherInput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        home = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.binary = home / 'input'
        code = SOURCE.read_text().split('private final class CommandInput', 1)[1]
        code = code.split('// These format checks', 1)[0]
        source = home / 'main.swift'
        source.write_text('import Darwin\nimport Foundation\nprivate final class CommandInput' + code + HARNESS)
        subprocess.run(['/usr/bin/swiftc', '-target', 'arm64-apple-macos12.0', '-module-cache-path',
                        str(home / 'modules'), str(source), '-o', str(cls.binary)], timeout=120, check=True)

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def check(self, sent, expected, code=65):
        result = subprocess.run([self.binary], input=sent, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, code, result.stderr[:300])
        self.assertEqual(result.stdout, expected)
        self.assertEqual(result.stderr, b'')

    def test_python_anonymous_pipe_and_explicit_stop(self):
        stream = b'STATUS\nSTART\nSTATUS\nAPPLY\nSTATUS\nSTOP\n'
        self.check(stream, stream, 0)
        self.check(b'STOP\nSTART\n', b'STOP\n', 0)
        self.check(b'STATUS\n' * 24 + b'STOP\n', b'STATUS\n' * 24 + b'STOP\n', 0)

    def test_stdin_loss_requests_stop_once_without_partial_input(self):
        for sent in (b'', b'STAR', b'STOP'):
            self.check(sent, b'STOP\n')
        self.check(b'START\nSTAT', b'START\nSTOP\n')

    def test_malformed_input_is_never_forwarded(self):
        for invalid in (b'\n', b'\x00', b'\xff', b'START\r\n', b'start\n', b' APPLY\n',
                        b'START /tmp/file\n', b'START;STOP\n', b'S' * 4096):
            with self.subTest(prefix=invalid[:12]):
                self.check(b'STATUS\n' + invalid + b'APPLY\n', b'STATUS\nSTOP\n')

    def test_rejects_file_and_null_stdin(self):
        with tempfile.TemporaryFile() as stream:
            stream.write(b'START\nSTOP\n')
            stream.seek(0)
            for source in (stream, subprocess.DEVNULL):
                reply = subprocess.run([self.binary], stdin=source, capture_output=True, timeout=5)
                self.assertEqual(reply.returncode, 77, reply.stderr[:300])
                self.assertFalse(reply.stdout)
