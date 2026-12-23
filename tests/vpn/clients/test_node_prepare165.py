"""One private list. A simulated runtime by default, optional native loopback tests."""
from contextlib import contextmanager, ExitStack
import json
import os
import signal
import socket
from statistics import median
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port, node_port_pipeline
from proxy_workbench.vpn.wireguard import port_runtime as wireguard_port_runtime
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_node243 as checks, test_node_results202 as results, test_nodes201 as nodes
from tests.vpn import test_personalclient215 as native
from tests.support.offline_guard import offline_network


_FAST = ['--prepare-next']


@unittest.skipUnless(native.native_available(), 'native macOS or isolated Linux with pinned clients required')
class Native(unittest.TestCase):
    cli = native.NativeClients.cli
    launch = native.NativeClients.launch

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        native.NativeClients.setUp(self)

    def test_eight_rows_local_https(self):
        # Eight independent loopback Trojan/TLS listeners and a single local
        # HTTPS origin. Keep the fixture CA and addresses out of production.
        rows = self.peer['inbounds']
        template = rows[-1]
        rows.clear()
        ports = []
        with ExitStack() as stack:
            for index in range(8):
                sock = stack.enter_context(socket.socket())
                sock.bind((native._HOST, 0))
                port = sock.getsockname()[1]
                ports.append(port)
                rows.append(dict(template, listen_port=port, tag=f'trojan-{index}'))
        self.conf.write_text('\n'.join(
            f'trojan://{nodes._USER}@{native._HOST}:{port}?security=tls&sni=proxy.test' for port in ports))
        peer = self.home / 'peer.json'
        peer.write_text(json.dumps(self.peer))
        times = {False: [], True: []}
        benchmark = os.environ.get('PROXY_WORKBENCH_TEST_NODE_TIMING') == '1'
        with self.launch(peer, ports):
            for turn in range(5 if benchmark else 1):
                for fast in ((True, False) if turn % 2 else (False, True)):
                    flags = _FAST if fast else []
                    self.origin.requests.clear()
                    plan = self.cli(flags)
                    self.assertFalse(self.origin.requests)
                    self.assertEqual(plan['requests'], 8)
                    start = time.perf_counter()
                    report = self.cli([*flags, '--confirm-owner', '--confirm', plan['confirm']])
                    times[fast].append(time.perf_counter() - start)
                    self.assertEqual([r['row'] for r in report['rows']], list(range(1, 9)))
                    self.assertEqual([r['http_status'] for r in report['rows']], [204] * 8)
                    self.assertEqual(self.origin.requests, [('site.test', None)] * 8)
            if benchmark:
                for fast, samples in times.items():
                    print(f'prepare_next={fast} median={median(samples):.3f}s samples={[round(n, 3) for n in samples]}')
            self.origin.requests.clear()
            self.origin.status = 429
            plan = self.cli(_FAST)
            refused = self.cli([*_FAST, '--confirm-owner', '--confirm', plan['confirm']], expected=1)
            self.assertEqual((refused['rows'][0]['http_status'], refused['skipped']), (429, 7))
            self.assertEqual(self.origin.requests, [('site.test', None)])


