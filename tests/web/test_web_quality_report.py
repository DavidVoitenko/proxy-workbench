"""Render the standalone history report from synthetic /api/quality responses."""

from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok, words_js


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'quality-report.js'
FIXTURE = r"""
const assert = require('node:assert/strict');
const day = 86400;
const start = Date.UTC(2026, 11, 1, 12, 30) / 1000;
const summary = (checks, passed, unique, latency_count = 0, median_ms = null, p95_ms = null) =>
  ({checks, passed, failed: checks - passed, unique, latency_count, median_ms, p95_ms});
const buckets = Array.from({length:7}, (_, i) => ({start:start + i * day, ...summary(0,0,0)}));
Object.assign(buckets[0], summary(6, 4, 4, 3, 80, 110));
Object.assign(buckets[6], summary(4, 4, 3, 3, 120, 150));
const fixture = {
  start, end:start + 7 * day, days:7, interval:day, limited:false, buckets,
  totals:summary(10,8,6,6,95,150),
  failures:{timeout:0, connection:1, http:1, other:0},
  failure_reasons:{dns:{count:1,unique:1,buckets:[1,0,0,0,0,0,0]},
                   http5:{count:1,unique:1,buckets:[1,0,0,0,0,0,0]}},
  comparison:{
    start:start - 7 * day, previous_unique:5, current_unique:6, previous_checks:8,
    previous_failures:{dns:2, tls:1}, matched:4, recovered:2, regressed:1, limited:false,
    before:summary(4,2,4,1,125,125), after:summary(4,3,4,1,0,0)
  },
  networks:{total:3,unknown:1, rows:[
    {...summary(3,2,3),asn:64512,matched:1}, {...summary(1,1,1),asn:64513,matched:1}
  ]}
};
const render = (data = fixture, locale = 'en') => { lang = locale; return buildQualityReport(data); };
"""


