"""Measure own signed HTTP responses against exact bytes sent by a loopback TLS service."""
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.sites.regions import har_report_compare
from proxy_workbench.sites import owner_fetch_har
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_har178, test_otel217 as text, test_web_bot_https as wire

STATUS = b'HTTP/1.1 200 private-reason\r\n'
LENGTH = b'Content-Length:\t 32  \r\n'
PLAIN = (STATUS + LENGTH + b'Content-Type:\ttext/plain\t\r\nCache-Control:no-store\r\n'
         b'X-Workbench-HAR: text-v1\r\nConnection:close\r\n\r\n')
CHUNKED = (b'HTTP/1.1 103 Early Hints\r\nX-Hint: private-hint\r\n\r\n' + STATUS +
           b'Transfer-Encoding:chunked\r\nSet-Cookie:\tsecret-marker=1\r\n\r\n')
CHUNKS = (b'0a;private-extension=1\r\n' + text.BODY[:10] + b'\r\n16\r\n' + text.BODY[10:]
          + b'\r\n0\r\nX-End: private-trailer\r\n\r\n')


class _Origin(tls._QuietHandler):
    def do_GET(self):
        self.close_connection = True
        with self.server.lock:
            self.server.verifier.verify('GET', wire.ORIGIN + self.path, list(self.headers.items()))
            parts = self.server.answers.pop(0)
            sent = sum(self.wfile.write(part) for part in parts)
            self.server.requests.append(sent)


