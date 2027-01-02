"""Offline timezone diagnostics. All readings and addresses are synthetic."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import leaks
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_leaks import paired


def instant(month, day, hour):
    return int(datetime(2025, month, day, hour, tzinfo=timezone.utc).timestamp())


def reading(**overrides):
    data = dict(consent=True, expected='Europe/Berlin', observed='Europe/Berlin',
                captured_at=instant(7, 1, 0), offset_minutes=120)
    data.update(overrides)
    return data


class TabTimezoneTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def test_explicit_consent_and_required_values_precede_lookup(self):
        with patch.object(leaks, '_zone_names', side_effect=AssertionError):
            for value in (False, None, 1, 'true', [], {}):
                report = leaks.evaluate_timezone(reading(consent=value))
                self.assertEqual((report['verdict'], report['reason']), ('incomplete', 'consent_required'))
                self.assertIsNone(report['zone_matches'])
                self.assertIsNone(report['offset_matches'])
            for field in ('expected', 'observed', 'captured_at', 'offset_minutes'):
                data = reading()
                del data[field]
                self.assertEqual(leaks.evaluate_timezone(data)['reason'], 'missing_' + field)
        with patch.object(leaks, '_zone_names', side_effect=OSError('PRIVATE')):
            self.assertEqual(leaks.evaluate_timezone(reading())['reason'], 'timezone_data_unavailable')

    def test_falls_back_to_system_tzpath_when_tzdata_package_missing(self):
        from zoneinfo import TZPATH
        if not any((Path(entry) / 'tzdata.zi').is_file() for entry in TZPATH):
            self.skipTest('No system TZPATH directory with tzdata.zi')
        leaks._zone_root.cache_clear()
        leaks._zone_names.cache_clear()
        self.addCleanup(leaks._zone_names.cache_clear)
        self.addCleanup(leaks._zone_root.cache_clear)
        with patch.object(leaks, 'files', side_effect=ModuleNotFoundError('tzdata')):
            self.assertEqual(leaks.evaluate_timezone(reading())['verdict'], 'match')

    def test_dst_transitions_and_aliases_use_the_given_utc_instant(self):
        spring, autumn = instant(3, 30, 1), instant(10, 26, 1)
        for when, minutes in ((spring - 1, 60), (spring, 120), (autumn - 1, 120), (autumn, 60)):
            self.assertEqual(leaks.evaluate_timezone(reading(captured_at=when, offset_minutes=minutes)),
                             dict(verdict='match', reason='timezone_match', zone_matches=True, offset_matches=True))
        for zone, alias, offset in (('America/New_York', 'US/Eastern', -240),
                                    ('Europe/Kyiv', 'Europe/Kiev', 180),
                                    ('Asia/Kathmandu', 'Asia/Katmandu', 345),
                                    ('Etc/UTC', 'UTC', 0)):
            data = reading(expected=zone, observed=alias, offset_minutes=offset)
            self.assertEqual(leaks.evaluate_timezone(data)['verdict'], 'match')

    def test_equal_offsets_are_not_equal_zones_and_diagnostics_do_not_mask_leaks(self):
        for observed, minutes, reason, zone, offset in (
                ('Europe/Paris', 120, 'zone_mismatch', False, True),
                ('Europe/Berlin', 60, 'offset_mismatch', True, False),
                ('America/New_York', -240, 'zone_and_offset_mismatch', False, False)):
            data = reading(observed=observed, offset_minutes=minutes)
            self.assertEqual(leaks.evaluate_timezone(data),
                             dict(verdict='mismatch', reason=reason, zone_matches=zone, offset_matches=offset))
        original = paired()
        unchanged = leaks.evaluate(original)
        self.assertNotIn('timezone', unchanged)
        report = leaks.evaluate(dict(original, timezone=data))
        self.assertEqual(report.pop('timezone')['verdict'], 'mismatch')
        self.assertEqual(report, unchanged)
        original['after']['dns'].append('192.0.2.53')
        self.assertEqual(leaks.evaluate(dict(original, timezone=reading()))['verdict'], 'leak_signal')

    def test_rejects_bad_types_paths_unknown_names_and_out_of_range_offsets(self):
        for fields in (dict(expected='../../PRIVATE'), dict(expected='localtime'), dict(observed='PRIVATE'),
                       dict(observed=['UTC']), dict(expected='UTC\x00'), dict(captured_at=10**100),
                       dict(captured_at=True), dict(offset_minutes=1.5), dict(offset_minutes=True),
                       dict(offset_minutes=-901), dict(offset_minutes=841), dict(extra='PRIVATE')):
            report = leaks.evaluate_timezone(reading(**fields))
            self.assertEqual(report['verdict'], 'invalid_input')
            self.assertNotIn('PRIVATE', json.dumps(report))

    def test_cli_redaction_and_exit_codes(self):
        for value, code in ((reading(), 0), (reading(offset_minutes=60), 1),
                            (reading(consent=False), 2), (reading(expected='PRIVATE'), 3),
                            (b'{"consent":true,"consent":false}', 3)):
            raw = value if isinstance(value, bytes) else json.dumps(value).encode()
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'vpn-leaks', '--timezone'],
                                  input=raw, capture_output=True, timeout=15, cwd=Path(__file__).resolve().parents[2])
            self.assertEqual((proc.returncode, proc.stderr), (code, b''))
            for marker in (b'PRIVATE', b'Berlin', b'Europe', b'120', str(instant(7, 1, 0)).encode()):
                self.assertNotIn(marker, proc.stdout)
            self.assertEqual(set(json.loads(proc.stdout)), {'verdict', 'reason', 'zone_matches', 'offset_matches'})
