'use strict';

let keysState = {view: null, permissions: [], groups: {}};

function keyStateBadge(state) {
  const map = {
    active: ['pass', 'keys.stateActive'],
    disabled: ['warn', 'keys.stateDisabled'],
    revoked: ['fail', 'keys.stateRevoked'],
    expired: ['subtle', 'keys.stateExpired']
  };
  const entry = map[state] || ['subtle', 'keys.state'];
  return `<span class="badge ${entry[0]}">${esc(t(entry[1]))}</span>`;
}

function renderKeys(view) {
  keysState.view = view;
  const rows = view.keys || [];
  renderPermissions(view);
  const bootstrapCard = $('keys-bootstrap-card');
  if (bootstrapCard) bootstrapCard.hidden = !!view.bootstrapped;
  const bootstrapNote = $('keys-bootstrap-note');
  if (bootstrapNote && view.notice) bootstrapNote.textContent = view.notice;
  const createCard = $('keys-create-card');
  if (createCard) createCard.hidden = !view.bootstrapped;
  const apiUrl = $('keys-api-url');
  if (apiUrl) {
    apiUrl.textContent = view.api_url
      ? t('keys.apiEndpoint', {url: view.api_url})
      : (state && state.api ? t('keys.apiEndpoint', {url: state.api}) : '');
    const url = view.api_url || (state && state.api), example = $('keys-api-example');
    if (example) {
      example.hidden = !url;
      if (url) {
        example.querySelector('code').textContent = `curl -H "Authorization: Bearer <key>" "${url}/v1/results?country=<code>&limit=50"`;
      }
    }
  }
  const list = $('keys-list');
  if (list) {
    list.innerHTML = rows.length ? rows.map(row => `
      <div class="catalog-row">
        <div class="catalog-cell catalog-cell-source">
          <strong>${esc(row.name || row.id)}</strong>
          <div class="catalog-id mono">${esc(row.prefix)} · ${esc(row.id)}</div>
          <div class="catalog-id">${esc(t('keys.created'))}: ${esc(humanWhen(row.created_at))} ·
            ${esc(t('keys.expires'))}: ${esc(row.expires_at ? humanWhen(row.expires_at) : t('keys.never'))} ·
            ${esc(t('keys.lastUsed'))}: ${esc(row.last_used_at ? humanWhen(row.last_used_at) : t('keys.never'))}</div>
          <div class="catalog-id">${esc(t('keys.rights'))}: ${esc((row.permissions || []).join(', ') || '—')}${
            (row.scope && ((row.scope.collections || []).length || (row.scope.pools || []).length))
              ? ' · ' + esc(JSON.stringify(row.scope)) : ''}</div>
        </div>
        <div class="catalog-cell catalog-cell-state">${keyStateBadge(row.state)}</div>
        <div class="catalog-cell catalog-cell-choice">
          <div class="catalog-actions">
            ${row.state !== 'revoked' ? `<button class="button chip" data-key-action="rotate" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.rotate'))}</button>` : ''}
            ${row.state === 'revoked' ? '' : row.state === 'disabled'
              ? `<button class="button chip" data-key-action="enable" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.enable'))}</button>`
              : `<button class="button chip" data-key-action="disable" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.disable'))}</button>`}
            ${row.state !== 'revoked'
              ? `<button class="button danger chip" data-key-action="revoke" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.revoke'))}</button>` : ''}
            <button class="button danger chip" data-key-action="delete" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.remove'))}</button>
          </div>
        </div>
      </div>`).join('') : `<p class="hint">${esc(t('keys.empty'))}</p>`;
    list.querySelectorAll('[data-key-action]').forEach(button => {
      button.onclick = () => runKeyAction(button.dataset.keyId, button.dataset.keyAction, button.dataset.keyName, button);
    });
  }
  const count = $('keys-count');
  if (count) count.textContent = fmt(rows.length);
  const nav = $('nav-key-count');
  if (nav) nav.textContent = fmt(rows.length);
  const auditCard = $('keys-audit-card');
  const auditList = $('keys-audit');
  const audit = view.audit || [];
  if (auditCard) auditCard.hidden = !audit.length;
  if (auditList) {
    auditList.innerHTML = audit.length ? audit.map(item => `
      <div class="catalog-row">
        <div class="catalog-cell catalog-cell-source">
          <strong class="mono">${esc(item.operation)}</strong>
          <div class="catalog-id">${esc(item.key_id || '—')} ${esc(item.object_kind || '')} ${esc(item.object_id || '')}</div>
        </div>
        <div class="catalog-cell catalog-cell-state">
          <span class="badge ${item.result === 'ok' ? 'pass' : 'warn'}">${esc(item.result || '')}</span>
          <span class="catalog-id">${esc(humanWhen(item.at))}</span>
        </div>
      </div>`).join('') : '';
  }
}

function keyAdminSecret() {
  return (($('keys-admin-secret') || {}).value || '').trim();
}

async function loadKeys() {
  const secret = keyAdminSecret();
  try {
    // The secret goes in the request body, never in the URL.
    renderKeys(secret ? await api('/api/api-keys/list', {admin_secret: secret})
                      : await api('/api/api-keys'));
  } catch (error) {
    toast(error.message, true);
  }
}

async function runKeyAction(keyId, action, name, button) {
  const askKey = {rotate: 'keys.rotateAsk', revoke: 'keys.revokeAsk', disable: 'keys.disableAsk', delete: 'keys.deleteAsk'};
  if (askKey[action] && !confirm(t(askKey[action], {name}))) return;
  if (button) button.disabled = true;
  try {
    const result = await api('/api/api-keys/action', {
      id: keyId, action, admin_secret: keyAdminSecret()
    });
    if (action === 'rotate') {
      showKeySecret(result, t('keys.rotated', {name}));
    } else {
      const key = {rotate: 'keys.rotated', disable: 'keys.disabled', enable: 'keys.enabled',
                   revoke: 'keys.revoked', delete: 'keys.deleted'};
      toast(t(key[action] || 'keys.state', {name}));
    }
    await loadKeys();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

const bootstrapApiKey = async () => {
  const button = $('keys-bootstrap');
  button.disabled = true;
  try {
    const issued = await api('/api/api-keys/bootstrap', {
      name: (($('keys-bootstrap-name') || {}).value || 'administrator').trim(),
      ttl_days: Number(($('keys-bootstrap-ttl') || {}).value || 0)
    });
    showKeySecret(issued, t('keys.bootstrapDone', {id: issued.id}));
    await loadKeys();
    // The next key is for a script, and a script reads. Whoever wants more for it ticks it.
    setPermissions((keysState.view && keysState.view.read_permissions) || ['read.results']);
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

const createApiKey = async () => {
  const button = $('keys-create');
  button.disabled = true;
  try {
    const issued = await api('/api/api-keys', {
      name: (($('keys-name') || {}).value || '').trim(),
      purpose: (($('keys-purpose') || {}).value || '').trim(),
      ttl_days: Number(($('keys-ttl') || {}).value || 0),
      permissions: selectedPermissions(),
      admin_secret: keyAdminSecret()
    });
    showKeySecret(issued, t('keys.createdOk', {id: issued.id}));
    if ($('keys-name')) $('keys-name').value = '';
    await loadKeys();
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};
