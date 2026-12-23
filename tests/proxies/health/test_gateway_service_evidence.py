"""Saved gateway responses through the public offline CLI. No requests or database."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.health import summary as target_health
from tests.support.offline_guard import offline_network
from tests.proxies.health.test_target_health_regression import NOW, URL, control, row


def evidence(status=502):
    failure = dict(status=status, error=f'HTTP_{status}', error_stage='target', outcome='http_5xx')
    direct = control(status).to_dict()
    direct['code'] = direct['probes'][-1]['code'] = 'TARGET_OUTAGE'
    return dict(version=1, config=dict(attempts=2, targets=[dict(url=URL, statuses=[200])]),
                row=row(failure, failure), control=direct, control_at=NOW - 3)


class GatewayEvidence(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'PRIVATE.json'
        self.enterContext(patch.object(target_health.time, 'time', return_value=NOW))
        for name in ('socket.socket', 'socket.getaddrinfo', 'sqlite3.connect', 'subprocess.Popen'):
            self.enterContext(patch(name, side_effect=AssertionError(name)))
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('live control')))

    def review(self, doc, *, invalid=False):
        self.file.write_text(json.dumps(doc), encoding='utf-8')
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['service-evidence', '--file', str(self.file)])
        self.assertNotIn('PRIVATE', out.getvalue() + err.getvalue())
        self.assertEqual(code, 2 if invalid else 0)
        if invalid:
            self.assertEqual(json.loads(err.getvalue()), {'error': 'invalid_evidence'})
            self.assertEqual(out.getvalue(), '')
            return
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())['measurements'][0][0]

    def test_exact_status_and_independent_control_required(self):
        for status in (502, 504):
            doc = evidence(status)
            finding = f'http_{status}'
            result = self.review(doc)
            self.assertEqual(result['counts'], {finding: 2})
            self.assertEqual((result['finding'], result['control'], result['attribution']),
                             (finding, finding, 'target'))
            for other in (dict(version=1, config=doc['config'], row=doc['row']),
                          dict(doc, control_at=NOW-61), dict(doc, control=control(200).to_dict()),
                          dict(doc, control=control(status, url=URL+'/other').to_dict()),
                          dict(doc, control=control(504 if status == 502 else 502).to_dict())):
                self.assertEqual(self.review(other)['attribution'], 'unknown')
            doc['row']['samples'].pop()
            self.assertEqual(self.review(doc)['finding'], 'incomplete')
            doc['config']['attempts'] = 1
            self.assertEqual(self.review(doc)['attribution'], 'unknown')

    def test_proxy_rejection_remains_a_path_failure_even_with_matching_control(self):
        for status in (502, 504):
            doc = evidence(status)
            refused = dict(proxy_status=status, error_stage='handshake', error='ProxyError',
                           error_code='HANDSHAKE_FAILED', outcome='proxy_rejected')
            doc['row'] = row(refused, refused)
            result = self.review(doc)
            self.assertEqual((result['counts'], result['attribution']), ({'connect': 2}, 'connection'))
            doc['row']['samples'][0]['status'] = 503
            result = self.review(doc)
            self.assertEqual((result['finding'], result['attribution']), ('mixed', 'unknown'))

    def test_control_summary_describes_the_first_failure_only(self):
        doc = evidence()
        direct = doc['control']
        direct['code'] = 'RATE_LIMITED'
        self.assertEqual(self.review(doc)['attribution'], 'unknown')
        direct['probes'].insert(2, control(429, url=URL+'/other').to_dict()['probes'][-1])
        direct['limit'] = direct['checked'] = 4
        self.assertEqual(self.review(doc)['attribution'], 'target')
        direct['probes'][2]['target'] = URL
        self.assertEqual(self.review(doc)['attribution'], 'unknown')

    def test_generic_status_and_missing_slots_cannot_prove_a_gateway_response(self):
        doc = evidence(504)
        failed = dict(status=504)
        for saved in (row(failed, dict(error_code='HTTP_5XX')), row(failed, dict(status=502)),
                      row(failed, dict(failed, attempt=1)), row(failed, failed, dict(failed, attempt=3))):
            self.assertEqual(self.review(dict(doc, row=saved))['attribution'], 'unknown')
        bundle = diagnostics.build_bundle(environment={}, rows=[doc['row']], now=NOW).payload
        result = self.review(bundle)
        self.assertEqual((result['counts'], result['attribution']), ({'http_504': 2}, 'unknown'))

    def test_accepted_status_and_failed_body_are_not_rejections(self):
        for status in (429, 502, 503, 504):
            doc = evidence(status)
            doc['control'] = control(status).to_dict()
            doc['config']['targets'][0]['statuses'].append(status)
            for sample, finding in ((dict(status=status), 'other'), (dict(status=status, ok=True), 'passed'),
                                    (dict(status=status, error='HASH_MISMATCH'), 'assertion')):
                doc['row'] = row(sample, sample)
                result = self.review(doc)
                self.assertEqual((result['finding'], result['attribution']), (finding, 'unknown'))

    def test_contradictions_in_attempts_control_or_snapshot_prevent_attribution(self):
        for changes in (dict(error='HTTP_504'), dict(code='HTTP_503'), dict(error_code='TIMEOUT'),
                        dict(stage='handshake'), dict(error_stage='tcp'), dict(outcome='proxy_rejected'),
                        dict(budget_limited=True), dict(ok=True)):
            doc = evidence()
            doc['row']['samples'][0].update(changes)
            self.assertEqual(self.review(doc)['attribution'], 'unknown', changes)
        for changes in (dict(proxy_status=502), dict(error='HTTP_504'), dict(code='HTTP_503'),
                        dict(error_stage='handshake'), dict(ok=True)):
            doc = evidence()
            doc['control']['probes'][-1].update(changes)
            self.assertEqual(self.review(doc)['attribution'], 'unknown', changes)
        doc = evidence()
        doc['control']['probes'][0]['ok'] = False
        self.assertEqual(self.review(doc)['attribution'], 'unknown')
        doc = evidence()
        doc['row']['probe_targets'] = [dict(url=URL, attempts=2, ok=False, status=502, code='HTTP_502')]
        self.assertEqual(self.review(doc)['attribution'], 'target')
        doc['row']['probe_targets'][0]['status'] = 504
        self.assertEqual(self.review(doc)['attribution'], 'unknown')

    def test_malformed_status_policy_is_rejected_without_printing_input(self):
        for statuses in (None, [], 'PRIVATE', [True], ['502'], [600]):
            doc = evidence()
            doc['config']['targets'][0]['statuses'] = statuses
            self.review(doc, invalid=True)
