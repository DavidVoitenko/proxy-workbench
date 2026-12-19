    async function revoke(id) {
      if (removing || current !== generation || !confirm(title('revokeConfirm'))) return;
      removing = true;
      clearLink();
      try {
        const remaining = await post(id ? {action:'revoke',id,confirm:true} : {action:'revoke-all',confirm:true});
        if (current === generation) drawDevices(remaining);
      } catch {
        message.textContent = title('failed');
      } finally {
        removing = false;
      }
    }
    async function renew(grant, field, directField) {
      if (removing || current !== generation || !field.reportValidity() ||
          !Number.isInteger(field.valueAsNumber)) return;
      let direct = {};
      if (directField) {
        const names = directField.value.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
        if (!names.length || names.length > 256 || names.some(name => !/^[a-zA-Z0-9.-]{1,254}$/.test(name))) {
          message.textContent = title('directMismatch');
          directField.focus();
          return;
        }
        direct = directConsent(names.map(name => name.toLowerCase().replace(/\.$/, '')), true);
        if (!direct) return;
      }
      if (!confirm(title('renewConsent'))) return;
      removing = true;
      message.textContent = uiLabel('personal.working');
      try {
        const remaining = await post(confirmed({action:'renew', id:grant.id,
          minutes:field.valueAsNumber, confirm:true, ...direct}));
        if (current !== generation) return;
        drawDevices(remaining);
        message.textContent = title('updated');
      } catch (error) {
        if (current === generation) {
          clearLink();
          message.textContent = title(error?.code === 'preview_expired' ? 'interrupted' :
            directField && error?.code === 'invalid_policy' ? 'directMismatch' : 'failed');
        }
      } finally {
        removing = false;
      }
    }
    async function rename(grant, field) {
      if (removing || current !== generation || !field.reportValidity()) return;
      removing = true;
      message.textContent = uiLabel('personal.working');
      try {
        const remaining = await post(confirmed({action:'label', id:grant.id, name:field.value.trim(), confirm:true}));
        if (current !== generation) return;
        drawDevices(remaining, grant.id);
        message.textContent = title('nameSaved');
      } catch (error) {
        if (current === generation) message.textContent =
          title(error?.code === 'invalid_label' ? 'invalidName' : error?.code === 'preview_expired' ? 'interrupted' : 'failed');
      } finally {
        removing = false;
      }
    }
    function profileStates(dns) {
      const text = key => uiLabel('deviceRefresh.' + key);
      return {waiting:text('waitNone'), started:text('started'), sent:text('sent'),
        not_modified:text('noBody'), write_failed:text('write_failed'), refused:text('refused'),
        superseded:dns ? title('dnsSuperseded') : text('previous'), revoked:title('grant_revoked'),
        expired:title('grant_expired'), access_conflict:title('grant_access_changed')};
    }
    function showProfileUpdates(output, result, chosen, dns = false) {
      const text = (key, values) => uiLabel('deviceRefresh.' + key, values);
      const rows = result.devices;
      if (!Array.isArray(rows) || rows.length !== chosen.length ||
          rows.some((row, i) => row.id !== chosen[i].point.id ||
            (dns && row.revision !== chosen[i].point.revision) ||
            (row.full && (row.full.revision !== chosen[i].point.revision ||
             !(row.full.number > chosen[i].point.after))))) throw new Error();
      const states = profileStates(dns);
      const count = rows.filter(r => r.full).length;
      if (dns && (result.counts.full !== count || result.counts.total !== rows.length)) throw new Error();
      output.replaceChildren(node('strong', '', text('waitCount', {count, total:rows.length})));
      rows.forEach((row, i) => {
        const status = Object.hasOwn(states, row.result) ? states[row.result] : title('grant_unavailable');
        const previous = row.full && row.result !== 'sent' ? text('currentFile') : '';
        output.append(hint([chosen[i].label, status, previous].filter(Boolean).join(' · ')));
      });
    }
    function profileUpdates(active) {
      const text = (key, values) => uiLabel('deviceRefresh.' + key, values);
      const candidates = active.filter(d => d.invitation === 'claimed' && d.profile_refresh);
      if (candidates.length < 2) return;
      const box = node('fieldset', '', node('legend', '', text('waitBatch')), hint(text('waitHint')));
      const output = node('div');
      output.setAttribute('role', 'status');
      const choices = candidates.map(({grant, device_name, profile_refresh:sample}) => {
        const label = [device_name, grant.id.slice(-8), 'r' + sample.revision].filter(Boolean).join(' · ');
        const control = checkbox(label);
        box.append(control.label);
        return {input:control.input, label, point:{id:grant.id, revision:sample.revision, after:sample.number}};
      });
      const selection = () => choices.filter(choice => choice.input.checked);
      const counter = hint('');
      function update() {
        const count = selection().length;
        counter.textContent = uiLabel('grantDesk.selected', {count, total:choices.length});
        check.disabled = count < 2 || count > 32;
        output.replaceChildren();
      }
      const check = button(text('waitBatch'), async () => {
        const chosen = selection();
        if (check.disabled || !box.isConnected || current !== generation || chosen.length < 2) return;
        check.disabled = true;
        choices.forEach(choice => { choice.input.disabled = true; });
        output.textContent = uiLabel('personal.working');
        try {
          const result = await post({action:'wait-profiles', devices:chosen.map(c => c.point), timeout:3});
          if (current !== generation || !box.isConnected) return;
          showProfileUpdates(output, result, chosen);
        } catch {
          if (current === generation && box.isConnected) output.textContent = title('failed');
        } finally {
          choices.forEach(choice => { choice.input.disabled = false; });
          check.disabled = false;
        }
      });
      box.addEventListener('change', update);
      box.append(counter, check, output);
      devices.append(box);
      update();
    }
    function regionalDns(active) {
      const local = active.filter(d => !d.invitation && !d.grant.country_routed &&
        ['clash', 'sing-box'].includes(d.kind) && d.grant.selection?.length === 1);
      if (!status.delivery || pause || status.delivery.sleeping) return;
      const panel = node('div'), receipts = node('div');
      const live = () => current === generation && panel.isConnected;
      const delivery_revision = status.delivery.revision;
      const view = button(title('dnsReceipts'), async () => {
        if (!live() || view.disabled || removing) return;
        view.disabled = true;
        receipts.replaceChildren(hint(uiLabel('personal.working')));
        try {
          const result = await post({action:'subscription-dns-receipts', delivery_revision});
          if (!live()) return;
          receipts.replaceChildren();
          for (const {country, transport, wait} of result.receipts) {
            const summary = [country, 'v' + wait.dns_revision, transport === 'dot' ? 'DoT' : 'DoH'].join(' · ');
            // Preserve ended links and the exact order even if this tab's
            // active device list has since changed.
            delivery(summary, wait, wait.devices.map(point => {
              const item = local.find(d => d.grant.id === point.id);
              return {point, label:[item?.device_name, point.id.slice(-8), item?.kind].filter(Boolean).join(' · ')};
            }));
          }
          if (!result.receipts.length) receipts.append(hint(title('dnsEmpty')));
        } catch {
          if (live()) receipts.replaceChildren(hint(title('dnsWaitFailed')));
        } finally {
          view.disabled = false;
        }
      });
      const review = button(title('dnsReview'), async () => {
        if (!live() || review.disabled) return;
        review.disabled = true;
        panel.replaceChildren(hint(uiLabel('personal.working')));
        try {
          const info = await post({action:'subscription-dns-review', delivery_revision});
          if (!live()) return;
          const eligible = local.filter(item => info.ids.includes(item.grant.id));
          if (eligible.length < 2) panel.replaceChildren(hint(title('dnsTooFew')));
          else choose(info, eligible);
        } catch {
          if (live()) panel.replaceChildren(hint(title('dnsUnavailable')));
        } finally {
          review.disabled = false;
        }
      });
      if (local.length >= 2) devices.append(review);
      devices.append(panel, view, receipts);

      function choose({approval, transport, ca_sha256, sing_box:limits}, eligible) {
        const summary = [approval.country, 'v' + approval.revision, transport === 'dot' ? 'DoT' : 'DoH'].join(' · ');
        const box = node('fieldset', '', node('legend', '', summary), hint(title('dnsScope')));
        for (const [name, hash] of [['regionPublisher',approval.publisher_sha256],
          ['regionRelease',approval.release_sha256], ['pin',approval.binding_sha256], ['ca',ca_sha256]]) {
          const code = node('code');
          for (let i = 0; i < hash.length; i += 16) code.append(hash.slice(i, i + 16), node('wbr'));
          box.append(node('p', 'hint', uiLabel('dnsGateway.' + name), ' ', code));
        }
        const choices = eligible.map(({grant, kind, credentials, device_name}) => {
          const id = grant.id.slice(-8);
          const label = [device_name, id, kind, uiLabel('deviceRefresh.' + (credentials ? 'credentials' : 'pinPublic')),
            grant.destination_restricted ? title('domainRestricted') : ''].filter(Boolean).join(' · ');
          const version = kind === 'sing-box' ? node('input') : null;
          const consent = checkbox(label + ' · ' + title(version ? 'dnsEmbed' : 'dnsTrust'));
          if (version) {
            Object.assign(version, {type:'text', maxLength:11, autocomplete:'off', placeholder:'X.Y.Z'});
            box.append(node('label', '', uiLabel('vpn.dnsVersion', {id, min:limits.profile_minimum_version,
              max:limits.maximum_verified_version}), version));
            version.addEventListener('input', () => { consent.input.checked = false; update(); });
          }
          box.append(consent.label);
          return {label, input:consent.input, version, device:{id:grant.id, format:kind, credentials}};
        });
        const selected = () => choices.filter(c => c.input.checked);
        const counter = hint('');
        const number = v => v.split('.').reduce((total, part) => total * 1000 + Number(part), 0);
        function update() {
          for (const {input, version} of choices) {
            if (version) input.disabled = !/^(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){2}$/.test(version.value) ||
              number(version.value) < number(limits.profile_minimum_version) ||
              number(version.value) > number(limits.maximum_verified_version);
          }
          const count = selected().length;
          counter.textContent = uiLabel('grantDesk.selected', {count, total:choices.length});
          apply.disabled = count < 2 || count > 32;
        }
        const apply = button(title('dnsApply'), async () => {
          if (!live() || !box.isConnected || apply.disabled || removing || view.disabled) return;
          const chosen = selected();
          const items = chosen.map(({device, version}) => ({...device, confirm:true,
            ...(version ? {client_version:version.value, ca_sha256} : {})}));
          const names = chosen.map(c => c.label + (c.version ? ' · ' + c.version.value : ''));
          if (!confirm([title('dnsConfirm'), summary, ...names].join('\n'))) return;
          removing = view.disabled = review.disabled = box.disabled = true;
          // A new assignment can supersede results already on screen, even
          // when its HTTP response never reaches this tab.
          receipts.replaceChildren();
          counter.textContent = uiLabel('personal.working');
          try {
            const response = await post({action:'subscription-dns-batch', observe:true, confirm:true,
              devices:items, approval, delivery_revision});
            if (!live()) return;
            const wait = response.wait;
            if (response.dns_revision !== approval.revision || response.transport !== transport ||
                wait.action !== 'wait-profiles' || wait.dns_revision !== approval.revision ||
                wait.devices.length !== items.length || response.ids.length !== items.length ||
                items.some(({id}, i) => response.ids[i] !== id || wait.devices[i].id !== id)) throw new Error();
            panel.replaceChildren();
            delivery(summary, wait, chosen.map((c, i) => ({label:c.label, point:wait.devices[i]})), true);
          } catch {
            if (live()) panel.replaceChildren(hint(title('dnsFailed')));
          } finally {
            removing = view.disabled = review.disabled = false;
          }
        });
        box.addEventListener('change', update);
        box.append(counter, apply);
        update();
        panel.replaceChildren(box);
      }

      function delivery(summary, wait, chosen, fresh = false) {
        if (wait.action !== 'wait-profiles' || !/^[0-9a-f]{64}$/.test(wait.dns_batch) ||
            !Number.isSafeInteger(wait.dns_revision) || wait.dns_revision < 1 ||
            chosen.length < 2 || chosen.length > 32) throw new Error();
        const output = node('div');
        output.setAttribute('role', 'status');
        if (fresh) output.append(hint(title('dnsSent')));
        output.append(...chosen.map(c => hint(c.label)));
        function showRemaining({devices, counts}) {
          const states = profileStates(true);
          const {full, total, excluded} = counts;
          if (!Array.isArray(devices) || total !== chosen.length || !Number.isInteger(full) || full < 0 ||
              !excluded || Array.isArray(excluded)) throw new Error();
          let accounted = full + devices.length;
          const lines = [];
          for (const [reason, count] of Object.entries(excluded)) {
            if (!['superseded', 'revoked', 'expired', 'access_conflict'].includes(reason) ||
                !Number.isInteger(count) || count < 1) throw new Error();
            lines.push(hint(count + ' · ' + states[reason]));
            accounted += count;
          }
          if (accounted !== total) throw new Error();
          let previous = -1;
          for (const {id, format, result, next} of devices) {
            const index = chosen.findIndex(c => c.point.id === id);
            if (index <= previous || !['clash', 'sing-box'].includes(format) ||
                !['waiting', 'started', 'not_modified', 'write_failed', 'refused'].includes(result) ||
                next !== (result === 'started' ? 'wait' : result === 'refused' ? 'review' : 'refresh')) throw new Error();
            previous = index;
            const item = local.find(d => d.grant.id === id);
            const instruction = next === 'review' ? uiLabel('nodePort.subscriptionReview') :
              next === 'refresh' && result !== 'write_failed' ? uiLabel('inviteDelivery.waiting') : '';
            lines.push(hint([item?.device_name, id.slice(-8), format, states[result], instruction].filter(Boolean).join(' · ')));
          }
          output.replaceChildren(node('strong', '', uiLabel('deviceRefresh.waitCount', {count:full, total})), ...lines);
        }
        const check = button(title('dnsCheck'), () => read(false));
        const remaining = button(uiLabel('nodePort.retry'), () => read(true));
        async function read(onlyRemaining) {
          if (!live() || !box.isConnected || box.disabled || check.disabled) return;
          check.disabled = remaining.disabled = true;
          output.textContent = uiLabel('personal.working');
          try {
            const result = await post(onlyRemaining ?
              {action:'subscription-dns-remaining', delivery_revision, dns_batch:wait.dns_batch} :
              {action:'wait-profiles', devices:wait.devices, timeout:3,
                dns_revision:wait.dns_revision, dns_batch:wait.dns_batch});
            if (!live() || !box.isConnected) return;
            if (result.dns_revision !== wait.dns_revision) throw new Error();
            if (onlyRemaining) showRemaining(result);
            else showProfileUpdates(output, result, chosen, true);
          } catch {
            if (live()) output.textContent = title('dnsWaitFailed');
          } finally {
            check.disabled = remaining.disabled = false;
          }
        }
        const forget = button(title('dnsForget'), async () => {
          if (!live() || !box.isConnected || removing || view.disabled ||
              !confirm([title('dnsForgetConfirm'), summary, ...chosen.map(c => c.label)].join('\n'))) return;
          removing = view.disabled = box.disabled = true;
          try {
            const result = await post({action:'subscription-dns-forget', delivery_revision,
              dns_batch:wait.dns_batch, confirm:true});
            if (!result.forgotten) throw new Error();
            if (live()) box.replaceWith(hint(title('dnsForgotten')));
          } catch {
            if (live()) output.textContent = title('dnsWaitFailed');
          } finally {
            removing = view.disabled = box.disabled = false;
          }
        });
        const box = node('fieldset', '', node('legend', '', summary), check, remaining, forget, output);
        receipts.append(box);
      }
    }
