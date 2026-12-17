"""Simulated local tool output only. Never inspect the test host."""
import json
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import vpn_macos_status as status

PRIVATE = 'private-link.example'
LABEL = 'org.proxyworkbench.personal-tun'
HOME = '/Library/PrivilegedHelperTools/ProxyWorkbench/'
JOB = ('/bin/launchctl', 'print', 'system/' + LABEL)
PS = ('/bin/ps', '-ww', '-p', '12345', '-o', 'pid=,uid=,lstart=,comm=')
V4 = ('/sbin/route', '-n', 'get', '-inet', '192.0.2.1')
V6 = ('/sbin/route', '-n', 'get', '-inet6', '2001:db8::1')
DNS = ('/usr/sbin/scutil', '--dns')
DAEMON = f"""system/{LABEL} = {{
    active count = 1
    type = LaunchDaemon
    state = running
    program = {HOME}vpn-helper
    arguments = {{
        {HOME}vpn-helper
        macos-service
    }}
    environment = {{
        PRIVATE => {PRIVATE}
        pid = 12345
    }}
    runs = 1
    pid = 12345
    resource coalition = {{
        state = active
    }}
}}
"""
PROCESS = f'  12345     0 Thu Dec  3 12:34:56 2026     {HOME}mihomo\n'
RESOLVER = f"""DNS configuration

resolver #1
  search domain[0] : {PRIVATE}
  nameserver[0] : 198.51.100.67
  if_index : 9 (utun7)
  flags : Request A records

DNS configuration (for scoped queries)

resolver #1
  nameserver[0] : 198.51.100.67
  if_index : 8 (en0)
"""


def route(target, interface='utun7', flags='UP,DONE,IFSCOPE,IFREF'):
    return f"""   route to: {target}
destination: default
    gateway: 198.51.100.67
  interface: {interface}
      flags: <{flags}>
"""


