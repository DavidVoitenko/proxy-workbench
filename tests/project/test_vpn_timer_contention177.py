"""One owner command while Desktop reads the current device deadlines."""
from concurrent.futures import ThreadPoolExecutor
import os
import threading
import unittest
from unittest.mock import patch

from tests.proxies.own import test_schedule177
from tests.base import test_vpn_schedule159 as devices


class ScheduleContention(unittest.TestCase):
    setUp = devices.DeviceSchedule.setUp
    post = devices.DeviceSchedule.post

    def overlap(self, first, second, *, expected=200, before_release=None):
        """Hold the first read until the next HTTP handler reaches the same lock."""
        preview = self.app.vpn_preview
        run = preview.delivery.run
        lock = preview.lock
        inside = threading.Event()
        waiting = threading.Event()
        released = threading.Event()

        def read(body, dispatch):
            result = run(body, dispatch)
            if body == first:
                inside.set()
                self.assertTrue(waiting.wait(3))
                if before_release:
                    before_release()
            return result

        def observe(**options):
            if lock.locked():
                self.assertEqual(options['timeout'], 0.1)
                waiting.set()
                # Coordinate the synthetic handoff without making this test depend
                # on the runner scheduling the first handler within the real grace.
                self.assertTrue(released.wait(3))
            return lock.acquire(**options)

        def release():
            lock.release()
            released.set()

        with patch.object(preview.delivery, 'run', read), patch.object(preview, 'lock', wraps=lock) as watched, \
                ThreadPoolExecutor(1) as pool:
            watched.acquire.side_effect = observe
            watched.release.side_effect = release
            first_response = pool.submit(self.post, first)
            self.assertTrue(inside.wait(3))
            reply = self.post(second, expected)
            first_response.result()
            self.assertTrue(waiting.is_set())
            return reply.json()

    def test_deadline_read_then_confirm_then_background_read_during_review(self):
        monitor = dict(self.request, action='exit-schedules')
        review = dict(self.request, action='exit-schedule-review')
        with patch.object(self.schedule, 'create_device_timer', wraps=self.schedule.create_device_timer) as create:
            result = self.overlap(monitor, dict(self.start, plan=dict(self.plan, interval_min=10, device_only=True)))
            create.assert_called_once()
        self.assertEqual(list(self.schedule.plans), [result['created']])
        report = self.overlap(review, monitor)
        self.assertEqual(report['exits'][0]['plans'][0]['id'], result['created'])
        self.overlap(review, {'action': 'wake-status'})
        self.overlap({'action': 'wake-status'}, review)
        self.assertIsNone(self.desk.worker)

    def test_busy_and_changed_selection_do_not_start_anything(self):
        with self.app.vpn_preview.lock:
            self.assertEqual(self.post(self.start, 409).json()['code'], 'busy')

        def replace():
            self.desk.handle('rotate', dict(ids=[self.row['id']], password='changed-synthetic-password'))

        result = self.overlap(dict(self.request, action='exit-schedules'), self.start,
                              expected=400, before_release=replace)
        self.assertEqual(result['code'], 'check_selection_changed')
        self.assertFalse(self.schedule.plans)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class RemovingTimer(unittest.TestCase):
    setUp = devices.DeviceScheduleChrome.setUp
    button = staticmethod(devices.DeviceScheduleChrome.button)

    def test_remove_while_worker_is_stopping(self):
        from playwright.sync_api import expect

        self.desk.handle('profile-save', dict(storage='session', name='Local service', target=test_schedule177.SITE))
        requests = []
        self.page.on('request', lambda r: requests.append(r.post_data_json['action'])
                     if r.url.endswith(('/personal/schedule', '/personal/vpn-preview')) else None)
        self.setup.click()
        start = self.button(self.box, 'Check every 10 minutes for this link')
        self.page.once('dialog', lambda d: d.accept())
        start.click()
        remove = self.button(self.box, 'Remove')
        expect(remove).to_be_visible()

        # Delay worker exit after the normal stop signal, without starting a network check.
        done = threading.Event()
        worker = threading.Thread(target=done.wait, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(done.set)
        schedule = self.desk.schedule
        with schedule.lock, self.desk.lock:
            identifier, = schedule.plans
            self.desk.worker = worker
            self.desk.progress = dict(checked=0, total=2, skipped=0)
            schedule.inflight = dict(plan=identifier, worker=worker, scheduled=None, last_seen=schedule.clock())
        reviews = requests.count('exit-schedule-review')
        with self.page.expect_response(lambda r: r.url.endswith('/personal/check-progress')) as progress:
            remove.click()
        self.assertTrue(progress.value.json()['running'])
        expect(self.box).to_contain_text('Schedule removed.')
        expect(remove).to_have_count(0)
        expect(start).to_be_hidden()
        self.assertTrue(self.desk.stop.is_set())
        self.assertFalse(schedule.plans)
        self.assertEqual(requests.count('exit-schedule-review'), reviews)
        done.set()
        expect(start).to_be_visible()
        self.assertEqual(requests.count('exit-schedule-start'), 1)
        self.assertEqual(requests.count('delete'), 1)
        self.assertEqual(requests.count('exit-schedule-review'), reviews + 1)
