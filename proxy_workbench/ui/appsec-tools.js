// A command for checking the owner's own site with Burp Suite, OWASP ZAP or mitmproxy. It runs in a terminal.
(() => {
  'use strict';
  const root = document.getElementById('appsec-tools');
  if (!root) return;
  const own = key => 'workspace.appsec.' + key;
  function node(tag, className = '', ...children) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  }
  function said(tag, key, className = '') {
    const item = node(tag, className);
    item.dataset.i18n = key;
    item.textContent = t(key);
    return item;
  }
  const tool = node('select'), port = node('input'), site = node('input'), line = node('code', 'catalog-sample');
  tool.id = 'appsec-tool';
  tool.append(new Option('Burp Suite', 'burp'), new Option('OWASP ZAP', 'zap'), new Option('mitmproxy', 'mitmproxy'));
  port.id = 'appsec-port';
  port.type = 'number';
  port.min = '1';
  port.max = '65535';
  port.placeholder = '8901';
  site.id = 'appsec-site';
  site.type = 'text';
  site.spellcheck = false;
  site.placeholder = 'app.example.test';
  port.autocomplete = site.autocomplete = 'off';
  line.id = 'appsec-command';
  const copy = said('button', 'api.copy', 'button light');
  copy.type = 'button';
  copy.id = 'appsec-copy';
  copy.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(line.textContent);
      toast(t('results.copied'));
    } catch { getSelection().selectAllChildren(line); }
  });
  const summary = said('summary', own('title'));
  root.replaceChildren(node('details', 'advanced-accordion', summary, said('p', own('intro'), 'hint'),
    node('div', 'field-grid two', node('label', '', said('span', 'workspace.devExport.tool'), tool),
      node('label', '', said('span', own('port')), port), node('label', '', said('span', own('site')), site)),
    said('p', own('run'), 'hint'), line, node('div', 'button-row', copy)));
  function draw() {
    // Only characters of an address or a port reach the command, so a pasted text cannot add another one.
    const target = site.value.trim().replace(/[^\p{L}\p{N}.:*/_[\]-]/gu, '') || site.placeholder;
    line.textContent = `proxy-workbench appsec-tools --tool ${tool.value} --port ${Number(port.value) || port.placeholder} ` +
      `--target "${target}" --output ./appsec-${tool.value}`;
  }
  for (const item of [tool, port, site]) item.addEventListener('input', draw);
  draw();
})();
