// The front page of the website. Without this file every text, picture and link is still there.
// Nothing here leaves the page except one question for the public numbers of the last check.
(() => {
  'use strict';

  const root = document.documentElement;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const $ = (query, from = document) => from.querySelector(query);
  const $$ = (query, from = document) => [...from.querySelectorAll(query)];
  const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
  const wait = time => new Promise(done => setTimeout(done, calm.matches ? 0 : time));
  const ease = part => 1 - (1 - part) ** 3;
  const number = value => Number(value).toLocaleString(root.lang);

  // ---- A photograph that lives: water moves, the northern lights sway, and one press lights the whole picture.

  const CORNERS = `attribute vec2 at; varying vec2 v; void main() { v = vec2(at.x * .5 + .5, .5 - at.y * .5); gl_Position = vec4(at, 0., 1.); }`;
  const LIGHT = `precision highp float;
    varying vec2 v;
    uniform sampler2D dark, lit;
    uniform vec2 size, photo, heart;
    uniform vec3 edge;
    uniform float time, burst, on, water, place, side, shore, sway, wave;
    uniform vec3 lamp;
    float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
    float noise(vec2 p) {
      vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
      return mix(mix(hash(i), hash(i + vec2(1., 0.)), f.x), mix(hash(i + vec2(0., 1.)), hash(i + vec2(1.)), f.x), f.y);
    }
    void main() {
      vec2 uv = v; float window = size.x / size.y, shape = photo.x / photo.y;
      if (window > shape) uv.y = (uv.y - place) * shape / window + place; else uv.x = (uv.x - side) * window / shape + side;
      float below = smoothstep(water, water + .015, uv.y), depth = clamp((uv.y - water) / (1. - water), 0., 1.);
      vec2 ripple = vec2(noise(vec2(uv.x * 30., uv.y * 60. / (depth + .22) - time * .8)), noise(vec2(uv.x * 22. + 9., uv.y * 48. / (depth + .22) + time * .6))) - .5;
      uv += ripple * vec2(.007, .011) * wave * below * (.2 + depth) * smoothstep(shore, shore - .08, uv.x);
      float height = smoothstep(water - .08, water - .34, uv.y) * sway;
      vec2 flow = vec2(noise(vec2(uv.x * 2.4 + time * .05, uv.y * 1.6 - time * .03)), noise(vec2(uv.x * 1.9 - time * .04 + 5., uv.y * 1.3 + time * .025))) - .5;
      vec3 night = texture2D(dark, uv).rgb, light = texture2D(lit, uv + flow * vec2(.05, .035) * height).rgb;
      float shine = dot(light, vec3(.2, .7, .1));
      light *= 1. + (noise(vec2(uv.x * 34. + flow.x * 26., time * .35)) - .45) * .75 * height * shine;
      light *= 1. + (noise(vec2(uv.x * 5., time * .16)) - .5) * .35 * shine * sway;
      float fire = lamp.z * (.55 + .45 * noise(vec2(time * 2.6, 3.)));
      light += vec3(1., .56, .2) * fire * (exp(-dot((uv - lamp.xy) * vec2(shape, 1.), (uv - lamp.xy) * vec2(shape, 1.)) * 95.) * .5);
      float far = length((v - heart) * vec2(window, 1.)) + (noise(v * 7. + time * .2) - .5) * .16, front = burst * 2.4;
      float seen = on * smoothstep(front, front - .5, far);
      vec3 color = mix(night, light, seen);
      color += edge * exp(-abs(far - front + .1) * 13.) * (1. - burst) * on * step(.001, burst) * .55;
      gl_FragColor = vec4(color, 1.);
    }`;

  class Living {
    constructor(box) {
      this.box = box;
      this.canvas = document.createElement('canvas');
      this.pictures = $$('img', box);
      this.water = Number(box.dataset.water || .6);
      this.place = Number(box.dataset.place || .5);
      this.side = Number(box.dataset.side || .5);
      this.shore = Number(box.dataset.shore || 9);           // right of it stands something that must not swim
      this.lamp = (box.dataset.lamp || '0 0 0').split(' ').map(Number);
      this.on = box.dataset.lit === 'true' ? 1 : 0;
      this.burst = this.on;
      this.heart = (box.dataset.heart || '.5 .5').split(' ').map(Number);
      this.edge = (box.dataset.edge || '.2 .95 .62').split(' ').map(Number);
      this.story = box.dataset.by === 'scroll' ? box.parentElement : null;
      this.visible = false;
      this.start = performance.now();
    }

    async begin() {
      const gl = this.gl = this.canvas.getContext('webgl', { antialias: false, alpha: false, powerPreference: 'low-power' });
      if (!gl) return;
      const program = gl.createProgram();
      for (const [kind, text] of [[gl.VERTEX_SHADER, CORNERS], [gl.FRAGMENT_SHADER, LIGHT]]) {
        const shader = gl.createShader(kind);
        gl.shaderSource(shader, text);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return;
        gl.attachShader(program, shader);
      }
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
      gl.useProgram(program);
      await Promise.all(this.pictures.map(picture => { picture.loading = 'eager'; return picture.decode().catch(() => {}); }));
      if (this.pictures.some(picture => !picture.naturalWidth)) return;
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.bindAttribLocation(program, 0, 'at');
      gl.vertexAttribPointer(gl.getAttribLocation(program, 'at'), 2, gl.FLOAT, false, 0, 0);
      this.at = name => gl.getUniformLocation(program, name);
      ['dark', 'lit'].forEach((name, slot) => {
        gl.activeTexture(gl.TEXTURE0 + slot);
        gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
        for (const [key, value] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, key, value);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, this.pictures[Math.min(slot, this.pictures.length - 1)]);
        gl.uniform1i(this.at(name), slot);
      });
      const picture = this.pictures[0];
      gl.uniform2f(this.at('photo'), picture.naturalWidth, picture.naturalHeight);
      gl.uniform1f(this.at('water'), this.water);
      gl.uniform1f(this.at('place'), this.place);
      gl.uniform1f(this.at('side'), this.side);
      gl.uniform1f(this.at('wave'), Number(this.box.dataset.wave || 1));
      gl.uniform1f(this.at('shore'), this.shore);
      gl.uniform3f(this.at('lamp'), ...this.lamp);
      gl.uniform3f(this.at('edge'), ...this.edge);
      gl.uniform1f(this.at('sway'), this.story ? 0 : 1);        // a morning sky has no northern lights
      this.ready = true;
      this.canvas.addEventListener('webglcontextlost', () => { this.canvas.remove(); this.gone = true; });
      this.fit();
      new ResizeObserver(() => this.fit()).observe(this.box);
      new IntersectionObserver(([entry]) => {
        this.visible = entry.isIntersecting;
        if (this.visible) this.ask();
      }).observe(this.box);
      calm.addEventListener('change', () => this.ask());
      this.box.append(this.canvas);
      this.draw();
    }

    fit() {
      // Soft light needs no more points than this, and a phone stays cool.
      const scale = Math.min(devicePixelRatio || 1, 1.5) * Math.min(1, 1500 / Math.max(this.box.clientWidth, 1));
      this.canvas.width = Math.max(1, Math.round(this.box.clientWidth * scale));
      this.canvas.height = Math.max(1, Math.round(this.box.clientHeight * scale));
      this.gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      this.ask();
    }

    ask() {
      if (this.waiting || this.gone || !this.ready) return;
      this.waiting = requestAnimationFrame(now => { this.waiting = 0; this.draw(now); });
    }

    draw(now = performance.now()) {
      const { gl } = this;
      if (this.story) {                // The morning comes as the page goes on.
        const box = this.story.getBoundingClientRect();
        this.burst = clamp((innerHeight * .8 - box.top) / Math.max(1, Math.min(box.height, innerHeight) * .95));
      } else if (this.on && this.burst < 1) this.burst = calm.matches ? 1 : clamp((now - this.pressed) / 2600);
      gl.uniform2f(this.at('size'), this.canvas.width, this.canvas.height);
      gl.uniform2f(this.at('heart'), ...this.heart);
      gl.uniform1f(this.at('time'), (now - this.start) / 1000);
      gl.uniform1f(this.at('burst'), this.story ? this.burst : ease(this.burst));
      gl.uniform1f(this.at('on'), this.on);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (this.visible && !document.hidden && !calm.matches) this.ask();
    }

    light(state, from) {
      if (from) {
        const box = this.box.getBoundingClientRect(), point = from.getBoundingClientRect();
        this.heart = [(point.x + point.width / 2 - box.x) / box.width, (point.y + point.height / 2 - box.y) / box.height];
      }
      this.on = state ? 1 : 0;
      this.burst = 0;
      this.pressed = performance.now();
      this.box.classList.toggle('is-lit', Boolean(state));
      this.ask();
    }
  }

  const living = new Map($$('[data-living]').map(box => [box, new Living(box)]));
  const early = new IntersectionObserver((entries, watcher) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      watcher.unobserve(entry.target);
      living.get(entry.target).begin().catch(() => {});
    }
  }, { rootMargin: '60% 0px' });
  for (const box of living.keys()) early.observe(box);
  addEventListener('scroll', () => { for (const one of living.values()) if (one.story) one.ask(); }, { passive: true });

  // ---- The button of the app. Here it only shows what happens.

  const hero = $('.hero');
  const orb = $('.orb');
  if (hero && orb) {
    const sky = living.get($('[data-living]', hero));
    const word = $('.orb-word', orb), state = $('.orb-state', hero), clock = $('.orb-clock', hero), stages = $$('.orb-stages li', hero);
    let run = 0, ticking = 0;
    const face = (name, words, text) => { hero.dataset.state = name; word.textContent = words; state.textContent = text; };
    const switchOff = () => {
      run += 1;
      clearInterval(ticking);
      clock.textContent = '';
      stages.forEach(item => item.className = '');
      face('off', orb.dataset.connect, orb.dataset.off);
      sky?.light(false);
    };
    const switchOn = async quick => {
      const mine = run += 1;
      state.setAttribute('aria-live', quick ? 'off' : 'polite');       // Nobody hears of a connection that they did not ask for.
      face('search', orb.dataset.server, orb.dataset.server);
      for (const [index, item] of stages.entries()) {
        item.className = 'is-now';
        await wait(quick ? 0 : [520, 900, 620, 240][index]);
        if (mine !== run) return;
        item.className = 'is-done';
      }
      face('on', orb.dataset.disconnect, orb.dataset.on);
      sky?.light(true, orb);
      let seconds = 0;
      const tick = () => { clock.textContent = `00:${String(seconds % 60).padStart(2, '0')}`; seconds += 1; };
      tick();
      if (!calm.matches) ticking = setInterval(tick, 1000);
    };
    orb.addEventListener('click', () => hero.dataset.state === 'off' ? switchOn() : switchOff());
    // Whoever scrolls on without a press still sees the light: the story goes on with the connection.
    addEventListener('scroll', () => { if (hero.dataset.state === 'off' && scrollY > innerHeight * .45) switchOn(true); }, { passive: true });
    hero.classList.add('is-ready');
  }

  // ---- Parts that tell their story while the page is scrolled.

  const stories = $$('.story').map(part => ({ part, pin: $('.pin', part), steps: Number(part.dataset.steps || 1), lines: $$('[data-step]', part), last: -1, over: 0 }));
  let asked = 0;
  // Words that are higher than the screen pass first. The steps begin when their lower edge is there.
  const measure = () => {
    for (const story of stories) {
      story.part.style.setProperty('--tall', `${story.pin.offsetHeight}px`);
      story.over = Math.max(0, -parseFloat(getComputedStyle(story.pin).top) || 0);
    }
    later();
  };
  const follow = () => {
    asked = 0;
    for (const story of stories) {
      const box = story.part.getBoundingClientRect(), room = box.height - innerHeight - story.over;
      if (box.bottom < -200 || box.top > innerHeight + 200) continue;
      const way = room > 40 ? clamp((-box.top - story.over) / room) : clamp((innerHeight * .75 - box.top) / box.height);
      story.part.style.setProperty('--way', way.toFixed(4));
      const step = Math.min(story.steps, 1 + Math.floor(way * story.steps * .999));
      if (step === story.last) continue;
      story.last = step;
      story.part.dataset.now = step;
      for (const line of story.lines) line.classList.toggle('is-now', Number(line.dataset.step) === step);
      story.part.dispatchEvent(new CustomEvent('step', { detail: step }));
    }
  };
  const later = () => { asked ||= requestAnimationFrame(follow); };
  addEventListener('scroll', later, { passive: true });
  addEventListener('resize', measure);
  const sizes = new ResizeObserver(measure);
  for (const story of stories) sizes.observe(story.pin);
  measure();
  follow();
  for (const button of $$('.story [data-go]')) {
    button.addEventListener('click', () => {
      const { part, steps, over } = stories.find(story => story.part.contains(button)), room = part.offsetHeight - innerHeight - over;
      scrollTo({ top: part.offsetTop + over + room * (Number(button.dataset.go) - .5) / steps, behavior: calm.matches ? 'auto' : 'smooth' });
    });
  }

  // ---- Hundreds of lanterns. The lighthouse asks each one, and only a few answer.

  const lists = $('#lists');
  if (lists) {
    const canvas = $('canvas.lights', lists), ink = canvas.getContext('2d'), photo = $('img', lists);
    const lamp = [Number(canvas.dataset.lampX), Number(canvas.dataset.lampY)], place = Number(photo.parentElement.dataset.place || .5), side = Number(photo.parentElement.dataset.side || .5);
    const LOW = 1.6;       // how much flatter the round of the beam is than a circle
    let lanterns = [], visible = false, waiting = 0, share = .06, frame = null;
    const measure = () => {
      const width = canvas.clientWidth, height = canvas.clientHeight, scale = Math.min(devicePixelRatio || 1, 2);
      if (!width || !photo.naturalWidth) return;
      canvas.width = width * scale;
      canvas.height = height * scale;
      const fit = Math.max(width / photo.naturalWidth, height / photo.naturalHeight), wide = photo.naturalWidth * fit, high = photo.naturalHeight * fit;
      frame = { scale, width, height, wide, high, left: (width - wide) * side, top: (height - high) * place };
    };
    const load = async () => {
      const answer = await fetch(canvas.dataset.lanterns);
      const rows = await answer.json();
      const shape = photo.naturalHeight / photo.naturalWidth;
      lanterns = rows.map(([x, y, size], index) => {
        const luck = ((index * 7919 + 104729) % 1009) / 1009;
        // One of the large ones in front always answers: the eye is there when the round ends.
        const chosen = Math.abs(x - .5957) < .01 && y > .7;
        return { x, y, size, angle: Math.atan2((y - lamp[1]) * shape * LOW, x - lamp[0]), luck: chosen ? 0 : size > .045 ? 1 : luck, beat: luck * 6.28 };
      });
      measure();
      ask();
    };
    const draw = now => {
      waiting = 0;
      if (!frame || !lanterns.length) return;
      const way = Number(lists.style.getPropertyValue('--way') || 0), { scale, width, height, wide, high, left, top } = frame;
      // The beam makes its round between a fifth and four fifths of the way.
      const sweep = clamp((way - .2) / .58), beam = Math.PI * 1.01 - Math.PI * 1.03 * sweep;
      ink.setTransform(scale, 0, 0, scale, 0, 0);
      ink.clearRect(0, 0, width, height);
      ink.globalCompositeOperation = 'lighter';
      const at = (x, y) => [left + x * wide, top + y * high], [lampX, lampY] = at(...lamp);
      if (sweep > 0 && sweep < 1) {
        const strength = Math.min(1, sweep * 9, (1 - sweep) * 9), long = Math.max(width, height) * 1.25;
        const glow = ink.createRadialGradient(lampX, lampY, 0, lampX, lampY, long);
        glow.addColorStop(0, `rgb(170 255 222 / ${.1 * strength})`);
        glow.addColorStop(.3, `rgb(70 225 170 / ${.036 * strength})`);
        glow.addColorStop(1, 'rgb(16 185 129 / 0)');
        ink.fillStyle = glow;
        // Many thin fans over each other have no hard edge.
        for (let fan = 1; fan <= 18; fan += 1) {
          ink.beginPath();
          ink.moveTo(lampX, lampY);
          for (const side of [-fan, fan]) ink.lineTo(lampX + Math.cos(beam + side * .006) * long, lampY + Math.sin(beam + side * .006) * long / LOW);
          ink.fill();
        }
      }
      if (sweep > 0) {
        spot(lampX, lampY, 34 + 5 * Math.sin(now / 340), GREEN, .95);
        spot(lampX, lampY, 12, WHITE, .9);
      }
      const time = calm.matches ? 0 : now / 1000;
      for (const item of lanterns) {
        const [x, y] = at(item.x, item.y), size = Math.max(2.2, item.size * wide);
        if (x < -size * 3 || x > width + size * 3) continue;
        const passed = (item.angle - beam) / .1, alive = item.luck < share;
        if (sweep <= 0 || passed < -1) spot(x, y, size * 1.25, GREY, .16 + .06 * Math.sin(time * 1.4 + item.beat));
        else if (passed < 1) spot(x, y, size * 1.7, WHITE, .62 * (1 - Math.abs(passed) * .5));
        else if (alive) {
          const breath = 1 + .05 * Math.sin(time * 1.8 + item.beat), born = Math.min(1, (passed - 1) / 2.5);
          const near = size > 40, quiet = near && width < 768 ? .55 : 1;       // on a phone the numbers stand over it
          spot(x, y, size * (near ? 1.9 : 3) * breath, GREEN, .95 * born * quiet);
          spot(x, y, size * .8, WHITE, .55 * born * quiet);
          if (size > 9) spot(x, y + size * 2, size * 1.7, GREEN, .3 * born, .55);      // its light on the water
        } else if (passed < 7) spot(x, y, size * 1.3, RED, .42 * (7 - passed) / 7);
      }
      if (visible && !calm.matches && !document.hidden) ask();
    };
    // A soft point of light is drawn once for each colour and only copied after that.
    const soft = color => {
      const sheet = document.createElement('canvas'), brush = sheet.getContext('2d');
      sheet.width = sheet.height = 128;
      const glow = brush.createRadialGradient(64, 64, 0, 64, 64, 64);
      for (const [place, part] of [[0, 1], [.18, .72], [.4, .28], [.7, .07], [1, 0]]) glow.addColorStop(place, `rgb(${color} / ${part})`);
      brush.fillStyle = glow;
      brush.fillRect(0, 0, 128, 128);
      return sheet;
    };
    const WHITE = soft('214 255 238'), GREEN = soft('46 226 160'), GREY = soft('178 206 190'), RED = soft('222 118 58');
    const spot = (x, y, radius, light, strength, flat = 1) => {
      ink.globalAlpha = clamp(strength);
      ink.drawImage(light, x - radius, y - radius * flat, radius * 2, radius * 2 * flat);
      ink.globalAlpha = 1;
    };
    const ask = () => { waiting ||= requestAnimationFrame(draw); };
    new IntersectionObserver(([entry], watcher) => {
      if (!entry.isIntersecting) return;
      watcher.disconnect();
      photo.loading = 'eager';
      photo.decode().catch(() => {}).then(load).catch(() => {});
    }, { rootMargin: '80% 0px' }).observe(lists);
    new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; if (visible) ask(); }).observe(lists);
    new ResizeObserver(() => { measure(); ask(); }).observe(canvas);
    addEventListener('scroll', ask, { passive: true });

    // The numbers of the last check. When they do not come, the sentences stand alone.
    const counts = $('.counts', lists), sources = counts.dataset.sources.split(' ');
    const read = async name => {
      for (const base of sources) {
        try {
          const answer = await fetch(base + name, { cache: 'no-cache' });
          if (answer.ok) return await answer.json();
        } catch { /* the next copy */ }
      }
      return null;
    };
    const roll = (field, value) => {
      const begin = performance.now();
      const step = now => {
        const part = calm.matches ? 1 : clamp((now - begin) / 1400);
        field.textContent = number(Math.round(value * ease(part)));
        if (part < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    };
    let data = null, step = 0;
    const show = () => {
      if (!data) return;
      for (const [index, name] of ['asked', 'opened', 'published'].entries()) {
        const field = $(`[data-count="${name}"]`, counts);
        if (step > index && !field.dataset.shown) { field.dataset.shown = 'yes'; field.closest('div').classList.add('is-seen'); roll(field, data[name]); }
      }
    };
    lists.addEventListener('step', event => { step = event.detail; show(); });
    new IntersectionObserver(async ([entry], watcher) => {
      if (!entry.isIntersecting) return;
      watcher.disconnect();
      const [proxies, servers] = await Promise.all([read('proxies.json'), read('fresh.json')]);
      if (!proxies || ![proxies.asked, proxies.opened, proxies.published].every(value => Number.isInteger(value) && value > 0)) return;
      data = proxies;
      share = Math.max(.05, proxies.opened / proxies.asked);
      counts.hidden = false;
      step = Number(lists.dataset.now || 0);
      show();
      const live = $('.live-now', lists);
      if (live && servers && Number.isInteger(servers.published)) {
        $('[data-count="servers"]', live).textContent = number(servers.published);
        $('[data-count="countries"]', live).textContent = number(Object.keys(servers.countries || {}).length);
        const when = $('.live-when', live), hours = Math.round((Date.now() - Date.parse(proxies.checked_at)) / 36e5);
        if (hours >= 0 && hours < 200) {
          const words = new Intl.RelativeTimeFormat(root.lang, { numeric: 'auto' });
          when.textContent = `· ${when.dataset.word} ${hours < 1 ? words.format(-Math.max(1, Math.round(hours * 60)), 'minute') : hours < 48 ? words.format(-hours, 'hour') : words.format(-Math.round(hours / 24), 'day')}`;
        }
        live.hidden = false;
      }
    }, { rootMargin: '100% 0px' }).observe(lists);
  }

  // ---- The harbour: from one pier a light goes out to every boat, each time to another one.

  const sails = $('canvas.sails');
  if (sails) {
    const ink = sails.getContext('2d'), photo = $('img', sails.parentElement), pier = sails.dataset.pier.split(' ').map(Number);
    const boats = sails.dataset.boats.split(' ').map(pair => pair.split(',').map(Number));
    let frame = null, visible = false, waiting = 0, flights = [], last = 0, next = 0;
    const fit = () => {
      const width = sails.clientWidth, height = sails.clientHeight, scale = Math.min(devicePixelRatio || 1, 2);
      if (!width || !photo.naturalWidth) return;
      sails.width = width * scale;
      sails.height = height * scale;
      const part = Math.max(width / photo.naturalWidth, height / photo.naturalHeight), wide = photo.naturalWidth * part, high = photo.naturalHeight * part;
      frame = { scale, width, height, at: ([x, y]) => [(width - wide) / 2 + x * wide, (height - high) / 2 + y * high] };
    };
    const dot = (x, y, radius, strength) => {
      const glow = ink.createRadialGradient(x, y, 0, x, y, radius);
      glow.addColorStop(0, `rgb(226 255 243 / ${strength})`);
      glow.addColorStop(.25, `rgb(75 240 175 / ${strength * .55})`);
      glow.addColorStop(1, 'rgb(16 185 129 / 0)');
      ink.fillStyle = glow;
      ink.fillRect(x - radius, y - radius, radius * 2, radius * 2);
    };
    const draw = now => {
      waiting = 0;
      if (!frame) return;
      const { scale, width, height, at } = frame, [startX, startY] = at(pier);
      ink.setTransform(scale, 0, 0, scale, 0, 0);
      ink.clearRect(0, 0, width, height);
      ink.globalCompositeOperation = 'lighter';
      if (now > next) {
        next = now + 420;
        last = (last + 7) % boats.length;
        flights.push({ boat: at(boats[last]), born: now, time: 1500 + 700 * Math.abs(boats[last][0] - .5) });
      }
      flights = flights.filter(item => now - item.born < item.time + 1500);
      for (const { boat: [x, y], born, time } of flights) {
        // The trails leave the pier steeply and bend to the side.
        const bendX = startX + (x - startX) * .34, bendY = startY + (y - startY) * .72, part = ease(clamp((now - born) / time));
        const point = t => [(1 - t) ** 2 * startX + 2 * (1 - t) * t * bendX + t * t * x, (1 - t) ** 2 * startY + 2 * (1 - t) * t * bendY + t * t * y];
        const far = .45 + .55 * clamp((y - at([0, .22])[1]) / (startY - at([0, .22])[1])), away = clamp((now - born - time) / 1500);
        if (part < 1) for (let tail = 0; tail < 12; tail += 1) dot(...point(Math.max(0, part - tail * .016)), (13 - tail * .7) * (1.1 - part * .55), .7 * (1 - tail / 12));
        else dot(x, y, 46 * far * (1 + away * .5), .95 * (1 - away));
      }
      if (visible && !document.hidden) ask();
    };
    const ask = () => { if (!calm.matches) waiting ||= requestAnimationFrame(draw); };
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible) photo.decode().catch(() => {}).then(() => { fit(); ask(); });
    }).observe(sails);
    new ResizeObserver(fit).observe(sails);
  }

  // ---- What nobody sees does not move.

  const away = new IntersectionObserver(entries => { for (const entry of entries) entry.target.classList.toggle('is-away', !entry.isIntersecting); });
  for (const part of $$('.front > section')) away.observe(part);

  // ---- Things that come in when they are seen.

  const seen = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) { entry.target.classList.add('is-seen'); seen.unobserve(entry.target); }
  }, { rootMargin: '0px 0px -12% 0px', threshold: .12 });
  for (const item of $$('.rise, .draw, .versus, .terminal')) seen.observe(item);

  // A card leans a little towards the pointer.
  if (matchMedia('(hover: hover) and (pointer: fine)').matches) {
    for (const card of $$('.lean')) {
      card.addEventListener('pointermove', event => {
        if (calm.matches) return;
        const box = card.getBoundingClientRect();
        card.style.setProperty('--x', ((event.clientX - box.x) / box.width - .5).toFixed(3));
        card.style.setProperty('--y', ((event.clientY - box.y) / box.height - .5).toFixed(3));
      });
      card.addEventListener('pointerleave', () => { card.style.setProperty('--x', 0); card.style.setProperty('--y', 0); });
    }
  }

  // ---- Who sees what: three ways to connect.

  const picker = $('.who');
  if (picker) {
    const tabs = $$('[role=tab]', picker), panels = $$('[role=tabpanel]', picker);
    const choose = (tab, focus) => {
      tabs.forEach(item => { const own = item === tab; item.setAttribute('aria-selected', own); item.tabIndex = own ? 0 : -1; });
      panels.forEach(panel => { panel.hidden = panel.id !== tab.getAttribute('aria-controls'); });
      picker.dataset.way = tab.dataset.way;
      if (focus) tab.focus();
    };
    tabs.forEach((tab, index) => {
      tab.addEventListener('click', () => choose(tab));
      tab.addEventListener('keydown', event => {
        const forward = getComputedStyle(picker).direction === 'rtl' ? 'ArrowLeft' : 'ArrowRight', back = forward === 'ArrowLeft' ? 'ArrowRight' : 'ArrowLeft';
        const move = { [forward]: 1, [back]: -1 }[event.key];
        if (!move) return;
        event.preventDefault();
        choose(tabs[(index + move + tabs.length) % tabs.length], true);
      });
    });
    choose(tabs[0]);
  }

  // ---- Every function: choose a theme or type a word.

  const book = $('.book');
  if (book) {
    const chips = $$('.chip', book), parts = $$('.book-part', book), field = $('input', book), none = $('.book-none', book);
    // A long theme shows its first lines. The button names how many more there are.
    const narrow = matchMedia('(max-width: 48rem)'), more = document.createElement('button');
    more.type = 'button';
    more.className = 'book-more';
    none.after(more);
    let chosen = chips[0].dataset.part, whole = false;
    const update = () => {
      const words = field.value.trim().toLocaleLowerCase(root.lang).split(/\s+/).filter(Boolean);
      let found = 0;
      for (const part of parts) {
        let own = 0;
        for (const line of $$('li', part)) {
          const fits = !words.length || words.every(word => line.textContent.toLocaleLowerCase(root.lang).includes(word));
          line.hidden = !fits || (!words.length && !whole && own >= (narrow.matches ? 6 : 10));
          own += fits;
        }
        part.hidden = words.length ? !own : part.dataset.part !== chosen;
        part.open = true;
        $('.count', part).textContent = words.length ? own : $$('li', part).length;
        found += part.hidden ? 0 : own;
      }
      for (const chip of chips) chip.setAttribute('aria-pressed', !words.length && chip.dataset.part === chosen);
      none.hidden = found > 0;
      const rest = words.length ? 0 : $$('li[hidden]', parts.find(part => !part.hidden)).length;
      more.hidden = !rest;
      more.textContent = `+${number(rest)}`;
      more.setAttribute('aria-label', `${book.dataset.all} (+${number(rest)})`);
      book.classList.toggle('is-search', words.length > 0);
    };
    for (const chip of chips) chip.addEventListener('click', () => { chosen = chip.dataset.part; whole = false; field.value = ''; update(); });
    more.addEventListener('click', () => {
      const next = $$('li[hidden]', parts.find(part => !part.hidden))[0];
      whole = true;
      update();
      ($('a', next) || field).focus({ preventScroll: true });       // The button is gone, the reader goes on with the first new line.
    });
    narrow.addEventListener('change', update);
    field.addEventListener('input', update);
    book.classList.add('is-live');
    update();
  }

  // ---- The commands: a copy with one press.

  for (const button of $$('[data-copy]')) {
    button.hidden = !navigator.clipboard;
    button.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText($(button.dataset.copy).textContent.trim());
        button.classList.add('is-done');
        setTimeout(() => button.classList.remove('is-done'), 1600);
      } catch { /* the text can be selected by hand */ }
    });
  }

  // ---- On a phone the way to the file stays at hand between the first screen and the files.

  const bar = $('.get-bar'), first = $('.hero .actions'), files = $('#get');
  if (bar && first && files) {
    const near = new Map([[first, true], [files, false]]);
    const watch = new IntersectionObserver(entries => {
      for (const entry of entries) near.set(entry.target, entry.isIntersecting || (entry.target === files && entry.boundingClientRect.top < 0));
      const show = ![...near.values()].some(Boolean);
      bar.hidden = false;
      bar.classList.toggle('is-shown', show);
      bar.inert = !show;
    });
    for (const item of near.keys()) watch.observe(item);
  }

  // ---- The file for this device.

  const agent = navigator.userAgent;
  const system = /iPhone|iPad|iPod/.test(agent) || (/Macintosh/.test(agent) && navigator.maxTouchPoints > 1) ? 'iphone'
    : /Android/.test(agent) ? 'android' : /Windows/.test(agent) ? 'windows' : /Macintosh/.test(agent) ? 'mac' : /Linux|X11/.test(agent) ? 'linux' : '';
  const own = system && $(`.devices [data-system="${system}"]`);
  if (own) {
    own.classList.add('is-here');
    for (const button of $$('.get')) {
      button.href = own.href;
      if (system === 'iphone') button.textContent = button.dataset.iphone;      // There is no app of ours to download, but there are three ways.
      else {
        const small = document.createElement('small');
        small.textContent = own.dataset.name;
        button.append(' ', small);
      }
    }
  }
})();
