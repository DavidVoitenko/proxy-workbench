    let reference = null, syncChecks;
    function setReference(data = null, message = '') {
      reference = data || message ? {url:target.value, data, message} : null;
      syncChecks();
    }
    function referenceIssue() {
      if (!reference) return '';
      if (reference.url !== target.value) return 'personal.referenceReset';
      if (reference.message) return reference.message;
      return echo.checked || (expected.value && Number(expected.value) !== 200) ? 'personal.referenceRule' : '';
    }
    const savedNotice = hint('');
    savedNotice.setAttribute('role', 'status');
    const automatic = hint('');
    const chooseReference = button(uiLabel('integrityNow.choose'), () => file.click());
    const integrityControls = node('div', 'button-row', automatic, chooseReference);
    const inspectSaved = button(uiLabel('personal.referenceDefaultRefresh'), () => savedAction('status'));
    const saveDefault = button(uiLabel('personal.referenceDefaultSave'), () => savedAction('save'));
    const removeDefault = button(uiLabel('personal.referenceDefaultRemove'), () => savedAction('remove'));
    const savedControls = node('div', 'button-row', inspectSaved, saveDefault, removeDefault);
    let savedURL = '', savedState = null, savedBusy = false, savedRequest = 0;
    function savedEligible() {
      // Never send a query, fragment, userinfo, local filename or file bytes for a lookup.
      return target.value.length <= 2048 &&
        /^https?:\/\/[a-z\d.-]+(?::\d+)?(?:\/[a-z\d._~-]+)+$/i.test(target.value) &&
        !/\/\.{1,2}(?:\/|$)/.test(target.value) &&
        !/\/\.well-known\/proxy-workbench\/v1\/check\.(txt|js)$/.test(target.value);
    }
    function syncSaved() {
      if (savedURL !== target.value) {
        savedRequest++;
        savedURL = target.value;
        savedState = null;
        savedBusy = false;
        savedNotice.textContent = '';
      }
      const blocked = target.disabled || savedBusy || !savedEligible();
      inspectSaved.disabled = blocked;
      saveDefault.disabled = blocked || !savedState || !reference?.data || !!referenceIssue();
      removeDefault.disabled = blocked || !savedState?.configured;
      savedNotice.hidden = !savedNotice.textContent;
      const fixture = /^https?:\/\/[^/?#@]+\/\.well-known\/proxy-workbench\/v1\/check\.(txt|js)$/.test(target.value);
      const ordinary = !echo.checked && (!expected.value || Number(expected.value) === 200);
      const eligible = ordinary && !contains.value.trim();
      const configured = fixture || savedState?.configured;
      automatic.textContent = reference ? '' : configured ? uiLabel(eligible ?
        'integrityNow.active' : 'integrityNow.inactive') : uiLabel('integrityNow.help');
      chooseReference.hidden = !ordinary || !!reference;
      chooseReference.disabled = target.disabled;
      syncPair(ordinary);
      pairControls.inert = target.disabled;
      paired.disabled = !!reference || pinIPv6.checked;
      pinFields.hidden = !pinIPv6.checked;
      pinIPv6.disabled = target.disabled || (paired.checked && !pinnedPair?.default_token);
      pinAddress.disabled = target.disabled || !pinIPv6.checked;
      integrityControls.hidden = paired.checked || !target.value || !!reference || (!ordinary && !configured);
    }
    async function savedAction(action) {
      syncSaved();
      if (!active() || savedBusy || target.disabled || !savedEligible()) return;
      const url = target.value;
      const body = {action, target:url};
      if (action !== 'status') {
        const saving = action === 'save';
        if (!savedState || (saving ? saveDefault.disabled : removeDefault.disabled)) return;
        const question = saving ? 'personal.referenceDefaultConfirm' : 'personal.referenceDefaultDelete';
        if (!confirm(uiLabel(question) + '\n\n' + url)) return;
        Object.assign(body, {revision:savedState.revision, binding:savedState.binding, confirm:true});
        if (saving) body.reference = {sha256:reference.data.sha256, bytes:reference.data.bytes};
      }
      const request = ++savedRequest;
      const current = () => active() && request === savedRequest && target.value === url;
      savedBusy = true;
      savedNotice.textContent = uiLabel('personal.working');
      syncSaved();
      try {
        const result = await post('reference-store', body);
        if (!current()) return;
        if (typeof result?.configured !== 'boolean' || !Number.isSafeInteger(result.revision) ||
            result.revision < 0 || !/^[a-f0-9]{64}$/.test(result.binding)) throw new Error();
        savedState = result;
        savedNotice.textContent = uiLabel(result.configured ?
          'personal.referenceDefaultPresent' : 'personal.referenceDefaultAbsent');
        if (action !== 'status') savedNotice.textContent += ' ✓';
      } catch (error) {
        if (!current()) return;
        savedState = null;
        savedNotice.textContent = uiLabel(error?.code === 'revision_changed' ?
          'personal.referenceDefaultStale' : 'personal.referenceDefaultError');
      } finally {
        if (current()) {
          savedBusy = false;
          syncSaved();
        }
      }
    }
    paired.addEventListener('change', () => {
      skipDefault = true;
      if (pinnedPair?.default_token) setPair();
      pinnedPair = null;
      syncChecks();
    });
    for (const field of [textURL, jsURL, owner]) field.addEventListener('input', () => {
      pinnedPair = null;
    });
    target.addEventListener('change', () => {
      // Blur can fire between mouse down and up. A new hint must not move the pressed control.
      const version = savedRequest;
      function lookup() {
        if (!active() || version !== savedRequest) return;
        if (area.matches(':active')) requestAnimationFrame(lookup);
        else savedAction('status');
      }
      lookup();
    });
    target.addEventListener('input', () => {
      pinAddress.value = '';
      skipDefault = false;
      if (reference && reference.url !== target.value) setReference(null, 'personal.referenceReset');
      else syncChecks();
    });
    expected.addEventListener('input', () => syncChecks());
    contains.addEventListener('input', () => syncChecks());
    echo.addEventListener('change', () => syncChecks());
    file.addEventListener('change', async () => {
      const chosen = file.files[0];
      file.value = '';
      if (!chosen) return;
      if (!target.value) return setReference(null, 'personal.referenceRule');
      if (!chosen.size || chosen.size > 131072) return setReference(null, 'personal.referenceError');
      // Replacing a file, changing the URL or loading a profile invalidates even a pending read.
      setReference(null, 'personal.working');
      const pending = reference;
      try {
        const bytes = await chosen.arrayBuffer();
        if (bytes.byteLength !== chosen.size) throw new Error();
        const digest = await crypto.subtle.digest('SHA-256', bytes);
        if (!active() || pending !== reference) return;
        if (target.value !== pending.url) return setReference(null, 'personal.referenceReset');
        const sha256 = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
        setReference({sha256, bytes:bytes.byteLength});
        if (!savedState && !savedBusy) savedAction('status');
      } catch {
        if (active() && pending === reference) setReference(null, 'personal.referenceError');
      }
    });
    function checkSpec() {
      if (referenceIssue() || !target.reportValidity() || !expected.reportValidity() || !interval.reportValidity()) return null;
      const request = {target:target.value};
      if (pinIPv6.checked) {
        const address = pinAddress.value.trim();
        try {
          const url = new URL(request.target);
          if (paired.checked || url.protocol !== 'https:' || url.username || url.password || url.hash ||
              !/^[a-z0-9.-]+\.[a-z][a-z0-9-]*$/i.test(url.hostname) ||
              !/^[23][a-f0-9]{3}:[a-f0-9:]+$/i.test(address)) throw new Error();
          new URL('https://[' + address + ']/');
        } catch {
          status.textContent = uiLabel('personal.pinInvalid');
          return null;
        }
        if (!confirm([uiLabel('personal.pinConfirm'), request.target, address].join('\n'))) return null;
        request.ipv6_pin = {address, confirm_owned:{target:request.target, address}};
      }
      if (paired.checked) {
        request.reference_pair = pairSpec();
        if (!request.reference_pair) return null;
      }
      if (reference) request.reference = reference.data;
      if (echo.checked) request.exit_lookup = true;
      if (forgery.checked) request.check_certificates = true;
      if (expected.value) request.expected_status = Number(expected.value);
      if (contains.value.trim()) request.contains = contains.value.trim();
      if (interval.value) request.interval_min = Number(interval.value);
      return request;
    }

    function siteFiles() {
      const paths = node('div', 'button-row');
      const download = button(uiLabel('personal.siteFiles'), async () => {
        let origin;
        try {
          const url = new URL(target.value);
          if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) throw new Error();
          origin = url.origin;
        } catch {
          status.textContent = uiLabel(errors.invalid_target);
          return;
        }
        paths.replaceChildren();
        download.disabled = true;
        try {
          const data = await post('integrity-site', {origin});
          if (!active() || !download.isConnected) return;
          if (!Array.isArray(data.paths) || data.paths.length !== 2 ||
              !data.paths.every(path => /^\/\.well-known\/proxy-workbench\/v1\/check\.(txt|js)$/.test(path)) ||
              typeof data.archive !== 'string' || data.archive.length > 16384) throw new Error();
          const bytes = Uint8Array.from(atob(data.archive), c => c.charCodeAt(0));
          await saveAsFallback(new Blob([bytes], {type:'application/zip'}), 'workbench-integrity.zip');
          if (!active() || !download.isConnected) return;
          for (const path of data.paths) {
            const url = origin + path;
            paths.append(button(url, () => {
              if (target.disabled) return;
              target.value = url;
              pinAddress.value = '';
              expected.value = '200';
              contains.value = '';
              echo.checked = false;
              setPair();
              setReference();
              target.focus();
            }));
          }
          status.textContent = '';
        } catch {
          if (active()) status.textContent = uiLabel('personal.actionFailedCheckTheInputAnd');
        } finally { download.disabled = false; }
      });
      return node('div', '', download, hint(uiLabel('personal.siteFilesHelp')), paths);
    }

    function profileRow(entry, onLoad) {
      return node('div', 'button-row', node('b', '', entry.name), node('code', '', entry.id.slice(0,8)),
        node('span', 'hint', storeName(entry.storage)), button(uiLabel('personal.profileUse'), onLoad));
    }

    function profileControls(data) {
      pairDefaults = (data.profiles || []).filter(p => p.pair_default);
      const box = node('details', 'advanced-accordion', node('summary', '', uiLabel('personal.overview')));
      const storage = node('select');
      storage.append(new Option(sessionTitle(), 'session'));
      storage.value = 'session';
      if (data.file_unlocked) storage.append(new Option(fileTitle(), 'file'));
      if (scheduleScope && !originals('session').length) storage.value = 'file';
      const save = button(uiLabel('personal.profileSave'), () => {
        if (!name.reportValidity()) return;
        const fields = checkSpec();
        if (!fields) return;
        run(() => post('profile-save', {...fields, name:name.value, storage:storage.value}), result => {
          render(result);
          status.textContent = uiLabel('personal.profileSave') + ' ✓';
        });
      });
      box.append(node('div', 'field-grid', label(uiLabel('personal.targetStatus'), expected),
        label(uiLabel('personal.targetRule'), contains), label(uiLabel('personal.targetMinInterval'), interval)),
        siteFiles(), label(uiLabel('personal.referenceFile'), file), fileNotice, hint(uiLabel('personal.referenceHelp')),
        hint(uiLabel('personal.referenceRule')), savedControls, hint(uiLabel('personal.profileHelp')),
        node('div', 'field-grid', label(uiLabel('personal.profileName'), name),
          label(uiLabel('personal.passwordStorage'), storage)), save);
      function load(entry) {
        const spec = entry.spec;
        name.value = entry.name;
        storage.value = entry.storage;
        target.value = spec.target;
        pinIPv6.checked = !!spec.ipv6_pin;
        pinAddress.value = spec.ipv6_pin?.address || '';
        echo.checked = !!spec.exit_lookup;
        forgery.checked = !!spec.check_certificates;
        interval.value = spec.interval_min || '';
        expected.value = spec.expected_status || '';
        contains.value = spec.contains || '';
        skipDefault = true;
        setPair(spec.reference_pair);
        setReference(spec.reference);
        savedAction('status');
        target.focus();
      }
      for (const entry of data.profiles || []) {
        const remove = button(uiLabel('personal.delete'), () => {
          if (!confirm(uiLabel('personal.profileDelete'))) return;
          run(() => post('profile-delete', {id:entry.id, storage:entry.storage, confirm:true}), render);
        });
        const row = profileRow(entry, () => load(entry));
        row.append(remove);
        box.append(row);
        const pair = entry.spec.reference_pair;
        if (pair) {
          const origin = new URL(entry.spec.target).origin;
          const token = entry.pair_default;
          const title = uiLabel(token ? 'integrityNow.defaultRemove' : 'integrityNow.defaultSave');
          const changeDefault = button(title, () => {
            const details = [title, entry.name, storeName(entry.storage), origin, ...['text', 'js'].map(kind =>
              pair[kind] + '\nSHA-256 ' + pair.references[kind].sha256)];
            if (!token) details.push('HTTP 200 · ' + uiLabel('integrityNow.defaultConfirm'));
            if (!confirm(details.join('\n\n'))) return;
            const body = {id:entry.id, storage:entry.storage, confirm:true, action:token ? 'remove' : 'save'};
            if (token) body.token = token;
            run(() => post('pair-default', body), result => {
              render(result);
              status.textContent = title + ' ✓';
            });
          });
          changeDefault.disabled = !token && pairDefaults.some(p => new URL(p.spec.target).origin === origin);
          row.append(changeDefault);
          if (token && !entry.pair_active) box.append(hint(uiLabel('integrityNow.defaultPaused')));
        }
      }
      box.inert = !!data.running;
      return {box, save, storage, load};
    }
    target.required = true;
    target.placeholder = 'https://example.org/';
    let pendingFamily;
    const refresh = () => run(async () => {
      const data = await post(networks ? 'network-inventory' : 'list', {});
      if (pendingFamily && !data.running) {
        const {selection, id, values, previous} = pendingFamily;
        pendingFamily = null;
        try {
          const history = await post('family-history', selection);
          const report = history.runs.find(entry => entry.run === id);
          if (report?.site_echo) Object.assign(report, {values, previous});
          data.familyResult = {selection, report};
        } catch {
          data.familyResult = {selection, stale:true};
        }
      }
      return data;
    }, render);
    // While a run is in progress, avoid rereading and rebuilding all private histories.
    // Keep Stop usable during a poll. Ignore any late response after leaving this panel.
    let pollVersion = 0;
    function nextProgress(delay) {
      clearTimeout(timer);
      const version = ++pollVersion;
      timer = setTimeout(async () => {
        if (!active() || version !== pollVersion) return;
        try {
          const state = await post('check-progress', {});
          if (!active() || version !== pollVersion) return;
          if (!state.running) {
            if (area.inert) nextProgress(500);
            else refresh();
            return;
          }
          const p = state.progress;
          status.textContent = uiLabel('resumeOwn.live', {done:p.checked, total:p.total, skipped:p.skipped});
          nextProgress(1500);
        } catch {
          if (!active() || version !== pollVersion) return;
          status.textContent = t('error.network');
          nextProgress(5000);
        }
      }, delay);
    }
    const stop = button(uiLabel('personal.stopCheck'), () => {
      clearTimeout(timer);
      ++pollVersion;
      run(() => post('stop', {}), () => {}).finally(() => { if (active()) nextProgress(500); });
    });
    let restoredInterval;
    function schedules(data, restore, editProfile) {
      const box = node('details', 'advanced-accordion', node('summary', '', t('sched.title')));
      const minutes = input('number'), plans = node('div');
      const createButtons = new Map();
      minutes.min = '15';
      minutes.max = '10080';
      minutes.step = '1';
      minutes.value = String(restoredInterval || (scheduleScope ? 15 : 60));
      box.open = !!restoredInterval || !!scheduleScope;
      restoredInterval = null;
      function clearReview(message) {
        for (const control of createButtons.values()) control.hidden = true;
        plans.replaceChildren(hint(message));
      }
      const scoped = async payload => {
        try {
          return await post('vpn-preview', {...scheduleScope, ...payload});
        } catch (error) {
          if (['not_active', 'preview_expired', 'unknown_grant', 'check_selection_changed'].includes(error?.code)) {
            clearReview(uiLabel('vpn.exitsChanged'));
            throw Object.assign(new Error(), {code:'check_selection_changed'});
          }
          throw error;
        }
      };
      const load = async () => {
        if (!scheduleScope) return post('schedule', {action:'list', saved:true});
        return scoped({action:'exit-schedule-review'});
      };
      let stopping = false;
      const change = (body, entry) => run(async () => {
        if (scheduleScope && entry) {
          const plan = body.saved ? {saved:body.saved} :
            {storage:body.storage, profile_id:body.profile_id, interval_min:body.interval_min};
          if (body.device_only) plan.device_only = true;
          await scoped({action:'exit-schedule-start',
            plan, spec:entry.spec, confirm:true});
        } else await post('schedule', body);
        if (scheduleScope) {
          // A successful write stands even if the following review is busy.
          // Retire its controls before asking for a fresh, authorized selection.
          const removed = body.action === 'delete';
          clearReview(removed ? t('sched.removed') : t('sched.title') + ' ✓');
          // Removing an in-flight plan signals Stop. The worker can still be
          // winding down, during which a device review must refuse admission.
          if (removed && (await post('check-progress', {})).running) {
            stopping = true;
            return null;
          }
        }
        return load();
      }, result => {
        if (stopping) nextProgress(500);
        else show(result);
      });
      const scopeNote = scheduleScope && uiLabel('vpn.watchScope', {device:scheduleScope.id.slice(-8)});
      function describe(entry, temporary) {
        return scheduleScope ? [temporary ? uiLabel('vpn.timerTitle') : scopeNote, ...originals(entry.storage).map(key =>
          key.id.slice(-10) + ' · r' + key.revision)] : [];
      }
      const timerNote = until => uiLabel('vpn.timerNote', {until: new Date(until * 1000).toLocaleString(lang)});
      const review = (entry, count, period, temporary = false) => {
        const {target, reference_pair:pair, ipv6_pin:pin} = entry.spec;
        return [entry.name + ' · ' + storeName(entry.storage), target,
          ...(pair ? [pair.text, pair.js, uiLabel('integrityNow.pairHelp')] : []),
          ...(pin ? [pin.address, uiLabel('personal.pinConfirm')] : []),
          uiLabel('personal.selected') + ' ' + count, t('sched.interval') + ' ' + period,
          ...(temporary ? [scheduleScope.id.slice(-8), timerNote(scheduleScope.expires_at)] :
            [entry.storage === 'file' ? uiLabel('scheduleOwn.remember') : sessionTitle()]),
          ...describe(entry, temporary)];
      };
      function savedPlans(rows) {
        if (!rows.length) return;
        plans.append(node('h3', '', uiLabel('scheduleOwn.saved')));
        const items = new Map(data.items.map(item => [item.id, item]));
        for (const plan of rows) {
          const entry = data.profiles.find(p => p.storage === 'file' && p.id === plan.profile_id);
          const title = [entry?.name || fileTitle(), plan.count ? uiLabel('personal.selected') + ' ' + plan.count : '',
            plan.interval_min ? t('sched.interval') + ' ' + plan.interval_min : ''].filter(Boolean).join(' · ');
          const forget = button(uiLabel('keepCheck.forget'), () => {
            if (confirm(title + '\n' + uiLabel('scheduleOwn.remove')))
              change({action:'delete', saved:plan.token, confirm:true});
          });
          const actions = node('div', 'button-row');
          plans.append(node('strong', '', title));
          if (!entry || plan.reason || !plan.ids?.length || plan.ids.some((id, i) => {
            const item = items.get(id);
            return item?.storage !== 'file' || item.revision !== plan.revisions[i];
          })) {
            const issue = plan.reason === 'profile_changed' ? 'resumeOwn.profile' :
              Object.hasOwn(statuses, plan.reason) ? statuses[plan.reason] : 'resumeOwn.stale';
            plans.append(hint(uiLabel(issue)));
          } else {
            const details = review(entry, plan.count, plan.interval_min);
            const info = [entry.spec.target];
            if (plan.pending) {
              info.push(t('progress.remaining', {count:fmt(plan.pending)}),
                uiLabel('personal.checked') + ' ' + plan.last.checked, uiLabel('personal.working2') + ' ' + plan.last.passed);
            }
            if (plan.backoff_until) info.push(uiLabel('scheduleOwn.wait', {
              time:new Date(plan.backoff_until * 1000).toLocaleString(lang)}));
            if (plan.restricted) info.push(uiLabel('scheduleOwn.network'));
            plans.append(hint(info.join(' · ')));
            const selection = node('details', '', node('summary', '', uiLabel('personal.selected') + ' ' + plan.count));
            const list = node('ol');
            for (const id of plan.ids) list.append(node('li', '', items.get(id).proxy + ' · ' + id.slice(-8)));
            selection.append(list);
            plans.append(selection);
            const select = button(selectionLabel('restore'), () => {
              if (!confirm(title + '\n' + selectionLabel('reset'))) return;
              run(load, result => {
                const current = result.saved.find(p => p.token === plan.token);
                if (!current?.ids || current.reason) {
                  show(result);
                  status.textContent = uiLabel('resumeOwn.stale');
                  return;
                }
                restoredInterval = current.interval_min;
                restore(current.ids);
              });
            });
            const resume = button(t('sched.resume'), () => {
              if (confirm([t('sched.resume') + '?', ...details, ...info.slice(1)].join('\n')))
                change({action:'create', saved:plan.token, confirm:true}, entry);
            }, 'primary');
            if (!scheduleScope) actions.append(select);
            actions.append(resume);
          }
          if (!scheduleScope) actions.append(forget);
          plans.append(actions);
        }
      }
      const show = result => {
        plans.replaceChildren();
        if (!result.plans.length && !result.saved.length) plans.append(hint(t('sched.empty')));
        for (const plan of result.plans) {
          const entry = data.profiles.find(p => p.storage === plan.storage && p.id === plan.profile_id);
          const next = Math.max(plan.next_at || 0, plan.backoff_until || 0);
          const when = plan.state === 'paused' ? t('sched.paused') : plan.running ? uiLabel('personal.working') : next ?
            new Date(next * 1000).toLocaleString(lang) : t('sched.noNext');
          const remove = button(t('sched.remove'), () => {
            if (plan.device_until || plan.storage !== 'file' || plan.reason === 'vault_locked' ||
                confirm(uiLabel('scheduleOwn.remove')))
              change({action:'delete', id:plan.id});
          });
          const planTitle = entry ? entry.name + (scheduleScope ? ' · ' + plan.id : '') : plan.id;
          plans.append(node('div', 'button-row', node('b', '', planTitle),
            node('span', '', uiLabel('personal.selected') + ' ' + plan.count + ' · ' + t('pool.nextAttempt') + ' ' + when),
            ...(!scheduleScope || plan.exact ? [remove] : [])));
          if (plan.device_until) plans.append(hint(timerNote(plan.device_until)));
          if (plan.pending > 0) plans.append(hint(t('progress.remaining', {count:fmt(plan.pending)})));
          if (plan.network_paused) plans.append(hint(uiLabel('scheduleOwn.network')));
          const last = plan.last;
          if (last?.at) {
            const details = [t('sched.last') + ' ' + new Date(last.at * 1000).toLocaleString(lang)];
            if (Number.isInteger(last.checked)) {
              details.push(uiLabel('personal.checked') + ' ' + last.checked,
                uiLabel('personal.working2') + ' ' + last.passed,
                uiLabel('personal.errors') + ' ' + last.failed, t('sched.skipped') + ' ' + last.skipped);
            }
            plans.append(hint(details.join(' · ')));
          }
          const reason = plan.reason || last?.error || last?.outcome;
          if (reason) {
            const message = Object.hasOwn(statuses, reason) ? uiLabel(statuses[reason]) :
              Object.hasOwn(errors, reason) ? uiLabel(errors[reason]) :
              ['profile_changed', 'revision_changed', 'selection_changed'].includes(reason) ?
                t('pickedList.stale') : uiLabel('personal.unavailable');
            plans.append(hint(t('sched.reason') + ' · ' + message));
          }
        }
        savedPlans(result.saved);
        if (scheduleScope) {
          for (const [profile, control] of createButtons) {
            control.hidden = result.plans.some(p => p.exact && p.profile_id === profile.id && p.storage === profile.storage) ||
              (profile.storage === 'file' && result.saved.some(p => p.profile_id === profile.id));
          }
        }
      };
      box.addEventListener('toggle', () => {
        if (scheduleScope && (data.running || stopping)) return;
        if (box.open) run(load, show);
        else plans.replaceChildren();
      });
      if (scheduleScope) {
        box.append(node('strong', '', scopeNote), hint(uiLabel('vpn.watchNote')));
        for (const store of ['session', 'file']) {
          const rows = originals(store);
          if (!rows.length) continue;
          box.append(node('div', 'button-row', node('b', '', storeName(store)),
            hint(rows.map(key => key.id.slice(-10) + ' · r' + key.revision).join(', ')),
            button(uiLabel('personal.profileSave'), () => editProfile(store))));
        }
      }
      box.append(hint((data.file_unlocked ? uiLabel('scheduleOwn.remember') : sessionTitle()) + ' · ' + t('sched.interval') + ' 15–10080'),
        label(t('sched.interval'), minutes), plans);
      for (const profile of data.profiles) {
        if (scheduleScope && !originals(profile.storage).length) continue;
        const title = profile.name + ' · ' + (profile.storage === 'file' ? fileTitle() : sessionTitle()) +
          (scheduleScope ? ' · ' + profile.spec.target + ' · ' + t('sched.interval') + ' ≥ ' +
            Math.max(profile.spec.interval_min || 0, 15) : '');
        const schedule = button(t('sched.create'), () => {
          const period = Number(minutes.value);
          const ids = scheduleScope ? originals(profile.storage).map(key => key.id) : [...selected];
          if (!Number.isInteger(period) || period < 15 || period > 10080 ||
            period < (profile.spec.interval_min || 0) || !ids.length || ids.length > 200 ||
            (!scheduleScope && data.items.some(x => selected.has(x.id) && x.storage !== profile.storage))) {
            status.textContent = t('error.input') + ' · ' + t('sched.interval') + ' 15–10080 · ' + uiLabel('personal.selected') + ' 1–200';
            return;
          }
          if (confirm(review(profile, ids.length, period).join('\n')))
            change({action:'create', confirm:true, ids, storage:profile.storage,
              profile_id:profile.id, interval_min:period}, profile);
        });
        if (scheduleScope) {
          const row = node('div', 'button-row', node('strong', '', title), schedule);
          if ((profile.spec.interval_min || 0) <= 10) {
            row.append(button(uiLabel('vpn.timerTitle'), () => {
              const ids = originals(profile.storage).map(key => key.id);
              if (confirm(review(profile, ids.length, 10, true).join('\n'))) {
                change({action:'create', confirm:true, device_only:true, ids, storage:profile.storage,
                  profile_id:profile.id, interval_min:10}, profile);
              }
            }));
          }
          row.hidden = true;
          createButtons.set(profile, row);
          box.append(row);
        } else box.append(node('div', 'button-row', node('strong', '', title), schedule));
      }
      return box;
    }
