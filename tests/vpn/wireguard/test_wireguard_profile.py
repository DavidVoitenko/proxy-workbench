"""Synthetic WireGuard client configs audited offline. Keys are generated per run."""
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from proxy_workbench.vpn.wireguard import profile as wg
from tests.support.offline_guard import offline_network


def keypair():
    key = X25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                            serialization.NoEncryption())
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode(), base64.b64encode(pub).decode()


PRIVATE, OWN_PUBLIC = keypair()
_, PEER_PUBLIC = keypair()
PSK = base64.b64encode(os.urandom(32)).decode()
ENDPOINT_HOST = 'vpn-node.example'


def conf(interface=None, peer=None, *, extra_interface='', extra_peer='', tail=''):
    interface = interface if interface is not None else (
        f'PrivateKey = {PRIVATE}\nAddress = 10.66.0.2/32, fd00:66::2/128\nDNS = 10.66.0.1\n')
    peer = peer if peer is not None else (
        f'PublicKey = {PEER_PUBLIC}\nPresharedKey = {PSK}\nEndpoint = {ENDPOINT_HOST}:51820\n'
        'AllowedIPs = 10.66.0.0/24, fd00:66::/64\nPersistentKeepalive = 25\n')
    return f'# synthetic\n[Interface]\n{interface}{extra_interface}\n[Peer]\n{peer}{extra_peer}{tail}'


FULL = conf(peer=f'PublicKey = {PEER_PUBLIC}\nEndpoint = 198.51.100.7:51820\nAllowedIPs = 0.0.0.0/0, ::/0\n')
SENSITIVE = (PRIVATE, OWN_PUBLIC, PEER_PUBLIC, PSK, ENDPOINT_HOST, '10.66.0.2', '10.66.0.1',
             'fd00:66', '198.51.100', '192.0.2', 'synthetic', 'iptables', 'secret-comment')


class Case(unittest.TestCase):
    def run(self, result=None):
        with offline_network() as attempts:
            outcome = super().run(result)
        self.assertEqual(list(attempts), [])
        return outcome

    def assertClean(self, value):
        text = value if isinstance(value, str) else json.dumps(value)
        for needle in SENSITIVE:
            self.assertNotIn(needle, text)

    def codes(self, data):
        report = wg.audit(data)
        self.assertClean(report)
        return [r['code'] for r in report['reasons']]


