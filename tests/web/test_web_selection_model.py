"""Exercise address selection across result pages without a browser or server."""

from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'selection.js'
FIXTURE = r"""
const assert = require('node:assert/strict');
const {capture, select, filter} = window.PWBSelection;
const chosen = new Set(), records = new Map(), visible = new Set();
const row = (proxy, detail_token, latency_ms) => Object.freeze({proxy, detail_token, latency_ms});
const ids = options => filter(records, visible, options).map(r => r.proxy);
"""


@unittest.skipUnless(shutil.which('node'), 'node is required for the UI tests')
class SelectionModelTests(unittest.TestCase):
    def run_js(self, checks):
        source = SCRIPT.read_text(encoding='utf-8')
        node_ok("'use strict'; const window = {};\n" + source + '\n' + FIXTURE + checks)

    def test_capture_keeps_only_measurement_identity_and_display_fields(self):
        self.run_js("""
            const fields = {
              proxy:'a', detail_token:'t1', checked_at:23, profile_id:'p', profile_revision:3,
              collection_id:'c', network_id:'n', access_id:'a1', access_revision:2,
              freshness:'fresh', country:'US', latency_ms:0
            };
            const raw = Object.freeze({
              ...fields, position:99, notes:'private', tags:['private'], source_keys:['private'],
              samples:[{target:1}], extra:'private'
            });
            assert.deepEqual(capture(raw, 7), {...fields, position:7});
            select(chosen, records, Object.freeze([raw]), 6, true);
            assert.deepEqual(records.get('a'), {...fields, position:7});
        """)

    def test_first_measurement_survives_duplicates_until_deselection(self):
        self.run_js("""
            const first = row('a', 't1'), next = row('a', 't2');
            const page = Object.freeze([first, next, row('b', 't3')]);
            assert.equal(select(chosen, records, page, 10, true), true);
            const saved = records.get('a');
            assert.deepEqual(saved, capture(first, 11));
            assert.equal(records.get('b').position, 13);
            select(chosen, records, [next], 20, true);
            assert.equal(records.get('a'), saved);
            assert.deepEqual([...chosen], ['a', 'b']);
            assert.equal(select(chosen, records, [next, first], 20, false), true);
            assert.deepEqual([...chosen], ['b']);
            assert.deepEqual([...records.keys()], ['b']);
            select(chosen, records, [next], 20, true);
            assert.deepEqual(ids(), ['b', 'a']);
            assert.deepEqual(records.get('a'), capture(next, 21));
        """)

    def test_limit_counts_unique_addresses_and_rejects_the_whole_page(self):
        self.run_js("""
            const page = Array.from({length:1000}, (_, i) => row(String(i), i));
            select(chosen, records, page.slice(0, 999), 0, true);
            const before = [...records];
            assert.equal(select(chosen, records, [page[0], page[999], row('extra', 1000)], 999, true), false);
            assert.deepEqual([...chosen], before.map(([proxy]) => proxy));
            assert.deepEqual([...records], before);
            assert.equal(select(chosen, records, [page[999], page[999], page[0]], 999, true), true);
            assert.equal(chosen.size, 1000);
            assert.equal(records.get('999').position, 1000);
            assert.equal(select(chosen, records, page, 0, true), true);
            assert.equal(select(new Set(), new Map(), page.slice(0, 3), 0, true, 2), false);
        """)

    def test_visibility_and_literal_search_follow_the_current_page(self):
        self.run_js("""
            const ip = 'http://[2001:db8::1]:80';
            select(chosen, records, [row(ip, 't1'), row('b', 'secret')], 0, true);
            visible.add(ip);
            assert.deepEqual(ids({where:'here', q:'[2001:DB8'}), [ip]);
            assert.deepEqual(ids({where:'elsewhere'}), ['b']);
            visible.clear();
            visible.add('b');
            assert.deepEqual(ids({where:'here', q:'[2001:DB8'}), []);
            assert.deepEqual(ids({where:'elsewhere'}), [ip]);
            assert.deepEqual(ids({q:'.*'}), []);
            assert.deepEqual(ids({q:'secret'}), []);
            assert.deepEqual(ids(), [ip, 'b']);
        """)

    def test_sort_ties_and_unknown_latencies_preserve_selection_order(self):
        self.run_js("""
            const values = [null, 5, 0, -1, 5, undefined, '0', NaN, Infinity, false];
            const proxies = [...'jihgfedcba'];
            proxies.forEach((p, i) => select(chosen, records, [row(p, i, values[i])], i % 2, true));
            const before = [...records];
            assert.deepEqual(ids({order:'address'}), [...'abcdefghij']);
            assert.deepEqual(ids({order:'position'}), [...'bdfhjacegi']);
            assert.deepEqual(ids({order:'latency'}), [...'hfiabcdegj']);
            assert.deepEqual(ids(), proxies);
            assert.deepEqual([...records], before);
            assert.notEqual(filter(records, visible), filter(records, visible));
            assert.equal(filter(records, visible)[0], records.get('j'));
        """)
