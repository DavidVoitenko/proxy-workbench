"""Structural launch budgets and repeat visits to the local UI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support import web_support as ws


class ImportBudget(unittest.TestCase):
    def probe(self, code):
        # Count our own modules only. Python and optional dependencies vary by platform.
        # Match the clean launch in measure_light even after another test enabled the VPN preview.
        env = dict(os.environ, PROXY_WORKBENCH_FETCH_URL='', PROXY_WORKBENCH_SYSTEM_PROXY='0',
                   PROXY_WORKBENCH_VPN_PREVIEW='0')
        run = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[2],
                             text=True, capture_output=True, timeout=60, env=env)
        self.assertEqual(run.returncode, 0, run.stderr)
        return set(run.stdout.splitlines())

    def test_double_click_and_flags_do_not_build_the_cli(self):
        names = self.probe("""
import sys
from proxy_workbench import __main__ as entry
for args, expected in (([], 'desktop'), (['--no-tray'], 'desktop'), (['--no-desktop'], 'interface')):
    assert entry.resolve(args)[0] == expected
from proxy_workbench.desktop import host
print(*(name for name in sys.modules if name.startswith('proxy_workbench.')), sep='\\n')
""")
        self.assertIn('proxy_workbench.desktop.host', names)
        self.assertLessEqual(len(names), 20)
        self.assertNotIn('proxy_workbench.proxies.checks.engine', names)
        self.assertNotIn('proxy_workbench.proxies.checks.geography.geo', names)

    def test_start_checks_httpx_without_importing_it(self):
        out = self.probe("""
import sys, types
from proxy_workbench import __main__ as entry
stub = types.ModuleType('proxy_workbench.desktop.host')
stub.main = lambda argv: 0
sys.modules['proxy_workbench.desktop.host'] = stub
assert entry._start('desktop', []) == 0
print('httpx' if 'httpx' in sys.modules else 'clean')
""")
        self.assertEqual(out, {'clean'})

    def test_web_import_budget(self):
        names = self.probe("""
import sys
from proxy_workbench.web import app
assert 'httpx' not in sys.modules
print(*(name for name in sys.modules if name.startswith('proxy_workbench.')), sep='\\n')
""")
        self.assertIn('proxy_workbench.web.app', names)
        self.assertLessEqual(len(names), 65)
        for forbidden in (
            'proxy_workbench.proxies.checks.engine',
            'proxy_workbench.proxies.own.desk',
            'proxy_workbench.proxies.export.service',
            'proxy_workbench.proxies.sources.importer',
            'proxy_workbench.base.storage.db',
            'proxy_workbench.web.api.server',
            'proxy_workbench.gateway.server',
            'proxy_workbench.desktop.host',
            'proxy_workbench.desktop.updates.desktop_catalog',
            'proxy_workbench.desktop.updates.desktop_windows',
            'proxy_workbench.proxies.checks.service_catalog',
        ):
            self.assertNotIn(forbidden, names)

    def test_make_server_first_screen_import_budget(self):
        names = self.probe("""
import sys, tempfile, threading
from http.client import HTTPConnection
from pathlib import Path
from proxy_workbench.web import app
with tempfile.TemporaryDirectory() as folder:
    server = app.make_server(Path(folder), 0, execute_jobs=False)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=10)
        conn.request('GET', '/')
        assert conn.getresponse().status == 200
        conn.close()
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=10)
        conn.request('GET', '/api/state', headers={'X-Workbench-Token': server.app.token})
        assert conn.getresponse().status == 200
        conn.close()
    finally:
        server.shutdown()
        server.app.close()
        server.server_close()
