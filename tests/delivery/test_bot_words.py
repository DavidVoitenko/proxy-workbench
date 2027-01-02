# SPDX-License-Identifier: GPL-3.0-only
"""Plain-text guide search, greetings, media reply, safety and rate limits for the Telegram bot Worker."""
from __future__ import annotations

from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]

NODE_TEST = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
if (!globalThis.crypto) globalThis.crypto = webcrypto;

const worker = (await import('data:text/javascript;base64,' + readFileSync(process.argv[1]).toString('base64'))).default;
const origin = 'https://work.example.org';
const env = {BOT_TOKEN: '123456:' + 'T'.repeat(35), WEBHOOK_SECRET: 's'.repeat(40), WORKER_URL: origin};
const header = 'X-Telegram-Bot-Api-Secret-Token';
const checked = '2026-12-26T08:00:00Z';
const base = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/';
const summary = {published: 32, checked_at: checked, countries: {DE: 20, NL: 12},
                 iphone_profiles: {sing_box: 32, countries: ['DE', 'NL']}};
const histSummary = {schema: 1, rows: [{t: '2026-12-26T05:00:00Z', servers: 30}]};

let current = Date.parse(checked) + 3600000, updateId = 0;
const outputs = [];
Date.now = () => current;
globalThis.fetch = async (url, opts) => {
  if (url === base + 'fresh.json') return Response.json(summary);
  if (url === base + 'history.json') return Response.json(histSummary);
  if (!url.startsWith('https://api.telegram.org/bot' + env.BOT_TOKEN + '/')) throw Error('unexpected URL');
  const method = url.split('/').pop();
  const body = JSON.parse(opts.body);
  outputs.push({method, ...body});
  return Response.json({ok: true, result: true});
};

async function post(update) {
  const res = await worker.fetch(new Request(origin + '/telegram', {
    method: 'POST',
    headers: {[header]: env.WEBHOOK_SECRET, 'Content-Type': 'application/json'},
    body: JSON.stringify(update),
  }), env);
  assert.equal(res.status, 200);
}

function textMsg(text, lang = 'ru-RU', id = 500, extra = {}) {
  return {
    update_id: ++updateId,
    message: {from: {id, is_bot: false, language_code: lang, first_name: 'Tester'},
              chat: {id, type: 'private'}, text, message_id: updateId, ...extra},
  };
}

// 1. Real phrases in ru, en, de, zh, ar lead to a card with up to 3 guide buttons + help + write us.
const cases = [
  ['телевизор самсунг', 'ru', 'tv-samsung-lg', 'Не подключается', 'Написать нам'],
  ['ютуб', 'ru', 'video-services', 'Не подключается', 'Написать нам'],
  ['не подключается', 'ru', 'it-does-not-work', 'Не подключается', 'Написать нам'],
  ['samsung smart tv', 'en', 'tv-samsung-lg', 'Can’t connect?', 'Write to us'],
  ['youtube', 'en', 'video-services', 'Can’t connect?', 'Write to us'],
  ['samsung fernseher', 'de', 'tv-samsung-lg', 'Klappt nicht?', 'Uns schreiben'],
  ['samsung 电视', 'zh', 'tv-samsung-lg', '还是不行？', '给我们写信'],
  ['تلفاز samsung', 'ar', 'tv-samsung-lg', 'ألا يعمل؟', 'راسلنا'],
];
let uid = 1000;
for (const [text, lang, slug, helpLabel, writeLabel] of cases) {
  const before = outputs.length;
  await post(textMsg(text, lang, ++uid));
  assert.equal(outputs.length, before + 1, `expected 1 reply for ${lang}: ${text}`);
  const msg = outputs.at(-1);
  assert.equal(msg.method, 'sendMessage');
  assert.ok(!msg.parse_mode);
  const rows = msg.reply_markup.inline_keyboard.flat();
  const guideLinks = rows.filter(b => b.url?.startsWith('https://proxyworkbench.com/start/'));
  assert.ok(guideLinks.length >= 1 && guideLinks.length <= 3, `bad guide count for ${text}: ${guideLinks.length}`);
  assert.ok(guideLinks.some(b => b.url.includes('/' + slug + '.')), `expected ${slug} in ${JSON.stringify(guideLinks)}`);
  assert.ok(rows.some(b => b.callback_data === 'help' && b.text.includes(helpLabel)), `missing help button for ${lang}`);
  assert.ok(rows.some(b => b.url?.includes('/discussions') && b.text.includes(writeLabel)), `missing write button for ${lang}`);
}

// 2. Unknown text opens the /help dialog (never silence).
for (const [text, lang] of [['абырвалг фывапролдж', 'ru'], ['zxqvkj plmnbv', 'en']]) {
  const before = outputs.length;
  await post(textMsg(text, lang, ++uid));
  assert.equal(outputs.length, before + 1);
  const msg = outputs.at(-1);
  assert.equal(msg.method, 'sendMessage');
  assert.ok(msg.text.includes(lang === 'ru' ? 'Обновите профиль' : 'Refresh the profile'));
  assert.ok(msg.reply_markup.inline_keyboard.flat().some(b => b.url?.includes('it-does-not-work')));
}

