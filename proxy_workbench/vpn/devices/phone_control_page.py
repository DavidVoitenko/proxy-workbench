"""Static HTTPS page for a single recipient. No templates, external assets or storage."""

from proxy_workbench.base.project_sign import sign
from ..sharing.invite_page import stylesheet

__all__ = ('page', 'script', 'stylesheet')


def page() -> bytes:
    return sign(_PAGE).encode('utf-8')


def script() -> bytes:
    return _SCRIPT.encode('utf-8')


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="color-scheme" content="dark">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'">
<title>Proxy Workbench</title>
<script src="/phone.js"></script>
<link rel="stylesheet" href="/phone.css">
</head>
<body>
<main>
<header>
  <strong>Proxy Workbench</strong>
  <select id="language" aria-label="Language / Язык" autocomplete="off">
    <option value="en">English</option><option value="ru">Русский</option>
  </select>
</header>
<h1 id="title">My subscription</h1>
<p id="intro"></p>
<noscript>Enable JavaScript. Включите JavaScript.</noscript>
<div class="actions"><button type="button" class="primary" id="open" disabled>View my access</button></div>
<p id="status" role="status" aria-live="polite"></p>
<section id="details" hidden>
  <p id="expiry"></p>
  <p id="traffic"></p>
  <p id="meter" class="note"></p>
  <p id="limits" class="note"></p>
  <section id="country" hidden>
    <p id="selected"></p>
    <div id="choices" class="actions"></div>
    <p id="countryNote" class="note"></p>
  </section>
  <p id="port" class="note" hidden></p>
  <div class="actions">
    <button type="button" id="refresh"></button>
    <button type="button" id="pause" hidden></button>
    <button type="button" id="resume" hidden></button>
    <button type="button" id="stop" hidden></button>
    <button type="button" id="start" hidden></button>
    <button type="button" id="revoke" hidden></button>
    <button type="button" id="close"></button>
  </div>
