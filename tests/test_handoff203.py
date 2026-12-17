"""Public recovery and rollback paths in a disposable Debian LXC. Only pct is synthetic."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
import unittest


BASE = Path('/var/lib/proxy-workbench')
USER = 'proxy-workbench'
DIRECTORY = Path(__file__).resolve().parents[1] / 'integrations/proxmox'


def load_cli():
    spec = importlib.util.spec_from_file_location('deploy', DIRECTORY / 'deploy.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Preview(unittest.TestCase):
    def test_recover_and_rollback_need_no_archive_or_guest(self):
        cli = load_cli()
        cli.pct = lambda *args: self.fail('unexpected guest access')
        for action, extra in [('recover', []), ('rollback', ['--from-sha256', 'b' * 64])]:
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(cli.main([action, '--ctid', '105', '--sha256', 'a' * 64, *extra]), 0)
            plan = json.loads(output.getvalue())
            self.assertEqual(plan['status'], 'preview')
            self.assertEqual(plan['action'], action)
            if extra:
                self.assertEqual(plan['from_sha256'], extra[-1])


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_NEW_OFFLINE_LXC') == '1',
                     'requires root inside a new offline unprivileged Debian LXC')
class RealHandoff(unittest.TestCase):
    interrupt = False

    def pct(self, command, ct, *args):
        import pwd
        self.assertEqual(ct, '105')
        if command == 'config':
            return 'ostype: debian\nunprivileged: 1'
        if command == 'status':
            return 'status: running'
        if command == 'push':
            archive, name = args[:2]
            self.assertEqual(args[2:], ('--user', USER, '--perms', '0600'))
            self.assertEqual(Path(name).parent, BASE)
            self.assertRegex(Path(name).name, r'^\.incoming-[a-f0-9]{32}$')
            owner = pwd.getpwnam(USER)
            with open(name, 'xb') as dest, open(archive, 'rb') as src:
                shutil.copyfileobj(src, dest)
                os.fchmod(dest.fileno(), 0o600)
                os.fchown(dest.fileno(), owner.pw_uid, owner.pw_gid)
            return ''
        self.assertEqual((command, args[0]), ('exec', '--'))
        if self.interrupt and args[-3] == 'rollback-managed':
            self.interrupt = False
            self.kill_during_trial(args[1:])
        return subprocess.run(args[1:], stdout=subprocess.PIPE, text=True, timeout=480, check=True).stdout

    def kill_during_trial(self, args):
        # Kill only this invocation's Python child once systemd has started
        # the candidate, before the second readiness sample commits current.
        self.assertEqual(args[:4], ('/usr/sbin/runuser', '-u', USER, '--'))
        target = BASE / 'releases' / args[-2] / 'bin/python'
        with subprocess.Popen(args, stdout=subprocess.PIPE) as runner:
            children = Path(f'/proc/{runner.pid}/task/{runner.pid}/children')
            deadline = time.monotonic() + 30
            while runner.poll() is None and time.monotonic() < deadline:
                if (BASE / '.deploy.pending').exists() and self.process(target):
                    child, = children.read_text().split()
                    cmdline = Path(f'/proc/{child}/cmdline').read_bytes().split(b'\0')
                    self.assertEqual(cmdline, [os.fsencode(arg) for arg in args[4:]] + [b''])
                    os.kill(int(child), signal.SIGKILL)
                    self.assertNotEqual(runner.wait(timeout=10), 0)
                    print('Killed rollback helper during real user service trial', file=sys.__stdout__, flush=True)
                    raise subprocess.CalledProcessError(runner.returncode, args)
                time.sleep(0.02)
            self.fail('missed the running trial')

    @staticmethod
    def process(target):
        for exe in Path('/proc').glob('[0-9]*/exe'):
            try:
                if exe.samefile(target):
                    return int(exe.parent.name)
            except OSError:
                continue
        return None

    def cli(self, action, digest=None, *options, code=0):
        command = [action, '--ctid', '105', '--apply', *map(str, options)]
        if digest:
            command.extend(['--sha256', digest])
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            rc = self.deploy.main(command)
        print(action, rc, output.getvalue().strip(), flush=True)
        self.assertEqual(rc, code)
        return json.loads(output.getvalue())

    def running(self, current, previous, enabled):
        status = self.cli('status')
        self.assertEqual(status, dict(status='active', ready=True, current=current, previous=previous,
                                      enabled=enabled))
        self.assertEqual(os.readlink(BASE / 'current'), f'releases/{current}')
        self.assertEqual(self.cli('snapshot')['available'], 1)
        self.assertEqual(self.publication.read_bytes(), self.data)
        pid = self.process(BASE / 'releases' / current / 'bin/python')
        self.assertTrue(pid)
        return pid

    def test_recover_interrupted_live_rollback(self):
        import pwd
        self.assertEqual(os.geteuid(), 0)
        self.assertEqual(Path('/run/systemd/container').read_text().strip(), 'lxc')
        self.assertEqual(Path('/proc/1/comm').read_text().strip(), 'systemd')
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        for kind in ('uid', 'gid'):
            inside, outside, count = map(int, Path(f'/proc/self/{kind}_map').read_text().split())
            self.assertEqual(inside, 0)
            self.assertGreater(outside, 0)
            self.assertGreaterEqual(count, 65536)
        self.assertFalse(os.path.lexists(BASE))
        with self.assertRaises(KeyError):
            pwd.getpwnam(USER)
        self.deploy = load_cli()
        self.deploy.pct = self.pct
        folder = Path(os.environ['PWB_BUNDLES'])
        first, second = os.environ['PWB_RELEASE_A'], os.environ['PWB_RELEASE_B']
        self.assertNotEqual(first, second)
        for name, digest in [('a.zip', first), ('b.zip', second)]:
            with (folder / name).open('rb') as stream:
                self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(), digest)
        result = self.cli('deploy', first, '--bundle', folder / 'a.zip', '--create-user')
        self.assertTrue(result['deployed'])
        self.assertTrue((Path('/var/lib/systemd/linger') / USER).is_file())
        self.publication = BASE / 'data/exports/ranked.json'
        now = time.time()
        self.data = json.dumps([dict(proxy='http://192.0.2.1:8080', reliability=1,
                                     min_target_reliability=1, latency_ms=100, jitter_ms=1, score=90,
                                     successes=3, requests=3, checked_at=now, valid_until=now + 3600,
                                     samples=[], country=None)]).encode()
        subprocess.run(['/usr/sbin/runuser', '-u', USER, '--', '/usr/bin/python3', '-I', '-B', '-c',
                        'import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.parent.mkdir(exist_ok=True); '
                        'p.write_bytes(sys.stdin.buffer.read())', self.publication], input=self.data, check=True)
        self.running(first, None, True)
        # Discard both success replies. Only status can supply the rollback pair.
        self.cli('deploy', second, '--bundle', folder / 'b.zip')
        self.cli('deploy', second, '--bundle', folder / 'b.zip')
        self.cli('disable', second)
        self.running(second, first, False)
        state = self.cli('status')
        rollback = ('rollback', state['previous'], '--from-sha256', state['current'])
        self.interrupt = True
        self.assertEqual(self.cli(*rollback, code=1)['status'], 'refused')
        pending = self.cli('status')
        self.assertTrue(pending['recovery_pending'])
        self.assertEqual((pending['previous'], pending['candidate']), (second, first))
        self.assertEqual(self.cli('recover', second, code=1)['status'], 'refused')
        recovered = self.cli('recover', pending['candidate'])
        self.assertTrue(recovered['recovered'])
        self.running(second, first, False)
        self.assertTrue(self.cli(*rollback)['rolled_back'])
        pid = self.running(first, second, False)
        self.assertTrue(self.cli(*rollback)['rolled_back'])
        self.assertEqual(self.running(first, second, False), pid)
        self.cli('enable', first)
        self.running(first, second, True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
