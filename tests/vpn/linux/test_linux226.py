"""Linux recovery wait through the ordinary CLI. All clocks and OS reads are simulated."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.linux import firewall, status
from tests.vpn.linux import test_vpn_linux_status as fixture


CORE = 'a' * 32
GUARD = 'b' * 32
HOME = 'c' * 32
PAUSED = '100:started,9000:network_unavailable'
RECOVERED = PAUSED + ',10500:recovered_changed'


class RecoveryWait(unittest.TestCase):
    def setUp(self):
        fixture.LinuxStatus.setUp(self)
        self.tick = 0
        self.time_ns = 10_000_000_000
        self.enterContext(patch.object(status, '_now', side_effect=lambda: self.time_ns))
        self.enterContext(patch.object(status, 'time', SimpleNamespace(sleep=self.sleep)))
        self.enterContext(patch.object(firewall, '_now', side_effect=lambda: self.time_ns))
        metadata = SimpleNamespace(st_dev=1, st_ino=2, st_ctime_ns=3, st_size=4)
        self.enterContext(patch.object(firewall, 'os', SimpleNamespace(stat=lambda _: metadata)))
        self.enterContext(patch.object(firewall, '_trusted', return_value=metadata))
        self.enterContext(patch.object(Path, 'read_text', return_value='test boot'))
        self.enterContext(patch.object(firewall, '_read', side_effect=self.receipt))
        self.states = {}
        self.binding = firewall._binding()
        self.run.reset_mock()

    def sleep(self, seconds):
        self.assertGreater(seconds, 0)
        self.assertLessEqual(seconds, 1)
        self.tick += 1
        self.time_ns += int(seconds * 1_000_000_000)

    @property
    def state(self):
        return self.states.get(self.tick, {})

    def receipt(self, path):
        self.assertEqual(path, firewall._RECEIPT)
        if self.state.get('missing'):
            raise PermissionError(fixture.PRIVATE)
        return json.dumps(dict(version=1, binding=self.binding,
                               started=self.state.get('capture', 10_700_000_000 if self.tick else 9_500_000_000),
                               verified=self.state.get('verified', True))) + '\n'

    def respond(self, command, **options):
        self.assertGreater(options['timeout'], 0)
        self.assertLessEqual(options['timeout'], 3)
        self.assertEqual(options['stdin'], subprocess.DEVNULL)
        state = self.state
        if command[0] == '/usr/bin/systemctl':
            self.assertEqual(command[-1], status._GUARD)
            self.assertIn('--value', command)
            if state.get('slow'):
                self.time_ns += int(options['timeout'] * 1e9)
                raise subprocess.TimeoutExpired(fixture.PRIVATE, options['timeout'])
            if state.get('change_after'):
                state['payload'] = RECOVERED + ',11800:portal'
            return fixture.reply(state.get('binding', GUARD), stderr='')
        if command[0] == 'ip':
            self.assertEqual(command[-3:-1], ('route', 'get'))
            if state.get('route_loss') and command[2] == '-6':
                return fixture.route(command[-1], fixture.PRIVATE)
            return self.replies[command[-1]]
        if command[0] == 'journalctl':
            self.assertIn('--boot', command)
            return fixture.reply(json.dumps(dict(_UID='1000', MESSAGE='PWB1 manual ' + CORE)), stderr='')
        self.assertEqual(command[0], 'systemctl')
        self.assertIn('show', command)
        if command[-1] == status._CORE:
            unit = fixture.service(pid=state.get('pid', '23456'))
            if state.get('stop'):
                unit = fixture.service('inactive', 'dead', '0')
            token = state.get('token', CORE)
            payload = state.get('payload', RECOVERED if self.tick else PAUSED)
            text = 'PWB1 ' + token + ' ' + payload if payload else ''
        else:
            self.assertIn(command[-1], (status._GUARD, status._HOME))
            if command[-1] == status._GUARD:
                token, inactive = state.get('guard', GUARD), state.get('guard_off')
            else:
                token, inactive = HOME, state.get('home_off')
            unit = fixture.service('inactive', 'dead', '0') if inactive else fixture.service('active', 'exited', '0')
            text = ''
        if 'InvocationID' in command[-2]:
            unit.stdout += f'InvocationID={token}\nNRestarts=0\nStatusText={text}\nResult=success\n'.encode()
        return unit

    def cli(self, *options, code=0):
        with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as error:
            actual = __main__.main(['vpn-policy', 'linux-status', *options])
        raw = output.getvalue()
        self.assertEqual(error.getvalue(), '')
        self.assertEqual(actual, code, raw)
        for value in fixture.PRIVATE.split() + [CORE, GUARD, HOME, 'PWB1', '23456', 'pwbtun0', self.binding]:
            self.assertNotIn(value, raw)
        report = json.loads(raw)
        self.assertIs(report['ready'], code == 0)
        self.assertEqual(report['recovery']['leak_evidence'], 'unknown')
        return report

    def test_wifi_gap_recovered_only_after_later_receipt_and_two_live_checks(self):
        self.states = {1: dict(capture=10_500_999_999)}
        report = self.cli('--home', '--wait-recovered', '8')
        self.assertEqual(report['wait'], dict(reason='recovered', timed_out=False, checks=4))
        self.assertEqual(report['home_unit'], 'active')
        self.assertEqual(report['firewall_age_ms'], 2300)
        self.assertTrue(report['firewall_verified'])
        self.assertTrue(report['recovery']['timeline'][-1]['uplink_changed'])
        for name in ['192.0.2.1', '2001:db8::1', status._HOME]:
            self.assertEqual(sum(c.args[0][-1] == name for c in self.run.call_args_list), 4)
        self.assertEqual(self.links.call_count, 4)
        self.assertEqual(sum(c.args[0][0] == '/usr/bin/systemctl' for c in self.run.call_args_list), 4)

    def test_ordinary_status_preserves_advisory_history(self):
        self.assertNotIn('wait', self.cli())
        self.assertTrue(self.cli('--verify-firewall')['firewall_verified'])
        self.assertEqual(self.tick, 0)

    def test_no_reuse_after_bad_sample_or_replacement(self):
        for state in (dict(route_loss=True), dict(guard_off=True), dict(missing=True), dict(home_off=True),
                      dict(guard='d' * 32), dict(binding='d' * 32), dict(change_after=True),
                      dict(payload=''), dict(payload=fixture.PRIVATE)):
            with self.subTest(state=state):
                self.tick, self.time_ns = 0, 10_000_000_000
                self.states = {2: state}
                result = self.cli('--wait-recovered', '6', '--home', '--verify-firewall')
                self.assertEqual(result['wait']['checks'], 5)
        self.tick, self.time_ns = 0, 10_000_000_000
        self.states = {2: dict(pid='23457'), 3: dict(pid='23457')}
        result = self.cli('--wait-recovered', '5')
        self.assertEqual(result['wait']['checks'], 4)

    def test_previous_marker_cannot_close_a_new_pause(self):
        self.states = {2: dict(payload=RECOVERED + ',11800:portal')}
        result = self.cli('--wait-recovered', '5', code=2)
        self.assertEqual(result['wait']['reason'], 'previous_recovery')

    def test_failures_have_bounded_reasons(self):
        for state, reason, code in [
            (dict(stop=True), 'manual_stop', 1),
            (dict(payload=PAUSED + ',9500:expired'), 'recovery_blocked', 1),
            (dict(verified=False), 'firewall_mismatch', 1),
            (dict(payload=PAUSED), 'paused', 2),
            (dict(payload=''), 'awaiting_recovery', 2),
            (dict(payload=PAUSED + ',9999:recovered'), 'previous_recovery', 2),
            (dict(capture=10_400_000_000), 'firewall_stale', 2),
            (dict(missing=True), 'firewall_unknown', 2),
            (dict(home_off=True), 'home_inactive', 2),
            (dict(route_loss=True), 'routes_unready', 2),
        ]:
            with self.subTest(reason=reason):
                self.tick, self.time_ns = 0, 10_000_000_000
                self.states = {i: state for i in range(1, 5)}
                result = self.cli('--wait-recovered', '4', '--home', code=code)
                self.assertEqual(result['wait']['reason'], reason)
                self.assertIs(result['wait']['timed_out'], code == 2)

    def test_deadline_caps_all_reads_and_cannot_return_earlier_good_sample(self):
        self.states = {2: dict(slow=True)}
        result = self.cli('--wait-recovered', '3', code=2)
        self.assertEqual(result['wait'], dict(reason='timeout', checks=3, timed_out=True))
        self.assertFalse(result['firewall_verified'])
        self.assertEqual(self.time_ns, 13_000_000_000)
        self.assertEqual(self.run.call_args.kwargs['timeout'], 1)

    def test_strict_usage_rejects_unbounded_or_repeated_options_before_reads(self):
        for args in ([], ['0'], ['2'], ['03'], ['+3'], ['4.0'], ['121'], ['9' * 5000], ['٣'],
                     ['20', '--wait-recovered', '3'], ['8', '--home', '--home'], [fixture.PRIVATE]):
            with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as error:
                self.assertEqual(__main__.main(['vpn-policy', 'linux-status', '--wait-recovered', *args]), 2)
            self.assertEqual(output.getvalue(), '')
            self.assertEqual(json.loads(error.getvalue()), dict(error='invalid_arguments'))
        with redirect_stdout(StringIO()) as help_text:
            self.assertEqual(__main__.main(['vpn-policy', 'linux-status', '--help']), 0)
        self.assertIn('--wait-recovered', help_text.getvalue())
        self.run.assert_not_called()
        self.links.assert_not_called()
