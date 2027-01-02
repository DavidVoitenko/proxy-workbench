"""Browser fetch timeout helper must work without AbortSignal.timeout."""
from __future__ import annotations

from pathlib import Path
import unittest

from tests.support import web_support

ROOT = Path(__file__).resolve().parents[2]


class FetchTimeoutCompatTests(unittest.TestCase):
    def test_no_abort_signal_timeout_in_browser_scripts(self):
        targets = [
            *sorted((ROOT / 'frontend' / 'app').glob('*.js')),
            *sorted((ROOT / 'proxy_workbench' / 'ui').glob('*.js')),
            ROOT / 'proxy_workbench' / 'sites' / 'connection_review_frame.py',
        ]
        hits = []
        for path in targets:
            text = path.read_text(encoding='utf-8')
            if 'AbortSignal.timeout' in text:
                hits.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(hits, [])

    def test_language_and_api_works_without_abort_signal_timeout(self):
        src = (ROOT / 'frontend' / 'app' / 'language-and-api.js').read_text(encoding='utf-8')
        start = src.index('const UNCHANGED = Symbol')
        end = src.index("  if (wantsEtag && response.status === 304) return UNCHANGED;")
        snippet = src[start:end] + "  return response.json();\n}\n"
        script = (
            "const assert = require('node:assert/strict');\n"
            "const savedTimeout = AbortSignal.timeout;\n"
            "AbortSignal.timeout = undefined;\n"
            "const activeTimers = new Set();\n"
            "const realSetTimeout = setTimeout;\n"
            "const realClearTimeout = clearTimeout;\n"
            "global.setTimeout = (fn, ms) => { const id = realSetTimeout(fn, ms); activeTimers.add(id); return id; };\n"
            "global.clearTimeout = id => { activeTimers.delete(id); return realClearTimeout(id); };\n"
            "let mode = 'ok';\n"
            "global.fetch = (url, opts) => new Promise((resolve, reject) => {\n"
            "  if (mode === 'hang') {\n"
            "    opts.signal.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), {name: 'AbortError'})));\n"
            "    return;\n"
            "  }\n"
            "  if (url === '/api/session') return resolve({ok: true, status: 200, json: async () => ({session: 's1'})});\n"
            "  return resolve({ok: true, status: 200, json: async () => ({ok: true})});\n"
            "});\n"
            "const t = k => k;\n"
            "const uiLabel = k => k;\n"
            "let savedSettingsForm = null;\n"
            + snippet +
            "(async () => {\n"
            "  const res = await requestApi('/api/ping', undefined, {timeoutMs: 100});\n"
            "  assert.equal(res.ok, true);\n"
            "  assert.equal(activeTimers.size, 0, 'timer leaked on success');\n"
            "  mode = 'hang';\n"
            "  await assert.rejects(() => requestApi('/api/slow', undefined, {timeoutMs: 30}), /error\\.timeout/);\n"
            "  assert.equal(activeTimers.size, 0, 'timer leaked on timeout');\n"
            "})().finally(() => { AbortSignal.timeout = savedTimeout; });\n"
        )
        web_support.node_ok(script)

    def test_program_closed_page_and_main_work_without_abort_signal_timeout(self):
        page_src = (ROOT / 'proxy_workbench' / 'ui' / 'program-closed-page.js').read_text(encoding='utf-8')
        script = (
            "const assert = require('node:assert/strict');\n"
            "AbortSignal.timeout = undefined;\n"
            "let timers = 0;\n"
            "const rSet = setTimeout, rClr = clearTimeout;\n"
            "global.setTimeout = (fn, ms) => { timers++; return rSet(fn, ms); };\n"
            "global.clearTimeout = id => { timers--; return rClr(id); };\n"
            "let mode = 'ok';\n"
            "global.fetch = (url, opts) => new Promise((resolve, reject) => {\n"
            "  if (mode === 'hang') {\n"
            "    opts.signal.addEventListener('abort', () => reject(new Error('abort')));\n"
            "    return;\n"
            "  }\n"
            "  resolve({headers: {get: k => k === 'Server' ? 'ProxyWorkbench/4.8' : null}});\n"
            "});\n"
            "const look = {onclick: null}, bye = {onclick: null, dataset: {done: 'done'}};\n"
            "global.document = {hidden: false, querySelector: s => s === '.gone-look' ? look : bye, addEventListener(){}};\n"
            "global.location = {reload(){}};\n"
            + page_src.replace('setTimeout(resolve, time)', 'rSet(resolve, time)').replace(
                '(async () => {',
                'global.__run = async () => { assert.equal(await answers(), true); assert.equal(timers, 0); }; if (false) (async () => {'
            ) +
            "\nglobal.__run();\n"
        )
        web_support.node_ok(script)

        main_src = (ROOT / 'frontend' / 'app' / 'program-closed.js').read_text(encoding='utf-8')
        main_script = (
            "const assert = require('node:assert/strict');\n"
            "AbortSignal.timeout = undefined;\n"
            "global.CSSLayerBlockRule = undefined;\n"
            "global.location = {protocol: 'http:', hostname: '127.0.0.1', pathname: '/'};\n"
            "global.navigator = {platform: 'Linux'};\n"
            "global.document = {styleSheets: [{cssRules: [{cssText: '.gone-card{color:red}'}]}], addEventListener(){}, documentElement: {}};\n"
            "global.MutationObserver = class { observe(){} };\n"
            "global.addEventListener = () => {};\n"
            "global.t = k => k;\n"
            "const rSet = setTimeout, rClr = clearTimeout;\n"
            "let cleared = 0;\n"
            "global.setTimeout = (fn, ms) => rSet(fn, ms);\n"
            "global.clearTimeout = id => { cleared++; return rClr(id); };\n"
            "global.fetch = (url, opts) => Promise.resolve({headers: {get: () => 'ProxyWorkbench/4.8'}});\n"
            + main_src.replace(
                'return {suspect, forget, expected: () => { quiet = true; }};',
                'return {answers, style, suspect, forget, expected: () => { quiet = true; }};'
            ) +
            "\n(async () => {\n"
            "  assert.equal(await programClosed.answers(), true);\n"
            "  assert.ok(cleared >= 1);\n"
            "  assert.match(programClosed.style(), /\\.gone-card/);\n"
            "})();\n"
        )
        web_support.node_ok(main_script)


if __name__ == '__main__':
    unittest.main()
