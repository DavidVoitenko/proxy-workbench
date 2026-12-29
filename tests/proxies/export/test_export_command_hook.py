"""Unit tests for post_export.run_hook_command and cross-platform process tree cleanup."""
from __future__ import annotations

from contextlib import closing, redirect_stderr, redirect_stdout
import ctypes
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base.maintenance import exclusive_lock
from proxy_workbench.proxies.export import events, hook_program, post_export, service as exportsvc
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


EVENT = {
    'published_at': 1700000000.0,
    'scope_candidates': 10,
    'checked': 10,
    'passed': 4,
    'exported': 3,
}
SECRET = 'SYNTHETIC-HOOK-SECRET-CANARY'
ROOT = Path(__file__).resolve().parents[3]
_others_can_replace = hook_program.others_can_replace


def _trust_this_computer(path):
    # A build machine can keep Python and its temporary files in folders that
    # are open to everyone. Only these two are taken on trust.
    return (path != Path(sys.executable) and path.name != post_export.COMMANDS_CONFIG_FILE
            and _others_can_replace(path))


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == 'nt':
        import ctypes

        kernel = ctypes.WinDLL('kernel32.dll', winmode=0x800)
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_uint32()
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # Treat zombie children as gone on POSIX.
    try:
        stat_path = Path(f'/proc/{pid}/stat')
        if stat_path.exists():
            fields = stat_path.read_text(encoding='ascii').rsplit(')', 1)[1].split()
            if fields and fields[0] == 'Z':
                return False
    except OSError:
        pass
    return True


