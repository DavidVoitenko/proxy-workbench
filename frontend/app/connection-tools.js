async function copyGatewayAddress(button) {
  if (!state.gateway || !state.gateway.address) {
    toast(t('gateway.offline'), true);
    return;
  }
  const addr = state.gateway.copy_address || state.gateway.address;
  try {
    await navigator.clipboard.writeText(addr);
    const checkSvg = typeof pwIcon === 'function' ? pwIcon('check', 15) : '✓';
    markCopied(button, '<span class="btn-icon">' + checkSvg + '</span> <span class="btn-text">' + esc(t('results.copied')) + '</span>');
    toast(t('toast.gatewayCopied'));
  } catch {
    toast(t('toast.copyFailed'), true);
  }
}
if ($('copy-gateway')) $('copy-gateway').onclick = event => copyGatewayAddress(event.currentTarget);
if ($('copy-gateway-hero')) $('copy-gateway-hero').onclick = event => copyGatewayAddress(event.currentTarget);
if ($('copy-api')) {
  $('copy-api').onclick = async () => {
    const apiText = $('api-example') ? $('api-example').textContent : '';
    try {
      await navigator.clipboard.writeText(apiText);
      const checkSvg = typeof pwIcon === 'function' ? pwIcon('check', 15) : '✓';
      markCopied($('copy-api'), '<span class="btn-icon">' + checkSvg + '</span> <span class="btn-text">' + esc(t('results.copied')) + '</span>');
      toast(t('toast.apiCopied'));
    } catch {
      toast(t('toast.copyFailed'), true);
    }
  };
}

setupResultPages();
function bindCodeEditor(textareaId, gutterId, counterId) {
  const textarea = $(textareaId);
  const gutter = $(gutterId);
  const counter = $(counterId);
  if (!textarea || !gutter) return () => {};

  // Pasting a 20 MB list would rebuild thousands of gutter nodes per keystroke;
  // debounce the heavy rebuild, count without splitting, and cap the gutter DOM.
  const MAX_GUTTER_LINES = 5000;
  let gutterTimer = null;
  let renderedLines = -1;
  function countLines(text) {
    if (!text.length) return 0;
    let total = 1;
    let pos = -1;
    while ((pos = text.indexOf('\n', pos + 1)) !== -1) total += 1;
    return total;
  }
  function update() {
    const text = textarea.value || '';
    const lines = countLines(text);
    if (counter) counter.textContent = `${fmt(lines)} ${t('sources.lines')}`;
    clearTimeout(gutterTimer);
    gutterTimer = setTimeout(() => {
      const count = Math.max(1, lines);
      if (count !== renderedLines) {
        renderedLines = count;
        const shown = Math.min(count, MAX_GUTTER_LINES);
        gutter.innerHTML = Array.from({length: shown}, (_, i) => i + 1).join('<br>') +
          (count > MAX_GUTTER_LINES ? '<br>…' : '');
      }
    }, 120);
  }

  textarea.addEventListener('input', update);
  textarea.addEventListener('scroll', () => {
    gutter.scrollTop = textarea.scrollTop;
  });
  gutter.addEventListener('wheel', e => {
    textarea.scrollTop += e.deltaY;
  }, { passive: true });

  return update;
}

const updateSourcesLines = bindCodeEditor('sources', 'sources-gutter', 'sources-line-count');
const updateProxiesLines = bindCodeEditor('proxies', 'proxies-gutter', 'proxies-line-count');

function updateCodeEditors() {
  if (updateSourcesLines) updateSourcesLines();
  if (updateProxiesLines) updateProxiesLines();
}

if ($('sources')) $('sources').oninput = () => { updateSourceCount(); updateSourcesLines(); };
if ($('use_sources')) $('use_sources').onchange = () => { updateSourceCount(); updateSourcesLines(); };
if ($('proxies')) $('proxies').oninput = updateProxiesLines;
if ($('request-profile')) $('request-profile').onchange = updateIdentity;
if ($('dnsbl-enabled')) $('dnsbl-enabled').onchange = updateIdentity;

async function sourceAction(path, button, message) {
  if (button) {
    if (!button.dataset.busyLabel) button.dataset.busyLabel = button.textContent;
    button.textContent = t('common.busy');
    button.disabled = true;
  }
  try {
    const value = await api(path, getSettings());
    settings = value.settings;
    if ($('sources')) $('sources').value = (settings.sources || []).join('\n');
    updateSourceCount();
    updateCodeEditors();
    toast(message(value));
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) {
      button.disabled = false;
      button.textContent = button.dataset.busyLabel;
      delete button.dataset.busyLabel;
    }
  }
}

if ($('prune-sources')) $('prune-sources').onclick = () => sourceAction('/api/sources/prune', $('prune-sources'), value => value.removed.length ? t('toast.pruned', {count:fmt(value.removed.length)}) : t('toast.prunedNone'));
if ($('update-sources')) $('update-sources').onclick = () => sourceAction('/api/sources/update', $('update-sources'), value => value.added.length ? t('toast.sourcesAdded', {count:fmt(value.added.length)}) : t('toast.sourcesCurrent'));
if ($('reset-sources')) {
  $('reset-sources').onclick = async () => {
    try {
      const value = await api('/api/defaults');
      if ($('sources')) $('sources').value = (value.sources || []).join('\n');
      updateSourceCount();
      updateCodeEditors();
      toast(t('toast.sourcesReset'));
    } catch (error) {
      toast(error.message, true);
    }
  };
}

