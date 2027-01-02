"""The disposable-machine checks themselves: refusal, guard, relay and verdicts. Loopback only, no system change."""
import base64
from contextlib import contextmanager, redirect_stderr, redirect_stdout, suppress
import ctypes
import dataclasses
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn.ssh import port as ssh_port, port_windows as ssh_port_windows
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.desktop.test_windows_login195 import RunKey

FOLDER = Path(__file__).resolve().parents[2] / 'packaging' / 'native_checks'
sys.path.insert(0, str(FOLDER))
try:
    import app_routes
    import split_tun as tun
    import unix_ssh
    import windows_login as login
    import windows_ssh as shell
finally:
    sys.path.remove(str(FOLDER))

SCRIPTS = ('split_tun.py', 'app_routes.py', 'windows_login.py', 'windows_ssh.py', 'unix_ssh.py')
CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


def failure(case, code, call, *args, **kwargs):
    with case.assertRaises(tun.CheckFailed) as caught:
        call(*args, **kwargs)
    case.assertEqual(caught.exception.code, code)
    return caught.exception


class Refusal(unittest.TestCase):
    def run_scripts(self, *runs):
        """Start all of them together. Return exit code, stdout and stderr in the same order."""
        env = {k: v for k, v in os.environ.items() if k not in ('GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT',
                                                                'GITHUB_STEP_SUMMARY')}
        children = [subprocess.Popen([sys.executable, '-B', *map(str, args)], env=env | values, text=True,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    for args, values in runs]
        results = [child.communicate(timeout=30) for child in children]
        return [(child.returncode, *result) for child, result in zip(children, results)]

    def test_only_a_github_hosted_machine_is_accepted(self):
        # A self-hosted runner sets GITHUB_ACTIONS too. It can be the owner's own computer.
        own = dict(GITHUB_ACTIONS='true', RUNNER_ENVIRONMENT='self-hosted')
        *checks, guard = self.run_scripts(
            *(([FOLDER / script], own if index % 2 else {}) for index, script in enumerate(SCRIPTS)),
            ([FOLDER / 'split_tun.py', '--guard'], own))
        for code, out, err in checks:
            self.assertEqual((code, json.loads(out)), (2, dict(ok=False, code='disposable_machine_required')), err)
        self.assertEqual(guard[:2], (2, ''))
        hosted = dict(own, RUNNER_ENVIRONMENT='github-hosted')
        tun.disposable(('win32',), hosted, 'win32')
        failure(self, 'unsupported_platform', tun.disposable, ('win32',), hosted, 'linux')
        failure(self, 'disposable_machine_required', tun.disposable, ('win32',), dict(GITHUB_ACTIONS='true'), 'win32')

    def test_account_side_checks_the_machine_before_anything_else(self):
        with tempfile.TemporaryDirectory() as home:
            request, result = Path(home) / 'request.json', Path(home) / 'result.json'
            request.write_text(json.dumps(dict(environment=dict(RUNNER_ENVIRONMENT='self-hosted'), seconds=5,
                                               sid='S-1', result=str(result))))
            for code, _, err in self.run_scripts(*(([FOLDER / script, '--as-user', request], {})
                                                   for script in ('windows_login.py', 'windows_ssh.py'))):
                self.assertNotEqual(code, 0)
                self.assertIn('disposable_machine_required', err)
            self.assertFalse(result.exists())


class Report(unittest.TestCase):
    def test_exit_code_and_summary_without_private_detail(self):
        broken = Mock(side_effect=ValueError('private-path'))
        refused = Mock(side_effect=tun.CheckFailed('no_answer', 'private-log'))
        with tempfile.TemporaryDirectory() as home:
            summary = Path(home) / 'summary.md'
            for action, code, report in ((lambda: dict(ok=True, status=200), 0, dict(ok=True, status=200)),
                                         (refused, 1, dict(ok=False, code='no_answer')),
                                         (broken, 1, dict(ok=False, code='unexpected_error'))):
                with patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)), redirect_stdout(io.StringIO()) as out, \
                        redirect_stderr(io.StringIO()) as log:
                    self.assertEqual(tun.finish('Title', action), code)
                self.assertEqual(json.loads(out.getvalue()), report)
                self.assertEqual('private' in log.getvalue(), code != 0)
            text = summary.read_text()
        self.assertEqual((text.count('### Title'), 'private' in text), (3, False))


class GuardProcess(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.log = self.home / 'log'
        self.log.touch()

    def command(self, limit=30, reading=20):
        return [sys.executable, '-B', '-c',
                f'import sys; sys.path.insert(0, {str(FOLDER)!r}); import split_tun\n'
                f'split_tun.Guard.pause, split_tun.Guard.reading = .05, {reading}\n'
                f'raise SystemExit(split_tun.guard_loop(sys.stdin, sys.stdout, {limit}))']

    def write(self, text, code=0):
        script = 'import sys; open(sys.argv[1], "a").write(sys.argv[2] + "\\n"); sys.exit(int(sys.argv[3]))'
        return [sys.executable, '-S', '-c', script, str(self.log), text, str(code)]

    def lines(self):
        return self.log.read_text().split()

    def test_lost_caller_restores_in_reverse_including_a_half_failed_change(self):
        with self.assertRaises(ZeroDivisionError), tun.Machine(command=self.command()) as machine:
            machine.change('first', self.write('do-1'), [self.write('undo-1a'), self.write('undo-1b')])
            machine.change('kept', self.write('do-2'), [self.write('undo-2')])
            machine.ask('forget', label='kept')
            error = failure(self, 'third_failed', machine.change, 'third', self.write('do-3', 7),
                            [self.write('undo-3')])
            self.assertNotIn(str(self.log), error.code)
            self.assertEqual(self.lines(), ['do-1', 'do-2', 'do-3'])
            1 / 0
        self.assertEqual(self.lines()[3:], ['undo-3', 'undo-1a', 'undo-1b'])
        self.assertEqual(machine.closing, dict(ok=True, restored=True, left=[], expired=False))

    def test_undo_retries_reads_saved_input_and_reports_what_is_left(self):
        script = ('import pathlib, sys; p = pathlib.Path(sys.argv[1]); n = len(p.read_text().split());'
                  'open(p, "a").write(sys.stdin.read() + "\\n"); sys.exit(n < 1)')
        retry = [sys.executable, '-S', '-c', script, str(self.log)]
        with self.assertRaises(tun.CheckFailed) as caught, tun.Machine(command=self.command()) as machine:
            machine.change('stuck', [], [self.write('never', 1)])
            machine.change('slow', [], [retry], undo_stdin='saved', attempts=3)
        self.assertEqual(self.lines(), ['saved', 'saved', 'never'])
        self.assertEqual((caught.exception.code, caught.exception.detail), ('not_restored', 'stuck'))

    def test_time_limit_restores_while_the_caller_still_waits(self):
        with self.assertRaises(tun.CheckFailed) as caught, tun.Machine(command=self.command(1)) as machine:
            machine.change('first', [], [self.write('undone')])
            tun.wait(self.lines, 'not_undone', 15, .05)
            self.assertIsNone(machine.closing)
            machine.start('late', ('missing', ''), b'')
        self.assertIn(caught.exception.code, ('time_limit', 'guard_lost'))
        self.assertTrue(machine.closing['expired'] and machine.closing['restored'])
        self.assertEqual(self.lines(), ['undone'])

    def test_results_after_an_early_restore_are_not_accepted(self):
        # The caller has no more requests, for example while another account works.
        with self.assertRaises(tun.CheckFailed) as caught, tun.Machine(command=self.command(.2)) as machine:
            tun.wait(lambda: machine.child.poll() is not None, 'guard_running', 15, .05)
        self.assertEqual((caught.exception.code, machine.closing['left']), ('time_limit', []))

    @unittest.skipIf(os.name == 'nt', 'an executable script')
    def test_core_that_ignores_its_input_does_not_block_the_guard(self):
        core = self.home / 'core'
        core.write_text(f'#!/bin/sh\necho $$ >> {self.log}\necho deaf\nexec sleep 60\n')
        core.chmod(0o700)
        digest = hashlib.sha256(core.read_bytes()).hexdigest()
        with tun.Machine(command=self.command(reading=2)) as machine:
            error = failure(self, 'core_not_reading', machine.start, 'core', (core, digest), bytes(2 ** 20))
            pid, = map(int, self.lines())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)
            machine.start('core', (core, digest), b'small')  # the name is free again
        self.assertIn('deaf', error.detail)

    @unittest.skipIf(os.name == 'nt', 'POSIX signals and an executable script')
    def test_stopped_guard_ends_its_core_first(self):
        core = self.home / 'core'
        core.write_text(f'#!{sys.executable}\nimport signal, sys, time\n'
                        f'log = open({str(self.log)!r}, "a", buffering=1)\n'
                        'def end(*_): log.write("core-ended\\n"); print("bye"); sys.exit()\n'
                        'signal.signal(signal.SIGTERM, end)\n'
                        'log.write(sys.stdin.read() + "\\n")\ntime.sleep(60)\n')
        core.chmod(0o700)
        digest = hashlib.sha256(core.read_bytes()).hexdigest()
        with tun.Machine(command=self.command()) as machine:
            machine.change('route', [], [self.write('route-undone')])
            failure(self, 'core_changed', machine.start, 'core', (core, '0' * 64), b'')
            machine.start('core', (core, digest), b'profile')
            tun.wait(lambda: self.lines() == ['profile'], 'core_not_started', 15, .02)
            failure(self, 'already_started', machine.start, 'core', (core, digest), b'')
            machine.child.send_signal(signal.SIGTERM)
        self.assertEqual(self.lines(), ['profile', 'core-ended', 'route-undone'])
        self.assertTrue(machine.closing['restored'])


