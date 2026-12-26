"""Offline checks for the volunteer L2TP profile and the GitHub collector."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.sharing import builtin_profile as profile

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('fresh_builtin', ROOT / 'packaging/fresh_builtin.py')
robot = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = robot
spec.loader.exec_module(robot)
PEERS = [('8.8.8.8', 'US'), ('1.1.1.1', 'AU'), ('9.9.9.9', 'CH')]
DIRECT = '8.8.4.4'
TRACE = b'ip=9.9.9.9\nloc=CH\nwarp=off\n'
REPLY = b'204 0 0.125 0\n200 26 0.35 100\n200 512000 0.9 500000\n' + TRACE


def source(*rows):
    return ('\r\n'.join(['*vpn_servers', robot.HEADER, *rows, '*']) + '\r\n').encode()


def line(ip, code='US', operator='Volunteer', message='', host='public-vpn'):
    return f'{host},{ip},1,2,3,Example,{code},4,5,6,7,2 Weeks,{operator},{message},unused'


class BuiltinProfile(unittest.TestCase):
    def test_multiple_manual_payloads_replace_one_profile(self):
        body = profile.build_profile(PEERS)
        self.assertEqual(profile.validate_profile(body), PEERS)
        doc = plistlib.loads(body)
        self.assertEqual(doc['PayloadType'], 'Configuration')
        payloads = doc['PayloadContent']
        self.assertEqual(len(payloads), len(PEERS))
        for key in ('PayloadIdentifier', 'PayloadUUID'):
            self.assertEqual(len({p[key] for p in [doc, *payloads]}), len(PEERS) + 1)
            self.assertEqual(doc[key], plistlib.loads(profile.build_profile(PEERS[::-1]))[key])
        for item, (ip, code) in zip(payloads, PEERS):
            uuid.UUID(item['PayloadUUID'])
            self.assertEqual(item['PayloadType'], 'com.apple.vpn.managed')
            self.assertEqual(item['VPNType'], 'L2TP')
            self.assertTrue(item['UserDefinedName'].endswith(code))
            self.assertEqual(item['PPP'], dict(CommRemoteAddress=ip, AuthName='vpn', AuthPassword='vpn'))
            self.assertEqual(item['IPSec'], dict(AuthenticationMethod='SharedSecret', SharedSecret=b'vpn'))
            self.assertEqual(item['IPv4'], {'OverridePrimary': 1})
            self.assertIs(type(item['IPv4']['OverridePrimary']), int)
        for tag in (b'OnDemand', b'AlwaysOn', b'PayloadRemovalDisallowed', b'Certificate', b'ProxyServer'):
            self.assertNotIn(tag, body)

    def test_profile_rejects_nonpublic_duplicates_and_out_of_contract_values(self):
        for bad in (None, {}, [], PEERS[:2], PEERS * 4, PEERS + PEERS[:1],
                    *[PEERS + [(ip, 'US')] for ip in ('127.0.0.1', '224.1.1.1', '::1', '0.0.0.0',
                                                      '10.0.0.1', '100.64.0.1', '8.8.4.4\ncmd', 1)],
                    PEERS + [('8.8.4.4', 'U&')], PEERS + [('8.8.4.4', 42)]):
            with self.assertRaises(UnblockError):
                profile.build_profile(bad)

    def test_rejects_unexpected_payloads_and_wrong_apple_types(self):
        body = profile.build_profile(PEERS)
        for bad in (None, b'', b'junk', b'X' * (profile.MAX_BYTES + 1),
                    body.replace(b'<data>', b'<string>').replace(b'</data>', b'</string>'),
                    body.replace(b'<integer>1</integer>', b'<true/>', 1),
                    body.replace(b'com.apple.vpn.managed', b'com.apple.security.root'),
                    body.replace(b'OverridePrimary', b'OnDemandEnabled'),
                    body.replace(b'8.8.8.8', b'1.1.1.1')):
            with self.assertRaises(UnblockError):
                profile.validate_profile(bad)

    @unittest.skipUnless(sys.platform == 'darwin', 'Apple plutil is available on macOS')
    def test_apple_plutil(self):
        subprocess.run(['plutil', '-lint', '-'], input=profile.build_profile(PEERS), check=True, timeout=10)


class BuiltinCollector(unittest.TestCase):
    def test_waits_for_ipsec_policy_before_starting_l2tp(self):
        begin = robot.TUNNEL.index('}', robot.TUNNEL.index('timeout 12 ipsec up gate')) + 1
        setup = robot.TUNNEL[begin:robot.TUNNEL.index('xl2tpd -D')]
        # A local stub changes state on the second status read. No timer or VPN.
        commands = """
