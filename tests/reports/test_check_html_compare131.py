"""Offline print comparison through the actual explain-check entry point."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench import __main__ as cli
from proxy_workbench.reports import check_explanation as ce
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import ROOT, SECRETS, row, sample
from tests.reports.test_check_explanation_compare import plan
from tests.reports.test_check_html130 import Markup


class PrintComparison(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.addCleanup(requests.collect_children)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.folder / 'source-private.json'
        self.output = self.folder / 'destination-private.html'
        self.before = row([sample(status=200, ok=True),
                           sample(status=503, error='HTTP_503', attempt=2, ms=130,
                                  detail='<script>alert(1)</script>', headers={'Authorization': 'fixture-pass'})],
                          anonymity=dict(level='anonymous', signals=['x-forwarded-for'], exit_ip='198.51.100.27'))
        self.after = row([sample(status=200, ok=True), sample(status=200, ok=True, attempt=2, ms=45)],
                         is_working=True)
        self.source.write_text(json.dumps(self.before), encoding='utf-8')

    def private(self, text):
        for secret in (*SECRETS, 'x-forwarded-for', '198.51.100.27', 'source-private', 'destination-private',
                       'alert(1)', '://', str(self.folder)):
            self.assertNotIn(secret, text)

    def test_selected_pair_through_cli(self):
        for lang, heading, delta in [('ru', 'Пара 2', '-85 мс'), ('en', 'Pair 2', '-85 ms')]:
            path = self.folder / (lang + '.html')
            proc = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'explain-check', str(self.source),
                                   '--compare', '-', '--attempt', '2', '--html', str(path), '--lang', lang,
                                   '--evidence'], input=json.dumps(self.after), cwd=ROOT, timeout=30,
                                  capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(proc.returncode, 0, proc.stderr)
            doc = path.read_text(encoding='utf-8')
            self.private(doc + proc.stdout + proc.stderr)
            self.assertIn(heading, doc)
            self.assertIn('HTTP 503', doc)
            self.assertIn('HTTP 200', doc)
            self.assertIn(delta, doc)
            self.assertIn("default-src 'none'", doc)
            tags = Markup(doc).tags
            self.assertIn(('html', {'lang': lang}), tags)
            self.assertEqual(tags.count(('th', {'scope': 'row'})), 7)
            for tag, attrs in tags:
                self.assertNotIn(tag, ('script', 'img', 'link', 'iframe', 'object', 'form'))
                self.assertFalse(any(k.startswith('on') or k in ('src', 'href') for k in attrs))

    def test_stage_deltas_and_attempt_totals(self):
        first = plan([dict(ok=True, status=200, total_ms=100, ttfb_ms=70, connect_ms=20,
                           handshake_ms=40, transfer_ms=30)], ok=True, duration=120)
        second = plan([dict(ok=True, status=200, total_ms=80, ttfb_ms=40, connect_ms=10,
                            handshake_ms=25, transfer_ms=40)], ok=True, duration=95)
        doc = ce.render_comparison_html(first, second, lang='en')
        self.assertIn('Duration change -25 ms', doc)
        self.assertIn('Attempt time change -20 ms', doc)
        self.assertIn('Δ -5 ms', doc)
        self.assertIn('<main class="comparison">', doc)
        self.assertIn('<span class="time">Δ -5 ms</span>', doc)
        self.assertIn('<span class="time">25 ms</span>', doc)
        self.assertIn('Δ +10 ms', doc)
        self.assertIn('Result unchanged', doc)
        self.private(doc)

    def test_missing_attempt_and_incompatible_scheme_are_not_measured_changes(self):
        single = row([sample(ok=True, status=200)], is_working=True)
        doc = ce.render_comparison_html(self.before, single, attempt=2, lang='en')
        self.assertIn('Attempt missing', doc)
        self.assertNotIn('First status difference', doc)
        self.assertNotIn('Attempt time change', doc)
        self.assertNotIn('Δ +', doc)
        plain = row([sample(ok=True, status=200, ms=23)], is_working=True, urls=('http://example.test',))
        doc = ce.render_comparison_html(single, plain, lang='en')
        self.assertIn('different target schemes', doc)
        self.assertNotIn('-77 ms', doc)
        self.assertNotIn('First status difference', doc)

    def test_decoding_failure_cannot_be_mistaken_for_a_changed_response(self):
        failed = row([sample(status=200, error='DecodingError', reference='unverified')])
        matched = row([sample(status=200, ok=True, reference='matched')], is_working=True)
        doc = ce.render_comparison_html(failed, matched, lang='en', include_evidence=True)
        self.assertIn('could not decode', doc)
        self.assertIn('SHA-256 matched', doc)
        self.assertNotIn('SHA-256 differed', doc)

    def test_invalid_inputs_and_collisions_never_replace_a_file(self):
        def invoke(other, *args):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = cli.main(['explain-check', str(self.source), '--compare', str(other),
                                 '--html', str(self.output), '--lang', 'en', *args])
            self.assertEqual(code, 2)
            self.private(out.getvalue() + err.getvalue())
            return out.getvalue(), err.getvalue()

        self.assertEqual(json.loads(invoke(self.source, '--json')[0])['error'], 'html_conflict')
        self.assertIn('Second report', invoke(self.output)[1])
        invoke(self.source, '--attempt', '99')
        self.assertFalse(self.output.exists())
        self.output.write_bytes(b'original')
        self.assertIn('already exists', invoke(self.source)[1])
        self.assertEqual(self.output.read_bytes(), b'original')
