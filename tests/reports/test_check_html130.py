"""Printable saved checks through the offline command entry point."""
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from proxy_workbench import __main__ as cli
from proxy_workbench.reports import check_explanation as ce
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import ROOT, SECRETS, row, sample
from tests.reports.test_check_explanation_compare import plan


class Markup(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tags = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class CheckHtml(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.addCleanup(requests.collect_children)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.folder / 'source-private.json'
        self.output = self.folder / 'destination-private.html'
        self.report = row([
            sample(ok=True, status=200, target=0, reference='matched'),
            sample(status=503, target=1, ms=41.25, error='HTTP_503', outcome='http_5xx',
                   detail='<script>alert(1)</script>', headers={'Authorization': 'fixture-pass'})],
            urls=('https://example.test/secret', 'http://example.test/private-path'),
            anonymity=dict(level='anonymous', signals=['x-forwarded-for'], exit_ip='198.51.100.27'))
        self.source.write_text(json.dumps(self.report), encoding='utf-8')

    def check_private(self, text):
        for secret in (*SECRETS, 'x-forwarded-for', '198.51.100.27', 'source-private', 'destination-private',
                       'alert(1)', '://', str(self.folder)):
            self.assertNotIn(secret, text)

    def invoke(self, *options, status=2):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(['explain-check', str(self.source), '--lang', 'en', *map(str, options)])
        self.assertEqual(code, status, err.getvalue())
        self.check_private(out.getvalue() + err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_module_stdin_and_selected_attempt_in_both_languages(self):
        for lang, heading in (('ru', 'Попытка 2 · цель 2'), ('en', 'Attempt 2 · target 2')):
            path = self.folder / (lang + '.html')
            run = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'explain-check', '-',
                                  '--html', str(path), '--lang', lang, '--attempt', '2', '--evidence'],
                                 input=json.dumps(self.report), capture_output=True, text=True,
                                 encoding='utf-8', cwd=ROOT, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            doc = path.read_text(encoding='utf-8')
            self.check_private(doc + run.stdout + run.stderr)
            self.assertIn(heading, doc)
            self.assertIn('41.25', doc)
            self.assertIn('HTTP 503', doc)
            self.assertNotIn('HTTP 200', doc)
            self.assertIn("default-src 'none'", doc)
            self.assertIn('@media print', doc)
            tags = Markup(doc).tags
            self.assertIn(('html', {'lang': lang}), tags)
            self.assertEqual(tags.count(('caption', {})), 1)
            self.assertEqual(tags.count(('th', {'scope': 'row'})), 7)
            self.assertEqual(tags.count(('th', {'scope': 'col'})), 6)
            for tag, attrs in tags:
                self.assertNotIn(tag, ('script', 'img', 'link', 'iframe', 'object', 'form'))
                self.assertFalse(any(k.startswith('on') or k in ('src', 'href') for k in attrs))

    def test_exclusive_output_and_collisions(self):
        self.invoke('--html', self.output, status=0)
        first = self.output.read_bytes()
        self.assertEqual(first.decode().count('<table>'), 2)
        _, err = self.invoke('--html', self.output)
        self.assertIn('already exists', err)
        self.assertEqual(first, self.output.read_bytes())
        self.invoke('--html', self.source)
        self.assertEqual(json.loads(self.source.read_text(encoding='utf-8')), self.report)
        link = self.folder / 'link.html'
        destination = self.folder / 'absent.html'
        try:
            link.symlink_to(destination)
        except (OSError, NotImplementedError):
            return
        self.invoke('--html', link)
        self.assertTrue(link.is_symlink())
        self.assertFalse(destination.exists())
        existing_link = self.folder / 'existing-link.html'
        existing_link.symlink_to(self.output)
        self.invoke('--html', existing_link)
        self.assertTrue(existing_link.is_symlink())
        self.assertEqual(self.output.read_bytes(), first)

    def test_invalid_combinations_and_reports_do_not_create_output(self):
        out, _ = self.invoke('--html', self.output, '--json')
        self.assertEqual(json.loads(out)['error'], 'html_conflict')
        self.invoke('--html', '-')
        self.invoke('--html', self.output, '--attempt', '3')
        self.invoke('--html', self.folder / 'absent' / 'destination-private.html')
        self.source.write_text('broken fixture-pass', encoding='utf-8')
        self.invoke('--html', self.output)
        self.assertFalse(self.output.exists())

    def test_preflight_and_collapsed_time_are_honest(self):
        doc = ce.render_html(row([], error='UNREACHABLE'), lang='en')
        self.assertIn('Before the HTTP request', doc)
        self.assertIn('unrecorded', doc)
        self.assertNotIn('Attempt 1', doc)
        saved = plan([dict(ok=True, status=200, connect_ms=1, handshake_ms=1, ttfb_ms=1, total_ms=2)], ok=True)
        doc = ce.render_html(saved, lang='en')
        self.assertEqual(doc.count('collapsed transport mark withheld'), 2)
        self.assertIn('recorded mark', doc)
        self.assertIn('protocol order', doc)
        self.assertIn('attempt total only', doc)
        self.check_private(doc)
