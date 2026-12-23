"""Private staged input positions use only durable boundaries in the progress snapshot."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.jobs import store as jobs, run_inputs, watch as watch_jobs
from tests.proxies.checks import test_stream322 as streams
from tests.web.api.test_apiv1_service import ADMIN, get


@unittest.skipUnless(os.name == 'posix', 'uses the descriptor-relative staged input fixture')
class StagedProgress(unittest.TestCase):
    setUp = streams.StagedResume.setUp
    submit = streams.StagedResume.submit
    saved = streams.StagedResume.saved
    resume = streams.StagedResume.resume
    pause_after_admission_error = streams.StagedResume.pause_after_admission_error

    def batch(self, key=ADMIN.key_id, tag=None):
        headers = {'If-None-Match': tag} if tag else {}
        return get(self.case.api, '/v1/jobs/progress', query='ids=' + self.case.job_id,
                   key=key, headers=headers)

    def test_in_file_pause_recheck_and_exact_remainder(self):
        rows = [streams.A, *map(streams.socks, range(10000, 10127)), streams.B]
        first = self.pause_after_admission_error(rows)
        case = self.case
        before = self.saved()
        size = sum(len(row) + 1 for row in rows)
        remaining = len(streams.B) + 1
        counts = dict(bytes_saved=size-remaining, bytes_total=size, bytes_remaining=remaining,
                      candidates_saved=128, candidates_total=129, candidates_remaining=1)
        expected = dict(counts, inputs_done=0, inputs_total=1, current=dict(counts, index=1))
        with patch.object(run_inputs, 'open_input', side_effect=AssertionError('unexpected TXT read')):
            page = self.batch()
            tag = dict(page.headers)['ETag']
            self.assertEqual(self.batch(tag=tag).status, 304)
            self.assertEqual(self.batch('other', tag).json()['items'][0]['status'], 404)
            self.assertEqual(page.json()['items'][0]['staged'], expected)
            self.assertEqual(case.details()['staged'], expected)
            self.assertEqual(watch_jobs._progress(page.body, [case.job_id])[case.job_id]['staged'], expected)
        for hidden in (first, before['input_prefix']['digest'], 'local_inputs', 'input_prefix',
                       'staged_candidates', 'input_owner', 'run-inputs', '192.0.2.'):
            self.assertNotIn(hidden, page.body.decode() + json.dumps(case.details()))
        # Different rules cause a new pass over the first 128 lines.
        (case.home / 'denylist.txt').write_text(streams.A + '\n')
        self.resume()
        final = case.execute('succeeded')
        self.assertGreater(final['collect']['bytes'], size)
        self.assertEqual(final['staged'], dict(inputs_done=1, inputs_total=1, bytes_saved=size,
                                               bytes_total=size, bytes_remaining=0, candidates_saved=129,
                                               candidates_total=129, candidates_remaining=0))
        self.assertEqual(self.batch(tag=tag).json()['items'][0]['staged'], final['staged'])

    def test_queued_and_two_files_count_only_reviewed_rows(self):
        self.submit([streams.A, streams.A], [streams.A, streams.B])
        size = 2 * len(streams.A) + len(streams.B) + 3
        initial = self.batch().json()['items'][0]['staged']
        self.assertEqual(initial, dict(inputs_total=2, inputs_done=0, bytes_saved=0, bytes_total=size,
                                       bytes_remaining=size, candidates_total=3, candidates_saved=0,
                                       candidates_remaining=3))
        final = self.case.execute('succeeded')
        self.assertEqual(final['progress']['finished'], 2)
        self.assertEqual(final['staged']['candidates_saved'], 3)
        self.assertEqual(final['staged']['bytes_saved'], size)

    def test_commit_between_queue_and_checkpoint_is_visible_only_to_the_next_read(self):
        self.submit([streams.A, streams.B])
        case = self.case
        first = self.batch()
        tag = dict(first.headers)['ETag']
        read = jobs.JobStore.progress_many

        def race(store, ids, **kwargs):
            result = read(store, ids, **kwargs)
            with case.store._write():
                case.store.start(case.job_id)
                state = dict(bytes=len(streams.A)+1, raw_rows=1, inputs_total=1, inputs_done=0,
                             input_prefix=dict(index=1, offset=len(streams.A)+1, rows=1, digest='a'*64))
                case.store.save_checkpoint(case.job_id, 'collection', state, emit=False)
            return result

        with patch.object(jobs.JobStore, 'progress_many', race):
            self.assertEqual(self.batch().body, first.body)
        row = self.batch(tag=tag).json()['items'][0]
        self.assertEqual((row['state'], row['staged']['candidates_remaining']), ('running', 1))

    def test_old_imports_omit_unknown_counts_and_preserve_run_identity(self):
        case = self.case
        first = self.upload.stage(streams.A)
        case.conn.execute("DELETE FROM checkpoint WHERE job_id=? AND name='staged_counts'", (first,))
        case.conn.commit()
        options = self.upload.run_body(first)
        job = case.submit(**options)
        self.assertNotIn('staged_candidates', case.store.job(job).scope.filters)
        case.restart_api()
        self.assertEqual(case.submit(**options), job)
        final = case.execute('succeeded')
        self.assertNotIn('candidates_remaining', final['staged'])
        self.assertNotIn('candidates_total', final['staged'])
        self.assertEqual(final['staged']['bytes_remaining'], 0)


class CounterValidation(unittest.TestCase):
    def test_damaged_and_legacy_prefixes(self):
        inputs = [('private', 200, 'a'*64, False)]
        prefix = dict(index=1, offset=100, digest='b'*64, rows=5)
        saved = dict(input_prefix=prefix, bytes=300, raw_rows=15)
        for bad in (dict(index=True), dict(offset=200), dict(rows=10), dict(digest='private')):
            self.assertIsNone(run_inputs.progress(inputs, [10], dict(saved, input_prefix=dict(prefix, **bad))))
        del prefix['rows']
        result = run_inputs.progress(inputs, [10], saved)
        for data in (result, result['current']):
            self.assertNotIn('candidates_saved', data)
            self.assertNotIn('candidates_remaining', data)
            self.assertEqual(data['bytes_remaining'], 100)

    def test_watch_never_echoes_arbitrary_fields_or_inconsistent_counts(self):
        counters = dict(bytes_saved=10, bytes_total=20, bytes_remaining=10, candidates_saved=1,
                        candidates_total=2, candidates_remaining=1, path='/private/file', digest='private')
        staged = dict(counters, inputs_total=1, inputs_done=0, current=dict(counters, index=1))
        self.assertNotIn('private', json.dumps(watch_jobs._staged_counts(staged)))
        for bad in (dict(bytes_saved=True), dict(inputs_done=1), dict(candidates_remaining=2),
                    dict(current=dict(counters, index='private'))):
            with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_response'):
                watch_jobs._staged_counts(dict(staged, **bad))
