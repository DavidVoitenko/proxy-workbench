// Round flags for every page. Windows draws no flag signs, it shows two letters instead, so the
// application brings simple drawings of its own. unblock.js uses the same ones.

function flagShape(tag, attributes) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

const flagColors = {w: '#f5f7f8', r: '#d8232f', b: '#1d3f94', g: '#128a4a', y: '#f7c325', k: '#17191c', l: '#6fb7e8', o: '#f08a24', n: '#0d2350', m: '#8a1538'};
// Stripes: `h` across, `v` upright, with the share of each. `x` is a Nordic cross: ground, cross, inner cross.
const flagTable = 'NL:h:rwb RU:h:wbr DE:h:kry PL:h:wr UA:h:by AT:h:rwr HU:h:rwg BG:h:wgr EE:h:bkw LT:h:ygr LV:h:mwm:212 LU:h:rwl AM:h:rbo ID:h:rw MC:h:rw SI:h:wbr SK:h:wbr RS:h:rbw ' +
  'HR:h:rwb AZ:h:lrg IR:h:gwr IN:h:owg TH:h:rwbwr:11211 CO:h:ybr:211 EC:h:ybr:211 BO:h:ryg AR:h:lwl ES:h:ryr:121 EG:h:rwk VE:h:ybr YE:h:rwk UZ:h:lwg BY:h:rg:21 LI:h:br SG:h:rw SY:h:rwk IQ:h:rwk ' +
  'FR:v:bwr IT:v:gwr IE:v:gwo BE:v:kyr RO:v:byr MD:v:byr MX:v:gwr PE:v:rwr NG:v:gwg CA:v:rwr:121 MT:v:wr PT:v:gr:23 PK:v:wg:13 GT:v:lwl ' +
  'MM:h:ygr GH:h:ryg ET:h:gyr KE:h:krg:121 LY:h:rkg:121 SD:h:rwk:111 JO:h:kwg KW:h:gwr PS:h:kwg LB:h:rwr:121 HN:h:lwl NI:h:lwl SV:h:bwb CR:h:bwrwb:11211 ' +
  'PY:h:rwb LA:h:rbr:121 KH:h:brb:121 TJ:h:rwg GA:h:gyb SL:h:gwl BF:h:rg AO:h:rk MU:h:rbyg MG:h:rg NE:h:owg GM:h:rbg CU:h:bwbwb PR:h:rwrwr UY:h:wbwbw OM:h:wrg:111 BA:h:by SM:h:wl HT:h:br ' +
  'ML:v:gyr GN:v:ryg SN:v:gyr CI:v:owg CM:v:gry TD:v:byr AF:v:krg MN:v:rbr AD:v:byr BH:v:wr:12 QA:v:wm:12 DZ:v:gw VA:v:yw ' +
  'KG:d:ry MK:d:ry SO:s:lw SE:x:by FI:x:wb DK:x:rw NO:x:rwb IS:x:bwr CH:c:rw GE:c:wr JP:d:wr KR:d:wr KZ:d:ly PW:d:ly BD:d:gr TR:s:rw TN:s:rw VN:s:ry CN:s:ry MA:s:rg HK:s:rw AL:s:rk SA:s:gw';
