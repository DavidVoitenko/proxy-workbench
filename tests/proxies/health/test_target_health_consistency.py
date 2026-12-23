"""Offline consistency, false-confirmation, and pagination checks for target_health."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import summary as health
from tests.support import web_support as ws
from tests.support import workbench_support as fixture
from tests.support.offline_guard import offline_network
from tests.proxies.health.test_target_health_regression import CONFIG, NOW, URL, control, row as series_row


def _sample(target, ok, **extra):
    return dict(target=target, ok=ok, **extra)


def _web_row(index, **fields):
    result = ws.measurement(f'http://item{index:03}.invalid:8080', now=NOW)
    return dict(result, **fields)


class TargetHealthConsistencyTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('live control')))
        self.enterContext(patch.object(proxytool, 'request_once', side_effect=AssertionError('live request')))
        self.enterContext(patch.object(health.time, 'time', return_value=NOW))

    def _run_cli(self, document):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        evidence_file = home / 'PRIVATE-evidence.json'
        evidence_file.write_text(json.dumps(document), encoding='utf-8')
        out, err = io.StringIO(), io.StringIO()
        with (patch('socket.socket', side_effect=AssertionError('socket.socket')),
              patch('socket.getaddrinfo', side_effect=AssertionError('socket.getaddrinfo')),
              redirect_stdout(out), redirect_stderr(err)):
            code = health.main(['--file', str(evidence_file)])
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(err.getvalue(), '')
        text = out.getvalue()
        for secret in ('PRIVATE', str(home), 'http://', 'https://', '.invalid'):
            self.assertNotIn(secret, text)
        return json.loads(text)

    def test_untyped_and_conflicting_metadata_cannot_confirm_a_refusal(self):
        for field in ('error', 'error_code', 'code', 'error_stage', 'stage', 'outcome'):
            for invalid in ([], {'untrusted': 'PRIVATE'}, True):
                with self.subTest(field=field, invalid=invalid):
                    sample = _sample(0, False, status=503, **{field: invalid})
                    result = health.issue(_web_row(0, samples=[sample]), 1, 0, 'issues', 'other')
                    self.assertIsNotNone(result)
                    self.assertEqual(health.attempt_outcomes(dict(samples=[sample]), CONFIG), ['other'])
        for status, outcome in ((403, 'rate_limit'), (429, 'forbidden'), (403, 'proxy_auth')):
            sample = _sample(0, False, status=status, code='HTTP_4XX', outcome=outcome)
            self.assertEqual(health.attempt_outcomes(dict(samples=[sample]), CONFIG), ['other'])

    def test_service_evidence_blocks_false_outage_and_proxy_blame_on_conflicts(self):
        # 429 control with probe code omitted and contradictory TARGET_OUTAGE summary code.
        bad_429_control = control(429).to_dict()
        bad_429_control['code'] = 'TARGET_OUTAGE'
        bad_429_control['probes'][-1]['code'] = None
        doc = dict(
            version=1,
            config=CONFIG,
            row=series_row(dict(status=429), dict(status=429)),
            control=bad_429_control,
            control_at=NOW - 1,
        )
        res = self._run_cli(doc)['measurements'][0][0]
        self.assertEqual((res['finding'], res['control'], res['attribution']),
                         ('rate_limit', 'inconclusive', 'unknown'))

        # Multi-service control whose summary code reports device network failure.
        multi_control = control(200, url=URL + '/other').to_dict()
        multi_control['state'] = 'target_outage'
        multi_control['code'] = 'DEVICE_NETWORK_DOWN'
        multi_control['probes'].append(control(503).to_dict()['probes'][-1])
        multi_control['checked'] = multi_control['limit'] = len(multi_control['probes'])
        doc = dict(
            version=1,
            config=CONFIG,
            row=series_row(dict(status=503), dict(status=503)),
            control=multi_control,
            control_at=NOW - 1,
        )
        res = self._run_cli(doc)['measurements'][0][0]
        self.assertEqual((res['control'], res['attribution']), ('inconclusive', 'unknown'))

        # Contradictory probe_targets summary prevents confirmation.
        for extra_summary in (
            dict(outcomes={'proxy_rejected': 2}),
            dict(outcomes={'transport_error': 2}),
            dict(outcomes={'http_5xx': 1}),
            dict(successes=False),
            dict(reliability=0.5),
        ):
            saved = series_row(dict(status=503), dict(status=503))
            saved['probe_targets'] = [
                dict(url=URL, attempts=2, ok=False, status=503, **extra_summary),
                dict(url=CONFIG['targets'][1]['url'], attempts=0, ok=False, skipped=True),
            ]
            res = self._run_cli(dict(version=1, config=CONFIG, row=saved,
                                     control=control(503).to_dict(), control_at=NOW - 1))['measurements'][0][0]
            self.assertEqual((res['finding'], res['attribution']), ('http_503', 'unknown'), extra_summary)

        # Derived and aliased transport-only modes never count as service transfers.
        for row_flags in (dict(mode='recheck', base_mode='tcp'),
                          dict(mode='monitor', base_mode='handshake')):
            saved = series_row(dict(status=503), dict(status=503))
            saved.update(row_flags)
            res = self._run_cli(dict(version=1, config=CONFIG, row=saved,
                                     control=control(503).to_dict(), control_at=NOW - 1))['measurements'][0][0]
            self.assertEqual((res['observed'], res['complete'], res['finding'], res['attribution']),
                             (0, False, 'incomplete', 'unknown'), row_flags)

        saved = series_row(dict(status=503, mode='reachable'), dict(status=503, mode='reachable'))
        res = self._run_cli(dict(version=1, config=CONFIG, row=saved,
                                 control=control(503).to_dict(), control_at=NOW - 1))['measurements'][0][0]
        self.assertEqual((res['observed'], res['complete'], res['finding'], res['attribution']),
                         (0, False, 'incomplete', 'unknown'))

        # Conflicting status / proxy_status / stage / outcome markers collapse to 'other'.
        conflict_samples = [
            dict(status=503, proxy_status=503),
            dict(status=407, proxy_status=407),
            dict(proxy_status=503, code='HTTP_429'),
            dict(proxy_status=503, error_code='RATE_LIMITED'),
            dict(proxy_status=503, error_code='AUTH_FAILED'),
            dict(proxy_status=503, error_stage='target'),
            dict(proxy_status=503, outcome='http_5xx'),
            dict(proxy_status=407, error_code='RATE_LIMITED'),
            dict(status=200, error_code='AUTH_FAILED'),
            dict(status=503, error_code='DNS_TIMEOUT'),
            dict(status=503, error_code='TCP_TIMEOUT'),
            dict(status=503, error='DNS_ERROR'),
            dict(status=503, error='TCP_REFUSED'),
            dict(status=503, error='SSLError'),
            dict(status=503, error_code='RATE_LIMITED'),
            dict(status=503, code='HTTP_429'),
            dict(status=503, error_code='HTTP_4XX'),
            dict(status=503, error_stage='handshake'),
            dict(status=503, outcome='proxy_rejected'),
            dict(status=407, error='DNS_ERROR'),
            dict(status=429, code='HTTP_503'),
            dict(status=429, error_code='HTTP_5XX'),
        ]
        for bad_sample in conflict_samples:
            saved = series_row(bad_sample, bad_sample)
            res = self._run_cli(dict(version=1, config=CONFIG, row=saved,
                                     control=control(503).to_dict(), control_at=NOW - 1))['measurements'][0][0]
            self.assertEqual((res['counts'], res['finding'], res['attribution']),
                             ({'other': 2}, 'other', 'unknown'), bad_sample)
            self.assertEqual(health.attempt_outcomes(saved, CONFIG), ['other', 'other'], bad_sample)

    def test_service_evidence_classifies_assertions_dns_and_probe_timeouts(self):
        cfg = dict(attempts=2, targets=[dict(url=URL, statuses=[200, 503]), CONFIG['targets'][1]])
        for code in ('JSON_ASSERT', 'BODY_TOO_SMALL', 'CONTENT_TYPE'):
            sample = dict(status=503, error=code, error_code=code, error_stage='assertion')
            saved = series_row(sample, sample)
            res = self._run_cli(dict(version=1, config=cfg, row=saved,
                                     control=control(503).to_dict(), control_at=NOW - 1))['measurements'][0][0]
            self.assertEqual((res['counts'], res['finding'], res['attribution']),
                             ({'assertion': 2}, 'assertion', 'unknown'), code)
            self.assertEqual(health.attempt_outcomes(saved, cfg), ['assertion', 'assertion'], code)

        cases = [
            (dict(error='ConnectError', error_stage='dns'), 'dns', 'connection'),
            (dict(code='DNS_ERROR'), 'dns', 'connection'),
            (dict(error='ReadTimeout', error_code='READ_TIMEOUT'), 'timeout', 'connection'),
            (dict(error_code='CONNECT_TIMEOUT'), 'timeout', 'connection'),
            (dict(error_code='HANDSHAKE_TIMEOUT'), 'timeout', 'connection'),
            (dict(error_code='WHOLE_PROBE_TIMEOUT'), 'timeout', 'connection'),
            (dict(code='TIMEOUT'), 'timeout', 'connection'),
            (dict(error='UNREACHABLE', error_code='E_PROBE_CONNECT'), 'connect', 'connection'),
            (dict(error_code='HANDSHAKE_PROTOCOL'), 'connect', 'connection'),
        ]
        for sample, bucket, finding in cases:
            saved = series_row(sample, sample)
            res = self._run_cli(dict(version=1, config=CONFIG, row=saved,
                                     control=control(200).to_dict(), control_at=NOW - 1))['measurements'][0][0]
            self.assertEqual((res['counts'], res['finding'], res['attribution']),
                             ({bucket: 2}, finding, 'connection'), sample)

        bundle = diagnostics.build_bundle(
            environment={},
            rows=[
                series_row(dict(error='ConnectError', error_stage='dns'), dict(error_code='WHOLE_PROBE_TIMEOUT')),
                series_row(dict(status=503, error='JSON_ASSERT', error_code='JSON_ASSERT')),
            ],
            now=NOW,
        ).payload
        report = self._run_cli(bundle)
        self.assertEqual(report['sampled'], 2)
        self.assertEqual(report['measurements'][0][0]['counts'], {'dns': 1, 'timeout': 1})
        self.assertEqual(report['measurements'][1][0]['counts'], {'assertion': 1})
        for row_reports in report['measurements']:
            for item in row_reports:
                self.assertEqual((item['planned'], item['complete'], item['attribution']), (None, False, 'unknown'))

    def test_summary_attempt_outcomes_and_paginated_issues_agree_across_one_dataset(self):
        rows = []
        # 55 rows with varied failures on target 0 and successes/failures on target 1 so pagination spans 8 pages.
        samples_pool = [
            [_sample(0, False, attempt=1, status=429), _sample(1, True, attempt=1, status=200)],
            [_sample(0, False, attempt=1, status=503, error='HTTP_503'), _sample(1, True, attempt=1)],
            [_sample(0, False, attempt=1, error='ConnectError', error_stage='dns'), _sample(1, True, attempt=1)],
            [_sample(0, False, attempt=1, error_code='READ_TIMEOUT'), _sample(1, True, attempt=1)],
            [_sample(0, False, attempt=1, status=503, error='JSON_ASSERT', error_code='JSON_ASSERT'),
             _sample(1, True, attempt=1)],
            [_sample(0, False, attempt=1, status=503, proxy_status=503), _sample(1, True, attempt=1)],
            [_sample(0, False, attempt=1, proxy_status=407, error='HTTP_407'), _sample(1, True, attempt=1)],
            [_sample(0, False, attempt=1, proxy_status=502, error='ProxyError'),
             _sample(0, True, attempt=2, status=200), _sample(1, False, attempt=1, status=404)],
            [_sample(0, True, attempt=1, status=200), _sample(1, True, attempt=1, status=200)],
        ]
        for idx in range(1, 56):
            rows.append(_web_row(idx, samples=list(samples_pool[(idx - 1) % len(samples_pool)])))
        # Add skipped, transport-only derived mode, and missing rows.
        rows.append(_web_row(56, aborted=True, samples=[_sample(1, True, attempt=1)]))
        rows.append(_web_row(57, mode='recheck', base_mode='tcp', samples=[_sample(0, False, status=503)]))
        rows.append(_web_row(58, samples=[]))

        home = ws.build_data(rows, now=NOW, publish=True)
        self.addCleanup(shutil.rmtree, home)
        db_path = home / 'proxies.sqlite3'
        # Add a second revision for one proxy to verify revision disambiguation across pages.
        extra_row = _web_row(1, samples=[_sample(0, False, attempt=1, status=503), _sample(1, True, attempt=1)])
        with closing(sqlite3.connect(db_path)) as conn, conn:
            fixture.store_result(conn, (ws.profile_id(), extra_row['proxy'], extra_row), access_revision=2)

        server = ws.ServerFixture(home)
        self.addCleanup(server.close)
        with patch.object(gui.time, 'time', return_value=NOW):
            table = server.client.post('/api/results/query', json=dict(query=dict(view='all', offset=0, limit=50)))
            self.assertEqual(table.status_code, 200)
            digest = table.json()['scope_digest']
            ticket = dict(query=dict(view='all'), mode='all', scope_digest=digest)

            health_resp = server.client.post('/api/results/target-health', json=ticket)
            self.assertEqual(health_resp.status_code, 200)
            summary = health_resp.json()
            self.assertEqual(summary['rows'], 59)

            # Check direct unit consistency of attempt_outcomes, summarize, and issue on all input rows.
            all_rows = rows + [dict(extra_row, access_revision=2)]
            direct_summary = health.summarize([(r, None, None) for r in all_rows], 2, 'all', attempts=3)
            self.assertEqual(direct_summary, summary)
            for r in all_rows:
                outcomes = health.attempt_outcomes(r, ws.PROFILE_CONFIG)
                for target_idx in (0, 1):
                    item = health.issue(r, 2, target_idx, 'issues', '')
                    target_outcomes = [o for s, o in zip(r.get('samples', []), outcomes)
                                       if o is not None and s.get('target') == target_idx]
                    failures = [o for o in target_outcomes if o != 'passed']
                    if failures:
                        self.assertIsNotNone(item)
                        self.assertEqual(item['attempts'], len(target_outcomes))
                        self.assertEqual(item['successes'], target_outcomes.count('passed'))
                        self.assertEqual(sum(item['reasons'].values()), len(failures))
                    else:
                        self.assertIsNone(item)

            # Paginate /api/results/target-issues with small limit=7 and reconcile totals + reason counts.
            for target_idx in (0, 1):
                target_summary = summary['targets'][target_idx]
                for kind, expected_total in (
                    ('issues', target_summary['failed_rows'] + target_summary['mixed_rows']),
                    ('failed', target_summary['failed_rows']),
                    ('mixed', target_summary['mixed_rows']),
                    ('missing', target_summary['missing_rows']),
                    ('skipped', target_summary['skipped_rows']),
                ):
                    collected = []
                    offset = 0
                    while True:
                        resp = server.client.post('/api/results/target-issues', json=dict(
                            ticket, target=target_idx, kind=kind, reason='', offset=offset, limit=7))
                        self.assertEqual(resp.status_code, 200)
                        page = resp.json()
                        self.assertEqual(page['total'], expected_total)
                        collected.extend(page['rows'])
                        if not page['rows'] or len(collected) >= page['total']:
                            break
                        offset += 7
                    self.assertEqual(len(collected), expected_total)
                    self.assertEqual(len({(r['proxy'], r['access_revision']) for r in collected}), expected_total)
                    if kind == 'issues':
                        reason_totals = {}
                        for entry in collected:
                            for r_name, r_count in entry['reasons'].items():
                                reason_totals[r_name] = reason_totals.get(r_name, 0) + r_count
                        self.assertEqual(reason_totals, target_summary['reasons'])

                for reason_name in target_summary['reasons']:
                    collected = []
                    offset = 0
                    while True:
                        resp = server.client.post('/api/results/target-issues', json=dict(
                            ticket, target=target_idx, kind='issues', reason=reason_name, offset=offset, limit=7))
                        self.assertEqual(resp.status_code, 200)
                        page = resp.json()
                        collected.extend(page['rows'])
                        if not page['rows'] or len(collected) >= page['total']:
                            break
                        offset += 7
                    self.assertEqual(len(collected), page['total'])
                    self.assertTrue(all(reason_name in entry['reasons'] for entry in collected))
                    self.assertEqual(
                        sum(entry['reasons'][reason_name] for entry in collected),
                        target_summary['reasons'][reason_name],
                    )
