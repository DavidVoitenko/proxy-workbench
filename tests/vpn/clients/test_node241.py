"""Continue an owned service list in order. Only synthetic nodes and loopback traffic."""
from contextlib import contextmanager, nullcontext
import json
import os
import signal
import ssl
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_network
from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_nodes201 as nodes, test_node_results202 as results, test_resumeprofile213 as resume
from tests.project import test_subscriptions232 as lists
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _ConnectHandler, _EchoHandler, _leaf_cert


_NAMES = ['owner.invalid', 'status.invalid', 'assets.invalid']
_TARGET = ','.join(_NAMES)
_POSIX = sys.platform in ('darwin', 'linux') and os.geteuid() != 0


@unittest.skipUnless(_POSIX, 'non-root POSIX')
class CLI(unittest.TestCase):
    cli = nodes.Commands.cli
    run_plan = resume.Resume.run_plan
    interrupt = resume.Resume.interrupt

    def setUp(self):
        resume.Resume.setUp(self)
        self.args[-1] = _TARGET
        self.conf.write_text(nodes._TROJAN)

    def test_two_interruptions_one_real_head_per_service(self):
        root = issue('Local continuation test CA')
        contexts = {}
        for name in _NAMES:
            leaf = _leaf_cert(root, name)
            cert, key = self.home/'cert.pem', self.home/'key.pem'
            cert.write_bytes(pem(leaf))
            key.write_bytes(private_key(leaf))
            contexts[name] = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexts[name].load_cert_chain(cert, key)
        self.enterContext(patch.object(node_port, '_context',
            side_effect=lambda: ssl.create_default_context(cadata=pem(root).decode())))
        observed = []

        def head(handler):
            observed.append((handler.headers['Host'], handler.path))
            handler.send_response_only(200 + len(observed))
            handler.end_headers()

        @contextmanager
        def start(core, port, config, reservation):
            reservation.close()
            with local_network.LocalHTTPServer(('127.0.0.1', port), _ConnectHandler) as server:
                server.tls = contexts[_NAMES[len(observed)]]
                server.lock, server.tunnels = threading.Lock(), []
                worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
                worker.start()
                try:
                    yield SimpleNamespace(poll=lambda: None)
                finally:
                    server.shutdown()
                    worker.join(3)

        def probe(*args):
            result = self.real_probe(*args)
            if len(observed) in (1, 2):
                signal.raise_signal(signal.SIGINT)
            return result

        self.enterContext(patch.object(_EchoHandler, 'do_HEAD', head, create=True))
        self.start.side_effect, self.probe.side_effect = start, probe
        flags = ['--resumable']
        plan = self.cli(*flags)
        deadline = plan['expires_at']
        for number in (1, 2):
            stop = self.run_plan(*flags, plan=plan, expected=2)
            self.assertEqual(stop['rows'], [])
            self.assertNotIn('checked_receipt', stop)
            self.assertNotIn('available_rows', stop)
            self.assertEqual(stop['partial']['next_service'], number + 1)
            self.assertEqual(self.cli('--from-check', stop['resume'], '--serve', '1', expected=2)['code'],
                             'row_not_passed')
            flags = ['--resume', stop['resume']]
            plan = self.cli(*flags)
            self.assertEqual(plan['partial'], stop['partial'])
            self.assertEqual(plan['completed'], [])
            self.assertEqual((plan['requests'], plan['expires_at']), (3 - number, deadline))
        done = self.run_plan(*flags, plan=plan)
        self.assertEqual(done['available_rows'], [1])
        row, = done['rows']
        self.assertEqual([c['http_status'] for c in row['checks']], [201, 202, 203])
        self.assertEqual(row['elapsed_ms'], sum(c['elapsed_ms'] for c in row['checks']))
        self.assertEqual(observed, [(name, '/') for name in _NAMES])
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'confirmation_used')

    def test_identical_source_network_approval_and_first_deadline_required(self):
        stop = self.interrupt()
        receipt = stop['resume']
        flags = ['--resume', receipt]
        plan = self.cli(*flags)
        for invalid in (receipt.replace('nr2.', 'nr1.'), receipt.replace('204-8', '204-9')):
            self.assertEqual(self.cli('--resume', invalid, expected=2)['code'], 'resume_changed')
        self.assertEqual(self.cli(*flags, '--confirm', plan['confirm'], expected=2)['code'], 'confirmation_required')
        self.args[-1] = ','.join(reversed(_NAMES))
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'resume_changed')
        self.args[-1] = _TARGET
        with patch.object(local_network, 'route_addresses', return_value=('192.0.2.99',)):
            self.assertEqual(self.cli(*flags, expected=2)['code'], 'resume_changed')
        with patch.object(time, 'time', return_value=stop['expires_at']):
            self.assertEqual(self.run_plan(*flags, plan=plan, expected=2)['code'], 'review_expired')
        self.conf.write_text(nodes._TROJAN + '\n')
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'resume_changed')
        self.assertEqual(self.probe.call_count, 1)

    def test_no_success_if_deadline_passes_during_shutdown(self):
        stop = self.interrupt()
        clock = self.enterContext(patch.object(time, 'time', return_value=stop['expires_at'] - 1))

        @contextmanager
        def expire(*args):
            yield SimpleNamespace(poll=lambda: None)
            clock.return_value = stop['expires_at']

        self.start.side_effect = expire
        result = self.run_plan('--resume', stop['resume'], expected=2)
        self.assertEqual(result['code'], 'review_expired')
        self.assertNotIn('checked_receipt', result)
        self.assertFalse(result['ok'])

    def test_complete_row_receipt_partial_row_and_new_port_check(self):
        self.conf.write_bytes(nodes._LIST)
        def stop_at_boundary(*args):
            if self.probe.call_count in (3, 4):
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        self.probe.side_effect = stop_at_boundary
        first = self.run_plan('--resumable', expected=2)
        self.assertTrue(first['resume'].startswith('nr1.'))
        second = self.run_plan('--resume', first['resume'], expected=2)
        self.assertEqual(second['rows'], first['rows'])
        self.assertEqual(second['partial']['row'], 2)
        self.assertEqual(second['available_rows'], [1])
        token = second['checked_receipt']
        self.assertEqual(self.cli('--resume', token)['requests'], 5)
        self.assertEqual(self.cli('--from-check', token, '--serve', '2', expected=2)['code'], 'row_not_passed')
        flags = ['--from-check', token, '--serve', '1']
        self.assertEqual(self.cli(*flags)['requests'], 3)
        self.probe.side_effect = [self.probe.return_value] * 2 + [dict(result='target_refused', http_status=429)]
        with patch.object(node_port.wireguard_port, '_password', return_value='synthetic-private-password'):
            reply = self.run_plan(*flags, expected=1)
        self.assertEqual(reply['state'], 'checked')
        self.assertEqual([c.args[0] for c in self.probe.call_args_list[-3:]], _NAMES)
        self.assertEqual(self.start.call_count, 3)
        self.assertEqual(self.cli('--resume', token, expected=2)['code'], 'confirmation_used')

    def test_refusal_during_core_exit_and_failed_service_cannot_pass(self):
        for failure in (dict(result='timeout'), dict(result='path_unconfirmed'),
                        dict(result='target_refused', http_status=429)):
            with self.subTest(failure=failure):
                stop = self.interrupt()
                self.probe.side_effect = [failure]
                refused = failure['result'] == 'target_refused'
                checks = iter([None, 1 if refused else None])
                original = self.start.side_effect
                self.start.side_effect = lambda *a: nullcontext(SimpleNamespace(poll=lambda: next(checks)))
                report = self.run_plan('--resume', stop['resume'], expected=2 if refused else 1)
                self.start.side_effect = original
                self.assertEqual(report['rows'][0]['checks'], [self.probe.return_value, failure])
                self.assertFalse(report['ok'])
                self.assertNotIn('resume', report)
                self.assertNotIn('checked_receipt', report)
                self.assertEqual(self.cli('--resume', stop['resume'], expected=2)['code'], 'confirmation_used')


