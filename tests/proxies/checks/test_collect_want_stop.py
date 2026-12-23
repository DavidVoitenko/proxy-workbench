"""A local refill stops on the last wanted member. A hard cap reports the first excess."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate


A, B, C, D = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]


class CollectWantStopTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'Local refill')
        self.resolve = self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[]))
        for obj, name in ((socket.socket, 'connect'), (socket, 'getaddrinfo'), (p.httpx, 'AsyncClient')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)

    def collect(self, inputs, *options):
        args = ['collect', '--data', str(self.home), '--collection', self.group,
                '--json', '--allow-private-endpoints', *options]
        for i, body in enumerate(inputs):
            path = self.home / f'list-{i}.txt'
            if body is not None:
                path.write_bytes(body)
            args.extend(['--input', str(path)])
        self.conn.commit()
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(args)
        self.assertEqual(code, 0, err.getvalue())
        summary = json.loads(out.getvalue())
        saved = json.loads((self.home / 'sources-report.json').read_bytes())
        self.assertEqual(summary, {key: saved[key] for key in summary})
        return saved

    def members(self):
        return [r[0] for r in p.collection_candidates(self.conn, self.group)]

    def assert_reached(self, report, members, rows, consumed):
        self.assertEqual(self.members(), members)
        self.assertEqual((report['goal_met'], report['stop_reason']), (True, 'want_reached'))
        self.assertEqual(report['requested'], len(members))
        self.assertEqual((report['raw_rows'], report['budget']['bytes']), (rows, consumed))
        self.assertEqual(report['budget']['items'], len(members) - report['collection_before'])
        self.assertFalse(report['budget_exhausted'])
        self.assertEqual(report['budget']['exhausted'], [])
        self.assertTrue(all(not source.get('error') for source in report['sources']))
        self.assertEqual(report['sources'][-1]['stop_reason'], 'want_reached')
        self.resolve.assert_not_called()

    def test_goal_stops_before_duplicates_invalid_rows_and_the_first_excess(self):
        prefix = f'{A}\r\n{B} # последний\r\n'.encode('utf-8-sig')
        tail = f'{A}\r\ninvalid\r\n{C}\r\n'.encode()
        report = self.collect([prefix + tail], '--want', '2')
        self.assert_reached(report, [A, B], 2, len(prefix))

    def test_refill_across_files_ignores_malformed_utf8_after_the_goal(self):
        add_candidate(self.conn, A, collection_id=self.group)
        add_candidate(self.conn, B)  # A global candidate still needs a membership here.
        first = f'{A}\r\ninvalid\r\n# список\r\n{B}\r\n'.encode()
        prefix = f'192.0.2.2:08080\r\n\r\n{C}\t# third\r\n'.encode('utf-8-sig')
        report = self.collect([first, prefix + b'\xff\n'], '--want', '3')
        self.assert_reached(report, [A, B, C], 5, len(first) + len(prefix))
        self.assertEqual([(r['rows'], r['invalid']) for r in report['sources']], [(3, 1), (2, 0)])
        self.assertEqual([r[0] for r in p.collection_candidates(self.conn, db.PUBLIC_COLLECTION_ID)], [B])

    def test_goal_at_eof_does_not_open_a_missing_next_file(self):
        report = self.collect([A.encode(), None], '--want', '1')
        self.assert_reached(report, [A], 1, len(A))
        self.assertEqual(len(report['sources']), 1)

    def test_exact_goal_needs_no_remote_source_resolution(self):
        report = self.collect([A.encode()], '--want', '1')
        self.assert_reached(report, [A], 1, len(A))

    def assert_hard_cap(self, *options):
        add_candidate(self.conn, A, collection_id=self.group)
        prefix = f'{A}\r\n{B}\r\n{B}\r\ninvalid\r\n{C}\r\n'.encode()
        report = self.collect([prefix + D.encode()], '--max-items', '1', *options)
        self.assertEqual(self.members(), [A, B])
        self.assertEqual((report['raw_rows'], report['budget']['bytes']), (5, len(prefix)))
        self.assertTrue(report['budget_exhausted'])
        self.assertEqual(report['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
        self.assertEqual(report['sources'][0]['error'], 'SOURCE_ITEM_BUDGET')
        return report

    def test_standalone_item_cap_counts_the_first_excess(self):
        self.assert_hard_cap()

    def test_item_cap_smaller_than_the_refill_still_counts_the_first_excess(self):
        report = self.assert_hard_cap('--want', '3')
        self.assertEqual((report['goal_met'], report['stop_reason']), (False, 'want_short_endpoint'))
