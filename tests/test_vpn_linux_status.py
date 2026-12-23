"""Simulated Linux systemd, interface and route replies only."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zoneinfo  # noqa: F401  It asks for the settings of the real system once, so before a test calls it Linux.

from proxy_workbench import vpn_linux_status as status


CORE = 'proxy-workbench-tun.service'
GUARD = 'proxy-workbench-guard.service'
PRIVATE = 'private-link /secret/private.log 198.51.100.42'


def reply(stdout, code=0, stderr=PRIVATE):
    return subprocess.CompletedProcess([], code, stdout.encode(), stderr.encode())


def service(state='active', sub='running', pid='23456', load='loaded'):
    return reply(f'MainPID={pid}\nSubState={sub}\nLoadState={load}\nActiveState={state}\n')


def route(dst, dev='pwbtun0', **fields):
    return reply(json.dumps([dict(dst=dst, dev=dev, prefsrc='198.51.100.42', **fields)]))


class LinuxStatus(unittest.TestCase):
    def setUp(self):
        self.replies = {
            CORE: service(), GUARD: service('active', 'exited', '0'),
            '192.0.2.1': route('192.0.2.1'), '2001:db8::1': route('2001:db8::1'),
        }
        self.enterContext(patch.object(status.sys, 'platform', 'linux'))
        self.user = SimpleNamespace(getuid=lambda: 1000, geteuid=lambda: 1000,
                                    getgid=lambda: 1000, getegid=lambda: 1000)
        self.enterContext(patch.object(status, 'os', self.user))
        self.links = self.enterContext(patch.object(status.socket, 'if_nameindex',
                                                   return_value=[(1, PRIVATE), (2, 'pwbtun0')], create=True))
        self.run = self.enterContext(patch.object(status.subprocess, 'run', side_effect=self.respond))

    def respond(self, command, **options):
        result = self.replies[command[-1]]
        if isinstance(result, list):
            result = result.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def check(self, code, *args, error=None):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(status.main(args), code)
        for private in PRIVATE.split() + ['192.0.2.1', '2001:db8', 'pwbtun0', '23456']:
            self.assertNotIn(private, out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            return
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertIs(report['ready'], code == 0)
        self.assertIs(report['firewall_verified'], False)
        return report

    def test_only_fixed_local_reads(self):
        self.assertEqual(self.check(0), dict(ready=True, core='running', guard_unit='active',
                                             interface='present', ipv4='tun', ipv6='tun',
                                             firewall_verified=False, recovery=dict(
                                                 outcome='unknown', timeline=[], leak_evidence='unknown')))
        show = ('systemctl', '--system', '--no-pager', '--no-ask-password', 'show', '--all',
                '--property=LoadState,ActiveState,SubState,MainPID')
        core = (*show[:-1], show[-1] + ',InvocationID,NRestarts,StatusText,Result', CORE)
        self.assertEqual([call.args[0] for call in self.run.call_args_list], [
            core, (*show, GUARD),
            ('ip', '-j', '-4', 'route', 'get', '192.0.2.1'),
            ('ip', '-j', '-6', 'route', 'get', '2001:db8::1'),
            (*show, GUARD), core])
        for call in self.run.call_args_list:
            self.assertEqual(call.kwargs, dict(env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin',
                                                    'LC_ALL': 'C', 'SYSTEMD_COLORS': '0'},
                                               stdin=subprocess.DEVNULL, capture_output=True, timeout=3))

    def test_running_core_without_interface(self):
        self.links.return_value = [(1, PRIVATE)]
        report = self.check(1)
        self.assertEqual((report['core'], report['interface']), ('running', 'missing'))

    def test_guard_can_outlive_core(self):
        for state, sub, expected in [('inactive', 'dead', 'stopped'), ('failed', 'failed', 'failed'),
                                     ('activating', 'start', 'transition'), ('active', 'exited', 'no_process'),
                                     ('activating', 'auto-restart', 'restarting'),
                                     ('deactivating', 'stop', 'transition')]:
            with self.subTest(state=state, sub=sub):
                self.replies[CORE] = service(state, sub, '0')
                report = self.check(1)
                self.assertEqual((report['guard_unit'], report['core']), ('active', expected))

    def test_guard_must_be_active_exited(self):
        for response, expected in [(service(), 'unexpected'), (service('failed', 'failed', '0'), 'failed'),
                                   (service('inactive', 'dead', '0'), 'stopped'),
                                   (service(load='not-found'), 'missing'), (service(load='masked'), 'unavailable')]:
            with self.subTest(expected=expected):
                self.replies[GUARD] = response
                self.assertEqual(self.check(1)['guard_unit'], expected)

    def test_restart_or_guard_stop_during_lookup(self):
        self.replies[CORE] = [service(), service(pid='23457')]
        self.assertEqual(self.check(1)['core'], 'restarting')
        self.replies[CORE] = service()
        self.replies[GUARD] = [service('active', 'exited', '0'), service('inactive', 'dead', '0')]
        self.assertEqual(self.check(1)['guard_unit'], 'stopped')

    def test_routes_are_independent(self):
        self.replies['192.0.2.1'] = route('192.0.2.1', 'pwbtun01')
        self.replies['2001:db8::1'] = reply('', 2, 'RTNETLINK answers: Network is unreachable\n')
        report = self.check(1)
        self.assertEqual((report['ipv4'], report['ipv6']), ('other', 'no_route'))
        self.replies['2001:db8::1'] = route('2001:db8::1', PRIVATE)
        self.replies['192.0.2.1'] = route('192.0.2.1', flags=['linkdown'])
        report = self.check(1)
        self.assertEqual((report['ipv4'], report['ipv6']), ('no_route', 'other'))

    def test_no_success_from_malformed_or_unavailable_data(self):
        for key, field, inputs in [
            (CORE, 'core', [service(pid='?'), reply('MainPID=1\nMainPID=2'), reply(PRIVATE),
                            FileNotFoundError(PRIVATE), subprocess.TimeoutExpired(PRIVATE, 3)]),
            ('192.0.2.1', 'ipv4', [reply(PRIVATE, 2), reply('[]'), route('192.0.2.2'),
                                   reply('[{"dev":"other","dev":"pwbtun0","dst":"192.0.2.1"}]'),
                                   reply('[' + '1,' * 35000 + '0]'), PermissionError(PRIVATE)]),
        ]:
            original = self.replies[key]
            for response in inputs:
                with self.subTest(field=field, response=response):
                    self.replies[key] = response
                    self.assertEqual(self.check(2)[field], 'unknown')
            self.replies[key] = original
        for error in (OSError(PRIVATE), UnicodeError(PRIVATE)):
            self.links.side_effect = error
            self.assertEqual(self.check(2)['interface'], 'unknown')

    def test_usage_and_platform_guards_precede_reads(self):
        for args in [('--',), ('--hel',), ('--help', PRIVATE), ('--unit', PRIVATE), (PRIVATE,)]:
            self.check(2, *args, error='invalid_arguments')
        with patch.object(status.sys, 'platform', 'darwin'):
            self.check(2, error='unsupported_platform')
            with redirect_stdout(StringIO()) as help_text:
                self.assertEqual(status.main(['--help']), 0)
            self.assertIn('linux-status', help_text.getvalue())
        self.user.geteuid = lambda: 0
        self.check(2, error='ordinary_user_required')
        self.user.geteuid = lambda: 1001
        self.check(2, error='ordinary_user_required')
        self.run.assert_not_called()
        self.links.assert_not_called()
