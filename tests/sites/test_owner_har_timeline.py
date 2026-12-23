"""Private owner-har timelines through the regular CLI, with a synthetic Desktop."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch_har as har


URL = 'https://owner.example.test/private-path'
GROUP = '0123456789abcdef'
TOKEN = 'pwb_fetch_' + 'e' * 64
SCOPE = 'b' * 64


def recording(status=200, result='success', duration=7, scope=SCOPE):
    capture = har.Capture(scope)
    capture.status = status
    capture.version = 'HTTP/1.1' if status else ''
    capture.request_size = 900
    capture.received = 5 if result == 'success' else 0
    return capture._document(result, duration, dict(
        dns=-1, blocked=-1, connect=3, ssl=2, send=1, wait=duration - 4, receive=0))


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class OwnerHarTimeline(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.header = self.home / 'fetch.header'
        self.header.write_text('X-Workbench-Fetch-Token: ' + TOKEN + '\n')
        self.header.chmod(0o600)
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL=URL, PROXY_WORKBENCH_FETCH_GROUP=GROUP))
        self.start = self.enterContext(patch.object(har, 'utc_start', return_value='2026-04-04T10:01:00.123Z'))
        self.reply = recording()
        self.delay = None
        self.post = self.enterContext(patch('httpx.stream', side_effect=self.desktop))
        self.args = ['owner-har', '--port', '8765', '--header-file', str(self.header),
                     '--preset', 'health', '--country', 'DE', '--confirm-get', '--timeline']

    @contextmanager
    def desktop(self, method, url, **options):
        self.assertEqual((method, url), ('POST', 'http://127.0.0.1:8765/api/fetch'))
        self.assertEqual(options['json'], dict(url=URL, group=GROUP, preset='health', country='DE',
                                               record_har=True, retries=0))
        self.assertEqual(options['headers']['X-Workbench-Fetch-Token'], TOKEN)
        self.assertFalse(options['follow_redirects'] or options['trust_env'])
        headers = {'Content-Type': 'application/json'}
        if self.delay:
            headers['Retry-After'] = str(self.delay)
        yield httpx.Response(200, headers=headers, stream=httpx.ByteStream(json.dumps(self.reply).encode()))

    def cli(self, expected, argv):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(__main__.main(argv), expected, err.getvalue())
        for secret in (URL, TOKEN, SCOPE, GROUP, 'health', 'private-path', str(self.home), '2026-04-04', 'leak'):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertFalse(out.getvalue())
            self.assertIn('error: ', err.getvalue())
            return
        self.assertEqual(err.getvalue(), f'Retry-After: {self.delay} seconds\n' if self.delay else '')
        return json.loads(out.getvalue())

    def record(self, name, previous=None, expected=0, args=None):
        path = self.home / name
        argv = (args or self.args) + ['--output', str(path)]
        if previous:
            argv += ['--before', str(self.home / previous)]
        result = self.cli(expected, argv)
        if expected != 2:
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            text = path.read_text()
            for secret in (URL, TOKEN, GROUP, 'health', 'private-path', str(self.home), 'leak'):
                self.assertNotIn(secret, text)
        return result

    def compare(self, left, right, expected=1):
        return self.cli(expected, ['har-compare', '--before', str(self.home / left),
                                   '--after', str(self.home / right), '--domain', 'owner.invalid'])

    def test_extend_and_compare_series_by_position(self):
        self.assertEqual(self.record('one.har')['timeline_entries'], 1)
        original = (self.home / 'one.har').read_bytes()
        self.start.return_value = '2026-04-04T10:02:00.123Z'
        self.reply = recording(200, 'incomplete_body', 17)
        second = self.record('two.har', 'one.har', 1)
        self.assertEqual(second['timeline_entries'], 2)
        self.assertEqual(second['comparison_to_previous']['totals']['new_failures'], 1)
        self.start.return_value = '2026-04-04T10:03:00.123Z'
        self.reply = recording()
        third = self.record('three.har', 'two.har', 1)
        self.assertEqual(third['comparison_to_previous']['totals']['recovered'], 1)
        self.assertEqual((self.home / 'one.har').read_bytes(), original)
        log = json.loads((self.home / 'three.har').read_text())['log']
        self.assertEqual(log['version'], '1.2')
        self.assertEqual(log[har.SCOPE_FIELD], SCOPE)
        self.assertEqual([e['startedDateTime'] for e in log['entries']],
                         [f'2026-04-04T10:0{i}:00.123Z' for i in range(1, 4)])
        for row in log['entries']:
            self.assertEqual(row['request']['url'], har.PLACEHOLDER)
            for side in ('request', 'response'):
                self.assertEqual(row[side]['headers'], [])
                self.assertEqual(row[side]['cookies'], [])
            self.assertNotIn('text', row['response']['content'])
        self.start.return_value = '2026-04-04T10:04:00.123Z'
        self.record('another.har', 'one.har')
        report = self.compare('three.har', 'another.har')
        self.assertEqual(report['before']['transfer_errors'], 1)
        self.assertEqual(report['after']['transfer_errors'], 0)
        self.assertEqual(report['totals']['recovered'], 1)
        self.assertEqual(report['totals']['unchanged'], 1)
        changed, removed = report['changes']
        self.assertEqual(changed['before']['entry'], 2)
        self.assertEqual(changed['before']['failure'], 'transfer_error')
        self.assertEqual(changed['delta_ms'], -10)
        self.assertEqual(changed['phase_changes_ms']['wait'], {'before': 13, 'after': 3})
        self.assertEqual(removed['before']['entry'], 3)
        self.assertEqual(self.post.call_count, 4)

    def test_new_permission_per_get_and_scope_enforced(self):
        self.record('one.har')
        self.record('bad.har', 'one.har', 2, args=self.args[:-2] + ['--timeline'])
        self.record('bad.har', 'one.har', 2, args=self.args[:-1])
        self.record('bad.har', 'one.har', 2, args=self.args + ['--url', URL])
        self.record('bad.har', 'one.har', 2)  # same timestamp
        self.start.return_value = '2026-04-04T10:03:00.123Z'
        self.record('one.har', 'one.har', 2)
        self.assertEqual(self.post.call_count, 1)
        self.reply = recording(scope='c' * 64)
        self.record('bad.har', 'one.har', 2)
        self.assertFalse((self.home / 'bad.har').exists())
        self.record('other.har')
        self.compare('one.har', 'other.har', 2)
        self.assertEqual(self.post.call_count, 3)
        self.reply = recording(429, 'http_error')
        self.delay = 60
        self.assertEqual(self.record('pause.har', 'one.har', 1)['status'], 429)
        self.assertEqual(self.post.call_count, 4)

    def test_timeline_requires_opt_in_and_never_comes_from_desktop(self):
        ordinary = self.args[:-1]
        self.record('single.har', args=ordinary)
        entry, = json.loads((self.home / 'single.har').read_text())['log']['entries']
        self.assertEqual(entry['startedDateTime'], har.PLACEHOLDER_DATE)
        self.start.assert_not_called()
        self.assertEqual(self.record('same.har', 'single.har', args=ordinary)['totals']['unchanged'], 1)
        self.record('bad.har', 'single.har', 2)
        self.assertEqual(self.post.call_count, 2)
        self.record('one.har')
        self.reply = json.loads((self.home / 'one.har').read_text())
        self.start.return_value = '2026-04-04T10:02:00.123Z'
        self.record('bad.har', 'one.har', 2)
        self.assertFalse((self.home / 'bad.har').exists())
        self.assertEqual(self.post.call_count, 4)

    def test_check_every_row_before_contact_and_bound_reads(self):
        self.record('one.har')
        path = self.home / 'one.har'
        doc = json.loads(path.read_text())
        self.start.return_value = '2026-05-04T10:03:00.123Z'
        rows = doc['log']['entries']
        rows.extend(dict(rows[0], startedDateTime=f'2026-04-05T10:02:00.{i:03d}Z')
                    for i in range(1, har.MAX_TIMELINE_ENTRIES))
        path.write_text(json.dumps(doc))
        self.record('bad.har', 'one.har', 2)  # full
        rows.pop()
        for edit in (lambda row: row['request'].update(url=URL),
                     lambda row: row['response']['content'].update(text='leak'),
                     lambda row: row['request'].update(headers=[{'name': 'Cookie', 'value': 'leak'}]),
                     lambda row: row.update(startedDateTime=rows[1]['startedDateTime']),
                     lambda row: row.update(startedDateTime='leak'),
                     lambda row: row.update(_result='leak'),
                     lambda row: row['response'].update(_receivedBytes=True)):
            bad = copy.deepcopy(doc)
            edit(bad['log']['entries'][0])
            path.write_text(json.dumps(bad))
            self.record('bad.har', 'one.har', 2)
            self.compare('one.har', 'one.har', 2)
        path.write_text(json.dumps(doc))
        path.chmod(0o644)
        self.record('bad.har', 'one.har', 2)
        path.chmod(0o600)
        self.assertFalse((self.home / 'bad.har').exists())
        self.assertEqual(self.post.call_count, 1)
        self.assertGreater(path.stat().st_size, har.MAX_HAR_BYTES)
        self.assertEqual(self.record('full.har', 'one.har')['timeline_entries'], har.MAX_TIMELINE_ENTRIES)
        self.assertEqual(self.post.call_count, 2)