def _wait_gone(pid: int, timeout_s: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return True
        time.sleep(0.05)
    return not _pid_alive(pid)


def _kill_leftover(pid: int) -> None:
    if not _pid_alive(pid):
        return
    try:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/F', '/PID', str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


class HookCommandRunnerTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(hook_program, 'others_can_replace', _trust_this_computer))

    def _write_cfg(self, commands: dict, mode: int = 0o600) -> Path:
        path = self.home / post_export.COMMANDS_CONFIG_FILE
        path.write_text(json.dumps({'commands': commands}), encoding='utf-8')
        if os.name == 'posix':
            os.chmod(path, mode)
        return path

    def _wait_for_pids(self, pid_file: Path, expected: int = 2, timeout_s: float = 5.0) -> list[int]:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if pid_file.exists():
                lines = [line.strip() for line in pid_file.read_text(encoding='ascii').splitlines() if line.strip()]
                if len(lines) >= expected:
                    return [int(line) for line in lines]
            time.sleep(0.02)
        self.fail(f'Expected {expected} PIDs in {pid_file}, got: {pid_file.read_text() if pid_file.exists() else "missing"}')

    def test_default_timeout_is_10s_only_for_hook_path(self):
        self._write_cfg({'notify': {'argv': [sys.executable, '-c', 'pass']}})
        _, hook_timeout = post_export.validate_hook_command(self.home, 'notify')
        cfg = post_export._load_local_json(self.home / post_export.COMMANDS_CONFIG_FILE)
        _, allowed_timeout = post_export._validate_command_entry('notify', cfg)
        self.assertEqual(hook_timeout, 10)
        self.assertEqual(allowed_timeout, 30)

    def test_hook_success_receives_event_json_clean_env_and_discards_output(self):
        record = self.home / 'record.json'
        script = self.home / 'hook.py'
        script.write_text(
            'import json, os, sys\n'
            'from pathlib import Path\n'
            'sys.stdout.write("stdout-noise\\n")\n'
            'sys.stderr.write("stderr-noise\\n")\n'
            'data = json.loads(sys.stdin.read())\n'
            f'Path({str(record)!r}).write_text(json.dumps({{"event": data, "env": dict(os.environ)}}), encoding="utf-8")\n',
            encoding='utf-8',
        )
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        noisy_event = dict(EVENT, extra_secret=SECRET, proxies=['198.51.100.1:8080'])
        with mock.patch.dict(os.environ, {'PROXY_WORKBENCH_EXPORT_WEBHOOK': SECRET, 'CUSTOM_SECRET': SECRET}):
            self.assertTrue(set(post_export._hook_env()) <= set(post_export._SAFE_ENV_KEYS))
            outcome = post_export.run_hook_command(self.home, 'notify', noisy_event)
        self.assertEqual(outcome, {'command': 'notify', 'status': 'ok', 'returncode': 0})
        recorded = json.loads(record.read_text(encoding='utf-8'))
        self.assertEqual(recorded['event'], EVENT)
        self.assertNotIn('PROXY_WORKBENCH_EXPORT_WEBHOOK', recorded['env'])
        self.assertNotIn('CUSTOM_SECRET', recorded['env'])
        # Python adds LC_CTYPE itself when no language is set, and on macOS the
        # system runtime adds __CF_USER_TEXT_ENCODING.
        extra_keys = set(recorded['env']) - set(post_export._SAFE_ENV_KEYS) - {'LC_CTYPE'}
        if os.name == 'nt':
            extra_keys = {k for k in extra_keys if k.upper() not in post_export._SAFE_ENV_KEYS}
        elif sys.platform == 'darwin':
            extra_keys.discard('__CF_USER_TEXT_ENCODING')
        self.assertEqual(extra_keys, set())
        self.assertNotIn(SECRET, json.dumps(recorded))

    def test_hook_nonzero_exit(self):
        self._write_cfg({'fail': {'argv': [sys.executable, '-c', 'import sys; sys.exit(7)']}})
        outcome = post_export.run_hook_command(self.home, 'fail', EVENT)
        self.assertEqual(outcome, {'command': 'fail', 'status': 'nonzero', 'returncode': 7})

    def test_hook_rejects_bat_cmd_and_non_executables(self):
        for suffix in ('.bat', '.cmd', '.BAT', '.CMD'):
            batch = self.home / f'script{suffix}'
            batch.write_text('@echo off\r\nexit /b 0\r\n', encoding='ascii')
            if os.name == 'posix':
                os.chmod(batch, 0o700)
            self._write_cfg({'bad': {'argv': [str(batch)]}})
            with self.subTest(suffix=suffix), self.assertRaises(post_export.PostExportError) as ctx:
                post_export.run_hook_command(self.home, 'bad', EVENT)
            self.assertEqual(ctx.exception.code, 'command_not_executable')

        plain = self.home / 'plain.txt'
        plain.write_text('not executable', encoding='ascii')
        if os.name == 'posix':
            os.chmod(plain, 0o600)
        self._write_cfg({'plain': {'argv': [str(plain)]}})
        with self.assertRaises(post_export.PostExportError) as ctx:
            post_export.run_hook_command(self.home, 'plain', EVENT)
        self.assertEqual(ctx.exception.code, 'command_not_executable')

        folder = self.home / 'subdir'
        folder.mkdir()
        self._write_cfg({'dir': {'argv': [str(folder)]}})
        with self.assertRaises(post_export.PostExportError) as ctx:
            post_export.run_hook_command(self.home, 'dir', EVENT)
        self.assertEqual(ctx.exception.code, 'command_not_executable')

        missing = self.home / 'does-not-exist'
        self._write_cfg({'missing': {'argv': [str(missing)]}})
        with self.assertRaises(post_export.PostExportError) as ctx:
            post_export.run_hook_command(self.home, 'missing', EVENT)
        self.assertEqual(ctx.exception.code, 'command_not_executable')

        if os.name == 'nt':
            fake_exe = self.home / 'fake.exe'
            fake_exe.write_text('not a PE binary', encoding='ascii')
            self._write_cfg({'fake': {'argv': [str(fake_exe)]}})
            with self.assertRaises(post_export.PostExportError) as ctx:
                post_export.run_hook_command(self.home, 'fake', EVENT)
            self.assertEqual(ctx.exception.code, 'command_not_executable')

    def test_hook_timeout_kills_early_grandchild_and_child(self):
        pid_file = self.home / 'pids.txt'
        grandchild = self.home / 'grandchild.py'
        grandchild.write_text(
            'import os, time\n'
            f'with open({str(pid_file)!r}, "a", encoding="ascii") as f: f.write(f"{{os.getpid()}}\\n"); f.flush()\n'
            'time.sleep(30)\n',
            encoding='utf-8',
        )
        child = self.home / 'child.py'
        # Spawn grandchild immediately as the very first action (verifies atomic
        # Job Object assignment on Windows and session/group kill on POSIX).
        child.write_text(
            'import os, subprocess, sys, time\n'
            f'subprocess.Popen([sys.executable, {str(grandchild)!r}], '
            'stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n'
            f'with open({str(pid_file)!r}, "a", encoding="ascii") as f: f.write(f"{{os.getpid()}}\\n"); f.flush()\n'
            'time.sleep(30)\n',
            encoding='utf-8',
        )
        self._write_cfg({'tree': {'argv': [sys.executable, str(child)], 'timeout_s': 1}})
        started = time.monotonic()
        outcome = post_export.run_hook_command(self.home, 'tree', EVENT)
        elapsed = time.monotonic() - started
        self.assertEqual(outcome, {'command': 'tree', 'status': 'timeout', 'returncode': None})
        self.assertLess(elapsed, 10)
        pids = self._wait_for_pids(pid_file, expected=2, timeout_s=1.0)
        for pid in pids:
            self.addCleanup(_kill_leftover, pid)
        for pid in pids:
            self.assertTrue(_wait_gone(pid, timeout_s=3.0), f'Process {pid} survived timeout')

    def test_hook_ctrl_c_kills_process_tree_and_reraises(self):
        pid_file = self.home / 'ctrlc_pids.txt'
        grandchild = self.home / 'ctrlc_grandchild.py'
        grandchild.write_text(
            'import os, time\n'
            f'with open({str(pid_file)!r}, "a", encoding="ascii") as f: f.write(f"{{os.getpid()}}\\n"); f.flush()\n'
            'time.sleep(30)\n',
            encoding='utf-8',
        )
        child = self.home / 'ctrlc_child.py'
        child.write_text(
            'import os, subprocess, sys, time\n'
            f'subprocess.Popen([sys.executable, {str(grandchild)!r}], '
            'stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n'
            f'with open({str(pid_file)!r}, "a", encoding="ascii") as f: f.write(f"{{os.getpid()}}\\n"); f.flush()\n'
            'time.sleep(30)\n',
            encoding='utf-8',
        )
        self._write_cfg({'tree': {'argv': [sys.executable, str(child)], 'timeout_s': 15}})

        if os.name == 'nt':
            calls = {'done': False}
            original_monotonic = time.monotonic

            def patched_monotonic():
                if not calls['done'] and pid_file.exists():
                    lines = [line.strip() for line in pid_file.read_text(encoding='ascii').splitlines() if line.strip()]
                    if len(lines) >= 2:
                        calls['done'] = True
                        raise KeyboardInterrupt
                return original_monotonic()

            with mock.patch.object(post_export.time, 'monotonic', side_effect=patched_monotonic):
                with self.assertRaises(KeyboardInterrupt):
                    post_export.run_hook_command(self.home, 'tree', EVENT)
        else:
            def press_ctrl_c():
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if pid_file.exists() and len(pid_file.read_text(encoding='ascii').split()) >= 2:
                        break
                    time.sleep(0.02)
                os.kill(os.getpid(), signal.SIGINT)

            # A background job of a shell starts with Ctrl+C switched off.
            before = signal.default_int_handler
            self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, before))
            helper = threading.Thread(target=press_ctrl_c)
            helper.start()
            self.addCleanup(helper.join)
            with self.assertRaises(KeyboardInterrupt):
                post_export.run_hook_command(self.home, 'tree', EVENT)
            self.assertIs(signal.getsignal(signal.SIGINT), before)

        pids = self._wait_for_pids(pid_file, expected=2, timeout_s=1.0)
        for pid in pids:
            self.addCleanup(_kill_leftover, pid)
        for pid in pids:
            self.assertTrue(_wait_gone(pid, timeout_s=3.0), f'Process {pid} survived Ctrl+C')

    def test_hook_normal_exit_kills_surviving_grandchild(self):
        pid_file = self.home / 'exit_grandchild.txt'
        grandchild = self.home / 'exit_grandchild.py'
        grandchild.write_text(
            'import os, time\n'
            f'with open({str(pid_file)!r}, "w", encoding="ascii") as f: f.write(f"{{os.getpid()}}\\n"); f.flush()\n'
            'time.sleep(30)\n',
            encoding='utf-8',
        )
        child = self.home / 'exit_child.py'
        # Wait until grandchild records its PID, then exit 0 while grandchild sleeps.
        child.write_text(
            'import subprocess, sys, time\n'
            'from pathlib import Path\n'
            f'pid_file = Path({str(pid_file)!r})\n'
            f'subprocess.Popen([sys.executable, {str(grandchild)!r}], '
            'stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n'
            'deadline = time.monotonic() + 3\n'
            'while time.monotonic() < deadline and not pid_file.exists(): time.sleep(0.01)\n',
            encoding='utf-8',
        )
        self._write_cfg({'spawn_and_exit': {'argv': [sys.executable, str(child)], 'timeout_s': 5}})
        outcome = post_export.run_hook_command(self.home, 'spawn_and_exit', EVENT)
        self.assertEqual(outcome, {'command': 'spawn_and_exit', 'status': 'ok', 'returncode': 0})
        pids = self._wait_for_pids(pid_file, expected=1, timeout_s=1.0)
        for pid in pids:
            self.addCleanup(_kill_leftover, pid)
        for pid in pids:
            self.assertTrue(_wait_gone(pid, timeout_s=3.0), f'Grandchild {pid} survived normal exit')

    def test_hook_path_with_spaces_succeeds(self):
        spaced_dir = self.home / 'dir with spaces'
        spaced_dir.mkdir()
        marker = spaced_dir / 'ran.json'
        script = spaced_dir / 'hook script.py'
        script.write_text(
            'import json, sys\n'
            'from pathlib import Path\n'
            f'Path({str(marker)!r}).write_text(sys.stdin.read(), encoding="utf-8")\n',
            encoding='utf-8',
        )
        self._write_cfg({'spaced': {'argv': [sys.executable, str(script)]}})
        outcome = post_export.run_hook_command(self.home, 'spaced', EVENT)
        self.assertEqual(outcome, {'command': 'spaced', 'status': 'ok', 'returncode': 0})
        self.assertEqual(json.loads(marker.read_text(encoding='utf-8')), EVENT)

    def test_hook_validates_event_payload_fields(self):
        self._write_cfg({'ok': {'argv': [sys.executable, '-c', 'pass']}})
        for bad in (
            dict(EVENT, exported=-1),
            dict(EVENT, exported=True),
            dict(EVENT, published_at=0),
            dict(EVENT, checked='10'),
        ):
            with self.subTest(bad=bad), self.assertRaises(post_export.PostExportError) as ctx:
                post_export.run_hook_command(self.home, 'ok', bad)
            self.assertEqual(ctx.exception.code, 'command_invalid_event')

    def test_non_64bit_windows_python_is_rejected_in_validate_hook_command(self):
        self._write_cfg({'ok': {'argv': [sys.executable, '-c', 'pass']}})
        real_sizeof = ctypes.sizeof

        def fake_sizeof(obj):
            return 4 if obj is ctypes.c_void_p else real_sizeof(obj)

        with mock.patch.object(post_export.os, 'name', 'nt'), \
                mock.patch.object(post_export.ctypes, 'sizeof', side_effect=fake_sizeof):
            with self.assertRaises(post_export.PostExportError) as ctx:
                post_export.validate_hook_command(self.home, 'ok')
        self.assertEqual(ctx.exception.code, 'command_unsupported_platform')

    @unittest.skipIf(os.name == 'nt', 'Windows programs take text arguments')
    def test_argument_the_system_cannot_pass_is_a_config_error(self):
        path = self.home / post_export.COMMANDS_CONFIG_FILE
        path.write_text(json.dumps({'commands': {'bad': {'argv': [sys.executable, '\ud800']}}}), encoding='utf-8')
        os.chmod(path, 0o600)
        with self.assertRaises(post_export.PostExportError) as ctx:
            post_export.run_hook_command(self.home, 'bad', EVENT)
        self.assertEqual(ctx.exception.code, 'command_invalid_argv')

    @unittest.skipUnless(os.name == 'nt', 'Windows access lists')
    def test_command_list_others_can_edit_is_refused_on_windows(self):
        self._write_cfg({'ok': {'argv': [sys.executable, '-c', 'pass']}})
        with mock.patch.object(hook_program, 'others_can_replace',
                               lambda path: path == self.home.absolute() / post_export.COMMANDS_CONFIG_FILE):
            with self.assertRaises(post_export.PostExportError) as ctx:
                post_export.run_hook_command(self.home, 'ok', EVENT)
        self.assertEqual(ctx.exception.code, 'config_not_private')

    @unittest.skipIf(os.name == 'nt', 'links need extra rights on Windows')
    def test_link_loop_is_not_a_program(self):
        loop = self.home / 'loop'
        loop.symlink_to(loop)
        self._write_cfg({'loop': {'argv': [str(loop)]}})
        with self.assertRaises(post_export.PostExportError) as ctx:
            post_export.run_hook_command(self.home, 'loop', EVENT)
        self.assertEqual(ctx.exception.code, 'command_not_executable')


