# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the iPhone page handlers without fetching a list or opening a VPN."""
import json
from pathlib import Path
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support import web_support as web


DOCS = Path(__file__).resolve().parents[2] / 'docs'


class SmartPage(unittest.TestCase):
    def test_every_language_names_the_buttons_of_sing_box(self):
        """Labels of sing-box 1.14. The app speaks English, Russian, Persian and Chinese."""
        english = dict(import_=('Import', 'Create'), first=('Install Network Extension',),
                       ondemand=('Settings', 'On Demand Rules', 'Always On'))
        own = {'ru': dict(import_=('Импорт', 'Создать'), first=('Установить сетевое расширение', 'код-пароль'),
                          ondemand=('Настройки', 'Запуск по требованию', 'Всегда запускать')),
               'zh-CN': dict(import_=('导入', '创建'), first=('安装网络扩展',), ondemand=('设置', '按需启动', '始终启动'))}
        texts = loads_own_texts((DOCS / '_data/iphone.yml').read_bytes())
        self.assertEqual(len(texts), 24)
        for lang, words in texts.items():
            labels = own.get(lang, english)
            suffix = '' if lang == 'en' else '.' + lang
            guides = [(DOCS / f'start/{name}{suffix}.md').read_text(encoding='utf-8')
                      for name in ('iphone-auto-switch', 'iphone-without-computer', 'iphone-home-screen', 'iphone-telegram')]
            with self.subTest(lang=lang):
                for key, names in labels.items():
                    line = words['singbox_' + key.rstrip('_')]
                    self.assertIn('sing-box', line)
                    for name in names:
                        self.assertIn(name, line)
                self.assertIn('▶\ufe0e', words['singbox_start'])
                self.assertTrue(words['smart_failed'] and words['step3_check'])
                # sing-box saves its own setting at every start and drops the switch made in the iPhone settings.
                self.assertNotIn('sing-box', words['step3_ondemand_text'])
                for guide in guides:
                    self.assertIn(f"**{labels['first'][0]}**", guide)
                    self.assertIn('▶\ufe0e', guide)
                for name in labels['ondemand']:
                    self.assertIn(f'**{name}**', guides[0])

    def test_steps_follow_the_chosen_app(self):
        page = (DOCS / '_layouts/iphone.html').read_text(encoding='utf-8')
        for name in ('import', 'first', 'start'):
            self.assertEqual(page.count('{{ p.singbox_' + name + ' }}'), 2)  # both the page and the Safari handoff
        self.assertIn('{{ p.smart_failed }}', page)
        home = (DOCS / '_layouts/my.html').read_text(encoding='utf-8')
        self.assertIn('{{ ip.singbox_import }}', home)
        self.assertIn('{{ ip.singbox_first }}', home)

    def test_change_profile_and_return_without_network(self):
        template = (DOCS / '_layouts/iphone.html').read_text()
        self.assertIn('id="ip-smart" type="checkbox"', template)
        texts = loads_own_texts((DOCS / '_data/iphone.yml').read_bytes())
        for lang in ('ru', 'en'):
            self.assertIn('Groups', texts[lang]['smart_groups'])
            self.assertIn('Mode', texts[lang]['smart_groups'])
        js = (DOCS / 'iphone.js').read_text()
        web.node_ok('const script = ' + json.dumps(js) + ';\nconst words = ' + json.dumps(texts['en']) + ';\n' + r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const present = {json: {countries: ['DE']}, yaml: {countries: ['ES']}};
function page(lang, browser, query = '', telegram = false, manifest = present, age = 0) {
  function element(dataset = {}) {
    return {dataset, classList: {add(){}, remove(){}, toggle(){}, contains(){return false;}}, style:{setProperty(){}},
      addEventListener(event, fn) { this[event] = fn; },
      removeEventListener(event) { delete this[event] }, removeAttribute(key) { delete this[key] },
      setAttribute(key, value) { this[key] = value; }, getAttribute(key) { return this[key]; }, replaceChildren(){}};
  }
  const main = element({lang});
  const apps = ['sing-box','clash-mi','karing','hiddify','happ'].map(app => element({app}));
  const ids = {};
  const document = {...element(), documentElement:element(), querySelector: key => key === 'main.iphone-page' ? main : null,
    querySelectorAll: () => apps, getElementById: key => ids[key] ??= element()};
  const location = new URL('https://local.test/iphone.html' + query);
  const window = element();
  if (telegram) window.TelegramWebviewProxy = {postEvent(){}};
  ids['iphone-i18n'] = {textContent: JSON.stringify(words)};
  const requests = [];
  const fetch = async (url, opts) => {
    requests.push(url);
    assert.equal(opts.credentials, 'omit');
    assert.equal(opts.cache, 'no-store');
    if (manifest === 'failure') throw Error('offline');
    return Response.json({published:48, checked_at:new Date(Date.now() - age).toISOString().replace(/\.\d+Z$/, 'Z'),
      iphone_profiles:{sing_box:48, clash:48, countries:['DE','ES'],smart:manifest}});
  };
  vm.runInNewContext(script, {document, location, window, history:{}, URL, URLSearchParams, navigator:{language:browser},
    fetch, Response, AbortController, setTimeout, clearTimeout, TextDecoder, Option: class {}});
  const toggle = flag => { ids['ip-smart'].checked = flag; return ids['ip-smart'].change(); };
  return {ids, apps, toggle, requests, address: () => ids['ip-address'].textContent};
}
(async () => {
const root = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/';
for (const [lang, browser, target] of [['ru','fr-FR','ru'],['en','zh-Hans','zh-CN'],['en','pt-BR','pt'],['en','../../bad','en']]) {
  const {ids, apps, toggle, address, requests} = page(lang,browser);
  assert.deepEqual(requests, []);
  const original = ids['ip-add'].href;
  assert.equal(address(),root+'iphone.json');
  const checking = toggle(true);
  assert.equal(ids['ip-add'].href, undefined);
  assert.equal(ids['ip-copy'].disabled, true);
  await checking;
  assert.deepEqual(requests, [root+'fresh.json']);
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
  await toggle(false);
  assert.equal(ids['ip-add'].href, original);
}
for (const missing of [null, {}, {json: {}}, {yaml:{countries:[]}}, {json:{countries:[{}]}}, 'failure']) {
  const view = page('ru','ru','',false,missing);
  const old = view.ids['ip-add'].href;
  await view.toggle(true);
  assert.equal(view.ids['ip-smart-result'].hidden, false);
  assert.equal(view.ids['ip-smart'].checked, false);
  assert.equal(view.ids['ip-add'].href, old);
  assert.equal(view.address(), root+'iphone.json');
}
const steps = page('en','en');
assert.equal(steps.ids['ip-start'].textContent, words.singbox_start);
assert.equal(steps.ids['ip-ondemand-text'].textContent, words.singbox_ondemand);
assert(!steps.ids['ip-import-note'].hidden && !steps.ids['ip-first'].hidden && !steps.ids['ip-handoff-steps'].hidden);
for (const app of steps.apps.slice(1)) {
  app.click();
  assert.equal(steps.ids['ip-start'].textContent, words.step3_text);
  assert.equal(steps.ids['ip-ondemand-text'].textContent, words.step3_ondemand_text);
  assert(steps.ids['ip-import-note'].hidden && steps.ids['ip-first'].hidden && steps.ids['ip-handoff-steps'].hidden);
}
steps.apps[0].click();
assert(!steps.ids['ip-first'].hidden);
const cancelled = page('en','en');
const inFlight = cancelled.toggle(true);
await cancelled.toggle(false);
await inFlight;
assert.equal(cancelled.address(),root+'iphone.json');
assert.equal(cancelled.ids['ip-smart'].checked,false);
const tg = page('en','ja-JP','',true);
await tg.toggle(true);
const handoff = new URL(tg.ids['ip-add'].href);
assert.equal(handoff.searchParams.get('groups'),'ja');
assert.equal(page('en','en',handoff.search).address(),tg.address());
assert.equal(page('en','en','?step=open&groups=../trick').address(),root+'iphone.json');
// An app that the page does not know is the app of the page, not another one.
assert.equal(page('en','en','?app=unknown').ids['ip-start'].textContent, words.singbox_start);
// Clash Mi keeps the name of the grouped profile too, so it does not replace the ordinary one.
const named = page('en','en');
await named.toggle(true);
named.apps[1].click();
assert.equal(new URL(named.ids['ip-add'].href).searchParams.get('name'), 'Proxy Workbench · Groups');
named.ids['ip-smart'].checked = false;
await named.ids['ip-smart'].change();
assert.equal(new URL(named.ids['ip-add'].href).searchParams.get('name'), 'Workbench');
// What one app does not have is not said about the next one.
const single = page('en','en','',false,{json:{countries:['DE']}});
await single.toggle(true);
single.apps[1].click();
assert.equal(single.ids['ip-smart-result'].textContent, words.smart_missing);
single.apps[0].click();
assert.equal(single.ids['ip-smart-result'].hidden, true);
// GitHub did not answer: the other source is offered, and it is not called incomplete before anybody asks it.
const silent = page('en','en','',false,'failure');
silent.ids['ip-mirror-box'].hidden = true;
await silent.toggle(true);
assert.equal(silent.ids['ip-mirror-box'].hidden, false);
const other = page('en','en');
await other.toggle(true);
other.ids['ip-mirror'].checked = true;
other.ids['ip-mirror'].change();
assert.equal(other.ids['ip-smart-result'].hidden, true);
// The warning about an old list stands at the check as well.
for (const [age, hidden] of [[0, true], [25 * 36e5, false]]) {
  const view = page('en','en','',false,present,age);
  view.ids['check-stale'] = {hidden: !hidden};
  await view.toggle(true);
  assert.equal(view.ids['check-stale'].hidden, hidden);
}
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
