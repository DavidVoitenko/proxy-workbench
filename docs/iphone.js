// Progressive enhancement for the "Your iPhone" guided picker.
// Without this script all five ways stay visible as an ordinary list with headings.
(() => {
  'use strict';

  const stage = document.querySelector('.iphone-stage');
  if (!stage) return;
  const picker = stage.querySelector('.iphone-picker');
  const ways = [...stage.querySelectorAll('.iphone-way')];
  if (!picker || !ways.length) return;

  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const docMain = document.querySelector('main.doc');
  const toc = document.querySelector('.doc-toc');
  if (toc) toc.hidden = true;
  if (docMain) docMain.classList.remove('has-contents');

  const d = stage.dataset;
  const wayIds = ways.map(item => item.id);
  const wayMap = new Map(ways.map(item => [item.id, item]));
  const wayTitles = new Map(ways.map(item => [item.id, item.dataset.short || item.querySelector('h2')?.textContent?.trim() || item.id]));

  const questions = {
    pc: picker.querySelector('[data-question="pc"]'),
    key: picker.querySelector('[data-question="key"]'),
    open: picker.querySelector('[data-question="open"]'),
  };
  const dots = [...picker.querySelectorAll('.iphone-dots .lamp')];
  const progressText = picker.querySelector('.iphone-progress-text');
  const resetBtn = picker.querySelector('.iphone-reset');
  const promptEl = picker.querySelector('.iphone-prompt');
  const live = stage.querySelector('.iphone-live');

  // Fallback chains keep only ways that fit the visitor's answers.
  const CHAINS = {
    hiddify: ['hiddify', 'karing', 'wifi', 'home-gateway', 'own-key'],
    'hiddify-nopc': ['hiddify', 'karing'],
    'karing-nopc': ['karing', 'hiddify'],
    wifi: ['wifi', 'hiddify', 'karing', 'home-gateway', 'own-key'],
    'home-gateway': ['home-gateway', 'wifi', 'hiddify', 'karing', 'own-key'],
    'own-key-pc': ['own-key', 'wifi', 'home-gateway', 'hiddify', 'karing'],
    'own-key-nopc': ['own-key', 'karing', 'hiddify'],
  };

  // Direct hash entries pre-fill the matching canonical answers so sharing a link works cleanly.
  const HASH_PRESETS = {
    hiddify: { pc: 'no', key: 'no', open: null, chain: 'hiddify-nopc', step: 0 },
    karing: { pc: 'no', key: 'no', open: null, chain: 'karing-nopc', step: 0 },
    'own-key': { pc: 'no', key: 'yes', open: null, chain: 'own-key-nopc', step: 0 },
    wifi: { pc: 'yes', key: 'no', open: 'browser', chain: 'wifi', step: 0 },
    'home-gateway': { pc: 'yes', key: 'no', open: 'apps', chain: 'home-gateway', step: 0 },
  };

  const state = { pc: null, key: null, open: null, chainKey: null, step: 0 };

  const say = text => {
    if (!live) return;
    live.textContent = '';
    requestAnimationFrame(() => { live.textContent = text; });
  };

  const resolve = () => {
    if (!state.pc || !state.key) return { needOpen: false, way: null, chainKey: null };
    if (state.key === 'yes') {
      return { needOpen: false, way: 'own-key', chainKey: state.pc === 'yes' ? 'own-key-pc' : 'own-key-nopc' };
    }
    if (state.pc === 'no') return { needOpen: false, way: 'hiddify', chainKey: 'hiddify-nopc' };
    if (!state.open) return { needOpen: true, way: null, chainKey: null };
    if (state.open === 'browser') return { needOpen: true, way: 'wifi', chainKey: 'wifi' };
    return { needOpen: true, way: 'hiddify', chainKey: 'hiddify' };
  };

  const syncHash = id => {
    const target = id ? `#${id}` : location.pathname + location.search;
    if ((id && location.hash !== target) || (!id && HASH_PRESETS[location.hash.slice(1)])) {
      history.replaceState(null, '', target);
    }
  };

  const scrollToEl = el => {
    if (!el) return;
    const box = el.getBoundingClientRect();
    if (box.top < 0 || box.top > innerHeight * 0.78) {
      el.scrollIntoView({ block: 'start', behavior: calm.matches ? 'auto' : 'smooth' });
    }
  };

  const decorateWay = (way, chain, step) => {
    const bar = way.querySelector('.iphone-fallback');
    if (!bar) return;
    const nextBtn = bar.querySelector('.iphone-next');
    const prevBtn = bar.querySelector('.iphone-prev');
    const altLink = bar.querySelector('.iphone-alt-link');
    const nextId = chain[step + 1] || null;
    const prevId = step > 0 ? chain[step - 1] : null;
    if (nextBtn) {
      if (nextId) {
        const name = wayTitles.get(nextId) || nextId;
        nextBtn.textContent = (d.nextTpl || 'Try {way}').replace('{way}', name);
        nextBtn.dataset.go = nextId;
        nextBtn.hidden = false;
      } else {
        nextBtn.hidden = true;
      }
    }
    if (prevBtn) {
      if (prevId) {
        prevBtn.hidden = false;
      } else {
        prevBtn.hidden = true;
      }
    }
    if (altLink) {
      altLink.hidden = Boolean(nextId);
    }
    bar.hidden = false;
  };

  const render = ({ updateHash = true, focusWay = false, announce = false } = {}) => {
    const resolved = resolve();
    const hasAnswer = Boolean(state.pc || state.key || state.open);
    const activeChainKey = state.chainKey || resolved.chainKey;
    const activeChain = activeChainKey ? CHAINS[activeChainKey] : [];
    const activeWayId = activeChain.length ? activeChain[Math.min(state.step, activeChain.length - 1)] : null;

    if (questions.pc) {
      questions.pc.hidden = false;
      questions.pc.classList.toggle('is-answered', Boolean(state.pc));
    }
    if (questions.key) {
      questions.key.hidden = !state.pc;
      questions.key.classList.toggle('is-answered', Boolean(state.key));
    }
    if (questions.open) {
      questions.open.hidden = !resolved.needOpen;
      questions.open.classList.toggle('is-answered', Boolean(state.open));
    }

    const total = resolved.needOpen ? 3 : 2;
    const answered = (state.pc ? 1 : 0) + (state.key ? 1 : 0) + (resolved.needOpen && state.open ? 1 : 0);
    dots.forEach((lamp, index) => {
      const visible = index < total;
      lamp.hidden = !visible;
      lamp.classList.toggle('is-on', index < answered);
    });
    if (progressText) {
      const tpl = d.progressTpl || 'Question {done} of {total}';
      const done = activeWayId ? total : Math.min(total, answered + 1);
      progressText.textContent = (activeWayId ? (d.doneLabel || tpl) : tpl)
        .replace('{done}', String(done))
        .replace('{total}', String(total));
    }
    if (resetBtn) resetBtn.hidden = !hasAnswer && !activeWayId;
    if (promptEl) promptEl.hidden = Boolean(activeWayId);

    for (const [name, fieldset] of Object.entries(questions)) {
      if (!fieldset) continue;
      for (const btn of fieldset.querySelectorAll('button[data-value]')) {
        btn.setAttribute('aria-pressed', String(state[name] === btn.dataset.value));
      }
    }

    for (const way of ways) {
      const isActive = way.id === activeWayId;
      way.hidden = !isActive;
      if (isActive) decorateWay(way, activeChain, Math.min(state.step, activeChain.length - 1));
    }

    if (updateHash) syncHash(activeWayId);
    stage.dispatchEvent(new Event('cable'));

    if (activeWayId && announce) {
      const name = wayTitles.get(activeWayId) || activeWayId;
      say((d.announceTpl || 'Shown: {way}').replace('{way}', name));
    }
    if (activeWayId && focusWay) {
      const target = wayMap.get(activeWayId);
      const heading = target?.querySelector('h2');
      if (heading) {
        heading.setAttribute('tabindex', '-1');
        heading.focus({ preventScroll: true });
      }
      scrollToEl(target);
    }
  };

  // Wire up answer keys with RTL-aware arrow-key navigation.
  for (const [name, fieldset] of Object.entries(questions)) {
    if (!fieldset) continue;
    const buttons = [...fieldset.querySelectorAll('button[data-value]')];
    buttons.forEach((btn, index) => {
      btn.addEventListener('click', () => {
        state[name] = btn.dataset.value;
        if (name === 'pc' && state.pc === 'no') state.open = null;
        if (name === 'key' && state.key === 'yes') state.open = null;
        state.chainKey = null;
        state.step = 0;
        const resolved = resolve();
        render({ updateHash: true, focusWay: false, announce: Boolean(resolved.way) });
        if (resolved.way) {
          scrollToEl(wayMap.get(resolved.way));
        } else if (name === 'pc' && questions.key && !questions.key.hidden) {
          questions.key.querySelector('button[data-value]')?.focus({ preventScroll: true });
        } else if (name === 'key' && questions.open && !questions.open.hidden) {
          questions.open.querySelector('button[data-value]')?.focus({ preventScroll: true });
        }
      });
      btn.addEventListener('keydown', event => {
        const rtl = getComputedStyle(fieldset).direction === 'rtl';
        const step = event.key === 'ArrowDown' ? 1
          : event.key === 'ArrowUp' ? -1
          : event.key === (rtl ? 'ArrowLeft' : 'ArrowRight') ? 1
          : event.key === (rtl ? 'ArrowRight' : 'ArrowLeft') ? -1
          : 0;
        if (event.key === 'Home') {
          event.preventDefault();
          buttons[0].focus();
        } else if (event.key === 'End') {
          event.preventDefault();
          buttons[buttons.length - 1].focus();
        } else if (step) {
          event.preventDefault();
          buttons[(index + step + buttons.length) % buttons.length].focus();
        }
      });
    });
  }

  // Fallback bar buttons inside each way.
  for (const way of ways) {
    const bar = way.querySelector('.iphone-fallback');
    if (!bar) continue;
    const nextBtn = bar.querySelector('.iphone-next');
    const prevBtn = bar.querySelector('.iphone-prev');
    if (nextBtn) {
      nextBtn.addEventListener('click', () => {
        const resolved = resolve();
        const chainKey = state.chainKey || resolved.chainKey || (wayIds.includes(way.id) ? way.id : 'hiddify');
        state.chainKey = chainKey;
        const chain = CHAINS[chainKey] || CHAINS.hiddify;
        if (state.step + 1 < chain.length) {
          state.step += 1;
          render({ updateHash: true, focusWay: true, announce: true });
        }
      });
    }
    if (prevBtn) {
      prevBtn.addEventListener('click', () => {
        if (state.step > 0) {
          state.step -= 1;
          render({ updateHash: true, focusWay: true, announce: true });
        }
      });
    }
  }

  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      state.pc = null;
      state.key = null;
      state.open = null;
      state.chainKey = null;
      state.step = 0;
      render({ updateHash: true, focusWay: false, announce: false });
      questions.pc?.querySelector('button[data-value]')?.focus({ preventScroll: true });
      say(d.resetAnnounce || '');
    });
  }

  const applyHash = () => {
    const raw = location.hash.slice(1);
    const preset = HASH_PRESETS[raw];
    if (!preset) return false;
    state.pc = preset.pc;
    state.key = preset.key;
    state.open = preset.open;
    state.chainKey = preset.chain;
    state.step = preset.step;
    render({ updateHash: false, focusWay: false, announce: false });
    return true;
  };

  addEventListener('hashchange', () => {
    applyHash();
  });

  picker.hidden = false;
  if (!applyHash()) render({ updateHash: false, focusWay: false, announce: false });
})();
