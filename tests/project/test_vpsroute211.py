"""Run the CLI-generated Linux recovery supervisor with local OS fixtures."""
from contextlib import redirect_stdout
import hashlib
import json
import os
import subprocess
import unittest

from tests.vpn.linux import test_linuxresume202 as base
from tests.project import test_linuxresume207 as home


PORTAL = '--pause-on-portal'
OPTIONS = (*base.OPTIONS, PORTAL)
ROOT = '/org/freedesktop/NetworkManager'
NM = 'org.freedesktop.NetworkManager'


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class PortalRecovery(unittest.TestCase):
    setUp = base.Resume.setUp
    cli = base.Resume.cli
    fake_stat = base.Resume.fake_stat
    advance = base.Resume.advance

    def write(self):
        plan = self.cli(*OPTIONS)
        return self.cli(*OPTIONS, '--confirm', plan['confirmation'])

    def test_explicit_private_review_binds_helper_and_keeps_guard(self):
        for args in ((*base.SYSTEM, PORTAL), (*home.RESUME, PORTAL)):
            self.assertEqual(self.cli(*args, success=False)['error'], 'invalid_arguments')
        plain = self.cli(*base.OPTIONS)
        self.assertNotIn('pause_on_portal', plain)
        self.assertEqual(self.cli(*OPTIONS, '--confirm', plain['confirmation'], success=False)['error'],
                         'plan_changed')
        self.assertFalse(self.target.exists())
        saved = self.write()
        self.assertTrue(saved['pause_on_portal'])
        self.assertFalse(saved['portal_direct_access'] or saved['applied'])
        self.assertEqual(saved['portal_source'], 'NetworkManager')
        for name in ('enable.nft', 'remove.nft', 'guard.sha256', 'proxy-workbench-guard.service'):
            self.assertEqual(saved['sha256'][name], plain['sha256'][name])
        raw = (self.target / 'resume.py').read_bytes()
        self.assertNotIn(b'private-marker', raw)
        self.assertIn(hashlib.sha256(raw).hexdigest(), (self.target / 'core.sha256').read_text())
        self.assertIn('ExecStart=/usr/bin/python3 -I -S -B /etc/proxy-workbench/resume.py',
                      (self.target / 'proxy-workbench-tun.service').read_text())

    def fixture(self):
        base.Resume.fixture(self)
        self.events = []
        self.samples = {}
        self.changes = {}

    def launch(self, argv):
        self.events.append(('start', self.tick))
        child = base.Resume.launch(self, argv)
        terminate = child.terminate

        def close():
            self.events.append(('stop', self.tick))
            terminate()
        child.terminate = close
        return child

    def query(self, command, *args, **kwargs):
        if command == '/usr/sbin/ip':
            if 'get' in args:
                return base.Resume.query(self, command, *args, **kwargs)
            if args == ('-j', '-6', 'route', 'show', 'table', 'main', 'default'):
                return json.dumps([dict(dst='default', dev='eth0', gateway='2001:db8::1')])
            if args == ('-j', 'addr', 'show', 'dev', 'eth0'):
                return base.Resume.addresses(self, 'eth0', dual=True)
            self.assertEqual(args, ('-j', '-4', 'route', 'show', 'table', 'main', 'default'))
            return json.dumps([dict(dst='default', dev='eth0', gateway='192.0.2.1')])
        if command != '/usr/bin/busctl':
            return base.Resume.query(self, command, *args, **kwargs)
        self.assertEqual(args[:6], ('--system', '--no-pager', '--json=short', '--auto-start=no',
                                    '--allow-interactive-authorization=no', '--timeout=1s'))
        self.assertLessEqual(kwargs['timeout'], 2)
        overrides = self.changes.get(self.tick, {})
        if args[6] == 'call':
            self.assertEqual(args[7:], ('org.freedesktop.DBus', '/org/freedesktop/DBus',
                                       'org.freedesktop.DBus', 'GetNameOwner', 's', NM))
            return json.dumps(dict(type='s', data=[':1.55']))
        self.assertEqual(args[6:8], ('get-property', ':1.55'))
        path, interface, key = args[8:]
        primary = ROOT + '/ActiveConnection/' + overrides.get('id', '7')
        device = ROOT + '/Devices/2'
        if path == ROOT:
            self.assertEqual(interface, NM)
            fields = dict(Connectivity=4, ConnectivityCheckEnabled=True, PrimaryConnection=primary)
        elif path == primary:
            self.assertEqual(interface, NM + '.Connection.Active')
            fields = dict(State=2, Type='802-11-wireless', Default=True, Default6=True, Devices=[device])
        elif interface == NM + '.Device.Wireless':
            self.assertEqual((path, key), (device, 'ActiveAccessPoint'))
            fields = dict(ActiveAccessPoint=ROOT + '/AccessPoint/1')
        else:
            self.assertEqual((path, interface), (device, NM + '.Device'))
            fields = dict(State=100, ActiveConnection=primary, Interface='eth0',
                          Ip4Connectivity=4, Ip6Connectivity=4)
        value = overrides.get(key, fields[key])
        if key == 'Connectivity':
            n = self.samples.get(self.tick, 0)
            self.samples[self.tick] = n + 1
            if overrides.get('stop_at') == n + 1:
                self.block = 'stop'
            if overrides.get('portal_at') == n + 1:
                value = 2
            if value == 'timeout':
                raise subprocess.TimeoutExpired(command, 1)
            if value == 'malformed':
                return '{"type":"u","data":true}'
        signature = ('o' if key in ('PrimaryConnection', 'ActiveConnection', 'ActiveAccessPoint')
                     else {list: 'ao', bool: 'b', str: 's', int: 'u'}[type(value)])
        return json.dumps(dict(type=signature, data=value))

    def simulate(self, exception=base.EndOfTrace):
        with redirect_stdout(self.out), self.assertRaises(exception):
            self.env['supervise']()

    def test_initial_portal_refuses_even_first_core(self):
        self.fixture()
        self.changes = {0: dict(Connectivity=2)}
        self.simulate(SystemExit)
        self.assertEqual(self.events, [])

    def test_first_device_portal_stops_without_route_change_waits_for_stable_full(self):
        self.fixture()
        self.changes = {2: dict(Ip6Connectivity=2), 3: dict(Connectivity=3),
                        4: dict(Connectivity=0), 5: dict(ConnectivityCheckEnabled=False),
                        6: dict(Connectivity='timeout'), 7: dict(Connectivity='malformed'),
                        8: dict(Interface='eth1'), 9: dict(Ip4Connectivity=2),
                        10: dict(id='8')}
        self.simulate()
        self.assertEqual(self.events, [('start', 0), ('stop', 2), ('start', 12)])
        self.assertEqual(self.ready, 1)
        self.assertEqual(self.out.getvalue().count('TUN paused'), 1)
        self.assertEqual(self.out.getvalue().count('TUN recovered'), 1)
        self.assertNotIn(ROOT, self.out.getvalue())

    def test_portal_returns_before_launch_and_after_route_check(self):
        self.fixture()
        self.changes = {2: dict(Connectivity=2), 4: dict(portal_at=2), 6: dict(portal_at=3)}
        self.simulate()
        self.assertEqual(self.events, [('start', 0), ('stop', 2), ('start', 6), ('stop', 6), ('start', 8)])
        self.assertEqual(self.ready, 2)
        self.assertEqual(self.out.getvalue().count('TUN recovered'), 1)

    def test_new_activation_on_unchanged_uplink_cannot_reuse_old_core(self):
        self.fixture()
        self.changes = {tick: dict(id=str(min(tick, 5))) for tick in range(2, 14)}
        self.simulate()
        self.assertEqual(self.events, [('start', 0), ('stop', 2), ('start', 6)])

    def test_service_stop_and_firewall_change_during_hold_prevent_return(self):
        self.fixture()
        self.changes = {2: dict(Connectivity=2)}
        for reason in ('table', 'stop', 'resume.py'):
            self.tick, self.block = 0, reason
            self.events.clear()
            self.children.clear()
            with self.subTest(reason=reason):
                self.simulate(ValueError)
                self.assertEqual(self.events, [('start', 0), ('stop', 2)])
                self.assertEqual(self.ready, 0)

    def test_stop_during_final_observation_cancels_pending_start(self):
        self.fixture()
        self.changes = {2: dict(Connectivity=2), 4: dict(stop_at=2)}
        self.simulate(ValueError)
        self.assertEqual(self.events, [('start', 0), ('stop', 2)])

    def test_plain_recovery_stops_on_first_route_loss_without_network_manager(self):
        self.write = base.Resume.write.__get__(self)
        self.query = base.Resume.query.__get__(self)
        self.fixture()
        self.simulate()
        self.assertEqual(self.events, [('start', 0), ('stop', 2), ('start', 5)])

    def test_hold_cannot_extend_existing_deadline(self):
        self.fixture()
        self.changes = {2: dict(Connectivity=2), 3: dict(Connectivity=2)}
        self.env['now'] = lambda: self.tick + (121 if self.tick >= 3 else 0)
        self.simulate(SystemExit)
        self.assertEqual(self.events, [('start', 0), ('stop', 2)])
