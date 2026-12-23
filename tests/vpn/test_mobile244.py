"""Mixed-source Android transfers with multiple approved services, offline or loopback."""
import os
from pathlib import Path
import signal
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import distribution as vpn_distribution
from tests.vpn.clients import test_androidpool219 as pool, test_mix238 as mixed, test_nodes242 as services
from tests.vpn.clients import test_node230 as local
from tests.vpn import test_personalclient215 as native
from tests.network.corporate import test_subscriptionhost214 as feed


@unittest.skipUnless(services._POSIX, 'non-root POSIX')
class CLI(unittest.TestCase):
    prepare = mixed.MixedPool.prepare
    cli = mixed.MixedPool.cli
    apply = mixed.MixedPool.apply
    checked = mixed.MixedPool.checked
    select = mixed.MixedPool.select
    export = mixed.MixedPool.export

    def setUp(self):
        mixed.MixedPool.setUp(self)
        self.args[-1] = services._TARGET

    def test_eight_destinations_bound_to_both_rows_and_rechecked_in_order(self):
        names = [f'owner-{i}.invalid' for i in range(8)]
        self.args[-1] = ','.join(names)
        self.mode = ['--checkpoint', 'office']
        result = self.checked()
        self.assertEqual(result['checked_receipt'], 'office')
        first = self.cli()
        self.args[-1] = ','.join(reversed(names))
        self.assertEqual(self.apply(first, expected=2)['code'], 'resume_changed')
        self.get.assert_not_called()
        self.args[-1] = ','.join(names)
        plan = self.apply(first)
        self.assertEqual((plan['pool_rows'], plan['requests'], plan['direct_gets']), ([2, 1], 16, 2))
        self.assertEqual(plan['expires_at'], result['expires_at'])
        self.probe.assert_not_called()
        done = self.export(plan)
        self.assertEqual([row['row'] for row in done['rows']], [2, 1])
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], names * 2)
        self.assertEqual((self.out / 'pool.txt').read_bytes(), pool.EXPORT)
        self.assertEqual(self.get.call_count, 4)

    def test_timeout_on_last_service_disqualifies_a_later_choice_before_get(self):
        ok = self.probe.return_value
        self.probe.side_effect = [ok, ok, ok, dict(result='timeout'), ok, ok]
        saved = self.apply(self.apply(self.cli()), expected=1)
        self.assertEqual(saved['available_rows'], [1, 3])
        self.get.reset_mock()
        self.select(saved['checked_receipt'], '1,2')
        self.assertEqual(self.cli(expected=2)['code'], 'row_not_passed')
        self.get.assert_not_called()
        self.select(saved['checked_receipt'], '1,3')
        self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'incompatible_android_pool')
        self.assertFalse(self.out.exists())

    def test_partial_row_cannot_join_pool_and_never_offsets_selected_probes(self):
        def interrupt(*args):
            if self.probe.call_count == 3:
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        self.probe.side_effect = interrupt
        saved = self.apply(self.apply(self.cli()), expected=2)
        self.assertEqual(saved['partial']['row'], 2)
        self.select(saved['checked_receipt'], '1,2')
        self.assertEqual(self.cli(expected=2)['code'], 'row_not_passed')
        self.select(saved['checked_receipt'], '1')
        plan = self.apply(self.cli())
        self.assertEqual(plan['requests'], 2)
        self.export(plan)
        self.assertEqual([call.args[0] for call in self.probe.call_args_list[-2:]], services._NAMES)
        self.assertEqual((self.out / 'pool.txt').read_bytes(), (pool.FIRST + '\n').encode())

    def test_original_deadline_still_applies_during_final_check(self):
        result = self.checked()
        plan = self.apply(self.cli())
        with patch.object(time, 'time', return_value=result['expires_at'] - 1) as now:
            def expire(*args):
                if self.probe.call_count == 4:
                    now.return_value = result['expires_at']
                return self.probe.return_value

            self.probe.side_effect = expire
            self.assertEqual(self.export(plan, expected=2)['code'], 'review_expired')
        self.assertEqual(self.probe.call_count, 4)
        self.assertFalse(self.out.exists())


