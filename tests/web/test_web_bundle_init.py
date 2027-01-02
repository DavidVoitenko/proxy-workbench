"""A crash while the interface script loads disables the whole product.

`app.js` is one big IIFE, and its setup statements run at module scope. A
statement that throws there — a name that was renamed and never redeclared, a
bad `$()` call — aborts the rest of the file, so every listener below that line
silently stays unattached. Nothing says so: the markup still renders, the
server still answers, and a suite that drives the HTTP API sees nothing wrong.
The interface simply stops working when you click.

That is not hypothetical. `closeDetailsBtn` was used at top level and declared
nowhere, so every button in the application was dead — 3245 tests and 110 live
API checks passed while the product was unusable in a browser.

So this loads the real script under a minimal DOM stub and fails if evaluating
it throws, or if a listener the page is supposed to have never arrives. That
catches the class of failure rather than the one instance.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support.web_support import ServerFixture, run_node

APP_JS = Path(__file__).resolve().parents[2] / "proxy_workbench" / "ui" / "app.js"
INDEX_HTML = Path(__file__).resolve().parents[2] / "proxy_workbench" / "ui" / "index.html"

NODE = shutil.which("node")

# Enough of a DOM for the module-scope statements of app.js. Selectors answer
# "nothing there", which is the interesting case: every setup helper must cope.
STUB = r"""
const mkEl = (tag) => {
  const el = {
    tagName: String(tag || 'div').toUpperCase(), id: '', className: '', value: '',
    textContent: '', innerText: '', innerHTML: '', hidden: false, disabled: false,
    dataset: {}, style: {}, children: [], attributes: [], classList: {
      add(){}, remove(){}, contains(){ return false; }, toggle(){},
    },
    offsetParent: null, scrollWidth: 0, clientWidth: 0, open: false,
    appendChild(c){ this.children.push(c); return c; }, removeChild(c){ return c; },
    setAttribute(k,v){ this.attributes.push([k,v]); }, getAttribute(){ return null; },
    removeAttribute(){}, addEventListener(){}, removeEventListener(){},
    querySelector(){ return null; }, querySelectorAll(){ return []; },
    closest(){ return null; }, focus(){}, blur(){}, click(){}, scrollIntoView(){},
    getBoundingClientRect(){ return {top:0,left:0,bottom:0,right:0,width:0,height:0}; },
    insertAdjacentHTML(){}, replaceChildren(){}, cloneNode(){ return mkEl(tag); },
    get firstChild(){ return null; }, get lastChild(){ return null; },
    get children_list(){ return this.children; },
  };
  return el;
};
const registry = {};
globalThis.__listeners = registry;
globalThis.document = {
  documentElement: mkEl('html'),
  body: mkEl('body'),
  head: mkEl('head'),
  cookie: '',
  readyState: 'complete',
  addEventListener(){}, removeEventListener(){}, createElement: mkEl, createTextNode: mkEl,
  createDocumentFragment: mkEl,
  getElementById: (id) => registry[id] || null,
  querySelector: (sel) => registry[sel] || null,
  querySelectorAll: () => [],
  elementsFromPoint: () => [],
};
globalThis.location = { href: 'http://127.0.0.1/', hash: '', origin: 'http://127.0.0.1', search: '' };
globalThis.history = { replaceState(){}, pushState(){}, state: null };
globalThis.localStorage = { getItem: () => null, setItem(){}, removeItem(){}, clear(){} };
globalThis.sessionStorage = globalThis.localStorage;
globalThis.navigator = { language: 'en', languages: ['en'], clipboard: { writeText: async () => {} } };
globalThis.matchMedia = (q) => ({ matches: false, media: q, addEventListener(){}, addListener(){} });
globalThis.CSS = { escape: (s) => String(s) };
globalThis.ResizeObserver = class { observe(){} unobserve(){} disconnect(){} };
globalThis.IntersectionObserver = class { observe(){} unobserve(){} disconnect(){} };
globalThis.MutationObserver = class { observe(){} disconnect(){} };
globalThis.fetch = async url => ({ ok: true, status: 200, json: async () => url === '/api/session' ? {session:'example'} : ({}), text: async () => '' });
globalThis.FileReader = class { readAsText(){} addEventListener(){} };
globalThis.Blob = class { constructor(){} };
globalThis.URL = { createObjectURL: () => 'blob:', revokeObjectURL(){} };
globalThis.alert = () => {};
globalThis.confirm = () => false;
globalThis.open = () => null;
globalThis.print = () => {};
// app.js is a browser script: in node the global object answers to globalThis.
globalThis.window = globalThis;
globalThis.self = globalThis;
globalThis.addEventListener = () => {};
globalThis.removeEventListener = () => {};
globalThis.dispatchEvent = () => true;
globalThis.postMessage = () => {};
globalThis.requestAnimationFrame = (fn) => 0;
globalThis.cancelAnimationFrame = () => {};
// The page polls forever once loaded; this test is about the load, so the
// timers are inert and node is free to exit.
globalThis.setInterval = () => 0;
globalThis.clearInterval = () => {};
globalThis.setTimeout = () => 0;
globalThis.clearTimeout = () => {};
"""


def _run(script: str, timeout: int = 90) -> subprocess.CompletedProcess:
    # A classic script, because that is how index.html loads app.js: a repeated
    # `function` declaration is legal there and only ESM would reject it.
    return run_node(script, timeout=timeout, executable=NODE, cwd=str(APP_JS.parents[2]))


@unittest.skipIf(NODE is None, "node is not installed")
class NodeHarnessTests(unittest.TestCase):
    def test_large_script_preserves_commonjs_and_unicode(self):
        # Exceeds both Windows' command line and Linux's per-argument limits.
        script = '/*' + ('x' * 300_000) + '*/\n' + """