class ParseTests(Case):
    def test_limited_route_summary(self):
        report = wg.audit(conf())
        self.assertClean(report)
        self.assertTrue(report['importable'])
        self.assertEqual(report['scope'], 'static_file_check')
        self.assertNotIn('secure', json.dumps(report).lower())
        summary = report['summary']
        self.assertEqual(summary['route']['scope'], 'limited')
        self.assertTrue(summary['route']['limited'])
        self.assertTrue(summary['route']['includes_private_ranges'])
        self.assertEqual(summary['interface']['addresses_ipv4'], 1)
        self.assertEqual(summary['interface']['addresses_ipv6'], 1)
        self.assertEqual(summary['dns'], {'configured': True, 'servers_ipv4': 1, 'servers_ipv6': 0,
                                          'search_domains': 0, 'servers_inside_tunnel': True})
        self.assertEqual(summary['ipv6'], {'address': True, 'routed': 'partial'})
        self.assertEqual(summary['peer']['endpoint_kind'], 'hostname')
        self.assertTrue(summary['peer']['preshared_key'])
        self.assertEqual(summary['peer']['persistent_keepalive'], 25)
        self.assertEqual(report['warnings'], [])

    def test_profile_keeps_keys_out_of_repr(self):
        profile = wg.parse(conf())
        self.assertEqual(profile.private_key, PRIVATE)
        self.assertEqual(profile.public_key, PEER_PUBLIC)
        self.assertEqual(profile.endpoint_port, 51820)
        self.assertEqual(profile.allowed_ips, ('10.66.0.0/24', 'fd00:66::/64'))
        for secret in (PRIVATE, PEER_PUBLIC, PSK, ENDPOINT_HOST, '10.66.0.0/24', '10.66.0.2', '10.66.0.1'):
            self.assertNotIn(secret, repr(profile))

    def test_full_tunnel_with_dns(self):
        report = wg.audit(FULL)
        summary = report['summary']
        self.assertTrue(report['importable'])
        self.assertEqual(summary['route']['scope'], 'full')
        self.assertFalse(summary['route']['limited'])
        self.assertEqual(summary['peer']['endpoint_kind'], 'ipv4')
        self.assertTrue(summary['peer']['endpoint_inside_allowed_ips'])
        self.assertEqual(report['warnings'], [])

    def test_full_ipv4_without_dns_or_ipv6_warns(self):
        text = conf(f'PrivateKey = {PRIVATE}\nAddress = 10.66.0.2/32\n',
                    f'PublicKey = {PEER_PUBLIC}\nEndpoint = [2001:db8::7]:51820\nAllowedIPs = 0.0.0.0/0\n')
        report = wg.audit(text)
        self.assertTrue(report['importable'])
        self.assertEqual(report['summary']['route']['scope'], 'full_ipv4_only')
        self.assertEqual(report['summary']['peer']['endpoint_kind'], 'ipv6')
        self.assertEqual(set(report['warnings']), {'dns_not_set', 'ipv6_not_routed'})
        self.assertFalse(report['summary']['dns']['configured'])

    def test_ambiguous_routes_warn(self):
        text = conf(f'PrivateKey = {PRIVATE}\nAddress = 10.66.0.2/32, fd00:66::2/128\nDNS = 192.0.2.53\n',
                    f'PublicKey = {PEER_PUBLIC}\nEndpoint = 198.51.100.7:51820\n'
                    'AllowedIPs = 0.0.0.0/1, 128.0.0.0/1, 10.66.0.9/24, 10.66.0.0/30\n')
        report = wg.audit(text)
        self.assertClean(report)
        self.assertTrue(report['importable'])
        self.assertEqual(report['summary']['route']['ipv4'], 'full')
        self.assertEqual(set(report['warnings']), {
            'allowed_ip_host_bits', 'split_default_route', 'overlapping_allowed_ips',
            'endpoint_inside_allowed_ips', 'ipv6_not_routed', 'ipv6_address_without_route'})

    def test_dns_outside_limited_tunnel_and_search_domain(self):
        text = conf(f'PrivateKey = {PRIVATE}\nAddress = 10.66.0.2/32\nDNS = 192.0.2.53, corp.example\n')
        report = wg.audit(text)
        self.assertClean(report)
        self.assertEqual(report['summary']['dns']['search_domains'], 1)
        self.assertFalse(report['summary']['dns']['servers_inside_tunnel'])
        self.assertIn('dns_outside_tunnel', report['warnings'])
        self.assertIn('ipv6_route_without_address', report['warnings'])

    def test_crlf_bom_inline_comments_and_keepalive_off(self):
        text = conf(extra_peer='').replace('PersistentKeepalive = 25', 'PersistentKeepalive = off')
        text = text.replace('DNS = 10.66.0.1', 'DNS = 10.66.0.1 # secret-comment')
        data = b'\xef\xbb\xbf' + text.replace('\n', '\r\n').encode()
        report = wg.audit(data)
        self.assertClean(report)
        self.assertTrue(report['importable'], report['reasons'])
        self.assertEqual(report['summary']['peer']['persistent_keepalive'], 0)


