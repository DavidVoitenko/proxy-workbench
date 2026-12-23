"""Private cache lookups must be useful while the worker is offline."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import add_candidate, store_profile, store_result


class CachedPrivate(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work = self.enterContext(proxytool.Workbench(self.home))
        conn = self.work.conn
        self.group = db.create_collection(conn, 'Local', collection_id='col-owned')
        store_profile(conn, 'personal', dict(targets=[dict(url='https://service.invalid/ready')]))
        now = int(time.time())
        for i, (passed, ttl) in enumerate([(True, 300), (True, 750), (False, 850),
                                           (True, -3), (True, 850), (True, 900), (True, 940)], 1):
            address = f'http://192.0.2.{i}:8080'
            endpoint = add_candidate(conn, address, collection_id=self.group, origin='public' if i == 5 else 'manual')
            if i == 6:
                conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                             (endpoint,))
            conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, 'DE' if i == 1 else 'NL'))
            row = dict(proxy=address, endpoint_id=endpoint, checked_at=now-20, valid_until=now+ttl,
                       check_passed=passed, min_target_reliability=1.0, marker='private-marker')
            group = self.group if i != 7 else db.PUBLIC_COLLECTION_ID
            store_result(conn, ('personal', address, row), collection_id=group)
        conn.commit()
        self.enterContext(patch.object(proxytool, 'proxy_client', side_effect=AssertionError('unexpected network')))
        read = frozenset({'collections.read', 'read.results', 'read.results.detail'})
        keys = FakeKeys([apiv1.Principal('owner', permissions=read, collections=(self.group,)),
                         apiv1.Principal('other', permissions=read, collections=('another',)),
                         apiv1.Principal('limited', permissions=read - {'read.results.detail'}),
                         apiv1.Principal('noresults', permissions=read - {'read.results'}),
                         apiv1.Principal('noaccess', permissions=read - {'collections.read'})])
        self.client = apiv1.ApiV1(api.WorkbenchService(self.home), keys)
        self.addCleanup(self.client.service._progress_version.close)

    def get(self, key='owner', **overrides):
        fields = dict(profile_id='personal', profile_revision=1, want=5)
        fields.update(overrides)
        return self.client.handle(apiv1.Request('GET', '/v1/collections/col-owned/matches',
                                  query=urlencode(fields), headers={'Host': '127.0.0.1',
                                                                   'Authorization': 'Bearer ' + key}))

    def test_api_excludes_invalid_and_unrelated_and_rechecks_membership(self):
        reply = self.get()
        self.assertEqual(reply.status_code, 200, reply.json())
        data = reply.json()
        self.assertEqual((data['found'], data['missing'], data['requests']), (2, 3, 0))
        self.assertEqual([i['proxy'] for i in data['items']], ['http://192.0.2.2:8080', 'http://192.0.2.1:8080'])
        self.assertNotIn('private-marker', json.dumps(data))
        self.assertEqual(self.get(min_valid_seconds=600).json()['found'], 1)
        self.assertEqual(self.get(countries='DE').json()['found'], 1)
        self.assertEqual(self.get(protocol='socks5').json()['found'], 0)
        self.work.conn.execute("UPDATE membership SET origin='public' WHERE collection_id=?", (self.group,))
        self.work.conn.commit()
        self.assertEqual(self.get().json()['found'], 0)
        self.assertEqual(self.work.conn.execute('SELECT COUNT(*) FROM job').fetchone()[0], 0)

    def test_api_never_exposes_matches_to_unapproved_readers(self):
        for key in ('other', 'limited', 'noresults', 'noaccess'):
            response = self.get(key)
            self.assertIn(response.status_code, (403, 404))
            self.assertNotIn('192.0.2.', json.dumps(response.json()))
        for kwargs in (dict(want=0), dict(max_items=4), dict(min_valid_seconds=-1),
                       dict(countries='ZZ'), dict(profile_revision=2), dict(workers=10)):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.get(**kwargs).status_code, 400)

    def test_normal_cli_can_return_a_partial_answer_with_no_job(self):
        text = StringIO()
        with redirect_stdout(text), redirect_stderr(StringIO()):
            code = __main__.main(['quick-find','--cached-only','--data',str(self.home),'--collection',self.group,
                                  '--profile','personal','--want','3','--min-valid-seconds','400','--json'])
        self.assertEqual(code, 1, text.getvalue())
        data = json.loads(text.getvalue())
        self.assertEqual((data['found'], data['reused'], data['requests']), (1, 1, 0))
        self.assertEqual(data['items'][0]['country'], 'NL')
        self.assertEqual(self.work.conn.execute('SELECT COUNT(*) FROM job').fetchone()[0], 0)
