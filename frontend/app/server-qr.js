// Reject oversized images before the browser allocates the decoded bitmap.
async function serverQrImage(file) {
  if (!file || !file.size || file.size > 8 * 1024 * 1024) return false;
  const type = typeof file.type === 'string' ? file.type.toLowerCase() : '';
  if (type && !['image/png', 'image/jpeg', 'image/webp'].includes(type)) return false;
  const bytes = new DataView(await file.slice(0, 256 * 1024).arrayBuffer());
  const fits = (w, h) => w && h && w <= 8192 && h <= 8192 && w * h <= 16000000;
  if (bytes.byteLength < 24) return false;
  // Detect by magic bytes because drag-and-drop or clipboard items can omit MIME type.
  if (bytes.getUint32(0) === 0x89504e47 && bytes.getUint32(4) === 0x0d0a1a0a && bytes.getUint32(12) === 0x49484452) {
    return (!type || type === 'image/png') && fits(bytes.getUint32(16), bytes.getUint32(20));
  }
  if (bytes.getUint16(0) === 0xffd8) {
    if (type && type !== 'image/jpeg') return false;
    for (let pos = 2; pos + 9 <= bytes.byteLength;) {
      if (bytes.getUint8(pos++) !== 0xff) break;
      while (pos < bytes.byteLength && bytes.getUint8(pos) === 0xff) pos++;
      if (pos + 8 > bytes.byteLength) break;
      const tag = bytes.getUint8(pos++), size = bytes.getUint16(pos);
      if (size < 2 || tag === 0xda) break;
      if ([0xc0, 0xc1, 0xc2].includes(tag)) return fits(bytes.getUint16(pos + 5), bytes.getUint16(pos + 3));
      pos += size;
    }
    return false;
  }
  if (bytes.getUint32(0) === 0x52494646 && bytes.getUint32(8) === 0x57454250) {
    if (type && type !== 'image/webp') return false;
    const chunk = bytes.getUint32(12);
    if (chunk === 0x56503858 && bytes.byteLength >= 30) {
      const w = 1 + (bytes.getUint8(24) | (bytes.getUint8(25) << 8) | (bytes.getUint8(26) << 16));
      const h = 1 + (bytes.getUint8(27) | (bytes.getUint8(28) << 8) | (bytes.getUint8(29) << 16));
      return fits(w, h);
    }
    if (chunk === 0x56503820 && bytes.byteLength >= 30 &&
        bytes.getUint8(23) === 0x9d && bytes.getUint8(24) === 0x01 && bytes.getUint8(25) === 0x2a) {
      return fits(bytes.getUint16(26, true) & 0x3fff, bytes.getUint16(28, true) & 0x3fff);
    }
    if (chunk === 0x5650384c && bytes.byteLength >= 25 && bytes.getUint8(20) === 0x2f) {
      const b0 = bytes.getUint8(21), b1 = bytes.getUint8(22), b2 = bytes.getUint8(23), b3 = bytes.getUint8(24);
      const w = 1 + (b0 | ((b1 & 0x3f) << 8));
      const h = 1 + ((b1 >> 6) | (b2 << 2) | ((b3 & 0x0f) << 10));
      return fits(w, h);
    }
  }
  return false;
}

