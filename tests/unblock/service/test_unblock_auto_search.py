"""The search of the one button while it runs: the component beside it, the network, and an end at any moment."""
import asyncio
import itertools
import os
import random
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.ways import desync
from proxy_workbench.unblock.diagnosis import diagnose, diagnose_net
from proxy_workbench.unblock.service import (
    actions as service_actions, auto as service_auto, files as service_files, programs as service_programs,
)
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.tools import Tool
from tests.unblock.service.test_unblock_auto import Case
from tests.unblock.service.test_unblock_service import link, until


class ComponentTests(Case):
    """The component of 20 MB is downloaded beside the looks that do without it."""

    def setUp(self):
        super().setUp()
        self.gate, self.begun, self.fault, self.installs, self.installed = threading.Event(), threading.Event(), None, [], False
        self.addCleanup(self.gate.set)

        def install(found, job, path=None):
            self.installs.append(job)
            self.begun.set()
            self.gate.wait(10)
            if job.stopped():
                raise UnblockError('cancelled')
            if self.fault:
                raise UnblockError(self.fault)
            self.installed = True
        self.service.core = lambda: dict(installed=self.installed, version='v1', download_bytes=5)
        self.real_install = service_files.install_core
        patch = mock.patch.object(service_files, 'install_core', install)
        patch.start()
        self.addCleanup(patch.stop)

    def press(self, **fields):
        return self.service.jobs.get(self.ok('auto.start', system_proxy=False, **fields)['job'])

    def test_the_network_and_the_bypass_are_looked_at_meanwhile(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        job = self.press()
        until(lambda: self.service.private.get('desync'))       # The bypass is chosen already.
        self.assertLessEqual({'network', 'address', None, desync.DEFAULTS[0].name}, set(self.asked))
        self.assertEqual((job.state, self.sessions, self.ok('state')['auto']['installing']), ('running', [], True))
        self.gate.set()
        self.assertTrue(self.service.jobs.wait(job, 5))
        self.assertEqual((job.result, self.ok('state')['auto']['installing']), (dict(way='without_server'), False))

    def test_a_key_waits_for_the_component(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        job = self.press()
        until(lambda: self.steps().get('own', ('',))[0] == 'trying')
        time.sleep(.1)
        self.assertNotIn(['Mine'], self.asked)
        self.gate.set()
        self.assertTrue(self.service.jobs.wait(job, 5))
        self.assertEqual(job.result, dict(way='own'))

    def test_its_failure_ends_the_search_with_its_code(self):
        self.fault = 'download_failed'
        job = self.press()
        until(lambda: 'network' in self.asked)
        self.gate.set()
        self.assertTrue(self.service.jobs.wait(job, 5))
        state = self.ok('state')
        self.assertEqual((job.state, job.code, state['auto']['code'], state['auto']['running'], self.sessions),
                         ('failed', 'download_failed', 'download_failed', False, []))
        self.fault = None                                       # A new press is a new attempt.
        self.bypass.add(desync.DEFAULTS[0].name)
        self.assertEqual(self.start()['result'], dict(way='without_server'))

    def test_a_cancel_ends_the_download_too(self):
        for how in ('cancel', 'stop'):
            self.begun.clear()
            job = self.press()
            self.assertTrue(self.begun.wait(5))
            self.ok('cancel', job=job.id) if how == 'cancel' else self.ok('stop')
            self.assertTrue(self.service.jobs.wait(job, 5))
            until(lambda: self.installs[-1].stopped())
            until(lambda: not self.service.auto._gate.locked())
            self.assertEqual((job.state, self.ok('state')['auto']['steps']), ('cancelled', []), how)
        self.gate.set()
        time.sleep(.1)
        self.assertFalse(self.installed)

    def test_the_next_press_goes_on_with_the_same_download(self):
        with mock.patch.object(service_auto.Auto, 'probe', lambda auto, strategy, sites: self.partly(sites)):
            self.assertEqual(self.start(allow_public=False)['code'], 'nothing_worked')
            self.opens.add('Public')
            job = self.press(allow_public=True)
            until(lambda: self.steps().get('public', ('',))[0] == 'trying')
            self.assertEqual((self.installed, self.ok('state')['auto']['installing']), (False, True))
            self.gate.set()
            self.assertTrue(self.service.jobs.wait(job, 5))
        self.assertEqual((job.result, len(self.installs)), (dict(way='public'), 1))

    def test_the_bytes_go_to_the_search_that_waits_and_never_to_nobody(self):
        """The real installer with an imitated network: a download that outlives its search."""
        steps, installed = {name: threading.Event() for name in ('more', 'end')}, [False]
        self.service.core = lambda: dict(installed=installed[0], version='v1', download_bytes=5)

        def install(data, *, guard, progress, **more):
            progress(1, 5)
            steps['more'].wait(10)
            progress(4, 5)
            steps['end'].wait(10)
            guard(None)
            installed[0] = True
            return dict(ok=True, version='v1')

        def shown():
            return [(row['done'], row['total']) for row in self.ok('state')['jobs'] if row['action'] == 'auto.start']
        with mock.patch.object(service_files, 'install_core', self.real_install), \
                mock.patch('proxy_workbench.vpn.distribution.install', install), \
                mock.patch.object(service_auto.Auto, 'probe', lambda auto, strategy, sites: self.partly(sites)):
            self.assertEqual(self.start(allow_public=False)['code'], 'nothing_worked')
            self.opens.add('Public')
            job = self.press(allow_public=True)
            until(lambda: self.steps().get('public', ('',))[0] == 'trying')
            steps['more'].set()
            until(lambda: shown()[-1] == (4, 5))
            self.assertNotEqual(shown()[0], (4, 5))
            steps['end'].set()
            self.assertTrue(self.service.jobs.wait(job, 5))
        self.assertEqual((job.result, job.done), (dict(way='public'), 0))
        auto = self.service.auto
        auto._last = None                                       # The watch has let the last job go.
        auto._bytes(3, 5)
        done = self.service.loop.run(self.ended())
        auto._installed(done)

    async def ended(self):
        task = asyncio.ensure_future(asyncio.sleep(0))
        await task
        return task

    async def partly(self, sites):
        """A blocked network: the ordinary sites open and the others do not."""
        return {site: None if site == service_auto.SITES[-1] else 'site_unreachable' for site in sites}

    def test_a_line_filled_by_the_download_is_no_block(self):
        async def probe(auto, strategy, sites):
            self.asked.append(strategy and strategy.name)
            return dict.fromkeys(sites, None if self.installed and strategy else 'site_unreachable')
        with mock.patch.object(service_auto.Auto, 'probe', probe):
            job = self.press(allow_public=True)
            until(lambda: self.asked.count(None) == 1 and desync.DEFAULTS[-1].name in self.asked)
            self.gate.set()
            self.assertTrue(self.service.jobs.wait(job, 5))
        self.assertEqual((job.result, self.asked.count(None)), (dict(way='without_server'), 2))


class NetworkLookTests(Case):
    """The real look over a network where every answer takes its full time."""

    def look(self, visit):
        async def system_dns(network, host, *, timeout):
            await asyncio.sleep(.02)
            return diagnose_net.DNS('ok', ('192.0.2.1',))
        real = self.real_whitelist

        async def quic(network, *_, **options):
            return 'silent'
        with mock.patch.object(diagnose, 'whitelist', lambda network: real(network)), \
                mock.patch.object(diagnose, 'BUSY', .1), mock.patch.object(diagnose, '_public', lambda ip: True), \
                mock.patch.dict(service_auto.BUDGET, network=1.0), \
                mock.patch.object(diagnose_net.Network, 'system_dns', system_dns), \
                mock.patch.object(diagnose_net.Network, 'quic', quic), \
                mock.patch.object(diagnose_net, '_routed', lambda ip: ':' not in ip), \
                mock.patch.object(diagnose_net.Network, 'visit', visit):
            self.service.finding = None
            return self.service.loop.run(self.service.auto._look())

    def test_a_second_look_that_ends_too_late_does_not_hide_that_there_is_no_network(self):
        sent = []

        async def silent(network, ip, port, name, **options):
            sent.append(name)
            answer = 'refused' if len(sent) % 2 else 'timeout'
            await asyncio.sleep(.5)                             # One look fits into the time, two do not.
            return diagnose_net.Visit(answer)
        self.assertEqual(self.look(silent), 'offline')
        self.assertGreater(len(sent), len(set(sent)))           # It was in the second look when the time ran out.

        async def partly(network, ip, port, name, **options):
            await asyncio.sleep(.5)
            allowed = name in diagnose.ALLOWED[:1]
            return diagnose_net.Visit('ok', 'ok') if allowed else diagnose_net.Visit('refused')
        self.assertEqual(self.look(partly), 'unknown')


class CancelTests(Case):
    """Cancel, stop and a new start at every moment: the job ends at once and nothing of the search stays on."""

    def setUp(self):
        super().setUp()
        self.ok('save_options', allow_public=True, system_proxy=True)
        self.opens.add('Public')
        self.slow = .01

    def press(self, how, ident):
        """From the loop itself, so that it lands exactly between two steps."""
        if how == 'cancel':
            self.service.jobs.cancel(ident)
        else:
            asyncio.ensure_future(service_actions._stopped(self.service))

    def quiet(self, note):
        """Nothing runs, nothing is switched on, and the next search has the way free."""
        auto, connection = self.service.auto, self.service.connection
        end = time.monotonic() + 5
        for again in (False, True):                             # A step that comes too late would show the second time.
            while True:
                state = self.ok('state')
                found = dict(gate=auto._gate.locked(), turn=connection._turn.locked() or connection.stopping,
                             auto=state['auto']['running'], session=state['session']['running'], way=auto.way,
                             port=connection.session and 'open', computer=self.adapter.fields, ready=auto._ready,
                             tor=state['tools']['tor']['running'], looking=self.service.sites.busy)
                if not any(found.values()):
                    break
                self.assertFalse(again, f'{note}: it came back, {found}')
                self.assertLess(time.monotonic(), end, f'{note}: {found}')
                time.sleep(.005)
            time.sleep(.02)

    def test_between_any_two_steps(self):
        real_work, real_climb = service_auto.Auto.work, service_auto.Auto._climb
        moment = SimpleNamespace(left=0, how='', job=None, pressed=False)

        class Counted:
            """Passes a coroutine through and presses the button at one of the places where it waits."""

            def __init__(self, work):
                self.work = work

            def __await__(self):
                value = error = None
                while True:
                    try:
                        waits = self.work.throw(error) if error else self.work.send(value)
                    except StopIteration as end:
                        return end.value
                    moment.left -= 1
                    if moment.left == 0:
                        moment.pressed = True
                        test.press(moment.how, moment.job)
                    value = error = None
                    try:
                        value = yield waits
                    except BaseException as exc:
                        error = exc
        test = self

        async def work(auto, job, settings):
            moment.job = job.id
            return await Counted(real_work(auto, job, settings))

        async def climb(auto, first):
            return await Counted(real_climb(auto, first))
        rounds, installed = 0, [True]

        def install(found, job, path=None):
            time.sleep(.03)
            if job.stopped():
                raise UnblockError('cancelled')
            installed[0] = True
        self.service.core = lambda: dict(installed=installed[0], version='v1', download_bytes=5)
        with mock.patch.object(service_auto.Auto, 'work', work), mock.patch.object(service_auto.Auto, '_climb', climb), \
                mock.patch.object(service_files, 'install_core', install):
            for how, (name, ready) in itertools.product(('cancel', 'stop'), (
                    ('Public', True), ('Public', False), ('DE · 1.1.1.9', True))):
                self.opens.clear()
                self.opens.add(name)
                for number in range(1, 200):
                    # Always the whole ladder: nothing is remembered, saved or known about this network.
                    self.service.private.set(auto_ways=None)
                    self.service.store.save_public([])
                    self.service.store.save_group('found', [])
                    self.service.finding, self.publication, installed[0] = None, [], ready
                    moment.left, moment.how, moment.pressed = number, how, False
                    note = f'{how} at wait {number} on the way to {name}'
                    ident = self.ok('auto.start')['job']
                    begun = time.monotonic()
                    row = until(lambda ident=ident: next((row for row in self.ok('state')['jobs'] if row['id'] == ident
                                                          and row['state'] != 'running'), None))
                    if not moment.pressed:
                        self.assertEqual(row['state'], 'done', note)
                        self.ok('stop')
                        self.quiet(note)
                        break
                    rounds += 1
                    self.assertEqual(row['state'], 'cancelled', note)
                    self.assertLess(time.monotonic() - begun, 5, note)
                    self.quiet(note)
        self.assertGreater(rounds, 40)

    def test_just_before_a_step_begins(self):
        """The step still had its first turn after the search was over, and its download of lists ran on alone."""
        self.assertEqual(self.job('auto.start')['result'], dict(way='public'))
        self.ok('stop')                                         # It is remembered, so it does not wait for the look.
        self.quiet('before')
        self.service.finding, self.slow, real, moment = None, .5, service_auto.Auto._step, {}

        async def look(network=None):
            await asyncio.sleep(5)

        async def step(auto, way):
            moment[way] = auto.network
            self.press('cancel', auto._last.id)
            return await real(auto, way)
        with mock.patch.object(service_auto.Auto, '_step', step), mock.patch.object(diagnose, 'whitelist', look):
            self.assertEqual(self.job('auto.start')['state'], 'cancelled')
        self.assertEqual(moment, dict(public=None))
        begun = time.monotonic()
        self.quiet('after the cancellation')
        self.assertLess(time.monotonic() - begun, .4, 'the download was ended and not waited for')

    def test_at_random_moments_beside_other_load(self):
        dice = random.Random(7)
        # Processes, like other suites: a thread would hold our GIL. They end by themselves if this run is killed.
        burn = 'import time\nend = time.monotonic() + 60\nwhile time.monotonic() < end: sum(range(9999))'
        for _ in range(min(3, os.cpu_count() or 2)):
            load = subprocess.Popen([sys.executable, '-I', '-c', burn])
            self.addCleanup(load.wait)
            self.addCleanup(load.kill)
        for number in range(50):
            how = dice.choice(('cancel', 'stop', 'again'))
            ident = self.ok('auto.start')['job']
            time.sleep(dice.random() * .25)
            if how == 'stop':
                self.ok('stop')
            else:
                self.ok('cancel', job=ident)
            job = self.service.jobs.get(ident)
            self.assertTrue(self.service.jobs.wait(job, 5), f'{how} {number}: still {job.state}')
            if how == 'again' and job.state == 'cancelled':     # At once, while the first one may still be tidying up.
                second = self.service.jobs.get(self.ok('auto.start')['job'])
                self.assertTrue(self.service.jobs.wait(second, 20))
                self.assertEqual((second.state, second.result), ('done', dict(way='public')), number)
                until(lambda: self.view()['system_proxy'])
            if job.state == 'cancelled' and how != 'again':
                self.quiet(f'{how} {number}')
            else:
                self.ok('stop')
                self.quiet(f'{how} {number}')

    def test_the_next_search_is_not_ended_by_the_last_one(self):
        self.slow, real = 30, self.service.connection.stop

        async def slow_stop():                                  # What a busy computer does to it.
            await asyncio.sleep(.3)
            await real()
        with mock.patch.object(self.service.connection, 'stop', slow_stop):
            first = self.ok('auto.start')['job']
            until(lambda: self.steps().get('public', ('',))[0] == 'trying')
            self.ok('cancel', job=first)
            self.slow = 0
            self.assertEqual(self.job('auto.start')['result'], dict(way='public'))
            time.sleep(.5)
            self.assertEqual((self.view()['phase'], self.view()['way']), ('connected', 'public'))
            self.assertEqual(len(self.sessions), 1)             # The watch would hide the damage by connecting again.
            self.assertNotIn('looking_for_another_way', self.codes())
            second = self.ok('auto.start')['job']
            self.ok('stop')
            until(lambda: self.service.jobs.get(second).state == 'cancelled')
        self.quiet('after stop')

    def test_a_thread_that_ends_too_late_switches_nothing_on(self):
        gate, reached = threading.Event(), threading.Event()
        real = self.service.connection.check

        def check(settings):
            reached.set()
            gate.wait(5)
            return real(settings)
        with mock.patch.object(self.service.connection, 'check', check):
            ident = self.ok('auto.start')['job']
            self.assertTrue(reached.wait(5))
            self.ok('cancel', job=ident)
            self.quiet('while the thread still works')
            gate.set()
            time.sleep(.2)
        self.assertEqual((self.sessions, self.adapter.writes), ([], []))

    def test_a_tor_that_was_just_being_started_is_ended(self):
        self.opens.clear()
        gate, reached = threading.Event(), threading.Event()

        def tor_start(found, **options):
            reached.set()
            gate.wait(5)

            async def close():
                closed.append(True)
            found.loop.run(found.hold('tor', Tool(lambda: dict(progress=1), close)))
        closed = []
        with mock.patch.object(self.service, 'tor_available', return_value=True), \
                mock.patch.object(service_programs, 'tor_start', tor_start):
            ident = self.ok('auto.start')['job']
            self.assertTrue(reached.wait(10))
            self.ok('cancel', job=ident)
            self.assertEqual(self.service.jobs.get(ident).state, 'cancelled')
            gate.set()
            self.quiet('after the start of Tor has ended')
        self.assertEqual(closed, [True])

    def test_the_page_sees_the_cancel_at_once(self):
        self.slow, real = 30, self.service.connection.give_up
        gate = threading.Event()

        async def slow_end():
            await service_auto.blocking(gate.wait, 5)
            await real()
        with mock.patch.object(self.service.connection, 'give_up', slow_end):
            ident = self.ok('auto.start')['job']
            until(lambda: self.steps().get('public', ('',))[0] == 'trying')
            self.ok('cancel', job=ident)
            until(lambda: not self.ok('state')['auto']['running'], 1)
            self.assertTrue(self.service.auto._gate.locked())   # The end itself still takes its time.
            self.assertEqual(self.ok('state')['auto']['steps'], [])
            gate.set()
        self.quiet('after the end')

    def test_a_wish_to_hide_while_waiting_is_kept(self):
        self.slow, real = 30, self.service.connection.give_up
        gate = threading.Event()

        async def slow_end():
            await service_auto.blocking(gate.wait, 5)
            await real()
        auto = self.service.auto
        with mock.patch.object(self.service.connection, 'give_up', slow_end):
            first = self.ok('auto.start')['job']
            until(lambda: self.steps().get('public', ('',))[0] == 'trying')
            self.ok('cancel', job=first)
            second = self.ok('auto.start')['job']
            until(lambda: auto._waiting is not None)
            self.ok('save_options', hide_address=True)
            until(lambda: auto._waiting['hide_address'])
            gate.set()
            until(lambda: auto.running)
            self.assertTrue(auto._settings['hide_address'])
            self.ok('cancel', job=second)
            self.quiet('at the end')

    def test_a_cancel_after_the_last_step_is_put_right(self):
        auto = self.service.auto
        self.assertEqual(self.job('auto.start')['state'], 'done')
        until(lambda: self.view()['system_proxy'])
        until(lambda: auto._last is None)
        auto._last = SimpleNamespace(state='cancelled')
        self.quiet('the watch has ended it')

    def test_a_failure_of_our_own_search_does_not_block_the_watch(self):
        auto = self.service.auto

        async def broken():
            raise RuntimeError('broken')

        async def spawn():
            auto.running = True
            auto._spawn(broken)
        self.service.loop.run(spawn())
        until(lambda: not auto.running)
        self.assertEqual(self.job('auto.start')['state'], 'done')

    def test_a_cancel_with_the_last_step_wins(self):
        real = self.service.auto._search

        async def search(first=None):
            await real(first)
            self.service.jobs.get(ident[0])._stop.set()         # Pressed now, delivered later.
        ident = []
        with mock.patch.object(self.service.auto, '_search', search):
            start = self.service.jobs.start

            def remember(*args, **options):
                job = start(*args, **options)
                ident.append(job.id)
                return job
            with mock.patch.object(self.service.jobs, 'start', remember):
                self.assertEqual(self.job('auto.start')['state'], 'cancelled')
        self.quiet('at the end')


if __name__ == '__main__':
    unittest.main()
