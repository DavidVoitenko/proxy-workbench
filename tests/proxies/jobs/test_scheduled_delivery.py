"""Calendar -> durable check job -> publication -> continuous loopback webhook."""
from contextlib import redirect_stdout, redirect_stderr
from functools import partial
import hashlib
import io
import json
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import events as export_events
from proxy_workbench.proxies.jobs import runner as jobrunner, schedule_runtime, schedule as scheduler
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.export import test_export_event_recovery as recovery
from tests.proxies.checks.test_workbench import config


def stop():
    raise KeyboardInterrupt


class ScheduledDelivery(unittest.TestCase):
    # Share the loopback receiver, managed clock, offline guard and CLI capture.
    setUp = recovery.RecoveryTests.setUp
    run_cli = recovery.RecoveryTests.run_cli
    status = recovery.RecoveryTests.status

    def test_two_commits_between_three_second_polls(self):
        def publish(empty=False):
            keys.append(recovery.RecoveryTests.publish(self, empty=empty))

        self.assertEqual(export_events.POLL_SECONDS, 3)
        keys = []
        publish()
        self.clock.at(1, lambda: publish(empty=True))
        self.clock.at(2, publish)
        self.clock.at(7, stop)
        self.assertEqual(self.run_cli('--send')[0], 130)
        self.assertEqual(len(set(keys)), 3)
        self.assertEqual([key for _, key, _, _ in self.receiver.posts], keys)
        self.assertEqual([body['exported'] for _, _, _, body in self.receiver.posts], [3, 0, 3])
        self.assertEqual([row['event_id'] for row in self.status()['outcomes']], keys)

    def test_seven_days_of_hourly_jobs_with_daily_receiver_failure(self):
        clock = self.clock
        # The scheduler default clock is captured at import. Pass the same
        # clock explicitly for the shared runtime and its durable worker.
        self.enterContext(patch.object(time, 'time', clock.time))
        self.enterContext(patch.object(scheduler, 'Scheduler', partial(scheduler.Scheduler, clock=clock.time)))
        self.enterContext(patch.object(scheduler, 'read_system_signal', scheduler.PowerSignal.unknown))
        clock.now -= 1800
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = __main__.main(['schedule', 'add', '--name', 'hourly', '--interval', '60',
                                '--data', str(self.home), '--json'])
        self.assertEqual(rc, 0, out.getvalue())
        (self.home / 'gui-targets.json').write_text(json.dumps(config()), encoding='utf-8')
        wb = self.enterContext(proxytool.Workbench(self.home))
        endpoint = db.upsert_endpoint(wb.conn, 'http://192.0.2.1:8080')
        db.add_member(wb.conn, db.PUBLIC_COLLECTION_ID, endpoint, origin='import')
        wb.conn.commit()
        runtime = schedule_runtime.ScheduleRuntime(self.home)
        worker = jobrunner.JobRunner(self.home)
        self.assertEqual(runtime.tick()['submitted'], [])
        clock.now = clock.start
        publications = {}
        job_ids = []
        probes = []

        def respond(request):
            probes.append(str(request.url))
            return httpx.Response(200, content=b'healthy')

        def client(proxy, settings):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        self.enterContext(patch.object(proxytool, 'proxy_client', client))

        def tick():
            dispatch = runtime.tick()
            self.assertFalse(dispatch['failed'] or dispatch['skipped'], dispatch)
            self.assertEqual(len(dispatch['submitted']), 1, dispatch)
            job_id, = dispatch['submitted']
            report, = worker.run_pending()
            self.assertEqual((report['job_id'], report['state']), (job_id, 'succeeded'), report)
            job_ids.append(job_id)
            pointer = json.loads((self.root / 'current.json').read_bytes())
            name = pointer['generation']
            folder = self.root / 'generations' / name
            status = json.loads((folder / 'status.json').read_bytes())
            self.assertEqual(status['generation'], name)
            self.assertEqual(status['published_at'], clock.now)
            self.assertEqual((folder / 'proxies.txt').read_bytes().splitlines(), [b'http://192.0.2.1:8080'])
            key = hashlib.sha256(name.encode()).hexdigest()
            self.assertNotIn(key, publications)
            publications[key] = {field: status[field] for field in
                                 ('published_at', 'scope_candidates', 'checked', 'passed', 'exported')}

        for hour in range(168):
            offset = hour * 3600 + 1800
            if hour % 24 == 5:
                clock.at(offset, lambda: setattr(self.receiver, 'mode', '503'))
                clock.at(offset + 50, lambda: setattr(self.receiver, 'mode', 'up'))
            clock.at(offset, tick)
        clock.at(7 * 86400, stop)
        self.assertEqual(self.run_cli('--send')[0], 130)
        self.assertEqual(clock.now - clock.start, 7 * 86400)
        self.assertEqual(len(publications), 168)
        self.assertEqual(len(set(job_ids)), 168)
        self.assertEqual(set(probes), {'http://service.invalid/check'})
        self.assertGreaterEqual(len(probes), 168)
        runs = wb.conn.execute('SELECT state, missed, counters_json FROM schedule_run '
                               'WHERE schedule_id=? ORDER BY started_at', ('hourly',)).fetchall()
        self.assertEqual([(state, missed) for state, missed, _ in runs], [('succeeded', 0)] * 168)
        self.assertEqual([json.loads(payload)['job_id'] for _, _, payload in runs], job_ids)
        keys = list(publications)
        self.assertEqual(list(self.receiver.charged), keys)
        self.assertEqual(self.receiver.charged, publications)
        self.assertEqual(len(self.receiver.posts), 168 + 7 * 3)
        self.assertFalse(self.receiver.repeats)
        status = self.status('--limit', '500')
        self.assertEqual(status['journal'], 'ok')
        self.assertIsNone(status['backoff'])
        self.assertEqual(status['confirmed']['event_id'], keys[-1])
        outcomes = status['outcomes']
        self.assertEqual([r['event_id'] for r in outcomes if r['result'] == 'delivered'], keys)
        failures = [r for r in outcomes if r['result'] == 'delivery_failed']
        self.assertEqual([r['event_id'] for r in failures], keys[5::24])
        for failure in failures:
            attempts = [r for r in outcomes if r['event_id'] == failure['event_id']]
            self.assertEqual([(r['attempt'], r['status']) for r in attempts],
                             [(1, 503), (2, 503), (3, 503), (1, 204)])
            self.assertGreaterEqual(attempts[-1]['at'], failure['retry_at'])