class RejectTests(Case):
    def assertRejected(self, data, code, key=None):
        report = wg.audit(data)
        self.assertClean(report)
        self.assertFalse(report['importable'])
        self.assertIsNone(report['summary'])
        self.assertIn(code, [r['code'] for r in report['reasons']], report['reasons'])
        if key:
            self.assertIn(key, [r['key'] for r in report['reasons'] if r['code'] == code])
        with self.assertRaises(wg.WireGuardProfileError) as caught:
            wg.parse(data)
        self.assertClean(str(caught.exception))
        self.assertClean(repr(caught.exception.reasons))
        return report

    def test_script_hooks(self):
        for hook in ('PreUp', 'PostUp', 'PreDown', 'PostDown', 'postup'):
            with self.subTest(hook=hook):
                self.assertRejected(conf(extra_interface=f'{hook} = iptables -A secret-comment\n'),
                                    'script_hook_forbidden', hook if hook != 'postup' else 'PostUp')

    def test_obfuscation_and_host_extensions(self):
        self.assertRejected(conf(extra_interface='Jc = 4\nH1 = 12345\n'), 'obfuscation_extension_forbidden', 'Jc')
        self.assertRejected(conf(extra_interface='I1 = <b 0xdeadbeef>\n'), 'obfuscation_extension_forbidden', 'I1')
        for key in ('Table = 51820', 'FwMark = 0x1', 'SaveConfig = true'):
            self.assertRejected(conf(extra_interface=key + '\n'), 'unsupported_key', key.split()[0])
        report = self.assertRejected(conf(tail='\n[Socks5]\nBindAddress = 127.0.0.1:1080\n'),
                                     'unsupported_section')
        self.assertEqual([r['code'] for r in report['reasons']], ['unsupported_section'])

    def test_unknown_keys_never_echo_names(self):
        report = self.assertRejected(conf(extra_peer='secret-comment = 1\n'), 'unknown_key')
        self.assertIsNone(report['reasons'][0]['key'])

    def test_repeated_variants(self):
        self.assertRejected(conf(extra_interface='privatekey = ' + PRIVATE + '\n'), 'noncanonical_key', 'PrivateKey')
        self.assertRejected(conf(extra_interface='DNS = 10.66.0.1\n'), 'duplicate_key', 'DNS')
        self.assertRejected(conf(extra_peer='AllowedIPs = 10.0.0.0/8\n'), 'duplicate_key', 'AllowedIPs')
        self.assertRejected(conf(tail='\n[Interface]\nMTU = 1420\n'), 'duplicate_section')
        self.assertRejected(conf(tail=f'\n[Peer]\nPublicKey = {OWN_PUBLIC}\n'), 'multiple_peers')
        self.assertRejected(conf().replace('[Peer]', '[peer]'), 'noncanonical_section')
        self.assertRejected(conf().replace('10.66.0.0/24, fd00:66::/64', '10.66.0.0/24, 10.66.0.7/24'),
                            'duplicate_value', 'AllowedIPs')
        self.assertRejected(conf().replace('10.66.0.2/32, fd00:66::2/128', '10.66.0.2/32, 10.66.0.2/32'),
                            'duplicate_value', 'Address')

    def test_key_forms(self):
        bad = ('x' * 44, PRIVATE[:-1], PRIVATE[:-2] + 'B=', 'A' * 43 + '=', PRIVATE + 'A')
        for value in bad:
            with self.subTest(value=len(value)):
                self.assertRejected(conf().replace(PEER_PUBLIC, value), 'key_malformed', 'PublicKey')
        self.assertRejected(conf().replace(PSK, 'not-a-key'), 'key_malformed', 'PresharedKey')
        self.assertRejected(conf().replace(PEER_PUBLIC, OWN_PUBLIC), 'peer_is_self', 'PublicKey')
        self.assertRejected(conf().replace(PSK, PEER_PUBLIC), 'preshared_key_reused', 'PresharedKey')

    def test_required_and_structure(self):
        self.assertRejected(conf().replace(f'Endpoint = {ENDPOINT_HOST}:51820\n', ''), 'key_required', 'Endpoint')
        self.assertRejected(conf().replace('Address = 10.66.0.2/32, fd00:66::2/128\n', ''), 'key_required', 'Address')
        self.assertRejected(conf().split('[Peer]')[0], 'peer_required')
        self.assertRejected(f'PrivateKey = {PRIVATE}\n' + conf(), 'key_outside_section', 'PrivateKey')
        self.assertRejected(conf(extra_peer='just text secret-comment\n'), 'malformed_line')
        self.assertRejected(conf(extra_interface='MTU =\n'), 'empty_value', 'MTU')
        self.assertRejected(conf(extra_interface='Endpoint = 192.0.2.1:1\n'), 'key_in_wrong_section', 'Endpoint')

    def test_values(self):
        cases = (
            ('Address = 10.66.0.2/32, fd00:66::2/128', 'Address = 127.0.0.1/8', 'address_invalid'),
            ('Address = 10.66.0.2/32, fd00:66::2/128', 'Address = 10.66.0.2/33', 'address_invalid'),
            ('Address = 10.66.0.2/32, fd00:66::2/128', 'Address = 10.66.0.2/32,,', 'empty_list_item'),
            ('DNS = 10.66.0.1', 'DNS = 0.0.0.0', 'dns_invalid'),
            ('DNS = 10.66.0.1', 'DNS = bad_domain!', 'dns_invalid'),
            (f'Endpoint = {ENDPOINT_HOST}:51820', 'Endpoint = 2001:db8::1:51820', 'endpoint_invalid'),
            (f'Endpoint = {ENDPOINT_HOST}:51820', 'Endpoint = [192.0.2.1]:51820', 'endpoint_invalid'),
            (f'Endpoint = {ENDPOINT_HOST}:51820', f'Endpoint = {ENDPOINT_HOST}:0', 'endpoint_invalid'),
            (f'Endpoint = {ENDPOINT_HOST}:51820', 'Endpoint = 192.0.2.300:51820', 'endpoint_invalid'),
            (f'Endpoint = {ENDPOINT_HOST}:51820', 'Endpoint = [fe80::1%eth0]:51820', 'endpoint_invalid'),
            ('AllowedIPs = 10.66.0.0/24, fd00:66::/64', 'AllowedIPs = 10.66.0.0/40', 'allowed_ips_invalid'),
            ('AllowedIPs = 10.66.0.0/24, fd00:66::/64', 'AllowedIPs = 224.0.0.0/4', 'allowed_ips_invalid'),
            ('PersistentKeepalive = 25', 'PersistentKeepalive = -1', 'number_out_of_range'),
            ('PersistentKeepalive = 25', 'PersistentKeepalive = 025', 'number_out_of_range'),
        )
        for old, new, code in cases:
            with self.subTest(new=new):
                self.assertRejected(conf().replace(old, new), code)
        self.assertRejected(conf(extra_interface='MTU = 100\n'), 'number_out_of_range', 'MTU')

    def test_hidden_characters_and_limits(self):
        self.assertRejected(conf().replace('DNS', 'D\u202eNS'), 'control_character')
        self.assertRejected(conf().replace('DNS = ', 'DNS =\x00 '), 'control_character')
        self.assertRejected(conf().encode() + b'\xff', 'conf_not_utf8')
        self.assertRejected(' \n\n', 'conf_empty')
        self.assertRejected(conf() + '#' * wg.MAX_CONF_BYTES, 'conf_too_large')
        self.assertRejected(conf() + '\n' * wg.MAX_LINES, 'conf_too_many_lines')

    def test_all_reasons_are_listed(self):
        text = conf(extra_interface='PostUp = x\nJc = 3\n').replace(PEER_PUBLIC, 'bad')
        codes = self.codes(text)
        self.assertEqual(codes, ['script_hook_forbidden', 'obfuscation_extension_forbidden', 'key_malformed'])


