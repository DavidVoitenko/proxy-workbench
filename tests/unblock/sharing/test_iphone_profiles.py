# SPDX-License-Identifier: GPL-3.0-only
"""Tests for auto-switching iPhone profiles (sing-box 1.14 and Clash/Mihomo)."""
from __future__ import annotations

import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.sharing import iphone_profiles, share


ROOT = Path(__file__).resolve().parents[3]
UUID = '11111111-1111-4111-8111-111111111111'
REALITY_KEY = 'UuMBgl7MXTPx9inmQp2UC7Jcnwc6XYbwDNebonM-FCc'
WG_KEY = 'yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIgJBgB3fBmk='

_DEFAULT_SING_BOX = '/private/tmp/claude-503/s/237261393012/scratchpad/tools/sing-box/sing-box-1.14.10-darwin-arm64/sing-box'
_DEFAULT_MIHOMO = '/private/tmp/claude-503/s/237261393012/scratchpad/coretest/vpn-core/mihomo-darwin-arm64-v1.19.35'


def _find_binary(env_name: str, fallback: str) -> str | None:
    chosen = os.environ.get(env_name)
    if chosen and Path(chosen).is_file():
        return chosen
    if Path(fallback).is_file():
        return fallback
    return None


SING_BOX = _find_binary('PROXY_WORKBENCH_TEST_SING_BOX', _DEFAULT_SING_BOX)
MIHOMO = _find_binary('PROXY_WORKBENCH_TEST_MIHOMO', _DEFAULT_MIHOMO)


def _load(name: str, rel_path: str):
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_iphone = _load('fresh_iphone', 'packaging/fresh_iphone.py')
fresh_quality = _load('fresh_quality', 'packaging/fresh_quality.py')
fresh_readme = _load('fresh_readme', 'packaging/fresh_readme.py')
fresh_sign = _load('fresh_sign', 'packaging/fresh_sign.py')
left_out = _load('left_out', 'packaging/left_out.py')


def _ip(index: int) -> str:
    return f'{45 + (index // 65025) % 40}.{(index // 255) % 200}.{index % 200}.{1 + (index % 250)}'


def _wg_key(index: int) -> str:
    raw = bytearray(base64.b64decode(WG_KEY))
    raw[0] = (raw[0] + index) % 256
    return base64.b64encode(bytes(raw)).decode('ascii')


def _node(kind: str, index: int, *, name: str | None = None, server: str | None = None, port: int = 443, **extra) -> Node:
    host = server or _ip(index)
    label = name if name is not None else f'Node {index}'
    if kind == 'vless':
        opts = {
            'type': 'vless', 'server': host, 'port': port, 'uuid': UUID,
            'tls': True, 'servername': 'sni.example',
            'flow': 'xtls-rprx-vision', 'client-fingerprint': 'chrome',
            'reality-opts': {'public-key': REALITY_KEY, 'short-id': 'ab'},
        }
    elif kind == 'vmess':
        opts = {'type': 'vmess', 'server': host, 'port': port, 'uuid': UUID, 'cipher': 'auto', 'tls': True}
    elif kind == 'trojan':
        opts = {'type': 'trojan', 'server': host, 'port': port, 'password': 'pw', 'sni': 'tr.example'}
    elif kind == 'ss':
        opts = {'type': 'ss', 'server': host, 'port': port, 'cipher': 'aes-128-gcm', 'password': 'pw'}
    elif kind == 'hysteria2':
        opts = {'type': 'hysteria2', 'server': host, 'port': port, 'password': 'pw', 'sni': 'hy.example'}
    elif kind == 'tuic':
        opts = {'type': 'tuic', 'server': host, 'port': port, 'uuid': UUID, 'password': 'pw', 'sni': 'tuic.example'}
    elif kind == 'anytls':
        opts = {'type': 'anytls', 'server': host, 'port': port, 'password': 'pw', 'sni': 'any.example'}
    elif kind == 'wireguard':
        key = _wg_key(index)
        opts = {'type': 'wireguard', 'server': host, 'port': 51820, 'ip': '10.0.0.2', 'private-key': key, 'public-key': key}
    elif kind == 'ssr':
        opts = {'type': 'ssr', 'server': host, 'port': port, 'cipher': 'aes-256-cfb', 'password': 'pw', 'obfs': 'plain', 'protocol': 'origin'}
    elif kind == 'snell':
        opts = {'type': 'snell', 'server': host, 'port': port, 'psk': 'secretpsk', 'version': 4}
    else:
        opts = {'type': kind, 'server': host, 'port': port}
    opts.update(extra)
    return Node.build(opts, label, 'public')