class SystemChanges(unittest.TestCase):
    def setUp(self):
        self.changes = []
        self.machine = SimpleNamespace(change=lambda label, do, undo, **kw: self.changes.append((label, do, undo, kw)))

    def test_alias_has_no_stored_setting_and_an_exact_way_back(self):
        do, undo = tun.alias_commands(tun.NODE_IP, 'darwin')
        self.assertEqual((do[:3], undo), (['/sbin/ifconfig', 'lo0', 'alias'],
                                          ['/sbin/ifconfig', 'lo0', '-alias', tun.NODE_IP]))
        with patch.object(tun, 'windows_tool', lambda name: 'S:\\' + name):
            do, undo = tun.alias_commands(tun.NODE_IP, 'win32')
        for command, verb in ((do, 'add'), (undo, 'delete')):
            self.assertEqual(command[:6], ['S:\\netsh.exe', 'interface', 'ipv4', verb, 'address', 'name=1'])
            self.assertEqual(command[-1], 'store=active')

    def test_mac_trust_rule_is_put_back_byte_for_byte(self):
        authority = SimpleNamespace(root='/work/root.pem', fingerprint='ab' * 20)
        saved = '<plist>original</plist>\n'
        with patch.object(tun, 'sys', SimpleNamespace(platform='darwin', stderr=sys.stderr)), \
                patch.object(tun.subprocess, 'run', return_value=SimpleNamespace(stdout=saved)):
            tun.add_trust(self.machine, authority)
        rule, trust = self.changes
        self.assertEqual(rule[1][-1], 'allow')
        self.assertEqual((rule[2], rule[3]), ([rule[1][:-1]], dict(undo_stdin=saved)))
        self.assertEqual([command[1] for command in trust[2]], ['remove-trusted-cert', 'delete-certificate'])
        self.assertIn('ab' * 20, trust[2][1])

    def test_mac_trust_rule_refusal_uses_only_process_local_trust(self):
        authority = SimpleNamespace(root='/work/root.pem', fingerprint='ab' * 20)
        saved = '<plist>original</plist>\n'
        authority.root_pem = 'one test root'
        changes, forgotten = [], []

        class Machine:
            def change(self, label, do, undo, **options):
                if label == 'trust_rule':
                    raise tun.CheckFailed('trust_rule_failed', 'NO (-60005)')
                changes.append((label, do, undo, options))

            def ask(self, operation, **fields):
                forgotten.append((operation, fields))
                return dict(ok=True)

        with patch.object(tun, 'sys', SimpleNamespace(platform='darwin', stderr=sys.stderr)), \
                patch.object(tun.subprocess, 'run', return_value=SimpleNamespace(stdout=saved)):
            self.assertEqual(tun.add_trust(Machine(), authority), authority.root_pem)
        self.assertEqual(forgotten, [('forget', {'label': 'trust_rule'})])
        self.assertEqual(changes, [])

    def test_mac_refusal_cannot_hide_a_changed_rule_or_another_failure(self):
        authority = SimpleNamespace(root='test.pem', fingerprint='ab' * 20, root_pem='test')
        for detail, after in [('NO (-60005)', 'changed'), ('other refusal', 'saved')]:
            machine = Mock()
            machine.change.side_effect = tun.CheckFailed('trust_rule_failed', detail)
            with patch.object(tun.sys, 'platform', 'darwin'), patch.object(tun.subprocess, 'run',
                    side_effect=[SimpleNamespace(stdout='saved'), SimpleNamespace(stdout=after)]):
                failure(self, 'trust_rule_failed', tun.add_trust, machine, authority)
            machine.ask.assert_not_called()


