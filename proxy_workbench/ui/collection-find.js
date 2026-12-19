(() => {
  'use strict';
  const page = document.getElementById('page-scan');
  if (!page || document.getElementById('collection-find')) return;
  function label(key, vars) {
    if (key === 'commonWant') key = 'want';
    if (key === 'commonLatency') key = 'maxLatency';
    if (key === 'commonValid') key = 'minValidSeconds';
    if (key === 'commonRefresh') key = 'refresh';
    if (key === 'regionTitle') return uiLabel('regionOptions.title');
    if (key === 'regionPreview') return uiLabel('regionOptions.show');
    if (key === 'maxLatency') return t('filter.maxLatency');
    if (key === 'stableOnly') return t('workspace.personal.stableOnly');
    return uiLabel('findDesk.' + key, vars);
  }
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
  const stable = field(main, 'stableOnly', node('input'));
  stable.type = 'checkbox';
  stable.parentElement.className = 'check-label';
  stable.parentElement.prepend(stable);
  const criteria = node('p','hint');
  criteria.id = 'find-desk-stability';
  stable.setAttribute('aria-describedby', criteria.id);
  const filters = [{want,maxItems,protocol,countries,latency,minValid,stable}];
  const firstHeading = node('strong');
  const extraFilters = node('div');
  const add = button('addFilter','light', addFilter);
  const comparison = node('div','', extraFilters, node('div','button-row',add), text('p','compareNote','hint'));
  const choicesBox = node('div','field-grid');
  choicesBox.setAttribute('role','radiogroup');
  const selectionBox = node('div','',text('p','selectFilter','hint'),choicesBox);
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
  const regional = node('input');
  Object.assign(regional, {type:'checkbox', autocomplete:'off', id:'find-desk-regional'});
  const region = node('select');
  region.id = 'find-desk-region';
  region.autocomplete = 'off';
  const review = button('regionPreview','light', previewRegion);
  const reviewBox = node('div');
  reviewBox.id = 'find-desk-review';
  reviewBox.setAttribute('aria-live', 'polite');
  const approve = node('input');
  Object.assign(approve, {type:'checkbox', autocomplete:'off', id:'find-desk-approve'});
  const regionHint = node('p','hint');
  const regionOptions = node('div','',regionHint,
    node('label','',text('span','regionTitle'),region),node('div','button-row',review),reviewBox,
    node('label','check-label',approve,text('span','regionConsent')));
  const regionPanel = node('div','',node('label','check-label',regional,text('span','regional')),regionOptions);
  const activeRegion = node('div');
  activeRegion.id = 'find-desk-current-region';
  let reviewed = null;
  function resetReview() {
    reviewed = null;
    approve.checked = confirm.checked = false;
  }
  function releaseLabel(item) {
    return uiLabel('regionOptions.release', {...item, expires:new Date(item.expires_at * 1000).toLocaleString(lang)});
  }
  function showRegion(box, item, limits) {
    box.replaceChildren();
    if (!item) return;
    if (item.unavailable) {
      box.append(node('p','text-muted-warn',item.country + ' · r' + item.revision + ' · ' + label('regionChanged')));
      return;
    }
    const rows = node('tbody');
    for (const field of ['workers','rate','timeout','max_bytes','request_profile']) {
      const value = source => settingsImportValue(field, 'value', source[field]);
      rows.append(node('tr','',node('th','',settingsImportField(field)),
        node('td','',value(item.options)),node('td','',value(item.effective))));
    }
    const header = node('tr','',node('th'),node('th','',uiLabel('regionOptions.proposed')),
      node('th','',uiLabel('provider.limitEffective')));
    box.append(node('strong','',releaseLabel(item)),
      node('p','text-muted-warn',item.warning[lang === 'ru' ? 'ru' : 'en']),
      node('div','table-wrap',node('table','',node('thead','',header),rows)),
      node('p','hint',[label('requests') + ' · ' + limits.max_requests, label('mib') + ' · ' + limits.max_bytes / 1048576,
        label('deadline') + ' · ' + (limits.max_seconds ?? limits.deadline)].join(' / ')),
      node('p','hint',uiLabel('presetLocal.publisher'), ' ', node('code','',item.publisher_sha256.match(/.{1,8}/g).join(' '))),
      node('p','hint',uiLabel('presetLocal.digest'), ' ', node('code','',item.release_sha256.match(/.{1,8}/g).join(' '))));
  }
  function liveFields() {
    return {protocol:protocol.value,countries:countries.value.trim(),want:want.valueAsNumber,max_items:maxItems.valueAsNumber,
      max_requests:requests.valueAsNumber,max_bytes:mib.valueAsNumber*1048576,workers:workers.valueAsNumber,
      rate:rate.valueAsNumber,deadline:deadline.valueAsNumber};
  }
  async function previewRegion() {
    if (busy || running || !regional.checked || savedOnly.checked || !region.value || !profile.value) return;
    const chosen = catalog.profiles[Number(profile.value)];
    if (!chosen || !form.reportValidity()) return;
    clearTimeout(timer);
    ++ticket;
    resetReview();
    const body = {action:'region_preview',collection_id:collection.value,profile_id:chosen.id,
      profile_revision:chosen.revision,...liveFields(),region:JSON.parse(region.value)};
    busy = true;
    toast = 'preparing';
    render();
    try {
      const reply = await send(body);
      if (visible()) reviewed = {...reply, body};
      toast = '';
    } catch (e) {
      toast = explain(e);
    } finally {
      busy = false;
      render();
    }
  }
  function showRegionControls(saved, ready) {
    const enabled = !saved && regional.checked;
    const locked = busy || running;
    regionPanel.hidden = saved;
    regional.disabled = saved || locked;
    regionOptions.hidden = !enabled;
    region.disabled = review.disabled = !enabled || locked || !catalog?.region?.countries;
    review.disabled ||= !region.value || !ready || profile.value === 'wizard';
    region.required = enabled;
    regionHint.textContent = !catalog?.region?.countries ? label('regionChanged') :
      profile.value === 'wizard' ? label('regionProfile') : label('regionHint');
    maxItems.max = enabled ? 500 : 5000;
    maxItems.parentElement.querySelector('span').textContent = enabled ? label('regionSize') : label('maxItems');
    approve.parentElement.hidden = !enabled || !reviewed;
    approve.disabled = !enabled || !reviewed || locked;
    showRegion(reviewBox, reviewed?.region, reviewed?.body);
    showRegion(activeRegion, last?.region, last?.limits);
    return !enabled || Boolean(reviewed && approve.checked && region.value && profile.value !== 'wizard');
  }
  regional.addEventListener('change', () => {
    if (regional.checked && maxItems.valueAsNumber > 500) maxItems.value = 500;
    editField();
  });
  region.addEventListener('change', editField);
  approve.addEventListener('change', () => { confirm.checked = false; render(); });
  const recent = node('select');
  const recentBox = node('label', '', text('span','history'), recent);
  recentBox.hidden = true;
  recent.addEventListener('change', () => {
    if (busy || savedOnly.checked || common.checked || !recent.value || recent.value === job) return;
    clearTimeout(timer);
    ++ticket;
    confirm.checked = false;
    last = null;
    job = recent.value;
    running = true;
    render();
    poll();
  });
  const common = node('input');
  Object.assign(common, {type:'checkbox', autocomplete:'off', id:'find-desk-common'});
  const commonMode = node('label','check-label',common,text('span','common'));
  const commonJobs = node('div');
  commonJobs.id = 'find-desk-common-jobs';
  commonJobs.setAttribute('role','group');
  const commonCount = node('p','hint');
  commonCount.setAttribute('aria-live','polite');
  const commonFields = node('div','field-grid');
  const commonWant = number(commonFields,'commonWant',1,500);
  const commonLimit = number(commonFields,'commonLimit','',1000);
  commonLimit.required = false;
  const commonLatency = number(commonFields,'commonLatency','',600000);
  Object.assign(commonLatency, {required:false, min:0, step:'any'});
  const commonValid = number(commonFields,'commonValid',0,86400);
  commonValid.min = 0;
  const commonRun = text('button','showCommon','button primary');
  commonRun.id = 'find-desk-showCommon';
  commonRun.type = 'submit';
  const commonRefresh = button('commonRefresh','light', load);
  const commonForm = node('form','',text('strong','history'),text('p','commonNote','hint'),commonJobs,
    commonCount,commonFields,node('div','button-row',commonRun,commonRefresh));
  commonForm.addEventListener('submit', readCommon);
  commonJobs.addEventListener('change', editField);
  common.addEventListener('change', () => {
    clearTimeout(timer);
    ++ticket;
    resetReview();
    job = last = savedRequest = null;
    toast = '';
    fill();
    if (common.checked) render();
    else load();
  });
  const resume = button('resume','primary', () => resumeSearch(false));
  const advance = button('advance','primary', () => resumeSearch(true));
  const refresh = button('refresh','light', load);
  const run = text('button','start','button primary');
  run.type = 'submit';
  run.id = 'find-desk-start';
  const stop = button('stop', 'danger', cancel);
  const form = node('form','',text('p','scopeNote','hint'),
    node('label','check-label',savedOnly,text('span','savedOnly')),savedNote,firstHeading,main,comparison,criteria,advanced,regionPanel,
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
  const report = node('div','',scope,progress,summary,metrics,message,activeRegion,node('div','button-row',resume,advance,adjust,widen));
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
  panel.append(title, node('div','accordion-content', recentBox, commonMode, commonForm, form, notice,
    selectionBox, report, output, sources));
  const anchor = document.getElementById('quick-start');
  if (anchor) anchor.after(panel);
  else page.querySelector('.page-heading')?.after(panel);

  let ticket = 0, timer = null, job = null, running = false, busy = false;
  let catalog = null, last = null, toast = '', wizard = null;
  let savedRequest = null, expiryTimer = null;
  let groups = [], selectedGroup = 0;
  function fillCommon(history) {
    const chosen = new Set(commonSelection());
    commonJobs.replaceChildren();
    commonJobs.setAttribute('aria-label', label('history'));
    if (!common.checked) return;
    for (const row of history) {
      if (!row.frozen || !Number.isInteger(row.requested) || ['queued','running'].includes(row.state)) continue;
      const saved = catalog.profiles.find(p => p.id === row.profile_id && p.revision === row.profile_revision);
      if (!saved) continue;
      const input = node('input');
      Object.assign(input, {type:'checkbox', value:row.id, checked:chosen.has(row.id), autocomplete:'off'});
      const info = label('historyItem', {name:row.name, time:new Date(row.created_at * 1000).toLocaleString(),
        id:row.id.slice(-8), state:label('state_' + row.state)});
      const name = label('profileOption', {name:saved.name, revision:saved.revision});
      commonJobs.append(node('label','check-label', input, node('span','',name + ' · ' + info)));
    }
  }
  function commonSelection() {
    return Array.from(commonJobs.querySelectorAll('input:checked'), input => input.value);
  }
  function renderCommon() {
    commonMode.hidden = savedOnly.checked || (!common.checked && !catalog?.recent?.length);
    common.disabled = busy || running;
    commonForm.hidden = !common.checked;
    form.hidden = common.checked;
    if (!common.checked) return;
    const ids = commonSelection();
    const history = catalog.recent || [];
    const selected = history.filter(row => ids.includes(row.id));
    const count = ids.length;
    for (const input of commonJobs.querySelectorAll('input')) {
      const row = history.find(item => item.id === input.value);
      input.disabled = busy || (!input.checked && (count >= 8 ||
        (count && selected[0].collection_id !== row.collection_id)));
    }
    commonWant.max = Math.min(Math.floor(1000 / Math.max(2,count)), commonLimit.valueAsNumber || 1000,
      ...selected.map(row => row.requested));
    commonLimit.min = commonWant.valueAsNumber || 1;
    commonLatency.setCustomValidity(commonLatency.valueAsNumber === 0 ? label('error_invalid') : '');
    commonCount.textContent = label('commonCount', {count, limit:count < 2 ? 0 : commonWant.max});
    commonRun.disabled = busy || count < 2;
    commonRefresh.disabled = busy;
  }
  async function readCommon(event) {
    event.preventDefault();
    if (!common.checked || busy || running || !visible()) return;
    const body = {action:'common', job_ids:commonSelection(), want:commonWant.valueAsNumber,
      min_valid_seconds:commonValid.valueAsNumber};
    if (commonLimit.value) body.match_limit = commonLimit.valueAsNumber;
    if (commonLatency.value) body.max_latency_ms = commonLatency.valueAsNumber;
    savedRequest = body;
    last = null;
    busy = true;
    toast = 'loading';
    render();
    try {
      const reply = await send(body);
      toast = '';
      if (savedRequest === body && visible() && reply.type === 'matches.intersection') showSaved(reply, 0);
    } catch (e) {
      toast = explain(e);
    } finally {
      busy = false;
      render();
    }
  }
  function resetFilters() {
    filters.length = 1;
    extraFilters.replaceChildren();
  }
  function addFilter() {
    if (!savedOnly.checked || busy || running || filters.length >= 8) return;
    const grid = node('div','field-grid two');
    const filter = {};
    for (const key of Object.keys(filters[0])) {
      const source = filters[filters.length - 1][key];
      const wrapper = source.parentElement.cloneNode(true);
      const field = filter[key] = wrapper.querySelector('input,select');
      field.removeAttribute('id');
      if (field.type === 'checkbox') field.checked = source.checked;
      else field.value = source.value;
      field.addEventListener('input', editField);
      grid.append(wrapper);
    }
    filter.heading = node('strong');
    filter.remove = node('button','button light');
    filter.remove.type = 'button';
    filter.remove.addEventListener('click', () => {
      filters.splice(filters.indexOf(filter), 1);
      filter.box.remove();
      editField();
      add.focus();
    });
    filter.box = node('div','',node('div','button-row', filter.heading, filter.remove), grid);
    filter.box.setAttribute('role','group');
    extraFilters.append(filter.box);
    filters.push(filter);
    editField();
    filter.want.focus();
  }
  function renderFilters(saved) {
    comparison.hidden = !saved;
    criteria.hidden = !saved || !filters.some(filter => filter.stable.checked);
    firstHeading.hidden = filters.length < 2;
    firstHeading.textContent = label('filterNumber', {n:1});
    add.disabled = busy || running || filters.length >= 8;
    const total = filters.reduce((sum, filter) => sum + filter.want.valueAsNumber, 0);
    want.setCustomValidity(saved && total > 1000 ? label('compareNote') : '');
    filters.forEach((filter, index) => {
      filter.maxItems.min = filter.want.valueAsNumber || 1;
      filter.latency.setCustomValidity(saved && filter.latency.valueAsNumber === 0 ? label('error_invalid') : '');
      if (!index) return;
      const name = label('filterNumber', {n:index + 1});
      filter.heading.textContent = name;
      filter.box.setAttribute('aria-label', name);
      filter.remove.textContent = label('removeFilter', {n:index + 1});
      filter.remove.disabled = busy || running;
      for (const key of Object.keys(filters[0])) filter[key].disabled = !saved || busy || running;
    });
  }
  function filterValues(filter) {
    const values = {protocol:filter.protocol.value,countries:filter.countries.value.trim(),
      want:filter.want.valueAsNumber,max_items:filter.maxItems.valueAsNumber,
      min_valid_seconds:filter.minValid.valueAsNumber};
    if (filter.stable.checked) values.stable_only = true;
    if (filter.latency.value !== '') values.max_latency_ms = filter.latency.valueAsNumber;
    return values;
  }
  function showSaved(reply, index) {
    const {groups:results, ...common} = reply;
    groups = results ? results.map(row => ({...common,...row})) : [reply];
    selectedGroup = index;
    last = groups[index];
  }
  function renderChoices() {
    if (!last?.cached_only) groups = [];
    selectionBox.hidden = groups.length < 2;
    if (selectionBox.hidden) {
      choicesBox.replaceChildren();
      return;
    }
    choicesBox.setAttribute('aria-label', label('selectFilter'));
    groups.forEach((row, index) => {
      let choice = choicesBox.children[index];
      if (!choice) {
        const radio = node('input');
        Object.assign(radio, {type:'radio', name:'find-desk-selection', value:String(index)});
        radio.addEventListener('change', () => {
          if (!radio.checked || busy || !groups[index]) return;
          selectedGroup = index;
          last = groups[index];
          toast = '';
          render();
        });
        choice = node('label','check-label', radio, node('span'));
        choicesBox.append(choice);
      }
      choice.firstChild.checked = index === selectedGroup;
      choice.firstChild.disabled = busy;
      choice.lastChild.textContent = [label('filterNumber',{n:index + 1}),
        uiLabel('runForecast.found',{found:row.found,total:row.requested}), label('missing',{count:row.missing}),
        label('protocol_' + row.protocol), row.countries.join(', ') || t('geo.countries') + ' · ' + t('filter.all'),
        label('filterLimits',{cap:row.max_items,seconds:row.min_valid_seconds}),
        label('maxLatency') + ' ≤ ' + (row.max_latency_ms ?? '∞'),
        row.stable_only ? label('stableOnly') : ''
      ].filter(Boolean).join(' · ');
    });
  }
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
      savedOnly.checked = regional.checked = common.checked = false;
      resetFilters();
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
  const errors = new Set(['cooldown','permission','invalid','countries','worker','busy','changed','unavailable','invalid_profile','duplicateFilter']);
  const visible = () => panel.open && !document.hidden && page.classList.contains('active');
  async function send(body) {
    const reply = await api('/api/collection-find', body, {timeoutMs:120000});
    if (reply?.ok !== true) throw Object.assign(new Error(), {code:reply?.code});
    return reply;
  }
  function explain(error) {
    if (error?.code === 'commonLimit') return 'error_commonLimit';
    if (error?.code === 'region_changed') return 'regionChanged';
    if (error?.code === 'protected_queue_size') return 'regionSize';
    if (['region_request_profile_mismatch','region_incompatible_profile','protected_profile_required'].includes(error?.code)) {
      return 'regionProfile';
    }
    return errors.has(error?.code) ? 'error_' + error.code : 'error_unavailable';
  }
  function choices(select, options, chosen) {
    select.replaceChildren(new Option(label('choose'), ''));
    for (const option of options) select.add(option);
    if (chosen && Array.from(select.options).some(o => o.value === chosen)) select.value = chosen;
  }
  function fill() {
    if (!catalog) return;
    const release = catalog.region;
    const selected = region.value;
    choices(region, (release?.countries || []).map(country => new Option(releaseLabel({...release, country}),
      JSON.stringify({country, revision:release.revision}))), selected);
    if (selected !== region.value) resetReview();
    const history = catalog.recent || [];
    recentBox.hidden = common.checked || savedOnly.checked || !history.length;
    fillCommon(history);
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
  function savedUntil(row, item) {
    const until = item.valid_until - row.min_valid_seconds;
    return row.stable_only ? Math.min(until, item.stability?.until ?? 0) : until;
  }
  // One local wake-up at the next strict boundary. The next explicit
  // search or export will check the full collection for replacements.
  function pruneSaved() {
    clearTimeout(expiryTimer);
    if (!last?.cached_only) return;
    const now = Date.now() / 1000;
    if (last.type === 'matches.intersection' &&
        (Math.floor(last.as_of * 1000) > Date.now() || last.items.some(item => savedUntil(last, item) <= now))) {
      // Never downgrade an all-or-nothing selection to a partial export.
      last = savedRequest = null;
      toast = 'commonChanged';
      return;
    }
    let remaining = Infinity;
    groups.forEach((row, index) => {
      const items = row.items.filter(item => savedUntil(row, item) > now);
      const lost = items.length !== row.items.length;
      if (lost || (!row.outdated && row.history_until <= now)) {
        groups[index] = {...row, items, found:items.length, reused:items.length, outdated:true,
          missing:row.requested - items.length, goal_met:items.length === row.requested};
        if (lost) toast = 'savedExpired';
      }
      if (row.history_until > now) remaining = Math.min(remaining, row.history_until - now);
      for (const item of items) remaining = Math.min(remaining, savedUntil(row, item) - now);
    });
    last = groups[selectedGroup];
    if (Number.isFinite(remaining)) expiryTimer = setTimeout(render, Math.min(2147483647, Math.ceil(remaining * 1000)));
  }
  function render() {
    pruneSaved();
    const saved = savedOnly.checked;
    renderFilters(saved);
    renderChoices();
    const ready = Boolean((saved || catalog?.worker) && collection.value && profile.value);
    for (const input of fields) input.disabled = busy || running;
    renderCommon();
    savedOnly.disabled = busy || running;
    if (!saved) stable.checked = false;
    savedNote.hidden = latency.parentElement.hidden = minValid.parentElement.hidden = stable.parentElement.hidden = !saved;
    latency.disabled = minValid.disabled = stable.disabled = !saved || busy || running;
    deadline.parentElement.hidden = advanced.hidden = confirm.parentElement.hidden = saved;
    if (saved) for (const input of [deadline,requests,mib,workers,rate]) input.disabled = true;
    if (profile.value === 'wizard' && wizard?.purpose === 'telegram') {
      protocol.value = 'socks5';
      protocol.disabled = true;
    }
    privateStart.disabled = busy;
    const approved = showRegionControls(saved, ready);
    confirm.disabled = saved || busy || running || !ready || !approved;
    run.textContent = label(saved ? 'showSaved' : 'start');
    run.disabled = busy || running || !ready || !approved || (!saved && !confirm.checked);
    stop.hidden = !running;
    stop.disabled = busy || !job;
    refresh.disabled = busy;
    recent.disabled = busy;
    resume.hidden = last?.state !== 'paused' || !catalog?.worker || Boolean(last?.region && !last.review);
    advance.hidden = !last?.can_advance || !catalog?.worker;
    advance.disabled = resume.disabled = busy || running;
    for (const control of [txt,json,copy,clash,telegram,adjust,widen,sources]) control.disabled = busy || running;
    if (saved && !last?.items.length) txt.disabled = json.disabled = copy.disabled = true;
    sources.hidden = common.checked || running || Boolean(catalog?.collections.length && !last?.missing);
    const hint = toast || (!common.checked && catalog && (!saved && !catalog.worker ? 'error_worker' :
      !catalog.collections.length ? 'noLists' : !wizard && !catalog.profiles.length ? 'noProfiles' : ''));
    notice.textContent = hint === 'copied' ? t('results.copied') :
      hint === 'copyFailed' ? t('toast.copyFailed') : hint ? label(hint) : '';
    notice.hidden = !hint;
    report.hidden = !last;
    list.value = '';
    output.hidden = true;
    if (!last) return;
    adjust.hidden = common.checked || saved || running;
    widen.hidden = saved || running || !last.missing || !last.countries?.length;
    const state = ['queued','running','paused','cancelled','failed','timed_out','succeeded','partial'].includes(last.state)
      ? last.state : 'failed';
    const name = catalog?.collections.find(c => c.id === last.collection_id)?.name || last.collection_id;
    scope.textContent = common.checked ? name + ' · ' + label('common') :
      label('context',{collection:name, profile:last.profile_id, revision:last.profile_revision});
    progress.max = last.requested;
    progress.value = Math.min(last.found, last.requested);
    if (last.cached_only) {
      summary.textContent = uiLabel('runForecast.found', {found:last.found, total:last.requested});
      const stamp = new Intl.DateTimeFormat(undefined, {dateStyle:'short',timeStyle:'medium'});
      metrics.textContent = label('selectedAt', {time:stamp.format(last.as_of * 1000)});
      message.textContent = last.missing ? label('missing', {count:last.missing}) : '';
      if (last.at_limit) message.textContent += ' ' + label('commonAtLimit');
      if (last.stable_only) {
        metrics.textContent += ' · ' + label('stableOnly');
        if (last.outdated) message.textContent += ' ' + label('historyChanged');
        else if (last.excluded) message.textContent += ' ' + label('stableMissing',
          {eligible:last.eligible, ...last.excluded});
      }
      list.value = last.items.map(item => {
        const latencyText = item.latency_ms == null ? label('unknown') : ms(item.latency_ms);
        const times = label('savedTimes', {checked:stamp.format(item.checked_at * 1000),
          until:stamp.format(item.valid_until * 1000)});
        const proof = item.stability;
        const rating = proof ? label('stableProof', {passed:proof.passed, checks:proof.checks,
          latest:stamp.format(proof.latest * 1000), until:stamp.format(proof.until * 1000)}) : '';
        return [item.proxy, item.country, latencyText, times, rating].filter(Boolean).join(' · ');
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
    if (last.region && last.remaining) metrics.textContent += ' · ' + uiLabel('outage.balance', {
      ...last.remaining, seconds:Math.floor(last.remaining.seconds)
    });
    if (running && last.eta_s != null) metrics.textContent += ' · ' + label('eta', {seconds:Math.ceil(last.eta_s)});
    message.textContent = '';
    if (!running && last.missing) {
      const reason = !advance.hidden ? 'advance' : ['cancelled','paused','timed_out','failed'].includes(state) ? state : last.reason;
      message.textContent = label('missing', {count:last.missing}) + ' ' + label('hint_' + reason, {count:last.limits.max_items});
      if (last.region && state === 'paused') message.textContent = label('missing', {count:last.missing});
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
    if (reviewed) approve.checked = confirm.checked = false;
    for (const n of [openButton,privateStart,...panel.querySelectorAll('[data-find-label]')]) {
      n.textContent = label(n.dataset.findLabel);
    }
    for (const filter of filters) {
      for (const o of filter.protocol.options) o.textContent = label('protocol_' + o.value);
      filter.countries.placeholder = label('countryExample');
    }
    criteria.textContent = t('workspace.stability.criteria');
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
    common.checked = false;
    resetFilters();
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
    if (common.checked) commonJobs.replaceChildren();
    if (savedOnly.checked || common.checked) {
      last = savedRequest = null;
      resetFilters();
    }
    toast = 'loading';
    resetReview();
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
      } else if (common.checked || savedOnly.checked || (wizard && !job && !hasRunning)) {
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
    if (busy || common.checked || savedOnly.checked || !job || !visible()) return;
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
    if (common.checked || busy || running || (!saved && !confirm.checked) || !collection.value || !profile.value) return;
    const chosen = catalog.profiles[Number(profile.value)];
    if (!chosen && (saved || profile.value !== 'wizard' || !wizard)) return;
    // Keep the user's choice when requesting replacements with unchanged filters.
    const selection = groups.length ? selectedGroup : 0;
    const body = {collection_id:collection.value};
    if (chosen) Object.assign(body, {action:saved ? 'saved' : 'start',
      profile_id:chosen.id,profile_revision:chosen.revision});
    else Object.assign(body, {action:'wizard',purpose:wizard.purpose,url:wizard.url});
    if (saved) {
      if (filters.length > 1) Object.assign(body, {action:'saved_batch',groups:filters.map(filterValues)});
      else Object.assign(body, filterValues(filters[0]));
      savedRequest = body;
    } else {
      Object.assign(body, liveFields(), {confirm:true});
      if (regional.checked) {
        if (!reviewed || !approve.checked || !region.value || !chosen) return;
        Object.assign(body, {region:JSON.parse(region.value),review:reviewed.review,confirm_region:true});
      }
      resetReview();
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
        if (savedRequest === body && visible() && reply.cached_only) showSaved(reply, selection);
        return;
      }
      job = reply.job_id;
      if (body.action === 'wizard' && !catalog.profiles.some(p => p.id === reply.profile_id)) {
        catalog.profiles.push({id:reply.profile_id,revision:reply.profile_revision,
          name:profile.selectedOptions[0].textContent});
      }
      catalog.current = job;
      catalog.recent = [{id:job, name:catalog.collections.find(c => c.id === body.collection_id)?.name ||
        body.collection_id, created_at:Date.now()/1000, state:reply.state, collection_id:body.collection_id,
        profile_id:reply.profile_id, profile_revision:reply.profile_revision, requested:body.want,
        frozen:true}, ...(catalog.recent || [])].slice(0,20);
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
    if (last.region && (forward || !last.review)) return;
    const warning = last.region ? [releaseLabel(last.region),last.region.warning[lang === 'ru' ? 'ru' : 'en'],
      label('regionConsent'),''].join('\n') : '';
    if (!window.confirm(warning + label(forward ? 'advancePrompt' : 'resumePrompt', {
      name, count:last.limits.max_items, profile:last.profile_id, revision:last.profile_revision
    }))) return;
    ++ticket;
    busy = true;
    confirm.checked = false;
    toast = 'resuming';
    render();
    try {
      const reply = await send({action:forward ? 'advance' : 'resume',job_id:job,last_seq:last.last_seq,confirm:true,
        ...(last.region ? {review:last.review,confirm_region:true} : {})});
      if (forward) {
        job = catalog.current = reply.job_id;
        catalog.recent = [{id:job, name, created_at:Date.now()/1000, state:reply.state,
          collection_id:last.collection_id, profile_id:last.profile_id, profile_revision:last.profile_revision,
          requested:last.requested, frozen:true},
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
    resetReview();
    regional.checked = Boolean(last.region);
    region.value = last.region ? JSON.stringify({country:last.region.country, revision:last.region.revision}) : '';
    advanced.open = !anyCountry;
    toast = '';
    render();
    form.scrollIntoView({block:'start'});
    (anyCountry ? countries : profile).focus();
  }
  adjust.addEventListener('click', () => editSearch(false));
  widen.addEventListener('click', () => editSearch(true));
  list.addEventListener('copy', event => {
    if (!last?.cached_only) return;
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
      const reply = await send(query || {action:format === 'clash' ? 'clash' : 'result',job_id:job});
      if (serial !== ticket || !visible()) return;
      if (query ? savedRequest !== query || !reply.cached_only : reply.job_id !== job) return;
      const changed = last !== displayed;
      if (query) showSaved(reply, selectedGroup);
      else last = reply;
      const result = last;
      // A saved search may substitute a new winner after expiry or revocation.
      // Show any changes before letting a second click copy or download them.
      if (query && (changed || JSON.stringify(displayed.items) !== JSON.stringify(result.items)
          || (common.checked && (result.type !== displayed.type || result.collection_id !== displayed.collection_id
              || Math.floor(result.as_of * 1000) > Date.now()))
          || result.history_until <= Date.now() / 1000
          || result.items.some(item => savedUntil(result, item) <= Date.now() / 1000))) {
        toast = common.checked ? 'commonChanged' : 'hint_expired';
        return;
      }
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
    resetFilters();
    resetReview();
    savedRequest = last = job = wizard = null;
    toast = '';
    fill();
    if (savedOnly.checked) render();
    else load();
  });
  function editField(event) {
    resetReview();
    toast = '';
    if (savedOnly.checked || common.checked) {
      if (event?.target === collection || event?.target === profile) resetFilters();
      last = savedRequest = null;
    }
    render();
  }
  for (const input of fields) input.addEventListener('input', editField);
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
