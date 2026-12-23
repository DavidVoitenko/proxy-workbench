"""One private snapshot for several ordinary quick-find selections."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from tests.web.api import test_fast221


class BatchFiles(unittest.TestCase):
    setUp = test_fast221.FastSaved.setUp
    add = test_fast221.FastSaved.add
    member = test_fast221.FastSaved.member

    def request(self, *groups):
        source = self.home / 'filters.json'
        source.write_text(json.dumps(dict(profile_id='personal', profile_revision=1, groups=list(groups))))
        return source

    def call(self, source, *extra, code=0, collection=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = __main__.main(['quick-find', '--data', str(self.home), '--collection', collection or self.group,
                                    '--cached-batch', str(source), *extra])
        self.assertEqual(status, code, err.getvalue())
        if status == 2:
            self.assertEqual(out.getvalue(), '')
            self.assertNotIn(str(source), err.getvalue())
            self.assertNotIn('private-marker', err.getvalue())
            return json.loads(err.getvalue())['error']
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue()) if out.getvalue() else None

    def test_group_order_overlap_and_no_jobs(self):
        slow, fast = self.add(21000, 50, ttl=420), self.add(21001, 30, ttl=300)
        self.conn.commit()
        source = self.request(dict(want=1), dict(want=2, countries='NL', sort='latency'),
                              dict(want=1, max_latency_ms=35, min_valid_seconds=120))
        result = self.call(source)
        self.assertEqual((result['requests'], result['bytes']), (0, 0))
        self.assertTrue(result['cached_only'])
        self.assertEqual([[r['proxy'] for r in group['items']] for group in result['groups']],
                         [[slow], [fast, slow], [fast]])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)
        self.assertFalse((self.home / 'exports' / 'current.json').exists())
        self.call(source, collection=db.PUBLIC_COLLECTION_ID, code=2)

    def test_shortfall_and_create_only_private_output(self):
        self.add(21000, 50)
        self.conn.commit()
        source = self.request(dict(want=1), dict(want=2, countries='DE'))
        result = self.call(source, '--json', code=1)
        self.assertEqual([g['missing'] for g in result['groups']], [0, 2])
        self.assertEqual(self.call(source, '--output', str(self.home / 'results.json'), code=2),
                         'output_inside_data')
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / 'new file.json'
            self.assertIsNone(self.call(source, '--output', str(report), code=1))
            content = report.read_bytes()
            self.assertEqual(json.loads(content)['groups'], result['groups'])
            if os.name == 'posix':
                self.assertEqual(report.stat().st_mode & 0o077, 0)
            self.assertEqual(self.call(source, '--output', str(report), code=2), 'output_exists')
            self.assertEqual(report.read_bytes(), content)

    def test_closed_schema_and_no_silent_live_fallback(self):
        source = self.request(dict(want=1))
        for args in (('--resume', str(source)), ('--cached-only',), ('--want', '2'),
                     ('--cached-batch', str(source)), ('--profile', 'ignored')):
            self.call(source, *args, code=2)
        for data in ('{}', 'not json', ' ' * 65537, '{"profile_id":"personal","profile_revision":1,'
                     '"groups":[{"want":1,"want":2}]}'):
            source.write_text(data)
            self.assertEqual(self.call(source, code=2), 'invalid_batch')
        for groups in ([], [dict(want=1, unknown='private-marker')], [dict(want=1)] * 9,
                       [dict(want=501)] * 2, [dict(want=1), dict(want=2, max_items=1)]):
            self.assertEqual(self.call(self.request(*groups), code=2), 'invalid_batch')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)
