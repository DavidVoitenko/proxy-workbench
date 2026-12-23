"""Independent, synthetic snapshots and a separately supplied policy."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from proxy_workbench.vpn import leaks
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_leaks import paired


def documents(now):
    now = int(now)
    common = dict(version=1, device_id='PRIVATE-device', run_id='PRIVATE-run', revision=7)
    sample = paired()
    before = dict(common, phase='before', captured_at=now - 60, channels=sample['before'])
    after = dict(common, phase='after', captured_at=now - 10, channels=sample['after'])
    policy = dict(common, valid_from=now - 120, valid_until=now + 600, expected=sample['expected'])
    return before, after, policy


def split_documents(now):
    before, after, policy = documents(now)
    browser = []
    for doc in (before, after):
        browser.append(dict(doc, captured_at=doc['captured_at'] - 3,
                            channels={'webrtc': doc['channels']['webrtc']}))
        doc['channels']['webrtc'] = 'unknown'
    return before, after, policy, *browser


def encode(*docs):
    return [json.dumps(doc).encode() for doc in docs]


class LeakPairTests(unittest.TestCase):
    now = 1_800_000_000

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def evaluate(self, docs, verdict):
        report = leaks.evaluate_pair(*encode(*docs), now=self.now)
        self.assertEqual(report['verdict'], verdict, report)
        self.assert_redacted(json.dumps(report))
        return report

    def assert_redacted(self, text):
        for marker in ('PRIVATE', '192.0.', '198.51.', '203.0.', '2001:', 'ffff:', '179999'):
            self.assertNotIn(marker, text)

    def test_valid_pair_matches_existing_comparison(self):
        result = self.evaluate(documents(self.now), 'no_leak_observed')
        self.assertEqual(result, leaks.evaluate(paired()))
        self.assertEqual(result['address_kind'], 'documentation_only')

    def test_identity_required_and_bound_to_policy(self):
        for position in range(3):
            for field, value in (('device_id', 'other'), ('run_id', 'other'), ('revision', 8),
                                 ('device_id', ''), ('run_id', 'x' * 65), ('run_id', 'bad id'),
                                 ('revision', True), ('revision', 7.0), ('version', True)):
                with self.subTest(position=position, field=field, value=value):
                    docs = documents(self.now)
                    docs[position][field] = value
                    self.evaluate(docs, 'invalid_input')
                    del docs[position][field]
                    self.evaluate(docs, 'invalid_input')

    def test_roles_exclusive_and_cannot_self_approve(self):
        before, after, policy = documents(self.now)
        for docs in ((after, before, policy), (before, before, policy), (before, after, after),
                     (before, dict(after, expected=after['channels']), policy),
                     (before, dict(after, verdict='no_leak_observed'), policy),
                     (before, after, dict(policy, channels=after['channels']))):
            self.evaluate(docs, 'invalid_input')
        del policy['expected']['dns']
        report = self.evaluate((before, after, policy), 'incomplete')
        self.assertEqual(report['checks']['dns']['reason'], 'missing_policy')
        del policy['expected']
        self.evaluate((before, after, policy), 'invalid_input')

    def test_time_bounds_and_clock_types(self):
        before, after, policy = documents(self.now)
        before['captured_at'] = policy['valid_from']
        after['captured_at'] = self.now
        policy['valid_until'] = policy['valid_from'] + leaks.MAX_WINDOW_SECONDS
        docs = before, after, policy
        self.evaluate(docs, 'no_leak_observed')
        for position, field, value in (
                (0, 'captured_at', policy['valid_from'] - 1), (0, 'captured_at', self.now),
                (1, 'captured_at', self.now + 1), (1, 'captured_at', before['captured_at'] - 1),
                (2, 'valid_until', self.now), (2, 'valid_until', policy['valid_until'] + 1),
                (2, 'valid_from', True), (2, 'valid_until', None),
                (0, 'captured_at', 1.0), (1, 'captured_at', float(self.now))):
            with self.subTest(field=field, value=value):
                changed = list(docs)
                changed[position] = dict(docs[position], **{field: value})
                self.evaluate(changed, 'invalid_input')
        for now in (True, 'now', float('nan'), float('inf'), -1, 10 ** 400):
            self.assertEqual(leaks.evaluate_pair(*encode(*docs), now=now)['verdict'], 'invalid_input')

    def test_expired_pair_and_incomplete_channels_preserve_violation(self):
        for offset in (0, -600, -86400):
            before, after, policy = documents(self.now + offset)
            docs = before, after, policy
            if offset:
                report = self.evaluate(docs, 'incomplete')
                self.assertEqual(report['checks']['ipv4']['reason'], 'stale_pair')
            before['channels'].clear()
            after['channels']['dns'].append('192.0.2.53')
            del policy['expected']['webrtc']
            report = self.evaluate(docs, 'leak_signal')
            self.assertEqual(report['checks']['dns']['outside_count'], 1)
            self.assertEqual(report['checks']['webrtc']['verdict'], 'incomplete')

    def test_missing_browser_policy_cannot_hide_a_blocked_ipv6_path(self):
        before, after, policy = documents(self.now)
        policy['expected']['ipv6'] = after['channels']['ipv6'] = 'blocked'
        del policy['expected']['webrtc']
        after['channels']['webrtc'] = ['2001:db8::4']
        report = self.evaluate((before, after, policy), 'leak_signal')
        self.assertEqual(report['checks']['webrtc']['reason'], 'blocked_ipv6_observed')

    def test_bounded_strict_json_per_document(self):
        for index in range(3):
            original = encode(*documents(self.now))
            for bad in (None, '', b'[]', b'\xff', b'[' * 5000 + b']' * 5000,
                        original[index].replace(b'"version":', b'"version":1,"version":'),
                        original[index] + b' ' * leaks.MAX_BYTES):
                raw = original.copy()
                raw[index] = bad
                result = leaks.evaluate_pair(*raw, now=self.now)
                self.assertEqual(result['verdict'], 'invalid_input')
                self.assert_redacted(json.dumps(result))

    def cli(self, arguments, code):
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'vpn-leaks', *arguments],
                              input=b'PRIVATE', capture_output=True, timeout=10,
                              cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(proc.stderr, b'')
        self.assert_redacted(proc.stdout.decode())
        self.assertEqual(proc.returncode, code, proc.stdout)
        return json.loads(proc.stdout)

    def test_cli_uses_local_files_and_ignores_stdin(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        paths = [folder / ('PRIVATE-' + name) for name in ('before', 'after', 'policy')]
        args = ['--policy', paths[2], '--before', paths[0], '--after', paths[1]]

        raw = encode(*documents(time.time()))
        for path, data in zip(paths, raw):
            path.write_bytes(data)
        self.assertEqual(self.cli(args, 0), leaks.evaluate_pair(*raw))
        after = json.loads(raw[1])
        del after['channels']['ipv6']
        paths[1].write_bytes(json.dumps(after).encode())
        self.assertEqual(self.cli(args, 2)['verdict'], 'incomplete')
        after['channels']['dns'].append('192.0.2.53')
        paths[1].write_bytes(json.dumps(after).encode())
        self.assertEqual(self.cli(args, 1)['verdict'], 'leak_signal')
        for bad in (args[:-2], args + args[:2], [*args[:-1], folder], [*args[:-1], '//PRIVATE/path']):
            self.cli(bad, 3)
        paths[1].write_bytes(b' ' * (leaks.MAX_BYTES + 1))
        self.assertEqual(self.cli(args, 3)['reason'], 'invalid_size')
        paths[1].unlink()
        self.assertEqual(self.cli(args, 3)['reason'], 'file_missing')

    def test_cli_combines_observer_files_with_independent_browser_evidence(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        docs = split_documents(time.time())
        args = []
        for name, raw in zip(('before', 'after', 'policy', 'webrtc-before', 'webrtc-after'), encode(*docs)):
            path = folder / f'PRIVATE-{name}.json'
            path.write_bytes(raw)
            args.extend((f'--{name}', path))
        self.assertEqual(self.cli(args, 0), leaks.evaluate(paired()))
        self.assertEqual([path.read_bytes() for path in args[1::2]], encode(*docs))
        self.assertEqual(self.cli(args[:-2], 2)['checks']['webrtc']['after_state'], 'unknown')
        self.assertEqual(self.cli(args + args[-2:], 3)['reason'], 'invalid_arguments')
        self.assertEqual(self.cli([*args[:-1], '//PRIVATE/path'], 3)['reason'], 'unsafe_path')

        # One missing phase must not hide an unexpected browser address.
        docs[-1]['channels']['webrtc'] = ['192.0.2.1']
        args[-1].write_bytes(encode(docs[-1])[0])
        browser = self.cli(args[:6] + args[-2:], 1)['checks']['webrtc']
        self.assertEqual((browser['before_state'], browser['after_state'], browser['baseline_matches']),
                         ('unknown', 'addresses', 1))
        args[-1].write_bytes(encode(dict(docs[-1], run_id='PRIVATE-other'))[0])
        self.assertEqual(self.cli(args, 3)['reason'], 'pair_mismatch')

    def test_browser_snapshots_require_one_run_and_strict_phase_separation(self):
        before, after, policy, first, last = split_documents(self.now)
        source = encode(before, after, policy)

        def compare(left, right):
            return leaks.evaluate_pair(*source, webrtc_before=encode(left)[0], webrtc_after=encode(right)[0],
                                       now=self.now)

        first['captured_at'] = policy['valid_from']
        last['captured_at'] = self.now
        self.assertEqual(compare(first, last), leaks.evaluate(paired()))
        for key, value in (('device_id', 'other'), ('run_id', 'other'), ('revision', 8),
                           ('revision', True), ('captured_at', 1.0), ('captured_at', self.now + 1),
                           ('captured_at', policy['valid_from'] - 1), ('expected', {}),
                           ('channels', {'webrtc': [], 'dns': []}), ('channels', None),
                           ('channels', {'webrtc': ['PRIVATE.invalid']})):
            for position in range(2):
                with self.subTest(key=key, position=position, value=value):
                    docs = [first, last]
                    docs[position] = dict(docs[position], **{key: value})
                    result = compare(*docs)
                    self.assertEqual(result['verdict'], 'invalid_input')
                    self.assert_redacted(json.dumps(result))
        self.assertEqual(compare(last, first)['reason'], 'invalid_phase')
        for left, right in ((after['captured_at'], self.now), (first['captured_at'], before['captured_at']),
                            (self.now - 20, self.now - 21)):
            result = compare(dict(first, captured_at=left), dict(last, captured_at=right))
            self.assertEqual(result['reason'], 'invalid_pair_time')

    def test_browser_files_cannot_replace_known_or_invalid_measurements(self):
        before, after, policy, first, last = split_documents(self.now)
        for existing in (['192.0.2.1'], ['198.51.100.2'], 'blocked', 'PRIVATE-invalid'):
            after['channels']['webrtc'] = existing
            result = leaks.evaluate_pair(*encode(before, after, policy), webrtc_after=encode(last)[0], now=self.now)
            self.assertEqual(result['reason'], 'conflicting_webrtc_evidence')
        for raw in (b'{"version":1,"version":1}', b' ' * (leaks.MAX_BYTES + 1), b'PRIVATE'):
            result = leaks.evaluate_pair(*encode(before, after, policy), webrtc_before=raw, now=self.now)
            self.assertIn(result['reason'], ('invalid_json', 'invalid_size'))

    def test_browser_evidence_keeps_unknown_channels_and_stale_leak_signals(self):
        before, after, policy, first, last = split_documents(self.now - 600)
        del before['channels']['webrtc']
        after['channels'].update(ipv6='unavailable', dns='unknown', webrtc=None)
        policy['expected']['ipv6'] = 'blocked'
        last['channels']['webrtc'] = ['2001:db8::8']
        result = leaks.evaluate_pair(*encode(before, after, policy), webrtc_before=encode(first)[0],
                                     webrtc_after=encode(last)[0], now=self.now)
        self.assertEqual(result['verdict'], 'leak_signal')
        rows = result['checks']
        self.assertEqual(rows['ipv4']['reason'], 'stale_pair')
        self.assertEqual(rows['ipv6']['after_state'], 'unavailable')
        self.assertEqual(rows['dns']['after_state'], 'unknown')
        self.assertEqual(rows['webrtc']['reason'], 'blocked_ipv6_observed')