class MacStatus(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(status.sys, 'platform', 'darwin'))
        self.user = SimpleNamespace(getuid=lambda: 501, geteuid=lambda: 501,
                                    getgid=lambda: 20, getegid=lambda: 20)
        self.enterContext(patch.object(status, 'os', self.user))
        self.replies = {JOB: DAEMON, PS: PROCESS, V4: route(V4[-1]), V6: route(V6[-1]), DNS: RESOLVER}
        self.read = self.enterContext(patch.object(status, '_read', side_effect=self.respond))

    def respond(self, *command):
        value = self.replies[command]
        if isinstance(value, list):
            value = value.pop(0)
        return value if isinstance(value, tuple) else (0, value)

    def check(self, code, *args, error=None):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(status.main(args), code)
        for value in (PRIVATE, V4[-1], V6[-1], '198.51.100', 'utun7', 'utun8', 'en0',
                      '12345', HOME, LABEL, '12:34:56'):
            self.assertNotIn(value, out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            return
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertIs(report['local_checks_match'], code == 0)
        self.assertIs(report['ownership_verified'], False)
        self.assertIs(report['protection_verified'], False)
        return report

    def test_only_fixed_reads_and_redacted_status(self):
        self.assertEqual(self.check(0), {
            'local_checks_match': True, 'service': 'running', 'core': 'matched',
            'ipv4': 'utun', 'ipv6': 'utun', 'shared_utun': True, 'dns': 'same_utun',
            'ownership_verified': False, 'protection_verified': False,
            'hint': 'verify_ownership_and_traffic_separately',
        })
        self.assertEqual([call.args for call in self.read.call_args_list], [JOB, PS, V4, V6, DNS, JOB, PS])

    def test_tab_indentation_and_interface_zero(self):
        self.replies[JOB] = DAEMON.replace('    ', '\t')
        for command in V4, V6, DNS:
            self.replies[command] = self.replies[command].replace('utun7', 'utun0')
        self.assertEqual(self.check(0)['dns'], 'same_utun')

    def test_no_service_even_with_both_routes_and_dns_on_a_tunnel(self):
        for value, expected in [
            ((113, f'Bad request.\nCould not find service "{LABEL}" in domain for system\n'), 'missing'),
            (DAEMON.replace('state = running', 'state = not running'), 'stopped'),
            (DAEMON.replace('state = running', 'state = spawning'), 'transition'),
            (DAEMON.replace('macos-service', 'macos-service\n        extra'), 'unexpected'),
            (DAEMON.replace('macos-service', 'macos-service '), 'unexpected'),
            (DAEMON.replace('program = ', 'program = /other'), 'unexpected'),
        ]:
            with self.subTest(state=expected):
                self.read.reset_mock()
                self.replies[JOB] = value
                result = self.check(1)
                self.assertEqual((result['service'], result['core']), (expected, 'not_checked'))
                self.assertTrue(result['shared_utun'])
                self.assertNotIn(PS, [call.args for call in self.read.call_args_list])

    def test_reject_ambiguous_jobs_and_untrusted_pid_before_ps(self):
        for value in [
            (113, PRIVATE), (None, ''), DAEMON.replace('system/', 'gui/'),
            DAEMON.replace('    pid = 12345\n    resource', '    resource'),
            DAEMON.replace('runs = 1', 'pid = 12345'),
            DAEMON.replace('12345', '1'), DAEMON.replace('12345', '-A'),
            DAEMON.replace('state = running', 'state = uncertain'), DAEMON.rstrip()[:-1],
        ]:
            with self.subTest(value=value):
                self.read.reset_mock()
                self.replies[JOB] = value
                self.assertEqual(self.check(2)['service'], 'unknown')
                self.assertNotIn(PS, [call.args for call in self.read.call_args_list])

    def test_expect_root_and_exact_process_path(self):
        for value, code in [(PROCESS.replace('mihomo', 'vpn-helper'), 1),
                            (PROCESS.replace(HOME, '/other/'), 1),
                            (PROCESS.replace('0 Thu', '501 Thu'), 1),
                            (PROCESS.replace('12345', '12346'), 2), (PROCESS * 2, 2), ((1, PRIVATE), 2)]:
            with self.subTest(value=value):
                self.replies[PS] = value
                self.assertEqual(self.check(code)['core'], 'unknown' if code == 2 else 'unexpected')

    def test_restart_or_lost_evidence_during_lookup(self):
        for command, after, code, field, expected in [
            (JOB, DAEMON.replace('12345', '12346'), 1, 'service', 'changed'),
            (JOB, DAEMON.replace('runs = 1', 'runs = 2'), 1, 'service', 'changed'),
            (JOB, DAEMON.replace('state = running', 'state = exited'), 1, 'service', 'stopped'),
            (JOB, (None, ''), 2, 'service', 'unknown'),
            (PS, PROCESS.replace('12:34:56', '12:35:10'), 1, 'core', 'changed'),
            (PS, (None, ''), 2, 'core', 'unknown'),
        ]:
            with self.subTest(field=field, state=expected):
                self.replies.update({JOB: DAEMON, PS: PROCESS})
                self.replies[command] = [self.replies[command], after]
                self.assertEqual(self.check(code)[field], expected)

    def test_require_the_same_usable_utun_for_both_destinations(self):
        for value, code, expected in [
            (route(V6[-1], 'utun8'), 1, 'utun'), (route(V6[-1], 'utun7x'), 1, 'other'),
            (route(V6[-1], 'en0'), 1, 'other'), (route(V6[-1], flags='UP,REJECT'), 1, 'blocked'),
            (route(V6[-1], flags='UP,BLACKHOLE'), 1, 'blocked'), (route(V6[-1], flags='DONE'), 1, 'blocked'),
            ((1, 'route: writing to routing socket: not in table'), 1, 'no_route'),
            (route(V6[-1], flags='UP,,'), 2, 'unknown'),
            (route(V4[-1]), 2, 'unknown'), (route(V6[-1]) + 'interface: utun7', 2, 'unknown'),
            ((1, PRIVATE), 2, 'unknown'), ((None, ''), 2, 'unknown'),
        ]:
            with self.subTest(value=value):
                self.replies[V6] = value
                report = self.check(code)
                self.assertEqual((report['ipv4'], report['ipv6']), ('utun', expected))
                self.assertFalse(report['shared_utun'])

    def test_dns_only_describes_first_resolver_and_is_optional(self):
        for value, expected in [
            (RESOLVER.replace('utun7', 'en0'), 'other'),
            (RESOLVER.replace('if_index : 9 (utun7)', ''), 'unscoped'),
            ('No DNS configuration available', 'no_server'),
            (RESOLVER.replace('198.51.100.67', PRIVATE), 'unknown'),
            (RESOLVER.replace('flags', 'if_index'), 'unknown'), ((None, ''), 'unknown'),
        ]:
            with self.subTest(dns=expected):
                self.replies[DNS] = value
                self.assertEqual(self.check(0)['dns'], expected)

    def test_guards_and_help_never_read(self):
        for args in [('--',), ('--hel',), ('--help', PRIVATE), ('--pid', '12345'), (PRIVATE,)]:
            self.check(2, *args, error='invalid_arguments')
        with patch.object(status.sys, 'platform', 'linux'):
            self.check(2, error='unsupported_platform')
            for arg in ('--help', '-h'):
                with redirect_stdout(StringIO()) as help_text:
                    self.assertEqual(status.main([arg]), 0)
                self.assertIn('macos-status', help_text.getvalue())
        self.user.getegid = lambda: 21
        self.check(2, error='ordinary_user_required')
        self.user.getegid = lambda: 20
        self.user.geteuid = lambda: 502
        self.check(2, error='ordinary_user_required')
        self.user.geteuid = self.user.getuid = lambda: 0
        self.check(2, error='ordinary_user_required')
        self.read.assert_not_called()


class BoundedReads(unittest.TestCase):
    def setUp(self):
        self.spawn = self.enterContext(patch.object(status.subprocess, 'Popen'))
        self.child = self.spawn.return_value.__enter__.return_value
        self.selector = self.enterContext(patch.object(status.selectors, 'DefaultSelector'))
        self.receive = self.enterContext(patch.object(status.os, 'read'))

    def test_fixed_environment_and_short_reads(self):
        self.child.wait.return_value = self.child.poll.return_value = 0
        self.receive.side_effect = [b'first', b'second', b'']
        self.assertEqual(status._read(*JOB), (0, 'firstsecond'))
        self.spawn.assert_called_once_with(JOB, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                           stderr=subprocess.STDOUT,
                                           env={'LC_ALL': 'C', 'PATH': '/usr/bin:/bin:/usr/sbin:/sbin'})
        self.child.kill.assert_not_called()

    def test_stop_at_limit_and_timeout(self):
        self.child.poll.return_value = None
        self.receive.side_effect = [b'x' * 65536, b'y']
        self.assertEqual(status._read(*DNS), (None, ''))
        self.assertEqual([call.args[-1] for call in self.receive.call_args_list], [65537, 1])
        self.child.kill.assert_called_once()
        self.selector.return_value.__enter__.return_value.select.return_value = []
        self.assertEqual(status._read(*JOB), (None, ''))
        self.assertEqual(self.child.kill.call_count, 2)

    def test_command_unavailable_and_timeout_after_eof(self):
        self.receive.return_value = b''
        self.child.wait.side_effect = subprocess.TimeoutExpired(PRIVATE, 2)
        self.assertEqual(status._read(*PS), (None, ''))
        self.spawn.side_effect = FileNotFoundError(PRIVATE)
        self.assertEqual(status._read(*V4), (None, ''))
