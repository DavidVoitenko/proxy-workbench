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
<p id="delivery" class="note" hidden></p>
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
      timeout: 'No reply within 5 seconds',
      unavailable: 'The browser could not complete the request',
      invalidReply: 'The reply could not be verified',
      partial: 'The main port responded. Some additional ports could not be confirmed.',
      invalid: 'Open the complete one-time link from the owner. If you already started a check, ask the owner for the result or a new link.',
      pending: 'Checking HTTPS access…',
      resend: 'Send report again',
      sending: 'Sending the report. Keep this tab open.',
      send: 'Send report',
      ready: 'The check finished while this tab was hidden. Send the report to the owner.',
      retry: 'No reply to the report. The owner may already have it. Once reconnected, send it again in this tab.',
      remaining: 'Time left on this phone',
      local: 'Observed on this phone only',
      unsent: 'The report was not sent. Ask the owner for a new link to repeat the check.',
      unknown: 'Report delivery is unknown. Check the result with the owner before requesting a new link.',
      repeat: 'To check again, ask the owner for a new link and review the ports again.',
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
      timeout: 'За 5 секунд ответ не получен',
      unavailable: 'Браузеру не удалось выполнить запрос',
      invalidReply: 'Не удалось проверить ответ',
      partial: 'Основной порт ответил. Связь через часть дополнительных портов подтвердить не удалось.',
      invalid: 'Откройте полную одноразовую ссылку от владельца. Если вы уже начали проверку, запросите у владельца результат или новую ссылку.',
      pending: 'Проверяем связь по HTTPS…',
      resend: 'Отправить отчёт ещё раз',
      sending: 'Отправляем отчёт. Оставьте вкладку открытой.',
      send: 'Отправить отчёт',
      ready: 'Проверка завершилась, пока вкладка была скрыта. Отправьте отчёт владельцу.',
      retry: 'Ответ на отчёт не получен. Возможно, владелец уже получил отчёт. Когда связь восстановится, отправьте его ещё раз в этой вкладке.',
      remaining: 'Осталось на телефоне',
      local: 'Наблюдения на этом телефоне',
      unsent: 'Связь подтвердить не удалось. Отчёт не отправлен. Для новой проверки попросите у владельца новую ссылку.',
      unknown: 'Связь подтвердить не удалось. Доставка отчёта неизвестна. Сверьте результат с владельцем перед запросом новой ссылки.',
      repeat: 'Для повторной проверки запросите у владельца новую ссылку и снова сверьте порты.',
      success: 'Двусторонняя связь по HTTPS подтверждена.',
      failed: 'Связь подтвердить не удалось. Попросите владельца прислать новую ссылку.'
    }
  };
  const id = name => document.getElementById(name);
  const controller = new AbortController();
  let ports = [], results = [], observations = [];
  let sending = null, attempted = false;
  let report = null, timer, deadline, wallDeadline;
  const now = () => globalThis.performance?.now() ?? Date.now();
  const remaining = () => Math.min(deadline - now(), wallDeadline - Date.now());
  const active = () => !controller.signal.aborted && remaining() > 0;
  const canSend = () => state === 'retry' || state === 'ready';
  const failure = () => ports.length ? (attempted ? 'unknown' : 'unsent') : 'failed';
  let state = ticket ? '' : 'invalid';
  function render() {
    const lang = id('language').value === 'ru' ? 'ru' : 'en';
    const text = messages[lang];
    document.documentElement.lang = lang;
    document.title = text.title + ' · Proxy Workbench';
    for (const key of ['title','intro','scope','check']) id(key).textContent = text[key];
    if (ports.length) {
      id('scope').textContent += ' ' + text.ports + ' ' + [location.port, ...ports].join(', ') + '.';
      id('check').textContent = state === 'retry' ? text.resend : state === 'ready' ? text.send : text.variants;
      const note = id('delivery');
      note.textContent = state === 'partial' ? text.repeat : '';
      if (canSend()) {
        const seconds = Math.max(0, Math.ceil(remaining() / 1000));
        note.textContent = text.remaining + ' · ' + seconds + (lang === 'ru' ? ' с.' : ' s.');
        const issues = observations.flatMap((reason, i) => reason ? ['HTTPS ' + ports[i] + ' · ' + text[reason]] : []);
        if (issues.length) note.textContent += ' ' + text.local + ' — ' + issues.join(', ') + '.';
      }
      note.hidden = !note.textContent;
      id('results').hidden = !results.length;
      id('results').replaceChildren(...results.map(({port, reason}) => {
        const row = document.createElement('li');
        row.textContent = 'HTTPS ' + port + ' · ' + (reason ? text.missing + ' · ' + text[reason] : text.confirmed);
        return row;
      }));
    }
    const status = state ? text[state] : '';
    if (id('status').textContent !== status) id('status').textContent = status;
    id('check').disabled = !ticket && !canSend();
  }
  function stop() {
    ticket = '';
    report = null;
    if (timer !== undefined) clearTimeout(timer);
    timer = undefined;
    controller.abort();
    sending?.abort();
    observations = [];
    if (state === 'pending' || state === 'sending' || canSend()) state = failure();
    if (!state) state = 'invalid';
    if (id('check')) render();
  }
  window.addEventListener('pagehide', stop, {once:true});
  document.addEventListener('visibilitychange', () => {
    // Timers can be suspended while the phone is in another app. Never
    // renew the deadline or submit a saved report on a visibility event.
    if (!ports.length || timer === undefined) return;
    if (!active()) stop();
    else if (document.hidden) sending?.abort();
    else render();
  });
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
    const end = now() + 5000, wallEnd = Date.now() + 5000;
    const timer = setTimeout(cancel, 5000);
    try {
      const result = await exchange('/check/proof', {id}, port, request.signal);
      if (now() >= end || Date.now() >= wallEnd) return {reason:'timeout'};
      return token(result.proof) ? {value:result.proof} : {reason:'invalidReply'};
    } catch (error) {
      if (request.signal.aborted) return {reason:'timeout'};
      return {reason:error instanceof TypeError ? 'unavailable' : 'invalidReply'};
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
    const replies = await Promise.all(ports.map(port => proof(port, id)));
    if (!active()) throw new Error();
    observations = replies.map(reply => reply.reason);
    return {challenge, proofs:replies.map(reply => reply.value ?? null), recover:true};
  }

  function tick() {
    if (!active()) return stop();
    if (canSend()) render();
    timer = setTimeout(tick, Math.max(1, Math.min(1000, remaining())));
  }

  async function submit() {
    if (!report.recover) return exchange('/check/finish', report);
    // Bound a stalled upload or reply independently of the whole check.
    // Only the original report can be retried, and only on another tap.
    state = 'sending';
    const request = new AbortController();
    sending = request;
    attempted = true;
    render();
    const timeout = setTimeout(() => request.abort(), 4000);
    try {
      return await exchange('/check/finish', report, null, request.signal);
    } catch (error) {
      if (active() && (error instanceof TypeError || (request.signal.aborted && error.name === 'AbortError'))) {
        state = 'retry';
        return null;
      }
      throw error;
    } finally {
      clearTimeout(timeout);
      sending = null;
    }
  }

  async function check(event) {
    if ((!ticket && !canSend()) || !event.isTrusted || document.hidden ||
        navigator.userActivation?.isActive === false) return;
    state = 'pending';
    try {
      if (ticket) {
        deadline = now() + 12000;
        wallDeadline = Date.now() + 12000;
        if (ports.length) tick();
        else timer = setTimeout(stop, 12000);
        report = await prepare();
      } else {
        render();
      }
      if (!active()) throw new Error();
      if (report.recover && document.hidden) {
        state = 'ready';
        return;
      }
      const result = await submit();
      if (result === null) return;
      if (result.confirmed !== true || !active()) throw new Error();
      const {challenge, proofs} = report;
      if (ports.length) {
        results = [{port:location.port}, ...ports.map((port, i) => ({port, reason:observations[i]}))];
        // Release the primary listener early. A lost receipt cannot undo
        // the confirmed result or extend the original reply deadline.
        exchange('/check/received', {challenge, proofs}).catch(() => {});
      }
      state = proofs?.includes(null) ? 'partial' : 'success';
    } catch {
      state = failure();
    } finally {
      if (!canSend()) {
        report = null;
        observations = [];
        if (timer !== undefined) clearTimeout(timer);
        timer = undefined;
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
