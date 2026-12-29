"""The event log of an open page stays the same size, however long the program runs."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web import events


class Page(events.EventLogMixin):
    """Only what the event log needs from the application: a job, a list of results and one connection."""

    def __init__(self, home):
        self.events_path = Path(home) / events.EVENTS_FILE
        self.database = Path(home) / 'results.sqlite3'
        self.job = dict(id='job-0', started_at=1, finished_at=None)
        self.process, self.event_mark, self.event_backfilled = object(), 0.0, False

    def result_plan(self, _query):
        return dict(profile='p', available=True)

    def read_connection(self):
        return sqlite3.connect(self.database)

    def measure(self, at, proxies=40):
        with sqlite3.connect(self.database) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS results(profile, proxy, payload, PRIMARY KEY(profile, proxy))')
            conn.executemany('INSERT OR REPLACE INTO results VALUES(?,?,?)', [
                ('p', f'http://192.0.2.{n}:8080', json.dumps(dict(checked_at=at + n / 1000, latency_ms=100, requests=3)))
                for n in range(proxies)])
        conn.close()


class EventLogBounds(unittest.TestCase):
    def setUp(self):
        self.home = self.enterContext(tempfile.TemporaryDirectory())
        self.page = Page(self.home)

    def test_memory_does_not_follow_the_number_of_measurements(self):
        reported = 0
        for turn in range(1, 151):
            self.page.measure(at=100 * turn)
            self.page.job = dict(id=f'job-{turn // 10}', started_at=turn // 10, finished_at=None)
            reported += sum(row['type'] == 'item.observation' for row in self.page.collect_events())
            self.assertEqual(self.page.collect_events(), [], 'nothing is reported twice')
        self.assertEqual(reported, 150 * 40, 'every measurement is reported once')
        self.assertLessEqual(len(self.page.event_seen), 41)
        self.assertLess(len(self.page.event_seq), 16)

    def test_a_long_log_is_not_written_again_with_every_record(self):
        with patch.object(events, 'atomic_write', wraps=events.atomic_write) as written:
            for turn in range(1, 201):
                self.page.measure(at=100 * turn)
                self.page.collect_events()
        size = self.page.events_path.stat().st_size
        self.assertGreater(written.call_count, 0)
        self.assertLessEqual(written.call_count, 5)
        self.assertLess(size, 3 * events.EVENT_BYTES)
        self.assertGreaterEqual(len(self.page.events_path.read_text('utf-8').splitlines()), events.EVENT_RETENTION)

    def test_after_a_restart_old_measurements_do_not_come_back(self):
        self.page.measure(at=100, proxies=260)
        self.assertEqual(sum(row['type'] == 'item.observation' for row in self.page.collect_events()), 200)
        again = Page(self.home)
        again.job = dict(id='none')
        self.assertEqual(again.collect_events(), [])
        self.assertEqual(again.collect_events(), [], 'the 60 older rows of the history are no news')
        again.measure(at=200, proxies=3)
        self.assertEqual([row['item_id'] for row in again.collect_events()],
                         [f'http://192.0.2.{n}:8080' for n in range(3)])


if __name__ == '__main__':
    unittest.main()
