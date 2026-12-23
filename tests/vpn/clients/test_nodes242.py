"""Owned mixed sources, ordered service checks and one selected port. Loopback only."""
import json
import os
from pathlib import Path
import re
import signal
import socket
import ssl
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_network
from proxy_workbench.vpn.clients import node_port
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.vpn.clients import test_mix235 as mixed, test_mixpanel236 as desktop, test_nodes201 as nodes
from tests.vpn import test_personalclient215 as native
from tests.vpn.clients import test_remote231 as lists
from tests.network.corporate import test_subscriptionhost214 as feed


_NAMES = ['site.test', 'proxy.test']
_TARGET = ','.join(_NAMES)
_POSIX = sys.platform in ('darwin', 'linux') and os.geteuid() != 0


@unittest.skipUnless(_POSIX, 'non-root POSIX')
class CLI(unittest.TestCase):
    prepare = mixed.MixedLists.prepare
    cli = mixed.MixedLists.cli
    apply = mixed.MixedLists.apply
    interrupt = mixed.MixedLists.interrupt
    download = mixed.MixedLists.download

    def setUp(self):
        mixed.MixedLists.setUp(self)
        self.args[-1] = _TARGET

    def test_eight_services_resume_with_original_pins_order_deadline_and_approvals(self):
        names = [f'owner-{n}.invalid' for n in range(8)]
        self.args[-1] = ','.join(names + ['extra.invalid'])
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_target')
        self.args[-1] = ','.join(names)
        first = self.cli()
        self.get.assert_not_called()
        self.assertEqual(self.cli('--confirm-owner', '--confirm', first['confirm'], expected=2)['code'],
                         'confirmation_required')
        plan = self.apply(first)
        self.assertEqual((plan['requests'], plan['direct_gets']), (24, 2))
        self.assertEqual(self.cli('--confirm-credentials', '--confirm', plan['confirm'], expected=2)['code'],
                         'confirmation_required')
        saved = self.interrupt(plan)
        self.assertNotIn('checked_receipt', saved)
        self.assertEqual(saved['partial']['duplicates'], plan['rows'][0]['duplicates'])
        self.assertEqual(saved['partial']['next_service'], 2)
        self.mode = ['--from-check', saved['resume'], '--serve', '1']
        self.assertEqual(self.cli(expected=2)['code'], 'row_not_passed')
        self.mode = ['--resume', saved['resume'].replace('204-8', '200-9')]
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.mode = ['--resume', saved['resume']]
        self.args[-1] = ','.join(reversed(names))
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.args[-1] = ','.join(names)
        pin = self.options[-1]
        self.options[-1] = 'f' * 64
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.options[-1] = pin
        self.assertEqual(self.get.call_count, 4)
        tail = self.apply(self.cli())
        self.assertEqual(tail['partial'], saved['partial'])
        self.assertEqual((tail['requests'], tail['expires_at']), (23, first['expires_at']))
        done = self.apply(tail)
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], names * 3)
        self.assertEqual(done['available_rows'], [1, 2, 3])
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.mode = ['--from-check', done['checked_receipt'], '--android-pool', '3',
                     '--output', str(self.home / 'pool')]
        self.assertEqual(self.cli()['pool_rows'], [3])
        self.args[-1] = names[0]
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.assertEqual(self.get.call_count, 8)

    def test_changed_response_stops_before_resumed_service_and_requires_new_approvals(self):
        saved = self.interrupt()
        tail = self.apply(self.cli())
        original = self.bodies[-1]
        self.bodies[-1] += b'\n'
        self.assertEqual(self.apply(tail, expected=2)['code'], 'subscription_changed')
        self.assertEqual(self.apply(tail, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 1)
        self.bodies[-1] = original
        fresh = self.apply(self.cli())
        self.assertEqual(fresh['partial'], saved['partial'])
        self.assertEqual(self.apply(fresh)['available_rows'], [1, 2, 3])
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], _NAMES * 3)

    def test_refusal_on_second_service_retires_competing_port_and_resume(self):
        def stop(*args):
            if self.probe.call_count == 3:
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        self.probe.side_effect = stop
        saved = self.apply(self.apply(self.cli()), expected=2)
        self.assertEqual(saved['available_rows'], [1])
        self.assertEqual(saved['partial']['source'], 2)
        self.mode = ['--from-check', saved['checked_receipt'], '--serve', '1']
        port = self.apply(self.cli())
        self.assertEqual(port['requests'], 2)
        self.mode = ['--resume', saved['resume']]
        tail = self.apply(self.cli())
        self.assertEqual(tail['requests'], 3)
        self.probe.side_effect = [dict(result='target_refused', http_status=429)]
        blocked = self.apply(tail, expected=1)
        self.assertEqual(blocked['skipped'], 1)
        self.assertEqual([c['http_status'] for c in blocked['rows'][1]['checks']], [204, 429])
        self.assertFalse({'checked_receipt', 'resume', 'partial'} & blocked.keys())
        self.mode = ['--from-check', saved['checked_receipt'], '--serve', '1']
        self.assertEqual(self.apply(port, expected=2)['code'], 'confirmation_used')
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], _NAMES * 2)

    def test_remote_first_passed_row_must_pass_again_before_listening(self):
        self.args[4] = str(self.paths[1])
        self.options = ['--subscription-host', self.hosts[1], '--fetch-sha256', lists.digest(self.bodies[1]),
                        '--add-conf', str(self.conf), *self.local, *self.last]
        ok = self.probe.return_value
        self.probe.side_effect = [ok, dict(result='timeout'), ok, ok, ok, ok]
        done = self.apply(self.apply(self.cli()), expected=1)
        self.assertEqual(done['available_rows'], [2, 3])
        self.mode = ['--from-check', done['checked_receipt'], '--serve', '1']
        self.assertEqual(self.cli(expected=2)['code'], 'row_not_passed')
        self.mode[-1] = '3'
        plan = self.apply(self.cli())
        self.assertEqual(plan['selected_check']['checks'], [ok, ok])
        self.probe.side_effect = [ok, dict(result='target_refused', http_status=403)]
        blocked = self.apply(plan, expected=1)
        self.assertEqual(blocked['state'], 'checked')
        self.assertEqual([(r['row'], r['result']) for r in blocked['rows']], [(3, 'target_refused')])
        self.assertEqual(self.start.call_count, 4)
        self.assertNotIn(lists._SECRET.encode(), self.start.call_args.args[2].to_bytes())
        self.mode[-1] = '2'
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')