// 3. Greetings open the first (iPhone setup) card.
for (const [text, lang] of [['Привет!', 'ru'], ['hello', 'en'], ['Hallo', 'de'], ['你好', 'zh'], ['مرحبا', 'ar']]) {
  const before = outputs.length;
  await post(textMsg(text, lang, ++uid));
  assert.equal(outputs.length, before + 1, `greeting ${lang}: ${text}`);
  const msg = outputs.at(-1);
  assert.equal(msg.method, 'sendMessage');
  assert.ok(msg.reply_markup.inline_keyboard.flat().some(b => b.url?.includes('apps.apple.com')));
}

// 4. Text with a link or HTML tags is never repeated back in text, entities, or buttons.
for (const hostile of ['https://evil.invalid <b>youtube</b> <script>x</script>', 'https://evil.invalid <b>zzqqxxww</b>']) {
  const before = outputs.length;
  await post(textMsg(hostile, 'en', ++uid));
  assert.equal(outputs.length, before + 1);
  const raw = JSON.stringify(outputs.at(-1));
  assert.ok(!raw.includes('evil.invalid'), 'link leaked into reply');
  assert.ok(!raw.includes('<b>'), 'HTML leaked into reply');
  assert.ok(!raw.includes('<script>'), 'script tag leaked into reply');
  assert.ok(!raw.includes('zzqqxxww'), 'unknown text leaked into reply');
}

// 5. Private photo and voice get a single-line notice; other media, groups, forwards, 1-char, >128-char stay ignored.
const mediaId = ++uid;
const beforeMedia = outputs.length;
await post({update_id: ++updateId, message: {from: {id: mediaId, is_bot: false, language_code: 'ru'}, chat: {id: mediaId, type: 'private'}, photo: [{file_id: 'abc'}]}});
assert.equal(outputs.length, beforeMedia + 1);
assert.equal(outputs.at(-1).text, 'Пока я понимаю только текст.');
assert.equal(outputs.at(-1).reply_markup, undefined);

await post({update_id: ++updateId, message: {from: {id: mediaId, is_bot: false, language_code: 'en'}, chat: {id: mediaId, type: 'private'}, voice: {file_id: 'def'}}});
assert.equal(outputs.length, beforeMedia + 2);
assert.equal(outputs.at(-1).text, 'I can only read text for now.');

const ignoredStart = outputs.length;
await post({update_id: ++updateId, message: {from: {id: mediaId, is_bot: false, language_code: 'ru'}, chat: {id: mediaId, type: 'private'}, sticker: {file_id: 's'}}});
await post({update_id: ++updateId, message: {from: {id: mediaId, is_bot: false, language_code: 'ru'}, chat: {id: mediaId, type: 'private'}, document: {file_id: 'd'}}});
await post({update_id: ++updateId, message: {from: {id: mediaId, is_bot: false, language_code: 'ru'}, chat: {id: -100, type: 'group'}, text: 'ютуб'}});
await post(textMsg('ютуб', 'ru', mediaId, {forward_origin: {type: 'user'}}));
await post(textMsg('я', 'ru', mediaId));
await post(textMsg('a'.repeat(129), 'ru', mediaId));
assert.equal(outputs.length, ignoredStart, 'groups, forwards, stickers, docs, 1-char and >128-char must be ignored');

// 6. Duplicate update_id replies only once.
const dup = textMsg('ютуб', 'ru', ++uid);
const beforeDup = outputs.length;
await post(dup);
await post(dup);
assert.equal(outputs.length, beforeDup + 1);

// 7. Rate limit: 30 texts in a minute from one person send at most LIMIT (12) replies.
const spamId = ++uid;
const beforeSpam = outputs.length;
for (let i = 0; i < 30; i++) await post(textMsg('ютуб', 'ru', spamId));
assert.equal(outputs.length - beforeSpam, 12, 'expected LIMIT=12 replies for 30 messages in a minute');
current += 60000;
await post(textMsg('ютуб', 'ru', spamId));
assert.equal(outputs.length - beforeSpam, 13, 'expected replies to resume after one minute');

// 8. /status variants never trigger guide search; status/status! callbacks work alongside plain-text search.
for (const cmd of ['/status', '/status@ProxyWorkbenchBot', '/status ']) {
  const before = outputs.length;
  await post(textMsg(cmd, 'ru', ++uid));
  assert.equal(outputs.length, before + 1, `expected status reply for "${cmd}"`);
  assert.equal(outputs.at(-1).text.split('\n')[0], 'Работает ли сейчас?', `wrong reply for "${cmd}"`);
}
for (const cbData of ['status', 'status!']) {
  const before = outputs.length;
  const id = ++uid;
  await post({
    update_id: ++updateId,
    callback_query: {
      id: 'cb_' + updateId,
      from: {id, is_bot: false, language_code: 'ru'},
      message: {from: {id, is_bot: false, language_code: 'ru'}, chat: {id, type: 'private'}, message_id: 99},
      data: cbData,
    },
  });
  assert.equal(outputs.length, before + 2, `expected ack + edit for ${cbData}`);
  assert.equal(outputs.at(-1).text.split('\n')[0], 'Работает ли сейчас?', `wrong callback reply for ${cbData}`);
}