class FileAndCliTests(Case):
    def cli(self, argv, stdin=None):
        out = io.StringIO()
        stream = io.TextIOWrapper(io.BytesIO(stdin or b''), encoding='utf-8')
        with redirect_stdout(out), patch('sys.stdin', stream):
            code = wg.main(argv)
        return code, out.getvalue()

    def test_file_and_stdin(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'secret-comment-wg0.conf'
            path.write_text(conf(), encoding='utf-8')
            os.chmod(path, 0o600)
            code, output = self.cli(['--conf', str(path)])
            self.assertEqual(code, 0)
            self.assertNotIn(folder, output)
            self.assertClean(output)
            self.assertEqual(json.loads(output)['warnings'], [])
            if os.name == 'posix':
                os.chmod(path, 0o644)
                self.assertEqual(json.loads(self.cli(['--conf', str(path)])[1])['warnings'],
                                 ['file_accessible_by_others'])
                link = Path(folder) / 'link.conf'
                link.symlink_to(path)
                code, output = self.cli(['--conf', str(link)])
                self.assertEqual((code, json.loads(output)['reasons'][0]['code']), (1, 'local_conf_required'))
                self.assertNotIn(folder, output)
            code, output = self.cli(['--conf', str(Path(folder) / 'missing.conf')])
            self.assertEqual(json.loads(output)['reasons'][0]['code'], 'conf_not_found')
            self.assertNotIn(folder, output)
            code, output = self.cli(['--conf', folder])
            self.assertEqual((code, json.loads(output)['reasons'][0]['code']), (1, 'local_conf_required'))
            big = Path(folder) / 'big.conf'
            big.write_bytes(b'#' * (wg.MAX_CONF_BYTES + 1))
            self.assertEqual(json.loads(self.cli(['--conf', str(big)])[1])['reasons'][0]['code'], 'conf_too_large')
        code, output = self.cli(['--stdin'], FULL.encode())
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)['summary']['route']['scope'], 'full')
        code, output = self.cli(['--stdin'], conf(extra_interface='PostUp = iptables\n').encode())
        self.assertEqual(code, 1)
        self.assertClean(output)

    def test_argument_errors(self):
        for argv in ([], ['--stdin', '--conf', 'x']):
            with self.subTest(argv=argv), redirect_stdout(io.StringIO()), \
                    patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit) as caught:
                wg.main(argv)
            self.assertEqual(caught.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
