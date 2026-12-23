"""Desktop signed limits with synthetic releases, private fixtures and simulated HTTPS."""
from contextlib import closing, nullcontext
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.sites.regions import presets as region_presets
from tests.web.api import test_outage323 as check  # noqa: F401  (opens the further tools)
from tests.sites.regions import test_quick_find_region169 as regional  # noqa: F401  (opens the further tools)
from tests.support import web_support  # noqa: F401  (opens the further tools)


class DesktopRegional(unittest.TestCase):
    client = regional.RegionalSearch.client
    write = regional.RegionalSearch.write
    payload = regional.RegionalSearch.payload
    install = regional.RegionalSearch.install
    segment = check.Recovery.segment

    def setUp(self):
        regional.RegionalSearch.setUp(self)
        self.app.collection_write = lambda: nullcontext(self.conn)
        self.pin = self.home / 'region-publisher.pub'
        self.pin.write_text(self.key, encoding='ascii')
        self.request = dict(collection_id=self.group, profile_id='fixture', profile_revision=1,
                            max_items=5, want=3, workers=3, rate=100, deadline=15, max_requests=32,
                            max_bytes=32768, region=dict(country='DE', revision=7))

    def send(self, action, **data):
        return collection_find.handler(self.app, dict(action=action, **data))

    def preview(self):
        result = self.send('region_preview', **self.request)
        self.assertTrue(result['ok'], result)
        return result

    def start(self):
        reply = self.send('start', **self.request, review=self.preview()['review'], confirm=True, confirm_region=True)
        self.assertTrue(reply['ok'], reply)
        self.job = reply['job_id']
        return self.job

    def resume(self):
        report = self.send('result', job_id=self.job)
        return dict(job_id=self.job, last_seq=report['last_seq'], confirm=True, confirm_region=True,
                    review=report['review'])

    def test_preview_and_exact_approval(self):
        catalog = self.send('options')['region']
        self.assertEqual((catalog['countries'], catalog['revision']), (['DE', 'NL'], 7))
        view = self.preview()
        self.assertEqual(view['region']['warning']['ru'], 'Проверьте лимиты.')
        self.assertEqual(view['region']['effective'], self.options)
        self.assertNotIn(self.key, json.dumps([catalog, view]))
        request = dict(self.request, confirm=True, confirm_region=True, review=view['review'])
        for override in (dict(confirm_region=1), dict(confirm=False), dict(review=''), dict(rate=99),
                         dict(region=dict(country='NL', revision=7)), dict(max_items=501)):
            self.assertFalse(self.send('start', **dict(request, **override))['ok'])
        for action in ('saved', 'wizard', 'region_preview'):
            self.assertFalse(self.send(action, **request)['ok'])
        self.install(8)
        self.assertEqual(self.send('start', **request)['code'], 'region_changed')
        self.assertFalse(self.calls or self.store.jobs())

    def test_worker_and_restart_keep_limits_and_budget_even_without_global_pause(self):
        key = self.start()
        self.assertNotIn(self.key, self.store.job(key).scope.canonical())
        first = self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private'), 'paused')
        self.assertEqual((first['checked'], first['requests']), (1, 8))
        self.app._collection_find_job = None
        self.assertEqual(self.send('options')['current'], key)
        time.sleep(.04)
        request = self.resume()
        self.assertFalse(self.send('resume', job_id=key, confirm=True, last_seq=request['last_seq'])['ok'])
        self.assertFalse(self.send('resume', **dict(request, review='wrong'))['ok'])
        self.assertTrue(self.send('resume', **request)['ok'])
        done = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual((done['checked'], done['requests'], done['budget_remaining']['requests']), (3, 12, 20))
        self.assertLess(done['budget_remaining']['seconds'], first['budget_remaining']['seconds'])
        self.assertEqual(done['budget_remaining']['bytes'], 32768 - done['bytes'])
        self.assertEqual(self.calls, [(i, s) for i in (1, 2) for s in (1, 2)])
        self.assertEqual(set(self.seen), {(2, 2048, 'workbench')})
        report = self.send('result', job_id=key)
        self.assertEqual((report['found'], report['region']['effective']), (3, self.options))
        cfg = json.loads(self.conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()[0])
        self.assertEqual((cfg['timeout'], cfg['max_bytes']), (6, 8192))

    def test_crash_charges_restricted_inflight_reservation_once(self):
        key = self.start()
        program = """
import os, sys
from pathlib import Path
from proxy_workbench.proxies.jobs import runner as jobrunner; from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
async def stopped(*args):
    os._exit(92)
with offline_network():
    proxytool.check_proxy = stopped
    jobrunner.JobRunner(Path(sys.argv[1])).run_pending()
"""
        crash = subprocess.run([sys.executable, '-B', '-c', program, str(self.home)],
                               capture_output=True, timeout=20)
        self.assertEqual(crash.returncode, 92, crash.stderr)
        self.assertEqual(self.store.recover(heartbeat_timeout_s=0).jobs, (key,))
        self.assertTrue(self.send('resume', **self.resume())['ok'])
        state = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual((state['requests'], state['bytes']), (8, 2 * 2048 + 12))
        self.assertTrue(state['conservative'])
        self.assertEqual(len(self.calls), 6)

    def test_stricter_settings_win_and_a_larger_queue_cannot_raise_the_response_limit(self):
        self.request.update(want=1, max_items=1, rate=5, workers=2)
        view = self.preview()['region']
        self.assertEqual(view['effective'], dict(self.options, rate=5))
        self.start()
        result = self.segment(lambda i, s: httpx.Response(200, content=b'x' * 4096), 'succeeded')
        self.assertEqual((result['requests'], result['bytes'], result['found']), (2, 4096, 0))

    def test_refuse_new_revision_before_dispatch_and_after_pause(self):
        key = self.start()
        before = self.store.checkpoint(key, 'execution')
        self.install(8)
        self.segment(lambda i, s: 200, 'paused')
        self.assertTrue(self.send('result', job_id=key)['region']['unavailable'])
        self.assertEqual(self.store.checkpoint(key, 'execution'), before)
        self.assertFalse(self.calls)

    def test_update_between_targets_and_while_paused(self):
        key = self.start()

        def change(i, s):
            self.install(8)
            return 200

        stopped = self.segment(change, 'paused')
        self.assertEqual((stopped['requests'], self.calls), (1, [(0, 1)]))
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))
        self.assertNotIn('review', self.send('result', job_id=key))

    def test_manual_resume_must_approve_same_package_and_cannot_reset_costs(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        time.sleep(.04)
        approval = self.resume()
        self.store.resume(key)
        self.segment(lambda i, s: 200, 'paused')
        self.assertFalse(self.calls)
        self.assertFalse(self.send('resume', **approval)['ok'])
        approval = self.resume()
        before = self.store.checkpoint(key, 'execution')
        with patch.object(time, 'time', return_value=self.now + 600):
            self.assertEqual(self.send('resume', **approval)['code'], 'region_changed')
        self.pin.write_text('0' * 64)
        self.assertEqual(self.send('resume', **approval)['code'], 'region_changed')
        self.pin.write_text(self.key)
        release = region_presets._latest(self.home / 'region-presets')
        release.write_bytes(release.read_bytes().replace(b'Review', b'Change'))
        self.assertEqual(self.send('resume', **approval)['code'], 'region_changed')
        (self.home / 'region-presets').rename(self.home / 'old')
        self.options.update(timeout=1)
        self.install(7)
        self.assertEqual(self.send('resume', **approval)['code'], 'region_changed')
        self.assertEqual(self.store.checkpoint(key, 'execution'), before)
        self.assertFalse(self.calls)

    def test_tampered_checkpoint_and_incompatible_profile(self):
        self.conn.execute("""UPDATE profiles SET config=json_set(config,'$.targets[0].min_body_bytes',4096)
                             WHERE id='fixture'""")
        self.conn.commit()
        self.assertEqual(self.send('region_preview', **self.request)['code'], 'region_incompatible_profile')
        self.conn.execute("""UPDATE profiles SET config=json_set(config,'$.targets[0].min_body_bytes',1,
                             '$.targets[0].statuses[1]',429) WHERE id='fixture'""")
        self.conn.commit()
        self.assertEqual(self.send('region_preview', **self.request)['code'], 'region_incompatible_profile')
        self.conn.execute("""UPDATE profiles SET config=json_remove(config,'$.targets[0].statuses[1]')
                             WHERE id='fixture'""")
        self.conn.commit()
        key = self.start()
        self.conn.execute("DELETE FROM checkpoint WHERE name='execution' AND job_id=?", (key,))
        self.conn.commit()
        self.assertEqual(jobrunner.JobRunner(self.home).run_pending()[0]['state'], 'paused')
        self.assertFalse(self.calls)

    def test_no_successor_and_no_retry_on_429(self):
        self.request.update(want=1, max_items=1)
        key = self.start()
        self.segment(lambda i, s: 400, 'succeeded')
        report = self.send('result', job_id=key)
        self.assertFalse(report['can_advance'])
        self.assertFalse(self.send('advance', job_id=key, last_seq=report['last_seq'], confirm=True)['ok'])
        self.request.update(want=2, max_items=4)
        self.start()
        result = self.segment(lambda i, s: 429, 'partial')
        self.assertEqual(result['stop_reason'], 'RATE_LIMITED')
        self.assertEqual(len(self.calls), 1)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_preview_pause_and_restart(self):
        from playwright.sync_api import expect, sync_playwright
        from proxy_workbench.desktop.updates import desktop as desktop_updates
        from proxy_workbench.web import app as gui

        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_DATA=str(self.home)))
        self.enterContext(patch.object(desktop_updates.DesktopUpdates, 'start'))
        stop = threading.Event()
        self.enterContext(patch.object(gui, '_termination_request', lambda: nullcontext(stop.is_set)))
        server = threading.Thread(target=gui.main, args=(['--data', str(self.home), '--no-browser',
                                                         '--no-api', '--no-gateway'],))
        server.start()
        self.addCleanup(server.join, 10)
        self.addCleanup(stop.set)
        address = self.home / 'gui-address.json'
        for _ in range(100):
            if address.exists():
                break
            time.sleep(.05)
        base = f'http://127.0.0.1:{json.loads(address.read_text())["port"]}/'
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_default_timeout(10000)
        page.goto(base)
        panel = page.locator('#collection-find summary').first
        panel.click()

        def field(name):
            return page.locator('#find-desk-' + name)

        field('profile').select_option('0')
        field('want').fill('3')
        field('regional').check()
        expect(field('maxItems')).to_have_value('500')
        field('region').select_option(index=1)
        field('regionPreview').click()
        expect(field('review')).to_contain_text('Review the limits.')
        expect(field('review')).to_contain_text('Effective limit')
        expect(field('permission')).to_be_disabled()
        field('approve').check()
        field('permission').check()
        field('maxItems').fill('5')
        expect(field('start')).to_be_disabled()
        expect(field('approve')).to_be_hidden()
        self.assertFalse(self.calls or self.store.jobs())
        field('regionPreview').click()
        field('approve').check()
        field('permission').check()
        self.answer = lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private')
        field('start').click()
        expect(field('resume')).to_be_visible(timeout=15000)
        self.assertEqual(len(self.calls), 8)
        page.reload()
        panel.click()
        expect(field('current-region')).to_contain_text('Review the limits.')
        page.once('dialog', lambda dialog: dialog.dismiss())
        field('resume').click()
        self.assertEqual(len(self.calls), 8)
        self.answer = lambda i, s: 200
        page.once('dialog', lambda dialog: dialog.accept())
        field('resume').click()
        expect(page.locator('#collection-find textarea')).to_have_value('\n'.join(self.proxies[:3]), timeout=15000)
        self.assertEqual(len(self.calls), 12)
        self.assertFalse(errors)