@unittest.skipUnless(checks._POSIX, 'ordinary POSIX login')
class Local(unittest.TestCase):
    cli = checks.Local.cli
    run_plan = checks.Local.run_plan
    attach = nodes.Commands.attach
    launch = results.Results.launch
    request = results.Results.request
    begin = results.Results.begin
    pause = results.Results.pause
    checked = results.Results.checked

    def setUp(self):
        checks.Local.setUp(self)
        self.active = set()
        self.lock = threading.Lock()
        self.owns = self.enterContext(patch.object(wireguard_port_runtime, '_owns', return_value=True))
        self.start.side_effect = self.listen
        self.addCleanup(self.assertEqual, self.active, set())

    @contextmanager
    def listen(self, core, port, config, reservation):
        self.assertEqual(reservation.getsockname(), ('127.0.0.1', port))
        proxy, = json.loads(config.to_bytes())['proxies']
        with self.lock:
            self.active.add(port)
        try:
            yield SimpleNamespace(pid=proxy['port'], poll=lambda: None)
        finally:
            with self.lock:
                self.active.remove(port)

    def test_scope_and_explicit_review(self):
        plan = self.cli(*_FAST)
        self.assertEqual((plan['prepare_next'], plan['requests']), (True, 6))
        normal = self.cli()
        self.assertNotIn('prepare_next', normal)
        self.assertEqual(self.run_plan(plan=plan, expected=2)['code'], 'review_changed')
        self.assertEqual(self.run_plan(*_FAST, plan=normal, expected=2)['code'], 'review_changed')
        self.assertEqual(self.cli(*_FAST, '--confirm', plan['confirm'], expected=2)['code'], 'confirmation_required')
        with patch.object(node_port, '_download') as get:
            for flags in (self.extra, ['--serve', '2'], ['--serve', '2,1'], ['--export-port', '1',
                          '--client', 'mihomo', '--output', 'unused', '--port', '23456'],
                          ['--tun', '1'], ['--android-pool', '3', '--output', 'unused'],
                          ['--fetch-sha256', '0'*64], ['--fetch-sha256', '0'*64, '--resumable',
                                                       '--subscription-host', 'publisher.invalid']):
                with self.subTest(flags=flags):
                    self.assertFalse(self.cli(*_FAST, *flags, expected=2)['ok'])
            get.assert_not_called()
        self.args[-1] = ','.join(reversed(checks._TARGET.split(',')))
        self.assertEqual(self.run_plan(*_FAST, plan=plan, expected=2)['code'], 'review_changed')
        self.args[-1] = checks._TARGET
        self.conf.write_bytes(nodes._LIST + b'\n')
        self.assertEqual(self.run_plan(*_FAST, plan=plan, expected=2)['code'], 'review_changed')
        self.verified.assert_not_called()
        self.start.assert_not_called()
        self.probe.assert_not_called()

    def test_two_startups_one_ordered_probe_and_no_more_than_eight_rows(self):
        def links(n):
            return '\n'.join(nodes._TROJAN.replace(':443?', f':{8441+i}?') for i in range(n))

        self.conf.write_text(links(9))
        self.assertEqual(self.cli(*_FAST, expected=2)['code'], 'invalid_node_list')
        self.conf.write_text(links(8))
        names = [f'service-{i}.invalid' for i in range(8)]
        self.args[-1] = ','.join(names)
        barrier = threading.Barrier(2, timeout=4)
        caller = threading.current_thread()
        seen = []
        passwords = {}

        @contextmanager
        def start(core, port, config, reservation):
            with self.listen(core, port, config, reservation) as child:
                credentials, = json.loads(config.to_bytes())['authentication']
                passwords[credentials] = child.pid
                barrier.wait()
                yield child

        def probe(name, port, password, context, address):
            self.assertIs(threading.current_thread(), caller)
            self.assertIsNone(address)
            self.assertIn(port, self.active)
            self.assertLessEqual(len(self.active), 2)
            seen.append((passwords['workbench:' + password], name))
            return self.probe.return_value

        self.start.side_effect = start
        self.probe.side_effect = probe
        with patch.object(node_port_pipeline, '_revalidate', wraps=node_port_pipeline._revalidate) as verify:
            done = self.run_plan(*_FAST, *checks._START)
        self.assertEqual(done['available_rows'], list(range(1, 9)))
        self.assertEqual(seen, [(i, name) for i in range(8441, 8449) for name in names])
        self.assertEqual(len(passwords), 8)
        self.assertEqual(self.start.call_count, 8)
        self.assertEqual([call.args[1].pid for call in verify.call_args_list], list(range(8441, 8449)))
        self.assertEqual(self.cli(*checks._RESUME)['completed'], done['rows'])
        self.assertEqual(self.probe.call_count, 64)

    def test_stop_between_services_resume_once_with_either_preparation_mode(self):
        def stop(*args):
            if self.probe.call_count in (1, 4):
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        self.probe.side_effect = stop
        result = self.run_plan(*_FAST, *checks._START, expected=2)
        self.assertEqual((result['partial']['row'], result['partial']['next_service']), (1, 2))
        self.assertEqual(self.cli(*checks._RESUME)['requests'], 5)
        self.assertFalse(self.active)
        before = self.cli(*_FAST, *checks._RESUME)
        result = self.run_plan(*_FAST, *checks._RESUME, plan=before, expected=2)
        self.assertEqual(result['available_rows'], [1, 2])
        self.assertEqual(self.run_plan(*_FAST, *checks._RESUME, plan=before, expected=2)['code'], 'review_changed')
        self.assertEqual(self.run_plan(*checks._RESUME)['available_rows'], [1, 2, 3])
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], checks._TARGET.split(',') * 3)

    def test_refusal_closes_unused_listener_and_retires_resume(self):
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        report = self.run_plan(*_FAST, *checks._START, expected=1)
        self.assertEqual((report['rows'][0]['http_status'], report['skipped']), (429, 2))
        self.assertFalse({'checked_receipt', 'resume'} & report.keys())
        self.assertEqual(self.cli(*checks._RESUME, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 2)
        self.assertLessEqual(self.start.call_count, 2)

    def test_unused_spare_cannot_mask_a_refusal_or_hide_uncertain_cleanup(self):
        for error in ('core_start_failed', 'cleanup_unconfirmed'):
            with self.subTest(error=error):
                prepared = threading.Event()

                @contextmanager
                def start(*args):
                    with self.listen(*args) as child:
                        if child.pid == 18443:
                            prepared.set()
                            if error == 'core_start_failed':
                                raise VpnError(error)
                            yield child
                            raise VpnError(error)
                        yield child

                def refuse(*args):
                    self.assertTrue(prepared.wait(4))
                    return dict(result='target_refused', http_status=429)

                self.start.side_effect = start
                self.probe.side_effect = refuse
                self.probe.reset_mock()
                report = self.run_plan(*_FAST, '--resumable', expected=1 if error == 'core_start_failed' else 2)
                self.assertEqual(report['rows'][0]['http_status'], 429)
                self.assertEqual(report.get('code'), None if error == 'core_start_failed' else error)
                self.assertFalse({'checked_receipt', 'resume'} & report.keys())
                self.assertEqual(self.probe.call_count, 1)
                self.assertFalse(self.active)

    def test_interrupted_while_preparing_starts_no_service(self):
        self.launch()
        started = threading.Barrier(3, timeout=4)
        finish = threading.Event()

        @contextmanager
        def wait(*args):
            with self.listen(*args) as child:
                started.wait()
                self.assertTrue(finish.wait(4))
                yield child

        self.start.side_effect = wait
        run = self.begin(self.request('preview', prepare_next=True, **self.spec))
        job = self.panel.job
        try:
            started.wait()
            self.assertEqual(self.request('stop', session=run['session'])['state'], 'stopping')
        finally:
            finish.set()
            job.join(4)
        self.assertFalse(job.is_alive())
        self.assertFalse(self.active)
        self.probe.assert_not_called()
        self.assertEqual(self.request('status')['state'], 'closed')

    def test_spare_startup_failure_receipt_continues_without_repeating_a_service(self):
        @contextmanager
        def fail(*args):
            with self.listen(*args) as child:
                if child.pid == 18443:
                    raise VpnError('core_start_failed')
                yield child

        self.start.side_effect = fail
        report = self.run_plan(*_FAST, '--resumable', expected=2)
        self.assertEqual((report['code'], report['available_rows']), ('core_start_failed', [1]))
        self.assertEqual(self.probe.call_count, 2)
        self.assertFalse(self.active)
        self.start.side_effect = self.listen
        resume = [*_FAST, '--resume', report['resume']]
        self.assertEqual(self.run_plan(*resume)['available_rows'], [1, 2, 3])
        self.assertEqual(self.cli(*resume, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 6)

    def test_dead_spare_must_not_receive_a_password_or_consume_the_saved_result(self):
        # Force the idle handoff even if this machine starts the simulated
        # listener only after the caller has begun waiting for it.
        check = node_port_pipeline._revalidate
        def verify(runtime, child, port, *, idle):
            check(runtime, child, port, idle=child.pid == 18443)

        self.owns.return_value = False
        with patch.object(node_port_pipeline, '_revalidate', verify):
            report = self.run_plan(*_FAST, *checks._START, expected=2)
        self.assertEqual(report['code'], 'listener_unverified')
        self.assertEqual((report['available_rows'], report['resume']), ([1], 'morning'))
        self.assertEqual(self.probe.call_count, 2)
        self.assertFalse(self.active)
        self.owns.return_value = True
        self.assertEqual(self.cli(*checks._RESUME)['requests'], 4)
        self.assertEqual(self.run_plan(*_FAST, *checks._RESUME)['available_rows'], [1, 2, 3])
        self.assertEqual(self.probe.call_count, 6)

    def test_changed_policy_after_preparation_stops_the_next_request(self):
        def change(*args):
            (self.home / 'denylist.txt').write_text('https://assets.invalid:443\n')
            return self.probe.return_value

        self.probe.side_effect = change
        self.assertEqual(self.run_plan(*_FAST, expected=2)['code'], 'local_policy')
        self.assertEqual(self.probe.call_count, 1)

    def test_desktop_cancel_then_resume_and_reject_other_operations(self):
        self.launch()
        for spec in (dict(serve=1), dict(serve='2,1'), dict(add_conf=[str(self.conf)])):
            self.assertEqual(self.request('preview', prepare_next=True, **(self.spec | spec))['code'], 'invalid_request')
        for value in (1, 'true', [], None, False):
            self.assertEqual(self.request('preview', prepare_next=value, **self.spec)['code'], 'invalid_request')
        self.spec['prepare_next'] = True
        first = self.pause()
        self.assertTrue(first['resume'])
        self.assertFalse(self.active)
        plan = self.request('resume', batch=first['batch'], **self.spec)
        self.assertEqual((plan['prepare_next'], plan['requests']), (True, 2))
        self.begin(plan)
        if worker := self.panel.job:
            worker.join(4)
            self.assertFalse(worker.is_alive())
        self.assertEqual(self.request('status')['state'], 'checked')
        self.assertEqual(self.probe.call_count, 3)
        latest = self.request('results')['results']
        self.assertEqual([row['row'] for row in latest['rows']], [1, 2, 3])
        self.assertEqual(self.request('from_row', batch=latest['batch'],
                                      **dict(self.spec, serve=1))['code'], 'invalid_request')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_review_invalidated_by_mode_change(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        panel = page.locator('#node-port')
        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill(checks._TARGET)
        fast = panel.get_by_label('Prepare the next node')
        review = panel.get_by_role('button', name='Review nodes', exact=True)
        run = panel.get_by_role('button', name='Check all nodes', exact=True)
        expect(fast).not_to_be_checked()
        review.click()
        expect(run).to_be_disabled()
        fast.check()
        expect(run).to_be_hidden()
        review.click()
        expect(panel).to_contain_text('Up to two local cores, one HTTPS check at a time')
        expect(panel).to_contain_text('Up to 6 HTTPS requests')
        self.start.assert_not_called()
        panel.get_by_label('I control the selected nodes').check()
        run.click()
        expect(panel.locator('tbody tr')).to_have_count(3)
        expect(panel.locator('tbody tr').last).to_contain_text('HTTP 204')
        self.assertEqual(self.probe.call_count, 6)
        self.assertEqual(self.start.call_count, 3)
        panel.get_by_label('Additional .conf files').fill(str(self.conf))
        expect(fast).to_be_hidden()
