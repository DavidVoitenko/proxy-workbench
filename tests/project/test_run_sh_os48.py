"""Tests for run.sh OS detection and safe .venv cleanup (#172)."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
RUN_SH = ROOT / 'run.sh'


@unittest.skipUnless(os.name == 'posix', 'POSIX shell launcher')
class RunShOsTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = self.work / 'proj'
        self.project.mkdir()
        shutil.copy2(RUN_SH, self.project / 'run.sh')
        (self.project / 'requirements.txt').write_text('', encoding='utf-8')
        self.fake_bin = self.work / 'bin'
        self.fake_bin.mkdir()
        # Provide minimal POSIX tools in PATH without python3 by default.
        for tool in ('dirname', 'rm', 'printf'):
            found = shutil.which(tool)
            if found:
                (self.fake_bin / tool).symlink_to(found)

    def _run(self, os_release_text: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        os_file = self.work / 'os-release'
        os_file.write_text(os_release_text, encoding='utf-8')
        env = {
            'PATH': str(self.fake_bin),
            'HOME': str(self.work),
            'PROXY_WORKBENCH_OS_RELEASE': str(os_file),
        }
        if extra_env:
            env.update(extra_env)
        return subprocess.run(['/bin/sh', str(self.project / 'run.sh')],
                              env=env, capture_output=True, text=True, timeout=15)

    def test_syntax_valid(self):
        res = subprocess.run(['/bin/sh', '-n', str(RUN_SH)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_os_hints_when_python3_missing(self):
        cases = (
            ('ID=debian\n', 'sudo apt install python3 python3-venv'),
            ('ID=ubuntu\n', 'sudo apt install python3 python3-venv'),
            ('ID=linuxmint\nID_LIKE="ubuntu debian"\n', 'sudo apt install python3 python3-venv'),
            ('ID=kali\nID_LIKE=debian\n', 'sudo apt install python3 python3-venv'),
            ('ID=fedora\n', 'sudo dnf install python3 python3-pip'),
            ('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n', 'sudo zypper install python3 python3-pip'),
            ('ID=arch\n', 'sudo pacman -S python'),
        )
        for content, expected in cases:
            with self.subTest(expected=expected):
                res = self._run(content)
                self.assertNotEqual(res.returncode, 0)
                self.assertIn(expected, res.stderr)

    def test_failed_venv_creation_removes_only_new_venv(self):
        fake_py = self.fake_bin / 'python3'
        fake_py.write_text(
            '#!/bin/sh\n'
            'if [ "$1" = "-c" ]; then exit 0; fi\n'
            'if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then\n'
            '    mkdir -p "$3/bin"\n'
            '    echo partial > "$3/partial"\n'
            '    exit 1\n'
            'fi\n'
            'exit 1\n',
            encoding='utf-8',
        )
        fake_py.chmod(0o755)
        res = self._run('ID=debian\n')
        self.assertNotEqual(res.returncode, 0)
        self.assertIn('sudo apt install python3 python3-venv', res.stderr)
        self.assertFalse((self.project / '.venv').exists())

    def test_preexisting_venv_is_never_deleted_on_failure(self):
        venv = self.project / '.venv'
        venv.mkdir()
        keep = venv / 'keep.txt'
        keep.write_text('keep', encoding='utf-8')
        res = self._run('ID=ubuntu\n')
        self.assertNotEqual(res.returncode, 0)
        self.assertTrue(keep.exists())
        self.assertEqual(keep.read_text(encoding='utf-8'), 'keep')

    def test_malicious_os_release_is_never_executed(self):
        marker = self.work / 'pwned'
        res = self._run(f'ID="$(touch {marker})"\nID_LIKE="debian"\n')
        self.assertNotEqual(res.returncode, 0)
        self.assertFalse(marker.exists())
        self.assertIn('sudo apt install python3 python3-venv', res.stderr)

    def test_source_dependencies_failure_removes_only_new_venv(self):
        fake_py = self.fake_bin / 'python3'
        fake_py.write_text(
            '#!/bin/sh\n'
            'if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then\n'
            '    mkdir -p "$3/bin"\n'
            '    cat > "$3/bin/python" <<\'EOF\'\n'
            '#!/bin/sh\n'
            'case "$2" in\n'
            '  *source_dependencies*) exit 1 ;;\n'
            '  *) exit 0 ;;\n'
            'esac\n'
            'EOF\n'
            '    chmod +x "$3/bin/python"\n'
            '    exit 0\n'
            'fi\n'
            'exit 0\n',
            encoding='utf-8',
        )
        fake_py.chmod(0o755)
        res = self._run('ID=ubuntu\n')
        self.assertNotEqual(res.returncode, 0)
        self.assertFalse((self.project / '.venv').exists())

    def test_id_like_glob_and_crlf_and_opensuse_variant(self):
        # Without `set -f`, `ID_LIKE="*"` would expand to the dummy file named `debian`.
        (self.project / 'debian').write_text('decoy', encoding='utf-8')
        res = self._run('ID=custom\nID_LIKE="*"\n')
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn('sudo apt install', res.stderr)
        res_leap = self._run('ID=custom\r\nID_LIKE="opensuse-leap suse"\r\n')
        self.assertNotEqual(res_leap.returncode, 0)
        self.assertIn('sudo zypper install python3 python3-pip', res_leap.stderr)


if __name__ == '__main__':
    unittest.main()