def _multi_protocol_pool(count: int) -> list[Node]:
    kinds = ('vless', 'vmess', 'trojan', 'ss', 'hysteria2', 'tuic', 'wireguard', 'anytls')
    return [_node(kinds[i % len(kinds)], i + 1, name=f'🇩🇪 Germany {40 + i} ms') for i in range(count)]


class ParsingAndSelectionTests(unittest.TestCase):
    def test_parse_public_links_rejects_hostile_private_and_plain_inputs(self):
        lines = [
            '# signed 1 fresh.txt 2026-12-26T10:00:00Z abc',
            '#profile-update-interval: 6',
            '',
            'trojan://pw@45.50.100.10:443?sni=ok.example#DE%20Good',
            'trojan://pw@127.0.0.1:443?sni=bad.example#Loopback',
            'trojan://pw@192.168.1.5:443?sni=bad.example#Private',
            'vless://11111111-1111-4111-8111-111111111111@45.50.100.11:80#PlainNoTLS',
            'trojan://pw@45.50.100.12:443#Evil\x07Control',
            'trojan://' + ('a' * (iphone_profiles.MAX_INPUT_LINE_BYTES + 10)) + '@45.50.100.13:443#Huge',
            'not-a-link',
        ]
        parsed = iphone_profiles.parse_public_links('\n'.join(lines))
        self.assertEqual([n.server for n in parsed], ['45.50.100.10'])

    def test_select_profile_nodes_prioritizes_reliable_dedupes_and_caps(self):
        reliable = [_node('trojan', i, name=f'Rel {i}') for i in range(1, 21)]
        dup = _node('trojan', 1, name='Dup 1')
        fresh = [dup, *(_node('trojan', i, name=f'Fresh {i}') for i in range(21, 90))]
        chosen = iphone_profiles.select_profile_nodes(reliable, fresh, limit=48)
        self.assertEqual(len(chosen), 48)
        self.assertEqual([n.name for n in chosen[:20]], [f'Rel {i}' for i in range(1, 21)])
        self.assertEqual(len({n.server for n in chosen}), 48)

        # Duplicate WireGuard private keys are collapsed so Auto/url-test stays active.
        wg1 = _node('wireguard', 1, name='WG 1', server='45.80.1.1', **{'private-key': WG_KEY, 'public-key': WG_KEY})
        wg2 = _node('wireguard', 2, name='WG 2', server='45.80.1.2', **{'private-key': WG_KEY, 'public-key': WG_KEY})
        self.assertEqual(len(iphone_profiles.select_profile_nodes([wg1, wg2], limit=10)), 1)

    def test_import_urls_match_share_schemes(self):
        url = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json'
        self.assertEqual(iphone_profiles.singbox_import_url(url), share.deeplink('sing-box', url, share.TITLE))
        self.assertTrue(iphone_profiles.singbox_import_url(url).startswith('sing-box://import-remote-profile?url='))
        yaml_url = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml'
        self.assertEqual(iphone_profiles.clash_import_url(yaml_url), share.deeplink('clash-mi', yaml_url, share.TITLE))


