"""One ordered pass for mixed saved filters, with the older range reader as a control."""
from contextlib import closing
import gzip
import json
import sqlite3
from statistics import median
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own.search import match_batch as private_match_batch
from proxy_workbench.proxies.results import quick_find
from tests.base.storage import test_cli_batch154 as batch
from tests.web.api import test_fast221 as single
from tests.support.workbench_support import add_candidate, store_result


def filters(rare=False):
    return [dict(want=20, countries='NL,DE', sort='latency'),
            dict(want=20, countries='US,FR,DE', min_valid_seconds=180, max_latency_ms=150),
            dict(want=20, countries='DE', protocol='http', sort='latency'),
            dict(want=20, countries='NL,DE', protocol='http', max_latency_ms=200, max_items=3200),
            dict(want=20, countries='NL,DE', protocol='socks5', sort='latency'),
            dict(want=20, countries='DE,US', protocol='socks5', min_valid_seconds=300),
            dict(want=20, countries='NL,US', protocol='https', max_items=3500, sort='latency'),
            dict(want=20, countries='JP' if rare else 'NL,GB', max_latency_ms=50, sort='latency')]


class MixedReads(unittest.TestCase):
    member = batch.BatchFiles.member
    request = batch.BatchFiles.request
    call = batch.BatchFiles.call
    read = single.FastSaved.read

    def setUp(self):
        batch.BatchFiles.setUp(self)
        self.now = 1800000000
        self.enterContext(patch.object(time, 'time', lambda: self.now))

    def populate(self, count=5100):
        with self.conn:
            self.conn.execute('BEGIN')
            for n in range(count):
                scheme = ('http', 'http', 'https', 'socks5', 'socks5h')[n % 5]
                address = f'{scheme}://192.0.2.{1 + n // 50000}:{10000 + n % 50000}'
                country = ('DE', 'US', 'FR', 'NL', 'DE', 'NL', 'IT', 'ES', 'GB', 'BR', 'US')[n % 11]
                endpoint = add_candidate(self.conn, address, collection_id=self.group, origin='manual')
                self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)',
                                  (address, 'JP' if n % 1097 == 0 else country))
                row = dict(endpoint_id=endpoint, checked_at=self.now - 20, valid_until=self.now + 60 + (n * 7) % 1800,
                           check_passed=n % 13 != 0, min_target_reliability=1, latency_ms=n * 71 % 479)
                store_result(self.conn, ('personal', address, row), collection_id=self.group)
            db.ensure_observation_lookup(self.conn)

    def post(self, source, key='reader', status=200):
        answer = self.client.handle(apiv1.Request(
            'POST', f'/v1/collections/{self.group}/matches/batch', body=source.read_bytes(),
            headers={'Host': '127.0.0.1', 'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}))
        self.assertEqual(answer.status_code, status, answer.body[:120])
        if status != 200:
            self.assertNotIn(b'192.0.2.', answer.body)
            return
        return answer.json()

    def compare(self, groups):
        source = self.request(*groups)
        with patch.object(private_match_batch, '_dense_collection', return_value=False):
            control = self.post(source)
        control.pop('elapsed_s')
        for actual in (self.post(source), self.call(source, code=int(any(g['missing'] for g in control['groups'])))):
            actual.pop('elapsed_s')
            self.assertEqual(actual, control)
        for group, result in zip(groups, control['groups'], strict=True):
            ordinary = self.read(**group).json()
            for field in ('eligible', 'found', 'missing', 'goal_met', 'items'):
                self.assertEqual(result[field], ordinary[field])
        return control

    def test_partial_overlaps_resume_at_exact_caps_and_stop_reading_full_countries(self):
        self.populate()
        groups = filters(rare=True)
        for i, group in enumerate(groups[:-1]):
            group['max_items'] = 75 + i * 19
        self.conn.execute("UPDATE candidate_meta SET country=' nl ' WHERE country='NL' AND rowid%2=0")
        self.conn.execute("UPDATE membership SET origin='public' WHERE rowid%17=0")
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) "
                          "SELECT 'x',endpoint_id,'none',2 FROM membership WHERE rowid=5")
        self.conn.execute("UPDATE endpoints SET canonical='http://192.0.2.3:1234' WHERE rowid=12")
        self.conn.commit()
        source = self.request(*groups)
        with patch.object(private_match_batch, '_prefixes', side_effect=AssertionError('unauthorized read')):
            self.post(source, key='other', status=404)
            self.post(source, key='limited', status=403)
        checked = []
        check = quick_find._valid_member

        def record(endpoint, address):
            checked.append(endpoint)
            return check(endpoint, address)

        with patch.object(quick_find, '_valid_member', record):
            current = self.post(source)
            optimized = len(checked)
            self.assertEqual(optimized, len(set(checked)))
            checked.clear()
            with patch.object(private_match_batch, '_dense_collection', return_value=False):
                self.post(source)
            self.assertGreater(len(checked), 2 * optimized)
        self.assertEqual(current['groups'], self.compare(groups)['groups'])
        self.assertEqual([g['eligible'] for g in current['groups'][:-1]], [g['max_items'] for g in groups[:-1]])
        self.assertTrue(current['groups'][-1]['missing'])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_alias_caps_mixed_label_sources_and_bind_limit(self):
        self.populate()
        groups = [dict(want=10, protocol='socks5', max_items=1100, sort='latency'),
                  dict(want=20, max_items=4900), dict(want=2, countries='AT,BE,CA,CH,DE,FR,NL,JP,US'),
                  dict(want=5, protocol='https', countries='DE,NL'),
                  dict(want=5, protocol='socks5', countries='JP', stable_only=True)]
        self.conn.execute('UPDATE candidate_meta SET country=NULL WHERE rowid%13=0')
        self.conn.commit()
        connection = self.service.connection

        def limited():
            conn = connection()
            conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 16)
            return conn

        with patch.object(self.service, 'connection', limited):
            self.compare(groups)
        path = geoip.default_path(self.home)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt') as stream:
            stream.write('192.0.2.1,192.0.2.1,JP\n')
        with patch.object(private_match_batch, '_scheme_prefixes', wraps=private_match_batch._scheme_prefixes) as walk:
            self.compare(groups)
            walk.assert_not_called()
            self.compare(groups[2:])
            self.assertEqual(walk.call_count, 2)

    def test_legacy_read_without_country_or_access_indexes(self):
        self.populate()
        groups = filters(rare=True)
        self.conn.execute('DROP INDEX candidate_country_lookup')
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) "
                          "SELECT 'x',endpoint_id,'basic',1 FROM membership WHERE rowid=5")
        self.conn.commit()
        with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
            control = self.compare(groups)
        self.conn.execute('DROP INDEX accesses_by_endpoint')
        self.conn.commit()
        with patch.object(private_match_batch, '_scheme_prefixes', side_effect=AssertionError('legacy list')):
            self.assertEqual(self.compare(groups), control)

    def test_writer_between_schemes_cannot_change_snapshot(self):
        self.populate()
        source = self.request(*filters())
        baseline = self.post(source)
        rows = quick_find._cached_member_rows
        changed = []

        def write_before_https(*args, **kwargs):
            if kwargs.get('scheme') == 'https' and not changed:
                with closing(self.service.writable_connection()) as writer:
                    writer.execute("UPDATE membership SET origin='public'")
                changed.append(True)
            yield from rows(*args, **kwargs)

        with patch.object(quick_find, '_cached_member_rows', write_before_https):
            self.assertEqual(self.post(source)['groups'], baseline['groups'])
        self.assertTrue(changed)
        self.assertFalse(any(g['eligible'] for g in self.post(source)['groups']))


