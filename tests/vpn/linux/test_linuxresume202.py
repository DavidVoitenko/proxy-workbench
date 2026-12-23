"""Generate the actual Linux pair, then run its supervisor with synthetic OS replies."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.linux import firewall as vpn_linux_firewall
from tests.vpn import test_linux_guard193 as manual


FLAGS = ('--resume-on-network-change', '--confirm-resume')
SYSTEM = ('--systemd', 'arm64')
OPTIONS = SYSTEM + FLAGS


class EndOfTrace(Exception):
    pass


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class Resume(unittest.TestCase):
    setUp = manual.Guard.setUp
    cli = manual.Guard.cli

    def write(self):
        plan = self.cli(*OPTIONS)
        return self.cli(*OPTIONS, '--confirm', plan['confirmation'])

    def test_explicit_and_plan_bound(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected command')):
            plain = self.cli(*SYSTEM)
            opted = self.cli(*OPTIONS)
            self.assertNotIn('resume.py', plain['sha256'])
            self.assertTrue(opted['resume_on_network_change'])
            self.assertFalse(opted['core_autostart'])
            self.assertEqual(opted['recovery_attempts'], 3)
            self.assertEqual(opted['recovery_window_seconds'], 120)
            self.assertEqual(self.cli(*SYSTEM, FLAGS[0], success=False)['error'], 'resume_confirmation_required')
            for args in [FLAGS, SYSTEM + FLAGS[1:], OPTIONS + ('--always-on', '--confirm-network-loss',
                         '--home-link', 'lan1', '--home-address', '192.168.3.1/24',
                         '--home-client', '192.168.3.2@02:11:22:33:44:55', '--confirm-home')]:
                self.assertEqual(self.cli(*args, success=False)['error'], 'invalid_arguments')
            for args, other in [(SYSTEM, opted), (OPTIONS, plain)]:
                self.assertEqual(self.cli(*args, '--confirm', other['confirmation'], success=False)['error'],
                                 'plan_changed')
            self.assertFalse(self.target.exists())
            self.write()
        for name in ('enable.nft', 'remove.nft', 'guard.sha256', 'proxy-workbench-guard.service'):
            self.assertEqual(opted['sha256'][name], plain['sha256'][name])
        unit = (self.target / 'proxy-workbench-tun.service').read_text()
        self.assertIn('User=1234\nGroup=1234', unit)
        self.assertIn('ExecStart=/usr/bin/python3 -I -S -B /etc/proxy-workbench/resume.py', unit)
        self.assertIn('Restart=no', unit)
        self.assertIn('Requires=proxy-workbench-guard.service', unit)
        self.assertNotIn('[Install]', unit)
        for name in ('ready.py', 'resume.py'):
            raw = (self.target / name).read_bytes()
            self.assertNotIn(b'private-marker', raw)
            digest = hashlib.sha256(raw).hexdigest()
            self.assertIn(f'{digest}  /etc/proxy-workbench/{name}', (self.target / 'core.sha256').read_text())

    def fixture(self):
        self.write()
        env = {'__name__': 'offline'}
        script = self.target / 'resume.py'
        exec(compile(script.read_bytes(), str(script), 'exec'), env)
        self.env = env
        self.table, rules = vpn_linux_firewall._approved_rules(
            (self.target / 'enable.nft').read_text(), (self.target / 'remove.nft').read_text())
        self.rules = '\n'.join(rules).replace('counter ', 'counter packets 1 bytes 8 ')
        env['NET'] = self.home
        for index, name in enumerate(('eth0', 'eth1', 'pwbtun1'), start=1):
            folder = self.home / name
            folder.mkdir()
            for item, value in [('type', '1'), ('carrier', '1'), ('ifindex', str(index))]:
                (folder / item).write_text(value)
        self.children = []
        self.ready = 0
        self.tick = 0
        self.block = ''
        self.out = io.StringIO()
        env['time'] = SimpleNamespace(sleep=self.advance)
        env['awake'] = lambda: self.tick
        env['now'] = lambda: self.tick + (121 if self.tick >= 2 and self.block == 'expired' else 0)
        env['subprocess'] = SimpleNamespace(Popen=self.launch, CalledProcessError=subprocess.CalledProcessError,
                                            TimeoutExpired=subprocess.TimeoutExpired)
        env['os'] = SimpleNamespace(getpid=lambda: 345, environ={'INVOCATION_ID': 'a' * 32})
        env['query'] = self.query
        self.enterContext(patch.object(Path, 'lstat', lambda path: self.fake_stat(path)))

    def fake_stat(self, path):
        file = '.' in path.name or path == self.env['BINARY']
        changed = self.tick and self.block == path.name and self.children[0].poll() is not None
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o640 if file else stat.S_IFDIR | 0o755,
                               st_uid=0, st_dev=1, st_ino=3, st_ctime_ns=int(changed), st_size=1)

    def advance(self, seconds):
        self.assertEqual(seconds, 1)
        self.tick += 1
        if self.tick > 13:
            raise EndOfTrace

    def launch(self, argv):
        self.assertEqual(argv, self.env['START'])
        self.assertTrue(not self.children or self.children[-1].poll() is not None)
        child = SimpleNamespace(code=None)
        child.poll = lambda: child.code
        child.terminate = lambda: setattr(child, 'code', -15)
        child.wait = lambda timeout: child.code
        self.children.append(child)
        return child

    def addresses(self, dev, dual=False):
        items = [dict(family='inet', local='192.0.2.10', scope='global', prefixlen=24)]
        if dual:
            items.append(dict(family='inet6', local='2001:db8::10', scope='global', prefixlen=64))
        return json.dumps([dict(ifname=dev, ifindex=int((self.home / dev / 'ifindex').read_text()),
                                flags=['UP'], link_type='ether', addr_info=items)])

    def query(self, command, *args, **kwargs):
        block = self.block if self.tick else ''
        if command == '/usr/sbin/ip':
            if 'get' in args:
                address = {'-4': '192.0.2.1', '-6': '2001:db8::1'}[args[1]]
                self.assertEqual(args, ('-j', args[1], 'route', 'get', address))
                return json.dumps([dict(dst=address, dev='pwbtun0', flags=[])])
            if args == ('-j', '-6', 'route', 'show', 'table', 'main', 'default'):
                return '[]'
            if args[:-1] == ('-j', 'addr', 'show', 'dev'):
                return Resume.addresses(self, args[-1])
            self.assertEqual(args, ('-j', '-4', 'route', 'show', 'table', 'main', 'default'))
            if self.tick in (2, 3):
                return '[]'
            dev = 'eth0' if self.tick < 2 else ('pwbtun1' if block == 'conflict' else 'eth1')
            return json.dumps([dict(dst='default', dev=dev, flags=[])])
        if command == '/usr/bin/systemctl':
            self.assertIn('show', args)
            name = args[-1]
            guard = name == self.env['GUARD']
            token = 'b' if guard else 'a'
            unit = dict(FragmentPath='/etc/systemd/system/' + name, DropInPaths='', NeedDaemonReload='no',
                        MainPID='0' if guard else '345', ActiveState='active', SubState='exited' if guard else 'running',
                        InvocationID=('c' if block == name else token) * 32)
            if block == 'stop' and not guard:
                unit['ActiveState'] = 'deactivating'
            if block == 'missing' and guard:
                unit['ActiveState'] = 'inactive'
            return '\n'.join(f'{key}={value}' for key, value in unit.items())
        if command == '/usr/sbin/nft':
            self.assertEqual(args, ('-n', 'list', 'table', 'inet', self.table))
            return self.rules.replace('policy drop', 'policy accept') if block == 'table' else self.rules
        if command == '/usr/bin/sha256sum':
            self.assertEqual(args[-1], self.env['BASE'] / 'core.sha256')
            return ''
        self.assertEqual(command, '/usr/bin/python3')
        self.assertEqual(args, ('-I', '-S', '-B', self.env['BASE'] / 'ready.py'))
        self.ready += 1
        if block == 'routes':
            raise subprocess.CalledProcessError(1, command)
        return ''

    def test_real_supervisor_rebinds_once_and_rechecks_routes(self):
        self.fixture()
        with redirect_stdout(self.out), self.assertRaises(EndOfTrace):
            self.env['supervise']()
        self.assertEqual(len(self.children), 2)
        self.assertEqual(self.children[0].poll(), -15)
        self.assertIsNone(self.children[1].poll())
        self.assertEqual(self.ready, 1)
        self.assertIn('TUN recovered after uplink change', self.out.getvalue())

    def test_same_link_after_suspend_rechecks_the_guard_and_restarts_once(self):
        self.fixture()
        self.env['uplink'] = lambda: ('eth0', 2, '192.0.2.1')
        self.env['now'] = lambda: self.tick + (20 if self.tick >= 3 else 0)
        with redirect_stdout(self.out), self.assertRaises(EndOfTrace):
            self.env['supervise']()
        self.assertEqual(len(self.children), 2)
        self.assertEqual(self.ready, 1)
        self.assertEqual(self.children[0].poll(), -15)
        self.assertIsNone(self.children[1].poll())

    def test_long_suspend_on_unchanged_link_needs_a_manual_start(self):
        self.fixture()
        self.env['uplink'] = lambda: ('eth0', 2, '192.0.2.1')
        self.block = 'expired'
        with self.assertRaisesRegex(SystemExit, 'expired'):
            self.env['supervise']()
        self.assertEqual(len(self.children), 1)
        self.assertEqual(self.ready, 0)

    def test_stop_changed_installation_guard_and_expiry_prevent_restart(self):
        self.fixture()
        for reason in ('missing', 'table', 'stop', 'expired', 'conflict', self.env['CORE'], self.env['GUARD'],
                       'resume.py', 'ready.py', 'guard.sha256', 'personal-default-tun.yaml', 'mihomo'):
            self.tick, self.block, self.children = 0, reason, []
            with self.subTest(reason=reason), self.assertRaises((ValueError, SystemExit, EndOfTrace)):
                self.env['supervise']()
            self.assertEqual(len(self.children), 1, reason)
            self.assertEqual(self.ready, 0)

    def test_readiness_failure_is_bounded(self):
        self.fixture()
        self.block = 'routes'
        with redirect_stdout(self.out), self.assertRaisesRegex(SystemExit, 'exhausted'):
            self.env['supervise']()
        self.assertEqual(len(self.children), 4)
        self.assertEqual(self.ready, 3)
        self.assertTrue(all(child.poll() is not None for child in self.children))
        self.assertEqual(self.out.getvalue(), '')
