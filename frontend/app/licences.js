// The page "Licences": our own licence, the network component and the parts of others in this very copy. The list comes
// from the package, where the build has written it. Nothing is asked from the network.
(() => {
  const dialog = $('licences');
  if (!dialog) return;
  const words = (key, values) => uiLabel('licences.' + key, values);
  let facts = null, failed = false;

  function render() {
    if (!dialog.open) return;
    $('licences-core').textContent = words('core', {version: facts?.core.version || ''}).replace(/ {2,}/g, ' ');
    $('licences-core-source').hidden = $('licences-source').hidden = $('licences-lists').hidden = !facts;
    $('licences-table').hidden = !facts?.parts?.length;
    $('licences-state').textContent = failed ? words('failed') : !facts ? words('loading') : facts.parts ? '' : words('none');
    $('licences-state').hidden = !$('licences-state').textContent;
    if (!facts) return;
    $('licences-core-source').href = facts.core.source;
    $('licences-source').href = facts.source;
    $('licences-lists').textContent = words('lists', {count: facts.lists.length});
    $('licences-parts').replaceChildren(...(facts.parts || []).map(part => {
      const row = document.createElement('tr');
      const name = document.createElement(/^https:\/\//.test(part.source) ? 'a' : 'span');
      name.textContent = part.name;
      if (name.href !== undefined) Object.assign(name, {href: part.source, target: '_blank', rel: 'noopener noreferrer'});
      row.append(...[name, part.version, part.licence].map(value => {
        const cell = document.createElement('td');
        cell.append(value);
        return cell;
      }));
      return row;
    }));
  }
  async function open() {
    // Another dialog may have the button. It stays behind and is there again after this one.
    if (!dialog.open) dialog.showModal();
    failed = false;
    render();
    $('licences-title').focus({preventScroll: true});
    if (!facts) {
      try { facts = await api('/api/licences'); } catch { failed = true; }
    }
    render();
  }

  // The page about the project has a place for one more quiet line.
  const about = document.querySelector('#gh-about [data-gh-view="home"]');
  if (about) {
    const line = document.createElement('button');
    line.type = 'button';
    line.className = 'gh-problem-link';
    line.dataset.licences = '';
    line.dataset.i18n = 'workspace.licences.title';
    line.textContent = words('title');
    about.append(line);
  }
  document.addEventListener('click', event => {
    if (event.target.closest?.('[data-licences]')) open();
  });
  $('licences-close').onclick = () => dialog.close();
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) dialog.close();
  });
  document.addEventListener('pwb:language', render);
})();
