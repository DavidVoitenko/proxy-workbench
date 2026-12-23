"""Offline admission deadlines and independent reference pins through the CLI."""
import hashlib
import json
import unittest
from unittest.mock import patch

from tests.proxies.sources import test_admission201 as cli
from tests.vpn import test_policy210 as history


class Quarantine(unittest.TestCase):
    setUp = history.AdmissionHistory.setUp
    batch = history.AdmissionHistory.batch
    run_cli = history.AdmissionHistory.run_cli

    def mismatch(self, age):
        return self.batch([dict(cli.attempts()[0], at=cli.NOW - age, page=1, probe_id=f'{age:064x}')])

    def test_latest_difference_per_exit_in_unordered_files(self):
        self.current = self.batch(cli.attempts()[-2:])
        self.current['exits'].append(dict(exit_id='b' * 64, attempts=cli.attempts()))
        older = self.mismatch(90000)
        older['exits'].insert(0, dict(exit_id='b' * 64, attempts=[]))
        recent = self.mismatch(7800)
        recent['captures'] = [self.file, dict(self.page, body=None, certificate=cli.encoded(b'changed leaf'))]
        recent['exits'][0]['attempts'][0]['file'] = 0
        # Same reason in two attempts, most recent listed first.
        recent['exits'][0]['attempts'].append(dict(recent['exits'][0]['attempts'][0],
                                                   at=cli.NOW - 8100, probe_id='c' * 64))
        result = self.run_cli(recent, older)
        self.assertEqual(result, self.run_cli(older, recent))
        self.assertFalse(result['reference_pinned'])
        changed, clean = result['exits']
        self.assertIsNone(clean['quarantine'])
        for entry in clean['classes'].values():
            self.assertEqual(entry['next_check'], 'review')
        q = changed['quarantine']
        self.assertEqual(q['mismatched_attempts'], 3)
        self.assertEqual(q['last_reasons'], ['page_certificate_changed'])
        self.assertEqual(q['until'], cli.NOW + 86400 - 7800)
        self.assertEqual(q['remaining_seconds'], 86400 - 7800)
        self.assertEqual(q['next_step'], 'wait')
        self.assertEqual(q['recheck_matches_24h'], 0)
        self.assertTrue(changed['history_excluded'])
        for entry in changed['classes'].values():
            self.assertIn('page_certificate_changed', entry['reasons'])
            self.assertIn('page_body_changed', entry['reasons'])

    def test_deadline_is_inclusive_and_never_clears_exclusion(self):
        self.current = self.batch(cli.attempts()[-2:])
        with patch('proxy_workbench.vpn.admission.time.time', return_value=cli.NOW + 0.99):
            q = self.run_cli(self.mismatch(86399))['exits'][0]['quarantine']
            self.assertEqual((q['remaining_seconds'], q['next_step']), (1, 'wait'))
        q = self.run_cli(self.mismatch(86400))['exits'][0]['quarantine']
        self.assertEqual((q['remaining_seconds'], q['recheck_matches_24h']), (0, 1))
        self.assertEqual(q['next_step'], 'repeat_page_and_file')
        self.assertTrue(q['fresh_current_match'])
        self.current = self.batch(cli.attempts()[-1:])
        row = self.run_cli(self.mismatch(86400 + 4320), self.batch(cli.attempts()[:-1]))['exits'][0]
        q = row['quarantine']
        self.assertEqual((q['recheck_matches_24h'], q['required_matches']), (2, 2))
        self.assertTrue(q['investigation_required'])
        self.assertEqual(q['next_step'], 'investigate_mismatch')
        self.assertTrue(row['excluded'])
        for entry in row['classes'].values():
            self.assertEqual(entry['next_check'], 'blocked')
            self.assertEqual(entry['reasons'], ['page_body_changed'])

    def test_only_fresh_current_match_completes_recheck(self):
        old = self.mismatch(200000)
        earlier = self.batch(cli.attempts()[-3:-1])
        for rows in ([], [dict(cli.attempts()[-1], file=None)], [dict(cli.attempts()[-1], at=cli.NOW - 900)]):
            self.current = self.batch(rows)
            q = self.run_cli(earlier, old)['exits'][0]['quarantine']
            self.assertGreaterEqual(q['recheck_matches_24h'], 2)
            self.assertFalse(q['fresh_current_match'])
            self.assertEqual(q['next_step'], 'repeat_page_and_file')
        self.current = self.batch([dict(cli.attempts()[-1], at=cli.NOW - 899)])
        expired = self.batch([dict(cli.attempts()[0], at=cli.NOW - 86401)])
        q = self.run_cli(expired, old)['exits'][0]['quarantine']
        self.assertTrue(q['fresh_current_match'])
        self.assertEqual(q['recheck_matches_24h'], 1)
        self.assertEqual(q['next_step'], 'repeat_page_and_file')

    def test_current_file_restarts_wait_but_missing_parts_alone_do_not(self):
        self.current = self.batch([dict(cli.attempts()[-1], page=None)])
        self.assertIsNone(self.run_cli()['exits'][0]['quarantine'])
        self.current['captures'].append(dict(self.file, spki=cli.encoded(b'other key'), body=None))
        self.current['exits'][0]['attempts'].append(dict(cli.attempts()[-2], file=2))
        row = self.run_cli(self.mismatch(86400))['exits'][0]
        self.assertEqual(row['quarantine']['last_reasons'], ['file_spki_changed'])
        self.assertEqual(row['quarantine']['remaining_seconds'], 86400 - 4320)
        for entry in row['classes'].values():
            self.assertIn('file_spki_changed', entry['reasons'])


class ReferencePin(unittest.TestCase):
    setUp = cli.Admission.setUp
    run_cli = cli.Admission.run_cli

    def test_pin_covers_entire_reference_for_all_files(self):
        pin = hashlib.sha256(json.dumps(self.ref).encode()).hexdigest()
        previous = self.base / 'PRIVATE-archive.json'
        archive = dict(self.data, exits=[dict(exit_id=cli.ID, attempts=self.rows[:-1])])
        previous.write_text(json.dumps(archive), encoding='utf-8')
        self.rows[:] = self.rows[-1:]
        self.data['exits'].append(dict(exit_id='b' * 64, attempts=[dict(self.rows[0], page=1)]))
        flags = ('--reference-sha256', pin, '--history', str(previous))
        clean, changed = self.run_cli(cli.TARGET, *flags)
        self.assertEqual(clean['classes']['own']['next_check'], 'review')
        self.assertEqual(changed['quarantine']['last_reasons'], ['page_body_changed'])
        self.assertNotIn(pin, json.dumps([clean, changed]))
        self.ref['screening']['at'] -= 1
        self.run_cli(cli.TARGET, *flags, error='reference_digest_mismatch')
        self.run_cli(cli.TARGET, *flags, '--reference-sha256', pin, error='invalid_arguments')
        for bad in ('', 'PRIVATE', pin.upper()):
            self.run_cli(cli.TARGET, '--reference-sha256', bad, error='invalid_arguments')
