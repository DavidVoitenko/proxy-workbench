"""The first start from the sources: the right command for each Linux system, and no half-made `.venv` left behind."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
#: What these systems really write into /etc/os-release, without the lines that nobody reads here.
SYSTEMS = {
    'sudo apt install python3-venv': (
        'ID=debian\nVERSION_ID="13"', 'ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\nUBUNTU_CODENAME=noble',
        'ID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="22.2"\nUBUNTU_CODENAME=noble', 'ID=kali\nID_LIKE=debian\nVERSION_ID="2026.4"',
        'ID=zorin\nID_LIKE="ubuntu debian"\nVERSION_ID="18"\nUBUNTU_CODENAME=noble'),
    'sudo apt install python3.11-venv': (
        'ID=ubuntu\nID_LIKE=debian\nVERSION_ID="22.04"\nUBUNTU_CODENAME=jammy',
        'ID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="21.3"\nUBUNTU_CODENAME=jammy'),
    'sudo dnf install python3': ('ID=fedora\nVERSION_ID=44',),
    'sudo dnf install python3.12': ('ID="almalinux"\nID_LIKE="rhel centos fedora"\nVERSION_ID="9.6"',),
    'sudo zypper install python3': ('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\nVERSION_ID="20261228"',),
    'sudo zypper install python311': ('ID="opensuse-leap"\nID_LIKE="suse opensuse"\nVERSION_ID="15.6"',),
    'sudo pacman -S python': ('ID=arch', 'ID=manjaro\nID_LIKE=arch'),
}
#: A Python whose version and whose `venv` this test decides. The `.venv` that it makes holds another one.
PYTHON = '''#!/bin/sh
case "$*" in
    *version_info*) exit {old} ;;
    '-m venv .venv') mkdir -p .venv/bin; cp "{inner}" .venv/bin/python; exit {venv} ;;
esac
'''
INNER = '''#!/bin/sh
case "$*" in
    *source_dependencies*) {packages} ;;
    '-m proxy_workbench'*) echo "started $*" ;;
esac
'''


@unittest.skipUnless(os.name == 'posix', 'a POSIX shell')
class RunSh(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.folder, self.tools = self.base / 'my folder', self.base / 'tools'
        self.folder.mkdir()
        self.tools.mkdir()
        (self.folder / 'requirements.txt').touch()
        for name in ('dirname', 'rm', 'mkdir', 'cp', 'sleep'):
            (self.tools / name).symlink_to(shutil.which(name))
        self.venv, self.system = self.folder / '.venv', self.base / 'os-release'
        text = (ROOT / 'run.sh').read_text(encoding='utf-8')
        self.assertEqual(text.count('/etc/os-release'), 2)
        (self.folder / 'run.sh').write_text(text.replace('/etc/os-release', str(self.system)), encoding='utf-8')
        self.system.write_text('ID=debian\n')

    def python(self, name='python3', *, old=0, venv=0, packages=':'):
        inner = self.base / 'inner'
        for path, body in ((inner, INNER.format(packages=packages)), (self.tools / name, PYTHON.format(old=old, venv=venv, inner=inner))):
            path.write_text(body)
            path.chmod(0o755)

    def start(self, *argv, shell='/bin/sh'):
        return subprocess.run([shell, str(self.folder / 'run.sh'), *argv], env={'PATH': str(self.tools), 'HOME': str(self.base)}, cwd='/',
                              capture_output=True, text=True, timeout=30)

    def advice(self):
        done = self.start()
        self.assertEqual((done.returncode, done.stdout), (1, ''))
        return [line.strip() for line in done.stderr.splitlines() if line.startswith('    ')]

    def test_one_command_for_each_system(self):
        for command, systems in SYSTEMS.items():
            for system in systems:
                with self.subTest(system.partition('\n')[0], command=command):
                    self.system.write_text(system + '\n')
                    self.assertEqual(self.advice(), [command])

    def test_a_system_that_nobody_knows(self):
        self.system.write_text('ID=nixos\nexit 7\n')
        self.assertEqual(self.advice(), [])
        self.system.unlink()
        self.assertEqual(self.advice(), [])

    def test_an_old_python_beside_a_new_one(self):
        """Ubuntu 22.04 keeps 3.10 under the usual name, also after the advice was followed."""
        self.python(old=1)
        self.assertEqual(self.advice(), ['sudo apt install python3-venv'])
        self.assertFalse(self.venv.exists())
        self.python('python3.11')
        (self.tools / 'python3').write_text(PYTHON.format(old=1, venv=1, inner='/nowhere'))
        self.assertEqual(self.start('--version').stdout, 'started -m proxy_workbench --version\n')
        self.assertTrue(self.venv.is_dir())

    def test_a_failed_start_takes_its_own_venv_away(self):
        for wrong, advised in ((dict(venv=1), True), (dict(packages='exit 1'), False)):
            with self.subTest(wrong):
                self.python(**wrong)
                self.assertEqual(bool(self.advice()), advised)
                self.assertFalse(self.venv.exists())
        self.python()
        self.assertEqual(self.start().returncode, 0)
        self.assertTrue(self.venv.is_dir())

    def test_a_venv_from_before_always_stays(self):
        self.python(packages='exit 1')
        (self.venv / 'bin').mkdir(parents=True)
        keep = self.venv / 'mine'
        keep.touch()
        self.assertEqual(self.advice(), [])                     # No Python in it.
        shutil.copy(self.base / 'inner', self.venv / 'bin/python')
        self.assertEqual(self.advice(), [])                     # No packages.
        self.assertTrue(keep.exists())
        shutil.rmtree(self.venv)
        self.venv.symlink_to(self.base / 'gone')
        self.assertEqual(self.advice(), [])
        self.assertTrue(self.venv.is_symlink())

    def test_ctrl_c_in_the_middle(self):
        self.python(packages=f'touch {self.base}/busy; exec sleep 20')
        (self.tools / 'touch').symlink_to(shutil.which('touch'))
        child = subprocess.Popen(['/bin/sh', str(self.folder / 'run.sh')], env={'PATH': str(self.tools)}, start_new_session=True,
                                 preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            end = time.monotonic() + 20
            while not (self.base / 'busy').exists():
                self.assertLess(time.monotonic(), end)
                time.sleep(.05)
            os.killpg(child.pid, signal.SIGINT)
            self.assertNotEqual(child.wait(20), 0)
        finally:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait(5)
        self.assertFalse(self.venv.exists())

    @unittest.skipUnless(shutil.which('dash'), 'dash is the shell of Debian')
    def test_the_shell_of_debian(self):
        self.python()
        self.assertEqual(self.start('--version', shell=shutil.which('dash')).stdout, 'started -m proxy_workbench --version\n')


if __name__ == '__main__':
    unittest.main()
