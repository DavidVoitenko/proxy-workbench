"""Named Desktop checks, CLI handoff and owner restart. Synthetic fixtures or loopback only."""
import os
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_network
from proxy_workbench.vpn.clients import node_port
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.vpn import test_mobile244 as mobile
from tests.vpn.clients import test_node230 as local, test_nodes201 as nodes
from tests.vpn.clients import test_nodes242 as services
from tests.vpn import test_personalclient215 as native
from tests.project import test_subscriptions232 as subscriptions


@unittest.skipUnless(services._POSIX, 'ordinary POSIX login')
class Local(unittest.TestCase):
    attach = local.Exports.attach
    request = local.Exports.request
    begin = local.Exports.begin
    finish = local.Exports.finish
    cli = nodes.Commands.cli

    def setUp(self):
        local.Exports.setUp(self)
        self.routes = self.enterContext(patch.object(local_network, 'route_addresses', return_value=('192.0.2.44',)))
        self.path = self.home / '.pwb-node-check-office.conf'
        self.spec['target'] = self.args[-1] = services._TARGET

    def restart(self):
        self.panel.close()
        self.panel = self.attach(self.app, None)
        self.assertIsNone(self.request('results')['results'])

    def preview(self, **changes):
        return self.request('preview', **(self.spec | changes))

    def pause(self, count):
        def stop(*args):
            if self.probe.call_count == count:
                self.panel.stop.set()
            return self.probe.return_value
        first = self.preview(checkpoint='office')
        self.assertFalse(self.path.exists())
        self.probe.side_effect = stop
        self.finish(first)
        self.probe.side_effect = None
        return first

    def test_named_review_after_restart_has_exact_prefix_and_no_approval_or_access_to_partial_batch(self):
        for name in ('', '../other', 'a' * 33, 'OFFICE', [], None, 'nr2.'):
            self.assertFalse(self.preview(checkpoint=name)['ok'])
            self.assertFalse(self.preview(resume=name)['ok'])
        self.assertFalse(self.preview(checkpoint='office', resume='office')['ok'])
        self.assertFalse(self.preview(checkpoint='office', serve=1)['ok'])
        first = self.pause(3)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertRegex(self.path.read_text(), r'^nr2\.\d{10}\.[a-f0-9]{32}\.204-8;204-8,204-8\.[a-f0-9]{64}$')
        saved = self.request('results')['results']
        self.assertTrue(saved['resume'])
        self.assertFalse(saved['can_select'])
        self.assertFalse(self.request('from_row', **dict(self.spec, serve=1, batch=saved['batch']))['ok'])
        self.assertFalse(self.request('android_preview', batch=saved['batch'], rows='1', path=str(self.conf),
                                      target=self.spec['target'], add_conf=self.spec['add_conf'])['ok'])
        self.restart()
        self.assertFalse(self.begin(first)['ok'])
        self.assertEqual(self.preview(checkpoint='office')['code'], 'checkpoint_exists')
        for fields in (dict(add_conf=self.spec['add_conf'][::-1]), dict(target=','.join(services._NAMES[::-1]))):
            self.assertEqual(self.preview(resume='office', **fields)['code'], 'resume_changed')
        self.routes.return_value = ('192.0.2.45',)
        self.assertFalse(self.preview(resume='office')['ok'])
        self.routes.return_value = ('192.0.2.44',)
        plan = self.preview(resume='office')
        self.assertEqual(plan['expires_at'], first['expires_at'])
        self.assertEqual((plan['requests'], plan['partial']['next_service']), (3, 2))
        self.assertEqual(plan['completed'][0]['duplicates'], saved['rows'][0]['duplicates'])
        self.assertNotIn('office', str(plan))
        self.assertFalse(self.request('apply', confirmation=plan['confirmation'], confirm=False)['ok'])
        self.assertEqual(self.probe.call_count, 3)
        done = self.finish(self.preview(resume='office'))
        self.assertEqual([r['row'] for r in done['rows']], [1, 2, 3])
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], services._NAMES * 3)
        self.restart()
        self.assertEqual(self.preview(resume='office')['state'], 'restored')
        restored = self.request('results')['results']
        self.assertTrue(restored['can_select'])
        source = dict(path=str(self.conf), target=self.spec['target'], add_conf=self.spec['add_conf'])
        plan = self.request('android_preview', batch=restored['batch'], rows='3,1', **source)
        self.assertEqual(plan['requests'], 4)
        saved = self.request('android_download', confirmation=plan['confirmation'], confirm=True,
                             confirm_device_pool=True, confirm_credentials=True)
        self.assertEqual(saved['state'], 'android_exported')
        self.assertEqual(self.probe.call_count, 10)
        self.restart()
        self.assertEqual(self.preview(resume='office')['code'], 'confirmation_used')

    def test_desktop_to_cli_and_back_with_one_service_then_tun_rechecks(self):
        self.spec['target'] = self.args[-1] = services._NAMES[0]
        self.pause(1)
        self.restart()
        args = [*self.paths, '--resume', 'office']
        plan = self.cli(*args)
        self.assertEqual(plan['requests'], 2)
        self.cli(*args, '--confirm-owner', '--confirm', plan['confirm'])
        self.assertEqual(self.preview(resume='office')['state'], 'restored')
        batch = self.request('results')['results']['batch']
        plan = self.request('tun_preview', batch=batch, path=str(self.conf), target=self.spec['target'],
                            add_conf=self.spec['add_conf'], row=3, platform='linux', route_ip='93.184.216.36')
        saved = self.request('tun_download', confirmation=plan['confirmation'], confirm=True,
                             confirm_route=True, confirm_credentials=True)
        self.assertEqual(saved['state'], 'exported')
        self.assertEqual(self.probe.call_count, 4)
        self.assertEqual(self.preview(resume='office')['code'], 'confirmation_used')

    def test_in_session_resume_then_restored_port_rechecks_both_names_and_spends_check(self):
        self.pause(1)
        saved = self.request('results')['results']
        plan = self.request('resume', batch=saved['batch'], **self.spec)
        self.assertEqual(plan['requests'], 5)
        self.assertTrue(self.finish(plan)['ok'])
        self.restart()
        self.assertEqual(self.preview(resume='office')['state'], 'restored')
        saved = self.request('results')['results']
        selection = dict(self.spec, batch=saved['batch'], serve=1)
        plan = self.request('from_row', **selection)
        self.assertEqual(plan['requests'], 2)
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        start = self.begin(plan)
        if worker := self.panel.job:
            worker.join(4)
            self.assertFalse(worker.is_alive())
        blocked = self.request('status', claim=start['claim'])
        self.assertEqual(blocked['state'], 'checked')
        self.assertNotIn('password', blocked)
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], services._NAMES * 4)
        self.restart()
        self.assertFalse(self.preview(resume='office')['ok'])

    def test_identical_receipt_replaced_between_export_preview_and_download_is_rejected(self):
        self.finish(self.preview(checkpoint='office'))
        saved = self.request('results')['results']
        plan = self.request('android_preview', batch=saved['batch'], rows='1', path=str(self.conf),
                            target=self.spec['target'], add_conf=self.spec['add_conf'])
        duplicate = self.home / 'replacement.conf'
        duplicate.write_bytes(self.path.read_bytes())
        duplicate.chmod(0o600)
        duplicate.replace(self.path)
        outcome = self.request('android_download', confirmation=plan['confirmation'], confirm=True,
                               confirm_device_pool=True, confirm_credentials=True)
        self.assertFalse(outcome['ok'])
        self.assertNotIn('profile', outcome)
        self.assertEqual(self.probe.call_count, 6)

    def test_expiry_tamper_unknown_result_and_refusal_never_recreate_access(self):
        first = self.pause(2)
        self.restart()
        with patch.object(time, 'time', return_value=first['expires_at']):
            self.assertEqual(self.preview(resume='office')['code'], 'review_expired')
        signed = self.path.read_bytes()
        self.path.write_bytes(signed.replace(b'204-', b'200-'))
        self.assertFalse(self.preview(resume='office')['ok'])
        self.path.write_bytes(signed)
        self.probe.side_effect = OSError()
        self.finish(self.preview(resume='office'))
        self.restart()
        self.assertEqual(self.preview(resume='office')['code'], 'confirmation_used')
        ok = self.probe.return_value
        self.probe.side_effect = [ok, ok, dict(result='target_refused', http_status=429)]
        self.finish(self.preview(checkpoint='other'))
        self.assertFalse(self.request('results')['results']['can_select'])
        self.restart()
        self.assertFalse(self.preview(resume='other')['ok'])


