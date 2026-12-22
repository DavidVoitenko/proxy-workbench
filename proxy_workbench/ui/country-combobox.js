'use strict';

const REGION_PRESETS = {
  top: ['US', 'DE', 'NL', 'GB', 'FR'],
  eu: ['DE', 'NL', 'FR', 'GB', 'PL', 'SE', 'CH', 'IT', 'ES', 'FI', 'AT', 'CZ'],
  na: ['US', 'CA'],
  asia: ['JP', 'SG', 'KR', 'HK', 'IN', 'TW'],
  cis: ['RU', 'KZ', 'BY', 'AM', 'GE', 'UZ']
};

class SmartCountryCombobox {
  constructor(rootElement, targetInputId, badgeCountId) {
    this.root = rootElement;
    this.targetInputId = targetInputId;
    this.targetInput = this.root.querySelector('.country-native-input') || $(targetInputId);
    this.badgeCount = badgeCountId ? $(badgeCountId) : null;
    this.selected = new Set();
    this.isOpen = false;
    this.searchQuery = '';
    SmartCountryCombobox.instances.push(this);

    this.bindElements();
    this.attachEvents();
    this.syncFromInput();
  }

  bindElements() {
    this.comboboxBox = this.root.querySelector('.country-input-box');
    this.chipsList = this.root.querySelector('.country-chips-list');
    this.typeaheadInput = this.root.querySelector('.country-typeahead-input');
    this.clearBtn = this.root.querySelector('.country-clear-btn');
    this.toggleBtn = this.root.querySelector('.country-toggle-btn');
    this.dropdown = this.root.querySelector('.country-dropdown');
    this.searchInput = this.root.querySelector('.country-search-input');
    this.searchClearBtn = this.root.querySelector('.country-search-clear');
    this.countLabel = this.root.querySelector('.country-count-label');
    this.actionClearBtn = this.root.querySelector('.country-action-clear-btn');
    this.listScroll = this.root.querySelector('.country-list-scroll');
    this.doneBtn = this.root.querySelector('.country-done-btn');
  }

  attachEvents() {
    if (this.comboboxBox) {
      this.comboboxBox.onclick = (e) => {
        if (e.target.closest('.country-chip-remove') || e.target.closest('.country-clear-btn')) return;
        if (!this.isOpen) {
          this.open();
        } else {
          if (!e.target.closest('.country-typeahead-input')) {
            this.close();
          }
        }
      };
    }

    if (this.toggleBtn) {
      this.toggleBtn.onclick = (e) => {
        e.stopPropagation();
        this.toggle();
      };
    }

    if (this.clearBtn) {
      this.clearBtn.onclick = (e) => {
        e.stopPropagation();
        this.clear();
        if (this.typeaheadInput) this.typeaheadInput.focus();
      };
    }

    if (this.actionClearBtn) {
      this.actionClearBtn.onclick = (e) => {
        e.stopPropagation();
        this.clear();
      };
    }

    if (this.doneBtn) {
      this.doneBtn.onclick = (e) => {
        e.stopPropagation();
        this.close();
      };
    }

    if (this.typeaheadInput) {
      this.typeaheadInput.oninput = () => {
        const val = this.typeaheadInput.value;
        if (val.includes(',') || val.includes(';') || (val.length === 2 && /^[A-Za-z]{2}$/.test(val) && val.includes(' '))) {
          this.addRawString(val);
          this.typeaheadInput.value = '';
          return;
        }
        this.searchQuery = val.trim();
        if (this.searchInput) {
          this.searchInput.value = this.searchQuery;
          if (this.searchClearBtn) this.searchClearBtn.classList.toggle('hidden', !this.searchQuery);
        }
        this.renderList();
        if (!this.isOpen) this.open();
      };

      this.typeaheadInput.onkeydown = (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          const val = this.typeaheadInput.value.trim();
          if (val) {
            this.handleEnterAdd(val);
            this.typeaheadInput.value = '';
            this.searchQuery = '';
            if (this.searchInput) this.searchInput.value = '';
            this.renderList();
          }
        } else if (e.key === 'Backspace' && !this.typeaheadInput.value && this.selected.size > 0) {
          const lastCode = [...this.selected].pop();
          if (lastCode) this.removeCode(lastCode);
        } else if (e.key === 'Escape') {
          this.close();
        } else if (e.key === 'ArrowDown') {
          e.preventDefault();
          if (!this.isOpen) this.open();
          if (this.searchInput) this.searchInput.focus();
        }
      };

      this.typeaheadInput.onpaste = (e) => {
        const text = (e.clipboardData || window.clipboardData).getData('text');
        if (text && (text.includes(',') || text.includes(' ') || text.length === 2)) {
          e.preventDefault();
          this.addRawString(text);
          this.typeaheadInput.value = '';
        }
      };
    }

