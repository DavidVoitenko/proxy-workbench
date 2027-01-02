"""The lasting helper: what it lets in, how it comes and goes, and that the question stays for everybody else.

Nothing here has administrator's rights and nothing is installed in the system. A small stand-in for launchd and systemd
listens on a socket in a folder of the test and starts one process for each connection, as they do.
packaging/native_checks/stay_allowed.py does the same with the real systems on disposable machines.
"""
from __future__ import annotations

from contextlib import suppress
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import plistlib
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import elevated, elevated_helper as helper, elevated_host as host
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.connection import test_unblock_elevated as here
from tests.unblock.connection import test_unblock_runtime as fake
from tests.unblock.connection.test_unblock_runtime import node

POSIX = os.name == 'posix'

#: The helper of the tests: this account plays the administrator, and folders of the test play those of the system.
PLACE = '''
from proxy_workbench.unblock.connection import elevated_helper as helper

home = folder

class Place(helper.Unix):
    root = os.getuid()
    folder = home / 'system' / 'helper'
    socket = home / 'door'
    unit = home / 'system' / 'unit'
    places = (unit,)
    def _parent(self):
        return self.folder.parent
    def listening(self):
        return self.unit.exists()
    def session_folder(self):
        if (home / 'fault').exists():
            raise ZeroDivisionError('a text that could quote a node')
        return home / 'administrator' / host.FOLDER
    def problem(self):
        return None
    def user(self):
        found = home / 'user'
        return found.read_text() if found.exists() else super().user()
    def fill(self, fresh):
        (fresh / 'program').write_text((home / 'next').read_text() if (home / 'next').exists() else '#!/bin/sh\\nexit 0\\n')
        (fresh / 'program').chmod(0o755)
        return [str(self.folder / 'program')]
    def register(self, owner, words):
        (home / 'registered').write_text(json.dumps([owner, words]))
        if (home / 'refuse').exists():
            raise host.UnblockError('helper_not_registered')
        self.unit.write_text(owner)
    def unregister(self):
        self.unit.unlink(missing_ok=True)

def closed(path, root=0):
    return not any(info.st_mode & 0o022 for info in (os.lstat(path), os.lstat(os.path.dirname(path))))
helper.closed = closed
helper.place = Place
'''


def script(tail):
    """The administrator's process of the other tests with another last word."""
    head, found, rest = here.HOST.partition('code = host.main(sys.argv[1:], Host())\n')
    assert found
    return head.replace('host._PINS = ', PLACE + '\nhost._PINS = ') + tail + rest


def serve(generation):
    """The installed copy: a program of the generation that its record names, whatever the application is by now."""
    return script(f'helper.GENERATION = {int(generation)}\ncode = helper.main(sys.argv[1:], Host())\n')


@unittest.skipUnless(POSIX, 'launchd and systemd')
class HelperCase(here.DeviceCase):
    def setUp(self):
        super().setUp()
        (self.folder / 'system').mkdir(mode=0o755)
        scope = dict(os=os, json=json, host=host, folder=self.folder)
        before = helper.closed, helper.place
        exec(PLACE, scope)                          # The same helper on the side of the application.
        self.addCleanup(lambda: setattr(helper, 'closed', before[0]) or setattr(helper, 'place', before[1]))
        self.here = scope['Place']()
        self.enterContext(mock.patch.object(elevated, 'administrator', lambda: False))
        self.enterContext(mock.patch.object(elevated, 'available', lambda: dict(platform=elevated.PLATFORM, how='pkexec')))
        pins = {(self.binary.stat().st_size, self.digest)}
        self.enterContext(mock.patch.object(host, 'pins', lambda: pins))
        self.started, self.door = [], None
        self.system()

    def command(self, *rest):
        self.words = rest
        text = script(f'helper.GENERATION = {helper.GENERATION}\n'
                      'code = helper.main(sys.argv[1:], Host()) if sys.argv[1] in helper.WORDS else host.main(sys.argv[1:], Host())\n')
        return [sys.executable, '-c', text, str(here.ROOT), str(self.folder), *rest]

    def system(self):
        """launchd or systemd: one process for each connection, with the connection as its first file."""
        self.door = socket.socket(socket.AF_UNIX)
        self.door.bind(str(self.folder / 'door'))
        self.door.listen(8)
        self.addCleanup(self.door.close)
        self.addCleanup(lambda: [child.wait(20) for child in self.started])
        threading.Thread(target=self._accept, args=(self.door,), daemon=True).start()

    def _accept(self, door):
        while True:
            try:
                sock, _ = door.accept()
            except OSError:
                return
            with sock:
                if not (self.folder / 'system' / 'unit').exists():
                    continue
                record = self.here.record() or dict(generation=helper.GENERATION)
                self.started.append(subprocess.Popen(
                    [sys.executable, '-c', serve(record['generation']), str(here.ROOT), str(self.folder), 'helper'], stdin=sock,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))

    def ask(self, command, how):
        self.questions += 1
        self.assertEqual(how, 'pkexec')
        return elevated.Question('direct', command)

    def allow(self):
        helper.allow(ask=self.ask)

    def record(self, **changes):
        path = self.here.folder / helper.RECORD
        path.write_text(json.dumps(dict(json.loads(path.read_text()), **changes)))

    def nothing(self):
        self.assertFalse(self.here.exists())
        self.assertEqual(list((self.folder / 'system').iterdir()), [])


class SessionTests(HelperCase):
    def test_after_one_question_the_whole_computer_needs_none(self):
        self.health(tun='up', a=1)
        self.assertEqual(helper.state(), dict(state='absent', works=False))
        self.allow()
        self.assertEqual((helper.state()['state'], self.questions), ('ready', 1))
        for _ in range(2):
            session = self.session()
            state = session.start([node('a')], profile.Options(tun=True))
            self.assertEqual((state['state'], state['device'], fake.request(state['port'])), ('on', 'on', 'a'))
            self.assertIs(session._device._question, elevated._Allowed)
            session.stop()
            self.wait(lambda: not self.left())
        self.assertEqual(self.questions, 1)
        self.assertEqual(self.wall()[-1][0], 'clear')

    def test_killed_helper_is_cleaned_up_like_every_session(self):
        self.health(tun='up', a=1)
        self.allow()
        session = self.session(kill_switch=True)
        session.start([node('a')], profile.Options(tun=True))
        os.kill(self.number('process'), signal.SIGKILL)
        self.wait(lambda: session.state()['state'] == 'off', 20)
        self.assertEqual(session.state()['code'], 'device_lost')
        self.wait(lambda: not self.left())

    def test_changed_core_does_not_run(self):
        self.allow()
        self.binary.write_bytes(self.binary.read_bytes()[:-1] + b'#')
        self.fails('binary_mismatch', self.device().__enter__)
        self.assertEqual(self.calls(), [])
        self.wait(lambda: not self.left())

    def test_a_helper_that_does_not_answer_leaves_the_question(self):
        self.health(tun='up', a=1)
        self.allow()
        self.door.close()                       # The system does not listen any more.
        self.wait(lambda: self._dead())
        session = self.session()
        self.assertEqual(session.start([node('a')], profile.Options(tun=True))['state'], 'on')
        self.assertEqual(self.questions, 2)

    def _dead(self):
        with socket.socket(socket.AF_UNIX) as probe:
            return probe.connect_ex(str(self.folder / 'door')) != 0

    def test_nobody_in_front_of_the_computer_sees_a_window(self):
        for prepare in (lambda: None, lambda: (self.allow(), self.record(contract='0' * 64)), self.door.close):
            prepare()
            asked, device = self.questions, self.device()
            device.quiet = True
            self.fails('helper_silent', device.__enter__)
            self.assertEqual(self.questions, asked)

    def test_an_update_of_the_program_asks_once(self):
        self.allow()
        self.record(version='1.0.0')
        self.assertEqual(helper.state(), dict(state='old', works=True))
        device = self.device()                  # Alone, the old one still works, because it understands everything.
        device.quiet = True
        device.__enter__()
        device.close()
        self.assertEqual(self.questions, 1)
        for _ in range(2):
            device = self.device()
            device.__enter__()
            self.assertEqual((self.questions, helper.state()['state']), (2, 'ready'))
            device.close()

    def test_a_refused_renewal_is_a_refusal(self):
        self.allow()
        self.record(version='1.0.0')
        self.ask = lambda command, how: SimpleNamespace(passed=False, poll=lambda: 'device_refused', cancel=int, finish=int)
        self.fails('device_refused', self.device().__enter__)
        self.assertEqual(helper.state()['state'], 'old')

    def test_who_said_no_is_asked_as_before(self):
        self.health(tun='up', a=1)
        for _ in range(2):
            session = self.session()
            session.start([node('a')], profile.Options(tun=True))
            session.stop()
        self.assertEqual((self.questions, self.started, helper.state()['state']), (2, [], 'absent'))
        self.nothing()


