(() => {
  'use strict';
  const label = key => uiLabel('vpn.' + key);
  let current;

  // Shared with /invite.js. Sources match mobile.ios1 / mobile.android1
  // and the import handlers documented in docs/vpn/vpn-share-tls.md.
  function familyGuide(lang, platform, kind) {
    const ru = lang === 'ru';
    const android = platform === 'android';
    const source = android ? 'Google Play' : 'App Store';
    const sing = 'sing-box · ' + source + ' · sing-box.sagernet.org';
    const clash = 'Clash Meta for Android · github.com/MetaCubeX/ClashMetaForAndroid';
    const fallback = android
      ? (ru ? 'Если магазина нет, попросите владельца помочь с проверенным комплектом Android (mobile-kit).'
            : 'If the store is unavailable, ask the owner for help with a verified Android mobile-kit.')
      : (ru ? 'Если приложения нет в магазине, сверьтесь с сайтом проекта и владельцем. Не устанавливайте неизвестные профили.'
            : 'If the app is missing from the store, consult the project site and the owner. Avoid unknown profiles.');
    if (!kind) {
      return (ru ? 'До активации уточните формат у владельца и установите приложение. ' :
                   'Ask the owner for the format and install the app before activation. ') +
        sing + (android ? '. Clash YAML · ' + clash : '') + '. ' + fallback;
    }
    if (kind === 'sing-box' || (kind === 'clash' && android)) {
      return (kind === 'sing-box' ? sing : clash) + '. ' + fallback;
    }
    if (android && kind === 'base64') {
      return (ru
        ? 'Ссылки Base64 не содержат правил маршрутизации. Установите Hiddify из Google Play или с сайта hiddify.com. Для импорта выберите «Hiddify · Android». '
        : 'Base64 links come without routing rules. Install Hiddify from Google Play or hiddify.com. Choose Hiddify · Android to import in the app. ') + fallback;
    }
    return ru
      ? 'Для этого формата нет подтверждённого приложения в справочнике. Уточните совместимость у владельца или попросите приглашение для sing-box.'
      : 'The guide has no confirmed app for this format. Check compatibility with the owner or ask for a sing-box invitation.';
  }

  // The desktop and the claim page render exactly the same evidence.
  function inviteDelivery(report, message, lang) {
    if (!report || !Number.isFinite(report.expires_at) || report.expires_at <= 0 ||
        !['sent', 'unchanged', 'waiting'].includes(report.reply) ||
        !['running', 'paused', 'stopped', 'unknown', 'exhausted', 'restricted'].includes(report.port)) {
      return message('unavailable');
    }
    const until = new Date(report.expires_at * 1000).toLocaleString(lang);
    const allowance = Number.isSafeInteger(report.remaining) && report.remaining >= 0
      ? message('remaining') + ' ' + report.remaining.toLocaleString(lang) + '.'
      : message('noBudget');
    return [message(report.reply), message('active') + ' ' + until + '.', message(report.port),
      allowance, message(report.observed === true ? 'observed' : 'unconfirmed'), message('scope')].join(' ');
  }

  window.pwbInviteDelivery = report => inviteDelivery(report, key => uiLabel('inviteDelivery.' + key),
    document.documentElement.lang || 'en');

  window.pwbInviteAttention = row => {
    const gap = row.refresh_gap;
    if (!Number.isSafeInteger(gap?.hours) || gap.hours < 1) return '';
    const days = gap.hours >= 24;
    const age = new Intl.NumberFormat(document.documentElement.lang || 'en', {
      style:'unit', unit:days ? 'day' : 'hour', unitDisplay:'long'
    }).format(days ? Math.floor(gap.hours / 24) : gap.hours);
    const warning = uiLabel(gap.first ? 'inviteProgress.firstGap' : 'inviteProgress.refreshGap', {age});
    const action = uiLabel('inviteProgress.refreshAction', {check:uiLabel('inviteProgress.check')});
    const review = row.exit_checks?.unavailable ? label('reviewExits') + ' · ' + row.grant.id.slice(-8) : '';
    return [row.device_name, warning + ' ' + action, review].filter(Boolean).join(' · ');
  };

  // The recipient may speak a different language from the owner.
  const guides = {
    en: {
      title: 'Proxy Workbench · One-time invitation',
      review: 'Tap Check connection on the invitation page. Confirm the app status and page load yourself. Your answer stays on the page.',
      installImage: 'Install the app', importImage: 'Import the profile', connectImage: 'Connect',
      qr: 'Scan once to activate this device',
      format: 'Profile format', links: 'Proxy links', base64: 'Base64 links',
      activateBy: 'Scan now. Aim to activate by',
      duration: 'The QR code lasts up to {n} min from issue.',
      subscription: 'The original subscription expires on',
      short: 'Printing does not extend the deadline. If the code expires or was already used, ask the owner for a new invitation.',
      connect: 'Join the network agreed with the owner. Ask them to keep Workbench open. Stop if your device displays a certificate warning.',
      signed: 'Signed installation guide · revision',
      validUntil: 'Guide valid until',
      noGuide: 'No current signed instructions for this selection. Check with the owner before installing.',
      scan: 'Scan the QR code with the camera on the receiving device.',
      linux: 'Open Clash YAML in a trusted app such as Clash Verge Rev. For other formats, copy the URL after verification.',
      linuxScan: 'On Linux, read the QR code locally or ask the owner for the same private link. Open it on this computer and select Linux.',
      android: 'On Android, use the phone camera to scan the code. Install the matching client only from its official publisher.',
      ios: 'On iPhone or iPad, scan with Camera and tap the link. Get a compatible client from the App Store.',
      activate: 'Check the sender. Choose your device and tap Activate invitation, then Check subscription. This checks access to the profile only.',
      clash: 'Tap Open in Clash. Verify the app name and confirm the import in the app.',
      singBox: 'Tap Open in sing-box. Verify the app name and confirm the import in the app.',
      manual: 'Within one minute of activation, tap Copy subscription URL. Paste it into a compatible client as a remote profile and confirm the import.',
      finish: 'Select the new profile, review its settings and tap Connect. Check the connection status in the app. If you need help, contact the owner without forwarding this code.',
      private: 'Keep this sheet and PDF private. Delete or shred them after activation.',
      credentials: 'The profile contains login details. Never share the profile or its URL.',
      revoke: 'If a copy is lost, ask the owner to revoke access immediately. Revocation stops future downloads but cannot erase saved copies.',
      rotate: 'Ask the owner to change any exposed credentials as well.'
    },
    ru: {
      title: 'Proxy Workbench · Разовое приглашение',
      review: 'На странице приглашения нажмите «Проверить подключение». Подтвердите статус в приложении и загрузку страницы. Ответ останется на странице.',
      installImage: 'Установка приложения', importImage: 'Импорт профиля', connectImage: 'Подключение',
      qr: 'Отсканируйте один раз для активации устройства',
      format: 'Формат профиля', links: 'Ссылки на прокси', base64: 'Ссылки в Base64',
      activateBy: 'Отсканируйте сразу. Постарайтесь активировать до',
      duration: 'QR-код действует до {n} мин с момента выдачи.',
      subscription: 'Первоначальный срок подписки истекает',
      short: 'Печать не продлевает срок. Если код истёк или уже использован, попросите владельца прислать новое приглашение.',
      connect: 'Подключитесь к сети, о которой договорились с владельцем. Попросите его оставить Workbench открытым. При предупреждении о сертификате остановитесь.',
      signed: 'Подписанная инструкция по установке · версия',
      validUntil: 'Инструкция действует до',
      noGuide: 'Для этого выбора нет действующей подписанной инструкции. Перед установкой уточните порядок у владельца.',
      scan: 'Отсканируйте QR-код камерой устройства получателя.',
      linux: 'Откройте Clash YAML в доверенном приложении, например Clash Verge Rev. Для остальных форматов скопируйте ссылку после проверки.',
      linuxScan: 'В Linux считайте QR-код локально или попросите у владельца ту же личную ссылку. Откройте её на этом компьютере и выберите Linux.',
      android: 'На Android отсканируйте код камерой телефона. Установите подходящее приложение из официального источника разработчика.',
      ios: 'На iPhone или iPad отсканируйте код «Камерой» и нажмите на ссылку. Установите подходящее приложение из App Store.',
      activate: 'Убедитесь, что знаете отправителя. Выберите устройство, нажмите «Активировать приглашение», затем «Проверить подписку». Проверка покажет только доступность профиля.',
      clash: 'Нажмите «Открыть в Clash». Сверьте название приложения и подтвердите импорт в нём.',
      singBox: 'Нажмите «Открыть в sing-box». Сверьте название приложения и подтвердите импорт в нём.',
      manual: 'В течение минуты после активации нажмите «Скопировать ссылку». Вставьте её в подходящее приложение как адрес удалённого профиля и подтвердите импорт.',
      finish: 'Выберите новый профиль, проверьте настройки и нажмите «Подключить». Посмотрите статус в приложении. Если нужна помощь, свяжитесь с владельцем, не пересылая код.',
      private: 'Храните лист и PDF в тайне. После активации удалите файл и уничтожьте распечатку.',
      credentials: 'В профиле есть данные для входа. Никому не передавайте профиль и ссылку на него.',
      revoke: 'Если копия потерялась, сразу попросите владельца отозвать доступ. Отзыв остановит новые загрузки, но не удалит сохранённые копии.',
      rotate: 'Попросите владельца также сменить раскрытые данные для входа.'
    }
  };

  function validInvite(link, minutes) {
    if (typeof link !== 'string' || !Number.isInteger(minutes) || minutes < 1 || minutes > 10) return false;
    // Do not let URL normalization accept alternate numeric forms, credentials or extra fields.
    const match = /^https:\/\/(\d{1,3}(?:\.\d{1,3}){3}):([1-9]\d{0,4})\/invite#inv_[A-Za-z0-9_-]{43}$/.exec(link);
    if (!match || match[0] !== link || Number(match[2]) > 65535) return false;
    const octets = match[1].split('.');
    if (octets.some(part => Number(part) > 255 || String(Number(part)) !== part)) return false;
    const [a, b] = octets.map(Number);
    return a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || match[1] === '127.0.0.1';
  }

  function invitationQR(doc, link, title) {
    // Only the existing local QR encoder supplies markup. No URL in text, attributes or navigation.
    const template = doc.createElement('template');
    template.innerHTML = makeQR(link);
    const qr = template.content.firstElementChild;
    if (qr?.localName !== 'svg') throw new Error();
    qr.setAttribute('width', '352');
    qr.setAttribute('height', '352');
    qr.setAttribute('role', 'img');
    qr.setAttribute('aria-label', title);
    return qr;
  }

  function sheet(doc, link, minutes) {
    const qr = invitationQR(doc, link, label('inviteQR'));
    const heading = doc.createElement('h3');
    heading.textContent = label('inviteQR');
    const hint = doc.createElement('p');
    hint.textContent = label('inviteScan');
    const expiry = doc.createElement('p');
    expiry.textContent = label('inviteExpiry') + ' · ' + minutes;
    return [heading, qr, hint, expiry];
  }

  function choice(key, id, entries, value) {
    const wrapper = document.createElement('label');
    const caption = document.createElement('span');
    caption.textContent = label(key);
    const select = document.createElement('select');
    select.id = id;
    select.autocomplete = 'off';
    for (const [code, name] of entries) {
      const option = document.createElement('option');
      option.value = code;
      option.textContent = name;
      select.append(option);
    }
    select.value = value;
    wrapper.append(caption, select);
    return {wrapper, select};
  }

  // Only these exact addresses may become links, even if the local response is malformed.
  const singBoxSite = 'https://sing-box.sagernet.org/';
  const publishers = new Map([
    ['android/sing-box', ['sing-box', singBoxSite]],
    ['ios/sing-box', ['sing-box', singBoxSite]],
    ['android/clash', ['Clash Meta for Android', 'https://github.com/MetaCubeX/ClashMetaForAndroid']],
    ['android/hiddify', ['Hiddify', 'https://hiddify.com/app/How-to-install-Hiddify-app/']],
    ['linux/clash', ['Clash Verge Rev', null]]
  ]);

  function installation(catalog, lang, platform, format) {
    const text = guides[lang];
    if (catalog === null) {
      return {note:platform === 'linux' ? text.linux : familyGuide(lang, platform, format)};
    }
    const client = format === 'base64' ? 'hiddify' : format;
    const row = catalog?.entries?.find(item => item?.language === lang &&
      item.platform === platform && item.client === client);
    const publisher = publishers.get(platform + '/' + client);
    if (!publisher || typeof row?.note !== 'string' || row.url !== publisher[1]) return {note:text.noGuide};
    const [name, url] = publisher;
    return {note:text.signed + ' ' + catalog.revision + '. ' + name + ' · ' + row.note,
      url, expires:catalog.expires_at * 1000};
  }

  function printGuide(doc, link, minutes, deadline, expires, format, credentials, language, platform, catalog) {
    const lang = language === 'ru' ? 'ru' : 'en';
    const text = guides[lang];
    const linux = platform === 'linux';
    const device = linux ? 'Linux' : platform === 'android' ? 'Android' : 'iPhone / iPad';
    const formatName = new Map([
      ['sing-box', 'sing-box'], ['clash', 'Clash'], ['links', text.links], ['base64', text.base64]
    ]).get(format);
    const date = new Intl.DateTimeFormat(lang === 'ru' ? 'ru-RU' : 'en-GB', {
      timeZone:'UTC', year:'numeric', month:'short', day:'numeric',
      hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23'
    });
    const timestamp = time => date.format(time) + ' UTC';
    const node = (tag, content) => {
      const element = doc.createElement(tag);
      element.textContent = content;
      return element;
    };
    const method = format === 'sing-box' && !linux ? text.singBox :
      format === 'clash' && platform !== 'ios' ? text.clash : text.manual;
    const guide = installation(catalog, lang, platform, format);
    const install = node('li', guide.note);
    if (guide.expires) install.append(' ' + text.validUntil + ' ' + timestamp(guide.expires) + '.');
    if (guide.url) {
      // Keep the full address visible on paper.
      const publisher = node('a', guide.url);
      publisher.href = guide.url;
      publisher.rel = 'noopener noreferrer';
      publisher.target = '_blank';
      install.append(doc.createElement('br'), publisher);
    }
    const scan = linux ? text.linuxScan : catalog === null ? text[platform] : text.scan;
    const steps = doc.createElement('ol');
    steps.append(node('li', text.connect), install);
    for (const step of [scan, text.activate, method, text.finish, text.review]) {
      steps.append(node('li', step));
    }
    const details = [text.title, device];
    if (formatName) details.push(text.format + ' · ' + formatName);
    const times = node('p', text.activateBy + ' ' + timestamp(deadline) + '. ' + text.duration.replace('{n}', minutes));
    if (expires) times.append(doc.createElement('br'), node('span', text.subscription + ' ' + timestamp(expires) + '.'));
    const warning = node('p', text.revoke + (credentials ? ' ' + text.rotate : ''));
    doc.documentElement.lang = lang;
    doc.title = text.title;
    doc.body.replaceChildren(node('h3', details.join(' · ')), invitationQR(doc, link, text.qr), times,
      node('p', text.short), steps, node('strong', text.private + (credentials ? ' ' + text.credentials : '')), warning);
    return install;
  }

  async function readStep(doc, file, caption) {
    if (!['image/png', 'image/jpeg'].includes(file.type) || !file.size || file.size > 5 * 1024 * 1024) {
      throw new Error();
    }
    const image = doc.createElement('img');
    image.alt = caption;
    image.src = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reader.onabort = reject;
      reader.readAsDataURL(file);
    });
    const signature = file.type === 'image/png' ? 'data:image/png;base64,iVBORw0KGgo' : 'data:image/jpeg;base64,/9j/';
    if (!image.src.startsWith(signature)) throw new Error();
    await image.decode();
    return image;
  }

  // Re-encode just the visible pixels so no filenames, EXIF or other source metadata travel.
  async function pictureCopy(file) {
    const image = await readStep(document, file, '');
    const scale = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
    const png = canvas.toDataURL('image/png').split(',')[1];
    if (!png || atob(png).length > 2 * 1024 * 1024) throw new Error();
    return png;
  }

  async function prepareStep(doc, file, caption) {
    const image = await readStep(doc, file, caption);
    const scale = Math.min(1, 420 / image.naturalWidth, 520 / image.naturalHeight);
    image.width = Math.round(image.naturalWidth * scale);
    image.height = Math.round(image.naturalHeight * scale);
    const figure = doc.createElement('figure');
    const title = doc.createElement('figcaption');
    title.textContent = caption;
    figure.append(title, image);
    return figure;
  }

  window.pwbDeviceInvite = (container, link, minutes, details) => {
    const {format, issuedAt, expiresAt, credentials} = details || {};
    current?.();
    // A delayed owner status request must not restart the QR lifetime.
    const created = Number.isFinite(issuedAt) && issuedAt > 0
      ? Math.min(Date.now(), issuedAt * 1000) : Date.now();
    const panel = document.createElement('div');
    const events = new AbortController();
    const options = {signal: events.signal};
    let frame, timer, observer, guideTimer;

    function clearPrint() {
      frame?.contentWindow?.removeEventListener('afterprint', clearPrint);
      frame?.contentDocument?.body?.replaceChildren();
      frame?.remove();
      frame = null;
    }
    function cleanup() {
      if (current !== cleanup) return;
      current = null;
      link = null;
      clearTimeout(timer);
      clearTimeout(guideTimer);
      observer?.disconnect();
      events.abort();
      clearPrint();
      panel.replaceChildren();
      panel.remove();
    }
    current = cleanup;
    container.append(panel);
    window.addEventListener('pagehide', cleanup, options);
    for (const type of ['pwb:tab', 'pwb:language', 'pwb:vault-change', 'pwb:personal-change', 'pwb:provider-change']) {
      document.addEventListener(type, cleanup, options);
    }
    observer = new MutationObserver(() => {
      if (!panel.isConnected || panel.closest('[hidden]')) cleanup();
    });
    for (let node = panel; node; node = node.parentElement) {
      observer.observe(node, {childList:true, attributes:true, attributeFilter:['hidden']});
    }
    // Keep a public format hint in the fragment so the recipient can
    // install a client before spending the ticket. Never send it to the API.
    const hint = ['clash', 'sing-box', 'base64', 'links'].includes(format) ? '~' + format : '';
    try {
      if (!validInvite(link, minutes)) throw new Error();
      panel.append(...sheet(document, link + hint, minutes));
    } catch {
      link = null;
      panel.setAttribute('role', 'alert');
      panel.textContent = label('inviteInvalid');
      timer = setTimeout(cleanup, 60000);
      return cleanup;
    }

    const expires = Number.isFinite(expiresAt) && expiresAt > 0 && expiresAt <= 8640000000000
      ? Math.floor(expiresAt * 1000) : 0;
    const deadline = Math.min(created + minutes * 60000, expires || Infinity);
    function usable() {
      if (current === cleanup && panel.isConnected && !panel.closest('[hidden]') && Date.now() < deadline) return true;
      cleanup();
      return false;
    }
    if (!usable()) return cleanup;
    document.addEventListener('visibilitychange', usable, options);
    window.addEventListener('focus', usable, options);
    const language = choice('invitePrintLanguage', 'invite-print-language',
      [['en', 'English'], ['ru', 'Русский']], document.documentElement.lang.startsWith('ru') ? 'ru' : 'en');
    const platform = choice('invitePrintPlatform', 'invite-print-platform',
      [['android', 'Android'], ['ios', 'iPhone / iPad'], ['linux', 'Linux']], 'android');
    const printHint = document.createElement('p');
    printHint.className = 'hint';
    printHint.textContent = label('invitePrintHint');
    const message = document.createElement('p');
    message.className = 'hint';
    message.setAttribute('role', 'status');
    const buttons = document.createElement('div');
    buttons.className = 'button-row';
    function button(key, action) {
      const control = document.createElement('button');
      control.type = 'button';
      control.className = 'button light';
      control.textContent = label(key);
      control.addEventListener('click', action, options);
      buttons.append(control);
    }
    button('inviteCopy', async () => {
      if (!usable()) return;
      try {
        await navigator.clipboard.writeText(link + hint);
        if (usable()) message.textContent = uiLabel('personal.copied');
      } catch {
        if (usable()) message.textContent = label('inviteFailed');
      }
    });
    const pictures = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = uiLabel('familySteps.choices');
    const warning = document.createElement('p');
    warning.textContent = uiLabel('familySteps.privacy');
    pictures.append(summary, warning);
    const slots = new Map();
    const attach = document.createElement('button');
    const info = document.createElement('p');
    let busy = false, attached = false, sequence = 0;
    function updatePictures() {
      for (const control of [language.select, platform.select, remove, ...slots.values()]) {
        control.disabled = busy || attached;
      }
      attach.disabled = busy || (!attached && ![...slots.values()].some(input => input.files?.length));
      attach.textContent = uiLabel(attached ? 'familySteps.withdraw' : 'familySteps.share');
    }
    for (const [step, caption] of [
      ['installImage', uiLabel('familySteps.install')],
      ['importImage', uiLabel('familySteps.import')],
      ['connectImage', uiLabel('familySteps.connect')]
    ]) {
      const wrapper = document.createElement('label');
      wrapper.textContent = caption;
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/png,image/jpeg';
      input.autocomplete = 'off';
      input.addEventListener('change', () => {
        clearPrint();
        info.textContent = '';
        updatePictures();
      }, options);
      wrapper.append(input);
      pictures.append(wrapper);
      slots.set(step, input);
    }
    function resetPictures() {
      clearPrint();
      for (const input of slots.values()) input.value = '';
      info.textContent = '';
      updatePictures();
    }
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'button light';
    remove.textContent = uiLabel('familySteps.remove');
    remove.addEventListener('click', resetPictures, options);
    pictures.append(remove);
    if (details?.grantId) {
      attach.type = 'button';
      attach.className = 'button light';
      info.setAttribute('role', 'status');
      pictures.append(attach, info);
      attach.addEventListener('click', async () => {
        if (!usable() || attach.disabled) return;
        const sending = !attached;
        if (sending && !window.confirm(uiLabel('familySteps.consent'))) return;
        busy = true;
        updatePictures();
        info.textContent = uiLabel('familySteps.busy');
        let submitted = false;
        try {
          const copies = {};
          if (sending) {
            for (const [step, input] of slots) {
              const file = input.files?.[0];
              if (file) copies[step] = await pictureCopy(file);
              if (!usable()) return;
            }
            if (!Object.keys(copies).length) throw new Error();
          }
          if (!usable()) return;
          submitted = true;
          const result = await api('/api/personal/vpn-preview', {
            action:'invite-pictures', id:details.grantId, ticket:link.split('#')[1],
            confirm_pictures:true, sequence:++sequence, pictures:copies
          });
          if (result?.attached !== sending) throw new Error();
          attached = sending;
          info.textContent = uiLabel(attached ? 'familySteps.attached' : 'familySteps.withdrawn');
        } catch {
          // A lost response can mean a successful upload. Keep withdrawal available.
          attached = submitted;
          info.textContent = uiLabel(submitted ? 'familySteps.uncertain' : 'familySteps.prepareFailed');
        } finally {
          busy = false;
          if (usable()) updatePictures();
        }
      }, options);
    }
    const source = document.createElement('p');
    source.id = 'invite-print-guide';
    source.setAttribute('aria-live', 'polite');
    let catalog = details ? {} : null;
    let read = 0, revision = 0, validThrough = 0;
    function expiredGuide() {
      return catalog?.entries && (Date.now() >= catalog.expires_at * 1000 || performance.now() >= validThrough);
    }
    function showGuide() {
      if (expiredGuide()) catalog = {};
      source.lang = language.select.value;
      const guide = installation(catalog, source.lang, platform.select.value, format);
      source.textContent = guide.note + (guide.url ? ' ' + guide.url : '');
    }
    async function readGuides() {
      const request = ++read;
      const started = performance.now();
      let result;
      try {
        result = await api('/api/personal/vpn-preview', {action:'invite-guides'});
      } catch {
        // An unavailable catalog must not restore built-in publisher advice.
      }
      if (request !== read || !usable()) return;
      clearTimeout(guideTimer);
      const fresh = result?.guides;
      catalog = fresh === null && !revision ? null : {};
      if (Number.isSafeInteger(fresh?.revision) && fresh.revision > 0 && fresh.revision >= revision &&
          Array.isArray(fresh.entries) && Number.isSafeInteger(fresh.expires_at) &&
          Number.isSafeInteger(fresh.ttl_ms) && fresh.ttl_ms > 0) {
        revision = fresh.revision;
        validThrough = started + fresh.ttl_ms;
        catalog = fresh;
        guideTimer = setTimeout(() => { catalog = {}; showGuide(); },
          Math.max(0, Math.min(validThrough - performance.now(), deadline - Date.now())));
      }
      showGuide();
    }
    button('invitePrint', async () => {
      if (!usable()) return;
      clearPrint();
      let target;
      message.textContent = '';
      try {
        // The blank same-origin document has no scripts, stylesheet or dashboard controls.
        target = frame = document.createElement('iframe');
        frame.hidden = true;
        frame.setAttribute('sandbox', 'allow-same-origin allow-modals');
        frame.setAttribute('referrerpolicy', 'no-referrer');
        panel.append(frame);
        const doc = frame.contentDocument;
        const lang = language.select.value;
        const figures = [];
        for (const [step, input] of slots) {
          const file = input.files?.[0];
          if (!file) continue;
          figures.push(await prepareStep(doc, file, guides[lang][step]));
          if (frame !== target || !usable()) return;
        }
        if (details) {
          // Read after image decoding, even if the invitation was opened only moments ago.
          await readGuides();
          if (frame !== target || !usable()) return;
          const install = printGuide(doc, link + hint, minutes, deadline, expires, format, credentials === true,
            lang, platform.select.value, catalog);
          if (expiredGuide()) {
            install.textContent = guides[lang].noGuide;
            showGuide();
          }
        } else {
          doc.documentElement.lang = lang;
          doc.body.replaceChildren(...sheet(doc, link, minutes));
        }
        doc.body.append(...figures);
        if (!usable()) return;
        frame.contentWindow.addEventListener('afterprint', clearPrint, {once:true});
        frame.contentWindow.print();
        usable();
      } catch {
        if (target !== frame) return;
        clearPrint();
        if (usable()) message.textContent = [...slots.values()].some(input => input.files?.length)
          ? uiLabel('familySteps.failed') : label('inviteFailed');
      }
    });
    button('inviteClose', cleanup);
    function refreshGuide() {
      resetPictures();
      showGuide();
    }
    language.select.addEventListener('change', refreshGuide, options);
    platform.select.addEventListener('change', refreshGuide, options);
    updatePictures();
    panel.append(language.wrapper, platform.wrapper, source, printHint, pictures, buttons, message);
    timer = setTimeout(cleanup, Math.max(0, deadline - Date.now()));
    if (details) {
      window.addEventListener('focus', showGuide, options);
      document.addEventListener('visibilitychange', showGuide, options);
      readGuides();
    } else showGuide();
    return cleanup;
  };
})();
