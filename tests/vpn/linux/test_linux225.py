"""Generated Linux helper and ordinary CLI with synthetic local observations only."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn.linux import recovery, status
from tests.vpn.linux import test_vpn_linux_status as fixture
from tests.project import test_vpsroute211 as portal
from tests.vpn import test_linux_controls193 as controls


TOKEN = 'a' * 32
OLD = 'b' * 32
PRIVATE = fixture.PRIVATE + ' SSID-west 11:22:33:44:55:66'
PREFIX = 'PWB1 ' + TOKEN + ' '


def row(token, tick, message):
    return dict(_SYSTEMD_UNIT=status._CORE, _SYSTEMD_INVOCATION_ID=token, MESSAGE='PWB1 ' + message,
                __MONOTONIC_TIMESTAMP=str(tick * 1000), _UID='500', OTHER=PRIVATE)


def journal(*rows):
    return fixture.reply('\n'.join(json.dumps(row) for row in reversed(rows)), stderr='')


class Timeline(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(status, 'sys', SimpleNamespace(platform='linux')))
        fixture.LinuxStatus.setUp(self)
        self.log = journal()
        self.changed = False
        self.result = 'success'
        self.token = TOKEN
        self.seen = 0
        self.run.side_effect = self.respond

    def respond(self, command, **kwargs):
        if command[0] == 'journalctl':
            self.assertIn('--boot', command)
            self.assertIn('--lines=64', command)
            self.assertIn('_SYSTEMD_UNIT=' + status._CORE, command)
            self.assertNotIn(PRIVATE, str(command))
            if isinstance(self.log, Exception):
                raise self.log
            return self.log
        if command[-1] != status._CORE:
            return self.replies[command[-1]]
        self.seen += 1
        token = OLD if self.changed and self.seen == 3 else self.token
        unit = fixture.service(*self.state)
        unit.stdout += (f'Result={self.result}\nInvocationID={token}\nNRestarts={self.count}\nStatusText={self.payload}\n').encode()
        return unit

    def cli(self, payload='', *, state='running', count=0, verify=None):
        self.seen = 0
        self.payload = payload
        self.count = count
        self.state = dict(running=(), failed=('failed','failed','0'), stopped=('inactive','dead','0'))[state]
        output, error = StringIO(), StringIO()
        extra = ['--verify-firewall'] if verify else []
        with (redirect_stdout(output), redirect_stderr(error),
              patch('proxy_workbench.vpn.linux.firewall.snapshot', return_value=(verify, 55))):
            code = __main__.main(['vpn-policy', 'linux-status', *extra])
        self.assertEqual(error.getvalue(), '')
        self.assertEqual(code, 0 if state == 'running' and verify != 'mismatch' else 1)
        raw = output.getvalue()
        for value in PRIVATE.split() + [TOKEN, OLD, 'PWB1', '23456', 'journalctl', 'pwbtun0']:
            self.assertNotIn(value, raw)
        report = json.loads(raw)
        self.assertIs(report['ready'], code == 0)
        self.assertIs(report['firewall_verified'], verify == 'matched')
        self.assertEqual(report['recovery']['leak_evidence'], 'unknown')
        return report['recovery']

    def test_generated_supervisor_to_default_cli(self):
        if os.name != 'posix':
            self.skipTest('POSIX service')
        case = portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.fixture()
        service = (case.target / status._CORE).read_text()
        self.assertIn('NotifyAccess=main', service)
        self.assertIn('ExecStartPost=-/usr/bin/echo PWB1 ready', service)
        self.assertIn('PWB1 stopped ${SERVICE_RESULT} ${EXIT_CODE} ${EXIT_STATUS}', service)
        case.env['os'].environ['NOTIFY_SOCKET'] = '@synthetic'
        sock = Mock()
        fake = Mock()
        fake.socket.return_value.__enter__ = Mock(return_value=sock)
        fake.socket.return_value.__exit__ = Mock(return_value=False)
        case.env['socket'] = fake
        case.changes = {2: dict(Ip4Connectivity=2), 3: dict(Connectivity='timeout'),
                        **{tick: dict(id='9') for tick in range(6, 14)}}

        def advance(seconds):
            case.advance(seconds)
            if case.tick == 9:
                case.children[-1].code = -9

        case.env['time'].sleep = advance
        with redirect_stderr(StringIO()) as emitted:
            case.simulate()
        payload = emitted.getvalue().splitlines()[-1]
        sock.sendto.assert_called_with(('STATUS=' + payload).encode(), '\0synthetic')
        result = self.cli(payload)
        self.assertEqual(result['outcome'], 'recovered')
        self.assertEqual([(gap['cause'], gap['start_ms'], gap['duration_ms']) for gap in result['timeline']],
                         [('portal', 2000, 3000), ('network_change', 6000, 1000), ('core_crash', 9000, 1000)])
        self.assertTrue(all(gap['guard_check'] == 'matched_at_recovery' for gap in result['timeline']))
        self.assertEqual(result, self.cli(payload, verify='mismatch'))
        self.assertFalse(any(call.args[0][0] == 'journalctl' for call in self.run.call_args_list))

    def test_network_timeout_and_real_guard_failure_from_generated_helper(self):
        if os.name != 'posix':
            self.skipTest('POSIX service')
        case = portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.fixture()
        case.changes = {2: dict(Connectivity='timeout')}
        case.block = 'table'
        with redirect_stderr(StringIO()) as emitted:
            case.simulate(ValueError)
        last = emitted.getvalue().splitlines()[-1]
        self.log = journal(row(TOKEN, 10, 'ready'), row(TOKEN, 4000, last[5:]),
                           row(TOKEN, 4010, 'stopped exit-code exited 1'))
        result = self.cli(state='failed')
        self.assertEqual(result['outcome'], 'blocked')
        gap, = result['timeline']
        self.assertEqual(gap['cause'], 'network_unavailable')
        self.assertEqual(gap['guard_check'], 'guard_mismatch')
        self.assertIsNone(gap['duration_ms'])

    def test_bound_systemd_restarts_and_no_old_runs(self):
        self.log = journal(row('c' * 32, 1, 'ready'), row('c' * 32, 2, 'stopped signal killed KILL'),
                           row(OLD, 50, 'ready'), row(OLD, 300, 'stopped signal killed KILL'),
                           row(TOKEN, 1534, 'ready'))
        gap, = self.cli(count=1)['timeline']
        self.assertEqual(gap, dict(cause='core_crash', start_ms=250, duration_ms=1234,
                                   outcome='recovered', guard_check='unknown'))
        self.assertEqual(self.cli(count=0)['timeline'], [])
        self.changed = True
        self.assertEqual(self.cli(count=1)['outcome'], 'unknown')

    def test_start_limit_after_five_crashes_keeps_four_complete_intervals(self):
        events = []
        for i, invocation in enumerate(('f', 'e', 'd', 'c', 'a')):
            events += [row(invocation * 32, 4000 * i, 'ready'),
                       row(invocation * 32, 4000 * i + 1500, 'stopped signal killed KILL')]
        self.log = journal(*events)
        self.result = 'start-limit-hit'
        result = self.cli(state='failed', count=5)
        self.assertEqual(result['outcome'], 'blocked')
        self.assertEqual([r['duration_ms'] for r in result['timeline']], [2500] * 4 + [None])
        self.assertEqual(result['timeline'][-1]['reason'], 'start_limit')

    def test_stopped_is_not_manual_without_the_user_request(self):
        events = [row(TOKEN, 100, 'ready'), row(TOKEN, 1100, 'stopped success exited 0')]
        self.log = journal(*events)
        self.assertEqual(self.cli(state='stopped')['outcome'], 'unknown')
        with patch.dict('sys.modules', syslog=Mock()) as modules:
            recovery.record_stop(TOKEN)
            message = modules['syslog'].syslog.call_args.args[1]
        self.log = journal(*events, dict(_UID='2222', MESSAGE=message))
        self.assertEqual(self.cli(state='stopped')['outcome'], 'unknown')
        self.log = journal(*events, dict(_UID='1000', MESSAGE=message))
        gap, = self.cli(state='stopped')['timeline']
        self.assertEqual((gap['cause'], gap['outcome'], gap['duration_ms']), ('manual_stop', 'stopped', None))
        self.assertEqual(gap['start_ms'], 1000)

    def test_pending_and_incomplete_traces_cannot_claim_success(self):
        gap, = self.cli(PREFIX + '123:started,312:portal')['timeline']
        self.assertEqual((gap['outcome'], gap['duration_ms']), ('unknown', None))
        for payload in (PREFIX + '0:started,1:portal,2:recovered,' + PRIVATE, PREFIX + '2:started,1:wake',
                        PREFIX + '0:started,1:recovered', PREFIX + '0:started,1:portal,2:route_loss',
                        'PWB1 ' + OLD + ' 0:started,2:portal,3:recovered', PRIVATE):
            self.assertEqual(self.cli(payload)['outcome'], 'unknown')
        for log in (PermissionError(PRIVATE), fixture.reply(PRIVATE), journal(row(OLD, 0, 'ready')),
                    journal(row(OLD, 50, 'stopped exit-code exited 2'), row(TOKEN, 100, 'ready')),
                    journal(row(OLD, 5, 'ready'), row(OLD, 4, 'stopped signal killed KILL'), row(TOKEN, 6, 'ready')),
                    fixture.reply('{"MESSAGE":"private","MESSAGE":"private"}', stderr='')):
            self.log = log
            self.assertEqual(self.cli(count=1)['outcome'], 'unknown')


class StopRequest(controls.Setup, unittest.TestCase):
    def test_only_successfully_queued_stop_records_request(self):
        self.mock_services()
        self.stamps.return_value = (dict(files=[], invocation=TOKEN), True)
        host = SimpleNamespace(_quitting=False)
        preview = SimpleNamespace(closed=False, delivery=controls.DeliveryGuard())
        with patch.object(recovery, 'record_stop') as record:
            for action in ('start', 'stop'):
                report = self.panel.execute(host, preview, dict(action='status'))
                self.panel.execute(host, preview, dict(action=action, confirm=True, token=report['token']))
                if action == 'start':
                    record.assert_not_called()
            record.assert_called_once_with(TOKEN)
