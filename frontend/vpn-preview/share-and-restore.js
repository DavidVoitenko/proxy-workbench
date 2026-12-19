    function showLink(url) {
      clearLink();
      const field = node('input');
      field.readOnly = true;
      field.autocomplete = 'off';
      field.spellcheck = false;
      field.type = 'password';
      field.value = url;
      activeLink = {field, container:secretLink, timer:setTimeout(clearLink, 60000)};
      const copy = button(t('api.copy'), async () => {
        if (activeLink?.field !== field) return;
        try {
          await navigator.clipboard.writeText(field.value);
          if (activeLink?.field === field) message.textContent = uiLabel('personal.copied');
        } catch {
          field.focus();
          field.select();
        }
      });
      secretLink.append(node('label', '', node('span', '', title('issued')), field), copy);
    }

    // A grant can be issued while a tab, vault or delivery revision is changing.
    // Check it again before revealing its URL, including after the status request.
    async function publish(result, body) {
      let shown = false;
      try {
        if (current !== generation) return;
        const state = await readDeviceStatus('vpn', active);
        if (current !== generation) return;
        const live = state.devices.served.find(item => item.grant.id === result.grant.id);
        if ((state.delivery?.revision ?? null) !== (body.delivery_revision ?? null) || state.delivery?.sleeping ||
            live?.grant.state !== 'active' || !body.selection.every(key => candidateFor(state, key)) ||
            Boolean(live.grant.destination_restricted) !== Boolean(body.destination_policy || body.country_routes) ||
            Boolean(live.grant.country_routed) !== Boolean(body.country_routes) ||
            Boolean(live.grant.direct_routed) !== Boolean(body.confirm_direct_subscription) ||
            (body.entry_id && (result.restored_from !== body.entry_id || result.reused_token !== false ||
              live.credentials !== body.include_credentials || live.kind !== body.format))) {
          throw {code:'preview_expired'};
        }
        drawDevices(state.devices);
        drawRestore(state.restore);
        if (body.action === 'invite') {
          if (live.invitation !== 'pending' || live.kind !== body.format ||
              live.credentials !== body.include_credentials || !result.invitation) throw new Error();
          clearLink();
          disposeInvite = window.pwbDeviceInvite(secretLink, result.invitation, result.minutes,
            {format:live.kind, issuedAt:result.grant.created_at, expiresAt:result.grant.expires_at,
             credentials:live.credentials, grantId:result.grant.id});
        } else showLink(result.url);
        shown = true;
        message.textContent = body.entry_id ? title('restoreIssued') : '';
      } finally {
        if (!shown) await post({action:'revoke', id:result.grant.id, confirm:true}).catch(() => {});
      }
    }

    let lastRestore;
    function drawRestore(summary) {
      lastRestore = summary;
      restores.replaceChildren();
      const network = hint(pause);
      network.setAttribute('role', 'status');
      if (!summary?.has_pending) {
        if (pause) restores.append(network);
        return;
      }
      const panel = node('div'), output = node('div');
      panel.id = 'vpn-restore';
      const review = button(title('restoreReview'), () =>
        run({action:'restore-status', delivery_revision:status.delivery.revision}));
      if (!pause && !status.delivery?.sleeping) {
        network.textContent = status.network_blockers?.length
          ? restoreHint(status.network_blockers[0]) : title('restoreNetworkReady');
      }
      panel.append(node('h3', '', title('restoreTitle') + ' · ' + summary.pending_count),
        hint(title('restoreScope')), network, review, output);
      restores.append(panel);

      async function run(body) {
        if (current !== generation || !panel.isConnected || details.inert || restores.inert || removing) return;
        if (checking) changed = true;
        details.inert = true;
        output.replaceChildren();
        clearLink();
        message.textContent = uiLabel('personal.working');
        try {
          const snapshot = body.action === 'restore-status' ?
            await readDeviceStatus('vpn', () => active() && panel.isConnected) : null;
          if (current !== generation) return;
          if (snapshot && snapshot.delivery?.revision !== status.delivery?.revision) {
            load();
            return;
          }
          const result = await post(body);
          if (body.action === 'restore-issue') {
            await publish(result, body);
            return;
          }
          if (current !== generation) return;
          message.textContent = '';
          if (!result.pending_count) {
            drawRestore(null);
            message.textContent = title('restoreNone');
          } else if (body.action === 'restore-discard') {
            drawRestore({has_pending:true, pending_count:result.pending_count});
          } else if (!result.delivery?.revision || result.delivery.revision !== snapshot.delivery?.revision) {
            output.append(hint(title('restoreExpired')));
          } else {
            const fresh = await post({action:'wake-status'});
            if (current !== generation) return;
            if (fresh.delivery.revision !== result.delivery.revision ||
                fresh.network_blockers.join() !== status.network_blockers?.join()) {
              load();
              return;
            }
            for (const entry of result.entries) output.append(setup(entry, result, snapshot));
          }
        } catch (error) {
          if (current !== generation) return;
          message.textContent = '';
          output.replaceChildren(hint(restoreHint(error?.code)));
        } finally {
          details.inert = false;
        }
      }

      function setup(entry, report, snapshot) {
        const {entry_id, format, minutes, restore_revision} = entry;
        const discard = button(title('restoreForget'), () => {
          if (confirm(title('restoreConfirmForget'))) run({action:'restore-discard', entry_id, confirm:true});
        });
        const row = node('div', '', node('strong', '', [entry.device_name, entry.grant_label].filter(Boolean).join(' · ')),
          hint(title('format') + ' · ' + format + ' · ' + title('duration') + ' · ' + minutes +
            ' · ' + title('expires') + ' ' + new Date(entry.expires_at * 1000).toLocaleString(lang)));
        const blockers = new Set([...report.blockers, ...entry.blockers].map(code =>
          pause && code === status.delivery.network_state ? pause : restoreHint(code)));
        const missing = [...entry.missing];
        const available = [];
        for (const key of entry.resumable_selection) {
          const candidate = candidateFor(snapshot, key);
          if (candidate) available.push(candidate);
          else missing.push({...key, reason:'selection_changed'});
        }
        for (const reason of blockers) {
          if (reason !== network.textContent) row.append(hint(reason));
        }
        if (missing.length) {
          row.append(hint(title('restorePartial')));
          for (const item of missing) row.append(hint(item.id.slice(-10) + ' · ' + restoreHint(item.reason)));
        }
        if (!entry.can_resume || blockers.size || !restore_revision || !available.length) {
          if (!blockers.size) row.append(hint(title('restoreCheck')));
          row.append(discard);
          return row;
        }
        const info = entry.format_info;
        if (info?.skipped) row.append(hint(title('supported') + ' ' + info.included +
          ' · ' + title('skipped') + ' ' + info.skipped));
        const trust = checkbox(title('allow'));
        const include = entry.include_credentials === true && entry.requires.includes('confirm_credentials')
          ? checkbox(uiLabel('personal.includePasswords')) : null;
        const choices = node('div', 'imp-counters');
        const options = available.map(candidate => {
          const {id, revision, storage} = candidate;
          const box = checkbox(candidateLabel(candidate));
          choices.append(box.label);
          box.input.addEventListener('change', () => {
            trust.input.checked = false;
            if (include) include.input.checked = false;
            update();
          });
          return {input:box.input, key:{id, revision, storage}};
        });
        const sites = entry.destination_restricted ? siteList(true, () => {
          trust.input.checked = false;
          if (include) include.input.checked = false;
          update();
        }, Boolean(entry.country_routed)) : null;
        const issue = button(title('restoreIssue'), () => {
          const policy = sites?.policy();
          if (sites && !policy) return;
          const selection = options.filter(item => item.input.checked).map(item => item.key);
          const notice = losesSocks5h(format, snapshot, selection) ? title('socks5hLost') + '\n\n' : '';
          if (!trust.input.checked || !selection.length ||
              !confirm(notice + udpWarning(format, snapshot) + '\n\n' + title('grantWarning'))) return;
          const credentials = include?.input.checked === true;
          if (credentials && !confirm(title('restoreSecret'))) return;
          const direct = entry.country_routed
            ? directConsent(policy.filter(row => row.country === 'DIRECT').map(row => row.domain), true) : {};
          if (!direct) {
            trust.input.checked = false;
            if (include) include.input.checked = false;
            update();
            return;
          }
          run({action:'restore-issue', entry_id, format, minutes, restore_revision, ...direct,
            ...(entry.country_routed ? {country_routes:policy} : policy ? {destination_policy:policy} : {}),
            delivery_revision:report.delivery.revision, selection, confirm:true,
            include_credentials:credentials, confirm_credentials:credentials});
        });
        function update() {
          issue.disabled = !trust.input.checked || !options.some(item => item.input.checked) ||
            (entry.country_routed && (missing.length > 0 || !options.every(item => item.input.checked)));
        }
        trust.input.addEventListener('change', update);
        update();
        row.append(hint(title('restoreChoose')), choices, hint(udpWarning(format, snapshot)));
        if (sites) row.append(sites.box);
        row.append(trust.label);
        if (include) row.append(include.label);
        row.append(node('div', 'button-row', issue, discard));
        return row;
      }
    }
