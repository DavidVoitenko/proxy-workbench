"""Both languages use the same local script. No requests to the Internet or Telegram."""
import json
import re
import unittest
from pathlib import Path

from tests.support import web_support as web

DOCS = Path(__file__).resolve().parents[2] / 'docs'
PAGES = DOCS / 'pages'
SCRIPT = (PAGES / 'telegram-proxy.js').read_text(encoding='utf-8')


class TelegramPage(unittest.TestCase):
    def test_guide_and_pages_share_controls_sources_licences_and_warning(self):
        for suffix, lang, button, warning, contact in (
            ('', 'en', 'Next', 'cannot read', 'Ask an AI or write to the project'),
            ('.ru', 'ru', 'Следующий', 'не может её прочитать', 'Спросите ИИ или напишите проекту'),
        ):
            name = f'telegram-proxy{suffix}.html'
            page = (PAGES / name).read_text(encoding='utf-8')
            guide = (DOCS / 'start' / f'free-telegram-proxy{suffix}.md').read_text(encoding='utf-8')
            self.assertIn(f'lang: {lang}\n', page)
            self.assertIn('https://proxyworkbench.com/' + name, guide)
            self.assertIn(contact, guide.strip().splitlines()[-1])
            self.assertIn('{% include_relative telegram-proxy.js %}', page)
            self.assertIn('/servers/proxies/telegram', page)
            self.assertIn('{{ feed }}.txt', page)
            self.assertIn('{{ feed }}.json', page)
            self.assertNotIn('<script src=', page)
            for control in set(re.findall(r"get\('([a-z]+)'\)", SCRIPT)):
                self.assertEqual(page.count(f'id="tg-{control}"'), 1)
            for text in (page, guide):
                for part in ('SOCKS5', 'MTProto', button, 't.me', 'IP', warning, 'monosans/proxy-list/blob/main/LICENSE',
                             '0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE'):
                    self.assertIn(part, text)
                self.assertNotIn('—', text)

    def test_both_languages_explain_promotion_time_backups_and_removal(self):
        for suffix, terms in (
            ('', ('promoted channel', 'chat list', 'when you connect', 'Delete', 'Add one at a time')),
            ('.ru', ('рекламный канал', 'списке чатов', 'время подключения', 'Удалить', 'Добавить лучшие по одному')),
        ):
            for file in (PAGES / f'telegram-proxy{suffix}.html', DOCS / 'start' / f'free-telegram-proxy{suffix}.md'):
                with self.subTest(file=file):
                    text = file.read_text(encoding='utf-8')
                    for term in terms:
                        self.assertIn(term, text)

    def test_actual_picker_validates_builds_links_cycles_and_recovers(self):
        page = (PAGES / 'telegram-proxy.html').read_text(encoding='utf-8')
        ids = re.findall(r'id="(tg-[a-z]+)"', page)
        output = web.node_ok('const ids = ' + json.dumps(ids) + ';\n' + r"""
const assert = require('node:assert/strict');
const script = new Function('document', 'fetch', 'window', """ + json.dumps(SCRIPT) + r""");
const stamp = '2026-12-26T14:00:00Z';
Date.now = () => Date.parse(stamp);
const socks = {kind: 'socks5', server: '45.20.1.1', port: 80, first_ms: 20, second_ms: 73, latency_ms: 73};
const mt = {...socks, kind: 'mtproto', server: '45.20.1.2', port: 443, secret: 'dd' + 'ab'.repeat(16)};
const ee = {...mt, server: '45.20.1.3', secret: Buffer.concat([Buffer.from([238]), Buffer.alloc(16), Buffer.from('mask.example')]).toString('base64url')};
const snapshot = (proxies, checked_at=stamp) => ({schema: 1, checked_at, proxies});
const response = data => new Response(JSON.stringify(data));
async function start(...replies) {
  const ui = {};
  const requests = [];
  const opened = [];
  let resolve;
  const ready = new Promise(done => resolve = done);
  for (const id of ids) {
    ui[id] = new Proxy({hidden: true}, {set(obj, key, value) {
      obj[key] = value;
      if (key === 'hidden' && ((id === 'tg-status' && value) || (id === 'tg-failed' && !value))) resolve();
      return true;
    }});
  }
  ui['tg-status'].dataset = {error: 'failed', empty: 'empty', loading: 'loading'};
  ui['tg-json'].href = 'https://feed.example/telegram.json';
  script({getElementById: name => ui[name], documentElement: {lang: 'en'}}, async (url, opts) => {
    requests.push(url);
    assert.equal(opts.credentials, 'omit');
    assert.equal(opts.redirect, 'error');
    return replies.shift();
  }, {location: {assign: url => opened.push(url)}});
  await ready;
  return {ui, requests, opened};
}
(async () => {
  const bogus = [
    null, {...socks, server: '127.0.0.1'}, {...socks, server: '01.2.3.4'}, {...socks, server: '192.168.10.1'},
    {...socks, server: '45.1.2.3&secret=x'}, {...socks, port: true}, {...socks, port: 65536},
    {...socks, first_ms: null}, {...socks, latency_ms: 0}, {...socks, secret: 'oops'}, {...mt, secret: mt.secret + '&a=1'},
    {...mt, kind: 'https'}, {...mt, secret: 'ee' + 'aa'.repeat(20)}
  ];
  const {ui, requests} = await start(response(snapshot([...bogus, {...socks, url:'javascript:alert(1)'}, mt, ee])));
  assert.deepEqual(requests, ['https://feed.example/telegram.json']);
  assert.equal(ui['tg-time'].dateTime, '2026-12-26T14:00:00.000Z');
  assert.equal(ui['tg-old'].hidden, true);
  assert.equal(ui['tg-promo'].hidden, true);
  assert.equal(ui['tg-count'].textContent, '1 / 3');
  assert.equal(ui['tg-address'].textContent, '45.20.1.1:80');
  assert.equal(ui['tg-delay'].textContent, 73);
  assert.equal(ui['tg-open'].href, 'tg://socks?server=45.20.1.1&port=80');
  assert.equal(ui['tg-web'].href, 'https://t.me/socks?server=45.20.1.1&port=80');
  for (const row of [mt, ee]) {
    ui['tg-next'].onclick();
    assert.equal(ui['tg-promo'].hidden, false);
    const path = 'proxy?server=' + row.server + '&port=443&secret=' + row.secret;
    assert.equal(ui['tg-open'].href, 'tg://' + path);
    assert.equal(ui['tg-web'].href, 'https://t.me/' + path);
  }
  ui['tg-next'].onclick();
  assert.equal(ui['tg-count'].textContent, '1 / 3');
  assert.equal(ui['tg-promo'].hidden, true);
  assert.equal(requests.length, 1);

  const slow = {...socks, server: '45.20.1.4', second_ms: 170, latency_ms: 170};
  for (const proxies of [[mt, socks], [slow, socks, socks, mt, ee]]) {
    const batch = await start(response(snapshot(proxies)));
    const picks = proxies.length === 2 ? [mt, socks] : [socks, mt, ee];
    assert.deepEqual(batch.opened, []);
    for (const [index, row] of picks.entries()) {
      assert.equal(batch.ui['tg-best'].hidden, false);
      assert.equal(batch.ui['tg-step'].textContent, (index + 1) + ' / ' + picks.length);
      assert.equal(batch.ui['tg-promo'].hidden, row.kind === 'socks5');
      assert.equal(batch.ui['tg-address'].textContent, row.server + ':' + row.port);
      const href = batch.ui['tg-open'].href;
      batch.ui['tg-add'].onclick();
      assert.equal(batch.opened.length, index + 1);
      assert.equal(batch.opened[index], href);
    }
    assert.equal(batch.ui['tg-best'].hidden, true);
    assert.equal(batch.requests.length, 1);
    batch.ui['tg-next'].onclick();
    assert.equal(batch.opened.length, picks.length);
    if (picks.length === 3) {
      assert.equal(batch.ui['tg-address'].textContent, slow.server + ':' + slow.port);
      assert.equal(batch.ui['tg-best'].hidden, true);
    }
  }

  let cancelled = false;
  const huge = new Response(new ReadableStream({
    pull(controller) { controller.enqueue(new Uint8Array(32768)); },
    cancel() { cancelled = true; }
  }));
  for (const result of [huge, new Response('{'), new Response('', {status: 404}), response(snapshot(bogus)),
      response(snapshot([socks], '2026-02-31T14:00:00Z')), response(snapshot([socks], '2099-12-26T14:00:00Z')),
      response(snapshot(Array(21).fill(socks)))]) {
    const {ui} = await start(result);
    assert.equal(ui['tg-status'].textContent, 'failed');
    assert.equal(ui['tg-open'].href, undefined);
    assert.equal(ui['tg-options'].hidden, true);
  }
  assert.equal(cancelled, true);
  const retry = await start(response(snapshot([])), response(snapshot([mt], '2026-12-26T06:00:00Z')));
  assert.equal(retry.ui['tg-status'].textContent, 'empty');
  await retry.ui['tg-retry'].onclick();
  assert.equal(retry.ui['tg-old'].hidden, false);
  assert.equal(retry.ui['tg-more'].hidden, true);
  assert.equal(retry.ui['tg-best'].hidden, true);
  assert.equal(retry.ui['tg-promo'].hidden, false);
  assert.equal(retry.ui['tg-options'].hidden, false);
  assert.equal(retry.requests.length, 2);
  console.log('done');
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
        self.assertEqual(output.strip(), 'done')
