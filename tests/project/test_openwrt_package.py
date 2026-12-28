"""Offline tests for the zero-Python OpenWrt LuCI one-button VPN package."""
from __future__ import annotations

import atexit
import base64
import datetime
import functools
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'packaging' / 'openwrt' / 'luci-app-proxy-workbench'
LIBEXEC = PKG / 'files' / 'usr' / 'libexec' / 'proxy-workbench-vpn'
CTRL = PKG / 'files' / 'usr' / 'bin' / 'proxy-workbench-vpn'
INIT = PKG / 'files' / 'etc' / 'init.d' / 'proxy-workbench-vpn'
UCI_DEFAULT = PKG / 'files' / 'etc' / 'config' / 'proxy_workbench_vpn'
KEYS_DIR = PKG / 'files' / 'usr' / 'share' / 'proxy-workbench-vpn' / 'keys'
MENU_JSON = PKG / 'files' / 'usr' / 'share' / 'luci' / 'menu.d' / 'luci-app-proxy-workbench.json'
ACL_JSON = PKG / 'files' / 'usr' / 'share' / 'rpcd' / 'acl.d' / 'luci-app-proxy-workbench.json'
UCODE_FILE = PKG / 'files' / 'usr' / 'share' / 'rpcd' / 'ucode' / 'proxy_workbench.uc'
VIEW_JS = PKG / 'htdocs' / 'luci-static' / 'resources' / 'view' / 'proxy-workbench' / 'vpn.js'
MAKEFILE = PKG / 'Makefile'
SAMPLE_SIGNED = ROOT / 'native' / 'android-vpn' / 'engine' / 'testdata' / 'signed_list.txt'
SAMPLE_KEY_HEX = '03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8'
#: What BusyBox of OpenWrt 24.10 has by default and the scripts use, and openssl from the dependencies of the package.
#: Before adding a name here look for `default y` in package/utils/busybox/Config-defaults.in of OpenWrt.
ROUTER_COMMANDS = ('awk', 'cat', 'chmod', 'cp', 'cut', 'date', 'dirname', 'mkdir', 'mktemp', 'mv', 'openssl', 'rm', 'rmdir',
                   'sed', 'sh', 'sha256sum', 'sleep', 'sort', 'tail', 'tr', 'wc')

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'packaging'))
import fresh_sign
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.unblock.nodes import signed_list
from tests.support.offline_guard import offline_network


def _openssl_path():
    # The router uses OpenSSL. macOS ships LibreSSL without pkeyutl -rawin.
    path = os.environ['PATH']
    if sys.platform == 'darwin':
        for prefix in ('/usr/local', '/opt/homebrew'):
            folder = Path(prefix) / 'opt/openssl@3/bin'
            if (folder / 'openssl').is_file():
                return str(folder) + os.pathsep + path
    return path


@functools.cache
def _router_path():
    """Only the commands that a router has. The computer of the tests has more, and that once hid a missing one."""
    folder = Path(tempfile.mkdtemp(prefix='pwb-router-'))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    for name in ROUTER_COMMANDS:
        found = shutil.which(name, path=_openssl_path())
        if found:                       # macOS may have no sha256sum, the scripts then ask openssl.
            (folder / name).symlink_to(found)
    return str(folder)


def _spki_pem_from_hex(pub_hex: str) -> str:
    pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub_hex))
    return pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode('ascii')


def _make_signed_list(priv: Ed25519PrivateKey, rel_path: str, body: bytes, stamp: str) -> bytes:
    head = signed_list.head(rel_path, body, stamp, priv.sign)
    return head + body


SHELL_SCRIPTS = (
    CTRL,
    INIT,
    LIBEXEC / 'verify-list.sh',
    LIBEXEC / 'config-gen.sh',
    LIBEXEC / 'firewall.sh',
    LIBEXEC / 'cleanup.sh',
)