def benchmark():
    """Compare both paths in-process on a single temporary database."""
    fixture = MixedReads()
    fixture.setUp()
    try:
        fixture.populate(60_000)
        print('SQLite', sqlite3.sqlite_version, 'case entry control_ms shared_ms found')
        for case in ('common', 'rare', 'few'):
            if case == 'few':
                fixture.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) "
                                     'WHERE rowid%577<>0')
                fixture.conn.commit()
            source = fixture.request(*filters(rare=case == 'rare'))
            expected = fixture.post(source)
            expected.pop('elapsed_s')
            status = int(any(g['missing'] for g in expected['groups']))
            for name, run in (('POST', fixture.post), ('CLI', lambda src: fixture.call(src, code=status))):
                samples = [[], []]
                for pair in range(9):
                    for index in (pair % 2, 1 - pair % 2):
                        check = private_match_batch._dense_collection if index else (lambda *_: False)
                        with patch.object(private_match_batch, '_dense_collection', check):
                            start = time.perf_counter()
                            answer = run(source)
                            elapsed = 1000 * (time.perf_counter() - start)
                        answer.pop('elapsed_s')
                        fixture.assertEqual(answer, expected)
                        if pair:
                            samples[index].append(elapsed)
                print(case, name, *(round(median(t), 1) for t in samples),
                      [g['found'] for g in expected['groups']], flush=True)
    finally:
        fixture.doCleanups()


if __name__ == '__main__':
    benchmark()
