'use strict';

const sources = {
  mob: ['Телефон', 'development/phone-roadmap.ru.md'],
  core: ['Основной список', 'development/roadmap.ru.md'],
  extra: ['Дополнения', 'development/roadmap-2.ru.md'],
  vpn: ['VPN и дополнения', 'development/vpn-roadmap.ru.md'],
  tunnel: ['Только VPN', 'development/vpn-roadmap.ru.md'],
  site: ['Сайт и помощь', 'development/site-help.ru.md'],
  idea: ['Идеи', 'development/ideas.ru.md'],
};
const topics = {
  proxy: 'Личные прокси', check: 'Проверка и отчёты', gateway: 'Шлюз и маршруты',
  vpn: 'VPN и сети', devices: 'Телефоны и устройства', providers: 'Провайдеры и тарифы',
  tools: 'Интеграции и API', safety: 'Защита данных', app: 'Приложение и установка',
};
const states = {
  verified: ['Проверено', 'Действие выполнено от начала до конца в указанной среде. Ограничения стенда указаны в описании.'],
  review: ['Сделано', 'Функция готова и входит в программу. Отметка «Проверено» появится после проверки на подходящем устройстве, системе или сервисе.'],
  partial: ['Начато', 'Часть функции работает. В каждом пункте указано, что ещё нужно доработать.'],
  open: ['Не начато', 'Реализация пока не началась. Дата выпуска не назначена.'],
  deferred: ['Отложено', 'Для этих предложений нужен отдельный этап или внешние ресурсы. Сроков пока нет.'],
  limited: ['Вне планов', 'Исходный запрос выходит за рамки продукта. В описании указано, что поддерживается сейчас.'],
};
// Guides excluded from the built HTML site live on GitHub.
const excludedGuides = {
  'acceptance-100.ru.md': 'development/acceptance-100.ru.md',
  'accessibility.md': 'program/accessibility.md',
  'ci-checks.md': 'development/ci-checks.md',
  'code-layout.ru.md': 'development/code-layout.ru.md',
  'dns-lab.md': 'vpn/dns-lab.md',
  'local-explanation.md': 'development/local-explanation.md',
  'network-lab.md': 'development/network-lab.md',
  'oci-cache.md': 'development/oci-cache.md',
  'retention-year.md': 'development/retention-year.md',
  'update-preflight.md': 'development/update-preflight.md',
  'vpn-foundation.md': 'development/vpn-foundation.md',
  'vpn-helper.md': 'development/vpn-helper.md',
  'vpn-linux-tun.md': 'development/vpn-linux-tun.md',
};

