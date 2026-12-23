"""One closed internet for every reason and way: where the system leads the browser, and what the page is told.

`test_unblock_truth` keeps "always hide my address", `test_unblock_guard` the question before strangers. Here both are
true at the same time, and a server dies, comes back, or the computer has just been started again.
"""
from pathlib import Path
import re
import time
import unittest

from proxy_workbench.unblock.connection import runtime
from tests.unblock.service import test_unblock_auto as auto
from tests.unblock.service.test_unblock_service import link, until


class TogetherTests(auto.Case):
    """Without "always hide my address". `HiddenTests` runs the same with it."""
    hide = False

    def setUp(self):
        super().setUp()
        self.exits = {None: '203.0.113.5', 'Public': '203.0.113.9', 'Mine': '203.0.113.8'}
        self.opened, exchange = [], self.adapter.compare_exchange

        def noted(expected, replacement):
            done = exchange(expected, replacement)
            if done and not self.adapter.fields:
                self.opened.append(self.view()['phase'])
            return done
        self.adapter.compare_exchange = noted
        self.ok('add', text=link('Mine'))
        self.opens |= {'Mine', 'Public'}

    def closed(self):
        return bool(self.adapter.fields) and self.view()['sites'] == 'closed'

    def free(self):
        """After "stop" nothing is closed, whatever has closed it before."""
        self.assertFalse(self.adapter.fields)
        self.assertEqual(self.view()['sites'], 'direct')
        self.assertFalse(self.ok('state')['truth']['sealed'])

    def silent(self):
        return self.ok('state')['guard']['silent']

    def begin(self, **fields):
        row = self.start(**{**dict(allow_public=True, hide_address=self.hide, system_proxy=True), **fields})
        self.assertEqual(row['result'], dict(way='own'), row)
        until(lambda: self.sessions[-1].held)           # Before anything happens: the system asks at any moment.

    def die(self, *names):
        self.opens -= {*names}
        self.sessions[-1].settle()

    def test_the_own_server_dies_and_strangers_wait_for_the_answer(self):
        self.begin()
        self.die('Mine')
        until(self.silent)
        until(lambda: not self.ok('state')['auto']['running'])
        self.assertTrue(self.closed())
        self.assertIsNone(self.view()['current'])
        self.assertEqual(self.opened, [])
        self.ok('guard.answer', connect=True)
        until(lambda: self.view()['way'] == 'public' and self.view()['sites'] == 'connection', 20)
        self.assertEqual((self.opened, self.silent()), ([], None))

    def test_the_own_server_comes_back_before_an_answer(self):
        self.begin()
        self.die('Mine')
        until(self.silent)
        self.opens.add('Mine')
        self.sessions[-1].settle()
        until(lambda: self.view()['way'] == 'key' and self.view()['sites'] == 'connection' and not self.silent(), 20)
        self.assertEqual(self.opened, [])

    def test_after_a_restart_there_is_one_question_and_nothing_opens_before_the_answer(self):
        before = self.codes().count('own_silent')
        self.opens.discard('Mine')
        self.start(allow_public=True, hide_address=self.hide, system_proxy=True, loyal=True)
        until(self.silent)
        until(self.closed)
        self.assertEqual((self.codes().count('own_silent') - before, self.view()['current'], self.opened), (1, None, []))
        self.assertTrue(self.sessions[-1].held)

    def test_every_server_dies_and_only_the_promise_keeps_the_internet_closed(self):
        row = self.start(allow_public=False, hide_address=self.hide, system_proxy=True)
        self.assertEqual(row['result'], dict(way='own'), row)
        self.die('Mine', 'Public')
        if self.hide:
            until(self.closed)
            time.sleep(.5)
            self.assertTrue(self.closed())
            self.assertEqual(self.opened, [])
        else:                                       # Nobody has promised anything, and the page says that it is open.
            until(lambda: not self.adapter.fields, 20)
            until(lambda: self.view()['sites'] == 'direct')

    def test_a_list_that_comes_back_empty_is_not_the_wish_of_the_person(self):
        self.begin()
        self.service.store.remove(self.ident('Mine'))       # What a subscription does. The action `remove` is the person.
        self.opens.discard('Mine')
        self.service.connection.renew()
        until(self.closed)
        until(self.silent)
        time.sleep(.3)
        self.assertNotEqual(self.view()['way'], 'public')
        self.ok('guard.answer', connect=True)
        until(lambda: self.view()['way'] == 'public' and self.view()['sites'] == 'connection', 20)
        self.assertEqual(self.opened, [])
        self.ok('stop')
        self.phase('stopped')
        self.free()


class HiddenTests(TogetherTests):
    hide = True


class LockTests(unittest.TestCase):
    """The lock itself. A second one beside it would let one half open while the other says "closed"."""
    FOLDER = Path(runtime.__file__).parents[1]

    def test_only_one_line_turns_it(self):
        found = [f'{path.name}: {line.strip()}' for path in sorted(self.FOLDER.glob('*.py'))
                 for line in path.read_text('utf-8').splitlines() if re.search(r'\.held\s*=[^=]', line)]
        self.assertEqual([row.split(':')[0] for row in found], ['runtime.py', 'service_connection.py'], found)

    def test_port_system_proxy_and_firewall_ask_the_same_lock(self):
        text = (self.FOLDER / 'runtime.py').read_text('utf-8')
        readers = [line.strip() for line in text.splitlines() if 'self.kill_switch' in line]
        self.assertEqual(len(readers), 3, readers)              # Where it is set, what the page sees, and `closes`.
        self.assertIn('kill_switch=self.closes)', text)
        session = runtime.Session.__new__(runtime.Session)
        for chosen, held in ((False, False), (False, True), (True, False)):
            session.kill_switch, session.held = chosen, held
            self.assertEqual(session.closes, chosen or held)


if __name__ == '__main__':
    unittest.main()
