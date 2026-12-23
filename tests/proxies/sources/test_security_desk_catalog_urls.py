"""Security regression tests for source catalog URL scheme validation and UI rendering."""
from __future__ import annotations

import copy
import json
import subprocess
import unittest
from pathlib import Path

from proxy_workbench.proxies.sources import catalog, management


ROOT = Path(__file__).resolve().parents[3]


def _minimal_catalog(source_patch: dict) -> dict:
    raw = json.loads((ROOT / 'proxy_workbench' / 'source-catalog.json').read_text(encoding='utf-8'))
    sample = copy.deepcopy(raw['sources'][0])
    sample.update(source_patch)
    raw['sources'] = [sample]
    raw['sets'] = []
    return raw


class SecurityDeskCatalogUrlTests(unittest.TestCase):
    def test_validate_catalog_rejects_unsafe_metadata_urls(self):
        cases = [
            {'terms_url': 'javascript:alert(1)'},
            {'rights': {'terms_url': 'data:text/html,<script>alert(1)</script>', 'data_license': 'unknown', 'code_license': 'unknown'}},
            {'homepage': 'file:///etc/passwd'},
            {'documentation_url': 'javascript:alert(2)'},
        ]
        for patch in cases:
            with self.subTest(patch=patch):
                with self.assertRaises(catalog.CatalogError):
                    catalog.validate_catalog(_minimal_catalog(patch))

    def test_management_terms_url_ignores_unsafe_schemes(self):
        self.assertEqual(
            management.terms_url({
                'terms_url': 'javascript:alert(1)',
                'documentation_url': 'https://docs.example/terms',
            }),
            'https://docs.example/terms',
        )
        self.assertEqual(
            management.terms_url({'terms_url': 'javascript:alert(1)'}),
            '',
        )
        self.assertEqual(
            management.terms_url({'rights': {'terms_url': 'data:text/html,hi'}}),
            '',
        )

    def test_source_catalog_ui_omits_javascript_terms_url(self):
        script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

function loadCatalog(file) {
  const ctx = {
    console,
    document: { dispatchEvent() {} },
    $: () => null,
    esc: (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),
    t: (k) => k,
    fmt: (n) => String(n),
    relativeAge: () => '1s',
    supportBadge: () => '',
    runtimeCell: () => '',
    transportCell: () => '',
    applyI18n: () => {},
    catalogData: { sets: [] },
    catalogDetailId: null,
    api: async () => ctx.__detailRow,
    pwIcon: () => 'x',
  };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(file, 'utf8'), ctx);
  return ctx;
}

const baseRow = {
  id: 'src-1', name: 'Src', publisher: { name: 'Pub' }, category: 'cat',
  sets: [], adapter: 'line', formats: [], protocols: [], access_group: 'public_free',
  access: 'public', state: 'never_checked', collectable: true, selection_state: 'available',
  runtime: {}, rights: {}, evidence: {}, history: [],
};

for (const file of ['frontend/app/source-catalog.js', 'proxy_workbench/ui/source-catalog.js']) {
  const ctx = loadCatalog(file);
  if (typeof ctx.catalogRowHtml === 'function') {
    const badHtml = ctx.catalogRowHtml({ ...baseRow, terms_url: 'javascript:alert(1)' });
    assert.equal(badHtml.includes('javascript:'), false, file + ' emitted javascript: href');
    const goodHtml = ctx.catalogRowHtml({ ...baseRow, terms_url: 'https://example.org/terms' });
    assert.equal(goodHtml.includes('href="https://example.org/terms"'), true, file + ' lost valid https href');
  }
  if (typeof ctx.loadCatalogDetail === 'function') {
    const node = { hidden: true, innerHTML: '', querySelector: () => null };
    ctx.$ = (id) => (id === 'catalog-detail' ? node : null);
    ctx.__detailRow = { ...baseRow, terms_url: 'javascript:alert(1)' };
    ctx.loadCatalogDetail('src-1').then(() => {
      assert.equal(node.innerHTML.includes('javascript:'), false, file + ' detail emitted javascript: href');
      ctx.__detailRow = { ...baseRow, terms_url: 'https://example.org/terms' };
      return ctx.loadCatalogDetail('src-1');
    }).then(() => {
      assert.equal(node.innerHTML.includes('href="https://example.org/terms"'), true, file + ' detail lost valid https href');
    }).catch((err) => { console.error(err); process.exit(1); });
  }
}
"""
        done = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == '__main__':
    unittest.main()
