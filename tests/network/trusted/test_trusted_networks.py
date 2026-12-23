"""Acceptance scenarios for trusted networks and sleep, on synthetic snapshots only."""
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.network.trusted import networks as tn
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


# Synthetic identifiers only. Locally administered unicast MACs (x2:...).
HOME_NAME, HOME_AP, HOME_AP2 = 'PRIVATE-HomeNet', '02:00:5e:10:00:01', '02:00:5e:10:00:02'
CAFE_NAME, CAFE_AP = 'PRIVATE-CafeFree', '02:00:5e:20:00:01'
ROGUE_AP = '06:00:5e:66:00:66'
SECRETS = (HOME_NAME, CAFE_NAME, HOME_AP, HOME_AP2, CAFE_AP, ROGUE_AP, 'PRIVATE')
APPROVED = frozenset({'profile-main', 'profile-home'})


class Clock:
    def __init__(self, wall=1_800_000_000.0):
        self.wall, self.mono = wall, 1000.0

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds


def event(seq, at, *, kind='snapshot', medium='wifi', name=HOME_NAME, anchors=(HOME_AP,), captive='no',
          online=True, **extra):
    return dict(type=kind, seq=seq, observed_at=at, medium=medium, name=name, anchors=list(anchors),
                captive=captive, online=online, **extra)


def settled(name=HOME_NAME, anchors=(HOME_AP,), medium='wifi', kind='snapshot'):
    return tn.parse_event(event(0, 0.0, kind=kind, medium=medium, name=name, anchors=anchors))


def home_policy(vpn='optional', profile=None):
    return tn.TrustPolicy.new().with_network(settled(), label='home', vpn=vpn, profile=profile)


class Base(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.clock = Clock()

    def tracker(self, policy=None, mode='operator'):
        return tn.NetworkTracker(policy or home_policy(), mode=mode, wall=lambda: self.clock.wall,
                                 monotonic=lambda: self.clock.mono)

    def assertNoIdentifiers(self, value):
        text = value if isinstance(value, str) else json.dumps(value)
        for secret in SECRETS:
            self.assertNotIn(secret, text)
            self.assertNotIn(secret.lower(), text.lower())


class UntrustedNetworkTests(Base):
    def test_unknown_wifi_requires_vpn_and_allows_approved_profile(self):
        t = self.tracker()
        seen = t.observe(event(1, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP]))
        self.assertEqual((seen.outcome, seen.state, seen.network, seen.vpn, seen.reason),
                         ('accepted', 'protect', 'untrusted', 'required', 'unknown_network'))
        self.assertTrue(t.may_enable('profile-main', approved=APPROVED))
        refused = t.may_disable()
        self.assertFalse(refused)
        self.assertEqual(refused.reason, 'untrusted_network')
        self.assertFalse(refused.public()['applied'])

    def test_cellular_is_never_trusted(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall, medium='cellular', name=None, anchors=()))
        self.assertEqual(t.may_disable().reason, 'untrusted_network')
        self.assertEqual(t.status()['network'], 'cellular')
        with self.assertRaises(VpnError) as caught:
            tn.TrustPolicy.new().with_network(settled(medium='cellular', name=None), label='phone')
        self.assertEqual(caught.exception.code, 'not_trustable_medium')

    def test_unapproved_profile_is_denied_everywhere(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall))
        self.assertEqual(t.may_enable('profile-new', approved=APPROVED).reason, 'profile_not_approved')
        self.assertEqual(t.may_enable('../etc', approved={'../etc'}).reason, 'invalid_profile')
        self.assertEqual(t.may_enable('profile-main', approved='profile-main').reason, 'profile_not_approved')


