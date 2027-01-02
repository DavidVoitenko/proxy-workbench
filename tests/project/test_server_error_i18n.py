"""Common UI error formatting with the shipped dictionaries and synthetic responses."""
import shutil
import unittest

from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ServerErrorLanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = ws.APP_JS.read_text(encoding='utf-8')
        packs = '\n'.join(path.read_text(encoding='utf-8') for path in sorted((ws.APP_JS.parent / 'i18n').glob('*.js')))
        decoder = ws.js_slice('function flattenLangPack(', 'function ensureLangPack(',
                              (ws.APP_JS.parent / 'language-menu.js').read_text(encoding='utf-8'))
        cls.script = ('const assert = require("node:assert/strict"); const window = {__PW_LANGS: {}, __PW_LANGS_PACKED: {}}; let lang = "en";\n'
                      + ws.js_slice('const messages = {', '// Built-in languages live', source) + decoder + packs
                      + ws.js_slice('function t(key, values={})', 'function applyI18n(', source)
                      + ws.js_slice('function abortAfter(', '// The browser supplies Origin', source)
                      + ws.js_slice('async function requestApi(', '/* Proxy Workbench — Micro-Interaction Kit', source))

    def run_js(self, checks):
        with offline_network() as attempts:
            ws.node_ok(self.script + r"""
const raw = 'PRIVATE-MARKER /Users/private/path https://login:password@fixture.invalid/?token=hidden';
const UNCHANGED = Symbol('unchanged');
let response, calls = 0;
async function guiFetch() {
  calls++;
  if (response instanceof Error) throw response;
  return response;
}
async function failure(body, status=400, path='/api/demo') {
  response = {ok:false,status,json:async()=>body};
  try { await requestApi(path,{}); }
  catch (error) {
    assert.equal(error.status, status);
    assert.doesNotMatch(error.message, /PRIVATE-MARKER|fixture\.invalid|\/Users\/|\[object Object\]/);
    return error;
  }
  assert.fail('failure expected');
}
(async()=>{
for (const code of Object.keys(window.__PW_LANGS_PACKED || {})) {
  assert.equal(await decodeLangPack(code), true, 'failed to decode ' + code);
}
const languages = {...messages, ...window.__PW_LANGS};
""" + checks + '\n})().catch(err=>{console.error(err);process.exitCode=1;});')
            self.assertFalse(attempts)

    def test_api_codes_and_unknown_fallback_use_the_selected_pack(self):
        self.run_js(r"""
assert.equal(Object.keys(languages).length, 24);
for (const [locale, pack] of Object.entries(languages)) {
  lang = locale;
  for (const key of [...Object.values(serverErrorKeys), ...Object.values(legacyServerKeys),
                     'error.unexpected', 'error.logHidden', 'error.retryAfter', 'targetHealth.tip.dns']) {
    assert.ok(Object.hasOwn(pack, key), locale + ' lacks ' + key);
  }
  assert.equal((await failure({code:'DNS_ERROR',error:raw})).message,
    pack['targetHealth.dns'] + ' · ' + pack['targetHealth.tip.dns']);
  assert.equal((await failure({code:'session_required',error:raw},403)).message,pack['error.session']);
  assert.equal((await failure({error:{code:'HTTP_403',message:raw}})).message,'HTTP 403 · ' + (pack['error.siteRefuses'] || messages.en['error.siteRefuses']));
  assert.equal((await failure({code:'HTTP_407',error:raw})).message,
    pack['targetHealth.proxy_auth'] + ' · ' + pack['targetHealth.tip.proxy_auth']);
  assert.equal((await failure({code:'marks_changed',error:raw},409)).message,pack['batchMarks.conflict']);
  assert.equal((await failure({code:'E_DATA_WRITE',error:raw})).message,pack['error.storage']);
  assert.equal((await failure({code:'NOT_IN_THE_CATALOG',error:raw},500)).message,pack['error.unexpected']);
  assert.equal((await failure({error:raw},413)).message,pack['error.limit']);
  assert.equal((await failure(null,429)).message,pack['targetHealth.tip.rate_limit']);
  assert.equal((await failure({error:'Проверка уже идёт. Сначала остановите её.'})).message,pack['results.exportRunning']);
  assert.equal((await failure({error:'Настройки изменились. Повторите предпросмотр.'})).message,pack['settings.importPreviewStale']);
  assert.equal((await failure({error:'Не удалось создать резервную копию: ' + raw})).message,
    t('maint.backupCreateFailed',{error:pack['error.storage']}));
}
""")

    def test_each_cause_of_a_source_has_its_own_sentence_and_none_is_called_unexpected(self):
        self.run_js(r"""
for (const locale of ['en', 'ru']) {
  lang = locale;
  const pack = messages[lang], own = code => pack['workspace.failure.' + code + '.title'] + ' · ' + pack['workspace.failure.' + code + '.action'];
  // A wide sentence about "the address and the format" hid these: the source was off, private, empty or simply large.
  for (const code of ['NO_SOURCES', 'SOURCE_UNAVAILABLE', 'SOURCE_PRIVATE_DESTINATION', 'SOURCE_EMPTY', 'SOURCE_INVALID_UTF8', 'SOURCE_TOO_LARGE',
                      'E_IMPORT_FORMAT', 'DEVICE_NETWORK_DOWN', 'TIMEOUT', 'TCP_REFUSED', 'HANDSHAKE_ERROR', 'E_LIMIT_BUDGET'])
    assert.equal(serverCodeText(code), own(code), code);
  // The quick test of a row answers with the code of the denylist, which had no words at all.
  assert.equal(serverText('E_SCOPE_DENYLIST', {api: true, code: 'E_SCOPE_DENYLIST'}), own('SCOPE_DENYLIST'));
  for (const [code, key] of Object.entries({SOURCE_ROBOTS_DISALLOWED: 'sourceRules', SOURCE_QUARANTINED: 'sourcePause', SOURCE_BACKOFF: 'sourcePause',
    SOURCE_REDIRECT_HOST: 'sourceMoved', SOURCE_DEADLINE: 'sourceSlow', SOURCE_TIMEOUT: 'sourceSlow', SOURCE_BYTE_BUDGET: 'limit', SOURCE_HTML_NODE_LIMIT: 'limit',
    SOURCE_CSV_INVALID: 'sourceFormat', SOURCE_HEADER_MISMATCH: 'sourceFormat', SOURCE_PAGINATION_EMPTY: 'sourceFormat', SOURCE_ADAPTER_ERROR: 'sourceFormat'})) {
    assert.equal(serverCodeText(code), pack['error.' + key], code);
    assert.notEqual(serverText('', {api: true, code}), pack['error.unexpected']);
  }
  assert.equal(serverCodeText('SOURCE_ROBOTS_UNAVAILABLE'), own('SOURCE_UNAVAILABLE'));
  assert.notEqual(serverCodeText('SOURCE_ROBOTS_UNAVAILABLE'), pack['error.sourceRules']);
  for (const text of ['Сначала выполните проверку: быстрый тест использует её targets.', 'Не удалось прочитать локальный denylist.', 'Укажите адрес списка.',
                      'Такого источника нет в каталоге.', 'Это не список прокси-адресов: формат источника не поддерживается сборщиком.'])
    assert.notEqual(serverText(text, {api: true}), pack['error.unexpected'], text);
}
""")

    def test_cli_error_codes_and_wait_time_keep_bounded_context(self):
        self.run_js(r"""
for (const [locale, pack] of Object.entries(languages)) {
  lang = locale;
  const pick = key => pack[key] || messages.en[key];
  const source = serverLog('Источник 4: строк 19, заблокировано 3, страниц 2, ошибка SOURCE_DNS_ERROR');
  assert.equal(source,serverLog('Source 4: rows 19, blocked 3, pages 2, error SOURCE_DNS_ERROR'));
  assert.ok(source.includes('SOURCE_DNS_ERROR') && source.includes(pick('targetHealth.tip.dns')));
  for (const digit of ['4','19','3','2']) assert.ok(source.includes(digit));
  const pause = serverLog('Цель 2 вернула HTTP 429. Незавершённые проверки отложены. Повторите не раньше чем через 73 с.');
  assert.equal(pause,serverLog('Target 2 returned HTTP 429. Unfinished checks were deferred. Wait at least 73 seconds before retrying.'));
  assert.ok(pause.includes(t('error.retryAfter',{seconds:73})));
  assert.ok(pause.includes(pick('targetHealth.tip.rate_limit')));
  assert.ok(serverLog('Ошибка: TLS_CERT_INVALID: ' + raw).includes(pick('targetHealth.tip.tls')));
  const text = serverLog(['Ошибка экспорта: ' + raw, 'Error: ' + raw, 'Warning: ' + raw,
    'Источник 8: строк 15, заблокировано 0, страниц 1, ошибка ' + raw, raw].join('\n'));
  assert.doesNotMatch(text,/PRIVATE-MARKER|fixture\.invalid|\/Users\/|password/);
  assert.ok(text.endsWith(pick('error.logHidden')));
}
""")

    def test_normal_progress_and_diagnostic_guidance_survive(self):
        self.run_js(r"""
lang='de';
const progress = serverLog('Проверено 7/21; 3.2 прокси/с; осталось ~1.1 мин');
assert.ok(progress.includes('7/21') && progress.includes('3.2') && progress.includes('1.1'));
assert.equal(progress, serverLog('Checked 7/21; 3.2 proxies/s; ~1.1 min left'));
assert.equal(serverLog('Проверено 17/21; подходят 9; сохранено 7'),
             serverLog('Checked 17/21; matching 9; saved 7'));
assert.ok(serverLog('Задание: job-aabbccdd11223344').includes('job-aabbccdd11223344'));
assert.ok(serverLog('В выбранной коллекции 901 адресов, добавлено 551.').includes('551'));
assert.ok(serverLog('Сохранено 32. Следующая перепроверка рабочих прокси через 15 мин.').includes('15'));
assert.equal(serverText('A local diagnostic explanation.'), 'A local diagnostic explanation.');
assert.equal(serverText('Не удалось создать резервную копию: ' + raw),t('maint.backupCreateFailed',{error:t('error.storage')}));
assert.equal(serverLog(Array(601).fill('TCP_TIMEOUT').join('\n')).split('\n').length,600);
lang='en';
assert.equal(serverText('Таймаут DNSBL должен быть от 0.1 до 30 секунд.'),'The DNSBL timeout must be between 0.1 and 30 seconds.');
lang='ru';
assert.equal(serverText('The DNSBL timeout must be between 0.1 and 30 seconds.'),'Таймаут DNSBL должен быть от 0.1 до 30 секунд.');
""")

    def test_api_contract_known_fields_no_retry_and_download_behavior(self):
        self.run_js(r"""
const plan = await failure({code:'invalid_plan',field:'url',target:3,error:raw});
assert.deepEqual([plan.code,plan.field,plan.target],['invalid_plan','url',3]);
const invalid = await failure({code:'invalid_plan',field:raw,target:raw,error:raw});
assert.deepEqual([invalid.field,invalid.target],[null,null]);
const issue = await failure({code:'E_VALIDATION_FIELD',line:15,error:raw},400,'/api/import/preview');
assert.ok(issue.message.includes('15'));
assert.equal((await failure({code:raw,error:raw})).code,undefined);
assert.equal(calls,4);
response = new Error(raw);
await assert.rejects(requestApi('/api/demo'),e=>e.message===t('error.unexpected'));
response = Object.assign(new Error(raw),{code:'session_required'});
await assert.rejects(requestApi('/api/demo'),e=>e.message===t('error.session')&&e.code==='session_required');
response = {ok:false,status:404};
assert.equal(await requestApi('/api/download/file',undefined,{download:true}),response);
response = {ok:false,status:304};
assert.equal(await requestApi('/api/state',undefined,{etag:'test'}),UNCHANGED);
assert.equal(calls,8);
""")
