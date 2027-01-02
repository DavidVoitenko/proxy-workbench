"""Health alerts of the active publication, with a fake clock and a real loopback receiver."""
from contextlib import closing, redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import events, service as exportsvc
from proxy_workbench.gateway.rotation import pool_alerts as alerts
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, scope


SECRET = 'SYNTHETIC-ALERT-CANARY'
BODY_KEYS = {'event', 'state', 'previous', 'available', 'minimum', 'since', 'at'}


def rows(*lifetimes):
    return [dict(proxy=f'http://203.0.113.{index + 7}:8080', country='DE', latency_ms=100 + index,
                 score=90 - index, reliability=1.0, min_target_reliability=1.0, successes=3,
                 requests=3, checked_at=NOW, valid_until=None if life is None else NOW + life)
            for index, life in enumerate(lifetimes)]


class PoolAlertsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.now = NOW
        self.waits = []
        self.enterContext(patch.object(alerts, 'time', SimpleNamespace(time=lambda: self.now,
                                                                        sleep=self.waits.append)))
        self.calls = []
        self.codes = []

        class Receiver(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(handler):
                body = handler.rfile.read(int(handler.headers['Content-Length']))
                self.calls.append((handler.path, dict(handler.headers), json.loads(body)))
                code = self.codes.pop(0) if self.codes else 204
                if code == 0:
                    # The receiver accepted the event but the response is lost.
                    handler.close_connection = True
                    return
                handler.send_response(code, SECRET)
                handler.send_header('X-Private', SECRET)
                handler.end_headers()

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Receiver)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}/hook/{SECRET}?sig={SECRET}'
        self.enterContext(patch.dict(os.environ, {alerts.WEBHOOK_ENV: self.url,
                                                 'HTTP_PROXY': 'http://no-proxy.invalid:80', 'NO_PROXY': ''}))

    def publish(self, *lifetimes, expires_at=None):
        run = None if expires_at is None else dict(expires_at=expires_at)
        artifact = exportsvc.write_snapshot(
            self.root, rows(*lifetimes), scope=scope(), now=NOW, run_state=run,
            options=exportsvc.ExportOptions(published_at=NOW, readonly=False, set_ttl_seconds=10**6),
            extra=dict(private=SECRET))
        exportsvc.publish(artifact, self.root, confirm=True)
        return artifact

    def cli(self, *options, minimum=2, status=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = alerts.main(['--data', str(self.home), '--min', str(minimum), '--once', *options])
        raw = log.getvalue()
        self.assertEqual(actual, status, raw)
        for marker in (SECRET, '203.0.113.', str(self.home), 'http://', '.generation-', 'generation'):
            self.assertNotIn(marker, raw)
        return [json.loads(line) for line in raw.splitlines()]

    def results(self, *options, **kwargs):
        return [line['result'] for line in self.cli(*options, **kwargs)]

    def saved(self):
        return json.loads((self.home / alerts.STATE_FILE).read_text())

    def test_first_run_is_explicit_and_quiet_when_healthy(self):
        self.publish(600, 600, 600)
        run = self.cli('--send')
        self.assertEqual(run, [dict(result='first_run', minimum=2),
                               dict(result='status', state='healthy', available=3, minimum=2),
                               dict(result='baseline', state='healthy')])
        self.assertEqual(self.results('--send'), ['status'])
        self.assertEqual(self.calls, [])
        state = self.saved()
        self.assertEqual((state['state'], state['available'], state['pending']), ('healthy', 3, []))
        self.assertNotIn(SECRET, json.dumps(state))

    def test_rows_expire_without_a_new_publication_then_recover(self):
        self.publish(100, 200, 300, None)
        self.assertEqual(self.cli()[1]['available'], 3)  # the row without a deadline never counts
        self.now = NOW + 150
        self.assertEqual(self.results(), ['status'])
        self.now = NOW + 250
        run = self.cli()
        self.assertEqual(run[1], dict(result='alert', state='below', previous='healthy', available=1, minimum=2))
        self.now = NOW + 400
        run = self.cli()
        self.assertEqual(run, [dict(result='status', state='below', available=0, minimum=2)])
        self.publish(600, 600)
        self.now = NOW + 500
        self.assertEqual(self.cli()[1], dict(result='recovered', state='healthy', previous='below',
                                             available=2, minimum=2))

    def test_expired_set_counts_as_zero_available(self):
        self.publish(600, 600, 600, expires_at=NOW + 60)
        self.cli()
        self.now = NOW + 61
        self.assertEqual(self.cli()[1]['available'], 0)

    def test_reminder_at_most_once_an_hour(self):
        self.publish(10)
        self.assertEqual(self.cli()[2]['result'], 'alert')  # first run already below
        for offset in (60, 1800, 3599):
            self.now = NOW + offset
            self.assertEqual(self.results(), ['status'])
        self.now = NOW + 3600
        self.assertEqual(self.cli()[1], dict(result='reminder', state='below', previous='below',
                                             available=0, minimum=2))
        self.now = NOW + 3600 + 3599
        self.assertEqual(self.results(), ['status'])
        self.now = NOW + 7200
        self.assertEqual(self.results(), ['status', 'reminder'])

    def test_unavailable_and_corrupt_are_distinct_from_zero_available(self):
        self.assertEqual(self.cli()[1:], [dict(result='status', state='unavailable', available=None, minimum=2),
                                          dict(result='alert', state='unavailable', previous=None,
                                               available=None, minimum=2)])
        artifact = self.publish()  # an empty publication: zero addresses, not unavailable
        self.assertEqual(self.cli()[1], dict(result='alert', state='below', previous='unavailable',
                                             available=0, minimum=2))
        artifact = self.publish(600, 600, 600)
        self.cli()
        file = artifact.directory / 'proxies.txt'
        original = file.read_bytes()
        file.write_bytes(b'X' * len(original))
        self.assertEqual(self.cli()[1], dict(result='alert', state='corrupt', previous='healthy',
                                             available=None, minimum=2))
        file.write_bytes(original)
        self.assertEqual(self.cli()[1]['result'], 'recovered')
        (artifact.directory / 'ranked.json').unlink()
        self.assertEqual(self.cli()[0]['state'], 'corrupt')
        artifact.directory.rename(self.root / 'moved-away')
        self.assertEqual(self.cli()[1], dict(result='alert', state='unavailable', previous='corrupt',
                                             available=None, minimum=2))
        self.publish(600, 600, 600)
        self.assertEqual(self.cli()[1]['result'], 'recovered')
        pointer = self.root / exportsvc.POINTER_NAME
        data = json.loads(pointer.read_text())
        for bad in ('{', json.dumps(dict(data, generation='../outside')),
                    json.dumps(dict(data, published_at=NOW + 1)), json.dumps(dict(data, manifest={}))):
            pointer.write_text(bad)
            self.assertEqual(self.cli()[0]['state'], 'corrupt')

    def test_delivery_body_holds_only_counts_and_states(self):
        self.publish(10, 10, 10)
        self.cli('--send')
        self.now = NOW + 11
        self.assertEqual(self.results('--send'), ['status', 'alert', 'delivered'])
        [(target, headers, body)] = self.calls
        self.assertEqual(target, self.url.split(str(self.server.server_port), 1)[1])
        self.assertEqual(body, dict(event='alert', state='below', previous='healthy', available=0,
                                    minimum=2, since=int(NOW + 11), at=int(NOW + 11)))
        self.assertEqual(set(body), BODY_KEYS)
        self.assertRegex(headers['Idempotency-Key'], '^[0-9a-f]{64}$')
        self.assertEqual(self.saved()['pending'], [])

    def test_lost_response_and_restart_resend_the_same_event(self):
        self.publish(10, 10, 10)
        self.cli('--send')
        self.now = NOW + 11
        self.codes = [0]
        run = self.cli('--send', status=1)
        self.assertEqual(run[-1], dict(result='delivery_failed', status=0, attempt=1, retry_in=30))
        self.now = NOW + 20  # restart before the retry is due: no request
        self.assertEqual(self.results('--send', status=1), ['status'])
        self.assertEqual(len(self.calls), 1)
        self.now = NOW + 41
        self.codes = [503]
        self.assertEqual(self.cli('--send', status=1)[-1]['retry_in'], 60)
        self.now = NOW + 101
        self.assertEqual(self.results('--send'), ['status', 'delivered'])
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(len({headers['Idempotency-Key'] for _, headers, _ in self.calls}), 1)
        self.assertEqual(len({json.dumps(body, sort_keys=True) for _, _, body in self.calls}), 1)

    def test_crash_before_delivery_keeps_the_event_queued(self):
        self.publish(10, 10, 10)
        self.cli('--send')
        self.now = NOW + 11
        with patch.object(alerts, 'deliver', side_effect=KeyboardInterrupt):
            self.cli('--send', status=130)
        self.assertEqual(len(self.saved()['pending']), 1)
        self.assertEqual(self.calls, [])
        self.now = NOW + 12
        self.assertEqual(self.results('--send'), ['status', 'delivered'])
        self.assertEqual(self.calls[0][2]['event'], 'alert')

    def test_queued_events_keep_order_and_suppress_duplicate_reminders(self):
        self.publish(10, 10, 10)
        self.cli('--send')
        self.now = NOW + 11
        self.codes = [500]
        self.cli('--send', status=1)
        self.now = NOW + 11 + 3600  # a reminder is due but the alert is still queued
        self.codes = [500]
        self.assertEqual(self.results('--send', status=1), ['status', 'delivery_failed'])
        self.publish(10**5, 10**5, 10**5)
        self.now += 4000
        self.assertEqual(self.results('--send'), ['status', 'recovered', 'delivered', 'delivered'])
        self.assertEqual([body['event'] for _, _, body in self.calls], ['alert', 'alert', 'alert', 'recovered'])

    def test_preview_mode_never_queues_or_posts(self):
        self.publish(10)
        self.assertEqual(self.results(), ['first_run', 'status', 'alert'])
        self.assertEqual(self.saved()['pending'], [])
        self.assertEqual(self.calls, [])

    def test_below_threshold_notifies_once_and_resumes_after_restart(self):
        self.publish(60, 120, 9000)
        calls_by_minute = []

        def tick(delay):
            self.assertEqual(delay, 60)
            minute = int((self.now - NOW) / 60)
            calls_by_minute.append(len(self.calls))
            self.now += delay
            if minute in (25, 62):
                raise KeyboardInterrupt

        alerts.time.sleep = tick
        for _ in range(2):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(alerts.main(['--data', str(self.home), '--min', '2',
                                              '--interval', '60', '--send']), 130)
        self.assertEqual(calls_by_minute, [0, 0] + [1] * 60 + [2])
        self.assertEqual([body['event'] for _, _, body in self.calls], ['alert', 'reminder'])
        self.assertEqual([body['at'] - NOW for _, _, body in self.calls], [120, 3720])
        self.assertEqual(self.saved()['pending'], [])
        self.publish(9000, 9000)
        self.cli('--send')
        self.publish(9000)
        self.now += 60
        self.cli('--send')
        self.assertEqual([body['event'] for _, _, body in self.calls],
                         ['alert', 'reminder', 'recovered', 'alert'])

    def test_watch_reads_unchanged_generation_once_and_tracks_expiry(self):
        self.publish(45, 600, 600)

        def tick(delay):
            self.waits.append(delay)
            self.now += delay
            if len(self.waits) == 3:
                raise KeyboardInterrupt

        alerts.time.sleep = tick
        log = io.StringIO()
        with patch.object(events, '_verify_files', wraps=events._verify_files) as verify, redirect_stdout(log):
            self.assertEqual(alerts.main(['--data', str(self.home), '--min', '3', '--send',
                                          '--interval', '30']), 130)
        lines = [json.loads(line) for line in log.getvalue().splitlines()]
        self.assertEqual(verify.call_count, 1)
        self.assertEqual(self.waits, [30, 30, 30])
        self.assertEqual([line['result'] for line in lines],
                         ['first_run', 'status', 'baseline', 'status', 'alert', 'delivered'])
        self.assertEqual(lines[3], dict(result='status', state='below', available=2, minimum=3))

    def test_invalid_settings_and_local_state_fail_closed(self):
        self.publish(600, 600, 600)
        for value in ('', 'http://localhost:5678/hook', 'http://127.0.0.2:5678/x', 'https://127.0.0.1:5678/x'):
            with self.subTest(value=value), patch.dict(os.environ, {alerts.WEBHOOK_ENV: value}):
                self.assertEqual(self.cli('--send', status=2), [dict(result='invalid_webhook')])
        self.assertFalse((self.home / alerts.STATE_FILE).exists())
        with exclusive_lock(self.home / alerts.LOCK):
            self.assertEqual(self.results(status=2), ['local_state_error'])
        (self.home / alerts.STATE_FILE).write_text('{"version": 1}')
        self.assertEqual(self.results(status=2), ['local_state_error'])
        error = io.StringIO()
        with redirect_stderr(error), self.assertRaises(SystemExit):
            alerts.main(['--data', str(self.home), '--min', '0', '--url', self.url])
        self.assertNotIn(SECRET, error.getvalue())
        self.assertEqual(self.calls, [])

    def test_module_entry_point_runs_offline(self):
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.pool_alerts', '--data', str(self.home),
                                 '--min', '1', '--once'], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([json.loads(line)['result'] for line in result.stdout.splitlines()],
                         ['first_run', 'status', 'alert'])
        self.assertEqual(result.stderr, b'')

    def test_a_relative_data_folder_shows_missed_schedules_too(self):
        from proxy_workbench.base.storage import db

        db.migrate(self.home / alerts.DATABASE)
        with closing(sqlite3.connect(self.home / alerts.DATABASE)) as conn, conn:
            conn.execute("INSERT INTO schedules (id, pool_id, kind, interval_minutes, timezone, enabled, paused) "
                         "VALUES ('s1', 'p1', 'scan', 60, 'UTC', 1, 0)")
            conn.execute("INSERT INTO schedule_run (id, schedule_id, state, missed) VALUES ('r1', 's1', 'failed', 2)")
        expected = alerts.missed_schedules(self.home)
        self.assertEqual(len(expected), 1)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.home.parent)
        self.assertEqual(alerts.missed_schedules(Path(self.home.name)), expected)


if __name__ == '__main__':
    unittest.main()
