    function homeFailure(error) {
      switch (error?.code) {
        case 'passwall2_address_unsupported': return uiLabel('passwall.address');
        case 'podkop_policy_not_representable':
        case 'passwall2_policy_not_representable':
        case 'homeproxy_policy_not_representable': return policyHint();
        case 'podkop_remote_dns_unsupported':
        case 'podkop_scheme_unsupported':
        case 'passwall2_remote_dns_unsupported':
        case 'passwall2_scheme_unsupported':
        case 'homeproxy_remote_dns_unsupported':
        case 'homeproxy_scheme_unsupported': return uiLabel('homeRouter.unsupported');
        case 'podkop_duplicate_node':
        case 'passwall2_duplicate_node':
        case 'homeproxy_duplicate_node': return uiLabel('homeRouter.duplicate');
        case 'checks_expired':
        case 'incomparable_checks': return homeChecks.input.checked ? uiLabel('homeRouter.noChecks') : title('rankUnavailable');
        case 'invalid_limit':
        case 'profile_too_large': return podkop() ? uiLabel('podkop.tooLarge') : title('routerLimits');
        case 'invalid_selection':
        case 'selection_changed':
        case 'approval_expired':
        case 'preview_expired': return uiLabel('homeRouter.expired');
        case 'file_exists': return podkop() ? uiLabel('podkop.newFile') : uiLabel('homeRouter.newFile');
        default: return title('routerFailed');
      }
    }

    function offerChecks(file) {
      // Keep only the password-free companion blob after the links are saved.
      const save = button(uiLabel('homeRouter.saveChecks'), async () => {
        if (controls.inert || save.disabled || !save.isConnected || current !== generation) return;
        save.disabled = true;
        controls.inert = restores.inert = true;
        let writable;
        try {
          if (typeof window.showSaveFilePicker === 'function') {
            const handle = await window.showSaveFilePicker({suggestedName:'checks.json',
              types:[{description:'JSON', accept:{'application/json':['.json']}}]});
            if (!handle || !/\.json$/i.test(handle.name) || (await handle.getFile()).size !== 0) {
              throw {code:'file_exists'};
            }
            writable = await handle.createWritable();
            if (!save.isConnected || current !== generation) throw {code:'preview_expired'};
            await writable.write(file);
            if (!save.isConnected || current !== generation) throw {code:'preview_expired'};
            await writable.close();
            writable = null;
          } else {
            if (!confirm(uiLabel('homeRouter.checksFallback'))) return;
            await saveAsFallback(file, 'checks.json');
          }
          if (current === generation) {
            forgetHomeReview();
            message.textContent = importHint();
          }
        } catch (error) {
          if (writable) { try { await writable.abort(); } catch {} }
          if (current === generation && !isPickerCancel(error)) message.textContent = uiLabel('homeRouter.checksRetry');
        } finally {
          controls.inert = restores.inert = save.disabled = false;
        }
      });
      save.id = passwall() ? 'vpn-passwall2-save-checks' : 'vpn-homeproxy-save-checks';
      homeReview.append(hint(uiLabel('homeRouter.checksPrivate')), save);
    }

    function validPodkop(content, scheme, credentials) {
      // Check the single outbound, including TLS and credentials, before writing it.
      const doc = JSON.parse(content);
      if (typeof doc?.server !== 'string' || !doc.server || !Number.isInteger(doc.server_port) ||
          doc.server_port < 1 || doc.server_port > 65535) return false;
      const fields = ['type', 'server', 'server_port'];
      if (credentials) {
        if (typeof doc.username !== 'string' || typeof doc.password !== 'string') return false;
        fields.push('username', 'password');
      }
      if (scheme === 'socks5') {
        if (doc.type !== 'socks' || doc.version !== '5' || doc.network !== 'tcp') return false;
        fields.push('version', 'network');
      } else {
        if (doc.type !== 'http') return false;
        if (scheme === 'https') {
          if (doc.tls?.enabled !== true || doc.tls.insecure !== false ||
              doc.tls.server_name !== doc.server || Object.keys(doc.tls).length !== 3) return false;
          fields.push('tls');
        }
      }
      return Object.keys(doc).every(key => fields.includes(key));
    }

    async function previewNodes() {
      if (current !== generation || controls.inert || routerSave.disabled || homeBlocker() ||
          !nodeTarget() || !trust.input.checked || !homeConsent.input.checked ||
          !selected.size || selected.size > 30 || !routerSize.reportValidity() || !routerCount.reportValidity()) return;
      forgetHomeReview();
      const ticket = routerTicket, target = routerTarget.value, outbound = podkop();
      const credentials = routerSecrets.input.checked;
      if (credentials && !confirm(title('passwordWarning'))) return;
      const body = confirmed({action:'router-export', target, step:'preview', confirm:true,
        selection:[...selected.values()], max_exits:maxExits(), max_bytes:routerSize.valueAsNumber,
        confirm_nodes_only:true, include_credentials:credentials, confirm_credentials:credentials});
      if (homeChecks.input.checked) body.include_measurements = true;
      const active = () => current === generation && ticket === routerTicket && homeReview.isConnected &&
        routerTarget.value === target && trust.input.checked && homeConsent.input.checked && !homeBlocker() &&
        body.max_exits === maxExits() && body.max_bytes === routerSize.valueAsNumber &&
        !!body.include_measurements === homeChecks.input.checked &&
        credentials === routerSecrets.input.checked && JSON.stringify(body.selection) === JSON.stringify([...selected.values()]);
      controls.inert = restores.inert = true;
      clearLink();
      report.replaceChildren();
      message.textContent = uiLabel('personal.working');
      const started = performance.now();
      try {
        const preview = await post(body);
        if (!active()) return cancelRouterReview(preview.preview_token);
        routerToken = preview.preview_token;
        const info = preview.report;
        if ('content' in preview || 'filename' in preview || 'measurements' in preview || typeof preview.preview_token !== 'string' ||
            !/^[0-9a-f]{64}$/.test(preview.preview_token) || preview.expires_in !== 120 ||
            info.target !== target || info.nodes_only !== true || info.rules_exported !== false ||
            JSON.stringify(info.policy_omissions) !== '["routing","dns","udp_rejection","lan","ipv6"]' ||
            info.source_exits !== body.selection.length || !Number.isInteger(info.exits) ||
            info.exits < 1 || info.exits > body.max_exits || !Number.isInteger(info.bytes) ||
            info.bytes < 1 || info.bytes > body.max_bytes ||
            !Array.isArray(info.included_positions) || info.included_positions.length !== info.exits ||
            !Array.isArray(info.omitted_positions) || info.omitted_positions.length !== info.omitted ||
            info.omitted !== info.source_exits - info.exits ||
            (info.omitted ? !['count','bytes'].includes(info.limit_reason) : info.limit_reason !== null) ||
            !Number.isInteger(info.credentials_included) || !Number.isInteger(info.credentials_omitted) ||
            info.credentials_included < 0 || info.credentials_omitted < 0 ||
            info.credentials_included + info.credentials_omitted > info.exits ||
            info.credentials !== (info.credentials_included > 0) ||
            (credentials ? info.credentials_omitted !== 0 : info.credentials_included !== 0)) throw new Error();
        const positions = [...info.included_positions, ...info.omitted_positions];
        if (new Set(positions).size !== body.selection.length ||
            positions.some(i => !Number.isInteger(i) || i < 0 || i >= body.selection.length)) throw new Error();
        const labels = body.selection.map(key => candidateLabel(candidateFor(status, key)));
        const included = node('ol');
        for (const i of info.included_positions) included.append(node('li', '', labels[i]));
        homeReview.append(node('strong', '', title('routerIncluded') + ' · ' + info.exits + ' / ' + info.source_exits),
          hint(title('routerBytes') + ' · ' + info.bytes), included);
        if (info.omitted) {
          const omitted = node('ul');
          for (const i of info.omitted_positions) omitted.append(node('li', '', labels[i]));
          homeReview.append(node('strong', '', title('routerOmitted') + ' · ' + info.omitted),
            hint(info.limit_reason === 'count' ? uiLabel('homeRouter.byCount') : uiLabel('homeRouter.byBytes')), omitted);
        }
        homeReview.append(hint(policyLoss()), hint(uiLabel('homeRouter.includedAuth') +
          ' · ' + info.credentials_included), hint(uiLabel('homeRouter.omittedAuth') + ' · ' + info.credentials_omitted));
        if (info.credentials) homeReview.append(node('strong', '',
          outbound ? uiLabel('podkop.login') : uiLabel('homeRouter.plaintext')));
        if (body.include_measurements) homeReview.append(hint(uiLabel('homeRouter.checksPrivate')));
        const reviewed = checkbox(uiLabel('homeRouter.reviewed'));
        const save = button(outbound ? uiLabel('podkop.save') :
          passwall() ? uiLabel('passwall.save') : uiLabel('homeRouter.save'), saveNodes);
        save.id = 'vpn-' + target + '-save';
        save.disabled = true;
        reviewed.input.addEventListener('change', () => { save.disabled = !reviewed.input.checked || !active(); });
        const deadline = started + preview.expires_in * 1000;
        homeReview.append(hint(uiLabel('homeRouter.time')), reviewed.label, save,
          button(uiLabel('passwall.cancel'), policyChanged));
        routerExpiryTimer = setTimeout(() => {
          if (!active()) return;
          forgetHomeReview();
          message.textContent = uiLabel('homeRouter.expired');
        }, Math.max(0, deadline - performance.now()));
        message.textContent = '';

        async function saveNodes() {
          if (controls.inert || save.disabled || !reviewed.input.checked || !active()) return;
          save.disabled = true;
          controls.inert = restores.inert = true;
          const filename = outbound ? 'podkop.json' : target + '-links.txt';
          let writable, checksFile;
          try {
            let handle;
            if (typeof window.showSaveFilePicker === 'function') {
              // Ask during the click, before the second POST exposes the file.
              const type = outbound ? {description:'Podkop Outbound Config', accept:{'application/json':['.json']}} :
                {description:passwall() ? uiLabel('passwall.file') : uiLabel('homeRouter.file'), accept:{'text/plain':['.txt']}};
              handle = await window.showSaveFilePicker({suggestedName:filename, types:[type]});
              if (!handle || !handle.name.toLowerCase().endsWith(outbound ? '.json' : '.txt') ||
                  (await handle.getFile()).size !== 0) {
                throw {code:'file_exists'};
              }
            } else {
              if (credentials) throw new Error();
              if (!confirm(outbound ? uiLabel('podkop.fallback') : uiLabel('homeRouter.fallback'))) return;
            }
            if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
            message.textContent = uiLabel('personal.working');
            const result = await post({...body, step:'save', preview_token:preview.preview_token, confirm_export:true});
            if (routerToken === preview.preview_token) routerToken = null;
            if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
            if (result.filename !== filename || typeof result.content !== 'string' ||
                JSON.stringify(result.report) !== JSON.stringify(info)) throw new Error();
            if (outbound) {
              const scheme = candidateFor(status, body.selection[info.included_positions[0]]).scheme;
              if ('measurements' in result || !validPodkop(result.content, scheme, info.credentials)) throw new Error();
            } else {
              const lines = result.content.split('\n');
              if (lines.pop() !== '' || lines.length !== info.exits ||
                  lines.some((line, i) => {
                    const scheme = candidateFor(status, body.selection[info.included_positions[i]]).scheme;
                    const tls = target === 'passwall2' && scheme === 'https' ? '?allowinsecure=0' : '';
                    const suffix = tls + '#PWB%20' + String(i+1).padStart(2, '0');
                    return !line.startsWith(scheme + '://') || !line.endsWith(suffix) ||
                      !/^(?:https?|socks5):\/\/[^\s#?]+:[0-9]{1,5}$/.test(line.slice(0, -suffix.length));
                  }) ||
                  lines.filter(line => line.includes('@')).length !== info.credentials_included) throw new Error();
            }
            const file = new Blob([result.content], {type:'application/octet-stream'});
            if (file.size !== info.bytes) throw new Error();
            if (body.include_measurements) {
              const doc = JSON.parse(result.measurements);
              const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()));
              if (doc.schema !== 'homeproxy-checks/1' || !Array.isArray(doc.results) || doc.results.length !== info.exits ||
                  doc.source_sha256 !== Array.from(hash, b => b.toString(16).padStart(2, '0')).join('')) throw new Error();
              if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
            }
            if (handle) {
              if ((await handle.getFile()).size !== 0) throw {code:'file_exists'};
              writable = await handle.createWritable();
              if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
              await writable.write(file);
              if (!active() || performance.now() >= deadline) throw {code:'preview_expired'};
              await writable.close();
              writable = null;
            } else {
              await saveAsFallback(file, filename);
            }
            if (current === generation) {
              message.textContent = importHint();
              if (body.include_measurements && active()) checksFile = new Blob([result.measurements], {type:'application/json'});
            }
          } catch (error) {
            if (writable) { try { await writable.abort(); } catch {} }
            if (current === generation) message.textContent = isPickerCancel(error) ? '' : homeFailure(error);
          } finally {
            controls.inert = restores.inert = false;
            if (current === generation) {
              forgetHomeReview();
              trust.input.checked = routerSecrets.input.checked = homeConsent.input.checked = false;
              include.input.checked = false;
              update();
              if (checksFile) offerChecks(checksFile);
            }
          }
        }
      } catch (error) {
        if (current === generation) {
          forgetHomeReview();
          message.textContent = homeFailure(error);
          trust.input.checked = homeConsent.input.checked = routerSecrets.input.checked = false;
        }
      } finally {
        controls.inert = restores.inert = false;
        if (current === generation) update();
      }
    }
