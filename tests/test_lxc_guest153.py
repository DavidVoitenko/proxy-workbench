"""Opt-in acceptance inside a new unprivileged Debian LXC with loopback only."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import unittest


BASE = Path('/var/lib/proxy-workbench')
USER = 'proxy-workbench'
HELPER = Path(__file__).resolve().parents[1] / 'integrations/proxmox/guest.py'


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_LXC') == '1',
                     'requires an explicitly selected disposable offline Debian LXC')
class LxcGuest(unittest.TestCase):
    def guest(self, action, digest='-', source='-'):
        command = ['/usr/bin/python3', '-I', '-B', '-c', self.helper, action, digest, source]
        process = subprocess.run(command, stdout=subprocess.PIPE, timeout=480)
        self.assertEqual(process.returncode, 0, action)
        result = json.loads(process.stdout)
        print(action, result, flush=True)
        return result

    def stage(self, bundle, digest):
        source = BASE / ('.incoming-' + secrets.token_hex(16))
        with source.open('xb') as handle:
            handle.write(bundle.read_bytes())
        self.assertEqual(self.guest('stage', digest, source), {'staged': digest})
        self.assertFalse(source.exists())

    def check_running(self, digest):
        state = self.guest('status')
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
        snapshot = self.guest('snapshot')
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
        first, second = os.environ['PWB_RELEASE_A'], os.environ['PWB_RELEASE_B']
        self.assertNotEqual(first, second)
        folder = Path(os.environ['PWB_BUNDLES'])
        for filename, digest in [('a.zip', first), ('b.zip', second)]:
            with (folder / filename).open('rb') as stream:
                self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(), digest)
        self.assertEqual(self.guest('status')['status'], 'absent')
        self.stage(folder / 'a.zip', first)
        now = time.time()
        row = dict(proxy='http://192.0.2.1:8080', reliability=1, min_target_reliability=1,
                   latency_ms=100, jitter_ms=1, score=90, successes=3, requests=3,
                   checked_at=now, valid_until=now + 3600, samples=[], country=None)
        exports = BASE / 'data/exports'
        exports.mkdir(mode=0o700)
        (exports / 'ranked.json').write_text(json.dumps([row]), encoding='utf-8')
        self.assertTrue(self.guest('deploy', first)['ready'])
        self.check_running(first)
        self.assertTrue(self.guest('deploy', first)['ready'])
        self.stage(folder / 'b.zip', second)
        self.assertEqual(self.guest('deploy', second)['previous'], first)
        self.check_running(second)
        self.assertEqual(self.guest('stop', second)['status'], 'inactive')
        self.assertEqual(self.guest('rollback', first)['previous'], second)
        self.assertTrue(self.guest('start', first)['ready'])
        self.check_running(first)


if __name__ == '__main__':
    unittest.main(verbosity=2)
