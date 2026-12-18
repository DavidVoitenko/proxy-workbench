'use strict';

function renderDesktop(view) {
  deskState.view = view;
  const badge = $('desk-badge');
  if (badge) {
    badge.className = 'badge ' + (view.available ? (view.instance ? 'pass' : 'subtle') : 'fail');
    badge.textContent = view.available ? t('desk.state.on') : t('desk.state.off');
  }
  const select = $('desk-autostart');
  const note = $('desk-autostart-note');
  const auto = view.autostart || null;
  if (select) {
    select.innerHTML = '';
    if (!auto || !auto.supported) {
      select.add(new Option(t('desk.autostartUnavailable'), ''));
      select.disabled = true;
    } else {
      select.add(new Option(t('desk.autostartOn'), 'on'));
      select.add(new Option(t('desk.autostartOff'), 'off'));
      select.value = auto.enabled ? 'on' : 'off';
      select.disabled = false;
    }
  }
  if (note) {
    note.textContent = auto
      ? [serverText(auto.reason || ''), auto.path ? auto.path : ''].filter(Boolean).join(' · ')
      : t('desk.autostartUnavailable');
  }
  const state = $('desk-state');
  if (state) {
    const rows = [];
    rows.push([t('desk.instance'), view.instance
      ? `${t('desk.pid')} ${fmt(view.instance.pid)} · ${view.instance.url || ''}`
      : t('desk.instanceNone')]);
    if (!['linux', 'win32'].includes(view.instance?.platform)) {
      rows.push([t('desk.tray'), view.instance && view.instance.tray_pid
        ? t('desk.trayOn', {pid: fmt(view.instance.tray_pid)})
        : t('desk.trayOff')]);
    }
    rows.push([t('desk.version'), (view.instance && view.instance.version) || t('desk.versionUnknown')]);
    if (view.layout) {
      rows.push([t('desk.data'), view.layout.data]);
      rows.push([t('desk.logs'), view.layout.logs]);
      rows.push([t('desk.mode'), serverText(view.layout.reason || view.layout.mode)]);
    }
    if (view.layout_matches_interface === false) {
      rows.push([t('desk.folderMismatch'), t('desk.folderMismatchNote')]);
    }
    if (view.power) {
      rows.push([t('desk.power'), view.power.battery_supported
        ? `${view.power.on_battery ? t('desk.onBattery') : t('desk.onMains')}${
            view.power.battery_percent === null || view.power.battery_percent === undefined
              ? '' : ' ' + fmt(view.power.battery_percent) + '%'}`
        : t('desk.powerUnknown')]);
    }
    if (view.network) rows.push([t('desk.network'), view.network.join(', ') || t('desk.networkNone')]);
    state.innerHTML = rows.map(([label, value]) => `
      <div class="diag-health-row">
        <span class="badge subtle">${esc(label)}</span>
        <div class="mono">${esc(value)}</div>
      </div>`).join('');
  }
  const journal = $('desk-journal');
  if (journal) {
    const rows = view.journal || [];
    journal.innerHTML = rows.length ? rows.slice().reverse().map(item => `
      <div class="job-event">
        <span class="text-muted">${esc(humanWhen(item.at))}</span>
        <span class="mono">${esc(item.event || '')}</span>
        <span class="text-muted">${esc(Object.keys(item)
          .filter(key => !['at', 'event', 'schema', 'control', 'token'].includes(key))
          .map(key => `${key}=${item[key]}`).join(' '))}</span>
      </div>`).join('') : `<p class="hint">${esc(t('desk.journalEmpty'))}</p>`;
  }
}

async function loadDesktop() {
  try {
    renderDesktop(await api('/api/desktop'));
  } catch (error) {
    console.error(error);
  }
}

const applyDesktopAutostart = async () => {
  const button = $('desk-autostart-apply');
  const wanted = (($('desk-autostart') || {}).value || '') === 'on';
  button.disabled = true;
  try {
    const result = await api('/api/desktop/action', {action: wanted ? 'autostart-on' : 'autostart-off'});
    toast(serverText((result.autostart || {}).reason || t('desk.autostartDone')));
    await loadDesktop();
  } catch (error) {
    toast(serverText(error.message), true);
  } finally {
    button.disabled = false;
  }
};
