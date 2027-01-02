"""The service of proxy_workbench.unblock: jobs, confirmations, the connection, its owner and its end.

The system proxy is the real switch over a fake adapter in a temporary folder, so no
setting of this computer is read or written. `LiveTests` repeats the main road with the
pinned Mihomo on both ends and needs PROXY_WORKBENCH_TEST_CORE_DATA.
"""
from __future__ import annotations

import ast
import asyncio
import base64
from dataclasses import replace
import functools
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import inspect
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.network import pace, system_proxy
from proxy_workbench.unblock.connection import controller, pins, runtime
from proxy_workbench.unblock.nodes import seed
from proxy_workbench.unblock.servers import server
from proxy_workbench.unblock.service import (
    service, auto as service_auto, connection as service_connection, exit as service_exit, guard as service_guard,
    jobs as service_jobs, promise as service_promise, shield as service_shield, truth as service_truth,
)
from proxy_workbench.proxies.export import antidetect
from proxy_workbench.gateway.rotation import automatic as rotation, mobile as rotation_mobile, modem as rotation_modem
from proxy_workbench.network.dns import system as system_dns, system_apply as system_dns_apply
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError


LIVE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
ROOT = Path(service.__file__).parents[1]
PASSWORD = 'very-secret-password'


def link(name, port=443, password=PASSWORD, host='192.0.2.1'):
    account = base64.urlsafe_b64encode(f'aes-128-gcm:{password}'.encode()).decode().rstrip('=')
    return f'ss://{account}@{host}:{port}#{name}'


def until(ready, limit=60):         # Only a failure takes long. A busy machine is not one.
    end = time.monotonic() + limit
    while not (found := ready()):
        if time.monotonic() > end:
            raise AssertionError('timeout')
        time.sleep(.01)
    return found


def strangers_at_home(case, *more):
    """The strangers of a test with the real core stand on 127.0.0.1 and `more`. The application refuses a server from a
    public list with such an address (test_security_desk_nodes), so these tests have to allow it."""
    allowed = pins._literal_allowed
    patch = mock.patch.object(pins, '_literal_allowed', lambda text: text in ('127.0.0.1', *more) or allowed(text))
    patch.start()
    case.addCleanup(patch.stop)


class Adapter:
    """The proxy settings of an imaginary computer."""

    def __init__(self):
        self.fields, self.writes = {}, []

    def read(self):
        return system_proxy.Snapshot('service', dict(self.fields), False, False, False, False)

    def compare_exchange(self, expected, replacement):
        if expected.fields != self.fields:
            return False
        self.fields = dict(replacement)
        self.writes.append(dict(replacement))
        return True


class Session(runtime.Ruled):
    """What `Connection` uses of `runtime.Session`. Nodes answer when their name is in `alive`."""
    alive, gate, answer, rule, component = set(), None, 'auth', None, True

    def __init__(self, kill_switch, on_event):
        self.kill_switch, self.on_event, self.port, self._instance = kill_switch, on_event, 41234, 'one'
        self.nodes, self.phase, self.chosen, self.now, self.system, self.log = (), 'off', None, None, None, []
        self.options = None
        self._op, self.open_port, self.failure, self.code = threading.RLock(), True, 'timeout', None
        self._defer = 0
        self.waits = lambda: False

    def start(self, nodes, options):
        with self._op:
            self._needs_core(nodes)
            self.phase, self.nodes, self.options = 'starting', tuple(nodes), options
            self.log.append('start')
            gate = self.gate
        if gate is not None:
            gate.wait(10)
        with self._op:
            found = self._run_settle_locked() if self.phase != 'off' else None
            state = self._state_locked()
        self._emit(found)
        return state

    def _needs_core(self, nodes):
        if not self.component and [node.key for node in nodes] != [service_promise.CLOSED.key]:
            raise UnblockError('core_missing')

    @property
    def held(self):
        return self.closes

    @property
    def loaded(self):
        """The options as the document of the core has them."""
        return self.strict(self.options)

    def _emit(self, found):
        if found is not None:
            self.on_event(dict(event='node_found', name=found))

    def _settle_locked(self):
        """What the real one does by the same rule, see `runtime.Ruled`."""
        if not self.nodes and self.rule is not None and not self.rule.back():
            self.nodes, self.options = (service_promise.CLOSED,), self.options and replace(self.options, mode='all')
        answers = [node for node in self.nodes if node.name in self.alive]
        good = [node for node in answers if self.permitted(node, self.options)]
        pinned = [node for node in good if node.key[:16] == self.chosen]
        before, self.now = self.now, (pinned or good or [None])[0]
        self.phase = 'on' if good or not self.nodes else 'no_node'     # Without nodes only the bypass works.
        self.code = 'exit_unproven' if answers and not good else None
        return self.now.name if self.now and self.now is not before else None

    def _run_settle_locked(self):
        before = self.now
        self._defer += 1
        try:
            self.settle()
        finally:
            self._defer -= 1
        return self.now.name if self.now and self.now is not before else None

    def settle(self):
        with self._op:
            found = self._settle_locked()
            if self._defer:
                return
        self._emit(found)

    def look(self):
        with self._op:
            found = self._run_settle_locked() if self.phase in ('on', 'no_node') and self.options is not None else None
        self._emit(found)

    def reload(self, nodes, options, finish=False):
        with self._op:
            self._needs_core(nodes)
            self.nodes, self.options = tuple(nodes), options
            self.log.append('reload')
            found = self._run_settle_locked()
            state = self._state_locked()
        self._emit(found)
        return state

    def part_port(self):
        self.log.append('part_port')

    def change(self, **options):
        with self._op:
            self.options = replace(self.options, **options)
            self.log.append('change')
            found = self._run_settle_locked() if self.phase in ('on', 'no_node') and self.options is not None else None
            state = self._state_locked()
        self._emit(found)
        return state

    def select(self, ident):
        with self._op:
            if ident and ident not in {node.key[:16] for node in self.nodes}:
                raise UnblockError('unknown_node')
            self.chosen = ident
            found = self._run_settle_locked()
            state = self._state_locked()
        self._emit(found)
        return state

    def decline(self):
        """Another wish while the system still asks about the first one."""
        with self._op:
            gate = self.gate if self.phase == 'starting' else None
            if gate is not None:
                self.phase = 'off'
                self.log.append('decline')
        if gate is not None:
            gate.set()

    def test(self, names=None):
        if names is None:
            self.failure = self.answer
        return [controller.Result(node, None, None if names and node.name in self.alive else self.answer)
                for node in self.nodes if names is None or node.key[:16] in names]

    def stop(self):
        with self._op:
            system, gate = self.system, self.gate
            self.log.append('stop')
            self.phase, self.nodes, self.now = 'off', (), None
        if system is not None:
            system.disable()
        if gate is not None:
            gate.set()

    def _state_locked(self):
        rows = [dict(node.public(), delay=20 if node.name in self.alive else None,
                     code=None if node.name in self.alive else self.failure) for node in self.nodes]
        return dict(state=self.phase, code=self.code, nodes=rows, selected=self.chosen or 'auto', started_at=1.0,
                    current=next((row for row in rows if self.now and row['id'] == self.now.key[:16]), None),
                    traffic=dict(up_total=3, down_total=4))

    def state(self):
        with self._op:
            return self._state_locked()

    def serving(self):
        return self.phase == 'on' or (self.closes or self.waits()) and self.phase != 'off'

    def credentials(self):
        return None

    @property
    def personal(self):
        return all(node.source == 'personal' for node in self.nodes)

    def system_proxy(self, manager=None):
        self.system = self.system or runtime.SystemProxy(self, manager)
        return self.system


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(self.threads_end)
        self.data = Path(folder.name).resolve()
        self.adapter = Adapter()
        self.sessions = []
        self.packed = []                        # The public servers that came inside the package.
        self.enterContext(mock.patch.object(seed, 'nodes', lambda limited=False: list(self.packed)))
        self.exits, self.proved = {}, []        # What sites see behind a node; whose exit was looked at before it was used.

        def prove(ways):
            for way in ways:
                self.proved.append(way[-1].name)
                self.service.exits.keep(way, self.exits.get(way[-1].name, f'of {way[-1].name}'))

        async def own(exits):
            found, auto = self.exits.get(None, 'my own'), exits._service.auto
            if type(found) is str:
                found = service_auto.Address(found)
            auto._direct = (exits._service.network(), found) if found is not None else auto._direct
            return found
        for name, stand_in in (('_apart', lambda exits, ways, *_: prove(ways)), ('own', own),
                               ('_beside', lambda exits, session, ways: prove(ways))):
            self.enterContext(mock.patch.object(service_exit.Exits, name, stand_in))
        self.truths = SimpleNamespace(passes=True, clock=False, other_vpn=False, address=None, asked=[])

        async def clock(*args, **options):
            self.truths.asked.append('clock')
            return self.truths.clock

        async def address(proxy=None):
            return self.truths.address

        def datagrams(port, *args, **options):
            self.truths.asked.append('datagrams')
            found = self.truths.passes
            return found(self.sessions[-1].now) if callable(found) else found
        for name, value in dict(clock_wrong=clock, datagrams=datagrams,
                                _other_vpn=lambda: self.truths.other_vpn,
                                _notice=lambda kind, language=None: self.truths.asked.append(kind)).items():
            self.enterContext(mock.patch.object(service_truth, name, value))
        self.enterContext(mock.patch.object(service_auto, 'exit_address', address))
        Session.alive, Session.gate, Session.answer = {'One', 'Two'}, None, 'auth'
        quiet = mock.patch.object(service_guard, 'FIRST', 1000.0)       # Its own tests look at the connection.
        quiet.start()
        self.addCleanup(quiet.stop)
        self.service = self.make()
        self.addCleanup(lambda: self.service.close())           # Also one that a test has made after it.

    @staticmethod
    def threads_end():
        """A cancelled call ends by itself and may still write a file, so its folder has to wait."""
        end = time.monotonic() + 5
        for thread in threading.enumerate():
            if thread.name == 'unblock-call':
                thread.join(max(0, end - time.monotonic()))

    def manager(self):
        return runtime._Manager(None, self.data / 'system-proxy', system_proxy.MacOS, self.adapter)

    def make(self, **options):
        found = service.Service(self.data, manager=self.manager(), **options)
        found.tick, found.patience = .02, .2
        found.core = lambda: dict(installed=True, version='v1', download_bytes=5)
        found.guard.known = ()              # Nothing here asks a real site.
        found.tor_available = lambda: False

        def session(settings):
            self.sessions.append(Session(settings['kill_switch'], found._session_event))
            self.sessions[-1].waits = lambda: found.auto.waits
            return self.sessions[-1]
        found.session = session
        return found

    def act(self, action, **fields):
        return self.service.act({'action': action, **fields})

    def ok(self, action, **fields):
        reply = self.act(action, **fields)
        self.assertTrue(reply['ok'], reply)
        return reply

    def job(self, action, **fields):
        ident = self.ok(action, **fields)['job']
        return until(lambda: next((row for row in self.ok('state')['jobs']
                                   if row['id'] == ident and row['state'] != 'running'), None))

    def view(self):
        return self.ok('state')['session']

    def phase(self, wanted, limit=10):
        return until(lambda: (found := self.view())['phase'] == wanted and found, limit)

    def codes(self):
        return [row['code'] for row in self.ok('state')['events']]

    def connect(self, *names, **options):
        options = dict(dict(system_proxy=False), **options)
        self.ok('add', text='\n'.join(link(name, 443 + index) for index, name in enumerate(names or ('One',))))
        self.ok('start', **options)
        return self.phase('connected')

    def ident(self, name):
        return next(row['id'] for row in self.ok('state')['nodes'] if row['name'] == name)


