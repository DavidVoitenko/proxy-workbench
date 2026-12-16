(() => {
  'use strict';
  const page = document.getElementById('page-scan');
  if (!page || document.getElementById('collection-find')) return;
  const label = (key, vars) => uiLabel('findDesk.' + key, vars);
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
  const main = node('div', 'field-grid');
  const collection = field(main, 'collection', node('select'));
  const profile = field(main, 'profile', node('select'));
  collection.required = profile.required = true;
  const want = number(main, 'want', 5, 1000);
  const protocol = field(main, 'protocol', node('select'));
  for (const scheme of ['all','http','https','socks4','socks5']) protocol.add(new Option('', scheme));
  const countries = field(main, 'countries', node('input'));
  countries.type = 'text';
  countries.maxLength = 512;
  countries.spellcheck = false;
  const deadline = number(main, 'deadline', 60, 86400);
  const limits = node('div', 'field-grid');
  const requests = number(limits, 'requests', 100, 1000000);
  const mib = number(limits, 'mib', 8, 1024);
  const workers = number(limits, 'workers', 8, 64);
  const rate = number(limits, 'rate', 8, 100);
  const advanced = node('details', 'advanced-accordion', text('summary','limits'),
    node('div','accordion-content', limits, text('p','quotaNote','hint')));
  const confirm = node('input');
  Object.assign(confirm, {type:'checkbox', required:true, autocomplete:'off', id:'find-desk-permission'});
  const recent = node('select');
  const recentBox = node('label', '', text('span','history'), recent);
  recentBox.hidden = true;
  recent.addEventListener('change', () => {
    if (busy || !recent.value || recent.value === job) return;
    clearTimeout(timer);
    ++ticket;
    confirm.checked = false;
    last = null;
    job = recent.value;
    running = true;
    render();
    poll();
  });
  const resume = button('resume','primary', resumeSearch);
  const refresh = button('refresh','light', load);
  const run = text('button','start','button primary');
  run.type = 'submit';
  run.id = 'find-desk-start';
  const stop = button('stop', 'danger', cancel);
  const form = node('form','',text('p','scopeNote','hint'),main,advanced,
    node('label','check-label',confirm,text('span','permission')),node('div','button-row',run,stop,refresh));
  const notice = node('p','hint');
  notice.setAttribute('role','status');
  const progress = node('progress');
  progress.id = 'find-desk-progress';
  const summary = node('p','hint');
  summary.setAttribute('aria-live','polite');
  const metrics = node('p','hint');
  const scope = node('p','hint');
  const message = node('p','hint');
  const report = node('div','',scope,progress,summary,metrics,message,resume);
  const list = node('textarea','mono-textarea');
  Object.assign(list, {readOnly:true, rows:6, spellcheck:false, autocomplete:'off'});
  const txt = button('saveText','light', () => save(false));
  const json = button('saveJson','light', () => save(true));
  const output = node('div','',list,node('div','button-row',txt,json),text('p','privacy','hint'));
  report.hidden = output.hidden = true;
  panel.append(title, node('div','accordion-content', recentBox, form, notice, report, output));
  const anchor = document.getElementById('quick-start');
  if (anchor) anchor.after(panel);
  else page.querySelector('.page-heading')?.after(panel);

  let ticket = 0, timer = null, job = null, running = false, busy = false;
  let catalog = null, last = null, toast = '';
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
    recentBox.hidden = !history.length;
    choices(recent, history.map(r => new Option(label('historyItem', {
      name:r.name, time:new Date(r.created_at * 1000).toLocaleString(), id:r.id.slice(-8),
      state:label('state_' + r.state)
    }), r.id)), job || catalog.current);
    const previous = profile.selectedOptions[0]?.dataset.ref;
    choices(collection, catalog.collections.map(c => new Option(label('collectionOption',
      {name:c.name, count:c.size}), c.id)), collection.value);
    const options = catalog.profiles.map((p, index) => {
      const o = new Option(label('profileOption', {name:p.name, revision:p.revision}), String(index));
      o.dataset.ref = JSON.stringify([p.id,p.revision]);
      return o;
    });
    const match = options.find(o => o.dataset.ref === previous);
    choices(profile, options, match?.value);
  }
  function render() {
    const ready = Boolean(catalog?.worker && collection.value && profile.value);
    for (const input of fields) input.disabled = busy || running;
    confirm.disabled = busy || running || !ready;
    run.disabled = busy || running || !ready || !confirm.checked;
    stop.hidden = !running;
    stop.disabled = busy || !job;
    refresh.disabled = busy;
    recent.disabled = busy;
    resume.hidden = last?.state !== 'paused' || !catalog?.worker;
    resume.disabled = busy || running;
    txt.disabled = json.disabled = busy || running;
    const hint = toast || (catalog && (!catalog.worker ? 'error_worker' :
      !catalog.collections.length ? 'noLists' : !catalog.profiles.length ? 'noProfiles' : ''));
    notice.textContent = hint ? label(hint) : '';
    notice.hidden = !hint;
    report.hidden = !last;
    list.value = '';
    output.hidden = true;
    if (!last) return;
    const state = ['queued','running','paused','cancelled','failed','timed_out','succeeded','partial'].includes(last.state)
      ? last.state : 'failed';
    const name = catalog?.collections.find(c => c.id === last.collection_id)?.name || last.collection_id;
    scope.textContent = label('context',{collection:name, profile:last.profile_id, revision:last.profile_revision});
    progress.max = last.requested;
    progress.value = Math.min(last.found, last.requested);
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
      const reason = ['cancelled','paused','timed_out','failed'].includes(state) ? state : last.reason;
      message.textContent = label('missing', {count:last.missing}) + ' ' + label('hint_' + reason);
      if (last.next_attempt_at) message.textContent += ' ' + label('retry', {
        when:new Date(last.next_attempt_at * 1000).toLocaleString()
      });
    }
    if (!running && last.items?.length) {
      list.value = last.items.map(item => item.proxy).join('\n');
      output.hidden = false;
    }
  }
  function translate() {
    for (const n of [openButton,...panel.querySelectorAll('[data-find-label]')]) {
      n.textContent = label(n.dataset.findLabel);
    }
    for (const o of protocol.options) o.textContent = label('protocol_' + o.value);
    countries.placeholder = label('countryExample');
    list.setAttribute('aria-label', label('results'));
    progress.setAttribute('aria-label', label('progressName'));
    fill();
    render();
  }
  function next() {
    clearTimeout(timer);
    if (visible() && job && running) timer = setTimeout(poll, 900);
  }
  async function load() {
    if (busy) return;
    clearTimeout(timer);
    const serial = ++ticket;
    busy = true;
    toast = 'loading';
    confirm.checked = false;
    render();
    try {
      const data = await send({action:'options'});
      if (serial !== ticket) return;
      catalog = data;
      fill();
      toast = '';
      if (job !== data.current && !data.recent?.some(row => row.id === job)) {
        last = null;
        job = data.current;
        running = Boolean(job);
      }
    } catch (e) {
      toast = explain(e);
    } finally {
      if (serial === ticket) {
        busy = false;
        render();
        if (job && !toast) poll();
        else next();
      }
    }
  }
  async function poll() {
    clearTimeout(timer);
    if (busy || !job || !visible()) return;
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
    if (busy || running || !confirm.checked || !collection.value || !profile.value) return;
    const chosen = catalog.profiles[Number(profile.value)];
    const body = {action:'start',confirm:true,collection_id:collection.value,profile_id:chosen.id,
      profile_revision:chosen.revision,protocol:protocol.value,countries:countries.value.trim(),
      want:want.valueAsNumber,max_requests:requests.valueAsNumber,max_bytes:mib.valueAsNumber*1048576,
      workers:workers.valueAsNumber,rate:rate.valueAsNumber,deadline:deadline.valueAsNumber};
    clearTimeout(timer);
    ++ticket;
    busy = true;
    toast = 'preparing';
    last = null;
    confirm.checked = false;
    render();
    try {
      const reply = await send(body);
      job = reply.job_id;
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
  async function resumeSearch() {
    if (busy || running || !job || last?.state !== 'paused' || last.job_id !== job) return;
    const name = catalog.collections.find(c => c.id === last.collection_id)?.name || last.collection_id;
    if (!window.confirm(label('resumePrompt', {name}))) return;
    ++ticket;
    busy = true;
    confirm.checked = false;
    toast = 'resuming';
    render();
    try {
      await send({action:'resume',job_id:job,last_seq:last.last_seq,confirm:true});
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
  async function save(asJson) {
    if (busy || running || !job) return;
    const serial = ++ticket;
    busy = true;
    toast = '';
    render();
    try {
      const result = await send({action:'result',job_id:job});
      if (serial !== ticket || result.job_id !== job || !visible()) return;
      last = result;
      if (!result.items.length) return;
      const body = asJson ? JSON.stringify(result,null,2) + '\n' : result.items.map(item => item.proxy + '\n').join('');
      const blob = new Blob([body], {type:asJson ? 'application/json' : 'text/plain;charset=utf-8'});
      await saveAsFallback(blob, asJson ? 'quick-find.json' : 'quick-find.txt');
      toast = 'download';
    } catch (e) {
      last = null;
      toast = explain(e);
    } finally {
      busy = false;
      render();
    }
  }
  for (const input of fields) input.addEventListener('input', () => {
    confirm.checked = false;
    render();
  });
  function visibility() {
    if (visible()) {
      if (!catalog) load();
      else if (job) poll();
    } else {
      clearTimeout(timer);
      confirm.checked = false;
      if (!busy) ++ticket;
      last = null;
      render();
    }
  }
  panel.addEventListener('toggle', visibility);
  document.addEventListener('pwb:tab', visibility);
  document.addEventListener('visibilitychange', visibility);
  document.addEventListener('pwb:language', translate);
  window.addEventListener('pagehide', () => {
    clearTimeout(timer);
    list.value = '';
    last = null;
  });
  translate();
})();
