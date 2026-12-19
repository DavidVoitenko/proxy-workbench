  function telegramRefresh(area, status, run, active) {
    const page = input('text'), fresh = input('text'), source = input('text'), checks = input('text');
    const vault = input('checkbox'), links = input('checkbox'), allow = input('checkbox'), review = node('div');
    const paths = [page, fresh, source, checks];
    let ticket, version = 0;
    function discardReview(token) {
      if (token) post('telegram-preview', {discard_refresh:token}).catch(() => {});
    }
    function clearReview() {
      version++;
      clearTimeout(telegramTimer);
      discardReview(ticket);
      ticket = null;
      review.replaceChildren();
      allow.checked = false;
      status.textContent = '';
      update();
    }
    function update() {
      fresh.disabled = vault.checked;
      show.disabled = !allow.checked || !page.value || !(fresh.value || vault.checked || source.value) ||
        Boolean(source.value) !== Boolean(checks.value) || (links.checked && !source.value);
    }
    const show = button(uiLabel('telegramRefresh.show'), () => {
      if (show.disabled) return;
      clearReview();
      const request = version;
      const refresh = {page:page.value, fresh:fresh.value, vault:vault.checked,
        source:source.value, checks:checks.value, links:links.checked};
      run(async () => {
        const plan = await post('telegram-preview', {refresh, confirm:true});
        if (!active() || request !== version) discardReview(plan.token);
        return plan;
      }, plan => {
        if (request !== version) return;
        ticket = plan.token;
        const {count, socks5, mtproto, seconds} = plan;
        const summary = uiLabel('telegramRefresh.summary', {count, socks5, mtproto, seconds, total:plan.rows.length});
        review.append(node('p', '', summary));
        for (const row of plan.rows) {
          const start = uiLabel('telegramRefresh.line', {page:row.page_row, source:row.file_row ?? '—'});
          const protocol = row.protocol === 'mtproto' ? 'MTProto' : 'SOCKS5';
          const result = row.status === 'current' ? uiLabel('telegramRefresh.current', {
            delay:row.latency_ms, until:new Date(row.valid_until * 1000).toLocaleTimeString(lang)
          }) : row.status === 'changed' ? uiLabel('telegramRefresh.changed') :
            row.status === 'stale' ? uiLabel('telegramRefresh.stale') : uiLabel('telegramRefresh.removed');
          review.append(node('p', '', protocol + ' · ' + start + ' · ', node('strong', '', result)));
        }
        telegramTimer = setTimeout(() => {
          if (active() && request === version) {
            clearReview();
            status.textContent = uiLabel('telegramReceive.stale');
          }
        }, plan.seconds * 1000);
        if (!ticket) {
          review.append(hint(uiLabel('telegramFiles.invalid')));
          return;
        }
        const own = input('checkbox'), plain = input('checkbox');
        const consent = refresh.vault && plan.socks5
          ? plan.mtproto ? uiLabel('telegramDesk.mixedCredentials') : uiLabel('telegramDesk.credentials')
          : uiLabel('telegramFiles.plain');
        const download = button(uiLabel('telegramDesk.download'), () => {
          if (download.disabled || request !== version || !ticket) return;
          const select = [ticket];
          ticket = null;
          clearTimeout(telegramTimer);
          review.replaceChildren();
          run(() => post('telegram-export', {refresh, select, confirm:true, confirm_credentials:true}), result => {
            if (request !== version) return;
            for (const field of paths) field.value = '';
            vault.checked = links.checked = false;
            clearReview();
            saveText(result.content, result.filename);
            status.textContent = uiLabel('telegramDesk.done', {count:result.count});
          });
        }, 'primary');
        download.disabled = true;
        own.onchange = plain.onchange = () => { download.disabled = !own.checked || !plain.checked; };
        review.append(label(uiLabel('telegramReceive.owned'), own), label(consent, plain),
          hint(uiLabel('telegramDesk.privacy')), download);
      });
    });
    for (const field of paths) {
      field.spellcheck = false;
      field.oninput = clearReview;
    }
    vault.onchange = () => {
      if (vault.checked) fresh.value = '';
      clearReview();
    };
    links.onchange = clearReview;
    allow.onchange = update;
    clearTelegramRefresh = clearReview;
    update();
    area.append(hint(uiLabel('telegramRefresh.help')),
      label(uiLabel('telegramRefresh.page') + ' (.html · ≤ 64 KiB · POSIX 0600/0400)', page),
      label(uiLabel('telegramRefresh.vault'), vault),
      label(uiLabel('telegramFiles.fresh'), fresh),
      node('div', 'field-grid two', label(uiLabel('telegramDesk.source'), source),
        label(uiLabel('telegramDesk.checks'), checks)),
      label(uiLabel('telegramDesk.links'), links), label(uiLabel('telegramFiles.allow'), allow), show, review);
  }
