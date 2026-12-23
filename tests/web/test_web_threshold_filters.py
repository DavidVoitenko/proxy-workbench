"""Exercise threshold summaries and exported counts with synthetic data in Node."""

from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'thresholds.js'
FIXTURE = r"""
const assert = require('node:assert/strict');
const {csv, transitions, bottlenecks} = window.PWBThresholds;
const level = (required, passed, failed, unknown, gained = 0, lost = 0) => ({
  required, passed, failed, unknown, gained, lost, targets:[{target:0, passed, failed, unknown}]
});
const sample = () => ({
  attempts:6, required:4, complete:4, partial:2, empty:1, invalid:8, unnumbered:4,
  levels:[
    level(1,5,0,2,1), level(2,4,1,2), level(3,4,1,2), level(4,4,1,2),
    level(5,3,1,3), level(6,3,3,1,0,1)
  ]
});
const reject = data => {
  for (const fn of [csv, transitions]) assert.throws(() => fn(data), TypeError);
};
"""


@unittest.skipUnless(shutil.which('node'), 'node is required for the UI tests')
class ThresholdFilterTests(unittest.TestCase):
    def run_js(self, checks):
        source = SCRIPT.read_text(encoding='utf-8')
        node_ok("'use strict'; const window = {};\n" + source + '\n' + FIXTURE + checks)

    def test_transitions_keep_the_current_level_and_original_objects(self):
        self.run_js("""
            const data = sample();
            const before = JSON.stringify(data);
            const selected = transitions(data);
            assert.deepEqual(selected.map(item => item.required), [1,2,4,5,6]);
            selected.forEach(item => assert.equal(item, data.levels[item.required - 1]));
            assert.equal(JSON.stringify(data), before);
            const empty = {complete:0, partial:0, empty:0, invalid:0, unnumbered:0};
            for (const attempts of [1,100]) {
              const levels = Array.from({length:attempts}, (_, i) => level(i+1, 0, 0, 0));
              const base = {...empty, attempts, levels};
              assert.deepEqual(transitions({...base, required:1}), [levels[0]]);
              assert.deepEqual(transitions({...base, required:attempts}), [...new Set([levels[0], levels.at(-1)])]);
            }
        """)

    def test_bottlenecks_sort_without_mutating_the_service_list(self):
        self.run_js("""
            const service = (target, failed, unknown) => Object.freeze({target, failed, unknown, passed:7-failed-unknown});
            const targets = Object.freeze([service(2,2,1), service(3,1,5), service(1,2,1), service(0,2,3)]);
            const ordered = bottlenecks({targets});
            assert.notEqual(ordered, targets);
            assert.deepEqual(ordered.map(item => item.target), [0,1,2,3]);
            assert.equal(ordered[0], targets[3]);
            assert.throws(() => bottlenecks({targets:[{target:0, failed:'2', unknown:0}]}), TypeError);
        """)

    def test_csv_has_every_level_but_no_metadata_or_target_fields(self):
        self.run_js(r"""
            const data = sample();
            const raw = '=CANARY,\r\nprivate';
            data.name = data.levels[2].url = data.levels[3].targets[0].name = raw;
            const before = JSON.stringify(data);
            const blob = csv(data);
            assert.equal(JSON.stringify(data), before);
            assert.ok(blob instanceof Blob);
            assert.equal(blob.type, 'text/csv;charset=utf-8');
            blob.text().then(text => assert.equal(text, [
              'attempts,current_required,required,passed,failed,unknown,gained,lost',
              '6,4,1,5,0,2,1,0',
              '6,4,2,4,1,2,0,0',
              '6,4,3,4,1,2,0,0',
              '6,4,4,4,1,2,0,0',
              '6,4,5,3,1,3,0,0',
              '6,4,6,3,3,1,0,1',
              ''
            ].join('\r\n'))).catch(err => { console.error(err); process.exitCode = 1; });
        """)

    def test_rejects_non_numeric_fields_injections_and_invalid_ranges(self):
        self.run_js(r"""
            for (const data of [null, false, 1, [], {}]) reject(data);
            for (const invalid of [-1, 0.5, NaN, Infinity, 2**53, '1', false, null, undefined, '=1,2\r\n3']) {
              for (const key of ['attempts','required','complete','partial','empty','invalid','unnumbered']) {
                reject({...sample(), [key]:invalid});
              }
              for (const key of ['required','passed','failed','unknown','gained','lost']) {
                const data = sample();
                data.levels[0][key] = invalid;
                reject(data);
              }
            }
            reject({...sample(), required:0});
            reject({...sample(), required:7});
            reject({...sample(), attempts:101, levels:Array.from({length:101}, (_, i) => level(i+1,4,1,2))});
            reject({...sample(), complete:Number.MAX_SAFE_INTEGER});
        """)

    def test_rejects_inconsistent_totals_indices_and_verdict_changes(self):
        self.run_js("""
            for (const mutate of [
              levels => levels.pop(),
              levels => levels.reverse(),
              levels => delete levels[1],
              levels => levels[1].required++,
              levels => levels[0].unknown++,
              levels => levels[0].gained++,
              levels => levels[3].lost++,
              levels => levels[5].lost++,
              levels => levels[2] = level(3,5,1,1),
              levels => levels[2].targets = [],
              levels => levels[2].targets[0].target = 1,
              levels => levels[2].targets[0].failed++,
              levels => levels[2].targets.push({...levels[2].targets[0], target:1}),
              levels => levels.forEach(item => item.targets.push({...item.targets[0]}))
            ]) {
              const data = sample();
              mutate(data.levels);
              reject(data);
            }
        """)
