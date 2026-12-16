(() => {
  'use strict';
  const topics = [
    ['#min_anonymity', 'anonymity', 'anon.min'],
    ['#judge-url', 'judge', 'anon.judge'],
    ['#dnsbl-enabled', 'dnsbl', 'identity.dnsbl'],
    ['#result-anon', 'anonymity', 'col.anonymity'],
    ['[data-download="proxy.pac"]', 'pac', null],
    ['#connect-route .connect-step-title', 'session', 'gateway.activeConns'],
  ];
  const dialog = document.createElement('dialog');
  const title = document.createElement('h2');
  const description = document.createElement('p');
  const close = document.createElement('button');
  const guide = document.createElement('button');
  title.id = 'term-title';
  description.id = 'term-description';
  dialog.setAttribute('aria-labelledby', title.id);
  dialog.setAttribute('aria-describedby', description.id);
  close.type = guide.type = 'button';
  close.className = 'button light';
  guide.className = 'button text';
  dialog.className = 'card';
  close.addEventListener('click', () => dialog.close());
  guide.addEventListener('click', () => {
    dialog.close();
    showTab('help');
  });
  dialog.append(title, description, close, guide);
  document.body.append(dialog);

  for (const [selector, topic, key] of topics) {
    const source = document.querySelector(selector);
    if (!source) continue;
    const hint = document.createElement('button');
    hint.type = 'button';
    hint.className = 'button text chip';
    hint.setAttribute('aria-haspopup', 'dialog');
    hint.dataset.glossary = topic;
    hint.textContent = '?';
    const term = () => key ? t(key) : 'PAC';
    function translate() {
      hint.title = uiLabel('glossary.' + topic);
      hint.setAttribute('aria-label', uiLabel('glossary.hint') + ' · ' + term());
    }
    hint.addEventListener('click', () => {
      title.textContent = term();
      description.textContent = hint.title;
      close.textContent = t('common.close');
      guide.textContent = uiLabel('glossary.more');
      dialog.showModal();
      close.focus();
    });
    translate();
    document.addEventListener('pwb:language', translate);
    // Keep the help button outside the label so a click cannot toggle a setting.
    const host = source.closest('label') || source;
    host.insertAdjacentElement('afterend', hint);
  }
})();
