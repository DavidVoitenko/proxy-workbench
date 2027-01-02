"""The judgement of packaging/native_checks/neverdark.py. What it does to a machine happens only on GitHub."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging/native_checks'), *sys.path]):
    import neverdark
    import neverdark_parts as parts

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

    def test_the_moments_have_names_of_their_own(self):
        for browser in (True, False):
            names = [case.name for case in neverdark.cases(browser)]
            self.assertEqual(len(names), len(set(names)))
            for act in ('connecting', 'connected', 'changing', 'pausing', 'disconnecting', 'returning', 'asleep'):
                self.assertTrue([name for name in names if name.startswith(act)], act)

    def test_it_refuses_every_other_computer(self):
        with patch.dict('os.environ', {'GITHUB_ACTIONS': '', 'RUNNER_ENVIRONMENT': ''}), patch('builtins.print'):
            self.assertEqual(neverdark.main(['browser']), 2)
            with self.assertRaises(neverdark.CheckFailed):
                neverdark.main(['--program', '/nowhere', '--world', '{}'])


if __name__ == '__main__':
    unittest.main()