class DoorTests(HelperCase):
    """Who may speak, and what may be said."""

    def speak(self, *messages):
        """The exit code of the helper and what it has answered."""
        channel, heard = self.here.knock(), []
        try:
            for message in messages:
                channel.send(message)
            with suppress(EOFError):
                while True:
                    heard.append(channel.receive(60))
        except EOFError:
            pass
        finally:
            channel.close()
        return self.started[-1].wait(60), heard

    def test_only_three_words_open_it(self):
        self.allow()
        word = host.PROTOCOL
        for message in (dict(helper=word, do='stay'), dict(helper=word, do='install'), dict(helper=word), dict(do='session'),
                        dict(helper='0', do='session'), dict(helper=word, do='session', path='/etc/passwd'),
                        dict(helper=word, do=['session']), dict(token='x' * 64), dict(op='start'), b'core'):
            with self.subTest(message=message):
                self.assertEqual(self.speak(message), (3, []))
        self.assertEqual(self.speak(dict(helper=word, do='look')), (0, [dict(open=word, contract=helper.contract())]))
        self.assertFalse(self.place.exists())

    def test_silence_ends_it(self):
        self.allow()
        sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        sock.connect(str(self.folder / 'door'))
        self.wait(lambda: len(self.started) == 2)
        sock.shutdown(socket.SHUT_WR)
        self.assertEqual(self.started[-1].wait(60), 6)

    def test_half_a_message_does_not_hold_it_longer(self):
        self.allow()
        with mock.patch.dict(os.environ), socket.socket(socket.AF_UNIX) as sock:
            sock.connect(str(self.folder / 'door'))
            sock.sendall(b'\0\0\0\x40{"helper"')     # The rest of these 64 bytes never comes.
            self.wait(lambda: len(self.started) == 2)
            self.assertEqual(self.started[-1].wait(60), 6)

    def test_half_a_core_does_not_hold_the_place_for_ever(self):
        (self.folder / 'hand').write_text('1')
        self.allow()
        channel = self.here.knock()
        self.addCleanup(channel.close)
        channel.send(dict(helper=host.PROTOCOL, do='session'))
        self.assertEqual(channel.receive(60), dict(open=host.PROTOCOL))
        channel.send(dict(size=self.binary.stat().st_size))
        os.write(channel._connection.fileno(), b'\0\0\x40\0core')
        self.assertEqual(self.started[-1].wait(60), 4)
        self.wait(lambda: not self.left())

    def test_who_has_connected_before_gets_nothing_after_the_permission_is_gone(self):
        """Any program of the account could wait with an open connection for the moment after "Ask me every time again"."""
        self.allow()
        early = self.here.knock()
        self.addCleanup(early.close)
        self.wait(lambda: len(self.started) == 2 and (self.folder / 'process').exists() and self.number('process') == self.started[1].pid)
        helper.forget(ask=self.ask)
        early.send(dict(helper=host.PROTOCOL, do='session'))
        self.assertEqual(early.receive(60), dict(fatal='not_allowed'))
        self.assertEqual(self.started[1].wait(60), 4)
        self.wait(lambda: not self.left())
        self.assertFalse(self.place.exists())

    def test_no_session_begins_while_the_files_go(self):
        self.allow()
        with self.here.reserved():
            self.assertFalse(self.here.idle())
            self.fails('device_busy', self.here.reserved().__enter__)
            device = self.device()
            self.fails('device_busy', device.__enter__)
        self.assertTrue(self.here.idle())
        self.assertFalse(self.place.exists())       # And nothing of the lock stays.

    def test_a_fault_of_the_helper_itself_is_written_down_and_a_refusal_is_not(self):
        self.allow()
        log = self.here.folder / helper.LOG
        self.assertEqual(self.speak(dict(helper=host.PROTOCOL, do='wrong'))[0], 3)
        with self.here.reserved():
            self.assertEqual(self.speak(dict(helper=host.PROTOCOL, do='session')), (4, [dict(fatal='device_busy')]))
        self.assertFalse(log.exists())
        (self.folder / 'fault').touch()
        code, heard = self.speak(dict(helper=host.PROTOCOL, do='leave'))
        self.assertEqual((heard, code > 0), ([], True))
        line = log.read_text()
        self.assertRegex(line, r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \S+ ZeroDivisionError \S+:\d+\n$')
        self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o644)
        (self.folder / 'fault').unlink()
        self.assertEqual(self.speak(dict(helper=host.PROTOCOL, do='look'))[0], 0)       # And its folder is still a sound one.
        log.write_text('x' * 70000)
        self.here.complain('tun_failed')
        self.assertRegex(log.read_text(), r'^\d{4}\S+ \S+ \S+ tun_failed\n$')
        self.here.folder.chmod(0o777)               # Somebody else could put a link there.
        self.here.complain('again')
        self.here.folder.chmod(0o755)
        self.assertNotIn('again', log.read_text())

    def test_another_account_is_refused_by_its_number(self):
        self.allow()
        self.record(owner=str(os.getuid() + 1))
        self.assertEqual(helper.state(), dict(state='other', works=False))
        self.assertEqual(self.speak(dict(helper=host.PROTOCOL, do='session')), (3, []))
        device = self.device()                  # And the application of that account asks as before.
        device.__enter__()
        self.assertEqual(self.questions, 2)

    def test_a_helper_of_a_changed_folder_does_not_work(self):
        self.allow()
        for path, mode in ((self.here.folder / 'program', 0o775), (self.here.folder, 0o777), (self.here.folder / helper.RECORD, 0o666)):
            before = stat.S_IMODE(path.stat().st_mode)
            path.chmod(mode)
            self.assertEqual(self.speak(dict(helper=host.PROTOCOL, do='session')), (3, []), path)
            path.chmod(before)
        self.assertEqual(self.speak(dict(helper=host.PROTOCOL, do='look'))[0], 0)

    def test_it_is_called_ready_only_after_it_has_answered(self):
        self.allow()
        self.assertEqual(helper.state(), dict(state='ready', works=True))
        helper._heard[:] = None, None, 0.0          # Another start of the application: everything is in its place, and nobody knows more.
        self.assertEqual(helper.state(), dict(state='unsure', works=True))
        self.door.close()
        self.wait(lambda: SessionTests._dead(self))
        self.assertFalse(helper.answers())
        self.assertEqual(helper.state(), dict(state='silent', works=True))
        device = self.device()                      # The question stays, and the helper is called ready by nobody.
        device.__enter__()
        device.close()
        self.assertEqual((helper.state()['state'], self.questions), ('silent', 2))
        (self.folder / 'door').unlink()
        self.system()
        self.assertTrue(helper.answers())
        self.assertEqual(helper.state()['state'], 'ready')

    def test_nobody_else_can_play_the_helper(self):
        self.allow()
        with mock.patch.object(type(self.here), 'root', os.getuid() + 1):
            self.assertIsNone(self.here.record())   # Its record is not one of the administrator either.
            self.fails('helper_silent', self.here.knock)

    def test_requests_of_a_session_are_the_same_short_list(self):
        self.health(tun='up', a=1)
        self.allow()
        device = self.device()
        device.__enter__()
        for word in ('stay', 'leave', 'look', 'shell', 'install', 'helper'):
            self.fails('invalid_request', device.request, word, path='/tmp/x')
        core = device.core()
        self.fails('not_allowed', device.request, 'call', run=core._run, method='PUT', path='/configs?force=true',
                   body=dict(path='/etc/passwd'))