class TrustedNetworkTests(Base):
    def test_name_and_anchor_match_permits_relaxing(self):
        t = self.tracker()
        seen = t.observe(event(1, self.clock.wall))
        self.assertEqual((seen.state, seen.vpn, seen.label, seen.reason),
                         ('trusted', 'optional', 'home', 'trusted_match'))
        self.assertTrue(t.may_disable())
        self.assertTrue(t.may_enable('profile-main', approved=APPROVED))

    def test_blocked_only_network_keeps_vpn(self):
        t = self.tracker(home_policy(vpn='blocked_only'))
        t.observe(event(1, self.clock.wall))
        self.assertEqual(t.status()['vpn'], 'blocked_only')
        self.assertEqual(t.may_disable().reason, 'blocked_only_network')

    def test_profile_pinned_to_network(self):
        t = self.tracker(home_policy(profile='profile-home'))
        t.observe(event(1, self.clock.wall))
        self.assertEqual(t.may_enable('profile-main', approved=APPROVED).reason, 'profile_not_for_network')
        self.assertTrue(t.may_enable('profile-home', approved=APPROVED))
        self.assertEqual(t.may_enable('profile-home', approved={'profile-main'}).reason, 'profile_not_approved')

    def test_name_only_match_is_untrusted_and_cannot_extend_trust(self):
        policy = home_policy()
        t = self.tracker(policy)
        seen = t.observe(event(1, self.clock.wall, anchors=[ROGUE_AP]))
        self.assertEqual((seen.state, seen.reason), ('protect', 'name_only_match'))
        self.assertEqual(t.may_disable().reason, 'untrusted_network')
        # No anchors at all is also not a match by name.
        t.observe(event(2, self.clock.wall, anchors=()))
        self.assertEqual(t.status()['reason'], 'name_only_match')
        # The policy did not learn the new access point.
        self.assertEqual(policy.summary()[0]['anchors'], 1)
        for anchors in ([ROGUE_AP], [HOME_AP, HOME_AP2]):
            with self.assertRaises(VpnError) as caught:
                policy.with_network(settled(anchors=anchors), label='home2')
            self.assertEqual(caught.exception.code, 'name_already_trusted')
        # An anchor alone under another name does not match either.
        t.observe(event(3, self.clock.wall, name=CAFE_NAME, anchors=[HOME_AP]))
        self.assertEqual(t.status()['reason'], 'unknown_network')
        with self.assertRaises(VpnError) as caught:
            policy.with_network(settled(name=CAFE_NAME, anchors=[HOME_AP]), label='cafe')
        self.assertEqual(caught.exception.code, 'anchor_already_trusted')

    def test_trusting_requires_a_settled_operator_snapshot(self):
        policy = tn.TrustPolicy.new()
        cases = {
            'sample_cannot_change_policy': settled(kind='sample'),
            'anchor_required': settled(anchors=()),
            'name_required': settled(name=None),
            'network_not_settled': tn.parse_event(event(0, 0.0, captive='yes')),
            'label_reveals_network': settled(),
        }
        for code, snapshot in cases.items():
            with self.subTest(code=code), self.assertRaises(VpnError) as caught:
                label = 'my private-homenet' if code == 'label_reveals_network' else 'home'
                policy.with_network(snapshot, label=label)
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(tn.TrustPolicy.new().with_network(settled(medium='ethernet', name=None),
                                                           label='desk').summary()[0]['medium'], 'ethernet')


class CaptivePortalTests(Base):
    def test_captive_portal_pauses_without_extension_then_holds(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP], captive='yes'))
        status = t.status()
        self.assertEqual((status['state'], status['vpn'], status['pause_left_s']), ('paused', 'unchanged', 300.0))
        self.assertEqual(t.may_enable('profile-main', approved=APPROVED).reason, 'captive_portal')
        self.assertEqual(t.may_disable().reason, 'captive_portal')
        self.clock.advance(20)
        t.observe(event(2, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP], captive='yes'))
        self.assertEqual(t.status()['pause_left_s'], 280.0)
        self.clock.advance(281)
        self.assertEqual(t.may_enable('profile-main', approved=APPROVED).reason, 'pause_expired')
        self.assertEqual(t.status()['state'], 'hold')
        t.observe(event(3, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP]))
        self.assertTrue(t.may_enable('profile-main', approved=APPROVED))

    def test_trusted_network_behind_a_login_page_is_not_trusted(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall, captive='yes'))
        self.assertEqual(t.may_disable().reason, 'captive_portal')
        self.assertIsNone(t.status()['label'])

    def test_uncertain_states_hold(self):
        t = self.tracker()
        cases = [(dict(captive='unknown'), 'captive_unknown'), (dict(online=None), 'connectivity_unknown'),
                 (dict(online=False), 'offline'), (dict(medium='unknown'), 'network_unknown'),
                 (dict(medium='none', name=None, anchors=()), 'network_unknown')]
        for seq, (fields, reason) in enumerate(cases, 1):
            with self.subTest(reason=reason):
                seen = t.observe(event(seq, self.clock.wall, **fields))
                self.assertEqual((seen.outcome, seen.state, seen.reason), ('accepted', 'hold', reason))
                self.assertEqual(t.may_enable('profile-main', approved=APPROVED).reason, reason)
                self.assertEqual(t.may_disable().reason, reason)


