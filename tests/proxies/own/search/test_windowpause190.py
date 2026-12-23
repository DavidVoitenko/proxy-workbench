"""Private direct failures through service-evidence and Desktop, with in-memory streams only."""
import asyncio
from functools import partial
import json
import socket
import ssl
import threading
import time
from unittest.mock import AsyncMock, patch

import httpcore
import httpx
from httpcore._backends.auto import AutoBackend

from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.own.search import service_control as control
from proxy_workbench.proxies.health.history import _lookup
from tests.proxies.own.search import test_desktop_private_control184 as direct
from tests.proxies.health import test_digest_desktop165 as desktop
from tests.integrations import test_health_digest164 as cli
from tests.proxies.health.test_control179 import IP
from tests.desktop.updates.test_inspection_browser import chrome


class DirectFailureStage(direct._Private):
    digest = cli._Digest.digest

    def setUp(self):
        super().setUp()
        # Exercise HTTPX, httpcore and their actual trace events above a fake socket.
        self.transport.stop()
        self.connect = self.enterContext(patch.object(AutoBackend, 'connect_tcp'))

    def preview(self):
        self.key = self.seed(lambda i, s: httpx.ConnectTimeout('PRIVATE') if (i, s) == (2, 2) else 200)
        preview = self.cli(*self.options)
        self.assertEqual((preview['path_result'], preview['path_stage']), ('timeout', 'tcp'))
        self.assertNotIn('direct_stage', preview)
        return preview

    def run_direct(self, stage, outcome='timeout'):
        command = self.approve(self.preview())
        result = self.cli(*command)
        self.assertEqual(result, self.cli(*self.options))
        self.assertEqual((result['direct_result'], result.get('direct_stage')), (outcome, stage))
        self.assertEqual((result['finding'], result['direct_status']), ('no_response', None))
        self.cli(*command, error='control_exists')
        saved = self.store.checkpoint(self.key, control._NAME)['state']
        self.assertEqual(saved.get('direct_stage'), stage)
        for marker in ('PRIVATE', IP, self.url, 'invalid', 'ConnectTimeout', self.key, self.group):
            self.assertNotIn(marker, json.dumps([result, saved]))
        return result

    def test_dns_errors_and_deadline_stop_before_tcp(self):
        self.lookup.side_effect = _lookup
        for error, outcome in ((socket.gaierror('PRIVATE timeout'), 'no_response'),
                               (TimeoutError('PRIVATE'), 'timeout')):
            with patch.object(socket, 'getaddrinfo', side_effect=error) as resolver:
                self.run_direct('dns', outcome)
                resolver.assert_called_once_with('owner2.invalid.', 443, type=socket.SOCK_STREAM,
                                                 proto=socket.IPPROTO_TCP)
        self.connect.assert_not_awaited()
        self.assertEqual(self.lookup.call_count, 2)
        group, = self.digest(self.key)['services'][1]['history']['direct_checks']
        self.assertEqual([(o['direct_result'], o['direct_stage']) for o in group['outcomes']],
                         [('no_response', 'dns'), ('timeout', 'dns')])

    def test_resolver_exceeding_wait_budget_never_dispatches_a_late_get(self):
        self.lookup.side_effect = _lookup
        release, finished = threading.Event(), threading.Event()

        def wait(*args, **kwargs):
            release.wait(5)
            finished.set()
            return self.lookup.return_value

        limits = partial(diagnostics.ControlLimits, connect_timeout_s=.1)
        with (patch.object(socket, 'getaddrinfo', side_effect=wait) as resolver,
              patch.object(diagnostics, 'ControlLimits', limits)):
            try:
                self.run_direct('dns')
                self.assertFalse(finished.is_set())
            finally:
                release.set()
            self.assertTrue(finished.wait(2))
            resolver.assert_called_once()
        self.connect.assert_not_awaited()

    def test_certificate_already_encodes_tls_without_changing_the_v1_record(self):
        stream = self.connect.return_value = httpcore.AsyncMockStream([])
        stream.start_tls = AsyncMock(side_effect=ssl.SSLCertVerificationError('PRIVATE'))
        result = self.cli(*self.approve(self.preview()))
        self.assertEqual((result['direct_result'], result['direct_stage']), ('certificate_verification', 'tls'))
        self.assertNotIn('direct_stage', self.store.checkpoint(self.key, control._NAME)['state'])
        self.assertEqual(self.digest(self.key)['private_comparison'], result)

    def test_real_transport_stages_and_legacy_gap_stay_distinct_in_history(self):
        self.connect.side_effect = httpcore.ConnectTimeout('PRIVATE')
        self.run_direct('tcp')
        self.connect.side_effect = None
        for method, error, stage in [('start_tls', httpcore.ConnectTimeout, 'tls'),
                                     ('write', httpcore.WriteTimeout, 'send'),
                                     ('read', httpcore.ReadTimeout, 'headers'),
                                     ('start_tls', httpcore.ConnectTimeout, 'tls')]:
            stream = self.connect.return_value = httpcore.AsyncMockStream([])
            with patch.object(stream, method, side_effect=error('PRIVATE')):
                self.run_direct(stage)
        # A v1 timeout from an older client has no phase, even on an identical proxy failure.
        preview = self.preview()
        at = time.time()
        record = dict(service=2, started=at, finished=at, status=None, direct_result='timeout')
        record['binding'] = jobrunner._sample_profile_digest([preview['comparison_sha256'], record])
        self.conn.execute('INSERT INTO checkpoint(job_id,name,at,state_json) VALUES(?,?,?,?)',
                          (self.key, control._NAME, at, json.dumps(record)))
        self.conn.commit()
        self.assertNotIn('direct_stage', self.cli(*self.options))
        report = self.digest(self.key)
        self.assertEqual(report['finding'], 'timeout')
        self.assertFalse(report['history']['direct_confirmed'])
        group, = report['services'][1]['history']['direct_checks']
        self.assertEqual((group['stage'], group['jobs']), ('tcp', 6))
        self.assertEqual([(o.get('direct_stage'), o['count'], o['jobs']) for o in group['outcomes']],
                         [('tcp', 1, [1]), ('tls', 2, [2, 5]), ('send', 1, [3]),
                          ('headers', 1, [4]), (None, 1, [6])])
        self.assertEqual(self.lookup.call_count, 5)
        self.assertEqual(self.connect.await_count, 5)

    def test_http_deadline_and_non_timeout_disconnect(self):
        stream = self.connect.return_value = httpcore.AsyncMockStream([])
        # Connection closed before a response. No timeout or HTTP code can be inferred.
        self.run_direct('headers', 'no_response')
        # Leave room for event-loop, client and DNS setup on loaded CI runners
        # so the deadline cancels the stalled read instead of firing pre-stage.
        limits = partial(diagnostics.ControlLimits, per_check_timeout_s=2.0)
        stream = self.connect.return_value = httpcore.AsyncMockStream([])

        async def stall(*args, **kwargs):
            await asyncio.sleep(10)

        with (patch.object(diagnostics, 'ControlLimits', limits),
              patch.object(stream, 'read', side_effect=stall) as read):
            self.run_direct('headers')
            read.assert_awaited_once()
        self.assertEqual(self.connect.await_count, 2)

    def test_no_guess_from_exception_text_or_ambiguous_connect_timeout(self):
        with patch.object(httpx.AsyncHTTPTransport, 'handle_async_request',
                          side_effect=httpx.ConnectTimeout('PRIVATE connection.start_tls.failed')):
            self.run_direct(None)
        self.connect.assert_not_awaited()

    def test_invalid_or_inconsistent_stage_cannot_be_replayed_or_authorize_another_request(self):
        self.connect.side_effect = httpcore.ConnectTimeout('PRIVATE')
        preview = self.preview()
        command = self.approve(preview)
        self.cli(*command)
        saved = self.store.checkpoint(self.key, control._NAME)['state']
        for changes in (dict(direct_stage='tls'), dict(direct_stage='PRIVATE'), dict(direct_stage=None),
                        dict(direct_result='certificate_verification'), dict(direct_stage=['tcp'])):
            record = dict(saved, **changes)
            if changes != dict(direct_stage='tls'):
                record.pop('binding')
                record['binding'] = jobrunner._sample_profile_digest([preview['comparison_sha256'], record])
            self.conn.execute('UPDATE checkpoint SET state_json=? WHERE job_id=? AND name=?',
                              (json.dumps(record), self.key, control._NAME))
            self.conn.commit()
            self.cli(*self.options, error='control_changed')
            self.assertEqual(self.digest(self.key)['private_comparison'], {'state': 'unavailable'})
            self.cli(*command, error='control_exists')
        self.connect.assert_awaited_once()

    @desktop.browser
    def test_desktop_one_consent_and_offline_history(self):
        from playwright.sync_api import expect

        stream = self.connect.return_value = httpcore.AsyncMockStream([])
        stream.start_tls = AsyncMock(side_effect=httpcore.ConnectTimeout('PRIVATE'))
        self.run_direct('tls')
        stream = self.connect.return_value = httpcore.AsyncMockStream([])
        stream.read = AsyncMock(side_effect=httpcore.ReadTimeout('PRIVATE'))
        self.preview()
        page = chrome(self, 'pools')
        action = page.locator(f'[data-job-digest="{self.key}"]')
        action.click()
        panel = page.locator('#https-digest-dialog')
        current = panel.locator('[data-private-comparison]')
        current.get_by_role('textbox').fill(self.url)
        current.get_by_role('button', name='Preview a direct check').click()
        expect(current.get_by_role('checkbox')).to_have_count(2)
        for box in current.get_by_role('checkbox').all():
            box.check()
        current.get_by_role('button', name='Check directly once').click()
        expect(current).to_contain_text('Connection · Timeout')
        expect(current).to_contain_text('Saved direct check · Waiting for HTTP response headers · Timeout')
        previous = panel.locator('[data-digest-service="2"] [data-direct-checks]')
        expect(previous).to_contain_text('TLS handshake · Timeout × 1 · Jobs · 1')
        expect(previous).to_contain_text('Waiting for HTTP response headers · Timeout × 1 · Jobs · 2')
        page.evaluate("setLang('ru')")
        action.click()
        expect(current).to_contain_text('Ожидание заголовков HTTP-ответа')
        expect(previous).to_contain_text('Согласование TLS')
        for marker in ('workspace.', 'undefined', 'PRIVATE', self.url, IP, self.group):
            self.assertNotIn(marker, panel.inner_text())
        self.assertEqual(self.cli(*self.options)['direct_stage'], 'headers')
        self.assertEqual(self.lookup.call_count, 2)
        self.assertEqual(self.connect.await_count, 2)
