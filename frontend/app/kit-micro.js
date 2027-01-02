/* Proxy Workbench — Micro-Interaction Kit (classic script build) */
const PWKit = (() => {
/* Proxy Workbench — Micro-Interaction Kit (micro.js)
 * Plain ES module, zero libraries, zero network, zero window globals.
 * All 15 patterns: interruptible mid-motion, reduced-motion aware,
 * hidden-tab paused, compositor-only (transform / opacity / canvas).
 */

const SVG_NS = 'http://www.w3.org/2000/svg';

const DUR = Object.freeze({ fast: 120, base: 220, slow: 400 });
const EASE_POINTS = Object.freeze([0.22, 1, 0.36, 1]);

/* Exact cubic-bezier(0.22, 1, 0.36, 1) solver so JS matches CSS */
function sampleCurveX(t, x1, x2) {
  const cx = 3 * x1;
  const bx = 3 * (x2 - x1) - cx;
  const ax = 1 - cx - bx;
  return ((ax * t + bx) * t + cx) * t;
}

function sampleCurveY(t, y1, y2) {
  const cy = 3 * y1;
  const by = 3 * (y2 - y1) - cy;
  const ay = 1 - cy - by;
  return ((ay * t + by) * t + cy) * t;
}

function sampleCurveDX(t, x1, x2) {
  const cx = 3 * x1;
  const bx = 3 * (x2 - x1) - cx;
  const ax = 1 - cx - bx;
  return (3 * ax * t + 2 * bx) * t + cx;
}

function easeOut(x) {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  const [x1, y1, x2, y2] = EASE_POINTS;
  let t = x;
  for (let i = 0; i < 6; i++) {
    const dx = sampleCurveDX(t, x1, x2);
    if (Math.abs(dx) < 1e-5) break;
    t -= (sampleCurveX(t, x1, x2) - x) / dx;
  }
  t = Math.max(0, Math.min(1, t));
  return sampleCurveY(t, y1, y2);
}

const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
const lerp = (a, b, t) => a + (b - a) * t;

const motionMQ = typeof window !== 'undefined' && window.matchMedia
  ? window.matchMedia('(prefers-reduced-motion: reduce)')
  : null;

function isReducedMotion() {
  if (typeof document !== 'undefined' && document.documentElement.dataset.reducedMotion === 'true') {
    return true;
  }
  return Boolean(motionMQ && motionMQ.matches);
}

/* ---------- Shared Visibility / Hidden-Tab Scheduler ---------- */
const hiddenListeners = new Set();
let visibilityWired = false;

function syncVisibilityState() {
  if (typeof document === 'undefined') return;
  const hidden = document.hidden;
  document.documentElement.dataset.pwHidden = hidden ? 'true' : 'false';
  hiddenListeners.forEach((fn) => fn(hidden));
}

function onVisibilityChange(fn) {
  if (!visibilityWired && typeof document !== 'undefined') {
    visibilityWired = true;
    document.addEventListener('visibilitychange', syncVisibilityState, { passive: true });
    syncVisibilityState();
  }
  hiddenListeners.add(fn);
  return () => hiddenListeners.delete(fn);
}

/* Lightweight shared rAF ticker that halts when idle or tab hidden */
const activeTasks = new Set();
let rafId = 0;
let lastFrameTime = 0;

function tick(now) {
  rafId = 0;
  if (typeof document !== 'undefined' && document.hidden) return;
  const dt = lastFrameTime ? Math.min(50, now - lastFrameTime) : 16;
  lastFrameTime = now;
  const list = Array.from(activeTasks);
  for (let i = 0; i < list.length; i++) {
    const task = list[i];
    if (!activeTasks.has(task)) continue;
    const keep = task(dt, now);
    if (!keep) activeTasks.delete(task);
  }
  if (activeTasks.size > 0 && !(typeof document !== 'undefined' && document.hidden)) {
    rafId = requestAnimationFrame(tick);
  } else {
    lastFrameTime = 0;
  }
}

function ensureRaf() {
  if (rafId || activeTasks.size === 0) return;
  if (typeof document !== 'undefined' && document.hidden) return;
  lastFrameTime = 0;
  rafId = requestAnimationFrame(tick);
}

function scheduleTask(fn) {
  activeTasks.add(fn);
  ensureRaf();
  return () => activeTasks.delete(fn);
}

onVisibilityChange((hidden) => {
  if (hidden && rafId) {
    cancelAnimationFrame(rafId);
    rafId = 0;
    lastFrameTime = 0;
  } else if (!hidden && activeTasks.size > 0) {
    ensureRaf();
  }
});

/* Offscreen animation pauser (used for repeating shimmers / spinners) */
function observeOffscreen(el) {
  if (!el || typeof IntersectionObserver === 'undefined') return () => {};
  const io = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      el.dataset.pwOffscreen = entry.isIntersecting ? 'false' : 'true';
    }
  }, { rootMargin: '80px' });
  io.observe(el);
  return () => io.disconnect();
}

/* Fixed-substep damped harmonic oscillator for touch-driven springs */
function createSpring({ stiffness = 340, damping = 32, mass = 1, value = 0 } = {}) {
  return {
    stiffness,
    damping,
    mass,
    value,
    target: value,
    velocity: 0,
    step(dtMs) {
      let remaining = Math.min(0.05, dtMs / 1000);
      while (remaining > 0) {
        const dt = Math.min(0.008, remaining);
        const fSpring = -this.stiffness * (this.value - this.target);
        const fDamp = -this.damping * this.velocity;
        const accel = (fSpring + fDamp) / this.mass;
        this.velocity += accel * dt;
        this.value += this.velocity * dt;
        remaining -= dt;
      }
      const atRest = Math.abs(this.value - this.target) < 0.001 && Math.abs(this.velocity) < 0.01;
      if (atRest) {
        this.value = this.target;
        this.velocity = 0;
      }
      return !atRest;
    },
    snap(val) {
      this.value = val;
      this.target = val;
      this.velocity = 0;
    },
  };
}

function elSvg(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  return node;
}

function drawStroke(pathEl, dur = DUR.base, delay = 0) {
  if (!pathEl) return;
  let len = 36;
  try { len = Math.ceil(pathEl.getTotalLength()); } catch { /* detached fallback */ }
  pathEl.style.transition = 'none';
  pathEl.style.strokeDasharray = `${len}`;
  if (isReducedMotion()) {
    pathEl.style.strokeDashoffset = '0';
    return;
  }
  pathEl.style.strokeDashoffset = `${len}`;
  void pathEl.getBoundingClientRect();
  pathEl.style.transition = `stroke-dashoffset ${dur}ms cubic-bezier(0.22, 1, 0.36, 1) ${delay}ms`;
  pathEl.style.strokeDashoffset = '0';
}

/* =====================================================================
 * 1. STATE WORDS (cross-fade + 8px vertical slide, zero layout jump)
 * ===================================================================== */
function createStateText(el, opts = {}) {
  const align = opts.align || 'start';
  const duration = opts.duration || DUR.base;
  const distance = opts.distance ?? 8;
  el.classList.add('pw-state-text');
  el.dataset.align = align;

  const layers = [];
  let currentText = opts.initial ?? el.textContent ?? '';
  el.textContent = '';

  function makeLayer(text, opacity, y) {
    const span = document.createElement('span');
    span.className = 'pw-state-layer';
    span.textContent = text;
    span.style.opacity = String(opacity);
    span.style.transform = `translate3d(0, ${y}px, 0)`;
    el.appendChild(span);
    return { node: span, opacity, y, fromOp: opacity, fromY: y, toOp: opacity, toY: y, elapsed: 0, dur: 0, active: false };
  }

  let activeLayer = makeLayer(currentText, 1, 0);
  layers.push(activeLayer);
  let cancelRaf = null;

  function applyLayer(l) {
    l.node.style.opacity = l.opacity.toFixed(4);
    l.node.style.transform = `translate3d(0, ${l.y.toFixed(2)}px, 0)`;
  }

  function startLoop() {
    if (cancelRaf) return;
    cancelRaf = scheduleTask((dt) => {
      let running = false;
      for (let i = layers.length - 1; i >= 0; i--) {
        const l = layers[i];
        if (!l.active) continue;
        l.elapsed += dt;
        const p = Math.min(1, l.elapsed / l.dur);
        const e = easeOut(p);
        l.opacity = lerp(l.fromOp, l.toOp, e);
        l.y = lerp(l.fromY, l.toY, e);
        applyLayer(l);
        if (p >= 1) {
          l.active = false;
          if (l !== activeLayer) {
            l.node.remove();
            layers.splice(i, 1);
          }
        } else {
          running = true;
        }
      }
      if (!running) cancelRaf = null;
      return running;
    });
  }

  function set(nextText, direction = 1) {
    const text = String(nextText ?? '');
    if (text === currentText) return;
    currentText = text;

    if (isReducedMotion()) {
      for (const l of layers) l.node.remove();
      layers.length = 0;
      activeLayer = makeLayer(text, 1, 0);
      layers.push(activeLayer);
      return;
    }

    const dir = direction >= 0 ? 1 : -1;
    // Interrupt all existing layers smoothly from their live opacity/y
    for (const l of layers) {
      l.fromOp = l.opacity;
      l.fromY = l.y;
      l.toOp = 0;
      l.toY = -dir * distance;
      l.elapsed = 0;
      l.dur = Math.max(80, duration * 0.72);
      l.active = true;
      l.node.setAttribute('aria-hidden', 'true');
    }

    const nextLayer = makeLayer(text, 0, dir * distance);
    nextLayer.toOp = 1;
    nextLayer.toY = 0;
    nextLayer.dur = duration;
    nextLayer.active = true;
    activeLayer = nextLayer;
    layers.push(nextLayer);
    startLoop();
  }

  return {
    set,
    get: () => currentText,
    destroy() {
      if (cancelRaf) cancelRaf();
      cancelRaf = null;
    },
  };
}

/* =====================================================================
 * 2. ROLLING NUMBERS & TABULAR TIMER
 * ===================================================================== */
function createRollingNumber(el, opts = {}) {
  const format = opts.format || ((v) => String(v));
  const duration = opts.duration || DUR.base;
  el.classList.add('pw-num');
  el.dir = 'ltr'; // every digit has a box of its own, and on an Arabic page the boxes would stand the other way round: 02 for 20

  let value = opts.initial ?? 0;
  let renderedStr = '';
  const slots = [];
  let cancelRaf = null;

  function makeSlot(ch) {
    const wrap = document.createElement('span');
    wrap.className = 'pw-num-slot';
    if (!/\d/.test(ch)) wrap.dataset.sep = 'true';
    const d = document.createElement('span');
    d.className = 'pw-num-digit';
    d.textContent = ch;
    wrap.appendChild(d);
    return { wrap, layers: [{ node: d, op: 1, y: 0, fromOp: 1, fromY: 0, toOp: 1, toY: 0, elapsed: 0, dur: 0, active: false }], char: ch };
  }

  function syncSlots(nextStr, dir) {
    const reduced = isReducedMotion();
    if (nextStr.length !== slots.length) {
      el.textContent = '';
      slots.length = 0;
      for (const ch of nextStr) {
        const s = makeSlot(ch);
        slots.push(s);
        el.appendChild(s.wrap);
      }
      renderedStr = nextStr;
      return;
    }

    let needLoop = false;
    for (let i = 0; i < nextStr.length; i++) {
      const ch = nextStr[i];
      const slot = slots[i];
      if (ch === slot.char) continue;
      slot.char = ch;
      slot.wrap.dataset.sep = /\d/.test(ch) ? 'false' : 'true';
      if (reduced) {
        slot.layers.forEach((l, idx) => { if (idx > 0) l.node.remove(); });
        slot.layers.length = 1;
        slot.layers[0].node.textContent = ch;
        slot.layers[0].node.style.opacity = '1';
        slot.layers[0].node.style.transform = 'translate3d(0,0,0)';
        slot.layers[0].op = 1;
        slot.layers[0].y = 0;
        slot.layers[0].active = false;
        continue;
      }

      const dDir = dir >= 0 ? 1 : -1;
      for (const l of slot.layers) {
        l.fromOp = l.op;
        l.fromY = l.y;
        l.toOp = 0;
        l.toY = -dDir * 95;
        l.elapsed = 0;
        l.dur = duration * 0.85;
        l.active = true;
      }
      const nextNode = document.createElement('span');
      nextNode.className = 'pw-num-digit';
      nextNode.textContent = ch;
      nextNode.style.opacity = '0';
      nextNode.style.transform = `translate3d(0, ${dDir * 95}%, 0)`;
      slot.wrap.appendChild(nextNode);
      slot.layers.push({
        node: nextNode, op: 0, y: dDir * 95, fromOp: 0, fromY: dDir * 95,
        toOp: 1, toY: 0, elapsed: 0, dur: duration, active: true,
      });
      needLoop = true;
    }
    renderedStr = nextStr;
    if (needLoop && !cancelRaf) {
      cancelRaf = scheduleTask((dt) => {
        let running = false;
        for (const slot of slots) {
          for (let i = slot.layers.length - 1; i >= 0; i--) {
            const l = slot.layers[i];
            if (!l.active) continue;
            l.elapsed += dt;
            const p = Math.min(1, l.elapsed / l.dur);
            const e = easeOut(p);
            l.op = lerp(l.fromOp, l.toOp, e);
            l.y = lerp(l.fromY, l.toY, e);
            l.node.style.opacity = l.op.toFixed(4);
            l.node.style.transform = `translate3d(0, ${l.y.toFixed(2)}%, 0)`;
            if (p >= 1) {
              l.active = false;
              if (l.toOp === 0 && slot.layers.length > 1) {
                l.node.remove();
                slot.layers.splice(i, 1);
              }
            } else {
              running = true;
            }
          }
        }
        if (!running) cancelRaf = null;
        return running;
      });
    }
  }

  syncSlots(format(value), 1);

  return {
    set(nextVal) {
      const dir = nextVal >= value ? 1 : -1;
      value = nextVal;
      const nextStr = format(value);
      if (nextStr !== renderedStr) syncSlots(nextStr, dir);
    },
    get: () => value,
    destroy() {
      if (cancelRaf) cancelRaf();
      cancelRaf = null;
    },
  };
}

