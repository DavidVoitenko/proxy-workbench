"""Offline tests for the zero-Python OpenWrt LuCI one-button VPN package."""
from __future__ import annotations

import atexit
import base64
import contextlib
import datetime
import functools
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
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
ROUTER_COMMANDS = ('awk', 'cat', 'chmod', 'cp', 'cut', 'date', 'dirname', 'flock', 'grep', 'mkdir', 'mktemp', 'mv', 'openssl',
                   'rm', 'rmdir', 'sed', 'sh', 'sha256sum', 'sleep', 'sort', 'tail', 'tr', 'wc')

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
        if found:                       # macOS may have no sha256sum and no flock, the scripts then do without.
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
            # awk needs the word, but always with names in the brackets.
            (r'(?m)^\s*function\s+\w+\s*(\(\s*\))?\s*(\{|$)', 'function keyword'),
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
        self.assertEqual(grant['read']['ubus'], {'luci.proxy_workbench': ['status', 'countries', 'devices']})
        self.assertEqual(grant['read']['uci'], ['proxy_workbench_vpn'])
        self.assertEqual(grant['write']['ubus'], {'luci.proxy_workbench': [
            'connect', 'disconnect', 'set_options', 'set_device', 'check_server', 'use_server', 'forget_server']})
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
        self.assertRegex(text, r'pipe\.close\(\)')
        self.assertTrue('512' in text and '=== 2' in text, 'check_server must inspect busy exit code from pipe.close()')

    def test_luci_view_shows_own_check_error_with_mixed_links(self):
        if not shutil.which('node'):
            self.skipTest('node is required')
        node_script = r'''
const fs = require('fs');
const vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
function makeNode(tag, attrs, children) {
  const node = {
    tag,
    attrs: attrs || {},
    children: [],
    style: {},
    value: '',
    checked: false,
    disabled: false,
    className: '',
    textContent: '',
    get firstChild() { return this.children[0] || null; },
    appendChild(child) { this.children.push(child); return child; },
    removeChild(child) {
      const idx = this.children.indexOf(child);
      if (idx >= 0) this.children.splice(idx, 1);
      return child;
    },
    addEventListener() {},
    contains() { return false; },
    blur() {},
  };
  if (children !== undefined && children !== null) {
    for (const c of Array.isArray(children) ? children : [children]) {
      if (c !== null && c !== undefined && c !== false) node.children.push(c);
    }
  }
  return node;
}
function textOf(node) {
  if (node === null || node === undefined) return '';
  if (typeof node === 'string') return node;
  if (Array.isArray(node)) return node.map(textOf).join('');
  return (node.textContent || '') + (node.children || []).map(textOf).join('');
}
function countOccurrences(haystack, needle) {
  let count = 0, pos = 0;
  while ((pos = haystack.indexOf(needle, pos)) !== -1) { count++; pos += needle.length; }
  return count;
}
let viewObj = null;
const sandbox = {
  E: makeNode,
  _: (s) => s,
  rpc: { declare: () => () => Promise.resolve({}) },
  poll: { add() {} },
  ui: { addNotification() {} },
  view: { extend(obj) { viewObj = obj; return obj; } },
  document: { documentElement: { lang: 'en' }, activeElement: null },
  window: { setTimeout() {} },
  Intl,
  JSON,
  Promise,
  Array,
  String,
  Object,
};
vm.runInNewContext('(function() {\n' + src + '\n})()', sandbox);
function freshInstance() {
  const inst = Object.create(viewObj);
  inst.publicCheck = makeNode('input');
  inst.ownBox = makeNode('div');
  inst.ownRest = makeNode('div');
  inst.countryHint = makeNode('div');
  inst.forgetBtn = makeNode('button');
  inst.forgetHint = makeNode('span');
  inst.checkBox = makeNode('div');
  inst.linkInput = makeNode('textarea');
  inst.ownSeen = null;
  inst.waiting = false;
  return inst;
}
const mixed = freshInstance();
mixed.updateOwn({
  enabled: false,
  runtime: { state: 'disconnected' },
  own: {
    saved: false,
    public_after: false,
    about: null,
    check: {
      state: 'failed',
      error: 'own_no_answer',
      country: '',
      answers: 0,
      servers: [
        { name: '', address: '', type: '', error: 'link_unsupported' },
        { name: 'Mine', address: '203.0.113.1:443', type: 'trojan', error: '' },
      ],
    },
  },
});
const mixedText = textOf(mixed.checkBox);
if (!mixedText.includes('Your own server does not answer.')) {
  console.error('MISSING own_no_answer in mixed check:', mixedText);
  process.exit(1);
}
const single = freshInstance();
single.updateOwn({
  enabled: false,
  runtime: { state: 'disconnected' },
  own: {
    saved: false,
    public_after: false,
    about: null,
    check: {
      state: 'failed',
      error: 'link_unknown',
      country: '',
      answers: 0,
      servers: [
        { name: '', address: '', type: '', error: 'link_unknown' },
      ],
    },
  },
});
const singleText = textOf(single.checkBox);
const errText = 'This is not a link of a VPN server. Such a link starts with vless://, trojan://, ss:// or hysteria2://.';
if (countOccurrences(singleText, errText) !== 1) {
  console.error('EXPECTED single occurrence of link_unknown, got:', countOccurrences(singleText, errText), singleText);
  process.exit(1);
}
'''
        proc = subprocess.run(['node', '-e', node_script, str(VIEW_JS)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)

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
            self.assertEqual(set(re.findall(r'luci-app-proxy-workbench-([0-9.]+)-r', guide)), {release}, name)
            build = re.search(r'(?m)^PKG_RELEASE:=(\d+)$', MAKEFILE.read_text(encoding='utf-8'))[1]
            if release == version:
                self.assertEqual(set(re.findall(r'luci-app-proxy-workbench[_-][0-9.]+-r(\d+)', guide)), {build}, name)

    def test_every_text_of_the_page_has_a_translation(self):
        page = set(re.findall(r"\b_\('([^']+)'\)", VIEW_JS.read_text(encoding='utf-8')))
        for path, translated in ((PKG / 'po/templates/proxy-workbench.pot', False), (PKG / 'po/ru/proxy-workbench.po', True)):
            texts = dict(re.findall(r'(?m)^msgid "(.+)"\nmsgstr "(.*)"$', path.read_text(encoding='utf-8')))
            self.assertEqual(set(texts), page, path.name)
            if translated:
                self.assertEqual([text for text, meaning in texts.items() if not meaning], [])
        # A build without the tool for translations once left the Russian page out and said nothing.
        makefile = MAKEFILE.read_text(encoding='utf-8')
        self.assertIn('PKG_BUILD_DEPENDS:=luci-base/host', makefile)
        self.assertIn('test -s $(1)/usr/lib/lua/luci/i18n/proxy-workbench.ru.lmo', makefile)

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

    def run_gen(self, engine, uri, out_name='cfg', ok=True, resolver='', **env):
        out = self.tmp / out_name
        proc = subprocess.run(['sh', str(self.script), engine, uri, '10809', 'pwb0', '0x100', str(out), resolver],
                              env=dict(os.environ, PATH=_router_path(), **env),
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

    def test_names_time_and_ipv6(self):
        uri = 'trojan://pw@vpn.example.org:443#DE'
        on, off = self.tmp / 'ipv6-on', self.tmp / 'ipv6-off'
        on.write_text('0\n')
        off.write_text('1\n')
        for switch, addresses in ((on, ['198.19.0.1/30', 'fdfe:dcba:9876::1/126']), (off, ['198.19.0.1/30'])):
            _, out = self.run_gen('sing-box', uri, resolver='192.0.2.53', PWB_IPV6_OFF_FILE=str(switch))
            config = json.loads(out.read_text())
            self.assertEqual(config['inbounds'][1]['address'], addresses)
            # The name of the server cannot be asked through the tunnel that the server has to open first.
            self.assertEqual(config['dns']['servers'][1], {'type': 'udp', 'tag': 'boot-dns', 'server': '192.0.2.53'})
            self.assertEqual(config['route']['default_domain_resolver']['server'], 'boot-dns')
        _, out = self.run_gen('sing-box', 'direct', PWB_NTP_SERVER='0.pool.example.org')
        config = json.loads(out.read_text())
        self.assertEqual([item['type'] for item in config['inbounds'] + config['outbounds']], ['mixed', 'direct'])
        self.assertEqual(config['route']['default_mark'], 256)
        self.assertEqual(config['ntp']['server'], '0.pool.example.org')
        for bad in ('1.1.1.1"', 'name.example.org'):
            self.run_gen('sing-box', uri, 'bad', ok=False, resolver=bad)
        self.run_gen('sing-box', 'direct', 'bad', ok=False, PWB_NTP_SERVER='a"b')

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
            ('left_out_grpc', 'vless://11111111-2222-3333-4444-555555555555@203.0.113.10:443?security=tls&type=grpc'),
            ('left_out_obfs', 'hysteria2://pw@203.0.113.10:443?obfs=gecko&obfs-password=x'),
            ('obfs_without_password', 'hysteria2://pw@203.0.113.10:443?obfs=salamander'),
            ('pin_without_mihomo', f'hysteria2://pw@203.0.113.10:443?pinSHA256={"ab" * 32}'),
            ('newline_inject', 'trojan://pw\n@203.0.113.10:443?sni=example.org'),
        ]
        for name, uri in bad:
            with self.subTest(case=name):
                _, out = self.run_gen('sing-box', uri, f'bad-{name}.json', ok=False)
                self.assertFalse(out.exists())


    def give(self, engine, uri, **env):
        """The link comes through the standard input, as from the controller."""
        out = self.tmp / 'given'
        return subprocess.run(['sh', str(self.script), engine, '-', '10809', 'pwb0', '0x100', str(out)], input=uri + '\n',
                              env=dict(os.environ, PATH=_router_path(), **env), capture_output=True, text=True, timeout=20, check=False), out

    def test_own_server_of_this_project_and_its_name(self):
        uri = ('hysteria2://long%20word@203.0.113.15:443?obfs=salamander&obfs-password=second%20word&sni=hy.example.org'
               '#%D0%94%D0%BE%D0%BC%20%F0%9F%87%B3%F0%9F%87%B1%22%0A')
        done, out = self.give('sing-box', uri)
        self.assertEqual(done.returncode, 0, done.stderr)
        proxy = json.loads(out.read_text())['outbounds'][0]
        self.assertEqual((proxy['password'], proxy['obfs']), ('long word', {'type': 'salamander', 'password': 'second word'}))
        # A name in any language stays. What could end a text in quotes goes, and a name that cannot be read is no name.
        self.assertIn('name=203.0.113.15\n', done.stdout)
        self.assertIn('name=Дом \U0001F1F3\U0001F1F1\n', self.give('sing-box', uri.replace('%0A', ''))[0].stdout)
        # Our own servers have a certificate that no authority knows. Only mihomo can compare it.
        pinned = uri.replace('&sni', f'&pinSHA256={"AB:" * 31}AB&sni')
        done, out = self.give('mihomo', pinned)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f'fingerprint: "{"ab" * 32}"', out.read_text())
        self.assertEqual(self.give('sing-box', pinned)[0].returncode, 3)

    def test_the_answer_says_why_a_link_does_not_fit(self):
        for uri, code in (('hello', 2), ('', 2), ('https://vpn.example.org/list', 2), ('vmess://e30=', 3), ('tuic://a:b@203.0.113.1:443', 3),
                          ('vless://11111111-2222-3333-4444-555555555555@203.0.113.1:443?security=tls&type=grpc', 3),
                          ('trojan://pw@203.0.113.1:443?allowInsecure=1', 4), ('trojan://pw@192.168.1.1:443', 5),
                          ('trojan://pw@[fe80::1]:443', 5), ('trojan://pw@fc.example.org:443', 0)):
            with self.subTest(uri):
                self.assertEqual(self.give('sing-box', uri)[0].returncode, code)

    def test_without_a_tunnel_only_the_local_port_is_open(self):
        for engine in ('sing-box', 'mihomo'):
            done, out = self.give(engine, 'trojan://pw@203.0.113.1:443', PWB_TUNNEL='0')
            self.assertEqual(done.returncode, 0, done.stderr)
            if engine == 'sing-box':
                self.assertEqual([item['type'] for item in json.loads(out.read_text())['inbounds']], ['mixed'])
            else:
                self.assertRegex(out.read_text(), r'tun:\n  enable: false')

    def test_secrets_are_never_arguments_of_a_command(self):
        """Every program on the router can read the arguments of all others."""
        folder, log = self.tmp / 'watched', self.tmp / 'arguments'
        folder.mkdir()
        for name in os.listdir(_router_path()):
            real = os.path.realpath(Path(_router_path()) / name)
            (folder / name).write_text(f'#!/bin/sh\nprintf "%s\\n" "$0 $*" >> "{log}"\nexec "{real}" "$@"\n')
            (folder / name).chmod(0o755)
        for uri in ('trojan://hidden-word@203.0.113.1:443?sni=vpn.example.org#DE',
                    'vless://hidden-word@203.0.113.1:443?security=reality&pbk=hidden-word-hidden-word-hidden-word&sid=ab#DE',
                    'ss://aes-256-gcm:hidden-word@203.0.113.1:443#DE',
                    'hysteria2://hidden-word@203.0.113.1:443?obfs=salamander&obfs-password=hidden-word#DE'):
            for engine in ('sing-box', 'mihomo'):
                done = subprocess.run(['/bin/sh', str(self.script), engine, '-', '10809', 'pwb0', '0x100', str(self.tmp / 'out')],
                                      input=uri, env=dict(os.environ, PATH=str(folder)), capture_output=True, text=True, timeout=60, check=False)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn('hidden-word', done.stdout + done.stderr)
        seen = log.read_text()
        self.assertIn('/awk', seen)
        self.assertNotIn('hidden-word', seen)

    def test_rejects_expanded_mapped_multicast_and_malformed_ipv6_hosts(self):
        cases = (
            ('trojan://pw@[0:0:0:0:0:0:0:1]:443', 5),
            ('trojan://pw@[0::1]:443', 5),
            ('trojan://pw@[0::0]:443', 5),
            ('trojan://pw@[fe90::1]:443', 5),
            ('trojan://pw@[febf::1]:443', 5),
            ('trojan://pw@[ff02::1]:443', 5),
            ('trojan://pw@[::ffff:7f00:1]:443', 5),
            ('trojan://pw@[::ffff:c0a8:101]:443', 5),
            ('trojan://pw@[::ffff:a00:1]:443', 5),
            ('trojan://pw@[:::1]:443', 2),
            ('trojan://pw@[1:2:3:4:5:6:7:8:9]:443', 2),
            ('trojan://pw@[2001:db8:1::10]:443?sni=vpn.example.org', 0),
            ('trojan://pw@[::ffff:cb00:710a]:443?sni=vpn.example.org', 0),
        )
        for uri, code in cases:
            with self.subTest(uri=uri):
                done, _ = self.give('sing-box', uri)
                self.assertEqual(done.returncode, code, done.stderr)

    def test_ws_control_chars_at_password_ss_b64_plugin_and_hy2_pin(self):
        for uri in (
            'vless://11111111-2222-3333-4444-555555555555@203.0.113.10:443?security=tls&type=ws&path=%0Aevil',
            'vless://11111111-2222-3333-4444-555555555555@203.0.113.10:443?security=tls&type=ws&host=%0Aevil',
        ):
            with self.subTest(uri=uri):
                done, _ = self.give('sing-box', uri)
                self.assertNotEqual(done.returncode, 0, done.stdout)

        done, out = self.give('sing-box', 'trojan://p@ssword@203.0.113.10:443?sni=vpn.example.org#AT')
        self.assertEqual(done.returncode, 0, done.stderr)
        proxy = json.loads(out.read_text())['outbounds'][0]
        self.assertEqual((proxy['password'], proxy['server']), ('p@ssword', '203.0.113.10'))

        done, out = self.give('sing-box', 'ss://YWVzLTI1Ni1nY206cGFzcw%3D%3D@203.0.113.13:8388#B64')
        self.assertEqual(done.returncode, 0, done.stderr)
        proxy = json.loads(out.read_text())['outbounds'][0]
        self.assertEqual((proxy['method'], proxy['password']), ('aes-256-gcm', 'pass'))

        done, _ = self.give('sing-box', 'ss://aes-256-gcm:pass@203.0.113.13:8388?plugin=v2ray-plugin#Plug')
        self.assertEqual(done.returncode, 3, done.stderr)

        colon_pin = 'sha256%3A' + 'AB%3A' * 31 + 'AB'
        dash_pin = '-'.join(['AB'] * 32)
        for pin in (colon_pin, dash_pin):
            with self.subTest(pin=pin):
                done, out = self.give('mihomo', f'hysteria2://pw@203.0.113.15:443?sni=hy.example.org&pinSHA256={pin}')
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(f'fingerprint: "{"ab" * 32}"', out.read_text())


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
        # Pre-seed an existing fw4 table. Only its own tool may change it.
        (self.state_dir / 'nft.json').write_text(json.dumps({'fw4': 'table inet fw4 { }'}), encoding='utf-8')
        (self.state_dir / 'ip_rules.json').write_text('[]', encoding='utf-8')
        (self.state_dir / 'ip_routes.json').write_text('{}', encoding='utf-8')
        (self.state_dir / 'resolv').write_text('nameserver 192.0.2.53\nnameserver 192.168.1.5\n', encoding='utf-8')
        (self.state_dir / 'calls.log').write_text('', encoding='utf-8')

        self._write_fake_tools()
        self.addCleanup(self._stop_cores)

    def _stop_cores(self):
        for name in ('core.pid', 'probe.pid'):
            if (self.run_dir / name).is_file():
                with contextlib.suppress(ProcessLookupError):
                    os.kill(int((self.run_dir / name).read_text()), signal.SIGKILL)

    def _write_exec(self, name: str, content: str) -> Path:
        path = self.bin_dir / name
        path.write_text(content, encoding='utf-8')
        path.chmod(0o755)
        return path

    def _write_fake_tools(self):
        # Note: fake tools live in test tempdir and never touch host OS network.
        self._write_exec('uci', f'''#!{sys.executable} -ISs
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
elif cmd in ('set', 'add_list'):
    k, _, v = args[1].partition('=')
    data[k] = v if cmd == 'set' or k not in data else data[k] + ' ' + v
    f.write_text(json.dumps(data))
elif cmd == 'delete':
    if args[1] not in data: sys.exit(1)
    del data[args[1]]
    f.write_text(json.dumps(data))
elif cmd == 'show':
    for k, v in data.items():
        if k.startswith(args[1] + '.'): print(k + '=' + (v if k.count('.') == 1 else "'" + v + "'"))
elif cmd == 'commit':
    pass
''')
        self._write_exec('nft', f'''#!{sys.executable} -ISs
import json, os, sys, time
from pathlib import Path
st = Path(os.environ['FAKE_STATE'])
if os.environ.get('FAKE_NFT_FAIL') == '1' and sys.argv[1:] == ['-f', '-']:
    sys.exit(1)
if sys.argv[1:] == ['-f', '-'] and float(os.environ.get('FAKE_NFT_SLEEP', '0')) > 0:
    time.sleep(float(os.environ['FAKE_NFT_SLEEP']))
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
elif args[:3] == ['list', 'chain', 'inet']:
    if args[3] not in tables: sys.exit(1)
    print(tables[args[3]])
''')
        self._write_exec('fw4', f'''#!{sys.executable} -ISs
import json, os, sys
from pathlib import Path
f = Path(os.environ['FAKE_STATE']) / 'nft.json'
args = [a for a in sys.argv[1:] if a != '-q']
if args[0] == 'device':
    print('internet')
elif args[0] == 'reload':
    tables = json.loads(f.read_text())
    parts = sorted(Path(os.environ['PWB_RUN_DIR']).glob('fw4-*.nft'))
    tables['fw4'] = 'table inet fw4 {{ }}' + ''.join(p.read_text() for p in parts)
    f.write_text(json.dumps(tables))
''')
        self._write_exec('ip', f'''#!{sys.executable} -ISs
import json, os, sys
from pathlib import Path
st = Path(os.environ['FAKE_STATE'])
rf = st / 'ip_rules.json'
rt = st / 'ip_routes.json'
rules = json.loads(rf.read_text())
routes = json.loads(rt.read_text())
args = [a for a in sys.argv[1:] if a != '-o']
family = '-4'
if args and args[0] in ('-4', '-6'):
    family = args.pop(0)
tunnel = (st / 'tunnel').exists()
table = args[args.index('table') + 1] if 'table' in args else ''
with (st / 'ip.log').open('a') as log:
    log.write(' '.join(args) + '\\n')
if args[:2] == ['rule', 'add']:
    rules.append(family + ' ' + ' '.join(args[2:]))
    rf.write_text(json.dumps(rules))
elif args[:2] == ['rule', 'del']:
    left = [r for r in rules if not (r.startswith(family) and r.endswith('pref ' + args[-1]))]
    rf.write_text(json.dumps(left))
    sys.exit(0 if left != rules else 2)
elif args[:2] == ['rule', 'show']:
    print('\\n'.join(r for r in rules if r.startswith(family) and r.endswith('pref ' + args[-1])), end='')
elif args[:2] == ['route', 'replace']:
    if 'dev' in args and not tunnel: sys.exit(2)
    routes.setdefault(table, [])
    line = family + ' ' + ' '.join(args[2:])
    if line not in routes[table]: routes[table].append(line)
    rt.write_text(json.dumps(routes))
elif args[:4] == ['route', 'show', 'default', 'table']:
    if family == '-4': print('default via 192.0.2.1 dev wan0')
elif args[:2] == ['route', 'show']:
    print('\\n'.join(r for r in routes.get(table, []) if r.startswith(family) and (tunnel or 'dev' not in r.split())))
elif args[:2] == ['route', 'get']:
    print(args[2] + ' dev ' + ('br-lan' if args[2].startswith('192.168.') else 'wan0') + ' src 192.0.2.9')
elif args[:3] == ['link', 'show', 'dev']:
    if not tunnel: sys.exit(1)
    print('7: ' + args[3] + ': <POINTOPOINT,UP>')
elif args[:2] == ['route', 'flush']:
    routes.pop(table, None)
    rt.write_text(json.dumps(routes))
elif args == ['neigh', 'show'] and (st / 'neigh').exists():
    print((st / 'neigh').read_text(), end='')
''')
        self._write_exec('uclient-fetch', f'''#!{sys.executable} -ISs
import os, sys
from pathlib import Path
args = sys.argv[1:]
out = None
for i, a in enumerate(args):
    if a == '-O' and i + 1 < len(args):
        out = args[i + 1]
url = args[-1]
st = Path(os.environ['FAKE_STATE'])
if url.endswith('/generate_204'):
    # Probe request: wait until fake core publishes active config, then fail candidate 1 and pass candidate 2.
    mode = os.environ.get('FAKE_PROBE_MODE', 'second')
    marker = st / 'last_core_host'
    if not marker.exists():
        sys.exit(1)
    active_host = marker.read_text(encoding='utf-8').strip()
    if not active_host or mode == 'fail_all':
        sys.exit(1)
    if mode == 'dead_tunnel' and 'http_proxy' not in os.environ:
        sys.exit(1)
    if (st / 'server_down').exists():
        sys.exit(1)
    if mode == 'second' and '"203.0.113.1"' in active_host:
        sys.exit(1)
    Path(out).touch()
    sys.exit(4)             # So does the real one after an answer without a body.
if url.endswith('/cdn-cgi/trace'):
    Path(out).write_text('fl=1\\nloc=NL\\ntls=TLSv1.3\\n')
    sys.exit(0)
src = st / 'server_list.txt'
if not src.exists():
    sys.exit(1)
Path(out).write_bytes(src.read_bytes())
''')
        fake_core = f'''#!{sys.executable} -ISs
import os, signal, sys, time
from pathlib import Path
st = Path(os.environ['FAKE_STATE'])
cfg_path = sys.argv[-1]
text = Path(cfg_path).read_text(encoding='utf-8')
marker = st / 'last_core_host'
tunnel = st / 'tunnel'
if 'pwb0' in text: tunnel.touch()
marker.write_text(text, encoding='utf-8')
with (st / 'calls.log').open('a') as log:
    log.write(os.path.basename(sys.argv[0]) + ' ' + cfg_path + '\\n')
def _stop(*_):
    marker.unlink(missing_ok=True)
    tunnel.unlink(missing_ok=True)
    sys.exit(0)
signal.signal(signal.SIGTERM, _stop)
while True:
    time.sleep(0.1)
'''
        self.sb = self._write_exec('sing-box', fake_core)
        self.mh = self._write_exec('mihomo', fake_core)

        self.init_stub = self._write_exec('init-stub', f'''#!/bin/sh
printf '%s\\n' "init $*" >> "{self.state_dir}/calls.log"
# On a router procd ends the core here. Nobody else would, and it would run on this computer for ever.
[ "$1" != stop ] || [ ! -f "{self.run_dir}/core.pid" ] || kill "$(cat "{self.run_dir}/core.pid")"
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
            PWB_WATCH_PAUSE='0.1',
            PWB_PROBE_SECONDS='3',
            PWB_TCP_FILE=str(self.tmp / 'no-tcp'),
            PWB_OWN_DIR=str(self.tmp / 'own'),
            PWB_DNSMASQ=str(self.bin_dir / 'dnsmasq'),
            PWB_MEMORY_FILE=str(self.tmp / 'meminfo'),
            PWB_COUNTERS=str(self.tmp / 'net'),
            PWB_IPV6_FILE=str(self.tmp / 'no-ipv6'),
            PWB_RESOLV_FILE=str(self.state_dir / 'resolv'),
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

        def call(command, kill_switch='1', ok=True):
            done = subprocess.run(['sh', str(fw), command, 'pwb0', '203.0.113.2', kill_switch, '0x100', '105'], env=env, check=False)
            self.assertEqual(done.returncode == 0, ok, command)

        # The core has not made the tunnel yet: everything stops at the "unreachable" route, nobody asks for the device.
        call('keep')
        self.assertEqual(self._nft_tables(), before_nft)            # The watcher adds nothing to a VPN that is off.
        call('apply')
        call('check')
        self.assertEqual(self._routes()['105'], ['-4 unreachable default metric 4000 table 105'])
        self.assertEqual(self._nft_tables()['fw4'], before_nft['fw4'])
        # Now it is there, so the watcher adds the route and the place in the firewall.
        (self.state_dir / 'tunnel').touch()
        call('check', ok=False)
        call('keep')
        call('check')
        self.assertIn('-4 default dev pwb0 table 105', self._routes()['105'])
        rules = self._rules()
        self.assertEqual(rules[0], '-4 lookup main suppress_prefixlength 0 pref 10049')     # The home network comes first.
        self.assertEqual(rules[1], '-4 not fwmark 0x100 lookup 105 pref 10050')             # The core goes around the tunnel.
        self.assertEqual([rule for rule in rules[2:] if '192.0.2.53' not in rule or 'dport 53' not in rule], [])
        self.assertEqual(len(rules), 4)
        # Without the protection a lost tunnel leaves no rules, with it they stay.
        (self.state_dir / 'tunnel').unlink()
        call('check')
        self.assertEqual(self._rules(), rules)
        call('check', '0', ok=False)
        call('keep', '0')
        call('check', '0')
        self.assertEqual((self._rules(), self._routes()), ([], {}))
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())
        (self.state_dir / 'tunnel').touch()
        call('keep')
        # Another server: the rules are right already. To take them away for a moment would break connections at home.
        (self.state_dir / 'ip.log').unlink()
        call('apply')
        self.assertNotIn('rule del', (self.state_dir / 'ip.log').read_text())
        self.assertNotIn('rule add', (self.state_dir / 'ip.log').read_text())

        tables = self._nft_tables()
        self.assertIn('chain accept_to_internet { oifname "pwb0" counter accept', tables['fw4'])
        self.assertIn('iifname "pwb0" ip saddr 198.19.0.0/30', tables['fw4'])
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
        core = f'''[ "$1" != start ] || {{ : > "{self.state_dir}/tunnel"; echo running > "{self.state_dir}/last_core_host"; }}\n'''
        cases = (('nothing started', '', '', 'second', 'core_start_failed'), ('a guard without a tunnel', apply, '', 'second', 'core_start_failed'),
                 ('no page opens', apply, core, 'dead_tunnel', 'no_traffic'), ('started', apply, core, 'second', ''))
        for name, guard, tunnel, mode, error in cases:
            with self.subTest(name):
                stub = self._write_exec('init-procd', f'#!/bin/sh\n{guard}{tunnel}exit 0\n')
                self._write_exec('sleep', '#!/bin/sh\n[ "$1" = 1 ] || exec /bin/sleep "$1"\n')
                (self.state_dir / 'tunnel').unlink(missing_ok=True)
                env = self._env(PWB_SKIP_PROCD='0', PWB_INIT_SCRIPT=str(stub), FAKE_PROBE_MODE=mode)
                proc = subprocess.run(['sh', str(CTRL), 'connect'], env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True, timeout=30, check=False)
                state = json.loads((self.run_dir / 'state.json').read_text())
                connected = not error
                self.assertEqual((proc.returncode == 0, state['state'], state['error']),
                                 (connected, 'connected' if connected else 'error', error), proc.stderr)
                self.assertEqual(self._uci()['proxy_workbench_vpn.main.enabled'], '1' if connected else '0')
                self.assertEqual('proxy_workbench_vpn' in self._nft_tables(), connected)
                self.assertEqual(bool(self._rules()), connected)

    def _status(self, env):
        out = subprocess.run(['sh', str(CTRL), 'status'], env=env, stdout=subprocess.PIPE, text=True, check=True).stdout
        return json.loads(out)

    def _wait_for(self, env, state, error=''):
        for _ in range(150):
            status = self._status(env)
            if (status['runtime']['state'], status['runtime']['error']) == (state, error):
                return status
            time.sleep(0.1)
        self.fail(f'{state} {error} expected, got {status}')

    def test_after_a_reboot_the_watcher_finds_a_server_and_tells_what_happens(self):
        self._seed_signed_list()
        uci = self._uci()
        uci['proxy_workbench_vpn.main.enabled'] = '1'
        (self.state_dir / 'uci.json').write_text(json.dumps(uci), encoding='utf-8')
        env = self._env()
        self.assertEqual(self._status(env)['runtime']['state'], 'connecting')     # /var/run is empty after a reboot
        subprocess.run(['sh', str(LIBEXEC / 'firewall.sh'), 'apply', 'pwb0', '', '1', '0x100', '105'], env=env, check=True)
        watch = subprocess.Popen(['sh', str(CTRL), 'watch'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            status = self._wait_for(env, 'connected')
            self.assertEqual(status['runtime']['server_host'], '203.0.113.2')
            self.assertIn('-4 default dev pwb0 table 105', self._routes()['105'])
            # The protection was on, so the list came through the core and not around it.
            self.assertIn('probe.json', (self.state_dir / 'calls.log').read_text())

            # The core is gone. The answer is honest at once, the protection holds, and a new search follows.
            os.kill(int((self.run_dir / 'core.pid').read_text()), signal.SIGTERM)
            self._wait_for(env, 'reconnecting', 'tunnel_down')
            self.assertIn('proxy_workbench_vpn', self._nft_tables())
            self.assertTrue(self._rules())
            self._wait_for(env, 'connected')

            subprocess.run(['sh', str(CTRL), 'disconnect'], env=env, stdout=subprocess.DEVNULL, check=True)
            time.sleep(0.5)
            self.assertEqual((self._rules(), self._routes()), ([], {}))
            self.assertEqual(self._nft_tables(), {'fw4': 'table inet fw4 { }'})
            self.assertEqual(self._status(env)['runtime']['state'], 'disconnected')
        finally:
            watch.kill()
            watch.wait()

    def _call(self, *args, env=None, ok=True, **options):
        done = subprocess.run(['sh', str(CTRL), *args], env=env or self._env(), capture_output=True, text=True, timeout=60, check=False, **options)
        self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
        return done.stdout

    def _options(self, **values):
        uci = self._uci()
        uci.update({f'proxy_workbench_vpn.main.{name}': value for name, value in values.items()})
        (self.state_dir / 'uci.json').write_text(json.dumps(uci), encoding='utf-8')

    OWN = ('trojan://hidden-word@203.0.113.1:443?sni=one.example.org#Home%20DE\n'
           'ss://aes-256-gcm:hidden-word@203.0.113.7:443#Second way\n')

    def test_own_server_is_checked_used_and_never_shown(self):
        self._seed_signed_list()
        env, own = self._env(), self.tmp / 'own'
        # The first link does not answer here, the second one does and comes out in NL.
        checked = json.loads(self._call('server', 'check', env=env, input=self.OWN))
        self.assertEqual((checked['state'], checked['country'], checked['answers']), ('works', 'NL', 1))
        self.assertEqual([(one['name'], one['address'], one['type']) for one in checked['servers']],
                         [('Second way', '203.0.113.7:443', 'ss'), ('Home DE', '203.0.113.1:443', 'trojan')])
        self.assertFalse(own.exists())                          # A check alone keeps nothing and changes nothing.
        self.assertEqual((self._rules(), self._status(env)['enabled']), ([], False))
        self._call('server', 'use', env=env)
        self.assertEqual(stat.S_IMODE((own / 'own-server').stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(own.stat().st_mode), 0o700)
        self.assertEqual([path.name for path in self.run_dir.glob('own-*')], [])

        (self.state_dir / 'server_list.txt').unlink()           # No list is needed and no free server is asked.
        out = self._call('connect', env=env)
        status = self._status(env)
        self.assertEqual((status['runtime']['source'], status['runtime']['server_host'], status['runtime']['list_verified']),
                         ('own', '203.0.113.7', False))
        self.assertEqual((status['own']['saved'], status['own']['about']['country']), (True, 'NL'))
        self._call('server', 'forget', env=env, ok=False)       # A VPN that is on would go to strangers then.
        for path in self.run_dir.rglob('*'):
            if path.is_file() and 'hidden-word' in path.read_text():
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path)
        self.assertNotIn('hidden-word', out + json.dumps(checked) + json.dumps(status))
        self._call('disconnect', env=env)
        self.assertEqual([path for path in self.run_dir.rglob('*') if path.is_file() and 'hidden-word' in path.read_text()], [])
        self._call('server', 'forget', env=env)
        self.assertFalse(own.exists())

    def test_a_link_that_does_not_fit_says_why_and_keeps_nothing(self):
        for links, error in (('hello', 'link_unknown'), ('trojan://pw@192.168.1.1:443', 'link_home'),
                             ('trojan://pw@203.0.113.1:443?insecure=1', 'link_unsafe'), ('vmess://e30=', 'link_unsupported'),
                             ('trojan://pw@203.0.113.1:443', 'own_no_answer')):
            with self.subTest(links):
                checked = json.loads(self._call('server', 'check', ok=False, input=links))
                self.assertEqual((checked['state'], checked['error']), ('failed', error))
                self._call('server', 'use', ok=False)
        self.assertFalse((self.tmp / 'own').exists())

    def test_free_servers_follow_only_when_allowed_and_the_own_one_comes_back(self):
        self._seed_signed_list()
        own = self.tmp / 'own'
        own.mkdir()
        (own / 'own-server').write_text('trojan://pw@203.0.113.1:443#Mine\n')        # The one that does not answer.
        self._call('connect', ok=False)
        status = self._status(self._env())
        self.assertEqual((status['enabled'], status['runtime']['error']), (False, 'own_no_answer'))
        self.assertNotIn('203.0.113.2', (self.state_dir / 'calls.log').read_text())

        self._options(public_after='1')
        env = self._env(PWB_OWN_SECONDS='1')
        self._call('connect', env=env)
        self.assertEqual(self._status(env)['runtime']['source'], 'public')
        watch = subprocess.Popen(['sh', str(CTRL), 'watch'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            (own / 'own-server').write_text('trojan://pw@203.0.113.9:443#Mine\n')
            for _ in range(200):
                runtime = self._status(env)['runtime']
                if (runtime['source'], runtime['state']) == ('own', 'connected'):
                    break
                time.sleep(.1)
            self.assertEqual((runtime['server_host'], runtime['server_label']), ('203.0.113.9', 'Mine'))
            self.assertIn('proxy_workbench_vpn', self._nft_tables())
        finally:
            watch.kill()
            watch.wait()

    def test_devices_and_ports_change_nothing_until_they_are_chosen(self):
        """Without a choice no second table exists and the protection has no way around."""
        self._write_exec('dnsmasq', '#!/bin/sh\n')
        fw = [str(LIBEXEC / 'firewall.sh')]
        where = ['pwb0', '203.0.113.2', '1', '0x100', '105']
        env = self._env()

        def call(command, ok=True):
            done = subprocess.run(['sh', *fw, command, *where], env=env, capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode == 0, ok, done.stderr)

        (self.state_dir / 'tunnel').touch()
        call('apply')
        plain = self._nft_tables()
        self.assertNotIn('proxy_workbench_ways', plain)
        self.assertNotIn('ether saddr', plain['proxy_workbench_vpn'] + plain['fw4'])
        self.assertNotIn('ct mark', plain['proxy_workbench_vpn'])

        self._options(direct='02:00:00:AA:BB:CC=tv 02:00:00:aa:bb:cc $(reboot) 02:00:00:aa:bb:cd')
        call('check', ok=False)
        call('keep')
        call('check')
        tables = self._nft_tables()
        both = '{ 02:00:00:aa:bb:cc, 02:00:00:aa:bb:cd }'
        self.assertIn(f'ether saddr {both} accept', tables['proxy_workbench_vpn'])
        self.assertIn(f'ether saddr {both} meta mark set 0x100', tables['proxy_workbench_ways'])
        self.assertIn('redirect to :10853', tables['proxy_workbench_ways'])
        self.assertIn('meta skuid 1 ip daddr 192.0.2.53', tables['proxy_workbench_vpn'])
        self.assertNotIn('iifname { "wan0" }', tables['proxy_workbench_ways'])
        self.assertNotIn('reboot', json.dumps(tables))
        self.assertEqual(subprocess.run(['sh', *fw, 'names'], env=env, capture_output=True, text=True).stdout, '10853\n')
        # Without a tunnel the first look for a route would already refuse these questions.
        self.assertIn('-4 uidrange 1-1 to 192.0.2.53 ipproto udp dport 53 lookup main pref 10047', self._rules())

        uci = self._uci()
        uci.update({'firewall.a': 'rule', 'firewall.a.src': 'wan', 'firewall.a.target': 'ACCEPT', 'firewall.a.dest_port': '22 5000:5010',
                    'firewall.a.proto': 'tcp', 'firewall.b': 'rule', 'firewall.b.src': 'wan', 'firewall.b.dest': 'lan',
                    'firewall.b.target': 'ACCEPT', 'firewall.b.dest_port': '81', 'firewall.c': 'rule', 'firewall.c.src': 'lan',
                    'firewall.c.target': 'ACCEPT', 'firewall.c.dest_port': '82'})
        (self.state_dir / 'uci.json').write_text(json.dumps(uci))
        self._options(direct='', open_ports='1')
        call('check', ok=False)
        call('keep')
        call('check')
        tables = self._nft_tables()
        self.assertNotIn('ether saddr', tables['proxy_workbench_vpn'] + tables['proxy_workbench_ways'] + tables['fw4'])
        self.assertIn('iifname { "wan0" } ct direction original ct mark set', tables['proxy_workbench_ways'])
        self.assertEqual([rule for rule in self._rules() if rule.endswith('pref 10047')],
                         [f'-4 iif lo ipproto tcp sport {port} lookup main pref 10047' for port in ('22', '5000-5010')])
        # Only answers to what began outside may pass. Nothing that begins at home gets this mark.
        self.assertIn('ct direction reply ct mark & 0x40000000 != 0 accept', tables['proxy_workbench_vpn'])
        self.assertNotEqual(subprocess.run(['sh', *fw, 'names'], env=env, capture_output=True).returncode, 0)

        self._options(open_ports='0')
        call('keep')
        self.assertEqual(self._nft_tables(), plain)
        subprocess.run(['sh', *fw, 'remove', '0x100', '105'], env=env, check=True)
        self.assertEqual(self._nft_tables(), {'fw4': 'table inet fw4 { }'})

    def test_list_of_devices_and_the_choice(self):
        env = self._env()
        (self.state_dir / 'leases').write_text('1798599999 02:00:00:aa:bb:01 192.168.1.20 tv-box *\n'
                                               '1798599999 02:00:00:aa:bb:02 192.168.1.21 * *\n')
        (self.state_dir / 'neigh').write_text('192.0.2.1 dev wan0 lladdr 02:00:00:ff:ff:ff REACHABLE\n'
                                              '192.168.1.30 dev br-lan lladdr 02:00:00:aa:bb:03 STALE\n'
                                              '192.168.1.31 dev br-lan FAILED\n')
        uci = self._uci()
        uci.update({'dhcp.@dnsmasq[0].leasefile': str(self.state_dir / 'leases'), 'dhcp.cfg01': 'host',
                    'dhcp.cfg01.name': 'printer', 'dhcp.cfg01.mac': '02:00:00:AA:BB:03'})
        (self.state_dir / 'uci.json').write_text(json.dumps(uci))
        devices = json.loads(self._call('devices', env=env))
        self.assertEqual([(one['mac'][-2:], one['name'], one['address'], one['home'], one['direct']) for one in devices],
                         [('01', 'tv-box', '192.168.1.20', True, False), ('02', '', '192.168.1.21', True, False),
                          ('03', 'printer', '192.168.1.30', True, False)])
        self._call('device', '02:00:00:AA:BB:01', 'direct', 'tv-box', env=env)
        self._call('device', '02:00:00:aa:bb:09', 'direct', 'a name; reboot', env=env)
        self.assertEqual(self._uci()['proxy_workbench_vpn.main.direct'], '02:00:00:aa:bb:01=tv-box 02:00:00:aa:bb:09=anamereboot')
        gone = [one for one in json.loads(self._call('devices', env=env)) if one['direct']]
        self.assertEqual([(one['name'], one['home']) for one in gone], [('tv-box', True), ('anamereboot', False)])
        for one in ('02:00:00:aa:bb:01', '02:00:00:aa:bb:09'):
            self._call('device', one, 'vpn', env=env)
        self.assertNotIn('proxy_workbench_vpn.main.direct', self._uci())
        self._call('device', 'tv-box', 'direct', env=env, ok=False)

    def test_the_page_counts_the_ports_that_the_owner_has_opened(self):
        uci = self._uci()
        rules = {'a': ('redirect', {'src': 'wan', 'dest': 'lan', 'dest_port': '80'}), 'b': ('redirect', {'src': 'wan', 'enabled': '0'}),
                 'c': ('rule', {'src': 'wan', 'target': 'ACCEPT', 'dest_port': '68', 'name': 'Allow-DHCP-Renew'}),
                 'd': ('rule', {'src': 'wan', 'target': 'ACCEPT', 'dest_port': '22', 'name': 'ssh'}),
                 'e': ('rule', {'src': 'wan', 'target': 'ACCEPT', 'name': 'Allow-Ping'}), 'f': ('redirect', {'src': 'lan'})}
        for name, (kind, options) in rules.items():
            uci[f'firewall.{name}'] = kind
            uci.update({f'firewall.{name}.{key}': value for key, value in options.items()})
        (self.state_dir / 'uci.json').write_text(json.dumps(uci))
        self.assertEqual(self._status(self._env())['ports'], {'open': False, 'count': 2})

    def test_a_dead_server_shows_soon_when_devices_wait(self):
        """The next regular check is five minutes away here, and nobody looks at the page."""
        self._seed_signed_list()
        counters = self.tmp / 'net/pwb0/statistics'
        counters.mkdir(parents=True)

        def count(**values):
            for name, value in values.items():
                (counters / name).write_text(f'{value}\n')

        count(tx_packets=100, rx_packets=100, rx_bytes=90000)
        env = self._env(PWB_CHECK_SECONDS='300')
        self._call('connect', env=env)
        shown = self.run_dir / 'state.json'
        shown.unlink()
        watch = subprocess.Popen(['sh', str(CTRL), 'watch'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def state():
            return json.loads(shown.read_text())['state'] if shown.exists() else ''

        try:
            for _ in range(200):
                if state() == 'connected':
                    break
                time.sleep(.1)
            self.assertEqual(state(), 'connected')
            (self.state_dir / 'server_down').touch()
            began, sent = time.monotonic(), 100
            while time.monotonic() - began < 20 and state() == 'connected':
                sent += 2                                       # The devices ask, and nothing comes back.
                count(tx_packets=sent)
                time.sleep(.3)
            self.assertEqual(state(), 'reconnecting')
            self.assertGreater(time.monotonic() - began, 3)     # Not with every packet: the router has other work.
            self.assertIn('proxy_workbench_vpn', self._nft_tables())
        finally:
            watch.kill()
            watch.wait()

    def test_a_new_tunnel_without_its_route_is_not_called_connected(self):
        """A core that has just started anew has a tunnel, but nothing goes there before the watcher has put the route back."""
        self._seed_signed_list()
        env = self._env()
        self._call('connect', env=env)
        self.assertEqual(self._status(env)['runtime']['state'], 'connected')
        (self.state_dir / 'ip_routes.json').write_text('{}')
        runtime = self._status(env)['runtime']
        self.assertEqual((runtime['state'], runtime['error']), ('reconnecting', 'tunnel_down'))

    def test_countries_come_from_the_signed_list(self):
        self.cache_dir.mkdir()
        (self.cache_dir / 'verified-auto.txt').write_text(
            'ss://a@203.0.113.1:1#%F0%9F%87%BA%F0%9F%87%B8%20United%20States%2058%20ms%20%C2%B7%20Mbps\n'
            'ss://a@203.0.113.1:1#%F0%9F%87%AF%F0%9F%87%B5%20Japan%20GB\nss://a@203.0.113.1:1#no%20flag%20ZZ\n')
        self.assertEqual(json.loads(self._call('countries')), ['auto', 'JP', 'US'])

    def test_an_update_keeps_the_protection_and_the_server(self):
        self._seed_signed_list()
        env = self._env(PKG_UPGRADE='1')
        self._call('connect', env=env)
        before = self._nft_tables(), self._rules()
        subprocess.run(['sh', str(LIBEXEC / 'cleanup.sh'), 'prerm'], env=env, check=True)
        self.assertEqual((self._nft_tables(), self._rules()), before)
        self.assertTrue((self.run_dir / 'config.json').is_file())
        self.assertNotIn('init disable', (self.state_dir / 'calls.log').read_text())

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
        core = int((self.run_dir / 'core.pid').read_text())
        os.kill(core, 0)

        subprocess.run(['sh', str(LIBEXEC / 'cleanup.sh'), 'prerm'], env=env, check=True)
        for _ in range(100):
            if not (self.state_dir / 'last_core_host').exists():       # The stand-in removes it as its last act.
                break
            time.sleep(.05)
        else:
            self.fail(f'the core {core} is still running')
        subprocess.run(['sh', str(LIBEXEC / 'cleanup.sh'), 'postrm'], env=env, check=True)

        calls = (self.state_dir / 'calls.log').read_text()
        self.assertIn('init stop', calls)
        self.assertIn('init disable', calls)
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())
        self.assertEqual(self._rules(), [])
        self.assertEqual(self._routes(), {})
        self.assertFalse(self.run_dir.exists())
        self.assertFalse(self.cache_dir.exists())

    def test_json_escape_and_empty_state_produce_valid_json(self):
        env = self._env()
        tricky = r'a\bb\fc\"d\ '[:-1]
        self._options(core=tricky)
        status = self._status(env)
        self.assertEqual(status['core_pref'], tricky)

        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / 'state.json').write_text('', encoding='utf-8')
        status = self._status(env)
        self.assertEqual(status['runtime']['state'], 'disconnected')

    def test_firewall_check_resolvers_when_down_server_drift_direct_v6_and_custom_table(self):
        self._write_exec('dnsmasq', '#!/bin/sh\n')
        fw = str(LIBEXEC / 'firewall.sh')
        env = self._env()

        # 1. Provider resolver changes while tunnel is down must fail check and be dropped on keep.
        (self.state_dir / 'resolv').write_text('', encoding='utf-8')
        subprocess.run(['sh', fw, 'apply', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        subprocess.run(['sh', fw, 'check', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        (self.state_dir / 'resolv').write_text('nameserver 10.0.0.1\n', encoding='utf-8')
        res = subprocess.run(['sh', fw, 'check', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=False)
        self.assertNotEqual(res.returncode, 0, 'check must fail when resolver changed while tunnel is down')
        subprocess.run(['sh', fw, 'keep', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        self.assertIn('ip daddr 10.0.0.1 meta l4proto { tcp, udp } th dport 53 counter drop',
                      self._nft_tables()['proxy_workbench_vpn'])
        subprocess.run(['sh', fw, 'check', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)

        # 2. Server drift while tunnel is up must fail check and be restored on keep.
        (self.state_dir / 'tunnel').touch()
        subprocess.run(['sh', fw, 'apply', 'pwb0', '', '1', '0x100', '105'], env=env, check=True)
        res = subprocess.run(['sh', fw, 'check', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=False)
        self.assertNotEqual(res.returncode, 0, 'check must fail when guarded server host drifted')
        subprocess.run(['sh', fw, 'keep', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        self.assertIn('meta mark 0x100 ip daddr 203.0.113.2 accept', self._nft_tables()['proxy_workbench_vpn'])
        subprocess.run(['sh', fw, 'check', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)

        # 3. Direct device without open_ports must allow ct direction reply in output_guard.
        self._options(direct='02:00:00:aa:bb:cc=tv', open_ports='0')
        subprocess.run(['sh', fw, 'apply', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        guard_tbl = self._nft_tables()['proxy_workbench_vpn']
        output_chain = guard_tbl.split('chain output_guard', 1)[1]
        self.assertIn('ct direction reply ct mark & 0x40000000 != 0 accept', output_chain)

        # 4. Removing the last direct device while tunnel is down must clean fw4-input.nft.
        (self.state_dir / 'tunnel').unlink()
        subprocess.run(['sh', fw, 'apply', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        self.assertIn('ether saddr', self._nft_tables()['fw4'])
        self._options(direct='')
        subprocess.run(['sh', fw, 'keep', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        self.assertNotIn('ether saddr', self._nft_tables()['fw4'])

        # 5. Custom route_table is removed by `firewall.sh remove` with no args.
        self._options(route_table='106')
        (self.state_dir / 'ip_routes.json').write_text('{}', encoding='utf-8')
        subprocess.run(['sh', fw, 'apply', 'pwb0', '203.0.113.2', '1', '0x100', '106'], env=env, check=True)
        self.assertIn('106', self._routes())
        subprocess.run(['sh', fw, 'remove'], env=env, check=True)
        self.assertEqual(self._routes(), {})
        self._options(route_table='105')

        # 6. Quoted/multicast/zero direct entries.
        self._options(direct="'02:00:00:aa:bb:cc=Living Room' ff:ff:ff:ff:ff:ff 00:00:00:00:00:00")
        subprocess.run(['sh', fw, 'apply', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        guard_tbl = self._nft_tables()['proxy_workbench_vpn']
        self.assertIn('02:00:00:aa:bb:cc', guard_tbl)
        self.assertNotIn('ff:ff:ff:ff:ff:ff', guard_tbl)
        self.assertNotIn('00:00:00:00:00:00', guard_tbl)
        self._options(direct='')

        # 7. Exact `dev $tun_name` check (pwb01 must not satisfy pwb0).
        (self.state_dir / 'tunnel').touch()
        subprocess.run(['sh', fw, 'apply', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        (self.state_dir / 'ip_routes.json').write_text(json.dumps({'105': ['-4 default dev pwb01 table 105']}), encoding='utf-8')
        res = subprocess.run(['sh', fw, 'check', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=False)
        self.assertNotEqual(res.returncode, 0, 'check must reject route dev pwb01 when tun_name is pwb0')

    def test_own_server_edge_cases_busy_code_fe80_resolver_multicast_and_countries(self):
        env = self._env()
        own = self.tmp / 'own'
        own.mkdir()

        # 1. Own server without trailing newline.
        (self.state_dir / 'resolv').write_text('nameserver fe80::1\nnameserver 192.0.2.53\n', encoding='utf-8')
        (own / 'own-server').write_text('trojan://pw@203.0.113.7:443#NoNL', encoding='utf-8')
        self._call('connect', env=env)
        status = self._status(env)
        self.assertEqual((status['runtime']['state'], status['runtime']['server_host']), ('connected', '203.0.113.7'))

        # 2. fe80::1 skipped in favor of 192.0.2.53 for boot-dns.
        cfg = json.loads((self.run_dir / 'config.json').read_text(encoding='utf-8'))
        self.assertEqual(cfg['dns']['servers'][1]['server'], '192.0.2.53')

        # 3. Missing own-new during server try must not widen the firewall guard.
        (self.run_dir / 'own-new').unlink(missing_ok=True)
        subprocess.run(['sh', str(CTRL), 'server', 'try'], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        self.assertIn('meta mark 0x100 ip daddr 203.0.113.7 accept', self._nft_tables()['proxy_workbench_vpn'])

        # 4. Busy lock in server check returns exit code 2.
        lock_dir = self.run_dir / 'lock'
        lock_dir.mkdir(parents=True, exist_ok=True)
        (lock_dir / 'pid').write_text(f'{os.getpid()}\n', encoding='utf-8')
        try:
            busy = subprocess.run(['sh', str(CTRL), 'server', 'check'], env=env,
                                  input='trojan://pw@203.0.113.7:443#X\n',
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
            self.assertEqual(busy.returncode, 2, busy.stderr)
        finally:
            shutil.rmtree(lock_dir, ignore_errors=True)

        # 5. Multicast and zero MACs rejected by device command.
        self._call('device', '00:00:00:00:00:00', 'direct', env=env, ok=False)
        self._call('device', 'ff:ff:ff:ff:ff:ff', 'direct', env=env, ok=False)

        # 6. Invalid flag percent-sequence must not turn into AA.
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.cache_dir / 'verified-auto.txt').write_text(
            'ss://a@203.0.113.1:1#%F0%9F%87%A0%F0%9F%87%A0%20Fake\n', encoding='utf-8')
        countries = json.loads(self._call('countries', env=env))
        self.assertNotIn('AA', countries)

    def test_firewall_lock_prevents_keep_remove_race_without_flock(self):
        fw = str(LIBEXEC / 'firewall.sh')
        no_flock = self.tmp / 'router-no-flock'
        no_flock.mkdir()
        for name in os.listdir(_router_path()):
            if name != 'flock':
                (no_flock / name).symlink_to(Path(_router_path()) / name)
        env = self._env(PATH=str(self.bin_dir) + os.pathsep + str(no_flock))
        subprocess.run(['sh', fw, 'apply', 'pwb0', '203.0.113.2', '1', '0x100', '105'], env=env, check=True)
        keep = subprocess.Popen(['sh', fw, 'keep', 'pwb0', '203.0.113.2', '1', '0x100', '105'],
                                env=dict(env, FAKE_NFT_SLEEP='0.5'),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            time.sleep(0.15)
            subprocess.run(['sh', fw, 'remove', '0x100', '105'],
                           env=dict(env, FAKE_NFT_SLEEP='0'), check=True, timeout=15)
        finally:
            keep.wait(timeout=15)
        self.assertEqual(self._rules(), [])
        self.assertEqual(self._routes(), {})
        self.assertNotIn('proxy_workbench_vpn', self._nft_tables())


if __name__ == '__main__':
    unittest.main()