class ClockAndSleepTests(Base):
    def test_new_tracker_holds_until_a_snapshot(self):
        t = self.tracker()
        self.assertEqual(t.may_enable('profile-main', approved=APPROVED).reason, 'no_snapshot')
        self.assertEqual(t.may_disable().reason, 'no_snapshot')

    def test_clock_rollback_invalidates_trust(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall))
        old = self.clock.wall
        self.clock.wall -= 3600
        refused = t.may_disable()
        self.assertEqual((refused.reason, refused.state), ('clock_rollback', 'hold'))
        # A delivery from the old timeline now looks future-dated.
        self.assertEqual(t.observe(event(2, old)).reason, 'clock_skew')
        self.assertEqual(t.may_disable().reason, 'clock_skew')
        self.assertTrue(t.observe(event(3, self.clock.wall)).outcome == 'accepted')
        self.assertTrue(t.may_disable())

    def test_small_rollback_within_tolerance_is_ignored(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall))
        self.clock.wall -= 1.0
        self.assertTrue(t.may_disable())

    def test_detected_sleep_requires_a_fresh_snapshot(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall))
        before = self.clock.wall
        self.clock.wall += 3 * 3600          # wall moves, monotonic does not: a sleep
        self.assertEqual(t.may_disable().reason, 'woke_from_sleep')
        late = t.observe(event(2, before + 1))
        self.assertEqual((late.outcome, late.reason), ('ignored', 'stale_event'))
        self.assertEqual(t.status()['state'], 'hold')
        t.observe(event(3, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP]))
        self.assertEqual(t.may_disable().reason, 'untrusted_network')

    def test_native_sleep_and_wake(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall))
        self.assertEqual(t.note_sleep().reason, 'asleep')
        self.assertEqual(t.may_disable().reason, 'asleep')
        self.clock.advance(5)
        queued = self.clock.wall
        self.clock.advance(1)
        self.assertEqual(t.note_wake().reason, 'woke_from_sleep')
        self.assertEqual(t.observe(event(2, queued)).reason, 'stale_event')
        self.assertEqual(t.may_disable().reason, 'woke_from_sleep')
        self.clock.advance(1)
        t.observe(event(3, self.clock.wall))
        self.assertTrue(t.may_disable())

    def test_state_expires(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall))
        self.clock.advance(tn.STATE_TTL + 1)
        self.assertEqual(t.may_enable('profile-main', approved=APPROVED).reason, 'state_expired')

    def test_wake_gap_matches_desktop_observer(self):
        from proxy_workbench.desktop import host as desktop
        self.assertEqual(tn.WAKE_GAP, desktop.WAKE_GAP_S)


