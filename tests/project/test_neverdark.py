"""The judgement of packaging/native_checks/neverdark.py. What it does to a machine happens only on GitHub."""
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging/native_checks'), *sys.path]):
    import neverdark
    import neverdark_parts as parts
    import neverdark_power_linux as power

S, O, D = parts.SERVER, parts.OPEN, parts.DARK


def pages(*ways, step=.2, begin=100.0):
    """A page every `step` seconds, each answered at once. A dark one takes two seconds to find that out."""
    return [(begin + step * place, begin + step * place + (2 if way == D else .05), way, None) for place, way in enumerate(ways)]


def claims(*words, step=.2, begin=100.0):
    return [(begin + step * place, begin + step * place + .01, word, word and 'phase', None) for place, word in enumerate(words)]


class Judgement(unittest.TestCase):
    def test_the_internet_is_back_only_when_it_stays(self):
        self.assertEqual(parts.back_after(pages(S, S, S), 100), 0)
        self.assertAlmostEqual(parts.back_after(pages(S, D, D, O, O), 100.1), .5)
        self.assertAlmostEqual(parts.back_after(pages(D, O, D, O), 100), .6)        # One page between two dark ones is no return.
        self.assertIsNone(parts.back_after(pages(O, O, D), 100))
        self.assertIsNone(parts.back_after([], 100))

    def test_a_page_past_the_server_counts_only_inside_of_the_promise(self):
        rows = pages(O, S, S, O, S, O)
        self.assertEqual([row[0] for row in parts.leaks(rows, [(100.1, 100.9)], edge=.1)], [rows[3][0]])
        self.assertEqual(parts.leaks(rows, []), [])
        # It was asked before the end and answered after it, so nobody can say what was true in between.
        self.assertEqual(parts.leaks([(100.0, 101.0, O, None)], [(99, 100.5)]), [])

    def test_the_promise_begins_with_the_word_of_the_window(self):
        rows = claims(None, 'direct', 'closed', 'connection')
        self.assertEqual(parts.promised(rows, 105), [(rows[2][1], 105)])
        self.assertEqual(parts.promised(rows[:2], 105), [])

    def test_a_window_that_says_something_else_than_pages_meet(self):
        self.assertEqual(parts.untrue(pages(S, S, S), claims('connection', 'connection', 'connection'))[0], 0)
        worst, said, truth = parts.untrue(pages(*[O] * 20), claims(*['connection'] * 20))
        self.assertGreater(worst, 3.5)
        self.assertEqual((said, truth), ('connection', O))
        # Two wrong words one after the other are two mistakes, each with its own time.
        worst, said, _ = parts.untrue(pages(*[D] * 40), claims(*['connection'] * 20, *['direct'] * 20))
        self.assertLess(worst, 7)
        # Without any network nothing opens, whichever way. What is said about the connection counts all the same.
        rows = claims(*['connection'] * 20, *['direct'] * 20)
        self.assertEqual(parts.untrue(pages(*[D] * 40)[25:], parts.no_network(rows, 104, 200))[0], 0)
        self.assertGreater(parts.untrue(pages(*[D] * 40), parts.no_network(rows, 100, 200))[0], 3)
        # Nobody says anything while the application is dead, and a change of a moment ago is no lie.
        self.assertEqual(parts.untrue(pages(O, O, O), claims(None, None, None))[0], 0)
        self.assertEqual(parts.untrue(pages(S, O), claims('connection', 'direct'))[0], 0)

    def test_the_words_of_the_window(self):
        view = dict(sites='direct', phase='stopped', code=None)
        self.assertEqual(parts.said(dict(session=view)), ('direct', 'stopped', None))
        # It says that the settings are still on their way back, and nothing about the way.
        self.assertEqual(parts.said(dict(session=view, restoring=True))[:2], (None, 'restoring'))
        self.assertEqual(parts.said(dict(session=view, recovery=True))[:2], (None, 'recovery'))
        self.assertEqual(parts.said(None), (None, None, None))

    def test_every_part_is_found_among_the_processes(self):
        rows = {10: (1, '/usr/bin/python neverdark.py --program /tmp/data'),
                11: (10, '/usr/bin/python -I -S /x/port_guard.py 7'), 12: (11, '/tmp/pwb-wg-a1/core -d /tmp/pwb-wg-a1/member-b -f -'),
                13: (10, '/usr/bin/python -m proxy_workbench.system_proxy_watch'),
                14: (10, '/usr/bin/sudo /usr/bin/python -I -S -B -c from elevated_host import run /x 1 /tmp/channel 501 ab'),
                15: (14, '/usr/bin/python -I -S -B -c from elevated_host import run /x 1 /tmp/channel 501 ab'),
                16: (15, '/usr/bin/python -I -S -B -c from elevated_host import run /x 1 /tmp/channel 501 ab'),
                17: (15, '/var/lib/proxy-workbench-device/core -d /var/lib/proxy-workbench-device/run-1 -f -'),
                90: (1, '/tmp/pwb-wg-zz/core -d /tmp/pwb-wg-zz/member-c -f -')}
        self.assertEqual(parts.sort_out(rows, 10), {'core': 17, 'port core': 12, 'watcher': 13, 'administrator': 15, 'second': 16})
        ordinary = {pid: row for pid, row in rows.items() if pid < 14 or pid > 20}
        self.assertEqual(parts.sort_out(ordinary, 10), {'port core': 12, 'watcher': 13})

    def moment(self, case, ways, words, *, view=('connection', 'connected', None), hit=101.0, missing=()):
        """A moment whose pages and words are known already. `hit` is the time of the death."""
        sites, phase, code = view
        program = SimpleNamespace(view=lambda: dict(sites=sites, phase=phase, code=code))
        found = neverdark.Moment(SimpleNamespace(program=program), case)
        found.watch = SimpleNamespace(pages=pages(*ways), claims=claims(*words), now=lambda count=3: ways[-1],
                                      since=lambda at: [row for row in pages(*ways) if row[0] >= at])
        found.pressed, found.hit, found.over = 100.0, hit, hit
        found.cut = case.promise and found.alive and bool({'administrator', 'second'} & {*case.victims} - {*missing})
        with patch.object(neverdark, 'quiet', lambda watch, since, least, most, done: done(ways[-1])):
            found.by_itself()
        found.truth()
        return found

    def test_a_connection_that_comes_back_in_time_is_no_fault(self):
        case = neverdark.Case('connected', ('core',), True)
        found = self.moment(case, [S] * 6 + [D] * 4 + [S] * 5, ['connection'] * 7 + ['closed'] * 3 + ['connection'] * 5)
        self.assertEqual((found.faults, found.row['leaks']), ([], 0))
        self.assertAlmostEqual(found.row['back'], 1.0)

    def test_every_fault_has_its_words(self):
        core = neverdark.Case('connected', ('core',), True)
        late = self.moment(core, [S] * 6 + [D] * 60 + [S] * 5, ['connection'] * 6 + ['closed'] * 60 + ['connection'] * 5)
        self.assertRegex(late.faults[0], 'no internet for 12')
        open_ = self.moment(core, [S] * 6 + [O] * 2 + [S] * 5, ['connection'] * 13)
        self.assertRegex(open_.faults[0], '^2 pages past the server within 0.2 s, [+]0.2 s from the hit$')
        gone = self.moment(core, [S] * 6 + [O] * 5, ['connection'] * 6 + ['direct'] * 5, view=('direct', 'stopped', None))
        self.assertIn('the connection is gone: stopped None', gone.faults)
        lies = self.moment(neverdark.Case('connected', ('servers',)), [S] * 5 + [D] * 50 + [O] * 5, ['connection'] * 60)
        self.assertRegex(' '.join(lies.faults), 'the window says connection and pages meet')

    def test_what_a_promise_allows(self):
        """All servers are dead: closed is right. The card has ended: the browser gets a moment, and no more."""
        silent = neverdark.Case('connected', ('servers',), True)
        self.assertEqual(self.moment(silent, [S] * 6 + [D] * 9, ['connection'] * 7 + ['closed'] * 8, view=(
            'closed', 'blocked', None)).faults, [])
        card = neverdark.Case('connected', ('administrator',), True)
        words, view = ['connection'] * 6 + ['direct'] * 5 + ['closed'] * 9, ('closed', 'blocked', 'device_lost')
        found = self.moment(card, [S] * 6 + [O] * 5 + [D] * 9, words, view=view)
        self.assertEqual((found.faults, found.row['leaks']), ([], 0))
        self.assertAlmostEqual(found.row['hole'], 1.0)
        late = self.moment(card, [S] * 6 + [O] * 30 + [D] * 9, ['connection'] * 6 + ['direct'] * 30 + ['closed'] * 9, view=view)
        self.assertRegex(late.faults[0], '^30 pages past the server')
        # The start has failed, and the window says so. Another attempt asks for a password, so it is up to the person.
        start = neverdark.Case('connecting', ('core',), True, 1.0)
        self.assertEqual(self.moment(start, [O] * 3 + [D] * 9, ['direct'] * 3 + ['closed'] * 9, view=(
            'closed', 'blocked', 'core_start_failed')).faults, [])

    def test_the_moments_have_names_of_their_own(self):
        for browser in (True, False):
            names = [case.name for case in neverdark.cases(browser)]
            self.assertEqual(len(names), len(set(names)))
            for act in ('connecting', 'connected', 'changing', 'pausing', 'disconnecting', 'returning', 'asleep'):
                self.assertTrue([name for name in names if name.startswith(act)], act)

    def test_the_workflow_runs_every_moment_on_every_system(self):
        text = (ROOT / '.github/workflows/neverdark.yml').read_text(encoding='utf-8')
        rows = re.findall(r'- \{os: ([a-z]+)-[\d.]+, way: (\w+)\}', text)
        self.assertEqual(sorted(rows), sorted((system, way) for system in ('ubuntu', 'windows', 'macos') for way in ('browser', 'computer')))
        self.assertIn('way: [browser, computer]', text)
        triggers = text.split('\non:\n', 1)[1].split('\npermissions:', 1)[0]
        self.assertEqual(re.findall(r'^  (\w+):', triggers, re.M), ['schedule', 'workflow_dispatch'])
        self.assertIn('\npermissions:\n  contents: read\n', text)
        for word in ('secrets.', 'continue-on-error', 'write'):
            self.assertNotIn(word, text)
        self.assertEqual(len(re.findall(r'uses: actions/checkout@[0-9a-f]{40}\b', text)), text.count('persist-credentials: false'))
        # The time limit of a job is longer than that of the script, which puts the machine back.
        self.assertGreater(60 * min(map(int, re.findall(r'timeout-minutes: (\d+)', text))), max(neverdark.LIMIT, power.LIMIT) + 300)

    def test_the_virtual_computer_loses_its_power_at_every_moment_too(self):
        names = [case.name for case in power.cases()]
        self.assertEqual(len(names), len(set(names)))
        for what in ('power', 'sleep', 'network'):
            for way in ('browser', 'computer'):
                self.assertTrue([name for name in names if name.startswith(what) and way in name.split()], f'{what} {way}')
        self.assertEqual({case.act for case in power.cases() if case.what == 'power'}, {'connected', 'connecting', 'changing', 'disconnecting'})

    def test_it_refuses_every_other_computer(self):
        with patch.dict('os.environ', {'GITHUB_ACTIONS': '', 'RUNNER_ENVIRONMENT': ''}), patch('builtins.print'):
            self.assertEqual(neverdark.main(['browser']), 2)
            self.assertEqual(power.main(['browser']), 2)
            with self.assertRaises(neverdark.CheckFailed):
                neverdark.main(['--program', '/nowhere', '--world', '{}'])


if __name__ == '__main__':
    unittest.main()
