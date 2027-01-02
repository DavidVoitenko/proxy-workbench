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
  // Whoever has allowed the lasting helper sees no window of the system, so these texts do not announce one. After an update
  // of the app a press is asked once more. A start with nobody in front of the computer is not.
  const withWindow = new Set(['home.deviceOff', 'home.devicePast', 'home.deviceAsk', 'autostartDevice']);
  const unasked = key => key === 'autostartDevice' ? view?.stay?.works : view?.stay?.state === 'ready';
  const deviceLabel = key => label(withWindow.has(key) && unasked(key) ? key + 'Alone' : key);

  let view = null, failed = false, revision = 0, reading = null, timer, flow = null, stopping = false;
  let order = [], limit = PORTION, routesDirty = false, finding = null, shared = null, clients = null;
  let bypassed = '', telegramLink = '', invitation = '', invited = [], helpConfirm = '', ownConfirm = '';
  let everConnected = false, desktopInfo = null, desktopLoading = false, desktopBusy = false;
  let connTimer = null, connTimerSince = 0, deviceSubText = null, addConnectMode = false, wgConfPreview = null, wgConfGen = 0;
  const waiters = new Map(), rows = new Map(), notices = new Map(), working = new Set(), visited = [], cards = [];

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
    if (action) item.addEventListener('click', action);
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
    const home = panel.open ? el('panel-title') : focused?.closest('.ob-section')?.querySelector('summary') || el('connect');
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
  const speedPlain = ms => {
    if (!Number.isFinite(ms)) return '';
    const raw = speed(ms);
    const key = ms <= 120 ? 'speed.fast' : ms <= 280 ? 'speed.normal' : 'speed.slow';
    return label(key, {ms: raw});
  };
  const isOfflineNow = () => (typeof navigator !== 'undefined' && navigator.onLine === false) ||
    list(view?.events).findLast(event => ['offline', 'online', 'no_node', 'connected', 'switched'].includes(event.code))?.code === 'offline';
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
      'local_key_file insecure_tls_removed unsupported_reserved',
    localOnly: 'local_only', keyPassphrase: 'key_passphrase_required',
    tooMany: 'too_many_files too_many_guests too_many_nodes too_many_ports too_large too_many too_many_subscriptions too_many_domains limit_reached',
    subscription: 'subscription_failed subscription_empty subscription_changed invalid_subscription empty_subscription ' +
      'subscription_inactive fetch_failed source_failed source_timeout source_empty source_invalid',
    insecure: 'https_required insecure_url invalid_url not_encrypted',
    noKeys: 'no_nodes no_keys no_usable_nodes unknown_node unknown_id node_missing', gone: 'not_found', noServerThere: 'no_server_there no_exit_in_country',
    noPair: 'no_pair no_first_server second_server_seen one_owner', shieldOn: 'shield_on', ownPlain: 'own_not_encrypted', sameCountry: 'same_country',
    noneWork: 'no_working_node no_working_nodes all_failed node_unavailable nodes_failed no_node',
    downloadFailed: 'download_failed download_timeout archive_unavailable', notHere: 'unsupported_platform',
    component: 'not_installed core_missing core_not_installed binary_mismatch hash_mismatch core_failed ' +
      'core_unavailable core_crashed core_start_failed invalid_config invalid_core_config controller_unavailable ' +
      'controller_failed controller_denied restart_failed interrupted core_check_failed ' +
      'core_mismatch',
    notInFile: 'component_not_in_file archive_mismatch', upload: 'upload_damaged upload_out_of_order upload_incomplete upload_missing',
    diskFull: 'disk_full', folder: 'file_manager_failed',
    invalidNode: 'invalid_node invalid',
    busy: 'busy modem_busy stop_first relay_running already_running already_started already_on job_running in_use',
    expired: 'review_expired review_changed stale_review confirm_expired confirm_required invalid_confirm confirmation_used ' +
      'confirmation_required preview_required confirm_mismatch review_required stale_preview wizard_changed address_changed cdn_edge_not_verified',
    wrongStep: 'wrong_step',
    consent: 'public_nodes_need_consent consent_required',
    terms: 'terms_required',
    carrierNat: 'carrier_nat no_public_address no_gateway', router: 'port_map_failed no_router router_refused no_port_control',
    ssh: 'ssh_failed ssh_auth ssh_auth_failed login_refused invalid_host_key invalid_identity ' +
      'invalid_login private_identity_required unsupported_server install_failed',
    sshSilent: 'ssh_unavailable server_unavailable server_timeout port_closed', sshMissing: 'openssh_required',
    sudo: 'sudo_without_password_required', python: 'python_required', serverSystem: 'debian_or_ubuntu_required systemd_required',
    serverCpu: 'amd64_or_arm64_required', serverDownload: 'core_download_failed', serverStart: 'start_failed',
    secondAddress: 'exit_has_second_address',
    cover: 'no_cover_name no_names invalid_cover cover_failed cover_unsuitable cover_unavailable bad_cover',
    tor: 'tor_missing tor_unavailable tor_not_found tor_failed tor_start_failed tor_start_timeout tor_invalid tor_outdated ' +
      'tor_config_rejected tor_changed tor_control_refused tor_signature_invalid transport_failed program_too_large',
    torOn: 'tor_already_running tor_running', torOff: 'tor_not_ready tor_not_running',
    bridges: 'invalid_bridge invalid_bridges unsupported_bridge transport_missing tor_transport_missing no_bridges too_many_bridges',
    system: 'system_proxy_failed system_proxy_unavailable system_proxy_changed system_proxy_needs_open_port system_proxy_unsupported ' +
      'authorization_denied write_failed read_failed switch_failed restore_failed settings_changed',
    recovery: 'recovery_pending recovery_available', pac: 'pac_in_use', warp: 'warp_rejected warp_invalid_response', keysPlain: 'keys_not_encrypted',
    browserMissing: 'browser_missing', port: 'port_busy port_unavailable port_in_use port_conflict listener_failed listener_unverified address_in_use',
    storage: 'storage_failed storage_unavailable storage_error store_failed file_unwritable destination_unavailable wizard_file_damaged ' +
      'identity_unavailable ssh_storage telegram_storage_failed private_storage_unavailable unsafe_storage warp_storage psiphon_storage ' +
      'rotation_record_unreadable rotation_record_unwritable',
    storeBusy: 'store_locked store_busy', fileExists: 'destination_exists file_exists output_exists', fileNewer: 'wizard_file_newer store_newer',
    vpnOn: 'vpn_is_on', badAddress: 'address_required public_address_required invalid_price invalid_provider invalid_user',
    exitPlain: 'exit_not_encrypted', sameServer: 'same_server',
    badAnswer: 'invalid_result newer_result unknown_task invalid_task newer_task wrong_answer', taskExpired: 'task_expired',
    notSame: 'fingerprint_mismatch fingerprint_required host_key_changed host_key_mismatch',
    wrongPassword: 'wrong_password password_error weak_password', needPassword: 'password_required',
    proxyClosed: 'proxy_closed', proxyLoginNeeded: 'proxy_login_needed', proxyLoginWrong: 'proxy_login_wrong', proxyAddress: 'proxy_address_refused',
    proxyPaidOut: 'proxy_paid_out', proxyBusy: 'proxy_busy', proxyNoHttps: 'proxy_no_https', proxyForbids: 'proxy_forbids', proxyNoWay: 'proxy_no_way',
    proxyOtherKind: 'proxy_other_kind', proxyCertificate: 'proxy_certificate', socks4: 'socks4_unsupported', brackets: 'ipv6_brackets', intercepted: 'tls_intercepted',
    deviceLost: 'device_lost device_failed tun_failed helper_silent', deviceTimeout: 'device_timeout', deviceBusy: 'device_busy',
    devicePkexec: 'pkexec_missing', deviceUnavailable: 'device_unavailable device_folder_unavailable device_without_geoip kill_switch_unavailable',
    wayIn: 'remote_login_lost remote_login_tunnel remote_port_unknown', localHelper: 'local_helper_needs_bypass', wifiNone: 'no_home_network', notRunning: 'not_running',
    manyDevices: 'too_many_devices', deviceGone: 'unknown_device', telegramProxy: 'telegram_proxy_link telegram_proxy', nothingWorked: 'nothing_worked',
    noReserve: 'reserve_empty', entryNeeded: 'entry_needed', otherApp: 'unsupported_by_client no_import_form no_subscription unsupported_system', noProxies: 'no_free_proxies nothing_usable no_sources check_failed', proxySilent: 'proxy_silent',
    unclearProxy: 'ambiguous_proxy', manySites: 'too_many_sites', ownProxies: 'own_proxies_unavailable', vaultLocked: 'vault_locked', vaultLost: 'vault_key_lost', otherVpnOn: 'other_vpn', noCalls: 'no_calls_server',
    badFile: 'bundle_damaged bundle_altered file_altered altered file_changed file_unreadable folder_missing keys_damaged invalid_file ' +
      'empty_file invalid_manifest no_chunks chunks_missing chunk_damaged different_series conf_extension_required ' +
      'wg_not_conf wg_missing_interface wg_missing_peer wg_missing_endpoint wg_invalid_preshared_key ' +
      'invalid_kit file_mismatch unexpected_file invalid_list_signature invalid_pack invalid_pack_signature invalid_pack_size incomplete_pack unexpected_container',
    ovpnFile: 'ovpn_beside ovpn_certificate ovpn_certificate_expired ovpn_code ovpn_damaged ovpn_files ovpn_key ovpn_key_elsewhere ' +
      'ovpn_key_password ovpn_login ovpn_no_remote ovpn_not_file ovpn_script ovpn_server_file ovpn_setting ovpn_static_key ovpn_tap ' +
      'ovpn_through_proxy ovpn_tls_key',
    noFile: 'no_file', nothingToShare: 'nothing_to_share', bigCodes: 'too_large_for_qr qr_too_long keys_too_large bundle_too_large file_too_large',
    nothingToReport: 'nothing_to_report',
    noResolver: 'no_working_resolver no_answers resolver_failed resolver_no_answer dns_method_unavailable not_applied',
    admin: 'admin_required administrator_required root_required port_requires_admin',
    mirrors: 'mirrors_failed no_mirrors wrong_checksum unverified',
    offline: 'offline network_unavailable no_network',
    badSite: 'invalid_host invalid_domain invalid_target', noSite: 'dns_not_found nxdomain turn_dns_failed peer_dns_failed', keyAddress: 'dns',
    systemBusy: 'session_busy',
    disabled: 'disabled forbidden local_policy lan_enabled',
    chain: 'chain_too_short chain_repeats chain_unsupported chain_local_not_first chain_needs_udp',
    chainMissing: 'chain_unknown_node',
    timeout: 'timeout connect_timeout connection_timeout deadline no_answer warp_unreachable warp_no_endpoint turn_unreachable turn_lost',
    refused: 'refused unreachable reset connect_refused connect_failed connection_refused connection_reset connection_closed connection_failed',
    tls: 'tls tls_failed', auth: 'auth auth_failed',
    program: 'program_not_found program_not_connected not_a_program not_a_snowflake_proxy binary_missing binary_not_executable ' +
      'invalid_binary invalid_path unsafe_binary unsupported_binary psiphon_program_missing',
    programChanged: 'program_changed binary_changed psiphon_program_changed',
    programFailed: 'program_start_failed psiphon_start_failed psiphon_exited psiphon_timeout psiphon_not_running tunnel_start_failed tunnel_closed tunnel_exited',
    psiphonConfig: 'psiphon_config_incomplete psiphon_config_invalid',
    tunnelData: 'invalid_public_key invalid_resolver domain_too_long subdomain_required', noDnsWay: 'no_dns_way resolver_unreachable resolver_certificate',
    tcpKey: 'tcp_node_required account_required invalid_upstream', udpKey: 'turn_needs_udp_node',
    turnServer: 'turn_credentials_required invalid_turn_credentials invalid_turn_url turn_bad_response turn_family_unsupported relay_closed turn_auth_failed ' +
      'turn_forbidden turn_peer_forbidden turn_bad_request turn_transport_unsupported turn_tls_failed turn_downgrade turn_algorithm_unsupported ' +
      'turn_integrity turn_redirect turn_server_error turn_quota turn_capacity',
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
    meetingRandom: 'meeting_random', meetingUdp: 'meeting_udp', meetingSilent: 'meeting_silent', meetingDenied: 'meeting_denied', meetingFull: 'meeting_full', meetingTaken: 'meeting_taken', invalidMeeting: 'invalid_meeting', homeAway: 'home_away',
    reload: 'session_required', slow: 'core_timeout', noDialog: 'file_dialog_unavailable',
    addressUnknown: 'address_unknown', addressVisible: 'address_visible', ownSilent: 'own_silent', serverForged: 'server_forged',
    lost: 'job_lost job_missing', cancelled: 'cancelled', avoided: 'countries_avoided'
  };
  // What the reader settles alone, or what the network and the site decide. A report about it would help nobody.
  const theirs = new Set(('badKey tooMany insecure noKeys diskFull busy expired wrongStep consent terms carrierNat sudo python serverSystem serverCpu ' +
    'badAddress sameServer badAnswer notTask taskExpired notSame wrongPassword needPassword proxyLoginNeeded proxyLoginWrong proxyPaidOut proxyAddress vpnOn ' +
    'offline badSite noSite systemBusy disabled admin hours limits cancelled entryNeeded noReserve modemLogin cloudToken cloudLimit nothingToShare ' +
    'nothingToReport wifiNone siteRefusesAll noFile badFile ovpnFile program otherVpnOn dnsOn chainMissing noServerThere localOnly keyPassphrase gone router ' +
    'sshMissing torOn torOff recovery storeBusy fileExists fileNewer vaultLocked vaultLost otherApp').split(' ').map(name => 'err.' + name));
  const errorKeys = new Map(Object.entries(groups).flatMap(([key, codes]) => codes.split(' ').map(code => [code, 'err.' + key])));
  for (const name of 'ext empty large manyFiles notConf noInterface noPeer privateKey publicKey presharedKey address endpoint settings'.split(' ')) theirs.add('wgConf.err.' + name);
  // These have a better message elsewhere on the page.
  for (const [code, key] of [['whitelist_unclear', 'why.whitelistUnclear'], ['public_sources_unavailable', 'pub.none'], ['domains_required', 'routes.needSite'],
    ['apps_required', 'programs.needOne'], ['apps_need_device', 'programs.needDevice'], ['apps_unsupported', 'programs.system'],
    ['tor_bootstrap_timeout', 'tor.bridges'], ['plan_not_found', 'own.notYet'],
    ['guests_see_address', 'help.addressOpen'], ['invalid_country', 'tripkit.err.invalidCountry'], ['tripkit_no_servers', 'tripkit.err.noServers'],
    ['expired_or_incomplete_list', 'tripkit.err.noServers'], ['no_usable_servers', 'tripkit.err.noServers']]) errorKeys.set(code, key);
  // The service may answer with a wider code. These reasons say what to do about it.
  const precise = new Set(['sudo_without_password_required', 'pac_in_use', 'invalid_node', 'no_home_network', 'store_newer', 'recovery_pending']);
  const errorKey = error => (precise.has(error.reason) && errorKeys.get(error.reason)) || errorKeys.get(error.code) || 'err.generic';
  const findings = new Set(('ok dns_poisoned ip_blocked sni_blocked throttled tls_intercepted block_page quic_blocked ' +
    'whitelist_only site_refused site_rate_limited offline unknown').split(' '));
  const phases = new Set(['stopped', 'starting', 'checking', 'connected', 'reconnecting', 'blocked', 'paused']);
  const eventKeys = new Map(Object.entries({
    connected: 'connected started', stopped: 'stopped disconnected', switched: 'switched selected',
    failed: 'node_failed node_rejected', network: 'network_changed online woke', restarted: 'core_restarted reloaded port_changed',
    restored: 'system_proxy_restored', offline: 'offline', siteStopped: 'site_stopped_opening', fewProxies: 'proxies_running_low', searching: 'looking_for_another_way',
    recovered: 'keys_recovered', helper: 'local_helper_needs_bypass', deviceLost: 'device_lost', addressOpen: 'address_open',
    serverForged: 'server_forged', ownForges: 'own_server_forges', ownSilent: 'own_silent', wayIn: 'way_in_open', onlyBrowser: 'only_browser', pastStopped: 'past_stopped',
    doorOpen: 'door_open', networkOn: 'network_turned_on', networkOff: 'network_turned_off', networkStrange: 'network_strange',
    paused: 'paused', pauseOver: 'pause_over', turnedOff: 'turned_off'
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
    if (area === 'main' && homeReady) renderHero();
  }
  function fillNotice(box, content) {
    if (!content) return box.replaceChildren();
    const {key, values, text, tone = '', code, rows: extra = [], buttons = [], also, lines} = content;
    const line = node('p', 'ob-message' + (tone && ' ob-' + tone));
    line.textContent = text || label(key, typeof values === 'function' ? values() : values);
    box.replaceChildren(line);
    if (lines) {
      const rows = node('ul', 'ob-tried');
      rows.append(...lines());
      box.append(rows);
    }
    if (also) box.append(node('p', 'ob-message', label(...(typeof also === 'function' ? also() : also))));
    if (code || extra.length) box.append(technical([...extra, ['code', code]]));
    if (buttons.length) {
      const row = node('div', 'ob-actions');
      row.append(...buttons.map(([name, run]) => button(name, run)));
      box.append(row);
    }
    const codes = tone === 'bad' && !theirs.has(key) ? safeCodes(...String(code || '').split(/[\s,·]+/)) : [];
    if (codes.length) box.append(problemLink(box.id.slice(3, -8), ...codes));
  }
  /** The code itself is a word of the application. A reason can also name a server or a site, so there only the lists above count. */
  const safeCodes = (code, ...reasons) => [/^[a-z][a-z0-9_]{1,63}$/.test(code || '') ? code : '', ...reasons.filter(item => errorKeys.has(item))].filter(Boolean);
  // The same code means different things in different sections.
  const areaErrors = {
    dns: (key, code) => ['err.busy', 'err.systemBusy'].includes(key) ? 'err.dnsOn' :
      ['err.system', 'err.pac', undefined].includes(key) || code === 'storage_failed' ? 'err.dnsSystem' : '',
    'entry-help': key => key === 'err.badAnswer' ? 'err.notTask' : '',
    programs: (key, code) => ({invalid_app: 'programs.wrong', app_only_starts: 'programs.starter', too_many_entries: 'programs.tooMany'}[code] || ''),
    ads: () => adsAsked ? 'ads.failed' : '',
    undo: (key, code) => code === 'not_allowed' ? 'undo.terminal' : '',
    own: (key, code, reason) => reason === 'login_refused' ? 'own.refused' : code === 'port_busy' ? 'own.portBusy' : '',
    'wg-conf': (key, code) => ({
      conf_extension_required: 'wgConf.err.ext',
      empty_file: 'wgConf.err.empty',
      file_too_large: 'wgConf.err.large',
      too_many_files: 'wgConf.err.manyFiles',
      wg_not_conf: 'wgConf.err.notConf',
      wg_missing_interface: 'wgConf.err.noInterface',
      wg_missing_peer: 'wgConf.err.noPeer',
      invalid_private_key: 'wgConf.err.privateKey',
      invalid_public_key: 'wgConf.err.publicKey',
      wg_invalid_preshared_key: 'wgConf.err.presharedKey',
      invalid_address: 'wgConf.err.address',
      wg_missing_endpoint: 'wgConf.err.endpoint',
      invalid_server: 'wgConf.err.endpoint',
      invalid_port: 'wgConf.err.endpoint',
      invalid_dns: 'wgConf.err.settings',
      invalid_mtu: 'wgConf.err.settings',
      invalid_field: 'wgConf.err.settings',
      unsupported_amnezia: 'wgConf.err.settings',
      invalid_credentials: 'wgConf.err.settings'
    }[code] || '')
  };
  const broken = {address_visible: ['bare.hide', 'hide'], kill_switch_needs_server: ['bare.kill', 'kill'], device_needs_server: ['bare.device', 'hide']};
  let bareWish = false;                         // Sites are to be opened without a server.
  function report(area, error) {
    const code = error?.code;
    if (code === 'cancelled') return notice(area, {key: 'err.cancelled'});
    // The person has named this site, so it stays required. No other server would help, and no other network.
    if (code === 'sites_not_open' && error.reason === 'site_refuses_all') return notice(area, {key: 'err.siteRefusesAll', values: () => ({sites: siteNames(refusingSites())}), tone: 'bad', code: error.reason,
      buttons: [['must.title', () => openSection('must')], ['own.link', openAdd]]});
    if (code === 'clock_wrong' || String(error?.reason || '').includes('clock_wrong')) return notice(area, {key: 'home.clock', values: clockNow, tone: 'bad', buttons: [['home.clockOpen', openClock]]});
    if (code === 'sites_not_open') return notice(area, {key: 'err.sitesNotOpen', values: () => ({sites: siteNames(failedSites().length ? failedSites() : mustOpen())}), tone: 'bad', code, buttons: nextWays(error.reason)});
    // Opening sites without a server would break something that the person has chosen. The reason, and two ways on.
    const [why, setting] = broken[code] || [];
    if (why && (bareWish || code !== 'address_visible')) return notice(area, {key: why, tone: 'bad', code, buttons: [
      ['auto.hide', () => { notice(area); goTo('', false); return findsWay() ? openAuto() : connect({}, true); }], ['bare.change', () => openSection('routes', setting)]]});
    // Without the whole computer a torrent program would show the address, so there is no second best.
    if (torrents && /^(other_vpn|device_|tun_failed|pkexec_missing|local_helper_needs_bypass|kill_switch_unavailable)/.test(code || '')) {
      torrents = false;
      return notice(area, {key: code === 'other_vpn' ? 'torrents.otherVpn' : 'torrents.refused', tone: 'bad', code: ['device_refused', 'other_vpn'].includes(code) ? '' : code});
    }
    const connectWithoutVpn = async () => {
      if (!findsWay()) return connect({device: false, system_proxy: true}, true);
      let saved = false;
      await work('main', async () => {
        await act('save_options', {...options(), device: false, system_proxy: true});
        saved = true;
      });
      if (saved) return openAuto();
    };
    // Refusing the password is an answer, not a failure: the choice without a password is back.
    if (/^(device_|tun_failed|pkexec_missing|local_helper_needs_bypass|kill_switch_unavailable)/.test(code || '')) {
      const onlyApps = appsMode() === 'only';
      // Who wants to stay hidden keeps the choice of the whole computer: less than that is his own press, never ours.
      const kept = !onlyApps && staysClosed() && deviceBefore !== false;
      if (!onlyApps && !kept) act('save_options', {...options(), device: false, system_proxy: true}).catch(() => {});
      return notice(area, {key: code === 'device_refused' ? kept ? 'reach.refusedKept' : 'reach.refused' : errorKeys.get(code) || 'err.deviceLost', code: code === 'device_refused' ? '' : code,
        buttons: onlyApps ? [] : running() ? kept ? [['check.whole', () => el('device-switch').click()]] : [] : [...(kept ? [['home.again', () => findsWay() ? openAuto() : connect({}, true)]] : []), [withSize('home.withoutVpn'), connectWithoutVpn]]});
    }
    // The shared API client already translated its own transport messages.
    if (!code && error?.message) return notice(area, {text: error.message, tone: 'bad'});
    const own = areaErrors[area]?.(errorKeys.get(code), code, error.reason), known = own || errorKey(error), tried = nodes().filter(item => item.enabled !== false && item.last);
    // Servers that answered and refused say something else than silence.
    const key = known === 'err.noneWork' && tried.length && tried.every(item => !item.last.ok && errorKeys.get(item.last.code) === 'err.auth') ? 'err.auth' : known;
    const hasGateway = Boolean(document.querySelector('.nav[data-tab="gateway"]:not([data-unavailable])'));
    // "Take another one" is a press, not a piece of advice.
    const other = homeReady ? [['check.next', () => openSection('countries')]] : [];
    const buttons = {
      'err.chainMissing': [['chain.replace', openChain]],
      'err.noKeys': [['addKey', openAdd], ['free.title', () => openSection('free')]],
      'err.noneWork': [...(view && 'auto' in view ? [[withSize('auto.run'), openAuto]] : []), ['why.title', () => openSection('why')]],
      'err.otherVpnOn': running() ? [] : [[withSize('home.withoutVpn'), connectWithoutVpn]],
      'err.nothingWorked': [['addKey', openAdd]],
      'err.entryNeeded': [['entry.title', () => openSection('entry')]],
      'err.avoided': [['avoid.change', () => openSection('avoid')]],
      'err.consent': [['pub.title', () => openSection('free', 'public-agree')]],
      'err.carrierNat': area === 'buy' ? [] : [...(area === 'help' ? [['meeting.title', () => openSection('help', 'help-meeting-box')]] : []), ['buy.title', () => openSection('buy')]],
      'err.router': area === 'buy' ? [] : [['buy.title', () => openSection('buy')]],
      'err.noServerThere': area === 'tor' ? [] : [['home.changeCountry', () => openSection('countries')]],
      'err.ownSilent': other,
      'err.downloadFailed': homeReady && view?.core?.installed === false && area === 'main' ? [['coreFile.run', () => {
        el('core-file').hidden = false;
        goTo('connection', inWays, false, 'core-file-input');
      }]] : [],
      'err.vaultLocked': [['vault.title', () => openSection('vault')]],
      'err.vaultLost': [['vault.title', () => openSection('vault')]],
      'err.noPair': area === 'guard' ? [] : [['shield.title', () => openSection('guard')]],
      'err.terms': area === 'warp' ? [] : [['warp.title', () => openSection('warp')]],
      'err.tor': area === 'tor' ? [] : [['tor.title', () => openSection('tor')]],
      'err.torOff': area === 'tor' ? [] : [['tor.title', () => openSection('tor')]],
      'err.torOn': area === 'tor' ? [] : [['tor.title', () => openSection('tor')]],
      'err.bridges': [['tor.bridges', () => openSection('tor', 'tor-bridges')]],
      'tor.bridges': [['tor.bridges', () => openSection('tor', 'tor-bridges')]],
      'err.system': area === 'repair' ? [] : [['repair.title', () => openSection('repair')]],
      'err.recovery': area === 'repair' ? [] : [['repair.title', () => openSection('repair')]],
      'err.pac': area === 'repair' ? [] : [['repair.title', () => openSection('repair')]],
      'err.dnsSystem': area === 'repair' ? [] : [['repair.title', () => openSection('repair')]],
      'err.noResolver': [['addKey', openAdd]],
      'err.systemBusy': hasGateway ? [['firstrun.openGateway', () => { if (homeReady && (sheet || inWays)) goTo('', false, true); showTab('gateway'); }]] : [],
      ...Object.fromEntries(['timeout', 'refused', 'tls', 'keyFailed', 'noCalls', 'addressVisible', 'serverForged'].map(name => ['err.' + name, other])),
      'err.auth': [['own.link', openAdd]],
      'err.addressUnknown': [['ways.w.routes', () => openSection('routes', 'hide')]],
      'err.shieldOn': area === 'guard' ? [] : [['shield.title', () => openSection('guard')]],
      'err.notRunning': homeReady ? [['connect', () => { goTo('', false, true); el('connect').click(); }]] : [],
      'err.noProxies': [['addKey', openAdd]],
      'err.noReserve': area === 'entry' ? [] : [['entry.title', () => openSection('entry')]],
      'err.program': area === 'volunteer' && remembers() ? [['program.choose', () => el('volunteer-program-choose')?.click()]] : [],
      'programs.needOne': [['programs.add', () => openSection('routes', 'programs-add')]],
      'programs.needDevice': view?.capabilities?.device === false ? [] : [['programs.turnDevice', () => connect({device: true}, true)]],
      'wgConf.err.notConf': [['own.link', () => goTo('more-keys')]]
    }[key] || [];
    notice(area, {key, tone: 'bad', code: [code, error.reason].filter(Boolean).join(' · '), buttons});
  }
  // One action per lock. A long check has its own lock, so the list stays usable meanwhile.
  // One thing at a time for each name, and no press gets lost in silence. The same button twice is one press. Another one
  // waits for its turn and is answered at once. What the page only looks up by itself is no work: no button is off for it.
  const turns = new Map();
  /** The button, switch or form of the press that is being handled now, if somebody has pressed at all. */
  function pressed() {
    const event = globalThis.event;
    return ['click', 'submit', 'change'].includes(event?.type) ? event.submitter || event.target?.closest?.('button, a, input, select, summary') || event.target : null;
  }
  function stand(lock, by) {
    const line = turns.get(lock) || [], before = line.at(-1)?.over, turn = {by};
    turn.over = new Promise(resolve => {
      turn.leave = () => {
        line.splice(line.indexOf(turn), 1);
        if (!line.length) turns.delete(lock);
        resolve();
      };
    });
    line.push(turn);
    turns.set(lock, line);
    return {before, leave: turn.leave};
  }
  const again = (lock, by) => !by || turns.get(lock).some(turn => turn.by === by);
  async function work(area, run, lock = area) {
    const by = pressed();
    if (turns.has(lock) && again(lock, by)) return;
    const {before, leave} = stand(lock, by);
    if (before) {
      notice(area, {key: 'home.moment'});
      render();
      await before;
    }
    working.add(lock);
    notice(area);
    render();
    schedule();
    try { await run(); } catch (error) { report(area, error); } finally {
      working.delete(lock);
      leave();
      render();
    }
  }
  /** For what a section reads when it is opened. */
  async function look(area, run) {
    if (turns.has(area)) return;
    const {leave} = stand(area, null);
    render();
    schedule();
    try { await run(); } catch (error) { report(area, error); } finally {
      leave();
      render();
    }
  }

  // Local Micro kit. State words, search steps and tile lighting share one
  // scheduler. The browser handles dialog focus, Escape and inert backgrounds.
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

  /* Lightweight shared rAF ticker that halts when idle or tab hidden */
  const activeTasks = new Set();
  let rafId = 0;
  let lastFrameTime = 0;

  function tick(now) {
    rafId = 0;
    if (!present()) return;
    const dt = lastFrameTime ? Math.min(50, now - lastFrameTime) : 16;
    lastFrameTime = now;
    const list = Array.from(activeTasks);
    for (let i = 0; i < list.length; i++) {
      const task = list[i];
      if (!activeTasks.has(task)) continue;
      const keep = task(dt, now);
      if (!keep) activeTasks.delete(task);
    }
    if (!rafId && activeTasks.size > 0 && present()) {
      rafId = requestAnimationFrame(tick);
    } else {
      lastFrameTime = 0;
    }
  }

  function ensureRaf() {
    if (rafId || activeTasks.size === 0) return;
    if (!present()) return;
    lastFrameTime = 0;
    rafId = requestAnimationFrame(tick);
  }

  function scheduleTask(fn) {
    activeTasks.add(fn);
    ensureRaf();
    return () => activeTasks.delete(fn);
  }


  function pauseMotion() {
    const hidden = !present();
    page.toggleAttribute('data-ob-paused', hidden);
    if (hidden) {
      cancelAnimationFrame(rafId);
      rafId = lastFrameTime = 0;
    } else ensureRaf();
  }
  document.addEventListener('visibilitychange', pauseMotion);
  document.addEventListener('pwb:tab', pauseMotion);
  queueMicrotask(pauseMotion);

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

      // Keep the action in the spoken status when the count alone is shown.
      const prefix = node('span', 'ob-sr', item.prefix);
      li.append(icon, label, prefix, statusHost, track);
      el.appendChild(li);

      const record = {
        li, icon, label, prefix, statusText, bar,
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
        if (patch.label !== undefined) write(row.label, patch.label);
        if (patch.status !== undefined && patch.status !== row.status) {
          row.status = patch.status;
          row.li.dataset.status = patch.status;
          renderIcon(row.icon, patch.status);
        }
        write(row.prefix, patch.prefix);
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

  function createTile(tileEl) {
    tileEl.classList.add('pw-tile');

    const spot = document.createElement('span');
    spot.className = 'pw-tile-spot';
    spot.setAttribute('aria-hidden', 'true');
    tileEl.prepend(spot);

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

    tileEl.addEventListener('pointermove', onPointerMove);
    tileEl.addEventListener('pointerleave', onPointerLeave);
  }


  function onVisibilityChange(fn) {
    const h = () => fn(typeof document !== 'undefined' && document.hidden);
    document.addEventListener('visibilitychange', h);
    return () => document.removeEventListener('visibilitychange', h);
  }

  function createRollingNumber(el, opts = {}) {
    const format = opts.format || ((v) => String(v));
    const duration = opts.duration || DUR.base;
    el.classList.add('pw-num');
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
          l.fromOp = l.op; l.fromY = l.y; l.toOp = 0; l.toY = -dDir * 95;
          l.elapsed = 0; l.dur = duration * 0.85; l.active = true;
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
              } else running = true;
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
      destroy() { if (cancelRaf) cancelRaf(); cancelRaf = null; },
    };
  }

  function createTimer(el, opts = {}) {
    el.classList.add('pw-timer');
    const formatSeconds = (total) => {
      const s = Math.max(0, Math.floor(total));
      const hours = Math.floor(s / 3600), hh = hours ? hours + ':' : '';
      const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
      const ss = String(s % 60).padStart(2, '0');
      return `${hh}${mm}:${ss}`;
    };
    const roller = createRollingNumber(el, { initial: opts.initialSeconds ?? 0, format: formatSeconds, duration: DUR.base });
    let baseSeconds = opts.initialSeconds ?? 0, running = false, startedAt = 0, timeoutId = 0;
    function clearTick() { if (timeoutId) { clearTimeout(timeoutId); timeoutId = 0; } }
    function currentSeconds() { return running ? baseSeconds + (Date.now() - startedAt) / 1000 : baseSeconds; }
    function scheduleNext() {
      clearTick();
      if (!running || !present()) return;
      const sec = currentSeconds();
      roller.set(Math.floor(sec));
      const wait = 1000 - ((sec * 1000) % 1000) + 12;
      timeoutId = setTimeout(scheduleNext, wait);
    }
    const unVis = onVisibilityChange((hidden) => { if (hidden || !present()) clearTick(); else if (running) scheduleNext(); });
    const onTab = () => { if (!present()) clearTick(); else if (running) scheduleNext(); };
    document.addEventListener('pwb:tab', onTab);
    if (opts.autoStart) start();
    function start() { if (running) return; running = true; startedAt = Date.now(); scheduleNext(); }
    function pause() { if (!running) return; baseSeconds = currentSeconds(); running = false; clearTick(); }
    function reset(sec = 0) { baseSeconds = sec; startedAt = Date.now(); roller.set(Math.floor(sec)); if (running) scheduleNext(); }
    return { start, pause, reset, isRunning: () => running, getSeconds: () => Math.floor(currentSeconds()),
      destroy() { clearTick(); unVis(); document.removeEventListener('pwb:tab', onTab); roller.destroy(); } };
  }

  // Parse backend share.qr_svg into exact module grid for center-outward QR assembly
  // === Kit Lens (copied 1:1 from kit-lens/lens.js, scoped to avoid collisions) ===
  const Lens = (() => {
  /**
   * Proxy Workbench — Living Connect Lens (lens.js)
   *
   * Self-contained ES module. Single class export, zero global names,
   * zero external libraries, zero network calls, zero images.
   * Every constant mirrors SPEC.md 1:1 for Android Canvas parity.
   */

  const TAU = Math.PI * 2;
  const HALF_PI = Math.PI * 0.5;
  const DEG = Math.PI / 180;

  /* -------------------------------------------------------------------------- */
  /* Exact Geometry & Timing Constants (mirrored in SPEC.md)                    */
  /* -------------------------------------------------------------------------- */

  const CANVAS_BLEED_RATIO = 1.85;
  const GLASS_RADIUS_RATIO = 0.295;
  const ORBIT_RATIOS = [1.22, 1.44, 1.66];
  const PROGRESS_RADIUS_RATIO = 1.12;
  const MAX_DPR = 2;

  const DUR_FAST = 120;    // ms: hover in, rim flare rise, ripple ramp
  const DUR_MEDIUM = 220;  // ms: theme blend, hover out, progress fade, way state, drain
  const DUR_SLOW = 400;    // ms: state transitions, connected fill, rim flare total, ripple, trouble
  const DUR_AURORA_WAVE = 700; // ms: one-shot aurora wave on connect
  const DUR_NODE_FAIL_FADE = 650; // ms: failed node fade out
  const DUR_NODE_SKIP_FADE = 420; // ms: skipped node fade out
  const DUR_CHOSEN_SPIRAL = 420;  // ms: chosen node spiral into lens

  const STEADY_FRAME_MS = 125; // ~8 fps during brief resting transitions
  const SEARCH_FRAME_MS = 100; // ~10 fps while actively searching
  const REST_MS = 4000; // halt rAF completely after 4 s of rest

  const SPRING_MASS = 1.0;
  const SPRING_K = 420.0;
  const SPRING_C = 26.0; // zeta ≈ 0.634
  const SPRING_PRESSED_SCALE = 0.97; // 3% sink
  const SPRING_PRESS_IMPULSE = -0.15;

  const ORBIT_SPEEDS_WAIT = [0.50, 0.40, 0.32];  // rad/s clockwise
  const ORBIT_SPEEDS_TRY = [1.65, 1.40, 1.18];   // rad/s clockwise
  const NODE_SPEED_FAIL_TARGET = 0.10;           // rad/s
  const NODE_SPEED_FAIL_DECAY = 3.2;             // 1/s exponential
  const NODE_SPEED_SKIP_TARGET = 0.06;           // rad/s
  const NODE_SPEED_CHOSEN = 2.15;                // rad/s
  const NODE_FAIL_DRIFT_SPEED = 0.36;            // R/s outward
  const NODE_FAIL_MAX_DRIFT = 0.34;              // R beyond orbit

  const NODE_RADIUS_WAIT = 0.040;
  const NODE_RADIUS_TRY = 0.052;
  const NODE_RADIUS_CHOSEN = 0.056;
  const NODE_GLOW_WAIT = 0.145;
  const NODE_GLOW_TRY = 0.27;
  const NODE_GLOW_CHOSEN = 0.31;
  const NODE_TRAIL_WAIT = 0.42;   // rad
  const NODE_TRAIL_TRY = 0.98;    // rad
  const NODE_TRAIL_SEGMENTS = 26;

  const BREATH_AMP = {
    off: 0.008,
    searching: 0.012,
    connected: 0.010,
    trouble: 0.006,
    reconnecting: 0.011,
  };
  const BREATH_PERIODS = [9.5, 12.5, 16.0]; // seconds
  const AURORA_PERIODS = [11.0, 15.0, 19.0]; // seconds

  const VALID_STATES = ['off', 'searching', 'connected', 'trouble', 'reconnecting'];
  const VALID_WAY_STATES = ['waiting', 'trying', 'failed', 'chosen', 'skipped'];

  /* -------------------------------------------------------------------------- */
  /* Exact Color Palettes (Dark & Light)                                        */
  /* -------------------------------------------------------------------------- */

  const PALETTES = {
    dark: {
      off: {
        ambientA: [16, 185, 129, 0.055],
        ambientB: [20, 184, 166, 0.025],
        shadow: [0, 10, 10, 0.34],
        dome0: [150, 196, 184, 0.50],       // upper-left refractive dome
        dome1: [34, 74, 72, 0.52],       // deep obsidian core
        dome2: [14, 44, 46, 0.62],        // lower cavity
        dome3: [70, 160, 134, 0.62],       // bottom-right internal refraction
        caustic: [52, 211, 153, 0.34],
        causticCore: [167, 243, 208, 0.22],
        innerWall: [6, 26, 28, 0.42],
        innerRimTop: [226, 255, 244, 0.46],
        innerRimBot: [110, 231, 183, 0.55],
        outerRimTop: [236, 255, 248, 0.86],
        outerRimMid: [176, 226, 210, 0.44],
        outerRimBot: [110, 231, 183, 0.80],
        specWash: [232, 255, 248, 0.26],
        specArc: [244, 255, 251, 0.62],
        orbit: [190, 232, 220, 0.20],
        orbitCaustic: [52, 211, 153, 0.24],
        icon: [255, 255, 255, 0.98],
        iconGlow: [52, 211, 153, 0.0],
        iconShadow: [0, 0, 0, 0.55],
        ring: [52, 211, 153, 0.58],
        hover: [216, 248, 242, 0.16],
        fillLight: [52, 211, 153, 0.0],
        auroraA: [52, 211, 153, 0.0],
        auroraB: [16, 185, 129, 0.0],
        auroraC: [5, 150, 105, 0.0],
      },
      searching: {
        ambientA: [16, 185, 129, 0.16],
        ambientB: [52, 211, 153, 0.08],
        shadow: [0, 10, 10, 0.34],
        dome0: [150, 196, 184, 0.50],
        dome1: [34, 74, 72, 0.52],
        dome2: [14, 44, 46, 0.62],
        dome3: [70, 160, 134, 0.62],
        caustic: [52, 211, 153, 0.56],
        causticCore: [167, 243, 208, 0.36],
        innerWall: [6, 26, 28, 0.42],
        innerRimTop: [226, 255, 244, 0.46],
        innerRimBot: [110, 231, 183, 0.55],
        outerRimTop: [236, 255, 248, 0.86],
        outerRimMid: [176, 226, 210, 0.44],
        outerRimBot: [110, 231, 183, 0.80],
        specWash: [232, 255, 248, 0.26],
        specArc: [244, 255, 251, 0.62],
        orbit: [190, 232, 220, 0.20],
        orbitCaustic: [52, 211, 153, 0.42],
        icon: [255, 255, 255, 0.98],
        iconGlow: [52, 211, 153, 0.26],
        iconShadow: [0, 8, 6, 0.55],
        ring: [52, 211, 153, 0.68],
        hover: [190, 255, 235, 0.20],
        fillLight: [52, 211, 153, 0.20],
        auroraA: [52, 211, 153, 0.0],
        auroraB: [16, 185, 129, 0.0],
        auroraC: [5, 150, 105, 0.0],
      },
      connected: {
        ambientA: [16, 185, 129, 0.44],
        ambientB: [52, 211, 153, 0.20],
        shadow: [2, 18, 12, 0.45],
        dome0: [167, 243, 208, 1],    // luminous mint dome refraction
        dome1: [16, 185, 129, 1],     // vibrant emerald body
        dome2: [4, 120, 87, 1],       // deep optical emerald center
        dome3: [52, 211, 153, 1],     // glowing rim exit
        caustic: [110, 231, 183, 0.88],
        causticCore: [236, 253, 245, 0.62],
        innerWall: [3, 62, 46, 0.52],
        innerRimTop: [236, 253, 245, 0.72],
        innerRimBot: [167, 243, 208, 0.92],
        outerRimTop: [220, 252, 238, 0.78],
        outerRimMid: [52, 211, 153, 0.58],
        outerRimBot: [110, 231, 183, 0.96],
        specWash: [240, 255, 248, 0.34],
        specArc: [255, 255, 255, 0.76],
        orbit: [52, 211, 153, 0.24],
        orbitCaustic: [110, 231, 183, 0.46],
        icon: [255, 255, 255, 1.0],
        iconGlow: [167, 243, 208, 0.62],
        iconShadow: [2, 74, 54, 0.55],
        ring: [110, 231, 183, 0.78],
        hover: [236, 255, 248, 0.28],
        fillLight: [110, 231, 183, 0.55],
        auroraA: [52, 211, 153, 0.56],
        auroraB: [16, 185, 129, 0.44],
        auroraC: [5, 150, 105, 0.34],
      },
      trouble: {
        ambientA: [245, 158, 11, 0.22],
        ambientB: [180, 83, 9, 0.11],
        shadow: [12, 6, 0, 0.56],
        dome0: [128, 76, 26, 1],      // warm smoked amber dome
        dome1: [50, 28, 11, 1],       // deep amber-obsidian core
        dome2: [28, 16, 7, 1],        // dark warm cavity
        dome3: [180, 88, 14, 1],      // bottom-right amber refraction
        caustic: [245, 158, 11, 0.66],
        causticCore: [254, 243, 199, 0.44],
        innerWall: [16, 8, 2, 0.60],
        innerRimTop: [254, 232, 178, 0.46],
        innerRimBot: [251, 191, 36, 0.76],
        outerRimTop: [253, 224, 142, 0.56],
        outerRimMid: [217, 119, 6, 0.30],
        outerRimBot: [251, 191, 36, 0.88],
        specWash: [255, 244, 214, 0.20],
        specArc: [255, 247, 224, 0.60],
        orbit: [245, 158, 11, 0.19],
        orbitCaustic: [251, 191, 36, 0.38],
        icon: [254, 243, 199, 0.98],
        iconGlow: [245, 158, 11, 0.42],
        iconShadow: [24, 10, 0, 0.62],
        ring: [251, 191, 36, 0.66],
        hover: [255, 237, 196, 0.22],
        fillLight: [245, 158, 11, 0.16],
        auroraA: [245, 158, 11, 0.0],
        auroraB: [180, 83, 9, 0.0],
        auroraC: [146, 64, 14, 0.0],
      },
      reconnecting: {
        ambientA: [245, 158, 11, 0.24],
        ambientB: [217, 119, 6, 0.12],
        shadow: [12, 6, 0, 0.52],
        dome0: [214, 156, 74, 1],
        dome1: [96, 54, 16, 1],
        dome2: [44, 24, 9, 1],
        dome3: [217, 128, 28, 1],
        caustic: [251, 191, 36, 0.62],
        causticCore: [254, 243, 199, 0.42],
        innerWall: [20, 10, 2, 0.56],
        innerRimTop: [254, 232, 178, 0.54],
        innerRimBot: [251, 191, 36, 0.78],
        outerRimTop: [253, 224, 142, 0.60],
        outerRimMid: [217, 119, 6, 0.34],
        outerRimBot: [251, 191, 36, 0.84],
        specWash: [255, 244, 214, 0.22],
        specArc: [255, 247, 224, 0.62],
        orbit: [245, 158, 11, 0.22],
        orbitCaustic: [251, 191, 36, 0.42],
        icon: [254, 243, 199, 0.98],
        iconGlow: [245, 158, 11, 0.46],
        iconShadow: [24, 10, 0, 0.58],
        ring: [251, 191, 36, 0.64],
        hover: [255, 237, 196, 0.24],
        fillLight: [245, 158, 11, 0.20],
        auroraA: [245, 158, 11, 0.0],
        auroraB: [217, 119, 6, 0.0],
        auroraC: [180, 83, 9, 0.0],
      },
    },
    light: {
      off: {
        ambientA: [5, 150, 105, 0.08],
        ambientB: [16, 185, 129, 0.04],
        shadow: [12, 48, 38, 0.16],
        dome0: [255, 255, 255, 1],    // frosted sea-glass highlight
        dome1: [243, 248, 248, 1],    // white porcelain
        dome2: [208, 224, 225, 1],    // its shade
        dome3: [200, 230, 222, 1],    // a breath of emerald at the lower edge
        caustic: [16, 185, 129, 0.20],
        causticCore: [255, 255, 255, 0.56],
        innerWall: [20, 68, 56, 0.16],
        innerRimTop: [255, 255, 255, 0.88],
        innerRimBot: [16, 185, 129, 0.42],
        outerRimTop: [255, 255, 255, 0.90],
        outerRimMid: [110, 160, 144, 0.34],
        outerRimBot: [5, 150, 105, 0.42],
        specWash: [255, 255, 255, 0.55],
        specArc: [255, 255, 255, 0.88],
        orbit: [15, 76, 60, 0.14],
        orbitCaustic: [5, 150, 105, 0.28],
        icon: [18, 42, 36, 0.88],     // deep ink emerald-slate icon
        iconGlow: [255, 255, 255, 0.0],
        iconShadow: [255, 255, 255, 0.72],
        ring: [5, 150, 105, 0.46],
        hover: [255, 255, 255, 0.42],
        fillLight: [5, 150, 105, 0.0],
        auroraA: [5, 150, 105, 0.0],
        auroraB: [16, 185, 129, 0.0],
        auroraC: [52, 211, 153, 0.0],
      },
      searching: {
        // Matches approved desktop-light.png rich jade-emerald crystal!
        ambientA: [16, 185, 129, 0.18],
        ambientB: [5, 150, 105, 0.09],
        shadow: [8, 56, 42, 0.22],
        dome0: [209, 250, 229, 1],    // luminous mint dome
        dome1: [42, 160, 120, 1],     // rich jade crystal body
        dome2: [18, 86, 66, 1],       // deep optical emerald center
        dome3: [96, 220, 174, 1],     // glowing mint caustic rim
        caustic: [110, 231, 183, 0.68],
        causticCore: [236, 253, 245, 0.62],
        innerWall: [6, 48, 36, 0.42],
        innerRimTop: [240, 255, 248, 0.78],
        innerRimBot: [110, 231, 183, 0.78],
        outerRimTop: [236, 255, 248, 0.85],
        outerRimMid: [16, 158, 114, 0.48],
        outerRimBot: [5, 150, 105, 0.76],
        specWash: [246, 255, 252, 0.38],
        specArc: [255, 255, 255, 0.84],
        orbit: [5, 150, 105, 0.22],
        orbitCaustic: [16, 185, 129, 0.44],
        icon: [255, 255, 255, 0.98],
        iconGlow: [167, 243, 208, 0.42],
        iconShadow: [6, 52, 38, 0.48],
        ring: [5, 150, 105, 0.56],
        hover: [236, 255, 248, 0.32],
        fillLight: [52, 211, 153, 0.24],
        auroraA: [5, 150, 105, 0.0],
        auroraB: [16, 185, 129, 0.0],
        auroraC: [52, 211, 153, 0.0],
      },
      connected: {
        ambientA: [16, 185, 129, 0.28],
        ambientB: [5, 150, 105, 0.14],
        shadow: [6, 70, 50, 0.24],
        dome0: [209, 250, 229, 1],    // luminous mint dome
        dome1: [32, 192, 138, 1],     // brighter jewel emerald body
        dome2: [4, 128, 92, 1],       // rich emerald core
        dome3: [110, 231, 183, 1],    // radiant mint exit rim
        caustic: [167, 243, 208, 0.86],
        causticCore: [255, 255, 255, 0.72],
        innerWall: [4, 72, 52, 0.34],
        innerRimTop: [255, 255, 255, 0.90],
        innerRimBot: [167, 243, 208, 0.90],
        outerRimTop: [255, 255, 255, 0.94],
        outerRimMid: [16, 185, 129, 0.62],
        outerRimBot: [5, 150, 105, 0.88],
        specWash: [255, 255, 255, 0.42],
        specArc: [255, 255, 255, 0.92],
        orbit: [5, 150, 105, 0.26],
        orbitCaustic: [16, 185, 129, 0.52],
        icon: [255, 255, 255, 1.0],
        iconGlow: [209, 250, 229, 0.58],
        iconShadow: [4, 72, 52, 0.44],
        ring: [5, 150, 105, 0.62],
        hover: [255, 255, 255, 0.34],
        fillLight: [167, 243, 208, 0.52],
        auroraA: [5, 150, 105, 0.24],
        auroraB: [16, 185, 129, 0.20],
        auroraC: [52, 211, 153, 0.16],
      },
      trouble: {
        ambientA: [245, 158, 11, 0.22],
        ambientB: [217, 119, 6, 0.10],
        shadow: [120, 58, 8, 0.22],
        dome0: [254, 243, 199, 1],    // warm honey-amber glass dome
        dome1: [245, 158, 11, 1],     // rich amber crystal body
        dome2: [164, 78, 10, 1],      // deep caramel-amber center
        dome3: [253, 230, 138, 1],    // bright gold caustic exit
        caustic: [253, 224, 71, 0.72],
        causticCore: [255, 251, 235, 0.68],
        innerWall: [120, 53, 15, 0.38],
        innerRimTop: [255, 251, 235, 0.86],
        innerRimBot: [253, 224, 142, 0.84],
        outerRimTop: [255, 251, 235, 0.90],
        outerRimMid: [217, 119, 6, 0.48],
        outerRimBot: [180, 83, 9, 0.74],
        specWash: [255, 251, 235, 0.42],
        specArc: [255, 255, 255, 0.86],
        orbit: [180, 83, 9, 0.22],
        orbitCaustic: [217, 119, 6, 0.44],
        icon: [255, 255, 255, 1.0],
        iconGlow: [254, 243, 199, 0.46],
        iconShadow: [120, 53, 15, 0.50],
        ring: [217, 119, 6, 0.56],
        hover: [255, 251, 235, 0.36],
        fillLight: [251, 191, 36, 0.20],
        auroraA: [245, 158, 11, 0.0],
        auroraB: [217, 119, 6, 0.0],
        auroraC: [180, 83, 9, 0.0],
      },
      reconnecting: {
        ambientA: [245, 158, 11, 0.20],
        ambientB: [217, 119, 6, 0.09],
        shadow: [120, 58, 8, 0.18],
        dome0: [255, 247, 216, 1],
        dome1: [245, 182, 70, 1],
        dome2: [184, 98, 18, 1],
        dome3: [253, 230, 138, 1],
        caustic: [253, 224, 71, 0.68],
        causticCore: [255, 251, 235, 0.64],
        innerWall: [120, 53, 15, 0.30],
        innerRimTop: [255, 251, 235, 0.86],
        innerRimBot: [253, 224, 142, 0.82],
        outerRimTop: [255, 251, 235, 0.90],
        outerRimMid: [217, 119, 6, 0.44],
        outerRimBot: [180, 83, 9, 0.72],
        specWash: [255, 251, 235, 0.44],
        specArc: [255, 255, 255, 0.86],
        orbit: [180, 83, 9, 0.20],
        orbitCaustic: [217, 119, 6, 0.42],
        icon: [255, 255, 255, 1.0],
        iconGlow: [254, 243, 199, 0.48],
        iconShadow: [120, 53, 15, 0.46],
        ring: [217, 119, 6, 0.54],
        hover: [255, 251, 235, 0.36],
        fillLight: [251, 191, 36, 0.20],
        auroraA: [245, 158, 11, 0.0],
        auroraB: [217, 119, 6, 0.0],
        auroraC: [180, 83, 9, 0.0],
      },
    },
  };

  const NODE_COLORS = {
    dark: {
      waiting: [110, 231, 183],
      trying: [52, 211, 153],
      failed: [139, 155, 180], // #8b9bb4
      skipped: [120, 138, 160],
      chosen: [167, 243, 208],
    },
    light: {
      waiting: [16, 185, 129],
      trying: [5, 150, 105],
      failed: [148, 163, 184], // #94a3b8
      skipped: [132, 148, 166],
      chosen: [52, 211, 153],
    },
  };

  /* -------------------------------------------------------------------------- */
  /* Exact Decelerating Curve: cubic-bezier(0.22, 1, 0.36, 1)                   */
  /* -------------------------------------------------------------------------- */

  function sampleBezier(t, p1, p2) {
    const u = 1 - t;
    return 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t;
  }

  function sampleBezierSlope(t, p1, p2) {
    const u = 1 - t;
    return 3 * u * u * p1 + 6 * u * t * (p2 - p1) + 3 * t * t * (1 - p2);
  }

  function easeOutLens(x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    // Newton-Raphson for X(t) = x on cubic-bezier(0.22, 1, 0.36, 1)
    let t = x;
    for (let i = 0; i < 6; i++) {
      const err = sampleBezier(t, 0.22, 0.36) - x;
      if (Math.abs(err) < 1e-5) break;
      const slope = sampleBezierSlope(t, 0.22, 0.36);
      if (Math.abs(slope) < 1e-5) break;
      t -= err / slope;
    }
    if (t < 0 || t > 1 || Number.isNaN(t)) {
      let lo = 0;
      let hi = 1;
      t = x;
      for (let i = 0; i < 10; i++) {
        const val = sampleBezier(t, 0.22, 0.36);
        if (val < x) lo = t;
        else hi = t;
        t = (lo + hi) * 0.5;
      }
    }
    return sampleBezier(t, 1.0, 1.0);
  }

  /* -------------------------------------------------------------------------- */
  /* Retargetable Track & Color Helpers                                         */
  /* -------------------------------------------------------------------------- */

  class Track {
    constructor(initial = 0) {
      this.value = initial;
      this.from = initial;
      this.to = initial;
      this.elapsed = 0;
      this.duration = 0;
    }

    snap(target) {
      this.value = target;
      this.from = target;
      this.to = target;
      this.elapsed = 0;
      this.duration = 0;
    }

    toTarget(target, durationMs, instant = false) {
      if (instant || durationMs <= 0) {
        this.snap(target);
        return;
      }
      if (Math.abs(this.to - target) < 1e-5 && this.duration > 0) return;
      if (Math.abs(this.value - target) < 1e-5) {
        this.snap(target);
        return;
      }
      this.from = this.value;
      this.to = target;
      this.elapsed = 0;
      this.duration = durationMs;
    }

    step(dtMs) {
      if (this.duration <= 0) return false;
      this.elapsed += dtMs;
      if (this.elapsed >= this.duration) {
        this.value = this.to;
        this.duration = 0;
        return false;
      }
      const p = easeOutLens(this.elapsed / this.duration);
      this.value = this.from + (this.to - this.from) * p;
      return true;
    }

    get active() {
      return this.duration > 0;
    }
  }

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function rgba(c, alphaScale = 1) {
    const a = clamp(c[3] * alphaScale, 0, 1);
    return `rgba(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])},${a.toFixed(4)})`;
  }

  function blendColor(out, key, weights, themeMix) {
    const dOff = PALETTES.dark.off[key];
    const dSea = PALETTES.dark.searching[key];
    const dCon = PALETTES.dark.connected[key];
    const dTrb = PALETTES.dark.trouble[key];
    const dRec = PALETTES.dark.reconnecting[key];
    const lOff = PALETTES.light.off[key];
    const lSea = PALETTES.light.searching[key];
    const lCon = PALETTES.light.connected[key];
    const lTrb = PALETTES.light.trouble[key];
    const lRec = PALETTES.light.reconnecting[key];

    const w0 = weights.off;
    const w1 = weights.searching;
    const w2 = weights.connected;
    const w3 = weights.trouble;
    const w4 = weights.reconnecting || 0;
    const wSum = w0 + w1 + w2 + w3 + w4 || 1;
    const k0 = w0 / wSum;
    const k1 = w1 / wSum;
    const k2 = w2 / wSum;
    const k3 = w3 / wSum;
    const k4 = w4 / wSum;
    const tm = themeMix;
    const im = 1 - tm;

    for (let i = 0; i < 4; i++) {
      const dv = dOff[i] * k0 + dSea[i] * k1 + dCon[i] * k2 + dTrb[i] * k3 + dRec[i] * k4;
      const lv = lOff[i] * k0 + lSea[i] * k1 + lCon[i] * k2 + lTrb[i] * k3 + lRec[i] * k4;
      out[i] = dv * im + lv * tm;
    }
  }

  const COLOR_KEYS = Object.keys(PALETTES.dark.off);

  function createBlendedPalette() {
    const p = {};
    for (const k of COLOR_KEYS) {
      p[k] = [0, 0, 0, 0];
    }
    return p;
  }

  /* -------------------------------------------------------------------------- */
  /* Lens Component                                                             */
  /* -------------------------------------------------------------------------- */

  class Lens {
    constructor(button, options = {}) {
      if (!button || typeof button.appendChild !== 'function') {
        throw new TypeError('Lens requires a host button element.');
      }

      this._host = button;
      this._destroyed = false;

      const initialTheme = options.theme === 'light' ? 'light' : 'dark';
      const initialState = VALID_STATES.includes(options.state) ? options.state : 'off';

      this._themeName = initialTheme;
      this._stateName = initialState;
      this._themeMix = new Track(initialTheme === 'light' ? 1 : 0);

      // State weights: always sum smoothly, never jump on mid-motion switch
      this._weights = {
        off: new Track(initialState === 'off' ? 1 : 0),
        searching: new Track(initialState === 'searching' ? 1 : 0),
        connected: new Track(initialState === 'connected' ? 1 : 0),
        trouble: new Track(initialState === 'trouble' ? 1 : 0),
        reconnecting: new Track(initialState === 'reconnecting' ? 1 : 0),
      };

      // Host attributes (keep button ordinary & focusable)
      this._hadLensClass = button.classList.contains('pw-lens');
      this._prevThemeAttr = button.getAttribute('data-theme');
      this._prevStateAttr = button.getAttribute('data-state');
      button.classList.add('pw-lens');
      button.setAttribute('data-theme', initialTheme);
      button.setAttribute('data-state', initialState);

      // Decorative aria-hidden canvas
      const canvas = document.createElement('canvas');
      canvas.className = 'pw-lens-canvas';
      canvas.setAttribute('aria-hidden', 'true');
      canvas.setAttribute('role', 'presentation');
      button.appendChild(canvas);
      this._canvas = canvas;
      this._ctx = canvas.getContext('2d', { alpha: true });

      // Cached sizing (never read layout in rAF)
      this._size = Math.max(48, button.clientWidth || 200);
      this._dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);

      // Motion state
      this._time = 0; // accumulated animation seconds
      this._rafId = 0;
      this._lastTs = 0;
      this._lastDrawTs = 0;
      this._idleSince = 0;

      // Visibility & reduced motion
      this._docVisible = document.visibilityState !== 'hidden';
      this._hostVisible = true;
      this._inView = true;
      this._reducedMq = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
      this._reduced = Boolean((this._reducedMq && this._reducedMq.matches) || document.documentElement.dataset.reducedMotion === 'true');

      // Press spring (only for finger/pointer/keyboard push)
      this._isPressed = false;
      this._scale = 1;
      this._scaleVel = 0;
      this._scaleTarget = 1;

      // Outward ripple rings (max 4 concurrent)
      this._ripples = [];

      // Pointer hover light
      this._hoverAlpha = new Track(0);
      this._hoverX = 0;
      this._hoverY = 0;
      this._hoverTargetX = 0;
      this._hoverTargetY = 0;

      // Progress arc
      this._progressValue = new Track(0);
      this._progressAlpha = new Track(0);
      this._progressTarget = null;

      // Connected fill wave, rim flare, aurora wave & disconnect downward drain
      this._entryPoint = { x: 0, y: 0 };
      this._fillWave = new Track(initialState === 'connected' ? 1 : 0);
      this._fillActive = false;
      this._rimFlare = 0;
      this._rimFlareElapsed = -1; // -1 inactive
      this._auroraWave = 0;
      this._auroraWaveElapsed = -1;
      this._drainActive = false;
      this._drainElapsed = 0;
      this._drainOriginPower = 0;

      // Way nodes map keyed by id
      this._nodes = new Map();
      this._hasCustomWays = false;
      if (initialState === 'searching') {
        this._ensureDefaultWays();
      }

      // Pre-allocated color blend scratch palette (zero GC in rAF)
      this._palette = createBlendedPalette();
      this._weightSnapshot = { off: 0, searching: 0, connected: 0, trouble: 0, reconnecting: 0 };

      // Bind handlers
      this._onResize = this._handleResize.bind(this);
      this._onVisibility = this._handleVisibility.bind(this);
      this._onTab = this._handleVisibility.bind(this);
      this._onReducedChange = this._handleReducedChange.bind(this);
      this._onPointerEnter = this._handlePointerEnter.bind(this);
      this._onPointerMove = this._handlePointerMove.bind(this);
      this._onPointerLeave = this._handlePointerLeave.bind(this);
      this._onPointerDown = this._handlePointerDown.bind(this);
      this._onPointerUp = this._handlePointerUp.bind(this);
      this._onKeyDown = this._handleKeyDown.bind(this);
      this._onKeyUp = this._handleKeyUp.bind(this);
      this._onBlur = this._handleBlur.bind(this);
      this._tick = this._loop.bind(this);

      // Attach observers & listeners
      this._resizeCanvas();
      if (typeof ResizeObserver !== 'undefined') {
        this._ro = new ResizeObserver(this._onResize);
        this._ro.observe(button);
      }
      if (typeof IntersectionObserver !== 'undefined') {
        this._io = new IntersectionObserver(
          (entries) => {
            const entry = entries[0];
            this._inView = entry ? entry.isIntersecting : true;
            this._syncLoop();
          },
          { rootMargin: '64px' }
        );
        this._io.observe(button);
      }
      document.addEventListener('visibilitychange', this._onVisibility);
      document.addEventListener('pwb:tab', this._onTab);
      if (this._reducedMq) {
        if (this._reducedMq.addEventListener) {
          this._reducedMq.addEventListener('change', this._onReducedChange);
        } else if (this._reducedMq.addListener) {
          this._reducedMq.addListener(this._onReducedChange);
        }
      }

      button.addEventListener('pointerenter', this._onPointerEnter);
      button.addEventListener('pointermove', this._onPointerMove);
      button.addEventListener('pointerleave', this._onPointerLeave);
      button.addEventListener('pointerdown', this._onPointerDown);
      button.addEventListener('pointerup', this._onPointerUp);
      button.addEventListener('pointercancel', this._onPointerUp);
      button.addEventListener('keydown', this._onKeyDown);
      button.addEventListener('keyup', this._onKeyUp);
      button.addEventListener('blur', this._onBlur);

      this._render();
      this._syncLoop();
    }

    /* ------------------------------------------------------------------------ */
    /* Public API                                                               */
    /* ------------------------------------------------------------------------ */

    state(next) {
      if (next === undefined) return this._stateName;
      if (this._destroyed || !VALID_STATES.includes(next)) return this;
      const prev = this._stateName;
      if (prev === next) return this;

      const prevConn = this._weights.connected.value;
      const prevLit = Math.max(prevConn, this._weights.trouble.value * 0.65);

      this._stateName = next;
      this._idleSince = 0;
      this._host.setAttribute('data-state', next);

      const instant = this._reduced;

      // Retarget state weights smoothly from wherever they currently are
      for (const s of VALID_STATES) {
        this._weights[s].toTarget(s === next ? 1 : 0, DUR_SLOW, instant);
      }

      if (next === 'reconnecting') {
        this._drainActive = false;
        this._fillActive = false;
        this._rimFlareElapsed = -1;
        this._rimFlare = 0;
        this._auroraWaveElapsed = -1;
        this._auroraWave = 0;
        for (const node of this._nodes.values()) {
          node.alpha.toTarget(0, DUR_MEDIUM, instant);
        }
      } else if (next === 'searching') {
        if (!this._hasCustomWays) {
          this._ensureDefaultWays();
        }
        this._drainActive = false;
        this._fillActive = false;
        // Clear fade-finished stale nodes if re-entering search
        for (const [id, node] of this._nodes) {
          if (node.isAmbient && !this._hasCustomWays) {
            node.alpha.toTarget(1, DUR_MEDIUM, instant);
          } else if (node.alpha.value < 0.02 && (node.state === 'failed' || node.state === 'skipped')) {
            this._nodes.delete(id);
          }
        }
      } else if (next === 'connected') {
        this._drainActive = false;
        // Check if any node is marked chosen to anchor fill entry point
        let chosen = null;
        for (const node of this._nodes.values()) {
          if (node.state === 'chosen') {
            chosen = node;
            break;
          }
        }
        if (chosen) {
          const len = Math.hypot(chosen.x, chosen.y) || 1;
          this._entryPoint.x = clamp(chosen.x / len, -1, 1);
          this._entryPoint.y = clamp(chosen.y / len, -1, 1);
        } else if (prev !== 'connected') {
          this._entryPoint.x = 0;
          this._entryPoint.y = 0;
        }

        if (instant) {
          this._fillWave.snap(1);
          this._fillActive = false;
          this._rimFlare = 0;
          this._rimFlareElapsed = -1;
          this._auroraWave = 0;
          this._auroraWaveElapsed = -1;
        } else {
          // Start fill wave from current visible illumination so interruptions never jump
          const startFill = prevConn > 0.05 ? clamp(prevConn * 0.65, 0, 0.9) : 0;
          this._fillWave.snap(startFill);
          this._fillWave.toTarget(1, DUR_SLOW, false);
          this._fillActive = true;
          this._rimFlareElapsed = 0;
          this._auroraWaveElapsed = 0;
        }

        // Quietly fade remaining non-chosen nodes when connected
        for (const node of this._nodes.values()) {
          if (node.state === 'chosen') {
            node.spiralActive = true;
            node.alpha.toTarget(0, DUR_SLOW, instant);
          } else {
            node.alpha.toTarget(0, DUR_MEDIUM, instant);
          }
        }
      } else if (next === 'trouble') {
        this._drainActive = false;
        this._fillActive = false;
        this._rimFlareElapsed = -1;
        this._rimFlare = 0;
        this._auroraWaveElapsed = -1;
        this._auroraWave = 0;
        // Quietly dissolve searching nodes without shaking
        for (const node of this._nodes.values()) {
          node.alpha.toTarget(0, DUR_MEDIUM, instant);
        }
      } else if (next === 'off') {
        this._fillActive = false;
        this._rimFlareElapsed = -1;
        this._rimFlare = 0;
        this._auroraWaveElapsed = -1;
        this._auroraWave = 0;

        // Disconnecting: downward drain faster (220ms) than the fill-in (400ms)
        if (!instant && prevLit > 0.15) {
          this._drainActive = true;
          this._drainElapsed = 0;
          this._drainOriginPower = clamp(prevConn > 0.1 ? prevConn : prevLit, 0, 1);
          // Speed up connected weight decay slightly while draining so glass empties cleanly
          this._weights.connected.toTarget(0, DUR_MEDIUM, false);
          this._weights.off.toTarget(1, DUR_MEDIUM, false);
        } else {
          this._drainActive = false;
        }

        for (const node of this._nodes.values()) {
          node.alpha.toTarget(0, DUR_MEDIUM, instant);
        }
      }

      if (instant) {
        this._render();
      }
      this._syncLoop();
      return this;
    }

    ways(list) {
      if (this._destroyed || !Array.isArray(list)) return this;
      this._hasCustomWays = true;
      this._idleSince = 0;

      // Remove ambient default nodes smoothly
      for (const [id, node] of this._nodes) {
        if (node.isAmbient) {
          this._nodes.delete(id);
        }
      }

      const instant = this._reduced;
      const count = Math.max(list.length, 1);
      const seen = new Set();

      list.forEach((item, idx) => {
        if (!item || item.id === undefined || item.id === null) return;
        const id = String(item.id);
        const wState = VALID_WAY_STATES.includes(item.state) ? item.state : 'waiting';
        seen.add(id);

        let node = this._nodes.get(id);
        if (!node) {
          const orbitIdx = idx % 3;
          const baseAngle = -HALF_PI + (idx * TAU) / count + orbitIdx * 0.42;
          const orbitR = ORBIT_RATIOS[orbitIdx];
          const pal = NODE_COLORS[this._themeName][wState];
          node = {
            id,
            isAmbient: false,
            state: wState,
            orbitIdx,
            angle: baseAngle,
            radius: orbitR,
            speed: wState === 'trying' ? ORBIT_SPEEDS_TRY[orbitIdx] : ORBIT_SPEEDS_WAIT[orbitIdx],
            targetSpeed: wState === 'trying' ? ORBIT_SPEEDS_TRY[orbitIdx] : ORBIT_SPEEDS_WAIT[orbitIdx],
            alpha: new Track(instant ? 1 : 0),
            glow: new Track(wState === 'trying' ? 1 : wState === 'chosen' ? 1.15 : 0.42),
            dotRadius: new Track(
              wState === 'chosen' ? NODE_RADIUS_CHOSEN : wState === 'trying' ? NODE_RADIUS_TRY : NODE_RADIUS_WAIT
            ),
            trailLen: new Track(wState === 'trying' ? NODE_TRAIL_TRY : wState === 'waiting' ? NODE_TRAIL_WAIT : 0),
            cr: new Track(pal[0]),
            cg: new Track(pal[1]),
            cb: new Track(pal[2]),
            drift: 0,
            spiralProgress: 0,
            spiralStartR: orbitR,
            spiralActive: false,
            entryRecorded: false,
            x: Math.cos(baseAngle) * orbitR,
            y: Math.sin(baseAngle) * orbitR,
            history: [],
          };
          if (wState === 'waiting' || wState === 'trying' || wState === 'chosen') {
            node.alpha.toTarget(1, DUR_MEDIUM, instant);
          } else if (wState === 'skipped') {
            node.alpha.toTarget(0.16, DUR_MEDIUM, instant);
          } else if (wState === 'failed') {
            node.alpha.toTarget(0.55, DUR_FAST, instant);
          }
          this._nodes.set(id, node);
        } else {
          const changed = node.state !== wState;
          node.state = wState;
          node.orbitIdx = idx % 3;
          const pal = NODE_COLORS[this._themeName][wState];
          node.cr.toTarget(pal[0], DUR_MEDIUM, instant);
          node.cg.toTarget(pal[1], DUR_MEDIUM, instant);
          node.cb.toTarget(pal[2], DUR_MEDIUM, instant);

          if (wState === 'waiting') {
            node.spiralActive = false;
            node.drift = 0;
            node.targetSpeed = ORBIT_SPEEDS_WAIT[node.orbitIdx];
            node.alpha.toTarget(1, DUR_MEDIUM, instant);
            node.glow.toTarget(0.42, DUR_MEDIUM, instant);
            node.dotRadius.toTarget(NODE_RADIUS_WAIT, DUR_MEDIUM, instant);
            node.trailLen.toTarget(NODE_TRAIL_WAIT, DUR_MEDIUM, instant);
          } else if (wState === 'trying') {
            node.spiralActive = false;
            node.drift = 0;
            node.targetSpeed = ORBIT_SPEEDS_TRY[node.orbitIdx];
            node.alpha.toTarget(1, DUR_FAST, instant);
            node.glow.toTarget(1.0, DUR_FAST, instant);
            node.dotRadius.toTarget(NODE_RADIUS_TRY, DUR_MEDIUM, instant);
            node.trailLen.toTarget(NODE_TRAIL_TRY, DUR_MEDIUM, instant);
          } else if (wState === 'failed') {
            node.spiralActive = false;
            node.targetSpeed = NODE_SPEED_FAIL_TARGET;
            node.glow.toTarget(0.08, DUR_MEDIUM, instant);
            node.dotRadius.toTarget(NODE_RADIUS_WAIT * 0.82, DUR_MEDIUM, instant);
            node.trailLen.toTarget(0, DUR_FAST, instant);
            if (changed || node.alpha.to > 0) {
              node.alpha.toTarget(0, DUR_NODE_FAIL_FADE, instant);
            }
          } else if (wState === 'skipped') {
            node.spiralActive = false;
            node.targetSpeed = NODE_SPEED_SKIP_TARGET;
            node.glow.toTarget(0.0, DUR_MEDIUM, instant);
            node.dotRadius.toTarget(NODE_RADIUS_WAIT * 0.72, DUR_MEDIUM, instant);
            node.trailLen.toTarget(0, DUR_FAST, instant);
            if (changed || node.alpha.to > 0) {
              node.alpha.toTarget(0, DUR_NODE_SKIP_FADE, instant);
            }
          } else if (wState === 'chosen') {
            node.targetSpeed = NODE_SPEED_CHOSEN;
            node.alpha.toTarget(1, DUR_FAST, instant);
            node.glow.toTarget(1.22, DUR_FAST, instant);
            node.dotRadius.toTarget(NODE_RADIUS_CHOSEN, DUR_FAST, instant);
            node.trailLen.toTarget(NODE_TRAIL_TRY * 1.15, DUR_FAST, instant);
            if (changed || !node.spiralActive) {
              node.spiralActive = true;
              node.spiralProgress = 0;
              node.spiralStartR = node.radius;
              node.entryRecorded = false;
              node.history = [];
            }
            // Precompute approximate entry point on glass rim for immediate connect handoff
            const predictedAngle = node.angle + NODE_SPEED_CHOSEN * 0.24;
            this._entryPoint.x = Math.cos(predictedAngle);
            this._entryPoint.y = Math.sin(predictedAngle);
          }
        }
      });

      // Fade out removed ways smoothly
      for (const [id, node] of this._nodes) {
        if (!seen.has(id)) {
          node.alpha.toTarget(0, DUR_MEDIUM, instant);
          if (instant) this._nodes.delete(id);
        }
      }

      if (instant) {
        this._render();
      }
      this._syncLoop();
      return this;
    }

    progress(value) {
      if (this._destroyed) return this;
      this._idleSince = 0;
      const instant = this._reduced;
      if (value === null || value === undefined || Number.isNaN(Number(value))) {
        this._progressTarget = null;
        this._progressAlpha.toTarget(0, DUR_MEDIUM, instant);
      } else {
        const clamped = clamp(Number(value), 0, 1);
        if (this._progressTarget === null && this._progressAlpha.value < 0.05) {
          this._progressValue.snap(clamped);
        } else {
          this._progressValue.toTarget(clamped, DUR_MEDIUM, instant);
        }
        this._progressTarget = clamped;
        this._progressAlpha.toTarget(1, DUR_MEDIUM, instant);
      }
      if (instant) this._render();
      this._syncLoop();
      return this;
    }

    press(point) {
      if (this._destroyed) return this;
      this._idleSince = 0;
      this._isPressed = true;
      this._scaleTarget = SPRING_PRESSED_SCALE;

      let px = 0;
      let py = 0;
      if (point && typeof point.x === 'number' && typeof point.y === 'number') {
        const dist = Math.hypot(point.x, point.y);
        if (dist > 0.85) {
          px = (point.x / dist) * 0.85;
          py = (point.y / dist) * 0.85;
        } else {
          px = point.x;
          py = point.y;
        }
      }

      if (this._reduced) {
        this._scale = 1;
        this._scaleVel = 0;
        this._render();
        return this;
      }

      this._scaleVel += SPRING_PRESS_IMPULSE;

      // Outward light ring from press point (max 4 concurrent)
      if (this._ripples.length >= 4) {
        this._ripples.shift();
      }
      this._ripples.push({
        x: px,
        y: py,
        elapsed: 0,
        duration: DUR_SLOW,
      });

      this._syncLoop();
      return this;
    }

    release() {
      if (this._destroyed) return this;
      this._idleSince = 0;
      this._isPressed = false;
      this._scaleTarget = 1.0;
      if (this._reduced) {
        this._scale = 1;
        this._scaleVel = 0;
        this._render();
        return this;
      }
      this._syncLoop();
      return this;
    }

    theme(next) {
      if (next === undefined) return this._themeName;
      if (this._destroyed || (next !== 'dark' && next !== 'light')) return this;
      if (this._themeName === next) return this;
      this._themeName = next;
      this._idleSince = 0;
      this._host.setAttribute('data-theme', next);
      const instant = this._reduced;
      this._themeMix.toTarget(next === 'light' ? 1 : 0, DUR_MEDIUM, instant);

      // Retarget active node colors smoothly
      for (const node of this._nodes.values()) {
        const pal = NODE_COLORS[next][node.state] || NODE_COLORS[next].waiting;
        node.cr.toTarget(pal[0], DUR_MEDIUM, instant);
        node.cg.toTarget(pal[1], DUR_MEDIUM, instant);
        node.cb.toTarget(pal[2], DUR_MEDIUM, instant);
      }

      if (instant) this._render();
      this._syncLoop();
      return this;
    }

    setVisible(visible) {
      this._hostVisible = Boolean(visible);
      if (this._hostVisible) {
        this._idleSince = 0;
        this._resizeCanvas();
        this._render();
      }
      this._syncLoop();
      return this;
    }

    destroy() {
      if (this._destroyed) return;
      this._destroyed = true;

      if (this._rafId) {
        cancelAnimationFrame(this._rafId);
        this._rafId = 0;
      }
      if (this._ro) {
        this._ro.disconnect();
        this._ro = null;
      }
      if (this._io) {
        this._io.disconnect();
        this._io = null;
      }
      document.removeEventListener('visibilitychange', this._onVisibility);
      document.removeEventListener('pwb:tab', this._onTab);
      if (this._reducedMq) {
        if (this._reducedMq.removeEventListener) {
          this._reducedMq.removeEventListener('change', this._onReducedChange);
        } else if (this._reducedMq.removeListener) {
          this._reducedMq.removeListener(this._onReducedChange);
        }
        this._reducedMq = null;
      }

      const b = this._host;
      b.removeEventListener('pointerenter', this._onPointerEnter);
      b.removeEventListener('pointermove', this._onPointerMove);
      b.removeEventListener('pointerleave', this._onPointerLeave);
      b.removeEventListener('pointerdown', this._onPointerDown);
      b.removeEventListener('pointerup', this._onPointerUp);
      b.removeEventListener('pointercancel', this._onPointerUp);
      b.removeEventListener('keydown', this._onKeyDown);
      b.removeEventListener('keyup', this._onKeyUp);
      b.removeEventListener('blur', this._onBlur);

      if (this._canvas && this._canvas.parentNode === b) {
        b.removeChild(this._canvas);
      }
      if (!this._hadLensClass) {
        b.classList.remove('pw-lens');
      }
      if (this._prevThemeAttr === null) b.removeAttribute('data-theme');
      else b.setAttribute('data-theme', this._prevThemeAttr);
      if (this._prevStateAttr === null) b.removeAttribute('data-state');
      else b.setAttribute('data-state', this._prevStateAttr);

      this._nodes.clear();
      this._ripples.length = 0;
      this._ctx = null;
    }

    /* ------------------------------------------------------------------------ */
    /* Internal Ways & Event Handlers                                           */
    /* ------------------------------------------------------------------------ */

    _ensureDefaultWays() {
      const instant = this._reduced;
      const defaults = [
        { id: '__pw_default_0', orbitIdx: 0, state: 'waiting', angle: -HALF_PI - 0.65 },
        { id: '__pw_default_1', orbitIdx: 1, state: 'trying', angle: Math.PI * 0.18 },
        { id: '__pw_default_2', orbitIdx: 2, state: 'waiting', angle: Math.PI * 0.92 },
      ];
      for (const d of defaults) {
        const existing = this._nodes.get(d.id);
        if (existing) {
          existing.alpha.toTarget(1, DUR_MEDIUM, instant);
          continue;
        }
        const pal = NODE_COLORS[this._themeName][d.state];
        const orbitR = ORBIT_RATIOS[d.orbitIdx];
        const node = {
          id: d.id,
          isAmbient: true,
          state: d.state,
          orbitIdx: d.orbitIdx,
          angle: d.angle,
          radius: orbitR,
          speed: d.state === 'trying' ? ORBIT_SPEEDS_TRY[d.orbitIdx] : ORBIT_SPEEDS_WAIT[d.orbitIdx],
          targetSpeed: d.state === 'trying' ? ORBIT_SPEEDS_TRY[d.orbitIdx] : ORBIT_SPEEDS_WAIT[d.orbitIdx],
          alpha: new Track(instant ? 1 : 0),
          glow: new Track(d.state === 'trying' ? 1.0 : 0.48),
          dotRadius: new Track(d.state === 'trying' ? NODE_RADIUS_TRY : NODE_RADIUS_WAIT),
          trailLen: new Track(d.state === 'trying' ? NODE_TRAIL_TRY : NODE_TRAIL_WAIT),
          cr: new Track(pal[0]),
          cg: new Track(pal[1]),
          cb: new Track(pal[2]),
          drift: 0,
          spiralProgress: 0,
          spiralStartR: orbitR,
          spiralActive: false,
          entryRecorded: false,
          x: Math.cos(d.angle) * orbitR,
          y: Math.sin(d.angle) * orbitR,
          history: [],
        };
        node.alpha.toTarget(1, DUR_MEDIUM, instant);
        this._nodes.set(d.id, node);
      }
    }

    _pointFromEvent(e) {
      const rect = this._host.getBoundingClientRect();
      const cx = rect.left + rect.width * 0.5;
      const cy = rect.top + rect.height * 0.5;
      const r = Math.max(1, Math.min(rect.width, rect.height) * GLASS_RADIUS_RATIO);
      return {
        x: (e.clientX - cx) / r,
        y: (e.clientY - cy) / r,
      };
    }

    _handleResize() {
      if (this._destroyed) return;
      this._idleSince = 0;
      this._resizeCanvas();
      this._render();
    }

    _resizeCanvas() {
      const w = this._host.clientWidth || 200;
      const h = this._host.clientHeight || w;
      this._size = Math.max(48, Math.min(w, h));
      this._dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      const logical = this._size * CANVAS_BLEED_RATIO;
      const px = Math.round(logical * this._dpr);
      if (this._canvas.width !== px || this._canvas.height !== px) {
        this._canvas.width = px;
        this._canvas.height = px;
      }
    }

    _handleVisibility() {
      this._docVisible = document.visibilityState !== 'hidden' && present();
      if (!this._docVisible && this._rafId) {
        cancelAnimationFrame(this._rafId);
        this._rafId = 0;
        this._lastTs = 0;
      } else if (this._docVisible) {
        this._idleSince = 0;
        this._lastTs = 0;
        this._syncLoop();
      }
    }

    _handleReducedChange(e) {
      this._reduced = Boolean(e && e.matches);
      if (this._reduced) {
        this._snapAll();
        this._render();
      }
      this._syncLoop();
    }

    _handlePointerEnter(e) {
      if (this._destroyed) return;
      this._idleSince = 0;
      const pt = this._pointFromEvent(e);
      this._hoverTargetX = clamp(pt.x, -1, 1);
      this._hoverTargetY = clamp(pt.y, -1, 1);
      if (this._hoverAlpha.value < 0.02) {
        this._hoverX = this._hoverTargetX;
        this._hoverY = this._hoverTargetY;
      }
      this._hoverAlpha.toTarget(1, DUR_FAST, this._reduced);
      if (this._reduced) this._render();
      this._syncLoop();
    }

    _handlePointerMove(e) {
      if (this._destroyed) return;
      this._idleSince = 0;
      const pt = this._pointFromEvent(e);
      this._hoverTargetX = clamp(pt.x, -1, 1);
      this._hoverTargetY = clamp(pt.y, -1, 1);
      if (this._hoverAlpha.to < 1) {
        this._hoverAlpha.toTarget(1, DUR_FAST, this._reduced);
      }
      if (this._reduced) this._render();
      this._syncLoop();
    }

    _handlePointerLeave() {
      if (this._destroyed) return;
      this._idleSince = 0;
      this._hoverAlpha.toTarget(0, DUR_MEDIUM, this._reduced);
      if (this._isPressed) {
        this.release();
      } else {
        if (this._reduced) this._render();
        this._syncLoop();
      }
    }

    _handlePointerDown(e) {
      if (this._destroyed || e.button > 0) return;
      const pt = this._pointFromEvent(e);
      this._hoverTargetX = clamp(pt.x, -1, 1);
      this._hoverTargetY = clamp(pt.y, -1, 1);
      this.press(pt);
    }

    _handlePointerUp() {
      if (this._destroyed) return;
      if (this._isPressed) this.release();
    }

    _handleKeyDown(e) {
      if (this._destroyed || e.repeat) return;
      if (e.key === ' ' || e.key === 'Enter') {
        this.press({ x: 0, y: 0 });
      }
    }

    _handleKeyUp(e) {
      if (this._destroyed) return;
      if (e.key === ' ' || e.key === 'Enter') {
        this.release();
      }
    }

    _handleBlur() {
      if (this._destroyed) return;
      if (this._isPressed) this.release();
    }

    _snapAll() {
      this._themeMix.snap(this._themeName === 'light' ? 1 : 0);
      for (const s of VALID_STATES) {
        this._weights[s].snap(s === this._stateName ? 1 : 0);
      }
      this._fillWave.snap(this._stateName === 'connected' ? 1 : 0);
      this._fillActive = false;
      this._drainActive = false;
      this._rimFlare = 0;
      this._rimFlareElapsed = -1;
      this._auroraWave = 0;
      this._auroraWaveElapsed = -1;
      this._scale = 1;
      this._scaleVel = 0;
      this._ripples.length = 0;
      this._hoverAlpha.snap(0);
      this._progressAlpha.snap(this._progressTarget === null ? 0 : 1);
      if (this._progressTarget !== null) this._progressValue.snap(this._progressTarget);
    }

    /* ------------------------------------------------------------------------ */
    /* Animation Loop & Frame Rate Budget                                       */
    /* ------------------------------------------------------------------------ */

    _hasFastTransient() {
      if (this._themeMix.active) return true;
      for (const s of VALID_STATES) {
        if (this._weights[s].active) return true;
      }
      if (this._fillActive || this._drainActive) return true;
      if (this._rimFlareElapsed >= 0 || this._auroraWaveElapsed >= 0) return true;
      if (this._ripples.length > 0) return true;
      if (Math.abs(this._scale - this._scaleTarget) > 0.0004 || Math.abs(this._scaleVel) > 0.002) {
        return true;
      }
      if (this._hoverAlpha.active) return true;
      if (this._hoverAlpha.value > 0.01 &&
        (Math.abs(this._hoverX - this._hoverTargetX) > 0.004 ||
          Math.abs(this._hoverY - this._hoverTargetY) > 0.004)) {
        return true;
      }
      if (this._progressValue.active || this._progressAlpha.active) return true;
      return false;
    }

    _hasActiveTransient() {
      return this._hasFastTransient() || this._stateName === 'searching' || this._nodes.size > 0;
    }

    _syncLoop() {
      if (this._destroyed || !this._docVisible || !this._hostVisible || !this._inView || this._reduced) {
        if (this._rafId) {
          cancelAnimationFrame(this._rafId);
          this._rafId = 0;
        }
        return;
      }
      if (!this._rafId) {
        this._lastTs = 0;
        this._rafId = requestAnimationFrame(this._tick);
      }
    }

    _loop(ts) {
      this._rafId = 0;
      if (this._destroyed || !this._docVisible || !this._hostVisible || !this._inView || this._reduced) return;

      const fast = this._hasFastTransient();
      const searching = this._stateName === 'searching' || this._nodes.size > 0;
      if (fast) {
        this._idleSince = 0;
      } else if (searching) {
        this._idleSince = 0;
        if (this._lastDrawTs > 0 && ts - this._lastDrawTs < SEARCH_FRAME_MS) {
          this._rafId = requestAnimationFrame(this._tick);
          return;
        }
      } else {
        if (this._idleSince === 0) this._idleSince = ts;
        if (ts - this._idleSince >= REST_MS) {
          this._render();
          this._lastTs = 0;
          return;
        }
        if (this._lastDrawTs > 0 && ts - this._lastDrawTs < STEADY_FRAME_MS) {
          this._rafId = requestAnimationFrame(this._tick);
          return;
        }
      }

      const rawDt = this._lastTs > 0 ? ts - this._lastTs : 16.67;
      const dtMs = clamp(rawDt, 0, 50); // clamp tab-resume spikes
      this._lastTs = ts;
      this._lastDrawTs = ts;

      this._step(dtMs);
      this._render();

      this._rafId = requestAnimationFrame(this._tick);
    }

    _step(dtMs) {
      const dt = dtMs * 0.001;
      this._time += dt;

      this._themeMix.step(dtMs);
      for (const s of VALID_STATES) {
        this._weights[s].step(dtMs);
      }

      // Progress tracks
      this._progressValue.step(dtMs);
      this._progressAlpha.step(dtMs);

      // Connected fill wave
      if (this._fillActive) {
        if (!this._fillWave.step(dtMs)) {
          this._fillActive = false;
        }
      }

      // One-shot rim flare (rise 120ms, decay 280ms = 400ms total)
      if (this._rimFlareElapsed >= 0) {
        this._rimFlareElapsed += dtMs;
        if (this._rimFlareElapsed <= DUR_FAST) {
          this._rimFlare = easeOutLens(this._rimFlareElapsed / DUR_FAST);
        } else if (this._rimFlareElapsed <= DUR_SLOW) {
          const p = (this._rimFlareElapsed - DUR_FAST) / (DUR_SLOW - DUR_FAST);
          this._rimFlare = 1 - easeOutLens(p);
        } else {
          this._rimFlare = 0;
          this._rimFlareElapsed = -1;
        }
      }

      // One-shot expanding aurora wave (700ms)
      if (this._auroraWaveElapsed >= 0) {
        this._auroraWaveElapsed += dtMs;
        if (this._auroraWaveElapsed >= DUR_AURORA_WAVE) {
          this._auroraWave = 0;
          this._auroraWaveElapsed = -1;
        } else {
          this._auroraWave = this._auroraWaveElapsed / DUR_AURORA_WAVE;
        }
      }

      // Disconnecting downward drain (220ms)
      if (this._drainActive) {
        this._drainElapsed += dtMs;
        if (this._drainElapsed >= DUR_MEDIUM) {
          this._drainActive = false;
          this._drainElapsed = 0;
        }
      }

      // Press spring (sub-stepped semi-implicit Euler for unconditional stability)
      const subSteps = 2;
      const sdt = dt / subSteps;
      for (let i = 0; i < subSteps; i++) {
        const disp = this._scale - this._scaleTarget;
        const acc = (-SPRING_K * disp - SPRING_C * this._scaleVel) / SPRING_MASS;
        this._scaleVel += acc * sdt;
        this._scale += this._scaleVel * sdt;
      }
      if (!this._isPressed && Math.abs(this._scale - this._scaleTarget) < 0.0002 && Math.abs(this._scaleVel) < 0.001) {
        this._scale = this._scaleTarget;
        this._scaleVel = 0;
      }

      // Press ripples
      for (let i = this._ripples.length - 1; i >= 0; i--) {
        this._ripples[i].elapsed += dtMs;
        if (this._ripples[i].elapsed >= this._ripples[i].duration) {
          this._ripples.splice(i, 1);
        }
      }

      // Hover light smooth follow (120ms exponential time constant)
      this._hoverAlpha.step(dtMs);
      const follow = 1 - Math.exp(-dt / 0.055);
      this._hoverX += (this._hoverTargetX - this._hoverX) * follow;
      this._hoverY += (this._hoverTargetY - this._hoverY) * follow;

      // Update way nodes
      const wSearch = this._weights.searching.value;
      for (const [id, node] of this._nodes) {
        node.alpha.step(dtMs);
        node.glow.step(dtMs);
        node.dotRadius.step(dtMs);
        node.trailLen.step(dtMs);
        node.cr.step(dtMs);
        node.cg.step(dtMs);
        node.cb.step(dtMs);

        const baseOrbitR = ORBIT_RATIOS[node.orbitIdx] + this._orbitBreathOffset(node.orbitIdx);

        if (node.state === 'failed') {
          node.speed += (NODE_SPEED_FAIL_TARGET - node.speed) * (1 - Math.exp(-NODE_SPEED_FAIL_DECAY * dt));
          node.drift = Math.min(NODE_FAIL_MAX_DRIFT, node.drift + NODE_FAIL_DRIFT_SPEED * dt);
          node.angle += node.speed * dt;
          node.radius = baseOrbitR + node.drift;
        } else if (node.state === 'skipped') {
          node.speed += (NODE_SPEED_SKIP_TARGET - node.speed) * (1 - Math.exp(-4.0 * dt));
          node.angle += node.speed * dt;
          node.radius = baseOrbitR;
        } else if (node.state === 'chosen' && node.spiralActive) {
          node.spiralProgress = Math.min(1, node.spiralProgress + dtMs / DUR_CHOSEN_SPIRAL);
          const eased = easeOutLens(node.spiralProgress);
          node.speed = lerp(node.speed, NODE_SPEED_CHOSEN, 1 - Math.exp(-8 * dt));
          node.angle += node.speed * dt;
          node.radius = lerp(node.spiralStartR, 0.68, eased);
          if (!node.entryRecorded && node.radius <= 1.0) {
            node.entryRecorded = true;
            this._entryPoint.x = Math.cos(node.angle);
            this._entryPoint.y = Math.sin(node.angle);
          }
        } else {
          const accelRate = node.state === 'trying' ? 6.5 : 4.2;
          node.speed += (node.targetSpeed - node.speed) * (1 - Math.exp(-accelRate * dt));
          node.angle += node.speed * dt;
          node.radius += (baseOrbitR - node.radius) * (1 - Math.exp(-6.0 * dt));
        }

        node.x = Math.cos(node.angle) * node.radius;
        node.y = Math.sin(node.angle) * node.radius;

        // Record spiral trail points for chosen nodes
        if (node.spiralActive) {
          node.history.push({ x: node.x, y: node.y });
          if (node.history.length > 18) node.history.shift();
        } else if (node.history.length > 0) {
          node.history.shift();
        }

        // Remove completely faded nodes when not active
        if (!node.alpha.active && node.alpha.value <= 0.004 &&
          (node.state === 'failed' || node.state === 'skipped' || node.spiralProgress >= 1 || wSearch < 0.01)) {
          this._nodes.delete(id);
        }
      }
    }

    _orbitBreathOffset(idx) {
      if (this._reduced) return 0;
      const amp =
        this._weights.off.value * BREATH_AMP.off +
        this._weights.searching.value * BREATH_AMP.searching +
        this._weights.connected.value * BREATH_AMP.connected +
        this._weights.trouble.value * BREATH_AMP.trouble +
        this._weights.reconnecting.value * BREATH_AMP.reconnecting;
      const phase = (this._time / BREATH_PERIODS[idx]) * TAU + idx * 1.3;
      return Math.sin(phase) * amp;
    }

    /* ------------------------------------------------------------------------ */
    /* Multi-Layer Optical Glass Renderer                                       */
    /* ------------------------------------------------------------------------ */

    _render() {
      const ctx = this._ctx;
      if (!ctx) return;

      const S = this._size;
      const logical = S * CANVAS_BLEED_RATIO;
      const half = logical * 0.5;
      const R = S * GLASS_RADIUS_RATIO;
      const tm = this._themeMix.value;

      // Blend current palette from live weights + theme
      const ws = this._weightSnapshot;
      ws.off = this._weights.off.value;
      ws.searching = this._weights.searching.value;
      ws.connected = this._weights.connected.value;
      ws.trouble = this._weights.trouble.value;
      ws.reconnecting = this._weights.reconnecting.value;

      const pal = this._palette;
      for (const k of COLOR_KEYS) {
        blendColor(pal[k], k, ws, tm);
      }

      ctx.save();
      ctx.setTransform(this._dpr, 0, 0, this._dpr, 0, 0);
      ctx.clearRect(0, 0, logical, logical);
      ctx.translate(half, half);

      const wConn = ws.connected;
      const wTrouble = ws.trouble;

      // 1. Aurora silk ribbons behind lens & orbits (active in connected or during wave)
      if (wConn > 0.008 || this._auroraWaveElapsed >= 0) {
        this._drawAurora(ctx, R, half, pal, wConn, tm);
      }

      // 2. Ambient glow & light-theme grounded refraction shadow
      this._drawAmbient(ctx, R, pal, tm);

      // 3. Three thin breathing concentric orbits
      this._drawOrbits(ctx, R, pal, ws, tm);

      // 4. Way nodes orbiting on/behind rim
      if (this._nodes.size > 0) {
        this._drawNodes(ctx, R, tm, false);
      }

      // 5. Press outer expanding rings (outside glass rim)
      if (this._ripples.length > 0) {
        this._drawRipples(ctx, R, pal, tm, false);
      }

      // Apply finger press spring scale around lens center for sphere + bezel + glyph
      ctx.save();
      ctx.scale(this._scale, this._scale);

      // 6. Clipped optical glass sphere (thick double-walled refraction stack)
      this._drawGlassSphere(ctx, R, pal, ws, tm, wConn, wTrouble);

      // 7. Outer rim bezel + one-shot connect rim flare
      this._drawOuterBezel(ctx, R, pal, tm);

      // 8. Center power glyph
      this._drawPowerIcon(ctx, R, pal, tm, wConn, wTrouble);

      ctx.restore();

      // 9. Progress arc hugging just outside the bezel
      if (this._progressAlpha.value > 0.008) {
        this._drawProgressArc(ctx, R, pal, tm);
      }

      // 10. Chosen spiraling nodes rendered above bezel as they dive into the glass
      if (this._nodes.size > 0) {
        this._drawNodes(ctx, R, tm, true);
      }

      ctx.restore();
    }

    _drawAurora(ctx, R, maxHalf, pal, wConn, tm) {
      const maskEdge = maxHalf * 0.93;
      const t = this._time;
      const intensity = clamp(wConn, 0, 1);

      ctx.save();
      ctx.globalCompositeOperation = tm < 0.5 ? 'screen' : 'source-over';

      // One-shot expanding emerald wave on connect
      if (this._auroraWaveElapsed >= 0) {
        const p = easeOutLens(this._auroraWave);
        const waveR = lerp(0.88 * R, Math.min(2.68 * R, maskEdge * 0.92), p);
        const waveAlpha = (1 - p) * (1 - p * 0.35) * (tm < 0.5 ? 0.58 : 0.30);
        const waveW = lerp(0.55 * R, 0.22 * R, p);
        const wg = ctx.createRadialGradient(0, 0, Math.max(0.01, waveR - waveW), 0, 0, waveR + waveW);
        wg.addColorStop(0, rgba(pal.auroraA, 0));
        wg.addColorStop(0.52, rgba([110, 231, 183, 1], waveAlpha));
        wg.addColorStop(0.76, rgba(pal.auroraB, waveAlpha * 0.55));
        wg.addColorStop(1, rgba(pal.auroraC, 0));
        ctx.fillStyle = wg;
        ctx.beginPath();
        ctx.arc(0, 0, Math.min(waveR + waveW, maskEdge), 0, TAU);
        ctx.fill();
      }

      // 3 sweeping diagonal silk aurora curtains (lower-left -> upper-right)
      const ribbons = [
        { period: AURORA_PERIODS[0], angle: -0.60, offsetY: -0.58, span: 4.35, width: 0.78, color: pal.auroraA, weight: 1.0, blobs: 13 },
        { period: AURORA_PERIODS[1], angle: -0.46, offsetY: 0.42, span: 4.65, width: 0.92, color: pal.auroraB, weight: 0.88, blobs: 14 },
        { period: AURORA_PERIODS[2], angle: -0.72, offsetY: -0.06, span: 3.95, width: 0.62, color: pal.auroraC, weight: 0.76, blobs: 12 },
      ];

      for (let rIdx = 0; rIdx < ribbons.length; rIdx++) {
        const rb = ribbons[rIdx];
        const breathe = 0.84 + 0.16 * Math.sin((t / rb.period) * TAU + rIdx * 2.1);
        const drift = Math.sin((t / (rb.period * 1.25)) * TAU + rIdx * 1.4) * 0.16;

        ctx.save();
        ctx.rotate(rb.angle + drift * 0.12);

        const n = rb.blobs;
        for (let i = 0; i < n; i++) {
          const u = i / (n - 1); // 0..1 along ribbon spine
          const arch = Math.sin(u * Math.PI);
          const x = lerp(-rb.span * 0.5, rb.span * 0.5, u) * R;
          const waveY =
            Math.sin(u * Math.PI * 2.4 + (t / rb.period) * TAU * 0.85 + rIdx * 1.1) * 0.24 * R +
            (rb.offsetY + drift * 0.42) * R;

          const rad = rb.width * R * (0.64 + 0.44 * arch);
          const a = intensity * rb.weight * breathe * (0.28 + 0.72 * arch) * 0.62;
          if (a <= 0.004) continue;

          ctx.save();
          ctx.translate(x, waveY);
          ctx.scale(1.68, 0.46);
          const g = ctx.createRadialGradient(0, 0, 0, 0, 0, rad);
          g.addColorStop(0, rgba(rb.color, a));
          g.addColorStop(0.42, rgba(rb.color, a * 0.46));
          g.addColorStop(1, rgba(rb.color, 0));
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(0, 0, rad, 0, TAU);
          ctx.fill();
          ctx.restore();
        }

        // Soft luminous crest mist along ribbon spine (zero hard stroke edges)
        if (intensity > 0.05) {
          const crestBlobs = 11;
          for (let i = 0; i < crestBlobs; i++) {
            const u = i / (crestBlobs - 1);
            const arch = Math.sin(u * Math.PI);
            const x = lerp(-rb.span * 0.44, rb.span * 0.44, u) * R;
            const y =
              Math.sin(u * Math.PI * 2.4 + (t / rb.period) * TAU * 0.85 + rIdx * 1.1) * 0.24 * R +
              (rb.offsetY + drift * 0.42 - 0.03) * R;
            const cRad = rb.width * R * 0.34 * (0.6 + 0.5 * arch);
            const ca = intensity * breathe * arch * (tm < 0.5 ? 0.22 : 0.09);
            if (ca <= 0.004) continue;
            ctx.save();
            ctx.translate(x, y);
            ctx.scale(2.1, 0.38);
            const cg = ctx.createRadialGradient(0, 0, 0, 0, 0, cRad);
            cg.addColorStop(0, rgba([167, 243, 208, 1], ca));
            cg.addColorStop(0.45, rgba([52, 211, 153, 1], ca * 0.42));
            cg.addColorStop(1, rgba([16, 185, 129, 0], 0));
            ctx.fillStyle = cg;
            ctx.beginPath();
            ctx.arc(0, 0, cRad, 0, TAU);
            ctx.fill();
            ctx.restore();
          }
        }

        ctx.restore();
      }

      // Smooth radial edge safety mask (aurora is drawn FIRST so destination-in affects only aurora)
      ctx.globalCompositeOperation = 'destination-in';
      const mg = ctx.createRadialGradient(0, 0, maskEdge * 0.50, 0, 0, maskEdge);
      mg.addColorStop(0, 'rgba(0,0,0,1)');
      mg.addColorStop(0.62, 'rgba(0,0,0,0.68)');
      mg.addColorStop(0.86, 'rgba(0,0,0,0.18)');
      mg.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = mg;
      ctx.beginPath();
      ctx.arc(0, 0, maskEdge, 0, TAU);
      ctx.fill();

      ctx.restore();
    }

    _drawAmbient(ctx, R, pal, tm) {
      // Grounded subtle shadow below glass (stronger optical presence on light paper)
      const shY = lerp(0.10, 0.14, tm) * R;
      const shR = lerp(1.38, 1.32, tm) * R;
      const shGrad = ctx.createRadialGradient(0, shY, R * 0.42, 0, shY, shR);
      shGrad.addColorStop(0, rgba(pal.shadow, 1));
      shGrad.addColorStop(0.55, rgba(pal.shadow, 0.42));
      shGrad.addColorStop(1, rgba(pal.shadow, 0));
      ctx.fillStyle = shGrad;
      ctx.beginPath();
      ctx.arc(0, shY, shR, 0, TAU);
      ctx.fill();

      // Soft ambient radial aura
      const auraR = 2.25 * R;
      const auraGrad = ctx.createRadialGradient(0.12 * R, 0.16 * R, R * 0.4, 0, 0, auraR);
      auraGrad.addColorStop(0, rgba(pal.ambientA, 1));
      auraGrad.addColorStop(0.45, rgba(pal.ambientB, 1));
      auraGrad.addColorStop(1, rgba(pal.ambientB, 0));
      ctx.fillStyle = auraGrad;
      ctx.beginPath();
      ctx.arc(0, 0, auraR, 0, TAU);
      ctx.fill();

      // Directional bottom-right ambient spill matching glass caustic
      const caustX = 0.52 * R;
      const caustY = 0.56 * R;
      const caustR = 1.18 * R;
      const cg = ctx.createRadialGradient(caustX, caustY, 0, caustX, caustY, caustR);
      cg.addColorStop(0, rgba(pal.caustic, tm < 0.5 ? 0.24 : 0.16));
      cg.addColorStop(0.5, rgba(pal.caustic, tm < 0.5 ? 0.08 : 0.05));
      cg.addColorStop(1, rgba(pal.caustic, 0));
      ctx.fillStyle = cg;
      ctx.beginPath();
      ctx.arc(caustX, caustY, caustR, 0, TAU);
      ctx.fill();
    }

    _drawOrbits(ctx, R, pal, ws, tm) {
      const strokeW = Math.max(0.85, 0.0115 * R);
      const orbitWeights = [1.0, 0.78, 0.56];

      for (let i = 0; i < 3; i++) {
        const r = (ORBIT_RATIOS[i] + this._orbitBreathOffset(i)) * R;
        const wScale = orbitWeights[i];

        const g = ctx.createLinearGradient(-r, -r, r, r);
        g.addColorStop(0, rgba(pal.orbit, wScale * 0.85));
        g.addColorStop(0.45, rgba(pal.orbit, wScale * 0.65));
        g.addColorStop(0.82, rgba(pal.orbitCaustic, wScale * 0.92));
        g.addColorStop(1, rgba(pal.orbitCaustic, wScale * 1.18));

        ctx.strokeStyle = g;
        ctx.lineWidth = strokeW;
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, TAU);
        ctx.stroke();

        // Local orbit brightening arc under active "trying" nodes
        if (ws.searching > 0.05) {
          for (const node of this._nodes.values()) {
            if (node.orbitIdx !== i || node.alpha.value < 0.05) continue;
            if (node.state !== 'trying' && node.state !== 'chosen') continue;
            const a = node.alpha.value * ws.searching * (tm < 0.5 ? 0.48 : 0.34);
            ctx.strokeStyle = `rgba(${Math.round(node.cr.value)},${Math.round(node.cg.value)},${Math.round(node.cb.value)},${a.toFixed(4)})`;
            ctx.lineWidth = strokeW * 1.85;
            ctx.beginPath();
            ctx.arc(0, 0, r, node.angle - 0.58, node.angle + 0.14);
            ctx.stroke();
          }
        }
      }
    }

    _drawGlassSphere(ctx, R, pal, ws, tm, wConn, wTrouble) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(0, 0, R, 0, TAU);
      ctx.clip();

      // 4a. Off-center deep optical dome gradient (real curved refraction)
      const fx = -0.26 * R;
      const fy = -0.28 * R;
      const domeGrad = ctx.createRadialGradient(fx, fy, R * 0.05, 0, 0, R * 1.04);
      domeGrad.addColorStop(0.0, rgba(pal.dome0, 1));
      domeGrad.addColorStop(0.36, rgba(pal.dome1, 1));
      domeGrad.addColorStop(0.76, rgba(pal.dome2, 1));
      domeGrad.addColorStop(1.0, rgba(pal.dome3, 1));
      ctx.fillStyle = domeGrad;
      ctx.fillRect(-R, -R, R * 2, R * 2);

      // 4b. Connected optical fill wave originating from entry point
      if (this._fillActive && this._fillWave.value < 0.999) {
        const p = this._fillWave.value;
        const ex = this._entryPoint.x * R * 0.92;
        const ey = this._entryPoint.y * R * 0.92;
        const waveR = lerp(0.12 * R, 2.25 * R, p);
        const fg = ctx.createRadialGradient(ex, ey, Math.max(0.01, waveR * 0.15), ex, ey, waveR);
        fg.addColorStop(0, rgba([209, 250, 229, 1], (1 - p * 0.55) * 0.72));
        fg.addColorStop(0.55, rgba([52, 211, 153, 1], (1 - p * 0.45) * 0.58));
        fg.addColorStop(0.88, rgba([167, 243, 208, 1], (1 - p) * 0.80));
        fg.addColorStop(1, rgba([52, 211, 153, 0], 0));
        ctx.fillStyle = fg;
        ctx.fillRect(-R, -R, R * 2, R * 2);
      }

      // 4b-alt. Disconnecting downward drain meniscus (220ms, faster than fill)
      if (this._drainActive) {
        const p = easeOutLens(this._drainElapsed / DUR_MEDIUM);
        const menY = lerp(-1.12 * R, 1.32 * R, p);
        const power = this._drainOriginPower * (1 - p * 0.35);

        ctx.save();
        ctx.beginPath();
        // Luminous pool remaining below the falling curved meniscus
        ctx.moveTo(-R * 1.1, menY);
        ctx.quadraticCurveTo(0, menY + 0.22 * R * (1 - p * 0.5), R * 1.1, menY);
        ctx.lineTo(R * 1.1, R * 1.1);
        ctx.lineTo(-R * 1.1, R * 1.1);
        ctx.closePath();

        const dg = ctx.createLinearGradient(0, menY, 0, R);
        dg.addColorStop(0, rgba([110, 231, 183, 1], power * (tm < 0.5 ? 0.65 : 0.48)));
        dg.addColorStop(0.18, rgba([16, 185, 129, 1], power * (tm < 0.5 ? 0.50 : 0.36)));
        dg.addColorStop(1, rgba([4, 120, 87, 1], power * (tm < 0.5 ? 0.25 : 0.16)));
        ctx.fillStyle = dg;
        ctx.fill();

        // Bright falling meniscus line
        ctx.strokeStyle = rgba([209, 250, 229, 1], power * (1 - p * 0.4) * 0.85);
        ctx.lineWidth = Math.max(1.5, 0.032 * R);
        ctx.beginPath();
        ctx.moveTo(-R, menY);
        ctx.quadraticCurveTo(0, menY + 0.22 * R * (1 - p * 0.5), R, menY);
        ctx.stroke();
        ctx.restore();
      }

      // 4c. Deep interior lens concavity & gentle breathing core glow (connected/trouble)
      if (wConn > 0.02 || wTrouble > 0.02 || ws.reconnecting > 0.02) {
        const pulse = this._reduced ? 1 : 0.90 + 0.10 * Math.sin(this._time * (TAU / 5.6));
        const coreR = R * 0.78;
        const cg = ctx.createRadialGradient(0.08 * R, 0.12 * R, 0, 0.08 * R, 0.12 * R, coreR);
        if (wConn > 0.02) {
          cg.addColorStop(0, rgba([110, 231, 183, 1], wConn * pulse * (tm < 0.5 ? 0.24 : 0.16)));
          cg.addColorStop(1, rgba([16, 185, 129, 0], 0));
          ctx.fillStyle = cg;
          ctx.fillRect(-R, -R, R * 2, R * 2);
        }
        if (wTrouble > 0.02 || ws.reconnecting > 0.02) {
          const tw = Math.max(wTrouble, ws.reconnecting * (this._reduced ? 0.9 : 0.72 + 0.28 * Math.sin(this._time * (TAU / 2.8))));
          const tg = ctx.createRadialGradient(0.06 * R, 0.10 * R, 0, 0.06 * R, 0.10 * R, coreR);
          tg.addColorStop(0, rgba([251, 191, 36, 1], tw * (tm < 0.5 ? 0.18 : 0.22)));
          tg.addColorStop(1, rgba([245, 158, 11, 0], 0));
          ctx.fillStyle = tg;
          ctx.fillRect(-R, -R, R * 2, R * 2);
        }
      }

      // 4d. Signature Bottom-Right Internal Caustic (crescent hugging curved inner wall)
      const oppX = -this._hoverX * this._hoverAlpha.value * 0.14 * R;
      const oppY = -this._hoverY * this._hoverAlpha.value * 0.14 * R;
      ctx.save();
      ctx.translate(0.56 * R + oppX, 0.58 * R + oppY);
      ctx.rotate(-45 * DEG);
      ctx.scale(1.42, 0.68);
      const caustGrad = ctx.createRadialGradient(0, 0, R * 0.02, 0, 0, R * 0.72);
      caustGrad.addColorStop(0.0, rgba(pal.causticCore, 0.92));
      caustGrad.addColorStop(0.32, rgba(pal.caustic, 0.86));
      caustGrad.addColorStop(0.72, rgba(pal.caustic, 0.16));
      caustGrad.addColorStop(1.0, rgba(pal.caustic, 0));
      ctx.fillStyle = caustGrad;
      ctx.beginPath();
      ctx.arc(0, 0, R * 0.72, 0, TAU);
      ctx.fill();
      ctx.restore();

      // Focused crescent caustic hugging bottom-right inner wall
      ctx.save();
      ctx.lineCap = 'round';
      const cArcGrad = ctx.createLinearGradient(0, 0, R, R);
      cArcGrad.addColorStop(0, rgba(pal.caustic, 0));
      cArcGrad.addColorStop(0.45, rgba(pal.caustic, 0.68));
      cArcGrad.addColorStop(0.85, rgba(pal.causticCore, 0.92));
      cArcGrad.addColorStop(1, rgba(pal.caustic, 0.25));
      ctx.strokeStyle = cArcGrad;
      ctx.lineWidth = Math.max(2.2, 0.072 * R);
      ctx.beginPath();
      ctx.arc(0, 0, R * 0.925, 2 * DEG, 102 * DEG);
      ctx.stroke();

      // Secondary razor-fine caustic gleam right inside inner bevel
      ctx.strokeStyle = rgba(pal.causticCore, 0.72);
      ctx.lineWidth = Math.max(1.0, 0.018 * R);
      ctx.beginPath();
      ctx.arc(0, 0, R * 0.895, 18 * DEG, 86 * DEG);
      ctx.stroke();
      ctx.restore();

      // 4e. Double-Walled Glass Thickness (dark refractive channel + inner secondary rim)
      const wallGrad = ctx.createRadialGradient(0, 0, R * 0.74, 0, 0, R);
      wallGrad.addColorStop(0.0, rgba(pal.innerWall, 0));
      wallGrad.addColorStop(0.70, rgba(pal.innerWall, 0.12));
      wallGrad.addColorStop(0.88, rgba(pal.innerWall, 0.72));
      wallGrad.addColorStop(0.95, rgba(pal.innerWall, 0.30));
      wallGrad.addColorStop(1.0, rgba(pal.innerWall, 0.0));
      ctx.fillStyle = wallGrad;
      ctx.fillRect(-R, -R, R * 2, R * 2);

      // Crisp secondary inner bevel ring (creates unmistakable thick curved glass edge)
      const innerRimGrad = ctx.createLinearGradient(-R * 0.85, -R * 0.85, R * 0.85, R * 0.85);
      innerRimGrad.addColorStop(0.0, rgba(pal.innerRimTop, 1));
      innerRimGrad.addColorStop(0.32, rgba(pal.innerRimTop, 0.16));
      innerRimGrad.addColorStop(0.62, rgba(pal.innerRimBot, 0.12));
      innerRimGrad.addColorStop(1.0, rgba(pal.innerRimBot, 1));
      ctx.strokeStyle = innerRimGrad;
      ctx.lineWidth = Math.max(1.0, 0.018 * R);
      ctx.beginPath();
      ctx.arc(0, 0, R * 0.905, 0, TAU);
      ctx.stroke();

      // 4f. Upper-Left Specular Window Reflection (curved broad dome sheen)
      ctx.save();
      ctx.translate(-0.34 * R, -0.44 * R);
      ctx.rotate(-38 * DEG);
      ctx.scale(1.62, 0.54);
      const swGrad = ctx.createRadialGradient(0, 0, 0, 0, 0, R * 0.42);
      swGrad.addColorStop(0.0, rgba(pal.specWash, 0.88));
      swGrad.addColorStop(0.52, rgba(pal.specWash, 0.28));
      swGrad.addColorStop(1.0, rgba(pal.specWash, 0));
      ctx.fillStyle = swGrad;
      ctx.beginPath();
      ctx.arc(0, 0, R * 0.42, 0, TAU);
      ctx.fill();
      ctx.restore();

      // Crisp feathered specular crescent arc at upper-left (r = 0.84 R)
      ctx.save();
      ctx.lineCap = 'round';
      const specArcPasses = [
        { r: 0.835, start: -154, end: -84, w: 0.044, a: 0.24 },
        { r: 0.842, start: -146, end: -94, w: 0.024, a: 0.56 },
        { r: 0.846, start: -136, end: -108, w: 0.013, a: 0.85 },
      ];
      for (const sp of specArcPasses) {
        const sg = ctx.createLinearGradient(
          Math.cos(sp.start * DEG) * R,
          Math.sin(sp.start * DEG) * R,
          Math.cos(sp.end * DEG) * R,
          Math.sin(sp.end * DEG) * R
        );
        sg.addColorStop(0, rgba(pal.specArc, 0));
        sg.addColorStop(0.45, rgba(pal.specArc, sp.a));
        sg.addColorStop(1, rgba(pal.specArc, 0));
        ctx.strokeStyle = sg;
        ctx.lineWidth = Math.max(0.8, sp.w * R);
        ctx.beginPath();
        ctx.arc(0, 0, R * sp.r, sp.start * DEG, sp.end * DEG);
        ctx.stroke();
      }

      // Small crisp exit-refraction glint at bottom-right
      ctx.strokeStyle = rgba(pal.specArc, tm < 0.5 ? 0.42 : 0.65);
      ctx.lineWidth = Math.max(1.0, 0.014 * R);
      ctx.beginPath();
      ctx.arc(0, 0, R * 0.875, 34 * DEG, 56 * DEG);
      ctx.stroke();
      ctx.restore();

      // 4g. Pointer hover light inside the glass dome
      const hA = this._hoverAlpha.value;
      if (hA > 0.01) {
        const hx = this._hoverX * R * 0.68;
        const hy = this._hoverY * R * 0.68;
        const hg = ctx.createRadialGradient(hx, hy, 0, hx, hy, R * 0.88);
        hg.addColorStop(0, rgba(pal.hover, hA * 1.1));
        hg.addColorStop(0.42, rgba(pal.hover, hA * 0.36));
        hg.addColorStop(1, rgba(pal.hover, 0));
        ctx.fillStyle = hg;
        ctx.fillRect(-R, -R, R * 2, R * 2);
      }

      // 4h. Inner press light ripple (refraction travelling inside glass)
      if (this._ripples.length > 0) {
        this._drawRipples(ctx, R, pal, tm, true);
      }

      // Subtle glass top-right shadow lip for roundness on light theme
      if (tm > 0.05) {
        ctx.strokeStyle = rgba([6, 55, 42, 0.14], tm * (1 - ws.off * 0.45));
        ctx.lineWidth = Math.max(1.5, 0.032 * R);
        ctx.beginPath();
        ctx.arc(0, 0, R * 0.985, 0, TAU);
        ctx.stroke();
      }

      ctx.restore();
    }

    _drawOuterBezel(ctx, R, pal, tm) {
      const bezelW = Math.max(1.2, 0.018 * R);
      const rg = ctx.createLinearGradient(-R, -R, R, R);
      rg.addColorStop(0.0, rgba(pal.outerRimTop, 1));
      rg.addColorStop(0.35, rgba(pal.outerRimMid, 1));
      rg.addColorStop(0.68, rgba(pal.outerRimMid, 0.85));
      rg.addColorStop(1.0, rgba(pal.outerRimBot, 1));

      ctx.strokeStyle = rg;
      ctx.lineWidth = bezelW;
      ctx.beginPath();
      ctx.arc(0, 0, R, 0, TAU);
      ctx.stroke();

      // Subtle fine outer optical hairline separating glass from background
      ctx.strokeStyle = rgba(tm < 0.5 ? [255, 255, 255, 0.08] : [6, 55, 42, 0.14], 1);
      ctx.lineWidth = 0.75;
      ctx.beginPath();
      ctx.arc(0, 0, R + bezelW * 0.55, 0, TAU);
      ctx.stroke();

      // One-shot rim flare on connect (soft luminous emerald bloom + razor bright rim)
      if (this._rimFlare > 0.005) {
        const f = this._rimFlare;
        ctx.save();
        ctx.globalCompositeOperation = tm < 0.5 ? 'screen' : 'source-over';
        ctx.strokeStyle = rgba([52, 211, 153, 1], f * (tm < 0.5 ? 0.34 : 0.26));
        ctx.lineWidth = bezelW * (5.2 + f * 4.5);
        ctx.beginPath();
        ctx.arc(0, 0, R + (1 - f) * 0.035 * R, 0, TAU);
        ctx.stroke();

        ctx.strokeStyle = rgba([167, 243, 208, 1], f * (tm < 0.5 ? 0.58 : 0.48));
        ctx.lineWidth = bezelW * (2.2 + f * 1.4);
        ctx.beginPath();
        ctx.arc(0, 0, R + (1 - f) * 0.015 * R, 0, TAU);
        ctx.stroke();

        ctx.strokeStyle = rgba([255, 255, 255, 1], f * 0.85);
        ctx.lineWidth = bezelW * 1.25;
        ctx.beginPath();
        ctx.arc(0, 0, R, 0, TAU);
        ctx.stroke();
        ctx.restore();
      }
    }

    _drawPowerIcon(ctx, R, pal, tm, wConn, wTrouble) {
      const iconR = R * 0.255;
      const strokeW = Math.max(2.0, R * 0.056);
      const gapHalf = 32 * DEG;
      const startA = -HALF_PI + gapHalf;
      const endA = HALF_PI * 3 - gapHalf;
      const stemTop = -R * 0.32;
      const stemBot = -R * 0.02;

      const looking = this._weights.searching.value;
      const strokeGlyph = () => {
        const alpha = ctx.globalAlpha;
        if (looking < 0.99) {
          ctx.globalAlpha = alpha * (1 - looking);
          ctx.beginPath();
          ctx.arc(0, 0, iconR, startA, endA);
          ctx.stroke();
          ctx.beginPath();
          ctx.moveTo(0, stemTop);
          ctx.lineTo(0, stemBot);
          ctx.stroke();
        }
        if (looking > 0.01) {
          ctx.globalAlpha = alpha * looking;
          ctx.beginPath();
          ctx.arc(-iconR * 0.16, -iconR * 0.16, iconR * 0.78, 0, TAU);
          ctx.stroke();
          ctx.beginPath();
          ctx.moveTo(iconR * 0.42, iconR * 0.42);
          ctx.lineTo(iconR * 0.98, iconR * 0.98);
          ctx.stroke();
        }
        ctx.globalAlpha = alpha;
      };

      ctx.save();
      ctx.translate(0, -R * 0.24);
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      // Subtle embossed shadow below glyph (gives glass thickness feel)
      const shOff = Math.max(0.8, R * 0.018);
      ctx.save();
      ctx.translate(0, shOff);
      ctx.strokeStyle = rgba(pal.iconShadow, 1);
      ctx.lineWidth = strokeW * 1.08;
      strokeGlyph();
      ctx.restore();

      // Soft halo bloom when illuminated (connected / searching / trouble)
      if (pal.iconGlow[3] > 0.01) {
        ctx.save();
        ctx.globalCompositeOperation = tm < 0.5 ? 'screen' : 'source-over';
        const gScale = 1 + (wConn * 0.12 + wTrouble * 0.06);
        ctx.strokeStyle = rgba(pal.iconGlow, 0.26 * gScale);
        ctx.lineWidth = strokeW * 3.1;
        strokeGlyph();
        ctx.strokeStyle = rgba(pal.iconGlow, 0.45 * gScale);
        ctx.lineWidth = strokeW * 1.85;
        strokeGlyph();
        ctx.restore();
      }

      // Crisp primary glyph
      ctx.strokeStyle = rgba(pal.icon, 1);
      ctx.lineWidth = strokeW;
      strokeGlyph();
      ctx.restore();
    }

    _drawProgressArc(ctx, R, pal, tm) {
      const pAlpha = this._progressAlpha.value;
      const val = clamp(this._progressValue.value, 0, 1);
      const pr = R * PROGRESS_RADIUS_RATIO;
      const pw = Math.max(4, 0.062 * R);
      const startA = -HALF_PI;
      const endA = startA + val * TAU;

      ctx.save();
      // Subtle track groove
      ctx.strokeStyle = rgba(pal.orbit, pAlpha * 0.85);
      ctx.lineWidth = pw * 0.72;
      ctx.beginPath();
      ctx.arc(0, 0, pr, 0, TAU);
      ctx.stroke();

      if (val > 0.004) {
        const arcColor = tm < 0.5 ? [52, 211, 153, 1] : [5, 150, 105, 1];
        const tipColor = tm < 0.5 ? [209, 250, 229, 1] : [16, 185, 129, 1];

        // Soft under-glow
        ctx.strokeStyle = rgba(arcColor, pAlpha * (tm < 0.5 ? 0.34 : 0.22));
        ctx.lineWidth = pw * 2.6;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.arc(0, 0, pr, startA, endA);
        ctx.stroke();

        // Crisp arc
        ctx.strokeStyle = rgba(arcColor, pAlpha * 0.96);
        ctx.lineWidth = pw;
        ctx.beginPath();
        ctx.arc(0, 0, pr, startA, endA);
        ctx.stroke();

        // Bright leading tip dot
        const tx = Math.cos(endA) * pr;
        const ty = Math.sin(endA) * pr;
        const tg = ctx.createRadialGradient(tx, ty, 0, tx, ty, pw * 2.5);
        tg.addColorStop(0, rgba([255, 255, 255, 1], pAlpha * 0.95));
        tg.addColorStop(0.45, rgba(tipColor, pAlpha * 0.75));
        tg.addColorStop(1, rgba(arcColor, 0));
        ctx.fillStyle = tg;
        ctx.beginPath();
        ctx.arc(tx, ty, pw * 2.5, 0, TAU);
        ctx.fill();
      }
      ctx.restore();
    }

    _drawNodes(ctx, R, tm, chosenPass) {
      ctx.save();
      ctx.globalCompositeOperation = tm < 0.5 ? 'screen' : 'source-over';

      for (const node of this._nodes.values()) {
        const isChosen = node.state === 'chosen' && node.spiralActive;
        if (chosenPass !== isChosen) continue;

        const a = node.alpha.value;
        if (a <= 0.008) continue;

        const rCol = Math.round(node.cr.value);
        const gCol = Math.round(node.cg.value);
        const bCol = Math.round(node.cb.value);
        const nx = node.x * R;
        const ny = node.y * R;
        const dotR = node.dotRadius.value * R;
        const glowFactor = node.glow.value;
        const glowR = lerp(NODE_GLOW_WAIT, NODE_GLOW_TRY, clamp(glowFactor, 0, 1)) * R * (glowFactor > 1 ? 1.15 : 1);

        // Tapered light trail
        const tLen = node.trailLen.value;
        if (isChosen && node.history.length >= 2) {
          const len = node.history.length;
          ctx.lineCap = 'round';
          for (let i = 1; i < len; i++) {
            const u = i / (len - 1);
            const p0 = node.history[i - 1];
            const p1 = node.history[i];
            ctx.strokeStyle = `rgba(${rCol},${gCol},${bCol},${(a * u * u * 0.78).toFixed(4)})`;
            ctx.lineWidth = Math.max(1.0, dotR * 1.45 * u);
            ctx.beginPath();
            ctx.moveTo(p0.x * R, p0.y * R);
            ctx.lineTo(p1.x * R, p1.y * R);
            ctx.stroke();
          }
        } else if (tLen > 0.02 && node.speed > 0.05) {
          const orbR = node.radius * R;
          ctx.lineCap = 'butt';
          for (let s = 0; s < NODE_TRAIL_SEGMENTS; s++) {
            const u0 = s / NODE_TRAIL_SEGMENTS;
            const u1 = (s + 1) / NODE_TRAIL_SEGMENTS;
            const a0 = node.angle - tLen * (1 - u0);
            const a1 = node.angle - tLen * (1 - u1) + 0.004; // tiny overlap eliminates hair gaps
            const segAlpha = a * Math.pow(u1, 2.2) * (node.state === 'trying' ? 0.82 : 0.46);
            if (segAlpha <= 0.005) continue;
            ctx.strokeStyle = `rgba(${rCol},${gCol},${bCol},${segAlpha.toFixed(4)})`;
            ctx.lineWidth = Math.max(0.8, dotR * (node.state === 'trying' ? 1.32 : 0.88) * (0.20 + 0.80 * u1));
            ctx.beginPath();
            ctx.arc(0, 0, orbR, a0, a1);
            ctx.stroke();
          }
        }

        // Soft colored halo
        if (glowFactor > 0.05) {
          const hg = ctx.createRadialGradient(nx, ny, 0, nx, ny, glowR);
          const haloA = a * clamp(glowFactor, 0, 1.2) * (tm < 0.5 ? 0.76 : 0.52);
          hg.addColorStop(0.0, `rgba(${rCol},${gCol},${bCol},${haloA.toFixed(4)})`);
          hg.addColorStop(0.38, `rgba(${rCol},${gCol},${bCol},${(haloA * 0.34).toFixed(4)})`);
          hg.addColorStop(1.0, `rgba(${rCol},${gCol},${bCol},0)`);
          ctx.fillStyle = hg;
          ctx.beginPath();
          ctx.arc(nx, ny, glowR, 0, TAU);
          ctx.fill();
        }

        // Node core (bright white-mint center when active, muted slate when failed/skipped)
        const isActive = node.state === 'trying' || node.state === 'chosen' || node.state === 'waiting';
        const coreCol = isActive
          ? `rgba(248,255,252,${a.toFixed(4)})`
          : `rgba(${rCol},${gCol},${bCol},${a.toFixed(4)})`;
        ctx.fillStyle = coreCol;
        ctx.beginPath();
        ctx.arc(nx, ny, dotR, 0, TAU);
        ctx.fill();

        // Thin emerald rim around active core for crisp light-theme contrast
        if (isActive && tm > 0.25) {
          ctx.strokeStyle = `rgba(${rCol},${gCol},${bCol},${(a * tm * 0.85).toFixed(4)})`;
          ctx.lineWidth = Math.max(0.8, dotR * 0.35);
          ctx.beginPath();
          ctx.arc(nx, ny, dotR * 1.12, 0, TAU);
          ctx.stroke();
        }
      }

      ctx.restore();
    }

    _drawRipples(ctx, R, pal, tm, innerPass) {
      ctx.save();
      for (const rp of this._ripples) {
        const t = clamp(rp.elapsed / rp.duration, 0, 1);
        const p = easeOutLens(t);
        const cx = rp.x * R;
        const cy = rp.y * R;
        const radius = lerp(innerPass ? 0.06 * R : 0.42 * R, innerPass ? 1.32 * R : 1.72 * R, p);
        const alpha = (1 - t) * (1 - t * 0.2) * (innerPass ? (tm < 0.5 ? 0.46 : 0.38) : pal.ring[3]);
        const lw = lerp(Math.max(2.0, 0.030 * R), 0.65, p);

        ctx.strokeStyle = rgba(innerPass ? [236, 253, 245, 1] : pal.ring, alpha);
        ctx.lineWidth = lw;
        ctx.beginPath();
        ctx.arc(cx, cy, radius, 0, TAU);
        ctx.stroke();
      }
      ctx.restore();
    }
  }

  return Lens;
  })();
  // === End Kit Lens ===

  // A service without automatic search still needs the original key-first workflow.
  // With search available, each existing group becomes a separate panel page.
  const panel = el('panel'), consent = el('find'), sheets = new Map();
  let guard = null, homeReady = false, inWays = false, sheet = '', returnTo, pendingSection;

  function prepareHome() {
    homeReady = true;
    page.classList.add('ob-ready');
    setupSimpleView(page, el('simple'));
    page.querySelector('.page-heading').classList.add('ob-sr');
    el('main').classList.remove('card');
    const connect = el('connect');
    connect.className = 'ob-lens';
    el('hero').after(el('tip'));
    el('next').before(el('core-note'));
    el('connection').append(el('find-steps'), el('main').querySelector('[data-ob-job]'));
    el('next').hidden = false;
    // A reader hears the same heading that stands there. What changes is told beside it: a live region inside a heading leaves it without a name.
    el('state').classList.add('ob-sr');
    el('headline').hidden = false;
    el('headline').removeAttribute('aria-hidden');
    el('headline').closest('h2').after(el('state'));

    const body = el('panel-body'), connection = el('connection');
    sheets.set('connection', {title: () => label('home.connection')});
    el('next').prepend(el('hide-address'));
    connection.append(el('recover'), el('core-file'), el('main-actions'), el('must'), el('must-checks'), el('facts'));
    el('alerts').append(el('main-message'));
    el('core-note').classList.add('ob-sr');
    // Behind the one door for a proxy: a field, a button and the answer. Everything else is folded.
    el('own-answer').before(el('mine-proxy').querySelector('[data-ob-job]'));
    el('own-more').append(el('add-only'));
    el('own-else').append(el('mine-list'), el('mine-copy').parentElement, el('mine-proxy-message'));
    el('own-else').hidden = false;
    el('add-run').className = 'ob-go';
    el('add-only').className = 'ob-quiet';
    delete el('add').querySelector('label').dataset.i18n;
    delete el('text-hint').dataset.i18n;
    // These belong to experienced people, so they stand with the server and the log.
    el('more').append(el('invite'), el('tor'), el('help'), el('homeexit'), el('volunteer'));
    el('ways').querySelector('[data-ob-open="keys"]').append(el('key-count'));
    deviceSubText = createStateText(el('device-sub'), {initial: label('home.deviceOff'), distance: 5});
    el('since').append(el('public-mark'));       // How long and through whose server, in one line.
    connTimer = createTimer(el('timer'), {initialSeconds: 0, autoStart: false});

    // Keep references and form state intact. Navigation rows replace only the
    // outer disclosures, leaving one optional fold for e.g. technical details.
    const sections = page.querySelectorAll('#ob-more-keys, .ob-group, .ob-section, .ob-fold');
    for (const section of sections) {
      const id = section.id.slice(3), parent = section.parentElement.closest('details');
      const summary = section.querySelector('summary');
      const title = summary.querySelector('b') || summary.querySelector('span') || summary;
      if (parent) {
        const link = button('', null, 'ob-row');
        const text = node('span', '', title.textContent);
        if (title.dataset.i18n) text.dataset.i18n = title.dataset.i18n;
        link.append(text);
        link.dataset.obOpen = id === 'mine-proxy' ? 'more-keys' : id;
        if (id === 'routes') link.append(el('routes-now'));
        section.before(link);
      }
      sheets.set(id, {parent: parent?.id.slice(3), title: () => id === 'more-keys' ? label('own.mine') : id === 'why' ? label('home.site') : title.textContent});
      section.classList.remove('card');
      section.open = false;
      body.append(section);
    }
    const add = button('own.link', null, 'ob-row');
    add.dataset.i18n = 'workspace.unblock.own.link';
    add.dataset.obOpen = 'more-keys';
    el('mine').querySelector('summary').after(add);
    for (const trigger of page.querySelectorAll('[data-ob-open]')) {
      if (trigger.dataset.obOpen && trigger.dataset.obOpen !== 'ways') trigger.setAttribute('aria-haspopup', 'dialog');
    }
    for (const section of page.querySelectorAll('[data-ob-sheet]')) section.hidden = false;
    for (const id of ['countries', 'country', 'how', 'ai', 'check', 'move', 'vault', 'undo', 'torrents', 'safe', 'guard', 'wg-conf', 'nearby', 'repair']) el(id).hidden = false;
    sheets.get('country').parent = 'countries';
    sheets.get('country').title = () => activeCountry ? countryName(activeCountry) : label('countries.title');
    sheets.get('how').parent = 'countries';
    page.querySelectorAll('.ob-tiles button:not([role="switch"])').forEach(createTile);
    guard = createShieldPage({el, label, state: () => view, options, work, notice, running, busy: () => Boolean(flow) || auto().running === true, open: id => goTo(id, false, true),
      act: async (...request) => {
        const reply = await act(...request);
        return reply.job ? {...reply, done: follow(reply.job)} : reply;
      },
      strangers: () => { hiding = false; return askStrangers(); },
      search: () => { goTo('', false, true); return startAnew(() => findWay(options().allow_public)); }});
    stateText = createStateText(el('headline'));
    if (pendingSection) {
      const {id, focus, ways} = pendingSection;
      pendingSection = null;
      if (ways) goTo('', true);
      else openSection(id, focus);
    } else restorePlace();
  }

  // The shared tab router owns the hash. Only known section names, never
  // form contents, belong in the address.
  function goTo(id, ways = inWays, replace = false, focus) {
    const url = new URL(location.href);
    const extra = id === 'country' && /^[A-Z]{2}$/.test(activeCountry) ? activeCountry : '';
    const path = [ways && 'ways', id, extra].filter(Boolean).join('/');
    if (path) url.searchParams.set('ob', path);
    else url.searchParams.delete('ob');
    if (url.href !== location.href) {
      // Remember how many entries belong to this dialog. Escape returns
      // directly to its opener, Back still visits the individual sections.
      const state = id && !replace ? {obParent: sheet, obDepth: (history.state?.obDepth || 0) + 1} : null;
      history[replace ? 'replaceState' : 'pushState'](state, '', url);
    }
    displayPlace(id, ways, focus);
  }
  /** Whoever wants to open a file sees only that form of the page "Give the app", under its own title. */
  let opening = 'receive.title';
  const receiving = () => el('handoff').hasAttribute('data-ob-receiving');
  const titleOf = id => id === 'handoff' && receiving() ? label(opening) : sheets.get(id).title();
  function restorePlace() {
    if (!homeReady || currentTab !== 'unblock') return;
    if (consent.open && sheet !== 'safe') closeConsent();      // The question waits below the page about safety.
    const path = new URL(location.href).searchParams.get('ob') || '';
    const parts = path.split('/');
    const ways = parts[0] === 'ways', id = ways ? parts[1] : parts[0], extra = ways ? parts[2] : parts[1];
    if (id === 'country') {
      if (/^[A-Z]{2}$/.test(extra || '')) {
        activeCountry = extra;
        displayPlace('country', ways);
        if (!places) loadCountries();
        loadCountryServers(extra);
        return;
      }
      activeCountry = '';
    }
    displayPlace(sheets.has(id) ? id : '', ways);
  }
  function displayPlace(id, ways, focus) {
    if (exitMotion) {
      exitMotion.cancel();
      exitMotion = null;
    }
    if (id === 'mine-proxy') id = 'more-keys';
    if (id === 'country' && !activeCountry) {
      id = 'countries';
      if (!places) loadCountries();
    }
    const previous = sheet, switched = inWays !== ways;
    if (previous === 'more-keys' && previous !== id) stopQr();
    if (previous === 'wg-conf' && previous !== id) clearWgConf(true);
    if (previous && previous !== id && previous !== 'connection') el(previous).open = false;
    if (previous === 'phone' && previous !== id) leavePhone();
    if (previous === 'avoid' && previous !== id) leaveAvoid();
    if (previous === 'handoff' && previous !== id) forgetHandoff();
    if (((previous === 'country' && moreArea === 'country') || (previous === 'countries' && moreArea === 'countries')) &&
        previous !== id && (moreJobId || morePending)) {
      const stopId = moreJobId;
      moreRun += 1;
      morePending = false;
      moreJobId = null;
      moreCountry = '';
      moreArea = '';
      if (stopId) act('cancel', {job: stopId}).catch(() => {});
    }
    inWays = ways;
    sheet = id;
    el('ways').hidden = !ways;
    el('main').hidden = el('home').hidden = ways;
    show('share-art', 'share', ways);
    if (switched) window.scrollTo({top: 0, behavior: 'instant'});
    if (id) {
      if (!panel.open) returnTo = page.contains(document.activeElement) ? document.activeElement : null;
      if (id !== 'connection') el(id).open = true;
      el('connection').hidden = id !== 'connection';
      if (id === 'handoff') el('handoff').toggleAttribute('data-ob-receiving', focus === 'receive-file');
      write(el('panel-title'), titleOf(id));
      el('back').hidden = !history.state?.obParent && (!sheets.get(id).parent || (!ways && id === 'phone'));
      if (!panel.open) panel.showModal();
      panel.scrollTop = 0;
      const field = focus && el(focus);
      const target = field?.matches('details') ? field.querySelector('summary') : field;
      (target || el('panel-title')).focus({preventScroll: true});
      if (target) target.scrollIntoView({block: 'nearest', behavior: 'instant'});
      if (id === 'guard' && guard) {
        guard.render();
        guard.load();
      }
      if (id === 'more-keys') {
        renderOwn();
        if (!focus) el('text').focus({preventScroll: true});
        loadOwnProxies(true);
      }
      if (id === 'wg-conf') renderWgConf();
    } else {
      if (panel.open) panel.close();
      if (previous && returnTo?.isConnected && returnTo.checkVisibility()) returnTo.focus({preventScroll: true});
      else if (switched || previous) (ways ? el('ways-title') : el('connect')).focus({preventScroll: true});
    }
    if (id === 'avoid') renderAvoid();
    if (id === 'country') renderCountrySheet();
    if (id === 'how') renderHow();
    placeMainMessage();
    if (id === 'why' && !focus) el('host').focus({preventScroll: true});
    syncLens();
  }
  let exitMotion;
  function dismissPanel() {
    const depth = history.state?.obDepth;
    if (depth && depth < history.length) history.go(-depth);
    else goTo('', inWays, true);
  }
  function closePanel() {
    if (!present() || isReducedMotion()) return dismissPanel();
    if (exitMotion) return;
    exitMotion = panel.animate([{transform: getComputedStyle(panel).transform}, {transform: 'translateX(100%)'}],
      {duration: DUR.base, easing: 'cubic-bezier(.22,1,.36,1)', fill: 'forwards'});
    exitMotion.onfinish = dismissPanel;
  }
  function placeMainMessage() {
    const msg = el('main-message');
    const trouble = !inWays && !sheet && Boolean(notices.get('main')) && !el('hero').hidden;
    const host = sheet === 'more-keys' ? el('own-answer') : trouble ? el('hero').querySelector('.ob-hero-text') : el('alerts');
    if (!host || host.contains(msg)) return;
    if (trouble) el('again').before(msg);
    else host.append(msg);
  }
  function closeConsent() {
    hiding = false;
    nextCountry = null;
    consent.hidden = true;
    consent.close();
    render();
    el('connect').focus({preventScroll: true});
  }
  page.addEventListener('click', event => {
    const link = event.target.closest('[data-ob-open]');
    if (!link) return;
    if (link.matches('a')) {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
    }
    const id = link.dataset.obOpen;
    if (id === 'guard' && consent.open) closeConsent();
    if (link.dataset.obFocus && sheets.has(id)) openSection(link.dataset.obFocus, link.dataset.obFocus);
    else if (sheets.has(id)) goTo(id);
    else goTo('', id === 'ways');
  });
  el('shield').addEventListener('keydown', event => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    event.preventDefault();
    goTo('guard');
  });
  el('close').addEventListener('click', closePanel);
  el('back').addEventListener('click', () => {
    if (history.state?.obParent) history.back();
    else goTo(sheets.get(sheet).parent, inWays, true);
  });
  window.addEventListener('popstate', restorePlace);
  for (const dialog of [panel, consent]) {
    const dismiss = dialog === panel ? closePanel : closeConsent;
    dialog.addEventListener('cancel', event => { event.preventDefault(); dismiss(); });
    dialog.addEventListener('click', event => {
      if (event.target !== dialog) return;
      const {left, top, right, bottom} = dialog.getBoundingClientRect();
      if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) dismiss();
    });
    dialog.addEventListener('keydown', event => {
      if (event.key !== 'Tab') return;
      const controls = [...dialog.querySelectorAll('button, input, select, textarea, a[href], summary, [tabindex]')]
        .filter(item => item.tabIndex >= 0 && !item.disabled && item.checkVisibility() && (item.type !== 'radio' || item.checked));
      const first = controls[0], last = controls.at(-1);
      if (first && (event.shiftKey ? document.activeElement === first || !controls.includes(document.activeElement) : document.activeElement === last)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    });
  }
  document.addEventListener('pwb:tool', event => {
    const {tab, target} = event.detail;
    if (tab !== 'unblock') return;
    const section = target.closest('.ob-section, .ob-group, .ob-fold, #ob-more-keys, #ob-connection');
    // A switch that stands on the page of all ways itself, without a panel of its own.
    if (!section && !el('ways').contains(target)) return;
    if (!section) return queueMicrotask(() => {
      if (homeReady) goTo('', true);
      else if (!view) pendingSection = {ways: true};
    });
    queueMicrotask(() => {
      if (homeReady) {
        const fold = target.closest('details');
        openSection(section.id.slice(3), fold && fold !== section ? fold.id.slice(3) : undefined);
      }
      else if (!view) pendingSection = {id: section.id.slice(3)};
    });
  });

  // ---- Round flags. The drawings are shared with the other pages: frontend/app/flags.js ----

  function putFlag(box, code) {
    if (box.dataset.code === code) return;
    box.dataset.code = code;
    box.replaceChildren(...(code ? [drawFlag(code)] : []));
  }

  // ---- Traffic as two small graphs ---------------------------------------------

  const flowRows = {down: [], up: []};
  let flowSeen = null;
  /** Megabits per second between two answers of the service. The first answer has nothing to compare with. */
  function countFlow() {
    const {up, down, since} = session(), now = performance.now();
    if (!Number.isFinite(up) || session().phase !== 'connected') {
      flowSeen = null;
      flowRows.up.length = flowRows.down.length = 0;
      return;
    }
    if (flowSeen && flowSeen.since === since && now - flowSeen.at > 400) {
      const seconds = (now - flowSeen.at) / 1000;
      for (const name of ['down', 'up']) {
        flowRows[name].push(Math.max(0, session()[name] - flowSeen[name]) * 8 / 1e6 / seconds);
        if (flowRows[name].length > 40) flowRows[name].shift();
      }
      flowStarted = now;
    } else if (flowSeen?.since === since) return;
    flowSeen = {up, down, since, at: now};
  }
  let flowStarted = 0, flowLastPaint = 0, flowTask = null, flowShownAt = -1;
  const FLOW_GLIDE_MS = 900, FLOW_STEP_MS = 150;
  const rate = value => new Intl.NumberFormat(lang, {maximumFractionDigits: value < 10 ? 1 : 0}).format(value);
  function drawFlow() {
    const slide = isReducedMotion() ? 1 : clamp((performance.now() - flowStarted) / FLOW_GLIDE_MS, 0, 1);
    const accent = getComputedStyle(page).getPropertyValue('--pw-accent').trim() || '#34d399';
    for (const name of ['down', 'up']) {
      const canvas = el('graph-' + name), width = canvas.clientWidth, height = canvas.clientHeight, dpr = Math.min(2, devicePixelRatio || 1);
      if (!width) continue;
      if (canvas.width !== Math.round(width * dpr)) { canvas.width = Math.round(width * dpr); canvas.height = Math.round(height * dpr); }
      const ctx = canvas.getContext('2d'), rows = flowRows[name].slice(-16), step = width / 13, top = Math.max(.4, ...rows) * 1.18;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      // Newest at the right edge; the line glides to the left until the next answer comes.
      const points = Array.from({length: 16}, (_, at) => [width + (at - 14 - slide) * step, height - 5 - (rows[rows.length - 16 + at] || 0) / top * (height - 12)]);
      const line = () => {
        ctx.beginPath();
        ctx.moveTo(...points[0]);
        for (let at = 1; at < points.length; at++) {
          const [x0, y0] = points[at - 1], [x1, y1] = points[at], middle = (x0 + x1) / 2;
          ctx.bezierCurveTo(middle, y0, middle, y1, x1, y1);
        }
      };
      line();
      ctx.lineTo(points.at(-1)[0], height); ctx.lineTo(points[0][0], height);
      const fill = ctx.createLinearGradient(0, 0, 0, height);
      ctx.globalAlpha = .34; fill.addColorStop(0, accent); fill.addColorStop(1, 'transparent'); ctx.fillStyle = fill; ctx.fill();
      ctx.globalAlpha = 1; line(); ctx.strokeStyle = accent; ctx.lineWidth = 2.6; ctx.lineCap = 'round'; ctx.stroke();
    }
  }
  function renderFlow(on) {
    const show = on && session().sites !== 'direct' && Number.isFinite(session().down);
    el('flow').hidden = !show;
    if (!show) { flowTask?.(); flowTask = null; flowShownAt = -1; return; }
    for (const name of ['down', 'up']) write(el('flow-' + name), rate(flowRows[name].at(-1) || 0));
    if (isReducedMotion() || !present()) { flowTask?.(); flowTask = null; return drawFlow(); }
    if (flowShownAt === flowStarted) return;
    flowShownAt = flowStarted;
    flowLastPaint = 0;
    flowTask?.();
    drawFlow();
    flowLastPaint = performance.now();
    flowTask = scheduleTask((_, now) => {
      if (now - flowStarted >= FLOW_GLIDE_MS) { drawFlow(); flowTask = null; return false; }
      if (now - flowLastPaint >= FLOW_STEP_MS) { drawFlow(); flowLastPaint = now; }
      return true;
    });
  }

  // ---- Pictures. One is loaded only when its state is shown --------------------

  const pictureName = name => `/art/${name}-${!['trouble', 'share'].includes(name) && document.documentElement.dataset.theme === 'light' ? 'light' : 'dark'}.webp`;
  function show(id, name, visible) {
    const image = el(id), source = pictureName(name);
    if (visible && image.getAttribute('src') !== source) {
      image.dataset.ready = '';
      image.onload = () => { image.dataset.ready = 'yes'; };
      image.src = source;
      image.hidden = false;
    }
    image.dataset.on = visible ? 'yes' : '';
  }

  let deviceAsked = null, deviceBefore = null;      // What the switch is asked for, and what was saved before the press.
  let lens, stateText, stepList, stepOrder = '', lensWays = '', lensMode = 'off';
  // Night stands behind the button in the dark theme and a morning in the light one. The glass takes its light from there.
  const lensTheme = () => document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
  function syncLens() {
    if (!homeReady) return;
    const visible = present() && !inWays && !page.hasAttribute('data-ob-disabled') && !el('hero').hidden;
    if (!lens) {
      if (!visible) return;
      lens = new Lens(el('connect'), {theme: lensTheme(), state: lensMode});
    }
    lens.setVisible(visible);
    if (!visible) return;
    lens.theme(lensTheme());
    const rows = list(auto().steps);
    const showWays = lensMode === 'searching' || (lensMode === 'connected' && lens.state() === 'searching');
    const ways = showWays ? rows.map(({way, state}) => ({id: way, state})) : [];
    const signature = JSON.stringify(ways);
    if (signature !== lensWays) {
      lens.ways(ways);
      lensWays = signature;
    }
    lens.state(lensMode);
    lens.progress(lensMode === 'searching' ? ring : null);
  }
  window.addEventListener('pagehide', event => {
    if (!event.persisted) lens?.destroy();
  });
  new MutationObserver(() => { if (homeReady && view) renderHero(); }).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});

  const countryOf = item => {
    const code = item?.country || nodes().find(row => row.id === item?.id)?.country;
    return typeof code === 'string' && /^[A-Za-z]{2}$/.test(code) ? code.toUpperCase() : '';
  };
  const countryName = code => new Intl.DisplayNames([lang], {type: 'region'}).of(code);
  function serverPlace(item, {code = countryOf(item), showCountry = true, showTime = true} = {}) {
    const at = item.last?.at ?? item.at;
    const verified = item.country_checked === true || item.checked === true;
    // The service gives the last server test, not a separate timestamp for geolocation.
    const source = !code ? 'unknown' : verified ? 'exit' : (item.promised || item.source === 'public' || item.own === false) ? 'list' : 'name';
    const when = showTime ? (Number.isFinite(at) && at > 0 && at <= Date.now() / 1000 + 60
      ? uiLabel('serverPlace.test', {time: moment(at)}) : uiLabel('serverPlace.noTime')) : '';
    return [showCountry && code && countryName(code), uiLabel('serverPlace.' + source), when].filter(Boolean).join(' · ');
  }
  /** Without a list of the person the service opens about eighty names. Their number says enough. */
  const bypassText = () => listedSites().length > 3 ? label('home.bypassMany', {count: listedSites().length}) :
    label(addressHidden() === false ? 'home.bypass' : 'note.bypass', {sites: siteNames(listedSites())});      // The line with the shield says the rest.

  // Russian and Ukrainian names change their ending in "sites see ...". Abbreviations such as США do not.
  const seenName = name => !['ru', 'uk'].includes(lang) ? name : name.split(/([\s-]+)/).map(word =>
    word.length < 3 || word === word.toUpperCase() ? word : word.replace(/ая$/, 'ую').replace(/(?<=[^у])я$/, 'ю').replace(/а$/, 'у')).join('');
  let nowState = null, nowPending = false, nowToken = 0;
  let searchSticky = {active: false, country: '', done: 0, total: 0, widened: false, step: ''};
  function updateSearchSticky() {
    if (!auto().running) {
      searchSticky = {active: false, country: '', done: 0, total: 0, widened: false, step: ''};
      return;
    }
    const country = searchCountry();
    const trying = list(auto().steps).find(row => row.state === 'trying');
    const widened = Boolean(nowState?.widened || trying?.stage === 'rest');
    if (!searchSticky.active || searchSticky.country !== country) {
      searchSticky = {active: true, country, done: 0, total: 0, widened: false, step: ''};
    }
    if (widened && !searchSticky.widened) {
      searchSticky.widened = true;
      searchSticky.done = 0;
      searchSticky.total = 0;
    }
    const liveTotal = Number(nowState?.total) > 0 ? Number(nowState.total) : Number(trying?.total) > 0 && !trying?.stage ? Number(trying.total) : 0;
    const liveDone = Number(nowState?.total) > 0 ? Number(nowState.done || 0) : Number(trying?.total) > 0 && !trying?.stage ? Number(trying.done || 0) : 0;
    if (liveTotal > 0) {
      searchSticky.total = liveTotal;
      searchSticky.done = Math.min(liveDone, liveTotal);
    }
    if (nowState?.step) searchSticky.step = nowState.step;
  }
  function whatIsHappeningNow() {
    const runningJobs = jobs().filter(item => item.state === 'running');
    const readJob = runningJobs.find(item => item.action === 'countries.read');
    if (readingLists || readJob || (auto().running && nowState?.reading)) return label('places.now.reading');
    const moreJob = runningJobs.find(item => item.action === 'countries.more');
    const liveMore = nowState?.more || (moreJob && moreCountry ? {country: moreCountry, done: moreJob.done || 0, total: moreJob.total || 0} : null);
    if (liveMore && liveMore.country) {
      const name = countryName(liveMore.country);
      return Number(liveMore.total) > 0 ? label('places.now.moreBusy', {country: name, done: Math.min(Number(liveMore.done) || 0, Number(liveMore.total)), total: Number(liveMore.total)}) :
        label('places.now.moreStart', {country: name});
    }
    if (auto().running) {
      const rows = list(auto().steps), trying = rows.find(row => row.state === 'trying');
      const chosen = rows.some(row => row.state === 'chosen');
      const country = searchCountry();
      if (chosen || nowState?.step === 'opening') return label(country ? 'places.now.foundOpening' : 'places.now.opening');
      const loading = !packedCore() && (auto().installing || !view?.core?.installed);
      if (loading) {
        const job = runningJobs.findLast(item => ['auto.start', 'core.install'].includes(item.action) && Number(item.total) > 0);
        return job ? label('step.component') + ' · ' + label('progress', {done: size(job.done || 0), total: size(job.total)}) : label('step.component');
      }
      if (trying && ['tor', 'warp'].includes(trying.way)) {
        const key = trying.way === 'tor' ? (trying.stage === 'download' ? 'step.torLoad' : 'step.tor') : 'step.warp';
        return label(key);
      }
      const checking = Boolean((trying && ['public', 'own', 'proxies', 'reserve'].includes(trying.way)) || searchSticky.total > 0 || ['named', 'rest'].includes(nowState?.step));
      if (checking) {
        const hasCount = searchSticky.total > 0;
        if (country) {
          const name = countryName(country);
          if (searchSticky.widened) return hasCount ? label('places.now.checkingRest', {country: name, done: searchSticky.done, total: searchSticky.total}) : label('places.now.checkingRestPlain', {country: name});
          return hasCount ? label('places.now.checkingCountry', {country: name, done: searchSticky.done, total: searchSticky.total}) : label('places.now.checkingCountryPlain', {country: name});
        }
        return hasCount ? label('places.now.checking', {done: searchSticky.done, total: searchSticky.total}) : label('places.now.checkingPlain');
      }
      return label('step.network');
    }
    if (session().phase === 'checking' || runningJobs.some(item => ['sites.check', 'recheck'].includes(item.action))) return label('places.now.opening');
    const reserveJob = runningJobs.find(item => item.action === 'reserve.refresh');
    if (reserveJob || nowState?.reserve) {
      return Number(reserveJob?.total) > 0 ? label('places.now.reserveCount', {done: Math.min(Number(reserveJob.done) || 0, Number(reserveJob.total)), total: Number(reserveJob.total)}) : label('places.now.reserve');
    }
    return '';
  }
  const hasMoreJob = () => morePending || moreJobId !== null || jobs().some(item => item.action === 'countries.more' && item.state === 'running');
  function nowIsBusy() {
    const reserveRunning = jobs().some(item => item.action === 'reserve.refresh' && item.state === 'running');
    const countryBusy = (sheet === 'countries' || sheet === 'country') && (auto().running || readingLists || hasMoreJob() || reserveRunning);
    return Boolean((auto().running && Boolean(searchCountry())) || hasMoreJob() || countryBusy);
  }
  function renderNowLines() {
    if (view && !auto().running && !readingLists && !hasMoreJob() && !jobs().some(item => item.action === 'reserve.refresh' && item.state === 'running')) {
      nowState = null;
      nowToken += 1;
    }
    const text = view ? whatIsHappeningNow() : '';
    const progressShown = Boolean(el('progress') && !el('progress').hidden);
    for (const id of ['now', 'countries-now', 'country-now-line']) {
      const box = el(id);
      if (!box) continue;
      if (id === 'now' && progressShown) {
        write(box, '');
        box.hidden = true;
        continue;
      }
      write(box, text);
      box.hidden = !text;
    }
  }
  async function pollNow() {
    if (nowPending || !view || !present()) return;
    if (!nowIsBusy()) {
      nowState = null;
      nowToken += 1;
      return;
    }
    const token = ++nowToken;
    nowPending = true;
    try {
      const reply = await api('/api/unblock', {action: 'countries.now'}, {timeoutMs: 8000});
      if (reply?.ok === true && token === nowToken && nowIsBusy()) {
        nowState = reply;
        updateSearchSticky();
        renderNowLines();
        if (auto().running) renderSteps(true);
      }
    } catch { /* quiet snapshot */ } finally {
      nowPending = false;
    }
  }
  /** Steps that everybody understands. The exact ways are in the details. */
  function searchSteps() {
    updateSearchSticky();
    const rows = list(auto().steps), trying = rows.find(row => row.state === 'trying'), chosen = rows.some(row => row.state === 'chosen') || nowState?.step === 'opening';
    const ended = row => ['failed', 'skipped', 'chosen'].includes(row.state);
    const servers = rows.some(row => ['public', 'proxies', 'reserve'].includes(row.way) && row.state === 'failed');
    const first = !trying || (trying.way === 'without_server' && !servers) || (trying.way === 'own' && !auto().network && !trying.total);
    const network = first && !chosen ? 'active' : 'done', serving = network === 'done' && !chosen ? 'active' : chosen ? 'done' : 'waiting';
    const far = serving === 'active' && {tor: trying?.stage === 'download' ? 'step.torLoad' : 'step.tor', warp: 'step.warp'}[trying?.way];
    const stickyCount = searchSticky.total > 0 ? {done: searchSticky.done, total: searchSticky.total} : null;
    const rawCount = trying?.total > 0 ? {done: Math.min(trying.done || 0, trying.total), total: trying.total} : null;
    const counted = serving === 'active' ? (trying?.stage ? rawCount : (stickyCount || rawCount)) : null;
    const count = !counted ? '' : trying?.stage === 'download' ? label('progress', {done: size(counted.done), total: size(counted.total)}) :
      trying?.stage === 'connect' ? label('step.percent', {percent: counted.done}) : label('progress', counted);
    // One number at a time: nothing can be tried before the missing part of the application is here.
    const loading = !packedCore() && (auto().installing || (auto().running && !view.core?.installed));
    const country = searchCountry();
    const ways = rows.filter(row => row.way !== 'without_server' && row.state !== 'skipped'), over = ways.filter(ended).length;
    const share = ways.length ? (over + (counted ? counted.done / counted.total : 0)) / ways.length : 0;
    const ring = chosen ? .96 : network === 'active' ? .06 : .1 + .8 * Math.min(1, share);
    if (country && !far) {
      const reading = Boolean(readingLists || nowState?.reading);
      const widened = searchSticky.widened;
      const name = countryName(country);
      const items = [{id: 'network', status: network, label: label('step.network')}];
      if (loading) {
        const job = jobs().findLast(item => ['auto.start', 'core.install'].includes(item.action) && item.state === 'running' && Number(item.total) > 0);
        items.push({id: 'component', status: 'active', label: label('step.component'), progress: job ? job.done / job.total : null, statusText: partText(job)});
      }
      if (reading) items.push({id: 'reading', status: 'active', label: label('places.step.reading')});
      const namedStatus = loading || reading ? 'waiting' : widened ? 'failed' : serving;
      items.push({id: 'named', status: namedStatus, label: label('places.step.named', {country: name}),
        statusText: widened ? label('places.step.noneNamed') : namedStatus === 'active' && counted ? count : '',
        progress: namedStatus === 'active' && counted ? counted.done / counted.total : null});
      if (widened) {
        items.push({id: 'rest', status: loading || reading ? 'waiting' : serving, label: label('places.step.rest'),
          statusText: serving === 'active' && counted ? count : '',
          progress: serving === 'active' && counted ? counted.done / counted.total : null});
      }
      items.push({id: 'open', status: chosen ? 'active' : 'waiting', label: label('step.open')});
      return {items, ring};
    }
    const items = [{id: 'network', status: network, label: label('step.network')},
      {id: 'servers', status: loading && serving === 'active' ? 'waiting' : serving, label: label(['first', 'second'].includes(trying?.stage) ? 'shield.step.' + trying.stage : far || 'step.servers'), statusText: counted && !loading ? count : '', progress: counted && !loading ? counted.done / counted.total : null},
      {id: 'open', status: chosen ? 'active' : 'waiting', label: label('step.open')}];
    if (loading) {
      const job = jobs().findLast(item => ['auto.start', 'core.install'].includes(item.action) && item.state === 'running' && Number(item.total) > 0);
      items.splice(1, 0, {id: 'component', status: 'active', label: label('step.component'), progress: job ? job.done / job.total : null,
        statusText: partText(job)});
    }
    return {items, ring};
  }
  let friendly, friendlyOrder = '';
  const partText = job => Number(job?.total) > 0 ? label('progress', {done: size(job.done || 0), total: size(job.total)}) : downloadSize();
  function partSteps(job) {
    const progress = Number(job.total) > 0 ? job.done / job.total : null;
    return {items: [{id: 'component', status: 'active', label: label('step.component'), progress, statusText: partText(job)}, {id: 'open', status: 'waiting', label: label('step.open')}], ring: .06 + .5 * (progress || 0)};
  }
  function renderSteps(searching) {
    const part = searching && !auto().running && jobs().findLast(item => item.action === 'core.install' && item.state === 'running');
    el('progress').hidden = !searching || (!part && !list(auto().steps).length);
    if (el('progress').hidden) return null;
    const {items, ring} = part ? partSteps(part) : searchSteps(), order = items.map(item => item.id).join();
    if (friendly && friendlyOrder === order) items.forEach(item => friendly.update(item.id, {prefix: '', ...item}));
    else {
      friendly?.destroy();
      friendly = createSearchSteps(el('progress'), items);
      friendlyOrder = order;
    }
    return ring;
  }
  let ring = null;

  /** The network itself is in the way, and what to do about it is known. */
  /** Servers were not even tried, because the person leaves out their countries. */
  const leftOut = () => auto().code === 'nothing_worked' && session().reason === 'countries_avoided';
  const networkWants = () => session().reason === 'clock_wrong' ? 'home.clock' : auto().code === 'nothing_worked' && {sign_in_first: session().sites === 'closed' ? 'home.signInClosed' : 'home.signIn', names_only: 'home.namesOnly'}[session().reason] || '';
  // What somebody has measured or found out. An older service tells nothing, and then nothing is said.
  const truth = () => view?.truth || {};
  /** A pause of the VPN: sites go directly until its end, and then the same server takes over. */
  const paused = () => session().phase === 'paused';
  /** The address has to stay hidden: a browser alone is not enough for that. */
  const hidesAddress = () => options().hide_address === true || (view?.shield?.level || 'one') !== 'one';
  /** Any wish to stay closed. `may_be_open` of the service (promise.py) has the same rule. */
  const staysClosed = () => hidesAddress() || view?.options?.kill_switch === true;        // `options()` leaves this one out.
  const clockTime = stamp => new Date(stamp * 1000).toLocaleTimeString(lang, {hour: '2-digit', minute: '2-digit'});
  const pauseEnd = () => ({time: clockTime(view?.pause?.until || Date.now() / 1000)});
  const clockNow = () => ({now: new Intl.DateTimeFormat(lang, {dateStyle: 'long', timeStyle: 'short'}).format(new Date())});
  const openClock = () => act('clock.open').catch(error => report('main', error));
  /** Nothing opens on purpose: the address has to stay hidden, and there is no server. */
  const sealed = () => truth().sealed === true && session().phase === 'blocked' && session().sites === 'closed';
  /** Why it is closed, and whether it opens by itself. */
  const sealedText = () => label('home.' + (session().code === 'address_visible' ? 'sealedVisible' : truth().goes_on === false ? 'sealedPress' :
    auto().code || list(auto().steps).length ? 'sealedWhy' : 'sealedOwn'));
  let callsNone = '', torrents = false;
  /** Torrents need the whole computer, a server of the person and a closed internet after a break. Nothing less is offered. */
  function renderTorrents() {
    const own = enabledKeys().some(item => item.source !== 'public');
    el('ways-torrents').hidden = view?.capabilities?.device !== true;
    el('torrents-run').hidden = !own;
    el('torrents-need').hidden = el('torrents-add').hidden = own;
  }
  function renderCalls(on) {
    const found = truth().calls, whole = session().device === true, ident = session().current?.id || '';
    const looking = jobs().some(job => job.action === 'calls.server' && job.state === 'running');
    if (callsNone && callsNone !== ident) callsNone = '';
    // Without the whole computer games go past the server, so only its answer is told and what to do.
    const key = !on ? '' : looking ? 'calls.looking' : callsNone && found === 'blocked' ? 'calls.none' :
      found === 'blocked' ? whole ? 'calls.blocked' : view?.capabilities?.device ? 'calls.blockedOff' : '' : whole ? found === 'pass' ? 'calls.pass' : '' : found === 'pass' && view?.capabilities?.device ? 'calls.passOff' : '';
    el('calls').hidden = !key;
    const loss = truth().calls_loss;
    const hasLoss = (key === 'calls.pass' || key === 'calls.passOff') && loss && Number.isFinite(loss.loss_pct);
    let text = key ? label(key) : '';
    let poorLoss = false;
    if (hasLoss) {
      const pct = Math.max(0, Math.min(100, Math.round(loss.loss_pct)));
      const level = pct <= 1 ? 'good' : pct <= 5 ? 'fair' : 'poor';
      poorLoss = level === 'poor';
      const extra = [];
      if (Number.isFinite(loss.delay_ms) && loss.delay_ms > 0) extra.push(speed(loss.delay_ms));
      extra.push(t('loss.line', {pct: new Intl.NumberFormat(lang).format(pct), word: t('loss.' + level)}));
      text += ' · ' + extra.join(' · ');
    }
    write(el('calls-state'), text);
    // Who has chosen one constant server keeps it.
    el('calls-other').hidden = !(['calls.blocked', 'calls.blockedOff'].includes(key) || (poorLoss && ['calls.pass', 'calls.passOff'].includes(key))) || nodes().length < 2 || session().strategy === 'manual';
  }

  function updateHome(phase, title, busy, on, stranger, current, nowText, full) {
    if (auto().running && view?.shield?.proving === true) on = false;       // Two servers are not a connection before they are proved in use.
    const offline = isOfflineNow() || (!on && auto().code === 'nothing_worked' && session().reason === 'offline');
    const reconnecting = !failed && !offline && phase === 'reconnecting' && !busy && !auto().running;
    const news = notices.get('main'), bad = !on && !reconnecting && (news?.tone === 'bad' || (auto().code && auto().code !== 'cancelled'));
    // Without an answer of the application itself nothing here can help. Its message has the button that asks it again.
    const gone = failed && news?.state === true;
    const resting = phase === 'paused' && !failed;
    // In the game mode nobody takes the place of a silent server. Its card has the reason and the three ways on.
    const silent = Boolean(view?.game?.silent) && !on && !failed && !resting;
    const problem = !resting && (failed || offline || phase === 'blocked' || view?.recovery || view?.dns_recovery || bad);
    // The connection is there, and the settings of the computer lead past it. That is the news, not the connection.
    const unreached = on && title === 'apps' && Boolean(options().system_proxy);
    const searching = !failed && !reconnecting && !offline && (busy || view?.restoring === true && !view.recovery || ['starting', 'checking'].includes(phase) || (auto().running && !on));
    lensMode = searching ? 'searching' : reconnecting || unreached && !problem ? 'reconnecting' : problem ? 'trouble' : on ? 'connected' : 'off';
    if (el('hero').dataset.lens !== lensMode) el('hero').dataset.lens = lensMode;
    page.dataset.lens = lensMode;
    el('home').dataset.searching = String(searching);
    // The picture takes the place of the button only when there is something to do instead of pressing it again.
    const pictured = lensMode === 'trouble' && !on;
    const shield = guard?.home({on, searching, problem: Boolean(problem)}) || {routed: false, note: '', stuck: false, proving: false, told: ''};
    show('scene-night', 'night', !on);
    show('scene-aurora', 'aurora', on || searching);
    el('scene-aurora').dataset.on = on ? 'yes' : '';
    show('picture', 'trouble', pictured);
    el('connect').inert = pictured;
    // First the page of this network. Another server, country or network is no help before that.
    const signIn = ['home.signIn', 'home.signInClosed'].includes(networkWants());
    const headline = resting ? label('pause.until', pauseEnd()) : silent ? label('home.sealed') : offline && !on ? label('home.offline') : globalThis.pwbGuardAsks?.(view) ? globalThis.pwbGuardAsks(view) : reconnecting ? label('home.reconnecting') :
      searching ? label('home.moment') :
      on ? label(unreached ? 'home.past' : title === 'connected' ? 'home.on' : 'phase.' + title) : signIn && problem ? label('home.signInTitle') : problem ? label(sealed() ? 'home.sealed' : 'home.trouble') : label('home.hello');
    stateText.set(headline);
    el('headline').classList.toggle('ob-long', headline.length > 20);
    write(el('pill-text'), label(searching ? 'home.search' : on ? 'home.pillOn' : reconnecting ? 'home.pillWeak' : 'home.pillOff'));
    el('pill').hidden = on || pictured || searching || resting;
    write(el('summary'), full || label('phase.' + title));
    const message = el('main-message').querySelector('p')?.textContent;
    // The ports of this very app can hold the settings of the computer. Then the way out leads there.
    const held = session().system_proxy_holder === 'gateway';
    // Or this system has no setting that the app could change. The same press would fail again: the whole computer, or the address for the programs.
    const fixed = !held && /unsupported|gsettings_unavailable/.test(list(view?.events).findLast(event => /^system_proxy_(failed|changed)$/.test(event.code))?.reason || '');
    const fix = held ? 'firstrun.openGateway' : fixed ? 'check.whole' : 'reach.use';
    el('past-fix').hidden = !unreached || held && !document.querySelector('.nav[data-tab="gateway"]:not([data-unavailable])') || fixed && (view?.capabilities?.device !== true || truth().other_vpn === true);
    el('past-fix').dataset.fix = fix;
    write(el('past-fix'), label(fix));
    const available = !unreached && !el('whole').hidden || !el('all-sites').hidden || !el('more-proxies').hidden;
    const row = current && nodes().find(item => item.id === current.id);
    // Of a pair both countries are measured, or the service does not call it one. Sites see the second.
    const code = ['two', 'sealed'].includes(view?.shield?.now) && view.shield.pair ? view.shield.pair.exit?.country || '' : row?.country_checked === true ? countryOf(row) : '';
    const name = !current ? '' : code ? countryName(code) : stranger ? label('home.freeServer') : quoted(routeName(current));
    const nothingClosed = title === 'bypass' && list(auto().steps).some(item => item.state === 'chosen' && item.code === 'already_open');
    const looked = auto().country?.country === wantedCountry() ? auto().country : null;
    let text = '';
    // The address has to stay hidden, and the settings of the computer are not ours: that is the news now.
    const exposed = truth().sealed === true && phase === 'blocked' && session().sites === 'direct' && Boolean(nowText);
    if (resting) text = label('pause.note', pauseEnd());
    else if (silent) text = '';
    else if (offline && !on) text = label('home.offlineHint');
    else if (reconnecting) text = nowText || label('note.reconnecting');
    else if (problem && !searching && shield.note && !networkWants()) text = shield.note;
    else if (problem && !searching) text = view?.recovery || view?.dns_recovery ? news?.key === 'recoverOurs' ? '' : label('recover') : news?.key === 'err.nothingWorked' || auto().code === 'nothing_worked' ? networkWants() ? label(networkWants(), clockNow()) : sealed() ? sealedText() : exposed ? nowText : strangersOff() ? label('home.strangersOff') : wantedCountry() ? [label('home.troubleCountry', {country: countryName(wantedCountry())}), looked && looked.known > looked.left && label('countries.tried', {done: amount(looked.known - looked.left), known: amount(looked.known)})].filter(Boolean).join(' ') : label('home.troubleWhy') : networkWants() ? message ? '' : label(networkWants(), clockNow()) :
      sealed() ? sealedText() : exposed ? nowText : message ? '' : full;
    else if (searching) text = [searchCountry() ? label('countries.looking', {country: countryName(searchCountry())}) : label('home.momentHint'), searchCountry() && searchSticky.widened && label('places.step.widened'), auto().keeps && label('countries.keeps'), auto().running && (!flow || truth().sealed) && nowText].filter(Boolean).join(' ');
    // The page was opened anew in the middle of a search beside the connection.
    else if (on && auto().keeps) text = [searchCountry() && label('countries.looking', {country: countryName(searchCountry())}), label('countries.keeps')].filter(Boolean).join(' ');
    else if (unreached) text = fixed && session().port ? label('note.appsOnly', {address: '127.0.0.1:' + session().port}) : label(held ? 'err.systemBusy' : 'home.pastHint');
    else if (on && nothingClosed) text = label('auto.open');
    else if (on && title === 'bypass') text = session().code ? full : bypassText();
    else if (on && truth().other_vpn && !session().device && session().mode === 'all' && !session().code) text = label(stranger ? 'home.workVpnFree' : 'home.workVpn');
    else if (on && title === 'connected' && session().mode !== 'except' && !fewProxies() && !session().code) text = shield.told;
    else if (on) text = full;
    else if (!searching && !reconnecting && !problem && appsMissing()) text = label('programs.emptyHome');
    else if (!searching && !reconnecting && !problem && appsNeedDevice()) text = label(view?.capabilities?.device === false ? 'programs.needDeviceUnavailable' : 'programs.needDevice');
    else text = label('home.helloHint');
    if (gone || pictured && news?.key === 'err.chainMissing') text = '';  // Keep the button with its message.
    else if (pictured && leftOut() && !strangersOff()) text = label('home.troubleAvoided');
    write(el('note'), text);
    page.toggleAttribute('data-ob-told', pictured && Boolean(text));
    placeMainMessage();
    ring = renderSteps(searching);
    const unrestored = Boolean(view?.recovery || view?.dns_recovery);
    // Another network does not help against a server that forges sites.
    // Without the part that connects neither a key nor another country helps: first it has to arrive.
    const noModule = pictured && view?.core?.installed === false && ['download_failed', 'download_timeout'].includes(auto().code);
    // Refusing the system password prompt is not a network block: another Wi-Fi or proxy cannot help.
    const refusedPassword = auto().code === 'device_refused' || ['reach.refused', 'reach.refusedKept'].includes(news?.key);
    el('helps').hidden = !pictured || gone || silent || offline || unrestored || noModule || refusedPassword || session().code === 'server_forged' || networkWants() === 'home.clock' || signIn;
    el('home-own').hidden = gone || noModule || !el('helps').hidden;       // The same words are a card above.
    el('home-conf').hidden = gone;
    const limitedHere = auto().network === 'limited' || auto().code === 'entry_needed';
    el('help-few').hidden = !limitedHere;
    el('help-more').hidden = limitedHere || !untried().length;
    el('help-fastest').hidden = limitedHere || !wantedCountry();
    const failedThere = pictured && !limitedHere && !strangersOff() && wantedCountry() && auto().code === 'nothing_worked' ? wantedCountry() : '';
    if (failedThere) offerCountries(failedThere);
    else worksFor = '';
    // Two are enough here, the whole list is one press away.
    const works = failedThere ? list(places?.countries).filter(item => item.working && item.country !== failedThere).slice(0, 2) : [];
    const offered = JSON.stringify([wordsNow(), works.map(item => [item.country, item.latency_ms])]);
    if (el('help-countries').dataset.signature !== offered) {
      el('help-countries').dataset.signature = offered;
      el('help-countries').replaceChildren(...works.map(item => placeRow({code: item.country, title: countryName(item.country), small: label('countries.works', {speed: speedWord(item.latency_ms)}), ms: item.latency_ms, run: () => chooseCountry(item.country, item.own > 0)})));
    }
    el('help-network').hidden = limitedHere || Boolean(wantedCountry());

    // Where the connection comes out, and how fast it is, in words.
    el('place').hidden = !(on && current) || shield.routed || shield.proving;        // The way through two servers says more.
    if (on && current) {
      putFlag(el('flag'), code || '');
      el('flag').classList.toggle('ob-globe', !code);
      write(el('place-name'), name);
      const pace = label(!code ? 'home.countryUnchecked' : current.latency_ms <= 120 ? 'home.fastNow' : current.latency_ms <= 280 ? 'home.normalNow' : 'home.slowNow');
      // Where the country is known from and when the server was tested stands in the list behind the card.
      write(el('place-speed'), [pace, (speed(current.latency_ms) || '').replace(/\s/g, '\u00a0')].filter(Boolean).join(' · '));
      el('place').title = [stranger ? label('home.freeServer') : nameOf(current), row && serverPlace(row, {showCountry: false})].filter(Boolean).join(' · ');
    }
    renderFlow(on);
    el('check-open').hidden = !window.pwbCheck || !on || searching || reconnecting || problem;
    el('check-guard').hidden = !(Boolean(view?.shield) && on && view?.shield?.level === 'one' && stranger);
    write(el('check-last'), window.pwbCheck?.summary(lineBridge) || '');
    // The browser can go past a connection that hides the address: another program has changed the settings of the system.
    const past = on && (session().sites === 'direct' || desktopWay.past()), seen = !on ? null : past ? false : addressHidden();
    // Nobody says "hidden" before it was measured. A look takes some seconds, and it may find out nothing.
    const asked = on && seen === null && !bypassing() ? {checking: 'home.checkingAddress', unknown: 'home.addressUnknown'}[truth().address] || '' : '';
    // With "always hide" the whole computer belongs to it: calls in a browser go past its settings.
    const part = seen === true && hidesAddress() && session().device !== true;
    el('shield').hidden = seen === null && !asked;
    el('shield').classList.toggle('ob-open', seen === false || part);
    el('shield').classList.toggle('ob-asks', seen === null);
    el('shield-mark').setAttribute('d', seen === null ? 'M8.2 12h.01M12 12h.01M15.8 12h.01' : seen === false || part ? 'M12 7.5v5m0 3.4h.01' : 'm8.4 11.8 2.6 2.6 4.8-5');
    write(el('address-state'), past ? label('guard.direct') : seen === null ? asked ? label(asked) : '' : part ? label('guard.calls.text') : seen === false ? label(addressOpen() ? 'ev.addressOpen' : 'home.visible') :
      code ? label('home.seen', {country: seenName(countryName(code))}) : label(session().device ? 'home.hidden' : 'home.hiddenPages'));
    // How far it reaches, and one press to the whole computer. With rules for programs or chosen sites the texts above say it.
    const whole = session().device === true, scope = label(whole ? 'reach.onDevice' : 'reach.onSystem');
    write(el('scope-text'), part || text.includes(scope.replace(/\.$/, '')) ? '' : scope);
    el('scope-whole').hidden = whole || view?.capabilities?.device !== true || truth().other_vpn === true;     // Two of them break each other: the press would be refused.
    el('scope').hidden = !on || past || bypassing() || session().mode !== 'all' || appsMode() !== 'direct' || list(rules()?.programs).length > 0 ||
      el('scope-whole').hidden && !el('scope-text').textContent;
    renderCalls(on);
    renderTorrents();
    write(el('country-now'), wantedCountry() ? countryName(wantedCountry()) : label('home.fastest'));
    // While connected the card above names the country. During a search another choice begins it anew.
    // A pair has a drawing of its own there, and the country stays beside it.
    el('tile-country').hidden = on && Boolean(current) && !shield.routed || pictured && signIn || noModule;
    write(el('country-title'), label(on && current ? 'home.changeCountry' : 'home.country'));

    el('help-avoid').hidden = limitedHere || !leftOut();
    if (leftOut()) el('help-network').hidden = true;        // The list of the person comes first.

    if (connTimer) {
      const since = Number(session().since) || 0;
      const elapsedSec = since ? Math.floor(Date.now() / 1000 - since) : 0;
      const showTimer = on && since > 0 && elapsedSec >= 0 && elapsedSec < 86400 * 30;
      el('timer').hidden = !showTimer;
      if (showTimer) {
        if (connTimerSince !== since || !connTimer.isRunning()) {
          connTimerSince = since;
          connTimer.reset(elapsedSec);
          connTimer.start();
        }
      } else {
        connTimer.pause();
        connTimerSince = 0;
      }
    }
    // The button carries its own word, and the size of a download that it would start.
    const download = !on && !busy && !searching && !resting ? downloadSize() : '';
    write(el('connect-word'), label(searching ? 'home.search' : resting ? 'pause.now' : on || reconnecting || running() ? 'disconnect' : 'connect'));
    write(el('connect-size'), download ? label('plusDownload', {size: download}) : '');
    write(el('find-size'), downloadSize() ? label('plusDownload', {size: downloadSize()}) : '');
    el('connect').disabled = !running() && !busy && appsMissing();
    el('again').hidden = !pictured || gone || silent || shield.stuck;      // From inside a closed connection of the whole computer nothing can be found.
    const clock = pictured && networkWants() === 'home.clock';
    el('again').dataset.clock = clock ? 'yes' : '';
    el('open-anyway').hidden = silent || !resting && (!pictured || !running() || unrestored);
    write(el('open-anyway'), label(session().sites === 'closed' ? 'home.openAnyway' : 'disconnect'));
    write(el('again'), clock ? label('home.clockOpen') : unrestored ? label('recoverRun') : guard?.level() === 'sealed' && auto().code === 'terms_required' ? label('seal.openWarp') : strangersOff() ? label('home.allowFree') : label(looked?.more && !signIn && auto().code === 'nothing_worked' ? 'countries.searchMore' : 'home.again') + (pictured && downloadSize() ? ' · ' + label('plusDownload', {size: downloadSize()}) : ''));
    // Before the connection it prepares the next one: nobody has to go online with the browser alone first.
    const devOk = (on || !running() && !searching && !resting) && (view?.capabilities?.device === true || session().device === true) && !bypassing() && !busy;
    el('device-row').hidden = !devOk;
    if (devOk) {
      // The switch shows what is on, never what was only asked for.
      const devOn = (running() ? session() : options()).device === true, asking = running() && working.has('main') && deviceAsked !== null && deviceAsked !== devOn;
      el('device-switch').setAttribute('aria-checked', String(devOn));
      el('device-switch').setAttribute('aria-busy', String(asking));
      el('device-switch').disabled = working.has('main');
      deviceSubText?.set(deviceLabel(asking ? deviceAsked ? 'home.deviceAsk' : 'home.deviceEnd' : devOn ? 'home.deviceOn' : truth().partly && !unasked('home.devicePast') ? 'home.devicePartly' : truth().partly || on && options().hide_address ? 'home.devicePast' : 'home.deviceOff'));
    }
    el('cancel').hidden = !searching;
    const details = (message && news?.tone !== 'good' && !el('main-message').closest('#ob-hero')) || available || !el('core-file').hidden || !el('must-checks').hidden || (view?.recovery || view?.dns_recovery);
    el('review').hidden = busy || !details && !(!on && !problem && (appsMissing() || appsNeedDevice() && view?.capabilities?.device === true));
    if (!on && !busy && !problem && !message && appsMissing()) {
      write(el('review'), label('programs.add'));
      el('review').dataset.action = 'programs';
    } else if (!on && !busy && !problem && !message && appsNeedDevice() && view?.capabilities?.device === true) {
      write(el('review'), label('programs.turnDevice'));
      el('review').dataset.action = 'programs-device';
    } else if (on && !busy && !problem && !message && truth().other_vpn && !session().device && session().mode === 'all') {
      el('review').hidden = false;
      write(el('review'), label('home.workSites'));
      el('review').dataset.action = 'work-sites';
    } else if (!busy && !problem && !message && available) {
      const action = ['whole', 'all-sites', 'more-proxies'].find(id => !el(id).hidden);
      write(el('review'), el(action).textContent);
      el('review').dataset.action = action;
    } else {
      delete el('review').dataset.action;
      write(el('review'), label('details'));
    }
    renderDesktopBits(on);
    desktopWay.render();
    el('problem').hidden = !pictured || offline || Boolean(networkWants());
    // The invitation of github.js waits for a connection that opens what was closed before.
    const helps = on && !nothingClosed && !problem && !session().code && !fewProxies();
    document.dispatchEvent(new CustomEvent('pwb:connection', {detail: {host: el('thanks'), since: helps ? Number(session().since) || 0 : 0,
      // Never beside another card: a question of the protection and a device that asks come first.
      calm: el('tip').hidden && !news && !busy && !sheet && !inWays && document.getElementById('ob-guard-ask')?.hidden !== false && el('tile-asking').hidden}}));
    syncLens();
  }
  /** The country of the search that runs. While connected it is not the saved choice yet. */
  const searchCountry = () => auto().running && auto().country?.country || (nextCountry ?? wantedCountry());
  /** The country that the person has chosen, or nothing for the fastest one. */
  const wantedCountry = () => /^[A-Z]{2}$/.test(options().country || '') ? options().country : '';

  /** A row counts as open only together with every group around it. */
  function opened(id) {
    for (let row = el(id); row; row = row.parentElement.closest('details')) if (!row.open) return false;
    return true;
  }
  function openSection(id, focus) {
    if (!view) pendingSection = {id, focus};
    if (homeReady) {
      const field = el(focus || id);
      const target = field.closest('#ob-panel-body > *') || el(id);
      const name = target.id.slice(3);
      if (sheets.has(name)) {
        const fold = field.closest('details');
        if (fold && fold !== target) fold.open = true;
        return goTo(name === 'mine-proxy' ? 'more-keys' : name, inWays, false, focus === 'mine-text' ? 'text' : focus);
      }
    }
    const section = el(id), target = focus ? el(focus) : section.querySelector('summary');
    for (let row = focus ? target.closest('details') : section; row; row = row.parentElement.closest('details')) row.open = true;
    target.focus({preventScroll: true});
    target.scrollIntoView({block: focus ? 'center' : 'start', behavior: 'instant'});
  }
  function openAdd() {
    if (homeReady) return goTo('more-keys', inWays, false, 'text');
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
  async function loadDesktopInfo() {
    if (desktopInfo || desktopLoading) return;
    desktopLoading = true;
    try {
      const info = await api('/api/desktop', undefined, {timeoutMs: 8000});
      if (info && typeof info === 'object') desktopInfo = info;
    } catch {
      desktopInfo = {autostart: {supported: false, enabled: false}, instance: null};
    } finally {
      desktopLoading = false;
      if (view) renderDesktopBits(session().phase === 'connected');
    }
  }
  function renderDesktopBits(on) {
    const autoCfg = desktopInfo?.autostart;
    const showAuto = Boolean(autoCfg?.supported);
    el('autostart-box').hidden = !showAuto;
    if (showAuto && !desktopBusy) el('autostart').checked = Boolean(autoCfg.enabled);
    el('autostart').disabled = desktopBusy;
    el('autostart-hint').hidden = !showAuto || !el('autostart').checked;
    write(el('autostart-hint'), deviceLabel(options().device ? 'autostartDevice' : 'autostartGap'));
    // One friendly line after the first connection of a newcomer. Later it is found in the settings.
    // On macOS the item is a program of its own, elsewhere it belongs to this very process and has no number.
    const hasTray = Boolean(desktopInfo?.instance?.tray_pid) || trayIcon?.shown() === true;
    el('tray-note').hidden = !hasTray;
    el('tip-autostart').hidden = !showAuto || (Boolean(autoCfg.enabled) && !tipSaved);
    el('tip-autostart').disabled = desktopBusy || tipSaved;
    write(el('tip-autostart'), tipSaved ? label('autostartOn') + '. ' + deviceLabel(options().device ? 'autostartDevice' : 'autostartGap') : label('autostart'));
    el('tip').hidden = !on || !newcomer || (!hasTray && el('tip-autostart').hidden);
  }
  let newcomer = false, tipSaved = false, trayIcon = null;
  async function toggleAutostart() {
    if (desktopBusy || !desktopInfo?.autostart?.supported) return;
    const box = el('autostart'), wanted = box.checked;
    desktopBusy = true;
    box.disabled = true;
    try {
      const res = await api('/api/desktop/action', {action: wanted ? 'autostart-on' : 'autostart-off'});
      if (res?.autostart) desktopInfo.autostart = res.autostart;
    } catch (error) {
      box.checked = !wanted;
      report('main', error);
    } finally {
      desktopBusy = false;
      renderDesktopBits(session().phase === 'connected');
    }
  }
  const active = () => running() || view?.restoring || view?.returning || view?.recovery || view?.dns_recovery || view?.stay?.state === 'unsure' || view?.auto?.running || turns.size > 0 || waiters.size > 0 || jobs().some(job => job.state === 'running') ||
    ['desync', 'telegram', 'tor', 'sharing', 'homeexit', 'wifi', 'family', 'homepc', 'home_gateway'].some(name => tools()[name]?.running) || Boolean(tools().homeexit?.waiting);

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
      networkUi.applyState(null);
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
      newcomer = !reply.session?.running && !reply.auto?.asked && !list(reply.nodes).some(item => item.last?.ok);
    }
    view = reply;
    globalThis.pwbGuardState?.(view);
    countFlow();
    if (!homeReady && 'auto' in view) prepareHome();
    networkUi.applyState(view);
    gameUi?.applyState(view);
    if (typeof applyPurposeState === 'function') applyPurposeState(view, refresh);
    failed = false;
    page.removeAttribute('data-ob-disabled');
    if (notices.get('main')?.state) notice('main');
    // The search may succeed later by itself. Why it did not before is no news then.
    if (before && before !== 'connected' && session().phase === 'connected' && notices.get('main')?.tone === 'bad' && !keepsNews()) notice('main');
    // The reason of a failed start stays in the session, a later failure is in the events.
    if (session().phase === 'stopped' && !stopping && (before ? before !== 'stopped' : session().code)) {
      const last = session().code ? session() : list(view.events).filter(event => errorKeys.has(event.code) && !old.has(JSON.stringify(event))).at(-1);
      if (last || ['starting', 'checking'].includes(before)) report('main', fault(last?.code || 'no_working_node', last?.reason));
    }
    if (session().phase === 'connected' || list(view.events).some(event => event.code === 'connected')) {
      everConnected = true;
      loadDesktopInfo();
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
      // What took longer than one request keeps its private part back: a confirmation, a password, an invitation. It is given once.
      if (job?.state === 'done' && job.more) act('answer', {job: id}).then(waiter.resolve, waiter.reject);
      else if (job?.state === 'done') waiter.resolve(job.result || {});
      else waiter.reject(fault(!job ? 'job_lost' : job.state === 'cancelled' ? 'cancelled' : job.code, job?.reason));
    }
  }
  async function act(action, fields = {}) {
    if (action === 'start' || action === 'auto.start') networkUi.clearConflicts();
    let reply;
    try {
      reply = await api('/api/unblock', {action, ...fields}, {timeoutMs: 60000});
    } finally {
      revision += 1;
      await refresh();
    }
    if (reply?.code === 'shows_address' && mayShow(fields)) return Object.assign(await act(action, {...fields, agree: true}), {agreed: true});
    if (reply?.ok !== true) throw fault(reply?.code, reply?.reason);
    return reply;
  }
  /** The person has asked for a hidden address, and this look would go past the server. Nothing has left the computer yet. */
  function mayShow(fields) {
    if (fields.agree === true) return false;
    if (!window.confirm(label('err.showsAddress'))) throw fault('cancelled');
    return true;
  }
  async function task(action, fields = {}) {
    try { return await begun(action, fields); } catch (error) {
      if (error?.code !== 'shows_address' || !mayShow(fields)) throw error;
      return Object.assign(await begun(action, {...fields, agree: true}) || {}, {agreed: true});
    }
  }
  async function begun(action, fields) {
    const reply = await act(action, fields);
    if (!reply.job) return reply;
    if (flow) flow.job = reply.job;
    const end = follow(reply.job);
    // "Cancel" was pressed before the job had a number.
    if (flow?.stopped) act('cancel', {job: reply.job}).catch(() => {});
    return reply.agreed ? Object.assign(await end || {}, {agreed: true}) : end;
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
    if (typeof saved.country === 'string') result.country = saved.country;
    // Sent only when the person sets it: until then the service turns it on together with the whole computer.
    delete result.kill_switch;
    if (typeof saved.tell_lost === 'boolean') result.tell_lost = saved.tell_lost;
    for (const name of ['strange_on', 'home_off']) if (typeof saved[name] === 'boolean') result[name] = saved[name];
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
      if (homeReady) {
        if (consent.open) closeConsent();
        goTo('connection');
      }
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
  const refusingSites = () => {
    const rows = list(session().checks).filter(row => /^site_(refused|captcha|rate_limited)$/.test(row.code || '')).map(row => row.site);
    return rows.length ? rows : mustOpen();
  };
  const failedSites = () => list(session().checks).filter(item => item?.ok === false).map(item => item.site);
  function renderMust() {
    const known = 'must_open' in options(), sites = mustOpen();
    el('must').hidden = !known;
    write(el('must-now'), sites.length ? siteNames(sites) : label('must.any'));
    if (known && !mustDirty && document.activeElement !== el('must-list')) el('must-list').value = sites.join('\n');
    const before = Number(view?.saved?.opened) || 0;
    el('must-known').hidden = !sites.length || !before;
    write(el('must-known'), before ? label('must.known', {count: before}) : '');
    // Each site with its own answer while the connection is being made, and what is left of it after a failure.
    const checks = list(session().checks), show = checks.length && (['starting', 'checking'].includes(session().phase) || checks.some(item => item.ok === false));
    el('must-checks').hidden = !show;
    const signature = lang + JSON.stringify(checks);
    if (show && el('must-checks').dataset.signature !== signature) {
      el('must-checks').dataset.signature = signature;
      el('must-checks').replaceChildren(...checks.map(({site, ok, code}) => {
        const line = node('li', ok ? 'ob-done' : ok === false ? 'ob-failed' : ''), name = node('span', 'ob-site-name', String(site));
        name.dir = 'ltr';
        if (typeof pwbServiceSign === 'object') line.append(pwbServiceSign.node(site, site, 'sm'));
        line.append(name, node('span', 'ob-site-status', label(ok ? 'must.ok' : ok === false ? siteReasons[code] || 'must.failed' : 'must.wait')));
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

  const proxyKinds = new Set(['http', 'https', 'socks5']);
  /** What each proxy of the person can do, in words. `rows` come from the check of the service. */
  function proxyLines(rows) {
    const several = rows.length > 1;
    return rows.slice(0, 50).map(row => {
      const name = quoted([row.name || row.address, several && row.port && !String(row.name).includes(':') ? row.port : ''].filter(Boolean).join(':'));
      const place = row.country ? countryName(row.country.toUpperCase()) : '';
      const said = row.ok ? [label('proxy.works'), place, speedPlain(row.latency_ms)].filter(Boolean).join(', ') : label(errorKeys.get(row.code) || 'err.proxySilent');
      const line = node('li', row.ok ? 'ob-done' : 'ob-failed', (several || row.ok ? name + ': ' : '') + said);
      if (row.other_country) line.append(node('small', 'ob-stranger', label('proxy.otherCountry', {promised: countryName(String(row.promised).toUpperCase()), country: place})));
      return line;
    });
  }
  /** Ask each new proxy for a page. False: none of them works, and the reasons are on the screen. */
  async function checkProxies(ids, area) {
    const {rows, mine} = await task('proxies.check', ids.length ? {ids} : {}), found = list(rows), good = found.filter(row => row.ok).length;
    const blocked = mine && found.some(row => row.code === 'proxy_address_refused');
    notice(area, {key: good ? 'proxy.checked' : 'proxy.none', values: {good, count: found.length}, tone: good ? 'good' : 'bad', lines: () => proxyLines(found),
      plain: found.every(row => row.ok && !row.other_country),
      also: blocked ? () => ['proxy.mine', {address: quoted(mine)}] : null, ...(blocked && {buttons: [['copy', () => copy(area, mine)]]})});
    return good > 0;
  }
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
  let freshProxies = null;
  async function submitKeys(name = 'text', area = 'main') {
    const field = el(name);
    if (!field.value.trim()) {
      notice(area, {key: area === 'main' ? 'err.noKeys' : 'err.emptyField', tone: 'bad'});
      field.focus();
      return false;
    }
    const lines = field.value.split(/\r?\n/);
    const addresses = lines.filter(isSubscription).map(line => line.trim()), other = lines.some(line => line.trim() && !isSubscription(line));
    const known = nodes().length, before = new Set(nodes().map(item => item.id));
    let added = 0, duplicates = 0, skipped = [], unclear = [];
    freshProxies = null;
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
        // A service that names them can also check them.
        if (Array.isArray(found.ids) && found.ids.length) freshProxies = found.ids;
        unclear = rest.filter(item => item.code === 'proxy_kind_needed')
          .map(item => lines.slice(item.line - 1, item.last || item.line).join('\n')).filter(Boolean);
        skipped.push(...rest.filter(item => item.code !== 'proxy_kind_needed'));
      }
      // An import link of another application may carry a subscription.
      for (const id of list(reply.subscriptions)) await task('refresh', {id});
    }
    for (const url of addresses) await task('subscribe', {url});
    added = Math.max(added, nodes().length - known);
    const isTgProxy = item => item.code === 'unsupported_type' && Number.isInteger(item.line) &&
      /(?:(?:t|telegram)\.me\/proxy\?|tg:\/\/proxy)/i.test(lines[item.line - 1] || '');
    const hasTgProxy = skipped.some(isTgProxy);
    for (const item of skipped) if (isTgProxy(item)) item.code = 'telegram_proxy_link';
    if (!added && !duplicates && !addresses.length && !unclear.length) throw fault(hasTgProxy ? 'telegram_proxy_link' : skipped[0]?.code || 'invalid_link');
    field.value = '';
    updatePasteBadge();
    if (unclear.length) { askKind(area, unclear, added); return 'ask'; }
    const lost = skipped.map(item => [Number.isInteger(item.line) ? 'line' : 'code',
      [item.line, codeText(item.code)].filter(value => value || value === 0).join(' · ')]);
    // While another server works, a new one waits in the list. Who has just pasted it wants it now, and that is one press.
    const fresh = running() ? nodes().filter(item => !before.has(item.id)) : [];
    const turnTo = !running() || !(added || duplicates) ? [] : [...(fresh.length === 1 && !guard?.paired() ? [['keys.useNew', () => work(area, () => useKey(fresh[0].id))]] : []), ['keys.title', () => openSection('keys')]];
    // A key that most sites go past would not be used, whatever the message says.
    const some = options().mode === 'blocked' && (bypassing() || limited()) || limited(), next = {buttons: [...(some ? [['allSites', allSites]] : []), ...turnTo, ...(area === 'main' || running() ? [] : [connectButton()])],
      also: some ? () => ['addedSome', {sites: siteNames(listedSites())}] : null};
    if (skipped.length) notice(area, {key: 'addedPart', values: {count: added, skipped: skipped.length}, rows: lost.slice(0, 50), ...(hasTgProxy && {also: ['err.telegramProxy']}), ...(added || duplicates ? next : {})});
    else notice(area, added ? {key: 'added', values: {count: added}, tone: 'good', ...next} : {key: 'addedDuplicate', ...next});
    renderHero();
    if (area === 'main') {
      if (!homeReady) el('connect').focus({preventScroll: true});
    }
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
  /** The package brought the component along. Putting it in its place takes a moment and is no download. */
  const packedCore = () => view?.core?.download_bytes === 0;
  const downloadSize = () => view && !view.core?.installed && !running() && view.core?.download_bytes ? size(view.core.download_bytes) : '';
  /** The size of a download stands on the very button that starts it. */
  const withSize = key => () => {
    const download = downloadSize();
    return !download ? label(key) : key === 'connect' ? label('connectDownload', {size: download}) : label(key) + ' · ' + label('plusDownload', {size: download});
  };
  const connectButton = (changes = {}) => [withSize('connect'), () => connect(changes, true)];
  let wanted = {};
  /** Lines that were not understood stay listed until the next action, also when the rest connects. */
  // A list in which everything is as promised says nothing that "You are connected" does not say.
  const keepsNews = () => notices.get('main')?.key === 'addedPart' || Boolean(notices.get('main')?.lines) && !notices.get('main').plain;
  async function connect(changes = {}, sizeShown = false) {
    if (view && !view.core?.installed && !sizeShown && !packedCore()) {
      // Pressed on a button that did not mention the download, so this is only a question.
      notice('main', {key: 'needCore', values: () => ({size: downloadSize() || '—'}), buttons: [connectButton(changes)]});
      if (homeReady) goTo('connection');
      else showState();
      return false;
    }
    if (mustDirty && !await saveMust()) return false;
    torrents = changes.device === true && changes.remember === false;
    if (homeReady && (sheet || inWays)) goTo('', false, true);
    if (!keepsNews()) notice('main');
    const mine = begin();
    render();
    try {
      await refresh();
      if (!homeReady && el('text').value.trim()) {
        // Text that is no key must not stand in the way of the keys that are already there.
        try { if (!await submitKeys() && !enabledKeys().length) return; } catch (error) { if (!enabledKeys().length) throw error; }
      }
      if (mine.stopped) return;
      // Without a key the listed sites go around the block by themselves. This is not saved as the mode:
      // a key that is added later must serve every site.
      const usable = enabledKeys(), next = {...options(), ...(withoutServer() && {mode: 'blocked', use_desync: true, domains: bareSites(), remember: false}), ...changes};
      if (next.chain.some(id => !usable.some(item => item.id === id.slice(0, 16)))) throw fault('chain_unknown_node');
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
          // The big button below says the same already.
          return void notice('main', {...notices.get('main'), ...(!homeReady && {buttons: [connectButton(changes)]})});
        }
      }
      if (mine.stopped) return;
      stopping = false;
      await act('start', next);
      if (!mine.stopped) {
        // The status line now says it all. Lines that were not recognized stay listed.
        if (!keepsNews()) notice('main');
        return true;
      }
      stopping = true;
      await act('stop');
    } catch (error) { if (!mine.replaced) report('main', error); } finally { mine.end(); }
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
        notice('main', {key: 'recoverOurs', values: () => ({restore: label('recoverRun')}), tone: 'bad', code: last, buttons: homeReady ? [['recoverKeep', () => recover(true)]] : []});
      }
    });
  }
  // ---- A way without a key: the application looks for one by itself ----------------

  const auto = () => view?.auto || {};
  /** Do sites see another address? true, false, or null when nobody has measured it. */
  const addressHidden = () => session().address_hidden ?? auto().address_hidden ?? null;
  // The app itself had to go over to a way that does not hide the address. Nobody has pressed anything.
  const addressOpen = () => auto().address_open === true;
  /** Only a newer service can look for a way. A key of the person, or a list of sites from before, needs no search.
      Servers of strangers are no key: most of those from yesterday are gone, and the search begins with the last good one. */
  const findsWay = () => Boolean(view && 'auto' in view) && !options().chain.length && !enabledKeys().some(item => item.source !== 'public') && !withoutServer();
  const autoWays = {own: 'own', without_server: 'bare', public: 'public', warp: 'warp', proxies: 'proxies', reserve: 'reserve', tor: 'tor', double: 'double', sealed: 'sealed'};
  const autoReasons = {no_nodes: 'nokeys', sites_not_open: 'sites', address_visible: 'visible', address_unknown: 'unknown', kill_switch_needs_server: 'killSwitch', device_needs_server: 'device', not_needed: 'needless', whitelist_only: 'closed', tor_missing: 'absent', reserve_empty: 'none', tor_not_allowed: 'needsYes', warp_not_allowed: 'needsYes', terms_required: 'needsYes', quic_blocked: 'closed',
    warp_no_endpoint: 'silent', warp_unreachable: 'silent', warp_unavailable: 'silent', warp_rejected: 'refused', download_failed: 'silent',
    no_free_proxies: 'none', consent_required: 'consent', auth: 'refused', timeout: 'silent', no_working_node: 'silent', tor_failed: 'silent',
    tor_bootstrap_timeout: 'silent', public_sources_unavailable: 'silent', no_sources: 'silent', check_failed: 'silent', offline: 'silent', no_pair: 'none', no_first_server: 'silent', public_nodes_need_consent: 'consent'};
  // Kept while the question is open: the same question comes before both buttons.
  let hiding = false;
  /** Another address needs a server, and without a key that is a stranger's one, so the consent comes first. */
  function hideAddress() {
    hiding = true;
    if (options().allow_public || enabledKeys().some(item => item.source !== 'public')) return findWay(options().allow_public);
    return askStrangers();
  }
  /** The last search has failed without the servers of strangers, because the person did not want them. */
  /** Ways of the last search that wait for a yes of the person: Tor and WARP. */
  const untried = () => list(auto().steps).filter(row => ['tor_not_allowed', 'warp_not_allowed'].includes(row.code)).map(row => row.way);
  /** Whoever has agreed to free servers in an older version was never asked about these two. */
  const moreWays = () => Boolean(auto().code) && auto().more === true && untried().length > 0;
  const strangersOff = () => Boolean(auto().code) && !options().allow_public && list(auto().steps).some(row => ['consent_required', 'public_nodes_need_consent'].includes(row.code));
  /** Nothing is asked twice while the answer still helps. A country or a service (`needed`) takes a server, and so does
      a search that has failed without one: then the question comes again, or the same search would fail for ever. */
  function openAuto(needed = false) {
    hiding = false;
    return auto().asked && (options().allow_public || !needed && !strangersOff()) && !moreWays() ? findWay(options().allow_public) : askStrangers(moreWays() && options().allow_public, moreWays());
  }
  /** One search or start of this page. `ended` lets a new choice wait for the old one. */
  function begin() {
    const mine = {stopped: false, replaced: false, job: null};
    mine.ended = new Promise(resolve => {
      mine.end = () => { flow = null; resolve(); render(); };
    });
    return flow = mine;
  }
  const halt = async mine => {
    mine.stopped = true;
    if (mine.job && waiters.has(mine.job)) await act('cancel', {job: mine.job});
  };
  /** What the person has just chosen counts from now on. A search with the old choice ends first. */
  async function startAnew(run) {
    if (flow) {
      const old = flow;
      old.replaced = true;
      await halt(old).catch(() => {});
      await old.ended;
    } else if (auto().running && session().phase !== 'connected') await act('stop').catch(() => {});
    await refresh();
    return run();
  }
  let onlyMore = false, withWarp = false;
  /** One question about everything that belongs to others. `more`: free servers are allowed already, only the rest is asked. */
  function askStrangers(more = false, warp = false) {
    if (guard?.level() === 'sealed' && options().use_warp !== true) return goTo('warp', false, true);
    if (panel.open) goTo('', false, true);
    onlyMore = more === true;
    withWarp = warp === true;                // It has terms of its own, so it is not part of the first question.
    el('find-private').hidden = onlyMore || hiding && !enabledKeys().some(item => item.source !== 'public');
    el('find-risk').hidden = onlyMore;
    el('find-warp').checked = options().use_warp === true;
    show('gift', 'gift', true);
    consent.hidden = false;
    consent.showModal();
    render();
    el('find-hint').focus({preventScroll: true});
  }
  /** `answer` holds what the question about Tor and WARP has brought. Without it the saved answers count. */
  async function findWay(strangers, answer = {}) {
    if (flow || mustDirty && !await saveMust()) return;
    consent.hidden = true;
    consent.close();
    notice('main');
    const mine = begin();
    render();
    showState();
    try {
      const country = nextCountry;
      nextCountry = null;
      await task('auto.start', {allow_public: strangers, ...(hiding && {hide_address: true}), ...(country !== null && {country}), ...answer});
      if (mine.stopped && country === null) await act('stop');
    } catch (error) {
      if (error.code !== 'cancelled' && !view?.core?.installed) el('core-file').hidden = false;
      if (mine.replaced) return;
      // The connection from before is still on: that is the first thing to know.
      const tried = auto().country?.country;
      if ((error.code === 'nothing_worked' || tried && error.code === 'sites_not_open') && session().phase === 'connected') {
        notice('main', {key: tried && tried !== wantedCountry() ? 'countries.stayed' : 'countries.noOther', values: () => tried ? {country: countryName(tried)} : {}, tone: 'bad',
          buttons: [...(auto().country?.more ? [['countries.searchMore', () => { nextCountry = tried; return findWay(true); }]] : []), ['home.changeCountry', () => openSection('countries')]]});
        el('main-message').scrollIntoView({block: 'center', behavior: 'instant'});     // On a small window it is below the edge.
      } else report('main', error);
    } finally { mine.end(); }
  }
  /** The way to the other end, in the words of its buttons. */
  function renderInvite() {
    write(el('invite-hint'), label('invite.hint', {ways: label('home.ways'), experts: label('ways.g.more'), share: label('ways.w.help')}));
  }
  /** What a step does that tests no servers: Tor is downloaded and then connects, WARP looks for an address. */
  const stageText = ({stage, done, total}) => stage === 'download' ? label('auto.t.download', {done: size(done || 0), total: size(total)}) :
    stage === 'connect' ? label('auto.t.connect', {percent: Math.min(100, done || 0)}) : label(stage === 'search' ? 'auto.t.search' : 'auto.t.prepare');
  function renderAuto() {
    const {steps, running: looking} = auto(), rows = list(steps), first = findsWay() && !running() && !flow && !looking;
    // The question also stays while a connection without another address is on.
    if (!first && !(hiding && session().phase === 'connected' && !flow && !looking)) el('find').hidden = true;
    if (consent.hidden && consent.open) consent.close();
    write(el('find-hint'), label(onlyMore ? 'more.ask' : hiding ? 'auto.hide' : 'free.ask'));
    write(el('find-yes'), label(onlyMore ? 'more.yes' : 'free.yes'));
    write(el('find-risk'), label({two: 'shield.askText', sealed: 'seal.askText'}[guard?.level()] || 'free.askText'));
    const torSize = tools().tor?.download_bytes;
    write(el('find-tor'), torSize ? label('more.tor', {size: size(torSize)}) : label('more.torHere'));
    // WARP shows the sites another address, but Cloudflare knows the real one. It is no way to hide.
    el('find-warp').closest('label').hidden = el('find-more').querySelector('a').hidden = hiding || !withWarp;
    el('find-guard').hidden = !(Boolean(view?.shield) && !onlyMore && !hiding);
    write(el('hide-address'), label(addressOpen() ? 'home.findServer' : 'auto.hide'));
    el('hide-address').hidden = !(session().phase === 'connected' && addressHidden() === false && !flow && !looking && el('find').hidden);
    // One thing at a time: the question, or the result of the last search with its next step, or the first choice.
    el('better').hidden = homeReady || !first || !el('find').hidden || Boolean(auto().code);
    el('connect').hidden = !homeReady && !el('find').hidden && !running();
    // Choice cards trigger search immediately; no third submit button.
    // What was tried stays in sight only until something works.
    const show = rows.length && (looking || Boolean(auto().code) && session().phase !== 'connected');
    el('find-steps').hidden = !show;
    const signature = lang + JSON.stringify(rows);
    if (!show || el('find-steps').dataset.signature === signature) return;
    el('find-steps').dataset.signature = signature;
    const items = rows.map(({way, state, code, stage, done, total}) => {
      const reason = ['failed', 'skipped'].includes(state) && autoReasons[code];
      const status = {chosen: 'done', trying: 'active', failed: 'failed', skipped: 'skipped'}[state] || 'waiting';
      const progress = state === 'trying' && total > 0 ? Math.min(done || 0, total) : null;
      return {
        id: way, status, label: way === 'sealed' ? label('seal.autoWay') : label('auto.w.' + (autoWays[way] || 'other')),
        prefix: progress !== null && !stage ? label('auto.s.trying') + ' ' : '',
        statusText: state === 'trying' && stage ? stageText({stage, done, total}) : progress !== null ? label('progress', {done: progress, total}) :
          label(reason ? 'auto.r.' + reason : 'auto.s.' + (status === 'waiting' ? 'waiting' : state)),
        progress: progress !== null ? progress / total : null
      };
    });
    const order = JSON.stringify(items.map(item => item.id));
    if (stepList && stepOrder === order) items.forEach(item => stepList.update(item.id, item));
    else {
      stepList?.destroy();
      stepList = createSearchSteps(el('find-steps'), items);
      stepOrder = order;
    }
  }
  async function mainButton(by = pressed()) {
    if (!view || failed) return refresh();
    // First of all: a start after "Check and connect" holds the lock of that form during its whole download.
    if (flow) return halt(flow).catch(error => report('main', error));
    // To disconnect is never kept waiting. Everything else begins when the work before it has ended.
    if (working.has('main') && !running()) {
      if (again('main', by)) return;
      const {before, leave} = stand('main', by);
      notice('main', {key: 'home.moment'});
      await before;
      leave();
      return mainButton(by);
    }
    if (auto().running && session().phase !== 'connected') {
      // The page was opened in the middle, or the application looks for another way by itself.
      stopping = true;
      await act('stop').catch(error => report('main', error));
      return;
    }
    if (!running()) {
      if (appsMissing()) return;
      return findsWay() && (homeReady || !el('text').value.trim()) ? openAuto() : connect({}, true);
    }
    notice('main');
    if (paused()) return void await act('pause.resume').catch(error => report('main', error));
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
  function showState() {
    if (homeReady) {
      if (sheet || inWays) goTo('', false, true);
      el('connect').focus({preventScroll: true});
    }
    el('hero').scrollIntoView({block: 'nearest', behavior: 'instant'});
  }
  async function useKey(id) {
    await act('select', {id});
    if (running()) return true;
    if (await connect({strategy: 'manual'})) showState();
    return false;
  }

  function renderHero() {
    const {phase: raw, current, ...live} = session();
    // The server answers, and the system has not taken over our settings yet. That is neither a success nor a refusal.
    const settling = raw === 'connected' && live.system_proxy_wanted === true && live.system_proxy !== true;
    const phase = failed ? 'error' : !view ? 'loading' : settling ? 'checking' : phases.has(raw) ? raw : running() ? 'checking' : 'stopped';
    // Without a key and without a chosen way there is nothing to connect: the form is the next step.
    el('hero').hidden = Boolean(view) && !('auto' in view) && !nodes().length && !running() && !flow && !withoutServer();
    const usable = enabledKeys().length, bare = bypassing(), some = limited(), address = live.port ? '127.0.0.1:' + live.port : '';
    const saved = options(), sites = siteNames(bare || withoutServer() ? (running() ? listedSites() : bareSites()) : listedSites()), on = phase === 'connected', name = quoted(routeName(current));
    const lost = ['reconnecting', 'blocked'].includes(phase) && !current;
    // `system_proxy` is null while the system still decides, and false once our settings are gone.
    // The service knows what a site in the browser meets right now: our connection, a direct way or nothing.
    const now = live.sites || (live.system_proxy === true ? on ? 'connection' : 'closed' : live.system_proxy === false ? 'direct' : '');
    const appsOnly = on && now === 'direct' && address, direct = now === 'direct' && saved.system_proxy;
    const loading = !packedCore() && (auto().running && !view.core?.installed || flow && jobs().some(job => job.action === 'core.install' && job.state === 'running'));
    const looking = auto().running && !on;
    const title = loading ? 'download' : looking ? 'auto' : on ? bare ? 'bypass' : some ? 'limited' : appsOnly ? 'apps' : 'connected' : phase === 'blocked' && direct ? 'reconnecting' : phase;
    el('hero').dataset.phase = title === 'reconnecting' ? title : looking ? 'checking' : phase;
    write(el('state'), label(title === 'apps' && saved.system_proxy ? 'home.past' : 'phase.' + title));
    const offline = list(view?.events).findLast(event => ['offline', 'online', 'no_node', 'connected', 'switched'].includes(event.code))?.code === 'offline';
    const nowText = now === 'closed' ? label('now.closed') : direct ? label('now.direct') : now === 'direct' && address ? label('now.apps', {address}) : '';
    // Servers that answered and refused the key are not silent, and the network is fine.
    const silent = label(live.code === 'auth' ? 'err.auth' : usable > 1 ? 'note.reconnecting' : 'note.lost');
    const route = !current ? '' : some ? label('note.limited', {name, sites}) :
      live.mode === 'except' && (live.direct_domains || saved.direct_domains).length ? label('note.except', {name, sites: siteNames(live.direct_domains || saved.direct_domains)}) : label('note.server', {name});
    const stranger = live.way === 'public' || (current?.source || nodes().find(item => item.id === current?.id)?.source) === 'public';
    const notes = {
      loading: [], error: [label('note.unknown')], paused: [label('pause.note', pauseEnd())], starting: [label(usable ? 'note.wait' : 'note.waitBare')], checking: [label(usable ? 'note.wait' : 'note.waitBare')],
      reconnecting: offline ? [label('note.offline')] : [silent, nowText],
      blocked: [label(['address_unknown', 'address_visible', 'server_forged'].includes(live.code) ? errorKeys.get(live.code) : direct ? 'note.lost' : 'note.blocked'), direct && nowText],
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
    if (on && addressHidden() === false && (!bare || nothingClosed)) notes.connected.push(label('auto.ownAddress'));
    const point = {zh: '。', ja: '。', hi: '। ', bn: '। ', ur: '۔ ', my: '။ '}[lang] || '. ';
    const fullNote = [...notes[phase], refused, appsOnly && label('note.appsOnly', {address})].filter(Boolean)
      .map(text => text.replace(/[.。।۔။]$/, '')).join(point) + (notes[phase].filter(Boolean).length > 1 || refused ? point.trim() : '');
    if (!homeReady) write(el('note'), fullNote);
    // The same small sign everywhere: whose server this is. A way without a server has none.
    const kind = !on ? '' : session().way === 'sealed' || view?.shield?.now === 'sealed' ? 'sealed' : ['chain', 'double'].includes(session().way) || view?.shield?.now === 'two' ? 'double' : stranger ? 'free' : session().way === 'key' ? 'own' : '';
    el('public-mark').hidden = !kind;
    if (kind) {
      // Amber says that a stranger is part of it, also of a pair.
      const pair = (kind === 'double' && view?.shield?.now === 'two') || (kind === 'sealed' && view?.shield?.now === 'sealed') ? view.shield.pair : null;
      const ownOnly = kind === 'sealed' ? Boolean(pair?.entry?.own) : Boolean(pair && pair.entry?.own && pair.exit?.own);
      el('public-mark').className = 'badge ' + (pair && !ownOnly ? kindTone.free : kind === 'sealed' ? kindTone.own : kindTone[kind]);
      write(el('public-mark'), label(kind === 'sealed' ? 'seal.kind' : 'kind.' + kind));
      el('public-mark').title = kind === 'free' ? label('note.public') : '';       // No passwords here: said again on pointing.
    }
    const button = el('connect'), download = downloadSize();
    const busy = Boolean(flow) || Boolean(looking);
    const says = busy ? t('common.cancel') : failed ? label('why.again') : phase === 'paused' ? label('pause.now') : running() ? label('disconnect') : withSize('connect')();
    if (!homeReady) write(el('connect-word'), says);
    if (!homeReady) {
      button.classList.toggle('primary', !running() && !busy);
      button.classList.toggle('light', running() || busy);
    } else {
      button.title = says;
      button.setAttribute('aria-label', says);
    }
    button.setAttribute('aria-busy', String(busy));
    button.disabled = !running() && !busy && appsMissing();
    el('core-note').hidden = !download || busy || el('hero').hidden || !el('find').hidden;
    write(el('core-note'), download ? label('coreNote', {size: download}) : '');
    el('whole').hidden = !appsOnly;
    // One button for the one thing that keeps the keys from being used.
    el('all-sites').hidden = !some || Boolean(flow);
    el('lost-add').hidden = el('lost-why').hidden = !lost || offline;
    const low = fewProxies();
    el('more-proxies').hidden = !low;

    el('facts').hidden = !running();
    const identity = running() ? (current?.identity || view?.guard?.server_quality || '') : '';
    const wayText = ['checked', 'unverified', 'plain'].includes(identity) ? label('seal.way.' + identity) : '';
    write(el('connection-way'), wayText);
    el('connection-way').hidden = !wayText;
    if (running()) {
      const row = nodes().find(item => item.id === current?.id);
      write(el('traffic'), label('traffic', {down: size(live.down), up: size(live.up),
        time: live.since ? span(Date.now() / 1000 - live.since) : span(0)}));
      facts(el('facts-list'), [['address', address], ['server', row && row.server + ':' + row.port],
        ['kind', row?.kind], ['transport', row?.transport], ['security', protection(row)], ['sni', row?.sni],
        ['version', view.core?.version]]);
      if (wayText) {
        const dd = node('dd', '', wayText);
        dd.dir = 'auto';
        el('facts-list').append(node('dt', '', label('seal.way.label')), dd);
      }
    }
    // The page of the project without a version shows another program, so the link leads to the source of this very one.
    if (/^[\w.-]+$/.test(view?.core?.version || '')) el('core-source').href = 'https://github.com/MetaCubeX/mihomo/tree/' + view.core.version;
    el('recover').hidden = view?.recovery !== true && view?.dns_recovery !== true;
    if (view?.core?.installed) el('core-file').hidden = true;
    // Only this very file fits, so a friend must see the whole name and where it lies.
    const {archive, platform, version} = view?.core || {}, exact = /^[\w.-]+$/.test(version || '') && /^[\w-]+$/.test(platform || '');
    write(el('core-file-name'), /^[\w.-]+$/.test(archive || '') ? archive : exact ? `mihomo-${platform}-${version}${platform.startsWith('windows') ? '.zip' : '.gz'}` : '');
    el('core-file-where').hidden = !exact;
    if (exact) el('core-file-link').href = 'https://github.com/MetaCubeX/mihomo/releases/tag/' + version;
    renderAuto();
    renderInvite();
    // On the first screen a button opens the form, so its closed line would only repeat that button.
    el('more-keys').hidden = el('hero').hidden || !el('better').hidden && !el('more-keys').open;
    write(el('more-keys-summary'), label(nodes().length ? 'addMore' : 'addKey'));
    el('no-key').hidden = nodes().length > 0 || !el('hero').hidden;
    el('have-file').hidden = homeReady;
    const useAddAndConnect = !running() && (homeReady || Boolean(view?.core?.installed));
    el('add-only').hidden = !useAddAndConnect;
    const go = label(homeReady ? 'own.check' : 'addAndConnect');
    write(el('add-run'), useAddAndConnect ? (downloadSize() ? go + ' · ' + label('plusDownload', {size: downloadSize()}) : go) : label('add'));
    if (homeReady) {
      if (page.hasAttribute('data-ob-disabled')) {
        if (sheet || inWays) goTo('', false, true);
        el('main').append(el('main-message'));
      } else placeMainMessage();
      el('more-keys').hidden = false;
      updateHome(phase, title, busy, on, stranger, current, nowText, fullNote);
    }
    placeForm();
  }

  // ---- Jobs in progress. Drawn from the state, so a reload keeps them ----------

  const jobKeys = {'core.install': 'install', 'auto.start': 'install', subscribe: 'subscribe', refresh: 'subscribe', test: 'test', diagnose: 'why',
    'whitelist.check': 'why', 'desync.find': 'desync', 'public.collect': 'public', 'warp.register': 'wait', 'warp.reregister': 'wait', 'cdn.scan': 'scan', 'tor.install': 'tor',
    'strong.install': 'server', 'strong.preview': 'server', 'stealth.find': 'test',
    'server.install': 'server', 'server.remove': 'server', 'server.status': 'server', 'server.preview': 'server', 'server.host_key': 'server', 'entry.act': 'wait', 'entry.answer_task': 'wait', 'handoff.download': 'download',
    'proxies.find': 'wait', 'proxies.use': 'test', 'proxies.detect': 'test', 'proxies.check': 'test', 'share.find': 'test', 'servers.first': 'test', 'address.change': 'wait', 'modem.change': 'wait', 'cloud.rotate': 'wait', 'cloud.recover': 'wait'};
  // Place home exit inside the page before wiring [data-ob-job] slots.
  el('help').before(el('homeexit'));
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
      const amount = ['core.install', 'auto.start', 'tor.install'].includes(job.action) ? size : String;
      write(text, label('job.' + (jobKeys[job.action] || 'wait')) +
        (total ? ' ' + label('progress', {done: amount(done), total: amount(total)}) : ''));
      if (total) { bar.max = total; bar.value = Math.min(done, total); } else bar.removeAttribute('value');
      bar.setAttribute('aria-label', label('job.' + (jobKeys[job.action] || 'wait')));
      stop.dataset.job = job.id;
      write(stop, t('common.cancel'));
      stop.hidden = Boolean(flow) && job.action === 'core.install' || job.action === 'auto.start';
    }
  }

  // ---- Countries --------------------------------------------------------------

  const COUNTRY_ORDERS = ['speed', 'name', 'many', 'region'];
  const REGION_LIST = ['europe', 'asia', 'america', 'oceania', 'africa'];
  const REGION_SETS = {
    europe: new Set('AD AL AT AX BA BE BG BY CH CY CZ DE DK EE ES FI FO FR GB GG GI GR HR HU IE IM IS IT JE LI LT LU LV MC MD ME MK MT NL NO PL PT RO RS RU SE SI SK SM UA VA XK'.split(' ')),
    asia: new Set('AE AF AM AZ BD BH BN BT CN GE HK ID IL IN IQ IR JO JP KG KH KP KR KW KZ LA LB LK MM MN MO MV MY NP OM PH PK PS QA SA SG SY TH TJ TL TM TR TW UZ VN YE'.split(' ')),
    america: new Set('AG AI AR AW BB BL BM BO BR BS BZ CA CL CO CR CU CW DM DO EC FK GD GF GL GP GT GY HN HT JM KN KY LC MF MQ MS MX NI PA PE PM PR PY SR SV SX TC TT US UY VC VE VG VI'.split(' ')),
    oceania: new Set('AS AU CK FJ FM GU KI MH MP NC NF NR NU NZ PF PG PW SB TK TO TV VU WF WS'.split(' ')),
  };
  const regionOf = code => REGION_LIST.find(name => REGION_SETS[name]?.has(code)) || 'africa';
  let places = null, servers = null, readingLists = false, countryOrder = 'speed', allHere = false;
  let activeCountry = '', countryServers = null, moreJobId = null, moreCountry = '', moreArea = '', morePending = false, moreRun = 0;
  async function readCountryLists(interactive = false) {
    if (readingLists) return;
    readingLists = true;
    renderNowLines();
    renderCountries();
    const run = async (fields = {}) => {
      const reply = await act('countries.read', fields);
      return reply.job ? follow(reply.job) : reply;
    };
    try {
      let reply;
      try {
        reply = await run();
      } catch (error) {
        if (!interactive || error?.code !== 'shows_address') throw error;
        if (!mayShow({})) throw fault('cancelled');
        reply = await run({agree: true});
      }
      places = reply;
      if (COUNTRY_ORDERS.includes(places?.order)) countryOrder = places.order;
    } catch (error) {
      if (interactive && error?.code !== 'cancelled') report('countries', error);
    } finally {
      readingLists = false;
      renderNowLines();
      renderCountries();
      if (sheet === 'country') renderCountrySheet();
    }
  }
  async function loadCountries() {
    await look('countries', async () => {
      places = await task('countries');
      if (COUNTRY_ORDERS.includes(places?.order)) countryOrder = places.order;
    });
    renderCountries();
    if (sheet === 'country') renderCountrySheet();
    loadServers();
    // The numbers come from the public lists. They are read again only when the last reading is old.
    if (!places?.due || readingLists) return;
    await readCountryLists(false);
  }
  /** The servers of the country that is on now or chosen, with what was measured. */
  async function loadServers() {
    const country = wantedCountry() || (session().phase === 'connected' ? countryOf(session().current) : '');
    servers = country ? await task('countries.servers', {country}).catch(() => null) : null;
    renderCountries();
  }
  async function loadCountryServers(code = activeCountry) {
    if (!code) return;
    countryServers = await task('countries.servers', {country: code}).catch(() => null);
    if (sheet === 'country' && activeCountry === code) renderCountrySheet();
  }
  function openCountry(code) {
    activeCountry = code;
    countryServers = servers?.country === code ? servers : null;
    notice('country');
    goTo('country');
    loadCountryServers(code);
  }
  const NON_COUNTRY_CODES = new Set(['XX', 'T1', 'AP', 'EU', 'UN', 'ZZ']);
  const validProxyCountry = code => {
    const clean = String(code || '').trim().toUpperCase();
    return /^[A-Z]{2}$/.test(clean) && !NON_COUNTRY_CODES.has(clean) ? clean : '';
  };
  function openCountryProxies(code) {
    if (typeof window.openProxiesForCountry === 'function') window.openProxiesForCountry(code);
  }
  function checkedAgo(at) {
    if (!Number.isFinite(at) || at <= 0) return '';
    const minutes = Math.max(0, Math.floor((Date.now() / 1000 - at) / 60));
    if (minutes < 1) return label('places.checkedNow');
    if (minutes < 60) return label('places.agoMin', {count: amount(minutes)});
    if (minutes < 48 * 60) return label('places.agoHour', {count: amount(Math.floor(minutes / 60))});
    return label('places.agoDay', {count: amount(Math.floor(minutes / 1440))});
  }
  function formatReadTime(at) {
    if (!Number.isFinite(at) || at <= 0) return '';
    const date = new Date(at * 1000), now = new Date();
    const sameDay = date.toDateString() === now.toDateString();
    return new Intl.DateTimeFormat(lang, sameDay ? {hour: '2-digit', minute: '2-digit'} : {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'}).format(date);
  }
  const englishNames = new Intl.DisplayNames(['en'], {type: 'region'}), plainText = text => text.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase(lang).trim();
  /** By the name on this page, by the English one or by the two letters. */
  const countryFits = (typed, code) => !typed || plainText(countryName(code)).includes(typed) || plainText(englishNames.of(code)).includes(typed) || code.toLowerCase() === typed;
  const amount = number => new Intl.NumberFormat(lang).format(number);
  /** Bars of a signal say the same as the word beside them. */
  function speedBars(ms) {
    const level = !Number.isFinite(ms) ? 0 : ms <= 120 ? 4 : ms <= 200 ? 3 : ms <= 320 ? 2 : 1, svg = elSvg('svg', {viewBox: '0 0 30 22', class: 'ob-bars', 'aria-hidden': 'true'});
    for (let at = 0; at < 4; at++) svg.append(elSvg('rect', {x: at * 8, y: 16 - at * 5, width: 5, height: 6 + at * 5, rx: 1.6, ...(at < level && {class: 'ob-lit'})}));
    return svg;
  }
  const speedWord = ms => !Number.isFinite(ms) ? '' : label(ms <= 120 ? 'speed.w.fast' : ms <= 320 ? 'speed.w.normal' : 'speed.w.slow');
  function placeRow({code, title, small, ms, chosen, run}) {
    const line = node('button', 'ob-line'), flag = node('span', 'ob-flag'), text = node('span', 'ob-line-text');
    line.type = 'button';
    putFlag(flag, code || '');
    flag.classList.toggle('ob-globe', !code);
    text.append(node('b', '', title), node('small', '', small));
    line.append(flag, text, chosen ? node('i', 'ob-check') : speedBars(ms));
    line.setAttribute('aria-pressed', String(Boolean(chosen)));
    line.addEventListener('click', run);
    return line;
  }
  function countryRow(item) {
    const row = placeRow(item);
    if (!item.open && !item.proxies) return row;
    const box = node('div', 'ob-country-row' + (item.open && item.proxies ? ' ob-has-two' : ''));
    box.append(row);
    if (item.proxies) {
      const proxiesBtn = node('button', 'ob-country-proxies');
      proxiesBtn.type = 'button';
      proxiesBtn.dataset.countryProxies = item.code || '';
      const proxiesLabel = label('places.countryProxies', {country: item.title});
      proxiesBtn.title = proxiesLabel;
      proxiesBtn.setAttribute('aria-label', proxiesLabel);
      const layersIcon = elSvg('svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'});
      layersIcon.append(elSvg('path', {d: 'm12 2 10 5-10 5L2 7zM2 12l10 5 10-5M2 17l10 5 10-5'}));
      proxiesBtn.append(layersIcon);
      proxiesBtn.addEventListener('click', item.proxies);
      box.append(proxiesBtn);
    }
    if (item.open) {
      const open = node('button', 'ob-country-open');
      open.type = 'button';
      open.title = label('places.openCountry', {country: item.title});
      open.setAttribute('aria-label', label('places.openCountry', {country: item.title}));
      const icon = elSvg('svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'});
      icon.append(elSvg('path', {d: 'm9 6 6 6-6 6'}));
      open.append(icon);
      open.addEventListener('click', item.open);
      box.append(open);
    }
    return box;
  }
  /** One checked server. The star and ban are buttons beside the row, so none hides another. */
  function serverRow(item, number, countryCode = servers?.country || '') {
    const hasBan = !item.own;
    const box = node('div', 'ob-server' + (hasBan ? ' ob-has-ban' : '')), star = node('button', 'ob-star'), current = session().current?.id === item.id;
    const when = item.ok ? checkedAgo(item.at) : '';
    const speedy = item.ok ? item.checked ? [speedWord(item.latency_ms), speed(item.latency_ms), when].filter(Boolean).join(' · ') : [label('countries.unproven', {speed: speedWord(item.latency_ms)}), speed(item.latency_ms), when].filter(Boolean).join(' · ') : label(item.ok === null ? 'countries.new' : 'countries.silent');
    const detail = nodes().find(row => row.id === item.id);
    const line = placeRow({code: countryCode, title: item.own && item.name ? named(item.name) : label('countries.server', {number}), small: [speedy, serverPlace({...detail, ...item}, {code: countryCode, showCountry: false, showTime: !when})].filter(Boolean).join(' · '), ms: item.ok ? item.latency_ms : NaN, chosen: current,
      run: () => current ? goTo('', false, true) : work(sheet === 'country' ? 'country' : 'countries', async () => {
        if (item.extra) {
          await act('countries.pick', {id: item.id});
          if (running()) goTo('', false, true);
          else if (await connect({strategy: 'manual'})) showState();
        } else if (await useKey(item.id)) goTo('', false, true);
      })});
    star.type = 'button';
    star.title = label('countries.star');
    star.setAttribute('aria-label', label('countries.star') + ': ' + label('countries.server', {number}));
    star.setAttribute('aria-pressed', String(item.star));
    const mark = elSvg('svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'});
    mark.append(elSvg('path', {d: 'm12 3.6 2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z'}));
    star.append(mark);
    star.addEventListener('click', () => work(sheet === 'country' ? 'country' : 'countries', async () => { await act('countries.star', {id: item.id, on: !item.star}); }).then(() => { loadServers(); if (sheet === 'country') loadCountryServers(countryCode); }));
    box.append(line, star);
    if (hasBan) {
      const ban = node('button', 'ob-ban');
      ban.type = 'button';
      ban.title = label('places.ban');
      ban.setAttribute('aria-label', label('places.ban') + ': ' + label('countries.server', {number}));
      const glyph = elSvg('svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'});
      glyph.append(elSvg('circle', {cx: 12, cy: 12, r: 9}), elSvg('path', {d: 'm5.6 5.6 12.8 12.8'}));
      ban.append(glyph);
      ban.addEventListener('click', async () => {
        if (!window.confirm(label('places.banAsk'))) return;
        const area = sheet === 'country' ? 'country' : 'countries';
        await work(area, async () => {
          await act('countries.ban', {id: item.id});
        });
        await loadCountries();
        if (sheet === 'country') await loadCountryServers(countryCode);
      });
      box.append(ban);
    }
    return box;
  }
  async function findMoreHere(code, area = 'country') {
    if (!code || morePending || moreJobId) return;
    const run = ++moreRun;
    morePending = true;
    moreCountry = code;
    moreArea = area;
    notice(area);
    renderNowLines();
    if (area === 'country') renderCountrySheet();
    else renderCountries();
    try {
      const reply = await act('countries.more', {country: code});
      if (reply.job) {
        if (moreRun !== run) {
          act('cancel', {job: reply.job}).catch(() => {});
          return;
        }
        moreJobId = reply.job;
        morePending = false;
        renderNowLines();
        if (area === 'country') renderCountrySheet();
        else renderCountries();
        const done = await follow(reply.job);
        if (moreRun !== run) return;
        const found = Number(done?.found) || 0;
        notice(area, found ? {key: 'places.moreDone', values: {count: amount(found)}, tone: 'good'} : {key: 'places.moreNone'});
      }
    } catch (error) {
      if (moreRun === run && error?.code !== 'cancelled') report(area, error);
    } finally {
      if (moreRun === run) {
        morePending = false;
        moreJobId = null;
        moreCountry = '';
        moreArea = '';
        renderNowLines();
        await loadServers();
        if (sheet === 'country' && activeCountry === code) await loadCountryServers(code);
      }
    }
  }
  function countrySubtitle(item) {
    if (item.working) {
      const count = label('places.counts', {checked: amount(item.working), listed: amount(item.count || item.working)});
      return [speedWord(item.latency_ms), count].filter(Boolean).join(' · ');
    }
    if (item.count) return label('places.listed', {count: amount(item.count)});
    return label('countries.search');
  }
  function renderCountryOrders() {
    const box = el('country-orders');
    const show = Boolean(places && (list(places.countries).length || list(places.usual).length));
    box.hidden = !show;
    if (!show) return;
    box.setAttribute('aria-label', label('places.order.label'));
    const signature = wordsNow() + ':' + countryOrder;
    if (box.dataset.signature === signature) return;
    box.dataset.signature = signature;
    box.replaceChildren(...COUNTRY_ORDERS.map(order => {
      const chip = node('button', 'ob-sort-chip', label('places.order.' + order));
      chip.type = 'button';
      chip.dataset.order = order;
      chip.setAttribute('aria-pressed', String(order === countryOrder));
      chip.addEventListener('click', () => {
        if (countryOrder === order) return;
        countryOrder = order;
        renderCountries();
        act('countries.order', {order}).catch(() => {});
      });
      return chip;
    }));
  }
  function renderCountries() {
    const wanted = wantedCountry(), typed = plainText(el('country-find').value), fits = title => !typed || plainText(title).includes(typed);
    const busy = working.has('main') || Boolean(flow);
    el('country-fastest').setAttribute('aria-pressed', String(!wanted));
    const allowPublic = options().allow_public;
    const totalCountries = list(places?.countries).length;
    const meta = el('countries-meta');
    if (allowPublic && (readingLists || places?.reading)) {
      write(meta, label('places.updating', {count: amount(totalCountries)}));
      meta.hidden = false;
    } else if (allowPublic && Number.isFinite(places?.read_at) && places.read_at > 0) {
      write(meta, label('places.updated', {time: formatReadTime(places.read_at), count: amount(totalCountries)}));
      meta.hidden = false;
    } else {
      write(meta, '');
      meta.hidden = true;
    }
    renderCountryOrders();
    const groups = [], own = ownKeys();
    const block = (key, rows) => { if (rows.length) groups.push(...(key ? [node('h3', '', label(key))] : []), lines(rows)); };
    const lines = rows => {
      const box = node('div', 'ob-lines');
      box.append(...rows.map(countryRow));
      return box;
    };
    // Servers of the person come first and are named as the person knows them.
    block('countries.own', own.filter(item => fits(nameOf(item)) || (countryOf(item) && countryFits(typed, countryOf(item)))).slice(0, 30).map(item => ({code: countryOf(item), title: nameOf(item),
      small: [item.last?.ok ? speedWord(item.last.latency_ms) : label(item.last ? 'countries.silent' : 'countries.new'), serverPlace(item)].join(' · '), ms: item.last?.ok ? item.last.latency_ms : NaN,
      chosen: options().strategy === 'manual' && view.session.selected === item.id, run: () => work('countries', async () => {
        goTo('', false, true);
        try { await useKey(item.id); } catch (error) {
          if (error?.code !== 'shield_on' || !guard) throw error;
          guard.refuse();
        }
      })})));
    if (servers?.servers?.length && !typed) {
      const box = node('div', 'ob-lines'), foot = node('div', 'ob-actions ob-countries-actions'), here = session().phase === 'connected' && countryOf(session().current) === servers.country;
      // The countries are what this panel is for: a long list of servers must not push them out of sight.
      const few = allHere ? servers.servers : servers.servers.filter((item, at) => at < 3 || item.id === session().current?.id);
      box.append(...few.map(item => serverRow(item, servers.servers.indexOf(item) + 1, servers.country)));
      if (few.length < servers.servers.length) foot.append(button(() => label('places.showAll', {count: amount(servers.servers.length)}), () => { allHere = true; renderCountries(); }, 'ob-quiet'));
      const runningMore = jobs().find(item => item.action === 'countries.more' && item.state === 'running');
      const stopMoreId = (moreJobId && moreCountry === servers.country ? moreJobId : null) || runningMore?.id || null;
      if (here && session().current?.source === 'public') foot.append(button('home.tryAnother', otherServer, 'ob-quiet'));
      if (stopMoreId || (morePending && moreCountry === servers.country)) foot.append(button(() => t('common.cancel'), () => { if (stopMoreId) act('cancel', {job: stopMoreId}).catch(() => {}); else { moreRun += 1; morePending = false; moreCountry = ''; moreArea = ''; renderCountries(); renderNowLines(); } }, 'ob-quiet'));
      else if (servers.can_more) foot.append(button('places.more', () => findMoreHere(servers.country, 'countries'), 'ob-quiet'));
      groups.push(node('h3', '', label('countries.servers', {country: countryName(servers.country)})), box, foot);
    }
    const rows = list(places?.countries).map(item => ({...item, code: item.country, title: countryName(item.country)})).filter(item => countryFits(typed, item.country));
    const usualRows = list(places?.usual).filter(code => countryFits(typed, code)).map(code => ({code, country: code, title: countryName(code), count: 0, working: 0, own: 0, latency_ms: null}));
    const toRow = item => ({code: item.code, title: item.title, ms: item.working ? item.latency_ms : NaN, chosen: wanted === item.code,
      small: countrySubtitle(item), run: () => chooseCountry(item.code, item.own > 0), open: item.count || item.working || item.own ? () => openCountry(item.code) : null,
      proxies: validProxyCountry(item.code) ? () => openCountryProxies(item.code) : null});
    const allMerged = [...rows, ...usualRows];
    const lately = typed ? [] : list(view?.recent).map(code => allMerged.find(item => item.code === code) || {code, country: code, title: countryName(code), count: 0, working: 0, own: 0, latency_ms: null});
    if (lately.length) {
      block('recent.title', lately.map(toRow));
      groups.push(button('recent.clear', () => work('countries', () => act('countries.forget')), 'ob-link'));
    }
    if (countryOrder === 'name') {
      allMerged.sort((a, b) => a.title.localeCompare(b.title, lang));
      block(own.length ? 'countries.all' : '', allMerged.map(toRow));
    } else if (countryOrder === 'many') {
      allMerged.sort((a, b) => (b.count || 0) - (a.count || 0) || (b.working || 0) - (a.working || 0) || a.title.localeCompare(b.title, lang));
      block(own.length ? 'countries.all' : '', allMerged.map(toRow));
    } else if (countryOrder === 'region') {
      for (const region of REGION_LIST) {
        const part = allMerged.filter(item => regionOf(item.code) === region)
          .sort((a, b) => (Boolean(b.working) - Boolean(a.working)) || ((a.latency_ms ?? 1e9) - (b.latency_ms ?? 1e9)) || a.title.localeCompare(b.title, lang));
        block('places.region.' + region, part.map(toRow));
      }
    } else {
      // An own server that nobody has looked at yet does not make its country a checked one.
      const checked = rows.filter(item => item.working).sort((a, b) => (a.latency_ms ?? 1e9) - (b.latency_ms ?? 1e9) || (b.working || 0) - (a.working || 0) || a.title.localeCompare(b.title, lang));
      const others = [...rows.filter(item => !item.working), ...usualRows].sort((a, b) => a.title.localeCompare(b.title, lang));
      block('countries.checked', checked.map(toRow));
      block(checked.length || own.length ? 'countries.more' : 'countries.all', others.map(toRow));
    }
    if (places && !allMerged.length && !groups.length) {
      const real = typed && COUNTRIES_LIST.some(item => countryFits(typed, item.code));
      groups.push(node('p', 'hint', label(real ? 'countries.noneListed' : 'countries.none')));
      if (real) groups.push(button('own.link', openAdd));
      if (typed) groups.push(button('firstrun.clearSearch', () => {
        el('country-find').value = '';
        renderCountries();
        el('country-find').focus({preventScroll: true});
      }, 'button light'));
    }
    const hintBox = el('country-hint'), hintSig = JSON.stringify([wordsNow(), readingLists, Boolean(places), allowPublic, Boolean(places?.read_asks)]);
    if (hintBox.dataset.signature !== hintSig) {
      hintBox.dataset.signature = hintSig;
      if (readingLists) write(hintBox, label('countries.reading'));
      else if (places && !allowPublic) hintBox.replaceChildren(label('countries.ask'), ' ', button('firstrun.allowFree', () => {
        goTo('', false, true);
        openAuto(true);
      }, 'ob-link'));
      else if (places?.read_asks) hintBox.replaceChildren(label('countries.hidden'), ' ', button('countries.readNow', () => readCountryLists(true), 'ob-link'));
      else write(hintBox, '');
    }
    if (places?.unnamed && !typed) groups.push(node('p', 'hint ob-nameless', label('countries.nameless', {count: amount(places.unnamed)})));
    const bannedCount = Number(places?.banned) || 0;
    const footChildren = [];
    if (bannedCount > 0) {
      footChildren.push(button(() => label('places.pardon', {count: amount(bannedCount)}), () => work('countries', async () => {
        await act('countries.pardon');
        notice('countries', {key: 'places.pardoned', tone: 'good'});
        await loadCountries();
      }), 'ob-quiet'));
    }
    const howBtn = button('places.how.title', () => goTo('how'), 'ob-quiet');
    footChildren.push(howBtn);
    const footSig = JSON.stringify([wordsNow(), bannedCount]);
    if (el('countries-foot').dataset.signature !== footSig) {
      el('countries-foot').dataset.signature = footSig;
      el('countries-foot').replaceChildren(...footChildren);
    }
    const signature = JSON.stringify([wordsNow(), view?.recent, typed, wanted, busy, countryOrder, allHere, places, servers, own.map(item => [item.id, item.last, item.name]), view?.session?.selected, session().current?.id, session().phase, options().strategy, moreJobId, morePending, jobs().some(item => item.action === 'countries.more' && item.state === 'running')]);
    if (el('country-lists').dataset.signature === signature) return;
    el('country-lists').dataset.signature = signature;
    el('country-lists').replaceChildren(...groups);
  }
  function renderCountrySheet() {
    if (!activeCountry) return;
    const name = countryName(activeCountry);
    write(el('country-sheet-title'), name);
    if (sheet === 'country') write(el('panel-title'), name);
    const summary = list(places?.countries).find(item => item.country === activeCountry);
    const data = countryServers?.country === activeCountry ? countryServers : null;
    // The page is asked for again every two seconds. It is built anew only when something in it has changed, or the button under a finger would go.
    const now = [wordsNow(), activeCountry, summary, data, session().phase, session().current, moreJobId, moreCountry, morePending, [...working],
      jobs().find(item => item.action === 'countries.more' && item.state === 'running')?.id, Math.floor(Date.now() / 60000)];
    const signature = JSON.stringify(now), place = el('country-servers');
    if (place.dataset.signature === signature) return;
    place.dataset.signature = signature;
    const head = el('country-head'), flag = node('span', 'ob-flag'), text = node('div', 'ob-country-head-text');
    putFlag(flag, activeCountry);
    const sub = summary ? countrySubtitle(summary) : data?.known ? label('places.listed', {count: amount(data.known)}) : label('countries.search');
    text.append(node('b', '', name), node('small', '', sub));
    head.replaceChildren(flag, text);
    const actions = [];
    const here = session().phase === 'connected' && countryOf(session().current) === activeCountry;
    if (here && session().current?.source === 'public') actions.push(button('home.tryAnother', otherServer, 'ob-quiet'));
    else if (!here) actions.push(button(() => label('places.connectCountry', {country: name}), () => chooseCountry(activeCountry, Boolean(summary?.own > 0)), 'ob-go'));
    const runningMore = jobs().find(item => item.action === 'countries.more' && item.state === 'running');
    const stopMoreId = (moreJobId && moreCountry === activeCountry ? moreJobId : null) || runningMore?.id || null;
    if (stopMoreId || (morePending && moreCountry === activeCountry)) actions.push(button(() => t('common.cancel'), () => { if (stopMoreId) act('cancel', {job: stopMoreId}).catch(() => {}); else { moreRun += 1; morePending = false; moreCountry = ''; moreArea = ''; renderCountrySheet(); renderNowLines(); } }, 'ob-quiet'));
    else if (data?.can_more) actions.push(button('places.more', () => findMoreHere(activeCountry, 'country'), 'ob-quiet'));
    if (validProxyCountry(activeCountry)) {
      const proxiesBtn = button('places.proxiesOfCountry', () => openCountryProxies(activeCountry), 'ob-quiet');
      proxiesBtn.dataset.countryProxies = activeCountry;
      actions.push(proxiesBtn);
    }
    el('country-actions').replaceChildren(...actions);
    const listBox = el('country-servers'), rows = list(data?.servers);
    if (rows.length) {
      const box = node('div', 'ob-lines');
      box.append(...rows.map((item, at) => serverRow(item, at + 1, activeCountry)));
      listBox.replaceChildren(node('h3', '', label('places.found', {count: amount(rows.length)})), box);
    } else if (data) {
      listBox.replaceChildren(node('p', 'hint', label('places.noServersYet')));
    } else {
      listBox.replaceChildren();
    }
  }
  function renderHow() {
    const box = el('how-body');
    if (box.dataset.signature === lang) return;
    box.dataset.signature = lang;
    const parts = ['from', 'grow', 'check', 'numbers', 'empty'].map(part => {
      const sec = node('section', 'ob-how-part');
      sec.append(node('h3', '', label('places.how.' + part)), node('p', '', label('places.how.' + part + 'Text')));
      return sec;
    });
    const safeBtn = node('button', 'ob-quiet', label('safe.title'));
    safeBtn.type = 'button';
    safeBtn.dataset.obOpen = 'safe';
    box.replaceChildren(...parts, safeBtn);
  }
  /** The choice is the connection as well: nobody opens this page to press another button afterwards. */
  async function chooseCountry(code, own) {
    if (options().chain.length && !window.confirm(label('chain.turnOff'))) return;
    let saved = false;
    // A connection that works stays as it is until a server there is proven, so its choice is not changed before that.
    const stays = !own && findsWay() && session().phase === 'connected' && !bypassing();
    await work('countries', async () => {
      await act('save_options', {...options(), ...(!stays && {country: code}), strategy: 'auto', chain: []});
      // The fastest one is not the server that was picked by hand before.
      if (!code && !stays && session().selected) await act('select', {id: 'auto'});
      saved = true;
    });
    if (!saved) return;
    goTo('', false, true);
    nextCountry = stays ? code : null;
    return startAnew(() => own || !findsWay() && !code ? connect({}, true) : openAuto(Boolean(code)));
  }
  let nextCountry = null;             // Chosen while connected, and not yet proven.
  /** Another checked server of the same country at once. When there is none, a search for one begins. */
  async function otherServer() {
    if (guard?.paired()) return guard.another();
    let more = false;
    if (sheet) goTo('', false, true);
    await work('main', async () => {
      try {
        await task('countries.other');
        notice('main', {key: 'countries.changed', tone: 'good'});
      } catch (error) {
        if (error.code !== 'no_other_server') throw error;
        more = true;
      }
    });
    if (more) await findWay(true);
  }
  /** Countries where a server works now, for a person who has just heard that another one has none. */
  let worksFor = '';
  async function offerCountries(wanted) {
    if (worksFor === wanted) return;
    worksFor = wanted;
    places = await task('countries').catch(() => places);
    render();
  }

  // ---- AI services ------------------------------------------------------------

  let aiServices = null, aiChosen = new Set(['chatgpt', 'claude', 'gemini']), aiResult = null;
  const aiCodes = {site_country: 'country', site_refused: 'refused', site_captcha: 'human', site_rate_limited: 'wait', site_error: 'down', site_unreachable: 'silent', throttled: 'stalls',
    tls_intercepted: 'intercepted', block_page: 'silent', site_unclear: 'unclear'};
  async function loadAi() {
    if ((aiServices && aiServices.opens) || turns.has('ai')) return;
    const first = !aiServices;
    await look('ai', async () => { aiServices = await act('ai.services'); });
    // What is needed already stays chosen.
    if (first) {
      const now = list(aiServices?.services).filter(item => mustOpen().includes(item.site)).map(item => item.id);
      if (now.length) aiChosen = new Set(now);
    }
    renderAi();
  }
  function renderAi() {
    const rows = list(aiServices?.services);
    const opensData = aiServices?.opens && typeof aiServices.opens === 'object' ? aiServices.opens : null;
    const opensServices = opensData?.services && typeof opensData.services === 'object' ? opensData.services : {};
    const country = wantedCountry();
    const avoid = list(options().avoid_countries).map(code => String(code || '').toUpperCase()).filter(Boolean);
    const signature = JSON.stringify([wordsNow(), rows.length, [...aiChosen], aiResult, opensData?.checked_at || '', country, avoid]);
    write(el('ai-size'), downloadSize() ? label('plusDownload', {size: downloadSize()}) : '');
    write(el('ai-check'), label(session().phase === 'connected' ? 'ai.checkThrough' : 'ai.check'));
    el('ai-run').disabled = !aiChosen.size || working.has('ai');
    el('ai-check').disabled = !aiChosen.size || working.has('ai');
    if (el('ai-list').dataset.signature === signature) return;
    el('ai-list').dataset.signature = signature;
    el('ai-list').replaceChildren(...rows.map(item => {
      const opensInfo = opensServices[item.id];
      const refusedHere = Boolean(country && opensInfo && list(opensInfo.refused).includes(country));
      const pick = node('button', 'ob-pick' + (opensInfo ? ' ob-pick-has-opens' : '') + (refusedHere ? ' ob-pick-refused' : ''));
      pick.type = 'button';
      pick.dataset.serviceId = item.id;
      pick.setAttribute('aria-pressed', String(aiChosen.has(item.id)));
      if (typeof pwbServiceSign === 'object') pick.append(pwbServiceSign.node(item.id, item.name, 'sm'));
      if (opensInfo) {
        const text = node('span', 'ob-pick-text');
        text.append(
          node('span', 'ob-pick-label', item.name),
          node('small', 'ob-pick-opens', label('ai.opensIn', {opened: amount(opensInfo.opened), total: amount(opensInfo.total)})),
        );
        pick.append(text);
      } else {
        pick.append(node('span', 'ob-pick-label', item.name));
      }
      pick.addEventListener('click', () => {
        if (!aiChosen.delete(item.id)) aiChosen.add(item.id);
        aiResult = null;
        renderAi();
        [...el('ai-list').children].find(other => other.dataset.serviceId === item.id)?.focus({preventScroll: true});
      });
      return pick;
    }));
    const countryBox = el('ai-country');
    if (countryBox) {
      const chosenIds = [...aiChosen];
      const knownIds = chosenIds.filter(id => opensServices[id]);
      const refusedAny = Boolean(country && opensData && knownIds.some(id => list(opensServices[id].refused).includes(country)));
      if (!refusedAny) {
        countryBox.hidden = true;
        countryBox.replaceChildren();
      } else {
        const avoidSet = new Set(avoid);
        const suggested = list(opensServices[knownIds[0]]?.good)
          .filter(code => code !== country && !avoidSet.has(code) && knownIds.every(id => list(opensServices[id].good).includes(code)))
          .slice(0, 2);
        const parts = [node('p', 'ob-ai-country-text', suggested.length
          ? label('ai.notInCountryTry', {countries: suggested.map(countryName).join(', ')})
          : label('ai.notInCountry'))];
        if (suggested.length) {
          const target = suggested[0];
          const switchBtn = node('button', 'button light', label('ai.tryCountry', {country: countryName(target)}));
          switchBtn.type = 'button';
          switchBtn.addEventListener('click', () => {
            work('ai', async () => {
              await act('save_options', {...options(), country: target});
              if (view?.options) view.options.country = target;
            }).then(renderAi);
          });
          parts.push(switchBtn);
        }
        countryBox.replaceChildren(...parts);
        countryBox.hidden = false;
      }
    }
    const notes = list(aiServices?.notes).filter(item => item.id !== 'free' || !ownKeys().length);
    el('ai-notes').replaceChildren(...(aiResult ? notes : []).map(item => node('p', 'hint', label(`ai.note.${item.id}`))));
    const place = aiResult?.country ? countryName(aiResult.country) : '';
    el('ai-result').replaceChildren(...(aiResult ? [node('li', 'ob-title', label(aiResult.through ? 'ai.through' : 'ai.from', {country: place || label('ai.somewhere')})),
      ...list(aiResult.checks).map(({site, ok, code, service}) => {
        const known = rows.find(item => item.id === service || item.site === site), soft = ['human', 'wait', 'down', 'unclear'].includes(aiCodes[code]);
        const line = node('li', 'ob-ai-row ' + (ok ? 'ob-done' : soft ? 'ob-maybe' : 'ob-failed'));
        if (typeof pwbServiceSign === 'object') line.append(pwbServiceSign.node(service || site, known?.name || site, 'sm'));
        line.append(node('span', 'ob-ai-name', known?.name || site), node('span', 'ob-ai-status', label('ai.c.' + (ok ? 'works' : aiCodes[code] || 'silent'))));
        if (code === 'site_country' && /^https:/.test(known?.source || '')) {
          const link = node('a', '', label('ai.source'));
          link.href = known.source;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          line.append(link);
        }
        return line;
      })] : []));
  }
  function connectAi() {
    const wantedSites = [...aiChosen];
    return work('ai', async () => {
      await act('save_options', {...options(), must_open: wantedSites});
      goTo('', false, true);
    }).then(() => startAnew(() => findsWay() ? openAuto(true) : connect({must_open: options().must_open}, true)));
  }

  // ---- Own servers: three questions instead of one empty field ------------------

  function renderOwn() {
    show('own-art', 'server', sheet === 'more-keys');
    write(el('add').querySelector('label'), label('own.paste'));
    write(el('text-hint'), label('own.example', {line: quoted('203.0.113.5:8080:login:password')}));
  }

  // ---- WireGuard .conf file preview and import ----------------------------------

  const WG_CONF_LIMIT = 256 * 1024;
  async function readConfText(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (!bytes.byteLength) throw fault('empty_file');
    if (bytes.byteLength > WG_CONF_LIMIT) throw fault('file_too_large');
    if (bytes.byteLength >= 2 && bytes[0] === 0xff && bytes[1] === 0xfe) {
      return new TextDecoder('utf-16le').decode(bytes);
    }
    if (bytes.byteLength >= 2 && bytes[0] === 0xfe && bytes[1] === 0xff) {
      return new TextDecoder('utf-16be').decode(bytes);
    }
    return new TextDecoder('utf-8').decode(bytes);
  }
  function clearWgConf(discardOnServer = false) {
    wgConfGen += 1;
    const token = wgConfPreview?.confirm || '';
    wgConfPreview = null;
    el('wg-conf-drop').hidden = false;
    el('wg-conf-preview').hidden = true;
    el('wg-conf-servers').replaceChildren();
    el('wg-conf-file').value = '';
    el('wg-conf-drop').classList.remove('ob-wg-drop-over');
    el('wg-conf-preview').classList.remove('ob-wg-drop-over');
    if (discardOnServer && token) act('wireguard.cancel', {confirm: token}).catch(() => {});
  }
  function renderWgConf() {
    const preview = wgConfPreview;
    el('wg-conf-preview').hidden = !preview;
    el('wg-conf-drop').hidden = Boolean(preview);
    if (!preview) {
      el('wg-conf-servers').replaceChildren();
      return;
    }
    const items = list(preview.servers), children = [];
    if (items.length > 1) children.push(node('p', 'hint', label('wgConf.serverCount', {count: items.length})));
    for (const server of items) {
      const card = node('div', 'ob-wg-server');
      const code = typeof server.country === 'string' && /^[A-Z]{2}$/.test(server.country) ? server.country : '';
      const place = code ? countryName(code) : label('wgConf.countryUnknown');
      const countryWrap = node('span', 'ob-wg-country');
      const flag = node('span', 'ob-flag');
      putFlag(flag, code);
      flag.classList.toggle('ob-globe', !code);
      countryWrap.append(flag, node('span', '', place));
      if (server.name && server.name !== server.address) {
        const head = node('div', 'ob-wg-server-head');
        const title = node('strong', '', server.name);
        title.dir = 'auto';
        head.append(title);
        card.append(head);
      }
      const listEl = node('dl', 'ob-facts');
      const addrVal = node('dd');
      const addrText = node('span', 'ob-wg-addr', String(server.address || ''));
      addrText.dir = 'ltr';
      addrVal.append(addrText);
      const countryVal = node('dd');
      countryVal.append(countryWrap);
      const kindVal = node('dd', '', server.amnezia ? 'AmneziaWG' : 'WireGuard');
      listEl.append(
        node('dt', '', label('home.country')), countryVal,
        node('dt', '', label('d.server')), addrVal,
        node('dt', '', label('d.kind')), kindVal
      );
      card.append(listEl);
      if (server.duplicate) card.append(node('p', 'hint', label('wgConf.alreadyAdded')));
      children.push(card);
    }
    const skipped = list(preview.skipped).filter(item => item && item.code !== 'duplicate');
    if (skipped.length) {
      children.push(node('p', 'hint', label('wgConf.err.settings') + ' (' + skipped.length + ')'));
    }
    el('wg-conf-servers').replaceChildren(...children);
    // Under two servers or a sealed way the connection stays as it is, and the new server only joins the list.
    write(el('wg-conf-connect'), confOnlyAdds() ? label('add') : withSize('connect')());
    el('wg-conf-add-only').hidden = confOnlyAdds();
  }
  const shieldWanted = () => [view?.options?.shield, view?.shield?.level].some(level => level && level !== 'one');
  const confOnlyAdds = () => shieldWanted() && running();
  async function inspectWgFile(fileList) {
    notice('wg-conf');
    if (!fileList || !fileList.length) { clearWgConf(true); return report('wg-conf', fault('no_file')); }
    if (fileList.length > 1) { clearWgConf(true); return report('wg-conf', fault('too_many_files')); }
    const file = fileList[0];
    if (!/\.conf$/i.test(file.name || '')) { clearWgConf(true); return report('wg-conf', fault('conf_extension_required')); }
    if (!file.size) { clearWgConf(true); return report('wg-conf', fault('empty_file')); }
    if (file.size > WG_CONF_LIMIT) { clearWgConf(true); return report('wg-conf', fault('file_too_large')); }
    clearWgConf(false);
    const gen = wgConfGen;
    let text;
    try {
      text = await readConfText(file);
    } catch (error) {
      if (gen !== wgConfGen || sheet !== 'wg-conf') return;
      return report('wg-conf', error?.code ? error : fault('file_unreadable'));
    }
    if (gen !== wgConfGen || sheet !== 'wg-conf') return;
    return work('wg-conf', async () => {
      if (gen !== wgConfGen || sheet !== 'wg-conf') return;
      const reply = await act('wireguard.preview', {text, name: file.name || ''});
      if (gen !== wgConfGen || sheet !== 'wg-conf') {
        if (reply?.confirm) act('wireguard.cancel', {confirm: reply.confirm}).catch(() => {});
        return;
      }
      wgConfPreview = reply;
      renderWgConf();
    });
  }
  async function connectAddedWg(ids, shieldOn) {
    if (!shieldOn && ids.length >= 1) {
      await act('select', {id: ids[0]});
      goTo('', false, true);
      await connect({country: '', strategy: 'manual', chain: []}, true);
    } else if (running()) {
      return;
    } else {
      goTo('', false, true);
      await connect({country: ''}, true);
    }
  }
  function saveWgConf(shouldConnect) {
    const current = wgConfPreview;
    if (!current?.confirm) return;
    return work('wg-conf', async () => {
      let reply;
      try {
        reply = await act('wireguard.add', {confirm: current.confirm});
      } catch (error) {
        if (error?.code === 'confirm_expired' || error?.code === 'confirm_required') clearWgConf(false);
        throw error;
      }
      clearWgConf(false);
      const ids = list(reply.ids);
      const shieldOn = shieldWanted();
      if (!shouldConnect) {
        notice('wg-conf', reply.added
          ? {key: 'added', values: {count: reply.added}, tone: 'good', buttons: running() ? [] : [[withSize('connect'), () => work('wg-conf', () => connectAddedWg(ids, shieldOn))]]}
          : {key: 'addedDuplicate', buttons: running() ? [] : [[withSize('connect'), () => work('wg-conf', () => connectAddedWg(ids, shieldOn))]]});
        return;
      }
      if (shieldOn && running()) {
        notice('wg-conf', reply.added
          ? {key: 'added', values: {count: reply.added}, tone: 'good'}
          : {key: 'addedDuplicate'});
        return;
      }
      await connectAddedWg(ids, shieldOn);
    });
  }

  // ---- Which sites ------------------------------------------------------------

  const mode = () => el('routes-form').elements['ob-mode'].value;
  const sets = createSiteSets({el, node, write, siteName, mode, protectedRoute: () =>
    el('hide').checked || el('kill').checked || el('use-desync').checked || chainFields().some(field => field.value) ||
    view?.options?.hide_address === true || view?.options?.kill_switch === true || session().kill_switch === true ||
    [view?.options?.shield, view?.shield?.level, view?.shield?.now].some(value => value && value !== 'one') ||
    ['chain', 'double', 'sealed', 'tor', 'without_server'].includes(session().way) ||
    session().current?.tool === 'tor' || appsMode() === 'only'});
  function fillKeys(select, first, chosen, fits = () => true) {
    const fitting = nodes().filter(fits), signature = lang + JSON.stringify([first, fitting.map(item => [item.id, item.name, item.enabled])]);
    if (select.dataset.signature === signature) return;
    if (document.activeElement === select) return;
    const value = chosen ?? select.value;
    select.dataset.signature = signature;
    select.replaceChildren(...first.map(([id, text]) => new Option(text, id)),
      ...fitting.filter(item => item.enabled !== false).map(item => new Option(nameOf(item), item.id)));
    select.value = value;
    if (select.selectedIndex < 0) select.selectedIndex = 0;
  }
  /** Hiding the address closes the internet without a server, so its tick includes the other one. */
  function showKill() {
    const hide = el('hide').checked;
    el('kill').checked = hide || el('kill').dataset.own === 'yes';
    el('kill').disabled = hide;
  }
  const chainFields = () => [el('chain-first'), el('chain-second')];
  const missingServer = field => !field.value || field.selectedOptions[0]?.disabled;
  function openChain() {
    el('routes-more').open = true;
    openSection('routes');
    renderRoutes();
    (chainFields().find(missingServer) || el('chain-first')).focus();
  }
  // A different window may have changed protection or withdrawn consent while this form was open.
  let loadedRoutes;
  const routeVersion = () => JSON.stringify([options(), view?.options?.kill_switch,
    view?.options?.use_tor, view?.options?.use_warp, view?.options?.shield]);
  function renderRoutes() {
    const saved = options();
    write(el('routes-now'), view ? label('routes.' + (['all', 'blocked', 'except'].includes(saved.mode) ? saved.mode : 'all')) : '');
    if (opened('routes')) {
      for (const [field, id] of [[el('chain-first'), saved.chain[0]], [el('chain-second'), saved.chain.at(-1)]]) {
        const value = routesDirty ? field.value : id?.slice(0, 16) || '';
        const first = [['', label('chain.none')]];
        // A missing server must stay distinct from an explicit choice of "Do not use".
        const missing = value && !nodes().some(item => item.id === value && item.enabled !== false);
        if (missing) first.push([value, label('chain.unavailable')]);
        fillKeys(field, first, value);
        if (!routesDirty) field.value = value;
        if (missing && field.value === value) field.selectedOptions[0].disabled = true;
      }
    }
    el('chain').hidden = nodes().length < 2 && !saved.chain.length && !chainFields().some(field => field.value);
    el('hide-box').hidden = !('hide_address' in saved);
    el('tell-box').hidden = !('tell_lost' in saved);
    el('reach-device').hidden = !('device' in saved) || view?.capabilities?.device === false;
    el('reach-best').hidden = view?.capabilities?.device !== true;
    // The way without a password is on, and this computer can do more.
    el('reach-open').hidden = homeReady || !(saved.device === false && view?.capabilities?.device === true && session().phase === 'connected' && !bypassing());
    if (!view) return;
    if (routesDirty) return sets.show();
    loadedRoutes = routeVersion();
    sets.load(saved);
    el('routes-form').elements['ob-reach'].value = saved.device ? 'device' : saved.system_proxy ? 'system' : 'apps';
    const stays = view.options?.kill_switch === true;
    el('kill').checked = stays;
    el('kill').dataset.own = stays ? 'yes' : '';
    el('tell').checked = saved.tell_lost === true;
    el('strangers').checked = saved.allow_public;
    el('use-tor').checked = view.options?.use_tor === true;
    el('use-warp').checked = view.options?.use_warp === true;
    el('hide').checked = saved.hide_address === true;
    showKill();
    el('use-desync').checked = saved.use_desync;
    el('strategy').value = saved.strategy;
    sets.show();
  }
  function saveRoutes() {
    if (!view || loadedRoutes !== routeVersion()) {
      routesDirty = false;
      renderRoutes();
      return notice('routes', {key: 'err.expired', tone: 'bad'});
    }
    const {box, wrong, base, ids, plan} = sets.read();
    if (box) {
      el(box + '-box').hidden = false;
      el(box).focus();
      return notice('routes', {key: 'routes.badSite', values: {value: quoted(wrong)}, tone: 'bad'});
    }
    if (plan.mode === 'blocked' && !plan.domains.length) {
      el('domains').focus();
      return notice('routes', {key: 'routes.needSite', tone: 'bad'});
    }
    if (!sets.ready(ids)) return;
    const fields = chainFields(), pair = fields.map(field => field.value);
    if (pair.some(Boolean)) {
      const missing = fields.find(missingServer);
      if (missing || pair[0] === pair[1]) {
        el('routes-more').open = true;
        (missing || fields[1]).focus();
        return notice('routes', {key: 'chain.chooseSecond', tone: 'bad'});
      }
    }
    return work('routes', async () => {
      const reach = el('routes-form').elements['ob-reach'].value;
      const modes = networkUi.routeModes();
      const saved = view.options || {};
      await apply({...plan, ...modes, system_proxy: reach !== 'apps', ...('device' in options() && {device: reach === 'device'}),
        ...(!el('hide').checked && el('kill').checked !== Boolean(saved.kill_switch) && {kill_switch: el('kill').checked}),
        allow_public: el('strangers').checked,
        ...('use_tor' in saved && saved.use_tor !== el('use-tor').checked && {use_tor: el('use-tor').checked}),
        ...('use_warp' in saved && saved.use_warp !== el('use-warp').checked && {use_warp: el('use-warp').checked}),
        ...('hide_address' in options() && {hide_address: el('hide').checked}), ...('tell_lost' in options() && {tell_lost: el('tell').checked}),
        use_desync: el('use-desync').checked, strategy: el('strategy').value,
        chain: pair[0] ? pair : []});
      networkUi.modesSaved(modes);
      const remembered = rememberSiteSets(base, ids);
      routesDirty = false;
      if (!remembered && ids.length) return notice('routes', {text: uiLabel('siteSets.storage'), tone: 'bad'});
      if (notices.get('main')?.key === 'err.chainMissing') notice('main');
      notice('routes', {key: 'saved', tone: 'good'});
    });
  }

  // ---- What does not follow the connection: some programs, and ads ----------------

  const rules = () => view?.saved?.rules;
  const waits = {system: 'programs.system', hide: 'programs.hide', chain: 'programs.chain', shield: 'programs.shield'};
  let appsModeAsked = null;
  const appsMode = () => rules()?.apps_mode || view?.options?.apps_mode || 'direct';
  const appsMissing = () => {
    const now = rules();
    return Boolean(now && now.waits !== 'system' && !['hide', 'chain', 'shield'].includes(now.waits) && appsMode() === 'only' && !list(now.programs).length);
  };
  const appsNeedDevice = () => {
    const now = rules();
    return Boolean(now && now.waits !== 'system' && !['hide', 'chain', 'shield'].includes(now.waits) && appsMode() === 'only' && list(now.programs).length > 0 && !(running() ? session().device : options().device));
  };
  function renderRules() {
    const now = rules(), listed = list(now?.programs), why = waits[now?.waits];
    const mode = working.has('programs') && appsModeAsked !== null ? appsModeAsked : appsMode(), only = mode === 'only';
    const paused = Boolean(why), systemOff = now?.waits === 'system';
    el('programs').hidden = el('ads').hidden = !now;
    if (!now) return;
    el('programs-mode').hidden = systemOff;
    if (!systemOff) {
      const radio = el('programs-mode').querySelector(`input[name="ob-apps-mode"][value="${only ? 'only' : 'direct'}"]`);
      if (radio && !radio.checked) radio.checked = true;
    }
    el('programs-more').hidden = !listed.length || paused;
    el('programs-add').hidden = systemOff;
    el('programs-linux').hidden = systemOff || !String(view?.core?.platform || '').startsWith('linux');
    write(el('programs-linux'), label(only ? 'programs.linuxOnly' : 'programs.linux'));
    const emptyOnly = only && !listed.length && !paused;
    const needDev = only && !paused && !(running() ? session().device : options().device);
    el('programs-device').hidden = !needDev;
    if (needDev) {
      const canDev = view?.capabilities?.device !== false;
      write(el('programs-device-text'), label(canDev ? 'programs.needDevice' : 'programs.needDeviceUnavailable'));
      el('programs-turn-device').hidden = !canDev;
    }
    el('programs-wait').hidden = !emptyOnly && (!why || !listed.length && !systemOff);
    el('sites-wait').hidden = !now?.sites_wait;
    el('programs-hint').hidden = paused;
    write(el('programs-hint'), label(only ? 'programs.onlyHint' : 'programs.hint'));
    write(el('programs-wait'), why ? label(why) : emptyOnly ? label('programs.needOne') : '');
    const busy = loadingAds(), on = working.has('ads') ? adsAsked : busy || view.options?.block_ads === true;
    for (const item of [el('ads'), el('ads-switch')]) item.setAttribute('aria-checked', String(on));
    el('ads').setAttribute('aria-busy', String(busy));
    write(el('ads-hint'), label(busy && on ? 'ads.loading' : 'ads.hint'));
    const signature = JSON.stringify([wordsNow(), listed]), box = el('programs-list');
    if (box.dataset.signature !== signature) {
      box.dataset.signature = signature;
      box.hidden = !listed.length;
      box.replaceChildren(...listed.map(item => {
        const row = node('li'), name = node('b', '', item.name), path = node('small', '', item.path);
        const remove = button('programs.remove', () => savePrograms(listed.filter(other => other !== item)), 'button light compact');
        name.dir = 'auto';
        path.dir = 'ltr';
        remove.setAttribute('aria-label', label('programs.removeOne', {name: quoted(item.name)}));
        if (!item.found) name.append(badge('warn', label('programs.gone')));
        row.append(name, remove, path);
        return row;
      }));
    }
    renderSiteCountries();
  }
  const siteCountryWaits = {
    hide: 'siteCountry.waitHide', shield: 'siteCountry.waitShield', tor: 'siteCountry.waitTor',
    chain: 'siteCountry.waitChain', pinned: 'siteCountry.waitPinned', apps: 'siteCountry.waitApps',
    without_server: 'siteCountry.waitWithout', gateway: 'siteCountry.waitGateway',
  };
  const siteCountriesMap = () => {
    const raw = view?.options?.site_countries;
    return raw && typeof raw === 'object' && !Array.isArray(raw) ? {...raw} : {};
  };
  function fillSiteCountrySelect() {
    const select = el('site-country-code');
    if (!select) return;
    const codes = [...new Set([...COUNTRIES_LIST.map(item => item.code), ...list(places?.countries).map(item => item.country)])];
    const items = codes.map(code => ({code, title: countryName(code)})).sort((a, b) => a.title.localeCompare(b.title, lang));
    const signature = lang + JSON.stringify(items.map(item => item.code));
    if (select.dataset.signature === signature || document.activeElement === select) return;
    const current = select.value;
    select.dataset.signature = signature;
    select.replaceChildren(new Option(label('siteCountry.chooseCountry'), ''),
      ...items.map(item => new Option(item.title, item.code)));
    select.value = current;
    if (select.selectedIndex < 0) select.selectedIndex = 0;
  }
  function renderSiteCountries() {
    const box = el('site-countries'), now = rules();
    if (!box) return;
    const known = Boolean(now) && Boolean(view?.options && 'site_countries' in view.options);
    box.hidden = !known;
    if (!known) return;
    fillSiteCountrySelect();
    const waitKey = siteCountryWaits[now.site_countries_waits];
    const waitEl = el('site-countries-wait');
    waitEl.hidden = !waitKey;
    write(waitEl, waitKey ? label(waitKey) : '');
    const items = list(now.site_countries);
    const listEl = el('site-countries-list');
    const signature = JSON.stringify([wordsNow(), items, working.has('site-countries')]);
    if (listEl.dataset.signature === signature) return;
    listEl.dataset.signature = signature;
    listEl.hidden = !items.length;
    listEl.replaceChildren(...items.map(item => {
      const row = node('li'), name = node('b', '', item.site), status = node('span', 'ob-site-country-status');
      const flag = node('span', 'ob-flag'), actions = node('span', 'ob-site-country-actions');
      const place = countryName(item.country);
      name.dir = 'ltr';
      putFlag(flag, item.country);
      const text = item.state === 'active' ? label('siteCountry.goesFrom', {country: place})
        : item.state === 'missing' ? label('siteCountry.missing', {country: place})
        : item.state === 'ignored' ? label('siteCountry.ignored')
        : item.state === 'paused' ? label(waitKey || 'siteCountry.saved', {country: place})
        : label('siteCountry.saved', {country: place});
      status.append(flag, node('small', item.state === 'missing' ? 'ob-programs-wait' : '', text));
      if (item.state === 'missing') {
        const find = button('siteCountry.find', () => findSiteCountry(item.country), 'button light compact');
        find.disabled = working.has('site-countries');
        actions.append(find);
      }
      const remove = button('siteCountry.remove', () => removeSiteCountry(item.site), 'button light compact');
      remove.setAttribute('aria-label', label('siteCountry.removeOne', {site: item.site}));
      actions.append(remove);
      row.append(name, status, actions);
      return row;
    }));
  }
  const saveSiteCountries = (host, code, rawHost) => work('site-countries', async () => {
    // A previous edit may have finished while this one waited for its turn.
    const next = siteCountriesMap();
    if (code) next[host] = code;
    else delete next[host];
    if (Object.keys(next).length > 20) {
      return notice('site-countries', {key: 'siteCountry.tooManySites', tone: 'bad'});
    }
    if (new Set(Object.values(next)).size > 4) {
      return notice('site-countries', {key: 'siteCountry.tooManyCountries', tone: 'bad'});
    }
    await act('save_options', {site_countries: next});
    const field = el('site-country-host');
    if (code && field.value.trim() === rawHost && el('site-country-code').value === code) field.value = '';
    notice('site-countries', {key: 'saved', tone: 'good'});
  });
  function addSiteCountry() {
    const rawHost = el('site-country-host').value.trim();
    const host = siteName(rawHost).replace(/^www\./, '').toLowerCase();
    const code = el('site-country-code').value.trim().toUpperCase();
    if (!host || host.includes(':') || !host.includes('.') || host.endsWith('.')) {
      el('site-country-host').focus();
      return notice('site-countries', {key: 'siteCountry.badSite', tone: 'bad'});
    }
    if (!/^[A-Z]{2}$/.test(code)) {
      el('site-country-code').focus();
      return notice('site-countries', {key: 'siteCountry.needCountry', tone: 'bad'});
    }
    return saveSiteCountries(host, code, rawHost);
  }
  function removeSiteCountry(host) {
    return saveSiteCountries(host);
  }
  function findSiteCountry(code) {
    const place = countryName(code);
    notice('site-countries', {key: 'siteCountry.finding', values: {country: place}});
    return work('site-countries', async () => {
      const reply = await task('site_countries.find', {country: code}).catch(error => {
        // The look at new servers goes past the connection, and both of these keep everything inside it.
        if (error.code !== 'not_allowed' || ![view?.options?.kill_switch, session().kill_switch, session().device].includes(true)) throw error;
      });
      if (!reply) return notice('site-countries', {key: 'siteCountry.findClosed', tone: 'bad'});
      if (reply?.need_public) return notice('site-countries', {key: 'siteCountry.needPublic', values: {country: place}, tone: 'bad'});
      if (reply?.found > 0) return notice('site-countries', {key: 'siteCountry.found', values: {country: place}, tone: 'good'});
      return notice('site-countries', {key: 'siteCountry.notFound', values: {country: place}, tone: 'bad'});
    });
  }
  const savePrograms = rows => work('programs', async () => {
    await act('save_options', {direct_apps: rows.map(item => item.path)});
    notice('programs', {key: 'saved', tone: 'good'});
  });
  const addProgram = () => work('programs', async () => {
    const {path} = await task('programs.choose', {program: 'direct'});
    if (!path) return;
    await act('save_options', {direct_apps: [...list(rules()?.programs).map(item => item.path), path]});
    notice('programs', {key: 'saved', tone: 'good'});
  });
  const saveAppsMode = value => {
    appsModeAsked = value;
    return work('programs', async () => {
      try {
        await act('save_options', {apps_mode: value});
        notice('programs', {key: 'saved', tone: 'good'});
      } finally {
        appsModeAsked = null;
      }
    });
  };
  const turnOnDeviceForPrograms = () => running()
    ? work('main', () => apply({device: true}))
    : work('programs', async () => {
      await act('save_options', {device: true});
      notice('programs', {key: 'saved', tone: 'good'});
    });
  let adsAsked = false;
  // A page that was opened again finds the download of the last one still running.
  const loadingAds = () => working.has('ads') || jobs().some(job => job.action === 'ads.block' && job.state === 'running');
  function switchAds() {
    if (loadingAds()) return;
    adsAsked = view?.options?.block_ads !== true;
    return work('ads', () => task('ads.block', {enabled: adsAsked}));
  }

  // ---- Networks that are not the person's -------------------------------------------

  let networksAsked = {};                 // What was ticked a moment ago, until the state knows it.
  function renderNetworks() {
    const saved = options(), now = view?.networks, known = Boolean(now) && 'strange_on' in saved;
    el('networks').hidden = !known;
    if (!known) return;
    const on = networksAsked.strange_on ?? saved.strange_on, rows = list(now.marked);
    el('networks-on').checked = on;
    el('networks-home').checked = networksAsked.home_off ?? saved.home_off;
    el('networks-more').hidden = !on;
    const here = {mine: 'networks.hereMine', strange: now.waits ? 'networks.hereWaits' : 'networks.hereStrange', unclear: 'networks.hereUnclear'}[now.here];
    write(el('networks-here'), here ? label(here) : '');
    el('networks-mine').hidden = now.here !== 'strange';
    el('networks-mine').disabled = working.has('networks');
    const signature = JSON.stringify([wordsNow(), rows]), box = el('networks-list');
    if (box.dataset.signature === signature) return;
    box.dataset.signature = signature;
    box.hidden = !rows.length;
    box.replaceChildren(...rows.map(item => {
      const day = /^\d{4}-\d{2}-\d{2}$/.test(item.day || '') ? new Date(item.day + 'T12:00').toLocaleDateString(lang, {dateStyle: 'medium'}) : '';
      const row = node('li'), name = node('b', '', label('networks.row', {number: item.number ?? '', date: day}));
      const remove = button('networks.forget', () => work('networks', () => task('networks.forget', {id: item.id})), 'button light compact');
      remove.setAttribute('aria-label', label('networks.forget') + ': ' + name.textContent);
      if (item.here) name.append(' ', badge('subtle', label('networks.now')));
      row.append(name, remove);
      return row;
    }));
  }
  function saveNetworks(field, value) {
    networksAsked[field] = value;
    return work('networks', async () => {
      try {
        await act('save_options', {[field]: value});
        if (field === 'strange_on' && value) await task('networks.look');
      } finally { networksAsked = {}; }
    });
  }
  const markNetwork = () => work('networks', async () => {
    try { await task('networks.mine'); } catch (error) {
      const key = {network_unclear: 'networks.hereUnclear', sign_in_first: 'networks.signIn'}[error.code];
      if (!key) throw error;
      notice('networks', {key, tone: 'bad'});
    }
  });

  // ---- Countries that the automatic choice leaves out ------------------------------

  let avoiding = null;                    // What is marked in the open window. It is saved on the way out.
  const avoided = () => list(view?.options?.avoid_countries);
  function renderAvoid() {
    el('avoid').hidden = el('avoid-open').hidden = !(view?.options && 'avoid_countries' in view.options);
    el('avoid-count').hidden = !avoided().length;
    write(el('avoid-count'), String(avoided().length));
    if (sheet !== 'avoid') return;
    avoiding ??= new Set(avoided());
    const typed = el('avoid-find').value.trim().toLocaleLowerCase(lang), box = el('avoid-list');
    const signature = JSON.stringify([wordsNow(), typed, [...avoiding]]);
    if (box.dataset.signature === signature) return;
    box.dataset.signature = signature;
    const codes = [...new Set([...COUNTRIES_LIST.map(item => item.code), ...list(places?.countries).map(item => item.country), ...avoiding])];
    const rows = codes.map(code => ({code, title: countryName(code)})).filter(item => !typed || item.title.toLocaleLowerCase(lang).includes(typed));
    // The marked ones of the last time stand on top. A row must not jump away under the finger.
    rows.sort((a, b) => avoided().includes(b.code) - avoided().includes(a.code) || a.title.localeCompare(b.title, lang));
    const focused = document.activeElement?.closest('#ob-avoid-list button')?.dataset.code;
    box.replaceChildren(...rows.map(({code, title}) => {
      const row = node('button', 'ob-line'), flag = node('span', 'ob-flag'), text = node('span', 'ob-line-text');
      row.type = 'button';
      row.dataset.code = code;
      putFlag(flag, code);
      text.append(node('b', '', title));
      row.append(flag, text, ...(avoiding.has(code) ? [node('i', 'ob-check')] : []));
      row.setAttribute('aria-pressed', String(avoiding.has(code)));
      row.addEventListener('click', () => {
        if (!avoiding.delete(code)) avoiding.add(code);
        renderAvoid();
      });
      return row;
    }));
    if (focused) [...box.children].find(row => row.dataset.code === focused)?.focus({preventScroll: true});
    el('avoid-none').hidden = rows.length > 0;
  }
  function leaveAvoid() {
    const now = [...avoiding || []].sort();
    const same = !avoiding || JSON.stringify(now) === JSON.stringify([...avoided()].sort());
    avoiding = null;
    el('avoid-find').value = '';
    if (!same) work('countries', () => act('save_options', {avoid_countries: now}));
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
  const kindTone = {free: 'warn', own: 'pass', double: 'pass'};
  function removeServers(area, fields, question) {
    const paired = options().chain.some(id => fields.ids?.includes(id.slice(0, 16)));
    const warning = label('chain.remove') + ' ' + question;
    if (!window.confirm(paired ? warning : question)) return;
    const next = rows.get(fields.ids?.[0])?.root.nextElementSibling?.querySelector('button');
    return work(area, async () => {
      try {
        await act('remove', paired ? {...fields, confirmed: true} : fields);
      } catch (error) {
        // A subscription can take a server with it, or the choice changed in another window.
        if (error.code !== 'server_in_chain' || paired) throw error;
        if (!window.confirm(warning)) return;
        await act('remove', {...fields, confirmed: true});
      }
      if (area === 'keys') (next?.isConnected ? next : el('test-all')).focus({preventScroll: true});
    });
  }

  function makeRow(id) {
    const root = node('li', 'ob-node'), name = node('strong', 'ob-name'), marks = node('span', 'ob-marks');
    const use = node('button', 'button light compact'), more = node('details'), title = node('summary');
    name.dir = 'auto';
    use.type = 'button';
    use.addEventListener('click', () => work('keys', () => useKey(id), 'use'));
    const place = node('small', 'ob-server-place hint');
    const row = {root, name, place, marks, use, more, title, item: null, signature: '', body: null};
    more.append(title);
    more.addEventListener('toggle', () => {
      if (more.open && !row.body) {
        row.body = makeBody(row);
        more.append(row.body.box);
        fillBody(row);
      }
    });
    root.append(name, marks, use, place, more);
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
    const remove = button('keys.remove', () => removeServers('keys', {ids: [id()]}, label('keys.removeOne', {name: nameOf(row.item)})),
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
  // The same servers as in `ways/cdn.py`. For any other one the search could only refuse.
  const routable = item => item.security === 'tls' && (item.transport === 'xhttp' ? item.kind === 'vless' :
    ['ws', 'grpc', 'httpupgrade'].includes(item.transport) && ['vless', 'vmess', 'trojan'].includes(item.kind));
  function fillBody(row) {
    const {item, body} = row;
    const failed = item.last && !item.last.ok;
    body.reason.hidden = !failed;
    const code = item.last?.code === 'dns_not_found' ? 'dns' : item.last?.code;
    write(body.reason, failed ? label(errorKeys.get(code) || 'err.keyFailed') : '');
    facts(body.list, [['kind', item.kind], ['server', item.server && item.server + ':' + item.port], ['transport', item.transport],
      ['security', protection(item)], ['sni', item.sni], ['checked', item.last?.at && moment(item.last.at)],
      ['code', failed ? codeText(item.last.code) : '']]);
    write(body.toggle, label(item.enabled === false ? 'turnOn' : 'turnOff'));
    body.route.hidden = !routable(item);
  }
  function updateRow(row, item) {
    const current = item.id === session().current?.id && running();
    const signature = JSON.stringify([wordsNow(), item, current]);
    row.item = item;
    if (row.signature === signature) return;
    row.signature = signature;
    write(row.name, nameOf(item));
    write(row.place, serverPlace(item));
    const marks = [];
    if (current) marks.push(badge('pass', label('keys.current')));
    if (item.enabled === false) marks.push(badge('subtle', label('keys.off')));
    else if (!item.last) marks.push(badge('subtle', label('keys.untested')));
    else marks.push(item.last.ok ? badge('pass', speed(item.last.latency_ms) || label('keys.works')) : badge('fail', label('keys.failed')));
    if (item.source === 'public') marks.push(badge(kindTone.free, label('kind.free')));
    else if (nodes().some(other => other.source === 'public')) marks.push(badge(kindTone.own, label('kind.own')));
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
    if (el('keys-empty-actions')) el('keys-empty-actions').hidden = items.length > 0;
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
      const remove = button('keys.remove', () => removeServers('keys', {subscription: item.id},
        label('subs.remove', {host: item.host || ''})), 'button light compact');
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
    chain: () => nodes().length < 2 && !options().chain.length ? null : ['a.chainOpen', openChain],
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
    networkUi.setOoniFromResult(finding?.result);
    const box = el('why-result');
    if (!finding) return box.replaceChildren();
    const {host, result} = finding, absent = noSuchSite(result), code = findings.has(result.code) ? result.code : 'unknown';
    const blockedHere = 'auto' in view && ['dns_poisoned', 'ip_blocked', 'sni_blocked', 'throttled', 'tls_intercepted', 'block_page', 'quic_blocked'].includes(code);
    // The site was asked past the connection. With the VPN on a good answer says that its server is in the way.
    const behind = code === 'ok' && session().phase === 'connected' && !bypassing();
    const title = node('h3', '', host), text = node('p', code === 'ok' && !behind ? 'ob-message ob-good' : 'ob-message', label(absent ? 'err.noSite' : blockedHere ? 'why.here' : behind ? 'why.okPast' : 'why.' + code));
    title.dir = 'ltr';
    box.replaceChildren(title, ...(typeof result.redirect === 'string' && result.redirect ? [node('p', 'hint', label('why.redirect', {host: quoted(result.redirect)}))] : []), text);
    const art = node('img', 'ob-art');
    art.alt = '';
    art.src = pictureName(code === 'ok' ? 'open' : 'blocked');
    box.prepend(art);
    if (behind) box.append(button('check.next', () => openSection('countries'), 'ob-go'));
    if (blockedHere) {
      const open = node('button', 'ob-go', label('why.open'));
      open.type = 'button';
      open.addEventListener('click', () => openThrough(host));
      box.append(node('p', 'ob-soft', label('why.willOpen')), open);
    }
    const low = result.confidence === 'low' || (typeof result.confidence === 'number' && result.confidence < 0.6);
    if (low && !['ok', 'unknown'].includes(code)) box.append(node('p', 'hint', label('why.unsure')));
    const issue = result.certificate?.issue, help = String(result.certificate?.advice || '').slice(0, 600);
    // The service knows two languages and not the one of this page: its advice stands here only when both agree.
    if (typeof issue === 'string' && Object.hasOwn(messages.en, 'workspace.netUi.vpnCheck.cert.' + issue)) box.append(node('div', 'ob-risk',
      t('workspace.netUi.vpnCheck.cert') + ': ' + t('workspace.netUi.vpnCheck.cert.' + issue) + '.' + (help && lang === (/[а-я]/i.test(help) ? 'ru' : 'en') ? ' ' + help : '')));
    const fixes = absent ? [] : fixesFor(result, host);
    // The large button already is the first way out.
    const rest = blockedHere ? fixes : fixes.slice(1);
    if (!blockedHere && fixes.length) box.append(adviceRow(fixes[0], true));
    if (rest.length) {
      const other = node('details');
      other.dataset.toolExclude = '';
      other.append(node('summary', '', label('why.other')), ...(blockedHere ? [node('p', 'hint', label('why.' + code))] : []), ...rest.map(item => adviceRow(item, false)));
      box.append(other);
    }
    box.append(technical([['code', codeText(result.code)], ['confidence', result.confidence],
      ...list(result.evidence).slice(0, 40).map(item => ['probe', [item?.probe, item?.stage, item?.outcome, item?.target, item?.detail].filter(Boolean).map(String).join(' · ')])]));
  }
  /** From now on this site has to open, and the search takes only a way that opens it. */
  function openThrough(host) {
    return work('why', async () => {
      await act('save_options', {...options(), must_open: [...new Set([...mustOpen(), host])].slice(-MUST)});
      goTo('', false, true);
    }).then(() => startAnew(() => findsWay() ? openAuto(true) : connect({must_open: options().must_open}, true)));
  }
  // The inspection and its one-use review belong to this card, never to saved settings.
  let repairPlan = null;
  function repairAdvice() {
    const code = el('repair-code').value.trim();
    const known = ['628', '691', '720', '789', '806', '809', '868'];
    write(el('repair-advice'), code ? label('repair.' + (known.includes(code) ? code : 'codes')) : '');
  }
  function selectedRepairs(undo) {
    return [...el('repair-choices').querySelectorAll('input:checked')]
      .filter(input => (input.dataset.change !== 'apply') === undo).map(input => input.value);
  }
  function enableRepair() {
    el('repair-apply').disabled = !selectedRepairs(false).length;
    el('repair-undo').disabled = !selectedRepairs(true).length;
  }
  function showRepair(result) {
    networkUi.setAntivirusFromResult(result);
    repairPlan = result;
    const box = el('repair-list'), choices = el('repair-choices');
    box.replaceChildren();
    choices.replaceChildren();
    el('repair-review').hidden = true;
    if (!result) return;
    if (result.blocked) box.append(node('p', 'ob-risk', label('repair.' + result.blocked)));
    if (result.blocked === 'protected' && running()) box.append(button('disconnect', async () => {
      stopping = true;
      try { await act('stop'); } catch (error) { stopping = false; return report('repair', error); }
      el('repair-inspect').click();
    }, 'button primary'));
    if (result.conflicts) box.append(node('p', 'ob-risk', label('repair.conflict')));
    for (const row of list(result.rows)) {
      const title = [label('repair.kind.' + row.kind), row.detail && quoted(row.detail),
        row.owner && label('repair.owner', {name: quoted(row.owner)})].filter(Boolean).join(' · ');
      const state = row.state === 'missing' && ['dns', 'route'].includes(row.kind) ? row.kind + 'Missing' : row.state;
      const line = node('p');
      line.append(node('strong', '', title), node('br'), node('span', state.toLowerCase().endsWith('missing') ? 'ob-risk' : 'hint', label('repair.state.' + state)));
      box.append(line);
      if (!row.change || !result.confirm) continue;
      const item = node('label', 'check-label'), input = node('input');
      input.type = 'checkbox';
      input.autocomplete = 'off';
      input.value = row.id;
      input.dataset.change = row.change;
      const change = row.change === 'apply' ? 'set.' + row.kind : row.change === 'undo' ? 'back.' + row.kind : 'clear';
      item.append(input, node('span', '', [label('repair.' + change), row.detail && quoted(row.detail)].filter(Boolean).join(' · ')));
      choices.append(item);
    }
    el('repair-review').hidden = !choices.childElementCount;
    enableRepair();
  }
  function runRepair(mode) {
    if (working.has('repair')) return;
    const port = el('repair-port'), undo = mode === 'undo';
    if (!port.checkValidity() || !port.value) {
      const box = port.closest('details');
      if (box) box.open = true;
      port.reportValidity();
      return port.focus();
    }
    const chosen = selectedRepairs(undo), confirm = repairPlan?.confirm;
    if (mode !== 'inspect' && (!chosen.length || !confirm)) return;
    return work('repair', async () => {
      notice('repair');
      showRepair(null);
      port.disabled = el('repair-inspect').disabled = true;
      try {
        if (mode !== 'inspect') {
          await task('repair.change', {confirm, selected: chosen, agree: true, undo});
          notice('repair', {key: 'repair.done', tone: 'good'});
        }
        showRepair(await task('repair.inspect', {port: port.valueAsNumber}));
      } catch (error) {
        notice('repair', {key: 'repair.retry', tone: 'bad', code: error.code});
      } finally {
        port.disabled = el('repair-inspect').disabled = false;
      }
    });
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
      // To look for a way and to switch it on is one wish, so one yes is enough for both.
      await act('desync.start', {strategy: result.strategy, ...(result.agreed && {agree: true})});
    });
  }
  /** Send the site around the block for every program, not only for a browser with a proxy address. */
  async function bypassEverywhere() {
    if (nodes().length) return through(bypassed);
    const domains = [...new Set([...bareSites(), bypassed.replace(/^www\./, '')])];
    // Remember the site, not the mode: after a restart the main card can switch this way on again.
    if (!('without_server' in view)) try { await act('save_options', {...options(), use_desync: true, domains}); } catch (error) { return report('desync', error); }
    bareWish = true;
    try {
      if (await connect({mode: 'blocked', use_desync: true, domains, system_proxy: true, remember: false}, true)) showState();
    } finally { bareWish = false; }
  }
  /** Install the component, or explain why not and offer to go on. False: do not go on now. */
  async function needComponent(again) {
    if (view.core?.installed) return true;
    try { await task('core.install', {confirm: true}); } catch (error) {
      if (error.code === 'cancelled') throw error;
      el('core-file').hidden = false;
      report('main', error);
      notice('main', {...notices.get('main'), buttons: [again]});
      if (homeReady) goTo('connection');
      return false;
    }
    return true;
  }
  // Search, check and connect are one wish of the person and three steps of the application.
  let proxyStep = 0;
  const proxyJob = action => jobs().findLast(job => job.state === 'running' && job.action === action);
  function connectProxies(search) {
    // The sites above are read by the service itself. This field is for one more, only for this search.
    const text = search ? el('proxies-site').value.trim() : '', site = siteName(text);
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
  /** Addresses for another program. Logins are copied only on the button that says so. */
  function copyAddresses(source, area, withLogins = false) {
    return work(area, async () => {
      const reply = await act('proxies.addresses', {source, ...(withLogins && {with_logins: true})}), rows = list(reply.addresses);
      if (rows.length) await copy(area, rows.join('\n'), 'proxy.copied');
      if (rows.length && source === 'found') notice(area, {key: 'proxy.copied', tone: 'good', also: ['safe.copied'], buttons: [['safe.title', () => goTo('safe')]]});
      if (reply.with_login > 0) notice(area, {key: rows.length ? 'proxy.copiedPart' : 'proxy.onlyLogins', values: {count: reply.with_login},
        buttons: source === 'own' ? [['proxy.copyLogins', () => copyAddresses(source, area, true)]] : []});
      else if (!rows.length) throw fault('no_free_proxies');
    });
  }
  let ownRows = null;
  async function loadOwnProxies(again = false) {
    // Only a service that knows found proxies also gives the rows of "My proxies". They change on another page of the app.
    if (ownRows && !again || !tools().proxies) return;
    ownRows ??= [];
    ownRows = list((await act('proxies.own').catch(() => ({}))).rows);
    const chosen = el('mine-rows').value;
    el('mine-list').hidden = !ownRows.length;
    el('mine-rows').replaceChildren(new Option(label('mine.all', {count: ownRows.length}), ''), ...ownRows.map(row => new Option(row.proxy, row.id)));
    el('mine-rows').value = ownRows.some(row => String(row.id) === chosen) ? chosen : '';
  }
  function useOwnProxies() {
    const chosen = el('mine-rows').value, ids = (chosen ? [chosen] : ownRows.map(row => row.id)).map(String);
    return work('mine-proxy', async () => {
      if (!await needComponent([withSize('mine.use'), useOwnProxies])) return;
      const found = await task('proxies.use', {consent: true, source: 'own', ids});
      if (!found.working) throw fault('no_working_node');
      notice('mine-proxy', {key: 'proxy.checked', values: {good: found.working, count: found.tested}, tone: 'good'});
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
    if (sheet === 'more-keys' && !ownRows) loadOwnProxies();        // The page was opened right here, before the first answer.
    el('proxies-reuse').hidden = !usable || busy;
    el('proxies-reuse').disabled = !agreed;
    write(el('proxies-reuse'), label('proxies.reuse', {count: usable}));
    // The results of a check may still name proxies that are no longer kept here.
    el('proxies-clear').hidden = busy || !nodes().some(item => item.group === 'found');
    el('proxies-copy').hidden = busy || !nodes().some(item => item.source === 'public' && proxyKinds.has(item.kind));
    el('mine-copy').hidden = !nodes().some(item => item.source !== 'public' && proxyKinds.has(item.kind));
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
    const before = Boolean(telegramLink) || tools().telegram?.running === true;
    await telegramAddress();
    // After the page was loaded anew the proxy still runs, and the button says "Open".
    if (before && telegramLink) return openLink(telegramLink);
    notice('tg', {key: 'tg.on', tone: 'good', tool: true});
  }
  async function telegramAddress() {
    if (telegramLink) return;
    const reply = await act('telegram.start');
    telegramLink = typeof reply.link === 'string' ? reply.link : '';
  }
  async function copy(area, text, key = 'copied') {
    try {
      await navigator.clipboard.writeText(text);
      notice(area, {key, tone: 'good'});
    } catch { notice(area, {key: 'copyFailed', tone: 'bad'}); }
  }
  const desktopWay = createDesktopWay({el, label, node, button, write, act, work, view: () => view, session, quoted,
    connected: () => session().phase === 'connected'});
  const family = createFamilyPage({el, label, node, button, picture, nameOf, named, nodes, tools, task, work,
    notice, copy, saveFile, openSection, day});
  const homeExit = createHomeExitPage({el, label, node, button, write, picture, tools, task, look, work,
    notice, copy, openSection, moment, size});
  const homepc = createHomePcPage({el, label, node, button, picture, tools, task, work,
    notice, copy, saveFile, openSection, day});
  function renderTools() {
    family.render();
    homeExit.render();
    homepc.render();
    const {desync = {}, telegram: tg = {}, tor = {}, sharing = {}} = tools();
    const address = desync.running && desync.port ? '127.0.0.1:' + desync.port : '';
    const whole = bypassing() && session().system_proxy === true;
    if (notices.get('desync')?.tool && notices.get('desync').key !== (whole ? 'desync.whole' : 'desync.on')) notice('desync');
    toolNotice('desync', whole || Boolean(address), whole ? {key: 'desync.whole', tone: 'good'} : {key: 'desync.on', values: {address}, tone: 'good',
      buttons: bypassed ? [[withSize('reach.use'), bypassEverywhere]] : []});
    el('desync-copy').hidden = !address;
    el('desync-stop').hidden = !desync.running;
    write(el('tg-open'), label(tg.running ? 'tg.open' : 'tg.start'));
    el('tg-copy').hidden = !tg.running;
    el('tg-stop').hidden = !tg.running;
    if (!tg.running && view && !working.has('tg')) telegramLink = '';
    toolNotice('tg', Boolean(tg.running), {key: 'tg.on', tone: 'good'});
    el('tor-missing').hidden = !view || tor.available !== false;
    el('tor-form').hidden = tor.available === false || Boolean(tor.running);
    el('tor-stop').hidden = !tor.running;
    el('tor-level').hidden = !tor.running || !running() || guard?.level() !== 'tor';
    const percent = Math.min(100, Math.max(0, Number(tor.progress) || 0)), ready = tor.running && percent >= 100;
    el('tor-progress').hidden = !tor.running || ready;
    el('tor-progress').value = percent;
    // Ready a moment before it joins the servers. The button needs its place in that list.
    toolNotice('tor', Boolean(ready && tor.id), {key: 'tor.on', tone: 'good', buttons: [['connect', () => work('tor', () => useKey(tools().tor.id))]]});
    const warpState = view?.shield?.warp || {};
    const sealedLevel = (guard?.level() || view?.shield?.level || view?.options?.shield) === 'sealed';
    el('warp-sealed-hint').hidden = !(sealedLevel || options().hide_address === true);
    el('warp-direct').hidden = warpState.direct !== true;
    const sealNeedsTerms = sealedLevel && options().use_warp !== true;
    el('warp-accept').hidden = !sealNeedsTerms;
    el('warp-accept').disabled = !el('warp-agree').checked;
    el('warp-run').disabled = !el('warp-agree').checked;
    el('warp-run').hidden = sealNeedsTerms;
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
    if (guard?.paired()) return guard.another();
    const next = nextAddress();
    if (!next) return notice('ip', {key: 'ip.none', buttons: [['addKey', openAdd]]});
    return work('ip', async () => {
      if (session().current?.id) visited.push(session().current.id);
      await act('select', {id: next.id});
      visited.push(next.id);
      notice('ip', switched(next));
    });
  }

  /** What the check of speed and cleanliness (line-check.js) needs from this page. `next` tells whether to check again. */
  const lineBridge = {
    state: () => ({on: session().phase === 'connected', id: session().current?.id || '', free: session().current?.source === 'public', hides: staysClosed(), canDevice: view?.capabilities?.device === true && !bypassing()}),
    async next() {
      const next = nextAddress();
      if (!next) return goTo('countries', inWays);
      let changed = false;
      await work('ip', async () => {
        if (session().current?.id) visited.push(session().current.id);
        await act('select', {id: next.id});
        visited.push(next.id);
        changed = true;
      });
      const there = () => session().phase === 'connected' && session().current?.id === next.id;
      for (let look = 0; changed && !there() && look < 30; look++) {
        await new Promise(resolve => setTimeout(resolve, 500));
        await refresh();
      }
      return changed && there();
    },
    connect() {
      goTo('', inWays, true);
      el('connect').click();
    },
    whole() {
      goTo('', inWays, true);
      el('device-switch').click();
    },
  };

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
    el('phone-store').hidden = app?.platform !== 'ios';
    window.appProof?.(el('phone-store'), app);
  }
  // ---- One road for each kind of phone ------------------------------------------

  let road = '', iosWay = '', androidStep = 1;
  const ownKeys = () => nodes().filter(item => item.source !== 'public' && item.enabled !== false);
  /** Keys that answered. Without a test all keys go, because the phone may reach what this computer cannot. */
  const phoneKeys = () => {
    const good = ownKeys().filter(item => item.last?.ok);
    return (good.length ? good : ownKeys()).map(item => item.id);
  };
  /** Shops differ by country. The service knows which applications are missing in Russia and China. */
  function storeCountry() {
    let region = '';
    try { region = new Intl.Locale(navigator.language).region || ''; } catch { /* an unusual setting of the browser */ }
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
    if (/^Europe\/(Moscow|Kaliningrad|Samara|Volgograd|Saratov|Ulyanovsk|Astrakhan|Kirov)$|^Asia\/(Yekaterinburg|Omsk|Novosibirsk|Barnaul|Tomsk|Novokuznetsk|Krasnoyarsk|Irkutsk|Chita|Yakutsk|Khandyga|Vladivostok|Ust-Nera|Magadan|Sakhalin|Srednekolymsk|Kamchatka|Anadyr)$/.test(zone)) region = 'RU';
    if (/^Asia\/(Shanghai|Urumqi)$/.test(zone)) region = 'CN';
    return /^[A-Za-z]{2}$/.test(region) ? {country: region.toLowerCase()} : {};
  }
  function takeRoad(platform) {
    road = platform;
    notice('phone');
    el('phone-other').open = false;
    homeDevices.leave();
    if (platform === 'android') openAndroid();
    else {
      closeCable();
      if (iosWay) forgetIos();
    }
    renderPhoneRoad();
  }
  const homeDevices = window.homeDevices({el, label, node, button, write, quoted, fault, saveFile, refresh, takeRoad, ownApp, forgetIos, nameOf, ownKeys, task, jobs,
    winhot: () => tools().winhot,
    work: run => work('phone', run), notice: content => notice('phone', content), act, inThisNetwork, render: () => render(), busy: () => working.has('phone'),
    wifi: () => tools().wifi, road: () => road, iosWay: () => iosWay, connected: () => session().phase === 'connected', connectFirst,
    goodKeys: keys => { const good = keys.filter(item => item.last?.ok); return (good.length ? good : keys).map(item => item.id); }});
  function connectFirst(key) {
    notice('phone', {key, buttons: [['connect', () => { goTo('', false, true); mainButton(); }]]});
  }
  let codeFresh = false;                // whether the state has already known the code on the screen as unused
  function renderPhoneRoad() {
    for (const name of ['android', 'ios', 'tv', 'router']) {
      el('phone-os-' + name).setAttribute('aria-pressed', String(road === name));
      el('road-' + name).hidden = road !== name;
    }
    el('phone-other').hidden = road === 'tv' || road === 'router';
    homeDevices.render();
    el('phone-os').classList.toggle('ob-chosen', Boolean(road));
    for (let step = 1; step <= 3; step++) {
      el('android-' + step).classList.toggle('ob-current', step === androidStep);
      el('android-' + step).classList.toggle('ob-passed', step < androidStep);
    }
    el('ios-key').hidden = !ownKeys().length;
    for (const way of ['key', 'free', 'wifi']) el('ios-' + way).setAttribute('aria-pressed', String(iosWay === way));
    if (iosWay && el('ios-legacy')) el('ios-legacy').open = true;
    el('road-ios').classList.toggle('ob-picked', Boolean(iosWay));
    el('ios-step').hidden = el('ios-other').hidden = !iosWay;
    const {feed, wifi} = tools(), shown = iosWay === 'wifi' ? wifi : iosWay === 'free' ? feed : null;
    // Turning off the connection of this computer concerns every device, so that button stands under their list.
    el('ios-stop').hidden = !shown?.running || shown === wifi;
    // A code that nobody opened in time leads nowhere, so it goes, and the button makes the next one.
    if (wifi?.invited) codeFresh = true;
    const over = iosWay === 'wifi' && codeFresh && wifi?.running && wifi.state === 'waiting' && wifi.invited === false;
    if (over) { el('ios-code').replaceChildren(); el('ios-code').hidden = true; }
    el('ios-more').hidden = iosWay !== 'wifi' || !wifi?.running || !over && !['opened', 'working'].includes(wifi.state);
    write(el('ios-state'), iosWay === 'wifi' && wifi ? (wifi.running ? label(wifi.state === 'paused' ? homeDevices.pause() : over ? 'devices.w.over' : 'devices.w.' + (['opened', 'working'].includes(wifi.state) ? wifi.state : 'waiting')) + ' ' + label('devices.direct') : label('phone.w.closed')) :
      iosWay === 'free' && feed?.running ? label(feed.asked ? 'phone.feedTaken' : 'phone.feed') : '');
    write(el('ios-find'), downloadSize() ? label('phone.find') + ' · ' + label('plusDownload', {size: downloadSize()}) : label('phone.find'));
    el('ios-find').disabled = working.has('phone');
    if (cableOpen && cableView?.state === 'installing') renderCable();
  }
  const showCodeIn = (id, svg, alt) => el(id).replaceChildren(picture(svg, alt));
  function goAndroid(step) {
    androidStep = step;
    if (step !== 1) stopCablePoll();
    else if (cableOpen && !cableBusy) startCablePoll();
    renderPhoneRoad();
    el('android-' + step).scrollIntoView({block: 'nearest', behavior: isReducedMotion() ? 'instant' : 'smooth'});
  }
  /** Both codes at once would confuse a camera, so each step shows its own. */
  function openAndroid() {
    androidStep = 1;
    return work('phone', async () => {
      const app = await ownApp();
      if (!app) throw fault('unknown_client');
      showCodeIn('android-get', app.install_qr, label('phone.getAlt', {app: app.name}));
      el('android-get').hidden = !app.install_qr;
      el('android-link').href = app.install_url;
      const reserve = Boolean(view.reserve?.count) && options().allow_public, ids = phoneKeys();
      const none = !ids.length && !reserve;
      el('android-code').hidden = el('android-secret').hidden = none;
      el('android-turn').hidden = true;
      write(el('android-how'), none ? label('phone.a2None') : label('phone.a2Hint', {more: quoted(label('phone.app.more')), own: quoted(label('own.mine'))}));
      write(el('android-done'), label(none ? 'phone.goOn' : 'phone.scanned'));
      if (none) return;
      const reply = await act('share', {ids, client: app.id, ...(reserve && {reserve: true})}), codes = list(reply.codes).length ? list(reply.codes) : [reply.qr_svg];
      if (!codes[0]) throw fault(list(reply.skipped)[0]?.code || 'unsupported_node');
      let at = 0;
      const turn = step => {
        at = (at + step + codes.length) % codes.length;
        const place = label('handoff.place', {number: at + 1, total: codes.length});
        showCodeIn('android-code', codes[at], codes.length > 1 ? place : label('phone.alt'));
        write(el('android-place'), place);
      };
      el('android-turn').hidden = codes.length < 2;
      el('android-back').onclick = () => turn(-1);
      el('android-forth').onclick = () => turn(1);
      turn(0);
    });
  }
  async function ownApp() {
    clients ??= list((await act('share.clients')).clients);
    return clients.find(isOwnApp);
  }
  /** Codes are keys, so nothing of them stays behind a closed panel. */
  function leavePhone() {
    closeCable();
    hideCode();
    forgetIos();
    homeDevices.leave();
    for (const id of ['android-code', 'android-get']) el(id).replaceChildren();
    road = '';
    renderPhoneRoad();
  }

  // ---- Install Android app over USB cable ----------------------------------------

  let cableOpen = false, cableTimer = null, cableBusy = false, cableConfirm = '', cableView = null, cableInflight = false;
  let cableRetryTimer = null;
  const cableErrKeys = new Set([
    'incompatible_update', 'insufficient_storage', 'downgrade_refused', 'device_policy_refused',
    'installation_cancelled', 'android_verification_failed', 'invalid_apk', 'android_install_refused',
    'installation_unconfirmed', 'device_changed', 'device_offline', 'primary_user_required',
    'unsupported_abi', 'unsupported_adb', 'adb_server_version_mismatch', 'adb_server_required',
    'adb_command_failed', 'android_tools_changed', 'package_state_unavailable',
    'retained_package_or_state_changed', 'signer_mismatch', 'apk_signature_failed',
    'altered', 'unverified', 'mirrors_failed', 'tool_timeout', 'confirm_expired', 'cancelled',
  ]);
  function cableReason(code) {
    return label('cable.err.' + (cableErrKeys.has(code) ? code : 'fallback'));
  }
  function stopCablePoll() {
    if (cableTimer) { clearInterval(cableTimer); cableTimer = null; }
    if (cableRetryTimer) { clearTimeout(cableRetryTimer); cableRetryTimer = null; }
  }
  function startCablePoll() {
    stopCablePoll();
    if (!cableOpen || cableBusy || document.hidden || road !== 'android' || androidStep !== 1) return;
    cableTimer = setInterval(pollCable, 2000);
  }
  function openCable() {
    if (cableOpen) return closeCable();
    cableOpen = true;
    cableView = null;
    cableConfirm = '';
    el('cable-card').hidden = false;
    el('cable-open').setAttribute('aria-expanded', 'true');
    renderCable();
    pollCable();
    startCablePoll();
  }
  function closeCable() {
    cableOpen = false;
    stopCablePoll();
    cableConfirm = '';
    if (!cableBusy) cableView = null;
    const card = el('cable-card'), btn = el('cable-open');
    if (card) card.hidden = true;
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }
  async function pollCable() {
    if (!cableOpen || cableBusy || cableInflight || document.hidden) return;
    cableInflight = true;
    try {
      const reply = await api('/api/unblock', {action: 'cable.status'}, {timeoutMs: 15000});
      if (!cableOpen || cableBusy) return;
      if (reply?.ok === true) {
        cableView = reply;
        cableConfirm = reply.state === 'ready' && typeof reply.confirm === 'string' ? reply.confirm : '';
      } else {
        cableView = {state: 'failed', code: reply?.code || 'tool_timeout'};
        cableConfirm = '';
      }
    } catch {
      if (!cableOpen || cableBusy) return;
      cableView = {state: 'failed', code: 'tool_timeout'};
      cableConfirm = '';
    } finally {
      cableInflight = false;
      if (cableOpen) renderCable();
    }
  }
  function cableStepAt(state) {
    if (state === 'no_phone') return 1;
    if (state === 'unauthorized') return 3;
    if (state === 'ready' || state === 'installing') return 4;
    if (state === 'done' || state === 'already_installed') return 5;
    return 0;
  }
  function renderCable() {
    const statusBox = el('cable-status'), stateText = el('cable-state-text');
    const adbLink = el('cable-adb-link'), fileHint = el('cable-file-hint');
    const installBtn = el('cable-install'), checkBtn = el('cable-check'), reminder = el('cable-reminder');
    if (!statusBox || !stateText) return;
    const info = cableView || {state: 'no_phone'};
    const state = info.state || 'no_phone';
    statusBox.dataset.state = state;
    const phone = info.model || label('cable.state.readyPhone');
    let text = '';
    if (state === 'no_adb') text = label('cable.state.no_adb');
    else if (state === 'no_phone') text = label('cable.state.no_phone');
    else if (state === 'unauthorized') text = label('cable.state.unauthorized');
    else if (state === 'multiple_phones') text = label('cable.state.multiple_phones', {count: info.count || 2});
    else if (state === 'android_too_old') text = label('cable.state.android_too_old', {android: info.android_version || '?'});
    else if (state === 'already_installed') text = label(info.newer ? 'cable.state.already_newer' : 'cable.state.already_installed', {version: info.version || ''});
    else if (state === 'ready') text = label(info.action === 'update' ? 'cable.state.ready_update' : 'cable.state.ready', {phone, version: info.version || ''});
    else if (state === 'installing') {
      const activeJob = jobs().findLast(item => item.action === 'cable.install' && item.state === 'running');
      const stage = activeJob?.done;
      text = label(stage >= 1 && stage <= 4 ? 'cable.state.stage' + stage : 'cable.state.installing');
    } else if (state === 'done') text = label(info.launched === false ? 'cable.state.done_open_manual' : 'cable.state.done');
    else text = label('cable.state.failed', {reason: cableReason(info.code)});
    write(stateText, text);
    if (info.download_url && state === 'no_adb') adbLink.href = info.download_url;
    adbLink.hidden = state !== 'no_adb';
    const current = cableStepAt(state);
    for (let step = 1; step <= 4; step++) {
      const row = el('cable-step-' + step);
      if (!row) continue;
      row.classList.toggle('ob-cable-current', current === step);
      row.classList.toggle('ob-cable-done', current > step);
    }
    const showFile = state === 'ready' && info.apk_name;
    fileHint.hidden = !showFile;
    if (showFile) write(fileHint, label('cable.fileHint', {file: info.apk_name, version: info.version || ''}));
    write(installBtn, label(info.action === 'update' && state === 'ready' ? 'cable.update' : 'cable.install'));
    installBtn.disabled = cableBusy || state !== 'ready' || !cableConfirm;
    checkBtn.disabled = cableBusy;
    reminder.hidden = state !== 'done';
  }
  async function runCableInstall() {
    if (cableBusy || !cableConfirm) return;
    const token = cableConfirm;
    cableBusy = true;
    cableConfirm = '';
    stopCablePoll();
    cableView = {...(cableView || {}), state: 'installing'};
    renderCable();
    try {
      const reply = await task('cable.install', {confirm: token});
      cableView = {state: 'done', version: reply?.version, launched: reply?.launched !== false};
    } catch (error) {
      cableView = {state: 'failed', code: error?.code || 'fallback'};
      if (cableOpen) {
        cableRetryTimer = setTimeout(() => { cableRetryTimer = null; if (cableOpen && !cableBusy) { pollCable(); startCablePoll(); } }, 3500);
      }
    } finally {
      cableBusy = false;
      if (cableOpen) renderCable();
    }
  }
  function forgetIos() {
    iosWay = '';
    el('ios-code').replaceChildren();
    el('ios-code').hidden = true;
    for (const id of ['ios-how', 'ios-place']) write(el(id), '');
  }
  function openIos(way) {
    forgetIos();
    iosWay = way;
    notice('phone');
    el('ios-risk').hidden = way !== 'free';
    el('ios-ask').hidden = way !== 'free' || Boolean(tools().feed?.running);
    renderPhoneRoad();
    el('ios-step').scrollIntoView({block: 'nearest', behavior: isReducedMotion() ? 'instant' : 'smooth'});
    if (way === 'key') return iosPage({ids: phoneKeys()});
    if (way === 'wifi') return iosWifi();
    if (tools().feed?.running) return iosPage({group: 'strangers', updates: true});
  }
  /** The page asks first in a network where strangers may look on. */
  async function inThisNetwork(name, fields, again) {
    try { return await act(name, fields); } catch (error) {
      if (error.code !== 'public_network') throw error;
      const why = error.reason.split(', ').filter(code => networkReasons.has(code)).map(code => label('handoff.why.' + code)).join(' ');
      notice('phone', {text: [why, label('handoff.publicRisk')].filter(Boolean).join(' '), buttons: [['handoff.publicAgree', again]]});
      return null;
    }
  }
  function iosPage(what, accepted = false) {
    return work('phone', async () => {
      const {clients: found} = await act('share.advise', {...(what.ids ? {ids: what.ids} : {group: what.group}), system: 'ios', ...storeCountry()});
      const app = list(found)[0];
      if (!app) throw fault('unsupported_by_client');
      const page = await inThisNetwork('share.page', {...what, client: app.id, minutes: 15, ...(accepted && {accept_public: true})}, () => iosPage(what, true));
      if (!page) return;
      showCodeIn('ios-code', page.qr_svg, label('phone.pageAlt'));
      el('ios-code').hidden = false;
      el('ios-ask').hidden = true;
      write(el('ios-how'), label('phone.iPage', {app: quoted(page.name || app.name)}));
      write(el('ios-place'), [label('phone.iSafari'), label('phone.iPlace', {address: page.address, code: page.code})].join(' '));
      await refresh();
    });
  }
  function iosFree() {
    return work('phone', async () => {
      await task('share.find', {consent: true});
      queueMicrotask(() => setTimeout(() => iosPage({group: 'strangers', updates: true})));
    });
  }
  function iosWifi(accepted = false) {
    if (session().phase !== 'connected') return connectFirst('phone.wifiFirst');
    return work('phone', async () => {
      const page = await inThisNetwork('share.wifi', accepted ? {accept_public: true} : {}, () => iosWifi(true));
      if (!page) return;
      codeFresh = false;
      showCodeIn('ios-code', page.qr_svg, label('phone.pageAlt'));
      el('ios-code').hidden = false;
      write(el('ios-how'), label('phone.iWifi'));
      write(el('ios-place'), label('phone.iAddress', {address: page.address}));
      await refresh();
    });
  }
  async function loadClients() {
    if (el('phone-app').options.length || turns.has('phone')) return;
    await look('phone', async () => {
      clients ??= list((await act('share.clients')).clients);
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
  // Of a pair only the second server is in the list, and a phone would come to it from the address of this home.
  const nearKey = () => guard?.paired() ? '' : session().current?.id;
  const workingKeys = () => nodes().filter(item => item.enabled !== false && item.last?.ok).map(item => item.id);
  function fillPhone() {
    const good = workingKeys();
    fillKeys(el('phone-key'), good.length > 1 ? [['*', label('phone.all', {count: good.length})]] : [],
      el('phone-key').value || nearKey() || nodes()[0]?.id);
    if (homeReady) {
      const empty = !el('phone-key').options.length;
      el('phone-key').closest('label').hidden = empty;
      el('phone-empty').hidden = !empty || !!(view.reserve?.count && options().allow_public && isOwnApp(chosenClient()));
      el('phone-run').hidden = !el('phone-empty').hidden;
    }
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
      el('phone-qr-stage').hidden = image.hidden;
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
      if (get) {
        const stage = node('div', 'ob-qr-stage');
        stage.append(picture(app.install_qr, label('phone.getAlt', {app: quoted(app.name)})));
        el('phone-get').replaceChildren(node('p', '', '1. ' + label('phone.get', {app: quoted(app.name)})), stage);
      } else el('phone-get').replaceChildren();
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
  /** A form begins with what was chosen the last time, read once when it is first seen. What is being typed stays. */
  const restored = new Set(), restoring = new Set();
  async function restoreForm(name, fill) {
    if (restored.has(name) || restoring.has(name)) return;
    restoring.add(name);
    let typed = false;
    const mark = () => { typed = true; };
    el(name + '-form').addEventListener('input', mark, {once: true});
    try {
      const {settings} = await act((name === 'help' ? 'sharing' : name) + '.saved');
      restored.add(name);
      if (settings && !typed) fill(settings);
    } catch { /* Retry when the form is opened again. */ } finally {
      el(name + '-form').removeEventListener('input', mark);
      restoring.delete(name);
    }
  }
  function fillHelp({limit_mb: limit, days, guests}) {
    for (const [name, value] of Object.entries({limit, days, guests})) if (Number(value) > 0) el('help-' + name).value = value;
  }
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
        [reply.meeting && label('homeexit.meetingOn', {host: reply.meeting}), computer.length && label('help.computer', {ports: computer.join(', ')}), router.length && label('help.router', {ports: router.join(', ')})].filter(Boolean).join(' '));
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
    const domain = el('own-domain').value.trim(), cover = el('own-cover').value.trim();
    return work('own', async () => {
      const host = el('own-host').value.trim(), port = Number(el('own-port').value);
      let key = el('own-host-key').value.trim(), fingerprint = '';
      if (!key) ({host_key: key, fingerprint} = await task('server.host_key', {host, ssh_port: port}));
      const reply = await task('server.preview', {host, user: el('own-user').value.trim(),
        ssh_port: port, identity: el('own-identity').value.trim(), host_key: key,
        ...(cover && {cover: siteName(cover) || cover}), ...(domain && {domain: siteName(domain) || domain}),
        hysteria: el('own-extra').checked});
      // A preview that outlived its request has lost the confirmation, which never enters the shared state.
      if (!reply.confirm) throw fault('timeout');
      ownConfirm = reply.confirm;
      if (reply.cover) el('own-cover').value = reply.cover;       // The one the application chose, for the next time.
      fingerprint = reply.fingerprint || fingerprint;
      write(el('own-compare'), fingerprint ? label('own.compare', {fingerprint}) : '');
      el('own-changes').replaceChildren(...changeRows(reply.details || reply.changes));
      el('own-review').hidden = false;
      el('own-install').focus({preventScroll: true});
    });
  }

  // The way from nothing: what to buy, the key for the order, the address. The page of the server does the rest.
  async function makeKey(line, command, lines, button) {
    const made = await act('server.create_key');
    forgetOwn();
    choices.reset();
    el('own-identity').value = made.path;
    el(line).textContent = made.public;
    el(command).textContent = made.command;
    el(lines).hidden = false;
    el(button).focus();
  }
  function renderBuy() {
    el('buy-guide').href = el('buy-sellers').href = typeof guideLink === 'function'
      ? guideLink('buy-own-vpn')
      : `https://proxyworkbench.com/start/buy-own-vpn${lang === 'en' ? '' : lang === 'zh' ? '.zh-CN' : '.' + lang}.html`;
  }
  async function setUpBought() {
    if (!el('own-identity').value.trim()) {
      notice('buy', {key: 'buy.needKey', tone: 'bad', buttons: [['buy.key', () => el('buy-key').click()], ['buy.hasKey', () => {
        for (const name of ['host', 'user']) el('own-' + name).value = el('buy-' + name).value.trim();
        notice('buy');
        openSection('own', 'own-identity');
      }]]});
      return el('buy-key').focus();
    }
    notice('buy');
    for (const name of ['host', 'user']) el('own-' + name).value = el('buy-' + name).value.trim();
    openSection('own');
    // The form is filled in already. What happens now stands below it, outside a small window.
    const look = id => el(id).scrollIntoView({block: 'nearest', behavior: 'instant'});
    if (choices.strong()) return choices.preview();
    const asked = previewOwn();
    look('own-message');
    await asked;
    look(ownConfirm ? 'own-review' : 'own-message');
  }

  // ---- Encrypted DNS: one switch, and nothing changes before the preview is confirmed ----

  let dns = null, dnsConfirm = '';
  function renderDns() {
    const state = dns?.state || 'off', toggle = el('dns-switch');
    // `waiting_for_user` belongs to a change that only the system settings can finish: until the profile
    // is installed nothing is on, and until it is removed nothing is off.
    const installing = state === 'waiting_for_user' && dns.removing === false;
    toggle.checked = ['on', 'partial', 'changed', 'waiting_for_user', 'working'].includes(state) && !installing;
    toggle.setAttribute('aria-busy', String(working.has('dns')));
    el('dns-restore').hidden = !['partial', 'changed', 'recovery'].includes(state) && !installing;
  }
  function closeDnsReview() {
    dnsConfirm = '';
    el('dns-review').hidden = true;
  }
  async function readDns(after = '') {
    dns = await task('dns.status');
    // The profile stays in use until the person removes it, also after a restart of the application.
    const removing = dns.removing ?? after === 'off';
    const key = {waiting_for_user: removing ? 'dns.removeInSettings' : 'dns.confirmInSettings', on: after === 'off' && 'dns.removeInSettings', partial: 'dns.partial', changed: 'dns.changed',
      recovery: 'dns.recovery'}[dns.state] || (after && 'dns.' + after);
    if (key) notice('dns', {key, tone: ['partial', 'changed', 'recovery'].includes(dns.state) ? 'bad' : dns.state === 'waiting_for_user' || key === 'dns.removeInSettings' ? '' : 'good'});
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
    if (entry || turns.has('entry')) return;
    await look('entry', async () => {
      entry = (await act('entry.state')).entry?.step || null;
      renderEntry();
    });
  }

  // ---- The app and keys for somebody without internet ----------------------------

  let handed = null, series = null, received = null;
  const networkReasons = new Set(['open_wifi', 'managed_network', 'large_network', 'marked_public']);
  /** A server of a stranger has no password that this person could change. */
  const givesOwn = () => givenKeys().some(id => nodes().find(item => item.id === id)?.source !== 'public');
  const givenKeys = () => {
    const choice = el('handoff-key').value;
    return choice === '*' ? workingKeys() : choice ? [choice] : [];
  };
  function fillHandoff() {
    const good = workingKeys();
    fillKeys(el('handoff-key'), [...(good.length ? [['*', label('phone.all', {count: good.length})]] : []), ['', label('handoff.noKeys')]],
      el('handoff-key').value || (good.length ? '*' : nearKey() || nodes()[0]?.id || ''));
  }
  function forgetHandoff() {
    handed = series = null;
    el('handoff-result').hidden = true;
    el('handoff-result').replaceChildren();
    el('handoff-public').hidden = true;
    el('handoff-public-agree').checked = false;
    el('handoff-public-run').disabled = true;
  }
  /** What the pages "Move to another computer" and "Remove everything" (leave.js) need from this one. */
  const leaveBridge = {act, task, work, look, notice, label, node, button, size, saveFile, copy,
    why: code => errorKeys.has(code) ? label(errorKeys.get(code)) : '',
    receive: () => openFile('move.open')};
  function openFile(title = 'receive.title') {
    opening = title;
    openSection('receive', 'receive-file');
  }
  /** Fetch the chosen installers. Files that were already checked stay in place for the next time. */
  async function installers() {
    const paths = [];
    for (const box of el('handoff-apps').querySelectorAll('input:checked')) {
      paths.push((await task('handoff.download', {name: box.value.replace('{v}', PRODUCT_VERSION)})).path);
    }
    return paths;
  }
  function secretLine(password, area = 'handoff') {
    const box = node('div', 'ob-copy');
    box.append(node('span', '', label('handoff.password')), node('code', '', password), button('copy', () => copy(area, password), 'button light compact'));
    return [box, node('div', 'ob-risk', label('handoff.passwordHint'))];
  }
  // ---- One-click travel kit before a trip ----------------------------------------

  let tripkitPlan = null, tripkitSeq = 0;
  function fillTripkitCountries() {
    const select = el('tripkit-country');
    if (!select) return;
    const chosen = select.value;
    const sorted = [...COUNTRIES_LIST].sort((a, b) => getCountryName(a.code).localeCompare(getCountryName(b.code), lang));
    const empty = node('option', '', label('tripkit.chooseCountry'));
    empty.value = '';
    select.replaceChildren(empty, ...sorted.map(item => {
      const option = node('option', '', getCountryName(item.code));
      option.value = item.code;
      return option;
    }));
    if (chosen && sorted.some(item => item.code === chosen)) select.value = chosen;
  }
  function tripkitSelection() {
    const apps = el('tripkit-apps');
    return {
      country: el('tripkit-country').value,
      format: el('tripkit-format').value || 'zip',
      platforms: apps ? [...apps.querySelectorAll('input:checked')].map(box => box.value) : [],
      iphone: Boolean(el('tripkit-iphone')?.checked),
      language: lang,
    };
  }
  function tripkitPlatformName(id) {
    const box = el('tripkit-apps')?.querySelector(`input[value="${id}"]`);
    return box?.parentElement?.querySelector('span')?.textContent || id;
  }
  function tripkitItemName(item) {
    if (item.kind === 'servers') return label('tripkit.item.servers');
    if (item.kind === 'iphone') return label('tripkit.item.iphone');
    if (item.kind === 'memo') return label('tripkit.item.memo');
    if (item.kind === 'installer') return tripkitPlatformName(item.platform || item.name);
    return item.name;
  }
  function forgetTripkit() {
    tripkitSeq += 1;
    tripkitPlan = null;
    if (!el('tripkit-review')) return;
    el('tripkit-review').hidden = true;
    el('tripkit-build').disabled = true;
    el('tripkit-items').replaceChildren();
    el('tripkit-result').hidden = true;
    el('tripkit-result').replaceChildren();
  }
  function previewTripkit() {
    forgetTripkit();
    const params = tripkitSelection();
    if (!params.country) {
      notice('tripkit', {key: 'tripkit.err.invalidCountry', tone: 'bad'});
      el('tripkit-country').focus();
      return;
    }
    const seq = tripkitSeq;
    return work('tripkit', async () => {
      const plan = await task('tripkit.plan', params);
      if (seq !== tripkitSeq) return;
      tripkitPlan = params;
      write(el('tripkit-summary'), label('tripkit.summary', {
        total: size(plan.total_bytes),
        download: size(plan.download_bytes),
        kind: label(plan.exact ? 'tripkit.exact' : 'tripkit.estimate'),
      }));
      el('tripkit-items').replaceChildren(...list(plan.items).map(item => {
        const row = node('li', '');
        row.append(node('bdi', '', tripkitItemName(item)), ' · ', node('bdi', '', size(item.bytes)));
        if (item.cached) row.append(' · ', node('bdi', '', label('tripkit.cached')));
        return row;
      }));
      const checksText = String(plan.verification || '').startsWith('pwpack')
        ? label('tripkit.checksPack') : label('tripkit.checksOnline');
      write(el('tripkit-checks'), label('tripkit.checks', {checks: checksText}));
      el('tripkit-review').hidden = false;
      el('tripkit-build').disabled = false;
      el('tripkit-build').focus({preventScroll: true});
    });
  }
  function buildTripkit() {
    if (!tripkitPlan) return;
    const params = {...tripkitPlan, consent: true};
    const seq = tripkitSeq;
    return work('tripkit', async () => {
      const made = await task('tripkit.build', params);
      if (seq !== tripkitSeq) return;
      tripkitPlan = null;
      el('tripkit-review').hidden = true;
      el('tripkit-build').disabled = true;
      el('tripkit-result').replaceChildren(
        node('p', '', label('tripkit.ready', {
          size: size(made.size),
          servers: made.servers || 0,
          countryCount: made.country_servers || 0,
          country: getCountryName(made.country || params.country),
        })),
        copyPath(made.path, true, 'tripkit'),
        ...(params.iphone && made.has_iphone === false ? [node('p', 'hint', label('tripkit.iphoneSkipped'))] : []),
        ...(made.memo ? [node('p', 'hint', label('tripkit.memoHint', {memo: made.memo}))] : []),
        ...(made.password ? secretLine(made.password, 'tripkit') : []),
      );
      el('tripkit-result').hidden = false;
    });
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
      // The installers bring the component along, so the receiver connects for the first time without any download.
      const made = await task('handoff.create', {ids, files, ...(givesReserve() && {reserve: true})});
      const skippedCount = Array.isArray(made.skipped) ? made.skipped.length : Number(made.skipped) || 0;
      showHandoff(node('p', '', label('handoff.fileReady', {size: size(made.size)})), copyPath(made.path, true),
        ...(skippedCount > 0 ? [node('p', 'hint', label('handoff.skipped', {count: skippedCount}))] : []),
        ...(made.password ? secretLine(made.password) : []));
    });
  }
  function copyPath(path, onDisk = false, area = 'handoff') {
    const box = node('div', 'ob-copy'), text = node('code', '', path);
    text.dir = 'ltr';
    box.append(text, button('copy', () => copy(area, path), 'button light compact'));
    if (onDisk) box.append(button('reveal', () => work(area, () => reveal(path)), 'button light compact'));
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
        const pageSkipped = Array.isArray(page.skipped) ? page.skipped.length : Number(page.skipped) || 0;
        showHandoff(node('p', '', label('handoff.wifiStep')), picture(page.qr_svg, label('handoff.wifiAlt')), copyPath(page.address),
          ...(pageSkipped > 0 ? [node('p', 'hint', label('handoff.skipped', {count: pageSkipped}))] : []),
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
      const codesSkipped = Array.isArray(made.skipped) ? made.skipped.length : Number(made.skipped) || 0;
      showHandoff(node('p', '', label('handoff.codesStep')), place, holder, controls,
        ...(codesSkipped > 0 ? [node('p', 'hint', label('handoff.skipped', {count: codesSkipped}))] : []),
        ...(made.password ? secretLine(made.password) : []));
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
      const fileList = list(found.files);
      if (found.moving && !found.expired) return askMine(found.moving);
      if (!fileList.length && !found.expired) {
        const kept = await task('handoff.open', {upload, ...(password && {password}), keep: true});
        received = null;
        el('receive-result').hidden = true;
        el('receive-file').value = '';
        notice('receive', {key: 'keysReady', values: {count: kept.added || 0}, also: kept.reserve ? () => ['receive.reserve', {count: kept.reserve}] : null, tone: 'good',
          buttons: kept.added ? [connectButton()] : []});
        return;
      }
      const files = node('ul'), odd = fileList.filter(item => !item.verified);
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
  /** A file with settings is from another computer. Only the person knows whose it is. */
  function askMine(inside) {
    const row = node('div', 'ob-actions');
    row.append(button('receive.mineYes', () => keepMoved(true), 'button primary'), button('receive.mineNo', () => keepMoved(false)));
    el('receive-result').replaceChildren(node('h3', '', label('receive.mineTitle')), node('p', '', label('receive.mineText', inside)),
      node('p', 'hint', label('receive.mineRisk')), row);
    el('receive-result').hidden = false;
    row.firstChild.focus({preventScroll: true});
    el('receive-result').scrollIntoView({block: 'nearest', behavior: 'instant'});
  }
  function keepMoved(mine) {
    return work('receive', async () => {
      const {upload, password} = received;
      const kept = await task('handoff.open', {upload, ...(password && {password}), keep: true, ...(mine && {mine: true})}), moved = kept.moved;
      received = null;
      el('receive-result').hidden = true;
      el('receive-file').value = '';
      const more = [moved?.proxies_in_list > 0 && ['receive.movedList', {count: moved.proxies_in_list}], list(moved?.kept).length && ['receive.movedKept'],
        moved?.rented && ['receive.movedKey']].filter(Boolean);
      notice('receive', {key: moved ? 'receive.moved' : 'keysReady', values: moved || {count: kept.added || 0}, tone: 'good',
        ...(more.length && {lines: () => more.map(([key, values]) => node('li', '', label(key, values)))}), buttons: nodes().length ? [connectButton()] : []});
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
    const known = done.state === 'same_ip' ? 'unchanged' : done.state;      // A modem has its own word for it.
    const state = changeStates.has(known) ? known : 'unverified';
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
        try {       // The record knows its own place. The form above may name another provider.
          const results = list((await task('cloud.recover', {provider: row.provider, ...(row.place && {place: row.place})})).results);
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
      if (!el('turn-node').value) throw fault('turn_needs_udp_node');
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
    // Only what the service takes here: streams of TCP inside DNS, and datagrams of UDP through a call server.
    if (opened('tunnel')) fillKeys(el('tunnel-node'), [['', label('tunnel.noKey')]], undefined, item => viaTcp(item) && !/kcp$/.test(item.transport));
    if (opened('turn')) fillKeys(el('turn-node'), [], el('turn-node').value || session().current?.id, item => ['wireguard', 'hysteria2', 'tuic'].includes(item.kind));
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
  function fillBridge({capacity, hours, daily_mb: daily, on_battery: battery, on_metered: metered}) {
    const [from = '', to = ''] = String(hours || '').split('-');
    for (const [name, value] of Object.entries({capacity, daily: daily || '', from, to})) el('volunteer-' + name).value = value;
    el('volunteer-battery').checked = battery === true;
    el('volunteer-metered').checked = metered === true;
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
    if (el('volunteer-get')) el('volunteer-get').hidden = on || Boolean(savedPath('volunteer')) || Boolean(el('volunteer-program').value.trim());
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
    country.value = chosen;             // A language is no country, and a wrong one would go into the table of everybody.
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
    if (reportChoices || turns.has('report')) return;
    await look('report', async () => {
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
    if (el('log-empty-actions')) el('log-empty-actions').hidden = events.length > 0;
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
    choices.render();
    renderRoutes();
    renderRules();
    renderNetworks();
    renderAvoid();
    renderKeys();
    renderTools();
    renderPrograms();
    renderBridge();
    renderSaved();
    renderProxies();
    renderReserve();
    renderMust();
    el('main-actions').hidden = [...el('main-actions').children].every(item => item.hidden);
    if (sheet === 'countries') renderCountries();
    if (sheet === 'country') renderCountrySheet();
    if (sheet === 'how') renderHow();
    renderNowLines();
    pollNow();
    if (sheet === 'ai') renderAi();
    if (sheet === 'guard') guard.render();
    if (sheet === 'check') window.pwbCheck?.draw();
    if (sheet === 'more-keys') renderOwn();
    if (sheet === 'wg-conf') renderWgConf();
    renderBuy();
    homeDevices.renderTile();
    if (opened('phone')) {
      fillPhone();
      renderPhoneRoad();
    }
    if (opened('handoff')) {
      fillHandoff();
      el('handoff-stays').hidden = !givesOwn();     // Said at that moment: a server that was given cannot be taken back.
    }
    renderPageState();
    renderDns();
    const current = session().current;
    write(el('ip-now'), bypassing() ? label('ip.own') : running() && current ? label('ip.now', {name: quoted(routeName(current))}) : running() ? '' : label('firstrun.ipNeedConnect'));
    if (el('ip-connect')) el('ip-connect').hidden = running() || bypassing();
    renderLog();
    window.renderOwnProxies?.({view, nodes: nodes(), act: task, work, copy, needComponent});
    window.pwbVault?.sync(view, leaveBridge);
    for (const card of cards) card.render();
    for (const name of ['main', 'wg-conf', 'routes', 'keys', 'why', 'desync', 'tg', 'invite', 'tor', 'warp', 'public', 'own', 'buy', 'phone', 'help', 'homeexit', 'ip', 'entry', 'entry-help', 'dns',
      'handoff', 'receive', 'report', 'mobile', 'modem', 'cloud', 'tunnel', 'tunnel-plan', 'turn', 'psiphon', 'volunteer', 'proxies', 'must', 'mine-proxy', 'reserve', 'move', 'vault', 'undo', 'ports', 'guard', 'country', 'pause']) {
      el(name + '-message').parentElement.toggleAttribute('data-ob-busy', turns.has(name));
    }
  }

  // ---- Events -----------------------------------------------------------------

  const click = (id, run) => el(id).addEventListener('click', run);
  const submit = (id, run) => el(id).addEventListener('submit', event => {
    event.preventDefault();
    run();
  });
  function updatePasteBadge() {
    const raw = el('text').value.trim(), badge = el('paste-found');
    if (!raw) { badge.hidden = true; write(badge, ''); return; }
    const lines = raw.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
    let kind = '';
    if (lines.some(l => /^(vless|vmess|trojan|ss|ssr|hysteria2?|tuic|wireguard|snell|ssh|mieru|anytls|tt|vpn):\/\//i.test(l))) kind = 'paste.key';
    else if (lines.some(isSubscription)) kind = 'paste.sub';
    else if (lines.some(l => /:\d{2,5}\b/.test(l))) kind = 'paste.proxy';
    // Short and new names of keys have a port like a proxy. The same list as in server-qr.js.
    if (lines.some(l => /^((?:hysteria2|hy2)(?:\+realm(?:\+http)?)?|wg|awg|amneziawg|naive(?:\+(?:https|quic))?|anytls|mierus):\/\//i.test(l))) kind = 'paste.key';
    badge.hidden = !kind;
    write(badge, kind ? label(kind) : '');
  }
  el('text').addEventListener('input', updatePasteBadge);
  const stopQr = setupServerQr(el, isSubscription);
  const choices = setupNetworkChoices({el, click, node, task, work, notice, copy, picture, siteName, forgetOwn, label, jobs,
    dirty: () => routesDirty, ownBusy: () => working.has('own')});
  const networkUi = setupNetworkUi(refresh);
  const gameUi = setupGameUi(refresh);
  click('add-server', openAdd);
  click('add-only', () => { addConnectMode = false; work('main', () => submitKeys()); });
  submit('add', () => {
    const shouldConnect = !running() && (homeReady || Boolean(view?.core?.installed)) && !addConnectMode;
    addConnectMode = false;
    work('main', async () => {
      const ok = await submitKeys(), proxies = freshProxies;
      if (ok !== true) return;
      // Proxies alone are worth a look first: then the reason is exact, and nothing is switched on in vain.
      // With a server of another kind beside them the connection goes on, whatever the look has found.
      const alone = nodes().filter(item => item.source !== 'public').every(item => proxyKinds.has(item.kind));
      if (proxies && !await checkProxies(proxies, 'main') && alone) return;
      if (!shouldConnect || !enabledKeys().length) return;
      if (homeReady && sheet === 'more-keys') goTo('', false, true);
      // The pasted line is the newer choice. With a country from before, a stranger's server there would take its place.
      await connect({country: ''}, true);
    });
  });
  submit('core-file-form', installFromFile);
  submit('invite-form', () => work('invite', () => submitKeys('invite-text', 'invite')));
  click('mine-use', useOwnProxies);
  submit('mine-form', () => work('mine-proxy', () => submitKeys('mine-text', 'mine-proxy')));
  click('no-key', () => openSection('free'));
  click('wg-conf-pick', () => el('wg-conf-file').click());
  el('wg-conf-file').addEventListener('change', () => {
    const files = el('wg-conf-file').files;
    inspectWgFile(files ? [...files] : []);
  });
  for (const zoneId of ['wg-conf-drop', 'wg-conf-preview']) {
    const zone = el(zoneId);
    for (const kind of ['dragenter', 'dragover']) {
      zone.addEventListener(kind, event => {
        event.preventDefault();
        zone.classList.add('ob-wg-drop-over');
      });
    }
    zone.addEventListener('dragleave', event => {
      if (!zone.contains(event.relatedTarget)) zone.classList.remove('ob-wg-drop-over');
    });
    zone.addEventListener('drop', event => {
      event.preventDefault();
      zone.classList.remove('ob-wg-drop-over');
      const files = event.dataTransfer?.files;
      if (!files || !files.length) return;
      inspectWgFile([...files]);
    });
  }
  click('wg-conf-connect', () => saveWgConf(true));
  click('wg-conf-add-only', () => saveWgConf(false));
  click('wg-conf-other', () => { clearWgConf(true); notice('wg-conf'); el('wg-conf-file').click(); });
  for (const id of ['have-file', 'invite-file', 'own-open', 'own-file']) click(id, () => openFile());
  click('connect', () => mainButton());
  const alsoWarp = () => withWarp ? {use_warp: el('find-warp').checked} : {};
  click('find-agree', () => findWay(true, {use_tor: true, ...alsoWarp()}));
  click('find-private', () => findWay(false, {use_tor: false, ...alsoWarp()}));
  click('help-more', () => askStrangers(options().allow_public, true));
  click('find-cancel', closeConsent);
  click('help-fastest', () => chooseCountry('', false));
  // For this connection only: the settings of the person stay as they are.
  click('torrents-run', () => connect({device: true, system_proxy: true, kill_switch: true, hide_address: true, allow_public: false, mode: 'all',
    strategy: 'auto', chain: [], use_desync: false, country: '', remember: false}));
  click('calls-other', async () => {
    const before = session().current?.id || '';
    try { await task('calls.server'); } catch (error) {
      if (error.code === 'no_calls_server') callsNone = session().current?.id || before;
      else if (error.code !== 'cancelled') report('main', error);
    }
    render();
  });
  click('past-fix', () => el('past-fix').dataset.fix === 'firstrun.openGateway' ? showTab('gateway') : el(el('past-fix').dataset.fix === 'check.whole' ? 'device-switch' : 'whole').click());
  click('scope-whole', () => el('device-switch').click());
  click('open-anyway', () => work('main', async () => {
    stopping = true;
    try { await act('stop'); } catch (error) { stopping = false; throw error; }
  }));
  el('hide').addEventListener('change', showKill);
  el('kill').addEventListener('change', () => { el('kill').dataset.own = el('kill').checked ? 'yes' : ''; });
  click('again', () => el('again').dataset.clock ? openClock() : view?.recovery || view?.dns_recovery ? recover() : guard?.level() === 'sealed' && auto().code === 'terms_required' ? goTo('warp', false, true) : findsWay() ? openAuto() : connect({}, true));
  click('device-switch', async () => {
    if (inWays && running()) goTo('', false);             // What happens now, and what the system answers, stands beside the button.
    deviceBefore = options().device === true;
    deviceAsked = (running() ? session() : options()).device !== true;
    await work('main', () => apply({device: deviceAsked, ...(!deviceAsked && {system_proxy: true})}));
    deviceAsked = deviceBefore = null;
    render();
  });
  el('autostart').addEventListener('change', toggleAutostart);
  el('networks-on').addEventListener('change', () => saveNetworks('strange_on', el('networks-on').checked));
  el('networks-home').addEventListener('change', () => saveNetworks('home_off', el('networks-home').checked));
  click('networks-mine', markNetwork);
  click('tip-autostart', async () => {
    el('autostart').checked = true;
    await toggleAutostart();
    tipSaved = desktopInfo?.autostart?.enabled === true;
    render();
  });
  click('tip-close', () => {
    newcomer = false;
    render();
    el('connect').focus({preventScroll: true});
  });
  for (const name of ['android', 'ios', 'tv', 'router']) click('phone-os-' + name, () => takeRoad(name));
  click('ios-more', () => iosWifi());
  click('android-next', () => goAndroid(2));
  click('android-done', () => goAndroid(3));
  click('cable-open', openCable);
  click('cable-close', closeCable);
  click('cable-install', runCableInstall);
  click('cable-check', () => { if (!cableBusy) { pollCable(); startCablePoll(); } });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stopCablePoll();
    else if (cableOpen && !cableBusy && road === 'android' && androidStep === 1) { pollCable(); startCablePoll(); }
  });
  for (const step of [1, 2, 3]) el('android-' + step).querySelector('h3').addEventListener('click', () => goAndroid(step));
  for (const way of ['key', 'free', 'wifi']) click('ios-' + way, () => openIos(way));
  click('country-fastest', () => chooseCountry('', false));
  el('country-find').addEventListener('input', renderCountries);
  // The browser keeps Escape for a search field. With words in it Escape clears them, without words it closes the panel.
  el('country-find').addEventListener('keydown', event => {
    if (event.key !== 'Escape' || event.isComposing) return;
    event.preventDefault();
    if (!event.target.value) return closePanel();
    event.target.value = '';
    renderCountries();
  });
  click('ai-run', connectAi);
  click('ai-check', () => work('ai', async () => { aiResult = await task('sites.check', {sites: [...aiChosen]}); }).then(renderAi));
  click('ios-find', iosFree);
  click('ios-other', () => {
    forgetIos();
    notice('phone');
    if (el('ios-legacy')) el('ios-legacy').open = true;
    renderPhoneRoad();
  });
  click('ios-stop', () => work('phone', async () => {
    await act('share.updates_stop');
    forgetIos();
  }));
  window.addEventListener('online', () => { if (view) render(); });
  window.addEventListener('offline', () => { if (view) render(); });
  click('cancel', () => mainButton());
  click('review', event => {
    const action = el('review').dataset.action;
    if (!action) return;
    event.stopPropagation();
    if (action === 'programs') {
      openSection('routes', 'programs-add');
      return;
    }
    if (action === 'programs-device') return void work('main', () => connect({device: true}, true));
    if (action === 'work-sites') {
      openSection('routes');
      el('routes-form').elements['ob-mode'].value = 'except';
      routesDirty = true;
      if (event.target !== el('set-agree')) el('set-agree').checked = false;
      sets.show();
      return void el('direct').focus();
    }
    el(action).click();
  });
  click('hide-address', hideAddress);
  click('own-key', openAdd);
  click('own-proxy', () => openSection('mine-proxy', 'mine-text'));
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
  click('site-country-add', addSiteCountry);
  el('site-country-host')?.addEventListener('keydown', event => {
    if (event.key === 'Enter') {
      event.preventDefault();
      addSiteCountry();
    }
  });
  click('programs-add', addProgram);
  click('programs-turn-device', turnOnDeviceForPrograms);
  el('programs-mode').addEventListener('change', event => {
    if (event.target?.name === 'ob-apps-mode') saveAppsMode(event.target.value);
  });
  click('ads', switchAds);
  click('avoid-done', () => history.state?.obParent ? history.back() : closePanel());
  el('avoid-find').addEventListener('input', renderAvoid);
  el('routes-form').addEventListener('input', event => {
    if (event.target?.name === 'ob-apps-mode' || event.target?.closest('#ob-networks') || event.target?.closest('#ob-site-countries') ||
        event.target?.closest('#ob-first-way')) return;     // Saved at once.
    routesDirty = true;
    notice('routes');
    if (event.target !== el('set-agree')) el('set-agree').checked = false;
    sets.show();
  });
  click('test-all', () => work('keys', () => task('test'), 'test'));
  click('auto', () => work('keys', async () => {
    if (session().selected) await act('select', {id: 'auto'});
    if (options().strategy === 'manual' || session().strategy === 'manual') await apply({strategy: 'auto'});
  }));
  click('remove-bad', () => {
    const ids = nodes().filter(item => item.last && !item.last.ok).map(item => item.id);
    if (ids.length) removeServers('keys', {ids}, label('keys.removeMany', {count: ids.length}));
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
  el('repair-code').addEventListener('input', repairAdvice);
  el('repair-port').addEventListener('input', () => showRepair(null));
  el('repair-choices').addEventListener('change', enableRepair);
  for (const mode of ['inspect', 'apply', 'undo']) click('repair-' + mode, () => runRepair(mode));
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
  click('proxies-copy', () => copyAddresses('found', 'proxies'));
  click('mine-copy', () => copyAddresses('own', 'mine-proxy'));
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
  click('tg-copy', () => work('tg', async () => {
    await telegramAddress();
    await copy('tg', telegramLink);
  }));
  click('tg-stop', () => work('tg', async () => {
    await act('telegram.stop');
    telegramLink = '';
  }));
  submit('tor-form', () => work('tor', async () => {
    const country = el('tor-country').value, bridges = el('tor-bridges').value.trim();
    await act('tor.start', {...(country && {country}), ...(bridges && {bridges})});
    el('tor-bridges').value = '';
  }));
  click('tor-get', () => work('tor', () => task('tor.install')));
  click('tor-stop', () => work('tor', () => act('tor.stop')));
  el('warp-agree').addEventListener('change', () => {
    const agreed = el('warp-agree').checked;
    el('warp-run').disabled = !agreed;
    el('warp-accept').disabled = !agreed;
  });
  click('warp-accept', () => work('warp', async () => {
    if (!el('warp-agree').checked) return;
    await act('save_options', {use_warp: true});
    if (!options().allow_public && (view?.shield?.own || 0) < 1) {
      hiding = false;
      return askStrangers();
    }
    goTo('', false, true);
    return startAnew(() => findWay(options().allow_public));
  }));
  click('warp-rereg', () => work('warp', async () => {
    await task('warp.reregister', {accept_terms: true});
    notice('warp', {key: 'seal.reregistered', tone: 'good', buttons: [connectButton()]});
  }));
  click('warp-run', () => work('warp', async () => {
    // While the address is to stay hidden, the registration is kept for sealed protection and no server joins the list.
    const {id} = await task('warp.register', {accept_terms: true});
    notice('warp', id ? {key: 'keyReady', tone: 'good', buttons: [connectButton()]} : {key: 'warp.kept', tone: 'good'});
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
    if (ids.length) removeServers('public', {ids}, label('keys.removeMany', {count: ids.length}));
  });
  submit('phone-form', showCode);
  el('phone-app').addEventListener('change', () => {
    clientChanged();
    if (homeReady) fillPhone();
  });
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
  submit('own-form', () => choices.strong() ? choices.preview() : previewOwn());
  el('own-form').addEventListener('input', forgetOwn);
  click('server-key', () => work('own', () => makeKey('server-key-line', 'server-key-command', 'server-key-lines', 'server-key-copy')));
  click('buy-key', () => work('buy', () => makeKey('buy-line', 'buy-command', 'buy-lines', 'buy-copy')));
  click('buy-copy', () => copy('buy', el('buy-line').textContent));
  click('buy-command-copy', () => copy('buy', el('buy-command').textContent));
  submit('buy-form', setUpBought);
  click('server-key-copy', () => copy('own', el('server-key-line').textContent));
  click('server-command-copy', () => copy('own', el('server-key-command').textContent));
  click('own-compare-copy', () => copy('own', el('own-compare-command').textContent));
  click('own-install', () => work('own', async () => {
    const result = await task('server.install', {confirm: ownConfirm});
    forgetOwn();
    // The firewall of the hosting company stands before the server, and only the person can open it.
    const shut = result.outside?.ok === false && ['port_closed', 'no_answer'].includes(result.outside.code);
    notice('own', {...(shut ? {key: 'own.shut', values: {ports: list(result.ports).join(', ')}} :
      {key: 'keysReady', values: {count: result.nodes || 0}, tone: 'good'}), buttons: [connectButton(), ['own.phone', () => {
        openSection('phone', 'phone-app');
        // The code is for the server that was just set up, not for the one of somebody else that stood there before.
        const made = nodes().find(item => list(result.ids).includes(item.id));
        if (made) { fillPhone(); el('phone-key').value = made.id; }
      }]]});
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
  el('volunteer-form').addEventListener('input', () => {
    forgetBridge();
    if (el('volunteer-get')) {
      const bridge = tools().volunteer || {}, on = bridge.running === true || bridge.enabled === true;
      el('volunteer-get').hidden = on || Boolean(savedPath('volunteer')) || Boolean(el('volunteer-program').value.trim());
    }
  });
  el('volunteer-agree').addEventListener('change', () => { el('volunteer-run').disabled = !el('volunteer-agree').checked; });
  click('volunteer-run', startBridge);
  click('volunteer-stop', () => work('volunteer', () => task('volunteer.stop')));
  if (el('keys-empty-connect')) click('keys-empty-connect', () => { showState(); });
  if (el('log-empty-connect')) click('log-empty-connect', () => { showState(); });
  if (el('ip-connect')) click('ip-connect', () => { showState(); });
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
  el('handoff-key').addEventListener('change', () => { el('handoff-stays').hidden = !givesOwn(); });
  if (el('tripkit-form')) {
    submit('tripkit-form', previewTripkit);
    el('tripkit-form').addEventListener('change', forgetTripkit);
    click('tripkit-build', buildTripkit);
    fillTripkitCountries();
  }
  for (const choice of page.querySelectorAll('[data-ob-days]')) choice.addEventListener('click', () => {
    el('help-days').value = choice.dataset.obDays;
    el('help-days').dispatchEvent(new Event('input', {bubbles: true}));
    forgetHelp();
  });
  submit('report-form', previewReport);
  el('report-form').addEventListener('change', event => {
    forgetReport();
    if (event.target === el('report-country')) fillOperators();
  });
  click('report-save', () => reportText?.file && saveFile(reportText.file));
  click('report-copy', () => reportText && copy('report', reportText.text));
  click('problem', () => {
    const {code, reason} = session(), codes = [...safeCodes(auto().code), ...safeCodes(code, ...String(reason || '').split(/[\s,]+/)), ...safeCodes(...String(notices.get('main')?.code || '').split(/[\s,·]+/))];
    reportProblem('main', ...(codes.length ? codes : ['unknown_error']), {pressed: 'connect'});
  });
  click('report-qr', () => {
    const image = el('report-image'), svg = reportText?.qr?.svg;
    if (typeof svg !== 'string' || !/^\s*<(svg|\?xml)/.test(svg)) return;
    image.alt = label('report.title');
    image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    image.hidden = false;
  });
  // What a row needs is read when it is first seen, whichever of the two folds was opened last.
  const loaders = {cloud: () => cloudSeen || loadCloud(), 'mine-proxy': () => loadOwnProxies(), psiphon: async () => {
      // The service looks for one program at a time.
      await findProgram('psiphon-program', 'psiphon');
      await findProgram('psiphon-config', 'psiphon_config');
    },
    tunnel: () => findProgram('tunnel-program', 'tunnel'), volunteer: () => { restoreForm('volunteer', fillBridge); return findProgram('volunteer-program', 'volunteer'); }, help: () => restoreForm('help', fillHelp), 'phone-other': loadClients, countries: loadCountries, ai: loadAi, check: () => window.pwbCheck?.open(lineBridge), entry: loadEntry, report: loadReport, dns: () => dns || working.has('dns') || work('dns', readDns), move: () => window.pwbLeave?.move(leaveBridge), vault: () => window.pwbVault?.open(leaveBridge), undo: () => window.pwbLeave?.undo(leaveBridge)};
  for (const row of page.querySelectorAll('details.ob-group, details.ob-section, details.ob-fold, #ob-phone-other')) {
    row.addEventListener('toggle', () => {
      if (!opened('phone')) hideCode();
      if (!opened('handoff')) forgetHandoff();
      render();
      for (const [id, load] of Object.entries(loaders)) if (opened(id)) load();
    });
  }
  document.addEventListener('pwb:tab', () => {
    if (homeReady && currentTab !== 'unblock') {
      consent.hidden = true;
      if (sheet || inWays) goTo('', false, true);
    }
    if (present()) {
      restorePlace();
      return refresh();
    }
    syncLens();
    clearTimeout(timer);
    connTimer?.pause();
    hideCode();
    forgetHandoff();
    forgetReport();
    homepc.clear();
    for (const card of cards) card.leave?.();
  });
  document.addEventListener('visibilitychange', () => {
    syncLens();
    if (present()) refresh();
    else clearTimeout(timer);
  });
  document.addEventListener('pwb:language', () => {
    for (const card of cards) card.language?.();
    rows.clear();
    subscriptionSignature = '';
    clients = null;
    ownRows = null;
    countries();
    for (const [area, content] of notices) notice(area, content);
    renderFinding();
    repairAdvice();
    showRepair(repairPlan);
    renderEntry();
    fillReport();
    forgetHandoff();
    fillTripkitCountries();
    forgetTripkit();
    closeDnsReview();
    render();
    if (sheet) write(el('panel-title'), titleOf(sheet));
    if (sheet === 'more-keys') loadOwnProxies();
    if (sheet === 'wg-conf') renderWgConf();
    updatePasteBadge();
    if (opened('phone-other')) loadClients();
  });
  // ---- Cards of other files -----------------------------------------------------
  // Each is made once and answers with an object:
  //   render()    after every state, about every two seconds: it writes only what has changed;
  //   language()  another language was chosen; leave() another tab was opened. Both are optional.
  // On the first screen put it beside the slot (`slot(name).before(card)`): the styles there look at direct children.
  // `part(name)` is the element with `data-ob-part` of its own HTML file, `slot(name)` the empty place #ob-slot-<name> on
  // the page. A page of its own is a `<details class="card ob-group" id="ob-<name>" data-ob-sheet hidden>` with a title in
  // `summary b`. It has to be in `el('panel-body')` when the function returns. Any button with `data-ob-open="<name>"` opens it.
  const kit = {el, label, node, button, write, picture, notice, report, fault, act, task, look, work, copy, saveFile, send, refresh, openSection, goTo,
    openAdd, connect, siteName, siteNames, quoted, countryName, routeName, day, moment, size, span, speed, list, opened,
    part: name => document.querySelector(`[data-ob-part="${name}"]`), slot: name => el('slot-' + name), paused, clockTime,
    state: () => view, session, options, nodes, tools, jobs, running, auto, busy: area => working.has(area)};
  Object.assign(kit, {putFlag, withSize, place: () => sheet, connectAdded: connectAddedWg, clearConf: () => clearWgConf(true)});
  const desk = createDeskControls(kit);
  // By name: a card that is not in this build must not take the whole page with it.
  cards.push(desk, ...['createStayAllowed', 'createSiteDoctor', 'createHealthPage', 'createHomeGateway', 'createOpenKit',
    'createOpenLink', 'createUsual', 'createAsked', 'createSessionEnd']
    .map(name => window[name]?.(kit)).filter(Boolean));
  trayIcon = desk.icon;
  // The results page leads here with the proxies that the application has found.
  window.openFoundProxies = () => openSection('proxies');
  countries();
  render();
  if (present()) refresh();
})();
