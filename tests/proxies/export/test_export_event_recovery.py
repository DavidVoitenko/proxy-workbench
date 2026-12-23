"""Webhook outages, restarts and damaged journals with a managed clock and a loopback receiver."""
from contextlib import closing, redirect_stderr, redirect_stdout
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import events, service as exportsvc
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


SECRET = 'SYNTHETIC-RECOVERY-CANARY'
HOUR, DAY = 3600, 86400
FULL = dict(published_at=NOW, scope_candidates=3, checked=3, passed=3, exported=3)
EMPTY = dict(published_at=NOW, scope_candidates=0, checked=0, passed=0, exported=0)


class Clock:
    """Fake time. sleep() advances it and runs actions scheduled up to the new time."""

    def __init__(self, start):
        self.now = float(start)
        self.plan = []

    def time(self):
        return self.now

    def at(self, offset, action):
        self.plan.append((self.start + offset, action))
        self.plan.sort(key=lambda item: item[0])

    def sleep(self, seconds):
        self.now += seconds
        while self.plan and self.plan[0][0] <= self.now:
            self.plan.pop(0)[1]()


class Receiver:
    """A synthetic n8n-like webhook that charges once per Idempotency-Key."""

    def __init__(self, clock):
        self.clock = clock
        self.mode = 'up'
        self.posts = []       # (time, key, mode, body)
        self.charged = {}     # key -> body, a downstream side effect
        self.acknowledged = set()
        self.repeats = []     # keys posted again after a 2xx reached the sender
        self.retry_after = '7200'

    def handle(self, handler):
        body = json.loads(handler.rfile.read(int(handler.headers['Content-Length'])))
        key = handler.headers['Idempotency-Key']
        mode = self.mode
        self.posts.append((self.clock.now, key, mode, body))
        if key in self.acknowledged:
            self.repeats.append(key)
        if mode in ('up', 'charge_then_drop'):
            # Dedupe before the side effect, as the documentation asks.
            self.charged.setdefault(key, body)
        if mode in ('drop', 'charge_then_drop'):
            if mode == 'charge_then_drop':
                self.mode = 'up'
            handler.close_connection = True
            return
        code = {'up': 204, '503': 503, '429': 429}[mode]
        if mode == '429':
            self.mode = 'up'
        handler.send_response(code)
        if code == 429:
            handler.send_header('Retry-After', self.retry_after)
        handler.send_header('X-Private', SECRET)
        handler.end_headers()
        if code == 204:
            self.acknowledged.add(key)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.journal = self.home / events.JOURNAL
        self.clock = Clock(1_900_000_000)
        self.clock.start = self.clock.now
        self.enterContext(patch.object(events, 'time', SimpleNamespace(time=self.clock.time, sleep=self.clock.sleep)))
        self.receiver = receiver = Receiver(self.clock)

        class Webhook(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(handler):
                receiver.handle(handler)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Webhook)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}/webhook/{SECRET}?sig={SECRET}'
        self.enterContext(patch.dict(os.environ, {events.WEBHOOK_ENV:self.url,
                                                 'HTTP_PROXY':'http://no-proxy.invalid:80', 'NO_PROXY':''}))
        self.output = []

    def publish(self, *, empty=False):
        artifact = exportsvc.write_snapshot(
            self.root, [] if empty else rows(), scope=scope(), kind='published', now=NOW,
            options=exportsvc.ExportOptions(published_at=NOW, readonly=False),
            extra=dict(targets=[dict(url=f'https://private.invalid/{SECRET}')], private=SECRET))
        exportsvc.publish(artifact, self.root, confirm=True)
        return hashlib.sha256(artifact.generation.encode()).hexdigest()

    def run_cli(self, *options):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            code = events.main(['--data', str(self.home), *options])
        raw = log.getvalue()
        for marker in (SECRET, 'private.invalid', str(self.home), 'http://', '127.0.0.1', '.generation-'):
            self.assertNotIn(marker, raw)
        lines = [json.loads(line) for line in raw.splitlines()]
        self.output.extend(lines)
        return code, lines

    def status(self, *options, code=0):
        actual, lines = self.run_cli('--status', *options)
        self.assertEqual(actual, code, lines)
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_seven_day_outages_restarts_and_rate_limits_keep_receipts_and_bound_retries(self):
        clock, receiver, keys, checks = self.clock, self.receiver, {}, {}
        self.enterContext(patch.object(events, 'POLL_SECONDS', 300))

        def publish(name, empty=False):
            return lambda: keys.__setitem__(name, self.publish(empty=empty))

        def mode(value):
            return lambda: setattr(receiver, 'mode', value)

        def restart():
            raise KeyboardInterrupt

        def finish():
            checks['finished'] = True
            raise KeyboardInterrupt

        def snapshot(name):
            def take():
                checks[name] = (self.status(), clock.now)
            return take

        keys['A'] = self.publish()                          # delivered immediately
        clock.at(1 * HOUR, mode('drop'))                    # receiver process dies
        clock.at(2 * HOUR, publish('B', empty=True))        # first publication during the outage
        clock.at(5 * HOUR, mode('503'))                     # receiver answers but fails
        clock.at(6 * HOUR, publish('C', empty=True))        # supersedes undelivered B
        clock.at(10 * HOUR, restart)                        # sender restarts during the outage
        clock.at(10 * HOUR + 1, snapshot('outage'))
        clock.at(DAY, mode('charge_then_drop'))             # accepted, but the sender sees a failure
        clock.at(2 * DAY, lambda: (setattr(receiver, 'mode', '429'), keys.__setitem__('D', self.publish())))
        clock.at(2 * DAY + 30 * 60, restart)                # restart inside Retry-After
        for day in range(3, 7):
            clock.at(day * DAY + 6 * HOUR, mode('503'))
            clock.at(day * DAY + 7 * HOUR, publish(f'E{day}', empty=day % 2 == 0))
            clock.at(day * DAY + 9 * HOUR, mode('up'))
        clock.at(7 * DAY, finish)

        restarts = 0
        while not checks.get('finished'):
            code, _ = self.run_cli('--send')
            self.assertEqual(code, 130)
            restarts += 1
        self.assertEqual(restarts, 3)

        posts = receiver.posts
        by_key = {}
        for at, key, mode_, body in posts:
            by_key.setdefault(key, []).append(at)
        # No POST ever repeats a key the sender saw acknowledged.
        self.assertEqual(receiver.repeats, [])

        # Exactly one downstream effect per delivered publication, B never sent.
        expected = ['A', 'C', 'D', 'E3', 'E4', 'E5', 'E6']
        self.assertEqual(set(receiver.charged), {keys[name] for name in expected})
        self.assertNotIn(keys['B'], receiver.charged)
        self.assertEqual(receiver.charged[keys['A']], FULL)
        self.assertEqual(receiver.charged[keys['C']], EMPTY)
        self.assertEqual(receiver.acknowledged, set(receiver.charged))

        # During the outage the last confirmed summary is still A, and backoff is visible.
        report, _ = checks['outage']
        self.assertEqual(report['journal'], 'ok')
        self.assertEqual(report['confirmed']['event_id'], keys['A'])
        self.assertEqual(report['confirmed']['summary'], FULL)
        self.assertGreater(report['backoff']['failures'], 3)
        self.assertGreater(report['backoff']['retry_at'], self.clock.start + 10 * HOUR)
        self.assertIn('superseded', {row['result'] for row in report['outcomes']})

        # Outage cycles follow the backoff schedule, including across the restart.
        failures = sorted(at for at, key, mode_, _ in posts if self.clock.start + HOUR <= at < self.clock.start + DAY)
        cycles = [failures[0]]
        for at in failures[1:]:
            if at - cycles[-1] > 10:
                cycles.append(at)
        self.assertLessEqual(len(failures), 3 * len(cycles))
        self.assertLess(len(cycles), 30)
        for number, (before, after) in enumerate(zip(cycles, cycles[1:]), 1):
            delay = min(events.BACKOFF_BASE * 2 ** (number - 1), events.BACKOFF_MAX)
            self.assertGreaterEqual(after - before, delay)
            self.assertLessEqual(after - before, delay + events.POLL_SECONDS + 10)
        # The receiver came back at DAY; delivery resumed within the hourly cap.
        recovered = min(at for at, key, mode_, _ in posts if mode_ == 'charge_then_drop')
        self.assertLessEqual(recovered - (self.clock.start + DAY), events.BACKOFF_MAX + events.POLL_SECONDS)
        self.assertEqual(len(by_key[keys['C']]), len(set(by_key[keys['C']])))

        # 429 Retry-After (two hours) survived the restart: no early second request.
        d_posts = by_key[keys['D']]
        self.assertEqual(len(d_posts), 2)
        self.assertGreaterEqual(d_posts[1] - d_posts[0], 7200)

        for day in range(3, 7):
            # Each daily publication failed during a short outage and was delivered after it.
            self.assertGreater(len(by_key[keys[f'E{day}']]), 3)
            self.assertGreaterEqual(max(by_key[keys[f'E{day}']]), self.clock.start + day * DAY + 9 * HOUR)
        final = self.status('--limit', '500')
        self.assertEqual(final['confirmed']['event_id'], keys['E6'])
        self.assertEqual(final['confirmed']['summary'], EMPTY)
        self.assertIsNone(final['backoff'])
        self.assertLessEqual(len(final['outcomes']), events.OUTCOME_LIMIT)
        for row in final['outcomes']:
            self.assertEqual(set(row), {'at', 'event_id', 'result', 'status', 'attempt', 'retry_at'})
        self.assertIn('backoff', {line['result'] for line in self.output})
        self.assertNotIn(SECRET.encode(), self.journal.read_bytes())
        self.assertNotIn(b'127.0.0.1', self.journal.read_bytes())

    def test_legacy_journal_migrates_without_resending_and_keeps_last_receipt(self):
        key = self.publish()
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute('''CREATE TABLE delivery(
                event_id TEXT PRIMARY KEY, published_at REAL, attempted_at INTEGER,
                attempt INTEGER, http_status INTEGER, delivered_at INTEGER)''')
            db.execute('INSERT INTO delivery VALUES(?,?,?,?,?,?)', ('0' * 64, NOW, 5, 3, 500, None))
            db.execute('INSERT INTO delivery VALUES(?,?,?,?,?,?)', (key, NOW, 10, 1, 204, 10))
        legacy = self.status()
        self.assertEqual(legacy['journal'], 'legacy')
        self.assertEqual(legacy['confirmed']['event_id'], key)
        self.assertEqual(self.run_cli('--send', '--once'), (0, [dict(result='already_delivered')]))
        self.assertEqual(self.receiver.posts, [])
        report = self.status()
        self.assertEqual(report['journal'], 'ok')
        self.assertEqual(report['confirmed'], dict(event_id=key, delivered_at=10, status=204,
                                                   published_at=NOW, summary=None))
        with closing(sqlite3.connect(self.journal)) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], events.SCHEMA)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM delivery').fetchone()[0], 2)

    def test_damaged_or_newer_journal_fails_closed_without_sending_or_rewriting(self):
        self.publish()
        cases = {'garbage': None, 'schema': '''CREATE TABLE delivery(event_id TEXT, at INTEGER)''',
                 'newer': 'PRAGMA user_version = 99'}
        for name, statement in cases.items():
            with self.subTest(name):
                self.journal.unlink(missing_ok=True)
                if statement is None:
                    self.journal.write_bytes(b'not a database ' * 512)
                else:
                    with closing(sqlite3.connect(self.journal)) as db:
                        db.execute(statement)
                before = self.journal.read_bytes()
                expected = 'journal_unsupported' if name == 'newer' else 'journal_corrupt'
                self.assertEqual(self.run_cli('--send', '--once'), (2, [dict(result=expected)]))
                self.assertEqual(self.status(code=2), dict(result='status', journal=expected))
                self.assertEqual(self.journal.read_bytes(), before)
        self.assertEqual(self.receiver.posts, [])

    def test_damaged_rows_are_repaired_or_reported_not_fatal(self):
        key = self.publish()
        self.assertEqual(self.run_cli('--send', '--once')[0], 0)
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("UPDATE confirmed SET event = '{broken'")
            db.execute('INSERT OR REPLACE INTO backoff VALUES(1, 4, ?, 503)', (10**12,))
        report = self.status()
        self.assertEqual(report['confirmed']['event_id'], key)
        self.assertIsNone(report['confirmed']['summary'])
        self.assertTrue(report['confirmed']['summary_damaged'])
        # A far-future retry time (clock skew or tampering) is capped at one day.
        self.assertEqual(report['backoff']['retry_at'], int(self.clock.now) + events.RETRY_AFTER_MAX)

        self.publish(empty=True)
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("INSERT OR REPLACE INTO backoff VALUES(1, 'x', 'y', NULL)")
        self.clock.at(events.POLL_SECONDS * 2, lambda: (_ for _ in ()).throw(KeyboardInterrupt))
        self.assertEqual(self.run_cli('--send')[0], 130)
        self.assertEqual([body['exported'] for _, _, _, body in self.receiver.posts], [3, 0])
        self.assertEqual(self.status()['confirmed']['summary'], EMPTY)

    def test_outcome_log_is_bounded_and_status_is_read_only(self):
        report = self.status()
        self.assertEqual(report, dict(result='status', journal='missing', confirmed=None, backoff=None, outcomes=[]))
        self.assertFalse(self.journal.exists())
        self.enterContext(patch.object(events, 'OUTCOME_LIMIT', 5))
        self.receiver.mode = '503'
        self.publish()
        for _ in range(3):
            self.assertEqual(self.run_cli('--send', '--once')[0], 1)
        with closing(sqlite3.connect(self.journal)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM outcome').fetchone()[0], 5)
        before = self.journal.read_bytes()
        with patch.dict(os.environ, {events.WEBHOOK_ENV:''}):
            report = self.status('--limit', '3')
        self.assertEqual(self.journal.read_bytes(), before)
        self.assertEqual([row['result'] for row in report['outcomes']], ['retry', 'retry', 'delivery_failed'])
        self.assertEqual(report['outcomes'][-1]['status'], 503)
        self.assertEqual(report['backoff']['failures'], 3)
        self.assertEqual(report['backoff']['last_status'], 503)
        self.assertIsNone(report['confirmed'])
        error = io.StringIO()
        for bad in (['--status', '--send'], ['--status', '--limit', '501']):
            with self.subTest(bad), redirect_stderr(error), self.assertRaises(SystemExit) as exc:
                events.main(['--data', str(self.home), *bad])
            self.assertEqual(exc.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
