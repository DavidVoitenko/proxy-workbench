  function homeIP(saved = false) {
    const current = ++turn;
    discard();
    const text = (key, values) => uiLabel('bindIP.' + key, values);
    const verifyOnPoll = text('reconcile') + ' · ' + uiLabel('provider.autoSync');
    const bar = el('div'), area = el('div'), message = hint('');
    bar.className = 'card-title';
    bar.append(el('h2', text('title')), button(uiLabel('traffic.refresh'), homeIP),
      button(uiLabel('personal.close'), open));
    message.setAttribute('role', 'status');
    root.replaceChildren(bar, hint(text('setup')), message, area);
    if (saved === true) bar.after(hint(text('saved')));
    function reason(code, seconds) {
      if (['revoked','move_limit','stale_snapshot','paused','protected','inputs'].includes(code)) return text(code);
      if (code === 'poll_settings_changed') return text(code);
      if (code === 'rate_limited' || code === 'poll_wait') return text(code, {seconds});
      if (code === 'account_unavailable' || code === 'vault_unavailable') return text('account');
      if (code === 'sync_already_claimed' || code === 'invalid_home_state') return text('unknown');
      if (code === 'busy') return uiLabel('provider.waitForTheCurrentOperationTo');
      if (['add_unproven','add_not_observed'].includes(code)) return text(code) + ' ' + text('unknown');
      return text('review') + ' (' + code + ')';
    }
    async function request(payload, done) {
      if (current !== turn || area.inert) return;
      area.inert = true;
      message.textContent = uiLabel('provider.loading');
      try {
        const data = await post('allowlist', payload);
        if (current !== turn) return;
        message.textContent = '';
        if (!data.scope && data.error) {
          if (['reconcile','inspect_add'].includes(payload.action) &&
              !['rate_limited','account_unavailable','vault_unavailable','busy','revoked','stale_snapshot',
                'add_unproven','add_not_observed'].includes(data.error)) {
            message.textContent = text('unverified');
            return;
          }
          message.textContent = payload.action === 'status' && data.error !== 'protected' ? text('missing') : reason(data.error, data.wait_seconds);
        } else done(data);
      } catch {
        if (current === turn) message.textContent = text('failure');
      } finally {
        area.inert = false;
      }
    }
    function confirmPhrases(box, phrases, action, submit) {
      box.append(hint(text('type')));
      const inputs = phrases.map(phrase => {
        const input = el('input'), title = el('label');
        input.autocomplete = 'off';
        input.spellcheck = false;
        input.required = true;
        input.maxLength = 255;
        title.append(el('code', phrase), input);
        box.append(title);
        return input;
      });
      const mismatch = () => inputs.some((n,i) => n.value !== phrases[i]);
      const accept = button(text(action), () => {
        if (mismatch()) return;
        const values = inputs.map(n => n.value);
        box.replaceChildren();
        submit(...values);
      });
      accept.disabled = true;
      for (const input of inputs) input.addEventListener('input', () => {
        accept.disabled = mismatch();
      });
      box.append(accept);
    }
    function createPlan() {
      const fields = el('div'), box = el('div');
      area.replaceChildren(el('h3', text('create')), hint(text('instructions')), fields);
      function field(key, max) {
        const input = el(key === 'addresses' ? 'textarea' : 'input'), title = el('label');
        input.required = true;
        input.autocomplete = 'off';
        if (max) {
          input.type = 'number';
          input.min = '1';
          input.max = String(max);
        } else if (key === 'addresses') {
          input.rows = 4;
          input.maxLength = 256;
          input.spellcheck = false;
        } else {
          input.inputMode = 'numeric';
          input.pattern = '[1-9][0-9]{0,18}';
          input.maxLength = 19;
        }
        title.append(el('span', text(key)), input);
        fields.append(title);
        return input;
      }
      const plan = field('planID'), record = field('recordID'), ips = field('addresses');
      const hours = field('hours', 168), moves = field('moves', 16);
      fields.addEventListener('input', () => box.replaceChildren());
      const values = () => ({plan:plan.value, record:record.value, hours:hours.valueAsNumber,
        moves:moves.valueAsNumber, ips:ips.value.trim().split(/\r?\n/).map(s => s.trim())});
      area.append(hint(text('previewHint')), button(text('prepare'), () => {
        box.replaceChildren();
        if (![plan,record,ips,hours,moves].every(n => n.reportValidity())) return;
        const details = values();
        request({action:'prepare', confirm:true, ...details}, data => {
          box.append(hint(text('plan', data)), hint(text('revision', data)), hint(text('record', data)),
            hint(text('created', data)), hint(text('match', data)), hint(data.ips.join(' · ')),
            hint(text('saveRisk')), hint(text('saveHint')));
          confirmPhrases(box, data.phrases, 'save', (ips, save) => {
            if (JSON.stringify(details) !== JSON.stringify(values())) return;
            request({action:'save', ticket:data.ticket, sha256:data.sha256, ips, save, confirm:true},
              () => homeIP(true));
          });
        });
      }), box);
    }
    function readOptions(seconds = 300) {
      const retries = el('select'), interval = el('input');
      for (let n = 0; n <= 9; n++) retries.add(new Option(String(n), String(n)));
      interval.type = 'number';
      interval.min = '60';
      interval.max = '86400';
      interval.value = String(seconds);
      interval.required = true;
      return {retries, interval};
    }
    function verifyMove(data) {
      const {retries, interval} = readOptions();
      const network = el('select'), choice = el('div'), entry = el('input');
      network.add(new Option(text('destination'), ''));
      for (const ip of data.ips) network.add(new Option(ip, ip));
      entry.autocomplete = 'off';
      entry.spellcheck = false;
      entry.maxLength = 128;
      const phrase = () => data.switch_prefix + ' ' + network.value;
      const validate = () => { verify.disabled = !!network.value && entry.value !== phrase(); };
      function selectNetwork() {
        entry.value = '';
        choice.replaceChildren(hint(network.value ? text('switchHint', data) : text('pendingRemoval', data)));
        if (network.value) choice.append(label(phrase(), entry));
        validate();
      }
      network.addEventListener('change', selectNetwork);
      entry.addEventListener('input', validate);
      interval.disabled = true;
      retries.addEventListener('change', () => { interval.disabled = retries.value === '0'; });
      const verify = button(text('reconcile'), () => {
        const more = Number(retries.value);
        const payload = {action:'reconcile', scope:data.scope, removal:data.removal, confirm:true};
        let question = text('confirmReconcile', data);
        if (network.value) {
          if (entry.value !== phrase()) return;
          payload.after_switch = entry.value;
          question += '\n' + text('noAccess', {observed:network.value});
        }
        if (more) {
          if (!interval.reportValidity()) return;
          payload.retry_reads = more;
          payload.interval = interval.valueAsNumber;
          question += '\n' + text('retryTerms', {read_limit:more + 1, interval:payload.interval});
        }
        if (confirm(question)) {
          selectNetwork();
          request(payload, result => result.started ? homeIP() : render(result));
        }
      });
      selectNetwork();
      area.append(label(text('network'), network), choice, label(text('retryReads'), retries),
        label(text('retryInterval'), interval), hint(text('retryHint')), verify);
    }
    function inspectAddition(data) {
      const box = el('div');
      area.append(hint(text('previewHint')), button(text('inspectAdd'), () => {
        box.replaceChildren();
        if (!confirm(text('inspectAdd') + '\n' + text('previewHint'))) return;
        request({action:'inspect_add', scope:data.scope, addition:data.addition, confirm:true}, result => {
          box.append(hint(text('addMatch', result)));
        });
      }), box);
    }
    function render(data) {
      if (data.empty) return createPlan();
      const {scope} = data;
      area.replaceChildren(hint(text('plan', data)), hint(data.ips.join(' · ')));
      if (data.record) area.append(hint(text('record', data)));
      if (data.running && data.state === 'removal_unconfirmed') {
        area.append(hint(text(data.state)), hint(data.verify_only ? text('reconcile') : verifyOnPoll),
          hint(text('previewHint')));
      } else if (['add_unconfirmed','added_no_delete','removal_unconfirmed'].includes(data.state)) {
        area.append(hint(text(data.state)));
        if (!data.removal) area.append(hint(text('unknown')));
      } else if (data.state === 'verified') {
        area.append(hint(text('verified')));
        if (data.authorized_here === false) {
          area.append(hint(text('match', data)), hint(text('noAccess', data)));
          if (data.remaining) area.append(hint(text('paused')));
        }
      }
      if (data.read_limit && (data.running || data.read_attempt)) {
        area.append(hint(text('retryTerms', data)));
        if (data.read_attempt) area.append(hint(text('readProgress', data)));
        if (data.waiting && !data.stopping) area.append(hint(text('readWait', data)));
      }
      if (data.running) {
        if (data.stopping) area.append(hint(t('phase.stopping')));
        else if (!data.verify_only) area.append(hint(text('running', data)));
        if (!data.verify_only) area.append(hint(text('stableProgress', data)));
        if (data.state === 'pending' && data.required === 2) area.append(hint(text('pending')));
        if (!data.stopping) area.append(button(text(data.verify_only ? 'stopReads' : 'pause'), () => {
          request({action:'pause', scope, confirm:true}, render);
        }));
        setTimeout(() => {
          if (current === turn && !area.inert) request({action:'status'}, render);
        }, 3000);
      } else {
        const error = data.blocked || data.error;
        if (data.removal) {
          if (data.error && data.read_limit) area.append(hint(text('unverified')));
          verifyMove(data);
        } else if (data.addition) inspectAddition(data);
        else if (error) area.append(hint(reason(error, data.wait_seconds)));
        if (!data.blocked) review(scope, data.saved_polls);
      }
      if (!data.stopping && data.blocked !== 'revoked') {
        area.append(button(text('revoke'), () => {
          if (confirm(text('confirmRevoke', data))) request({action:'revoke', scope, confirm:true}, render);
        }));
      }
    }
    function review(scope, savedPolls) {
      const {interval, retries} = readOptions(savedPolls?.interval);
      const polls = el('select'), verify = el('input'), box = el('div');
      const resume = el('input');
      for (let n = 2; n <= 10; n++) polls.add(new Option(String(n), String(n)));
      if (savedPolls) {
        area.append(hint(text('savedPolls', savedPolls)));
        if (savedPolls.verify) area.append(hint(verifyOnPoll));
        if (savedPolls.retries) area.append(hint(text('savedRetries', savedPolls)));
        polls.value = String(savedPolls.required);
      }
      resume.type = 'checkbox';
      resume.disabled = polls.value === '2';
      resume.addEventListener('change', () => box.replaceChildren());
      polls.addEventListener('change', () => {
        box.replaceChildren();
        resume.disabled = polls.value === '2';
        if (resume.disabled) resume.checked = false;
      });
      verify.type = 'checkbox';
      retries.disabled = true;
      verify.addEventListener('change', () => {
        box.replaceChildren();
        retries.disabled = !verify.checked;
        if (!verify.checked) retries.value = '0';
      });
      retries.addEventListener('change', () => box.replaceChildren());
      interval.addEventListener('input', () => box.replaceChildren());
      area.append(label(text('interval'), interval), label(text('stablePolls'), polls), hint(text('stableHint')),
        label(text('resumePolls'), resume), label(verifyOnPoll, verify),
        label(text('retryReads'), retries), hint(text('retryHint')), hint(text('previewHint')),
        button(text('preview'), () => {
          box.replaceChildren();
          if (!interval.reportValidity()) return;
          const seconds = interval.valueAsNumber, verify_on_poll = verify.checked, required = Number(polls.value);
          const resumePolls = resume.checked, more = Number(retries.value);
          const preview = {action:'preview', scope, interval:seconds, verify_on_poll, confirm:true};
          if (required !== 2) preview.stable_polls = required;
          if (resumePolls) preview.resume_polls = true;
          if (more) preview.retry_reads = more;
          request(preview, data => {
            if (data.required !== required || resumePolls !== Number.isInteger(data.resume_count)) throw new Error();
            box.append(hint(text('match', data)),
              hint(text(required === 2 ? 'risk' : 'stableRisk', {interval:seconds, required})));
            if (resumePolls) box.append(hint(text('resumeRisk', {matches:data.resume_count})));
            if (more) box.append(hint(text('retryTerms', {read_limit:more + 1, interval:seconds})));
            confirmPhrases(box, data.phrases, 'apply', (ips, maintain) => {
              if (interval.valueAsNumber !== seconds || verify.checked !== verify_on_poll ||
                  resume.checked !== resumePolls || Number(polls.value) !== required ||
                  Number(retries.value) !== more) return;
              request({action:'apply', ticket:data.ticket, ips, maintain, confirm:true}, homeIP);
            });
          });
        }), box);
    }
    request({action:'status'}, render);
  }
