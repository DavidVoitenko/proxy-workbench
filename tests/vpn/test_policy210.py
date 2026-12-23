"""Cross-file canary screening through the offline vpn-policy command."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from tests.support.offline_guard import offline_network
from tests.proxies.sources.test_admission201 import ID, IP, NETWORK, NOW, OTHER, TARGET, attempts, capture


class AdmissionHistory(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('proxy_workbench.vpn.admission.time.time', return_value=NOW))
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.policy = dict(schema=1, app='ci-build', exit_ids=[ID, 'b' * 64],
                           rules=[dict(match='*.example.test', action='allow')])
        self.page, self.file = capture(b'page'), capture(b'file')
        self.reference = dict(schema=1, network_id=NETWORK, page=self.page, file=self.file, own_ips=[OTHER],
                              screening=dict(at=NOW, checked=[IP], hosting=[IP], xbl=[], sbl=[], firehol1=[]))
        self.current = self.batch(attempts()[-1:])

    def batch(self, rows):
        return dict(schema=1, network_id=NETWORK, captures=[self.page, self.file],
                    exits=[dict(exit_id=ID, attempts=rows)])

    def run_cli(self, *history, error=None):
        def save(name, value):
            path = self.base / f'PRIVATE-{name}.json'
            path.write_text(json.dumps(value), encoding='utf-8')
            return str(path)

        argv = ['vpn-policy', 'admission', TARGET, '--file', save('policy', self.policy), '--app', 'ci-build',
                '--reference', save('reference', self.reference), '--measurements', save('current', self.current)]
        for index, batch in enumerate(history):
            argv.extend(['--history', save(index, batch)])
        before = {path: path.read_bytes() for path in self.base.iterdir()}
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(argv)
        self.assertEqual(before, {path: path.read_bytes() for path in self.base.iterdir()})
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        self.assertFalse(out.getvalue() if error else err.getvalue())
        if error:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            return
        for secret in ('PRIVATE', IP, OTHER, NETWORK, ID, 'b' * 64, TARGET, self.page['body']):
            self.assertNotIn(secret, out.getvalue())
        report = json.loads(out.getvalue())
        self.assertTrue(report['simulation'])
        self.assertEqual(report['action'], 'block')
        for entry in report['exits']:
            self.assertEqual(set(entry['classes']), {'own', 'verified', 'untrusted'})
            for result in entry['classes'].values():
                self.assertEqual(result['action'], 'block')
                self.assertEqual(result['next_check'], 'blocked' if result['reasons'] else 'review')
        return report

    def test_disjoint_batches_share_window_and_screening_expires(self):
        self.assertIn('independent_matches_required', self.run_cli()['exits'][0]['classes']['own']['reasons'])
        history = self.batch(attempts()[10:-1]), self.batch(attempts()[:10])
        self.reference['screening']['at'] -= 86399
        report = self.run_cli(*history)
        self.assertTrue(report['screening_fresh'])
        self.assertEqual(report['screening_age_seconds'], 86399)
        entry = report['exits'][0]
        self.assertEqual((entry['history_checks'], entry['checks_24h'], entry['matches_24h']), (20, 21, 21))
        for result in entry['classes'].values():
            self.assertEqual(result['next_check'], 'review')
        self.assertEqual(report, self.run_cli(*reversed(history)))
        self.reference['screening']['at'] -= 1
        report = self.run_cli(*history)
        self.assertFalse(report['screening_fresh'])
        classes = report['exits'][0]['classes']
        self.assertEqual(classes['own']['next_check'], 'review')
        for key in ('untrusted', 'verified'):
            self.assertIn('fresh_screening_required', classes[key]['reasons'])

    def test_old_partial_change_follows_identity_and_file_local_indices(self):
        self.current = self.batch(attempts()[-2:])
        self.current['exits'].append(dict(exit_id='b' * 64, attempts=attempts()[-2:]))
        old = self.batch([dict(attempts()[0], at=NOW - 86401, page=1, file=0)])
        old['captures'] = [self.file, self.page, dict(capture(b'altered'), spki=None)]
        old['exits'].insert(0, dict(exit_id='b' * 64, attempts=[dict(old['exits'][0]['attempts'][0], page=2)]))
        clean, changed = self.run_cli(old)['exits']
        self.assertFalse(clean['excluded'])
        self.assertEqual(clean['classes']['own']['next_check'], 'review')
        self.assertEqual((changed['number'], changed['checks'], changed['matches_24h']), (2, 3, 2))
        self.assertTrue(changed['excluded'] and changed['history_excluded'])
        for result in changed['classes'].values():
            self.assertIn('page_body_changed', result['reasons'])

    def test_archives_cannot_replace_missing_failed_or_stale_current_check(self):
        old = self.batch(attempts()[:-1])
        for rows, reason in [([], 'measurements_required'), ([dict(attempts()[-1], file=None)], 'latest_canary_failed'),
                             ([dict(attempts()[-1], at=NOW - 900)], 'stale_canary')]:
            self.current = self.batch(rows)
            entry = self.run_cli(old)['exits'][0]
            for result in entry['classes'].values():
                self.assertIn(reason, result['reasons'])
        self.current = self.batch(attempts()[-1:])
        self.assertIn('independent_matches_required', self.run_cli(
            self.batch([dict(attempts()[0], at=NOW - 86401)]))['exits'][0]['classes']['own']['reasons'])

    def test_conflicts_abort_whole_report(self):
        old = self.batch(attempts()[:1])
        self.run_cli(old, old, error='invalid_measurements')
        self.run_cli(*([old] * 9), error='invalid_arguments')
        self.run_cli(dict(old, network_id='f' * 64), error='network_mismatch')
        self.run_cli(dict(old, exits=[dict(exit_id='b' * 64, attempts=[])]), error='history_exit_missing')
        for changes in (dict(at=NOW), dict(probe_id=attempts()[-1]['probe_id']), dict(file=2)):
            self.run_cli(self.batch([dict(attempts()[0], **changes)]), error='invalid_measurements')
        self.current = self.batch(attempts()[:-1])
        self.run_cli(self.batch(attempts()[-1:]), error='history_newer_than_current')
