"""Initial private reads must keep the entire eligible prefix in play."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from tests.proxies.results import test_cached_private159 as fixture
from tests.web.api.test_apiv1_service import FakeKeys


class InitialMatches(unittest.TestCase):
    setUp = fixture.CachedPrefix.setUp
    member = fixture.CachedPrefix.member

    def get(self, want=2):
        reader = apiv1.Principal('reader', collections=(self.group,),
                                 permissions=frozenset({'collections.read', 'read.results', 'read.results.detail'}))
        service = api.WorkbenchService(self.home, clock=lambda: self.now)
        client = apiv1.ApiV1(service, FakeKeys([reader]))
        query = urlencode(dict(profile_id='personal', profile_revision=1, countries='NL',
                               protocol='socks5', want=want))
        response = client.handle(apiv1.Request('GET', f'/v1/collections/{self.group}/matches', query=query,
                                 headers={'Host': '127.0.0.1', 'Authorization': 'Bearer reader'}))
        self.assertEqual(response.status_code, 200, response.json())
        return response

    def test_late_winner_ties_and_future_observation_in_a_losing_window(self):
        self.conn.execute('BEGIN')
        self.member(9998, 'DE', protocol='socks5', ttl=600)
        self.member(9999, 'NL', protocol='http', ttl=600)
        tied = [self.member(port, 'NL', protocol='socks5', ttl=120) for port in range(10000, 10800)]
        late = self.member(10800, ' nl ', protocol='socks5h', ttl=300)
        self.conn.execute("UPDATE results SET valid_until=? WHERE proxy=?", (self.now - 20, late))
        self.conn.commit()
        with patch.object(core, 'admit', wraps=core.admit) as admit:
            first = self.get()
        self.assertIn('etag', {k.lower() for k, _ in first.headers})
        result = first.json()
        self.assertEqual(result['eligible'], 801)
        self.assertEqual([x['proxy'] for x in result['items']], [late, tied[0]])
        self.assertLessEqual(admit.call_count, len(tied) // 2 + 1)
        with redirect_stdout(StringIO()) as out:
            code = __main__.main(['quick-find', '--data', str(self.home), '--cached-only',
                                  '--collection', self.group, '--profile', 'personal', '--want', '2',
                                  '--country', 'NL', '--protocol', 'socks5', '--json'])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())['items'], result['items'])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, tied[-1]))
        self.conn.commit()
        response = self.get()
        self.assertEqual(response.json()['items'], result['items'])
        self.assertNotIn('etag', {k.lower() for k, _ in response.headers})

    def test_result_address_must_match_its_own_endpoint_and_scope(self):
        addresses = [self.member(i, 'NL', protocol='socks5', ttl=200) for i in range(10000, 10005)]
        self.conn.execute("UPDATE results SET proxy=?,payload=json_set(json_remove(payload,'$.endpoint_id'),"
                          "'$.proxy',?) WHERE proxy=?", (addresses[1], addresses[1], addresses[0]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.profile_revision',2) WHERE proxy=?",
                          (addresses[1],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.network_id','other') WHERE proxy=?",
                          (addresses[2],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.endpoint_id','wrong') WHERE proxy=?",
                          (addresses[3],))
        self.conn.commit()
        self.assertEqual([x['proxy'] for x in self.get().json()['items']], addresses[-1:])

    def test_old_result_key_uses_newest_measurement_before_ranking(self):
        first = self.member(10001, 'NL', protocol='socks5', ttl=300)
        second = self.member(10002, 'NL', protocol='socks5', ttl=120)
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("UPDATE results SET job_id='new', payload=json_set(payload,'$.checked_at',?,"
                          "'$.check_passed',json('false')) WHERE proxy=?", (self.now - 1, first))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='new'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        self.assertEqual([x['proxy'] for x in self.get().json()['items']], [second])
