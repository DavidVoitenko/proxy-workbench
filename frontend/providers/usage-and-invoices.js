  // Decimal GB. Rounding a fractional byte up would authorize extra traffic.
  function bytes(raw) {
    const match = /^(\d{1,7})(?:[.,](\d{1,9}))?$/.exec(raw.trim());
    if (!match) return null;
    const n = Number(match[1] + (match[2] || '').padEnd(9, '0'));
    return Number.isSafeInteger(n) ? n : null;
  }
  function gb(n) {
    const digits = String(n).padStart(10,'0');
    return (digits.slice(0,-9) + '.' + digits.slice(-9)).replace(/0+$/, '').replace(/\.$/, '');
  }
  window.pwbCombinedQuota = function combinedQuota(area, status, run) {
    const text = key => uiLabel('combinedQuota.' + key);
    const stamp = at => new Date(at * 1000).toISOString().slice(0,19).replace('T',' ') + ' UTC';
    const amount = n => Number.isSafeInteger(n) ? gb(n) + ' GB' : '—';
    const refresh = button(uiLabel('traffic.refresh'), load);
    const header = el('div'), content = el('div');
    header.className = 'card-title';
    header.append(el('h3', text('title')), refresh);
    area.append(header, hint(text('scope')), hint(text('pace')), content);
    let timer, generation = 0;
    function invalidate() {
      generation++;
      clearTimeout(timer);
      content.replaceChildren();
      status.textContent = quotaText('changed');
    }
    function expireAt(seconds) {
      clearTimeout(timer);
      timer = setTimeout(invalidate, Math.max(0, seconds * 1000 - Date.now()));
    }
    function load() {
      invalidate();
      const id = generation;
      run(() => quotaRead({action:'combined-options'}), data => {
        if (id !== generation) return;
        if (data.schema !== 'combined-quota/1') throw new Error();
        expireAt(data.expires_at);
        display(data);
      });
    }
    function display(data) {
      const fields = el('div'), accounts = el('div'), report = el('div');
      fields.className = accounts.className = 'field-grid two';
      report.setAttribute('aria-live', 'polite');
      const checks = new Map(), titles = new Map();
      for (const storage of data.unavailable) {
        content.append(hint(uiLabel(quotaStores[storage]) + ' · ' + uiLabel('personal.unavailable')));
      }
      for (const row of data.accounts) {
        const box = el('input');
        box.type = 'checkbox';
        box.autocomplete = 'off';
        const title = [uiLabel(quotaStores[row.storage]), row.provider,
          names[row.source] || uiLabel('ledger.manual'), 'personal-' + row.entry_code, row.expires].filter(Boolean).join(' · ');
        checks.set(row.key, box);
        titles.set(row.key, title);
        accounts.append(label(title, box));
      }
      content.append(accounts);
      if (new Set(data.accounts.map(row => row.storage)).size < 2) {
        status.textContent = text('select');
        return;
      }
      const from = el('input'), until = el('input'), limit = el('input'), value = el('input'), mode = el('select');
      const date = new Date(data.issued_at * 1000);
      date.setUTCDate(1);
      date.setUTCHours(0,0,0,0);
      for (const input of [from, until]) {
        input.type = 'datetime-local';
        input.step = '1';
        input.required = true;
        input.value = date.toISOString().slice(0,19);
        date.setUTCMonth(date.getUTCMonth() + 1);
      }
      for (const input of [limit, value]) {
        input.type = 'text';
        input.inputMode = 'decimal';
        input.maxLength = 17;
        input.autocomplete = 'off';
        input.required = true;
      }
      mode.append(new Option(uiLabel('allowance.remaining'), 'remaining_bytes'),
        new Option(text('external'), 'external_bytes'));
      mode.onchange = () => { value.value = ''; clear(); };
      fields.append(label(uiLabel('meter.from'), from), label(uiLabel('meter.until'), until),
        label(uiLabel('allowance.limit'), limit), label(uiLabel('meter.title'), mode),
        label(uiLabel('invoice.amount') + ' (GB)', value));
      const calculate = button(uiLabel('allowance.forecast'), estimate);
      const selection = () => data.accounts.filter(row => checks.get(row.key).checked);
      content.append(hint(text('select')), fields, calculate, report);
      function clear() {
        report.replaceChildren();
        expireAt(data.expires_at);
        status.textContent = '';
        const chosen = selection();
        calculate.disabled = chosen.length > 128 || new Set(chosen.map(row => row.storage)).size < 2;
      }
      accounts.oninput = () => { value.value = ''; clear(); };
      fields.oninput = event => {
        if (event.target !== value) value.value = '';
        clear();
      };
      clear();
      function estimate() {
        clear();
        if (calculate.disabled || ![from, until, limit, value].every(field => field.reportValidity())) return;
        const start = from.valueAsNumber / 1000, reset_at = until.valueAsNumber / 1000;
        const now = Math.floor(Date.now()/1000);
        if (!(start < now && now < reset_at && reset_at - start <= 366*86400)) {
          status.textContent = text('period');
          return;
        }
        const limit_bytes = bytes(limit.value), reading = bytes(value.value);
        if (limit_bytes === null || reading === null) {
          status.textContent = uiLabel('allowance.invalid');
          return;
        }
        const id = generation;
        const payload = {action:'combined-forecast', issued_at:data.issued_at, start, reset_at, limit_bytes,
          accounts:selection().map(({storage, key}) => ({storage, key})), [mode.value]:reading};
        run(async () => {
          try { return await quotaRead(payload); }
          catch (error) {
            if (['invalid_selection','vault_locked'].includes(error?.code)) return null;
            throw error;
          }
        }, result => {
          if (id !== generation) return;
          if (!result || Date.now() >= Math.min(data.expires_at, reset_at) * 1000) { invalidate(); return; }
          if (result.schema !== data.schema || result.accounts.length !== payload.accounts.length ||
              result.accounts.some(row => !checks.get(row.key)?.checked)) throw new Error();
          expireAt(Math.min(data.expires_at, reset_at));
          const line = (key, n) => uiLabel(key) + ' · ' + amount(n);
          report.append(hint(uiLabel('runForecast.snapshot', {time:stamp(result.as_of)})));
          for (const row of result.accounts) {
            report.append(hint(titles.get(row.key) + ' · ' + amount(row.gateway_bytes) +
              ' · ' + uiLabel('meter.sessions') + ' ' + row.sessions));
          }
          for (const reason of result.reasons) {
            const message = ['unassigned','login_changed','history_gap'].includes(reason) ? uiLabel('invoice.' + reason) :
              ['conflict','duplicate'].includes(reason) ? text(reason) :
              reason === 'range' ? uiLabel('allowance.invalid') : uiLabel('meter.' + reason);
            report.append(hint(message));
          }
          const t = result.totals, f = result.forecast;
          if (t) {
            report.append(el('strong', line('allowance.remaining', t.remaining_bytes)),
              hint([line('ledger.activity', t.gateway_bytes), line('combinedQuota.external', t.external_bytes),
                line('allowance.used', t.used_bytes)].join(' · ')));
          }
          if (f) {
            report.append(hint([line('allowance.dailyUsage', f.daily_bytes), line('allowance.atReset', f.projected_bytes),
              line('allowance.excess', f.excess_bytes), uiLabel('allowance.resets') + ' ' + stamp(result.reset_at)].join(' · ')));
            const state = f.state === 'at_risk' ? 'predicted' : f.state;
            report.append(el('strong', quotaText(state) + (f.exhaust_at === null ? '' :
              ' · ' + uiLabel('allowance.runsOut') + ' ' + stamp(f.exhaust_at))));
          } else report.append(hint(uiLabel('allowance.uncertain')));
          report.append(hint(uiLabel('allowance.paymentUnknown')));
        });
      }
    }
    load();
    return () => { clearTimeout(timer); generation++; };
  };

  function invoice(initialStorage = 'session', initialProvider = '', counters = false) {
    const current = ++turn;
    discard();
    const text = (key, vars) => uiLabel('invoice.' + key, vars);
    const bar = el('div'), fields = el('div'), columns = el('div'), mapping = el('div'), output = el('div');
    const status = hint(''), file = el('input'), provider = el('input'), from = el('input'), until = el('input');
    const store = el('select'), delimiter = el('select'), unit = el('select'), decimal = el('select');
    const reference = el('select'), volume = el('select'), amount = el('select'), time = el('select');
    const currency = el('select'), match = button(text(counters ? 'loadCounters' : 'map'), mapAccounts);
    let rows = [], sequence = 0;
    const active = id => current === turn && id === sequence;
    const choices = (select, values) => values.forEach(v => select.add(new Option(v,v)));
    store.append(new Option(uiLabel('provider.thisSession'), 'session'),
      new Option(uiLabel('provider.systemPasswordStore'), 'system'),
      new Option(uiLabel('personal.encryptedFile'), 'file'));
    store.value = initialStorage;
    provider.value = initialProvider;
    provider.autocomplete = 'off';
    provider.maxLength = 80;
    provider.required = true;
    file.type = 'file';
    file.accept = '.csv,text/csv';
    delimiter.append(new Option(',', ','), new Option(';', ';'), new Option(text('tab'), '\t'));
    for (const [symbol, factor] of Object.entries({B:1,KB:1000,MB:1000000,GB:1000000000,
      KiB:1024,MiB:1048576,GiB:1073741824})) {
      unit.add(new Option(factor === 1 ? symbol : symbol + ' (' + factor.toLocaleString(lang) + ' B)', symbol));
    }
    choices(decimal, ['.',',']);
    choices(currency, ['USD','EUR','GBP','UAH','PLN','RUB','CAD','AUD','CNY','JPY','CHF']);
    const now = Date.now();
    for (const field of [from, until]) {
      field.type = 'datetime-local';
      field.step = '1';
      field.required = true;
      field.value = new Date(now - (field === from ? 7 * 86400000 : 0)).toISOString().slice(0,19);
    }
    bar.className = 'card-title';
    fields.className = columns.className = 'field-grid two';
    bar.append(el('h2', text(counters ? 'counters' : 'title')), button(uiLabel('personal.close'), reset));
    fields.append(label(uiLabel('provider.storage'), store), label(uiLabel('personal.provider'), provider),
      label(uiLabel('meter.from'), from), label(uiLabel('meter.until'), until));
    if (!counters) fields.append(label(text('file'), file), label(text('separator'), delimiter));
    columns.append(label(text('reference'), reference), label(text('usage'), volume),
      label(text('unit'), unit), label(text('decimal'), decimal), label(text('amount'), amount),
      label(text('currency'), currency), label(text('time'), time));
    status.setAttribute('role','status');
    if (counters) {
      fields.append(label(text('unit'), unit), label(text('decimal'), decimal), label(text('separator'), delimiter));
      root.replaceChildren(bar, hint(text('counterHelp')), fields, match, status, mapping, output);
    } else {
      root.replaceChildren(bar, hint(text('help')), fields, hint(text('timeHint')), columns, match, status, mapping, output);
    }
    function invalidate() {
      sequence++;
      status.textContent = '';
      mapping.replaceChildren();
      output.replaceChildren();
      match.disabled = !counters && !rows.length;
      currency.disabled = !amount.value;
    }
    function problem(code, line) {
      const known = ['invalid_file','invalid_mapping','invalid_number','invalid_time','empty_window',
        'counter_mapping','unit_mismatch','counter_reset','history_gap','login_changed','unassigned'];
      const message = code === 'vault_locked' ? uiLabel('provider.unlockThePasswordStore') :
        ['session_overlap','unfinished_session','unverified_session'].includes(code) ? uiLabel('meter.' + code) :
        text(known.includes(code) ? code : counters ? 'counterFailed' : 'failed');
      status.textContent = line ? text('row', {row:line}) + ' · ' + message : message;
    }
    // Keep files, headers and external references in the tab. Counter files need exact IDs and units.
    function parse(raw, sep) {
      if (raw.includes('\0')) throw new Error();
      const records = [];
      let row = [], value = '', quoted = false, closed = false;
      for (let i = 0; i <= raw.length; i++) {
        const c = raw[i];
        if (quoted) {
          if (c === undefined) throw new Error();
          if (c !== '"') value += c;
          else if (raw[i + 1] === '"') { value += '"'; i++; }
          else { quoted = false; closed = true; }
        } else if (c === sep || c === '\r' || c === '\n' || c === undefined) {
          if (c === '\r' && raw[i + 1] === '\n') i++;
          if (c !== sep && !row.length && !value && !closed) continue;
          row.push(counters ? value : value.trim());
          value = '';
          closed = false;
          if (row.length > 64) throw new Error();
          if (c !== sep) {
            if (records.length > 4096 || (records.length && row.length !== records[0].length)) throw new Error();
            records.push(row);
            row = [];
          }
        } else if (closed) throw new Error();
        else if (c === '"') {
          if (value) throw new Error();
          quoted = true;
        } else value += c;
      }
      if (records.length < 2 || records[0].length < 2 ||
          records[0].some(h => !h || h.length > 100 || /[\x00-\x1f]/.test(h))) throw new Error();
      return records;
    }
    async function read() {
      rows = [];
      invalidate();
      columns.hidden = true;
      const id = sequence, selectedFile = file.files[0];
      if (!selectedFile) return;
      try {
        if (selectedFile.size > 256 * 1024) throw new Error();
        const raw = new TextDecoder('utf-8', {fatal:true}).decode(await selectedFile.arrayBuffer());
        if (!active(id)) return;
        const table = parse(raw, delimiter.value);
        const header = table.shift();
        for (const select of [reference, volume, amount, time]) {
          select.replaceChildren(new Option('—', ''));
          for (const [i, title] of header.entries()) select.add(new Option((i + 1) + ' · ' + title, String(i)));
        }
        rows = table;
        columns.hidden = false;
        invalidate();
      } catch { if (active(id)) problem('invalid_file'); }
    }
    function accountName(item) {
      const name = item.entry_code ? 'personal-' + item.entry_code : uiLabel('ledger.archived');
      return '#' + item.number + ' · ' + name + ' · ' + item.account_id.slice(0,10);
    }
    async function request(body, id) {
      try {
        const result = await api('/api/provider-invoice', body);
        if (!active(id)) return;
        if (result.ok === true) return result;
        problem(result.code, counters ? null : result.row);
      } catch { if (active(id)) problem('failed'); }
    }
    async function mapAccounts() {
      invalidate();
      if ((!counters && !rows.length) || !provider.reportValidity()) return;
      const selected = [reference.value, volume.value, amount.value, time.value].filter(Boolean);
      if (!counters && (!reference.value || !volume.value || new Set(selected).size !== selected.length)) {
        problem('invalid_mapping');
        return;
      }
      const base = {provider:provider.value.trim(), storage:store.value,
        start:Date.parse(from.value + 'Z') / 1000, end:Date.parse(until.value + 'Z') / 1000};
      if (!Number.isSafeInteger(base.start) || !Number.isSafeInteger(base.end) || base.start >= base.end) {
        problem('invalid_time');
        return;
      }
      const id = sequence;
      status.textContent = uiLabel('provider.loading');
      match.disabled = true;
      const view = await request({...base, action:'accounts'}, id);
      if (!active(id)) return;
      match.disabled = false;
      if (!view) return;
      status.textContent = '';
      if (counters) return editCounters(view.accounts, base, id);
      const known = new Set(), aliases = new Map(), list = el('datalist');
      list.id = 'invoice-account-ids';
      for (const account of view.accounts) {
        known.add(account.account_id);
        list.append(new Option(accountName(account), account.account_id));
      }
      for (const [i, row] of rows.entries()) {
        const alias = row[reference.value];
        if (!alias) continue;
        if (!aliases.has(alias)) aliases.set(alias, {row:i + 2, count:0});
        aliases.get(alias).count++;
      }
      mapping.append(hint(text('mappingHint')), list);
      const links = el('div');
      links.className = 'field-grid two';
      for (const [alias, item] of aliases) {
        const input = item.input = el('input');
        input.autocomplete = 'off';
        input.setAttribute('list', list.id);
        input.maxLength = 32;
        if (known.has(alias)) input.value = alias;
        input.oninput = () => { output.replaceChildren(); status.textContent = ''; };
        links.append(label(text('referenceRows', item), input));
      }
      const compare = button(text('compare'), async () => {
        if (!active(id) || compare.disabled) return;
        output.replaceChildren();
        const projected = [];
        for (const [index, row] of rows.entries()) {
          const account = aliases.get(row[reference.value])?.input.value.trim() || null;
          if (account && !known.has(account)) { problem('invalid_mapping', index + 2); return; }
          const quantity = row[volume.value], cost = amount.value ? row[amount.value] || null : null;
          const when = time.value ? row[time.value] : null;
          if (![quantity, cost].every(v => v === null || /^[0-9]{1,16}(?:[.,][0-9]{1,12})?$/.test(v))) {
            problem('invalid_number', index + 2);
            return;
          }
          if (when !== null && !/^(?:[0-9]{1,12}|[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2}))$/.test(when)) {
            problem('invalid_time', index + 2);
            return;
          }
          projected.push([account, quantity, cost, when]);
        }
        status.textContent = uiLabel('provider.loading');
        compare.disabled = links.inert = true;
        const data = await request({...base, action:'compare', rows:projected, unit:unit.value,
          currency:amount.value ? currency.value : null, decimal:decimal.value, timed:!!time.value}, id);
        compare.disabled = links.inert = false;
        if (active(id) && data) show(data);
      });
      mapping.append(links, compare);
    }
    function editCounters(accounts, base, id) {
      if (!accounts.length || accounts.some(a => !a.entry_code)) return problem('counter_mapping');
      const inputs = new Map(), imports = el('div'), wrap = el('div'), table = el('table');
      const sides = ['start', 'end'];
      const clear = () => { output.replaceChildren(); status.textContent = ''; };
      const valid = value => /^[0-9]{1,16}(?:[.,][0-9]{1,12})?$/.test(value);
      wrap.className = 'table-wrap';
      imports.className = 'field-grid two';
      table.setAttribute('aria-label', text('loadCounters'));
      const head = table.createTHead().insertRow(), body = table.createTBody();
      head.append(el('th', uiLabel('ledger.account')), el('th', text('start')), el('th', text('end')));
      for (const account of accounts) {
        const row = body.insertRow(), cells = {};
        row.insertCell().textContent = '#' + account.number + ' · personal-' + account.entry_code + ' · ' + account.account_id;
        inputs.set(account.account_id, cells);
        for (const side of sides) {
          const input = cells[side] = el('input');
          input.autocomplete = 'off';
          input.inputMode = 'decimal';
          input.setAttribute('aria-label', text(side) + ' #' + account.number);
          input.oninput = clear;
          row.insertCell().append(input);
        }
      }
      for (const side of sides) {
        const picker = file.cloneNode();
        const at = String(base[side]), utc = new Date(base[side] * 1000).toISOString().replace('.000Z', 'Z');
        imports.append(label(text(side) + ' · CSV · ' + utc, picker));
        picker.onchange = async () => {
          if (!active(id) || !picker.files[0]) return;
          clear();
          mapping.inert = true;
          for (const pair of inputs.values()) pair[side].value = '';
          try {
            const source = picker.files[0];
            if (source.size > 256 * 1024) throw new Error();
            const raw = new TextDecoder('utf-8', {fatal:true}).decode(await source.arrayBuffer());
            if (!active(id)) return;
            const [header, ...rows] = parse(raw, delimiter.value);
            if (header.length !== 4 || header.join(',') !== 'account_id,at,unit,used') throw new Error();
            const values = new Map();
            for (const [i, [code, when, symbol, value]] of rows.entries()) {
              if (!inputs.has(code) || values.has(code)) return problem('counter_mapping', i + 2);
              if (when !== at && when !== utc) return problem('invalid_time', i + 2);
              if (symbol !== unit.value) return problem('unit_mismatch', i + 2);
              if (!valid(value)) return problem('invalid_number', i + 2);
              values.set(code, value);
            }
            if (values.size !== inputs.size) return problem('counter_mapping');
            for (const [code, value] of values) inputs.get(code)[side].value = value;
          } catch { if (active(id)) problem('invalid_file'); }
          finally { picker.value = ''; mapping.inert = false; }
        };
      }
      const compare = button(text('compare'), async () => {
        if (!active(id) || mapping.inert) return;
        clear();
        const rows = [];
        for (const [code, pair] of inputs) {
          for (const side of sides) {
            const input = pair[side];
            if (!valid(input.value)) {
              input.focus();
              return problem('invalid_number');
            }
            rows.push([code, String(base[side]), unit.value, input.value]);
          }
        }
        status.textContent = uiLabel('provider.loading');
        mapping.inert = true;
        const result = await request({...base, action:'readings', rows, unit:unit.value, decimal:decimal.value}, id);
        mapping.inert = false;
        if (active(id) && result) show(result);
      });
      wrap.append(table);
      mapping.append(hint(text('counterCsv')), imports, wrap, compare);
    }
    function show(data) {
      const report = data.report, sums = report.totals;
      const number = value => Number.isSafeInteger(value) ? value.toLocaleString(lang) : '—';
      const price = value => value == null ? '—' : value + ' ' + report.currency;
      const local = new Map(data.accounts.map(a => [a.number, accountName(a)]));
      const summary = counters ? ['different'] : ['rows','excluded','compared','different','missing_invoice','missing_history'];
      status.textContent = summary.map(k => text(k) + ' ' + number(k === 'rows' ? sums.lines : sums[k])).join(' · ');
      const wrap = el('div'), table = el('table');
      wrap.className = 'table-wrap';
      table.setAttribute('aria-label', text(counters ? 'counters' : 'title'));
      const headers = counters ? [uiLabel('ledger.account'), text('start') + ' (B)', text('end') + ' (B)',
        text('change'), text('measured'), text('difference'), uiLabel('meter.failedBytes'), uiLabel('meter.sessions')] :
        [uiLabel('ledger.account'), uiLabel('personal.status'), text('rows'), text('billed'),
        text('measured'), text('delta'), text('amount')];
      const head = table.createTHead().insertRow();
      for (const name of headers) head.append(el('th', name));
      const body = table.createTBody();
      for (const item of report.accounts) {
        const row = body.insertRow();
        if (counters) {
          row.insertCell().textContent = local.get(item.number);
          for (const value of [item.provider_start_bytes, item.provider_end_bytes, item.provider_change_bytes,
            item.gateway_bytes, item.provider_minus_gateway_bytes, item.failed_bytes, item.sessions])
            row.insertCell().textContent = number(value);
          continue;
        }
        const reasons = item.reasons.filter(r => ['history_start','no_sessions','session_overlap',
          'unfinished_session','unverified_session'].includes(r)).map(r => uiLabel('meter.' + r));
        const explanation = [text(item.state), ...reasons].join(' · ');
        for (const value of [local.get(item.number), explanation, number(item.lines), number(item.billed_bytes),
          number(item.measured_bytes), number(item.difference_bytes), price(item.amount)]) row.insertCell().textContent = value;
      }
      wrap.append(table);
      const lines = counters ? [text('change') + ' ' + number(sums.provider_change_bytes),
        text('measured') + ' ' + number(sums.gateway_bytes), text('difference') + ' ' + number(sums.provider_minus_gateway_bytes)] :
        [text('billed') + ' ' + number(sums.billed_bytes), text('measured') + ' ' + number(sums.measured_bytes),
        text('delta') + ' ' + number(sums.difference_bytes), text('unmatched') + ' ' + sums.unmatched_lines +
        ' (' + number(sums.unmatched_bytes) + ' B)', uiLabel('ledger.unassigned') + ' ' + number(sums.unassigned_bytes) + ' B'];
      if (report.currency) lines.push(text('amount') + ' ' + price(sums.amount), text('missingAmount') + ' ' + sums.missing_amounts);
      const download = button(text('download'), () => {
        if (turn !== current || !download.isConnected) return;
        const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type:'application/json'}));
        const link = el('a');
        link.download = counters ? 'provider-readings.json' : 'provider-invoice.json';
        link.href = url;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      });
      output.replaceChildren(hint(lines.join(' · ')), wrap, hint(text(counters ? 'counterCaution' : 'caution')), download);
      if (counters) return;
      if (!report.complete) output.prepend(hint(text('incomplete')));
      if (report.unassigned_state !== 'no_data') output.prepend(hint(uiLabel('ledger.unassignedNote')));
    }
    columns.hidden = true;
    file.onchange = delimiter.onchange = counters ? invalidate : read;
    for (const field of [store,provider,from,until,reference,volume,amount,time,unit,decimal,currency]) {
      field.addEventListener('input', invalidate);
    }
    invalidate();
  }
