"""Schema 21 on disposable databases. No connection to a remote service."""
from contextlib import closing
from dataclasses import replace
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip, observations as observation_geo
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.gateway.rotation import pools
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.base.storage.test_area_ddl_migration import migrate_upto


class Geography(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / db.DB_FILENAME
        self.address = 'http://192.0.2.1:8080'
        self.ip = '93.184.216.34'
        self.row = dict(proxy=self.address, checked_at=1100, country='DE',
                        anonymity=dict(level='anonymous', checked_at=1101, exit_ip=self.ip))

    def open(self):
        conn = self.enterContext(closing(db.connect(self.path)))
        self.endpoint = db.upsert_endpoint(conn, self.address)
        conn.commit()
        return conn

    def countries(self, code):
        path = geoip.default_path(self.home)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt', encoding='utf8') as file:
            file.write(f'{self.ip},{self.ip},{code}\n')

    def observe(self, conn, *, job=None, row=None, provider=None, snapshot=None):
        return proxytool.record_observation(
            conn, self.row if row is None else row, job_id=job, endpoint_id=self.endpoint,
            access=proxytool.PUBLIC_ACCESS, profile='fixture', profile_revision=1,
            provider_of=provider, _location=snapshot)

    def test_database_from_20_keeps_old_measurements_and_derives_real_quota(self):
        migrate_upto(self.path, 20)
        old = self.open()
        store = pools.PoolStore(old)
        store.create('mine', collection_id=db.PUBLIC_COLLECTION_ID, profile_id='fixture',
                     policy={'quota': {'exit_ip': 1}})
        identifier = self.observe(old)
        old.commit()
        original = old.execute('SELECT verdict FROM observations').fetchone()[0]
        old.close()
        self.countries('NL')
        receipt = db.migrate(self.path)
        self.assertEqual(receipt.previous_version, 20)
        self.assertEqual(db.probe(receipt.backup.path)[0], 20)
        conn = self.open()
        self.assertEqual(tuple(conn.execute('SELECT verdict,exit_ip,exit_country FROM observations WHERE id=?',
                                            (identifier,)).fetchone()), (original, None, None))
        basis = 'SELECT quota_basis FROM pools WHERE id=?'
        self.assertEqual(conn.execute(basis, ('mine',)).fetchone()[0], 'exit_ips')
        owner = pools.PoolStore(conn)
        owner.set_policy('mine', {})
        self.assertEqual(conn.execute(basis, ('mine',)).fetchone()[0], 'endpoints')
        owner.create('new', collection_id=db.PUBLIC_COLLECTION_ID, profile_id='fixture',
                     policy={'quota': {'exit_ip': 2}})
        self.assertEqual(conn.execute(basis, ('new',)).fetchone()[0], 'exit_ips')
        self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_geoip_is_frozen_per_batch_and_entry_is_not_exit(self):
        db.migrate(self.path)
        conn = self.open()
        self.countries('NL')
        snapshot = observation_geo.Snapshot(conn)
        with patch.object(geoip.CountryDB, 'from_file', wraps=geoip.CountryDB.from_file) as read:
            self.observe(conn, snapshot=snapshot,
                         provider=lambda _: dict(org='Example Hosting', asn=64500, hosting=True))
            self.countries('FR')
            self.observe(conn, snapshot=snapshot)
            self.assertEqual(read.call_count, 1)
        self.observe(conn)
        self.assertEqual([tuple(r) for r in conn.execute(
            'SELECT exit_ip,exit_country,exit_country_source,exit_country_at FROM observations ORDER BY rowid')],
            [(self.ip, c, 'observed_exit', 1101) for c in ('NL', 'NL', 'FR')])
        self.assertEqual(tuple(conn.execute('SELECT hosting,hosting_basis,provider FROM endpoints WHERE id=?',
                                            (self.endpoint,)).fetchone()), (1, 'org_name_heuristic', None))

    def test_absence_invalid_and_conflicting_evidence_remain_unknown(self):
        db.migrate(self.path)
        conn = self.open()
        for row in (dict(self.row, anonymity=None), dict(self.row, exit_ip='93.184.216.35'),
                    dict(self.row, anonymity=dict(self.row['anonymity'], code='JUDGE_UNVERIFIED')),
                    dict(self.row, anonymity=dict(self.row['anonymity'], exit_ip='fe80::1%lo')),
                    dict(self.row, anonymity=dict(self.row['anonymity'], checked_at=True))):
            self.observe(conn, row=row)
        self.assertFalse(conn.execute('SELECT 1 FROM observations WHERE exit_ip IS NOT NULL').fetchone())
        self.observe(conn)
        last = conn.execute('SELECT exit_ip,exit_country,exit_country_at FROM observations ORDER BY rowid DESC').fetchone()
        self.assertEqual(tuple(last), (self.ip, None, None))

    def test_private_history_is_scoped_before_limit(self):
        db.migrate(self.path)
        conn = self.open()
        self.countries('NL')
        store = jobs.JobStore(conn)
        own = store.submit('check', jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1), [jobs.QueueItem(self.endpoint)])
        other = store.submit('check', jobs.Scope('other', 'fixture', 1), [jobs.QueueItem(self.endpoint)])
        first = self.observe(conn, job=own.id)
        self.observe(conn, job=other.id)
        self.observe(conn)
        conn.commit()
        keys = FakeKeys([ADMIN, replace(ADMIN, key_id='restricted', collections=(db.PUBLIC_COLLECTION_ID,))])
        service = api.WorkbenchService(self.home)
        client = apiv1.ApiV1(service, keys)
        row = dict(web_support.measurement(self.address), endpoint_id=self.endpoint,
                   collection_id=db.PUBLIC_COLLECTION_ID)
        web_support.publish_generation(self.home, [row], 'fixture', extra={'schema_version': 1})
        path = f'/v1/results/{self.endpoint}/observations'
        reply = get(client, path, key='restricted')
        self.assertEqual(reply.status_code, 200, reply.json())
        self.assertEqual([(r['id'], r['exit_country']) for r in reply.json()['items']], [(first, 'NL')])
        self.assertEqual(len(get(client, path, key=ADMIN.key_id).json()['items']), 3)