@unittest.skipUnless(shutil.which('node'), 'node is required for the UI tests')
class QualityReportTests(unittest.TestCase):
    def run_js(self, checks):
        words = words_js('qualityReport.', 'quality.', 'results.compare', 'cat.all', 'imp.reason')
        node_ok(words + "let lang = 'en';\nconst t = (key, values) => wordsIn(lang)(key, values);\n" + SCRIPT.read_text(encoding='utf-8') + '\n' + FIXTURE + '\n' + checks)

    def test_denominators_paired_changes_and_concentration(self):
        self.run_js(r"""
            const html = render();
            assert.match(html, /All<\/th><td>10<\/td><td>6<\/td><td>8<\/td><td>2<\/td><td>80%/);
            assert.match(html, /In both <b>4/);
            assert.match(html, /Recovered <b>2/);
            assert.match(html, /New failures <b>1/);
            assert.match(html, /50%<\/td><td>75%<\/td><td>\+25 pp/);
            assert.match(html, /P50, ms<\/th><td>125<\/td><td>0<\/td><td>-125/);
            assert.match(html, /DNS<\/th><td>1<\/td><td>1<\/td><td>10%<\/td><td>25%<\/td><td>-15 pp/);
            assert.match(html, /TLS<\/th><td>0<\/td><td>0<\/td><td>0%<\/td><td>12\.5%<\/td><td>-12\.5 pp/);
            assert.match(html, /Networks in sample <b>2 \/ 3/);
            assert.match(html, /Largest network share among known <b>60%/);
            assert.match(html, /Success rate <b>3 \/ 4 \(75%\)/);
        """)

    def test_static_html_rejects_raw_fields_and_does_not_modify_input(self):
        self.run_js(r"""
            const canary = 'CANARY</style><script src="https://secret.invalid/x"></script>';
            Object.assign(fixture, {url:canary, profile:canary, name:canary, address:'192.0.2.1', token:canary});
            fixture.networks.rows[0].provider = canary;
            fixture.failure_reasons[canary] = {count:6789, unique:6789};
            fixture.comparison.previous_failures[canary] = 6789;
            fixture.failure_reasons.dns.name = canary;
            fixture.comparison.after.median_ms = canary;
            fixture.totals.checked_at = canary;
            fixture.buckets[0].start = canary;
            fixture.buckets[6].checks = canary;
            fixture.networks.rows[1].unique = canary;
            const source = JSON.stringify(fixture);
            for (const locale of [canary, 'ru', 'uk', 'constructor', '__proto__']) {
              const html = render(fixture, locale);
              assert.match(html, /^<!doctype html>/);
              assert.match(html, /default-src 'none'/);
              assert.match(html, /@media print/);
              assert.match(html, /<\/body><\/html>$/);
              assert.doesNotMatch(html, /CANARY|64512|64513|6,?789|192\.0\.2\.1|ASN|<script|<iframe|<img|<link|src=|href=|https?:|url\(/i);
              assert.doesNotMatch(html, /NaN|Infinity|>undefined<|>null</);
            }
            assert.equal(JSON.stringify(fixture), source);
        """)

    def test_partial_history_keeps_counts_and_suppresses_changes(self):
        self.run_js(r"""
            for (const key of [fixture, fixture.comparison]) {
              key.limited = true;
              const html = render();
              assert.match(html, /Partial history/);
              assert.match(html, /Changes are omitted/);
              assert.match(html, /In both <b>4/);
              assert.match(html, /50%<\/td><td>75%<\/td><td>—/);
              assert.doesNotMatch(html, /[+-]\d+ pp|Recovered|New failures|>-125</);
              key.limited = false;
            }
        """)

    def test_intervals_use_utc_and_leave_gaps(self):
        self.run_js(r"""
            const html = render();
            assert.match(html, /2026-11-24 12:30:00 – 2026-12-01 12:30:00 UTC/);
            assert.match(html, /Intervals with checks <b>2 \/ 7/);
            assert.match(html, /Most failures in one interval <b>2 · 2026-12-01 12:30:00 UTC/);
            assert.match(html, /2026-12-07 12:30:00<\/th>/);
            assert.doesNotMatch(html, /2026-12-02/);
            const hourly = render({...fixture, interval:3600, end:start+day, days:1,
              buckets:[buckets[0], {...buckets[6],start:start+23*3600}]});
            assert.match(hourly, /Intervals · 1 hour/);
            assert.match(hourly, /Intervals with checks <b>2 \/ 24/);
            assert.match(hourly, /2026-12-02 11:30:00<\/th>/);
        """)

    def test_empty_absent_unmatched_and_invalid_measurements(self):
        self.run_js(r"""
            for (const empty of [null, {}, {totals:summary(0,0,0)}]) {
              const html = render(empty);
              assert.match(html, /No comparable checks/);
              assert.match(html, /<table>/);
              assert.doesNotMatch(html, />0%<|NaN|Infinity|>undefined<|>null</);
            }
            fixture.comparison.matched = 0;
            fixture.comparison.previous_checks = 0;
            fixture.comparison.previous_failures = {};
            fixture.totals.median_ms = -1;
            fixture.totals.p95_ms = Infinity;
            fixture.networks = {total:0, unknown:6, rows:[]};
            const html = render();
            assert.match(html, /No comparable pairs/);
            assert.match(html, /Unknown network <b>6/);
            assert.doesNotMatch(html, /Recovered|New failures|Networks in sample|Infinity|>-1<|NaN/);
            delete fixture.comparison;
            delete fixture.networks;
            assert.doesNotMatch(render(), /Previous period|Network coverage|in both periods/);
        """)

    def test_report_locales_and_fallback_are_deterministic(self):
        self.run_js("""
            assert.match(render(fixture,'ru'), /Динамика качества проверок/);
            assert.match(render(fixture,'ru'), /-12,5 п. п./);
            assert.match(render(fixture,'uk'), /Динаміка якості перевірок/);
            assert.match(render(fixture,'uk'), /<html lang="uk">/);
            assert.match(render(fixture,'es'), /<html lang="es">[^]*Período actual/);
            assert.match(render(fixture,'ar'), /<html lang="ar" dir="rtl">[^]*الفترة الحالية/);
            assert.match(render(fixture,'ar'), /<bdi>2026-12-07 12:30:00<.bdi>/);
            assert.doesNotMatch(render(), /<bdi>/);
            assert.equal(render(fixture,'xx'), render());
        """)

    def test_missing_paired_latencies_do_not_create_a_speed_change(self):
        self.run_js(r"""
            fixture.comparison.after.latency_count = 0;
            fixture.comparison.after.median_ms = null;
            fixture.comparison.after.p95_ms = null;
            const html = render();
            assert.match(html, /P50, ms<\/th><td>—<\/td><td>—<\/td><td>—/);
            assert.match(html, /P95, ms<\/th><td>—<\/td><td>—<\/td><td>—/);
            assert.match(html, /\+25 pp/);
            assert.doesNotMatch(html, />-125</);
        """)
