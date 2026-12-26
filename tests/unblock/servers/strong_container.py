"""Destructive installation test for a new disposable Docker container only."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.servers import install, server, strong, strong_worker
from . import test_unblock_server as local


class Installation(unittest.TestCase):
    def setUp(self):
        if not (os.environ.get('PWB_STRONG_CONTAINER') == '1' and Path('/.dockerenv').exists()
                and sys.platform == 'linux' and os.geteuid() == 0):
            self.fail('Needs a new isolated Docker container')
        Path('/run/systemd/system').mkdir(parents=True, exist_ok=True)
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.worker = {}
        exec(strong_worker.program().decode('ascii').removesuffix(strong_worker._MAIN), self.worker)
        self.tool = self.worker['tool']
        self.worker.update(tool=self.dispatch, say=lambda **kwargs: True)
        self.running = {}
        self.addCleanup(self.cleanup)
        self.enterContext(patch.object(install, '_remote', self.remote))
        self.enterContext(patch.object(install, 'scan_host_key', return_value=dict(host_key=local.KEY)))
        self.enterContext(patch.object(server, 'check_cover', return_value=server.Cover(local.COVER)))
        self.enterContext(patch.object(strong, 'build_awg', return_value=Path(os.environ['PWB_TEST_AWG']).read_bytes()))
        self.enterContext(patch.object(strong, '_confirm', return_value=True))

    def cleanup(self):
        for process in self.running.values():
            process.terminate()
            process.wait(10)

    async def remote(self, access, request, program, blob=b'', **kwargs):
        self.assertEqual(program, strong_worker.program())
        data = json.dumps(dict(request, blob=len(blob))).encode() + b'\n' + blob
        stdin = SimpleNamespace(buffer=io.BytesIO(data))
        self.worker['sys'] = SimpleNamespace(platform='linux', argv=['-c'], stdin=stdin)
        return self.worker['main']()

    def dispatch(self, *args, data=None):
        # No init daemon in Docker. Execute the actual unit command with its actual UID.
        if args[0] != 'systemctl':
            return self.tool(*args, data=data)
        output = ''
        if args[1] == 'show':
            output = str(self.running[args[-1]].pid)
        elif args[1] in ('enable', 'disable'):
            for name in args[3:]:
                if name.endswith('.timer'):
                    continue
                if args[1] == 'disable':
                    proc = self.running.pop(name)
                    proc.terminate()
                    proc.wait(10)
                    continue
                label, slot = name.removesuffix('.service').split('@')
                body = Path(strong_worker.UNITS, label + '@.service').read_text().replace('%i', slot)
                unit = dict(line.split('=', 1) for line in body.splitlines() if '=' in line)
                subprocess.run(unit['ExecStartPre'].lstrip('+').split(), timeout=40, check=True,
                               stdout=subprocess.DEVNULL)
                self.running[name] = subprocess.Popen(
                    unit['ExecStart'].split(), user=unit['User'], group=unit['Group'], extra_groups=[],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return subprocess.CompletedProcess(args, 0, output)

    def invoke(self, action, *options):
        self.assertEqual(strong.main([action, '203.0.113.8', *options]), 0)

    def test_lifecycle(self):
        settings = Path(strong_worker.SETTINGS)
        tools = Path(strong_worker.PROGRAMS)
        self.invoke('install', '--cover', local.COVER, '--port', '8443', '--out', str(self.work / 'one'))
        subprocess.run(['systemd-analyze', 'verify', *[strong_worker.UNITS + name for name in strong_worker.units()]],
                       check=True, timeout=30)
        previous = dict(self.running)
        self.assertEqual(len(previous), 2)
        self.assertTrue(self.worker['ready']([8443, 51820]))
        self.assertFalse(self.worker['record']()['auto'])
        self.assertIn('pwb_strong', self.tool('nft', 'list', 'tables').stdout)
        for file in self.worker['files']([8443, 51820]):
            info = Path(file).stat()
            self.assertEqual((info.st_uid, info.st_mode & 0o777), (0, 0o640))
        self.invoke('updates-on')
        self.assertTrue(self.worker['record']()['auto'])
        self.invoke('updates-off')
        self.assertFalse(self.worker['record']()['auto'])
        def fail(pair):
            raise self.worker['Stop']('start_failed')

        with patch.dict(self.worker, wait_ready=fail), self.assertRaisesRegex(self.worker['Stop'], 'start_failed'):
            self.invoke('rotate', '--cover', 'next.example.org', '--port', '2087', '--awg-port', '25000',
                        '--out', str(self.work / 'failed'))
        self.assertEqual(self.running, previous)
        self.assertTrue(self.worker['ready']([8443, 51820]))
        self.assertEqual(self.worker['record']()['sets'], [[8443, 51820]])
        self.assertNotIn('allow 2087/tcp', self.worker['read'](self.worker['FIREWALL'])['ufw'])
        for action in ['rollback', 'finish']:
            self.invoke('rotate', '--cover', 'next.example.org', '--port', '2087', '--awg-port', '25000',
                        '--out', str(self.work / action))
            self.assertEqual(len(self.running), 4)
            self.assertTrue(self.worker['ready']([2087, 25000]))
            self.assertTrue(self.worker['ready']([8443, 51820]))
            self.assertTrue(all(proc.poll() is None for proc in previous.values()))
            self.invoke(action)
            self.assertEqual(len(self.running), 2)
            self.assertTrue(self.worker['ready']([8443, 51820] if action == 'rollback' else [2087, 25000]))
        self.invoke('remove')
        self.assertFalse(self.running or settings.exists() or tools.exists() or self.worker['account']())
        self.assertFalse(list(Path(strong_worker.UNITS).glob('pwb-strong*')))
        self.assertFalse(list(Path('/var/lib/').glob('pwb-strong*')))
        self.assertNotIn('pwb_strong', self.tool('nft', 'list', 'tables').stdout)
