"""Static assets for one recipient-approved HTTPS round trip."""
from __future__ import annotations

from proxy_workbench.base import project_sign
from . import invite_page as vpn_invite_page


# One explanation for the main and spare ports, sent as plain text.
RETRY = ('Open the original link directly in your browser or scan its QR code.\n'
         'Откройте исходную ссылку прямо в браузере или отсканируйте QR-код.')


def page(ports=(), connect='', *, order=()) -> bytes:
    """`ports` are the listeners other than the one that serves this page.

    `order` is the full list, main port first. The page then starts and finishes
    through any of these ports. Without it only proofs leave the serving port.
    """
    # Derived solely from listeners already owned by this Workbench.
    return (project_sign.sign(_PAGE).replace('data-ports=""', f'data-ports="{",".join(map(str, ports))}"')
            .replace('data-order=""', f'data-order="{",".join(map(str, order))}"')
            .replace("connect-src 'self'", "connect-src 'self'" + connect).encode('utf-8'))


def landing(port, ports, connect='') -> bytes:
    """The page as served by one of the check's own `ports`."""
    others = tuple(other for other in ports if other != port)
    return page(others, connect, order=ports if others else ())


def sources(host, port, ports) -> str:
    """Exact exchange addresses on the other listeners, for connect-src."""
    return ''.join(f' https://{host}:{other}/check/{step}' for other in ports if other != port
                   for step in ('begin', 'proof', 'finish', 'received'))


