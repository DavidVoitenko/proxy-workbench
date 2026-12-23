"""Only explicit, locally supplied facts may classify private proxy entries."""
import gzip
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import facts, overlap as network_overlap
from tests.network.test_network_overlap import asn, entry
from tests.support.web_support import ServerFixture


HEADER = 'network,asn,as_name,as_type,is_mobile,is_hosting\n'
DATA = HEADER + (
    '2001:db8:0:1::/64,AS64496,Example,isp,true,false\n'
    '192.0.2.128/25,64497,Example,hosting,0,1\n'
    '192.0.2.0/25,AS64498,Example,isp,0,0\n'
    '2001:db8::/64,AS64499,"Mobile Hosting, Inc.",business,,\n'
)
ROWS = [
    entry('A', '192.0.2.1'), entry('A', '192.0.2.1', port=9000),
    entry('A', '192.0.2.255'), entry('B', '2001:db8::55'), entry('B', '2001:db8:0:1::5'),
    entry('B', 'service.invalid'),
]


class NetworkFactTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / 'private-marker.csv'
        self.file.write_text(DATA, encoding='utf-8-sig')
        self.enterContext(patch.dict(os.environ, {facts.ENV_NAME: ''}))
        self.addCleanup(facts._cached.cache_clear)

    def test_explicit_types_and_boundary_lookup_across_families(self):
        index = facts.NetworkFacts.from_file(self.file)
        self.assertEqual(index.rows, 4)
        self.assertEqual(index.lookup('192.0.2.0')['network_type'], 'isp')
        self.assertEqual(index.lookup('192.0.2.127')['network_type'], 'isp')
        self.assertEqual(index.lookup('192.0.2.128')['network_type'], 'hosting')
        self.assertEqual(index.lookup('::ffff:192.0.2.255')['asn'], 64497)
        self.assertEqual(index.lookup('2001:db8::ffff')['network_type'], 'unknown')
        self.assertEqual(index.lookup('2001:db8:0:1:ffff:ffff:ffff:ffff')['network_type'], 'mobile')
        self.assertIsNone(index.lookup('198.51.100.1'))
        self.assertIsNone(index.lookup('2001:db8:0:2::'))
        self.assertIsNone(index.lookup('service.invalid'))
        self.assertIsNone(index.lookup('2001:db8::1%scope'))

    def test_lite_names_and_old_hosting_heuristics_do_not_establish_a_type(self):
        path = self.home / 'lite.csv.gz'
        with gzip.open(path, 'wt', encoding='utf-8') as stream:
            stream.write('network,asn,as_name,country_code\n192.0.2.0/24,AS64496,Cloud Hosting Mobile,DE\n')
        older = geoip.AsnDB([asn('192.0.2.0', '192.0.2.255', 64496, 'Hosting')])
        self.assertTrue(older.lookup('192.0.2.1')['hosting'])
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                os.environ[facts.ENV_NAME] = str(path) if enabled else ''
                data = network_overlap.report(ROWS, older)
                self.assertEqual(data['network_facts']['state'], 'ready' if enabled else 'disabled')
                self.assertEqual(data['network_types'], dict(mobile=0, hosting=0, isp=0, unknown=6))
                self.assertNotIn('residential', json.dumps(data))

    def test_overlap_conflicts_including_duplicates_and_mapped_aliases_fail_the_whole_index(self):
        for prefix in ('192.0.2.0/25', '192.0.2.0/24', '192.0.2.248/29', '::ffff:192.0.2.0/120',
                       '2001:db8::/48', '2001:db8:0:1::1/128'):
            with self.subTest(prefix=prefix):
                self.file.write_text(DATA + prefix + ',AS64511,Other,isp,true,false\n', encoding='utf-8')
                with self.assertRaisesRegex(facts.FactError, 'overlapping_networks'):
                    facts.NetworkFacts.from_file(self.file)

    def test_lookup_uses_the_prebuilt_index_without_rebuilding_a_range_list(self):
        body = ''.join(f'2001:db8::{n:x}/128,AS64496,Example,isp,false,false\n'
                       for n in reversed(range(4096)))
        self.file.write_text(HEADER + body)
        db = facts.NetworkFacts.from_file(self.file)

        class IndexOnly:
            reads = 0

            def __len__(self):
                return len(ranges)

            def __getitem__(self, i):
                self.reads += 1
                return ranges[i]

            def __iter__(self):
                raise AssertionError('linear scan')

        ranges = db._ranges[6]
        tracker = db._ranges[6] = IndexOnly()
        self.assertEqual(db.lookup('2001:db8::abc')['network_type'], 'isp')
        self.assertLessEqual(tracker.reads, 16)

    def test_bad_configuration_does_not_replace_an_existing_asn_mapping(self):
        os.environ[facts.ENV_NAME] = 'relative-private-marker.csv'
        older = geoip.AsnDB([asn('192.0.2.0', '192.0.2.255', 64496, 'Example')])
        report = network_overlap.report(ROWS[:1], older)
        self.assertEqual(report['network_facts']['error'], 'absolute_path_required')
        self.assertTrue(report['incomplete'])
        self.assertEqual(report['asns'], 1)
        self.assertEqual(report['network_types']['unknown'], 1)
        self.assertNotIn('private-marker', json.dumps(report))

    def test_malformed_data_never_echoes_input_or_file_path(self):
        for value, code in (
                ('as_name,asn\n', 'invalid_header'),
                (HEADER.replace('as_type', 'is_mobile'), 'invalid_header'),
                (HEADER, 'empty_file'),
                (HEADER + '192.0.2.0/24,1,private-marker\n', 'invalid_columns'),
                (DATA.replace('192.0.2.0/25', '192.0.2.3/25'), 'invalid_network'),
                (DATA.replace('AS64496', 'AS4294967296'), 'invalid_asn'),
                (DATA.replace('AS64496', 'AS0'), 'invalid_asn'),
                (DATA.replace('true', 'private-marker'), 'invalid_flag'),
                (DATA.replace('isp', 'isp private-marker'), 'invalid_as_type'),
                (DATA + '\0', 'invalid_csv')):
            with self.subTest(code=code):
                self.file.write_text(value, encoding='utf-8')
                with self.assertRaises(facts.FactError) as failed:
                    facts.NetworkFacts.from_file(self.file)
                self.assertEqual(str(failed.exception), code)
        for location in ('https://private-marker.invalid/file', '//host/private-marker', str(self.home)):
            with self.assertRaisesRegex(facts.FactError, 'local_file_required'):
                facts.NetworkFacts.from_file(location)

    def test_contradictory_evidence_stays_unknown(self):
        self.file.write_text(DATA.replace('true,false', 'true,true'), encoding='utf-8')
        index = facts.NetworkFacts.from_file(self.file)
        self.assertEqual((index.conflicts, index.lookup('2001:db8:0:1::5')['network_type']), (1, 'unknown'))
        other = geoip.AsnDB([asn('192.0.2.128', '192.0.2.255', 64511, 'Other')])
        report = network_overlap.report([entry('A', '192.0.2.160')], other, facts=index)
        self.assertEqual(report['network_facts']['asn_conflicts'], 1)
        self.assertEqual((report['unknown_asn'], report['network_types']['unknown']), (1, 1))
        self.assertTrue(report['incomplete'])

    def test_index_and_parse_failures_are_cached_by_file_identity(self):
        os.environ[facts.ENV_NAME] = str(self.file)
        with patch.object(facts.NetworkFacts, 'from_file', wraps=facts.NetworkFacts.from_file) as read:
            self.assertEqual(network_overlap.report(ROWS)['network_types'], dict(mobile=1, hosting=1, isp=2, unknown=2))
            network_overlap.report(ROWS)
            self.assertEqual(read.call_count, 1)
            replacement = self.home / 'replacement.csv'
            replacement.write_text('broken', encoding='utf-8')
            replacement.replace(self.file)
            for _ in range(2):
                result = network_overlap.report(ROWS)
                self.assertEqual(result['network_facts']['state'], 'error')
                self.assertEqual(result['network_types']['unknown'], len(ROWS))
                self.assertNotIn('private-marker', json.dumps(result))
            self.assertEqual(read.call_count, 2)
            self.file.write_text(DATA, encoding='utf-8')
            self.assertEqual(network_overlap.report(ROWS)['network_facts']['state'], 'ready')
            self.assertEqual(read.call_count, 3)

    def test_size_row_time_and_gzip_limits_are_enforced(self):
        compressed = self.home / 'fixture.gz'
        compressed.write_bytes(gzip.compress(DATA.encode()))
        for key, limit, code in [('MAX_LINE', 20, 'file_limit'), ('MAX_BYTES', 180, 'file_limit'),
                                 ('MAX_ROWS', 1, 'row_limit'), ('MAX_SECONDS', 0, 'time_limit')]:
            with self.subTest(limit=key), patch.object(facts, key, limit):
                with self.assertRaisesRegex(facts.FactError, code):
                    facts.NetworkFacts.from_file(compressed)
        compressed.write_bytes(compressed.read_bytes()[:-2])
        with self.assertRaisesRegex(facts.FactError, 'invalid_csv'):
            facts.NetworkFacts.from_file(compressed)

    def test_existing_gui_endpoint_uses_only_operator_configuration_and_returns_aggregates(self):
        os.environ[facts.ENV_NAME] = str(self.file)
        ui = ServerFixture(self.home)
        self.addCleanup(ui.close)
        with patch.object(ui.app.personal, 'handle', return_value={'items':ROWS}), patch.object(ui.app, 'asn', return_value=None):
            data = ui.client.post('/api/personal/networks', json={})
            self.assertEqual(data.status_code, 200)
            result = data.json()
            self.assertTrue(result['asn_available'])
            self.assertEqual(result['network_types'], dict(mobile=1, hosting=1, isp=2, unknown=2))
            self.assertEqual(result['providers'][0]['network_types'], dict(mobile=0, hosting=1, isp=2, unknown=0))
            for group in result['providers']:
                self.assertEqual(sum(group['network_types'].values()), group['items'])
            for marker in ('private-marker', '192.0.2', '2001:db8', 'service.invalid'):
                self.assertNotIn(marker, data.text)
            self.assertEqual(ui.client.post('/api/personal/networks', json={'file':str(self.file)}).status_code, 400)

    def test_only_literals_are_looked_up_once_per_unique_ip(self):
        index = facts.NetworkFacts.from_file(self.file)
        with patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')) as dns, \
                patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')) as connect, \
                patch.object(index, 'lookup', wraps=index.lookup) as lookup:
            network_overlap.report(ROWS, facts=index)
        self.assertEqual(lookup.call_count, 4)
        dns.assert_not_called()
        connect.assert_not_called()

    def test_offline_module_cli_validation_and_report(self):
        def run(*args, expected=0):
            done = subprocess.run([sys.executable, '-m', 'proxy_workbench.network_facts', *args],
                                  capture_output=True, text=True, timeout=15)
            self.assertEqual(done.returncode, expected, done.stderr)
            for marker in ('private-marker', 'service.invalid', '192.0.2.', '2001:db8'):
                self.assertNotIn(marker, done.stdout + done.stderr)
            return json.loads(done.stdout)

        checked = run('validate', self.file)
        self.assertEqual(checked['network_types'], dict(mobile=1, hosting=1, isp=1, unknown=1))
        inventory = self.home / 'private-marker.json'
        inventory.write_text(json.dumps({'items':[dict(row, note='private-marker') for row in ROWS]}))
        output = run('report', self.file, '--items', inventory)
        self.assertEqual(output['network_types'], dict(mobile=1, hosting=1, isp=2, unknown=2))
        self.file.write_text(DATA.replace('true', 'private-marker'))
        self.assertEqual(run('validate', self.file, expected=2)['error'], 'invalid_flag')
