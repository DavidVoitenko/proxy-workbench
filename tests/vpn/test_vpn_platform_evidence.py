"""Synthetic per-OS VPN test snapshots. Every address is a numeric test string; nothing is contacted."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.vpn import platform_evidence as pe
from tests.support.offline_guard import offline_network


NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
REV = 'a1b2c3d4e5f6'
CORE = '1.19.17'
OCTET = {'windows': 11, 'macos': 12, 'linux': 13}
PRIVATE = ('11.1.', '12.1.', '13.1.', '2600:', '192.0.', '198.51.', '203.0.', '2001:', 'iface-private',
           'PRIVATE', REV, CORE, 'build-private')


def leaks(os_name):
    """Generated public-shaped literals per OS so that no snapshot is reused."""
    n = OCTET[os_name]
    return dict(version=1,
                expected=dict(ipv4=[f'{n}.1.1.2'], ipv6=[f'2600:{n}::2'], dns=[f'{n}.1.1.53'],
                              webrtc=[f'{n}.1.1.2']),
                before=dict(ipv4=[f'{n}.1.1.1'], ipv6=[f'2600:{n}::1'], dns=[f'{n}.1.1.52'],
                            webrtc=[f'{n}.1.1.1']),
                after=dict(ipv4=[f'{n}.1.1.2'], ipv6=[f'2600:{n}::2'], dns=[f'{n}.1.1.53'],
                           webrtc=[f'{n}.1.1.2']))


def routes(os_name):
    n = OCTET[os_name]
    return dict(version=1, os=os_name, routes=dict(format='records', items=[
        dict(destination='0.0.0.0/0', gateway=f'{n}.1.0.1', interface='iface-private', metric=100),
        dict(destination=f'{n}.1.0.0/24', interface='iface-private', metric=100),
        dict(destination='::/0', gateway=f'2600:{n}::1', interface='iface-private', metric=100)]),
        system_proxy=dict(format='none'),
        plan=dict(full_tunnel=True, ipv6='tunnel', prefixes=['10.66.0.0/24'],
                  ports=dict(port=0, api_port=8765, gateway_port=8899)))


CLEAN = {
    'physical_capture': dict(interface='physical', duration_seconds=60, packets_total=900, packets_outside_exit=0),
    'datagrams': dict(duration_seconds=60, packets_total=400, ipv6_outside=0, quic_outside=0,
                      udp_other_outside=0, ipv6_probe='rejected'),
    'kill_switch': dict(core_terminated='observed', duration_seconds=30, requests_attempted=20,
                        requests_succeeded=0, packets_total=0, packets_outside_exit=0),
    'sleep_wake': dict(transitions=2, recovered=2, duration_seconds=120, packets_total=300, packets_outside_exit=0),
    'network_change': dict(transitions=3, recovered=3, duration_seconds=120, packets_total=300,
                           packets_outside_exit=0),
}


def run(os_name, scenario, evidence=None, **extra):
    item = dict(id=f'{os_name}-{scenario}'.replace('_', '-'), os=os_name, os_release='build-private',
                scenario=scenario, phase=pe.SCENARIOS[scenario][0], app_revision=REV, core_version=CORE,
                collected_at='2026-12-14T10:00:00Z', source='own_test', status='measured')
    if evidence is None:
        evidence = (leaks(os_name) if scenario == 'leak_channels' else routes(os_name)
                    if scenario == 'route_conflicts' else deepcopy(CLEAN[scenario]))
    item['evidence'] = evidence
    item.update(extra)
    return item


def document(runs=None):
    if runs is None:
        runs = [run(os_name, scenario) for os_name in pe.OSES for scenario in pe.SCENARIOS]
    return dict(format=pe.FORMAT, version=1, subject=dict(app_revision=REV, core_version=CORE), runs=runs)


class PlatformEvidenceTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def evaluate(self, doc, **options):
        options.setdefault('now', NOW)
        report = pe.evaluate_json(json.dumps(doc).encode(), **options)
        self.assertEqual(report, pe.evaluate(json.loads(json.dumps(doc)), **options))
        text = json.dumps(report)
        for marker in PRIVATE:
            self.assertNotIn(marker, text)
        self.assertIs(report['can_enable_tunnel'], False)
        self.assertIs(report['protection_confirmed'], False)
        return report

    def cell(self, report, os_name, condition):
        cell = report['platforms'][os_name][condition]
        return cell['state'], cell['reason']

    def test_complete_original_evidence_closes_baseline_but_never_enables_or_confirms(self):
        report = self.evaluate(document())
        self.assertEqual(report['verdict'], 'baseline_closed')
        self.assertEqual(report['gaps'], [])
        self.assertEqual(report['baseline'], {name: dict(closed=5, total=5) for name in pe.OSES})
        self.assertEqual(self.cell(report, 'linux', 'egress_ip'), ('closed', 'within_policy'))
        self.assertEqual(self.cell(report, 'macos', 'route_conflicts'), ('closed', 'no_conflict_observed'))
        self.assertEqual(report['expectation'], 'not_supplied')

    def test_missing_os_and_scenario_are_reported_as_concrete_gaps(self):
        doc = document([run('linux', scenario) for scenario in pe.SCENARIOS if scenario != 'kill_switch'])
        report = self.evaluate(doc)
        self.assertEqual(report['verdict'], 'gaps')
        self.assertEqual(report['baseline']['linux'], dict(closed=4, total=5))
        self.assertEqual(report['baseline']['windows']['closed'], 0)
        self.assertIn(dict(os='linux', condition='kill_switch', group='baseline', state='missing',
                           reason='missing'), report['gaps'])
        self.assertEqual(report['gaps'][0]['group'], 'baseline')
        self.assertEqual({gap['os'] for gap in report['gaps']}, set(pe.OSES))

    def test_errors_absence_synthetic_and_documentation_addresses_are_distinguished(self):
        doc = document()
        rows = doc['runs']
        by = {(r['os'], r['scenario']): r for r in rows}
        failed = by['windows', 'kill_switch']
        failed.update(status='error')
        del failed['evidence']
        skipped = by['macos', 'datagrams']
        skipped.update(status='not_run')
        del skipped['evidence']
        by['linux', 'physical_capture']['source'] = 'synthetic'
        from tests.vpn.test_vpn_leaks import paired  # documentation ranges from the leak fixture
        by['linux', 'leak_channels']['evidence'] = paired()
        report = self.evaluate(doc)
        self.assertEqual(report['verdict'], 'gaps')
        self.assertEqual(self.cell(report, 'windows', 'kill_switch'), ('gap', 'run_error'))
        self.assertEqual(self.cell(report, 'macos', 'datagrams'), ('gap', 'not_run'))
        self.assertEqual(self.cell(report, 'linux', 'physical_capture'), ('gap', 'synthetic_only'))
        self.assertEqual(self.cell(report, 'linux', 'dns'), ('gap', 'synthetic_only'))
        self.assertEqual((report['runs']['run_error'], report['runs']['not_run'], report['runs']['synthetic_only']),
                         (1, 1, 2))

    def test_leak_and_failure_signals_come_from_measurements_not_claims(self):
        doc = document()
        by = {(r['os'], r['scenario']): r for r in doc['runs']}
        by['linux', 'leak_channels']['evidence']['after']['dns'].append('13.1.1.52')
        by['macos', 'kill_switch']['evidence']['requests_succeeded'] = 3
        by['windows', 'datagrams']['evidence'].update(quic_outside=2)
        by['windows', 'sleep_wake']['evidence'].update(recovered=1)
        report = self.evaluate(doc)
        self.assertEqual(report['verdict'], 'failure_signal')
        self.assertEqual(self.cell(report, 'linux', 'dns'), ('failed', 'outside_allowlist'))
        self.assertEqual(self.cell(report, 'linux', 'egress_ip'), ('closed', 'within_policy'))
        self.assertEqual(self.cell(report, 'macos', 'kill_switch'), ('failed', 'requests_succeeded_without_core'))
        self.assertEqual(self.cell(report, 'windows', 'datagrams'), ('failed', 'datagrams_outside_tunnel'))
        self.assertEqual(self.cell(report, 'windows', 'sleep_wake'), ('failed', 'not_recovered'))
        for claim in (dict(passed=True), dict(verdict='no_leak_observed'), dict(status='passed')):
            bad = document()
            bad['runs'][0].update(claim)
            self.assertEqual(self.evaluate(bad)['verdict'], 'invalid_input')
            bad = document()
            bad['runs'][2]['evidence'].update(claim)
            self.assertEqual(self.evaluate(bad)['reason'], 'invalid_evidence_fields')

    def test_incomplete_measurements_stay_open(self):
        doc = document()
        by = {(r['os'], r['scenario']): r for r in doc['runs']}
        by['linux', 'physical_capture']['evidence']['packets_total'] = 0
        by['linux', 'datagrams']['evidence']['ipv6_probe'] = 'unknown'
        by['linux', 'kill_switch']['evidence']['core_terminated'] = 'unknown'
        by['macos', 'leak_channels']['evidence']['after']['ipv6'] = 'unknown'
        del by['windows', 'route_conflicts']['evidence']['plan']
        report = self.evaluate(doc)
        self.assertEqual(report['verdict'], 'gaps')
        self.assertEqual(self.cell(report, 'linux', 'physical_capture'), ('gap', 'capture_empty'))
        self.assertEqual(self.cell(report, 'linux', 'datagrams'), ('gap', 'ipv6_probe_unknown'))
        self.assertEqual(self.cell(report, 'linux', 'kill_switch'), ('gap', 'core_termination_unknown'))
        self.assertEqual(self.cell(report, 'macos', 'egress_ip'), ('gap', 'missing_observation'))
        self.assertEqual(self.cell(report, 'macos', 'dns'), ('closed', 'within_policy'))
        self.assertEqual(self.cell(report, 'windows', 'route_conflicts')[0], 'gap')
        self.assertEqual(report['baseline']['windows'], dict(closed=5, total=5))

    def test_conflicting_superseded_and_reused_snapshots(self):
        doc = document()
        bad = run('linux', 'kill_switch', id='linux-ks-2', collected_at='2026-12-14T11:00:00Z')
        bad['evidence'].update(packets_total=5, packets_outside_exit=1)
        doc['runs'].append(bad)
        report = self.evaluate(doc)
        cell = report['platforms']['linux']['kill_switch']
        self.assertEqual((cell['state'], cell['reason'], cell['failed_runs'], cell['eligible_runs']),
                         ('conflicting', 'conflicting_runs', 1, 2))
        self.assertEqual(report['verdict'], 'failure_signal')
        # A newer clean run explicitly replaces the failed one.
        fix = run('linux', 'kill_switch', id='linux-ks-3', collected_at='2026-12-14T12:00:00Z',
                  supersedes=['linux-ks-2', 'linux-kill-switch'])
        doc['runs'].append(fix)
        report = self.evaluate(doc)
        self.assertEqual(report['verdict'], 'baseline_closed')
        self.assertEqual(report['runs']['superseded'], 2)
        # A run cannot replace a newer one or a run of another scenario.
        for target in ('linux-ks-3', 'linux-datagrams', 'unknown-run'):
            broken = deepcopy(doc)
            broken['runs'][-2]['supersedes'] = [target]
            self.assertEqual(self.evaluate(broken)['reason'], 'invalid_supersedes')
        # The same original snapshot submitted for another system is not independent evidence.
        reused = document()
        by = {(r['os'], r['scenario']): r for r in reused['runs']}
        by['windows', 'leak_channels']['evidence'] = leaks('macos')
        copy = routes('linux')
        copy['os'] = 'macos'
        by['macos', 'route_conflicts']['evidence'] = copy
        report = self.evaluate(reused)
        self.assertEqual(self.cell(report, 'windows', 'egress_ip'), ('conflicting', 'reused_evidence'))
        self.assertEqual(self.cell(report, 'macos', 'dns'), ('conflicting', 'reused_evidence'))
        self.assertEqual(self.cell(report, 'linux', 'route_conflicts'), ('conflicting', 'reused_evidence'))
        self.assertEqual(report['verdict'], 'gaps')

    def test_binding_to_revision_core_os_release_phase_and_time(self):
        doc = document()
        doc['runs'][0]['app_revision'] = 'ffffffff'
        doc['runs'][1]['collected_at'] = '2026-10-01T10:00:00Z'
        report = self.evaluate(doc)
        first, second = doc['runs'][0], doc['runs'][1]
        self.assertEqual(self.cell(report, first['os'], 'route_conflicts'), ('gap', 'other_revision'))
        self.assertEqual(self.cell(report, second['os'], 'egress_ip'), ('gap', 'stale'))
        self.assertEqual(self.cell(self.evaluate(doc, max_age_days=120), second['os'], 'egress_ip')[0], 'closed')
        report = self.evaluate(document(), expect_revision='0123456789')
        self.assertEqual((report['expectation'], report['verdict']), ('mismatched', 'gaps'))
        self.assertEqual(self.evaluate(document(), expect_revision=REV, expect_core=CORE)['expectation'], 'matched')
        mixed = document()
        mixed['runs'][-1]['os_release'] = 'build-other'
        report = self.evaluate(mixed)
        self.assertEqual(self.cell(report, 'linux', 'egress_ip'), ('conflicting', 'mixed_os_release'))
        cases = (('phase', 'connected', 'phase_mismatch'), ('collected_at', '2026-12-16T10:00:00Z', 'future_time'),
                 ('collected_at', '2026-12-14 10:00:00', 'invalid_time'), ('os', 'android', 'invalid_os'),
                 ('app_revision', 'main', 'invalid_revision'), ('source', 'passed', 'invalid_source'),
                 ('id', '../x', 'invalid_run_id'), ('status', True, 'invalid_status'))
        for key, value, reason in cases:
            bad = document()
            bad['runs'][0][key] = value
            report = self.evaluate(bad)
            self.assertEqual((report['verdict'], report['reason'], report['run']), ('invalid_input', reason, 0))
        bad = document()
        bad['runs'][0]['evidence']['os'] = 'linux'
        self.assertEqual(self.evaluate(bad)['reason'], 'route_os_mismatch')
        bad = document()
        bad['runs'][3]['id'] = bad['runs'][2]['id']
        self.assertEqual(self.evaluate(bad)['reason'], 'duplicate_run_id')

    def test_strict_envelope_and_bounded_input(self):
        for mutate, reason in ((lambda d: d.update(format='other'), 'invalid_document'),
                               (lambda d: d.update(extra=1), 'invalid_document'),
                               (lambda d: d['subject'].update(core_version='latest'), 'invalid_subject'),
                               (lambda d: d.update(runs=[]), 'invalid_runs'),
                               (lambda d: d['runs'][2]['evidence'].update(packets_outside_exit=True),
                                'invalid_count'),
                               (lambda d: d['runs'][2]['evidence'].update(packets_outside_exit=10_000),
                                'inconsistent_counts'),
                               (lambda d: d['runs'][1]['evidence'].update(version=2), 'invalid_leak_evidence'),
                               (lambda d: d['runs'][0]['evidence'].update(routes={}), 'invalid_route_evidence'),
                               (lambda d: d['runs'][2].pop('evidence'), 'evidence_status_mismatch')):
            doc = document()
            mutate(doc)
            self.assertEqual(self.evaluate(doc)['reason'], reason)
        self.assertEqual(pe.evaluate_json(b'x' * (pe.MAX_BYTES + 1))['reason'], 'invalid_size')
        self.assertEqual(pe.evaluate_json(b'{"a":1,"a":2}')['reason'], 'invalid_json')
        self.assertEqual(pe.evaluate_json(b'[' * 5000 + b']' * 5000)['verdict'], 'invalid_input')
        self.assertEqual(pe.evaluate(document(), max_age_days=0)['reason'], 'invalid_max_age')

    def test_cli_reads_one_local_json_file_without_disclosure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'PRIVATE-evidence.json'
            doc = document()
            path.write_text(json.dumps(doc), encoding='utf-8')

            def cli(*argv):
                out = io.StringIO()
                with redirect_stdout(out):
                    try:
                        code = pe.main(list(argv))
                    except SystemExit as exc:
                        code = exc.code
                text = out.getvalue()
                for marker in (*PRIVATE, tmp):
                    self.assertNotIn(marker, text)
                return code, text

            code, text = cli('--file', str(path), '--json', '--max-age-days', '365')
            report = json.loads(text)
            self.assertEqual((code, report['verdict']), (0, 'baseline_closed'))
            self.assertFalse(report['can_enable_tunnel'])
            code, text = cli('--file', str(path))
            self.assertEqual(code, 0)
            self.assertIn('baseline_closed', text)
            self.assertIn('5/5', text)
            doc['runs'] = doc['runs'][:3]
            path.write_text(json.dumps(doc), encoding='utf-8')
            code, text = cli('--file', str(path), '--max-age-days', '365')
            self.assertEqual(code, 2)
            self.assertIn('kill_switch', text)
            other = Path(tmp) / 'PRIVATE.txt'
            other.write_text('{}', encoding='utf-8')
            for target, reason in ((other, 'unsupported_file'), ('https://example.invalid/e.json', 'unsafe_path'),
                                   ('//server/share/e.json', 'unsafe_path'),
                                   (Path(tmp) / 'absent.json', 'file_missing'), (Path(tmp), 'unsupported_file')):
                code, text = cli('--file', str(target), '--json')
                self.assertEqual((code, json.loads(text)['reason']), (3, reason))
            if hasattr(os, 'symlink'):
                link = Path(tmp) / 'link.json'
                link.symlink_to(path)
                code, text = cli('--file', str(link), '--json')
                self.assertEqual((code, json.loads(text)['reason']), (3, 'not_a_regular_file'))
            big = Path(tmp) / 'big.json'
            big.write_bytes(b' ' * (pe.MAX_BYTES + 1))
            self.assertEqual(json.loads(cli('--file', str(big), '--json')[1])['reason'], 'invalid_size')
            for argv in ([], ['--file', str(path), '--max-age-days', 'x'], ['--file', str(path), '--unknown']):
                code, text = cli(*argv)
                self.assertEqual((code, json.loads(text)['reason']), (3, 'invalid_arguments'))
            code, text = cli('--file', str(path), '--json', '--expect-revision', 'not-hex')
            self.assertEqual((code, json.loads(text)['reason']), (3, 'invalid_expectation'))

    def test_parser_factory_exposes_documented_flags(self):
        parser = pe._parser()
        args = parser.parse_args(['--file', 'e.json', '--json', '--max-age-days', '7',
                                  '--expect-revision', REV, '--expect-core', CORE])
        self.assertEqual((args.file, args.json, args.max_age_days, args.expect_revision, args.expect_core),
                         ('e.json', True, 7, REV, CORE))


if __name__ == '__main__':
    unittest.main()
