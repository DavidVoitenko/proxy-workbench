'use strict';

const reportComparison = {reports: [], result: null, request: 0, loadingReports: false, message: ''};

function renderReportChoices(before = $('report-compare-before').value, after = $('report-compare-after').value) {
  const date = new Intl.DateTimeFormat(lang, {
    year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
    second: '2-digit', timeZoneName: 'short'
  });
  const options = reportComparison.reports.map(report => {
    const time = new Date(report.published_at * 1000);
    const id = '#' + report.generation.replace(/^\.generation-/, '');
    const label = Number.isFinite(time.getTime()) ? `${date.format(time)} · ${id}` : id;
    return new Option(label, report.generation);
  });
  $('report-compare-before').replaceChildren(...options);
  $('report-compare-after').replaceChildren(...options.map(option => option.cloneNode(true)));
  $('report-compare-before').value = before;
  $('report-compare-after').value = after;
}

function renderReportComparison() {
  const {reports, result, loadingReports, message} = reportComparison;
  const before = reports.find(report => report.generation === $('report-compare-before').value);
  const after = reports.find(report => report.generation === $('report-compare-after').value);
  const number = new Intl.NumberFormat(lang);
  const count = value => Number.isSafeInteger(value) ? number.format(value) : '—';
  const comparable = result?.comparable === true;
  $('report-compare-controls').hidden = loadingReports || reports.length < 2;
  $('report-compare-refresh').disabled = loadingReports;
  $('report-compare-message').textContent = message ? t(message) : '';
  $('report-compare-counts').hidden = !(result && before && after);
  $('report-compare-delta').hidden = !comparable;
  $('report-compare-members').hidden = !comparable;
  if (!result || !before || !after) return;

  const signed = new Intl.NumberFormat(lang, {signDisplay: 'exceptZero'});
  $('report-compare-values').innerHTML = [
    ['scope_candidates', 'results.compareCandidates'], ['checked', 'results.compareChecked'],
    ['passed', 'results.comparePassed'], ['exported', 'results.compareExported']
  ].map(([field, label]) => {
    const delta = Number.isSafeInteger(before[field]) && Number.isSafeInteger(after[field])
      ? signed.format(after[field] - before[field]) : '—';
    return `<tr><th scope="row">${esc(t(label))}</th><td>${esc(count(before[field]))}</td>` +
      `<td>${esc(count(after[field]))}</td>${comparable ? `<td>${esc(delta)}</td>` : ''}</tr>`;
  }).join('');
  $('report-compare-members').textContent = comparable ? t('results.compareMembers', {
    added: count(result.added), removed: count(result.removed), retained: count(result.retained)
  }) : '';
}

async function loadReportComparison() {
  const before = $('report-compare-before').value;
  const after = $('report-compare-after').value;
  if (reportComparison.loadingReports || !before || !after) return;
  const request = ++reportComparison.request;
  reportComparison.result = null;
  reportComparison.message = before === after ? 'results.compareDistinct' : 'results.compareLoading';
  renderReportComparison();
  if (before === after) return;

  const query = new URLSearchParams({before, after});
  try {
    const result = await api('/api/exports/compare?' + query);
    if (request !== reportComparison.request) return;
    if (typeof result?.comparable !== 'boolean') throw new Error(uiLabel('helpErrors.invalidReply'));
    reportComparison.result = result;
    reportComparison.message = result.comparable ? 'results.compareSame' :
      (result.reason === 'different' ? 'results.compareDifferent' : 'results.compareUnknown');
  } catch {
    if (request !== reportComparison.request) return;
    reportComparison.message = 'results.compareUnavailable';
  }
  renderReportComparison();
}

async function loadExportReports() {
  const request = ++reportComparison.request;
  reportComparison.loadingReports = true;
  reportComparison.result = null;
  reportComparison.message = 'results.compareLoading';
  renderReportComparison();
  try {
    const data = await api('/api/exports/reports');
    if (request !== reportComparison.request) return;
    const reports = [...data.reports].sort((a, b) => b.published_at - a.published_at);
    const previousBefore = $('report-compare-before').value;
    const previousAfter = $('report-compare-after').value;
    const after = reports.find(report => report.generation === previousAfter) || reports[0];
    const before = reports.find(report => report.generation === previousBefore && report !== after) ||
      reports.find(report => report !== after);
    reportComparison.reports = reports;
    reportComparison.message = reports.length < 2 ? 'results.compareEmpty' : '';
    renderReportChoices(before?.generation || '', after?.generation || '');
  } catch {
    if (request !== reportComparison.request) return;
    reportComparison.reports = [];
    reportComparison.message = 'results.compareUnavailable';
  }
  reportComparison.loadingReports = false;
  renderReportComparison();
  if (reportComparison.reports.length >= 2 && $('report-comparison').open) loadReportComparison();
}
