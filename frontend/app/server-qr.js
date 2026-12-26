// Reject oversized images before the browser allocates the decoded bitmap.
async function serverQrImage(file) {
  if (!file || !file.size || file.size > 8 * 1024 * 1024) return false;
  const bytes = new DataView(await file.slice(0, 256 * 1024).arrayBuffer());
  const fits = (w, h) => w && h && w <= 8192 && h <= 8192 && w * h <= 16000000;
  if (bytes.byteLength < 24) return false;
  if (file.type === 'image/png' && bytes.getUint32(0) === 0x89504e47 &&
      bytes.getUint32(4) === 0x0d0a1a0a && bytes.getUint32(12) === 0x49484452) {
    return fits(bytes.getUint32(16), bytes.getUint32(20));
  }
  if (file.type !== 'image/jpeg' || bytes.getUint16(0) !== 0xffd8) return false;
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

function setupServerQr(el, isSubscription) {
  const box = el('qr-read'), field = el('text'), file = el('qr-file'), video = el('qr-video');
  const camera = el('qr-camera'), stop = el('qr-stop'), status = el('qr-status');
  const message = key => {
    status.dataset.i18n = key ? 'workspace.serverQr.' + key : '';
    status.textContent = key ? t(status.dataset.i18n) : '';
  };
  let detector, run = 0, deadline, frame;
  function close() {
    run++;
    clearTimeout(deadline);
    clearTimeout(frame);
    video.srcObject?.getTracks().forEach(track => track.stop());
    video.srcObject = null;
    video.hidden = stop.hidden = true;
    camera.disabled = file.disabled = false;
    message('');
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
    const server = /^(?:vless|vmess|trojan|ssr?|(?:hysteria2|hy2)(?:\+realm(?:\+http)?)?|hysteria|tuic|wireguard|wg|anytls|mierus?|socks5?h?|https?|ssh):\/\/.+$/i;
    if (!link || /[\s\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/u.test(link) ||
        !(isSubscription(link) || server.test(link))) return finish('invalid');
    close();
    // Only fill the existing form. A QR code must never start an import or a connection.
    field.setRangeText(link, field.selectionStart, field.selectionEnd, 'end');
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
    if (!data?.types.includes('Files')) return;
    event.preventDefault();
    if (kind !== 'dragover') read(data.files.length === 1 ? data.files[0] : null);
  });
  box.addEventListener('toggle', () => { if (!box.open) close(); });
  field.addEventListener('input', close);
  form.addEventListener('submit', close);
  document.addEventListener('visibilitychange', () => { if (document.hidden) close(); });
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'unblock') close(); });
  window.addEventListener('pagehide', close);
  try {
    detector = new BarcodeDetector({formats: ['qr_code']});
    el('qr-tools').hidden = false;
    camera.hidden = !navigator.mediaDevices?.getUserMedia;
    if (camera.hidden) message('noCamera');
  } catch { message('unsupported'); }
  return close;
}
