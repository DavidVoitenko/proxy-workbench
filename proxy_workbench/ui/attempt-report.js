(() => {
  'use strict';
  const label = key => uiLabel('attemptReport.' + key);
  let dismiss;

  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  function button(id, text) {
    const control = node('button', 'button light', text);
    control.id = 'attempt-report-' + id;
    control.type = 'button';
    return control;
  }

  // The download is a complete offline document. For the live dialog copy
  // only its text and table structure, never styles, attributes or links.
  function view(documentText) {
    const template = document.createElement('template');
    template.innerHTML = documentText;
    const main = template.content.querySelector('main');
    if (!main?.querySelector('section')) throw new Error();
    const allowed = ['section', 'h1', 'h2', 'p', 'table', 'caption', 'thead', 'tbody', 'tr', 'th', 'td', 'ul', 'li'];
    function copy(item) {
      if (item.nodeType === Node.TEXT_NODE) return document.createTextNode(item.textContent);
      const tag = item.localName;
      if (!allowed.includes(tag)) throw new Error();
      const element = node(tag, tag === 'table' ? 'imp-table' : '', ...Array.from(item.childNodes, copy));
      return tag === 'table' ? node('div', 'table-wrap', element) : element;
    }
    return Array.from(main.childNodes, copy);
  }

  function openReport(owner, trigger, identity) {
    if (!owner.open || !trigger.isConnected) return;
    dismiss?.();
    const language = lang === 'ru' ? 'ru' : 'en';
    const dialog = node('dialog');
    dialog.id = 'attempt-report';
    dialog.setAttribute('aria-label', label('open'));
    const close = button('close', t('common.close'));
    const save = button('save', label('save'));
    const show = button('show', label('open'));
    const number = node('input');
    number.type = 'number';
    number.min = number.step = '1';
    number.id = 'attempt-report-number';
    const choose = node('label', '', node('span', '', label('number')), number);
    choose.hidden = true;
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const body = node('div');
    body.id = 'attempt-report-body';
    dialog.append(node('div', 'dialog-heading', node('h2', '', label('open')), close),
      node('p', 'hint', label('note')));
    if (language !== lang) dialog.append(node('p', 'hint', label('language')));
    dialog.append(node('div', 'button-row', choose, show, save), status, body);
    document.body.append(dialog);
    let content = '', sequence = 0;
    const events = new AbortController();
    const options = {signal:events.signal};
    function reset() {
      ++sequence;
      content = '';
      body.replaceChildren();
      save.disabled = true;
      show.disabled = false;
      status.textContent = '';
    }
    function dispose() {
      if (events.signal.aborted) return;
      events.abort();
      reset();
      if (dialog.open) dialog.close();
      dialog.remove();
      if (dismiss === dispose) dismiss = null;
    }
    dismiss = dispose;
    function current(ticket) {
      return sequence === ticket && dialog.open && owner.open && trigger.isConnected;
    }
    async function read() {
      if (!number.reportValidity()) return;
      reset();
      const ticket = sequence;
      const payload = {...identity, lang:language};
      if (number.value !== '') payload.attempt = number.valueAsNumber;
      show.disabled = true;
      status.textContent = uiLabel('personal.working');
      try {
        const reply = await api('/api/attempt-report', payload);
        if (!current(ticket)) return;
        if (typeof reply?.content !== 'string' || !Number.isSafeInteger(reply.attempts) || reply.attempts < 0) {
          throw new Error();
        }
        body.replaceChildren(...view(reply.content));
        content = reply.content;
        choose.hidden = reply.attempts < 2;
        number.max = String(reply.attempts);
        status.textContent = '';
        save.disabled = false;
      } catch {
        if (current(ticket)) status.textContent = label('unavailable');
      } finally {
        if (current(ticket)) show.disabled = false;
      }
    }
    number.addEventListener('input', reset);
    show.addEventListener('click', read);
    close.addEventListener('click', dispose);
    save.addEventListener('click', async () => {
      if (!content || !current(sequence)) return;
      try {
        await saveAsFallback(new Blob([content], {type:'text/html;charset=utf-8'}), 'check-report.html');
      } catch {
        status.textContent = label('unavailable');
      }
    });
    dialog.addEventListener('close', dispose, options);
    owner.addEventListener('close', dispose, options);
    document.addEventListener('pwb:language', dispose, options);
    document.addEventListener('pwb:tab', dispose, options);
    window.addEventListener('pagehide', dispose, options);
    dialog.showModal();
    read();
  }

  window.pwbAttemptReport = ({proxy, detail_token}) => {
    dismiss?.();
    const owner = document.getElementById('details-dialog');
    const body = document.getElementById('details-body');
    if (!owner || !body || !proxy || !detail_token) return;
    const trigger = button('open', label('open'));
    trigger.addEventListener('click', () => openReport(owner, trigger, {proxy, detail_token}));
    body.prepend(node('div', 'button-row', trigger));
  };
})();
