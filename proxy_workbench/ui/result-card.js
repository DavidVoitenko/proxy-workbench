// A picture of a result that a person may show to others: the speed of the connection or the proxies that were found.
// It is drawn here, on this computer, and goes nowhere by itself. The person sees it first, with the text beside it.
//
// Only what is given to `line` and `proxies` can get into it, and both take measured numbers alone. No address, no
// provider, no name of a server or of a site, and the country only of a server that was seen to hide the person.
(() => {
  'use strict';
  const PROJECT = 'https://github.com/DavidVoitenko/proxy-workbench', SHORT = PROJECT.replace('https://', '');
  // The QR code of PROJECT without its quiet zone, a row of modules in each number (33 of them, the first is the highest bit).
  // tests/unblock/sharing/test_result_card.py compares it with unblock/share.py, which draws all other codes.
  const CODE = ('1fc39ba7f 1046f9c41 1751bcc5d 175b7155d 175da4a5d 1055f9141 1fd55557f 1624b00 17c5e807c 73a1726f 8f1245d6 ' +
    'd977199f 1c5247bb 1b33792e7 15ef064c6 1d80d3bfc c575a7b9 5901da6d dd7791b4 18142fcff cc39359b 1187a4a45 ' +
    '13ce711a2 15b464ffc 1253e05f0 19d2315 1fc635b56 105051b1f 1752469f9 175ef139b 17574a468 104897edc 1fdd4a7ea').split(' ').map(row => parseInt(row, 16));
  const SHAPES = {square: [1080, 1080], wide: [1200, 630]};
  const ICONS = {
    clean: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z m-3.6-10.2 2.6 2.6 4.8-5',
    hidden: 'M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z M9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
    free: 'm5 12.5 4.5 4.5L19 7.5',
    delay: 'M13 2 4.5 13.5H11L9.8 22 19 10h-6.6z',
  };
  const label = (key, values) => t('card.' + key, values);
  const number = value => new Intl.NumberFormat(lang, {maximumFractionDigits: value < 10 ? 1 : 0}).format(value);
  /** "6 seconds", never less than it took. "In 1 second" has another case than "1 second" in some languages, so a one is short. */
  function lasted(time) {
    const [value, unit] = time < 9.95 ? [Math.ceil(time * 10 - 1e-6) / 10, 'second'] : time < 120 ? [Math.ceil(time), 'second'] : [Math.ceil(time / 60), 'minute'];
    const one = new Intl.PluralRules(lang).select(value) === 'one';
    return new Intl.NumberFormat(lang, {style: 'unit', unit, unitDisplay: one ? 'short' : 'long', maximumFractionDigits: 1}).format(value);
  }
  const known = code => /^[A-Z]{2}$/.test(code || '');

  // ---- What the picture says ---------------------------------------------------------

  /** Of the connection: {down, least, share (0 to 1 of the dial), delay, country, clean, hidden, free}. */
  function line(facts) {
    const speed = (facts.least ? '> ' : '') + number(facts.down);
    return {
      kind: 'line', top: '', value: speed, unit: t('col.mbps'), share: facts.share, countries: known(facts.country) ? [facts.country] : [],
      headline: speed + ' ' + t('col.mbps'),
      pills: [facts.clean && ['clean', label('clean')], facts.hidden && ['hidden', label('hidden')], facts.free && ['free', label('free')],
        facts.delay && ['delay', ms(facts.delay)]].filter(Boolean),
    };
  }
  /** Of a search: {count, seconds, countries (codes)}. */
  function proxies(facts) {
    return {
      kind: 'proxies', top: label('working'), value: fmt(facts.count), unit: facts.seconds > 0 ? label('within', {time: lasted(facts.seconds)}) : '', share: null, countries: [...new Set(facts.countries)].filter(known).sort(),
      headline: label('found', {count: fmt(facts.count)}) + (facts.seconds > 0 ? ' ' + label('within', {time: lasted(facts.seconds)}) : ''),
      pills: [['free', label('free')]],
    };
  }
  /** One country by its name, more of them as a number. */
  function place(card, shown) {
    if (!shown || !card.countries.length) return null;
    return {flags: card.countries.slice(0, 7), text: card.countries.length === 1 ? getCountryName(card.countries[0]) : label('countries', {count: card.countries.length})};
  }
  const pills = (card, shown) => [place(card, shown), ...card.pills.map(([icon, text]) => ({icon, text}))].filter(Boolean).slice(0, 4);
  /** The text beside the picture. The name of a country keeps its capital letter. */
  function words(card, shown) {
    const facts = [card.headline, ...pills(card, shown).map(pill => pill.flags?.length === 1 ? pill.text : pill.text.toLocaleLowerCase(lang))].join(' · ');
    return (card.kind === 'line' ? label('mine', {facts}) : facts) + '\n' + label('about') + '\n' + PROJECT;
  }

  // ---- Drawing -----------------------------------------------------------------------

  const pictures = new Map();
  function picture(source) {
    if (!pictures.has(source)) pictures.set(source, new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => { pictures.delete(source); reject(Error('picture')); };
      image.src = source;
    }));
    return pictures.get(source);
  }
  function drawn(svg, side) {
    const copy = svg.cloneNode(true);
    copy.setAttribute('width', side);
    copy.setAttribute('height', side);
    return picture('data:image/svg+xml,' + encodeURIComponent(new XMLSerializer().serializeToString(copy)));
  }

  /** Everything is in pixels of the picture. */
  async function paint(canvas, card, shape, shown) {
    const [width, height] = SHAPES[shape], list = pills(card, shown);
    const flags = list[0]?.flags || [];
    const [sky, sign, ...rounds] = await Promise.all([picture('/art/aurora-dark.webp'), drawn(document.querySelector('.brand svg'), 256), ...flags.map(code => drawn(drawFlag(code), 128))]);
    canvas.width = width;
    canvas.height = height;
    const g = canvas.getContext('2d'), family = getComputedStyle(document.body).fontFamily;
    const round = (x, y, w, h, r) => { g.beginPath(); g.roundRect ? g.roundRect(x, y, w, h, r) : g.rect(x, y, w, h); };
    const font = (size, weight) => { g.font = `${weight} ${size}px ${family}`; };
    const measure = (text, size, weight) => { font(size, weight); return g.measureText(text).width; };
    /** Words in one line. Where they are too long, they get smaller. `at` is start or center. */
    function say(text, x, y, size, weight, colour, most, at = 'left') {
      const wide = measure(text, size, weight);
      if (wide > most) font(size * most / wide, weight);
      g.textAlign = at;
      g.textBaseline = 'alphabetic';
      g.fillStyle = colour;
      g.fillText(text, x, y);
      return Math.min(wide, most);
    }
    function glass(x, y, w, h, r, dark = .62) {
      const pane = g.createLinearGradient(x, y, x + w * .25, y + h);
      pane.addColorStop(0, `rgb(28 62 55 / ${dark})`);
      pane.addColorStop(1, `rgb(5 19 20 / ${dark + .16})`);
      round(x, y, w, h, r);
      g.fillStyle = pane;
      g.fill();
      const edge = g.createLinearGradient(x, y, x, y + h);
      edge.addColorStop(0, 'rgb(206 255 237 / 46%)');
      edge.addColorStop(1, 'rgb(140 222 194 / 15%)');
      round(x + 1, y + 1, w - 2, h - 2, r - 1);
      g.strokeStyle = edge;
      g.lineWidth = 2;
      g.stroke();
    }

    // The sky of the application, darker where words stand.
    const scale = Math.max(width / sky.naturalWidth, height / sky.naturalHeight), wide = shape === 'wide';
    g.fillStyle = '#020b0d';
    g.fillRect(0, 0, width, height);
    g.drawImage(sky, (width - sky.naturalWidth * scale) / 2, wide ? -height * .1 : 0, sky.naturalWidth * scale, sky.naturalHeight * scale);
    const [cx, cy, radius] = wide ? [262, 300, 196] : [540, 400, 226];
    const night = g.createRadialGradient(cx, cy, radius * .3, cx, cy, radius * 2.1);
    night.addColorStop(0, 'rgb(1 12 13 / 74%)');
    night.addColorStop(.6, 'rgb(1 12 13 / 42%)');
    night.addColorStop(1, 'rgb(1 12 13 / 0%)');
    g.fillStyle = night;
    g.fillRect(0, 0, width, height);
    const ground = wide ? g.createLinearGradient(width, 0, width * .3, 0) : g.createLinearGradient(0, 0, 0, height);
    for (const [at, dark] of wide ? [[0, .74], [.62, .6], [1, 0]] : [[0, .58], [.2, .1], [.56, .1], [1, .82]]) ground.addColorStop(at, `rgb(1 10 12 / ${dark})`);
    g.fillStyle = ground;
    g.fillRect(0, 0, width, height);

    // The number inside a ring of light.
    const from = card.share === null ? -Math.PI / 2 : Math.PI * .75, whole = card.share === null ? Math.PI * 2 : Math.PI * 1.5, thick = radius * .1;
    const ball = g.createRadialGradient(cx, cy - radius * .3, 0, cx, cy, radius * .86);
    ball.addColorStop(0, 'rgb(20 56 50 / 86%)');
    ball.addColorStop(1, 'rgb(3 15 17 / 90%)');
    g.beginPath();
    g.arc(cx, cy, radius * .84, 0, 7);
    g.fillStyle = ball;
    g.fill();
    g.lineWidth = 2;
    g.strokeStyle = 'rgb(190 255 230 / 26%)';
    g.stroke();
    g.lineCap = 'round';
    g.lineWidth = thick;
    g.beginPath();
    g.arc(cx, cy, radius, from, from + whole);
    g.strokeStyle = 'rgb(10 36 34 / 88%)';
    g.stroke();
    const light = g.createLinearGradient(cx - radius, cy + radius, cx + radius, cy - radius);
    for (const [at, colour] of [[0, '#0fa874'], [.5, '#34e8a4'], [1, '#c4ffe9']]) light.addColorStop(at, colour);
    const end = from + whole * (card.share ?? 1);
    g.save();
    g.shadowColor = 'rgb(46 240 166 / 85%)';
    g.shadowBlur = radius * .26;
    g.beginPath();
    g.arc(cx, cy, radius, from, end);
    g.strokeStyle = light;
    g.stroke();
    g.stroke();
    if (card.share !== null) {
      g.beginPath();
      g.arc(cx + Math.cos(end) * radius, cy + Math.sin(end) * radius, thick * .32, 0, 7);
      g.fillStyle = '#fff';
      g.fill();
    }
    g.restore();
    const middle = radius * 1.36;
    if (card.top) say(card.top, cx, cy - radius * .43, radius * .165, 600, '#a9f5d6', middle * .84, 'center');
    say(card.value, cx, cy + radius * .23, radius * .74, 780, '#f4fffa', middle, 'center');
    say(card.unit, cx, cy + radius * .52, radius * .19, 600, '#b9d8cd', middle * .84, 'center');

    // The other facts.
    function row(items, x, y, size, most, centred) {
      const high = size * 2.1, gap = size * .44, pad = size * .8, mark = size * 1.22;
      const across = pill => (pill.flags ? mark + (pill.flags.length - 1) * mark * .72 : mark) + size * .42 + measure(pill.text, size, 620) + pad * 1.9;
      const rows = [[]];
      let taken = 0;
      for (const pill of items) {
        const w = across(pill);
        if (taken && taken + gap + w > most) { rows.push([]); taken = 0; }
        rows.at(-1).push([pill, w]);
        taken += (taken ? gap : 0) + w;
      }
      if (rows.length > (wide ? 2 : 1) && size > 27) return row(items, x, y, size - 1, most, centred);
      rows.forEach((pillsInRow, index) => {
        const all = pillsInRow.reduce((sum, [, w]) => sum + w, gap * (pillsInRow.length - 1));
        let left = centred ? x - all / 2 : x;
        const top = y + index * (high + gap);
        for (const [pill, w] of pillsInRow) {
          glass(left, top, w, high, high / 2, .7);
          let at = left + pad * .86;
          if (pill.flags) pill.flags.forEach((code, i) => {
            const cxFlag = at + mark / 2 + i * mark * .72, cyFlag = top + high / 2;
            g.beginPath();
            g.arc(cxFlag, cyFlag, mark / 2 + 2, 0, 7);
            g.fillStyle = '#0a2420';
            g.fill();
            g.save();
            g.beginPath();
            g.arc(cxFlag, cyFlag, mark / 2, 0, 7);
            g.clip();
            g.drawImage(rounds[i], cxFlag - mark / 2, cyFlag - mark / 2, mark, mark);
            g.restore();
          });
          else {
            g.save();
            g.translate(at, top + (high - mark) / 2);
            g.scale(mark / 24, mark / 24);
            g.strokeStyle = '#46efae';
            g.lineWidth = 2;
            g.lineJoin = 'round';
            g.stroke(new Path2D(ICONS[pill.icon]));
            g.restore();
          }
          at += (pill.flags ? mark + (pill.flags.length - 1) * mark * .72 : mark) + size * .42;
          say(pill.text, at, top + high / 2 + size * .35, size, 620, '#effbf6', w);
          left += w + gap;
        }
      });
      return rows.length * high + (rows.length - 1) * gap;
    }
    function brand(x, y, size, centred) {
      const name = 'Proxy Workbench', side = size * 1.5, all = side + size * .42 + measure(name, size, 740), left = centred ? x - all / 2 : x;
      g.drawImage(sign, left, y - side / 2, side, side);
      say(name, left + side + size * .42, y + size * .35, size, 740, '#f4fffa', 600);
    }
    function code(x, y, module) {
      const side = CODE.length * module, quiet = module * 4;
      round(x, y, side + quiet * 2, side + quiet * 2, module * 4);
      g.fillStyle = '#fff';
      g.fill();
      g.fillStyle = '#04110f';
      CODE.forEach((bits, line) => {
        for (let at = 0; at < CODE.length; at++) if (Math.floor(bits / 2 ** (CODE.length - 1 - at)) % 2) g.fillRect(x + quiet + at * module, y + quiet + line * module, module, module);
      });
    }
    if (wide) {
      brand(520, 84, 38);
      say(label('what'), 520, 176, 50, 780, '#f4fffa', 620);
      row(list, 520, 214, 31, 620);
      glass(520, 398, 620, 184, 34);
      code(1140 - 10 - 164, 408, 4);
      say(label('open'), 552, 448, 25, 540, '#c6ddd5', 390);
      say(SHORT.replace(/[^/]+$/, ''), 552, 500, 33, 680, '#5ff3b6', 400);       // One line of it would be too small here.
      say(SHORT.replace(/^.*\//, ''), 552, 543, 33, 680, '#5ff3b6', 400);
    } else {
      brand(540, 88, 44, true);
      row(list, 540, 690, 34, 1000, true);
      glass(48, 800, 984, 232, 44);
      code(1032 - 13 - 205, 813, 5);
      say(label('what'), 92, 908, 50, 780, '#f4fffa', 690);
      say(SHORT, 92, 968, 34, 640, '#5ff3b6', 690);
    }
  }

  // ---- The window: the picture is seen before it goes anywhere ------------------------

  const el = id => $('pic-' + id), dialog = el('dialog'), canvas = el('picture');
  const actions = ['copy', 'save', 'send'].map(el), shapes = [...dialog.querySelectorAll('[data-shape]')];
  let card = null, make = null, shape = 'square', file = null, turn = 0, ours = '', toaster = null;

  /** What has happened, in this window: the messages of the page would stay behind it. */
  function tell(message, bad = false) {
    toaster ??= PWKit.createToaster(el('toaster'), {maxVisible: 1});
    toaster.show({message, tone: bad ? 'trouble' : 'success', duration: bad ? 7000 : 3600});
  }

  async function draw() {
    const mine = ++turn, shown = el('country').checked;
    file = null;
    for (const button of actions) button.disabled = true;
    canvas.dataset.wait = '';
    // The words of the person stay when only the picture changes.
    const text = el('text');
    if (text.value === ours) {
      text.value = ours = words(card, shown);
      text.style.height = 'auto';
      text.style.height = text.scrollHeight + 2 + 'px';
    }
    const next = document.createElement('canvas');
    try {
      await paint(next, card, shape, shown);
      const blob = await new Promise(resolve => next.toBlob(resolve, 'image/png'));
      if (mine !== turn) return;
      if (!blob) throw Error('picture');
      [canvas.width, canvas.height] = [next.width, next.height];
      canvas.getContext('2d').drawImage(next, 0, 0);
      file = new File([blob], `proxy-workbench-${next.width}x${next.height}.png`, {type: 'image/png'});
      el('copy').hidden = typeof ClipboardItem !== 'function' || !navigator.clipboard?.write;
      el('send').hidden = !navigator.canShare?.({files: [file]});
      for (const button of actions) button.disabled = false;
    } catch {
      if (mine === turn) tell(label('failed'), true);
    } finally {
      if (mine === turn) delete canvas.dataset.wait;
    }
  }
  function translate() {
    if (!make) return;
    card = make();
    const kind = card.kind === 'line' ? 'safeVpn' : 'safeProxies';
    el('safe').textContent = label(kind);
    el('country-row').hidden = card.kind !== 'line' || !card.countries.length;
    draw();
  }
  /** `build` makes the card anew, because its words follow the language of the page. */
  function open(build) {
    make = build;
    ours = el('text').value = '';
    el('country').checked = true;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    translate();
  }
  for (const button of shapes) button.addEventListener('click', () => {
    shape = button.dataset.shape;
    for (const one of shapes) one.setAttribute('aria-pressed', String(one === button));
    draw();
  });
  el('country').addEventListener('change', draw);
  el('close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => {
    const box = dialog.getBoundingClientRect();
    if (event.target === dialog && (event.clientY < box.top || event.clientY > box.bottom || event.clientX < box.left || event.clientX > box.right)) dialog.close();
  });
  dialog.addEventListener('close', () => {
    turn++;                 // What is still being drawn comes to nobody.
    make = card = file = null;
  });
  el('copy').addEventListener('click', async () => {
    try {
      await navigator.clipboard.write([new ClipboardItem({'image/png': file})]);
      tell(label('copied'));
    } catch { tell(label('copyFailed'), true); }
  });
  el('save').addEventListener('click', () => saveAsFallback(file, file.name));
  el('send').addEventListener('click', () => navigator.share({files: [file], text: el('text').value}).catch(error => {
    if (error.name !== 'AbortError') tell(label('copyFailed'), true);
  }));
  el('copy-text').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(el('text').value);
      tell(label('textCopied'));
    } catch {
      el('text').select();
      tell(t('toast.copyFailed'), true);
    }
  });
  document.addEventListener('pwb:language', () => { if (dialog.open) translate(); });

  // ---- After a search for proxies -----------------------------------------------------

  const FEW = 3, SOON = 600;      // Nobody shows two proxies, and an hour later the search is no news.
  const found = el('found');
  /** The search that has just ended with proxies that work, or null. */
  function search() {
    const job = state.job || {}, count = state.export?.available || 0, met = state.progress?.found ?? state.progress?.passed ?? 0;
    const ended = !state.running && ['run', 'scan'].includes(job.action) && job.exit_code === 0 && job.finished_at > job.started_at &&
      state.export?.published && !state.export.stale && state.progress?.generation === state.export.generation;
    // The time belongs to the proxies of this search. Where the list has older ones too, nothing is said about it.
    return ended && count >= FEW && Date.now() / 1000 - job.finished_at < SOON ? {count, seconds: met >= count ? job.finished_at - job.started_at : 0} : null;
  }
  /** The countries of exactly these proxies. Many of them unknown, as without the base of countries: then none is named. */
  async function countries(count) {
    try {
      const reply = await guiFetch('/api/download/ranked.json');
      const rows = reply.ok && Number(reply.headers.get('Content-Length')) < 8e6 ? await reply.json() : [];
      const codes = rows.map(row => row.country || row.exit_country || pwbCheck.of(row.proxy)?.country).filter(known);
      return rows.length === count && codes.length >= count * .9 ? codes : [];
    } catch { return []; }
  }
  function offer() { found.hidden = !search(); }
  document.addEventListener('pwb:state', offer);
  found.addEventListener('click', async () => {
    const facts = search();
    if (!facts) return offer();
    facts.countries = await countries(facts.count);
    open(() => proxies(facts));
  });

  window.pwbCard = {line, proxies, paint, words, open};
})();
