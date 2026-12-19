  function macosTunPanel(current) {
    const label = key => uiLabel('macStatus.' + key);
    const service = key => uiLabel('windowsTun.' + key);
    const route = key => uiLabel('windowsRoutes.' + key);
    const names = {once:service('status'), after_start:label('after_start'), after_stop:label('after_stop')};
    const message = hint('');
    message.setAttribute('role', 'status');
    const choices = Object.keys(names).map(mode => button(names[mode], () => run(mode)));
    const cancel = button(uiLabel('pacPort.cancel'), () => stop(uiLabel('sshPort.batchCancelled')));
    cancel.hidden = true;
    const panel = node('details', 'advanced-accordion', node('summary', '', label('title')),
      hint(label('scope')), node('div', 'button-row', ...choices, cancel), message);
    panel.id = 'vpn-macos-tun';
    const visible = () => current === generation && panel.open && panel.isConnected &&
      !document.hidden && panel.getClientRects().length > 0;
    const request = (body, timeoutMs) => api('/api/macos-tun', body, {timeoutMs});
    const revoke = token => request({action:'cancel', token}, 2000).catch(() => {});
    let active;
    function stop(text) {
      const job = active;
      active = null;
      if (job?.token) revoke(job.token);
      cancel.hidden = true;
      for (const control of choices) control.disabled = false;
      message.textContent = text;
    }
    function describe(state, mode) {
      const routes = {utun:'utun', other:route('other'), no_route:route('no_route'),
        unknown:route('unknown'), blocked:uiLabel('personal.blocked')};
      const jobs = {running:service('running'), stopped:uiLabel('traffic.stopped'), missing:route('missing'),
        transition:service('transition'), changed:route('changed'), unknown:route('unknown'), unexpected:label('changed')};
      const cores = {matched:label('matched'), not_checked:route('not_checked'), changed:route('changed'),
        unexpected:label('changed'), unknown:route('unknown')};
      const dns = {same_utun:label('shared'), other:route('other'), scoped:label('scoped'),
        unscoped:label('unscoped'), no_server:route('no_server'), unknown:route('unknown')};
      const lines = [label('signed'), 'launchd · ' + jobs[state.service], 'Mihomo · ' + cores[state.core],
        'IPv4 · ' + routes[state.ipv4], 'IPv6 · ' + routes[state.ipv6], 'DNS · ' + dns[state.dns]];
      if (state.signatures_verified !== true || state.protection_verified !== false ||
          state.ownership_verified !== false || state.installed_profile_verified !== false ||
          [state.done,state.matched_twice,state.shared_utun,state.desktop_approval_present,
           state.local_checks_match].some(value => typeof value !== 'boolean') ||
          !Object.hasOwn(jobs, state.service) || !Object.hasOwn(cores, state.core) ||
          !Object.hasOwn(routes, state.ipv4) || !Object.hasOwn(routes, state.ipv6) || !Object.hasOwn(dns, state.dns))
        throw new Error();
      const both = state.ipv4 === 'utun' && state.ipv6 === 'utun';
      const running = state.service === 'running' && state.core === 'matched' && state.shared_utun;
      const stopped = state.service === 'stopped' && state.core === 'not_checked' &&
        [state.ipv4,state.ipv6].every(value => ['other','no_route'].includes(value));
      if ((state.shared_utun && !both) || state.local_checks_match !== running ||
          (state.matched_twice && (!state.done || mode === 'once' ||
            !(mode === 'after_start' ? running : stopped)))) throw new Error();
      if (!state.desktop_approval_present) lines.push(label('standalone'));
      if (both) lines.push(label(state.shared_utun ? 'shared' : 'different'));
      if (state.hint === 'check_local_tools') lines.push(label('access'));
      else if (state.service === 'missing') lines.push(label('installation'));
      else if (state.service === 'running' && !state.shared_utun) lines.push(route('review_both_routes'));
      if (state.matched_twice) lines.push(label('stable'));
      return lines.join(' · ');
    }
    async function run(mode) {
      if (active || !visible() || !confirm([names[mode], label('ask'), label('scope')].join('\n\n'))) return;
      const job = active = {};
      const live = () => active === job && visible();
      const start = performance.now(), until = Date.now() + 30000;
      const left = () => Math.ceil(Math.min(until - Date.now(), 30000 - (performance.now() - start)));
      for (const control of choices) control.disabled = true;
      cancel.hidden = false;
      let last = '';
      message.textContent = uiLabel('personal.working');
      try {
        const {token} = await request({action:'begin', mode, confirm:true}, 30000);
        if (typeof token !== 'string' || !/^[0-9a-f]{32}$/.test(token)) throw new Error();
        job.token = token;
        if (!live()) {
          job.token = null;
          return revoke(token);
        }
        while (live() && left() > 0) {
          const state = await request({action:'read', token}, Math.max(1, left()));
          if (!live()) return;
          if (left() <= 0) break;
          last = describe(state, mode);
          if (state.done) {
            job.token = null;
            return stop(last);
          }
          message.textContent = last + ' ' + service('watching');
          await new Promise(resolve => setTimeout(resolve, Math.min(1000, left())));
        }
        if (live()) stop(last + ' ' + service('timedOut'));
      } catch (error) {
        if (!live()) return;
        if (error.status) job.token = null;
        if (left() <= 0 || error.code === 'timed_out') stop(last + ' ' + service('timedOut'));
        else if (['ordinary_user_required','access_denied'].includes(error.code)) stop(label('access'));
        else if (['changed_file','unsafe_path','unsafe_installation'].includes(error.code)) stop(label('changed'));
        else if (['signature_unverified','desktop_signature_unverified','missing_installation'].includes(error.code))
          stop(label('installation'));
        else stop(service('unknown'));
      } finally {
        if (active === job) stop('');
      }
    }
    cancelMac = () => stop('');
    panel.addEventListener('toggle', () => { if (!panel.open) stop(''); });
    return panel;
  }
  function windowsTunPanel(current) {
    const label = key => uiLabel('windowsTun.' + key);
    const route = key => uiLabel('windowsRoutes.' + key);
    const postService = (data, timeoutMs = 35000) => api('/api/windows-tun', data, {timeoutMs});
    const message = hint('');
    message.setAttribute('role','status');
    const actions = node('div', 'button-row');
    const refresh = button(label('status'), () => run());
    const panel = node('details', 'advanced-accordion',
      node('summary', '', label('title')), hint(label('scope')), refresh, message, actions);
    panel.id = 'vpn-windows-tun';
    let sequence = 0;
    const visible = () => current === generation && panel.open && panel.isConnected &&
      !document.hidden && panel.getClientRects().length > 0;

    function describe(state) {
      const lines = [label(state.state)];
      if (state.failed) {
        const code = state.service_code;
        if (Number.isInteger(code) && code >= 1 && code <= 10) {
          const key = [null, 'unavailable', 'unavailable', 'adapterError', 'coreError', 'coreError',
            'coreError', 'guardError', 'guardError', 'guardError', 'gatewayError'][code];
          lines.push(label(key) + ' (SCM ' + code + ')');
        } else lines.push(label(state.crashed ? 'crash' : 'unavailable'));
      }
      if (state.resume) lines.push(label('resume'));
      if (state.state === 'stopped' && !state.actions.includes('start')) lines.push(label('held'));
      return lines;
    }

    async function run(action, review) {
      if (refresh.disabled || !visible()) return;
      if (action) {
        const warning = label(action === 'start' ? 'confirmStart' : 'confirmStop');
        if (!confirm([warning, review.resume ? label('resume') : '', label('observe'), route('scope')]
            .filter(Boolean).join('\n\n'))) return;
      }
      const job = ++sequence, view = visibility;
      const live = () => job === sequence && view === visibility && visible();
      refresh.disabled = true;
      actions.replaceChildren();
      message.textContent = uiLabel('personal.working');
      let until, started, lastCheck = '';
      const remaining = () => Math.min(until - Date.now(), 30000 - (performance.now() - started));
      try {
        if (action) {
          const result = await postService({action, token:review.token, confirm:true});
          if (!live()) return;
          if (result.queued !== action) throw new Error();
          started = performance.now();
          until = Date.now() + 30000;
        }
        let previous = '', state;
        for (let attempt = 0; live(); attempt++) {
          let report;
          if (action) {
            // Only confirmed, local reads repeat. A manual status check replaces the watch.
            refresh.disabled = false;
            await new Promise(resolve => setTimeout(resolve, Math.min(attempt ? 1000 : 350, remaining())));
            if (!live()) return;
            if (remaining() <= 0) throw new Error();
            refresh.disabled = true;
            try {
              report = await api('/api/personal/vpn-preview', {action:'windows-status', confirm:true},
                {timeoutMs:Math.max(1, Math.ceil(remaining()))});
            } catch (error) {
              if (error.status !== 409 || error.code !== 'busy') throw error;
              previous = '';
              continue;
            }
            if (!live()) return;
            if (remaining() <= 0 || report.ownership_verified !== false || report.protection_verified !== false ||
                typeof report.local_checks_match !== 'boolean') throw new Error();
          }
          state = await postService({action:'status'}, action ? Math.max(1, Math.ceil(remaining())) : 35000);
          if (!live()) return;
          if ((action && remaining() <= 0) || !['active','stopped','transition'].includes(state.state) ||
              state.protection_verified !== false || !Array.isArray(state.actions)) throw new Error();
          const lines = describe(state);
          if (!action) {
            message.textContent = lines.join(' ');
            break;
          }
          const {interface:link, ipv4, ipv6} = report;
          const ready = state.state === 'active' && report.local_checks_match && link === 'up' &&
            ipv4 === 'adapter' && ipv6 === 'adapter';
          const stopped = state.state === 'stopped';
          const adapterGone = ['inactive','missing'].includes(link) &&
            [ipv4, ipv6].every(value => ['other','no_route','uncompared'].includes(value));
          const sample = JSON.stringify([state.state, link, ipv4, ipv6]);
          const stable = state.unchanged === true && sample === previous;
          previous = sample;
          const done = stable && (stopped ? state.failed || action === 'start' || adapterGone :
            action === 'start' && ready);
          if (state.state === 'active') lines[0] = label('running');
          if (state.state === 'transition') lines[0] = uiLabel('personal.working');
          lines.push('pwbtun0 · ' + route(link), 'IPv4 · ' + route(ipv4) + ' · IPv6 · ' + route(ipv6));
          if (ready && done) lines.push(route('verify_ownership_and_traffic_separately'), route('scope'));
          else if (report.hint === 'check_ip_helper') lines.push(route('check_ip_helper'));
          else if (state.state === 'active' && action === 'start' && !ready) lines.push(label('reconnecting'));
          if (done && stopped && action === 'start' && !state.failed) lines.push(label('unavailable'));
          lastCheck = lines.join(' ');
          if (!done) lines.push(label('watching'));
          message.textContent = lines.join(' ');
          if (done) break;
        }
        if (live() && /^[0-9a-f]{64}$/.test(state.token)) {
          for (const op of ['start','stop']) {
            if (state.actions.includes(op)) actions.append(button(label(op), () => run(op, state)));
          }
        }
      } catch (error) {
        if (live()) {
          if (error.code === 'preview_expired') message.textContent = title('restoreExpired');
          else if (until && remaining() <= 0) message.textContent = [lastCheck, label('timedOut')].join(' ');
          else message.textContent = label('unknown') + ' ' + label('unavailable');
        }
      } finally {
        if (job === sequence) {
          refresh.disabled = false;
          if (view !== visibility || !visible()) message.textContent = label('unknown');
        }
      }
    }
    panel.addEventListener('toggle', () => {
      sequence++;
      refresh.disabled = false;
      actions.replaceChildren();
      message.textContent = '';
      if (panel.open) run();
    });
    return panel;
  }
  function linuxTunPanel(current) {
    const label = key => uiLabel('linuxTun.' + key);
    const postLinux = data => api('/api/linux-tun', data, {timeoutMs:30000});
    const message = hint('');
    message.setAttribute('role','status');
    const actions = node('div', 'button-row');
    const refresh = button(label('status'), () => run());
    const panel = node('details', 'advanced-accordion',
      node('summary', '', label('title')), hint(label('scope')), refresh, message, actions);
    panel.id = 'vpn-linux-tun';
    const prompts = {start:'confirmStart', stop:'confirmStop', release:'confirmRelease',
      homeStart:'confirmHomeStart', homeStop:'confirmHomeStop'};
    const visible = () => current === generation && panel.open && panel.isConnected;
    const complete = (action, state) => {
      const home = state.home_unit;
      if (action === 'start') return state.core === 'failed' ||
        (state.ready && (!home || home === 'active' || home === 'failed'));
      if (action === 'stop') return state.core === 'stopped' && state.interface === 'missing' &&
        (!home || home === 'stopped' || home === 'failed');
      if (action === 'homeStart') return home === 'active' || home === 'failed';
      if (action === 'homeStop') return home === 'stopped' || home === 'failed';
      if (action === 'release') return state.guard_unit === 'stopped';
      return true;
    };
    async function run(action, token, sharing) {
      if (refresh.disabled || !visible()) return;
      const prompt = action === 'start' && sharing ? 'confirmHomeTunnel' : prompts[action];
      if (action && !confirm(label(prompt))) return;
      refresh.disabled = true;
      actions.replaceChildren();
      message.textContent = uiLabel('personal.working');
      try {
        if (action) {
          const result = await postLinux({action, token, confirm:true});
          if (result.queued !== action) throw new Error();
        }
        let state;
        for (let attempt = 0; visible() && attempt < 12; attempt++) {
          if (action) await new Promise(resolve => setTimeout(resolve, attempt === 0 ? 300 : 1000));
          if (!visible()) return;
          state = await postLinux({action:'status'});
          if (complete(action, state)) break;
        }
        if (!visible()) return;
        const idle = state.core === 'stopped' && state.guard_unit === 'stopped';
        message.textContent = label(state.ready ? 'active' : state.guard_unit === 'active' ? 'held' :
          idle ? 'idle' : 'missing');
        if (state.home_unit) {
          const key = state.home_unit === 'active' && state.ready ? 'homeActive' :
            state.home_unit === 'stopped' ? 'homeOff' : 'homeError';
          message.textContent += ' ' + label(key);
        }
        if (state.release_managed === true) message.textContent += ' ' + label('managed');
        if (action && (!complete(action, state) || state.core === 'failed')) {
          message.textContent += ' ' + label('failed');
        }
        if (/^[0-9a-f]{64}$/.test(state.token) && Array.isArray(state.actions)) {
          for (const op of ['start','stop','homeStart','homeStop','release']) {
            if (state.actions.includes(op)) actions.append(button(label(op), () => run(op, state.token, state.home_unit)));
          }
        }
      } catch {
        if (visible()) message.textContent = label('failed');
      } finally {
        refresh.disabled = false;
      }
    }
    panel.addEventListener('toggle', () => {
      actions.replaceChildren();
      if (panel.open) run();
    });
    return panel;
  }
  function offerInstalledTunnel(current) {
    const label = key => uiLabel('tunSession.' + key);
    const status = hint(label('scope'));
    status.setAttribute('role', 'status');
    const controls = node('div', 'button-row');
    const active = () => current === generation && controls.isConnected;
    const show = button(label('show'), async () => {
      if (!active() || show.disabled || document.hidden || !confirm(label('confirm'))) return;
      show.disabled = true;
      status.textContent = uiLabel('personal.working');
      try {
        const answer = await api('/api/tun-session', {action:'enable', confirm:true}, {timeoutMs:65000});
        if (!active()) return;
        if (answer.enabled === false) {
          status.textContent = label('cancelled');
          return;
        }
        const choices = {linux:['linuxTun', linuxTunPanel], win32:['windowsTun', windowsTunPanel],
          darwin:['macosTun', macosTunPanel]};
        if (answer.enabled !== true || !Object.hasOwn(choices, answer.platform)) throw new Error();
        const [key, makePanel] = choices[answer.platform];
        delete anchor.dataset.tunSession;
        anchor.dataset[key] = '1';
        const panel = makePanel(current);
        controls.replaceWith(panel);
        panel.querySelector('summary')?.focus();
      } catch {
        if (active()) status.textContent = label('failed');
      } finally {
        if (active()) show.disabled = false;
      }
    });
    controls.append(show, status);
    return controls;
  }
