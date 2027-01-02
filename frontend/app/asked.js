// Host names the program itself contacted since start, grouped by reason.
// Kept in memory only; the service action `asked` merges the child proxy-search file on read without writing.
function createAsked(kit) {
  const {el, node, work, notice, copy, list, part, moment, clockTime} = kit;
  const label = (key, values) => kit.label('asked.' + key, values);
  const own = part('asked');
  if (!own) return {render() {}};
  const sheet = el('asked');
  const ORDER = ['lists', 'updates', 'check', 'address', 'names', 'countries', 'calls', 'tor', 'warp', 'cloud', 'chosen', 'unknown'];
  let data = null;

  document.querySelector('.ob-tiles [data-ob-open="safe"]')?.after(el('asked-tile'));
  $('ob-safe')?.append(el('asked-from-safe'));
  el('panel-body').append(sheet);
  coreNote('www.gstatic.com');

  const routeText = direct => label(direct ? 'direct' : 'vpn');
  const reasonText = reason => label('reason.' + (ORDER.includes(reason) ? reason : 'unknown'));

  function bdi(text, cls = '') {
    const item = node('bdi', cls, text);
    item.dir = 'ltr';
    return item;
  }

  function coreNote(host) {
    const box = el('asked-core-note');
    const template = label('coreNote', {host: '\u0000'});
    const [before, after = ''] = template.split('\u0000');
    box.replaceChildren(before, bdi(host || 'www.gstatic.com'), after);
  }

  function groupRows(rows) {
    const buckets = new Map();
    for (const row of list(rows)) {
      const key = ORDER.includes(row.reason) ? row.reason : 'unknown';
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push(row);
    }
    return ORDER.filter(key => buckets.has(key)).map(key => [key, buckets.get(key)]);
  }

  function renderRow(row) {
    const item = node('li', 'ob-asked-row');
    const host = bdi(String(row.host || ''), 'ob-asked-host');
    const meta = node('div', 'ob-asked-meta');
    const route = node('span', 'ob-asked-route ' + (row.direct ? 'ob-asked-direct' : 'ob-asked-vpn'), routeText(Boolean(row.direct)));
    const count = node('span', 'ob-asked-count', label('count', {count: Number(row.count) || 0}));
    count.dir = 'ltr';
    const timeText = row.last ? clockTime(row.last) : '—';
    const last = node('span', 'ob-asked-time', timeText);
    last.dir = 'ltr';
    meta.append(route, count, last);
    item.append(host, meta);
    return item;
  }

  function draw() {
    if (!data) {
      el('asked-lead').textContent = label('reading');
      el('asked-groups').replaceChildren();
      el('asked-copy').hidden = true;
      el('asked-more').hidden = true;
      coreNote('www.gstatic.com');
      return;
    }
    const since = data.started_at ? moment(data.started_at) : '—';
    el('asked-lead').textContent = label('lead', {time: since});
    const groups = groupRows(data.rows);
    if (!groups.length) {
      el('asked-groups').replaceChildren(node('p', 'hint ob-asked-empty', label('none')));
    } else {
      el('asked-groups').replaceChildren(...groups.map(([reason, rows]) => {
        const section = node('section', 'ob-asked-group');
        section.dataset.reason = reason;
        const heading = node('h3', '', reasonText(reason));
        const items = node('ul', 'ob-asked-list');
        items.append(...rows.map(renderRow));
        section.append(heading, items);
        return section;
      }));
    }
    const more = Number(data.more) || 0;
    el('asked-more').hidden = more <= 0;
    el('asked-more').textContent = more > 0 ? label('more', {count: more}) : '';
    el('asked-copy').hidden = !groups.length;
    el('asked-search-note').hidden = data.search_included !== false;
    coreNote(data.core_check_host || 'www.gstatic.com');
  }

  async function read() {
    const reply = await api('/api/unblock', {action: 'asked'});
    if (reply?.ok !== true) throw kit.fault(reply?.code);
    data = reply;
    draw();
  }

  function copyList() {
    if (!data) return;
    const lines = [label('lead', {time: data.started_at ? moment(data.started_at) : '—'})];
    for (const [reason, rows] of groupRows(data.rows)) {
      lines.push('', reasonText(reason));
      for (const row of rows) {
        const timeText = row.last ? clockTime(row.last) : '—';
        lines.push(`- ${row.host} — ${routeText(Boolean(row.direct))}, ${label('count', {count: Number(row.count) || 0})}, ${timeText}`);
      }
    }
    const more = Number(data.more) || 0;
    if (more > 0) lines.push('', label('more', {count: more}));
    copy('asked', lines.join('\n'));
  }

  el('asked-refresh').onclick = () => {
    notice('asked', null);
    work('asked', read);
  };
  el('asked-copy').onclick = copyList;
  sheet.addEventListener('toggle', () => {
    if (!sheet.open) return;
    notice('asked', null);
    work('asked', read);
  });

  return {
    render() {},
    language() {
      draw();
    },
  };
}
