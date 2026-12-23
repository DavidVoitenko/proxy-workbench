"""Owner DNS and saved HTTPS events through the offline service-evidence CLI."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.health import history
from tests.proxies.jobs import test_history228 as native


def reply(address, *, ttl=90, name='one.invalid'):
    code = 28 if ':' in address else 1
    return dict(Status=0, TC=False, Question=[dict(name=name.upper() + '.', type=code)],
                Answer=[dict(name=name, type=code, TTL=ttl, data=address)])


class Combined(unittest.TestCase):
    cli = native.HttpsComparison.cli
    job = native.HttpsComparison.job
    edit = native.HttpsComparison.edit

    def setUp(self):
        native.HttpsComparison.setUp(self)
        self.start = self.at
        self.network = self.config['request_profile_digest']
        self.owner = dict(version=1, name='one.invalid.', valid_from=self.start, valid_until=self.start + 120,
                          networks={self.network: dict(A=['192.0.2.42'], AAAA=['2001:db8::42'], cnames=[])})
        self.file = self.home / 'PRIVATE-dns.json'
        self.approved = self.home / 'PRIVATE-owner.json'
        self.flags = ('--dns-history', self.file, '--dns-approved', self.approved)

    def evidence(self, paths=(500, 500, 500), direct=500, **kwargs):
        self.key = self.job(paths, direct, **kwargs)
        self.args = ('--data', self.home, '--batch', '--job-id', self.key)
        self.entry = dict(job_id=self.key, network_id=self.network, checked_at=self.start + 2,
                          A=reply('192.0.2.42'), AAAA=reply('2001:0db8::42'))
        self.document = dict(version=1, history=[self.entry])

    def read(self, *, age=7, error=None):
        self.file.write_text(json.dumps(self.document))
        self.approved.write_text(json.dumps(self.owner))
        before = list(self.conn.iterdump()), self.file.read_bytes(), self.approved.read_bytes()
        with (patch('time.time', return_value=self.start + age),
              patch('socket.socket', side_effect=AssertionError), patch('socket.getaddrinfo', side_effect=AssertionError)):
            report = self.cli(*self.args, *self.flags, error=error)
            if error:
                return
            combined = report.pop('combined_diagnosis')
            dns = report.pop('dns_review')
            self.assertEqual(report, self.cli(*self.args))
            self.assertEqual(dns, self.cli('--file', self.file, '--dns-approved', self.approved))
        self.assertEqual(before, (list(self.conn.iterdump()), self.file.read_bytes(), self.approved.read_bytes()))
        for marker in (self.network, str(self.start)[:8], '2001:', self.key, 'one.invalid'):
            self.assertNotIn(marker, json.dumps([dns, combined]))
        if combined['finding'] == 'unknown':
            self.assertTrue(combined['reasons'])
            self.assertNotIn('recommendation', combined)
            self.assertNotIn('http_status', combined)
        else:
            self.assertEqual(combined['reasons'], [])
            self.assertTrue(combined['recommendation'])
        return combined

    def test_shared_service_error_and_time_boundaries(self):
        self.evidence()
        self.document['history'].insert(0, dict(self.entry, checked_at=self.start - 90,
                                                job_id='job-123456789abcdef0', AAAA=None))
        self.document['history'].append(dict(self.entry, checked_at=self.start + 5))
        result = self.read(age=60)
        self.assertEqual((result['finding'], result['target'], result['dns_rows']), ('shared', 0, [2, 3]))
        self.assertIn('HTTP 500', result['summary'])
        self.assertIn('gateway', result['recommendation'])
        self.assertEqual(self.read(age=61)['reasons'], ['service_expired'])
        self.entry['checked_at'] = self.start - 1
        self.assertIn('outside_event', self.read()['reasons'])
        self.entry['checked_at'] = self.start + 2
        self.document['history'][-1]['checked_at'] += 0.1
        self.assertIn('outside_event', self.read()['reasons'])

    def test_one_certificate_failure_with_approved_aliases(self):
        self.evidence([200, 'cert', 200], 200)
        for kind in ('A', 'AAAA'):
            records = self.entry[kind]['Answer']
            records[0]['name'] = 'edge.invalid'
            records.append(dict(name='one.invalid', type=5, TTL=6, data='edge.invalid.'))
        self.owner['networks'][self.network]['cnames'] = ['edge.invalid']
        result = self.read()
        self.assertEqual((result['finding'], result['stage']), ('path', 'certificate_verification'))
        self.assertIn('verification enabled', result['recommendation'])
        self.assertEqual(self.read(age=8)['reasons'], ['AAAA_expired', 'A_expired'])
        del self.owner['networks'][self.network]['cnames']
        self.assertIn('AAAA_unchecked_alias', self.read()['reasons'])

    def test_contradictory_or_missing_family_is_never_discarded(self):
        self.evidence([200]*3, 200)
        self.assertEqual(self.read()['finding'], 'passed')
        other = deepcopy(self.entry)
        self.document['history'].append(other)
        other.update(checked_at=self.start + 3, A=reply('192.0.2.43'), AAAA=None)
        self.assertEqual(self.read()['reasons'], ['AAAA_missing_reply', 'A_different'])
        other.update(A=reply('192.0.2.42', name='two.invalid'), AAAA=reply('2001:db8::43'))
        self.assertEqual(self.read()['reasons'], ['AAAA_different', 'A_question_mismatch'])
        other.update(A=reply('192.0.2.42'), AAAA=reply('2001:db8::42'))
        other['AAAA']['Answer'].append(dict(name='foreign.invalid', type=28, TTL=99, data='2001:db8::42'))
        self.assertEqual(self.read()['reasons'], ['AAAA_incomplete_or_conflicting_records'])
        del self.owner['networks'][self.network]['AAAA']
        self.assertEqual(self.read()['reasons'], ['AAAA_unapproved_family'])

    def test_job_network_and_approval_are_independent_checks(self):
        self.evidence()
        del self.entry['job_id']
        self.assertIn('event_unconfirmed', self.read()['reasons'])
        self.entry['job_id'] = 'job-123456789abcdef0'
        self.assertIn('event_unconfirmed', self.read()['reasons'])
        self.document['history'].append(dict(self.entry, job_id=self.key, checked_at=self.start + 3))
        self.assertEqual(self.read()['reasons'], ['event_conflict'])
        self.entry['job_id'] = self.key
        self.owner['networks']['PRIVATE-network'] = self.owner['networks'][self.network]
        self.entry['network_id'] = 'PRIVATE-network'
        self.assertEqual(self.read()['reasons'], ['network_mismatch'])
        self.owner.update(valid_from=self.start + 1, valid_until=self.start + 7)
        self.assertEqual(self.read()['reasons'], ['approval_expired', 'approval_not_started', 'network_mismatch'])
        self.owner['name'] = 'unknown.invalid'
        self.assertIn('service_unconfirmed', self.read()['reasons'])

    def test_only_the_service_with_its_own_saved_direct_check(self):
        self.evidence([200]*3, None, sibling=500)
        self.owner.update(name='two.invalid')
        self.entry.update(A=reply('192.0.2.42', name='two.invalid'), AAAA=reply('2001:db8::42', name='two.invalid'))
        self.assertIn('first_target_only', self.read()['reasons'])
        scope, _ = history._profile(self.conn, self.key)
        control = native.check_control(targets=self.config['targets'][1:], checker=lambda item, limits:
                                       diagnostics._control_http_status(500) if item.kind == 'http' else dict(ok=True))
        facts = history._facts(self.config, control.to_dict(), 1)
        history._write_control(self.conn, scope, self.config, self.start + 5, dict(facts, started=self.start + 2))
        self.conn.commit()
        result = self.read()
        self.assertEqual((result['target'], result['finding']), (1, 'shared'))
        self.edit(self.key, lambda row: row.update(network_id='PRIVATE'))
        self.assertIn('incomplete_queue', self.read()['reasons'])

    def test_inconsistent_or_missing_service_observations(self):
        self.evidence(direct=502)
        self.assertIn('control_conflict', self.read()['reasons'])
        self.conn.execute('UPDATE job_item SET observation_id=NULL')
        self.conn.commit()
        self.assertIn('incomplete_queue', self.read()['reasons'])

    def test_disagreeing_service_jobs_in_one_window_and_default_selection(self):
        self.job([200]*3, 200)
        self.start += 20
        self.at = self.start
        self.evidence()
        self.args = ('--data', self.home, '--batch')
        self.assertIn('inconsistent_observations', self.read()['reasons'])
        self.job([500]*3, 500)
        self.assertIn('event_unconfirmed', self.read(age=100)['reasons'])

    def test_identity_is_read_from_raw_questions_profile_and_measurements(self):
        self.evidence()
        self.entry['AAAA']['Question'][0].update(type=1)
        self.assertEqual(self.read()['reasons'], ['AAAA_question_mismatch'])
        self.entry['AAAA'] = reply('2001:db8::42')
        self.edit(self.key, lambda row: row['probe_targets'][0].update(url='https://two.invalid/'))
        self.assertIn('incomplete_queue', self.read()['reasons'])
        self.config['targets'][1]['url'] = 'https://one.invalid/other'
        self.conn.execute('UPDATE profiles SET config=?', (json.dumps(self.config),))
        self.conn.commit()
        result = self.read()
        self.assertIn('service_unconfirmed', result['reasons'])
        self.assertIsNone(result['target'])

    def test_explicit_local_files_only_and_no_active_options(self):
        self.evidence()
        for args in (self.flags, ('--batch', *self.flags[:2]), ('--batch', *self.flags[2:]),
                     ('--batch', *self.flags, *self.flags[:2]), ('--batch', *self.flags, '--item', 1),
                     ('--batch', *self.flags, '--direct-service', 'https://one.invalid/', '--confirm-owner',
                      '--confirm-direct', '--service', 1)):
            self.cli('--data', self.home, *args, error='invalid_arguments')
        self.cli('--file', self.file, *self.flags, error='invalid_arguments')
        self.cli(*self.args, '--dns-history', 'https://PRIVATE.invalid/', *self.flags[2:], error='file_error')
        self.entry['checked_at'] = self.start + 8
        self.read(error='invalid_evidence')
        self.document = dict(version=1, mode='compare', history=[])
        self.read(error='invalid_evidence')
        self.document = dict(version=1, source='dns_history', history=[])
        self.read(error='invalid_evidence')