@unittest.skipUnless(_POSIX, 'non-root POSIX')
class Desktop(unittest.TestCase):
    prepare = desktop.MixedPanel.prepare
    attach = desktop.MixedPanel.attach
    download = desktop.MixedPanel.download
    request = desktop.MixedPanel.request
    plan = desktop.MixedPanel.plan
    approve = desktop.MixedPanel.approve
    finish = desktop.MixedPanel.finish
    check = desktop.MixedPanel.check
    review = desktop.MixedPanel.review

    def test_pool_needs_original_targets_and_refusal_retires_selection(self):
        desktop.MixedPanel.setUp(self)
        self.spec['target'] = _TARGET
        saved = self.check(self.review())
        batch = saved['batch']
        for marker in (*_NAMES, 'nr2.', 'nc1.'):
            self.assertNotIn(marker, json.dumps(saved))
        self.get.reset_mock()
        export = dict(batch=batch, sources=self.sources, rows='3')
        self.assertEqual(self.request('android_preview', target=_TARGET, **export)['pool_rows'], [3])
        self.assertEqual(self.request('android_preview', target=_NAMES[0], **export)['code'], 'resume_changed')
        self.get.assert_not_called()
        port = self.review('from_row', batch=batch, serve='2')
        self.assertEqual(port['requests'], 2)
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        start = self.approve(port, 'subscription_open')
        self.finish()
        result = self.request('status', claim=start['claim'])
        self.assertNotIn('password', result)
        self.assertEqual(result['state'], 'checked')
        self.assertFalse(self.request('results')['results']['can_select'])
        self.assertFalse(self.plan('from_row', batch=batch, serve='1')['ok'])
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], _NAMES * 4)


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mac cores')
class Loopback(unittest.TestCase):
    cli = lists.PrivateLists.cli
    apply = lists.PrivateLists.apply

    def setUp(self):
        native.NativeClients.setUp(self)
        self.enterContext(patch.object(local_network, 'route_addresses', return_value=('192.0.2.44',)))
        peer = self.home / 'peer.json'
        peer.write_text(json.dumps(self.peer))
        self.enterContext(native.NativeClients.launch(self, peer, [row['listen_port'] for row in self.peer['inbounds']]))
        local, _, remote = self.conf.read_bytes().splitlines()
        self.conf.write_bytes(local)
        body = local + b'\n' + remote
        self.bodies = [body]
        self.url = self.home / 'source.conf'
        self.url.write_text('https://' + feed._HOST + feed._PATH)
        self.url.chmod(0o600)
        self.publisher = feed.PrivateSubscription.publisher(self)
        self.publisher.answers = [(200, body)] * 6
        self.args[-1] = _TARGET
        self.options = ['--add-subscription', str(self.url), feed._HOST, lists.digest(body)]
        self.mode = ['--resumable']

    def test_cli_mihomo_resume_and_recheck_only_the_selected_trojan(self):
        probe = node_port._probe

        def stop(*args):
            result = probe(*args)
            signal.raise_signal(signal.SIGINT)
            return result

        plan = self.apply(self.cli())
        self.assertEqual(plan['requests'], 4)
        with patch.object(node_port, '_probe', side_effect=stop):
            first = self.apply(plan, expected=2)
        self.mode = ['--resume', first['resume']]
        tail = self.apply(self.cli())
        self.assertEqual((tail['partial']['next_service'], tail['requests']), (2, 3))
        done = self.apply(tail)
        self.assertEqual(self.origin.requests, [(name, None) for name in _NAMES] * 2)
        self.mode = ['--from-check', done['checked_receipt'], '--serve', '2', '--seconds', '1']
        review = self.apply(self.cli())
        self.assertEqual(review['requests'], 2)
        with patch.object(node_port.wireguard_port, '_password', return_value=lists._SECRET):
            live, closed = self.apply(review)
        self.assertEqual((live['host'], live['active_row'], closed['state']), ('127.0.0.1', 2, 'closed'))
        self.assertEqual([r['protocol'] for r in live['rows']], ['trojan'])
        self.assertEqual(self.origin.requests, [(name, None) for name in _NAMES] * 3)
        self.assertEqual(len(self.publisher.requests), 6)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_resume_and_use_the_selected_port(self):
        import httpx
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        vpn_distribution.install(self.server.app.data, archive=Path(os.environ[native._ARCHIVE]))
        panel = nodes.Commands.attach(self, self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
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

        area.locator('select').select_option('mixed_check')
        area.get_by_label('Your HTTPS hostname').fill(_TARGET)
        area.get_by_label('Full path to your private').fill(str(self.conf))
        button('Add subscription').click()
        area.get_by_label('Full path to your private').nth(1).fill(str(self.url))
        area.get_by_label('File 2 · Subscription · Subscription hostname').fill(feed._HOST)
        area.get_by_label('File 2 · Subscription · Expected SHA-256').fill(self.options[-1])
        button('Review sources').click()
        fetch = 'Fetch list for review'
        check = 'Fetch again and check nodes'
        approve(fetch)
        expect(area).to_contain_text('Up to 4 HTTPS requests')
        self.assertEqual(self.origin.requests, [])
        probe = node_port._probe
        inside, release = threading.Event(), threading.Event()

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
        button('Review unfinished rows').click()
        approve(fetch)
        expect(area).to_contain_text('Up to 3 HTTPS requests')
        expect(area).to_contain_text('Continue with service 2')
        approve(check)
        choices = button('Review this node in Gateway')
        expect(choices).to_have_count(2, timeout=15000)
        expect(button('Android pool')).to_be_visible()
        self.assertEqual(self.origin.requests, [(name, None) for name in _NAMES] * 2)
        area.get_by_label('Your HTTPS hostname').fill(_NAMES[0])
        expect(button('Android pool')).to_be_hidden()
        area.get_by_label('Your HTTPS hostname').fill(_TARGET)
        choices.nth(1).click()
        approve(fetch)
        expect(area).to_contain_text('Up to 2 HTTPS requests')
        expect(area).to_contain_text('Recheck passed row 2')
        approve('Fetch again and open checked port')
        expect(status).to_contain_text('Active row 2', timeout=15000)
        self.assertEqual(len(self.publisher.requests), 6)
        self.assertEqual(self.origin.requests, [(name, None) for name in _NAMES] * 3)
        port = int(re.search(r'127\.0\.0\.1:(\d+)', status.inner_text())[1])
        button('Show temporary password').click()
        password = area.locator('code').inner_text()
        for protocol, name in zip(('http', 'socks5'), _NAMES, strict=True):
            proxy = httpx.Proxy(f'{protocol}://127.0.0.1:{port}', auth=('workbench', password))
            with httpx.Client(proxy=proxy, trust_env=False, timeout=4,
                              verify=ssl.create_default_context(cafile=self.roots)) as client:
                self.assertEqual(client.head(f'https://{name}/').status_code, 204)
        self.assertEqual(self.origin.requests, [(name, None) for name in _NAMES] * 4)
        button('Close port').click()
        expect(status).to_contain_text('The port is closed.')
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port), timeout=1).close()
