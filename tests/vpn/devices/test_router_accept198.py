"""Public CLI and opt-in upstream manual imports. See docs/gateway/router-profile.md for source pins."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from proxy_workbench.vpn.devices.bundle_check import _isolation
from tests.vpn import test_router182 as base
from tests.network import test_router_https196 as tls


class AddressSafety(unittest.TestCase):
    setUp = base.Passwall2.setUp
    cli = base.Passwall2.cli
    write = base.Passwall2.write

    def test_numeric_names_are_rejected_even_beyond_limit(self):
        for target in ('passwall2', 'homeproxy'):
            names = ['127.1', '12345', '010.0.0.1']
            if target == 'homeproxy':
                names.extend(['0x7f000001', 'site.12', 'site.0x', 'site.0xff'])
            for name in names:
                with self.subTest(target=target, name=name):
                    self.write([self.links[0], f'http://{name}:80'])
                    self.cli('--target', target, '--max-exits', '1', '--preview-refresh',
                             error=f'{target}_ambiguous_address')
                    self.assertFalse(self.out.exists())
                    self.assertFalse(self.state.exists())

    def test_passwall_file_without_tls_does_not_inherit_browser_rules(self):
        self.write(['http://site.12:80#PWB%2001'])
        base.Passwall2.measure(self, [1])
        self.assertEqual(self.cli('--measurements', str(self.checks), '--preview')['exits'], 1)

    def test_canonical_addresses_are_not_numeric_names(self):
        self.write(['https://192.0.2.3:443', 'http://123.invalid:80', self.links[1]])
        for target in ('homeproxy', 'passwall2'):
            out = str(self.source.parent / target)
            self.assertEqual(self.cli('--target', target, '--output', out, '--preview-refresh')['exits'], 3)


_SOURCES = os.environ.get('PROXY_WORKBENCH_TEST_ROUTER_SOURCES')
_DIGESTS = {
    # immortalwrt/homeproxy fadaa676104f59ff6ace480a780a258d846d0aec
    'node.js': '530ddef8b8d46c657b0698103db3ac4033a541e9c0421d263cc996059c18221f',
    # Openwrt-Passwall/openwrt-passwall2 16297c037ff35ef8e3e2295aafeb33276234c383
    'api.lua': '8ca1a75754978fb33a6e43ab0e22f8c48eba3992ec9b354e0e39a5ba400f910d',
    'subscribe.lua': 'd61f186336e0f600ff1243a536b4be5a73f79bbef47e2fb02ac6844476b6b3da',
    'clash_subconverter.lua': '120029eb52f30a9a094c1dacb3bbc8cc023c45c732da03bba98e011b6e433ffa',
    # openwrt/luci eaef67d4d58af31a11921c70f887b542a2b7654e
    'datatypes.lua': 'ec4b3ac686e0f49b3859c783245ce5ebf3dd6272af9bed84cd0d8105e50b9177',
}

# Execute the upstream parser and the Import button handler with in-memory LuCI controls.
_HOME = r"""
'use strict';
const fs = require('node:fs'), crypto = require('node:crypto');
const source = fs.readFileSync('node.js', 'utf8');
const input = fs.readFileSync(0, 'utf8');
const data = ['homeproxy'], features = {}, rows = [], ss = {map:{}};
const hp = {calcStringMD5: s => crypto.createHash('md5').update(s).digest('hex')};
const uci = {
    get: (_, section, key) => key === 'allow_insecure' ? process.argv[2] : null,
    add: (_, kind, sid) => {
        if (kind !== 'node' || rows.some(r => r.sid === sid)) throw Error('unexpected section');
        const row = {sid};
        rows.push(row);
        return row;
    },
    set: (_, row, key, value) => row[key] = value,
    save: () => { console.log(JSON.stringify(rows)); return Promise.resolve(); }
};
const noop = () => {}, _ = s => s, E = noop;
let click;
const ui = {
    Textarea: class {render() {} getValue() {return input;}},
    showModal: noop, hideModal: noop, addNotification: noop,
    createHandlerFn: (_, handler) => click = handler
};
const L = {bind: () => noop, ui};
String.prototype.format = function() {return this;};
const parser = source.slice(source.indexOf('function parseShareLink('), source.indexOf('function renderNodeSettings('));
const handler = source.slice(source.indexOf('ss.handleLinkImport ='), source.indexOf('ss.renderSectionAdd ='));
eval(parser + '\n' + handler);
ss.handleLinkImport();
click();
"""

# Run the complete "add" command. Model only firmware services, core presence and the
# native luci.ip checks for our two fixture IPs. The optional lyaml module is absent.
_PASSWALL = r"""
assert(_VERSION == "Lua 5.1")
local core = arg[1]
local function noop() end
local function yes() return true end
local function identity(s) return s end
local lock = {lock=yes, write=noop, seek=noop, close=noop}
local rows, saved = {}, false
local uci = {get=noop, foreach=noop, revert=noop, save=noop, commit=function() saved=true end}
function uci:section(config, kind, sid, row)
    assert(config == "passwall2" and kind == "nodes")
    table.insert(rows, row)
