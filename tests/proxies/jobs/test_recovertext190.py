"""One bounded integrity pass over each completed, reviewed TXT on resume."""
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import importer
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs, run_inputs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_stream322 as streams
from tests.proxies.jobs import test_wininputs154 as windows
from tests.support.offline_guard import offline_network


def stop_after_block(home):
    original = run_inputs._read

    def stop(data, identifier, size, *, consume):
        def interrupt(block):
            consume(block)
            if len(block) < size:
                os._exit(79)

        return original(data, identifier, size, consume=interrupt)

    with offline_network(), patch.object(run_inputs, '_read', stop), \
            patch.object(proxytool, 'proxy_client', side_effect=AssertionError('unexpected probe')):
        jobrunner.JobRunner(home).run_pending()


def fingerprint(home):
    return proxytool._input_fingerprint(1, proxytool.load_local_denylist(home), True, False,
                                        proxytool.DEFAULT_SOURCE_MAX_LINE_BYTES,
                                        proxytool.DEFAULT_SOURCE_MAX_CANDIDATES)


def change_tail(path):
    stamp = path.stat()
    path.chmod(0o600)
    with path.open('r+b') as handle:
        handle.seek(-1, os.SEEK_END)
        handle.write(b'!')
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    if os.name == 'posix':
        path.chmod(0o400)


@unittest.skipUnless(os.name == 'posix', 'needs descriptor-relative staging')
class Resume(unittest.TestCase):
    setUp = streams.StagedResume.setUp
    submit = streams.StagedResume.submit
    saved = streams.StagedResume.saved
    resume = streams.StagedResume.resume

    def stop_before_queue(self, *, extra=1):
        # Both files exceed one block. Only the HTTP row reaches the mock.
        host = ('x' * 55 + '.') * 3 + 'invalid'
        rows = [f'socks5://node-{i}.{host}:8080' for i in range(3000)]
        chunks = [rows[:1500], [*rows[1500:], streams.A]]
        self.size = sum(len(row) + 1 for chunk in chunks for row in chunk)
        self.ids = self.submit(*chunks, check_as_collected=False,
                               collect_budget=dict(max_bytes=self.size + extra))
        case = self.case
        case.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost seal'); END""")
        paused = case.execute('paused')
        case.conn.execute('DROP TRIGGER lose_seal')
        self.assertEqual(paused['collect']['inputs_done'], 2)
        self.assertFalse(case.checks)
        self.paths = [case.home / 'run-inputs' / (key + '.txt') for key in self.ids]
        self.assertTrue(all(path.stat().st_size > run_inputs.VERIFY_BLOCK_BYTES for path in self.paths))
        # The first completion record predates the ID-bound format.
        saved = self.saved()
        rules = fingerprint(case.home)
        rules.update(self.paths[0].read_bytes())
        saved['completed_inputs']['1'][1] = rules.hexdigest()
        case.store.save_checkpoint(case.job_id, 'collection', saved, emit=False)
        self.resume()

    def check_recovery(self, extra):
        self.stop_before_queue(extra=extra)
        with patch.object(run_inputs, '_verified_bytes', side_effect=AssertionError('unexpected snapshot')), \
                patch.object(proxytool, '_local_address', side_effect=AssertionError('already parsed')), \
                patch.object(run_inputs, '_read', wraps=run_inputs._read) as reads:
            result = self.case.execute('succeeded')
        self.assertEqual([call.args[1] for call in reads.call_args_list], self.ids)
        costs = result['collect']
        self.assertEqual((costs['bytes'], costs['raw_rows'], costs['added']), (self.size, 3001, 3001))
        self.assertEqual(costs['budget_remaining']['bytes'], extra)
        self.assertEqual(self.case.checks, [streams.A])

    def test_exact_budget(self):
        self.check_recovery(0)

    def test_spare_budget(self):
        self.check_recovery(1)

    def test_abrupt_exit_after_first_verification_block(self):
        self.stop_before_queue()
        case = self.case
        before = self.saved()
        child = subprocess.run([sys.executable, '-B', '-c',
                                'import sys; from tests.proxies.jobs.test_recovertext190 import stop_after_block; '
                                'stop_after_block(sys.argv[1])', str(case.home)],
                               cwd=Path(__file__).resolve().parents[3], capture_output=True, timeout=60)
        self.guard.collect_children()
        self.assertEqual(child.returncode, 79, child.stderr)
        beat = case.store.checkpoint(case.job_id, 'heartbeat')['at']
        case.store.recover(heartbeat_timeout_s=60, now=beat + 61)
        self.assertEqual(self.saved(), before)
        self.resume()
        with patch.object(run_inputs, '_read', wraps=run_inputs._read) as reads:
            result = case.execute('succeeded')
        self.assertEqual([call.args[1] for call in reads.call_args_list], self.ids)
        self.assertEqual(result['collect']['bytes'], self.size)
        self.assertEqual(case.checks, [streams.A])

    def test_tail_edit_unchanged_size_and_timestamp(self):
        self.stop_before_queue()
        change_tail(self.paths[-1])
        self.case.execute('failed')
        self.assertFalse(self.case.checks)

    def test_changed_rules_require_independently_verified_parser_snapshot(self):
        self.stop_before_queue()
        (self.case.home / 'denylist.txt').write_text(streams.A + '\n')
        original = run_inputs.matches_completed
        attempts = []

        def replace_before_parse(*args):
            attempts.append(original(*args))
            change_tail(self.paths[0])
            return attempts[-1]

        with patch.object(run_inputs, 'matches_completed', replace_before_parse):
            self.case.execute('failed')
        self.assertEqual(attempts, [False])
        self.assertFalse(self.case.checks)