function createTimer(el, opts = {}) {
  el.classList.add('pw-timer');
  const formatSeconds = (total) => {
    const s = Math.max(0, Math.floor(total));
    const hh = String(Math.floor(s / 3600)).padStart(2, '0');
    const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
    const ss = String(s % 60).padStart(2, '0');
    return `${hh}:${mm}:${ss}`;
  };
  const roller = createRollingNumber(el, { initial: opts.initialSeconds ?? 0, format: formatSeconds, duration: DUR.base });
  let baseSeconds = opts.initialSeconds ?? 0;
  let running = false;
  let startedAt = 0;
  let timeoutId = 0;

  function clearTick() {
    if (timeoutId) {
      clearTimeout(timeoutId);
      timeoutId = 0;
    }
  }

  function currentSeconds() {
    if (!running) return baseSeconds;
    return baseSeconds + (Date.now() - startedAt) / 1000;
  }

  function scheduleNext() {
    clearTick();
    if (!running || (typeof document !== 'undefined' && document.hidden)) return;
    const sec = currentSeconds();
    roller.set(Math.floor(sec));
    const wait = 1000 - ((sec * 1000) % 1000) + 12;
    timeoutId = setTimeout(scheduleNext, wait);
  }

  const unVis = onVisibilityChange((hidden) => {
    if (hidden) clearTick();
    else if (running) scheduleNext();
  });

  if (opts.autoStart) start();

  function start() {
    if (running) return;
    running = true;
    startedAt = Date.now();
    scheduleNext();
  }

  function pause() {
    if (!running) return;
    baseSeconds = currentSeconds();
    running = false;
    clearTick();
  }

  function reset(sec = 0) {
    baseSeconds = sec;
    startedAt = Date.now();
    roller.set(Math.floor(sec));
    if (running) scheduleNext();
  }

  return {
    start,
    pause,
    reset,
    isRunning: () => running,
    getSeconds: () => Math.floor(currentSeconds()),
    destroy() {
      clearTick();
      unVis();
      roller.destroy();
    },
  };
}

/* =====================================================================
 * 3. SEARCH STEPS
 * ===================================================================== */
function createSearchSteps(el, items = []) {
  el.classList.add('pw-steps');
  const rows = new Map();
  const cleanups = [observeOffscreen(el)];

  function renderIcon(iconHost, status) {
    iconHost.textContent = '';
    if (status === 'waiting') {
      const svg = elSvg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
      svg.appendChild(elSvg('circle', { cx: 12, cy: 12, r: 8.5, fill: 'none', stroke: 'var(--pw-muted)', 'stroke-width': 1.6, opacity: 0.65 }));
      svg.appendChild(elSvg('path', { d: 'M12 7.5V12l3 1.8', class: 'pw-step-path', stroke: 'var(--pw-muted)', 'stroke-width': 1.6, opacity: 0.65 }));
      iconHost.appendChild(svg);
    } else if (status === 'active') {
      const spin = document.createElement('span');
      spin.className = 'pw-step-spinner';
      spin.setAttribute('aria-hidden', 'true');
      iconHost.appendChild(spin);
    } else if (status === 'done') {
      const svg = elSvg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
      svg.appendChild(elSvg('circle', { cx: 12, cy: 12, r: 9, fill: 'var(--pw-accent-soft)', stroke: 'var(--pw-accent)', 'stroke-width': 1.8 }));
      const check = elSvg('path', { d: 'M8 12.2l2.7 2.8L16.2 9.2', class: 'pw-step-path', stroke: 'var(--pw-accent)', 'stroke-width': 2.2 });
      svg.appendChild(check);
      iconHost.appendChild(svg);
      drawStroke(check, DUR.base, 30);
    } else if (status === 'failed') {
      const svg = elSvg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
      svg.appendChild(elSvg('circle', { cx: 12, cy: 12, r: 9, fill: 'var(--pw-amber-soft)', stroke: 'var(--pw-amber)', 'stroke-width': 1.7 }));
      const x1 = elSvg('path', { d: 'M9 9l6 6', class: 'pw-step-path', stroke: 'var(--pw-amber)', 'stroke-width': 2 });
      const x2 = elSvg('path', { d: 'M15 9l-6 6', class: 'pw-step-path', stroke: 'var(--pw-amber)', 'stroke-width': 2 });
      svg.appendChild(x1);
      svg.appendChild(x2);
      iconHost.appendChild(svg);
      drawStroke(x1, 160, 0);
      drawStroke(x2, 160, 60);
    } else if (status === 'skipped') {
      const svg = elSvg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
      svg.appendChild(elSvg('circle', { cx: 12, cy: 12, r: 8.5, fill: 'none', stroke: 'var(--pw-muted)', 'stroke-width': 1.6, opacity: 0.5 }));
      const dash = elSvg('path', { d: 'M8.5 12h7', class: 'pw-step-path', stroke: 'var(--pw-muted)', 'stroke-width': 1.8, opacity: 0.7 });
      svg.appendChild(dash);
      iconHost.appendChild(svg);
      drawStroke(dash, 160, 0);
    }
  }

  let cancelProgRaf = null;
  function ensureProgLoop() {
    if (cancelProgRaf) return;
    cancelProgRaf = scheduleTask((dt) => {
      let running = false;
      rows.forEach((row) => {
        if (!row.progActive) return;
        row.progCurrent = lerp(row.progCurrent, row.progTarget, Math.min(1, dt / 90));
        if (Math.abs(row.progCurrent - row.progTarget) < 0.002) {
          row.progCurrent = row.progTarget;
          row.progActive = false;
        } else {
          running = true;
        }
        row.bar.style.transform = `scaleX(${row.progCurrent.toFixed(4)})`;
      });
      if (!running) cancelProgRaf = null;
      return running;
    });
  }

  function addRow(item) {
    const li = document.createElement('li');
    li.className = 'pw-step';
    li.dataset.stepId = item.id;
    li.dataset.status = item.status || 'waiting';

    const icon = document.createElement('span');
    icon.className = 'pw-step-icon';
    renderIcon(icon, li.dataset.status);

    const label = document.createElement('span');
    label.className = 'pw-step-label';
    label.textContent = item.label || '';

    const statusHost = document.createElement('span');
    statusHost.className = 'pw-step-status';
    const statusText = createStateText(statusHost, { initial: item.statusText || '', align: 'end', distance: 6 });

    const track = document.createElement('div');
    track.className = 'pw-step-track';
    const bar = document.createElement('div');
    bar.className = 'pw-step-bar';
    track.appendChild(bar);

    li.append(icon, label, statusHost, track);
    el.appendChild(li);

    const record = {
      li, icon, label, statusText, bar,
      status: li.dataset.status,
      progCurrent: typeof item.progress === 'number' ? clamp(item.progress, 0, 1) : 0,
      progTarget: typeof item.progress === 'number' ? clamp(item.progress, 0, 1) : 0,
      progActive: false,
    };
    applyProgress(record, item.progress);
    rows.set(item.id, record);
  }

  function applyProgress(row, p) {
    if (p === null || p === undefined) {
      row.bar.classList.add('pw-step-bar-indet');
      row.bar.style.transform = '';
      row.progActive = false;
    } else {
      row.bar.classList.remove('pw-step-bar-indet');
      const target = clamp(p, 0, 1);
      row.progTarget = target;
      if (isReducedMotion()) {
        row.progCurrent = target;
        row.progActive = false;
        row.bar.style.transform = `scaleX(${target.toFixed(4)})`;
      } else {
        row.progActive = true;
        ensureProgLoop();
      }
    }
  }

  el.textContent = '';
  items.forEach(addRow);

  return {
    update(id, patch = {}) {
      const row = rows.get(id);
      if (!row) return;
      if (patch.label !== undefined) row.label.textContent = patch.label;
      if (patch.status !== undefined && patch.status !== row.status) {
        row.status = patch.status;
        row.li.dataset.status = patch.status;
        renderIcon(row.icon, patch.status);
      }
      if (patch.statusText !== undefined) row.statusText.set(patch.statusText);
      if ('progress' in patch) applyProgress(row, patch.progress);
    },
    destroy() {
      if (cancelProgRaf) cancelProgRaf();
      rows.forEach((r) => r.statusText.destroy());
      cleanups.forEach((fn) => fn());
    },
  };
}