@unittest.skipUnless(_POSIX, 'non-root POSIX')
class Desktop(unittest.TestCase):
    attach = nodes.Commands.attach
    begin = results.Results.begin
    checked = results.Results.checked
    pause = results.Results.pause
    finish = lists.Subscriptions.finish

    def setUp(self):
        nodes.Commands.setUp(self)
        self.conf.write_text(nodes._TROJAN)
        results.Results.launch(self)
        self.spec['target'] = _TARGET

    def request(self, action, **fields):
        result = results.Results.request(self, action, **fields)
        for marker in ('nr2.', 'nc1.', 'nr1.', 'checked_receipt', 'status.invalid', 'assets.invalid'):
            self.assertNotIn(marker, json.dumps(result))
        return result

    def test_resume_twice_then_recheck_every_service_for_port(self):
        first = self.pause()
        batch = first['batch']
        self.assertEqual(first['rows'], [])
        self.assertTrue(first['resume'])
        self.assertEqual(first['partial']['checks'], [self.checked])
        self.assertFalse(self.request('from_row', batch=batch, **(self.spec | dict(serve=1)))['ok'])
        self.assertFalse(self.request('resume', batch=batch, **self.spec, partial=first['partial'])['ok'])
        self.assertFalse(self.request('resume', batch=batch, **(self.spec | dict(target='a.invalid,b.invalid')))['ok'])
        review = self.request('resume', batch=batch, **self.spec)
        self.assertEqual(review['requests'], 2)

        def pause(*args):
            self.panel.stop.set()
            return self.checked

        self.probe.side_effect = pause
        self.begin(review)
        self.finish()
        self.probe.side_effect = None
        second = self.request('results')['results']
        self.assertEqual((second['batch'], second['expires_at']), (batch, first['expires_at']))
        review = self.request('resume', batch=batch, **self.spec)
        self.assertEqual((review['partial']['next_service'], review['requests']), (3, 1))
        self.begin(review)
        self.finish()
        status = self.request('status')
        self.assertTrue(status['ok'])
        self.assertEqual(status['rows'][0]['elapsed_ms'], 24)
        self.assertFalse(self.begin(review)['ok'])
        port = self.request('from_row', batch=batch, **(self.spec | dict(serve=1)))
        self.assertEqual(port['requests'], 3)
        self.probe.side_effect = [self.checked, self.checked, dict(result='target_refused', http_status=429)]
        self.begin(port)
        self.finish()
        self.assertFalse(self.request('status')['ok'])
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], _NAMES * 2)
        self.assertEqual(self.start.call_count, 4)
        self.assertEqual(list(self.home.glob('.pwb-node-*')), [])

    def test_prior_timeout_and_file_order_survive_resumption(self):
        duplicate = self.home / 'second.conf'
        duplicate.write_bytes(nodes._LIST)
        duplicate.chmod(0o600)
        self.spec['add_conf'] = [str(duplicate)]

        def probe(*args):
            if self.probe.call_count == 1:
                return dict(result='timeout')
            self.panel.stop.set()
            return self.checked

        self.probe.side_effect = probe
        self.begin(self.request('preview', **self.spec))
        self.finish()
        first = self.request('results')['results']
        self.assertEqual(first['partial']['source'], 2)
        self.assertFalse(first['can_select'])
        moved = dict(self.spec, path=str(duplicate), add_conf=[str(self.conf)])
        self.assertFalse(self.request('resume', batch=first['batch'], **moved)['ok'])
        review = self.request('resume', batch=first['batch'], **self.spec)
        self.assertEqual(review['requests'], 5)
        self.probe.side_effect = None
        self.begin(review)
        self.finish()
        status = self.request('status')
        self.assertFalse(status['ok'])
        self.assertEqual([r['result'] for r in status['rows']], ['timeout', 'passed', 'passed'])
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], _NAMES[:1] + _NAMES * 2)

    def test_expiration_network_and_late_refusal(self):
        saved = self.pause()
        with patch.object(time, 'time', return_value=saved['expires_at']):
            self.assertFalse(self.request('resume', batch=saved['batch'], **self.spec)['ok'])
        saved = self.pause()
        self.app._host_vpn_generation = 1
        self.assertFalse(self.request('resume', batch=saved['batch'], **self.spec)['ok'])
        saved = self.pause()
        def refuse(*args):
            self.panel.stop.set()
            return dict(result='target_refused', http_status=429)
        self.probe.side_effect = refuse
        self.begin(self.request('resume', batch=saved['batch'], **self.spec))
        self.finish()
        done = self.request('results')['results']
        self.assertFalse(done['resume'])
        self.assertNotIn('partial', done)
        self.assertEqual(done['rows'][0]['result'], 'target_refused')
        self.assertEqual(self.probe.call_count, 4)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_resume_after_first_service(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        panel = self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        area = page.locator('#node-port')
        def button(name):
            return area.get_by_role('button', name=name, exact=True)
        def approve():
            area.get_by_label('I control the selected nodes').check()
            button('Check all nodes').click()

        area.get_by_label('Full path to your private').fill(str(self.conf))
        area.get_by_label('Your HTTPS hostname').fill(_TARGET)
        inside, release = threading.Event(), threading.Event()
        def probe(*args):
            inside.set()
            self.assertTrue(release.wait(15))
            return self.checked
        self.probe.side_effect = probe
        button('Review nodes').click()
        approve()
        try:
            self.assertTrue(inside.wait(4))
            expect(area).to_contain_text('Checking nodes')
            button('Cancel').click()
            # Keep the HEAD in flight until the stop POST has reached the owner.
            self.assertTrue(panel.stop.wait(5))
        finally:
            release.set()
        expect(area).to_contain_text('Continue with service 2')
        self.probe.side_effect = None
        button('Review unfinished rows').click()
        expect(area).to_contain_text('Up to 2 HTTPS requests')
        expect(area).to_contain_text('Continue with service 2')
        expect(button('Check all nodes')).to_be_disabled()
        approve()
        expect(area).to_contain_text('Service 3 · HTTP 204')
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], _NAMES)


