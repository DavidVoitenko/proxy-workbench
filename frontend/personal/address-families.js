      function familyExport(output, report, selection, picker, byPosition) {
        const panel = node('div');
        output.append(panel);
        const choices = report.rows.map(row => {
          const box = input('checkbox');
          box.setAttribute('aria-label', uiLabel('family.exportRow', {row:row.list_row}));
          byPosition.get(row.position).cells[0].prepend(box);
          return {box, row, item:byId.get(selection.ids[row.position - 1])};
        });
        function filter() {
          const require = {exit_ipv6:'exit', target_ipv6:'site', both_ipv6:'both',
            two_exit_ipv6:'two_exit', two_target_ipv6:'two_site', two_both_ipv6:'two_both',
            two_dual:'two_dual'}[picker.value];
          const eligible = [];
          for (const choice of choices) {
            const {box, row} = choice;
            box.checked = false;
            box.hidden = !require || !row.export_tokens?.[require];
            if (!box.hidden) eligible.push(choice);
          }
          if (!require) {
            panel.replaceChildren(...(report.site_echo ? [hint(uiLabel('family.exportHelp'))] : []));
            return;
          }
          const all = input('checkbox'), count = hint('');
          count.setAttribute('role', 'status');
          const download = button(uiLabel(report.site_echo ? 'family.exportDownload' : 'family.dualDownload'), () => {
            const chosen = eligible.filter(c => c.box.checked);
            if (!chosen.length) return;
            const credentials = chosen.some(c => c.item.auth);
            if (credentials && !confirm([uiLabel('family.site_' + picker.value),
                uiLabel('family.rows') + ' · ' + chosen.map(c => c.row.list_row).join(', '),
                uiLabel('personal.anyoneWithThisFileCanRead'), uiLabel('personal.downloadAnyway')].join('\n'))) return;
            const body = {...selection, run:report.run, require, confirm_credentials:credentials,
              select:chosen.map(c => c.row.export_tokens[require])};
            run(() => post('family-export', body), result => {
              saveText(result.content, result.filename);
              status.textContent = uiLabel('family.exportDone', {count:chosen.length});
            });
          }, 'primary');
          function update() {
            const n = eligible.filter(c => c.box.checked).length;
            all.checked = n > 0 && n === eligible.length;
            all.indeterminate = n > 0 && !all.checked;
            all.disabled = !eligible.length;
            download.disabled = !n;
            count.textContent = uiLabel('family.exportCount', {count:n, total:eligible.length});
          }
          all.onchange = () => {
            for (const {box} of eligible) box.checked = all.checked;
            update();
          };
          for (const {box} of eligible) box.onchange = update;
          panel.replaceChildren(node('div', 'button-row', label(uiLabel('family.exportAll'), all), count, download));
          const matches = picker.value.startsWith('two_')
            ? report.repeated_positions[picker.value.slice(4)] : report.matching_positions[picker.value];
          if (eligible.length < matches.length)
            panel.append(hint(uiLabel('family.exportBlocked')));
          update();
        }
        picker.addEventListener('change', filter);
        filter();
      }
      function missingSummary(plan) {
        const positions = familyPositions(plan.selection);
        return plan.missing.map(({position, side}) =>
          uiLabel('family.rows') + ' ' + positions[position - 1] + ' · ' +
          uiLabel(side === 'echo' ? 'family.siteEcho' : 'family.siteTarget')).join(' / ');
      }
      function resumeFamily(plan, report) {
        if (JSON.stringify(plan.selection) !== JSON.stringify(familySelection())) {
          status.textContent = uiLabel('family.stale');
          return;
        }
        familyForm(true, {run:plan.run, resume:plan.token, missing:plan.missing, summary:missingSummary(plan),
          values:report?.values, previous:report?.rows.map(row => [row.echo.checked_at, row.ipv6.checked_at])});
      }
      function familyRecheck(output, report, selection, picker, byPosition) {
        const plan = data.family_pending?.find(p => p.run === report.run &&
          JSON.stringify(p.selection) === JSON.stringify(selection));
        if (plan) {
          output.append(hint(missingSummary(plan)), button(uiLabel('family.resumeReview', {count:plan.missing.length}),
            () => resumeFamily(plan, report), 'primary'));
        }
        const choices = [];
        for (const row of report.rows) {
          for (const [side, offer] of Object.entries(row.recheck || {})) {
            const cell = byPosition.get(row.position).cells[side === 'echo' ? 1 : 2];
            const box = input('checkbox');
            const title = uiLabel(side === 'echo' ? 'family.recheckEcho' : 'family.recheckSite', {row:row.list_row});
            if (offer.status === 'network_unverified') cell.append(hint(uiLabel('family.recheckNetwork')));
            cell.append(label(title, box));
            choices.push({box, title, token:offer.token});
          }
        }
        if (!choices.length) return;
        const review = button(uiLabel('family.recheckReview'), () => {
          const chosen = choices.filter(c => c.box.checked);
          if (!chosen.length || JSON.stringify(selection) !== JSON.stringify(familySelection())) return;
          const previous = report.rows.map(row => [row.echo.checked_at, row.ipv6.checked_at]);
          familyForm(true, {run:report.run, values:report.values, previous, select:chosen.map(c => c.token),
            summary:chosen.map(c => c.title).join(' · ')});
        });
        review.disabled = true;
        for (const {box} of choices)
          box.onchange = () => { review.disabled = !choices.some(c => c.box.checked); };
        picker.addEventListener('change', () => {
          for (const {box} of choices) box.checked = false;
          review.disabled = true;
        });
        output.append(hint(uiLabel('family.recheckHelp')), review);
      }
      function familyTable(output, report, selection, ...controls) {
        const positions = familyPositions(selection);
        const separate = report.site_echo;
        function attempt(probe, version) {
          const exit = probe.exit_family
            ? uiLabel('personal.profileExitFamily', {version:probe.exit_family}) : uiLabel('family.noExit');
          const cell = node('td', '', probe.result === 'passed'
            ? (version ? uiLabel('personal.targetFamily', {version}) : exit) : uiLabel('family.' + probe.result));
          if (probe.checked_at !== null) cell.append(hint(new Date(probe.checked_at * 1000).toLocaleString(lang)));
          if (Number.isFinite(probe.ms)) cell.append(hint(Math.round(probe.ms) + ' ' + uiLabel('personal.ms')));
          if (probe.status === 'interrupted') cell.append(hint(uiLabel('family.interrupted')));
          else if (Object.hasOwn(statuses, probe.status) && probe.result !== 'passed')
            cell.append(hint(uiLabel(statuses[probe.status])));
          if (probe.result === 'passed' && !separate) cell.append(hint(exit));
          return cell;
        }
        const totals = node('div', 'imp-counters');
        if (separate) output.append(hint(uiLabel('family.siteNote')));
        else {
          for (const [result, count] of Object.entries(report.counts))
            totals.append(counter(uiLabel('family.' + result), count));
        }
        const rows = node('tbody');
        const byPosition = new Map();
        for (const row of report.rows) {
          row.list_row = positions[row.position - 1];
          const result = node('td');
          if (separate) {
            if (!row.fresh || row.network !== 'same') result.append(hint(uiLabel('family.siteUnverified')));
            else if (report.matching_positions.both_ipv6.includes(row.position))
              result.append(uiLabel('family.site_both_ipv6'));
            else result.append('—');
          } else result.append(uiLabel('family.' + row.verdict));
          if (row.truncated) result.append(hint(uiLabel('family.truncated')));
          if (row.comparison) {
            if (!row.comparison.fresh || row.comparison.network !== 'same')
              result.append(hint(uiLabel('family.echoUnknown')));
            else if (row.comparison.mismatches.length)
              result.append(hint(uiLabel('family.cross')));
          }
          const tr = node('tr', '', node('td', '', String(row.list_row)),
            separate ? attempt(row.echo, null) : attempt(row.ipv4, 4),
            attempt(row.ipv6, 6), result);
          if (separate && report.previous) {
            const prior = report.previous[row.position - 1];
            [row.echo, row.ipv6].forEach((probe, i) => {
              if (probe.checked_at !== null && prior[i] !== null)
                tr.cells[i + 1].append(hint(uiLabel(probe.checked_at === prior[i]
                  ? 'family.recheckKept' : 'family.recheckUpdated')));
            });
          }
          byPosition.set(row.position, tr);
          rows.append(tr);
        }
        const head = node('tr');
        const columns = separate ? [uiLabel('family.siteEcho'), uiLabel('family.siteTarget')] : ['IPv4', 'IPv6'];
        for (const title of [uiLabel('family.rows'), ...columns, uiLabel('personal.status')])
          head.append(node('th', '', title));
        if (!separate) output.append(totals, ...controls);
        if (report.matching_positions || report.repeated_positions) {
          const picker = node('select');
          picker.append(new Option(uiLabel('family.rows') + ' · ' + fmt(report.rows.length), ''));
          const cells = new Map();
          function optionFor(key, name, ids) {
            const option = new Option(name + ' · ' + fmt(ids.length), key);
            option.disabled = !ids.length;
            picker.append(option);
            cells.set(key, new Set(ids));
          }
          if (separate) {
            for (const key of ['exit_ipv6', 'target_ipv6', 'both_ipv6', 'exit_ipv4'])
              optionFor(key, uiLabel('family.site_' + key), report.matching_positions[key]);
          } else if (report.matching_positions) {
            for (const target of [4, 6]) for (const exit of [4, 6]) {
              const name = uiLabel('personal.targetFamily', {version:target}) + ' · ' +
                uiLabel('personal.profileExitFamily', {version:exit});
              optionFor(target + '-' + exit, name, report.matching_positions['target_ipv' + target]['exit_ipv' + exit]);
            }
          }
          if (report.repeated_positions) {
            for (const key of separate ? ['exit_ipv6', 'target_ipv6', 'both_ipv6'] : ['dual'])
              optionFor('two_' + key, uiLabel('family.site_two_' + key), report.repeated_positions[key]);
            const previous = [];
            for (const row of report.rows) {
              if (!row.previous_started) continue;
              const note = hint(uiLabel('family.previousRun',
                {time:new Date(row.previous_started * 1000).toLocaleString(lang)}));
              note.hidden = true;
              byPosition.get(row.position).cells[3].append(note);
              previous.push(note);
            }
            picker.addEventListener('change', () => {
              for (const note of previous) note.hidden = !picker.value.startsWith('two_');
            });
            output.append(hint(uiLabel(separate ? 'family.twoHelp' : 'family.dualHelp')));
          }
          picker.addEventListener('change', () => {
            const allowed = cells.get(picker.value);
            for (const [position, tr] of byPosition) tr.hidden = Boolean(allowed && !allowed.has(position));
          });
          output.append(label(uiLabel(separate ? 'family.siteFilter' : 'family.compare'), picker));
          if (separate || report.repeated_positions) familyExport(output, report, selection, picker, byPosition);
          if (separate) familyRecheck(output, report, selection, picker, byPosition);
        }
        output.append(node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', head), rows)));
      }
      function familySelection() {
        const chosen = items.filter(item => selected.has(item.id));
        return {ids:chosen.map(item => item.id),
          expected_accesses:chosen.map(item => [item.storage, item.revision])};
      }
      function familyPositions(selection) {
        const positions = new Map(ids.map((key, index) => [key, index + 1]));
        return selection.ids.map(key => positions.get(key));
      }
      const compareHistory = button(uiLabel('ipv6History.open'), () => {
        const selection = familySelection();
        ipv6History(edit, data.profiles || [], selection, familyPositions(selection), run, matches => {
          selected.clear();
          for (const id of matches) selected.add(id);
          boxes.forEach((box, index) => { box.checked = selected.has(ids[index]); });
          sync();
        }, () => {
          selected.clear();
          for (const box of boxes) box.checked = false;
          sync();
          refresh();
        });
      });
      function familyChanges(output, selection, changes) {
        const positions = familyPositions(selection);
        const headings = {site:uiLabel('family.siteTarget'), exit:uiLabel('family.siteEcho')};
        const labels = {lost:'family.trendLost', restored:'family.trendRestored', stable:'family.trendStable',
          unknown:'family.uncertain', not_comparable:'personal.referenceUnverified'};
        const reasons = {missing:'family.trendMissing', times:'family.trendTimes', pause:'family.trendPause',
          unverified:'family.trendLink', network:'family.recheckNetwork', local_denied:'trial.denied',
          unavailable:'personal.unavailable', policy:'blocklist.failed'};
        const observations = {passed:'family.trendPassed', failed:'personal.checkFailed',
          echo_failed:'personal.checkFailed', family_unknown:'family.noExit', proxy_failure:'family.proxy_failure',
          inconclusive:'family.inconclusive', missing:'family.missing', interrupted:'family.interrupted'};
        const outcome = value => ({ipv4:'IPv4', ipv6:'IPv6'})[value] || uiLabel(observations[value]);
        const group = change => change.startsWith('stable_') ? 'stable' : change;
        const time = stamp => stamp ? new Date(stamp * 1000).toLocaleString(lang) : '—';
        const filter = node('select'), table = node('tbody');
        filter.append(new Option(uiLabel('family.rows') + ' · ' + fmt(changes.rows.length), ''));
        output.append(node('strong', '', uiLabel('family.trendTitle')), hint(uiLabel('family.trendHelp')));
        for (const [side, title] of Object.entries(headings)) {
          const totals = node('div', 'imp-counters');
          const counts = {};
          for (const [change, count] of Object.entries(changes.counts[side])) {
            const key = group(change);
            counts[key] = (counts[key] || 0) + count;
          }
          for (const [key, name] of Object.entries(labels)) {
            if (!counts[key]) continue;
            totals.append(counter(uiLabel(name), counts[key]));
            filter.append(new Option([title, uiLabel(name), fmt(counts[key])].join(' · '), side + '/' + key));
          }
          output.append(node('strong', '', title), totals);
        }
        const head = node('tr');
        for (const title of [uiLabel('family.rows'), uiLabel('family.trendStarts'), ...Object.values(headings)])
          head.append(node('th', '', title));
        function showRows() {
          table.replaceChildren();
          const [side, key] = filter.value.split('/');
          for (const row of changes.rows) {
            if (side && group(row[side].change) !== key) continue;
            const tr = node('tr', '', node('td', '', String(positions[row.position - 1])),
              node('td', '', time(row.previous_started), hint('→ ' + time(row.started))));
            for (const {change, previous, current, reason} of [row.site, row.exit]) {
              const detail = reason ? uiLabel(reasons[reason]) : outcome(previous) + ' → ' + outcome(current);
              tr.append(node('td', '', node('strong', '', uiLabel(labels[group(change)])), hint(detail)));
            }
            table.append(tr);
          }
        }
        filter.addEventListener('change', showRows);
        showRows();
        output.append(label(uiLabel('family.siteFilter'), filter),
          node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', head), table)));
      }
      function familyHistory(selection, runs, changes) {
        const output = node('div'), picker = node('select');
        edit.replaceChildren(hint(uiLabel('family.historyHelp')), output);
        if (!runs.length) {
          output.append(hint(uiLabel('family.no_checks')));
          return;
        }
        for (const entry of runs)
          picker.append(new Option(new Date(entry.started * 1000).toLocaleString(lang) + ' · ' + entry.code +
            (entry.site_echo ? ' · ' + uiLabel('family.siteCheck') : ''), entry.run));
        const compare = button(uiLabel('family.trendTitle'), () => {
          picker.value = 'changes';
          show();
        });
        if (changes) picker.append(new Option(uiLabel('family.trendTitle'), 'changes'));
        function show() {
          output.replaceChildren();
          compare.hidden = picker.value === 'changes';
          if (compare.hidden) {
            familyChanges(output, selection, changes);
            return;
          }
          const report = runs.find(entry => entry.run === picker.value);
          if (!report.site_echo) output.append(hint(uiLabel('family.historyHelp')));
          familyTable(output, report, selection);
        }
        picker.addEventListener('change', show);
        edit.replaceChildren(label(uiLabel('family.history'), picker), ...(changes ? [compare] : []), output);
        show();
      }
      const checkFamilies = button(uiLabel('family.check'), () => familyForm(false));
      const checkSite = button(uiLabel('family.siteCheck'), () => familyForm(true));
      function familyForm(separate, retry) {
        if (selected.size > 20) {
          edit.replaceChildren(hint(uiLabel('family.selection')));
          return;
        }
        const selection = familySelection();
        const history = button(uiLabel('family.history'), () => run(() => post('family-history', selection),
          data => {
            if (JSON.stringify(selection) === JSON.stringify(familySelection()))
              familyHistory(selection, data.runs, data.changes);
          }));
        if (selection.ids.some(id => !checkable.includes(id))) {
          edit.replaceChildren(hint(uiLabel('family.selection')), history);
          return;
        }
        const url = input('url'), ipv4 = input('text'), ipv6 = input('text'), review = node('div');
        url.maxLength = 2048;
        ipv4.maxLength = 15;
        ipv6.maxLength = 45;
        const echoURL = input('url'), echoIP = input('text');
        echoURL.maxLength = 2048;
        echoIP.maxLength = 45;
        const fields = separate ? [url, ipv6, echoURL, echoIP] : [url, ipv4, ipv6];
        const echo = input('checkbox');
        echo.addEventListener('change', () => review.replaceChildren());
        for (const field of fields) {
          field.required = true;
          field.spellcheck = false;
          field.addEventListener('input', () => review.replaceChildren());
        }
        if (retry?.values) fields.forEach((field, i) => { field.value = retry.values[i]; });
        const preview = button(uiLabel(retry ? 'family.recheckPreview' : 'family.preview'), () => {
          review.replaceChildren();
          if (!fields.every(field => field.reportValidity())) return;
          const values = fields.map(field => field.value);
          const spec = separate
            ? {...selection, target:values[0], ipv6:values[1], echo:values[2], echo_ipv6:values[3]}
            : {...selection, target:values[0], ipv4:values[1], ipv6:values[2]};
          if (echo.checked) spec.target_echo = true;
          if (retry?.resume) Object.assign(spec, {run:retry.run, resume:retry.resume});
          else if (retry) Object.assign(spec, {run:retry.run, select:retry.select});
          run(() => post('family-check', {...spec, action:'preview'}), plan => {
            if (echo.checked !== Boolean(plan.target_echo) || echo.checked !== Boolean(spec.target_echo)) return;
            if (retry && (retry.run !== plan.run || JSON.stringify(retry.select) !== JSON.stringify(plan.select) ||
                retry.resume !== plan.resume || JSON.stringify(retry.missing) !== JSON.stringify(plan.missing))) return;
            const owned = input('checkbox'), duplicate = input('checkbox');
            const permitted = () => owned.checked && (!plan.unconfirmed || duplicate.checked);
            const start = button(uiLabel(retry?.resume ? 'family.resumeStart' : retry ? 'family.recheckStart' : 'family.start'), () => {
              if (!permitted() || !review.contains(start) || echo.checked !== Boolean(spec.target_echo) ||
                  fields.some((field, i) => field.value !== values[i])) return;
              review.replaceChildren();
              run(() => post('family-check', {...spec, action:'start', ticket:plan.ticket,
                confirm_owned:values, trust_proxies:true,
                ...(plan.unconfirmed ? {confirm_unconfirmed:duplicate.checked} : {})}), result => {
                if (!result.started) throw new Error();
                pendingFamily = {selection, id:result.run, values, previous:retry?.previous};
                observedRunning = true;
                status.textContent = uiLabel('personal.checkingProxies');
                nextProgress(500);
                renderBusy();
              });
            }, 'primary');
            start.disabled = true;
            for (const field of [owned, duplicate])
              field.addEventListener('change', () => { start.disabled = !permitted(); });
            const names = ['siteURL', 'siteIP', 'echoURL', 'echoIP'];
            const summary = node('div', 'mono', ...values.map((value, i) =>
              node('div', '', separate ? uiLabel('family.' + names[i]) + ' · ' + value : value)));
            if (summary.style) summary.style.overflowWrap = 'anywhere';
            review.replaceChildren(hint(uiLabel(separate ? 'family.siteReview' : 'family.review', {count:plan.requests})),
              hint((retry ? retry.summary : uiLabel('family.rows') + ' · ' + familyPositions(selection).join(', ')) +
                ' · ' + plan.code), summary, ...(spec.target_echo ? [hint(uiLabel('family.echoHint'))] : []),
              label(uiLabel(retry ? 'family.recheckOwned' : separate ? 'family.siteOwned' : 'family.owned'), owned),
              ...(plan.unconfirmed ? [label(uiLabel('family.recheckDuplicate'), duplicate)] : []), start);
          });
        });
        if (separate) {
          edit.replaceChildren(hint(uiLabel(retry ? 'family.recheckTargets' : 'family.siteHelp')),
            ...(retry ? [hint(retry.summary)] : []),
            node('div', 'field-grid two', label(uiLabel('family.siteURL'), url), label(uiLabel('family.siteIP'), ipv6),
              label(uiLabel('family.echoURL'), echoURL), label(uiLabel('family.echoIP'), echoIP)),
            node('div', 'button-row', preview, history), review);
          return;
        }
        edit.replaceChildren(hint(uiLabel('family.checkHelp')), label(uiLabel('family.targetHttpsUrl'), url),
          node('div', 'field-grid two', label(uiLabel('family.targetIpv4'), ipv4), label(uiLabel('family.targetIpv6'), ipv6)),
          label(uiLabel('family.echo'), echo), node('div', 'button-row', preview, history), review);
      }
      const compareFamilies = button(uiLabel('family.compare'), () => {
        const ipv4 = node('select'), ipv6 = node('select'), period = node('select'), output = node('div');
        // Keep the profile names, which can contain addresses, out of this panel.
        const keys = [...new Set((data.profiles || []).map(entry => entry.id))];
        for (const field of [ipv4, ipv6]) {
          field.append(new Option('—', ''));
          for (const key of keys) field.append(new Option(key.slice(0,8), key));
        }
        period.append(new Option(uiLabel('personal.ipv6LastDay'), '24h'),
          new Option(uiLabel('personal.ipv6LastWeek'), '7d'));
        const show = button(uiLabel('family.show'), () => compare(false));
        function clear() {
          output.replaceChildren();
          show.disabled = !ipv4.value || !ipv6.value || ipv4.value === ipv6.value;
        }
        for (const field of [ipv4, ipv6, period]) field.addEventListener('change', clear);
        clear();
        edit.replaceChildren(hint(uiLabel('family.help')), node('div', 'button-row',
          label('IPv4', ipv4), label('IPv6', ipv6), label(uiLabel('personal.checked'), period), show), output);
        function compare(save) {
          clear();
          if (show.disabled) return;
          const selection = familySelection();
          const body = {...selection, ipv4_profile:ipv4.value, ipv6_profile:ipv6.value, window:period.value};
          run(() => post('family-report', body), report => {
            if (!area.contains(output)) return;
            familyTable(output, report, selection, button(uiLabel('family.save'), () => compare(true)));
            if (save) saveText(JSON.stringify(report, null, 2), 'ipv4-ipv6.json');
          });
        }
      });
      const telegram = button(uiLabel('telegramDesk.open'), () => {
        clearTimeout(telegramTimer);
        edit.replaceChildren();
        if (!data.file_unlocked) {
          edit.append(hint(uiLabel('telegramDesk.locked')));
          return;
        }
        const picked = items.filter(item => selected.has(item.id));
        const body = {ids:picked.map(item => item.id),
          expected_accesses:picked.map(item => [item.storage, item.revision])};
        run(() => post('telegram-preview', body), showPreview);
        function addMTProto() {
          clearTimeout(telegramTimer);
          const source = input('text'), checks = input('text'), links = input('checkbox'), allow = input('checkbox');
          source.spellcheck = checks.spellcheck = false;
          const show = button(uiLabel('telegramDesk.combine'), () => {
            if (show.disabled) return;
            const mtproto = {source:source.value, checks:checks.value, links:links.checked, confirm:allow.checked};
            run(() => post('telegram-preview', {...body, mtproto}), showPreview);
          });
          function update() {
            show.disabled = !allow.checked || !source.value || !checks.value;
          }
          source.oninput = checks.oninput = links.onchange = () => {
            allow.checked = false;
            update();
          };
          allow.onchange = update;
          update();
          edit.replaceChildren(hint(uiLabel('telegramDesk.files')),
            node('div', 'field-grid two', label(uiLabel('telegramDesk.source'), source),
              label(uiLabel('telegramDesk.checks'), checks)),
            label(uiLabel('telegramDesk.links'), links), label(uiLabel('telegramDesk.allow'), allow), show);
        }
        function showPreview({rows, mtproto = [], limit, seconds}) {
          edit.replaceChildren();
          if (!rows.length) {
            edit.append(hint(uiLabel('telegramDesk.empty')), hint(uiLabel('telegramDesk.profile')));
            return;
          }
          telegramChoices(edit, status, run, active, {rows, mtproto, limit, seconds}, {items, picked, addMTProto});
        }
      });
      const download = button(uiLabel('personal.export'), () => {
        const format = node('select'), include = input('checkbox');
        const title = uiLabel('personal.exportTemplate');
        for (const [name, value] of [['TXT', 'txt'], ['Clash', 'clash'], ['sing-box', 'sing-box'], [title, 'template']]) {
          format.append(new Option(name, value));
        }
        // Match export_templates.py. Neither preview nor template file handling uses a selected record.
        const sample = {'{scheme}':'https', '{host}':'proxy.example', '{port}':'8443',
          '{username}':'demo', '{password}':'demo@123', '{country}':'DE', '{note}':'test note',
          '{change_url}':'https://provider.invalid/example'};
        function example(source) {
          if (typeof source !== 'string' || source.length > 128) return '';
          const parts = source.split(/([ :/@,;|]+)/);
          const fields = parts.filter((_, i) => i % 2 === 0);
          if (!fields.every(key => Object.hasOwn(sample, key)) || new Set(fields).size !== fields.length) return '';
          return parts.map((part, i) => i % 2 ? part : encodeURIComponent(sample[part])).join('');
        }
        function readPattern(source, json) {
          if (!json && example(source)) return source;  // Legacy TXT.
          try {
            const data = JSON.parse(source);
            if (data?.version !== 1 || !Object.hasOwn(data, 'version') || !Object.hasOwn(data, 'template') ||
                Object.keys(data).length !== 2 || !example(data.template)) return '';
            // V1 needs no escapes. Require literal JSON tokens, including both keys
            // exactly once (JSON.parse by itself silently discards duplicate keys).
            const compact = source.replace(/"[^"]*"|[ \t\r\n]+/g, token => token.startsWith('"') ? token : '');
            return compact === JSON.stringify(data) ? data.template : '';
          } catch { return ''; }
        }
        const pattern = input('text'), file = input('file'), preview = node('code');
        pattern.value = '{scheme}://{host}:{port}';
        pattern.spellcheck = false;
        file.accept = '.txt,.json';
        preview.setAttribute('aria-live', 'polite');
        const fields = node('div', 'button-row');
        for (const key of Object.keys(sample)) {
          fields.append(button(key, () => {
            const prefix = pattern.value.slice(0, pattern.selectionStart).endsWith('}') ? ':' : '';
            pattern.setRangeText(prefix + key, pattern.selectionStart, pattern.selectionEnd, 'end');
            pattern.focus();
            refresh();
          }));
        }
        const saveTemplate = button(uiLabel('personal.templateSave'), () => {
          if (example(pattern.value)) saveText(pattern.value, 'proxy-template.txt');
        });
        const share = button(uiLabel('personal.templateShare'), () => {
          if (example(pattern.value)) {
            saveText(JSON.stringify({version:1, template:pattern.value}), 'proxy-template.json');
          }
        });

        // Use the pattern itself as the title. No free text, sample values or
        // selected rows can enter the library, even when importing a file.
        const library = node('select'), notice = hint(''), libraryLimit = 32;
        notice.setAttribute('role', 'status');
        const showLibrary = button(uiLabel('personal.templateLibrary'), () => updateLibrary());
        const addPattern = button(uiLabel('personal.templateAdd'), () => updateLibrary('add'));
        const removePattern = button(uiLabel('personal.templateRemove'), () => updateLibrary('remove'));
        const picker = label(uiLabel('personal.templateChoose'), library);
        picker.hidden = true;
        let saved = [];
        function updateLibrary(action) {
          include.checked = false;
          if (action && !example(pattern.value)) return;
          const body = action ? {action, template:pattern.value} : {};
          run(() => post('export-templates', body).catch(error => ({error:error?.code})), result => {
            const entries = result?.templates;
            if (result?.version !== 1 || !Array.isArray(entries) || entries.length > libraryLimit ||
                !entries.every(example) || new Set(entries).size !== entries.length) {
              notice.textContent = result?.error === 'template_limit'
                ? uiLabel('personal.templateLibraryFull') : uiLabel('personal.templateStorageError');
              return;
            }
            saved = entries;
            library.replaceChildren(new Option(uiLabel('personal.templateChoose'), ''),
              ...saved.map(value => new Option(value, value)));
            picker.hidden = false;
            library.disabled = !saved.length;
            notice.textContent = saved.length === libraryLimit ? uiLabel('personal.templateLibraryFull')
              : uiLabel('personal.templateLibrary') + ' · ' + saved.length;
            refresh();
          });
        }
        library.addEventListener('change', () => {
          pattern.value = saved.includes(library.value) ? library.value : '';
          refresh();
        });
        // Values are per-export and never enter a request or a saved
        // pattern. Use the record revision, not the position in the file.
        const linkInputs = new Map(), links = node('div');
        function configureLinks(needed) {
          links.hidden = !needed;
          if (!needed) {
            for (const {field} of linkInputs.values()) field.value = '';
            linkInputs.clear();
            links.replaceChildren();
            return;
          }
          if (linkInputs.size) return;
          links.append(hint(uiLabel('personal.linkPrivacy')));
          for (const [index, item] of items.entries()) {
            if (!selected.has(item.id) || ['expired', 'delete_pending'].includes(item.status)) continue;
            const field = input('password');
            field.maxLength = 4096;
            field.spellcheck = false;
            field.addEventListener('paste', event => {
              if (/[\r\n]/.test(event.clipboardData?.getData('text/plain') || '')) {
                event.preventDefault();
                field.value = '';
                status.textContent = uiLabel('personal.linkInvalid');
              }
            });
            links.append(label(uiLabel('personal.linkField', {n:index + 1}) + ' · ' + item.proxy, field));
            linkInputs.set(item.id, {field, item});
          }
        }
        function currentLinks() {
          const values = new Map();
          for (const [id, {field, item}] of linkInputs) {
            const value = field.value;
            try {
              if (value) {
                if (value.length > 4096 || !/^https:\/\/[^/?#@]+(?:[/?]|$)/i.test(value) ||
                    /[\s\\#\u0000-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2066-\u2069]/u.test(value))
                  throw new Error();
                const url = new URL(value);
                if (url.protocol !== 'https:' || !url.hostname || url.username || url.password || url.port === '0')
                  throw new Error();
              }
              values.set(id, {item, encoded:encodeURIComponent(value).replace(/[!'()*]/g,
                char => '%' + char.charCodeAt(0).toString(16).toUpperCase())});
            } catch {
              status.textContent = uiLabel('personal.linkInvalid');
              field.focus();
              return null;
            }
          }
          return values;
        }
        function joinLocalLinks(result, values) {
          if (!Array.isArray(result.fragments) || result.fragments.length + result.skipped !== selected.size)
            throw new Error();
          return result.fragments.map(row => {
            const entry = values.get(row.id);
            if (!entry || !selected.has(row.id) || entry.item.storage !== row.storage ||
                entry.item.revision !== row.revision || typeof row.before !== 'string' ||
                typeof row.after !== 'string' || /[\r\n]/.test(row.before + row.after)) throw new Error();
            values.delete(row.id);
            return row.before + entry.encoded + row.after + '\n';
          }).join('');
        }
        const credentials = hint(uiLabel('personal.templateCredentials'));
        const builder = node('div', '', showLibrary, notice, picker,
          label(title, pattern), fields, hint(uiLabel('personal.templateExample')), preview,
          hint(uiLabel('personal.templateEncoding')), credentials, links,
          node('div', 'button-row', addPattern, removePattern, saveTemplate, share),
          label(uiLabel('personal.templateLoad'), file));
        function refresh() {
          include.checked = false;
          builder.hidden = format.value !== 'template';
          const text = example(pattern.value);
          configureLinks(!builder.hidden && !!text && pattern.value.includes('{change_url}'));
          preview.textContent = text || uiLabel('personal.templateInvalid');
          const exists = saved.includes(pattern.value);
          library.value = exists ? pattern.value : '';
          addPattern.disabled = !text || exists || saved.length === libraryLimit;
          removePattern.disabled = !exists;
          saveTemplate.disabled = share.disabled = !text;
          credentials.hidden = !text || !/\{(?:username|password)\}/.test(pattern.value);
          include.disabled = !builder.hidden && credentials.hidden;
        }
        format.addEventListener('change', refresh);
        pattern.addEventListener('input', refresh);
        pattern.addEventListener('paste', event => {
          // A single-line input would silently strip line breaks before validation.
          if (/[\r\n]/.test(event.clipboardData?.getData('text/plain') || '')) {
            event.preventDefault();
            pattern.value = '';
            refresh();
          }
        });
        file.addEventListener('change', () => {
          const chosen = file.files[0];
          file.value = '';
          if (!chosen) return;
          pattern.value = '';
          refresh();
          if (chosen.size > 1024) {
            preview.textContent = uiLabel('personal.templateFileError');
            return;
          }
          run(() => chosen.text(), source => {
            pattern.value = readPattern(source, /\.json$/i.test(chosen.name));
            refresh();
            if (!pattern.value) preview.textContent = uiLabel('personal.templateFileError');
          });
        });
        refresh();

        const warn = uiLabel('personal.anyoneWithThisFileCanRead');
        edit.replaceChildren(label(uiLabel('personal.fileFormat'), format), builder,
          label(uiLabel('personal.includePasswords'), include), hint(warn),
          button(uiLabel('personal.downloadFile'), () => {
            const secrets = include.checked && !include.disabled;
            include.checked = false;
            const body = {ids:[...selected], format:format.value, include_credentials:secrets, confirm:secrets};
            if (onlyStable) body.stable_only = true;
            if (family) body.exit_family = family;
            if (targetIPv6) body.target_family = 6;
            if (profileExitIPv6) body.profile_exit_family = 6;
            if ((targetIPv6 || profileExitIPv6) && ipv6Window !== 'last_7d') body.ipv6_window = ipv6Window;
            if (profileExitIPv6 || body.ipv6_window) {
              body.expected_accesses = body.ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
            }
            if (profile) body.profile_id = profile;
            if (comparison && profile) body.reference_status = comparison;
            if (comparison && !profile) {
              body.latest_reference_status = comparison;
              body.expected_accesses = body.ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
            }
            if (format.value === 'template') {
              if (!example(pattern.value)) { refresh(); return; }
              if (!credentials.hidden && !secrets) { include.focus(); return; }
              body.template = pattern.value;
            }
            let localLinks;
            if (body.template?.includes('{change_url}')) {
              localLinks = currentLinks();
              if (!localLinks) return;
              body.local_change_urls = body.confirm = true;
            }
            if ((secrets || localLinks) && !confirm((localLinks ? uiLabel('personal.linkPrivacy') + '\n' : '') +
                warn + ' ' + uiLabel('personal.downloadAnyway'))) return;
            if (localLinks) for (const {field} of linkInputs.values()) field.value = '';
            run(() => post('export', body), result => {
              saveText(localLinks ? joinLocalLinks(result, localLinks) : result.content, result.filename);
              status.textContent = (uiLabel('personal.skipped2') + ' ') + result.skipped;
            });
          }, 'primary'));
      });
