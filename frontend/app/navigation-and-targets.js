function showTab(name) {
  const fromKeyboard = document.activeElement?.matches?.(':focus-visible');
  // Record the departure before switching pages so the browser can restore scroll.
  if (tabFromLocation() !== name) history.pushState(null, '', '#' + name);
  else if (window.location.hash !== '#' + name) history.replaceState(null, '', '#' + name);
  renderTab(name);
  if (fromKeyboard) {
    const title = $('page-' + name)?.querySelector('h1');
    if (title) {
      title.tabIndex = -1;
      title.focus({preventScroll: true});
    }
  }
  window.scrollTo({top: 0, behavior: 'instant'});
}

function tabFromLocation() {
  const name = window.location.hash.slice(1);
  return Array.from(document.querySelectorAll('.nav')).some(node => node.dataset.tab === name && !('unavailable' in node.dataset)) ? name : savedStartTab() || 'scan';
}

function restoreTabFromLocation() {
  const name = tabFromLocation();
  if (name !== currentTab) renderTab(name);
}

function renderTab(name) {
  if (name !== currentTab) {
    document.querySelectorAll('dialog[open]').forEach(dialog => dialog.close());
  }
  currentTab = name;
  document.querySelectorAll('.page').forEach(node => {
    node.classList.toggle('active', node.id === 'page-' + name);
  });
  document.querySelectorAll('.nav').forEach(node => {
    const active = node.dataset.tab === name;
    node.classList.toggle('active', active);
    if (active) node.setAttribute('aria-current', 'page');
    else node.removeAttribute('aria-current');
  });
  const activePage = document.getElementById('page-' + name);
  if (activePage) {
    activePage.classList.remove('panel-enter');
    void activePage.offsetWidth;
    activePage.classList.add('panel-enter');
  }
  const label = $('page-label');
  if (label) label.textContent = t('nav.' + name) || name;
  if (name === 'results') loadResults();
  if (name === 'sources' && typeof reloadCatalog === 'function') reloadCatalog();
  if (name === 'pools') {
    if (typeof loadPools === 'function') loadPools();
    if (typeof loadSchedules === 'function') loadSchedules();
    if (typeof loadJobs === 'function') loadJobs();
    if (typeof loadGatewayOptions === 'function') loadGatewayOptions();
  }
  if (name === 'help') {
    if (typeof loadDiagnostics === 'function') loadDiagnostics();
    if (typeof loadDesktop === 'function') loadDesktop();
    if ($('restore-backup')) loadBackups();
  }
  if (name === 'keys' && typeof loadKeys === 'function') loadKeys();
  document.dispatchEvent?.(new Event('pwb:tab'));
}

function toolSearchText(value) {
  return value.normalize('NFKD').toLocaleLowerCase(lang).replace(/\p{M}/gu, '');
}

function toolSearchScore(entry, terms) {
  const heading = toolSearchText(entry.title);
  const labels = toolSearchText([entry.title, entry.page, ...entry.aliases].join(' '));
  const matches = term => {
    // Match common Cyrillic case endings when section and button labels differ.
    const stem = term.replace(/^([а-я]{4,}?)(?:ая|яя|ую|юю|ый|ие|ые|ой|ей|[аяиюыо])$/u, '$1');
    return labels.includes(term) || labels.includes(stem);
  };
  if (!terms.every(matches)) return 0;
  if (heading === terms.join(' ')) return 4;
  // A whole word is worth more than its beginning, and that more than letters inside another word.
  const words = labels.split(/[^\p{L}\p{N}]+/u);
  const near = terms.every(term => words.includes(term)) ? .6 : terms.every(term => words.some(word => word.startsWith(term))) ? .3 : 0;
  if (terms.every(term => heading.includes(term))) return 3 + near;
  // Letters in the middle of another word are no reason to put a whole page first.
  return (entry.overview && near ? 2 : 1) + near;
}

