"""Offline unit tests for packaging/live_check.py and .github/workflows/live-check.yml."""
from __future__ import annotations

import http.client
import importlib.util
import io
import json
import time
import queue
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = (ROOT / '.github' / 'workflows' / 'live-check.yml').read_text(encoding='utf-8')
FRESH_WORKFLOW = (ROOT / '.github' / 'workflows' / 'fresh-servers.yml').read_text(encoding='utf-8')


def _load_live_check():
    existing = sys.modules.get('live_check')
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location('live_check', ROOT / 'packaging' / 'live_check.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules['live_check'] = module
    spec.loader.exec_module(module)
    return module


live = _load_live_check()


class FakeClock:
    """Deterministic monotonic clock for offline tests."""

    def __init__(self, start: float = 100.0, step: float = 1.0):
        self.now = start
        self.step = step
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        value = self.now
        self.now += self.step
        return value

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeProc:
    """Minimal Popen double returning canned JSON lines."""

    def __init__(self, lines: list[str], *, pid: int = 2000):
        self.stdout = io.StringIO('\n'.join(lines) + '\n')
        self.pid = pid
        self._alive = True
        self.terminated = False

    def poll(self):
        return None if self._alive else 0

    def terminate(self):
        self.terminated = True
        self._alive = False

    def kill(self):
        self.terminated = True
        self._alive = False

    def wait(self, timeout=None):
        self._alive = False
        return 0


class HelpersTests(unittest.TestCase):
    def test_parse_trace_ip_and_differs(self):
        self.assertEqual(live.parse_trace_ip('fl=1\nip=198.51.100.7\nloc=DE\n'), '198.51.100.7')
        self.assertEqual(live.parse_trace_ip('ip=2001:db8::1\n'), '2001:db8::1')
        self.assertIsNone(live.parse_trace_ip('ip=not-an-ip\n'))
        self.assertIsNone(live.parse_trace_ip('loc=DE\n'))
        self.assertTrue(live.exit_address_differs('198.51.100.1', '203.0.113.5'))
        self.assertFalse(live.exit_address_differs('198.51.100.1', '198.51.100.1'))
        self.assertIsNone(live.exit_address_differs(None, '203.0.113.5'))
        self.assertIsNone(live.exit_address_differs('198.51.100.1', None))

    def test_the_state_before_the_start_is_no_failure(self):
        def wait(*phases):
            events, proc = queue.Queue(), mock.Mock(**{'poll.return_value': None})
            for phase in phases:
                events.put(json.dumps({'session': {'phase': phase, 'port': 10808}}))
            events.put(None)
            return live._wait_connected(proc, events, timeout=5, clock=time.monotonic)
        self.assertEqual(wait('stopped', 'checking', 'starting', 'connected'), 10808)
        self.assertIsNone(wait('checking', 'stopped', 'connected'))
        self.assertIsNone(wait('stopped', 'failed', 'connected'))

    def test_parse_session_event(self):
        line = json.dumps({'ok': True, 'session': {'phase': 'connected', 'port': 10808}})
        self.assertEqual(live.parse_session_event(line), {'phase': 'connected', 'port': 10808})
        self.assertEqual(
            live.parse_session_event(json.dumps({'ok': False, 'code': 'no_working_node'})),
            {'phase': 'failed', 'code': 'no_working_node'},
        )
        self.assertIsNone(live.parse_session_event('plain status line'))
        self.assertIsNone(live.parse_session_event('{bad json'))

    def test_unblock_up_command_flags(self):
        data_dir = Path('/tmp/live-data')
        cmd = live.unblock_up_command('proxy-workbench', data_dir)
        for flag in ('--auto', '--agree', '--hide-address', '--no-system-proxy', '--kill-switch', '--json', '--install'):
            self.assertIn(flag, cmd)
        self.assertNotIn('--archive', cmd)
        archive_cmd = live.unblock_up_command('proxy-workbench', data_dir, archive=Path('/tmp/mihomo.gz'))
        self.assertIn('--archive', archive_cmd)
        self.assertNotIn('--install', archive_cmd)

    def test_select_proxy_lines(self):
        raw = '\n'.join(['# header', '', '  198.51.100.1:8080  ', '# comment'] + [f'203.0.113.{i}:3128' for i in range(1, 80)])
        picked = live.select_proxy_lines(raw, limit=60)
        self.assertEqual(len(picked), 60)
        self.assertEqual(picked[0], '198.51.100.1:8080')
        self.assertTrue(all(not line.startswith('#') for line in picked))

    def test_parse_proxies_summary_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            progress = root / 'progress.json'
            progress.write_text(json.dumps({'checked': 60, 'passed': 4, 'exported': 4}), encoding='utf-8')
            self.assertEqual(live.parse_proxies_summary(progress, ''), (60, 4))

            self.assertEqual(
                live.parse_proxies_summary(None, 'Checked 55/60; matching 3; saved 3\n'),
                (55, 3),
            )

            ranked = root / 'ranked.json'
            ranked.write_text(json.dumps([{'proxy': 'http://198.51.100.1:8080'}] * 2), encoding='utf-8')
            self.assertEqual(live.parse_proxies_summary(None, '', ranked), (0, 2))

    def test_find_listener_pid_from_synthetic_proc(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc_root = Path(tmp)
            (proc_root / 'net').mkdir()
            (proc_root / 'net' / 'tcp').write_text(
                '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
                '   0: 0100007F:2A38 00000000:0000 0A 00000000:00000000 00:00000000 00000000 1000 0 12345\n',
                encoding='ascii',
            )
            (proc_root / 'net' / 'tcp6').write_text(
                '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
                '   0: 0000000000000000FFFF00000100007F:2A39 00000000000000000000000000000000:0000 0A 0:0 0:0 0 1000 0 67890\n',
                encoding='ascii',
            )
            for pid, inode in ((111, '12345'), (222, '12345'), (333, '67890')):
                fd_dir = proc_root / str(pid) / 'fd'
                fd_dir.mkdir(parents=True)
                os.symlink(f'socket:[{inode}]', fd_dir / '3')

            self.assertEqual(live.find_listener_pid(10808, exclude_pids={111}, proc_root=proc_root), 222)
            self.assertEqual(live.find_listener_pid(10809, proc_root=proc_root), 333)
            self.assertIsNone(live.find_listener_pid(9999, proc_root=proc_root))


class DownloadTests(unittest.TestCase):
    def test_a_cut_or_damaged_answer_leads_to_the_next_address(self):
        for broken in (http.client.IncompleteRead(b'ip=1'), http.client.BadStatusLine('nonsense'), ConnectionResetError()):
            for part, wanted in ((lambda: live.download_first(live.FRESH_URLS), 'ip=45.1.1.1\n'),
                                 (live.fetch_runner_ip, '45.1.1.1')):
                with self.subTest(broken=type(broken).__name__, part=wanted):
                    good = mock.MagicMock()
                    good.__enter__.return_value.read.return_value = b'ip=45.1.1.1\n'
                    cut = mock.MagicMock()
                    cut.__enter__.return_value.read.side_effect = broken
                    with mock.patch.object(live.urllib.request, 'urlopen', side_effect=[cut, good]):
                        self.assertEqual(part(), wanted)


class RetryTests(unittest.TestCase):
    def test_retry_passes_first_attempt(self):
        clock = FakeClock()
        calls = 0

        def action():
            nonlocal calls
            calls += 1
            return {'ok': True, 'defect': None}

        res = live.run_with_retry(action, retries=1, pause_seconds=5.0, sleep=clock.sleep)
        self.assertTrue(res['ok'])
        self.assertEqual(res['attempts'], 1)
        self.assertEqual(calls, 1)
        self.assertEqual(clock.sleeps, [])

    def test_retry_recovers_on_second_attempt(self):
        clock = FakeClock()
        outcomes = [{'ok': False, 'defect': 'low_success_rate'}, {'ok': True, 'defect': None}]
        calls = 0

        def action():
            nonlocal calls
            out = outcomes[calls]
            calls += 1
            return out

        res = live.run_with_retry(action, retries=1, pause_seconds=3.0, sleep=clock.sleep)
        self.assertTrue(res['ok'])
        self.assertEqual(res['attempts'], 2)
        self.assertEqual(clock.sleeps, [3.0])

    def test_retry_never_retries_a_leak(self):
        clock = FakeClock()
        calls = 0

        def action():
            nonlocal calls
            calls += 1
            return {'ok': False, 'defect': 'kill_switch_leak', 'leaked': True}

        res = live.run_with_retry(action, retries=1, pause_seconds=3.0, sleep=clock.sleep)
        self.assertFalse(res['ok'])
        self.assertEqual(res['attempts'], 1)
        self.assertEqual(calls, 1)
        self.assertEqual(clock.sleeps, [])


class EvaluatorTests(unittest.TestCase):
    def test_evaluate_connect_threshold_and_leak(self):
        good = [live.ConnectPress(True, 4.0 + i * 0.5, True, 3) for i in range(9)]
        bad = [live.ConnectPress(False, None, None, 0) for _ in range(6)]
        res = live.evaluate_connect(good + bad)
        self.assertTrue(res['ok'])
        self.assertEqual(res['opened_any'], 9)
        self.assertEqual(res['rate'], 0.6)
        self.assertEqual(res['min_seconds'], 4.0)
        self.assertEqual(res['median_seconds'], 6.0)
        self.assertEqual(res['max_seconds'], 8.0)

        low = live.evaluate_connect(good[:8] + bad + [live.ConnectPress(False, None, None, 0)])
        self.assertFalse(low['ok'])
        self.assertEqual(low['defect'], 'low_success_rate')

        leak = live.evaluate_connect([live.ConnectPress(True, 2.0, False, 3)] + good)
        self.assertFalse(leak['ok'])
        self.assertTrue(leak['leaked'])
        self.assertEqual(leak['defect'], 'exit_leak')

    def test_evaluate_kill_switch(self):
        ok_res = live.evaluate_kill_switch(live.KillSwitchObservation(True, True, False, 3, True, 4.2))
        self.assertTrue(ok_res['ok'])
        self.assertIsNone(ok_res['defect'])

        leak_res = live.evaluate_kill_switch(live.KillSwitchObservation(True, True, True, 0, False, None))
        self.assertFalse(leak_res['ok'])
        self.assertEqual(leak_res['defect'], 'kill_switch_leak')

        no_rec = live.evaluate_kill_switch(live.KillSwitchObservation(True, True, False, 5, False, None))
        self.assertFalse(no_rec['ok'])
        self.assertEqual(no_rec['defect'], 'no_reconnect')

        no_pid = live.evaluate_kill_switch(live.KillSwitchObservation(True, False, False, 0, False, None))
        self.assertFalse(no_pid['ok'])
        self.assertEqual(no_pid['defect'], 'core_pid_not_found')

    def test_evaluate_opens_boundary_and_broken_service(self):
        def make_doc(gemini_open: int, total: int = 12):
            countries = {}
            for idx in range(total):
                countries[f'C{idx}'] = {
                    'chatgpt': {'asked': 1, 'opened': 1 if idx < 8 else 0, 'refused': 0},
                    'claude': {'asked': 1, 'opened': 1 if idx < 6 else 0, 'refused': 0},
                    'gemini': {'asked': 1, 'opened': 1 if idx < gemini_open else 0, 'refused': 0},
                    'copilot': {'asked': 1, 'opened': 1 if idx < 5 else 0, 'refused': 0},
                }
            return {'schema': 1, 'countries': countries}

        exact_third = live.evaluate_opens(make_doc(4, 12))
        self.assertTrue(exact_third['ok'])
        self.assertIsNone(exact_third['defect'])

        below = live.evaluate_opens(make_doc(3, 12))
        self.assertFalse(below['ok'])
        self.assertEqual(below['defect'], 'service_below_third')

        nowhere = live.evaluate_opens(make_doc(0, 12))
        self.assertFalse(nowhere['ok'])
        self.assertEqual(nowhere['defect'], 'service_opens_nowhere')

        empty = live.evaluate_opens(None)
        self.assertFalse(empty['ok'])
        self.assertEqual(empty['defect'], 'opens_probe_failed')

    def test_evaluate_docker(self):
        ok_res = live.evaluate_docker(live.DockerObservation(True, True, 25.4, True, True, 407, True))
        self.assertTrue(ok_res['ok'])

        unhealthy = live.evaluate_docker(live.DockerObservation(True, False, None, False, False, None, None))
        self.assertEqual(unhealthy['defect'], 'container_not_healthy')

        no_auth = live.evaluate_docker(live.DockerObservation(True, True, 12.0, True, False, 200, True))
        self.assertEqual(no_auth['defect'], 'auth_not_enforced')

        bad_proxy = live.evaluate_docker(live.DockerObservation(True, True, 12.0, False, True, 407, None))
        self.assertEqual(bad_proxy['defect'], 'proxy_request_failed')

        leak = live.evaluate_docker(live.DockerObservation(True, True, 12.0, True, True, 407, False))
        self.assertTrue(leak['leaked'])
        self.assertEqual(leak['defect'], 'exit_leak')

    def test_evaluate_proxies(self):
        self.assertTrue(live.evaluate_proxies(live.ProxiesObservation(60, 60, 3, 0, 18.2))['ok'])
        self.assertEqual(
            live.evaluate_proxies(live.ProxiesObservation(60, 60, 0, 0, 18.2))['defect'],
            'no_proxies_passed',
        )
        self.assertEqual(
            live.evaluate_proxies(live.ProxiesObservation(60, 0, 0, 2, 1.0))['defect'],
            'proxy_run_failed',
        )
        self.assertEqual(
            live.evaluate_proxies(live.ProxiesObservation(0, 0, 0, 0, 0.0))['defect'],
            'empty_proxy_list',
        )


class OrchestratorTests(unittest.TestCase):
    def test_run_connect_retries_once(self):
        clock = FakeClock()
        attempt_counter = {'calls': 0}

        def fake_popen(cmd, **kwargs):
            attempt_counter['calls'] += 1
            if attempt_counter['calls'] <= 2:
                return FakeProc([json.dumps({'ok': False, 'code': 'no_working_node'})])
            return FakeProc([json.dumps({'ok': True, 'session': {'phase': 'connected', 'port': 10808}})])

        def fake_prober(port, url, **kwargs):
            if 'cdn-cgi/trace' in url:
                return live.ProxyReply(True, 200, 200, 'ip=203.0.113.10\n')
            return live.ProxyReply(True, 200, 200, 'ok')

        res = live.run_connect(
            'proxy-workbench',
            presses=2,
            parallel=1,
            popen=fake_popen,
            clock=clock,
            sleep=clock.sleep,
            prober=fake_prober,
            direct_ip=lambda: '198.51.100.1',
        )
        self.assertTrue(res['ok'])
        self.assertEqual(res['attempts'], 2)
        self.assertEqual(res['opened_any'], 2)

    def test_run_kill_switch_blocked_then_reconnects(self):
        clock = FakeClock(step=0.5)
        killed: list[int] = []
        state = {'probes': 0, 'killed': False}

        def fake_popen(cmd, **kwargs):
            return FakeProc([json.dumps({'ok': True, 'session': {'phase': 'connected', 'port': 10808}})], pid=500)

        def fake_find_pid(port, *, exclude_pids=None, proc_root=None):
            return 901 if state['killed'] and state['probes'] >= 3 else 900

        def fake_killer(pid):
            killed.append(pid)
            state['killed'] = True

        def fake_prober(port, url, **kwargs):
            if not state['killed']:
                return live.ProxyReply(True, 200, 200, 'ip=203.0.113.9\n')
            if 'cdn-cgi/trace' in url:
                state['probes'] += 1
                if state['probes'] < 3:
                    return live.ProxyReply(False, 503, None)
                return live.ProxyReply(True, 200, 200, 'ip=203.0.113.10\n')
            return live.ProxyReply(True, 200, 200, 'ok')

        res = live.run_kill_switch(
            'proxy-workbench',
            poll_interval=0.5,
            popen=fake_popen,
            clock=clock,
            sleep=clock.sleep,
            prober=fake_prober,
            direct_ip=lambda: '198.51.100.1',
            find_pid=fake_find_pid,
            killer=fake_killer,
        )
        self.assertTrue(res['ok'])
        self.assertEqual(killed, [900])
        self.assertEqual(res['blocked_probes'], 2)
        self.assertTrue(res['reconnected'])
        self.assertFalse(res['leaked'])

    def test_run_kill_switch_leak_does_not_retry(self):
        clock = FakeClock()
        calls = 0

        def fake_popen(cmd, **kwargs):
            nonlocal calls
            calls += 1
            return FakeProc([json.dumps({'ok': True, 'session': {'phase': 'connected', 'port': 10808}})], pid=500)

        def fake_prober(port, url, **kwargs):
            if calls == 1 and 'cdn-cgi/trace' in url:
                return live.ProxyReply(True, 200, 200, 'ip=203.0.113.9\n') if not state['killed'] else live.ProxyReply(True, 200, 200, 'ip=198.51.100.1\n')
            return live.ProxyReply(True, 200, 200, 'ok')

        state = {'killed': False}

        def fake_killer(pid):
            state['killed'] = True

        res = live.run_kill_switch(
            'proxy-workbench',
            popen=fake_popen,
            clock=clock,
            sleep=clock.sleep,
            prober=fake_prober,
            direct_ip=lambda: '198.51.100.1',
            find_pid=lambda port, exclude_pids=None: 900,
            killer=fake_killer,
        )
        self.assertFalse(res['ok'])
        self.assertTrue(res['leaked'])
        self.assertEqual(res['defect'], 'kill_switch_leak')
        self.assertEqual(res['attempts'], 1)
        self.assertEqual(calls, 1)

    def test_run_opens_retry_and_broken_service(self):
        clock = FakeClock()
        calls = {'n': 0}

        def write_opens(cmd, **kwargs):
            calls['n'] += 1
            out_dir = Path(cmd[cmd.index('--out-dir') + 1])
            gemini_ok = 2 if calls['n'] == 2 else 0
            doc = {
                'schema': 1,
                'countries': {
                    f'C{i}': {
                        'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0},
                        'claude': {'asked': 1, 'opened': 1, 'refused': 0},
                        'gemini': {'asked': 1, 'opened': 1 if i < gemini_ok else 0, 'refused': 0},
                        'copilot': {'asked': 1, 'opened': 1, 'refused': 0},
                    }
                    for i in range(6)
                },
            }
            (out_dir / 'opens.json').write_text(json.dumps(doc), encoding='utf-8')
            return subprocess.CompletedProcess(cmd, 0, '', '')

        with tempfile.TemporaryDirectory() as tmp:
            lst = Path(tmp) / 'fresh.txt'
            lst.write_text('stub\n', encoding='utf-8')
            res = live.run_opens(Path('/bin/true'), list_path=lst, runner=write_opens, sleep=clock.sleep)
        self.assertTrue(res['ok'])
        self.assertEqual(res['attempts'], 2)

        def write_zero_gemini(cmd, **kwargs):
            out_dir = Path(cmd[cmd.index('--out-dir') + 1])
            doc = {
                'schema': 1,
                'countries': {
                    f'C{i}': {
                        'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0},
                        'claude': {'asked': 1, 'opened': 1, 'refused': 0},
                        'gemini': {'asked': 1, 'opened': 0, 'refused': 1},
                        'copilot': {'asked': 1, 'opened': 1, 'refused': 0},
                    }
                    for i in range(6)
                },
            }
            (out_dir / 'opens.json').write_text(json.dumps(doc), encoding='utf-8')
            return subprocess.CompletedProcess(cmd, 0, '', '')

        with tempfile.TemporaryDirectory() as tmp:
            lst = Path(tmp) / 'fresh.txt'
            lst.write_text('stub\n', encoding='utf-8')
            bad = live.run_opens(Path('/bin/true'), list_path=lst, runner=write_zero_gemini, sleep=clock.sleep)
        self.assertFalse(bad['ok'])
        self.assertEqual(bad['defect'], 'service_opens_nowhere')

    def test_run_docker_passes_password_in_env_and_always_cleans_up(self):
        clock = FakeClock()
        commands: list[tuple[list[str], str | None]] = []
        seen_passwords: set[str] = set()

        def fake_runner(cmd, env=None, **kwargs):
            pw = env.get('PROXY_WORKBENCH_VPN_PASSWORD') if env else None
            if pw:
                seen_passwords.add(pw)
                self.assertNotIn(pw, ' '.join(cmd))
            commands.append((list(cmd), pw))
            if 'ps' in cmd:
                return subprocess.CompletedProcess(cmd, 0, 'cid-123\n', '')
            if cmd[0] == 'docker' and cmd[1] == 'inspect':
                return subprocess.CompletedProcess(cmd, 0, 'running|healthy\n', '')
            return subprocess.CompletedProcess(cmd, 0, '', '')

        def fake_prober(port, url, *, username=None, secret=None, **kwargs):
            if secret is None:
                return live.ProxyReply(False, 407, None)
            self.assertEqual(username, 'workbench')
            if 'cdn-cgi/trace' in url:
                return live.ProxyReply(True, 200, 200, 'ip=203.0.113.42\n')
            return live.ProxyReply(True, 200, 200, 'ok')

        res = live.run_docker(
            'proxy-workbench:live',
            port=17890,
            runner=fake_runner,
            clock=clock,
            sleep=clock.sleep,
            prober=fake_prober,
            direct_ip=lambda: '198.51.100.1',
        )
        self.assertTrue(res['ok'])
        self.assertEqual(len(seen_passwords), 1)
        pw = next(iter(seen_passwords))
        down_calls = [(cmd, call_pw) for cmd, call_pw in commands if 'down' in cmd]
        self.assertEqual(len(down_calls), 1)
        self.assertEqual(down_calls[0][1], pw)
        self.assertNotIn(pw, json.dumps(res))

    def test_a_container_that_does_not_connect_says_why(self):
        from proxy_workbench.base import i18n
        from proxy_workbench.unblock.terminal import commands
        with mock.patch.object(i18n, 'LANG', 'en'):         # The words of the program itself, so that a new wording shows here.
            step = commands.step('public', 'failed', 'disk_full')
        output = f'Connected: 203.0.113.7 296 ms\n  {step}\nConnected: server.example.net\n'
        clock, commands_seen = FakeClock(), []

        def fake_runner(cmd, env=None, **kwargs):
            commands_seen.append(cmd)
            if 'ps' in cmd:
                return subprocess.CompletedProcess(cmd, 0, 'cid-123\n', '')
            if cmd[1] == 'inspect':
                return subprocess.CompletedProcess(cmd, 0, '4|1\n' if 'RestartCount' in cmd[3] else 'restarting|starting\n', '')
            if cmd[1] == 'logs':
                return subprocess.CompletedProcess(cmd, 0, output, 'No way worked. (nothing_worked)\n')
            return subprocess.CompletedProcess(cmd, 0, '', '')

        res = live.run_docker('proxy-workbench:live', port=17890, healthy_timeout=10, runner=fake_runner, clock=clock,
                              sleep=clock.sleep, prober=mock.Mock(side_effect=AssertionError), direct_ip=lambda: None)
        self.assertEqual((res['ok'], res['defect'], res['attempts']), (False, 'container_not_healthy', 2))
        self.assertEqual((res['state'], res['restarts'], res['exit_code']), ('restarting', 4, 1))
        self.assertEqual(res['reason'], 'public servers: There is not enough space on the disk.; No way worked. (nothing_worked)')
        logs = [place for place, cmd in enumerate(commands_seen) if cmd[1] == 'logs']
        down = [place for place, cmd in enumerate(commands_seen) if 'down' in cmd]
        self.assertTrue(len(logs) == len(down) == 2 and all(one < other for one, other in zip(logs, down)))
        summary = live.render_summary(live.summarize_parts({'docker': res}))
        self.assertIn('state=restarting, restarts=4, exit_code=1, public servers: There is not enough space', summary)
        self.assertFalse(live.contains_sensitive_data(summary))

    def test_the_reason_never_repeats_a_server(self):
        for errors in ('failed at 203.0.113.7', 'no answer from server.example.net', 'vless://key@host', 'сервер молчит', ''):
            with self.subTest(errors):
                self.assertIsNone(live.container_reason('Connected: 203.0.113.7\nserver.example.net: did not work (x)\n', errors))

    def test_the_log_of_the_job_names_the_defect(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch('sys.stdout', new=io.StringIO()) as shown, \
                mock.patch.object(live, 'run_docker', return_value={'ok': False, 'defect': 'container_not_healthy'}):
            self.assertEqual(live.main(['docker', '--image', 'x', '--out', str(Path(tmp) / 'docker.json')]), 1)
            self.assertEqual(live.main(['summarize', '--parts-dir', tmp, '--out', str(Path(tmp) / 'live.json')]), 1)
        self.assertEqual(json.loads(shown.getvalue().splitlines()[0])['defect'], 'container_not_healthy')
        self.assertIn('Defects: connect:missing_part', shown.getvalue())

    def test_run_proxies_slices_to_60_and_retries(self):
        clock = FakeClock()
        calls = {'n': 0, 'sampled': 0}

        def fake_runner(cmd, **kwargs):
            calls['n'] += 1
            sample_path = Path(cmd[cmd.index('--input') + 1])
            calls['sampled'] = len(sample_path.read_text(encoding='utf-8').splitlines())
            progress_path = Path(cmd[cmd.index('--progress-file') + 1])
            passed = 0 if calls['n'] == 1 else 2
            progress_path.write_text(json.dumps({'checked': 60, 'passed': passed, 'exported': passed}), encoding='utf-8')
            return subprocess.CompletedProcess(cmd, 0, '', '')

        with tempfile.TemporaryDirectory() as tmp:
            lst = Path(tmp) / 'proxies.txt'
            lst.write_text('\n'.join(f'198.51.100.{i}:8080' for i in range(1, 100)) + '\n', encoding='utf-8')
            res = live.run_proxies(
                'proxy-workbench',
                list_path=lst,
                lines=60,
                runner=fake_runner,
                clock=clock,
                sleep=clock.sleep,
            )
        self.assertTrue(res['ok'])
        self.assertEqual(calls['sampled'], 60)
        self.assertEqual(res['attempts'], 2)
        self.assertEqual(res['passed'], 2)


class SummaryPrivacyAndWorkflowTests(unittest.TestCase):
    def test_sensitive_data_guard(self):
        self.assertTrue(live.contains_sensitive_data('exit 198.51.100.1'))
        self.assertTrue(live.contains_sensitive_data('exit 2001:db8::1'))
        self.assertTrue(live.contains_sensitive_data('vless://abc'))
        self.assertTrue(live.contains_sensitive_data('http://example.com'))
        self.assertTrue(live.contains_sensitive_data('socks5://proxy'))
        self.assertTrue(live.contains_sensitive_data('PROXY_WORKBENCH_VPN_PASSWORD=x'))
        self.assertFalse(live.contains_sensitive_data('Checked at: `2026-12-25T04:37:00Z`'))

    def test_summarize_parts_and_cli(self):
        parts = {
            'connect': {'ok': True, 'defect': None, 'attempts': 1, 'total': 15, 'connected': 12, 'opened_any': 11, 'rate': 0.7333, 'median_seconds': 5.2},
            'kill_switch': {'ok': True, 'defect': None, 'attempts': 1, 'blocked_probes': 3, 'leaked': False, 'reconnect_seconds': 4.1},
            'opens': {'ok': True, 'defect': None, 'attempts': 1, 'countries': 12, 'services': {'chatgpt': {'countries_asked': 12, 'countries_opened': 10}}},
            'docker': {'ok': True, 'defect': None, 'attempts': 1, 'healthy': True, 'seconds_to_healthy': 22.0, 'with_password_opened': True, 'without_password_status': 407},
            'proxies': {'ok': True, 'defect': None, 'attempts': 1, 'sampled': 60, 'checked': 60, 'passed': 3},
        }
        doc = live.summarize_parts(parts, checked_at='2026-12-25T04:37:00Z')
        self.assertTrue(doc['ok'])
        table = live.render_summary(doc)
        self.assertNotIn('\u2014', table)
        self.assertFalse(live.contains_sensitive_data(json.dumps(doc)))
        self.assertFalse(live.contains_sensitive_data(table))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            parts_dir = root / 'parts'
            parts_dir.mkdir()
            for name, payload in parts.items():
                (parts_dir / f'{name}.json').write_text(json.dumps(payload), encoding='utf-8')
            out = root / 'live.json'
            summary = root / 'summary.md'
            rc = live.main(['summarize', '--parts-dir', str(parts_dir), '--out', str(out), '--summary', str(summary)])
            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())
            self.assertTrue(summary.is_file())

            (parts_dir / 'docker.json').unlink()
            rc_missing = live.main(['summarize', '--parts-dir', str(parts_dir), '--out', str(out), '--summary', str(summary)])
            self.assertEqual(rc_missing, 1)
            loaded = json.loads(out.read_text(encoding='utf-8'))
            self.assertIn('docker:missing_part', loaded['defects'])

    def test_workflow_invariants(self):
        triggers = WORKFLOW.split('\non:\n', 1)[1].split('\npermissions:', 1)[0]
        self.assertEqual(re.findall(r'^  (\w+):', triggers, re.M), ['schedule', 'workflow_dispatch'])
        crons = re.findall(r"cron:\s*'([^']+)'", triggers)
        self.assertEqual(len(crons), 1)
        minute = int(crons[0].split()[0])
        self.assertEqual(minute % 2, 1)
        self.assertIn('\npermissions:\n  contents: read\n', WORKFLOW)
        self.assertNotIn('secrets.', WORKFLOW)
        self.assertNotIn('continue-on-error', WORKFLOW)
        self.assertNotRegex(re.sub(r'#.*', '', WORKFLOW), r'\bwrite\b')
        self.assertEqual(
            len(re.findall(r'uses: actions/checkout@[0-9a-f]{40}\b', WORKFLOW)),
            WORKFLOW.count('persist-credentials: false'),
        )
        jobs = dict(re.findall(
            r'^  ([a-z-]+):\n(.*?)(?=^  [a-z-]+:\n|\Z)',
            WORKFLOW.split('\njobs:\n', 1)[1],
            re.M | re.S,
        ))
        self.assertEqual(set(jobs), {'connect', 'kill-switch', 'phone-opens', 'docker-vpn', 'proxies', 'summary'})
        for name, body in jobs.items():
            with self.subTest(job=name):
                self.assertIn("github.repository == 'DavidVoitenko/proxy-workbench'", body)
                self.assertIn('runs-on: ubuntu-latest', body)
                timeout_match = re.search(r'timeout-minutes:\s*(\d+)', body)
                self.assertIsNotNone(timeout_match)
                self.assertLessEqual(int(timeout_match.group(1)), 25)
        tags_match = re.search(r'-tags\s+(\S+)', FRESH_WORKFLOW)
        self.assertIsNotNone(tags_match)
        self.assertIn(f'-tags {tags_match.group(1)}', jobs['phone-opens'])
        self.assertIn('packaging/live_check.py opens', jobs['phone-opens'])
        self.assertIn('needs: [connect, kill-switch, phone-opens, docker-vpn, proxies]', jobs['summary'])
        self.assertIn('live.json', jobs['summary'])

    def test_evaluate_and_summarize_test_call(self):
        ok_res = live.evaluate_test_call(live.TestCallObservation(
            total=10, clean=4, rough=2, broken=4, fallback=1, median_delay_ms=55.0, median_loss_pct=1.0,
        ))
        self.assertTrue(ok_res['ok'])
        self.assertEqual(ok_res['passed'], 6)
        self.assertEqual(ok_res['rate'], 0.6)
        self.assertFalse(live.contains_sensitive_data(json.dumps(ok_res)))

        empty_res = live.evaluate_test_call(live.TestCallObservation(total=0, clean=0, rough=0, broken=0, fallback=0))
        self.assertFalse(empty_res['ok'])
        self.assertEqual(empty_res['defect'], 'no_servers')

        class FakeProc:
            def __init__(self, line):
                self.stdout = [line]
                self.returncode = 0

            def poll(self):
                return self.returncode

            def terminate(self):
                self.returncode = 0

            def wait(self, timeout=None):
                return self.returncode

            def kill(self):
                self.returncode = -9

        procs = iter([
            FakeProc(json.dumps({'session': {'phase': 'connected', 'port': 41234}}) + '\n'),
            FakeProc(json.dumps({'session': {'phase': 'connected', 'port': 41235}}) + '\n'),
            FakeProc(json.dumps({'session': {'phase': 'failed', 'code': 'no_working_node'}}) + '\n'),
        ])
        ask_calls = []

        def fake_asker(folder, payload, timeout=90.0):
            ask_calls.append(payload['action'])
            if payload['action'] == 'calls.trial':
                if len([a for a in ask_calls if a == 'calls.trial']) == 1:
                    return {'ok': True, 'result': {'verdict': 'clean', 'delay_ms': 40, 'loss_pct': 0}}
                return {'ok': True, 'job': 'job-rough'}
            if payload['action'] == 'state':
                state_count = len([a for a in ask_calls if a == 'state'])
                if state_count == 1:
                    return {'jobs': [{'id': 'job-rough', 'state': 'running'}]}
                return {'jobs': [{'id': 'job-rough', 'state': 'done', 'result': {
                    'verdict': 'rough', 'delay_ms': 90, 'loss_pct': 3, 'fallback_used': True,
                }}]}
            raise AssertionError(f'unexpected payload: {payload}')

        res = live.run_test_call(
            'fake-bin',
            sample=3,
            duration=1.0,
            retries=0,
            popen=lambda *a, **kw: next(procs),
            asker=fake_asker,
            sleep=lambda *_: None,
        )
        self.assertTrue(res['ok'])
        self.assertEqual((res['total'], res['clean'], res['rough'], res['broken'], res['fallback']), (3, 1, 1, 1, 1))
        self.assertEqual(res['median_delay_ms'], 65.0)
        self.assertEqual(res['median_loss_pct'], 1.5)
        self.assertFalse(live.contains_sensitive_data(json.dumps(res)))

        # Booleans must not skew medians.
        procs_bool = iter([FakeProc(json.dumps({'session': {'phase': 'connected', 'port': 41236}}) + '\n')])
        res_bool = live.run_test_call(
            'fake-bin',
            sample=1,
            duration=1.0,
            retries=0,
            popen=lambda *a, **kw: next(procs_bool),
            asker=lambda *a, **kw: {'ok': True, 'result': {'verdict': 'clean', 'delay_ms': True, 'loss_pct': False}},
            sleep=lambda *_: None,
        )
        self.assertIsNone(res_bool['median_delay_ms'])
        self.assertIsNone(res_bool['median_loss_pct'])

        parts = {
            'connect': {'ok': True, 'defect': None, 'attempts': 1, 'total': 15, 'connected': 12, 'opened_any': 11, 'rate': 0.7333},
            'kill_switch': {'ok': True, 'defect': None, 'attempts': 1, 'blocked_probes': 3, 'leaked': False},
            'opens': {'ok': True, 'defect': None, 'attempts': 1, 'countries': 12, 'services': {}},
            'docker': {'ok': True, 'defect': None, 'attempts': 1, 'healthy': True},
            'proxies': {'ok': True, 'defect': None, 'attempts': 1, 'sampled': 60, 'checked': 60, 'passed': 3},
            'test_call': res,
        }
        doc = live.summarize_parts(parts, checked_at='2026-12-30T04:00:00Z')
        self.assertTrue(doc['ok'])
        self.assertIn('test_call', doc['parts'])
        summary = live.render_summary(doc)
        self.assertIn('passed 2/3 (clean 1, rough 1, broken 1, fallback 1)', summary)
        self.assertFalse(live.contains_sensitive_data(summary))


if __name__ == '__main__':
    unittest.main()
