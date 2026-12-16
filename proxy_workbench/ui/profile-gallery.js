(() => {
  'use strict';
  const root = document.getElementById('profile-gallery');
  if (!root) return;
  const label = key => uiLabel('gallery.' + key);
  const post = body => api('/api/profile-gallery', body);
  let revision = 0;
  function node(tag, name, ...children) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...children);
    return item;
  }
  function button(text, fn) {
    const action = node('button', 'button light', text);
    action.type = 'button';
    action.addEventListener('click', fn);
    return action;
  }
  function reset() {
    revision++;
    root.replaceChildren(node('div', 'card-title', node('h2','',label('title')),
      button(label('browse'), browse)));
  }
  async function browse() {
    const request = ++revision;
    const message = node('p', 'hint', uiLabel('provider.loading'));
    message.setAttribute('role','status');
    const area = node('div');
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')),
      node('div','button-row',button(uiLabel('traffic.refresh'), browse),
        button(uiLabel('personal.close'), reset))), node('p','hint',label('hint')), area, message);
    let items;
    try {
      items = (await post({action:'list'})).items;
      if (request !== revision) return;
      if (!items.length) throw new Error();
    } catch {
      if (request === revision) message.textContent = label('unavailable');
      return;
    }
    const select = node('select');
    for (const item of items) select.append(new Option(item.title, item.id));
    const details = node('div');
    const show = () => {
      const current = items[select.selectedIndex];
      message.textContent = '';
      details.replaceChildren(node('p','',current.summary),
        node('p','hint',label('targets') + ' · ' + current.targets.join(', ')),
        node('p','hint','SHA-256 · ',node('code','',current.sha256)));
      if (current.kind === 'demo') details.append(node('p','hint',label('demo')));
      const install = button(label('install'), async () => {
        if (revision !== request || install.disabled || !confirm(label('confirm') + '\n' + current.name)) return;
        install.disabled = select.disabled = true;
        message.textContent = uiLabel('personal.working');
        try {
          const result = await post({action:'install', id:current.id, sha256:current.sha256, confirm:true});
          if (revision !== request) return;
          message.replaceChildren(label(result.action === 'create' ? 'created' : 'reused') + ' · ' +
            label('id') + ' ', node('code','',result.profile_id));
        } catch (error) {
          if (revision === request) message.textContent =
            label(['changed','conflict'].includes(error?.code) ? error.code : 'unavailable');
        } finally {
          install.disabled = select.disabled = false;
        }
      });
      details.append(install);
    };
    select.addEventListener('change', show);
    area.append(node('label','',node('span','',label('select')),select), details);
    show();
  }
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  reset();
})();