@unittest.skipIf(os.name == 'nt', 'file modes')
class ProgramOwnershipTests(unittest.TestCase):
    """Nobody else on the computer may be able to swap the program."""

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.folder = self.home / 'hooks'
        self.folder.mkdir(mode=0o700)
        self.ran = self.home / 'ran'
        self.program = self.folder / 'hook'
        self.program.write_text(f'#!/bin/sh\n: > "{self.ran}"\n', encoding='utf-8')
        self.program.chmod(0o700)

    def _run(self, program):
        path = self.home / post_export.COMMANDS_CONFIG_FILE
        path.write_text(json.dumps({'commands': {'notify': {'argv': [str(program)]}}}), encoding='utf-8')
        path.chmod(0o600)
        return post_export.run_hook_command(self.home, 'notify', EVENT)

    def _refused(self, program):
        with self.assertRaises(post_export.PostExportError) as ctx:
            self._run(program)
        self.assertEqual(ctx.exception.code, 'command_not_private')
        self.assertFalse(self.ran.exists())

    def test_own_program_in_own_folder_runs(self):
        self.assertEqual(self._run(self.program)['status'], 'ok')
        self.assertTrue(self.ran.exists())

    def test_program_others_can_write_is_refused(self):
        for mode in (0o702, 0o720):
            # The group of a new file on macOS comes from its folder.
            os.chown(self.program, -1, os.getgid())
            self.program.chmod(mode)
            if mode == 0o720 and os.getgid() in (0, 80):
                continue
            with self.subTest(mode=oct(mode)):
                self._refused(self.program)

    def test_folder_others_can_write_is_refused(self):
        self.folder.chmod(0o703)
        self._refused(self.program)

    def test_shared_folder_where_only_owners_can_move_files_is_accepted(self):
        self.folder.chmod(0o1777)
        self.assertEqual(self._run(self.program)['status'], 'ok')

    def test_every_link_on_the_way_is_checked(self):
        shared = self.home / 'shared'
        shared.mkdir()
        (shared / 'second').symlink_to(self.program)
        first = self.folder / 'first'
        first.symlink_to(shared / 'second')
        shared.chmod(0o777)
        self._refused(first)
        shared.chmod(0o700)
        self.assertEqual(self._run(first)['status'], 'ok')

    def test_another_owner_is_refused(self):
        real = os.geteuid()
        if not real:
            self.skipTest('root owns the test files')
        self.assertFalse(hook_program.others_can_replace(self.program))
        with mock.patch.object(hook_program.os, 'geteuid', return_value=real + 1):
            self.assertTrue(hook_program.others_can_replace(self.program))

    def test_the_program_that_reads_a_script_is_checked_too(self):
        shared = self.home / 'shared'
        shared.mkdir()
        (shared / 'sh').symlink_to('/bin/sh')
        body = self.program.read_text(encoding='utf-8')
        for line in (f'#!{shared}/sh', f'#! {shared}/sh -e'):
            with self.subTest(line=line):
                self.program.write_text(body.replace('#!/bin/sh', line), encoding='utf-8')
                shared.chmod(0o777)
                self._refused(self.program)
                shared.chmod(0o700)
                self.assertEqual(self._run(self.program)['status'], 'ok')
                self.ran.unlink()
        self.program.write_text(body.replace('#!/bin/sh', '#!sh'), encoding='utf-8')
        self._refused(self.program)  # Found in whatever folder the watcher was started.

    @unittest.skipUnless(sys.platform == 'darwin', 'access lists of macOS')
    def test_access_lists_of_macos_count_like_file_modes(self):
        def allow(target, rule):
            subprocess.run(['/bin/chmod', '+a', rule, str(target)], check=True, capture_output=True)

        def clear(target):
            subprocess.run(['/bin/chmod', '-N', str(target)], check=True, capture_output=True)

        self.assertEqual(self._run(self.program)['status'], 'ok')
        self.ran.unlink()
        for target, rule in ((self.program, 'everyone allow write,append'), (self.program, 'staff allow writesecurity'),
                             (self.folder, 'everyone allow add_file,delete_child'), (self.folder, 'everyone allow delete')):
            with self.subTest(target=target.name, rule=rule):
                allow(target, rule)
                self._refused(self.program)
                clear(target)
        for rule in ('everyone deny delete', 'everyone allow read,execute', f'{getpass.getuser()} allow write',
                     'everyone allow add_file,only_inherit,directory_inherit'):
            with self.subTest(rule=rule):
                allow(self.folder, rule)
                self.assertEqual(self._run(self.program)['status'], 'ok')
                clear(self.folder)
        # Whoever can edit the list chooses what runs, for the watcher and for a schedule.
        config = self.home / post_export.COMMANDS_CONFIG_FILE
        allow(config, 'everyone allow write')
        self.ran.unlink()
        for start in (lambda: post_export.run_hook_command(self.home, 'notify', EVENT),
                      lambda: post_export.run_allowed_command(self.home, 'notify', export_dir=self.home)):
            with self.assertRaises(post_export.PostExportError) as ctx:
                start()
            self.assertEqual(ctx.exception.code, 'config_not_private')
        self.assertFalse(self.ran.exists())


