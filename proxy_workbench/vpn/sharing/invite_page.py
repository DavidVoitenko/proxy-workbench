"""HTTPS recipient assets. The landing document contains only public installation notes."""
from __future__ import annotations

from functools import lru_cache
import html
from importlib.resources import files
import json

from proxy_workbench.base import project_sign


def page(*, guides=None) -> bytes:
    if guides is None:
        return project_sign.sign(_PAGE).encode('utf-8')
    data = html.escape(json.dumps(guides, ensure_ascii=False, separators=(',', ':')))
    return project_sign.sign(_PAGE).replace('id="guide"', f'id="guide" data-guides="{data}"').encode('utf-8')


@lru_cache(maxsize=1)
def script() -> bytes:
    # As in telegram_profile, serve only the self-contained encoder from
    # the packaged UI. Never load the dashboard on the recipient origin.
    ui = files('proxy_workbench').joinpath('ui')
    encoder = guide = delivery = ''
    try:
        app = ui.joinpath('app.js').read_text(encoding='utf-8')
        start = app.index('function makeQR(')
        encoder = app[start:app.index('\n}', start) + 2]
    except (OSError, ValueError):
        pass  # The original link still works without the QR.
    try:
        desktop = ui.joinpath('device-invite.js').read_text(encoding='utf-8')
        start = desktop.index('function familyGuide(')
        guide = desktop[start:desktop.index('\n  }', start) + 4]
        start = desktop.index('function inviteDelivery(')
        delivery = desktop[start:desktop.index('\n  }', start) + 4]
    except (OSError, ValueError):
        pass  # Keep the built-in platform hints.
    return ('\n'.join((encoder, guide, delivery, _SCRIPT))).encode('utf-8')


def stylesheet() -> bytes:
    return _STYLE.encode('utf-8')


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="color-scheme" content="dark">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; connect-src 'self'; script-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'">
<title>Proxy Workbench</title>
<script src="/invite.js"></script>
<link rel="stylesheet" href="/invite.css">
</head>
<body>
<main>
<header>
  <strong>Proxy Workbench</strong>
  <select id="language" aria-label="Language / Язык" autocomplete="off">
    <option value="en">English</option><option value="ru">Русский</option>
  </select>
</header>
<h1 data-text="title">Set up a subscription</h1>
<p data-text="intro"></p>
<noscript>Enable JavaScript to activate the invitation. Для активации нужен JavaScript.</noscript>
<section id="setup">
  <div class="choices">
    <label><span data-text="phone"></span>
      <select id="platform" autocomplete="off">
        <option value="android">Android</option><option value="ios">iOS</option>
        <option value="linux">Linux</option>
      </select>
    </label>
    <label><span data-text="client"></span>
      <select id="client" autocomplete="off">
        <option value="auto" data-text="auto"></option>
        <option value="sing-box">sing-box</option><option value="clash">Clash</option>
        <option value="hiddify">Hiddify · Android</option>
        <option value="manual" data-text="manual"></option>
      </select>
    </label>
  </div>
  <p id="guide"></p>
  <div id="sources" class="actions"></div>
  <details id="transfer" hidden>
    <summary data-text="transfer"></summary>
    <p data-text="scan"></p>
    <div id="code"></div>
    <button id="print" type="button" data-text="print"></button>
  </details>
  <button id="claim" type="button" class="primary" data-text="activate" disabled></button>
</section>
<button id="resumeFile" type="button" data-text="resumeFile" hidden></button>
<button id="stopWait" type="button" data-text="stopWait" hidden></button>
<p id="status" role="status" aria-live="polite"></p>
<section id="actions" hidden>
  <p id="format"></p>
  <p id="steps"></p>
  <button id="check" type="button" data-text="check"></button>
  <p class="note" data-text="scope"></p>
  <p id="ack" role="status"></p>
  <div class="actions">
    <button id="open" class="primary" type="button" data-text="open" hidden></button>
    <button id="copy" type="button" data-text="copy"></button>
  </div>
  <details id="startup" hidden>
    <summary data-text="startup"></summary>
    <p data-text="startupHelp"></p>
    <p id="startupRisk" data-text="startupRisk"></p>
    <button id="download" type="button" data-text="download" aria-describedby="startupRisk"></button>
    <p id="fileStatus" role="status"></p>
  </details>
  <p id="finish" data-text="finish"></p>
  <div id="pictures"></div>
  <p class="note" data-text="lifetime"></p>
  <button id="clear" type="button" data-text="clear"></button>
</section>
<section id="connection" hidden>
  <button id="review" type="button" data-text="review" aria-controls="reviewSteps" aria-expanded="false"></button>
  <div id="reviewSteps" hidden>
    <p id="profileResult"></p>
    <p id="delivery" role="status"></p>
    <p data-text="reviewHelp"></p>
    <div class="actions">
      <button id="works" type="button" data-text="works"></button>
      <button id="trouble" type="button" data-text="trouble"></button>
    </div>
    <p id="verdict" role="status"></p>
  </div>