function findToolDestinations() {
  const entries = toolTiles();
  const guide = $('start-guide');
  if (document.documentElement.dataset.shellLayout === 'simple') {
    for (const target of guide.querySelectorAll('a, [data-guide]:not([data-guide="hide"])')) {
      entries.push({title: target.textContent, page: guide.getAttribute('aria-label'),
        aliases: [], overview: true, target, guide: true});
    }
  }
  // Not a page of its own: it opens over any of them, see github.js and whats-new.js.
  entries.push({title: uiLabel('github.about'), page: 'GitHub', overview: true, open: () => aboutProject.open(),
    aliases: ['github.star', 'github.tell', 'github.ideas', 'github.words', 'github.lists', 'github.news', 'issue.title'].map(key => uiLabel(key))});
  if (typeof whatsNew !== 'undefined' && $('wn-dialog')) {
    entries.push({title: t('whatsNew.door'), page: uiLabel('github.about'), overview: true, open: () => whatsNew.open(),
      aliases: [t('whatsNew.doorText'), t('whatsNew.allChanges')]});
  }
  const openControl = (control, narrow) => {
    const pick = narrow && $(narrow)?.checkVisibility?.() ? $(narrow) : $(control);
    if (!pick) return;
    pick.focus({preventScroll: true});
    pick.click();
  };
  if ($('lang-toggle')) {
    entries.push({title: t('shell.langLabel'), page: t('shell.settings'), overview: true,
      open: () => openControl('lang-toggle', 'shell-gear'),
      aliases: [t('lang.currentName')]});
  }
  if ($('theme-toggle')) {
    entries.push({title: t('shell.themeLabel'), page: t('shell.settings'), overview: true,
      open: () => openControl('theme-toggle', 'shell-gear'),
      aliases: [t('shell.themeDark'), t('shell.themeLight')]});
  }
  const unblockAvailable = Boolean(document.querySelector('.nav[data-tab="unblock"]:not([data-unavailable])'));
  if (unblockAvailable) {
    const unblockPage = t('shell.unblock');
    const openSheet = (sheetId, focusId = '') => {
      const section = $(sheetId);
      const target = section ? (section.querySelector(':scope > summary') || section) : $('page-unblock');
      document.dispatchEvent(new CustomEvent('pwb:tool', {detail: {tab: 'unblock', target, borrow: true}, cancelable: true}));
      if (currentTab !== 'unblock') showTab('unblock');
      if (focusId) setTimeout(() => {
        const box = $(focusId);
        if (!box) return;
        if (!box.matches('summary, button, input, select, textarea, a[href], [tabindex]')) box.tabIndex = -1;
        box.focus({preventScroll: true});
        box.scrollIntoView({block: 'center', behavior: 'instant'});
      }, 250);
    };
    if ($('ob-asked')) {
      entries.push({title: t('workspace.unblock.asked.title'), page: unblockPage, overview: true,
        open: () => openSheet('ob-asked'),
        aliases: [t('workspace.unblock.asked.lead'), t('workspace.unblock.asked.reason.lists'),
          t('workspace.unblock.asked.reason.updates'), t('workspace.unblock.asked.reason.check'),
          t('workspace.unblock.asked.reason.address'), t('workspace.unblock.asked.reason.names'),
          t('workspace.unblock.asked.reason.calls')]});
    }
    if ($('ob-usual')) {
      entries.push({title: t('workspace.unblock.usual.title'), page: unblockPage, overview: true,
        open: () => openSheet('ob-usual'),
        aliases: [t('workspace.unblock.usual.lead'), t('workspace.unblock.usual.all')]});
    }
    if ($('ob-trial-call-card') && $('ob-check')) {
      entries.push({title: t('purpose.trial.title'), page: unblockPage, overview: true,
        open: () => openSheet('ob-check', 'ob-trial-call-card'),
        aliases: [t('purpose.calls'), t('purpose.apps.title'), t('purpose.trial.hint'), 'Telegram', 'WhatsApp', 'Discord', 'Zoom']});
    }
  }
  for (const nav of document.querySelectorAll('.nav[data-tab]:not([data-unavailable])')) {
    const tab = nav.dataset.tab;
    const page = nav.querySelector('[data-i18n]')?.textContent || t('nav.' + tab);
    for (const target of $('page-' + tab).querySelectorAll('h1, h2, h3, summary, [data-tool-destination]')) {
      const hidden = target.closest('[hidden], .hidden, [data-tool-exclude]');
      if (hidden && !hidden.hasAttribute('data-mode-hidden')) continue;
      const key = target.dataset.i18n || target.dataset.i18nAriaLabel || target.querySelector('[data-i18n]')?.dataset.i18n;
      if (!key) continue;
      // A tile leads here already. The place does not stand in the results once more under its other name, and both names find it.
      const same = entries.filter(entry => entry.name && entry.target === target);
      if (same.length) {
        for (const entry of same) entry.aliases.push(t(key));
        continue;
      }
      const aliases = (target.dataset.toolAliases || '').split(/\s+/).filter(Boolean).map(key => t(key));
      entries.push({tab, page, title: t(key), target, aliases, overview: target.matches('h1')});
    }
  }
  return entries;
}

