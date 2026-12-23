"""Capped private reads must stay ordered and reflect each new snapshot."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
from io import StringIO
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


class CachedPrefix(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.work.conn
        self.group = db.create_collection(self.conn, 'Local', kind='private')
        store_profile(self.conn, 'personal', dict(targets=[dict(url='https://service.invalid/ready')]))
        self.args = SimpleNamespace(collection=self.group, profile='personal', profile_revision=1,
                                    protocol='all', want=2)
        self.now = int(time.time())

    def member(self, port, country=None, *, protocol='http', ttl=None):
        address = f'{protocol}://192.0.2.1:{port}'
        endpoint = add_candidate(self.conn, address, collection_id=self.group, origin='manual')
        if country is not None:
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, country))
        if ttl is not None:
            row = dict(endpoint_id=endpoint, checked_at=self.now-10, valid_until=self.now+ttl,
                       check_passed=True, min_target_reliability=1.0)
            store_result(self.conn, ('personal', address, row), collection_id=self.group)
        return address

    def test_dense_prefix_and_rare_country_do_not_sort_or_parse_the_entire_collection(self):
        self.conn.execute('BEGIN')
        for port in range(10000, 15000):
            self.member(port, 'DE')
        rare = [self.member(port, 'NL', ttl=600) for port in range(15000, 15004)]
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        self.conn.execute('PRAGMA query_only=ON')
        steps = []
        self.conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
        try:
            data = quick_find.cached(self.work, self.args, (), cap=2)
        finally:
            self.conn.set_progress_handler(None, 0)
        self.assertEqual((data['eligible'], data['found']), (2, 0))
        self.assertLess(len(steps), 100)
        with patch.object(quick_find, '_eligible_member', wraps=quick_find._eligible_member) as checked:
            data = quick_find.cached(self.work, self.args, ('NL',), cap=2)
            self.assertEqual(checked.call_count, 2)
        self.assertEqual([item['proxy'] for item in data['items']], rare[:2])

    def test_repeat_cli_refreshes_membership_access_and_country_before_the_cap(self):
        self.conn.execute('DROP INDEX IF EXISTS accesses_by_endpoint')
        self.member(10001, 'DE', ttl=900)
        first = self.member(10002, ' nl ', protocol='socks5', ttl=600)
        second = self.member(10003, protocol='socks5h', ttl=700)
        third = self.member(10004, 'NL', protocol='socks5h', ttl=800)
        self.conn.commit()

        def run(*options):
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                status = __main__.main(['quick-find', '--cached-only', '--data', str(self.home),
                                        '--collection', self.group, '--profile', 'personal', '--want', '1',
                                        '--max-items', '1', '--json', *options])
            self.assertIn(status, (0, 1), err.getvalue())
            data = json.loads(out.getvalue())
            self.assertEqual(data['requests'], 0)
            return [item['proxy'] for item in data['items']]

        filters = ('--country', 'NL', '--protocol', 'socks5')
        self.assertEqual(run(*filters), [first])
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(first),))
        self.conn.commit()
        self.assertEqual(run(*filters), [third])
        path = geoip.default_path(self.home)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt') as stream:
            stream.write('192.0.2.1,192.0.2.1,NL\n')
        self.assertEqual(run(*filters), [second])
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(second),))
        self.conn.commit()
        self.assertEqual(run(*filters), [third])
        db.ensure_observation_lookup(self.conn)
        self.assertEqual(run(*filters), [third])
        self.assertEqual(run('--protocol', 'http', '--country', 'NL'), [])
        self.assertEqual(run(*filters, '--min-valid-seconds', '800'), [])

    def test_later_window_can_win_and_validity_cutoff_is_at_delivery(self):
        self.conn.execute('BEGIN')
        for port in range(10000, 10400):
            self.member(port, ttl=110)
        last = self.member(10400, ttl=200)
        self.conn.commit()
        with patch.object(self.work, 'clock', side_effect=[self.now, self.now + 10]):
            data = quick_find.cached(self.work, self.args, (), cap=401, min_valid_seconds=100)
        self.assertEqual((data['eligible'], data['missing'], data['as_of']), (401, 1, self.now + 10))
        self.assertEqual([item['proxy'] for item in data['items']], [last])
