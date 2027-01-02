// The found proxies as a ready file for another program. The server chooses what fits and says why the rest does not,
// this block only shows its answer. Commands that run after an export are set outside the window on purpose (#17).
(() => {
  const select = $('program-export-select');
  const button = $('program-export-download');
  const note = $('program-export-note');
  if (!select || !button || !note) return;
  let programs = [];
  let report = null;       // The answer for the chosen program and for this generation of the results.
  let problem = '';
  let shown = '';
  let asked = 0;
  let loading = false;

  const generation = () => String(state?.export?.generation || state?.export?.published_at || '');

  function ready() {
    const now = state?.export;
    if (!now?.published || now.state === 'error' || (state.running && state.progress?.phase === 'exporting')) return false;
    return !now.stale || (now.empty_export === true && Number(now.exported) === 0);
  }

  function words() {
    if (!select.value) return '';
    if (problem) return problem;
    if (!report) return t('activity.loading');
    const program = report.title;
    const kinds = Object.entries(report.skipped_by_protocol || {}).sort()
      .map(([kind, count]) => `${kind.toUpperCase()} × ${fmt(count)}`).join(', ');
    const left = [['unsupported_protocol', 'programExport.skipProtocol'], ['needs_login', 'programExport.skipLogin'],
      ['host_name', 'programExport.skipName'], ['invalid_address', 'programExport.skipInvalid'],
      ['duplicate', 'programExport.skipDuplicate'], ['limit', 'programExport.skipLimit']]
      .filter(([reason]) => report.skipped_reasons?.[reason])
      .map(([reason, key]) => t(key, {count: fmt(report.skipped_reasons[reason]), kinds}));
    const lines = [report.included ? t('programExport.counts', {included: fmt(report.included), total: fmt(report.total)})
      : t('programExport.empty', {program})];
    if (left.length) lines.push(t('programExport.left', {reasons: left.join('; ')}));
    if (report.included) {
      if (report.listen?.length) lines.push(t('programExport.listens', {program, address: report.listen.join(', ')}));
      if (report.format === 'zeroomega') lines.push(t('programExport.zeroomega'));
      if (report.verification === 'form_only') lines.push(t('programExport.formOnly', {program}));
    }
    return lines.join(' ');
  }

  function render() {
    select.disabled = !ready();
    button.disabled = !ready() || !report?.included || Boolean(button.dataset.downloadBusy);
    note.textContent = words();
    note.hidden = !note.textContent;
  }

  async function look() {
    const key = select.value;
    const request = ++asked;
    report = null;
    problem = '';
    shown = generation();
    render();
    if (!key || !ready()) return;
    try {
      const answer = await api('/api/export-program?format=' + encodeURIComponent(key));
      if (request === asked) report = answer;
    } catch (error) {
      if (request === asked) problem = error.message || t('error.fileNotReady');
    }
    if (request === asked) render();
  }

  async function load() {
    if (loading || programs.length) return;
    loading = true;
    try {
      programs = (await api('/api/export-program')).formats || [];
      for (const item of programs) select.append(new Option(item.title, item.key));
    } catch {
      // The next state of the program asks again.
    } finally {
      loading = false;
    }
  }

  select.onchange = look;
  button.onclick = async () => {
    const item = programs.find(one => one.key === select.value);
    if (!item || button.disabled) return;
    await downloadFile('program/' + item.key, button, item.filename);
    render();
  };
  document.addEventListener?.('pwb:state', () => {
    if (ready()) load();
    if (select.value && shown !== generation()) look();
    else render();
  });
  document.addEventListener?.('pwb:language', render);
})();
