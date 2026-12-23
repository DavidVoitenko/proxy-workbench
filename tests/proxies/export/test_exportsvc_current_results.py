"""Current Results downloads use the same validated rows across all formats."""
import csv
import io
import json
import unittest

from proxy_workbench.proxies.export.service import render_current_results


FIELDS = ('proxy', 'country', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability')
FORMATS = ('txt', 'csv', 'json')
ROW = dict(proxy='http://192.0.2.1:8080', country='gb', checked_at=1700000000.5,
           valid_until=1700000600.5, latency_ms=0, min_target_reliability=0.875)


class CurrentResultsTests(unittest.TestCase):
    def test_order_duplicates_no_extra_fields_or_mutation(self):
        rows = [dict(ROW, tags=['CANARY'], note='CANARY', samples=[{'error': 'CANARY'}],
                     credentials='CANARY', network_id='CANARY', access_id='CANARY',
                     provider='CANARY', endpoint_id='CANARY', token='CANARY', asn=64513),
                dict(ROW, proxy='socks5h://[2001:db8::1]:1080', country='NL'),
                dict(ROW, proxy='https://node.example.invalid:443', country='us'),
                ROW]
        before = json.dumps(rows)
        txt, table, document = [render_current_results(rows, fmt) for fmt in FORMATS]
        self.assertEqual(txt, ''.join(row['proxy'] + '\n' for row in rows))
        records = json.loads(document)
        expected = [dict(ROW, proxy=row['proxy'], country=row['country'].upper()) for row in rows]
        self.assertEqual(records, expected)
        reader = csv.DictReader(io.StringIO(table))
        self.assertEqual(tuple(reader.fieldnames), FIELDS)
        self.assertEqual(list(reader), [{key: str(row[key]) for key in FIELDS} for row in expected])
        for output in (txt, table, document):
            self.assertNotIn('CANARY', output)
            self.assertNotIn('64513', output)
        self.assertEqual(json.dumps(rows), before)

    def test_empty_output_retains_its_format_and_unsupported_formats_fail(self):
        self.assertEqual(render_current_results([], 'txt'), '')
        self.assertEqual(render_current_results([], 'csv').splitlines(), [','.join(FIELDS)])
        self.assertEqual(json.loads(render_current_results([], 'json')), [])
        for fmt in ('CANARY', '', 'CSV', None, []):
            with self.subTest(fmt=fmt), self.assertRaises(ValueError) as error:
                render_current_results([], fmt)
            self.assertNotIn('CANARY', str(error.exception))

    def assert_rejected(self, row):
        for fmt in FORMATS:
            with self.subTest(fmt=fmt), self.assertRaises(ValueError) as error:
                render_current_results([ROW, row, ROW], fmt)
            self.assertNotIn('CANARY', str(error.exception))
            self.assertNotIn('example.invalid', str(error.exception))
            self.assertNotIn(ROW['proxy'], str(error.exception))

    def test_one_noncanonical_or_unsafe_address_rejects_the_whole_set(self):
        for proxy in (None, {}, False, '', 'node.example.invalid:80', 'http://node.example.invalid:0',
                      'http://node.example.invalid:65536', 'https://node.example.invalid:0443',
                      ' http://node.example.invalid:80', 'http://node.example.invalid:80\r\nCANARY',
                      'http://USER:CANARY@node.example.invalid:80', 'http://@node.example.invalid:80',
                      'http://node.example.invalid:80/', 'http://node.example.invalid:80/CANARY',
                      'http://node.example.invalid:80#CANARY', 'http://node.example.invalid:80?CANARY',
                      'socks5://[fe80::1%CANARY]:80', 'http://[2001:db8::1:80',
                      'http://NODE.example.invalid:80', 'file://node.example.invalid:80', '=CANARY'):
            with self.subTest(proxy=proxy):
                self.assert_rejected(dict(ROW, proxy=proxy))
        self.assert_rejected(None)
        self.assert_rejected({})

    def test_required_measurement_times_are_not_backfilled_or_coerced(self):
        for field in ('checked_at', 'valid_until'):
            self.assert_rejected({key: value for key, value in ROW.items() if key != field})
            for invalid in (None, 0, -1, True, '1700000000', 'CANARY', float('nan'), float('inf'), 10**400):
                with self.subTest(field=field, value=invalid):
                    self.assert_rejected(dict(ROW, **{field: invalid}))
        self.assert_rejected(dict(ROW, valid_until=ROW['checked_at']))
        self.assert_rejected(dict(ROW, valid_until=ROW['checked_at'] - 1))

    def test_invalid_optional_values_are_null_or_empty_cells(self):
        rows = [dict(ROW, country=country, latency_ms=value, min_target_reliability=value)
                for country, value in [('US\n', False), ('ß', 'CANARY'), ('Kz', float('inf')),
                                       ('=CANARY', float('nan')), ('GBR', -1), (None, 10**400),
                                       (True, '0.5'), (['US'], {'secret': 'CANARY'})]]
        rows.append({key: ROW[key] for key in ('proxy', 'checked_at', 'valid_until')})
        json_rows = json.loads(render_current_results(rows, 'json'))
        csv_rows = list(csv.DictReader(io.StringIO(render_current_results(rows, 'csv'))))
        self.assertEqual(len(json_rows), len(rows))
        self.assertEqual(len(csv_rows), len(rows))
        for key in ('country', 'latency_ms', 'min_target_reliability'):
            self.assertEqual([row[key] for row in json_rows], [None] * len(rows))
            self.assertEqual([row[key] for row in csv_rows], [''] * len(rows))
        limits = [dict(ROW, min_target_reliability=value) for value in (0, 1, 1.01)]
        rendered = json.loads(render_current_results(limits, 'json'))
        self.assertEqual([row['min_target_reliability'] for row in rendered], [0, 1, None])