@unittest.skipUnless(_POSIX, 'non-root POSIX')
class Subscriptions(unittest.TestCase):
    setUp = lists.Subscriptions.setUp
    attach = lists.Subscriptions.attach
    prepare = lists.Subscriptions.prepare
    approve = lists.Subscriptions.approve
    finish = lists.Subscriptions.finish
    request = lists.Subscriptions.request
    review = lists.Subscriptions.review
    plan = lists.Subscriptions.plan
    check = lists.Subscriptions.check

    def test_pinned_gets_repeat_but_the_first_head_does_not(self):
        self.spec['target'] = _TARGET
        def stop(*args):
            self.panel.stop.set()
            return self.probe.return_value
        self.probe.side_effect = stop
        saved = self.check(self.review())
        self.assertEqual(saved['partial']['source'], 1)
        self.assertFalse(saved['can_select'])
        self.assertNotIn('nr2.', str(saved))
        self.probe.side_effect = None
        self.assertFalse(self.plan('from_row', batch=saved['batch'], serve='1')['ok'])
        self.assertFalse(self.plan('resume', batch=saved['batch'], fetch_sha256='b'*64)['ok'])
        tail = self.review('resume', batch=saved['batch'])
        self.assertEqual((tail['requests'], tail['partial']['next_service']), (8, 2))
        done = self.check(tail)
        self.assertEqual(len(done['rows']), 3)
        self.assertEqual(self.fetch.call_count, 16)
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], _NAMES * 3)
