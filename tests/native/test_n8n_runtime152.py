"""Opt-in native n8n-core runs against the same installed archive as the offline tests."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import unittest

from tests.proxies.checks import test_n8n_package139 as package

MODULES = os.environ.get('WORKBENCH_N8N_MODULES')


@unittest.skipUnless(MODULES, 'set WORKBENCH_N8N_MODULES to a prepared node_modules directory')
class NativeWorkflows(package.InstalledFixture):
    def execute(self, example):
        search = example == package.FIND
        if search:
            row = self.prepare_find()
        runner = shutil.copy(package.ROOT / 'verify-runtime.cjs', self.root)
        env = dict(self.env, NODE_PATH=str(Path(MODULES).resolve()), N8N_DIAGNOSTICS_ENABLED='false',
                   N8N_VERSION_NOTIFICATIONS_ENABLED='false', N8N_USER_FOLDER=str(self.home),
                   AWS_EC2_METADATA_DISABLED='true', OTEL_SDK_DISABLED='true', N8N_LOG_LEVEL='error')
        cmd = [package.NODE, runner, example, str(self.server.server_port),
               self.group, 'search' if search else 'fixture']
        with subprocess.Popen(cmd, cwd=self.root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True) as proc:
            deadline = threading.Timer(35, proc.kill)
            deadline.start()
            try:
                first = proc.stdout.readline()
                if not first.startswith('{"queued":'):
                    proc.kill()
                    self.fail(first + proc.stdout.read())
                job = json.loads(first)['queued']
                if search:
                    self.finish_find(job, row)
                else:
                    self.finish_check(job)
                output, _ = proc.communicate('ready\n')
                self.assertEqual(proc.returncode, 0, output)
                return json.loads(output)
            finally:
                deadline.cancel()
                if proc.poll() is None:
                    proc.kill()

    def test_check(self):
        report = self.execute(package.CHECK)
        self.assertEqual(report['polls'], ['queued', 'succeeded'])
        expected = [{k: row[k] for k in ('proxy', 'checked_at', 'valid_until')} for row in self.rows[2::2]]
        self.assertEqual(report['output'], dict(count=2, items=expected))

    def test_find(self):
        report = self.execute(package.FIND)
        self.assertEqual(report['polls'], ['queued', 'succeeded'])
        output = report['output']
        row = self.rows[2]
        item = dict(proxy=row['proxy'], country='DE', checked_at=row['checked_at'],
                    valid_until=row['valid_until'], reused=False)
        self.assertEqual(output, dict(state='succeeded', requested=2, found=1, missing=1,
                                      as_of=output['as_of'], count=1, items=[item]))
