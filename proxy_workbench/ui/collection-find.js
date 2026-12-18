(() => {
  'use strict';
  const page = document.getElementById('page-scan');
  if (!page || document.getElementById('collection-find')) return;
  const label = (key, vars) => key === 'maxLatency' ? t('filter.maxLatency') : uiLabel('findDesk.' + key, vars);
  const fields = [];
  function node(tag, cls, ...children) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    n.append(...children);
    return n;
  }
  function text(tag, key, cls) {
    const n = node(tag, cls);
    n.dataset.findLabel = key;
    return n;
  }
  function button(key, cls, fn) {
    const n = text('button', key, 'button ' + cls);
    n.type = 'button';
    n.id = 'find-desk-' + key;
    n.addEventListener('click', fn);
    return n;
  }
  function field(group, key, element) {
    element.id = 'find-desk-' + key;
    element.autocomplete = 'off';
    group.append(node('label', '', text('span', key), element));
    fields.push(element);
    return element;
  }
  function number(group, key, value, max) {
    const n = field(group, key, node('input'));
    Object.assign(n, {type:'number', value, required:true, min:1, max, step:1});
    return n;
  }
  const panel = node('details', 'advanced-accordion');
  panel.id = 'collection-find';
  const title = text('summary', 'title');
  title.setAttribute('data-tool-destination', '');
  const openButton = button('open', 'light', () => {
    document.querySelector('[data-tab="scan"]')?.click();
    panel.open = true;
    panel.scrollIntoView({block:'start'});
    title.focus();
  });
  document.getElementById('col-refresh')?.after(openButton);
  const savedOnly = node('input');
  Object.assign(savedOnly, {type:'checkbox', autocomplete:'off', id:'find-desk-savedOnly'});
  const savedNote = text('p','savedNote','hint');
  const main = node('div', 'field-grid');
  const collection = field(main, 'collection', node('select'));
  const profile = field(main, 'profile', node('select'));
  collection.required = profile.required = true;
  const want = number(main, 'want', 20, 1000);
  const maxItems = number(main, 'maxItems', 5000, 5000);
  const protocol = field(main, 'protocol', node('select'));
  for (const scheme of ['all','http','https','socks4','socks5']) protocol.add(new Option('', scheme));
  const countries = field(main, 'countries', node('input'));
  countries.type = 'text';
  countries.maxLength = 512;
  countries.spellcheck = false;
  const deadline = number(main, 'deadline', 60, 86400);
  const latency = number(main, 'maxLatency', '', 600000);
  Object.assign(latency, {required:false, min:0, step:'any'});
  const minValid = number(main, 'minValidSeconds', 0, 86400);
  minValid.min = 0;
  const limits = node('div', 'field-grid');
  const requests = number(limits, 'requests', 100, 1000000);
  const mib = number(limits, 'mib', 8, 1024);
  const workers = number(limits, 'workers', 8, 64);
  const rate = number(limits, 'rate', 8, 100);
  const advanced = node('details', 'advanced-accordion', text('summary','limits'),
    node('div','accordion-content', limits, text('p','quotaNote','hint')));
  const confirm = node('input');
  Object.assign(confirm, {type:'checkbox', required:true, autocomplete:'off', id:'find-desk-permission'});
  confirm.addEventListener('change', render);
  const recent = node('select');
  const recentBox = node('label', '', text('span','history'), recent);
  recentBox.hidden = true;
  recent.addEventListener('change', () => {
    if (busy || savedOnly.checked || !recent.value || recent.value === job) return;
    clearTimeout(timer);
    ++ticket;
    confirm.checked = false;
    last = null;
    job = recent.value;
    running = true;
    render();
    poll();
  });
  const resume = button('resume','primary', () => resumeSearch(false));
  const advance = button('advance','primary', () => resumeSearch(true));
  const refresh = button('refresh','light', load);
  const run = text('button','start','button primary');
  run.type = 'submit';
  run.id = 'find-desk-start';
  const stop = button('stop', 'danger', cancel);
  const form = node('form','',text('p','scopeNote','hint'),
    node('label','check-label',savedOnly,text('span','savedOnly')),savedNote,main,advanced,
    node('label','check-label',confirm,text('span','permission')),node('div','button-row',run,stop,refresh));
  const notice = node('p','hint');
  notice.setAttribute('role','status');
  notice.tabIndex = -1;
  const progress = node('progress');
  progress.id = 'find-desk-progress';
  const summary = node('p','hint');
  summary.setAttribute('aria-live','polite');
  const metrics = node('p','hint');
  const scope = node('p','hint');
  const message = node('p','hint');
  const adjust = node('button','button light');
  adjust.type = 'button';
  const widen = node('button','button light');
  widen.type = 'button';
  const sources = node('button','button light');
  sources.type = 'button';
  sources.addEventListener('click', () => {
    showTab('sources');
    const target = document.getElementById('col-refresh');
    for (let parent = target?.parentElement; parent; parent = parent.parentElement) {
      if (parent.tagName === 'DETAILS') parent.open = true;
    }
    target?.focus();
    target?.scrollIntoView({block:'center'});
  });
  const report = node('div','',scope,progress,summary,metrics,message,node('div','button-row',resume,advance,adjust,widen));
  const list = node('textarea','mono-textarea');
  Object.assign(list, {readOnly:true, rows:6, spellcheck:false, autocomplete:'off'});
  const txt = button('saveText','light', () => save('txt'));
  const json = button('saveJson','light', () => save('json'));
  const copy = node('button','button primary');
  const clash = node('button','button light');
  const telegram = node('button','button light');
  for (const [control, format] of [[copy,'copy'],[clash,'clash'],[telegram,'telegram']]) {
    control.type = 'button';
    control.addEventListener('click', () => save(format));
  }
  const output = node('div','',list,node('div','button-row',copy,telegram,clash,txt,json),text('p','privacy','hint'));
  report.hidden = output.hidden = true;
  panel.append(title, node('div','accordion-content', recentBox, form, notice, report, output, sources));
  const anchor = document.getElementById('quick-start');
  if (anchor) anchor.after(panel);
  else page.querySelector('.page-heading')?.after(panel);

  let ticket = 0, timer = null, job = null, running = false, busy = false;
  let catalog = null, last = null, toast = '', wizard = null;
  let savedRequest = null, expiryTimer = null;
  const privateStart = button('open','light', startWizard);
  privateStart.id = 'quick-private';
  privateStart.setAttribute('aria-controls',panel.id);
  document.getElementById('quick-run')?.after(privateStart);
  function startWizard() {
    const quick = document.getElementById('quick-form');
    if (busy || !quick?.reportValidity()) return;
    const purpose = document.getElementById('quick-goal').value;
    const custom = !['telegram','youtube'].includes(purpose);
    const country = document.getElementById('quick-countries');
    const url = document.getElementById('quick-url');
    country.setCustomValidity(country.value.trim().length > 512 ? label('error_countries') : '');
    if (!country.reportValidity()) {
      country.setCustomValidity('');
      return;
    }
    let address = '';
    if (custom) {
      try {
        const parsed = new URL(url.value.trim());
        if (parsed.protocol !== 'https:' || parsed.username || parsed.password || parsed.port ||
            parsed.href.includes('?') || parsed.href.includes('#')) throw Error();
        address = parsed.href;
      } catch {
        url.setCustomValidity(t('target.url') + ' · https://domain/path');
        url.reportValidity();
        url.setCustomValidity('');
        return;
      }
    }
    if (!running) {
      savedOnly.checked = false;
      savedRequest = null;
      wizard = {purpose, url:address};
      want.value = document.getElementById('quick-count').value;
      protocol.value = purpose === 'telegram' ? 'socks5' : 'all';
      countries.value = country.value.trim();
      confirm.checked = false;
      profile.value = '';
      job = last = null;
      ++ticket;
      wizard.choose = true;
    }
    anchor.open = false;
    panel.open = true;
    load();
    panel.scrollIntoView({block:'start'});
  }
  const errors = new Set(['cooldown','permission','invalid','countries','worker','busy','changed','unavailable','invalid_profile']);
  const visible = () => panel.open && !document.hidden && page.classList.contains('active');
  async function send(body) {
    const reply = await api('/api/collection-find', body, {timeoutMs:120000});
    if (reply?.ok !== true) throw Object.assign(new Error(), {code:reply?.code});
    return reply;
  }
  function explain(error) {
    return errors.has(error?.code) ? 'error_' + error.code : 'error_unavailable';
  }
  function choices(select, options, chosen) {
    select.replaceChildren(new Option(label('choose'), ''));
    for (const option of options) select.add(option);
    if (chosen && Array.from(select.options).some(o => o.value === chosen)) select.value = chosen;
  }
  function fill() {
    if (!catalog) return;
    const history = catalog.recent || [];
    recentBox.hidden = savedOnly.checked || !history.length;
    choices(recent, history.map(r => new Option(label('historyItem', {
      name:r.name, time:new Date(r.created_at * 1000).toLocaleString(), id:r.id.slice(-8),
      state:label('state_' + r.state)
    }), r.id)), job || catalog.current);
    const previous = profile.selectedOptions[0]?.dataset.ref;
    const requested = collection.value || document.getElementById('collection-scope')?.value;
    choices(collection, catalog.collections.map(c => new Option(label('collectionOption',
      {name:c.name, count:c.size}), c.id)), requested);
    if (!collection.value && catalog.collections.length === 1) collection.value = catalog.collections[0].id;
    const options = catalog.profiles.map((p, index) => {
      const o = new Option(label('profileOption', {name:p.name, revision:p.revision}), String(index));
      o.dataset.ref = JSON.stringify([p.id,p.revision]);
      return o;
    });
    if (wizard) {
      const target = wizard.url || (wizard.purpose === 'telegram' ? 'https://telegram.org/' :
        'https://www.youtube.com/generate_204');
      const o = new Option(target + ' · HTTP ' + (wizard.purpose === 'youtube' ? '204' : '200'), 'wizard');
      o.dataset.ref = 'wizard';
      options.unshift(o);
    }
    const match = options.find(o => o.dataset.ref === (wizard?.choose ? 'wizard' : previous));
    choices(profile, options, match?.value);
    if (wizard) wizard.choose = false;
  }
  // One local wake-up at the next strict boundary. The next explicit
  // search or export will check the full collection for replacements.
  function pruneSaved() {
    clearTimeout(expiryTimer);
    if (!last?.cached_only || !last.items.length) return;
    const cutoff = Date.now() / 1000 + last.min_valid_seconds;
    const items = last.items.filter(item => item.valid_until > cutoff);
    if (items.length !== last.items.length) {
      last = {...last, items, found:items.length, reused:items.length,
        missing:last.requested - items.length, goal_met:false};
      toast = 'savedExpired';
    }
    if (items.length) {
      const nextExpiry = Math.min(...items.map(item => item.valid_until));
      expiryTimer = setTimeout(render, Math.min(2147483647, Math.ceil((nextExpiry - cutoff) * 1000)));
    }
  }
  function render() {
    pruneSaved();
    maxItems.min = want.valueAsNumber || 1;
    const saved = savedOnly.checked;
    const ready = Boolean((saved || catalog?.worker) && collection.value && profile.value);
    for (const input of fields) input.disabled = busy || running;
    savedOnly.disabled = busy || running;
    savedNote.hidden = latency.parentElement.hidden = minValid.parentElement.hidden = !saved;
    latency.disabled = minValid.disabled = !saved || busy || running;
    latency.setCustomValidity(saved && latency.valueAsNumber === 0 ? label('error_invalid') : '');
    deadline.parentElement.hidden = advanced.hidden = confirm.parentElement.hidden = saved;
    if (saved) for (const input of [deadline,requests,mib,workers,rate]) input.disabled = true;
    if (profile.value === 'wizard' && wizard?.purpose === 'telegram') {
      protocol.value = 'socks5';
      protocol.disabled = true;
    }
    privateStart.disabled = busy;
    confirm.disabled = saved || busy || running || !ready;
    run.textContent = label(saved ? 'showSaved' : 'start');
    run.disabled = busy || running || !ready || (!saved && !confirm.checked);
    stop.hidden = !running;
    stop.disabled = busy || !job;
    refresh.disabled = busy;
    recent.disabled = busy;
    resume.hidden = last?.state !== 'paused' || !catalog?.worker;
    advance.hidden = !last?.can_advance || !catalog?.worker;
    advance.disabled = resume.disabled = busy || running;
    for (const control of [txt,json,copy,clash,telegram,adjust,widen,sources]) control.disabled = busy || running;
    if (saved && !last?.items.length) txt.disabled = json.disabled = copy.disabled = true;
    sources.hidden = running || Boolean(catalog?.collections.length && !last?.missing);
    const hint = toast || (catalog && (!saved && !catalog.worker ? 'error_worker' :
      !catalog.collections.length ? 'noLists' : !wizard && !catalog.profiles.length ? 'noProfiles' : ''));
    notice.textContent = hint === 'copied' ? t('results.copied') :
      hint === 'copyFailed' ? t('toast.copyFailed') : hint ? label(hint) : '';
    notice.hidden = !hint;
    report.hidden = !last;
    list.value = '';
    output.hidden = true;
    if (!last) return;
    adjust.hidden = saved || running;
    widen.hidden = saved || running || !last.missing || !last.countries?.length;
    const state = ['queued','running','paused','cancelled','failed','timed_out','succeeded','partial'].includes(last.state)
      ? last.state : 'failed';
    const name = catalog?.collections.find(c => c.id === last.collection_id)?.name || last.collection_id;
    scope.textContent = label('context',{collection:name, profile:last.profile_id, revision:last.profile_revision});
    progress.max = last.requested;
    progress.value = Math.min(last.found, last.requested);
    if (last.cached_only) {
      summary.textContent = uiLabel('runForecast.found', {found:last.found, total:last.requested});
      const stamp = new Intl.DateTimeFormat(undefined, {dateStyle:'short',timeStyle:'medium'});
      metrics.textContent = stamp.format(last.as_of * 1000);
      message.textContent = last.missing ? label('missing', {count:last.missing}) : '';
      list.value = last.items.map(item => {
        const latencyText = item.latency_ms == null ? label('unknown') : ms(item.latency_ms);
        const times = label('savedTimes', {checked:stamp.format(item.checked_at * 1000),
          until:stamp.format(item.valid_until * 1000)});
        return [item.proxy, item.country, latencyText, times].filter(Boolean).join(' · ');
      }).join('\n');
      telegram.hidden = clash.hidden = true;
      output.hidden = !last.items.length;
      return;
    }
    summary.textContent = label('state_' + state) + ' · ' + label('progress', last);
    const unavailable = label('unknown');
    metrics.textContent = label('usage', {
      reused:last.reused_checks ?? unavailable, fresh:last.new_checks ?? unavailable,
      requests:last.requests ?? unavailable, limit:last.limits.max_requests,
      seconds:last.seconds == null ? unavailable : Math.floor(last.seconds), deadline:last.limits.max_seconds
    });
    if (running && last.eta_s != null) metrics.textContent += ' · ' + label('eta', {seconds:Math.ceil(last.eta_s)});
    message.textContent = '';
    if (!running && last.missing) {
      const reason = !advance.hidden ? 'advance' : ['cancelled','paused','timed_out','failed'].includes(state) ? state : last.reason;
      message.textContent = label('missing', {count:last.missing}) + ' ' + label('hint_' + reason, {count:last.limits.max_items});
      if (last.next_attempt_at) message.textContent += ' ' + label('retry', {
        when:new Date(last.next_attempt_at * 1000).toLocaleString()
      });
    }
    if (!running && last.items?.length) {
      list.value = last.items.map(item => item.proxy).join('\n');
      telegram.hidden = !last.items.some(item => telegramResultLink(item.proxy));
      const supports = last.items.filter(item => /^(http|socks5h?):\/\//.test(item.proxy)).length;
      clash.hidden = !supports;
      clash.textContent = t('mobile.downloadConfig') + ' · Clash (' + Math.min(supports, 200) + ')';
      output.hidden = false;
    }
  }
  function translate() {
    for (const n of [openButton,privateStart,...panel.querySelectorAll('[data-find-label]')]) {
      n.textContent = label(n.dataset.findLabel);
    }
    for (const o of protocol.options) o.textContent = label('protocol_' + o.value);
    countries.placeholder = label('countryExample');
    copy.textContent = t('api.copy');
    telegram.textContent = t('gateway.telegram') + ' · SOCKS5';
    adjust.textContent = document.getElementById('quick-customize')?.textContent || label('limits');
    widen.textContent = document.getElementById('quick-countries')?.placeholder?.split(' · ')[0] || t('geo.countries');
    sources.textContent = t('nav.sources') + ' · ' + t('col.title');
    list.setAttribute('aria-label', label('results'));
    progress.setAttribute('aria-label', label('progressName'));
    fill();
    render();
  }
  function next() {
    clearTimeout(timer);
    if (visible() && job && running) timer = setTimeout(poll, 900);
  }
  // The catalog owns the identity, the search panel owns its asynchronous
  // option list. Never infer completion from a button becoming enabled.
  let pendingProfile = null, loadingOptions = false;
  panel.addEventListener('pwb:choose-saved-profile', event => {
    const ref = event.detail;
    if (!ref || typeof ref.id !== 'string' || !Number.isSafeInteger(ref.revision)) return;
    if (busy && !loadingOptions || running) {
      notice.textContent = label('error_busy');
      notice.hidden = false;
      notice.focus();
      return;
    }
    wizard = null;
    confirm.checked = false;
    pendingProfile = JSON.stringify([ref.id, ref.revision]);
    profile.value = '';
    last = job = null;
    if (!loadingOptions) load();
  });
  async function load() {
    if (busy) return;
    clearTimeout(timer);
    const serial = ++ticket;
    busy = loadingOptions = true;
    if (savedOnly.checked) last = savedRequest = null;
    toast = 'loading';
    confirm.checked = false;
    render();
    try {
      const data = await send({action:'options'});
      if (serial !== ticket) return;
      catalog = data;
      fill();
      toast = '';
      const hasRunning = data.recent?.some(row => ['queued','running'].includes(row.state));
      if (pendingProfile && (savedOnly.checked || !hasRunning)) {
        const match = Array.from(profile.options).find(o => o.dataset.ref === pendingProfile);
        profile.value = match?.value || '';
        last = job = null;
        if (!match) toast = 'error_invalid_profile';
      } else if (savedOnly.checked || (wizard && !job && !hasRunning)) {
        last = null;
      } else if (job !== data.current && !data.recent?.some(row => row.id === job)) {
        last = null;
        job = data.current;
        running = Boolean(job);
      }
    } catch (e) {
      toast = explain(e);
    } finally {
      if (serial === ticket) {
        const fromGallery = pendingProfile !== null;
        pendingProfile = null;
        busy = loadingOptions = false;
        render();
        if (fromGallery && !busy && !running && visible()) profile.focus();
        if (job && !toast) poll();
        else next();
      }
    }
  }
  async function poll() {
    clearTimeout(timer);
    if (busy || savedOnly.checked || !job || !visible()) return;
    const serial = ++ticket;
    try {
      let snap = await send({action:'status',job_id:job});
      if (serial !== ticket || snap.job_id !== job) return;
      running = snap.state === 'running' || snap.state === 'queued';
      if (!running) {
        snap = await send({action:'result',job_id:job});
        if (serial !== ticket || snap.job_id !== job) return;
      }
      last = snap;
      const row = catalog?.recent?.find(item => item.id === job);
      if (row && row.state !== snap.state) {
        row.state = snap.state;
        fill();
      }
      toast = '';
    } catch (e) {
      if (serial !== ticket) return;
      toast = explain(e);
      if (e?.code === 'changed') {
        job = last = null;
        running = false;
      }
    } finally {
      if (serial === ticket) {
        render();
        next();
      }
    }
  }
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const saved = savedOnly.checked;
    if (busy || running || (!saved && !confirm.checked) || !collection.value || !profile.value) return;
    const chosen = catalog.profiles[Number(profile.value)];
    if (!chosen && (saved || profile.value !== 'wizard' || !wizard)) return;
    const body = {collection_id:collection.value,
      protocol:protocol.value,countries:countries.value.trim(),
      want:want.valueAsNumber,max_items:maxItems.valueAsNumber};
    if (chosen) Object.assign(body, {action:saved ? 'saved' : 'start',
      profile_id:chosen.id,profile_revision:chosen.revision});
    else Object.assign(body, {action:'wizard',purpose:wizard.purpose,url:wizard.url});
    if (saved) {
      if (latency.value !== '') body.max_latency_ms = latency.valueAsNumber;
      body.min_valid_seconds = minValid.valueAsNumber;
      savedRequest = body;
    } else {
      Object.assign(body, {confirm:true,max_requests:requests.valueAsNumber,max_bytes:mib.valueAsNumber*1048576,
        workers:workers.valueAsNumber,rate:rate.valueAsNumber,deadline:deadline.valueAsNumber});
    }
    clearTimeout(timer);
    ++ticket;
    busy = true;
    toast = saved ? 'loading' : 'preparing';
    last = null;
    confirm.checked = false;
    render();
    try {
      const reply = await send(body);
      if (saved) {
        toast = '';
        if (savedRequest === body && visible() && reply.cached_only) last = reply;
        return;
      }
      job = reply.job_id;
      if (body.action === 'wizard' && !catalog.profiles.some(p => p.id === reply.profile_id)) {
        catalog.profiles.push({id:reply.profile_id,revision:reply.profile_revision,
          name:profile.selectedOptions[0].textContent});
      }
      catalog.current = job;
      catalog.recent = [{id:job, name:catalog.collections.find(c => c.id === body.collection_id)?.name ||
        body.collection_id, created_at:Date.now()/1000, state:reply.state}, ...(catalog.recent || [])].slice(0,20);
      fill();
      running = true;
      toast = '';
    } catch (e) {
      toast = explain(e);
    } finally {
      busy = false;
      render();
      if (running) poll();
    }
  });
  async function resumeSearch(forward) {
    if (busy || running || !job || last?.job_id !== job ||
        (forward ? !last.can_advance : last.state !== 'paused')) return;
    const name = catalog.collections.find(c => c.id === last.collection_id)?.name || last.collection_id;
    if (!window.confirm(label(forward ? 'advancePrompt' : 'resumePrompt', {
      name, count:last.limits.max_items, profile:last.profile_id, revision:last.profile_revision
    }))) return;
    ++ticket;
    busy = true;
    confirm.checked = false;
    toast = 'resuming';
    render();
    try {
      const reply = await send({action:forward ? 'advance' : 'resume',job_id:job,last_seq:last.last_seq,confirm:true});
      if (forward) {
        job = catalog.current = reply.job_id;
        catalog.recent = [{id:job, name, created_at:Date.now()/1000, state:reply.state},
          ...(catalog.recent || [])].slice(0,20);
        fill();
      }
      running = true;
      toast = '';
      last = null;
    } catch (e) {
      toast = explain(e);
    } finally {
      busy = false;
      render();
      if (running) poll();
    }
  }
  async function cancel() {
    if (busy || !job || !running) return;
    clearTimeout(timer);
    ++ticket;
    busy = true;
    toast = 'stopping';
    render();
    try {
      await send({action:'stop',job_id:job});
    } catch (e) {
      toast = explain(e);
    } finally {
      busy = false;
      render();
      poll();
    }
  }
  function editSearch(anyCountry) {
    if (busy || running || !last || job !== last.job_id) return;
    const index = catalog.profiles.findIndex(p => p.id === last.profile_id && p.revision === last.profile_revision);
    if (index < 0 || !catalog.collections.some(c => c.id === last.collection_id)) {
      toast = 'error_changed';
      render();
      return;
    }
    collection.value = last.collection_id;
    profile.value = String(index);
    protocol.value = last.protocol;
    countries.value = anyCountry ? '' : last.countries.join(', ');
    want.value = last.requested;
    maxItems.value = last.limits.max_items ?? 5000;
    deadline.value = last.limits.max_seconds;
    workers.value = last.limits.workers;
    requests.value = last.limits.max_requests;
    mib.value = last.limits.max_bytes / 1048576;
    rate.value = last.limits.rate;
    confirm.checked = false;
    advanced.open = !anyCountry;
    toast = '';
    render();
    form.scrollIntoView({block:'start'});
    (anyCountry ? countries : profile).focus();
  }
  adjust.addEventListener('click', () => editSearch(false));
  widen.addEventListener('click', () => editSearch(true));
  list.addEventListener('copy', event => {
    if (!savedOnly.checked) return;
    event.preventDefault();
    const selection = list.value.slice(list.selectionStart, list.selectionEnd);
    if (selection) save('copy', selection);
  });
  async function save(format, selection) {
    if (busy || running || !last?.items?.length) return;
    const query = savedRequest;
    const displayed = last;
    if (last.cached_only ? !query || !['copy','txt','json'].includes(format) :
        !job || last.job_id !== job || query) return;
    const selected = last.items.find(item => telegramResultLink(item.proxy))?.proxy;
    const serial = ++ticket;
    busy = true;
    toast = '';
    render();
    try {
      if (query && last !== displayed) return;
      const result = await send(query || {action:format === 'clash' ? 'clash' : 'result',job_id:job});
      if (serial !== ticket || !visible()) return;
      if (query ? savedRequest !== query || !result.cached_only : result.job_id !== job) return;
      // A saved search may substitute a new winner after expiry or revocation.
      // Show any changes before letting a second click copy or download them.
      if (query && (last !== displayed || JSON.stringify(displayed.items) !== JSON.stringify(result.items)
          || result.items.some(item => item.valid_until <= Date.now() / 1000 + result.min_valid_seconds))) {
        last = result;
        toast = 'hint_expired';
        return;
      }
      last = result;
      if (!result.items.length) return;
      const text = result.items.map(item => item.proxy + '\n').join('');
      if (format === 'copy') {
        try {
          await navigator.clipboard.writeText(selection || text);
          toast = 'copied';
        } catch {
          toast = 'copyFailed';
        }
        return;
      }
      if (format === 'telegram') {
        if (!selected || !result.items.some(item => item.proxy === selected)) {
          toast = 'hint_expired';
          return;
        }
        if (window.confirm(t('scenario.telegramHint') + '\n\n' + t('gateway.telegram') + ' · ' + selected + '?')) {
          const item = result.items.find(row => row.proxy === selected);
          if (item.valid_until * 1000 <= Date.now()) toast = 'hint_expired';
          else window.location.href = telegramResultLink(selected);
        }
        return;
      }
      if (format === 'clash' && !result.clash) {
        toast = 'hint_expired';
        return;
      }
      const body = format === 'json' ? JSON.stringify(result,null,2) + '\n' :
        format === 'clash' ? result.clash : text;
      const blob = new Blob([body], {type:format === 'json' ? 'application/json' : 'text/plain;charset=utf-8'});
      await saveAsFallback(blob, 'quick-find.' + (format === 'clash' ? 'yaml' : format));
      toast = 'download';
    } catch (e) {
      last = null;
      toast = explain(e);
    } finally {
      if (!visible()) last = null;
      busy = false;
      render();
      if (toast === 'copyFailed' && visible()) { list.focus(); list.select(); }
    }
  }
  savedOnly.addEventListener('change', () => {
    ++ticket;
    confirm.checked = false;
    savedRequest = last = job = wizard = null;
    toast = '';
    fill();
    if (savedOnly.checked) render();
    else load();
  });
  for (const input of fields) input.addEventListener('input', () => {
    confirm.checked = false;
    if (savedOnly.checked) {
      last = savedRequest = null;
      toast = '';
    }
    render();
  });
  function visibility() {
    if (visible()) {
      if (!catalog) load();
      else if (job) poll();
    } else {
      pendingProfile = null;
      clearTimeout(timer);
      confirm.checked = false;
      if (!busy) ++ticket;
      last = savedRequest = null;
      render();
    }
  }
  panel.addEventListener('toggle', visibility);
  document.addEventListener('pwb:tab', visibility);
  document.addEventListener('visibilitychange', visibility);
  window.addEventListener('focus', () => {
    if (visible() && last?.cached_only) render();
  });
  document.addEventListener('pwb:language', translate);
  window.addEventListener('pagehide', () => {
    clearTimeout(timer);
    last = savedRequest = null;
    render();
  });
  translate();
})();
