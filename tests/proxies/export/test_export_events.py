"""Publications and real loopback POSTs, with no external DNS or HTTP."""
from contextlib import closing, redirect_stderr, redirect_stdout
import hashlib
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
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import events, service as exportsvc
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


SECRET = 'SYNTHETIC-WEBHOOK-CANARY'
EXPECTED = dict(published_at=NOW, scope_candidates=3, checked=3, passed=3, exported=3)


class ExportEventsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.calls = []
        self.codes = []
        self.waits = []
        self.enterContext(patch.object(events, 'time', SimpleNamespace(time=time.time, sleep=self.waits.append)))

        class Webhook(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(handler):
                body = handler.rfile.read(int(handler.headers['Content-Length']))
                self.calls.append((handler.path, dict(handler.headers), json.loads(body)))
                code = self.codes.pop(0) if self.codes else 204
                if code == 0:
                    handler.close_connection = True
                    return
                handler.send_response(code, SECRET)
                if code == 307:
                    handler.send_header('Location', self.url.replace('webhook', 'redirected'))
                handler.send_header('X-Private', SECRET)
                handler.end_headers()

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Webhook)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}/webhook/{SECRET}?sig={SECRET}'
        self.enterContext(patch.dict(os.environ, {events.WEBHOOK_ENV:self.url,
                                                 'HTTP_PROXY':'http://no-proxy.invalid:80', 'NO_PROXY':''}))

    def publish(self, *, kind='published', switch=True, run=None, empty=False):
        artifact = exportsvc.write_snapshot(
            self.root, [] if empty else rows(), scope=scope(), kind=kind, now=NOW, run_state=run,
            options=exportsvc.ExportOptions(published_at=NOW, readonly=False),
            extra=dict(targets=[dict(url=f'https://private.invalid/{SECRET}')], private=SECRET))
        if switch:
            pointer = exportsvc.DIAGNOSTIC_POINTER_NAME if kind == 'diagnostic' else exportsvc.POINTER_NAME
            exportsvc.publish(artifact, self.root, confirm=True, pointer_name=pointer)
        return artifact

    def cli(self, *options, status=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = events.main(['--data', str(self.home), '--once', *options])
        raw = log.getvalue()
        self.assertEqual(actual, status, raw)
        for marker in (SECRET, 'private.invalid', '203.0.113.', str(self.home), 'http://', '.generation-'):
            self.assertNotIn(marker, raw)
        return [json.loads(line) for line in raw.splitlines()]

    def test_module_preview_is_read_only_even_with_environment_configured(self):
        self.publish()
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.export_events',
                                 '--data', str(self.home), '--once'], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(result='preview', event=EXPECTED))
        self.assertEqual(result.stderr, b'')
        self.assertEqual(self.calls, [])
        self.assertEqual(list(self.home.iterdir()), [self.root])

    def test_only_active_generation_is_sent_and_duplicate_receipts_survive_restart(self):
        first = self.publish()
        self.publish(kind='diagnostic')
        self.publish(switch=False)
        (self.root / 'status.json').write_text(SECRET)
        self.assertEqual(self.cli('--send')[0]['result'], 'delivered')
        self.assertEqual(self.cli('--send')[0]['result'], 'already_delivered')
        second = self.publish()
        self.cli('--send')
        exportsvc.publish(first, self.root, confirm=True)
        self.assertEqual(self.cli('--send')[0]['result'], 'already_delivered')
        self.assertEqual(len(self.calls), 2)
        for (target, headers, event), artifact in zip(self.calls, [first, second]):
            self.assertEqual(target, self.url.split(str(self.server.server_port), 1)[1])
            self.assertEqual(event, EXPECTED)
            self.assertEqual(headers['Idempotency-Key'], hashlib.sha256(artifact.generation.encode()).hexdigest())
            self.assertEqual(headers['Content-Type'], 'application/json')
            self.assertNotIn('Authorization', headers)
        journal = self.home / events.JOURNAL
        with closing(sqlite3.connect(journal)) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(delivered_at) FROM delivery').fetchone()[0], 2)
        self.assertNotIn(SECRET.encode(), journal.read_bytes())

    def test_stopped_or_unpublished_export_is_skipped_but_goal_and_empty_publications_count(self):
        self.publish(switch=False)
        self.assertEqual(self.cli('--send')[0]['result'], 'no_publication')
        self.publish(run=dict(state='partial', stop_reason='stopped', checked=3, scope_candidates=5))
        self.assertEqual(self.cli('--send')[0]['result'], 'incomplete')
        self.publish(run=dict(state='partial', stop_reason='want_reached', checked=3, scope_candidates=5))
        self.cli('--send')
        self.publish(empty=True)
        self.cli('--send')
        self.assertEqual([body['exported'] for _, _, body in self.calls], [3, 0])
        self.assertEqual(self.calls[0][2]['scope_candidates'], 5)

    def test_tampering_mixed_snapshot_and_path_escape_are_refused(self):
        artifact = self.publish()
        file = artifact.directory / 'proxies.txt'
        file.write_bytes(b'X' * file.stat().st_size)
        self.cli('--send', status=2)
        pointer = self.root / exportsvc.POINTER_NAME
        data = json.loads(pointer.read_bytes())
        for bad in (dict(data, generation='../outside'), dict(data, kind='diagnostic'),
                    dict(data, published_at=NOW + 1), dict(data, manifest={})):
            pointer.write_text(json.dumps(bad))
            self.cli('--send', status=2)
        self.assertEqual(self.calls, [])

    def test_endpoint_must_be_an_exact_numeric_loopback_http_url(self):
        self.publish()
        for value in ('', 'http://localhost:5678/webhook', 'http://127.1:5678/x',
                      'http://127.0.0.2:5678/x', 'http://127.0.0.1:5678@external.invalid/x',
                      'http://127.0.0.1:5678//external.invalid', 'http://127.0.0.1:5678/x#fragment',
                      'http://127.0.0.1:65536/x', 'https://127.0.0.1:5678/x',
                      'http://127.0.0.1:5678/%0d%0aHeader', 'http://127.0.0.1:5678/\npath'):
            with self.subTest(value=value), patch.dict(os.environ, {events.WEBHOOK_ENV:value}):
                self.assertEqual(self.cli('--send', status=2), [dict(result='invalid_webhook')])
        self.assertFalse((self.home / events.JOURNAL).exists())
        self.assertEqual(self.calls, [])

    def test_redirects_and_rate_limits_never_trigger_a_second_request(self):
        for code in (307, 429, 401):
            self.publish()
            self.codes = [code]
            self.assertEqual(self.cli('--send', status=1)[0]['status'], code)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.waits, [])

    def test_retries_share_an_id_and_failed_delivery_is_not_a_success_receipt(self):
        self.publish()
        self.codes = [503, 502, 500]
        run = self.cli('--send', status=1)
        self.assertEqual([row['result'] for row in run], ['retry', 'retry', 'delivery_failed'])
        self.assertEqual(self.waits, [1, 2])
        self.assertEqual(self.cli('--send')[0]['result'], 'delivered')
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(len({headers['Idempotency-Key'] for _, headers, _ in self.calls}), 1)

    def test_waiting_retry_does_not_post_a_superseded_generation(self):
        self.publish()
        self.codes = [500]
        events.time.sleep = lambda seconds: self.publish(empty=True)
        self.assertEqual(self.cli('--send')[-1]['result'], 'superseded')
        self.cli('--send')
        self.assertEqual([data['exported'] for _, _, data in self.calls], [3, 0])

    def test_watch_detects_changes_and_never_rereads_unchanged_files(self):
        self.publish()
        def tick(delay):
            self.waits.append(delay)
            if len(self.waits) == 2:
                self.publish(empty=True)
            if len(self.waits) == 3:
                raise KeyboardInterrupt

        events.time.sleep = tick
        with patch.object(events, '_event', wraps=events._event) as verify, redirect_stdout(io.StringIO()):
            self.assertEqual(events.main(['--data', str(self.home), '--send']), 130)
        self.assertEqual(verify.call_count, 2)
        self.assertEqual(self.waits, [events.POLL_SECONDS] * 3)
        self.assertEqual([body['exported'] for _, _, body in self.calls], [3, 0])

    def test_disconnected_peer_and_accidental_url_option_do_not_echo_the_secret(self):
        self.publish()
        self.codes = [0, 204]
        run = self.cli('--send')
        self.assertEqual(run, [dict(result='retry', status=0, attempt=1),
                               dict(result='delivered', status=204, attempt=2)])
        error = io.StringIO()
        with redirect_stderr(error), self.assertRaises(SystemExit) as exc:
            events.main(['--data', str(self.home), '--url', self.url])
        self.assertEqual(exc.exception.code, 2)
        self.assertNotIn(SECRET, error.getvalue())

    def test_another_sender_cannot_start_on_the_same_data_folder(self):
        self.publish()
        with exclusive_lock(self.home / events.LOCK):
            self.cli('--send', status=2)
        self.assertEqual(self.calls, [])
