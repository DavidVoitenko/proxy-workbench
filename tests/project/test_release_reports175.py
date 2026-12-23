"""The publisher sees counts, never report bodies, API keys or uploaded packages."""
import hashlib
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import review_release_reports as vt


class ReleaseReports(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.artifact = self.home / 'workbench.exe'
        data = b'synthetic file, never executed'
        self.artifact.write_bytes(data)
        self.sha = hashlib.sha256(data).hexdigest()
        self.report = self.home / (self.sha + '.json')
        self.enterContext(patch.object(vt.time, 'time', return_value=1700000000))
        self.attrs = dict(sha256=self.sha, size=len(data), last_analysis_date=1699999999,
                          last_analysis_stats=dict(malicious=0, suspicious=0, harmless=0, undetected=10))
        self.http = self.enterContext(patch.object(vt.http.client, 'HTTPSConnection'))
        self.enterContext(patch.dict(os.environ, {'PWB_VT_API_KEY': 'synthetic-key-for-this-case'}, clear=True))

    def raw(self):
        return json.dumps(dict(data=dict(type='file', id=self.sha, attributes=self.attrs))).encode()

    def cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = vt.main([str(a) for a in args])
        self.assertNotIn('synthetic-key', buf.getvalue())
        self.assertNotIn(str(self.home), buf.getvalue())
        return code, json.loads(buf.getvalue())

    def test_local_status_and_no_network(self):
        for delta, m, s, u, expected in (
                (0, 0, 0, 5, 'no_alert_reported'), (800000, 0, 0, 5, 'stale_report'),
                (0, 0, 0, 0, 'inconclusive'), (0, 0, 1, 5, 'review_required'),
                (800000, 1, 0, 0, 'review_required')):
            self.attrs.update(last_analysis_date=1700000000 - delta,
                              last_analysis_stats=dict(malicious=m, suspicious=s, harmless=0, undetected=u))
            self.report.write_bytes(self.raw())
            code, result = self.cli('--reports', self.home, self.artifact)
            self.assertEqual(code, int(expected != 'no_alert_reported'))
            self.assertEqual(result['files'][0]['status'], expected)
            self.assertFalse(result['new_scan'] or result['files_uploaded'] or result['safety_guaranteed'])
        self.http.assert_not_called()

    def test_missing_changed_and_duplicate_fields_refused(self):
        args = '--reports', self.home, self.artifact
        self.assertEqual(self.cli(*args)[0], 1)
        for data in (b'{}', self.raw().replace(b'"file"', b'"file", "type":"file"'),
                     self.raw().replace(b'"undetected": 10', b'"undetected": true'),
                     self.raw().replace(self.sha.encode(), b'0'*64), b'x'*(vt._MAX+1)):
            self.report.write_bytes(data)
            self.assertEqual(self.cli(*args)[0], 2)
        self.report.write_bytes(self.raw())
        self.artifact.write_bytes(b'changed')
        self.assertEqual(self.cli(*args)[0], 1)
        self.http.assert_not_called()

    def test_request_is_only_for_digest_and_is_not_redirected(self):
        response = MagicMock(status=200)
        response.read.return_value = self.raw()
        self.http.return_value.getresponse.return_value.__enter__.return_value = response
        second = self.home / 'another.zip'
        second.write_bytes(self.artifact.read_bytes())
        code, result = self.cli('--lookup-hashes', self.artifact, second)
        self.assertEqual((code, len(result['files'])), (0, 2))
        self.assertEqual(self.http.call_args.args, ('www.virustotal.com',))
        self.http.return_value.request.assert_called_once_with(
            'GET', '/api/v3/files/' + self.sha,
            headers={'x-apikey': os.environ['PWB_VT_API_KEY'], 'Accept': 'application/json'})
        for status, expected in ((404, 1), (301, 2), (429, 2), (500, 2)):
            response.status = status
            self.assertEqual(self.cli('--lookup-hashes', self.artifact)[0], expected)
        self.assertEqual(self.http.call_count, 5)

    def test_mutation_while_waiting_and_diagnostics_do_not_pass(self):
        for key in ('SSLKEYLOGFILE', 'PWB_VT_API_KEY'):
            with patch.dict(os.environ, {key: 'x'}):
                self.assertEqual(self.cli('--lookup-hashes', self.artifact)[0], 2)
        self.assertEqual(self.cli('--lookup-hashes', self.artifact, self.home / 'missing.exe')[0], 2)
        self.http.assert_not_called()
        def mutate(*args):
            self.artifact.write_bytes(b'other')
            return self.raw()
        with patch.object(vt, '_lookup', side_effect=mutate):
            self.assertEqual(self.cli('--lookup-hashes', self.artifact)[0], 2)

    def test_each_attachment_job_runs_the_gate_before_publication(self):
        text = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf8')
        marker = 'python packaging/review_release_reports.py --lookup-hashes'
        self.assertEqual(text.count(marker), 4)
        for name in ('source-archive', 'python-package', 'windows-desktop', 'macos-desktop'):
            section = text.split('\n  ' + name + ':\n')[1].split('actions/attest@')[0]
            self.assertIn(marker, section)
            self.assertIn("if: vars.PWB_VT_REVIEW == 'enabled'", section)
            self.assertNotIn('softprops/action-gh-release@', section)