</section>
</main>
</body>
</html>
"""


_SCRIPT = r"""(() => {
  'use strict';
  function localHost(host) {
    const parts = host.split('.');
    if (parts.length !== 4 || parts.some(p => !/^[0-9]{1,3}$/.test(p) ||
        Number(p) > 255 || String(Number(p)) !== p)) return false;
    const [a, b] = parts.map(Number);
    return a === 10 || (a === 172 && b >= 16 && b <= 31) ||
      (a === 192 && b === 168) || host === '127.0.0.1';
  }
  const fragment = /^#(inv_[A-Za-z0-9_-]{43})(?:~(sing-box|clash|links|base64))?$/;
  function invitation() {
    if (location.protocol !== 'https:' || !localHost(location.hostname) ||
        location.pathname !== '/invite' || location.search) return [];
    return fragment.exec(location.hash)?.slice(1) || [];
  }
  // Only an installation hint. Import and verification use the claimed
  // profile kind, even if a forwarded fragment carried a different hint.
  let [ticket = '', suggestedKind = ''] = invitation();
  const valid = Boolean(ticket);
  history.replaceState(null, '', '/invite');

  const messages = {
    en: {
      delivery: {
        unavailable: "Status unavailable. Route use is unconfirmed.",
        sent: "The server sent a profile outside the page check. Client receipt and import are unconfirmed.",
        unchanged: "HTTP 304 returned no file. Client receipt and import are unconfirmed.",
        waiting: "Client receipt is unconfirmed. Refresh the subscription in the app.",
        active: "Link active until",
        running: "Local port running.",
        paused: "Local port paused.",
        stopped: "Local port stopped.",
        unknown: "Local port status unknown.",
        exhausted: "Local port budget exhausted.",
        restricted: "Metering policy blocks local port access.",
        remaining: "Local port bytes remaining",
        noBudget: "Local port allowance unknown.",
        observed: "The local port for this link recorded traffic after activation.",
        unconfirmed: "Route use is unconfirmed.",
        scope: "The meter cannot identify a phone or verify its VPN. Direct connections bypass it.",
      },
      title: 'Set up a subscription',
      installImage: 'Install the app', importImage: 'Import the profile', connectImage: 'Connect',
      ack: 'The owner may have missed this page’s confirmation. Tap Check connection to resend it without downloading the profile again.',
      review: 'Check connection', unchecked: 'Profile availability has not been checked here.',
      reviewHelp: 'In the app, check that the imported profile is selected and connected. Open a familiar page in a new tab and refresh it. Did it load? Your answer stays on this page.',
      works: 'Connected and page loaded', trouble: 'Something went wrong',
      confirmed: 'You confirmed the app status and page load. This does not verify the traffic route.',
      help: 'Check that you imported the expected profile. If the problem persists, tell the owner which step failed. Keep the link and QR code private.',
      intro: 'Activate this one-time invitation only if you trust the sender. Keep the subscription URL private.',
      phone: 'Device', client: 'Client', auto: 'Match the profile', manual: 'Other client',
      transfer: 'Show or print the one-time QR code',
      scan: 'Keep this sheet private. On the agreed network, scan with your phone camera. Stop on certificate warnings. Activate on the phone only, then tap Check subscription. Confirm the import in the matching app. Printing does not extend the deadline. Destroy the sheet after use.',
      print: 'Print or save PDF',
      finish: 'Select the imported profile, review its rules and tap Connect. Check the connection status in the app. This page cannot confirm a VPN connection.',
      signedGuide: 'Signed installation guide · revision',
      noGuide: 'No current signed instructions for this selection. Check with the owner before installing.',
      linux: 'Open Clash YAML in a trusted app such as Clash Verge Rev. For other formats, copy the URL after verification.',
      android: 'On Android, use a compatible client from its official publisher.',
      ios: 'On iPhone or iPad, use a compatible client from the App Store.',
      activate: 'Activate invitation', activating: 'Activating…',
      retry: 'Retry activation', stopWait: 'Stop waiting',
      stopped: 'Stopped waiting. Activation may already have succeeded. Retry once in this tab on the same network within 30 seconds of the first tap.',
      checkStopped: 'Check stopped. Check the subscription again before importing.',
      resumeFile: 'Retry the same file',
      reconnect: 'Connection interrupted. Reconnect to the same network and tap Retry the same file within 30 seconds of starting the download. Keep this tab open.',
      recovering: 'Connection interrupted. Requesting the same file once more…',
      fileStopped: 'Download stopped. Tap Download again to start over.',
      interrupted: 'Connection interrupted. Stay on this network and retry once here within 30 seconds of the first tap. Do not reload.',
      invalid: 'Open the full invitation link sent by the owner.',
      failed: 'Activation failed. Ask the owner to check and revoke the previous access before issuing a new invitation.',
      ready: 'Subscription ready.', format: 'Profile format', links: 'Proxy links', base64: 'Base64 links',
      verify: 'Check the subscription to enable copying and import.',
      install: 'The app registered on this device will receive your private subscription URL. Continue only if you trust that app.',
      startup: 'Automatic exit updates with Mihomo',
      startupHelp: 'For apps that support Mihomo HTTP proxy providers. Import the YAML file as a local profile. Keep certificate checks enabled. Workbench must be reachable for updates.',
      startupRisk: 'The file contains your secret subscription URL. Never share it. Revocation stops updates, but cached exits may still work. Remove the file, profile and cache when you stop using them.',
      download: 'Download private YAML file', confirmFile: 'Save the secret file on this device?',
      downloading: 'Preparing file…', fileReady: 'Check Downloads for pwb-device.yaml and import it in your app.',
      fileFailed: 'Could not download the file. Check the subscription again or contact the owner.',
      openHiddify: 'Open in Hiddify',
      hiddify: 'Use the official Hiddify app on Android with Base64 links. These include HTTPS exits without routing rules.',
      hiddifyMismatch: 'For Hiddify, select Android and request a Base64 invitation. Keep structured profiles in their matching client.',
      openClash: 'Open in Clash', openSingBox: 'Open in sing-box',
      sent: 'Confirm the import in the app. If nothing opens, copy the URL and add a remote profile manually.',
      paste: 'Copy the URL. In a client that supports this format, add a subscription by URL and confirm the import.',
      mismatch: 'The selected client does not match the profile. Choose a matching client or import the URL manually.',
      open: 'Open in app', copy: 'Copy subscription URL', check: 'Check subscription',
      copied: 'URL copied. Paste it only in your chosen client.',
      copyFailed: 'The browser blocked copying. Allow clipboard access and try again.',
      openFailed: 'Could not open the app. Copy the URL to import it manually.',
      checking: 'Checking…', available: 'The subscription profile is available.',
      unavailable: 'Could not verify the full profile. Check your connection and try again. If the owner changed the profile, ask for a new invitation.',
      scope: 'This page checks the entire profile against the activation copy (up to 1 MiB) and tells the owner when it matches. The app downloads it separately. Confirm import and connection in the app.',
      lifetime: 'This page clears the URL and any screenshots after one minute. Copies in the clipboard or app remain.',
      clear: 'Forget URL now', cleared: 'The URL was cleared from this page. Contact the owner if you need another link.'
    },
    ru: {
      delivery: {
        unavailable: "Статус недоступен. Использование маршрута не подтверждено.",
        sent: "Сервер отправил профиль вне проверки на странице. Получение клиентом и импорт не подтверждены.",
        unchanged: "При HTTP 304 файл не передавался. Получение клиентом и импорт не подтверждены.",
        waiting: "Получение клиентом не подтверждено. Обновите подписку в приложении.",
        active: "Ссылка действует до",
        running: "Локальный порт работает.",
        paused: "Локальный порт на паузе.",
        stopped: "Локальный порт остановлен.",
        unknown: "Состояние локального порта неизвестно.",
        exhausted: "Лимит локального порта исчерпан.",
        restricted: "Правила учёта запрещают доступ к локальному порту.",
        remaining: "Остаток на локальном порту в байтах",
        noBudget: "Остаток на локальном порту неизвестен.",
        observed: "После активации локальный порт этой ссылки зафиксировал трафик.",
        unconfirmed: "Использование маршрута не подтверждено.",
        scope: "Счётчик не определяет телефон и не подтверждает работу VPN. Прямые подключения проходят мимо него.",
      },
      title: 'Настройка подписки',
      installImage: 'Установка приложения', importImage: 'Импорт профиля', connectImage: 'Подключение',
      ack: 'Подтверждение сверки могло не дойти до владельца. Нажмите «Проверить подключение», чтобы отправить его снова без загрузки профиля.',
      review: 'Проверить подключение', unchecked: 'Доступность профиля здесь ещё не проверяли.',
      reviewHelp: 'Убедитесь, что в приложении выбран импортированный профиль и виден статус «Подключено». Откройте знакомую страницу в новой вкладке и обновите её. Она загрузилась? Ответ останется на этой странице.',
      works: 'Подключено, страница открылась', trouble: 'Не получилось',
      confirmed: 'Вы подтвердили статус в приложении и загрузку страницы. Маршрут трафика по этим признакам определить нельзя.',
      help: 'Проверьте, тот ли профиль вы импортировали. Если проблема осталась, сообщите владельцу, на каком шаге возникла ошибка. Не пересылайте ссылку и QR-код.',
      intro: 'Активируйте одноразовое приглашение, только если доверяете отправителю. Никому не передавайте ссылку на подписку.',
      phone: 'Устройство', client: 'Приложение', auto: 'По формату профиля', manual: 'Другое приложение',
      transfer: 'Показать или распечатать одноразовый QR-код',
      scan: 'Храните лист в тайне. В согласованной сети отсканируйте код камерой телефона. При предупреждении о сертификате остановитесь. Активируйте приглашение только на телефоне, затем нажмите «Проверить подписку». Подтвердите импорт в подходящем приложении. Печать не продлевает срок. После использования уничтожьте лист.',
      print: 'Распечатать или сохранить PDF',
      finish: 'Выберите импортированный профиль, проверьте его правила и нажмите «Подключить». Посмотрите статус в приложении. Страница не может подтвердить подключение VPN.',
      signedGuide: 'Подписанная инструкция по установке · версия',
      noGuide: 'Для этого выбора нет действующей подписанной инструкции. Перед установкой свяжитесь с владельцем.',
      linux: 'Откройте Clash YAML в доверенном приложении, например Clash Verge Rev. Для остальных форматов скопируйте ссылку после проверки.',
      android: 'На Android установите совместимое приложение из официального источника разработчика.',
      ios: 'На iPhone или iPad установите совместимое приложение из App Store.',
      activate: 'Активировать приглашение', activating: 'Активация…',
      retry: 'Повторить активацию', stopWait: 'Остановить ожидание',
      stopped: 'Ожидание остановлено. Сервер уже мог принять приглашение. В этой вкладке в той же сети можно повторить попытку один раз в течение 30 секунд с первого нажатия.',
      checkStopped: 'Проверка остановлена. Перед импортом снова проверьте подписку.',
      resumeFile: 'Запросить тот же файл',
      reconnect: 'Связь прервалась. Вернитесь в ту же сеть и нажмите «Запросить тот же файл» в течение 30 секунд с начала загрузки. Оставьте вкладку открытой.',
      recovering: 'Связь прервалась. Ещё раз запрашиваем тот же файл…',
      fileStopped: 'Загрузка остановлена. Нажмите кнопку скачивания ещё раз, чтобы загрузить файл заново.',
      interrupted: 'Связь прервалась. В той же сети можно повторить попытку один раз в течение 30 секунд с первого нажатия. Не обновляйте страницу.',
      invalid: 'Откройте полную ссылку на приглашение от владельца.',
      failed: 'Не удалось активировать приглашение. Попросите владельца проверить и отозвать прежний доступ перед выдачей нового приглашения.',
      ready: 'Подписка готова.', format: 'Формат профиля', links: 'Ссылки на прокси', base64: 'Ссылки в Base64',
      verify: 'Для копирования и импорта сначала нажмите «Проверить подписку».',
      install: 'Приложение на этом устройстве получит личную ссылку на подписку. Продолжайте, только если доверяете ему.',
      startup: 'Автообновление выходов в Mihomo',
      startupHelp: 'Для приложений с поддержкой HTTP-провайдеров прокси Mihomo. Импортируйте YAML как локальный профиль. Оставьте проверку сертификатов включённой. Для обновлений нужен доступ к Workbench.',
      startupRisk: 'В файле секретная ссылка на подписку. Не пересылайте его. Отзыв остановит обновления, но сохранённые выходы могут продолжить работу. Когда доступ больше не нужен, удалите файл, профиль и кеш.',
      download: 'Скачать секретный файл YAML', confirmFile: 'Сохранить секретный файл на этом устройстве?',
      downloading: 'Подготовка файла…', fileReady: 'Найдите pwb-device.yaml в загрузках и импортируйте в приложение.',
      fileFailed: 'Не удалось скачать файл. Проверьте подписку ещё раз или обратитесь к владельцу.',
      openHiddify: 'Открыть в Hiddify',
      hiddify: 'Используйте официальное приложение Hiddify для Android и ссылки в Base64. Они содержат HTTPS-выходы без правил маршрутизации.',
      hiddifyMismatch: 'Для Hiddify выберите Android и попросите приглашение в Base64. Профили с правилами открывайте в соответствующем приложении.',
      openClash: 'Открыть в Clash', openSingBox: 'Открыть в sing-box',
      sent: 'Подтвердите импорт в приложении. Если оно не открылось, скопируйте ссылку и добавьте удалённый профиль вручную.',
      paste: 'Скопируйте ссылку. В приложении с поддержкой этого формата добавьте подписку по ссылке и подтвердите импорт.',
      mismatch: 'Выбранное приложение не соответствует формату профиля. Выберите подходящее или импортируйте ссылку вручную.',
      open: 'Открыть в приложении', copy: 'Скопировать ссылку', check: 'Проверить подписку',
      copied: 'Ссылка скопирована. Вставьте её только в выбранное приложение.',
      copyFailed: 'Браузер заблокировал копирование. Разрешите доступ к буферу обмена и повторите попытку.',
      openFailed: 'Не удалось открыть приложение. Скопируйте ссылку для ручного импорта.',
      checking: 'Проверка…', available: 'Профиль подписки доступен.',
      unavailable: 'Не удалось сверить весь профиль. Проверьте соединение и повторите попытку. Если владелец изменил профиль, попросите новое приглашение.',
      scope: 'Страница сверяет весь профиль (до 1 МиБ) с версией на момент активации и сообщает владельцу об успешной сверке. Приложение загружает его отдельно. Импорт и подключение проверьте в приложении.',
      lifetime: 'Через минуту страница скроет ссылку и снимки. Копии в буфере обмена и приложении останутся.',
      clear: 'Забыть ссылку сейчас', cleared: 'Ссылка удалена со страницы. Если нужна новая, обратитесь к владельцу.'
    }
  };
  const id = name => document.getElementById(name);
  const imports = new Map([
    ['sing-box', 'sing-box://import-remote-profile?url='],
    ['clash', 'clash://install-config?url=']
  ]);
  const media = new Map([
    ['sing-box', 'application/json'], ['clash', 'application/yaml'],
    ['links', 'text/plain; charset=utf-8'], ['base64', 'text/plain; charset=us-ascii']
  ]);
  let url = '', kind = '', deadline = 0, timer, checked = false;
  let pending = null, snapshot = null, receipt = null, ackFailed = false;
  let startupAllowed = false, fileStatus = '', blobURL = '', releaseTimer;
  let status = valid ? '' : 'invalid';
  let profileResult = 'unchecked', verdict = '', delivery = null;
  const request = (path, init) => fetch(path, {...options, ...init});
  function reviewStatus() {
    if (!id('connection')) return;
    const text = messages[id('language').value];
    if (id('ack')) id('ack').textContent = receipt && ackFailed ? text.ack : '';
    id('profileResult').textContent = text[profileResult];
    if (id('delivery')) {
      id('delivery').textContent = delivery === 'checking' ? text.checking :
        typeof inviteDelivery === 'function'
          ? inviteDelivery(delivery, key => text.delivery[key], id('language').value)
          : text.delivery.unavailable;
    }
    id('verdict').textContent = verdict ? text[verdict] : '';
  }
  let catalog;
  function currentGuide() {
    // Include time asleep even on devices that pause their monotonic clock.
    return performance.now() < catalog.ttl_ms && Date.now() - performance.timeOrigin < catalog.ttl_ms;
  }
  function showGuide(lang, platform, format) {
    const text = messages[lang];
    const sources = id('sources');
    sources?.replaceChildren();
    function publisher(name, homepage) {
      if (!sources || !ticket || !homepage) return;
      const link = document.createElement('a');
      link.textContent = name;
      link.href = homepage;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      if (catalog) link.addEventListener('click', event => {
        if (!currentGuide()) {
          event.preventDefault();
          update();
        }
      });
      sources.append(link);
    }
    if (catalog) {
      const client = format === 'base64' ? 'hiddify' : format;
      const rows = currentGuide()
        ? catalog.entries.filter(row => row.language === lang && row.platform === platform &&
            (!client || row.client === client)) : [];
      if (!rows.length) return text.noGuide;
      const notes = rows.map(row => {
        const name = row.client === 'sing-box' ? 'sing-box' : row.client === 'hiddify' ? 'Hiddify' :
          platform === 'linux' ? 'Clash Verge Rev' : 'Clash Meta for Android';
        publisher(name, row.url);
        return name + ' · ' + row.note;
      });
      return [text.signedGuide + ' ' + catalog.revision, ...notes].join('\n');
    }
    if (platform === 'android' && (format === 'base64' || format === 'hiddify')) {
      publisher('Hiddify', 'https://hiddify.com/app/How-to-install-Hiddify-app/');
      if (format === 'hiddify') return text.hiddify;
    } else if (format === 'hiddify') return text.hiddifyMismatch;
    if (platform === 'linux') return text.linux;
    if (!format || format === 'sing-box') publisher('sing-box', 'https://sing-box.sagernet.org/');
    if (platform === 'android' && (!format || format === 'clash')) {
      publisher('Clash Meta for Android', 'https://github.com/MetaCubeX/ClashMetaForAndroid');
    }
    return typeof familyGuide === 'function' ? familyGuide(lang, platform, format) : text[platform];
  }
  const controller = new AbortController();
  const options = {mode:'same-origin', credentials:'omit', cache:'no-store', redirect:'error',
                   signal:controller.signal};
  // Claim, profile check and file download are mutually exclusive. Stopping
  // one must leave the page expiry, receipt and delivery requests intact.
  let waiting = null;
  function startWait(after) {
    waiting = new AbortController();
    const button = id('stopWait');
    if (button) {
      id(after).after(button);
      button.hidden = false;
    }
    return waiting.signal;
  }
  function finishWait() {
    waiting = null;
    if (id('stopWait')) id('stopWait').hidden = true;
  }
  function show(key) {
    status = key;
    id('status').textContent = key ? messages[id('language').value][key] : '';
  }
  function canOpen() {
    const platform = id('platform').value;
    if (id('client').value === 'hiddify') {
      return platform === 'android' && kind === 'base64';
    }
    return imports.has(kind) && (platform === 'android' || (platform === 'ios' && kind === 'sing-box') ||
      (platform === 'linux' && kind === 'clash')) &&
      (id('client').value === 'auto' || id('client').value === kind);
  }
  function canDownload() {
    return startupAllowed && kind === 'clash' && checked && canOpen();
  }
  function updateDownload() {
    const section = id('startup');
    if (!section) return;
    section.hidden = !canDownload();
    if (section.hidden) {
      if (fileStatus === 'reconnect') waiting?.abort();
      section.open = false;
      fileStatus = '';
    }
    id('fileStatus').textContent = fileStatus ? messages[id('language').value][fileStatus] : '';
  }
  function releaseFile() {
    clearTimeout(releaseTimer);
    if (blobURL) URL.revokeObjectURL(blobURL);
    blobURL = '';
  }
  async function download(event) {
    const button = id('download');
    if (!event.isTrusted || navigator.userActivation?.isActive === false || document.hidden ||
        button.disabled || !id('startup').open || !active() || !canDownload()) return;
    const text = messages[id('language').value];
    if (!window.confirm(text.startupRisk + '\n\n' + text.confirmFile) || !active()) return;
    button.disabled = id('check').disabled = true;
    const signal = startWait('startup');
    fileStatus = 'downloading';
    updateDownload();
    try {
      const file = await loadProfile(signal, true);
      const profile = JSON.parse(await file.text());
      if (signal.aborted) throw new Error();
      const provider = profile['proxy-providers']?.Approved;
      if ('proxies' in profile || provider?.type !== 'http' ||
          !accept({url:provider.url, kind}) || new URL(provider.url).href !== url) throw new Error();
      if (!active() || !canDownload() || !id('startup').open || document.hidden) return;
      releaseFile();
      const link = document.createElement('a');
      link.download = 'pwb-device.yaml';
      link.href = blobURL = URL.createObjectURL(file);
      link.click();
      releaseTimer = setTimeout(releaseFile, 1000);
      fileStatus = 'fileReady';
    } catch {
      releaseFile();
      fileStatus = signal.aborted ? 'fileStopped' : 'fileFailed';
    } finally {
      finishWait();
      button.disabled = id('check').disabled = false;
      if (['downloading', 'reconnect', 'recovering'].includes(fileStatus)) fileStatus = '';
      updateDownload();
    }
  }
  function update() {
    const lang = id('language').value;
    const text = messages[lang];
    document.documentElement.lang = lang;
    document.title = text.title + ' · Proxy Workbench';
    for (const element of document.querySelectorAll('[data-text]')) element.textContent = text[element.dataset.text];
    if (status === 'interrupted' || status === 'stopped') id('claim').textContent = text.retry;
    const platform = id('platform').value;
    const selected = id('client').value;
    const suggested = selected === 'hiddify' ? selected : kind || (selected === 'auto' ? suggestedKind : selected);
    id('guide').textContent = showGuide(lang, platform, suggested);
    updateDownload();
    reviewStatus();
    if (url) {
      const format = kind === 'sing-box' ? 'sing-box' : kind === 'clash' ? 'Clash' : text[kind];
      id('format').textContent = text.format + ' · ' + format;
      const manual = ['auto', 'manual'].includes(id('client').value);
      const supported = canOpen();
      const mismatch = selected === 'hiddify' ? text.hiddifyMismatch : text.mismatch;
      id('steps').textContent = !checked ? text.verify : supported ? text.install : manual ? text.paste : mismatch;
      id('copy').disabled = !checked;
      const button = id('open');
      button.hidden = !supported;
      button.disabled = !checked || !supported;
      button.textContent = !supported ? text.open : selected === 'hiddify' ? text.openHiddify :
        kind === 'clash' ? text.openClash : text.openSingBox;
    }
    show(status);
  }
  function removeQR() {
    const transfer = id('transfer');
    if (!transfer) return;
    transfer.hidden = true;
    id('code').replaceChildren();
  }
  function prepareQR() {
    const transfer = id('transfer');
    if (!ticket || !transfer || typeof makeQR !== 'function') return;
    // Encode only the original invitation. Never encode a claimed subscription.
    try {
      const svg = makeQR(location.origin + '/invite#' + ticket + (suggestedKind ? '~' + suggestedKind : ''));
      const code = new DOMParser().parseFromString(svg, 'image/svg+xml').documentElement;
      if (code.localName !== 'svg') return;
      id('code').replaceChildren(code);
      id('print').addEventListener('click', () => { if (ticket) window.print(); });
      transfer.hidden = false;
      transfer.open = !/android|iPhone|iPad|iPod/i.test(navigator.userAgent) && !(navigator.maxTouchPoints > 1);
    } catch { removeQR(); }
  }
  function showPictures(pictures) {
    if (!pictures || !id('pictures')) return;
    for (const step of ['installImage', 'importImage', 'connectImage']) {
      const png = pictures[step];
      if (typeof png !== 'string' || png.length > 2796204 || !png.startsWith('iVBORw0KGgo') ||
          !/^[A-Za-z0-9+/]+={0,2}$/.test(png)) continue;
      const figure = document.createElement('figure');
      const caption = document.createElement('figcaption');
      caption.dataset.text = step;
      const image = document.createElement('img');
      image.alt = '';
      image.src = 'data:image/png;base64,' + png;
      figure.append(caption, image);
      id('pictures').append(figure);
    }
  }
  function clear() {
    id('pictures')?.replaceChildren();
    removeQR();
    ticket = suggestedKind = url = kind = '';
    pending = snapshot = receipt = null;
    id('copy').disabled = id('claim').disabled = true;
    checked = startupAllowed = false;
    releaseFile();
    updateDownload();
    id('open').disabled = true;
    clearTimeout(timer);
    controller.abort();
    waiting?.abort();
    finishWait();
    delivery = null;
    if (profileResult === 'checking') profileResult = 'unchecked';
    reviewStatus();
    id('actions').hidden = id('setup').hidden = true;
    show('cleared');
  }
  function active() {
    if (url && Date.now() >= deadline) clear();
    return Boolean(url);
  }
  function accept(result) {
    if (!result || typeof result.url !== 'string' ||
        !media.has(result.kind)) return false;
    const parsed = new URL(result.url);
    const path = parsed.pathname;
    if (parsed.protocol !== 'https:' || parsed.origin !== location.origin ||
        !/^\/sub\/pwg_[A-Za-z0-9_-]{43}$/.test(path)) return false;
    // Compare the original spelling too. URL parsing can silently remove
    // credentials, dot segments, empty query delimiters and whitespace.
    return result.url === location.origin + path ||
      (!location.port && result.url === 'https://' + location.hostname + ':443' + path);
  }
  function validTag(tag) {
    return typeof tag === 'string' && /^"[0-9a-f]{64}"$/.test(tag);
  }
  // Only network failures during fetch or a stream read can initiate a retry.
  // Never reinterpret a refusal, a verification error or a user stop as one.
  class Interrupted extends Error {}
  function readFailed(error) {
    if (error instanceof TypeError) throw new Interrupted();
    throw error;
  }
  function waitForRetry(signal, remaining) {
    const button = id('resumeFile');
    id('stopWait').before(button);
    button.hidden = false;
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(cancel, remaining);
      function finish() {
        clearTimeout(timeout);
        signal.removeEventListener('abort', cancel);
        button.removeEventListener('click', resume);
        button.hidden = true;
      }
      function cancel() {
        finish();
        reject(new Error());
      }
      function resume(event) {
        if (!event.isTrusted || document.hidden || navigator.userActivation?.isActive === false) return;
        finish();
        resolve();
      }
      signal.addEventListener('abort', cancel);
      button.addEventListener('click', resume);
    });
  }
  async function loadProfile(signal, startup = false) {
    const started = Date.now();
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    const key = Array.from(bytes, n => n.toString(16).padStart(2, '0')).join('');
    const headers = {'X-PWB-Invite-Check':'1', 'If-Match':startup ? snapshot.startup : snapshot.profile};
    if (startup) headers['X-PWB-Mihomo-Profile'] = '1';
    async function attempt(action) {
      const response = await request(url, {signal, method:'GET', referrerPolicy:'no-referrer',
        headers:{...headers, 'X-PWB-Refresh':action + ' ' + key}}).catch(readFailed);
      return verifyProfile(response, startup);
    }
    try {
      return await attempt('start');
    } catch (error) {
      function remaining() {
        const elapsed = Date.now() - started;
        if (signal.aborted || !active() || elapsed < 0 || elapsed >= 30000 ||
            (startup && (!canDownload() || !id('startup').open))) throw error;
        return 30000 - elapsed;
      }
      function progress(message) {
        if (!startup) return show(message);
        fileStatus = message;
        updateDownload();
      }
      if (!(error instanceof Interrupted)) throw error;
      const left = remaining();
      // Save the only retry when the phone has lost its network or the
      // browser is in the background. Coming online alone never sends it.
      if (navigator.onLine === false || document.hidden) {
        progress('reconnect');
        await waitForRetry(signal, left);
        remaining();
      }
      if (document.hidden) throw error;
      progress('recovering');
      return attempt('retry');
    }
  }
  async function verifyProfile(response, startup) {
    // Match vpn_subscription._entity_tag over the original bytes. A new
    // body with a matching ETag must also match the independent claim.
    const expected = startup ? snapshot?.startup : snapshot?.profile;
    const length = response.headers.get('Content-Length');
    const size = Number(length);
    if (!active() || response.status !== 200 || response.redirected || response.url !== url ||
        response.headers.get('Content-Type') !== media.get(kind) ||
        response.headers.get('Content-Encoding') || response.headers.get('Content-Range') ||
        !/^[1-9][0-9]*$/.test(length) || size > 1024 * 1024 ||
        !validTag(expected) || response.headers.get('ETag') !== expected ||
        !response.body?.getReader || !globalThis.crypto?.subtle) {
      if (response.body) await response.body.cancel();
      throw new Error();
    }
    const encoder = new TextEncoder();
    const prefix = encoder.encode('pwb-subscription-etag-v1\0' + kind + '\0');
    const payload = new Uint8Array(prefix.length + size);
    payload.set(prefix);
    const reader = response.body.getReader();
    try {
      let offset = prefix.length;
      while (true) {
        const {done, value} = await reader.read().catch(readFailed);
        if (!active()) throw new Error();
        if (done) break;
        if (value.byteLength > payload.length - offset) throw new Error();
        payload.set(value, offset);
        offset += value.byteLength;
      }
      if (offset !== payload.length) throw new Error();
      const token = encoder.encode(new URL(url).pathname.slice(5));
      const key = await crypto.subtle.importKey('raw', token, {name:'HMAC', hash:'SHA-256'}, false, ['verify']);
      const signature = Uint8Array.from(expected.slice(1, -1).match(/../g), hex => parseInt(hex, 16));
      if (!await crypto.subtle.verify('HMAC', key, signature, payload) || !active()) throw new Error();
      // Only a separately confirmed Mihomo download needs a file.
      const bytes = payload.subarray(prefix.length);
      if (startup) return new Blob([bytes], {type:media.get(kind)});
      const challenge = response.headers.get('X-PWB-Page-Challenge');
      if (typeof challenge === 'string' && /^[0-9a-f]{64}$/.test(challenge)) {
        const nonce = Uint8Array.from(challenge.match(/../g), hex => parseInt(hex, 16));
        const signingKey = await crypto.subtle.importKey('raw', nonce, {name:'HMAC', hash:'SHA-256'}, false, ['sign']);
        const proof = await crypto.subtle.sign('HMAC', signingKey, bytes);
        return Array.from(new Uint8Array(proof), n => n.toString(16).padStart(2, '0')).join('');
      }
      return null;
    } finally {
      payload.fill(0);
      await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
  }
  async function acknowledge() {
    if (!receipt || !active()) return;
    const sent = receipt;
    try {
      const reply = await request('/invite/verified', {method:'POST', headers:{'Content-Type':'application/json'},
        referrerPolicy:'same-origin', body:JSON.stringify({receipt:sent})});
      if (sent === receipt && reply.status === 204 && !reply.redirected) receipt = null;
    } catch { /* Leave the receipt in this tab for Check connection. */ }
    if (sent === receipt) ackFailed = true;
    reviewStatus();
  }
  function failClaim() {
    clear();
    show('failed');
  }
  async function activate() {
    const button = id('claim');
    if (button.disabled || controller.signal.aborted || (!ticket && !pending)) return;
    button.disabled = true;
    const retry = Boolean(pending);
    if (!retry) {
      // Only this live document can repeat the POST. Never put its second
      // secret in the fragment, a cookie, browser storage or the QR.
      const bytes = globalThis.crypto?.getRandomValues(new Uint8Array(32));
      const retry_key = bytes && Array.from(bytes, n => n.toString(16).padStart(2, '0')).join('');
      pending = {body:JSON.stringify({ticket, retry_key}), keyed:Boolean(bytes), started:Date.now()};
      ticket = '';
      id('sources')?.replaceChildren();
      removeQR();
      timer = setTimeout(failClaim, 30000);
    }
    const inTime = () => pending && Date.now() >= pending.started && Date.now() - pending.started < 30000;
    if (!inTime()) return failClaim();
    show('activating');
    const signal = !retry && pending.keyed ? startWait('claim') : controller.signal;
    let result;
    try {
      const reply = await fetch('/claim', {...options, signal, method:'POST', headers:{'Content-Type':'application/json'},
                                           referrerPolicy:'same-origin', body:pending.body});
      if (controller.signal.aborted) return;
      if (reply.status !== 200 || reply.redirected) return failClaim();
      result = await reply.json();
      if (signal.aborted) throw new Error();
    } catch {
      if (controller.signal.aborted) return;
      if (retry || !inTime() || !pending.keyed) return failClaim();
      button.disabled = false;
      status = signal.aborted ? 'stopped' : 'interrupted';
      return update();
    } finally {
      finishWait();
    }
    if (controller.signal.aborted) return;
    try {
      if (!inTime() || !accept(result) || !validTag(result.snapshot?.profile) ||
          (result.mihomo_profile === true && !validTag(result.snapshot.startup))) return failClaim();
      snapshot = result.snapshot;
      url = new URL(result.url).href;
      kind = result.kind;
      startupAllowed = result.mihomo_profile === true;
      deadline = pending.started + 60000;
      clearTimeout(timer);
      timer = setTimeout(clear, deadline - Date.now());
      if (pending.keyed) {
        // Receipt can only discard a reply. Lost acknowledgements expire server-side.
        request('/invite/received', {method:'POST', headers:{'Content-Type':'application/json'},
          referrerPolicy:'same-origin', body:pending.body}).catch(() => {});
      }
      pending = null;
      button.hidden = true;
      id('actions').hidden = false;
      if (id('connection')) id('connection').hidden = false;
      showPictures(result.pictures);
      status = 'ready';
      update();
    } catch {
      failClaim();
    }
  }
  document.addEventListener('DOMContentLoaded', () => {
    id('language').value = navigator.language.toLowerCase().startsWith('ru') ? 'ru' : 'en';
    id('platform').value = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
      (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1) ? 'ios' : 'android';
    for (const name of ['language', 'client']) id(name).addEventListener('change', update);
    id('platform').addEventListener('change', () => {
      if (id('platform').value === 'linux' && id('transfer')) id('transfer').open = false;
      update();
    });
    const data = id('guide').dataset?.guides;
    if (data) {
      catalog = JSON.parse(data);
      delete id('guide').dataset.guides;
      // An invitation lasts at most ten minutes. Never extend the signed
      // validity window by waiting for the document to finish loading.
      if (catalog.ttl_ms) {
        catalog.ttl_ms = Math.min(catalog.ttl_ms, 600000);
        setTimeout(() => { catalog = {}; update(); }, Math.max(0, Math.ceil(catalog.ttl_ms - performance.now())));
        document.addEventListener('visibilitychange', update);
      }
    }
    prepareQR();
    update();
    id('claim').disabled = !ticket;
    id('claim').addEventListener('click', activate);
    id('stopWait')?.addEventListener('click', () => waiting?.abort());
    id('clear').addEventListener('click', clear);
    id('download')?.addEventListener('click', download);
    id('startup')?.addEventListener('toggle', () => {
      if (!id('startup').open && fileStatus === 'reconnect') waiting?.abort();
    });
    id('review')?.addEventListener('click', async () => {
      if (delivery === 'checking') return;
      id('reviewSteps').hidden = false;
      id('review').setAttribute('aria-expanded', 'true');
      if (!active()) return reviewStatus();
      acknowledge();
      delivery = 'checking';
      reviewStatus();
      try {
        const reply = await request('/invite/status', {method:'POST', headers:{'Content-Type':'application/json'},
          referrerPolicy:'same-origin', body:JSON.stringify({token:new URL(url).pathname.slice(5)})});
        if (reply.status !== 200 || reply.redirected) throw new Error();
        const result = await reply.json();
        if (active()) delivery = result;
      } catch {
        delivery = null;
      }
      reviewStatus();
    });
    for (const [button, result] of [['works', 'confirmed'], ['trouble', 'help']]) {
      id(button)?.addEventListener('click', () => {
        verdict = result;
        reviewStatus();
      });
    }
    // A second invitation may navigate only the fragment of this spent page.
    // Drop the previous claim and reload the static document. The fragment
    // stays local and the new ticket still needs a separate activation click.
    window.addEventListener('hashchange', () => {
      clear();
      if (fragment.test(location.hash)) {
        location.reload();
      } else {
        history.replaceState(null, '', '/invite');
      }
    });
    window.addEventListener('pagehide', clear, {once:true});
    document.addEventListener('visibilitychange', active);
    id('copy').addEventListener('click', async () => {
      if (!active() || !checked) return;
      try {
        await navigator.clipboard.writeText(url);
        if (active()) show('copied');
      } catch {
        if (active()) show('copyFailed');
      }
    });
    id('open').addEventListener('click', event => {
      if (!event.isTrusted || navigator.userActivation?.isActive === false || document.hidden ||
          !active() || !checked || !canOpen()) return;
      // Use the original user gesture. Never put the secret-bearing URI in
      // an anchor, a web redirect, a history state object or a status message.
      // Clash Verge otherwise uses the last URL component (the token) as the profile name.
      const name = kind === 'sing-box' ? '#Proxy%20Workbench' :
        id('platform').value === 'linux' ? '&name=Proxy%20Workbench' : '';
      try {
        // Hiddify takes a literal HTTPS URL. Use the server's Profile-Title because
        // Hiddify 5.9.15 for Android displays the encoded space in a custom name verbatim.
        location.replace(id('client').value === 'hiddify' ? 'hiddify://import/' + url :
          imports.get(kind) + encodeURIComponent(url) + name);
        if (active()) show('sent');
      } catch { if (active()) show('openFailed'); }
    });
    id('check').addEventListener('click', async () => {
      if (!active() || id('check').disabled) return;
      id('check').disabled = true;
      profileResult = 'checking';
      verdict = '';
      checked = false;
      update();
      show('checking');
      const signal = startWait('check');
      try {
        const proof = await loadProfile(signal);
        if (signal.aborted) throw new Error();
        if (!active()) return;
        receipt = proof;
        ackFailed = false;
        acknowledge();
        checked = true;
        profileResult = 'available';
        update();
        show(profileResult);
      } catch {
        if (active()) {
          profileResult = signal.aborted ? 'checkStopped' : 'unavailable';
          reviewStatus();
          show(profileResult);
        }
      } finally {
        finishWait();
        id('check').disabled = false;
      }
    });
  });
})();
"""


_STYLE = """
:root { color-scheme: dark; background: #080c12 }
* { box-sizing: border-box }
[hidden] { display: none !important }
body {
  margin: 0; padding: 1rem; color: #f9fcfb; background: #080c12;
  font: 1rem/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
}
main { margin: 3vh auto; max-width: 34rem; background: #0f1622; border: 1px solid #263546;
       border-radius: 16px; padding: clamp(1rem, 4vw, 2rem); overflow-wrap: anywhere }
header, .choices, .actions { display: flex; flex-wrap: wrap; align-items: center; gap: .75rem }
header { justify-content: space-between }
header strong { color: #34d399 }
h1 { font-size: 1.65rem; line-height: 1.2; margin-bottom: .75rem }
p { margin: .75rem 0 }
label { flex: 1 1 12rem; min-width: 0 }
label span { display: block; font-weight: 600; margin-bottom: .25rem }
button, select { font: inherit; color: inherit; padding: .65rem .85rem; background: #162032;
                 border: 1px solid #64748b; border-radius: 8px; min-height: 46px; max-width: 100% }
label select, #claim, .actions button { width: 100% }
button { cursor: pointer; font-weight: 600 }
button.primary { color: white; background: #047857; border-color: #047857 }
button:disabled { opacity: .58; cursor: default }
:focus-visible { outline: 3px solid #34d399; outline-offset: 3px }
.note { color: #acbebd; font-size: .94rem }
footer { color: #acbebd; font-size: .8rem; margin-top: 2rem }
footer small { font-size: inherit }
html:lang(ru) footer [lang=en], html:lang(en) footer [lang=ru] { display: none }
footer a { color: inherit; display: inline-block; padding: .4rem 0 }
#guide { white-space: pre-line }
#status { font-weight: 600 }
#status:empty { display: none }
#pictures figure { margin: 1rem 0 }
#pictures img { max-width: 100%; height: auto }
#transfer { margin-bottom: 1rem }
#transfer summary, #startup summary { cursor: pointer; font-weight: 600 }
#code svg { background: white; border-radius: 12px; display: block; width: min(100%, 352px); height: auto; margin: auto }
@media print {
  body, main { color: black; background: white }
  #transfer button, #claim, #stopWait, #resumeFile, #actions, #connection, header select, footer { display: none !important }
  #transfer { break-inside: avoid }
}
"""