class ComingAndGoingTests(HelperCase):
    def test_the_account_takes_it_away_without_a_question(self):
        self.allow()
        helper.forget(ask=self.ask)
        self.assertEqual(self.questions, 1)
        self.nothing()
        helper.forget(ask=self.ask)             # Nothing to do is no question either.
        self.assertEqual(self.questions, 1)

    def test_a_broken_or_foreign_one_goes_with_a_question(self):
        for change in (lambda: (self.folder / 'system' / 'unit').unlink(),
                       lambda: self.record(owner=str(os.getuid() + 1)),
                       lambda: (self.here.folder / helper.RECORD).write_text('{')):
            self.allow()
            change()
            asked = self.questions
            helper.forget(ask=self.ask)
            self.assertEqual(self.questions, asked + 1)
            self.nothing()

    def test_it_does_not_go_under_a_running_session(self):
        self.allow()
        device = self.device()
        device.__enter__()
        self.fails('device_busy', helper.forget, ask=self.ask)
        self.fails('device_busy', helper.allow, ask=self.ask)
        self.assertEqual(helper.state()['state'], 'ready')
        self.assertFalse(device.lost)
        device.close()
        helper.forget(ask=self.ask)
        self.nothing()

    def test_it_can_be_allowed_while_the_whole_computer_is_connected(self):
        """The page offers it right after the first use, and then the session of that question still runs."""
        self.health(tun='up', a=1)
        session = self.session()
        session.start([node('a')], profile.Options(tun=True))
        self.allow()
        self.assertEqual((helper.state()['state'], session.state()['state'], self.questions), ('ready', 'on', 2))
        self.fails('device_busy', helper.forget, ask=self.ask)      # A session of its own could run from these files.
        session.stop()
        self.wait(lambda: not self.left())
        session = self.session()
        self.assertEqual(session.start([node('a')], profile.Options(tun=True))['state'], 'on')
        self.assertEqual(self.questions, 2)

    def test_a_copy_that_does_not_start_changes_nothing(self):
        (self.folder / 'next').write_text('#!/bin/sh\nexit 9\n')
        self.assertEqual(self.fails('helper_does_not_start', self.allow).detail, 'exit 9')
        self.nothing()
        (self.folder / 'next').unlink()
        self.allow()
        before = (self.here.folder / 'program').stat().st_ino
        (self.folder / 'next').write_text('#!/bin/sh\nexit 9\n')
        self.fails('helper_does_not_start', self.allow)
        self.assertEqual((before, helper.state()['state']), ((self.here.folder / 'program').stat().st_ino, 'ready'))

    def test_a_system_that_refuses_leaves_nothing(self):
        (self.folder / 'refuse').touch()
        self.fails('helper_not_registered', self.allow)
        self.nothing()

    def test_failed_register_during_active_one_off_session_leaves_nothing(self):
        """When installing beside an active one-off session, rollback must not fail on `reserved()` with `device_busy`."""
        (self.folder / 'refuse').touch()
        with self.here.reserved():
            self.fails('helper_not_registered', self.allow)
        self.nothing()
        self.assertEqual(helper.state()['state'], 'absent')

    def test_leftovers_skips_live_locked_staging_directory(self):
        dead = self.folder / 'system' / '.helper-new-dead'
        live = self.folder / 'system' / '.helper-new-live'
        dead.mkdir()
        (dead / 'x').touch()
        live.mkdir()
        (live / 'x').touch()
        with self.here._hold_staging(live):
            self.here._leftovers()
            self.assertFalse(dead.exists())
            self.assertTrue(live.exists())
        self.here._leftovers()
        self.assertFalse(live.exists())

    def test_leftovers_of_a_killed_attempt_go_with_the_next(self):
        rest = self.folder / 'system' / '.helper-00'
        rest.mkdir()
        (rest / 'x').touch()
        self.allow()
        self.assertFalse(rest.exists())

    def test_the_record_holds_no_secret(self):
        import re
        self.allow()
        found = json.loads((self.here.folder / helper.RECORD).read_text())
        install = found.pop('install')
        self.assertRegex(install, r'^[0-9a-f]{32}$')
        self.assertEqual(found, dict(owner=str(os.getuid()), version=helper.PRODUCT_VERSION, contract=helper.contract(),
                                     generation=str(helper.GENERATION)))
        owner, words = json.loads((self.folder / 'registered').read_text())
        self.assertEqual((owner, words), (str(os.getuid()), [str(self.here.folder / 'program')]))

    def test_the_question_for_installing_is_not_the_one_for_a_session(self):
        self.allow()
        self.assertEqual((self.words[0], len(self.words)), ('stay', 5))
        texts = {elevated._reason(words) for words in (['device', '1', '/x', '501', 'a'], ['device', 'stay', '1'], ['device', 'leave', '1'])}
        self.assertEqual(len(texts), 3)