const flagRows = new Map(flagTable.split(' ').map(row => {
  const [code, kind, colors, shares] = row.split(':');
  return [code, {kind, colors: [...colors].map(sign => flagColors[sign]), shares: shares ? [...shares].map(Number) : null}];
}));
function flagStar(x, y, r, fill) {
  const points = Array.from({length: 10}, (_, at) => {
    const angle = -Math.PI / 2 + at * Math.PI / 5, far = at % 2 ? r * 0.4 : r;
    return `${(x + Math.cos(angle) * far).toFixed(2)},${(y + Math.sin(angle) * far).toFixed(2)}`;
  }).join(' ');
  return flagShape('polygon', {points, fill});
}
/** A flag in a circle of the size of its box. A country without a drawing shows its letters. */
function drawFlag(code) {
  const svg = flagShape('svg', {viewBox: '0 0 32 32', 'aria-hidden': 'true'}), add = (tag, attrs) => svg.append(flagShape(tag, attrs));
  const {w, r, b, y, n, g} = flagColors, row = flagRows.get(code);
  const bar = (x, top, width, height, fill) => add('rect', {x, y: top, width, height, fill});
  if (row && 'hv'.includes(row.kind)) {
    const shares = row.shares || row.colors.map(() => 1), sum = shares.reduce((a, c) => a + c, 0);
    let at = 0;
    row.colors.forEach((fill, index) => {
      const part = shares[index] * 32 / sum;
      if (row.kind === 'h') bar(0, at, 32, part + .3, fill); else bar(at, 0, part + .3, 32, fill);
      at += part;
    });
    if (code === 'CA') add('path', {d: 'M16 8.5l1.6 3.2 1.9-.9-.7 4 2.3-1.9.5 1.3 2.3-.4-1 2.3 1 .7-4.2 3.2.4 1.5-3.4-.5V24h-1.4v-3.5l-3.4.5.4-1.5-4.2-3.2 1-.7-1-2.3 2.3.4.5-1.3 2.3 1.9-.7-4 1.9.9z', fill: r});
    if (code === 'SG') { add('circle', {cx: 9, cy: 8, r: 4.2, fill: w}); add('circle', {cx: 10.8, cy: 8, r: 4, fill: r}); }
    if (code === 'PT') add('circle', {cx: 12.8, cy: 16, r: 5, fill: y});
    if (code === 'IN') add('circle', {cx: 16, cy: 16, r: 3.6, fill: 'none', stroke: b, 'stroke-width': 1.4});
    if (code === 'PK') { add('circle', {cx: 20, cy: 16, r: 6.4, fill: w}); add('circle', {cx: 22, cy: 14.6, r: 5.6, fill: g}); }
  } else if (row?.kind === 'x') {
    const [ground, cross, inner] = row.colors;
    bar(0, 0, 32, 32, ground); bar(9, 0, 7, 32, cross); bar(0, 12.5, 32, 7, cross);
    if (inner) { bar(11, 0, 3, 32, inner); bar(0, 14.5, 32, 3, inner); }
  } else if (row?.kind === 'c') { bar(0, 0, 32, 32, row.colors[0]); bar(13, 6, 6, 20, row.colors[1]); bar(6, 13, 20, 6, row.colors[1]); }
  else if (row?.kind === 'd') {
    bar(0, 0, 32, 32, row.colors[0]); add('circle', {cx: 16, cy: 16, r: 7.4, fill: row.colors[1]});
    if (code === 'KR') add('path', {d: 'M8.6 16a7.4 7.4 0 0 0 14.8 0 3.7 3.7 0 0 0-7.4 0 3.7 3.7 0 0 1-7.4 0z', fill: b});
  } else if (row?.kind === 's') {
    bar(0, 0, 32, 32, row.colors[0]);
    if (code === 'TR' || code === 'TN') { add('circle', {cx: 13.5, cy: 16, r: 7, fill: w}); add('circle', {cx: 15.4, cy: 16, r: 5.6, fill: r}); svg.append(flagStar(21, 16, 3.4, w)); }
    else if (code === 'CN') svg.append(flagStar(11, 13, 5.6, y), flagStar(19.5, 7.6, 1.9, y), flagStar(22.6, 11, 1.9, y), flagStar(22.4, 15.6, 1.9, y), flagStar(19.2, 19, 1.9, y));
    else svg.append(flagStar(16, 16.6, 8, row.colors[1]));
  } else if (code === 'US') {
    for (let at = 0; at < 7; at++) bar(0, at * 32 / 7, 32, 32 / 7 + .2, at % 2 ? w : r);
    bar(0, 0, 17, 18.3, n);
    for (const [x, top] of [[6, 7], [12.5, 7], [6, 13], [12.5, 13]]) svg.append(flagStar(x, top, 1.9, w));
  } else if (code === 'GB' || code === 'AU' || code === 'NZ') {
    bar(0, 0, 32, 32, n);
    const part = flagShape('g', code === 'GB' ? {} : {transform: 'scale(.56)'}), line = (d, stroke, width) => part.append(flagShape('path', {d, stroke, 'stroke-width': width}));
    line('M0 0 32 32M32 0 0 32', w, 6); line('M0 0 32 32M32 0 0 32', r, 2.2); line('M16 0v32M0 16h32', w, 10); line('M16 0v32M0 16h32', r, 5.6);
    svg.append(part);
    if (code !== 'GB') svg.append(flagStar(9, 25, 3, w), flagStar(24, 9, 2, w), flagStar(24, 25, 2, w), flagStar(20, 16, 2, w), flagStar(28, 15, 2, w));
  } else if (code === 'BR') { bar(0, 0, 32, 32, g); add('path', {d: 'M16 5 29 16 16 27 3 16z', fill: y}); add('circle', {cx: 16, cy: 16, r: 5.4, fill: b}); }
  else if (code === 'CZ' || code === 'PH') { bar(0, 0, 32, 16, code === 'CZ' ? w : b); bar(0, 16, 32, 16, r); add('path', {d: 'M0 0v32l17-16z', fill: code === 'CZ' ? b : w}); }
  else if (code === 'IL') { bar(0, 0, 32, 32, w); bar(0, 5, 32, 4, b); bar(0, 23, 32, 4, b); add('path', {d: 'M16 10.6l4.7 8.1h-9.4zM16 21.4l-4.7-8.1h9.4z', fill: 'none', stroke: b, 'stroke-width': 1.3}); }
  else if (code === 'GR') { for (let at = 0; at < 9; at++) bar(0, at * 32 / 9, 32, 32 / 9 + .2, at % 2 ? w : b); bar(0, 0, 17.8, 17.8, b); bar(7, 0, 3.6, 17.8, w); bar(0, 7.1, 17.8, 3.6, w); }
  else if (code === 'AE') { bar(0, 0, 32, 10.7, g); bar(0, 10.7, 32, 10.7, w); bar(0, 21.4, 32, 10.7, flagColors.k); bar(0, 0, 9, 32, r); }
  else if (code === 'TW') { bar(0, 0, 32, 32, r); bar(0, 0, 17, 16, b); add('circle', {cx: 8.6, cy: 8.4, r: 4, fill: w}); }
  else if (code === 'CY') { bar(0, 0, 32, 32, w); add('path', {d: 'M7 17q3-4 9-4l8-3-4 6q-3 4-8 3z', fill: flagColors.o}); }
  else if (code === 'MY') { for (let at = 0; at < 8; at++) bar(0, at * 4, 32, 4.1, at % 2 ? w : r); bar(0, 0, 17, 16, n); add('circle', {cx: 8, cy: 8, r: 4, fill: y}); add('circle', {cx: 9.4, cy: 8, r: 3.4, fill: n}); }
  else if (code === 'ZA') { bar(0, 0, 32, 16, r); bar(0, 16, 32, 16, b); add('path', {d: 'M0 4l14 12L0 28M12 16h20', stroke: w, 'stroke-width': 9, fill: 'none'}); add('path', {d: 'M0 4l14 12L0 28M12 16h20', stroke: g, 'stroke-width': 5.6, fill: flagColors.k}); }
  else if (code === 'CL') { bar(0, 0, 32, 16, w); bar(0, 16, 32, 16, r); bar(0, 0, 13, 16, b); svg.append(flagStar(6.5, 8, 3.6, w)); }
  else {
    bar(0, 0, 32, 32, '#24594b');
    const text = flagShape('text', {x: 16, y: 21, 'text-anchor': 'middle', 'font-size': 13, 'font-weight': 700, fill: '#d9fbea'});
    text.textContent = code.slice(0, 2);
    svg.append(text);
  }
  // What tells flags with the same stripes apart: a triangle or a band at the pole, a star, a disc.
  const pole = {PS: r, JO: r, SD: g, CU: r, PR: b}[code], band = {OM: r, MG: w}[code];
  if (pole) add('path', {d: 'M0 0v32l14-16z', fill: pole});
  if (code === 'KW') add('path', {d: 'M0 0v32l9-10.7V10.7z', fill: flagColors.k});
  if (code === 'BA') add('path', {d: 'M11 0h21v32z', fill: y});
  if (band) bar(0, 0, 10, 32, band);
  const marks = {MM: [w, 7], GH: [flagColors.k, 5], BF: [y, 6], AO: [y, 5], SN: [g, 4.6], CM: [y, 4.6], CU: [w, 3.6, 5], PR: [w, 3.6, 5]}[code];
  if (marks) svg.append(flagStar(marks[2] || 16, 16.4, marks[1], marks[0]));
  const disc = {LA: [w, 5.4], NE: [flagColors.o, 3.8], KH: [w, 4], LB: [g, 3.8], AF: [w, 4]}[code];
  if (disc) add('circle', {cx: 16, cy: 16, r: disc[1], fill: disc[0]});
  if (code === 'DZ') { add('circle', {cx: 16, cy: 16, r: 6.6, fill: r}); add('path', {d: 'M18 10.4a5.6 5.6 0 1 0 0 11.2 5 5 0 0 1 0-11.2z', fill: g}); }
  return svg;
}

/** A flag for markup, as tall as the words beside it. An unknown country gets a small globe. */
function getCountryFlag(code) {
  const known = /^[A-Za-z]{2}$/.test(code || '');
  return `<span class="flag-round${known ? '' : ' is-globe'}" aria-hidden="true">${known ? drawFlag(code.toUpperCase()).outerHTML : pwIcon('globe', 16)}</span>`;
}
