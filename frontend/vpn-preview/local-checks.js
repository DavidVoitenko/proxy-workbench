  function platformPanel(owner) {
    const input = node('input'), output = node('div');
    input.type = 'file';
    input.accept = '.json';
    output.setAttribute('role','status');
    let revision = 0;
    const analyze = button(evidence('read'), async () => {
      const ticket = ++revision;
      const current = () => owner === generation && ticket === revision;
      analyze.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const document = await read(input, 1024 * 1024);
        if (!current()) return;
        const report = await post({action:'platform-evidence', document});
        if (!current()) return;
        if (report.verdict === 'invalid_input') {
          output.replaceChildren(hint(evidence('invalid')));
          return;
        }
        const result = {failure_signal:'platformProblem', baseline_closed:'platformOK', gaps:'platformGaps'};
        output.replaceChildren(node('strong','',title(result[report.verdict])), hint(title('testTotals')));
        for (const [platform, name] of [['windows','Windows'],['macos','macOS'],['linux','Linux']]) {
          const row = report.baseline[platform];
          output.append(hint(name + ' · ' + row.closed + ' / ' + row.total));
        }
        if (report.gaps.length) {
          const gaps = node('details', '', node('summary', '', title('missingTests') + ' · ' + report.gaps.length));
          for (const row of report.gaps) gaps.append(hint(row.os + ' · ' + row.condition + ' · ' + row.reason));
          output.append(gaps);
        }
        output.append(hint(evidence('noTunnel')), button(evidence('download'), async () => {
          if (!current()) return;
          try {
            const file = new Blob([JSON.stringify(report, null, 2)], {type:'application/json'});
            await saveAsFallback(file, 'vpn-platform-checks.json');
          } catch {
            if (current()) output.append(hint(uiLabel('comparison.saveFailed')));
          }
        }));
      } catch {
        if (current()) output.replaceChildren(hint(evidence('invalid')));
      } finally {
        if (current()) analyze.disabled = false;
      }
    });
    analyze.disabled = true;
    input.addEventListener('change', () => {
      revision++;
      output.replaceChildren();
      analyze.disabled = !input.files.length;
    });
    return node('details', 'advanced-accordion', node('summary','',title('platformReview')),
      hint(title('platformHint')), node('label','',node('span','',title('platformFile')), input), analyze, output);
  }
  function activityPanel(owner) {
    const output = node('div');
    output.setAttribute('role','status');
    const time = stamp => stamp === null ? '—' : new Date(1000 * stamp).toLocaleString(lang);
    const show = button(title('showActivity'), async () => {
      show.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const data = await post({action:'activity'});
        if (owner !== generation || !output.isConnected) return;
        output.replaceChildren();
        if (data.clock_rollback) output.append(hint(title('clockWarning')));
        if (data.truncated) output.append(hint(title('logTruncated')));
        if (data.unknown_denials) output.append(hint(title('otherRefusals') + ' · ' + data.unknown_denials));
        if (!data.entries.length) output.append(hint(title('noActivity')));
        for (const item of data.entries) {
          const state = title('grant_' + item.state);
          const row = node('details', '', node('summary','',item.label + ' · ' + state +
            ' · ' + title('sentCount') + ' ' + item.sent + ' · ' + title('refusals') + ' ' + item.denied));
          row.append(hint(title('sentTime') + ' · ' + time(item.last_sent_at)));
          if (item.last_denial) row.append(hint(title('lastRefusal') + ' · ' +
            time(item.last_denied_at) + ' · ' + title('grant_' + item.last_denial)));
          if (!item.history_complete && !data.truncated) row.append(hint(title('logTruncated')));
          output.append(row);
        }
      } catch {
        if (owner === generation) output.replaceChildren(hint(title('failed')));
      } finally {
        show.disabled = false;
      }
    });
    return node('details', 'advanced-accordion', node('summary','',title('activity')),
      hint(title('logNote')), show, output);
  }
  function windowsRoutes(owner, panel) {
    const label = (key, values) => uiLabel('windowsRoutes.' + key, values);
    const targets = node('textarea');
    Object.assign(targets, {rows:3, autocomplete:'off', spellcheck:false});
    const output = node('div');
    output.setAttribute('role', 'status');
    const both = button(label('both'), () => check(false));
    const split = button(label('split'), () => check(true));
    split.disabled = true;
    targets.addEventListener('input', () => {
      output.replaceChildren();
      split.disabled = !targets.value.trim();
    });
    async function check(selected) {
      if (owner !== generation || both.disabled || (selected && split.disabled)) return;
      const body = {action:'windows-status', confirm:true};
      if (selected) {
        const lines = targets.value.trim().split(/\r?\n/, 257).map(line => line.trim());
        if (targets.value.length > 8192 || lines.length > 256 || new Set(lines).size !== lines.length ||
            lines.some(line => !/^(?:\d{1,3}\.){3}\d{1,3}$/.test(line))) {
          output.replaceChildren(hint(label('targets')));
          return;
        }
        body.targets = lines;
      }
      if (!confirm(label(selected ? 'split' : 'both') + '\n\n' + label('ask') + '\n' + label('scope'))) return;
      both.disabled = split.disabled = targets.readOnly = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const report = await post(body);
        if (owner !== generation) return;
        if (report.ownership_verified !== false || report.protection_verified !== false ||
            typeof report.local_checks_match !== 'boolean' || (selected &&
            (report.checked !== body.targets.length || !Number.isInteger(report.matched) ||
             report.matched < 0 || report.matched > report.checked))) throw new Error();
        const routes = selected ? label('count', {matched:fmt(report.matched), checked:fmt(report.checked)}) :
          'IPv4 · ' + label(report.ipv4) + ' · IPv6 · ' + label(report.ipv6);
        output.replaceChildren(hint('pwbtun0 · ' + label(report.interface) + ' · DNS · ' + label(report.dns)),
          hint(routes), hint(label(report.hint)), hint(label('scope')));
      } catch (error) {
        if (owner === generation) output.replaceChildren(hint(error?.code === 'invalid_targets' ?
          label('targets') : title('localRoutesFailed')));
      } finally {
        both.disabled = targets.readOnly = false;
        split.disabled = !targets.value.trim();
      }
    }
    panel.append(both, node('label', '', label('targets'), targets), split, output);
  }
  function localRoutesPanel(owner, windows) {
    const output = node('div');
    output.setAttribute('role', 'status');
    const check = button(title('localRoutes'), async () => {
      if (owner !== generation || check.disabled || !confirm(title('localRoutesConfirm') + ' ' + uiLabel('routes.windows'))) return;
      check.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const report = await post({action:'local-routes', confirm:true});
        if (owner !== generation) return;
        const status = {conflict_signal:evidence('conflict'), review_needed:title('localRoutesReview'),
          incomplete:evidence('unknown')};
        if (report.version !== 1 || report.can_enable_tunnel !== false || report.complete !== false ||
            !Object.hasOwn(status, report.verdict)) {
          output.replaceChildren(hint(title('localRoutesFailed')));
          return;
        }
        const counts = report.counts;
        output.replaceChildren(node('strong', '', status[report.verdict]),
          hint('IPv4 · ' + fmt(counts.ipv4_routes) + ' · IPv6 · ' + fmt(counts.ipv6_routes)));
        for (const finding of report.findings) {
          const info = finding.help?.[lang] || finding.help.en;
          const steps = node('ol');
          for (const step of info.steps) steps.append(node('li', '', step));
          const suffix = finding.count == null ? '' : ' × ' + fmt(finding.count);
          output.append(node('details', '', node('summary', '', info.title + suffix), hint(info.cause), steps));
        }
      } catch {
        if (owner === generation) output.replaceChildren(hint(title('localRoutesFailed')));
      } finally {
        check.disabled = false;
      }
    });
    check.id = 'vpn-local-routes';
    const panel = node('div', '', check, hint(title('localRoutesScope')), output);
    if (windows) windowsRoutes(owner, panel);
    return panel;
  }
  function zoneVerdict(report) {
    if (report?.verdict === 'match') return title('zoneMatch');
    if (report?.verdict === 'mismatch') return title('zoneMismatch');
    if (report?.reason === 'invalid_expected') return title('zoneInvalid');
    return evidence('unknown');
  }
  function timeZonePanel(owner) {
    const expected = node('input');
    expected.type = 'text';
    expected.autocomplete = 'off';
    expected.spellcheck = false;
    expected.placeholder = 'Europe/Berlin';
    expected.maxLength = 128;
    const message = hint('');
    message.setAttribute('role','status');
    let revision = 0;
    expected.addEventListener('input', () => {
      revision++;
      message.textContent = '';
    });
    const check = button(title('zoneCheck'), async () => {
      if (owner !== generation || check.disabled) return;
      const name = expected.value.trim();
      message.textContent = '';
      if (!name) {
        message.textContent = title('zoneInvalid');
        return;
      }
      if (!confirm(title('zoneConsent'))) return;
      const seq = ++revision;
      check.disabled = true;
      try {
        const date = new Date();
        const reading = {
          consent:true, expected:name, observed:Intl.DateTimeFormat().resolvedOptions().timeZone,
          captured_at:Math.floor(date.getTime()/1000), offset_minutes:-date.getTimezoneOffset()
        };
        const report = await post({action:'timezone', reading});
        if (owner === generation && seq === revision) message.textContent = zoneVerdict(report);
      } catch {
        if (owner === generation && seq === revision) message.textContent = evidence('unknown');
      } finally { check.disabled = false; }
    });
    const section = node('div', 'vpn-timezone', node('label', '', title('zoneExpected'), expected), check, message);
    return section;
  }
  function phaseLabel(state, count) {
    if (state === 'addresses') return t('batchMarks.addresses') + ' · ' + count;
    if (state === 'blocked') return uiLabel('personal.blocked');
    if (state === 'unavailable') return uiLabel('personal.unavailable');
    return uiLabel('observeDesk.missing');
  }
  function evidencePanel(owner, paired = false) {
    const box = node('details', 'advanced-accordion', node('summary', '', evidence(paired ? 'pair' : 'title')),
      hint(evidence(paired ? 'bound' : 'description')));
    const output = node('div');
    output.setAttribute('role','status');
    const messages = {incomplete:'unknown', review_needed:'unknown', not_supplied:'unknown',
      invalid_input:'invalid', no_leak_observed:'success', leak_signal:'failure',
      conflict_signal:'conflict', no_conflict_observed:'consistent'};
    let revision = 0;
    function file(key, accept, browser = false) {
      const input = node('input');
      input.type = 'file';
      input.accept = accept;
      input.addEventListener('change', () => {
        revision++;
        output.replaceChildren();
        analyze.disabled = paired ? !parts.every(part => part.files.length) :
          !(leaks.files.length || conflicts.files.length);
      });
      const caption = browser ? evidence(key) + ' · ' + uiLabel('observeDesk.external') : evidence(key);
      box.append(node('label', '', node('span', '', caption), input));
      return input;
    }
    const parts = paired ? ['before','after','policy'].map(key => file(key,'.json')) : [];
    const browser = paired ? ['before','after'].map(key => file(key,'.json',true)) : [];
    const leaks = paired ? null : file('leaks', '.json');
    const conflicts = paired ? null : file('conflicts', '.txt,.json,.log');
    const analyze = button(evidence('read'), async () => {
      const ticket = ++revision;
      analyze.disabled = true;
      output.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const [left, right, policy, rtcBefore, rtcAfter] = await Promise.all(paired ?
          [...parts, ...browser].map(part => read(part,65536)) :
          [read(leaks,65536),read(conflicts,524288)]);
        if (owner !== generation || ticket !== revision) return;
        const request = paired ? {action:'paired-evidence',before:left,after:right,policy} :
          {action:'evidence',leaks:left,conflicts:right};
        if (rtcBefore) request.webrtc_before = rtcBefore;
        if (rtcAfter) request.webrtc_after = rtcAfter;
        const report = await post(request);
        if (ticket !== revision || owner !== generation) return;
        const checks = report.checks;
        output.replaceChildren();
        for (const [key, supplied] of [['leaks', left], ['conflicts', !paired && right]]) {
          if (!supplied) continue;
          const item = checks[key];
          output.append(node('strong','',evidence(key)));
          if (item.address_kind === 'documentation_only') output.append(hint(evidence('demo')));
          output.append(hint(evidence(messages[item.code] || 'unknown')));
          if (item.reason) output.append(hint(item.reason));
          if (item.timezone) output.append(hint(zoneVerdict(item.timezone)));
          for (const [name, check] of Object.entries(item.channels || {})) {
            const label = {ipv4:'IPv4',ipv6:'IPv6',dns:'DNS',webrtc:'WebRTC'}[name];
            const state = {passed:'success',failed:'failure',unknown:'unknown'}[check.state];
            output.append(hint(label + ' · ' + evidence(state) + ' · ' + check.code));
            if (paired && check.before_state && check.after_state) {
              output.append(hint(evidence('before') + ' · ' + phaseLabel(check.before_state, check.before_count) +
                ' → ' + evidence('after') + ' · ' + phaseLabel(check.after_state, check.after_count)));
            }
          }
          for (const finding of item.findings || []) {
            const info = finding.help?.[lang];
            const count = finding.code + ' × ' + finding.count;
            if (!info) {
              output.append(hint(count));
              continue;
            }
            const steps = node('ol');
            for (const step of info.steps) steps.append(node('li','',step));
            output.append(node('details','',node('summary','',info.title + ' · ' + count),hint(info.cause),steps));
          }
        }
        output.append(hint(evidence('noTunnel')),button(evidence('download'), async () => {
          if (owner !== generation || ticket !== revision) return;
          try {
            const file = new Blob([JSON.stringify(report,null,2)],{type:'application/json'});
            await saveAsFallback(file,'vpn-evidence.json');
          } catch { output.append(hint(uiLabel('comparison.saveFailed'))); }
        }));
      } catch {
        if (owner === generation && ticket === revision) output.replaceChildren(hint(evidence('invalid')));
      } finally {
        if (ticket === revision) analyze.disabled = false;
      }
    });
    analyze.disabled = true;
    box.append(analyze,output);
    return box;
  }