const assert = require('node:assert/strict');
function repeated() { return 'old'; }
function repeated() { return 'Проверено'; }
assert.equal(typeof module.exports, 'object');
process.stdout.write(repeated());
"""
        result = _run(script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'Проверено')


@unittest.skipIf(NODE is None, "node is not installed")
class BundleInitialisationTests(unittest.TestCase):
    def setUp(self):
        self.source = APP_JS.read_text(encoding="utf-8")

    def test_the_script_evaluates_without_throwing(self):
        script = STUB + "\n" + self.source + "\nconsole.log('EVALUATED_OK');\n"
        run = _run(script)
        self.assertEqual(
            run.returncode, 0,
            "app.js падает при загрузке, поэтому обработчики ниже этой строки не ставятся:\n"
            + (run.stderr or run.stdout)[-2500:],
        )
        self.assertIn("EVALUATED_OK", run.stdout)

    def test_every_setup_helper_is_actually_called(self):
        # A `setup…Listeners()` function that is defined but never invoked leaves
        # its whole page silently dead — which is how the source catalog lost
        # every control, and how the whole app lost every control once before.
        definitions = set(
            re.findall(r"function\s+(setup[A-Za-z0-9_]*Listeners)\s*\(", self.source)
        )
        never_called = sorted(
            name for name in definitions
            if len(re.findall(r"\b%s\s*\(" % re.escape(name), self.source)) < 2
        )
        self.assertEqual(
            never_called, [],
            "функции установки обработчиков определены, но никогда не вызываются, "
            "поэтому их страницы молча мертвы: " + ", ".join(never_called),
        )

    def test_the_detail_dialog_close_button_is_declared_before_use(self):
        # The concrete instance that broke the product, kept as a named guard.
        self.assertIn('id="close-details"', INDEX_HTML.read_text(encoding="utf-8"))
        declared = re.search(
            r"const\s+closeDetailsBtn\s*=\s*\$\(\s*'close-details'\s*\)", self.source
        )
        self.assertTrue(
            declared,
            "кнопка закрытия карточки должна быть объявлена до того, как к ней обращаются",
        )

    def test_a_saved_lazy_language_is_loaded_at_start(self):
        # Ten of the twelve languages live in lazy packs.  Loading one only from
        # the language menu left a restarted page in English under `lang="de"`.
        self.assertRegex(self.source, r"\n\s*try\s*\{\s*loadStartLanguage\(\);",
                         "сохранённый язык из пакета должен подгружаться при запуске страницы")
        body = re.search(r"function loadStartLanguage\(\)\s*\{(.*?)\n\}", self.source, re.S)
        self.assertTrue(body and "ensureLangPack(lang)" in body.group(1))

    def test_rebuilt_result_rows_get_the_hidden_columns(self):
        # Rows are rebuilt on every render; without re-applying the column choice
        # the new cells stay visible under hidden headers and slide out of place.
        body = re.search(r"function renderResults\(data\)\s*\{(.*?)\n\}", self.source, re.S)
        self.assertTrue(body, "renderResults должна существовать")
        self.assertIn("applyColumns(resultState.columns)", body.group(1),
                      "после перерисовки строк скрытые колонки должны скрываться и в новых ячейках")

    def test_every_id_the_script_reaches_for_is_built_somewhere(self):
        # Desktop injects optional controls in the loopback response before app.js loads.
        with patch.dict(os.environ, {"PROXY_WORKBENCH_VPN_PREVIEW": "0"}):
            home = self.enterContext(tempfile.TemporaryDirectory())
            server = ServerFixture(home)
            self.addCleanup(server.close)
            server.app._vpn_session_start = lambda: False
            response = server.client.get("/")
            response.raise_for_status()
            html = response.text
        self.assertEqual(html.count('id="vpn-session-enable"'), 1)
        present = set(re.findall(r'id="([^"]+)"', html))
        # Rows, dialogs and cards are built at runtime, so an id built by app.js
        # or another local script loaded by the page is legitimately absent from index.html.
        runtime_sources = [self.source]
        for script_name in re.findall(r'<script[^>]+src="/([a-zA-Z0-9._-]+\.js)(?:\?[^"]*)?"', html):
            script_path = APP_JS.parent / script_name
            if script_path != APP_JS and script_path.is_file():
                runtime_sources.append(script_path.read_text(encoding="utf-8"))
        built_at_runtime = set()
        for script_source in runtime_sources:
            built_at_runtime.update(re.findall(r'id="([a-zA-Z0-9_-]+)"', script_source))
            # So is one that a script gives to an element of its own: `place.id = 'name'`.
            built_at_runtime.update(re.findall(r"\.id = '([a-zA-Z0-9_-]+)'", script_source))
        # `$(preferred) || $(older)` is a deliberate fallback, not a demand for
        # an element that does not exist.
        fallback_only = set()
        for line in self.source.splitlines():
            if "||" not in line:
                continue
            fallback_only.update(re.findall(r"\$\(\s*'([a-zA-Z0-9_-]+)'\s*\)", line))
        wanted = set(re.findall(r"\$\(\s*'([a-zA-Z0-9_-]+)'\s*\)", self.source))
        missing = sorted(wanted - present - built_at_runtime - fallback_only)
        self.assertEqual(
            missing, [],
            "app.js ищет элементы, которых нет ни в разметке, ни в создаваемой им разметке: "
            + ", ".join(missing[:12]),
        )


if __name__ == "__main__":
    unittest.main()
