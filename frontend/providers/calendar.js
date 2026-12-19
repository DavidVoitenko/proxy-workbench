  function calendar() {
    const current = ++turn;
    discard();
    let sequence = 0, timer, batch, snapshot, retryOffer;
    const chosen = new Map();
    const retryNames = [];
    const bar = el('div'), status = hint(uiLabel('provider.loading')), progress = hint(''), area = el('div');
    const refresh = button(uiLabel('traffic.refresh'), () => load());
    const start = button(uiLabel('provider.refreshOverdue'), () => {
      if (confirm(uiLabel('provider.confirmOverdue'))) load('refresh-overdue', {confirm:true});
    });
    const subset = button(uiLabel('provider.refreshSelected'), () => {
      if (!chosen.size || !snapshot) return;
      const message = [uiLabel('provider.confirmUpdates'), ...chosen.values()].join('\n');
      if (confirm(message)) load('refresh-selected', {
        confirm:true, account_ids:[...chosen.keys()], selection_id:snapshot
      });
    });
    const retry = button(uiLabel('provider.retryFailed'), () => {
      if (chosen.size || !retryOffer || !retryNames.length) return;
      const message = [uiLabel('provider.confirmRetry'), ...retryNames].join('\n');
      if (confirm(message)) load('retry-failed', {
        confirm:true, run:retryOffer.run, retry_id:retryOffer.retry_id
      });
    });
    const cancel = button(uiLabel('provider.cancelOverdue'), () => load('cancel-overdue', {run:batch.run}));
    start.disabled = subset.disabled = cancel.hidden = retry.hidden = true;
    bar.className = 'card-title';
    const buttons = el('div');
    buttons.className = 'button-row';
    buttons.append(refresh, retry, subset, start, cancel, button(uiLabel('personal.close'), reset));
    bar.append(el('h2', uiLabel('provider.calendar')), buttons);
    status.setAttribute('role', 'status');
    progress.setAttribute('aria-live', 'polite');
    root.replaceChildren(bar, status, progress, area);
    const stores = {session:'provider.thisSession', file:'personal.encryptedFile', system:'provider.systemPasswordStore'};
    const date = at => Number.isFinite(at) && at > 0 && at <= 253402300799 ?
      new Date(at * 1000).toLocaleString(lang) : t('view.unknown');
    function render(data) {
      area.replaceChildren();
      area.inert = false;
      chosen.clear();
      snapshot = data.selection_id;
      batch = data.batch;
      const active = batch && ['running','cancelling'].includes(batch.state);
      retryOffer = data.retry;
      retryNames.length = 0;
      retry.hidden = true;
      retry.disabled = false;
      start.hidden = subset.hidden = !!active;
      subset.disabled = true;
      start.disabled = data.busy || !data.overdue;
      cancel.hidden = !active;
      cancel.disabled = batch?.state !== 'running';
      const phase = active ? uiLabel('provider.active') :
        batch?.state === 'cancelled' ? uiLabel('traffic.stopped') : '';
      progress.textContent = batch ? [phase, uiLabel('provider.batchProgress', batch)].filter(Boolean).join(' · ') : '';
      if (active || data.items.some(item => item.sync_progress && item.sync_progress.state !== 'paused')) {
        timer = setTimeout(() => load(), 1000);
      }
      const summary = [uiLabel('traffic.localTime') + ' ' + date(data.as_of),
        uiLabel('group.available') + ' ' + data.available_now, uiLabel('provider.overdue') + ' ' + data.overdue,
        uiLabel('attempt.kind.rate_limit') + ' ' + data.paused];
      if (data.next_sync) summary.push(t('sched.next') + ' ' + date(data.next_sync));
      status.textContent = summary.join(' · ');
      if (data.busy) area.append(hint(uiLabel('provider.waitForTheCurrentOperationTo')));
      if (data.file_locked) area.append(hint(uiLabel('provider.unlockTheEncryptedFileFirst')));
      if (!data.items.length) {
        area.append(hint(uiLabel('traffic.noEntriesYet')));
        return;
      }
      const wrap = el('div'), table = el('table');
      wrap.className = 'table-wrap';
      table.setAttribute('aria-label', uiLabel('provider.calendar'));
      const head = table.createTHead().insertRow();
      const selection = el('th', uiLabel('personal.selected'));
      head.append(selection);
      for (const text of [uiLabel('personal.provider'), uiLabel('provider.storage'), uiLabel('provider.manual'),
        uiLabel('provider.scheduled'), uiLabel('personal.lastOk'), t('cat.error')]) head.append(el('th', text));
      const body = table.createTBody();
      for (const item of data.items) {
        if (!Object.hasOwn(names, item.source) || !Object.hasOwn(stores, item.storage)) continue;
        const row = body.insertRow();
        const cell = row.insertCell();
        const name = names[item.source] + ' · ' + uiLabel(stores[item.storage]);
        if (item.connected && retryOffer?.account_ids.includes(item.account_id)) retryNames.push(name);
        if (snapshot && !data.busy && item.connected && item.automatic && item.overdue && item.account_id) {
          const box = el('input');
          box.type = 'checkbox';
          box.setAttribute('aria-label', name);
          box.onchange = () => {
            if (box.checked) chosen.set(item.account_id, name);
            else chosen.delete(item.account_id);
            selection.textContent = t('results.selectedCount', {count:chosen.size});
            subset.disabled = !chosen.size;
            retry.disabled = start.disabled = !!chosen.size;
          };
          cell.append(box);
        }
        row.insertCell().textContent = names[item.source] +
          (item.connected ? '' : ' · ' + uiLabel('provider.unsavedPreview'));
        row.insertCell().textContent = uiLabel(stores[item.storage]);
        row.insertCell().textContent = item.available_now ? uiLabel('group.available') :
          data.busy && !item.manual_at ? uiLabel('provider.queued') : date(item.manual_at);
        const timing = row.insertCell();
        timing.textContent = item.automatic ?
          (item.overdue ? uiLabel('provider.overdue') + ' · ' : '') + date(item.next_sync) : t('sched.disabled');
        if (item.connected) {
          const period = uiLabel('provider.intervalLabel', {minutes:item.interval_minutes ?? 60});
          const settings = button(period, () => {
            storage = item.storage;
            selected = item.source;
            open();
          });
          settings.setAttribute('aria-label', name + ' · ' + period);
          settings.disabled = data.busy;
          timing.append(' ', settings);
        }
        row.insertCell().textContent = item.connected ? date(item.last_sync) : '—';
        const reason = row.insertCell();
        reason.textContent = item.error === 'provider_rate' ? uiLabel('attempt.kind.rate_limit') :
          item.error ? errorText(item.error, item.source) : '—';
        if (supportsPages(item.source, item.storage) && item.sync_progress) {
          reason.append(pageProgress(item.sync_progress, item.source, item.storage, () => load()));
        }
      }
      retry.hidden = data.busy || !retryNames.length || retryNames.length !== retryOffer.account_ids.length;
      wrap.append(table);
      area.append(wrap);
    }
    async function load(action, body) {
      if (current !== turn) return;
      clearTimeout(timer);
      const id = ++sequence;
      if (action) area.inert = subset.disabled = start.disabled = retry.disabled = cancel.disabled = refresh.disabled = true;
      try {
        const previous = action ? await post(action, body) : batch;
        const data = await post('calendar', {});
        if (current !== turn || id !== sequence) return;
        render(data);
        if (previous && batch && (action || ['running','cancelling'].includes(previous.state)) &&
            !['running','cancelling'].includes(batch.state) && batch.updated) {
          document.dispatchEvent(new CustomEvent('pwb:provider-change'));
        }
      } catch (e) {
        if (current === turn && id === sequence) {
          status.textContent = e?.code === 'invalid_selection' ? uiLabel('provider.selectionChanged') :
            e?.code === 'busy' ? uiLabel('provider.waitForTheCurrentOperationTo') :
            uiLabel('personal.actionFailedCheckTheInputAnd');
        }
      } finally {
        if (current === turn && id === sequence) refresh.disabled = false;
      }
    }
    load();
  }
