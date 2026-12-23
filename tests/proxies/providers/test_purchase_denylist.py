"""Synthetic offline tests for optional local IP/CIDR denylist overlap in purchase-history/1."""
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.proxies.providers import purchase_denylist, purchase_history
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
PROVIDER = 'Private-Supplier'
SECRET = 'Synthetic-Secret-Marker'
LOGIN = 'Synthetic-Login'
NOTE = 'Synthetic-Note'


class PurchaseDenylistTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected connect')))
        self.enterContext(patch.object(socket.socket, 'connect_ex', side_effect=AssertionError('unexpected connect_ex')))
        self.enterContext(patch.object(personal_check, 'check_one', side_effect=AssertionError('unexpected check')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(
            self.home, system_vault_factory=secrets.MemoryVault)))
        self.started = time.time() - 60
        self.markers = [
            PROVIDER, SECRET, LOGIN, NOTE, str(self.home),
            '192.0.2.', '198.51.100.', '203.0.113.', '2001:db8', '::ffff:',
            '/24', '/28', '/48', '/96',
            'http://', 'https://', 'socks5://', 'example.invalid',
            'denylist.txt', purchase_denylist.ENV_NAME, 'bad-rule',
            'clean', 'reputation', 'exit',
        ]

    def _with_creds(self, endpoint, login=LOGIN, secret=SECRET):
        scheme, sep, authority = endpoint.partition('://')
        self.assertEqual(sep, '://')
        return f'{scheme}://{login}:{secret}@{authority}'

    def add_access(self, endpoint, *, storage='system', provider=PROVIDER, login=LOGIN):
        preview = self.desk.handle('preview', {'text': self._with_creds(endpoint, login=login)})
        self.assertIsNotNone(preview.get('ticket'), preview)
        result = self.desk.handle('import', dict(
            ticket=preview['ticket'], storage=storage, provider=provider, note=NOTE))
        key = result['items'][-1]['id']
        self.markers.extend([key, db.endpoint_id(endpoint)])
        return key

    def desk_report(self, *, until=None, **extra):
        until = time.time() if until is None else until
        payload = dict(
            provider=PROVIDER,
            purchased_from=self.started,
            purchased_until=until,
            checks_from=self.started,
            checks_until=until,
            refund_until=until + 3600,
        )
        payload.update(extra)
        data = self.desk.handle('purchase-history', payload)
        return self.assert_anonymous(data)

    def assert_anonymous(self, result):
        rendered = json.dumps(result, allow_nan=False)
        for marker in self.markers:
            self.assertNotIn(marker, rendered)
        return result

    def assert_invariants(self, result):
        overlap = result['blacklist_overlap']
        self.assertEqual(overlap['scope'], 'local_entry_ip_cidr')
        total = (overlap['matched'] + overlap['not_listed'] + overlap['unknown_ip']
                 + overlap['incomplete'] + overlap['no_data'])
        self.assertEqual(total, len(result['items']))
        self.assertEqual(overlap['families']['ipv4']['matched'] + overlap['families']['ipv6']['matched'],
                         overlap['matched'])
        self.assertEqual(overlap['families']['ipv4']['not_listed'] + overlap['families']['ipv6']['not_listed'],
                         overlap['not_listed'])
        for item in result['items']:
            self.assertIn(item['blacklist_overlap'], purchase_denylist.ITEM_STATES)

    def test_opt_in_backward_compatibility_and_strict_request_validation(self):
        self.add_access('http://192.0.2.5:8080')
        until = time.time()
        with patch.object(purchase_denylist, 'evaluate', side_effect=AssertionError('unexpected denylist read')):
            baseline = self.desk_report(until=until)
            explicit_false = self.desk_report(until=until, blacklist_overlap=False)
        for key in ('generated_at', 'refund'):
            baseline.pop(key, None)
            explicit_false.pop(key, None)
        self.assertEqual(baseline, explicit_false)
        self.assertNotIn('blacklist_overlap', baseline)
        self.assertNotIn('blacklist_overlap', baseline['conditions'])
        self.assertNotIn('blacklist_overlap', baseline['items'][0])

        for bad in (None, 0, 1, 'true', [], {}):
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.desk.handle('purchase-history', dict(
                    provider=PROVIDER, purchased_from=self.started, purchased_until=time.time(),
                    checks_from=self.started, checks_until=time.time(),
                    refund_until=time.time() + 60, blacklist_overlap=bad))

        for field in ('denylist', 'denylist_file', 'denylist_path', 'blacklist_file', 'path', 'file'):
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.desk.handle('purchase-history', dict(
                    provider=PROVIDER, purchased_from=self.started, purchased_until=time.time(),
                    checks_from=self.started, checks_until=time.time(),
                    refund_until=time.time() + 60, blacklist_overlap=True, **{field: str(self.home / 'denylist.txt')}))

    def test_real_personal_desk_handle_matches_ipv4_ipv6_cidr_mapped_and_unknown_ip(self):
        rules = '\n'.join([
            '# local synthetic denylist',
            '192.0.2.7',
            '192.0.2.32/28',
            '2001:db8:20::1',
            '2001:db8:40::/48',
            '::ffff:198.51.100.0/120',
            'http://203.0.113.10:8080',
        ]) + '\n'
        (self.home / 'denylist.txt').write_text(rules, encoding='utf-8')

        expected = [
            ('http://192.0.2.7:8080', 'matched'),
            ('http://192.0.2.31:8080', 'not_listed'),
            ('http://192.0.2.32:8080', 'matched'),
            ('http://192.0.2.47:8080', 'matched'),
            ('http://192.0.2.48:8080', 'not_listed'),
            ('socks5://[0:0:0:0:0:ffff:192.0.2.7]:1080', 'matched'),
            ('http://198.51.100.55:8080', 'matched'),
            ('http://203.0.113.10:8080', 'not_listed'),
            ('https://[2001:0db8:0020:0000:0000:0000:0000:0001]:8443', 'matched'),
            ('https://[2001:db8:40::99]:8443', 'matched'),
            ('https://[2001:db8:99::1]:8443', 'not_listed'),
            ('http://proxy.example.invalid:8080', 'unknown_ip'),
        ]
        for endpoint, _ in expected:
            self.add_access(endpoint)

        until = time.time()
        baseline = self.desk_report(until=until)
        with patch.dict(os.environ, {purchase_denylist.ENV_NAME: ''}):
            data = self.desk_report(until=until, blacklist_overlap=True)

        self.assert_invariants(data)
        self.assertEqual(data['conditions']['blacklist_overlap'], True)
        self.assertEqual(
            data['blacklist_overlap'],
            dict(
                state='ready',
                error=None,
                scope='local_entry_ip_cidr',
                matched=7,
                not_listed=4,
                unknown_ip=1,
                incomplete=0,
                no_data=0,
                families=dict(ipv4=dict(matched=5, not_listed=3), ipv6=dict(matched=2, not_listed=1)),
                unique_ips=dict(matched=6, not_listed=4),
            ),
        )
        self.assertEqual([item['blacklist_overlap'] for item in data['items']],
                         [status for _, status in expected])

        stripped = dict(data)
        stripped.pop('blacklist_overlap')
        stripped.pop('generated_at', None)
        stripped.pop('refund', None)
        baseline.pop('generated_at', None)
        baseline.pop('refund', None)
        stripped['conditions'] = {k: v for k, v in stripped['conditions'].items() if k != 'blacklist_overlap'}
        stripped['items'] = [{k: v for k, v in item.items() if k != 'blacklist_overlap'} for item in stripped['items']]
        self.assertEqual(stripped, baseline)

    def test_no_double_counting_across_overlapping_rules_logins_and_duplicate_stores(self):
        rules = '\n'.join([
            '192.0.2.5',
            '192.0.2.5',
            '192.0.2.0/24',
            '192.0.2.0/25',
            '::ffff:192.0.2.5',
        ]) + '\n'
        (self.home / 'denylist.txt').write_text(rules, encoding='utf-8')
        for endpoint in (
            'http://192.0.2.5:8080',
            'socks5://192.0.2.5:1080',
            'http://[::ffff:192.0.2.5]:9000',
            'http://198.51.100.1:8080',
            'socks5://198.51.100.1:1080',
        ):
            self.add_access(endpoint)

        data = self.desk_report(blacklist_overlap=True)
        self.assert_invariants(data)
        self.assertEqual(
            data['blacklist_overlap'],
            dict(
                state='ready',
                error=None,
                scope='local_entry_ip_cidr',
                matched=3,
                not_listed=2,
                unknown_ip=0,
                incomplete=0,
                no_data=0,
                families=dict(ipv4=dict(matched=3, not_listed=2), ipv6=dict(matched=0, not_listed=0)),
                unique_ips=dict(matched=1, not_listed=1),
            ),
        )

        other = self.enterContext(closing(personal._connect(':memory:')))
        other.execute("INSERT INTO endpoints VALUES(?, ?)", (db.endpoint_id('http://192.0.2.5:8080'),
                                                            'http://192.0.2.5:8080'))
        other.execute("INSERT INTO accesses VALUES('x1',?,'basic','v',1,?,NULL)",
                      (db.endpoint_id('http://192.0.2.5:8080'), self.started + 1))
        other.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                      "VALUES('x1',1,?,'', '',0)", (PROVIDER,))
        self.desk._db['system'].execute('PRAGMA query_only=ON')
        other.execute('PRAGMA query_only=ON')
        with patch.dict(os.environ, {purchase_denylist.ENV_NAME: str(self.home / 'denylist.txt')}):
            pooled = self.assert_anonymous(purchase_history.build(
                [self.desk._db['system'], other, self.desk._db['system']],
                dict(provider=PROVIDER, purchased_from=self.started, purchased_until=time.time(),
                     checks_from=self.started, checks_until=time.time(), refund_until=time.time() + 60,
                     blacklist_overlap=True),
                now=time.time(),
            ))
        self.assert_invariants(pooled)
        self.assertEqual(pooled['summary']['items'], 6)
        self.assertEqual(pooled['blacklist_overlap']['matched'], 4)
        self.assertEqual(pooled['blacklist_overlap']['unique_ips'], dict(matched=1, not_listed=1))

    def test_missing_empty_corrupt_and_session_only_states_are_distinct(self):
        self.add_access('http://192.0.2.5:8080')
        self.add_access('http://proxy.example.invalid:8080')

        with patch.dict(os.environ, {purchase_denylist.ENV_NAME: ''}):
            missing = self.desk_report(blacklist_overlap=True)
        self.assert_invariants(missing)
        self.assertEqual(missing['blacklist_overlap']['state'], 'missing')
        self.assertIsNone(missing['blacklist_overlap']['error'])
        self.assertEqual(missing['blacklist_overlap']['no_data'], 2)
        self.assertEqual([i['blacklist_overlap'] for i in missing['items']], ['no_data', 'no_data'])

        # Session-only desk (no personal.sqlite3 file) without env var reports missing without guessing CWD.
        session_home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        session_desk = self.enterContext(closing(personal.PersonalDesk(
            session_home, system_vault_factory=lambda: None)))
        preview = session_desk.handle('preview', {'text': self._with_creds('http://192.0.2.5:8080')})
        self.assertIsNotNone(preview.get('ticket'), preview)
        session_desk.handle('import', dict(ticket=preview['ticket'], storage='session', provider=PROVIDER, note=NOTE))
        with patch.dict(os.environ, {purchase_denylist.ENV_NAME: ''}):
            session_missing = self.assert_anonymous(session_desk.handle('purchase-history', dict(
                provider=PROVIDER, purchased_from=self.started, purchased_until=time.time(),
                checks_from=self.started, checks_until=time.time(),
                refund_until=time.time() + 60, blacklist_overlap=True)))
        self.assertEqual(session_missing['blacklist_overlap']['state'], 'missing')
        self.assertEqual(session_missing['items'][0]['blacklist_overlap'], 'no_data')

        denylist_file = self.home / 'denylist.txt'
        for empty_text in ('', '# comment only\n\n', 'http://192.0.2.5:8080\n'):
            denylist_file.write_text(empty_text, encoding='utf-8')
            empty_report = self.desk_report(blacklist_overlap=True)
            self.assert_invariants(empty_report)
            self.assertEqual(empty_report['blacklist_overlap']['state'], 'empty')
            self.assertIsNone(empty_report['blacklist_overlap']['error'])
            self.assertEqual(empty_report['blacklist_overlap']['no_data'], 2)
            self.assertEqual([i['blacklist_overlap'] for i in empty_report['items']], ['no_data', 'no_data'])

        for bad_bytes, expected_error in (
            (b'192.0.2.0/24\nbad-rule\n', 'invalid_rules'),
            (b'192.0.2.0/33\n', 'invalid_rules'),
            (b'fe80::1%eth0\n', 'invalid_rules'),
            (b'\xff\xfe', 'invalid_encoding'),
            (b'192.0.2.0/24\x00\n', 'invalid_encoding'),
        ):
            denylist_file.write_bytes(bad_bytes)
            corrupt = self.desk_report(blacklist_overlap=True)
            self.assert_invariants(corrupt)
            self.assertEqual(corrupt['blacklist_overlap']['state'], 'corrupt')
            self.assertEqual(corrupt['blacklist_overlap']['error'], expected_error)
            self.assertEqual(corrupt['blacklist_overlap']['incomplete'], 2)
            self.assertEqual([i['blacklist_overlap'] for i in corrupt['items']], ['incomplete', 'incomplete'])

    def test_env_path_validation_symlinks_limits_and_toctou(self):
        self.add_access('http://192.0.2.5:8080')
        target = self.home / 'custom-list.txt'
        target.write_text('192.0.2.5\n', encoding='utf-8')

        with patch.dict(os.environ, {purchase_denylist.ENV_NAME: str(target)}):
            ready = self.desk_report(blacklist_overlap=True)
        self.assertEqual(ready['blacklist_overlap']['state'], 'ready')
        self.assertEqual(ready['blacklist_overlap']['matched'], 1)

        bad_paths = [
            ('relative.txt', 'invalid_path'),
            ('https://example.invalid/denylist.txt', 'invalid_path'),
            ('//host/share/denylist.txt', 'invalid_path'),
            (str(self.home), 'invalid_file'),
        ]
        if os.name != 'nt':
            link = self.home / 'link.txt'
            link.symlink_to(target)
            bad_paths.append((str(link), 'invalid_file'))
        for candidate, code in bad_paths:
            with self.subTest(candidate=candidate), patch.dict(
                os.environ, {purchase_denylist.ENV_NAME: candidate}
            ):
                res = self.desk_report(blacklist_overlap=True)
                self.assertEqual(res['blacklist_overlap']['state'], 'corrupt')
                self.assertEqual(res['blacklist_overlap']['error'], code)
                self.assertEqual(res['items'][0]['blacklist_overlap'], 'incomplete')

        with patch.dict(os.environ, {purchase_denylist.ENV_NAME: str(target)}):
            with patch.object(purchase_denylist, 'MAX_BYTES', 4):
                over_bytes = self.desk_report(blacklist_overlap=True)
            self.assertEqual(over_bytes['blacklist_overlap']['error'], 'file_limit')

            target.write_text('192.0.2.5\n192.0.2.6\n', encoding='utf-8')
            with patch.object(purchase_denylist, 'MAX_RULES', 1):
                over_rules = self.desk_report(blacklist_overlap=True)
            self.assertEqual(over_rules['blacklist_overlap']['error'], 'rule_limit')

            target.write_text('192.0.2.5\n', encoding='utf-8')
            orig_contains = purchase_denylist.IpDenylist.contains

            def swap_during_eval(denylist_obj, ip):
                target.write_text('198.51.100.5\n', encoding='utf-8')
                return orig_contains(denylist_obj, ip)

            with patch.object(purchase_denylist.IpDenylist, 'contains', swap_during_eval):
                changed = self.desk_report(blacklist_overlap=True)
            self.assertEqual(changed['blacklist_overlap']['state'], 'corrupt')
            self.assertEqual(changed['blacklist_overlap']['error'], 'file_changed')
            self.assertEqual(changed['blacklist_overlap']['unique_ips'], dict(matched=0, not_listed=0))
            self.assertEqual(changed['items'][0]['blacklist_overlap'], 'incomplete')

    def test_corrupt_store_endpoint_and_combined_comparisons(self):
        conn = self.enterContext(closing(personal._connect(':memory:')))
        good_ep = 'http://192.0.2.5:8080'
        host_ep = 'http://proxy.example.invalid:8080'
        cred_ep = f'http://{LOGIN}:{SECRET}@192.0.2.5:8080'
        conn.execute("INSERT INTO endpoints VALUES(?,?)", (db.endpoint_id(good_ep), good_ep))
        conn.execute("INSERT INTO endpoints VALUES(?,?)", (db.endpoint_id(host_ep), host_ep))
        conn.execute("INSERT INTO endpoints VALUES('bad-id',?)", ('http://192.0.2.99:8080',))
        conn.execute("INSERT INTO endpoints VALUES(?,?)", (db.endpoint_id(cred_ep), cred_ep))
        conn.execute('PRAGMA foreign_keys=OFF')
        for idx, ep_id in enumerate((db.endpoint_id(good_ep), db.endpoint_id(host_ep),
                                     'bad-id', db.endpoint_id(cred_ep), 'missing-ep'), 1):
            conn.execute("INSERT INTO accesses VALUES(?,?,'none',NULL,1,?,NULL)",
                         (f'k{idx}', ep_id, NOW - 100 + idx))
            conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                         "VALUES(?,1,?,?,?,0)", (f'k{idx}', PROVIDER, NOTE, '2027-01-20'))
        conn.execute('PRAGMA query_only=ON')

        list_file = self.home / 'list.txt'
        list_file.write_text('192.0.2.5\n', encoding='utf-8')
        facts_file = self.home / 'facts.csv'
        facts_file.write_text('network,asn,as_name,network_type,as_type\n192.0.2.0/24,64496,Private-Org,residential,isp\n')

        with patch.dict(os.environ, {network_facts.ENV_NAME: str(facts_file)}):
            self.addCleanup(network_facts._cached.cache_clear)
            result = self.assert_anonymous(purchase_history.build(
                [conn],
                dict(provider=PROVIDER, purchased_from=NOW - 200, purchased_until=NOW - 1,
                     checks_from=NOW - 200, checks_until=NOW, renewal_days=7,
                     network_type='residential', blacklist_overlap=True),
                now=NOW,
                denylist_path=list_file,
            ))
        self.assert_invariants(result)
        self.assertEqual([i['blacklist_overlap'] for i in result['items']],
                         ['matched', 'unknown_ip', 'incomplete', 'incomplete', 'incomplete'])
        self.assertEqual(result['blacklist_overlap']['incomplete'], 3)
        self.assertEqual(result['network']['matched'], 1)

        empty_batch = self.assert_anonymous(purchase_history.build(
            [conn],
            dict(provider='Nobody', purchased_from=NOW - 200, purchased_until=NOW - 1,
                 checks_from=NOW - 200, checks_until=NOW, refund_until=NOW, blacklist_overlap=True),
            now=NOW,
            denylist_path=list_file,
        ))
        self.assertEqual(empty_batch['items'], [])
        self.assertEqual(empty_batch['blacklist_overlap']['state'], 'ready')
        self.assertEqual(empty_batch['blacklist_overlap']['matched'], 0)


if __name__ == '__main__':
    unittest.main()