sleep() { :; }
ipsec() {
    echo poll >&2
    if [ "$ready" = yes ] && [ -f flag ]; then echo INSTALLED; fi
    : >flag
}
"""
        for ready, code in [('yes', 0), ('no', 15)]:
            with tempfile.TemporaryDirectory() as folder:
                status = subprocess.run(['sh', '-eu'], input=commands + setup, cwd=folder, env=dict(ready=ready),
                                        text=True, capture_output=True, timeout=5)
                self.assertEqual(status.returncode, code)
                self.assertGreaterEqual(status.stderr.count('poll'), 2)
                self.assertLessEqual(status.stderr.count('poll'), 21)

    def test_source_must_be_a_single_successful_bounded_download(self):
        body = source(line('8.8.8.8'))
        for status in (200, 206, 301):
            reply = subprocess.CompletedProcess([], 0, stdout=body + str(status).encode())
            with patch.object(robot.subprocess, 'run', return_value=reply) as get:
                if status == 200:
                    self.assertEqual(robot.fetch(robot.SOURCE, robot.MAX_SOURCE), body)
                else:
                    with self.assertRaises(ValueError):
                        robot.fetch(robot.SOURCE, robot.MAX_SOURCE)
            get.assert_called_once()
            command = get.call_args.args[0]
            self.assertEqual(command[-1], robot.SOURCE)
            self.assertIn('--max-filesize', command)
            self.assertNotIn('--location', command)
            self.assertNotIn('--retry', command)

    def test_fatal_error_stops_submitting_candidates(self):
        addresses = [f'8.8.8.{i}' for i in range(1, 101)]
        called = []

        def broken(ip):
            called.append(ip)
            raise RuntimeError('client broken')

        with self.assertRaises(RuntimeError):
            robot.check_round(addresses, broken)
        self.assertLessEqual(len(called), 4)

    def test_short_speed_sample_uses_bounded_alternate_or_rejects(self):
        # Exercise only the actual sample block with a dummy curl wrapper.
        sample = robot.TUNNEL.split('# Match the seed engine', 1)[1].split('\n', 1)[1].split('cat /tmp/trace')[0]
        stubs = """
get() {
    if [ "$3" = primary ]; then
        echo "$first"
        return "$status"
    fi
    [ "$1 $3 $4 $5" = "512000 backup --range 0-511999" ] || exit 99
    echo "$backup"
}
"""
        good = '206 512000 1.2 400000'
        for first, code, alternate, expected in [
                ('200 150 0.1 1500', 0, good, good),
                ('200 12000 6 2000', 28, good, good),
                ('302 100 0.1 1000', 0, good, good),
                ('200 48000 6 8000', 28, '', '200 48000 6 8000'),
                ('200 40000 1 40000', 0, '', '200 40000 1 40000'),
                ('200 200 1 200', 0, '206 300 1 300', None)]:
            with self.subTest(first=first):
                result = subprocess.run(['sh', '-eu', '-s', '--', 'peer', 'site', 'trace', 'primary', 'backup'],
                                        env=dict(first=first, status=str(code), backup=alternate),
                                        input=stubs + sample, text=True, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 21 if expected is None else 0)
                self.assertEqual(result.stdout.strip(), expected or '')

    def test_trace_alternate_is_for_connectivity_failures_only(self):
        start = robot.TUNNEL.index('get 1024 /tmp/test')
        trace = robot.TUNNEL[start:robot.TUNNEL.index('# Match the seed engine')]
        stubs = """
