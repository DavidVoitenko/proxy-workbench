    const portText = key => uiLabel('privatePort.' + key);
    const portBox = node('div');
    portBox.id = 'vpn-local-port';
    function displayPort(info) {
      const {port, binding, password} = info;
      if (!Number.isInteger(port) || port < 1 || port > 65535 ||
          !/^[a-f0-9]{32}$/.test(binding) || (password !== undefined && !/^[a-zA-Z0-9_-]{32}$/.test(password))) {
        throw new Error();
      }
      const value = node('code');
      let timer;
      function hide() {
        clearTimeout(timer);
        value.textContent = '';
        reveal.textContent = portText('show');
      }
      const reveal = button(portText('show'), () => {
        if (value.textContent) return hide();
        value.textContent = password;
        reveal.textContent = portText('hide');
        timer = setTimeout(hide, 30000);
      });
      const stop = button(portText('stop'), async () => {
        hide();
        if (current !== generation || stop.disabled) return;
        stop.disabled = true;
        try {
          const result = await post({action:'private-port-close', binding, confirm:true});
          if (current !== generation) return;
          if (!result.closed) throw new Error();
          document.dispatchEvent(new Event('pwb:private-port-changed'));
          await load();
        } catch {
          if (current === generation) message.textContent = portText('failed');
          stop.disabled = false;
        }
      });
      portBox.replaceChildren(hint(portText('started')), node('code', '', '127.0.0.1:' + port),
        ...(password ? [reveal, value] : [hint(portText('forgotten'))]), stop);
    }
    details.append(portBox);
    if (status.private_port) displayPort(status.private_port);
    if (!status.candidates.length) {
      details.append(hint(title('noEntries')));
      return;
    }
    const selected = new Map(), trust = checkbox(title('allow')), include = checkbox(uiLabel('personal.includePasswords'));
    const output = node('select'), count = hint(''), controls = node('div');
    output.append(new Option('sing-box JSON', 'sing-box'), new Option('Clash YAML', 'clash'),
      new Option(title('links'), 'links'), new Option(title('links') + ' · Base64', 'base64'));
    const startPort = button(portText('open'), async () => {
      if (current !== generation || controls.inert || startPort.disabled || !trust.input.checked ||
          !confirm(portText('approve'))) return;
      const body = confirmed({action:'private-port-open', confirm:true, confirm_port:true, selection:[...selected.values()]});
      if (status.replace_port != null) {
        if (!/^[0-9a-f]{32}$/.test(status.replace_port) || !confirm(portText('replace'))) {
          resetConsents();
          return;
        }
        body.replace_port = status.replace_port;
      }
      message.textContent = uiLabel('personal.working');
      controls.inert = true;
      try {
        const response = await post(body);
        if (current !== generation) return;
        if (!response.password) throw new Error();
        document.dispatchEvent(new Event('pwb:private-port-changed'));
        delete status.replace_port;
        status.private_port = {port:response.port, binding:response.binding};
        displayPort(response);
        portBox.scrollIntoView({block:'nearest'});
        message.textContent = '';
      } catch {
        if (current === generation) message.textContent = portText('failed');
      } finally {
        controls.inert = false;
        if (current === generation) resetConsents();
      }
    });
    const check = button(title('check'), () => submit('check'));
    const download = button(title('download'), () => submit('export'));
    const formats = button(title('checkFormats'), () => submit('formats'));
    const report = node('div'), transportReport = node('div', 'vpn-transport');
    report.setAttribute('role','status');
    transportReport.setAttribute('role','status');
    const udpReport = node('div', 'vpn-udp');
    udpReport.setAttribute('role','status');
    const udpFile = node('input'), udpRows = node('div');
    Object.assign(udpFile, {type:'file', accept:'.json,application/json'});
    const udpTemplate = button(title('udpTemplate'), () => udpAction('udp-template'));
    const udpImport = button(title('udpImport'), () => udpAction('udp-import'));
    const udpProbe = button(title('udpProbe'), () => udpAction('udp-probe'));
    const udpSave = button(title('udpSave'), () => udpAction('udp-export', 'links'));
    const udpClash = button(title('udpClashSave'), () => udpAction('udp-export', 'clash'));
    const udpTarget = node('input');
    Object.assign(udpTarget, {type:'text', maxLength:21, autocomplete:'off', spellcheck:false});
    const udpService = button(title('udpServiceSave'), () => udpAction('udp-export', 'service'));
    udpTarget.addEventListener('input', update);
    const udpLocal = node('input');
    Object.assign(udpLocal, {type:'number', min:'49152', max:'65535', step:'1', autocomplete:'off'});
    udpLocal.addEventListener('input', update);
    const udpPasswords = checkbox(uiLabel('personal.includePasswords'));
    const udpPanel = node('details', 'advanced-accordion',
      node('summary', '', title('udpImportTitle')), hint(title('udpImportHint')),
      node('div', 'button-row', udpTemplate, node('label', '', title('udpFile'), udpFile), udpImport),
      hint(title('udpFields')), udpProbe, udpRows, hint(title('udpOnly')), udpPasswords.label,
      node('div', 'button-row', udpSave, udpClash),
      node('label', '', title('udpServiceAddress'), udpTarget), hint(title('udpLocalHint')),
      node('label', '', title('udpLocalPort'), udpLocal), udpService);
    udpPanel.id = 'vpn-udp-measurements';
    udpPanel.insertBefore(node('code', '', 'python -m proxy_workbench.vpn_udp --serve-once'), udpProbe);
    if (!status.udp_probe_ready) udpPanel.insertBefore(hint(title('udpSetup')), udpProbe);
    udpFile.addEventListener('change', update);
    const freshUdp = item => item && item.measured_at <= Date.now()/1000 && Date.now()/1000 < item.expires_at;
    function updateUdp(confirmed) {
      const entries = [...selected.keys()];
      const single = confirmed && entries.length === 1 && ['socks5','socks5h'].includes(entries[0].scheme);
      const measured = confirmed && entries.every(row => freshUdp(row.udp_measured) &&
        row.udp_measured.source === 'probe' && row.udp_measured.result === 'passed');
      const limited = byCountry.input.checked || application.active();
      udpTemplate.disabled = !single;
      udpImport.disabled = !single || !udpFile.files.length;
      udpProbe.disabled = !!pause || !single || !status.udp_probe_ready || limited || restrict.input.checked;
      udpSave.disabled = !measured || limited || restrict.input.checked;
      udpClash.disabled = !measured || limited || !restrict.input.checked;
      udpService.disabled = !single || udpSave.disabled || !udpTarget.value?.trim();
      udpRows.replaceChildren();
      clearTimeout(udpExpiryTimer);
      let expiry = Infinity;
      for (const row of entries) {
        for (const [result, label] of [[row.udp_manual,'udpRecorded'], [row.udp_measured,'udpLive']]) {
          if (!freshUdp(result)) continue;
          expiry = Math.min(expiry, result.expires_at * 1000);
          udpRows.append(hint(candidateLabel(row) + ' · ' +
            title(result.result === 'passed' ? 'udpPassed' : 'udpFailed') + ' · ' + title(label) +
            ' ' + new Date(result.expires_at * 1000).toLocaleString(lang)));
        }
      }
      if (Number.isFinite(expiry)) udpExpiryTimer = setTimeout(() => {
        if (current !== generation) return;
        report.replaceChildren();
        showTransport(null);
        update();
      }, Math.max(1, expiry - Date.now() + 10));
    }

    async function udpAction(action, kind) {
      if (current !== generation || controls.inert || !trust.input.checked || !selected.size) return;
      const body = {action, selection:[...selected.values()], confirm:true};
      const row = selected.keys().next().value;
      const live = action === 'udp-probe';
      const importing = action === 'udp-import';
      const exporting = action === 'udp-export';
      if (exporting) {
        const restricted = kind === 'clash', service = kind === 'service';
        if (service ? udpService.disabled : restricted ? udpClash.disabled : udpSave.disabled) return;
        if (service) {
          const address = udpTarget.value.trim();
          if (!/^(?:[0-9]{1,3}\.){3}[0-9]{1,3}:[1-9][0-9]{3,4}$/.test(address)) {
            message.textContent = title('udpServiceError');
            return;
          }
          if (!udpLocal.reportValidity() || (udpLocal.value && !/^[0-9]{5}$/.test(udpLocal.value))) {
            message.textContent = title('udpLocalError');
            return;
          }
          if (!confirm(address + '\n\n' + title('udpServiceConfirm'))) return;
          if (udpLocal.value) {
            const route = '127.0.0.1:' + udpLocal.value + ' → ' + address;
            if (!confirm(route + '\n\n' + title('udpLocalConfirm'))) return;
            body.udp_local_port = udpLocal.valueAsNumber;
            body.confirm_local = true;
          }
          body.udp_target = address;
          body.confirm_service = true;
          kind = 'clash';
        } else if (restricted) {
          const policy = sites.policy();
          if (!policy) return;
          body.destination_policy = policy;
        }
        if (!service && !confirm(title(restricted ? 'udpClashConfirm' : 'udpOnly'))) return;
        const credentials = udpPasswords.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        Object.assign(body, {format:kind, include_credentials:credentials, confirm_credentials:credentials});
      } else if (live) {
        if (udpProbe.disabled || !confirm(candidateLabel(row) + '\n\n' + title('udpProbeConsent'))) return;
        body.confirm_probe = true;
        row.udp_measured = null;
      } else if (importing) {
        if (udpImport.disabled || !confirm(candidateLabel(row) + '\n\n' + title('udpConfirm'))) return;
        body.confirm_measurement = true;
      } else if (udpTemplate.disabled) return;
      clearLink();
      controls.inert = restores.inert = true;
      message.textContent = uiLabel('personal.working');
      report.replaceChildren();
      showTransport(null);
      updateUdp(false);
      try {
        if (importing) body.document = await read(udpFile, 4096);
        if (current !== generation) return;
        const result = await post(confirmed(body));
        if (current !== generation) return;
        if (live || importing) {
          if (result.source !== (live ? 'probe' : 'owner') ||
              !['passed','failed'].includes(result.result) || !freshUdp(result)) throw new Error();
          row[live ? 'udp_measured' : 'udp_manual'] = result;
          showTransport(null);
        } else {
          if (body.udp_target) {
            const doc = JSON.parse(result.content);
            const listener = doc.listeners?.[0];
            if (body.confirm_local ? (doc.listeners?.length !== 1 || listener?.type !== 'tunnel' ||
                listener.listen !== '127.0.0.1' || listener.port !== body.udp_local_port ||
                listener.target !== body.udp_target || JSON.stringify(listener.network) !== '["udp"]' ||
                doc['allow-lan'] !== false) : 'listeners' in doc) throw new Error();
          }
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
        }
        message.textContent = '';
      } catch (error) {
        message.textContent = title(error?.code === 'preview_expired' ? 'interrupted' :
          error?.code === 'invalid_target' ? (body.udp_target ? 'udpServiceError' : 'udpSetup') :
          live || exporting ? 'udpUnavailable' : 'udpInvalid');
      } finally {
        controls.inert = restores.inert = false;
        udpFile.value = '';
        trust.input.checked = include.input.checked = routerSecrets.input.checked = udpPasswords.input.checked = false;
        if (current === generation) update();
      }
    }
    let transport;
    function showUdp() {
      udpReport.replaceChildren();
      if (!selected.size) return;
      const tests = transport?.udp_checks;
      const results = [...selected.keys()].map((row, i) => {
        if (row.udp_measured !== undefined) return freshUdp(row.udp_measured) ? row.udp_measured.result : 'untested';
        return Array.isArray(tests) && tests.length === selected.size && ['passed', 'failed'].includes(tests[i])
          ? tests[i] : 'untested';
      });
      const counts = [];
      for (const [result, key] of [['untested','udpUntested'], ['failed','udpFailed'], ['passed','udpPassed']]) {
        const n = results.filter(value => value === result).length;
        if (n) counts.push(title(key) + ' · ' + n);
      }
      udpReport.append(node('strong', '', udpWarning(output.value, status, transport)), hint(counts.join(' · ')));
    }
    function dropsScheme() {
      return transport?.socks5h_marker?.[output.value] === 'not_encoded' ||
        losesSocks5h(output.value, status, [...selected.values()]);
    }
    function showTransport(summary) {
      transport = summary;
      showUdp();
      transportReport.replaceChildren();
      const lost = dropsScheme();
      if (lost || transport?.socks5h_marker?.[output.value] === 'retained') {
        transportReport.append(node('strong', '', output.selectedOptions[0].textContent + ' · ' +
          title(lost ? 'socks5hLost' : 'socks5hKept')));
      }
      if (!transport) return;
      if (transport.proxy_hostnames?.length) {
        transportReport.append(hint(title('proxyHostnames') + ' · ' + transport.proxy_hostnames.length));
      }
      transportReport.append(hint(title('transportUnknown')));
    }