function setupServerQr(el, isSubscription) {
  const box = el('qr-read'), field = el('text'), file = el('qr-file'), video = el('qr-video');
  const camera = el('qr-camera'), stop = el('qr-stop'), status = el('qr-status');
  const message = key => {
    status.dataset.i18n = key ? 'workspace.serverQr.' + key : '';
    status.textContent = key ? t(status.dataset.i18n) : '';
  };
  let detector, run = 0, deadline, frame;
  const idleMessage = () => !detector ? 'unsupported' : camera.hidden ? 'noCamera' : '';
  function close() {
    run++;
    clearTimeout(deadline);
    clearTimeout(frame);
    video.srcObject?.getTracks().forEach(track => track.stop());
    video.srcObject = null;
    video.hidden = stop.hidden = true;
    camera.disabled = file.disabled = false;
    message(idleMessage());
  }
  function finish(key) {
    close();
    message(key);
  }
  function begin() {
    close();
    camera.disabled = file.disabled = true;
    stop.hidden = false;
    message('reading');
    deadline = setTimeout(() => finish('timeout'), 30000);
    return run;
  }
  function accept(codes) {
    const raw = codes.length === 1 && codes[0]?.rawValue;
    const link = typeof raw === 'string' && raw.length <= 16384 ? raw.trim() : '';
    const server = /^(?:vless|vmess|trojan|ssr?|snell|(?:hysteria2|hy2)(?:\+realm(?:\+http)?)?|hysteria|tuic|wireguard|wg|awg|amneziawg|naive(?:\+(?:https|quic))?|anytls|mierus?|tt|socks5?h?|https?|ssh):\/\/.+$/i;
    if (!link || /[\s\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/u.test(link) ||
        !(isSubscription(link) || server.test(link))) return finish('invalid');
    close();
    // Only fill the existing form. A QR code must never start an import or a connection.
    const before = field.value.slice(0, field.selectionStart);
    const after = field.value.slice(field.selectionEnd);
    const prefix = before && !before.endsWith('\n') ? '\n' : '';
    const suffix = after && !after.startsWith('\n') ? '\n' : '';
    const insert = prefix + link + suffix;
    // setRangeText does not enforce the same limit as typing or pasting.
    if (before.length + insert.length + after.length > field.maxLength) {
      status.dataset.i18n = 'workspace.unblock.err.tooMany';
      status.textContent = t(status.dataset.i18n);
      return;
    }
    field.setRangeText(insert, field.selectionStart, field.selectionEnd, 'end');
    field.dispatchEvent(new Event('input', {bubbles: true}));
    field.focus();
    message('ready');
  }
  async function read(image) {
    box.open = true;
    if (!detector) return finish('unsupported');
    const id = begin();
    let bitmap;
    try {
      if (!await serverQrImage(image)) {
        if (id === run) finish('size');
        return;
      }
      if (id !== run) return;
      bitmap = await createImageBitmap(image);
      if (id !== run) return;
      const codes = await detector.detect(bitmap);
      if (id === run) accept(codes);
    } catch {
      if (id === run) finish('invalid');
    } finally { bitmap?.close(); }
  }
  async function scan(id) {
    try {
      const codes = await detector.detect(video);
      if (id !== run) return;
      if (codes.length) accept(codes);
      else frame = setTimeout(() => scan(id), 250);
    } catch {
      if (id === run) finish('cameraFailed');
    }
  }
  camera.addEventListener('click', async () => {
    const id = begin();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: 'environment'}, audio: false});
      if (id !== run) return stream.getTracks().forEach(track => track.stop());
      video.srcObject = stream;
      video.hidden = false;
      // Wait for the camera frame source.
      await video.play();
      if (id === run) scan(id);
    } catch {
      if (id === run) finish('cameraFailed');
    }
  });
  stop.addEventListener('click', close);
  file.addEventListener('change', () => {
    const image = file.files[0];
    file.value = '';
    if (image) read(image);
  });
  const form = el('add');
  for (const kind of ['paste', 'dragover', 'drop']) form.addEventListener(kind, event => {
    const data = event.clipboardData || event.dataTransfer;
    if (!Array.from(data?.types || []).includes('Files')) return;
    event.preventDefault();
    if (kind === 'dragover') {
      form.classList.add('ob-qr-drop');
      return;
    }
    form.classList.remove('ob-qr-drop');
    read(data.files.length === 1 ? data.files[0] : null);
  });
  form.addEventListener('dragleave', event => {
    if (!form.contains(event.relatedTarget)) form.classList.remove('ob-qr-drop');
  });
  box.addEventListener('toggle', () => {
    if (!box.open) close();
    else if (!status.textContent) message(idleMessage());
  });
  field.addEventListener('input', event => { if (event.isTrusted) close(); });
  form.addEventListener('submit', close);
  document.addEventListener('visibilitychange', () => { if (document.hidden) close(); });
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'unblock') close(); });
  window.addEventListener('pagehide', close);
  const disable = () => {
    detector = null;
    el('qr-tools').hidden = true;
    camera.hidden = true;
    message('unsupported');
  };
  try {
    if (typeof BarcodeDetector !== 'function') disable();
    else {
      detector = new BarcodeDetector({formats: ['qr_code']});
      el('qr-tools').hidden = false;
      camera.hidden = !navigator.mediaDevices?.getUserMedia;
      if (camera.hidden) message('noCamera');
      if (typeof BarcodeDetector.getSupportedFormats === 'function') {
        BarcodeDetector.getSupportedFormats().then(formats => {
          if (!Array.isArray(formats) || !formats.includes('qr_code')) {
            close();
            disable();
          }
        }).catch(() => {});
      }
    }
  } catch { disable(); }
  return close;
}
