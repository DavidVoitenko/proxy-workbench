"""Authenticated readers see the same saved quarantine decision as the scheduler."""
from contextlib import closing
from dataclasses import replace
import json
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.results import public_quarantine
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.jobs import test_schedule_quarantine as calendar
from tests.support import web_support as ws
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys


class DeferredProgress(unittest.TestCase):
    def setUp(self):
        run = self.run_fixture = calendar.ScheduleQuarantine()
        self.addCleanup(run.doCleanups)
        run.setUp()
        other = apiv1.Principal('other', collections=('elsewhere',), permissions=ADMIN.permissions)
        keys = FakeKeys([ADMIN, other])
        with patch.object(api, 'LegacyKeyStore', return_value=keys):
            server = api.make_api_server(run.home, host='127.0.0.1', port=0)
        worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval':.02}, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.http = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{server.server_port}',
                                                   trust_env=False, timeout=5))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.gui = self.enterContext(closing(ws.ServerFixture(run.home)))

    def read(self, job):
        path = '/v1/jobs/' + job.id
        denied = self.http.get(path, headers={'Authorization':'Bearer other'})
        self.assertEqual(denied.status_code, 404)
        response = self.http.get(path, params=dict(progress='true'),
                                 headers={'Authorization':'Bearer '+ADMIN.key_id})
        self.assertEqual(response.status_code, 200, response.text[:120])
        self.assertIn('no-store',response.headers['Cache-Control'])
        for marker in (calendar.A, calendar.B, calendar.C, 'PRIVATE-MARKER'):
            self.assertNotIn(marker, response.text)
        detail = response.json()
        desk = self.gui.client.get('/api/jobs', params=dict(timeline='recent', id=job.id))
        self.assertEqual(desk.status_code,200)
        for key in ('quarantine_skipped','quarantine_before_queue','quarantine_in_queue','quarantine_until'):
            self.assertIn(key,detail)
            self.assertEqual(detail[key], desk.json()['detail'][key])
            self.assertEqual(detail[key], desk.json()['jobs'][0]['progress'][key])
        return detail

    def test_partial_job_has_reason_and_no_fictitious_queue_entries(self):
        f = self.run_fixture
        f.history(calendar.A)
        f.schedule()
        job = f.tick()
        queued = self.read(job)
        self.assertEqual(queued['quarantine_before_queue'],1)
        self.assertNotIn('stop_reason',queued)
        f.execute(job)
        report = self.read(job)
        self.assertEqual(report['stop_reason'],'E_PUBLIC_QUARANTINE')
        self.assertEqual(report['progress']['total'],0)
        self.assertEqual((report['quarantine_in_queue'],report['quarantine_skipped']),(0,1))
        self.assertEqual(report['quarantine_until'],calendar.NOW+public_quarantine.INITIAL_DELAY)
        self.assertEqual(f.calls,[])

    def test_late_deferral_is_part_of_frozen_queue_but_not_a_measurement(self):
        f = self.run_fixture
        f.history(calendar.A)
        f.history(calendar.B, (calendar.REFUSED,calendar.REFUSED))
        f.history(calendar.C, (calendar.PASS,))
        f.schedule()
        job = f.tick()
        f.now += 1
        f.history(calendar.B, (calendar.REFUSED,), last=f.now)
        f.execute(job)
        report = self.read(job)
        self.assertEqual(report['quarantine_before_queue'],1)
        self.assertEqual(report['quarantine_in_queue'],1)
        self.assertEqual(report['quarantine_skipped'],2)
        self.assertEqual(report['progress']['total'],2)
        self.assertEqual(report['progress']['by_state']['blocked'],1)
        self.assertEqual(report['checked'],1)
        self.assertNotIn('stop_reason',report)
        self.assertEqual(f.calls,[calendar.C])

    def test_invalid_checkpoint_and_foreign_details_cannot_invent_a_reason(self):
        f = self.run_fixture
        f.history(calendar.A)
        f.schedule()
        job = replace(f.tick(), state='partial')
        for bad in (True, '1', 0, -1, 2**53, 1.0, None):
            self.assertEqual(jobs.schedule_deferrals(job, dict(quarantine_skipped=bad)),{})
        for bad in (float('nan'), False, -1, 9e12, 'PRIVATE-MARKER'):
            fields = jobs.schedule_deferrals(job, dict(quarantine_until=bad, stop_reason='PRIVATE-MARKER'))
            self.assertIsNone(fields['quarantine_until'])
            self.assertNotIn('PRIVATE-MARKER',json.dumps(fields))

    def test_empty_collection_and_manual_run_do_not_claim_quarantine(self):
        f = self.run_fixture
        f.schedule()
        job = f.tick()
        f.execute(job)
        report = self.read(job)
        self.assertEqual(report['stop_reason'],'E_STATE_NO_OBSERVATION')
        self.assertEqual(report['quarantine_skipped'],0)
        self.assertIsNone(report['quarantine_until'])
        self.assertEqual(jobs.schedule_deferrals(replace(job,scope=replace(job.scope,filters={}))),{})
