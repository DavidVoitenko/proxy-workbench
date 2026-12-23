"""One real public job and an explicit control, with all network I/O replaced."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.health import history as target_health_history
from tests.proxies.checks import test_health_history171 as native
from tests.support import web_support
from tests.support.offline_guard import offline_network


class SavedControls(unittest.TestCase):
    seed = native.HealthHistory.seed
    cli = native.HealthHistory.cli

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.home / 'PRIVATE.json'
        self.config.write_text(json.dumps({'targets': [dict(url=native.URL, max_body_bytes=512)]}))

    def control(self, status, *options, device=False):
        result = StringIO()
        error = StringIO()
        answer = httpx.Response(status) if status else httpx.ConnectTimeout('PRIVATE')
        with (patch.object(socket, 'getaddrinfo', return_value=[]) as dns,
              patch.object(socket, 'create_connection') as connect,
              patch.object(httpx.HTTPTransport, 'handle_request', side_effect=[answer]) as get,
              redirect_stdout(result), redirect_stderr(error)):
            if device:
                connect.side_effect = TimeoutError('PRIVATE')
            code = __main__.main(['diagnose', 'control', '--json', '--data', str(self.home),
                                  '--config', str(self.config), '--attempts', '2', '--timeout', '2',
                                  '--max-bytes', '1024', '--no-fail-fast', *options])
        self.assertEqual(code, 0, error.getvalue())
        self.assertEqual((dns.call_count, connect.call_count, get.call_count), (1, 1, 1))
        self.assertEqual(json.loads(result.getvalue())['probes'][-1].get('status'), status)

    def report(self):
        before = list(self.conn.iterdump())
        with patch.object(diagnostics, 'check_control', side_effect=AssertionError('replayed control')):
            data = self.cli('--data', self.home, '--item', 1, '--recovery')
        self.assertEqual(before, list(self.conn.iterdump()))
        return data['targets'][0]['service']['windows'][0]

    def test_explicit_control_is_used_by_both_readers_without_export(self):
        key = self.seed(503)
        self.assertEqual(self.report()['cause'], 'unknown')
        self.control(503)
        at, raw = self.conn.execute("SELECT at,state_json FROM checkpoint WHERE job_id=? AND name=?",
                                    (key, target_health_history._CONTROL)).fetchone()
        self.assertGreaterEqual(at, json.loads(raw)['facts']['started'])
        for marker in ('PRIVATE', '.invalid', '://', '192.0.2.', 'example.com', '1.1.1.1', 'job-'):
            self.assertNotIn(marker, raw)
        self.assertEqual(self.report()['cause'], 'target')
        measurement = self.cli('--data', self.home)['measurements'][0][0]
        self.assertEqual((measurement['control'], measurement['attribution']), ('http_503', 'target'))
        web = web_support.ServerFixture(self.home)
        self.addCleanup(web.close)
        response = web.client.post('/api/results/local-failures', json=dict(job_id=key, item=1, recovery=True))
        self.assertEqual(response.status_code, 200, response.text)
        window = response.json()['targets'][0]['windows'][0]
        self.assertEqual((window['cause'], window['service_event']), ('target', 'incident'))
        for marker in ('PRIVATE', '.invalid', '192.0.2.', '1.1.1.1', str(at), 'job-'):
            self.assertNotIn(marker, response.text)

    def test_network_mode_ttl_and_binding(self):
        self.seed(503)
        self.control(503, '--profile-revision', '2')
        self.control(503, '--profile-id', 'another-profile')
        self.assertEqual(self.report()['cause'], 'unknown')
        self.control(503)
        self.assertEqual(self.report()['cause'], 'target')
        row = json.loads(self.conn.execute('SELECT verdict FROM observations').fetchone()[0])
        for change in (dict(network_id='other'), dict(mode='custom'), dict(valid_until=row['checked_at']),
                       dict(valid_until=None)):
            self.conn.execute("UPDATE observations SET verdict=?", (json.dumps(dict(row, **change)),))
            self.conn.commit()
            self.assertEqual(self.report()['cause'], 'unknown')
        self.conn.execute("UPDATE observations SET verdict=?", (json.dumps(row),))
        self.conn.execute("UPDATE checkpoint SET at=at-1 WHERE name=?", (target_health_history._CONTROL,))
        self.conn.commit()
        self.assertEqual(self.report()['cause'], 'unknown')

    def test_no_overwriting_a_conflicting_control(self):
        self.seed(503)
        self.control(503)
        self.control(200)
        self.assertEqual(self.report()['cause'], 'unknown')

    def failed_path(self):
        with patch.object(httpx.MockTransport, 'handle_async_request', side_effect=httpx.ConnectTimeout('PRIVATE')):
            self.seed(200)

    def test_connection_failure_with_successful_direct_get(self):
        self.failed_path()
        self.control(200)
        self.assertEqual(self.report()['cause'], 'path')

    def test_device_failure_with_no_http_response(self):
        self.failed_path()
        self.control(None, device=True)
        self.assertEqual(self.report()['cause'], 'device_network')
