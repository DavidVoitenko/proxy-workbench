"""Opt-in acceptance inside a new unprivileged Debian LXC with loopback only."""
from contextlib import redirect_stdout
import hashlib
import http.client
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import unittest


BASE = Path('/var/lib/proxy-workbench')
USER = 'proxy-workbench'
HELPER = Path(__file__).resolve().parents[2] / 'integrations/proxmox/guest.py'


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_LXC') == '1',
                     'requires an explicitly selected disposable offline Debian LXC')
class LxcGuest(unittest.TestCase):
    def local_pct(self, command, ct, *args):
        """Only the Proxmox transport is simulated. Linger is already enabled."""
        self.assertEqual(ct, '105')
        if command == 'config':
            return 'ostype: debian\nunprivileged: 1'
        if command == 'status':
            return 'status: running'
        if command == 'push':
            source = Path(args[1])
            self.assertEqual(source.parent, BASE)
            self.assertRegex(source.name, r'^\.incoming-[a-f0-9]{32}$')
            with source.open('xb') as handle, Path(args[0]).open('rb') as bundle:
                shutil.copyfileobj(bundle, handle)
            return ''
        self.assertEqual(command, 'exec')
        if args[1] == '/usr/bin/loginctl':
            self.assertEqual(args[2:], ('enable-linger', USER))
            return ''
        self.assertEqual(args[:5], ('--', '/usr/sbin/runuser', '-u', USER, '--'))
        self.assertEqual(args[5:10], ('/usr/bin/python3', '-I', '-B', '-c', self.helper))
        process = subprocess.run(args[5:], stdout=subprocess.PIPE, text=True, timeout=480, check=True)
        if args[-3] == 'stage':
            self.assertFalse(Path(args[-1]).exists())
        return process.stdout

    def cli(self, action, digest=None, bundle=None, code=0):
        args = [action, '--ctid', '105', '--apply']
        if digest:
            args.extend(['--sha256', digest])
        if bundle:
            args.extend(['--bundle', str(bundle)])
        output = io.StringIO()
        with redirect_stdout(output):
            rc = self.deploy.main(args)
        print(action, 'exit', rc, output.getvalue().strip(), flush=True)
        self.assertEqual(rc, code)
        result = json.loads(output.getvalue())
        if action == 'deploy':
            self.assertEqual(result['requested'], digest)
            self.assertIs(result['deployed'], code == 0)
            if code == 0:
                self.assertEqual(result['current'], digest)
                self.assertEqual(result['status'], 'active')
                self.assertTrue(result['ready'] and result['enabled'])
        return result

    def check_running(self, digest):
        state = self.cli('status')
        self.assertNotIn('recovery_pending', state)
        self.assertEqual((BASE / 'data/exports/ranked.json').read_bytes(), self.publication)
        self.assertEqual(state['current'], digest)
        self.assertEqual(state['status'], 'active')
        self.assertTrue(state['ready'] and state['enabled'])
        client = http.client.HTTPConnection('127.0.0.1', 8765, timeout=5)
        try:
            client.request('GET', '/status')
            with client.getresponse() as response:
                self.assertEqual(response.status, 200)
                status = json.load(response)
                print('/status', status['version'], status['available'], flush=True)
                self.assertEqual(status['available'], 1)
        finally:
            client.close()
        client = http.client.HTTPConnection('127.0.0.1', 8765, timeout=5)
        try:
            client.request('GET', '/v1/queue')
            with client.getresponse() as response:
                self.assertIn(response.status, (401, 403))
        finally:
            client.close()
        snapshot = self.cli('snapshot')
        self.assertEqual(snapshot.pop('status'), 'snapshot')
        self.assertEqual(set(snapshot), {'sampled_at', 'available', 'depth', 'capacity'})
        self.assertEqual(snapshot['available'], 1)
        self.assertEqual(snapshot['depth'], 0)
        self.assertGreater(snapshot['capacity'], 0)
        self.assertLess(abs(snapshot['sampled_at'] - time.time()), 30)

    def test_service_lifecycle(self):
        import pwd
        self.assertNotEqual(os.geteuid(), 0)
        self.assertEqual(pwd.getpwuid(os.geteuid()).pw_name, USER)
        self.assertEqual(Path('/run/systemd/container').read_text().strip(), 'lxc')
        self.assertEqual(Path('/proc/1/comm').read_text().strip(), 'systemd')
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        for kind in ('uid', 'gid'):
            inside, outside, count = map(int, Path(f'/proc/self/{kind}_map').read_text().split())
            self.assertEqual(inside, 0)
            self.assertGreater(outside, 0)
            self.assertGreater(count, os.geteuid())
        self.assertEqual(BASE.stat().st_mode & 0o777, 0o700)
        self.assertFalse(any(os.path.lexists(BASE / name) for name in ('releases', 'current', 'data')))
        self.helper = HELPER.read_text(encoding='utf-8')
        spec = importlib.util.spec_from_file_location('deploy', HELPER.with_name('deploy.py'))
        self.deploy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.deploy)
        self.deploy.pct = self.local_pct
        first, second = os.environ['PWB_RELEASE_A'], os.environ['PWB_RELEASE_B']
        self.assertNotEqual(first, second)
        folder = Path(os.environ['PWB_BUNDLES'])
        bundles = [('a.zip', first), ('b.zip', second)]
        broken = os.environ.get('PWB_RELEASE_BAD')
        if broken:
            self.assertNotIn(broken, (first, second))
            bundles.append(('bad.zip', broken))
        for filename, digest in bundles:
            with (folder / filename).open('rb') as stream:
                self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(), digest)
        self.assertEqual(self.cli('status')['status'], 'absent')
        now = time.time()
        row = dict(proxy='http://192.0.2.1:8080', reliability=1, min_target_reliability=1,
                   latency_ms=100, jitter_ms=1, score=90, successes=3, requests=3,
                   checked_at=now, valid_until=now + 3600, samples=[], country=None)
        exports = BASE / 'data/exports'
        exports.parent.mkdir(mode=0o700)
        exports.mkdir(mode=0o700)
        self.publication = json.dumps([row]).encode('utf-8')
        (exports / 'ranked.json').write_bytes(self.publication)
        self.cli('deploy', first, folder / 'a.zip')
        self.check_running(first)
        self.cli('deploy', first, folder / 'a.zip')
        if broken:
            failed = self.cli('deploy', broken, folder / 'bad.zip', code=1)
            self.assertEqual(failed, dict(status='restored', current=first, previous=first, ready=True,
                                          enabled=True, deployed=False, candidate=broken, requested=broken,
                                          failure='readiness'))
            self.check_running(first)
            # Reproduce a pending switch before restart without running bad.zip again.
            with (BASE / '.deploy.pending').open('x', encoding='ascii') as journal:
                journal.write(f'{first} {broken} 1 1\n')
            self.assertTrue(self.cli('status')['recovery_pending'])
            restored = self.cli('deploy', second, folder / 'b.zip', code=1)
            self.assertEqual(restored, failed | dict(requested=second, failure='pending'))
            self.assertFalse((BASE / 'releases' / second).exists())
            self.check_running(first)
        self.assertEqual(self.cli('deploy', second, folder / 'b.zip')['previous'], first)
        self.check_running(second)
        self.assertEqual(self.cli('stop', second)['status'], 'inactive')
        self.assertEqual(self.cli('rollback', first)['previous'], second)
        self.assertTrue(self.cli('start', first)['ready'])
        self.check_running(first)


if __name__ == '__main__':
    unittest.main(verbosity=2)
