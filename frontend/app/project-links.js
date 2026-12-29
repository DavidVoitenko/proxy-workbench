// Our addresses outside the program, in one place: the Help screen, the iPhone road and the news of a version
// take them from here. The browser opens an address only when a person presses it. The program itself never
// asks any of these places for anything, and the QR code is drawn here, without the network.
const PROJECT_LINKS = Object.freeze({
  site: 'https://proxyworkbench.com/',
  iphone: 'https://proxyworkbench.com/iphone.html',
  bot: 'https://t.me/ProxyWorkbenchBot',
  channel: 'https://t.me/ProxyWorkbench',
  github: GITHUB_PROJECT,
  youtube: 'https://www.youtube.com/@ProxyWorkbench',
  tiktok: 'https://www.tiktok.com/@proxyworkbench',
  instagram: 'https://www.instagram.com/proxyworkbench/',
});
// The site has the iPhone page in every language of the program. Its Chinese page is called zh-CN.
const IPHONE_PAGES = new Set('ru uk de es fr it ja ko pl pt tr zh ar fa ur hi bn id vi kk uz az my'.split(' '));

function projectAddress(name, code = lang) {
  const address = PROJECT_LINKS[name];
  if (name !== 'iphone' || !IPHONE_PAGES.has(code)) return address;
  return address.replace(/\.html$/, `.${code === 'zh' ? 'zh-CN' : code}.html`);
}

function projectQrSvg(text) {
  // The small encoder of the kit holds 62 bytes. A longer address gets no code rather than a cut one.
  if (new TextEncoder().encode(text).length > 62) return '';
  const {size, grid} = PWKit.encodeQrMatrix(text);
  const side = size + 4;
  let dark = '';
  grid.forEach((row, y) => row.forEach((cell, x) => { if (cell === 1) dark += `M${x + 2} ${y + 2}h1v1h-1z`; }));
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${side} ${side}" shape-rendering="crispEdges">` +
    `<path fill="#fff" d="M0 0h${side}v${side}H0z"/><path d="${dark}"/></svg>`;
}

function fillProjectLinks(root = document) {
  for (const link of root.querySelectorAll('a[data-project-link]')) {
    link.href = projectAddress(link.dataset.projectLink);
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
  }
  for (const box of root.querySelectorAll('[data-project-qr]')) {
    const address = projectAddress(box.dataset.projectQr), svg = projectQrSvg(address);
    if (box.dataset.address === address) continue;
    box.dataset.address = address;
    if (!svg) { box.replaceChildren(); continue; }
    const image = new Image();
    image.alt = uiLabel('links.qrAlt');
    image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    box.replaceChildren(image);
  }
}
fillProjectLinks();
document.addEventListener('pwb:language', () => {
  for (const image of document.querySelectorAll('[data-project-qr] img')) image.alt = uiLabel('links.qrAlt');
  fillProjectLinks();
});
