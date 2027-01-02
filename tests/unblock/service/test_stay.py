"""The permission that stays, on the side of the service: when it is offered, given and taken back, and what comes back alone."""
from __future__ import annotations

import json
from unittest import mock

from proxy_workbench.unblock.connection import elevated_helper as helper
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import stay, undo
from tests.desktop import test_unblock_leave as leave
from tests.unblock.service import test_unblock_auto as search, test_unblock_service as base, test_unblock_strange as cafe


class Helper:
    """What `elevated_helper` would find on this computer."""

    def __init__(self, case, state='absent'):
        self.now, self.works, self.alive, self.log, self.refuse = state, True, True, [], None
        case.addCleanup(stay._problem.cache_clear)
        stay._problem.cache_clear()
        self.old = False
        for name, value in dict(state=self.state, problem=lambda: self.why, answers=self.answers, allow=self.allow,
                                forget=self.forget, outdated=lambda: self.old, retire=self.retire).items():
            case.enterContext(mock.patch.object(helper, name, value))
        self.why = None

    def state(self):
        return dict(state=self.now, works=self.now in ('ready', 'old') and self.works)

    def answers(self, seconds=0):
        self.log.append('look')
        return self.alive

    def _change(self, word, state):
        self.log.append(word)
        if self.refuse:
            raise UnblockError(self.refuse)
        self.now = state

    def allow(self, cancelled=None, ask=None):
        self._change('allow', 'ready')

    def forget(self, cancelled=None, ask=None):
        self._change('forget', 'absent')

    def retire(self):
        if not self.old or self.now == 'other':
            return False
        self.old = False
        self._change('retire', 'absent')
        return True


def quiet(service):
    """Whether a session of this moment may not open a window of the system. The sessions of the tests are no real ones."""
    return base.service.Service.session(service, service.options()).quiet()