// The guide and the finder can both lead into a folded section or the filter sheet.
function revealToolTarget(target) {
  for (let details = target.closest('details'); details; details = details.parentElement.closest('details')) {
    details.open = true;
  }
  const sheet = target.closest('.shell-sheet');
  if (sheet && !sheet.open) sheet.showModal();
}

function setupToolFinder() {
  const dialog = $('tool-finder');
  const opener = $('open-tool-finder');
  const close = $('close-tool-finder');
  const query = $('tool-finder-query');
  const results = $('tool-finder-results');
  const empty = $('tool-finder-empty');
  let entries = [];
  let returnFocus;

  function openDestination(entry) {
    if (entry.open) {
      returnFocus = null;
      dialog.close();
      opener.focus({preventScroll: true});
      return entry.open();
    }
    if (entry.name) {
      returnFocus = null;
      dialog.close();
      openTool(entry);
      return;
    }
    if (entry.guide) {
      returnFocus = null;
      dialog.close();
      entry.target.click();
      const jump = $('start-guide').querySelector('[data-guide="jump"]');
      if (jump) {
        if (currentTab === 'unblock') showTab('scan');
        $('start-guide').querySelector('[data-guide="jump"]').focus();
      } else if (entry.target.dataset.guide === 'resume') open(opener);
      else opener.focus();
      return;
    }
    if (!document.dispatchEvent(new CustomEvent('pwb:tool', {detail: entry, cancelable: true}))) return;
    returnFocus = null;
    dialog.close();
    showTab(entry.tab);
    revealToolTarget(entry.target);
    if (!entry.target.matches('summary, button, select, [tabindex]')) entry.target.tabIndex = -1;
    entry.target.focus({preventScroll: true});
    entry.target.scrollIntoView({block: 'center', behavior: 'instant'});
  }

  function renderMatches() {
    const matches = query.value.trim() ? matchTools(entries, query.value).entries : entries.filter(entry => entry.overview);
    results.replaceChildren(...matches.map(entry => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'lang-menu-item';
      const title = document.createElement('span');
      title.textContent = entry.title;
      button.append(title);
      if (entry.page !== entry.title) {
        const page = document.createElement('small');
        page.className = 'lang-menu-code';
        page.textContent = entry.page;
        button.append(page);
      }
      button.onclick = () => openDestination(entry);
      return button;
    }));
    empty.hidden = matches.length > 0;
    results.scrollTop = 0;
  }

  function open(from) {
    if (!$('first-run').hidden || dialog.open || document.querySelector('dialog[open]')) return;
    returnFocus = from;
    entries = findToolDestinations();
    query.value = '';
    renderMatches();
    dialog.showModal();
    query.focus();
    // Some tools are there only where the system can do it. The first answer comes while the person is typing.
    if (!toolFactsAsked && document.querySelector('.nav[data-tab="unblock"]:not([data-unavailable])')) askToolFacts().then(() => {
      if (!dialog.open) return;
      entries = findToolDestinations();
      if (!results.contains(document.activeElement)) renderMatches();
    });
  }

  opener.onclick = () => open(opener);
  close.onclick = () => dialog.close();
  dialog.addEventListener('close', () => {
    if (returnFocus?.isConnected) returnFocus.focus({preventScroll: true});
    returnFocus = null;
  });
  query.addEventListener('input', renderMatches);
  dialog.addEventListener('keydown', event => {
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === 'Tab') {
      const last = results.lastElementChild || query;
      if (event.target === (event.shiftKey ? close : last)) {
        event.preventDefault();
        (event.shiftKey ? last : close).focus();
      }
      return;
    }
    if (event.shiftKey) return;
    if (event.target === query && event.key === 'Enter' && results.firstElementChild) {
      event.preventDefault();
      results.firstElementChild.click();
    }
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    let next;
    if (event.target === query) {
      next = event.key === 'ArrowDown' ? results.firstElementChild : results.lastElementChild;
    } else if (event.target.parentElement === results) {
      next = (event.key === 'ArrowDown' ? event.target.nextElementSibling : event.target.previousElementSibling) || query;
    }
    if (next) {
      event.preventDefault();
      next.focus();
    }
  });
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey || !(event.ctrlKey || event.metaKey)) return;
    if (event.code !== 'KeyK' && event.key.toLowerCase() !== 'k') return;
    if (document.querySelector('dialog[open]:not(#tool-finder)')) return;
    event.preventDefault();
    open(document.activeElement);
  });
}