get() {
    if [ "$3" = site ]; then echo site; return 0; fi
    if [ "$3" = trace ]; then echo primary; return "$failure"; fi
    echo "$3"
}
"""
        for failure, expected, code in [(0, 'primary', 0), (28, 'backup', 0), (7, 'backup', 0),
                                        (60, '', 20), (63, '', 20)]:
            with self.subTest(failure=failure):
                result = subprocess.run(['sh', '-eu', '-s', '--', 'peer', 'site', 'trace', 'speed', 'range', 'backup'],
                                        env=dict(failure=str(failure)), input=stubs + trace,
                                        text=True, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, code)
                self.assertEqual(result.stdout.strip(), ('site\n' + expected).strip())

    def test_restrictions_apply_to_all_listings_for_the_same_address(self):
        public = line('8.8.8.8')
        restricted = line('8.8.8.8', message='Academic use only')
        other = line('1.1.1.1')
        for rows in [(public, restricted), (restricted, public)]:
            self.assertEqual(robot.candidates(source(*rows, other), frozenset()), ['1.1.1.1'])
        with self.assertRaises(ValueError):
            robot.candidates(source(public, '\r' * 2000, other), frozenset())

    def test_strict_feed_real_columns_opt_out_and_fair_order(self):
        excluded = frozenset([hashlib.sha256(b'8.8.4.4/32').hexdigest()])
        data = source(line('127.0.0.1'), line('10.0.0.1'), line('169.254.169.254'), line('224.1.1.1'),
                      line('8.8.4.4'), line('8.8.8.8'), line('8.8.8.8'), line('1.0.0.1', operator='Academic Use Only.'),
                      line('1.0.0.2', message='private use'), line('1.0.0.3', 'ZZ'), line('1.0.0.4', host='x\n'),
                      line('8.8.8.9'), 'bad,row', line('1.1.1.1', 'AU', message='"hello, world"'),
                      line('9.9.9.9', 'CH'))
        self.assertEqual(robot.candidates(data, excluded), ['8.8.8.8', '1.1.1.1', '9.9.9.9', '8.8.8.9'])
        for bad in (None, b'', data[:-3], b'<html>', data.replace(b'#HostName', b'#IP'),
                    b'X' * (robot.MAX_SOURCE + 1), b'\n' * 1025):
            with self.assertRaises(ValueError):
                robot.candidates(bad, excluded)

    def test_rejects_interception_direct_and_unusable_speed(self):
        def read(output):
            return robot.measurement('1.1.1.1', output, DIRECT, frozenset())
        self.assertEqual(read(REPLY), robot.Result('1.1.1.1', 'CH', 125, 4000))
        for old, new in ((b'204', b'302'), (b'204', b'200'), (b'200 26', b'404 26'), (b'0.125', b'nan'),
                         (b'9.9.9.9', DIRECT.encode()), (b'9.9.9.9', b'192.168.10.11'), (b'loc=CH', b'loc=XX'),
                         (b'warp=off', b'warp=on'), (b'warp=off', b''), (b'CH', b'CH\nloc=US'),
                         (b'512000', b'1024'), (b'500000', b'0'), (b'500000', b'inf'), (b'CH', b'X' * 5000)):
            with self.assertRaises(ValueError):
                read(REPLY.replace(old, new))

    def test_two_independent_passes_country_changes_and_first_per_country(self):
        addresses = [f'8.8.8.{i}' for i in range(1, 21)]
        first = {ip: robot.Result(ip, 'AU' if i == 19 else 'US', i + 1, 5000) for i, ip in enumerate(addresses)}
        second = dict(first)
        del second[addresses[0]]
        second[addresses[1]] = robot.Result(addresses[1], 'CH', 2, 5000)
        second[addresses[2]] = robot.Result(addresses[2], 'US', 3, 4000)
        with patch.object(robot, 'check_round', side_effect=[first, second]) as check, patch.object(robot.time, 'sleep') as pause:
            rows = robot.twice(addresses, None)
        self.assertGreaterEqual(pause.call_args.args[0], 60)
        self.assertEqual(check.call_count, 2)
        self.assertEqual(list(check.call_args.args[0]), list(first))
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0], second[addresses[2]])
        self.assertEqual(rows[1].country, 'AU')
        self.assertFalse(set(addresses[:2]).intersection(r.address for r in rows))

    def test_ordinary_entry_point_fetches_list_once_and_preserves_previous_snapshot(self):
        data = source(*(line(*peer) for peer in PEERS))
        with tempfile.TemporaryDirectory() as folder, patch.object(robot.sys, 'platform', 'linux'), \
                patch.dict(robot.os.environ, {'GITHUB_ACTIONS': 'true'}), patch.object(robot.time, 'sleep'), \
                patch.object(robot, 'fetch', side_effect=[data, TRACE, data, TRACE]) as fetch, \
                patch.object(robot, 'probe') as probe:
            args = ['--out-dir', folder]
            probe.side_effect = lambda ip, *_: robot.Result(ip, dict(PEERS)[ip], 100, 1500)
            self.assertEqual(robot.main(args), 0)
            self.assertEqual(probe.call_count, 6)
            self.assertEqual(fetch.call_count, 2)
            doc = Path(folder, 'builtin.json').read_bytes()
            info = json.loads(doc)
            body = Path(folder, robot.PROFILE).read_bytes()
            self.assertEqual(info['sha256'], hashlib.sha256(body).hexdigest())
            self.assertEqual(info['checks'], 2)
            self.assertEqual(info['source'], robot.SOURCE)
            self.assertEqual(profile.validate_profile(body), [(r['address'], r['country']) for r in info['servers']])
            probe.side_effect = lambda ip, *_: 'timeout' if ip == PEERS[0][0] else robot.Result(ip, 'US', 100, 1500)
            self.assertEqual(robot.main(args), 2)
            self.assertEqual(Path(folder, 'builtin.json').read_bytes(), doc)
            self.assertEqual(Path(folder, robot.PROFILE).read_bytes(), body)

    def test_timeout_removes_container_and_never_uses_host_network(self):
        with patch.object(robot.subprocess, 'run', side_effect=[subprocess.TimeoutExpired('docker', 57), None]) as run:
            self.assertEqual(robot.probe('8.8.8.8', DIRECT, frozenset()), 'timeout')
        cmd = run.call_args_list[0].args[0]
        self.assertIn('--device=/dev/ppp', cmd)
        self.assertNotIn('--privileged', cmd)
        self.assertNotIn('--network=host', cmd)
        self.assertEqual(run.call_args.args[0], ['docker', 'rm', '-f', cmd[cmd.index('--name') + 1]])
        self.assertIn("if!ppp0", robot.TUNNEL)
        self.assertIn('--pol none -j DROP', robot.TUNNEL)
        self.assertIn('-o eth0 -j DROP', robot.TUNNEL)
        self.assertIn('https://www.cloudflare.com/cdn-cgi/trace', cmd)