class WindowsPermissionTests(unittest.TestCase):
    USER = 'S-1-5-21-1-2-3-1001'
    OWN = f'(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FA;;;{USER})'

    def _shared(self, text, rights=hook_program._WRITE_FILE):
        return hook_program.shared_by_descriptor(text, self.USER, rights)

    def test_own_and_system_files_are_private(self):
        for text in (
            f'O:{self.USER}D:{self.OWN}',
            f'O:BAD:AI{self.OWN}(A;ID;0x1200a9;;;BU)(A;ID;0x1200a9;;;AC)',
            'O:S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'
            'D:PAI(A;;FA;;;SY)(A;;FRFX;;;BU)(A;OICIIO;GA;;;CO)',
            f'O:{self.USER}D:P(D;;FA;;;WD)(A;;FA;;;{self.USER})',
        ):
            with self.subTest(text=text):
                self.assertFalse(self._shared(text))

    def test_rights_of_other_accounts_are_found(self):
        for extra in ('(A;ID;0x1301bf;;;AU)', '(A;;FA;;;WD)', '(A;;FW;;;BU)', '(A;;GA;;;WD)', '(A;;SD;;;BU)',
                      '(A;;WD;;;BU)', '(A;;WO;;;BU)', '(A;;DC;;;S-1-5-21-1-2-3-1002)', '(A;;??;;;BU)'):
            with self.subTest(extra=extra):
                self.assertTrue(self._shared(f'O:{self.USER}D:AI{self.OWN}{extra}'))

    def test_another_owner_or_an_unclear_list_is_not_private(self):
        for text in (None, '', 'O:BA', f'O:S-1-5-21-1-2-3-1002D:{self.OWN}', f'O:{self.USER}D:NO_ACCESS_CONTROL',
                     f'O:{self.USER}D:(XA;;FA;;;WD;(@User.a == 1))'):
            with self.subTest(text=text):
                self.assertTrue(self._shared(text))

    def test_the_usual_root_of_a_drive_only_takes_new_folders(self):
        root = ('O:S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'
                'D:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)(A;;LC;;;AU)(A;OICIIO;SDGXGWGR;;;AU)')
        self.assertFalse(self._shared(root, hook_program._REPLACE_CHILD))
        self.assertTrue(self._shared(root, hook_program._USE_FOLDER))

    def test_folders_on_the_way_are_checked_by_what_they_allow(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        program = home / 'hooks' / 'hook.exe'
        program.parent.mkdir()
        program.write_bytes(b'MZ')
        private = f'O:{self.USER}D:{self.OWN}'
        extra = {}
        access = SimpleNamespace(user=self.USER, descriptor=lambda path: private + extra.get(path, ''))
        self.enterContext(mock.patch.object(hook_program, '_WindowsAccess', lambda: access))
        self.enterContext(mock.patch.object(hook_program, 'os', SimpleNamespace(name='nt', readlink=os.readlink)))
        self.assertFalse(hook_program.others_can_replace(program))
        for path, right, expected in (
            (program, 'DC', True), (program.parent, 'DC', True), (program.parent, 'DT', True),
            # A new file in a higher folder harms nobody, a deleted entry does.
            (home, 'DC', False), (home, 'DT', True), (home, 'FX', False),
        ):
            with self.subTest(path=path.name, right=right):
                extra.clear()
                extra[path] = f'(A;;{right};;;BU)'
                self.assertEqual(hook_program.others_can_replace(program), expected)

    @unittest.skipUnless(os.name == 'nt', 'Windows access lists')
    def test_real_access_lists(self):
        self.assertFalse(hook_program.others_can_replace(Path(os.environ['SYSTEMROOT'], 'System32', 'cmd.exe')))

        def icacls(target, *change):
            subprocess.run(['icacls', str(target), *change], check=True, capture_output=True)

        access = hook_program._WindowsAccess()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'hooks'
        folder.mkdir()
        # Administrators, the system and the owner, whatever the drive gives by default.
        icacls(folder, '/inheritance:r', '/grant:r', '*S-1-5-32-544:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F',
               '*S-1-3-4:(OI)(CI)F')
        program = folder / 'hook.exe'
        program.write_bytes(b'MZ')
        for target, rights, everyone in ((program, hook_program._WRITE_FILE, '(M)'),
                                         (folder, hook_program._USE_FOLDER, '(W)')):
            with self.subTest(target=target.name):
                self.assertFalse(hook_program.shared_by_descriptor(access.descriptor(target), access.user, rights))
                icacls(target, '/grant', '*S-1-1-0:' + everyone)
                self.assertTrue(hook_program.shared_by_descriptor(access.descriptor(target), access.user, rights))
                self.assertTrue(hook_program.others_can_replace(program))
                icacls(target, '/remove:g', '*S-1-1-0')


class ExportEventsOnExportTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.log_path = self.home / 'invocations.jsonl'
        self.waits = []
        self.enterContext(mock.patch.object(hook_program, 'others_can_replace', _trust_this_computer))
        self.enterContext(mock.patch.object(events, 'time', SimpleNamespace(time=time.time, sleep=self.waits.append)))
        self.enterContext(mock.patch.dict(os.environ, {
            events.WEBHOOK_ENV: SECRET,
            'CUSTOM_SECRET': SECRET,
        }))

    def _write_cfg(self, commands: dict, mode: int = 0o600) -> Path:
        path = self.home / post_export.COMMANDS_CONFIG_FILE
        path.write_text(json.dumps({'commands': commands}), encoding='utf-8')
        if os.name == 'posix':
            os.chmod(path, mode)
        return path

    def _recorder_script(self, name='record.py', exit_code=0):
        script = self.home / name
        script.write_text(
            'import json, os, sys\n'
            'data = json.loads(sys.stdin.read())\n'
            f'with open({str(self.log_path)!r}, "a", encoding="utf-8") as f:\n'
            '    f.write(json.dumps({"event": data, "has_webhook_env": '
            f'{events.WEBHOOK_ENV!r} in os.environ, "has_custom_secret": "CUSTOM_SECRET" in os.environ}}) + "\\n")\n'
            f'sys.exit({exit_code})\n',
            encoding='utf-8',
        )
        return script

    def _invocations(self):
        if not self.log_path.exists():
            return []
        return [json.loads(line) for line in self.log_path.read_text(encoding='utf-8').splitlines()]

    def _publish(self, *, count=3, empty=False):
        artifact = exportsvc.write_snapshot(
            self.root, [] if empty else rows(count), scope=scope(), kind='published', now=NOW,
            options=exportsvc.ExportOptions(published_at=NOW, readonly=False),
            extra=dict(targets=[dict(url=f'https://private.invalid/{SECRET}')], private=SECRET),
        )
        exportsvc.publish(artifact, self.root, confirm=True)
        return artifact

    def _cli(self, *options, status=0, once=True):
        log = io.StringIO()
        argv = ['--data', str(self.home)]
        if once:
            argv.append('--once')
        argv.extend(options)
        with redirect_stdout(log), redirect_stderr(log):
            try:
                actual = events.main(argv)
            except SystemExit as exc:
                actual = exc.code
        raw = log.getvalue()
        self.assertEqual(actual, status, raw)
        for marker in (SECRET, 'private.invalid', '203.0.113.', str(self.home), '.generation-'):
            self.assertNotIn(marker, raw)
        journal = self.home / events.COMMANDS_JOURNAL
        if journal.exists():
            self.assertNotIn(SECRET.encode(), journal.read_bytes())
        return [json.loads(line) for line in raw.splitlines() if line.startswith('{')]

    def _snapshot_hashes(self):
        return {
            str(p.relative_to(self.root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(self.root.rglob('*')) if p.is_file()
        }

    def test_on_export_first_start_runs_for_current_export(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        first = self._publish(count=3)
        out = self._cli('--on-export', 'notify')
        self.assertEqual(out, [dict(result='command', status='ok', returncode=0)])
        runs = self._invocations()
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]['event'],
                         dict(published_at=NOW, scope_candidates=3, checked=3, passed=3, exported=3))
        self.assertFalse(runs[0]['has_webhook_env'])
        self.assertFalse(runs[0]['has_custom_secret'])
        journal = self.home / events.COMMANDS_JOURNAL
        with closing(sqlite3.connect(journal)) as db:
            rows_db = db.execute('SELECT event_id, result, exit_code FROM commands').fetchall()
        self.assertEqual(rows_db, [(events._event_id(first.generation), 'ok', 0)])

    def test_on_export_restart_resumes_missed_exports_without_rerunning_recorded(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        first = self._publish(count=1)
        # Simulate a crash after committing 'started' for first generation.
        journal = self.home / events.COMMANDS_JOURNAL
        with closing(sqlite3.connect(journal)) as db:
            events._check_commands(db, create=True)
            with db:
                db.execute('INSERT INTO commands(event_id, result, exit_code, at) VALUES(?,?,?,?)',
                           (events._event_id(first.generation), 'started', None, int(time.time())))
        self._publish(count=2)
        self._publish(count=0, empty=True)

        def stop_on_first_sleep(_delay):
            raise KeyboardInterrupt

        events.time.sleep = stop_on_first_sleep
        out = self._cli('--on-export', 'notify', status=130, once=False)
        self.assertEqual([r['status'] for r in out if r['result'] == 'command'], ['ok', 'ok'])
        self.assertEqual([run['event']['exported'] for run in self._invocations()], [2, 0])
        with closing(sqlite3.connect(journal)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM commands').fetchone()[0], 3)
            self.assertEqual(
                db.execute('SELECT result FROM commands WHERE event_id=?',
                           (events._event_id(first.generation),)).fetchone(),
                ('started',),
            )

    def test_on_export_failed_command_never_retries_and_leaves_export_untouched(self):
        fail_script = self._recorder_script('fail.py', exit_code=5)
        self._write_cfg({'notify': {'argv': [sys.executable, str(fail_script)]}})
        self._publish(count=2)
        before = self._snapshot_hashes()

        ticks = {'n': 0}

        def tick(_delay):
            ticks['n'] += 1
            if ticks['n'] == 1:
                self._publish(count=0, empty=True)
            else:
                raise KeyboardInterrupt

        events.time.sleep = tick
        out = self._cli('--on-export', 'notify', status=130, once=False)
        self.assertEqual([r for r in out if r['result'] == 'command'], [
            dict(result='command', status='nonzero', returncode=5),
            dict(result='command', status='nonzero', returncode=5),
        ])
        self.assertEqual([r['event']['exported'] for r in self._invocations()], [2, 0])
        # First generation's files remain untouched.
        after = self._snapshot_hashes()
        for rel, digest in before.items():
            if rel.startswith('generations/'):
                self.assertEqual(after.get(rel), digest)

    def test_on_export_once_exits_1_on_command_failure_or_timeout(self):
        fail_script = self._recorder_script('fail_once.py', exit_code=3)
        self._write_cfg({'fail': {'argv': [sys.executable, str(fail_script)]}})
        self._publish(count=1)
        out = self._cli('--on-export', 'fail', status=1)
        self.assertEqual(out, [dict(result='command', status='nonzero', returncode=3)])

        self._write_cfg({'slow': {'argv': [sys.executable, '-c', 'import time; time.sleep(30)'], 'timeout_s': 1}})
        self._publish(count=2)
        out = self._cli('--on-export', 'slow', status=1)
        self.assertEqual(out, [dict(result='command', status='timeout', returncode=None)])

    def test_on_export_deletes_started_row_if_run_hook_raises_post_export_error(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        first = self._publish(count=1)
        with mock.patch.object(
            post_export, 'run_hook_command',
            side_effect=post_export.PostExportError('command_not_executable'),
        ):
            out = self._cli('--on-export', 'notify', status=2)
        self.assertEqual(out, [dict(result='command', status='command_not_executable')])
        journal = self.home / events.COMMANDS_JOURNAL
        with closing(sqlite3.connect(journal)) as db:
            self.assertIsNone(
                db.execute('SELECT 1 FROM commands WHERE event_id=?',
                           (events._event_id(first.generation),)).fetchone()
            )
            self.assertEqual(db.execute('SELECT COUNT(*) FROM commands').fetchone()[0], 0)
        # Running again succeeds now that the event ID was removed.
        out = self._cli('--on-export', 'notify', status=0)
        self.assertEqual(out, [dict(result='command', status='ok', returncode=0)])

    def test_on_export_later_config_error_exits_2_without_recording_and_runs_once_fixed(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        first = self._publish(count=1)
        self._cli('--on-export', 'notify', status=0)

        second = self._publish(count=2)
        cfg_path = self.home / post_export.COMMANDS_CONFIG_FILE
        cfg_path.unlink()
        out = self._cli('--on-export', 'notify', status=2)
        self.assertEqual(out, [dict(result='command', status='command_not_allowed')])
        journal = self.home / events.COMMANDS_JOURNAL
        with closing(sqlite3.connect(journal)) as db:
            self.assertIsNone(
                db.execute('SELECT 1 FROM commands WHERE event_id=?',
                           (events._event_id(second.generation),)).fetchone()
            )
            self.assertEqual(db.execute('SELECT COUNT(*) FROM commands').fetchone()[0], 1)

        # Fix config and re-run: the unrecorded second export now runs once.
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        out = self._cli('--on-export', 'notify', status=0)
        self.assertEqual(out, [dict(result='command', status='ok', returncode=0)])
        self.assertEqual([r['event']['exported'] for r in self._invocations()], [1, 2])
        with closing(sqlite3.connect(journal)) as db:
            keys = {row[0] for row in db.execute('SELECT event_id FROM commands').fetchall()}
        self.assertEqual(keys, {events._event_id(first.generation), events._event_id(second.generation)})

    def test_on_export_rejects_run_command_and_other_modes(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        self._publish()
        for extra in (
            ('--run-command', 'notify'),
            ('--send',),
            ('--collect',),
            ('--status',),
            ('--inbox',),
            ('--diagnose',),
        ):
            with self.subTest(extra=extra):
                self._cli('--on-export', 'notify', *extra, status=2)
        self.assertFalse((self.home / events.COMMANDS_JOURNAL).exists())
        self.assertEqual(self._invocations(), [])

    def test_on_export_ctrl_c_exits_130_and_marks_interrupted_without_rerun(self):
        self._write_cfg({'notify': {'argv': [sys.executable, '-c', 'import time; time.sleep(30)']}})
        first = self._publish()
        with mock.patch.object(post_export, 'run_hook_command', side_effect=KeyboardInterrupt):
            self._cli('--on-export', 'notify', status=130)
        journal = self.home / events.COMMANDS_JOURNAL
        with closing(sqlite3.connect(journal)) as db:
            row = db.execute('SELECT result, exit_code FROM commands WHERE event_id=?',
                             (events._event_id(first.generation),)).fetchone()
        self.assertEqual(row, ('interrupted', None))
        # Rerunning skips the interrupted event ID.
        out = self._cli('--on-export', 'notify', status=0)
        self.assertEqual(out, [dict(result='already_ran')])

    def test_on_export_journal_keeps_all_rows_and_stores_only_fixed_columns(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        journal = self.home / events.COMMANDS_JOURNAL
        with closing(sqlite3.connect(journal)) as db:
            events._check_commands(db, create=True)
            with db:
                db.executemany(
                    'INSERT INTO commands(event_id, result, exit_code, at) VALUES(?,?,?,?)',
                    [(hashlib.sha256(f'old-{i}'.encode()).hexdigest(), 'ok', 0, 1700000000 + i) for i in range(600)],
                )
        self._publish(count=1)
        self._cli('--on-export', 'notify', status=0)
        with closing(sqlite3.connect(journal)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM commands').fetchone()[0], 601)
            cols = [row[1] for row in db.execute('PRAGMA table_info(commands)').fetchall()]
        self.assertEqual(cols, ['seq', 'event_id', 'result', 'exit_code', 'at'])

    def test_on_export_rejects_corrupt_or_symlinked_journal(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        self._publish()
        journal = self.home / events.COMMANDS_JOURNAL
        journal.write_bytes(b'not a sqlite database')
        self.assertEqual(self._cli('--on-export', 'notify', status=2), [dict(result='journal_corrupt')])
        journal.unlink()
        other = self.home / 'other.sqlite3'
        other.write_bytes(b'')
        try:
            journal.symlink_to(other)
        except OSError:
            return
        self._cli('--on-export', 'notify', status=2)
        self.assertEqual(self._invocations(), [])

    def test_on_export_rejects_bat_and_non_64bit_windows_before_creating_journal(self):
        batch = self.home / 'hook.bat'
        batch.write_text('@echo off\r\nexit /b 0\r\n', encoding='ascii')
        if os.name == 'posix':
            os.chmod(batch, 0o700)
        self._write_cfg({'bad': {'argv': [str(batch)]}})
        self._publish()
        self.assertEqual(self._cli('--on-export', 'bad', status=2), [dict(result='command', status='command_not_executable')])
        self.assertFalse((self.home / events.COMMANDS_JOURNAL).exists())

        self._write_cfg({'ok': {'argv': [sys.executable, '-c', 'pass']}})
        with mock.patch.object(
            post_export, 'validate_hook_command',
            side_effect=post_export.PostExportError('command_unsupported_platform'),
        ):
            out = self._cli('--on-export', 'ok', status=2)
        self.assertEqual(out, [dict(result='command', status='command_unsupported_platform')])
        self.assertFalse((self.home / events.COMMANDS_JOURNAL).exists())

    def test_a_saved_command_does_nothing_without_the_option(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        self._publish(count=1)
        self.assertEqual([entry['result'] for entry in self._cli()], ['preview'])
        self.assertEqual(self._invocations(), [])
        self.assertFalse((self.home / events.COMMANDS_JOURNAL).exists())
        self.assertFalse((self.home / events.COMMANDS_LOCK).exists())

    def test_two_copies_never_run_one_export_twice(self):
        script = self._recorder_script()
        self._write_cfg({'notify': {'argv': [sys.executable, str(script)]}})
        artifact = self._publish(count=1)
        with exclusive_lock(self.home / events.COMMANDS_LOCK):
            self.assertEqual(self._cli('--on-export', 'notify', status=2), [dict(result='local_state_error')])
        self.assertEqual(self._invocations(), [])
        # Even without the lock the event ID in the journal lets only one through.
        key, journal = events._event_id(artifact.generation), self.home / events.COMMANDS_JOURNAL
        with closing(sqlite3.connect(journal)) as first, closing(sqlite3.connect(journal)) as second:
            events._check_commands(first, create=True)
            with redirect_stdout(io.StringIO()):
                for db in (first, second):
                    self.assertTrue(events._run_hook(db, self.home, 'notify', key, EVENT))
        self.assertEqual(len(self._invocations()), 1)

    def _watcher(self):
        # A separate process, because it has to be stopped from outside.
        code = ('import signal, sys\n'
                'signal.signal(signal.SIGINT, signal.default_int_handler)\n'
                'for name in {"SIGTERM", "SIGHUP"} & set(dir(signal)):\n'
                '    signal.signal(getattr(signal, name), signal.SIG_DFL)\n'
                'from proxy_workbench.proxies.export import events, hook_program\n'
                'hook_program.others_can_replace = lambda path: False\n'
                'sys.exit(events.main(sys.argv[1:]))\n')
        proc = subprocess.Popen([sys.executable, '-c', code, '--data', str(self.home), '--on-export', 'slow'],
                                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        return proc

    def _slow_command(self, marker):
        script = self.home / 'slow.py'
        script.write_text(
            'import os, time\n'
            f'with open({str(marker)!r}, "a", encoding="ascii") as f: f.write(f"{{os.getpid()}}\\n")\n'
            'time.sleep(60)\n', encoding='utf-8')
        self._write_cfg({'slow': {'argv': [sys.executable, str(script)], 'timeout_s': 60}})

    def _started_pid(self, marker, count=1):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            lines = marker.read_text(encoding='ascii').splitlines(True) if marker.exists() else []
            if len(lines) == count and lines[-1].endswith('\n'):
                self.addCleanup(_kill_leftover, int(lines[-1]))
                return int(lines[-1])
            time.sleep(0.02)
        self.fail('the command did not start')

    def _row(self, artifact):
        with closing(sqlite3.connect(self.home / events.COMMANDS_JOURNAL)) as db:
            return db.execute('SELECT result, exit_code FROM commands WHERE event_id=?',
                              (events._event_id(artifact.generation),)).fetchone()

    def test_killed_watcher_leaves_an_honest_journal_and_no_second_run(self):
        marker = self.home / 'pids.txt'
        self._slow_command(marker)
        artifact = self._publish(count=1)
        watcher = self._watcher()
        pid = self._started_pid(marker)
        watcher.kill()
        watcher.wait(timeout=10)
        self.assertEqual(self._row(artifact), ('started', None))
        if os.name == 'nt':
            self.assertTrue(_wait_gone(pid), 'the job must end the command with the watcher')
        self.assertEqual(self._cli('--on-export', 'slow'), [dict(result='already_ran')])
        self.assertEqual(self._row(artifact), ('started', None))
        self.assertEqual(marker.read_text(encoding='ascii').split(), [str(pid)])

    @unittest.skipIf(os.name == 'nt', 'POSIX signals')
    def test_stopped_watcher_ends_its_command_first(self):
        marker = self.home / 'pids.txt'
        self._slow_command(marker)
        for count, signum in enumerate((signal.SIGTERM, signal.SIGHUP, signal.SIGINT), 1):
            with self.subTest(signal=signum.name):
                artifact = self._publish(count=count)
                watcher = self._watcher()
                pid = self._started_pid(marker, count)
                watcher.send_signal(signum)
                self.assertEqual(watcher.wait(timeout=10), 128 + signum)
                self.assertTrue(_wait_gone(pid), 'the command outlived its watcher')
                self.assertEqual(self._row(artifact), ('interrupted', None))

    def test_no_web_or_import_path_writes_commands_config(self):
        root = Path(__file__).resolve().parents[3] / 'proxy_workbench'
        offenders = []
        for path in root.rglob('*.py'):
            text = path.read_text(encoding='utf-8')
            if 'COMMANDS_CONFIG_FILE' in text or 'export-commands.json' in text:
                if path.name not in ('post_export.py', 'events.py'):
                    offenders.append(str(path.relative_to(root)))
                # Even inside post_export.py and events.py, never open it for writing.
                for line in text.splitlines():
                    if ('COMMANDS_CONFIG_FILE' in line or 'export-commands.json' in line):
                        self.assertNotRegex(line, r"write_text|write_bytes|O_WRONLY|O_CREAT|O_RDWR|'w'|\"w\"|'a'|\"a\"")
        self.assertEqual(offenders, [])


if __name__ == '__main__':
    unittest.main()
