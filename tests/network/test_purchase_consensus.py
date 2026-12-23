"""Private purchase cross-checks from temporary, synthetic local files only."""
from contextlib import closing
import gzip
import json
import os
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.network import facts
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import purchase_history as purchase
from tests.proxies.providers import test_purchase_network as fixture


SECOND = 'PROXY_WORKBENCH_PURCHASE_NETWORK_FACTS'
ALT = """network,asn,as_name,network_type,as_type,is_residential
192.0.2.0/25,64496,Private-Other,,isp,true
192.0.2.128/25,64497,Private-Other,mobile,isp,
2001:db8::/64,64498,Private-Other,hosting,hosting,
198.51.100.0/24,64499,Private-Other,,isp,
"""


class PurchaseConsensus(unittest.TestCase):
    add = fixture.PurchaseNetwork.add
    clean = fixture.PurchaseNetwork.clean

    def setUp(self):
        # The fixture installs offline_network and an in-memory personal index.
        fixture.PurchaseNetwork.setUp(self)
        self.second = self.home / 'Private-Second.csv'
        self.second.write_text(ALT, encoding='utf-8')
        self.enterContext(patch.dict(os.environ, {SECOND: str(self.second)}))
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected connection')))

    def report(self, *, connections=None, lookup=None, **fields):
        request = {**fixture.REQUEST, 'network_type': 'residential', **fields}
        return self.clean(purchase.build(connections or [self.conn], request, now=fixture.NOW,
                                         asn_lookup=lookup, public_conn=self.public))

    def assert_unknown(self, result, state):
        self.assertEqual(result['network']['crosscheck'],
                         dict(state=state, agreed=0, disputed=0, unknown=len(result['items'])))
        self.assertTrue(all(item['network_crosscheck'] == 'unknown' for item in result['items']))

    def test_order_and_primary_evidence_are_preserved_across_stores_and_logins(self):
        other = self.enterContext(closing(personal._connect(':memory:')))
        for endpoint in (fixture.FIRST, fixture.FIRST, fixture.SECOND, fixture.THIRD,
                         'http://192.0.2.200:8080', 'http://example.invalid:8000',
                         'http://198.51.100.5:8080', 'http://203.0.113.1:8000'):
            self.add(endpoint)
        self.add(fixture.THIRD, conn=other)
        stores = [self.conn, other, self.conn]
        for conn in (self.conn, other, self.public):
            conn.execute('PRAGMA query_only=ON')
        with patch.dict(os.environ, {SECOND: ''}):
            baseline = self.report(connections=stores, public_overlap=True)
        with patch.object(facts, 'lookup_types', wraps=facts.lookup_types) as lookup:
            actual = self.report(connections=stores, public_overlap=True)
        self.assertEqual(lookup.call_count, 2)
        self.assertEqual(lookup.call_args_list[0].args[0], lookup.call_args_list[1].args[0])
        self.assertEqual(actual['network'].pop('crosscheck'), dict(state='ready', agreed=3, disputed=3, unknown=3))
        self.assertEqual([x.pop('network_crosscheck') for x in actual['items']],
                         ['agreed'] * 3 + ['disputed'] * 2 + ['unknown'] * 3 + ['disputed'])
        self.assertEqual(actual, baseline)

    def test_optional_only_and_no_client_file_selection(self):
        self.add(fixture.FIRST)
        with patch.object(facts.NetworkFacts, 'from_file', side_effect=AssertionError('unexpected read')):
            self.assertNotIn('network', self.report(network_type=''))
            self.assertNotIn('network', self.report(network_type='', public_overlap=True))
            with self.assertRaisesRegex(purchase.PurchaseError, '^invalid_request$'):
                self.report(crosscheck=str(self.second))
        with patch.dict(os.environ, {SECOND: ''}):
            result = self.report()
            self.assertNotIn('crosscheck', result['network'])
            self.assertNotIn('network_crosscheck', result['items'][0])

    def test_same_file_hardlink_copy_and_recompressed_copy_are_not_independent(self):
        self.add(fixture.FIRST)
        hardlink = self.home / 'Private-Hardlink.csv'
        hardlink.hardlink_to(self.file)
        self.second.write_bytes(self.file.read_bytes())
        compressed = self.home / 'Private-Copy.csv.gz'
        compressed.write_bytes(gzip.compress(self.file.read_bytes()))
        for candidate in (self.file, hardlink, self.second, compressed):
            with self.subTest(candidate=candidate.name), patch.dict(os.environ, {SECOND: str(candidate)}):
                data = self.report()
                self.assert_unknown(data, 'duplicate')
                self.assertEqual(data['network']['matched'], 1)

    def test_unknown_for_ambiguous_evidence_or_shared_asn_fallback_but_explicit_isp_can_agree(self):
        self.add('http://198.51.100.2:3128')
        self.add(fixture.FIRST)
        self.second.write_text(ALT.replace(',,isp,true', ',mobile,isp,true'))
        report = self.report()
        self.assert_unknown(report, 'ready')
        self.assertEqual([i['network_type'] for i in report['items']], ['isp', 'residential'])
        self.file.write_text(fixture.DATA.replace(',,isp', ',isp,isp'))
        self.assert_unknown(self.report(), 'ready')
        self.second.write_text(ALT.replace(',,isp,\n', ',isp,isp,\n'))
        report = self.report(network_type='isp')
        self.assertEqual(report['network']['crosscheck'], dict(state='ready', agreed=2, disputed=0, unknown=0))
        self.assertEqual(report['items'][0]['network_crosscheck'], 'agreed')
        self.assertEqual(report['items'][1]['network_match'], 'mismatched')
        self.assert_unknown(self.report(lookup=lambda _: {'asn': 64511}), 'ready')

    def test_malformed_missing_untrusted_and_oversized_secondary_do_not_affect_primary(self):
        self.add(fixture.FIRST)
        links = []
        if os.name != 'nt':
            link = self.home / 'Private-Symlink.csv'
            link.symlink_to(self.file)
            links.append(link)
        for candidate in ('relative.csv', 'https://example.invalid/facts.csv', '//host/path', self.home,
                          self.home / 'missing.csv', *links):
            with self.subTest(candidate=str(candidate)), patch.dict(os.environ, {SECOND: str(candidate)}):
                result = self.report()
                self.assert_unknown(result, 'unavailable')
                self.assertEqual(result['items'][0]['network_type'], 'residential')
        for bad in (b'private-marker', b'\xff', ALT.encode() + b'192.0.2.0/25,,Private-Label,,,\n'):
            self.second.write_bytes(bad)
            self.assert_unknown(self.report(), 'unavailable')
        self.second.write_text(ALT)
        with patch.object(facts, 'MAX_ROWS', 1):
            self.assert_unknown(self.report(), 'unavailable')
        with patch.dict(os.environ, {facts.ENV_NAME:''}):
            self.assert_unknown(self.report(), 'unavailable')

    def test_both_files_changed_during_secondary_parse_are_not_one_snapshot(self):
        self.add(fixture.FIRST)
        original, _ = facts.configured()
        self.assertEqual(original.lookup('192.0.2.5'),
                         dict(asn=64496, org='Private-Organization', network_type='residential'))
        read_lines = facts._lines

        def replaced(stream, deadline):
            yield from read_lines(stream, deadline)
            if stream.name == str(self.second):
                self.file.write_text(fixture.DATA.replace('residential,isp', 'mobile,isp'))
                self.second.write_text(ALT.replace(',,isp,true', ',mobile,isp,'))

        with patch.object(facts, '_lines', side_effect=replaced):
            self.assert_unknown(self.report(), 'unavailable')
        refreshed = self.report()
        self.assertEqual(refreshed['items'][0]['network_type'], 'mobile')
        self.assertEqual(refreshed['items'][0]['network_crosscheck'], 'agreed')

    def test_file_swaps_during_either_lookup_cannot_create_false_agreement(self):
        self.add(fixture.FIRST)
        lookup = facts.lookup_types
        for changes in ((self.second,), (self.file,), (self.file, self.second)):
            for trigger in (1, 2):
                with self.subTest(changed=len(changes), trigger=trigger):
                    self.file.write_text(fixture.DATA)
                    self.second.write_text(ALT)
                    calls = []

                    def swap(*args, **kwargs):
                        result = lookup(*args, **kwargs)
                        calls.append(True)
                        if len(calls) == trigger:
                            for path in changes:
                                before = path.stat()
                                replacement = self.home / 'new.csv'
                                replacement.write_bytes(path.read_bytes())
                                os.utime(replacement, ns=(before.st_atime_ns, before.st_mtime_ns))
                                replacement.replace(path)
                        return result

                    with patch.object(facts, 'lookup_types', side_effect=swap):
                        report = self.report()
                    self.assert_unknown(report, 'unavailable')
                    self.assertEqual(report['network']['state'], 'error' if self.file in changes else 'ready')
                    self.assertEqual(self.report()['items'][0]['network_crosscheck'], 'agreed')

    def test_empty_batch_and_runtime_configuration_change(self):
        self.assertEqual(self.report()['network']['crosscheck'], dict(state='ready', agreed=0, disputed=0, unknown=0))
        self.add(fixture.FIRST)

        def changed(_):
            os.environ[SECOND] = str(self.file)
            return {'asn': 64496}

        result = self.report(lookup=changed)
        self.assert_unknown(result, 'unavailable')
        self.assertEqual(result['items'][0]['network_match'], 'matched')
