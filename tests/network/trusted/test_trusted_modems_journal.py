"""Public CLI and synthetic USB group records. No listeners or device access."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.trusted import modems_port as trusted_modems_port


def _balance(used):
    return dict(max_bytes=100, used_bytes=used, remaining_bytes=100 - used)


def _events():
    slots = [dict(slot=n, port=8000+n, seconds=900, resume_seconds=20, max_bytes=80) for n in (3, 1)]
    return [
        dict(state='listening', host='127.0.0.1', username='workbench', watch_profile=True,
             slots=slots, group_budget=_balance(0)),
        dict(state='paused', selected=3, port=8003, used_bytes=10, resume_seconds=20,
             reason='mobile_path_mismatch', group_budget=_balance(14)),
        dict(state='resumed', selected=3, port=8003, used_bytes=10, reactivated=False, group_budget=_balance(20)),
        dict(state='paused', selected=3, port=8003, used_bytes=16, resume_seconds=20,
             reason='mobile_activation_changed', group_budget=_balance(35)),
        dict(state='stopped', selected=1, used_bytes=24, reason='mobile_sim_mismatch', group_budget=_balance(40)),
        dict(state='resumed', selected=3, port=8003, used_bytes=16, reactivated=True, group_budget=_balance(40)),
        dict(state='stopped', selected=3, used_bytes=18, reason='signal', group_budget=_balance(42)),
        dict(state='group_stopped', **_balance(42)),
    ]


def _lines(rows):
    return ''.join(json.dumps(dict(command='modems', applied=False, **r)) + '\n' for r in rows)


class Journal(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'private.jsonl'
        for target in ('socket.socket', 'socket.getaddrinfo', 'proxy_workbench.network.trusted.modems.inspect',
                       'proxy_workbench.network.trusted.networks_linux._Reader', 'subprocess.run'):
            self.enterContext(patch(target, side_effect=AssertionError))
        self.enterContext(patch.object(trusted_modems_port, 'run', side_effect=AssertionError))

    def cli(self, stream, *args, status=0):
        out = io.StringIO()
        source = io.StringIO(stream) if isinstance(stream, str) else stream
        with patch('sys.stdin', source), patch('sys.stdout', out):
            code = __main__.main(['trusted-networks', 'modems', *args])
        self.assertEqual(code, status, out.getvalue())
        return out.getvalue()

    def summary(self, stream, status=0, save=False):
        args = ['--save-journal', str(self.path)] if save else ['--read-journal']
        result = json.loads(self.cli(stream, *args, status=status))
        self.assertIs(result['applied'], False)
        self.assertEqual(result['state'], 'journal')
        self.assertIs(result['complete'], status == 0)
        return result

    def rejected(self, stream, *args, reason='invalid_mobile_journal'):
        self.assertEqual(json.loads(self.cli(stream, *(args or ['--read-journal']), status=3)),
                         dict(command='modems', applied=False, outcome='rejected', reason=reason))

    def tagged(self):
        def emit(args, stream, report):
            for event in _events():
                report(**event)
            return 3
        with patch.object(trusted_modems_port, 'run', emit):
            return self.cli('', '--start-ports', '3', '1', '--watch-profile', '--confirm-owned-service', status=3)

    @unittest.skipUnless(os.name == 'posix', 'private POSIX journal')
    def test_round_trip_real_report_envelope_and_private_file(self):
        source = self.tagged()
        first = json.loads(source.splitlines()[0])
        outcome = self.summary(source, save=True)
        self.assertTrue(outcome['watch_profile'] and outcome['session_checked'])
        self.assertEqual(outcome['group_budget'], dict(_balance(42), last_observed_used_bytes=42))
        slot, other = outcome['slots']
        self.assertEqual((slot['selected'], other['selected']), (3, 1))
        self.assertEqual((slot['interruptions'], slot['resumptions'], slot['reactivations']), (2, 2, 1))
        self.assertEqual(slot['last_interruption_reason'], 'mobile_activation_changed')
        self.assertEqual(slot['last_resume'], 'new_activation')
        self.assertEqual((slot['stop_reason'], other['stop_reason']), ('signal', 'mobile_sim_mismatch'))
        self.assertEqual((slot['used_bytes'], other['used_bytes']), (18, 24))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        journal = self.path.read_text()
        self.assertEqual(self.summary(journal), outcome)
        for word in ('127.0.0.1', 'username', 'workbench', 'port', first['session_id']):
            self.assertNotIn(word, journal + str(outcome))
        self.rejected(source, '--save-journal', str(self.path), reason='mobile_journal_exists')
        self.assertEqual(self.path.read_text(), journal)

    def test_new_sessions_detect_spliced_reordered_and_missing_records(self):
        one, two = self.tagged().splitlines(True), self.tagged().splitlines(True)
        self.assertNotEqual(json.loads(one[0])['session_id'], json.loads(two[0])['session_id'])
        for bad in (one + two, one[:3] + two[3:], one[:1] + one[3:], one[:4] + one[3:],
                    one[:4] + _lines(_events()[4:]).splitlines(True)):
            self.rejected(''.join(bad))

    def test_all_crash_cuts_preserve_only_observed_counters(self):
        rows = _events()
        prefix = _lines(rows[:5])
        tail = _lines(rows[5:6]).rstrip()
        for i in range(len(tail)):
            result = self.summary(prefix + tail[:i], status=1)
            self.assertEqual(result['truncated_line'], i > 0)
            first, second = result['slots']
            self.assertEqual((first['interruptions'], first['last_resume']), (2, 'original_activation'))
            self.assertEqual((first['last_state'], first['stop_reason']), ('paused', None))
            self.assertEqual((second['stop_reason'], second['used_bytes']), ('mobile_sim_mismatch', 24))
            for report, observed in ((first, 16), (result['group_budget'], 40)):
                self.assertEqual(report['last_observed_used_bytes'], observed)
                self.assertIsNone(report['used_bytes'])
                self.assertIsNone(report['remaining_bytes'])
        self.assertTrue(self.summary(_lines(rows).rstrip())['complete'])
        result = self.summary(_lines(rows[:-1]), status=1)
        self.assertTrue(all(s['used_bytes'] is not None for s in result['slots']))
        self.assertIsNone(result['group_budget']['remaining_bytes'])

    @unittest.skipUnless(os.name == 'posix', 'private POSIX journal')
    def test_incomplete_capture_saved_without_tail_or_identifiers(self):
        source = _lines(_events()[:2]) + '{"state":"sensitive-fragment'
        result = self.summary(source, status=1, save=True)
        self.assertTrue(result['truncated_line'])
        self.assertFalse(result['session_checked'])
        saved = self.path.read_text()
        self.assertNotIn('sensitive-fragment', saved)
        self.assertEqual(self.summary(saved, status=1), result)

    def test_independent_caps_timeout_and_ordinary_resume(self):
        rows = _events()[:3]
        rows[0].pop('watch_profile')
        rows[2].pop('reactivated')
        for row in rows:
            row.pop('group_budget')
        rows.extend([dict(rows[1]), dict(state='stopped', selected=3, used_bytes=10, reason='mobile_resume_timeout'),
                     dict(state='stopped', selected=1, used_bytes=80, reason='traffic_limit')])
        report = self.summary(_lines(rows))
        self.assertFalse(report['watch_profile'])
        self.assertIsNone(report['group_budget'])
        self.assertEqual(report['slots'][0]['stop_reason'], 'mobile_resume_timeout')
        self.assertEqual(report['slots'][1]['remaining_bytes'], 0)

    def test_long_interleaved_session_and_final_nonzero_balance(self):
        opening, pause, resume, *_ = _events()
        opening['slots'][0]['resume_seconds'] = 1
        rows = [opening]
        for i in range(500):
            balance = _balance(20 + i // 10)
            rows.extend([dict(pause, resume_seconds=1, group_budget=balance),
                         dict(resume, group_budget=balance, reactivated=i % 2 == 0)])
        rows.extend([dict(state='stopped', selected=n, used_bytes=used, reason='expired', group_budget=_balance(70))
                     for n, used in ((1, 60), (3, 10))])
        rows.append(dict(state='group_stopped', **_balance(70)))
        result = self.summary(_lines(rows))
        slot = result['slots'][0]
        self.assertEqual((slot['interruptions'], slot['resumptions'], slot['reactivations']), (500, 500, 250))
        self.assertEqual(result['group_budget']['remaining_bytes'], 30)

    def test_last_charge_can_stop_paused_slot_before_spender(self):
        rows = _events()[:2]
        rows[0]['slots'][1]['max_bytes'] = 120
        rows.extend([dict(state='stopped', selected=n, used_bytes=value, reason='group_traffic_limit',
                          group_budget=_balance(100)) for n, value in ((3, 10), (1, 90))])
        rows.append(dict(state='group_stopped', **_balance(100)))
        report = self.summary(_lines(rows))
        self.assertEqual(report['group_budget']['remaining_bytes'], 0)

    def test_impossible_attribution_even_when_final_totals_match(self):
        rows = _events()
        rows[2]['group_budget'] = _balance(31)  # Only slot 1 could have spent the extra bytes.
        self.rejected(_lines(rows))
        rows = _events()
        rows[2]['group_budget'] = _balance(30)
        rows[3]['group_budget'] = _balance(36)
        rows[3]['used_bytes'] = 17  # Claims 7 bytes since resume, group spent only 6.
        self.rejected(_lines(rows[:4]))

    def test_reject_inconsistent_inputs_and_unsafe_fields(self):
        for index, changes in (
                (0, dict(host='private.invalid')), (0, dict(group_budget=_balance(1))),
                (1, dict(selected=True)), (1, dict(port=8001)), (1, dict(used_bytes=15)),
                (1, dict(resume_seconds=19)), (1, dict(reason='sensitive')),
                (2, dict(reactivated=1)), (2, dict(used_bytes=11)), (2, dict(group_budget=_balance(12))),
                (3, dict(reason='mobile_sim_mismatch')), (3, dict(used_bytes=9)),
                (4, dict(reason='group_traffic_limit')), (4, dict(reason='traffic_limit')), (4, dict(reason='signal')),
                (4, dict(group_budget=dict(_balance(40), remaining_bytes=61))),
                (4, dict(group_budget=dict(_balance(40), max_bytes=101, remaining_bytes=61))),
                (5, dict(token='sensitive')), (6, dict(used_bytes=18.0)), (7, dict(used_bytes=41, remaining_bytes=59))):
            rows = _events()
            rows[index].update(changes)
            with self.subTest(index=index, changes=changes):
                self.rejected(_lines(rows))
        for changes in (dict(slot=3), dict(port=8003), dict(serial='sensitive'), dict(seconds=1)):
            rows = _events()
            rows[0]['slots'][1].update(changes)
            self.rejected(_lines(rows))
        rows = _events()
        for bad in (rows[1:], rows[:2] + rows[1:], rows[:1] + rows[2:], rows[:5] + rows[4:],
                    rows[:-2] + rows[-1:], rows + rows, rows + rows[-1:]):
            self.rejected(_lines(bad))

    def test_bad_json_tty_and_mode_conflicts(self):
        rows = _events()
        prefix = _lines(rows[:2])
        for bad in ('', ' ', '{', '{"state":"preflight"}', prefix + '{\n', prefix + '{oops',
                    prefix + '\n', prefix + '[]', prefix + '{"secret":1,"secret":2}',
                    prefix.replace('"max_bytes":', '"max_bytes":1,"max_bytes":'),
                    prefix + '[' * 10000, prefix + '{' + ' ' * 17000, _lines(rows) + '{'):
            self.rejected(bad)
        tty = io.StringIO(prefix)
        tty.isatty = lambda: True
        self.rejected(tty)
        for extra in (['--select', '0'], ['--preflight', '1'], ['--watch-profile'], ['--start-ports', '1'],
                      ['--confirm-owned-service'], ['--save-journal', str(self.path)]):
            self.rejected(prefix, '--read-journal', *extra, reason='invalid_arguments')
        self.assertFalse(self.path.exists())

    @unittest.skipUnless(os.name == 'posix', 'private POSIX journal')
    def test_invalid_stream_never_published_nor_symlink_followed(self):
        stream = _lines(_events())
        self.rejected(stream + stream, '--save-journal', str(self.path))
        self.assertEqual(list(self.path.parent.iterdir()), [])
        target = self.path.with_name('untouched')
        self.path.symlink_to(target)
        self.rejected(stream, '--save-journal', str(self.path), reason='mobile_journal_exists')
        self.assertFalse(target.exists())
