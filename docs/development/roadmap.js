'use strict';

const sources = {
  fn: ['Все функции', 'program/functions.ru.md'],
  mob: ['Телефон', 'development/phone-roadmap.ru.md'],
  core: ['Основной список', 'development/roadmap.ru.md'],
  extra: ['Дополнения', 'development/roadmap-2.ru.md'],
  vpn: ['VPN и дополнения', 'development/vpn-roadmap.ru.md'],
  tunnel: ['Только VPN', 'development/vpn-roadmap.ru.md'],
  site: ['Сайт и помощь', 'development/site-help.ru.md'],
  idea: ['Планы по версиям', 'development/ideas.ru.md'],
  made: ['Сделанные идеи', 'development/ideas.ru.md'],
};
// The big topics describe the same functions a second time, so they are never added to the count.
const mainLists = ['fn', 'idea', 'made'];
const topics = {
  proxy: 'Личные прокси', check: 'Проверка и отчёты', gateway: 'Шлюз и маршруты',
  vpn: 'VPN и сети', devices: 'Телефоны и устройства', providers: 'Провайдеры и тарифы',
  tools: 'Интеграции и API', safety: 'Защита данных', app: 'Приложение и установка',
};
const states = {
  done: ['Готово', 'Уже есть в программе, можно пользоваться.'],
  now: ['Делаем сейчас', 'Над этими пунктами работаем сейчас.'],
  next: ['Дальше по версиям', 'Стоит в очереди. Версии идут по порядку, дат нет.'],
  later: ['Пока отложено', 'Не отменено. Нужно устройство, аккаунт или люди, которых у нас пока нет. В каждой строке написано, чего она ждёт.'],
};
// Addresses that were shared while the page still had six marks.
const formerStates = {have: 'done', verified: 'done', review: 'done', partial: 'next', open: 'next', deferred: 'later'};
// Guides excluded from the built HTML site live on GitHub.

// The areas of the complete list, in the order of packaging/functions/build.py.
const areas = ['vpn', 'proxy', 'gateway', 'devices', 'app'];
const allItems = [...roadmapItems, ...functionItems.map(([id, area, group, title, now, guide], place) => (
  {id: 'fn-' + id, number: 'Ф' + (place + 1), topic: areas[area], status: 'have', group, title, now, guide}))];
const PORTION = 100;
let limit = PORTION;
const root = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/';
const byId = id => document.getElementById(id);
const source = item => item.id.split('-')[0];

const terms = value => value.toLocaleLowerCase('ru').replaceAll('ё', 'е').trim();
// The order of the next versions: {id of an idea: [its version, its place]}.
const versionOf = new Map(nextVersions.flatMap((step, place) => step.ideas.map((id, n) => [id, [step, place * 1000 + n]])));
const finished = item => ['have', 'verified', 'review'].includes(item.status);
const waiting = item => item.status === 'deferred';
const unfinished = new Set(allItems.filter(item => !finished(item) && !waiting(item)).map(item => item.id));
const currentStep = nextVersions.find(step => step.ideas.some(id => unfinished.has(id)));
const stateOf = item => finished(item) ? 'done' : waiting(item) ? 'later' : versionOf.get(item.id)?.[0] === currentStep ? 'now' : 'next';
const planned = item => versionOf.has(item.id) && !finished(item) && !waiting(item);
// A finished idea is a function or a page by now. It is not counted twice, but it has its own list, and the search finds it.
const made = item => source(item) === 'idea' && finished(item);
const counted = item => source(item) === 'fn' || planned(item) || waiting(item);
const matchesList = (item, key) => !key ? counted(item) : key === 'idea' ? planned(item) || waiting(item) : key === 'made' ? made(item) :
  key === 'tunnel' ? item.id.startsWith('vpn-v') : source(item) === key;