const root = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/';
const byId = id => document.getElementById(id);
const source = item => item.id.split('-')[0];
const matchesList = (item,key) => key === 'tunnel' ? item.id.startsWith('vpn-v') : source(item) === key;
const terms = value => value.toLocaleLowerCase('ru').replaceAll('ё', 'е').trim();
const searchIndex = new Map(roadmapItems.map(item => [
  item.id, terms([item.number, item.title, item.now, item.todo, topics[item.topic], item.guide, item.next ? 'новое в версии ' + item.next : ''].join(' ')),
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
  return node('span', states[key][0], 'tag ' + key);
}
function getSelection() {
  const params = new URLSearchParams(location.search);
  const known = (name, choices) => Object.hasOwn(choices, params.get(name)) ? params.get(name) : '';
  return {list: known('list', sources), topic: known('topic', topics),
          state: known('state', states), q: (params.get('q') || '').slice(0, 160)};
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
    current = {list: next, topic: '', state: current.state, q: current.q};
  } else {
    current[field] = next;
  }
  refresh(field === 'q');
}
function reset() {
  current = {list: '', topic: '', state: '', q: ''};
  refresh();
}
function refresh(typing = false) {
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
  const el = node('details', '', item.status);
  el.id = item.id;
  const summary = node('summary');
  const label = node('span');
  const meta = node('span', topics[item.topic] + '  ·  ' + item.number, 'meta');
  if (item.next) meta.append(node('span', 'новое в версии ' + item.next, 'next'));
  label.append(meta, node('span', item.title, 'title'));
  summary.append(label, tag(item.status));
  const body = node('div', '', 'detail');
  body.append(node('p', item.now));
  if (item.todo) {
    const subhead = item.status === 'review' ? item.id.startsWith('mob-') ? 'Как помочь' : 'Что осталось проверить' : 'Что осталось сделать';
    body.append(node('h3', subhead), node('p', item.todo));
  }
  const refs = node('div', '', 'references');
  if (item.guide) {
    if (Object.hasOwn(excludedGuides, item.guide)) {
      refs.append(link('Документ ↗', excludedGuides[item.guide]));
    } else {
      // On the site only the guides of docs/start keep their folder.
      const early = /^(ai-services|allowed-sites-only|check-connection|choose-country|extension|find-free-proxies|own-proxy|phone-android|phone-iphone|site-does-not-open|tv-console-router|without-internet)\./;
      const guide = node('a', 'Инструкция');
      guide.href = (early.test(item.guide) ? 'start/' : '') + item.guide.replace(/\.md$/, '.html');
      refs.append(guide);
    }
  }
  refs.append(link(sources[code][0] + ' · ' + item.number + ' ↗', sources[code][1] + '#feature-' + item.id),
              button('Ссылка на пункт', event => copyLink(item.id, event.currentTarget)));
  body.append(refs);
  el.append(summary,body);
  el.open = location.hash === '#' + el.id;
  return el;
}
function draw() {
  byId('copied').textContent = '';
  if (byId('search').value !== current.q) byId('search').value = current.q;
  const list = roadmapItems.filter(x => !current.list || matchesList(x, current.list));
  const group = list.filter(x => !current.topic || x.topic === current.topic);
  const count = key => group.filter(x => x.status === key).length;
  byId('scope').textContent = topics[current.topic] || sources[current.list]?.[0] || 'Все возможности';
  byId('fraction').textContent = 'Проверено ' + count('verified') + ' из ' + group.length;
  byId('stripe').replaceChildren();
  byId('statuses').replaceChildren();
  for (const key of Object.keys(states)) {
    const total = count(key);
    const b = button('', () => select('state',key), current.state === key);
    b.className = key;
    b.dataset.filter = 'state-' + key;
    b.append(node('b', String(total)), tag(key));
    b.disabled = total === 0 && current.state !== key;
    byId('statuses').append(b);
    if (total) {
      const strip = node('i', '', key);
      strip.style.flex = String(total);
      byId('stripe').append(strip);
    }
  }
  const built = count('verified') + count('review');
  byId('meaning').textContent = states[current.state]?.[1] ||
      'Готово ' + built + ' из ' + group.length + ': сделанные темы вместе с проверенными.';
  const lists = byId('lists');
  lists.replaceChildren(choice('list','','Все списки',roadmapItems.length));
  for (const [key,[title]] of Object.entries(sources)) {
    lists.append(choice('list',key,title,roadmapItems.filter(x => matchesList(x, key)).length));
  }
  const menu = byId('topics');
  menu.replaceChildren(choice('topic','','Все темы',list.length));
  for (const [key,title] of Object.entries(topics)) {
    const total = list.filter(x => x.topic === key).length;
    if (total) menu.append(choice('topic',key,title,total));
  }
  const exactId = group.find(x => terms(x.number) === terms(current.q));
  const words = terms(current.q).split(/\s+/);
  const visible = group.filter(x => (!current.state || x.status === current.state) &&
      (exactId ? x === exactId : words.every(word => searchIndex.get(x.id).includes(word))));
  byId('found').textContent = 'Найдено ' + visible.length + ' из ' + group.length;
  byId('clear').disabled = !Object.values(current).some(Boolean);
  byId('filters').replaceChildren();
  for (const [field,title] of [['list',sources[current.list]?.[0]],['topic',topics[current.topic]],['state',states[current.state]?.[0]]]) {
    if (title) {
      const remove = button(title + ' ×', () => select(field,''));
      remove.setAttribute('aria-label','Убрать фильтр «' + title + '»');
      byId('filters').append(remove);
    }
  }
  const rows = byId('rows');
  rows.replaceChildren(...visible.map(row));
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