@unittest.skipUnless(services._POSIX, 'ordinary POSIX login')
class Lists(unittest.TestCase):
    setUp = subscriptions.Subscriptions.setUp
    prepare = subscriptions.Subscriptions.prepare
    attach = subscriptions.Subscriptions.attach
    request = subscriptions.Subscriptions.request
    plan = subscriptions.Subscriptions.plan
    review = subscriptions.Subscriptions.review
    approve = subscriptions.Subscriptions.approve
    finish = subscriptions.Subscriptions.finish
    check = subscriptions.Subscriptions.check
    restart = Local.restart

    def test_eight_services_and_four_lists_require_fresh_pins_and_both_approvals(self):
        self.spec['target'] = ','.join(f'site-{i}.invalid' for i in range(8))
        first = self.review(checkpoint='office')

        def interrupt(*args):
            self.panel.stop.set()
            return self.probe.return_value
        self.probe.side_effect = interrupt
        self.check(first)
        self.probe.side_effect = None
        self.restart()
        self.assertFalse(self.approve(first, 'subscription_check')['ok'])
        self.assertFalse(self.plan(resume='office', fetch_sha256='0' * 64)['ok'])
        self.assertFalse(self.approve(self.plan(resume='office'), confirm_credentials=False)['ok'])
        self.assertEqual(self.fetch.call_count, 8)
        plan = self.review(resume='office')
        self.assertEqual((plan['requests'], plan['partial']['next_service']), (23, 2))
        self.assertEqual(plan['expires_at'], first['expires_at'])
        self.assertEqual(self.probe.call_count, 1)
        self.assertTrue(self.check(plan)['can_select'])
        self.assertEqual(self.fetch.call_count, 16)
        self.assertEqual(self.probe.call_count, 24)
        self.restart()
        self.approve(self.plan(resume='office'))
        self.finish()
        self.assertEqual(self.request('status')['state'], 'restored')
        saved = self.request('results')['results']
        self.assertEqual(len(saved['rows']), 3)
        self.assertEqual(self.fetch.call_count, 20)
        self.assertEqual(self.probe.call_count, 24)


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING) and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'opt-in Chrome with pinned Mac cores')
class Loopback(unittest.TestCase):
    setUp = mobile.Loopback.setUp

    def test_chrome_restart_after_service_and_again_before_android_download(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        self.publisher.answers = [(200, self.bodies[0])] * 7
        PersonalBrowser.setUp(self)
        app = self.server.app
        vpn_distribution.install(app.data, archive=Path(os.environ[native._ARCHIVE]))
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        area = page.locator('#node-port')
        status = area.get_by_role('status')
        consent = area.get_by_role('checkbox', name='I manage')

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        def approve(name):
            step = button(name)
            expect(step).to_be_disabled(timeout=15000)
            consent.check()
            step.click()

        def start():
            panel = nodes.Commands.attach(self, app, self.server.server)
            page.reload()
            name = area.get_by_label('Check name (optional)')
            expect(name).to_have_value('')
            area.locator('select').select_option('mixed_check')
            area.get_by_label('Your HTTPS hostname').fill(services._TARGET)
            area.get_by_label('Full path to your private').fill(str(self.conf))
            button('Add subscription').click()
            area.get_by_label('Full path to your private').nth(1).fill(str(self.url))
            area.get_by_label('File 2 · Subscription · Subscription hostname').fill(services.feed._HOST)
            area.get_by_label('File 2 · Subscription · Expected SHA-256').fill(self.options[-1])
            name.fill('office')
            return panel

        panel = start()
        button('Review and save progress').click()
        fetch = 'Fetch list for review'
        check = 'Fetch again and check nodes'
        approve(fetch)
        expect(area).to_contain_text('Up to 4 HTTPS requests')
        inside, release = threading.Event(), threading.Event()
        probe = node_port._probe

        def pause(*args):
            result = probe(*args)
            inside.set()
            release.wait(15)
            return result

        with patch.object(node_port, '_probe', side_effect=pause):
            try:
                approve(check)
                self.assertTrue(inside.wait(10))
                button('Cancel').click()
                self.assertTrue(panel.stop.wait(5))
            finally:
                release.set()
            expect(status).to_contain_text('Continue with service 2')
        panel.close()
        panel = start()
        button('Review saved check').click()
        approve(fetch)
        expect(area).to_contain_text('Continue with service 2')
        expect(area).to_contain_text('Up to 3 HTTPS requests')
        self.assertEqual(self.origin.requests, [(services._NAMES[0], None)])
        approve(check)
        expect(button('Android pool')).to_be_visible(timeout=15000)
        panel.close()
        start()
        button('Review saved check').click()
        approve(fetch)
        expect(status).to_contain_text('Saved results restored')
        button('Android pool').click()
        area.get_by_label('Encrypt the Android pool').uncheck()
        area.get_by_label('Trojan row numbers in import order').fill('2')
        button('Review Android pool').click()
        approve(fetch)
        save = button('Recheck and download pool.txt')
        expect(save).to_be_disabled()
        consent.check()
        area.get_by_label('I understand that the Android').check()
        expect(save).to_be_disabled()
        area.get_by_label('I approve saving readable node passwords').check()
        with page.expect_download(timeout=15000) as download:
            save.click()
        self.assertEqual(download.value.path().read_bytes(), self.expected)
        self.assertEqual(len(self.publisher.requests), 7)
        self.assertEqual(self.origin.requests, [(name, None) for name in services._NAMES] * 3)