class PreferenceTests(Case):
    def test_only_what_the_person_has_chosen_gets_the_traffic_back(self):
        own = Node('Own', parse_link(link('Own')).options, 'personal')
        stranger = Node('Stranger', parse_link(link('Stranger')).options, 'public')
        self.assertEqual([self.service._prefers(node) for node in (own, stranger)], [True, False])
        self.service.private.set(stars={stranger.key[:16]: 1})
        self.assertTrue(self.service._prefers(stranger), 'a favourite')
        self.service.private.set(stars={}, selected=stranger.key[:16])
        self.assertTrue(self.service._prefers(stranger), 'chosen by hand')
        self.service.private.set(selected='')
        self.assertFalse(self.service._prefers(stranger))
        with mock.patch.object(self.service, 'options', lambda: dict(strategy='fallback')):
            self.assertTrue(self.service._prefers(stranger), 'the first of an order of his own')

    def test_session_strategy_counts_and_internal_fallbacks_do_not(self):
        own = Node('Own', parse_link(link('Own', 443, host='192.0.2.1')).options, 'personal')
        stranger = Node('Stranger', parse_link(link('Stranger', 444, host='192.0.2.2')).options, 'public')
        stranger2 = Node('Stranger2', parse_link(link('Stranger2', 445, host='192.0.2.3')).options, 'public')
        self.service.store.save_public([stranger, stranger2])
        self.assertEqual(self.service.options()['strategy'], 'auto')

        # Unsaved fallback in the current session (as `unblock up --strategy fallback`) counts as the person's choice.
        with mock.patch.object(self.service.sites, 'choose', lambda nodes, *args, **kwargs: list(nodes)):
            Session.alive = {'Stranger', 'Stranger2'}
            self.ok('start', strategy='fallback', remember=False, allow_public=True, system_proxy=False)
            until(lambda: self.service.connection.steady() and self.view()['phase'] == 'connected')
            self.assertEqual(self.service.options()['strategy'], 'auto')
            self.assertTrue(self.service._prefers(stranger))

            # Internal fallback added for AI services is not the person's choice.
            self.ok('start', strategy='auto', must_open=['chatgpt'], remember=False, allow_public=True,
                    system_proxy=False)
            until(lambda: self.service.connection.steady() and self.view()['phase'] == 'connected')
            self.assertEqual(self.service.connection.settings['strategy'], 'fallback')
            self.assertFalse(self.service._prefers(stranger))
            self.assertTrue(self.service._prefers(own))

            # Explicit fallback together with AI services IS the person's choice.
            self.ok('start', strategy='fallback', must_open=['chatgpt'], remember=False, allow_public=True,
                    system_proxy=False)
            until(lambda: self.service.connection.steady() and self.view()['phase'] == 'connected')
            self.assertTrue(self.service._prefers(stranger))

        # Even if saved strategy is fallback, internal ladder / only='public' / pairs do not make strangers preferred.
        with mock.patch.object(self.service, 'options', lambda: {**service_connection.OPTIONS, 'strategy': 'fallback'}):
            for extra in (dict(ladder=True), dict(only='public'), dict(pairs=['aaa:bbb'])):
                self.service.connection.settings = {**service_connection.OPTIONS, 'strategy': 'fallback', **extra}
                self.assertFalse(self.service._prefers(stranger), extra)
                self.assertTrue(self.service._prefers(own), extra)
            self.service.private.set(stars={stranger.key[:16]: 1})
            self.service.connection.settings = {**service_connection.OPTIONS, 'strategy': 'fallback', 'ladder': True}
            self.assertTrue(self.service._prefers(stranger))

    def test_double_pair_with_own_first_server_keeps_return_and_stranger_pair_does_not(self):
        from tests.unblock.connection import test_unblock_runtime as rt
        own_entry = Node('OwnEntry', parse_link(link('OwnEntry', 443, host='192.0.2.10')).options, 'personal')
        stranger_entry = Node('StrEntry', parse_link(link('StrEntry', 444, host='192.0.2.11')).options, 'public')
        stranger_entry2 = Node('StrEntry2', parse_link(link('StrEntry2', 445, host='192.0.2.12')).options, 'public')
        exit1 = Node.build(dict(type='ss', server='exit1.test', port=443, cipher='aes-128-gcm',
                                password='secret-of-node'), 'exit1', 'public')
        exit2 = Node.build(dict(type='ss', server='exit2.test', port=443, cipher='aes-128-gcm',
                                password='secret-of-node'), 'exit2', 'public')
        pair_own = service_shield.Pair(service_shield.Seen(own_entry, 10), service_shield.Seen(exit1, 20))
        pair_str = service_shield.Pair(service_shield.Seen(stranger_entry, 10), service_shield.Seen(exit2, 20))
        pair_str1 = service_shield.Pair(service_shield.Seen(stranger_entry2, 10), service_shield.Seen(exit1, 20))
        self.service.shield.keep([pair_own, pair_str, pair_str1])
        self.service.connection.session = mock.Mock()
        self.service.connection.settings = {
            **service_connection.OPTIONS, 'only': 'double', 'strategy': 'fallback', 'ladder': True,
            'pairs': [pair_own.ident, pair_str.ident],
        }
        self.assertTrue(self.service._prefers(exit1))
        self.assertFalse(self.service._prefers(exit2))
        self.service.private.set(stars={stranger_entry.key[:16]: 1})
        self.assertTrue(self.service._prefers(exit2))
        self.service.private.set(stars={})

        # Verify through a real Session with the fake core.
        cores = rt.SessionCase()
        cores.setUp()
        self.addCleanup(cores.doCleanups)

        def run_pair_case(pairs, expect_after_recovery):
            self.service.connection.settings = {
                **service_connection.OPTIONS, 'only': 'double', 'strategy': 'fallback', 'ladder': True,
                'pairs': [pair.ident for pair in pairs],
            }
            cores.health(exit1=1, exit2=30)
            session = cores.session(timing=replace(rt.FAST, probe=3600, hesitate=.1, spare=3600))
            session.prefers = self.service._prefers
            self.service.connection.session = session
            with mock.patch.object(pins, 'look', lambda nodes: tuple(nodes)), mock.patch.object(
                    pins, 'table', lambda nodes: {'exit1.test': ('192.0.2.13',), 'exit2.test': ('192.0.2.14',)}):
                session.start([exit1, exit2], rt.Options(strategy='fallback'))
                cores.wait(lambda: cores.current(session) == 'exit1' and session._heard
                           and all(row['code'] != 'not_checked' for row in session.state()['nodes']))
                cores.health(exit1='error', exit2=30, logs=rt.SessionTests.REFUSED.replace('a.test', 'exit1.test'))
                cores.after_takeover(session, 'exit2')
                try:
                    session._core.controller.delay('exit1', rt.URL)
                except UnblockError:
                    pass
                cores.health(exit1=1, exit2=30)
                session._core.controller.delay('exit1', rt.URL)
                looked, look = threading.Event(), session._look_home

                def watch(core):
                    before = session._home_at
                    look(core)
                    if session._home_at != before:
                        looked.set()
                session._look_home = watch
                session._home_at = 0.0
                session._kick.set()
                self.assertTrue(looked.wait(5))
                if expect_after_recovery == 'exit1':
                    cores.wait(lambda: cores.current(session) == 'exit1')
                else:
                    self.assertEqual(cores.current(session), 'exit2')
                    self.assertEqual(session._core.controller.proxy('Open').get('now'), 'exit2')
                session.stop()

        run_pair_case([pair_own, pair_str], 'exit1')
        run_pair_case([pair_str1, pair_str], 'exit2')


class JobTests(unittest.TestCase):
    def setUp(self):
        self.loop = service_jobs.Loop()
        self.addCleanup(self.loop.close)
        self.jobs = service_jobs.Jobs(self.loop)

    def test_progress_result_and_bounded_history(self):
        async def work(job):
            job.progress(3, 7)
            return dict(value=1)
        rows = []
        for _ in range(service_jobs.HISTORY + 5):
            rows.append(self.jobs.start('test', work))
            self.assertTrue(self.jobs.wait(rows[-1], 5))
        found = self.jobs.rows()
        self.assertEqual(len(found), service_jobs.HISTORY)
        self.assertEqual(found[-1]['id'], rows[-1].id)
        self.assertEqual({key: found[-1][key] for key in ('done', 'total', 'state', 'result', 'code')},
                         dict(done=3, total=7, state='done', result=dict(value=1), code=None))

    def test_cancel_reaches_the_coroutine_and_the_blocking_call(self):
        ended, seen = threading.Event(), threading.Event()

        async def work(job):
            def call():
                while not job.stopped():
                    time.sleep(.005)
                seen.set()
            try:
                await service_jobs.blocking(call)
            finally:
                ended.set()
        job = self.jobs.start('test', work)
        time.sleep(.05)
        with self.assertRaisesRegex(UnblockError, 'busy'):
            self.jobs.start('test', work)
        self.jobs.cancel(job.id)
        self.assertTrue(ended.wait(5) and seen.wait(5) and self.jobs.wait(job, 5))
        self.assertEqual((job.state, job.code), ('cancelled', 'cancelled'))
        with self.assertRaisesRegex(UnblockError, 'job_missing'):
            self.jobs.cancel('unknown')

    def test_an_unexpected_error_leaves_a_closed_code_and_a_line_without_the_text(self):
        async def work(job):
            raise KeyError(link('One'))
        with self.assertLogs('proxy_workbench.unblock', 'WARNING') as logs:
            job = self.jobs.start('test', work)
            self.assertTrue(self.jobs.wait(job, 5))
        self.assertEqual((job.state, job.code), ('failed', 'unavailable'))
        self.assertIn('KeyError', logs.output[0])
        self.assertNotIn('ss://', ''.join(logs.output))

    def test_codes_are_closed_and_translated(self):
        self.assertEqual(service_jobs.failure(UnblockError('store_damaged')),
                         dict(ok=False, code='storage_failed', reason='store_damaged'))
        self.assertEqual(service_jobs.failure(system_proxy.ProxyError('settings_changed'))['code'], 'settings_changed')
        # The network closes every encrypted resolver: the page has advice for that, not a request to report a bug.
        self.assertEqual(service_jobs.failure(UnblockError('dns_failed')),
                         dict(ok=False, code='no_working_resolver', reason='dns_failed'))
        with self.assertLogs('proxy_workbench.unblock', 'WARNING') as logs:
            self.assertEqual(service_jobs.failure(UnblockError('vless://secret'))['code'], 'unavailable')
        self.assertNotIn('secret', logs.output[0])

    def test_every_code_raised_by_the_modules_is_listed(self):
        raised = {}
        extra = (rotation, rotation_mobile, rotation_modem, system_dns, system_dns_apply, antidetect)
        for path in (*ROOT.rglob('*.py'), *(Path(module.__file__) for module in extra)):
            for node in ast.walk(ast.parse(path.read_text('utf-8'))):
                if (isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'UnblockError' and node.args
                        and isinstance(node.args[0], ast.Constant) and type(node.args[0].value) is str):
                    raised.setdefault(node.args[0].value, path.name)
        known = service_jobs.CODES | service_jobs.ALIASES.keys()
        missing = {code: name for code, name in raised.items() if code not in known}
        self.assertEqual(missing, {}, 'add these codes to CODES in service_jobs.py')
        self.assertLessEqual(set(service_jobs.ALIASES.values()), service_jobs.CODES)

    def test_reasons_that_a_helper_hands_on_reach_the_page(self):
        # They are no argument of an error in the source, so the test above does not see them.
        from proxy_workbench.unblock.ways import dns_tunnel
        for code in ('turn_dns_failed', 'turn_integrity', 'peer_dns_failed', 'tunnel_exited',
                     *dns_tunnel._REASONS, *dns_tunnel._FATAL):
            self.assertEqual(service_jobs.code_of(UnblockError(code)), (code, None))

    def test_calls_fit_the_signatures_of_the_modules(self):
        """The modules change on their own. This finds a renamed function or argument without running it."""
        checked = set()
        for path in sorted((*(ROOT / 'service').rglob('*.py'), ROOT / 'sharing/homepc.py'), key=lambda path: path.name):
            package = '.'.join(('proxy_workbench.unblock', *path.relative_to(ROOT).parent.parts))
            for scope in ast.walk(ast.parse(path.read_text('utf-8'))):
                if not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                names = {}
                for node in ast.walk(scope):
                    if isinstance(node, ast.ImportFrom) and (node.level or node.module.startswith('proxy_workbench')):
                        base = importlib.import_module('.' * node.level + (node.module or ''), package)
                        for item in node.names:
                            if item.name == 'elevated' and not (ROOT / 'connection/elevated.py').exists():
                                continue            # An optional part: `capabilities` says that it is not there.
                            if not hasattr(base, item.name):
                                importlib.import_module(f'{base.__name__}.{item.name}')
                            names[item.asname or item.name] = getattr(base, item.name)
                for node in ast.walk(scope):
                    call = node if isinstance(node, ast.Call) else None
                    if call is None:
                        continue
                    target, given = call.func, call.args
                    if getattr(target, 'id', '') in ('blocking', 'partial') and given:
                        target, given = given[0], given[1:]         # The function is passed on with its arguments.
                    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                        owner = names.get(target.value.id)
                        found = getattr(owner, target.attr) if inspect.ismodule(owner) else None
                    else:
                        found = names.get(getattr(target, 'id', None))
                    if not callable(found) or any(isinstance(item, ast.Starred) for item in given):
                        continue
                    keywords = {item.arg: None for item in call.keywords if item.arg}
                    bind = inspect.signature(found)
                    whole = len(keywords) == len(call.keywords) and getattr(call.func, 'id', '') != 'partial'
                    with self.subTest(place=f'{path.name}:{call.lineno}', call=ast.unparse(target)):
                        (bind.bind if whole else bind.bind_partial)(*[None] * len(given), **keywords)
                    checked.add(ast.unparse(target))
        self.assertGreater(len(checked), 60)

    def test_a_confirmation_works_once_for_its_own_plan(self):
        now = [0.0]
        store = service_jobs.Confirmations(clock=lambda: now[0])
        first, second = store.issue('server', 'plan 1'), store.issue('server', 'plan 2')
        for action, token, code in (('server', first, 'confirm_expired'), ('sharing', second, 'confirm_expired'),
                                    ('server', None, 'confirm_required'), ('server', 'ю', 'confirm_expired')):
            with self.assertRaisesRegex(UnblockError, code):
                store.take(action, token)
        self.assertEqual(store.take('server', second), 'plan 2')
        with self.assertRaisesRegex(UnblockError, 'confirm_expired'):
            store.take('server', second)
        third = store.issue('server', 'plan 3')
        now[0] = service_jobs.REVIEW_SECONDS
        with self.assertRaisesRegex(UnblockError, 'confirm_expired'):
            store.take('server', third)


