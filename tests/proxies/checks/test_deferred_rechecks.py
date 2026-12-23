"""Desktop queue with synthetic measurements, no external addresses contacted."""
from types import SimpleNamespace
import io
import httpx
import json
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from tests.proxies.checks import test_web_row_actions as actions
from proxy_workbench.proxies.checks import engine as core
from tests.support.offline_guard import offline_network


PATH = '/api/results/recheck-queue'


class DeferredRechecks(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        # Use the same signed rows and loopback API as the immediate path.
        self.fake_client = actions.RowActions.fake_client.__get__(self)
        actions.RowActions.setUp(self)
        self.app = self.server.app
        self.worker = SimpleNamespace(poll=lambda: None, wait=lambda: 0)
        self.app.process = self.worker
        self.app.job = dict(id='test-queue', action='run')
        self.addCleanup(setattr, self.app, 'process', None)

    def signed(self, proxy=actions.A):
        return dict(actions.RowActions.body(self, 'recheck', proxy), job=self.app.job['id'])

    def queue(self, body, status=200):
        response = self.client.post(PATH, json=body)
        self.assertEqual(response.status_code, status, response.text)
        self.assertNotIn('private-marker', response.text)
        return response.json()

    def finish(self, code=0):
        self.worker.wait = self.worker.poll = lambda: code
        self.app._wait(self.worker)
        return self.client.get('/api/state').json()['pending_rechecks']

    def test_waits_until_exit_then_uses_one_job_and_only_selected_rows(self):
        a,b = self.signed(),self.signed(actions.B)
        self.assertEqual(self.queue(a)['waiting'], 1)
        self.assertEqual(self.queue(a)['waiting'], 1)
        self.assertEqual(self.queue(b)['waiting'], 2)
        self.assertFalse(self.calls)
        state = self.client.get('/api/state').json()['pending_rechecks']
        self.assertNotIn(actions.A, json.dumps(state))
        self.assertEqual(state['waiting'], 2)
        pointer = self.home/'exports'/'current.json'
        before = pointer.read_bytes()
        done = self.finish()
        self.assertEqual((done['done'], done['skipped'], done['waiting']), (2, 0, 0))
        self.assertCountEqual([c[0] for c in self.calls], [actions.A, actions.B]*len(self.config['targets']))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)
        self.assertEqual(pointer.read_bytes(), before)
        self.queue(a, 400)

    def test_refuses_missing_or_changed_signature_and_wrong_job(self):
        body = self.signed()
        for bad in (dict(job='previous'), dict(detail_token='0'*64), dict(scope='page'),
                    dict(proxies=[actions.A,actions.B]), dict(op='copy'), dict(note='private-marker')):
            self.queue(dict(body, **bad), 400)
        self.assertEqual(self.client.post(PATH,json=body,headers={'X-Workbench-Token':''}).status_code,403)
        self.assertIsNone(self.finish())
        self.assertFalse(self.calls)

    def test_explicit_cancellation_does_not_stop_the_parent_scan(self):
        self.queue(self.signed())
        self.queue(dict(job='stale', op='cancel'), 400)
        summary = self.queue(dict(job='test-queue', op='cancel'))
        self.assertEqual((summary['waiting'],summary['skipped']), (0,1))
        self.assertTrue(self.app.running())
        self.finish()
        self.assertFalse(self.calls)

    def test_failed_exit_does_not_trigger_network_activity(self):
        self.queue(self.signed())
        self.assertEqual(self.finish(2)['skipped'], 1)
        self.assertFalse(self.calls)

    def test_stop_cancels_waiting_checks_even_if_the_child_exits_cleanly(self):
        self.queue(self.signed())
        self.assertTrue(self.client.post('/api/stop', json={}).json()['stopping'])
        self.assertEqual(self.finish()['skipped'], 1)
        self.assertFalse(self.calls)

    def test_profile_changed_while_waiting_does_not_probe(self):
        self.queue(self.signed())
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.timeout',3)")
        self.conn.commit()
        self.assertEqual(self.finish()['skipped'], 1)
        self.assertFalse(self.calls)

    def test_full_queue_and_late_denylist(self):
        a, b = self.signed(), self.signed(actions.B)
        self.queue(a)
        with patch.object(gui, 'MAX_DEFERRED_RECHECKS', 1):
            self.assertTrue(self.queue(b)['full'])
        (self.home/'denylist.txt').write_text(actions.A)
        self.assertEqual(self.finish()['skipped'], 1)
        self.assertFalse(self.calls)

    def test_replaced_measurement_is_not_overwritten(self):
        self.queue(self.signed())
        with self.conn:
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.score',1) WHERE proxy=?", (actions.A,))
        self.assertEqual(self.finish()['skipped'], 1)
        self.assertFalse(self.calls)

    def test_metadata_write_failure_releases_busy_state_and_cancels_batch(self):
        self.queue(self.signed())
        log = self.app.log_handle = io.BytesIO()
        with patch.object(core, 'atomic', side_effect=OSError('private-marker')):
            summary = self.finish()
        self.assertTrue(log.closed)
        self.assertFalse(self.app.running())
        self.assertEqual(summary['skipped'], 1)
        self.assertFalse(self.calls)

    def test_internal_failure_keeps_the_existing_verdict(self):
        self.queue(self.signed())
        before = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        with patch.object(core, 'check_proxy', side_effect=RuntimeError('private-marker')):
            summary = self.finish()
        self.assertEqual((summary['done'], summary['skipped']), (0, 1))
        self.assertEqual(dict(self.conn.execute('SELECT proxy,payload FROM results')), before)

    def test_stop_after_first_response_cannot_start_the_next_target(self):
        self.app.job['action'] = 'scan'
        self.queue(self.signed())
        before = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        def client(proxy, config):
            def answer(request):
                self.calls.append(proxy)
                self.app.stop()
                return httpx.Response(200, content=b'Example')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)
        with patch.object(core, 'proxy_client', client):
            summary = self.finish()
        self.assertEqual(self.calls, [actions.A])
        self.assertEqual(summary['done'], 0)
        self.assertEqual(dict(self.conn.execute('SELECT proxy,payload FROM results')), before)

    def test_filter_cannot_authorize_another_collection(self):
        with self.conn:
            group = db.create_collection(self.conn, 'other')
            db.add_member(self.conn, group, db.endpoint_id(actions.A))
        query = dict(view='all', collection=group)
        data = self.client.get('/api/results', params=dict(query, detail_tokens=1)).json()
        row = next(item for item in data['rows'] if item['proxy'] == actions.A)
        self.queue(dict(self.signed(), query=query, detail_token=row['detail_token'],
                        scope_digest=data['scope_digest']), 400)
        self.assertIsNone(self.finish())
        self.assertFalse(self.calls)
