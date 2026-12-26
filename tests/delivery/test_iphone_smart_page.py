# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the iPhone page handlers without fetching a list or opening a VPN."""
import json
from pathlib import Path
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support import web_support as web


DOCS = Path(__file__).resolve().parents[2] / 'docs'


class SmartPage(unittest.TestCase):
    def test_change_profile_and_return_without_network(self):
        template = (DOCS / '_layouts/iphone.html').read_text()
        self.assertIn('id="ip-smart" type="checkbox"', template)
        texts = loads_own_texts((DOCS / '_data/iphone.yml').read_bytes())
        for lang in ('ru', 'en'):
            self.assertIn('Groups', texts[lang]['smart_groups'])
            self.assertIn('Mode', texts[lang]['smart_groups'])
        js = (DOCS / 'iphone.js').read_text()
        web.node_ok('const script = ' + json.dumps(js) + ';\n' + r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
function page(lang, browser, query = '', telegram = false) {
  function element(dataset = {}) {
    return {dataset, classList: {add(){}, toggle(){}}, style:{setProperty(){}},
      addEventListener(event, fn) { this[event] = fn; },
      setAttribute(key, value) { this[key] = value; }, getAttribute(key) { return this[key]; }};
  }
  const main = element({lang});
  const apps = ['sing-box','clash-mi','karing','hiddify','happ'].map(app => element({app}));
  const ids = {};
  const document = {documentElement:element(), querySelector: key => key === 'main.iphone-page' ? main : null,
    querySelectorAll: () => apps, getElementById: key => ids[key] ??= element()};
  const location = new URL('https://local.test/iphone.html' + query);
  const window = element();
  if (telegram) window.TelegramWebviewProxy = {postEvent(){}};
  vm.runInNewContext(script, {document, location, window, history:{}, URL, URLSearchParams, navigator:{language:browser}});
  const toggle = flag => { ids['ip-smart'].checked = flag; ids['ip-smart'].change(); };
  return {ids, apps, toggle, address: () => ids['ip-address'].textContent};
}
const root = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/';
for (const [lang, browser, target] of [['ru','fr-FR','ru'],['en','zh-Hans','zh-CN'],['en','pt-BR','pt'],['en','../../bad','en']]) {
  const {ids, apps, toggle, address} = page(lang,browser);
  const original = ids['ip-add'].href;
  assert.equal(address(),root+'iphone.json');
  toggle(true);
  assert.equal(address(),root+'servers/iphone.'+target+'.json');
  assert.equal(new URL(ids['ip-add'].href).searchParams.get('url'),address());
  apps[1].click();
  assert.equal(address(),root+'servers/iphone.'+target+'.yaml');
  apps[2].click();
  assert(ids['ip-smart-box'].hidden);
  assert.equal(address(),root+'iphone.json');
  apps[0].click();
  ids['ip-country'].value = 'DE';
  ids['ip-country'].change();
  assert.equal(address(),root+'servers/DE.json');
  ids['ip-country'].value = 'ALL';
  ids['ip-country'].change();
  toggle(false);
  assert.equal(ids['ip-add'].href, original);
}
const tg = page('en','ja-JP','',true);
tg.toggle(true);
const handoff = new URL(tg.ids['ip-add'].href);
assert.equal(handoff.searchParams.get('groups'),'ja');
assert.equal(page('en','en',handoff.search).address(),tg.address());
assert.equal(page('en','en','?step=open&groups=../trick').address(),root+'iphone.json');
""")
