# SPDX-License-Identifier: GPL-3.0-only
"""The line after a connection, and the answer to "is it me or are it the servers?"."""
from __future__ import annotations

from pathlib import Path
import time
from types import SimpleNamespace
from unittest import mock

from proxy_workbench.unblock.nodes import reliable
from proxy_workbench.unblock.service import ended
from tests.unblock.service.test_unblock_service import Case


def stamp(age):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - age))


class Ended(Case):
    def view(self, seconds, **changes):
        return dict(since=int(time.time()) - seconds if seconds else None, up=1_000_000, down=339_000_000, way='key', current=dict(id='one')) | changes

    def keep(self, seconds, **changes):
        with mock.patch.object(type(self.service.connection), 'view', lambda connection: self.view(seconds, **changes)):
            ended.keep(self.service)
        return self.ok('session.last')['last']

    def test_time_traffic_and_the_country_that_a_check_has_seen(self):
        self.service.private.set(seen=dict(one='NL'))
        found = self.keep(4320)
        self.assertAlmostEqual(found['seconds'], 4320, delta=2)
        self.assertEqual((found['bytes'], found['country']), (340_000_000, 'NL'))

    def test_a_country_that_nobody_has_measured_is_not_named(self):
        self.assertIsNone(self.keep(4320)['country'])
        self.service.private.set(seen=dict(one='NL'))
        for way in ('double', 'sealed', 'chain'):
            self.assertIsNone(self.keep(4320, way=way)['country'], way)

    def test_a_moment_or_no_connection_is_not_worth_a_line(self):
        self.assertIsNone(self.keep(59))
        self.assertIsNone(self.keep(0))

    def test_it_ends_with_a_press_with_time_and_with_the_next_connection(self):
        self.assertIsNotNone(self.keep(600))
        self.ok('session.last', forget=True)
        self.assertIsNone(self.ok('session.last')['last'])
        self.keep(600)
        self.service.last_session['at'] -= ended.NEWS
        self.assertIsNone(self.ok('session.last')['last'])
        self.keep(600)
        with mock.patch.object(self.service.connection, 'session', SimpleNamespace()):
            self.assertIsNone(self.ok('session.last')['last'])

    def test_nothing_of_it_is_written_to_the_disk(self):
        self.ok('session.last')                 # The first question of all makes the folder ready.
        with mock.patch.object(type(self.service.private), 'set') as written:
            self.assertIsNotNone(self.keep(600))
            self.ok('session.last', forget=True)
        written.assert_not_called()
        self.assertNotRegex(Path(ended.__file__).read_text('utf-8'), r'private\.set|open\(|write')

    def test_disconnect_keeps_it_before_the_numbers_are_gone(self):
        with mock.patch.object(ended, 'keep') as keep:
            self.ok('stop')
        keep.assert_called_once_with(self.service)

    def test_whatever_goes_wrong_here_the_connection_still_ends(self):
        with mock.patch.object(ended, '_summary', side_effect=RuntimeError('broken')):
            self.ok('stop')
        self.assertIsNone(self.ok('session.last')['last'])

    def test_the_robots_answer_comes_from_the_signed_copy_on_the_disk(self):
        nodes = (object(),) * 87
        for age, recent in ((7200, True), (ended.RECENT + 60, False)):
            with mock.patch.object(reliable, 'current', lambda folder: reliable.Snapshot(stamp(age), nodes)):
                reply = self.ok('lists.robots')
            self.assertEqual((reply['count'], reply['recent']), (87, recent))
            self.assertAlmostEqual(time.time() - reply['at'], age, delta=3)
        with mock.patch.object(reliable, 'current', lambda folder: None):
            self.assertEqual({key: value for key, value in self.ok('lists.robots').items() if key in ('at', 'count', 'recent')}, dict(at=None, count=0, recent=False))


if __name__ == '__main__':
    import unittest
    unittest.main()
