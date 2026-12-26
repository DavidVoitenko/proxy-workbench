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
        run = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[2],
                             text=True, capture_output=True, timeout=60, check=True)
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
        self.assertLessEqual(len(names), 25)
        self.assertNotIn('proxy_workbench.proxies.checks.engine', names)
        self.assertNotIn('proxy_workbench.proxies.checks.geography.geo', names)

    def test_web_import_budget(self):
        names = self.probe("""
import sys
from proxy_workbench.web import app
print(*(name for name in sys.modules if name.startswith('proxy_workbench.')), sep='\\n')
""")
        self.assertIn('proxy_workbench.web.app', names)
        self.assertLessEqual(len(names), 220)
        self.assertNotIn('proxy_workbench.web.api.server', names)
        self.assertNotIn('proxy_workbench.desktop.updates.desktop_catalog', names)
        self.assertNotIn('proxy_workbench.desktop.updates.desktop_windows', names)
        self.assertNotIn('proxy_workbench.proxies.checks.service_catalog', names)


class LightPage(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL='', PROXY_WORKBENCH_SYSTEM_PROXY='0',
                                     HOME=str(self.home)))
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
        self.assertIs(app.api, server)
        self.assertIsInstance(gui.export_reader, server.Exports)
        self.assertIs(gui.export_reader, gui.export_reader)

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
