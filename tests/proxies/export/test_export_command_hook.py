"""Unit tests for post_export.run_hook_command and cross-platform process tree cleanup."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from proxy_workbench.proxies.export import post_export


EVENT = {
    'published_at': 1700000000.0,
    'scope_candidates': 10,
    'checked': 10,
    'passed': 4,
    'exported': 3,
}
SECRET = 'SYNTHETIC-HOOK-SECRET-CANARY'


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
        # On macOS, the Python/CoreFoundation runtime injects __CF_USER_TEXT_ENCODING itself.
        extra_keys = set(recorded['env']) - set(post_export._SAFE_ENV_KEYS)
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
            real_wait = subprocess.Popen.wait

            def wait_then_interrupt(self_proc, timeout=None):
                if timeout is not None and timeout > 5:
                    self._wait_for_pids(pid_file, expected=2)
                    raise KeyboardInterrupt
                return real_wait(self_proc, timeout=timeout)

            with mock.patch.object(subprocess.Popen, 'wait', wait_then_interrupt):
                with self.assertRaises(KeyboardInterrupt):
                    post_export.run_hook_command(self.home, 'tree', EVENT)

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


if __name__ == '__main__':
    unittest.main()