@unittest.skipUnless(os.name == 'posix', 'requires POSIX shell')
class TestOpenWrtStatic(unittest.TestCase):
    def test_shell_syntax_and_posix_rules(self):
        bashisms = [
            (r'\[\[(?!:)', '[[ ... ]]'),
            (r'(?m)^\s*function\s+\w+', 'function keyword'),
            (r'<<<', 'here-string <<<'),
            (r'\becho\s+-e\b', 'echo -e'),
            (r'\bsed\s+-i\b', 'sed -i'),
            (r'(?m)^\s*source\s+', 'source keyword'),
            (r'(?m)(^|[;&|]\s*)eval\s+', 'eval'),
        ]
        insecure_tls = [
            r'--insecure\b',
            r'--no-check-certificate\b',
            r'\bcurl\b[^\n]*\s-k(\s|$)',
        ]
        for script in SHELL_SCRIPTS:
            with self.subTest(script=script.name):
                self.assertTrue(script.is_file(), f'missing {script}')
                text = script.read_text(encoding='utf-8')
                first_line = text.splitlines()[0]
                self.assertTrue(first_line.startswith('#!/bin/sh'), first_line)
                proc = subprocess.run(['sh', '-n', str(script)], stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True, check=False)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                if shutil.which('dash'):
                    dproc = subprocess.run(['dash', '-n', str(script)], stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE, text=True, check=False)
                    self.assertEqual(dproc.returncode, 0, dproc.stderr)
                for pattern, desc in bashisms:
                    self.assertIsNone(re.search(pattern, text), f'{script.name}: found {desc}')
                for pattern in insecure_tls:
                    self.assertIsNone(re.search(pattern, text), f'{script.name}: insecure TLS flag {pattern}')

    def test_zero_python_anywhere_in_luci_package(self):
        hits = []
        for path in sorted(PKG.rglob('*')):
            if not path.is_file():
                continue
            text = path.read_text(encoding='utf-8')
            if re.search(r'\bpython3?\b', text, re.I):
                hits.append(str(path.relative_to(PKG)))
        self.assertEqual(hits, [], f'Python referenced in zero-Python package: {hits}')

    def test_menu_and_acl_json_are_least_privilege(self):
        menu = json.loads(MENU_JSON.read_text(encoding='utf-8'))
        entry = menu['admin/services/proxy-workbench']
        self.assertEqual(entry['action'], {'type': 'view', 'path': 'proxy-workbench/vpn'})
        self.assertEqual(entry['depends']['acl'], ['luci-app-proxy-workbench'])
        self.assertEqual(entry['depends']['uci'], {'proxy_workbench_vpn': True})

        acl = json.loads(ACL_JSON.read_text(encoding='utf-8'))
        self.assertEqual(set(acl.keys()), {'luci-app-proxy-workbench'})
        grant = acl['luci-app-proxy-workbench']
        self.assertEqual(grant['read']['ubus'], {'luci.proxy_workbench': ['status', 'countries']})
        self.assertEqual(grant['read']['uci'], ['proxy_workbench_vpn'])
        self.assertEqual(grant['write']['ubus'], {'luci.proxy_workbench': ['connect', 'disconnect', 'set_options']})
        self.assertEqual(grant['write']['uci'], ['proxy_workbench_vpn'])

    def test_luci_view_js_syntax_and_safety(self):
        text = VIEW_JS.read_text(encoding='utf-8')
        self.assertNotIn('innerHTML', text)
        self.assertIsNone(re.search(r'https?://', text), 'external URL in vpn.js')
        if shutil.which('node'):
            proc = subprocess.run(['node', '--check', str(VIEW_JS)], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_ucode_safety_and_export(self):
        text = UCODE_FILE.read_text(encoding='utf-8')
        self.assertIn("return { 'luci.proxy_workbench': methods };", text)
        self.assertIsNone(re.search(r"system\s*\(\s*['\"]", text), 'string passed to system() in ucode')
        self.assertIn('valid_country', text)
        self.assertIn('valid_core', text)

    def test_makefile_structure_and_coverage(self):
        text = MAKEFILE.read_text(encoding='utf-8')
        self.assertIn('PKGARCH:=all', text)
        self.assertNotIn('python', text.lower())
        self.assertIn('/etc/config/proxy_workbench_vpn', text)
        self.assertIn('cleanup.sh prerm', text)
        self.assertIn('cleanup.sh postrm', text)
        # Without this the page has no methods until the router starts anew.
        postinst = re.search(r'define Package/luci-app-proxy-workbench/postinst\n(.*?)\nendef', text, re.S)[1]
        self.assertIn('/etc/init.d/rpcd reload', postinst)
        for path in sorted([*(PKG / 'files').rglob('*'), *(PKG / 'htdocs').rglob('*')]):
            if path.is_file():
                rel = path.relative_to(PKG).as_posix()
                self.assertIn(rel, text, f'Makefile install missing {rel}')

    def test_versions_follow_the_product_and_the_published_release(self):
        version = re.search(r'(?m)^PKG_VERSION\?=(\S+)$', MAKEFILE.read_text(encoding='utf-8'))[1]
        self.assertEqual(version, PRODUCT_VERSION)
        # Like the download page, the guide names the release whose files are public.
        release = re.search(r'(?m)^  version: "([0-9.]+)"$', (ROOT / 'docs/_config.yml').read_text(encoding='utf-8'))[1]
        for name in ('openwrt-vpn.md', 'openwrt-vpn.ru.md'):
            guide = (ROOT / 'docs/start' / name).read_text(encoding='utf-8')
            self.assertEqual(set(re.findall(r'releases/download/v([0-9.]+)/', guide)), {release}, name)
            self.assertEqual(set(re.findall(r'luci-app-proxy-workbench_([0-9.]+)-r', guide)), {release}, name)

    def test_pinned_keys_match_signed_list_py(self):
        pem_hexes = []
        for pem_name in ('primary.pem', 'backup.pem'):
            pem = (KEYS_DIR / pem_name).read_bytes()
            key = serialization.load_pem_public_key(pem)
            self.assertIsInstance(key, Ed25519PublicKey)
            pem_hexes.append(key.public_bytes_raw().hex())
        self.assertEqual(tuple(pem_hexes), signed_list.KEYS)

    def test_default_uci_is_disabled(self):
        text = UCI_DEFAULT.read_text(encoding='utf-8')
        self.assertIn("option enabled '0'", text)
        self.assertIn("option kill_switch '1'", text)
        self.assertIn("option country 'auto'", text)


@unittest.skipUnless(os.name == 'posix' and shutil.which('openssl'), 'requires POSIX sh and openssl')
class TestOpenWrtVerifyList(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.keys = self.tmp / 'keys'
        self.keys.mkdir()
        (self.keys / 'sample.pem').write_text(_spki_pem_from_hex(SAMPLE_KEY_HEX), encoding='ascii')
        self.script = LIBEXEC / 'verify-list.sh'

    def run_verify(self, args, *, now='1798052400', max_age='259200', keys_dir=None, ok=True):
        env = dict(os.environ, PATH=_router_path(), PWB_KEY_DIR=str(keys_dir or self.keys),
                   PWB_NOW=str(now), PWB_MAX_AGE=str(max_age))
        proc = subprocess.run(['sh', str(self.script), *args], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, timeout=30, check=False)
        self.assertEqual(proc.returncode == 0, ok, f'rc={proc.returncode} err={proc.stderr}')
        return proc

    def test_signed_list_sample_full_and_truncated(self):
        raw = SAMPLE_SIGNED.read_bytes()
        expected_body = raw.split(b'\n', 1)[1]
        # Sample timestamp is 2026-12-23T18:00:00Z = 1798048800; test +1h later.
        out = self.tmp / 'verified.txt'
        self.run_verify(['verify-list', 'fresh.txt', str(SAMPLE_SIGNED), str(out)], now=1798052400)
        self.assertEqual(out.read_bytes(), expected_body)

        # Truncate to 2/3 -> should return clean 50-line verified prefix.
        trunc = self.tmp / 'trunc.txt'
        trunc.write_bytes(raw[:len(raw) * 2 // 3])
        out_trunc = self.tmp / 'verified_trunc.txt'
        self.run_verify(['verify-list', 'fresh.txt', str(trunc), str(out_trunc)], now=1798052400)
        part = out_trunc.read_bytes()
        self.assertGreater(len(part), 0)
        self.assertTrue(expected_body.startswith(part))
        self.assertEqual(part.count(b'\n') % 50, 0)

    def test_a_country_with_few_servers_is_one_block_and_stays_whole(self):
        priv = Ed25519PrivateKey.generate()
        (self.keys / 'few.pem').write_bytes(priv.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        out = self.tmp / 'few.txt'
        for body in (b'trojan://pw@example.net:443#NL\n', b'trojan://pw@example.net:443#NL\ntrojan://pw@example.org:443#NL'):
            with self.subTest(body=body):
                src = self.tmp / 'NL.txt'
                src.write_bytes(_make_signed_list(priv, 'servers/NL.txt', body, '2026-12-23T18:00:00Z'))
                self.run_verify(['verify-list', 'servers/NL.txt', str(src), str(out)], now=1798052400)
                self.assertEqual(out.read_bytes(), body)

    def test_signed_list_rejects_tampering_and_stale(self):
        raw = SAMPLE_SIGNED.read_bytes()
        out = self.tmp / 'out.txt'
        bad_cases = {
            'tampered_server': raw.replace(b'server7.example', b'evil7.example', 1),
            'tampered_time': raw.replace(b'18:00:00Z', b'19:00:00Z', 1),
            'extra_tail': raw + raw.split(b'\n', 1)[1][:600] * 9,
            'missing_sig': raw.split(b'\n', 1)[1],
            'empty': b'',
        }
        for name, content in bad_cases.items():
            with self.subTest(case=name):
                src = self.tmp / f'{name}.txt'
                src.write_bytes(content)
                self.run_verify(['verify-list', 'fresh.txt', str(src), str(out)], now=1798052400, ok=False)
                self.assertFalse(out.exists())

        # Wrong rel_path.
        self.run_verify(['verify-list', 'servers/DE.txt', str(SAMPLE_SIGNED), str(out)], now=1798052400, ok=False)
        # Stale timestamp (> 72h after 2026-12-23T18:00:00Z = 1798048800).
        self.run_verify(['verify-list', 'fresh.txt', str(SAMPLE_SIGNED), str(out)], now=1798048800 + 260000, ok=False)
        # Wrong public key.
        wrong_keys = self.tmp / 'wrong-keys'
        wrong_keys.mkdir()
        other = Ed25519PrivateKey.generate()
        (wrong_keys / 'other.pem').write_bytes(other.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        self.run_verify(['verify-list', 'fresh.txt', str(SAMPLE_SIGNED), str(out)],
                        now=1798052400, keys_dir=wrong_keys, ok=False)

    def test_verify_manifest_roundtrip_and_tamper(self):
        priv = Ed25519PrivateKey.generate()
        pub_pem = priv.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        man_keys = self.tmp / 'man-keys'
        man_keys.mkdir()
        (man_keys / 'test.pem').write_bytes(pub_pem)

        snap = self.tmp / 'snap'
        snap.mkdir()
        body = b'trojan://pw@example.net:443?sni=example.net#DE\n'
        stamp = datetime.datetime(2026, 12, 26, 9, 0, 0, tzinfo=datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        now_epoch = int(datetime.datetime(2026, 12, 26, 9, 10, 0, tzinfo=datetime.timezone.utc).timestamp())
        (snap / 'fresh.txt').write_bytes(_make_signed_list(priv, 'fresh.txt', body, stamp))
        manifest_bytes = fresh_sign.build_manifest(snap, timestamp=stamp)
        sig_text = fresh_sign.sign_bytes(priv, manifest_bytes)
        man_path = snap / 'manifest.txt'
        sig_path = snap / 'manifest.sig'
        man_path.write_bytes(manifest_bytes)
        sig_path.write_text(sig_text, encoding='ascii')

        self.run_verify(['verify-manifest', str(man_path), str(sig_path), 'fresh.txt', str(snap / 'fresh.txt')],
                        now=now_epoch, keys_dir=man_keys, ok=True)

        # Modified hash (same size).
        tampered = self.tmp / 'tampered.txt'
        tampered.write_bytes((snap / 'fresh.txt').read_bytes().replace(b'example.net', b'example.org', 1))
        self.run_verify(['verify-manifest', str(man_path), str(sig_path), 'fresh.txt', str(tampered)],
                        now=now_epoch, keys_dir=man_keys, ok=False)

        # Modified size.
        resized = self.tmp / 'resized.txt'
        resized.write_bytes((snap / 'fresh.txt').read_bytes() + b'\n')
        self.run_verify(['verify-manifest', str(man_path), str(sig_path), 'fresh.txt', str(resized)],
                        now=now_epoch, keys_dir=man_keys, ok=False)

        # Tampered signature.
        bad_sig = self.tmp / 'bad.sig'
        raw_sig = bytearray(base64.b64decode(sig_text.strip()))
        raw_sig[0] ^= 0xFF
        bad_sig.write_text(base64.b64encode(bytes(raw_sig)).decode('ascii') + '\n', encoding='ascii')
        self.run_verify(['verify-manifest', str(man_path), str(bad_sig), 'fresh.txt', str(snap / 'fresh.txt')],
                        now=now_epoch, keys_dir=man_keys, ok=False)


@unittest.skipUnless(os.name == 'posix' and shutil.which('openssl'), 'requires POSIX sh and openssl')
class TestOpenWrtConfigGen(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.script = LIBEXEC / 'config-gen.sh'

    def run_gen(self, engine, uri, out_name='cfg', ok=True):
        out = self.tmp / out_name
        proc = subprocess.run(['sh', str(self.script), engine, uri, '10809', 'pwb0', '0x100', str(out)],
                              env=dict(os.environ, PATH=_router_path()),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20, check=False)
        self.assertEqual(proc.returncode == 0, ok, f'rc={proc.returncode} err={proc.stderr}')
        return proc, out

    def test_valid_singbox_and_mihomo_configs(self):
        ss_b64 = base64.urlsafe_b64encode(b'aes-256-gcm:supersecretpw').decode().rstrip('=')
        uris = [
            ('trojan', 'trojan://mysecretpw@203.0.113.10:443?sni=vpn.example.org#DE%20Fast'),
            ('vless_tls', 'vless://11111111-2222-3333-4444-555555555555@203.0.113.11:443?security=tls&sni=tls.example.org#NL'),
            ('vless_reality', 'vless://11111111-2222-3333-4444-555555555555@203.0.113.12:443?security=reality&sni=cdn.example.org&pbk=abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG&sid=0123abcd&fp=chrome#FI'),
            ('ss_b64', f'ss://{ss_b64}@203.0.113.13:8388#PL'),
            ('ss_plain', 'ss://chacha20-ietf-poly1305:mysecretpw@203.0.113.14:8388#SE'),
            ('hy2', 'hysteria2://mysecretpw@203.0.113.15:443?sni=hy.example.org#CH'),
        ]
        for label, uri in uris:
            with self.subTest(kind=label, engine='sing-box'):
                proc, out = self.run_gen('sing-box', uri, f'{label}.json')
                self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
                data = json.loads(out.read_text(encoding='utf-8'))
                self.assertEqual(data['route']['default_mark'], 256)
                proxy = data['outbounds'][0]
                if 'tls' in proxy:
                    self.assertIs(proxy['tls']['insecure'], False)
                self.assertNotIn('mysecretpw', proc.stdout)
                self.assertNotIn('supersecretpw', proc.stdout)
                self.assertNotIn('11111111-2222-3333-4444-555555555555', proc.stdout)

            with self.subTest(kind=label, engine='mihomo'):
                proc, out = self.run_gen('mihomo', uri, f'{label}.yaml')
                self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
                text = out.read_text(encoding='utf-8')
                self.assertIn('routing-mark: 256', text)
                self.assertIn('device: "pwb0"', text)
                self.assertNotIn('skip-cert-verify: true', text)
                self.assertNotIn('mysecretpw', proc.stdout)
                self.assertNotIn('supersecretpw', proc.stdout)

    def test_rejects_insecure_private_weak_and_injection(self):
        bad = [
            ('insecure', 'trojan://pw@203.0.113.10:443?insecure=1&sni=example.org'),
            ('allowInsecure', 'trojan://pw@203.0.113.10:443?allowInsecure=1&sni=example.org'),
            ('skip_verify', 'vless://11111111-2222-3333-4444-555555555555@203.0.113.10:443?security=tls&skip-cert-verify=1'),
            ('loopback', 'trojan://pw@127.0.0.1:443?sni=example.org'),
            ('lan_192', 'trojan://pw@192.168.1.1:443?sni=example.org'),
            ('lan_10', 'trojan://pw@10.0.0.1:443?sni=example.org'),
            ('weak_ss', 'ss://rc4-md5:secret@203.0.113.10:8388'),
            ('quote_inject', 'trojan://pw"x@203.0.113.10:443?sni=example.org'),
            ('newline_inject', 'trojan://pw\n@203.0.113.10:443?sni=example.org'),
        ]
        for name, uri in bad:
            with self.subTest(case=name):
                _, out = self.run_gen('sing-box', uri, f'bad-{name}.json', ok=False)
                self.assertFalse(out.exists())


@unittest.skipUnless(os.name == 'posix' and shutil.which('openssl'), 'requires POSIX sh and openssl')
class TestOpenWrtRuntime(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.bin_dir = self.tmp / 'bin'
        self.bin_dir.mkdir()
        self.state_dir = self.tmp / 'fake-state'
        self.state_dir.mkdir()
        self.run_dir = self.tmp / 'run'
        self.cache_dir = self.tmp / 'cache'
        self.keys_dir = self.tmp / 'keys'
        self.keys_dir.mkdir()

        self.priv = Ed25519PrivateKey.generate()
        (self.keys_dir / 'test.pem').write_bytes(self.priv.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))

        # Initial fake UCI state: enabled='0'.
        (self.state_dir / 'uci.json').write_text(json.dumps({
            'proxy_workbench_vpn.main.enabled': '0',
            'proxy_workbench_vpn.main.country': 'auto',
            'proxy_workbench_vpn.main.kill_switch': '1',
            'proxy_workbench_vpn.main.core': 'auto',
            'proxy_workbench_vpn.main.probe_port': '10809',
            'proxy_workbench_vpn.main.tun_name': 'pwb0',
            'proxy_workbench_vpn.main.fwmark': '0x100',
            'proxy_workbench_vpn.main.route_table': '105',
        }), encoding='utf-8')
        # Pre-seed an existing fw4 table that MUST never be touched.
        (self.state_dir / 'nft.json').write_text(json.dumps({'fw4': 'table inet fw4 { }'}), encoding='utf-8')
        (self.state_dir / 'ip_rules.json').write_text('[]', encoding='utf-8')
        (self.state_dir / 'ip_routes.json').write_text('{}', encoding='utf-8')
        (self.state_dir / 'calls.log').write_text('', encoding='utf-8')

        self._write_fake_tools()

    def _write_exec(self, name: str, content: str) -> Path:
        path = self.bin_dir / name
        path.write_text(content, encoding='utf-8')
        path.chmod(0o755)
        return path

    def _write_fake_tools(self):
        # Note: fake tools live in test tempdir and never touch host OS network.
        self._write_exec('uci', f'''#!{sys.executable}
import json, os, sys
from pathlib import Path
f = Path(os.environ['FAKE_STATE']) / 'uci.json'
data = json.loads(f.read_text())
args = [a for a in sys.argv[1:] if a != '-q']
if not args: sys.exit(1)
cmd = args[0]
if cmd == 'get':
    val = data.get(args[1])
    if val is None: sys.exit(1)
    print(val)
elif cmd == 'set':
    k, _, v = args[1].partition('=')
    data[k] = v
    f.write_text(json.dumps(data))
elif cmd == 'commit':
    pass
''')
        self._write_exec('nft', f'''#!{sys.executable}
import json, os, sys
from pathlib import Path
st = Path(os.environ['FAKE_STATE'])
if os.environ.get('FAKE_NFT_FAIL') == '1' and sys.argv[1:] == ['-f', '-']:
    sys.exit(1)
f = st / 'nft.json'
tables = json.loads(f.read_text())
args = sys.argv[1:]
if args == ['-f', '-']:
    body = sys.stdin.read()
    for line in body.splitlines():
        if line.strip().startswith('table inet '):
            name = line.strip().split()[2]
            tables[name] = body
    f.write_text(json.dumps(tables))
elif args[:3] == ['delete', 'table', 'inet']:
    tables.pop(args[3], None)
    f.write_text(json.dumps(tables))
elif args[:3] == ['list', 'table', 'inet']:
    if args[3] not in tables: sys.exit(1)
    print(tables[args[3]])
''')
        self._write_exec('ip', f'''#!{sys.executable}
import json, os, sys
from pathlib import Path
st = Path(os.environ['FAKE_STATE'])
rf = st / 'ip_rules.json'
rt = st / 'ip_routes.json'
rules = json.loads(rf.read_text())
routes = json.loads(rt.read_text())
args = sys.argv[1:]
if args and args[0] in ('-4', '-6'):
    args = args[1:]
if args[:2] == ['rule', 'add']:
    rules.append(' '.join(args))
    rf.write_text(json.dumps(rules))
elif args[:2] == ['rule', 'del']:
    pref = args[args.index('pref') + 1] if 'pref' in args else ''
    rules = [r for r in rules if f'pref {{pref}}' not in r]
    rf.write_text(json.dumps(rules))
elif args[:2] == ['route', 'replace']:
    tbl = args[args.index('table') + 1]
    routes[tbl] = ' '.join(args)
    rt.write_text(json.dumps(routes))
elif args[:3] == ['link', 'show', 'dev']:
    sys.exit(0 if (st / 'tunnel').exists() else 1)
elif args[:2] == ['route', 'flush']:
    tbl = args[args.index('table') + 1]
    routes.pop(tbl, None)
    rt.write_text(json.dumps(routes))
''')
        self._write_exec('uclient-fetch', f'''#!{sys.executable}
import os, sys
from pathlib import Path
args = sys.argv[1:]
out = None
for i, a in enumerate(args):
    if a == '-O' and i + 1 < len(args):
        out = args[i + 1]
url = args[-1]
st = Path(os.environ['FAKE_STATE'])
if out == '/dev/null':
    # Probe request: wait until fake core publishes active config, then fail candidate 1 and pass candidate 2.
    mode = os.environ.get('FAKE_PROBE_MODE', 'second')
    marker = st / 'last_core_host'
    if not marker.exists():
        sys.exit(1)
    active_host = marker.read_text(encoding='utf-8').strip()
    if not active_host or mode == 'fail_all':
        sys.exit(1)
    if mode == 'second' and '"203.0.113.1"' in active_host:
        sys.exit(1)
    sys.exit(0)
src = st / 'server_list.txt'
if not src.exists():
    sys.exit(1)
Path(out).write_bytes(src.read_bytes())
''')
        fake_core = f'''#!{sys.executable}
import os, signal, sys, time
from pathlib import Path
st = Path(os.environ['FAKE_STATE'])
cfg_path = sys.argv[-1]
text = Path(cfg_path).read_text(encoding='utf-8')
marker = st / 'last_core_host'
marker.write_text(text, encoding='utf-8')
with (st / 'calls.log').open('a') as log:
    log.write(os.path.basename(sys.argv[0]) + ' ' + cfg_path + '\\n')
def _stop(*_):
    try:
        marker.unlink()
    except OSError:
        pass
    sys.exit(0)
signal.signal(signal.SIGTERM, _stop)
while True:
    time.sleep(0.1)
'''
        self.sb = self._write_exec('sing-box', fake_core)
        self.mh = self._write_exec('mihomo', fake_core)

        self.init_stub = self._write_exec('init-stub', f'''#!/bin/sh
printf '%s\\n' "init $*" >> "{self.state_dir}/calls.log"
exit 0
''')

    def _env(self, **extra):
        env = dict(
            os.environ,
            PATH=str(self.bin_dir) + os.pathsep + _router_path(),
            FAKE_STATE=str(self.state_dir),
            PWB_LIBEXEC=str(LIBEXEC),
            PWB_KEY_DIR=str(self.keys_dir),
            PWB_RUN_DIR=str(self.run_dir),
            PWB_CACHE_DIR=str(self.cache_dir),
            PWB_LIST_URLS='https://mirror.example.invalid/servers',
            PWB_BIN_SINGBOX=str(self.sb),
            PWB_BIN_MIHOMO=str(self.mh),
            PWB_INIT_SCRIPT=str(self.init_stub),
            PWB_SKIP_PROCD='1',
            PWB_NOW=str(int(datetime.datetime(2026, 12, 26, 10, 0, 0, tzinfo=datetime.timezone.utc).timestamp())),
        )
        env.update(extra)
        return env

    def _seed_signed_list(self, tampered=False):
        body = (
            b'trojan://pw1@203.0.113.1:443?sni=one.example.org#DE%20One\n'
            b'trojan://pw2@203.0.113.2:443?sni=two.example.org#NL%20Two\n'
        )
        stamp = '2026-12-26T09:00:00Z'
        raw = _make_signed_list(self.priv, 'fresh.txt', body, stamp)
        if tampered:
            raw = raw.replace(b'203.0.113.2', b'203.0.113.99')
        (self.state_dir / 'server_list.txt').write_bytes(raw)

    def _nft_tables(self):
        return json.loads((self.state_dir / 'nft.json').read_text())

    def _rules(self):
        return json.loads((self.state_dir / 'ip_rules.json').read_text())

    def _routes(self):
        return json.loads((self.state_dir / 'ip_routes.json').read_text())

    def _uci(self):
        return json.loads((self.state_dir / 'uci.json').read_text())

    def test_firewall_apply_and_exact_restore(self):
        env = self._env()
        fw = LIBEXEC / 'firewall.sh'
        before_nft = self._nft_tables()
        before_rules = self._rules()
        before_routes = self._routes()

        res = subprocess.run(['sh', str(fw), 'status'], env=env, stdout=subprocess.PIPE, text=True, check=False)
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout.strip(), 'inactive')

        subprocess.run(['sh', str(fw), 'apply', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        tables = self._nft_tables()
        self.assertIn('fw4', tables)
        self.assertEqual(tables['fw4'], before_nft['fw4'])
        self.assertIn('proxy_workbench_vpn', tables)
        tbl = tables['proxy_workbench_vpn']
        self.assertIn('counter drop', tbl)
        self.assertIn('oifname "pwb0" accept', tbl)
        self.assertIn('meta mark 0x100 ip daddr 203.0.113.2 accept', tbl)
        self.assertTrue(any('lookup 105 pref 10050' in r for r in self._rules()))
        self.assertIn('105', self._routes())

        res = subprocess.run(['sh', str(fw), 'status'], env=env, stdout=subprocess.PIPE, text=True, check=False)
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stdout.strip(), 'active')

        subprocess.run(['sh', str(fw), 'remove', '0x100', '105'], env=env, check=True)
        subprocess.run(['sh', str(fw), 'remove', '0x100', '105'], env=env, check=True)  # idempotent
        self.assertEqual(self._nft_tables(), before_nft)
        self.assertEqual(self._rules(), before_rules)
        self.assertEqual(self._routes(), before_routes)

    def test_init_script_disabled_is_noop(self):
        script = r'''
. "$1"
config_load() { return 0; }
config_get_bool() { eval "$1=0"; }
start_service || exit 1
'''
        proc = subprocess.run(['sh', '-ec', script, 'test', str(INIT)], env=self._env(),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())
        self.assertEqual((self.state_dir / 'calls.log').read_text(), '')

    def test_connect_fallback_status_and_disconnect_for_both_cores(self):
        for core_pref, cfg_ext in (('sing-box', 'json'), ('mihomo', 'yaml')):
            with self.subTest(core=core_pref):
                self._seed_signed_list()
                uci = self._uci()
                uci['proxy_workbench_vpn.main.core'] = core_pref
                uci['proxy_workbench_vpn.main.enabled'] = '0'
                (self.state_dir / 'uci.json').write_text(json.dumps(uci), encoding='utf-8')
                env = self._env(FAKE_PROBE_MODE='second')

                cproc = subprocess.run(['sh', str(CTRL), 'connect'], env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, timeout=30, check=False)
                self.assertEqual(cproc.returncode, 0, cproc.stderr)
                out = json.loads(cproc.stdout)
                self.assertTrue(out['ok'])
                self.assertEqual(out['core'], core_pref)
                self.assertTrue((self.run_dir / f'config.{cfg_ext}').is_file())
                self.assertIn('proxy_workbench_vpn', self._nft_tables())

                sproc = subprocess.run(['sh', str(CTRL), 'status'], env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, check=True)
                status = json.loads(sproc.stdout)
                self.assertTrue(status['enabled'])
                self.assertEqual(status['firewall'], 'active')
                self.assertEqual(status['runtime']['state'], 'connected')
                self.assertEqual(status['runtime']['server_host'], '203.0.113.2')
                self.assertTrue(status['runtime']['list_verified'])
                self.assertNotIn('pw2', sproc.stdout)

                dproc = subprocess.run(['sh', str(CTRL), 'disconnect'], env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, check=True)
                self.assertTrue(json.loads(dproc.stdout)['ok'])
                self.assertFalse((self.run_dir / f'config.{cfg_ext}').exists())
                self.assertNotIn('proxy_workbench_vpn', self._nft_tables())
                self.assertEqual(self._rules(), [])
                self.assertEqual(self._routes(), {})
                self.assertEqual(self._uci()['proxy_workbench_vpn.main.enabled'], '0')

    def test_procd_that_starts_nothing_is_not_called_connected(self):
        """procd answers 0 also when start_service has refused, so the answer alone proves nothing."""
        self._seed_signed_list()
        apply = f'''[ "$1" != start ] || sh "{LIBEXEC / 'firewall.sh'}" apply pwb0 203.0.113.2 1 0x100 105\n'''
        for name, guard, tunnel, connected in (('nothing started', '', False, False), ('a guard without a tunnel', apply, False, False),
                                               ('started', apply, True, True)):
            with self.subTest(name):
                stub = self._write_exec('init-procd', f'#!/bin/sh\n{guard}exit 0\n')
                self._write_exec('sleep', '#!/bin/sh\n[ "$1" = 1 ] || exec /bin/sleep "$1"\n')
                (self.state_dir / 'tunnel').unlink(missing_ok=True)
                if tunnel:
                    (self.state_dir / 'tunnel').touch()
                env = self._env(PWB_SKIP_PROCD='0', PWB_INIT_SCRIPT=str(stub))
                proc = subprocess.run(['sh', str(CTRL), 'connect'], env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True, timeout=30, check=False)
                state = json.loads((self.run_dir / 'state.json').read_text())
                self.assertEqual((proc.returncode == 0, state['state'], state['error']),
                                 (True, 'connected', '') if connected else (False, 'error', 'core_start_failed'), proc.stderr)
                self.assertEqual(self._uci()['proxy_workbench_vpn.main.enabled'], '1' if connected else '0')
                self.assertEqual('proxy_workbench_vpn' in self._nft_tables(), connected)
                self.assertEqual(bool(self._rules()), connected)

    def test_fail_closed_cases_leave_no_rules_or_configs(self):
        # 1. Tampered list.
        self._seed_signed_list(tampered=True)
        proc = subprocess.run(['sh', str(CTRL), 'connect'], env=self._env(),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertNotEqual(proc.returncode, 0)
        state = json.loads((self.run_dir / 'state.json').read_text())
        self.assertEqual(state['error'], 'list_verify_failed')
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())

        # 2. Missing cores.
        self._seed_signed_list(tampered=False)
        env_no_core = self._env(PWB_BIN_SINGBOX='/nonexistent/sb', PWB_BIN_MIHOMO='/nonexistent/mh')
        proc = subprocess.run(['sh', str(CTRL), 'connect'], env=env_no_core,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertNotEqual(proc.returncode, 0)
        state = json.loads((self.run_dir / 'state.json').read_text())
        self.assertEqual(state['error'], 'core_missing')
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())

        # 3. All candidates fail probe.
        env_fail_probe = self._env(FAKE_PROBE_MODE='fail_all')
        proc = subprocess.run(['sh', str(CTRL), 'connect'], env=env_fail_probe,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertNotEqual(proc.returncode, 0)
        state = json.loads((self.run_dir / 'state.json').read_text())
        self.assertEqual(state['error'], 'no_working_server')
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())
        self.assertEqual(self._rules(), [])

        # 4. Firewall failure rolls back core and config.
        env_fw_fail = self._env(FAKE_PROBE_MODE='second', FAKE_NFT_FAIL='1')
        proc = subprocess.run(['sh', str(CTRL), 'connect'], env=env_fw_fail,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertNotEqual(proc.returncode, 0)
        state = json.loads((self.run_dir / 'state.json').read_text())
        self.assertEqual(state['error'], 'firewall_failed')
        self.assertFalse((self.run_dir / 'config.json').exists())
        self.assertFalse((self.run_dir / 'core.pid').exists())
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())

    def test_cleanup_prerm_and_postrm(self):
        env = self._env()
        self._seed_signed_list()
        subprocess.run(['sh', str(CTRL), 'connect'], env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, check=True)
        self.assertIn('proxy_workbench_vpn', self._nft_tables())
        self.assertTrue(self.run_dir.exists())
        self.assertTrue(self.cache_dir.exists())

        subprocess.run(['sh', str(LIBEXEC / 'cleanup.sh'), 'prerm'], env=env, check=True)
        subprocess.run(['sh', str(LIBEXEC / 'cleanup.sh'), 'postrm'], env=env, check=True)

        calls = (self.state_dir / 'calls.log').read_text()
        self.assertIn('init stop', calls)
        self.assertIn('init disable', calls)
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())
        self.assertEqual(self._rules(), [])
        self.assertEqual(self._routes(), {})
        self.assertFalse(self.run_dir.exists())
        self.assertFalse(self.cache_dir.exists())


if __name__ == '__main__':
    unittest.main()
