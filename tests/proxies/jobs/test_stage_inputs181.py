"""Stage, charge a rolled-back batch and continue a private run over loopback HTTP."""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, stage_inputs, watch as watch_jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.jobs import test_stage_inputs157 as cli, test_stage_inputs161 as upload
from tests.support.offline_guard import offline_network


def stop_after_rollback(home, job):
    commit = db._Connection.commit

    def stop(conn):
        commit(conn)
        row = conn.execute("SELECT state FROM job WHERE id=?", (job,)).fetchone()
        if row and row[0] == 'paused':
            os._exit(79)

    with offline_network(), patch.object(db._Connection, 'commit', stop), \
            patch.object(proxytool, 'proxy_client', side_effect=AssertionError('early check')):
        jobrunner.JobRunner(home).run_pending()


class RetryPlan(unittest.TestCase):
    setUp = cli.LocalUpload.setUp
    start_server = cli.LocalUpload.start_server
    stop_server = cli.LocalUpload.stop_server
    command = cli.LocalUpload.command
    review = cli.LocalUpload.review
    drop_reply = upload.ResumeUpload.drop_reply

    def test_normalized_plan_survives_lost_reply_and_can_be_revised_offline(self):
        submit = self.review()
        size = len(cli.FIRST) + 1
        self.assertNotEqual(size, self.one.stat().st_size)
        plan = dict(largest_part_bytes=size, reserve_bytes=2 * size, retry_parts=2,
                    collect_budget=dict(max_bytes=4 * size))
        self.assertEqual(self.command('--retry-parts', '2')['retry_plan'], plan)
        self.drop_reply([*submit, '--retry-parts', '2'], 2)
        self.assertEqual(self.command(*submit, '--status')['retry_plan'], plan)
        receipt = self.command(*submit)
        self.assertEqual(receipt['retry_plan'], plan)
        with patch.object(stage_inputs, '_content', side_effect=AssertionError), \
                patch.object(watch_jobs, '_api_client', side_effect=AssertionError):
            self.command(*submit, '--status', '--retry-bytes', '7', error='invalid_arguments')
            self.assertEqual(self.command(*submit), receipt)
            revised = self.command(*submit, '--retry-bytes', '7')
            self.assertEqual(revised['local_input_ids'], receipt['local_input_ids'])
            self.assertEqual(revised['retry_plan']['collect_budget'], dict(max_bytes=2 * size + 7))
            self.assertEqual(self.command(*submit), revised)
        saved = json.loads(self.resume.read_bytes())
        saved['reserve']['bytes'] += 1
        self.resume.write_text(json.dumps(saved))
        self.command(*submit, error='invalid_resume')

    def test_invalid_plans_cannot_write_or_send(self):
        with patch.object(watch_jobs, '_api_client', side_effect=AssertionError):
            for args in (['--retry-bytes', '-1'], ['--retry-parts', '-1'], ['--retry-bytes', str(2**53)],
                         ['--retry-bytes', '0', '--retry-parts', '1'], ['--run-budget', 'job-' + '0' * 16]):
                self.command(*args, error='invalid_arguments')
            self.assertFalse(self.resume.exists())

    def balance(self, job, **kwargs):
        with patch.object(self, 'args', ['stage-inputs', '--collection', self.group, '--api-port', str(self.port),
                                         '--run-budget', job]):
            return self.command(**kwargs)

    def test_one_snapshot_without_a_byte_cap_and_inconsistent_responses(self):
        receipt = self.command(*self.review())
        ids = receipt['local_input_ids']
        with httpx.Client(base_url=f'http://127.0.0.1:{self.port}/v1/', trust_env=False,
                          headers={'Authorization': 'Bearer ' + cli.SECRET}) as client:
            response = client.post('checks/run', headers={'Idempotency-Key': 'uncapped'}, json=dict(
                collection_id=self.group, profile_id='fixture', profile_revision=1, local_input_ids=ids))
            self.assertEqual(response.status_code, 202)
            job = response.json()['job_id']
            detail = client.get(f'jobs/{job}?progress=true&eta=true').json()
        with patch.object(stage_inputs, '_open', side_effect=AssertionError), \
                patch.object(stage_inputs, '_post', side_effect=AssertionError):
            balance = self.balance(job)
            self.assertEqual(balance['required_max_bytes'], receipt['input_bytes'])
            for field in ('max_bytes', 'budget_bytes_remaining', 'budget_shortfall_bytes', 'reserve_bytes_remaining'):
                self.assertIsNone(balance[field])
            self.balance('../jobs', error='invalid_arguments')
            self.balance(ids[0], error='request_refused')
            with patch.object(self, 'group', 'different'):
                self.balance(job, error='job_unavailable')
            self.keys.principals[cli.SECRET] = replace(self.user, permissions=self.user.permissions - {'jobs.read'})
            self.balance(job, error='access_denied')
        for invalid in [dict(collect=dict(bytes=True)), dict(collect=dict(bytes=0, inputs_total=3)),
                        dict(staged=dict(detail['staged'], bytes_remaining=1)),
                        dict(collect=dict(bytes=0, budget_remaining=dict(bytes=10)))]:
            with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_response'):
                stage_inputs._balance(detail | invalid, job, self.group)

    @unittest.skipUnless(os.name == 'posix', 'uses a POSIX subprocess and staged inputs')
    def test_crash_and_exact_replay_after_second_file_rollback(self):
        self.keys.principals[cli.SECRET] = replace(self.user, permissions=self.user.permissions | {'jobs.control'})
        rows = [f'socks5://192.0.2.1:{port}' for port in range(10000, 13200)]
        third = self.root / 'third.txt'
        third.write_text(cli.SECOND)
        self.args.extend(['--input', str(third)])
        self.two.write_text('\n'.join(rows))
        submit = self.review()
        receipt = self.command(*submit, '--retry-parts', '1')
        total = receipt['input_bytes']
        ids = receipt['local_input_ids']
        lost = sum(len(row) + 1 for row in rows[1024:2048])
        saved = len(cli.FIRST) + 1 + sum(len(row) + 1 for row in rows[:1024])
        checked = []

        def probe(proxy, config):
            checked.append(proxy)
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'ok')),
                                     trust_env=False)

        with httpx.Client(base_url=f'http://127.0.0.1:{self.port}/v1/', trust_env=False,
                          headers={'Authorization': 'Bearer ' + cli.SECRET}) as client, \
                proxytool.Workbench(self.data) as app:
            def start(key, budget):
                response = client.post('checks/run', headers={'Idempotency-Key': key}, json=dict(
                    collection_id=self.group, profile_id='fixture', profile_revision=1, local_input_ids=ids,
                    protocol='http', workers=1, collect_budget=budget))
                self.assertEqual(response.status_code, 202)
                return response.json()['job_id']

            for name, budget in [('exact', dict(max_bytes=total)), ('reserved', receipt['retry_plan']['collect_budget'])]:
                job = start(name, budget)
                self.assertEqual(self.balance(job)['budget_bytes_remaining'], budget['max_bytes'])
                app.conn.execute("""CREATE TRIGGER lose_batch BEFORE INSERT ON checkpoint
                    WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.raw_rows')>=2049
                    BEGIN SELECT RAISE(ROLLBACK, 'lost batch'); END""")
                child = subprocess.run([sys.executable, '-B', '-c',
                                        'import sys; from tests.proxies.jobs.test_stage_inputs181 import stop_after_rollback; '
                                        'stop_after_rollback(*sys.argv[1:])', str(self.data), job],
                                       cwd=Path(__file__).resolve().parents[3], capture_output=True, timeout=60)
                self.assertEqual(child.returncode, 79, child.stderr)
                app.conn.execute('DROP TRIGGER lose_batch')
                self.stop_server()
                self.start_server()
                snapshot = self.balance(job)
                self.assertEqual(snapshot['state'], 'paused')
                self.assertEqual(snapshot['input_bytes'], total)
                self.assertEqual(snapshot['bytes_saved'], saved)
                self.assertEqual(snapshot['bytes_remaining'], total - saved)
                self.assertEqual(snapshot['extra_charged_bytes'], lost)
                self.assertEqual(snapshot['required_max_bytes'], total + lost)
                self.assertEqual(snapshot['budget_bytes_remaining'], budget['max_bytes'] - saved - lost)
                self.assertNotIn(ids[0], json.dumps(snapshot))
                if name == 'exact':
                    self.assertEqual(snapshot['budget_shortfall_bytes'], lost)
                    self.assertNotIn('resume_request', snapshot)
                    continue
                self.assertEqual(snapshot['budget_shortfall_bytes'], 0)
                self.assertEqual(snapshot['reserve_bytes_remaining'], budget['max_bytes'] - total - lost)
                request = snapshot['resume_request']
                response = client.request(request['method'], f'http://127.0.0.1:{self.port}' + request['path'],
                                          headers={'Idempotency-Key': 'resume'}, json=request['body'])
                self.assertEqual(response.status_code, 200)
                with patch.object(proxytool, 'proxy_client', probe), patch.object(
                        proxytool, '_local_address', wraps=proxytool._local_address) as parse:
                    jobrunner.JobRunner(self.data).run_pending()
                self.assertEqual([call.args[0].strip() for call in parse.call_args_list], [*rows[1024:], cli.SECOND])
                final = self.balance(job)
                self.assertEqual((final['state'], final['bytes_remaining']), ('succeeded', 0))
                self.assertEqual((final['charged_bytes'], final['extra_charged_bytes']), (total + lost, lost))
                self.assertEqual(final['budget_bytes_remaining'], snapshot['reserve_bytes_remaining'])
                self.assertNotIn('resume_request', final)
                self.assertCountEqual(checked, [cli.FIRST, cli.SECOND])
                self.assertEqual({row[0] for row in proxytool.collection_candidates(app.conn, self.group)},
                                 {cli.FIRST, *rows, cli.SECOND})
