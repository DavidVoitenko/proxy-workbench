"""Active DNS checks against the in-process loopback fixture only. No other network."""
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[3]
RECORDS = {
    'a.lab.test': {'A': ['192.0.2.10']},
    'v6.lab.invalid': {'AAAA': ['2001:db8::10']},
    'wide.lab.test': {'AAAA': [f'2001:db8::2:{index:x}' for index in range(1, 41)]},
    'huge.lab.test': {'AAAA': [f'2001:db8::3:{index:x}' for index in range(1, 201)]},
}
# Nothing the report prints may reveal a queried name or an address.
SECRETS = (b'lab.test', b'lab.invalid', b'192.0.', b'198.51.', b'2001:', b'127.0.0.1')


def case(name='a.lab.test', qtype='A', addresses=('192.0.2.10',), rcode=None):
    entry = {'name': name, 'type': qtype}
    if rcode:
        entry['rcode'] = rcode
    if addresses is not None:
        entry['addresses'] = list(addresses)
    return entry


def cases(*entries):
    return {'version': 1, 'cases': list(entries)}


class DnsLabTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def zone(self, **options):
        return self.enterContext(lab.LoopbackZone(RECORDS, **options))

    def run_against(self, zone, document, **options):
        options.setdefault('timeout', 1.0)
        options.setdefault('qps', 50)
        report = lab.run_lab(f'127.0.0.1:{zone.port}', document, **options)
        blob = json.dumps(report).encode()
        for marker in SECRETS:
            self.assertNotIn(marker, blob)
        return report

    # Wire format and input -------------------------------------------------

    def test_query_is_standard_non_recursive_and_round_trips(self):
        query = lab.build_query('a.lab.test', 'AAAA', 0x1234)
        qid, flags, qd, an, ns, ar = struct.unpack_from('!6H', query)
        self.assertEqual((qid, flags, qd, an, ns, ar), (0x1234, 0, 1, 0, 0, 0))
        message = lab.parse_message(query)
        self.assertEqual(message.question, ('a.lab.test', 28, 1))

    def test_parser_rejects_pointer_loops_forward_pointers_and_excess(self):
        header = struct.pack('!6H', 1, 0x8000, 1, 0, 0, 0)
        for name in (b'\xc0\x0c', b'\xc0\x20', b'\x01a\xc0\x0c', b'\x40', b'\x05ab'):
            with self.subTest(name=name), self.assertRaises(lab.Malformed):
                lab.parse_message(header + name + b'\0\x01\0\x01')
        too_many = struct.pack('!6H', 1, 0x8000, 0, lab.MAX_RECORDS + 1, 0, 0)
        with self.assertRaises(lab.Malformed):
            lab.parse_message(too_many)
        long_name = b''.join(b'\x3f' + b'a' * 63 for _ in range(5)) + b'\0'
        with self.assertRaises(lab.Malformed):
            lab.parse_message(header + long_name + b'\0\x01\0\x01')

    def test_only_explicit_ipv4_loopback_server(self):
        self.assertEqual(lab.parse_server('127.0.0.1:5353'), ('127.0.0.1', 5353))
        for text in ('localhost:53', '[::1]:53', '127.0.0.2:53', '127.0.0.1', '127.0.0.1:0',
                     '127.0.0.1:65536', '127.0.0.1:053', '10.0.0.1:53', '127.0.0.1: 53', None):
            with self.subTest(text=text), self.assertRaises(lab.LabInputError):
                lab.parse_server(text)
        report = lab.run_lab('192.0.2.1:53', cases(case()))
        self.assertEqual(report, {'version': 1, 'verdict': 'invalid_input', 'reason': 'invalid_server'})

    def test_cases_are_limited_to_controlled_zones_and_explicit_expectations(self):
        self.assertEqual(lab.load_cases(cases(case(name='A.Lab.TEST.')))[0].name, 'a.lab.test')
        bad = {
            'invalid_case_name': [case(name='example.com'), case(name='test'), case(name='a..test'),
                                  case(name='bü.test'), case(name='-a.test'), case(name='a_b.test')],
            'invalid_case_type': [case(qtype='MX')],
            'invalid_case_rcode': [case(rcode='SERVFAIL')],
            'invalid_case_addresses': [case(addresses=None), case(addresses=['2001:db8::1']),
                                       case(rcode='NXDOMAIN'), case(addresses=['224.0.0.1']),
                                       case(qtype='AAAA', addresses=['fe80::1%en0']),
                                       case(addresses=['192.0.2.1'] * 65)],
            'invalid_case': [dict(case(), extra=1), 'a.lab.test'],
        }
        for code, entries in bad.items():
            for entry in entries:
                with self.subTest(code=code, entry=entry), self.assertRaises(lab.LabInputError) as caught:
                    lab.load_cases(cases(case(), entry))
                self.assertEqual((caught.exception.code, caught.exception.index), (code, 1))
        for document, code in ((cases(*[case()] * 33), 'too_many_cases'), (cases(), 'invalid_cases'),
                               ({'version': 2, 'cases': [case()]}, 'invalid_document')):
            with self.assertRaises(lab.LabInputError) as caught:
                lab.load_cases(document)
            self.assertEqual(caught.exception.code, code)
        for raw, code in ((b'{"version":1,"version":1,"cases":[]}', 'invalid_json'),
                          (b'x' * (lab.MAX_INPUT_BYTES + 1), 'invalid_size'), (b'\xff', 'invalid_json')):
            with self.assertRaises(lab.LabInputError) as caught:
                lab.load_cases_json(raw)
            self.assertEqual(caught.exception.code, code)

    def test_load_parameters_are_bounded_before_any_query(self):
        zone = self.zone()
        for options, code in (({'rounds': 0}, 'invalid_rounds'), ({'rounds': 21}, 'invalid_rounds'),
                              ({'rounds': True}, 'invalid_rounds'), ({'timeout': 0.01}, 'invalid_timeout'),
                              ({'timeout': 6}, 'invalid_timeout'), ({'qps': 51}, 'invalid_qps'),
                              ({'qps': 0.5}, 'invalid_qps'), ({'transport': 'doh'}, 'invalid_transport'),
                              ({'rounds': 7}, 'too_many_queries')):
            with self.subTest(options=options):
                report = self.run_against(zone, cases(*[case()] * 30), **options)
                self.assertEqual((report['verdict'], report['reason']), ('invalid_input', code))
        self.assertEqual(zone.queries, {'udp': 0, 'tcp': 0})

    # Live exchange with the fixture ---------------------------------------

    def test_self_test_covers_a_aaaa_nodata_nxdomain_and_tcp_fallback(self):
        report = lab.self_test(rounds=2)
        self.assertEqual(report['verdict'], 'pass')
        summary = report['summary']
        self.assertEqual((summary['queries'], summary['matched'], summary['tcp_fallbacks'], summary['sent']),
                         (16, 16, 2, 18))
        self.assertEqual(report['fixture_queries'], {'udp': 16, 'tcp': 2})
        self.assertEqual(summary['warnings'], {'recursion_available': 0, 'not_authoritative': 0})
        latency = summary['latency_ms']
        self.assertEqual(latency['samples'], 16)
        self.assertLessEqual(latency['min'], latency['median'])
        self.assertLessEqual(latency['median'], latency['p95'])
        self.assertLessEqual(latency['p95'], latency['max'])
        rcodes = [row['observed_rcodes'] for row in report['cases']]
        self.assertEqual(rcodes[5], {'NXDOMAIN': 2})
        self.assertEqual(rcodes[6], {'NXDOMAIN': 2})
        self.assertEqual(report['cases'][7]['expected_count'], 40)
        for marker in SECRETS:
            self.assertNotIn(marker, json.dumps(report).encode())

    def test_truncation_is_reported_without_fallback_and_tcp_works_directly(self):
        zone = self.zone()
        wide = case(name='wide.lab.test', qtype='AAAA', addresses=RECORDS['wide.lab.test']['AAAA'])
        udp = self.run_against(zone, cases(wide), transport='udp')
        self.assertEqual((udp['verdict'], udp['summary']['outcomes']), ('fail', {'truncated': 1}))
        tcp = self.run_against(zone, cases(wide, case()), transport='tcp')
        self.assertEqual((tcp['verdict'], tcp['summary']['tcp_fallbacks']), ('pass', 0))
        self.assertEqual(zone.queries, {'udp': 1, 'tcp': 2})

    def test_each_server_defect_maps_to_a_specific_outcome(self):
        names = ('a.lab.test', 'v6.lab.invalid')
        scenarios = (
            ({'wrong_id'}, 'id_mismatch', None),
            ({'wrong_question'}, 'question_mismatch', None),
            ({'servfail'}, 'rcode_mismatch', 'SERVFAIL'),
            ({'drop'}, 'timeout', None),
            ({'tc_tcp', 'oversize_udp'}, 'match', None),   # small answer: no TC on UDP
        )
        for faults, outcome, rcode in scenarios:
            with self.subTest(faults=faults), lab.LoopbackZone(
                    RECORDS, faults={name: faults for name in names}) as zone:
                report = self.run_against(zone, cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10'])),
                                          timeout=0.2)
                self.assertEqual(report['summary']['outcomes'], {outcome: 2})
                if rcode:
                    self.assertEqual(report['cases'][0]['observed_rcodes'], {rcode: 1})
                if outcome == 'timeout':
                    self.assertEqual((report['summary']['timeouts'], report['summary']['latency_ms']['samples']),
                                     (2, 0))

    def test_answers_are_compared_as_exact_sets_and_rcodes_strictly(self):
        zone = self.zone()
        report = self.run_against(zone, cases(
            case(addresses=['192.0.2.11']),                            # wrong address
            case(addresses=['192.0.2.10', '192.0.2.11']),              # missing address
            case(name='missing.lab.test'),                             # expected data, got NXDOMAIN
            case(addresses=None, rcode='NXDOMAIN'),                    # expected NXDOMAIN, got data
            case(name='v6.lab.invalid', qtype='A', addresses=[]),      # NODATA matches
            case(name='other.test', addresses=None, rcode='NXDOMAIN'),  # outside the zone: REFUSED
        ))
        self.assertEqual([next(iter(row['outcomes'])) for row in report['cases']],
                         ['answer_mismatch', 'answer_mismatch', 'rcode_mismatch', 'rcode_mismatch',
                          'match', 'rcode_mismatch'])
        self.assertEqual(report['cases'][5]['observed_rcodes'], {'REFUSED': 1})
        self.assertEqual(report['summary']['warnings']['not_authoritative'], 1)

    def test_authority_and_recursion_flags_are_warnings(self):
        zone = self.zone(faults={'a.lab.test': {'no_aa', 'ra'}})
        report = self.run_against(zone, cases(case()), rounds=3)
        self.assertEqual(report['verdict'], 'pass')
        self.assertEqual(report['summary']['warnings'], {'recursion_available': 3, 'not_authoritative': 3})

    def test_fixture_is_authoritative_only_and_never_recurses(self):
        zone = self.zone()
        query = bytearray(lab.build_query('elsewhere.test', 'A', 7))
        query[2] |= 0x01   # RD requested by a foreign client
        reply = lab.parse_message(zone.answer(bytes(query), 'udp'))
        self.assertEqual((reply.flags & 0x8000, reply.flags & 0x0100, reply.flags & 0x0080, reply.flags & 0xF),
                         (0x8000, 0x0100, 0, lab.RCODES['REFUSED']))
        self.assertEqual(reply.answers, ())
        notify = bytearray(lab.build_query('a.lab.test', 'A', 8))
        notify[2] |= 4 << 3
        self.assertEqual(lab.parse_message(zone.answer(bytes(notify), 'udp')).flags & 0xF, lab.RCODES['NOTIMP'])
        self.assertEqual(lab.parse_message(zone.answer(b'\0\x09' + b'\0' * 8 + b'\0\x05', 'udp')).flags & 0xF,
                         lab.RCODES['FORMERR'])
        self.assertIsNone(zone.answer(b'\0\x01\x80\0', 'udp'))
        self.assertEqual(zone._udp.getsockname()[0], '127.0.0.1')
        self.assertEqual(zone._tcp.getsockname()[0], '127.0.0.1')
        with self.assertRaises(lab.LabInputError):
            lab.LoopbackZone({'a.example.com': {'A': ['192.0.2.1']}})
        with self.assertRaises(lab.LabInputError):
            lab.LoopbackZone(RECORDS, faults={'a.lab.test': {'forward'}})

    def test_size_limits_reject_oversized_udp_and_tcp_replies(self):
        zone = self.zone(faults={'wide.lab.test': {'oversize_udp'}})
        report = self.run_against(zone, cases(
            case(name='wide.lab.test', qtype='AAAA', addresses=[]),
            case(name='huge.lab.test', qtype='AAAA', addresses=[]),
        ))
        self.assertEqual([row['outcomes'] for row in report['cases']], [{'oversized': 1}, {'oversized': 1}])
        self.assertEqual(report['summary']['tcp_fallbacks'], 1)

    def test_closed_port_and_run_budget(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
        probe.close()
        # Windows can retry a refused loopback SYN for about two seconds.
        report = lab.run_lab(f'127.0.0.1:{port}', cases(case()), transport='tcp', timeout=5)
        self.assertEqual((report['verdict'], report['summary']['outcomes']), ('fail', {'unreachable': 1}))
        zone = self.zone()
        with patch.object(lab, 'RUN_BUDGET_S', 0):
            report = self.run_against(zone, cases(case(), case()))
        self.assertEqual((report['summary']['outcomes'], report['summary']['sent']), ({'budget_exhausted': 2}, 0))
        self.assertEqual(zone.queries, {'udp': 0, 'tcp': 0})

    def test_queries_are_sequential_and_paced(self):
        zone = self.zone()
        started = time.monotonic()
        report = self.run_against(zone, cases(case()), rounds=4, qps=10)
        self.assertEqual(report['verdict'], 'pass')
        self.assertGreaterEqual(time.monotonic() - started, 0.29)

    # CLI ---------------------------------------------------------------------

    def cli(self, *arguments, stdin=b''):
        run = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.dns_lab', *arguments],
                             input=stdin, capture_output=True, timeout=30, cwd=ROOT)
        for marker in SECRETS:
            self.assertNotIn(marker, run.stdout)
        return run.returncode, json.loads(run.stdout)

    def test_cli_self_test_run_and_invalid_input(self):
        code, report = self.cli('self-test')
        self.assertEqual((code, report['verdict'], report['mode']), (0, 'pass', 'self_test'))
        zone = self.zone()
        server = f'127.0.0.1:{zone.port}'
        document = cases(case(), case(name='gone.lab.invalid', qtype='AAAA', addresses=None, rcode='NXDOMAIN'))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cases.json'
            path.write_text(json.dumps(document), encoding='utf-8')
            code, report = self.cli('run', '--server', server, '--cases', str(path), '--rounds', '2')
            self.assertEqual((code, report['verdict'], report['summary']['matched']), (0, 'pass', 4))
            code, report = self.cli('run', '--server', server, '--cases', str(Path(folder) / 'none.json'))
            self.assertEqual((code, report['reason']), (2, 'cases_unreadable'))
        code, report = self.cli('run', '--server', server, '--cases', '-', '--transport', 'udp',
                                stdin=json.dumps(cases(case(addresses=['192.0.2.99']))).encode())
        self.assertEqual((code, report['verdict']), (1, 'fail'))
        code, report = self.cli('run', '--server', 'localhost:53', '--cases', '-', stdin=b'{}')
        self.assertEqual((code, report['reason']), (2, 'invalid_server'))
        code, report = self.cli('run', '--server', server, '--cases', '-',
                                stdin=json.dumps(cases(case(name='a.example'))).encode())
        self.assertEqual((code, report['reason'], report['case_index']), (2, 'invalid_case_name', 0))
        self.assertEqual(zone.queries, {'udp': 5, 'tcp': 0})


if __name__ == '__main__':
    unittest.main()
