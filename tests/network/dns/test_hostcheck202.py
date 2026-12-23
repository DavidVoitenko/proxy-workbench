"""Owner DNS evidence through the public offline CLI. No external resolvers."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as cli
from proxy_workbench.network.dns import lab as dns_lab
from tests.network.dns import test_dns_lab_encrypted as encrypted
from tests.network.dns.test_dns_lab import RECORDS, case, cases


HOST = 'private.lab.test'
EDGE = 'edge.lab.test'
IP4 = '192.0.2.1'
IP6 = '2001:db8::10'
OTHER = '192.0.2.2'
AT = 1765800000


def approvals():
    return dict(version=1, name=HOST, valid_from=AT, valid_until=AT + 100,
                networks={'office': dict(A=[IP4], AAAA=[IP6], cnames=[EDGE]),
                          'public-wan': dict(A=[OTHER], cnames=[EDGE])})


def reply(address=IP4, alias=EDGE, ttl=20):
    code = 28 if ':' in address else 1
    return dict(Status=0, TC=False, Question=[dict(name=HOST.upper() + '.', type=code)],
                Answer=[dict(name=alias, type=code, TTL=60, data=address),
                        dict(name=HOST, type=5, TTL=ttl, data=alias + '.')])


def entry(offset, network='office', **values):
    return dict(checked_at=AT + offset, network_id=network, **values)


class HostCheck(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / 'history.json'
        self.approved = self.home / 'owner.json'

    def review(self, document, owner=None, error=None):
        self.file.write_text(json.dumps(document))
        self.approved.write_text(json.dumps(approvals() if owner is None else owner))
        out, err = io.StringIO(), io.StringIO()
        with (redirect_stdout(out), redirect_stderr(err), patch('socket.socket', side_effect=AssertionError),
              patch('socket.getaddrinfo', side_effect=AssertionError), patch('sqlite3.connect', side_effect=AssertionError)):
            status = cli.main(['service-evidence', '--file', str(self.file), '--dns-approved', str(self.approved)])
        self.assertEqual(status, 2 if error else 0, err.getvalue())
        self.assertFalse(out.getvalue() if error else err.getvalue())
        for marker in ('private', '.lab.', 'office', 'public-wan', '192.0.2.', '2001:', str(AT), str(self.home)):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
        else:
            return json.loads(out.getvalue())

    def test_dual_stack_history_ttl_and_network_boundaries(self):
        rows = [entry(0, A=reply(OTHER), AAAA=reply('2001:0db8::10')),
                entry(10, A=reply(OTHER)), entry(20, A=reply(OTHER)),
                entry(21, A=reply()), entry(22, A=reply(alias='new.lab.test')),
                entry(23, 'public-wan', A=reply(OTHER)), entry(24, 'other', A=reply()),
                entry(25, A=reply(OTHER)), entry(100, A=reply())]
        result = self.review(dict(version=1, history=rows))
        self.assertEqual(result['network_changes'], 3)
        self.assertTrue(result['possible_split_dns'])
        self.assertEqual(result['attribution'], 'unknown')
        history = result['history']
        self.assertEqual(history[0]['AAAA']['finding'], 'match')
        self.assertEqual(history[0]['A']['ttl_s'], 20)
        self.assertEqual(history[0]['A']['extra'], 1)
        self.assertEqual(history[0]['A']['missing'], 1)
        self.assertEqual([r['A'].get('event') for r in history], [
            'difference', 'within_ttl', 'difference_after_ttl', 'returned_to_match', 'difference',
            None, None, 'difference', None])
        self.assertEqual(history[4]['A']['cname'], 'different')
        self.assertEqual(history[5]['AAAA']['reason'], 'unapproved_family')
        self.assertEqual(history[6]['A']['reason'], 'unapproved_network')
        self.assertEqual(history[8]['A']['reason'], 'outside_approval')

    def test_irrelevant_incomplete_and_conflicting_replies_cannot_confirm_differences(self):
        item = reply()
        foreign = dict(name='other.lab.test', type=1, TTL=60, data=IP4)
        inputs = [None, dict(item, TC=True), dict(item, Status=3), dict(item, Status=2),
                  dict(item, Question=[dict(name=EDGE, type=1)]), reply(IP6), dict(item, Answer=[]),
                  reply(alias=HOST), reply(ttl=True), dict(item, Answer=[*item['Answer'], foreign]),
                  dict(item, Answer=[item['Answer'][1]]), dict(item, Answer=[*item['Answer'],
                      dict(name=HOST, type=5, TTL=1, data='other.lab.test')])]
        rows = [entry(i, A=value) for i, value in enumerate(inputs)]
        result = self.review(dict(version=1, history=rows))
        self.assertTrue(all(row['A']['finding'] == 'unknown' for row in result['history']))
        self.assertFalse(result['possible_split_dns'])

    def test_bad_owner_or_history_is_rejected(self):
        document = dict(version=1, history=[entry(0, A=reply())])
        for owner in (dict(approvals(), valid_until=AT), dict(approvals(), name='127.0.0.1'),
                      dict(approvals(), networks={'office': dict(A=[IP6])}),
                      dict(approvals(), networks={'office': dict(A=[IP4], cnames=[HOST])})):
            self.review(document, owner, 'invalid_evidence')
        for history in ([], [entry(0), entry(0)], [entry(1), entry(0)], [entry(2**50)],
                        [entry(0, approved=approvals())], [entry(i) for i in range(26)]):
            self.review(dict(version=1, history=history), error='invalid_evidence')

    def test_import_original_four_transport_cli_report(self):
        stand = encrypted.EncryptedComparisonTests()
        self.addCleanup(stand.doCleanups)
        stand.setUp()
        changed = dns_lab.LoopbackZone(dict(RECORDS, **{'a.lab.test': {'A': [OTHER]}}))
        failed = dns_lab.LoopbackZone(RECORDS, faults={'a.lab.test': {'servfail'}})
        owner = cases(case(), case('v6.lab.invalid', 'AAAA', [IP6]))
        document = stand.cli(stand.serve(zone=changed), stand.serve(doh=True, zone=failed), owner, 1)
        result = self.review(document, owner)
        self.assertEqual(result['reason'], 'anonymous_cases')
        self.assertEqual(result['finding'], 'unknown')
        first, second = result['cases']
        self.assertEqual(first['transports']['dot']['address_differences'], 1)
        self.assertEqual(first['transports']['doh']['inconclusive'], 1)
        self.assertEqual(second['transports']['tcp']['matched'], 1)
        self.review(document, cases(case()), 'invalid_evidence')
        document['transports']['dot']['cases'][0]['matched'] = 1
        self.review(document, owner, 'invalid_evidence')