assert 'httpx' not in sys.modules
print(*(name for name in sys.modules if name.startswith('proxy_workbench.')), sep='\\n')
""")
        self.assertIn('proxy_workbench.web.app', names)
        self.assertLessEqual(len(names), 85)
        for forbidden in (
            'proxy_workbench.proxies.checks.engine',
            'proxy_workbench.proxies.own.desk',
            'proxy_workbench.gateway.server',
            'proxy_workbench.web.api.server',
            'proxy_workbench.proxies.providers.allowlist_desktop',
            'proxy_workbench.proxies.providers.replacement_schedule',
            'proxy_workbench.proxies.sources.proposal_sample',
            'proxy_workbench.network.trust_panel',
            'proxy_workbench.vpn.host_vpn_panel',
        ):
            self.assertNotIn(forbidden, names)


class LightPage(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL='', PROXY_WORKBENCH_SYSTEM_PROXY='0',
                                     PROXY_WORKBENCH_VPN_PREVIEW='0', HOME=str(self.home), USERPROFILE=str(self.home)))
        self.fixture = ws.ServerFixture(self.home)
        self.addCleanup(self.fixture.close)

    def test_one_source_document_per_snapshot(self):
        from proxy_workbench.web import app
        path = self.home / 'gui-sources.json'
        path.write_text('["https://example.org"]', encoding='utf-8')
        with patch.object(app, 'read_json', wraps=app.read_json) as reads:
            result = self.fixture.app.state()
        self.assertEqual(len(result['source_keys']), 1)
        self.assertEqual(sum(call.args[0] == path for call in reads.call_args_list), 1)
        path.write_text('[]', encoding='utf-8')
        self.assertEqual(self.fixture.app.state()['source_keys'], [])

    def test_disabled_services_are_loaded_only_on_demand(self):
        from proxy_workbench.web import app
        from proxy_workbench.web.api import server
        gui = self.fixture.app
        self.assertIsNone(gui.owner_fetch)
        self.assertFalse('export_reader' in vars(gui))
        self.assertIsNone(gui._personal)
        self.assertIsNone(gui._home_maintenance)
        self.assertIsNone(gui._replacement_schedule)
        self.assertIsNone(gui._direct_control)
        self.assertIs(gui._gateway_token, app._UNSET)
        self.assertIs(gui._proposal_samples, app._UNSET)
        gui.gateway_token = None
        self.assertIsNone(gui.gateway_token)
        gui.proposal_samples = None
        self.assertIsNone(gui.proposal_samples)
        self.assertIs(app.api, server)
        self.assertIsInstance(gui.export_reader, server.Exports)
        self.assertIs(gui.export_reader, gui.export_reader)
        # Lazy re-exports cache in module globals.
        from proxy_workbench.proxies.checks import engine
        self.assertIs(app.core, engine)
        self.assertIn('core', vars(app))

    def test_saved_private_db_starts_replacement_schedule_eagerly(self):
        from proxy_workbench.base import paths
        from proxy_workbench.web import app
        other = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (other / paths.PRIVATE_DB).write_bytes(b'')
        scheduled = app.App(other, execute_jobs=False)
        try:
            self.assertIsNotNone(scheduled._replacement_schedule)
        finally:
            scheduled.close()

    def test_a_file_is_written_while_another_thread_still_loads_the_scanner(self):
        """Its module stands in sys.modules from the first moment of the import. On a Mac 1 start of 16 ended with that."""
        import types
        from proxy_workbench.web.documents import atomic_write
        name = 'proxy_workbench.proxies.checks.engine'
        path = self.home / 'gui-address.json'
        with patch.dict(sys.modules, {name: types.ModuleType(name)}):
            atomic_write(path, '{"port": 1}')
        self.assertEqual(path.read_text('utf-8'), '{"port": 1}')

    def test_sidecar_caches_unchanged_json_and_invalidates_on_change(self):
        from proxy_workbench.web.documents import Sidecar
        path = self.home / 'sidecar.json'
        sidecar = Sidecar(path, {'items': []})
        self.assertEqual(sidecar.read(), {'items': []})
        sidecar.write({'items': [1]})
        first = sidecar.read()
        self.assertEqual(first, {'items': [1]})
        first['items'].append(99)
        with patch.object(Path, 'read_text', side_effect=OSError('unneeded read')):
            self.assertEqual(sidecar.read(), {'items': [1]})
        # Same size and mtime, but a different file (inode/ctime changes).
        replacement = self.home / 'sidecar-next.json'
        replacement.write_text('{"items":[2]}', encoding='utf-8')
        stamp = path.stat().st_mtime_ns
        os.utime(replacement, ns=(stamp, stamp))
        replacement.replace(path)
        self.assertEqual(sidecar.read(), {'items': [2]})
        sidecar.write({'items': [3]})
        self.assertEqual(sidecar.read(), {'items': [3]})
        path.write_text('{broken', encoding='utf-8')
        self.assertEqual(sidecar.read(), {'items': []})

    def test_index_page_cache_skips_reopen_and_invalidates_on_version_or_flag(self):
        from proxy_workbench.web import app
        ui = self.home / 'ui'
        ui.mkdir()
        (ui / 'index.html').write_text(
            '<html><head></head><body>__PRODUCT_VERSION__</body></html>', encoding='utf-8')
        (ui / 'style.css').write_bytes(b'')
        (ui / 'app.js').write_bytes(b'')
        # A newly written file on Windows can still acquire its final write time on close.
        for asset in ui.iterdir():
            os.utime(asset, (1700000000, 1700000000))
        with patch.object(app, 'ROOT', self.home):
            read = self.fixture.client.get
            first = read('/')
            self.assertEqual(first.status_code, 200)
            self.assertIn(app.PRODUCT_VERSION.encode(), first.content)
            with patch.object(Path, 'open', side_effect=OSError('unneeded read')) as reopen:
                again = read('/')
                reopen.assert_not_called()
                self.assertEqual(again.status_code, 200)
                self.assertEqual(again.content, first.content)
            with patch.object(app, 'PRODUCT_VERSION', '9.9.9'):
                bumped = read('/')
                self.assertIn(b'9.9.9', bumped.content)
            with patch.object(self.fixture.app, 'vpn_lab', object()):
                flagged = read('/')
                self.assertIn(b'/vpn-lab.js', flagged.content)
            (ui / 'index.html').write_text(
                '<html><head></head><body>updated</body></html>', encoding='utf-8')
            changed = read('/')
            self.assertIn(b'updated', changed.content)

    def test_static_revalidation_skips_io_but_not_replacement(self):
        from proxy_workbench.web import app
        path = self.home / 'fixture.js'
        path.write_bytes(b'original')
        with patch.dict(app.UI_ASSETS, {'/fixture.js': (path, 'text/javascript')}):
            read = self.fixture.client.get
            first = read('/fixture.js')
            headers = {'If-None-Match': first.headers['ETag']}
            with patch.object(Path, 'open', side_effect=OSError('unneeded read')):
                self.assertEqual(read('/fixture.js', headers=headers).status_code, 304)
            # Same length and mtime, but a different file.
            replacement = self.home / 'next.js'
            replacement.write_bytes(b'modified')
            stamp = path.stat().st_mtime_ns
            os.utime(replacement, ns=(stamp, stamp))
            replacement.replace(path)
            fresh = read('/fixture.js', headers=headers)
            self.assertEqual(fresh.content, b'modified')
            self.assertNotEqual(fresh.headers['ETag'], first.headers['ETag'])

    def test_static_size_bound_and_version_invalidation(self):
        from proxy_workbench.web import app
        with patch.object(app, 'ROOT', self.home):
            path = self.home / 'ui' / 'app.js'
            path.parent.mkdir()
            path.write_bytes(b'__PRODUCT_VERSION__')
            read = self.fixture.client.get
            tag = read('/app.js').headers['ETag']
            with patch.object(app, 'PRODUCT_VERSION', 'changed'):
                self.assertEqual(read('/app.js', headers={'If-None-Match': tag}).content, b'changed')
            with path.open('wb') as out:
                out.truncate(16 * 1024 * 1024 + 1)
            self.assertEqual(read('/app.js').status_code, 400)


COUNTRY_BOX = """
const assert = require('node:assert/strict');
let lang = 'en', lookups = 0, rows = 0;
const t = key => key, esc = value => value, getCountryFlag = () => '';
const element = () => ({
    classList:{add(){},remove(){},toggle(){}}, children:[], contains(){return false;},
    replaceChildren(){this.children=[];}, appendChild(child){this.children.push(child);},
    setAttribute(){}, addEventListener(){}, querySelector(){return null;},
    querySelectorAll(){return this.children.filter(c => c.className?.startsWith('country-item'));}
});
const document = {addEventListener(){}, createElement:element, querySelectorAll(){return [];}};
const $ = () => null;
const make = () => {
    const input = {...element(), value:''};
    const list = element();
    list.appendChild = item => { if (item.className?.startsWith('country-item')) rows++; list.children.push(item); };
    const root = element();
    root.querySelector = s => s === '.country-list-scroll' ? list : s === '.country-native-input' ? input : null;
    return new SmartCountryCombobox(root);
};
const original = getCountryName;
getCountryName = code => { lookups++; return original(code); };
const start = performance.now();
const a = make(), b = make();
console.log('Closed lists (ms, rows, names):', (performance.now()-start).toFixed(2), rows, lookups);
"""


def country_script():
    return (ws.js_slice('const COUNTRIES_LIST = [', 'let countriesComboboxInstance') +
            (ws.APP_JS.parent / 'country-combobox.js').read_text('utf-8') + COUNTRY_BOX)


class HiddenControls(unittest.TestCase):
    def test_country_lists_wait_for_open_and_follow_the_current_language(self):
        ws.node_ok(country_script() + """