window.addEventListener('popstate', restoreTabFromLocation);
window.addEventListener('hashchange', restoreTabFromLocation);

document.querySelectorAll('[data-tab]').forEach(node => node.onclick = () => showTab(node.dataset.tab));
document.querySelectorAll('[data-go]').forEach(node => {
  const activate = () => showTab(node.dataset.go);
  node.onclick = activate;
  if (node.getAttribute('role') === 'button') {
    node.onkeydown = event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        activate();
      }
    };
  }
});

// Final URLs only: redirects are not followed. Each check proves the service answers through the proxy.
const TARGET_PRESETS = [
  {name:'Google', url:'https://www.google.com/generate_204', statuses:[204]},
  {name:'YouTube', url:'https://www.youtube.com/generate_204', statuses:[204]},
  {name:'Telegram', url:'https://telegram.org/', statuses:[200], contains:'Telegram'},
  {name:'Discord', url:'https://discord.com/api/v10/gateway', statuses:[200], contains:'gateway.discord.gg'},
  {name:'Instagram', url:'https://www.instagram.com/', statuses:[200], contains:'Instagram'},
  {name:'OpenAI API', url:'https://api.openai.com/v1/models', statuses:[401], contains:'invalid_request_error'},
  {name:'GitHub', url:'https://github.com/', statuses:[200], contains:'GitHub'},
  {name:'Wikipedia', url:'https://www.wikipedia.org/', statuses:[200], contains:'Wikipedia'},
  {name:'Cloudflare', url:'https://www.cloudflare.com/cdn-cgi/trace', statuses:[200], contains:'ip='}
];

function fillPresets() {
  const select = $('target-preset');
  if (select) fillTargetPresetSelect(select);

  const chipsContainer = $('quick-services-chips');
  if (chipsContainer) fillTargetPresetChips(chipsContainer);
}
fillPresets();

// ============================================================================
// Countries Database & Smart Country Combobox
// ============================================================================

