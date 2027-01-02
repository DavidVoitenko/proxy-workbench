// ---------------------------------------------------------------------------
// API keys
// ---------------------------------------------------------------------------

function renderPermissions(view) {
  keysState.permissions = view.permissions || [];
  const grid = $('keys-permissions');
  if (!grid) return;
  const firstBootstrapped = !keysState.permissionsReady && view.bootstrapped && !grid.querySelectorAll('[data-permission]').length;
  const selected = new Set(firstBootstrapped ? (view.read_permissions || ['read.results']) : selectedPermissions());
  if (view.bootstrapped) keysState.permissionsReady = true;
  const buckets = [
    {label: 'read.*', items: view.read_permissions || []},
    {label: 'write.*', items: view.write_permissions || []},
    {label: 'admin.*', items: view.admin_permissions || []}
  ];
  const others = keysState.permissions.filter(name =>
    !(view.read_permissions || []).includes(name)
    && !(view.write_permissions || []).includes(name)
    && !(view.admin_permissions || []).includes(name));
  if (others.length) buckets.push({label: 'export.secret', items: others});
  grid.innerHTML = buckets.map(bucket => `
    <fieldset class="perm-group">
      <legend><label class="check-label"><input type="checkbox" data-perm-group="${esc(bucket.label)}">
        <span>${esc(bucket.label)}</span></label></legend>
      <div class="perm-items">${bucket.items.map(name => `
        <label class="check-label"><input type="checkbox" data-permission="${esc(name)}" value="${esc(name)}"${selected.has(name) ? ' checked' : ''}>
          <span class="mono">${esc(name)}</span></label>`).join('')}</div>
    </fieldset>`).join('');
  grid.querySelectorAll('[data-perm-group]').forEach(box => {
    box.onchange = () => {
      const target = box.checked;
      box.closest('fieldset').querySelectorAll('[data-permission]').forEach(node => {
        node.checked = target;
      });
      syncPermissionGroups();
    };
  });
  grid.querySelectorAll('[data-permission]').forEach(node => {
    node.onchange = syncPermissionGroups;
  });
  syncPermissionGroups();
}

function syncPermissionGroups() {
  const grid = $('keys-permissions');
  if (!grid) return;
  grid.querySelectorAll('[data-perm-group]').forEach(box => {
    const items = Array.from(box.closest('fieldset').querySelectorAll('[data-permission]'));
    box.checked = items.length > 0 && items.every(node => node.checked);
    box.indeterminate = items.some(node => node.checked) && !box.checked;
  });
}

function selectedPermissions() {
  const grid = $('keys-permissions');
  if (!grid) return [];
  return Array.from(grid.querySelectorAll('[data-permission]'))
    .filter(node => node.checked).map(node => node.value);
}

function setPermissions(names) {
  const grid = $('keys-permissions');
  if (!grid) return;
  const wanted = new Set(names || []);
  grid.querySelectorAll('[data-permission]').forEach(node => { node.checked = wanted.has(node.value); });
  syncPermissionGroups();
}

function showKeySecret(issued, message) {
  const card = $('keys-secret-card');
  const value = $('keys-secret-value');
  const warnings = $('keys-secret-warnings');
  if (!card || !value) return;
  value.textContent = issued.secret || '';
  if (warnings) {
    // The first warning of the service repeats the message in the language of the program, not of the page.
    warnings.textContent = [message, ...(issued.warnings || []).slice(message ? 1 : 0)].filter(Boolean).join(' · ');
  }
  card.hidden = false;
  card.scrollIntoView({behavior: 'smooth', block: 'center'});
}

