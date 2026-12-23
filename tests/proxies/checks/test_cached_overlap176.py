"""Overlapping local filters share work, never their final selection."""
import sqlite3
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import match_batch as private_match_batch
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.base.storage import test_cli_batch154 as batch
from tests.web.api import test_fast221 as single


class Overlap(unittest.TestCase):
    setUp = batch.BatchFiles.setUp
    member = batch.BatchFiles.member
    add = batch.BatchFiles.add
    request = batch.BatchFiles.request
    call = batch.BatchFiles.call
    cli = single.FastSaved.cli

    def compare(self, groups, rows):
        for group, row in zip(groups, rows, strict=True):
            with self.subTest(group=group):
                options = []
                for key, value in group.items():
                    if key == 'want':
                        continue
                    options.append('--country' if key == 'countries' else '--' + key.replace('_', '-'))
                    if key != 'stable_only':
                        options.append(str(value))
                answer = self.cli(group['want'], *options, status=int(bool(row['missing'])))
                for key in ('eligible', 'found', 'missing', 'items', 'goal_met', 'reused'):
                    self.assertEqual(row[key], answer[key])

    def test_prefix_reuse_across_country_protocol_and_limits_in_file_order(self):
        self.conn.execute('BEGIN')
        addresses = [self.add(10000 + n, n % 9, ttl=300 + n % 5) for n in range(320)]
        self.conn.execute("UPDATE candidate_meta SET country=' de ' WHERE rowid%2=0")
        self.conn.execute("DELETE FROM results WHERE proxy=?", (addresses[7],))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(addresses[3]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(addresses[4]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',1) WHERE proxy=?", (addresses[9],))
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        groups = [dict(want=18, protocol='http', countries='DE', max_items=95, sort='latency'),
                  dict(want=15, protocol='http', max_items=90, min_valid_seconds=302),
                  dict(want=8, countries='DE', max_items=120, sort='latency', max_latency_ms=1),
                  dict(want=11, countries='DE', max_items=96, min_valid_seconds=301),
                  dict(want=16, max_items=160), dict(want=20, max_items=117, sort='latency'),
                  dict(want=9, max_items=100, sort='latency', min_valid_seconds=303, max_latency_ms=5),
                  dict(want=9, countries='DE', max_items=100, protocol='http', max_latency_ms=2)]
        source = self.request(*groups)
        with (patch.object(time, 'time', return_value=self.now),
              patch.object(quick_find, '_valid_member', wraps=quick_find._valid_member) as checked,
              patch.object(private_match_batch, '_rank', wraps=private_match_batch._rank) as rank,
              patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode):
            rows = self.call(source)['groups']
            self.assertEqual([row['eligible'] for row in rows], [g['max_items'] for g in groups])
            self.assertEqual(checked.call_count, len({call.args[0] for call in checked.call_args_list}))
            self.assertEqual(decode.call_count, len({call.args[0] for call in decode.call_args_list}))
            if sqlite3.sqlite_version_info >= (3, 38):
                self.assertEqual(rank.call_count, 4)
        with patch.object(time, 'time', return_value=self.now):
            self.compare(groups, rows)
            with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
                self.assertEqual(self.call(source)['groups'], rows)
            winner = rows[0]['items'][0]['proxy']
            self.conn.execute("UPDATE accesses SET endpoint_id=? WHERE id='x'", (db.endpoint_id(winner),))
            self.conn.commit()
            fresh = self.call(source)['groups']
            self.assertTrue(all(item['proxy'] != winner for row in fresh for item in row['items']))
            self.compare(groups, fresh)

    def test_refill_at_delivery_stays_inside_each_original_prefix(self):
        addresses = [self.add(10000 + n, n, ttl=100 if n < 20 else 200) for n in range(100)]
        self.conn.commit()
        groups = [dict(want=5, sort='latency', min_valid_seconds=20, max_items=23),
                  dict(want=5, sort='latency', min_valid_seconds=20, max_items=100),
                  dict(want=5, sort='latency', max_items=50),
                  dict(want=5, sort='latency', stable_only=True, max_items=50)]
        source = self.request(*groups)
        clock = iter((self.now, self.now + 80))
        workbench = proxytool.Workbench

        def open_at(*args, **kwargs):
            return workbench(*args, **kwargs, clock=lambda: next(clock, self.now + 80))

        with patch.object(proxytool, 'Workbench', open_at):
            rows = self.call(source, code=1)['groups']
        self.assertEqual([[r['proxy'] for r in row['items']] for row in rows],
                         [addresses[20:23], addresses[20:25], addresses[:5], []])
        with patch.object(time, 'time', return_value=self.now + 80):
            self.compare(groups, rows)
