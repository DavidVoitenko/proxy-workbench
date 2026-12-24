// "How safe is it?": who sees what with every kind of server, what protects the person, what nobody can promise, and
// what to do afterwards. The Internet page shows it as a panel. Everywhere else [data-safe-open] opens it in a dialog
// over the page, so nobody loses the place. Only words live here: the page asks nothing and sends nothing.
(() => {
  const label = name => uiLabel('unblock.safe.' + name);
  const ways = [['free', 'globe', 'free.never'], ['proxy', 'link', 'free.never'], ['paid', 'key'], ['own', 'cpu'], ['none', 'wifi']];
  const boxes = new Set();
  let dialog = null, place = null, told = false;

  function make(tag, cls = '', text = '') {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  }
  function icon(name) {
    const holder = document.createElement('template');
    holder.innerHTML = pwIcon(name, 22);      // One of our own drawings, chosen by its name.
    return holder.content.firstChild;
  }
  function part(title, ...rows) {
    const section = make('section', 'pw-safe-part');
    section.append(make('h3', '', label(title)), ...rows);
    return section;
  }
  /** One kind of server: its name and three answers. */
  function way(name, sign, never = name + '.never') {
    const card = make('article', 'pw-safe-way'), title = make('h4'), facts = make('dl');
    title.append(icon(sign), make('span', '', label(name)));
    for (const [kind, text] of [['sees', name + '.sees'], ['good', name + '.good'], ['never', never]]) {
      const row = make('div');
      row.dataset.kind = kind;
      row.append(make('dt', '', label(kind)), make('dd', '', label(text)));
      facts.append(row);
    }
    card.append(title, facts);
    return card;
  }
  function shield(name, sign) {
    const row = make('div', 'pw-safe-row'), text = make('div');
    text.append(make('b', '', label(name)), make('p', '', label(name + '.text')));
    row.append(icon(sign), text);
    return row;
  }
  function list(tag, names) {
    const item = make(tag, 'pw-safe-list');
    item.append(...names.map(name => make('li', '', label(name))));
    return item;
  }
  /** A way to another panel of the Internet page. It is offered only where that page works. */
  function go(id, key) {
    if (!$('ob-' + id) || document.querySelector('.nav[data-tab="unblock"][data-unavailable]')) return null;
    const button = make('button', 'pw-safe-go', uiLabel(key));
    button.type = 'button';
    button.dataset.obOpen = id;
    return button;
  }
  /** The whole page about who answers for what: it is on the site, in English and in Russian. */
  function terms() {
    const link = make('a', 'pw-safe-go', label('terms'));
    link.href = `https://davidvoitenko.github.io/proxy-workbench/terms${lang === 'ru' ? '.ru' : ''}.html`;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    return link;
  }
  function fill(box) {
    const more = [go('own', 'unblock.ways.w.own'), go('more-keys', 'unblock.own.link')].filter(Boolean);
    box.replaceChildren(make('p', 'pw-safe-lead', label('lead')),
      part('who', ...ways.map(row => way(...row)), make('p', 'pw-safe-note', label('who.note')), ...more),
      part('protects', shield('lock', 'lock'), shield('forged', 'checkCircle'), shield('plain', 'ban'), shield('two', 'layers'),
        ...[$('ob-guard') && go('guard', 'unblock.shield.title')].filter(Boolean)),
      part('limits', list('ul', ['owner', 'sites', 'copied', 'account', 'files', 'vpn'].map(name => 'limits.' + name))),
      part('after', list('ol', [1, 2, 3, 4, 5].map(step => 'after.' + step)), make('p', 'pw-safe-note', label('after.note'))),
      part('rules', list('ul', ['law', 'fair', 'licence'].map(name => 'rules.' + name)), terms()));
  }
  function show(box) {
    box.classList.add('pw-safe');
    boxes.add(box);
    fill(box);
  }

  function open() {
    if (!dialog) {
      const head = make('div', 'pw-safe-head'), title = make('h2'), close = make('button', 'pw-safe-close'), body = make('div');
      dialog = make('dialog', 'pw-safe-dialog');
      title.id = 'pw-safe-title';
      title.tabIndex = -1;
      title.dataset.i18n = 'workspace.unblock.safe.title';
      close.type = 'button';
      close.append(icon('x'));
      close.addEventListener('click', () => dialog.close());
      dialog.setAttribute('aria-labelledby', title.id);
      dialog.addEventListener('click', event => {
        if (event.target === dialog) return dialog.close();
        const link = event.target.closest('[data-ob-open]');
        if (!link) return;
        dialog.close();
        const target = $('ob-' + link.dataset.obOpen).querySelector('summary');
        document.dispatchEvent(new CustomEvent('pwb:tool', {detail: {tab: 'unblock', target, borrow: true}, cancelable: true}));
        showTab('unblock');
      });
      head.append(title, close);
      dialog.append(head, body);
      document.body.append(dialog);
      place = body;
      name();
    }
    show(place);      // Only now it is known whether the Internet page works here.
    dialog.showModal();
    dialog.scrollTop = 0;
    dialog.querySelector('h2').focus({preventScroll: true});
  }
  function name() {
    if (!dialog) return;
    dialog.querySelector('h2').textContent = label('title');
    dialog.querySelector('.pw-safe-close').setAttribute('aria-label', t('common.close'));
  }
  document.addEventListener('click', event => {
    if (event.target.closest('[data-safe-open]')) open();
  });

  /** Said once after a whole list was copied: where it goes, the checks of this application do not help. */
  globalThis.pwbSafeCopied = () => {
    if (told) return;
    told = true;
    toast(label('copied'));
  };

  document.addEventListener('pwb:language', () => {
    boxes.forEach(fill);
    name();
  });
  if ($('ob-safe-body')) show($('ob-safe-body'));
  // The page with what is protected now, where this version has it.
  const now = $('ob-guard');
  if (now) {
    const link = make('button', 'ob-quiet', label('title'));
    link.type = 'button';
    link.dataset.i18n = 'workspace.unblock.safe.title';
    link.dataset.obOpen = 'safe';
    now.append(link);
  }
})();