const COUNTRIES_LIST = [
  {code: 'US', nameEn: 'United States', nameRu: 'США', popular: true, region: 'na'},
  {code: 'DE', nameEn: 'Germany', nameRu: 'Германия', popular: true, region: 'eu'},
  {code: 'NL', nameEn: 'Netherlands', nameRu: 'Нидерланды', popular: true, region: 'eu'},
  {code: 'GB', nameEn: 'United Kingdom', nameRu: 'Великобритания', popular: true, region: 'eu'},
  {code: 'FR', nameEn: 'France', nameRu: 'Франция', popular: true, region: 'eu'},
  {code: 'RU', nameEn: 'Russia', nameRu: 'Россия', popular: true, region: 'cis'},
  {code: 'PL', nameEn: 'Poland', nameRu: 'Польша', popular: true, region: 'eu'},
  {code: 'UA', nameEn: 'Ukraine', nameRu: 'Украина', popular: true, region: 'cis'},
  {code: 'KZ', nameEn: 'Kazakhstan', nameRu: 'Казахстан', popular: true, region: 'cis'},
  {code: 'JP', nameEn: 'Japan', nameRu: 'Япония', popular: true, region: 'asia'},
  {code: 'SG', nameEn: 'Singapore', nameRu: 'Сингапур', popular: true, region: 'asia'},
  {code: 'CA', nameEn: 'Canada', nameRu: 'Канада', popular: true, region: 'na'},
  {code: 'CH', nameEn: 'Switzerland', nameRu: 'Швейцария', popular: true, region: 'eu'},
  {code: 'SE', nameEn: 'Sweden', nameRu: 'Швеция', popular: true, region: 'eu'},
  {code: 'FI', nameEn: 'Finland', nameRu: 'Финляндия', popular: true, region: 'eu'},
  {code: 'NO', nameEn: 'Norway', nameRu: 'Норвегия', popular: true, region: 'eu'},
  {code: 'IT', nameEn: 'Italy', nameRu: 'Италия', popular: true, region: 'eu'},
  {code: 'ES', nameEn: 'Spain', nameRu: 'Испания', popular: true, region: 'eu'},
  {code: 'TR', nameEn: 'Turkey', nameRu: 'Турция', popular: true, region: 'asia'},
  {code: 'KR', nameEn: 'South Korea', nameRu: 'Южная Корея', popular: true, region: 'asia'},
  {code: 'HK', nameEn: 'Hong Kong', nameRu: 'Гонконг', popular: true, region: 'asia'},
  {code: 'TW', nameEn: 'Taiwan', nameRu: 'Тайвань', popular: false, region: 'asia'},
  {code: 'IN', nameEn: 'India', nameRu: 'Индия', popular: true, region: 'asia'},
  {code: 'BR', nameEn: 'Brazil', nameRu: 'Бразилия', popular: true, region: 'sa'},
  {code: 'AU', nameEn: 'Australia', nameRu: 'Австралия', popular: false, region: 'other'},
  {code: 'AT', nameEn: 'Austria', nameRu: 'Австрия', popular: false, region: 'eu'},
  {code: 'BE', nameEn: 'Belgium', nameRu: 'Бельгия', popular: false, region: 'eu'},
  {code: 'CZ', nameEn: 'Czech Republic', nameRu: 'Чехия', popular: false, region: 'eu'},
  {code: 'RO', nameEn: 'Romania', nameRu: 'Румыния', popular: false, region: 'eu'},
  {code: 'BG', nameEn: 'Bulgaria', nameRu: 'Болгария', popular: false, region: 'eu'},
  {code: 'DK', nameEn: 'Denmark', nameRu: 'Дания', popular: false, region: 'eu'},
  {code: 'IE', nameEn: 'Ireland', nameRu: 'Ирландия', popular: false, region: 'eu'},
  {code: 'PT', nameEn: 'Portugal', nameRu: 'Португалия', popular: false, region: 'eu'},
  {code: 'GR', nameEn: 'Greece', nameRu: 'Греция', popular: false, region: 'eu'},
  {code: 'HU', nameEn: 'Hungary', nameRu: 'Венгрия', popular: false, region: 'eu'},
  {code: 'SK', nameEn: 'Slovakia', nameRu: 'Словакия', popular: false, region: 'eu'},
  {code: 'EE', nameEn: 'Estonia', nameRu: 'Эстония', popular: false, region: 'eu'},
  {code: 'LV', nameEn: 'Latvia', nameRu: 'Латвия', popular: false, region: 'eu'},
  {code: 'LT', nameEn: 'Lithuania', nameRu: 'Литва', popular: false, region: 'eu'},
  {code: 'CY', nameEn: 'Cyprus', nameRu: 'Кипр', popular: false, region: 'eu'},
  {code: 'IL', nameEn: 'Israel', nameRu: 'Израиль', popular: false, region: 'asia'},
  {code: 'AE', nameEn: 'United Arab Emirates', nameRu: 'ОАЭ', popular: false, region: 'asia'},
  {code: 'TH', nameEn: 'Thailand', nameRu: 'Таиланд', popular: false, region: 'asia'},
  {code: 'VN', nameEn: 'Vietnam', nameRu: 'Вьетнам', popular: false, region: 'asia'},
  {code: 'ID', nameEn: 'Indonesia', nameRu: 'Индонезия', popular: false, region: 'asia'},
  {code: 'MY', nameEn: 'Malaysia', nameRu: 'Малайзия', popular: false, region: 'asia'},
  {code: 'CN', nameEn: 'China', nameRu: 'Китай', popular: false, region: 'asia'},
  {code: 'AR', nameEn: 'Argentina', nameRu: 'Аргентина', popular: false, region: 'sa'},
  {code: 'MX', nameEn: 'Mexico', nameRu: 'Мексика', popular: false, region: 'na'},
  {code: 'CL', nameEn: 'Chile', nameRu: 'Чили', popular: false, region: 'sa'},
  {code: 'CO', nameEn: 'Colombia', nameRu: 'Колумбия', popular: false, region: 'sa'},
  {code: 'ZA', nameEn: 'South Africa', nameRu: 'ЮАР', popular: false, region: 'other'},
  {code: 'EG', nameEn: 'Egypt', nameRu: 'Египет', popular: false, region: 'other'},
  {code: 'BY', nameEn: 'Belarus', nameRu: 'Беларусь', popular: false, region: 'cis'},
  {code: 'GE', nameEn: 'Georgia', nameRu: 'Грузия', popular: false, region: 'cis'},
  {code: 'AM', nameEn: 'Armenia', nameRu: 'Армения', popular: false, region: 'cis'},
  {code: 'AZ', nameEn: 'Azerbaijan', nameRu: 'Азербайджан', popular: false, region: 'cis'},
  {code: 'UZ', nameEn: 'Uzbekistan', nameRu: 'Узбекистан', popular: false, region: 'cis'},
  {code: 'MD', nameEn: 'Moldova', nameRu: 'Молдова', popular: false, region: 'cis'},
  {code: 'RS', nameEn: 'Serbia', nameRu: 'Сербия', popular: false, region: 'eu'},
  {code: 'HR', nameEn: 'Croatia', nameRu: 'Хорватия', popular: false, region: 'eu'},
  {code: 'IS', nameEn: 'Iceland', nameRu: 'Исландия', popular: false, region: 'eu'},
  {code: 'LU', nameEn: 'Luxembourg', nameRu: 'Люксембург', popular: false, region: 'eu'},
  {code: 'NZ', nameEn: 'New Zealand', nameRu: 'Новая Зеландия', popular: false, region: 'other'}
];

