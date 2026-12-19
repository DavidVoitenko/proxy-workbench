    let checkClients;
    function compatibility(data) {
      const label = key => uiLabel('vpnCompat.' + key);
      const file = node('input'), result = hint('');
      Object.assign(file, {type:'file', accept:'.json,application/json', autocomplete:'off'});
      result.setAttribute('role', 'status');
      const form = node('fieldset', '', node('legend', '', label('policy')), file, hint(label('help')));
      file.setAttribute('aria-label', label('policy'));
      file.addEventListener('cancel', clear);
      const panel = node('details', 'advanced-accordion', node('summary', '', label('title')), form);
      const binding = {delivery_revision:status.delivery.revision, requirements_revision:data.requirements_revision};
      const rows = data.client_requirements.devices.map(item => {
        const cut = item.id.slice(-8), feedback = hint('');
        const box = node('div', '', node('strong', '', cut + ' · ' + item.format));
        form.append(box);
        if (!item.client) {
          box.append(hint(label('unversioned_format')));
          return {item, feedback};
        }
        const program = node('select'), version = node('input'), core = node('input');
        Object.assign(core, {type:'file', autocomplete:'off'});
        const manual = button(label('manual') + ' · ' + cut, () => {
          core.value = '';
          switchInput();
          version.focus();
        });
        manual.hidden = true;
        function switchInput() {
          clear();
          const selected = !!core.files.length;
          manual.hidden = !selected;
          program.disabled = version.disabled = selected;
          version.value = '';
          program.value = selected ? '' : item.client.program;
        }
        core.addEventListener('change', switchInput);
        core.addEventListener('cancel', clear);
        program.append(new Option('Mihomo', 'mihomo'), new Option('sing-box', 'sing-box'));
        Object.assign(program, {autocomplete:'off', value:item.client.program});
        Object.assign(version, {autocomplete:'off', spellcheck:false, placeholder:'X.Y.Z'});
        const policy = [item.client.program, '≥ ' + item.client.minimum];
        if (item.client.maximum_verified_version) policy.push('≤ ' + item.client.maximum_verified_version);
        if (item.client.version) policy.push(label('saved') + ' ' + item.client.version);
        if (item.pinned_version) policy.push(label('pinned') + ' ' + item.pinned_version);
        if (item.dns_client_version) policy.push('DNS · ' + item.dns_client_version);
        box.append(hint(policy.join(' · ')), node('div', 'button-row',
          node('label', '', label('program') + ' · ' + cut, program),
          node('label', '', label('version') + ' · ' + cut, version)),
          node('div', 'button-row', node('label', '', label('coreFile') + ' · ' + cut, core), manual), feedback);
        return {item, program, version, core, feedback};
      });
      const visible = () => current === generation && panel.open && form.isConnected;
      let edit = 0;
      function clear() {
        edit++;
        result.textContent = '';
        for (const row of rows) row.feedback.textContent = '';
      }
      function stale() {
        clear();
        panel.replaceChildren(node('summary', '', label('title')), hint(label('stale')),
          button(uiLabel('traffic.refresh'), load));
        checkClients = null;
      }
      checkClients = async () => {
        if (!visible() || form.disabled) return;
        try {
          await post({action:'subscription-compat-current', ...binding});
        } catch (error) {
          if (!visible() || form.disabled) return;
          if (error.code === 'preview_expired') stale();
          else if (result.textContent) {
            clear();
            result.textContent = label('retry');
          }
        }
      };
      form.addEventListener('input', clear);
      form.addEventListener('change', clear);
      panel.addEventListener('toggle', () => { if (!panel.open) clear(); });
      async function identify(core, releases) {
        if (!core.size || core.size > 256 * 1024 * 1024) return null;
        const bytes = await core.arrayBuffer();
        if (bytes.byteLength !== core.size) throw new Error();
        const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
        const digest = Array.from(hash, b => b.toString(16).padStart(2, '0')).join('');
        if (!Object.hasOwn(releases, digest)) return null;
        const known = releases[digest];
        return known.file_kind === 'binary' || (known.file_kind === 'archive' && known.size === core.size)
          ? digest : null;
      }
      const compare = button(label('check'), async () => {
        if (!visible() || form.disabled) return;
        clear();
        const revision = edit;
        const active = () => visible() && revision === edit;
        const cores = rows.map(row => row.core?.files[0]);
        const clients = rows.map(({program, version}, i) => !cores[i] && version?.value.trim() ?
          {program:program.value, version:version.value.trim()} : null);
        const invalid = clients.findIndex(client => client && !release(client.version));
        if (invalid >= 0) {
          rows[invalid].feedback.textContent = label('invalidVersion');
          rows[invalid].version.focus();
          return;
        }
        form.disabled = true;
        let server_json, releases;
        // Bound memory to one core at a time. Only public, recognized digests can leave the browser.
        async function verifyCores(report) {
          for (const [i, core] of cores.entries()) {
            if (!core) continue;
            if (!active()) return false;
            const digest = await identify(core, releases).catch(() => undefined);
            if (!active()) return false;
            const row = rows[i], known = releases[digest], device = report?.devices[i];
            const field = known?.file_kind === 'archive' ? 'observed_archive_sha256' : 'observed_sha256';
            if (row.core.files[0] !== core || !digest || (report && (
                clients[i][field] !== digest || device.proposed_file_kind !== known.file_kind ||
                device.proposed_program !== known.program ||
                device.proposed_version !== known.version || device.proposed_platform !== known.platform))) {
              row.feedback.textContent = digest === null && !report ? label('unknownFile') :
                uiLabel('deviceBundle.changed');
              result.textContent = label('review_required');
              return false;
            }
            if (!report) clients[i] = {[field]:digest};
          }
          return active();
        }
        try {
          server_json = await serverPolicy(file.files[0]);
          if (!active()) return;
          if (cores.some(Boolean)) {
            result.textContent = uiLabel('personal.working');
            ({releases} = await post({action:'subscription-compat-releases', ...binding}));
            if (!await verifyCores()) return;
          }
          const report = await post({action:'subscription-compat', ...binding, server_json, clients});
          if (!active()) return;
          if (report.devices.length !== rows.length ||
              report.devices.some((device, i) => device.id !== rows[i].item.id)) return stale();
          if (releases) {
            if (!await verifyCores(report)) return;
            const policy = await serverPolicy(file.files[0]).catch(() => null);
            if (!active()) return;
            if (policy !== server_json) {
              result.textContent = uiLabel('deviceBundle.changed');
              return;
            }
          }
          // The response may have waited in transit while another owner revoked a link.
          await post({action:'subscription-compat-current', ...binding});
          if (!active()) return;
          report.devices.forEach((device, i) => {
            if (!device.client) return;
            const reasons = device.reasons.length ? device.reasons.map(label) : [label('match')];
            const identity = cores[i] ? [label(device.proposed_file_kind), uiLabel('deviceBundle.recognized'),
              device.proposed_program, device.proposed_version, device.proposed_platform] : [];
            rows[i].feedback.textContent = [...identity, label('minimum') + ' ' + (device.minimum_version || '—'),
              ...reasons].join(' · ');
          });
          result.textContent = [label('server') + ' ' + report.server_version, label(report.code),
            label('scope')].join(' · ');
        } catch (error) {
          if (!active()) return;
          if (error.code === 'preview_expired') return stale();
          result.textContent = label(!server_json || error.code === 'invalid_server_requirements' ?
            'invalidPolicy' : 'retry');
        } finally {
          form.disabled = false;
        }
      });
      form.append(compare, result);
      return panel;
    }
    let watched;
    function checkWindow(total, {unavailable, earliest_expiry}) {
      return unavailable ? uiLabel('vpn.exitCheckUnavailable', {count:unavailable, total}) :
        uiLabel('vpn.exitCheckWindow', {time:new Date(earliest_expiry * 1000).toLocaleString(lang)});
    }
    function exitSchedules(grant, cut, summary) {
      const {id, expires_at, renewals, selection} = grant;
      const scope = {id, expires_at, renewals, selection, delivery_revision:status.delivery?.revision ?? null};
      const review = () => post({action:'exit-schedules', ...scope});
      const output = node('div');
      const panel = node('details', 'advanced-accordion',
        node('summary', '', title('watchExits') + ' · ' + cut), hint(title('watchNote')), output);
      const visible = () => current === generation && panel.open && panel.isConnected &&
        !document.hidden && !removing && watched?.panel === panel;
      const setup = button(title('watchSetup'), async () => {
        if (!visible() || setup.disabled) return;
        setup.disabled = true;
        try {
          const report = await review();
          if (!visible()) return;
          show(report);
          if (report.exits.every(exit => exit.expires_at))
            document.dispatchEvent(new CustomEvent('pwb:schedule-vpn-exits', {detail:scope}));
        } catch (error) {
          if (!visible()) return;
          if (error?.code === 'busy') output.replaceChildren(hint(uiLabel('grantDesk.busy')));
          else stale();
        } finally { setup.disabled = false; }
      });
      setup.hidden = true;
      panel.append(setup);
      const time = stamp => new Date(stamp * 1000).toLocaleString(lang);
      const results = {before:title('watchBefore'), late:title('watchLate'), skipped:t('sched.skipped'),
        paused:t('sched.paused'), network:uiLabel('scheduleOwn.network'), stale:t('pickedList.stale'),
        busy:uiLabel('personal.waitForTheCurrentCheckTo'), running:uiLabel('personal.working')};
      function show({exits, at}) {
        const count = exits.filter(exit => exit.plans.some(p => p.result === 'before')).length;
        const list = node('ol');
        exits.forEach(({expires_at, plans}, i) => {
          const key = selection[i];
          const expiry = expires_at ? title('expires') + ' ' + time(expires_at) : uiLabel('personal.unavailable');
          const line = node('li', '', node('code', '', key.id.slice(-10) + ' · r' + key.revision),
            ' · ' + expiry);
          if (key.storage === 'system') line.append(hint(title('watchManual')));
          else if (!plans.length) line.append(hint(t('sched.empty')));
          for (const plan of plans) line.append(hint([plan.id, t('sched.interval') + ' ' + plan.interval_min,
            plan.next_at && t('pool.nextAttempt') + ' ' + time(plan.next_at), results[plan.result]].filter(Boolean).join(' · ')));
          list.append(line);
        });
        output.replaceChildren(node('strong', '', uiLabel('vpn.watchCount', {count, total:exits.length})),
          ' · ' + time(at), list);
        const unavailable = exits.filter(exit => !exit.expires_at).length;
        summary.textContent = checkWindow(exits.length, {unavailable,
          earliest_expiry:Math.floor(Math.min(...exits.map(exit => exit.expires_at)))});
        setup.hidden = unavailable > 0 || selection.every(row => row.storage === 'system');
        if (unavailable) output.append(hint(title('reviewExits')));
      }
      function stale() {
        summary.textContent = '';
        output.replaceChildren(hint(title('exitsChanged')));
        setup.hidden = true;
      }
      let pending = false;
      async function refresh() {
        if (pending || !visible() || setup.disabled) return;
        pending = true;
        try {
          const report = await review();
          if (visible() && !setup.disabled) show(report);
        } catch (error) {
          if (visible()) {
            if (error?.code === 'busy') output.replaceChildren(hint(uiLabel('personal.working')));
            else { stale(); watched = null; }
          }
        } finally { pending = false; }
      }
      panel.addEventListener('toggle', () => {
        output.replaceChildren();
        setup.hidden = true;
        if (!panel.open) {
          if (watched?.panel === panel) watched = null;
          return;
        }
        if (watched) watched.panel.open = false;
        watched = {panel, refresh};
        output.append(hint(uiLabel('personal.working')));
        refresh();
      });
      return panel;
    }
    function reviewExits(grant, cut) {
      const review = button(title('reviewExits') + ' · ' + cut, async () => {
        if (removing || current !== generation || !review.isConnected || review.disabled) return;
        review.disabled = true;
        try {
          const latest = await deviceSnapshot(review);
          if (current !== generation || !review.isConnected || document.hidden) return;
          const original = latest.devices.served.find(row => row.grant.id === grant.id)?.grant;
          const same = original?.state === 'active' && original.expires_at === grant.expires_at &&
            original.selection.length === grant.selection.length && original.selection.every((row, i) => {
              const key = grant.selection[i];
              return row.id === key.id && row.revision === key.revision && row.storage === key.storage;
            });
          if (!same) {
            drawDevices(latest.devices);
            message.textContent = title('exitsChanged');
            return;
          }
          // The handoff only preselects personal entries. The user reviews
          // the destination and starts a normal private check separately.
          document.dispatchEvent(new CustomEvent('pwb:review-vpn-exits', {detail:original.selection}));
        } catch {
          if (current === generation && review.isConnected) message.textContent = title('failed');
        } finally {
          review.disabled = false;
        }
      });
      return review;
    }
    function compareSavedProfile({grant, kind, profile_refresh:sample}) {
      const label = key => uiLabel('profileCopy.' + key);
      const id = grant.id, cut = id.slice(-8), {full, revision} = sample;
      const panel = node('details', 'advanced-accordion',
        node('summary', '', [label('title'), cut, kind].join(' · ')));
      if (!full || full.revision !== revision || !Number.isSafeInteger(full.number) || full.number < 1) {
        panel.append(hint(label('waiting')));
        return panel;
      }
      const number = full.number;
      const point = [cut, 'r' + revision, '#' + number].join(' · ');
      const file = node('input'), result = node('p');
      Object.assign(file, {type:'file', hidden:true, autocomplete:'off'});
      result.setAttribute('role', 'status');
      const choose = button(uiLabel('integrityNow.choose') + ' · ' + cut, () => {
        result.replaceChildren();
        file.click();
      });
      let attempt = 0;
      panel.addEventListener('toggle', () => {
        if (!panel.open) {
          attempt++;
          result.replaceChildren();
          choose.disabled = false;
        }
      });
      file.addEventListener('change', async () => {
        const selected = file.files[0];
        file.value = '';
        const token = ++attempt;
        const live = () => token === attempt && current === generation && panel.open && panel.isConnected;
        if (!live()) return;
        result.textContent = uiLabel('personal.working');
        choose.disabled = true;
        let sent = false;
        try {
          if (!selected?.size || selected.size > 1024 * 1024 || !window.isSecureContext ||
              location.hostname !== '127.0.0.1' || !window.crypto?.subtle) throw new Error();
          // Hash the unmodified bytes. Never put the name, contents or hash in the DOM.
          const bytes = new Uint8Array(await selected.arrayBuffer());
          let sha256;
          try {
            if (bytes.length !== selected.size) throw new Error();
            const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
            sha256 = Array.from(hash, b => b.toString(16).padStart(2, '0')).join('');
          } finally {
            bytes.fill(0);
          }
          if (!live()) return;
          sent = true;
          const answer = await post({action:'subscription-file-check', id, revision, number,
            delivery_revision:status.delivery.revision, sha256});
          if (!live()) return;
          if (answer.id !== id || answer.revision !== revision || answer.number !== number ||
              typeof answer.matches !== 'boolean') throw new Error();
          result.replaceChildren(node('strong', '', label(answer.matches ? 'match' : 'different')), ' · ', point);
        } catch (error) {
          if (!live()) return;
          const stale = ['plan_changed', 'preview_expired', 'not_active', 'selection_changed', 'denied']
            .includes(error?.code);
          result.textContent = label(!sent ? 'read' : stale ? 'changed' : 'failed');
        } finally {
          if (live()) choose.disabled = false;
        }
      });
      panel.append(hint(uiLabel('deviceRefresh.lastFile') + ' · ' + point),
        hint(label('local')), hint(label('scope')), choose, file, result);
      return panel;
    }
    function invitationProgress(device) {
      const id = device.grant.id, cut = id.slice(-8);
      const text = key => uiLabel('inviteProgress.' + key);
      const refresh = key => uiLabel('deviceRefresh.' + key);
      const output = node('div');
      output.setAttribute('role', 'status');
      function show(row) {
        output.replaceChildren();
        if (row?.invitation === 'pending') {
          output.append(hint(cut + ' · ' + title('invitePending')));
          return;
        }
        if (row?.invitation !== 'claimed' || !row.activation || !row.handoff || !row.profile_refresh) {
          output.append(hint(text('unavailable')));
          return;
        }
        const {activation:a, handoff, profile_refresh:app} = row;
        const when = at => new Date(at * 1000).toLocaleString(lang);
        output.append(node('strong', '', [cut, title('inviteClaimed'), 'r' + a.revision, when(a.at)].join(' · ')));
        const attention = window.pwbInviteAttention?.(row);
        if (attention) output.append(node('p', '', node('strong', '', attention)));
        if (a.verified_at != null) output.append(hint(text('verified') + ' · ' + when(a.verified_at)));
        if (a.revision !== handoff.revision || a.revision !== app.revision) {
          output.append(hint(text('changed')));
        } else if (a.verified_at == null) {
          output.append(hint(text(!a.page_window ? 'closed' :
            handoff.files.page_profile?.full ? 'unconfirmed' : 'verify')));
        } else if (app.number <= a.after || app.result === 'waiting') {
          output.append(hint(text('waiting')));
        } else {
          const reason = ['core_old','core_unknown','core_unverified','core_profile','limited','incomparable',
            'selection_conflict','stale_checks','traffic_limit','access_conflict','no_format'].includes(app.reason)
            ? refresh(app.reason) : '';
          output.append(hint([text('followup'), 'r' + a.revision, profileStates()[app.result], reason]
            .filter(Boolean).join(' · ')), hint(text('scope')));
        }
        output.append(window.pwbDeviceHandoff(cut, handoff));
        if (window.pwbInviteDelivery) output.append(hint(cut + ' · ' + window.pwbInviteDelivery(row.delivery)));
        output.append(compareSavedProfile(row));
      }
      const check = button(text('check') + ' · ' + cut, async () => {
        const live = () => current === generation && output.isConnected;
        if (check.disabled || !live()) return;
        check.disabled = true;
        output.textContent = uiLabel('personal.working');
        try {
          const latest = await deviceSnapshot(check);
          if (!live()) return;
          const row = latest.devices.served.find(d => d.grant.id === id && d.grant.state === 'active');
          if (!row) {
            drawDevices(latest.devices);
            message.textContent = refresh('ended');
          } else if (device.profile_refresh?.revision !== row.profile_refresh?.revision) {
            drawDevices(latest.devices);
          } else show(row);
        } catch {
          if (live()) output.textContent = text('unavailable');
        } finally {
          check.disabled = false;
        }
      });
      show(device);
      return node('div', '', output, check);
    }
    // Keep unsaved owner input only inside this open panel. Status reads can
    // replace every row on a claim, profile edit or revocation of another link.
    let deviceEdits = new Map();
    function drawDevices(data, savedNameId = null) {
      const previousEdits = deviceEdits;
      deviceEdits = new Map();
      watched = null;
      checkClients = null;
      devices.replaceChildren(node('h3', '', title('devices')), hint(title('localNote')));
      const active = data.served.filter(item => item.grant.state === 'active');
      if (!active.length) devices.append(hint(title('noDevices')));
      if (active.length) devices.append(hint(title('nameHint')));
      if (data.client_requirements?.count > 0) {
        if (data.requirements_revision) devices.append(compatibility(data));
        const save = button(title('compatSave'), async () => {
          if (current !== generation || !save.isConnected || save.disabled) return;
          save.disabled = true;
          try {
            const latest = await deviceSnapshot(save);
            if (current !== generation || !save.isConnected) return;
            const report = latest.devices?.client_requirements;
            if (JSON.stringify(report) !== JSON.stringify(data.client_requirements)) {
              drawDevices(latest.devices);
              devices.prepend(hint(title('restoreExpired')));
              return;
            }
            const blob = new Blob([JSON.stringify(report, null, 2)], {type:'application/json'});
            await saveAsFallback(blob, 'client-requirements.json');
          } catch {
            if (current === generation && save.isConnected) devices.append(hint(uiLabel('comparison.saveFailed')));
          } finally {
            save.disabled = false;
          }
        });
        devices.append(hint(title('compatHint')), save);
      }
      profileUpdates(active);
      regionalDns(active);
      for (const device of active) {
        const {grant, kind, device_name, invitation, needs_attention, exit_checks} = device;
        const expires = new Date(grant.expires_at * 1000).toLocaleString(lang);
        const cut = grant.id.slice(-8);
        const ttl = node('input');
        Object.assign(ttl, {type:'number', min:'1', max:'1440', step:'1', required:true});
        ttl.value = String(Math.max(1, Math.min(1440, Math.ceil((grant.expires_at-Date.now()/1000)/60))));
        ttl.setAttribute('aria-label', title('renewMinutes') + ' · ' + cut);
        const name = node('input');
        name.maxLength = 40;
        name.autocomplete = 'off';
        name.value = device_name || '';
        name.setAttribute('aria-label', title('deviceName') + ' · ' + cut);
        const prior = previousEdits.get(grant.id);
        const saved = name.value, minutes = ttl.value;
        if (prior && grant.id !== savedNameId && prior.saved === saved && prior.name.value !== prior.saved) {
          name.value = prior.name.value;
        }
        if (prior && prior.expiry === grant.expires_at && prior.renewals === grant.renewals &&
            prior.ttl.value !== prior.minutes) {
          ttl.value = prior.ttl.value;
        }
        // Never carry over direct destinations or approval controls.
        deviceEdits.set(grant.id, {name, saved, ttl, minutes, expiry:grant.expires_at, renewals:grant.renewals});
        const directField = grant.direct_routed ? node('textarea') : null;
        if (directField) Object.assign(directField, {rows:2, autocomplete:'off', spellcheck:false});
        devices.append(node('div', 'button-row', node('code', '', cut),
          node('label', '', node('span', '', title('deviceName')), name),
          button(title('saveName') + ' · ' + cut, () => rename(grant, name)),
          hint(kind + ' · ' + title('expires') + ' ' + expires +
            (invitation ? ' · ' + title('inviteShare') : '') +
            (needs_attention ? ' · ' + title('quietDevice') : '') +
            (grant.country_routed ? ' · ' + title('countrySaved') :
              grant.destination_restricted ? ' · ' + title('domainRestricted') : '')),
          node('label', '', node('span', '', title('renewMinutes')), ttl),
          ...(directField ? [node('label', '', title('directRenew') + ' · ' + cut, directField)] : []),
          button(title('renew') + ' · ' + cut, () => renew(grant, ttl, directField)),
          button(title('revoke') + ' · ' + cut, () => revoke(grant.id))));
        if (grant.selection?.length) {
          const summary = hint(exit_checks ? checkWindow(grant.selection.length, exit_checks) : '');
          const actions = node('div', 'button-row', reviewExits(grant, cut), summary);
          devices.append(actions, exitSchedules(grant, cut, summary));
        }
        if (invitation) devices.append(invitationProgress(device));
      }
      if (data.listening) devices.append(button(title('revokeAll'), () => revoke(null)));
      devices.append(activityPanel(current));
    }
