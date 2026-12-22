// The Open internet tab. Server names and addresses come from strangers: they
// reach the page only as text. Pasted keys, invitations and phone links stay in
// this closure and never return to the document.
(() => {
  'use strict';
  const page = $('page-unblock');
  if (!page) return;
  const PORTION = 50, POLL_MS = 2000;
  const el = id => $('ob-' + id);
  // A value may end with its own full stop, as the German "Min." does.
  const label = (key, values) => values ? uiLabel('unblock.' + key, values).replace(/([^.])\.\.(?!\.)/g, '$1.') : uiLabel('unblock.' + key);
  const list = value => Array.isArray(value) ? value : [];

  let view = null, failed = false, revision = 0, reading = null, timer, flow = null, stopping = false;
  let order = [], limit = PORTION, routesDirty = false, finding = null, shared = null, clients = null;
  let bypassed = '', telegramLink = '', invitation = '', invited = [], helpConfirm = '', ownConfirm = '';
  const waiters = new Map(), rows = new Map(), notices = new Map(), working = new Set(), visited = [];

  // ---- Small DOM helpers ------------------------------------------------------

  function node(tag, cls = '', text = '') {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  }
  function write(item, text) {
    // An unchanged live region must stay silent on every poll.
    if (item.textContent !== text) item.textContent = text;
  }
  function button(key, action, cls = 'button light') {
    const item = node('button', cls, typeof key === 'function' ? key() : key && label(key));
    item.type = 'button';
    item.addEventListener('click', action);
    return item;
  }
  // Isolate a stranger's name so that its direction marks cannot reorder our sentence.
  const quoted = name => '\u2068' + name + '\u2069';
  // Names that the application itself gives, in the language of the reader.
  const ownNames = {Friend: 'friend', 'Friend UDP': 'friendUdp', 'DNS tunnel': 'tunnel'};
  const named = name => {
    const guest = /^Guest (\d{1,3})$/.exec(name || '');
    return guest ? label('name.guest', {number: guest[1]}) : Object.hasOwn(ownNames, name) ? label('name.' + ownNames[name]) : name;
  };
  const nameOf = item => named(item?.name) || item?.server || '—';
  /** The owner of a public server chose its name, so the name proves nothing and is not shown as an address. */
  const programNames = {tor: 'Tor', psiphon: 'Psiphon'};
  const routeName = item => {
    const row = {...nodes().find(other => other.id === item?.id), ...item};
    return row.source === 'public' ? label('name.public') : row.tool === 'tunnel' ? label('name.tunnel') : programNames[row.tool] || nameOf(row);
  };

  /** A control that disappears hands its focus to the section it belongs to. */
  function keepFocus(change) {
    const focused = page.contains(document.activeElement) ? document.activeElement : null;
    const home = focused?.closest('.ob-section')?.querySelector('summary') || el('connect');
    change();
    if (focused && (!focused.isConnected || focused.closest('[hidden]'))) home.focus({preventScroll: true});
  }

  // `none` means only that there is no TLS around it. These kinds encrypt by themselves.
  const encrypting = new Set(['ss', 'ssr', 'snell', 'vmess', 'hysteria', 'hysteria2', 'tuic', 'wireguard', 'ssh', 'mieru']);
  const protection = item => item?.security === 'none' ? label(encrypting.has(item.kind) ? 'security.own' : 'security.none') : item?.security;
  function facts(target, entries) {
    target.replaceChildren(...entries.filter(([, value]) => value !== null && value !== undefined && value !== '')
      .flatMap(([key, value]) => {
        const text = node('dd', '', String(value));
        text.dir = 'auto';
        return [node('dt', '', label('d.' + key)), text];
      }));
  }
  function technical(entries) {
    const box = node('details'), body = node('dl', 'ob-facts');
    box.dataset.toolExclude = '';
    box.append(node('summary', '', label('details')), body);
    facts(body, entries);
    return box;
  }

  // ---- Numbers and time -------------------------------------------------------

  const unit = (value, name, digits = 0) => new Intl.NumberFormat(lang, {
    style: 'unit', unit: name, unitDisplay: 'short', maximumFractionDigits: digits}).format(value);
  const speed = ms => Number.isFinite(ms) ? unit(Math.round(ms), 'millisecond') : '';
  function size(bytes) {
    const names = ['byte', 'kilobyte', 'megabyte', 'gigabyte', 'terabyte'];
    let value = Math.max(0, Number(bytes) || 0), step = 0;
    while (value >= 1000 && step < names.length - 1) { value /= 1000; step += 1; }
    return unit(value, names[step], step > 1 && value < 10 ? 1 : 0);
  }
  function span(seconds) {
    const minutes = Math.max(0, Math.round(seconds / 60)), hours = Math.floor(minutes / 60);
    return [hours && unit(hours, 'hour'), (minutes % 60 || !hours) && unit(minutes % 60, 'minute')].filter(Boolean).join(' ');
  }
  const day = stamp => new Date(stamp * 1000).toLocaleDateString(lang);
  // A calendar date has no time zone, so noon keeps it on the same day everywhere.
  const plainDay = text => /^\d{4}-\d\d-\d\d$/.test(text || '') ? new Date(text + 'T12:00').toLocaleDateString(lang) : '—';
  const moment = stamp => new Date(stamp * 1000).toLocaleString(lang, {dateStyle: 'short', timeStyle: 'short'});

  // ---- Codes. Each group has one message: what happened and what to do --------

  const groups = {
    badKey: 'invalid_link invalid_key invalid_server invalid_port invalid_field invalid_credentials invalid_security ' +
      'invalid_reality invalid_dns invalid_text invalid_format invalid_address invalid_ech invalid_encryption invalid_pin ' +
      'invalid_plugin empty empty_input no_links nothing_found nothing_recognized',
    badKind: 'unsupported_link unsupported_type unsupported_transport unsupported_plugin unsupported_field unsupported_format ' +
      'unsupported_node unsupported unsupported_amnezia unsupported_chain unsupported_cipher unsupported_ech ' +
      'unsupported_encryption unsupported_flow unsupported_key_file unsupported_obfs unsupported_pin unsupported_protocol ' +
      'unsupported_security unsupported_tls unsupported_version nothing_supported not_eligible cdn_not_eligible ' +
      'local_key_file local_only key_passphrase_required no_import_form insecure_tls_removed unsupported_reserved',
    tooMany: 'too_many_files too_many_guests too_many_nodes too_large too_many too_many_subscriptions too_many_domains',
    subscription: 'subscription_failed subscription_empty subscription_changed invalid_subscription empty_subscription ' +
      'subscription_inactive fetch_failed source_failed source_timeout source_empty source_invalid',
    insecure: 'https_required insecure_url invalid_url not_encrypted',
    noKeys: 'no_nodes no_keys no_usable_nodes unknown_node unknown_id node_missing not_found',
    noneWork: 'no_working_node no_working_nodes all_failed node_unavailable nodes_failed no_node',
    component: 'not_installed core_missing core_not_installed binary_mismatch hash_mismatch download_failed core_failed ' +
      'core_unavailable core_crashed core_start_failed invalid_config invalid_core_config controller_unavailable ' +
      'controller_failed controller_denied archive_unavailable restart_failed interrupted core_check_failed ' +
      'core_mismatch',
    notInFile: 'component_not_in_file archive_mismatch', upload: 'upload_damaged upload_out_of_order upload_incomplete upload_missing',
    diskFull: 'disk_full', folder: 'file_manager_failed',
    invalidNode: 'invalid_node invalid',
    busy: 'busy modem_busy stop_first relay_running already_running already_started already_on job_running in_use',
    expired: 'review_expired review_changed stale_review confirm_expired confirm_required invalid_confirm confirmation_used ' +
      'confirmation_required preview_required confirm_mismatch review_required stale_preview wizard_changed address_changed',
    wrongStep: 'wrong_step',
    consent: 'public_nodes_need_consent consent_required',
    terms: 'terms_required',
    carrierNat: 'carrier_nat port_map_failed no_public_address no_gateway no_router router_refused no_port_control',
    ssh: 'ssh_failed ssh_unavailable ssh_auth ssh_auth_failed login_refused host_key_changed host_key_mismatch invalid_host_key invalid_identity ' +
      'invalid_login private_identity_required openssh_required unsupported_system unsupported_server server_unavailable ' +
      'server_timeout install_failed',
    sudo: 'sudo_without_password_required', python: 'python_required', serverSystem: 'debian_or_ubuntu_required systemd_required',
    serverCpu: 'amd64_or_arm64_required', serverDownload: 'core_download_failed', serverStart: 'start_failed',
    secondAddress: 'exit_has_second_address',
    cover: 'no_cover_name no_names invalid_cover cover_failed cover_unsuitable cover_unavailable bad_cover',
    tor: 'tor_missing tor_unavailable tor_not_found tor_failed tor_start_failed tor_start_timeout tor_invalid tor_outdated ' +
      'tor_already_running tor_running tor_config_rejected tor_changed tor_not_ready tor_not_running tor_control_refused tor_signature_invalid',
    bridges: 'invalid_bridge invalid_bridges unsupported_bridge transport_missing tor_transport_missing no_bridges too_many_bridges',
    system: 'system_proxy_failed system_proxy_unavailable system_proxy_changed system_proxy_needs_open_port system_proxy_unsupported ' +
      'authorization_denied recovery_pending write_failed read_failed switch_failed restore_failed settings_changed',
    pac: 'pac_in_use', warp: 'warp_rejected', keysPlain: 'keys_not_encrypted',
    port: 'port_busy port_unavailable port_in_use port_conflict listener_failed listener_unverified address_in_use',
    storage: 'storage_failed storage_unavailable store_failed store_locked store_busy file_unwritable wizard_file_damaged ' +
      'wizard_file_newer identity_unavailable ssh_storage telegram_storage_failed private_storage_unavailable unsafe_storage',
    vpnOn: 'vpn_is_on', badAddress: 'address_required public_address_required invalid_price invalid_provider invalid_user',
    exitPlain: 'exit_not_encrypted', sameServer: 'same_server',
    badAnswer: 'invalid_result newer_result unknown_task invalid_task newer_task wrong_answer', taskExpired: 'task_expired',
    notSame: 'fingerprint_mismatch fingerprint_required',
    wrongPassword: 'wrong_password password_error weak_password', needPassword: 'password_required',
    nothingWorked: 'nothing_worked', otherVpn: 'other_vpn', noReserve: 'reserve_empty', entryNeeded: 'entry_needed', otherApp: 'unsupported_by_client', noProxies: 'no_free_proxies nothing_usable no_sources check_failed', proxySilent: 'proxy_silent', unclearProxy: 'ambiguous_proxy', manySites: 'too_many_sites', ownProxies: 'own_proxies_unavailable vault_locked',
    badFile: 'bundle_damaged bundle_altered file_altered altered file_changed file_unreadable folder_missing keys_damaged invalid_file ' +
      'empty_file invalid_manifest no_chunks chunks_missing chunk_damaged different_series',
    noFile: 'no_file', nothingToShare: 'nothing_to_share', bigCodes: 'too_large_for_qr qr_too_long keys_too_large bundle_too_large file_too_large',
    nothingToReport: 'nothing_to_report',
    noResolver: 'no_working_resolver no_answers resolver_failed resolver_no_answer dns_method_unavailable not_applied',
    admin: 'admin_required administrator_required root_required port_requires_admin',
    mirrors: 'mirrors_failed no_mirrors wrong_checksum unverified',
    offline: 'offline network_unavailable no_network',
    badSite: 'invalid_host invalid_domain invalid_target', noSite: 'dns_not_found nxdomain', keyAddress: 'dns',
    systemBusy: 'session_busy',
    disabled: 'disabled forbidden local_policy lan_enabled',
    chain: 'chain_too_short chain_repeats chain_unknown_node chain_unsupported chain_local_not_first chain_needs_udp',
    timeout: 'timeout connect_timeout connection_timeout deadline no_answer warp_unreachable warp_no_endpoint',
    refused: 'refused unreachable reset connect_refused connect_failed connection_refused connection_reset connection_closed connection_failed',
    tls: 'tls tls_failed', auth: 'auth auth_failed',
    program: 'program_not_found program_not_connected not_a_program not_a_snowflake_proxy binary_missing binary_not_executable ' +
      'invalid_binary invalid_path unsafe_binary unsupported_binary psiphon_program_missing',
    programChanged: 'program_changed binary_changed psiphon_program_changed',
    programFailed: 'program_start_failed psiphon_start_failed psiphon_exited psiphon_timeout psiphon_not_running tunnel_start_failed tunnel_closed',
    psiphonConfig: 'psiphon_config_incomplete psiphon_config_invalid',
    tunnelData: 'invalid_public_key invalid_resolver domain_too_long subdomain_required', noDnsWay: 'no_dns_way resolver_unreachable resolver_certificate',
    tcpKey: 'tcp_node_required account_required invalid_upstream', udpKey: 'turn_needs_udp_node',
    turnServer: 'turn_credentials_required invalid_turn_credentials invalid_turn_url turn_bad_response turn_family_unsupported relay_closed',
    link: 'rotation_link', linkHttp: 'rotation_link_http',
    modemReach: 'modem_unreachable modem_timeout modem_missing modem_tool_missing modem_address modem_name',
    modemLogin: 'modem_password modem_password_wrong modem_permission modem_locked',
    modemKind: 'modem_unsupported modem_kind modem_method modem_refused modem_reply modem_redirect modem_options modem_data_off modem_adb_wireless',
    modemLost: 'modem_left_offline', modemOnly: 'modem_only_exit modem_exit_unknown',
    cloudToken: 'token_missing invalid_token cloud_auth cloud_forbidden', keychain: 'keychain_unavailable',
    cloudServer: 'server_not_found server_ambiguous server_not_running cloud_not_found address_not_found invalid_zone invalid_region',
    cloudAddress: 'address_ambiguous', cloudLimit: 'daily_limit_reached cloud_quota address_slot_taken cloud_protected',
    cloudBusy: 'cloud_busy cloud_timeout cloud_unavailable cloud_unreachable cloud_rate_limited rotation_in_progress rotation_unfinished',
    cloudFailed: 'cloud_action_failed cloud_rejected cloud_bad_response no_reachable_address allocation_unknown configure_failed precheck_failed ' +
      'address_lost_after_switch old_address_gone address_attached plan_outdated',
    hours: 'both_hours', limits: 'invalid_settings',
    reload: 'session_required', slow: 'core_timeout', noDialog: 'file_dialog_unavailable',
    lost: 'job_lost job_missing', cancelled: 'cancelled'
  };
  const errorKeys = new Map(Object.entries(groups).flatMap(([key, codes]) => codes.split(' ').map(code => [code, 'err.' + key])));
  // These have a better message elsewhere on the page.
  for (const [code, key] of [['whitelist_unclear', 'why.whitelistUnclear'], ['public_sources_unavailable', 'pub.none'], ['domains_required', 'routes.needSite'],
    ['tor_bootstrap_timeout', 'tor.bridges'], ['plan_not_found', 'own.hint']]) errorKeys.set(code, key);
  // The service may answer with a wider code. These reasons say what to do about it.
  const precise = new Set(['sudo_without_password_required', 'pac_in_use', 'invalid_node']);
  const errorKey = error => (precise.has(error.reason) && errorKeys.get(error.reason)) || errorKeys.get(error.code) || 'err.generic';
  const findings = new Set(('ok dns_poisoned ip_blocked sni_blocked throttled tls_intercepted block_page quic_blocked ' +
    'whitelist_only site_refused site_rate_limited offline unknown').split(' '));
  const phases = new Set(['stopped', 'starting', 'checking', 'connected', 'reconnecting', 'blocked']);
  const eventKeys = new Map(Object.entries({
    connected: 'connected started', stopped: 'stopped disconnected', switched: 'switched selected',
    failed: 'node_failed node_rejected', network: 'network_changed online woke', restarted: 'core_restarted reloaded port_changed',
    restored: 'system_proxy_restored', offline: 'offline', siteStopped: 'site_stopped_opening', fewProxies: 'proxies_running_low', searching: 'looking_for_another_way'
  }).flatMap(([key, codes]) => codes.split(' ').map(code => [code, 'ev.' + key])));
  const codeText = value => typeof value === 'string' && /^[\w.:-]{1,64}$/.test(value) ? value : '';

  function fault(code, reason) {
    return Object.assign(new Error('unblock'), {code: codeText(code) || 'unknown_error',
      reason: String(reason ?? '').split(/[,\s]+/).map(codeText).filter(Boolean).slice(0, 8).join(', ')});
  }

  // ---- Messages ---------------------------------------------------------------

  function notice(area, content) {
    // `content` is kept without texts so that a language switch can repeat it.
    if (content) notices.set(area, content);
    else notices.delete(area);
    keepFocus(() => fillNotice(el(area + '-message'), content));
  }
  function fillNotice(box, content) {
    if (!content) return box.replaceChildren();
    const {key, values, text, tone = '', code, rows: extra = [], buttons = [], also} = content;
    const line = node('p', 'ob-message' + (tone && ' ob-' + tone));
    line.textContent = text || label(key, typeof values === 'function' ? values() : values);
    box.replaceChildren(line);
    if (also) box.append(node('p', 'ob-message', label(...(typeof also === 'function' ? also() : also))));
    if (code || extra.length) box.append(technical([...extra, ['code', code]]));
    if (buttons.length) {
      const row = node('div', 'ob-actions');
      row.append(...buttons.map(([name, run]) => button(name, run)));
      box.append(row);
    }
  }
  // The same code means different things in different sections.
  const areaErrors = {
    dns: (key, code) => ['err.busy', 'err.systemBusy'].includes(key) ? 'err.dnsOn' :
      ['err.system', 'err.pac', undefined].includes(key) || code === 'storage_error' ? 'err.dnsSystem' : '',
    'entry-help': key => key === 'err.badAnswer' ? 'err.notTask' : ''
  };
  function report(area, error) {
    const code = error?.code;
    if (code === 'cancelled') return notice(area, {key: 'err.cancelled'});
    if (code === 'sites_not_open') return notice(area, {key: 'err.sitesNotOpen', values: () => ({sites: siteNames(failedSites().length ? failedSites() : mustOpen())}), tone: 'bad', code, buttons: nextWays(error.reason)});
    // Refusing the password is an answer, not a failure: the choice without a password is back.
    if (code === 'device_refused') {
      act('save_options', {...options(), device: false, system_proxy: true}).catch(() => {});
      return notice(area, {key: 'reach.refused', buttons: [connectButton()]});
    }
    // The shared API client already translated its own transport messages.
    if (!code && error?.message) return notice(area, {text: error.message, tone: 'bad'});
    const own = areaErrors[area]?.(errorKeys.get(code), code), known = own || errorKey(error), tried = nodes().filter(item => item.enabled !== false && item.last);
    // Servers that answered and refused say something else than silence.
    const key = known === 'err.noneWork' && tried.length && tried.every(item => !item.last.ok && errorKeys.get(item.last.code) === 'err.auth') ? 'err.auth' : known;
    const buttons = {
      'err.noKeys': [['addKey', openAdd], ['free.title', () => openSection('free')]],
      'err.noneWork': [...(view && 'auto' in view ? [[withSize('auto.run'), openAuto]] : []), ['why.title', () => openSection('why')]],
      'err.nothingWorked': [['addKey', openAdd]], 'err.entryNeeded': [['entry.title', () => openSection('entry')]],
      'err.consent': [['pub.title', () => openSection('free', 'public-agree')]]
    }[key] || [];
    notice(area, {key, tone: 'bad', code: [code, error.reason].filter(Boolean).join(' · '), buttons});
  }
  // One action per lock. A long check has its own lock, so the list stays usable meanwhile.
  async function work(area, run, lock = area) {
    if (working.has(lock)) return;
    working.add(lock);
    notice(area);
    render();
    schedule();
    try { await run(); } catch (error) { report(area, error); } finally {
      working.delete(lock);
      render();
    }
  }

  /** A row counts as open only together with every group around it. */
  function opened(id) {
    for (let row = el(id); row; row = row.parentElement.closest('details')) if (!row.open) return false;
    return true;
  }
  function openSection(id, focus) {
    const section = el(id), target = focus ? el(focus) : section.querySelector('summary');
    for (let row = focus ? target.closest('details') : section; row; row = row.parentElement.closest('details')) row.open = true;
    target.focus({preventScroll: true});
    target.scrollIntoView({block: focus ? 'center' : 'start', behavior: 'instant'});
  }
  function openAdd() {
    if (el('add').closest('#ob-more-keys')) {
      el('more-keys').hidden = false;
      el('more-keys').open = true;
    }
    el('text').focus();
  }

  // ---- State: one request at a time, and never an answer older than an action --

  const nodes = () => list(view?.nodes);
  const session = () => view?.session || {};
  const tools = () => view?.tools || {};
  const jobs = () => list(view?.jobs);
  const running = () => Boolean(session().running || (session().phase && session().phase !== 'stopped'));
  const present = () => document.visibilityState === 'visible' && currentTab === 'unblock';
  const active = () => running() || view?.auto?.running || working.size > 0 || waiters.size > 0 || jobs().some(job => job.state === 'running') ||
    ['desync', 'telegram', 'tor', 'sharing'].some(name => tools()[name]?.running);

  async function read() {
    for (;;) {
      const stamp = revision;
      const reply = await api('/api/unblock', {action: 'state'}, {timeoutMs: 15000});
      if (stamp !== revision) continue;
      if (reply?.ok !== true) throw fault(reply?.code);
      return reply;
    }
  }
  function refresh() {
    clearTimeout(timer);
    reading ??= read().then(accept, error => {
      // Nothing is known any more, so the last state must not stay on the card as if it were true.
      failed = true;
      page.toggleAttribute('data-ob-disabled', ['disabled', 'forbidden'].includes(error.code));
      const key = error.code ? errorKeys.get(error.code) || 'err.generic' : '';
      notice('main', {key, text: key ? '' : error.message, tone: 'bad', code: error.code, state: true,
        buttons: [error.code === 'session_required' ? ['reload', () => window.location.reload()] : ['why.again', refresh]]});
      render();
    }).finally(() => {
      reading = null;
      schedule();
    });
    return reading;
  }
  function schedule() {
    clearTimeout(timer);
    if (!reading && present() && active()) timer = setTimeout(refresh, POLL_MS);
  }
  function accept(reply) {
    const before = session().phase, old = new Set(list(view?.events).map(event => JSON.stringify(event)));
    if (!view) {
      // A consent given earlier is shown as given, so that it can be withdrawn.
      el('public-agree').checked = reply.options?.allow_public === true;
      el('public-run').disabled = !el('public-agree').checked;
      el('proxies-agree').checked = el('public-agree').checked;
    }
    view = reply;
    failed = false;
    page.removeAttribute('data-ob-disabled');
    if (notices.get('main')?.state) notice('main');
    // The reason of a failed start stays in the session, a later failure is in the events.
    if (session().phase === 'stopped' && !stopping && (before ? before !== 'stopped' : session().code)) {
      const last = session().code ? session() : list(view.events).filter(event => errorKeys.has(event.code) && !old.has(JSON.stringify(event))).at(-1);
      if (last || ['starting', 'checking'].includes(before)) report('main', fault(last?.code || 'no_working_node', last?.reason));
    }
    if (session().phase === 'stopped') stopping = false;
    // A search that ended while no page was open still tells its result once.
    if (before === undefined && auto().code && !auto().running && !running() && !notices.get('main')) report('main', fault(auto().code));
    // Tor starts in the background, so what went wrong there arrives as an event.
    const news = before === undefined ? null : list(view.events).filter(event => /^tor_/.test(event.code) && !old.has(JSON.stringify(event))).at(-1);
    if (news?.code === 'tor_changed') notice('tor', {key: 'tor.changed', buttons: [['tor.approve', () => work('tor', () => act('tor.start', {approve: true}))]]});
    else if (news && news.code !== 'tor_ready') report('tor', fault(news.code, news.reason));
    settle();
    render();
  }
  function settle() {
    for (const [id, waiter] of waiters) {
      const job = jobs().find(item => item.id === id);
      if (!job && ++waiter.missed < 3) continue;
      if (job?.state === 'running') continue;
      waiters.delete(id);
      if (job?.state === 'done') waiter.resolve(job.result || {});
      else waiter.reject(fault(!job ? 'job_lost' : job.state === 'cancelled' ? 'cancelled' : job.code, job?.reason));
    }
  }
  async function act(action, fields = {}) {
    let reply;
    try {
      reply = await api('/api/unblock', {action, ...fields}, {timeoutMs: 60000});
    } finally {
      revision += 1;
      await refresh();
    }
    if (reply?.ok !== true) throw fault(reply?.code, reply?.reason);
    return reply;
  }
  async function task(action, fields) {
    const reply = await act(action, fields);
    if (!reply.job) return reply;
    if (flow) flow.job = reply.job;
    const end = follow(reply.job);
    // "Cancel" was pressed before the job had a number.
    if (flow?.stopped) act('cancel', {job: reply.job}).catch(() => {});
    return end;
  }
  const follow = job => new Promise((resolve, reject) => {
    waiters.set(job, {resolve, reject, missed: 0});
    settle();
    schedule();
  });

  // ---- Files of the reader -------------------------------------------------------

  // The service takes a request of at most 12 MiB, and base64 adds a third.
  const PART = 4 * 1024 * 1024;
  const base64 = blob => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(',') + 1));
    reader.onerror = () => reject(fault('file_unreadable'));
    reader.readAsDataURL(blob);
  });
  /** Hand a chosen file to the service in parts. The answer is its number there, not a path. */
  async function send(file, area) {
    if (!file) throw fault('no_file');
    const box = el(area + '-progress'), bar = node('progress'), text = node('span', 'hint');
    const {upload} = await act('upload.begin', {name: file.name, size: file.size});
    bar.max = file.size;
    box.replaceChildren(text, bar);
    try {
      for (let offset = 0; offset < file.size; offset += PART) {
        bar.value = offset;
        write(text, label('uploading', {done: size(offset), total: size(file.size)}));
        bar.setAttribute('aria-label', text.textContent);
        const reply = await api('/api/unblock', {action: 'upload.part', upload, offset, data: await base64(file.slice(offset, offset + PART))}, {timeoutMs: 60000});
        if (reply?.ok !== true) throw fault(reply?.code, reply?.reason);
      }
      return upload;
    } catch (error) {
      act('upload.cancel', {upload}).catch(() => {});
      throw error;
    } finally { box.replaceChildren(); }
  }
  const reveal = path => act('handoff.reveal', {path}).catch(error => { throw fault('file_manager_failed', error.code); });

  // ---- Settings of a connection -----------------------------------------------

  const defaults = {mode: 'all', strategy: 'auto', domains: [], direct_domains: [], chain: [],
    system_proxy: true, kill_switch: false, allow_public: false, use_desync: false};
  function options() {
    const saved = view?.options || {}, result = {};
    for (const [key, fallback] of Object.entries(defaults)) {
      const value = saved[key];
      if (Array.isArray(fallback)) result[key] = list(value).filter(item => typeof item === 'string');
      else result[key] = typeof value === typeof fallback ? value : fallback;
    }
    if (Array.isArray(saved.must_open)) result.must_open = saved.must_open.filter(item => typeof item === 'string');
    if (typeof saved.device === 'boolean') result.device = saved.device;
    if (typeof saved.hide_address === 'boolean') result.hide_address = saved.hide_address;
    if (result.chain.length < 2 || result.chain.some(id => !nodes().some(item => item.id === id))) result.chain = [];
    return result;
  }
  // While connected, `start` replaces the settings of the running session.
  async function apply(changes) {
    if (!running() || enabledKeys().length) return act(running() ? 'start' : 'save_options', {...options(), ...changes});
    // Running without a server: the choice is saved, and the session keeps its own mode.
    await act('save_options', {...options(), ...changes});
    return act('start', {...options(), ...(withoutServer() && {mode: 'blocked', use_desync: true, domains: bareSites(), remember: false})});
  }

  /** The host name of an address, or an empty string. */
  function siteName(text) {
    const value = text.trim();
    if (!value || /\s/.test(value)) return '';
    try {
      const host = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(value) ? value : 'https://' + value).hostname;
      return /^[a-z0-9_-]+(\.[a-z0-9_-]+)+$/i.test(host) || host.startsWith('[') ? host : '';
    } catch { return ''; }
  }

  // ---- The sites that must open ---------------------------------------------------

  const MUST = 8;
  let mustDirty = false;
  const mustOpen = () => options().must_open || [];
  async function saveMust() {
    const lines = el('must-list').value.split(/[\s,;]+/).filter(Boolean), wrong = lines.find(line => !siteName(line));
    const sites = [...new Set(lines.map(line => siteName(line)).filter(Boolean))];
    if (wrong || sites.length > MUST) {
      el('must').open = true;
      el('must-list').focus();
      notice('must', wrong ? {key: 'routes.badSite', values: {value: quoted(wrong.slice(0, 80))}, tone: 'bad'} : {key: 'must.tooMany', values: {count: MUST}, tone: 'bad'});
      return false;
    }
    await apply({must_open: sites});
    mustDirty = false;
    notice('must', {key: 'saved', tone: 'good'});
    return true;
  }
  const siteReasons = {site_captcha: 'must.captcha', site_refused: 'must.refused', site_rate_limited: 'must.refused', block_page: 'must.blocked',
    tls_intercepted: 'must.blocked', throttled: 'must.cut'};
  const failedSites = () => list(session().checks).filter(item => item?.ok === false).map(item => item.site);
  function renderMust() {
    const known = 'must_open' in options(), sites = mustOpen();
    el('must').hidden = !known;
    write(el('must-now'), sites.length ? siteNames(sites) : label('must.any'));
    if (known && !mustDirty && document.activeElement !== el('must-list')) el('must-list').value = sites.join('\n');
    // Each site with its own answer while the connection is being made, and what is left of it after a failure.
    const checks = list(session().checks), show = checks.length && (['starting', 'checking'].includes(session().phase) || checks.some(item => item.ok === false));
    el('must-checks').hidden = !show;
    const signature = lang + JSON.stringify(checks);
    if (show && el('must-checks').dataset.signature !== signature) {
      el('must-checks').dataset.signature = signature;
      el('must-checks').replaceChildren(...checks.map(({site, ok, code}) => {
        const line = node('li', ok ? 'ob-done' : ok === false ? 'ob-failed' : ''), name = node('span', '', String(site));
        name.dir = 'ltr';
        line.append(name, node('span', 'hint', label(ok ? 'must.ok' : ok === false ? siteReasons[code] || 'must.failed' : 'must.wait')));
        return line;
      }));
    }
    el('recheck').hidden = !(known && running() && session().phase === 'connected');
  }
  function recheck() {
    // Without a list there is nothing to repeat, but the reason for one site can be found.
    if (!mustOpen().length) return openSection('why', 'host');
    return work('main', async () => {
      const failed = list((await task('recheck')).checks).filter(item => item?.ok === false).map(item => item.site);
      notice('main', failed.length ? {key: 'err.sitesNotOpen', values: () => ({sites: siteNames(failed)}), tone: 'bad', buttons: nextWays()} : {key: 'must.allOpen', tone: 'good'});
    });
  }
  /** Where only an approved list opens, no other server helps: the address itself must be on that list. */
  const nextWays = reason => [String(reason).includes('whitelist_only') ? ['entry.title', () => openSection('entry')] : waysWithoutKey, ['why.title', () => openSection('why', 'host')]];

  // ---- Keys: adding -----------------------------------------------------------

  /** Only the person can say it now. The lines stay here and never return to the document. */
  function askKind(area, lines, added) {
    const say = kind => () => work(area, async () => {
      const reply = await act('add', {text: lines.join('\n'), kind}), count = added + (reply.added || 0);
      if (!count && !reply.duplicates) throw fault(list(reply.skipped)[0]?.code || 'invalid_link');
      notice(area, count ? {key: 'added', values: {count}, tone: 'good', buttons: running() ? [] : [connectButton()]} : {key: 'addedDuplicate', buttons: running() ? [] : [connectButton()]});
    });
    notice(area, {key: 'mine.kind', values: {count: lines.length}, buttons: [['SOCKS5', 'socks5'], ['HTTP', 'http'], ['HTTPS', 'https']].map(([text, kind]) => [() => text, say(kind)])});
    return true;
  }
  const isSubscription = line => /^\s*https?:\/\/[^\s/@]+(\/|\?)\S+\s*$/i.test(line);
  async function submitKeys(name = 'text', area = 'main') {
    const field = el(name);
    if (!field.value.trim()) {
      notice(area, {key: area === 'main' ? 'err.noKeys' : 'err.badKey', tone: 'bad'});
      field.focus();
      return false;
    }
    const lines = field.value.split(/\r?\n/);
    const addresses = lines.filter(isSubscription).map(line => line.trim()), other = lines.some(line => line.trim() && !isSubscription(line));
    const known = nodes().length;
    let added = 0, duplicates = 0, skipped = [], unclear = [];
    if (other) {
      // Blank the subscription lines so that reported line numbers match the field.
      const reply = await act('add', {text: lines.map(line => isSubscription(line) ? '' : line).join('\n')});
      added = reply.added || 0;
      duplicates = reply.duplicates || 0;
      skipped = list(reply.skipped);
      // A plain `address:port` does not say what kind of proxy it is, so the service asks the proxy itself.
      if (reply.detecting) {
        const found = await follow(reply.detecting), rest = list(found.unknown);
        added += found.added || 0;
        unclear = rest.filter(item => item.code === 'proxy_kind_needed').map(item => lines[item.line - 1]).filter(Boolean);
        skipped.push(...rest.filter(item => item.code !== 'proxy_kind_needed'));
      }
      // An import link of another application may carry a subscription.
      for (const id of list(reply.subscriptions)) await task('refresh', {id});
    }
    for (const url of addresses) await task('subscribe', {url});
    added = Math.max(added, nodes().length - known);
    if (!added && !duplicates && !addresses.length && !unclear.length) throw fault(skipped[0]?.code || 'invalid_link');
    field.value = '';
    if (unclear.length) return askKind(area, unclear, added);
    const lost = skipped.map(item => [Number.isInteger(item.line) ? 'line' : 'code',
      [item.line, codeText(item.code)].filter(value => value || value === 0).join(' · ')]);
    // A key that most sites go past would not be used, whatever the message says.
    const some = options().mode === 'blocked' && (bypassing() || limited()) || limited(), next = {buttons: [...(some ? [['allSites', allSites]] : []), ...(area === 'main' || running() ? [] : [connectButton()])],
      also: some ? () => ['addedSome', {sites: siteNames(listedSites())}] : null};
    if (skipped.length) notice(area, {key: 'addedPart', values: {count: added, skipped: skipped.length}, rows: lost.slice(0, 50), ...(added || duplicates ? next : {})});
    else notice(area, added ? {key: 'added', values: {count: added}, tone: 'good', ...next} : {key: 'addedDuplicate', ...next});
    renderHero();
    if (area === 'main') el('connect').focus({preventScroll: true});
    return true;
  }
  function placeForm() {
    const home = el(el('hero').hidden ? 'first' : 'later'), form = el('add');
    if (form.parentElement === home) return;
    const focused = form.contains(document.activeElement);
    // A half-typed key must not disappear into a closed disclosure.
    if (!el('hero').hidden && el('text').value) el('more-keys').open = true;
    home.append(form);
    if (focused) el(el('text').value ? 'text' : 'connect').focus({preventScroll: true});
  }

  // ---- Connection -------------------------------------------------------------

  const enabledKeys = () => nodes().filter(item => item.enabled !== false);
  /** Sites that open without any server, chosen earlier. They wait on the main card while there is no key. */
  const bareSites = () => view && 'without_server' in view ? list(view.without_server?.domains) : options().use_desync ? options().domains : [];
  const withoutServer = () => bareSites().length > 0 && !enabledKeys().length;
  const bypassing = () => running() && ('way' in session() ? session().way === 'without_server' : session().mode === 'blocked' && !enabledKeys().length);
  /** Only the listed sites use a key: the rest goes directly, with the address of the reader. */
  const limited = () => nodes().length > 0 && (running() ? !bypassing() && session().mode === 'blocked' : options().mode === 'blocked');
  const listedSites = () => running() && Array.isArray(session().domains) ? session().domains : options().domains;
  const siteNames = sites => quoted(sites.slice(0, 3).join(', ') + (sites.length > 3 ? ' + ' + (sites.length - 3) : ''));
  function allSites() {
    return work('main', () => apply({mode: 'all'}));
  }
  const downloadSize = () => view && !view.core?.installed && !running() && view.core?.download_bytes ? size(view.core.download_bytes) : '';
  /** The size of a download stands on the very button that starts it. */
  const withSize = key => () => {
    const download = downloadSize();
    return !download ? label(key) : key === 'connect' ? label('connectDownload', {size: download}) : label(key) + ' · ' + label('plusDownload', {size: download});
  };
  const connectButton = (changes = {}) => [withSize('connect'), () => connect(changes, true)];
  let wanted = {};
  async function connect(changes = {}, sizeShown = false) {
    if (view && !view.core?.installed && !sizeShown) {
      // Pressed on a button that did not mention the download, so this is only a question.
      notice('main', {key: 'needCore', values: () => ({size: downloadSize() || '—'}), buttons: [connectButton(changes)]});
      showState();
      return false;
    }
    if (mustDirty && !await saveMust()) return false;
    notice('main');
    const mine = flow = {stopped: false, job: null};
    render();
    try {
      await refresh();
      if (el('text').value.trim()) {
        // Text that is no key must not stand in the way of the keys that are already there.
        try { if (!await submitKeys() && !enabledKeys().length) return; } catch (error) { if (!enabledKeys().length) throw error; }
      }
      if (mine.stopped) return;
      // Without a key the listed sites go around the block by themselves. This is not saved as the mode:
      // a key that is added later must serve every site.
      const usable = enabledKeys(), next = {...options(), ...(withoutServer() && {mode: 'blocked', use_desync: true, domains: bareSites(), remember: false}), ...changes};
      if (!usable.length && !(next.use_desync && next.mode === 'blocked' && next.domains.length)) {
        report('main', fault('no_nodes'));
        if (!nodes().length) el('text').focus();
        return;
      }
      if (usable.length && !next.allow_public && usable.every(item => item.source === 'public')) throw fault('consent_required');
      if (!view.core?.installed) {
        wanted = changes;
        try { await task('core.install', {confirm: true}); } catch (error) {
          if (error.code === 'cancelled') throw error;
          el('core-file').hidden = false;
          report('main', error);
          return void notice('main', {...notices.get('main'), buttons: [connectButton(changes)]});
        }
      }
      if (mine.stopped) return;
      stopping = false;
      await act('start', next);
      if (!mine.stopped) {
        // The status line now says it all. Lines that were not recognized stay listed.
        if (notices.get('main')?.key !== 'addedPart') notice('main');
        return true;
      }
      stopping = true;
      await act('stop');
    } catch (error) { report('main', error); } finally {
      flow = null;
      render();
    }
  }
  /** The component from somebody else's hands, when its own download is blocked. */
  function installFromFile() {
    return work('main', async () => {
      const upload = await send(el('core-file-input').files[0], 'core-file');
      try { await task('core.install', {confirm: true, upload}); } catch (error) {
        act('upload.cancel', {upload}).catch(() => {});
        throw error;
      }
      el('core-file-form').reset();
      el('core-file').hidden = true;
      if (nodes().length || withoutServer()) queueMicrotask(() => connect(wanted));
    });
  }
  function recover(keep = false) {
    return work('main', async () => {
      try {
        if (view.dns_recovery) await task('dns.restore');
        if (view.recovery) await task('recover', keep ? {keep: true} : {});
      } catch (error) {
        const last = error.reason || list(view?.events).filter(event => event.code === 'system_proxy_failed').at(-1)?.reason;
        if (last !== 'settings_changed') throw error;
        el('recover-keep').hidden = false;
        notice('main', {key: 'recoverOurs', values: () => ({restore: label('recoverRun')}), tone: 'bad', code: last});
      }
    });
  }
  // ---- A way without a key: the application looks for one by itself ----------------

  const auto = () => view?.auto || {};
  /** Only a newer service can look for a way. A key of the person, or a list of sites from before, needs no search.
      Servers of strangers are no key: most of those from yesterday are gone, and the search begins with the last good one. */
  const findsWay = () => Boolean(view && 'auto' in view) && !enabledKeys().some(item => item.source !== 'public') && !withoutServer();
  const autoWays = {own: 'own', without_server: 'bare', public: 'public', proxies: 'proxies', reserve: 'reserve', tor: 'tor'};
  const autoReasons = {no_nodes: 'nokeys', sites_not_open: 'sites', not_needed: 'needless', whitelist_only: 'closed', tor_missing: 'absent', reserve_empty: 'none',
    no_free_proxies: 'none', consent_required: 'consent', auth: 'refused', timeout: 'silent', no_working_node: 'silent', tor_failed: 'silent',
    tor_bootstrap_timeout: 'silent', public_sources_unavailable: 'silent', no_sources: 'silent', check_failed: 'silent', offline: 'silent'};
  // Kept while the question is open: the same question comes before both buttons.
  let hiding = false;
  /** Another address needs a server, and without a key that is a stranger's one, so the consent comes first. */
  function hideAddress() {
    hiding = true;
    if (options().allow_public || enabledKeys().some(item => item.source !== 'public')) return findWay(options().allow_public);
    return askStrangers();
  }
  function openAuto() {
    hiding = false;
    return auto().asked ? findWay(options().allow_public) : askStrangers();
  }
  function askStrangers() {
    el('find-agree').checked = options().allow_public;
    el('find').hidden = false;
    render();
    el('find-agree').focus({preventScroll: true});
    el('find').scrollIntoView({block: 'center', behavior: 'instant'});
  }
  async function findWay(strangers) {
    if (flow || mustDirty && !await saveMust()) return;
    el('find').hidden = true;
    notice('main');
    const mine = flow = {stopped: false, job: null};
    render();
    showState();
    try {
      await task('auto.start', {allow_public: strangers, ...(hiding && {hide_address: true})});
      if (mine.stopped) await act('stop');
    } catch (error) {
      if (error.code !== 'cancelled' && !view?.core?.installed) el('core-file').hidden = false;
      report('main', error);
    } finally {
      flow = null;
      render();
    }
  }
  function renderAuto() {
    const {steps, running: looking} = auto(), rows = list(steps), first = findsWay() && !running() && !flow && !looking;
    // The question also stays while a connection without another address is on.
    if (!first && !(hiding && session().phase === 'connected' && !flow && !looking)) el('find').hidden = true;
    write(el('find-hint'), label(hiding ? 'auto.hideHint' : 'auto.hint'));
    el('hide-address').hidden = !(session().phase === 'connected' && auto().address_hidden === false && !flow && !looking && el('find').hidden);
    // One thing at a time: the question, or the result of the last search with its next step, or the first choice.
    el('better').hidden = !first || !el('find').hidden || Boolean(auto().code);
    el('connect').hidden = !el('find').hidden && !running();
    write(el('find-run'), withSize('auto.run')());
    // What was tried stays in sight only until something works.
    const show = rows.length && (looking || Boolean(auto().code) && session().phase !== 'connected');
    el('find-steps').hidden = !show;
    const signature = lang + JSON.stringify(rows);
    if (!show || el('find-steps').dataset.signature === signature) return;
    el('find-steps').dataset.signature = signature;
    el('find-steps').replaceChildren(...rows.map(({way, state, code, done, total}) => {
      const line = node('li', state === 'chosen' ? 'ob-done' : state === 'failed' ? 'ob-failed' : state === 'trying' ? 'ob-now' : '');
      const reason = ['failed', 'skipped'].includes(state) && autoReasons[code];
      line.append(node('span', '', label('auto.w.' + (autoWays[way] || 'other'))), node('span', 'hint', label(reason ? 'auto.r.' + reason :
        'auto.s.' + (['trying', 'failed', 'chosen', 'skipped'].includes(state) ? state : 'waiting')) +
        (state === 'trying' && total > 0 ? ' ' + label('progress', {done: Math.min(done || 0, total), total}) : '')));
      return line;
    }));
  }
  async function mainButton() {
    if (!view || failed) return refresh();
    if (working.has('main')) return;
    if (flow) {
      flow.stopped = true;
      if (flow.job && waiters.has(flow.job)) await act('cancel', {job: flow.job}).catch(error => report('main', error));
      return;
    }
    if (auto().running && session().phase !== 'connected') {
      // The page was opened in the middle, or the application looks for another way by itself.
      stopping = true;
      await act('stop').catch(error => report('main', error));
      return;
    }
    if (!running()) return findsWay() && !el('text').value.trim() ? openAuto() : connect({}, true);
    notice('main');
    stopping = true;
    try { await act('stop'); } catch (error) {
      stopping = false;
      report('main', error);
    }
  }
  /** Send one site through the server, whatever the current mode is. */
  function through(host) {
    const current = options(), changes = {};
    if (!nodes().length) return openSection('free');
    const covers = item => host === item || host.endsWith('.' + item);
    if (current.mode === 'blocked' && !current.domains.some(covers)) changes.domains = [...current.domains, host.replace(/^www\./, '')];
    if (current.mode === 'except' && current.direct_domains.some(covers)) {
      changes.direct_domains = current.direct_domains.filter(item => !covers(item));
    }
    return work('why', async () => {
      if (!running()) {
        await connect(changes);
        showState();
      } else {
        if (Object.keys(changes).length) await apply(changes);
        notice('why', {key: 'why.already', tone: 'good'});
      }
    });
  }
  const showState = () => el('state').scrollIntoView({block: 'center', behavior: 'instant'});
  async function useKey(id) {
    await act('select', {id});
    if (running()) return true;
    if (await connect({strategy: 'manual'})) showState();
    return false;
  }

  function renderHero() {
    const {phase: raw, current, ...live} = session();
    const phase = failed ? 'error' : !view ? 'loading' : phases.has(raw) ? raw : running() ? 'checking' : 'stopped';
    // Without a key and without a chosen way there is nothing to connect: the form is the next step.
    el('hero').hidden = Boolean(view) && !('auto' in view) && !nodes().length && !running() && !flow && !withoutServer();
    const usable = enabledKeys().length, bare = bypassing(), some = limited(), address = live.port ? '127.0.0.1:' + live.port : '';
    const saved = options(), sites = siteNames(bare || withoutServer() ? (running() ? listedSites() : bareSites()) : listedSites()), on = phase === 'connected', name = quoted(routeName(current));
    const lost = ['reconnecting', 'blocked'].includes(phase) && !current;
    // `system_proxy` is null while the system still decides, and false once our settings are gone.
    // The service knows what a site in the browser meets right now: our connection, a direct way or nothing.
    const now = live.sites || (live.system_proxy === true ? on ? 'connection' : 'closed' : live.system_proxy === false ? 'direct' : '');
    const appsOnly = on && now === 'direct' && address, direct = now === 'direct' && saved.system_proxy;
    const loading = auto().running && !view.core?.installed || flow && jobs().some(job => job.action === 'core.install' && job.state === 'running');
    const looking = auto().running && !on;
    const title = loading ? 'download' : looking ? 'auto' : on ? bare ? 'bypass' : some ? 'limited' : appsOnly ? 'apps' : 'connected' : phase === 'blocked' && direct ? 'reconnecting' : phase;
    el('hero').dataset.phase = title === 'reconnecting' ? title : looking ? 'checking' : phase;
    write(el('state'), label('phase.' + title));
    const offline = list(view?.events).findLast(event => ['offline', 'online', 'no_node', 'connected', 'switched'].includes(event.code))?.code === 'offline';
    const nowText = now === 'closed' ? label('now.closed') : direct ? label('now.direct') : now === 'direct' && address ? label('now.apps', {address}) : '';
    // Servers that answered and refused the key are not silent, and the network is fine.
    const silent = label(live.code === 'auth' ? 'err.auth' : usable > 1 ? 'note.reconnecting' : 'note.lost');
    const route = !current ? '' : some ? label('note.limited', {name, sites}) :
      live.mode === 'except' && (live.direct_domains || saved.direct_domains).length ? label('note.except', {name, sites: siteNames(live.direct_domains || saved.direct_domains)}) : label('note.server', {name});
    const stranger = live.way === 'public' || (current?.source || nodes().find(item => item.id === current?.id)?.source) === 'public';
    const notes = {
      loading: [], error: [label('note.unknown')], starting: [label(usable ? 'note.wait' : 'note.waitBare')], checking: [label(usable ? 'note.wait' : 'note.waitBare')],
      reconnecting: offline ? [label('note.offline')] : [silent, nowText],
      blocked: [direct ? label('note.lost') : label('note.blocked'), direct && nowText],
      stopped: findsWay() ? [!auto().code && label('note.auto')] : usable ? [label('note.ready', {count: usable}), some && label('note.limitedReady', {sites})] :
        withoutServer() ? [label('note.bareReady', {sites})] : [label('note.noKeys')],
      // A key was added and does not work, so the sites go on without a server.
      connected: bare ? [label('note.bypass', {sites}), live.code && usable && label(errorKeys.get(live.code) || 'err.generic')] : current ? [[route, !some && speed(current.latency_ms)].filter(Boolean).join(' · '), stranger && label('note.public'), fewProxies() && label('proxies.low'),
        live.code === 'sites_not_open' && failedSites().length && label('err.sitesNotOpen', {sites: siteNames(failedSites())})] : []
    };
    // Which of the two ways is on: every program, or those that follow the settings of the system.
    if (on && now === 'connection') notes.connected.push(label(live.device ? 'reach.onDevice' : 'reach.onSystem'));
    // The person asked for the whole computer, and the system refused.
    const refused = appsOnly && saved.system_proxy && label(live.system_proxy_holder === 'gateway' ? 'err.systemBusy' : 'err.system');
    if (looking) notes[phase] = [label('note.looking'), nowText];
    // The sites were tried without any help first, and nothing was in their way.
    const nothingClosed = on && bare && list(auto().steps).some(item => item.state === 'chosen' && item.code === 'already_open');
    if (nothingClosed) notes.connected = [label('auto.open')];
    // Opening is not the same as hiding. Somebody who wanted another address must learn that it is the old one.
    // The text about the way without a server says so already.
    if (on && auto().address_hidden === false && (!bare || nothingClosed)) notes.connected.push(label('auto.ownAddress'));
    write(el('note'), [...notes[phase], refused, appsOnly && label('note.appsOnly', {address})].filter(Boolean)
      .map(text => text.replace(/\.$/, '')).join('. ') + (notes[phase].filter(Boolean).length > 1 || refused ? '.' : ''));
    el('public-mark').hidden = !(on && stranger);
    const button = el('connect'), download = downloadSize();
    const busy = Boolean(flow) || Boolean(looking);
    write(button, busy ? t('common.cancel') : failed ? label('why.again') : running() ? label('disconnect') : withSize('connect')());
    button.classList.toggle('primary', !running() && !busy);
    button.classList.toggle('light', running() || busy);
    button.setAttribute('aria-busy', String(busy));
    el('core-note').hidden = !download || busy || el('hero').hidden || !el('find').hidden;
    write(el('core-note'), download ? label('coreNote', {size: download}) : '');
    el('whole').hidden = !appsOnly;
    // One button for the one thing that keeps the keys from being used.
    el('all-sites').hidden = !some || Boolean(flow);
    el('lost-add').hidden = el('lost-why').hidden = !lost || offline;
    const low = fewProxies();
    el('more-proxies').hidden = !low;

    el('facts').hidden = !running();
    if (running()) {
      const row = nodes().find(item => item.id === current?.id);
      write(el('traffic'), label('traffic', {down: size(live.down), up: size(live.up),
        time: live.since ? span(Date.now() / 1000 - live.since) : span(0)}));
      facts(el('facts-list'), [['address', address], ['server', row && row.server + ':' + row.port],
        ['kind', row?.kind], ['transport', row?.transport], ['security', protection(row)], ['sni', row?.sni],
        ['version', view.core?.version]]);
    }
    el('recover').hidden = view?.recovery !== true && view?.dns_recovery !== true;
    if (view?.core?.installed) el('core-file').hidden = true;
    // Only this very file fits, so a friend must see the whole name and where it lies.
    const {archive, platform, version} = view?.core || {}, exact = /^[\w.-]+$/.test(version || '') && /^[\w-]+$/.test(platform || '');
    write(el('core-file-name'), /^[\w.-]+$/.test(archive || '') ? archive : exact ? `mihomo-${platform}-${version}${platform.startsWith('windows') ? '.zip' : '.gz'}` : '');
    el('core-file-where').hidden = !exact;
    if (exact) el('core-file-link').href = 'https://github.com/MetaCubeX/mihomo/releases/tag/' + version;
    renderAuto();
    // On the first screen a button opens the form, so its closed line would only repeat that button.
    el('more-keys').hidden = el('hero').hidden || !el('better').hidden && !el('more-keys').open;
    write(el('more-keys-summary'), label(nodes().length ? 'addMore' : 'addKey'));
    el('no-key').hidden = el('have-file').hidden = nodes().length > 0 || !el('hero').hidden;
    placeForm();
  }

  // ---- Jobs in progress. Drawn from the state, so a reload keeps them ----------

  const jobKeys = {'core.install': 'install', 'auto.start': 'install', subscribe: 'subscribe', refresh: 'subscribe', test: 'test', diagnose: 'why',
    'whitelist.check': 'why', 'desync.find': 'desync', 'public.collect': 'public', 'warp.register': 'wait', 'cdn.scan': 'scan',
    'server.install': 'server', 'server.remove': 'server', 'server.status': 'server', 'server.preview': 'server', 'server.host_key': 'server', 'entry.act': 'wait', 'entry.answer_task': 'wait', 'handoff.download': 'download',
    'proxies.find': 'wait', 'proxies.use': 'test', 'address.change': 'wait', 'modem.change': 'wait', 'cloud.rotate': 'wait', 'cloud.recover': 'wait'};
  const slots = [...page.querySelectorAll('[data-ob-job]')].map(box => {
    const text = node('span'), bar = node('progress'), stop = button('', () => {
      if (stop.dataset.job) act('cancel', {job: stop.dataset.job}).catch(error => report('main', error));
    });
    box.append(text, bar, stop);
    return {box, text, bar, stop, actions: box.dataset.obJob.split(' ')};
  });
  function renderJobs() {
    for (const {box, text, bar, stop, actions} of slots) {
      // A search has its own list of steps. Only the download inside it is shown as a bar.
      const job = jobs().findLast(item => item.state === 'running' && actions.includes(item.action) && (item.action !== 'auto.start' || !view.core?.installed));
      box.hidden = !job;
      if (!job) continue;
      const total = Number(job.total) || 0, done = Math.max(0, Number(job.done) || 0);
      const amount = ['core.install', 'auto.start'].includes(job.action) ? size : String;
      write(text, label('job.' + (jobKeys[job.action] || 'wait')) +
        (total ? ' ' + label('progress', {done: amount(done), total: amount(total)}) : ''));
      if (total) { bar.max = total; bar.value = Math.min(done, total); } else bar.removeAttribute('value');
      bar.setAttribute('aria-label', label('job.' + (jobKeys[job.action] || 'wait')));
      stop.dataset.job = job.id;
      write(stop, t('common.cancel'));
      stop.hidden = Boolean(flow) && job.action === 'core.install' || job.action === 'auto.start';
    }
  }

  // ---- Which sites ------------------------------------------------------------

  const mode = () => el('routes-form').elements['ob-mode'].value;
  function showDomainFields() {
    el('domains-box').hidden = mode() !== 'blocked';
    el('direct-box').hidden = mode() !== 'except';
  }
  function fillKeys(select, first, chosen) {
    const signature = lang + JSON.stringify([first, nodes().map(item => [item.id, item.name, item.enabled])]);
    if (select.dataset.signature === signature) return;
    if (document.activeElement === select) return;
    const value = chosen ?? select.value;
    select.dataset.signature = signature;
    select.replaceChildren(...first.map(([id, text]) => new Option(text, id)),
      ...nodes().filter(item => item.enabled !== false).map(item => new Option(nameOf(item), item.id)));
    select.value = value;
    if (select.selectedIndex < 0) select.selectedIndex = 0;
  }
  function renderRoutes() {
    const saved = options();
    write(el('routes-now'), view ? label('routes.' + (['all', 'blocked', 'except'].includes(saved.mode) ? saved.mode : 'all')) : '');
    if (opened('routes')) {
      const none = [['', label('chain.none')]];
      fillKeys(el('chain-first'), none, routesDirty ? null : saved.chain[0] || '');
      fillKeys(el('chain-second'), none, routesDirty ? null : saved.chain.at(-1) || '');
    }
    el('chain').hidden = nodes().length < 2;
    el('hide-box').hidden = !('hide_address' in saved);
    el('reach-device').hidden = !('device' in saved) || view?.capabilities?.device === false;
    el('reach-best').hidden = view?.capabilities?.device !== true;
    // The way without a password is on, and this computer can do more.
    el('reach-open').hidden = !(saved.device === false && view?.capabilities?.device === true && session().phase === 'connected' && !bypassing());
    if (routesDirty || !view) return;
    el('routes-form').elements['ob-mode'].value = saved.mode;
    el('domains').value = saved.domains.join('\n');
    el('direct').value = saved.direct_domains.join('\n');
    el('routes-form').elements['ob-reach'].value = saved.device ? 'device' : saved.system_proxy ? 'system' : 'apps';
    el('kill').checked = saved.kill_switch;
    el('strangers').checked = saved.allow_public;
    el('hide').checked = saved.hide_address === true;
    el('use-desync').checked = saved.use_desync;
    el('strategy').value = saved.strategy;
    el('chain-first').value = saved.chain[0] || '';
    el('chain-second').value = saved.chain.at(-1) || '';
    showDomainFields();
  }
  function saveRoutes() {
    const sites = {};
    for (const [field, box] of [['domains', 'domains'], ['direct_domains', 'direct']]) {
      const lines = el(box).value.split(/[\s,;]+/).filter(Boolean);
      const wrong = lines.find(line => !siteName(line));
      if (wrong && !el(box + '-box').hidden) {
        el(box).focus();
        return notice('routes', {key: 'routes.badSite', values: {value: quoted(wrong.slice(0, 80))}, tone: 'bad'});
      }
      // A rule covers subdomains, so `www.` would only narrow it.
      sites[field] = [...new Set(lines.map(line => siteName(line).replace(/^www\./, '')).filter(Boolean))];
    }
    if (mode() === 'blocked' && !sites.domains.length) {
      el('domains').focus();
      return notice('routes', {key: 'routes.needSite', tone: 'bad'});
    }
    const pair = [el('chain-first').value, el('chain-second').value];
    return work('routes', async () => {
      const reach = el('routes-form').elements['ob-reach'].value;
      await apply({mode: mode(), ...sites, system_proxy: reach !== 'apps', ...('device' in options() && {device: reach === 'device'}), kill_switch: el('kill').checked, allow_public: el('strangers').checked,
        ...('hide_address' in options() && {hide_address: el('hide').checked}),
        use_desync: el('use-desync').checked, strategy: el('strategy').value,
        chain: pair[0] && pair[1] && pair[0] !== pair[1] ? pair : []});
      routesDirty = false;
      notice('routes', {key: 'saved', tone: 'good'});
    });
  }

  // ---- My keys ----------------------------------------------------------------

  const testing = () => jobs().some(job => job.action === 'test' && job.state === 'running');
  const latency = item => Number.isFinite(item.last?.latency_ms) ? item.last.latency_ms : Infinity;
  function rank(item) {
    if (item.id === session().current?.id) return 0;
    if (item.enabled === false) return 4;
    return !item.last ? 2 : item.last.ok ? 1 : 3;
  }
  function arrange() {
    const byId = new Map(nodes().map((item, index) => [item.id, {item, index}]));
    if (testing()) {
      // Rows must not jump under the pointer while results are arriving.
      const kept = order.filter(id => byId.has(id)), known = new Set(kept);
      order = [...kept, ...[...byId.keys()].filter(id => !known.has(id))];
    } else {
      order = [...byId.values()].sort((a, b) => rank(a.item) - rank(b.item) ||
        latency(a.item) - latency(b.item) || a.index - b.index).map(entry => entry.item.id);
    }
    return byId;
  }
  function badge(kind, text) { return node('span', 'badge ' + kind, text); }
  function removeKeys(ids, question) {
    if (!window.confirm(question)) return;
    const next = rows.get(ids[0])?.root.nextElementSibling?.querySelector('button');
    return work('keys', async () => {
      await act('remove', {ids});
      (next?.isConnected ? next : el('test-all')).focus({preventScroll: true});
    });
  }

  function makeRow(id) {
    const root = node('li', 'ob-node'), name = node('strong', 'ob-name'), marks = node('span', 'ob-marks');
    const use = node('button', 'button light compact'), more = node('details'), title = node('summary');
    name.dir = 'auto';
    use.type = 'button';
    use.addEventListener('click', () => work('keys', () => useKey(id), 'use'));
    const row = {root, name, marks, use, more, title, item: null, signature: '', body: null};
    more.append(title);
    more.addEventListener('toggle', () => {
      if (more.open && !row.body) {
        row.body = makeBody(row);
        more.append(row.body.box);
        fillBody(row);
      }
    });
    root.append(name, marks, use, more);
    return row;
  }
  function makeBody(row) {
    const box = node('div'), reason = node('p', 'hint'), list = node('dl', 'ob-facts'), actions = node('div', 'ob-actions');
    const id = () => row.item.id;
    const check = button('keys.check', () => work('keys', () => task('test', {ids: [id()]}), 'test'), 'button light compact');
    const toggle = button('turnOff', () => work('keys', () => act('enable', {ids: [id()], enabled: row.item.enabled === false})),
      'button light compact');
    const phone = button('keys.toPhone', () => {
      openSection('phone', 'phone-app');
      fillPhone();
      el('phone-key').value = id();
    }, 'button light compact');
    const route = button('keys.route', () => findRoute(row), 'button light compact');
    const remove = button('keys.remove', () => removeKeys([id()], label('keys.removeOne', {name: nameOf(row.item)})),
      'button light compact');
    const form = node('form', 'ob-inline'), field = node('label'), input = node('input'), save = node('button', 'button light compact');
    const edit = button('keys.rename', () => {
      form.hidden = !form.hidden;
      if (!form.hidden) { input.value = row.item.name || ''; input.focus(); }
    }, 'button light compact');
    form.hidden = true;
    input.type = 'text';
    input.maxLength = 128;
    input.autocomplete = 'off';
    input.dir = 'auto';
    save.type = 'submit';
    save.textContent = label('save');
    field.append(node('span', '', label('keys.newName')), input);
    form.append(field, save);
    form.addEventListener('submit', event => {
      event.preventDefault();
      const value = input.value.trim();
      if (value) work('keys', async () => {
        await act('rename', {id: id(), name: value});
        form.hidden = true;
        edit.focus({preventScroll: true});
      });
    });
    const edges = node('div');
    actions.append(check, edit, toggle, phone, route, remove);
    box.append(reason, list, actions, form, edges);
    return {box, reason, list, toggle, route, edges};
  }
  const routable = item => item.security === 'tls' && ['ws', 'grpc', 'xhttp', 'httpupgrade', 'h2', 'http'].includes(item.transport);
  function fillBody(row) {
    const {item, body} = row;
    const failed = item.last && !item.last.ok;
    body.reason.hidden = !failed;
    const code = item.last?.code === 'dns_not_found' ? 'dns' : item.last?.code;
    write(body.reason, failed ? label(errorKeys.get(code) || 'err.keyFailed') : '');
    facts(body.list, [['kind', item.kind], ['server', item.server && item.server + ':' + item.port], ['transport', item.transport],
      ['security', protection(item)], ['sni', item.sni], ['checked', item.last?.at && moment(item.last.at)],
      ['code', failed && codeText(item.last.code)]]);
    write(body.toggle, label(item.enabled === false ? 'turnOn' : 'turnOff'));
    body.route.hidden = !routable(item);
  }
  function updateRow(row, item) {
    const current = item.id === session().current?.id && running();
    const signature = JSON.stringify([lang, item, current]);
    row.item = item;
    if (row.signature === signature) return;
    row.signature = signature;
    write(row.name, nameOf(item));
    const marks = [];
    if (current) marks.push(badge('pass', label('keys.current')));
    if (item.enabled === false) marks.push(badge('subtle', label('keys.off')));
    else if (!item.last) marks.push(badge('subtle', label('keys.untested')));
    else marks.push(item.last.ok ? badge('pass', speed(item.last.latency_ms) || label('keys.works')) : badge('fail', label('keys.failed')));
    if (item.source === 'public') marks.push(badge('warn', label('keys.public')));
    row.marks.replaceChildren(...marks);
    row.use.hidden = current || item.enabled === false;
    write(row.use, label('keys.use'));
    row.use.setAttribute('aria-label', label('keys.use') + ' · ' + nameOf(item));
    write(row.title, label('details'));
    row.title.setAttribute('aria-label', label('details') + ' · ' + nameOf(item));
    if (row.body) fillBody(row);
  }
  function renderKeys() {
    const byId = arrange(), items = nodes();
    write(el('key-count'), String(items.length));
    if (!opened('keys')) return;
    const query = el('search').value.trim().toLocaleLowerCase(lang);
    const matching = query ? order.filter(id => nameOf(byId.get(id).item).toLocaleLowerCase(lang).includes(query)) : order;
    for (const id of rows.keys()) if (!byId.has(id)) rows.delete(id);
    const shown = matching.slice(0, limit).map(id => {
      if (!rows.has(id)) rows.set(id, makeRow(id));
      const row = rows.get(id);
      updateRow(row, byId.get(id).item);
      return row.root;
    });
    const area = el('nodes');
    if (shown.length !== area.children.length || shown.some((row, index) => row !== area.children[index])) {
      const focused = area.contains(document.activeElement) ? document.activeElement : null;
      area.replaceChildren(...shown);
      if (focused?.isConnected) focused.focus({preventScroll: true});
    }
    el('keys-empty').hidden = items.length > 0;
    el('search').hidden = items.length < 10 && !query;
    el('test-all').hidden = !items.length;
    el('show-more').hidden = matching.length <= limit;
    el('shown').hidden = matching.length > 0 && matching.length <= shown.length && !query;
    write(el('shown'), !items.length ? '' : !matching.length ? label('keys.none') :
      matching.length > shown.length || query ? label('keys.shown', {shown: shown.length, total: matching.length}) : '');
    const bad = items.filter(item => item.last && !item.last.ok).length;
    el('remove-bad').hidden = !bad || testing();
    write(el('remove-bad'), bad ? label('keys.removeBad', {count: bad}) : '');
    el('auto').hidden = !session().selected && (running() && session().strategy || options().strategy) !== 'manual';
    renderSubscriptions();
  }
  let subscriptionSignature = '';
  function renderSubscriptions() {
    const items = list(view?.subscriptions), signature = lang + JSON.stringify(items);
    if (signature === subscriptionSignature) return;
    subscriptionSignature = signature;
    const box = el('subs');
    box.replaceChildren();
    if (!items.length) return;
    box.append(node('h3', '', label('subs.title')));
    for (const item of items) {
      const row = node('div', 'ob-sub'), name = node('strong', 'ob-name', item.host || '—');
      const late = item.expires && item.expires * 1000 < Date.now();
      const text = [label('subs.count', {count: item.count || 0}), item.updated && label('subs.updated', {time: moment(item.updated)}),
        item.total && label('subs.traffic', {used: size(item.used), total: size(item.total)}),
        item.expires && label(late ? 'subs.expired' : 'subs.expires', {date: day(item.expires)})].filter(Boolean).join(' · ');
      const actions = node('div', 'ob-actions');
      const again = button('', () => work('keys', () => task('refresh', {id: item.id}), 'refresh'), 'button light compact');
      again.textContent = t('common.refresh');
      again.setAttribute('aria-label', again.textContent + ' · ' + name.textContent);
      const remove = button('keys.remove', () => {
        if (!window.confirm(label('subs.remove', {host: item.host || ''}))) return;
        work('keys', async () => {
          await act('remove', {subscription: item.id});
          el('test-all').focus({preventScroll: true});
        });
      }, 'button light compact');
      remove.setAttribute('aria-label', remove.textContent + ' · ' + name.textContent);
      actions.append(again, remove);
      row.append(name, node('p', 'hint', text));
      if (item.error || late) row.append(node('p', 'ob-message ob-bad', label(item.error ? 'err.subscription' : 'subs.renew')));
      row.append(actions);
      box.append(row);
    }
  }
  async function findRoute(row) {
    const id = row.item.id;
    await work('keys', async () => {
      let result;
      try { result = await task('cdn.scan', {id, count: 200}); } catch (error) {
        if (error.code !== 'cdn_reveals_name' || !window.confirm(label('keys.reveal'))) throw error.code === 'cdn_reveals_name' ? fault('cancelled') : error;
        result = await task('cdn.scan', {id, count: 200, reveal_name: true});
      }
      const edges = list(result.edges).slice(0, 5);
      if (!edges.length) return notice('keys', {key: 'keys.routeNone'});
      row.body.edges.replaceChildren(node('p', 'hint', label('keys.routeFound')), ...edges.map(edge => {
        const line = node('div', 'ob-actions'), use = button('keys.use', () => work('keys', async () => {
          await act('cdn.apply', {id, address: edge.address});
          row.body.edges.replaceChildren();
          notice('keys', {key: 'saved', tone: 'good'});
        }), 'button light compact');
        use.setAttribute('aria-label', use.textContent + ' · ' + edge.address);
        line.append(node('code', '', edge.address), node('span', 'hint', speed(edge.latency_ms)), use);
        return line;
      }));
    }, 'scan');
  }

  // ---- Why does this site not open --------------------------------------------

  const viaTcp = item => !['quic', 'udp'].includes(item.transport);
  function usableKey(test) {
    return nodes().filter(item => item.enabled !== false && test(item))
      .sort((a, b) => rank(a) - rank(b) || latency(a) - latency(b))[0];
  }
  const pick = test => () => {
    const item = usableKey(test);
    if (!item) return openAdd();
    return work('why', async () => {
      if (await useKey(item.id)) notice('why', switched(item));
    });
  };
  const pickLabel = test => usableKey(test) ? 'a.pick' : 'addKey';
  const waysWithoutKey = ['free.title', () => openSection('free')];
  // One button for each suggestion of the backend: [label, action], and a text of its own where the
  // usual one assumes a server. Null: this advice needs a server that the reader does not have.
  const advice = {
    encrypted_dns: host => enabledKeys().length ? ['a.through', () => through(host)] : ['desync.title', () => tryDesync(host)],
    desync: host => ['desync.title', () => tryDesync(host)],
    use_node: host => enabledKeys().length ? ['a.through', () => through(host)] : [...waysWithoutKey, 'a.noKey'],
    use_tcp_node: () => enabledKeys().length ? [pickLabel(viaTcp), pick(viaTcp)] : null,
    use_reality: () => enabledKeys().length ? [pickLabel(item => item.security === 'reality'), pick(item => item.security === 'reality')] : null,
    cdn_front: () => {
      const item = usableKey(routable);
      if (!item) return null;
      return ['keys.route', () => {
        openSection('keys');
        el('search').value = '';
        limit = Math.max(limit, order.indexOf(item.id) + 1);
        renderKeys();
        const row = rows.get(item.id);
        row.more.open = true;
        row.body ??= makeBody(row);
        row.more.append(row.body.box);
        fillBody(row);
        return findRoute(row);
      }];
    },
    chain: () => nodes().length < 2 ? null : ['a.chainOpen', () => {
      el('routes-more').open = true;
      openSection('routes', 'chain-first');
    }],
    dns_tunnel: () => enabledKeys().length ? ['last.title', () => openSection('tunnel')] : null,
    turn_relay: () => enabledKeys().length ? ['last.title', () => openSection('turn')] : null,
    change_exit_ip: () => enabledKeys().length ? ['ip.title', () => {
      openSection('ip');
      return changeAddress();
    }] : [...waysWithoutKey, 'a.noKeyAddress'],
    wait_retry_after: () => ['why.again', () => diagnose()]
  };
  /** What a reader can really do: no advice twice, and always at least one way out for somebody without a key. */
  function fixesFor(result, host) {
    const seen = new Set();
    const fixes = list(result.advice).filter(item => Object.hasOwn(advice, item?.action)).map(item => ({item, how: advice[item.action](host)}))
      .filter(({how}) => how && !seen.has(how[0] + (how[2] || '')) && seen.add(how[0] + (how[2] || '')));
    if (list(result.advice).length && !fixes.length) fixes.push({item: {action: 'use_node'}, how: advice.use_node(host)});
    return fixes;
  }
  function adviceRow({item, how: [key, run, text]}, primary) {
    const box = node('div', 'ob-fix');
    const wait = item.action === 'wait_retry_after' && item.seconds > 0;
    box.append(node('p', '', wait ? label('a.wait_seconds', {time: span(Math.max(60, item.seconds))}) : label(text || 'a.' + item.action)),
      button(key, run, primary ? 'button primary' : 'button light'));
    return box;
  }
  /** Both the network and an encrypted resolver say that the name does not exist. */
  const noSuchSite = result => ['dns_not_found', 'nxdomain', 'no_such_site'].includes(result.code) || (result.code === 'unknown' &&
    ['nxdomain', 'not_found'].every(word => list(result.evidence).some(item => item?.outcome === word)));
  function renderFinding() {
    const box = el('why-result');
    if (!finding) return box.replaceChildren();
    const {host, result} = finding, absent = noSuchSite(result), code = findings.has(result.code) ? result.code : 'unknown';
    const title = node('h3', '', host), text = node('p', code === 'ok' ? 'ob-message ob-good' : 'ob-message', label(absent ? 'err.noSite' : 'why.' + code));
    title.dir = 'ltr';
    box.replaceChildren(title, ...(typeof result.redirect === 'string' && result.redirect ? [node('p', 'hint', label('why.redirect', {host: quoted(result.redirect)}))] : []), text);
    const low = result.confidence === 'low' || (typeof result.confidence === 'number' && result.confidence < 0.6);
    if (low && !['ok', 'unknown'].includes(code)) box.append(node('p', 'hint', label('why.unsure')));
    const fixes = absent ? [] : fixesFor(result, host);
    if (fixes.length) box.append(adviceRow(fixes[0], true));
    if (fixes.length > 1) {
      const other = node('details');
      other.dataset.toolExclude = '';
      other.append(node('summary', '', label('why.other')), ...fixes.slice(1).map(item => adviceRow(item, false)));
      box.append(other);
    }
    box.append(technical([['code', codeText(result.code)], ['confidence', result.confidence],
      ...list(result.evidence).slice(0, 40).map(item => ['probe', [item?.probe, item?.stage, item?.outcome, item?.target, item?.detail].filter(Boolean).map(String).join(' · ')])]));
  }
  function diagnose() {
    const host = siteName(el('host').value);
    finding = null;
    renderFinding();
    if (!host) {
      el('host').focus();
      return notice('why', {key: 'err.badSite', tone: 'bad'});
    }
    return work('why', async () => {
      finding = {host, result: await task('diagnose', {host})};
      renderFinding();
    });
  }

  // ---- Ways without a key -----------------------------------------------------

  function tryDesync(host) {
    openSection('free', 'desync-host');
    el('desync-host').value = host;
    return findDesync();
  }
  function findDesync() {
    const host = siteName(el('desync-host').value);
    if (!host) {
      el('desync-host').focus();
      return notice('desync', {key: 'err.badSite', tone: 'bad'});
    }
    bypassed = host;
    return work('desync', async () => {
      const result = await task('desync.find', {host});
      // Nothing to work around: say so instead of switching something on.
      if (result.code === 'direct') return notice('desync', {key: 'why.ok', tone: 'good'});
      if (!result.strategy) return notice('desync', {key: 'desync.none', buttons: enabledKeys().length ? [['a.through', () => through(host)]] : [['addKey', openAdd]]});
      await act('desync.start', {strategy: result.strategy});
    });
  }
  /** Send the site around the block for every program, not only for a browser with a proxy address. */
  async function bypassEverywhere() {
    if (nodes().length) return through(bypassed);
    const domains = [...new Set([...bareSites(), bypassed.replace(/^www\./, '')])];
    // Remember the site, not the mode: after a restart the main card can switch this way on again.
    if (!('without_server' in view)) try { await act('save_options', {...options(), use_desync: true, domains}); } catch (error) { return report('desync', error); }
    if (await connect({mode: 'blocked', use_desync: true, domains, system_proxy: true, remember: false}, true)) showState();
  }
  /** Install the component, or explain why not and offer to go on. False: do not go on now. */
  async function needComponent(again) {
    if (view.core?.installed) return true;
    try { await task('core.install', {confirm: true}); } catch (error) {
      if (error.code === 'cancelled') throw error;
      el('core-file').hidden = false;
      report('main', error);
      notice('main', {...notices.get('main'), buttons: [again]});
      return false;
    }
    return true;
  }
  // Search, check and connect are one wish of the person and three steps of the application.
  let proxyStep = 0;
  const proxyJob = action => jobs().findLast(job => job.state === 'running' && job.action === action);
  function connectProxies(search) {
    // The sites above are read by the service itself. This field is for one more, only for this search.
    const text = el('proxies-site').value.trim(), site = siteName(text);
    if (text && !site) {
      el('proxies-site').focus();
      return notice('proxies', {key: 'err.badSite', tone: 'bad'});
    }
    return work('proxies', async () => {
      try {
        if (mustDirty && !await saveMust()) return;
        proxyStep = 1;
        if (!await needComponent([withSize('proxies.run'), () => connectProxies(search)])) return;
        if (search) await task('proxies.find', {consent: true, ...(site && {site})});
        proxyStep = 2;
        const found = await task('proxies.use', {consent: true});
        if (!found.working) throw fault('no_free_proxies');
        proxyStep = 3;
        if (await connect({allow_public: true, mode: 'all', strategy: 'auto', only: 'found'}, true)) showState();
      } finally { proxyStep = 0; }
    });
  }
  function renderReserve() {
    const known = Boolean(view && 'reserve' in view), {count, approved, checked_at: at} = view?.reserve || {};
    el('reserve').hidden = !known;
    write(el('reserve-now'), label(!count ? 'reserve.none' : Number.isInteger(approved) ? 'reserve.both' : 'reserve.saved', {count, approved, date: at ? moment(at) : '—'}));
    el('reserve-run').disabled = working.has('reserve');
    el('handoff-reserve-box').hidden = !count || !options().allow_public;
  }
  const givesReserve = () => el('handoff-reserve').checked && !el('handoff-reserve-box').hidden;
  let ownRows = null;
  async function loadOwnProxies() {
    // Only a service that knows found proxies also gives the rows of "My proxies".
    if (ownRows || !tools().proxies) return;
    ownRows = [];
    ownRows = list((await act('proxies.own').catch(() => ({}))).rows);
    el('mine-list').hidden = !ownRows.length;
    el('mine-rows').replaceChildren(new Option(label('mine.all', {count: ownRows.length}), ''), ...ownRows.map(row => new Option(row.proxy, row.id)));
  }
  function useOwnProxies() {
    const chosen = el('mine-rows').value, ids = (chosen ? [chosen] : ownRows.slice(0, 200).map(row => row.id)).map(String);
    return work('mine-proxy', async () => {
      if (!await needComponent([withSize('mine.use'), useOwnProxies])) return;
      const found = await task('proxies.use', {consent: true, source: 'own', ids});
      if (!found.working) throw fault('no_working_node');
      if (await connect({mode: 'all', strategy: 'auto', only: 'own'}, true)) showState();
    });
  }
  /** Few of the found proxies still work, and the connection depends on them. */
  const fewProxies = () => running() && (tools().proxies?.low ?? list(view?.events).some(event => event.code === 'proxies_running_low' && event.at >= (session().since || 0)));
  function renderProxies() {
    const known = tools().proxies || {}, usable = Number(known.usable) || 0, busy = working.has('proxies') || Boolean(known.finding);
    const agreed = el('proxies-agree').checked, session_ = session(), current = nodes().find(item => item.id === session_.current?.id);
    el('proxies-run').disabled = !agreed || busy;
    write(el('proxies-run'), withSize('proxies.run')());
    write(el('mine-use'), withSize('mine.use')());
    el('proxies-reuse').hidden = !usable || busy;
    el('proxies-reuse').disabled = !agreed;
    write(el('proxies-reuse'), label('proxies.reuse', {count: usable}));
    el('proxies-clear').hidden = !usable || busy;
    write(el('proxies-sites'), mustOpen().length ? label('must.used', {sites: siteNames(mustOpen())}) : '');
    write(el('proxies-known'), usable && known.checked_at ? label('proxies.checked', {count: usable, time: moment(known.checked_at)}) : '');
    const finding = proxyJob('proxies.find'), using = proxyJob('proxies.use'), counted = [using, finding].find(job => Number(job?.total) > 0);
    // The steps follow the jobs, so that a page opened in the middle shows the same.
    const step = using || (finding && counted) ? 2 : finding ? 1 : proxyStep;
    const done = !busy && !proxyStep && phases.has(session_.phase) && session_.phase === 'connected' && current?.source === 'public';
    el('proxies-steps').hidden = !step;
    for (const [at, item] of [...el('proxies-steps').children].entries()) {
      item.toggleAttribute('aria-current', at + 1 === step);
      item.className = at + 1 < step ? 'ob-done' : at + 1 === step ? 'ob-now' : '';
    }
    write(el('proxies-count'), counted ? label('proxies.s.counted', {done: Math.min(counted.done || 0, counted.total), total: counted.total}) : label('proxies.s.check'));
    const place = !done ? '' : current.country && /^[A-Za-z]{2}$/.test(current.country) ? new Intl.DisplayNames([lang], {type: 'region'}).of(current.country.toUpperCase()) : current.server;
    write(el('proxies-now'), done && Number(known.used) > 0 ? label('proxies.through', {place: quoted(place)}) : '');
  }
  function toolNotice(area, on, content) {
    // A running tool describes itself; an error of the last action stays visible.
    const shown = notices.get(area);
    if (on && !shown) notice(area, {...content, tool: true});
    else if (!on && shown?.tool) notice(area);
  }
  function openLink(link) {
    if (!/^(tg:\/\/proxy\?|https:\/\/t\.me\/proxy\?)/.test(link)) throw fault('invalid_link');
    const anchor = document.createElement('a');
    anchor.href = link;
    if (link.startsWith('https:')) { anchor.target = '_blank'; anchor.rel = 'noopener noreferrer'; }
    anchor.click();
  }
  async function telegram() {
    if (telegramLink) return openLink(telegramLink);
    const reply = await act('telegram.start');
    telegramLink = typeof reply.link === 'string' ? reply.link : '';
    notice('tg', {key: 'tg.on', tone: 'good', tool: true});
  }
  async function copy(area, text, key = 'copied') {
    try {
      await navigator.clipboard.writeText(text);
      notice(area, {key, tone: 'good'});
    } catch { notice(area, {key: 'copyFailed', tone: 'bad'}); }
  }
  function renderTools() {
    const {desync = {}, telegram: tg = {}, tor = {}, sharing = {}} = tools();
    const address = desync.running && desync.port ? '127.0.0.1:' + desync.port : '';
    const whole = bypassing() && session().system_proxy === true;
    if (notices.get('desync')?.tool && notices.get('desync').key !== (whole ? 'desync.whole' : 'desync.on')) notice('desync');
    toolNotice('desync', whole || Boolean(address), whole ? {key: 'desync.whole', tone: 'good'} : {key: 'desync.on', values: {address}, tone: 'good',
      buttons: bypassed ? [[withSize('reach.use'), bypassEverywhere]] : []});
    el('desync-copy').hidden = !address;
    el('desync-stop').hidden = !desync.running;
    write(el('tg-open'), label(tg.running ? 'tg.open' : 'tg.start'));
    el('tg-copy').hidden = !tg.running || !telegramLink;
    el('tg-stop').hidden = !tg.running;
    if (!tg.running && view && !working.has('tg')) telegramLink = '';
    toolNotice('tg', Boolean(tg.running), {key: 'tg.on', tone: 'good'});
    el('tor-missing').hidden = !view || tor.available !== false;
    el('tor-form').hidden = tor.available === false || Boolean(tor.running);
    el('tor-stop').hidden = !tor.running;
    const percent = Math.min(100, Math.max(0, Number(tor.progress) || 0)), ready = tor.running && percent >= 100;
    el('tor-progress').hidden = !tor.running || ready;
    el('tor-progress').value = percent;
    toolNotice('tor', Boolean(ready), {key: 'tor.on', tone: 'good'});
    el('public-remove').hidden = !nodes().some(item => item.source === 'public');
    el('help-stop').hidden = !sharing.running;
    el('help-form').hidden = Boolean(sharing.running);
    if (sharing.running) el('help-review').hidden = true;
    // An invitation dies together with any guest in it.
    const present = new Set(list(sharing.list).map(guest => guest.id));
    if (view && !working.has('help') && (!sharing.running || invited.some(id => !present.has(id)) || list(sharing.revoked).some(guest => invited.includes(guest.id)))) { invitation = ''; invited = []; }
    const nobody = sharing.running === true && !sharing.guests;
    el('help-again').hidden = !nobody && !(sharing.running && list(sharing.revoked).length);
    el('help-copy').hidden = !invitation;
    renderGuests(list(sharing.list));
    write(el('help-now'), sharing.running ? nobody ? label('help.nobody') : label('help.on', {guests: sharing.guests || 0, used: size(sharing.used)}) : '');
  }
  function renderGuests(guests) {
    const area = el('help-list'), signature = lang + JSON.stringify(guests);
    if (area.dataset.signature === signature) return;
    area.dataset.signature = signature;
    area.replaceChildren(...guests.map(guest => {
      const line = node('li', 'ob-guest'), name = node('strong', 'ob-name', named(guest.name) || '—');
      const invite = button('help.copy', () => work('help', async () => {
        await copy('help', (await act('sharing.invite', {guest: guest.id})).invite || '', 'help.inviteHint');
      }), 'button light compact');
      const off = button('turnOff', () => work('help', () => act('sharing.revoke', {guest: guest.id})), 'button light compact');
      for (const item of [invite, off]) item.setAttribute('aria-label', item.textContent + ' · ' + name.textContent);
      line.append(name, node('span', 'hint', size(guest.used)), invite, off);
      if (guest.outdated) line.append(node('p', 'hint', label('help.outdated')));
      return line;
    }));
  }
  function countries() {
    const names = new Intl.DisplayNames([lang], {type: 'region'});
    for (const select of [el('tor-country'), el('psiphon-region')]) {
      const {value} = select;
      select.replaceChildren(new Option(label('tor.any'), ''), ...['AT', 'CA', 'CH', 'CZ', 'DE', 'FI', 'FR', 'GB', 'NL', 'NO', 'PL', 'RO', 'SE', 'US']
        .map(code => new Option(names.of(code), code)));
      select.value = value;
    }
  }

  // ---- Change the address -----------------------------------------------------

  function nextAddress() {
    const now = nodes().find(item => item.id === session().current?.id);
    const others = nodes().filter(item => item.enabled !== false && item.id !== now?.id && item.server !== now?.server &&
      item.last?.ok !== false && (item.source !== 'public' || options().allow_public));
    others.sort((a, b) => visited.lastIndexOf(a.id) - visited.lastIndexOf(b.id) || rank(a) - rank(b) || latency(a) - latency(b));
    return others[0];
  }
  const switched = item => limited() ? {key: 'ip.doneSome', values: () => ({name: quoted(routeName(item)), sites: siteNames(listedSites())})} :
    {key: 'ip.done', values: () => ({name: quoted(routeName(item))}), tone: 'good'};
  function changeAddress() {
    // Without a server sites see the reader's own address, and connecting again would not change that.
    if (!enabledKeys().length) return notice('ip', {key: 'ip.noKeys', buttons: [['addKey', openAdd], waysWithoutKey]});
    if (!running() || !session().current) return notice('ip', {key: 'ip.off', buttons: [connectButton()]});
    const next = nextAddress();
    if (!next) return notice('ip', {key: 'ip.none', buttons: [['addKey', openAdd]]});
    return work('ip', async () => {
      if (session().current?.id) visited.push(session().current.id);
      await act('select', {id: next.id});
      visited.push(next.id);
      notice('ip', switched(next));
    });
  }

  // ---- Phone ------------------------------------------------------------------

  function hideCode() {
    shared = null;
    el('phone-result').hidden = true;
    el('phone-qr').hidden = true;
    el('phone-qr').removeAttribute('src');
  }
  const chosenClient = () => list(clients).find(item => item.id === el('phone-app').value);
  function clientChanged() {
    hideCode();
    const app = chosenClient(), url = app?.install_url, link = el('phone-install');
    link.hidden = typeof url !== 'string' || !url.startsWith('https://');
    if (link.hidden) link.removeAttribute('href');
    else link.href = url;
    el('phone-store').hidden = app?.platform !== 'ios' || isKaring(app);
  }
  async function loadClients() {
    if (clients || working.has('phone')) return;
    await work('phone', async () => {
      clients = list((await act('share.clients')).clients);
      const platforms = [['ios', 'iPhone'], ['android', 'Android'], ['desktop', label('phone.computer')]];
      // Our own application is the shortest way, so its system comes first.
      platforms.sort(([a], [b]) => clients.some(item => isOwnApp(item) && item.platform === b) - clients.some(item => isOwnApp(item) && item.platform === a));
      el('phone-app').replaceChildren(...platforms.map(([id, title]) => {
        const group = node('optgroup');
        group.label = title;
        // The one free iPhone app that the Russian App Store still has comes first.
        group.append(...clients.filter(item => item.platform === id).sort((a, b) => isOwnApp(b) - isOwnApp(a) || (id === 'ios' ? isKaring(b) - isKaring(a) : 0)).map(item => new Option(item.name, item.id)));
        return group;
      }).filter(group => group.childElementCount));
      clientChanged();
    });
  }
  const workingKeys = () => nodes().filter(item => item.enabled !== false && item.last?.ok).map(item => item.id);
  function fillPhone() {
    const good = workingKeys();
    fillKeys(el('phone-key'), good.length > 1 ? [['*', label('phone.all', {count: good.length})]] : [],
      el('phone-key').value || session().current?.id || nodes()[0]?.id);
  }
  function showCode() {
    const app = chosenClient(), choice = el('phone-key').value, ids = choice === '*' ? workingKeys() : [choice];
    const withReserve = isOwnApp(app) && Boolean(view.reserve?.count) && options().allow_public;
    if (!withReserve && (!nodes().length || !ids[0])) return report('phone', fault('no_nodes'));
    if (!app) return report('phone', fault('unknown_client'));
    hideCode();
    return work('phone', async () => {
      // Only our own application takes the reserve as well.
      const own = isOwnApp(app), reply = await act('share', {ids: ids.filter(Boolean), client: app.id, ...(withReserve && {reserve: true})}), codes = list(reply.codes);
      const skipped = list(reply.skipped), links = list(reply.links).filter(link => typeof link === 'string');
      const file = reply.file?.content ? reply.file : null, plain = file && file.encoding !== 'base64' ? file.content : '';
      // A computer cannot scan its own screen, so it gets the text.
      const desk = app.platform === 'desktop', drawn = !desk && (codes.length > 0 || typeof reply.qr_svg === 'string' && reply.qr_svg.trim());
      // Without a code the settings themselves can travel as text.
      shared = {text: links.join('\n') || reply.deeplink || (drawn ? '' : plain), file};
      if (!shared.text && !shared.file && !reply.qr_svg && !codes.length) throw fault(skipped[0]?.code || 'unsupported_node');
      const isSvg = svg => typeof svg === 'string' && /^\s*<(svg|\?xml)/.test(svg);
      const drawing = isSvg(codes[0] ?? reply.qr_svg), get = !desk && isSvg(app.install_qr), image = el('phone-qr');
      const draw = svg => { image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); };
      image.hidden = !drawing || desk;
      image.alt = label('phone.alt');
      if (drawing && !desk) draw(codes[0] ?? reply.qr_svg);
      // Many keys need several codes. They change by hand, so that a slow camera keeps up.
      let at = 0;
      const turn = step => {
        at = (at + step + codes.length) % codes.length;
        draw(codes[at]);
        write(el('phone-place'), label('handoff.place', {number: at + 1, total: codes.length}));
      };
      el('phone-turn').hidden = codes.length < 2;
      el('phone-previous').onclick = () => turn(-1);
      el('phone-next').onclick = () => turn(1);
      if (codes.length > 1) turn(0);
      el('phone-get').hidden = !get;
      el('phone-get').replaceChildren(...(get ? [node('p', '', '1. ' + label('phone.get', {app: quoted(app.name)})), picture(app.install_qr, label('phone.getAlt', {app: quoted(app.name)}))] : []));
      write(el('phone-last'), get && drawing ? '3. ' + label(own ? 'phone.press' : 'phone.s.connect', {app: quoted(app.name)}) : '');
      write(el('phone-step'), desk ? label('phone.desk', {app: quoted(app.name)}) : (get ? '2. ' : '') + (drawing ? label('phone.scan', {app: quoted(app.name)}) : label('phone.noQr')));
      const steps = desk ? [label('phone.s.deskCopy'), label('phone.s.' + (links.length || reply.deeplink ? 'paste' : 'any'), {app: quoted(app.name)})] : drawing ? [] : phoneSteps(app, links.length > 0 || Boolean(reply.deeplink));
      el('phone-steps').replaceChildren(...steps.map(text => node('li', '', text)));
      el('phone-copy').hidden = !shared.text;
      el('phone-copy').textContent = label(links.length || reply.deeplink ? 'copyLink' : 'phone.copyText');
      el('phone-file').hidden = !shared.file;
      el('phone-result').hidden = false;
      if (skipped.length) notice('phone', {key: 'phone.skipped', values: {count: skipped.length},
        rows: skipped.slice(0, 20).map(item => ['key', [nameOf(nodes().find(row => row.id === item.id)), codeText(item.code)].join(' · ')])});
    });
  }
  const isOwnApp = app => app?.id.split('@')[0] === 'workbench-vpn';
  const isKaring = app => app.id.split('@')[0] === 'karing';
  /** What to press when the keys cannot be scanned. The names of Karing's buttons come from its own translations. */
  function phoneSteps(app, asLink) {
    const values = {app: quoted(app.name)}, there = isKaring(app) ? ['karing', 'karingName'] : [asLink ? 'paste' : 'any'];
    return ['send', 'copyThere', ...there, 'connect', ...(isKaring(app) ? ['karingFile'] : [])].map(key => label('phone.s.' + key, values));
  }
  function saveFile({name, content, encoding}) {
    const body = encoding === 'base64' ? Uint8Array.from(atob(content), sign => sign.charCodeAt(0)) : content;
    const url = URL.createObjectURL(new Blob([body], {type: 'application/octet-stream'})), anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = String(name || 'workbench.txt').replace(/[^\w.-]+/g, '_').slice(0, 80);
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  // ---- Help someone close, and an own server ------------------------------------

  function forgetHelp() {
    helpConfirm = '';
    el('help-review').hidden = true;
    el('help-agree').checked = false;
    el('help-start').disabled = true;
  }
  // The text above the form already says these. Anything else asks to read the details.
  const explained = new Set(['you_answer_for_guests', 'provider_terms', 'computer_must_stay_on', 'router_rule',
    'traffic_counts_twice', 'system_firewall_prompt', 'destinations_not_recorded']);
  function previewHelp() {
    forgetHelp();
    return work('help', async () => {
      const count = Number(el('help-guests').value);
      // The guest sees these names in an own application, so they are in the language of this page.
      const names = Array.from({length: Math.min(20, Math.max(0, count))}, (_, at) => label('name.guest', {number: at + 1}));
      const reply = await act('sharing.preview', {limit_mb: Number(el('help-limit').value), days: Number(el('help-days').value),
        guests: count, ...(remembers() && {title: label('name.friend'), names})});
      helpConfirm = reply.confirm;
      const ports = list(reply.ports).map(port => String(port?.port ?? port)), codes = list(reply.warnings).map(codeText).filter(Boolean);
const router = list(reply.router).map(String), computer = list(reply.computer).map(String);
      write(el('help-ports'), !ports.length ? label('help.noPorts') : !router.length && !computer.length ? label('help.ports', {ports: ports.join(', ')}) :
        [computer.length && label('help.computer', {ports: computer.join(', ')}), router.length && label('help.router', {ports: router.join(', ')})].filter(Boolean).join(' '));
      el('help-warnings').replaceChildren(...codes.filter(code => errorKeys.has(code)).map(code => node('li', '', label(errorKeys.get(code)))));
      const other = codes.filter(code => !errorKeys.has(code) && !explained.has(code));
      if (other.length) notice('help', {key: 'help.checkMore', rows: other.map(code => ['code', code])});
      el('help-review').hidden = false;
      el('help-agree').focus({preventScroll: true});
    });
  }
  function forgetOwn() {
    ownConfirm = '';
    el('own-review').hidden = true;
  }
  function previewOwn() {
    forgetOwn();
    const domain = el('own-domain').value.trim();
    return work('own', async () => {
      const host = el('own-host').value.trim(), port = Number(el('own-port').value);
      let key = el('own-host-key').value.trim(), fingerprint = '';
      if (!key) ({host_key: key, fingerprint} = await task('server.host_key', {host, ssh_port: port}));
      const reply = await task('server.preview', {host, user: el('own-user').value.trim(),
        ssh_port: port, identity: el('own-identity').value.trim(), host_key: key,
        cover: siteName(el('own-cover').value) || el('own-cover').value.trim(), ...(domain && {domain: siteName(domain) || domain}),
        hysteria: el('own-extra').checked});
      // A preview that outlived its request has lost the confirmation, which never enters the shared state.
      if (!reply.confirm) throw fault('timeout');
      ownConfirm = reply.confirm;
      fingerprint = reply.fingerprint || fingerprint;
      write(el('own-compare'), fingerprint ? label('own.compare', {fingerprint}) : '');
      el('own-changes').replaceChildren(...changeRows(reply.details || reply.changes));
      el('own-review').hidden = false;
      el('own-install').focus({preventScroll: true});
    });
  }

  // ---- Encrypted DNS: one switch, and nothing changes before the preview is confirmed ----

  let dns = null, dnsConfirm = '';
  function renderDns() {
    const state = dns?.state || 'off', toggle = el('dns-switch');
    // `waiting_for_user` belongs to a change that only the system settings can finish: until the profile
    // is installed nothing is on, and until it is removed nothing is off.
    const installing = state === 'waiting_for_user' && dns.removing === false;
    toggle.checked = ['on', 'changed', 'waiting_for_user', 'working'].includes(state) && !installing;
    toggle.setAttribute('aria-busy', String(working.has('dns')));
    el('dns-restore').hidden = !['changed', 'recovery'].includes(state) && !installing;
  }
  function closeDnsReview() {
    dnsConfirm = '';
    el('dns-review').hidden = true;
  }
  async function readDns(after = '') {
    dns = await task('dns.status');
    // The profile stays in use until the person removes it, also after a restart of the application.
    const removing = dns.removing ?? after === 'off';
    const key = {waiting_for_user: removing ? 'dns.removeInSettings' : 'dns.confirmInSettings', on: after === 'off' && 'dns.removeInSettings', changed: 'dns.changed',
      recovery: 'dns.recovery'}[dns.state] || (after && 'dns.' + after);
    if (key) notice('dns', {key, tone: ['changed', 'recovery'].includes(dns.state) ? 'bad' : dns.state === 'waiting_for_user' || key === 'dns.removeInSettings' ? '' : 'good'});
    renderDns();
  }
  function switchDns() {
    const on = el('dns-switch').checked;
    renderDns();                                    // The switch follows the computer, not the click.
    closeDnsReview();
    if (!on) return work('dns', async () => {
      await task('dns.restore');
      await readDns('off');
    });
    return work('dns', async () => {
      const plan = await task('dns.preview');
      if (!plan.confirm) throw fault('timeout');
      dnsConfirm = plan.confirm;
      write(el('dns-name'), label('dns.name', {name: quoted(plan.choice?.name || '')}));
      const notes = list(plan.notes).filter(code => ['confirm_in_settings', 'lasts_while_running', 'stays_after_restart',
        'this_connection_only'].includes(code)).map(code => 'dns.note.' + code);
      if (plan.admin) notes.push('dns.note.admin');
      el('dns-notes').replaceChildren(...notes.map(key => node('li', '', label(key))));
      el('dns-commands').replaceChildren(technical([...list(plan.commands).map(text => ['command', text]),
        ...list(plan.choice?.addresses).map(text => ['resolver', text])]));
      el('dns-review').hidden = false;
      el('dns-apply').focus({preventScroll: true});
    });
  }

  // ---- What a server change does, in the words of the reader ------------------

  const changes = new Set(['create_user', 'install_core', 'backup', 'replace', 'create', 'enable_service', 'start_service',
    'restart_service', 'firewall']);
  function changeText(row) {
    if (typeof row === 'string') return row;
    const code = row?.action || row?.code, values = {...row?.params, ...row};
    if (!changes.has(code)) return String(row?.text || code || '');
    const detail = values.command || values.path || values.name || '';
    return [label('change.' + code), detail, list(values.ports).join(', ')].filter(Boolean).join(' · ');
  }
  const changeRows = rows => list(rows).map(row => node('li', '', changeText(row)));

  // ---- An entry for networks with a list of allowed sites. One step at a time ------

  const entryStages = {check_network: 1, need_exit: 2, owner_identified: 3, choose_hosting: 4, address_check: 5, address_rejected: 5,
    address_passed: 6, install_entry: 6, verify_chain: 7, ready: 7, degraded: 7};
  const entryCodes = new Set(('network_not_checked entry_not_needed whitelist_off network_unclear offline exit_needed owner_identified ' +
    'choose_hosting address_not_checked whitelist_off_now server_silent greeting_lost address_silent entry_blocked address_passed ' +
    'address_answers compare_fingerprint review_needed review_changes chain_not_checked check_from_limited_network entry_passes ' +
    'chain_works entry_down exit_down name_rejected ready waiting_for_phone').split(' '));
  const entryTodo = new Set(('connect_hotspot turn_off_vpn send_task_privately rent_by_the_hour paste_ssh_key copy_address ' +
    'get_new_before_delete use_ordinary_network open_port_in_panel open_a_site_on_the_phone ordinary_key_is_enough ' +
    'check_server_in_panel replace_exit').split(' '));
  const entryButtons = new Set(('check_by_computer check_by_phone check_by_friend prepare_anyway add_exit i_understand address_is_ready ' +
    'another_address another_hosting begin_installation look_at_server it_is_the_same show_changes install answer back connect ' +
    'change_name').split(' '));
  const entryWarnings = new Set(['exit_is_public', 'exit_not_verified', 'exit_looks_local', 'clock_skew', 'firewall_failed',
    'private_networks_open', 'name_not_tried_here', 'name_not_listed']);
  let entry = null, typed = {};

  function pressEntry(step, values, trigger) {
    return work('entry', async () => {
      if (step === 'connect') {
        await act('entry.use');
        if (await connect()) showState();
        return;
      }
      entry = await task('entry.act', {step, values});
      typed = entry.problem ? values : {};
      renderEntry();
      const target = entry.problem ? trigger : el('entry-body').querySelector('h3');
      if (target?.isConnected) target.focus({preventScroll: true});
      if (!entry.problem) el('entry').scrollIntoView({block: 'start', behavior: 'instant'});
    });
  }
  function entryField(need, button, screen) {
    const field = node('label'), text = node('span', '', label('entry.f.' + need));
    let input;
    if (need === 'provider') {
      input = node('select');
      input.append(new Option(label('entry.otherProvider'), ''), ...list(screen.data?.hostings).map(item => new Option(item.name, item.id)));
    } else if (need === 'text' || need === 'link') {
      input = node('textarea');
      input.rows = 3;
      input.spellcheck = false;
    } else {
      input = node('input');
      input.type = need === 'port' ? 'number' : 'text';
      if (need === 'port') { input.min = 1; input.max = 65535; }
      if (need === 'price') input.inputMode = 'decimal';
      input.value = button.values?.[need] ?? '';
    }
    // A refused form keeps the answers. A pasted key is never put back.
    if (need !== 'link' && need !== 'text' && typed[need] !== undefined) input.value = typed[need];
    input.name = need;
    input.autocomplete = 'off';
    input.required = !['provider', 'price', 'link'].includes(need);
    field.append(text, input);
    return field;
  }
  /** The form of a button that needs an answer, or the button alone. */
  function entryAction(button, screen, primary) {
    // The list is already on screen there, so the same button only reads it again.
    const name = screen.code === 'review_changes' && button.label === 'show_changes' ? t('common.refresh') :
      label(entryButtons.has(button.label) ? 'entry.b.' + button.label : 'why.again');
    const needs = list(button.needs), cls = primary ? 'button primary' : 'button light';
    const run = node('button', cls, name);
    run.type = needs.length ? 'submit' : 'button';
    if (!needs.length) {
      run.addEventListener('click', () => pressEntry(button.action, {...button.values}, run));
      return run;
    }
    const form = node('form');
    form.append(...needs.map(need => entryField(need, button, screen)));
    if (needs.includes('link')) {
      const own = nodes().filter(item => item.source !== 'public'), choice = node('label'), select = node('select');
      select.name = 'id';
      select.append(new Option(label('entry.pasteLink'), ''), ...own.map(item => new Option(nameOf(item), item.id)));
      choice.append(node('span', '', label('entry.chooseKey')), select);
      const pasted = form.elements.link.closest('label');
      select.addEventListener('change', () => { pasted.hidden = Boolean(select.value); });
      if (own.length) form.prepend(choice);
    }
    form.addEventListener('submit', event => {
      event.preventDefault();
      const values = {...button.values};
      for (const need of needs) {
        const value = form.elements[need].value.trim();
        if (value) values[need] = need === 'port' ? Number(value) : value;
        else if (['provider', 'price', 'link'].includes(need)) delete values[need];
      }
      if (form.elements.id?.value) { values.id = form.elements.id.value; delete values.link; }
      else if (needs.includes('link') && !values.link) return form.elements.link.focus();
      pressEntry(button.action, values, run).then(() => { if (form.elements.link && !entry?.problem) form.elements.link.value = ''; });
    });
    const actions = node('div', 'ob-actions');
    actions.append(run);
    form.append(actions);
    return form;
  }
  function copyLine(text, key) {
    const box = node('div', 'ob-copy'), code = node('code', '', text);
    code.dir = 'ltr';
    box.append(code, button(key, () => copy('entry', text), 'button light compact'));
    return box;
  }
  function picture(svg, alt) {
    const image = node('img', 'ob-code');
    image.alt = alt;
    if (typeof svg === 'string' && /^\s*<(svg|\?xml)/.test(svg)) image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    else image.hidden = true;
    return image;
  }
  /** A list only gives a hint. Whether an address opens is known after a check in this network. */
  function addressFacts(screen) {
    const {data} = screen, listed = data.listed?.hint || '', date = data.listed?.date || '';
    const box = node('div', 'ob-evidence');
    const add = (cls, title, mark, text) => {
      const line = node('div', cls);
      line.append(node('b', '', title), node('span', 'badge ' + mark, text));
      box.append(line);
    };
    const known = listed.startsWith('listed_') ? 'listedYes' : listed === 'withdrawn' ? 'listedWithdrawn' : 'listedNo';
    add('ob-hinted', label('entry.listed'), 'subtle', label('entry.' + known, {date: plainDay(date)}));
    const time = data.at ? moment(data.at) : '';
    const where = label(data.vantage && data.vantage !== 'computer' ? 'entry.opensThere' : 'entry.opens');
    if (screen.state === 'address_rejected') add('ob-proven', where, 'fail', label('entry.opensNo', {time}));
    else if (screen.state === 'address_passed') add('ob-proven', where, 'pass', label('entry.opensYes', {time}));
    else add('ob-proven', label('entry.opens'), 'subtle', label('entry.opensUnknown'));
    return box;
  }
  function entryData(screen) {
    const {state, data = {}} = screen, parts = [];
    if (data.task) {
      parts.push(picture(data.task.qr_svg, label('entry.taskAlt')), node('p', 'hint', label('entry.until', {time: moment(data.task.until)})),
        button('copyLink', () => copy('entry', data.task.link)));
      return parts;
    }
    if (data.address && data.listed) parts.push(node('p', 'ob-address', data.address), addressFacts(screen));
    if (state === 'choose_hosting') {
      parts.push(node('p', 'hint', label('entry.hostings', {date: plainDay(data.lists_date)})));
      const places = node('ul', 'ob-nodes');
      places.append(...list(data.hostings).slice(0, 6).map(item => {
        const line = node('li', 'ob-guest'), name = node('strong', 'ob-name', item.name || item.id);
        line.append(name);
        if (/^[a-z0-9.-]+\.[a-z]{2,}$/.test(item.site || '')) {
          const link = node('a', 'button light compact', label('entry.site'));
          Object.assign(link, {href: 'https://' + item.site + '/', target: '_blank', rel: 'noopener noreferrer'});
          link.setAttribute('aria-label', link.textContent + ' · ' + name.textContent);
          line.append(link);
        }
        return line;
      }));
      parts.push(places);
    }
    if (data.ssh_key && state === 'choose_hosting') parts.push(node('p', '', label('entry.sshKey')), copyLine(data.ssh_key, 'entry.copyKey'));
    if (screen.code === 'compare_fingerprint') parts.push(copyLine(data.fingerprint, 'entry.copyFingerprint'));
    if (list(data.changes).length) {
      const rows = node('ul');
      rows.append(...changeRows(data.changes));
      parts.push(node('p', '', label('own.changes')), rows);
    }
    if (data.tries?.count) parts.push(node('p', 'hint', label('entry.tries', {count: data.tries.count}) +
      (data.tries.spent ? ' · ' + label('entry.spent', {sum: data.tries.spent}) : '')));
    if (state === 'ready') parts.push(node('p', 'hint', label(data.proof === 'one_network' ? 'entry.proofOne' : 'entry.proofTwo')));
    return parts;
  }
  function renderEntry() {
    const box = el('entry-body'), screen = entry;
    if (!screen) return box.replaceChildren();
    const stage = entryStages[screen.state] || 1, steps = 7, bar = node('progress');
    const title = node('h3', '', label('entry.stage' + stage)), progress = node('div', 'ob-steps');
    const place = label('entry.step', {step: stage, steps});
    title.tabIndex = -1;
    bar.max = steps;
    bar.value = screen.state === 'ready' ? steps : stage - 1;
    bar.setAttribute('aria-label', place);
    progress.append(node('span', 'hint', place), bar);
    // Without a sure answer the address may simply be switched off, which is cheaper to fix.
    const words = screen.code === 'address_silent' && screen.data?.certain === false ? 'address_unsure' : screen.code;
    const parts = [progress, title,
      node('p', 'ob-message' + (screen.code === 'ready' ? ' ob-good' : ''), label(entryCodes.has(screen.code) ? 'entry.c.' + words : 'err.generic'))];
    const todo = list(screen.todo).filter(code => entryTodo.has(code));
    if (todo.length) {
      const steps = node('ol');
      steps.append(...todo.map(code => node('li', '', label('entry.t.' + code))));
      parts.push(steps);
    }
    const warnings = [...new Set(list(screen.data?.warnings).filter(code => entryWarnings.has(code)))];
    if (warnings.length) parts.push(...warnings.map(code => node('div', 'ob-risk', label('entry.w.' + code))));
    parts.push(...entryData(screen));
    if (screen.problem) {
      const text = node('p', 'ob-message ob-bad', label(errorKeys.get(screen.problem) || 'err.generic'));
      text.setAttribute('role', 'alert');
      parts.push(text);
    }
    if (screen.button) {
      const main = entryAction(screen.button, screen, true);
      if (screen.button.action === 'confirm_owner_identified') {
        // Nothing gets installed for a person who has not read whose name the server carries.
        const agree = node('label', 'check-label'), check = node('input');
        check.type = 'checkbox';
        check.autocomplete = 'off';
        main.disabled = true;
        check.addEventListener('change', () => { main.disabled = !check.checked; });
        agree.append(check, node('span', '', label('entry.agree')));
        parts.push(node('div', 'ob-risk', label('entry.ownerRisk')), agree);
      }
      parts.push(main);
    }
    const more = list(screen.more);
    if (more.length) {
      const direct = node('div', 'ob-actions'), forms = [];
      for (const item of more) {
        const control = entryAction(item, screen, false);
        if (control.tagName === 'FORM') {
          const fold = node('details');
          fold.dataset.toolExclude = '';
          fold.append(node('summary', '', control.querySelector('button').textContent), control);
          forms.push(fold);
        } else direct.append(control);
      }
      parts.push(direct, ...forms);
    }
    const facts = [['code', codeText(screen.code)], ['code', codeText(screen.problem)], ['user', screen.data?.user], ['port', screen.data?.port],
      ['command', screen.data?.key_command], ['command', screen.data?.fingerprint_command], ['sni', screen.data?.name]];
    parts.push(technical(facts));
    if (stage > 1) {
      parts.push(button('entry.restart', event => {
        if (window.confirm(label('entry.restartAsk'))) pressEntry('restart', {confirm: true}, event.target);
      }, 'button light compact'));
    }
    keepFocus(() => box.replaceChildren(...parts));
  }
  let entryAnswer = '';
  function answerTask() {
    const field = el('entry-task');
    entryAnswer = '';
    el('entry-answer').hidden = true;
    return work('entry-help', async () => {
      const {target} = await act('entry.task', {task: field.value.trim()}), name = list(target?.names)[0];
      // The address comes first: a stranger may put a well-known name on any server.
      const place = target?.address && name ? label('entry.asName', {address: target.address + (target.port ? ':' + target.port : ''), name}) : target?.address || name;
      if (place && !window.confirm(label('entry.helpTarget', {target: quoted(place)}))) return;
      entryAnswer = (await task('entry.answer_task', {task: field.value.trim()})).answer || '';
      field.value = '';
      notice('entry-help', {key: 'entry.helpDone', tone: 'good'});
      el('entry-answer').hidden = !entryAnswer;
      el('entry-answer').focus({preventScroll: true});
    });
  }
  async function loadEntry() {
    if (entry || working.has('entry')) return;
    await work('entry', async () => {
      entry = (await act('entry.state')).entry?.step || null;
      renderEntry();
    });
  }

  // ---- The app and keys for somebody without internet ----------------------------

  let handed = null, series = null, received = null;
  const networkReasons = new Set(['open_wifi', 'managed_network', 'large_network', 'marked_public']);
  const givenKeys = () => {
    const choice = el('handoff-key').value;
    return choice === '*' ? workingKeys() : choice ? [choice] : [];
  };
  function fillHandoff() {
    const good = workingKeys();
    fillKeys(el('handoff-key'), [...(good.length ? [['*', label('phone.all', {count: good.length})]] : []), ['', label('handoff.noKeys')]],
      el('handoff-key').value || (good.length ? '*' : session().current?.id || nodes()[0]?.id || ''));
  }
  function forgetHandoff() {
    handed = series = null;
    el('handoff-result').hidden = true;
    el('handoff-result').replaceChildren();
    el('handoff-public').hidden = true;
    el('handoff-public-agree').checked = false;
    el('handoff-public-run').disabled = true;
  }
  /** Fetch the chosen installers. Files that were already checked stay in place for the next time. */
  async function installers() {
    const paths = [];
    for (const box of el('handoff-apps').querySelectorAll('input:checked')) {
      paths.push((await task('handoff.download', {name: box.value.replace('{v}', PRODUCT_VERSION)})).path);
    }
    return paths;
  }
  function secretLine(password) {
    const box = node('div', 'ob-copy');
    box.append(node('span', '', label('handoff.password')), node('code', '', password), button('copy', () => copy('handoff', password), 'button light compact'));
    return [box, node('div', 'ob-risk', label('handoff.passwordHint'))];
  }
  function showHandoff(...parts) {
    el('handoff-result').replaceChildren(...parts);
    el('handoff-result').hidden = false;
  }
  function giveFile() {
    forgetHandoff();
    const ids = givenKeys();
    return work('handoff', async () => {
      const files = await installers();
      if (!ids.length && !files.length && !givesReserve()) throw fault('nothing_to_share');
      // With the component inside, the receiver connects for the first time without any download.
      const components = [...el('handoff-apps').querySelectorAll('input:checked')].map(box => box.dataset.component).filter(Boolean);
      const made = await task('handoff.create', {ids, files, ...(components.length && {components}), ...(givesReserve() && {reserve: true})});
      showHandoff(node('p', '', label('handoff.fileReady', {size: size(made.size)})), copyPath(made.path, true),
        ...(made.password ? secretLine(made.password) : []));
    });
  }
  function copyPath(path, onDisk = false) {
    const box = node('div', 'ob-copy'), text = node('code', '', path);
    text.dir = 'ltr';
    box.append(text, button('copy', () => copy('handoff', path), 'button light compact'));
    if (onDisk) box.append(button('reveal', () => work('handoff', () => reveal(path)), 'button light compact'));
    return box;
  }
  function giveWifi(accept = false) {
    if (accept !== true) forgetHandoff();
    const ids = givenKeys();
    return work('handoff', async () => {
      const files = await installers();
      if (!ids.length && !files.length && !givesReserve()) throw fault('nothing_to_share');
      try {
        const page = await act('handoff.page', {ids, files, people: 3, ...(givesReserve() && {reserve: true}), ...(accept === true && {accept_public: true})});
        forgetHandoff();
        handed = page;
        const code = node('p', 'ob-secret', page.code), warnings = list(page.warnings).filter(item => ['network_unknown', 'unverified_file'].includes(item));
        showHandoff(node('p', '', label('handoff.wifiStep')), picture(page.qr_svg, label('handoff.wifiAlt')), copyPath(page.address),
          node('p', '', label('handoff.code')), code, node('p', 'hint', label('handoff.browserWarning')),
          ...(page.password ? [node('p', 'hint', label('handoff.pagePassword')), secretLine(page.password)[0]] : []),
          ...warnings.map(item => node('div', 'ob-risk', label('handoff.' + item))), node('p', 'hint ob-page-state'),
          technical([['fingerprint', page.fingerprint]]),
          button('handoff.stop', () => work('handoff', async () => {
            await act('share.page_stop');
            forgetHandoff();
          })));
      } catch (error) {
        if (error.code !== 'public_network') throw error;
        const why = error.reason.split(', ').filter(code => networkReasons.has(code));
        el('handoff-public-why').replaceChildren(...why.map(code => node('li', '', label('handoff.why.' + code))));
        el('handoff-public').hidden = false;
        el('handoff-public-agree').focus({preventScroll: true});
      }
    });
  }
  function renderPageState() {
    const line = el('handoff-result').querySelector('.ob-page-state'), page = tools().page;
    if (!line || !handed) return;
    const ending = page?.running && page.state === 'opened' && !(page.seconds > 0);
    write(line, ending ? label('handoff.finishing') : page?.running ? label('handoff.waiting', {people: page.used || 0, time: span(Math.max(60, page.seconds || 60))}) : label('handoff.closed'));
  }
  function giveCodes() {
    forgetHandoff();
    const ids = givenKeys();
    return work('handoff', async () => {
      if (!ids.length) throw fault('no_nodes');
      const made = await task('handoff.codes', {ids, password: true});
      if (!list(made.codes).length) throw fault('timeout');
      series = {codes: made.codes, at: 0};
      const place = node('p', 'ob-place'), holder = node('div'), controls = node('div', 'ob-actions');
      place.setAttribute('role', 'status');
      const turn = step => {
        series.at = (series.at + step + series.codes.length) % series.codes.length;
        write(place, label('handoff.place', {number: series.at + 1, total: series.codes.length}));
        holder.replaceChildren(picture(series.codes[series.at], label('handoff.place', {number: series.at + 1, total: series.codes.length})));
      };
      controls.append(button('handoff.previous', () => turn(-1)), button('handoff.next', () => turn(1), 'button primary'),
        button('phone.hide', () => { forgetHandoff(); el('handoff-codes').focus({preventScroll: true}); }));
      controls.children[0].hidden = controls.children[1].hidden = series.codes.length < 2;
      showHandoff(node('p', '', label('handoff.codesStep')), place, holder, controls, ...(made.password ? secretLine(made.password) : []));
      turn(0);
    });
  }
  function checkReceived() {
    const chosen = el('receive-file').files[0], password = el('receive-password').value;
    el('receive-result').hidden = true;
    return work('receive', async () => {
      // A wrong password does not send the file again.
      if (received?.chosen !== chosen) received = null;
      const upload = received?.upload || await send(chosen, 'receive');
      received = {upload, chosen, password};
      let found;
      try { found = await task('handoff.open', {upload, ...(password && {password})}); } catch (error) {
        if (!['wrong_password', 'password_required'].includes(error.code)) received = null;
        throw error;
      }
      el('receive-password').value = '';
      const files = node('ul'), odd = list(found.files).filter(item => !item.verified);
      files.append(...list(found.files).map(item => node('li', '', item.name + ' · ' + size(item.size) + ' · ' +
        label(item.verified ? 'receive.genuine' : 'receive.unknown'))));
      const save = button('receive.save', () => keepReceived(odd.length > 0), 'button primary'), parts = [];
      parts.push(node('p', '', label('receive.keys', {count: list(found.nodes).length})), files);
      if (found.expired) parts.push(node('div', 'ob-risk', label('receive.expired')));
      if (odd.length) {
        const agree = node('label', 'check-label'), check = node('input');
        check.type = 'checkbox';
        check.autocomplete = 'off';
        save.disabled = true;
        check.addEventListener('change', () => { save.disabled = !check.checked; });
        agree.append(check, node('span', '', label('receive.anyway')));
        parts.push(node('div', 'ob-risk', label('receive.risk')), agree);
      }
      parts.push(save);
      el('receive-result').replaceChildren(...parts);
      el('receive-result').hidden = false;
    });
  }
  function keepReceived(unverified) {
    return work('receive', async () => {
      const {upload, password} = received;
      const kept = await task('handoff.open', {upload, ...(password && {password}), keep: true, ...(unverified && {allow_unverified: true})});
      received = null;
      el('receive-result').hidden = true;
      el('receive-file').value = '';
      const folder = list(kept.saved)[0];
      notice('receive', {key: 'keysReady', values: {count: kept.added || 0}, also: kept.reserve ? () => ['receive.reserve', {count: kept.reserve}] : null, tone: 'good', rows: folder ? [['folder', folder]] : [],
        buttons: [...(kept.added ? [connectButton()] : []), ...(folder ? [['reveal', () => work('receive', () => reveal(folder))]] : [])]});
    });
  }

  // ---- Another address without another key ----------------------------------------
  // Three devices or accounts of the reader. Each shows what will happen and what came of it.

  const changeStates = new Set(['changed', 'unchanged', 'unverified', 'wait', 'busy', 'refused', 'unreachable']);
  function tellChange(area, done) {
    const state = changeStates.has(done.state) ? done.state : 'unverified';
    notice(area, {key: 'renew.' + state, values: () => ({address: quoted(done.new || '—'), time: span(Math.max(60, done.retry_after || 0))}),
      tone: state === 'changed' ? 'good' : ['refused', 'unreachable'].includes(state) ? 'bad' : '', rows: [['before', done.old], ['after', done.new]]});
  }
  function changeMobile() {
    const field = el('mobile-link'), url = field.value.trim();
    return work('mobile', async () => {
      if (url) {
        await act('address.save_link', {url, method: el('mobile-post').checked ? 'POST' : 'GET',
          interval: Number(el('mobile-pause').value) || 0, allow_http: el('mobile-http').checked});
        field.value = '';
      }
      tellChange('mobile', await task('address.change'));
    });
  }

  const modemNeeds = {android: [], modemmanager: [], hilink: ['url', 'username', 'password'], zte: ['url', 'password'],
    keenetic: ['interface', 'url', 'username', 'password'], openwrt: ['interface', 'url', 'username', 'password']};
  let modemConfirm = '', modemFields = null;
  function forgetModem() {
    modemConfirm = '';
    modemFields = null;
    el('modem-review').hidden = true;
    el('modem-agree').checked = false;
  }
  function modemChanged() {
    const kind = el('modem-kind').value;
    forgetModem();
    for (const name of ['interface', 'url', 'username', 'password']) el('modem-' + name).parentElement.hidden = !modemNeeds[kind].includes(name);
    el('modem-interface').required = kind === 'keenetic';
    el('modem-android').hidden = kind !== 'android';
  }
  function previewModem(alone = false) {
    const kind = el('modem-kind').value, filled = modemNeeds[kind].map(name => [name, el('modem-' + name).value.trim()]).filter(([, value]) => value);
    const fields = alone && modemFields || {kind, options: Object.fromEntries(filled)};
    if (!alone) forgetModem();
    return work('modem', async () => {
      const plan = await act('modem.preview', {...fields, ...(alone && {allow_main: true})}), [from = 10, to = 60] = list(plan.seconds);
      modemConfirm = plan.confirm;
      modemFields = fields;
      write(el('modem-plan'), label('modem.plan', {from, to}));
      el('modem-notes').replaceChildren(...(list(plan.loses).includes('everyone') ? [node('li', '', label('modem.everyone'))] : []));
      el('modem-main').hidden = plan.needs_allow_main !== true;
      el('modem-run').disabled = plan.needs_allow_main === true && !alone;
      el('modem-review').hidden = false;
    });
  }
  function changeModem() {
    const confirm = modemConfirm;
    forgetModem();
    return work('modem', async () => {
      const done = await task('modem.change', {confirm});
      el('modem-password').value = '';
      tellChange('modem', done);
    });
  }

  const saved = () => view?.saved || {};
  /** A service that remembers these things also takes the newer fields and actions. */
  const remembers = () => Boolean(view && 'saved' in view);
  const cloudPlaces = new Set(['lightsail', 'scaleway']);
  let cloudConfirm = '';
  const money = price => {
    try { return new Intl.NumberFormat(lang, {style: 'currency', currency: price.currency, maximumFractionDigits: 4}).format(price.amount); }
    catch { return price.amount + ' ' + price.currency; }
  };
  async function showServers() {
    const token = el('cloud-token').value.trim();
    if (token) await saveToken();
    const {servers} = await task('cloud.servers', cloudAccount());
    el('cloud-servers').replaceChildren(...list(servers).map(item => new Option([item.name, item.location, list(item.addresses)[0]].filter(Boolean).join(' · '), item.name || item.id)));
    notice('cloud', {key: 'cloud.found', values: {count: list(servers).length}});
    el('cloud-server').focus({preventScroll: true});
  }
  async function saveToken() {
    const token = el('cloud-token'), key = el('cloud-key-id'), {provider} = cloudAccount();
    await act('cloud.save_token', {provider, token: token.value.trim(), ...(provider === 'lightsail' && key.value.trim() && {key_id: key.value.trim()})});
    token.value = key.value = '';
  }
  function forgetCloud() {
    cloudConfirm = '';
    el('cloud-review').hidden = true;
    el('cloud-agree').checked = false;
    el('cloud-run').disabled = true;
  }
  function cloudChanged() {
    const provider = el('cloud-provider').value;
    forgetCloud();
    el('cloud-place').parentElement.hidden = !cloudPlaces.has(provider);
    el('cloud-key-id').parentElement.hidden = provider !== 'lightsail';
  }
  const cloudAccount = () => {
    const provider = el('cloud-provider').value, place = el('cloud-place').value.trim();
    return {provider, ...(cloudPlaces.has(provider) && place && {place})};
  };
  function previewCloud() {
    forgetCloud();
    const address = el('cloud-address').value.trim();
    return work('cloud', async () => {
      if (el('cloud-token').value.trim()) await saveToken();
      const plan = await act('cloud.preview', {...cloudAccount(), server: el('cloud-server').value.trim(), ...(address && {address}),
        keep_old: el('cloud-keep').checked});
      if (!plan.confirm) throw fault('timeout');
      cloudConfirm = plan.confirm;
      const {price} = plan, notes = new Set(list(plan.notes));
      const lines = [label('cloud.creates', {count: plan.creates?.at_most || 1}),
        !price ? label('cloud.noPrice') : label(price.idle_only ? 'cloud.idlePrice' : price.per === 'hour' ? 'cloud.hourPrice' : 'cloud.monthPrice', {sum: money(price)}),
        ...list(plan.deletes).map(ip => label('cloud.deletes', {address: ip}))];
      for (const [key, codes] of Object.entries({restarts: ['server_restarts'], drops: ['connections_drop'],
        setup: ['address_needs_os_setup', 'address_may_need_os_setup'], noReturn: ['old_address_cannot_return'],
        stays: ['old_address_stays', 'old_address_protected']})) if (codes.some(code => notes.has(code))) lines.push(label('cloud.n.' + key));
      el('cloud-plan').replaceChildren(...lines.map(text => node('li', '', text)));
      el('cloud-review').hidden = false;
      el('cloud-agree').focus({preventScroll: true});
    });
  }
  /** What is left in the account costs money, so it is said next to the result, not in the details. */
  function tellCloud(done) {
    const left = list(done.leftovers).map(item => item.ip).filter(Boolean).join(', ');
    const also = left ? ['cloud.left', {addresses: left}] : null;
    if (done.ok) notice('cloud', {key: 'cloud.done', values: {address: done.active || '—'}, tone: 'good', also});
    else {
      report('cloud', fault(done.code || 'cloud_action_failed'));
      notice('cloud', {...notices.get('cloud'), also: also || (done.active ? ['cloud.now', {address: done.active}] : null)});
    }
  }
  function changeCloud() {
    const confirm = cloudConfirm;
    forgetCloud();
    return work('cloud', async () => {
      try { tellCloud(await task('cloud.rotate', {confirm})); } finally { await loadCloud(); }
    });
  }
  let cloudSeen = false;
  async function loadCloud() {
    cloudSeen = true;
    const records = list((await act('cloud.unfinished').catch(() => ({}))).records);
    el('cloud-unfinished').hidden = !records.length;
    el('cloud-records').replaceChildren(...records.flatMap(row => {
      const name = [...el('cloud-provider').options].find(item => item.value === row.provider)?.text || row.provider;
      const finish = button('cloud.finish', () => work('cloud', async () => {
        const {place} = cloudAccount();
        try {
          const results = list((await task('cloud.recover', {provider: row.provider, ...(cloudPlaces.has(row.provider) && place && {place})})).results);
          if (results.length) tellCloud(results.at(-1));
        } finally { await loadCloud(); }
      })), close = button('cloud.close', () => work('cloud', async () => {
        if (!window.confirm(label('cloud.closeAsk'))) return;
        await act('cloud.forget', {id: row.id});
        await loadCloud();
      }));
      for (const item of [finish, close]) item.setAttribute('aria-label', item.textContent + ' · ' + name);
      return [node('span', 'hint', name + ' · ' + moment(row.at)), finish, close];
    }));
  }

  // ---- Programs of the reader: Psiphon, a tunnel in DNS, a relay for calls -------------

  const awaiting = {}, startedNodes = {};
  function forgetProgram(name) {
    delete awaiting[name];
    el(name + '-confirm').hidden = true;
  }
  // Program fields: [field, the name the service knows the program by].
  const programFields = [['psiphon-program', 'psiphon'], ['psiphon-config', 'psiphon_config'], ['tunnel-program', 'tunnel'], ['volunteer-program', 'volunteer']];
  const savedPath = program => saved().programs?.[program]?.path || '';
  /** Look for an installed program once, when its empty field is first seen. */
  const looked = new Set();
  async function findProgram(field, program) {
    if (looked.has(program) || !remembers() || savedPath(program) || el(field).value) return;
    looked.add(program);
    await task('programs.find', {program}).then(({found}) => {
      if (!el(field).value && list(found)[0]) {
        el(field).value = found[0];
        el(field).dispatchEvent(new Event('input', {bubbles: true}));
      }
    }).catch(() => {});             // Nothing found is no news: the field simply stays empty.
  }
  function renderSaved() {
    const {address_link: link, cloud} = saved();
    el('mobile-forget').hidden = el('mobile-saved').hidden = !link;
    const kept = !remembers() || list(cloud).includes(el('cloud-provider').value);
    el('cloud-forget').hidden = !kept;
    el('cloud-kept').hidden = !kept || !remembers();
    el('cloud-show').hidden = !remembers();
    for (const [field, program] of programFields) {
      const path = program === 'psiphon_config' ? saved().programs?.psiphon?.config || '' : savedPath(program);
      el(field).placeholder = path;
      el(field + '-choose').hidden = !remembers();
      if (field !== 'volunteer-program') el(field).required = !path && !(program === 'psiphon_config' && savedPath('psiphon'));
    }
    const ready = Boolean(savedPath('psiphon'));
    el('psiphon-start').disabled = !ready && (!el('psiphon-program').value.trim() || !el('psiphon-config').value.trim());
    for (const name of ['domain', 'key']) el('tunnel-' + name).required = !savedPath('tunnel');
  }
  // Fields left empty take what worked last time.
  const filled = fields => Object.fromEntries(Object.entries(fields).filter(([, value]) => value));
  /** The first answer only names the file. It runs after the reader has compared its sum. */
  async function startProgram(name, fields) {
    const found = await task(name + '.start', fields);
    if (found.started !== false) return void (startedNodes[name] = found.id);
    awaiting[name] = {...fields, sha256: found.sha256};
    write(el(name + '-sum'), found.sha256);
    el(name + '-confirm').hidden = false;
    el(name + '-run').focus({preventScroll: true});
  }
  function runProgram(name) {
    const fields = awaiting[name];
    forgetProgram(name);
    if (fields) return work(name, () => startProgram(name, fields));
  }
  function startPsiphon() {
    forgetProgram('psiphon');
    const region = el('psiphon-region').value;
    return work('psiphon', () => startProgram('psiphon', filled({program: el('psiphon-program').value.trim(), config: el('psiphon-config').value.trim(), region})));
  }
  const behind = () => {
    const id = el('tunnel-node').value, kind = nodes().find(item => item.id === id)?.kind;
    return {id, kind: !id || kind === 'socks5' ? 'socks' : kind === 'ssh' ? 'ssh' : 'node'};
  };
  function startTunnel() {
    forgetProgram('tunnel');
    const domain = el('tunnel-domain').value.trim(), {id, kind} = behind();
    return work('tunnel', async () => {
      if (!domain) return startProgram('tunnel', {});
      const way = list((await task('tunnel.resolvers', {domain})).resolvers).find(item => item.usable);
      if (!way) throw fault('no_dns_way');
      const host = way.resolver.includes(':') ? '[' + way.resolver + ']' : way.resolver;
      await startProgram('tunnel', filled({domain, public_key: el('tunnel-key').value.trim(), resolver: way.address || (way.transport === 'doh' ? 'https://' + host : host),
        transport: way.transport, kind, program: el('tunnel-program').value.trim(), id}));
    });
  }
  function planTunnel() {
    const domain = el('tunnel-domain').value.trim();
    if (!domain) return el('tunnel-domain').focus();
    return work('tunnel-plan', async () => {
      const {text} = await act('tunnel.server_plan', {domain, address: el('tunnel-address').value.trim(), kind: behind().kind});
      write(el('tunnel-plan'), text || '');
      el('tunnel-plan').hidden = el('tunnel-plan-copy').hidden = !text;
    });
  }
  function startTurn() {
    const password = el('turn-password');
    return work('turn', async () => {
      startedNodes.turn = (await task('turn.start', {id: el('turn-node').value, url: el('turn-url').value.trim(),
        username: el('turn-username').value.trim(), password: password.value})).id;
      password.value = '';
    });
  }
  function renderPrograms() {
    const {tunnel = {}, turn = {}, psiphon = {}} = tools();
    const ready = {tunnel: tunnel.state === 'ready', turn: turn.connected > 0, psiphon: psiphon.connected === true};
    for (const [name, tool] of Object.entries({tunnel, turn, psiphon})) {
      if (tool.id) startedNodes[name] = tool.id;
      const on = tool.running === true, code = tool.error || tool.code;
      el(name + '-form').hidden = on;
      el(name + '-stop').hidden = !on;
      if (on && awaiting[name]) forgetProgram(name);
      // An open local port proves nothing about sites, so the last word is left to the connection.
      toolNotice(name, on && ready[name], {key: 'tool.ready', buttons: [['connect', () => startedNodes[name] ?
        work(name, () => useKey(startedNodes[name])) : openSection('keys')]]});
      write(el(name + '-now'), !on || ready[name] ? '' : errorKeys.has(code) ? label(errorKeys.get(code)) : label('phase.starting'));
    }
    if (opened('tunnel')) fillKeys(el('tunnel-node'), [['', label('tunnel.noKey')]]);
    if (opened('turn')) fillKeys(el('turn-node'), [], el('turn-node').value || session().current?.id || nodes()[0]?.id);
  }

  // ---- A bridge for strangers ------------------------------------------------------

  const bridgeNotes = ['strangers_traffic', 'encrypted_not_readable', 'not_an_exit', 'upload_is_used', 'starts_with_application'];
  const bridgePhases = new Set(['running', 'battery', 'metered', 'schedule', 'daily_limit', 'waiting']);
  let bridgeConfirm = '';
  function forgetBridge() {
    bridgeConfirm = '';
    el('volunteer-review').hidden = true;
    el('volunteer-agree').checked = false;
    el('volunteer-run').disabled = true;
  }
  function previewBridge() {
    forgetBridge();
    const program = el('volunteer-program').value.trim(), from = el('volunteer-from').value, to = el('volunteer-to').value;
    const daily = Number(el('volunteer-daily').value);
    return work('volunteer', async () => {
      if (Boolean(from) !== Boolean(to)) throw fault('both_hours');
      const plan = await act('volunteer.preview', {...(program && {program}), capacity: Number(el('volunteer-capacity').value),
        ...(from && {hours: from.slice(0, 5) + '-' + to.slice(0, 5)}), ...(daily > 0 && {daily_mb: daily}),
        on_battery: el('volunteer-battery').checked, on_metered: el('volunteer-metered').checked});
      if (!plan.confirm) throw fault('timeout');
      bridgeConfirm = plan.confirm;
      el('volunteer-notes').replaceChildren(...['sees', ...bridgeNotes.filter(code => list(plan.warnings).includes(code))]
        .map(code => node('li', '', label('volunteer.n.' + code))));
      el('volunteer-review').hidden = false;
      el('volunteer-agree').focus({preventScroll: true});
    });
  }
  function startBridge() {
    const confirm = bridgeConfirm;
    forgetBridge();
    return work('volunteer', () => task('volunteer.start', {confirm}));
  }
  function renderBridge() {
    const bridge = tools().volunteer || {}, on = bridge.running === true || bridge.enabled === true;
    el('volunteer-form').hidden = on;
    el('volunteer-stop').hidden = !on;
    if (!on) return write(el('volunteer-now'), '');
    const limit = bridge.settings?.daily_mb, today = size((bridge.today_mb || 0) * 1e6);
    write(el('volunteer-now'), [label(bridgePhases.has(bridge.phase) ? 'volunteer.p.' + bridge.phase : errorKeys.get(bridge.phase) || 'volunteer.p.waiting'),
      label('volunteer.count', {people: bridge.people || 0, today: limit ? today + ' / ' + size(limit * 1e6) : today, total: size((bridge.traffic_mb || 0) * 1e6)})].join(' '));
  }

  // ---- What works with an operator -------------------------------------------------

  let reportChoices = null, reportText = null;
  const isOther = id => /-other$/.test(id);
  function fillReport() {
    if (!reportChoices) return;
    const country = el('report-country'), names = new Intl.DisplayNames([lang], {type: 'region'}), chosen = country.value;
    const rows = reportChoices.map(item => [names.of(item.id.toUpperCase()) || item.name, item.id]).sort((a, b) => a[0].localeCompare(b[0], lang));
    country.replaceChildren(new Option('—', ''), ...rows.map(([name, id]) => new Option(name, id)));
    country.value = chosen || {ru: 'ru', tr: 'tr', zh: 'cn'}[lang] || '';
    fillOperators();
  }
  function fillOperators() {
    const country = reportChoices?.find(item => item.id === el('report-country').value);
    const operator = el('report-operator').value, region = el('report-region').value;
    el('report-operator').replaceChildren(new Option('—', ''), ...list(country?.operators)
      .map(item => new Option(isOther(item.id) ? label('report.other') : item.name, item.id)));
    const places = list(country?.regions);
    el('report-region').replaceChildren(new Option(label('report.noRegion'), ''), ...places.map(item => {
      const key = 'region.' + item.id;
      return new Option(Object.hasOwn(messages.en, 'workspace.unblock.' + key) ? label(key) : item.name, item.id);
    }));
    el('report-operator').value = operator;
    el('report-region').value = region;
    for (const select of [el('report-operator'), el('report-region')]) if (select.selectedIndex < 0) select.selectedIndex = 0;
    el('report-region-field').hidden = !places.length;
  }
  function forgetReport() {
    reportText = null;
    el('report-result').hidden = true;
    el('report-image').hidden = true;
    el('report-image').removeAttribute('src');
    el('report-github').removeAttribute('href');
  }
  async function loadReport() {
    if (reportChoices || working.has('report')) return;
    await work('report', async () => {
      reportChoices = list((await act('report.choices')).countries);
      fillReport();
    });
  }
  function previewReport() {
    forgetReport();
    return work('report', async () => {
      const region = el('report-region').value;
      const found = await act('report.preview', {operator: el('report-operator').value, network: el('report-network').value, ...(region && {region})});
      reportText = found;
      write(el('report-text'), found.text);
      el('report-notes').replaceChildren(...list(found.notes).filter(code => ['region_narrows_the_circle', 'nothing_worked'].includes(code))
        .map(code => node('li', '', label('report.' + code))));
      const url = found.github?.url;
      el('report-risk').hidden = typeof url !== 'string' || !url.startsWith('https://github.com/');
      if (!el('report-risk').hidden) el('report-github').href = url;
      el('report-result').hidden = false;
      el('report-text').focus({preventScroll: true});
    });
  }

  // ---- The log and the whole page ----------------------------------------------

  function renderLog() {
    if (!opened('log')) return;
    const events = list(view?.events).slice(-30).reverse(), area = el('log-list'), signature = lang + JSON.stringify(events);
    el('log-empty').hidden = events.length > 0;
    if (area.dataset.signature === signature) return;
    area.dataset.signature = signature;
    area.replaceChildren(...events.map(event => {
      const line = node('li'), time = node('time', 'hint', moment(event.at));
      const text = label(eventKeys.get(event.code) || errorKeys.get(event.code) || 'ev.other');
      line.append(time, node('span', '', [text, event.site && quoted(String(event.site)), event.name && quoted(named(event.name))].filter(Boolean).join(' · ')));
      return line;
    }));
  }
  function render() { keepFocus(renderAll); }
  function renderAll() {
    renderHero();
    renderJobs();
    renderRoutes();
    renderKeys();
    renderTools();
    renderPrograms();
    renderBridge();
    renderSaved();
    renderProxies();
    renderReserve();
    renderMust();
    el('main-actions').hidden = [...el('main-actions').children].every(item => item.hidden);
    if (opened('phone')) fillPhone();
    if (opened('handoff')) fillHandoff();
    renderPageState();
    renderDns();
    const current = session().current;
    write(el('ip-now'), bypassing() ? label('ip.own') : running() && current ? label('ip.now', {name: quoted(routeName(current))}) : '');
    renderLog();
    for (const name of ['main', 'routes', 'keys', 'why', 'desync', 'tg', 'invite', 'tor', 'warp', 'public', 'own', 'phone', 'help', 'ip', 'entry', 'entry-help', 'dns',
      'handoff', 'receive', 'report', 'mobile', 'modem', 'cloud', 'tunnel', 'tunnel-plan', 'turn', 'psiphon', 'volunteer', 'proxies', 'must', 'mine-proxy', 'reserve']) {
      el(name + '-message').parentElement.toggleAttribute('data-ob-busy', working.has(name));
    }
  }

  // ---- Events -----------------------------------------------------------------

  const click = (id, run) => el(id).addEventListener('click', run);
  const submit = (id, run) => el(id).addEventListener('submit', event => {
    event.preventDefault();
    run();
  });
  submit('add', () => work('main', () => submitKeys()));
  submit('core-file-form', installFromFile);
  submit('invite-form', () => work('invite', () => submitKeys('invite-text', 'invite')));
  click('mine-use', useOwnProxies);
  submit('mine-form', () => work('mine-proxy', () => submitKeys('mine-text', 'mine-proxy')));
  click('no-key', () => openSection('free'));
  for (const id of ['have-file', 'invite-file']) click(id, () => openSection('receive', 'receive-file'));
  click('connect', mainButton);
  submit('find-form', () => findWay(el('find-agree').checked));
  click('find-cancel', () => {
    hiding = false;
    el('find').hidden = true;
    render();
    el('connect').focus({preventScroll: true});
  });
  click('hide-address', hideAddress);
  click('own-key', openAdd);
  click('own-proxy', () => openSection('mine-proxy', 'mine-text'));
  click('own-file', () => openSection('receive', 'receive-file'));
  click('reserve-run', () => work('reserve', () => task('reserve.refresh')));
  click('recover-run', () => recover());
  click('recover-keep', () => recover(true));
  click('whole', () => work('main', () => apply({system_proxy: true})));
  submit('must-form', () => work('must', saveMust));
  el('must-list').addEventListener('input', () => { mustDirty = true; notice('must'); });
  click('recheck', recheck);
  click('reach-open', () => {
    openSection('routes');
    el('reach-device').querySelector('input').focus({preventScroll: true});
    el('reach-device').scrollIntoView({block: 'center', behavior: 'instant'});
  });
  click('all-sites', allSites);
  click('lost-add', openAdd);
  click('lost-why', () => openSection('why', 'host'));
  submit('routes-form', saveRoutes);
  el('routes-form').addEventListener('input', () => {
    routesDirty = true;
    notice('routes');
    showDomainFields();
  });
  click('test-all', () => work('keys', () => task('test'), 'test'));
  click('auto', () => work('keys', async () => {
    if (session().selected) await act('select', {id: 'auto'});
    if (options().strategy === 'manual' || session().strategy === 'manual') await apply({strategy: 'auto'});
  }));
  click('remove-bad', () => {
    const ids = nodes().filter(item => item.last && !item.last.ok).map(item => item.id);
    if (ids.length) removeKeys(ids, label('keys.removeMany', {count: ids.length}));
  });
  el('search').addEventListener('input', () => {
    limit = PORTION;
    renderKeys();
  });
  click('show-more', () => {
    const first = limit;
    limit += PORTION;
    renderKeys();
    if (el('show-more').hidden) el('nodes').children[first]?.querySelector('button, summary').focus({preventScroll: true});
  });
  submit('why-form', diagnose);
  click('whitelist', () => work('why', async () => {
    finding = null;
    renderFinding();
    const result = await task('whitelist.check');
    // No answer either way is not the same as an answer that there is no list.
    const known = typeof result.active === 'boolean';
    notice('why', {key: !known ? 'why.whitelistUnclear' : result.active ? 'why.whitelistYes' : 'why.whitelistNo', tone: known && !result.active ? 'good' : '',
      buttons: result.active ? [['addKey', openAdd]] : [],
      rows: [['passed', list(result.passed).join(', ')], ['blocked', list(result.blocked).join(', ')]]});
  }));
  submit('proxies-form', () => connectProxies(true));
  click('proxies-reuse', () => connectProxies(false));
  click('proxies-clear', () => work('proxies', () => act('proxies.clear')));
  click('more-proxies', () => {
    openSection('proxies');
    el('proxies-agree').checked = options().allow_public;
    if (options().allow_public) connectProxies(true);
  });
  el('proxies-agree').addEventListener('change', () => {
    const agreed = el('proxies-agree').checked;
    renderProxies();
    if (!agreed && options().allow_public) work('proxies', () => apply({allow_public: false}));
  });
  submit('desync-form', findDesync);
  click('desync-copy', () => copy('desync', '127.0.0.1:' + tools().desync?.port));
  click('desync-stop', () => work('desync', () => act('desync.stop')));
  click('tg-open', () => work('tg', telegram));
  click('tg-copy', () => copy('tg', telegramLink));
  click('tg-stop', () => work('tg', async () => {
    await act('telegram.stop');
    telegramLink = '';
  }));
  submit('tor-form', () => work('tor', async () => {
    const country = el('tor-country').value, bridges = el('tor-bridges').value.trim();
    await act('tor.start', {...(country && {country}), ...(bridges && {bridges})});
    el('tor-bridges').value = '';
  }));
  click('tor-stop', () => work('tor', () => act('tor.stop')));
  el('warp-agree').addEventListener('change', () => { el('warp-run').disabled = !el('warp-agree').checked; });
  click('warp-run', () => work('warp', async () => {
    await task('warp.register', {accept_terms: true});
    notice('warp', {key: 'keyReady', tone: 'good', buttons: [connectButton()]});
  }));
  el('public-agree').addEventListener('change', () => {
    const agreed = el('public-agree').checked;
    el('public-run').disabled = !agreed;
    // Withdrawing the consent also stops the use of servers that were already found.
    if (!agreed && options().allow_public) work('public', () => apply({allow_public: false}));
  });
  const collectPublic = (restore = false) => work('public', async () => {
    const before = nodes().filter(item => item.source === 'public').length;
    const {removed} = await task('public.collect', {consent: true, ...(restore && {restore: true})});
    const back = !restore && removed > 0 ? [['pub.restore', () => collectPublic(true)]] : [];
    await apply({allow_public: true});
    const count = nodes().filter(item => item.source === 'public').length;
    notice('public', count ? {key: 'pub.done', values: {count}, tone: 'good', buttons: [connectButton(), ...back]} :
      {key: 'pub.none', tone: before ? '' : 'bad', buttons: back});
  });
  click('public-run', () => collectPublic());
  click('public-remove', () => {
    const ids = nodes().filter(item => item.source === 'public').map(item => item.id);
    if (ids.length && window.confirm(label('keys.removeMany', {count: ids.length}))) work('public', () => act('remove', {ids}));
  });
  submit('phone-form', showCode);
  el('phone-app').addEventListener('change', clientChanged);
  el('phone-key').addEventListener('change', hideCode);
  click('phone-copy', () => copy('phone', shared?.text || ''));
  click('phone-file', () => shared?.file && saveFile(shared.file));
  click('phone-hide', () => {
    hideCode();
    el('phone-run').focus({preventScroll: true});
  });
  submit('help-form', previewHelp);
  el('help-form').addEventListener('input', forgetHelp);
  el('help-agree').addEventListener('change', () => { el('help-start').disabled = !el('help-agree').checked || !helpConfirm; });
  click('help-start', () => work('help', async () => {
    const reply = await task('sharing.start', {confirm: helpConfirm});
    invitation = typeof reply.invite === 'string' ? reply.invite : '';
    invited = list(reply.invites).map(item => item.id);
    forgetHelp();
    notice('help', {key: 'help.inviteHint', tone: 'good'});
  }));
  click('help-copy', () => copy('help', invitation, 'help.inviteHint'));
  click('help-stop', () => work('help', () => act('sharing.stop')));
  click('help-again', async () => {
    let review = false;
    await work('help', async () => {
      const number = 1 + list(tools().sharing?.list).length + list(tools().sharing?.revoked).length;
      if (remembers()) try {
        const reply = await task('sharing.add_guest', {name: label('name.guest', {number})});
        invitation = typeof reply.invite === 'string' ? reply.invite : '';
        invited = [reply.guest];
        return notice('help', {key: 'help.inviteHint', tone: 'good'});
      } catch (error) {
        if (error.code !== 'confirm_required') throw error;
      }
      // More people than were agreed to: the review comes first, and nobody is connected who could be cut off.
      if (!tools().sharing?.guests) {
        await act('sharing.stop');
        review = true;
      } else notice('help', {key: 'help.full'});
    });
    if (review) previewHelp();
  });
  submit('own-form', previewOwn);
  el('own-form').addEventListener('input', forgetOwn);
  click('own-install', () => work('own', async () => {
    const result = await task('server.install', {confirm: ownConfirm});
    forgetOwn();
    notice('own', {key: 'keysReady', values: {count: result.nodes || 0}, tone: 'good', buttons: [connectButton()]});
  }));
  click('own-status', () => work('own', async () => {
    await task('server.status');
    notice('own', {key: 'own.ok', tone: 'good'});
  }));
  click('own-remove', () => {
    if (window.confirm(label('own.removeAsk'))) work('own', async () => {
      await task('server.remove');
      notice('own', {key: 'own.removed', tone: 'good'});
    });
  });
  click('ip-run', changeAddress);
  submit('mobile-form', changeMobile);
  submit('modem-form', () => previewModem());
  el('modem-form').addEventListener('input', forgetModem);
  el('modem-kind').addEventListener('change', modemChanged);
  el('modem-agree').addEventListener('change', () => el('modem-agree').checked ? previewModem(true) : void (el('modem-run').disabled = true));
  click('modem-run', changeModem);
  submit('cloud-form', previewCloud);
  el('cloud-form').addEventListener('input', forgetCloud);
  el('cloud-provider').addEventListener('change', cloudChanged);
  el('cloud-agree').addEventListener('change', () => { el('cloud-run').disabled = !el('cloud-agree').checked; });
  click('cloud-run', changeCloud);
  click('cloud-forget', () => work('cloud', async () => {
    try { await act('cloud.forget_token', {provider: el('cloud-provider').value}); } catch (error) {
      if (error.code !== 'not_found') throw error;
    }
    notice('cloud', {key: 'cloud.forgotten'});
  }));
  submit('tunnel-form', startTunnel);
  submit('tunnel-plan-form', planTunnel);
  click('tunnel-plan-copy', () => copy('tunnel-plan', el('tunnel-plan').textContent));
  submit('turn-form', startTurn);
  submit('psiphon-form', startPsiphon);
  el('psiphon-form').addEventListener('input', renderSaved);
  for (const [field, program] of programFields) {
    const area = field.split('-')[0];
    click(field + '-choose', () => work(area, async () => {
      const {path} = await task('programs.choose', {program});
      if (!path) return;
      el(field).value = path;
      el(field).dispatchEvent(new Event('input', {bubbles: true}));
    }));
  }
  click('mobile-forget', () => work('mobile', () => act('address.forget_link')));
  click('cloud-show', () => work('cloud', showServers));
  for (const name of ['tunnel', 'psiphon']) click(name + '-run', () => runProgram(name));
  for (const name of ['tunnel', 'turn', 'psiphon']) click(name + '-stop', () => work(name, () => act(name + '.stop')));
  submit('volunteer-form', previewBridge);
  el('volunteer-form').addEventListener('input', forgetBridge);
  el('volunteer-agree').addEventListener('change', () => { el('volunteer-run').disabled = !el('volunteer-agree').checked; });
  click('volunteer-run', startBridge);
  click('volunteer-stop', () => work('volunteer', () => task('volunteer.stop')));
  modemChanged();
  cloudChanged();
  el('dns-switch').addEventListener('change', switchDns);
  click('dns-apply', () => work('dns', async () => {
    const confirm = dnsConfirm;
    closeDnsReview();
    const done = await task('dns.apply', {confirm});
    await readDns(done.state === 'waiting_for_user' ? '' : 'on');
  }));
  click('dns-cancel', () => {
    closeDnsReview();
    el('dns-switch').focus({preventScroll: true});
  });
  click('dns-restore', () => work('dns', async () => {
    await task('dns.restore');
    await readDns('off');
  }));
  submit('entry-help-form', answerTask);
  click('entry-answer', () => copy('entry-help', entryAnswer));
  submit('handoff-form', giveFile);
  click('handoff-wifi', () => giveWifi());
  click('handoff-codes', giveCodes);
  el('handoff-public-agree').addEventListener('change', () => { el('handoff-public-run').disabled = !el('handoff-public-agree').checked; });
  click('handoff-public-run', () => giveWifi(true));
  submit('receive-form', checkReceived);
  submit('report-form', previewReport);
  el('report-form').addEventListener('change', event => {
    forgetReport();
    if (event.target === el('report-country')) fillOperators();
  });
  click('report-save', () => reportText?.file && saveFile(reportText.file));
  click('report-qr', () => {
    const image = el('report-image'), svg = reportText?.qr?.svg;
    if (typeof svg !== 'string' || !/^\s*<(svg|\?xml)/.test(svg)) return;
    image.alt = label('report.title');
    image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    image.hidden = false;
  });
  // What a row needs is read when it is first seen, whichever of the two folds was opened last.
  const loaders = {cloud: () => cloudSeen || loadCloud(), 'mine-proxy': loadOwnProxies, psiphon: async () => {
      // The service looks for one program at a time.
      await findProgram('psiphon-program', 'psiphon');
      await findProgram('psiphon-config', 'psiphon_config');
    },
    tunnel: () => findProgram('tunnel-program', 'tunnel'), volunteer: () => findProgram('volunteer-program', 'volunteer'), phone: loadClients, entry: loadEntry, report: loadReport, dns: () => dns || working.has('dns') || work('dns', readDns)};
  for (const row of page.querySelectorAll('details.ob-group, details.ob-section, details.ob-fold')) {
    row.addEventListener('toggle', () => {
      if (!opened('phone')) hideCode();
      if (!opened('handoff')) forgetHandoff();
      render();
      for (const [id, load] of Object.entries(loaders)) if (opened(id)) load();
    });
  }
  document.addEventListener('pwb:tab', () => {
    if (present()) return refresh();
    clearTimeout(timer);
    hideCode();
    forgetHandoff();
    forgetReport();
  });
  document.addEventListener('visibilitychange', () => {
    if (present()) refresh();
    else clearTimeout(timer);
  });
  document.addEventListener('pwb:language', () => {
    rows.clear();
    subscriptionSignature = '';
    clients = null;
    ownRows = null;
    countries();
    for (const [area, content] of notices) notice(area, content);
    renderFinding();
    renderEntry();
    fillReport();
    forgetHandoff();
    closeDnsReview();
    render();
    if (opened('phone')) loadClients();
  });
  // The results page leads here with the proxies that the application has found.
  window.openFoundProxies = () => openSection('proxies');
  countries();
  render();
  if (present()) refresh();
})();
