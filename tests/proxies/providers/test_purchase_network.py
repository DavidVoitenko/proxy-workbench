"""Anonymous purchase review using synthetic local network labels and public membership."""
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.providers import purchase_history
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


NOW = 1_800_000_000
REQUEST = dict(provider='Private-Supplier', purchased_from=NOW-1000, purchased_until=NOW-1,
               checks_from=NOW-1000, checks_until=NOW, renewal_days=7)
DATA = """network,asn,as_name,network_type,as_type
192.0.2.0/25,64496,Private-Organization,residential,isp
192.0.2.128/25,64497,Private-Organization,hosting,hosting
2001:db8::/64,64498,Private-Organization,mobile,isp
198.51.100.0/24,64499,Private-Organization,,isp
"""
FIRST = 'http://192.0.2.5:8080'
SECOND = 'socks5://192.0.2.5:8080'
THIRD = 'https://[2001:db8::1]:8000'


class PurchaseNetwork(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / 'Private-File.csv'
        self.file.write_text(DATA)
        self.enterContext(patch.dict(os.environ, {network_facts.ENV_NAME:str(self.file)}))
        self.addCleanup(network_facts._cached.cache_clear)
        checker = self.enterContext(patch.object(personal_check, 'check_one', side_effect=AssertionError))
        self.addCleanup(checker.assert_not_called)
        self.conn = self.enterContext(closing(personal._connect(':memory:')))
        self.markers = ['Private-', '192.0.2.', '198.51.100.', '2001:db8', '"asn"', '"org"',
                        'example.invalid', str(self.home), 'http://', 'https://', 'socks5://']
        self.public = self.enterContext(closing(proxytool.open_db(self.home / 'test.sqlite3')))
        self.counter = 0

    def add(self, endpoint, *, key=None, conn=None, provider=REQUEST['provider']):
        conn = conn or self.conn
        self.counter += 1
        identifier = key or db.endpoint_id(endpoint)
        self.markers.append(identifier)
        conn.execute('INSERT OR IGNORE INTO endpoints VALUES(?, ?)', (identifier, endpoint))
        name = f'Private-Login-{self.counter}'
        conn.execute("INSERT INTO accesses VALUES(?,?,'basic',?,1,?,NULL)",
                     (name, identifier, f'Private-Secret-{self.counter}', NOW-950+self.counter))
        conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                     "VALUES(?,1,?,'Private-Note','2027-01-15',0)", (name, provider))

    def member(self, endpoint, collection=db.PUBLIC_COLLECTION_ID):
        key = db.upsert_endpoint(self.public, endpoint)
        db.add_member(self.public, collection, key)
        self.markers.append(key)
        return key

    def clean(self, result):
        rendered = json.dumps(result, allow_nan=False)
        for marker in self.markers:
            self.assertNotIn(marker, rendered)
        return result

    def report(self, **fields):
        return self.clean(purchase_history.build([self.conn], dict(REQUEST, **fields), now=NOW,
                                                 public_conn=self.public))

    def test_strict_input_and_default_report_do_not_open_the_network_file(self):
        self.add(FIRST)
        with patch.object(network_facts, 'configured', side_effect=AssertionError):
            before = self.report()
            self.assertEqual(self.report(network_type='', public_overlap=False), before)
            self.assertNotIn('public_overlap', before)
            self.assertNotIn('network', before)
            self.assertNotIn('network_type', before['conditions'])
            self.assertNotIn('network_match', before['items'][0])
            self.assertEqual(self.report(public_overlap=True)['public_overlap']['not_listed'], 1)
            for value in (None, False, 4, ['isp'], 'unknown', 'ISP', 'Private-Marker'):
                with self.assertRaisesRegex(purchase_history.PurchaseError, '^invalid_network_type$'):
                    self.report(network_type=value)
            for value in (None, 0, 'true', [], 'Private-Marker'):
                with self.assertRaisesRegex(purchase_history.PurchaseError, '^invalid_request$'):
                    self.report(public_overlap=value)

    def test_match_mismatch_unknown_across_logins_stores_and_families(self):
        other = self.enterContext(closing(personal._connect(':memory:')))
        for endpoint in (FIRST, FIRST, SECOND, THIRD, 'http://192.0.2.200:8080', 'http://example.invalid:8000',
                         'http://198.51.100.5:8080', 'http://203.0.113.1:8000'):
            self.add(endpoint)
        self.add(FIRST, conn=other)
        self.add(THIRD, provider='Private-Other')
        self.member(FIRST)
        self.member('https://[2001:db8::1]:9000')
        self.member(THIRD, db.create_collection(self.public, 'Private-Collection'))
        for conn in (self.conn, other, self.public):
            conn.execute('PRAGMA query_only=ON')
        statements = []
        self.public.set_trace_callback(statements.append)
        index, _ = network_facts.configured()
        with patch.object(socket, 'getaddrinfo', side_effect=AssertionError) as dns, \
                patch.object(socket.socket, 'connect', side_effect=AssertionError) as connect, \
                patch.object(index, 'lookup', wraps=index.lookup) as lookup:
            data = self.clean(purchase_history.build([self.conn,other,self.conn],
                dict(REQUEST, network_type='residential', public_overlap=True), now=NOW, public_conn=self.public))
        dns.assert_not_called()
        connect.assert_not_called()
        self.assertEqual(lookup.call_count, 5)
        self.assertEqual(len(statements), 1)
        self.assertEqual(data['network'], dict(state='ready', matched=4, mismatched=3, unknown=2))
        self.assertEqual(data['public_overlap'], dict(state='ready', matched=3, not_listed=6, unknown=0))
        self.assertEqual([x['network_type'] for x in data['items']],
                         ['residential']*3 + ['mobile','hosting','unknown','isp','unknown','residential'])
        self.assertEqual([x['network_match'] for x in data['items']],
                         ['matched']*3 + ['mismatched','mismatched','unknown','mismatched','unknown','matched'])
        self.assertEqual([i['item'] for i in data['items'] if i['public_overlap'] == 'matched'], [1,2,9])
        self.assertEqual(data['summary']['unchecked'], 9)
        self.assertTrue(all(i['country'] is None for i in data['items']))

    def test_unknown_when_missing_or_corrupt_instead_of_wrong_type_or_false_absence(self):
        self.add(FIRST, key='Private-Wrong-ID')
        self.add('http://Private-User:Private-Secret@192.0.2.3:8000')
        self.add(THIRD)
        self.add('http://example.invalid:8080')
        self.member(THIRD)
        with patch.dict(os.environ, {network_facts.ENV_NAME:''}):
            data = self.report(network_type='isp', public_overlap=True)
        self.assertEqual(data['network'], dict(state='disabled',matched=0,mismatched=0,unknown=4))
        self.assertEqual(data['public_overlap'], dict(state='ready',matched=1,not_listed=1,unknown=2))
        self.public.execute("UPDATE endpoints SET canonical='http://example.invalid:8000' WHERE id=?",
                            (db.endpoint_id(THIRD),))
        self.assertEqual(self.report(public_overlap=True)['items'][2]['public_overlap'], 'unknown')
        self.public.execute('UPDATE collections SET archived_at=1 WHERE id=?', (db.PUBLIC_COLLECTION_ID,))
        legacy = self.enterContext(closing(sqlite3.connect(':memory:')))
        for public in (self.public, legacy, None):
            data = self.clean(purchase_history.build([self.conn],dict(REQUEST,public_overlap=True),
                                                      now=NOW,public_conn=public))
            self.assertEqual(data['public_overlap'],dict(state='unavailable',matched=0,not_listed=0,unknown=4))

    def test_conflicting_asn_and_replaced_file_do_not_reuse_prior_labels(self):
        self.add(FIRST)
        def conflict(ip):
            return {'asn':64497, 'org':'Private-Marker'}
        data = self.clean(purchase_history.build([self.conn], dict(REQUEST,network_type='residential'),
                                                  now=NOW, asn_lookup=conflict))
        self.assertEqual(data['items'][0]['network_match'], 'unknown')
        self.assertEqual(self.report(network_type='residential')['network']['matched'], 1)
        replacement = self.home / 'new.csv'
        replacement.write_text(DATA.replace('residential,isp', 'mobile,isp'))
        os.utime(replacement, ns=(self.file.stat().st_atime_ns, self.file.stat().st_mtime_ns))
        replacement.replace(self.file)
        self.assertEqual(self.report(network_type='residential')['network']['mismatched'], 1)
        def replace_during_lookup(ip):
            self.file.write_text('Private-Marker')
        data = self.clean(purchase_history.build([self.conn],dict(REQUEST,network_type='mobile'),
                                                now=NOW,asn_lookup=replace_during_lookup))
        self.assertEqual(data['network'],dict(state='error',matched=0,mismatched=0,unknown=1))
        self.assertEqual(self.report(network_type='mobile')['network'],data['network'])

    def test_empty_batch_has_no_implied_mismatch(self):
        data = self.report(network_type='hosting', public_overlap=True)
        self.assertEqual(data['items'], [])
        self.assertEqual(data['network'], dict(state='ready',matched=0,mismatched=0,unknown=0))
        self.assertEqual(data['public_overlap'], dict(state='ready',matched=0,not_listed=0,unknown=0))

    def test_full_batch_needs_one_public_statement_and_preserves_every_numbered_item(self):
        for n in range(500):
            endpoint = f'http://192.0.2.5:{10000+n}'
            self.add(endpoint)
            if n in (0, 249, 499):
                self.member(endpoint)
        statements = []
        self.public.set_trace_callback(statements.append)
        data = self.report(network_type='residential', public_overlap=True)
        self.assertEqual(len(statements), 1)
        self.assertEqual(data['network']['matched'], 500)
        self.assertEqual(data['public_overlap']['matched'], 3)
        self.assertEqual([x['item'] for x in data['items'] if x['public_overlap'] == 'matched'], [1, 250, 500])

    def test_authenticated_desktop_import_and_numbered_report(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        server = self.enterContext(closing(ServerFixture(self.home)))
        server.app.personal._factory = lambda: None
        client = server.client
        started = time.time() - 3
        preview = client.post('/api/personal/preview', json=dict(
            text='http://Private-Login:Private-Password@192.0.2.5:8080')).json()
        saved = client.post('/api/personal/import', json=dict(ticket=preview['ticket'],storage='session',
                              provider=REQUEST['provider'], note='Private-Note')).json()['items']
        self.markers.extend([saved[0]['id'], db.endpoint_id(FIRST)])
        now = time.time()
        body = dict(REQUEST, purchased_from=started, purchased_until=now, checks_from=started,
                    checks_until=now, network_type='residential')
        response = client.post('/api/personal/purchase-history', json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'],'no-store')
        data = self.clean(response.json())
        self.assertEqual(data['network']['matched'],1)
        self.assertEqual(data['items'][0]['network_type'],'residential')
        error = client.post('/api/personal/purchase-history',json=dict(body, network_type='Private-Marker'))
        self.assertEqual(error.status_code,400)
        self.assertEqual(self.clean(error.json())['code'],'invalid_network_type')