class RequestTests(Case):
    def test_requests_are_checked_against_a_closed_list_of_fields(self):
        for payload, code in ((None, 'invalid_request'), ([], 'invalid_request'), ({}, 'invalid_request'),
                              ({'action': 'nope'}, 'unknown_action'), ({'action': 'add'}, 'invalid_request'),
                              ({'action': 'add', 'text': 5}, 'invalid_request'),
                              ({'action': 'state', 'extra': 1}, 'invalid_request'),
                              ({'action': 'enable', 'ids': [1], 'enabled': True}, 'invalid_request'),
                              ({'action': 'enable', 'ids': [], 'enabled': 1}, 'invalid_request'),
                              ({'action': 'start', 'async': True}, 'invalid_request')):
            with self.subTest(payload=payload):
                self.assertEqual(self.service.act(payload), dict(ok=False, code=code))

    def test_state_has_the_shape_of_the_contract_and_no_secrets(self):
        self.ok('add', text=link('One'))
        self.service.store.add_subscription('https://sub.example.org/very-secret-token')
        state = self.ok('state')
        self.assertEqual(state.keys() - {'recovery', 'restoring', 'returning', 'dns_recovery', 'saved', 'without_server', 'capabilities', 'auto', 'guard', 'reserve', 'many', 'networks', 'truth', 'pins', 'first_way', 'shield', 'game', 'vault', 'stay', 'pause', 'previous', 'recent', 'ended'}, {'ok', 'core', 'session', 'nodes', 'subscriptions', 'tools',
                                                                       'jobs', 'events', 'options'})
        self.assertLessEqual({'running', 'phase', 'mode', 'strategy', 'current', 'port', 'system_proxy',
                              'kill_switch', 'up', 'down', 'since'}, state['session'].keys())
        self.assertLessEqual({'id', 'name', 'kind', 'server', 'port', 'transport', 'security', 'sni', 'source',
                              'subscription', 'enabled', 'last'}, state['nodes'][0].keys())
        self.assertLessEqual({'id', 'host', 'count', 'updated', 'error', 'used', 'total', 'expires'},
                             state['subscriptions'][0].keys())
        self.assertLessEqual({'desync', 'telegram', 'tor', 'sharing'}, state['tools'].keys())
        self.assertIsNone(state['session']['code'])
        text = json.dumps(state)
        self.assertNotIn(PASSWORD, text)
        self.assertNotIn('very-secret-token', text)

    def test_the_list_of_nodes(self):
        reply = self.ok('add', text='\n'.join([link('One'), link('One'), 'not a key', link('Two', 444)]))
        self.assertEqual((reply['added'], reply['duplicates']), (2, 1))
        self.assertEqual([row['line'] for row in reply['skipped']], [3])
        one = self.ident('One')
        self.ok('rename', id=one, name=' New\nname ')
        self.assertEqual(self.ident('New name'), one)
        self.ok('enable', ids=[one], enabled=False)
        self.assertEqual([node.name for node in self.service.usable(False)], ['Two'])
        self.assertEqual(self.ok('remove', ids=[one])['removed'], 1)
        self.assertEqual(self.service.private.get('names'), {})
        self.assertEqual(self.act('remove', ids=['0' * 16]), dict(ok=False, code='unknown_node', reason='unknown_id'))

    def test_removal_of_a_chosen_server_requires_confirmation_for_the_whole_request(self):
        self.ok('add', text='\n'.join([link('One'), link('Two', 444), link('Three', 445)]))
        pair = [self.ident('One'), self.ident('Two')]
        self.ok('save_options', chain=pair)
        other = self.ident('Three')
        for ids in ([pair[0]], [other, pair[1]], [self.service.find(pair[0]).key]):
            self.assertEqual(self.act('remove', ids=ids), dict(ok=False, code='server_in_chain'))
        self.assertEqual(self.act('remove', ids=pair, confirmed=False)['code'], 'server_in_chain')
        self.assertEqual(self.act('remove', ids=pair, confirmed=1)['code'], 'invalid_request')
        self.assertEqual(len(self.ok('state')['nodes']), 3)
        self.assertEqual(self.ok('remove', ids=[other])['removed'], 1)
        self.assertEqual(self.ok('remove', ids=[pair[1]], confirmed=True)['removed'], 1)
        self.assertEqual(self.ok('state')['options']['chain'], pair)

    def test_removing_a_subscription_checks_which_servers_would_disappear(self):
        async def fetch(url):
            return link('Two', 444).encode()
        self.ok('add', text=link('One'))
        with mock.patch.object(self.service, 'fetch', return_value=fetch):
            self.job('subscribe', url='https://sub.example.org/list')
        subscription = self.ok('state')['subscriptions'][0]['id']
        self.ok('save_options', chain=[self.ident('One'), self.ident('Two')])
        self.assertEqual(self.act('remove', subscription=subscription)['code'], 'server_in_chain')
        self.assertEqual(self.ok('remove', subscription=subscription, confirmed=True)['removed'], 1)

    def test_a_long_list_does_not_ask_the_system_for_each_node(self):
        self.ok('add', text='\n'.join(f'trojan://pw@n{number}.example:443#{number}' for number in range(300)))
        with mock.patch('proxy_workbench.base.local_network.route_addresses', return_value=('192.0.2.7',)) as asked:
            self.assertEqual(len(self.ok('state')['nodes']), 300)
        self.assertLess(asked.call_count, 10)

    def test_private_replies_do_not_stay_in_the_list_of_jobs(self):
        @service_jobs.job('probe.private', wait=True)
        async def probe(found, job):
            job.answer = dict(password=PASSWORD)
            return dict(count=1)
        self.addCleanup(service_jobs.ACTIONS.pop, 'probe.private')
        self.assertEqual(self.ok('probe.private'), dict(ok=True, count=1, password=PASSWORD))
        self.assertNotIn(PASSWORD, json.dumps(self.ok('state')))
        ident = self.ok('probe.private', **{'async': True})['job']
        until(lambda: self.ok('state')['jobs'][-1]['state'] == 'done')
        more = lambda: next(row for row in self.ok('state')['jobs'] if row['id'] == ident).get('more')      # noqa: E731
        self.assertTrue(more(), 'the page has to know that something waits for it')
        self.assertEqual(self.ok('answer', job=ident)['password'], PASSWORD)
        self.assertEqual(self.ok('answer', job=ident), dict(ok=True, count=1))
        self.assertIsNone(more())

    def test_a_subscription_without_encryption_is_tried_with_it(self):
        async def fetch(url):
            if url != 'https://sub.example.org/token':
                raise UnblockError('source_unreachable')
            return link('One').encode()
        with mock.patch.object(self.service, 'fetch', return_value=fetch):
            self.assertEqual(self.job('subscribe', url='http://sub.example.org/token')['result']['added'], 1)
            self.assertEqual(self.job('subscribe', url='http://old.example.org/token')['code'], 'https_required')
        self.assertEqual([row['host'] for row in self.ok('state')['subscriptions']], ['sub.example.org'])

    def test_a_list_on_a_blocked_host_comes_through_the_bypass(self):
        from proxy_workbench.unblock.nodes import public_nodes
        asked = []

        def fetcher(proxy=None, partial=False):
            async def fetch(url):
                asked.append(bool(proxy))
                if not proxy or 'gone' in url:
                    raise UnblockError('source_not_found' if 'missing' in url else 'source_unreachable')
                return b'the list'
            return fetch

        def get(url):
            asked.clear()
            return asyncio.run(self.service.fetch()(url))
        with mock.patch.object(public_nodes, 'fetcher', fetcher):
            self.assertEqual((get('https://lists.example.org/a'), asked), (b'the list', [False, True]))
            for url, code, count in (('https://lists.example.org/gone', 'source_unreachable', 2),
                                     ('https://lists.example.org/missing', 'source_not_found', 1),
                                     ('https://192.168.1.1/a', 'source_unreachable', 1)):
                with self.assertRaisesRegex(UnblockError, code):
                    get(url)
                self.assertEqual(len(asked), count, url)

    def test_a_page_that_is_no_subscription_leaves_no_dead_row(self):
        async def page(url):
            return b'<html>Sign in</html>'

        async def silent(url):
            raise UnblockError('source_timeout')
        with mock.patch.object(self.service, 'fetch', return_value=page):
            self.assertEqual(self.job('subscribe', url='https://shop.example.org/cabinet')['state'], 'failed')
        self.assertEqual(self.ok('state')['subscriptions'], [])
        with mock.patch.object(self.service, 'fetch', return_value=silent):      # It may answer in another network.
            self.assertEqual(self.job('subscribe', url='https://sub.example.org/token')['state'], 'failed')
        with mock.patch.object(self.service, 'fetch', return_value=page):        # And this one worked before.
            self.job('subscribe', url='https://sub.example.org/token')
        self.assertEqual([row['host'] for row in self.ok('state')['subscriptions']], ['sub.example.org'])

    def test_a_subscription_is_loaded_and_its_failure_keeps_the_nodes(self):
        bodies = [link('One').encode(), UnblockError('source_timeout')]

        async def fetch(url):
            self.assertEqual(url, 'https://sub.example.org/token')
            body = bodies.pop(0)
            if isinstance(body, Exception):
                raise body
            return body
        self.service.fetch = lambda: fetch
        row = self.job('subscribe', url='https://sub.example.org/token')
        self.assertEqual((row['state'], row['result']['added']), ('done', 1))
        row = self.job('refresh', id=row['result']['id'])
        self.assertEqual((row['state'], row['code'], row['reason']), ('failed', 'subscription_failed', 'source_timeout'))
        self.assertEqual(len(self.ok('state')['nodes']), 1)
        self.assertEqual(self.job('subscribe', url='http://sub.example.org/')['code'], 'https_required')

    def test_a_public_server_that_was_removed_stays_away(self):
        from proxy_workbench.unblock.nodes import public_nodes
        from proxy_workbench.unblock.nodes.links import parse_link
        nodes = tuple(type(node)(node.name, node.options, 'public')
                      for node in (parse_link(link('One')), parse_link(link('Two', 444))))
        found = [public_nodes.Collected(nodes, (public_nodes.Report('a', 'ok', None, 2, {}),)),
                 public_nodes.Collected(nodes[:1], (public_nodes.Report('a', 'failed', 'source_timeout', 0, {}),))]
        collect = mock.AsyncMock(side_effect=lambda *_, **__: found[0])
        with mock.patch.object(public_nodes, 'collect', collect):
            self.assertEqual(self.job('public.collect', consent=True)['result']['nodes'], 2)
            self.ok('remove', ids=[self.ident('Two')])
            shown = self.job('public.collect', consent=True)['result']
            self.assertEqual((shown['nodes'], shown['removed']), (1, 1))
            self.assertEqual([row['name'] for row in self.ok('state')['nodes']], ['One'])
            shown = self.job('public.collect', consent=True, restore=True)['result']
            self.assertEqual((shown['nodes'], shown['removed']), (2, 0))
            del found[0]                    # One list is down today: what it gave yesterday stays.
            self.assertEqual(self.job('public.collect', consent=True)['result']['nodes'], 2)
            # The lists are asked without the removed ones, so that others can take their places.
            self.ok('remove', ids=[self.ident('Two')])
            found[0] = public_nodes.Collected((), (public_nodes.Report('a', 'ok', None, 2, {}),), removed=1)
            shown = self.job('public.collect', consent=True)['result']
            self.assertEqual((shown['nodes'], shown['removed']), (0, 1))
            self.assertEqual(collect.call_args.kwargs['exclude'], {nodes[1].key})
            self.job('public.collect', consent=True, restore=True)
            self.assertFalse(collect.call_args.kwargs['exclude'])

    def test_the_core_is_installed_only_after_a_yes(self):
        del self.service.core
        self.ok('add', text=link('One'))
        self.assertEqual(self.act('start')['code'], 'core_missing')
        with mock.patch('proxy_workbench.vpn.distribution.install') as install:
            self.assertEqual(self.job('core.install')['code'], 'confirm_required')
            install.assert_not_called()
            install.return_value = dict(ok=True, version='v1')
            self.assertEqual(self.job('core.install', confirm=True)['result'], dict(version='v1'))
            guard = install.call_args.kwargs['guard']
            guard(None)
            begun, ended = threading.Event(), threading.Event()

            def slow(data, guard, download, progress, detours):
                try:
                    for done in range(1, 500):
                        progress(done, 500)
                        begun.set()
                        time.sleep(.02)
                finally:
                    ended.set()
            install.side_effect = slow
            ident = self.ok('core.install', confirm=True)['job']
            self.assertTrue(begun.wait(10))         # Later the real installer would be back in its place.
            row = self.ok('state')['jobs'][-1]
            self.assertEqual((row['total'], row['done'] > 0), (500, True))
            self.ok('cancel', job=ident)
            self.assertEqual(self.ok('state')['jobs'][-1]['state'], 'cancelled')
            self.assertTrue(ended.wait(2))          # The download itself has stopped, not only the job.

    def test_consents(self):
        self.assertEqual(self.job('public.collect')['code'], 'consent_required')
        self.assertEqual(self.job('warp.register', accept_terms=False)['code'], 'terms_required')
        self.assertEqual(self.job('server.install')['code'], 'confirm_required')
        self.assertEqual(self.act('sharing.start', confirm='x')['code'], 'confirm_expired')


