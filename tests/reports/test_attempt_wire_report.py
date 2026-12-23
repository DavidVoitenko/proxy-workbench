"""Saved walkthroughs from the regular HTTPX transport over an in-memory stream."""
import asyncio
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpcore
from httpcore._backends.auto import AutoBackend

from proxy_workbench.reports import attempt_report, check_explanation as ce
from proxy_workbench.proxies.checks import engine as proxytool, wire_report
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import row, sample


class AttemptWireReport(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def measure(self, connect, reply=None):
        target = dict(url='https://service.invalid/fixture', method='GET', statuses=[503], sha256='0' * 64)
        config = proxytool.validate_targets([target], SimpleNamespace(attempts=1, timeout=1, max_bytes=1024))
        stream = AsyncMock(spec=httpcore.AsyncNetworkStream)
        stream.get_extra_info.return_value = None
        stream.start_tls.return_value = stream
        stream.read.side_effect = [f'HTTP/1.1 {connect} private-marker\r\n\r\n'.encode(), reply]
        with patch.object(AutoBackend, 'connect_tcp', return_value=stream) as dial:
            result = asyncio.run(proxytool.request_once('http://192.0.2.1:8080', target, config, proxytool.Rate(0)))
        dial.assert_awaited_once()
        self.assertEqual(stream.read.await_count, 1 if reply is None else 2)
        self.assertEqual(result['wire'], dict(connect=True, status=connect, version='HTTP/1.1'))
        self.assertNotIn('private-marker', json.dumps(result))
        return dict(result, target=0, attempt=1)

    def verify_views(self, result, kind, status, proxy_status, sent):
        private = wire_report.private_sample(result, 'http', 'https')
        self.assertEqual(wire_report.private_sample(private, 'http', 'https'), private)
        for record in (result, private):
            saved = ce.parse_report(json.dumps(row([record])).encode())
            summary = ce.attempt_summary(saved, 1)
            lesson, = attempt_report._lesson(saved, {}, 1)['attempts']
            explanation = ce.explain(saved, include_evidence=True)
            attempt, = explanation['attempts']
            trace, = explanation['evidence_report']['stage_trace']['attempts']
            for view in (summary, lesson, attempt):
                self.assertEqual((view['kind'], view['status'], view['proxy_status']),
                                 (kind, status, proxy_status))
                self.assertEqual([s['status'] for s in view['stages']], [s['status'] for s in trace['stages']])
            self.assertEqual(lesson['sent'], sent)
            self.assertEqual(lesson['handshake']['proxy_status'], proxy_status)
            self.assertEqual(lesson['conflict'], kind == 'other')
            if kind != 'other':
                self.assertEqual(lesson['wire'], result['wire'])
                self.assertEqual(trace['handshake']['observed'], result['wire'])
                self.assertEqual(lesson['stages'][2]['provenance'], 'recorded_mark')
            self.assertNotIn('private-marker', json.dumps([lesson, explanation]))

    def test_accepted_503_then_failed_digest_rule(self):
        result = self.measure(200, b'HTTP/1.1 503 private-marker\r\nContent-Length: 4\r\n\r\ntest')
        self.assertNotIn('proxy_status', result)
        self.assertEqual((result['error'], result['reference']), ('HASH_MISMATCH', 'mismatch'))
        self.verify_views(result, 'format', 503, 200, 'sentHeaders')
        summary = ce.attempt_summary(row([result]), 1)
        self.assertEqual((summary['integrity'], summary['verdict']), ('hash_mismatch', 'negative'))
        self.assertEqual([s['status'] for s in summary['stages'][4:]], ['passed', 'passed', 'failed'])

    def test_legacy_hash_error_does_not_confirm_a_digest_or_hide_a_conflict(self):
        for status in (502, 503, 504):
            legacy = sample(status=status, error='HASH_MISMATCH', reference='mismatch')
            summary = ce.attempt_summary(row([legacy]), 1)
            self.assertEqual((summary['integrity'], summary['kind']), ('unverified', 'format'))
            for change in (dict(reference='matched'), dict(error_stage='target'), dict(budget_limited=True)):
                with self.subTest(status=status, change=change):
                    summary = ce.attempt_summary(row([dict(legacy, **change)]), 1)
                    self.assertEqual((summary['integrity'], summary['kind']), ('unverified', 'other'))

    def test_accepted_connect_then_no_site_reply(self):
        result = self.measure(200, httpcore.ReadTimeout('private-marker'))
        self.assertNotIn('proxy_status', result)
        self.verify_views(result, 'timeout', None, 200, 'sentHeaders')

    def test_refused_connect_does_not_count_as_a_site_response(self):
        for status in (302, 503):
            with self.subTest(status=status):
                result = self.measure(status)
                self.assertEqual(result.get('proxy_status'), status if status == 503 else None)
                self.verify_views(result, 'proxy_rejected', None, status, 'sendStopped')

    def test_conflicting_proxy_replies_do_not_establish_a_tunnel(self):
        for fields in (dict(proxy_status=504), dict(proxy_status=200), dict(headers_sent=True, method='GET')):
            with self.subTest(fields=fields):
                record = sample(wire=dict(connect=True, status=503), **fields)
                self.verify_views(record, 'other', None, None, 'sendUnknown')