/* =====================================================================
 * 4. BOTTOM SHEET & SIDE PANEL (spring, drag follow, sink, focus trap)
 * ===================================================================== */
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function createSheet(sheetEl, opts = {}) {
  const modeOpt = opts.mode || 'auto'; // 'bottom' | 'side' | 'auto'
  const pageEl = opts.pageEl || null;
  const onOpenChange = opts.onOpenChange || (() => {});

  const scrim = document.createElement('div');
  scrim.className = 'pw-scrim';
  scrim.setAttribute('aria-hidden', 'true');
  document.body.appendChild(scrim);

  sheetEl.classList.add('pw-sheet');
  sheetEl.setAttribute('role', 'dialog');
  sheetEl.setAttribute('aria-modal', 'true');
  sheetEl.setAttribute('tabindex', '-1');

  let open = false;
  let modeOverride = null;
  let mode = resolveMode();
  let lastFocused = null;
  let dragging = false;
  let dragStart = 0;
  let dragOffset = 0;
  let lastPointer = 0;
  let lastTime = 0;
  let velocity = 0;
  let cancelRaf = null;

  const spring = createSpring({ stiffness: 340, damping: 32, mass: 1, value: 0 });

  function resolveMode() {
    if (modeOverride) return modeOverride;
    if (modeOpt === 'auto') return window.innerWidth >= 768 ? 'side' : 'bottom';
    return modeOpt;
  }

  function applyMode() {
    mode = resolveMode();
    sheetEl.dataset.mode = mode;
  }

  function sheetSize() {
    const r = sheetEl.getBoundingClientRect();
    return mode === 'bottom' ? Math.max(220, r.height) : Math.max(280, r.width);
  }

  function render(p) {
    const clampedP = clamp(p, 0, 1.08);
    const dim = clamp(p, 0, 1);
    const dist = (1 - p) * (sheetSize() + 24);
    if (mode === 'bottom') {
      sheetEl.style.transform = `translate3d(0, ${dist.toFixed(1)}px, 0)`;
    } else {
      sheetEl.style.transform = `translate3d(${dist.toFixed(1)}px, 0, 0)`;
    }
    sheetEl.style.opacity = clamp(p * 1.6, 0, 1).toFixed(4);
    scrim.style.opacity = dim.toFixed(4);

    if (pageEl) {
      const s = 1 - dim * 0.036;
      const ty = dim * 6;
      pageEl.style.transform = dim > 0.001 ? `translate3d(0, ${ty.toFixed(1)}px, 0) scale(${s.toFixed(4)})` : '';
    }
    void clampedP;
  }

  function startSpring() {
    if (cancelRaf) return;
    cancelRaf = scheduleTask((dt) => {
      const alive = spring.step(dt);
      render(spring.value);
      if (!alive) {
        cancelRaf = null;
        if (spring.target === 0 && !open) {
          sheetEl.dataset.open = 'false';
          scrim.dataset.open = 'false';
          sheetEl.hidden = true;
          delete document.documentElement.dataset.pwSheetOpen;
          if (pageEl) {
            pageEl.style.transform = '';
            pageEl.removeAttribute('aria-hidden');
            if ('inert' in pageEl) pageEl.inert = false;
          }
        }
      }
      return alive;
    });
  }

  function setOpen(next, initialVel = 0) {
    if (next === open && !dragging) return;
    applyMode();
    open = next;
    onOpenChange(open);

    if (open) {
      lastFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      sheetEl.hidden = false;
      sheetEl.dataset.open = 'true';
      scrim.dataset.open = 'true';
      document.documentElement.dataset.pwSheetOpen = mode;
      if (pageEl) {
        pageEl.setAttribute('aria-hidden', 'true');
        if ('inert' in pageEl) pageEl.inert = true;
      }
      if (isReducedMotion()) {
        spring.snap(1);
        render(1);
      } else {
        spring.target = 1;
        spring.velocity += initialVel;
        startSpring();
      }
      const focusable = sheetEl.querySelectorAll(FOCUSABLE);
      const target = focusable[0] || sheetEl;
      requestAnimationFrame(() => { if (open) target.focus({ preventScroll: true }); });
    } else {
      if (isReducedMotion()) {
        spring.snap(0);
        render(0);
        sheetEl.dataset.open = 'false';
        scrim.dataset.open = 'false';
        sheetEl.hidden = true;
        delete document.documentElement.dataset.pwSheetOpen;
        if (pageEl) {
          pageEl.style.transform = '';
          pageEl.removeAttribute('aria-hidden');
          if ('inert' in pageEl) pageEl.inert = false;
        }
      } else {
        spring.target = 0;
        spring.velocity += initialVel;
        startSpring();
      }
      if (lastFocused && document.contains(lastFocused)) {
        lastFocused.focus({ preventScroll: true });
      }
    }
  }

  function onKeydown(e) {
    if (!open) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      setOpen(false);
      return;
    }
    if (e.key !== 'Tab') return;
    const list = Array.from(sheetEl.querySelectorAll(FOCUSABLE)).filter((n) => n.offsetParent !== null);
    if (list.length === 0) { e.preventDefault(); sheetEl.focus(); return; }
    const first = list[0];
    const last = list[list.length - 1];
    if (e.shiftKey && (document.activeElement === first || document.activeElement === sheetEl)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  const handle = sheetEl.querySelector('.pw-sheet-handle') || sheetEl;
  function onPointerDown(e) {
    if (!open || (e.button !== 0 && e.pointerType === 'mouse')) return;
    if (mode === 'bottom' && !handle.contains(e.target) && sheetEl.querySelector('.pw-sheet-body')?.scrollTop > 0) return;
    if (e.target.closest('button, input, textarea, select, a') && e.target !== handle) return;
    dragging = true;
    if (cancelRaf) { cancelRaf(); cancelRaf = null; }
    dragStart = mode === 'bottom' ? e.clientY : e.clientX;
    lastPointer = dragStart;
    lastTime = performance.now();
    dragOffset = 0;
    velocity = 0;
    sheetEl.setPointerCapture?.(e.pointerId);
  }

  function onPointerMove(e) {
    if (!dragging) return;
    const cur = mode === 'bottom' ? e.clientY : e.clientX;
    const now = performance.now();
    const dt = Math.max(1, now - lastTime);
    velocity = ((cur - lastPointer) / dt) * 1000;
    lastPointer = cur;
    lastTime = now;
    const raw = cur - dragStart;
    const size = sheetSize();
    dragOffset = raw < 0 ? raw * 0.14 : raw; // light rubber-band when pulling past open
    spring.value = 1 - dragOffset / size;
    render(spring.value);
  }

  function onPointerUp(e) {
    if (!dragging) return;
    dragging = false;
    sheetEl.releasePointerCapture?.(e.pointerId);
    const size = sheetSize();
    const shouldClose = dragOffset > size * 0.32 || velocity > 550;
    const normVel = -(velocity / size);
    if (shouldClose) setOpen(false, normVel);
    else {
      spring.target = 1;
      spring.velocity = normVel;
      startSpring();
    }
  }

  function onResize() {
    applyMode();
    if (open) render(spring.value);
  }

  const closeBtns = sheetEl.querySelectorAll('[data-sheet-close]');
  const onCloseClick = () => setOpen(false);
  closeBtns.forEach((b) => b.addEventListener('click', onCloseClick));
  scrim.addEventListener('click', onCloseClick);
  document.addEventListener('keydown', onKeydown);
  sheetEl.addEventListener('pointerdown', onPointerDown);
  sheetEl.addEventListener('pointermove', onPointerMove);
  sheetEl.addEventListener('pointerup', onPointerUp);
  sheetEl.addEventListener('pointercancel', onPointerUp);
  window.addEventListener('resize', onResize, { passive: true });

  applyMode();
  sheetEl.hidden = true;
  render(0);

  return {
    open: (overrideMode) => { modeOverride = overrideMode || null; setOpen(true); },
    close: () => setOpen(false),
    toggle: () => setOpen(!open),
    isOpen: () => open,
    destroy() {
      if (cancelRaf) cancelRaf();
      closeBtns.forEach((b) => b.removeEventListener('click', onCloseClick));
      scrim.removeEventListener('click', onCloseClick);
      document.removeEventListener('keydown', onKeydown);
      sheetEl.removeEventListener('pointerdown', onPointerDown);
      sheetEl.removeEventListener('pointermove', onPointerMove);
      sheetEl.removeEventListener('pointerup', onPointerUp);
      sheetEl.removeEventListener('pointercancel', onPointerUp);
      window.removeEventListener('resize', onResize);
      delete document.documentElement.dataset.pwSheetOpen;
      scrim.remove();
      if (pageEl) {
        pageEl.style.transform = '';
        pageEl.removeAttribute('aria-hidden');
        if ('inert' in pageEl) pageEl.inert = false;
      }
    },
  };
}

/* =====================================================================
 * 5. CHOICE CARDS (gliding edge of light)
 * ===================================================================== */
function createChoiceCards(groupEl, opts = {}) {
  const onChange = opts.onChange || (() => {});
  groupEl.classList.add('pw-choices');
  groupEl.setAttribute('role', 'radiogroup');

  const beam = document.createElement('div');
  beam.className = 'pw-choice-beam';
  beam.setAttribute('aria-hidden', 'true');
  const edge = document.createElement('div');
  edge.className = 'pw-choice-edge';
  edge.setAttribute('aria-hidden', 'true');
  groupEl.append(beam, edge);

  const cards = Array.from(groupEl.querySelectorAll('.pw-choice'));
  let selectedIdx = Math.max(0, cards.findIndex((c) => c.getAttribute('aria-checked') === 'true'));
  let cur = { x: 0, y: 0, w: 1, h: 1, op: 0 };
  let start = { ...cur };
  let target = { ...cur };
  let elapsed = 0;
  let cancelRaf = null;

  function measureCard(card) {
    const gr = groupEl.getBoundingClientRect();
    const cr = card.getBoundingClientRect();
    return { x: cr.left - gr.left, y: cr.top - gr.top, w: Math.max(1, cr.width), h: Math.max(1, cr.height), op: 1 };
  }

  function apply() {
    beam.style.width = `${cur.w.toFixed(1)}px`;
    beam.style.height = `${cur.h.toFixed(1)}px`;
    beam.style.borderWidth = '1.5px';
    beam.style.transform = `translate3d(${cur.x.toFixed(1)}px, ${cur.y.toFixed(1)}px, 0)`;
    beam.style.opacity = cur.op.toFixed(4);
    edge.style.transform = `translate3d(${cur.x.toFixed(1)}px, ${(cur.y + 8).toFixed(1)}px, 0) scaleY(${(Math.max(12, cur.h - 16) / 100).toFixed(4)})`;
    edge.style.height = '100px';
    edge.style.opacity = cur.op.toFixed(4);
  }

  function applyExactBorder(box) {
    beam.style.width = `${box.w.toFixed(1)}px`;
    beam.style.height = `${box.h.toFixed(1)}px`;
    beam.style.borderWidth = '1.5px';
    beam.style.transform = `translate3d(${box.x.toFixed(1)}px, ${box.y.toFixed(1)}px, 0)`;
    beam.style.opacity = box.op.toFixed(4);
    edge.style.height = `${Math.max(16, box.h - 16).toFixed(1)}px`;
    edge.style.transform = `translate3d(${box.x.toFixed(1)}px, ${(box.y + 8).toFixed(1)}px, 0)`;
    edge.style.opacity = box.op.toFixed(4);
  }

  function moveTo(idx, immediate = false) {
    const card = cards[idx];
    if (!card) return;
    selectedIdx = idx;
    cards.forEach((c, i) => {
      c.setAttribute('aria-checked', i === idx ? 'true' : 'false');
      c.setAttribute('tabindex', i === idx ? '0' : '-1');
    });

    const box = measureCard(card);
    if (immediate || isReducedMotion()) {
      cur = { ...box };
      target = { ...box };
      applyExactBorder(cur);
      return;
    }

    start = { ...cur };
    target = { ...box };
    elapsed = 0;
    beam.style.width = '100px';
    beam.style.height = '100px';
    beam.style.borderWidth = '1.5px';
    if (cancelRaf) return;
    cancelRaf = scheduleTask((dt) => {
      elapsed += dt;
      const p = Math.min(1, elapsed / DUR.base);
      const e = easeOut(p);
      cur.x = lerp(start.x, target.x, e);
      cur.y = lerp(start.y, target.y, e);
      cur.w = lerp(start.w, target.w, e);
      cur.h = lerp(start.h, target.h, e);
      cur.op = lerp(start.op, target.op, e);
      if (p >= 1) {
        cur = { ...target };
        applyExactBorder(cur);
        cancelRaf = null;
        return false;
      }
      apply();
      return true;
    });
  }

  const onClick = (e) => {
    const card = e.currentTarget;
    const idx = cards.indexOf(card);
    if (idx >= 0) {
      moveTo(idx);
      onChange(card.dataset.value ?? String(idx), idx);
    }
  };

  const onKey = (e) => {
    if (!['ArrowDown', 'ArrowUp', 'ArrowRight', 'ArrowLeft'].includes(e.key)) return;
    e.preventDefault();
    const delta = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : -1;
    const next = (selectedIdx + delta + cards.length) % cards.length;
    moveTo(next);
    cards[next].focus();
    onChange(cards[next].dataset.value ?? String(next), next);
  };

  cards.forEach((c) => {
    c.setAttribute('role', 'radio');
    c.addEventListener('click', onClick);
    c.addEventListener('keydown', onKey);
  });

  const ro = typeof ResizeObserver !== 'undefined'
    ? new ResizeObserver(() => moveTo(selectedIdx, true))
    : null;
  ro?.observe(groupEl);

  requestAnimationFrame(() => moveTo(selectedIdx, true));

  return {
    select(valueOrIdx) {
      const idx = typeof valueOrIdx === 'number'
        ? valueOrIdx
        : cards.findIndex((c) => c.dataset.value === valueOrIdx);
      if (idx >= 0) moveTo(idx);
    },
    destroy() {
      if (cancelRaf) cancelRaf();
      ro?.disconnect();
      cards.forEach((c) => {
        c.removeEventListener('click', onClick);
        c.removeEventListener('keydown', onKey);
      });
      beam.remove();
      edge.remove();
    },
  };
}

/* =====================================================================
 * 6. SWITCH, CHECKBOX & SEGMENTED CONTROL
 * ===================================================================== */
function createSwitch(el, opts = {}) {
  const onChange = opts.onChange || (() => {});
  el.classList.add('pw-switch');
  el.setAttribute('role', 'switch');

  const track = el.querySelector('.pw-switch-track') || (() => {
    const t = document.createElement('span');
    t.className = 'pw-switch-track';
    const th = document.createElement('span');
    th.className = 'pw-switch-thumb';
    t.appendChild(th);
    el.appendChild(t);
    return t;
  })();
  const thumb = track.querySelector('.pw-switch-thumb');

  let checked = opts.checked ?? (el.getAttribute('aria-checked') === 'true');
  let pressed = false;
  let tx = checked ? 22 : 0;
  let sx = 1;
  let cancelRaf = null;

  function render() {
    thumb.style.transform = `translate3d(${tx.toFixed(2)}px, 0, 0) scaleX(${sx.toFixed(3)})`;
  }

  function animateTo(nextChecked, isPressed = false) {
    checked = nextChecked;
    pressed = isPressed;
    el.setAttribute('aria-checked', String(checked));
    const targetX = checked ? 22 : 0;
    const targetSx = pressed ? 1.18 : 1;
    if (isReducedMotion()) {
      tx = targetX;
      sx = 1;
      render();
      return;
    }
    if (cancelRaf) return;
    cancelRaf = scheduleTask((dt) => {
      const k = Math.min(1, dt / 60);
      tx = lerp(tx, checked ? 22 : 0, k * 0.78);
      sx = lerp(sx, pressed ? 1.18 : 1, k * 0.85);
      render();
      const done = Math.abs(tx - (checked ? 22 : 0)) < 0.08 && Math.abs(sx - (pressed ? 1.18 : 1)) < 0.006;
      if (done) {
        tx = checked ? 22 : 0;
        sx = pressed ? 1.18 : 1;
        render();
        cancelRaf = null;
      }
      return !done;
    });
  }

  const onDown = () => animateTo(checked, true);
  const onUp = () => animateTo(checked, false);
  const onClick = () => {
    animateTo(!checked, false);
    onChange(checked);
  };

  el.addEventListener('pointerdown', onDown);
  el.addEventListener('pointerup', onUp);
  el.addEventListener('pointerleave', onUp);
  el.addEventListener('click', onClick);
  animateTo(checked, false);

  return {
    set(val) { animateTo(Boolean(val), false); },
    get: () => checked,
    destroy() {
      if (cancelRaf) cancelRaf();
      el.removeEventListener('pointerdown', onDown);
      el.removeEventListener('pointerup', onUp);
      el.removeEventListener('pointerleave', onUp);
      el.removeEventListener('click', onClick);
    },
  };
}

function createCheckbox(el, opts = {}) {
  const onChange = opts.onChange || (() => {});
  el.classList.add('pw-check');
  el.setAttribute('role', 'checkbox');

  let box = el.querySelector('.pw-check-box');
  if (!box) {
    box = document.createElement('span');
    box.className = 'pw-check-box';
    el.prepend(box);
  }

  let state = opts.state || el.getAttribute('aria-checked') || 'false'; // 'true' | 'false' | 'mixed'

  function render(animate = true) {
    el.setAttribute('aria-checked', state);
    box.textContent = '';
    if (state === 'true') {
      const svg = elSvg('svg', { viewBox: '0 0 16 16', class: 'pw-check-svg', 'aria-hidden': 'true' });
      const p = elSvg('path', { d: 'M3 8.3l3.2 3.2L13 4.8' });
      svg.appendChild(p);
      box.appendChild(svg);
      if (animate) drawStroke(p, 180, 0);
    } else if (state === 'mixed') {
      const svg = elSvg('svg', { viewBox: '0 0 16 16', class: 'pw-check-svg', 'aria-hidden': 'true' });
      const p = elSvg('path', { d: 'M3.5 8h9' });
      svg.appendChild(p);
      box.appendChild(svg);
      if (animate) drawStroke(p, 150, 0);
    }
  }

  const onClick = () => {
    state = state === 'true' ? 'false' : 'true';
    render(true);
    onChange(state);
  };

  el.addEventListener('click', onClick);
  render(false);

  return {
    set(next) {
      state = next === true ? 'true' : next === false ? 'false' : String(next);
      render(true);
    },
    get: () => state,
    destroy() {
      el.removeEventListener('click', onClick);
    },
  };
}

function createSegmentedControl(el, opts = {}) {
  const onChange = opts.onChange || (() => {});
  el.classList.add('pw-seg');
  el.setAttribute('role', 'group');

  const buttons = Array.from(el.querySelectorAll('.pw-seg-btn'));
  const pill = document.createElement('div');
  pill.className = 'pw-seg-pill';
  pill.setAttribute('aria-hidden', 'true');
  const capL = document.createElement('span');
  capL.className = 'pw-seg-cap-l';
  const capM = document.createElement('span');
  capM.className = 'pw-seg-cap-m';
  const capR = document.createElement('span');
  capR.className = 'pw-seg-cap-r';
  pill.append(capL, capM, capR);
  el.prepend(pill);

  let idx = Math.max(0, buttons.findIndex((b) => b.getAttribute('aria-pressed') === 'true' || b.dataset.value === opts.value));
  let curX = 0;
  let curW = 40;
  let startX = 0;
  let startW = 40;
  let targetX = 0;
  let targetW = 40;
  let elapsed = 0;
  let cancelRaf = null;

  function apply(x, w) {
    const mid = Math.max(0, w - 20);
    pill.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0)`;
    // Slight 0.02 scaleX padding eliminates subpixel seam against left/right caps
    capM.style.transform = `translate3d(-0.5px, 0, 0) scaleX(${((mid + 1) / 100).toFixed(4)})`;
    capR.style.transform = `translate3d(${(mid - 100).toFixed(2)}px, 0, 0)`;
  }

  function select(nextIdx, immediate = false) {
    if (nextIdx < 0 || nextIdx >= buttons.length) return;
    idx = nextIdx;
    buttons.forEach((b, i) => b.setAttribute('aria-pressed', i === idx ? 'true' : 'false'));
    const er = el.getBoundingClientRect();
    const br = buttons[idx].getBoundingClientRect();
    targetX = br.left - er.left - 4;
    targetW = Math.max(24, br.width);

    if (immediate || isReducedMotion() || er.width === 0) {
      curX = targetX;
      curW = targetW;
      apply(curX, curW);
      return;
    }

    startX = curX;
    startW = curW;
    elapsed = 0;
    if (cancelRaf) return;
    cancelRaf = scheduleTask((dt) => {
      elapsed += dt;
      const p = Math.min(1, elapsed / DUR.base);
      const e = easeOut(p);
      curX = lerp(startX, targetX, e);
      curW = lerp(startW, targetW, e);
      apply(curX, curW);
      if (p >= 1) {
        cancelRaf = null;
        return false;
      }
      return true;
    });
  }

  const onClick = (e) => {
    const b = e.currentTarget;
    const i = buttons.indexOf(b);
    if (i >= 0) {
      select(i);
      onChange(b.dataset.value ?? String(i), i);
    }
  };

  buttons.forEach((b) => b.addEventListener('click', onClick));
  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => select(idx, true)) : null;
  ro?.observe(el);
  requestAnimationFrame(() => select(idx, true));

  return {
    select(valOrIdx) {
      const i = typeof valOrIdx === 'number'
        ? valOrIdx
        : buttons.findIndex((b) => b.dataset.value === valOrIdx);
      if (i >= 0) select(i);
    },
    getValue: () => buttons[idx]?.dataset.value ?? String(idx),
    destroy() {
      if (cancelRaf) cancelRaf();
      ro?.disconnect();
      buttons.forEach((b) => b.removeEventListener('click', onClick));
      pill.remove();
    },
  };
}

/* =====================================================================
 * 7. BOTTOM TAB BAR (gliding emerald light + draw-once icon)
 * ===================================================================== */
function createTabBar(navEl, opts = {}) {
  const onChange = opts.onChange || (() => {});
  navEl.classList.add('pw-tabbar');
  navEl.setAttribute('role', 'tablist');

  const tabs = Array.from(navEl.querySelectorAll('.pw-tab'));
  const light = document.createElement('div');
  light.className = 'pw-tab-light';
  light.setAttribute('aria-hidden', 'true');
  const glow = document.createElement('div');
  glow.className = 'pw-tab-glow';
  glow.setAttribute('aria-hidden', 'true');
  navEl.append(glow, light);

  let idx = Math.max(0, tabs.findIndex((t) => t.getAttribute('aria-selected') === 'true'));
  let curX = 0;
  let curW = 1;
  let startX = 0;
  let startW = 1;
  let targetX = 0;
  let targetW = 1;
  let elapsed = 0;
  let cancelRaf = null;

  function apply(x, w) {
    const nw = Math.max(1, navEl.getBoundingClientRect().width);
    const barW = Math.min(w * 0.72, 48);
    const barX = x + (w - barW) / 2;
    light.style.transform = `translate3d(${barX.toFixed(2)}px, 0, 0) scaleX(${(barW / nw).toFixed(4)})`;
    glow.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0) scaleX(${(w / nw).toFixed(4)})`;
  }

  function animateIcon(tab) {
    const paths = tab.querySelectorAll('svg path, svg circle, svg rect, svg line, svg polyline');
    paths.forEach((p, i) => drawStroke(p, DUR.slow, i * 28));
  }

  function select(nextIdx, immediate = false) {
    if (nextIdx < 0 || nextIdx >= tabs.length) return;
    const changed = nextIdx !== idx;
    idx = nextIdx;
    tabs.forEach((t, i) => {
      t.setAttribute('aria-selected', i === idx ? 'true' : 'false');
      t.setAttribute('tabindex', i === idx ? '0' : '-1');
    });
    const nr = navEl.getBoundingClientRect();
    const tr = tabs[idx].getBoundingClientRect();
    targetX = tr.left - nr.left;
    targetW = Math.max(20, tr.width);

    if (changed && !immediate) animateIcon(tabs[idx]);

    if (immediate || isReducedMotion() || nr.width === 0) {
      curX = targetX;
      curW = targetW;
      apply(curX, curW);
      return;
    }

    startX = curX;
    startW = curW;
    elapsed = 0;
    if (cancelRaf) return;
    cancelRaf = scheduleTask((dt) => {
      elapsed += dt;
      const p = Math.min(1, elapsed / DUR.base);
      const e = easeOut(p);
      curX = lerp(startX, targetX, e);
      curW = lerp(startW, targetW, e);
      apply(curX, curW);
      if (p >= 1) {
        cancelRaf = null;
        return false;
      }
      return true;
    });
  }

  const onClick = (e) => {
    const i = tabs.indexOf(e.currentTarget);
    if (i >= 0) {
      select(i);
      onChange(tabs[i].dataset.tab ?? String(i), i);
    }
  };

  const onKey = (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    e.preventDefault();
    const next = (idx + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
    select(next);
    tabs[next].focus();
    onChange(tabs[next].dataset.tab ?? String(next), next);
  };

  tabs.forEach((t) => {
    t.setAttribute('role', 'tab');
    t.addEventListener('click', onClick);
    t.addEventListener('keydown', onKey);
  });

  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => select(idx, true)) : null;
  ro?.observe(navEl);
  requestAnimationFrame(() => select(idx, true));

  return {
    select(tabOrIdx) {
      const i = typeof tabOrIdx === 'number'
        ? tabOrIdx
        : tabs.findIndex((t) => t.dataset.tab === tabOrIdx);
      if (i >= 0) select(i);
    },
    destroy() {
      if (cancelRaf) cancelRaf();
      ro?.disconnect();
      tabs.forEach((t) => {
        t.removeEventListener('click', onClick);
        t.removeEventListener('keydown', onKey);
      });
      light.remove();
      glow.remove();
    },
  };
}

