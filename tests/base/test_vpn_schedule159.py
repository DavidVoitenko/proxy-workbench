"""One-device monitoring and consent through a disposable loopback Desktop."""
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from tests.vpn import test_exits245, test_vpn_wake_restore as fixture
from tests.proxies.own import test_schedule177


def scope(grant):
    return dict(delivery_revision=None, **{k: grant[k] for k in ('id', 'selection', 'expires_at', 'renewals')})


class DeviceSchedule(unittest.TestCase):
    post = fixture.LoopbackRestoreTests.post

    def setUp(self):
        fixture.LoopbackRestoreTests.setUp(self)
        self.schedule = self.desk.schedule
        self.schedule.background = False
        self.now = time.time()
        self.schedule.clock = lambda: self.now
        self.app.vpn_preview._clock = self.schedule.clock
        second = fixture._add_session_access(self.desk, host=fixture.HOST_B, now=self.now - 300)
        self.originals = fixture._selection([self.row, second])
        self.unrelated = fixture._add_session_access(self.desk, host='other.invalid')
        self.profile, = self.desk.handle('profile-save', dict(storage='session', name='secret label',
                                                            target=test_schedule177.SITE))['profiles']
        self.grant = self.post(dict(action='issue', selection=self.originals, format='links', minutes=60,
                                    include_credentials=False, confirm_credentials=False, confirm=True)).json()['grant']
        self.request = scope(self.grant)
        self.plan = dict(storage='session', interval_min=15, profile_id=self.profile['id'])
        self.start = dict(self.request, action='exit-schedule-start', plan=self.plan,
                          spec=self.profile['spec'], confirm=True)

    def report(self, action='exit-schedules'):
        response = self.post(dict(self.request, action=action))
        for value in (fixture.HOST, fixture.USER, fixture.SECRET, test_schedule177.SITE, 'secret label',
                      'pwg_', self.unrelated['id']):
            self.assertNotIn(value, response.text)
        report = response.json()
        if 'exits' in report:
            rows = {r['id']: item for r, item in zip(self.grant['selection'], report['exits'], strict=True)}
            report['exits'] = [rows[row['id']] for row in self.originals]
        return report

    def test_strict_deadlines_with_partial_and_later_timers_do_not_wake_or_mutate(self):
        self.assertEqual(self.report('exit-schedule-review'), dict(plans=[], saved=[]))
        plan = self.post(self.start).json()['created']
        first, second = self.report()['exits']
        self.assertEqual([r['plans'][0]['result'] for r in (first, second)], ['late', 'late'])
        extra = self.schedule.action(dict(self.plan, action='create', confirm=True,
                                          ids=[self.originals[1]['id'], self.unrelated['id']]))['created']
        self.schedule.plans[plan]['next_at'] = second['expires_at']
        self.schedule.plans[extra]['next_at'] = second['expires_at'] - 1
        self.schedule.wake.clear()
        first, second = self.report()['exits']
        self.assertEqual(first['plans'][0]['result'], 'before')
        self.assertEqual([p['result'] for p in second['plans']], ['late', 'before'])
        rows = self.report('exit-schedule-review')['plans']
        self.assertEqual([p['exact'] for p in rows], [True, False])
        self.assertFalse(self.schedule.wake.is_set())
        self.assertIsNone(self.schedule.thread)
        self.assertIsNone(self.desk.worker)
        self.schedule.plans[extra]['requires_network'] = True
        self.schedule.plans[plan]['backoff_until'] = self.now + 1800
        first, second = self.report()['exits']
        self.assertEqual(first['plans'][0]['result'], 'late')
        self.assertEqual(second['plans'][1]['result'], 'network')
        self.schedule.action(dict(action='delete', id=plan))
        self.assertFalse(self.report()['exits'][0]['plans'])
        live, = self.post(dict(action='status')).json()['devices']['served']
        self.assertEqual(live['grant']['uses'], 0)
        self.assertEqual(live['grant']['expires_at'], self.grant['expires_at'])

    def test_no_substitution_or_silent_reuse_on_changed_consent(self):
        for change in (dict(confirm=1), dict(delivery_revision='old'), dict(renewals=1),
                       dict(selection=self.originals[:1]), dict(spec={}), dict(plan=dict(self.plan, ids=[])),
                       dict(plan=dict(self.plan, interval_min=14))):
            self.post(dict(self.start, **change), 409 if set(change) & {
                'delivery_revision', 'renewals', 'selection'} else 400)
        self.desk.handle('profile-save', dict(storage='session', name='new', target=test_schedule177.SITE, interval_min=10))
        self.post(self.start, 400)
        self.post(dict(action='revoke', id=self.grant['id'], confirm=True))
        self.post(dict(self.request, action='exit-schedules'), 409)
        self.post(self.start, 409)
        self.assertFalse(self.schedule.plans)

    def test_pending_tail_deadline_expiry_and_stale_profile_fail_closed(self):
        plan = self.schedule.plans[self.post(self.start).json()['created']]
        first, second = self.report()['exits']
        key = self.originals[0]['id']
        plan['next_at'] = self.now + 30
        plan['tail'] = {key: (first['expires_at'] - 900, 1, 0)}
        first, second = self.report()['exits']
        self.assertEqual(first['plans'][0]['result'], 'before')
        self.assertEqual(second['plans'][0]['result'], 'skipped')
        self.now += 600
        first, second = self.report()['exits']
        self.assertIsNone(second['expires_at'])
        self.post(dict(self.request, action='exit-schedule-review'), 400)
        self.desk.handle('profile-delete', dict(storage='session', id=self.profile['id'], confirm=True))
        self.assertEqual(self.report()['exits'][0]['plans'][0]['result'], 'stale')
        self.assertEqual(plan['state'], 'active')
        self.assertIsNone(self.desk.worker)

    def test_unavailable_or_replaced_member_blocks_whole_device(self):
        self.desk.handle('rotate', dict(ids=[self.row['id']], password='new-synthetic-password'))
        self.assertIsNone(self.report()['exits'][0]['expires_at'])
        self.post(self.start, 400)
        self.assertFalse(self.schedule.plans)


@unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
class SavedDeviceSchedule(unittest.TestCase):
    open = test_schedule177.ScheduleRecovery.open
    restart = test_schedule177.ScheduleRecovery.restart
    prepare = test_schedule177.ScheduleRecovery.prepare
    create = test_schedule177.ScheduleRecovery.create
    api = test_schedule177.ScheduleRecovery.api
    tick = test_schedule177.ScheduleRecovery.tick
    client = test_schedule177.ScheduleRecovery.client

    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'))
        test_schedule177.ScheduleRecovery.setUp(self)

    def test_device_reissued_after_restart_can_resume_only_exact_originals(self):
        self.prepare('file')
        self.tick(900, [200] * 5)
        self.api('schedule', action='create', confirm=True, storage='file', ids=self.ids[:2],
                 profile_id=self.profile, interval_min=37)
        self.restart()
        data = self.api('list')
        keys = fixture._selection(data['items'])
        grant = self.api('vpn-preview', action='issue', confirm=True, format='links', minutes=60,
                         selection=keys, include_credentials=False, confirm_credentials=False)['grant']
        request = scope(grant)
        review = self.api('vpn-preview', **request, action='exit-schedule-review')
        row, = review['saved']
        self.assertEqual(row['count'], 5)
        self.assertEqual(review['plans'], [])
        self.assertFalse(self.schedule.plans)
        other = next(r for r in self.api('schedule', action='list', saved=True)['saved'] if r['count'] == 2)
        start = dict(request, action='exit-schedule-start', confirm=True, spec=data['profiles'][0]['spec'])
        self.api('vpn-preview', 400, **start, plan=dict(saved=other['token']))
        self.api('vpn-preview', 400, **start, plan=dict(storage='file', interval_min=15, profile_id=self.profile))
        self.assertFalse(self.schedule.plans)
        self.plan = self.api('vpn-preview', **start, plan=dict(saved=row['token']))['created']
        self.assertEqual(len(self.calls), 5)
        self.tick(900, [200] * 5)
        self.assertEqual(len(self.calls), 10)
        live, = self.api('vpn-preview', action='status')['devices']['served']
        self.assertEqual(live['grant']['uses'], 0)
        self.assertEqual(live['grant']['expires_at'], grant['expires_at'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_browser_restart_and_resume_from_device_card(self):
        from playwright.sync_api import expect, sync_playwright
        self.prepare('file')
        self.tick(900, [200] * 5)
        self.restart()
        self.api('vpn-preview', action='issue', confirm=True, format='links', minutes=60,
                 selection=fixture._selection(self.api('list')['items']), include_credentials=False,
                 confirm_credentials=False)
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        url = f'http://127.0.0.1:{self.server.server.server_port}/'
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        failures = []
        page.on('pageerror', lambda error: failures.append(type(error).__name__))
        page.on('response', lambda response: failures.append(response.status) if response.status >= 400 else None)
        page.goto(url + '#sources')
        button = test_exits245.SelectExits.button
        panel = page.locator('#vpn-preview')
        button(panel, 'VPN setup').click()
        panel.locator('summary').filter(has_text='Track check deadlines').click()
        button(panel, 'Review schedules in My proxies').click()
        area = page.locator('#personal-proxies')
        box = area.locator('details').filter(has_text='Each timer uses all original exits').last
        expect(box).to_contain_text('Saved schedules')
        self.assertNotIn('fixture-login', box.inner_html())
        resume = button(box, 'Resume')
        page.once('dialog', lambda d: d.dismiss())
        resume.click()
        self.assertFalse(self.schedule.plans)
        page.once('dialog', lambda d: d.accept())
        resume.click()
        expect(button(box, 'Remove')).to_be_visible()
        self.assertEqual(len(self.schedule.plans), 1)
        self.assertEqual(len(self.calls), 5)
        button(area, 'Close').click()
        self.assertEqual(len(self.schedule.plans), 1)
        self.assertEqual(failures, [])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class DeviceScheduleChrome(unittest.TestCase):
    button = staticmethod(test_exits245.SelectExits.button)

    def setUp(self):
        test_exits245.SelectExits.setUp(self)
        self.monitor = self.panel.locator('details').filter(has_text='Track check deadlines').last
        self.monitor.locator('summary').first.click()
        self.setup = self.button(self.monitor, 'Review schedules in My proxies')
        self.box = self.personal.locator('details').filter(has_text='Each timer uses all original exits').last

    def test_create_cancel_and_stop_for_only_the_originals(self):
        from playwright.sync_api import expect
        expect(self.monitor).to_contain_text('0 of 2 exits')
        self.setup.click()
        expect(self.box).to_be_visible()
        expect(self.checked).to_have_count(2)
        self.button(self.box, 'Save check profile').click()
        self.personal.locator('input[placeholder="https://example.org/"]').fill(test_schedule177.SITE)
        self.personal.get_by_label('Profile name', exact=True).fill('My site')
        self.button(self.personal, 'Save check profile').last.click()
        create = self.button(self.box, 'Create a schedule')
        expect(create).to_be_visible()
        self.checked.first.uncheck()
        self.page.once('dialog', lambda d: d.dismiss())
        create.click()
        self.assertFalse(self.desk.schedule.plans)
        approvals = []

        def accept(dialog):
            approvals.append(dialog.message)
            dialog.accept()
        self.page.once('dialog', accept)
        create.click()
        remove = self.button(self.box, 'Remove')
        expect(remove).to_be_visible()
        self.assertIn(test_schedule177.SITE, approvals[0])
        self.assertIn(self.grant['id'][-8:], approvals[0])
        plan, = self.desk.schedule.plans.values()
        self.assertEqual(set(plan['ids']), {r['id'] for r in self.keys})
        self.assertEqual(plan['interval_min'], 15)
        expect(self.monitor).to_contain_text('Too late or no valid check', timeout=10000)
        with self.desk.schedule.lock:
            plan['next_at'] = time.time() + 120
        expect(self.monitor).to_contain_text('for 2 of 2 exits', timeout=10000)
        remove.click()
        expect(self.monitor).to_contain_text('for 0 of 2 exits', timeout=10000)
        expect(remove).to_have_count(0)
        with self.desk.lock:
            self.desk._db['session'].execute('UPDATE personal SET checked_at=? WHERE id=?',
                                              (int(time.time()) - 901, self.keys[0]['id']))
        expect(self.panel).to_contain_text('1 of 2 original exits are ineligible', timeout=10000)
        expect(self.setup).to_be_hidden()
        self.assertFalse(self.desk.schedule.plans)
        self.assertIsNone(self.desk.worker)

    def test_collapsing_never_creates_a_plan(self):
        from playwright.sync_api import expect
        expect(self.setup).to_be_visible()
        self.monitor.locator('summary').first.click()
        expect(self.setup).to_be_hidden()
        self.assertFalse(self.desk.schedule.plans)
        self.assertIsNone(self.desk.worker)

    def test_deadlines_in_all_desktop_languages(self):
        from playwright.sync_api import expect
        expect(self.setup).to_be_visible()
        for code in 'ru uk de es fr pt it pl tr zh ja'.split():
            self.page.locator('#sidebar-lang-toggle').click()
            self.page.locator(f'#lang-menu [data-code={code}]').click()
            expect(self.page.locator('html')).to_have_attribute('lang', code)
            labels = self.page.evaluate("""code => ['open', 'watchExits', 'watchSetup', 'watchCount'].map(
                key => langDict(code)['workspace.vpn.' + key])""", code)
            self.button(self.panel, labels[0]).click()
            monitor = self.panel.locator('details').filter(has_text=labels[1]).last
            monitor.locator('summary').first.click()
            expect(self.button(monitor, labels[2])).to_be_visible()
            expect(monitor).to_contain_text(labels[3].replace('{count}', '0').replace('{total}', '2'))
        self.assertFalse(self.desk.schedule.plans)