async function loadListFile(file) {
  if (!file) return;
  if (file.size > 20_000_000) { toast(t('error.fileTooLarge'), true); return; }
  let text;
  try {
    text = await file.text();
  } catch (error) {       // Deleted or changed after it was chosen, or on a disk that is gone.
    toast(error.message, true);
    return;
  }
  if ($('proxies')) $('proxies').value = text;
  updateCodeEditors();
  const lineCount = text.split('\n').filter(l => l.trim()).length;
  toast(t('toast.listLoaded') + ` (${fmt(lineCount)})`);
  const zone = document.querySelector('.file-drop');
  if (zone) {
    zone.classList.add('file-loaded');
    setTimeout(() => zone.classList.remove('file-loaded'), 1200);
  }
}

if ($('import-file')) {
  $('import-file').onchange = async event => {
    await loadListFile(event.target.files?.[0]);
    event.target.value = '';        // So that the same file can be chosen again, also after a refusal.
  };
}

// Global safeguards: prevent browser from navigating/opening file when dragged anywhere on window
window.addEventListener('dragover', e => { e.preventDefault(); }, false);
window.addEventListener('drop', e => { e.preventDefault(); }, false);

const dropZone = document.querySelector('.file-drop');
if (dropZone) {
  let dragCounter = 0;
  dropZone.addEventListener('dragenter', e => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter++;
    dropZone.classList.add('drag-over');
  });
  dropZone.addEventListener('dragover', e => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
    dropZone.classList.add('drag-over');
  });
  dropZone.addEventListener('dragleave', e => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter--;
    if (dragCounter <= 0) {
      dragCounter = 0;
      dropZone.classList.remove('drag-over');
    }
  });
  dropZone.addEventListener('drop', async e => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter = 0;
    dropZone.classList.remove('drag-over');
    await loadListFile(e.dataTransfer?.files[0]);
  });
}

// Defect 21 / R15.  Three separate problems, three separate rules:
//  1. showSaveFilePicker() only works while a user activation is still live,
//     so it must be the first thing the click handler does, before any await.
//  2. pipeTo() closes the destination by default; adding writable.close()
//     afterwards closes the same stream twice and Chromium reports a failure
//     for a download that actually succeeded.
//  3. Cancelling the picker is a normal user decision, not an error, and a
//     browser without the picker still needs a working fallback.
function isPickerCancel(error) {
  return Boolean(error) && (error.name === 'AbortError' || error.name === 'NotAllowedError');
}

function writableOf(handle) {
  // Only a real WritableStream can be the destination of pipeTo(); anything
  // else is handed to the blob fallback instead of half-writing a file.
  if (handle && typeof handle.createWritable === 'function' && typeof WritableStream !== 'undefined') {
    return handle.createWritable();
  }
  return null;
}

async function saveAsFallback(blob, name) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  anchor.rel = 'noopener';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

async function downloadFile(name, node, filename = name) {
  // The activation is consumed here, synchronously, before the first await.
  let picker = null;
  if (window.showSaveFilePicker) {
    try {
      picker = window.showSaveFilePicker({suggestedName: filename});
    } catch (error) {
      if (isPickerCancel(error)) return;
      picker = null;
    }
  }
  const previous = node ? node.textContent : null;
  if (node) {
    node.disabled = true;
    node.dataset.downloadBusy = '1';
  }
  try {
    const response = await guiFetch('/api/download/' + name);
    if (!response.ok) {
      let detail = '';
      try { const err = await response.json(); if (err && err.error) detail = serverText(err.error, {api:true, code:err.code}); } catch {}
      throw new Error(detail || t('error.fileNotReady'));
    }
    if (picker) {
      let handle;
      try {
        handle = await picker;
      } catch (error) {
        if (isPickerCancel(error)) return;   // the user chose a different path
        picker = null;
      }
      if (handle) {
        const writable = await writableOf(handle);
        if (writable) {
          try {
            await response.body.pipeTo(writable, {preventClose: true});
          } catch (error) {
            // A failed transfer must not leave a half-written file behind, and
            // abort() is the only close here: the stream still has exactly one.
            if (typeof writable.abort === 'function') {
              try { await writable.abort(error); } catch { /* already gone */ }
            }
            throw error;
          }
          await writable.close();             // exactly one close, ours
          return;
        }
      }
    }
    await saveAsFallback(await response.blob(), filename);
  } catch (error) {
    if (isPickerCancel(error)) return;
    toast(error.message, true);
  } finally {
    if (node) {
      node.disabled = Boolean(node.dataset.download) && (!(state.downloads || []).includes(name) ||
        (state.running && state.progress?.phase === 'exporting'));
      delete node.dataset.downloadBusy;
      if (previous !== null) node.textContent = previous;
    }
  }
}
if ($('results-connect')) $('results-connect').onclick = () => {
  showTab('unblock');
  window.openFoundProxies?.();     // ui/unblock.js opens its entry for the proxies found by the application.
};
document.querySelectorAll('[data-download]').forEach(node => node.onclick = () => downloadFile(node.dataset.download, node));