@unittest.skipUnless(services._POSIX, 'non-root POSIX')
class Desktop(unittest.TestCase):
    setUp = local.Exports.setUp
    attach = local.Exports.attach
    request = local.Exports.request
    begin = local.Exports.begin
    finish = local.Exports.finish

    def test_local_multiservice_check_must_still_be_fresh_at_download(self):
        self.spec['target'] = services._TARGET
        self.finish(self.request('preview', **self.spec))
        saved = self.request('results')['results']
        plan = self.request('android_preview', batch=saved['batch'], rows='3,1',
                            path=str(self.conf), add_conf=self.spec['add_conf'], target=services._TARGET)
        self.assertEqual(plan['requests'], 4)

        def expire(*args):
            self.panel.batch.expires = int(time.time())
            return self.probe.return_value

        self.probe.side_effect = expire
        reply = self.request('android_download', confirmation=plan['confirmation'], confirm=True,
                             confirm_device_pool=True, confirm_credentials=True)
        self.assertEqual(reply['code'], 'stale_review')
        self.assertNotIn('profile', reply)


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mac cores')
class Loopback(unittest.TestCase):
    cli = services.Loopback.cli
    apply = services.Loopback.apply
    export = mixed.MixedPool.export
    select = mixed.MixedPool.select

    def setUp(self):
        services.Loopback.setUp(self)
        self.out = self.home / 'private-android'
        self.expected = self.bodies[0].splitlines()[-1].replace(b'security=tls&', b'') + b'\n'

    def refuse_second(self):
        original = native.Origin.do_HEAD

        def respond(handler):
            handler.server.status = 429 if handler.headers['Host'] == services._NAMES[1] else 204
            original(handler)

        return patch.object(native.Origin, 'do_HEAD', respond)

    def test_cli_requires_both_services_again_on_the_chosen_trojan(self):
        saved = self.apply(self.apply(self.cli()))
        self.select(saved['checked_receipt'], '2')
        plan = self.apply(self.cli())
        self.assertEqual(plan['requests'], 2)
        self.assertEqual(self.export(plan)['state'], 'exported')
        self.assertEqual((self.out / 'pool.txt').read_bytes(), self.expected)
        self.assertEqual(self.origin.requests, [(host, None) for host in services._NAMES] * 3)
        self.assertEqual(len(self.publisher.requests), 4)

    def test_cli_second_service_refusal_retires_check_without_creating_directory(self):
        saved = self.apply(self.apply(self.cli()))
        self.select(saved['checked_receipt'], '2')
        plan = self.apply(self.cli())
        with patch.object(self.origin, 'status', 204), self.refuse_second():
            report = self.export(plan, expected=1)
        self.assertEqual([check['http_status'] for check in report['rows'][0]['checks']], [204, 429])
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.assertFalse(self.out.exists())
        self.assertEqual(len(self.publisher.requests), 4)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_refusal_then_fresh_success_only_downloads_the_chosen_node(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        self.publisher.answers = [(200, self.bodies[0])] * 8
        PersonalBrowser.setUp(self)
        vpn_distribution.install(self.server.app.data, archive=Path(os.environ[native._ARCHIVE]))
        services.nodes.Commands.attach(self, self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        downloads = []
        page.on('download', lambda item: downloads.append(item))
        area = page.locator('#node-port')
        consent = area.get_by_role('checkbox', name='I manage')
        status = area.get_by_role('status')

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        def approve(name):
            step = button(name)
            expect(step).to_be_disabled(timeout=15000)
            consent.check()
            step.click()

        area.locator('select').select_option('mixed_check')
        area.get_by_label('Your HTTPS hostname').fill(services._TARGET)
        area.get_by_label('Full path to your private').fill(str(self.conf))
        button('Add subscription').click()
        area.get_by_label('Full path to your private').nth(1).fill(str(self.url))
        area.get_by_label('File 2 · Subscription · Subscription hostname').fill(feed._HOST)
        area.get_by_label('File 2 · Subscription · Expected SHA-256').fill(self.options[-1])

        def review():
            button('Review sources').click()
            approve('Fetch list for review')
            approve('Fetch again and check nodes')
            button('Android pool').click(timeout=15000)
            area.get_by_label('Encrypt the Android pool').uncheck()
            rows = area.get_by_label('Trojan row numbers in import order')
            expect(rows).to_have_value('')
            rows.fill('2')
            button('Review Android pool').click()
            approve('Fetch list for review')
            save = button('Recheck and download pool.txt')
            expect(save).to_be_disabled()
            expect(area).to_contain_text('Up to 2 HTTPS requests')
            expect(area).to_contain_text('Row order 2')
            consent.check()
            area.get_by_label('I understand that the Android').check()
            expect(save).to_be_disabled()
            area.get_by_label('I approve saving readable node passwords').check()
            return save

        save = review()
        with patch.object(self.origin, 'status', 204), self.refuse_second():
            save.click()
            expect(status).to_contain_text('No Android pool was issued', timeout=15000)
        self.assertFalse(downloads)
        expect(button('Android pool')).to_be_hidden()
        save = review()
        with page.expect_download(timeout=15000) as file:
            save.click()
        self.assertEqual(len(downloads), 1)
        self.assertEqual(file.value.suggested_filename, 'pool.txt')
        self.assertEqual(file.value.path().read_bytes(), self.expected)
        self.assertEqual(self.origin.requests, [(host, None) for host in services._NAMES] * 6)
        self.assertEqual(len(self.publisher.requests), 8)
