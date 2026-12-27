// OS-backed key lock panel ("Lock keys with the system") and recovery alert.
// Calls vault.status / vault.enable / vault.disable / vault.retry / vault.reset
// through the shared unblock bridge; never reads or displays plaintext secrets.
(() => {
  'use strict';
  const el = id => document.getElementById('ob-' + id);
  const list = value => Array.isArray(value) ? value : [];
  let page = null, status = null, busy = false;
  const text = (key, values) => page.label(key, values);

  function backendName(code) {
    const map = {
      dpapi: 'vault.b.dpapi',
      macos_keychain: 'vault.b.macos_keychain',
      linux_secret_service: 'vault.b.linux_secret_service',
    };
    return map[code] ? text(map[code]) : (code || '');
  }

  function statusLine(info) {
    if (!info) return '';
    const state = info.state || 'off';
    const store = backendName(info.backend || info.available_backend);
    if (state === 'off') {
      return info.available ? text('vault.s.off', {store}) : text('vault.s.unavailable');
    }
    if (state === 'ok') return text('vault.s.on', {store});
    if (state === 'locked') return text('vault.s.locked', {store});
    if (state === 'key_lost') return text('vault.s.keyLost', {store});
    if (state === 'unavailable') return text('vault.s.unavailable');
    return text('vault.s.corrupt');
  }

  function drawAlert(info) {
    const box = el('vault-alert');
    if (!box) return;
    const problem = info && (info.state === 'locked' || info.state === 'key_lost' || info.state === 'unavailable');
    box.hidden = !problem;
    if (!problem || !page) return;
    el('vault-alert-text').textContent = statusLine(info);
  }

  function draw() {
    if (!page || !el('vault')) return;
    const info = status;
    drawAlert(info);
    el('vault-status').textContent = statusLine(info);
    const filesBox = el('vault-files');
    if (filesBox) {
      const files = list(info?.sealed_files).length ? list(info.sealed_files) : list(info?.protected_files);
      filesBox.replaceChildren(...files.map(name => page.node('li', '', name)));
    }
    const toggle = el('vault-toggle');
    if (toggle) {
      const enabled = Boolean(info?.enabled);
      const locked = info?.state === 'locked' || info?.state === 'key_lost' || info?.state === 'unavailable';
      toggle.textContent = text(enabled ? 'vault.off' : 'vault.on');
      toggle.disabled = busy || (!enabled && !info?.available) || (enabled && locked);
    }
    const recovery = el('vault-recovery');
    if (recovery) {
      const showRecovery = Boolean(info && (info.state === 'locked' || info.state === 'key_lost' || info.state === 'unavailable'));
      recovery.hidden = !showRecovery;
      const agree = el('vault-reset-agree');
      const resetBtn = el('vault-reset');
      if (resetBtn) resetBtn.disabled = busy || !agree?.checked;
      const retryBtn = el('vault-retry');
      if (retryBtn) retryBtn.disabled = busy;
    }
  }

  async function load() {
    if (!page) return;
    status = await page.task('vault.status');
    draw();
  }

  function open(bridge) {
    page = bridge;
    draw();
    page.look('vault', load);
  }

  function sync(view, bridge) {
    if (bridge) page = bridge;
    if (!view || !page) return;
    if (view.vault && typeof view.vault === 'object') {
      // Keep probed state when view only reports an unprobed snapshot.
      const prevProblem = status && (status.state === 'locked' || status.state === 'key_lost');
      const nextProblem = view.vault.state === 'locked' || view.vault.state === 'key_lost';
      if (nextProblem || !prevProblem || status?.enabled !== view.vault.enabled) {
        status = view.vault;
      }
      draw();
    }
  }

  function toggleLock() {
    if (!page || busy || !status) return;
    const action = status.enabled ? 'vault.disable' : 'vault.enable';
    busy = true;
    draw();
    return page.work('vault', async () => {
      try {
        status = await page.task(action);
      } finally {
        busy = false;
        draw();
      }
    });
  }

  function retry() {
    if (!page || busy) return;
    busy = true;
    draw();
    return page.work('vault', async () => {
      try {
        status = await page.task('vault.retry');
      } finally {
        busy = false;
        draw();
      }
    });
  }

  function resetLock() {
    if (!page || busy || !el('vault-reset-agree')?.checked) return;
    busy = true;
    draw();
    return page.work('vault', async () => {
      try {
        status = await page.task('vault.reset', {agree: true});
        el('vault-reset-agree').checked = false;
      } finally {
        busy = false;
        draw();
      }
    });
  }

  el('vault-toggle')?.addEventListener('click', toggleLock);
  el('vault-retry')?.addEventListener('click', retry);
  el('vault-alert-retry')?.addEventListener('click', retry);
  el('vault-reset-agree')?.addEventListener('change', draw);
  el('vault-reset')?.addEventListener('click', resetLock);
  document.addEventListener('pwb:language', () => {
    if (page) draw();
  });
  window.pwbVault = {open, sync};
})();