// 9. Farsi greeting opens the first (iPhone setup) card.
{
  const before = outputs.length;
  await post(textMsg('سلام', 'fa', ++uid));
  assert.equal(outputs.length, before + 1);
  assert.ok(outputs.at(-1).reply_markup.inline_keyboard.flat().some(b => b.url?.includes('apps.apple.com')), 'Farsi greeting must open iPhone card');
}

// 10. 30 live human questions (ru, en, es, tr, fa): FIRST guide button must be helpful and fast.
const live30 = [
  ['ru', 'телевизор самсунг не ставится впн', ['tv-samsung-lg']],
  ['ru', 'не открывается ютуб на айфоне', ['video-services', 'phone-iphone']],
  ['ru', 'подключился но сайты не грузятся', ['connected-but-nothing-opens']],
  ['ru', 'тормозит дискорд в голосовом чате', ['discord']],
  ['ru', 'в отеле вайфай просит вход и не работает впн', ['hotel-wifi']],
  ['ru', 'как полностью удалить программу с компа', ['remove-the-app']],
  ['en', 'vpn connected but pages wont load', ['connected-but-nothing-opens']],
  ['en', 'how do i put vpn on my samsung tv', ['tv-samsung-lg']],
  ['en', 'my internet broke after turning off vpn', ['fix-internet']],
  ['en', 'discord voice chat keeps disconnecting', ['discord']],
  ['en', 'is it safe to log into my bank', ['is-it-safe']],
  ['en', 'high ping and lag in games', ['free-vpn-for-games']],
  ['es', 'no se conecta el vpn', ['it-does-not-work']],
  ['es', 'ver youtube con vpn', ['video-services']],
  ['es', 'poner vpn en televisor samsung', ['tv-samsung-lg']],
  ['es', 'discord llamadas de voz', ['discord']],
  ['es', 'wifi del hotel no funciona', ['hotel-wifi']],
  ['es', 'desinstalar la aplicacion', ['remove-the-app']],
  ['tr', 'vpn baglanmiyor calismiyor', ['it-does-not-work']],
  ['tr', 'youtube acilmiyor video', ['video-services']],
  ['tr', 'samsung televizyon akilli tv', ['tv-samsung-lg']],
  ['tr', 'discord sesli sohbet', ['discord']],
  ['tr', 'otel wifi baglanamiyorum', ['hotel-wifi']],
  ['tr', 'programi nasil kaldiririm silmek', ['remove-the-app']],
  ['fa', 'فیلترشکن وصل نمیشود', ['it-does-not-work']],
  ['fa', 'یوتیوب باز نمیشه', ['video-services']],
  ['fa', 'تلویزیون سامسونگ', ['tv-samsung-lg']],
  ['fa', 'دیسکورد تماس صوتی', ['discord']],
  ['fa', 'وای فای هتل', ['hotel-wifi']],
  ['fa', 'حذف برنامه از کامپیوتر', ['remove-the-app']],
];
const liveFailures = [];
const warmed = new Set(['ru', 'en']);
const warmTimes = [];
for (let i = 0; i < live30.length; i++) {
  const [lang, text, accepted] = live30[i];
  const t0 = performance.now();
  await post(textMsg(text, lang, ++uid));
  const dt = performance.now() - t0;
  if (warmed.has(lang)) warmTimes.push(dt);
  else warmed.add(lang);
  const rows = outputs.at(-1).reply_markup?.inline_keyboard?.flat() || [];
  const guideLinks = rows.filter(b => b.url?.startsWith('https://proxyworkbench.com/start/'));
  const firstSlug = guideLinks[0]?.url?.split('/start/')[1]?.split('.')[0];
  if (!firstSlug || !accepted.includes(firstSlug)) {
    const got = guideLinks.map(b => b.url.split('/start/')[1].split('.')[0]).join(',');
    liveFailures.push(`${lang} "${text}" expected first in [${accepted.join(',')}] got [${got}]`);
  }
}
assert.equal(liveFailures.length, 0, liveFailures.join('\n'));
const warmSorted = [...warmTimes].sort((a, b) => a - b);
const warmMedianMs = warmSorted[Math.floor(warmSorted.length / 2)];
const warmAvgMs = warmTimes.reduce((a, b) => a + b, 0) / warmTimes.length;
assert.ok(warmAvgMs < 15, `average warm reply too slow: ${warmAvgMs.toFixed(2)} ms`);
assert.ok(warmMedianMs < 10, `median warm reply too slow: ${warmMedianMs.toFixed(2)} ms`);

console.log('bot-words ok');
"""


class BotWordsTests(unittest.TestCase):
    def test_plain_text_greetings_media_safety_and_rate_limit(self):
        worker = str(ROOT / 'packaging/telegram-bot/worker.js')
        proc = subprocess.run(['node', '--input-type=module', '-e', NODE_TEST, worker],
                              text=True, capture_output=True, timeout=45, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn('bot-words ok', proc.stdout)


if __name__ == '__main__':
    unittest.main()