    if (this.searchInput) {
      this.searchInput.oninput = () => {
        this.searchQuery = this.searchInput.value.trim();
        if (this.searchClearBtn) this.searchClearBtn.classList.toggle('hidden', !this.searchQuery);
        this.renderList();
      };

      this.searchInput.onkeydown = (e) => {
        if (e.key === 'Escape') {
          this.close();
        } else if (e.key === 'Enter') {
          e.preventDefault();
          const q = this.searchQuery.toLowerCase();
          const match = COUNTRIES_LIST.find(c =>
            c.code.toLowerCase() === q ||
            c.nameRu.toLowerCase() === q ||
            c.nameEn.toLowerCase() === q ||
            c.nameRu.toLowerCase().startsWith(q) ||
            c.nameEn.toLowerCase().startsWith(q)
          );
          if (match) {
            this.toggleCode(match.code);
            this.searchInput.value = '';
            this.searchQuery = '';
            if (this.searchClearBtn) this.searchClearBtn.classList.add('hidden');
            this.renderList();
          }
        }
      };
    }

    if (this.searchClearBtn) {
      this.searchClearBtn.onclick = () => {
        if (this.searchInput) {
          this.searchInput.value = '';
          this.searchInput.focus();
        }
        this.searchQuery = '';
        this.searchClearBtn.classList.add('hidden');
        this.renderList();
      };
    }

    this.root.querySelectorAll('.region-chip').forEach(btn => {
      btn.onclick = (e) => {
        e.stopPropagation();
        this.toggleRegion(btn.dataset.reg);
      };
    });

    document.addEventListener('click', (e) => {
      if (!this.root.contains(e.target)) {
        this.close();
      }
    });

    this.root.addEventListener('focusout', event => {
      if (event.relatedTarget && !this.root.contains(event.relatedTarget)) this.close();
    });
    this.root.addEventListener('keydown', event => {
      if (event.key === 'Escape' && this.isOpen) this.close();
    });

