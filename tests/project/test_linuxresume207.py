"""Generate the combined CLI bundle and exercise the installed supervisor offline."""
from contextlib import redirect_stdout
import hashlib
import json
import os
import unittest

from tests.vpn.linux import test_home_gateway198 as home
from tests.vpn.linux import test_linuxresume202 as base


GATEWAY = (*home._BASE, *home._HOME, '--home-client', home._SECOND)
RESUME = (*GATEWAY, *base.FLAGS, '--confirm-home-resume')


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class HomeRecovery(unittest.TestCase):
    setUp = base.Resume.setUp
    cli = base.Resume.cli
    fake_stat = base.Resume.fake_stat
    advance = base.Resume.advance

    def write(self):
        plan = self.cli(*RESUME)
        self.assertTrue(plan['home_resume'] and plan['same_uplink_only'])
        self.assertFalse(plan['core_autostart'] or plan['applied'])
        return self.cli(*RESUME, '--confirm', plan['confirmation'])

    def test_requires_separate_review_and_keeps_exact_guard(self):
        plain = self.cli(*GATEWAY)
        for args in (RESUME[:-1], (*GATEWAY, RESUME[-1]), (*base.OPTIONS, RESUME[-1])):
            self.assertEqual(self.cli(*args, success=False)['error'], 'invalid_arguments')
        result = self.cli(*RESUME, '--confirm', plain['confirmation'], success=False)
        self.assertEqual(result['error'], 'plan_changed')
        self.assertFalse(self.target.exists())
        saved = self.write()
        for name in ('enable.nft', 'remove.nft', 'guard.sha256', 'proxy-workbench-guard.service'):
            self.assertEqual(saved['sha256'][name], plain['sha256'][name])
        for script, pins in [('resume.py', 'core.sha256'), ('home-ready.py', 'home.sha256')]:
            data = (self.target / script).read_bytes()
            compile(data, script, 'exec')
            self.assertNotIn(b'private-marker', data)
            self.assertIn(hashlib.sha256(data).hexdigest(), (self.target / pins).read_text())

    def fixture(self):
        base.Resume.fixture(self)
        self.env.update(BASE=self.target, SYS=self.home, LAN_FLAG=self.home / 'lan', TUN_FLAG=self.home / 'tun')
        (self.home / 'ip_forward').write_text('0')
        self.flags = [self.env['LAN_FLAG'], self.env['TUN_FLAG']]
        for path in self.flags:
            path.write_text('1')
        self.events = []
        change = self.env['set_flag']

        def observe(path, value):
            self.events.append(path.name + value)
            change(path, value)
            if self.block == 'partial' and path == self.flags[0] and value == '1':
                raise OSError
        self.env['set_flag'] = observe

    def launch(self, argv):
        if self.children:
            self.assertEqual([p.read_text() for p in self.flags], ['0', '0'])
            self.events.append('restart')
        child = base.Resume.launch(self, argv)
        close = child.terminate

        def terminate():
            self.events.append('stop')
            close()
        child.terminate = terminate
        return child

    def query(self, command, *args, **kwargs):
        changed = self.block if self.tick >= 4 else ''
        if command == '/usr/bin/systemctl' and args[-1] == self.env['HOME']:
            mode = ('inactive', 'dead') if changed == 'manual' else ('active', 'exited')
            token = 'e' if changed == 'new' else 'd'
            return (f'ActiveState={mode[0]}\nSubState={mode[1]}\nMainPID=0\nInvocationID={token * 32}\n'
                    f'FragmentPath=/etc/systemd/system/{args[-1]}\nDropInPaths=\nNeedDaemonReload=no')
        if command == '/usr/sbin/ip':
            if args == ('-j', '-6', 'route', 'show', 'table', 'main', 'default'):
                return '[]'
            if args[1] == 'addr':
                lan = args[-1] == 'homewan0'
                local = '192.168.65.1' if lan else '192.0.2.2'
                if changed == 'source' and not lan:
                    local = '192.0.2.4'
                row = dict(ifindex=(4 if changed == 'lan' else 3) if lan else 1,
                           address='02:00:00:00:00:0' + ('3' if changed == 'mac' else '1'),
                           ifname=args[-1], link_type='ether', flags=['UP'],
                           addr_info=[dict(family='inet', local=local, prefixlen=24, scope='global')])
                return json.dumps([row])
            if 'get' in args:
                address = args[-1]
                client = address.startswith('192.168.65.')
                if client:
                    self.events.append(address)
                row = dict(dst=address, dev='homewan0' if client else 'pwbtun0')
                if changed == 'peer' and address == '192.168.65.11':
                    row['gateway'] = '192.168.65.3'
                if self.block == 'tun-route' and self.tick == 2 and args[1] == '-6':
                    row['dev'] = 'eth0'
                return json.dumps([row])
            if self.tick in (2, 3) and self.block != 'tun-route':
                return '[]'
            return json.dumps([dict(dst='default', dev='eth0',
                                    gateway='192.0.2.3' if changed == 'gateway' else '192.0.2.1')])
        if command == '/usr/bin/python3' and self.children:
            self.events.append('ready')
        return base.Resume.query(self, command, *args, **kwargs)

    def simulate(self, block):
        self.tick, self.block = 0, block
        self.children.clear()
        self.events.clear()
        for path in self.flags:
            path.write_text('1')
        with redirect_stdout(self.out):
            self.env['supervise']()

    def test_fence_before_stop_reopen_only_after_both_client_routes(self):
        self.fixture()
        for block in ('', 'tun-route'):
            with self.assertRaises(base.EndOfTrace):
                self.simulate(block)
            self.assertEqual(self.events, ['ready', 'lan0', 'tun0', 'stop', 'restart', 'ready',
                                           '192.168.65.10', '192.168.65.11', 'tun1', 'lan1'])

    def test_manual_home_stop_survives_host_recovery(self):
        self.fixture()
        with self.assertRaises(base.EndOfTrace):
            self.simulate('manual')
        self.assertEqual(self.events, ['ready', 'lan0', 'tun0', 'stop', 'restart', 'ready'])
        self.assertNotIn('Home forwarding recovered', self.out.getvalue())

    def test_mismatch_and_partial_write_stay_closed(self):
        self.fixture()
        for reason in ('mac', 'lan', 'source', 'gateway', 'table', 'home.sha256',
                       'home-ready.py', self.env['HOME'], 'new', 'peer', 'partial'):
            with self.subTest(reason=reason):
                with self.assertRaises((ValueError, OSError)):
                    self.simulate(reason)
                self.assertEqual([p.read_text() for p in self.flags], ['0', '0'])
                if reason not in ('new', 'peer', 'partial'):
                    self.assertNotIn('restart', self.events)
