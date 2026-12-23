"""Offline POSIX project previews. The fake tools only print their arguments."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.dev import clients as dev


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.base = Path(tmp).resolve()
        self.home = self.base / 'home'
        self.home.mkdir()
        self.project = self.base / "it's a $(false) project"
        self.project.mkdir()
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                                     PROXY_WORKBENCH_GATEWAY_TOKEN=''))

    @unittest.skipUnless(os.name == 'posix', 'POSIX shell command')
    def test_preview_and_restore_after_success_and_error(self):
        for tool, target, program, status in (('gradle', 'build', 'gradle', 0),
                                              ('apt', 'hello', 'apt-get', 7)):
            with self.subTest(tool=tool):
                fake = self.base / program
                fake.write_text('#!/bin/sh\nprintf "%s\\n" "$HOME" "$PWD" "$@"\nexit ' + str(status))
                fake.chmod(0o700)
                preview = subprocess.run(
                    [sys.executable, '-m', 'proxy_workbench', 'dev-clients', 'project',
                     '--project', str(self.project), '--tool', tool, '--port', '8899',
                     '--target', target, '--json'], text=True, capture_output=True, timeout=15, check=True)
                plan = json.loads(preview.stdout)
                self.assertFalse(plan['executed'])
                self.assertEqual(plan['argv'][0], program)
                self.assertEqual(plan['argv'][-1], target)
                if tool == 'apt':
                    self.assertEqual(plan['argv'][1:-1], [
                        '-o', 'Acquire::http::Proxy=http://127.0.0.1:8899',
                        '-o', 'Acquire::https::Proxy=http://127.0.0.1:8899', 'download'])
                else:
                    self.assertIn('--no-daemon', plan['argv'])
                    for proto in ('http', 'https'):
                        self.assertIn(f'-D{proto}.proxyHost=127.0.0.1', plan['argv'])
                        self.assertIn(f'-D{proto}.proxyPort=8899', plan['argv'])
                script = plan['one_shot'] + '\nprintf "%s\\n" "$?" "$HOME" "$PWD" "$HTTP_PROXY"'
                result = subprocess.run(['/bin/sh', '-c', script], cwd=self.base, text=True,
                                        env=dict(HOME=str(self.home), HTTP_PROXY='original',
                                                 PATH=f'{self.base}:/usr/bin:/bin'),
                                        check=True, capture_output=True, timeout=5)
                self.assertEqual(result.stdout.splitlines(), [
                    str(self.project), str(self.project), *plan['argv'][1:], str(status),
                    str(self.home), str(self.base), 'original'])
                self.assertEqual(list(self.project.iterdir()), [])
                self.assertEqual(list(self.home.iterdir()), [])

    def test_refusals(self):
        for target in ('-o', 'foo;id', 'x$(id)', 'user:secret', 'a b', '../x'):
            with self.assertRaises(dev.DevClientError):
                dev.project_plan('apt', self.project, target, 8899)
        for folder in (self.home, self.base / 'missing', Path('/etc')):
            with self.assertRaises(dev.DevClientError):
                dev.project_plan('gradle', folder, 'build', 8899)
        with patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='fixture'):
            with self.assertRaises(dev.DevClientError):
                dev.project_plan('gradle', self.project, 'help', 8899)
