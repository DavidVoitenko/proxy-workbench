      // Drop expired dates without rebuilding the form or triggering a check.
      function expireUdpHistory() {
        const now = Date.now();
        while (udpHistory.length && udpHistory.at(-1).until <= now) udpHistory.pop().notes.remove();
        if (udpHistory.length) udpHistoryTimer = setTimeout(expireUdpHistory, udpHistory.at(-1).until - now);
      }
      udpHistory.sort((a, b) => b.until - a.until);
      expireUdpHistory();
      all.addEventListener('change', () => {
        selected.clear();
        if (all.checked) for (const id of ids) selected.add(id);
        for (const box of boxes) box.checked = all.checked;
        sync();
      });
      if (profile && !running && items.some(item => siteFor(item)?.exit_history)) {
        const series = node('details'), period = node('select');
        period.append(new Option(uiLabel('personal.weekScore'), '7d'),
          new Option(uiLabel('personal.dayScore'), '24h'));
        const mixed = button('', () => pick('mixed')), only = button('', () => pick('only'));
        const eligible = new Set(checkable);
        let shown;
        function choices() {
          const now = Date.now() / 1000;
          const since = now - (period.value === '24h' ? 1 : 7) * 86400;
          const groups = {mixed:[], only:[]};
          for (const item of items) {
            if (!eligible.has(item.id) || !matches(item)) continue;
            const kind = exitSeries(item, siteFor(item), since, now);
            if (kind) groups[kind].push(item.id);
          }
          mixed.textContent = uiLabel('personal.selectMixed', {count:groups.mixed.length});
          only.textContent = uiLabel('personal.selectV6Only', {count:groups.only.length});
          mixed.disabled = !groups.mixed.length;
          only.disabled = !groups.only.length;
          shown = groups;
        }
        function pick(kind) {
          const expected = shown[kind];
          choices();
          selected.clear();
          if (expected.length !== shown[kind].length || expected.some((id, i) => shown[kind][i] !== id)) {
            status.textContent = uiLabel('batchDesk.changed');
          } else {
            for (const id of expected) selected.add(id);
            status.textContent = '';
          }
          boxes.forEach((box, index) => { box.checked = selected.has(ids[index]); });
          sync();
        }
        period.addEventListener('change', choices);
        series.addEventListener('toggle', choices);
        choices();
        series.append(node('summary', '', uiLabel('personal.exitSeries')),
          hint(uiLabel('personal.exitSeriesHelp')), node('div', 'button-row',
            label(uiLabel('personal.checked'), period), mixed, only));
        filters.append(series);
      }
      const edit = node('div'), count = node('p', 'hint');
      const keep = input('checkbox');
      keep.id = 'personal-keep-check';
      keep.autocomplete = 'off';
      function started(result) {
        if (!result.started) throw new Error();
        observedRunning = true;
        status.textContent = uiLabel('personal.checkingProxies');
        nextProgress(500);
        if (resumeBox) resumeBox.remove();
        renderBusy();
      }
      const check = (chosen, manual = false, remaining = null) => {
        const fields = checkSpec();
        if (!fields) return;
        const url = new URL(target.value);
        if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.hash) {
          status.textContent = uiLabel(errors.invalid_target);
          target.value = '';
          syncChecks();
          return;
        }
        if (echo.checked && url.protocol !== 'https:') {
          status.textContent = uiLabel('personal.exitLookupRequiresAnHttpsEcho');
          return;
        }
        const request = remaining ? {...fields, token:remaining.token, confirm:true} : {ids:chosen, ...fields};
        if (!remaining && fromSubscription) {
          request.expected_accesses = chosen.map(id => [byId.get(id).storage, byId.get(id).revision]);
        }
        if (!remaining && keep.checked) {
          const batch = new Set(chosen);
          const stores = new Set(items.filter(item => batch.has(item.id)).map(item => item.storage));
          if (stores.size !== 1 || !(stores.has('file') || stores.has('system'))) {
            status.textContent = uiLabel('keepCheck.storage');
            return;
          }
          if (!window.confirm(uiLabel('keepCheck.confirmSave', {count:chosen.length}))) return;
          request.keep_remaining = true;
        }
        if (remaining?.retry) {
          if (!window.confirm(uiLabel('resumeOwn.quarantine'))) return;
          request.retry_quarantined = true;
        }
        if (manual && items.some(item => selected.has(item.id) && item.history?.quarantined)) {
          request.retry_quarantined = true;
        }
        run(() => post(remaining ? 'check-resume' : 'check', request), started);
      };
      let resumeBox;
      savedControls(plan => check(null, false, plan));
      if (!running && data.remaining?.pending > 0) {
        const remaining = data.remaining;
        const resume = button(uiLabel('resumeOwn.resume'), () => check(null, false, remaining), 'primary');
        const forget = button(uiLabel('resumeOwn.clear'), () =>
          run(() => post('check-forget', {token:remaining.token}), () => {
            data.remaining = null;
            resumeBox.remove();
          }));
        resumeBox = node('div', 'maint-block', node('strong', '', uiLabel('resumeOwn.pending', remaining)),
          hint(uiLabel('resumeOwn.help')));
        if (remaining.retry_at) {
          const time = new Date(remaining.retry_at * 1000).toLocaleString(lang);
          resumeBox.append(hint(uiLabel('resumeOwn.wait', {time})));
        }
        const actions = node('div', 'button-row', resume);
        if (remaining.save_storage) {
          const storage = remaining.save_storage === 'file' ? fileTitle() : systemTitle();
          actions.append(button(uiLabel('keepCheck.saveNow'), () => {
            if (!window.confirm(uiLabel('keepCheck.confirmNow', {storage, pending:remaining.pending}))) return;
            run(async () => {
              const plan = await post('check-save', {token:remaining.token, confirm:true});
              if (data.profiles?.length) return post(networks ? 'network-inventory' : 'list', {});
              return {...data, remaining:null, saved_checks:[...(data.saved_checks || []), plan]};
            }, latest => {
              render(latest);
              status.textContent = uiLabel('keepCheck.savedNow');
            });
          }));
        }
        actions.append(forget);
        resumeBox.append(actions);
        area.append(resumeBox);
      }
      const checkAll = button(uiLabel('personal.checkAllNow'), () => check(checkable));
      const checkChosen = button(uiLabel('personal.checkSelected'),
        () => check(checkable.filter(id => selected.has(id)), true), 'primary');
      const byId = new Map(items.map(item => [item.id, item]));
      batchReview = selectionReview();
      function selectionReview() {
        const text = selectionLabel;
        const mode = node('select'), age = input('number'), report = node('div');
        mode.add(new Option(text('due'), 'due'));
        mode.add(new Option(text('new'), 'new'));
        Object.assign(age, {min:'15', max:'10080', step:'1', value:'1440', required:true});
        const ageBox = label(text('age'), age);
        const feedback = hint('');
        feedback.setAttribute('role', 'status');
        const scope = () => {
          const ids = [...selected];
          const expected_accesses = ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
          return {ids, storage:expected_accesses[0][0], expected_accesses};
        };
        const saveList = button(text('save'), () => {
          if (saveList.disabled) return;
          const chosen = scope();
          const previous = data.check_lists?.find(row => row.storage === chosen.storage);
          const title = storeName(chosen.storage) + ' · ' + uiLabel('personal.selected') + ' ' + selected.size;
          if (!confirm(title + '\n' + (previous ? text('replace') : text('save') + '?'))) return;
          run(() => post('check-selection', {...chosen, action:'save', token:previous?.token || '', confirm:true}),
            result => {
              data.check_lists = result.check_lists;
              showLists();
              feedback.textContent = title + ' ✓';
            }, feedback);
        });
        const preview = button(text('preview'), () => {
          report.replaceChildren();
          if (preview.disabled || (mode.value === 'due' && !age.reportValidity())) return;
          const spec = checkSpec();
          if (!spec) return;
          const chosen = scope();
          if (keep.checked && chosen.storage === 'session') {
            feedback.textContent = uiLabel('keepCheck.storage');
            return;
          }
          const body = {...chosen, spec, age_min:mode.value === 'due' ? Number(age.value) : null,
            keep_remaining:keep.checked};
          run(() => post('check-selection', {...body, action:'preview'}), result => {
            const reasons = {active:'personal.stopThePrivateGatewayFirst', limit:'personal.budgetExceeded',
              blocked:'trial.denied', quarantine:'personal.quarantined', future:'selectOwn.future',
              checked:'selectOwn.checked', recent:'selectOwn.recent', interval:'personal.waitForCheck',
              incomplete:'family.truncated'};
            const lines = node('ul');
            const positions = new Map(ids.map((id, index) => [id, index + 1]));
            for (const [i, row] of result.rows.entries()) {
              const id = body.ids[i];
              const reason = row.skipped ? uiLabel(reasons[row.skipped] || statuses[row.skipped]) : text('ready');
              const when = row.checked_at === null ? '' : ' · ' + new Date(row.checked_at * 1000).toLocaleString(lang);
              lines.append(node('li', '', uiLabel('family.rows') + ' ' + positions.get(id) + ' · ',
                node('code', '', byId.get(id).proxy), ' · ' + reason + when));
            }
            const summary = text('counts', {count:result.count, skipped:result.rows.length - result.count});
            const start = button(text('start'), () => {
              if (!result.token || !report.contains(start)) return;
              const current = checkSpec();
              if (!current || JSON.stringify(current) !== JSON.stringify(spec) ||
                  keep.checked !== body.keep_remaining || (mode.value === 'due' ? Number(age.value) : null) !== body.age_min ||
                  JSON.stringify([...selected]) !== JSON.stringify(body.ids)) {
                report.replaceChildren();
                feedback.textContent = uiLabel('resumeOwn.profile');
                return;
              }
              const prompt = [spec.target, summary, storeName(body.storage), warning()];
              if (body.keep_remaining) prompt.push(uiLabel('keepCheck.confirmSave', {count:result.count}));
              if (!confirm(prompt.join('\n'))) return;
              start.disabled = true;
              run(() => post('check-selection', {...body, action:'start', token:result.token, confirm:true}),
                started, feedback);
            }, 'primary');
            start.disabled = !result.token || !result.count;
            report.replaceChildren(node('div', 'button-row', node('strong', '', summary), start),
              node('div', 'table-wrap', lines));
          }, feedback);
        });
        const box = node('details', 'advanced-accordion', node('summary', '', text('title')),
          hint(text('help')), node('div', 'button-row', saveList, label(text('filter'), mode), ageBox, preview),
          feedback, report);
        box.id = 'personal-check-selection';
        function reset() {
          report.replaceChildren();
          feedback.textContent = '';
          ageBox.hidden = mode.value === 'new';
          const stores = new Set([...selected].map(id => byId.get(id).storage));
          saveList.disabled = stores.size !== 1 || selected.size > 1000;
          preview.disabled = saveList.disabled || !!referenceIssue();
          box.inert = !!running;
        }
        mode.onchange = keep.onchange = age.oninput = reset;
        // These fields are reused by the next render. Replace handlers instead
        // of retaining previous selections or reports in event closures.
        interval.oninput = pinAddress.oninput = textURL.oninput = jsURL.oninput = owner.oninput = reset;
        return {box, reset};
      }
      const controls = profileControls(data);
      // These controls survive a polling refresh. Release them when the worker finishes.
      for (const control of [target, echo, expected, contains, interval, hardLimit]) control.disabled = !!running;
      referenceRow.inert = !!running;
      syncChecks = () => {
        syncSaved();
        batchReview.reset();
        const issue = referenceIssue();
        file.disabled = running || !target.value || paired.checked;
        referenceRow.hidden = fileNotice.hidden = !reference;
        notice.textContent = fileNotice.textContent = !reference ? '' : issue ? uiLabel(issue) :
          uiLabel('personal.referenceReady') + ' · SHA-256 ' + reference.data.sha256.slice(0,16) + '…';
        controls.save.disabled = running || !!issue;
        checkAll.disabled = running || !!issue || !checkable.length;
        checkChosen.disabled = running || !!issue || !checkable.some(id => selected.has(id));
      };
      const save = (action, fields) => run(() => {
        const ids = [...selected];
        const body = {ids, ...fields};
        if (['rotate','delete','update'].includes(action)) {
          body.expected_accesses = ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
        }
        return post(action, body);
      }, result => {
        render(result);
        if (['rotate','delete','update'].includes(action)) document.dispatchEvent(new Event('pwb:personal-change'));
      });
      const saver = input('checkbox'), domains = node('textarea');
      domains.rows = 3;
      domains.autocomplete = 'off';
      domains.spellcheck = false;
      domains.maxLength = 25600;
      const media = node('div', '', hint(uiLabel('media.explain')), label(uiLabel('media.domains'), domains),
        hint(uiLabel('media.format')));
      media.hidden = true;
      saver.onchange = () => {
        media.hidden = !saver.checked;
        if (!saver.checked) domains.value = '';
      };
      const useCache = input('checkbox'), origins = node('textarea');
      origins.rows = 2;
      origins.maxLength = 2200;
      origins.spellcheck = false;
      origins.autocomplete = 'off';
      const cacheOptions = node('div', '', label(uiLabel('assetCache.origins'), origins),
        hint(uiLabel('assetCache.format')), hint(uiLabel('assetCache.note')));
      cacheOptions.hidden = true;
      useCache.onchange = () => {
        cacheOptions.hidden = !useCache.checked;
        if (!useCache.checked) origins.value = '';
      };
      const listInfo = node('div'), applyList = input('checkbox');
      let reviewed = '';
      const review = button(uiLabel('blocklist.review'), () => {
        // Keep the user's choice if a review fails. A new snapshot is
        // confirmed explicitly with its fingerprint at connection time.
        reviewed = '';
        listInfo.replaceChildren();
        if (applyList.checked) listInfo.append(label(uiLabel('blocklist.use'), applyList));
        run(() => post('blocklist-review', {}), data => {
          if (data?.state !== 'ready' || !/^[a-f0-9]{64}$/.test(data.digest) ||
              !Number.isSafeInteger(data.blocked) || data.blocked < 0 ||
              !Number.isSafeInteger(data.exceptions) || data.exceptions < 0) {
            status.textContent = uiLabel(data?.state === 'disabled' ? 'blocklist.disabled' : 'blocklist.failed');
            return;
          }
          reviewed = data.digest;
          listInfo.replaceChildren(node('div', 'imp-counters', counter(uiLabel('blocklist.rules'), data.blocked),
            counter(uiLabel('blocklist.exceptions'), data.exceptions)),
            node('code', '', 'SHA-256 · ' + reviewed.slice(0, 16)), hint(uiLabel('blocklist.scope')),
            label(uiLabel('blocklist.use'), applyList));
        });
      });
      const metered = input('checkbox'), grant = node('select');
      grant.setAttribute('aria-label', uiLabel('personal.grantSelect'));
      const grantBox = node('div', 'button-row', label(uiLabel('personal.grantSelect'), grant),
        hint(uiLabel('personal.grantScope')));
      grantBox.hidden = true;
      const udpPanel = node('details', 'advanced-accordion', node('summary', '', uiLabel('personalUdp.title')));
      udpPanel.id = 'personal-udp';
      const destination = input('text'), seconds = input('number'), udpOwner = input('checkbox');
      destination.required = seconds.required = true;
      destination.maxLength = 21;
      destination.pattern = '(?:[0-9]{1,3}\\.){3}[0-9]{1,3}:[1-9][0-9]{3,4}';
      Object.assign(seconds, {min:'1', max:'900', step:'1', value:'120'});
      const startUdp = button(uiLabel('personalUdp.start'), () => {
        const item = byId.get(eligibleId);
        if (!item || startUdp.disabled || !udpOwner.checked ||
            !destination.reportValidity() || !seconds.reportValidity()) return;
        const target = destination.value;
        if (!confirm(uiLabel('personalUdp.confirm', {proxy:item.proxy, target, seconds:seconds.value}))) return;
        udpOwner.checked = false;
        updateMeter();
        run(async () => {
          status.textContent = uiLabel('personalUdp.pending');
          try {
            return await post('connect-udp', {ids:[item.id], expected_accesses:[[item.storage, item.revision]],
              confirm:true, confirm_udp:true, udp_target:target, seconds:Number(seconds.value)});
          } catch (error) {
            if (error?.code === 'udp_unavailable' && active()) {
              const latest = await post(networks ? 'network-inventory' : 'list', {});
              if (active()) render(latest);
            }
            throw error;
          }
        }, render);
      });
      if (data.udp_probe_ready) {
        udpPanel.append(hint(uiLabel('personalUdp.help')), node('code', '', 'python -m proxy_workbench.vpn_udp --serve-once'),
          node('div', 'field-grid two', label(uiLabel('personalUdp.target'), destination),
            label(uiLabel('personalUdp.seconds'), seconds)), label(uiLabel('personalUdp.owner'), udpOwner), startUdp);
      } else udpPanel.append(hint(uiLabel('personalUdp.setup')));