class GenerationTests(HelperCase):
    """A helper with a fault that a later program knows about. Two programs: that one installs it, this one comes later."""

    def older(self):
        """What a program of the generation before has installed. It serves the account as it always did."""
        generation = helper.GENERATION
        with mock.patch.object(helper, 'GENERATION', generation - 1):
            self.allow()
            self.assertEqual(helper.state(), dict(state='ready', works=True))
        self.assertEqual(json.loads((self.here.folder / helper.RECORD).read_text())['generation'], str(generation - 1))

    def test_nothing_of_it_is_used_any_more(self):
        self.older()
        self.assertEqual((helper.state(), helper.outdated()), (dict(state='old', works=False), True))
        self.assertFalse(helper.answers())
        device = self.device()
        device.quiet = True
        self.fails('helper_silent', device.__enter__)
        self.assertEqual(self.questions, 1)
        self.assertFalse(self.place.exists())

    def test_the_repaired_program_sends_it_away_at_once_and_without_a_question(self):
        self.older()
        self.assertTrue(helper.retire())
        self.assertEqual(self.questions, 1)
        self.nothing()
        self.assertFalse(helper.retire())
        device = self.device()                      # Absent helper never auto-reinstalls without explicit consent.
        device.__enter__()
        device.close()
        self.assertEqual((self.questions, helper.state()['state'], helper.outdated()), (2, 'absent', False))
        self.allow()                                # Explicit consent brings the permission back.
        self.assertEqual((self.questions, helper.state()['state'], helper.outdated()), (3, 'ready', False))
        self.assertFalse(helper.retire())           # Of the same generation.
        self.assertEqual(helper.state()['state'], 'ready')

    def test_a_session_after_a_question_takes_away_that_of_any_account(self):
        self.older()
        self.record(owner=str(os.getuid() + 1))
        self.assertEqual(helper.state(), dict(state='other', works=False))
        self.assertFalse(helper.retire())
        device = self.device()
        device.__enter__()
        self.nothing()
        device.close()
        self.allow()                                # One without a known fault stays, whoever has allowed it.
        self.record(owner=str(os.getuid() + 1))
        device = self.device()
        device.__enter__()
        device.close()
        self.assertEqual(helper.state()['state'], 'other')

    def test_legacy_three_field_records_from_earlier_revisions_are_retired(self):
        """Exact 3-field record & contract shapes emitted by revisions 63f4f146d and 64d466eff."""
        base_contract = [host.PROTOCOL, list(host.PARTS), sorted(host.pins()),
                         sorted(profile.Options.__dataclass_fields__), sorted(host.limits.OPTIONS)]
        revisions = (
            ('63f4f146d', hashlib.sha256(json.dumps([1, *base_contract]).encode()).hexdigest()),
            ('64d466eff', hashlib.sha256(json.dumps(base_contract).encode()).hexdigest()),
        )
        for rev, legacy_contract in revisions:
            with self.subTest(revision=rev):
                self.allow()
                legacy_raw = json.dumps(dict(owner=str(os.getuid()), version='4.8.0', contract=legacy_contract)).encode()
                (self.here.folder / helper.RECORD).write_bytes(legacy_raw)
                helper._heard[:] = None, None, 0.0
                self.assertEqual(helper.state(), dict(state='old', works=False))
                self.assertTrue(helper.outdated())
                self.assertTrue(helper.outdated_mine())
                device = self.device()
                device.quiet = True
                self.fails('helper_silent', device.__enter__)
                self.assertTrue(helper.retire())
                self.nothing()
        # Another account's legacy record is cleared by `clear_away()` after the next elevated session.
        self.allow()
        other_legacy = json.dumps(dict(owner=str(os.getuid() + 1), version='4.8.0', contract=revisions[0][1])).encode()
        (self.here.folder / helper.RECORD).write_bytes(other_legacy)
        self.assertTrue(helper.outdated())
        self.assertFalse(helper.outdated_mine())
        helper.clear_away(self.here)
        self.nothing()

    def test_stale_connection_cannot_use_or_remove_reinstalled_same_version(self):
        self.allow()
        first_record = self.here.record()
        self.assertIn('install', first_record)
        self.here.remove()
        self.allow()
        second_record = self.here.record()
        self.assertNotEqual(first_record['install'], second_record['install'])
        # A stale LEAVE request bound to the first install ID must be refused under the lock.
        self.fails('not_allowed', self.here.remove, expected=first_record)
        self.assertEqual(helper.state()['state'], 'ready')
        # `_talk` refuses SESSION for a legacy 3-field record directly.
        legacy_raw = json.dumps(dict(owner=str(os.getuid()), version='4.8.0', contract=helper.contract())).encode()
        (self.here.folder / helper.RECORD).write_bytes(legacy_raw)
        fake_channel = mock.Mock()
        fake_channel.receive.return_value = dict(helper=helper.GREETING, do=helper.SESSION)
        with mock.patch.object(self.here, 'arrived', lambda *_: fake_channel):
            self.assertEqual(helper._talk(mock.Mock(), self.here), 3)
        fake_channel.send.assert_called_once_with(dict(fatal='not_allowed'))

    def test_unfinished_install_is_busy_and_blocks_removal(self):
        import threading
        from proxy_workbench.desktop import profile as desktop_profile, removal
        from proxy_workbench.unblock.service import undo
        entered, release = threading.Event(), threading.Event()
        real_rename = self.here._rename

        def paused_rename(fresh):
            entered.set()
            release.wait(10)
            return real_rename(fresh)

        layout = desktop_profile.Layout(self.folder / 'data', self.folder / 'cache', self.folder / 'logs',
                                        'environment', self.folder / 'data', '')
        layout.data.mkdir(exist_ok=True)
        with mock.patch.object(self.here, '_rename', paused_rename):
            installer = threading.Thread(target=self.here.install, args=(str(os.getuid()),))
            installer.start()
            self.assertTrue(entered.wait(10))
            try:
                self.assertTrue(self.here.installing())
                self.assertTrue(helper.busy())
                self.assertNotEqual(helper.state()['state'], 'absent')
                self.fails('device_busy', helper.forget, ask=self.ask)
                self.assertEqual(undo._helper_now(), ('on', 'device_busy'))
                erased = removal.Farewell(layout).erase()
                self.assertEqual((erased['done'], erased['code']), (False, 'helper_left'))
                self.assertTrue(self.here.exists())
            finally:
                release.set()
                installer.join(10)
        self.assertFalse(self.here.installing())
        self.assertFalse(helper.busy())
        self.assertEqual(helper.state()['state'], 'unsure')

    def test_orphan_staging_directory_is_not_busy_and_can_be_removed(self):
        """An unlocked `.helper-new-*` left by a killed installer must not block forget(), undo, or Farewell.erase()."""
        from proxy_workbench.desktop import profile as desktop_profile, removal
        from proxy_workbench.unblock.service import undo
        orphan = self.folder / 'system' / '.helper-new-stale'
        orphan.mkdir()
        (orphan / 'partial').touch()
        self.assertFalse(self.here.installing())
        self.assertFalse(helper.busy())
        self.assertEqual(helper.state()['state'], 'broken')
        helper.forget(ask=self.ask)
        self.assertFalse(orphan.exists())
        self.assertEqual(helper.state()['state'], 'absent')
        self.assertFalse(helper.busy())
        self.assertEqual(undo._helper_now(), ('off', None))
        layout = desktop_profile.Layout(self.folder / 'data', self.folder / 'cache', self.folder / 'logs',
                                        'environment', self.folder / 'data', '')
        layout.data.mkdir(exist_ok=True)
        erased = removal.Farewell(layout).erase()
        self.assertTrue(erased['done'], erased)
        # Same orphan must still not block a fresh install while an active one-off session holds `reserved()`.
        orphan.mkdir()
        with self.here.reserved():
            self.allow()
        self.assertFalse(orphan.exists())
        self.assertEqual(helper.state()['state'], 'ready')

    def test_external_lock_on_helper_folder_cannot_block_removal_and_parallel_probes_stay_false(self):
        """An external LOCK_SH on the public 0o755 helper/staging folder must not block forget/remove/install/clear_away/erase."""
        import fcntl
        from proxy_workbench.desktop import profile as desktop_profile, removal
        from proxy_workbench.unblock.service import undo

        self.allow()
        lock_dir = self.here.folder / helper.TEMP
        self.assertTrue(lock_dir.is_dir())
        self.assertEqual(stat.S_IMODE(lock_dir.stat().st_mode), 0o700)

        # Simulate another unprivileged user holding LOCK_SH on the 0o755 helper folder and staging dir.
        orphan = self.folder / 'system' / '.helper-new-foreign'
        orphan.mkdir(mode=0o755)
        fds = []
        try:
            for target in (self.here.folder, orphan):
                fd = os.open(target, os.O_RDONLY | os.O_DIRECTORY)
                fcntl.flock(fd, fcntl.LOCK_SH)
                fds.append(fd)

            self.assertFalse(self.here.installing())
            self.assertFalse(helper.busy())

            # Parallel installing() probes must never conflict with each other.
            false_positives = []

            def probe():
                for _ in range(500):
                    if self.here.installing():
                        false_positives.append(True)

            threads = [threading.Thread(target=probe) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(10)
            self.assertEqual(false_positives, [])

            # Reinstall, clear_away, forget, undo, and Farewell.erase all succeed under external LOCK_SH.
            self.allow()
            self.assertEqual(helper.state()['state'], 'ready')

            self.record(generation=str(helper.GENERATION - 1))
            helper.clear_away(self.here)
            self.assertEqual(helper.state()['state'], 'absent')
            self.assertFalse(orphan.exists())

            # Reinstall and test forget() / undo / Farewell.erase() under external LOCK_SH on both helper and orphan.
            self.allow()
            self.assertEqual(helper.state()['state'], 'ready')
            orphan.mkdir(mode=0o755)
            fd_helper = os.open(self.here.folder, os.O_RDONLY | os.O_DIRECTORY)
            fcntl.flock(fd_helper, fcntl.LOCK_SH)
            fds.append(fd_helper)
            fd_orphan = os.open(orphan, os.O_RDONLY | os.O_DIRECTORY)
            fcntl.flock(fd_orphan, fcntl.LOCK_SH)
            fds.append(fd_orphan)

            helper.forget(ask=self.ask)
            self.assertEqual(helper.state()['state'], 'absent')
            self.assertFalse(orphan.exists())
            self.assertEqual(undo._helper_now(), ('off', None))

            layout = desktop_profile.Layout(self.folder / 'data', self.folder / 'cache', self.folder / 'logs',
                                            'environment', self.folder / 'data', '')
            layout.data.mkdir(exist_ok=True)
            erased = removal.Farewell(layout).erase()
            self.assertTrue(erased['done'], erased)
        finally:
            for fd in fds:
                os.close(fd)

    def test_failed_hold_staging_cleans_up_empty_staging_directory(self):
        from contextlib import contextmanager

        @contextmanager
        def busy(_fresh):
            raise UnblockError('device_busy')
            yield

        with mock.patch.object(self.here, '_hold_staging', busy):
            self.fails('device_busy', self.here.install, str(os.getuid()))
        self.assertEqual(list((self.folder / 'system').glob('.helper-new-*')), [])

    def test_silent_outdated_helper_retires_quickly_without_holding_lock(self):
        self.older()
        self.door.close()
        self.wait(lambda: SessionTests._dead(self))
        started = time.monotonic()
        self.assertFalse(helper.retire())
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertFalse(helper.retire_busy())
        self.assertFalse(helper.busy())
        self.assertEqual(helper.state()['state'], 'old')

    def test_incompatible_contract_answer_never_marks_ready(self):
        self.allow()
        helper._heard[:] = None, None, 0.0
        fake_channel = mock.Mock()
        fake_channel.receive.return_value = dict(open=host.PROTOCOL, contract='f' * 64)
        with mock.patch.object(helper, 'call', lambda *_: fake_channel):
            self.assertFalse(helper.answers())
        self.assertEqual(helper.state()['state'], 'silent')
        # A `not_allowed` refusal from a previously-ready helper clears readiness as well.
        helper._note(True)
        self.assertEqual(helper.state()['state'], 'ready')
        with mock.patch.object(helper, 'call', side_effect=UnblockError('not_allowed')):
            with self.assertRaises(UnblockError):
                helper.session()
        self.assertEqual(helper.state()['state'], 'silent')

    def test_intermediate_generation_two_build_is_retired_and_retries_after_busy(self):
        """An intermediate build with 4-field generation='2' (same format as ae3c75150) is rejected and retired once idle."""
        self.allow()
        raw = json.dumps(dict(owner=str(os.getuid()), version='4.8.0', contract=helper.contract(), generation='2')).encode()
        (self.here.folder / helper.RECORD).write_bytes(raw)
        helper._heard[:] = None, None, 0.0
        self.assertEqual(helper.state(), dict(state='old', works=False))
        self.assertTrue(helper.outdated())
        self.assertTrue(helper.outdated_mine())
        device = self.device()
        device.quiet = True
        self.fails('helper_silent', device.__enter__)
        with self.here.reserved():
            self.assertFalse(helper.retire())
            self.assertTrue(helper.outdated_mine())
        self.assertTrue(helper.retire())
        self.nothing()

    def test_an_older_program_does_not_replace_a_newer_one(self):
        self.allow()
        self.record(generation=str(helper.GENERATION + 1), contract='0' * 64, version='9.0.0')
        self.assertEqual(helper.state(), dict(state='newer', works=False))
        asked = self.questions
        self.fails('helper_newer', self.allow)
        self.fails('helper_newer', self.here.install, str(os.getuid()))
        self.assertEqual(self.questions, asked)
        device = self.device()                      # The question of this session installs nothing.
        device.__enter__()
        device.close()
        self.assertEqual((helper.state()['state'], self.questions), ('newer', asked + 1))
        helper.forget(ask=self.ask)                 # The way back: first the permission goes, then it can be given anew.
        self.nothing()
        self.assertEqual(self.questions, asked + 1)


class FileTests(unittest.TestCase):
    @unittest.skipUnless(POSIX, 'owners and modes')
    def test_a_place_that_others_can_change_is_not_closed(self):
        rows = {}

        def look(path):
            return rows.get(str(path), SimpleNamespace(st_uid=0, st_gid=0, st_mode=stat.S_IFDIR | 0o755))

        with mock.patch.object(helper.os, 'lstat', look), mock.patch.object(helper.os.path, 'realpath', str):
            self.assertTrue(helper.closed('/opt/a/b'))
            for path in ('/opt/a/b', '/opt/a', '/opt', '/'):
                for uid, gid, mode, expected in ((501, 0, 0o755, False), (0, 0, 0o757, False), (0, 80, 0o775, False),
                                                 (0, 0, 0o775, False), (0, 0, 0o1777, False), (0, 80, 0o755, True)):
                    rows = {path: SimpleNamespace(st_uid=uid, st_gid=gid, st_mode=stat.S_IFDIR | mode)}
                    self.assertEqual(helper.closed('/opt/a/b'), expected, (path, uid, gid, oct(mode)))

    @unittest.skipUnless(POSIX, 'links')
    def test_a_copy_holds_only_what_lies_in_the_tree(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            source, outside = Path(folder, 'App.app'), Path(folder, 'App.py')
            Path(folder, 'secret').write_text('only for the administrator')
            outside.symlink_to('secret')            # Also as the very thing that is copied.
            with self.assertRaises(UnblockError):
                helper._copy(outside, Path(folder, 'copy-of-a-link'), asker=os.getuid())
            (source / 'a/b').mkdir(parents=True)
            (source / 'a/program').write_text('x')
            (source / 'a/program').chmod(0o777)
            (source / 'a/b/data').write_text('y')
            (source / 'a/b/data').chmod(0o666)
            (source / 'a/b/link').symlink_to('../program')
            (source / 'a/__pycache__').mkdir()
            helper._copy(source, Path(folder, 'copy'), asker=os.getuid())
            copy = Path(folder, 'copy')
            self.assertEqual({str(path.relative_to(copy)): oct(stat.S_IMODE(path.lstat().st_mode))
                              for path in copy.rglob('*') if not path.is_symlink()},
                             {'a': '0o755', 'a/b': '0o755', 'a/program': '0o755', 'a/b/data': '0o644'})
            self.assertEqual(os.readlink(copy / 'a/b/link'), '../program')
            for goal in ('/etc/passwd', '../../../outside', '../..'):
                (source / 'a/b/link').unlink()
                (source / 'a/b/link').symlink_to(goal)
                with self.assertRaises(UnblockError):
                    helper._copy(source, Path(folder, 'copy-' + hashlib.md5(goal.encode()).hexdigest()), asker=os.getuid())
            (source / 'a/b/link').unlink()
            os.mkfifo(source / 'a/b/link')
            with self.assertRaises(UnblockError):
                helper._copy(source, Path(folder, 'copy-pipe'), asker=os.getuid())

    def test_a_record_is_four_short_texts(self):
        good = dict(owner='501', version='4.8.0', contract='a', generation='2')
        self.assertEqual(helper._read_record(json.dumps(good).encode()), good)
        with_install = dict(good, install='0123456789abcdef0123456789abcdef')
        self.assertEqual(helper._read_record(json.dumps(with_install).encode()), with_install)
        self.assertEqual(helper._read_record(json.dumps(dict(good, more='1')).encode()), good)      # A later program may say more.
        legacy = dict(owner='501', version='4.8.0', contract='a')
        self.assertEqual(helper._read_record(json.dumps(legacy).encode()), dict(legacy, generation='0'))
        for wrong in (b'', b'[]', b'{}', b'[' * 100000, json.dumps(dict(good, more=1)).encode(), json.dumps({**good, **dict.fromkeys(map(str, range(30)), '')}).encode(),
                      json.dumps(dict(good, owner=501)).encode(), json.dumps(dict(good, version='1' * 300)).encode(),
                      json.dumps(dict(good, generation='-1')).encode(), json.dumps(dict(good, generation='0')).encode(),
                      json.dumps(dict(good, generation='')).encode(),
                      json.dumps(dict(owner='501', version='4.8.0', contract='a', extra='1')).encode(),
                      json.dumps(dict(owner='501', version='4.8.0')).encode()):
            self.assertIsNone(helper._read_record(wrong), wrong[:200])

    def test_wrong_words_end_at_once(self):
        session = mock.Mock()
        for words, code in ((['helper', 'x'], 2), (['check', '/x'], 2), (['stay'], 2), (['leave', '1', '/x'], 2), (['stay', '2', '/x', '501', 'a' * 64], 2)):
            self.assertEqual(helper.main(words, session, mock.Mock()), code, words)
        session.prepare.assert_not_called()
        self.assertEqual(helper.main(['check']), 0)

    def test_systemd_hears_of_no_failure(self):
        """It would list the process as failed, also after the helper is gone. After a question the number tells the reason."""
        self.assertEqual(helper.START, 'helper')
        for words, code in ((['helper', 'x'], 0), (['helper'], 0), (['stay'], 2), (['1'], 2)):
            with mock.patch.object(host.os, '_exit') as leave, mock.patch.object(helper, 'place', side_effect=RuntimeError) \
                    if words == ['helper'] else mock.patch.object(host, '_host'):
                host.run(words)
            leave.assert_called_once_with(code)

    @unittest.skipUnless(POSIX, 'the Python of a Linux system')
    def test_a_virtual_environment_has_the_library_of_its_python(self):
        """pipx installs the program in one, and its folder belongs to the person."""
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            place = os.path.realpath(folder)
            subprocess.run([sys.executable, '-m', 'venv', '--without-pip', place + '/app'], check=True, timeout=60)
            code = ('import json, sys\nsys.path.insert(0, sys.argv[1])\n'
                    'from proxy_workbench.unblock.connection import elevated_helper\n'
                    'print(json.dumps([sys.prefix, sorted(elevated_helper._library())]))')
            done = subprocess.run([place + '/app/bin/python', '-B', '-c', code, str(here.ROOT)], capture_output=True, check=True, timeout=60)
        prefix, library = json.loads(done.stdout)
        self.assertEqual(os.path.realpath(prefix), place + '/app')
        self.assertEqual([item for item in library if item.startswith(place)], [])

    @unittest.skipUnless(POSIX, 'the Python of a Linux system')
    def test_a_python_that_somebody_else_can_change_is_refused(self):
        import tempfile
        with mock.patch.object(helper, 'closed', lambda path, root=0: False):
            self.assertIsNone(helper._system_python())
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(helper, 'closed', lambda path, root=0: True), \
                mock.patch.object(helper, '_library', lambda: {folder}), \
                mock.patch.object(helper.sys, 'executable', '/usr/bin/python3'), mock.patch.object(helper.os.path, 'realpath', str):
            Path(folder, 'json.py').touch()     # A file of this account inside a closed library.
            self.assertIsNone(helper._system_python() if os.getuid() else None)
            Path(folder, 'json.py').unlink()
            self.assertEqual(helper._system_python(), '/usr/bin/python3')


class SystemTests(unittest.TestCase):
    """What launchd and systemd are told."""

    @unittest.skipUnless(POSIX, 'paths of macOS and Linux')
    def test_launchd_listens_for_one_account_and_starts_nothing_by_itself(self):
        mac = helper.Mac()
        found = plistlib.loads(mac.settings('501', ['/Library/x/Proxy Workbench', '--wireguard-guard', 'device']))
        self.assertEqual(found['ProgramArguments'], ['/Library/x/Proxy Workbench', '--wireguard-guard', 'device', 'helper'])
        self.assertEqual(found['Sockets']['Listener'], dict(
            SockPathName='/private/var/run/org.proxyworkbench.helper.sock', SockPathOwner=501, SockPathMode=0o600))
        self.assertEqual((found['RunAtLoad'], found['inetdCompatibility'], found['AbandonProcessGroup']), (False, dict(Wait=False), True))
        self.assertNotIn('KeepAlive', found)
        self.assertEqual(sorted(found['EnvironmentVariables']), ['LC_ALL', 'PATH', 'TMPDIR'])
        self.assertTrue(found['EnvironmentVariables']['TMPDIR'].startswith(str(mac.folder)))
        with self.assertRaises(ValueError):
            mac.settings('0x1', [])

    @unittest.skipUnless(POSIX, 'paths of macOS and Linux')
    def test_systemd_listens_for_one_account_and_starts_nothing_by_itself(self):
        linux = helper.Linux()
        door, work = (text.decode().splitlines() for text in linux.settings('1000', ['/usr/bin/python3.12', '-I', '/opt/x/start.py']))
        for line in ('ListenStream=/run/proxy-workbench-helper.sock', 'SocketUser=1000', 'SocketMode=0600', 'Accept=yes'):
            self.assertIn(line, door)
        for line in ('ExecStart=/usr/bin/python3.12 -I /opt/x/start.py helper', 'StandardInput=socket', 'KillMode=process'):
            self.assertIn(line, work)
        self.assertNotIn('[Install]', work)
        self.assertFalse([line for line in work if line.startswith('Restart=')])
        for word in ('/opt/a b', '/opt/$HOME', '/opt/%h', '/opt/a;b', '/opt/a\nExecStartPre=/x'):
            with self.assertRaises(UnblockError):
                linux.settings('1000', [word])
        with self.assertRaises(ValueError):
            linux.settings('root\nx', ['/x'])

    @unittest.skipUnless(POSIX, 'launchctl')
    def test_launchd_keeps_no_word_about_a_helper_that_starts_at_once(self):
        """`launchctl enable` writes a line for ever. It is needed only after somebody has switched the helper off."""
        import tempfile
        for failures, wanted in ((0, ['bootstrap']), (2, ['bootstrap', 'bootstrap', 'enable', 'bootstrap'])):
            said, left = [], [failures]

            def run(words):
                said.append(words[1])
                if words[1] == 'bootstrap':
                    left[0] -= 1
                    return int(left[0] >= 0), ''
                return 0, ''
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(helper.Mac, 'plist', Path(folder, 'x.plist')), \
                    mock.patch.object(helper, 'closed', lambda *_: True), mock.patch.object(host, '_run', run), \
                    mock.patch.object(helper.time, 'sleep'):
                helper.Mac().register('501', ['/x'])
            self.assertEqual(said, wanted)

    def test_where_it_is_not_offered(self):
        with mock.patch.object(elevated, 'available', lambda: None):
            self.assertEqual(helper.problem(), 'helper_not_needed')
        with mock.patch.object(elevated, 'available', lambda: dict(how='direct')):
            self.assertEqual(helper.problem(), 'helper_not_needed')
        self.assertEqual(helper.Mac().problem(), 'helper_needs_app')    # From a checkout, with the Python of the person.
        with mock.patch.object(helper.Path, 'is_dir', lambda path: False):
            self.assertEqual(helper.Linux().problem(), 'helper_needs_systemd')

    def test_both_sides_agree_about_everything_that_can_change(self):
        base = helper.contract()
        for target, name, value in ((host, 'PROTOCOL', '9'), (host, 'PARTS', ('x',)), (helper, 'GENERATION', 0), (host, 'pins', lambda: {(1, 'a')}),
                                    (host.limits, 'OPTIONS', {'server': 'text'})):
            with mock.patch.object(target, name, value):
                self.assertNotEqual(helper.contract(), base, name)
        self.assertRegex(base, '^[0-9a-f]{64}$')


class WindowsRulesTests(unittest.TestCase):
    """The rights that Windows is told, readable on every system. packaging/native_checks/stay_allowed.py tries them."""

    def setUp(self):
        from proxy_workbench.unblock.connection import elevated_helper_windows
        self.windows = elevated_helper_windows

    @staticmethod
    def entries(text):
        import re
        part = text[text.index('D:P'):].partition('S:')[0]
        return [dict(zip(('kind', 'flags', 'rights', 'object', 'inherited', 'who'), row.split(';'))) for row in re.findall(r'\(([^)]*)\)', part)]

    def test_the_account_may_start_the_service_and_nothing_more(self):
        rows = self.entries(self.windows._CONTROL.format(owner='S-1-5-21-1'))
        self.assertEqual([row['who'] for row in rows], ['SY', 'BA', 'S-1-5-21-1'])
        # Ask for the state, start, read the rights. No stop, no change, no deletion, no other rights.
        self.assertEqual(rows[-1]['rights'], 'LCRPRC')

    def test_only_administrators_change_the_folder(self):
        rows = self.entries(self.windows._FOLDER)
        self.assertEqual({row['who']: row['rights'] for row in rows}, {'BA': 'FA', 'SY': 'FA', 'BU': '0x1200a9'})
        self.assertFalse(0x1200a9 & 0xD0156)            # Write, append, delete, other rights or another owner.
        self.assertTrue(self.windows._FOLDER.startswith('O:BA'))

    def test_a_folder_of_programs_that_others_can_replace_is_refused(self):
        """The rights of C:\\Program Files as Windows 11 sets them, and what "full control for everybody" makes of them."""
        installer = 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'
        usual = (f'O:{installer}D:PAI(A;;FA;;;{installer})(A;CIIO;GA;;;{installer})(A;;0x1301bf;;;SY)(A;OICIIO;GA;;;SY)(A;;0x1301bf;;;BA)'
                 '(A;OICIIO;GA;;;BA)(A;;0x1200a9;;;BU)(A;OICIIO;GXGR;;;BU)(A;OICIIO;GA;;;CO)(A;;0x1200a9;;;AC)(A;OICIIO;GXGR;;;AC)'
                 '(A;;0x1200a9;;;S-1-15-2-2)(A;OICIIO;GXGR;;;S-1-15-2-2)')
        self.assertTrue(self.windows._guarded(usual))
        for more in ('(D;;FA;;;WD)', '(A;;FR;;;S-1-5-21-1-2-3-1001)', '(A;OICIIO;GA;;;WD)'):
            self.assertTrue(self.windows._guarded(usual + more), more)
        for more in ('(A;OICI;FA;;;WD)', '(A;;0x1301bf;;;BU)', '(A;;0x1f01ff;;;S-1-5-21-1-2-3-1001)', '(A;CI;GA;;;AU)', '(A;;DT;;;BU)',
                     '(A;;LCWD;;;BU)', '(XA;;FX;;;WD;(Member_of {SID(BA)}))'):
            self.assertFalse(self.windows._guarded(usual + more), more)
        for text in (usual.replace(installer, 'S-1-5-21-1-2-3-1001'), usual.replace('O:' + installer, 'O:BU'),
                     f'O:{installer}D:NO_ACCESS_CONTROL', f'O:{installer}D:P', ''):
            self.assertFalse(self.windows._guarded(text), text)

    def test_the_pipe_admits_one_account_that_cannot_make_another_one(self):
        text = self.windows._DOOR.format(rights=self.windows._TALK, owner='S-1-5-21-1')
        self.assertEqual([(row['who'], row['rights']) for row in self.entries(text)], [('SY', 'GA'), ('S-1-5-21-1', '0x12019b')])
        self.assertFalse(self.windows._TALK & 0xD0004)  # One more pipe of this name, deletion, other rights or owner.
        self.assertTrue(text.startswith('O:SY') and text.endswith('S:(ML;;NWNR;;;ME)'))

    def test_structures_have_the_sizes_of_the_system(self):
        import ctypes
        self.assertEqual((ctypes.sizeof(self.windows._Status), ctypes.sizeof(self.windows._Row)), (28, 16))

    def system(self, images, started=None, own=7):
        """Windows with these programs: number -> full path. An open process is known by a handle, here its number and 1000."""
        def image(handle, _flags, text, size):
            text.value = images.get(handle - 1000 if handle != -1 else own, '')
            return bool(text.value)

        def times(handle, created, *_):
            created._obj.value = (started or {}).get(handle - 1000 if handle != -1 else own, 5)
            return True
        kernel = mock.Mock(QueryFullProcessImageNameW=image, GetProcessTimes=times, CloseHandle=lambda handle: log.append(('close', handle - 1000)),
                           OpenProcess=lambda _rights, _inherit, number: number + 1000, CreateJobObjectW=lambda *_: 99,
                           AssignProcessToJobObject=lambda job, handle: log.append(('job', job, handle - 1000)) or True)
        log = []
        self.enterContext(mock.patch.object(self.windows.windows, '_dll', lambda name: kernel))
        self.enterContext(mock.patch.object(self.windows.windows, 'system', lambda: Path('C:/Windows')))
        self.enterContext(mock.patch.object(self.windows.windows, '_environment', dict))
        self.enterContext(mock.patch.object(self.windows.windows, 'program_files', lambda: PureWindowsPath(r'C:\Program Files')))
        self.enterContext(mock.patch.object(self.windows.subprocess, 'CREATE_NO_WINDOW', 0, create=True))
        self.enterContext(mock.patch.object(self.windows.subprocess, 'run', lambda words, **_: log.append(tuple(words[1:]))))
        self.enterContext(mock.patch.object(self.windows.subprocess, 'Popen', lambda line, **_: log.append(line)))
        return log

    def test_only_processes_of_this_very_installation_are_ended(self):
        """Another program may have the same name, also one of another person who has started a copy by hand."""
        name = self.windows.PROGRAM
        images = {10: rf'C:\Program Files\proxy-workbench-helper\bin\{name}', 11: rf'c:\program files\PROXY-WORKBENCH-HELPER\BIN\{name}',
                  12: rf'C:\Program Files\.proxy-workbench-helper-0a\bin\{name}', 13: rf'C:\Program Files\.proxy-workbench-helper-new\bin\{name}',
                  20: rf'C:\Users\x\Desktop\{name}', 21: rf'C:\Program Files\proxy-workbench-helper-2\bin\{name}', 22: rf'C:\Program Files\{name}',
                  23: rf'D:\Program Files\proxy-workbench-helper\bin\{name}', 24: ''}
        log = self.system(images)
        with mock.patch.object(self.windows.windows, '_parents', lambda: dict.fromkeys(images, 1)):
            self.windows.Windows()._end_others(keep=PureWindowsPath(r'C:\Program Files\.proxy-workbench-helper-new'))
        self.assertEqual([row for row in log if row[0] != 'close'], [('/f', '/pid', str(number)) for number in (10, 11, 12)])
        for number in (10, 11, 12):                     # While the process is open, nobody else can get its number.
            self.assertLess(log.index(('/f', '/pid', str(number))), log.index(('close', number)))

    def test_the_helper_ends_its_outer_process_by_a_handle_and_nobody_by_a_name(self):
        image = rf'C:\Program Files\proxy-workbench-helper\bin\{self.windows.PROGRAM}'
        cases = ((image, image, 4, [('job', 99, 3)]), (image, r'C:\Windows\System32\services.exe', 4, []),
                 (image, image, 6, []), ('', '', 4, []))
        for own, outer, started, wanted in cases:
            for rename_error in (False, True):
                log = self.system({7: own, 3: outer}, {7: 5, 3: started})        # 6: a later program has got the number of the outer one.
                here = self.windows.Windows()
                side_effect = OSError('locked') if rename_error else None
                with mock.patch.object(self.windows.windows, '_parents', lambda: {7: 3}), \
                        mock.patch.object(self.windows.os, 'getpid', lambda: 7), \
                        mock.patch.object(self.windows.os, 'rename', side_effect=side_effect) as rename:
                    here._later()
                rename.assert_called_once()
                target = str(rename.call_args.args[1])
                self.assertIn(r'.proxy-workbench-helper-gone-', target)
                self.assertEqual([row for row in log if row[0] == 'job'], wanted, (own, outer, started, rename_error))
                line = next(row for row in log if type(row) is str)
                self.assertNotIn('taskkill', line)
                self.assertNotIn('/im', line)
                self.assertNotIn(r'rd /s /q "C:\Program Files\proxy-workbench-helper"', line)
                self.assertIn(f'rd /s /q "{target}"', line)
                if rename_error:
                    self.assertIn(rf'if not exist "C:\Program Files\proxy-workbench-helper\{helper.RECORD}" ren', line)

    def test_windows_later_waits_when_rename_fails_and_skips_when_reinstalled(self):
        """A transient lock on `ren` must sleep between retries instead of burning all 60 iterations immediately."""
        import re
        log = self.system({})
        here = self.windows.Windows()
        with mock.patch.object(self.windows.windows, '_parents', lambda: {}), \
                mock.patch.object(self.windows.os, 'getpid', lambda: 7), \
                mock.patch.object(self.windows.os, 'rename', side_effect=PermissionError('locked')) as rename:
            here._later()
        target = str(rename.call_args.args[1])
        folder = r'C:\Program Files\proxy-workbench-helper'
        record = rf'{folder}\{helper.RECORD}'
        line = next(row for row in log if type(row) is str)
        body = re.search(r'for /l %i in \(1,1,60\) do @\((.+)\)"$', line)
        self.assertIsNotNone(body, line)
        statements = [part.strip() for part in body.group(1).split('&')]

        def run_loop(has_folder, has_record, fail_ren_times):
            state = dict(folder=has_folder, record=has_record, target=False,
                         fail_ren=fail_ren_times, renames=0, sleeps=0)

            def exists(path):
                norm = path.rstrip('\\')
                if norm == folder:
                    return state['folder']
                if norm == record:
                    return state['folder'] and state['record']
                if norm == target:
                    return state['target']
                raise AssertionError(f'unexpected path in loop: {path}')

            for _ in range(60):
                for stmt in statements:
                    rest = stmt
                    ok = True
                    while m := re.match(r'if (not )?exist "([^"]+)"\s+(.+)$', rest):
                        neg, path, rest = m.groups()
                        hit = exists(path)
                        if (not hit) if neg else hit:
                            continue
                        ok = False
                        break
                    if not ok:
                        continue
                    if rest.startswith('ren '):
                        state['renames'] += 1
                        if state['fail_ren'] > 0:
                            state['fail_ren'] -= 1
                        else:
                            state['folder'] = False
                            state['target'] = True
                    elif rest.startswith('rd /s /q '):
                        state['target'] = False
                    elif rest.startswith('ping -n 2 '):
                        state['sleeps'] += 1
                    else:
                        raise AssertionError(f'unexpected statement: {rest}')
            return state

        retried = run_loop(has_folder=True, has_record=False, fail_ren_times=3)
        self.assertFalse(retried['folder'])
        self.assertFalse(retried['target'])
        self.assertEqual(retried['renames'], 4)
        self.assertGreaterEqual(retried['sleeps'], 3)

        reinstalled = run_loop(has_folder=True, has_record=True, fail_ren_times=0)
        self.assertTrue(reinstalled['folder'])
        self.assertFalse(reinstalled['target'])
        self.assertEqual(reinstalled['renames'], 0)
        self.assertEqual(reinstalled['sleeps'], 0)

    def test_windows_remove_unlinks_record_before_delayed_delete(self):
        order, here = [], self.windows.Windows()
        here._own = True
        with mock.patch.object(type(here), 'folder', PureWindowsPath(r'C:\Program Files\proxy-workbench-helper')), \
                mock.patch.object(here, 'exists', lambda *_: True), \
                mock.patch.object(here, 'installing', lambda *_: False), \
                mock.patch.object(here, 'reserved', lambda: __import__('contextlib').nullcontext()), \
                mock.patch.object(self.windows.os, 'unlink', lambda path: order.append(('unlink', str(path)))), \
                mock.patch.object(here, 'unregister', lambda: order.append(('unregister',))), \
                mock.patch.object(here, '_leftovers', lambda *_, **__: order.append(('leftovers',))), \
                mock.patch.object(here, '_later', lambda: order.append(('later',))):
            here.remove()
        self.assertEqual(order, [('unlink', rf'C:\Program Files\proxy-workbench-helper\{helper.RECORD}'),
                                 ('unregister',), ('leftovers',), ('later',)])

    def test_the_last_command_names_only_a_plain_folder(self):
        here = self.windows.Windows()
        for folder in ('C:\\a"b', 'C:\\a & calc', 'C:\\%TEMP%\\x', '\\\\server\\x', 'C:\\a^b', 'C:\\'):
            with mock.patch.object(type(here), 'folder', folder), mock.patch.object(self.windows.subprocess, 'Popen') as start:
                with self.assertRaises(UnblockError, msg=folder):
                    here._later()
            start.assert_not_called()

    def test_windows_staging_lock_blocks_concurrent_remove_and_install(self):
        here = self.windows.Windows()
        calls = []
        last_error = [0]

        def create_file(path, access, share, security, disposition, flags, template):
            calls.append((path, access, share, disposition, flags, security is not None))
            if last_error[0]:
                return self.windows.windows._BAD
            return 42

        kernel = mock.Mock(CreateFileW=create_file, CloseHandle=lambda h: calls.append(('close', h)))
        with mock.patch.object(self.windows.windows, '_dll', lambda name: kernel), \
                mock.patch.object(self.windows.windows, '_security', lambda text: mock.Mock()), \
                mock.patch.object(self.windows.c, 'byref', lambda x: ('byref', x)), \
                mock.patch.object(self.windows.c, 'get_last_error', lambda: last_error[0], create=True), \
                mock.patch.object(self.windows.windows, 'program_files', lambda: PureWindowsPath(r'C:\Program Files')):
            with here._hold_staging(PureWindowsPath(r'C:\Program Files\.proxy-workbench-helper-new-1')):
                self.assertEqual(calls[0][0], r'C:\Program Files\.proxy-workbench-helper.lock')
                self.assertEqual((calls[0][1], calls[0][2], calls[0][3], calls[0][4], calls[0][5]),
                                 (0xC0000000, 0, 4, 0x04000000, True))
            self.assertEqual(calls[-1], ('close', 42))
            last_error[0] = 32  # ERROR_SHARING_VIOLATION
            self.assertTrue(here._staging_locked(PureWindowsPath(r'C:\Program Files\.proxy-workbench-helper-new-1')))
            self.assertTrue(here.installing())
            with self.assertRaises(UnblockError) as caught:
                here.remove()
            self.assertEqual(caught.exception.code, 'device_busy')
            with self.assertRaises(UnblockError) as caught:
                here.install('S-1-5-21-1')
            self.assertEqual(caught.exception.code, 'device_busy')
            last_error[0] = 2  # ERROR_FILE_NOT_FOUND
            self.assertFalse(here._staging_locked(PureWindowsPath(r'C:\Program Files\.proxy-workbench-helper-new-1')))
            self.assertFalse(here.installing())

    def test_windows_reserved_removes_empty_device_folder(self):
        here = self.windows.Windows()
        events = []
        kernel = mock.Mock(
            CreateDirectoryW=lambda path, sec: events.append(('mkdir', path)) or True,
            CreateFileW=lambda *args: events.append(('open', args[0])) or 77,
            CloseHandle=lambda h: events.append(('close', h)),
        )
        with mock.patch.object(self.windows.windows, '_dll', lambda name: kernel), \
                mock.patch.object(self.windows.windows, '_security', lambda text: mock.Mock()), \
                mock.patch.object(self.windows.windows, 'closed_folder', lambda path: True), \
                mock.patch.object(self.windows.windows, 'program_files', lambda: PureWindowsPath(r'C:\Program Files')), \
                mock.patch.object(self.windows.c, 'byref', lambda x: x), \
                mock.patch.object(self.windows.os, 'rmdir', lambda path: events.append(('rmdir', str(path)))):
            with here.reserved():
                pass
        self.assertEqual(events, [
            ('mkdir', r'C:\Program Files\proxy-workbench-device'),
            ('open', r'C:\Program Files\proxy-workbench-device\lock'),
            ('close', 77),
            ('rmdir', r'C:\Program Files\proxy-workbench-device'),
        ])

    def test_windows_leftovers_cleans_orphans_only_during_own_install(self):
        import tempfile
        here = self.windows.Windows()
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / 'proxy-workbench-helper'
            fresh = Path(root) / '.proxy-workbench-helper-new-live'
            dead = Path(root) / '.proxy-workbench-helper-new-dead'
            fresh.mkdir()
            dead.mkdir()
            deleted = []
            with mock.patch.object(type(here), 'folder', folder), \
                    mock.patch.object(here, '_install_locked', lambda: True), \
                    mock.patch.object(here, '_delete', lambda path: deleted.append(Path(path).name)):
                here._leftovers(keep=None, own_install=False)
                self.assertEqual(deleted, [])
                here._leftovers(keep=fresh, own_install=True)
                self.assertEqual(deleted, [dead.name])


if __name__ == '__main__':
    unittest.main()
