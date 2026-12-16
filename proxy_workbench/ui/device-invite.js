(() => {
  'use strict';
  const label = key => uiLabel('vpn.' + key);
  let current;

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

  function sheet(doc, link, minutes) {
    // Only the existing local QR encoder supplies markup. No URL in text, attributes or navigation.
    const template = doc.createElement('template');
    template.innerHTML = makeQR(link);
    const qr = template.content.firstElementChild;
    if (qr?.localName !== 'svg') throw new Error();
    qr.setAttribute('width', '352');
    qr.setAttribute('height', '352');
    qr.setAttribute('role', 'img');
    qr.setAttribute('aria-label', label('inviteQR'));
    const heading = doc.createElement('h3');
    heading.textContent = label('inviteQR');
    const hint = doc.createElement('p');
    hint.textContent = label('inviteScan');
    const expiry = doc.createElement('p');
    expiry.textContent = label('inviteExpiry') + ' · ' + minutes;
    return [heading, qr, hint, expiry];
  }

  window.pwbDeviceInvite = (container, link, minutes) => {
    current?.();
    const panel = document.createElement('div');
    const events = new AbortController();
    const options = {signal: events.signal};
    let frame, timer, observer;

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
    try {
      if (!validInvite(link, minutes)) throw new Error();
      panel.append(...sheet(document, link, minutes));
    } catch {
      link = null;
      panel.setAttribute('role', 'alert');
      panel.textContent = label('inviteInvalid');
      timer = setTimeout(cleanup, 60000);
      return cleanup;
    }

    const deadline = Date.now() + minutes * 60000;
    function usable() {
      if (current === cleanup && panel.isConnected && Date.now() < deadline) return true;
      cleanup();
      return false;
    }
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
        await navigator.clipboard.writeText(link);
        if (usable()) message.textContent = uiLabel('personal.copied');
      } catch {
        if (usable()) message.textContent = label('inviteFailed');
      }
    });
    button('invitePrint', () => {
      if (!usable()) return;
      clearPrint();
      try {
        // The blank same-origin document has no scripts, stylesheet, URL or dashboard controls.
        frame = document.createElement('iframe');
        frame.hidden = true;
        frame.setAttribute('sandbox', 'allow-same-origin allow-modals');
        frame.setAttribute('referrerpolicy', 'no-referrer');
        panel.append(frame);
        const doc = frame.contentDocument;
        doc.documentElement.lang = document.documentElement.lang;
        doc.title = label('inviteQR');
        doc.body.replaceChildren(...sheet(doc, link, minutes));
        frame.contentWindow.addEventListener('afterprint', clearPrint, {once:true});
        frame.contentWindow.print();
      } catch {
        clearPrint();
        if (usable()) message.textContent = label('inviteFailed');
      }
    });
    button('inviteClose', cleanup);
    panel.append(buttons, message);
    timer = setTimeout(cleanup, minutes * 60000);
    return cleanup;
  };
})();
