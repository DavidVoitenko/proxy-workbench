(() => {
  'use strict';
  const syncLabels = {
    locate:['Find synced entry', 'Найти запись после синхронизации'],
    recheck:['Review matched entry', 'Проверить сохранённую пару'],
    openChecks:['Select in My proxies', 'Выделить в «Моих прокси»'],
    confirmed:['Webshare confirmed this IP and port for the request. Check the entry on all affected profiles.',
      'Webshare подтвердил IP и порт по этой заявке. Проверьте запись на всех затронутых профилях.'],
    suggestion:['One entry changed in a complete Webshare sync. This is a local suggestion. Webshare has not confirmed the pair.',
      'При полной синхронизации Webshare изменилась одна запись. Это местное предположение. Webshare не подтвердил пару.'],
    noSuggestion:['No single change could be linked to this request. Only match manually if you verified the exact pair with Webshare.',
      'Не удалось однозначно связать изменение с заявкой. Сопоставляйте вручную только после сверки пары с Webshare.'],
    afterMatch:['Every affected profile passed in the last 15 minutes after the match and the latest sync.',
      'Все затронутые профили прошли проверку за последние 15 минут после сохранения пары и последней синхронизации.'],
    checkAgain:['Repeat the checks on all affected profiles. No fresh confirmation after the match and the latest sync.',
      'Повторите проверки по всем затронутым профилям. После сохранения пары и последней синхронизации нет свежего подтверждения.']
  };
  const watchLabels = {
    en: ['Last selection in this period', 'Select unfinished jobs', 'Webshare confirmed the pair.'],
    ru: ['Последняя выборка за период', 'Выбрать незавершённые задания', 'Webshare подтвердил пару.'],
    uk: ['Остання вибірка за період', 'Вибрати незавершені завдання', 'Webshare підтвердив пару.'],
    de: ['Letzte Auswahl in diesem Zeitraum', 'Offene Aufträge auswählen', 'Webshare hat das Paar bestätigt.'],
    es: ['Última selección del período', 'Seleccionar trabajos pendientes', 'Webshare confirmó el par.'],
    fr: ['Dernière sélection de la période', 'Sélectionner les tâches en attente', 'Webshare a confirmé la paire.'],
    pt: ['Última seleção do período', 'Selecionar tarefas pendentes', 'A Webshare confirmou o par.'],
    it: ['Ultima selezione del periodo', 'Seleziona le attività in sospeso', 'Webshare ha confermato la coppia.'],
    pl: ['Ostatni wybór w tym okresie', 'Wybierz niedokończone zadania', 'Webshare potwierdził parę.'],
    tr: ['Bu dönemdeki son seçim', 'Tamamlanmamış işleri seç', 'Webshare çifti doğruladı.'],
    zh: ['此期间上次所选的任务', '选择未完成的任务', 'Webshare 已确认地址对。'],
    ja: ['この期間の前回の選択', '未完了のジョブを選択', 'Webshare がペアを確認しました。']
  };
  const watchKeys = {lastSelection:0, selectUnfinished:1, pairConfirmed:2};
  const label = (name, values) => (watchLabels[lang] || watchLabels.en)[watchKeys[name]] ??
    syncLabels[name]?.[lang === 'ru' ? 1 : 0] ?? uiLabel('replaceDesk.' + name, values);
  const providers = {webshare:'Webshare', proxycheap:'Proxy-Cheap', proxyseller:'Proxy-Seller'};
  const hint = key => node('p', 'hint', label(key));
  const field = (title, input) => node('label', '', node('span', '', title), input);
  const utc = at => new Date(at * 1000).toISOString().slice(0, 19).replace('T', ' ');

  function node(tag, className = '', ...children) {
    const element = document.createElement(tag);
    element.className = className;
    element.append(...children);
    return element;
  }
  function button(key, action) {
    const control = node('button', 'button light', label(key));
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }
  function input(type) {
    const control = node('input');
    control.type = type;
    control.autocomplete = 'off';
    if (type !== 'checkbox') control.required = true;
    if (type === 'number') {
      control.min = '0';
      control.max = '1000000';
    }
    return control;
  }

  // Keep the full signed 64-bit range without rounding IDs through Number.
  function validWebshareId(value) {
    return /^[1-9][0-9]{0,18}$/.test(value) && (value.length < 19 || value <= '9223372036854775807');
  }

  function errorKey(code, online) {
    switch (code) {
      case 'period_conflict': case 'outside_period': case 'invalid_policy': case 'duplicate_decision': return code;
      case 'literal_address_required': case 'duplicate_address': return 'address';
      case 'account_unavailable': case 'ownership_conflict': case 'vault_unavailable':
      case 'provider_denied': case 'inventory_conflict': return 'account';
      case 'revision_conflict': case 'not_eligible': case 'refusal_required': return 'stale';
      case 'queue_conflict': case 'queue_out_of_order': case 'approval_conflict': case 'preview_required': return 'stale';
      case 'schedule_exists': return 'scheduleExists';
      case 'queue_pending': return 'queuePending';
      case 'queue_plan_changed': case 'included_quota_unverified': case 'provider_failure_unconfirmed':
      case 'cost_unconfirmed': return 'queueTerms';
      case 'plan_conflict': case 'provider_limit': return 'checkPlan';
      case 'provider_rate': case 'check_cooldown': return 'pause';
      default: return online ? 'unknown' : 'failed';
    }
  }

  function table(titles, body) {
    return node('div', 'table-wrap', node('table', 'imp-table',
      node('thead', '', node('tr', '', ...titles.map(title => node('th', '', title)))), body));
  }

  const checkReasons = {
    proxy_timeout:'claim.reason_proxy_timeout', service_error:'comparison.siteErrors',
    network_down:'personal.networkDown', target_unavailable:'personal.targetUnavailable',
    auth_failed:'personal.wrongLoginOrPassword', auth_required:'personal.loginRequired',
    blocked:'personal.blocked', forbidden:'attempt.kind.blocked',
    rate_limit:'failures.pause', rate_limited:'failures.pause', timeout:'personal.timedOut',
    dns_error:'personal.domainNotResolved', vault_locked:'personal.passwordStoreLocked',
    local_denied:'failure.SCOPE_DENYLIST.title', content_mismatch:'failure.CONTENT_MISMATCH.title',
    hash_mismatch:'failure.HASH_MISMATCH.title', failed:'personal.checkFailed', unknown:'failures.pairedUnknown'
  };
  function proposalReason(reason) {
    if (reason === 'verification_required') return t('svc.verified');
    if (checkReasons[reason]) return uiLabel(checkReasons[reason]);
    if (['sustained_refusal', 'duration_required', 'control_failed', 'check_cooldown'].includes(reason)) {
      return label('reason.' + reason);
    }
    return label('state.' + reason);
  }

  function duration(seconds) {
    const pad = value => String(Math.floor(value) % 60).padStart(2, '0');
    return Math.floor(seconds / 3600) + ':' + pad(seconds / 60) + ':' + pad(seconds);
  }

  function available(row) {
    return row.storage === 'system' && Number.isSafeInteger(row.revision) && row.revision > 0 &&
      !['unavailable', 'expired', 'delete_pending'].includes(row.status) &&
      /^(?:https?|socks5h?):\/\/(?:[a-z0-9.-]+|\[[a-f0-9:]+\]):\d+$/i.test(row.proxy);
  }

  function afterResult(state) {
    switch (state) {
      case 'passed': return uiLabel('failures.passed');
      case 'failed': return uiLabel('personal.checkFailed');
      case 'inconclusive': return uiLabel('failures.unknown');
      case 'stale': return uiLabel('ipv6History.stale');
      case 'check_cooldown': case 'missing_context': return label('reason.' + state);
      case 'refused': case 'before_sync': case 'no_checks': return label('after.' + state);
      default: return '—';
    }
  }

  function afterMatch(row, generated) {
    const report = row.after_match;
    const area = node('section', '', node('h4', '', label('after.title', {
      request:row.code ?? (row.item == null ? '—' : '#' + row.item)})));
    if (report.reason) {
      const key = ['access_changed', 'sync_required', 'policy_entry_changed'].includes(report.reason)
        ? 'reason.' + report.reason : matchError(report.reason);
      area.append(hint(key));
      return area;
    }
    area.append(node('p', 'hint', label('after.rules', {time:utc(generated)})),
      hint(report.numbering === 'log' ? 'after.legacy' : 'after.order'));
    if (report.trimmed_at != null) area.append(node('p', 'hint', label('after.trim', {time:utc(report.trimmed_at)})));
    const body = node('tbody');
    for (const profile of report.profiles) {
      const latest = node('td');
      if (profile.last_at == null) latest.append('—');
      else latest.append(afterResult(profile.last_result), node('div', '', utc(profile.last_at)));
      const totals = node('td', '', label('after.totals', profile));
      if (profile.gaps_over_1h) totals.append(node('div', '', uiLabel('personal.hourGaps') + ' · ' + profile.gaps_over_1h));
      const times = node('td', '', uiLabel('personal.lastOk') + ' · ' +
        (profile.last_pass_at == null ? '—' : utc(profile.last_pass_at)),
        node('div', '', label('after.lastFailure') + ' · ' +
          (profile.last_failure_at == null ? '—' : utc(profile.last_failure_at))));
      body.append(node('tr', '', node('th', '', '#' + profile.profile), node('td', '', node('strong', '',
        afterResult(profile.state))), latest, node('td', '', String(profile.before_failures ?? '—')), totals, times));
    }
    area.append(table([uiLabel('ipv6History.site'), label('after.current'), uiLabel('personal.lastCheckAt') + ' (UTC)',
      label('after.original'), uiLabel('ownerArchive.sample'), 'UTC'], body));
    return area;
  }

  function showFollow(results, report, address, openMatch, checkJob, recoverSingle, selectJob) {
    const sync = report.last_sync == null ? '—' : utc(report.last_sync);
    results.append(node('p', '', label('followBudget', {...report, sync})),
      node('p', '', label('followCounts', report.counts)), hint('followNote'));
    if (!report.rows.length) return results.append(hint('noRecords'));
    const body = node('tbody');
    const titles = [address ? uiLabel('personal.address') : label('requestCode'),
      label('recordedAt'), label('result'), label('reason')];
    if (!address) titles.push(label('failures'), label('times'), label('actions'));
    for (const row of report.rows) {
      const identifier = address ? (row.item == null ? '—' : address(row.item)) : row.code;
      const line = node('tr', '', node('td', 'mono', identifier), node('td', '', utc(row.recorded_at)),
        node('td', '', label('follow.' + row.state)), node('td', '', label('reason.' + row.reason)));
      if (row.webshare_state) {
        line.lastElementChild.append(node('p', 'hint', 'Webshare · ' + row.webshare_state));
        if (row.approved_plan_id) line.lastElementChild.append(node('p', 'hint',
          label('consent', {plan:row.approved_plan_id, time:utc(row.recorded_at)})));
      }
      if (row.receipt) {
        const key = row.receipt.provider_confirmed ? 'after.receipt' : 'matchReceipt';
        line.lastElementChild.append(node('p', 'hint', label(key, {
          matched:utc(row.receipt.matched_at), sync:utc(row.receipt.last_sync)})));
      }
      if (!address) {
        const actions = node('td');
        selectJob?.(actions, row);
        if (row.webshare_state && row.webshare_state !== 'completed') {
          jobActions(actions, row.webshare_state, row.code, checkJob);
          if (row.webshare_state === 'unknown' && row.single_plan_id) recoverSingle(actions, row);
        }
        const canMatch = row.state === 'missing' && (!row.webshare_state || row.webshare_state === 'completed');
        if (canMatch && report.source === 'webshare') {
          actions.append(button(row.receipt ? 'recheck' : 'locate', () => openMatch(row.code, true)));
        }
        if (canMatch && !row.receipt) {
          actions.append(button('matchOpen', () => openMatch(row.code)));
        }
        line.append(node('td', '', String(row.failures)),
          node('td', '', utc(row.first_at) + ' – ' + utc(row.last_at)), actions);
      }
      body.append(line);
    }
    results.append(table(titles, body));
    for (const row of report.rows) {
      if (row.after_match) results.append(afterMatch(row, report.generated_at));
    }
  }

  function matchError(code) {
    switch (code) {
      case 'no_suggestion': return 'noSuggestion';
      case 'already_matched': return 'matchConflict';
      case 'checks_required': return 'matchChecks';
      case 'sync_required': return 'matchSync';
      case 'missing_context': case 'account_changed': case 'account_unavailable':
      case 'ambiguous_address': case 'incomplete_inventory': case 'entry_unavailable': return 'reason.' + code;
      case 'identity_conflict': case 'original_present': case 'address_not_new':
      case 'ownership_conflict': case 'revision_conflict': return 'matchConflict';
      default: return 'failed';
    }
  }

  function matchPanel(area, run, archive, code, render, locate) {
    const source = archive.source, provider = providers[source];
    area.replaceChildren(node('h4', '', label('matchTitle', {provider, code})));
    const result = node('div');
    result.setAttribute('role', 'status');
    const matchFor = ({id, revision}) => ({schema:'provider-replacement-match/1', source, code,
      replacement:{id, revision}});
    function show(entry, report) {
      const {id, revision, proxy} = entry;
      if (locate) {
        result.append(node('strong', 'mono', label('matchOption', {proxy, revision})));
        if (report.state !== 'operator_matched') result.append(hint(report.provider_confirmed ? 'confirmed' : 'suggestion'));
      }
      result.append(node('p', '', label('matchDelta', {...report, sync:utc(report.last_sync)})),
        hint(report.identity === 'retained' ? 'matchRetained' : 'matchNew'));
      if (locate) {
        result.append(button('openChecks', () => document.dispatchEvent(
          new CustomEvent('pwb:replacement-open', {detail:{id, revision}}))));
      }
      if (report.state === 'operator_matched') {
        return result.append(hint(report.replacement === 'fresh_pass' ? 'afterMatch' : 'checkAgain'));
      }
      if (report.state !== 'confirmation_required' || report.replacement !== 'fresh_pass' ||
          !/^[a-f0-9]{64}$/.test(report.revision)) return result.append(hint('matchChecks'));
      const save = button('matchSave', () => {
        if (!result.contains(save) ||
            !confirm(label('matchConfirm', {provider, code, proxy, revision}))) return;
        request({action:locate ? 'confirm-suggestion' : 'confirm-replacement', match:matchFor(entry),
          revision:report.revision, confirm:true}, render);
      });
      result.append(hint('reason.fresh_pass'), save);
    }
    run(async () => {
      const {items} = await api('/api/personal/list', {});
      const entries = items.filter(row => available(row) && row.managed && row.managed_by === provider);
      if (!locate || !entries.length) return {entries};
      try {
        const report = await api('/api/personal/provider-replacement', {action:'locate', source, code,
          entries:entries.map(({id, revision}) => ({id, revision}))});
        return {entries, report};
      } catch (error) {
        return {failure:matchError(error?.code)};
      }
    }, ({entries, report, failure}) => {
      if (failure) return area.append(hint(failure));
      if (!entries.length) return area.append(hint('matchEmpty'));
      if (locate) {
        area.append(result);
        return show(entries[report.item - 1], report);
      }
      const select = node('select');
      select.append(new Option('—', ''));
      for (const {proxy, revision} of entries) select.append(new Option(label('matchOption', {proxy, revision})));
      const preview = button('matchPreview', () => {
        const entry = entries[select.selectedIndex - 1];
        request({action:'reconcile', match:matchFor(entry)}, report => show(entry, report));
      });
      preview.disabled = true;
      select.addEventListener('change', () => {
        result.replaceChildren();
        preview.disabled = select.selectedIndex < 1;
      });
      area.append(hint('matchHint'), field(label('matchEntry'), select), preview, result);
    });

    function request(payload, done) {
      result.replaceChildren();
      run(async () => {
        try {
          const reply = await api('/api/personal/provider-replacement', payload);
          if (payload.confirm) return await api('/api/personal/provider-replacement', archive);
          return reply;
        } catch (error) {
          return {failure:matchError(error?.code)};
        }
      }, reply => reply.failure ? result.append(hint(reply.failure)) : done(reply));
    }
  }

  function batchMessage(error) {
    switch (error) {
      case 'provider_rate': return 'pause';
      case 'sync_required': return 'matchSync';
      case 'account_changed': case 'account_unavailable': case 'missing_context':
      case 'incomplete_inventory': case 'ambiguous_address': return 'reason.' + error;
      case 'provider_denied': case 'vault_unavailable': return 'account';
      case 'submission_unknown': return 'queueUnknown';
      case 'submission_failed': return 'queueFailed';
      case 'submission_pending': case 'preview_timeout': case 'provider_unavailable': return 'batchPending';
      default: return error ? 'batchConflict' : 'batchLost';
    }
  }

  function batchControls(results, report, run, read, render) {
    const batch = report.last_batch;
    if (report.source !== 'webshare') return;
    const picks = new Map();
    for (const row of report.rows) {
      if (!row.webshare_state || ['unknown', 'failed'].includes(row.webshare_state) ||
          ['account_changed', 'account_unavailable', 'missing_context'].includes(row.reason)) continue;
      const pick = input('checkbox');
      picks.set(row.code, pick);
      pick.addEventListener('change', update);
    }
    if (!picks.size && !batch) return;
    const summary = node('p');
    summary.setAttribute('role', 'status');
    if (batch) {
      summary.textContent = label('lastSelection') + ' · ' +
        label('batchSummary', {matched:batch.matched, total:batch.rows.length});
      if (batch.retry_at) summary.textContent += ' ' + label('pause') + ' · ' + utc(batch.retry_at) + ' UTC';
    }
    results.append(summary);
    const selected = () => [...picks.keys()].filter(code => picks.get(code).checked);
    const check = button('batchCheck', () => {
      const codes = selected();
      if (!results.contains(check) || !codes.length || codes.length > 10 ||
          !confirm(label('batchConfirm', {codes:codes.join(', ')}))) return;
      run(async () => {
        try {
          await queueRequest({action:'webshare-status-batch', codes, confirm:true});
        } catch (error) {
          // A lost response can follow a successful commit. Read only the
          // archive, never repeat the provider check without confirmation.
          return {failure:batchMessage(error?.code), current:await read().catch(() => null)};
        }
        return {current:await read().catch(() => null)};
      }, ({current, failure}) => {
        if (!current) return results.replaceChildren(hint(failure || 'batchLost'));
        render(current);
        if (failure) results.prepend(hint(failure));
      });
    });
    function update() {
      const count = selected().length;
      check.disabled = count < 1 || count > 10;
      for (const pick of picks.values()) pick.disabled = !pick.checked && count >= 10;
    }
    update();
    const pending = new Set(batch?.rows.filter(row => row.error === 'submission_pending' && picks.has(row.code))
      .map(row => row.code));
    if (picks.size) results.append(hint('batchHint'));
    if (pending.size) results.append(button('selectUnfinished', () => {
      for (const [code, pick] of picks) pick.checked = pending.has(code);
      update();
    }));
    if (picks.size) results.append(check);
    return (actions, row) => {
      const result = batch?.rows.find(item => item.code === row.code);
      if (row.webshare_state === 'completed') actions.append(hint('pairConfirmed'));
      if (result && !['unknown', 'failed'].includes(row.webshare_state)) {
        actions.append(hint(result.synced_entry ? 'batchMatched' : batchMessage(result.error)));
      }
      const pick = picks.get(row.code);
      if (pick) actions.append(node('label', 'check-label', pick, node('span', '', label('batchPick', row))));
    };
  }

  function archivePanel(area, status, run) {
    area.append(node('h3', '', label('archive')), hint('archiveHint'));
    run(() => api('/api/personal/provider-replacement', {action:'list-periods'}), ({periods}) => {
      if (!periods.length) return area.append(hint('archiveEmpty'));
      const select = node('select'), results = node('div');
      for (const period of periods) {
        select.append(new Option(providers[period.source] + ' · ' + period.period_start + ' – ' + period.period_end));
      }
      select.addEventListener('change', () => results.replaceChildren());
      const check = button('archiveOpen', () => {
        results.replaceChildren();
        const {source, period_start, period_end} = periods[select.selectedIndex];
        const archive = {action:'archive', source, period_start, period_end};
        const read = () => api('/api/personal/provider-replacement', archive);
        function render(report, recovered) {
          const match = node('div');
          results.replaceChildren();
          if (recovered) results.append(node('p', 'hint', label('recoverSaved', {code:recovered})));
          const selectJob = batchControls(results, report, run, read, render);
          showFollow(results, report, null, (code, locate) => matchPanel(match, run, archive, code, render, locate),
            request => run(async () => {
              await queueRequest(request);
              return read();
            }, render), (actions, row) => {
              actions.append(node('p', 'mono', label('plan') + ' · ' + row.single_plan_id));
              recover(actions, run, {action:'webshare-recover-single', code:row.code, plan_id:row.single_plan_id},
                read, render);
            }, selectJob);
          results.append(match);
        }
        run(read, render);
      });
      area.append(field(label('archivePeriod'), select), check, results);
    });
  }

  const queueRequest = request => api('/api/personal/provider-replacement', request, {timeoutMs:45000});

  function jobActions(area, state, code, check) {
    if (state === 'unknown' || state === 'failed') {
      return area.append(hint(state === 'unknown' ? 'queueUnknown' : 'queueFailed'));
    }
    area.append(hint('queuePending'), button('queueCheck', () => {
      if (confirm(label('queuePoll', {code}))) check({action:'webshare-status', code, confirm:true});
    }));
  }

  function recoveryError(code, fallback) {
    switch (code) {
      case 'vault_unavailable': case 'provider_denied': return 'account';
      case 'plan_conflict': return 'checkPlan';
      case 'sync_required': case 'account_unavailable': return 'recoverSync';
      case 'account_changed': return 'reason.account_changed';
      case 'provider_rate': case 'check_cooldown': return 'pause';
      case 'offer_conflict': case 'queue_conflict': case 'queue_out_of_order':
      case 'revision_conflict': case 'submission_conflict': return 'offerChanged';
      case 'job_ambiguous': case 'job_not_found': case 'job_list_incomplete': return 'lookupMissing';
      case 'preview_pending': case 'preview_timeout': case 'provider_unavailable': return 'batchPending';
      case 'preview_conflict': case 'preview_mismatch': return 'estimateMismatch';
      case 'cost_unconfirmed': case 'included_quota_unverified': case 'provider_limit':
      case 'provider_failure_unconfirmed': return 'queueTerms';
      case 'submission_mismatch': case 'replacement_unverified': case 'queue_plan_changed':
      case 'inventory_conflict': case 'original_present': case 'incomplete_inventory': return 'recoverMismatch';
      default: return fallback;
    }
  }

  function recover(body, run, request, read, render, context) {
    const {code, plan_id:plan, queue_key} = request;
    const estimate = request.action === 'queue-recover-preview';
    const reopen = queue_key ? 'queueReopen' : 'failed';
    const id = input('text'), message = node('p', 'hint');
    id.inputMode = 'numeric';
    message.setAttribute('role', 'status');
    let offer;
    function clearOffer() {
      offer = null;
      message.textContent = '';
    }
    const verify = button(estimate ? 'estimateVerify' : 'recoverCheck', () => {
      const job = id.value;
      if (!verify.isConnected || !body.contains(verify) || !validWebshareId(job) ||
          !confirm(label(estimate ? 'estimateConfirm' : 'recoverConfirm', {...context, code, plan, job}))) return;
      const payload = {...request, job_id:job, confirm:true, ...(offer ? {offer} : {})};
      clearOffer();
      run(async () => {
        try {
          const result = await queueRequest(payload);
          if (estimate) {
            if (result.dry_run !== true || result.provider_changes !== 0 || result.item !== request.item ||
                !['validated', 'failed'].includes(result.state)) return {failure:reopen};
            const current = await read();
            const saved = current.report;
            return saved.queue_key === queue_key && saved.next_item === request.item &&
              saved.revision === request.revision && saved.preview_state === result.state ? current : {failure:reopen};
          }
          if (!result.provider_confirmed || result.code !== code) return {failure:reopen};
          const current = await read();
          const saved = queue_key ? current.report.queue_key === queue_key &&
            current.report.history.some(row => row.code === code && row.state === 'completed') :
            current.rows.some(row => row.code === code && row.webshare_state === 'completed');
          return saved ? current : {failure:reopen};
        } catch (error) {
          const failure = recoveryError(error?.code, reopen);
          return {failure:!queue_key && failure === 'recoverSync' ? 'matchSync' : failure};
        }
      }, result => {
        if (result.failure) {
          if (payload.offer) {
            id.value = '';
            verify.disabled = true;
          }
          message.textContent = label(result.failure);
          return;
        }
        body.replaceChildren();
        render(result, code);
      });
    });
    verify.disabled = true;
    id.addEventListener('input', () => {
      clearOffer();
      verify.disabled = !validWebshareId(id.value);
    });
    if (!estimate) body.append(hint('recoverHint'));
    if (queue_key) {
      const find = button('lookupJob', () => {
        if (!find.isConnected || !body.contains(find) ||
            !confirm(label(estimate ? 'lookupEstimate' : 'lookupSubmission', {...context, code, plan}))) return;
        clearOffer();
        id.value = '';
        verify.disabled = true;
        run(async () => {
          try {
            return await queueRequest({...request, confirm:true,
              action:estimate ? 'queue-find-preview' : 'queue-find-submission'});
          } catch (error) {
            return {failure:recoveryError(error?.code, 'lookupMissing')};
          }
        }, result => {
          if (result.failure || result.state !== 'suggested' || result.provider_changes !== 0 ||
              typeof result.job_id !== 'string' || !validWebshareId(result.job_id) ||
              !Number.isFinite(result.offer?.created_at) || !/^[a-f0-9]{64}$/.test(result.offer?.proof)) {
            message.textContent = label(result.failure || 'lookupMissing');
            return;
          }
          offer = result.offer;
          id.value = result.job_id;
          verify.disabled = false;
          message.textContent = label('lookupFound', {job:id.value, time:utc(offer.created_at)});
        });
      });
      body.append(find);
    }
    body.append(field(label(estimate ? 'estimateId' : 'recoverId'), id), message, verify);
  }

  function queuePanel(area, status, run) {
    const body = node('div');
    area.append(node('h3', '', label('queueOpen')), body);
    load();

    function send(request, done) {
      body.replaceChildren();
      run(async () => {
        try {
          const result = request && await queueRequest(request);
          return done ? result : await read();
        } catch (error) {
          const key = errorKey(error?.code, request?.action === 'queue-estimate');
          const failure = key === 'failed' ? 'queueReopen' : key;
          if (request && !done) {
            try {
              const current = await read();
              if (!request.queue_key || current.report.queue_key === request.queue_key) {
                return {...current, warning:request.action === 'queue-poll-preview'
                  ? recoveryError(error?.code, failure) : failure};
              }
            } catch {
              return {failure:'queueReopen'};
            }
          }
          return {failure};
        }
      }, result => result.failure ? body.append(hint(result.failure)) : (done || render)(result));
    }

    async function read() {
      const {items} = await api('/api/personal/list', {});
      const rows = items.filter(row => available(row) && row.managed_by === providers.webshare);
      const report = await queueRequest({action:'queue-open', entries:rows.map(({id, revision}) => ({id, revision}))});
      return {report, rows};
    }

    function load(request) {
      send(request, null);
    }

    function render({report, rows, warning}, recovered) {
      if (report.state === 'empty') return body.append(hint('queueEmpty'));
      const {history, positions, plan_id:plan, queue_key, revision, preview_state:estimate} = report;
      const item = report.blocked_item ?? report.next_item;
      const total = positions.length, step = history.length + (report.state === 'stopped' ? 0 : 1);
      const done = history.filter(job => job.state === 'completed').length;
      const list = node('ol');
      for (const [index, position] of positions.entries()) {
        const job = history[index];
        list.append(node('li', 'mono', rows[position]?.proxy || '—', job ? ' · ' + job.code + ' · ' + job.state : ''));
      }
      body.append(node('h4', '', label('queueProgress', {plan, done, total})), list);
      if (warning && !(warning === 'unknown' && (estimate || report.state === 'preview_unknown')) &&
          !(warning === 'batchPending' && estimate === 'validating')) {
        body.append(hint(warning));
        if (warning === 'unknown') return body.append(hint('queueReopen'));
      }
      if (recovered) return body.append(node('p', 'hint', label('recoverSaved', {code:recovered})));
      if (report.state === 'completed') return body.append(hint('queueDone'));
      const proxy = rows[positions[step - 1]]?.proxy;
      const context = {proxy:proxy || '—', plan, step, total, revision};
      if (report.started_at) {
        context.time = utc(report.started_at);
        body.append(node('p', 'hint', label('lookupTime', context)));
      }
      if (report.state === 'stopped') {
        const job = history.at(-1);
        jobActions(body, job.state, job.code, load);
        if (job.state === 'unknown') {
          if (report.blocked_reason) return body.append(hint(recoveryError(report.blocked_reason, 'recoverMismatch')));
          recover(body, run, {action:'webshare-recover', code:job.code, plan_id:plan, queue_key}, read, render, context);
        }
        return;
      }
      const next = {queue_key, item, confirm:true, dry_run:true};
      const heading = node('h4', '', label('queueNext', context));
      if (report.state === 'preview_unknown') {
        body.append(heading, hint('unknown'));
        if (estimate !== 'unknown' || !proxy || !item) return body.append(hint('estimateMismatch'));
        return recover(body, run, {...next, action:'queue-recover-preview', plan_id:plan, revision}, read, render, context);
      }
      if (report.state !== 'ready' || !proxy || !item) return body.append(hint('stale'));
      body.append(heading);
      if (estimate === 'validating') {
        body.append(hint('batchPending'), button('estimateVerify', () => {
          if (!body.contains(heading) || !confirm(label('estimateConfirm', {...context, job:report.job_id}))) return;
          load({...next, action:'queue-poll-preview', job_id:report.job_id, plan_id:plan, revision});
        }));
      } else if (estimate === 'validated' || estimate === 'failed') {
        body.append(node('p', 'hint', label(estimate === 'validated' ? 'validated' : 'declined', context)));
        if (estimate === 'validated') body.append(button('queuePrepare', () => {
          if (body.contains(heading)) send({...next, action:'queue-prepare'}, prepare);
        }));
      } else {
        body.append(button('queueEstimate', () => {
          if (body.contains(heading) && confirm(label('approve', context))) load({...next, action:'queue-estimate'});
        }));
      }

      function prepare(result) {
        if (result.state !== 'confirmation_required' || result.item !== item || result.step_revision !== revision ||
            result.estimated_additional_cost_usd !== 0 || result.included_required !== 1 ||
            result.proxies_removed !== 1 || result.proxies_added !== 1 || result.replace_with !== 'any' ||
            !/^[a-f0-9]{64}$/.test(result.approval)) return body.append(hint('queueTerms'));
        const verify = input('checkbox');
        const submit = button('queueSubmit', () => {
          if (!verify.checked || !body.contains(submit) || !confirm(label('queueConfirm', context))) return;
          load({...next, action:'queue-submit', dry_run:false, confirm_zero_cost:true, approval:result.approval});
        });
        submit.disabled = true;
        verify.addEventListener('change', () => { submit.disabled = !verify.checked; });
        body.append(heading, node('p', 'hint', label('queueCost', {plan, price:result.monthly_price_usd,
          available:result.included_available})),
          node('label', 'check-label', verify, node('span', '', label('queueVerify', context))), submit);
      }
    }
  }

  function reviewLine(row, proxy, actions, ranked) {
    const state = node('td', '', label('state.' + row.state));
    if (row.reason && row.reason !== row.state) {
      state.append(node('p', 'hint', label('reason') + ' · ' + proposalReason(row.reason)));
    }
    const tr = node('tr', '', node('td', 'mono', proxy), state,
      node('td', '', String(row.failures)), node('td', '', row.first_at == null ? '—' :
        utc(row.first_at) + ' – ' + utc(row.last_at)));
    if (ranked) tr.append(node('td', 'mono', row.first_at == null ? '—' : duration(row.span_seconds)));
    tr.append(actions);
    return tr;
  }

  function addPick(actions, row, picks, save) {
    const pick = input('checkbox');
    picks.set(row.item, pick);
    pick.addEventListener('change', () => {
      const count = [...picks.values()].filter(control => control.checked).length;
      save.disabled = count < 1 || count > 10;
      for (const control of picks.values()) control.disabled = !control.checked && count >= 10;
    });
    actions.append(node('label', 'check-label', pick, node('span', '', label('queuePick'))));
  }

  function schedulePanel(area, status, run, active, openPanel) {
    const body = node('div');
    let update;
    area.append(node('h3', '', label('scheduleOpen')), hint('queueScope'), body,
      button('queueOpen', () => openPanel(queuePanel)));
    load();

    function load(request) {
      clearTimeout(update);
      run(async () => {
        try {
          if (request) {
            const result = await queueRequest({...request, confirm:true, dry_run:true});
            if (request.action === 'schedule-queue') return {queued:result.state === 'saved'};
          }
          // Stopping the timer must remain possible without vault access.
          const {items} = await api('/api/personal/list', {}).catch(() => ({items:[]}));
          const rows = items.filter(row => available(row) && row.managed_by === providers.webshare);
          const data = await queueRequest({action:'schedule-open', entries:rows.map(({id, revision}) => ({id, revision}))});
          return {rows, data};
        } catch (error) {
          return {failure:errorKey(error?.code)};
        }
      }, result => {
        body.replaceChildren();
        if (result.queued) return openPanel(queuePanel);
        if (!result.data) return body.append(hint(result.failure || 'stale'), button('scheduleOpen', () => load()));
        render(result.data, result.rows);
      });
    }

    function render(data, rows) {
      if (data.state === 'empty') return body.append(hint('scheduleEmpty'));
      const {schedule_id, plan_id:plan, minutes, review:report, previous_queue} = data;
      // Refresh an empty view after the timer runs. Never reorder an
      // actionable shortlist under the owner's pointer.
      if (data.next_at && !report?.proposals.length) {
        update = setTimeout(() => {
          if (active()) load();
        }, Math.max(10000, data.next_at * 1000 - Date.now() + 1500));
      }
      body.append(node('p', '', label('scheduleSummary', {plan, minutes, approved:utc(data.approved_at),
        checked:utc(data.checked_at), next:data.next_at ? utc(data.next_at) : '—'})),
        button('preview', () => load({action:'schedule-run', schedule_id})),
        button('scheduleStop', () => {
          if (active() && confirm(label('scheduleStopConfirm', {plan}))) load({action:'schedule-stop', schedule_id});
        }));
      if (data.state !== 'ready') return body.append(hint(errorKey(data.issue)));
      const address = item => rows[data.positions[item - 1]]?.proxy;
      const request = {schedule_id, revision:report.revision};
      const titles = [uiLabel('personal.address'), label('result'), label('failures'), label('times'),
        label('span'), label('actions')];
      const picks = new Map();
      const save = button('queueSave', () => {
        const order = report.proposals.filter(item => picks.get(item)?.checked);
        if (!body.contains(save) || !active() || !order.length || order.length > 10 ||
            !confirm(label('scheduleQueue', {plan, addresses:order.map(address).join('\n')}))) return;
        load({...request, action:'schedule-queue', previous_queue, order});
      });
      save.disabled = true;
      body.append(node('p', '', label('budget', report)), node('p', 'hint',
        label('archivePeriod') + ' · ' + report.period_start + ' – ' + report.period_end),
        node('h4', '', label('proposals', {hours:report.proposal_hours})));
      if (report.proposals.length) {
        const proposals = node('tbody');
        for (const item of report.proposals) {
          const proxy = address(item);
          const row = report.rows[item - 1], actions = node('td');
          if (proxy) {
            addPick(actions, row, picks, save);
            actions.append(button('kept', () => {
              if (active() && body.contains(actions) && confirm(label('confirmKept', {proxy}))) {
                load({...request, action:'schedule-keep', item});
              }
            }));
          } else {
            actions.append(hint('stale'));
          }
          proposals.append(reviewLine(row, proxy || '—', actions, true));
        }
        body.append(hint('queueHint'), table(titles, proposals), save);
      } else {
        body.append(hint('noProposals'));
      }
      const others = report.rows.filter(row => row.state !== 'review');
      if (others.length) body.append(node('h4', '', label('others')), table(titles, node('tbody', '',
        ...others.map(row => reviewLine(row, address(row.item) || '—', node('td'), true)))));
    }
  }

  function panel(area, status, run, active, openPanel) {
    const scheduled = () => openPanel((...args) => schedulePanel(...args, openPanel));
    area.append(node('h3', '', label('open')), hint('queueScope'), button('archive', () => openPanel(archivePanel)),
      button('queueOpen', () => openPanel(queuePanel)), button('scheduleOpen', scheduled));
    run(() => api('/api/personal/list', {}), ({items}) => {
      const rows = items.filter(available);
      const source = node('select');
      for (const [id, name] of Object.entries(providers)) {
        if (rows.some(row => row.managed_by === name)) source.append(new Option(name, id));
      }
      const profiles = new Map();
      for (const row of rows) {
        for (const site of row.history?.sites || []) profiles.set(site.profile_id, site.origin);
      }
      if (!source.value || rows.length < 2 || !profiles.size) {
        area.append(hint('empty'));
        return;
      }
      const form = node('div');
      area.append(field(uiLabel('personal.provider'), source), form);
      source.addEventListener('change', build);
      build();

      function build() {
        status.textContent = '';
        const choices = node('div', 'field-grid two');
        const entries = rows.map(row => {
          const role = node('select');
          const roles = ['skip', 'control'];
          if (row.managed_by === providers[source.value]) roles.push('fixed', 'prior');
          for (const key of roles) role.append(new Option(label(key), key));
          choices.append(field(row.proxy, role));
          return {role, id:row.id, revision:row.revision, proxy:row.proxy};
        });
        const services = node('div', 'field-grid two');
        const checks = Array.from(profiles, ([id, origin]) => {
          const check = input('checkbox');
          const number = node('strong');
          services.append(node('label', 'check-label', check, node('span', '', number, origin + ' · ' + id.slice(0, 8))));
          return {check, id, number};
        });
        services.addEventListener('change', () => {
          let selected = 0;
          for (const {check, number} of checks) number.textContent = check.checked ? '#' + (++selected) + ' · ' : '';
        });
        const start = input('date'), end = input('date'), limit = input('number'), used = input('number');
        used.value = '0';
        const policyFields = node('div', '', hint('rules'), node('h4', '', label('role')), choices,
          node('h4', '', label('profiles')), services, hint('period'),
          node('div', 'field-grid two', field(label('start'), start), field(label('end'), end),
            field(label('limit'), limit), field(label('used'), used)));
        const hours = input('number');
        hours.required = false;
        hours.min = '1';
        hours.max = '127';
        if (source.value === 'webshare') {
          policyFields.append(field(label('proposalHours'), hours), hint('proposalHint'));
        }
        const results = node('div');
        const message = node('p', 'hint');
        message.setAttribute('role', 'status');
        const addresses = new Map(entries.map(entry => [entry.id, entry.proxy]));
        function review(action) {
          if (![start, end, limit, used, hours].every(control => control.reportValidity())) return;
          const refs = roles => entries.filter(entry => roles.includes(entry.role.value))
            .map(({id, revision}) => ({id, revision}));
          const policy = {schema:'provider-replacement-policy/1', source:source.value,
            static:refs(['fixed','prior']), controls:refs(['control']),
            owned_profiles:checks.filter(({check}) => check.checked).map(({id}) => id),
            period_start:start.value, period_end:end.value, limit:limit.valueAsNumber, prior_used:used.valueAsNumber,
            already_submitted:refs(['prior']).map(entry => entry.id)};
          if (hours.value !== '') policy.proposal_hours = hours.valueAsNumber;
          return submit({action, policy});
        }
        const preview = button('preview', () => review('preview'));
        const follow = button('follow', () => review('follow-up'));
        form.replaceChildren(policyFields, hint('followHint'), preview, follow, message, results);
        let version = 0;
        function invalidate() {
          ++version;
          results.replaceChildren();
          message.textContent = '';
        }
        policyFields.addEventListener('input', invalidate);
        policyFields.addEventListener('change', invalidate);

        async function submit(request) {
          if (!active() || preview.disabled || !form.contains(preview)) return;
          invalidate();
          const ticket = version;
          const online = request.action === 'webshare-preview';
          preview.disabled = follow.disabled = true;
          policyFields.inert = source.disabled = true;
          message.textContent = uiLabel('personal.working');
          try {
            const report = await api('/api/personal/provider-replacement', request, {timeoutMs: online ? 45000 : 30000});
            if (!active() || version !== ticket || !form.contains(preview)) return;
            if (request.action === 'queue-save') return openPanel(queuePanel);
            if (request.action === 'schedule-save') return scheduled();
            message.textContent = report.recorded ? label('saved') : '';
            if (report.recorded?.code) message.textContent += ' ' + label('savedCode', report.recorded);
            if (online) {
              const proxy = addresses.get(request.policy.static[request.item - 1].id);
              const outcome = report.state === 'validated' ? 'validated' : 'declined';
              message.textContent = label(outcome, {proxy, plan:request.plan_id}) +
                (report.cached ? ' ' + label('cached') : '');
              return;
            }
            if (request.action === 'follow-up') {
              return showFollow(results, report, item => addresses.get(request.policy.static[item - 1].id));
            }
            show(report, request.policy, ticket);
          } catch (error) {
            if (active() && version === ticket) message.textContent = label(errorKey(error?.code, online));
          } finally {
            preview.disabled = follow.disabled = policyFields.inert = source.disabled = false;
          }
        }

        function show(report, policy, ticket) {
          const titles = [uiLabel('personal.address'), label('result'), label('failures'), label('times')];
          if (report.proposals) titles.push(label('span'));
          titles.push(label('actions'));
          results.append(node('p', '', label('budget', report)), hint('evidence'));
          // Decimal text preserves Webshare IDs beyond Number.MAX_SAFE_INTEGER.
          const plan = input('text');
          plan.inputMode = 'numeric';
          if (policy.source === 'webshare' && (report.proposals || report.rows.some(row => row.webshare_eligible))) {
            results.append(hint('onlineHint'), field(label('plan'), plan));
          }
          const picks = new Map();
          const save = button('queueSave', () => {
            if (!active() || ticket !== version || !validPlan()) return;
            const order = report.proposals.filter(item => picks.get(item)?.checked);
            return submit({action:'queue-save', selection:{order, plan_id:plan.value, policy, revision:report.revision}});
          });
          save.disabled = true;
          if (report.proposals && policy.source === 'webshare') {
            const minutes = input('number');
            minutes.min = '1';
            minutes.max = '15';
            minutes.value = '5';
            const schedule = button('scheduleSave', () => {
              if (!active() || ticket !== version || !validPlan() || !minutes.reportValidity()) return;
              const interval = minutes.valueAsNumber;
              if (!confirm(label('scheduleConfirm', {plan:plan.value, minutes:interval,
                  hours:report.proposal_hours, end:report.period_end, count:policy.static.length}))) return;
              return submit({action:'schedule-save', policy, plan_id:plan.value, minutes:interval,
                revision:report.revision, confirm:true, dry_run:true});
            });
            results.append(node('div', 'field-grid two', field(label('scheduleMinutes'), minutes), schedule));
          }
          if (report.proposals) {
            // Ranking changes after a decision. Keep item numbers bound to the original policy.
            results.append(node('h4', '', label('proposals', {hours:report.proposal_hours})));
            if (report.proposals.length) {
              results.append(hint('queueHint'), table(titles, node('tbody', '',
                ...report.proposals.map(item => line(report.rows[item - 1])))), save);
            } else {
              results.append(hint('noProposals'));
            }
            const others = report.rows.filter(row => row.state !== 'review');
            if (others.length) results.append(node('h4', '', label('others')), table(titles, node('tbody', '', ...others.map(line))));
          } else {
            results.append(table(titles, node('tbody', '', ...report.rows.map(line))));
          }

          function validPlan() {
            if (validWebshareId(plan.value)) return true;
            message.textContent = label('badPlan');
            plan.focus();
            return false;
          }

          function line(row) {
            const proxy = addresses.get(policy.static[row.item - 1].id);
            const actions = node('td');
            if (row.state === 'review') {
              if (policy.source === 'webshare' && row.webshare_eligible) {
                if (report.proposals) {
                  addPick(actions, row, picks, save);
                }
                actions.append(button('online', () => {
                  if (!active() || ticket !== version || !validPlan()) return;
                  const value = plan.value;
                  const revision = report.revision;
                  if (!confirm(label('approve', {proxy, plan:value, revision}))) return;
                  return submit({action:'webshare-preview', policy, plan_id:value, item:row.item, revision,
                    dry_run:true, confirm:true});
                }));
              }
              for (const decision of ['kept','submitted']) {
                actions.append(button(decision, () => {
                  if (!active() || ticket !== version ||
                      !confirm(label(decision === 'kept' ? 'confirmKept' : 'confirmSubmitted', {proxy}))) return;
                  return submit({action:'record', policy, decision, item:row.item, revision:report.revision, confirm:true});
                }));
              }
            }
            return reviewLine(row, proxy, actions, report.proposals);
          }
        }
      }
    });
  }

  window.pwbProviderReplacement = (toolbar, openPanel) => {
    toolbar.append(button('open', () => openPanel((...args) => panel(...args, openPanel))));
  };
})();