function setupKeyListeners() {
  if ($('keys-refresh')) $('keys-refresh').onclick = loadKeys;
  if ($('keys-admin-secret')) {
    $('keys-admin-secret').onchange = () => loadKeys();
  }
  if ($('keys-bootstrap')) $('keys-bootstrap').onclick = bootstrapApiKey;
  if ($('keys-create')) $('keys-create').onclick = createApiKey;
  if ($('keys-presets-read')) $('keys-presets-read').onclick = () => {
    setPermissions((keysState.view && keysState.view.read_permissions) || []);
  };
  if ($('keys-presets-full')) $('keys-presets-full').onclick = () => {
    setPermissions((keysState.view && keysState.view.local_permissions) || keysState.permissions);
  };
  if ($('keys-secret-copy')) $('keys-secret-copy').onclick = async () => {
    const value = (($('keys-secret-value') || {}).textContent || '').trim();
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      toast(t('keys.copied'));
    } catch (error) {
      toast(error.message, true);
    }
  };
  if ($('keys-secret-close')) $('keys-secret-close').onclick = () => {
    const card = $('keys-secret-card');
    if (!card) return;
    card.hidden = true;
    const value = $('keys-secret-value');
    if (value) value.textContent = '';
  };
}

async function refreshScope() {
  try {
    const view = await api('/api/sources/scope');
    const count = $('scope-count');
    if (count) count.textContent = fmt(view.count || 0);
    if ($('scope-dialog') && $('scope-dialog').open) renderScopeList(view);
    return view;
  } catch (error) {
    return {count: 0, proxies: []};
  }
}

function setupScopeDialog() {
  const opener = $('scope-open');
  if (opener) opener.onclick = () => openScopeDialog();
  const dialog = $('scope-dialog');
  const closer = $('close-scope');
  if (closer) {
    closer.onclick = event => {
      if (event) event.preventDefault();
      if (dialog && typeof dialog.close === 'function') dialog.close();
    };
  }
  if (dialog) {
    dialog.addEventListener('click', event => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside = rect.top <= event.clientY && event.clientY <= rect.bottom
        && rect.left <= event.clientX && event.clientX <= rect.right;
      if (!inside && typeof dialog.close === 'function') dialog.close();
    });
    window.addEventListener('keydown', event => {
      if (event.key === 'Escape' && dialog.open && typeof dialog.close === 'function') dialog.close();
    });
    dialog.addEventListener('close', () => dialog.removeAttribute('open'));
  }
  refreshScope();
}

try { setupToolFinder(); } catch (e) { console.error(e); }
try { setupCollectionListeners(); } catch (e) { console.error(e); }
try { setupServiceCatalogListeners(); } catch (e) { console.error(e); }
try { setupCountryComboboxes(); } catch (e) { console.error(e); }
try { setupFieldPresetChips(); } catch (e) { console.error(e); }
try { setupSelectionReview(); } catch (e) { console.error(e); }
try { setupEnhancedListeners(); } catch (e) { console.error(e); }
try { setupActionLog(); } catch (e) { console.error(e); }
try { setupMarkEditor(); } catch (e) { console.error(e); }
try { setupPersonalFilters(); } catch (e) { console.error(e); }
try { setupCountryRules(); } catch (e) { console.error(e); }
let openQualityChanges;
try { openQualityChanges = setupQualityChanges(); } catch (e) { console.error(e); }
let openCheckLog;
try { openCheckLog = setupCheckLog(); } catch (e) { console.error(e); }
try { setupCheckPlan(); } catch (e) { console.error(e); }
try { setupTargetHealth(); } catch (e) { console.error(e); }
try { setupResultList(); } catch (e) { console.error(e); }
try { setupImportHistory(); } catch (e) { console.error(e); }
try { setupImportListeners(); } catch (e) { console.error(e); }
try { setupPoolsListeners(); } catch (e) { console.error(e); }
try { setupScheduleListeners(); } catch (e) { console.error(e); }
try { setupJobsListeners(); } catch (e) { console.error(e); }
try { setupDiagnosticsListeners(); } catch (e) { console.error(e); }
try { setupDesktopListeners(); } catch (e) { console.error(e); }
try { setupGatewayBindingListeners(); } catch (e) { console.error(e); }
try { setupKeyListeners(); } catch (e) { console.error(e); }
try { setupCatalogListeners(); } catch (e) { console.error(e); }
try { setupScopeDialog(); } catch (e) { console.error(e); }
