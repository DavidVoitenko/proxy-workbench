"""Exercise the local change filters and aggregate CSV without a browser or server."""

from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'quality-changes.js'
FIXTURE = r"""
const assert = require('node:assert/strict');
const {select, delta, csv} = window.PWBQualityChanges;
const pass = (latency_ms, at = 10) => Object.freeze({at, passed:true, latency_ms, reason:null});
const fail = (reason, at = 10) => Object.freeze({at, passed:false, latency_ms:null, reason});
const row = (proxy, group, previous, current) => Object.freeze({proxy, group, previous, current});
const pair = (proxy, before, after) => row(proxy, 'steady_pass', pass(before), pass(after, 40));
const rows = Object.freeze([
  pair('h', 1, 1.5), pair('g', 100, 0), pair('f', 0, 100), pair('e', 0, 0), pair('d', 1, null),
  row('c', 'only_current', null, fail('dns', 30)),
  row('b', 'only_previous', fail('tls', 12), null),
  row('a', 'steady_fail', fail('dns'), fail('tls', 20)),
  row('i', 'recovered', fail('dns'), pass(0, 50)),
  row('j', 'regressed', pass(10), fail('timeout', 30))
]);
const ids = options => select(rows, options).map(r => r.proxy).join('');
"""


@unittest.skipUnless(shutil.which('node'), 'node is required for the UI tests')
class QualityChangeFilterTests(unittest.TestCase):
    def run_js(self, checks):
        source = SCRIPT.read_text(encoding='utf-8')
        node_ok("'use strict'; const window = {};\n" + source + '\n' + FIXTURE + checks)

    def test_only_measured_successful_pairs_have_deltas(self):
        self.run_js("""
            assert.deepEqual(rows.map(delta), [0.5,-100,100,0,null,null,null,null,null,null]);
            for (const invalid of [-1, null, undefined, '0', false, Infinity, NaN]) {
              assert.equal(delta(pair('x', invalid, 1)), null);
              assert.equal(delta(pair('x', 1, invalid)), null);
            }
            const failed = {...fail('dns'), latency_ms:23};
            assert.equal(delta({previous:failed, current:pass(0)}), null);
            assert.equal(delta({previous:pass(0), current:failed}), null);
        """)

    def test_direction_threshold_is_inclusive_but_zero_is_unchanged(self):
        self.run_js("""
            assert.equal(ids({group:'slower'}), 'f');
            assert.equal(ids({group:'faster'}), 'g');
            assert.equal(ids({group:'slower', threshold:0.5}), 'fh');
            assert.equal(ids({group:'slower', threshold:'0'}), 'fh');
            assert.equal(ids({group:'faster', threshold:0}), 'g');
            assert.equal(ids({group:'faster', threshold:101}), '');
            for (const threshold of ['', -1, NaN, Infinity]) {
              assert.equal(ids({group:'slower', threshold}), 'f');
            }
        """)

    def test_last_failure_and_literal_address_search_compose(self):
        self.run_js("""
            assert.equal(ids({reason:'dns'}), 'ic');
            assert.equal(ids({reason:'tls'}), 'ab');
            assert.equal(ids({reason:'dns', group:'steady_fail'}), '');
            assert.equal(ids({reason:'dns', group:'recovered', q:'I'}), 'i');
            assert.equal(ids({group:'steady_pass'}), 'defgh');
            const ipv6 = row('http://[2001:db8::1]:80', 'regressed', pass(1), fail('timeout', 30));
            const sample = [ipv6, ...rows];
            assert.deepEqual(select(sample, {q:'[2001:DB8', reason:'timeout'}), [ipv6]);
            assert.deepEqual(select(sample, {q:'.*'}), []);
            assert.deepEqual(select(sample, {q:'timeout'}), []);
        """)

    def test_order_and_address_ties_preserve_inputs_and_row_identity(self):
        self.run_js("""
            assert.equal(ids(), 'jiadefghcb');
            assert.equal(ids({order:'address'}), 'abcdefghij');
            assert.equal(ids({order:'recent'}), 'idefghcjab');
            assert.equal(ids({order:'latency'}), 'fhegabcdij');
            assert.equal(select(rows)[0], rows[9]);
            assert.deepEqual(select([]), []);
        """)

    def test_csv_has_only_fixed_labels_and_counts_including_empty_groups(self):
        self.run_js(r"""
            const canary = '=CANARY,\r\nprivate';
            const blob = csv([
              ...select(rows, {group:'steady_pass'}), pair('z', 1, 0.75),
              {...row(canary, 'only_current', null, fail(canary, 123456)), name:canary},
              {group:canary}, {group:'__proto__'}
            ]);
            assert.ok(blob instanceof Blob);
            assert.equal(blob.type, 'text/csv;charset=utf-8');
            blob.text().then(text => assert.equal(text, [
              'group,addresses,paired_latency,slower,faster,unchanged',
              'regressed,0,0,0,0,0',
              'recovered,0,0,0,0,0',
              'steady_fail,0,0,0,0,0',
              'steady_pass,6,5,2,2,1',
              'only_current,1,0,0,0,0',
              'only_previous,0,0,0,0,0',
              ''
            ].join('\r\n'))).catch(err => { console.error(err); process.exitCode = 1; });
        """)
