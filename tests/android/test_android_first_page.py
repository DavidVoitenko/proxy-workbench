# SPDX-License-Identifier: GPL-3.0-only
"""The lists of the phone come after the servers that are here, and take no test away from one that has answered."""
from pathlib import Path
import unittest

RUN = (Path(__file__).resolve().parents[2] / 'native/android-vpn/src/search/AutoRun.java').read_text(encoding='utf-8')


def part(begin, end):
    return RUN[RUN.index(begin):RUN.index(end, RUN.index(begin))]


class FirstPage(unittest.TestCase):
    def test_the_servers_that_are_here_go_first(self):
        collect = part('@Override public void collect() {', 'private void portion(boolean first)')
        self.assertIn('main.postDelayed(listsLater = () -> {', collect)
        self.assertRegex(collect, r'downloading == null && !furthest\) download\(false\);\s+\}, LISTS_LATER_MS\)')
        self.assertIn('main.removeCallbacks(listsLater);', part('private void cancelDownload() {', 'private void cancelCheck() {'))

    def test_fresh_lists_wait_for_a_server_that_has_answered(self):
        download = part('private void download(boolean first) {', 'private void fresher(')
        self.assertIn('if (now == null || !heard) fresher(fresh, wait);', download)
        self.assertIn('checking == now', download)          # A test that has begun meanwhile is left alone.
        self.assertNotIn('cancelCheck();', download)
        self.assertIn('heard = false;', part('private void check(OpenNodes list, Way way, Network network, boolean more) {', 'Set<String> services'))


if __name__ == '__main__':
    unittest.main()