class OfferTests(base.Case):
    def setUp(self):
        super().setUp()
        self.service.application = base.SimpleNamespace()
        self.helper = Helper(self)

    def look(self):
        return self.ok('stay.look')

    def test_it_is_offered_only_after_the_whole_computer_was_used(self):
        self.assertFalse(self.look()['offered'])
        self.connect(device=False)
        self.assertFalse(self.look()['offered'])
        self.ok('start', device=True)
        base.until(lambda: self.view()['device'])
        base.until(lambda: self.look()['offered'])
        self.ok('stop')
        self.phase('stopped')
        self.assertTrue(self.look()['offered'])
        self.assertEqual(self.helper.log, [])           # And nothing was installed or started for that.

    def test_a_full_disk_keeps_nobody_from_connecting(self):
        write = base.service.Private.set

        def full(private, **values):
            if 'whole_used' in values:
                raise UnblockError('store_unwritable')
            return write(private, **values)
        with mock.patch.object(base.service.Private, 'set', full):
            self.ok('add', text=base.link('One'))
            self.ok('start', device=True)
            self.phase('connected')
        self.assertFalse(self.look()['offered'])

    def test_no_offer_where_it_cannot_work(self):
        self.service.private.set(whole_used=True)
        for code in ('helper_needs_app', 'helper_needs_systemd', 'helper_not_needed'):
            stay._problem.cache_clear()
            self.helper.why = code
            self.assertEqual((self.look()['offered'], self.look()['problem']), (False, code))
        for state in ('ready', 'old', 'other', 'broken'):
            self.helper.now = state
            self.assertEqual((self.look()['offered'], self.look()['state']), (False, state))
        self.service.extra['gateway'] = True            # The container of the home gateway has no person and no window.
        self.assertEqual(self.look()['state'], 'absent')

    def test_a_helper_with_a_known_fault_goes_when_the_repaired_program_starts(self):
        """After retirement it stays `absent` with an explicit offer; it never silently reinstalls on a plain connect."""
        self.helper.now, self.helper.works, self.helper.old = 'old', False, True
        self.service.private.set(whole_used=True)
        self.assertTrue(self.service.waiting())
        self.service.loop.run(stay.retire(self.service), 20)
        self.assertEqual((self.helper.log, self.helper.now), (['retire'], 'absent'))
        found = self.look()
        self.assertEqual((found['state'], found['works'], found['offered']), ('absent', False, True))
        self.assertTrue(stay.renews(self.service))
        self.helper.now = 'ready'                       # Explicit consent brings it back.
        stay.used(self.service, dict(device=True))
        self.assertEqual((stay.renews(self.service), self.look()['state']), (False, 'ready'))
        self.service.private.set(stay_renew=True)
        self.job('stay.forget')                         # Who does not want it any more is not asked about it either.
        self.assertFalse(stay.renews(self.service))

    def test_corrupted_stay_renew_never_installs_without_explicit_consent(self):
        self.service.private.set(stay_renew=True)
        self.assertEqual((self.look()['state'], self.look()['offered']), ('absent', True))
        from proxy_workbench.unblock.connection import elevated
        device = elevated.Device(self.service.data, ask=lambda *_: (_ for _ in ()).throw(AssertionError('no install')))
        with mock.patch.object(helper, 'allow', side_effect=AssertionError('must not install')):
            self.assertFalse(device._helped(None))
        self.assertEqual(self.helper.log, [])
        # Disk write failure during retire/forget followed by restart (fresh Private load) must still never auto-install.
        with mock.patch.object(base.service, 'save_private', side_effect=UnblockError('store_unwritable')):
            self.job('stay.forget')
            self.helper.old, self.helper.now = True, 'old'
            self.service.loop.run(stay.retire(self.service), 20)
        reloaded = base.service.Private(self.service.private.path)
        self.assertEqual(reloaded.get('stay_renew'), True)
        self.helper.now = 'absent'
        with mock.patch.object(helper, 'allow', side_effect=AssertionError('must not install')):
            self.assertFalse(device._helped(None))

    def test_python_and_text_contract_for_all_nine_states(self):
        """Every state's Python behavior matches the heading and explanation shown in en.mjs and ru.mjs."""
        from pathlib import Path
        import re
        from proxy_workbench.unblock.connection import elevated

        def texts(lang):
            raw = (Path(__file__).resolve().parents[3] / 'frontend' / 'app' / f'{lang}.mjs').read_text('utf-8')
            return dict(re.findall(r"'(workspace\.unblock\.stay\.[^']+)': \"([^\"]*)\"", raw))

        en, ru = texts('en'), texts('ru')
        self.assertNotIn('No more questions', en['workspace.unblock.stay.oldTitle'])
        self.assertNotIn('Вопросов больше нет', ru['workspace.unblock.stay.oldTitle'])
        self.assertNotIn('Until then the system asks as before', en['workspace.unblock.stay.unsure'])
        self.assertNotIn('До этого система спрашивает как раньше', ru['workspace.unblock.stay.unsure'])
        self.assertNotIn('You are asked as before', en['workspace.unblock.stay.err.any'])
        self.assertNotIn('Система спрашивает как раньше', ru['workspace.unblock.stay.err.any'])
        self.assertIn('last check', en['workspace.unblock.stay.silent'])
        self.assertIn('последней проверке', ru['workspace.unblock.stay.silent'])
        # Backend view/Device behavior for each state.
        self.service.private.set(whole_used=True)
        for state, expected_works, expect_offer, expect_comes_back in (
                ('absent', False, True, False),
                ('ready', True, False, True),
                ('old', False, False, False),
                ('silent', False, False, False),
                ('unsure', False, False, False),
                ('newer', False, False, False),
                ('broken', False, False, False)):
            with self.subTest(state=state):
                self.helper.now = state
                self.helper.works = state == 'ready'
                self.helper.alive = state == 'ready'
                found = self.look()
                self.assertEqual((found['state'], found['works'], found['offered']),
                                 (state, expected_works, expect_offer))
                self.assertEqual(stay.comes_back(self.service), expect_comes_back)
                if state in ('absent', 'newer', 'broken'):
                    device = elevated.Device(self.service.data)
                    self.assertFalse(device._helped(None))
        # Busy and failed revoke keep the helper installed.
        self.helper.now, self.helper.refuse = 'ready', 'device_busy'
        self.assertEqual(self.job('stay.forget')['code'], 'device_busy')
        self.assertEqual(self.helper.now, 'ready')
        self.helper.now, self.helper.refuse = 'ready', 'helper_failed'
        self.assertEqual(self.job('stay.forget')['code'], 'helper_failed')
        self.assertEqual(self.helper.now, 'ready')

    def test_retire_retries_after_device_busy_until_session_ends(self):
        calls = []

        def fake_retire():
            calls.append('retire')
            if len(calls) < 2:
                return False
            self.helper.old, self.helper.now = False, 'absent'
            return True

        self.helper.now, self.helper.works, self.helper.old = 'old', False, True
        with mock.patch.object(helper, 'retire', fake_retire), \
                mock.patch.object(helper, 'retire_busy', lambda: self.helper.old), \
                mock.patch.object(helper, 'outdated_mine', lambda: self.helper.old), \
                mock.patch.object(stay, 'RETIRE_RETRY', 0.05):
            self.service.loop.run(stay.retire(self.service), 20)
            base.until(lambda: len(calls) >= 2 and not self.service._retire_pending, 10)
        self.assertEqual((self.helper.now, stay.renews(self.service)), ('absent', True))

    def test_retire_does_not_retry_for_silent_outdated_helper(self):
        self.helper.now, self.helper.works, self.helper.old = 'old', False, True
        with mock.patch.object(helper, 'retire', return_value=False) as ret, \
                mock.patch.object(helper, 'retire_busy', lambda: False), \
                mock.patch.object(helper, 'outdated_mine', lambda: True):
            self.service.loop.run(stay.retire(self.service), 20)
        ret.assert_called_once()
        self.assertFalse(self.service._retire_pending)
        self.assertIsNone(getattr(self.service, '_retire_task', None))

    def test_connected_none_nudges_retire_retry_immediately(self):
        import time
        calls = []

        def fake_retire():
            calls.append('retire')
            if len(calls) < 2:
                return False
            self.helper.old, self.helper.now = False, 'absent'
            return True

        self.helper.now, self.helper.works, self.helper.old = 'old', False, True
        with mock.patch.object(helper, 'retire', fake_retire), \
                mock.patch.object(helper, 'retire_busy', lambda: self.helper.old), \
                mock.patch.object(helper, 'outdated_mine', lambda: self.helper.old), \
                mock.patch.object(stay, 'RETIRE_RETRY', 60.0):
            self.service.loop.run(stay.retire(self.service), 20)
            self.assertTrue(self.service._retire_pending)
            base.until(lambda: bool(getattr(self.service, '_wake_waiters', None)), 5)
            started = time.monotonic()
            self.service.loop.run(self.service.connected(None), 10)
            base.until(lambda: len(calls) >= 2 and not self.service._retire_pending, 5)
            self.assertLess(time.monotonic() - started, 3.0)

    def test_allowed_kill_switch_hides_and_refuses_install_but_allows_removal(self):
        from proxy_workbench.unblock.connection import elevated
        self.service.private.set(whole_used=True, stay_renew=True)
        self.helper.now = 'absent'
        with mock.patch.object(stay, 'ALLOWED', True):
            self.assertTrue(self.look()['offered'])
            self.assertTrue(stay.renews(self.service))
        with mock.patch.object(stay, 'ALLOWED', False):
            looked = stay.view(self.service)
            self.assertEqual((looked['state'], looked['offered'], looked['used'], looked['problem']),
                             ('absent', False, False, 'helper_not_needed'))
            self.assertFalse(stay.renews(self.service))
            self.assertFalse(stay.comes_back(self.service))
            self.assertEqual(self.act('stay.look')['code'], 'disabled')
            self.assertEqual(self.job('stay.allow', agree=True)['code'], 'disabled')
            self.assertFalse(helper._allowed())
            self.assertEqual(helper.main(['stay', '1', '/x', '501', 'a' * 64], mock.Mock(), mock.Mock()), 3)
            # Verify directly via the real unmocked functions imported cleanly in a subprocess.
            import subprocess
            import sys as _sys
            from pathlib import Path
            code = (
                'import sys; sys.path.insert(0, sys.argv[1]); '
                'from proxy_workbench.unblock.service import stay; '
                'from proxy_workbench.unblock.connection import elevated_helper as h; '
                'from proxy_workbench.unblock.nodes.model import UnblockError; '
                'stay.ALLOWED = False; '
                'assert h.problem() == "helper_not_needed", h.problem(); '
                'assert h.main(["stay", "1", "/x", "501", "a"*64], object(), object()) == 3; '
                'err = None\n'
                'try:\n'
                '    h.allow()\n'
                'except UnblockError as e:\n'
                '    err = e.code\n'
                'assert err == "helper_not_needed", err'
            )
            done = subprocess.run([_sys.executable, '-c', code, str(Path(__file__).resolve().parents[3])],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.helper.now = 'ready'
            device = elevated.Device(self.service.data)
            self.assertFalse(device._helped(None))
            # Already-installed helper can still be removed even while ALLOWED is False.
            self.assertEqual(self.job('stay.forget')['state'], 'done')
            self.assertEqual(self.helper.now, 'absent')
            # And undo still sees and removes an already-installed helper.
            self.helper.now = 'ready'
            self.assertIn('helper', [row['step'] for row in self.ok('undo.look')['steps']])
            self.assertEqual(self.ok('undo.step', step='helper')['state'], 'done')
            self.assertEqual(self.helper.now, 'absent')
            # Outdated helper is still retired even when ALLOWED is False, without setting stay_renew.
            self.service.private.forget('stay_renew')
            self.helper.now, self.helper.works, self.helper.old = 'old', False, True
            self.assertTrue(self.service.waiting())
            self.service.loop.run(stay.retire(self.service), 20)
            self.assertEqual(self.helper.now, 'absent')
            self.assertIsNone(self.service.private.get('stay_renew'))
            # `_allowed()` catches general ImportError (not only ModuleNotFoundError).
            import builtins
            real_import = builtins.__import__

            def fail_stay(name, *args, **kwargs):
                fromlist = args[2] if len(args) > 2 else kwargs.get('fromlist')
                if name == 'stay' or (fromlist and 'stay' in fromlist):
                    raise ImportError('broken stay dependency')
                return real_import(name, *args, **kwargs)

            with mock.patch.object(builtins, '__import__', fail_stay):
                self.assertTrue(helper._allowed())

    def test_an_outdated_helper_of_another_account_does_not_mark_renewal(self):
        self.helper.now, self.helper.works, self.helper.old = 'other', False, True
        self.service.loop.run(stay.retire(self.service), 20)
        self.assertEqual((self.helper.log, self.helper.now), ([], 'other'))
        self.assertFalse(stay.renews(self.service))

    def test_a_helper_that_does_not_answer_is_called_ready_by_nobody(self):
        asked = []
        for state in ('unsure', 'silent'):
            self.helper.now, self.helper.works = state, True
            with mock.patch.object(stay, '_asked', [float('-inf')]), mock.patch.object(helper, 'answers', lambda: asked.append(state)):
                for _ in range(3):
                    found = self.look()
                    self.assertEqual((found['state'], found['works'], found['offered']), (state, False, False))
                base.until(lambda: stay._asked[0] > 0)
            self.assertEqual(asked.count(state), 1)     # Once in a minute, however often the page looks.

    def test_nothing_happens_without_a_yes(self):
        row = self.job('stay.allow')
        self.assertEqual((row['state'], row['code'], self.helper.log), ('failed', 'confirm_required', []))
        self.assertFalse(self.act('stay.allow', agree='yes')['ok'])
        self.assertFalse(self.act('stay.allow', agree=True, path='/tmp/x')['ok'])
        self.assertEqual(self.job('stay.allow', agree=True)['result']['state'], 'ready')
        self.assertEqual(self.job('stay.forget')['result']['state'], 'absent')
        self.assertEqual(self.helper.log, ['allow', 'forget'])

    def test_a_refusal_and_another_account_are_told(self):
        self.helper.refuse = 'device_refused'
        self.assertEqual(self.job('stay.allow', agree=True)['code'], 'device_refused')
        self.helper.now, self.helper.refuse = 'other', None
        self.assertEqual(self.job('stay.allow', agree=True)['code'], 'helper_other')
        self.assertEqual(self.helper.log, ['allow'])

    def test_every_code_reaches_the_page(self):
        import re
        from proxy_workbench.unblock.service import jobs
        from pathlib import Path
        folder = Path(helper.__file__).parent
        found = {code for name in ('elevated_helper', 'elevated_helper_windows', 'elevated')
                 for code in re.findall(r"'(helper_[a-z_]+)'", (folder / f'{name}.py').read_text('utf-8'))}
        self.assertGreater(len(found), 9)
        self.assertEqual(found - jobs.CODES, set())
        # The one of them that can end a connection: a search that goes on alone finds the helper gone. A press asks again.
        page = (Path(jobs.__file__).parents[2] / 'ui/unblock.js').read_text('utf-8')
        self.assertRegex(page, r"deviceLost: '[a-z_ ]*\bhelper_silent\b")

    def test_stop_during_proven_or_prepare_never_starts_session(self):
        import threading
        self.ok('add', text=base.link('Mine'))
        for hook_name in ('prepare', '_proven'):
            with self.subTest(hook=hook_name):
                entered, release, started = threading.Event(), threading.Event(), []
                real_start = base.Session.start

                def record_start(session, nodes, options=None):
                    started.append(options)
                    return real_start(session, nodes, options)

                conn = self.service.connection
                orig = getattr(conn, hook_name)
                if hook_name == 'prepare':
                    def slow_prepare(settings, port=None):
                        result = orig(settings, port)
                        if settings.get('device') and not entered.is_set():
                            entered.set()
                            release.wait(5)
                        return result

                    patcher = mock.patch.object(conn, 'prepare', slow_prepare)
                else:
                    async def slow_proven(nodes, options, **kwargs):
                        entered.set()
                        await base.asyncio.get_running_loop().run_in_executor(None, release.wait, 5)
                        return await orig(nodes, options, **kwargs)

                    patcher = mock.patch.object(conn, '_proven', slow_proven)

                with patcher, mock.patch.object(base.Session, 'start', record_start):
                    self.ok('start', device=True)
                    self.assertTrue(entered.wait(5))
                    stop_future = self.service.loop.submit(conn.stop())
                    base.time.sleep(0.05)
                    release.set()
                    stop_future.result(5)
                self.assertEqual(started, [])
                self.assertIsNone(conn.session)
                self.assertEqual(self.view()['phase'], 'stopped')

    def test_stop_while_session_start_is_finishing_closes_opened_session(self):
        import threading
        self.ok('add', text=base.link('Mine'))
        entered, release, stopped_calls = threading.Event(), threading.Event(), []
        real_start, real_stop = base.Session.start, base.Session.stop

        def slow_start(session, nodes, options=None):
            entered.set()
            release.wait(5)
            return real_start(session, nodes, options)

        def record_stop(session):
            stopped_calls.append(True)
            return real_stop(session)

        conn = self.service.connection
        with mock.patch.object(base.Session, 'start', slow_start), \
                mock.patch.object(base.Session, 'stop', record_stop):
            self.ok('start', device=True)
            self.assertTrue(entered.wait(5))
            stop_future = self.service.loop.submit(conn.stop())
            base.time.sleep(0.05)
            release.set()
            stop_future.result(5)
        self.assertTrue(stopped_calls)
        self.assertIsNone(conn.session)
        self.assertEqual(self.view()['phase'], 'stopped')


class ReturnTests(base.ReturnTests):
    """After a restart, with the permission: only what is new, the rest is tested there."""

    def setUp(self):
        super().setUp()
        self.helper = Helper(self, 'ready')

    def test_the_whole_computer_comes_back_by_itself(self):
        self.connect(device=True)
        base.until(lambda: self.view()['device'])
        for works in ('ready', 'old'):          # Also right after an update, when nobody can answer a question.
            self.helper.now = works
            self.assertTrue(self.again())
            base.until(self.connected)
            self.assertTrue(self.view()['device'])
            self.assertFalse(self.ok('state')['truth']['partly'])
            self.assertNotIn('noticePartly', self.truths.asked)
            self.assertNotIn('only_browser', self.codes())

    def test_a_helper_that_is_silent_or_too_old_leaves_the_browser_protected(self):
        self.connect(device=True)
        base.until(lambda: self.view()['device'])
        for change in (lambda: setattr(self.helper, 'alive', False), lambda: setattr(self.helper, 'works', False),
                       lambda: setattr(self.helper, 'now', 'other')):
            change()
            self.assertTrue(self.again())
            base.until(self.connected)
            base.until(lambda: self.ok('state')['truth']['partly'])
            base.until(lambda: self.view()['system_proxy'])
            self.assertFalse(self.view()['device'])

    def test_a_card_that_fails_at_the_last_moment_too(self):
        self.connect(device=True)
        base.until(lambda: self.view()['device'])
        start = base.Session.start

        def fail(session, nodes, options=None):
            if getattr(options, 'tun', False):
                raise UnblockError('helper_silent')
            return start(session, nodes, options)

        with mock.patch.object(base.Session, 'start', fail):
            self.assertTrue(self.again((0,)))
            base.until(self.connected)
            base.until(lambda: self.view()['system_proxy'])
        self.assertFalse(self.view()['device'])
        base.until(lambda: self.ok('state')['truth']['partly'])


    def test_a_press_while_the_return_still_tries_is_asked_as_always(self):
        """Also for whoever has never allowed anything: the attempts after a restart go on for some minutes."""
        self.connect(device=True)
        base.until(lambda: self.view()['device'])
        self.helper.now, base.Session.alive, base.Session.answer = 'absent', set(), 'timeout'
        self.assertTrue(self.again((0, 60)))
        base.until(lambda: self.view()['code'] == 'no_working_node')
        self.assertIsNotNone(self.service.returning)
        self.assertTrue(quiet(self.service))
        base.Session.alive = {'One'}
        self.ok('start', device=True)
        self.assertFalse(quiet(self.service))

    def test_a_note_that_somebody_else_has_written_gives_no_permission(self):
        self.connect()
        for note in (dict(action='stay.allow', agree=True), dict(action='stay.forget'), dict(action='undo.step', step='dns'), 'start'):
            self.service.private.set(resume=note, wanted=True)
            self.helper.now = 'absent'
            self.assertTrue(self.again((0,)))
            base.until(self.connected)
            self.assertEqual([item for item in self.helper.log if item != 'look'], [], note)
        self.service.private.set(resume=dict(action='start', only=None, loyal=True, device=True, listen=dict(port=1)))
        self.assertEqual(self.service._noted(), dict(action='start', only=None, loyal=True))

    def test_what_the_return_has_begun_opens_no_window_later_either(self):
        """Its search goes on alone when a server appears, long after the last attempt. An updated program would ask then."""
        self.connect(device=True)
        base.until(lambda: self.view()['device'])
        base.Session.alive, base.Session.answer = set(), 'timeout'
        self.assertTrue(self.again((0,)))
        base.until(lambda: self.view()['code'] == 'no_working_node' and self.service.returning is None)
        self.assertTrue(quiet(self.service))

    def test_disconnect_during_return_helper_check_does_not_fail_or_reconnect(self):
        import threading
        self.connect(device=True)
        base.until(lambda: self.view()['device'])
        self.assertTrue(self.again((0,)))
        # Replace service with fresh state matching restart: wanted=True, resume set.
        entered, release = threading.Event(), threading.Event()
        called = []

        def slow_comes_back(_service):
            entered.set()
            release.wait(10)
            return True

        real_by_itself = base.service.by_itself

        async def watch_by_itself(service, request):
            called.append(request)
            return await real_by_itself(service, request)

        with mock.patch.object(stay, 'comes_back', slow_comes_back), \
                mock.patch.object(base.service, 'by_itself', watch_by_itself):
            future = self.service.loop.submit(self.service._come_back())
            self.assertTrue(entered.wait(10))
            self.ok('stop')
            self.phase('stopped')
            release.set()
            future.result(10)
        self.assertEqual(called, [])
        self.assertEqual(self.view()['phase'], 'stopped')

    def test_manual_connect_during_return_helper_check_sends_no_extra_start(self):
        import threading
        self.connect(device=True)
        base.until(lambda: self.view()['device'])
        self.assertTrue(self.again((0,)))
        entered, release = threading.Event(), threading.Event()
        called = []

        def slow_comes_back(_service):
            entered.set()
            release.wait(10)
            return True

        real_by_itself = base.service.by_itself

        async def watch_by_itself(service, request):
            called.append(request)
            return await real_by_itself(service, request)

        with mock.patch.object(stay, 'comes_back', slow_comes_back), \
                mock.patch.object(base.service, 'by_itself', watch_by_itself):
            future = self.service.loop.submit(self.service._come_back())
            self.assertTrue(entered.wait(10))
            self.ok('start', device=True)
            base.until(self.connected)
            release.set()
            future.result(10)
        self.assertEqual(called, [])

    def test_disconnect_inside_prepare_during_return_does_not_restart(self):
        import threading
        self.connect(device=True)
        base.until(lambda: self.view()['device'])
        self.assertTrue(self.again((0,)))
        entered, release = threading.Event(), threading.Event()
        real_prepare = self.service.connection.prepare

        def slow_prepare(settings, port=None):
            entered.set()
            release.wait(10)
            return real_prepare(settings, port)

        with mock.patch.object(self.service.connection, 'prepare', slow_prepare):
            future = self.service.loop.submit(self.service._come_back())
            self.assertTrue(entered.wait(10))
            self.ok('stop')
            self.phase('stopped')
            release.set()
            future.result(10)
        self.assertFalse(self.service.connection.starting)
        self.assertTrue(self.service.promise.disconnected)
        self.assertEqual(self.view()['phase'], 'stopped')

    def test_corrupted_resume_note_is_safe_in_keep_way(self):
        self.connect()
        self.service.returning = None
        for once, partly in ((False, False), (True, True)):
            self.service.private.set(resume='start', wanted=True)
            self.service.truth.partly = partly
            with mock.patch.object(self.service.connection, 'view', lambda: dict(current=None)):
                self.service._keep_way(dict(once=once, ladder=False, without_server=False, only=None))
            saved = self.service.private.get('resume')
            self.assertIsInstance(saved, dict)
            self.assertEqual(saved['action'], 'start')


for name in [name for name in dir(base.ReturnTests) if name.startswith('test_') and name not in vars(ReturnTests)]:
    setattr(ReturnTests, name, None)


class SearchTests(search.Case):
    def test_a_silent_helper_ends_the_search_at_once(self):
        """Every other way would need the same helper. Then the browser alone is protected, see `Service._come_back`."""
        Helper(self, 'ready')
        self.ok('add', text=base.link('Mine'))
        self.opens.add('Mine')
        tries = []

        def start(session, nodes, options=None):
            tries.append(getattr(options, 'tun', False))
            raise UnblockError('helper_silent')

        with mock.patch.object(base.Session, 'start', start):
            row = self.start(device=True, allow_public=True)
        self.assertEqual((row['state'], row['code'], tries), ('failed', 'helper_silent', [True]))
        self.assertEqual(self.steps()['own'], ('failed', 'helper_silent'))
        self.assertIn(row['code'], stay.FAILED)

    def test_after_a_restart_a_card_that_fails_leaves_the_browser_protected(self):
        self.after_a_restart(dict(action='auto.start'))

    def test_also_when_the_note_names_a_plain_start_and_the_settings_need_a_search(self):
        """The server of the person is gone. `start` begins a search of its own then, and its reply does not say so."""
        self.opens.add('Public')
        self.after_a_restart(dict(action='start', only=None), allow_public=True)

    def after_a_restart(self, resume, **options):
        """The last word of such a search is that no server works. Only its steps know that it was the card."""
        helper, service, start, tries = Helper(self, 'ready'), self.service, base.Session.start, []
        if not options:
            self.ok('add', text=base.link('Mine'))
            self.opens.add('Mine')
        self.ok('save_options', device=True, system_proxy=True, auto=True, **options)
        service.application, service.returns = base.SimpleNamespace(language=lambda: 'en'), (0, 60)
        service.private.set(resume=resume, wanted=True)

        def fail(session, nodes, options=None):
            tries.append(getattr(options, 'tun', False))
            if tries[-1]:
                raise UnblockError('tun_failed')
            return start(session, nodes, options)

        with mock.patch.object(base.Session, 'start', fail):
            service.loop.run(service._come_back(), 60)
        self.phase('connected')
        base.until(lambda: self.view()['system_proxy'])
        self.assertEqual((self.view()['device'], helper.log), (False, ['look']))
        self.assertEqual((tries[0], tries[-1], service.truth.partly), (True, False, True))


class CardTests(base.unittest.TestCase):
    def test_tor_keeps_to_the_browser_where_programs_cannot_be_told_apart(self):
        for sees, level, wanted in ((True, 'tor', True), (False, 'tor', False), (False, 'one', True), (False, 'two', True)):
            with mock.patch.object(stay.elevated, 'sees_programs', lambda: sees), \
                    mock.patch.object(helper, 'state', lambda: dict(state='ready', works=True)), mock.patch.object(helper, 'answers', lambda: True):
                service = base.SimpleNamespace(extra={}, options=lambda: dict(shield=level))
                self.assertEqual(stay.comes_back(service), wanted, (sees, level))

    def test_what_counts_as_a_trouble_of_the_card(self):
        """The browser alone is tried only when that can help. Without a server it would not, and the next attempt may bring both."""
        def asked(code=None, reason=None, reply=(), steps=(), session=None, holding=False, **settings):
            return stay.card_failed(base.SimpleNamespace(
                connection=base.SimpleNamespace(code=code, reason=reason, session=session, holding=holding, settings=settings),
                auto=base.SimpleNamespace(steps=[dict(way=number, state='failed', code=item) for number, item in enumerate(steps)])), dict(reply))

        self.assertTrue(asked('tun_failed'))
        self.assertTrue(asked('tun_failed', session='closed', holding=True))
        self.assertFalse(asked('tun_failed', session='it works'))
        self.assertTrue(asked(reply=dict(ok=False, code='other_vpn')))
        # Tor behind the whole computer, where the system does not tell which program has opened a connection.
        self.assertTrue(asked('tor_failed', 'local_helper_needs_bypass'))
        self.assertTrue(asked('nothing_worked', reply=dict(job='x'), steps=('no_working_node', 'kill_switch_unavailable')))
        self.assertTrue(asked(reply=dict(job='x'), steps=('tun_failed',), session='the sites open as they are', without_server=True))
        self.assertFalse(asked('nothing_worked', steps=('kill_switch_unavailable',)))       # Of an older search.
        for code in ('nothing_worked', 'no_working_node', 'offline', 'no_pair', 'tor_failed', 'auth', None):
            self.assertFalse(asked(code), code)


class CafeTests(cafe.Case):
    """The VPN that turns itself on in an unfamiliar network, with the permission."""

    def setUp(self):
        super().setUp()
        self.helper = Helper(self, 'ready')
        self.own(device=True)
        self.on()

    def test_the_whole_computer_is_protected_and_no_window_opens(self):
        self.go(cafe.CAFE)
        self.phase('connected')
        cafe.until(lambda: self.told('noticeStrange') == 1)
        self.assertTrue(self.view()['device'])
        self.assertTrue(quiet(self.service))        # Also now, when the press itself is long over.
        self.ok('start')
        self.assertFalse(quiet(self.service))

    def test_a_card_that_fails_leaves_the_browser_protected(self):
        start = base.Session.start

        def fail(session, nodes, options=None):
            if getattr(options, 'tun', False):
                raise UnblockError('tun_failed')
            return start(session, nodes, options)

        reload = base.Session.reload

        def change(session, nodes, options, finish=False):
            if options.tun:                     # Also where a session that lets nothing through is there already.
                raise UnblockError('tun_failed')
            return reload(session, nodes, options, finish)

        with mock.patch.object(base.Session, 'start', fail), mock.patch.object(base.Session, 'reload', change):
            for number, wish in enumerate(({}, dict(kill_switch=True)), 1):
                self.ok('save_options', **wish)
                self.go(cafe.CAFE)
                self.phase('connected')
                cafe.until(lambda: self.told('noticeStrangePartly') == number)
                cafe.until(lambda: self.view()['system_proxy'])
                self.assertEqual((self.view()['device'], self.told('noticeStrangeFailed')), (False, 0))
                self.ok('stop')
                self.phase('stopped')
                self.go(cafe.HOME, 'mine')

    def test_disconnect_during_helper_check_in_strange_network_prevents_start(self):
        import threading
        from proxy_workbench.unblock.service import strange as strange_module
        entered, release = threading.Event(), threading.Event()
        called = []

        def slow_comes_back(_service):
            entered.set()
            release.wait(10)
            return True

        real_by_itself = strange_module.by_itself

        async def watch_by_itself(service, request):
            called.append(request)
            return await real_by_itself(service, request)

        with mock.patch.object(stay, 'comes_back', slow_comes_back), \
                mock.patch.object(strange_module, 'by_itself', watch_by_itself):
            self.go(cafe.CAFE)
            self.assertTrue(entered.wait(10))
            self.ok('stop')
            self.phase('stopped')
            release.set()
            cafe.time.sleep(.3)
        self.assertEqual(called, [])
        self.assertEqual(self.view()['phase'], 'stopped')

    def test_disconnect_inside_prepare_in_strange_network_does_not_restart(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        real_prepare = self.service.connection.prepare

        def slow_prepare(settings, port=None):
            entered.set()
            release.wait(10)
            return real_prepare(settings, port)

        with mock.patch.object(self.service.connection, 'prepare', slow_prepare):
            self.go(cafe.CAFE)
            self.assertTrue(entered.wait(10))
            self.ok('stop')
            self.phase('stopped')
            release.set()
            cafe.time.sleep(.3)
        self.assertFalse(self.service.connection.starting)
        self.assertTrue(self.service.promise.disconnected)
        self.assertEqual(self.view()['phase'], 'stopped')


class UndoTests(leave.UndoCase):
    def setUp(self):
        super().setUp()
        self.helper = Helper(self)

    def names(self):
        return [row['step'] for row in self.ok('undo.look')['steps']]

    def test_the_step_is_there_only_with_a_helper_of_this_account(self):
        self.assertEqual(self.names(), list(undo.STEPS))
        self.helper.now = 'other'
        self.assertEqual(self.names(), list(undo.STEPS))
        for state in ('ready', 'old', 'broken'):
            self.helper.now = state
            self.assertEqual(self.names(), [*undo.STEPS, 'helper'])
        row = self.ok('undo.step', step='helper')
        self.assertEqual((row['state'], row['was'], row['code'], self.helper.log), ('done', True, None, ['forget']))
        self.assertEqual(self.names(), list(undo.STEPS))

    def test_who_puts_everything_back_is_not_asked_to_renew_it(self):
        self.service.private.set(stay_renew=True)
        self.assertEqual(self.ok('undo.step', step='connection')['state'], 'done')
        self.assertFalse(stay.renews(self.service))

    def test_no_tick_while_it_is_still_there(self):
        self.helper.now, self.helper.refuse = 'broken', 'device_refused'
        row = self.ok('undo.step', step='helper')
        self.assertEqual((row['state'], row['code']), ('failed', 'device_refused'))

    def test_the_uninstaller_takes_it_away_without_a_data_folder(self):
        """What the uninstaller of Windows runs: `unblock undo --yes`."""
        from proxy_workbench.unblock.terminal import cli
        import contextlib
        import io
        self.helper.now, out = 'ready', io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(['undo', '--yes', '--json', '--data', str(self.data / 'nothing')])
        rows = json.loads(out.getvalue())['steps']
        self.assertEqual((code, rows[-1]['step'], rows[-1]['state'], self.helper.log), (0, 'helper', 'done', ['forget']))

    def test_erase_is_refused_while_the_helper_cannot_be_removed(self):
        quits = []
        host = base.SimpleNamespace(
            layout=leave.desktop_profile.Layout(self.data, self.data / 'cache', self.data / 'logs', 'environment', self.data, ''),
            server=base.SimpleNamespace(server_address=('127.0.0.1', 5)), farewell=None,
            quit=lambda reason: quits.append(reason))
        self.service.application = base.SimpleNamespace(_unblock=base.SimpleNamespace(host=host))
        for state, refuse in (('ready', 'device_busy'), ('broken', 'device_refused')):
            self.helper.now, self.helper.refuse = state, refuse
            with mock.patch.object(undo, 'forget_passwords') as forget:
                self.assertEqual(self.act('undo.erase', agree=True)['code'], refuse)
                forget.assert_not_called()
            self.assertEqual((host.farewell, quits), (None, []))

    def test_cli_undo_stops_before_deleting_when_the_helper_stays_and_prints_commands(self):
        from proxy_workbench.unblock.terminal import cli
        import contextlib
        import io
        self.ok('add', text=base.link('One'))
        (self.data / 'unblock' / 'keep.txt').write_text('keep')
        self.helper.now, self.helper.refuse = 'ready', 'device_busy'
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(helper, 'by_hand', lambda: ['sc.exe delete ProxyWorkbenchHelper']), \
                mock.patch.object(undo, 'forget_passwords') as forget, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(['undo', '--everything', '--yes', '--data', str(self.data)])
        self.assertEqual(code, 1)
        forget.assert_not_called()
        self.assertTrue((self.data / 'unblock' / 'keep.txt').exists())
        self.assertIn('sc.exe delete ProxyWorkbenchHelper', out.getvalue())

    def test_cli_undo_only_helper_exits_zero_only_when_it_is_gone(self):
        from proxy_workbench.unblock.terminal import cli
        import contextlib
        import io
        for state, refuse, expected, calls in (
                ('absent', None, 0, []), ('other', None, 0, []),
                ('ready', None, 0, ['forget']), ('ready', 'device_busy', 1, ['forget'])):
            self.helper.now, self.helper.refuse, self.helper.log = state, refuse, []
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(['undo', '--only', 'helper', '--yes', '--json', '--data', str(self.data / 'nothing')])
            self.assertEqual((code, self.helper.log), (expected, calls), (state, refuse))

    def test_cli_undo_waits_for_job_longer_than_wait_limit(self):
        from proxy_workbench.unblock.service import jobs
        from proxy_workbench.unblock.terminal import cli
        import contextlib
        import io
        import time
        self.ok('add', text=base.link('One'))
        self.helper.now = 'ready'
        real_forget = self.helper.forget

        def slow_forget(cancelled=None, ask=None):
            time.sleep(0.15)
            return real_forget(cancelled, ask)

        out = io.StringIO()
        with mock.patch.object(jobs, 'WAIT', 0.05), \
                mock.patch.object(helper, 'forget', slow_forget), \
                contextlib.redirect_stdout(out):
            code = cli.main(['undo', '--only', 'helper', '--yes', '--json', '--data', str(self.data)])
        self.assertEqual(code, 0)
        parsed = json.loads(out.getvalue())
        self.assertEqual((parsed['ok'], parsed['steps'][0]['step'], parsed['steps'][0]['state']), (True, 'helper', 'done'))


if __name__ == '__main__':
    base.unittest.main()
