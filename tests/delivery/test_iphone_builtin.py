"""Opt-in website handoff. No external traffic or profile installation."""
import base64
import hashlib
import json
from pathlib import Path
import unittest

from proxy_workbench.unblock.sharing import builtin_profile
from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support import web_support as web

ROOT = Path(__file__).resolve().parents[2]


class IphoneBuiltin(unittest.TestCase):
    def test_built_in_setup_and_manual_fallback_in_every_page_language(self):
        layout = (ROOT / 'docs/_layouts/iphone.html').read_text(encoding='utf-8')
        texts = loads_own_texts((ROOT / 'docs/_data/iphone.yml').read_bytes())
        for key in ('summary', 'warning', 'install', 'connect', 'check', 'download', 'guide'):
            self.assertIn('p.builtin_' + key, layout)
        for key in ('loading', 'error', 'result'):
            self.assertIn('text.builtin_' + key, layout)
        for lang, own in texts.items():
            with self.subTest(lang=lang):
                self.assertIn('L2TP/IPsec', own['builtin_warning'])
                self.assertIn('Safari', own['builtin_install'])
                self.assertIn('Proxy Workbench · VPN Gate', own['builtin_connect'])
                self.assertIn('{when}', own['builtin_result'])
                self.assertIn('{n}', own['builtin_result'])
                suffix = '' if lang == 'en' else '.' + lang
                guide = (ROOT / f'docs/start/iphone-built-in-vpn{suffix}.md').read_text(encoding='utf-8')
                self.assertIn(f'iphone{suffix}.html#builtin', guide)
                self.assertIn('vpngate.net/en/howto_l2tp.aspx', guide)

    def test_existing_method_first_and_both_guides_link_back(self):
        layout = (ROOT / 'docs/_layouts/iphone.html').read_text(encoding='utf-8')
        self.assertLess(layout.index('id="ip-full"'), layout.index('id="builtin"'))
        self.assertIn('path="start/iphone-built-in-vpn"', layout)
        for language, words in [('', ('strangers', 'Remove Profile', 'manually')),
                                ('.ru', ('незнакомые люди', 'Удалить профиль', 'вручную'))]:
            guide = (ROOT / f'docs/start/iphone-built-in-vpn{language}.md').read_text(encoding='utf-8')
            self.assertIn(f'iphone{language}.html#builtin', guide)
            self.assertNotIn('—', guide)
            for word in (*words, 'L2TP/IPsec', 'VPN Gate', 'IKEv2', '8'):
                self.assertIn(word, guide)
            self.assertIn('vpngate.net/en/about_abuse.aspx', guide)
            for word in ('MS-CHAPv2', 'com.apple.vpn.managed', 'AES-128', 'AES-256', 'SHA-1',
                         'depae3d361d0', 'iphone-own-server' + language + '.md'):
                self.assertIn(word, guide)

    def test_download_needs_click_matching_files_and_bounded_metadata(self):
        layout = (ROOT / 'docs/_layouts/iphone.html').read_text(encoding='utf-8')
        run = layout.split('<script id="builtin-script">', 1)[1].split('</script>', 1)[0]
        servers = [('8.8.8.8', 'US'), ('1.1.1.1', 'AU'), ('9.9.9.9', 'CH')]
        body = builtin_profile.build_profile(servers)
        data = dict(checked_at='2026-12-26T14:00:00Z', checks=2, pause_seconds=60, sha256=hashlib.sha256(body).hexdigest(),
                    source='https://www.vpngate.net/api/iphone/',
                    servers=[dict(address=ip, country=code) for ip, code in servers])
        texts = loads_own_texts((ROOT / 'docs/_data/iphone.yml').read_bytes())
        web.node_ok('const words = ' + json.dumps(texts['ru']) + ';\n' +
                    'const info = ' + json.dumps(data) + ';\n' +
                    'const body = Buffer.from("' + base64.b64encode(body).decode() + '","base64");\n' + """
const assert = require('node:assert/strict');
const crypto = require('node:crypto').webcrypto;
const calls = [];
const file = {hidden:true, download:'iphone-builtin.mobileconfig'};
const check = {hidden:true};
const status = {};
const document = {
  documentElement:{lang:'ru'},
  getElementById:id=>({'builtin-file':file, 'builtin-check':check, 'builtin-status':status,
                       'iphone-i18n':{textContent:JSON.stringify(words)}})[id],
  querySelector:()=>({dataset:{rawBase:'https://test.invalid/servers/'}})
};
const window = {addEventListener(key, f){this[key]=f;}};
let meta, bytes = body, blob;
const URL = {createObjectURL(data){blob=data;return 'blob:test';},revokeObjectURL(){blob=null;}};
const fetch = async (url, opts) => {
  calls.push(url);
  assert.equal(opts.credentials, 'omit');
  assert.equal(opts.referrerPolicy, 'no-referrer');
  assert.equal(opts.redirect,'error');
  return new Response(url.endsWith('.json') ? JSON.stringify(meta) : bytes);
};
""" + run + """
(async()=>{
  assert.equal(check.hidden,false);
  assert.equal(calls.length,0);
  assert.equal(file.hidden,true);
  for (const bad of [null,{...info,checks:1},{...info,servers:[]},{...info,checked_at:'never'},
                     {...info,checked_at:'2026-02-31T14:00:00Z'}, {...info,checked_at:'2026'},
                     {...info,source:'https://test.invalid/'}, {...info,pause_seconds:0}, {...info,sha256:[]},
                     {...info,servers:[info.servers[0],...info.servers]},
                     {...info,servers:[{address:'127.0.0.1',country:'AA'},...info.servers]},
                     {...info,servers:[{country:'<img>'},...info.servers]}, {...info,extra:'a'.repeat(32769)}]) {
    meta = bad;
    await check.onclick();
    assert.equal(file.hidden,true);
    assert.equal(check.disabled,false);
    assert.match(status.textContent,/вручную/);
  }
  assert(calls.every(url=>url==='https://test.invalid/builtin/builtin.json'));
  meta=info;
  for (bytes of [Buffer.from('bad'),Buffer.alloc(32769)]) {
    await check.onclick();
    assert.equal(file.hidden,true);
  }
  for (const [from,to] of [['com.apple.vpn.managed','com.apple.security.root'],
                           ['OverridePrimary','OnDemandEnabled'], ['8.8.8.8','1.2.3.4'], ['01 · US','01 · FR']]) {
    bytes=Buffer.from(body.toString().replace(from,to));
    meta={...info,sha256:require('node:crypto').createHash('sha256').update(bytes).digest('hex')};
    await check.onclick();
    assert.equal(file.hidden,true);
  }
  meta=info;
  bytes=body;
  await check.onclick();
  assert.equal(calls.at(-1),'https://test.invalid/builtin/iphone-builtin.mobileconfig');
  assert.equal(file.hidden,false);
  assert.equal(file.href,'blob:test');
  assert.ok(status.textContent.startsWith('Проверено '));
  assert.match(status.textContent,/2026/);
  assert.match(status.textContent,/US, AU, CH/);
  assert.equal(blob.type,'application/x-apple-aspen-config');
  assert.deepEqual(Buffer.from(await blob.arrayBuffer()),body);
  window.pagehide();
  assert.equal(file.hidden,true);
  assert.equal(blob,null);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

    def test_only_approved_default_branch_job_can_publish(self):
        workflow = (ROOT / '.github/workflows/fresh-builtin.yml').read_text(encoding='utf-8')
        check, publish = workflow.split('\n  publish:\n')
        self.assertIn('branches: [ci/builtin]', check)
        self.assertIn("vars.BUILTIN_ENABLED == 'true'", check)
        self.assertNotIn('contents: write', check)
        self.assertIn('persist-credentials: false', check)
        self.assertIn("github.ref != 'refs/heads/ci/builtin'", publish)
        self.assertIn('github.event.repository.default_branch', publish)
        self.assertIn("needs.check.outputs.ready == 'true'", publish)
        self.assertIn('inputs.publish', publish)
        self.assertNotIn('refs/heads/servers', publish)
        self.assertIn('refs/heads/builtin', publish)
