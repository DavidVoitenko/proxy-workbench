  function macAppCheck(status, active) {
    const core = status.core;
    const label = key => uiLabel('appRules.' + key);
    const result = hint('');
    result.setAttribute('role', 'status');
    const run = button(label('macCheck'), async () => {
      if (!active() || run.disabled || !confirm(label('macAsk'))) return;
      run.disabled = true;
      result.textContent = uiLabel('personal.working');
      try {
        const reply = await api('/api/personal/vpn-preview', {
          action:'check-mac-apps', confirm:true, platform:core.platform, version:core.version,
          cpu:core.cpu ?? null, delivery_revision:status.delivery?.revision ?? null
        }, {timeoutMs:90000});
        if (!active()) return;
        if (reply.version !== core.version || typeof reply.process_name !== 'boolean' || reply.launcher !== true)
          throw new Error();
        result.textContent = core.version + ' · ' + label(reply.process_name ? 'macPass' : 'macMissing');
      } catch {
        if (active()) result.textContent = label('macUnknown');
      } finally {
        if (active()) run.disabled = false;
      }
    });
    return node('div', '', hint(label('macScope')), run, result);
  }

  function appEditor(changed, save) {
    const presets = [
      [uiLabel('appRules.games'), ['steam.exe', 'cs2.exe', 'dota2.exe', 'Discord.exe']],
      [uiLabel('appRules.browsers'), ['firefox.exe', 'chrome.exe', 'msedge.exe']],
      [uiLabel('appRules.calls'), ['Telegram.exe', 'Zoom.exe', 'ms-teams.exe']],
      [uiLabel('appRules.linux'), ['firefox', 'chromium', 'brave']],
      [uiLabel('appRules.macGames'), ['steam_osx', 'Discord']],
      [uiLabel('appRules.torrentsWindows'), ['qbittorrent.exe', 'transmission-qt.exe']],
      [uiLabel('appRules.torrentsMac'), ['qbittorrent', 'Transmission']],
      [uiLabel('appRules.torrentsLinux'), ['qbittorrent', 'transmission-gtk', 'transmission-qt', 'transmission-daemon']]
    ];
    const preset = node('select'), route = node('select');
    preset.autocomplete = route.autocomplete = 'off';
    preset.append(new Option(uiLabel('appRules.choose'), ''));
    presets.forEach(([label], i) => preset.append(new Option(label, String(i))));
    const targets = [uiLabel('appRules.exit'), uiLabel('appRules.direct'), uiLabel('appRules.block')];
    route.append(new Option(uiLabel('appRules.choose'), ''));
    targets.forEach((text, i) => route.append(new Option(text, String(i))));
    const fields = targets.map(() => {
      const field = node('textarea');
      Object.assign(field, {rows:3, spellcheck:false, autocomplete:'off'});
      field.addEventListener('input', () => {
        showPreset();
        changed();
      });
      return field;
    });
    fields[0].placeholder = 'firefox\nexample-client';
    const active = () => fields.some(field => field.value !== '');
    const readNames = field => field.value.split(/\r?\n/).filter(Boolean);
    function plan() {
      // A textarea maxlength can silently drop a pasted 65th name or cut one in half.
      if (fields.some(field => field.value.length > 64 * (128 + 1))) return null;
      const [apps, direct_apps, blocked_apps] = fields.map(readNames);
      const names = [...apps, ...direct_apps, ...blocked_apps];
      if (names.length > 64 || new Set(names.map(x => x.toLowerCase())).size !== names.length ||
          names.some(x => !/^[A-Za-z0-9][A-Za-z0-9_.+ -]{0,127}$/.test(x) || /[ .]$/.test(x))) return null;
      return {apps, direct_apps, blocked_apps};
    }
    const sample = hint(''), preview = node('div');
    preview.id = 'vpn-app-preview';
    preview.setAttribute('role', 'status');
    const add = button(uiLabel('appRules.add'), () => {
      if (preset.value === '' || route.value === '') return;
      const field = fields[Number(route.value)], previous = field.value;
      field.value = [...readNames(field), ...presets[Number(preset.value)][1]].join('\n');
      if (!plan()) {
        field.value = previous;
        sample.textContent = uiLabel('appRules.invalid');
        return;
      }
      preset.value = route.value = '';
      showPreset();
      changed();
    });
    function showPreset() {
      sample.textContent = preset.value === '' ? '' : presets[Number(preset.value)][1].join(', ');
      add.disabled = preset.value === '' || route.value === '';
    }
    preset.addEventListener('change', showPreset);
    route.addEventListener('change', showPreset);
    showPreset();
    function update(exit, compatible, trusted) {
      const data = plan();
      save.disabled = !trusted || !compatible || !exit || !data?.apps.length;
      preview.replaceChildren();
      if (!active()) return;
      if (!data) {
        preview.append(hint(uiLabel('appRules.invalid')));
        return;
      }
      preview.append(node('strong', '', uiLabel('appRules.preview')));
      const names = [data.apps, data.direct_apps, data.blocked_apps];
      targets.forEach((text, i) => {
        const label = i === 0 && exit ? text + ' · ' + candidateLabel(exit) : text;
        preview.append(node('strong', '', label), hint(names[i].join(', ') || '—'));
      });
      preview.append(hint(uiLabel('appRules.defaultBlock')));
      if (data.direct_apps.length) preview.append(node('strong', '', uiLabel('appRules.exposure')));
      if (!compatible || !exit || !data.apps.length) preview.append(hint(uiLabel('appRules.requirements')));
      else if (!trusted) preview.append(hint(uiLabel('appRules.trust')));
    }
    const panel = node('details', 'advanced-accordion',
      node('summary', '', title('appList')), hint(uiLabel('appRules.requirements')),
      hint(uiLabel('appRules.scope')), hint(uiLabel('appRules.defaultBlock')),
      node('label', '', uiLabel('appRules.preset'), preset), sample,
      node('label', '', uiLabel('appRules.target'), route), add,
      hint(uiLabel('appRules.names')), node('strong', '', targets[0]),
      node('label', '', title('appList'), fields[0]),
      node('label', '', targets[1], fields[1]), node('label', '', targets[2], fields[2]), preview, save);
    return {panel, active, plan, update};
  }
  const evidence = key => uiLabel('evidence.' + key);
  async function read(input, maximum) {
    const selected = input.files[0];
    if (!selected) return null;
    if (selected.size === 0 || selected.size > maximum) throw new RangeError();
    const data = new Uint8Array(await selected.arrayBuffer());
    let raw = '';
    for (let i=0; i<data.length; i+=8192) raw += String.fromCharCode(...data.subarray(i,i+8192));
    return btoa(raw);
  }
