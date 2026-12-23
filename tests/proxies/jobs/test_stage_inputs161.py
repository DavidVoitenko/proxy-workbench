"""Authenticated staging shortcuts, offline status and replay over loopback HTTP."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.jobs import stage_inputs as stage, watch as watch_jobs
from tests.proxies.jobs import test_stage_inputs157 as fixture


class ResumeUpload(unittest.TestCase):
    setUp = fixture.LocalUpload.setUp
    start_server = fixture.LocalUpload.start_server
    stop_server = fixture.LocalUpload.stop_server
    command = fixture.LocalUpload.command
    review = fixture.LocalUpload.review

    def drop_reply(self, submit, number):
        handler = self.server.RequestHandlerClass
        send = handler._send
        writes = []

        def intercept(request, response, **kwargs):
            if response.status == 202:
                writes.append((request.headers['Idempotency-Key'], response.json()['local_input_id']))
                if len(writes) == number:
                    request.close_connection = True
                    return
            return send(request, response, **kwargs)

        with patch.object(handler, '_send', intercept):
            self.command(*submit, error='api_unavailable')
        self.assertEqual(len(writes), number)
        return writes

    def test_large_lost_reply_status_and_replay_skip_acknowledged_rows(self):
        # Four 1 MiB parts and a short second file. Drop the fourth HTTP response
        # after the server has committed the part, before sending even the headers.
        block = (fixture.FIRST.encode().ljust(31) + b'\n') * 32768
        self.one.write_bytes(block * 3 + block.replace(b'8080', b'8081'))
        submit = self.review()
        writes = self.drop_reply(submit, 4)
        snapshot = self.resume.read_bytes()
        stamp = self.resume.stat()
        for hidden in (fixture.FIRST, fixture.SECRET, str(self.one)):
            self.assertNotIn(hidden.encode(), snapshot)

        content = stage._content
        parsed = []

        def count(raw, first, private):
            self.assertNotIn(fixture.FIRST.encode(), raw)
            parsed.append(len(raw))
            return content(raw, first, private)

        with patch.object(stage, '_content', count):
            with patch.object(watch_jobs, '_api_client', side_effect=AssertionError):
                status = self.command(*submit, '--status')
            self.assertEqual((status['state'], status['acknowledged_parts'], status['remaining_parts'],
                              status['pending_reply']), ('incomplete', 3, 2, True))
            self.assertNotIn('local_input_ids', status)
            self.assertEqual(self.resume.read_bytes(), snapshot)
            self.assertTrue(os.path.samestat(stamp, self.resume.stat()))
            self.assertEqual(parsed, [len(block), self.two.stat().st_size])
            result = self.command(*submit)
        self.assertEqual(result['local_input_ids'][:4], [w[1] for w in writes])
        self.assertEqual((result['parts'], result['rows'], result['candidates']), (5, 131073, 5))
        self.assertEqual(len(list((self.data / 'run-inputs').glob('*.txt'))), 5)
        with patch.object(stage, '_content', side_effect=AssertionError), \
                patch.object(watch_jobs, '_api_client', side_effect=AssertionError):
            self.assertEqual(self.command(*submit), result)
            status = self.command(*submit, '--status')
        self.assertEqual((status['state'], status['acknowledged_parts'], status['remaining_parts'],
                          status['pending_reply']), ('staged', 5, 0, False))

    def test_same_size_edit_in_confirmed_part_comment_or_tail_blocks_all_requests(self):
        self.args.extend(['--chunk-kib', '64'])
        # A comment-only chunk contributes to the file hash but has no receipt.
        self.one.write_bytes((b'# note\r\n' * 8192) + self.one.read_bytes()[3:])
        submit = self.review()
        self.drop_reply(submit, 2)
        original = self.resume.read_bytes()
        with patch.object(watch_jobs, '_api_client', side_effect=AssertionError):
            for file, before, after in ((self.one, b'note', b'NOTE'), (self.one, b'8080', b'8081'),
                                        (self.two, b'8080', b'8082')):
                raw, stamp = file.read_bytes(), file.stat()
                file.write_bytes(raw.replace(before, after, 1))
                os.utime(file, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                self.command(*submit, error='approval_changed')
                self.command(*submit, '--status', error='approval_changed')
                file.write_bytes(raw)
            self.args[2], self.args[4] = self.args[4], self.args[2]
            self.command(*submit, error='approval_changed')
            self.args[2], self.args[4] = self.args[4], self.args[2]
            self.command(*submit, '--collection', 'another', error='approval_changed')
            self.command(*submit, '--api-port', str(self.port - 1), error='approval_changed')
            self.command(*submit, '--chunk-kib', '512', error='approval_changed')
            self.args.remove('--allow-private-endpoints')
            self.command(*submit, error='invalid_endpoint')
        self.assertEqual(self.resume.read_bytes(), original)

    def test_status_needs_existing_checkpoint_and_same_key_and_signed_summaries(self):
        submit = self.review()
        self.command('--status', error='invalid_arguments')
        self.command(*submit, '--status', error='invalid_resume')
        self.assertFalse(self.resume.exists())
        self.assertFalse(self.resume.with_name('upload.json.lock').exists())
        self.command(*submit)
        with patch.object(watch_jobs, '_api_client', side_effect=AssertionError):
            with patch.dict(os.environ, PROXY_WORKBENCH_KEY='another-test-principal'):
                self.command(*submit, '--status', error='invalid_resume')
            saved = json.loads(self.resume.read_bytes())
            saved['confirmed'][0][3] += 1
            self.resume.write_text(json.dumps(saved))
            self.command(*submit, '--status', error='invalid_resume')
            self.command(*submit, error='invalid_resume')

    def test_old_pending_receipt_is_read_only_until_replayed(self):
        submit = self.review()
        writes = self.drop_reply(submit, 2)
        old = json.loads(self.resume.read_bytes())
        del old['confirmed'], old['mac']
        old['mac'] = stage._signature(fixture.SECRET, old)
        self.resume.write_text(json.dumps(old))
        with patch.object(stage, '_content', wraps=stage._content) as parse:
            self.assertEqual(self.command(*submit, '--status')['acknowledged_parts'], 1)
            self.assertEqual(parse.call_count, 2)
        self.assertEqual(json.loads(self.resume.read_bytes()), old)
        self.assertEqual(self.command(*submit)['local_input_ids'], [w[1] for w in writes])
        self.assertEqual(len(json.loads(self.resume.read_bytes())['confirmed']), 2)
        with patch.object(stage, '_content', side_effect=AssertionError):
            self.assertEqual(self.command(*submit, '--status')['acknowledged_parts'], 2)

    def test_full_128_part_receipt_fits_shared_checkpoint_limit(self):
        self.args.extend(['--input', str(self.two)] * 126)
        submit = self.review()
        result = self.command(*submit)
        self.assertEqual(len(result['local_input_ids']), 128)
        self.assertLess(self.resume.stat().st_size, watch_jobs._FILE)
        with patch.object(stage, '_content', side_effect=AssertionError):
            self.assertEqual(self.command(*submit), result)
        self.one.write_bytes((fixture.FIRST.encode().ljust(31) + b'\n') * 2049)
        self.command('--chunk-kib', '64', error='too_many_parts')