class ConnectionTests(Case):
    def test_missing_servers_do_not_turn_double_protection_into_a_single_connection(self):
        self.ok('add', text='\n'.join([link('One'), link('Two', 444)]))
        pair = [self.ident('One'), self.ident('Two')]
        self.ok('save_options', chain=pair, auto=True)
        for ident in reversed(pair):
            self.service.store.remove(ident)  # A list changed outside the page.
            self.assertEqual(self.ok('state')['options']['chain'], pair)
            self.assertEqual(self.act('start')['code'], 'chain_unknown_node')
            self.assertEqual(self.act('start', mode='blocked', use_desync=True, domains=['news.example'])['code'],
                             'chain_unknown_node')
            self.assertEqual(self.sessions, [])
            self.assertFalse(self.view()['running'])
            self.assertEqual(self.ok('state')['options']['chain'], pair)

    def test_one_key_is_enough(self):
        self.assertEqual(self.act('start')['code'], 'no_nodes')
        found = self.connect()
        self.assertEqual((found['current']['name'], found['current']['latency_ms'], found['port']), ('One', 20, 41234))
        self.assertEqual((found['up'], found['down'], found['since'], found['system_proxy']), (3, 4, 1, False))
        self.assertEqual(self.adapter.writes, [])
        self.assertIn('connected', self.codes())
        self.assertTrue(self.ok('state')['nodes'][0]['last']['ok'])
        self.ok('stop')
        self.assertFalse(self.phase('stopped')['running'])
        self.assertTrue(self.ok('state')['nodes'][0]['last']['ok'], 'the result was not kept')

    def test_a_search_steps_back_for_a_working_connection(self):
        self.assertFalse(pace.CURRENT.quiet_here)
        self.connect()
        until(lambda: pace.CURRENT.quiet_here)
        self.service.auto.running = True                    # The present way has died, and another one is looked for.
        until(lambda: not pace.CURRENT.quiet_here)
        self.service.auto.running = False
        until(lambda: pace.CURRENT.quiet_here)
        self.ok('stop')
        until(lambda: not pace.CURRENT.quiet_here)
        self.connect()
        until(lambda: pace.CURRENT.quiet_here)
        self.service.close()                                # Nobody would take it back later.
        self.assertFalse(pace.CURRENT.quiet_here)

    def test_a_start_without_a_working_node_ends_with_its_reason(self):
        Session.alive, Session.answer = set(), 'timeout'
        self.ok('add', text=link('One'))
        self.ok('start', system_proxy=True)
        until(lambda: self.codes()[-1:] == ['no_working_node'])
        self.assertEqual({key: self.view()[key] for key in ('running', 'code', 'reason')},
                         dict(running=False, code='no_working_node', reason='timeout'))
        self.assertEqual(self.adapter.writes, [])
        self.assertEqual(self.ok('state')['nodes'][0]['last']['code'], 'timeout')
        Session.answer = 'auth'                 # The server is there and refuses the key: the network is not to blame.
        self.ok('start', system_proxy=True)
        until(lambda: self.view()['code'] == 'auth')
        Session.alive = {'One'}
        self.ok('start', system_proxy=False)
        self.assertIsNone(self.phase('connected')['code'])

    def test_a_blocked_start_neither_holds_the_request_nor_survives_stop(self):
        Session.gate = threading.Event()
        self.ok('add', text=link('One'))
        begin = time.monotonic()
        self.ok('start', system_proxy=False)
        self.phase('checking')
        self.ok('stop')
        self.assertLess(time.monotonic() - begin, 2)
        self.phase('stopped')
        self.assertNotIn('connected', self.codes())
        self.assertIsNone(self.service.connection.session)

    def test_changes_reach_the_running_session(self):
        self.connect('One')
        self.ok('add', text=link('Two', 444))
        session, = self.sessions
        until(lambda: len(session.nodes) == 2)
        self.ok('start', system_proxy=False, mode='blocked', domains=['example.org'], kill_switch=True)
        until(lambda: session.options.mode == 'blocked')
        self.assertEqual((session.options.domains, session.closes), (('example.org',), True))
        self.assertEqual(self.act('start', mode='blocked', domains=[])['code'], 'domains_required')
        self.ok('remove', ids=[row['id'] for row in self.ok('state')['nodes']])
        self.phase('stopped')
        self.assertEqual(self.codes()[-1], 'no_nodes')

    def test_the_chosen_node(self):
        self.ok('add', text=link('One') + '\n' + link('Two', 444))
        two = self.ident('Two')
        self.assertEqual(self.act('select', id='f' * 16)['code'], 'unknown_node')
        self.ok('select', id=two)
        self.ok('start', system_proxy=False, strategy='manual')
        self.assertEqual(self.phase('connected') and until(lambda: self.view()['current'])['name'], 'Two')
        self.ok('select', id=self.ident('One'))
        until(lambda: self.view()['current']['name'] == 'One')
        self.ok('start', system_proxy=False, strategy='auto')
        until(lambda: self.sessions[0].chosen is None)
        self.ok('stop')
        self.phase('stopped')
        self.ok('select', id=two)
        Session.alive, Session.answer = {'One'}, 'timeout'
        self.ok('start', system_proxy=False, strategy='manual')
        until(lambda: 'node_unavailable' in self.codes())
        self.assertEqual([node.name for node in self.sessions[-1].nodes], [])       # Nobody else was there to take over.
        self.assertFalse(self.phase('stopped')['running'])

    def test_a_key_the_core_refused_cannot_be_chosen(self):
        self.ok('add', text=link('One') + '\n' + link('Three', 444))
        one = self.ident('One')
        self.ok('select', id=one)
        self.ok('start', system_proxy=False, strategy='manual')
        self.phase('connected')
        self.service.remember([dict(id=self.ident('Three'), delay=None, code='invalid')])
        self.assertEqual(self.act('select', id=self.ident('Three'))['code'], 'invalid_node')
        # The earlier choice stays. A saved choice of a refused key would make every later change of the settings fail.
        self.assertEqual((self.view()['selected'], self.view()['current']['name']), (one, 'One'))

    def test_a_dead_choice_does_not_break_the_automatic_start(self):
        self.ok('add', text=link('One') + '\n' + link('Three', 444))
        self.ok('select', id=self.ident('Three'))
        self.ok('start', system_proxy=False)
        self.assertEqual(self.phase('connected')['current']['name'], 'One')
        until(lambda: self.view()['selected'] is None)

    def test_public_nodes_need_a_consent(self):
        from proxy_workbench.unblock.nodes.links import parse_link
        self.service.store.save_public([parse_link(link('One')).__class__(
            'One', parse_link(link('One')).options, 'public')])
        self.assertEqual(self.act('start')['code'], 'public_nodes_need_consent')
        self.ok('add', text=link('Two', 444))
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertEqual([node.name for node in self.sessions[0].nodes], ['Two'])
        self.ok('start', system_proxy=False, allow_public=True)
        until(lambda: self.sessions[0].log.count('reload') == 1)
        self.assertEqual([node.name for node in self.sessions[0].nodes], ['Two'])      # An own key that works is not left.
        self.ok('enable', ids=[self.ident('Two')], enabled=False)
        until(lambda: [node.name for node in self.sessions[0].nodes] == ['One'])
        self.ok('start', system_proxy=False, allow_public=False)
        self.phase('stopped')
        until(lambda: self.codes()[-1] == 'public_nodes_need_consent')
        self.assertFalse(self.ok('state')['options']['allow_public'])

    def test_no_request_waits_long(self):
        self.service.connection.stop = lambda: asyncio.sleep(1.2)
        begin = time.monotonic()
        self.assertEqual(self.ok('stop'), dict(ok=True, stopping=True))
        self.assertLess(time.monotonic() - begin, 1.5)


class DeviceTests(Case):
    """The VPN card for the whole computer, as far as the service sees it."""

    def tool(self, name, **more):
        from proxy_workbench.unblock.nodes.model import Node
        from proxy_workbench.unblock.service.tools import Tool
        node = Node.build(dict(type='socks5', server='127.0.0.1', port=9000 + len(self.service.tools)), name)

        async def close():
            pass
        self.service.loop.run(self.service.hold(name.lower(), Tool(dict, close, node=node, **more)))
        return node

    def test_a_lost_administrator_ends_the_connection_and_nothing_asks_again(self):
        self.connect(device=True)
        with mock.patch.object(type(self.service.auto), 'leave', autospec=True, side_effect=type(self.service.auto).leave) as leave:
            self.sessions[0].phase, self.sessions[0].code = 'off', 'device_lost'
            until(lambda: self.service.connection.session is None)
            leave.assert_called()                       # A search for another way would open the window by itself.
        view = self.phase('stopped')
        self.assertEqual((view['code'], view['running'], len(self.sessions)), ('device_lost', False, 1))
        self.ok('start', device=True)                   # The person connects again: a new session.
        self.assertIsNone(self.phase('connected')['code'])
        self.assertEqual((len(self.sessions), self.sessions[1].log), (2, ['start']))

    def test_a_click_before_the_service_has_noticed_the_loss(self):
        self.connect(device=True)
        self.service.connection._ended = mock.AsyncMock()       # `tick` is late.
        self.sessions[0].phase = 'off'
        self.ok('start', device=True)
        until(lambda: len(self.sessions) == 2 and self.sessions[1].phase == 'on')
        self.assertNotIn('reload', self.sessions[0].log)

    def test_nothing_waits_for_the_window_of_the_system(self):
        Session.gate = threading.Event()
        self.ok('add', text=link('One'))
        begin = time.monotonic()
        self.ok('start', device=True)
        until(lambda: self.sessions and self.sessions[0].phase == 'starting')
        for action, fields in (('state', {}), ('add', dict(text=link('Two', 444))), ('save_options', dict(kill_switch=True)),
                               ('select', dict(id=self.ident('One')))):
            self.ok(action, **fields)
        # Another wish takes the old question back instead of waiting for its answer.
        self.ok('start', device=False)
        until(lambda: len(self.sessions) == 2)
        self.assertEqual(self.phase('connected')['device'], False)
        self.assertIn('decline', self.sessions[0].log)
        self.assertLess(time.monotonic() - begin, 5)

    def test_helpers_of_this_computer(self):
        from proxy_workbench.unblock.connection import elevated
        known, plain = self.tool('Known', apart=lambda: dict(local_apps=['/opt/known'])), self.tool('Plain')
        relay = self.tool('Relay', apart=lambda: dict(bypass_addresses=['192.0.2.7']))
        Session.alive = {'One', 'Known', 'Plain', 'Relay'}
        with mock.patch.object(elevated, 'sees_programs', lambda: True):
            self.connect(device=True)
            session = self.sessions[0]
            self.assertEqual({node.name for node in session.nodes}, {'One', 'Known', 'Relay'})
            self.assertEqual((session.options.local_apps, session.options.bypass_addresses), (('/opt/known',), ('192.0.2.7',)))
            time.sleep(.1)
            self.assertEqual(self.codes().count('local_helper_needs_bypass'), 1)        # Told once, and no reload for it.
            self.assertEqual(session.log, ['start'])
        # A system that does not tell programs apart.
        with mock.patch.object(elevated, 'sees_programs', lambda: False):
            self.ok('start', device=True)
            until(lambda: {node.name for node in session.nodes} == {'One', 'Relay'})
            self.assertEqual(session.options.local_apps, ())
            self.assertEqual(self.act('start', device=True, chain=[known.key[:16], self.ident('One')])['code'],
                             'local_helper_needs_bypass')
            self.ok('stop')
            self.phase('stopped')
            for name in ('known', 'relay'):
                self.service.loop.run(self.service.drop(name))
            self.ok('remove', ids=[self.ident('One')])
            self.assertEqual(self.act('start', device=True)['code'], 'local_helper_needs_bypass')
        self.ok('start', device=False)                  # For the programs that use the port it is a server like any other.
        self.assertEqual(self.phase('connected')['current']['name'], 'Plain')
        self.assertEqual({plain.key, relay.key, known.key} & {node.key for node in self.sessions[-1].nodes}, {plain.key})

    def test_what_tells_a_helper_from_other_programs(self):
        from proxy_workbench.unblock.ways import tor
        from proxy_workbench.unblock.service.tools import programs
        folder = Path(os.path.realpath(self.data))
        for name, body in (('tor', b'\x7fELF'), ('wrapper', b'#!/bin/sh'), ('a,b', b'\x7fELF'), ('pt0', b'\x7fELF')):
            (folder / name).write_bytes(body)
        self.assertEqual(programs(folder / 'tor'), dict(local_apps=[str(folder / 'tor')]))
        self.assertEqual((programs(folder / 'tor', folder / 'wrapper'), programs(folder / 'a,b')), ({}, {}))
        client = tor.Tor.__new__(tor.Tor)
        client.installation, client._run = SimpleNamespace(path='/x/tor'), folder
        self.assertEqual(client.programs, ('/x/tor', str(folder / 'pt0')))


