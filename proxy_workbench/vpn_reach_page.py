"""Static assets for one recipient-approved HTTPS round trip."""
from __future__ import annotations

from . import vpn_invite_page


def page(ports=(), connect='') -> bytes:
    # Derived solely from listeners already owned by this Workbench.
    values = ','.join(map(str, ports))
    return (_PAGE.replace('data-ports=""', f'data-ports="{values}"')
            .replace("connect-src 'self'", "connect-src 'self'" + connect).encode('utf-8'))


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
<p id="scope" class="note" data-ports=""></p>
<noscript>Enable JavaScript for this check. Для проверки нужен JavaScript.</noscript>
<div class="actions">
  <button type="button" class="primary" id="check" disabled>Check connection</button>
</div>
<p id="status" role="status" aria-live="polite"></p>
<ul id="results" hidden></ul>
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
      variants: 'Check all listed ports',
      ports: 'Allow one check on each of these HTTPS ports on this server:',
      confirmed: 'Confirmed',
      missing: 'No confirmation',
      partial: 'The main port responded. Some additional ports could not be confirmed.',
      invalid: 'Open the complete one-time link from the owner.',
      pending: 'Checking HTTPS access…',
      resend: 'Send report again',
      retry: 'No reply to the report. Once reconnected, send it again in this tab before the check expires.',
      success: 'Two-way HTTPS access confirmed.',
      failed: 'Could not confirm access. Ask the owner for a new link.'
    },
    ru: {
      title: 'Проверка связи по HTTPS',
      intro: 'Если вы доверяете отправителю, подтвердите разовый обмен с сервером владельца. Владелец увидит результат и время проверки на своём компьютере.',
      scope: 'Проверяется только двусторонняя связь по HTTPS. Проверка не тестирует VPN или доступ в интернет и не даёт прав управления устройствами.',
      check: 'Проверить связь',
      variants: 'Проверить все указанные порты',
      ports: 'Разрешите разовую проверку каждого из этих HTTPS-портов на этом сервере:',
      confirmed: 'Связь подтверждена',
      missing: 'Нет подтверждения',
      partial: 'Основной порт ответил. Связь через часть дополнительных портов подтвердить не удалось.',
      invalid: 'Откройте полную одноразовую ссылку от владельца.',
      pending: 'Проверяем связь по HTTPS…',
      resend: 'Отправить отчёт ещё раз',
      retry: 'Ответ на отчёт не получен. Когда связь восстановится, отправьте его ещё раз в этой вкладке до окончания проверки.',
      success: 'Двусторонняя связь по HTTPS подтверждена.',
      failed: 'Связь подтвердить не удалось. Попросите владельца прислать новую ссылку.'
    }
  };
  const id = name => document.getElementById(name);
  const controller = new AbortController();
  let ports = [], results = [];
  let report = null, timer, deadline, wallDeadline;
  const now = () => globalThis.performance?.now() ?? Date.now();
  const active = () => !controller.signal.aborted && now() < deadline && Date.now() < wallDeadline;
  let state = ticket ? '' : 'invalid';
  function render() {
    const lang = id('language').value === 'ru' ? 'ru' : 'en';
    const text = messages[lang];
    document.documentElement.lang = lang;
    document.title = text.title + ' · Proxy Workbench';
    for (const key of ['title','intro','scope','check']) id(key).textContent = text[key];
    if (ports.length) {
      id('scope').textContent += ' ' + text.ports + ' ' + [location.port, ...ports].join(', ') + '.';
      id('check').textContent = state === 'retry' ? text.resend : text.variants;
      id('results').hidden = !results.length;
      id('results').replaceChildren(...results.map(({port, confirmed}) => {
        const row = document.createElement('li');
        row.textContent = 'HTTPS ' + port + ' · ' + (confirmed ? text.confirmed : text.missing);
        return row;
      }));
    }
    id('status').textContent = state ? text[state] : '';
    id('check').disabled = !ticket && state !== 'retry';
  }
  function stop() {
    ticket = '';
    report = null;
    if (timer !== undefined) clearTimeout(timer);
    controller.abort();
    if (state === 'pending' || state === 'retry') state = 'failed';
    if (!state) state = 'invalid';
    if (id('check')) render();
  }
  window.addEventListener('pagehide', stop, {once:true});
  // A replacement QR opened in this tab may change only the fragment.
  // Refresh the listener list and require another click before any POST.
  window.addEventListener('hashchange', () => {
    stop();
    if (token(location.hash.slice(1))) location.reload();
    else history.replaceState(null, '', '/check');
  });

  async function exchange(path, payload, port = null, signal = controller.signal) {
    const endpoint = new URL(path, location.origin);
    if (endpoint.origin !== location.origin) throw new Error();
    if (port !== null) {
      if (path !== '/check/proof' || !ports.includes(port)) throw new Error();
      endpoint.port = String(port);
    }
    const response = await fetch(endpoint, {
      method:path === '/check/received' ? 'PUT' : 'POST', mode:'cors', credentials:'omit', cache:'no-store',
      redirect:'error', referrerPolicy:'no-referrer', signal,
      headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
    });
    if (signal.aborted || response.status !== 200 || response.redirected ||
        response.url !== endpoint.href) throw new Error();
    const result = await response.json();
    const size = path === '/check/begin' && ports.length ? 2 : 1;
    if (signal.aborted || !result || typeof result !== 'object' ||
        Array.isArray(result) || Object.keys(result).length !== size) throw new Error();
    return result;
  }

  async function proof(port, id) {
    // Only the public check ID travels to another port. The ticket and
    // challenge stay on the primary origin, even in a partial exchange.
    const request = new AbortController();
    const cancel = () => request.abort();
    controller.signal.addEventListener('abort', cancel, {once:true});
    const timer = setTimeout(cancel, 5000);
    try {
      const result = await exchange('/check/proof', {id}, port, request.signal);
      return token(result.proof) ? result.proof : null;
    } catch {
      return null;
    } finally {
      clearTimeout(timer);
      controller.signal.removeEventListener('abort', cancel);
    }
  }

  async function prepare() {
    const first = exchange('/check/begin', ports.length ? {ticket, confirm_variants:true} : {ticket});
    ticket = '';
    render();
    const {challenge, id} = await first;
    if (!token(challenge) || !active()) throw new Error();
    if (!ports.length) return {challenge};
    if (typeof id !== 'string' || id.length !== 32 || !/^[a-f0-9]+$/.test(id)) throw new Error();
    const proofs = await Promise.all(ports.map(port => proof(port, id)));
    return {challenge, proofs, recover:true};
  }

  async function check(event) {
    if ((!ticket && state !== 'retry') || !event.isTrusted || document.hidden ||
        navigator.userActivation?.isActive === false) return;
    state = 'pending';
    try {
      if (ticket) {
        deadline = now() + 12000;
        wallDeadline = Date.now() + 12000;
        timer = setTimeout(stop, 12000);
        report = await prepare();
      } else {
        render();
      }
      if (!active()) throw new Error();
      const result = await exchange('/check/finish', report);
      if (result.confirmed !== true || !active()) throw new Error();
      const {challenge, proofs} = report;
      if (ports.length) {
        results = [{port:location.port, confirmed:true},
          ...ports.map((port, i) => ({port, confirmed:proofs[i] !== null}))];
        // Release the primary listener early. A lost receipt cannot undo
        // the confirmed result or extend the original reply deadline.
        exchange('/check/received', {challenge, proofs}).catch(() => {});
      }
      state = proofs?.includes(null) ? 'partial' : 'success';
    } catch (error) {
      // Fetch rejects a network failure with TypeError. Explicit refusals
      // and invalid replies are terminal, as are failures before reporting.
      state = report?.recover && active() && error instanceof TypeError ? 'retry' : 'failed';
    } finally {
      if (state !== 'retry') {
        report = null;
        clearTimeout(timer);
      }
      render();
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const raw = id('scope').dataset?.ports;
    if (raw) {
      const list = raw.split(',').map(Number);
      if (list.length > 2 || new Set(list).size !== list.length || list.join(',') !== raw ||
          list.some(p => !Number.isInteger(p) || p < 1024 || p > 65535 || p === Number(location.port))) {
        stop();
      } else {
        ports = list;
      }
    }
    id('language').value = navigator.language.toLowerCase().startsWith('ru') ? 'ru' : 'en';
    id('language').addEventListener('change', render);
    id('check').addEventListener('click', check);
    render();
  });
})();
"""