// What waits stands after the versions, and the functions that are ready come last.
const placeOf = item => waiting(item) ? 1e6 : versionOf.get(item.id)?.[1] ?? 1e7;
const versionNamed = name => nextVersions.find(step => step.version === name);
const searchIndex = new Map(allItems.map(item => [
  item.id, terms([item.number, item.title, item.now, item.todo, item.waits, topics[item.topic], item.group, item.guide, item.next ? 'новое в версии ' + item.next : '', versionOf.has(item.id) ? 'версия ' + versionOf.get(item.id)[0].version : ''].join(' ')),
]));
function node(tag, text, cls) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (cls) element.className = cls;
  return element;
}
function link(text, path) {
  const a = node('a', text);
  a.href = root + path;
  return a;
}
function button(text, fn, active) {
  const b = node('button', text);
  b.type = 'button';
  b.addEventListener('click', fn);
  if (active !== undefined) b.setAttribute('aria-pressed', String(active));
  return b;
}
function tag(key) {
  return node('span', states[key][0], 'tag is-' + key);
}
function getSelection() {
  const params = new URLSearchParams(location.search);
  const known = (name, choices) => Object.hasOwn(choices, params.get(name)) ? params.get(name) : '';
  const state = params.get('state');
  // A link to one big topic opens its own list: the topics are not in the main one.
  const linked = params.size ? null : roadmapItems.find(item => '#' + item.id === location.hash);
  return {list: known('list', sources) || (linked && !counted(linked) ? made(linked) ? 'made' : source(linked) : ''), topic: known('topic', topics),
          state: Object.hasOwn(formerStates, state) ? formerStates[state] : known('state', states), version: versionNamed(params.get('version')) ? params.get('version') : '', q: (params.get('q') || '').slice(0, 160)};
}
let current = getSelection();
function urlFor(id = '') {
  const url = new URL(location.href);
  url.search = '';
  for (const [k,v] of Object.entries(current)) if (v) url.searchParams.set(k, v);
  url.hash = id;
  return url.href;
}
async function copyLink(id, trigger) {
  const url = urlFor(id);
  try {
    await navigator.clipboard.writeText(url);
    byId('copied').textContent = 'Ссылка скопирована';
    if (trigger) {
      trigger.textContent = 'Скопировано';
      setTimeout(() => { trigger.textContent = 'Ссылка на пункт'; }, 2000);
    }
  } catch {
    byId('copied').textContent = url;
  }
}
function select(field, key) {
  const next = current[field] === key ? '' : key;
  if (field === 'list') {
    current = {list: next, topic: '', state: current.state, version: '', q: current.q};
  } else if (field === 'version') {
    current = {list: '', topic: '', state: '', version: next, q: ''};
  } else {
    current[field] = next;
  }
  refresh(field === 'q');
}
function reset() {
  current = {list: '', topic: '', state: '', version: '', q: ''};
  refresh();
}
function refresh(typing = false) {
  limit = PORTION;
  const focus = document.activeElement?.dataset.filter;
  history[typing ? 'replaceState' : 'pushState'](null, '', urlFor());
  draw();
  if (focus) {
    const target = document.querySelector('[data-filter="' + focus + '"]');
    target?.focus({preventScroll: true});
    if (target && matchMedia('(max-width: 64rem)').matches) {
      target.scrollIntoView({block: 'nearest', inline: 'nearest'});
    }
  }
}
function choice(field, key, title, size) {
  const b = button(title, () => select(field,key), current[field] === key);
  b.dataset.filter = field + '-' + key;
  b.append(node('b', String(size)));
  return b;
}
function row(item) {
  const code = source(item);
  const state = stateOf(item);
  const el = node('details', '', 'is-' + state);
  el.id = item.id;
  const summary = node('summary');
  const label = node('span');
  const meta = node('span', topics[item.topic] + '  ·  ' + (item.group || item.number), 'meta');
  if (item.next) meta.append(node('span', 'новое в версии ' + item.next, 'next'));
  if (planned(item)) meta.append(node('span', 'версия ' + versionOf.get(item.id)[0].version, 'next'));
  label.append(meta, node('span', item.title, 'title'));
  summary.append(label, tag(state));
  const body = node('div', '', 'detail');
  body.append(node('p', item.now));
  if (item.todo) {
    const subhead = state !== 'done' ? 'Что сделаем' : item.id.startsWith('mob-') ? 'Как помочь' : 'Что ещё проверим';
    body.append(node('h3', subhead), node('p', item.todo));
  }
  if (item.waits) body.append(node('h3', 'Чего ждём'), node('p', item.waits));
  const refs = node('div', '', 'references');
  const page = guidePages[item.guide];
  if (page?.startsWith('!')) refs.append(link('Документ ↗', page.slice(1)));
  else if (page) {
    const guide = node('a', 'Инструкция');
    guide.href = page;
    refs.append(guide);
  }
  if (code !== 'fn') refs.append(link(sources[code][0] + ' · ' + item.number + ' ↗', sources[code][1] + '#feature-' + item.id));
  refs.append(button('Ссылка на пункт', event => copyLink(item.id, event.currentTarget)));
  body.append(refs);
  el.append(summary,body);
  el.open = location.hash === '#' + el.id;
  return el;
}
function draw() {
  byId('copied').textContent = '';
  if (byId('search').value !== current.q) byId('search').value = current.q;
  const step = versionNamed(current.version);
  const list = allItems.filter(x => step ? versionOf.get(x.id)?.[0] === step : matchesList(x, current.list));
  const byVersion = !current.list || current.list === 'idea' || step;
  if (byVersion) list.sort((a, b) => placeOf(a) - placeOf(b));
  const group = list.filter(x => !current.topic || x.topic === current.topic);
  const count = key => group.filter(x => stateOf(x) === key).length;
  byId('scope').textContent = (step && 'Версия ' + step.version) || topics[current.topic] || sources[current.list]?.[0] || 'Всё вместе';
  byId('fraction').textContent = 'Готово ' + count('done') + (count('now') + count('next') ? ', впереди ' + (count('now') + count('next')) : '') + (count('later') ? ', отложено ' + count('later') : '');
  byId('stripe').replaceChildren();
  byId('statuses').replaceChildren();
  for (const key of Object.keys(states)) {
    const total = count(key);
    if (key !== 'done' && !total && current.state !== key) continue;     // A state without a single topic is no button.
    const b = button('', () => select('state',key), current.state === key);
    b.className = 'is-' + key;
    b.dataset.filter = 'state-' + key;
    b.append(node('b', String(total)), tag(key));
    b.disabled = total === 0 && current.state !== key;
    byId('statuses').append(b);
    if (total) {
      const strip = node('i', '', 'is-' + key);
      strip.style.flex = String(total);
      byId('stripe').append(strip);
    }
  }
  byId('meaning').textContent = states[current.state]?.[1] || (current.list === 'made' &&
      'Это уже в программе или на сайте. В общий счёт не входит: функции посчитаны отдельно.') ||
      (mainLists.includes(current.list) || !current.list ? 'Нажмите на число, чтобы увидеть только эти строки.' :
        'Это подробный отчёт по большим темам. Те же функции уже посчитаны в общем списке.');
  const lists = byId('lists');
  lists.replaceChildren(choice('list','','Всё вместе',allItems.filter(counted).length));
  for (const [key,[title]] of Object.entries(sources)) {
    if (!mainLists.includes(key) && key !== current.list) continue;
    lists.append(choice('list',key,title,allItems.filter(x => matchesList(x, key)).length));
  }
  byId('versions').replaceChildren(...nextVersions.map(({version, name, ideas}) => choice('version', version, version + ' · ' + name, ideas.length)));
  const menu = byId('topics');
  menu.replaceChildren(choice('topic','','Все темы',list.length));
  for (const [key,title] of Object.entries(topics)) {
    const total = list.filter(x => x.topic === key).length;
    if (total) menu.append(choice('topic',key,title,total));
  }
  const pool = !current.list && !step && current.q ? group.concat(allItems.filter(x => made(x) && (!current.topic || x.topic === current.topic))) : group;
  const exactId = pool.find(x => terms(x.number) === terms(current.q));
  const words = terms(current.q).split(/\s+/);
  const visible = pool.filter(x => (!current.state || stateOf(x) === current.state) &&
      (exactId ? x === exactId : words.every(word => searchIndex.get(x.id).includes(word))));
  const found = byId('found'), said = byId('found-said'), result = 'Найдено ' + visible.length + ' из ' + pool.length;
  // Said beside the heading: inside of one VoiceOver reads the number that was there before.
  if (found.textContent && found.textContent !== result) {
    said.textContent = result;
    clearTimeout(said.later);
    said.later = setTimeout(() => { said.textContent = ''; }, 10000);
  }
  found.textContent = result;
  byId('clear').disabled = !Object.values(current).some(Boolean);
  byId('filters').replaceChildren();
  for (const [field,title] of [['list',sources[current.list]?.[0]],['topic',topics[current.topic]],['state',states[current.state]?.[0]],['version',step && 'Версия ' + step.version]]) {
    if (title) {
      const remove = button(title + ' ×', () => select(field,''));
      remove.setAttribute('aria-label','Убрать фильтр «' + title + '»');
      byId('filters').append(remove);
    }
  }
  const rows = byId('rows');
  const wanted = visible.findIndex(item => '#' + item.id === location.hash);
  if (wanted >= limit) limit = wanted + 1;
  let last = null;
  const later = {version: 'Пока отложено', name: 'нужны устройства, аккаунты или люди', person: 'Мы ничего не отменили. Как только появится то, чего ждёт строка, продолжим.'};
  const ready = {version: 'Готово', name: 'все функции программы', person: 'Это уже есть, можно пользоваться.'};
  rows.replaceChildren(...visible.slice(0, limit).flatMap(item => {
    const now = byVersion && (step || (waiting(item) ? later : planned(item) ? versionOf.get(item.id)[0] : !current.list && ready));
    if (!now || now === last) return [row(item)];
    last = now;
    const head = node('header', '', 'rm-version');
    head.append(node('h3', now === nextVersions[0] ? now.name + ', ' + now.version : now.version + ' · ' + now.name), node('p', now.person));
    return [head, row(item)];
  }));
  if (visible.length > limit) {
    const more = button('Показать ещё ' + Math.min(PORTION, visible.length - limit), () => {
      const next = limit;
      limit += PORTION;
      draw();
      rows.querySelectorAll('details')[next]?.querySelector('summary').focus({preventScroll: true});
    });
    more.className = 'rm-reset rm-more';
    rows.append(more);
  }
  if (!visible.length) {
    const empty = node('div', '', 'empty');
    empty.append(node('h2','Совпадений нет'),node('p','Попробуйте другое название или снимите фильтры.'),button('Показать всё',reset));
    rows.append(empty);
  }
  const item = byId(location.hash.slice(1));
  if (item?.tagName === 'DETAILS' && item.open) item.scrollIntoView({block:'start'});
}
byId('search').addEventListener('input', event => { current.q = event.target.value; refresh(true); });
byId('clear').addEventListener('click', reset);
byId('copy').addEventListener('click', () => copyLink(''));
window.addEventListener('popstate', () => { current = getSelection(); draw(); });
window.addEventListener('hashchange', () => {
  const item = byId(location.hash.slice(1));
  if (item?.tagName === 'DETAILS') {
    item.open = true;
    item.scrollIntoView({block:'start'});
  }
});
draw();