/* =====================================================================
 * 8. TILES (pointer spotlight + press sink + FLIP growth into panel)
 * ===================================================================== */
function createTile(tileEl, opts = {}) {
  const panelEl = opts.panelEl || null;
  tileEl.classList.add('pw-tile');

  const spot = document.createElement('span');
  spot.className = 'pw-tile-spot';
  spot.setAttribute('aria-hidden', 'true');
  tileEl.prepend(spot);

  let scrim = null;
  let open = false;
  let cancelAnim = null;

  function onPointerMove(e) {
    if (e.pointerType === 'touch' || isReducedMotion()) return;
    const r = tileEl.getBoundingClientRect();
    const x = e.clientX - r.left;
    const y = e.clientY - r.top;
    spot.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`;
    spot.style.opacity = '0.9';
  }

  function onPointerLeave() {
    spot.style.opacity = '0';
  }

  function closePanel() {
    if (!panelEl || !open) return;
    open = false;
    if (cancelAnim) { cancelAnim(); cancelAnim = null; }

    if (isReducedMotion()) {
      panelEl.dataset.open = 'false';
      panelEl.style.transform = '';
      panelEl.style.opacity = '';
      scrim?.remove();
      scrim = null;
      tileEl.focus({ preventScroll: true });
      return;
    }

    const fromR = tileEl.getBoundingClientRect();
    panelEl.style.transform = 'translate3d(-50%, -50%, 0)';
    const toR = panelEl.getBoundingClientRect();
    const dx = fromR.left - toR.left;
    const dy = fromR.top - toR.top;
    const sx = fromR.width / Math.max(1, toR.width);
    const sy = fromR.height / Math.max(1, toR.height);

    let elapsed = 0;
    cancelAnim = scheduleTask((dt) => {
      elapsed += dt;
      const p = Math.min(1, elapsed / 280);
      const e = easeOut(p);
      panelEl.style.transform = `translate3d(calc(-50% + ${(dx * e).toFixed(1)}px), calc(-50% + ${(dy * e).toFixed(1)}px), 0) scale(${lerp(1, sx, e).toFixed(4)}, ${lerp(1, sy, e).toFixed(4)})`;
      panelEl.style.opacity = (1 - e).toFixed(4);
      if (scrim) scrim.style.opacity = (1 - e).toFixed(4);
      if (p >= 1) {
        panelEl.dataset.open = 'false';
        panelEl.style.transform = '';
        panelEl.style.opacity = '';
        scrim?.remove();
        scrim = null;
        cancelAnim = null;
        tileEl.focus({ preventScroll: true });
        return false;
      }
      return true;
    });
  }

  function openPanel() {
    if (!panelEl || open) return;
    open = true;
    if (cancelAnim) { cancelAnim(); cancelAnim = null; }

    if (!scrim) {
      scrim = document.createElement('div');
      scrim.className = 'pw-scrim';
      scrim.dataset.open = 'true';
      scrim.addEventListener('click', closePanel);
      document.body.appendChild(scrim);
    }

    const fromR = tileEl.getBoundingClientRect();
    panelEl.dataset.open = 'true';
    panelEl.style.transform = 'translate3d(-50%, -50%, 0)';
    panelEl.style.opacity = '1';
    const toR = panelEl.getBoundingClientRect();

    const focusTarget = panelEl.querySelector('button, [tabindex], input') || panelEl;
    if (isReducedMotion()) {
      scrim.style.opacity = '1';
      focusTarget.focus({ preventScroll: true });
      return;
    }

    const dx = fromR.left - toR.left;
    const dy = fromR.top - toR.top;
    const sx = fromR.width / Math.max(1, toR.width);
    const sy = fromR.height / Math.max(1, toR.height);

    let elapsed = 0;
    scrim.style.opacity = '0';
    cancelAnim = scheduleTask((dt) => {
      elapsed += dt;
      const p = Math.min(1, elapsed / DUR.slow);
      const e = easeOut(p);
      panelEl.style.transform = `translate3d(calc(-50% + ${(dx * (1 - e)).toFixed(1)}px), calc(-50% + ${(dy * (1 - e)).toFixed(1)}px), 0) scale(${lerp(sx, 1, e).toFixed(4)}, ${lerp(sy, 1, e).toFixed(4)})`;
      panelEl.style.opacity = Math.min(1, e * 1.4).toFixed(4);
      if (scrim) scrim.style.opacity = e.toFixed(4);
      if (p >= 1) {
        panelEl.style.transform = 'translate3d(-50%, -50%, 0)';
        panelEl.style.opacity = '1';
        cancelAnim = null;
        focusTarget.focus({ preventScroll: true });
        return false;
      }
      return true;
    });
  }

  const onKey = (e) => {
    if (e.key === 'Escape' && open) closePanel();
  };

  tileEl.addEventListener('pointermove', onPointerMove);
  tileEl.addEventListener('pointerleave', onPointerLeave);
  tileEl.addEventListener('click', openPanel);
  document.addEventListener('keydown', onKey);
  const closeBtns = panelEl ? panelEl.querySelectorAll('[data-panel-close]') : [];
  closeBtns.forEach((b) => b.addEventListener('click', closePanel));

  return {
    open: openPanel,
    close: closePanel,
    destroy() {
      if (cancelAnim) cancelAnim();
      tileEl.removeEventListener('pointermove', onPointerMove);
      tileEl.removeEventListener('pointerleave', onPointerLeave);
      tileEl.removeEventListener('click', openPanel);
      document.removeEventListener('keydown', onKey);
      closeBtns.forEach((b) => b.removeEventListener('click', closePanel));
      scrim?.remove();
      spot.remove();
    },
  };
}

/* =====================================================================
 * 9. COPY BUTTON (morphing icon + zero-jump state text)
 * ===================================================================== */
function createCopyButton(btnEl, opts = {}) {
  const getText = opts.getText || (() => opts.text || '');
  const labelIdle = opts.label || btnEl.dataset.label || '';
  const labelCopied = opts.copiedLabel || btnEl.dataset.copiedLabel || labelIdle;
  const resetMs = opts.resetMs ?? 1800;
  const iconOnly = Boolean(opts.iconOnly || (!labelIdle && !labelCopied));

  btnEl.classList.add('pw-copy-btn');
  btnEl.textContent = '';

  const iconWrap = document.createElement('span');
  iconWrap.className = 'pw-copy-icons';
  iconWrap.setAttribute('aria-hidden', 'true');

  const copySvg = elSvg('svg', { viewBox: '0 0 24 24' });
  copySvg.appendChild(elSvg('rect', { x: 9, y: 9, width: 11, height: 11, rx: 2.5 }));
  copySvg.appendChild(elSvg('path', { d: 'M6 15H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v1' }));

  const checkSvg = elSvg('svg', { viewBox: '0 0 24 24' });
  const checkPath = elSvg('path', { d: 'M5 12.6l4.6 4.6L19 7.8' });
  checkSvg.appendChild(checkPath);
  checkSvg.style.opacity = '0';
  checkSvg.style.transform = 'scale(0.7)';

  iconWrap.append(copySvg, checkSvg);
  btnEl.appendChild(iconWrap);

  let stateText = null;
  if (!iconOnly) {
    const wrap = document.createElement('span');
    wrap.className = 'pw-copy-label-wrap';
    // Invisible sizing ghost ensures the button width never shifts
    const ghostA = document.createElement('span');
    ghostA.className = 'pw-copy-ghost';
    ghostA.textContent = labelIdle;
    ghostA.setAttribute('aria-hidden', 'true');
    const ghostB = document.createElement('span');
    ghostB.className = 'pw-copy-ghost';
    ghostB.textContent = labelCopied;
    ghostB.setAttribute('aria-hidden', 'true');
    const live = document.createElement('span');
    live.className = 'pw-copy-live';
    stateText = createStateText(live, { initial: labelIdle, align: 'center', distance: 6 });
    wrap.append(ghostA, ghostB, live);
    btnEl.appendChild(wrap);
  }

  let resetTimer = 0;

  function setCopiedVisual(copied) {
    btnEl.dataset.copied = copied ? 'true' : 'false';
    const dur = isReducedMotion() ? 0 : DUR.fast;
    copySvg.style.transition = `opacity ${dur}ms ease, transform ${dur}ms ease`;
    checkSvg.style.transition = `opacity ${dur}ms ease, transform ${dur}ms cubic-bezier(0.22,1,0.36,1)`;
    if (copied) {
      copySvg.style.opacity = '0';
      copySvg.style.transform = 'scale(0.7)';
      checkSvg.style.opacity = '1';
      checkSvg.style.transform = 'scale(1)';
      drawStroke(checkPath, DUR.base, 20);
      stateText?.set(labelCopied, 1);
    } else {
      copySvg.style.opacity = '1';
      copySvg.style.transform = 'scale(1)';
      checkSvg.style.opacity = '0';
      checkSvg.style.transform = 'scale(0.7)';
      stateText?.set(labelIdle, -1);
    }
  }

  async function writeClipboard(str) {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(str);
        return true;
      }
    } catch { /* fallback below */ }
    try {
      const ta = document.createElement('textarea');
      ta.value = str;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
      return true;
    } catch {
      return false;
    }
  }

  const onClick = async () => {
    const val = getText();
    await writeClipboard(val);
    clearTimeout(resetTimer);
    setCopiedVisual(true);
    opts.onCopy?.(val);
    resetTimer = setTimeout(() => setCopiedVisual(false), resetMs);
  };

  btnEl.addEventListener('click', onClick);
  setCopiedVisual(false);

  return {
    trigger: onClick,
    destroy() {
      clearTimeout(resetTimer);
      stateText?.destroy();
      btnEl.removeEventListener('click', onClick);
    },
  };
}

/* =====================================================================
 * 10. PROXY LIST (25ms stagger once, FLIP moves, prepend + delay bar)
 * ===================================================================== */
function createFlagSvg(code) {
  const svg = elSvg('svg', { viewBox: '0 0 24 18', width: 24, height: 18, 'aria-hidden': 'true' });
  const c = (code || '').toUpperCase();
  if (c === 'NL') {
    svg.appendChild(elSvg('rect', { width: 24, height: 6, fill: '#ae1c28' }));
    svg.appendChild(elSvg('rect', { y: 6, width: 24, height: 6, fill: '#ffffff' }));
    svg.appendChild(elSvg('rect', { y: 12, width: 24, height: 6, fill: '#21468b' }));
  } else if (c === 'DE') {
    svg.appendChild(elSvg('rect', { width: 24, height: 6, fill: '#111827' }));
    svg.appendChild(elSvg('rect', { y: 6, width: 24, height: 6, fill: '#dc2626' }));
    svg.appendChild(elSvg('rect', { y: 12, width: 24, height: 6, fill: '#facc15' }));
  } else if (c === 'IT') {
    svg.appendChild(elSvg('rect', { width: 8, height: 18, fill: '#16a34a' }));
    svg.appendChild(elSvg('rect', { x: 8, width: 8, height: 18, fill: '#ffffff' }));
    svg.appendChild(elSvg('rect', { x: 16, width: 8, height: 18, fill: '#dc2626' }));
  } else if (c === 'JP') {
    svg.appendChild(elSvg('rect', { width: 24, height: 18, fill: '#ffffff' }));
    svg.appendChild(elSvg('circle', { cx: 12, cy: 9, r: 4.5, fill: '#dc2626' }));
  } else if (c === 'SG') {
    svg.appendChild(elSvg('rect', { width: 24, height: 9, fill: '#ef4444' }));
    svg.appendChild(elSvg('rect', { y: 9, width: 24, height: 9, fill: '#ffffff' }));
    svg.appendChild(elSvg('circle', { cx: 7, cy: 4.5, r: 2.5, fill: '#ffffff' }));
  } else if (c === 'US') {
    svg.appendChild(elSvg('rect', { width: 24, height: 18, fill: '#ffffff' }));
    for (let y = 0; y < 18; y += 3.6) svg.appendChild(elSvg('rect', { y, width: 24, height: 1.8, fill: '#dc2626' }));
    svg.appendChild(elSvg('rect', { width: 10, height: 9, fill: '#1e3a8a' }));
  } else {
    svg.appendChild(elSvg('rect', { width: 24, height: 18, fill: '#1e3a8a' }));
    svg.appendChild(elSvg('path', { d: 'M0 0l24 18M24 0L0 18', stroke: '#ffffff', 'stroke-width': 3 }));
    svg.appendChild(elSvg('path', { d: 'M12 0v18M0 9h24', stroke: '#dc2626', 'stroke-width': 2.6 }));
  }
  return svg;
}

function createProxyList(listEl, opts = {}) {
  const maxDelay = opts.maxDelay || 200;
  listEl.classList.add('pw-proxy-list');

  const rowMap = new Map();
  let items = [];
  let hasMounted = false;
  let cancelTimers = [];

  function delayRatio(ms) {
    // Visual bar reflects speed: fast proxies fill longer emerald bar, slow are shorter amber
    return clamp(1 - (ms - 25) / maxDelay, 0.16, 1);
  }

  function speedTone(ms) {
    if (ms <= 65) return 'fast';
    if (ms <= 105) return 'mid';
    return 'slow';
  }

  function buildRow(item) {
    const li = document.createElement('li');
    li.className = 'pw-proxy-row';
    li.dataset.proxyId = item.id;

    const flag = document.createElement('span');
    flag.className = 'pw-proxy-flag';
    flag.appendChild(createFlagSvg(item.country));

    const main = document.createElement('div');
    main.className = 'pw-proxy-main';
    const host = document.createElement('span');
    host.className = 'pw-proxy-host';
    host.textContent = item.address;

    const metric = document.createElement('div');
    metric.className = 'pw-proxy-metric';
    const track = document.createElement('div');
    track.className = 'pw-proxy-track';
    const bar = document.createElement('div');
    bar.className = 'pw-proxy-bar';
    bar.dataset.speed = speedTone(item.delay);
    track.appendChild(bar);
    const ms = document.createElement('span');
    ms.className = 'pw-proxy-ms';
    ms.textContent = `${item.delay} мс`;
    metric.append(track, ms);
    main.append(host, metric);

    const pill = document.createElement('span');
    pill.className = 'pw-proto-pill';
    pill.textContent = item.proto || 'HTTP';

    const copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'pw-btn pw-btn-ghost pw-proxy-copy';
    copyBtn.setAttribute('aria-label', `Скопировать ${item.address}`);
    const copyHandle = createCopyButton(copyBtn, {
      iconOnly: true,
      getText: () => item.address,
      onCopy: opts.onCopy,
    });

    li.append(flag, main, pill, copyBtn);
    return { li, bar, ms, copyHandle, data: item };
  }

  function animateBar(entry, delayMs = 0) {
    const target = delayRatio(entry.data.delay);
    entry.bar.dataset.speed = speedTone(entry.data.delay);
    if (isReducedMotion()) {
      entry.bar.style.transition = 'none';
      entry.bar.style.transform = `scaleX(${target.toFixed(4)})`;
      return;
    }
    entry.bar.style.transition = 'none';
    entry.bar.style.transform = 'scaleX(0)';
    const id = setTimeout(() => {
      entry.bar.style.transition = `transform ${DUR.slow}ms cubic-bezier(0.22, 1, 0.36, 1)`;
      entry.bar.style.transform = `scaleX(${target.toFixed(4)})`;
    }, delayMs);
    cancelTimers.push(id);
  }

  function setItems(nextItems, { freshId = null } = {}) {
    // Capture FLIP positions of existing rows
    const prevTops = new Map();
    rowMap.forEach((entry, id) => {
      prevTops.set(id, entry.li.getBoundingClientRect().top);
    });

    const keepIds = new Set(nextItems.map((i) => i.id));
    rowMap.forEach((entry, id) => {
      if (!keepIds.has(id)) {
        entry.copyHandle.destroy();
        entry.li.remove();
        rowMap.delete(id);
      }
    });

    const reduced = isReducedMotion();
    const isInitial = !hasMounted;
    items = [...nextItems];

    items.forEach((item, idx) => {
      let entry = rowMap.get(item.id);
      const isNew = !entry;
      if (!entry) {
        entry = buildRow(item);
        rowMap.set(item.id, entry);
      } else {
        entry.data = item;
        entry.ms.textContent = `${item.delay} мс`;
      }
      entry.li.dataset.fresh = item.id === freshId ? 'true' : 'false';
      listEl.appendChild(entry.li);

      if (isInitial && !reduced) {
        entry.li.style.opacity = '0';
        entry.li.style.transform = 'translate3d(0, 10px, 0)';
        entry.li.style.transition = 'none';
        const stagger = idx * 25;
        const tid = setTimeout(() => {
          entry.li.style.transition = `transform ${DUR.base}ms cubic-bezier(0.22, 1, 0.36, 1), opacity ${DUR.base}ms ease`;
          entry.li.style.opacity = '1';
          entry.li.style.transform = 'translate3d(0, 0, 0)';
        }, stagger);
        cancelTimers.push(tid);
        animateBar(entry, stagger + 90);
      } else if (isNew && !reduced) {
        // Newly found proxy slides in at the top
        entry.li.style.opacity = '0';
        entry.li.style.transform = 'translate3d(0, -14px, 0)';
        entry.li.style.transition = 'none';
        void entry.li.getBoundingClientRect();
        entry.li.style.transition = `transform ${DUR.base}ms cubic-bezier(0.22, 1, 0.36, 1), opacity ${DUR.base}ms ease`;
        entry.li.style.opacity = '1';
        entry.li.style.transform = 'translate3d(0, 0, 0)';
        animateBar(entry, 80);
      } else if (isInitial || isNew) {
        entry.li.style.opacity = '1';
        entry.li.style.transform = 'translate3d(0, 0, 0)';
        animateBar(entry, 0);
      }
    });

    // FLIP existing rows smoothly (never re-stagger opacity)
    if (!isInitial && !reduced) {
      items.forEach((item) => {
        const oldTop = prevTops.get(item.id);
        if (oldTop === undefined) return;
        const entry = rowMap.get(item.id);
        const newTop = entry.li.getBoundingClientRect().top;
        const dy = oldTop - newTop;
        if (Math.abs(dy) < 0.5) return;
        entry.li.style.transition = 'none';
        entry.li.style.transform = `translate3d(0, ${dy.toFixed(1)}px, 0)`;
        void entry.li.getBoundingClientRect();
        entry.li.style.transition = `transform ${DUR.base}ms cubic-bezier(0.22, 1, 0.36, 1)`;
        entry.li.style.transform = 'translate3d(0, 0, 0)';
      });
    }

    hasMounted = true;
  }

  if (opts.items) setItems(opts.items);

  return {
    setItems,
    prepend(item) {
      const filtered = items.filter((i) => i.id !== item.id);
      setItems([item, ...filtered], { freshId: item.id });
    },
    sortByDelay() {
      setItems([...items].sort((a, b) => a.delay - b.delay));
    },
    shuffle() {
      const copy = [...items];
      for (let i = copy.length - 1; i > 0; i--) {
        const j = (i * 7 + 3) % (i + 1);
        [copy[i], copy[j]] = [copy[j], copy[i]];
      }
      setItems(copy);
    },
    getItems: () => items,
    destroy() {
      cancelTimers.forEach((id) => clearTimeout(id));
      cancelTimers = [];
      rowMap.forEach((e) => e.copyHandle.destroy());
      rowMap.clear();
    },
  };
}

/* =====================================================================
 * 11. QR CODE (hand-written Byte-mode EC-M Versions 1–4 + radial build)
 * ===================================================================== */
const QR_SPECS = [
  null,
  { ver: 1, size: 21, total: 26, data: 16, ec: 10, align: [] },
  { ver: 2, size: 25, total: 44, data: 28, ec: 16, align: [6, 18] },
  { ver: 3, size: 29, total: 70, data: 44, ec: 26, align: [6, 22] },
  { ver: 4, size: 33, total: 100, data: 64, ec: 36, align: [6, 26] }, // 2 blocks of (32 data, 18 ec)
];

const GF_EXP = new Uint8Array(512);
const GF_LOG = new Uint8Array(256);
(() => {
  let x = 1;
  for (let i = 0; i < 255; i++) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) GF_EXP[i] = GF_EXP[i - 255];
})();

function rsGenPoly(ecLen) {
  let p = [1];
  for (let i = 0; i < ecLen; i++) {
    const next = new Array(p.length + 1).fill(0);
    const root = GF_EXP[i];
    for (let j = 0; j < p.length; j++) {
      next[j] ^= p[j];
      next[j + 1] ^= GF_EXP[GF_LOG[p[j]] + GF_LOG[root]];
    }
    p = next;
  }
  return p;
}

function rsEncode(data, ecLen) {
  const gen = rsGenPoly(ecLen);
  const res = new Uint8Array(ecLen);
  for (let i = 0; i < data.length; i++) {
    const factor = data[i] ^ res[0];
    res.copyWithin(0, 1);
    res[ecLen - 1] = 0;
    if (factor !== 0) {
      for (let j = 0; j < ecLen; j++) {
        res[j] ^= GF_EXP[GF_LOG[gen[j + 1]] + GF_LOG[factor]];
      }
    }
  }
  return res;
}

function encodeQrMatrix(text) {
  const bytes = new TextEncoder().encode(text || '');
  let spec = QR_SPECS[4];
  for (let v = 1; v <= 4; v++) {
    if (bytes.length + 2 <= QR_SPECS[v].data) { spec = QR_SPECS[v]; break; }
  }
  const maxBytes = spec.data - 2;
  const payload = bytes.slice(0, maxBytes);

  // Build bit stream: mode 0100 (byte), length (8 bits), payload, terminator, pad
  const bits = [];
  const pushBits = (val, count) => {
    for (let i = count - 1; i >= 0; i--) bits.push((val >> i) & 1);
  };
  pushBits(0b0100, 4);
  pushBits(payload.length, 8);
  payload.forEach((b) => pushBits(b, 8));
  for (let i = 0; i < 4 && bits.length < spec.data * 8; i++) bits.push(0);
  while (bits.length % 8 !== 0) bits.push(0);

  const dataWords = new Uint8Array(spec.data);
  for (let i = 0; i < bits.length / 8; i++) {
    let byte = 0;
    for (let b = 0; b < 8; b++) byte = (byte << 1) | bits[i * 8 + b];
    dataWords[i] = byte;
  }
  const pads = [0xec, 0x11];
  for (let i = bits.length / 8; i < spec.data; i++) {
    dataWords[i] = pads[(i - bits.length / 8) % 2];
  }

  // EC blocks (V1-V3: 1 block; V4 EC-M: 2 blocks of 32 data + 18 ec)
  let codewords;
  if (spec.ver === 4) {
    const b1 = dataWords.slice(0, 32);
    const b2 = dataWords.slice(32, 64);
    const e1 = rsEncode(b1, 18);
    const e2 = rsEncode(b2, 18);
    codewords = new Uint8Array(100);
    let idx = 0;
    for (let i = 0; i < 32; i++) { codewords[idx++] = b1[i]; codewords[idx++] = b2[i]; }
    for (let i = 0; i < 18; i++) { codewords[idx++] = e1[i]; codewords[idx++] = e2[i]; }
  } else {
    const ec = rsEncode(dataWords, spec.ec);
    codewords = new Uint8Array(spec.total);
    codewords.set(dataWords, 0);
    codewords.set(ec, dataWords.length);
  }

  const N = spec.size;
  const mod = Array.from({ length: N }, () => new Int8Array(N).fill(-1));
  const reserved = Array.from({ length: N }, () => new Uint8Array(N));

  function setFn(r, c, val) {
    if (r >= 0 && r < N && c >= 0 && c < N) {
      mod[r][c] = val ? 1 : 0;
      reserved[r][c] = 1;
    }
  }

  function placeFinder(r0, c0) {
    for (let r = -1; r <= 7; r++) {
      for (let c = -1; c <= 7; c++) {
        const inside = r >= 0 && r <= 6 && c >= 0 && c <= 6;
        const dark = inside && (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4));
        setFn(r0 + r, c0 + c, dark);
      }
    }
  }

  placeFinder(0, 0);
  placeFinder(0, N - 7);
  placeFinder(N - 7, 0);

  for (let i = 8; i < N - 8; i++) {
    setFn(6, i, i % 2 === 0);
    setFn(i, 6, i % 2 === 0);
  }

  if (spec.align.length >= 2) {
    const p = spec.align[1];
    for (let r = -2; r <= 2; r++) {
      for (let c = -2; c <= 2; c++) {
        setFn(p + r, p + c, Math.max(Math.abs(r), Math.abs(c)) !== 1);
      }
    }
  }

  // Reserve format info + dark module
  for (let i = 0; i < 9; i++) {
    if (!reserved[8][i]) reserved[8][i] = 1;
    if (!reserved[i][8]) reserved[i][8] = 1;
  }
  for (let i = 0; i < 8; i++) {
    reserved[8][N - 1 - i] = 1;
    reserved[N - 1 - i][8] = 1;
  }
  setFn(N - 8, 8, 1);

  // Place data bits in zig-zag
  const stream = [];
  for (const cw of codewords) {
    for (let b = 7; b >= 0; b--) stream.push((cw >> b) & 1);
  }
  let bitIdx = 0;
  let up = true;
  for (let c = N - 1; c > 0; c -= 2) {
    if (c === 6) c--;
    for (let i = 0; i < N; i++) {
      const r = up ? N - 1 - i : i;
      for (let dx = 0; dx < 2; dx++) {
        const cc = c - dx;
        if (reserved[r][cc]) continue;
        const bit = bitIdx < stream.length ? stream[bitIdx++] : 0;
        // Mask pattern 0: (r + cc) % 2 === 0
        mod[r][cc] = bit ^ ((r + cc) % 2 === 0 ? 1 : 0);
      }
    }
    up = !up;
  }

  // Format bits for EC Level M (00) + Mask 0 (000) => BCH masked = 0x5412
  const fmt = 0x5412;
  const fBit = (i) => (fmt >> i) & 1;
  for (let i = 0; i <= 5; i++) mod[8][i] = fBit(14 - i);
  mod[8][7] = fBit(8);
  mod[8][8] = fBit(7);
  mod[7][8] = fBit(6);
  for (let i = 0; i <= 5; i++) mod[5 - i][8] = fBit(5 - i);
  for (let i = 0; i < 8; i++) mod[8][N - 1 - i] = fBit(i);
  for (let i = 0; i < 7; i++) mod[N - 7 + i][8] = fBit(14 - i);

  return { size: N, grid: mod };
}

function createQRCode(el, opts = {}) {
  const pxSize = opts.size || 196;
  el.classList.add('pw-qr');
  const canvas = document.createElement('canvas');
  canvas.style.width = `${pxSize}px`;
  canvas.style.height = `${pxSize}px`;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', opts.ariaLabel || 'QR-код');
  el.textContent = '';
  el.appendChild(canvas);

  const dpr = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = Math.round(pxSize * dpr);
  canvas.height = Math.round(pxSize * dpr);
  const ctx = canvas.getContext('2d');

  let matrix = encodeQrMatrix(opts.data || 'vless://demo');
  let elapsed = 0;
  let cancelRaf = null;
  let cells = [];

  function initCells(fromCurrent = false) {
    const N = matrix.size;
    const prev = fromCurrent ? cells : [];
    const maxDist = Math.hypot((N - 1) / 2, (N - 1) / 2);
    cells = [];
    for (let r = 0; r < N; r++) {
      for (let c = 0; c < N; c++) {
        const dark = matrix.grid[r][c] === 1;
        const d = Math.hypot(r - (N - 1) / 2, c - (N - 1) / 2) / maxDist;
        const old = prev[r * N + c];
        cells.push({
          r, c, d,
          delay: d * 210,
          from: old ? old.cur : 0,
          to: dark ? 1 : 0,
          cur: old ? old.cur : 0,
        });
      }
    }
  }

  function draw() {
    const N = matrix.size;
    const styles = getComputedStyle(el);
    const bg = styles.getPropertyValue('--pw-qr-bg').trim() || '#ffffff';
    const fg = styles.getPropertyValue('--pw-qr-fg').trim() || '#080c12';
    const quiet = 2;
    const cellPx = (pxSize * dpr) / (N + quiet * 2);
    const offset = quiet * cellPx;

    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = fg;

    for (let i = 0; i < cells.length; i++) {
      const cell = cells[i];
      if (cell.cur <= 0.02) continue;
      const s = cell.cur;
      const cx = offset + (cell.c + 0.5) * cellPx;
      const cy = offset + (cell.r + 0.5) * cellPx;
      const w = cellPx * s * 1.02;
      const x = cx - w / 2;
      const y = cy - w / 2;
      ctx.globalAlpha = clamp(s * 1.15, 0, 1);
      ctx.fillRect(x, y, w, w);
    }
    ctx.globalAlpha = 1;
  }

  function runAssemble(fromCurrent = false) {
    initCells(fromCurrent);
    if (isReducedMotion()) {
      for (const c of cells) c.cur = c.to;
      draw();
      return;
    }
    elapsed = 0;
    if (cancelRaf) cancelRaf();
    cancelRaf = scheduleTask((dt) => {
      elapsed += dt;
      let running = false;
      for (let i = 0; i < cells.length; i++) {
        const c = cells[i];
        const t = clamp((elapsed - c.delay) / 190, 0, 1);
        const e = easeOut(t);
        c.cur = lerp(c.from, c.to, e);
        if (t < 1) running = true;
      }
      draw();
      if (!running) {
        cancelRaf = null;
        return false;
      }
      return true;
    });
  }

  runAssemble(false);

  return {
    setData(nextText) {
      const nextMat = encodeQrMatrix(nextText);
      const sameSize = nextMat.size === matrix.size;
      matrix = nextMat;
      runAssemble(sameSize);
    },
    replay() {
      runAssemble(false);
    },
    destroy() {
      if (cancelRaf) cancelRaf();
      cancelRaf = null;
    },
  };
}

/* =====================================================================
 * 12. EMPTY & ERROR STATE CARD
 * ===================================================================== */
function createStateCard(el, opts = {}) {
  const kind = opts.kind === 'error' ? 'error' : 'empty';
  el.classList.add('pw-state-card');
  el.dataset.kind = kind;
  el.textContent = '';

  const art = document.createElement('div');
  art.className = 'pw-state-art';
  art.setAttribute('aria-hidden', 'true');

  if (kind === 'empty') {
    const svg = elSvg('svg', { viewBox: '0 0 84 72', width: 84, height: 72 });
    svg.appendChild(elSvg('ellipse', { cx: 42, cy: 58, rx: 24, ry: 5, fill: 'var(--pw-accent-soft)' }));
    const layer1 = elSvg('path', { d: 'M18 39l24 11 24-11', fill: 'none', stroke: 'var(--pw-accent)', 'stroke-width': 2.2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', opacity: 0.45 });
    const layer2 = elSvg('path', { d: 'M18 31l24 11 24-11-24-11z', fill: 'var(--pw-accent-soft)', stroke: 'var(--pw-accent)', 'stroke-width': 2.2, 'stroke-linejoin': 'round' });
    const spark = elSvg('circle', { cx: 61, cy: 17, r: 3.5, fill: 'var(--pw-accent)' });
    svg.append(layer1, layer2, spark);
    art.appendChild(svg);
    drawStroke(layer1, DUR.slow, 60);
    drawStroke(layer2, DUR.slow, 0);
  } else {
    const svg = elSvg('svg', { viewBox: '0 0 84 72', width: 84, height: 72 });
    svg.appendChild(elSvg('circle', { cx: 42, cy: 36, r: 22, fill: 'var(--pw-amber-soft)', stroke: 'var(--pw-amber)', 'stroke-width': 1.6, opacity: 0.55 }));
    svg.appendChild(elSvg('circle', { cx: 42, cy: 36, r: 14, fill: 'none', stroke: 'var(--pw-amber)', 'stroke-width': 1.8, opacity: 0.85 }));
    const bang = elSvg('path', { d: 'M42 29v8', stroke: 'var(--pw-amber)', 'stroke-width': 2.6, 'stroke-linecap': 'round' });
    const dot = elSvg('circle', { cx: 42, cy: 42.5, r: 1.7, fill: 'var(--pw-amber)' });
    svg.append(bang, dot);
    art.appendChild(svg);
    drawStroke(bang, DUR.base, 80);
  }

  const title = document.createElement('h3');
  title.className = 'pw-state-title';
  title.textContent = opts.title || '';

  const desc = document.createElement('p');
  desc.className = 'pw-state-desc';
  desc.textContent = opts.description || '';

  el.append(art, title, desc);

  let btn = null;
  if (opts.actionLabel) {
    btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'pw-btn pw-btn-primary';
    btn.textContent = opts.actionLabel;
    if (opts.onAction) btn.addEventListener('click', opts.onAction);
    el.appendChild(btn);
  }

  return {
    destroy() {
      if (btn && opts.onAction) btn.removeEventListener('click', opts.onAction);
    },
  };
}

/* =====================================================================
 * 13. TOASTER (polite live region, swipe dismiss, max 2 stacked)
 * ===================================================================== */
function createToaster(containerEl, opts = {}) {
  const maxVisible = opts.maxVisible || 2;
  containerEl.classList.add('pw-toaster');
  containerEl.setAttribute('role', 'status');
  containerEl.setAttribute('aria-live', 'polite');

  const active = [];

  function dismiss(item) {
    if (item.closed) return;
    item.closed = true;
    if (item.cancelRaf) { item.cancelRaf(); item.cancelRaf = null; }
    if (isReducedMotion()) {
      item.node.remove();
      const i = active.indexOf(item);
      if (i >= 0) active.splice(i, 1);
      return;
    }
    let elapsed = 0;
    const startX = item.dragX;
    item.cancelRaf = scheduleTask((dt) => {
      elapsed += dt;
      const p = Math.min(1, elapsed / 180);
      const e = easeOut(p);
      item.node.style.opacity = (1 - e).toFixed(4);
      item.node.style.transform = `translate3d(${(startX * (1 + e * 0.4)).toFixed(1)}px, ${(e * 12).toFixed(1)}px, 0)`;
      if (p >= 1) {
        item.node.remove();
        const i = active.indexOf(item);
        if (i >= 0) active.splice(i, 1);
        return false;
      }
      return true;
    });
  }

  function show({ message, tone = 'default', duration = 3600, actionLabel, onAction } = {}) {
    // A toast that is fading out is still in `active`: waiting for its place froze the page.
    const open = active.filter(item => !item.closed);
    const same = open.filter(item => item.message === message);
    const others = open.filter(item => item.message !== message);
    for (const item of [...same, ...others.slice(0, Math.max(0, others.length - maxVisible + 1))]) dismiss(item);

    const node = document.createElement('div');
    node.className = 'pw-toast';
    node.dataset.tone = tone;

    const dot = document.createElement('span');
    dot.className = 'pw-toast-dot';
    dot.setAttribute('aria-hidden', 'true');

    const msg = document.createElement('span');
    msg.className = 'pw-toast-msg';
    msg.textContent = message || '';

    node.append(dot, msg);

    const item = { node, message, remaining: duration, duration, paused: false, closed: false, dragX: 0, cancelRaf: null };

    if (actionLabel) {
      const act = document.createElement('button');
      act.type = 'button';
      act.className = 'pw-toast-action';
      act.textContent = actionLabel;
      act.addEventListener('click', () => {
        onAction?.();
        dismiss(item);
      });
      node.appendChild(act);
    }

    const progress = document.createElement('div');
    progress.className = 'pw-toast-progress';
    node.appendChild(progress);

    containerEl.appendChild(node);
    active.push(item);

    // Pause on hover/focus
    node.addEventListener('pointerenter', () => { item.paused = true; });
    node.addEventListener('pointerleave', () => { item.paused = false; });
    node.addEventListener('focusin', () => { item.paused = true; });
    node.addEventListener('focusout', () => { item.paused = false; });

    // Swipe dismiss horizontally
    let startX = 0;
    let swiping = false;
    node.addEventListener('pointerdown', (e) => {
      if (e.target.closest('button')) return;
      swiping = true;
      startX = e.clientX;
      item.paused = true;
      node.setPointerCapture?.(e.pointerId);
    });
    node.addEventListener('pointermove', (e) => {
      if (!swiping) return;
      item.dragX = e.clientX - startX;
      node.style.transform = `translate3d(${item.dragX.toFixed(1)}px, 0, 0)`;
      node.style.opacity = clamp(1 - Math.abs(item.dragX) / 180, 0.2, 1).toFixed(3);
    });
    node.addEventListener('pointerup', (e) => {
      if (!swiping) return;
      swiping = false;
      node.releasePointerCapture?.(e.pointerId);
      if (Math.abs(item.dragX) > 72) {
        dismiss(item);
      } else {
        item.dragX = 0;
        item.paused = false;
        node.style.transform = 'translate3d(0, 0, 0)';
        node.style.opacity = '1';
      }
    });

    if (isReducedMotion()) {
      node.style.opacity = '1';
      node.style.transform = 'translate3d(0, 0, 0)';
    } else {
      node.style.opacity = '0';
      node.style.transform = 'translate3d(0, 14px, 0)';
    }

    let enterElapsed = isReducedMotion() ? DUR.base : 0;
    item.cancelRaf = scheduleTask((dt) => {
      if (item.closed) return false;
      if (enterElapsed < DUR.base) {
        enterElapsed = Math.min(DUR.base, enterElapsed + dt);
        const e = easeOut(enterElapsed / DUR.base);
        node.style.opacity = e.toFixed(4);
        node.style.transform = `translate3d(${item.dragX.toFixed(1)}px, ${((1 - e) * 14).toFixed(1)}px, 0)`;
      }
      if (!item.paused && duration > 0) {
        item.remaining -= dt;
        const frac = clamp(item.remaining / item.duration, 0, 1);
        progress.style.transform = `scaleX(${frac.toFixed(4)})`;
        if (item.remaining <= 0) {
          dismiss(item);
          return false;
        }
      }
      return true;
    });

    return () => dismiss(item);
  }

  return {
    show,
    clear() {
      [...active].forEach(dismiss);
    },
    destroy() {
      [...active].forEach((i) => {
        i.closed = true;
        i.cancelRaf?.();
        i.node.remove();
      });
      active.length = 0;
    },
  };
}

/* =====================================================================
 * 14. DELAYED SKELETON (only reveals after 300ms)
 * ===================================================================== */
function createSkeleton(el, opts = {}) {
  const delayMs = opts.delayMs ?? 300;
  el.classList.add('pw-skel-host');
  const content = el.querySelector('.pw-skel-content');
  let overlay = el.querySelector('.pw-skel-overlay');
  if (!overlay) {
    overlay = document.createElement('div');
    overlay.className = 'pw-skel-overlay';
    overlay.setAttribute('aria-hidden', 'true');
    for (let i = 0; i < (opts.rows || 2); i++) {
      const r = document.createElement('div');
      r.className = 'pw-skel-row';
      const sh = document.createElement('div');
      sh.className = 'pw-skel-shimmer';
      r.appendChild(sh);
      overlay.appendChild(r);
    }
    el.appendChild(overlay);
  }

  const unOff = observeOffscreen(overlay);
  let delayTimer = 0;
  let visible = false;

  function applyVisual(showSkel) {
    visible = showSkel;
    const dur = isReducedMotion() ? 0 : DUR.base;
    overlay.style.transition = `opacity ${dur}ms ease`;
    overlay.style.opacity = showSkel ? '1' : '0';
    overlay.style.pointerEvents = showSkel ? 'auto' : 'none';
    if (content) {
      content.style.transition = `opacity ${dur}ms ease`;
      content.style.opacity = showSkel ? '0.08' : '1';
    }
  }

  return {
    start() {
      clearTimeout(delayTimer);
      delayTimer = setTimeout(() => applyVisual(true), delayMs);
    },
    stop() {
      clearTimeout(delayTimer);
      delayTimer = 0;
      applyVisual(false);
    },
    forceShow() {
      clearTimeout(delayTimer);
      delayTimer = 0;
      applyVisual(true);
    },
    isVisible: () => visible,
    destroy() {
      clearTimeout(delayTimer);
      unOff();
    },
  };
}

/* =====================================================================
 * 15. GLIDING KEYBOARD FOCUS RING (fixed HiDPI canvas overlay)
 * ===================================================================== */
function createFocusRing(rootEl = document, opts = {}) {
  const scope = rootEl === document ? document.documentElement : rootEl;
  const forcedColors = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia('(forced-colors: active)').matches;
  if (!forcedColors) {
    scope.classList.add('pw-focus-managed');
  }

  const canvas = document.createElement('canvas');
  canvas.className = 'pw-focus-canvas';
  canvas.setAttribute('aria-hidden', 'true');
  document.body.appendChild(canvas);
  const ctx = canvas.getContext('2d');

  let dpr = 1;
  let vw = 0;
  let vh = 0;
  let keyboardMode = false;
  let targetEl = null;
  let cur = { x: 0, y: 0, w: 0, h: 0, r: 12, op: 0 };
  let start = { ...cur };
  let dest = { ...cur };
  let elapsed = 0;
  let cancelRaf = null;

  function resize() {
    dpr = Math.min(2, window.devicePixelRatio || 1);
    vw = window.innerWidth;
    vh = window.innerHeight;
    canvas.width = Math.round(vw * dpr);
    canvas.height = Math.round(vh * dpr);
    // Narrow layouts move the focused control when the viewport changes.
    if (targetEl) moveTo(targetEl, true);
    else if (cur.op > 0.01) draw();
  }

  function roundRectPath(x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  function draw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (cur.op <= 0.01 || cur.w < 2 || cur.h < 2) return;
    const styles = getComputedStyle(document.documentElement);
    const ring = styles.getPropertyValue('--pw-ring').trim() || '#34d399';
    const halo = styles.getPropertyValue('--pw-ring-halo').trim() || 'rgba(52,211,153,0.24)';

    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.globalAlpha = clamp(cur.op, 0, 1);
    roundRectPath(cur.x, cur.y, cur.w, cur.h, cur.r);
    ctx.strokeStyle = halo;
    ctx.lineWidth = 6;
    ctx.stroke();

    roundRectPath(cur.x, cur.y, cur.w, cur.h, cur.r);
    ctx.strokeStyle = ring;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.restore();
  }

  function measure(node) {
    const r = node.getBoundingClientRect();
    const pad = 3;
    const br = parseFloat(getComputedStyle(node).borderRadius) || 12;
    return { x: r.left - pad, y: r.top - pad, w: r.width + pad * 2, h: r.height + pad * 2, r: br + pad, op: 1 };
  }

  function moveTo(node, immediate = false) {
    if (!node || !scope.contains(node)) {
      dest.op = 0;
      targetEl = null;
      if (isReducedMotion()) {
        cur.op = 0;
        draw();
        return;
      }
      start = { ...cur };
      elapsed = 0;
    } else {
      targetEl = node;
      const box = measure(node);
      if (immediate || isReducedMotion() || cur.op < 0.05) {
        cur = { ...box };
        dest = { ...box };
        draw();
        return;
      }
      start = { ...cur };
      dest = { ...box };
      elapsed = 0;
    }
    if (cancelRaf) return;
    cancelRaf = scheduleTask((dt) => {
      elapsed += dt;
      const p = Math.min(1, elapsed / DUR.base);
      const e = easeOut(p);
      cur.x = lerp(start.x, dest.x, e);
      cur.y = lerp(start.y, dest.y, e);
      cur.w = lerp(start.w, dest.w, e);
      cur.h = lerp(start.h, dest.h, e);
      cur.r = lerp(start.r, dest.r, e);
      cur.op = lerp(start.op, dest.op, e);
      draw();
      if (p >= 1) {
        cancelRaf = null;
        return false;
      }
      return true;
    });
  }

  function onKeydown(e) {
    if (e.key === 'Tab' || e.key.startsWith('Arrow') || e.key === 'Enter' || e.key === ' '
        || e.key === 'Escape' || e.key === 'Home' || e.key === 'End' || e.key === 'PageUp' || e.key === 'PageDown') {
      keyboardMode = true;
    }
  }

  function onPointerDown() {
    keyboardMode = false;
    moveTo(null);
  }

  function onFocusIn(e) {
    if (!keyboardMode && !opts.alwaysShow) return;
    if (e.target instanceof HTMLElement && scope.contains(e.target)) {
      // The lens draws a circular focus ring inside its oversized hit area. The heading of the page Internet is for screen
      // readers only, and it hides a moment after it got the focus: a ring would be an empty frame there.
      moveTo(e.target.classList.contains('pw-lens') || e.target.closest('#page-unblock > .page-heading') ? null : e.target);
    }
  }

  function onFocusOut() {
    requestAnimationFrame(() => {
      if (!scope.contains(document.activeElement)) moveTo(null);
    });
  }

  function onScroll() {
    if (targetEl && cur.op > 0.05) {
      cur = measure(targetEl);
      dest = { ...cur };
      draw();
    }
  }

  resize();
  window.addEventListener('resize', resize, { passive: true });
  window.addEventListener('scroll', onScroll, { passive: true, capture: true });
  document.addEventListener('keydown', onKeydown, true);
  document.addEventListener('pointerdown', onPointerDown, true);
  document.addEventListener('focusin', onFocusIn, true);
  document.addEventListener('focusout', onFocusOut, true);

  return {
    focus(node) {
      keyboardMode = true;
      moveTo(node, false);
    },
    destroy() {
      if (cancelRaf) cancelRaf();
      scope.classList.remove('pw-focus-managed');
      window.removeEventListener('resize', resize);
      window.removeEventListener('scroll', onScroll, true);
      document.removeEventListener('keydown', onKeydown, true);
      document.removeEventListener('pointerdown', onPointerDown, true);
      document.removeEventListener('focusin', onFocusIn, true);
      document.removeEventListener('focusout', onFocusOut, true);
      canvas.remove();
    },
  };
}

return {
  DUR, EASE_POINTS, easeOut, isReducedMotion,
  createStateText, createRollingNumber, createTimer, createSearchSteps,
  createSheet, createChoiceCards, createSwitch, createCheckbox,
  createSegmentedControl, createTabBar, createTile, createCopyButton,
  createProxyList, createQRCode, encodeQrMatrix, createStateCard, createToaster,
  createSkeleton, createFocusRing,
};
})();
globalThis.PWKit = PWKit;

const PW_ICONS = Object.freeze({
  globe: '<circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19"/><path d="M12 2.5a14.5 14.5 0 0 1 0 19a14.5 14.5 0 0 1 0-19"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2.5 12h2M19.5 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
  copy: '<rect x="8" y="8" width="11" height="12" rx="2.2"/><path d="M16 8V6a2.2 2.2 0 0 0-2.2-2.2H6A2.2 2.2 0 0 0 3.8 6v8.8A2.2 2.2 0 0 0 6 17h2"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  save: '<path d="M5 4h11l3 3v13H5z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
  sliders: '<path d="M4 7h4m4 0h8M4 17h10m4 0h2"/><circle cx="10" cy="7" r="2"/><circle cx="16" cy="17" r="2"/>',
  bolt: '<path d="M13 2.5 5 13h6l-1 8.5 8-10.5h-6z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>',
  shield: '<path d="M12 3 4.5 6v5.5C4.5 16.5 7.7 20 12 21c4.3-1 7.5-4.5 7.5-9.5V6z"/>',
  shieldOff: '<path d="M12 3 4.5 6v5.5C4.5 16.5 7.7 20 12 21c4.3-1 7.5-4.5 7.5-9.5V6z"/><path d="m8.5 9.5 7 7"/>',
  alert: '<path d="M12 4 3 19.5h18z"/><path d="M12 9.5v4.5M12 16.8v.2"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
  unlock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 7.3-2.2"/>',
  help: '<circle cx="12" cy="12" r="9.5"/><path d="M9.5 9.2a2.6 2.6 0 0 1 5 .9c0 1.8-2.5 2.4-2.5 3.9"/><path d="M12 17.2v.2"/>',
  send: '<path d="m21 3-9.5 9.5"/><path d="M21 3 14.5 21l-3.5-8-8-3.5z"/>',
  play: '<path d="M7 5.5 18 12 7 18.5z"/>',
  box: '<path d="M12 3 4 7.5v9L12 21l8-4.5v-9z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 12.5 9 5 9-5"/><path d="m3 16.5 9 5 9-5"/>',
  phone: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.2"/><path d="M11 18h2"/>',
  file: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
  table: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M3.5 9.5h17M3.5 14.5h17M9.5 9.5v10"/>',
  code: '<path d="m8.5 8-4.5 4 4.5 4M15.5 8l4.5 4-4.5 4M13.5 6l-3 12"/>',
  compass: '<circle cx="12" cy="12" r="9.5"/><path d="m15.8 8.2-2.1 5.5-5.5 2.1 2.1-5.5z"/>',
  refresh: '<path d="M20 11a8 8 0 1 0 2 5.3"/><path d="M20 4.5V11h-6.5"/>',
  trash: '<path d="M4.5 6.5h15M9 6.5v-2h6v2M6.5 6.5l1 13.5h9l1-13.5M10.5 11v5M13.5 11v5"/>',
  sparkles: '<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M18.5 16.5v3M17 18h3"/>',
  download: '<path d="M12 4v11M7.5 11l4.5 4.5 4.5-4.5M5 19.5h14"/>',
  bell: '<path d="M6 16v-4.5a6 6 0 1 1 12 0V16l1.5 2H4.5z"/><path d="M9.5 18a2.5 2.5 0 0 0 5 0"/>',
  star: '<path d="m12 3.5 2.7 5.5 6 .9-4.4 4.2 1 6-5.3-2.8-5.3 2.8 1-6-4.4-4.2 6-.9z"/>',
  edit: '<path d="M4 20h4l10.5-10.5-4-4L4 16z"/><path d="m13 7 4 4"/>',
  arrowRight: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  arrowUpRight: '<path d="M7 17 17 7M9 7h8v8"/>',
  chevronRight: '<path d="m9 6 6 6-6 6"/>',
  link: '<path d="M10 13.5a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1.5 1.5"/><path d="M14 10.5a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1.5-1.5"/>',
  users: '<circle cx="9" cy="8.5" r="3.2"/><path d="M3 19.5a6 6 0 0 1 12 0"/><circle cx="16.5" cy="9.5" r="2.5"/><path d="M15.8 14.5a5 5 0 0 1 5.2 5"/>',
  radio: '<circle cx="12" cy="12" r="2"/><path d="M8.5 8.5a5 5 0 0 0 0 7M15.5 8.5a5 5 0 0 1 0 7M5.5 5.5a9.2 9.2 0 0 0 0 13M18.5 5.5a9.2 9.2 0 0 1 0 13"/>',
  wifi: '<path d="M2.5 9a14.5 14.5 0 0 1 19 0M5.8 12.8a10 10 0 0 1 12.4 0M9.2 16.5a5.5 5.5 0 0 1 5.6 0"/><circle cx="12" cy="19.5" r="1"/>',
  filter: '<path d="M4 6h16l-6 7v5.5l-4-2V13z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  chat: '<path d="M4 5.5h16v11H9l-5 3.5z"/>',
  camera: '<rect x="3.5" y="6.5" width="17" height="13" rx="2"/><circle cx="12" cy="13" r="3.2"/><path d="M8.5 6.5 10 4h4l1.5 2.5"/>',
  book: '<path d="M5 4.5h11a3 3 0 0 1 3 3v12H8a3 3 0 0 1-3-3z"/><path d="M8 4.5v15"/>',
  cloud: '<path d="M6.5 18.5h11a4 4 0 0 0 .7-7.9A5.5 5.5 0 0 0 7.6 9.3 3.8 3.8 0 0 0 6.5 18.5z"/>',
  cpu: '<rect x="7" y="7" width="10" height="10" rx="1.8"/><path d="M10 3.5V7M14 3.5V7M10 17v3.5M14 17v3.5M3.5 10H7M3.5 14H7M17 10h3.5M17 14h3.5"/>',
  gitBranch: '<circle cx="6.5" cy="6" r="2.2"/><circle cx="6.5" cy="18" r="2.2"/><circle cx="17.5" cy="9" r="2.2"/><path d="M6.5 8.2v7.6M15.3 9H11a4.5 4.5 0 0 0-4.5 4.5"/>',
  scale: '<path d="M12 4v16M7 20h10M4 7.5h16"/><path d="m4 7.5-2 6h6zm16 0-2 6h6z"/>',
  flask: '<path d="M9.5 3.5h5M10.5 3.5v5L5 18a1.8 1.8 0 0 0 1.6 2.5h10.8A1.8 1.8 0 0 0 19 18l-5.5-9.5v-5"/>',
  settings: '<circle cx="12" cy="12" r="3.2"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 1.8.3h.1a1.6 1.6 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8v.1a1.6 1.6 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1z"/>',
  checkCircle: '<circle cx="12" cy="12" r="9"/><path d="m8.5 12 2.4 2.4 4.8-4.8"/>',
  ban: '<circle cx="12" cy="12" r="9"/><path d="m6 6 12 12"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 8.5-8.5M17.5 5.5l2.5 2.5M15 8l2 2"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>'
});

function pwIcon(name, size = 18, cls = '') {
  const body = PW_ICONS[name] || PW_ICONS.globe;
  const extra = cls ? ' ' + cls : '';
  return '<svg class="pw-ico' + extra + '" width="' + size + '" height="' + size + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + body + '</svg>';
}
globalThis.pwIcon = pwIcon;
