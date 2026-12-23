"""Loopback CLI upload, lost acknowledgements and recovery without publication."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, stage_inputs, watch as watch_jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import store_profile

FIRST = 'http://192.0.2.1:8080'
SECOND = 'http://192.0.2.2:8080'
SECRET = 'placeholder-never-a-real-token'


class LocalUpload(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.one, self.two = self.root / 'one.txt', self.root / 'two.txt'
        self.resume = self.root / 'upload.json'
        self.one.write_bytes(('\ufeff# hidden example\r\n' + FIRST + '\r\n' + FIRST + '\r\n\n').encode())
        self.two.write_bytes(SECOND.encode())
        self.data = self.root / 'service'
        self.data.mkdir(mode=0o700)
        with proxytool.Workbench(self.data) as app:
            self.group = db.create_collection(app.conn, 'Local')
            config = proxytool.validate_targets([{'url': 'https://service.invalid/test', 'contains': 'ok'}],
                                                 SimpleNamespace(attempts=1, timeout=2, max_bytes=128))
            store_profile(app.conn, 'fixture', config)
            app.conn.commit()
        self.user = apiv1.Principal(SECRET, collections=(self.group,),
                                    permissions=frozenset({'import.read', 'import.commit', 'jobs.submit', 'jobs.read'}))
        self.keys = FakeKeys([self.user])
        self.start_server()
        self.args = ['stage-inputs', '--input', str(self.one), '--input', str(self.two), '--collection', self.group,
                     '--api-port', str(self.port), '--allow-private-endpoints']
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_KEY=SECRET))
        self.addCleanup(self.stop_server)

    def start_server(self):
        self.service = api.WorkbenchService(self.data)
        self.server = apiv1.make_server(service=self.service, keys=self.keys, port=getattr(self, 'port', 0))
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        self.thread.start()

    def stop_server(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.service._progress_version.close()

    def command(self, *extra, error=None):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = __main__.main(self.args + list(extra))
        for hidden in (FIRST, SECOND, SECRET, 'hidden example', str(self.one)):
            self.assertNotIn(hidden, output.getvalue() + errors.getvalue())
        if error:
            self.assertEqual((code, output.getvalue()), (2, ''))
            self.assertEqual(json.loads(errors.getvalue()), {'error': error})
        else:
            self.assertEqual((code, errors.getvalue()), (0, ''))
            return json.loads(output.getvalue())

    def review(self):
        with patch.object(watch_jobs, '_api_client', side_effect=AssertionError), \
                patch.object(watch_jobs, '_api_key', side_effect=AssertionError):
            preview = self.command()
        self.assertEqual(preview['state'], 'preview')
        self.assertFalse(self.resume.exists())
        return ['--confirm', preview['approval_sha256'], '--resume', str(self.resume)]

    def test_from_module_to_one_combined_run(self):
        submit = self.review()
        child = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *self.args, *submit],
                               capture_output=True, check=False, timeout=40, text=True, cwd=Path(__file__).resolve().parents[3])
        self.assertEqual((child.returncode, child.stderr), (0, ''))
        result = json.loads(child.stdout)
        self.assertEqual(result['state'], 'staged')
        self.assertEqual((result['parts'], result['rows'], result['candidates']), (2, 3, 2))
        ids = result['local_input_ids']
        self.assertEqual(len(set(ids)), 2)
        for hidden in (FIRST, SECOND, SECRET, str(self.one), 'hidden example'):
            self.assertNotIn(hidden, child.stdout + self.resume.read_text())
        if os.name == 'posix':
            self.assertFalse(self.resume.stat().st_mode & 0o077)
        with patch.object(stage_inputs, '_post', side_effect=AssertionError):
            self.assertEqual(self.command(*submit), result)
        with proxytool.Workbench(self.data) as wb:
            self.assertEqual(wb.conn.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                                             (self.group,)).fetchone()[0], 0)
            self.assertEqual([j.kind for j in wb.jobs().jobs()], ['import', 'import'])
        with httpx.Client(base_url=f'http://127.0.0.1:{self.port}/v1/', trust_env=False,
                          headers={'Authorization': 'Bearer ' + SECRET}) as client:
            response = client.post('checks/run', headers={'Idempotency-Key': 'approved-run'}, json={
                'collection_id': self.group, 'profile_id': 'fixture', 'profile_revision': 1,
                'local_input_ids': ids, 'check_as_collected': True, 'workers': 1})
            self.assertEqual(response.status_code, 202)
            seen = []

            def probe(proxy, config):
                seen.append(proxy)
                return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'ok')),
                                         trust_env=False)

            with patch.object(proxytool, 'proxy_client', probe), patch.object(
                    proxytool, 'resolve_collect_sources', side_effect=AssertionError):
                jobrunner.JobRunner(self.data).run_pending()
            detail = client.get('jobs/' + response.json()['job_id'] + '?progress=true').json()
            self.assertEqual((detail['state'], detail['passed']), ('succeeded', 2))
            self.assertEqual(detail['staged']['candidates_saved'], 2)
            self.assertEqual(seen, [FIRST, SECOND])

    def test_restart_after_lost_reply_replays_only_unacknowledged_part(self):
        submit = self.review()
        original = stage_inputs._post
        writes = []

        async def post(client, url, body, token=None):
            reply = await original(client, url, body, token)
            if token:
                writes.append((token, body['preview_digest'], reply['local_input_id']))
                if len(writes) == 2:
                    raise httpx.ReadError('synthetic interrupted response')
            return reply

        with patch.object(stage_inputs, '_post', post):
            self.command(*submit, error='api_unavailable')
            self.stop_server()
            self.start_server()
            final = self.command(*submit)
        self.assertEqual(len(writes), 3)
        self.assertEqual(writes[1], writes[2])
        self.assertEqual(final['local_input_ids'], [entry[2] for entry in writes[:2]])
        self.assertEqual(len(list((self.data / 'run-inputs').glob('*.txt'))), 2)

    def test_expired_preview_needs_a_retry_and_preserves_known_ids(self):
        submit = self.review()
        original = stage_inputs._post

        async def expire(client, url, body, token=None):
            if token and body['content'].strip() == SECOND:
                self.service._input_review_key = b'temporary-review-key'
            return await original(client, url, body, token)

        with patch.object(stage_inputs, '_post', expire):
            self.command(*submit, error='preview_expired')
        self.assertIsNone(json.loads(self.resume.read_text())['pending'])
        first, = json.loads(self.resume.read_text())['ids']
        self.assertEqual(self.command(*submit)['local_input_ids'][0], first)

    def test_different_key_tamper_and_wrong_policy_do_not_write(self):
        submit = self.review()
        result = self.command(*submit)
        with patch.object(stage_inputs, '_post', side_effect=AssertionError):
            with patch.dict(os.environ, PROXY_WORKBENCH_KEY='changed-test-principal'):
                self.command(*submit, error='invalid_resume')
            data = json.loads(self.resume.read_text())
            data['ids'] = list(reversed(result['local_input_ids']))
            self.resume.write_text(json.dumps(data))
            self.command(*submit, error='invalid_resume')
            self.command(*submit, '--collection', 'another', error='approval_changed')
            self.command(*submit, '--api-port', str(self.port - 1), error='approval_changed')
            self.command(*submit, '--chunk-kib', '128', error='approval_changed')
            self.args.pop()
            self.command(*submit, error='invalid_endpoint')

    def test_invalid_last_record_and_a_changed_file_never_start_an_upload(self):
        submit = self.review()
        with patch.object(stage_inputs, '_post', side_effect=AssertionError):
            self.two.write_text(FIRST)
            self.command(*submit, error='approval_changed')
            self.two.write_text('http://user:' + SECRET + '@192.0.2.9:8080')
            self.command(*submit, error='invalid_endpoint')
            self.two.write_bytes(b'\xff')
            self.command(error='invalid_utf8')
            self.two.write_bytes(b' \n# no addresses')
            self.command(error='empty_input')
        self.assertFalse(self.resume.exists())

    def test_second_input_changed_after_review_is_not_sent(self):
        submit = self.review()
        original = stage_inputs._post

        async def replace(client, url, body, token=None):
            self.assertEqual(body['content'], FIRST + '\n')
            if token:
                self.two.write_bytes(FIRST.encode())
            return await original(client, url, body, token)

        with patch.object(stage_inputs, '_post', replace):
            self.command(*submit, error='input_changed')
        self.assertEqual(len(json.loads(self.resume.read_text())['ids']), 1)
        self.two.write_bytes(SECOND.encode())
        self.assertEqual(len(self.command(*submit)['local_input_ids']), 2)

    def test_split_across_crlf_and_comments_never_includes_private_notes(self):
        # The 64 KiB boundary falls immediately after the CR of the first address.
        prefix = (b'# comment\n' * 6550) + b'# padding'
        before_cr = 64 * 1024 - len(FIRST) - 1
        prefix = prefix.ljust(before_cr - 1) + b'\n'
        self.one.write_bytes(prefix + FIRST.encode() + b'\r\n' + SECOND.encode() + b'\r\n')
        self.two.write_bytes(FIRST.encode())
        self.args.extend(['--chunk-kib', '64'])
        result = self.command(*self.review())
        rows = [(self.data / 'run-inputs' / (key + '.txt')).read_text() for key in result['local_input_ids']]
        self.assertEqual(''.join(rows), FIRST + '\n' + SECOND + '\n' + FIRST + '\n')
        self.assertEqual(result['parts'], 3)
