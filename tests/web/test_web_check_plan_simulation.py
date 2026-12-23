"""Check threshold examples locally with synthetic outcomes only."""

from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'check-plan.js'
FIXTURE = r"""
const assert = require('node:assert/strict');
const {simulate} = window.PWBCheckPlan;
const plan = Object.freeze({targets:2, attempts:3, required:2, allowed:1, fail_fast:true});
"""


@unittest.skipUnless(shutil.which('node'), 'node is required for the UI tests')
class CheckPlanSimulationTests(unittest.TestCase):
    def run_js(self, checks):
        source = SCRIPT.read_text(encoding='utf-8')
        node_ok("'use strict'; const window = {};\n" + source + '\n' + FIXTURE + checks)

    def test_round_order_stop_and_unmodified_inputs(self):
        self.run_js("""
            const outcomes = Object.freeze(['--?', '+++']);
            const result = simulate(plan, outcomes);
            assert.deepEqual(result, {
              state:'failed', processed:3, skipped:3, stop:{target:0, attempt:2}, next:null,
              rows:[
                {passed:0, failed:2, remaining:1, needed:2, state:'failed'},
                {passed:1, failed:0, remaining:2, needed:1, state:'pending'}
              ]
            });
            result.rows[0].failed = 0;
            assert.equal(simulate(plan, outcomes).rows[0].failed, 2);
        """)

    def test_unknown_pauses_even_when_verdict_is_certain(self):
        self.run_js("""
            const passed = simulate(plan, ['++?', '++-']);
            assert.equal(passed.state, 'passed');
            assert.equal(passed.processed, 4);
            assert.deepEqual(passed.next, {target:0, attempt:3});
            assert.equal(passed.rows[1].failed, 0);
            const failed = simulate({...plan, fail_fast:false}, ['--+', '+?-']);
            assert.equal(failed.state, 'failed');
            assert.deepEqual(failed.next, {target:1, attempt:2});
            assert.equal(failed.stop, null);
            assert.equal(failed.skipped, 0);
            assert.equal(failed.processed, 3);
            assert.equal(failed.rows[0].needed, 2);
        """)

    def test_limits_and_last_attempt_failure(self):
        self.run_js("""
            const one = {targets:1, attempts:1, required:1, allowed:0, fail_fast:true};
            assert.deepEqual(simulate(one, ['-']), {
              state:'failed', processed:1, skipped:0, stop:null, next:null,
              rows:[{passed:0, failed:1, remaining:0, needed:1, state:'failed'}]
            });
            const max = {...one, targets:20, attempts:100, allowed:99, issues:[]};
            const outcomes = Array(20).fill('+'.repeat(100));
            const full = simulate(max, outcomes);
            assert.equal(full.state, 'passed');
            assert.equal(full.processed, 2000);
            assert.equal(full.rows[19].needed, 0);
            outcomes[18] = '-'.repeat(100);
            const lastRound = simulate(max, outcomes);
            assert.equal(lastRound.skipped, 1);
            assert.deepEqual(lastRound.stop, {target:18, attempt:100});
        """)

    def test_invalid_input_including_unreached_cells(self):
        self.run_js(r"""
            for (const invalid of [null, undefined, [], {}, 1, 'plan']) {
              assert.throws(() => simulate(invalid, ['+++', '+++']), TypeError);
            }
            for (const [key, values] of Object.entries({
              targets:[0, 21, 1.5, '2'], attempts:[0, 101, 2.5, '3'], required:[0, 4, 1.5, '2'],
              allowed:[0, 2, '1', null], fail_fast:[0, 1, null, 'false']
            })) {
              for (const value of [...values, undefined]) {
                assert.throws(() => simulate({...plan, [key]:value}, ['+++', '+++']), TypeError);
              }
            }
            assert.throws(() => simulate({...plan, targets:21}, Array(21).fill('+++')), TypeError);
            assert.throws(() => simulate({...plan, attempts:101, allowed:99}, Array(2).fill('+'.repeat(101))), TypeError);
            for (const input of [null, undefined, '+++', [], ['+++'], Array(3).fill('+++'), Array(2),
                                 ['---', null], ['---', ['+', '+', '+']], ['???', '++'], ['???', '++++'],
                                 ['???', '++\n'], ['---', '++x'], ['???', ' +?']]) {
              assert.throws(() => simulate(plan, input), TypeError);
            }
        """)

    def test_exhaustive_two_target_reference(self):
        self.run_js("""
            // Find the cut in a complete schedule, then count each target's visible prefix.
            const schedule = [];
            for (let attempt = 1; attempt <= 3; attempt++) {
              for (const target of [0, 1]) schedule.push({target, attempt});
            }
            const count = (series, symbol) => series.split(symbol).length - 1;
            function reference({required, fail_fast}, outcomes) {
              const unknown = schedule.findIndex(({target, attempt}) => outcomes[target][attempt - 1] === '?');
              const failure = schedule.findIndex(({target, attempt}) =>
                count(outcomes[target].slice(0, attempt), '-') > 3 - required);
              const paused = unknown < 0 ? 6 : unknown;
              const halted = fail_fast && failure >= 0 ? failure + 1 : 6;
              const processed = Math.min(paused, halted);
              const rows = outcomes.map((series, target) => {
                const seen = schedule.slice(0, processed).filter(step => step.target === target).length;
                const passed = count(series.slice(0, seen), '+');
                const remaining = 3 - seen, needed = Math.max(required - passed, 0);
                const state = needed > remaining ? 'failed' : needed ? 'pending' : 'passed';
                return {passed, failed:seen - passed, remaining, needed, state};
              });
              const states = rows.map(row => row.state);
              const state = states.includes('failed') ? 'failed' : states.includes('pending') ? 'pending' : 'passed';
              const stop = halted <= paused && halted < 6 ? schedule[failure] : null;
              const next = stop ? null : schedule[unknown] ?? null;
              return {state, processed, skipped:stop ? 6 - processed : 0, stop, next, rows};
            }
            let series = [''];
            for (let i = 0; i < 3; i++) series = series.flatMap(s => [s + '+', s + '-', s + '?']);
            for (const required of [1, 2, 3]) for (const fail_fast of [false, true]) {
              const config = {...plan, required, allowed:3 - required, fail_fast};
              for (const a of series) for (const b of series) {
                assert.deepEqual(simulate(config, [a,b]), reference(config, [a,b]),
                                 JSON.stringify({required, fail_fast, a, b}));
              }
            }
        """)