def headers(connect=''):
    return (
        ('Cache-Control', 'no-store'),
        ('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; "
         f"connect-src 'self'{connect}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
        ('Referrer-Policy', 'same-origin'),
        ('X-Content-Type-Options', 'nosniff'),
        ('Cross-Origin-Resource-Policy', 'same-origin'),
    )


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
<p id="scope" class="note" data-ports="" data-order=""></p>
<label id="series" hidden><span id="roundLabel"></span>
  <select id="rounds" autocomplete="off">
    <option value="1">1</option><option value="2">2</option><option value="3">3</option>
  </select>
</label>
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
  // A link carries the ticket and, for several ports, the order to try them.
  const parts = () => location.hash.slice(1).split('.');
  let [ticket, ...linked] = parts();
  const localPage = location.protocol === 'https:' && location.pathname === '/check' && !location.search;
  const navigationType = globalThis.navigation?.activation?.navigationType;
  const saved = localPage && location.href === location.origin + '/check' &&
    navigationType === 'reload' && Boolean(history.state);
  if (!saved) history.replaceState(null, '', '/check');
  const token = value => typeof value === 'string' && value.length === 43 && /^[A-Za-z0-9_-]+$/.test(value);
  if (!localPage || !token(ticket)) ticket = '';

  const messages = {
    en: {
      title: 'Check HTTPS access',
      intro: 'If you trust the sender, confirm a one-time exchange with the owner’s server. The owner can see the result and time on their computer.',
      scope: 'This only checks two-way HTTPS access. It does not test your VPN or internet connection or grant control of either device.',
      check: 'Check connection',
      variants: 'Check all listed ports',
      ports: 'Check these HTTPS ports on this server',
      roundLabel: 'Number of checks · IPv4',
      sequence: 'Repeated checks run in order. Each extra port has one second to reply. The owner receives each report separately.',
      shortTimeout: 'No reply within one second',
      last: 'Showing the last check. Ask the owner for all results.',
      interrupted: 'The series stopped. Check with the owner to see which reports arrived.',
      confirmed: 'Confirmed',
      missing: 'No confirmation',
      timeout: 'No reply within 5 seconds',
      unavailable: 'The browser could not complete the request',
      invalidReply: 'The reply could not be verified',
      partial: 'The main port responded. Some additional ports could not be confirmed.',
      mainMissing: 'HTTPS works through a spare port. The main port could not be confirmed.',
      spare: 'The main port is {main}. This page was opened through spare port {own}.',
      invalid: 'Open the complete one-time link from the owner. If you already started a check, ask the owner for the result or a new link.',
      pending: 'Checking HTTPS access…',
      resend: 'Send report again',
      sending: 'Sending the report. Keep this tab open.',
      send: 'Send report',
      ready: 'The check finished while this tab was hidden. Send the report to the owner.',
      retry: 'Delivery is unconfirmed. The owner may already have the report. Send it again in this tab.',
      savedPorts: 'HTTPS ports in this report',
      unavailableReport: 'This report could not be restored. Check the result with the owner before requesting a new link.',
      restoring: 'Checking whether the saved report can still be sent…',
      reloaded: 'Report restored. Send the same results without checking the ports again.',
      stay: 'Keep this tab open. Reload recovery is unavailable.',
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
      ports: 'Проверить эти порты HTTPS на этом сервере',
      roundLabel: 'Число проверок · IPv4',
      sequence: 'При повторах порты проверяются по очереди. На ответ каждого дополнительного порта даётся секунда. Владелец получает отдельный отчёт о каждой проверке.',
      shortTimeout: 'За секунду ответ не получен',
      last: 'Показана последняя проверка. Все результаты доступны у владельца.',
      interrupted: 'Серия прервана. Уточните у владельца, какие отчёты получены.',
      confirmed: 'Связь подтверждена',
      missing: 'Нет подтверждения',
      timeout: 'За 5 секунд ответ не получен',
      unavailable: 'Браузеру не удалось выполнить запрос',
      invalidReply: 'Не удалось проверить ответ',
      partial: 'Основной порт ответил. Связь через часть дополнительных портов подтвердить не удалось.',
      mainMissing: 'Связь по HTTPS есть через запасной порт. Основной порт подтвердить не удалось.',
      spare: 'Основной порт — {main}. Страница открыта через запасной порт {own}.',
      invalid: 'Откройте полную одноразовую ссылку от владельца. Если вы уже начали проверку, запросите у владельца результат или новую ссылку.',
      pending: 'Проверяем связь по HTTPS…',
      resend: 'Отправить отчёт ещё раз',
      sending: 'Отправляем отчёт. Оставьте вкладку открытой.',
      send: 'Отправить отчёт',
      ready: 'Проверка завершилась, пока вкладка была скрыта. Отправьте отчёт владельцу.',
      retry: 'Доставка не подтверждена. Возможно, владелец уже получил отчёт. Отправьте его ещё раз в этой вкладке.',
      savedPorts: 'Порты HTTPS в отчёте',
      unavailableReport: 'Не удалось восстановить отчёт. Сверьте результат с владельцем перед запросом новой ссылки.',
      restoring: 'Проверяем, можно ли ещё отправить сохранённый отчёт…',
      reloaded: 'Отчёт восстановлен. Отправьте прежние результаты без повторной проверки портов.',
      stay: 'Оставьте вкладку открытой. При перезагрузке отчёт будет потерян.',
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
  // `via` is the port that returned the current challenge. Every port in
  // `ports` needs its own proof. With an `order` any port can carry the exchange.
  const own = Number(location.port);
  let via = own, order = [], route = [own];
  let ports = [], results = [], observations = [], rounds = 1;
  let sending = null, attempted = false, restored = false, leaving = false;
  let checkId, savedAttempt;
  let report = null, timer, deadline, wallDeadline;
  const now = () => globalThis.performance?.now() ?? Date.now();
  const remaining = () => Math.min(deadline - now(), wallDeadline - Date.now());
  const active = () => !controller.signal.aborted && remaining() > 0;
  const canSend = () => state === 'retry' || state === 'ready';
  const others = port => order.filter(item => item !== port);
  const shown = () => order.length ? order : [own, ...ports];
  const failure = () => rounds > 1 ? 'interrupted' : ports.length ? (attempted ? 'unknown' : 'unsent') : 'failed';
  let state = ticket ? '' : 'invalid';
  function render() {
    const lang = id('language').value === 'ru' ? 'ru' : 'en';
    const text = messages[lang];
    document.documentElement.lang = lang;
    document.title = text.title + ' · Proxy Workbench';
    for (const key of ['title','intro','scope','check']) id(key).textContent = text[key];
    if (ports.length) {
      id('series').hidden = !ticket;
      id('roundLabel').textContent = text.roundLabel;
      const label = ticket ? text.ports : text.savedPorts;
      id('scope').textContent += ' ' + label + ' ' + shown().join(', ') + '.';
      if (order.length && order[0] !== own) {
        id('scope').textContent += ' ' + text.spare.replace('{main}', order[0]).replace('{own}', own);
      }
      if (ticket && id('rounds').value !== '1') id('scope').textContent += ' ' + text.sequence;
      id('check').textContent = state === 'retry' ? text.resend : state === 'ready' ? text.send : text.variants;
      const note = id('delivery');
      note.textContent = ['partial', 'mainMissing'].includes(state) ? text.repeat : '';
      if (results.length && rounds > 1) note.textContent = text.last + ' ' + note.textContent;
      if (canSend()) {
        const seconds = Math.max(0, Math.ceil(remaining() / 1000));
        note.textContent = text.remaining + ' · ' + seconds + (lang === 'ru' ? ' с.' : ' s.');
        if (savedAttempt === undefined) note.textContent += ' ' + text.stay;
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
    const status = restored && canSend() ? text.reloaded : state ? text[state] : '';
    if (id('status').textContent !== status) id('status').textContent = status;
    id('check').disabled = !ticket && !canSend();
  }
  function forget() {
    if (!leaving && history.state) history.replaceState(null, '');
    savedAttempt = undefined;
  }
  function stop() {
    forget();
    ticket = '';
    report = null;
    if (timer !== undefined) clearTimeout(timer);
    timer = undefined;
    controller.abort();
    sending?.abort();
    observations = [];
    if (state === 'pending' || state === 'sending' || canSend()) state = failure();
    if (state === 'restoring') state = 'unavailableReport';
    if (!state) state = 'invalid';
    if (id('check')) render();
  }
  window.addEventListener('pagehide', () => {
    leaving = true;
    stop();
  }, {once:true});
  window.addEventListener('pageshow', event => {
    if (event.persisted) {
      leaving = false;
      forget();
    }
  });
  document.addEventListener('visibilitychange', () => {
    // Timers can be suspended while the phone is in another app. Never
    // renew the deadline or submit a saved report on a visibility event.
    if (!ports.length || timer === undefined || state === 'restoring') return;
    if (!active()) stop();
    else if (document.hidden) sending?.abort();
    else render();
  });
  // A replacement QR opened in this tab may change only the fragment.
  // Refresh the listener list and require another click before any POST.
  window.addEventListener('hashchange', () => {
    stop();
    if (token(parts()[0])) location.reload();
    else history.replaceState(null, '', '/check');
  });

  class TemporaryFailure extends Error {}
  const steps = ['/check/begin', '/check/proof', '/check/finish', '/check/received'];

  async function exchange(path, payload, port = null, signal = controller.signal) {
    const endpoint = new URL(path, location.origin);
    if (endpoint.origin !== location.origin) throw new Error();
    if (port !== null && port !== own) {
      // Every listed port is a listener of the same server and certificate.
      if (!(order.length ? steps : ['/check/proof']).includes(path) || !shown().includes(port)) throw new Error();
      endpoint.port = String(port);
    }
    const response = await fetch(endpoint, {
      method:path === '/check/received' ? 'PUT' : 'POST', mode:'cors', credentials:'omit', cache:'no-store',
      redirect:'error', referrerPolicy:'no-referrer', signal,
      headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
    });
    if (signal.aborted || response.redirected || response.url !== endpoint.href) throw new Error();
    if (path === '/check/finish' && payload.recover &&
        [408, 500, 502, 503, 504].includes(response.status)) throw new TemporaryFailure();
    if (response.status !== 200) throw new Error();
    const result = await response.json();
    const size = path === '/check/resume' ? 3 : ((path === '/check/begin' && ports.length) || payload.next_round) ? 2 : 1;
    if (signal.aborted || !result || typeof result !== 'object' ||
        Array.isArray(result) || Object.keys(result).length !== size) throw new Error();
    return result;
  }

  // Another port takes over at once after a failed connection and beside a
  // silent one after a second. The first request stays open until some port
  // answers: the server accepts a single-use step once, whichever delivered it.
  function ask(path, payload, list, signal = controller.signal) {
    if (!order.length) return exchange(path, payload, null, signal).then(result => ({port:own, result}));
    const race = new AbortController();
    const cancel = () => race.abort();
    if (signal.aborted) cancel();
    signal.addEventListener('abort', cancel, {once:true});
    return new Promise((resolve, reject) => {
      let next = 0, open = 0, last, wait;
      const start = () => {
        clearTimeout(wait);
        const port = list[next++];
        open++;
        if (next < list.length) wait = setTimeout(start, 1000);
        exchange(path, payload, port, race.signal).then(result => {
          clearTimeout(wait);
          next = list.length;
          resolve({port, result});
        }, error => {
          open--;
          const silent = error instanceof TypeError || error instanceof TemporaryFailure;
          // A refusal is the server's answer for all its ports.
          if (!silent) next = list.length;
          if (!silent || !last) last = error;
          if (next < list.length) start();
          else {
            clearTimeout(wait);
            if (!open) reject(last);
          }
        });
      };
      start();
    }).finally(() => {
      // Nothing may keep connecting to a silent port behind a finished check.
      signal.removeEventListener('abort', cancel);
      cancel();
    });
  }

  function move({port, result}) {
    // A returned challenge confirms its port. The previous one, even if it
    // served this page, now needs a proof like any other.
    if (order.length && port !== via) {
      via = port;
      ports = others(port);
    }
    return result;
  }

  async function proof(port, id) {
    // Only the public check ID is needed for a proof. The ticket and the
    // challenge stay on the port that already carries the exchange.
    const request = new AbortController();
    const cancel = () => request.abort();
    controller.signal.addEventListener('abort', cancel, {once:true});
    const wait = rounds > 1 ? 1000 : 5000;
    const timeout = rounds > 1 ? 'shortTimeout' : 'timeout';
    const end = now() + wait, wallEnd = Date.now() + wait;
    const timer = setTimeout(cancel, wait);
    try {
      const result = await exchange('/check/proof', {id}, port, request.signal);
      if (now() >= end || Date.now() >= wallEnd) return {reason:timeout};
      return token(result.proof) ? {value:result.proof} : {reason:'invalidReply'};
    } catch (error) {
      if (request.signal.aborted) return {reason:timeout};
      return {reason:error instanceof TypeError ? 'unavailable' : 'invalidReply'};
    } finally {
      clearTimeout(timer);
      controller.signal.removeEventListener('abort', cancel);
    }
  }

  async function prepare() {
    if (ports.length) rounds = Number(id('rounds').value);
    if (![1, 2, 3].includes(rounds)) throw new Error();
    const first = ask('/check/begin', ports.length ? {ticket, confirm_variants:true} : {ticket}, [own, ...ports]);
    ticket = '';
    render();
    let turn = move(await first);
    for (let index = 1; index <= rounds; index++) {
      const {challenge, id} = turn;
      if (!token(challenge) || !active()) throw new Error();
      if (!ports.length) return {challenge};
      if (typeof id !== 'string' || id.length !== 32 || !/^[a-f0-9]+$/.test(id)) throw new Error();
      if (index === 1) checkId = id; // Reload is bound to the original session.
      const replies = [];
      if (rounds === 1) {
        replies.push(...await Promise.all(ports.map(port => proof(port, id))));
      } else {
        for (const port of ports) {
          if (!active() || document.hidden) throw new Error();
          replies.push(await proof(port, id));
        }
      }
      if (!active()) throw new Error();
      const proofs = replies.map(reply => reply.value ?? null);
      route = [via, ...ports.filter((_, i) => proofs[i])];
      if (index === rounds) {
        observations = replies.map(reply => reply.reason);
        return {challenge, proofs, recover:true};
      }
      if (document.hidden) throw new Error();
      turn = move(await ask('/check/finish', {challenge, proofs, next_round:true}, route));
    }
  }

  // Only authenticated ciphertext and its MAC occupy the current history
  // entry. The server sees a digest, never the local observations.
  const encode = text => new TextEncoder().encode(text);
  const hex = bytes => Array.from(new Uint8Array(bytes), n => n.toString(16).padStart(2, '0')).join('');
  const sha = bytes => crypto.subtle.digest('SHA-256', bytes);
  const derive = role => sha(encode('pwb-reach-v1\0reload-' + role + '\0' + report.challenge));
  function entry() {
    const key = globalThis.navigation?.currentEntry?.key;
    if (!key || !navigationType) throw new Error();
    return encode(location.origin + '/check\0' + key);
  }
  const fingerprint = async packet => hex(await sha(new Uint8Array([...entry(), ...packet])));
  const validHash = value => typeof value === 'string' && value.length === 64 && /^[a-f0-9]+$/.test(value);

  async function seal(sent) {
    if (savedAttempt === sent) return;
    try {
      const key = await crypto.subtle.importKey('raw', await derive('aes'), 'AES-GCM', false, ['encrypt']);
      const iv = crypto.getRandomValues(new Uint8Array(12));
      const plain = JSON.stringify({checkId, via, order, ports, rounds, report, observations, sent, wallDeadline,
                                    until:performance.timeOrigin + deadline});
      const data = await crypto.subtle.encrypt({name:'AES-GCM', iv, additionalData:entry()}, key, encode(plain));
      const packet = new Uint8Array([...iv, ...new Uint8Array(data)]);
      const auth = await crypto.subtle.importKey('raw', await derive('auth'),
        {name:'HMAC', hash:'SHA-256'}, false, ['sign']);
      const scope = checkId + ':' + [via, ...ports].join(',') + ':' + await fingerprint(packet);
      const tag = hex(await crypto.subtle.sign('HMAC', auth, encode(scope)));
      if (!active()) return;
      history.replaceState({packet, tag}, '');
      savedAttempt = sent;
    } catch {
      // Web Crypto or history can be unavailable. Keep the in-memory retry.
      forget();
    }
  }

  async function restore({packet, tag}) {
    state = 'restoring';
    render();
    timer = setTimeout(stop, 12000);
    try {
      if (!(packet instanceof Uint8Array) || packet.length < 29 || packet.length > 1024 ||
          !validHash(tag)) throw new Error();
      const digest = await fingerprint(packet);
      const start = now(), wall = Date.now();
      const reply = await exchange('/check/resume', {digest, tag});
      const ms = reply.remaining_ms;
      if (!validHash(reply.key) || !Number.isInteger(ms) || ms <= 0 || ms > 12000 ||
          typeof reply.committed !== 'boolean') throw new Error();
      const raw = Uint8Array.from(reply.key.match(/../g), pair => parseInt(pair, 16));
      const key = await crypto.subtle.importKey('raw', raw, 'AES-GCM', false, ['decrypt']);
      const plain = await crypto.subtle.decrypt({name:'AES-GCM', iv:packet.slice(0, 12),
        additionalData:entry()}, key, packet.slice(12));
      const data = JSON.parse(new TextDecoder().decode(plain));
      // The listener list can be empty after a committed reply was lost.
      // Restored ports are for display only. Never call prepare() on reload.
      const known = [data.via, ...data.ports];
      const same = ports.length === data.ports.length && [own, ...ports].every(port => known.includes(port));
      if (!(ports.length ? same : reply.committed) ||
          !Number.isFinite(data.until) || !Number.isFinite(data.wallDeadline)) throw new Error();
      deadline = Math.min(data.until - performance.timeOrigin, start + ms);
      wallDeadline = Math.min(data.wallDeadline, wall + ms);
      if (!active() || remaining() > 12000) throw new Error();
      clearTimeout(timer);
      checkId = data.checkId;
      ({via, order, ports} = data);
      // This page has just been loaded again from its own port.
      route = [...new Set([own, via, ...order])];
      rounds = data.rounds;
      report = data.report;
      observations = data.observations;
      savedAttempt = attempted = data.sent;
      restored = true;
      state = attempted ? 'retry' : 'ready';
      tick();
    } catch {
      stop();
    }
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
      const {port, result} = await ask('/check/finish', report, route, request.signal);
      route = [port];
      return result;
    } catch (error) {
      // The next tap may use every port, also one that gave no proof.
      route = [...new Set([...route, ...order])];
      if (active() && (error instanceof TypeError || error instanceof TemporaryFailure ||
          (request.signal.aborted && error.name === 'AbortError'))) {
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
      restored = false;
      if (report.recover) {
        if (!document.hidden) await seal(true);
        if (!active()) throw new Error();
        if (document.hidden) {
          await seal(attempted);
          if (!active()) throw new Error();
          state = attempted ? 'retry' : 'ready';
          return;
        }
      }
      const result = await submit();
      if (result === null) return;
      if (result.confirmed !== true || !active()) throw new Error();
      const {challenge, proofs} = report;
      if (ports.length) {
        results = shown().map(port => ({port, reason:observations[ports.indexOf(port)]}));
        // Release the listeners early. A lost receipt cannot undo the
        // confirmed result or extend the original reply deadline.
        exchange('/check/received', {challenge, proofs}, route[0]).catch(() => {});
      }
      state = !proofs?.includes(null) ? 'success' :
        order.length && observations[ports.indexOf(order[0])] ? 'mainMissing' : 'partial';
    } catch {
      state = failure();
    } finally {
      if (!canSend()) {
        forget();
        report = null;
        observations = [];
        if (timer !== undefined) clearTimeout(timer);
        timer = undefined;
      }
      render();
    }
  }

  function listed(text, limit) {
    const list = text.split(',').map(Number);
    if (list.length > limit || new Set(list).size !== list.length || list.join(',') !== text ||
        list.some(port => !Number.isInteger(port) || port < 1024 || port > 65535)) throw new Error();
    return list;
  }

  document.addEventListener('DOMContentLoaded', () => {
    const {ports:extra, order:all} = id('scope').dataset ?? {};
    try {
      if (extra) ports = listed(extra, 2);
      if (all) order = listed(all, 3);
      if (ports.includes(own) || (order.length &&
          (!order.includes(own) || !ports.length || others(own).join() !== ports.join()))) throw new Error();
      // An old link for another set of ports must not start this check.
      if (ticket && linked.length && linked.join() !== order.join()) throw new Error();
    } catch {
      ports = [];
      order = [];
      stop();
    }
    id('language').value = navigator.language.toLowerCase().startsWith('ru') ? 'ru' : 'en';
    id('language').addEventListener('change', render);
    if (ports.length) {
      id('rounds').value = '1';
      id('rounds').addEventListener('change', render);
    }
    id('check').addEventListener('click', check);
    if (saved && !controller.signal.aborted) restore(history.state);
    else render();
  });
})();
"""