class SystemProxyTests(Case):
    def test_a_fresh_folder_connects_the_whole_computer(self):
        self.adapter.fields = before = {'HTTPEnable': 0}
        self.assertIs(self.ok('state')['options']['system_proxy'], True)
        self.assertEqual(self.adapter.writes, [], 'nothing changes before a start')
        self.ok('add', text=link('One'))
        self.ok('start')
        until(lambda: self.view()['system_proxy'])
        self.assertEqual(self.adapter.fields, system_proxy.MacOS.target(41234))
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.adapter.fields, before)

    def test_a_saved_choice_wins_and_other_choices_do_not_make_one(self):
        self.ok('add', text=link('One'))
        self.ok('save_options', mode='except')
        self.assertEqual(self.service.private.get('options'), dict(mode='except'))
        self.ok('start', remember=False)                # A command without a flag leaves the computer alone.
        self.phase('connected')
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.adapter.writes, [])
        self.assertIs(self.ok('state')['options']['system_proxy'], True)
        self.ok('save_options', system_proxy=False)
        self.ok('start')
        self.assertFalse(self.phase('connected')['system_proxy'])
        self.assertEqual(self.adapter.writes, [])
        self.ok('start', remember=False, system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.assertIs(self.service.options()['system_proxy'], False)

    def test_which_connection_has_a_way_back_after_a_power_cut(self):
        """The saved wishes are read at the next sign-in. Only one that is saved nowhere has to count before."""
        kept, adapter = [], self.adapter
        adapter.data, adapter.closes = None, False
        adapter.record_kept = lambda: None if adapter.closes else kept.append(adapter.data)
        adapter.record_gone = kept.clear
        self.enterContext(mock.patch.object(Session, 'data', 'the folder', create=True))
        self.connect('One', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.assertEqual(kept, ['the folder'])
        for wish in (dict(hide_address=True), dict(kill_switch=True)):
            with self.subTest(wish=wish):           # A press for this time only, while the settings are in use.
                self.ok('start', remember=False, system_proxy=True, **wish)
                until(lambda: not kept)
                self.assertTrue(self.view()['system_proxy'])
                self.ok('start', system_proxy=True)
                until(lambda: kept == ['the folder'])
        # The search for a server that keeps the wish can take minutes. It counts from the press on.
        connection, asked, go = self.service.connection, threading.Event(), threading.Event()
        self.addCleanup(go.set)

        async def slow(nodes, options, proven=connection._proven, **more):
            asked.set()
            await service_jobs.blocking(go.wait, 10)
            return await proven(nodes, options, **more)
        with mock.patch.object(connection, '_proven', slow):
            self.ok('start', remember=False, system_proxy=True, hide_address=True)
            self.assertTrue(asked.wait(10))
            self.assertEqual(kept, [])
            self.assertTrue(self.view()['system_proxy'])
            go.set()
            self.phase('connected')
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(kept, [])
        self.ok('save_options', hide_address=True)
        self.ok('start', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.assertTrue(self.sessions[-1].closes)
        self.assertEqual(kept, ['the folder'])

    def test_a_desktop_that_takes_only_a_personal_gateway_follows_this_connection(self):
        """On GNOME nobody who had agreed to free servers ever got the system proxy, not even for an own one."""
        from proxy_workbench.network import system_proxy_runtime
        self.adapter.personal_only = True
        native = lambda: (system_proxy.MacOS, self.adapter)
        with mock.patch.object(system_proxy_runtime, 'native', native), \
                mock.patch.object(system_proxy_runtime, 'default_dir', lambda: self.data / 'system-proxy'):
            self.assertTrue(system_proxy_runtime.Manager(None, self.data / 'gateway', *native()).personal_only)
            self.service.manager = None
            self.ok('add', text=link('One'))
            self.ok('start', system_proxy=True, allow_public=True)
            until(lambda: self.view()['system_proxy'])
            self.assertEqual(self.adapter.fields, system_proxy.MacOS.target(41234))
            self.ok('stop')
            self.phase('stopped')
        self.assertEqual(self.adapter.fields, {})

    def test_a_refusal_names_its_reason_and_is_not_asked_again(self):
        calls = []

        def declined(*_):
            calls.append(1)
            self.adapter.denied = True
            raise OSError
        self.adapter.compare_exchange = declined
        self.connect('One', system_proxy=True)
        event = until(lambda: next((row for row in self.ok('state')['events']
                                    if row['code'] == 'system_proxy_failed'), None))
        self.assertEqual(event['reason'], 'authorization_denied')
        view = self.view()
        self.assertEqual((view['phase'], view['system_proxy'], view['code'], view['port']),
                         ('connected', False, None, 41234))
        self.service.connection._retry = 0
        self.ok('add', text=link('Two', 444))
        until(lambda: len(self.sessions[0].nodes) == 2)
        time.sleep(.2)
        self.assertEqual(len(calls), 1, 'a new key must not open the password window again')
        self.ok('start', system_proxy=True)
        until(lambda: len(calls) == 2)

    def test_a_switch_that_still_waits_for_the_system_is_not_a_refusal(self):
        """The page explained a failure while the system was only asking for a password."""
        asked, answer, write = threading.Event(), threading.Event(), self.adapter.compare_exchange

        def slow(*fields):
            asked.set()
            self.assertTrue(answer.wait(20))
            return write(*fields)
        self.addCleanup(answer.set)
        self.adapter.compare_exchange = slow
        self.connect('One', system_proxy=True)
        self.assertTrue(asked.wait(20))
        view = self.view()
        self.assertEqual((view['phase'], view['system_proxy']), ('connected', None))
        answer.set()
        until(lambda: self.view()['system_proxy'])
        self.ok('start', system_proxy=False)
        until(lambda: self.view()['system_proxy'] is False)

    def test_an_unanswered_password_window_at_the_end_is_not_forgotten(self):
        asked, answer, write = threading.Event(), threading.Event(), self.adapter.compare_exchange

        def slow(*fields):
            asked.set()
            self.assertTrue(answer.wait(20))
            return allowed and write(*fields)
        self.enterContext(mock.patch.object(runtime.SystemProxy, 'disable', functools.partialmethod(
            runtime.SystemProxy.disable, .1)))
        self.addCleanup(answer.set)
        for allowed in (True, False):
            with self.subTest(allowed=allowed):
                self.connect('One', system_proxy=True)
                until(lambda: self.view()['system_proxy'])
                asked.clear(), answer.clear()
                self.adapter.compare_exchange = slow
                self.ok('stop')
                self.phase('stopped')
                until(lambda: self.service.connection.session is None)
                self.assertTrue(asked.is_set())
                self.assertEqual(self.adapter.fields, system_proxy.MacOS.target(41234))
                self.assertTrue(self.ok('state')['recovery'])
                self.assertEqual(self.ok('state')['events'][-1]['reason'], 'recovery_pending')
                self.service.manager = self.manager()       # Each look at the settings has a manager of its own.
                self.assertEqual(self.job('recover')['state'], 'failed')
                self.assertNotIn('system_proxy_restored', self.codes())
                answer.set()
                if allowed:
                    until(lambda: not self.ok('state')['recovery'])
                    self.assertEqual(self.adapter.fields, {})
                    self.adapter.compare_exchange = write
        until(lambda: self.service.manager.status()['state'] == 'recovery')
        self.assertTrue(self.ok('state')['recovery'])       # The window was closed. The button does the rest.
        self.adapter.compare_exchange = write
        self.assertEqual(self.job('recover')['result']['state'], 'restored')
        self.assertEqual((self.adapter.fields, self.ok('state')['recovery']), ({}, False))

    def test_a_password_window_that_outlives_the_connection(self):
        """One of the start that is closed after the end, and one of the end that a new connection finds open."""
        asked, answer, write = threading.Event(), threading.Event(), self.adapter.compare_exchange

        def refused(*_):
            asked.set()
            self.assertTrue(answer.wait(20))
            raise OSError
        self.enterContext(mock.patch.object(runtime.SystemProxy, 'disable', functools.partialmethod(
            runtime.SystemProxy.disable, .1)))
        self.addCleanup(answer.set)
        self.adapter.compare_exchange = refused
        self.connect('One', system_proxy=True)
        self.assertTrue(asked.wait(20))
        self.ok('stop')
        self.phase('stopped')
        self.assertTrue(self.ok('state')['recovery'])
        answer.set()
        until(lambda: not self.ok('state')['recovery'])     # Nothing was changed, so nothing is left to restore.
        self.assertEqual(self.adapter.fields, {})

        answer.clear()
        self.adapter.compare_exchange = write
        self.service.manager = self.manager()
        self.ok('start', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.adapter.compare_exchange = refused
        self.ok('stop')
        self.phase('stopped')
        self.service.manager = self.manager()
        self.ok('start', system_proxy=True)
        until(lambda: self.ok('state')['events'][-1].get('reason') == 'session_busy')
        answer.set()
        self.ok('stop')
        self.phase('stopped')
        until(lambda: self.service.connection.session is None)
        self.assertEqual(self.adapter.fields, system_proxy.MacOS.target(41234))
        self.assertTrue(self.ok('state')['recovery'])

    def test_a_desktop_without_a_proxy_switch(self):
        self.service.manager = runtime._Manager(None, self.data / 'system-proxy', None, None)
        self.connect('One', system_proxy=True)
        event = until(lambda: next((row for row in self.ok('state')['events']
                                    if row['code'] == 'system_proxy_failed'), None))
        self.assertEqual(event['reason'], 'system_proxy_unsupported')
        self.assertEqual((self.view()['phase'], self.view()['system_proxy']), ('connected', False))

    def test_it_is_turned_on_only_when_asked_and_comes_back(self):
        self.adapter.fields = before = {'HTTPEnable': 0}
        self.connect('One', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.assertEqual(self.adapter.fields, system_proxy.MacOS.target(41234))
        self.assertEqual(self.service.marks.get('system_proxy'), 41234)
        self.ok('start', system_proxy=False)
        until(lambda: not self.view()['system_proxy'])
        self.assertEqual(self.adapter.fields, before)
        self.assertEqual(self.view()['phase'], 'connected')
        self.ok('start', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.service.close()
        self.assertEqual(self.adapter.fields, before)
        self.assertIsNone(self.service.marks.get('system_proxy'))

    def test_it_returns_after_an_outage_but_never_fights_the_owner(self):
        self.connect('One', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        session = self.sessions[0]
        session.phase = 'no_node'
        until(lambda: not self.adapter.fields)
        until(lambda: not self.view()['system_proxy'])      # The settings are back before the switch has ended.
        session.phase = 'on'
        self.service.connection._retry = 0
        until(lambda: self.view()['system_proxy'])
        until(lambda: not self.service.connection._turn.locked())       # It is active before the switch returns.
        self.adapter.fields = {'HTTPEnable': 1, 'HTTPProxy': 'proxy.example.org', 'HTTPPort': 8080}
        self.service.connection._retry = 0
        until(lambda: 'system_proxy_changed' in self.codes())
        self.assertFalse(self.view()['system_proxy'])
        self.assertNotIn('system_proxy_failed', self.codes())
        self.ok('add', text=link('Two', 444))           # A new list must not take the settings back either.
        until(lambda: len(self.sessions[0].nodes) == 2)
        self.service.connection._retry = 0
        time.sleep(.2)
        self.assertEqual(self.adapter.fields['HTTPProxy'], 'proxy.example.org')
        self.assertEqual(self.view()['phase'], 'connected')

    def test_a_failure_keeps_the_connection(self):
        self.adapter.compare_exchange = lambda *_: (_ for _ in ()).throw(OSError)
        self.connect('One', system_proxy=True)
        until(lambda: 'system_proxy_failed' in self.codes())
        self.assertEqual((self.view()['phase'], self.view()['system_proxy']), ('connected', False))

    def test_the_next_start_gives_back_what_a_crash_left(self):
        before = {'HTTPEnable': 0}
        self.adapter.fields = dict(before)
        switch = self.manager().switch
        record = switch._record(self.adapter.read(), 41234)
        with switch._guard():
            switch._save(record)
        self.adapter.fields = system_proxy.MacOS.target(41234)
        self.service.marks.set(system_proxy=41234)
        self.assertTrue(self.service.left_behind())
        first = self.ok('state')            # Its own work of a few seconds is no failure that a person has to repair.
        self.assertEqual((first['restoring'], first['recovery']), (True, False))
        until(lambda: self.adapter.fields == before)
        until(lambda: 'system_proxy_restored' in self.codes())
        until(lambda: not self.ok('state')['restoring'])
        self.assertFalse(self.ok('state')['recovery'])
        self.assertFalse(self.service.left_behind())

    def test_the_journal_of_another_feature_is_left_alone(self):
        self.adapter.fields = {'HTTPEnable': 0}
        switch = self.manager().switch
        record = switch._record(self.adapter.read(), 5555)
        with switch._guard():
            switch._save(record)
        self.adapter.fields = system_proxy.MacOS.target(5555)
        self.service.marks.set(system_proxy=41234)
        self.ok('state')
        until(lambda: not self.service.left_behind())
        self.assertEqual(self.adapter.fields, system_proxy.MacOS.target(5555))
        self.assertTrue(switch.journal.exists())


class OwnerTests(Case):
    def setUp(self):
        super().setUp()
        self.service.close()
        self.service = self.make(control=True)
        self.addCleanup(self.service.close)

    def test_a_second_process_reaches_the_first_one(self):
        self.connect('One')
        other = self.make()
        self.addCleanup(other.close)
        self.assertEqual(other.act({'action': 'state'})['session']['phase'], 'connected')
        self.assertEqual(other.act({'action': 'select', 'id': 'f' * 16})['code'], 'unknown_node')
        self.assertTrue(other.act({'action': 'stop'})['ok'])
        self.phase('stopped')
        if os.name == 'posix':
            self.assertEqual((self.data / 'unblock' / 'owner.json').stat().st_mode & 0o777, 0o600)
        self.service.close()
        self.assertFalse((self.data / 'unblock' / 'owner.json').exists())
        self.assertEqual(other.act({'action': 'state'})['session']['phase'], 'stopped')

    @unittest.skipUnless(os.name == 'posix' and Path('/tmp').is_dir(), 'an AppImage runs on Linux')
    def test_the_folder_of_a_portable_copy_holds_no_socket(self):
        from proxy_workbench.desktop import host as desktop, control as desktop_control
        from proxy_workbench.desktop.updates import portable_profile
        self.service.close()
        profile = desktop.Layout(self.data, self.data / 'cache', self.data / 'logs', 'portable', self.data, 'AppImage')
        linux = functools.partial(desktop_control.ControlServer, platform='linux')
        with mock.patch.object(desktop, '_portable_session', profile), mock.patch.object(desktop_control, 'ControlServer', linux):
            self.service = self.make(control=True)
            self.addCleanup(self.service.close)
            self.connect('One')
        portable_profile._inspect(self.data)            # What a second start looks at before anything else.
        other = self.make()
        self.addCleanup(other.close)
        self.assertEqual(other.act({'action': 'state'})['session']['phase'], 'connected')

    def test_a_key_saved_by_another_process_reaches_the_session(self):
        self.connect('One')
        other = self.make()
        self.addCleanup(other.close)
        self.assertTrue(other.act({'action': 'add', 'text': link('Two', 444)})['ok'])
        until(lambda: len(self.sessions[0].nodes) == 2)
        time.sleep(.2)
        self.assertEqual(self.sessions[0].log, ['start', 'reload'])

    def test_an_owner_without_a_channel_is_busy_and_the_list_stays_readable(self):
        self.ok('add', text=link('One'))
        (self.data / 'unblock' / 'owner.json').unlink(missing_ok=True)
        self.ok('state')
        (self.data / 'unblock' / 'owner.json').unlink()
        other = self.make()
        self.addCleanup(other.close)
        self.assertEqual(other.act({'action': 'stop'}), dict(ok=False, code='busy'))
        self.assertEqual(len(other.act({'action': 'state'})['nodes']), 1)
        self.assertTrue(other.act({'action': 'add', 'text': link('Two', 444)})['ok'])

    def test_close_ends_every_tool_and_is_final(self):
        port = self.ok('desync.start')['port']
        telegram = self.ok('telegram.start')
        self.assertIn('secret=dd', telegram['link'])
        self.assertNotIn(telegram['link'].rpartition('=')[2], json.dumps(self.ok('state')))
        self.assertEqual(self.ok('state')['tools']['telegram'], dict(running=True, port=telegram['port']))
        self.connect('One')
        self.assertTrue(self.service.tools['telegram'].proxy.upstream)
        begin = time.monotonic()
        self.service.close()
        self.service.close()
        self.assertLess(time.monotonic() - begin, 5)
        for number in (port, telegram['port']):
            with socket.socket() as probe:
                self.assertNotEqual(probe.connect_ex(('127.0.0.1', number)), 0)
        self.assertEqual(self.sessions[0].phase, 'off')
        self.assertEqual(self.act('state')['code'], 'disabled')


class ReturnTests(Case):
    """The application was closed, or the computer restarted, while connected."""

    def setUp(self):
        super().setUp()
        self.service.application = SimpleNamespace()

    def again(self, returns=(0, 0, 0)):
        """Another start of the desktop application over the same folder."""
        self.service.close()
        self.sessions.clear()
        self.service = self.make()
        self.service.returns, self.service.application = returns, SimpleNamespace()
        self.service.network = lambda: 'home'
        self.addCleanup(self.service.close)
        waiting = self.service.waiting()
        if waiting:
            self.service.open()                 # What `Panel` does at the start of the application.
        return waiting

    def connected(self):
        return self.ok('state')['session']['phase'] == 'connected'

    def connect(self, **fields):
        self.ok('add', text=link('One'))
        self.ok('start', system_proxy=True, **fields)
        until(self.connected)

    def test_it_connects_again_with_the_settings_of_the_computer(self):
        self.connect()
        until(lambda: self.adapter.fields)
        self.assertTrue(self.again())
        until(self.connected)
        self.assertTrue(until(lambda: self.adapter.fields))

    def test_not_after_a_stop_and_not_what_was_for_one_time(self):
        self.connect()
        self.ok('stop')
        until(lambda: self.ok('state')['session']['phase'] == 'stopped' and not self.service.private.get('resume'))
        self.assertFalse(self.again())
        self.ok('start', remember=False)
        until(self.connected)
        self.assertFalse(self.again())

    def test_after_a_card_that_asks_for_a_password_the_browser_is_protected_and_that_is_said(self):
        self.connect(device=True)
        until(lambda: self.view()['device'])
        for _ in range(2):                      # Also after the next restart: the note is kept.
            self.assertTrue(self.again())
            until(self.connected)
            until(lambda: self.ok('state')['truth']['partly'])
            self.assertEqual((self.view()['device'], self.view()['system_proxy']), (False, True))
            self.assertTrue(self.ok('state')['options']['device'], 'the choice of the person stays')
            until(lambda: 'noticePartly' in self.truths.asked)
            until(lambda: 'only_browser' in self.codes())
        self.ok('start', device=True)           # The switch on the main page asks for the password.
        until(lambda: self.view()['device'])
        until(lambda: not self.ok('state')['truth']['partly'])

    def test_a_terminal_does_not(self):
        self.connect()
        self.service.close()
        self.service = self.make()                          # Not opened: once it connects again there is something to give back.
        self.addCleanup(self.service.close)
        self.assertFalse(self.service.waiting())
        self.service.application = SimpleNamespace()
        self.assertTrue(self.service.waiting())

    def test_not_when_it_was_no_longer_connected(self):
        self.connect()
        self.ok('remove', ids=[self.ident('One')])      # Nothing is left to connect to, so the connection ends.
        until(lambda: self.view()['phase'] == 'stopped' and self.view()['code'] == 'no_nodes')
        self.assertFalse(self.again())

    def test_resume_is_cleared_before_stopped_state_is_visible(self):
        self.connect()
        original = self.service.connected

        async def slow_connected(port):
            if port is None:
                await asyncio.sleep(0.2)
            return await original(port)

        with mock.patch.object(self.service, 'connected', slow_connected):
            self.ok('remove', ids=[self.ident('One')])
            until(lambda: self.view()['phase'] == 'stopped' and self.view()['code'] == 'no_nodes')
            self.assertIsNone(self.service.private.get('resume'))
            self.assertFalse(self.service.waiting())

    def test_a_terminal_leaves_nothing_for_the_application(self):
        self.service.application = None
        self.connect()
        self.assertFalse(self.again())

    def test_a_search_for_one_time_is_not_repeated(self):
        self.ok('save_options', auto=True)
        with mock.patch.object(self.service.auto, 'work', new_callable=mock.AsyncMock) as work:
            self.ok('start', remember=False)
            until(lambda: work.called)
        self.service._keep_way(dict(work.call_args.args[1], ladder=True))
        self.assertFalse(self.again())

    def test_a_cancelled_search_is_not_repeated_but_an_interrupted_one_is(self):
        async def work(auto, job, settings):
            await asyncio.sleep(60)

        def search():
            self.service.private.set(resume=dict(action='auto.start'))
            self.assertTrue(self.again())
            return until(lambda: next((row['id'] for row in self.ok('state')['jobs']), None))
        # The new start searches at once, so the class gets the stand-in, before there is an object to give it to.
        self.enterContext(mock.patch.object(service_auto.Auto, 'work', work))
        self.ok('cancel', job=search())
        until(lambda: self.service.returning is None)
        self.assertFalse(self.again())
        search()
        self.assertTrue(self.again())

    def test_one_time_stays_one_time_with_a_new_key(self):
        self.ok('start', remember=False, without_server=True, domains=['example.org'], system_proxy=False)
        until(self.connected)
        self.ok('add', text=link('One'))
        until(lambda: self.view()['way'] == 'key')
        until(self.service.connection.steady)
        self.assertFalse(self.again())

    def test_a_connection_made_while_the_network_was_missing_stays(self):
        self.connect()
        self.service.close()
        self.service, place = self.make(), ['']
        self.service.returns, self.service.application = (0,), SimpleNamespace()
        self.service.network = lambda: place[0]
        self.addCleanup(self.service.close)
        self.service.open()
        time.sleep(.1)
        self.ok('start', system_proxy=False)
        until(self.connected)
        generation, place[0] = self.service.connection.generation, 'home'
        time.sleep(1.3)
        self.assertEqual(self.service.connection.generation, generation)

    def test_the_page_never_loses_sight_of_a_connection_that_comes_back(self):
        """Between the settings that were given back and the new connection one look saw neither. The page stopped to ask and
        offered to connect, while the connection was already there."""
        self.connect()
        self.service.close()
        self.service, place = self.make(), ['']
        self.service.returns, self.service.application = (0,), SimpleNamespace()
        self.service.network = lambda: place[0]
        self.addCleanup(self.service.close)
        self.service.marks.set(system_proxy=1)          # Something of the last run is to be given back first.
        self.service.open()
        seen, rows = [], self.service.rows
        self.service.rows = lambda: (time.sleep(.05), rows())[1]        # A long list of servers.

        def look():
            state = self.ok('state')
            seen.append((state['restoring'], state['returning'], state['session']['running']))
            if len(seen) == 20:
                place[0] = 'home'
            return state['session']['phase'] == 'connected'
        until(look)
        self.assertEqual([row for row in seen if not any(row)], [])
        self.assertEqual([row for row in seen if not (row[0] or row[2])], [], 'it offered to connect for a moment')
        until(lambda: not self.ok('state')['returning'])
        self.assertFalse(self.ok('state')['restoring'])

    def test_a_network_that_appears_later(self):
        self.connect()
        Session.alive, Session.answer = set(), 'timeout'
        self.assertTrue(self.again((0, *[.2] * 40)))        # A slow machine must not use up its attempts before the network is there.
        until(lambda: self.sessions)
        Session.alive = {'One'}
        until(self.connected)

    def test_a_stop_ends_the_attempts(self):
        self.connect()
        Session.alive, Session.answer = set(), 'timeout'
        self.service.close()
        self.service = self.make()
        self.service.returns, self.service.application = (0, .3), SimpleNamespace()
        self.service.network = lambda: 'home'       # It waits for a network, and a test run may have none.
        self.addCleanup(self.service.close)
        self.service.open()
        until(lambda: self.ok('state')['session']['code'] == 'no_working_node')
        self.ok('stop')
        count = len(self.sessions)
        time.sleep(.6)
        self.assertEqual(len(self.sessions), count)
class LongListTests(Case):
    def test_the_state_of_a_long_list_asks_for_the_network_only_a_few_times(self):
        self.ok('add', text='\n'.join(link(f'Key {index}', 1000 + index) for index in range(300)))
        self.ok('state')
        with mock.patch.object(self.service, 'network', wraps=self.service.network) as asked:
            self.assertEqual(len(self.ok('state')['nodes']), 300)
        self.assertLess(asked.call_count, 10)


class DamageTests(Case):
    """Files that a power loss, another program or another version has spoiled."""

    def test_damaged_files_do_not_lock_the_person_out(self):
        self.connect('One', 'Two')
        self.service.close()
        folder = self.data / 'unblock'
        keys, settings = (folder / 'nodes.json').read_bytes(), json.loads((folder / 'service.json').read_text())
        (folder / 'nodes.json').write_bytes(keys[:-40])
        (folder / 'service.json').write_text(json.dumps({name: ['x'] for name in {*settings, 'names', 'programs'}}))
        self.service = self.make()
        self.addCleanup(self.service.close)
        self.assertEqual([row['name'] for row in self.ok('state')['nodes']], ['One'])
        self.assertIn('keys_recovered', self.codes())
        self.ok('add', text=link('Two', 444))
        self.ok('rename', id=self.ident('One'), name='New')
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertEqual(len(list(folder.glob('nodes.damaged-*.json'))), 1)

    def test_a_component_that_disappears_while_the_application_runs_is_offered_again(self):
        from proxy_workbench.vpn import distribution as vpn_distribution
        folder = self.data / 'vpn-core'
        folder.mkdir()
        (folder / 'active.json').write_text('{}')
        (folder / 'mihomo').write_bytes(b'program')
        found = service.Service(self.data)
        self.addCleanup(found.close)

        def status(data):
            return dict(ok=(folder / 'mihomo').exists(), version='v1', platform='other')
        with mock.patch.object(vpn_distribution, 'status', side_effect=status) as asked:
            self.assertEqual([found.core()['installed'] for _ in range(3)], [True] * 3)
            self.assertEqual(asked.call_count, 1)       # The whole file is read for it.
            (folder / 'mihomo').unlink()                # An antivirus did this.
            self.assertFalse(found.core()['installed'])

    def test_a_full_disk_does_not_stop_the_recovery_after_a_crash(self):
        self.connect('One', system_proxy=True)
        until(lambda: self.adapter.fields)
        port = self.view()['port']
        # Dropping the lock skips normal shutdown. The simulated crash leaves our test process alive.
        self.addCleanup(lambda: self.service.loop.run(self.service.guard.gate.close()))
        # The process dies: nothing is given back and its marks stay.
        crashed, self.service._lock = self.service._lock, None
        crashed.__exit__(None, None, None)
        manager = self.sessions[-1].system._manager
        with mock.patch.object(manager.switch, '_restore', side_effect=system_proxy.ProxyError('write_failed')):
            manager.stop()
            manager.join(5)
        self.assertEqual(self.adapter.fields['HTTPSPort'], port)
        self.assertTrue(json.loads((self.data / 'unblock' / 'running.json').read_text())['system_proxy'])
        found = self.make(control=True)
        self.addCleanup(found.close)
        with mock.patch.object(service, 'save_private', side_effect=UnblockError('storage_failed')):
            self.assertTrue(found.act({'action': 'state'})['ok'])
            until(lambda: self.adapter.fields == {})

    def test_a_full_disk_does_not_break_the_end_of_a_connection(self):
        self.connect('One', 'Two', system_proxy=True)
        until(lambda: self.adapter.fields)
        self.ok('select', id=self.ident('Two'))
        with mock.patch.object(service, 'save_private', side_effect=UnblockError('storage_failed')):
            self.ok('stop')
            self.phase('stopped')
            until(lambda: self.service.connection.session is None)
            self.assertEqual(self.adapter.fields, {})
            self.assertFalse(self.ok('state')['recovery'])
            self.ok('start', system_proxy=False, remember=False)
            self.phase('connected')
        # What could not be written then is written with the next change.
        self.ok('select', id='auto')
        self.ok('save_options', mode='all')
        self.assertNotIn('selected', json.loads((self.data / 'unblock' / 'service.json').read_text()))

    @unittest.skipIf(os.name == 'nt' or hasattr(os, 'geteuid') and os.geteuid() == 0, 'POSIX permissions')
    def test_a_folder_without_write_access_has_a_reason(self):
        self.data.chmod(0o500)
        self.addCleanup(self.data.chmod, 0o700)
        for action in ('state', 'start', 'stop'):
            with self.subTest(action):
                reply = self.act(action)
                self.assertEqual((reply['code'], reply['reason']), ('storage_failed', 'store_unwritable'))


class ToolTests(Case):
    def test_desync(self):
        reply = self.ok('desync.start')
        self.ok('desync.start', strategy='records')
        shown = self.ok('state')['tools']['desync']
        self.assertEqual(shown, dict(running=True, port=reply['port'], strategy='records'))
        self.assertEqual(self.act('desync.start', strategy='nonsense')['code'], 'invalid_strategy')
        self.ok('desync.stop')
        self.assertFalse(self.ok('state')['tools']['desync']['running'])

    def test_telegram_takes_the_bypass_while_one_runs(self):
        from proxy_workbench.unblock.ways import telegram_ws
        opened, echo = [], socket.create_server(('127.0.0.1', 0))
        self.addCleanup(echo.close)
        number = echo.getsockname()[1]

        async def through(url, host, port, way=telegram_ws.through_socks):
            opened.append(url)
            return await way(url)(host, port)

        async def reach(connect):
            _, writer = await connect('127.0.0.1', number)
            writer.transport.abort()

        def ways():
            """Which proxies one connection to the web entry passes now."""
            opened.clear()
            self.service.loop.run(reach(self.service.tools['telegram'].proxy.connect))
            return list(opened)

        with mock.patch.object(telegram_ws, 'through_socks', lambda url: lambda host, port: through(url, host, port)):
            port = self.ok('desync.start')['port']
            self.ok('telegram.start')
            proxy = self.service.tools['telegram'].proxy
            self.assertEqual(ways(), [f'socks5://127.0.0.1:{port}'])
            route = telegram_ws.Route('web', 'kws2.web.telegram.org', 443)
            proxy._down[route] = time.monotonic() + 600, 600, 0
            self.ok('desync.stop')
            self.assertEqual((ways(), proxy._down), ([], {}))       # What failed through the bypass is tried again.
            proxy._down[route] = time.monotonic() + 600, 600, 0
            port = self.ok('desync.start')['port']
            self.assertEqual((ways(), proxy._down), ([f'socks5://127.0.0.1:{port}'], {}))
            self.ok('desync.stop')
            # The bypass of the connection counts too.
            proxy._down[route] = time.monotonic() + 600, 600, 0
            self.connect('One', use_desync=True, mode='blocked', domains=['example.org'])
            helper = self.service.connection._helper[1]
            self.assertEqual(ways(), [f'socks5://127.0.0.1:{helper}'])
            until(lambda: not proxy._down)
            self.assertEqual(self.sessions[0].options.desync_port, helper)
            self.ok('stop')
            self.phase('stopped')
            self.assertEqual(ways(), [])

    def test_the_country_decides_what_is_said_about_approved_sites(self):
        from proxy_workbench.unblock.diagnosis import diagnose
        asked, active = [], [None]

        async def whitelist(*, country):
            asked.append(country)
            return diagnose.WhitelistReport(active[0], 'high')

        async def measure(host, *, country):
            asked.append((host, country))
            return diagnose.Report(host, 443, 'ok', 'high', redirect='www.example.net')
        with mock.patch.multiple(diagnose, whitelist=whitelist, diagnose=measure):
            for country, code in ((None, 'whitelist_unclear'), ('RU', 'offline'), ('TM', 'whitelist_unclear')):
                self.assertEqual(self.job('whitelist.check', country=country)['code'], code)
            active[0] = False
            self.assertIs(self.job('whitelist.check', country='TM')['result']['active'], False)
            result = self.job('diagnose', host='example.org', country='TM')['result']
        self.assertEqual((asked, result['redirect']), ([None, 'RU', 'TM', 'TM', ('example.org', 'TM')], 'www.example.net'))
        self.assertEqual(self.job('diagnose', host='example.org', country='Iran')['code'], 'invalid_country')

    def test_an_address_copied_from_a_browser_is_a_site(self):
        from proxy_workbench.unblock.ways import desync
        from proxy_workbench.unblock.diagnosis import diagnose
        asked = []

        async def measure(host, *, country):
            asked.append(host)
            return diagnose.Report(host, 443, 'ok', 'high')

        async def find(host):
            asked.append(host)
            return desync.Result(None, (), 'direct')
        with mock.patch.object(diagnose, 'diagnose', new=measure), mock.patch.object(desync, 'find', new=find):
            for text in ('https://www.example.org/watch?v=1', 'Example.org/', 'example.org:8443', '192.0.2.1', '[2001:db8::1]:443',
                         '2001:db8::1', 'example.org/login?next=https://other.example.net/'):
                for name in ('diagnose', 'desync.find'):
                    self.assertEqual(self.job(name, host=text)['state'], 'done', text)
            self.assertEqual(self.job('diagnose', host='https://')['code'], 'invalid_server')
        self.assertEqual(asked[::2], ['www.example.org', 'example.org', 'example.org', '192.0.2.1', '2001:db8::1', '2001:db8::1',
                                      'example.org'])
        self.assertEqual(asked[1::2], asked[::2])

    def test_a_found_strategy_is_remembered(self):
        from proxy_workbench.unblock.ways import desync
        result = desync.Result(desync.DEFAULTS[2], (desync.Trial(desync.DEFAULTS[2], True, 'ok', 'body'),), 'found')
        with mock.patch.object(desync, 'find', new=mock.AsyncMock(return_value=result)):
            row = self.job('desync.find', host='example.org')
        self.assertEqual((row['result']['strategy'], row['result']['code']), (desync.DEFAULTS[2].name, 'found'))
        self.assertEqual(self.ok('desync.start')['strategy'], desync.DEFAULTS[2].name)

    def test_tor_joins_the_list_when_it_is_ready(self):
        from proxy_workbench.unblock.ways import tor
        from proxy_workbench.unblock.nodes.model import Node
        gate, client = threading.Event(), mock.Mock()
        client.state.side_effect = lambda: dict(status='ready' if gate.is_set() else 'bootstrapping', progress=45,
                                                reason=None, warnings=[], version='0.4')
        client.to_node.return_value = Node.build(dict(type='socks5', server='127.0.0.1', port=9), 'Tor')
        with mock.patch.object(tor, 'find', return_value=[]):
            self.assertEqual(self.act('tor.start')['code'], 'tor_missing')
        with mock.patch.object(tor, 'find', return_value=['/tor']), mock.patch.object(tor, 'connect') as connect, \
                mock.patch.object(tor, 'Tor', return_value=client) as made:
            connect.return_value.to_dict.return_value = dict(path='/tor')
            self.ok('tor.start', country='DE')
            until(lambda: self.ok('state')['tools']['tor']['progress'] == 45)
            self.assertEqual(self.act('tor.start')['code'], 'already_running')
            self.assertEqual(made.call_args.args[3], ['de'])
            gate.set()
            until(lambda: any(row['name'] == 'Tor' for row in self.ok('state')['nodes']))
        self.ok('tor.stop')
        client.stop.assert_called()
        self.assertFalse(any(row['name'] == 'Tor' for row in self.ok('state')['nodes']))

    def test_a_failed_tor_says_why(self):
        from proxy_workbench.unblock.ways import tor
        with mock.patch.object(tor, 'find', return_value=['/tor']), \
                mock.patch.object(tor, 'connect', side_effect=UnblockError('tor_outdated')):
            self.ok('tor.start')
            until(lambda: 'tor_outdated' in self.codes())
        self.assertFalse(self.ok('state')['tools']['tor']['running'])

    def test_sharing_needs_the_shown_terms(self):
        friend = mock.Mock(settings=None, guests={})
        friend.preview.return_value = dict(confirm='inner', ports=[
            dict(where='router', protocol='tcp', port=443), dict(where='this_computer', protocol='tcp', port=None)],
            warnings=['router_rule'], sees=[], blocked=[])

        def start(confirm):
            from proxy_workbench.unblock.sharing.friend import Limits
            friend.guests = {'g1': dict(name='Guest 1', limits=Limits(mb_per_day=100, days=2))}
        friend.start.side_effect = start
        friend.invite.return_value = dict(guest='g1', name='Guest 1', links=['vless://invite'], expires=5)
        friend.state.return_value = dict(guests=[dict(id='g1', name='Guest 1', used_total=7, expires=5,
                                                      status='active', invite_outdated=False)], online=0, used=7,
                                          phase='running', notes=['udp_not_opened'], events=[])
        self.service._friend = friend
        shown = self.ok('sharing.preview', limit_mb=100, days=2, guests=1)
        self.assertEqual((shown['ports'], shown['warnings']), (['443/tcp'], ['router_rule']))
        reply = self.ok('sharing.start', confirm=shown['confirm'])
        self.assertEqual(reply['invite'], 'vless://invite')
        friend.start.assert_called_once_with('inner')
        state = self.ok('state')
        self.assertEqual({key: state['tools']['sharing'][key] for key in ('running', 'guests', 'used')},
                         dict(running=True, guests=1, used=7))
        self.assertNotIn('vless://invite', json.dumps(state))
        self.assertEqual(self.act('sharing.start', confirm=shown['confirm'])['code'], 'confirm_expired')
        self.ok('sharing.stop')
        friend.stop.assert_called_once_with()
        self.assertIsNone(self.service.marks.get('sharing'))

    def test_the_last_limits_stand_in_the_form_and_own_limits_of_a_guest_stay(self):
        from proxy_workbench.unblock.sharing.friend import Limits, Settings
        self.assertIsNone(self.ok('sharing.saved')['settings'])
        self.assertIsNone(self.ok('volunteer.saved')['settings'])
        common, own = Limits(mb_per_day=100, days=2), Limits(mb_per_day=100, days=2, devices=5)
        friend = mock.Mock(settings=Settings(limits=common, guests=('A', 'B')),
                           guests={'g1': dict(name='A', limits=common), 'g2': dict(name='B', limits=own), 'g3': dict(name='C', limits=common)})
        friend.preview.return_value = dict(confirm='inner', ports=[], warnings=[], sees=[], blocked=[])
        friend.invite.side_effect = lambda ident: dict(guest=ident, name=ident, links=['vless://invite'], expires=5)
        friend.state.return_value = dict(guests=[], online=0, used=0, phase='running', notes=[], events=[])
        self.service._friend = friend
        self.assertEqual(self.ok('sharing.saved')['settings'], dict(limit_mb=100, days=2, guests=3))
        self.ok('sharing.start', confirm=self.ok('sharing.preview', limit_mb=100, days=2, guests=3)['confirm'])
        friend.set_limits.assert_not_called()       # Nobody has asked for new limits, so nobody gets them, nor a new term.
        self.ok('sharing.stop')
        self.ok('sharing.start', confirm=self.ok('sharing.preview', limit_mb=300, days=2, guests=3)['confirm'])
        self.assertEqual({call.args for call in friend.set_limits.call_args_list},
                         {(ident, Limits(mb_per_day=300, days=2)) for ident in ('g1', 'g2', 'g3')})

    def test_a_file_of_another_computer_takes_no_protection_away(self):
        from proxy_workbench.unblock.service import moving
        names = 'hide_address', 'kill_switch', 'checked_only', 'strict_network'
        for level, other in (('two', 'one'), ('sealed', 'two'), ('tor', None)):
            with self.subTest(level=level, other=other):
                self.service.save_options(dict.fromkeys(names, True) | dict(shield=level, block_ads=False))
                moving._take_private(self.service, dict(options=dict.fromkeys(names, False) | dict(block_ads=True) | (
                    dict(shield=other) if other else {})))
                now = self.service.options()
                self.assertEqual([now[name] for name in names], [True] * 4)
                self.assertEqual((now['shield'], now['block_ads']), (level, True))
        # What the file adds is taken.
        self.service.save_options(dict.fromkeys(names, False) | dict(shield='one'))
        moving._take_private(self.service, dict(options=dict(kill_switch=True, shield='two')))
        now = self.service.options()
        self.assertEqual((now['kill_switch'], now['hide_address'], now['shield']), (True, False, 'two'))

    def test_a_site_for_this_search_is_checked_beside_the_saved_ones(self):
        from proxy_workbench.unblock.service import proxies
        self.ok('save_options', must_open=['a.test', 'b.test'])
        with mock.patch.object(proxies, 'search', mock.AsyncMock(return_value=3)) as search:
            for site in ('b.test', 'news.test', None):
                self.assertEqual(self.job('proxies.find', consent=True, **({'site': site} if site else {}))['result'], dict(found=3))
        self.assertEqual([call.args[1] for call in search.call_args_list],
                         [['b.test', 'a.test'], ['news.test', 'a.test', 'b.test'], ['a.test', 'b.test']])

    def test_an_unfinished_change_of_an_address_names_its_place(self):
        from proxy_workbench.unblock.servers.cloud_ip import Guard
        guard = Guard(self.service.folder / 'cloud-ip.json')
        for ident, provider, place in (('a', 'scaleway', 'fr-par-1'), ('b', 'hetzner', '')):
            guard.save(dict(id=ident, at=1.0, provider=provider, place=place, server='7', done=False))
        self.assertEqual(self.ok('cloud.unfinished')['records'], [
            dict(id='a', provider='scaleway', place='fr-par-1', at=1), dict(id='b', provider='hetzner', place=None, at=1)])

    def test_a_server_is_changed_only_by_the_reviewed_plan(self):
        from proxy_workbench.unblock.servers import install as server_install
        key = 'ssh-ed25519 ' + base64.b64encode(b'\0\0\0\x0bssh-ed25519\0\0\0 ' + bytes(32)).decode()
        fields = dict(host='192.0.2.7', user='root', identity='/tmp/key', host_key=key, cover='www.example.org',
                      hysteria=False)
        review = SimpleNamespace(changes=(dict(action='create', path='/etc/x', mode='0600'),), warnings=(),
                                 confirm='digest', host_fingerprint='SHA256:x')
        cover = mock.AsyncMock(return_value=SimpleNamespace(problems=()))
        install = mock.AsyncMock(return_value=dict(state='installed', warnings=[]))
        with mock.patch.object(server, 'check_cover', cover), \
                mock.patch.object(server_install, 'preview', mock.AsyncMock(return_value=review)) as preview, \
                mock.patch.object(server_install, 'install', install):
            shown = self.ok('server.preview', **fields)
            self.assertIn('/etc/x', shown['changes'][0])
            self.assertEqual(shown['details'], [dict(code='create', params=dict(path='/etc/x', mode='0600'),
                                                     text=shown['changes'][0])])
            row = self.job('server.install', confirm=shown['confirm'])
            self.assertEqual((row['state'], row['result']['nodes']), ('done', 1), row)
            self.assertEqual(install.call_args.kwargs['confirm'], 'digest')
            plan = install.call_args.args[1]
            self.assertEqual(self.job('server.install', confirm=shown['confirm'])['code'], 'confirm_expired')
            self.ok('server.preview', **fields)     # The same questions keep the keys that were given out.
            self.assertEqual(preview.call_args.args[1], plan)
            cover.return_value = SimpleNamespace(problems=('tls13',))
            self.assertEqual(self.act('server.preview', **dict(fields, cover='bad.example.org'))['code'],
                             'cover_unsuitable')
        saved = (self.data / 'unblock' / 'server.json')
        self.assertIn(plan.private_key, saved.read_text())
        self.assertNotIn(plan.private_key, json.dumps(self.ok('state')))
        with mock.patch.object(server_install, 'uninstall', mock.AsyncMock(return_value=dict(state='removed', left=[]))):
            self.assertEqual(self.job('server.remove')['result']['state'], 'removed')
        self.assertFalse(self.ok('state')['nodes'][0]['enabled'])
        self.assertEqual(self.job('server.status')['code'], 'plan_not_found')

    def test_a_server_gets_a_cover_when_the_person_names_none(self):
        from proxy_workbench.unblock.servers import install as server_install
        key = 'ssh-ed25519 ' + base64.b64encode(b'\0\0\0\x0bssh-ed25519\0\0\0 ' + bytes(32)).decode()
        fields = dict(host='192.0.2.7', user='root', identity='/tmp/key', host_key=key)
        review = SimpleNamespace(changes=(), warnings=(), confirm='digest', host_fingerprint='SHA256:x')
        answers = {'ubuntu.com': ('redirect',), 'www.sony.com': ()}

        async def check(name):
            return SimpleNamespace(host=name, ok=answers.get(name) == (), problems=answers.get(name, ('unreachable',)), warnings=())
        install = mock.AsyncMock(return_value=dict(state='installed', warnings=[], outside=dict(ok=False, code='no_answer')))
        with mock.patch.object(server, 'check_cover', check), \
                mock.patch.object(server_install, 'preview', mock.AsyncMock(return_value=review)) as preview, \
                mock.patch.object(server_install, 'install', install):
            shown = self.ok('server.preview', **fields)
            self.assertEqual(shown['cover'], 'www.sony.com')
            row = self.job('server.install', confirm=shown['confirm'])['result']
            plan = preview.call_args.args[1]
            self.assertEqual((row['outside']['code'], row['ports']), ('no_answer', ['443/tcp', f'{plan.hysteria_port}/udp']))
            answers['www.sony.com'], answers['www.lg.com'] = ('tls13',), ()
            for cover in ({}, dict(cover=''), dict(cover='WWW.sony.com')):      # The keys that were given out stay.
                self.assertEqual(self.ok('server.preview', **fields, **cover)['cover'], 'www.sony.com')
                self.assertEqual(preview.call_args.args[1], plan)
            answers.clear()
            self.assertEqual(self.act('server.preview', **dict(fields, host='192.0.2.8'))['code'], 'cover_unsuitable')

    def test_share_keeps_its_shape_when_the_client_takes_nothing(self):
        self.ok('add', text=link('One'))
        clients = self.ok('share.clients')['clients']
        self.assertEqual(len({row['id'] for row in clients}), len(clients))
        phone = next(row['id'] for row in clients if row['id'].startswith('hiddify') and row['platform'] == 'android')
        reply = self.ok('share', ids=[self.ident('One')], client=phone)
        self.assertTrue(reply['links'][0].startswith('ss://') and reply['qr_svg'].startswith('<'))
        reply = self.ok('share', ids=[self.ident('One')], client='amneziawg@ios')
        self.assertEqual((reply['links'], reply['file'], len(reply['skipped'])), (None, None, 1))

    def test_an_edge_is_applied_only_after_its_scan(self):
        from proxy_workbench.unblock.ways import cdn
        self.ok('add', text='vless://11111111-2222-3333-4444-555555555555@cdn.example.org:443'
                            '?security=tls&type=ws&host=cdn.example.org&path=%2Fx#Mine')
        ident = self.ident('Mine')
        self.assertEqual(self.act('cdn.apply', id=ident, address='104.16.0.1')['code'], 'cdn_edge_not_verified')
        edges = [cdn.Edge('104.16.0.1', 21.6, 0.0, True), cdn.Edge('104.16.0.2', None, 1.0, False, 'unreachable')]
        with mock.patch.object(cdn, 'scan', mock.AsyncMock(return_value=edges)):
            row = self.job('cdn.scan', id=ident, count=5)
        self.assertEqual([(edge['address'], edge['latency_ms']) for edge in row['result']['edges']], [('104.16.0.1', 22)])
        added = self.ok('cdn.apply', id=ident, address='104.16.0.1')['id']
        node = self.service.find(added)
        self.assertEqual((node.server, node.sni), ('104.16.0.1', 'cdn.example.org'))
        self.assertEqual(self.job('cdn.scan', id=added, count=0)['code'], 'invalid_limit')

    def test_the_dns_of_the_computer(self):
        changes, stopped = [], threading.Event()
        choice = SimpleNamespace(resolver=SimpleNamespace(id='quad9'))
        plan = SimpleNamespace(method='local', port=53, choice=choice, public=lambda: dict(method='local'))

        class Switch:
            backends = {'local': SimpleNamespace(protocols=('doh',), problem=lambda: None)}

            def preview(self, found, method):
                return plan

            def run(self, found, data, stop, *, confirmed, on_active):
                changes.append(confirmed)
                on_active()
                stop.wait(10)
                stopped.set()
        picked = SimpleNamespace(region='default', best=lambda *_: choice, choices=lambda *_: [choice])
        self.service.dns_switch, self.service.picked = Switch, picked
        shown = self.ok('dns.preview')
        self.assertEqual(changes, [])
        self.assertEqual(self.job('dns.apply', confirm=shown['confirm'])['result'], dict(state='on'))
        self.assertEqual(self.ok('state')['tools']['dns']['resolver'], 'quad9')
        self.assertEqual(self.job('dns.apply', confirm=shown['confirm'])['code'], 'confirm_expired')
        self.assertEqual(self.job('dns.restore')['result'], dict(state='off'))
        self.assertTrue(stopped.is_set())

    def test_the_rest_of_the_modules_answer(self):
        self.ok('add', text=link('One') + '\nsocks5://user:pass@192.0.2.9:1080#Exit')
        self.assertIn('ru-mts', json.dumps(self.ok('report.choices')))
        self.assertEqual(self.act('report.preview', operator='ru-mts', network='mobile')['code'], 'nothing_to_report')
        self.assertEqual(self.ok('report.suggest', operator='ru-mts')['options'], [])
        self.assertEqual(self.ok('entry.state')['entry']['state'], 'check_network')
        exported = self.ok('antidetect.export', format='dolphin', ids=[self.ident('Exit')])
        self.assertNotIn('pass', exported['file']['content'])
        self.assertIn('user:pass', self.ok('antidetect.export', format='dolphin', ids=[self.ident('Exit')],
                                           include_credentials=True)['file']['content'])
        self.assertEqual(self.act('antidetect.export', format='dolphin')['code'], 'not_running')
        self.assertEqual(self.act('address.save_link', url='http://192.0.2.1/change?key=secret')['code'],
                         'rotation_link_http')
        self.ok('address.save_link', url='https://192.0.2.1/change?key=secret')
        self.assertNotIn('key=secret', json.dumps(self.ok('state')))
        made = self.ok('handoff.create', ids=[self.ident('One')])
        self.assertEqual(self.act('handoff.open', path=made['path'], password='wrong')['ok'], False)
        codes = self.ok('handoff.codes', ids=[self.ident('One')])
        takes = (lambda: self.ok('handoff.open', path=made['path'], password=made['password'], keep=True),
                 lambda: self.ok('handoff.join', texts=codes['texts'][::-1]))
        for take in takes:
            self.ok('remove', ids=[self.ident('One')])
            # The same key given again is not a new one, and the person has to know that.
            self.assertEqual([(reply['added'], reply['duplicates']) for reply in (take(), take())], [(1, 0), (0, 1)])
        self.assertNotIn(PASSWORD, json.dumps(self.ok('state')))

    def test_a_first_try_without_anything_is_explained_in_the_terminal(self):
        from proxy_workbench.unblock.terminal.texts import TEXT
        self.ok('add', text=link('One'))
        replies = [self.job('psiphon.start'), self.job('address.change'), self.act('volunteer.preview'),
                   self.job('turn.start', id=self.ident('One'), url='turn:192.0.2.1:3478'),
                   self.act('cloud.preview', provider='hetzner', server='1'), self.act('desync.start', strategy='none'),
                   self.act('handoff.codes', ids=[]),
                   self.act('tunnel.server_plan', domain='t.example.org', address='127.0.0.1')]
        self.assertEqual([reply['code'] for reply in replies if reply['code'] not in TEXT], [])

    def test_a_running_tor_does_not_spoil_the_keys_for_somebody_else(self):
        """It is a working key in the list, but its address means this computer."""
        self.ok('add', text=link('One') + '\nsocks5://127.0.0.1:9050#Tor')
        both, tor = [self.ident('One'), self.ident('Tor')], [self.ident('Tor')]
        left = [dict(id=tor[0], code='local_only')]
        made = self.ok('handoff.create', ids=both)
        self.assertEqual((made['nodes'], made['skipped']), (1, left))
        self.assertEqual(self.ok('handoff.create', ids=both[:1])['skipped'], [])
        codes = self.ok('handoff.codes', ids=both)
        self.assertEqual(codes['skipped'], left)
        self.assertEqual(self.ok('handoff.join', texts=codes['texts'])['duplicates'], 1)
        shared = self.ok('share', ids=both, client='workbench-vpn')
        self.assertEqual((shared['count'], shared['skipped']), (1, left))
        for action in ('handoff.create', 'handoff.codes', 'handoff.page'):
            self.assertEqual(self.act(action, ids=tor)['code'], 'local_only', action)


@unittest.skipUnless(LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class LiveTests(unittest.TestCase):
    """A pasted key, a request through the local port, a dead server, the other node, and nothing left."""

    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = b'' if self.path == '/generate_204' else b'the target'
                self.send_response(200 if body else 204)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                if self.command == 'GET':
                    self.wfile.write(body)
            do_HEAD = do_GET

        cls.folder = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        plan = server.create_plan('127.0.0.1', cover='target.test')
        cls.root = plan.certificate
        (cls.folder / 'pair.pem').write_text(plan.certificate + plan.certificate_key)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cls.folder / 'pair.pem')
        cls.ports = []
        for secure in (False, True):
            web = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            if secure:
                web.socket = context.wrap_socket(web.socket, server_side=True)
            threading.Thread(target=web.serve_forever, args=(.02,), daemon=True).start()
            cls.addClassCleanup(web.server_close)
            cls.addClassCleanup(web.shutdown)
            cls.ports.append(web.server_port)

    def setUp(self):
        from proxy_workbench.vpn.distribution import resolve_pinned
        self.binary = str(resolve_pinned(Path(LIVE))[0])
        self.data = Path(tempfile.mkdtemp(dir=self.folder))
        shutil.copytree(Path(LIVE) / 'vpn-core', self.data / 'vpn-core')
        self.extra = dict(test_url=f'http://target.test:{self.ports[0]}/generate_204')

    def mihomo(self, name):
        """The other end: one Mihomo that alone knows where target.test is."""
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        folder = Path(tempfile.mkdtemp(dir=self.folder))
        (folder / 'config.json').write_text(json.dumps({
            'mode': 'rule', 'log-level': 'silent', 'rules': ['MATCH,DIRECT'], 'hosts': {'target.test': '127.0.0.1'},
            'listeners': [{'name': 'in', 'type': 'shadowsocks', 'port': port, 'listen': '127.0.0.1',
                           'cipher': 'aes-128-gcm', 'password': PASSWORD, 'udp': False}]}))
        process = subprocess.Popen([self.binary, '-d', str(folder), '-f', str(folder / 'config.json')],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)

        def ready():
            with socket.socket() as probe:
                return probe.connect_ex(('127.0.0.1', port)) == 0
        until(ready)
        return process, link(name, port, host='127.0.0.1')

    def request(self, port):
        context = ssl.create_default_context(cadata=self.root)
        with socket.create_connection(('127.0.0.1', port), 5) as raw:
            raw.sendall(f'CONNECT target.test:{self.ports[1]} HTTP/1.1\r\nHost: target.test\r\n\r\n'.encode())
            self.assertIn(b' 200 ', raw.recv(4096))
            with context.wrap_socket(raw, server_hostname='target.test') as secure:
                secure.sendall(b'GET / HTTP/1.0\r\nHost: target.test\r\n\r\n')
                body = b''
                while part := secure.recv(4096):
                    body += part
        return body.rpartition(b'\r\n')[2]

    @staticmethod
    def processes():
        """[number, number of the parent, command] of everything that runs."""
        command = ['ps', '-axo', 'pid=,ppid=,command='] if sys.platform != 'win32' else [
            'powershell.exe', '-NoProfile', '-NonInteractive', '-Command', "Get-CimInstance Win32_Process | "
            "ForEach-Object { '{0} {1} {2}' -f $_.ProcessId, $_.ParentProcessId, $_.Name }"]
        rows = [line.split(None, 2) for line in subprocess.run(
            command, capture_output=True, text=True, check=True).stdout.splitlines()]
        return [row for row in rows if len(row) == 3 and not row[2].startswith(('ps -axo', 'powershell'))]

    def children(self, pid):
        rows, found, wanted = self.processes(), [], [str(pid)]
        while wanted:
            parent = wanted.pop()
            for number, owner, _ in rows:
                if owner == parent:
                    found.append(int(number))
                    wanted.append(number)
        return found

    def alive(self, pid):
        if sys.platform == 'win32':             # There number 0 is not a question but Ctrl+C.
            return any(row[0] == str(pid) for row in self.processes())
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def test_from_a_pasted_key_to_the_second_node(self):
        first, second = self.mihomo('First'), self.mihomo('Second')
        before = set(self.children(os.getpid()))
        timing = runtime.Timing(probe=.5, retry=.1, timeout=2)
        adapter = Adapter()
        # Never the real settings of this computer: the switch works on the imaginary ones.
        found = service.Service(self.data, extra=self.extra, timing=timing, manager=runtime._Manager(
            None, self.data / 'system-proxy', system_proxy.MacOS, adapter))
        self.addCleanup(found.close)

        def act(action, **fields):
            reply = found.act({'action': action, **fields})
            self.assertTrue(reply['ok'], reply)
            return reply

        def connected(*names):
            def ready():
                view = act('state')['session']
                return view['phase'] == 'connected' and view['current'] and view['current']['name'] in names and view
            return until(ready, 30)
        act('add', text=first[1])
        act('start')
        self.assertEqual(self.request(connected('First')['port']), b'the target')
        until(lambda: act('state')['session']['system_proxy'])
        self.assertEqual(adapter.fields['HTTPSPort'], act('state')['session']['port'])
        act('add', text=second[1])
        until(lambda: len([row for row in act('state')['nodes'] if row['last'] and row['last']['ok']]) == 2)
        name = act('state')['session']['current']['name']
        (first if name == 'First' else second)[0].kill()
        port = connected({'First': 'Second', 'Second': 'First'}[name])['port']
        self.assertEqual(self.request(port), b'the target')
        until(lambda: not next(row for row in act('state')['nodes'] if row['name'] == name)['last']['ok'], 20)
        mine = set(self.children(os.getpid())) - before
        self.assertTrue(mine)
        act('stop')
        until(lambda: act('state')['session']['phase'] == 'stopped')
        self.assertEqual(adapter.fields, {})
        found.close()
        until(lambda: not any(self.alive(pid) for pid in mine - {first[0].pid, second[0].pid}))
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(('127.0.0.1', port)), 0)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX signals')
    def test_no_core_survives_a_killed_owner(self):
        node = self.mihomo('First')[1]
        program = ('import json, sys, time\nfrom pathlib import Path\nfrom proxy_workbench.unblock.service.service import Service\n'
                   'service = Service(Path(sys.argv[1]), extra=json.loads(sys.argv[2]))\n'
                   'service.act({"action": "add", "text": sys.stdin.read()})\n'
                   'service.act({"action": "start", "system_proxy": False})\n'
                   'while service.act({"action": "state"})["session"]["phase"] != "connected":\n    time.sleep(.05)\n'
                   'print("ready", flush=True)\ntime.sleep(60)\n')
        owner = subprocess.Popen([sys.executable, '-c', program, str(self.data), json.dumps(self.extra)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=ROOT.parent.parent)
        self.addCleanup(owner.stdout.close)
        self.addCleanup(owner.wait)
        self.addCleanup(owner.kill)
        owner.stdin.write(node)
        owner.stdin.close()
        self.assertEqual(owner.stdout.readline(), 'ready\n')
        children = self.children(owner.pid)
        self.assertTrue(children)
        owner.send_signal(signal.SIGKILL)
        owner.wait()
        until(lambda: not any(self.alive(pid) for pid in children))


if __name__ == '__main__':
    unittest.main()