class BuilderInvariantTests(unittest.TestCase):
    def test_singbox_profile_invariants_skipping_and_size_limit(self):
        pool = [
            _node('ssr', 900, name='Skip SSR'),
            _node('snell', 901, name='Skip Snell'),
            _node('vless', 902, name='Skip XHTTP', network='xhttp'),
            *_multi_protocol_pool(70),
        ]
        built = iphone_profiles.build_singbox_profile(pool, limit=48)
        self.assertEqual(built.count, 48)
        self.assertGreaterEqual(built.skipped, 3)

        cfg = built.config
        self.assertEqual(cfg['route']['final'], profile.OPEN)
        self.assertNotEqual(cfg['route']['final'], 'DIRECT')
        rules = cfg['route']['rules']
        self.assertIn({'port': 53, 'action': 'hijack-dns'}, rules)
        self.assertIn({'ip_version': 6, 'action': 'reject'}, rules)

        tun = cfg['inbounds'][0]
        self.assertEqual(tun['type'], 'tun')
        self.assertTrue(tun['auto_route'])
        self.assertTrue(tun['strict_route'])
        self.assertTrue(any(':' in addr for addr in tun['address']))

        dns = cfg['dns']
        self.assertEqual(dns['strategy'], 'ipv4_only')
        dns_servers = {s['tag']: s for s in dns['servers']}
        self.assertEqual(dns_servers['dns-open']['detour'], profile.OPEN)
        self.assertNotIn('inet6_range', dns_servers['dns-fake'])

        outbounds = {o['tag']: o for o in cfg['outbounds']}
        self.assertNotIn('DIRECT', outbounds[profile.OPEN]['outbounds'])
        auto = outbounds[profile.AUTO]
        self.assertEqual(auto['type'], 'urltest')
        self.assertEqual(len(auto['outbounds']), 48)
        self.assertNotIn('DIRECT', auto['outbounds'])
        self.assertTrue(auto['interrupt_exist_connections'])
        self.assertIn(auto['interval'], ('144s', '180s'))

        # Tight byte cap trims tail nodes rather than failing immediately.
        trimmed = iphone_profiles.build_singbox_profile(pool, limit=48, max_bytes=4500)
        self.assertLessEqual(len(trimmed.body), 4500)
        self.assertLess(trimmed.count, 48)
        self.assertGreaterEqual(trimmed.count, 1)

        with self.assertRaises(UnblockError) as ctx:
            iphone_profiles.build_singbox_profile(pool[:5], limit=5, max_bytes=200)
        self.assertEqual(ctx.exception.code, 'profile_too_large')

    def test_clash_profile_invariants_vmess_alterid_and_size_limit(self):
        # VMess without alterId must be normalized to alterId=0.
        vmess = _node('vmess', 1, name='VMess No Aid')
        self.assertNotIn('alterId', vmess.options)
        pool = [vmess, *_multi_protocol_pool(55)]
        built = iphone_profiles.build_clash_profile(pool, limit=48)
        self.assertEqual(built.count, 48)
        self.assertTrue(built.body.startswith(b'#profile-update-interval: 6\n'))

        doc = json.loads(built.body.split(b'\n', 1)[1].decode('utf-8'))
        self.assertNotIn('tun', doc)
        vmess_proxy = next(p for p in doc['proxies'] if p['type'] == 'vmess')
        self.assertEqual(vmess_proxy['alterId'], 0)

        groups = {g['name']: g for g in doc['proxy-groups']}
        self.assertEqual(groups[profile.OPEN]['type'], 'select')
        self.assertEqual(groups[profile.AUTO]['type'], 'url-test')
        self.assertEqual(groups['Fallback']['type'], 'fallback')
        self.assertEqual(groups[profile.OPEN]['proxies'][:2], [profile.AUTO, 'Fallback'])
        for gname in (profile.OPEN, profile.AUTO, 'Fallback'):
            self.assertNotIn('DIRECT', groups[gname]['proxies'])
            self.assertEqual(groups[gname]['empty-fallback'], 'REJECT')

        self.assertIn('IP-CIDR6,::/0,REJECT,no-resolve', doc['rules'])
        self.assertIn('MATCH,Open', doc['rules'])
        self.assertIn('MATCH,REJECT', doc['rules'])
        self.assertTrue(all(ns.endswith('#Open') for ns in doc['dns']['nameserver']))

        trimmed = iphone_profiles.build_clash_profile(pool, limit=48, max_bytes=4500)
        self.assertLessEqual(len(trimmed.body), 4500)
        self.assertLess(trimmed.count, 48)

        with self.assertRaises(UnblockError) as ctx:
            iphone_profiles.build_clash_profile([vmess], limit=1, max_bytes=200)
        self.assertEqual(ctx.exception.code, 'profile_too_large')


