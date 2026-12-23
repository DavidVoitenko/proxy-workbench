"""Reviewed files are always read again, even when resuming at a later file."""
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.jobs import run_inputs, stage_inputs
from tests.proxies.jobs import test_stage_inputs157 as cli
from tests.proxies.checks import test_stream322 as streams


class CanonicalUpload(unittest.TestCase):
    def setUp(self):
        self.upload = cli.LocalUpload()
        self.addCleanup(self.upload.doCleanups)
        self.upload.setUp()

    def test_only_unchanged_canonical_parts_skip_the_second_parse(self):
        case = self.upload
        case.two.write_bytes((cli.SECOND + '\n').encode())
        submit = case.review()
        first, second = case.one.read_bytes(), case.two.read_bytes()
        with patch.object(stage_inputs, '_content', wraps=stage_inputs._content) as parse:
            receipt = case.command(*submit)
        self.assertEqual([call.args[0] for call in parse.call_args_list], [first, second, first])
        staged = case.data / 'run-inputs'
        contents = [(staged / (key + '.txt')).read_text() for key in receipt['local_input_ids']]
        self.assertEqual(contents, [cli.FIRST + '\n', cli.SECOND + '\n'])

    def test_changed_canonical_part_is_never_sent(self):
        case = self.upload
        case.two.write_bytes((cli.SECOND + '\n').encode())
        submit = case.review()
        post = stage_inputs._post

        async def change(client, url, body, token=None):
            self.assertEqual(body['content'], cli.FIRST + '\n')
            reply = await post(client, url, body, token)
            if token:
                stamp = case.two.stat()
                case.two.write_bytes((cli.FIRST + '\n').encode())
                os.utime(case.two, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            return reply

        with patch.object(stage_inputs, '_post', change):
            case.command(*submit, error='input_changed')
        self.assertEqual(len(list((case.data / 'run-inputs').glob('*.txt'))), 1)


@unittest.skipUnless(os.name == 'posix', 'needs descriptor-relative staging')
class CompletedInputs(unittest.TestCase):
    setUp = streams.StagedResume.setUp
    submit = streams.StagedResume.submit
    saved = streams.StagedResume.saved
    resume = streams.StagedResume.resume

    def pause(self, *, exact=False):
        first = [streams.socks(10100), streams.socks(10101)]
        chunks = [first, first, [streams.A, streams.B]]
        self.size = sum(len(row) + 1 for chunk in chunks for row in chunk)
        self.ids = self.submit(*chunks, check_as_collected=False,
                               collect_budget=dict(max_bytes=self.size + int(not exact)))
        self.case.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost seal'); END""")
        paused = self.case.execute('paused')
        self.case.conn.execute('DROP TRIGGER lose_seal')
        self.assertEqual(paused['collect']['inputs_done'], 3)
        self.assertFalse(self.case.checks)

    def test_old_and_new_proofs_share_the_remaining_budget(self):
        self.pause()
        saved = self.saved()
        case = self.case
        # Simulate the original proof of the first file. The remaining
        # completed files should need only the mandatory integrity pass.
        content = (case.home / 'run-inputs' / (self.ids[0] + '.txt')).read_bytes()
        proof = proxytool._input_fingerprint(1, proxytool.load_local_denylist(case.home), True, False,
                                             proxytool.DEFAULT_SOURCE_MAX_LINE_BYTES,
                                             proxytool.DEFAULT_SOURCE_MAX_CANDIDATES)
        proof.update(content)
        saved['completed_inputs']['1'] = [len(content), proof.hexdigest()]
        case.store.save_checkpoint(case.job_id, 'collection', saved, emit=False)
        self.resume()
        with patch.object(proxytool, '_local_address', side_effect=AssertionError('already parsed')), \
                patch.object(proxytool, '_matches_local_input', wraps=proxytool._matches_local_input) as legacy, \
                patch.object(run_inputs, '_read', wraps=run_inputs._read) as reads:
            result = case.execute('succeeded')
        self.assertEqual([call.args[1] for call in reads.call_args_list], self.ids)
        self.assertEqual(legacy.await_count, 1)
        self.assertEqual(result['collect']['bytes'], self.size)
        self.assertEqual(result['collect']['budget_remaining']['bytes'], 1)
        self.assertEqual(result['collect']['raw_rows'], 6)
        self.assertCountEqual(case.checks, [streams.A, streams.B])

    def test_exact_budget_binds_identical_files_to_their_own_ids_and_positions(self):
        self.pause(exact=True)
        saved = self.saved()
        case = self.case
        job = case.store.job(case.job_id)
        first, second, _ = job.scope.filters['local_inputs']
        self.assertEqual(first[1:], second[1:])
        self.assertTrue(run_inputs.settled(case.home, job, saved))
        rules = proxytool._input_fingerprint(1, proxytool.load_local_denylist(case.home), True, False,
                                             proxytool.DEFAULT_SOURCE_MAX_LINE_BYTES,
                                             proxytool.DEFAULT_SOURCE_MAX_CANDIDATES)
        saved['completed_inputs']['1'][1] = run_inputs.completed_digest(rules, second)
        self.assertFalse(run_inputs.settled(case.home, job, saved))
        saved['completed_inputs']['1'] = saved['completed_inputs']['2']
        self.assertFalse(run_inputs.settled(case.home, job, saved))

    def test_same_size_edit_in_an_earlier_completed_file(self):
        self.pause()
        path = self.case.home / 'run-inputs' / (self.ids[1] + '.txt')
        stamp = path.stat()
        path.chmod(0o600)
        path.write_bytes(path.read_bytes().replace(b'10101', b'10102'))
        path.chmod(0o400)
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.resume()
        self.case.execute('failed')
        self.assertFalse(self.case.checks)

    def test_exact_budget_still_requires_private_access_to_every_file(self):
        self.pause(exact=True)
        (self.case.home / 'run-inputs' / (self.ids[-1] + '.txt')).chmod(0o600)
        self.resume()
        self.case.execute('failed')
        self.assertFalse(self.case.checks)
