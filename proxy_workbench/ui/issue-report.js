(() => {
  'use strict';
  const root = document.getElementById('issue-report');
  if (!root) return;



  function element(tag, classes) {
    const node = document.createElement(tag);
    if (classes) node.className = classes;
    if (tag === 'button') node.type = 'button';
    return node;
  }

  const opener = element('button', 'button light');
  const dialog = element('dialog');
  const heading = element('h2');
  const close = element('button', 'button light');
  const header = element('div', 'card-title');
  const label = element('label');
  const edit = element('textarea');
  const note = element('p', 'hint');
  const status = element('p', 'hint');
  const actions = element('div', 'button-row');
  const copy = element('button', 'button primary');
  const github = element('button', 'button light');
  opener.setAttribute('aria-haspopup', 'dialog');
  heading.id = 'issue-report-heading';
  dialog.setAttribute('aria-labelledby', heading.id);
  edit.id = label.htmlFor = 'issue-report-text';
  edit.rows = 15;
  edit.spellcheck = false;
  edit.autocomplete = 'off';
  note.id = 'issue-report-privacy';
  edit.setAttribute('aria-describedby', note.id);
  status.setAttribute('role', 'status');
  header.append(heading, close);
  actions.append(copy, github);
  dialog.append(header, note, label, edit, status, actions);
  root.append(opener, dialog);

  const words = () => Object.fromEntries(
    ["title", "editor", "steps", "expected", "actual", "note", "copy", "github", "failed", "manual"].map(
      key => [key, uiLabel('issue.' + key)]));
  function translate() {
    const text = words();
    opener.textContent = heading.textContent = text.title;
    close.textContent = t('common.close');
    note.textContent = text.note;
    label.textContent = text.editor;
    copy.textContent = text.copy;
    github.textContent = text.github;
  }

  let sequence = 0;
  opener.addEventListener('click', async () => {
    if (dialog.open) return;
    const request = ++sequence;
    edit.value = '';
    edit.disabled = copy.disabled = github.disabled = true;
    status.textContent = t('diag.loading');
    dialog.showModal();
    let summary;
    try {
      const result = await api('/api/issue-report', {}, {timeoutMs: 60000});
      if (typeof result?.summary === 'string') summary = result.summary;
    } catch { /* An exception can contain local paths or server text. */ }
    if (request !== sequence || !dialog.open) return;
    const text = words();
    edit.value = [text.steps, text.expected, text.actual].map(title => '## ' + title + '\n\n').join('\n')
      + (summary ? '\n```text\n' + summary + '\n```' : '');
    edit.disabled = copy.disabled = github.disabled = false;
    status.textContent = summary ? '' : text.failed;
    edit.focus();
    edit.setSelectionRange(text.steps.length + 4, text.steps.length + 4);
  });
  edit.addEventListener('input', () => {
    copy.disabled = !edit.value.trim();
    status.textContent = '';
  });
  copy.addEventListener('click', async () => {
    const request = sequence;
    const draft = edit.value;
    try {
      await navigator.clipboard.writeText(draft);
      if (dialog.open && request === sequence && edit.value === draft) status.textContent = t('results.copied');
    } catch {
      if (!dialog.open || request !== sequence) return;
      edit.focus();
      edit.select();
      status.textContent = words().manual;
    }
  });
  github.addEventListener('click', () => {
    window.open('https://github.com/DavidVoitenko/proxy-workbench/issues/new', '_blank', 'noopener,noreferrer');
  });
  close.addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++sequence;
    edit.value = status.textContent = '';
  });
  document.addEventListener('pwb:language', translate);
  translate();
})();
