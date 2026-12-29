"""Unit tests for headless Linux first-start diagnostics and workflow."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
# Windows may put the WSL launcher ahead of Git Bash.
BASH = Path(os.environ['ProgramFiles']) / 'Git/bin/bash.exe' if os.name == 'nt' else 'bash'
sys.path.insert(0, str(ROOT / 'packaging'))

import linux_first_start as lfs
import verify_linux_filter
from proxy_workbench.unblock.connection import elevated_linux


def valid_report(distro='ubuntu'):
    paths = dict(
        frozen=True,
        writable=True,
        layout=dict(mode='portable', root=str(lfs.PROFILE), data=str(lfs.PROFILE / 'data')),
    )
    doctor = dict(
        ok=True,
        internet_checked=False,
        checks=[dict(name='resources', ok=True, detail='frozen')],
    )
    status = dict(ok=True, url='http://127.0.0.1:43210/')
    return b'\0'.join([
        distro.encode('ascii'),
        json.dumps(paths).encode('utf-8'),
        json.dumps(doctor).encode('utf-8'),
        json.dumps(status).encode('utf-8'),
        b'OK\n',
    ])


class LinuxFirstStartTests(unittest.TestCase):
    def test_accepts_valid_reports_for_all_distributions(self):
        for distro in ('ubuntu', 'debian', 'arch', 'linuxmint', 'fedora', 'kali', 'zorin', 'opensuse-tumbleweed'):
            with self.subTest(distro=distro):
                lfs.check(valid_report(distro), distro)

    def test_rejects_wrong_os_release_id(self):
        with self.assertRaisesRegex(ValueError, 'Expected fedora'):
            lfs.check(valid_report('ubuntu'), 'fedora')

    def test_diagnoses_missing_libraries_and_glibc_on_stderr(self):
        cases = (
            (b"error: /lib/x86_64-linux-gnu/libc.so.6: version `GLIBC_2.39' not found", 'GLIBC_2.39'),
            (b"version `GLIBCXX_3.4.32' not found", 'GLIBCXX_3.4.32'),
            (b'libz.so.1: cannot open shared object file', 'libz.so.1'),
            (b'dlopen(): error loading libfuse.so.2', 'FUSE'),
            (b'Permission denied', 'execute permission'),
            (b'No space left on device', 'Free space'),
        )
        for stderr, needle in cases:
            with self.subTest(needle=needle):
                with self.assertRaisesRegex(ValueError, needle):
                    lfs.check(b'fedora\0{}\0', 'fedora', stderr=stderr, exit_code=1)

    def test_diagnoses_timeout(self):
        with self.assertRaisesRegex(ValueError, 'timed out'):
            lfs.check(b'ubuntu\0', 'ubuntu', exit_code=124)

    def test_bad_doctor_structure_and_impossible_ports(self):
        for checks in (None, 42, {}):
            with self.assertRaisesRegex(ValueError, 'Offline checks failed'):
                lfs.check(b'fedora\0{}\0' + json.dumps(dict(ok=False, checks=checks)).encode(), 'fedora')
        for port in (b'0', b'65536', b'99999'):
            with self.assertRaisesRegex(ValueError, 'loopback'):
                lfs.check(valid_report().replace(b'43210', port), 'ubuntu')

    def test_reports_failed_doctor_checks_without_ok_marker(self):
        doctor = dict(
            ok=False,
            checks=[
                dict(name='resources', ok=True),
                dict(name='sqlite-engine', ok=False),
                dict(name='bad;name', ok=False),
            ],
        )
        log = b'\0'.join([b'ubuntu', b'{}', json.dumps(doctor).encode('utf-8'), b''])
        with self.assertRaisesRegex(ValueError, 'Offline checks failed: sqlite-engine'):
            lfs.check(log, 'ubuntu', exit_code=1)

    def test_empty_doctor_crash_uses_stderr_diagnosis(self):
        log = b'zorin\0{}\0'
        stderr = b'libssl.so.3: cannot open shared object file: No such file or directory'
        with self.assertRaisesRegex(ValueError, 'Missing shared library libssl.so.3'):
            lfs.check(log, 'zorin', stderr=stderr, exit_code=1)

    def test_rejects_bad_status_url_and_oversized_output(self):
        report = valid_report('ubuntu').replace(b'http://127.0.0.1:43210/', b'http://example.invalid/')
        with self.assertRaisesRegex(ValueError, 'loopback'):
            lfs.check(report, 'ubuntu')
        with self.assertRaisesRegex(ValueError, 'Too much output'):
            lfs.check(b'x' * (lfs.LIMIT + 1), 'ubuntu')
        with self.assertRaisesRegex(ValueError, 'Too much output'):
            lfs.check(valid_report('ubuntu'), 'ubuntu', stderr=b'e' * (lfs.LIMIT + 1))

    def test_main_reads_stderr_file_and_exit_code(self):
        with tempfile.TemporaryDirectory() as temp:
            err = Path(temp) / 'stderr.log'
            err.write_bytes(b'libexpat.so.1: not found')
            with mock_stdin(b'kali\0{}\0'):
                with self.assertRaises(SystemExit) as ctx:
                    lfs.main(['kali', '--stderr', str(err), '--exit-code', '127'])
            self.assertIn('Missing shared library libexpat.so.1', str(ctx.exception))


class mock_stdin:
    def __init__(self, data):
        import io
        self._buf = io.TextIOWrapper(io.BytesIO(data), encoding='latin1')
        self._old = None

    def __enter__(self):
        self._old = sys.stdin
        sys.stdin = self._buf
        return self

    def __exit__(self, *exc):
        sys.stdin = self._old


class LinuxFirstStartWorkflowTests(unittest.TestCase):
    def test_workflow_covers_all_eight_distros_with_isolation(self):
        wf = (ROOT / '.github/workflows/linux-first-start.yml').read_text(encoding='utf-8')
        for distro in ('Ubuntu', 'Debian', 'Arch Linux', 'Linux Mint', 'Fedora', 'Kali', 'Zorin OS', 'openSUSE'):
            self.assertIn(distro, wf)
        for flag in ('--network none', '--read-only', '--cap-drop ALL', '--security-opt no-new-privileges'):
            self.assertIn(flag, wf)
        self.assertIn('--stderr "$err"', wf)
        self.assertIn('--exit-code "$status"', wf)

    def test_live_images_exclude_devices_instead_of_selecting_them(self):
        script = (ROOT / 'packaging/linux_live_image.sh').read_text(encoding='utf-8')
        self.assertRegex(script, r'unsquashfs .*?-excludes .*?live\.squashfs dev boot')
        self.assertIn('var/lib/snapd/void', script)

    def test_timeout_does_not_depend_on_the_container_coreutils(self):
        wf = (ROOT / '.github/workflows/linux-first-start.yml').read_text(encoding='utf-8')
        self.assertRegex(wf, r'timeout -k 10 240 docker run .*--init')
        self.assertIn('--entrypoint /bin/sh "$IMAGE" /probe.sh', wf)

    def test_desktop_probe_runs_installed_copy_in_an_isolated_login(self):
        wf = (ROOT / '.github/workflows/linux-first-start.yml').read_text(encoding='utf-8')
        job = wf.split('\n  desktop:\n')[1]
        for flag in ('--network none', '--read-only', '--cap-drop ALL', '--security-opt no-new-privileges',
                     '--user 65534:65534', '--tmpfs /nonexistent:', '--tmpfs /run/user/65534:', 'needs.appimage.outputs.sha256'):
            self.assertIn(flag, job)
        script = (ROOT / 'packaging/linux_desktop_check.sh').read_text(encoding='utf-8')
        for step in ('PIP_NO_INDEX=1', 'pipx install', 'dbus-daemon --session', 'verify_linux_desktop.py',
                     'verify_tray_wayland.py', 'pipx upgrade', 'pipx uninstall'):
            self.assertIn(step, script)
        desktop, firewall = job.split('      - name: Check kernel firewall cleanup')
        self.assertNotIn('--cap-add', desktop)
        self.assertIn('--network none --read-only --cap-drop ALL --cap-add NET_ADMIN', firewall)
        self.assertNotIn('--mount', firewall)
        self.assertIn('verify_linux_filter.py', firewall)

    def test_shell_scripts_parse_cleanly(self):
        for rel in ('packaging/linux_first_start.sh', 'packaging/linux_live_image.sh', 'packaging/linux_desktop_check.sh'):
            result = subprocess.run([BASH, '-n'], input=(ROOT / rel).read_bytes(),
                                    capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)


class LinuxFilterCheckTests(unittest.TestCase):
    """The weekly check of the kernel runs against the real Wall class, here with a kernel of three lists."""

    def run_check(self, *, foreign=(), leak=False):
        tables, rules = [], {4: list(foreign), 6: []}

        def ip(wall, family, verb, *args):
            if verb == 'show':
                return 0, '\n'.join(f'{pref}: {" ".join(words)}' for _, pref, *words in rules[family])
            row = wall._row(family, args[1], args[2:])      # As `ip -N` prints it.
            if verb == 'add':
                rules[family].append(row)
            elif not leak:
                rules[family].remove(row)
            return 0, ''

        def read(*command):
            if command[0] == 'ip':
                return str(rules[int(command[1][1:])])
            if command == ('nft', 'list', 'tables'):
                return '\n'.join('table inet ' + name for name in tables)
            if command[0] == 'nft':
                if command[4] not in tables:
                    raise subprocess.CalledProcessError(1, command)
                return 'drop'
            return ''

        place = mock.Mock(**{'exists.return_value': True, 'glob.return_value': [ROOT]})
        wall, filt = elevated_linux.Wall, elevated_linux.Filter
        with (mock.patch.object(sys, 'platform', 'linux'), mock.patch.object(sys, 'path', list(sys.path)),
              mock.patch.object(sys, 'argv', ['check']), mock.patch.dict(os.environ, PWB_FILTER_CHECK='1'),
              mock.patch.object(verify_linux_filter, 'Path', return_value=place),
              mock.patch.object(verify_linux_filter.socket, 'if_nameindex', return_value=[(1, 'lo')], create=True),
              mock.patch.object(verify_linux_filter, 'read', read),
              mock.patch.object(verify_linux_filter.subprocess, 'run', return_value=mock.Mock(returncode=47)),
              mock.patch.object(wall, '_ip', ip), mock.patch.object(wall, '_families', return_value=(4, 6)),
              mock.patch.object(filt, 'load', lambda self, rows: tables.append(self._name)),
              mock.patch.object(filt, 'clear', lambda self: tables.clear()), mock.patch('builtins.print')):
            verify_linux_filter.main()

    def test_check_matches_the_firewall_of_the_program(self):
        self.run_check()

    def test_check_still_refuses_a_used_fixture_and_rules_left_behind(self):
        with self.assertRaisesRegex(SystemExit, 'Unexpected policy routing rules'):
            self.run_check(foreign=[(4, 8700, 'lookup', '99', 'proto', '4')])
        with self.assertRaisesRegex(RuntimeError, 'differed after disabling'):
            self.run_check(leak=True)


if __name__ == '__main__':
    unittest.main()
