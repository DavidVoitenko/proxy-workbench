"""Exercise the anonymous report through the actual button handlers, offline."""

from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok, words_js


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'share-report.js'
DOM = r"""
const assert = require('node:assert/strict');
let lang = 'en', state = {}, download, blob, printed = 0, revoked = 0;
const elements = new Map(), calls = [];
const $ = id => elements.get(id);
function element(id) {
  const handlers = {};
  const el = {
    addEventListener(type, fn) { handlers[type] = fn; },
    emit(type) { return handlers[type](); },
    set innerHTML(html) {
      for (const [, name] of html.matchAll(/\bid="([^"]+)"/g)) element(name);
    },
    setAttribute() {}, removeAttribute(name) { delete this[name]; },
    showModal() { this.open = true; }, close() { this.open = false; this.emit('close'); },
    click() { if (!this.disabled) return this.emit('click'); }
  };
  elements.set(id, el);
  return el;
}
const document = element('document');
document.createElement = tag => {
  assert.equal(tag, 'a');
  return {click() { download = this.download; }, remove() {}};
};
document.body = {appendChild() {}};
const Blob = class { constructor(parts) { this.html = parts.join(''); } };
const URL = {createObjectURL(file) { blob = file; return 'blob:local'; }, revokeObjectURL() { revoked++; }};
const setTimeout = fn => fn();
element('share-report');
const dialog = element('share-report-dialog');
const current = {
  published: true, published_state: 'partial', published_at: 1700200000, state: 'complete',
  generation: '.generation-current01', scope_candidates: 20, checked: 1, passed: 8,
  published_checked: 20, published_passed: 8, exported: 4, available: 1, expired_count: 3,
  stop_reason: 'complete', comparison_key: 'a'.repeat(64),
  profile: 'CANARY', targets: [{name:'CANARY',url:'https://CANARY.invalid'}],
  reputation: {counts: {clean:10, unknown:8, listed:1, local_denied:1, CANARY:99999}},
  network_id:'CANARY', query:'CANARY', log:'CANARY', token:'CANARY', paths:['/tmp/CANARY'],
  breakdown: {countries:{CANARY:5}}, rows: [{proxy:'192.0.2.1:8080',note:'CANARY'}]
};
const after = {...current, checked:20, current:true};
const before = {...after, current:false, checked:10, scope_candidates:10, passed:3, exported:2,
                published_at:1700100000, generation:'.generation-previous1'};
let reports = [before, after];
let comparison = {comparable:true, added:3, removed:1, retained:1, error:'CANARY'};
let api = async (path, body) => {
  assert.equal(body, undefined);
  calls.push(path);
  if (path === '/api/exports/reports') return {reports};
  if (path.startsWith('/api/exports/compare?')) return comparison;
  throw Error('CANARY');
};
"""
CONTROLS = r"""
const el = suffix => $('share-report-' + suffix);
const frame = el('frame');
frame.contentDocument = {querySelector() { return frame.srcdoc?.includes('<table>'); }};
frame.contentWindow = {print() { printed++; }};
function publish(snapshot = current) {
  state = {export:snapshot, log:'CANARY'};
  document.emit('pwb:state');
}
async function preview(snapshot) {
  publish(snapshot);
  await el('preview').click();
  assert.ok(dialog.open);
  return frame.srcdoc;
}
"""


