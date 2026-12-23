"""Private result snapshots through the CLI against a real loopback control API."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs, watch as watch_jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import add_candidate, store_profile, store_result


OWNER = 'pwk_synthetic_private_reader'
FIRST = 'http://192.0.2.1:8001'
SECOND = 'http://192.0.2.2:8002'


class PrivateWatch(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(proxytool.Workbench(self.home))
        self.conn = wb.conn
        self.store = wb.jobs()
        self.group = db.create_collection(self.conn, 'Local')
        config = dict(targets=[dict(url='https://service.invalid/ready')])
        store_profile(self.conn, 'personal', config)
        endpoints = [add_candidate(self.conn, addr, collection_id=self.group, origin='manual')
                     for addr in (FIRST, SECOND)]
        scope = jobs.Scope(self.group, 'personal', 1, jobrunner._sample_profile_digest(config),
                           filters=dict(find_request='fixture', no_sources=True, countries=[], protocol='http', want=2))
        self.job = self.store.submit('run', scope, (jobs.QueueItem(e, access_id=proxytool.PUBLIC_ACCESS_ID,
                                                                  access_revision=1) for e in endpoints)).id
        self.store.start(self.job)
        self.now = int(time.time()) - 60
        read = frozenset({'jobs.read', 'read.results', 'read.results.detail'})
        self.keys = FakeKeys([apiv1.Principal(OWNER, permissions=read, collections=(self.group,)),
                              apiv1.Principal('foreign', permissions=read, collections=('another',)),
                              apiv1.Principal('limited', permissions=read - {'read.results.detail'})])
        service = api.WorkbenchService(self.home, clock=lambda: self.now)
        self.addCleanup(service._progress_version.close)
        self.addCleanup(service._close_stream_reader)
        self.server = apiv1.make_server(service=service, keys=self.keys, port=0)
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def complete(self, addr, lifetime=600):
        endpoint = db.endpoint_id(addr)
        self.store.claim(self.job, item_id=endpoint)
        row = dict(endpoint_id=endpoint, checked_at=self.now-10, valid_until=self.now+lifetime,
                   check_passed=True, min_target_reliability=1.0, job_id=self.job, note='private-note')
        body = store_result(self.conn, ('personal', addr, row), collection_id=self.group, job_id=self.job)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'none',1)",
                          (endpoint, endpoint))
        self.conn.execute("INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,profile_id,"
                          "profile_revision,started_at,verdict) VALUES (?,?,?,?,1,'personal',1,?,?)",
                          (endpoint, self.job, endpoint, endpoint, row['checked_at'], json.dumps(body)))
        self.conn.execute("UPDATE results SET observation_id=? WHERE endpoint_id=?", (endpoint, endpoint))
        self.store.finish_item(self.job, endpoint, 'done', observation_id=endpoint)
        self.conn.commit()

    def cli(self, *args, key=OWNER, expected=0, after=None):
        out, err = StringIO(), StringIO()
        send = httpx.AsyncClient.send
        self.polls = []

        async def record(client, request, **kwargs):
            response = await send(client, request, **kwargs)
            if request.url.path == '/v1/jobs/' + self.job:
                wait = b'&wait_s=1' if request.headers.get('if-none-match') else b''
                minimum = args[args.index('--min-valid-seconds') + 1] if '--min-valid-seconds' in args else '0'
                valid = b'&min_valid_seconds=' + minimum.encode() if int(minimum) else b''
                self.assertEqual(request.url.query, b'progress=true&matches=true' + valid + wait)
                self.polls.append((response.status_code, request.headers.get('if-none-match'),
                                   response.headers.get('etag')))
                if after:
                    after(len(self.polls))
            return response

        with (patch.dict(os.environ, PROXY_WORKBENCH_KEY=key), patch.object(httpx.AsyncClient, 'send', record),
              redirect_stdout(out), redirect_stderr(err)):
            result = __main__.main(['watch-jobs', '--api-port', str(self.server.server_port),
                                    '--job', self.job, '--max-requests', '6', '--retries', '0', '--wait-s', '1', *args])
        output, error = out.getvalue(), err.getvalue()
        self.assertEqual(result, expected, error)
        for marker in (OWNER, 'private-note', 'service.invalid', 'find_request', 'W/"'):
            self.assertNotIn(marker, output + error)
        self.assertNotIn('192.0.2.', error)
        self.assertEqual(bool(error), bool(expected))
        return [json.loads(line) for line in output.splitlines()]

    def test_partial_304_then_commit_and_expiry_with_independent_result_resume(self):
        self.complete(FIRST)
        cursor = self.home / 'reader.cursor'

        def advance(n):
            if n == 2:
                self.now += 600
                self.complete(SECOND)
                self.store.finish(self.job)

        # The second observation is a fresh one according to both clocks.
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.side_effect = lambda: self.now
            rows = self.cli('--matches', '--resume', str(cursor), '--format', 'jsonl', after=advance)
        self.assertEqual([status for status, _, _ in self.polls], [200, 304, 200])
        tag = self.polls[0][2]
        self.assertRegex(tag, r'^W/"[a-f0-9]{32}"$')
        self.assertEqual(self.polls[1], (304, tag, tag))
        self.assertEqual(self.polls[2][1], tag)
        self.assertEqual([r['type'] for r in rows], ['matches', 'check.result'] * 2)
        self.assertEqual([r['items'][0]['proxy'] for r in rows[::2]], [FIRST, SECOND])
        self.assertTrue(all(r['found'] == r['missing'] == 1 for r in rows[::2]))
        self.assertLess(rows[1]['seq'], rows[3]['seq'])
        self.assertNotIn('192.0.2.', json.dumps(rows[1::2]))
        saved = cursor.read_text()
        for marker in (OWNER, '192.0.2.', 'matches', tag):
            self.assertNotIn(marker, saved)
        self.assertEqual(self.cli('--resume', str(cursor), '--format', 'jsonl'), [])
        self.assertEqual(self.polls, [])

    def test_untagged_refresh_and_expired_in_transit(self):
        self.complete(FIRST, lifetime=1)

        def advance(n):
            if n == 1:
                (self.home / 'denylist.txt').write_text('')
            elif n == 2:
                self.store.finish(self.job)

        rows = self.cli('--matches', after=advance)
        self.assertEqual([r['type'] for r in rows], ['matches', 'progress', 'results', 'progress'])
        self.assertEqual(rows[0]['items'], [])
        self.assertEqual(rows[0]['missing'], 2)
        self.assertNotIn(FIRST, json.dumps(rows))
        self.assertIsNotNone(self.polls[0][2])
        self.assertEqual(self.polls[1], (200, self.polls[0][2], None))
        self.assertEqual(self.polls[2], (200, None, None))

    def test_opt_in_and_collection_and_detail_permissions(self):
        self.complete(FIRST)
        self.store.finish(self.job)
        self.assertEqual(self.cli('--matches', '--job', 'job-ff00ff00ff00ff00', expected=2), [])
        self.assertEqual(self.polls, [])
        for key in ('limited', 'foreign'):
            self.assertEqual(self.cli('--matches', key=key, expected=2), [])
            self.assertIn(self.polls[0][0], (403, 404))
        rows = self.cli()
        self.assertEqual(self.polls, [])
        self.assertEqual([r['type'] for r in rows], ['progress', 'results'])
        self.assertNotIn(FIRST, json.dumps(rows))

    def test_revocation_stops_polling_without_replay(self):
        self.complete(FIRST)

        def revoke(n):
            if n == 2:
                del self.keys.principals[OWNER]

        rows = self.cli('--matches', expected=2, after=revoke)
        self.assertEqual([status for status, _, _ in self.polls], [200, 304, 401])
        self.assertEqual([r['type'] for r in rows], ['matches', 'progress', 'results'])
        self.assertEqual(json.dumps(rows).count(FIRST), 1)


class SnapshotValidation(unittest.TestCase):
    def test_malformed_snapshot_fails_before_printing_any_address(self):
        scope = dict(collection_id='private', profile_id='personal', profile_revision=1)
        item = dict(proxy=FIRST, checked_at=1, valid_until=time.time()+300, reused=False)
        snapshot = dict(as_of=2, found=2, missing=0, reused=0, items=[item, dict(item, proxy=SECOND)])
        detail = dict(id='job-1', kind='run', state='running', **scope, matches=snapshot,
                      scope=dict(**scope, filters=dict(no_sources=True, find_request='fixture')),
                      progress=dict(last_seq=3, by_state=dict(done=2), total=2, finished=2, unfinished=0))
        out = StringIO()
        for bad in (dict(detail, id='job-2'), dict(detail, collection_id='another'),
                    dict(detail, matches=dict(snapshot, reused=1)),
                    dict(detail, matches=dict(snapshot, items=[item, item])),
                    dict(detail, matches=dict(snapshot, items=[item, dict(item, proxy='http://user:pw@host:80')]))):
            with self.assertRaises(watch_jobs.WatchError):
                watch_jobs._private_progress(json.dumps(bad).encode(), 'job-1', 0, out, None)
        self.assertEqual(out.getvalue(), '')
