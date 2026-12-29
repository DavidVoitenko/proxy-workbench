// What every page of the website shares: the green cable, the drum counters and the header menus.
// Without this file all texts, pictures and links are there. Nothing here leaves the page.
(() => {
  'use strict';

  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const $$ = (query, from = document) => [...from.querySelectorAll(query)];

  // ---- The cable. Every [data-cable] is a place it passes: "down" (the usual way), "right" or "left" says how it goes there.
  // A place that is hidden on this screen does not count. The number after the way is how far it swings.
  // The braid is loaded only on pages that have a cable.

  const homes = $$('[data-cable-home]');
  if (homes.length) {
    const STEP = { down: [0, 1], up: [0, -1], right: [1, 0], left: [-1, 0] };
    const TURNED = { left: 'right', right: 'left' };
    const braid = new Image();
    braid.src = new URL('assets/site/cable.webp', document.currentScript.src).href;

    class Cable {
      constructor(home) {
        this.home = home;
        this.canvas = document.createElement('canvas');
        this.canvas.className = 'cable';
        this.canvas.setAttribute('aria-hidden', 'true');
        this.canvas.hidden = true;           // It appears in its place. Shown before, it would jump there.
        home.prepend(this.canvas);
        this.sparks = calm.matches ? [] : [0, 1].map(number => {
          const spark = document.createElement('i');
          spark.className = 'spark';
          spark.setAttribute('aria-hidden', 'true');
          spark.dataset.number = number;
          this.canvas.after(spark);
          return spark;
        });
        const ask = () => { this.asked ||= requestAnimationFrame(() => { this.asked = 0; this.lay(); }); };
        new ResizeObserver(ask).observe(home);
        addEventListener('load', ask);
        home.addEventListener('cable', ask);
        braid.decode().then(ask, () => {});
      }

      lay() {
        if (!braid.naturalWidth) return;
        const own = this.home.getBoundingClientRect();
        const places = $$('[data-cable]', this.home).filter(item => item.getClientRects().length).map(item => {
          const box = item.getBoundingClientRect(), [way, swing] = item.dataset.cable.split(' ');
          const turned = getComputedStyle(item).direction === 'rtl' ? TURNED[way] || way : way;
          return { x: box.x + box.width / 2 - own.x, y: box.y + box.height / 2 - own.y, way: turned || 'down', swing: Number(swing) || 0 };
        });
        if (places.length < 2) { this.canvas.hidden = true; return; }
        let line = `M${places[0].x.toFixed(1)} ${places[0].y.toFixed(1)}`, long = 0;
        const points = [[places[0].x, places[0].y]];
        for (let index = 1; index < places.length; index += 1) {
          const from = places[index - 1], to = places[index], far = Math.hypot(to.x - from.x, to.y - from.y);
          const out = from.swing || far * .45, into = to.swing || far * .45, [ax, ay] = STEP[from.way], [bx, by] = STEP[to.way];
          const curve = [from.x, from.y, from.x + ax * out, from.y + ay * out, to.x - bx * into, to.y - by * into, to.x, to.y];
          line += ` C${curve.slice(2).map(point => point.toFixed(1)).join(' ')}`;
          const parts = Math.max(24, Math.ceil(far / 6));
          for (let part = 1; part <= parts; part += 1) {
            const t = part / parts, u = 1 - t, weight = [u ** 3, 3 * u * u * t, 3 * u * t * t, t ** 3];
            points.push([0, 1].map(axis => weight.reduce((sum, value, place) => sum + value * curve[place * 2 + axis], 0)));
          }
        }
        const thick = this.home.clientWidth < 768 ? 13 : 18, sharp = Math.min(devicePixelRatio || 1, 2);
        const key = `${line} ${thick} ${sharp}`;
        if (key === this.key) { this.canvas.hidden = false; return; }
        this.key = key;
        const room = 34, xs = points.map(point => point[0]), ys = points.map(point => point[1]);
        const left = Math.min(...xs) - room, top = Math.min(...ys) - (points[0][1] <= 1 ? 0 : room), width = Math.max(...xs) + room - left, height = Math.max(...ys) + room - top;
        Object.assign(this.canvas.style, { left: `${left}px`, top: `${top}px`, width: `${width}px`, height: `${height}px` });
        this.canvas.hidden = false;
        this.canvas.width = width * sharp;
        this.canvas.height = height * sharp;
        const ink = this.canvas.getContext('2d');
        ink.setTransform(sharp, 0, 0, sharp, -left * sharp, -top * sharp);
        ink.lineWidth = thick - 3;
        ink.lineJoin = 'round';
        ink.strokeStyle = '#063a29';
        // The shadow of the instrument falls down and to the right. Offsets of a canvas shadow are in real pixels.
        for (const [x, y, soft, dark] of [[5, 12, 14, .3], [2, 4, 4, .4]]) {
          ink.shadowColor = `rgb(50 38 16 / ${dark})`;
          ink.shadowOffsetX = x * sharp;
          ink.shadowOffsetY = y * sharp;
          ink.shadowBlur = soft * sharp;
          ink.beginPath();
          points.forEach(([x1, y1], index) => ink[index ? 'lineTo' : 'moveTo'](x1, y1));
          ink.stroke();
        }
        ink.shadowColor = 'transparent';
        const scale = braid.naturalHeight / thick, piece = 2;
        let rest = 0;
        for (let index = 1; index < points.length; index += 1) {
          const [x0, y0] = points[index - 1], [x1, y1] = points[index], far = Math.hypot(x1 - x0, y1 - y0), turn = Math.atan2(y1 - y0, x1 - x0);
          for (; rest < far; rest += piece, long += piece) {
            ink.save();
            ink.translate(x0 + (x1 - x0) * rest / far, y0 + (y1 - y0) * rest / far);
            ink.rotate(turn);
            const from = (long * scale) % (braid.naturalWidth - piece * scale - 2);
            ink.drawImage(braid, from, 0, piece * scale + 1, braid.naturalHeight, -.4, -thick / 2, piece + .9, thick);
            ink.restore();
          }
          rest -= far;
        }
        const time = Math.max(4, long / 260);
        for (const spark of this.sparks) {
          spark.style.offsetPath = `path('${line}')`;
          spark.style.animationDuration = `${time}s`;
          spark.style.animationDelay = `${-time * spark.dataset.number / 2}s`;
        }
      }
    }
    for (const home of homes) new Cable(home);
  }

  // ---- A drum counter: roll(element, number) turns it to the number. The digits are those of the language.

  const lang = document.documentElement.lang;
  const digits = [...Array(10).keys()].map(digit => digit.toLocaleString(lang));
  const shapeOf = words => [...words].map(sign => digits.includes(sign) ? '0' : sign).join('');
  const build = (field, words) => {
    const text = document.createElement('span'), row = document.createElement('span');
    text.className = 'site-hidden';
    row.className = 'drums';
    row.setAttribute('aria-hidden', 'true');
    row.dataset.shape = shapeOf(words);
    for (const sign of words) {
      const drum = document.createElement('span');
      drum.className = digits.includes(sign) ? 'drum' : 'drum-gap';
      if (digits.includes(sign)) {
        const strip = document.createElement('i');
        for (const digit of digits) {
          const one = document.createElement('b');
          one.textContent = digit;
          strip.append(one);
        }
        drum.append(strip);
      }
      row.append(drum);
    }
    field.replaceChildren(text, row);
    row.getBoundingClientRect();        // the drums stand at zero before they turn
    return row;
  };
  globalThis.roll = (field, value) => {
    const words = Number(value).toLocaleString(lang);
    let row = field.querySelector('.drums');
    if (!row || row.dataset.shape !== shapeOf(words)) row = build(field, words);
    field.querySelector('.site-hidden').textContent = words;
    const strips = $$('.drum > i', row);
    [...words].filter(sign => digits.includes(sign)).forEach((sign, index) => {
      strips[index].style.transitionDelay = `${(strips.length - index) * 70}ms`;
      strips[index].style.transform = `translateY(${-10 * digits.indexOf(sign)}%)`;
    });
  };

  // ---- Header dropdowns (languages and mobile menu) close on Escape, outside click and focusout.

  const menus = $$('.site-lang, .site-menu');
  if (menus.length) {
    for (const menu of menus) {
      menu.addEventListener('toggle', () => {
        if (!menu.open) return;
        for (const other of menus) if (other !== menu && other.open) other.open = false;
      });
      menu.addEventListener('focusout', event => {
        if (menu.open && event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false;
      });
    }
    addEventListener('keydown', event => {
      if (event.key !== 'Escape') return;
      for (const menu of menus) {
        if (!menu.open) continue;
        const inner = menu.querySelector('details[open]');
        if (inner) {
          inner.open = false;
          inner.querySelector('summary')?.focus();
          return;
        }
        menu.open = false;
        menu.querySelector(':scope > summary')?.focus();
        return;
      }
    });
    addEventListener('click', event => {
      for (const menu of menus) if (menu.open && !menu.contains(event.target)) menu.open = false;
    });
  }

  // ---- What nobody sees does not move.

  const away = new IntersectionObserver(entries => {
    for (const entry of entries) entry.target.classList.toggle('is-away', !entry.isIntersecting);
  });
  for (const part of $$('main > section, .site-footer')) away.observe(part);

  // ---- Who sees what: switch cases with click or arrow/Home/End keys.

  for (const box of $$('.ws')) {
    const tabs = $$('[role="tab"]', box);
    const panels = $$('[role="tabpanel"]', box);
    const summary = box.querySelector('[data-ws-summary]');
    const stage = box.querySelector('.ws-stage');
    if (!tabs.length || !panels.length) continue;

    let pulseTimer = 0;
    const choose = (tab, moveFocus, animate) => {
      const next = tab.dataset.case;
      if (!next) return;
      box.dataset.case = next;
      for (const item of tabs) {
        const active = item === tab;
        item.setAttribute('aria-selected', String(active));
        item.tabIndex = active ? 0 : -1;
      }
      const targetId = tab.getAttribute('aria-controls');
      for (const panel of panels) panel.hidden = panel.id !== targetId;
      if (summary && tab.dataset.summary) summary.textContent = tab.dataset.summary;
      if (animate && stage && !calm.matches) {
        stage.classList.remove('is-switching');
        void stage.getBoundingClientRect();
        stage.classList.add('is-switching');
        clearTimeout(pulseTimer);
        pulseTimer = setTimeout(() => stage.classList.remove('is-switching'), 620);
      }
      if (moveFocus) tab.focus();
    };

    tabs.forEach((tab, index) => {
      tab.addEventListener('click', () => choose(tab, false, true));
      tab.addEventListener('keydown', event => {
        if (event.key === 'Home') { event.preventDefault(); choose(tabs[0], true, true); return; }
        if (event.key === 'End') { event.preventDefault(); choose(tabs[tabs.length - 1], true, true); return; }
        const rtl = getComputedStyle(box).direction === 'rtl';
        const forward = rtl ? 'ArrowLeft' : 'ArrowRight';
        const back = rtl ? 'ArrowRight' : 'ArrowLeft';
        const step = event.key === forward ? 1 : event.key === back ? -1 : 0;
        if (!step) return;
        event.preventDefault();
        choose(tabs[(index + step + tabs.length) % tabs.length], true, true);
      });
    });
  }
})();
