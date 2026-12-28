"""Transient wizard runs, local onboarding and keyboard access to hidden tools."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as p
from proxy_workbench.proxies.sources import catalog as source_catalog
from tests.support import web_support as ws


class QuickStartWorker(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)
        self.settings = gui.defaults()
        self.target = dict(url='https://service.invalid/health', statuses=[200])

    def launch(self, settings, **options):
        with patch.object(gui.subprocess, 'Popen') as launch:
            launch.return_value.poll.return_value = 0
            launch.return_value.wait.return_value = 0
            self.app.start(dict(action='run', settings=settings, quick_start=True, **options))
            self.app._wait_thread.join(3)
            return launch.call_args.args[0]

    def test_worker_log_refuses_symlinks_and_can_be_reopened(self):
        log = self.home / 'gui-run.log'
        settings = dict(self.settings, targets=[self.target], want=20)
        if hasattr(os, 'O_NOFOLLOW'):
            other = self.home / 'other.txt'
            other.write_bytes(b'untouched')
            log.symlink_to(other)
            with patch.object(gui.subprocess, 'Popen') as launch, self.assertRaises(ValueError):
                self.app.start(dict(action='run', settings=settings, quick_start=True))
            launch.assert_not_called()
            self.assertIsNone(self.app.log_handle)
            self.assertEqual(other.read_bytes(), b'untouched')
            log.unlink()
        self.launch(settings)
        self.assertTrue(log.is_file())
        if os.name == 'posix':
            self.assertEqual(log.stat().st_mode & 0o777, 0o600)

    def test_quick_sources_intersect_saved_enabled_and_current_form_without_overwriting_files(self):
        selection = self.settings['source_selection']
        paused = source_catalog.DEFAULT_QUICK[0]
        selection['download_disabled_ids'] = [paused]
        saved = self.app.save(dict(self.settings, watch=60, denylist='192.0.2.1:8080'))
        settings_path = self.home / 'gui-settings.json'
        denylist_path = self.home / 'denylist.txt'
        before = settings_path.read_bytes(), denylist_path.read_bytes()
        active = [key for key in source_catalog.DEFAULT_QUICK if key != paused]
        permitted = source_catalog.migrate_settings(dict(saved, source_selection=dict(selection, selected_ids=active)))
        offered = permitted['sources'][1:] + ['https://new.invalid/list']
        command = self.launch(dict(saved, sources=offered, targets=[self.target], want=20))
        self.assertIn('--check-as-collected', command)
        self.assertIn('--cancel-on-goal', command)
        for option, expected in (('--watch', '0'), ('--deadline', '180'), ('--want', '20')):
            self.assertEqual(command[command.index(option) + 1], expected)
        self.assertEqual(json.loads((self.home / 'gui-sources.json').read_bytes()), permitted['sources'][1:])
        self.assertEqual((settings_path.read_bytes(), denylist_path.read_bytes()), before)

    def test_empty_selection_refuses_a_network_run_even_with_stale_form_data(self):
        self.app.save(dict(self.settings, sources=[], source_selection=dict(selected_ids=[])))
        with patch.object(gui.subprocess, 'Popen') as launch:
            with self.assertRaises(ValueError):
                self.app.start(dict(action='run', quick_start=True, quick_all_sources=True,
                                    settings=dict(self.settings, want=20)))
            launch.assert_not_called()

    def test_disabling_sources_cannot_be_undone_by_all_sources_or_an_old_tab(self):
        self.app.save(dict(self.settings, use_sources=False))
        with patch.object(gui.subprocess, 'Popen') as launch:
            for all_sources in (True, False):
                with self.assertRaises(ValueError):
                    self.app.start(dict(action='run', quick_start=True, quick_all_sources=all_sources,
                                        settings=dict(self.settings, want=20)))
            launch.assert_not_called()

    def check(self, *proxies, **options):
        """Run the real worker of a quick check over the given addresses. Every one of them works."""
        command = self.launch(dict(self.settings, targets=[self.target], proxies='\n'.join(proxies), use_sources=False,
                                   want=1, top=0, attempts=1, rate=0, prefilter=0), **options)
        output = io.StringIO()

        def client(proxy, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200)), trust_env=False)

        with patch.object(p, 'proxy_client', client), patch.object(p, 'normalize', p.normalize_custom), \
                redirect_stdout(output), redirect_stderr(output):
            code = __main__.main(command[command.index('run'):])
        self.assertEqual(code, 0, output.getvalue())
        return command

    def test_local_input_is_checked_and_the_published_generation_matches_progress(self):
        command = self.check('http://192.0.2.7:8080')
        self.assertIn('--no-sources', command)
        view = self.app.state()
        self.assertEqual(view['progress']['generation'], view['export']['generation'])
        self.assertEqual(view['export']['available'], 1)
        self.assertIn('proxies.txt', view['downloads'])
        self.assertFalse((self.home / 'gui-settings.json').exists())

    def test_a_search_for_the_core_does_not_end_with_socks4(self):
        old, usable = 'socks4://192.0.2.7:1080', 'http://192.0.2.8:8080'
        self.check(old)                         # Its fresh result would reach the next goal at once.
        self.check(old, usable, quick_no_socks4=True)
        rows = json.loads((self.home / 'exports' / 'ranked.json').read_bytes())
        self.assertIn(usable, {row['proxy'] for row in rows})


class QuickStartUI(unittest.TestCase):
    def test_script_is_external_and_all_controls_exist(self):
        page = ws.INDEX_HTML.read_text()
        source = gui.UI_ASSETS['/quick-start.js'][0].read_text()
        self.assertIn('src="/quick-start.js" defer', page)
        self.assertNotIn('innerHTML', source)
        self.assertNotIn('fetch(', source)
        for name in set(re.findall(r"\$\('([^']+)'\)", source)):
            self.assertEqual(page.count('id="' + name + '"'), 1, name)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_modes_redirects_explicit_start_and_only_current_results_can_be_copied(self):
        source = json.dumps(gui.UI_ASSETS['/quick-start.js'][0].read_text())
        ws.node_ok(ws.words_js('quickStart.') + 'const source = ' + source + ';\n' + HARNESS)


HARNESS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const turn = () => new Promise(resolve => setImmediate(resolve));
async function mount(existing={}, storage=new Map()) {
  const calls = [], nodes = {}, events = {}, copies = [];
  const $ = id => nodes[id] ??= {
    value:'', dataset:{}, textContent:'', attributes:{},
    setAttribute(k,v) {this.attributes[k]=v}, getAttribute(k) {return this.attributes[k]},
    removeAttribute(k) {delete this.attributes[k]}, hasAttribute(k) {return k in this.attributes},
    addEventListener(name,fn) {this[name]=fn}, reportValidity() {return true}, focus() {}
  };
  const nav = ['scan','results','gateway','mobile','sources','pools','keys','help'].map(tab => ({dataset:{tab}}));
  const state = {running:false, job:{}};
  const context = {
    $, state, currentTab:'scan', lang:'en', settings:{}, URL, presets:{quick:{attempts:1}},
    TARGET_PRESETS:[{name:'Telegram',url:'https://service.invalid/',statuses:[200]}],
    t:(key, values)=>wordsIn(context.lang)(key, values), poll:()=>{}, toast:()=>{}, getSettings:()=>({source_timeout:60,watch:10}),
    window:{confirm:()=>false}, navigator:{clipboard:{writeText:value=>copies.push(value)}},
    localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},
    document:{querySelectorAll:()=>nav,addEventListener:(name,fn)=>events[name]=fn},
    api:async (path, body)=>{
      calls.push({path,body});
      if (path==='/api/schedules') return existing;
      if (path==='/api/api-keys') return {bootstrapped:existing.keys};
      if (path==='/api/start') return {id:'wizard'};
      if (path==='/api/download/proxies.txt')
        return {ok:true,headers:{get:()=>42},text:async()=>'http://192.0.2.1:80\n'};
      if (path==='/api/state') return state;
      assert.fail(path);
    }
  };
  vm.runInNewContext(source,context);
  await turn();
  return {calls,events,context,$,state,copies,visible:()=>nav.filter(n=>!n.hidden).map(n=>n.dataset.tab)};
}
(async()=>{
  for (const existing of [{pools:[1]}, {schedules:[1]}, {keys:true}]) {
    const old=await mount(existing);
    assert.equal(old.visible().length,8);
    assert.ok(!old.$('quick-start').open);
    old.$('quick-goal').value='telegram';
    old.$('quick-count').value='20';
    await old.$('quick-form').submit({preventDefault(){}});
    assert.equal(old.visible().length,8);
  }
  const storage=new Map();
  const {$,state,events,context,copies,calls,visible}=await mount({},storage);
  assert.deepEqual(visible(),['scan','results','gateway','sources']);
  assert.ok($('quick-start').open);
  const names=new Set();
  for (const {code: language} of LANGS) {
    context.lang=language; events['pwb:language'](); names.add($('quick-heading').textContent);
  }
  assert.equal(names.size,24);
  context.lang='en';events['pwb:language']();
  let refused=false;
  events['pwb:tool']({detail:{tab:'keys'},preventDefault(){refused=true}});
  assert.equal(refused,true);
  context.window.confirm=()=>true;
  events['pwb:tool']({detail:{tab:'keys'}});
  assert.equal(visible().length,8);
  assert.equal((await mount({},storage)).visible().length,8);
  $('workspace-mode').click();
  assert.equal((await mount({},storage)).visible().length,4);
  $('quick-goal').value='site'; $('quick-goal').change();
  $('quick-url').value='file:///not-an-http-service';
  const submit=()=>$('quick-form').submit({preventDefault(){}});
  await submit();
  assert.ok(!calls.some(c=>c.body));
  $('quick-goal').value='telegram'; $('quick-goal').change();
  $('quick-count').value='20'; $('quick-countries').value='DE,NL';
  await submit();
  const start=calls.find(c=>c.path==='/api/start').body;
  assert.equal(start.quick_start,true);
  assert.equal(start.settings.want,20);
  assert.equal(start.settings.countries,'DE,NL');
  assert.equal(start.settings.protocol,'socks5');
  assert.equal(start.settings.watch,0);
  assert.equal(start.settings.targets[0].url,'https://service.invalid/');
  Object.assign(state,{running:true,job:{id:'wizard'},progress:{found:7}});
  events['pwb:state']();
  assert.match($('quick-status').textContent,/7 \/ 20/);
  assert.ok($('quick-output').hidden);
  Object.assign(state,{running:false,job:{id:'wizard',exit_code:0},progress:{generation:'new'},
    export:{generation:'new',published:true,available:1},downloads:['proxies.txt']});
  events['pwb:state'](); await turn();
  assert.equal($('quick-output').hidden,false);
  await $('quick-copy').click();
  assert.deepEqual(copies,['http://192.0.2.1:80']);
  state.export.generation='another-job';events['pwb:state']();
  assert.equal($('quick-output').hidden,true);
  assert.equal($('quick-list').value,'');
})().catch(err=>{console.error(err);process.exitCode=1;});
"""