// Every other country, so that none has to be typed as two letters. The browser knows their names in each language.
const ENGLISH_NAMES = new Intl.DisplayNames(['en'], {type: 'region'}), RUSSIAN_NAMES = new Intl.DisplayNames(['ru'], {type: 'region'});
for (const code of ('AD AE AF AG AI AL AM AO AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BW BY BZ CA CD CF CG CH CI CK CL CM CN CO CR CU CV CW CY CZ ' +
  'DE DJ DK DM DO DZ EC EE EG ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GT GU GW GY HK HN HR HT HU ID IE IL IM IN IQ IR IS IT JE JM JO JP ' +
  'KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ ' +
  'OM PA PE PF PG PH PK PL PM PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TG TH TJ TL TM TN TO TR TT TV TW TZ ' +
  'UA UG US UY UZ VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW').split(' ')) {
  if (!COUNTRIES_LIST.some(c => c.code === code)) COUNTRIES_LIST.push({code, nameEn: ENGLISH_NAMES.of(code), nameRu: RUSSIAN_NAMES.of(code), popular: false, region: 'other'});
}

const COUNTRIES_BY_CODE = new Map(COUNTRIES_LIST.map(c => [c.code, c]));

/** The words by which a country is found: its name on this page, the English and the Russian one, and the code. */
const countryWords = c => [getCountryName(c.code), c.nameEn, c.nameRu, c.code].map(name => name.toLowerCase());
function findCountry(query) {
  const q = query.trim().toLowerCase();
  return COUNTRIES_LIST.find(c => countryWords(c).includes(q)) || COUNTRIES_LIST.find(c => countryWords(c).some(name => name.startsWith(q))) ||
    COUNTRIES_LIST.find(c => countryWords(c).some(name => name.includes(q)));
}

function getCountryName(code) {
  const upper = String(code || '').toUpperCase();
  try { return new Intl.DisplayNames([lang], {type: 'region'}).of(upper); } catch {}
  const item = COUNTRIES_BY_CODE.get(upper);
  return item ? (lang === 'ru' ? item.nameRu : item.nameEn) : upper;
}

function countryOption(c, isSelected) {
  const row = document.createElement('div');
  row.className = `country-item ${isSelected ? 'selected' : ''}`;
  const flag = getCountryFlag(c.code);
  const name = getCountryName(c.code);
  const secondaryName = lang === 'en' ? '' : c.nameEn;
  row.innerHTML = `
      <div class="country-checkbox ${isSelected ? 'checked' : ''}">
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
      </div>
      <span class="country-flag">${flag}</span>
      <div class="country-info">
        <span class="country-name">${esc(name)}</span>
        ${secondaryName && secondaryName !== name ? `<span class="country-secondary">${esc(secondaryName)}</span>` : ''}
      </div>
      <span class="country-code-pill">${c.code}</span>
    `;

  row.setAttribute('role', 'option');
  row.setAttribute('aria-selected', String(isSelected));
  row.tabIndex = -1;
  return row;
}

let countriesComboboxInstance = null;
let resultCountryComboboxInstance = null;

function setupCountryComboboxes() {
  const c1 = $('countries-combobox-wrap') || $('countries-combobox');
  if (c1 && !countriesComboboxInstance) {
    try {
      countriesComboboxInstance = new SmartCountryCombobox(c1, 'countries', 'countries-count-badge');
    } catch (e) {
      console.error('Failed to init countries combobox', e);
    }
  }
  const c2 = $('result-country-combobox-wrap') || $('result-country-combobox');
  if (c2 && !resultCountryComboboxInstance) {
    try {
      resultCountryComboboxInstance = new SmartCountryCombobox(c2, 'result-country', 'result-countries-count-badge');
    } catch (e) {
      console.error('Failed to init result-country combobox', e);
    }
  }

  document.querySelectorAll('.region-chip-btn').forEach(btn => {
    if (!btn) return;
    btn.onclick = (e) => {
      e.preventDefault();
      const parent = btn.closest('[data-for-country]');
      const targetId = parent ? parent.dataset.forCountry : 'countries';
      const inst = targetId === 'result-country' ? resultCountryComboboxInstance : countriesComboboxInstance;
      if (inst) {
        inst.toggleRegion(btn.dataset.region);
      }
    };
  });
}

