(() => {
  'use strict';
  const gallery = document.getElementById('profile-gallery');
  if (!gallery || document.getElementById('asset-review')) return;
  const text = (key, values) => uiLabel('assetReview.' + key, values);
  const root = node('section', 'card');
  root.id = 'asset-review';
  gallery.after(root);
  let revision = 0, expiry, abandon;

  function node(tag, name = '', ...items) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...items);
    return element;
  }
  function button(label, action) {
    const item = node('button', 'button light', label);
    item.type = 'button';
    item.addEventListener('click', action);
    return item;
  }
  function input(type) {
    const item = node('input');
    item.type = type;
    item.autocomplete = 'off';
    item.spellcheck = false;
    return item;
  }
  const hint = value => node('p', 'hint', value);
  const field = (key, item) => node('label', '', node('span', '', text(key)), item);
  const header = control => node('div', 'card-title', node('h2', '', text('title')), control);
  function close() {
    ++revision;
    clearTimeout(expiry);
    abandon?.();
    abandon = undefined;
    const controls = node('div', 'button-row', button(text('prepareOpen'), openPreparation),
      button(text('open'), open), button(text('geoOpen'), openGeo),
      button(text('setOpen'), () => openMirrors('set')), button(text('coreOpen'), () => openMirrors('core')));
    controls.style.flexWrap = 'wrap';
    root.replaceChildren(header(controls));
  }

  function digest(label, hex) {
    const code = node('code');
    for (const part of hex.match(/.{16}/g)) code.append(part, node('wbr'));
    return node('p', 'hint', label, ' · SHA-256 · ', code);
  }
  function report(data) {
    const output = node('div', '', digest(text('publisher'), data.publisher),
      digest('catalog.json', data.catalog_sha256));
    for (const [kind, pin] of Object.entries(data.assets)) {
      const row = data.preview[kind];
      const summary = kind === 'geoip' ? text('geoRanges', row) : kind === 'profile' ? text(row.entry_class) :
        text(kind, kind === 'profile_bundle' ? {count:row.length} : row);
      output.append(node('p', '', node('strong', '', kind === 'geoip' ? 'GeoIP' : kind + '.json'), ' · ', summary),
        digest(text('bytes', pin), pin.sha256));
    }
    return output;
  }

  const errors = {
    invalid_public_key:'badKey', invalid_version:'badVersion', invalid_digest:'badPin',
    invalid_files:'badFiles', release_too_large:'limit', invalid_catalog_signature:'badSignature',
    version_mismatch:'mismatch', catalog_mismatch:'mismatch', catalog_not_yet_valid:'lifetime',
    catalog_expired:'lifetime', invalid_asset:'damaged', asset_mismatch:'damaged',
    invalid_catalog:'damaged', invalid_catalog_lifetime:'damaged',
    profile_database_unavailable:'busy', profile_conflict:'conflict', profile_rejected:'rejected',
    install_plan_mismatch:'stale', changed_file:'stale', profile_unavailable:'stale',
  };
  function fail(code) { throw Object.assign(new Error(), {code}); }
  async function encode(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes.length !== file.size) fail('invalid_files');
    let raw = '';
    for (let i=0; i<bytes.length; i+=8192) raw += String.fromCharCode(...bytes.subarray(i,i+8192));
    return btoa(raw);
  }
  function validate(files) {
    if (files.length < 3 || files.length > 8) fail('invalid_files');
    const names = new Set(), folder = files[0].webkitRelativePath.split('/')[0];
    for (const file of files) {
      if (!folder || file.webkitRelativePath !== folder + '/' + file.name || names.has(file.name) ||
          !/^(?:catalog\.sig|(?:catalog|geodata|filter|profile|profile_bundle|source_bundle|check_bundle)\.json)$/.test(file.name) ||
          !file.size) fail('invalid_files');
      names.add(file.name);
    }
    if (!names.has('catalog.json') || !names.has('catalog.sig')) fail('invalid_files');
    if (files.reduce((sum, file) => sum + file.size, 0) > 23 * 1024 * 1024) fail('release_too_large');
  }

  function setSummary(output, data, restore) {
    const version = release => release ? 'v' + release.version : text('setNone');
    output.append(hint(text('setBefore', {bundles:version(data.bundles), filter:version(data.filter)})));
    if (restore) output.append(hint(text('setFloor', {highest:data.highest_version})));
    if (data.resume) output.append(hint(text('setResume')));
    if (data.geoip_current) output.append(hint(text('setGeoCurrent')));
    if (data.metadata_only) output.append(hint(text('geoRepair')));
    if (data.reused !== undefined) output.append(hint(text('setReused', data)));
    output.append(report(data));
    if (restore) output.append(digest(text('geoCurrent'), data.current_sha256));
    if (data.previous_sha256) output.append(digest(text('geoPrevious'), data.previous_sha256));
    if (data.set_sha256) {
      output.append(digest('set_sha256', data.set_sha256), hint(text(data.resume ? 'setKeep' : 'setSave')));
    }
  }

  function preparationReport(output, data) {
    const {desktop, assets, core, data_set:items, parallel} = data.plan;
    const verified = data.verified;
    function line(value) {
      const row = hint(value);
      row.style.overflowWrap = 'anywhere';
      output.append(row);
    }
    function release(plan, title, file, key) {
      output.append(node('strong', '', title + ' · ' + text('prepareVersion', plan)),
        digest(text('publisher'), key), digest(file, plan.catalog_sha256));
      plan.mirrors.forEach((source, index) => line((index + 1) + '. ' + source));
    }
    if (!verified) {
      output.append(digest('download_sha256', data.download_sha256));
      line(text(parallel ? 'prepareParallel' : 'prepareSerial'));
    }
    if (assets) {
      release(assets, 'asset-mirrors.json', 'catalog.json', assets.publisher);
      if (!verified) line(text('prepareAllFiles'));
      if (data.asset_progress) {
        const {saved, remaining} = data.asset_progress;
        line(text('prepareSaved', {files:saved.join(' · ') || text('setNone')}));
        line(text('prepareRemaining', {files:remaining.join(' · ') || text('setNone')}));
      }
      if (items) {
        line(items.join(' · '));
        if (verified) for (const kind of items) {
          const pin = verified.data_set.assets[kind];
          output.append(digest(kind + ' · ' + text('bytes', pin), pin.sha256));
        }
      }
      if (core) {
        line('Mihomo · ' + core.version + ' · ' + core.target);
        output.append(digest(core.archive + ' · ' + text('bytes', {size:core.archive_size}), core.archive_sha256),
          digest((core.member || 'Mihomo') + ' · ' + text('bytes', core), core.sha256));
      }
      if (verified) {
        const expiry = (verified.data_set || verified.core).expires_at;
        line(text('prepareExpiry', {expiry:new Date(expiry * 1000).toISOString()}));
      }
    }
    if (desktop) {
      release(desktop, text('prepareDesktop'), 'updates.json', desktop.key_id);
      line(desktop.artifact);
      if (verified) output.append(digest(text('bytes', verified.desktop), verified.desktop.sha256));
    }
  }

  async function openPreparation() {
    const opening = ++revision;
    const status = hint(uiLabel('personal.working')), output = node('div');
    status.setAttribute('role', 'status');
    root.replaceChildren(header(button(uiLabel('personal.close'), close)),
      node('h3', '', text('prepareOpen')), hint(text('prepareScope')), status);
    const call = payload => api('/api/asset-review', payload, {timeoutMs:480000});
    let options;
    try {
      options = await call({action:'prepare-options'});
      if (!options?.ok || options.code !== 'preparation_options') fail();
    } catch {
      if (revision === opening) status.textContent = text('prepareFailed');
      return;
    }
    if (revision !== opening) return;
    const inputs = {};
    function choice(key, label) {
      const box = inputs[key] = input('checkbox');
      box.addEventListener('change', reset);
      status.before(node('div', '', node('label', 'check-label', box, text(label))));
    }
    if (options.desktop) choice('desktop', 'prepareDesktop');
    else status.before(hint(text('prepareNoDesktop')));
    if (options.core) choice('core', 'prepareCore');
    else status.before(hint(text('prepareNoCore')));
    choice('data_set', 'prepareSet');
    choice('with_filter', 'prepareFilter');
    if (options.desktop) choice('parallel', 'prepareParallel');
    const review = button(text('preparePlan'), () => run('plan'));
    const cache = button(text('prepareCache'), () => run('cache'));
    status.before(node('div', 'button-row', review, cache));
    root.append(output);
    reset();

    function controls(busy) {
      const assets = inputs.data_set.checked || inputs.core?.checked;
      const desktop = inputs.desktop?.checked;
      for (const box of Object.values(inputs)) box.disabled = busy;
      if (!inputs.data_set.checked) {
        inputs.with_filter.checked = false;
        inputs.with_filter.disabled = true;
      }
      if (inputs.parallel && !(desktop && assets)) {
        inputs.parallel.checked = false;
        inputs.parallel.disabled = true;
      }
      review.disabled = cache.disabled = busy || !(desktop || assets);
    }

    function reset() {
      ++revision;
      clearTimeout(expiry);
      abandon?.();
      abandon = undefined;
      status.textContent = '';
      output.replaceChildren();
      controls(false);
    }

    async function run(operation, approved) {
      const request = ++revision;
      clearTimeout(expiry);
      controls(true);
      status.textContent = uiLabel('personal.working');
      output.replaceChildren();
      const payload = {action:'prepare-' + operation};
      if (approved) {
        Object.assign(payload, {ticket:approved.ticket, download_sha256:approved.download_sha256, confirm:true});
        const stop = button(text('prepareStop'), async () => {
          stop.disabled = true;
          status.textContent = text('prepareStopping');
          try {
            if (!(await call({action:'prepare-cancel', ticket:approved.ticket})).ok) fail();
          } catch {
            if (revision === request) {
              status.textContent = text('prepareStopFailed');
              stop.disabled = false;
            }
          }
        });
        output.append(stop);
      } else {
        abandon?.();
        abandon = undefined;
        for (const key of ['desktop', 'core', 'data_set', 'with_filter', 'parallel']) {
          payload[key] = Boolean(inputs[key]?.checked);
        }
      }
      try {
        const data = await call(payload);
        if (request !== revision) return;
        abandon = undefined;
        output.replaceChildren();
        if (!data?.ok || data.applied !== false) {
          throw Object.assign(new Error(), {code:data?.code, component:data?.component});
        }
        if (operation !== 'plan') {
          if (data.code !== 'updates_cached' || !data.verified) fail();
          preparationReport(output, data);
          status.textContent = text('prepareReady');
          return;
        }
        if (data.code !== 'preparation_planned' || !data.ticket || !data.download_sha256) fail();
        preparationReport(output, data);
        status.textContent = text('prepareExpected');
        abandon = () => call({action:'prepare-cancel', ticket:data.ticket}).catch(() => {});
        const message = [text('prepareAsk'), output.innerText].join('\n');
        output.append(button(text('coreFetch'), () => {
          if (revision === request && confirm(message)) run('download', data);
        }));
        expiry = setTimeout(() => {
          if (revision !== request) return;
          reset();
          status.textContent = text('setStale');
        }, data.valid_seconds * 1000);
      } catch (error) {
        if (request !== revision) return;
        abandon?.();
        abandon = undefined;
        output.replaceChildren();
        const issues = {
          download_plan_mismatch:'setStale', changed_file:'setStale', download_cancelled:'prepareStopped',
          desktop_mirror_unavailable:'prepareNoDesktop', prepare_busy:'coreBusy',
          publisher_changed:'prepareKey', publisher_key_mismatch:'prepareKey',
          download_refused:'coreRefused', download_failed:'coreInterrupted', download_timeout:'coreInterrupted',
        };
        const fallback = operation === 'cache' ? 'prepareCacheFailed' : 'prepareFailed';
        const components = {desktop:'prepareDesktop', core:'prepareCore', data_set:'prepareSet'};
        const prefix = Object.hasOwn(components, error?.component) ? text(components[error.component]) + ' · ' : '';
        status.textContent = prefix + text(Object.hasOwn(issues, error?.code) ? issues[error.code] : fallback);
      } finally {
        if (request === revision) controls(false);
      }
    }
  }

  function openMirrors(kind) {
    const sets = kind === 'set';
    let selected;
    const status = hint(''), output = node('div');
    status.setAttribute('role', 'status');
    const mirrors = button(text('corePlan'), () => review(sets ? 'plan' : 'builds'));
    const cache = button(text(kind + 'Cache'), () => review('cache', null, selected));
    const controls = [mirrors, cache];
    const original = input('text');
    const issues = {
      invalid_digest:'setBadPin', core_busy:'coreBusy', set_busy:'coreBusy', download_failed:'coreInterrupted', download_timeout:'coreInterrupted',
      download_refused:'coreRefused', mirror_plan_required:'coreConfig', invalid_mirror_plan:'coreConfig', invalid_mirrors:'coreConfig',
      public_key_missing:'coreConfig', invalid_public_key:'coreConfig',
      install_plan_mismatch:kind + 'Stale', changed_file:kind + 'Stale', version_not_newer:'geoFloor',
      core_pin_mismatch:'coreMismatch', platform_mismatch:'coreMismatch', version_mismatch:sets ? 'mismatch' : 'coreMismatch',
      unsupported_platform:'coreMismatch', invalid_manifest:'coreMismatch', untrusted_version:'coreMismatch',
      archive_mismatch:'coreMismatch', binary_mismatch:'coreMismatch', mihomo_unavailable:'coreMismatch',
      geoip_unavailable:'setIncomplete', source_bundle_unavailable:'setIncomplete', check_bundle_unavailable:'setIncomplete',
      filter_unavailable:'setIncomplete', incomplete_set:'setIncomplete', set_history_mismatch:'setHistory',
      set_already_restored:'setAlready', set_restore_pending:'setRollbackPending', set_recovery_unavailable:'setNoRecovery',
    };
    root.replaceChildren(header(button(uiLabel('personal.close'), close)),
      node('h3', '', text(kind + 'Open')), hint(text(kind + 'Scope')),
      node('div', 'button-row', mirrors, cache));
    if (sets) {
      const recover = button(text('setRecover'), () => review('recover-plan'));
      const rollback = button(text('setRollback'), () => review('restore-plan'));
      controls.push(original, recover, rollback);
      original.addEventListener('input', () => {
        ++revision;
        clearTimeout(expiry);
        output.replaceChildren();
        status.textContent = '';
      });
      root.append(node('details', '', node('summary', '', text('setHelp')), hint(text('setRecovery')),
        field('setOriginal', original), node('div', 'button-row', recover, rollback)));
    }
    root.append(status, output);

    function proposal(data, request) {
      const {current, core, choices} = data;
      const before = current.ok ? text('coreCurrent', current) + ' · ' + current.platform +
        (current.cpu ? '-' + current.cpu : '') : text(current.code === 'not_installed' ? 'coreMissing' : 'coreBroken');
      const lines = [before];
      output.append(hint(before));
      if (choices) {
        const select = node('select');
        if (!core) select.append(new Option(text('coreSelect'), ''));
        for (const cpu of choices) select.append(new Option(cpu, cpu));
        select.value = data.cpu || '';
        select.disabled = !!core && choices.length === 1;
        select.addEventListener('change', () => {
          if (revision === request && choices.includes(select.value)) review('builds', null, select.value);
        });
        output.append(field('coreBuild', select));
      }
      if (!core) {
        output.append(hint(text('coreNoDefault')));
        return;
      }
      if (current.platform.endsWith('-amd64')) {
        selected = data.cpu;
        const switching = current.ok && selected && (current.cpu || 'standard') !== selected;
        if (choices || switching) {
          output.append(hint(text('coreBuildHint')));
          lines.push(text('coreBuildHint'));
        }
        if (switching) {
          output.append(node('p', '', node('strong', '', text('coreSwitch'))));
          lines.push(text('coreSwitch'));
        }
      }
      const target = 'Mihomo · ' + core.version + ' · ' + core.target;
      output.append(node('strong', '', target),
        digest(core.archive + ' · ' + text('bytes', {size:core.archive_size}), core.archive_sha256),
        digest('Mihomo · ' + text('bytes', core), core.sha256));
      return [...lines, target, core.archive, 'SHA-256 · ' + core.archive_sha256, 'Mihomo · SHA-256 · ' + core.sha256];
    }

    async function review(operation, plan, cpu) {
      const request = ++revision;
      selected = undefined;
      clearTimeout(expiry);
      output.replaceChildren();
      status.textContent = uiLabel('personal.working');
      for (const control of controls) control.disabled = true;
      const payload = {action:kind + '-' + operation};
      if (cpu) payload.cpu = cpu;
      const restore = operation === 'restore-plan' || operation === 'restore';
      const applying = operation === 'install' || operation === 'restore';
      if (plan) Object.assign(payload, {ticket:plan.ticket, confirm:true});
      if (applying && plan.set_sha256) output.append(digest('set_sha256', plan.set_sha256));
      try {
        if (operation === 'recover-plan' || operation === 'restore-plan') {
          payload.original_sha256 = original.value.trim();
          if (!/^[a-f0-9]{64}$/.test(payload.original_sha256)) fail('invalid_digest');
        }
        const data = await api('/api/asset-review', payload, {timeoutMs:180000});
        if (request !== revision) return;
        if (!data?.ok) fail(data?.code);
        if (applying) {
          if (sets) {
            if (!data.applied || data.code !== (restore ? 'set_restored' : 'set_applied') ||
                data.version !== plan.version || data.catalog_sha256 !== plan.catalog_sha256) fail();
            status.textContent = text(restore ? 'setRestored' : 'setDone', data);
            output.append(digest('catalog.json', data.catalog_sha256), hint(text('setUsage')));
          } else {
            const {current} = data;
            const target = current.platform + (current.cpu ? '-' + current.cpu : '');
            if (!data.applied || data.code !== 'core_installed' || !current.ok ||
                target !== plan.core.target || current.version !== plan.core.version) fail();
            status.textContent = text('coreDone', current) + ' · ' + target;
          }
          return;
        }
        if (sets && data.code === 'set_current' && !data.applied) {
          status.textContent = text('setCurrent', data);
          output.append(report(data), hint(text('setUsage')));
          return;
        }
        const fetch = ['plan', 'builds', 'catalog'].includes(operation);
        const expected = restore ? 'set_restore_planned' : kind + (fetch ? '_mirrors' : '_planned');
        const needsChoice = !sets && fetch && data.choices?.length && !data.core;
        if (data.applied || (!needsChoice && !data.ticket) || data.code !== expected) fail();
        let message, label;
        if (fetch || !sets) output.append(digest(text('publisher'), data.publisher), digest('catalog.json', data.catalog_sha256));
        if (fetch) {
          status.textContent = data.choices ? text('coreBuildsVerified', {version:data.version,
            expiry:new Date(data.expires_at * 1000).toISOString()}) : text('coreExpected', data);
          for (const source of data.mirrors) {
            const address = hint(source);
            address.style.overflowWrap = 'anywhere';
            output.append(address);
          }
          const details = [];
          if (data.catalog_required) {
            output.append(hint(text('coreCatalogOnly')));
            details.push(text('coreCatalogOnly'));
          } else if (!sets) {
            const lines = proposal(data, request);
            if (needsChoice) return;
            details.push(...lines);
          }
          message = [text('coreAsk', data), ...details, ...data.mirrors, data.catalog_sha256];
          label = text(data.catalog_required ? 'coreLoadBuilds' : 'coreFetch');
        } else if (sets) {
          status.textContent = text('setReady', {version:data.version, expiry:new Date(data.expires_at * 1000).toISOString()});
          setSummary(output, data, restore);
          label = text(restore ? 'setUndo' : 'setInstall');
          message = [text(restore ? 'setAskUndo' : 'setAsk', data), data.catalog_sha256];
          if (payload.original_sha256) {
            output.append(digest(text('setOriginal'), payload.original_sha256));
            message.push(text('setOriginal'), payload.original_sha256);
          }
          if (data.set_sha256) message.push('set_sha256', data.set_sha256);
        } else {
          status.textContent = text('coreReady', {version:data.version, offset:data.resume_offset,
            expiry:new Date(data.expires_at * 1000).toISOString()});
          message = [text('coreAskInstall', data.core), ...proposal(data, request), data.catalog_sha256];
          label = text('coreInstall');
        }
        output.append(button(label, () => {
          if (request === revision && confirm(message.join('\n'))) {
            review(data.catalog_required ? 'catalog' : fetch ? 'download' : restore ? 'restore' : 'install', data);
          }
        }));
        expiry = setTimeout(() => {
          if (request !== revision) return;
          ++revision;
          selected = undefined;
          output.replaceChildren();
          status.textContent = text(kind + 'Stale');
        }, data.valid_seconds * 1000);
      } catch (error) {
        if (request !== revision) return;
        const code = error?.code;
        status.textContent = text(Object.hasOwn(issues, code) ? issues[code] :
          Object.hasOwn(errors, code) ? errors[code] : kind + 'Failed');
        if (sets && applying) output.append(hint(text(restore ? 'setRollbackPending' : 'setInterrupted')));
      } finally {
        if (request === revision) for (const control of controls) control.disabled = false;
      }
    }
  }

  function openGeo() {
    const version = input('text'), pin = input('text'), status = hint(''), output = node('div');
    const install = button(text('geoPlan'), () => review(false));
    const rollback = button(text('geoRecover'), () => review(true));
    const geoErrors = {
      geoip_busy:'busy', version_not_newer:'geoFloor', geoip_backup_unavailable:'geoNoBackup',
      geoip_already_restored:'geoNoBackup', geoip_changed:'geoStale', install_plan_mismatch:'geoStale',
      changed_file:'geoStale', invalid_public_key:'geoFailed',
    };
    version.inputMode = 'numeric';
    status.setAttribute('role', 'status');
    function clear() {
      ++revision;
      clearTimeout(expiry);
      output.replaceChildren();
      status.textContent = '';
      install.disabled = rollback.disabled = !(version.value && pin.value);
    }
    for (const field of [version, pin]) field.addEventListener('input', clear);
    clear();
    root.replaceChildren(header(button(uiLabel('personal.close'), close)),
      node('h3', '', text('geoOpen')), hint(text('geoScope')),
      field('version', version), field('pin', pin), node('div', 'button-row', install, rollback), status, output);

    function summary(data, restore, applied = false) {
      output.append(digest(text('publisher'), data.publisher), digest('catalog.json', data.catalog_sha256));
      if (restore && applied) {
        output.append(digest(text('geoCurrent'), data.previous_sha256));
      } else {
        if (restore) {
          output.append(digest(text('geoCurrent'), data.current_sha256), hint(text('geoBackup')));
        } else {
          output.append(digest(text(applied ? 'geoCurrent' : 'geoTarget'), data.asset.sha256), hint(text('bytes', data.asset)));
        }
        output.append(data.previous_sha256 ? digest(text('geoPrevious'), data.previous_sha256) : hint(text('geoNoBackup')));
      }
      output.append(hint(text('geoRanges', data.ranges)));
    }

    async function review(restore, plan) {
      clear();
      const request = revision, controls = [version, pin, install, rollback];
      const action = restore ? (plan ? 'geoip-restore' : 'geoip-restore-plan') : (plan ? 'geoip-install' : 'geoip-plan');
      const payload = {action, version:version.value.trim(), confirm_sha256:pin.value.trim()};
      if (plan) Object.assign(payload, {confirm:true, ticket:plan.ticket});
      for (const control of controls) control.disabled = true;
      status.textContent = uiLabel('personal.working');
      try {
        if (!/^[1-9][0-9]{0,14}$/.test(payload.version)) fail('invalid_version');
        if (!/^[a-f0-9]{64}$/.test(payload.confirm_sha256)) fail('invalid_digest');
        const data = await api('/api/asset-review', payload, {timeoutMs:90000});
        if (request !== revision) return;
        if (!data?.ok) fail(data?.code);
        if (plan) {
          if (!data.applied || data.code !== (restore ? 'geoip_restored' : 'geoip_installed')) fail();
          status.textContent = text(restore ? 'geoRestored' : 'geoInstalled', {version:data.version});
          summary(plan, restore, true);
          return;
        }
        status.textContent = text('geoReady', {version:data.version, highest:data.highest_version});
        if (!restore) output.append(hint(text('verified', {
          version:data.version, expiry:new Date(data.expires_at * 1000).toISOString(),
        })));
        summary(data, restore);
        const label = text(restore ? 'geoRestore' : data.metadata_only ? 'geoRepair' : data.resume ? 'geoResume' : 'geoInstall');
        const hash = restore ? data.previous_sha256 : data.asset.sha256;
        output.append(button(label, () => {
          if (request === revision && confirm(label + '?\n' + text('version') + ' · ' + data.version + '\nSHA-256 · ' + hash)) {
            review(restore, data);
          }
        }));
        expiry = setTimeout(() => {
          if (request !== revision) return;
          clear();
          status.textContent = text('geoStale');
        }, data.valid_seconds * 1000);
      } catch (error) {
        if (request !== revision) return;
        const code = error?.code;
        status.textContent = text(Object.hasOwn(geoErrors, code) ? geoErrors[code] :
          Object.hasOwn(errors, code) ? errors[code] : 'geoFailed');
      } finally {
        if (request === revision) for (const control of controls) control.disabled = false;
      }
    }
  }

  function open() {
    const key = input('file'), folder = input('file'), version = input('text'), pin = input('text');
    const status = hint(''), output = node('div'), verify = button(text('verify'), () => review('preview'));
    folder.setAttribute('webkitdirectory', '');
    version.inputMode = 'numeric';
    status.setAttribute('role', 'status');
    function clear() {
      ++revision;
      clearTimeout(expiry);
      status.textContent = '';
      output.replaceChildren();
      verify.disabled = !(key.files.length && folder.files.length && version.value && pin.value);
    }
    for (const field of [key, folder]) field.addEventListener('change', clear);
    for (const field of [version, pin]) field.addEventListener('input', clear);
    clear();
    root.replaceChildren(header(button(uiLabel('personal.close'), close)), hint(text('scope')),
      node('div', 'field-grid two', field('key', key), field('version', version)),
      field('pin', pin), field('folder', folder), hint(text('limit')),
      node('div', 'button-row', verify), status, output);

    function chooseProfiles(rows, request) {
      const checks = [];
      const selected = () => checks.filter(item => item.checked).map(item => item.value);
      const plan = button(text('batchPlan'), () => {
        if (revision === request && !plan.disabled) review('plan-profiles', null, selected());
      });
      plan.disabled = true;
      output.append(hint(text('batchChoose')));
      for (const profile of rows) {
        const check = input('checkbox');
        check.value = profile.id;
        checks.push(check);
        check.addEventListener('change', () => { plan.disabled = !selected().length; });
        output.append(node('label', 'check-label', check, node('strong', '', profile.name), profile.id),
          hint(text(profile.entry_class) + ' · ' + profile.maintainer),
          hint(text('targets') + ' · ' + profile.targets.join(', ')), digest(text('profileDigest'), profile.digest));
      }
      output.append(plan);
    }

    function batchOffer(data, request, archive) {
      const ids = data.profiles.map(row => row.id);
      for (const row of data.profiles) {
        output.append(node('p', '', node('strong', '', row.name), ' · ', row.id, ' · ', row.maintainer),
          hint(text('targets') + ' · ' + row.targets.join(', ')), digest(text('profileDigest'), row.digest));
        if (archive) output.append(hint('ID · ' + row.profile_id + ' · r' + row.profile_revision));
      }
      if (archive) output.append(digest(text('batchReceipt'), data.archive_sha256));
      const apply = button(text(archive ? 'batchUndo' : 'batchInstall'), () => {
        if (request !== revision || apply.disabled) return;
        const message = text(archive ? 'batchUndoConfirm' : 'batchConfirm', {count:ids.length});
        if (confirm(message + '\n' + ids.join('\n'))) {
          controls.remove();
          review(archive ? 'archive-profiles' : 'install-profiles', data.ticket, ids);
        }
      });
      const controls = node('div', '', hint(text(archive ? 'batchUndoHint' : 'batchDetails')), apply);
      output.append(controls);
      expiry = setTimeout(() => {
        if (revision !== request) return;
        if (archive) {
          controls.remove();
        } else {
          clear();
          status.textContent = text('stale');
        }
      }, data.valid_seconds * 1000);
    }

    function offer(data, request) {
      const profile = data.profile;
      const install = button(text('install'), () => {
        if (revision !== request || install.disabled) return;
        if (confirm(text('confirm') + '\n' + profile.name + '\n' + profile.digest)) {
          review('install', data.ticket);
        }
      });
      output.append(node('p', '', node('strong', '', profile.name), ' · ', profile.maintainer),
        hint(text('targets') + ' · ' + profile.targets.join(', ')),
        digest(text('profileDigest'), profile.digest), hint(text('details')), install);
      expiry = setTimeout(() => {
        if (revision !== request) return;
        clear();
        status.textContent = text('stale');
      }, data.valid_seconds * 1000);
    }

    async function review(action, ticket, ids) {
      const archive = action === 'archive-profiles';
      if (archive) {
        // Leave the receipt visible even if the connection breaks during undo.
        ++revision;
        clearTimeout(expiry);
      } else {
        clear();
      }
      const request = revision, selected = key.files[0], files = [...folder.files];
      const payload = {action, version:version.value.trim(), confirm_sha256:pin.value.trim(), files:{}};
      if (ids) payload.profile_ids = ids;
      const applying = action === 'install' || action === 'install-profiles' || archive;
      if (applying) {
        Object.assign(payload, {confirm:true, ticket});
        for (const field of [key, folder, version, pin]) field.disabled = true;
      }
      verify.disabled = true;
      status.textContent = uiLabel('personal.working');
      try {
        if (!selected || selected.size < 64 || selected.size > 66) fail('invalid_public_key');
        if (!/^[1-9][0-9]{0,14}$/.test(payload.version)) fail('invalid_version');
        if (!/^[a-f0-9]{64}$/.test(payload.confirm_sha256)) fail('invalid_digest');
        validate(files);
        payload.public_key = await encode(selected);
        for (const file of files) {
          if (revision !== request) return;
          payload.files[file.name] = await encode(file);
        }
        if (revision !== request) return;
        const data = await api('/api/asset-review', payload, {timeoutMs:90000});
        if (revision !== request) return;
        if (!data?.ok) fail(data?.code);
        if (applying && ids) {
          if (!data.applied || data.code !== (archive ? 'profiles_archived' : 'profiles_installed')) fail();
          status.textContent = text(archive ? 'batchArchived' : 'batchSaved', {count:data.profiles.length});
          if (!archive) batchOffer(data, request, true);
          return;
        }
        if (applying) {
          if (!data.applied || data.code !== 'profile_installed') fail();
          status.textContent = text('installed', {id:data.profile_id, revision:data.profile_revision});
          return;
        }
        output.replaceChildren(report(data));
        if (action === 'plan') {
          offer(data, request);
        } else if (action === 'plan-profiles') {
          batchOffer(data, request, false);
        } else {
          if (data.assets.profile) {
            output.append(button(text('plan'), () => {
              if (request === revision) review('plan');
            }));
          }
          if (data.assets.profile_bundle) chooseProfiles(data.preview.profile_bundle, request);
        }
        status.textContent = text('verified', {version:data.version, expiry:new Date(data.expires_at * 1000).toISOString()});
      } catch (error) {
        if (revision === request) {
          const fallback = applying ? 'unknown' : 'failed';
          let label = Object.hasOwn(errors, error?.code) ? errors[error.code] : fallback;
          if (ids && label === 'conflict') label = 'batchConflict';
          if (ids && label === 'rejected') label = 'batchRejected';
          status.textContent = text(archive ? 'batchUndoFailed' : label);
        }
      } finally {
        if (revision === request) {
          for (const field of [key, folder, version, pin, verify]) field.disabled = false;
        }
      }
    }
  }

  document.addEventListener('pwb:language', close);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') close(); });
  window.addEventListener('pagehide', close);
  close();
})();
