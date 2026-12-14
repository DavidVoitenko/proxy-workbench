(() => {
  'use strict';
  const root = document.getElementById('start-guide');
  if (!root) return;

  const key = 'proxy-workbench-start-guide-v1';
  const routes = {
    results: [
      ['results', 'quality-dashboard', 'quality'],
      ['results', 'result-table', 'select'],
      ['results', 'compare-selected', 'compare'],
    ],
    errors: [
      ['results', 'results-view-tabs', 'failed'],
      ['help', 'diagnostics-card', 'diagnose'],
      ['results', 'export', 'export'],
    ],
    list: [
      ['sources', 'import-source-file', 'choose'],
      ['sources', 'import-mode', 'mode'],
      ['sources', 'import-preview', 'preview'],
    ],
    settings: [
      ['help', 'export-settings', 'backup'],
      ['help', 'open-settings-import', 'review'],
    ],
  };
  const labels = {
    en: {
      guide: 'Getting started', goal: 'What would you like to do?', demo: 'Interactive demo ↗',
      newTab: 'Opens in a new tab', hide: 'Hide', resume: 'Resume guide', change: 'Change task',
      back: 'Back', next: 'Next', finish: 'Finish', show: 'Show here', open: 'Go to',
      results: 'Compare saved results', errors: 'Errors and export', list: 'Import a list', settings: 'Import settings',
      quality: 'Expand the quality summary and choose a period. If you have no saved results, try the demo with sample data.',
      select: 'Tick 2 to 5 rows in the table. If rows are missing, check the selected view and filters.',
      compare: 'Use the comparison button in the selection bar to compare the rows side by side.',
      failed: 'Select “{view.failed}” and open “{results.details}” on a row to see what went wrong.',
      diagnose: 'Check the last run by stage. Expand the list of losses to see the reasons.',
      export: 'Check the view and filters before clicking “{results.export}”. Changing filters alone leaves the files intact.',
      choose: 'Choose a TXT, CSV or JSON file. The preview opens automatically and leaves the list unchanged.',
      mode: 'Check the destination list. Merge keeps existing entries. Replace overwrites the list.',
      preview: 'Check duplicates and rejected rows in the preview. Only “{imp.apply}” changes the list.',
      backup: 'To keep a copy of your current settings, save them to a JSON file first.',
      review: 'Choose a settings JSON file, review the changes and confirm or cancel. Import replaces unsaved edits.',
    },
    ru: {
      guide: 'Первые шаги', goal: 'С чего начать?', demo: 'Интерактивное демо ↗',
      newTab: 'Откроется в новой вкладке', hide: 'Скрыть', resume: 'Продолжить подсказки', change: 'Сменить задачу',
      back: 'Назад', next: 'Дальше', finish: 'Завершить', show: 'Показать здесь', open: 'Перейти в',
      results: 'Сравнить результаты', errors: 'Ошибки и экспорт', list: 'Импорт списка', settings: 'Импорт настроек',
      quality: 'Раскройте «Динамика качества проверок» и выберите период. Если сохранённых результатов ещё нет, в демо есть примеры.',
      select: 'Отметьте в таблице от 2 до 5 строк. Если строк мало, проверьте фильтры и выбранное представление.',
      compare: 'На панели выделенных строк нажмите кнопку сравнения, чтобы увидеть показатели рядом.',
      failed: 'Выберите «{view.failed}» и откройте «{results.details}» в строке, чтобы узнать причину сбоя.',
      diagnose: 'Посмотрите, на каком этапе последней проверки выбыли адреса. Раскройте список потерь с причинами.',
      export: 'Проверьте фильтры и представление перед нажатием «{results.export}». Смена фильтров сама по себе не обновляет файлы.',
      choose: 'Выберите файл TXT, CSV или JSON. Предпросмотр откроется автоматически, список останется без изменений.',
      mode: 'Проверьте, в какой список попадут данные. «Дополнить» сохраняет прежние записи, «Заменить» перезаписывает список.',
      preview: 'Проверьте дубликаты и отклонённые строки в предпросмотре. Список изменится только после нажатия «{imp.apply}».',
      backup: 'Чтобы сохранить копию текущих настроек, сначала выгрузите их в файл JSON.',
      review: 'Выберите JSON с настройками, проверьте изменения и подтвердите или отмените импорт. При импорте несохранённые правки пропадут.',
    },
    uk: {
      guide: 'Перші кроки', goal: 'З чого почати?', demo: 'Інтерактивне демо ↗',
      newTab: 'Відкриється в новій вкладці', hide: 'Сховати', resume: 'Продовжити підказки', change: 'Змінити завдання',
      back: 'Назад', next: 'Далі', finish: 'Завершити', show: 'Показати тут', open: 'Перейти до',
      results: 'Порівняти результати', errors: 'Помилки й експорт', list: 'Імпорт списку', settings: 'Імпорт налаштувань',
      quality: 'Розгорніть «Динаміка якості перевірок» і виберіть період. Якщо збережених результатів ще немає, у демо є приклади.',
      select: 'Позначте в таблиці від 2 до 5 рядків. Якщо рядків мало, перевірте фільтри й вибране подання.',
      compare: 'На панелі вибраних рядків натисніть кнопку порівняння, щоб побачити показники поруч.',
      failed: 'Виберіть «{view.failed}» і відкрийте «{results.details}» у рядку, щоб дізнатися причину збою.',
      diagnose: 'Перегляньте етапи останньої перевірки. Розгорніть перелік втрат із причинами.',
      export: 'Перевірте фільтри й подання перед натисканням «{results.export}». Зміна фільтрів сама по собі не оновлює файли.',
      choose: 'Виберіть файл TXT, CSV або JSON. Попередній перегляд відкриється автоматично, список не зміниться.',
      mode: 'Перевірте цільовий список. Об’єднання зберігає наявні записи, заміна перезаписує список.',
      preview: 'Перевірте дублікати й відхилені рядки у попередньому перегляді. Список зміниться лише після натискання «{imp.apply}».',
      backup: 'Щоб зберегти копію поточних налаштувань, спершу вивантажте їх у файл JSON.',
      review: 'Виберіть JSON із налаштуваннями, перевірте зміни та підтвердьте або скасуйте імпорт. Під час імпорту незбережені зміни буде втрачено.',
    },
  };

  let route = '', step = 0, hidden = false;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    hidden = saved?.hidden === true;
    if (typeof saved?.route === 'string' && Object.hasOwn(routes, saved.route) &&
        Number.isInteger(saved.step) && routes[saved.route][saved.step]) {
      route = saved.route;
      step = saved.step;
    }
  } catch { /* The guide also works in memory when storage is blocked. */ }

  function button(action, label, style = 'light') {
    return `<button type="button" class="button compact ${style}" data-guide="${action}">${esc(label)}</button>`;
  }

  function render() {
    const copy = labels[lang] || labels.en;
    const demo = `<a class="button compact light" href="/demo.html?lang=${lang === 'ru' ? 'ru' : 'en'}"
      target="_blank" rel="noopener noreferrer" title="${esc(copy.newTab)}">${esc(copy.demo)}</a>`;
    root.setAttribute('role', 'region');
    root.setAttribute('aria-label', copy.guide);
    if (hidden) {
      root.innerHTML = button('resume', route ? copy.resume : copy.guide, 'text');
      return;
    }
    const hide = button('hide', copy.hide, 'text');
    if (!route) {
      root.innerHTML = `<strong>${esc(copy.goal)}</strong>${demo}
        ${Object.keys(routes).map(name => button(name, copy[name])).join('')}${hide}`;
      return;
    }

    const [page, , hint] = routes[route][step];
    const total = routes[route].length;
    const jump = currentTab === page ? copy.show : `${copy.open} ${t('nav.' + page)}`;
    const instruction = copy[hint].replace(/\{([\w.]+)\}/g, (_, name) => t(name));
    root.innerHTML = `<div class="guide-step" aria-live="polite">
        <strong>${esc(copy[route])} · ${step + 1}/${total}</strong>
        <span>${esc(instruction)}</span>
        ${hint === 'export' ? '<span id="guide-busy"></span>' : ''}
      </div>
      ${button('jump', jump)}${hint === 'quality' ? demo : ''}
      ${step ? button('back', copy.back) : ''}
      ${button('next', step + 1 === total ? copy.finish : copy.next, 'primary')}
      ${button('change', copy.change, 'text')}${hide}`;
    updateBusy();
  }

  function updateBusy() {
    const message = $('guide-busy');
    if (!message) return;
    const text = state.running ? t('results.exportRunning') : '';
    if (message.textContent !== text) message.textContent = text;
  }

  function jump() {
    const [page, id] = routes[route][step];
    if (currentTab !== page) showTab(page);
    if (currentTab !== page) return;
    let target = $(id);
    if (id === 'quality-dashboard') target = target?.querySelector('summary') || target;
    if (id === 'results-view-tabs') target = target?.querySelector('[data-view="failed"]') || target;
    if (!target || target.disabled || target.closest('[hidden], .hidden')) {
      // An empty selection hides comparison. A running job disables export.
      if (id === 'compare-selected') target = $('result-table');
      else if (page === 'results') target = $('result-search');
      else target = $('page-' + page);
    }
    if (!target) return;
    if (target.id === 'result-table') target = target.querySelector('.proxy-select-box') || target;
    if (!target.matches('button, input, select, summary, [tabindex]')) target.tabIndex = -1;
    target.focus({preventScroll: true});
    target.scrollIntoView({block: 'center', behavior: 'instant'});
  }

  root.addEventListener('click', event => {
    const action = event.target.closest('[data-guide]')?.dataset.guide;
    if (!action) return;
    if (action === 'jump') return jump();
    if (Object.hasOwn(routes, action)) {
      route = action;
      step = 0;
    } else if (action === 'hide' || action === 'resume') {
      hidden = action === 'hide';
    } else if (action === 'change') {
      route = '';
      step = 0;
    } else if (action === 'back' && step) {
      step--;
    } else if (action === 'next') {
      step++;
      if (step === routes[route].length) {
        route = '';
        step = 0;
        hidden = true;
      }
    }
    try { localStorage.setItem(key, JSON.stringify({route, step, hidden})); } catch {}
    render();
    root.querySelector('[data-guide], a')?.focus({preventScroll: true});
  });
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', () => { if (route && !hidden) render(); });
  document.addEventListener('pwb:state', updateBusy);
  render();
})();