function setupFieldPresetChips() {
  document.querySelectorAll('.field-preset-chips[data-for]').forEach(container => {
    if (!container) return;
    const targetId = container.dataset.for;
    const input = $(targetId);
    if (!input) return;

    container.querySelectorAll('.preset-chip').forEach(chip => {
      if (!chip) return;
      chip.onclick = (e) => {
        e.preventDefault();
        input.value = chip.dataset.val;
        input.dispatchEvent(new Event('input', {bubbles: true}));
        input.dispatchEvent(new Event('change', {bubbles: true}));
        syncPresetChipsForInput(input, container);
      };
    });

    input.addEventListener('input', () => syncPresetChipsForInput(input, container));
    input.addEventListener('change', () => syncPresetChipsForInput(input, container));
    syncPresetChipsForInput(input, container);
  });

  document.querySelectorAll('.field-preset-chips[data-for-url]').forEach(container => {
    if (!container) return;
    const targetId = container.dataset.forUrl;
    const input = $(targetId);
    if (!input) return;

    container.querySelectorAll('.url-preset-btn').forEach(btn => {
      if (!btn) return;
      btn.onclick = (e) => {
        e.preventDefault();
        input.value = btn.dataset.url;
        input.dispatchEvent(new Event('input', {bubbles: true}));
        input.dispatchEvent(new Event('change', {bubbles: true}));
      };
    });
  });
}

