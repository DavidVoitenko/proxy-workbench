(() => {
  'use strict';
  const anchor = document.getElementById('vpn-preview');
  if (!anchor) return;
  const text = key => uiLabel('vpn.trust' + key);
  const planText = key => uiLabel('trustPlan.' + key);
  const portText = key => uiLabel('trustPort.' + key);
  const live = key => uiLabel('trustLive.' + key);
  const mac = key => uiLabel('trustMac.' + key);
  const windows = key => uiLabel('trustWindows.' + key);
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  const root = node('section', 'card');
  root.id = 'network-trust';
  anchor.after(root);
  const panel = node('details', 'advanced-accordion');
  const title = node('summary');
  const content = node('div');
  const message = node('p', 'hint');
  message.setAttribute('role', 'status');
  panel.append(title, content, message);
  root.append(panel);
  let epoch = 0, pending = false, lastView = null;
  function button(caption, fn) {
    const control = node('button', 'button light', caption);
    control.type = 'button';
    control.addEventListener('click', fn);
    return control;
  }
  const hint = value => node('p', 'hint', value);
  const medium = value => value === 'cellular' ? portText('mobile') : value === 'wifi' ? 'Wi-Fi' : 'Ethernet';
  const rule = value => text(value === 'optional' ? 'Optional' : 'Blocked');
  function describe(state) {
    if (state.port?.native_return && Number.isInteger(state.port.number))
      return text('Trusted') + ' · 127.0.0.1:' + state.port.number;
    if (['macos', 'windows'].includes(state.live_platform) && state.observer !== 'file' &&
        (state.live_problem || state.reason === 'captive_unknown')) {
      return state.live_platform === 'windows' ? windows('unknown') : mac('unknown');
    }
    if (state.reason === 'name_only_match') return text('Mismatch');
    if (state.reason === 'offline' || state.medium === 'none') return text('Offline');
    if (state.state === 'paused') return text('Login');
    if (state.state === 'trusted') return text('Trusted');
    if (state.state === 'protect') return text('Unknown') + ' · ' + text('Required');
    return text('Waiting');
  }
  function controls(state) {
    const row = node('div', 'button-row', button(text('Refresh'), () => request({action:'status'})));
    if (!state?.observer || state.observer === 'file') {
      row.append(button(text('Observe'), () => {
        if (window.confirm(text('ObserveConfirm'))) request({action:'observe', confirm:true});
      }));
    }
    if (state?.live_available && state.observer !== 'file') {
      const watching = state.watching;
      const source = state.live_platform === 'macos' ? mac : state.live_platform === 'windows' ? windows : live;
      row.append(button(source('read'), () => {
        if (window.confirm(source('confirm'))) request({action:'observe-live', confirm:true});
      }), button(watching ? live('stop') : source('start'), () => {
        if (window.confirm(watching ? live('stopConfirm') : source('startConfirm'))) {
          request({action:watching ? 'stop-live' : 'watch-live', confirm:true});
        }
      }));
    }
    return row;
  }
  const exitName = n => n === 'home' ? portText('home') : portText('exit') + ' #' + n;
  const assignments = (port, exits) => port.networks.map((index, i) => '#' + (index + 1) + ' → ' + exitName(exits[i]));
  function networkExits(state, description, updateResume) {
    const port = state.port;
    if (port.routes?.length) {
      content.append(hint(assignments(port, port.routes).join(' · ')));
      if (port.routes.includes('home')) content.append(hint(portText('homeHint')));
      return;
    }
    if (!port.can_route) return;
    const group = node('fieldset', '', node('legend', '', portText('routeTitle')), hint(portText('homeHint')));
    const pauseHere = node('input');
    pauseHere.type = 'checkbox';
    pauseHere.autocomplete = 'off';
    const selectors = port.networks.map(index => {
      const field = node('select');
      field.autocomplete = 'off';
      const current = index === port.rule;
      if (!current) field.add(new Option(portText('routeChoose'), ''));
      for (const entry of port.exits) {
        field.add(new Option(exitName(entry.number) + ' · 127.0.0.1:' + entry.port, String(entry.number)));
      }
      field.add(new Option(exitName('home'), 'home'));
      field.disabled = current;
      if (current) field.value = String(port.exit);
      group.append(node('label', '', '#' + (index + 1) + ' ', field));
      if (current) group.append(node('label', '', pauseHere, ' #' + (index + 1) + ' ' + exitName('home')));
      return field;
    });
    const apply = button(portText('route'), () => {
      const exits = selectors.map(field => field.value === 'home' ? 'home' : Number(field.value));
      const pairs = assignments(port, exits);
      const prompt = exits.includes('home')
        ? [portText('homeConfirm'), portText('homeHint'), '127.0.0.1:' + port.number]
        : [portText('routeConfirm'), description];
      if (window.confirm([...prompt, ...pairs].join('\n'))) {
        request({action:'route-port', confirm:true, revision:state.revision, port:port.number,
          rules:port.networks, exits});
      }
    });
    const update = () => {
      selectors[port.networks.indexOf(port.rule)].value = pauseHere.checked ? 'home' : String(port.exit);
      updateResume(selectors.some(field => field.value === 'home'));
      apply.disabled = selectors.some(field => !field.value) || new Set(selectors.map(field => field.value)).size < 2;
    };
    for (const field of [...selectors, pauseHere]) field.addEventListener('change', update);
    update();
    group.append(apply);
    content.append(group);
  }
  function personalPort(state) {
    content.append(node('h3', '', portText('title')));
    const port = state.port;
    if (state.route_failed) content.append(hint(portText('routeFailed')));
    if (!port) {
      content.append(hint(portText('need')));
      return;
    }
    const parts = ['127.0.0.1:' + port.number];
    const list = (key, indices) => portText(key) + ' ' + indices.map(i => '#' + (i + 1)).join(', ');
    if (port.rule !== null) parts.push(text('Current') + ' #' + (port.rule + 1));
    if (port.mobile) parts.push(portText('available') + ' ' + portText('mobile'));
    const guestScope = all => portText(all ? 'guestAll' : 'guestHere');
    if (port.guest) parts.push(guestScope(port.all_guests));
    if (port.phone) parts.push(portText('phone'));
    if (port.routes?.[port.networks.indexOf(port.rule)] === 'home') parts.push(portText('home'));
    else if (port.exit) parts.push(portText('exit') + ' #' + port.exit);
    if (port.remaining !== null) {
      if (port.networks?.length && !port.routes?.length) parts.push(list('available', port.networks));
      if (port.auto && port.returns?.length) parts.push(list('returns', port.returns));
      parts.push(port.paused || port.phone ? t('sched.paused') : t('sched.enabled'));
      parts.push(portText(port.auto ? 'auto' : 'manual'));
      if (port.remaining > 0) parts.push(t('duration.minutes', {count: Math.ceil(port.remaining / 60)}));
    }
    const description = parts.join(' · ');
    const row = node('div', 'button-row', hint(description));
    const choices = port.can_limit ? port.choices : port.can_resume ? port.networks : [];
    const boxes = [];
    if (choices?.length > 1) {
      const group = node('fieldset', '', node('legend', '', portText(port.can_limit ? 'choose' : 'chooseReturn')));
      for (const index of choices) {
        const item = state.rules[index];
        const box = node('input');
        box.type = 'checkbox';
        box.autocomplete = 'off';
        box.checked = box.disabled = port.can_limit && index === port.rule;
        const label = ['#' + (index + 1), medium(item.medium), rule(item.vpn)];
        if (item.current) label.push(text('Current'));
        group.append(node('label', '', box, ' ' + label.join(' · ')));
        boxes.push(box);
      }
      content.append(group);
    } else if (port.can_limit && state.rules.filter(item => !item.pinned).length > 1) {
      content.append(hint(portText('choose')));
    }
    const action = key => button(portText(key), () => {
      const review = key === 'revoke' ? {revocation:port.revocation} : {revision:state.revision};
      let confirmation = portText(key + 'Confirm') + '\n' + description;
      if (key !== 'revoke' && boxes.length) {
        review.rules = choices.filter((_, i) => boxes[i].checked);
        if (!review.rules.length) return;
        review.port = port.number;
        confirmation = [portText(key + 'SetConfirm'), description,
          list(port.can_limit ? 'available' : 'returns', review.rules)].join('\n');
      }
      if (window.confirm(confirmation)) {
        request({action:key + '-port', confirm:true, ...review});
      }
    });
    if (port.can_save_exit) row.append(button(portText('saveExit'), () => {
      if (window.confirm(portText('saveExitConfirm') + '\n' + description)) {
        request({action:'save-exit', confirm:true, revision:state.revision, port:port.number});
      }
    }));
    if (port.can_limit_mobile || port.can_resume_mobile) {
      const initial = port.can_limit_mobile;
      const key = initial ? 'mobileLimit' : 'mobileResume';
      row.append(button(portText(key), () => {
        if (window.confirm(portText(key + 'Confirm') + '\n' + description)) {
          request({action:initial ? 'limit-mobile' : 'resume-mobile', confirm:true,
            revision:state.revision, port:port.number});
        }
      }));
    }
    if (port.can_limit_guest) row.append(button(portText('guestLimit'), () => {
      if (window.confirm(portText('guestLimitConfirm') + '\n' + description)) {
        request({action:'limit-guest', confirm:true, revision:state.revision, port:port.number});
      }
    }));
    if (port.can_resume_guest) {
      const scope = node('select');
      scope.autocomplete = 'off';
      scope.add(new Option(guestScope(false), 'this'));
      scope.add(new Option(guestScope(true), 'all'));
      scope.value = 'this';
      row.append(node('label', '', portText('returns') + ' ', scope), button(portText('resume'), () => {
        const prompt = [portText('guestResumeConfirm'), guestScope(scope.value === 'all'), '127.0.0.1:' + port.number];
        if (window.confirm(prompt.join('\n'))) {
          request({action:'resume-guest', confirm:true, revision:state.revision, port:port.number, scope:scope.value});
        }
      }));
    }
    if (port.can_limit) row.append(action('limit'));
    const resume = port.can_resume && action('resume');
    let hasHome = false;
    const updateResume = () => {
      resume.disabled = hasHome || (boxes.length > 0 && !boxes.some(box => box.checked));
    };
    if (resume) {
      for (const box of boxes) box.addEventListener('change', updateResume);
      updateResume();
      row.append(resume);
    }
    if (port.auto || port.suspended) {
      const label = t(port.suspended ? 'sched.resume' : 'sched.pause');
      const control = button(label, () => {
        const prompt = port.suspended && port.guest
          ? [portText('guestResumeConfirm'), description]
          : port.suspended
          ? [port.mobile ? portText('mobileResumeConfirm') : portText('resumeSetConfirm'), description,
             port.mobile ? portText('mobile') : list('returns', port.returns)]
          : [portText('title') + ' · ' + label + '?', '127.0.0.1:' + port.number, portText('manual')];
        if (port.suspended && port.routes?.length) prompt.push(...assignments(port, port.routes));
        if (window.confirm(prompt.join('\n'))) {
          request(port.suspended
            ? {action:'continue-port', confirm:true, revision:state.revision}
            : {action:'suspend-port', confirm:true, revocation:port.revocation});
        }
      });
      control.disabled = port.suspended && !port.can_continue;
      row.append(control);
    }
    if (port.revocation) row.append(action('revoke'));
    content.append(row);
    if (port.suspended && !port.mobile && !port.guest) content.append(hint(t('sched.resume') + ' · ' + list('returns', port.returns)));
    if (port.can_limit) content.append(hint(portText('exitHint')));
    networkExits(state, description, selected => {
      hasHome = selected;
      updateResume();
    });
    if (port.remaining === 0) content.append(hint(portText('ended')));
    if (port.remaining === null && !port.can_limit && !port.can_limit_mobile && !port.can_limit_guest && !port.phone)
      content.append(hint(portText('watch')));
  }
  function schedules(state) {
    if (!state.plans?.length) return;
    content.append(node('h3', '', planText('title')));
    if (!state.watching) content.append(hint(planText('watch')));
    const current = state.rules.findIndex(rule => rule.current);
    for (const plan of state.plans) {
      const description = ['#' + (plan.index + 1), t('duration.minutes', {count: plan.interval_min}),
        uiLabel('personal.selected') + ' ' + plan.count].join(' · ');
      const parts = [description];
      if (plan.rule !== null) parts.push(text('Rules') + ' #' + (plan.rule + 1));
      if (plan.remaining !== null) {
        parts.push(plan.allowed ? t('sched.enabled') : t('sched.paused'));
        parts.push(plan.remaining > 0 ? t('duration.minutes', {count: Math.ceil(plan.remaining / 60)}) : planText('expired'));
      }
      const row = node('div', 'button-row', hint(parts.join(' · ')));
      if (plan.can_limit && current >= 0) {
        row.append(button(planText(plan.remaining === null ? 'limit' : 'renew'), () => {
          if (window.confirm([planText('confirm'), description, text('Rules') + ' #' + (current + 1)].join('\n'))) {
            request({action:'limit-plan', confirm:true, revision:state.revision, index:plan.index});
          }
        }));
      }
      content.append(row);
    }
  }
  function draw(state) {
    lastView = state;
    modems.hidden = state.live_platform !== 'networkmanager';
    const usingManager = state.observer === 'networkmanager';
    const usingMac = state.observer === 'macos';
    const usingWindows = state.observer === 'windows';
    const source = usingManager ? 'NetworkManager · ' : usingMac ? 'macOS · ' : usingWindows ? 'Windows · ' : '';
    const last = new Map([['network','Network'], ['vault-lock','Lock'], ['sleep','Sleep'], ['wake','Wake']]);
    content.replaceChildren(hint(text('Hint')),
      hint(source + text(state.watching ? 'Watching' : 'Manual')),
      controls(state), ...(state.live_available ? [hint(live('source'))] : []),
      node('h3', '', text('Current')),
      hint([['wifi','ethernet','cellular'].includes(state.medium) ? medium(state.medium) : '', describe(state)].filter(Boolean).join(' · ')),
      hint(text('LastStop') + ' · ' + text(last.get(state.interruption) || 'None')));
    if (state.live_problem) {
      message.textContent = state.live_problem === 'asleep' ? text('Sleep') :
        state.live_platform === 'macos' ? mac(state.live_problem === 'hidden' ? 'hidden' : 'unavailable') :
        state.live_problem === 'ambiguous' ? live('ambiguous') :
        state.live_platform === 'windows' ? windows('unavailable') : live('unavailable');
    } else if (state.failed) message.textContent = text('Error');
    if ((usingMac || usingWindows) && state.can_confirm_network === true) {
      const row = node('div', 'button-row');
      const choice = value => button(mac(value), () => {
        if (window.confirm(mac(value + 'Confirm'))) {
          request({action:usingMac ? 'mac-connectivity' : 'windows-connectivity', state:value, confirm:true, revision:state.revision});
        }
      });
      if (state.state === 'hold' || state.state === 'paused') row.append(choice('online'));
      else content.append(hint(mac('confirmed')));
      if (state.state !== 'paused') row.append(choice('portal'));
      content.append(row);
    }
    if (state.can_trust === true) {
      const select = node('select');
      select.autocomplete = 'off';
      select.setAttribute('aria-label', text('Add'));
      for (const vpn of ['optional', 'blocked_only']) {
        const option = node('option', '', rule(vpn));
        option.value = vpn;
        select.append(option);
      }
      content.append(node('div', 'button-row', select, button(text('Add'), () => {
        if (window.confirm((usingManager || usingMac || usingWindows ? live('trustConfirm') : text('AddConfirm')) + '\n' + rule(select.value))) {
          request({action:'trust', confirm:true, revision:state.revision, vpn:select.value});
        }
      })));
    }
    content.append(node('h3', '', text('Rules')));
    if (!state.rules.length) content.append(hint(text('Empty')));
    state.rules.forEach((item, index) => {
      const parts = ['#' + (index + 1), medium(item.medium), rule(item.vpn)];
      if (item.current) parts.push(text('Current'));
      if (item.pinned) parts.push(text('Pinned'));
      const description = parts.join(' · ');
      content.append(node('div', 'button-row', hint(description), button(text('Remove'), () => {
        if (window.confirm(text('RemoveConfirm') + '\n' + description)) {
          request({action:'forget', confirm:true, revision:state.revision, index});
        }
      })));
    });
    personalPort(state);
    schedules(state);
  }
  async function request(payload) {
    if (pending || !panel.open || !root.isConnected) return;
    const view = epoch;
    pending = true;
    content.inert = true;
    message.textContent = '';
    try {
      const result = await api('/api/network-trust', payload);
      if (epoch === view && panel.open) draw(result);
    } catch (error) {
      if (epoch === view) {
        content.replaceChildren(controls(lastView));
        message.textContent = error?.code === 'stale_review' ? live('changed') : text('Error');
      }
    } finally {
      if (epoch === view) content.inert = pending = false;
    }
  }
  function reset() {
    ++epoch;
    modems.open = false;
    modems.hidden = true;
    resetModems();
    lastView = null;
    content.inert = pending = false;
    title.textContent = text('Title');
    content.replaceChildren();
    message.textContent = '';
  }
  panel.addEventListener('toggle', () => {
    reset();
    if (panel.open) request({action:'status'});
  });
  // Manual and owner-approved temporary USB checks are independent of the watcher.
  const usbText = key => uiLabel('androidUsb.' + key);
  const usb = node('details', 'advanced-accordion');
  usb.id = 'android-usb';
  const usbTitle = node('summary');
  const usbBody = node('div');
  usb.append(usbTitle, usbBody);
  root.append(usb);
  const usbPost = payload => api('/api/network-trust', payload);
  const cancelUsb = revision => usbPost({action:'usb-cancel', revision});
  let discardUsb;
  function resetUsb() {
    discardUsb?.();
    discardUsb = null;
    usbTitle.textContent = usbText('title');
    usbBody.replaceChildren();
    if (!usb.open) return;
    const fields = node('div', 'field-grid');
    const field = (name, length, type = 'text') => {
      const input = node('input');
      input.type = type;
      input.autocomplete = 'off';
      input.spellcheck = false;
      input.autocapitalize = 'none';
      // Keep one extra character so an overlong paste fails instead of changing the target.
      input.maxLength = length + 1;
      fields.append(node('label', '', node('span', '', usbText(name)), input));
      return input;
    };
    const temporary = node('input');
    temporary.type = 'checkbox';
    temporary.autocomplete = 'off';
    temporary.id = 'android-usb-temporary';
    const mode = node('label', '', temporary, node('span', '', usbText('temporary')));
    const intro = hint('');
    const finish = hint('');
    const adb = /^Win/i.test(navigator.userAgentData?.platform || navigator.platform) ?
      '--adb "C:\\platform-tools\\adb.exe" --adb-sha256 SHA256 ' +
      '--adb-winapi-sha256 AdbWinApi.dll_SHA256 --adb-winusbapi-sha256 AdbWinUsbApi.dll_SHA256 ' :
      '--adb /path/to/adb --adb-sha256 SHA256 ';
    const example = node('code', '', 'proxy-workbench trusted-networks android-usb --allow-desktop-once "PROFILE" ' +
      adb + '--serial SERIAL --phone-port PHONE_PORT ' +
      '--host HOSTNAME --address PUBLIC_IPV4 --confirm-forward --confirm-owned-service');
    const port = field('port', 5);
    port.inputMode = 'numeric';
    const code = field('code', 32, 'password');
    code.id = 'android-usb-code';
    const host = field('host', 253);
    const address = field('address', 15);
    const password = field('password', 43, 'password');
    const status = hint('');
    status.setAttribute('role', 'status');
    fields.addEventListener('input', () => { status.textContent = ''; });
    function updateMode() {
      const once = temporary.checked;
      password.value = code.value = port.value = status.textContent = '';
      port.parentElement.hidden = once;
      code.parentElement.hidden = example.hidden = !once;
      intro.textContent = usbText(once ? 'temporaryHint' : 'hint');
      finish.textContent = usbText(once ? 'temporaryFinish' : 'finish');
    }
    temporary.addEventListener('change', updateMode);
    updateMode();
    let revision, discarded = false;
    discardUsb = () => {
      discarded = true;
      password.value = code.value = '';
      if (revision) cancelUsb(revision).catch(() => {});
    };
    const stop = button(uiLabel('group.cancel'), async () => {
      stop.disabled = true;
      try {
        await cancelUsb(revision);
      } catch {
        if (revision) stop.disabled = false;
      }
    });
    stop.hidden = true;
    const submit = button(usbText('check'), async () => {
      if (submit.disabled || discarded) return;
      const once = temporary.checked;
      const service = {host:host.value, address:address.value};
      const computerPort = Number(port.value);
      const valid = once ? /^[0-9a-f]{32}$/.test(code.value) : /^[1-9][0-9]{3,4}$/.test(port.value);
      if (!valid || !/^[A-Za-z0-9_-]{43}$/.test(password.value)) {
        password.value = code.value = '';
        status.textContent = usbText(once ? 'invalidCode' : 'invalid');
        return;
      }
      fields.inert = temporary.disabled = submit.disabled = true;
      status.textContent = '';
      try {
        const reviewRequest = once ? usbPost({action:'usb-forward-review', ...service, code:code.value}) :
          usbPost({action:'usb-review', ...service, port:computerPort});
        code.value = '';
        const review = await reviewRequest;
        revision = review.revision;
        const target = 'https://' + service.host + ':443/ · ' + service.address;
        const confirm = () => once ?
          window.confirm(usbText('forwardConfirm') + '\nTCP ' + review.phone_port) &&
            window.confirm(usbText('serviceConfirm') + '\n' + target) :
          window.confirm([usbText('confirm'), '127.0.0.1:' + computerPort, target].join('\n'));
        if (discarded || !usb.open || !confirm()) {
          password.value = '';
          await cancelUsb(revision);
          status.textContent = t('imports.cancelled');
          return;
        }
        stop.hidden = stop.disabled = false;
        status.textContent = uiLabel('notice.checking');
        const check = {revision, password:password.value, confirm:true};
        const request = once ? usbPost({action:'usb-forward-check', ...check, confirm_forward:true}) :
          usbPost({action:'usb-check', ...check});
        password.value = '';
        const result = await request;
        if (discarded) return;
        status.textContent = result.outcome === 'cancelled' ? t('imports.cancelled') :
          [usbText(result.outcome), 'HTTP ' + result.status, t('unit.ms', {value:result.elapsed_ms})].join(' · ');
        if (result.temporary_forward === 'removed') status.textContent += ' · ' + usbText('removed');
      } catch (error) {
        const issues = {
          invalid_mobile_service:'invalid', usb_password_required:'invalid',
          usb_forward_unavailable:'forward', usb_pairing_failed:'pairing',
          usb_certificate_failed:'certificate', usb_tls_failed:'tls', usb_http_failed:'http'
        };
        if (once) Object.assign(issues, {
          usb_approval_required:'approval', stale_review:'approval', android_tools_changed:'approval',
          usb_private_profile_required:'approval', usb_password_required:'invalidCode',
          usb_forward_unconfirmed:'cleanup', usb_forward_changed:'cleanup',
          usb_forward_cleanup_unconfirmed:'cleanup', device_changed:'cleanup'
        });
        status.textContent = usbText(issues[error?.code] || (once ? 'temporaryFailed' : 'unavailable'));
      } finally {
        password.value = code.value = '';
        revision = null;
        stop.hidden = true;
        fields.inert = temporary.disabled = submit.disabled = false;
      }
    });
    usbBody.append(mode, intro, example, fields, node('div', 'button-row', submit, stop), status, finish);
  }
  usb.addEventListener('toggle', resetUsb);
  resetUsb();
  // USB diagnostics are independent of the primary-network observer and any gateway.
  const modemText = (key, values) => uiLabel('usbModems.' + key, values);
  const modems = node('details', 'advanced-accordion');
  modems.id = 'usb-modems';
  const modemTitle = node('summary');
  const modemBody = node('div');
  modems.append(modemTitle, modemBody);
  panel.append(modems);
  let modemEpoch = 0, modemPoll;
  function resetModems() {
    ++modemEpoch;
    clearTimeout(modemPoll);
    modemBody.inert = false;
    modemTitle.textContent = modemText('title');
    modemBody.replaceChildren();
    if (!modems.open || !panel.open) return;
    const hintText = hint(modemText('hint'));
    const form = node('div');
    const report = node('div');
    const feedback = hint('');
    feedback.setAttribute('role', 'status');
    const list = button(modemText('list'), () => send({action:'modem-list', confirm:true}));
    const stop = button(live('stop'), () => send({action:'modem-stop', revision}));
    stop.hidden = list.hidden = true;
    modemBody.append(hintText, node('div', 'button-row', list, stop), form, report, feedback);
    let revision;
    function choices(profiles) {
      form.replaceChildren();
      if (!profiles.length) {
        form.append(hint(modemText('empty')));
        return;
      }
      const fields = node('div', 'field-grid two');
      function input(area, label, value = '') {
        const control = node('input');
        control.autocomplete = 'off';
        control.spellcheck = false;
        control.autocapitalize = 'none';
        control.value = value;
        if (value) control.inputMode = 'numeric';
        area.append(node('label', '', node('span', '', label), control));
        return control;
      }
      const host = input(fields, usbText('host'));
      const address = input(fields, usbText('address'));
      form.append(fields);
      const rows = profiles.map(({slot, primary}) => {
        const grid = node('div', 'field-grid three');
        const box = node('input');
        box.type = 'checkbox';
        box.autocomplete = 'off';
        const name = 'USB #' + slot;
        grid.append(node('label', 'check-label', box, name + (primary ? ' · ' + modemText('primary') : '')));
        const seconds = input(grid, name + ' · ' + modemText('duration'), '120');
        const resume = input(grid, name + ' · ' + modemText('window'), '30');
        seconds.disabled = resume.disabled = true;
        box.addEventListener('change', () => { seconds.disabled = resume.disabled = !box.checked; });
        form.append(grid);
        return {slot, box, seconds, resume};
      });
      const start = button(modemText('start'), () => {
        const number = field => /^[1-9][0-9]{0,2}$/.test(field.value) ? Number(field.value) : 0;
        const slots = rows.filter(row => row.box.checked).map(row =>
          ({slot:row.slot, seconds:number(row.seconds), resume_seconds:number(row.resume)}));
        if (!slots.length || slots.length > 4 || !host.value || !address.value ||
            slots.some(row => !row.resume_seconds || row.resume_seconds > row.seconds || row.seconds > 900)) {
          feedback.textContent = modemText('invalid');
          return;
        }
        const payload = {action:'modem-start', confirm:true, revision, host:host.value, address:address.value, slots};
        if (window.confirm([modemText('confirm'), 'https://' + payload.host + ':443/ · ' + payload.address,
            ...slots.map(row => 'USB #' + row.slot + ' · ' + modemText('limits', row))].join('\n'))) send(payload);
      });
      form.append(node('div', 'button-row', start));
    }
    function show(slots) {
      form.replaceChildren();
      const names = {checking:uiLabel('notice.checking'), stopped:uiLabel('traffic.stopped'),
        expired:uiLabel('personal.expired'), timeout:uiLabel('ownerArchive.timeout'),
        cancelled:t('imports.cancelled'), changed:live('changed')};
      const label = value => names[value] || modemText(value);
      report.replaceChildren(...slots.map(row => {
        const parts = ['USB #' + row.slot, label(row.state)];
        if (row.reason) parts.push(label(row.reason));
        parts.push(modemText('limits', row), modemText('remaining', row));
        if (row.state === 'paused') parts.push(modemText('window') + ' · ' + row.resume_remaining);
        return hint(parts.join(' · '));
      }));
      list.hidden = slots.some(row => row.state !== 'stopped');
      stop.hidden = !list.hidden;
      if (list.hidden) modemPoll = setTimeout(() => send({action:'modem-status'}), 1000);
    }
    async function send(payload) {
      const current = ++modemEpoch;
      clearTimeout(modemPoll);
      const poll = payload.action === 'modem-status';
      if (!poll) {
        modemBody.inert = true;
        feedback.textContent = uiLabel('notice.checking');
      }
      try {
        const view = await usbPost(payload);
        if (current !== modemEpoch) return;
        revision = view.revision;
        feedback.textContent = '';
        show(view.slots || []);
        if (view.profiles) choices(view.profiles);
      } catch (error) {
        if (current !== modemEpoch) return;
        feedback.textContent = error?.code === 'stale_review' ? live('changed') :
          ['invalid_request', 'invalid_mobile_service'].includes(error?.code) ? modemText('invalid') : modemText('unavailable');
        if (poll || error?.code === 'stale_review' || !error?.code || payload.action === 'modem-stop') {
          report.replaceChildren();
          form.replaceChildren();
          modemPoll = setTimeout(() => send({action:'modem-status'}), 3000);
        }
      } finally {
        if (current === modemEpoch) modemBody.inert = false;
      }
    }
    send({action:'modem-status'});
  }
  modems.addEventListener('toggle', resetModems);
  function close() {
    usb.open = false;
    resetUsb();
    panel.open = false;
    reset();
  }
  for (const event of ['pwb:language', 'pwb:tab', 'pwb:vault-change']) {
    document.addEventListener(event, close);
  }
  window.addEventListener('pagehide', close);
  reset();
})();