class Nodes(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.authority = tun.Authority(home, (tun.NODE_NAME, tun.SERVICE_NAME))
        self.links = tun.node_links({kind: 20000 + index for index, kind in enumerate(tun.KINDS)})
        self.nodes = {label: vpn_nodes.parse(link.encode())[0] for label, link in self.links.items()}

    def test_six_protocols_and_one_route_per_profile(self):
        self.assertEqual({node.kind for node in self.nodes.values()},
                         {'vless', 'vmess', 'trojan', 'ss', 'hysteria2', 'tuic'})
        for platform in ('macos', 'windows'):
            for node in self.nodes.values():
                profile = json.loads(vpn_nodes.render(node, tun.SERVICE_NAME, None, None, address=tun.TARGET_IP,
                                                      platform=platform).to_bytes())
                self.assertEqual(profile['tun']['route-address'], [tun.TARGET_IP + '/32'])
                self.assertEqual(profile['proxies'][0]['server'], tun.NODE_IP)

    def test_each_listener_reaches_only_its_own_login(self):
        with tun.Exit(self.authority.server, tun.TARGET_IP + ':443', tun.KINDS) as exit_:
            document = json.loads(tun.server_document(self.nodes, self.authority, exit_))
        self.assertEqual([row['name'] for row in document['listeners']], list(tun.KINDS))
        self.assertEqual({row['listen'] for row in document['listeners']}, {tun.NODE_IP})
        self.assertEqual(document['rules'][-1], 'MATCH,REJECT')
        self.assertNotIn('DIRECT', str(document['rules']))
        for label, proxy, rule in zip(tun.KINDS, document['proxies'], document['rules'][:-1], strict=True):
            self.assertEqual((proxy['username'], proxy['password']), (label, exit_.logins[label]))
            self.assertEqual(rule, f'AND,((IN-NAME,{label}),(IP-CIDR,{tun.TARGET_IP}/32,no-resolve),'
                                   f'(DST-PORT,443)),via-{label}')
        self.assertEqual(len(set(exit_.logins.values())), len(tun.KINDS))

    def test_exit_answers_one_target_for_known_logins(self):
        with tun.Exit(self.authority.server, tun.TARGET_IP + ':443', ('vless', 'ss')) as exit_:
            with tunnel(exit_, 'ss') as sock:
                status, body = tun.fetch(sock, tun.SERVICE_NAME, self.authority.root, '/a')
            self.assertEqual((status, body), ('HTTP/1.1 200 OK', exit_.answer('/a')))
            self.assertEqual(exit_.seen, [('ss', '/a')])
            for options in (dict(password='0' * 32), dict(target=tun.TARGET_IP + ':80'), dict(target='other.test:443')):
                with self.assertRaises(ConnectionRefusedError):
                    tunnel(exit_, 'ss', **options)
            self.assertEqual((len(exit_.refused), len(exit_.seen)), (3, 1))
            with tunnel(exit_, 'ss') as sock, self.assertRaises(ssl.SSLCertVerificationError):
                tun.fetch(sock, 'wrong.pwb-check.test', self.authority.root, '/a')


def tunnel(exit_, label, *, password=None, target=tun.TARGET_IP + ':443'):
    """Stand in for the node: the same CONNECT that the server core sends to the test exit."""
    sock = socket.create_connection((tun.LOCAL, exit_.port), timeout=5)
    login_ = base64.b64encode(f'{label}:{password or exit_.logins[label]}'.encode()).decode()
    sock.sendall(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\nProxy-Authorization: Basic {login_}\r\n\r\n'.encode())
    if ' 200 ' not in tun._head(sock)[0]:
        sock.close()
        raise ConnectionRefusedError
    return sock


class CheckFlow(unittest.TestCase):
    """check_profile() with a modelled route table and a real TLS exit."""

    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.authority = tun.Authority(home, (tun.NODE_NAME, tun.SERVICE_NAME))
        self.exit = self.enterContext(tun.Exit(self.authority.server, tun.TARGET_IP + ':443', tun.KINDS))
        self.link = tun.node_links(dict.fromkeys(tun.KINDS, 20443))['trojan']
        self.up, self.appears, self.stays, self.early = False, True, False, 0
        self.defaults, self.via, self.started, self.other = [['0.0.0.0/0', 'en0', '192.0.2.1', None]], 'trojan', [], b''
        self.enterContext(patch.multiple(tun, lookup=self.lookup, default_routes=lambda: list(self.defaults),
                                         resolvers=lambda: ['192.0.2.53']))
        original = tun.wait
        self.enterContext(patch.object(tun, 'wait', lambda probe, code, seconds=0, pause=0:
                                       original(probe, code, .05, .01)))
        self.enterContext(patch.object(tun, 'socket', SimpleNamespace(create_connection=self.connect)))
        self.baseline = tun.observe()

    def lookup(self, address):
        if address == tun.TARGET_IP and self.up:
            return True, 'utun7'
        return False, 'lo0' if address == tun.NODE_IP else 'en0'

    def connect(self, address, timeout):
        self.assertTrue(self.up)
        if address == (tun.TARGET_IP, 443):
            if self.early:
                self.early -= 1
                raise ConnectionResetError
            return tunnel(self.exit, self.via)
        self.assertEqual(address, (tun.TARGET_IP, 8443))
        ours, theirs = socket.socketpair()
        self.addCleanup(theirs.close)
        theirs.sendall(self.other)
        theirs.shutdown(socket.SHUT_WR)
        return ours

    def start(self, name, core, config):
        self.started.append(config)
        self.up = self.appears

    def ask(self, op, name):
        self.assertEqual((op, name), ('stop', 'client'))
        self.up = self.stays
        return dict(ok=True, running=True, log='core log')

    def check(self):
        return tun.check_profile(self, ('core', 'digest'), 'trojan', self.link, 'macos', self.exit,
                                 self.authority.root, self.baseline)

    def test_exact_exported_bytes_and_a_verified_answer(self):
        row = self.check()
        node, = vpn_nodes.parse(self.link.encode())
        expected = vpn_nodes.render(node, tun.SERVICE_NAME, None, None, address=tun.TARGET_IP,
                                    platform='macos').to_bytes()
        self.assertEqual(self.started, [expected])
        self.assertEqual((row['protocol'], row['status'], row['attempts']), ('trojan', 200, 1))
        self.assertEqual(row['sha256'], hashlib.sha256(expected).hexdigest())
        self.assertNotIn(node.credential, str(row))
        self.assertFalse(self.up)

    def test_process_local_ca_still_checks_the_export_and_uses_the_same_routes(self):
        node, = vpn_nodes.parse(self.link.encode())
        profile = vpn_nodes.render(node, tun.SERVICE_NAME, None, None, address=tun.TARGET_IP,
                                   platform='macos').to_bytes()
        args = self, ('core', 'digest'), 'trojan', self.link, 'macos', self.exit, self.authority.root, self.baseline
        with patch.object(tun.subprocess, 'run') as check:
            check.return_value.returncode = 1
            failure(self, 'export_refused', tun.check_profile, *args, test_ca=self.authority.root_pem)
            self.assertEqual(self.started, [])
            check.return_value.returncode = 0
            row = tun.check_profile(*args, test_ca=self.authority.root_pem)
        for call in check.call_args_list:
            self.assertIn('-t', call.args[0])
            self.assertEqual(call.kwargs['input'], profile)
        self.assertEqual(row['status'], 200)
        actual = json.loads(self.started[0])
        self.assertEqual(actual.pop('tls'), {'custom-certifactes': [self.authority.root_pem]})
        self.assertEqual(actual, json.loads(profile))
        self.assertFalse(self.up)

    def test_changed_default_route_wrong_node_open_port_and_leftover_route_fail(self):
        def moved(name, core, config):
            CheckFlow.start(self, name, core, config)
            self.defaults = [['0.0.0.0/0', 'utun7', 'None', None]]

        with patch.object(self, 'start', moved, create=True):
            error = failure(self, 'trojan_main_route_changed', self.check)
        self.assertIn('core log', error.detail)
        self.assertFalse(self.up)
        self.defaults = self.baseline['defaults']
        self.via = 'vless'
        failure(self, 'trojan_wrong_node', self.check)
        self.via, self.other = 'trojan', b'x'
        failure(self, 'trojan_other_port_open', self.check)
        self.other, self.stays = b'', True
        failure(self, 'trojan_route_left', self.check)
        failure(self, 'target_already_tunnelled', self.check)

    def test_missing_tunnel_is_logged_and_an_early_close_is_retried(self):
        self.appears = False
        with patch.object(tun.time, 'sleep'):
            failure(self, 'trojan_tunnel_missing', self.check)
            first, second = map(json.loads, self.started)
            # An early connection may close. A node that never answers is an error.
            self.appears, self.early = True, 2
            self.assertEqual(self.check()['attempts'], 3)
            self.early = 100
            self.assertIn('ConnectionResetError', failure(self, 'trojan_no_answer', self.check).detail)
        self.assertEqual((first.pop('log-level'), second.pop('log-level')), ('silent', 'info'))
        self.assertEqual(first, second)


class AppRoutes(unittest.TestCase):
    def report(self, supported):
        def native(allowed, blocked):
            results = {allowed: dict(rule='PROCESS-NAME', status=200) if supported else dict(rule='MATCH', status=502),
                       blocked: dict(rule='PROCESS-NAME' if supported else 'MATCH', status=502)}
            return dict(allowed=allowed, blocked=blocked, results=results, missing=0 if supported else 2,
                        exit_requests=int(supported), direct_requests=0)

        def launcher(allowed, blocked):
            return dict(allowed=allowed, results={allowed: 200, blocked: 'app_blocked'}, exit_requests=1,
                        direct_requests=0)

        pairs = ('curl', 'nc'), ('nc', 'curl')
        return dict(ok=supported, version='v1', native=dict(supported=supported, checks=[native(*p) for p in pairs]),
                    run_mac=dict(supported=True, checks=[launcher(*p) for p in pairs]),
                    recommended='PROCESS-NAME' if supported else 'run-mac',
                    **({} if supported else dict(code='macos_process_not_found')))

    def test_mac_report_is_checked_row_by_row(self):
        for supported in (False, True):
            verdict = app_routes.mac_verdict(int(not supported), json.dumps(self.report(supported)), 'v1')
            self.assertEqual(verdict['process_name'], supported)
            self.assertTrue(verdict['launcher'])
        broken = [(code, self.report(True)) for code in (
            'mac_report_incomplete', 'wrong_core_version', 'mac_native_checks_missing',
            'mac_launcher_failed', 'mac_verdict_inconsistent', 'mac_exit_mismatch')]
        del broken[0][1]['run_mac']
        broken[1][1]['version'] = 'v2'
        broken[2][1]['native']['checks'].pop()
        broken[3][1]['run_mac']['checks'][1]['direct_requests'] = 1
        broken[4][1]['ok'] = False
        broken[5][1]['native']['checks'][0]['exit_requests'] = 0
        for code, report in broken:
            failure(self, code, app_routes.mac_verdict, 0, json.dumps(report), 'v1')
        failure(self, 'mac_report_incomplete', app_routes.mac_verdict, 2, '{"ok": false, "code": "x"}', 'v1')

    def test_mac_run_checks_the_release_and_keeps_a_refusal_visible(self):
        done = SimpleNamespace(returncode=1, stdout=json.dumps(self.report(False)), stderr='')
        with patch.object(app_routes.subprocess, 'run', return_value=done), redirect_stderr(io.StringIO()) as log, \
                patch.object(app_routes.platform, 'mac_ver', return_value=('26.1', ('', '', ''), 'arm64')):
            report = app_routes.macos(Path('data'), 'v1', '26')
            failure(self, 'wrong_macos_release', app_routes.macos, Path('data'), 'v1', '27')
        self.assertEqual((report['release'], report['process_name'], report['launcher']), ('26.1', False, True))
        self.assertIn('::warning::', log.getvalue())

    def test_native_windows_tests_exist_and_a_skip_is_a_failure(self):
        env = {k: v for k, v in os.environ.items() if k != app_routes.CORE_DATA}
        with patch.dict(os.environ, env, clear=True), redirect_stderr(io.StringIO()) as log:
            if sys.platform != 'win32':
                failure(self, 'native_tests_skipped', app_routes.windows, Path('unused'), 'v1')
            self.assertNotIn(app_routes.CORE_DATA, os.environ)
            failure(self, 'native_tests_failed', tun.run_tests, ['tests.vpn.test_winapp210.Missing'])
        module = ModuleType('pwb_native_sample')
        module.Sample = type('Sample', (unittest.TestCase,), dict(test_run=lambda case: case.assertTrue(module.good)))
        with patch.dict(sys.modules, pwb_native_sample=module), redirect_stderr(log):
            module.good = True
            self.assertEqual(tun.run_tests(['pwb_native_sample.Sample']), 1)
            module.good = False
            failure(self, 'native_tests_failed', tun.run_tests, ['pwb_native_sample.Sample'])


class StandardAccount(unittest.TestCase):
    def setUp(self):
        self.account = login.Account()
        self.account.sid = 'S-1-5-21-1-2-3-1001'
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.kernel, self.advapi, self.user = Mock(), Mock(), Mock()
        self.kernel.WaitForSingleObject.return_value = 0
        self.enterContext(patch.object(login, '_library', lambda name: dict(
            advapi32=self.advapi, kernel32=self.kernel, user32=self.user)[name]))
        self.advapi.CreateProcessWithLogonW.side_effect = self.create

    def create(self, *args):
        self.args = args
        args[10]._obj.process, args[10]._obj.thread = 11, 12
        return 1

    def start(self, seconds=5):
        handles = iter((101, 102))
        return login.run_as(self.account, ['python.exe', 'C:\\a b\\x.py', '--as-user', 'r'], self.home,
                            self.home / 'log', seconds, inheritable=lambda stream: next(handles))

    def test_native_structures_and_arguments(self):
        if ctypes.sizeof(ctypes.c_void_p) == 8:
            self.assertEqual((ctypes.sizeof(login._Startup), ctypes.sizeof(login._Process)), (104, 24))
        self.kernel.GetExitCodeProcess.side_effect = lambda handle, code: setattr(code._obj, 'value', 3) or 1
        self.assertEqual(self.start(), 3)
        name, domain, password, flags, program, line, creation, environment, cwd, startup, _ = self.args
        self.assertEqual((name, domain, password), (self.account.name, '.', self.account.password))
        self.assertEqual((flags, program, line.value, environment),
                         (1, None, 'python.exe "C:\\a b\\x.py" --as-user r', None))
        self.assertEqual((startup._obj.size, startup._obj.flags, startup._obj.stdin, startup._obj.stdout,
                          startup._obj.stderr), (ctypes.sizeof(login._Startup), 0x100, 102, 101, 101))
        self.assertEqual([call.args[0] for call in self.kernel.CloseHandle.call_args_list], [12, 11])

    def test_window_access_is_added_for_one_account_and_taken_back(self):
        lists = {21: 'D:(A;;0xf037f;;;S-1-5-5-0-9)', 22: 'D:(A;;0xf01ff;;;S-1-5-5-0-9)'}
        original, current = dict(lists), {}
        self.user.GetProcessWindowStation.return_value, self.user.GetThreadDesktop.return_value = 21, 22

        def get(handle, kind, raw, size, needed):
            self.assertEqual(kind._obj.value, 4)
            current['read'] = lists[handle.value]
            return 1

        def put(handle, kind, descriptor):
            lists[handle.value] = current['write']
            return 1

        self.user.GetUserObjectSecurity.side_effect = get
        self.user.SetUserObjectSecurity.side_effect = put
        self.advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.side_effect = \
            lambda raw, revision, kind, text, size: setattr(text._obj, 'value', current['read']) or 1
        self.advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.side_effect = \
            lambda text, revision, out, size: current.update(write=text) or 1
        with self.assertRaises(ZeroDivisionError), login.window_access(self.account.sid):
            self.assertEqual(lists, {21: original[21] + f'(A;;0xf037f;;;{self.account.sid})',
                                     22: original[22] + f'(A;;0xf01ff;;;{self.account.sid})'})
            1 / 0
        self.assertEqual(lists, original)

    def test_timeout_and_refused_logon_do_not_expose_the_password(self):
        self.kernel.WaitForSingleObject.return_value = 258
        errors = [failure(self, 'standard_user_timeout', self.start, 1)]
        self.kernel.TerminateProcess.assert_called_once_with(11, 1)
        self.advapi.CreateProcessWithLogonW.side_effect = lambda *args: 0
        with patch.object(login.c, 'get_last_error', return_value=1326, create=True):
            errors.append(failure(self, 'logon_failed', self.start))
        self.assertNotIn(self.account.password, repr(self.account) + ''.join(repr(e) + e.detail for e in errors))

    def test_account_name_limits_and_cleanup_order(self):
        changes = []
        machine = SimpleNamespace(change=lambda label, do, undo, **kw: changes.append((label, do, undo, kw)))
        with patch.object(login, 'windows_tool', str), \
                patch.object(login, 'account_sid', return_value=self.account.sid):
            account = login.create_account(machine)
        # Undone in reverse: first the profile, then the account that owns it.
        self.assertEqual([row[0] for row in changes], ['account', 'profile'])
        self.assertEqual(changes[0][2], [['net.exe', 'user', account.name, '/delete']])
        self.assertEqual(changes[1][2][0][-1], self.account.sid)
        self.assertRegex(account.name, '^[a-z][a-z0-9]{7}$')
        self.assertEqual(len(account.password), 14)
        for kind in ('[A-Z]', '[a-z]', '[0-9]', '[^A-Za-z0-9]'):
            self.assertRegex(account.password, kind)
        # Every process on the machine can read an argument list, and the system can log it.
        self.assertEqual(changes[0][1][-2:], ['--add-account', account.name])
        self.assertEqual(changes[0][3]['stdin'], account.password)
        self.assertEqual(changes[1][3]['undo_stdin'], account.password)
        self.assertNotIn(account.password, str([row[1:3] for row in changes]))

    def test_busy_ssh_profile_requires_confirmed_deletion_of_the_same_account(self):
        account, userenv, registry = self.account, Mock(), MagicMock()
        userenv.DeleteProfileW.side_effect = [False, True]
        hive = registry.OpenKey.return_value.__enter__.return_value
        hive.__int__.return_value = 2**36
        libraries = dict(userenv=userenv, advapi32=self.advapi, kernel32=self.kernel)
        with patch.object(login, '_library', libraries.__getitem__), patch.dict(sys.modules, winreg=registry), \
                patch.object(login, 'account_sid', return_value=account.sid), \
                patch.object(login.c, 'get_last_error', return_value=32, create=True), redirect_stderr(io.StringIO()):
            failure(self, 'wrong_account', login.delete_profile, account.name, account.sid + '0', account.password)
            userenv.DeleteProfileW.assert_not_called()
            self.assertEqual(login.delete_profile(account.name, account.sid, account.password), 1)
            self.assertEqual(login.delete_profile(account.name, account.sid, account.password), 0)
        registry.OpenKey.assert_called_once_with(registry.HKEY_USERS, account.sid, 0, registry.KEY_ALL_ACCESS)
        userenv.UnloadUserProfile.assert_called_once()
        self.assertEqual(userenv.UnloadUserProfile.call_args.args[1], int(hive))
        hive.Detach.assert_called_once()
        self.kernel.CloseHandle.assert_called_once()

    def test_new_account_joins_the_users_group_and_nothing_else(self):
        network, seen = Mock(), []
        self.advapi.LookupAccountSidW.side_effect = lambda _, sid, out, *rest: setattr(out, 'value', 'Benutzer') or 1
        self.advapi.LookupAccountNameW.side_effect = lambda _, name, sid, *rest: setattr(sid, 'raw', name.encode()) or 1
        network.NetUserAdd.side_effect = lambda server, level, user, error: seen.append(
            [getattr(user._obj, field) for field, _ in login._User._fields_]) or 0
        network.NetLocalGroupAddMembers.side_effect = lambda server, group, level, member, count: seen.append(
            (group.value, level, ctypes.string_at(member._obj.value, 8).decode(), count)) or 0
        libraries = dict(advapi32=self.advapi, kernel32=self.kernel, netapi32=network)
        if ctypes.sizeof(ctypes.c_void_p) == 8:
            self.assertEqual(ctypes.sizeof(login._User), 56)
        with patch.object(login, '_library', libraries.get):
            login.add_account(self.account.name, self.account.password)
            self.assertEqual(seen, [[self.account.name, self.account.password, 0, 1, None, None, 0x10201, None],
                                    ('Benutzer', 0, self.account.name, 1)])
            self.assertEqual(self.advapi.ConvertStringSidToSidW.call_args.args[0], 'S-1-5-32-545')
            network.NetUserAdd.side_effect = lambda *_: 2245
            error = failure(self, 'account_refused', login.add_account, 'name', self.account.password)
        self.assertIn('2245', error.detail)
        self.assertNotIn(self.account.password, error.detail)

    def test_child_needs_the_right_ordinary_account(self):
        request, result = self.home / 'request.json', self.home / 'result.json'
        request.write_text(json.dumps(dict(environment={}, sid=self.account.sid, seconds=60, result=str(result))))
        action = Mock(return_value=dict(ok=True, done=1))
        with patch.object(login, 'disposable'), patch.object(ssh_port_windows, '_own_children') as job, \
                patch.object(login.threading, 'Timer') as limit, patch.object(ssh_port_windows, '_user') as user:
            user.side_effect = 'S-1-5-21-9', VpnError('ordinary_user_required'), self.account.sid
            for report in (dict(ok=False, code='wrong_account'), dict(ok=False, code='ordinary_user_required'),
                           dict(ok=True, done=1)):
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(login.child_main(request, action), int(not report['ok']))
                self.assertEqual(json.loads(result.read_text()), report)
        self.assertEqual((job.call_count, action.call_count), (3, 1))
        # A timer left behind would end this test process a minute later, without a word.
        limit.assert_called_with(60, os._exit, (3,))
        self.assertEqual((limit.return_value.start.call_count, limit.return_value.cancel.call_count), (3, 3))


class LoginItem(unittest.TestCase):
    """The real product code against an in-memory Run key. reg.exe is replaced only as a reader."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir='/tmp' if os.name == 'posix' else None)
        self.home = Path(self.enterContext(folder)).resolve()
        self.key = RunKey()
        self.enterContext(patch.dict(sys.modules, winreg=self.key))
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.enterContext(patch.object(desktop, 'sys', SimpleNamespace(
            platform='win32', frozen=False, argv=[], stderr=io.StringIO(), executable=str(self.home / 'python.exe'))))
        self.enterContext(patch.object(login, 'stored', self.stored))
        self.started = []

    def stored(self):
        return self.key.value and ('REG_SZ' if self.key.value[1] == self.key.REG_SZ else 'other', self.key.value[0])

    def test_write_start_protect_and_delete(self):
        def start(line, layout, gateway):
            self.started.append((line == self.key.value[0], gateway,
                                 desktop.read_preferences(layout)['autostart']['gateway']))

        with patch.object(login, 'start_stored', start):
            report = login.run_key(self.home, launch=True)
        self.assertEqual(report, dict(write=True, read=True, delete=True, foreign_value='kept', starts=2))
        self.assertEqual(self.started, [(True, False, False), (True, True, True)])
        self.assertIsNone(self.key.value)

    def test_existing_item_and_product_mistakes_are_found(self):
        self.key.value = ('C:\\mine.exe', self.key.REG_SZ)
        failure(self, 'login_item_exists', login.run_key, self.home, launch=False)
        self.assertEqual((self.key.value[0], self.key.writes), ('C:\\mine.exe', []))
        real, disable = desktop.set_autostart, desktop.disable_autostart

        def careless(layout, enabled):
            self.key.value = None
            return real(layout, enabled)

        def refused_too_late(layout, enabled):
            self.key.value = None
            raise desktop.DesktopError('busy')

        for mistake in (careless, refused_too_late):
            self.key.value = None
            with patch.object(desktop, 'set_autostart', mistake):
                failure(self, 'foreign_value_changed', login.run_key, self.home, launch=False)
        self.key.value = None

        def forgetful(layout):
            if self.key.value[0].startswith('C:\\pwb-other'):
                return disable(layout)

        with patch.object(desktop, 'disable_autostart', forgetful):
            failure(self, 'run_key_not_removed', login.run_key, self.home, launch=False)


class RegistryReader(unittest.TestCase):
    def test_reg_output(self):
        line = 'C:\\Python\\pythonw.exe C:\\src\\desktop.py --background --data "C:\\Users\\x\\Data Folder"'
        output = f'\r\n{login.RUN_KEY}\r\n    ProxyWorkbench    REG_SZ    {line}\r\n\r\n'.encode()
        with patch.object(login, 'windows_tool', str), patch.object(login.subprocess, 'run') as run:
            run.return_value = SimpleNamespace(returncode=0, stdout=output)
            self.assertEqual(login.stored(), ('REG_SZ', line))
            self.assertEqual(run.call_args.args[0], ['reg.exe', 'query', login.RUN_KEY, '/v', 'ProxyWorkbench'])
            run.return_value = SimpleNamespace(returncode=1, stdout=b'')
            self.assertIsNone(login.stored())


# The same events, SOCKS replies and lifetime as ssh-port, without OpenSSH. A
# session ends after four clients; the second one ends only when it is killed.
FAKE = r'''
import json, pathlib, socket, struct, sys, threading, time
home, service, mistake, *args = sys.argv[1:]
home = pathlib.Path(home)
if '--confirm' not in args:
    print(json.dumps(dict(state='preview', confirm='REVIEW', system_routes=False)))
    raise SystemExit
assert args[args.index('--confirm') + 1] == 'REVIEW' and '--password-stdin' in args and '--confirm-owner' in args
password = sys.stdin.read().strip().encode()
checked = '--check-https' in args
listener = socket.create_server(('127.0.0.1', 0))
port = listener.getsockname()[1]
print(json.dumps(dict(state='listening', host='127.0.0.1', port=port)), flush=True)
if checked:
    print(json.dumps(dict(state='https', check=dict(result='passed', status=200))), flush=True)
def copy(a, b):
    try:
        while data := a.recv(4096):
            b.sendall(data)
        b.shutdown(socket.SHUT_WR)
    except OSError:
        pass
def client(sock):
    with sock:
        sock.recv(3)
        sock.sendall(b'\x05\x02')
        head = sock.recv(512)
        if head[3 + head[1]:] != password and mistake != 'password':
            return sock.sendall(b'\x01\x01')
        sock.sendall(b'\x01\x00')
        ask = sock.recv(512)
        name, wanted = ask[5:-2], struct.unpack('!H', ask[-2:])[0]
        if (name != b'service.pwb-check.test' and mistake != 'name') or (wanted != 8443 and mistake != 'port'):
            return sock.sendall(b'\x05\x02\x00\x01' + bytes(6))
        sock.sendall(b'\x05\x00\x00\x01' + bytes(6))
        (home / 'active').write_text(str(port))
        with socket.create_connection(('127.0.0.1', int(service))) as other:
            worker = threading.Thread(target=copy, args=(sock, other), daemon=True)
            worker.start()
            copy(other, sock)
        if checked:
            (home / 'active').unlink()
count = 0
while count < 4 or not checked:
    client(listener.accept()[0])
    count += 1
if mistake != 'open':
    listener.close()
print(json.dumps(dict(state='closed')), flush=True)
'''


class SSHSession(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.authority = tun.Authority(self.home, (tun.SERVICE_NAME,))
        self.service = self.enterContext(tun.Service(self.authority.server))
        (self.home / 'cli.py').write_text(FAKE)

    def processes(self):
        try:
            port = int((self.home / 'active').read_text())
            socket.create_connection((tun.LOCAL, port), timeout=1).close()
            return {b'1'}
        except (OSError, ValueError):
            return set()

    def exercise(self, mistake='none', **options):
        (self.home / 'active').unlink(missing_ok=True)
        command = [sys.executable, '-S', str(self.home / 'cli.py'), str(self.home), str(self.service.port), mistake]
        return shell.exercise(command, ['--unused'], self.authority.root,
                              dict(path='abc', body=self.service.answer('/abc')), processes=self.processes, **options)

    def test_complete_session_then_killed_command_line(self):
        report = self.exercise()
        self.assertEqual((report['https'], report['children_after_kill'], report['closed_on_time']), (200, 0, True))
        self.assertEqual(self.service.seen, [('direct', '/abc')])

    def test_one_client_for_the_whole_session_may_stay_until_its_end(self):
        # On Linux and macOS the client stays while the port is open. The fake one ends at once, so count the questions.
        asked = []
        real = self.processes
        self.processes = lambda: asked.append(1) or real()
        self.assertEqual(self.exercise(one_client=True)['closed_on_time'], True)
        with_one, asked[:] = len(asked), []
        self.exercise()
        self.assertGreater(len(asked), with_one)

    def test_another_server_must_not_open_a_port(self):
        for reply, code in ((dict(state='listening', host='127.0.0.1', port=1), 'other_server_accepted'),
                            (dict(code='cleanup_unconfirmed'), 'other_server_wrong_answer'),
                            (dict(code='ssh_unavailable'), None)):
            script = ("import json, sys\n"
                      "print(json.dumps(dict(state='preview', confirm='R', system_routes=False)) if '--confirm' not in sys.argv"
                      f" else {json.dumps(json.dumps(reply))})")
            arguments = ['--server-key', '/pinned']
            with self.subTest(code=code):
                call = (unix_ssh.refuse_other_server, [sys.executable, '-S', '-c', script], arguments, '/other')
                if code:
                    failure(self, code, *call)
                else:
                    call[0](*call[1:])
                self.assertEqual(arguments, ['--server-key', '/pinned'])

    def test_the_unix_server_is_the_same_one_without_a_service_manager(self):
        for platform, pam in (('linux', 'yes'), ('darwin', 'no')):
            text = unix_ssh.server_config(self.home, 'runner', platform)
            self.assertTrue(text.startswith(shell.sshd_config(self.home, 'runner')))
            self.assertIn(f'\nPidFile {self.home}/sshd.pid\nUsePAM {pam}\n', text)
        self.assertEqual(tun.alias_commands(tun.NODE_IP, 'linux')[1], ['/sbin/ip', 'address', 'del', tun.NODE_IP + '/32', 'dev', 'lo'])

    def test_unix_server_stop_command_handles_spaces_and_dead_pid(self):
        spaced = self.home / 'dir with spaces'
        spaced.mkdir()
        machine = Mock()
        with patch.object(unix_ssh, 'wait'), patch.object(unix_ssh.sys, 'platform', 'darwin'):
            home = unix_ssh.start_server(machine, spaced, 'runner', 'ssh-ed25519 AAA', 'priv')
        (home / 'sshd.pid').write_text('999999\n', encoding='ascii')
        undo = machine.change.call_args.args[2][0]
        self.assertEqual(undo[:2], ['/bin/sh', '-c'])
        self.assertEqual(undo[3:], ['_', str(home)])
        self.assertIn('"$1/sshd.pid"', undo[2])
        if os.name == 'posix':
            done = subprocess.run(undo, capture_output=True, text=True, timeout=10)
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_unix_run_restores_previous_ssl_cert_file_on_error(self):
        with patch.dict(os.environ, {'SSL_CERT_FILE': '/previous/ca.pem'}), \
                patch.object(unix_ssh, 'disposable'), \
                patch.object(unix_ssh.os, 'getuid', return_value=1000, create=True), \
                patch.object(unix_ssh.os, 'access', return_value=True), \
                patch.object(unix_ssh.os, 'chdir'), \
                patch.object(unix_ssh, 'Machine') as machine, \
                patch.object(unix_ssh, 'add_alias'), \
                patch.object(unix_ssh, 'Authority') as authority, \
                patch.object(unix_ssh, 'key_pair', return_value=('priv', 'pub')), \
                patch.object(unix_ssh, 'start_server', side_effect=RuntimeError('boom')):
            machine.return_value.__enter__.return_value = Mock()
            authority.return_value.root = Path('/new/ca.pem')
            with self.assertRaisesRegex(RuntimeError, 'boom'):
                unix_ssh.run()
            self.assertEqual(os.environ.get('SSL_CERT_FILE'), '/previous/ca.pem')

    def test_safari_pictures_requires_out_or_webp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('safari_pictures', tun.ROOT / 'packaging/safari_pictures.py')
        safari = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(safari)
        with patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit) as caught:
            safari.main([])
        self.assertEqual(caught.exception.code, 2)

    def test_each_accepted_mistake_has_its_own_code(self):
        for mistake, code in (('password', 'wrong_password_accepted'), ('name', 'other_name_accepted'),
                              ('port', 'other_port_accepted')):
            failure(self, code, self.exercise, mistake)

    def test_key_readable_by_others_must_be_refused(self):
        request, entries = dict(identity='key', known_hosts='host', sid='S-1', user='u', root='r', answers={}), []

        def grant(path, *rows, reset=True):
            entries.append((path.name, rows, reset))
            # icacls keeps the entry of the other reader, so only a new file is private again.
            self.assertEqual(path.stat().st_nlink, 1)
            if rows == ('*S-1-1-0:R',):
                os.link(path, path.with_name('shared'))

        replies = [(0, dict(state='preview')), (2, dict(code='private_identity_required'))]
        with patch.dict(os.environ, USERPROFILE=str(self.home)), patch.object(shell, 'grant', grant), \
                patch.object(shell, 'remove') as remove, \
                patch.object(shell.Session, 'once', side_effect=replies), \
                patch.object(shell, 'exercise', return_value=dict(https=200)) as exercise:
            failure(self, 'shared_key_accepted', shell.as_user, request)
            exercise.assert_not_called()
            shutil.rmtree(self.home / 'pwb-keys')
            entries.clear()
            self.assertTrue(shell.as_user(request)['ok'])
        self.assertEqual(entries, [
            ('identity', ('*S-1:F',), True), ('known_hosts', ('*S-1:F',), True),
            ('identity', ('*S-1-1-0:R',), False), ('identity', ('*S-1:F',), True)])
        self.assertEqual({call.args[1:] for call in remove.call_args_list}, {(shell._SYSTEM, shell._ADMINS)})

    def test_ssh_account_removes_owner_only_files_before_profile_deletion(self):
        request = dict(identity='test', known_hosts='host', sid='S-1', user='u', root='r', answers={})
        with patch.dict(os.environ, USERPROFILE=str(self.home)), patch.object(shell, 'grant'), \
                patch.object(shell, 'remove'), patch.object(shell.Session, 'once',
                return_value=(2, {'code': 'private_identity_required'})), \
                patch.object(shell, 'exercise', side_effect=tun.CheckFailed('session_failed')):
            failure(self, 'session_failed', shell.as_user, request)
        self.assertEqual(list((self.home / 'pwb-keys').iterdir()), [])

    def test_server_configuration_and_pinned_key_formats(self):
        (private, public), text = shell.key_pair(), shell.sshd_config(self.home, 'pwbuser')
        self.assertEqual(re.findall('^PermitOpen (.*)$', text, re.M), [f'{tun.TARGET_IP}:{shell.SERVICE_PORT}'])
        self.assertEqual(re.findall('^AllowUsers (.*)$', text, re.M), ['pwbuser'])
        self.assertIn('PasswordAuthentication no', text)
        # The product's own parsers have to accept what the check prepares.
        key = ssh_port_windows._Session.host_key(SimpleNamespace(server=tun.NODE_IP, ssh_port=shell.SSH_PORT),
                                                 f'[{tun.NODE_IP}]:{shell.SSH_PORT} {public}\n'.encode())
        self.assertTrue(base64.b64decode(key.split()[1]).startswith(ssh_port._PREFIX))
        self.assertTrue(private.startswith('-----BEGIN OPENSSH PRIVATE KEY-----\n'))
        sshd, keygen = Path('/usr/sbin/sshd'), shutil.which('ssh-keygen')
        if os.name == 'posix' and keygen:
            identity, host = self.home / 'identity', self.home / 'host_key'
            for path in (identity, host):
                path.write_text(private)
                path.chmod(stat.S_IRUSR | stat.S_IWUSR)
            derived = subprocess.run([keygen, '-y', '-f', identity], capture_output=True, text=True, timeout=10)
            self.assertEqual(derived.stdout.split()[:2], public.split())
            if sshd.exists() and sys.platform == 'darwin':
                (self.home / 'sshd_config').write_text(text)
                done = subprocess.run([sshd, '-t', '-f', self.home / 'sshd_config'], capture_output=True, text=True,
                                      timeout=10)
                self.assertEqual((done.returncode, done.stderr), (0, ''))


class CompleteRuns(unittest.TestCase):
    """Both Windows checks from the first to the last line, with recorded system changes."""

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.changes = []
        self.system = self.home / 'drive' / 'Windows' / 'System32'
        (self.system / 'OpenSSH').mkdir(parents=True)
        for name in ('ssh.exe', 'sshd.exe'):
            (self.system / 'OpenSSH' / name).touch()
        for name in ('proxy_workbench', 'tests', 'packaging'):
            (self.home / 'source' / name).mkdir(parents=True)
        done = SimpleNamespace(run=lambda command, **_: SimpleNamespace(returncode=int('query' in command)))
        shared = dict(windows_tool=lambda name: str(self.system / name), Machine=self.machine, disposable=Mock(),
                      grant=Mock(), run_child=self.run_child,
                      sys=SimpleNamespace(executable='python.exe', version_info=(3, 13), stderr=io.StringIO()))
        self.enterContext(patch.multiple(login, ROOT=self.home / 'source', account_sid=lambda name: 'S-1-5-21-1-2-3-1',
                                         **shared))
        self.enterContext(patch.multiple(shell, subprocess=done, _banner=Mock(), TARGET_IP=tun.LOCAL, SERVICE_PORT=0,
                                         add_trust=Mock(), add_alias=Mock(), **shared))
        self.enterContext(patch.dict(os.environ, ProgramData=str(self.home / 'data')))

    @contextmanager
    def machine(self, **_):
        def change(label, do, undo, **options):
            self.changes.append((label, do, undo, options))
            if label == 'folder':
                os.mkdir(do[-1])

        yield SimpleNamespace(change=change, ask=lambda op, label: self.changes.append((op, label, [], {})))

    def order(self):
        """The labels in the order of the restore. No secret may be in any argument list."""
        for secret in [row[3]['stdin'] for row in self.changes if 'stdin' in row[3]] + self.secrets:
            self.assertNotIn(secret, str([row[1:3] for row in self.changes]))
        return [row[0] for row in reversed(self.changes)]

    def run_child(self, account, folder, script, fields, seconds):
        self.account, self.secrets = account, []
        self.assertTrue((folder / 'src' / 'packaging').is_dir() and (folder / 'out').is_dir())
        if script == 'windows_login.py':
            return dict(ok=True, run_key=dict(starts=2), usb_tests=1)
        self.secrets.append(fields['identity'].splitlines()[2])
        for path in ('/', '/' + fields['answers']['path']):
            with socket.create_connection((tun.LOCAL, self.port()), timeout=5) as sock:
                _, body = tun.fetch(sock, tun.SERVICE_NAME, fields['root'], path)
        self.assertEqual(body, fields['answers']['body'])
        (folder / 'sshd' / 'sshd.log').write_text(f'Accepted publickey for {account.name} from x\n' * self.logins)
        return dict(ok=True, https=200)

    def test_login_check_ends_the_account_before_its_files(self):
        keys = Mock(return_value=dict(starts=0))
        with patch.multiple(login, stored=lambda: None, run_key=keys):
            report = login.run()
        self.assertEqual((report['current_user'], report['standard_user'], report['usb_tests']),
                         (dict(starts=0), dict(starts=2), 1))
        self.assertEqual(self.order(), ['processes', 'folder', 'profile', 'account', 'forget', 'login_item'])
        self.assertEqual(self.changes[-1][2][0][1:], ['/f', '/fi', f'USERNAME eq {self.account.name}'])

    def test_ssh_check_counts_logins_and_requests(self):
        services, self.logins = [], 3
        self.port = lambda: services[-1].port
        with patch.object(shell, 'Service', lambda *args: services.append(tun.Service(*args)) or services[-1]):
            report = shell.run()
            self.assertEqual((report['key_logins'], report['https'], report['server']), (3, 200, 'present'))
            self.assertEqual(self.order(), ['service_run', 'service', 'server_key', 'server_data', 'processes',
                                            'folder', 'profile', 'account'])
            undo = {row[0]: row[2][0] for row in self.changes}
            stop = undo['service_run']
            self.assertEqual((stop[1], undo['service'][1:]), ('stop', ['delete', stop[2]]))
            self.assertEqual(undo['server_data'][-1], 'new')
            (self.home / 'data' / 'ssh' / 'logs').mkdir(parents=True)
            self.logins = 1
            failure(self, 'server_login_not_recorded', shell.run)
            self.assertIn(['old', 'logs'], [row[2][0][-2:] for row in self.changes])

    def test_only_new_server_files_are_removed(self):
        data = self.home / 'data' / 'ssh'
        for kept, left in ((['new'], None), (['old', 'sshd_config'], ['sshd_config'])):
            (data / 'logs').mkdir(parents=True)
            (data / 'sshd_config').touch()
            (data / 'ssh_host_ed25519_key').touch()
            subprocess.run([sys.executable, '-S', '-c', shell._REMOVE_NEW, data, *kept], check=True, timeout=20)
            self.assertEqual(sorted(path.name for path in data.iterdir()) if data.exists() else None, left)

    def test_login_item_undo_accepts_a_missing_value(self):
        key = RunKey()
        with patch.dict(sys.modules, winreg=key), \
                patch.object(sys, 'argv', ['-c', login.RUN_KEY.partition('\\')[2], 'ProxyWorkbench']):
            key.value = 'value', key.REG_SZ
            exec(login._UNSET, {})
            self.assertIsNone(key.value)
            with patch.object(key, 'DeleteValue', side_effect=FileNotFoundError):
                exec(login._UNSET, {})


@unittest.skipUnless(CORE, 'set PROXY_WORKBENCH_TEST_CORE_DATA to a data folder with the pinned core')
class LiveNodes(unittest.TestCase):
    """The same test server and the same render(), on a loopback port instead of a system tunnel."""

    def test_seven_nodes_reach_the_exit_through_the_guard(self):
        core = vpn_distribution.resolve_pinned(Path(CORE))[:2]
        authority = tun.Authority(self.enterContext(tempfile.TemporaryDirectory()), (tun.NODE_NAME, tun.SERVICE_NAME))
        ports = tun.free_ports(tun.LOCAL)
        nodes = {label: vpn_nodes.parse(link.encode())[0] for label, link in tun.node_links(ports).items()}
        with tun.Machine(command=GuardProcess.command(self)) as machine, \
                tun.Exit(authority.server, tun.SERVICE_NAME + ':443', tun.KINDS) as exit_:
            machine.start('server', core, tun.server_document(
                nodes, authority, exit_, host=tun.LOCAL, match='DOMAIN,' + tun.SERVICE_NAME))
            tun.wait(lambda: tun._listening(tun.LOCAL, ports), 'server', 10, .02)
            for label, node in nodes.items():
                with self.subTest(node=label):
                    with socket.socket() as probe:
                        probe.bind((tun.LOCAL, 0))
                        port = probe.getsockname()[1]
                    profile = vpn_nodes.render(dataclasses.replace(node, server=tun.LOCAL),
                                               tun.SERVICE_NAME, port, 'local').to_bytes()
                    machine.start('client', core, tun.with_test_ca(profile, authority.root_pem))
                    inbound = SimpleNamespace(port=port, logins=dict(workbench='local'))

                    def answered():
                        # The core listens slightly before it accepts connections and closes the early ones.
                        with suppress(OSError), tunnel(inbound, 'workbench', target=tun.SERVICE_NAME + ':443') as sock:
                            return tun.fetch(sock, tun.SERVICE_NAME, authority.root, '/' + label)

                    self.assertEqual(tun.wait(answered, 'node_silent', 10, .05),
                                     ('HTTP/1.1 200 OK', exit_.answer('/' + label)))
                    self.assertEqual(exit_.seen[-1], (label, '/' + label))
                    with self.assertRaises(OSError), \
                            tunnel(inbound, 'workbench', target=tun.SERVICE_NAME + ':8443') as sock:
                        tun.fetch(sock, tun.SERVICE_NAME, authority.root, '/closed')
                    self.assertTrue(machine.ask('stop', name='client')['running'])
            self.assertEqual((len(exit_.seen), exit_.refused), (len(tun.KINDS), []))


if __name__ == '__main__':
    unittest.main()
