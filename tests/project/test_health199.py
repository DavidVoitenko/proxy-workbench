"""One offline recommendation from the real service-evidence command."""
import json
import unittest

from tests.proxies.health import test_control_outages196 as controls
from tests.proxies.checks import test_target_health183 as saved


_OK, _DOWN, _SERVICE = saved._OK, saved._DOWN, (503, 200, 200)


class JobDiagnosis(unittest.TestCase):
    setUp = saved.Batch.setUp
    seed = saved.Batch.seed
    journal = saved.Batch.journal
    fill = saved.Batch.fill
    direct = controls.SavedJobs.direct
    cli = saved.Batch.cli

    def diagnosis(self):
        before = list(self.conn.iterdump())
        report = self.cli(*self.args)
        self.assertEqual(before, list(self.conn.iterdump()))
        result = report['diagnosis']
        self.assertTrue(result['summary'] and result['recommendation'])
        self.assertNotIn(str(saved._START), json.dumps(report))
        return result

    def test_service_requires_same_direct_refusal_and_healthy_peers(self):
        self.journal()
        self.fill([_SERVICE] * 3)
        self.assertEqual(self.diagnosis()['reason'], 'control_missing')
        self.direct(503, 10)
        d = self.diagnosis()
        self.assertEqual((d['finding'], d['target'], d['status'], d['control_times']), ('target', 0, 503, 1))
        for statuses in [(504, 200, 200), (200, 503, 200), (503, 502, 200), _OK, _DOWN]:
            self.fill([statuses] * 3)
            self.assertEqual(self.diagnosis()['finding'], 'unknown')
        self.fill([_SERVICE] * 3, change=lambda i, r: r.update(is_working=True) if i == 2 else None)
        self.assertEqual(self.diagnosis()['reason'], 'summary_conflict')

    def test_path_uses_original_queue_position_and_disappears_on_any_conflict(self):
        self.journal(26)
        rows = [_OK] * 25 + [_DOWN]
        self.fill(rows, offsets=list(reversed(range(26))))
        self.direct(200, 35)
        d = self.diagnosis()
        self.assertEqual((d['finding'], d['failed_item']), ('path', 26))
        for bad in (lambda r: r.update(http_responses=1), lambda r: r.update(bytes=2),
                    lambda r: r['samples'][0].update(proxy_status=407),
                    lambda r: r['samples'][0].update(headers_sent=True),
                    lambda r: r.update(network_id='PRIVATE')):
            self.fill(rows, change=lambda i, r: bad(r) if i == 25 else None)
            d = self.diagnosis()
            self.assertEqual(d['finding'], 'unknown')
            self.assertNotIn('failed_item', d)
        self.fill([_OK] * 26)
        self.assertEqual(self.diagnosis()['finding'], 'passed')
        self.direct(200, 36)
        self.assertEqual(self.diagnosis()['reason'], 'control_unusable')

    def test_single_control_never_establishes_an_internet_outage(self):
        self.journal()
        self.fill([_DOWN] * 3)
        self.direct('offline', 60)
        d = self.diagnosis()
        self.assertEqual((d['finding'], d['control_times']), ('possible_internet_connection', 1))
        self.fill([_DOWN] * 3, change=lambda i, r: r['samples'][0].update(
            error='ConnectionResetError', error_code='TCP_RESET') if i == 1 else None)
        self.assertEqual(self.diagnosis()['finding'], 'unknown')
        self.fill([_DOWN, _OK, _DOWN])
        self.assertEqual(self.diagnosis()['finding'], 'unknown')

    def test_partial_device_failure_and_gaps_withhold_a_cause(self):
        self.journal()
        self.fill([_DOWN] * 3)
        self.direct(None, 10)
        self.assertEqual(self.diagnosis()['reason'], 'partial_device_failure')
        self.conn.execute('UPDATE job_item SET observation_id=NULL')
        self.conn.commit()
        self.assertEqual(self.diagnosis()['reason'], 'untimed_items')

    def test_all_windows_count_including_omitted_early_disagreement(self):
        self.journal(63)
        self.fill([(504, 200, 200)] * 3 + [_SERVICE] * 60, offsets=[61*(i//3) + i%3 for i in range(63)])
        self.direct(503, 61*20 + 10)
        d = self.diagnosis()
        self.assertEqual((d['finding'], d['latest_finding']), ('unstable', 'target'))
        self.assertNotIn('status', d)
        self.assertNotIn('target', d)


class FileDiagnosis(unittest.TestCase):
    setUp = controls.SavedFile.setUp
    cli = saved.Batch.cli

    def diagnosis(self, doc):
        payload = json.dumps(doc)
        self.path.write_text(payload)
        result = self.cli('--file', self.path)['diagnosis']
        self.assertEqual(self.path.read_text(), payload)
        return result

    def test_internet_loss_needs_independent_controls_and_consistent_history(self):
        doc = controls.document(controls._DOWN)
        self.assertEqual(self.diagnosis(doc)['finding'], 'internet_connection')
        for entry in doc['history']:
            entry['control_at'] = doc['history'][-1]['row']['checked_at']
        self.assertEqual(self.diagnosis(doc)['finding'], 'unknown')
        d = self.diagnosis(controls.document(controls._DOWN, controls._OK))
        self.assertEqual((d['finding'], d['latest_finding']), ('unstable', 'passed'))

    def test_same_service_and_same_path_must_recur(self):
        a, b = ['ok', 'path', 'ok'], ['path', 'ok', 'ok']
        d = self.diagnosis(controls.document(a, a))
        self.assertEqual((d['finding'], d['failed_rows']), ('path', [5]))
        self.assertEqual(self.diagnosis(controls.document(a, b))['finding'], 'unstable')
        d = self.diagnosis(controls.document([502] * 3))
        self.assertEqual((d['finding'], d['status']), ('target', 502))
        self.assertEqual(self.diagnosis(controls.document([502]*3, [503]*3))['finding'], 'unstable')
        doc = controls.document(a)
        doc['history'][1]['row']['samples'][0].update(bytes=12)
        self.assertEqual(self.diagnosis(doc)['reason'], 'summary_conflict')

    def test_control_cannot_validate_a_different_request(self):
        doc = controls.document([503] * 3)
        doc['config']['targets'][0].update(method='POST')
        self.assertEqual(self.diagnosis(doc)['reason'], 'control_mismatch')
        doc = controls.document([503] * 3)
        doc['history'][0]['row']['samples'][0].update(method='HEAD')
        self.assertEqual(self.diagnosis(doc)['reason'], 'summary_conflict')