    if (this.targetInput) {
      this.targetInput.addEventListener('change', () => this.syncFromInput());
      this.targetInput.addEventListener('input', () => this.syncFromInput());
    }
  }

  handleEnterAdd(query) {
    const q = query.toUpperCase();
    if (/^[A-Z]{2}$/.test(q)) {
      this.addCode(q);
      return;
    }
    const match = COUNTRIES_LIST.find(c =>
      c.code === q ||
      c.nameRu.toLowerCase().includes(query.toLowerCase()) ||
      c.nameEn.toLowerCase().includes(query.toLowerCase())
    );
    if (match) {
      this.addCode(match.code);
    }
  }

  addRawString(str) {
    const tokens = str.split(/[,;\s]+/).map(s => s.trim().toUpperCase()).filter(Boolean);
    tokens.forEach(tok => {
      if (/^[A-Z]{2}$/.test(tok)) {
        this.selected.add(tok);
      } else {
        const match = COUNTRIES_LIST.find(c =>
          c.nameRu.toLowerCase() === tok.toLowerCase() ||
          c.nameEn.toLowerCase() === tok.toLowerCase()
        );
        if (match) this.selected.add(match.code);
      }
    });
    this.update();
  }

  toggleRegion(regionKey) {
    const codes = REGION_PRESETS[regionKey];
    if (!codes) return;
    const allSelected = codes.every(c => this.selected.has(c));
    if (allSelected) {
      codes.forEach(c => this.selected.delete(c));
    } else {
      codes.forEach(c => this.selected.add(c));
    }
    this.update();
  }

  addCode(code) {
    const c = code.toUpperCase();
    if (/^[A-Z]{2}$/.test(c)) {
      this.selected.add(c);
      this.update();
    }
  }

  removeCode(code) {
    const c = code.toUpperCase();
    this.selected.delete(c);
    this.update();
  }

  toggleCode(code) {
    const c = code.toUpperCase();
    if (this.selected.has(c)) {
      this.selected.delete(c);
    } else {
      this.selected.add(c);
    }
    this.update();
  }

  clear() {
    this.selected.clear();
    this.searchQuery = '';
    if (this.searchInput) this.searchInput.value = '';
    if (this.searchClearBtn) this.searchClearBtn.classList.add('hidden');
    this.update();
  }

  open() {
    if (this.isOpen) return;
    SmartCountryCombobox.instances.forEach(inst => { if (inst !== this) inst.close(); });
    this.isOpen = true;
    if (this.dropdown) this.dropdown.classList.remove('hidden');
    this.comboboxBox?.classList.add('focused');
    this.typeaheadInput?.setAttribute('aria-expanded', 'true');
    this.toggleBtn?.setAttribute('aria-expanded', 'true');
    this.renderList();
  }

  close() {
    if (!this.isOpen) return;
    this.isOpen = false;
    const restore = this.dropdown?.contains(document.activeElement);
    if (this.dropdown) this.dropdown.classList.add('hidden');
    this.comboboxBox?.classList.remove('focused');
    this.typeaheadInput?.setAttribute('aria-expanded', 'false');
    this.toggleBtn?.setAttribute('aria-expanded', 'false');
    if (restore) this.typeaheadInput?.focus();
  }

  toggle() {
    if (this.isOpen) this.close();
    else {
      this.open();
      this.searchInput?.focus();
    }
  }

  update(triggerEvent = true) {
    const arrayCodes = [...this.selected];
    const valString = arrayCodes.join(', ');

    if (!this.targetInput) this.targetInput = this.root.querySelector('.country-native-input') || $(this.targetInputId);
    if (this.targetInput && this.targetInput.value !== valString) {
      this.targetInput.value = valString;
      if (triggerEvent) {
        this.targetInput.dispatchEvent(new Event('input', {bubbles: true}));
        this.targetInput.dispatchEvent(new Event('change', {bubbles: true}));
      }
    }

    this.renderChips();
    this.renderList();
    this.updateStats();

    SmartCountryCombobox.instances.forEach(inst => {
      if (inst !== this && inst.targetInput && this.targetInput && inst.targetInput.value === this.targetInput.value) {
        inst.syncFromInput(false);
      }
    });
  }

  syncFromInput(render = true) {
    if (!this.targetInput) this.targetInput = this.root.querySelector('.country-native-input') || $(this.targetInputId);
    const val = (this.targetInput ? this.targetInput.value : '') || '';
    const codes = val.split(/[,;\s]+/).map(s => s.trim().toUpperCase()).filter(s => /^[A-Z]{2}$/.test(s));
    this.selected = new Set(codes);
    if (render) {
      this.renderChips();
      this.renderList();
      this.updateStats();
    }
  }

  renderChips() {
    if (!this.chipsList) return;
    this.chipsList.replaceChildren();
    this.selected.forEach(code => {
      const chip = document.createElement('span');
      chip.className = 'country-chip';
      chip.dataset.code = code;
      const flag = getCountryFlag(code);
      const name = getCountryName(code);
      chip.title = `${flag} ${name} (${code})`;
      chip.innerHTML = `
        <span class="chip-flag">${flag}</span>
        <span class="chip-code">${code}</span>
        <button type="button" class="country-chip-remove" aria-label="Remove ${code}">×</button>
      `;
      chip.querySelector('.country-chip-remove').onclick = (e) => {
        e.stopPropagation();
        this.removeCode(code);
      };
      this.chipsList.appendChild(chip);
    });

    const hasItems = this.selected.size > 0;
    if (this.clearBtn) this.clearBtn.classList.toggle('hidden', !hasItems);
    if (this.typeaheadInput) {
      this.typeaheadInput.placeholder = hasItems ? t('geo.typeMore') : t(this.typeaheadInput.dataset.i18nPlaceholder || 'geo.inputPlaceholder');
    }
  }

  updateStats() {
    const count = this.selected.size;
    const text = t('geo.selectedCount', {count});
    if (this.countLabel) this.countLabel.textContent = text;
    if (this.badgeCount) {
      this.badgeCount.textContent = count > 0 ? `${count}` : '';
      this.badgeCount.classList.toggle('hidden', count === 0);
    }
    this.root.querySelectorAll('.region-chip').forEach(btn => {
      const regCodes = REGION_PRESETS[btn.dataset.reg];
      if (regCodes) {
        const active = regCodes.length > 0 && regCodes.every(c => this.selected.has(c));
        btn.classList.toggle('active', active);
      }
    });
    if (this.targetInput) {
      document.querySelectorAll(`.country-quick-chips[data-for-country="${this.targetInput.id}"] .region-chip-btn`).forEach(btn => {
        const regCodes = REGION_PRESETS[btn.dataset.region];
        if (regCodes) {
          const active = regCodes.length > 0 && regCodes.every(c => this.selected.has(c));
          btn.classList.toggle('active', active);
        }
      });
    }
  }

  renderList() {
    if (!this.listScroll) return;
    const focused = this.listScroll.contains(document.activeElement)
      ? [...this.listScroll.querySelectorAll('.country-item')].indexOf(document.activeElement) : -1;
    this.listScroll.setAttribute('role', 'listbox');
    this.listScroll.setAttribute('aria-multiselectable', 'true');
    this.listScroll.setAttribute('aria-label', t('geo.selectTitle'));
    this.listScroll.replaceChildren();

    const q = this.searchQuery.toLowerCase();
    let filtered = COUNTRIES_LIST;
    if (q) {
      filtered = COUNTRIES_LIST.filter(c =>
        c.code.toLowerCase().includes(q) ||
        c.nameRu.toLowerCase().includes(q) ||
        c.nameEn.toLowerCase().includes(q)
      );
    }

    if (filtered.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'country-list-empty';
      empty.textContent = t('geo.searchEmpty');
      this.listScroll.appendChild(empty);
      return;
    }

    if (!q) {
      const popular = filtered.filter(c => c.popular);
      const all = filtered;

      const popGroupTitle = document.createElement('div');
      popGroupTitle.className = 'country-group-title';
      popGroupTitle.textContent = t('geo.popularGroup');
      this.listScroll.appendChild(popGroupTitle);

      popular.forEach(c => this.listScroll.appendChild(this.createCountryRow(c)));

      const allGroupTitle = document.createElement('div');
      allGroupTitle.className = 'country-group-title';
      allGroupTitle.textContent = t('geo.allGroup');
      this.listScroll.appendChild(allGroupTitle);

      all.forEach(c => this.listScroll.appendChild(this.createCountryRow(c)));
    } else {
      filtered.forEach(c => this.listScroll.appendChild(this.createCountryRow(c)));
    }
    // Keep a single tab stop in the multiselect, even with hundreds of options.
    const options = this.listScroll.querySelectorAll('.country-item');
    const active = options[focused] || this.listScroll.querySelector('[aria-selected="true"]') || options[0];
    if (active) {
      active.tabIndex = 0;
      if (focused >= 0) active.focus({preventScroll:true});
    }
  }

  createCountryRow(c) {
    const row = countryOption(c, this.selected.has(c.code));
    row.onclick = (e) => {
      e.stopPropagation();
      this.toggleCode(c.code);
    };
    row.onkeydown = (e) => {
      if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) {
        e.preventDefault();
        const options = [...this.listScroll.querySelectorAll('.country-item')];
        const index = options.indexOf(row);
        const next = e.key === 'Home' ? options[0] : e.key === 'End' ? options.at(-1)
          : options[index + (e.key === 'ArrowDown' ? 1 : -1)];
        if (next) {
          row.tabIndex = -1;
          next.tabIndex = 0;
          next.focus();
        }
        return;
      }
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        e.stopPropagation();
        this.toggleCode(c.code);
      }
    };

    return row;
  }
}
SmartCountryCombobox.instances = [];
