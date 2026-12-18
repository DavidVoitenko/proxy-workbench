(() => {
  'use strict';
  const root = document.getElementById('redirect-review');
  if (!root) return;

  const MIN_REGIONS = 2;
  const MAX_REGIONS = 12;
  const MAX_DOMAINS = 16;
  const MIN_STEPS = 1;
  const MAX_STEPS = 50;
  const DEFAULT_STEPS = 10;
  const MAX_HAR_BYTES = 4 * 1024 * 1024;
  const MAX_TOTAL_BYTES = 12 * 1024 * 1024;
  const REGION_RE = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,39}$/;

  const RESULT_KEYS = {
    same: 'result_same',
    different: 'result_different',
    incomplete: 'result_incomplete',
    ambiguous: 'result_ambiguous',
  };
  const RESULT_BADGE = {
    same: 'badge pass',
    different: 'badge warn',
    incomplete: 'badge subtle',
    ambiguous: 'badge warn',
  };
  const OUTCOME_KEYS = {
    final: 'outcome_final',
    left_domain: 'outcome_left_domain',
    loop: 'outcome_loop',
    step_limit: 'outcome_step_limit',
    missing_location: 'outcome_missing_location',
    invalid_location: 'outcome_invalid_location',
    target_not_observed: 'outcome_target_not_observed',
    no_response: 'outcome_no_response',
  };
  const ISSUE_KEYS = {
    https_downgrade: 'issue_https_downgrade',
    method_not_preserved: 'issue_method_not_preserved',
    final_error_status: 'issue_final_error_status',
  };
  const FIELD_KEYS = {
    steps: 'field_steps',
    hop_status: 'field_hop_status',
    hop_route: 'field_hop_route',
    outcome: 'field_outcome',
    final_status: 'field_final_status',
    final_host: 'field_final_host',
    final_resource: 'field_final_resource',
    issues: 'field_issues',
  };
  const LOC_KEYS = {
    relative: 'loc_relative',
    scheme_relative: 'loc_scheme_relative',
    absolute: 'loc_absolute',
  };
  const HOST_KEYS = {
    same: 'host_same',
    start_host: 'host_start_host',
    allowed_other: 'host_allowed_other',
    outside: 'host_outside',
  };
  const SCHEME_KEYS = {
    same: 'scheme_same',
    upgrade: 'scheme_upgrade',
    downgrade: 'scheme_downgrade',
  };
  const ERROR_CODES = new Set([
    'invalid_request',
    'invalid_domain',
    'invalid_region_count',
    'invalid_region_label',
    'duplicate_region_label',
    'duplicate_har_content',
    'invalid_baseline',
    'invalid_max_steps',
    'har_too_large',
    'invalid_har',
    'too_many_starts',
    'invalid_before',
    'invalid_after',
    'incompatible_hars',
    'invalid_max_rows',
  ]);
  const FILTERS = [
    ['all', 'filterAll'],
    ['problems', 'filterProblems'],
    ['different', 'filterDifferent'],
    ['broken', 'filterBroken'],
    ['issues', 'filterIssues'],
    ['incomplete', 'filterIncomplete'],
    ['ambiguous', 'filterAmbiguous'],
    ['same', 'filterSame'],
  ];

  const label = (key, values) => uiLabel('redirectReview.' + key, values);
  const countFmt = (value) => (typeof fmt === 'function' ? fmt(value) : String(value));

  function node(tag, className, ...children) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    el.append(...children);
    return el;
  }

  function button(text, onClick, className = 'button light') {
    const el = node('button', className, text);
    el.type = 'button';
    el.addEventListener('click', onClick);
    return el;
  }

  function badge(text, className = 'badge subtle') {
    return node('span', className, text);
  }

  function tableWrap(headers, rows, labelledBy) {
    const wrap = node('div', 'table-wrap');
    wrap.tabIndex = 0;
    wrap.setAttribute('role', 'region');
    if (labelledBy) wrap.setAttribute('aria-labelledby', labelledBy);
    const thead = node('thead', '', node('tr', '', ...headers.map((h) => node('th', '', h))));
    const tbody = node('tbody', '', ...rows);
    wrap.append(node('table', '', thead, tbody));
    return wrap;
  }

  function hostTab() {
    const explicit = root.dataset?.tab || root.getAttribute?.('data-tab');
    if (explicit) return explicit;
    const page = root.closest?.('[id^="page-"]');
    if (page && typeof page.id === 'string' && page.id.startsWith('page-')) {
      return page.id.slice(5);
    }
    let cursor = root.parentNode;
    while (cursor) {
      if (typeof cursor.id === 'string' && cursor.id.startsWith('page-')) {
        return cursor.id.slice(5);
      }
      cursor = cursor.parentNode;
    }
    return null;
  }

  function mapLabel(table, value, fallback) {
    return Object.hasOwn(table, value) ? label(table[value]) : fallback;
  }

  function formatOutcomeOrStatus(value) {
    if (typeof value === 'number') return String(value);
    if (typeof value === 'string' && Object.hasOwn(OUTCOME_KEYS, value)) {
      return label(OUTCOME_KEYS[value]);
    }
    return '—';
  }

  function parseDomains(raw) {
    const seen = new Set();
    const list = [];
    for (const part of String(raw || '').split(/[\s,]+/)) {
      const cleaned = part.trim().replace(/\.+$/, '').toLowerCase();
      if (!cleaned) continue;
      if (!seen.has(cleaned)) {
        seen.add(cleaned);
        list.push(cleaned);
      }
    }
    return list;
  }

  async function readHarText(file) {
    if (!file || typeof file.size !== 'number' || file.size <= 0) {
      throw {code: 'invalid_har'};
    }
    if (file.size > MAX_HAR_BYTES) {
      throw {code: 'har_too_large'};
    }
    let text;
    if (typeof file.arrayBuffer === 'function') {
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (bytes.byteLength === 0) throw {code: 'invalid_har'};
      if (bytes.byteLength > MAX_HAR_BYTES) throw {code: 'har_too_large'};
      try {
        text = new TextDecoder('utf-8', {fatal: true}).decode(bytes);
      } catch {
        throw {code: 'invalid_har'};
      }
    } else if (typeof file.text === 'function') {
      text = await file.text();
    } else {
      throw {code: 'invalid_har'};
    }
    if (typeof text !== 'string' || !text.trim()) {
      throw {code: 'invalid_har'};
    }
    return text;
  }

  let revision = 0;
  let busy = false;
  let lastReport = null;
  let filterMode = 'all';

  let domainInput;
  let rowsContainer;
  let addRegionBtn;
  let baselineSelect;
  let maxStepsInput;
  let compareBtn;
  let clearBtn;
  let statusNode;
  let outputNode;
  let regionRows = [];
  let switchBtn;
  let pairControls;

  function setStatus(text) {
    if (statusNode) statusNode.textContent = text || '';
  }

  function updateControls() {
    switchBtn.disabled = busy;
    if (pairControls) {
      for (const control of pairControls) control.disabled = busy;
      return;
    }
    addRegionBtn.disabled = busy || regionRows.length >= MAX_REGIONS;
    compareBtn.disabled = busy;
    clearBtn.disabled = busy;
    domainInput.disabled = busy;
    baselineSelect.disabled = busy;
    maxStepsInput.disabled = busy;
    const canRemove = regionRows.length > MIN_REGIONS;
    for (const row of regionRows) {
      row.labelInput.disabled = busy;
      row.fileInput.disabled = busy;
      row.removeBtn.disabled = busy || !canRemove;
    }
  }

  function invalidateReport() {
    revision++;
    lastReport = null;
    busy = false;
    outputNode.replaceChildren();
    setStatus('');
    updateControls();
  }

  function refreshBaselineOptions() {
    if (!baselineSelect) return;
    const previous = baselineSelect.value;
    const autoOpt = document.createElement('option');
    autoOpt.value = '';
    autoOpt.textContent = label('baselineAuto');
    const options = [autoOpt];
    const seen = new Set();
    for (const row of regionRows) {
      const value = row.labelInput.value.trim();
      if (!value || seen.has(value)) continue;
      seen.add(value);
      const opt = document.createElement('option');
      opt.value = value;
      opt.textContent = value;
      options.push(opt);
    }
    baselineSelect.replaceChildren(...options);
    baselineSelect.value = seen.has(previous) ? previous : '';
  }

  function refreshRowTitles() {
    regionRows.forEach((row, idx) => {
      row.titleSpan.textContent = label('regionLabel', {n: idx + 1});
    });
  }

  function addRegionRow() {
    if (regionRows.length >= MAX_REGIONS) return;
    const titleSpan = node('span', '', label('regionLabel', {n: regionRows.length + 1}));
    const labelInput = node('input');
    labelInput.type = 'text';
    labelInput.autocomplete = 'off';
    labelInput.spellcheck = false;
    labelInput.maxLength = 40;
    labelInput.placeholder = label('regionPlaceholder');
    labelInput.addEventListener('input', () => {
      invalidateReport();
      refreshBaselineOptions();
    });

    const fileInput = node('input');
    fileInput.type = 'file';
    fileInput.addEventListener('change', invalidateReport);
    fileInput.accept = '.har,.json,application/json';

    const rowObj = {titleSpan, labelInput, fileInput, removeBtn: null, el: null};
    const removeBtn = button(label('removeRegion'), () => {
      if (busy || regionRows.length <= MIN_REGIONS) return;
      const idx = regionRows.indexOf(rowObj);
      if (idx === -1) return;
      rowObj.fileInput.value = '';
      rowObj.labelInput.value = '';
      invalidateReport();
      regionRows.splice(idx, 1);
      rowObj.el.remove();
      refreshRowTitles();
      refreshBaselineOptions();
      updateControls();
    });
    rowObj.removeBtn = removeBtn;
    rowObj.el = node(
      'div',
      'button-row',
      node('label', '', titleSpan, labelInput),
      node('label', '', node('span', '', label('fileLabel')), fileInput),
      removeBtn
    );
    regionRows.push(rowObj);
    rowsContainer.append(rowObj.el);
    refreshRowTitles();
    refreshBaselineOptions();
    updateControls();
  }

  function formatStepList(hops) {
    if (!hops || !hops.length) return '';
    return hops.map((hop, idx) => {
      const loc = mapLabel(LOC_KEYS, hop.location, hop.location);
      const host = mapLabel(HOST_KEYS, hop.host, hop.host);
      const scheme = mapLabel(SCHEME_KEYS, hop.scheme, hop.scheme);
      return `#${idx + 1}: ${hop.status} · ${loc} · ${host} · ${scheme}`;
    }).join(' → ');
  }

  function renderObservationCell(state) {
    if (!state || state.status === 'not_recorded') {
      return node('td', '', badge(label('state_not_recorded'), 'badge subtle'));
    }
    if (state.status === 'ambiguous') {
      const wrap = node(
        'td',
        '',
        badge(label('state_ambiguous'), 'badge warn'),
        ' ',
        node('span', 'hint', label('occurrences', {count: countFmt(state.occurrences || 0)}))
      );
      for (let i = 0; i < (state.variants || []).length; i++) {
        const variant = state.variants[i];
        wrap.append(
          node(
            'div',
            'hint',
            label('variantLabel', {n: i + 1}) + ': ',
            node('code', '', variant.signature || '—')
          )
        );
      }
      return wrap;
    }

    const cell = node('td', '');
    const sigRow = node('div', '', node('code', '', state.signature || '—'));
    if (state.occurrences > 1) {
      sigRow.append(' ', node('span', 'hint', label('occurrences', {count: countFmt(state.occurrences)})));
    }
    cell.append(sigRow);

    const metaParts = [];
    if (state.final_host) {
      const rel = mapLabel(HOST_KEYS, state.final_host.relation, state.final_host.relation);
      metaParts.push(label('hostInfo', {id: state.final_host.id, relation: rel}));
    }
    if (state.final_resource) {
      metaParts.push(label('resourceInfo', {id: state.final_resource}));
    }
    if (metaParts.length) {
      cell.append(node('div', 'hint', metaParts.join(' · ')));
    }

    if (state.break || (state.issues && state.issues.length)) {
      const badges = node('div', 'button-row');
      if (state.break) {
        badges.append(badge(mapLabel(OUTCOME_KEYS, state.break, state.break), 'badge fail'));
      }
      for (const issue of state.issues || []) {
        badges.append(badge(mapLabel(ISSUE_KEYS, issue, issue), 'badge warn'));
      }
      cell.append(badges);
    }
    return cell;
  }

  function renderStepDetails(start, regionLabels) {
    const stepRows = start.step_diff || [];
    const details = node('details', 'advanced-accordion');
    const summaryText = label('stepDetailsToggle', {count: countFmt(stepRows.length)});
    details.append(node('summary', 'advanced-accordion-summary', summaryText));

    if (stepRows.length) {
      const headers = [label('colStep'), ...regionLabels, label('colMatch')];
      const rows = stepRows.map((entry) => {
        const stepTitle = entry.step === 'final'
          ? label('stepFinal')
          : label('stepNumber', {n: countFmt(entry.step)});
        const cells = [node('td', '', stepTitle)];
        for (const region of regionLabels) {
          const val = entry.regions && Object.hasOwn(entry.regions, region) ? entry.regions[region] : null;
          cells.push(node('td', '', formatOutcomeOrStatus(val)));
        }
        cells.push(node(
          'td',
          '',
          badge(label(entry.same ? 'matchYes' : 'matchNo'), entry.same ? 'badge pass' : 'badge warn')
        ));
        return node('tr', '', ...cells);
      });
      details.append(tableWrap(headers, rows));
    }

    details.append(node('p', 'hint', label('hopTraceTitle')));
    for (const region of regionLabels) {
      const state = start.regions?.[region];
      if (!state || state.status === 'not_recorded') {
        details.append(node('div', 'hint', `${region}: ${label('state_not_recorded')}`));
        continue;
      }
      if (state.status === 'ambiguous') {
        for (let i = 0; i < (state.variants || []).length; i++) {
          const v = state.variants[i];
          const trace = v.steps === 0
            ? `${label('directResponse')} → ${formatOutcomeOrStatus(v.final_status ?? v.outcome)}`
            : `${formatStepList(v.hops)} → ${formatOutcomeOrStatus(v.outcome === 'final' ? v.final_status : v.outcome)}`;
          details.append(node('div', 'hint', `${region} (${label('variantLabel', {n: i + 1})}): ${trace}`));
        }
        continue;
      }
      const trace = state.steps === 0
        ? `${label('directResponse')} → ${formatOutcomeOrStatus(state.final_status ?? state.outcome)}`
        : `${formatStepList(state.hops)} → ${formatOutcomeOrStatus(state.outcome === 'final' ? state.final_status : state.outcome)}`;
      details.append(node('div', 'hint', `${region}: ${trace}`));
    }
    return details;
  }

  function renderDifferencesCell(start, regionLabels) {
    const cell = node('td', '');
    if (start.reference) {
      cell.append(node('div', 'hint', label('referenceLabel', {region: start.reference})));
    }
    const diffEntries = Object.entries(start.differences || {});
    if (diffEntries.length) {
      for (const [region, diff] of diffEntries) {
        const fields = (diff.fields || []).map((f) => mapLabel(FIELD_KEYS, f, f)).join(', ');
        const suffix = diff.first_different_step !== null && diff.first_different_step !== undefined
          ? ` (${label('fromStep', {step: countFmt(diff.first_different_step)})})`
          : '';
        cell.append(node('div', '', `${region}: ${fields}${suffix}`));
      }
    }
    if ((start.not_recorded_in || []).length) {
      cell.append(node('div', 'hint', label('notRecordedIn', {regions: start.not_recorded_in.join(', ')})));
    }
    if ((start.ambiguous_in || []).length) {
      cell.append(node('div', 'hint', label('ambiguousIn', {regions: start.ambiguous_in.join(', ')})));
    }
    if (!diffEntries.length && !(start.not_recorded_in || []).length && !(start.ambiguous_in || []).length) {
      cell.append(node('div', 'hint', label('noDifferences')));
    }
    cell.append(renderStepDetails(start, regionLabels));
    return cell;
  }

  function matchesFilter(start, mode) {
    if (mode === 'all') return true;
    const states = Object.values(start.regions || {});
    const hasBreak = states.some((s) => Boolean(s?.break));
    const hasIssues = states.some((s) => (s?.issues || []).length > 0);
    if (mode === 'problems') return start.result !== 'same' || hasBreak || hasIssues;
    if (mode === 'broken') return hasBreak;
    if (mode === 'issues') return hasIssues;
    return start.result === mode;
  }

  function downloadButton(ticket, filename) {
    return button(label('downloadJson'), async () => {
      if (ticket !== revision || !lastReport) return;
      try {
        const payload = JSON.stringify(lastReport, null, 2) + '\n';
        const blob = new Blob([payload], {type: 'application/json'});
        await saveAsFallback(blob, filename);
      } catch {
        if (ticket === revision) setStatus(label('downloadFailed'));
      }
    });
  }

  function renderReport(ticket) {
    if (!lastReport || !outputNode) return;
    const report = lastReport;
    const totals = report.totals || {};
    const regionLabels = Object.keys(report.regions || {});
    const starts = report.starts || [];

    let startsWithIssues = 0;
    for (const start of starts) {
      if (Object.values(start.regions || {}).some((s) => (s?.issues || []).length > 0)) {
        startsWithIssues += 1;
      }
    }
    const clean = !totals.different && !totals.incomplete && !totals.ambiguous
      && !totals.starts_with_breaks && !startsWithIssues;

    const verdictClass = clean ? 'badge pass' : (totals.starts_with_breaks ? 'badge fail' : 'badge warn');
    const verdict = badge(label(clean ? 'verdictClean' : 'verdictProblems'), verdictClass);

    const summaryBlock = node(
      'div',
      '',
      node('div', 'button-row', verdict, downloadButton(ticket, 'redirect-review.json')),
      node('p', 'hint', label('summaryLine', {
        regions: countFmt(totals.regions ?? regionLabels.length),
        starts: countFmt(totals.starts ?? starts.length),
        baseline: report.baseline || '—',
        domains: countFmt(report.allowed_domains ?? 0),
        maxSteps: countFmt(report.max_steps ?? DEFAULT_STEPS),
      })),
      node('p', 'hint', label('countsLine', {
        same: countFmt(totals.same ?? 0),
        different: countFmt(totals.different ?? 0),
        incomplete: countFmt(totals.incomplete ?? 0),
        ambiguous: countFmt(totals.ambiguous ?? 0),
        broken: countFmt(totals.starts_with_breaks ?? 0),
        hostChanges: countFmt(totals.final_host_changes ?? 0),
        issues: countFmt(startsWithIssues),
      })),
      node('p', 'hint', label('privacyNote'))
    );

    const regionHeading = node('h3', '', label('regionSummaryTitle'));
    regionHeading.id = 'redirect-review-regions-heading';
    const regionTable = tableWrap(
      [
        label('colRegion'),
        label('colEntries'),
        label('colInScope'),
        label('colOutOfScope'),
        label('colNotHttp'),
        label('colMalformed'),
        label('colChains'),
        label('colBroken'),
      ],
      regionLabels.map((region) => {
        const info = report.regions[region] || {};
        const nameCell = node('td', '', region);
        if (region === report.baseline) {
          nameCell.append(' ', badge(label('baselineTag'), 'badge subtle'));
        }
        return node(
          'tr',
          '',
          nameCell,
          node('td', '', countFmt(info.entries ?? 0)),
          node('td', '', countFmt(info.in_scope ?? 0)),
          node('td', '', countFmt(info.out_of_scope ?? 0)),
          node('td', '', countFmt(info.not_http ?? 0)),
          node('td', '', countFmt(info.malformed ?? 0)),
          node('td', '', countFmt(info.chains ?? 0)),
          node('td', '', countFmt(info.broken_chains ?? 0))
        );
      }),
      regionHeading.id
    );

    const diffHeading = node('h3', '', label('diffTitle'));
    diffHeading.id = 'redirect-review-diff-heading';
    const filterSelect = node('select');
    for (const [value, key] of FILTERS) {
      const opt = document.createElement('option');
      opt.value = value;
      opt.textContent = label(key);
      filterSelect.append(opt);
    }
    filterSelect.value = filterMode;
    filterSelect.addEventListener('change', () => {
      filterMode = filterSelect.value;
      renderReport(ticket);
    });

    const filtered = starts.filter((s) => matchesFilter(s, filterMode));
    const toolbar = node(
      'div',
      'button-row',
      node('label', '', node('span', '', label('filterLabel')), filterSelect),
      node('span', 'hint', label('showingStarts', {
        shown: countFmt(filtered.length),
        total: countFmt(starts.length),
      }))
    );

    let diffBody;
    if (!starts.length) {
      const totalInScope = regionLabels.reduce((acc, r) => acc + (report.regions[r]?.in_scope || 0), 0);
      diffBody = node('p', 'hint', label(totalInScope === 0 ? 'noInScope' : 'noStarts'));
    } else if (!filtered.length) {
      diffBody = node('p', 'hint', label('noFilteredStarts'));
    } else {
      diffBody = tableWrap(
        [label('colStart'), label('colResult'), ...regionLabels, label('colDifferences')],
        filtered.map((start) => {
          const resultClass = RESULT_BADGE[start.result] || 'badge subtle';
          const resultLabel = mapLabel(RESULT_KEYS, start.result, start.result);
          return node(
            'tr',
            '',
            node('td', '', node('code', '', start.id), ' ', start.method || ''),
            node('td', '', badge(resultLabel, resultClass)),
            ...regionLabels.map((r) => renderObservationCell(start.regions?.[r])),
            renderDifferencesCell(start, regionLabels)
          );
        }),
        diffHeading.id
      );
    }

    outputNode.replaceChildren(summaryBlock, regionHeading, regionTable, diffHeading, toolbar, diffBody);
  }

  async function submit() {
    if (busy) return;
    invalidateReport();
    const ticket = revision;

    const domains = parseDomains(domainInput.value);
    if (!domains.length || domains.length > MAX_DOMAINS || domains.some((d) => /[/:@?#*[\]\s]/.test(d))) {
      setStatus(label('error_invalid_domain'));
      return;
    }

    const stepsRaw = Number(maxStepsInput.value);
    if (!Number.isInteger(stepsRaw) || stepsRaw < MIN_STEPS || stepsRaw > MAX_STEPS) {
      setStatus(label('error_invalid_max_steps'));
      return;
    }

    if (regionRows.length < MIN_REGIONS || regionRows.length > MAX_REGIONS) {
      setStatus(label('error_invalid_region_count'));
      return;
    }

    const seenLabels = new Set();
    let totalSize = 0;
    const pending = [];
    for (const row of regionRows) {
      const regionLabel = row.labelInput.value.trim();
      if (!REGION_RE.test(regionLabel)) {
        setStatus(label('error_invalid_region_label'));
        return;
      }
      const folded = regionLabel.toLowerCase();
      if (seenLabels.has(folded)) {
        setStatus(label('error_duplicate_region_label'));
        return;
      }
      seenLabels.add(folded);

      const file = row.fileInput.files?.[0];
      if (!file || typeof file.size !== 'number' || file.size <= 0) {
        setStatus(label('error_invalid_har'));
        return;
      }
      if (file.size > MAX_HAR_BYTES) {
        setStatus(label('error_har_too_large'));
        return;
      }
      totalSize += file.size;
      if (totalSize > MAX_TOTAL_BYTES) {
        setStatus(label('error_har_too_large'));
        return;
      }
      pending.push({label: regionLabel, file});
    }

    const baseline = baselineSelect.value;
    if (baseline && !pending.some((item) => item.label === baseline)) {
      setStatus(label('error_invalid_baseline'));
      return;
    }

    busy = true;
    updateControls();
    setStatus(label('working'));

    try {
      const regions = [];
      for (const item of pending) {
        const har = await readHarText(item.file);
        if (ticket !== revision) return;
        regions.push({label: item.label, har});
      }
      const body = {domains, regions, max_steps: stepsRaw};
      if (baseline) body.baseline = baseline;

      const report = await api('/api/redirect-review', body);
      if (ticket !== revision) return;
      lastReport = report;
      filterMode = 'all';
      setStatus('');
      renderReport(ticket);
    } catch (error) {
      if (ticket !== revision) return;
      const code = error && typeof error.code === 'string' && ERROR_CODES.has(error.code)
        ? error.code
        : 'failed';
      setStatus(label('error_' + code));
    } finally {
      if (ticket === revision) {
        busy = false;
        updateControls();
      }
    }
  }

  const pairText = (key, values) => uiLabel('harCompare.' + key, values);
  const archive = key => uiLabel('ownerArchive.' + key);
  const exchange = key => uiLabel('ownerExchange.' + key);
  const pairLimits = {signed: 4096, diagnostics: 4096, timeline: 409600, regional: MAX_HAR_BYTES};

  function showPair() {
    const field = (title, input) => node('label', '', node('span', '', title), input);
    const mode = node('select');
    const modes = {signed: pairText('signed'), diagnostics: archive('diagnostics'),
      timeline: archive('timeline'), regional: pairText('regional')};
    for (const [value, text] of Object.entries(modes)) {
      const limit = value === 'regional' ? '4 MiB' : pairLimits[value] / 1024 + ' KiB';
      const option = node('option', '', text + ' · ' + limit);
      option.value = value;
      mode.append(option);
    }
    const files = {before: node('input'), after: node('input')};
    for (const input of Object.values(files)) {
      input.type = 'file';
      input.accept = '.har,.json,application/json';
      input.addEventListener('change', invalidateReport);
    }
    function number(value, max) {
      const input = node('input');
      input.type = 'number';
      input.min = '1';
      input.max = String(max);
      input.value = String(value);
      input.addEventListener('input', invalidateReport);
      return input;
    }
    const rows = number(200, 5000);
    const steps = number(DEFAULT_STEPS, MAX_STEPS);
    const stepField = field(label('maxStepsLabel'), steps);
    stepField.hidden = true;
    mode.addEventListener('change', () => {
      invalidateReport();
      stepField.hidden = mode.value !== 'regional';
    });

    async function comparePair() {
      if (busy) return;
      invalidateReport();
      const ticket = revision;
      const body = {mode: mode.value, max_rows: Number(rows.value)};
      if (!rows.value || !rows.validity.valid) return setStatus(label('error_invalid_max_rows'));
      if (body.mode === 'regional') {
        if (!steps.value || !steps.validity.valid) return setStatus(label('error_invalid_max_steps'));
        body.max_steps = Number(steps.value);
      }
      busy = true;
      updateControls();
      setStatus(label('working'));
      try {
        for (const [side, input] of Object.entries(files)) {
          const file = input.files[0];
          try {
            if (!file || !file.size || file.size > pairLimits[body.mode]) throw new Error();
            const bytes = await file.arrayBuffer();
            if (ticket !== revision) return;
            if (bytes.byteLength !== file.size) throw new Error();
            body[side] = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
          } catch {
            throw {code: 'invalid_' + side};
          }
        }
        const report = await api('/api/redirect-review', body);
        if (ticket !== revision) return;
        lastReport = report;
        renderPair(ticket);
        const verdict = badge(pairText(report.review_required ? 'review' : 'clean'),
          report.review_required ? 'badge warn' : 'badge pass');
        verdict.style.whiteSpace = 'normal';
        statusNode.replaceChildren(verdict);
      } catch (error) {
        if (ticket !== revision) return;
        lastReport = null;
        outputNode.replaceChildren();
        setStatus(label('error_' + (ERROR_CODES.has(error?.code) ? error.code : 'failed')));
      } finally {
        if (ticket === revision) {
          busy = false;
          updateControls();
        }
      }
    }

    const compare = button(pairText('compare'), comparePair, 'button');
    const clear = button(label('clear'), () => reset(label('cleared'), true));
    pairControls = [mode, files.before, files.after, rows, steps, compare, clear];
    root.replaceChildren(
      node('div', 'card-title button-row', node('h2', '', label('harPair')), switchBtn),
      node('p', 'hint', pairText('hint')),
      node('div', 'button-row', field(pairText('mode'), mode),
        field(uiLabel('ownerFields.chooseBefore'), files.before),
        field(uiLabel('ownerFields.chooseAfter'), files.after)),
      node('div', 'button-row', field(pairText('rows'), rows), stepField, compare, clear),
      statusNode, outputNode
    );
    mode.focus();
  }

  function renderPair(ticket) {
    const {before, after, totals, diagnostics, changes} = lastReport;
    const {timings, failures} = diagnostics;
    const fmtMs = new Intl.NumberFormat(lang, {maximumFractionDigits: 3});
    const value = n => n == null || n < 0 ? '?' : fmtMs.format(n);
    const delta = n => n == null ? '?' : (n > 0 ? '+' : '') + fmtMs.format(n);
    const phases = {
      total: archive('duration'), dns: 'DNS', blocked: pairText('blocked'), connect: exchange('connect'),
      ssl: exchange('ssl'), connect_without_ssl: pairText('connectRest'),
      send: exchange('send'), wait: exchange('wait'), receive: exchange('receive')
    };
    const entries = [archive('before'), archive('after')];
    const pair = (a, b) => a + ' → ' + b;
    const sample = side => {
      if (!side) return '—';
      const parts = ['#' + side.entry, side.status ? 'HTTP ' + side.status : label('outcome_no_response')];
      if (side.source) parts.push(archive(side.source));
      if (side.result) parts.push(archive(side.result));
      if (side.retry_after) parts.push('Retry-After ' + countFmt(side.retry_after) + ' ' + t('unit.sec'));
      if (side.chain_outcome) parts.push(formatOutcomeOrStatus(side.chain_outcome));
      parts.push(t('unit.ms', {value: value(side.time_ms)}));
      return parts.join(' · ');
    };
    const section = (id, title, headers, rows) => {
      const heading = node('h3', '', title);
      heading.id = 'har-compare-' + id;
      const wrap = tableWrap(headers, rows.map(cells =>
        node('tr', '', ...cells.map(text => node('td', '', text)))), heading.id);
      wrap.style.minHeight = '0';
      wrap.firstElementChild.className = 'imp-table';
      wrap.firstElementChild.style.whiteSpace = 'normal';
      outputNode.append(heading, wrap);
    };

    outputNode.replaceChildren(
      node('div', 'button-row', downloadButton(ticket, 'har-compare.json')),
      node('p', '', pairText('counts', totals)),
      node('p', 'hint', pairText('legend'))
    );
    const metrics = {
      entries: label('colEntries'), http_error: archive('http_error'), no_response: label('outcome_no_response'),
      redirects: archive('redirect'), broken_chains: label('filterBroken'), missing_time: pairText('missing')
    };
    if ('transfer_errors' in before) metrics.transfer_errors = archive('fetch_failed');
    section('summary', archive('summary'), [t('results.compareMetric'), ...entries],
      Object.entries(metrics).map(([field, name]) => [name, countFmt(before[field]), countFmt(after[field])]));

    const kinds = {new: pairText('new'), persistent: pairText('persistent'), recovered: pairText('recovered'),
      added: uiLabel('ownerFields.added'), removed: uiLabel('ownerFields.removed')};
    const phaseChanges = values => Object.entries(values || {}).map(([phase, n]) =>
      phases[phase] + ' ' + delta(n)).join(' · ') || '—';
    section('failures', pairText('first'), [archive('failures'), '#', ...entries, exchange('timings')],
      Object.entries(failures).map(([kind, {count, first}]) => [
        kinds[kind], countFmt(count), sample(first?.before), sample(first?.after), phaseChanges(first?.phase_delta_ms)
      ]));

    const worst = timings.total.largest_increase;
    if (timings.total.measured) {
      const columns = [t('results.compareMetric'), pairText('measured'), archive('unknown'),
        pairText('slower'), pairText('faster'), pairText('peak')];
      if (worst) columns.push('Δ ' + pair('#' + worst.before_entry, '#' + worst.after_entry));
      section('phases', exchange('timings'), columns, Object.entries(phases).map(([phase, title]) => {
        const {measured, unknown, slower, faster, largest_increase: peak} = timings[phase];
        const peakText = peak ? delta(peak.delta_ms) + ' · ' + pair(
          '#' + peak.before_entry + ' (' + value(peak.before_ms) + ')',
          '#' + peak.after_entry + ' (' + value(peak.after_ms) + ')') : '—';
        const cells = [title, ...[measured, unknown, slower, faster].map(countFmt), peakText];
        if (worst) cells.push(delta(phase === 'total' ? worst.delta_ms : worst.phase_delta_ms[phase]));
        return cells;
      }));
      outputNode.append(node('p', 'hint', pairText('peakHint')));
    } else {
      outputNode.append(node('p', 'hint', pairText('noTime')));
    }

    const sizes = {request_header_bytes: exchange('sent'), response_header_bytes: exchange('received'),
      transfer_bytes: exchange('total'), received_bytes: pairText('received'), body_bytes: uiLabel('ownerRecheck.size')};
    const rows = changes.map(change => {
      const {before: a, after: b, phase_changes_ms: values} = change;
      const details = [];
      if (!a || !b) details.push(kinds[a ? 'removed' : 'added']);
      if (change.redirect_target_changed) details.push(pairText('target'));
      for (const key of change.fields) {
        if (Object.hasOwn(sizes, key)) details.push(sizes[key] + ' ' + pair(value(a[key]), value(b[key])));
      }
      for (const [key, times] of Object.entries(values)) {
        details.push(phases[key] + ' ' + pair(value(times.before), value(times.after)));
      }
      return [sample(a), sample(b), a && b ? delta(change.delta_ms) : '—', details.join(' · ') || '—'];
    });
    if (rows.length) {
      section('changes', pairText('changes'), [...entries, 'Δ ' + t('unit.ms'), archive('delta')], rows);
    }
  }

  function reset(message = '', pair = false) {
    revision += 1;
    busy = false;
    lastReport = null;
    filterMode = 'all';

    for (const row of regionRows) {
      row.fileInput.value = '';
      row.labelInput.value = '';
    }
    regionRows = [];
    for (const control of pairControls || []) {
      if (control.type === 'file') control.value = '';
    }
    pairControls = null;
    statusNode = node('p', 'hint', message);
    statusNode.setAttribute('role', 'status');
    outputNode = node('div');
    switchBtn = button(pair ? label('title') : label('harPair'), () => reset('', !pair));
    if (pair) {
      domainInput.value = '';
      baselineSelect.replaceChildren();
      showPair();
      return;
    }

    domainInput = node('input');
    domainInput.type = 'text';
    domainInput.autocomplete = 'off';
    domainInput.spellcheck = false;
    domainInput.placeholder = label('domainsPlaceholder');

    rowsContainer = node('div');

    baselineSelect = node('select');
    maxStepsInput = node('input');
    maxStepsInput.type = 'number';
    maxStepsInput.min = String(MIN_STEPS);
    maxStepsInput.max = String(MAX_STEPS);
    maxStepsInput.value = String(DEFAULT_STEPS);

    domainInput.addEventListener('input', invalidateReport);
    maxStepsInput.addEventListener('input', invalidateReport);
    baselineSelect.addEventListener('change', invalidateReport);
    addRegionBtn = button(label('addRegion'), () => {
      invalidateReport();
      addRegionRow();
    });
    compareBtn = button(label('compare'), submit, 'button');
    clearBtn = button(label('clear'), () => reset(label('cleared')));

    const titleEl = node('h2', '', label('title'));
    const controlsRow = node(
      'div',
      'button-row',
      addRegionBtn,
      node('label', '', node('span', '', label('baselineLabel')), baselineSelect),
      node('label', '', node('span', '', label('maxStepsLabel')), maxStepsInput),
      compareBtn,
      clearBtn
    );

    root.replaceChildren(
      node('div', 'card-title button-row', titleEl, switchBtn),
      node('p', 'hint', label('intro')),
      node(
        'div',
        '',
        node('label', '', node('span', '', label('domainsLabel')), domainInput),
        node('p', 'hint', label('domainsHint'))
      ),
      node('h3', '', label('regionsTitle')),
      node('p', 'hint', label('regionsHint')),
      rowsContainer,
      controlsRow,
      statusNode,
      outputNode
    );

    for (let i = 0; i < MIN_REGIONS; i++) addRegionRow();
    updateControls();
  }

  document.addEventListener('pwb:tab', () => {
    const owner = hostTab();
    if (!owner || typeof currentTab === 'undefined' || currentTab !== owner) {
      reset();
    }
  });
  document.addEventListener('pwb:language', () => reset());
  window.addEventListener('pagehide', () => reset());
  reset();
})();
