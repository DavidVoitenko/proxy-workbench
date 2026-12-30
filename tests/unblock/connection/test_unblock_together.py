"""One closed internet for every reason and way: where the system leads the browser, and what the page is told.

`test_unblock_truth` keeps "always hide my address", `test_unblock_guard` the question before strangers. Here both are
true at the same time, and a server dies, comes back, or the computer has just been started again. The levels with two
servers and with Tor promise the same, see `test_unblock_shield`.
"""
from pathlib import Path
import re
import time
import unittest

from proxy_workbench.unblock.connection import runtime, runtime_guests
from proxy_workbench.unblock.service import promise as service_promise
from tests.unblock.service import test_unblock_auto as auto, test_unblock_shield as shield
from tests.unblock.service.test_unblock_service import link, until


class Watched:
    """Counts every moment in which the settings of the system went back: `opened`."""

    def watch(self):
        self.opened, exchange = [], self.adapter.compare_exchange

        def noted(expected, replacement):
            done = exchange(expected, replacement)
            if done and not self.adapter.fields:
                self.opened.append(self.view()['phase'])
            return done
        self.adapter.compare_exchange = noted

    def closed(self):
        return bool(self.adapter.fields) and self.view()['sites'] == 'closed'

    def free(self):
        """After "stop" nothing is closed, whatever has closed it before."""
        self.assertFalse(self.adapter.fields)
        self.assertEqual(self.view()['sites'], 'direct')
        self.assertFalse(self.ok('state')['truth']['sealed'])


class TogetherTests(Watched, auto.Case):
    """Without "always hide my address". `HiddenTests` runs the same with it."""
    hide = False

    def setUp(self):
        super().setUp()
        self.exits = {None: '203.0.113.5', 'Public': '203.0.113.9', 'Mine': '203.0.113.8'}
        self.watch()
        self.ok('add', text=link('Mine'))
        self.opens |= {'Mine', 'Public'}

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


class DoubleTests(Watched, shield.Levels):
    """Two servers in a row. Neither the kill switch nor "always hide my address" is chosen: the level promises it."""
    level, way = 'two', 'double'

    def setUp(self):
        super().setUp()
        self.watch()

    def begin(self):
        row = self.start(allow_public=True, system_proxy=True, shield=self.level)
        self.assertEqual(row['result'], dict(way=self.way), row)
        until(lambda: self.sessions[-1].held)
        self.assertFalse(self.service.options()['kill_switch'] or self.service.options()['hide_address'])

    def break_off(self):
        """Everything that this level has dies, and nothing else is found."""
        self.found, self.pairs = self.pairs, []
        self.opens -= {'Second', 'Fourth'}
        self.sessions[-1].settle()

    def mend(self):
        self.pairs = self.found
        self.opens |= {'Second', 'Fourth'}

    def stays_closed(self):
        until(self.closed)
        until(lambda: not self.ok('state')['auto']['running'])
        time.sleep(.5)
        self.assertTrue(self.closed())
        self.assertTrue(self.sessions[-1].held)
        self.assertEqual((self.opened, self.view()['current']), ([], None))

    def test_everything_dies_and_comes_back(self):
        self.begin()
        self.break_off()
        self.stays_closed()
        self.mend()
        self.service.auto.hurry()
        until(lambda: self.view()['phase'] == 'connected' and self.shield()['now'] == self.level, 20)
        self.assertEqual(self.opened, [])

    def test_after_a_restart_in_vain(self):
        self.found, self.pairs = self.pairs, []
        self.opens -= {'Second', 'Fourth'}
        self.assertEqual(self.start(allow_public=True, system_proxy=True, shield=self.level)['state'], 'failed')
        self.stays_closed()

    def test_an_empty_list_of_servers(self):
        self.begin()
        self.lists = []
        self.service.store.save_public([])
        self.service.connection.renew()
        time.sleep(.5)
        self.assertEqual((self.opened, self.sessions[-1].held), ([], True))
        self.assertIn(self.view()['sites'], ('connection', 'closed'))

    def test_one_server_comes_before_and_after_only_by_the_person(self):
        self.assertEqual(self.start(allow_public=True, system_proxy=True)['result'], dict(way='public'))
        self.begin()
        self.assertEqual(self.opened, [], 'on the way from one level to the other')
        self.assertEqual(self.start(shield='one', system_proxy=True)['result'], dict(way='public'))
        until(lambda: not self.sessions[-1].held)
        self.assertEqual(self.opened, [])

    def test_after_stop_nothing_is_closed(self):
        for broken in (False, True):
            with self.subTest(broken=broken):
                self.begin()
                if broken:
                    self.break_off()
                    self.stays_closed()
                self.ok('stop')
                self.phase('stopped')
                self.free()
                self.opened.clear()


