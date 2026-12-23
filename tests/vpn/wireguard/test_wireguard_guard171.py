"""Private subprocess contract shared by an installed Python CLI and the frozen products."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.wireguard import port_guard as guard, port_runtime as runtime

guard_folder = str(Path(guard.__file__).parents[2])         # Some tests replace the name in the module.


class GuardRoute(unittest.TestCase):
    def test_extracted_appimage_stops_when_either_waiting_wrapper_exits(self):
        with (patch.object(runtime, 'sys', SimpleNamespace(platform='linux', frozen=True, executable='/app')),
              patch.dict(os.environ, APPDIR='/mount', APPIMAGE='/copy/image'),
              patch.object(os, 'getppid', return_value=56) as parent,
              patch.object(os.path, 'samefile', return_value=True),
              patch.object(Path, 'read_bytes', return_value=b'56 (a ) b) S 49 37') as stat):
            alive = runtime.launcher_alive()
            self.assertTrue(alive())
            stat.return_value = b'56 (a ) b) S 1 37'
            self.assertFalse(alive())
            stat.return_value = b'56 (a ) b) S 49 37'
            parent.return_value = 1
            self.assertFalse(alive())

    def test_internal_command_cannot_be_used_as_an_executable_launcher(self):
        with patch.object(guard.subprocess, 'Popen') as launch:
            for argv in ([], ['1'], ['123456789'], ['--help'], ['1', '/bin/sh'], ['-1']):
                with self.subTest(argv=argv):
                    self.assertEqual(__main__.main(['--wireguard-guard', *argv]), 2)
                    with patch.object(__main__.sys, 'frozen', True, create=True):
                        self.assertEqual(__main__.main(['--wireguard-guard', *argv]), 2)
            launch.assert_not_called()

    def test_guard_does_not_pass_executable_paths_or_secrets_in_arguments(self):
        with patch.object(runtime, 'sys', SimpleNamespace(frozen=True,executable='workbench')):
            self.assertEqual(runtime._guard_command(17), ['workbench','--wireguard-guard','17'])
        with patch.object(runtime, 'sys', SimpleNamespace(frozen=False,executable='python')):
            command = runtime._guard_command(17)
            self.assertEqual(command[:3], ['python','-I','-S'])
            self.assertTrue(Path(command[3]).is_file())
            self.assertEqual(command[4:], ['17'])


@unittest.skipUnless(os.name == 'posix', 'Unix staged core')
class Staged(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.stage = root/'pwb-wg-abcdefgh'
        self.folder = self.stage/'member-12345678'
        self.stage.mkdir(mode=0o700)
        self.folder.mkdir(mode=0o700)
        self.core = self.stage/'core'
        self.core.write_bytes(b'not executable')
        self.core.chmod(0o500)
        fixture = {'size':self.core.stat().st_size,
                   'sha256':hashlib.sha256(self.core.read_bytes()).hexdigest()}
        (root/'vpn-cores.json').write_text(json.dumps({'targets':{'darwin-arm64':fixture}}))
        self.enterContext(patch.object(guard,'_MANIFEST',root/'vpn-cores.json'))
        self.enterContext(patch.object(guard,'sys',SimpleNamespace(platform='darwin')))
        self.enterContext(patch.object(guard.platform,'machine',return_value='arm64'))

    def test_changed_binary_hardlink_and_broader_permissions_are_refused(self):
        self.assertEqual(guard._staged_core(self.folder),self.core)
        self.core.chmod(0o755)
        with self.assertRaises(ValueError):
            guard._staged_core(self.folder)
        self.core.chmod(0o700)
        self.core.write_bytes(b'not executablE')
        self.core.chmod(0o500)
        with self.assertRaises(ValueError):
            guard._staged_core(self.folder)
        self.core.chmod(0o700)
        self.core.write_bytes(b'not executable')
        self.core.chmod(0o500)
        os.link(self.core,self.stage/'copy')
        with self.assertRaises(ValueError):
            guard._staged_core(self.folder)

    def test_files_of_a_dead_owner_are_removed_and_those_of_a_living_one_are_left_to_it(self):
        """After `kill -9` nobody else would delete the copy of the core and its cache."""
        core = '#!/bin/sh\necho x > cache.db\nexec sleep 60\n'
        script = ('import os, sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path\n'
                  'from proxy_workbench.vpn.wireguard import port_guard as guard\n'
                  'guard._staged_core = lambda directory: directory.parent / "core"\n'
                  'raise SystemExit(guard.main([sys.argv[2]]))')
        self.core.chmod(0o700)
        self.core.write_text(core)
        self.core.chmod(0o500)
        other = self.stage / 'member-87654321'
        other.mkdir(mode=0o700)
        for folder, alive, left in ((self.folder, True, {'core', self.folder.name, other.name}),
                                    (self.folder, False, {'core', other.name}), (other, False, None)):
            reader, writer = os.pipe()
            child = subprocess.Popen([sys.executable, '-c', script, str(Path(guard_folder).parent), str(reader)],
                                     cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, pass_fds=(reader,))
            self.addCleanup(child.kill)
            with child.stdin, child.stdout:
                self.assertTrue(child.stdout.readline().strip().isdigit())
                if alive:
                    os.write(writer, b'D')
                os.close(writer)
                self.assertEqual(child.wait(30), 0)
            os.close(reader)
            self.assertEqual({item.name for item in self.stage.iterdir()} if self.stage.exists() else None, left)

    def test_foreign_directory_or_regular_file_instead_of_pipe_is_refused(self):
        self.folder.chmod(0o755)
        with self.assertRaises(ValueError):
            guard._staged_core(self.folder)
        with self.core.open('rb') as f, self.assertRaises(ValueError):
            guard._check_pipe(f.fileno())
