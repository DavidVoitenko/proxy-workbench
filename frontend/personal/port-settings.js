      for (const control of [udpOwner, saver, applyList, useCache]) control.addEventListener('change', updateMeter);
      let eligibleId = '';
      function updateMeter() {
        const one = selected.size === 1 ? items.find(row => selected.has(row.id)) : null;
        const id = one?.status === 'passed' && one.auth && !one.history?.quarantined ? one.id : '';
        if (id !== eligibleId) {
          eligibleId = id;
          udpOwner.checked = false;
          metered.checked = false;
          grant.replaceChildren();
          grantBox.hidden = true;
        }
        const usable = data.udp_probe_ready && !activeId && !running && id && one.storage === 'file' &&
          /^socks5h?:\/\//.test(one.proxy) && !one.over_limit && one.checked_at * 1000 > Date.now() - 900000 &&
          !saver.checked && !applyList.checked &&
          !useCache.checked && !metered.checked;
        udpOwner.disabled = !usable;
        startUdp.disabled = !usable || !udpOwner.checked;
        metered.disabled = running || !id;
        grantBox.hidden = !metered.checked;
        if (metered.checked) hardLimit.checked = true;
        hardLimit.disabled = running || metered.checked;
        connect.disabled = !!activeId || metered.disabled || (metered.checked && !grant.value);
      }
      grant.onchange = updateMeter;
      metered.onchange = () => {
        grant.replaceChildren();
        updateMeter();
        if (!metered.checked) return;
        const selectedRow = items.find(row => row.id === eligibleId);
        if (!selectedRow) return;
        const {id, storage, revision} = selectedRow;
        run(() => post('device-options', {id, storage, revision}), data => {
          if (eligibleId !== id || !metered.checked) return;
          grant.append(new Option(uiLabel('personal.grantSelect'), ''));
          for (const entry of data.grants) {
            if (/^grt_[a-f0-9]{24}$/.test(entry.id) && Number.isFinite(entry.expires_at)) {
              grant.append(new Option(entry.id.slice(-8) + ' · ' +
                new Date(entry.expires_at * 1000).toLocaleString(lang), entry.id));
            }
          }
          if (grant.options.length === 1) status.textContent = uiLabel('personal.grantUnavailable');
          updateMeter();
        });
      };
      const connect = button(uiLabel('personal.startPrivateGateway'), () => {
        const item = items.find(row => selected.has(row.id));
        const options = {confirm:true, ...(item?.limit_mb ? {hard_limit:hardLimit.checked} : {})};
        if (saver.checked) {
          const names = domains.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
          const normalized = names.map(name => name.toLowerCase().replace(/\.$/, ''));
          if (names.length > 100 || new Set(normalized).size !== names.length ||
              names.some(name => /[^a-zA-Z0-9.-]/.test(name)) ||
              normalized.some(host => host.length > 253 || !host.includes('.') || /^[0-9.]+$/.test(host) ||
                host.split('.').some(part => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(part)))) {
            status.textContent = uiLabel('media.format');
            domains.focus();
            return;
          }
          options.save_traffic = true;
          options.media_domains = normalized;
        }
        let confirmation = uiLabel('personal.allowEveryAppOnThisComputer');
        if (metered.checked) {
          if (!eligibleId || item?.id !== eligibleId || !/^grt_[a-f0-9]{24}$/.test(grant.value)) return;
          options.device_id = grant.value;
          options.hard_limit = true;
          confirmation += '\n' + uiLabel('personal.grantScope') + '\n' + grant.selectedOptions[0].textContent;
        }
        if (applyList.checked) {
          if (!reviewed) {
            status.textContent = uiLabel('blocklist.failed');
            review.focus();
            return;
          }
          options.blocklist_digest = reviewed;
          confirmation += '\n' + uiLabel('blocklist.use') + ' · SHA-256 ' + reviewed.slice(0, 16);
        }
        if (useCache.checked) {
          const sites = origins.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
          const normalized = new Set();
          try {
            if (!sites.length || sites.length > 8) throw new Error();
            for (const site of sites) {
              if (!/^http:\/\/[!-~]+$/i.test(site) || /[\/?#@*\\%]/.test(site.slice(7))) throw new Error();
              const parsed = new URL(site);
              if (!parsed.hostname || parsed.port === '0' || site.endsWith(':')) throw new Error();
              normalized.add(parsed.origin);
            }
            if (normalized.size !== sites.length) throw new Error();
          } catch {
            status.textContent = uiLabel('assetCache.format');
            origins.focus();
            return;
          }
          options.asset_cache_origins = [...normalized];
          confirmation += '\n' + uiLabel('assetCache.confirm') + '\n' + options.asset_cache_origins.join('\n');
        }
        if (confirm(confirmation)) save('connect', options);
      });
      function editDetails() {
        const details = metadata(selected.size === 1 ? items.find(row => selected.has(row.id)) : {});
        edit.replaceChildren(details.fields, button(uiLabel('personal.saveChanges'), () => {
          const fields = details.values();
          if (!fields || (selected.size > 1 && !confirm(uiLabel('personal.replaceAllFourFieldsForEvery')))) return;
          save('update', fields);
        }, 'primary'));
        return details.expires;
      }
      const change = button(uiLabel('personal.editDetails'), editDetails);
      const rotate = button(uiLabel('personal.changePassword'), () => {
        const password = input('password');
        password.required = true;
        edit.replaceChildren(label(uiLabel('personal.newPasswordForSelectedProxies'), password),
          button(uiLabel('personal.savePassword'), () => {
            if (!password.reportValidity()) return;
            if (selected.size > 1 && !confirm(uiLabel('ownDesk.confirmRotate', {count:selected.size}))) {
              password.value = '';
              return;
            }
            const value = password.value;
            password.value = '';
            save('rotate', {password:value});
          }, 'primary'));
        password.focus();
      });
      const remove = button(uiLabel('personal.delete'), () => {
        if (confirm(selected.size > 1 ? uiLabel('ownDesk.confirmDelete', {count:selected.size}) :
            uiLabel('personal.deleteSelectedProxiesAndTheirStored'))) {
          save('delete', {});
        }
      }, 'danger');