class StorageLimit(unittest.TestCase):
    def test_full_size_reviewed_file_and_legacy_proof_read_once(self):
        # The storage limit is larger than a single API request.
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        identifier = 'job-1234567890abcdef'
        size = importer.MAX_IMPORT_BYTES
        row = b'http://' + b'x' * 45 + b'.invalid:80\n'
        content = row * (size // len(row))
        self.assertEqual(len(content), size)
        run_inputs._write(home, identifier, content)
        item = [identifier, size, hashlib.sha256(content).hexdigest(), True]
        job = SimpleNamespace(scope=SimpleNamespace(filters=dict(local_inputs=[item])))
        rules = fingerprint(home)
        current = run_inputs.completed_digest(rules, item)
        rules.update(content)
        legacy = rules.hexdigest()
        original = os.fdopen
        sizes = []

        def track(fd, mode):
            stream = original(fd, mode)
            read = stream.read

            def bounded(length):
                self.assertTrue(0 < length <= run_inputs.VERIFY_BLOCK_BYTES)
                block = read(length)
                sizes.append(len(block))
                return block

            stream.read = bounded
            return stream

        for proof in (current, legacy):
            with self.subTest(proof=proof), patch.object(os, 'fdopen', track):
                sizes.clear()
                saved = dict(completed_inputs={'1': [size, proof]})
                self.assertTrue(run_inputs.settled(home, job, saved))
                if os.name == 'posix':  # Windows uses ReadFile, covered below.
                    self.assertEqual(sum(sizes), size)
                    self.assertEqual(sizes[-1], 0)
        # Even a legacy record matching the edited tail cannot approve it.
        change_tail(home / 'run-inputs' / (identifier + '.txt'))
        forged = fingerprint(home)
        forged.update(memoryview(content)[:-1])
        forged.update(b'!')
        saved['completed_inputs']['1'][1] = forged.hexdigest()
        with self.assertRaisesRegex(jobs.Validation, 'changed'):
            run_inputs.settled(home, job, saved)


class WindowsBlocks(unittest.TestCase):
    def test_pinned_reads_check_exact_eof_and_final_acl(self):
        model = windows.InputModel(self)
        identifier = 'job-1234567890abcdef'
        block = run_inputs.VERIFY_BLOCK_BYTES
        content = b'A' * block + b'B' * block + b'C'
        run_inputs._write(model.home, identifier, content)
        rules = hashlib.sha256(b'rules')
        item = [identifier, len(content), hashlib.sha256(content).hexdigest(), True]
        proof = [len(content), run_inputs.completed_digest(rules, item)]

        def verify(raw):
            source = io.BytesIO(raw)

            def read(handle, buffer, length, count, overlapped):
                data = source.read(length)
                buffer[:len(data)] = data
                count._obj.value = len(data)
                return True

            model.kernel.ReadFile.side_effect = read
            return run_inputs.matches_completed(model.home, item, rules, proof)

        self.assertTrue(verify(content))
        calls = model.kernel.ReadFile.call_args_list
        self.assertEqual([call.args[2] for call in calls], [block, block, 2])
        self.assertTrue(all(call.args[0] is calls[0].args[0] for call in calls))
        for changed in (content[:-1], content + b'x', content[:-1] + b'x'):
            self.assertRaises(jobs.Validation, verify, changed)
        model.api.acl.side_effect = [model.api.directory, model.api.file, model.api.file, 'D:NO_ACCESS_CONTROL']
        self.assertRaisesRegex(jobs.Validation, 'unavailable', verify, content)