@unittest.skipUnless(shutil.which('node'), 'node is required for the UI tests')
class ShareReportTests(unittest.TestCase):
    def run_js(self, checks):
        history_script = SCRIPT.with_name('quality-report.js').read_text(encoding='utf-8')
        words = words_js('shareReport.', 'qualityReport.', 'quality.', 'results.compare', 'common.close', 'reputation.unknown', 'cat.all', 'imp.reason')
        node_ok(words + "const t = (key, values) => wordsIn(lang)(key, values);\n" + DOM + history_script + '\n' + SCRIPT.read_text(encoding='utf-8') + CONTROLS +
                '\n(async () => {\n' + checks + '\n})().catch(err => {console.error(err); process.exitCode = 1;});')

    def test_history_preview_freezes_aggregates_and_keeps_snapshot_report_separate(self):
        self.run_js(r"""
            const data = {days: 7, start: 1700000000, end: 1700604800, interval: 86400,
              totals: {checks: 8, passed: 6, failed: 2, unique: 4, latency_count: 6,
                       median_ms: 99, p95_ms: 500}, failures: {timeout: 2}, buckets: [],
              profile: 'CANARY', targets: current.targets, network_id: 'CANARY'};
            previewQualityHistory(data);
            assert.equal(dialog.open, true);
            assert.match(el('title').textContent, /Quality over time/);
            const html = frame.srcdoc;
            assert.match(html, /75%/);
            assert.doesNotMatch(html, /CANARY|<script|https?:/);
            frame.emit('load');
            el('print').click();
            assert.equal(printed, 1);
            publish({...current, generation:'.generation-next0000'});
            assert.doesNotMatch(el('status').textContent, /publication changed/);
            el('save').click();
            assert.equal(download, 'quality-history.html');
            assert.equal(blob.html, html);
            assert.deepEqual(calls, []);
            lang = 'ru';
            document.emit('pwb:language');
            assert.match(el('title').textContent, /Отчёт о динамике качества/);
            assert.match(frame.srcdoc, /Динамика качества проверок/);
            el('close').click();
            assert.equal(frame.srcdoc, undefined);
            lang = 'en';
            await preview();
            assert.equal(el('title').textContent, 'Check report');
            el('save').click();
            assert.equal(download, 'check-report.html');
            assert.notEqual(blob.html, html);
        """)

    def test_only_published_snapshots_can_be_previewed(self):
        self.run_js("""
            assert.ok(el('preview').disabled);
            for (const invalid of [{published:false}, {state:'error'}, {kind:'diagnostic'},
                                   {kind:'selection'}, {selection_requested:1}, {exported:-1}]) {
              publish({...current, ...invalid});
              await el('preview').click();
              assert.ok(el('preview').disabled);
            }
            assert.deepEqual(calls, []);
            assert.ok(!dialog.open);
            assert.equal(download, undefined);
        """)

    def test_nearest_comparable_report_and_identical_private_preview_download_print(self):
        self.run_js(r"""
            reports.push({...before, generation:'.generation-older000', published_at:1700000000},
                         {...before, generation:'.generation-newer000', published_at:1700300000},
                         {...before, generation:'.generation-mismatch', published_at:1700199999,
                          comparison_key:'b'.repeat(64)});
            const html = await preview();
            assert.deepEqual(calls, ['/api/exports/reports',
              '/api/exports/compare?before=.generation-previous1&after=.generation-current01']);
            assert.match(html, /Full coverage/);
            assert.match(html, /Only part of the set was admitted/);
            assert.match(html, /Checked<\/th><td>10<\/td><td>20<\/td><td>\+10/);
            assert.match(html, /30%<\/td><td>40%<\/td><td>\+10 pp/);
            assert.match(html, /Added <b>3/);
            assert.match(html, /Still eligible <b>1/);
            assert.match(html, /Expired <b>3/);
            assert.match(html, /Unknown <b>8/);
            for (const date of [before.published_at, after.published_at])
              assert.ok(html.includes(new Date(date*1000).toISOString().slice(0,19).replace('T',' ')));
            assert.doesNotMatch(html, /CANARY|99999|192\.0\.2\.1|\.generation-|a{64}|<script|<iframe|href=|src=|https?:/i);
            assert.match(html, /default-src 'none'/);
            assert.equal(blob, undefined);
            assert.equal(printed, 0);
            frame.emit('load');
            el('print').click();
            assert.equal(printed, 1);
            publish({...current, generation:'.generation-another1'});
            assert.match(el('status').textContent, /publication changed/);
            el('save').click();
            assert.equal(download, 'check-report.html');
            assert.equal(blob.html, html);
            assert.equal(revoked, 1);
            el('close').click();
            assert.equal(frame.srcdoc, undefined);
            assert.ok(el('print').disabled && el('save').disabled);
        """)

    def test_partial_snapshot_and_history_failure_preserve_original_counts(self):
        self.run_js(r"""
            api = async () => { throw Error('CANARY'); };
            const html = await preview({...current, published_checked:10, stale:true, stop_reason:'stopped'});
            assert.match(html, /Partial check/);
            assert.match(html, /out of date/);
            assert.match(html, /Checked<\/th><td>10/);
            assert.match(html, /50%/);
            assert.match(html, /80%/);
            assert.match(html, /Changes are omitted/);
            assert.doesNotMatch(html, /CANARY|<td>\+|Previous comparable/);
            lang = 'ru';
            document.emit('pwb:language');
            assert.match(frame.srcdoc, /Частичная проверка/);
            lang = 'uk';
            document.emit('pwb:language');
            assert.match(frame.srcdoc, /Часткова перевірка/);
            lang = 'CANARY';
            document.emit('pwb:language');
            assert.equal(frame.srcdoc, html);
        """)

    def test_missing_and_invalid_values_are_never_coerced_to_counts_or_html(self):
        self.run_js(r"""
            reports = [];
            const html = await preview({...current, published_checked:null, published_passed:null,
              passed:'<script>CANARY</script>', published_at:'CANARY', stop_reason:'CANARY',
              expired_count:-5, available:true, reputation:{counts:{clean:'CANARY', listed:1.5}}});
            assert.match(html, /Coverage unconfirmed/);
            assert.match(html, /Checked<\/th><td>—/);
            assert.match(html, /Matched<\/th><td>—/);
            assert.doesNotMatch(html, /CANARY|<script|>1\.5<|NaN|Infinity|>undefined<|Still eligible/);
            el('close').click();
            const empty = await preview({...current, published_checked:0, published_passed:0,
              scope_candidates:0, exported:0, available:0, expired_count:0, published_state:'empty'});
            assert.match(empty, /export contained no entries/);
            assert.match(empty, /Matched \/ checked<\/th><td>—/);
        """)

    def test_unverified_comparison_does_not_show_deltas(self):
        self.run_js("""
            comparison = {comparable:false, added:100, reason:'CANARY'};
            const html = await preview();
            assert.doesNotMatch(html, /CANARY|Added|Change<|Previous comparable/);
            el('close').click();
            reports = [after];
            assert.match(await preview(), /No earlier completed export/);
        """)

    def test_late_response_cannot_replace_a_new_preview(self):
        self.run_js("""
            let finish;
            api = () => new Promise(resolve => {finish = resolve;});
            publish();
            const pending = el('preview').click();
            el('close').click();
            api = async () => ({reports:[]});
            const latest = await preview({...current, generation:'.generation-next0000', exported:0});
            finish({reports});
            await pending;
            assert.equal(frame.srcdoc, latest);
        """)
