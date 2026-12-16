"""Static assets for one recipient-approved HTTPS round trip."""
from __future__ import annotations

from . import vpn_invite_page


def page() -> bytes:
    return _PAGE.encode('utf-8')


def script() -> bytes:
    return _SCRIPT.encode('utf-8')


def stylesheet() -> bytes:
    return vpn_invite_page.stylesheet()


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'self'; script-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'">
<title>Proxy Workbench</title>
<script src="/check.js"></script>
<link rel="stylesheet" href="/check.css">
</head>
<body>
<main>
<header>
  <strong>Proxy Workbench</strong>
  <select id="language" aria-label="Language / Язык" autocomplete="off">
    <option value="en">English</option><option value="ru">Русский</option>
  </select>
</header>
<h1 id="title">Check HTTPS access</h1>
<p id="intro"></p>
<p id="scope" class="note"></p>
<noscript>Enable JavaScript for this check. Для проверки нужен JavaScript.</noscript>
<div class="actions">
  <button type="button" class="primary" id="check" disabled>Check connection</button>
</div>
<p id="status" role="status" aria-live="polite"></p>
</main>
</body>
</html>
"""


_SCRIPT = r"""(() => {
  'use strict';
  let ticket = location.hash.slice(1);
  const localPage = location.protocol === 'https:' && location.pathname === '/check' && !location.search;
  history.replaceState(null, '', '/check');
  const token = value => typeof value === 'string' && value.length === 43 && /^[A-Za-z0-9_-]+$/.test(value);
  if (!localPage || !token(ticket)) ticket = '';

  const messages = {
    en: {
      title: 'Check HTTPS access',
      intro: 'If you trust the sender, confirm a one-time exchange with the owner’s server. The owner can see the result and time on their computer.',
      scope: 'This only checks two-way HTTPS access. It does not test your VPN or internet connection or grant control of either device.',
      check: 'Check connection',
      invalid: 'Open the complete one-time link from the owner.',
      pending: 'Checking HTTPS access…',
      success: 'Two-way HTTPS access confirmed.',
      failed: 'Could not confirm access. Ask the owner for a new link.'
    },
    ru: {
      title: 'Проверка связи по HTTPS',
      intro: 'Если вы доверяете отправителю, подтвердите разовый обмен с сервером владельца. Владелец увидит результат и время проверки на своём компьютере.',
      scope: 'Проверяется только двусторонняя связь по HTTPS. Проверка не тестирует VPN или доступ в интернет и не даёт прав управления устройствами.',
      check: 'Проверить связь',
      invalid: 'Откройте полную одноразовую ссылку от владельца.',
      pending: 'Проверяем связь по HTTPS…',
      success: 'Двусторонняя связь по HTTPS подтверждена.',
      failed: 'Связь подтвердить не удалось. Попросите владельца прислать новую ссылку.'
    }
  };
  const id = name => document.getElementById(name);
  const controller = new AbortController();
  let state = ticket ? '' : 'invalid';
  function render() {
    const lang = id('language').value === 'ru' ? 'ru' : 'en';
    const text = messages[lang];
    document.documentElement.lang = lang;
    document.title = text.title + ' · Proxy Workbench';
    for (const key of ['title','intro','scope','check']) id(key).textContent = text[key];
    id('status').textContent = state ? text[state] : '';
    id('check').disabled = !ticket;
  }
  function stop() {
    ticket = '';
    controller.abort();
    if (state === 'pending') state = 'failed';
    if (!state) state = 'invalid';
    if (id('check')) render();
  }
  window.addEventListener('pagehide', stop, {once:true});

  async function post(path, payload) {
    // CORS mode preserves the POST Origin with no Referrer. Both endpoints
    // are fixed to this origin, reinforced by the page's connect-src policy.
    const endpoint = new URL(path, location.origin);
    if (endpoint.origin !== location.origin) throw new Error();
    const response = await fetch(endpoint, {
      method:'POST', mode:'cors', credentials:'omit', cache:'no-store',
      redirect:'error', referrerPolicy:'no-referrer', signal:controller.signal,
      headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
    });
    if (controller.signal.aborted || response.status !== 200 || response.redirected ||
        response.url !== endpoint.href) throw new Error();
    const result = await response.json();
    if (controller.signal.aborted || !result || typeof result !== 'object' ||
        Array.isArray(result) || Object.keys(result).length !== 1) throw new Error();
    return result;
  }

  async function check(event) {
    if (!ticket || !event.isTrusted || document.hidden || navigator.userActivation?.isActive === false) return;
    state = 'pending';
    const timer = setTimeout(stop, 12000);
    try {
      const first = post('/check/begin', {ticket});
      ticket = '';
      render();
      const {challenge} = await first;
      if (!token(challenge) || controller.signal.aborted) throw new Error();
      const result = await post('/check/finish', {challenge});
      if (result.confirmed !== true || controller.signal.aborted) throw new Error();
      state = 'success';
    } catch {
      state = 'failed';
    } finally {
      clearTimeout(timer);
      render();
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    id('language').value = navigator.language.toLowerCase().startsWith('ru') ? 'ru' : 'en';
    id('language').addEventListener('change', render);
    id('check').addEventListener('click', check);
    render();
  });
})();
"""