function addTarget(target={}) {
  const targetsContainer = $('targets');
  if (!targetsContainer) return;
  if (targetsContainer.children.length >= 20) {
    toast(t('error.maxTargets'), true);
    return;
  }
  const node = document.createElement('div');
  node.className = 'target';
  const text = key => `data-i18n="${key}">${esc(t(key))}`;
  const attr = (name, key) => `${name}="${esc(t(key))}" data-i18n-${name}="${key}"`;
  const initialMethod = (target.method || 'GET').toUpperCase();

  let proto = 'https://';
  let cleanUrl = String(target.url || '').trim();
  if (/^https:\/\//i.test(cleanUrl)) {
    proto = 'https://';
    cleanUrl = cleanUrl.replace(/^https:\/\//i, '');
  } else if (/^http:\/\//i.test(cleanUrl)) {
    proto = 'http://';
    cleanUrl = cleanUrl.replace(/^http:\/\//i, '');
  }

  let sIcon = '';
  if (typeof pwbServiceSign === 'object' && (pwbServiceSign.id(target.url) || pwbServiceSign.id(target.name))) {
    sIcon = pwbServiceSign.html(target.url || target.name, target.name, 'sm');
  } else {
    const sName = (target.name || '').toLowerCase();
    let sIconName = 'globe';
    if (sName.includes('google')) sIconName = 'search';
    else if (sName.includes('github')) sIconName = 'gitBranch';
    else if (sName.includes('cloudflare')) sIconName = 'cloud';
    else if (sName.includes('wiki')) sIconName = 'book';
    sIcon = typeof pwIcon === 'function' ? pwIcon(sIconName, 16) : '';
  }

  node.innerHTML = `
    <div class="target-main-row">
      <span class="target-icon" title="${esc(target.name || 'Service')}">${sIcon}</span>
      <input data-field="name" class="target-name-input" ${attr('aria-label', 'target.name')} ${attr('placeholder', 'target.name')} value="${esc(target.name || t('target.defaultName'))}" title="${esc(t('target.name'))}">

      <div class="target-url-group">
        <select data-field="protocol" class="target-proto-select" title="${esc(t('target.protocol'))}" aria-label="${esc(t('target.protocol'))}">
          <option value="https://"${proto === 'https://' ? ' selected' : ''}>https://</option>
          <option value="http://"${proto === 'http://' ? ' selected' : ''}>http://</option>
        </select>
        <input data-field="url" ${attr('aria-label', 'target.url')} class="mono-input target-url-input" type="text" placeholder="domain.com/path" value="${esc(cleanUrl)}">
      </div>

      <div class="target-col-method" title="${esc(t('target.method'))}">
        <select data-field="method" class="target-method-select" title="${esc(t('target.method'))}" aria-label="${esc(t('target.method'))}">
          <option value="GET"${initialMethod === 'GET' ? ' selected' : ''}>GET</option>
          <option value="HEAD"${initialMethod === 'HEAD' ? ' selected' : ''}>HEAD</option>
        </select>
      </div>

      <div class="target-col-status" title="${esc(t('target.statuses'))}">
        <span class="target-status-label">HTTP</span>
        <input data-field="statuses" ${attr('aria-label', 'target.statuses')} type="text" class="mono-input target-status-input" ${attr('placeholder', 'target.statusesPlaceholder')} value="${esc(target.statuses ? (target.statuses.length === 100 && target.statuses.every((code,i) => code === 200+i) ? '200-299' : target.statuses.join(', ')) : '200')}">
      </div>

      <div class="target-col-actions">
        <button type="button" class="target-btn-advanced" data-toggle-advanced aria-expanded="false" ${attr('aria-label', 'target.advanced')} ${attr('title', 'target.advanced')}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
        </button>
        <button type="button" data-remove class="target-remove-btn" ${attr('title', 'target.remove')} ${attr('aria-label', 'target.remove')}>
          <svg class="target-remove-icon icon-trash" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="3 6 5 6 21 6"></polyline>
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
            <line x1="10" y1="11" x2="10" y2="17"></line>
            <line x1="14" y1="11" x2="14" y2="17"></line>
          </svg>
        </button>
      </div>
    </div>

    <div class="target-advanced-drawer hidden">
      <div class="target-drawer-grid">
        <label class="drawer-field">
          <span ${text('target.contains')}</span>
          <input data-field="contains" class="mono-input" ${attr('placeholder', 'target.containsPlaceholder')} value="${esc(target.contains || '')}">
        </label>
        <label class="drawer-field">
          <span ${text('target.sha256')}</span>
          <input data-field="sha256" class="mono-input" value="${esc(target.sha256 || '')}" ${attr('placeholder', 'target.sha256Placeholder')}>
        </label>
        <label class="drawer-field drawer-field-full">
          <span ${text('target.headers')}</span>
          <textarea data-field="headers" rows="1" spellcheck="false" class="mono-textarea" placeholder="{}">${esc(JSON.stringify(target.headers || {}))}</textarea>
        </label>
      </div>
    </div>`;

  node.dataset.presetName = target.name || '';
  node.dataset.targetUrl = target.url || '';

  const advBtn = node.querySelector('[data-toggle-advanced]');
  const drawer = node.querySelector('.target-advanced-drawer');
  if (advBtn && drawer) {
    advBtn.onclick = () => {
      drawer.classList.toggle('hidden');
      advBtn.classList.toggle('active', !drawer.classList.contains('hidden'));
      advBtn.setAttribute('aria-expanded', String(!drawer.classList.contains('hidden')));
    };
    // Keep target card compact by default!
    const hasCustomRules = Boolean(target.contains || target.sha256 || (target.headers && Object.keys(target.headers).length));
    if (hasCustomRules) {
      advBtn.classList.add('has-rules');
    }
  }

  const protoSelect = node.querySelector('[data-field="protocol"]');
  const urlInput = node.querySelector('[data-field="url"]');

  if (urlInput) {
    urlInput.oninput = () => {
      let v = urlInput.value.trim();
      if (/^https:\/\//i.test(v)) {
        if (protoSelect) protoSelect.value = 'https://';
        urlInput.value = v.replace(/^https:\/\//i, '');
      } else if (/^http:\/\//i.test(v)) {
        if (protoSelect) protoSelect.value = 'http://';
        urlInput.value = v.replace(/^http:\/\//i, '');
      }
      syncQuickServiceChips();
    };
  }

  const nameInput = node.querySelector('[data-field="name"]');
  if (nameInput) {
    nameInput.oninput = () => {
      syncQuickServiceChips();
    };
  }

  const removeBtn = node.querySelector('[data-remove]');
  if (removeBtn) {
    removeBtn.onclick = () => {
      const container = $('targets');
      if (!container) return;
      if (container.children.length <= 1) {
        toast(t('error.needTarget'), true);
        return;
      }
      node.classList.add('removing');
      setTimeout(() => {
        if (node.parentNode) node.remove();
        syncQuickServiceChips();
      }, 150);
    };
  }
  targetsContainer.appendChild(node);
  syncQuickServiceChips();
}
