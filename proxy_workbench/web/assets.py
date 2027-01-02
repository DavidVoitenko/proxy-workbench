"""Public Desktop assets and source comparison markup."""
from __future__ import annotations

from proxy_workbench.base import paths


ROOT = paths.PACKAGE


#: F21 lives on the sources page, and the page is the user's file.  Rather than
#: editing ``ui/index.html`` -- which belongs to the design, not to a feature --
#: the section is added while the page is served, through the same substitution
#: the token already goes through.  The markup below uses the classes the page
#: already uses, so it looks like the rest of the screen rather than like a
#: widget dropped on it, and the anchor is the one closing tag of the sources
#: page: a page that is rearranged does not get the section rather than getting
#: a broken one.
SOURCE_COMPARE_ANCHOR = '</tbody>\n          </table>\n        </div>\n      </section>\n    </section>'
SOURCE_COMPARE_SECTION = SOURCE_COMPARE_ANCHOR.rsplit(
    '\n    </section>', 1)[0] + '\n' + (
    '''      <section class="card" id="source-compare-card">
        <div class="card-title">
          <div class="geo-title-wrap">
            <span class="code-editor-badge">COMPARE</span>
            <h2 data-i18n="sourceCompare.title">Compare sources</h2>
          </div>
          <div class="catalog-head-meta">
            <span id="source-compare-status" class="badge subtle" data-i18n="sourceCompare.statusEmpty">No measurements</span>
          </div>
        </div>
        <p class="hint" data-i18n="sourceCompare.hint">Compares what is already measured: pass rate, overlap, unique contribution and cost per usable address. The network is not touched. Two sources with the same addresses are one publisher counted twice.</p>

        <div class="field-grid">
          <label>
            <span data-i18n="sourceCompare.sourcesLabel">Source IDs</span>
            <input id="source-compare-input" spellcheck="false" placeholder="cur-41, cur-43, new-043">
          </label>
          <label>
            <span data-i18n="sourceCompare.minLabel">Acceptance threshold</span>
            <input id="source-compare-min" spellcheck="false" placeholder="0.667">
          </label>
          <label>
            <span data-i18n="sourceCompare.windowsLabel">Survival windows</span>
            <input id="source-compare-windows" type="number" min="0" max="64" value="0">
          </label>
          <label></label>
          <button type="button" class="button primary chip" id="source-compare-run" data-i18n="sourceCompare.run">Compare</button>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th data-i18n="sourceCompare.col.source">Source</th>
                <th data-i18n="sourceCompare.col.state">State</th>
                <th data-i18n="sourceCompare.col.offered">Offered</th>
                <th data-i18n="sourceCompare.col.measured">Measured</th>
                <th data-i18n="sourceCompare.col.passed">Passed</th>
                <th data-i18n="sourceCompare.col.unknown">Unknown</th>
                <th data-i18n="sourceCompare.col.admitted">Usable</th>
                <th data-i18n="sourceCompare.col.rate">Rate</th>
                <th data-i18n="sourceCompare.col.ci">Confidence interval</th>
                <th data-i18n="sourceCompare.col.unique">Unique addresses</th>
                <th data-i18n="sourceCompare.col.family">Family</th>
              </tr>
            </thead>
            <tbody id="source-compare-rows">
              <tr><td colspan="11" class="empty" data-i18n="sourceCompare.emptyPrompt">Enter sources and press Compare.</td></tr>
            </tbody>
          </table>
        </div>
        <div id="source-compare-detail"></div>
      </section>
    </section>''')


def inject_source_compare(html):
    """Add the F21 section to the sources page, once, in the page's own style."""
    if SOURCE_COMPARE_ANCHOR not in html or 'id="source-compare-card"' in html:
        return html
    return html.replace(SOURCE_COMPARE_ANCHOR, SOURCE_COMPARE_SECTION, 1)


SOURCE_COMPARE_MARKER = '<script src="/source-compare.js" defer></script>'


def append_source_compare_script(html):
    """Load comparison controls after the shared API client."""
    if SOURCE_COMPARE_MARKER in html or 'id="source-compare-card"' not in html:
        return html
    if '</body>' in html:
        return html.replace('</body>', SOURCE_COMPARE_MARKER + '\n</body>', 1)
    return html + SOURCE_COMPARE_MARKER


# A closed list of public assets. User data and reports require the session token.
DEMO_DIR = ROOT / 'demo'
if not DEMO_DIR.is_dir() and (ROOT.parent / 'pyproject.toml').is_file():
    DEMO_DIR = ROOT.parent / 'docs'