</section>
</main>
</body>
</html>
"""


_SCRIPT = r"""(() => {
  'use strict';
  let ticket = location.hash.slice(1);
  const valid = value => typeof value === 'string' && value.length === 43 && /^[A-Za-z0-9_-]+$/.test(value);
  const eligible = location.protocol === 'https:' && location.pathname === '/phone' &&
    !location.search && valid(ticket);
  history.replaceState(null, '', '/phone');
  if (!eligible) ticket = '';

  const messages = {
    en: {
      title: 'My subscription',
      intro: 'Use the one-time QR on the phone that activated the invitation. This page expires within five minutes and cannot control the owner’s computer.',
      open: 'View my access', refresh: 'Refresh usage', revoke: 'Revoke my subscription', close: 'Clear this page',
      pending: 'Contacting the owner’s server…', active: 'Subscription active', readOnly: 'Subscription active · View only',
      expires: 'Subscription expires', total: 'Total', month: 'This month', used: 'Counted', left: 'Remaining', limit: 'Limit',
      unknown: 'Traffic measurement unavailable.',
      meter: 'Only this device’s metered Workbench gateway is counted. Pending usage can include reservations. This is not a provider bill.',
      limits: 'Revocation stops future downloads. It cannot remove a saved profile or credentials from your device.',
      paused: 'This metered port is paused. The time limit continues to run. When your phone permission ends, only the owner can resume the port.',
      running: 'This metered port is open. Pausing affects every program using this port. Other ports and downloaded profiles are unaffected.',
      stop: 'Stop my device port', start: 'Start my device port',
      stopConfirm: 'Turn off this port and disconnect all its users? Your time limit will keep running.',
      startConfirm: 'Turn on the same port with the remaining allowance and all original restrictions?',
      on: 'Device port listening', off: 'Device port stopped', sessionLeft: 'Remaining on this port',
      exhausted: 'A traffic limit has been reached.',
      selected: 'Selected', original: 'Owner’s selection', countryConfirm: 'Use on the next subscription refresh?',
      countryNote: 'Refresh this subscription in your VPN app after choosing. The selection remains when phone permission ends.',
      pause: 'Pause my device port', resume: 'Resume my device port',
      pauseConfirm: 'Pause this port and disconnect all current users of this port? The subscription will stay active.',
      resumeConfirm: 'Resume this same port with the remaining traffic and time limits?',
      confirm: 'Permanently revoke this subscription now? Future downloads will stop. You will need a new invitation from the owner.',
      revoked: 'Subscription revoked. Remove the saved profile and any copies from your device.',
      cleared: 'Page cleared.', expired: 'Phone permission expired. Ask the owner for a new QR.',
      failed: 'Could not confirm the result. Check with the owner before trying again.',
      invalid: 'Use the complete one-time link from the owner.'
    },
    ru: {
      title: 'Моя подписка',
      intro: 'Отсканируйте разовый QR-код на телефоне, с которого активировали приглашение. Страница доступна до пяти минут и не даёт прав управления компьютером владельца.',
      open: 'Показать мой доступ', refresh: 'Обновить расход', revoke: 'Отозвать мою подписку', close: 'Очистить страницу',
      pending: 'Связываемся с сервером владельца…', active: 'Подписка активна', readOnly: 'Подписка активна · Только просмотр',
      expires: 'Срок подписки истекает', total: 'За всё время', month: 'За месяц', used: 'Учтено', left: 'Осталось', limit: 'Лимит',
      unknown: 'Данных о трафике нет.',
      meter: 'Учтён только трафик через шлюз Workbench со счётчиком этого устройства. В расход могут входить зарезервированные байты. Счёт провайдера может отличаться.',
      limits: 'Отзыв остановит новые загрузки. Сохранённый профиль и данные для входа останутся на устройстве.',
      paused: 'Порт со счётчиком на паузе. Отсчёт времени продолжается. После истечения разрешения для телефона возобновить работу порта сможет только владелец.',
      running: 'Порт со счётчиком открыт. Пауза затронет все программы на этом порту. Остальные порты и скачанные профили продолжат работать независимо.',
      stop: 'Выключить мой порт', start: 'Включить мой порт',
      stopConfirm: 'Выключить порт и завершить все подключения к нему? Отсчёт времени продолжится.',
      startConfirm: 'Включить тот же порт с оставшимся лимитом трафика и всеми прежними ограничениями?',
      on: 'Порт устройства принимает подключения', off: 'Порт устройства выключен', sessionLeft: 'Остаток на этом порту',
      exhausted: 'Достигнут лимит трафика.',
      selected: 'Выбрано', original: 'Набор владельца', countryConfirm: 'Применить при следующем обновлении подписки?',
      countryNote: 'После выбора обновите подписку в приложении VPN. Выбор сохранится после окончания разрешения.',
      pause: 'Приостановить мой порт', resume: 'Возобновить работу моего порта',
      pauseConfirm: 'Приостановить порт и завершить все текущие подключения к нему? Подписка останется активной.',
      resumeConfirm: 'Возобновить работу этого же порта с оставшимся лимитом трафика и времени?',
      confirm: 'Безвозвратно отозвать эту подписку сейчас? Загрузка профиля прекратится. Для нового доступа потребуется приглашение владельца.',
      revoked: 'Подписка отозвана. Удалите сохранённый профиль и его копии с устройства.',
      cleared: 'Страница очищена.', expired: 'Разрешение для телефона истекло. Попросите владельца показать новый QR-код.',
      failed: 'Результат не подтверждён. Перед новой попыткой уточните его у владельца.',
      invalid: 'Откройте полную одноразовую ссылку от владельца.'
    }
  };
  const id = name => document.getElementById(name);
  const lang = () => id('language').value === 'ru' ? 'ru' : 'en';
  const controller = new AbortController();
  let proof = '', state = ticket ? '' : 'invalid', data = null, busy = false;
  let deadline = Date.now() + 300000, expiry;
  const code = value => typeof value === 'string' && /^[A-Z]{2}$/.test(value) && value !== 'ZZ';
  function countryLabel(value) {
    if (!value) return messages[lang()].original;
    if (!Intl.DisplayNames) return value;
    const name = new Intl.DisplayNames([lang()], {type:'region'}).of(value);
    return name === value ? value : name + ' (' + value + ')';
  }
  function render() {
    const text = messages[lang()];
    document.documentElement.lang = lang();
    for (const key of ['title','intro','open','refresh','revoke','pause','resume','stop','start','close','meter','limits']) {
      id(key).textContent = text[key];
    }
    id('status').textContent = text[state] || '';
    id('open').hidden = !ticket;
    id('open').disabled = !ticket || busy;
    id('details').hidden = !data;
    id('revoke').hidden = !data?.can_revoke;
    id('limits').hidden = !data?.can_revoke;
    id('pause').hidden = data?.port_paused !== false;
    id('resume').hidden = data?.port_paused !== true;
    id('port').hidden = typeof data?.port_paused !== 'boolean';
    id('port').textContent = id('port').hidden ? '' : text[data.port_paused ? 'paused' : 'running'];
    id('stop').hidden = data?.power?.state !== 'running';
    id('start').hidden = data?.power?.state !== 'stopped' || data.power.exhausted;
    for (const key of ['refresh','pause','resume','stop','start','revoke']) id(key).disabled = busy || !proof;
    id('expiry').textContent = id('traffic').textContent = '';
    id('country').hidden = !data?.country;
    id('selected').textContent = id('countryNote').textContent = '';
    id('choices').replaceChildren();
    if (data?.country) {
      const {selected, available} = data.country;
      id('selected').textContent = text.selected + ' · ' + countryLabel(selected);
      id('countryNote').textContent = text.countryNote;
      for (const value of [...available, null]) {
        const button = document.createElement('button');
        button.type = 'button';
        button.disabled = busy || !proof || selected === value;
        button.textContent = countryLabel(value);
        button.addEventListener('click', event => send(event, 'country', value));
        id('choices').append(button);
      }
    }
    if (!data) return;
    id('expiry').textContent = text.expires + ' · ' + new Date(data.expires_at * 1000).toLocaleString(lang());
    const t = data.traffic;
    const bytes = n => Number(n).toLocaleString(lang()) + (lang() === 'ru' ? ' Б' : ' B');
    if (data.power) {
      id('port').hidden = false;
      const {state, remaining, exhausted} = data.power;
      id('port').textContent = [state === 'running' ? text.on : text.off,
        text.sessionLeft + ' ' + bytes(remaining), exhausted ? text.exhausted : ''].filter(Boolean).join(' · ');
    }
    id('traffic').textContent = t ? [t.period === 'month' ? text.month : text.total,
      text.used + ' ' + bytes(t.accounted), text.limit + ' ' + bytes(t.limit),
      text.left + ' ' + bytes(t.remaining)].join(' · ') : text.unknown;
  }
  function clear(reason) {
    state = reason;
    ticket = proof = '';
    data = null;
    controller.abort();
    clearTimeout(expiry);
    if (id('close')) render();
  }
  window.addEventListener('pagehide', () => clear('cleared'), {once:true});
  function live() {
    if (controller.signal.aborted) return false;
    if (Date.now() < deadline) return true;
    clear('expired');
    return false;
  }
  function expire() {
    clearTimeout(expiry);
    expiry = setTimeout(() => clear('expired'), Math.max(0, deadline - Date.now()));
  }
  async function send(event, operation, value) {
    if (!event.isTrusted || document.hidden || busy || !live()) return;
    const opening = operation === 'open', revoke = operation === 'revoke';
    const portAction = operation === 'pause' || operation === 'resume';
    if (opening ? !ticket : !proof) return;
    if (revoke && (!data?.can_revoke || !window.confirm(messages[lang()].confirm) || !live())) return;
    if (portAction && (data?.port_paused !== (operation === 'resume') ||
        !window.confirm(messages[lang()][operation + 'Confirm']) || !live())) return;
    const powerAction = operation === 'stop' || operation === 'start';
    if (powerAction && (data?.power?.state !== (operation === 'stop' ? 'running' : 'stopped') ||
        (operation === 'start' && data.power.exhausted) ||
        !window.confirm(messages[lang()][operation + 'Confirm']) || !live())) return;
    const choosing = operation === 'country';
    if (choosing && (!data?.country || data.country.selected === value ||
        (value !== null && !data.country.available.includes(value)) ||
        !window.confirm(countryLabel(value) + '\n' + messages[lang()].countryConfirm) || !live())) return;
    const body = opening ? {ticket} : choosing ? {proof,confirm:true,country:value} :
      revoke || portAction || powerAction ? {proof,confirm:true} : {proof};
    ticket = proof = '';
    busy = true;
    state = 'pending';
    render();
    const timeout = setTimeout(() => clear('failed'), 12000);
    try {
      const url = new URL('/phone/' + operation, location.origin);
      const response = await fetch(url, {
        method:'POST', mode:'cors', credentials:'omit', cache:'no-store', redirect:'error',
        referrerPolicy:'no-referrer', signal:controller.signal,
        headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
      });
      if (!live()) return;
      if (response.status !== 200 || response.redirected || response.url !== url.href) throw new Error();
      const result = await response.json();
      if (!live()) return;
      if (revoke) {
        clear(result.revoked === true ? 'revoked' : 'failed');
        return;
      }
      const {country, power} = result;
      if (power !== null && (result.can_revoke || result.port_paused !== null || country !== null ||
          !['running','stopped'].includes(power.state) || typeof power.exhausted !== 'boolean' ||
          !Number.isSafeInteger(power.remaining) || power.remaining < 0)) throw new Error();
      if (powerAction && power?.state !== (operation === 'stop' ? 'stopped' : 'running')) throw new Error();
      if (country !== null && (result.can_revoke || result.port_paused !== null ||
          (country.selected !== null && !code(country.selected)) || !Array.isArray(country.available) ||
          country.available.length > 30 || !country.available.every(code))) throw new Error();
      if (choosing && country?.selected !== value) throw new Error();
      if (!valid(result.proof) || typeof result.can_revoke !== 'boolean' ||
          (result.port_paused !== null && typeof result.port_paused !== 'boolean') ||
          (result.can_revoke && result.port_paused !== null) ||
          (portAction && result.port_paused !== (operation === 'pause')) ||
          !Number.isSafeInteger(result.expires_at) || !Number.isInteger(result.seconds) ||
          result.seconds < 1 || result.seconds > 300) throw new Error();
      proof = result.proof;
      data = {can_revoke:result.can_revoke, expires_at:result.expires_at, traffic:result.traffic,
              port_paused:result.port_paused, country, power};
      state = power || country || data.can_revoke || data.port_paused !== null ? 'active' : 'readOnly';
      deadline = Math.min(deadline, Date.now() + result.seconds * 1000);
      expire();
    } catch {
      if (!controller.signal.aborted) clear('failed');
    } finally {
      clearTimeout(timeout);
      busy = false;
      render();
    }
  }
  document.addEventListener('DOMContentLoaded', () => {
    id('language').value = navigator.language.toLowerCase().startsWith('ru') ? 'ru' : 'en';
    id('language').addEventListener('change', render);
    for (const [key, op] of [['open','open'], ['refresh','status'], ['pause','pause'],
                             ['resume','resume'], ['stop','stop'], ['start','start'], ['revoke','revoke']]) {
      id(key).addEventListener('click', event => send(event, op));
    }
    id('close').addEventListener('click', () => clear('cleared'));
    document.addEventListener('visibilitychange', live);
    if (ticket) expire();
    render();
  });
})();
"""
