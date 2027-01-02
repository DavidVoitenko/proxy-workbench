// What differs from the usual settings of the page "Internet", and the way back, one by one or together.
// The service (unblock/service/controls/usual.py) names the rows and the ordinary requests that take a choice back or bring it again.
function createUsual(kit) {
  const {el, node, button, act, task, work, notice, copy, list, countryName, part} = kit;
  const label = (key, values) => kit.label('usual.' + key, values);
  const own = part('usual');
  if (!own) return {render() {}};
  const sheet = el('usual');
  let rows = null, asked = false, undo = [];
  document.querySelector('.ob-tiles [data-ob-open="repair"]')?.after(el('usual-tile'));
  el('helps').append(el('help-usual'));
  el('panel-body').append(sheet);

  const countries = codes => list(codes).slice(0, 6).map(countryName).join(', ') + (list(codes).length > 6 ? '…' : '');
  const variant = row => ({mode: row.value, programs: row.value, shield: row.value}[row.name]);
  function name(row) {
    const key = 'row.' + row.name + (variant(row) ? '.' + variant(row) : '');
    return label(key, {count: row.count ?? 0, country: row.name === 'country' ? countryName(row.value) : '', countries: countries(row.countries),
      way: row.name === 'strategy' ? kit.label('strategy.' + row.value) : ''});
  }
  /** Connected, a new setting needs a new start, and the page knows how. Otherwise it is only saved. */
  function request({action, ...fields}) {
    if (action === 'save_options') return act(kit.running() ? 'start' : action, fields);
    return action === 'ads.block' ? task(action, fields) : act(action, fields);
  }
  // Only a look: nothing has changed, so the state need not be read again.
  async function look() {
    const reply = await api('/api/unblock', {action: 'usual'});
    if (reply?.ok !== true) throw kit.fault(reply?.code);
    return list(reply.rows);
  }
  async function read() {
    asked = true;
    rows = await look();
    draw();
  }
  function change(chosen) {
    return work('usual', async () => {
      notice('usual', null);
      for (const row of chosen) await request(row.back);
      undo = chosen;
      await read();
      notice('usual', {key: 'usual.done', tone: 'good', buttons: [['usual.undo', again]]});
    });
  }
  function again() {
    return work('usual', async () => {
      for (const row of undo) await request(row.now);
      undo = [];
      notice('usual', null);
      await read();
    });
  }

  function line(row) {
    const item = node('li'), words = node('div'), actions = node('div', 'ob-usual-acts');
    words.append(node('b', '', name(row)), node('small', '', row.promise ? '' : label('was.' + row.name)));
    if (row.alone) words.append(node('small', 'ob-usual-care', label('care.' + row.name)));
    if (row.back) actions.append(button('usual.back', () => change([row]), 'button light compact'));
    const show = button('usual.show', null, 'ob-quiet ob-usual-show');
    show.dataset.obOpen = row.open;
    actions.append(show);
    for (const press of actions.children) press.setAttribute('aria-label', press.textContent + ': ' + name(row));
    item.append(words, actions);
    return item;
  }
  const together = () => list(rows).filter(row => row.back && !row.alone);
  function draw() {
    const all = list(rows), kept = all.filter(row => row.promise), free = all.filter(row => !row.promise);
    el('usual-lead').textContent = label(all.length ? 'lead' : rows ? 'none' : 'reading');
    el('usual-list').replaceChildren(...free.map(line));
    el('usual-promises').replaceChildren(...kept.map(line));
    el('usual-kept').hidden = !kept.length;
    el('usual-all').hidden = together().length < 2;
    el('usual-copy').hidden = el('usual-stays').hidden = !all.length;
    drawHelp();
  }
  function drawHelp() {
    const count = list(rows).length;
    el('help-usual').hidden = !count;
    el('help-usual-count').textContent = count ? label('count', {count}) : '';
  }

  el('usual-all').onclick = () => change(together());
  el('usual-copy').onclick = () => copy('usual', list(rows).map(row => '– ' + name(row)).join('\n'));
  sheet.addEventListener('toggle', () => {
    if (!sheet.open) return;
    notice('usual', null);
    undo = [];
    work('usual', read);
  });
  return {
    // "Not yet" is the moment when a forgotten setting matters. It is looked up once for every time these words appear.
    render() {
      const trouble = !el('helps').hidden;
      if (!trouble && !sheet.open) asked = false;
      else if (trouble && !asked) { asked = true; look().then(found => { rows = found; drawHelp(); }, () => {}); }
    },
    language() { if (rows) draw(); },
  };
}
