    function forgetHomeReview() {
      if (current !== generation) return;
      routerTicket++;
      cancelRouterReview();
      clearTimeout(routerExpiryTimer);
      homeReview.replaceChildren();
    }
    function routerMode() {
      countField.hidden = routerCount.disabled = podkop();
      homeChecks.input.id = passwall() ? 'vpn-passwall2-checks' : 'vpn-homeproxy-checks';
      homeReview.id = 'vpn-' + routerTarget.value + '-review';
      routerSave.textContent = podkop() ? uiLabel('podkop.preview') : passwall() ? uiLabel('passwall.preview') :
        nodeTarget() ? uiLabel('homeRouter.preview') : title('routerSave');
      if (nodeTarget()) {
        routerExplanation.replaceChildren(hint(policyLoss()), homeConsent.label);
        if (!podkop()) routerExplanation.append(homeChecks.label);
      } else routerExplanation.replaceChildren(hint(title('routerHint')));
    }
    function homeBlocker() {
      if (restrict.input.checked || byCountry.input.checked || application.active() || budget.value !== '') {
        return policyHint();
      }
      const unsupported = [...selected.keys()].filter(row => !['http','https','socks5'].includes(row.scheme));
      if (unsupported.length) {
        return uiLabel('homeRouter.unsupported') + ' ' + unsupported.map(candidateLabel).join(' · ');
      }
      if (routerSecrets.input.checked && typeof window.showSaveFilePicker !== 'function') {
        return uiLabel('homeRouter.privatePicker');
      }
      return '';
    }
    const routeLabel = key => uiLabel('twoHop.' + key);
    const routeHost = node('input'), routeOrder = node('div');
    Object.assign(routeHost, {type:'text', maxLength:253, autocomplete:'off', spellcheck:false, required:true});
    let reversed = false;
    const routeSwap = button(routeLabel('swap'), () => {
      reversed = !reversed;
      policyChanged();
    });
    const ordered = values => reversed ? values.reverse() : values;
    function compatibleRoute() {
      return selected.size === 2 && [...selected.keys()].every(row => row.scheme === 'https') &&
        !restrict.input.checked && !byCountry.input.checked && !application.active() && budget.value === '';
    }
    function routeSummary() {
      const [first, last] = ordered([...selected.keys()]);
      return [routeLabel('first') + ' · ' + candidateLabel(first),
        routeLabel('last') + ' · ' + candidateLabel(last)];
    }
    const routeReview = button(routeLabel('review'), async () => {
      if (current !== generation || controls.inert || routeReview.disabled || !routeHost.reportValidity()) return;
      const body = confirmed({action:'two-hop-export', step:'review', selection:ordered([...selected.values()]),
        host:routeHost.value.trim().toLowerCase(), confirm:true});
      const active = () => current === generation && routeReview.isConnected && trust.input.checked &&
        compatibleRoute() && body.host === routeHost.value.trim().toLowerCase() &&
        JSON.stringify(body.selection) === JSON.stringify(ordered([...selected.values()]));
      message.textContent = uiLabel('personal.working');
      controls.inert = restores.inert = true;
      report.replaceChildren();
      try {
        const review = await post(body);
        if (!active()) return;
        if (typeof review.credentials !== 'boolean' || !/^[0-9a-f]{64}$/.test(review.token) ||
            review.expires_in !== 120 || 'content' in review) throw new Error();
        message.textContent = '';
        const prompt = [...routeSummary(), body.host + ':443', routeLabel('authorize')];
        if (!confirm(prompt.join('\n\n')) || !active()) return;
        if (review.credentials && (!confirm(routeLabel('passwords') + '\n\n' + title('passwordWarning')) ||
            !active())) return;
        const result = await post({...body, step:'save', token:review.token, confirm_service:true,
          confirm_credentials:review.credentials});
        if (!active()) return;
        if (result.filename !== 'private-route.yaml' || typeof result.content !== 'string') throw new Error();
        const doc = JSON.parse(result.content), [entry, exit] = doc.proxies;
        const rules = ['NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve',
          'AND,((NETWORK,TCP),(DOMAIN,' + body.host + '),(DST-PORT,443)),' + exit.name, 'MATCH,REJECT'];
        if (doc.proxies.length !== 2 || doc.mode !== 'rule' || doc['allow-lan'] !== false ||
            entry.server === exit.server || 'dialer-proxy' in entry || exit['dialer-proxy'] !== entry.name ||
            !doc.proxies.every(p => p.type === 'http' && p.tls === true && p['skip-cert-verify'] === false) ||
            doc.proxies.some(p => 'username' in p || 'password' in p) !== review.credentials ||
            JSON.stringify(doc.rules) !== JSON.stringify(rules)) throw new Error();
        await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
      } catch (error) {
        if (current === generation) message.textContent = error?.code === 'preview_expired' ? title('interrupted') :
          routeLabel(error?.code === 'two_hop_service' ? 'siteError' : 'failed');
      } finally {
        controls.inert = restores.inert = false;
        if (current === generation) resetConsents();
      }
    });
    const pairPanel = node('details', 'advanced-accordion',
      node('summary', '', routeLabel('title')), hint(routeLabel('scope')), routeOrder,
      node('label', '', routeLabel('service'), routeHost), node('div', 'button-row', routeSwap, routeReview));
    pairPanel.id = 'vpn-two-hop';
    routeHost.addEventListener('input', policyChanged);
    function updatePair(confirmed) {
      const ready = compatibleRoute();
      routeOrder.replaceChildren(...(ready ? routeSummary().map(hint) : []));
      routeSwap.disabled = !ready;
      routeReview.disabled = !ready || !confirmed || !routeHost.value?.trim();
    }
    const splitText = key => uiLabel('splitTun.' + key);
    function tunPanel(useDefault) {
      const label = key => useDefault ? uiLabel('defaultTun.' + key) : splitText(key);
      const platform = node('select');
      platform.autocomplete = 'off';
      platform.append(new Option('Linux', 'linux'), new Option('macOS', 'macos'), new Option('Windows', 'windows'));
      if (windows) platform.value = 'windows';
      const platformNote = hint('');
      const ipv6 = useDefault ? checkbox(label('ipv6')) : null;
      const ipv6Note = useDefault ? hint(label('ipv6Required')) : null;
      const scopeNote = hint(label('scope'));
      let ipv6Owner;
      if (ipv6) ipv6.input.addEventListener('change', policyChanged);
      function platformLabel(key) {
        return uiLabel((platform.value === 'windows' ? 'windowsTun.' : 'macTun.') + key);
      }
      function describePlatform() {
        platformNote.hidden = platform.value === 'linux';
        platformNote.textContent = platformNote.hidden ? '' : platformLabel(useDefault ? 'dns' : 'split');
      }
      describePlatform();
      platform.addEventListener('change', () => {
        if (ipv6) ipv6.input.checked = false;
        describePlatform();
        policyChanged();
      });
      const resolver = node('input');
      const dnsTarget = useDefault ? null : node('input');
      const destinations = useDefault ? null : node('textarea');
      for (const field of [resolver, dnsTarget, destinations].filter(Boolean)) {
        Object.assign(field, {required:true, autocomplete:'off', spellcheck:false});
        field.addEventListener('input', policyChanged);
      }
      if (destinations) destinations.rows = 3;
      function ready() {
        return !!status.core.ok && selected.size === 1 && !application.active() &&
          !byCountry.input.checked && !restrict.input.checked && budget.value === '' &&
          !!resolver.value.trim() && (useDefault ? [...selected.keys()][0].scheme === 'https' :
            !!dnsTarget.value.trim() && !!destinations.value.trim());
      }
      function selection() {
        const request = {action:useDefault ? 'default-tun-export' : 'split-tun-export',
          step:'review', selection:[...selected.values()], confirm:true, upstream_ip:resolver.value.trim(),
          target:platform.value};
        if (ipv6?.input.checked && !ipv6.input.disabled) request.ipv6_tcp = true;
        if (!useDefault) {
          request.dns_ip = dnsTarget.value.trim();
          request.targets = destinations.value.trim().split(/\r?\n/).map(x => x.trim());
        }
        return confirmed(request);
      }
      function validate(doc, body, credentials) {
        const equal = (left, right) => JSON.stringify(left) === JSON.stringify(right);
        const rules = body.ipv6_tcp ? ['NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
          'AND,((NETWORK,TCP),(IP-CIDR6,2000::/3,no-resolve)),Personal',
          'IP-CIDR6,::/0,REJECT,no-resolve', 'NETWORK,TCP,Personal', 'MATCH,REJECT'] :
          useDefault ? ['NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve',
          'DST-PORT,53,REJECT', 'NETWORK,TCP,Personal', 'MATCH,REJECT'] :
          ['NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
            ...body.targets.map(ip => 'IP-CIDR,' + ip + '/32,Personal,no-resolve'), 'MATCH,REJECT'];
        if (!doc.tun.enable || doc['allow-lan'] !== false || doc.proxies.length !== 1 ||
            ['external-controller', 'secret', 'mixed-port', 'authentication', 'proxy-providers'].some(key => key in doc) ||
            doc.proxies.some(p => 'username' in p || 'password' in p) !== credentials ||
            !doc.dns.enable || !equal(doc.dns.fallback, []) || !equal(doc.rules, rules)) throw new Error();
        if (body.target === 'macos') {
          if ('device' in doc.tun || doc.tun['dns-mode'] !== (useDefault ? 'native' : 'disabled')) throw new Error();
        } else if (body.target === 'windows') {
          if (doc.tun.device !== 'pwbtun0' || doc.tun['strict-route'] !== useDefault ||
              doc.tun['dns-mode'] !== (useDefault ? 'hijack' : 'disabled')) throw new Error();
        } else if (body.target !== 'linux' || doc.tun.device !== 'pwbtun0' || 'dns-mode' in doc.tun) {
          throw new Error();
        }
        const upstream = useDefault ? 'https://' + body.upstream_ip + '/dns-query#Personal' :
          'tls://' + body.upstream_ip + ':853';
        for (const key of ['nameserver', 'default-nameserver', 'direct-nameserver', 'proxy-server-nameserver']) {
          if (!equal(doc.dns[key], [upstream])) throw new Error();
        }
        if (useDefault) {
          const proxy = doc.proxies[0];
          if (doc.ipv6 !== true || doc.dns.ipv6 !== !!body.ipv6_tcp ||
              (body.ipv6_tcp ? doc.dns['fake-ip-range6'] !== 'fdfe:dcba:9876::1/64' :
                'fake-ip-range6' in doc.dns) ||
              proxy.type !== 'http' || proxy.tls !== true || proxy['skip-cert-verify'] !== false ||
              !doc.tun['auto-route'] || !doc.tun['strict-route'] || 'route-address' in doc.tun ||
              !equal(doc.tun['dns-hijack'], ['any:53', 'tcp://any:53'])) throw new Error();
        } else {
          const dns = body.dns_ip.includes(':') ? '[' + body.dns_ip + ']' : body.dns_ip;
          const routes = [body.dns_ip + (dns === body.dns_ip ? '/32' : '/128'), ...body.targets.map(ip => ip + '/32')];
          if (!equal(doc.tun['route-address'], routes) ||
              !equal(doc.tun['dns-hijack'], ['udp://' + dns + ':53'])) throw new Error();
        }
      }
      const save = button(label('review'), async () => {
        if (current !== generation || controls.inert || save.disabled || !ready() || !trust.input.checked) return;
        const body = selection();
        const active = () => current === generation && save.isConnected && trust.input.checked && ready() &&
          JSON.stringify(selection()) === JSON.stringify(body);
        controls.inert = restores.inert = true;
        report.replaceChildren();
        message.textContent = uiLabel('personal.working');
        try {
          const review = await post(body);
          if (!active()) return;
          if (!/^[0-9a-f]{64}$/.test(review.token) || typeof review.credentials !== 'boolean' ||
              review.expires_in !== 120 || 'content' in review) throw new Error();
          message.textContent = '';
          const prompt = [label('title'), candidateLabel([...selected.keys()][0]), label('resolver') + ' · ' + body.upstream_ip];
          if (body.ipv6_tcp) prompt.push(label('ipv6Scope'));
          if (body.target !== 'linux') prompt.push(platformNote.textContent, platformLabel('confirm'));
          if (!useDefault) prompt.push(label('dns') + ' · ' + body.dns_ip, ...body.targets);
          prompt.push(label('confirm'));
          if (!confirm(prompt.join('\n')) || !active()) return;
          if (review.credentials && (!confirm(routeLabel('passwords') + '\n\n' + title('passwordWarning')) ||
              !active())) return;
          const result = await post({...body, step:'save', token:review.token,
            ...(body.ipv6_tcp ? {confirm_ipv6:true} : {}),
            [useDefault ? 'confirm_default_route' : 'confirm_routes']:true, confirm_credentials:review.credentials});
          if (!active()) return;
          const name = (body.target === 'linux' ? '' : body.target + '-') +
            (useDefault ? 'personal-default-tun.yaml' : 'personal-split-tun.yaml');
          if (result.filename !== name || typeof result.content !== 'string') throw new Error();
          validate(JSON.parse(result.content), body, review.credentials);
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), name);
          if (active()) message.textContent = splitText('ready');
        } catch (error) {
          if (current === generation) message.textContent = error?.code === 'preview_expired' ?
            title('interrupted') : body.target === 'linux' ? label('invalid') : platformLabel('invalid');
        } finally {
          controls.inert = restores.inert = false;
          if (current === generation) resetConsents();
        }
      });
      const panel = node('details', 'advanced-accordion', node('summary', '', label('title')), scopeNote);
      panel.id = useDefault ? 'vpn-default-tun' : 'vpn-split-tun';
      panel.append(node('label', '', uiLabel('macTun.platform'), platform), platformNote);
      if (ipv6) panel.append(ipv6.label, ipv6Note);
      if (dnsTarget) panel.append(node('label', '', label('dns'), dnsTarget));
      panel.append(node('label', '', label('resolver'), resolver));
      if (destinations) panel.append(node('label', '', label('targets'), destinations));
      panel.append(node('div', 'button-row', save));
      if (!status.core.ok) panel.append(hint(splitText('requires')));
      return {panel, update(confirmed) {
        if (ipv6) {
          const item = selected.size === 1 ? selected.keys().next().value : null;
          const enabled = item?.scheme === 'https' && item.verified_ipv6 === true;
          if (!enabled || item !== ipv6Owner) ipv6.input.checked = false;
          ipv6Owner = item;
          ipv6.input.disabled = !enabled;
          ipv6Note.hidden = enabled;
          scopeNote.textContent = label(ipv6.input.checked ? 'ipv6Scope' : 'scope');
        }
        save.disabled = !confirmed || !ready();
      }};
    }
    const splitTun = tunPanel(false), defaultTun = tunPanel(true);
