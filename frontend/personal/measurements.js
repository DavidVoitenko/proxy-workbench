  const comparisons = {
    matched:'personal.referenceMatched', changed:'personal.referenceChanged', unverified:'personal.referenceUnverified',
  };
  function reachedFamily(site) {
    // The tab may have stayed open past the history window.
    const age = Date.now() / 1000 - site.checked_at;
    return site.status === 'passed' && Number.isFinite(site.checked_at) && age >= 0 && age <= 7 * 86400
      ? site.target_family : null;
  }
  function matchesIPv6(site, target, exit, windowName) {
    const now = Date.now() / 1000;
    const since = now - (windowName.endsWith('_24h') ? 1 : 7) * 86400;
    if (site.status !== 'passed' || !Number.isFinite(site.checked_at) ||
        site.checked_at < since || site.checked_at > now) return false;
    for (const [kind, required] of [['target', target], ['exit', exit]]) {
      if (!required) continue;
      if (site[kind + '_family'] !== 6) return false;
      if (windowName.startsWith('two_')) {
        const previous = site.ipv6?.['previous_' + kind + '_at'];
        if (!Number.isFinite(previous) || previous < since || previous >= site.checked_at) return false;
      }
    }
    return true;
  }
  function exitSeries(item, site, since, now) {
    const series = site?.exit_history;
    if (!series || item.history.revision !== item.revision || site.checked_at > now) return null;
    const recent = at => Number.isFinite(at) && at >= since && at <= now;
    if (!recent(series.last_ipv6_at)) return null;
    if (recent(series.last_ipv4_at)) return 'mixed';
    // No missing echo, failed attempt or discarded prefix can count as IPv6.
    const outside = at => at === null || (Number.isFinite(at) && at < since);
    if (recent(series.penultimate_ipv6_at) && series.penultimate_ipv6_at < series.last_ipv6_at &&
        outside(series.last_unknown_at) && outside(item.history.trimmed_at)) return 'only';
    return null;
  }
  function evidence(site) {
    const labels = [];
    if (site.reference_parts && Object.hasOwn(comparisons, site.reference_parts.text) &&
        Object.hasOwn(comparisons, site.reference_parts.js)) {
      labels.push('.txt · ' + uiLabel(comparisons[site.reference_parts.text]),
        '.js · ' + uiLabel(comparisons[site.reference_parts.js]));
    } else if (Object.hasOwn(comparisons, site.reference_status)) labels.push(uiLabel(comparisons[site.reference_status]));
    if (site.reference_encoding === 'gzip' || site.reference_encoding === 'deflate') {
      labels.push(site.reference_encoding);
    } else if (site.reference_encoding === 'unsupported') {
      labels.push(uiLabel('integrityNow.unsupported'));
    }
    if (site.reference_status === 'changed' && Number.isInteger(site.reference_expected_bytes) &&
        Number.isInteger(site.reference_received_bytes)) {
      labels.push(site.reference_expected_bytes === site.reference_received_bytes ?
        uiLabel('integrityNow.sameSize') : uiLabel('integrityNow.size', {
          expected:site.reference_expected_bytes, received:site.reference_received_bytes,
        }));
    }
    if (site.https_connect === true) labels.push(uiLabel('personal.httpsConnect'));
    const version = reachedFamily(site);
    if (version === 4 || version === 6) {
      labels.push(uiLabel('personal.targetFamily', {version}));
    } else if (site.target_family !== undefined) {
      labels.push(uiLabel('personal.targetUnknown'));
    }
    if (site.exit_family === 4 || site.exit_family === 6) {
      labels.push(uiLabel('personal.profileExitFamily', {version:site.exit_family}));
    }
    return labels.join(' · ');
  }
  function latestObservation(item) {
    const site = item.history?.sites?.[0];
    if (site && item.history.sites[1]?.checked_at === site.checked_at) return;
    if (site && site.checked_at === item.checked_at && site.reference_status === item.history.reference_status &&
        site.https_connect === item.history.https_connect) return site;
  }
  function scoreCell(h, profile) {
    const score = node('details');
    const stamp = at => at ? new Date(at * 1000).toLocaleString(lang) : '—';
    const ratio = (ok, total) => total ? ok + ' / ' + total : '—';
    score.append(node('summary', '', Number.isFinite(h?.score) ? h.score + ' / 100' : '—'));
    if (!h) return score;
    score.append(hint(uiLabel('personal.recentScore', {passed:h.recent_passed, count:h.recent_checks})),
      hint(uiLabel('personal.dayScore') + ' · ' + ratio(h.passed_24h, h.checks_24h)),
      hint(uiLabel('personal.weekScore') + ' · ' + ratio(h.passed_7d, h.checks_7d)),
      hint(uiLabel('comparison.latency') + ' · ' + (Number.isFinite(h.avg_latency_ms) ? Math.round(h.avg_latency_ms) : '—')),
      hint(uiLabel('personal.firstSeen') + ' · ' + stamp(h.first_seen)),
      hint(uiLabel('personal.lastOk') + ' · ' + stamp(h.last_ok)));
    if (h.truncated) score.append(hint(uiLabel('comparison.partial')));
    const week = h.stability_7d;
    if (week) {
      const seconds = value => Number.isFinite(value) ? Math.round(value).toLocaleString(lang) : '—';
      const line = (label, value) => score.append(hint(uiLabel(label) + ' · ' + value));
      score.append(node('strong', '', uiLabel('personal.history7')));
      line('personal.lastCheckAt', stamp(week.last_check_at));
      line('personal.lastDefiniteAt', stamp(week.last_definite_at));
      line('comparison.proxyErrors', week.access_failures);
      line('comparison.siteErrors', week.site_failures);
      line('personal.unknownResults', week.inconclusive);
      line('personal.medianSeconds', seconds(week.median_interval_s));
      line('personal.longestGap', seconds(week.max_gap_s));
      line('personal.hourGaps', week.gaps_over_1h);
      line('personal.failurePeriods', week.failure_period_count);
      if (week.failure_period_count) score.append(hint(uiLabel('personal.failNote')));
      for (const period of week.failure_periods) {
        const range = stamp(period.first_at) +
          (period.last_at === period.first_at ? '' : ' – ' + stamp(period.last_at));
        score.append(hint(range + ' · ' + uiLabel('comparison.proxyErrors') + ' ' + period.failures +
          ' · ' + uiLabel('personal.nextSuccess') + ' ' + stamp(period.next_success_at)));
      }
    }
    for (const site of h.sites || []) {
      if (profile && site.profile_id !== profile) continue;
      const observed = evidence(site);
      if (observed) score.append(hint(site.origin + ' · ' + site.profile_id.slice(0,8) + ' · ' +
        stamp(site.checked_at) + ' · ' + observed));
      if (site.ipv6) score.append(hint(uiLabel('personal.ipv6Counts', {
        exitDay:site.ipv6.exit_24h, exitWeek:site.ipv6.exit_7d,
        targetDay:site.ipv6.target_24h, targetWeek:site.ipv6.target_7d,
      })));
      if (site.last_ok) score.append(hint(site.origin + ' · ' + site.profile_id.slice(0,8) + ' · ' +
        uiLabel('personal.lastOk') + ' ' + stamp(site.last_ok)));
    }
    return score;
  }

  function ipv6History(edit, profiles, selection, positions, run, pick, refresh) {
    const text = (key, values) => uiLabel('ipv6History.' + key, values);
    const form = node('div'), output = node('div'), feedback = hint('');
    form.id = 'personal-ipv6-history';
    feedback.setAttribute('role', 'status');
    edit.replaceChildren(form);
    const choices = new Map();
    for (const entry of profiles) {
      if (!entry.ipv6_history) continue;
      if (!choices.has(entry.id)) choices.set(entry.id, new Set());
      choices.get(entry.id).add(entry.name);
    }
    const reload = button(t('results.refresh'), refresh);
    if (!choices.size) {
      form.append(hint(text('noProfiles')), reload);
      return;
    }
    const site = node('select'), echo = node('select'), period = node('select');
    site.append(new Option('—', ''));
    echo.append(new Option(text('same'), ''));
    for (const [id, names] of choices) {
      const title = [...names].join(' / ') + ' · ' + id.slice(0,8);
      site.append(new Option(title, id));
      echo.append(new Option(title, id));
    }
    period.append(new Option(uiLabel('personal.dayScore'), '24h'), new Option(uiLabel('personal.weekScore'), '7d'));
    const show = button(uiLabel('family.show'), () => load('all', display), 'primary');
    function clear() {
      feedback.textContent = '';
      output.replaceChildren();
      show.disabled = !site.value;
    }
    for (const control of [site, echo, period]) control.addEventListener('change', clear);
    clear();
    form.append(hint(text('help')), node('div', 'field-grid two',
      label(text('site'), site), label(text('echo'), echo)), node('div', 'button-row',
      label(uiLabel('personal.checked'), period), show, reload), feedback, output);

    function load(require, done) {
      clear();
      if (show.disabled) return;
      const body = {...selection, site_profile:site.value, echo_profile:echo.value || site.value,
        window:period.value, require};
      run(() => post('ipv6-history', body), report => {
        if (edit.contains(form)) done(report);
      }, feedback);
    }
    function display(report) {
      const stamp = at => new Date(at * 1000).toLocaleString(lang);
      const elapsed = new Intl.RelativeTimeFormat(lang, {style:'short'});
      const seconds = new Intl.NumberFormat(lang, {style:'unit', unit:'second', maximumFractionDigits:2});
      function attempt(side, success) {
        const title = side.result === 'stale' ? text('stale') :
          side.result === 'passed' ? success : uiLabel('family.' + side.result);
        const cell = node('td', '', title);
        if (side.result !== 'passed' && Object.hasOwn(statuses, side.status))
          cell.append(hint(uiLabel(statuses[side.status])));
        if (side.checked_at !== null) {
          const age = report.as_of - side.checked_at;
          const [unit, scale] = age >= 86400 ? ['day',86400] : age >= 3600 ? ['hour',3600] :
            age >= 60 ? ['minute',60] : ['second',1];
          cell.append(hint(stamp(side.checked_at) + ' · ' + elapsed.format(-Math.floor(age / scale), unit)));
        }
        return cell;
      }
      const labels = {
        all:uiLabel('personal.all'), both:uiLabel('family.site_both_ipv6'),
        site:uiLabel('family.site_target_ipv6'), exit:uiLabel('family.site_exit_ipv6'),
        ipv4:uiLabel('family.site_exit_ipv4'), 'site-unknown':text('siteUnknown'),
        'exit-unknown':uiLabel('family.noExit'), missing:text('missing'), apart:uiLabel('family.apart'),
      };
      const filter = node('select'), count = hint(''), table = node('div', 'table-wrap');
      count.setAttribute('role', 'status');
      for (const [key, title] of Object.entries(labels))
        filter.append(new Option(title + ' · ' + fmt(report.counts[key]), key));
      const matches = () => report.rows.filter(row => filter.value === 'all' || row.matches.includes(filter.value));
      function recheck(done) {
        const expected = matches();
        if (!expected.length) return;
        load(filter.value, latest => {
          // A check may have finished, aged out or replaced an earlier success since display.
          if (JSON.stringify(latest.rows) !== JSON.stringify(expected)) {
            feedback.textContent = text('changed');
            return;
          }
          done(latest);
        });
      }
      const mark = button(text('pick'), () => recheck(latest => {
        pick(latest.rows.map(row => selection.ids[row.position - 1]));
      }));
      const save = button(uiLabel('family.save'), () => recheck(latest => {
        const rows = latest.rows.map(row => ({...row, list_row:positions[row.position - 1]}));
        saveText(JSON.stringify({...latest, rows}, null, 2), 'ipv6-history.json');
        output.append(controls, count, table);
      }));
      const controls = node('div', 'button-row', label(uiLabel('family.siteFilter'), filter), mark, save);
      function renderRows() {
        const visible = matches(), skipped = selection.ids.length - report.counts.all;
        count.textContent = text('asOf', {time:stamp(report.as_of), shown:visible.length, total:report.counts.all});
        if (skipped) count.append(' · ' + text('skipped', {count:skipped}));
        mark.disabled = save.disabled = !visible.length;
        table.replaceChildren();
        if (!visible.length) {
          table.append(hint(t('cat.empty')));
          return;
        }
        const head = node('tr'), rows = node('tbody');
        for (const title of [uiLabel('family.rows'), uiLabel('family.siteTarget'), uiLabel('family.siteEcho'), text('gap')])
          head.append(node('th', '', title));
        for (const row of visible) {
          const exit = row.echo.exit_family === 6 ? labels.exit : row.echo.exit_family === 4 ? labels.ipv4 : labels['exit-unknown'];
          const result = node('td', '', row.gap_s === null ? '—' : seconds.format(row.gap_s));
          if (row.matches.includes('both')) result.append(node('div', 'badge pass', labels.both));
          if (row.matches.includes('apart')) result.append(node('div', 'badge warn', labels.apart));
          if (row.truncated) result.append(hint(uiLabel('family.truncated')));
          rows.append(node('tr', '', node('td', '', String(positions[row.position - 1])),
            attempt(row.site, labels.site), attempt(row.echo, exit), result));
        }
        table.append(node('table', 'imp-table', node('thead', '', head), rows));
      }
      filter.addEventListener('change', renderRows);
      output.append(controls, count, table);
      renderRows();
    }
  }
