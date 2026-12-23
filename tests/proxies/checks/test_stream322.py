"""Private run checkpoints cover complete lines, even in the middle of a staged TXT."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, run_inputs
from proxy_workbench.proxies.checks import engine
from tests.web.api import test_files247
from tests.support.offline_guard import offline_network
from tests.proxies.checks.test_api_combined_run import A, B, C


def socks(port):
    return f'socks5://192.0.2.1:{port}'


def worker(home, job):
    """Stop only the child, immediately after SQLite commits part of the second input."""
    commit = db._Connection.commit

    def stop_after_prefix(conn):
        commit(conn)
        row = conn.execute("SELECT state_json FROM checkpoint WHERE job_id=? AND name='collection'", (job,)).fetchone()
        if row:
            saved = json.loads(row[0])
            if saved.get('inputs_done') == 1 and saved.get('raw_rows', 0) >= 16_000:
                os._exit(79)

    def probe(proxy, config):
        if proxy != A:
            raise AssertionError('unexpected early probe')
        return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'healthy')),
                                 trust_env=False)

    with patch.object(engine, 'proxy_client', probe), patch.object(db._Connection, 'commit', stop_after_prefix), \
            patch.object(engine, 'resolve_collect_sources', side_effect=AssertionError('unexpected feed')):
        jobrunner.JobRunner(home).run_pending()


@unittest.skipUnless(os.name == 'posix', 'staging requires descriptor-relative no-follow opens')
class StagedResume(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.guard, [])
        self.upload = test_files247.LocalFiles()
        self.addCleanup(self.upload.doCleanups)
        self.upload.setUp()
        self.case = self.upload.case

    def submit(self, *chunks, **options):
        inputs = [self.upload.stage(*rows) for rows in chunks]
        self.case.submit(**(self.upload.run_body(*inputs) | dict(check_as_collected=True, protocol='http',
                                                                max_seconds=120) | options))
        return inputs

    def saved(self):
        return self.case.store.checkpoint(self.case.job_id, 'collection')['state']

    def resume(self):
        self.case.restart_api()
        self.upload.post(self.case.path + '/resume', 200)

    def test_exit_mid_second_list_with_exact_budget(self):
        case = self.case
        chunks = [[A, *map(socks, range(10000, 22000))],
                  [*map(socks, range(13000, 38000)), B],
                  [*map(socks, range(24000, 60000)), C]]
        blocked = socks(15000)
        (case.home / 'denylist.txt').write_text(blocked + '\n')
        rows = [address for chunk in chunks for address in chunk]
        size = sum(len(row) + 1 for row in rows)
        members = set(rows) - {blocked}
        self.submit(*chunks, collect_budget=dict(max_items=len(members), max_bytes=size),
                    budget=dict(max_items=3, max_requests=3))
        child = subprocess.run([sys.executable, '-B', '-c',
                                'import sys; from tests.proxies.checks.test_stream322 import worker; worker(*sys.argv[1:])',
                                str(case.home), case.job_id], cwd=Path(__file__).resolve().parents[3],
                               capture_output=True, text=True, timeout=60)
        self.guard.collect_children()
        self.assertEqual(child.returncode, 79, child.stderr)
        before = self.saved()
        self.assertEqual((before['inputs_done'], before['input_prefix']['index'], before['blocked']), (1, 2, 2))
        self.assertEqual(before['bytes'], sum(len(row) + 1 for row in rows[:before['raw_rows']]))
        first, = case.store.items(case.job_id)
        self.assertIsNotNone(first.observation_id)
        beat = case.store.checkpoint(case.job_id, 'heartbeat')['at']
        case.store.recover(heartbeat_timeout_s=60, now=beat + 61)
        self.resume()
        parsed = []
        parse = engine._local_address

        def observe(line):
            parsed.append(line.strip())
            return parse(line)

        with patch.object(engine, '_local_address', observe):
            final = case.execute('succeeded')
        self.assertEqual(parsed, rows[before['raw_rows']:])
        self.assertEqual(case.checks, [B, C])
        self.assertEqual(case.store.item(case.job_id, first.item_id).observation_id, first.observation_id)
        self.assertEqual((final['checked'], final['requests'], final['passed']), (3, 3, 3))
        result = final['collect']
        self.assertEqual((result['bytes'], result['raw_rows'], result['inputs_done']), (size, len(rows), 3))
        self.assertEqual((result['added'], result['blocked'], result['requests']), (len(members), 2, 0))
        self.assertEqual(result['budget_remaining'], dict(items=0, bytes=0))
        self.assertNotIn('input_prefix', self.saved())
        self.assertNotIn('input_prefix', json.dumps(final))
        self.assertEqual({row[0] for row in engine.collection_candidates(case.conn, case.group)}, members)

    def test_overlap_only_refreshes_source_dates(self):
        case = self.case
        repeated = list(map(socks, range(10000, 12000)))
        self.submit([A, *repeated], [*reversed(repeated), B], [C, *repeated])
        # Count attempted inserts, including INSERT OR IGNORE conflicts.
        case.conn.executescript("""
            CREATE TABLE attempts (n INTEGER);
            INSERT INTO attempts VALUES (0);
            CREATE TRIGGER count_members BEFORE INSERT ON membership
            BEGIN UPDATE attempts SET n=n+1; END;
        """)
        result = case.execute('succeeded')
        self.assertEqual(case.conn.execute('SELECT n FROM attempts').fetchone()[0], len(repeated) + 3)
        seen = case.conn.execute("""SELECT count(*) FROM membership_source WHERE collection_id=?
            AND origin='import' AND source_id='local' AND last_seen_at>added_at""", (case.group,)).fetchone()[0]
        self.assertEqual(seen, len(repeated))
        self.assertEqual(result['collect']['raw_rows'], len(repeated) * 3 + 3)
        self.assertCountEqual(case.checks, [A, B, C])

    def test_external_membership_change_invalidates_cached_writes(self):
        case = self.case
        self.submit([socks(10000)], [socks(10000), A])
        commit = db._Connection.commit
        deleted = []

        def remove_after_first(conn):
            commit(conn)
            if conn is not case.conn and not deleted:
                state = case.store.checkpoint(case.job_id, 'collection')
                if state and state['state'].get('inputs_done') == 1:
                    deleted.append(case.conn.execute('DELETE FROM membership WHERE collection_id=?',
                                                     (case.group,)).rowcount)
                    case.conn.commit()

        with patch.object(db._Connection, 'commit', remove_after_first):
            result = case.execute('succeeded')
        self.assertEqual(deleted, [1])
        self.assertEqual({row[0] for row in engine.collection_candidates(case.conn, case.group)}, {A, socks(10000)})
        self.assertEqual(result['collect']['added'], 3)
        self.assertEqual(case.checks, [A])

    def pause_after_admission_error(self, rows, **options):
        first, = self.submit(rows, **options)
        self.case.conn.execute("""CREATE TRIGGER lose_queue BEFORE INSERT ON job_item
            BEGIN SELECT RAISE(ROLLBACK, 'lost admission'); END""")
        paused = self.case.execute('paused')
        self.case.conn.execute('DROP TRIGGER lose_queue')
        self.assertNotIn('input_prefix', json.dumps(paused))
        self.assertEqual(self.saved()['input_prefix']['offset'], paused['collect']['bytes'])
        return first

    def test_prefix_revalidates_current_rules(self):
        case = self.case
        rows = [A, *map(socks, range(10000, 13000)), B]
        self.pause_after_admission_error(rows)
        prior = self.saved()['bytes']
        (case.home / 'denylist.txt').write_text(A + '\n')
        self.resume()
        final = case.execute('succeeded')
        self.assertEqual(final['collect']['bytes'], prior + sum(len(row) + 1 for row in rows))
        self.assertEqual(final['collect']['blocked'], 1)
        self.assertEqual(case.checks, [B])

    def test_recover_before_later_arrivals_use_the_last_slot(self):
        case = self.case
        # A sorts first but had not arrived when admitting B failed.
        rows = [B, *map(socks, range(10000, 10127)), A]
        self.pause_after_admission_error(rows, budget=dict(max_items=1))
        self.assertEqual(self.saved()['raw_rows'], len(rows) - 1)
        self.resume()
        final = case.execute('succeeded')
        self.assertEqual(case.checks, [B])
        self.assertEqual(final['collect']['added'], len(rows))

    def test_goal_stops_the_reader_before_the_next_list(self):
        case = self.case
        rows = [A, *map(socks, range(10000, 22000))]
        self.submit(rows, [B], want=1, cancel_on_goal=True, budget=dict(max_items=1))
        observed = []

        def observe(proxy, config):
            observed.append(self.saved()['added'])
            return case.client(proxy, config)

        with patch.object(engine, 'proxy_client', observe), patch.object(
                run_inputs, 'open_input', wraps=run_inputs.open_input) as opened:
            final = case.execute('succeeded')
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(case.checks, [A])
        self.assertLess(observed[0], engine.COLLECT_WRITE_BATCH)
        self.assertLess(final['collect']['added'], engine.COLLECT_WRITE_BATCH)
        self.assertEqual(final['collect']['inputs_done'], 0)

    def test_same_size_edit_in_the_tail_is_rejected(self):
        case = self.case
        rows = [A, *map(socks, range(10000, 13000)), B]
        first = self.pause_after_admission_error(rows)
        path = case.home / 'run-inputs' / (first + '.txt')
        path.chmod(0o600)
        path.write_text('\n'.join([*rows[:-1], C]) + '\n')
        path.chmod(0o400)
        self.resume()
        case.execute('failed')
        self.assertFalse(case.checks)

    def test_lost_prefix_transaction_keeps_only_the_previous_boundary(self):
        case = self.case
        rows = [*map(socks, range(10000, 13000)), B]
        self.submit(rows)
        case.conn.execute("""CREATE TRIGGER lose_prefix BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.raw_rows')>=1024
            BEGIN SELECT RAISE(ROLLBACK, 'lost prefix'); END""")
        case.execute('paused')
        case.conn.execute('DROP TRIGGER lose_prefix')
        prior = self.saved()
        self.assertLess(prior['input_prefix']['offset'], prior['bytes'])
        self.assertEqual(prior['raw_rows'], prior['added'])
        self.resume()
        final = case.execute('succeeded')
        remaining = sum(len(row) + 1 for row in rows[prior['raw_rows']:])
        self.assertEqual(final['collect']['bytes'], prior['bytes'] + remaining)
        self.assertEqual((final['collect']['added'], final['collect']['raw_rows']), (len(rows), len(rows)))
        self.assertEqual(case.checks, [B])
