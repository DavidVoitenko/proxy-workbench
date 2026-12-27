"""Write the same bot for Telegram Serverless: the code runs on the servers of Telegram, without a host and a token.

    python packaging/telegram-bot/serverless.py            write packaging/telegram-bot/serverless/tgcloud
    python packaging/telegram-bot/serverless.py --check    fail when the files differ from worker.js
"""
import argparse
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE / 'serverless' / 'tgcloud'
NOTE = '// Written by packaging/telegram-bot/serverless.py from worker.js. Change it there.\n'
#: The answers are those of worker.js. Only the ways to the network, the picture and the counters are other ones here.
SHARED = ('object', 'count', 'country', 'dialog', 'event', 'fresh', 'rtl', 'direction', 'button', 'steps', 'number', 'servers',
          'checked', 'region', 'choices', 'share', 'screen', 'u32')
BOT = """import { api, cache, fetch, InputFile } from 'sdk';
import { ACTIONS, APP_STORE, DIALOG, LIMIT, LIST_BASE, makeQR } from './dialog.js';

async function requestJson(url, _options, limit) {
  // One run has three seconds, so the list is asked for once a minute and not at every tap.
  const kept = await cache.get('list').catch(() => null);
  if (kept) return {status: 200, body: kept};
  const response = await fetch(url);
  const text = await response.text();
  let body = null;
  if (text.length <= limit) try { body = JSON.parse(text); } catch { /* An unreadable list is no list. */ }
  if (!object(body)) body = null;
  if (body && response.status === 200) await cache.set('list', body, {ttl: 60}).catch(() => {});
  return {status: response.status, body};
}

%s

function joined(parts) {
  const out = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  return out;
}

function chunk(name, data) {
  const tag = Uint8Array.from(name, c => c.charCodeAt(0));
  let crc = -1;
  for (const b of joined([tag, data])) {
    crc ^= b;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return joined([u32(data.length), tag, data, u32(~crc)]);
}

// The runtime has no CompressionStream. A picture of one bit a pixel is small enough without it.
function stored(data) {
  const parts = [new Uint8Array([0x78, 0x01])];
  for (let at = 0; at < data.length; at += 65535) {
    const part = data.subarray(at, at + 65535), n = part.length;
    parts.push(new Uint8Array([at + n >= data.length ? 1 : 0, n & 255, n >> 8, ~n & 255, (~n >> 8) & 255]), part);
  }
  let a = 1, b = 0;
  for (const x of data) { a = (a + x) %% 65521; b = (b + a) %% 65521; }
  return joined([...parts, u32(b * 65536 + a)]);
}

function qrPNG(link) {
  const grid = makeQR(link);
  if (!grid) throw Error('no code');
  const size = (grid.length + 8) * 8, stride = size / 8 + 1;
  const pixels = new Uint8Array(size * stride).fill(255);
  for (let y = 0; y < size; y++) {
    pixels[y * stride] = 0;
    const row = grid[(y >> 3) - 4];
    if (row) row.forEach((dark, x) => { if (dark) pixels[y * stride + 5 + x] = 0; });
  }
  return joined([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', new Uint8Array([...u32(size), ...u32(size), 1, 0, 0, 0, 0])),
    chunk('IDAT', stored(pixels)), chunk('IEND', new Uint8Array(0))]);
}

async function deliver({id, messageId, ui, alreadyThanked}, view, star) {
  const keyboard = view.rows.map(row => row.map(b => {
    const text = direction(ui, b.text);
    return b.callback_data ? button(text, b.callback_data + (star || alreadyThanked ? '!' : '')) : {...b, text};
  }));
  const fields = {chat_id: id, reply_markup: {inline_keyboard: keyboard}};
  const title = direction(ui, view.title);
  const lines = [...view.body.split('\\n'), ui.caution];
  if (star) lines.push('', ui.star);
  const text = title + '\\n\\n' + lines.map(line => direction(ui, line)).join('\\n');
  // Telegram indexes entities in UTF-16 code units, including both halves of each flag.
  const entities = [{type: 'bold', offset: 0, length: title.length}];
  if (star) entities.push({type: 'text_link', offset: text.length - ui.star.length, length: ui.star.length,
                           url: 'https://github.com/DavidVoitenko/proxy-workbench'});
  if (view.photo) {
    return api.sendPhoto({...fields, caption: text, caption_entities: entities,
                          photo: new InputFile(view.photo, 'vpn.png', {type: 'image/png'})});
  }
  const payload = {...fields, text, entities, link_preview_options: {is_disabled: true}};
  if (messageId) {
    try {
      return await api.editMessageText({...payload, message_id: messageId});
    } catch (error) {
      if (error?.code !== 400) throw error;
      if (/message is not modified/i.test(error.description || '')) return;
    }
  }
  return api.sendMessage(payload);
}

// Telegram keeps the number of a person for one minute here, and for a day after the words of thanks. Nothing else stays.
export async function answer(update) {
  const item = event(update);
  if (!item || await cache.incr('minute:' + item.id, 1, {ttl: 60}) > LIMIT) return;
  if (item.callback) await api.answerCallbackQuery({callback_query_id: item.callback}).catch(() => {});
  const view = await screen(item);
  const star = Boolean(view.thanks) && !item.alreadyThanked && await cache.add('thanked:' + item.id, 1, {ttl: 86400});
  try {
    await deliver(item, view, star);
  } catch (error) {
    if (star) await cache.delete('thanked:' + item.id);
    if (error?.code !== 403) throw error;        // The person has closed the chat.
  }
}

// The commands and both descriptions in one language. An empty code is the language of everybody else.
export async function introduce(language_code) {
  const ui = dialog(language_code);
  const commands = Object.entries(ui.labels).map(([command, text]) => ({command, description: direction(ui, text)}));
  await Promise.all([
    api.setMyCommands({language_code, commands}),
    api.setMyDescription({language_code, description: ui.description + '\\n\\n' + direction(ui, ui.caution)}),
    api.setMyShortDescription({language_code, short_description: ui.about}),
  ]);
}

export const languages = ['', ...Object.keys(DIALOG)];
"""


