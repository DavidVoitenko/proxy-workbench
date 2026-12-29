// "Three questions, one step" on the page "How it works". The tree itself is in help-tree-data.js. The words of every
// message come from the language packs, so a person finds exactly what the screen says. Nothing is sent or changed here.
(() => {
  const box = $('help-tree');
  if (!box) return;
  const site = 'https://proxyworkbench.com/start/';
  const siteCode = () => {
    const code = lang === 'zh' ? 'zh-CN' : lang;
    return HELP_TREE.words[code] ? code : 'en';
  };
  const own = () => HELP_TREE.words[siteCode()];
  const say = (key, said) => {
    if (key[0] === '#') return own()[key];
    if (key[0] === '@') return own()[key.slice(1)].replace('{said}', () => said ? say(said) : '');
    return t(key[0] === '~' ? 'workspace.unblock.' + key.slice(1) : key).replace(/\{\w+\}/g, '…');
  };
  const make = (tag, className, ...inside) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...inside);
    return node;
  };

  /** The button that opens the right place of the program, and the guide for those who want to read. */
  function ways({tool, at, guide}, anchor = '') {
    const row = make('div', 'button-row'), tile = tool && toolTiles().find(one => one.name === tool);
    const target = at && [...document.querySelectorAll(at)].find(toolPageHere);
    const entry = tile || target && {name: '', target, title: target.textContent.trim(), line: ''};
    if (entry) {
      const button = make('button', 'button light', entry.title);
      button.type = 'button';
      button.onclick = () => openTool(entry);
      row.append(button);
    }
    const link = make('a', 'help-card-link', own().guide);
    const code = siteCode();
    link.href = site + guide + (code === 'en' ? '' : '.' + code) + '.html' + anchor;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    row.append(link);
    return row;
  }
  const step = found => [make('p', '', say(found.do)), ways(found)];
  const question = word => make('p', '', make('b', '', own()[word]));

  /** One answer. What is inside is made when somebody opens it. */
  function fold(title, fill, id = '') {
    const node = make('details', 'faq-item', make('summary', 'faq-question', make('span', 'faq-q-text', title)));
    if (id) node.dataset.help = id;
    node.addEventListener('toggle', () => {
      if (node.open && node.children.length === 1) node.append(make('div', 'faq-answer', ...fill()));
    });
    return node;
  }
  const seen = one => fold(say(one.say, one.said), () => one.net
    ? [question('net'), ...Object.entries(one.net).map(([net, found]) => fold(say(HELP_TREE.nets[net]), () => step(found), one.id + '-' + net))]
    : step(one.step), one.id);

  // Every message: the group says what to do, the list under it holds the words of the screen.
  function groups() {
    const list = HELP_TREE.messages.map(one => ({
      ...one,
      title: say(one.name),
      rows: [...new Set(one.keys.split(' ').map(key => say(key)))].map(text => [text]),
    }));
    list.push({id: 'checks', title: t('alltools.list.title'), tool: 'nothing', guide: 'check-my-list',
      rows: Object.keys(messages.en).map(key => /^workspace\.failure\.\w+\.title$/.test(key) && [t(key), t(key.slice(0, -5) + 'action')]).filter(Boolean)});
    list.push({id: 'window', title: uiLabel('helpErrors.title'), guide: 'it-does-not-work', rows: HELP_TREE.pairs.map(pair => pair.map(say))});
    return list;
  }
  function everything() {
    const field = make('input'), found = make('div', 'faq-accordion'), all = groups();
    field.type = 'search';
    field.maxLength = 200;
    field.autocomplete = 'off';
    field.placeholder = own().see;
    field.setAttribute('aria-label', own().see);
    const show = () => {
      const terms = toolSearchText(field.value).match(/[\p{L}\p{M}\p{N}]+/gu) || [];
      const shown = all.map(one => ({...one, rows: one.rows.filter(row => {
        const text = toolSearchText(row.join(' '));
        return terms.every(term => text.includes(term));
      })})).filter(one => one.rows.length);
      if (!shown.length) {
        found.replaceChildren(make('p', 'hint', t('alltools.none')));
        return;
      }
      found.replaceChildren(...shown.map(one => fold(one.title, () => [ways(one),
        make('ul', '', ...one.rows.map(([title, next]) => make('li', '', ...(next ? [make('b', '', title), make('br'), next] : [title]))))], 'm-' + one.id)));
      if (terms.length) for (const node of [...found.children].slice(0, 3)) node.open = true;
    };
    field.oninput = show;
    show();
    return [make('p', '', own().find), field, found];
  }

  function device(one) {
    // A phone has its own words. They are on the page of the site that this part of the tree leads to.
    if (one.id !== 'computer') return fold(say(one.name), () => one.guides ? [ways({guide: one.guides[0], tool: 'devices'})]
      : [ways({guide: 'it-does-not-work', tool: 'phone'}, '#' + one.id)], one.id);
    return fold(say(one.name), () => [question('see'), ...one.see.filter(answer => !answer.site).map(seen), fold(own().all, everything, 'all')], one.id);
  }
  function draw() {
    const title = make('h2', 'faq-title', own().title);
    title.id = 'help-tree-title';
    box.setAttribute('aria-labelledby', title.id);
    box.replaceChildren(title, question('device'), make('div', 'faq-accordion', ...HELP_TREE.tree.map(device)));
  }
  draw();
  document.addEventListener('pwb:language', draw);
})();