class StaleEventTests(Base):
    def test_delayed_home_event_after_moving_to_cafe_is_ignored(self):
        t = self.tracker()
        home_at = self.clock.wall
        self.clock.advance(2)
        t.observe(event(2, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP]))
        late = t.observe(event(1, home_at))
        self.assertEqual((late.outcome, late.reason, late.state), ('ignored', 'stale_event', 'protect'))
        # A higher sequence with an older timestamp is just as stale.
        self.assertEqual(t.observe(event(3, home_at)).reason, 'stale_event')
        self.assertEqual(t.may_disable().reason, 'untrusted_network')

    def test_old_and_duplicate_events_are_ignored(self):
        t = self.tracker()
        self.assertEqual(t.observe(event(1, self.clock.wall - tn.MAX_EVENT_AGE - 1)).reason, 'stale_event')
        t.observe(event(5, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP]))
        self.assertEqual(t.observe(event(5, self.clock.wall)).reason, 'stale_event')
        self.assertEqual(t.status()['network'], 'untrusted')


class DataAndModeTests(Base):
    def test_sample_data_never_reaches_operator_tracker(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP]))
        sample = t.observe(event(2, self.clock.wall, kind='sample'))
        self.assertEqual((sample.outcome, sample.reason, sample.state), ('rejected', 'mode_mismatch', 'protect'))
        self.assertEqual(t.may_disable().reason, 'untrusted_network')

    def test_sample_mode_teaches_without_permitting(self):
        t = self.tracker(mode='sample')
        self.assertEqual(t.observe(event(1, self.clock.wall)).reason, 'mode_mismatch')
        t.observe(event(2, self.clock.wall, kind='sample'))
        decision = t.may_disable()
        self.assertFalse(decision)
        self.assertEqual((decision.reason, decision.would, decision.mode), ('sample_mode', 'allowed', 'sample'))
        enable = t.may_enable('profile-other', approved=APPROVED)
        self.assertEqual((enable.reason, enable.would), ('sample_mode', 'denied'))

    def test_data_cannot_carry_commands(self):
        t = self.tracker()
        t.observe(event(1, self.clock.wall))
        for extra in ({'command': 'disable'}, {'trust': True}, {'approved': ['profile-x']}, {'apply': 1}):
            with self.subTest(extra=extra):
                seen = t.observe(event(2, self.clock.wall, **extra))
                self.assertEqual((seen.outcome, seen.reason, seen.state), ('rejected', 'data_cannot_command', 'hold'))
                self.assertEqual(t.may_disable().reason, 'data_cannot_command')

    def test_invalid_events_hold(self):
        t = self.tracker()
        bad = [b'{"type":"snapshot","type":"snapshot"}', b'[1]', b'\xff', b'{"x":NaN}',
               json.dumps(event(1, float('inf'))).encode(), event(1, 1, anchors=['01:00:5e:00:00:01']),
               event(1, 1, anchors=['00:00:00:00:00:00']), event(1, 1, name='x' * 33), event(True, 1),
               event(1, 1, medium='satellite'), event(1, 1, extra_field=1), b'x' * (tn.MAX_BYTES + 1)]
        for item in bad:
            with self.subTest(item=str(item)[:40]):
                seen = t.observe(item)
                self.assertEqual((seen.outcome, seen.state), ('rejected', 'hold'))

    def test_anchor_formats_are_normalized(self):
        t = self.tracker()
        seen = t.observe(event(1, self.clock.wall, anchors=[HOME_AP.upper().replace(':', '-')]))
        self.assertEqual(seen.state, 'trusted')