def pieces(source):
    """The named functions of worker.js, each from its first line to its closing one."""
    for name in SHARED:
        found = re.search(rf'(?ms)^(?:async )?function {name}\(.*?^\}}\n|^const {name} = [^\n]*(?:\n +[^\n]*)*;\n', source)
        if not found:
            raise ValueError('not in worker.js: ' + name)
        yield found[0].rstrip()


def build():
    source = (HERE / 'worker.js').read_text(encoding='utf-8')
    own, made = source.split('// Generated by build.py below this line.\n')
    names = re.compile(r'^(const (?:LIST_BASE|APP_STORE|ACTIONS|LIMIT|DIALOG)\b|function makeQR\()', re.M)
    return {
        'lib/bot.js': NOTE + BOT % '\n\n'.join(pieces(own)),
        'lib/dialog.js': NOTE + names.sub(r'export \1', made),
        'handlers/message.js': NOTE + "import { answer } from '../lib/bot.js';\n\n"
                               'export default message => answer({message});\n',
        'handlers/callback_query.js': NOTE + "import { answer } from '../lib/bot.js';\n\n"
                                      'export default callback_query => answer({callback_query});\n',
        'tasks/introduce.js': NOTE + """import { tasks } from 'sdk';
import { introduce, languages } from '../lib/bot.js';

// Run it once after a deploy: npx tgcloud run tasks/introduce
// One run has three seconds, so every language is a run of its own and calls the next one.
export default async function ({at = 0} = {}) {
  let delay = 1, next = at + 1;
  try {
    await introduce(languages[at]);
  } catch (error) {
    if (!error?.parameters?.retry_after) throw error;
    delay = error.parameters.retry_after + 1;
    next = at;
  }
  if (next < languages.length) await tasks.enqueue('introduce', {at: next}, {delay});
  return next;
}
""",
        'schema.js': NOTE + '// The bot has no tables.\nexport {};\n',
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    check, stale = parser.parse_args(argv).check, []
    for name, text in build().items():
        path = OUT / name
        if path.is_file() and path.read_text(encoding='utf-8') == text:
            continue
        stale.append(name)
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
    print(('Stale: ' if check else 'Written: ') + (', '.join(stale) or 'nothing'))
    return int(check and bool(stale))


if __name__ == '__main__':
    sys.exit(main())