end
package.path, package.cpath = "", ""
local mods = package.loaded
mods["nixio"] = {open_flags=noop, open=function() return lock end}
mods["nixio.fs"], mods["nixio.util"] = {}, {}
mods["luci.ip"] = {IPv4=function(v) return v=="192.0.2.3" end, IPv6=function(v) return v=="2001:db8::1" end}
mods["luci.model.uci"] = {cursor=function() return uci end}
mods["luci.util"], mods["luci.jsonc"], mods["luci.passwall2.com"] = {}, {}, {}
mods["luci.i18n"] = {setlanguage=noop, translate=identity, translatef=identity}
mods["luci.sys"] = {call=function() return 0 end}
dofile("datatypes.lua")
dofile("api.lua")
luci.sys = mods["luci.sys"]
local api = mods["luci.passwall2.api"]
api.log, api.gen_random_char, api.is_finded = noop, noop, noop
api.finded_com = function(name) return name == core end
local load = loadfile
loadfile = function(path)
    assert(path == "/usr/share/passwall2/clash_subconverter.lua")
    return load("clash_subconverter.lua")
end
io.open = function(path, mode)
    assert(path == "/tmp/links.conf" and mode == "r")
    return io.stdin
end
arg = {"add", "default"}
dofile("subscribe.lua")
assert(saved)
for _,n in ipairs(rows) do
    print(n.remarks, n.protocol, n.address, n.port, n.username or "", n.password or "",
          n.tls, n.tls_allowInsecure or "", n.type)
end
"""


def _import(payload, target, option):
    program, script, driver = (('node', 'driver.js', _HOME) if target == 'homeproxy'
                               else ('lua5.1', 'driver.lua', _PASSWALL))
    executable = shutil.which(program)
    if not executable:
        raise RuntimeError(f'Missing {program}')
    with tempfile.TemporaryDirectory() as tmp:
        for name, digest in _DIGESTS.items():
            raw = (Path(_SOURCES) / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(f'Unexpected upstream digest for {name}')
            (Path(tmp) / name).write_bytes(raw)
        (Path(tmp) / script).write_text(driver, encoding='utf-8')
        return subprocess.check_output([*_isolation(), executable, script, option], input=payload,
                                       env={'HOME': tmp, 'TMPDIR': tmp}, cwd=tmp, timeout=8).decode()


@unittest.skipUnless(_SOURCES, 'offline upstream sources required')
class ManualImports(unittest.TestCase):
    cli = base.Passwall2.cli
    write = base.Passwall2.write
    observe = tls.RouterTLS.observe
    enable = tls.RouterTLS.enable
    serving = tls.RouterTLS.serving
    fetch = tls.RouterTLS.fetch

    def verify_import(self, target, payload, expected):
        if target == 'homeproxy':
            rows = json.loads(_import(payload, target, '0'))
            actual = [(r['label'], r['type'], r['address'], r['port'], r['username'] or '',
                       r['password'] or '', r.get('tls', '0')) for r in rows]
            self.assertEqual(actual, expected)
            for row in rows:
                self.assertEqual(row.get('tls_insecure', '0'), '0')
                if row['type'] == 'socks':
                    self.assertEqual(row['socks_version'], '5')
        else:
            for core, name in (('sing-box', 'sing-box'), ('xray', 'Xray')):
                rows = _import(payload, target, core).splitlines()
                self.assertEqual([tuple(row.split('\t')) for row in rows],
                                 [(*fields, '0' if fields[-1] == '1' else '', name) for fields in expected])

    def test_upstream_numeric_name_rewrite(self):
        rows = json.loads(_import(b'http://127.1:80#PWB%2001\n', 'homeproxy', '0'))
        self.assertEqual(rows[0]['address'], '127.0.0.1')

    def test_private_cli_file_and_escaped_credentials(self):
        base.Passwall2.setUp(self)
        self.write([self.links[0], self.links[1], 'http://192.0.2.3:80'])
        self.args.extend(['--include-credentials', '--confirm-credentials'])
        for target in ('passwall2', 'homeproxy'):
            with self.subTest(target=target):
                if target == 'passwall2':
                    token = self.cli('--preview')['preview_token']
                    self.cli('--save', '--confirm-preview', token)
                else:
                    self.out = self.out.with_name('home.txt')
                    self.cli('--target', target, '--output', str(self.out))
                payload = self.out.read_bytes()
                self.verify_import(target, payload, [
                    ('PWB 01', 'http', 'first.invalid', '9443', 'LOGIN+', 'PASS?@#:%', '1'),
                    ('PWB 02', 'socks', '2001:db8::1', '1080', '', '', '0'),
                    ('PWB 03', 'http', '192.0.2.3', '80', '', '', '0'),
                ])
                if target == 'homeproxy':
                    self.assertEqual(json.loads(_import(payload, target, '1'))[0]['tls_insecure'], '1')

    def check_downloads(self, target):
        tls.RouterTLS.setUp(self)
        self.enable(target)
        with self.serving():
            status, first, _ = self.fetch()
            self.assertEqual(status, 200)
            self.observe(0, 750, age=1)
            self.session.next_read = 0
            status, second, _ = self.fetch()
            self.assertEqual(status, 200)
        self.verify_import(target, first, [('PWB 01', 'http', 'first.invalid', '9443', '', '', '1')])
        self.verify_import(target, second, [('PWB 01', 'http', 'second.invalid', '8143', '', '', '0')])

    def test_homeproxy_downloads_after_reranking(self):
        self.check_downloads('homeproxy')

    def test_passwall_downloads_after_reranking(self):
        self.check_downloads('passwall2')