assert.equal(rows, 0);
assert.equal(lookups, 0);
a.open();
assert.ok(rows >= COUNTRIES_LIST.length);
assert.ok(lookups <= 3 * COUNTRIES_LIST.length);
a.close();
const initial = rows;
a.targetInput.value = 'NL';
a.syncFromInput();
assert.equal(rows, initial);
lang = 'ru';
a.open();
const options = a.listScroll.querySelectorAll();
assert.ok(options.some(row => row.className.includes('selected') && row.innerHTML.includes(getCountryName('NL'))));
assert.ok(options.some(row => row.tabIndex === 0));
a.searchQuery = 'xyz-unknown';
a.renderList();
assert.equal(a.listScroll.children[0].textContent, 'geo.searchEmpty');
""")

    def test_hidden_tray_settings_pause_and_resume_without_losing_edits(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const listeners = {}, nodes = {}, timers = new Map();
let panel, requests = 0;
const node = () => ({children: [], append(...args) { this.children.push(...args); },
  setAttribute(){}, addEventListener(){}, closest(){ return {before(p){panel=p;}}; }});
global.document = {hidden:false, getElementById: key => nodes[key] ??= node(), createElement:node,
  addEventListener(name, fn){listeners[name]=fn;}};
global.currentTab='help';
global.uiLabel = key => key;
global.api = async () => {requests++; return {ok:true, supported:true, enabled:true, gateway:false,
    login_supported:true, autostart:true, status:'running', watch:true};};
global.clearTimeout = cb => timers.delete(cb);
global.setTimeout = cb => {timers.set(cb,true); return cb;};
require('./proxy_workbench/ui/tray-settings.js');
setImmediate(async () => {
    const tray = panel.children[0].children[0].children[0];
    tray.checked = false;
    assert.equal(timers.size,1);
    document.hidden = true;
    listeners.visibilitychange();
    assert.equal(timers.size,0);
    listeners['pwb:tab']();
    assert.equal(requests,1);
    document.hidden = false;
    await listeners.visibilitychange();
    assert.equal(requests,2);
    assert.equal(tray.checked,false);
    assert.equal(timers.size,1);
});
""")

    def test_hidden_version_notice_pauses_and_resumes(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const listeners = {}, nodes = {}, timers = new Map();
let calls = 0;
const node = () => ({children: [], dataset:{}, classList:{add(){},remove(){},toggle(){}},
  append(...args){this.children.push(...args);}, replaceChildren(...args){this.children=args;},
  setAttribute(){}, addEventListener(){}, closest(){return null;}, querySelector(){return null;},
  remove(){}, prepend(){}, before(){}, after(){}});
global.document = {hidden:false, body:node(), getElementById: key => nodes[key] ??= node(),
  createElement:node, querySelector(){return null;}, addEventListener(name, fn){listeners[name]=fn;}};
global.window = {};
global.location = {search:'', hash:''};
global.currentTab = 'help';
global.uiLabel = key => key;
global.t = key => key;
global.api = async () => {calls++; return {enabled:true, current_version:'1.0.0', checking:false,
  available:false, skipped_version:'', version:'', notes:'', url:'', error:''};};
global.clearTimeout = cb => timers.delete(cb);
global.setTimeout = cb => {timers.set(cb, true); return cb;};
require('./proxy_workbench/ui/version-notice.js');
setImmediate(async () => {
    assert.equal(calls, 1);
    assert.equal(timers.size, 1);
    document.hidden = true;
    listeners.visibilitychange();
    assert.equal(timers.size, 0);
    document.hidden = false;
    await listeners.visibilitychange();
    assert.equal(calls, 2);
    assert.equal(timers.size, 1);
});
""")

    def test_hidden_own_proxies_watch_pauses_and_resumes(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const listeners = {}, nodes = {}, timers = new Map();
let calls = 0, observerCb = null;
const node = () => ({children:[], value:'5', dataset:{}, classList:{add(){},remove(){},toggle(){}},
  append(...args){this.children.push(...args);}, replaceChildren(...args){this.children=args;},
  setAttribute(){}, addEventListener(){}, closest(){return node();}, parentElement:null});
const root = node();
nodes['own-watch'] = root;
global.window = {};
global.document = {hidden:false, body:node(), getElementById: key => nodes[key] ?? null, createElement:node,
  querySelector(){return {};}, addEventListener(name, fn){listeners[name]=fn;}};
global.IntersectionObserver = class { constructor(cb){observerCb=cb;} observe(){} };
global.uiLabel = key => key;
global.t = key => key;
global.api = async () => {calls++; return {ok:true, many:{watch:{minutes:5, least:1, running:false, messages:true}}};};
global.clearTimeout = cb => timers.delete(cb);
global.setTimeout = cb => {timers.set(cb, true); return cb;};
require('./proxy_workbench/ui/own-proxies.js');
setImmediate(async () => {
    observerCb([{isIntersecting:true}]);
    await new Promise(r => setImmediate(r));
    assert.equal(calls, 1);
    assert.equal(timers.size, 1);
    document.hidden = true;
    listeners.visibilitychange();
    assert.equal(timers.size, 0);
    document.hidden = false;
    listeners.visibilitychange();
    await new Promise(r => setImmediate(r));
    assert.equal(calls, 2);
    assert.equal(timers.size, 1);
});
""")

    def test_hidden_exit_rotation_pauses_and_resumes(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const listeners = {}, nodes = {}, timers = new Map();
let calls = 0;
const node = () => ({children:[], dataset:{}, value:'', checked:false, hidden:false, disabled:false, textContent:'',
  classList:{add(){},remove(){},toggle(){}}, contains(){return false;},
  append(...args){this.children.push(...args);}, replaceChildren(...args){this.children=args;},
  setAttribute(){}, addEventListener(){}, closest(){return null;}, before(){}, after(){}});
const card = node();
nodes['gateway-lan'] = card;
global.window = {};
global.Option = class { constructor(text, value){this.text=text; this.value=value;} };
global.document = {hidden:false, activeElement:null, body:node(), getElementById: key => nodes[key] ??= node(),
  createElement:node, querySelector(){return card;}, addEventListener(name, fn){listeners[name]=fn;}};
global.currentTab = 'gateway';
global.uiLabel = key => key;
global.t = key => key;
global.fmt = String;
global.api = async () => {calls++; return {state:{tiers:{}, refusals:{}, switches:0, resting:0},
  settings:{enabled:true, order:['public']}, own:{exits:[]}, links:[]};};
global.clearTimeout = cb => timers.delete(cb);
global.setTimeout = cb => {timers.set(cb, true); return cb;};
require('./proxy_workbench/ui/exit-rotation.js');
setImmediate(async () => {
    assert.equal(calls, 1);
    assert.equal(timers.size, 1);
    document.hidden = true;
    listeners.visibilitychange();
    assert.equal(timers.size, 0);
    document.hidden = false;
    listeners.visibilitychange();
    await new Promise(r => setImmediate(r));
    assert.equal(calls, 2);
    assert.equal(timers.size, 1);
});
""")

    def test_hidden_group_ports_pauses_and_resumes(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const listeners = {}, nodes = {}, timers = new Map();
let calls = 0;
const node = () => ({children:[], dataset:{}, value:'', checked:false, hidden:false, disabled:false, textContent:'',
  classList:{add(){},remove(){},toggle(){}}, contains(){return false;},
  append(...args){this.children.push(...args);}, replaceChildren(...args){this.children=args;},
  setAttribute(){}, addEventListener(){}, closest(){return null;}, querySelector(){return null;},
  querySelectorAll(){return [];}, firstElementChild:null, after(){}, before(){}});
global.Option = class { constructor(text, value){this.text=text; this.value=value;} };
global.document = {hidden:false, activeElement:null, body:node(),
  getElementById: key => nodes[key] ??= node(), createElement:node,
  querySelector(){return null;}, addEventListener(name, fn){listeners[name]=fn;}};
global.window = {PWBAntidetect:{open(){}}};
global.currentTab = 'gateway';
global.uiLabel = key => key;
global.t = key => key;
global.fmt = String;
global.esc = String;
global.api = async () => {calls++; return {groups:[{id:'g1', running:true, port:9001}],
  pools:[], protocols:[], profiles:[], collections:[], countries:[]};};
global.clearTimeout = cb => timers.delete(cb);
global.setTimeout = cb => {timers.set(cb, true); return cb;};
require('./proxy_workbench/ui/group-ports.js');
setImmediate(async () => {
    assert.equal(calls, 1);
    assert.equal(timers.size, 1);
    document.hidden = true;
    listeners.visibilitychange();
    assert.equal(timers.size, 0);
    document.hidden = false;
    listeners.visibilitychange();
    await new Promise(r => setImmediate(r));
    assert.equal(calls, 2);
    assert.equal(timers.size, 1);
});
""")
