// Both the iPhone camera and the scanner inside sing-box take this link. A bare address opens as text.
const importLink = url => 'sing-box://import-remote-profile?url=' + encodeURIComponent(url) + '#Workbench';

function joined(parts) {
  const out = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  return out;
}

function chunk(name, data) {
  const tag = Uint8Array.from(name, c => c.charCodeAt(0));
  let crc = -1;
  for (const b of joined([tag, data])) {
    crc ^= b;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return joined([u32(data.length), tag, data, u32(~crc)]);
}

// The runtime has no CompressionStream. A picture of one bit a pixel is small enough without it.
function stored(data) {
  const parts = [new Uint8Array([0x78, 0x01])];
  for (let at = 0; at < data.length; at += 65535) {
    const part = data.subarray(at, at + 65535), n = part.length;
    parts.push(new Uint8Array([at + n >= data.length ? 1 : 0, n & 255, n >> 8, ~n & 255, (~n >> 8) & 255]), part);
  }
  let a = 1, b = 0;
  for (const x of data) { a = (a + x) % 65521; b = (b + a) % 65521; }
  return joined([...parts, u32(b * 65536 + a)]);
}

function qrPNG(link) {
  const grid = makeQR(link);
  if (!grid) throw Error('no code');
  const size = (grid.length + 8) * 8, stride = size / 8 + 1;
  const pixels = new Uint8Array(size * stride).fill(255);
  for (let y = 0; y < size; y++) {
    pixels[y * stride] = 0;
    const row = grid[(y >> 3) - 4];
    if (row) row.forEach((dark, x) => { if (dark) pixels[y * stride + 5 + x] = 0; });
  }
  return joined([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', new Uint8Array([...u32(size), ...u32(size), 1, 0, 0, 0, 0])),
    chunk('IDAT', stored(pixels)), chunk('IEND', new Uint8Array(0))]);
}
