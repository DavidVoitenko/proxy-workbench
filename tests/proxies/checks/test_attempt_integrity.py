"""One saved response comparison, using the normal offline HTTP fixtures."""
import asyncio
import gzip
import hashlib
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import httpx

from proxy_workbench.reports import check_explanation as ce
from proxy_workbench.proxies.health import local_failures
from proxy_workbench.proxies.checks import pipeline, engine as proxytool
from tests.sites import test_integrity_append as fixture
from tests.proxies.health import test_service_result_acceptance as services


BODY, EXTRA, URL = fixture.BODY, fixture.APPENDED, fixture.URL
DIGEST = hashlib.sha256(BODY).hexdigest()


class IntegrityAttempts(unittest.TestCase):
    # This fixture guards sockets and runs request_once through MockTransport.
    setUp = fixture.ReferenceLengthTests.setUp
    client = fixture.ReferenceLengthTests.client
    check = fixture.ReferenceLengthTests.check

    def length(self, response, *, method='GET', exact=True):
        self.replies = iter([response])
        target = dict(url=URL, method=method, max_body_bytes=len(BODY))
        if exact:
            target['min_body_bytes'] = len(BODY)
        config = proxytool.validate_targets([target], SimpleNamespace(attempts=1, timeout=1, max_bytes=1024))
        sample = asyncio.run(proxytool.request_once(fixture.ADDRESS, target, config, proxytool.Rate(0)))
        self.assertNotIn('reference', sample)
        self.assertNotIn('reference_length', sample)
        self.assertNotIn('reference_checks', proxytool._measurement_counts([sample]))
        return sample

    def walk(self, sample, expected):
        before = self.calls
        report = dict(samples=[dict(sample, target=0)], probe_targets=[dict(url=URL, name='fixture-title')])
        explained = ce.explain(report, attempt=1)
        compact = ce.attempt_summary(report, 1)
        item, = explained['attempts']
        for view in (compact, item):
            if expected is None:
                self.assertNotIn('integrity', view)
            else:
                self.assertEqual(view['integrity'], expected)
        for lang in ('ru', 'en'):
            text = ce.render(explained, lang)
            if expected:
                self.assertIn(ce._INTEGRITY_NAMES[expected][int(lang == 'en')], text)
            for raw in (DIGEST, 'fixture.invalid', 'fixture-title', 'first line', 'new line', 'secret-marker'):
                self.assertNotIn(raw, text + json.dumps([explained, compact]))
        self.assertEqual(self.calls, before)
        return compact

    def test_hash_and_length_evidence_stay_distinct_even_with_equal_charged_bytes(self):
        for body, expected in ((BODY, 'matched'), (BODY.upper(), 'hash_mismatch'),
                               (EXTRA, 'longer'), (BODY[:-1], 'shorter')):
            with self.subTest(expected=expected):
                sample = self.check(httpx.Response(200, content=body))
                self.assertEqual(sample['bytes'], min(len(BODY), len(body)))
                self.assertNotIn('exact_length', sample)
                summary = self.walk(sample, expected)
                self.assertNotEqual(summary['owner'], 'proxy')
        self.assertEqual(self.calls, 4)

    def test_exact_length_without_digest_never_claims_content_equality(self):
        for body, expected in ((BODY, 'length_matched'), (BODY.upper(), 'length_matched'),
                               (BODY[:-1], 'shorter'), (EXTRA, 'longer')):
            with self.subTest(expected=expected):
                sample = self.length(httpx.Response(200, content=body))
                self.walk(sample, expected)
        self.assertEqual(self.calls, 4)

    def test_incomplete_encoded_and_unavailable_responses_are_unverified(self):
        partial = fixture.Stream(BODY, b'new line\n')
        examples = [
            httpx.Response(200, headers={'Content-Length': str(len(EXTRA))}, stream=partial),
            httpx.Response(200, headers={'Content-Length': str(len(BODY))}, stream=fixture.Stream(BODY[:-1])),
            httpx.Response(200, headers={'Content-Length': '3'}, stream=fixture.Stream(b'abc', httpx.ReadError('cut'))),
            httpx.Response(200, headers={'Content-Encoding': 'gzip'}, content=gzip.compress(EXTRA)),
            httpx.Response(200, headers={'Transfer-Encoding': 'chunked'}, content=EXTRA),
            httpx.Response(200, headers={'Content-Range': 'bytes 0-2/30'}, content=b'abc'),
            httpx.Response(200, headers=[('Content-Length', '3')] * 2, content=b'abc'),
            httpx.Response(200, stream=fixture.Stream(EXTRA)),
            httpx.Response(503, content=EXTRA),
        ]
        for reply in examples:
            with self.subTest(headers=reply.headers):
                self.walk(self.length(reply), 'unverified')
        self.walk(self.length(httpx.Response(200, content=BODY), method='HEAD'), 'unverified')
        self.assertEqual(partial.reads, 1)
        self.assertEqual(self.calls, len(examples) + 1)

    def test_run_budget_ordinary_body_cap_and_transport_error_are_not_length_evidence(self):
        grant = SimpleNamespace(bytes=5)
        budget = SimpleNamespace(reserve=AsyncMock(return_value=grant), settle=AsyncMock())
        token = pipeline.CURRENT_REQUEST_BUDGET.set(budget)
        try:
            sample = self.length(httpx.Response(200, content=EXTRA))
        finally:
            pipeline.CURRENT_REQUEST_BUDGET.reset(token)
        self.assertTrue(sample['budget_limited'])
        self.walk(sample, 'unverified')
        budget.settle.assert_awaited_once_with(grant, 5)
        self.walk(self.length(httpx.Response(200, content=EXTRA), exact=False), None)
        self.walk(self.length(httpx.Response(200, content=BODY), exact=False), None)
        self.walk(self.check(httpx.Response(200, stream=fixture.Stream(httpx.ReadError('secret-marker')))),
                  'unverified')

    def test_hash_evidence_precedes_json_assertion_and_legacy_mismatch_is_recognized(self):
        failed = dict(ok=False, status=200, error='JSON_ASSERT', outcome='assertion', reference='matched')
        result = self.walk(failed, 'matched')
        self.assertEqual(result['verdict'], 'negative')
        self.walk(dict(ok=False, status=200, error='HASH_MISMATCH'), 'hash_mismatch')

    def test_damaged_or_conflicting_fields_cannot_prove_a_difference(self):
        shorter = dict(ok=False, status=200, error='BODY_TOO_SMALL', reference='unverified',
                       reference_length='shorter')
        for change in (dict(ok=True), dict(status=503), dict(proxy_status=407), dict(budget_limited=True),
                       dict(error_code='HASH_MISMATCH'), dict(reference='matched'), dict(reference='mismatch'),
                       dict(reference_length='longer'), dict(reference_length='secret-marker'),
                       dict(reference_length=['secret-marker']), dict(exact_length='shorter')):
            with self.subTest(change=change):
                self.walk(dict(shorter, **change), 'unverified')
        self.walk(dict(ok=False, reference='mismatch', error='ReadError'), 'unverified')
        self.walk(dict(ok=False, reference='matched', error='HTTP_503', status=503), 'unverified')
        self.walk(dict(ok=False, reference='mismatch', error='HASH_MISMATCH', status=503), 'unverified')

    def test_row_and_target_totals_cannot_supply_another_attempts_result(self):
        samples = [dict(ok=True, target=1, attempt=1, reference='matched'),
                   dict(ok=False, target=0, attempt=1, error='HASH_MISMATCH'),
                   dict(ok=False, target=1, attempt=2, error='BODY_TOO_LARGE'),
                   dict(ok=False, target=0, attempt=2, reference='unverified', error='ReadTimeout')]
        totals = dict(reference_checks={'matched': 2}, reference_length_checks={'longer': 1})
        row = dict(samples=samples, probe_targets=[dict(sha256=DIGEST, **totals), totals], **totals)
        expected = ['matched', 'hash_mismatch', None, 'unverified']
        self.assertEqual([x.get('integrity') for x in ce.explain(row)['attempts']], expected)
        self.assertEqual([ce.attempt_summary(row, n).get('integrity') for n in range(1, 5)], expected)


class StoredIntegrity(unittest.TestCase):
    setUp = services.ServiceResults.setUp
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job

    def test_real_saved_observation_reaches_the_local_reader_and_survives_a_later_check(self):
        self.config['targets'][0].update(min_body_bytes=len(BODY), max_body_bytes=len(BODY))
        self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(self.config), services.PROFILE))
        original = self.run_job(EXTRA)['job_id']
        recent = self.run_job(BODY[:-1])['job_id']
        for key, expected in ((original, 'longer'), (recent, 'shorter')):
            with self.subTest(key=key):
                row, = local_failures.build(self.conn, dict(job_id=key, include_attempts=True))['rows']
                summary = local_failures.explain(self.conn, dict(job_id=key, item=row['item'], attempt=1))
                self.assertEqual(summary['integrity'], expected)
                self.assertNotIn('service.invalid', json.dumps(summary))
        self.assertEqual(len(self.calls), 2)