class BranchIntegrationTests(unittest.TestCase):
    def test_branch_build_sign_verify_budget_and_left_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, out_dir = root / 'new', root / 'out'
            new_dir.mkdir()
            fresh_lines = [
                f'trojan://pw@45.50.{i // 200}.{1 + i % 200}:443?sni=s{i}.example'
                f'#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20{50 + i}%20ms'
                for i in range(40)
            ] + [
                f'trojan://pw@46.60.1.{1 + i}:443?sni=n{i}.example'
                f'#%F0%9F%87%B3%F0%9F%87%B1%20Netherlands%20{70 + i}%20ms'
                for i in range(10)
            ]
            reliable_lines = fresh_lines[:6]
            (new_dir / 'fresh.txt').write_text('\n'.join(fresh_lines) + '\n', encoding='utf-8')
            (new_dir / 'reliable.txt').write_text('\n'.join(reliable_lines) + '\n', encoding='utf-8')
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1,
                'checked_at': '2026-12-26T10:00:00Z',
                'asked': 100, 'opened': 60, 'answered': 50, 'published': 50,
                'countries': {'DE': 40, 'NL': 10},
            }), encoding='utf-8')

            info = fresh_readme.build_branch_files(new_dir, None, out_dir)
            self.assertEqual(info['iphone_profiles']['sing_box'], 48)
            self.assertEqual(info['iphone_profiles']['clash'], 48)
            self.assertEqual(info['iphone_profiles']['countries'], ['DE', 'NL'])

            for rel in ('iphone.json', 'iphone.yaml', 'servers/DE.json', 'servers/DE.yaml', 'servers/NL.json', 'servers/NL.yaml'):
                self.assertTrue((out_dir / rel).is_file(), rel)

            summary = json.loads((out_dir / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(summary['iphone_profiles']['countries'], ['DE', 'NL'])
            readme = (out_dir / 'README.md').read_text(encoding='utf-8')
            self.assertIn('iphone.json', readme)
            self.assertIn('iphone.yaml', readme)
            self.assertIn('servers/DE.json', readme)
            self.assertIn('servers/DE.yaml', readme)
            self.assertNotIn('!', readme)
            self.assertNotIn('—', readme)

            # Sign and verify: .json/.yaml are in manifest.txt WITHOUT # signed comment lines.
            key_path = root / 'key.priv'
            pub_buf = io.StringIO()
            with contextlib.redirect_stdout(pub_buf):
                self.assertEqual(fresh_sign.main(['new-key', str(key_path)]), 0)
            pub = pub_buf.getvalue().strip()
            old_key = os.environ.get(fresh_sign.ENV_KEY)
            os.environ[fresh_sign.ENV_KEY] = key_path.read_text(encoding='ascii')
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(fresh_sign.main(['sign', '--dir', str(out_dir)]), 0)
            finally:
                if old_key is None:
                    os.environ.pop(fresh_sign.ENV_KEY, None)
                else:
                    os.environ[fresh_sign.ENV_KEY] = old_key

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(out_dir), '--public-key', pub]), 0)
            manifest = (out_dir / 'manifest.txt').read_text(encoding='utf-8')
            for rel in ('iphone.json', 'iphone.yaml', 'servers/DE.json', 'servers/DE.yaml'):
                self.assertIn(f' {rel}\n', manifest)
            self.assertTrue((out_dir / 'iphone.json').read_bytes().startswith(b'{'))
            self.assertTrue((out_dir / 'iphone.yaml').read_bytes().startswith(b'#profile-update-interval: 6\n'))

            # left_out removal followed by fresh_iphone CLI removes the opted-out server from profiles.
            digests = frozenset([hashlib.sha256(b'45.50.0.1/32').hexdigest()])
            left_out.clean(out_dir, digests)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fresh_iphone.main(['--dir', str(out_dir)]), 0)
            self.assertNotIn('"45.50.0.1"', (out_dir / 'iphone.json').read_text(encoding='utf-8'))
            self.assertNotIn('"45.50.0.1"', (out_dir / 'iphone.yaml').read_text(encoding='utf-8'))

            # enforce_branch_budget drops optional country profile pairs before touching root iphone.* files.
            tight_limit = (out_dir / 'iphone.json').stat().st_size + (out_dir / 'iphone.yaml').stat().st_size + 5000
            fresh_quality.enforce_branch_budget(out_dir, max_bytes=tight_limit, min_country_lines=20)
            self.assertTrue((out_dir / 'iphone.json').is_file())
            self.assertTrue((out_dir / 'iphone.yaml').is_file())
            self.assertFalse((out_dir / 'servers' / 'NL.json').exists())


class LiveBinaryValidationTests(unittest.TestCase):
    @unittest.skipUnless(SING_BOX, 'sing-box binary not available')
    def test_sing_box_check_accepts_global_and_single_country_profiles(self):
        pool = _multi_protocol_pool(48)
        single = [_node('trojan', 1, name='🇩🇪 Germany 45 ms')]
        with tempfile.TemporaryDirectory() as tmp:
            for name, nodes, limit in (('iphone.json', pool, 48), ('DE.json', single, 40)):
                with self.subTest(profile=name):
                    built = iphone_profiles.build_singbox_profile(nodes, limit=limit)
                    target = Path(tmp) / name
                    target.write_bytes(built.body)
                    res = subprocess.run([SING_BOX, 'check', '-c', str(target)], capture_output=True, text=True, timeout=15)
                    self.assertEqual((res.returncode, res.stderr), (0, ''), res.stdout + res.stderr)

    @unittest.skipUnless(MIHOMO, 'mihomo binary not available')
    def test_mihomo_check_accepts_global_and_single_country_profiles(self):
        pool = _multi_protocol_pool(48)
        single = [_node('trojan', 1, name='🇩🇪 Germany 45 ms')]
        with tempfile.TemporaryDirectory() as tmp:
            for name, nodes, limit in (('iphone.yaml', pool, 48), ('DE.yaml', single, 40)):
                with self.subTest(profile=name):
                    built = iphone_profiles.build_clash_profile(nodes, limit=limit)
                    target = Path(tmp) / name
                    target.write_bytes(built.body)
                    res = subprocess.run([MIHOMO, '-t', '-d', tmp, '-f', str(target)], capture_output=True, text=True, timeout=15)
                    self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                    self.assertIn('test is successful', res.stdout)


if __name__ == '__main__':
    unittest.main()
