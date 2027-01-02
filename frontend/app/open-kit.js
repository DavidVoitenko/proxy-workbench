// A file from a USB stick: is it real, fresh and for these systems. `kit` is described in `unblock.js`, where the cards are made.
// "I was given a file" takes three kinds of files. A .pwopen file of a friend stays with the form that is there. The file of the
// project (.pwpack) and the travel kit come here: first what is inside, then the program and the servers.
function createOpenKit(kit) {
  const {el, label, node, button, notice, fault, task, act, work, send, size, moment, list, copy} = kit;
  const area = 'receive', own = (name, values) => label('openKit.' + name, values);
  const input = el('receive-file'), zone = el('receive'), form = el('receive-form');
  const kinds = new WeakMap();                    // A chosen file -> 'pack', 'trip' or 'open', by its first bytes.
  const names = {'windows-x64': 'Windows', 'windows-arm64': 'Windows (ARM)', 'macos-arm64': 'Mac (Apple M)', 'macos-x86_64': 'Mac (Intel)',
    'linux-x86_64': 'Linux (x86_64)', 'linux-arm64': 'Linux (ARM64)', 'android-arm64': 'Android', 'android-armv7': 'Android (ARMv7)', 'android-x86_64': 'Android (x86_64)'};
  let given = null, found = null;                 // {upload} or {path} of the checked file, with its password, and the answer about it.

  zone.append(...kit.part('open-kit').childNodes);

  // ---- Which file is it ---------------------------------------------------------
  const byName = file => /\.pwpack$/i.test(file.name) ? 'pack' : /\.zip$/i.test(file.name) ? 'trip' : 'open';
  async function kindOf(file) {
    try {
      const bytes = new Uint8Array(await file.slice(0, 64).arrayBuffer()), text = String.fromCharCode(...bytes);
      // A .pwopen file is a ZIP as well. Its first entry is always the manifest.
      const kind = text.startsWith('{"expires":') ? 'pack' : !text.startsWith('PK\x03\x04') ? byName(file) : text.slice(30, 43) === 'manifest.json' ? 'open' : 'trip';
      kinds.set(file, kind);
    } catch { kinds.set(file, byName(file)); }
    return kinds.get(file);
  }
  const kindNow = file => kinds.get(file) || byName(file);
  input.addEventListener('change', () => {
    forget();
    if (input.files[0]) kindOf(input.files[0]);
  });
  // Before the form sees it. What is not ours here goes on to the form.
  zone.addEventListener('submit', event => {
    const file = input.files[0];
    if (event.target !== form || !file || kindNow(file) === 'open') return;
    event.preventDefault();
    event.stopPropagation();
    check({file});
  }, true);

  // ---- A file that was dropped ------------------------------------------------------
  const page = zone.closest('.page') || document.body;
  const carries = event => [...event.dataTransfer?.types || []].includes('Files');
  const over = on => zone.classList.toggle('ob-kit-over', on);
  for (const kind of ['dragenter', 'dragover']) page.addEventListener(kind, event => { if (carries(event)) { event.preventDefault(); over(true); } });
  page.addEventListener('dragleave', event => { if (!page.contains(event.relatedTarget)) over(false); });
  page.addEventListener('drop', async event => {
    over(false);
    if (event.defaultPrevented) return;           // A field of its own has taken the file.
    const entry = event.dataTransfer?.items?.[0]?.webkitGetAsEntry?.(), files = event.dataTransfer?.files;
    if (!files?.length || entry?.isDirectory && !zone.contains(event.target)) return;
    if (!entry?.isDirectory && !/\.(?:pwpack|pwopen|zip)$/i.test(files[0].name) && !zone.contains(event.target)) return;
    event.preventDefault();
    kit.openSection('receive', 'receive-file');
    if (entry?.isDirectory) {                     // A page gets no path of it, and a folder cannot be sent like a file.
      el('kit-folder').open = true;
      el('kit-path').focus({preventScroll: true});
      return notice(area, {key: 'openKit.pathNeeded'});
    }
    input.files = files;
    forget();
    await kindOf(files[0]);
    form.requestSubmit();
  });
  el('kit-folder-form').addEventListener('submit', event => {
    event.preventDefault();
    const path = el('kit-path').value.trim().replace(/^(['"])(.*)\1$/, '$2');
    if (path) check({path});
    else el('kit-path').focus();
  });

  // The answer stands above the form, and the buttons are far below it. On a phone nobody saw that anything had happened.
  const turn = run => work(area, run).then(() => {
    const said = el('receive-message');
    if (said.hasChildNodes()) said.scrollIntoView({block: 'nearest', behavior: 'instant'});
  });

  // ---- What is inside ---------------------------------------------------------------
  const refusals = {invalid_pack_signature: 'foreign', incomplete_pack: 'damaged', invalid_kit: 'unknown', unsupported_version: 'unknown', untrusted_version: 'older',
    withdrawn: 'withdrawn', file_unreadable: 'unreadable', storage_failed: 'storage'};
  function refused(error) {
    const key = refusals[error?.code];
    if (!key) throw error;
    forget();
    notice(area, {key: 'openKit.err.' + key, tone: 'bad'});
  }
  function forget() {
    if (given?.upload) act('upload.cancel', {upload: given.upload}).catch(() => {});
    given = found = null;
    el('kit-result').hidden = true;
    el('kit-saved').replaceChildren();
  }
  function check({file, path}) {
    return turn(async () => {
      forget();
      el('receive-result').hidden = true;
      // A travel kit can have servers of its owner behind a password. The file of the project has none.
      const secret = path || kindNow(file) === 'trip' ? el('receive-password').value : '';
      const source = {...(path ? {path} : {upload: await send(file, area)}), ...(secret && {password: secret})};
      given = source;
      notice(area, {key: 'openKit.checking'});
      let report;
      try { report = await task('kit.look', given); } catch (error) { return refused(error); }
      if (given !== source) return;               // Another file was chosen meanwhile.
      if (secret) el('receive-password').value = '';
      // This computer first, then the systems in the order in which people have them.
      const order = item => item.here ? -1 : ['windows', 'macos', 'linux', 'android'].findIndex(name => item.system.startsWith(name));
      found = {...report, files: [...list(report.files)].sort((a, b) => order(a) - order(b))};
      notice(area);
      show();
      el('kit-title').focus({preventScroll: true});
      el('kit-result').scrollIntoView({block: 'nearest', behavior: 'instant'});
    });
  }

  const here = () => list(found.files).find(item => item.here);
  const genuine = () => list(found.files).every(item => item.genuine);
  function facts() {
    const systems = list(found.files).map(item => names[item.system] || item.name);
    const rows = [['version', own(found.relation, {version: found.version})], ['made', moment(found.made)],
      ['servers', found.list === 'expired' ? own('oldServers', {count: found.servers}) : own('freshServers', {count: found.servers, time: moment(found.expires)})],
      ['systems', systems.join(', ') || own('noSystems')]];
    return rows.flatMap(([name, value]) => [node('dt', '', own('fact.' + name)), node('dd', '', value)]);
  }
  function show() {
    const pack = found.kind === 'pack', mine = here(), apps = !found.apps, warnings = [];
    el('kit-title').textContent = own(pack ? 'genuine' : 'whole');
    el('kit-facts').replaceChildren(...facts());
    if (found.apps) warnings.push(own('err.' + found.apps));
    if (found.list) warnings.push(own(found.list === 'expired' ? 'listExpired' : 'listOlder'));
    if (apps && !genuine()) warnings.push(label('receive.risk'));
    el('kit-warnings').replaceChildren(...warnings.map(text => node('div', 'ob-risk', text)));
    el('kit-locked').hidden = pack || Boolean(found.list || given?.password);

    const actions = [];
    if (apps && mine && found.relation === 'newer' && mine.genuine) {
      const updates = pack && globalThis.pwbKitUpdate?.can();
      const go = button('', updates ? update : () => save([mine.name]), 'button primary');
      go.textContent = own(updates ? 'update' : 'saveMine', {version: found.version});
      actions.push(go);
    }
    if (!found.list) {
      const add = button('', addServers, 'button ' + (actions.length ? 'light' : 'primary'));
      add.textContent = own('addServers');
      actions.push(add);
    }
    el('kit-actions').replaceChildren(...actions);

    const rows = list(found.files).map(item => {
      const line = node('label', 'check-label'), box = node('input');
      box.type = 'checkbox';
      box.autocomplete = 'off';
      box.value = item.name;
      box.addEventListener('change', allow);
      // One signature covers the whole file of the project. In a kit each installer has to prove itself.
      line.append(box, node('span', '', [names[item.system] || item.name, size(item.size), item.here ? own('thisComputer') : '',
        pack ? '' : label(item.genuine ? 'receive.genuine' : 'receive.unknown')].filter(Boolean).join(' · ')));
      return line;
    });
    el('kit-files').replaceChildren(...rows);
    el('kit-others').hidden = !apps || !rows.length;
    el('kit-anyway').checked = false;
    el('kit-result').hidden = false;
    allow();
  }
  const chosen = () => [...el('kit-files').querySelectorAll('input:checked')].map(box => box.value);
  const unproved = files => files.some(name => !list(found?.files).find(item => item.name === name)?.genuine);
  function allow() {
    const files = chosen(), odd = unproved(files);
    el('kit-anyway-row').hidden = !odd;
    el('kit-save').disabled = !files.length || odd && !el('kit-anyway').checked;
  }
  el('kit-anyway').addEventListener('change', allow);
  el('kit-save').addEventListener('click', () => save(chosen()));

  // ---- What the person takes -----------------------------------------------------------
  async function take(fields) {
    try {
      // The service forgets a file after a while. The browser still has it.
      try { return await task('kit.take', {...given, ...fields}); } catch (error) {
        if (error?.code !== 'upload_missing' || !input.files[0]) throw error;
        given = {...given, upload: await send(input.files[0], area)};
        return await task('kit.take', {...given, ...fields});
      }
    } catch (error) { refused(error); return null; }
  }
  function save(files) {
    return turn(async () => {
      const kept = await take({files, ...(unproved(files) && {allow_unverified: el('kit-anyway').checked})});
      if (kept) saved(kept);
    });
  }
  function saved(kept) {
    el('kit-saved').replaceChildren(node('p', '', own('saved')), ...list(kept.saved).map(path => {
      const box = node('div', 'ob-copy'), text = node('code', '', path);
      text.dir = 'ltr';
      box.append(text, button('copy', () => copy(area, path), 'button light compact'),
        button('reveal', () => work(area, () => act('handoff.reveal', {path}).catch(error => { throw fault('file_manager_failed', error.code); })), 'button light compact'));
      return box;
    }), node('p', 'hint', own('savedHint')));
  }
  function update() {
    const {version} = found, name = here().name;
    return turn(async () => {
      const kept = await take({files: [name]}), outcome = kept && await globalThis.pwbKitUpdate.run(version);
      if (!kept || outcome === 'ready') return;
      if (outcome === 'by_hand') return notice(area, {key: 'openKit.byHand', values: {version}, tone: 'good'});
      saved(kept);                                // The file is there, so the person can open it.
      notice(area, {key: 'openKit.updateFailed', tone: 'bad'});
    });
  }
  function addServers() {
    return turn(async () => {
      const kept = await take({servers: true});
      if (!kept) return;
      const buttons = [['openKit.connect', () => { kit.goTo('', false, true); el('connect').focus({preventScroll: true}); }]];
      // Out of a kit with a password: the servers of its owner are keys like all others.
      if (kept.added) return notice(area, {key: 'keysReady', values: {count: kept.added}, tone: 'good', buttons, also: kept.reserve ? ['openKit.added', {count: kept.reserve}] : null});
      // They belong to strangers, so the first connection asks as always.
      notice(area, {key: kept.reserve ? 'openKit.added' : 'openKit.nothingNew', values: {count: kept.reserve}, tone: 'good', also: ['openKit.strangers'], buttons});
    });
  }

  return {render() {}, language() { if (found) show(); }, leave: forget};
}
