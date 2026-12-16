(() => {
  'use strict';
  const page = document.getElementById('page-gateway');
  if (!page || document.getElementById('developer-export')) return;

  const label = key => uiLabel('devExport.' + key);
  function node(tag, className, id) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (id) element.id = 'developer-export-' + id;
    return element;
  }
  function button(id) {
    const element = node('button', 'button light', id);
    element.type = 'button';
    return element;
  }
  function choice(key) {
    const wrapper = node('label');
    const caption = node('span');
    const select = node('select', '', key);
    select.autocomplete = 'off';
    wrapper.append(caption, select);
    return {wrapper, caption, select};
  }

  const tools = {
    git: ['Git', 'pwb-git.conf'], curl: ['curl', 'pwb-curl.conf'],
    npm: ['npm', 'pwb-npmrc'], pip: ['pip', 'pwb-pip.conf'],
    gradle: ['Gradle', 'gradle.properties'], apt: ['APT', 'pwb-apt.conf']
  };
  const panel = node('section', 'card');
  panel.id = 'developer-export';
  const title = node('h2', '', 'title');
  panel.setAttribute('aria-labelledby', title.id);
  const hint = node('p', 'hint');
  const controls = node('div', 'button-row');
  const tool = choice('tool'), gateway = choice('gateway');
  for (const [value, [name]] of Object.entries(tools)) {
    tool.select.add(new Option(name, value));
  }
  gateway.select.add(new Option('', 'personal', true, true));
  gateway.select.add(new Option('', 'public'));
  const copy = button('copy'), download = button('download');
  const warning = node('p', 'hint'), fileHint = node('p', 'hint'), undo = node('p', 'hint');
  const status = node('p', 'hint', 'status');
  status.setAttribute('role', 'status');
  const box = node('div', 'code-snippet-box');
  const pre = node('pre'), command = node('code', '', 'command');
  pre.append(command);
  box.append(pre);
  controls.append(gateway.wrapper, tool.wrapper, copy, download);
  panel.append(title, hint, controls, warning, fileHint, status, box, undo);
  const anchor = page.querySelector('#connect-card');
  if (anchor) anchor.after(panel);
  else page.append(panel);

  let generation = 0;
  let busy = false;
  function refresh() {
    title.textContent = label('title');
    hint.textContent = label('hint');
    gateway.caption.textContent = label('gateway');
    gateway.select.options[0].textContent = label('personal');
    gateway.select.options[1].textContent = label('public');
    tool.caption.textContent = label('tool');
    copy.textContent = label('copy');
    download.textContent = label('download');
    warning.hidden = gateway.select.value !== 'public';
    warning.textContent = label('publicWarning');
    fileHint.textContent = (tool.select.value === 'gradle' ? label('gradleFile') + ' ' : '') + label('fileHint');
    undo.textContent = label('undo');
    copy.disabled = download.disabled = busy;
    panel.setAttribute('aria-busy', String(busy));
  }
  function reset() {
    ++generation;
    busy = false;
    command.textContent = '';
    box.hidden = true;
    status.textContent = '';
    refresh();
  }
  function visible() {
    return currentTab === 'gateway' && !document.hidden;
  }
  async function prepare(save) {
    if (busy || !visible()) return;
    reset();
    const ticket = generation;
    const selected = tool.select.value, route = gateway.select.value;
    if (!Object.hasOwn(tools, selected) || !['personal', 'public'].includes(route)) return;
    busy = true;
    refresh();
    try {
      const result = await api('/api/developer-export', {tool: selected, gateway: route});
      if (ticket !== generation || !visible()) return;
      const filename = tools[selected][1];
      if (result?.tool !== selected || result.gateway !== route || result.filename !== filename ||
          !Number.isInteger(result.port) || result.port < 1 || result.port > 65535 ||
          ![result.command, result.usage, result.content].every(value =>
            typeof value === 'string' && value.length > 0 && value.length <= 2048 &&
            !/[\x00-\x08\x0b-\x1f\x7f@]/.test(value)) ||
          /[\r\n]/.test(result.command + result.usage) ||
          !result.command.includes('127.0.0.1') || !result.content.includes('127.0.0.1')) {
        throw new Error();
      }
      command.textContent = save ? result.usage : result.command;
      box.hidden = false;
      if (save) {
        const blob = new Blob([result.content], {type: 'text/plain;charset=utf-8'});
        await saveAsFallback(blob, filename);
        if (ticket === generation) status.textContent = label('saved');
      } else {
        try {
          await navigator.clipboard.writeText(result.command);
          if (ticket === generation) status.textContent = label('copied');
        } catch {
          if (ticket === generation) status.textContent = label('copyFailed');
        }
      }
    } catch (error) {
      if (ticket === generation) {
        command.textContent = '';
        box.hidden = true;
        status.textContent = label(error?.code === 'gateway_unavailable' ? 'unavailable' : 'error');
      }
    } finally {
      if (ticket === generation) {
        busy = false;
        refresh();
      }
    }
  }

  copy.addEventListener('click', () => prepare(false));
  download.addEventListener('click', () => prepare(true));
  tool.select.addEventListener('change', reset);
  gateway.select.addEventListener('change', reset);
  document.addEventListener('pwb:language', reset);
  function leave() {
    gateway.select.value = 'personal';
    reset();
  }
  document.addEventListener('pwb:tab', leave);
  document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); });
  window.addEventListener('pagehide', leave);
  reset();
})();