class PairTests(DoubleTests):
    def test_one_pair_dies_and_the_next_one_takes_over(self):
        self.begin()
        self.takes_over()
        until(lambda: (self.shield()['pair'] or {}).get('exit', {}).get('country') == 'CA', 20)
        self.assertEqual(self.opened, [])


class ThroughTorTests(DoubleTests):
    level = way = 'tor'

    def setUp(self):
        super().setUp()
        self.ports = self.tor()
        self.opens |= {f'Tor {9000 + number}' for number in range(9)}
        self.exits.update({f'Tor {9000 + number}': self.seen('198.18.9.9', 'SE') for number in range(9)})

    def break_off(self):
        self.view_of_tor.update(refuses=True)
        self.opens -= {f'Tor {port}' for port in self.ports}
        self.service.loop.run(self.service.drop('tor'))
        self.sessions[-1].settle()

    def mend(self):
        self.view_of_tor.update(refuses=False)

    def test_after_a_restart_in_vain(self):
        self.view_of_tor.update(refuses=True)
        self.assertEqual(self.start(allow_public=True, system_proxy=True, shield='tor')['state'], 'failed')
        self.stays_closed()


del DoubleTests                                     # Only what is made of it has tests.


class OneRuleTests(unittest.TestCase):
    """There is one question, `service_promise.may_be_open`, and no copy of a wish that could be old."""
    FOLDER = Path(service_promise.__file__).parent

    def lines(self, pattern, but=()):
        files = sorted((*self.FOLDER.rglob('*.py'), self.FOLDER.parent / 'sharing/homepc.py'), key=lambda path: path.name)
        return [f'{path.name}: {line.strip()}' for path in files if path.name not in but
                for line in path.read_text('utf-8').splitlines() if re.search(pattern, line) and not line.strip().startswith('#')]

    def test_the_rule(self):
        for hide, level, stay, exit, gone, wanted in (
                (True, 'one', False, 'direct', False, False), (True, 'one', False, 'unknown', False, False),
                (True, 'one', False, 'own', False, False), (True, 'one', False, 'other', False, True),
                (False, 'one', True, 'direct', False, False), (False, 'one', True, 'own', False, True),
                (False, 'two', False, 'other', False, False), (False, 'two', False, 'level', False, True),
                (False, 'tor', False, 'other', False, False), (False, 'one', False, 'direct', False, True),
                (True, 'two', True, 'direct', True, True)):
            with self.subTest(hide=hide, level=level, stay=stay, exit=exit, disconnected=gone):
                self.assertIs(service_promise.may_be_open(
                    dict(hide_address=hide, kill_switch=stay, shield=level), exit, gone), wanted)

    def test_nobody_keeps_a_copy(self):
        self.assertEqual(self.lines(r"\['sealed'\]|'sealed':|\.held\b(?! import)|weaker"), [])
        found = self.lines(r'may_be_open\(', but=('promise.py',))
        self.assertEqual(found, [], 'the rule is asked through `Promise` only')

    def test_the_session_takes_no_wish_from_anybody(self):
        found = [row for row in self.lines(r'\.kill_switch\s*[,=]') if 'session' in row]
        self.assertTrue(found and all('_card_closes()' in row for row in found), found)
        text = ''.join(Path(module.__file__).read_text('utf-8') for module in (runtime, runtime_guests))
        self.assertEqual((text.count('kill_switch=closes)'), text.count('kill_switch=self.closes')), (2, 0), 'the lock of the administrator')
        self.assertEqual(text.count('self._loaded, self._locked = strict, closes'), 2, 'what was asked is what is remembered')


if __name__ == '__main__':
    unittest.main()
