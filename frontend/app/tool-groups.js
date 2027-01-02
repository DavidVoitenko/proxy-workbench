// The advanced mode and "More settings" hold many tools. They stand in groups with a plain name, the most
// used first. Scripts that add a tool later put it beside its neighbour, so it lands in the right group.
const TOOL_GROUPS = {
  results: [
    ['', ['result-notes', 'results-card', 'selection-action-bar', 'matrix-panel', 'country-distribution-card']],
    ['tools.reports', ['country-rules', 'personal-filters', 'publication-expiry', 'quality-dashboard', 'share-report', 'region-report-panel',
      'report-comparison', 'owner-archive-panel', 'owner-fields-panel', 'owner-exchange-panel', 'owner-recheck-panel', 'redirect-review-panel', 'history-card']],
  ],
  gateway: [
    ['tools.gw.connect', ['gateway-main', 'connect-card', 'gateway-clients', 'system-proxy']],
    ['tools.gw.exit', ['exit-rotation', 'group-ports']],
    ['tools.gw.traffic', ['gateway-traffic', 'gateway-connections', 'connection-review', 'exit-screen']],
    ['tools.gw.expert', ['api-line', 'developer-export', 'developer-export-user', 'allowlist-from-usage', 'appsec-tools', 'dns-gateway', 'corporate-pac']],
  ],
  sources: [
    ['tools.src.lists', ['source-lists', 'import-card', 'collections']],
    ['tools.src.own', ['renewal-alerts', 'personal-proxies', 'personal-providers', 'vpn-session-enable', 'renewal-panel', 'provider-comparison', 'provider-trial',
      'purchase-claim', 'scrapoxy-import', 'ipv6-prefix']],
    ['tools.src.catalog', ['catalog', 'source-report', 'source-compare-card']],
    ['tools.src.more', ['profile-gallery', 'geo-card', 'asset-review', 'personal-ca-panel', 'blocklist-panel']],
  ],
  help: [
    ['', ['help-tree']],
    ['tools.help.app', ['version-settings', 'help-guides-inside', 'help-online', 'desktop-card', 'diagnostics-card', 'issue-report', 'licences-card']],
    ['tools.help.data', ['workspace-panel', 'archive-panel', 'retention-card', 'restore-card']],
    ['tools.help.how', ['client-examples', 'help-pipeline', 'help-features', 'help-faq', 'help-storage']],
  ],
};

function groupTools() {
  for (const [name, groups] of Object.entries(TOOL_GROUPS)) {
    const page = $('page-' + name);
    if (!page) continue;
    groups.forEach(([title, ids], index) => {
      const nodes = ids.map(id => $(id)).filter(node => node && page.contains(node));
      const id = `tools-${name}-${index}`;
      let group = $(id);
      if (!group) {
        if (!nodes.length) return;
        group = document.createElement('section');
        group.id = id;
        group.className = 'tool-group';
        if (title) {
          const heading = document.createElement('h2');
          heading.className = 'tool-group-title';
          heading.dataset.i18n = title;
          heading.dataset.toolExclude = '';
          heading.textContent = t(title);
          group.append(heading);
        }
        const before = $(`tools-${name}-${index - 1}`);
        const head = page.querySelector(':scope > .results-compact-toolbar, :scope > .page-heading, :scope > .help-hero-banner') || page.firstElementChild;
        // The three questions stand above the banner of the help page, as they do in its source.
        if (before && before.nextElementSibling !== head) before.after(group);
        else if (nodes[0].compareDocumentPosition(head) & Node.DOCUMENT_POSITION_FOLLOWING) head.before(group);
        else head.after(group);
      }
      for (const node of nodes) if (!group.contains(node)) group.append(node);
    });
  }
}

// The question mark of a filter stands in the corner of its field and takes no place of its own.
function placeQuestionMarks() {
  for (const mark of document.querySelectorAll('.results-tb-row-2 > [data-glossary], .clean-field-grid > [data-glossary]')) {
    const field = mark.previousElementSibling;
    if (!field?.matches('label')) continue;
    const box = document.createElement('div');
    box.className = 'field-with-mark';
    field.before(box);
    box.append(field, mark);
  }
}

groupTools();
document.addEventListener('DOMContentLoaded', () => { groupTools(); placeQuestionMarks(); });

// The page draws its own field for a file, so it also says which one was chosen.
document.addEventListener('change', event => {
  const field = event.target;
  if (field.type !== 'file') return;
  const hint = field.closest('.file-drop')?.querySelector('.file-drop-hint');
  if (hint && field.files.length) hint.textContent = Array.from(field.files, file => file.name).join(', ');
});