UI_ASSETS = {
    **{f'/{name}.js': (ROOT / 'ui' / f'{name}.js', 'text/javascript')
       for name in (
                    'api-keys',
                    'country-combobox',
                    'desktop-status',
                    'export-comparison',
                    'language-menu',
                    'local-maintenance',
                    'pools',
                    'result-rows',
                    'scan-monitor',
                    'scan-presets',
                    'service-catalog',
                    'source-catalog',
                    'bootstrap', 'source-compare', 'start-guide', 'quick-start', 'check-plan', 'quality-report', 'quality-changes', 'quality', 'compare',
                    'personal', 'share-report', 'alerts', 'thresholds', 'selection', 'providers',
                    'gateway-traffic', 'gateway-connections', 'local-failures', 'gateway-lan', 'client-examples', 'developer-export', 'region-options', 'issue-report', 'version-notice', 'desktop-updates', 'glossary',
                    'group-ports', 'allowlist-from-usage', 'attempt-report', 'network-trust',
                    'asset-review', 'collection-find', 'desktop-batch', 'scrapoxy-import', 'archive-panel',
                    'workspace-panel', 'outage-retry', 'renewal-panel', 'device-bundle',
                    'phone-control', 'grants-panel', 'host-vpn', 'wireguard-panel', 'wireguard-port', 'node-port', 'ssh-port', 'purchase-claim',
                    'personal-ca-panel', 'observe-panel', 'device-replacement', 'dns-gateway', 'corporate-pac', 'unblock', 'line-check', 'result-card',
                    'personal-ca-panel', 'observe-panel', 'device-replacement', 'dns-gateway', 'corporate-pac', 'unblock', 'leave', 'vault',
                    'personal-ca-panel', 'observe-panel', 'device-replacement', 'dns-gateway', 'corporate-pac', 'own-proxies', 'unblock',
                    'personal-ca-panel', 'observe-panel', 'device-replacement', 'dns-gateway', 'corporate-pac', 'unblock', 'home-devices',
                    'exit-rotation', 'antidetect', 'ipv6-prefix', 'appsec-tools',
                    'tray-settings', 'project-sign', 'blocklist-panel', 'error-help', 'connection-review', 'tailnet-panel',
                    'profile-gallery', 'provider-comparison', 'eco', 'vpn-preview', 'vpn-trust', 'device-invite', 'rtc-review', 'reachability', 'system-proxy', 'vpn-lab', 'encrypted-views',
                    'provider-trial', 'provider-replacement', 'region-report', 'redirect-review', 'owner-archive',
                    'program-closed-worker', 'program-closed-page', 'guide')},
    '/guide.css': (ROOT / 'ui' / 'guide.css', 'text/css'),
    # Pictures of the Open internet tab. The page asks for one only when its state is shown.
    **{f'/art/{name}-{theme}.webp': (ROOT / 'ui' / 'art' / f'{name}-{theme}.webp', 'image/webp')
       for name in ('aurora', 'night', 'trouble', 'server', 'gift', 'share', 'blocked', 'open') for theme in ('dark', 'light')},
    '/checksums-v3.2.0.txt': (DEMO_DIR / 'checksums-v3.2.0.txt', 'text/plain'),
    '/checksums-v3.1.0.txt': (DEMO_DIR / 'checksums-v3.1.0.txt', 'text/plain'),
    '/privacy.md': (DEMO_DIR / 'privacy.md', 'text/plain'),
    '/privacy.ru.md': (DEMO_DIR / 'privacy.ru.md', 'text/plain'),
    '/demo.html': (DEMO_DIR / 'demo.html', 'text/html'),
    '/demo.js': (DEMO_DIR / 'demo.js', 'text/javascript'),
    '/demo.css': (DEMO_DIR / 'demo.css', 'text/css'),
    # Pictures of the simple pages. The style names them, so a browser asks only for those it shows.
    **{f'/art/shell-{name}-{theme}.webp': (ROOT / 'ui' / 'art' / f'shell-{name}-{theme}.webp', 'image/webp')
       for name in ('scene', 'welcome', 'beacon', 'server', 'lists', 'trouble') for theme in ('dark', 'light')},
    '/art/services.svg': (ROOT / 'ui' / 'art' / 'services.svg', 'image/svg+xml'),
    '/whats-new.json': (ROOT / 'data' / 'whats-new.json', 'application/json'),
}
