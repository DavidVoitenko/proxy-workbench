(() => {
  'use strict';
  const root = document.getElementById('client-examples');
  if (!root) return;

  // Copy only static Python. Never interpolate listener credentials, URLs
  // from settings or an API key into the DOM or clipboard.
  const text = (en, ru) => lang === 'ru' ? ru : en;
  function node(tag, className, ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }

  function recipe(title, steps, code, result, problem) {
    const copy = node('button', 'button light chip', text('Copy Python', 'Скопировать код'));
    copy.type = 'button';
    const status = node('span', 'hint');
    status.setAttribute('role', 'status');
    copy.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(code);
        status.textContent = text('Copied', 'Скопировано');
      } catch {
        status.textContent = text('Select and copy the code manually.', 'Выделите и скопируйте код вручную.');
      }
    });
    return node('details', 'advanced-accordion',
      node('summary', '', title),
      node('ol', '', ...steps.map(step => node('li', '', step))),
      node('div', 'code-snippet-box', node('pre', '', node('code', '', code))),
      node('div', 'imp-counters', copy, status),
      node('p', '', result), node('p', 'hint', problem));
  }

  function render() {
    root.replaceChildren(node('h2', '', text('Python and the local gateway', 'Python и локальный шлюз')),
      node('p', 'hint', text(
        'Use Python 3.11+ with this checkout installed. These examples connect to 127.0.0.1 on port 8899. Set PROXY_WORKBENCH_GATEWAY_PORT for a different port. Keep the gateway password in PROXY_WORKBENCH_GATEWAY_TOKEN. Never enter an API key here.',
        'Используйте Python 3.11 или новее с установленной копией этого проекта. Примеры подключаются к 127.0.0.1 на порту 8899. Для другого порта задайте PROXY_WORKBENCH_GATEWAY_PORT. Пароль шлюза храните в PROXY_WORKBENCH_GATEWAY_TOKEN. Ключ API сюда вводить нельзя.')),
      recipe(text('Check the local pool', 'Проверить локальный пул'), [
        text('Start the gateway in Proxy Workbench.', 'Запустите шлюз в Proxy Workbench.'),
        text('Check its port and password settings.', 'Проверьте порт и настройки пароля.'),
        text('Run the snippet in Python.', 'Выполните пример в Python.'),
      ], 'from proxy_workbench.clients import check_gateway\nprint(check_gateway())',
      text('You should see a positive number of available proxies.', 'Вы увидите количество доступных прокси больше нуля.'),
      text('If the pool is empty, run a scan and check the gateway filters.', 'Если пул пуст, запустите проверку и проверьте фильтры шлюза.')),
      recipe(text('Create a Requests session', 'Создать сеанс Requests'), [
        text('Install requests in your Python environment.', 'Установите requests в окружение Python.'),
        text('Check the pool using the first example.', 'Проверьте пул по первому примеру.'),
        text('Run this code and use session inside the with block.', 'Запустите код и используйте session внутри блока with.'),
      ], 'from proxy_workbench.clients import requests_session\nwith requests_session() as session:\n    print(session.proxies["https"])',
      text('The session prints the local gateway address.', 'Сеанс выведет локальный адрес шлюза.'),
      text('If the import fails, check which Python environment runs the script.', 'При ошибке импорта проверьте, какое окружение Python запускает скрипт.')),
      recipe(text('Create an HTTPX client', 'Создать клиент HTTPX'), [
        text('Activate the project environment.', 'Активируйте окружение проекта.'),
        text('Check the local pool.', 'Проверьте локальный пул.'),
        text('Run this code and use client inside the with block.', 'Запустите код и используйте client внутри блока with.'),
      ], 'from proxy_workbench.clients import httpx_client\nwith httpx_client() as client:\n    print("HTTPX ready")',
      text('HTTPX ready confirms client creation. No website is queried.', 'HTTPX ready означает, что клиент создан. Запросов к сайтам нет.'),
      text('For an authentication error, check the gateway password in the client environment.', 'При ошибке входа проверьте пароль шлюза в окружении клиента.')),
      recipe(text('Launch Chromium with Playwright', 'Запустить Chromium через Playwright'), [
        text('Install playwright and its Chromium browser.', 'Установите playwright и его браузер Chromium.'),
        text('Check the local pool.', 'Проверьте локальный пул.'),
        text('Run the example in a synchronous Python script.', 'Запустите пример в синхронном скрипте Python.'),
      ], 'from playwright.sync_api import sync_playwright\nfrom proxy_workbench.clients import launch_chromium\nwith sync_playwright() as pw:\n    browser = launch_chromium(pw)\n    try:\n        print(browser.version)\n    finally:\n        browser.close()',
      text('Chromium starts in the background, prints its version and closes.', 'Chromium запустится в фоне, выведет версию и закроется.'),
      text('If Chromium is missing, run python -m playwright install chromium.', 'Если Chromium отсутствует, выполните python -m playwright install chromium.')),
      recipe(text('Connect a Scrapy project', 'Подключить проект Scrapy'), [
        text('Check the pool in the Scrapy environment.', 'Проверьте пул в окружении Scrapy.'),
        text('Append the snippet to your project settings.py.', 'Добавьте пример в конец settings.py проекта.'),
        text('Run your existing spider against a site you may access.', 'Запустите своего паука для сайта, к которому у вас есть разрешение на доступ.'),
      ], 'DOWNLOADER_MIDDLEWARES = {\n    **globals().get("DOWNLOADER_MIDDLEWARES", {}),\n    "proxy_workbench.clients.ScrapyGatewayMiddleware": 760,\n}',
      text('Requests use the local gateway. Automatic request retries are disabled.', 'Запросы пойдут через локальный шлюз. Автоматические повторы запросов отключены.'),
      text('Check for another middleware that changes the proxy. Do not log request headers.', 'Проверьте, не меняет ли прокси другой обработчик. Не записывайте заголовки запросов в журнал.')));
  }
  document.addEventListener('pwb:language', render);
  render();
})();