class PrivacyTests(Base):
    def test_identifiers_never_leave_the_tracker(self):
        policy = home_policy()
        self.assertNoIdentifiers(policy.dumps().decode())
        self.assertNoIdentifiers(repr(policy))
        t = self.tracker(policy)
        decisions = [t.observe(event(1, self.clock.wall)), t.observe(event(2, self.clock.wall, anchors=[ROGUE_AP])),
                     t.observe(event(3, self.clock.wall, name=CAFE_NAME, anchors=[CAFE_AP], captive='yes')),
                     t.observe(event(4, self.clock.wall, command='x'))]
        snapshot = tn.parse_event(event(1, 1.0))
        self.assertNoIdentifiers(repr(snapshot))
        self.assertNoIdentifiers([d.public() for d in decisions] + [repr(d) for d in decisions])
        self.assertNoIdentifiers(t.journal())
        self.assertNoIdentifiers(t.status())
        self.assertEqual(len(t.journal()), 4)
        self.assertNotEqual(decisions[0].ref, decisions[1].ref)

    def test_refs_are_not_stable_across_trackers(self):
        a = self.tracker().observe(event(1, self.clock.wall)).ref
        b = self.tracker().observe(event(1, self.clock.wall)).ref
        self.assertNotEqual(a, b)

    def test_policy_rejects_tampering(self):
        document = json.loads(home_policy().dumps())
        cases = []
        for mutate in (lambda d: d.update(version=2), lambda d: d['networks'][0].update(name='ssid'),
                       lambda d: d['networks'][0].update(anchors=[]), lambda d: d['networks'][0].update(medium='cellular'),
                       lambda d: d['networks'].append(dict(d['networks'][0])), lambda d: d.update(extra=1),
                       lambda d: d['networks'][0].update(vpn='off')):
            copy = json.loads(json.dumps(document))
            mutate(copy)
            cases.append(copy)
        for case in cases:
            with self.subTest(case=case), self.assertRaises(VpnError) as caught:
                tn.TrustPolicy(case)
            self.assertEqual(caught.exception.code, 'invalid_policy')
        self.assertEqual(tn.TrustPolicy.loads(home_policy().dumps()).summary()[0]['label'], 'home')

    def test_module_has_no_system_access(self):
        source = Path(tn.__file__).read_text(encoding='utf-8')
        for forbidden in ('import socket', 'subprocess', 'urllib', 'httpx', 'route_addresses',
                          'network_fingerprint', 'os.system', 'ctypes'):
            self.assertNotIn(forbidden, source)


