'use strict';

function isTargetMatchingPreset(targetNode, preset) {
  if (!targetNode || !preset) return false;
  const nameInput = targetNode.querySelector('[data-field="name"]');
  const urlInput = targetNode.querySelector('[data-field="url"]');
  const name = nameInput ? nameInput.value.trim().toLowerCase() : '';
  const url = urlInput ? urlInput.value.trim().toLowerCase() : '';
  const presetName = preset.name.toLowerCase();
  const cleanPresetUrl = preset.url.replace(/^https?:\/\//i, '').toLowerCase();

  if (name && (name === presetName || name.includes(presetName) || presetName.includes(name))) return true;
  if (url && (url === cleanPresetUrl || url === preset.url.toLowerCase())) return true;
  if (targetNode.dataset.presetName && targetNode.dataset.presetName.toLowerCase() === presetName) return true;
  return false;
}

function findTargetNodeForPreset(preset) {
  const container = $('targets');
  if (!container) return null;
  for (const child of container.children) {
    if (isTargetMatchingPreset(child, preset)) {
      return child;
    }
  }
  return null;
}

function syncQuickServiceChips() {
  const chipsContainer = $('quick-services-chips');
  if (!chipsContainer) return;

  TARGET_PRESETS.forEach(preset => {
    const btn = chipsContainer.querySelector(`[data-preset-name="${preset.name}"]`);
    if (!btn) return;
    const existingNode = findTargetNodeForPreset(preset);
    const isActive = Boolean(existingNode);
    btn.classList.toggle('active', isActive);
    btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
    const iconSpan = btn.querySelector('.service-chip-icon');
    if (iconSpan) {
      iconSpan.innerHTML = typeof pwIcon === 'function' ? pwIcon(isActive ? 'check' : 'plus', 12) : (isActive ? '✓' : '+');
    }
  });
}

function togglePresetTarget(preset) {
  const existingNode = findTargetNodeForPreset(preset);
  if (existingNode) {
    const container = $('targets');
    if (container && container.children.length <= 1) {
      toast(t('error.needTarget') || (lang === 'ru' ? 'Нужен хотя бы один сервис' : 'At least one service is required'), true);
      return;
    }
    existingNode.classList.add('removing');
    setTimeout(() => {
      if (existingNode.parentNode) existingNode.remove();
      syncQuickServiceChips();
      toast(lang === 'ru' ? `Отключен сервис: ${preset.name}` : `Disabled service: ${preset.name}`);
    }, 150);
  } else {
    addTarget({...preset, headers:{}, method:'GET'});
    syncQuickServiceChips();
    toast(lang === 'ru' ? `Включен сервис: ${preset.name}` : `Enabled service: ${preset.name}`);
  }
}

function fillTargetPresetSelect(select) {
  select.querySelectorAll('option[data-service]').forEach(node => node.remove());
  TARGET_PRESETS.forEach((preset, index) => {
    const option = document.createElement('option');
    option.value = String(index);
    option.dataset.service = '';
    option.textContent = preset.name;
    select.appendChild(option);
  });
  select.onchange = () => {
    const preset = TARGET_PRESETS[Number(select.value)];
    select.value = '';
    if (!preset) return;
    togglePresetTarget(preset);
  };
}

function fillTargetPresetChips(chipsContainer) {
  const TARGET_ICONS = {
    'Google': 'search',
    'YouTube': 'play',
    'Telegram': 'send',
    'Discord': 'chat',
    'Instagram': 'camera',
    'OpenAI API': 'cpu',
    'GitHub': 'gitBranch',
    'Wikipedia': 'book',
    'Cloudflare': 'cloud'
  };

  chipsContainer.replaceChildren();
  TARGET_PRESETS.forEach(preset => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'quick-service-chip';
    btn.dataset.presetName = preset.name;
    const iconName = TARGET_ICONS[preset.name] || 'globe';
    const plusSvg = typeof pwIcon === 'function' ? pwIcon('plus', 12) : '+';
    const svcSign = typeof pwbServiceSign === 'object' && (pwbServiceSign.id(preset.url) || pwbServiceSign.id(preset.name))
      ? pwbServiceSign.html(preset.url || preset.name, preset.name, 'xs')
      : (typeof pwIcon === 'function' ? pwIcon(iconName, 13) : '');
    btn.innerHTML = `<span class="service-chip-icon">${plusSvg}</span> <span class="service-chip-emoji">${svcSign}</span> <span class="service-chip-name">${esc(preset.name)}</span>`;
    btn.onclick = (e) => {
      e.preventDefault();
      togglePresetTarget(preset);
    };
    chipsContainer.appendChild(btn);
  });
  syncQuickServiceChips();
}

function syncPresetChipsForInput(input, container) {
  if (!input || !container) return;
  const currentVal = String(input.value).trim();
  container.querySelectorAll('.preset-chip').forEach(chip => {
    const chipVal = String(chip.dataset.val).trim();
    chip.classList.toggle('active', chipVal === currentVal);
  });
}

function syncAllPresetChips() {
  document.querySelectorAll('.field-preset-chips[data-for]').forEach(container => {
    const input = $(container.dataset.for);
    if (input) syncPresetChipsForInput(input, container);
  });
}

const presets = {
  quick: {attempts:1, timeout:5, connect_timeout:2, workers:256, prefilter:1024, fail_fast:true},
  balanced: {attempts:3, timeout:8, connect_timeout:4, workers:128, prefilter:512, fail_fast:true},
  thorough: {attempts:5, timeout:12, connect_timeout:6, prefilter:256, workers:128, fail_fast:true}
};
