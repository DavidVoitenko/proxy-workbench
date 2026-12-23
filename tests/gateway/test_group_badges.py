"""Per-group shields.io badges and home-dashboard JSON, on synthetic data only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway, group_metrics as gm, group_ports
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_metrics import IDS, NOW, SECRETS, config, group, standard


TEN_MIN = NOW - 600


def names(key=b''):
    return {item: gm.pseudonym(value, key) for item, value in IDS.items()}


def assorted():
    """Five groups: explicit selections of 3, 2 and 1 addresses, and two pool/tag groups."""
    doc = standard()
    selections = dict(settled=['aaaaaaaaaaaaaaa1', 'aaaaaaaaaaaaaaa2', 'aaaaaaaaaaaaaaa3'],
                      held=None, unlimited=['aaaaaaaaaaaaaaa1', 'aaaaaaaaaaaaaaa2'], rolled=None,
                      spent=['aaaaaaaaaaaaaaa1'])
    for item, key in zip(doc['groups'], ('settled', 'held', 'unlimited', 'rolled', 'spent')):
        item['selection'] = selections[key]
    return doc


class GroupBadgeTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener opened')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out, self.metrics, self.working = root / 'badges', root / 'metrics', root / 'working.json'
        self.enterContext(patch.object(gm, 'time', SimpleNamespace(time=lambda: NOW)))
        self.name = names()

    def save(self, doc):
        (self.home / group_ports.CONFIG).write_text(json.dumps(doc), encoding='utf-8')

    def readings(self, groups, raw=None):
        doc = dict(schema=1, groups={name: dict(working=count, checked_at=checked)
                                     for name, (count, checked) in groups.items()})
        self.working.write_text(raw if raw is not None else json.dumps(doc), encoding='utf-8')
        return str(self.working)

    def assertClean(self, text):
        for marker in (*SECRETS, str(self.home), str(self.working), 'aaaaaaaaaaaaaaa', 'http', '@', 'DE"'):
            self.assertNotIn(marker, text)

    def cli(self, *options, status=0, data=None):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = gm.main(['--data', str(data or self.home), *options])
        self.assertEqual(actual, status, log.getvalue())
        self.assertClean(log.getvalue())
        return log.getvalue()

    def badge(self, name):
        body = json.loads((self.out / gm.SHIELDS_DIR / f'{name}.json').read_text(encoding='utf-8'))
        self.assertTrue(gm.valid_badge(body), body)
        return body

    def board(self, working=None, **options):
        data, assigned = gm._collect(self.home, NOW, b'')
        return gm.dashboard(data, assigned, working, **options)

    def test_budget_only_badges_never_claim_availability(self):
        self.save(assorted())
        board = self.board()
        groups, name = board['groups'], self.name
        self.assertEqual((board['working_source'], board['working_dropped'], board['working_max_age_seconds']),
                         ('none', None, None))
        self.assertEqual({key: groups[name[key]]['state'] for key in IDS}, dict(
            settled='metered', held='reserved', unlimited='unlimited', rolled='metered', spent='exhausted'))
        self.assertEqual({key: groups[name[key]]['assigned'] for key in IDS},
                         dict(settled=3, held=None, unlimited=2, rolled=None, spent=1))
        for item in groups.values():
            self.assertEqual(set(item), set(gm.BADGE_KEYS))
            self.assertIsNone(item['working'])
        messages = {key: json.loads(gm.render_badge(groups[name[key]]))['message'] for key in IDS}
        self.assertEqual(messages, dict(settled='3 assigned · 750 kB of 1 MB left',
                                        held='≥100 kB of 500 kB used', unlimited='2 assigned · no limit',
                                        rolled='300 kB of 300 kB left', spent='1 assigned · limit reached'))
        for message in messages.values():
            self.assertNotIn('working', message)
        sample = gm.sample(self.home)
        for key in gm.GROUP_KEYS:
            self.assertEqual({n: item[key] for n, item in groups.items()},
                             {n: item[key] for n, item in sample['groups'].items()})

    def test_fresh_consistent_readings_show_working_of_assigned(self):
        self.save(assorted())
        name = self.name
        future, unknown = NOW + gm.CLOCK_SKEW + 1, 'g' + '0' * 16
        working = gm.read_working(self.readings({
            name['settled']: (2, TEN_MIN), name['unlimited']: (0, NOW), name['held']: (4, TEN_MIN),
            name['spent']: (1, NOW), name['rolled']: (9, NOW - 3601), unknown: (1, NOW)}))
        board = self.board(working)
        groups = board['groups']
        self.assertEqual(board['working_dropped'], dict(unmatched=1, rejected=0, stale=1))
        self.assertEqual((groups[name['settled']]['state'], groups[name['settled']]['working'],
                          groups[name['settled']]['working_age_seconds']), ('working', 2, 600))
        badge = json.loads(gm.render_badge(groups[name['settled']], label='team proxies'))
        self.assertEqual((badge['label'], badge['message'], badge['color']),
                         ('team proxies', '2 working of 3 assigned · 10 min ago', 'brightgreen'))
        self.assertEqual(json.loads(gm.render_badge(groups[name['unlimited']]))['message'],
                         '0 working of 2 assigned · just now')
        self.assertEqual(groups[name['unlimited']]['state'], 'down')
        # A pool group has no known assigned count, so no "of N" is shown.
        self.assertEqual(json.loads(gm.render_badge(groups[name['held']]))['message'], '4 working · 10 min ago')
        # A spent limit outranks a working reading.
        self.assertEqual(groups[name['spent']]['state'], 'exhausted')
        # The stale reading is removed from the output, not shown as old data.
        self.assertIsNone(groups[name['rolled']]['working'])
        self.assertEqual(groups[name['rolled']]['state'], 'metered')
        # Readings from the future or above the assigned count are rejected.
        working = {name['settled']: (4, NOW), name['unlimited']: (1, future), name['held']: (99, NOW)}
        board = self.board(working, max_age=60)
        self.assertEqual(board['working_dropped'], dict(unmatched=0, rejected=2, stale=0))
        self.assertEqual(board['groups'][name['held']]['working'], 99)
        self.assertEqual(board['working_max_age_seconds'], 60)

    def test_working_file_is_parsed_strictly(self):
        name = self.name['settled']
        good = {name: (1, NOW)}
        self.assertEqual(gm.read_working(self.readings(good)), good)
        entry = f'"{name}": {{"working": 1, "checked_at": {NOW}}}'
        bad = ['{', '\xff', '[]', '{"schema": 1}', '{"schema": true, "groups": {}}',
               '{"schema": 2, "groups": {}}', '{"schema": 1, "groups": {}, "extra": 1}',
               f'{{"schema": 1, "groups": {{{entry}, {entry}}}}}',
               '{"schema": 1, "schema": 1, "groups": {}}',
               f'{{"schema": 1, "groups": {{"{name.upper()}": {{"working": 1, "checked_at": {NOW}}}}}}}',
               f'{{"schema": 1, "groups": {{"Germany secret": {{"working": 1, "checked_at": {NOW}}}}}}}',
               f'{{"schema": 1, "groups": {{"{name}": {{"working": true, "checked_at": {NOW}}}}}}}',
               f'{{"schema": 1, "groups": {{"{name}": {{"working": -1, "checked_at": {NOW}}}}}}}',
               f'{{"schema": 1, "groups": {{"{name}": {{"working": 1.0, "checked_at": {NOW}}}}}}}',
               f'{{"schema": 1, "groups": {{"{name}": {{"working": 1, "checked_at": 0}}}}}}',
               f'{{"schema": 1, "groups": {{"{name}": {{"working": 1, "checked_at": {NOW}, "x": 1}}}}}}',
               f'{{"schema": 1, "groups": {{"{name}": {{"working": 1}}}}}}']
        for raw in bad:
            with self.subTest(raw=raw[:40]):
                with self.assertRaises(ValueError):
                    gm.read_working(self.readings({}, raw=raw))
        link = self.working.with_name('link.json')
        self.readings(good)
        link.symlink_to(self.working)
        with self.assertRaises(ValueError):
            gm.read_working(link)
        with patch.object(gm, 'MAX_WORKING_BYTES', 16), self.assertRaises(ValueError):
            gm.read_working(self.working)
        with self.assertRaises(OSError):
            gm.read_working(self.working.with_name('missing.json'))

    def test_badges_are_written_validated_and_pruned(self):
        self.save(assorted())
        name = self.name
        self.readings({name['settled']: (2, TEN_MIN)})
        log = json.loads(self.cli('--badges', str(self.out), '--working', str(self.working)))
        self.assertEqual((log['result'], log['badges'], log['removed'], log['working'], log['dropped']),
                         ('badges_written', 5, 0, 1, dict(unmatched=0, rejected=0, stale=0)))
        board = json.loads((self.out / gm.DASHBOARD_FILE).read_text(encoding='utf-8'))
        self.assertEqual(set(board), set(gm.DASHBOARD_KEYS))
        self.assertEqual(board['generated_at'], NOW)
        self.assertEqual(sorted(os.listdir(self.out / gm.SHIELDS_DIR)), sorted(f'{n}.json' for n in name.values()))
        for item in name.values():
            self.badge(item)
            mode = (self.out / gm.SHIELDS_DIR / f'{item}.json').stat().st_mode
            self.assertEqual(stat.S_IMODE(mode), 0o666 if os.name == 'nt' else 0o644)
        self.assertEqual(self.badge(name['settled'])['message'], '2 working of 3 assigned · 10 min ago')
        for path in (self.out / gm.DASHBOARD_FILE, *(self.out / gm.SHIELDS_DIR).iterdir()):
            self.assertClean(path.read_text(encoding='utf-8'))
        # Unrelated files and links that merely look like badges stay.
        keep = self.out / gm.SHIELDS_DIR / 'README.txt'
        keep.write_text('mine', encoding='utf-8')
        outside = self.out.parent / 'outside.json'
        outside.write_text('{}', encoding='utf-8')
        linked = self.out / gm.SHIELDS_DIR / ('g' + 'f' * 16 + '.json')
        linked.symlink_to(outside)
        self.save(config(*[item for item in assorted()['groups'] if item['id'] != IDS['spent']]))
        log = json.loads(self.cli('--badges', str(self.out)))
        self.assertEqual((log['badges'], log['removed'], log['working'], log['dropped']), (4, 1, 0, None))
        self.assertFalse((self.out / gm.SHIELDS_DIR / f"{name['spent']}.json").exists())
        self.assertTrue(keep.exists() and linked.is_symlink() and outside.exists())
        # Without the opt-in file the working reading is gone from the output.
        self.assertEqual(self.badge(name['settled'])['message'], '3 assigned · 750 kB of 1 MB left')
        self.assertFalse(any(path.name.endswith('.tmp') for path in self.out.rglob('*')))

    def test_damaged_or_missing_snapshot_turns_every_badge_red(self):
        self.save(assorted())
        self.cli('--badges', str(self.out))
        (self.home / group_ports.CONFIG).write_text('{', encoding='utf-8')
        log = json.loads(self.cli('--badges', str(self.out)))
        self.assertEqual((log['snapshot'], log['badges'], log['removed']), ('corrupt', 5, 0))
        for item in self.name.values():
            self.assertEqual(self.badge(item), dict(schemaVersion=1, label='proxies', message='check failed',
                                                    color='red', cacheSeconds=300, isError=True))
        self.assertEqual(json.loads((self.out / gm.DASHBOARD_FILE).read_text(encoding='utf-8'))['groups'], {})
        self.cli('--badges', str(self.out), status=2, data=self.home / 'missing')
        self.assertEqual(len(os.listdir(self.out / gm.SHIELDS_DIR)), 5)
        # An empty but valid snapshot removes every badge.
        (self.home / group_ports.CONFIG).unlink()
        log = json.loads(self.cli('--badges', str(self.out)))
        self.assertEqual((log['snapshot'], log['badges'], log['removed']), ('absent', 0, 5))
        self.assertEqual(os.listdir(self.out / gm.SHIELDS_DIR), [])

    def test_pseudonym_collision_fails_closed(self):
        self.save(assorted())
        with patch.object(gm, 'pseudonym', return_value='g' + '1' * 16):
            board = self.board()
        self.assertEqual((board['snapshot'], board['groups']), ('corrupt', {}))

    def test_key_file_pseudonyms_must_match_the_working_file(self):
        self.save(assorted())
        key_file = self.out.parent / 'key'
        # A fixed key keeps the privacy markers deterministic.
        key_file.write_bytes(b'k' * 32)
        key = gm.load_key(key_file)
        keyed = names(key)
        self.readings({self.name['settled']: (1, NOW), keyed['held']: (2, NOW)})
        board = json.loads(self.cli('--format', 'dashboard', '--key-file', str(key_file),
                                    '--working', str(self.working)))
        self.assertEqual(board['working_dropped'], dict(unmatched=1, rejected=0, stale=0))
        self.assertEqual(board['groups'][keyed['held']]['working'], 2)
        self.assertNotIn(self.name['settled'], board['groups'])

    def test_dashboard_output_matches_the_api_and_the_written_sample(self):
        self.save(assorted())
        printed = self.cli('--format', 'dashboard')
        self.assertEqual(printed, gm.render_dashboard(self.board()))
        self.cli('--write', str(self.metrics), '--badges', str(self.out), '--label', 'lab-1')
        sample = json.loads((self.metrics / gm.OUTPUT_FILES['json']).read_text(encoding='utf-8'))
        board = json.loads((self.out / gm.DASHBOARD_FILE).read_text(encoding='utf-8'))
        self.assertEqual((board['generated_at'], sorted(board['groups'])), (sample['t'], sorted(sample['groups'])))
        self.assertEqual(self.badge(self.name['held'])['label'], 'lab-1')
        # The same folder can hold both exports: their names never collide.
        self.cli('--write', str(self.metrics), '--badges', str(self.metrics))
        self.assertTrue((self.metrics / gm.DASHBOARD_FILE).is_file())
        self.assertTrue(set(gm.OUTPUT_FILES.values()).isdisjoint({gm.DASHBOARD_FILE, gm.SHIELDS_DIR, gm.HISTORY_FILE}))

    def test_invalid_arguments_and_inputs_change_nothing(self):
        self.save(assorted())
        working = self.readings({self.name['settled']: (1, NOW)})
        for options in (['--working', working], ['--label', 'x'], ['--format', 'json', '--working', working],
                        ['--badges', str(self.out), '--format', 'json'],
                        ['--badges', str(self.out), '--working-max-age', '600'],
                        ['--badges', str(self.out), '--working', working, '--working-max-age', '59'],
                        ['--badges', str(self.out), '--label', 'http://user:pw@x'],
                        ['--badges', str(self.out), '--label', '']):
            with self.subTest(options=options[-2:]):
                self.assertIn('invalid_arguments', self.cli(*options, status=2))
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            self.assertEqual(gm.main(['--history', str(self.working), '--badges', str(self.out)]), 2)
        self.assertNotIn(str(self.out), log.getvalue())
        self.readings({}, raw='{"schema": 1, "groups": {"g1": {}}}')
        self.assertIn('invalid_working', self.cli('--badges', str(self.out), '--working', str(self.working),
                                                  status=2))
        self.assertFalse(self.out.exists())
        for target in (self.home, self.home / 'exports' / 'badges'):
            with self.subTest(target=target.name):
                self.assertIn('invalid_output', self.cli('--badges', str(target), status=2))
        self.out.mkdir()
        (self.out / gm.SHIELDS_DIR).symlink_to(self.out.parent)
        self.assertIn('write_failed', self.cli('--badges', str(self.out), status=1))
        self.assertFalse((self.out / gm.DASHBOARD_FILE).exists())

    def test_sizes_round_down_and_badges_are_checked(self):
        self.assertEqual([gm._size(value) for value in (0, 64, 999, 999_999, 1_000_000, 1_250_000, 7 * 10**12)],
                         ['0 B', '64 B', '999 B', '999.9 kB', '1 MB', '1.2 MB', '7 TB'])
        good = json.loads(gm.render_failed_badge(label='proxies'))
        self.assertTrue(gm.valid_badge(good))
        for change in (dict(schemaVersion=2), dict(schemaVersion=True), dict(label='a' * 33), dict(message=''),
                       dict(color='#ff0000'), dict(cacheSeconds=10), dict(isError=False), dict(logo='x')):
            with self.subTest(change=change):
                self.assertFalse(gm.valid_badge(dict(good, **change)))


if __name__ == '__main__':
    unittest.main()