class CliTests(Base):
    def setUp(self):
        super().setUp()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.policy = self.home / 'trusted.json'

    def run_cli(self, *argv, stdin=''):
        out = io.StringIO()
        code = tn.main([str(item) for item in argv], stdin=io.StringIO(stdin), stdout=out)
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertNoIdentifiers(out.getvalue())
        return code, rows

    def write(self, name, document):
        path = self.home / name
        path.write_text(json.dumps(document), encoding='utf-8')
        return path

    def test_operator_workflow(self):
        self.assertEqual(self.run_cli('init', '--policy', self.policy)[0], 0)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.policy.stat().st_mode), 0o600)
        self.assertEqual(self.run_cli('init', '--policy', self.policy)[1][0]['reason'], 'policy_exists')
        home = self.write('home.json', dict(type='snapshot', medium='wifi', name=HOME_NAME, anchors=[HOME_AP],
                                            captive='no', online=True))
        code, rows = self.run_cli('trust', '--policy', self.policy, '--snapshot', home, '--label', 'home')
        self.assertEqual((code, rows[0]['reason']), (3, 'confirmation_required'))
        code, rows = self.run_cli('trust', '--policy', self.policy, '--snapshot', home, '--label', 'home', '--confirm-change')
        self.assertEqual((code, rows[0]['networks'][0]['label']), (0, 'home'))
        self.assertNoIdentifiers(self.policy.read_text(encoding='utf-8'))
        rogue = self.write('rogue.json', dict(type='snapshot', medium='wifi', name=HOME_NAME, anchors=[ROGUE_AP],
                                              captive='no', online=True))
        code, rows = self.run_cli('trust', '--policy', self.policy, '--snapshot', rogue, '--label', 'x', '--confirm-change')
        self.assertEqual((code, rows[0]['reason']), (3, 'name_already_trusted'))
        code, rows = self.run_cli('check', '--policy', self.policy, '--snapshot', home, '--profile', 'profile-main',
                                  '--approved', 'profile-main')
        report = rows[0]
        self.assertEqual((code, report['mode'], report['observe']['state']), (0, 'operator', 'trusted'))
        self.assertEqual((report['disable']['outcome'], report['enable']['outcome']), ('allowed', 'allowed'))
        code, rows = self.run_cli('check', '--policy', self.policy, '--snapshot', rogue)
        self.assertEqual((rows[0]['observe']['reason'], rows[0]['disable']['reason']),
                         ('name_only_match', 'untrusted_network'))
        self.assertEqual(self.run_cli('show', '--policy', self.policy)[1][0]['networks'][0]['anchors'], 1)
        code, rows = self.run_cli('forget', '--policy', self.policy, '--label', 'home', '--confirm-change')
        self.assertEqual((code, rows[0]['networks']), (0, []))
        code, rows = self.run_cli('check', '--policy', self.policy, '--snapshot', home)
        self.assertEqual(rows[0]['disable']['reason'], 'untrusted_network')

    def test_invalid_files_and_arguments(self):
        self.assertEqual(self.run_cli('show', '--policy', self.home / 'missing.json')[1][0]['reason'], 'unreadable_file')
        self.write('broken.json', {'version': 1})
        self.assertEqual(self.run_cli('show', '--policy', self.home / 'broken.json')[1][0]['reason'], 'invalid_policy')
        with self.assertRaises(SystemExit) as caught, redirect_stderr(io.StringIO()) as err:
            tn.main(['check'], stdout=io.StringIO())
        self.assertIn('invalid_arguments', err.getvalue())
        self.assertEqual(caught.exception.code, 2)

    def test_interactive_sample_session(self):
        self.policy.write_bytes(home_policy().dumps())
        home = json.dumps(event(1, 0.0, kind='sample'))
        cafe = json.dumps(event(2, 5.0, kind='sample', name=CAFE_NAME, anchors=[CAFE_AP]))
        script = '\n'.join([
            '# comment', f'event {home}', 'disable', 'advance 5', f'event {cafe}', 'enable profile-main',
            'jump 120', 'disable', 'jump -500', 'status', home, 'trust home', 'approve profile-x',
            'event {"type":"sample","command":"disable"}', 'bogus', 'journal', 'quit', 'disable'])
        code, rows = self.run_cli('interactive', '--policy', self.policy, '--approved', 'profile-main', stdin=script)
        self.assertEqual(code, 0)
        self.assertEqual(rows[0]['mode'], 'sample')
        body = {row['line']: row for row in rows[1:]}
        self.assertEqual((body[2]['input'], body[2]['state']), ('data', 'trusted'))
        self.assertEqual((body[3]['reason'], body[3]['would']), ('sample_mode', 'allowed'))
        self.assertEqual(body[5]['network'], 'untrusted')
        self.assertEqual((body[6]['reason'], body[6]['would']), ('sample_mode', 'allowed'))
        self.assertEqual(body[8]['state'], 'hold')       # 120 s wall jump = sleep
        self.assertEqual(body[10]['reason'], 'clock_rollback')
        self.assertEqual(body[11]['reason'], 'data_requires_event')
        self.assertEqual(body[12]['reason'], 'not_available_here')
        self.assertEqual(body[13]['reason'], 'not_available_here')
        self.assertEqual(body[14]['reason'], 'data_cannot_command')
        self.assertEqual(body[15]['reason'], 'unknown_command')
        self.assertTrue(body[16]['journal'])
        self.assertNotIn(18, body)
        self.assertTrue(all(row['applied'] is False for row in rows if 'applied' in row))

    def test_operator_interactive_has_no_virtual_clock(self):
        self.policy.write_bytes(home_policy().dumps())
        code, rows = self.run_cli('interactive', '--policy', self.policy, '--mode', 'operator',
                                  stdin='advance 10\nenable profile-main\n')
        self.assertEqual(rows[1]['reason'], 'sample_only')
        self.assertEqual((rows[2]['outcome'], rows[2]['reason']), ('denied', 'profile_not_approved'))

    def test_module_entry_point(self):
        self.policy.write_bytes(home_policy().dumps())
        root = Path(__file__).resolve().parents[3]
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.trusted_networks', 'interactive',
                                 '--policy', str(self.policy)], input='status\n', capture_output=True,
                                text=True, cwd=root, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout.splitlines()[1])['state'], 'hold')


if __name__ == '__main__':
    unittest.main()