def _entry(doc):
    return doc['log']['entries'][0]


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class MeasuredResponses(unittest.TestCase):
    cli = text.TextComparison.cli
    post = text.TextComparison.post
    configure = text.TextComparison.configure

    def setUp(self):
        text.TextComparison.setUp(self)
        self.enterContext(patch.object(tls, '_EchoHandler', _Origin))

    def test_api_and_offline_comparison(self):
        self.server.answers = [(PLAIN + text.BODY,), (CHUNKED[:-1], CHUNKED[-1:] + CHUNKS[:20], CHUNKS[20:])]
        docs = []
        for headers, body in ((PLAIN, text.BODY), (CHUNKED, CHUNKS)):
            reply = self.post(record_har=True, preset='health')
            self.assertEqual(reply.status_code, 200)
            docs.append(reply.json())
            row = _entry(docs[-1])
            response = row['response']
            self.assertEqual(response['headersSize'], len(headers))
            self.assertEqual(response['_transferSize'], len(headers) + len(body))
            self.assertEqual(response['bodySize'], len(text.BODY))
            self.assertEqual(response['_receivedBytes'], len(text.BODY))
            self.assertEqual(response['content'], dict(size=len(text.BODY), mimeType=''))
            self.assertFalse(response['headers'] or row['request']['headers'] or response['cookies'])
            for hidden in ('private-', 'secret-marker', 'X-Hint', 'X-End', 'status=ok', self.target, self.capability):
                self.assertNotIn(hidden, reply.text)
        with self.server.lock:
            self.assertEqual(self.server.requests, [_entry(doc)['response']['_transferSize'] for doc in docs])
        report = test_har178.SignedComparison.compare(self, *docs, 1)
        change, = report['changes']
        self.assertIn('response_header_bytes', change['fields'])
        self.assertIn('transfer_bytes', change['fields'])
        self.assertNotIn('received_bytes', change['fields'])
        for side, sent in zip(('before', 'after'), self.server.requests, strict=True):
            self.assertEqual(change[side]['transfer_bytes'], sent)
            print('API', side, 'sent', sent, 'measured', change[side]['transfer_bytes'],
                  'headers', change[side]['response_header_bytes'], 'payload', change[side]['received_bytes'])

    def test_refusal_and_interrupted_responses(self):
        refused = b'HTTP/1.1 403 private-reason\r\nContent-Length: 8192\r\n\r\n'
        broken = STATUS + LENGTH + b'\r\n'
        for headers, body, result, consumed in (
                (refused, b'', 'http_error', 0), (broken, b'partial', 'fetch_failed', 7),
                (CHUNKED, b'9\r\npartial', 'fetch_failed', 7), (b'', STATUS, 'fetch_failed', 0),
                (b'', b'', 'fetch_failed', 0)):
            with self.subTest(sent=len(headers + body)):
                self.server.answers = [(headers + body,)]
                doc = self.post(record_har=True).json()
                owner_fetch_har.check_layout(doc)
                row = _entry(doc)
                self.assertEqual(row['_result'], result)
                response = row['response']
                self.assertEqual(response['headersSize'], len(headers) or -1)
                self.assertEqual(response['_transferSize'], len(headers + body))
                self.assertEqual(response['bodySize'], -1)
                self.assertEqual(response['_receivedBytes'], consumed)
                self.assertNotIn('partial', repr(doc))

    def test_legacy_and_invalid_measurements(self):
        self.server.answers = [(PLAIN + text.BODY,)]
        self.cli(0, self.before)
        doc = json.loads(self.before.read_text())
        legacy = deepcopy(doc)
        row = _entry(legacy)['response']
        row.pop('_transferSize')
        row['headersSize'] = -1
        owner_fetch_har.check_layout(legacy)
        self.assertEqual(owner_fetch_har.response_sizes(row), dict(response_header_bytes=-1, transfer_bytes=-1))
        for edit in (dict(headersSize=True), dict(headersSize=-1), dict(headersSize=0), dict(_transferSize=None),
                     dict(_transferSize=len(PLAIN)), dict(_transferSize='private'), dict(_transferSize=2**53)):
            invalid = deepcopy(doc)
            _entry(invalid)['response'].update(edit)
            with self.assertRaises(ValueError):
                owner_fetch_har.check_layout(invalid)
            with self.assertRaises(ValueError):
                har_report_compare.analyze(invalid, 'sample', {'owner.invalid'})

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome DevTools import')
    def test_real_network_import(self):
        from playwright.sync_api import sync_playwright

        compact = PLAIN.replace(LENGTH, b'Content-Length: 32\r\n')
        self.server.answers = [(compact + text.BODY,), (PLAIN[:-2], b'\r', b'\n' + text.BODY),
                               (CHUNKED + CHUNKS,)]
        first, _ = self.cli(0, self.before, *self.flags)
        self.assertEqual(first['transfer_bytes'], len(compact + text.BODY))
        report, _ = self.cli(1, self.after, *self.again)
        self.assertEqual(report['group_comparison']['comparison']['response_header_bytes'], len(PLAIN))
        chunks = self.home / 'chunks.har'
        self.cli(0, chunks)
        profile = self.home / 'chrome'
        with sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(
                profile, channel='chrome', headless=True, chromium_sandbox=True, viewport=dict(width=1700, height=800),
                env={k: os.environ[k] for k in ('HOME', 'PATH', 'TMPDIR') if k in os.environ},
                args=['--remote-debugging-port=0', '--remote-allow-origins=devtools://devtools',
                      '--no-proxy-server', '--disable-background-networking',
                      '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1'])
            try:
                port = (profile / 'DevToolsActivePort').read_text().splitlines()[0]
                session = context.new_cdp_session(context.pages[0])
                target = session.send('Target.getTargetInfo')['targetInfo']['targetId']
                panel = context.new_page()
                panel.set_default_timeout(8000)
                inspector = 'devtools://devtools/bundled/inspector.html'
                panel.goto(f'{inspector}?ws=127.0.0.1:{port}/devtools/page/{target}&panel=network')
                panel.get_by_role('button', name='Toggle screencast', pressed=True).click()
                for path, sent in zip((chunks, self.after), reversed(self.server.requests[1:]), strict=True):
                    with panel.expect_file_chooser() as picker:
                        panel.get_by_role('button', name='Import HAR file').click()
                    picker.value.set_files(path)
                    panel.get_by_text('owner.invalid', exact=True).first.wait_for()
                    summary = panel.get_by_role('status').filter(has_text='transferred').first.inner_text()
                    summary = ' '.join(summary.split())
                    print('Chrome', context.browser.version, path.name, 'sent', sent, 'Network', summary)
                    self.assertIn(f' {sent} B transferred', summary)
                    self.assertIn(f' {len(text.BODY)} B resources', summary)
                    if path == chunks:
                        panel.get_by_role('button', name='Clear network log').click()
                panel.get_by_text('owner.invalid', exact=True).first.click()
                panel.get_by_role('tab', name='Response', exact=True).click()
                for line in text.BODY.decode().splitlines():
                    panel.get_by_text(line, exact=True).first.wait_for()
            finally:
                context.close()
        self.assertEqual(len(self.server.requests), 3)
