'use strict';

const $ = id => document.getElementById(id);
const PRODUCT_VERSION = '__PRODUCT_VERSION__';
const LANG_KEY = 'proxy-workbench-lang';
let settings;
let state = {};
let renderLogCache = null;
let resultTargets = [];
let resultData = null;
let detailRow = null;
let offset = 0;
let currentTab = 'scan';
let lastFinished = null;
let lastResultPublication = null;
let resultsWhenVisible = false;
let lastLiveReload = 0;
let toastTimer;
let polling = false;
let resultBusy = false;

const messages = {
  en: {
    'lang.currentName': 'English',
    'error.session': 'Reload this page to reconnect.',
    'finder.open': 'Find a tool',
    'finder.title': 'Find a tool',
    'finder.placeholder': 'Search tools and sections…',
    'finder.empty': 'No matching tools or sections',
    'finder.shortcut': 'Open tool finder ({shortcut})',
    'help.btnScan': 'Start proxy search',
    'help.btnGateway': 'Local Gateway',
    'help.btnMobile': 'Mobile & Clients',
    'help.flowTitle': 'How it works: 4 simple steps',
    'help.flowSubtitle': 'Automatic pipeline from discovery to connection',
    'help.flow1': '1. Collection',
    'help.flow1Desc': 'Thousands of free proxies',
    'help.flow2': '2. Your Services',
    'help.flow2Desc': 'YouTube, Telegram, API',
    'help.flow3': '3. Smart Check',
    'help.flow3Desc': 'Speed, ping, DNSBL clean',
    'help.flow4': '4. Ready to Use',
    'help.flow4Desc': '1-click Gateway or export',
    'help.s1.bullet1': 'Preconfigured presets for popular services in 1 click',
    'help.s1.bullet2': 'HTTP 200 response & content verification',
    'help.s1.bullet3': 'Strict matching across all chosen targets',
    'help.linkServices': 'Configure services',
    'help.s2.bullet1': 'Latency measurement in milliseconds (ms)',
    'help.s2.bullet2': 'Multiple attempts to filter out unstable proxies',
    'help.s2.bullet3': 'Real throughput test in Mbit/s',
    'help.linkCheck': 'Adjust parameters',
    'help.s3.bullet1': 'DNSBL real-time spam blacklist checks',
    'help.s3.bullet2': 'Anonymity level rating (Elite / Anonymous)',
    'help.s3.bullet3': 'Local subnet and IP denylist filter',
    'help.linkDenylist': 'Manage denylist',
    'help.s4.bullet1': 'Rotating gateway for local TCP clients',
    'help.s4.bullet2': 'Authenticated LAN mode can share the gateway with a phone',
    'help.s4.bullet3': 'Fail-closed exports to TXT, CSV, JSON, PAC, Clash, Sing-Box',
    'help.linkGateway': 'Open Gateway',
    'help.faqTitle': 'Frequently Asked Questions',
    'help.faqSubtitle': 'Everything you need to know about proxies and privacy',
    'help.faq1Q': 'What is a proxy and why do I need it?',
    'help.faq1A': 'A proxy acts as an intermediary between your device and the internet. Websites see the proxy\'s IP address instead of your real IP, allowing you to bypass regional restrictions, access blocked services, and protect your privacy.',
    'help.faq2Q': 'What is the difference between HTTP and SOCKS5?',
    'help.faq2A': 'HTTP/HTTPS proxies are designed for web browsers and websites. SOCKS5 handles TCP streams and DNS through the proxy. This local gateway does not implement SOCKS5 UDP ASSOCIATE, Telegram calls and games that require UDP are not supported here.',
    'help.faq3Q': 'Why do free proxies stop working after some time?',
    'help.faq3A': 'Public proxies are hosted on servers worldwide and can be overloaded or restarted. Proxy Workbench includes an automatic Keep-Fresh (Watch) mode that continually re-checks working proxies every few minutes in the background, keeping your pool 100% active!',
    'help.faq4Q': 'How does the Local Rotating Gateway (127.0.0.1:8899) work?',
    'help.faq4A': 'Instead of copying dozens of proxy addresses manually into your apps, you configure only one address: 127.0.0.1:8899. The gateway automatically routes each new connection through the best verified proxy, instantly switching if any proxy drops.',
    'help.faq5Q': 'Where is my data stored and is it private?',
    'help.faq5A': '100% of your data, history, and settings are stored locally on your own computer in the data/ folder. The application is completely offline-first, has no tracking, no cloud telemetry, and sends no personal data anywhere.',
    'help.manageSettings': 'Settings Management',
    'help.manageSettingsDesc': 'Transfer check settings or saved Results filters and columns in separate JSON files.',
    'help.manageData': 'Storage Maintenance',
    'help.manageDataDesc': 'Clear checked candidates and cache while keeping your settings and custom denylist intact.',
    'lang.button': 'RU',
    'lang.label': 'Switch interface to Russian',
    'theme.light': '☀ Light theme',
    'theme.dark': '☾ Dark theme',
    'theme.toLight': 'Switch to light theme',
    'theme.toDark': 'Switch to dark theme',
    'nav.workspace': 'WORKSPACE',
    'nav.workspaceTitle': 'Workspace',
    'nav.scan': 'Scan',
    'nav.results': 'Results',
    'nav.sources': 'Sources',
    'nav.help': 'How it works',
    'sidebar.local': 'Runs on your device',
    'sidebar.data': 'Data and results are stored<br>in the local data folder.',
    'common.saveSettings': 'Save settings',
    'common.delete': 'Delete',
    'common.busy': 'Working…',
    'common.refresh': 'Refresh',
    'scan.eyebrow': 'FIND. CHECK. SAVE.',
    'scan.title': 'Proxies for your tasks',
    'scan.lead': 'One or more services. The result is proxies that work with every one of them.',
    'targets.title': 'Which services to check',
    'targets.badge': 'Condition: all services',
    'targets.hint': 'Add the exact URL of a page or API. Each service must reach the configured success threshold.',
    'targets.add': 'Add service',
    'check.title': 'How to check',
    'check.badge': 'Full sweep',
    'check.attempts': 'Attempts per service',
    'check.attemptsHint': 'Repeated stability measurements',
    'check.timeout': 'Timeout, seconds',
    'check.timeoutHint': 'Limit for a single request',
    'check.threshold': 'Success threshold',
    'check.thresholdHint': 'Applied to each service separately',
    'threshold.twoThirds': 'At least 2/3 of attempts',
    'threshold.all': 'All attempts (100% strict)',
    'threshold.one': 'At least 1 per service',
    'check.advanced': 'Performance and response size',
    'check.workers': 'Parallel checks',
    'check.rate': 'Requests / second',
    'check.rateHint': '0 — no rate limit',
    'check.maxBytes': 'Maximum response bytes',
    'check.advancedHint': 'The sweep is not limited by time or pool size. A large list can take several hours to check.',
    'identity.title': 'Fingerprint and cleanliness',
    'identity.hint': 'The request profile sets only neutral HTTP metadata. It does not change the TLS/browser fingerprint, does not add personal data and does not guarantee anonymity.',
    'identity.profile': 'Request profile',
    'identity.dnsbl': 'Check public DNSBLs',
    'identity.dnsblHint': 'Optional. Uses DNS queries only, no API keys.',
    'identity.zones': 'DNSBL zones',
    'identity.zonesHint': 'One zone name per line. Empty — DNSBL is off.',
    'identity.dnsblTimeout': 'DNSBL timeout, seconds',
    'identity.dnsblTimeoutHint': 'Per zone and per address.',
    'identity.strict': 'Strict mode',
    'identity.strictHint': 'Do not export if a DNSBL did not respond.',
    'identity.denylist': 'Local denylist',
    'identity.local': 'Local denylist',
    'identity.localHint': 'IPs or CIDR blocks permanently excluded from tests and exports.',
    'identity.denylistPlaceholder': '192.0.2.0/24\nhttp://192.0.2.10:8080\n# comment',
    'identity.denylistHint': 'IP, CIDR or exact proxy address. Stored only in data/denylist.txt and never included in the code.',
    'identity.applyDenylist': 'Apply the local denylist during collection, checks and export',
    'profile.workbench': 'Workbench profile',
    'profile.standard': 'Standard',
    'profile.minimal': 'Minimal',
    'profile.fallback': 'Request profile',
    'profileDesc.workbench': 'User-Agent ProxyWorkbench/{version}, Accept and Accept-Encoding.',
    'profileDesc.standard': 'User-Agent ProxyWorkbench/{version}, Accept for JSON/text and Accept-Encoding.',
    'profileDesc.minimal': 'User-Agent ProxyWorkbench/{version} only.',
    'profileDesc.fallback': 'Neutral HTTP headers.',
    'output.title': 'What to save',
    'output.ranking': 'Ranking',
    'output.count': 'Number of proxies',
    'output.countHint': '0 — all matching. Does not affect how much is checked.',
    'monitor.eyebrow': 'CURRENT CHECK',
    'monitor.speed': 'Proxies / sec',
    'monitor.eta': 'Time remaining (approx.)',
    'monitor.passed': 'Matching proxies',
    'monitor.sources': 'Connected sources',
    'monitor.start': 'Find and check',
    'monitor.resume': 'Continue',
    'monitor.resumeTitle': 'Check the remaining database addresses with the current settings',
    'monitor.stop': 'Stop',
    'monitor.recheck': 'Recheck the whole database',
    'monitor.callout': 'Progress is saved when you stop. “Continue” skips checks already completed for the same profile.',
    'mini.title': 'Results that fit your service',
    'mini.text': 'We check the real HTTP response through the proxy. DNSBL and the local denylist flag potentially dirty addresses but do not determine anonymity.',
    'mini.link': 'Open ranking',
    'log.title': 'Execution log',
    'log.empty': 'Check progress will appear here.',
    'phase.ready': 'Ready to start',
    'phase.stopping': 'Stopping…',
    'phase.offline': 'No connection to the application',
    'phase.starting': 'Starting',
    'phase.collecting': 'Collecting sources',
    'phase.scanning': 'Checking',
    'phase.exporting': 'Saving',
    'phase.waiting': 'Waiting for the next re-check',
    'progress.nextCheck': 'Next re-check of working proxies at {time}',
    'watch.label': 'Keep fresh: re-check every',
    'watch.hint': '0 — off. Otherwise, after the check the app keeps running and re-checks the working proxies on this schedule, so exports, the API and the rotating proxy stay fresh.',
    'phase.complete': 'Complete',
    'phase.partial': 'Partial snapshot',
    'phase.stale': 'Snapshot expired',
    'phase.stopped': 'Stopped',
    'phase.interrupted': 'Interrupted',
    'phase.error': 'Error',
    'progress.allQueued': 'All collected addresses will be checked',
    'progress.sources': 'Sources processed: {done} / {total}',
    'progress.remaining': 'Left to check: {count}',
    'duration.lessThanMinute': '< 1 min',
    'duration.minutes': '{count} min',
    'duration.hours': '{count} h',
    'job.idle': 'Configure services and start the search.',
    'job.summary': '{action} · services: {count}',
    'job.profile': ' · profile: {profile}',
    'job.seeLog': ' · details in the log',
    'action.run': 'Collect + check',
    'action.scan': 'Continue database',
    'action.recheck': 'New check',
    'action.recheck_passing': 'Re-check of matching proxies',
    'action.collect': 'Address collection',
    'action.export': 'Export',
    'action.fallback': 'Check',
    'action.test': 'Quick live test',
    'results.eyebrow': 'SELECTION WITH CLEANLINESS CHECK',
    'results.title': 'Proxy ranking',
    'results.empty': 'Matching addresses will appear here after a check.',
    'results.retry': 'Retry',
    'results.selectAllMatching': 'Use all matching',
    'results.exportStale': 'The snapshot is expired; re-check before exporting.',
    'results.exportRunning': 'Wait for the current job to finish.',
    'results.context': 'Checked for: {targets} · profile: {profile}',
    'results.refresh': 'Refresh table',
    'results.order': 'Order',
    'results.byQuality': 'By quality',
    'results.bySpeed': 'By speed',
    'results.min': 'Success rate for each service',
    'results.minTwoThirds': 'At least ⅔',
    'results.minAll': 'All attempts',
    'results.minOne': 'At least 1',
    'results.top': 'How many to export',
    'results.topHint': '0 — everything that passed',
    'results.export': 'Build export',
    'results.exportNote': 'Build export applies the table filters. Changing table controls alone does not rebuild files.',
    'results.exportReady': 'Latest export: {exported} of {passed} matching · checked {checked} / {candidates} · clean: {clean} · blacklist: {listed} · unknown: {unknown}{local}.',
    'results.compareTitle': 'Compare export reports',
    'results.compareHint': 'Counts reflect each export at the time it was saved.',
    'results.compareBefore': 'Before',
    'results.compareAfter': 'After',
    'results.compareMetric': 'Metric',
    'results.compareDelta': 'Change',
    'results.compareRefresh': 'Refresh reports',
    'results.compareLoading': 'Loading export reports…',
    'results.compareEmpty': 'At least two saved export reports are needed.',
    'results.compareDistinct': 'Choose two different export reports.',
    'results.compareUnavailable': 'The reports are unavailable. Refresh the list and try again.',
    'results.compareSame': 'The scope and settings match.',
    'results.compareDifferent': 'The scope or settings differ. Only the original counts are shown.',
    'results.compareUnknown': 'The recorded scope or settings are incomplete. Only the original counts are shown.',
    'results.compareCandidates': 'Candidates',
    'results.compareChecked': 'Checked',
    'results.comparePassed': 'Matched',
    'results.compareExported': 'Exported',
    'results.compareMembers': 'Exported addresses: {added} added · {removed} removed · {retained} retained.',
    'results.snapshot': 'Snapshot #{generation}.',
    'results.snapshotFresh': 'Snapshot #{generation} · valid until {time}.',
    'results.noCurrentMeasurements': 'This snapshot has no current measurements.',
    'results.snapshotStale': 'Snapshot #{generation} expired at {time}. Re-check before using or downloading it.',
    'results.snapshotPartial': 'Partial snapshot: {reason} · checked {checked} of {candidates}.',
    'results.snapshotError': 'Snapshot error: {reason}. The previous published results were kept.',
    'results.reason.complete': 'scope completed',
    'results.reason.want_reached': 'requested count reached',
    'results.reason.recheck_passing': 'matching-proxy refresh',
    'results.reason.stopped': 'stopped before the full scope',
    'results.reason.error': 'operation failed',
    'results.reason.expired': 'snapshot expired',
    'results.selectionReport': 'Selected export: {exported} of {requested} written · {missing} unavailable, stale or excluded by a filter.',
    'results.diagnostic': 'Last unfinished run: {status} ({reason}) · checked {checked} of {candidates}. The current published export was kept.',
    'results.localFiltered': ' · filtered locally: {count}',
    'results.downloads': 'Download ready files:',
    'results.groupData': 'Data & Tables',
    'results.groupProtocols': 'By Protocol',
    'results.groupClients': 'Client Configs',
    'results.pageJump': 'Go to page',
    'results.pageGo': 'Go',
    'results.pageInvalid': 'Enter a whole page number from 1 to {pages}.',
    'results.pageStatus': 'Page {page} of {pages} ({total} proxies)',
    'results.copied': 'Copied',
    'results.copyProxy': 'Copy proxy address',
    'gateway.title': 'Rotating Proxy Gateway',
    'gateway.online': 'Online',
    'gateway.offline': 'Offline',
    'recovery.skippedInvalid': 'Skipped {count} unreadable or inconsistent measurements before filtering. The table counts only readable records. The database is unchanged.',
    'recovery.unreadable': 'None of the saved measurements in this scope could be read.',
    'results.noneYet': 'No results yet. Start a check on the first tab.',
    'results.noneMatching': 'No matching proxies for these conditions yet.',
    'results.total': '{count} matching',
    'results.details': 'Details ↗',
    'results.footnote': 'Latency is the median of a full successful request, including connection and TLS. Success is the worst value among the selected services. “Cleanliness” shows the local denylist and DNSBL verdict. Click “Details” to see every attempt.',
    'col.proxy': 'Proxy',
    'col.quality': 'Quality',
    'col.latency': 'Latency',
    'col.jitter': 'Jitter',
    'col.success': 'Success',
    'col.cleanliness': 'Cleanliness',
    'col.anonymity': 'Anonymity',
    'monitor.recheckPassing': 'Re-check only matching proxies (fast)',
    'monitor.recheckPassingShort': 'Matching',
    'monitor.recheckShort': 'Database',
    'monitor.recheckPassingTitle': 'Re-check only matching proxies that passed thresholds',
    'monitor.recheckTitle': 'Re-check all database addresses with current settings',
    'sort.quality': 'Quality (speed + response)',
    'sort.speed': 'Speed (fastest ping)',
    'sort.uptime': 'Uptime (most verified)',
    'results.byUptime': 'By uptime',
    'col.uptime': 'Uptime',
    'col.uptimeHint': 'Passed re-checks / all checks',
    'col.working': 'Working',
    'col.workingHint': 'Matching / checked in the last export',
    'col.country': 'Country',
    'preset.label': 'Preset:',
    'preset.quick': '⚡ Quick',
    'preset.balanced': '⚖️ Balanced',
    'preset.thorough': '🔬 Thorough',
    'preset.hint': 'Quick: 1 attempt, short timeouts, more workers. Thorough: 5 attempts, patient timeouts.',
    'preset.applied': 'Preset applied. Save or start a scan to use it.',
    'presets.subtitle': 'YouTube, Telegram, Discord, GitHub, Cloudflare...',
    'group.network': 'Network & Concurrency',
    'group.speed': 'Speed & Early Filtering',
    'group.limits': 'Data & Payload Limits',
    'unit.sec': 'sec',
    'unit.attempts': 'tries',
    'unit.workers': 'threads',
    'unit.threads': 'threads',
    'unit.conns': 'conns',
    'unit.bytes': 'bytes',
    'unit.pcs': 'pcs',
    'unit.min': 'min',
    'unit.ms_badge': 'ms',
    'geo.countries': 'Countries',
    'geo.countriesHint': 'ISO codes. Other countries are skipped before checking, so the scan is much shorter.',
    'want.label': 'Stop after finding',
    'want.hint': '0 — check everything. Otherwise the scan ends as soon as this many proxies match.',
    'geo.title': 'Country database',
    'geo.missing': 'Not downloaded',
    'geo.ready': 'Ready · {count} ranges',
    'geo.providers': ' · providers: {count}',
    'provider.filter': 'Providers',
    'provider.all': 'All providers',
    'provider.hide': 'Hide hosting / data centres',
    'provider.exclude': 'Skip hosting providers and data centres (needs the provider database)',
    'provider.hosting': 'hosting',
    'col.provider': 'Provider',
    'col.age': 'Age',
    'col.check': 'Select',
    'col.num': '#',
    'col.actions': 'Actions',
    'geo.hint': 'Needed for country filters, the Country and Provider columns and hiding hosting providers. The free DB-IP Country Lite and ASN Lite files are downloaded once into the local data folder; lookups then work offline. Geonode sources already include countries.',
    'geo.download': 'Download / update',
    'geo.downloading': 'Downloading the country database…',
    'geo.updated': 'Country database updated.',
    'geo.attribution': 'IP geolocation by DB-IP',
    'check.connectTimeout': 'Connect timeout, seconds',
    'check.connectTimeoutHint': 'Dead addresses fail sooner; the full request still gets the main timeout.',
    'check.failFast': 'Stop early when a proxy can no longer pass',
    'check.failFastHint': 'Skips the remaining attempts once the success threshold is out of reach. Much faster on big lists.',
    'sort.stability': 'Stability: lowest jitter first',
    'results.byStability': 'By stability',
    'filter.protocol': 'Protocol',
    'filter.allProtocols': 'All protocols',
    'filter.maxLatency': 'Max latency, ms',
    'filter.maxLatencyHint': '0 — no limit',
    'filter.excludeHosting': 'Hosting:',
    'filter.keepHosting': 'Keep all',
    'filter.excludeHostingAction': 'Exclude',
    'filter.searchPlaceholder': 'Search by address or port',
    'filter.copyPage': 'Copy this page',
    'download.pacHint': 'Browser auto-config: the 10 best proxies in order',
    'download.clashHint': 'Clash / Mihomo config with automatic fastest-proxy selection',
    'breakdown.protocols': 'Protocols',
    'breakdown.countries': 'Countries',
    'breakdown.unknown': 'unknown',
    'results.exitIp': 'Exit IP seen by the judge: {ip}',
    'sort.bandwidth': 'Bandwidth: most Mbit/s first',
    'results.byBandwidth': 'By bandwidth',
    'col.mbps': 'Mbit/s',
    'col.mbpsHint': 'Download speed from the speed test',
    'speed.url': 'Speed test file (optional)',
    'speed.byteCap': 'Speed test limit per address, bytes',
    'speed.timeCap': 'Total speed test timeout, seconds (blank = automatic)',
    'speed.deadline': 'Whole download limited to {seconds} s.',
    'speed.off': 'Speed test off. Enter a file URL to enable it.',
    'speed.capRange': 'Enter a whole number from 10,000 to 200,000,000 bytes.',
    'speed.volume': 'One download per qualifying address per pass, up to {bytes} bytes of file data each. Network overhead is extra.',
    'speed.collection': 'If all {count} current collection members qualify, allow up to {mb} MB.',
    'speed.example': 'For 100 qualifying addresses, allow up to {mb} MB.',
    'speed.unknown': 'Queue size and pass count are unknown.',
    'speed.pending': 'The actual pass count is unknown.',
    'speed.readTimeout': 'Read timeout per chunk, {seconds} s.',
    'speed.tooSmall': 'A speed reading requires at least 1,048,576 bytes.',
    'speed.partial': 'Partial',
    'speed.insufficient': 'Insufficient sample',
    'speed.failed': 'Download failed',
    'speed.timeout': 'Timed out',
    'speed.amount': '{bytes} bytes received',
    'speed.limit': 'Limit {bytes} bytes',
    'speed.hint': 'Every proxy that works for your services downloads this file once, and the table shows its real download speed in Mbit/s. Leave empty to skip; it adds a few seconds per working proxy.',
    'check.prefilter': 'Quick pre-check, connections',
    'check.prefilterHint': 'Drops addresses that do not even accept a connection before the full check. 0 — off.',
    'presets.label': 'Or add a ready-made check',
    'presets.quickServices': 'Quick add service:',
    'presets.choose': 'Choose a service…',
    'presets.added': 'Added a check for {name}. A proxy must pass every service in the list.',
    'geo.selectTitle': 'Select or type countries',
    'geo.inputPlaceholder': 'DE, NL, US or select from list…',
    'geo.typeMore': '+ add…',
    'geo.clearAll': 'Clear all',
    'geo.openDropdown': 'Open country list',
    'geo.searchPlaceholder': 'Search country by name or ISO code…',
    'geo.searchEmpty': 'No countries found',
    'geo.selectedCount': '{count} selected',
    'geo.quickRegions': 'Quick regions:',
    'geo.regionTop': '⭐ Top 5',
    'geo.regionEu': '🇪🇺 Europe',
    'geo.regionNa': '🇺🇸 N. America',
    'geo.regionAsia': '🌏 Asia',
    'geo.regionCis': '🌐 CIS',
    'geo.popularGroup': 'Popular for proxies',
    'geo.allGroup': 'All countries (A–Z)',
    'chip.unlimited': 'No limit',
    'chip.all': 'All (0)',
    'chip.off': 'Off (0)',
    'chip.fast': '1 fast',
    'chip.balanced': '3 balanced',
    'chip.thorough': '5 thorough',
    'chip.clear': 'Clear',
    'gateway.telegram': 'Use in Telegram',
    'sort.recommended': 'Recommended: quality, survival, rare lists, trusted sources',
    'results.byRecommended': 'Recommended',
    'settings.export': 'Save settings to a file',
    'settings.import': 'Import settings or views',
    'settings.importHint': 'Review changes before importing settings or saved views from a JSON file.',
    'settings.importPreviewTitle': 'Review settings import',
    'settings.importFileTitle': 'Review import',
    'settings.importFileInvalid': 'Choose a valid settings or saved views JSON file.',
    'settings.importPreviewApply': 'Import settings',
    'settings.importPreviewUnchanged': 'The file matches your saved settings.',
    'settings.importPreviewField': 'Setting',
    'settings.importPreviewCurrent': 'Saved value',
    'settings.importPreviewIncoming': 'Imported value',
    'settings.importPreviewLoading': 'Checking the JSON file…',
    'settings.importPreviewSaving': 'Importing settings…',
    'settings.importPreviewRedacted': 'Changed',
    'settings.importPreviewRecheck': 'Preview again',
    'settings.importPreviewDirty': 'Importing will replace your unsaved edits.',
    'settings.importPreviewBusy': 'A settings save is in progress. Preview the file again when it finishes.',
    'settings.importPreviewStale': 'Settings changed after the preview. Preview the file again.',
    'settings.importPreviewCount': 'Entries ({count})',
    'settings.importPreviewSet': 'Set',
    'settings.importPreviewUnset': 'Empty',
    'settings.importPreviewOn': 'On',
    'settings.importPreviewOff': 'Off',
    'settings.importFieldSourceSelection': 'Source catalog selection',
    'settings.importFieldSpeedBytes': 'Speed test size, bytes',
    'settings.importFieldProxies': 'Personal proxy list',
    'settings.importFieldTargetProperty': 'Service {index} · {field}',
    'toast.settingsImported': 'Settings loaded and saved.',
    'toast.settingsBad': 'This file does not contain Proxy Workbench settings.',
    'gateway.label': 'Rotating proxy for browsers and apps:',
    'gateway.hint': 'Set it as an HTTP or SOCKS5 proxy anywhere. Every new TCP connection goes through the next working proxy from the latest export; failed ones are skipped automatically. UDP is not supported by this local gateway.',
    'gateway.mobileUnavailable': 'Phone QR is available only in authenticated LAN mode. Restart the GUI with --gateway-host 0.0.0.0 and allow the port in the firewall.',
    'gateway.qrTooLong': 'The gateway address is too long for a QR code; use Copy address instead.',
    'gateway.stats': '{proxies} in rotation · {connections} connections',
    'toast.gatewayCopied': 'Proxy address copied.',
    'api.label': 'API for your programs:',
    'api.copy': 'Copy',
    'api.hint': 'Returns the latest export, filtered by protocol, country, latency and anonymity. See README → Local API.',
    'toast.apiCopied': 'API address copied.',
    'toast.copied': 'Copied {count} proxies.',
    'toast.copyEmpty': 'Nothing to copy on this page.',
    'toast.copyFailed': 'The browser blocked clipboard access.',
    'details.aborted': 'Stopped early: this proxy could no longer reach the success threshold.',
    'anon.judge': 'Anonymity judge URL (optional)',
    'anon.judgeHint': 'An echo page that shows the client IP and request headers. Each working proxy is rated transparent, anonymous or elite. Use an http:// judge: over HTTPS a proxy cannot add headers. Your own IP is requested once directly and never saved.',
    'anon.min': 'Minimum anonymity',
    'anon.any': 'Any level',
    'anon.minAnonymous': 'Anonymous or elite',
    'anon.minElite': 'Elite only',
    'anon.minHint': 'Applies only when a judge URL is set.',
    'anon.elite': 'Elite',
    'anon.anonymous': 'Anonymous',
    'anon.transparent': 'Transparent',
    'anon.unknown': 'Unknown',
    'anon.off': '—',
    'anon.details': 'Anonymity:',
    'anon.signals': 'signals: {signals}',
    'anon.realIp': 'your real IP is visible',
    'anon.counts': ' · elite: {elite} · anonymous: {anonymous} · transparent: {transparent}',
    'col.source': 'Source',
    'col.lines': 'Lines',
    'col.rejected': 'Rejected',
    'col.blocked': 'Blocked',
    'col.download': 'Download',
    'col.attempt': 'Attempt',
    'col.response': 'Response',
    'col.time': 'Time',
    'col.bytes': 'Bytes',
    'col.result': 'Result',
    'unit.ms': '{value} ms',
    'reputation.clean': 'Clean',
    'reputation.listed': 'Blacklist',
    'reputation.unknown': 'Unknown',
    'reputation.local_denied': 'Local blacklist',
    'details.cleanliness': 'Cleanliness:',
    'details.localRule': ' · local rule: ',
    'details.service': 'Service {number}',
    'details.recent': 'Recent checks',
    'details.median': 'Median latency on success',
    'details.lastPass': 'Last successful check',
    'details.timeline': 'Saved checks under the same conditions, newest first.',
    'details.success': 'Success',
    'dnsbl.listed': 'listed',
    'dnsbl.clear': 'clear',
    'dnsbl.noAnswer': 'no answer',
    'dnsbl.notChecked': 'not checked',
    'cat.title': 'Source catalog',
    'cat.rules': 'Five statuses stay separate: found in documentation, URL answered, format confirmed, data looks refreshable, proxies checked. The last one is never set here — this application does not connect to a source\'s proxies. A source row never means working, dead or quality: it means what the app observed. Nothing is selected automatically.',
    'cat.update': 'Update catalog',
    'cat.updating': 'Updating the catalog…',
    'cat.updateStillRunning': 'The catalog update is still running in the background; the list will pick it up when it finishes.',
    'cat.updateStage.downloading': 'Downloading the published catalog',
    'cat.updateStage.validating': 'Checking revision and fields',
    'cat.updateDone': 'Catalog revision {revision}: {added} new, {changed} changed, {retired} retired. Nothing was selected.',
    'cat.updateUnselected': 'Not selected: {count}. Enable the ones you need by hand.',
    'cat.updateNotModified': 'The published catalog did not change.',
    'cat.updateFailed': 'The catalog was not updated: {reason}. The local copy is kept.',
    'cat.sets': 'Sets',
    'cat.setsHint': 'A set is a snapshot of source IDs at the moment you apply it. A later catalog update does not add anything to it. Nothing is ever included without your confirmation.',
    'cat.applySet': 'Use this set',
    'cat.setApplied': 'Set {name} applied: {count} sources selected.',
    'cat.setNew': '{count} new in the set — not added',
    'cat.setMembers': '{count} in the catalog',
    'cat.conditions': 'Access conditions',
    'cat.conditionsHint': 'Groups of providers by their own terms, with the date those terms were checked and a link to the primary source. One free tier found in research is not the only one on the market.',
    'cat.search': 'Name, ID, publisher or host',
    'cat.filterState': 'State',
    'cat.filterCategory': 'Category',
    'cat.filterProtocol': 'Protocol',
    'cat.filterFormat': 'Data format',
    'cat.filterAccess': 'Access',
    'cat.filterSet': 'Set',
    'cat.all': 'All',
    'cat.showMore': 'Show more',
    'cat.shown': 'Showing {shown} of {total}',
    'cat.empty': 'Nothing matches these filters.',
    'cat.loading': 'Loading the catalog…',
    // Service catalog and sets
    'svc.title': 'Service catalog',
    'svc.lead': 'Every service names its id, version, maintainer, real probe and pass condition. A set is a rule over services: all, any, at least K, or only the required ones.',
    'svc.open': 'Open catalog',
    'svc.sets': 'Sets',
    'svc.setsHint': 'Applying a set writes all of its fields, so nothing from the previous set stays behind.',
    'svc.search': 'Name, id or host',
    'svc.filterCategory': 'Category',
    'svc.filterCapability': 'What it proves',
    'svc.loading': 'Loading the catalog…',
    'svc.empty': 'No service matches these filters.',
    'svc.selected': 'Selected services: {count}',
    'svc.applySelection': 'Check the selection',
    'svc.applied': 'Set {id} applied: {targets} checks, {fields} fields set. Save the settings or start a check.',
    'svc.applyFailed': 'The set was not applied',
    'svc.saveOwn': 'Save my set',
    'svc.clear': 'Clear',
    'svc.setId': 'Set id',
    'svc.setTitle': 'Name',
    'svc.rule': 'Rule',
    'svc.minPasses': 'At least K of the optional',
    'svc.saveHint': 'Your set keeps its own copy of every definition, so a catalog update cannot change it behind your back.',
    'svc.saveSubmit': 'Save the set',
    'svc.saved': 'Set {id} saved. It keeps its own copy of {presets} definitions.',
    'svc.saveFailed': 'The set was not saved',
    'svc.detailTitle': 'Service',
    'svc.probes': 'Probes',
    'svc.passCondition': 'Pass condition',
    'svc.notProved': 'Does not prove',
    'svc.limitations': 'Limitations',
    'svc.cost': 'Cost',
    'svc.definitionChecked': 'Definition checked on',
    'svc.liveChecked': 'Live response checked on',
    'svc.verified': 'Verification',
    'svc.verified.documented': 'From the documented contract',
    'svc.verified.legacy_definition': 'Definition carried over from the previous version',
    'svc.verified.unverified_live': 'No live response checked yet',
    'svc.maintainer': 'Maintainer',
    'svc.setOf': 'Sets that include it',
    'svc.update': 'Update definitions',
    'svc.updatePreview': 'Nothing changed: these definitions are current.',
    'svc.updateChanges': 'Definitions changed since this set was saved: {count}.',
    'svc.updateApply': 'Apply the update',
    'svc.updateDone': 'The set is updated; {count} definitions changed.',
    'svc.updateFailed': 'The definitions were not updated',
    'svc.state.updated': 'changed',
    'svc.state.added': 'added',
    'svc.state.removed': 'removed',
    'svc.state.deprecated': 'deprecated',
    'svc.state.undeprecated': 'no longer deprecated',
    'svc.state.unchanged': 'unchanged',
    'svc.breaking': 'can change the verdict',
    'svc.appliedBadge': 'Applied now',
    'svc.version': 'Version',
    'svc.digest': 'Definition',
    'svc.required': 'Required',
    'svc.optional': 'Optional',
    'svc.rule.all': 'all services',
    'svc.rule.any': 'any optional service',
    'svc.rule.at_least': 'at least K optional',
    'svc.rule.none': 'only the required ones',
    'svc.capability': 'Proves',
    'svc.ruleLabel': 'Rule: {rule}, minimum {min}',
    'svc.loadFailed': 'The service catalog could not be read',
    // Collections: the scope of a check and of the results view
    'pair.title': 'Compare two collections',
    'pair.hint': 'A match requires the same protocol, address and port. Dates use local time. Comparing lists leaves your scan scope unchanged.',
    'pair.leftList': 'Collection A',
    'pair.rightList': 'Collection B',
    'pair.swap': 'Swap A and B',
    'pair.save': 'Save counts as CSV',
    'pair.all': 'All',
    'pair.left': 'A only',
    'pair.shared': 'Both',
    'pair.right': 'B only',
    'pair.different': 'Differences',
    'pair.summary': 'Full lists · A {a} · B {b} · Shared {shared} of {total} distinct addresses ({ratio})',
    'pair.empty': 'Both collections are empty.',
    'pair.emptyGroup': 'No matching addresses in this group.',
    'pair.range': '{start}–{end} of {matched} in this group · {total} across groups',
    'pair.open': 'Find {proxy} in {side}',
    'pair.addedA': 'Added to A',
    'pair.addedB': 'Added to B',
    'pair.openIn': 'Find in list',
    'pair.same': 'Choose a different collection for B.',
    'pair.choose': 'Choose two collections to see their overlap.',
    'pair.failed': 'Could not compare these lists. Refresh the collection list and try again.',
    'col.title': 'Collections and the scope of the check',
    'col.lead': 'The public base, the migrated list and your own lists are separate lists. The scope decides which of them a check measures and which rows the results table shows; nothing is ever copied from one list into another.',
    'col.scope': 'Scope of the check',
    'col.allCollections': 'All collections',
    'col.newName': 'Name of a new collection',
    'col.create': 'Create',
    'col.created': 'Collection {name} created. It starts empty and stays separate.',
    'col.createFailed': 'The collection was not created',
    'col.public': 'public',
    'col.private': 'your own',
    'col.archived': 'archived',
    'col.members': 'addresses',
    'col.use': 'Use as scope',
    'col.scopeSet': 'The scope of the check is now {name}.',
    'col.scopeUnknown': 'This collection is not in the local database: the check would be refused.',
    'col.membersTitle': 'Addresses of the selected collection',
    'col.membersHint': 'One address per line: host:port or protocol://host:port. Addresses are added to this collection only; removing one keeps it in every other list it belongs to.',
    'col.add': 'Add addresses',
    'col.added': 'Added {added}, already there {known}, rejected {rejected}.',
    'col.dropped': '{count} addresses past the limit were not added.',
    'col.addFailed': 'The addresses were not added',
    'col.remove': 'Remove from this collection',
    'col.removed': 'Removed from {name}. It stays in every other list it belongs to.',
    'col.removeFailed': 'The address was not removed',
    'col.membersEmpty': 'This collection has no addresses yet.',
    'col.browse': 'Collection to view and edit',
    'col.chooseList': 'Select a collection',
    'col.search': 'Find an address or port',
    'col.overlap': 'List membership',
    'col.any': 'All addresses',
    'col.shared': 'Also in other collections',
    'col.unique': 'Only in this collection',
    'col.reset': 'Clear filters',
    'col.first': 'First',
    'col.prev': 'Previous',
    'col.next': 'Next',
    'col.last': 'Last',
    'col.range': '{start}–{end} of {matched} matches · {total} in the collection',
    'col.noMatches': 'No addresses match these filters.',
    'col.alsoIn': 'Also in {names}',
    'col.membersShown': 'Showing {shown} of {total} addresses.',
    'col.loadFailed': 'The collections could not be read',
    'col.noDatabase': 'The local database does not exist yet: run a collection first.',
    'tb.collection': 'Collection:',
    'cat.col.source': 'Source',
    'cat.col.format': 'Format',
    'cat.col.access': 'Access',
    'cat.col.state': 'State',
    'cat.col.data': 'Data',
    'cat.col.choice': 'Your choice',
    'cat.state.never_checked': 'Not checked yet',
    'cat.state.has_data': 'Checked, no data kept',
    'cat.state.last_good': 'Data on disk',
    'cat.state.stale': 'Showing older data',
    'cat.state.failed': 'Last attempt failed',
    'cat.state.quarantined': 'Paused after failures',
    'cat.state.not_proxy_source': 'Not a list of proxy addresses',
    'cat.state.needs_access': 'Collection unavailable — see reason',
    'cat.state.rights_unresolved': 'Data license not established',
    'cat.state.custom': 'Your own list',
    'cat.state.retired': 'No longer in the catalog',
    'cat.retiredNote': 'The accepted catalog no longer lists this source. It stays in your set until you remove it.',
    'cat.choice.selected': 'In your set',
    'cat.choice.unselected': 'Not in the set',
    'cat.choice.disabled': 'Download paused',
    'cat.action.details': 'Details',
    'cat.action.check': 'Check availability and format',
    'cat.action.pause': 'Pause download',
    'cat.action.resume': 'Resume download',
    'cat.action.include': 'Add to the set',
    'cat.action.remove': 'Remove from the set',
    'cat.action.exclude': 'Exclude its addresses from the scope',
    'cat.action.recover': 'Clear the pause',
    'cat.age': 'Data age',
    'cat.ageNone': 'no data yet',
    'cat.error': 'Reason',
    'cat.retryAfter': 'Retry after',
    'cat.quarantineUntil': 'Paused until',
    'cat.recognized': 'recognized',
    'cat.accepted': 'accepted',
    'cat.rejected': 'rejected',
    'cat.newUnique': 'not seen in other sources in this snapshot',
    'cat.passedProfile': 'passed your profile',
    'cat.checkedByApp': 'checked by the app',
    'cat.noLiveness': 'Proxies of this source were not connected to or checked by this application.',
    'cat.detailTitle': 'Source details',
    'cat.evidence': 'Research evidence',
    'cat.rights': 'Terms and data license',
    'cat.termsLink': 'Primary source of the terms',
    'cat.checkedOn': 'Terms checked',
    'cat.history': 'Last observations',
    'cat.cache': 'Stored data',
    'cat.cacheAge': 'Last complete data set',
    'cat.cacheRecords': 'records',
    'cat.time': 'Time',
    'cat.pages': 'pages',
    'cat.noHistory': 'No observations yet.',
    'cat.reasons': 'Rejected because',
    'cat.previewTitle': 'Preview: {name}',
    'cat.previewNote': 'Availability and format only. These addresses were not checked as proxies and are not added to the database.',
    'cat.previewFailed': 'The check did not finish: {reason}.',
    'cat.previewTruncated': 'The check stopped at its own bound ({bytes} bytes, {records} records); the rest of the list was not read.',
    'cat.addTitle': 'Add your own list address',
    'cat.addUrl': 'Address of the list',
    'cat.addKind': 'Data format',
    'cat.addPrivate': 'Allow local addresses (only for your own test services)',
    'cat.addPreview': 'Preview',
    'cat.addSubmit': 'Add to my set',
    'cat.addDone': 'Added {id}. Preview it before the next collection.',
    'cat.addExists': 'This address with this format is already in your set.',
    'cat.excludeTitle': 'Exclude addresses already received from {id}?',
    'cat.excludeBody': 'Only addresses that no other source offers in this snapshot are excluded by default. The addresses stay in the database and the history is kept — this only removes them from the current scope. You can undo it by clearing the scope exclusions.',
    'cat.excludeShared': 'Also exclude addresses other sources also provide',
    'cat.excludeDone': '{count} of {total} addresses of this source are excluded from the current scope.',
    'cat.scopeClear': 'Clear the scope exclusions',
    'cat.scopeCleared': 'Scope exclusions cleared: {count}.',
    'cat.group.public_free': 'Public free',
    'cat.group.permanent_free_quota': 'Permanent free plan',
    'cat.group.free_with_key': 'Free with an API key',
    'cat.group.trial': 'Trial',
    'cat.group.paid': 'Paid',
    'cat.group.own_infrastructure': 'Your own server',
    'cat.group.snapshot_unavailable': 'Snapshot unavailable',
    'cat.group.unknown': 'Conditions not established',
    'toast.cat.set': 'Set applied: {count} sources.',
    'toast.cat.paused': 'Download paused for {count} sources. They stay in the set.',
    'toast.cat.resumed': 'Download resumed for {count} sources.',
    'toast.cat.removed': 'Removed from the set: {count}. Cached data and history are kept.',
    'toast.cat.added': 'Your list was added and selected.',
    'toast.cat.recovered': 'The pause was cleared. Stored data was not touched.',
    'toast.cat.saved': 'The source selection was saved.',
    'sources.eyebrow': 'TRANSPARENT COLLECTION',
    'sources.title': 'Sources and your own lists',
    'sources.lead': 'Every unique address from the connected lists goes into the database. No first-N-lines limit.',
    'sources.public': 'Public lists',
    'sources.use': 'Load proxies from sources',
    'sources.list': 'Sources: URL or protocol + URL, one per line',
    'sources.timeout': 'Source timeout, seconds',
    'sources.reset': 'Built-in sources',
    'sources.prune': 'Remove dead sources',
    'sources.pruneHint': 'Removes lists that gave at least 20 addresses in the last export and none of them worked.',
    'sources.update': 'Get new sources',
    'sources.updateHint': 'Adds lists published on GitHub after this version.',
    'toast.pruned': 'Removed {count} dead sources.',
    'toast.prunedNone': 'No dead sources: every checked list gave working proxies, or there is no export yet.',
    'toast.sourcesAdded': 'Added {count} new sources.',
    'toast.sourcesCurrent': 'Your source list is up to date.',
    'sources.hint': 'A plain URL is an HTTP list. For SOCKS4 / SOCKS5: socks4 URL / socks5 URL. Unknown protocol: auto URL. Any web page or CSV: text URL. For a paginated JSON API: geonode URL. Errors and incomplete downloads are shown below. Size limits and safe address checks are on by default; local mock sources are available only through a CLI flag.',
    'sources.off': 'Disabled',
    'own.title': 'Add your own list',
    'own.hint': 'Paste addresses or choose a TXT file. Duplicates are merged automatically.',
    'own.file': '↑ Choose TXT file',
    'own.list': 'One proxy per line',
    'own.detect': 'Try HTTP, SOCKS4 and SOCKS5 for addresses without a protocol',
    'own.note': 'HTTP / CONNECT, SOCKS4 and SOCKS5. Public IPs only, without login or password. The database accumulates: disabling sources does not remove previously collected addresses.',
    'own.collect': 'Collect addresses only',
    'collect.starting': 'Starting address collection…',
    'collect.live': 'Collecting: {done} / {total} sources. Addresses in database: {count}.',
    'collect.complete': 'Collection finished. Addresses in database: {count}. These addresses have not been checked by this collection. Start “Find and check” to check them.',
    'collect.stopped': 'Collection stopped. Addresses in database: {count}. These addresses have not been checked by this collection.',
    'collect.failed': 'Collection failed: {reason}. Open Scan to see the log.',
    'collect.workerError': 'worker exit code {code}',
    'collect.disconnected': 'Collection status unavailable: {reason}. Waiting for connection…',
    'collect.empty': 'No usable addresses received. Addresses in database: {count}.',
    'collect.sourceErrors': ' Failed sources: {count}.',
    'collect.report': 'Show source report',
    'report.title': 'Source report',
    'report.none': 'No downloads yet',
    'report.denylistError': 'Could not read the denylist — the check will be inconclusive',
    'report.loaded': '{done} / {total} fully loaded',
    'report.empty': 'Results of the last collection will appear here.',
    'report.source': 'Source {number}',
    'report.ownList': 'Custom list',
    'report.emptyList': 'Empty list',
    'report.noValid': 'No usable addresses',
    'report.done': 'Done',
    'report.incomplete': 'Not completed',
    'help.eyebrow': 'QUICK START · USER GUIDE',
    'help.title': 'From a list to working proxies',
    'help.lead': 'Proxy Workbench finds thousands of public proxies, checks them against your targets, and provides a single rotating gateway for all your apps.',
    'help.s1.title': 'Choose services',
    'help.s1.p1': 'Enter the URL of every service you need. A proxy is selected only if it works with all of them. Code 200 is a normal successful response; for APIs that use other codes, specify your own.',
    'help.s1.p2': 'To guard against placeholder pages, specify text that must appear in the response. Redirects are not followed: use the final URL.',
    'help.s2.title': 'Smart testing & speed',
    'help.s2.p1': 'Checks stability and latency with repeated requests. Filters out proxies that drop connections or respond too slowly.',
    'help.s2.p2': 'You can also specify a speed test URL to measure real download throughput in Mbit/s for smooth video streaming.',
    'help.s3.title': 'Cleanliness & privacy',
    'help.s3.p1': 'The local denylist matches IPs and subnets. Real-time DNSBL checks verify that proxies are not listed on public spam blacklists.',
    'help.s3.p2': 'Optional anonymity judge detects whether proxies hide your real IP (Transparent, Anonymous or Elite).',
    'help.s4.title': '1-Click connection & export',
    'help.s4.p1': 'Sort by speed (lowest latency first) or by quality (balanced stability and speed). Export to TXT, CSV, JSON, PAC or Clash.',
    'help.s4.p2': 'Or enable the Local Rotating Gateway (127.0.0.1:8899): configure it once in Telegram or your browser, and it rotates working proxies automatically!',
    'help.s5.title': 'Good to know',
    'help.s5.p1': 'This measures availability and response time, not throughput in Mbit/s. A public proxy may stop working after the check: use “Recheck” for fresh results.',
    'help.s5.p2': 'New URLs, measurement parameters, request profile or cleanliness policy create a separate profile. Settings and history are stored locally. Closing the tab does not stop the application; to exit, press Ctrl+C in its terminal window.',
    'help.clear': 'Delete local results',
    'help.clearHint': 'Deletes the database, profiles and exports but keeps settings and the denylist. Local results cannot be restored.',
    'footer.tagline': 'Full sweep · Repeated measurements · Your services',
    'target.name': 'Service name',
    'target.defaultName': 'Custom service',
    'target.remove': 'Remove service',
    'target.url': 'URL to check',
    'target.statuses': 'Allowed HTTP codes',
    'target.statusesPlaceholder': '200, 204 or 200-299',
    'target.contains': 'Text in response (optional)',
    'target.containsPlaceholder': 'For example: healthy',
    'target.advanced': 'Method, local headers and SHA-256',
    'target.method': 'Method',
    'target.protocol': 'Protocol',
    'target.headers': 'Service headers — JSON',
    'target.headersHint': 'Only safe HTTP headers are allowed; values are not exported, but the request still goes through a public proxy.',
    'target.sha256': 'Response body SHA-256 (optional)',
    'target.sha256Placeholder': 'Expected response hash',
    'error.app': 'Application error',
    'error.timeout': 'The request took too long; the operation may still finish in the background.',
    'error.network': 'The server is unreachable. Is the application still running?',
    'error.langPack': 'This language pack failed to load.',
    'error.maxTargets': 'Maximum 20 services.',
    'error.needTarget': 'At least one service is required.',
    'error.statusFormat': 'Enter HTTP codes, for example 200, 204 or 200-299.',
    'error.statusRange': 'HTTP codes must be between 100 and 599.',
    'error.headersJson': 'Service headers must be valid JSON.',
    'error.urlRequired': 'Enter a URL for every service.',
    'error.fileNotReady': 'The file is not ready yet.',
    'toast.saved': 'Settings saved.',
    'toast.exporting': 'Building files with the selected filters.',
    'toast.started': 'Start accepted. Progress will appear in a few seconds.',
    'toast.stopping': 'Stopping and saving completed checks.',
    'toast.cleared': 'Local results deleted: {count}.',
    'toast.sourcesReset': 'Built-in sources restored. Save the settings.',
    'toast.listLoaded': 'List loaded. It will be added during collection.',
    'sources.lines': 'lines',
    'sources.editorTitle': 'Editor',
    'sources.fileDropHint': 'or drag and drop file here (.txt, .list)',
    'report.statusDone': 'Done',
    'report.statusError': 'Error',
    'report.statusBlocked': 'Blocked',
    'report.statusEmpty': 'Empty',
    'report.statusNoValid': 'No valid addresses',
    'details.attemptNum': 'Attempt #{number}',
    'details.targetService': 'Service {number}',
    'details.time': 'Time',
    'details.bytes': 'Bytes',
    'details.status': 'Status',
    'details.passedRatio': '{passed} / {total} passed',
    'confirm.clear': 'Delete the local database, profiles and exports? Settings and the denylist will be kept.',
    'confirm.denylist': 'Add {count} selected proxies to the local denylist? Future collections, checks and exports will exclude them.',
    'nav.gateway': 'Rotating Gateway',
    'nav.mobile': 'Mobile & Clients',
    'scenario.title': 'One-Click Quick Scenarios',
    'scenario.subtitle': 'Preconfigured smart templates for popular workflows',
    'scenario.telegram': 'Telegram web page',
    'scenario.telegramDesc': 'Checks the public web page through the proxy; calls and the app protocol are not measured',
    'scenario.youtube': 'YouTube page + speed',
    'scenario.youtubeDesc': 'Page answer plus a separate download sample in Mbit/s; not a video quality guarantee',
    'scenario.anon': 'Anonymity screening',
    'scenario.anonDesc': 'Judge verified anonymity with strict DNSBL blacklist filtering',
    'scenario.scrape': 'High-throughput sweep',
    'scenario.scrapeDesc': '256 threads, 2s connect timeout, quick prefiltering for big lists',
    'scenario.custom': 'Custom Pro',
    'scenario.customDesc': 'Manual control over all check, identity and export parameters',
    'scenario.telegramHint': 'Checks that the public web page of the service answers through the proxy. Calls and the app protocol are not measured.',
    'scenario.youtubeHint': 'Checks that the page answers and measures a separate download sample in Mbit/s. Video quality is not guaranteed by this number.',
    'scenario.anonHint': 'Screens the exit address with a judge and DNSBL zones and keeps only the rows you asked for.',
    'scenario.scrapeHint': '256 workers, 2s connect timeout, prefiltering for big lists. No anonymity judge and no speed test.',
    'scenario.customHint': 'Manual control over all check, identity and export parameters',
    'scenario.applied': 'Scenario applied. Click Find and check to begin.',
    'scenario.customUnchanged': 'Custom settings unchanged; adjust the fields manually.',
    'scenario.version': 'Preset v{number}',
    'monitor.liveStream': 'Live Inspection Stream',
    'monitor.liveStreamIdle': 'Checked proxies appear here in real time with ping and status.',
    'monitor.liveStreamSource': 'Real measurement events, one per finished check',
    'monitor.job': 'Job',
    'code.title': 'Code',
    'view.label': 'View',
    'view.fresh': 'Fresh',
    'view.stale': 'Expired',
    'view.failed': 'Failed',
    'view.unknown': 'Unknown time',
    'view.all': 'All rows',
    'plan.title': 'Review check settings',
    'plan.help': 'This local review reads the current form without saving settings or contacting services.',
    'plan.bounds': 'Request counts cover service checks for one address. Optional checks and source downloads are separate.',
    'plan.example': 'Simulate the attempts',
    'plan.explain': 'Choose hypothetical outcomes in order. This example tests the threshold only.',
    'plan.fill': 'Pass the rest',
    'plan.undo': 'Undo step',
    'plan.reset': 'Reset',
    'plan.edit': 'Go to field',
    'plan.judge': 'Address verification service',
    'plan.invalid': 'Check this field · {field}',
    'plan.incomplete': 'Correct this setting before reviewing the plan.',
    'plan.error': 'Could not review the settings. Try again.',
    'plan.clean': 'No conflicts found in these settings.',
    'plan.attention': 'Settings to review · {count}',
    'plan.rules': 'Each service needs {required} of {attempts} successes. Allowed failures per service · {allowed}.',
    'plan.early': 'Early stopping enabled · {min}–{max} service requests per address.',
    'plan.full': 'Early stopping disabled · {max} service requests per address.',
    'plan.limits': 'Per request · {timeout} s total, up to {connect} s to connect, {bytes} bytes of response body.',
    'plan.head_body': 'HEAD does not return the required response body. Check the method and content rules.',
    'plan.contains_limit': 'The expected text in UTF-8 is longer than the response limit.',
    'plan.bodyless_status': 'The allowed HTTP statuses do not provide the required body.',
    'plan.duplicate_target': 'Repeats service {number} with the same request and checks.',
    'plan.url_fragment': 'The URL fragment after # is not sent to the server.',
    'plan.repeated_status': 'Repeated HTTP codes count only once.',
    'plan.connect_capped': 'The overall timeout shortens the connection timeout.',
    'plan.missing_judge': 'The selected anonymity level requires a verification service.',
    'plan.pending': 'Undecided',
    'plan.passed': 'Threshold met',
    'plan.failed': 'Threshold unreachable',
    'plan.next': 'Next · service {number}, attempt {attempt}.',
    'plan.stop': 'Stopped at service {number}, attempt {attempt}. Skipped · {count}.',
    'plan.end': 'All attempts complete.',
    'plan.counts': 'Passed {passed} · Failed {failed} · Left {left}',
    'plan.needed': 'Still needed · {count}',
    'movement.title': 'Changes by address',
    'movement.help': 'Compare the last check per address in two consecutive periods. Only the period and collection determine this list. The results table stays unchanged.',
    'movement.period': 'Days per period',
    'movement.search': 'Address or port',
    'movement.group': 'Change',
    'movement.reason': 'Last failure in the pair',
    'movement.threshold': 'Minimum change, ms',
    'movement.order': 'Order',
    'movement.byChange': 'New failures first',
    'movement.byLatency': 'Largest latency increase',
    'movement.byDate': 'Most recent',
    'movement.privacy': 'CSV contains filtered counts by group only. Latency is compared only for successful checks with known timing on both sides.',
    'movement.absent': 'No check',
    'movement.badThreshold': 'Enter a nonnegative difference in milliseconds.',
    'movement.summary': 'Addresses · {count}. Checked in both periods · {paired}.',
    'movement.limited': 'Partial history. A read limit was reached or unsupported addresses were omitted.',
    'movement.failed': 'Could not compare the periods. Check the collection and refresh.',
    'movement.regressed': 'New failure',
    'movement.recovered': 'Recovered',
    'movement.steady_pass': 'Both passed',
    'movement.steady_fail': 'Both failed',
    'movement.only_current': 'Current only',
    'movement.only_previous': 'Previous only',
    'movement.slower': 'Slower',
    'movement.faster': 'Faster',
    'trend.title': 'Measurement history',
    'trend.open': 'Analyze history',
    'trend.scope': 'Up to 200 saved checks through the selected measurement with the same profile, network, collection and access revision. Dates use local time.',
    'trend.window': 'Checks per period',
    'trend.before': 'Previous',
    'trend.recent': 'Latest',
    'trend.change': 'Change',
    'trend.passRate': 'Success rate',
    'trend.passCount': 'Passed',
    'trend.measured': 'With timing',
    'trend.delta': '{value} pp',
    'trend.content': 'Response size',
    'trend.longest': 'Longest failure streak',
    'trend.successRun': 'Latest streak · {count} successful',
    'trend.failureRun': 'Latest streak · {count} failed',
    'trend.causes': 'First recorded reason per failed check',
    'trend.method': 'The most recent group of checks is compared with the same number immediately before it. Latency uses timed successes only. No timing is shown as a dash.',
    'trend.short': 'At least 10 comparable checks are needed to compare two periods.',
    'trend.filter': 'History filter',
    'trend.download': 'Download CSV · {count} rows',
    'trend.private': 'Filtering affects only the list and CSV. CSV includes UTC time, outcome, latency and reason category. It omits addresses, names and original errors.',
    'trend.empty': 'No comparable measurements have been saved.',
    'trend.more': 'Showing the latest 200 comparable checks.',
    'trend.limited': 'The history read limit was reached. Statistics cover only the displayed records.',
    'trend.failed': 'Could not load measurement history. Try again.',
    'measure.threshold': 'Lowest service success rate · {actual}. Required · {required}.',
    'measure.revisionMismatch': 'This check used a different access revision.',
    'measure.revision': 'Access revision {number}',
    'measure.failed': 'Failed',
    'measure.content': 'Expected content is missing',
    'measure.hash': 'Response checksum mismatch',
    'measure.noStatus': 'No HTTP status',
    'measure.unnumbered': 'Unnumbered attempt',
    'measure.all': 'All attempts',
    'measure.failures': 'Failed attempts',
    'measure.successes': 'Successful attempts',
    'measure.service': 'Service',
    'measure.allServices': 'All services',
    'measure.inspectService': 'View saved attempts for {name}',
    'measure.filter': 'Filter attempts',
    'measure.invalid': 'Excluded {count} invalid, duplicate or transport-only records.',
    'measure.shown': 'Showing {shown} of {total}',
    'measure.empty': 'No attempts match this filter.',
    'measure.changed': 'This measurement changed or is no longer available. Refresh the table and select a row again.',
    'measure.unavailable': 'Could not load this measurement. Try again.',
    'ranking.title': 'Why this ranking?',
    'ranking.hint': 'Select a rating to see the factors behind it.',
    'ranking.score': 'Rank {value}',
    'ranking.help': 'Choose another result on this page or pin A to compare across pages. A pin keeps the values at the time you selected it. Changing filters clears it.',
    'ranking.first': 'Result A',
    'ranking.second': 'Compare with B',
    'ranking.none': 'No comparison',
    'ranking.pin': 'Pin A',
    'ranking.clear': 'Clear pin',
    'ranking.pinned': 'Pinned · {value}',
    'ranking.factor': 'Factor',
    'ranking.uptime': 'Past checks',
    'ranking.rarity': 'Rarity',
    'ranking.source': 'Source record',
    'ranking.total': 'Recommended score',
    'ranking.checks': 'Passed {passes} of {checks}',
    'ranking.estimated': 'Estimated from the current check only',
    'ranking.noHistory': 'No usable history',
    'ranking.families': 'Independent publishers · {count}',
    'ranking.noFamilies': 'No listing data. No reduction.',
    'ranking.sources': '{count} source ratings · {ratio} of the best rate',
    'ranking.noSources': 'No source statistics. Default rate 50%.',
    'ranking.tie': 'Equal scores. The table breaks ties by address.',
    'ranking.gap': '{side} leads by {gap} points.',
    'ranking.method': 'How scoring works',
    'ranking.formula': 'Quality is multiplied by three factors. Each factor equals 0.5 plus half of the corresponding ratio. Only the final score and displayed values are rounded.',
    'ranking.historyHelp': 'Past checks use the fraction that passed.',
    'ranking.rarityHelp': 'Rarity uses one divided by the square root of the number of independent publishers. Mirrors count once. Missing listing data uses one publisher.',
    'ranking.sourceHelp': 'The rate for each known source is (passes + 1) / (checks + 10). Their average is divided by the best source rate in the published snapshot.',
    'ranking.admission': 'The rating determines order. Check status and freshness are evaluated separately.',
    'countryRule.title': 'Country matching',
    'countryRule.endpoint': 'Endpoint address',
    'countryRule.exclude': 'Exclude unknowns',
    'countryRule.flag': 'Keep and flag for measurement',
    'countryRule.defaults': 'Restore country defaults',
    'countryRule.help': 'Select countries above. Rows show endpoint → exit. The country summary groups by endpoint. Choosing a country in that summary restores the default rules. No new checks run.',
    'countryRule.match.endpoint': 'Endpoint match',
    'countryRule.match.exit': 'Exit match',
    'countryRule.match.both': 'Both match',
    'countryRule.match.unverified': 'Unverified',
    'countryRule.match.needs_measurement': 'Needs measurement',
    'picked.copyScope': 'Copy scope',
    'picked.exportScope': 'Download scope',
    'pickedList.view': 'Open collection',
    'pickedList.title': 'Save to a private collection',
    'pickedList.open': 'Save to collection',
    'pickedList.target': 'Destination',
    'pickedList.new': 'Create a new collection',
    'pickedList.add': 'Add new addresses',
    'pickedList.compare': 'Preview to see which addresses are already in this collection.',
    'pickedList.fresh': 'New addresses · {count}',
    'pickedList.known': 'Already in the collection · {count}',
    'pickedList.ready': '“{name}” · New addresses to add — {count}. Already present — {known}.',
    'pickedList.allKnown': 'All selected addresses are already in “{name}”. Nothing to add.',
    'pickedList.done': '“{name}” · Added — {count}. Left unchanged — {known}.',
    'pickedList.changed': 'The collection changed or is no longer available. Preview it again or choose another collection.',
    'pickedList.uncertain': 'Could not confirm the save. Check the collection before trying again.',
    'pickedList.count': 'Addresses to save · {count}',
    'pickedList.help': 'All checked addresses in this review are included, even those hidden by search. The main selection and check settings stay unchanged.',
    'pickedList.review': 'Preview the name and check the selected measurements before saving.',
    'pickedList.stale': 'The selection or a measurement changed. Close this window and select the addresses again.',
    'pickedList.failed': 'Could not verify the selection. Check the name and try again.',
    'picked.title': 'Selected addresses',
    'picked.review': 'Review · {count} selected',
    'picked.here': 'On this page · {here}. Other pages · {other}.',
    'picked.help': 'Each address appears once. Position and latency refer to the measurement you selected. Uncheck addresses to leave them out.',
    'picked.where': 'Page',
    'picked.all': 'All selected',
    'picked.other': 'Other pages',
    'picked.order': 'Selection order',
    'picked.position': 'Original position',
    'picked.remove': 'Uncheck matches',
    'picked.keep': 'Keep only matches',
    'picked.revert': 'Restore checks',
    'picked.save': 'Use selection',
    'picked.saveCount': 'Use selection · {count}',
    'picked.summary': 'Will keep {count} and uncheck {removed}.',
    'picked.limit': 'Select up to 1,000 addresses. The previous selection was kept.',
    'picked.changed': 'The scope or selection changed. Close this review and check the table.',
    'picked.loading': 'The table is refreshing. Try again when it finishes.',
    'batchMarks.title': 'Review mark changes',
    'batchMarks.policy': 'Existing notes',
    'batchMarks.empty': 'Fill empty notes only',
    'batchMarks.replace': 'Replace existing notes too',
    'batchMarks.apply': 'Apply changes',
    'batchMarks.applyCount': 'Apply to {count} addresses',
    'batchMarks.retry': 'Review again',
    'batchMarks.clear': 'Clear notes',
    'batchMarks.newNote': 'New note',
    'batchMarks.rows': 'Rows in scope',
    'batchMarks.addresses': 'Distinct addresses',
    'batchMarks.changed': 'Addresses to change',
    'batchMarks.unchanged': 'Unchanged',
    'batchMarks.created_notes': 'Notes added',
    'batchMarks.overwritten_notes': 'Notes replaced',
    'batchMarks.cleared_notes': 'Notes cleared',
    'batchMarks.protected_notes': 'Existing notes kept',
    'batchMarks.ready': 'Each address is edited once. Undo the whole change from Action history.',
    'batchMarks.noop': 'Nothing would change.',
    'batchMarks.confirmClear': 'Clear {count} existing notes',
    'batchMarks.confirmReplace': 'Replace {count} existing notes',
    'batchMarks.conflict': 'The selection or marks changed. Preview again or refresh the table.',
    'batchMarks.invalid': 'Check your selection and text. Tags must be one line of up to 40 characters. Notes are limited to 2,000 characters.',
    'batchMarks.failed': 'Could not confirm the changes. Refresh the table before retrying.',
    'batchMarks.saving': 'Saving marks…',
    'batchMarks.done': 'Addresses changed · {count}',
    'limits.title': 'What if the success threshold changed?',
    'limits.help': 'This fixed selection keeps the same measurements. Only the success rule per service is evaluated. No other filters, settings or checks are changed.',
    'limits.unavailable': 'The number of attempts is missing or unsupported for this profile.',
    'limits.evidence': 'Full records · {complete}. Partial · {partial}. No usable attempts · {empty}.',
    'limits.omitted': 'Excluded attempts · {invalid} invalid or duplicate, {unnumbered} unnumbered.',
    'limits.value': 'Successes required per service · {k} of {n}',
    'limits.less': 'Require one fewer success',
    'limits.more': 'Require one more success',
    'limits.current': 'Current table threshold',
    'limits.reset': 'Current threshold',
    'limits.save': 'All thresholds as CSV',
    'limits.why': 'Only numbered attempts count. A pass or failure is certain if missing results cannot reverse it. Changes count only definite transitions.',
    'limits.gained': 'Definite failures that become passes compared with {base} of {n} · {count}.',
    'limits.lost': 'Definite passes that become failures compared with {base} of {n} · {count}.',
    'limits.compare': 'Thresholds where the outcome changes',
    'limits.short': '{k} of {n}',
    'limits.required': 'Threshold',
    'limits.passed': 'Passed',
    'limits.failed': 'Failed',
    'limits.unknown': 'Uncertain',
    'limits.service': 'Service',
    'targetIssues.title': 'Service measurements',
    'targetIssues.open': 'Inspect measurements',
    'targetIssues.kind': 'Measurement outcome',
    'targetIssues.issues': 'Any failed attempt',
    'targetIssues.reason': 'Failure reason',
    'targetIssues.any': 'All reasons',
    'targetIssues.empty': 'No measurements match these filters.',
    'targetIssues.help': 'One row per saved measurement, across all pages. The counts for each cause refer to individual failed attempts.',
    'targetHealth.title': 'Service diagnostics',
    'targetHealth.help': 'Review attempts from all pages without sending new requests to services.',
    'targetHealth.mode': 'Measurements to include',
    'targetHealth.all': 'All result states',
    'targetHealth.view': 'Current results tab',
    'targetHealth.service': 'Service {number}',
    'targetHealth.method': 'How to interpret these numbers',
    'targetHealth.compare': 'An address is comparable when this service was tested and another service responded successfully in the same measurement. Each address counts once.',
    'targetHealth.threshold': 'A warning requires at least five comparable addresses and no successful response from this service on at least 80% of them. This pattern alone cannot prove an outage.',
    'targetHealth.skips': 'A missing result after an early stop is counted as skipped. Invalid and duplicate attempt records are excluded. Mixed means both successes and failures within a single measurement.',
    'targetHealth.private': 'The CSV uses service numbers and totals. Names, URLs, addresses, filters and original errors are omitted.',
    'targetHealth.ratio': '{count} of {total}',
    'targetHealth.requests': 'Successful attempts · {ratio} ({percent})',
    'targetHealth.unmeasured': 'No valid attempts',
    'targetHealth.signal': 'Repeated failures',
    'targetHealth.notTested': 'No data',
    'targetHealth.success': 'All attempts passed',
    'targetHealth.notEnough': 'Limited comparison',
    'targetHealth.review': 'Some attempts failed',
    'targetHealth.isolated': 'This service never succeeded on {ratio} comparable addresses where another service succeeded.',
    'targetHealth.noPeers': 'No address had both a test of this service and a successful response from another service in the same measurement.',
    'targetHealth.passed_rows': 'All attempts passed',
    'targetHealth.failed_rows': 'All attempts failed',
    'targetHealth.mixed_rows': 'Mixed',
    'targetHealth.missing_rows': 'No record',
    'targetHealth.skipped_rows': 'Skipped after early stop',
    'targetHealth.reasons': 'Failed attempts by reason',
    'targetHealth.rate_limit': 'HTTP 429 · rate limit',
    'targetHealth.proxy_auth': 'HTTP 407 · proxy authentication',
    'targetHealth.http_5xx': 'HTTP 5xx · server error',
    'targetHealth.http_4xx': 'Other HTTP 4xx',
    'targetHealth.http_3xx': 'HTTP 3xx · redirect',
    'targetHealth.timeout': 'Timeout',
    'targetHealth.dns': 'DNS error',
    'targetHealth.tls': 'TLS error',
    'targetHealth.connect': 'Connection failed',
    'targetHealth.assertion': 'Unexpected response',
    'targetHealth.response_limit': 'Response too large',
    'targetHealth.tip.response_limit': 'Check the expected response size against the configured limit.',
    'targetHealth.other': 'Other or unknown',
    'targetHealth.tip.rate_limit': 'Check the service request limits and reduce the load.',
    'targetHealth.tip.proxy_auth': 'Check the proxy access settings.',
    'targetHealth.tip.http_5xx': 'Check the service status before drawing conclusions about the addresses.',
    'targetHealth.tip.assertion': 'Compare the expected content with a known good response.',
    'targetHealth.tip.tls': 'Check certificate validity and the system clock.',
    'targetHealth.tip.dns': 'Check the service hostname and DNS settings.',
    'targetHealth.tip.status': 'Check the target path and expected HTTP status codes.',
    'targetHealth.tip.transport': 'Compare the error patterns across services before assigning a cause.',
    'targetHealth.signals': 'Repeated failures on {count} services. Check these services and their response rules first.',
    'targetHealth.quiet': 'No service met the warning threshold.',
    'targetHealth.limited': 'Too few comparable addresses to identify a pattern.',
    'targetHealth.totals': '{services} services · {addresses} distinct addresses · {rows} measurements',
    'targetHealth.coverage': 'Early stops · {aborted}. Excluded attempt records · {invalid}.',
    'targetHealth.changed': 'Results changed. Refresh the diagnostics.',
    'targetHealth.empty': 'No measurements match this selection.',
    'targetHealth.failed': 'Could not read the recorded attempts. Refresh and try again.',
    'targetHealth.noTransfer': 'This profile does not check service responses.',
    'viewPair.title': 'Compare saved views',
    'viewPair.run': 'Compare',
    'viewPair.open': 'Compare views',
    'viewPair.help': 'Compare all matching rows in the local results. No new checks will run.',
    'viewPair.left': 'View A',
    'viewPair.right': 'View B',
    'viewPair.metric': 'Metric',
    'viewPair.addresses': 'Unique addresses',
    'viewPair.rows': 'Measurements',
    'viewPair.median': 'Median latency, ms',
    'viewPair.p95': '95th percentile, ms',
    'viewPair.samples': 'Rows with latency',
    'viewPair.settings': 'Differences in filters and columns',
    'viewPair.identical': 'Filters and columns match.',
    'viewPair.download': 'Summary CSV',
    'viewPair.note': 'Latency uses only rows with a recorded value. P95 is the time at or below which 95% of those measurements fall. CSV omits names, filters and addresses.',
    'viewPair.needTwo': 'Save at least two views to compare them.',
    'viewPair.distinct': 'Choose two different views.',
    'viewPair.published': 'Published results · compared {time}',
    'viewPair.legacy': 'Local results without a publication · compared {time}',
    'viewPair.overlap': 'Shared addresses · {shared} of {total} ({ratio})',
    'viewPair.empty': 'Neither view matches any rows.',
    'viewPair.noSnapshot': 'There are no readable local results yet.',
    'viewPair.noCollection': 'One of these views uses a collection that is missing on this device.',
    'viewPair.failed': 'Could not compare views. Try again.',
    'viewEdit.manage': 'Manage views',
    'viewEdit.search': 'Search names, countries, tags or collections',
    'viewEdit.open': 'Review',
    'viewEdit.empty': 'No saved views. Choose Save view in Results to keep your filters and columns.',
    'viewEdit.back': 'All views',
    'viewEdit.apply': 'Apply',
    'viewEdit.rename': 'Rename',
    'viewEdit.duplicate': 'Duplicate',
    'viewEdit.copyName': 'Copy of {name}',
    'viewEdit.update': 'Use current filters',
    'viewEdit.field': 'Setting',
    'viewEdit.saved': 'Saved',
    'viewEdit.current': 'In the table',
    'viewEdit.createHint': 'Save the current filters and columns under a new name.',
    'viewEdit.updateHint': 'Only changes are shown. Confirm to replace the saved settings with those in the table.',
    'viewEdit.replace': 'Save changes',
    'viewEdit.same': 'The table already uses these filters and columns.',
    'viewEdit.deleteHint': 'Delete this view? This cannot be undone. Results and collections will stay in place.',
    'viewEdit.changed': 'This view changed in another window. Load its latest version before editing.',
    'viewEdit.gone': 'This view has been deleted.',
    'viewEdit.taken': 'That name is taken. Enter a different one or update the saved view from Manage views.',
    'viewEdit.unavailable': 'Hidden view',
    'viewEdit.hidden': 'This record may contain sensitive or unsupported data. Only deletion is available.',
    'viewEdit.invalid': 'Check the name, filters and selected columns.',
    'viewEdit.reload': 'Load latest version',
    'viewEdit.saving': 'Saving…',
    'viewEdit.savedChanges': 'Changes saved.',
    'viewEdit.basis': 'Country based on',
    'viewEdit.exit': 'Exit address',
    'viewEdit.either': 'Endpoint or exit',
    'viewEdit.unknown': 'Unknown country',
    'viewEdit.include_unverified': 'Include unverified',
    'viewEdit.require_measurement': 'Require measurement',
    'results.views': 'Saved views',
    'views.export': 'Export saved views',
    'views.importPreviewTitle': 'Review saved views import',
    'views.importPreviewApply': 'Import views',
    'views.importPreviewUnchanged': 'No new saved views to import.',
    'views.importPreviewIncoming': 'Name in file',
    'views.importPreviewFinal': 'Name after import',
    'views.importPreviewAction': 'Action',
    'views.importPreviewAdd': 'Add',
    'views.importPreviewSkip': 'Identical view already saved',
    'views.importPreviewSaving': 'Importing saved views…',
    'views.imported': 'Saved views imported.',
    'views.fileInvalid': 'Invalid saved views file.',
    'views.importPreviewStale': 'Saved views changed after the preview. Preview the file again.',
    'views.fileUnavailable': 'Could not access saved views. Check access to the data folder.',
    'views.checkCredentials': 'Check saved view names and filters for credentials.',
    'results.viewSave': 'Save view',
    'results.viewName': 'View name',
    'results.viewApplied': 'View applied: {name}',
    'results.viewSaved': 'View saved: {name}',
    'results.viewDeleted': 'View deleted',
    'results.scope': 'Bulk scope',
    'scope.page': 'This page',
    'scope.selected': 'Selected',
    'scope.allMatching': 'All matching',
    'results.columns': 'Columns',
    'results.columnsSaved': 'Columns saved',
    'results.matrix': 'Targets matrix',
    'results.matrixHint': 'Choose a cell to inspect saved attempts. Each cell shows successes / attempts and median latency for successful attempts on this page.',
    'results.matrixIssues': 'Only failures or missing checks',
    'results.matrixClear': 'Every service passed every recorded attempt on this page.',
    'results.matrixClose': 'Close matrix',
    'results.tag': 'Tag',
    'results.untag': 'Remove tag',
    'results.note': 'Note',
    'results.favorite': 'Favourite',
    'results.unfavorite': 'Unfavourite',
    'results.exclude': 'Exclude from my list',
    'results.include': 'Return to my list',
    'results.bulkRecheck': 'Re-check',
    'results.bulkRecheckHint': 'Full re-check: the stored row and its freshness are updated.',
    'results.bulkDone': '{op}: {count} rows',
    'results.undo': 'Undo',
    'results.undone': 'Undone: {summary}',
    'results.nothingUndo': 'Nothing to undo',
    'results.history': 'Recent actions',
    'results.freshness': 'Freshness',
    'results.tagInput': 'Tag name',
    'results.noteInput': 'Note text',
    'results.selectionScopeHint': 'A selection belongs to the current scope. Changing filters or the generation clears it.',
    'results.selectionCleared': 'Selection cleared: the scope changed',
    'results.snapshotBroken': 'The published snapshot cannot be read; the table stays empty instead of showing unrelated rows.',
    'results.snapshotReason': 'Why the list is what it is: {reason}.',
    'results.detail.ok': 'the set was built and accepted',
    'results.detail.rejected': 'rows were rejected by the policy',
    'results.detail.all_expired': 'every row expired; a new check is needed',
    'results.detail.all_untrusted': 'no row has confirmed cleanliness',
    'results.detail.all_failed': 'every row failed its measurement',
    'results.detail.nothing_in_scope': 'the scope holds no address at all',
    'results.detail.empty_no_match': 'nothing matched the filters',
    'results.detail.no_snapshot': 'nothing has been published yet',
    'results.detail.pointer_unreadable': 'the publication pointer cannot be read',
    'quick.title': 'Quick test',
    'quick.volume': 'Volume: {targets} services x {attempts} attempts, at most {requests} requests, {seconds}s total',
    'quick.skipped': 'Not measured: reputation, anonymity, speed',
    'quick.recheckFull': 'Full re-check',
    'quick.recheckNote': 'A full re-check updates the stored row and its freshness.',
    'quick.storedNo': 'The stored row is not changed by this test',
    'connect.title': 'Connection path',
    'connect.pool': '1. Pool',
    'connect.client': '2. App or browser',
    'connect.fields': '3. Fields',
    'connect.route': '4. Route control',
    'connect.disconnect': '5. Disconnect',
    'connect.generation': 'Snapshot',
    'connect.routeText': 'Every new TCP connection rotates to the next working proxy. UDP is not supported.',
    'connect.disconnectText': 'Remove the proxy settings in your app, or stop the rotating proxy here.',
    'connect.stopGateway': 'Stop rotating proxy',
    'connect.startGateway': 'Start rotating proxy',
    'connect.gatewayStopped': 'Rotating proxy stopped',
    'connect.gatewayStarted': 'Rotating proxy is running.',
    'connect.lanOptIn': 'LAN mode is off: the rotating proxy listens on this computer only.',
    'connect.probeNote': 'The live feed and the quick test are Workbench probes, not your client traffic.',
    'connect.clientLine': 'Set {address} as the HTTP or SOCKS5 proxy of your app, browser or script.',
    'connect.gatewayOff': 'The rotating proxy is off, so there is no address to set yet.',
    'connect.fieldHost': 'Host:',
    'connect.fieldPort': 'Port:',
    'connect.fieldProtocol': 'Protocol:',
    'connect.protocols': 'HTTP and SOCKS5, TCP only',
    'connect.udpNo': 'UDP is not supported',
    'toast.scopeChanged': 'The scope changed; the action was not applied',
    'monitor.gaugeTitle': 'OVERALL PROGRESS',
    'monitor.proxiesFound': 'Matching proxies',
    'filter.all': 'All',
    'filter.blocked': '403, 429 or verification',
    'filter.transport_error': 'Connection failure',
    'filter.proxy_auth': 'Proxy authentication',
    'filter.rate_limit': 'Rate limit (429)',
    'filter.http_5xx': 'HTTP 5xx',
    'filter.hash_mismatch': 'SHA-256 mismatch',
    'filter.publishedAttempts': 'Only addresses in the published selection appear here. One matching failed attempt is enough, even if the address passed overall.',
    'filter.localAttempts': 'One matching failed attempt in the saved results is enough, even if the address passed overall.',
    'filter.fast': '⚡ Fast (<300ms)',
    'filter.socks5': '🔒 SOCKS5',
    'filter.http': '🌐 HTTP/S',
    'filter.elite': '🛡️ Elite',
    'filter.clean': '🧹 Verified clean IP',
    'filter.withSpeed': '🚀 With Speed',
    'results.test': 'Test',
    'results.testing': 'Testing…',
    'results.testOk': 'Alive ({ms} ms)',
    'results.testFail': 'Failed: {error}',
    'results.select': 'Select',
    'results.selectAll': 'Select all proxies on this page',
    'results.selectProxy': 'Select proxy {proxy}',
    'results.selectedRegion': 'Actions for selected proxies',
    'results.selectedCount': 'Selected: {count}',
    'results.copySelected': 'Copy Selected',
    'results.exportSelected': 'Download Selected',
    'results.banSelected': 'Add to Denylist',
    'results.clearSelection': 'Clear',
    'results.copyIpPort': 'IP:Port',
    'results.copyUrl': 'Protocol URL',
    'results.copyCurl': 'cURL command',
    'results.copyPython': 'Python snippet',
    'results.copyJson': 'JSON object',
    'recovery.rejected': 'Rejected by rules',
    'recovery.other': 'Other rules',
    'recovery.openRejected': 'Review rejections ({count})',
    'recovery.whyRejected': 'Saved measurements did not meet the current rules. First reason per row — {reasons}.',
    'marksFile.title': 'Back up personal marks',
    'marksFile.warning': 'The database backup excludes personal marks. This JSON file contains addresses and tags in plain text. Keep it private.',
    'marksFile.withNotes': 'Include note text in the file',
    'marksFile.export': 'Save marks to JSON',
    'marksFile.open': 'Restore marks',
    'marksFile.saving': 'Preparing the file…',
    'marksFile.saved': 'Download started for {n} addresses.',
    'marksFile.empty': 'No marks match the selected options.',
    'marksFile.preview': 'Review mark import',
    'marksFile.merge': 'Favorites and tags will be added to your lists. Nothing is deleted. This does not start a check.',
    'marksFile.fields': 'Fields to restore',
    'marksFile.tags': 'Tags',
    'marksFile.notes': 'Notes in file · {n}',
    'marksFile.replace': 'Replace conflicting local notes with those in the file',
    'marksFile.apply': 'Import marks',
    'marksFile.confirmReplace': 'Import and replace notes ({n})',
    'marksFile.select': 'Select at least one field.',
    'marksFile.invalid': 'Choose a valid Proxy Workbench marks file.',
    'marksFile.wrongPicker': 'Choose Restore marks to open this file.',
    'marksFile.large': 'Choose a marks file smaller than 32 MiB.',
    'marksFile.unchanged': 'No changes with these options.',
    'marksFile.change': 'Addresses to change · {n}. Nothing has been saved yet.',
    'marksFile.importing': 'Importing marks…',
    'marksFile.done': 'Updated {n} addresses. Undo this import in Results → Recent actions.',
    'marksFile.stale': 'The marks or options have changed. Preview the changes again.',
    'marksFile.total': 'Addresses in file',
    'marksFile.added': 'New entries',
    'marksFile.updated': 'Existing entries to update',
    'marksFile.unchangedCount': 'Unchanged entries',
    'marksFile.favorites_added': 'New favorites',
    'marksFile.tags_added': 'Tags to add',
    'marksFile.notes_added': 'Notes to add',
    'marksFile.notes_kept': 'Local notes kept on conflict',
    'marksFile.notes_replaced': 'Local notes to replace',
    'activity.title': 'Action history',
    'activity.open': 'Full history',
    'activity.latest': 'Review last undo',
    'activity.hint': 'The last 50 actions are kept locally. Search by action, local date or count.',
    'activity.search': 'Search history',
    'activity.category': 'Action',
    'activity.state': 'Status',
    'activity.period': 'Time range',
    'activity.any': 'All',
    'activity.anyTime': 'All dates',
    'activity.day': 'Last 24 hours',
    'activity.week': 'Last 7 days',
    'activity.month': 'Last 30 days',
    'activity.edit': 'Card edits',
    'activity.import': 'Mark import',
    'activity.exclusion': 'Exclusions',
    'activity.job': 'Jobs',
    'activity.other': 'Other action',
    'activity.review': 'Undo available for review',
    'activity.undone': 'Already undone',
    'activity.record': 'Record only',
    'activity.newest': 'Newest first',
    'activity.oldest': 'Oldest first',
    'activity.preview': 'Review undo',
    'activity.previewTitle': 'Review before undoing',
    'activity.back': 'Back to history',
    'activity.confirm': 'Confirm undo',
    'activity.loading': 'Checking…',
    'activity.saving': 'Undoing the action…',
    'activity.empty': 'No recent actions.',
    'activity.filtered': 'No actions match these filters.',
    'activity.range': '{start}–{end} of {count} matches · {total} saved',
    'activity.ready': 'These counts show the effect of undoing this action. Nothing has changed yet.',
    'activity.changed': 'The data changed after the preview. Preview again before confirming.',
    'activity.conflict': 'A later edit conflicts with this undo. Review newer actions first. Nothing has changed.',
    'activity.legacy': 'This older record lacks the information required for a safe undo.',
    'activity.unavailable': 'This action is unavailable for undo. Refresh the history.',
    'activity.failed': 'Could not complete the request. Refresh and check the history.',
    'activity.addresses': 'Addresses affected',
    'activity.favorites_added': 'Added to favorites',
    'activity.favorites_removed': 'Removed from favorites',
    'activity.tags_added': 'Tags restored',
    'activity.tags_removed': 'Tags removed',
    'activity.notes_restored': 'Notes restored',
    'activity.notes_cleared': 'Notes cleared',
    'activity.exclusions_added': 'Exclusions restored',
    'activity.exclusions_removed': 'Exclusions removed',
    'activity.denylist_removed': 'Local denylist rules removed',
    'edit.title': 'Personal marks',
    'edit.add': 'Add tag',
    'edit.remove': 'Remove tag “{tag}”',
    'edit.tags': 'Tags · {count}',
    'edit.save': 'Save marks',
    'edit.discard': 'Discard draft',
    'edit.draft': 'Draft',
    'edit.saving': 'Saving…',
    'edit.saved': 'Saved. You can undo this in Recent actions.',
    'edit.unsaved': 'Draft in this tab only. Reloading the page clears it.',
    'edit.restored': 'Draft restored in this tab.',
    'edit.conflict': 'The saved version has changed. Check the latest marks below.',
    'edit.keep': 'Keep my edits',
    'edit.use': 'Use saved version',
    'edit.review': 'Your draft is still above. Review both versions before saving.',
    'edit.reviewSave': 'Review the merged draft, then save it.',
    'edit.missing': 'The address is no longer available for editing. Your draft is still in this tab.',
    'edit.failed': 'Could not save. Your draft is still here. Try again.',
    'edit.notFavorite': 'Outside favorites',
    'edit.noNote': 'No note',
    'edit.readonly': 'View only. Editing requires a published result and readable local marks.',
    'edit.open': 'Edit marks for {proxy}',
    'personal.title': 'Favorites, tags and notes',
    'personal.mark': 'Personal marks',
    'personal.all': 'Any marks',
    'personal.favorite': 'Favorites',
    'personal.tagged': 'With tags',
    'personal.noted': 'With notes',
    'personal.unmarked': 'Without marks',
    'personal.tag': 'Exact tag',
    'personal.note': 'Text in notes',
    'personal.active': 'Search active',
    'personal.clear': 'Clear personal filters',
    'personal.private': 'Clear the note search before saving a view.',
    'personal.hint': 'All conditions apply together across all pages. Note searches stay in this tab.',
    'personal.byTag': 'Filter by tag {tag}',
    'freshFile.format': 'Fresh results file',
    'freshFile.save': 'Download fresh rows ({count})',
    'freshFile.saving': 'Preparing file…',
    'freshFile.archive': 'Original downloads contain the entire snapshot. {count} of {total} measurements are no longer current. For a filtered file, use Download fresh rows on the Fresh tab.',
    'freshFile.scope': 'All filtered pages in table order, regardless of the Top setting or selected checkboxes. Only measurements still current in both the table and the published snapshot. This leaves the original files unchanged.',
    'freshFile.none': 'No matching measurements are current in both the table and the snapshot.',
    'freshFile.limit': 'This file supports up to {limit} rows. Narrow the filters to continue.',
    'freshFile.changed': 'The measurements or filters changed. Review the refreshed table and try again.',
    'freshFile.failed': 'Could not prepare the file. Refresh the table and check the filters.',
    'freshFile.saved': 'Download started for {count} rows.',
    'recovery.active': 'Active filters',
    'recovery.search': 'Search',
    'recovery.protocol': 'Protocol',
    'recovery.quick': 'Quick filter',
    'recovery.hosting': 'Hosting',
    'recovery.latency': '≤ {value} ms',
    'recovery.remove': '{name} · {value} ×',
    'recovery.threshold': 'Success {value} → at least one',
    'recovery.reset': 'Clear filters, keep success threshold',
    'recovery.undo': 'Undo filter change',
    'recovery.noData': 'No saved profile yet. Open Scan to set up a check.',
    'recovery.emptyCollection': 'No visible results for this collection in the current snapshot. Check its addresses in Sources.',
    'recovery.emptyScope': 'The current scope contains no visible results before filters.',
    'recovery.filters': 'Filters hid all {count} rows. Remove a filter above to review the matching rows.',
    'recovery.view': 'Other statuses have matching rows.',
    'recovery.reasons': 'First filter to exclude each row — {reasons}. Other filters may still apply.',
    'recovery.status': 'After filtering — {statuses}.',
    'recovery.showAll': 'Show all statuses ({count})',
    'regions.details': 'All countries and statuses',
    'regions.count': 'Addresses',
    'regions.share': 'Share',
    'regions.order': 'Sort countries by',
    'regions.clear': 'Clear country filter',
    'regions.save': 'Save summary as CSV',
    'regions.scope': 'Across all pages, {total} addresses match the current view and filters. Choose a country to filter the table. The CSV contains only country codes and counts.',
    'regions.unlocated': 'Country unknown',
    'regions.other': 'Other countries',
    'regions.show': 'Show only {country}',
    'results.geoBarTitle': 'Country Distribution',
    'gateway.heading': 'Local Rotating Proxy Gateway',
    'gateway.lead': 'A local endpoint that rotates TCP connections through your pool of verified proxies. Use authenticated LAN mode to share it with a phone on the same network.',
    'gateway.protocols': 'HTTP & SOCKS5 TCP',
    'gateway.tabTelegram': 'Telegram',
    'gateway.tabCurl': 'cURL',
    'gateway.tabPython': 'Python',
    'gateway.tabBrowser': 'Browser & Apps',
    'gateway.openTelegram': 'Open in Telegram Desktop',
    'gateway.qrHint': 'With authenticated LAN mode, scan this QR to add the SOCKS5 gateway to Telegram mobile:',
    'gateway.copyCode': 'Copy Code',
    'gateway.copy': 'Copy address',
    'mobile.heading': 'Mobile Profiles & Client Configs',
    'mobile.lead': 'Client configs are fail-closed: an empty or expired pool blocks traffic instead of silently using DIRECT. The local gateway supports TCP, not UDP calls.',
    'mobile.singboxTitle': 'sing-box (iOS & Android)',
    'mobile.singboxDesc': 'Client config with an automatic proxy group; verify the client version and routing rules before enabling TUN mode.',
    'mobile.clashTitle': 'Clash / Mihomo',
    'mobile.clashDesc': 'Fail-closed URLTest group with fastest-latency selection; no implicit DIRECT fallback.',
    'mobile.telegramTitle': 'Telegram Mobile',
    'mobile.telegramDesc': 'Use the authenticated LAN QR for a TCP SOCKS5 connection. Calls and other UDP traffic are not provided by this gateway.',
    'mobile.copyConfig': 'Copy Config',
    'mobile.downloadConfig': 'Download File',
    'mobile.qrCode': 'QR Code for Phone',
    'mobile.guideTitle': 'How to setup on Mobile',
    'mobile.guideIos': '1. Install a supported client. 2. Import the fail-closed config or authenticated LAN QR. 3. Enable TUN mode after reviewing its rules.',
    'mobile.guideAndroid': '1. Install a supported client. 2. Add the config or authenticated LAN QR. 3. Connect; UDP applications need a different tunnel.',
    'tb.order': 'Order:',
    'tb.proto': 'Proto:',
    'tb.anon': 'Anon:',
    'tb.min': 'Success:',
    'tb.latency': 'Max latency:',
    'tb.top': 'Top:',
    'tb.hosting': 'Hosting:',
    'tb.copyPage': 'Copy page',
    'gateway.poolSize': 'Proxies in pool',
    'gateway.activeConns': 'Active sessions',
    'gateway.lanModeTitle': 'LAN Mode Inactive',
    'gateway.mobileUnavailableShort': 'Run GUI with --gateway-host 0.0.0.0 to enable mobile QR',
    'mobile.guideLead': 'Step-by-step instructions for popular mobile proxy clients',
    'mobile.ios1': 'Install sing-box or Shadowrocket from the App Store',
    'mobile.ios2': 'Import downloaded config file or scan LAN QR code',
    'mobile.ios3': 'Review routing rules and enable TUN VPN mode',
    'mobile.android1': 'Install sing-box or Hiddify from Google Play',
    'mobile.android2': 'Add profile via imported file or scan LAN QR code',
    'mobile.android3': 'Tap Connect to route traffic through the proxy pool',
    'toast.banned': 'Added {count} proxies to local denylist.',
    'toast.tested': 'Proxy test completed.',
    'region.top': '⭐ Top 5',
    'region.eu': '🇪🇺 Europe',
    'region.na': '🇺🇸 N. America',
    'region.asia': '🌏 Asia',
    'header.localBadge': 'LOCAL APP',
    'log.terminalTitle': 'Terminal Output — Log',
    'help.pipelineBadge': 'WORKFLOW',
    'region.cis': '🌐 CIS',

    // --- import with a preview, pools, schedules, keys, storage ---
    'nav.pools': 'Pools & Schedules',
    'nav.keys': 'API Keys',
    'common.cancel': 'Cancel',
    'common.close': 'Close',
    'fix.delta': 'Rejected rows {before} → {after}',
    'fix.undo': 'Undo last correction',
    'fix.reset': 'Review original',
    'fix.group': 'Rows to review',
    'fix.duplicates': 'Duplicates',
    'fix.hint': 'Enter one complete address without credentials. Corrections apply to this preview only. The original file stays unchanged.',
    'fix.recheck': 'Check correction',
    'fix.corrected': 'Corrected rows · {count}',
    'fix.json': 'JSON objects are numbered by position. String lists use text line numbers. Original values are hidden.',
    'fix.lines': 'Numbers refer to the first line of each record in the original file. Original values are hidden.',
    'fix.any': 'All reasons',
    'fix.range': '{start}–{end} of {count}',
    'fix.none': 'No matching records.',
    'fix.edit': 'Correct #{line}',
    'fix.first': 'Record #{line}',
    'fix.correction': 'Correction',
    'fix.original': 'First occurrence',
    'fix.prompt': 'Replacement for record #{line}',
    'fix.expired': 'This preview is out of date. Preview the list again.',
    'fix.failed': 'Could not read the rows. Preview the list again.',
    'fix.required': 'Enter the replacement address.',
    'fix.removal': 'Replace “{list}” and remove {count} addresses from this collection?',
    'fix.skipped': 'Skipped records · first {shown} of {total}',
    'fix.size': 'Import files must be at most 20 MiB.',
    'fix.emptyReplace': 'This would empty the collection. Fix the list before replacing it.',
    'restoreList.title': 'Recover removed addresses',
    'restoreList.help': 'Only addresses still in the local database can be copied. The original list and check settings stay unchanged.',
    'restoreList.scope': 'Copy to a private list',
    'restoreList.onlyMissing': 'Still missing from the original',
    'restoreList.all': 'All available removals',
    'restoreList.defaultName': 'Recovered · {id}',
    'restoreList.removed': 'Removed by this import',
    'restoreList.returned': 'Already back in the original list',
    'restoreList.unavailable': 'No longer in the local database',
    'restoreList.missing': 'Available and still missing',
    'restoreList.selected': 'Selected for the new list',
    'restoreList.view': 'Open recovered list',
    'restoreList.create': 'Create private list',
    'restoreList.review': 'Preview the new list to confirm the selection.',
    'restoreList.already': 'All available addresses are already in the original list. Choose all available removals to copy them.',
    'restoreList.unavailableAll': 'None of the removed addresses are still in the local database.',
    'restoreList.nameConflict': 'This name is taken. Enter a different name and preview again.',
    'restoreList.changed': 'The selection changed. Preview the list again before creating it.',
    'restoreList.failed': 'Could not build a recovery preview. Check the name and refresh the report.',
    'restoreList.uncertain': 'Could not confirm creation. Refresh the collection list before retrying.',
    'restoreList.ready': 'Addresses to copy to “{name}” · {count}',
    'restoreList.saving': 'Creating the collection…',
    'restoreList.done': 'Created “{name}” with {count} addresses.',
    'imports.search': 'List name or batch ID',
    'imports.committed': 'Applied',
    'imports.failed': 'Failed',
    'imports.cancelled': 'Cancelled',
    'imports.open': 'Open report',
    'imports.report': 'Import report',
    'imports.back': 'Back to history',
    'imports.merge': 'Merge',
    'imports.replace': 'Replace',
    'imports.rolledBack': 'The list was unchanged. Rejected rows in the preview · {count}.',
    'imports.incomplete': 'Saved row numbers · {count} of {total}.',
    'imports.download': 'Download CSV · {count} rows',
    'imports.historyError': 'Could not load import history. Try refreshing.',
    'imports.reportError': 'Could not read the saved report. Refresh or return to history.',
    'imports.csvError': 'Could not download the CSV. Try again.',
    'imp.title': 'Import a list from a file, with a preview',
    'imp.lead': 'TXT, URI, CSV and JSON. The preview reads the file and writes nothing: it says how many lines are valid, how many are duplicates and which line numbers are refused, and only the confirmation changes the list.',
    'imp.file': '↑ Choose a file to import',
    'imp.fileHint': 'or paste the text below (.txt, .list, .csv, .json)',
    'imp.collection': 'Into which list',
    'imp.format': 'Format',
    'imp.formatAuto': 'Detect automatically',
    'imp.mode': 'Mode',
    'imp.modeMerge': 'Merge — add, keep what is already in the list',
    'imp.modeReplace': 'Replace — the list becomes exactly this file',
    'imp.pasteTitle': 'Or paste the text',
    'imp.preview': 'Preview',
    'imp.apply': 'Apply to the list',
    'imp.mapping': 'Which column is which',
    'imp.mappingHint': 'The header could not be matched on its own. Choose the columns and preview again.',
    'imp.mappingHost': 'Host',
    'imp.mappingPort': 'Port',
    'imp.mappingScheme': 'Protocol (optional)',
    'imp.mappingCountry': 'Country (optional)',
    'imp.mappingNone': '— none —',
    'imp.mappingColumn': 'Column {name}',
    'imp.history': 'Import history',
    'imp.historyEmpty': 'No imports yet.',
    'imp.historyTitle': 'Past imports',
    'imp.historyBatch': 'Batch',
    'imp.historyState': 'State',
    'imp.historyCollection': 'List',
    'imp.historyWhen': 'When',
    'imp.historyRevision': 'Revision',
    'imp.summary': 'Preview: {valid} valid, {duplicates} duplicate, {rejected} refused, {removed} to be removed.',
    'imp.summaryReplace': 'Preview: {valid} valid, {duplicates} duplicate, {rejected} refused, {removed} will be REMOVED from the list.',
    'imp.nothingWritten': 'Nothing has been written yet — the list is unchanged.',
    'imp.noChanges': 'Nothing to apply: this import would change nothing.',
    'imp.needFile': 'Choose a file or paste the text first.',
    'imp.needMapping': 'Match the columns first — host and port are required.',
    'imp.rows': 'Lines',
    'imp.rejectedLines': 'Refused lines',
    'imp.added': 'Will be added',
    'imp.removed': 'Will be removed',
    'imp.unchanged': 'Already in the list',
    'imp.partial': 'The file has {count} refused lines. Applying will import only the usable ones.',
    'imp.applied': 'Imported: {added} added, {removed} removed, {rejected} refused.',
    'imp.replayed': 'This import was already applied: nothing was added a second time.',
    'imp.reason': 'Reason',
    'imp.digest': 'File digest',
    'imp.batch': 'Batch',
    'imp.duplicateInSource': 'Repeated inside the file',
    'imp.alreadyMember': 'Already in this list',
    'imp.formatError': 'Unreadable line',
    'imp.credentials': 'The row carries a login or a password',
    'imp.hostname': 'A name, not an address',
    'imp.private': 'Not a public address',
    'imp.missingField': 'A required field is missing',
    'pool.eyebrow': 'STEADY SUPPLY',
    'pool.title': 'Pools and schedules',
    'pool.lead': 'A named pool holds a chosen number of working proxies for one list and one check profile. A schedule says when work may run and how much it may spend.',
    'pool.listTitle': 'Pools',
    'pool.lead2': 'A pool is bound to one list and one profile: it never drifts to rows you did not ask for. "Hold" is the number of working proxies to keep, "reserve" is the standby in the background.',
    'pool.newName': 'Name of a new pool',
    'pool.collection': 'List',
    'pool.desired': 'Hold',
    'pool.reserve': 'Reserve',
    'pool.create': 'Create a pool',
    'pool.empty': 'No pools yet. Create one above.',
    'pool.detailTitle': 'Members and state of the selected pool',
    'pool.hold': 'Hold',
    'pool.state': 'State',
    'pool.served': 'Served',
    'pool.deficit': 'Short because',
    'pool.nextAttempt': 'Next attempt',
    'pool.start': 'Start and fill',
    'pool.refill': 'Top up now',
    'pool.recheck': 'Re-check the list',
    'pool.pause': 'Pause',
    'pool.saveTarget': 'Save the target',
    'pool.targetSaved': 'Target saved.',
    'pool.refilled': 'Topped up: {served} of {desired} in service.',
    'pool.rechecked': 'Re-check queued: {count} addresses.',
    'pool.started': 'Started.',
    'pool.paused': 'Paused.',
    'pool.members': 'Members',
    'pool.noMembers': 'The pool has no members yet.',
    'pool.removeMember': 'Remove from the pool',
    'pool.select': 'Select this pool',
    'pool.needProfile': 'A pool needs a check profile. Run a check first, then create the pool.',
    'pool.count': 'of',
    'pool.ready': 'ready for clients',
    'sched.title': 'Schedules',
    'sched.lead': 'A schedule answers "when may work run", not "run it": the run itself is the job layer\'s. The nearest run and the counters come from the scheduler, not from this page.',
    'sched.newName': 'Name of a new schedule',
    'sched.interval': 'Every N minutes',
    'sched.timezone': 'Time zone',
    'sched.pool': 'Pool',
    'sched.create': 'Create a schedule',
    'sched.empty': 'No schedules yet. Create one above.',
    'sched.next': 'Nearest run',
    'sched.reason': 'Why',
    'sched.runs': 'Runs',
    'sched.skipped': 'Skipped',
    'sched.last': 'Last run',
    'sched.enable': 'Enable',
    'sched.disable': 'Disable',
    'sched.runNow': 'Run now',
    'sched.remove': 'Remove',
    'sched.enabled': 'Enabled',
    'sched.disabled': 'Disabled',
    'sched.removed': 'Schedule removed.',
    'sched.runQueued': 'Run requested: {id}.',
    'sched.noNext': 'no next run',
    'sched.paused': 'paused',
    'gwb.title': 'What the rotating proxy serves',
    'gwb.lead': 'A binding pins the pool and the profile the rotating proxy offers. A pinned generation means "this exact export", so publishing a new run does not move a client that is already connected.',
    'gwb.pool': 'Pool',
    'gwb.profile': 'Check profile',
    'gwb.revision': 'Profile revision',
    'gwb.generation': 'Published generation',
    'gwb.apply': 'Apply and restart the listener',
    'gwb.applied': 'Binding saved{restarted}.',
    'gwb.unbound': 'The whole published list',
    'gwb.needsRestart': 'The rotating proxy is not running; the binding applies at the next start.',
    'keys.eyebrow': 'ACCESS CONTROL',
    'keys.title': 'API keys',
    'keys.createTitle': 'Issue a key',
    'keys.lead': 'A key is the identity your own programs present to /v1. The secret is shown once, at the moment it is issued, and is never stored anywhere you can read it back from.',
    'keys.bootstrapTitle': 'The first administrator key',
    'keys.bootstrapLead': 'This is the only action that needs no credential: the interface is a local, file-locked surface. Every key after this one is issued through the interface as an administrator.',
    'keys.bootstrap': 'Issue the first key',
    'keys.bootstrapDone': 'First administrator key {id} issued. The secret is below — save it now.',
    'keys.name': 'Name',
    'keys.ttl': 'Valid for, days (0 = forever)',
    'keys.purpose': 'What it is for',
    'keys.adminSecret': 'Administrator key (optional)',
    'keys.adminSecretHint': 'Leave empty to act as the installation\'s own administrator key. Paste a key to act as that one instead; it is kept in the page\'s memory and is never written to a file or a log.',
    'keys.permissions': 'Rights',
    'keys.permissionsHint': 'Nothing but a secret the programs actually need. A key with no rights answers 403 to everything — that is an empty grant, not an error.',
    'keys.create': 'Issue the key',
    'keys.presetRead': 'Read-only preset',
    'keys.presetFull': 'Full preset',
    'keys.listTitle': 'Your keys',
    'keys.apiUrl': 'Send the secret in the Authorization: Bearer header. A key in a query string is visible in every log on the way.',
    'keys.apiEndpoint': 'Base address: {url}/v1',
    'keys.empty': 'No keys yet.',
    'keys.state': 'State',
    'keys.prefix': 'Prefix',
    'keys.created': 'Created',
    'keys.expires': 'Expires',
    'keys.lastUsed': 'Last used',
    'keys.rights': 'Rights',
    'keys.rotate': 'Rotate',
    'keys.disable': 'Disable',
    'keys.enable': 'Enable',
    'keys.revoke': 'Revoke',
    'keys.remove': 'Delete',
    'keys.stateActive': 'active',
    'keys.stateDisabled': 'disabled',
    'keys.stateRevoked': 'revoked',
    'keys.stateExpired': 'expired',
    'keys.never': 'never',
    'keys.expiredAgo': 'expired {when}',
    'keys.usedAgo': '{when}',
    'keys.rotateAsk': 'Rotate {name}? The old secret stops working immediately; a new one is shown once.',
    'keys.revokeAsk': 'Revoke {name}? It keeps its metadata and its audit trail, and can never be used again.',
    'keys.disableAsk': 'Disable {name}? It can be enabled again later.',
    'keys.deleteAsk': 'Delete {name}? The row goes; the audit log keeps the history.',
    'keys.rotated': 'New secret of {name} — shown once.',
    'keys.disabled': '{name} disabled.',
    'keys.enabled': '{name} enabled.',
    'keys.revoked': '{name} revoked.',
    'keys.deleted': '{name} deleted.',
    'keys.secretTitle': 'Copy the secret now — it is not shown again',
    'keys.secretWarn': 'The verifier stored in the database is one-way: the program cannot show this secret again, and nobody — including this page — can recover it. If you lose it, issue a new key and disable this one.',
    'keys.copied': 'Secret copied.',
    'keys.auditTitle': 'Recent key operations',
    'keys.auditHint': 'What the keys did, and by which key. A full secret is never written here.',
    'keys.auditWhen': 'When',
    'keys.auditKey': 'Key',
    'keys.auditOperation': 'Operation',
    'keys.auditResult': 'Result',
    'keys.createdOk': 'Key {id} issued. The secret is below — save it now.',
    'maint.previewTitle': 'What will be deleted',
    'maint.preview': 'Preview',
    'maint.apply': 'Delete',
    'maint.restore': 'Restore',
    'maint.move': 'Move',
    'maint.name': 'Name',
    'maint.size': 'Size',
    'maint.protected': 'Kept, and why',
    'maint.total': 'Total to delete: {size}. The files below are not touched.',
    'maint.cleanupAsked': 'Preview ready. Nothing has been deleted yet.',
    'maint.cleanupDone': 'Deleted {count} items.',
    'maint.cleanupAsk': 'Delete these {count} items ({size})? Local results cannot be restored.',
    'maint.canceled': 'Canceled — nothing was deleted.',
    'maint.retentionTitle': 'Keep only fresh measurements',
    'maint.retentionLead': 'Preview the measurements and results matching your settings. Cleanup also trims older source history according to separate per-source limits.',
    'maint.keepDays': 'Keep measurements newer than, days (0 = any age)',
    'maint.keepNewest': 'Keep the newest N rows (0 = no reserve)',
    'maint.expiredOnly': 'Delete results only after they expire',
    'maint.vacuum': 'Compact the database file afterwards',
    'maint.retentionRows': '{table}: {rows} rows',
    'maint.retentionChanged': 'The number of rows selected for deletion has changed. Run the preview again.',
    'maint.retentionBlocked': 'Cleanup blocked. {refs} still reference rows in {table}.',
    'maint.table.results': 'Results',
    'maint.table.observations': 'Measurements',
    'maint.table.source_generation': 'Source snapshots',
    'maint.table.source_generation_entry': 'Entries in source snapshots',
    'maint.table.source_observation': 'Source fetches',
    'maint.retentionTotal': 'Rows selected for deletion: {rows}.',
    'maint.retentionNothing': 'This policy removes nothing.',
    'maint.retentionDone': 'Deleted {rows} rows. Database size changed from {before} to {after}.',
    'maint.backupsTitle': 'Local database backups',
    'maint.backupCreate': 'Create backup',
    'maint.backupSource': 'Use a local backup as the source',
    'maint.backupChoose': 'Choose a backup',
    'maint.backupBusy': 'Creating and verifying the backup…',
    'maint.backupLoading': 'Loading local backups…',
    'maint.backupDone': 'Verified backup saved to {path}.',
    'maint.backupEmpty': 'No local database backups yet.',
    'maint.backupDirectoryUnavailable': 'The local backup folder is unavailable.',
    'maint.backupDatabaseMissing': 'The local database has not been created yet.',
    'maint.backupVerificationFailed': 'The selected backup could not be verified.',
    'maint.restorePathsRequired': 'Enter a restore source and a destination folder.',
    'maint.backupCreateFailed': 'Could not create the backup. {error}',
    'maint.backupSelectionChanged': 'The selected backup has changed or is unavailable. Choose a backup again.',
    'maint.restoreTitle': 'Restore a database into a new folder',
    'maint.restoreLead': 'A restore never overwrites the folder you are working in: it writes a copy into a new, empty folder and leaves the current data exactly where it is. The copy goes through SQLite\'s own backup API, so a database with a write-ahead log is copied consistently.',
    'maint.restoreSource': 'Source: a .sqlite3 file or a data folder',
    'maint.restoreTarget': 'Target: a new, empty folder',
    'maint.restoreNote': 'Verified copy of {size} into {target}. The current data folder is untouched.',
    'maint.restoreConflicts': 'The target folder is not empty: {names}. Choose another one.',
    'maint.restoreDone': 'Restored into {target}.',
    'maint.moveTitle': 'Move the data folder',
    'maint.moveLead': 'The new folder is a copy, and a backup of the old database is written first. The old folder is never deleted by this action — that stays a separate, explicit step you take yourself.',
    'maint.moveTarget': 'New data folder',
    'maint.moveNote': 'Would copy {size} into {target}. Nothing has been written yet.',
    'maint.moveDone': 'Copied into {target}. {note}',
    'cat.scopeTitle': 'Your scope',
    'cat.scopeHint': 'An excluded address leaves the results table and every export of this interface, but is never deleted: it is still in the database and still in its list. This is not the local denylist — that forbids an address everywhere and for good.',
    'cat.scopeOpen': 'Excluded addresses…',
    'cat.scopeEmpty': 'Nothing is excluded from your scope.',
    'cat.scopeCount': '{count} excluded',
    'cat.scopeListTitle': 'Excluded addresses',
    'cat.scopeClearAll': 'Return all of them',
    'cat.scopeClearSource': 'Return the addresses of this source',
    'cat.scopeIncludeShared': 'Also exclude the addresses other sources also delivered',
    'cat.scopeSharedNote': 'Only addresses this source delivered alone are excluded by default; a shared address needs the explicit choice above.',
    'cat.scopeExcluded': 'Excluded {count} addresses ({unique} of them exclusive to this source).',
    'cat.scopeDone': 'Returned {count} addresses to the scope.',
    'cat.scopeNoSource': 'This source delivered nothing yet; there is nothing to exclude.',
    'cat.scopeSource': 'Source',
    'cat.scopeWhen': 'Since',
    'cat.scopeProxy': 'Address',
    'cat.scopeShared': 'shared',
    'pool.minimum': 'Minimum',
    'imp.proxy': 'Address',
    'error.fileTooLarge': 'The file is larger than 32 MB.',
    'gateway.restarted': 'The rotating proxy was restarted with it.',
    // Pools, schedules, jobs: what is in service and what is not.
    'pool.unit.endpoint': 'addresses',
    'pool.unit.exit': 'distinct exits',
    'pool.unit.ip': 'IP addresses',
    'pool.phase.active': 'in service',
    'pool.phase.reserve': 'reserve',
    'pool.phase.probation': 'on probation',
    'pool.phase.cooldown': 'resting',
    'pool.phase.prefiltered': 'prefiltered',
    'pool.phase.blocked': 'blocked',
    'pool.reasonAction': 'Top up the pool, or lower the target if this is expected.',
    'pool.noDeficit': 'The pool is at its target: nothing is missing.',
    'pool.onTarget': 'At target: {served} in service of {desired}.',
    'sched.resume': 'Resume',
    'sched.pause': 'Pause',
    'sched.runBlocked': 'A paused or disabled schedule does not run by hand.',
    'sched.overdue': 'missed',
    'sched.pauseReason': 'paused because',
    'sched.lostOnRestart': 'This database cannot hold {names}: a restart brings them back to their defaults. Everything else is kept.',
    'sched.keepsRuntime': 'Pause and daily budget survive a restart of the application.',
    'sched.pausedNow': 'Paused. The pause is kept across a restart.',
    'sched.resumedNow': 'Resumed.',
    'cat.support.supported': 'supported',
    'cat.support.needs-auth': 'needs an account',
    'cat.support.needs-adapter': 'no reader yet',
    'cat.support.unsupported': 'not a proxy list',
    'cat.support.experimental': 'experimental',
    'cat.supportHint': 'What this application can do with this record. Only "supported" records are collected.',
    'cat.filterSupport': 'Support',
    'cat.partial': 'partial',
    'cat.last304': 'Last-Modified/ETag answered 304: the saved body was kept',
    'cat.lastGood': 'last good',
    'cat.lastGoodHint': 'The generation that is still usable, with how many records it holds.',
    'cat.backoff': 'retry after',
    'gwb.rows': 'the listener can serve {count} rows now',
    'gwb.empty': 'the chosen pool is empty, so clients get nothing until it is filled',
    'gwb.emptyNote': 'Applied without a restart. The chosen pool serves nothing right now — the listener is fine, the pool is empty.',
    'gwb.appliedNote': 'Applied without a restart. The listener can serve {rows} rows now.',
    'connect.lanOn': 'LAN is on: listening on {host}, published as {published}',
    'connect.lanNoToken': 'LAN is on ({host}) but there is no password, so it is not offered as a phone connection',
    'jobs.title': 'Jobs and their progress',
    'jobs.lead': 'A job is the durable record of one run: its queue, its state and its events survive a restart. The counters below are read from that record, not cut out of the log text, and a button is only enabled when the job is in a state the action is legal from.',
    'jobs.empty': 'No jobs yet. A check or a pool re-check creates one.',
    'jobs.detail': 'Progress',
    'jobs.detailTitle': 'Progress and events of the selected job',
    'jobs.progressLabel': 'Items finished',
    'jobs.noSelection': 'Choose a job to see its progress and events.',
    'jobs.eventFilter': 'Events',
    'jobs.allEvents': 'All events',
    'jobs.transitions': 'Job transitions',
    'jobs.verdicts': 'Item outcomes',
    'jobs.issues': 'Issues and stops',
    'jobs.firstEvents': 'First',
    'jobs.latestEvents': 'Latest',
    'jobs.noMatchingEvents': 'No matching events.',
    'jobs.noEvents': 'No events yet.',
    'jobs.action.pause': 'Pause',
    'jobs.cliResume': 'To resume, repeat the original run command in the terminal.',
    'jobs.action.resume': 'Resume',
    'jobs.action.cancel': 'Cancel',
    'jobs.action.retry': 'Retry',
    'jobs.actionBlocked': 'Not available while the job is {state}.',
    'jobs.confirmCancel': 'Cancel job {id}? Finished measurements are kept.',
    'jobs.reviewPaused': 'Review paused jobs ({count})',
    'jobs.pausedOnly': 'Paused only',
    'jobs.newer': 'Newer',
    'jobs.older': 'Older',
    'jobs.noPaused': 'No jobs are paused.',
    'jobs.crashed': 'Interrupted',
    'jobs.resumeProgress': 'Finished {finished} of {total}. Remaining {left}.',
    'jobs.confirmResume': 'Resume job {id}? {counts} This queues the saved job and may send network requests.',
    'jobs.changed': 'The job changed. Review the refreshed counters before resuming.',
    'jobs.readFailed': 'Could not read jobs. Try refreshing.',
    'jobs.recovered': 'Recovered and paused {jobs} job(s). Kept {kept} measurements.',
    'jobs.recover': 'Find interrupted jobs',
    'jobs.state': 'State',
    'jobs.total': 'In the queue',
    'jobs.finished': 'Finished',
    'jobs.unfinished': 'Left',
    'jobs.elapsed': 'Elapsed',
    'jobs.remaining': 'Left to go',
    'jobs.slept': 'Asleep for',
    'jobs.lastSeq': 'Last event',
    'jobs.done.pause': 'Job {id} paused: {state}',
    'jobs.done.resume': 'Job {id} resumed: {state}',
    'jobs.done.cancel': 'Job {id} cancelled: {state}',
    'jobs.done.retry': 'Job {id} queued again: {state}',
    'diag.title': 'Why there is nothing to show',
    'diag.lead': 'One latest measurement per address in the selected profile, including addresses that did not reach the export. Table filters do not apply.',
    'diag.inspect': 'Profile diagnostics',
    'diag.published': 'Published profile.',
    'diag.local': 'Local profile without a publication.',
    'diag.ambiguous': 'No profile could be selected reliably. Results from different profiles are kept separate.',
    'diag.broken': 'The publication cannot be read. Measurements from other profiles are excluded.',
    'diag.sample': 'Addresses analyzed — {count} of {total}.',
    'diag.checked': 'Checked at publication — {count}',
    'diag.passed': 'Passed — {count}',
    'diag.exported': 'Exported — {count}.',
    'diag.truncated': 'Only the latest {count} addresses were considered.',
    'diag.skipped': 'Unreadable measurements skipped — {count}.',
    'diag.readFailed': 'Could not read the diagnostics. Refresh to try again.',
    'diag.noRows': 'No readable measurements for this profile.',
    'diag.loading': 'Reading the last run…',
    'diag.lossesTitle': 'Where addresses are lost, with an action for each reason',
    'diag.healthTitle': 'Health of this installation',
    'diag.ok': 'ok',
    'diag.failing': 'problem',
    'diag.noRun': 'Nothing has been measured yet, so there is no funnel to show. Start a check first.',
    'diag.noLosses': 'Nothing was lost: every address that entered the check reached the end.',
    'diag.entered': 'entered',
    'diag.lostAt': 'lost here',
    'diag.kept': 'kept',
    'diag.keptOf': 'Kept {kept} of {entered}',
    'diag.codeHint': 'The code is stable; the sentence is what the page shows.',
    'diag.stage.source': 'Sources',
    'diag.stage.download': 'Download',
    'diag.stage.parser': 'Reading the format',
    'diag.stage.scope': 'Your scope',
    'diag.stage.freshness': 'How fresh the proof is',
    'diag.stage.reputation': 'Reputation',
    'diag.stage.target': 'The service answered',
    'diag.stage.measurement': 'Measured',
    'diag.stage.budget': 'Budget',
    'diag.stage.export': 'Export',
    'diag.stage.device_network': 'Your network',
    'diag.stage.dns': 'Name resolution',
    'diag.stage.tcp': 'Connection',
    'diag.stage.handshake': 'Handshake',
    'diag.stage.tls': 'TLS',
    'diag.stage.assertion': 'The answer matched',
    'diag.stage.auth': 'Upstream authentication',
    'diag.stage.rate_limit': 'Rate limit',
    'diag.stage.environment': 'Environment',
    'diag.bundleTitle': 'Diagnostic package for a bug report',
    'diag.bundleLead': 'The package holds versions, the check scope, the job state, the funnel counters and a sample of rows. Passwords, tokens and authorization headers are replaced with "***", and the finished text is swept against the live secrets of this process before anything is written. You can delete anything in the preview before saving; the file is written into the data folder and sent nowhere.',
    'diag.bundleName': 'File name',
    'diag.bundlePreview': 'Preview',
    'diag.bundleSave': 'Save',
    'diag.bundleEdit': 'Let me remove lines before saving',
    'diag.bundleReady': 'Ready: {sample} of {total} rows, {redactions} secret(s) replaced, {canary} live secret(s) checked against.',
    'diag.bundleSaved': 'Saved to {path} as {name}.',
    'diag.bundleSavedShort': 'Saved {name} into the data folder.',
    'diag.bundleText': 'Package text, editable',
    'desk.title': 'The background layer',
    'desk.lead': 'The menu bar, the single instance, start at login and sleep/wake live in the background layer, not in this page. What it did is written to its own journal and shown here.',
    'desk.autostart': 'Start at login',
    'desk.autostartApply': 'Apply',
    'desk.autostartNote': 'What the login item says, and where its file is.',
    'desk.autostartUnavailable': 'Start at login is not configured for this platform.',
    'desk.autostartOn': 'Start when I log in',
    'desk.autostartOff': 'Do not start',
    'desk.autostartDone': 'Changed.',
    'desk.journalTitle': 'Journal of the background layer',
    'desk.journalEmpty': 'The background layer has written nothing yet.',
    'desk.state.on': 'background layer is running',
    'desk.state.off': 'background layer is not available',
    'desk.instance': 'Running instance',
    'desk.instanceNone': 'Not running under the background layer; this window is the interface on its own.',
    'desk.pid': 'process',
    'desk.tray': 'Menu bar',
    'desk.trayOn': 'drawn (process {pid})',
    'desk.trayOff': 'not drawn',
    'desk.version': 'Version',
    'desk.versionUnknown': 'unknown',
    'desk.data': 'Data folder',
    'desk.logs': 'Logs',
    'desk.mode': 'Why this folder',
    'desk.folderMismatch': 'Different data folder',
    'desk.folderMismatchNote': 'The background layer resolves another folder than this window uses. Its journal and login item belong to that one.',
    'desk.power': 'Power',
    'desk.onBattery': 'on battery',
    'desk.onMains': 'on mains',
    'desk.powerUnknown': 'the system reports nothing, so no power policy is applied',
    'desk.network': 'Network addresses',
    'desk.networkNone': 'none found',
    'workspace.personal.provider': "Provider",
    'workspace.personal.note': "Note",
    'workspace.personal.paidUntil': "Paid until",
    'workspace.personal.trafficLimitMb': "Traffic limit (MB)",
    'workspace.personal.thisSessionOnly': "This session only",
    'workspace.personal.systemPasswordStore': "System password store",
    'workspace.personal.encryptedFile': "Encrypted file",
    'workspace.personal.useOnlyTrustedProxiesTheOperator': "Use only trusted proxies. The operator and anyone monitoring an unencrypted HTTP or SOCKS5 connection can see your login and password.",
    'workspace.personal.addMyProxies': "Add my proxies",
    'workspace.personal.myProxies': "My proxies",
    'workspace.personal.close': "Close",
    'workspace.personal.working': "Working…",
    'workspace.personal.actionFailedCheckTheInputAnd': "Action failed. Check the input and password store, then reopen this panel to refresh.",
    'workspace.personal.encryptedStorageRequiresThePackagedCryptography': "Encrypted storage requires the packaged cryptography and SQLite support.",
    'workspace.personal.unlockedForThisAppUntilLocked': "Unlocked for this app until locked or closed. Select Encrypted file when importing.",
    'workspace.personal.lockFile': "Lock file",
    'workspace.personal.personalPwvHoldsTheAddressesNotes': "personal.pwv holds the addresses, notes and credentials. Use 12 or more characters. A lost passphrase cannot be recovered.",
    'workspace.personal.passphrase': "Passphrase",
    'workspace.personal.repeatPassphrase': "Repeat passphrase",
    'workspace.personal.unlockFile': "Unlock file",
    'workspace.personal.createEncryptedFile': "Create encrypted file",
    'workspace.personal.passphrasesDiffer': "Passphrases differ.",
    'workspace.personal.pasteHereTheOriginalLinesStay': "Paste here. The original lines stay hidden.",
    'workspace.personal.pasteAList': "Paste a list",
    'workspace.personal.orChooseATextFile': "Or choose a text file",
    'workspace.personal.valid': "Valid",
    'workspace.personal.withPassword': "With password",
    'workspace.personal.duplicates': "Duplicates",
    'workspace.personal.rejected': "Rejected",
    'workspace.personal.invalidLine': "Invalid line",
    'workspace.personal.line': "Line",
    'workspace.personal.reviewLines': "Review lines",
    'workspace.personal.chooseStorage': "Choose storage",
    'workspace.personal.systemPasswordStoreUnavailable': "System password store unavailable.",
    'workspace.personal.toSaveInAnEncryptedFile': "To save in an encrypted file, unlock it before pasting your list.",
    'workspace.personal.importValidLines': "Import valid lines",
    'workspace.personal.added': "Added",
    'workspace.personal.skipped': "· skipped",
    'workspace.personal.passwordStorage': "Password storage",
    'workspace.personal.sessionEntriesAndPasswordsAreLost': "Session entries and passwords are lost on exit.",
    'workspace.personal.stopCheck': "Stop check",
    'workspace.personal.total': "Total",
    'workspace.personal.working2': "Working",
    'workspace.personal.errors': "Errors",
    'workspace.personal.expiringIn3Days': "Expiring in 3 days",
    'workspace.personal.checkingProxies': "Checking proxies…",
    'workspace.personal.lastCheck': "Last check",
    'workspace.personal.copied': "Copied",
    'workspace.personal.privateGatewayRunningUntilStoppedOr': "Private gateway running until stopped or the app exits. Any local app can use it.",
    'workspace.personal.stopPrivateGateway': "Stop private gateway",
    'workspace.personal.couldNotApplyChangesTo': "Could not apply changes to",
    'workspace.personal.passwordsChanged': "Passwords changed",
    'workspace.personal.yourListIsEmpty': "Your list is empty.",
    'workspace.personal.all': "All",
    'workspace.personal.address': "Address",
    'workspace.personal.exitCountry': "Exit country",
    'workspace.personal.status': "Status",
    'workspace.personal.latency': "Latency",
    'workspace.personal.checked': "Checked",
    'workspace.personal.gatewayUsageLimitMb': "Gateway usage / limit (MB)",
    'workspace.personal.mine': "Mine",
    'workspace.personal.endpoint': "Endpoint",
    'workspace.personal.gateway': "Gateway",
    'workspace.personal.ms': "ms",
    'workspace.personal.dueSoon': "Due soon",
    'workspace.personal.limitReached': "Limit reached",
    'workspace.personal.exitLookupRequiresAnHttpsEcho': "Exit lookup requires an HTTPS echo service.",
    'workspace.personal.checkAllNow': "Check all now",
    'workspace.personal.checkSelected': "Check selected",
    'workspace.personal.startPrivateGateway': "Start private gateway",
    'workspace.personal.allowEveryAppOnThisComputer': "Allow every app on this computer to use this proxy until you stop the private gateway or quit Workbench?",
    'workspace.personal.editDetails': "Edit details",
    'workspace.personal.saveChanges': "Save changes",
    'workspace.personal.replaceAllFourFieldsForEvery': "Replace all four fields for every selected proxy, including blank values?",
    'workspace.personal.changePassword': "Change password",
    'workspace.personal.newPasswordForSelectedProxies': "New password for selected proxies",
    'workspace.personal.savePassword': "Save password",
    'workspace.personal.delete': "Delete",
    'workspace.personal.deleteSelectedProxiesAndTheirStored': "Delete selected proxies and their stored passwords?",
    'workspace.personal.export': "Export",
    'workspace.personal.anyoneWithThisFileCanRead': "Anyone with this file can read the passwords.",
    'workspace.personal.fileFormat': "File format",
    'workspace.personal.includePasswords': "Include passwords",
    'workspace.personal.downloadFile': "Download file",
    'workspace.personal.downloadAnyway': "Download anyway?",
    'workspace.personal.skipped2': "Skipped",
    'workspace.personal.selected': "Selected",
    'workspace.personal.checksSkipTheActiveGatewayExpired': "Checks skip the active gateway, expired proxies and pending deletions.",
    'workspace.personal.forChromePlaywrightOrPacSelect': "For Chrome, Playwright or PAC select one working proxy with a password.",
    'workspace.personal.siteToCheck': "Site to check",
    'workspace.personal.useThisHttpsTargetAsAn': "Use this HTTPS target as an IP echo for local exit-country lookup",
    'workspace.personal.acceptsASinglePublicAddressOr': "Accepts a single public address or an ip or origin JSON field. No extra request. Traffic totals cover this gateway only and do not enforce a cap.",
    'workspace.personal.unchecked': "Unchecked",
    'workspace.personal.working3': "Working",
    'workspace.personal.checkFailed': "Check failed",
    'workspace.personal.wrongLoginOrPassword': "Wrong login or password",
    'workspace.personal.loginRequired': "Login required",
    'workspace.personal.domainNotResolved': "Domain not resolved",
    'workspace.personal.unavailable': "Unavailable",
    'workspace.personal.blocked': "Blocked",
    'workspace.personal.expired': "Expired",
    'workspace.personal.timedOut': "Timed out",
    'workspace.personal.targetUnavailable': "Target unavailable",
    'workspace.personal.networkDown': "Network down",
    'workspace.personal.passwordStoreLocked': "Password store locked",
    'workspace.personal.passwordDeletionPending': "Password deletion pending",
    'workspace.personal.localCountryDatabaseUnavailableExitCountry': "Local country database unavailable. Exit country was not measured.",
    'workspace.personal.invalidAddress': "Invalid address",
    'workspace.personal.invalidLoginOrPasswordFormat': "Invalid login or password format",
    'workspace.personal.unsupportedProtocol': "Unsupported protocol",
    'workspace.personal.duplicate': "Duplicate",
    'workspace.personal.differentPasswordsForOneLogin': "Different passwords for one login",
    'workspace.personal.lineTooLong': "Line too long",
    'workspace.personal.previewExpiredPasteTheListOr': "Preview expired. Paste the list or choose the file again.",
    'workspace.personal.chooseAFileUpTo2': "Choose a file up to 2 MB.",
    'workspace.personal.importUpTo1000Lines': "Import up to 1,000 lines at a time.",
    'workspace.personal.checkTheProviderAndNoteDo': "Check the provider and note. Do not enter addresses or credentials.",
    'workspace.personal.enterAnHttpOrHttpsAddress': "Enter an HTTP or HTTPS address without login details or a fragment.",
    'workspace.personal.passwordStoreUnavailable': "Password store unavailable.",
    'workspace.personal.waitForTheCurrentCheckTo': "Wait for the current check to finish.",
    'workspace.personal.checkThisProxyFirst': "Check this proxy first.",
    'workspace.personal.stopThePrivateGatewayFirst': "Stop the private gateway first.",
    'workspace.personal.disconnectTheProviderBeforeChangingManaged': "Disconnect the provider before changing managed passwords.",
    'workspace.personal.use12To1024Characters': "Use 12 to 1,024 characters.",
    'workspace.personal.wrongPassphraseOrDamagedFile': "Wrong passphrase or damaged file.",
    'workspace.personal.theFileChangedOnDiskReopen': "The file changed on disk. Reopen it before making changes.",
    'workspace.personal.unableToSaveCheckDiskSpace': "Unable to save. Check disk space and reopen the encrypted file.",
    'workspace.personal.theEncryptedFileExceeds64Mb': "The encrypted file exceeds 64 MB. Reopen it to restore the previous list.",
    'workspace.personal.editEncryptedEntriesSeparately': "Edit encrypted entries separately.",
    'workspace.provider.couldNotUpdateWebshareCheckThe': "Could not update Webshare. Check the connection and password store.",
    'workspace.provider.providersWebshare': "Providers · Webshare",
    'workspace.provider.thisSession': "This session",
    'workspace.provider.systemPasswordStore': "System password store",
    'workspace.provider.storage': "Storage",
    'workspace.provider.syncReplacesOrRemovesProviderManaged': "Sync replaces or removes provider-managed entries missing from the new list. Manual entries are preserved.",
    'workspace.provider.new': "New",
    'workspace.provider.changed': "· changed",
    'workspace.provider.unchanged': "· unchanged",
    'workspace.provider.removed': "· removed",
    'workspace.provider.manualMatchesSkipped': "· manual matches skipped",
    'workspace.provider.loading': "Loading…",
    'workspace.provider.unlockTheEncryptedFileFirst': "Unlock the encrypted file first.",
    'workspace.provider.someCredentialsStillNeedDeletionUnlock': "Some credentials still need deletion. Unlock the store and retry.",
    'workspace.provider.retryCleanup': "Retry cleanup",
    'workspace.provider.systemVaultUnavailableSelectThisSession': "System vault unavailable. Select this session.",
    'workspace.provider.refreshEveryHourWhileWorkbenchRuns': "Refresh every hour while Workbench runs",
    'workspace.provider.managedEntries': "Managed entries",
    'workspace.provider.lastSuccessfulSync': "· Last successful sync",
    'workspace.provider.refreshWebshare': "Refresh Webshare",
    'workspace.provider.disconnectAccount': "Disconnect account",
    'workspace.provider.removeTheApiKeyAndKeep': "Remove the API key and keep current proxies as manual entries?",
    'workspace.provider.webshareApiKey': "Webshare API key",
    'workspace.provider.readTheDirectProxyListFrom': "Read the direct proxy list from proxy.webshare.io. The key stays in the selected store after confirmation.",
    'workspace.provider.previewList': "Preview list",
    'workspace.provider.connectAndImport': "Connect and import",
    'workspace.provider.checkYourApiKeyAndPlan': "Check your API key and plan permissions.",
    'workspace.provider.theProviderSentAnIncompleteOr': "The provider sent an incomplete or unexpected list.",
    'workspace.provider.theListExceedsTheTimeSize': "The list exceeds the time, size or 1,000-row limit.",
    'workspace.provider.theProviderRequestedAPauseTry': "The provider requested a pause. Try again in an hour.",
    'workspace.provider.noValidEntriesThePreviousList': "No valid entries. The previous list is unchanged.",
    'workspace.provider.checkExistingAddressesOrDisconnectThe': "Check existing addresses or disconnect the previous account.",
    'workspace.provider.unlockThePasswordStore': "Unlock the password store.",
    'workspace.provider.waitForTheCurrentOperationTo': "Wait for the current operation to finish.",
    'workspace.provider.stopThePrivateGatewayBeforeUpdating': "Stop the private gateway before updating its account.",
    'workspace.provider.theListChangedOrThePreview': "The list changed or the preview expired. Preview again.",
    'workspace.lan.turnOffLanAccess': "Turn off LAN access",
    'workspace.lan.allowAgain': "Allow again",
    'workspace.lan.allowLanAccess': "Allow LAN access",
    'workspace.lan.passwordRequiredOnlyShareTheQr': "Password required. Only share the QR code with trusted devices.",
    'workspace.lan.theNetworkChangedLanAccessWas': "The network changed. LAN access was closed. Allow access on the new network?",
    'workspace.lan.moveTheGatewayToAddressDevices': "Move the gateway to {address}? Devices that can reach this address can connect with the new password. Current connections will close. Only allow access on a trusted network.",
    'workspace.traffic.requests': "Requests",
    'workspace.traffic.sent': "Sent",
    'workspace.traffic.received': "Received",
    'workspace.traffic.lastHour': "Last hour",
    'workspace.traffic.last24Hours': "Last 24 hours",
    'workspace.traffic.bytes': "bytes",
    'workspace.traffic.totalTraffic': "Total traffic",
    'workspace.traffic.noEntriesYet': "No entries yet.",
    'workspace.traffic.previous': "Previous",
    'workspace.traffic.next': "Next",
    'workspace.traffic.period': "Period",
    'workspace.traffic.minutes': "· minutes",
    'workspace.traffic.hours': "· hours",
    'workspace.traffic.localTime': "Local time",
    'workspace.traffic.attempts': "Attempts",
    'workspace.traffic.traffic': "Traffic",
    'workspace.traffic.otherProxies': "Other proxies",
    'workspace.traffic.sinceStartupEachConnectionAttemptCounts': "Since startup. Each connection attempt counts separately. One client request may use several attempts.",
    'workspace.traffic.highestFirst': "Highest first",
    'workspace.traffic.proxy': "Proxy",
    'workspace.traffic.tunnel': "Tunnel",
    'workspace.traffic.completed': "Completed",
    'workspace.traffic.stopped': "Stopped",
    'workspace.traffic.empty': "Empty",
    'workspace.traffic.error': "Error",
    'workspace.traffic.completedAt': "Completed at",
    'workspace.traffic.type': "Type",
    'workspace.traffic.outcome': "Outcome",
    'workspace.traffic.privateGateway': "Private gateway",
    'workspace.traffic.poolGateway': "Pool gateway",
    'workspace.traffic.requestsAndErrors': "Requests and errors",
    'workspace.traffic.topProxies': "Top proxies",
    'workspace.traffic.recentRequests': "Recent requests",
    'workspace.traffic.sinceStartup': "Since startup",
    'workspace.traffic.filteredHttpRequests': "HTTP requests with sign-in headers removed since startup",
    'workspace.traffic.filteredHttpReason': "The gateway removed cookies or authorization headers because the proxy could read them over plain HTTP. Use HTTPS for sign-in.",
    'gateway.localPac': 'Save local gateway PAC',
    'gateway.localClash': 'Save local gateway Clash',
    'gateway.localProfileHint': 'These files use the current local gateway and contain no password. If required, enter workbench and the current gateway password in your client. Download a new file after a port change.',
    'rowQueue.wait': 'Waiting for the current scan to finish',
    'rowQueue.queued': 'Queued for recheck',
    'rowQueue.cancel': 'Cancel pending rechecks',
    'rowQueue.summary': 'Rechecks completed: {done}. Skipped: {skipped}.',
    'rowQueue.hint': 'A newer result, a changed profile or a stopped scan can invalidate a pending recheck.',
    'rowQueue.full': 'Recheck queue full. Wait or cancel pending checks.',
    'workspace.live.title': "Active connections",
    'workspace.live.intro': "Show destinations for one running gateway. The list is cleared when you leave this tab.",
    'workspace.live.show': "Show connections",
    'workspace.live.gateway': "Gateway or group",
    'workspace.live.destination': "Destination",
    'workspace.live.rule': "Matched rule",
    'workspace.live.exact': "Exact match",
    'workspace.live.suffix': "Domain suffix",
    'workspace.live.cidr': "Subnet",
    'workspace.live.exit': "Exit",
    'workspace.live.duration': "Duration, s",
    'workspace.live.end': "Close connection",
    'workspace.live.confirm': "Close this connection? Transfers in progress will stop.",
    'workspace.live.gone': "This connection is no longer active.",
    'workspace.live.closed': "Connection closed.",
    'workspace.live.auto': "Refresh every 5 seconds",
    'workspace.live.failed': "Could not confirm the gateway state. Refresh before trying again.",
    'workspace.live.empty': "No active connections on this listener.",
    'workspace.live.emptyGroups': "Running groups with no available proxies",
    'workspace.meter.title': "Check provider usage",
    'workspace.meter.provider': "Provider label at connection time",
    'workspace.meter.from': "From (UTC, inclusive)",
    'workspace.meter.until': "Until (UTC, exclusive)",
    'workspace.meter.billed': "Billed bytes, optional",
    'workspace.meter.build': "Calculate usage",
    'workspace.meter.sessions': "Completed sessions",
    'workspace.meter.failedBytes': "Bytes in failed requests",
    'workspace.meter.delta': "Billed minus measured bytes",
    'workspace.meter.note': "Enter the provider label, including an old label if it has changed. Choose one store and the billing period. Use the same scope as the invoice.",
    'workspace.meter.complete': "Usage for the selected period",
    'workspace.meter.partial': "Incomplete coverage. Only confirmed totals are shown. Invoice comparison is unavailable.",
    'workspace.meter.no_data': "No measured usage in this period.",
    'workspace.meter.no_sessions': "No completed sessions for this provider in this period.",
    'workspace.meter.history_start': "The period begins before the available history.",
    'workspace.meter.session_overlap': "A session crosses a boundary. Include the whole session.",
    'workspace.meter.unfinished_session': "A session is still running or did not close normally.",
    'workspace.meter.unverified_session': "The clock or counters could not be verified.",
    'workspace.meter.invalid': "Check the provider, time range and invoice. The end cannot be in the future.",
    'workspace.meter.failed': "Could not read the usage history. Check that the selected store is available.",
    'workspace.meter.saveError': "Could not save the usage report.",
    'workspace.failures.title': "Local check failures",
    'workspace.failures.hint': "Read saved attempts for one job, including rows omitted from the published results. Row numbers are positions within that job. Nothing is rechecked or exported.",
    'workspace.failures.empty': "No jobs with saved checks.",
    'workspace.failures.job': "Check job",
    'workspace.failures.all': "All issues",
    'workspace.failures.item': "Row in job",
    'workspace.failures.unavailable': "No conclusive result",
    'workspace.failures.limited': "The service requested a pause (HTTP 429). This may have interrupted a check before a result was saved.",
    'workspace.failures.failed': "Could not read the selected job. Refresh the list.",
    'workspace.meter.since': "Usage history starts at this time (UTC)",
    'workspace.comparison.residential': 'Residential',
    'workspace.comparison.filterNoFacts': 'No local network data. Only unknown addresses can match.',
    'workspace.comparison.badFacts': 'Cannot read the local network data. Check the file.',
    'workspace.comparison.endpointType': 'Proxy address network',
    'workspace.attempt.pick': 'Attempt',
    'workspace.attempt.open': 'Explain',
    'workspace.attempt.title': 'Row {row}, attempt {attempt}',
    'workspace.attempt.gone': 'This saved attempt is no longer available. Refresh the report.',
    'workspace.attempt.duration': 'Duration',
    'workspace.attempt.elapsed': 'Time from start',
    'workspace.attempt.origin': 'Likely cause',
    'workspace.attempt.capped': 'Up to 32 recorded attempts per row are available here. Timings are shown only when measured.',
    'workspace.attempt.verdict.positive': 'Check passed',
    'workspace.attempt.verdict.negative': 'Check failed',
    'workspace.attempt.verdict.undetermined': 'Inconclusive',
    'workspace.attempt.owner.proxy': 'Proxy',
    'workspace.attempt.owner.network': 'Network',
    'workspace.attempt.owner.site': 'Target service',
    'workspace.attempt.owner.proxy_or_site': 'Proxy or target service',
    'workspace.attempt.owner.local': 'Local check',
    'workspace.attempt.owner.unknown': 'Unknown',
    'workspace.attempt.stage.dns': 'Name resolution',
    'workspace.attempt.stage.connect': 'TCP connection to proxy',
    'workspace.attempt.stage.handshake': 'Proxy handshake',
    'workspace.attempt.stage.tls': 'TLS with target service',
    'workspace.attempt.stage.response': 'HTTP response',
    'workspace.attempt.stage.transfer': 'Response body transfer',
    'workspace.attempt.stage.checks': 'Response validation',
    'workspace.attempt.state.passed': 'Passed',
    'workspace.attempt.state.failed': 'Failed',
    'workspace.attempt.state.stopped': 'Stopped',
    'workspace.attempt.state.skipped': 'Not needed',
    'workspace.attempt.state.not_reached': 'Not reached',
    'workspace.attempt.state.unknown': 'No data',
    'workspace.attempt.kind.proxy_auth': 'Proxy authentication required',
    'workspace.attempt.kind.proxy_rejected': 'Proxy rejected the request',
    'workspace.attempt.kind.rate_limit': 'Request limit reached',
    'workspace.attempt.kind.target_unavailable': 'Service unavailable',
    'workspace.attempt.kind.latency': 'Latency limit exceeded',
    'workspace.attempt.kind.blocked': 'Access denied',
    'workspace.attempt.kind.budget': 'Check budget exhausted',
    'workspace.attempt.kind.size_rule': 'Response size outside limits',
    'workspace.attempt.kind.format': 'Unexpected response format',
    'workspace.attempt.kind.http_status': 'Unexpected HTTP status',
    'workspace.attempt.kind.incomplete': 'Incomplete check',
    'workspace.attempt.kind.device_network': 'Device network unavailable',
    'workspace.attempt.kind.dns': 'Name resolution failed',
    'workspace.attempt.kind.tcp': 'TCP connection failed',
    'workspace.attempt.kind.handshake': 'Handshake failed',
    'workspace.attempt.kind.protocol': 'Protocol error',
    'workspace.attempt.kind.tls': 'TLS error',
    'workspace.attempt.kind.timeout': 'Timed out',
    'workspace.attempt.kind.other': 'Other error',
    'workspace.stability.first': 'First confirmed check',
    'workspace.stability.averageDay': 'Mean latency over 24 hours',
    'workspace.stability.averageWeek': 'Mean latency over 7 days',
    'workspace.stability.streak': 'Consecutive confirmed proxy failures',
    'workspace.stability.measured': '{time} across {count} successful checks',
    'workspace.attempt.integrity.matched': 'The response matches the SHA-256 reference.',
    'workspace.attempt.integrity.length_matched': 'The length matches. The contents were not verified.',
    'workspace.attempt.integrity.hash_mismatch': 'The SHA-256 digest differs from the reference.',
    'workspace.attempt.integrity.longer': 'The response is longer than expected.',
    'workspace.attempt.integrity.shorter': 'The response is shorter than expected.',
    'workspace.attempt.integrity.unverified': 'Insufficient evidence to verify the response.',
    'workspace.stability.criteria': 'Requires at least 5 confirmed checks in 7 days. At least 80% of the last 10 must pass. The latest confirmed check must be a success in the last 24 hours.',
    'workspace.stability.meetsFilter': 'Meets the stability filter',
    'workspace.stability.belowFilter': 'Does not meet the stability filter or lacks enough history',
    'workspace.stability.publishedOnly': 'Publish check results to filter by confirmed history.',
    'workspace.pause.public': 'Proxies paused after repeated failures',
    'workspace.pause.unknown': 'Could not check the failure history.',
    'workspace.pause.skipped': 'Skipped due to repeated proxy failures on the last run',
    'workspace.pause.earliest': 'Earliest retry',
    'workspace.pause.note': 'Three confirmed proxy failures in a week trigger a 15-minute pause. Each further failure doubles it, up to 6 hours. A confirmed success clears it. Website and network errors do not count.',
    'workspace.group.target': 'Successful check for',
    'workspace.group.targetGone': 'Saved check unavailable',
    'workspace.group.targetInvalid': 'The check profile changed. Refresh and choose the check again.',
    'workspace.group.targetHelp': 'Uses a confirmed response from the current publication. If the check changes, this group stays empty until you select a valid check.',
    'workspace.purchase.networkExpected': 'Expected proxy address network',
    'workspace.purchase.notRequested': 'Skip this comparison',
    'workspace.purchase.checkPublic': 'Compare with the local public list',
    'workspace.purchase.addressHint': 'Compares the saved proxy address, including protocol and port. The exit IP may differ. No requests are sent.',
    'workspace.purchase.publicTitle': 'In the public list',
    'workspace.purchase.notListed': 'No match in this list',
    'workspace.purchase.match': 'Matches the order',
    'workspace.purchase.mismatchType': 'Different network type',
    'workspace.purchase.noPublic': 'Public list unavailable. The comparison is inconclusive.',
    'workspace.purchase.noNetwork': 'Local network data unavailable. The address type is unknown.',
    'workspace.purchase.itemNumber': 'Item number',
    'workspace.jobs.skippedPause': 'Skipped due to confirmed proxy failures',
    'workspace.jobs.emptyQueue': 'No eligible entries remained. The previous publication was kept.',
    'workspace.vpn.localRoutes': 'Check device routes',
    'workspace.vpn.localRoutesConfirm': 'Read the routing table on this computer once? The check makes no changes. Only counts and findings appear in the panel.',
    'workspace.vpn.localRoutesScope': 'This check excludes the tunnel plan and system proxy. VPN protection remains unverified.',
    'workspace.vpn.localRoutesFailed': 'Could not read or interpret the local routes. Try again or review a saved route export.',
    'workspace.vpn.localRoutesReview': 'Some routes need review',
    'workspace.traffic.refresh': "Refresh",
    'workspace.traffic.gatewayTraffic': "Gateway traffic",
    'workspace.traffic.couldNotLoadGatewayStatistics': "Could not load gateway statistics.",
    'workspace.traffic.bothGatewaysAreOff': "Both gateways are off.",
    'workspace.traffic.updated': "Updated",
    'workspace.traffic.upTo200RecentRequestsWithout': "· Up to 200 recent requests without destination addresses. Counters reset on restart.",
    'workspace.notice.available': "Version {version} available",
    'workspace.notice.seeTheReleasePageForDetails': "See the release page for details.",
    'workspace.notice.downloadOnGithub': "Download on GitHub ↗",
    'workspace.notice.skipThisVersion': "Skip this version",
    'workspace.notice.checkGithubDaily': "Check GitHub daily",
    'workspace.notice.githubReceivesARequestForThe': "GitHub receives a request for the latest release. No files are installed.",
    'workspace.notice.checkNow': "Check now",
    'workspace.notice.checking': "Checking…",
    'workspace.notice.versionNotifications': "Version notifications",
    'workspace.notice.checkFailedTryAgainLater': "Check failed. Try again later.",
    'workspace.notice.versionSkipped': "Version skipped.",
    'workspace.notice.youHaveTheLatestVersion': "You have the latest version.",
    'workspace.notice.couldNotCompleteTheRequestTry': "Could not complete the request. Try again.",
    'workspace.clients.copyPython': "Copy Python",
    'workspace.clients.selectAndCopyTheCodeManually': "Select and copy the code manually.",
    'workspace.clients.pythonAndTheLocalGateway': "Python and the local gateway",
    'workspace.clients.usePython311WithThis': "Use Python 3.11+ with this checkout installed. These examples connect to 127.0.0.1 on port 8899. Set PROXY_WORKBENCH_GATEWAY_PORT for a different port. Keep the gateway password in PROXY_WORKBENCH_GATEWAY_TOKEN. Never enter an API key here.",
    'workspace.clients.checkTheLocalPool': "Check the local pool",
    'workspace.clients.startTheGatewayInProxyWorkbench': "Start the gateway in Proxy Workbench.",
    'workspace.clients.checkItsPortAndPasswordSettings': "Check its port and password settings.",
    'workspace.clients.runTheSnippetInPython': "Run the snippet in Python.",
    'workspace.clients.youShouldSeeAPositiveNumber': "You should see a positive number of available proxies.",
    'workspace.clients.ifThePoolIsEmptyRun': "If the pool is empty, run a scan and check the gateway filters.",
    'workspace.clients.createARequestsSession': "Create a Requests session",
    'workspace.clients.installRequestsInYourPythonEnvironment': "Install requests in your Python environment.",
    'workspace.clients.checkThePoolUsingTheFirst': "Check the pool using the first example.",
    'workspace.clients.runThisCodeAndUseSession': "Run this code and use session inside the with block.",
    'workspace.clients.theSessionPrintsTheLocalGateway': "The session prints the local gateway address.",
    'workspace.clients.ifTheImportFailsCheckWhich': "If the import fails, check which Python environment runs the script.",
    'workspace.clients.createAnHttpxClient': "Create an HTTPX client",
    'workspace.clients.activateTheProjectEnvironment': "Activate the project environment.",
    'workspace.clients.checkTheLocalPool2': "Check the local pool.",
    'workspace.clients.runThisCodeAndUseClient': "Run this code and use client inside the with block.",
    'workspace.clients.httpxReadyConfirmsClientCreationNo': "HTTPX ready confirms client creation. No website is queried.",
    'workspace.clients.forAnAuthenticationErrorCheckThe': "For an authentication error, check the gateway password in the client environment.",
    'workspace.clients.launchChromiumWithPlaywright': "Launch Chromium with Playwright",
    'workspace.clients.installPlaywrightAndItsChromiumBrowser': "Install playwright and its Chromium browser.",
    'workspace.clients.runTheExampleInASynchronous': "Run the example in a synchronous Python script.",
    'workspace.clients.chromiumStartsInTheBackgroundPrints': "Chromium starts in the background, prints its version and closes.",
    'workspace.clients.ifChromiumIsMissingRunPython': "If Chromium is missing, run python -m playwright install chromium.",
    'workspace.clients.connectAScrapyProject': "Connect a Scrapy project",
    'workspace.clients.checkThePoolInTheScrapy': "Check the pool in the Scrapy environment.",
    'workspace.clients.appendTheSnippetToYourProject': "Append the snippet to your project settings.py.",
    'workspace.clients.runYourExistingSpiderAgainstA': "Run your existing spider against a site you may access.",
    'workspace.clients.requestsUseTheLocalGatewayAutomatic': "Requests use the local gateway. Automatic request retries are disabled.",
    'workspace.clients.checkForAnotherMiddlewareThatChanges': "Check for another middleware that changes the proxy. Do not log request headers.",
    'workspace.alerts.title': "Local alerts",
    'workspace.alerts.enable': "Enable alerts",
    'workspace.alerts.done': "Check completed",
    'workspace.alerts.failed': "Check failed",
    'workspace.alerts.services': "Pool minimums and missed schedules",
    'workspace.alerts.servicesHelp': "Set Minimum on each pool. Zero turns off alerts for that pool. Get one alert when service drops below the minimum and one when it recovers. Two missed or failed runs in a row trigger a schedule alert. Each type is limited to once an hour per pool or schedule.",
    'workspace.alerts.poolLow': "Pool below minimum. In service {n}, minimum {min}.",
    'workspace.alerts.poolRecovered': "Pool recovered. In service {n}, minimum {min}.",
    'workspace.alerts.scheduleMissed': "Schedule missed or failed at least {n} runs in a row.",
    'workspace.alerts.limits': "Below minimum and recovery",
    'workspace.alerts.minimum': "Minimum matching results",
    'workspace.alerts.minRate': "Minimum match rate (%)",
    'workspace.alerts.metric': "Measure",
    'workspace.alerts.count': "Match count",
    'workspace.alerts.rate': "Match rate (%)",
    'workspace.alerts.invalidRate': "Enter a whole number from 1 to 100.",
    'workspace.alerts.help': "Alerts work only while Workbench is open. The threshold uses matches before the export limit. The percentage is the share of all checked candidates that matched. Only full checks qualify. Recovery requires comparable checks with the same threshold.",
    'workspace.alerts.system': "Enable system notifications",
    'workspace.alerts.disable': "Turn off system notifications",
    'workspace.alerts.denied': "System notifications are blocked in browser settings. In-app alerts still work.",
    'workspace.alerts.unsupported': "System notifications are unavailable here. You can use in-app alerts.",
    'workspace.alerts.memory': "Browser storage is unavailable. Changes last only in this tab.",
    'workspace.alerts.invalid': "Enter a whole number from 1 to 999,999.",
    'workspace.alerts.send': "Test alert",
    'workspace.alerts.test': "Test alert received.",
    'workspace.alerts.history': "Recent alerts",
    'workspace.alerts.clear': "Clear history",
    'workspace.alerts.empty': "No alerts yet.",
    'workspace.alerts.match': "Check complete. Matching results: {n}.",
    'workspace.alerts.unknown': "Check ended. No confirmed total.",
    'workspace.alerts.low': "Below minimum. {n} matches, minimum {min}.",
    'workspace.alerts.recovered': "Minimum reached again. {n} matches, minimum {min}.",
    'workspace.alerts.matchRate': "Check complete. {n} of {checked} matched ({rate}%).",
    'workspace.alerts.lowRate': "Below minimum. {n} of {checked} matched ({rate}%), minimum {min}%.",
    'workspace.alerts.recoveredRate': "Minimum reached again. {n} of {checked} matched ({rate}%), minimum {min}%.",
    'workspace.issue.title': "Report a problem",
    'workspace.issue.editor': "Review and edit your report",
    'workspace.issue.steps': "Steps to reproduce",
    'workspace.issue.expected': "Expected result",
    'workspace.issue.actual': "Actual result",
    'workspace.issue.note': "Remove private details before copying. Your edits are copied exactly as written. GitHub opens a blank form. Paste the report there and review it before posting publicly.",
    'workspace.issue.copy': "Copy report",
    'workspace.issue.github': "Open blank GitHub issue ↗",
    'workspace.issue.failed': "Could not load diagnostics. You can still describe the problem.",
    'workspace.issue.manual': "Select and copy the report manually.",
    'workspace.glossary.anonymity': "The judge compares what it sees through the proxy with a direct request. This rating does not prove privacy.",
    'workspace.glossary.judge': "A judge is a service that echoes the IP address and headers it receives. Enable it only if you trust the operator.",
    'workspace.glossary.dnsbl': "A DNS blocklist lookup sends the address being checked to a DNS provider. A missing entry does not prove the address is safe.",
    'workspace.glossary.session': "A sticky session keeps the same proxy for related connections while it is available. The session can expire.",
    'workspace.glossary.pac': "A PAC file tells a browser which proxy to use. Check the rules before enabling it.",
    'workspace.glossary.more': "Open the local guide",
    'workspace.glossary.hint': "Explain this setting",
    'workspace.gatewayRecovery.occupied': "Port {port} is in use. The gateway did not start.",
    'workspace.gatewayRecovery.failed': "Could not start the gateway on port {port}.",
    'workspace.gatewayRecovery.stalled': "The gateway on port {port} is not responding. Waiting for a safe restart.",
    'workspace.gatewayRecovery.wake': "Gateway restarted on port {port} after waking.",
    'workspace.gatewayRecovery.network': "Gateway restarted on port {port} after a network change.",
    'workspace.gatewayRecovery.failure': "Gateway recovered on port {port}.",
    'workspace.gatewayRecovery.free': "Choose an available port",
    'workspace.personal.exportTemplate': "Export template",
    'workspace.personal.templateExample': "Example with fictional data",
    'workspace.personal.templateSave': "Save template",
    'workspace.personal.templateLoad': "Load template",
    'workspace.personal.templateInvalid': "Use each field once. Separate fields with spaces or : / @ , ; |",
    'workspace.personal.templateCredentials': "Select Include passwords to export logins or passwords.",
    'workspace.personal.templateEncoding': "Special characters in logins, passwords and notes use percent encoding.",
    'workspace.personal.mixedImportHint': "Paste one proxy per line, a labeled provider message, or CSV/TSV with column names.",
    'workspace.personal.ambiguousColumns': "Which column is the login? Add a header or select the column order and paste again.",
    'workspace.personal.columnOrder': "Column order for the next paste or file",
    'workspace.personal.autoDetect': "Detect automatically",
    'workspace.personal.invalidTable': "Check the column names, separators and number of fields.",
    'workspace.comparison.matrix': "Compare by sample size",
    'workspace.comparison.matrixHint': "Select 2–5 providers and 1–10 profiles. Each pair uses up to N of its latest saved checks in 7 days.",
    'workspace.comparison.matrixEmpty': "Checks for at least two named providers are needed in the last 7 days.",
    'workspace.comparison.sample': "Checks per pair, N (1–500)",
    'workspace.comparison.build': "Build report",
    'workspace.comparison.badRate': "Enter a rate of 0 or between 0.0000005 and 100000 USD per GB.",
    'workspace.comparison.complete': "All pairs reached N checks.",
    'workspace.comparison.incomplete': "Unequal samples possible. Pairs below N",
    'workspace.comparison.totals': "All selected profiles",
    'workspace.comparison.observations': "Saved checks / target",
    'workspace.comparison.shortfall': "Missing checks",
    'workspace.comparison.median': "Median latency, ms",
    'workspace.comparison.p95': "P95 latency, ms",
    'workspace.comparison.proxyErrors': "Proxy errors",
    'workspace.comparison.siteErrors': "Site errors",
    'workspace.comparison.networkErrors': "Network errors",
    'workspace.comparison.otherErrors': "Other failures",
    'workspace.comparison.totalCost': "Est. cost, USD",
    'workspace.comparison.sampleHelp': "Success rate excludes inconclusive checks. Latency uses timed successes only. Costs use recorded response bodies only. A dash means no data.",
    'workspace.comparison.matrixConfirm': "The HTML file includes provider names, sites, profile IDs and any rates entered. Save it?",
    'workspace.personal.templateLibrary': "Saved templates",
    'workspace.personal.templateChoose': "Choose a template",
    'workspace.personal.templateAdd': "Add to library",
    'workspace.personal.templateRemove': "Remove from library",
    'workspace.personal.templateShare': "Download template as JSON",
    'workspace.personal.templateStorageError': "Cannot access saved templates. You can still load and download files.",
    'workspace.personal.templateLibraryFull': "32 templates saved. Remove one to add another.",
    'workspace.personal.templateFileError': "Choose a valid TXT pattern or a version 1 JSON template.",
    'workspace.provider.cheapHint': "Read active proxies from api.proxy-cheap.com. The API key and secret stay in the selected store after confirmation.",
    'workspace.provider.secret': "API secret",
    'workspace.provider.fewer': "The provider returned fewer active entries. Review the changes before removing saved proxies.",
    'workspace.provider.review': "Review changes",
    'workspace.provider.apply': "Apply changes",
    'workspace.stability.title': 'Proxy stability',
    'workspace.stability.day': 'Passed / measured in 24 hours',
    'workspace.stability.week': 'Passed / measured in 7 days',
    'workspace.stability.last': 'Last confirmed success',
    'workspace.stability.score': 'Score out of 100',
    'workspace.stability.hint': 'The score is the success percentage for up to 10 latest confirmed checks. Site errors, network problems and unclear outcomes are excluded.',
    'workspace.stability.empty': 'No confirmed proxy checks in the available history.',
    'workspace.stability.partial': 'Only part of the saved history was read. Counts and scores may be incomplete.',
    'workspace.vpn.open': "VPN setup",
    'workspace.vpn.title': "VPN setup · preview",
    'workspace.vpn.off': "Device VPN is off. This check does not change routing, DNS or the firewall.",
    'workspace.vpn.trust': "Select up to 30 personal proxies you trust. Only successful checks from the last 15 minutes are shown.",
    'workspace.vpn.core': "External core",
    'workspace.vpn.notInstalled': "No verified core. Install the pinned version with the vpn command before checking the configuration.",
    'workspace.vpn.check': "Check configuration",
    'workspace.vpn.noEntries': "Check your proxies in My proxies first.",
    'workspace.vpn.allow': "I trust these personal proxies for this operation.",
    'workspace.vpn.checked': "The core accepted the configuration. Device traffic has not been tested.",
    'workspace.vpn.failed': "Check the installation and refresh the list of eligible proxies.",
    'workspace.vpn.download': "Save device profile",
    'workspace.vpn.note': "The file includes server addresses. Protect it. A profile alone does not confirm that your device routes traffic through it.",
    'workspace.vpn.passwordWarning': "Save readable logins and passwords in this file? Anyone with access to it can use them.",
    'workspace.vpn.format': "Device profile format",
    'workspace.vpn.links': "Personal proxy links",
    'workspace.vpn.use': "Uses mihomo (GPL-3.0) as a separate process. Proxy Workbench is independent of its authors.",
    'workspace.comparison.saveJson': "Save report as JSON",
    'workspace.comparison.jsonConfirm': "This file includes provider names, site origins, profile IDs and rates for the local audit. Save it?",
    'workspace.provider.limits': "Provider limits",
    'workspace.provider.limitHint': "Simultaneous checks per provider for this session. Leave blank for the shared limit of 8.",
    'workspace.provider.limitEmpty': "Set provider names in My proxies before choosing limits.",
    'workspace.provider.active': "In progress",
    'workspace.provider.queued': "Waiting",
    'workspace.provider.limitSave': "Save limits",
    'workspace.provider.limitReset': "Reset limits",
    'workspace.provider.limitSaved': "Limits saved for this session.",
    'workspace.vpn.devices': "Device access",
    'workspace.vpn.localNote': "Only clients on this computer can open this link. It cannot be used directly on a phone. Keep the link private.",
    'workspace.vpn.issue': "Create local subscription",
    'workspace.vpn.duration': "Lifetime in minutes",
    'workspace.vpn.revoke': "Revoke",
    'workspace.vpn.revokeConfirm': "Revoke access to future downloads? This cannot erase previously downloaded files.",
    'workspace.vpn.grantWarning': "This link gives access to the selected profile until expiry or revocation. Create it?",
    'workspace.vpn.issued': "Copy this link now. It will not be shown again.",
    'workspace.vpn.expires': "Expires",
    'workspace.vpn.noDevices': "No active subscriptions.",
    'workspace.vpn.revokeAll': "Revoke all subscriptions",
    'workspace.evidence.title': "Review leak and route evidence",
    'workspace.evidence.description': "Select saved files for local analysis. No network test runs. A report may come from another device or another connection.",
    'workspace.evidence.leaks': "Leak observations · JSON, up to 64 KiB",
    'workspace.evidence.conflicts': "Route export · up to 512 KiB",
    'workspace.evidence.read': "Analyze selected files",
    'workspace.evidence.invalid': "Select a supported file within the size limit.",
    'workspace.evidence.unknown': "Insufficient evidence",
    'workspace.evidence.failure': "Leak signal",
    'workspace.evidence.success': "No leak observed in this sample",
    'workspace.evidence.conflict': "Route conflict detected",
    'workspace.evidence.consistent': "No conflict observed in this snapshot",
    'workspace.evidence.noTunnel': "These observations cannot authorize a system VPN or prove leak protection.",
    'workspace.evidence.demo': "Synthetic observations only",
    'workspace.evidence.download': "Download redacted checks",
    'workspace.provider.limitPersistentHint': "Save limits in the unlocked encrypted file. If you also set a session limit, the lower one applies.",
    'workspace.provider.limitStored': "Limits saved in the encrypted file.",
    'workspace.provider.limitDamaged': "Saved limits are unreadable. Reset them to remove the damaged settings.",
    'workspace.provider.limitEffective': "Effective limit",
    'workspace.provider.limitResetFile': "Reset limits in the encrypted file",
    'workspace.provider.limitSaveFile': "Save limits in the encrypted file",
    'workspace.purchase.renewalDays': "Review expirations for this many days, including today",
    'workspace.purchase.renewalHint': "You can leave the refund deadline blank. The renewal review uses saved expiration dates in UTC and checks from the last 24 hours, independently of the refund period. Confirm automatic renewal and billing dates with your provider.",
    'workspace.purchase.renewalTitle': "Before renewal",
    'workspace.purchase.due': "Accesses expiring in this period",
    'workspace.purchase.dueFailed': "Of these, repeated access failures in the last 24 hours",
    'workspace.purchase.dueWorking': "Latest check passed in the last 24 hours",
    'workspace.purchase.dueStale': "Last conclusive check over 24 hours ago",
    'workspace.purchase.dueUnchecked': "No saved checks for this login",
    'workspace.purchase.dueInconclusive': "Insufficient evidence or conflicting results",
    'workspace.purchase.dueIncomplete': "Incomplete history for the last 24 hours",
    'workspace.purchase.unknownExpiry': "Batch entries without a usable expiration date",
    'workspace.purchase.acceptance': "Purchase report for the selected check period",
    'workspace.purchase.title': "Review a purchase",
    'workspace.purchase.hint': "Use the times when entries were added to My proxies. All dates are in UTC. Only saved checks are used. Select up to 500 entries within 366 days.",
    'workspace.purchase.from': "Added from (UTC)",
    'workspace.purchase.until': "Added through (UTC)",
    'workspace.purchase.checksFrom': "Checks from (UTC)",
    'workspace.purchase.checksUntil': "Checks through (UTC)",
    'workspace.purchase.deadline': "Refund deadline (UTC)",
    'workspace.purchase.country': "Expected country code, optional",
    'workspace.purchase.empty': "No saved entries match this provider and time range.",
    'workspace.purchase.invalid': "Check the provider, dates, country code and traffic limit. The check period must end by the refund deadline and cannot be in the future.",
    'workspace.purchase.fault_confirmed': "Repeated access failures",
    'workspace.purchase.unconfirmed': "Unconfirmed failure",
    'workspace.purchase.intermittent': "Intermittent access",
    'workspace.purchase.working': "Working",
    'workspace.purchase.not_attributable': "Only site errors or inconclusive checks",
    'workspace.purchase.unchecked': "No checks",
    'workspace.purchase.mismatch': "Observed country mismatch",
    'workspace.purchase.traffic': "Recorded traffic, bytes",
    'workspace.purchase.partial': "The saved history is incomplete. Traffic may be higher.",
    'workspace.purchase.note': "The file includes dates and counters for numbered entries. Review it before sharing. Only your provider can confirm eligibility for a refund.",
    'workspace.purchase.limit': "The recorded traffic exceeds the limit you entered.",
    'workspace.purchase.expired': "The refund deadline you entered has passed.",
    'workspace.purchase.tooMany': "Over 500 entries. Choose a narrower time range.",
    'workspace.provider.sellerHint': "Read active entries from proxy-seller.com. Its API puts the key in the HTTPS path. The provider may record it in server logs. Only confirm if you trust this provider.",
    'workspace.personal.history7': "Coverage over 7 days",
    'workspace.personal.medianSeconds': "Median interval, s",
    'workspace.personal.longestGap': "Longest gap between checks, s",
    'workspace.personal.hourGaps': "Gaps longer than one hour",
    'workspace.personal.lastCheckAt': "Latest check",
    'workspace.personal.lastDefiniteAt': "Latest definite result",
    'workspace.personal.failurePeriods': "Access failure series",
    'workspace.personal.nextSuccess': "Next observed success",
    'workspace.personal.failNote': "Up to five recent series. A gap over one hour or an inconclusive result breaks a series. Checks cannot establish exact downtime.",
    'workspace.personal.unknownResults': "Inconclusive checks",
    'workspace.vpn.activity': "Subscription activity",
    'workspace.vpn.showActivity': "Read activity",
    'workspace.vpn.activityNote': "This log counts profile downloads and refusals on this computer. It cannot confirm traffic through a VPN.",
    'workspace.vpn.noActivity': "No recorded subscriptions.",
    'workspace.vpn.downloads': "Successful downloads",
    'workspace.vpn.lastDownload': "Last successful download",
    'workspace.vpn.refusals': "Refused requests",
    'workspace.vpn.lastRefusal': "Last refusal",
    'workspace.vpn.otherRefusals': "Unrecognized links",
    'workspace.vpn.logTruncated': "Earlier events may no longer be in the local log.",
    'workspace.vpn.clockWarning': "The system clock moved backwards. Review the event times.",
    'workspace.vpn.grant_active': "Active grant",
    'workspace.vpn.grant_revoked': "Revoked",
    'workspace.vpn.grant_expired': "Expired",
    'workspace.vpn.grant_stale': "Needs approval again",
    'workspace.vpn.grant_unavailable': "Unavailable",
    'workspace.vpn.grant_access_changed': "Access changed",
    'workspace.vpn.platformReview': "Review platform tests",
    'workspace.vpn.platformHint': "Open a saved test report for Windows, Linux and macOS. This review cannot confirm protection or enable the VPN.",
    'workspace.vpn.platformFile': "Platform evidence · JSON, up to 1 MiB",
    'workspace.vpn.platformGaps': "Required observations are missing or incomplete.",
    'workspace.vpn.platformProblem': "The report contains a failed check.",
    'workspace.vpn.platformOK': "The submitted baseline observations are complete. Their origin was not verified.",
    'workspace.vpn.missingTests': "Outstanding checks",
    'workspace.vpn.testTotals': "Baseline checks with complete evidence",
    'workspace.vpn.renew': "Change lifetime",
    'workspace.vpn.renewMinutes': "Minutes from now",
    'workspace.vpn.renewConsent': "Set the lifetime from now? This may shorten the remaining time. The link and the current permission to include credentials stay the same.",
    'workspace.vpn.updated': "Lifetime updated. The original link still works.",
    'workspace.vpn.interrupted': "Delivery was stopped after a sleep, network or vault change. Refresh the list and confirm the new selection.",
    'workspace.vpn.sleeping': "Delivery is paused while this device is asleep.",
    'workspace.vpn.sentCount': "Profiles sent",
    'workspace.vpn.sentTime': "Last complete response",
    'workspace.vpn.logNote': "The log counts complete responses written to a local connection. It cannot confirm receipt by the client or traffic through a VPN.",
    'workspace.evidence.pair': "Compare two separate snapshots",
    'workspace.evidence.before': "Before connection",
    'workspace.evidence.after': "After connection",
    'workspace.evidence.policy': "Expected addresses for this test",
    'workspace.evidence.bound': "Choose three JSON files from the same device, test run and configuration. Maximum 64 KiB each.",
    'workspace.comparison.wilson': "95% Wilson interval",
    'workspace.comparison.cautions': "Sample limitations",
    'workspace.comparison.precision': "Intervals assume independent checks. Repeated checks of one access can make the estimate look too precise.",
    'workspace.comparison.no_checks': "No conclusive checks",
    'workspace.comparison.few_checks': "Few checks",
    'workspace.comparison.many_unknown': "Many unknown outcomes",
    'workspace.comparison.single_access': "One access only",
    'workspace.comparison.dominant_access': "Most checks used one access",
    'workspace.comparison.short_span': "Short observation period",
    'workspace.comparison.pooled_profiles': "Mixed check profiles",
    'workspace.gallery.title': "Check profile gallery",
    'workspace.gallery.hint': "Choose a bundled profile for the local API and CLI. Import saves a named profile without starting checks or changing the current scan.",
    'workspace.gallery.browse': "Browse profiles",
    'workspace.gallery.select': "Bundled profile",
    'workspace.gallery.demo': "Example with test addresses. It cannot verify a live service.",
    'workspace.gallery.targets': "Service identifiers",
    'workspace.gallery.install': "Import profile",
    'workspace.gallery.confirm': "Save this profile to the local database? Existing profiles will be kept.",
    'workspace.gallery.created': "Profile saved",
    'workspace.gallery.reused': "An identical profile is already installed",
    'workspace.gallery.conflict': "That name is in use. No profile was replaced.",
    'workspace.gallery.changed': "The profile changed since the preview. Reload the list and review it again.",
    'workspace.gallery.unavailable': "Could not read the gallery or save the profile. Check the data folder and wait for active jobs to finish.",
    'workspace.gallery.id': "Saved profile ID",
    'workspace.vpn.deviceName': "Device name",
    'workspace.vpn.nameHint': "Use a nickname up to 40 characters. Leave it empty to remove it. Only this installation stores it.",
    'workspace.vpn.saveName': "Save name",
    'workspace.vpn.invalidName': "Use letters, numbers, spaces, hyphens or parentheses. Avoid addresses and passwords.",
    'workspace.vpn.nameSaved': "Device name saved.",
    'workspace.vpn.reviewCore': "Check component files",
    'workspace.vpn.activeVersion': "Selected version",
    'workspace.vpn.previousVersion': "Previous version",
    'workspace.vpn.verified': "Verified",
    'workspace.vpn.repair': "Use vpn --repair with a matching local archive.",
    'workspace.vpn.rollback': "Rollback is available with vpn --rollback.",
    'workspace.vpn.storageProblem': "Review the local installation and its permissions before proceeding.",
    'workspace.vpn.checkFormats': "Check export formats",
    'workspace.vpn.formatNote': "These counts describe profile compatibility. They cannot confirm that a device can connect.",
    'workspace.vpn.supported': "Compatible entries",
    'workspace.vpn.skipped': "Skipped entries",
    'workspace.comparison.title': "Compare my providers",
    'workspace.comparison.load': "Load history",
    'workspace.comparison.scope': "Only saved checks from the last 7 days. No new requests to sites.",
    'workspace.comparison.choose': "Select 2 to 5 providers for one profile.",
    'workspace.comparison.empty': "No profile has checks for two providers in the last 7 days.",
    'workspace.comparison.failed': "Could not load comparison data.",
    'workspace.comparison.profile': "Check profile",
    'workspace.comparison.accesses': "Proxy entries",
    'workspace.comparison.passed': "Passed / checks",
    'workspace.comparison.rate': "Success rate",
    'workspace.comparison.latency': "Mean latency, ms",
    'workspace.comparison.traffic': "Response bodies, bytes",
    'workspace.comparison.countries': "Exit countries",
    'workspace.comparison.save': "Save HTML",
    'workspace.comparison.confirm': "The HTML file includes provider names, the site origin, profile ID and any rates entered. Save it?",
    'workspace.comparison.unknown': "A dash means no data. Sample sizes may differ.",
    'workspace.comparison.partial': "The saved history is incomplete.",
    'workspace.comparison.inconclusive': "Inconclusive",
    'workspace.comparison.metrics': "Success rate excludes inconclusive checks. Latency covers successful checks only. Bytes include recorded response bodies only.",
    'workspace.comparison.tariff': "USD per GB (optional)",
    'workspace.comparison.cost': "Est. USD per success",
    'workspace.comparison.formula': "Estimated cost = recorded bytes × USD per GB / 1,000,000,000 / successful checks. Your actual bill may differ.",
    'workspace.comparison.saveFailed': "Could not save the HTML file.",
    'workspace.personal.stability': "Stability",
    'workspace.personal.firstSeen': "First seen",
    'workspace.personal.lastOk': "Last success",
    'workspace.personal.recentScore': "Passed {passed} of {count} recent checks",
    'workspace.personal.dayScore': "24 hours",
    'workspace.personal.weekScore': "7 days",
    'workspace.personal.quarantined': "Quarantined after repeated proxy errors. Check again manually.",
    'workspace.personal.stableOnly': 'Stable only',
    'workspace.personal.strictLimit': "Stop the gateway at the specified traffic limit",
    'workspace.personal.connectionLimit': "Provider connection limit",
    'workspace.personal.connectedClients': "Connected gateway clients",
    'workspace.personal.sharedChecks': "Checks using the same limit",
    'workspace.personal.waitingClients': "Gateway clients waiting",
    'workspace.personal.clientTimeouts': "Gateway requests that timed out in the queue",
    'workspace.personal.skippedQuota': "Checks skipped after waiting for a provider slot",
    'workspace.personal.skippedExpiry': "Checks skipped because access expired while waiting",
    'workspace.personal.budgetExceeded': "The traffic limit has been reached. Review the limit before restarting.",
    'workspace.personal.targetRule': "Optional response text",
    'workspace.personal.targetStatus': "Accepted HTTP code (blank for any 2xx)",
    'workspace.personal.targetMinInterval': "Minimum interval per address, minutes",
    'workspace.personal.waitForCheck': "This address was checked recently. Wait for the interval to expire.",
    'workspace.personal.skipCount': "Skipped by interval or quarantine",
    'workspace.personal.site': "Last successful site check",
    'workspace.personal.stableHint': "At least 5 definite results in 7 days, 80% of the last 10 passed and a success in the last day.",
    'workspace.personal.capHint': "Proxy traffic is counted in both directions. A hard limit ends active transfers. No traffic is rerouted.",
    'workspace.personal.charged': "Traffic used",
    'workspace.personal.specificSite': "Filter by a successful profile",
    'workspace.personal.allSites': "All profiles",
    'workspace.personal.acceptedStatuses': "Enter an HTTP code between 200 and 399.",
    'workspace.personal.profileName': "Profile name",
    'workspace.personal.profileSave': "Save check profile",
    'workspace.personal.profileUse': "Load profile",
    'workspace.personal.profileHelp': "Save a URL without query parameters and your success rule. Loading a profile sends no requests.",
    'workspace.personal.profileDelete': "Delete this check profile? Past observations remain.",
    'workspace.personal.profileLimit': "You can save up to 50 profiles in each store.",
    'workspace.personal.echoHelp': "A single public IP or JSON field ip or origin is required. No extra requests.",
    'workspace.personal.siteName': "Latest check per profile",
    'workspace.personal.overview': "Checks and profiles",
    'workspace.personal.freshOnly': "No records match these filters.",
    'workspace.group.noFreshProxiesMatchThisGroupCheck': "No fresh proxies match this group. Check the export and filters.",
    'workspace.group.anotherGroupAlreadyUsesThisPort': "Another group already uses this port.",
    'workspace.group.cannotOpenThisPortChooseAnotherNumber': "Cannot open this port. Choose another number.",
    'workspace.group.stopThePortFirst': "Stop the port first.",
    'workspace.group.trafficLimitReached': "Traffic limit reached.",
    'workspace.group.selectProxiesInResultsFirst': "Select proxies in Results first.",
    'workspace.group.checkTheNamePortCountryCodeAnd': "Check the name, port, country code and limits.",
    'workspace.group.couldNotSaveGroupSettingsCheckThe': "Could not save group settings. Check the data folder.",
    'workspace.group.checkGroupPortsJsonInTheData': "Check group-ports.json in the data folder.",
    'workspace.group.couldNotCompleteTheRequestRefreshThe': "Could not complete the request. Refresh the list.",
    'workspace.group.any': "Any",
    'workspace.group.currentExport': "Current export",
    'workspace.group.keepSavedSelection': "Keep saved selection",
    'workspace.group.allMatchingResults': "All matching results",
    'workspace.group.selectedInResults': "Selected in Results",
    'workspace.group.unlimited': "Unlimited",
    'workspace.group.noReset': "No reset",
    'workspace.group.dayUtc': "Day (UTC)",
    'workspace.group.monthUtc': "Month (UTC)",
    'workspace.group.saveGroup': "Save group",
    'workspace.group.groupName': "Group name",
    'workspace.group.localPort': "Local port",
    'workspace.group.pool': "Pool",
    'workspace.group.addresses': "Addresses",
    'workspace.group.tag': "Tag",
    'workspace.group.protocol': "Protocol",
    'workspace.group.endpointCountry': "Endpoint country",
    'workspace.group.maxLatencyMs': "Max latency (ms)",
    'workspace.group.trafficLimitBytes': "Traffic limit (bytes)",
    'workspace.group.limitPeriod': "Limit period",
    'workspace.group.allFiltersApplyTogetherSavingLeavesThe': "All filters apply together. Saving leaves the port off.",
    'workspace.group.cancel': "Cancel",
    'workspace.group.stopPort': "Stop port",
    'workspace.group.startPort': "Start port",
    'workspace.group.edit': "Edit",
    'workspace.group.delete': "Delete",
    'workspace.group.deleteGroup': "Delete group",
    'workspace.group.ms': "ms",
    'workspace.group.selected': "Selected",
    'workspace.group.on': "On",
    'workspace.group.off': "Off",
    'workspace.group.0NoMatches': "0 · No matches",
    'workspace.group.group': "Group",
    'workspace.group.address': "Address",
    'workspace.group.port': "Port",
    'workspace.group.filters': "Filters",
    'workspace.group.available': "Available",
    'workspace.group.traffic': "Traffic",
    'workspace.group.actions': "Actions",
    'workspace.group.noGroupsSavedYet': "No groups saved yet.",
    'workspace.group.groupPorts': "Group ports",
    'workspace.group.addGroup': "Add group",
    'workspace.group.refresh': "Refresh",
    'workspace.group.onlyFreshExportedProxiesAreEligibleAny': "Only fresh exported proxies are eligible. Any program on this computer can use an enabled port without a password.",
    'workspace.suggestion.suggestASource': "Suggest a source",
    'workspace.suggestion.addThePublicListLinkManuallyOmit': "Add the public list link manually. Omit passwords, tokens, private addresses and query parameters.",
    'workspace.suggestion.available': "Available",
    'workspace.suggestion.emptyList': "Empty list",
    'workspace.suggestion.readInPart': "Read in part",
    'workspace.suggestion.previewLimitReached': "Preview limit reached",
    'workspace.suggestion.rateLimited': "Rate limited",
    'workspace.suggestion.timedOut': "Timed out",
    'workspace.suggestion.invalidJson': "Invalid JSON",
    'workspace.suggestion.htmlInsteadOfAList': "HTML instead of a list",
    'workspace.suggestion.unavailable': "Unavailable",
    'workspace.suggestion.publicListUrl': "Public list URL",
    'workspace.suggestion.selectedFormat': "Selected format",
    'workspace.suggestion.listPreview': "List preview",
    'workspace.suggestion.duplicates': "Duplicates",
    'workspace.suggestion.uniqueAddresses': "Unique addresses",
    'workspace.suggestion.thePreviewCoversOnlyPartOfThe': "The preview covers only part of the list.",
    'workspace.suggestion.theseCountsDescribeListEntriesTheProxies': "These counts describe list entries. The proxies were not tested.",
    'workspace.suggestion.theCatalogLookupIsLocalPreviewContacts': "The catalog lookup is local. Preview contacts the public list above and counts records without testing any proxy.",
    'workspace.suggestion.checkCatalog': "Check catalog",
    'workspace.suggestion.previewAndDraftASuggestion': "Preview and draft a suggestion",
    'workspace.suggestion.useAPublicHttpSUrlWithout': "Use a public HTTP(S) URL without login, query or fragment. Turn off local addresses.",
    'workspace.suggestion.checking': "Checking…",
    'workspace.suggestion.alreadyInTheCatalogSearchForThis': "Already in the catalog. Search for this ID",
    'workspace.suggestion.noMatchingAddressInTheCatalog': "No matching address in the catalog.",
    'workspace.suggestion.couldNotPrepareTheSuggestionCheckThe': "Could not prepare the suggestion. Check the address and format.",
    'workspace.comparison.networks': "Network overlap",
    'workspace.comparison.shared': "Shared networks",
    'workspace.comparison.networkHint': "Each IPv4 /24 or IPv6 /64 counts once. A measured network succeeds if any check passed in seven days.",
    'workspace.comparison.networkPartial': "Some provider, address, ASN or measurement data is missing or the report reached its limit.",
    'workspace.personal.balanceHeld': "An interrupted session left its balance reserved.",
    'error.unexpected': 'The operation could not be completed. Refresh the page and check the settings.',
    'error.accessDenied': 'Access denied. Check your permissions and the requested address.',
    'error.sourceRead': 'Could not read the source. Check the list address and format.',
    'error.input': 'Check the input and try again.',
    'error.storage': 'Cannot access local data. Check folder permissions and free space.',
    'error.connection': 'The connection failed. Check your network and the service address.',
    'error.limit': 'A limit was reached. Reduce the workload or review the limits.',
    'error.logHidden': 'Unrecognized log entry hidden to protect private data.',
    'error.retryAfter': 'Wait at least {seconds} seconds before trying again.',
    'workspace.comparison.networkType': "Network type",
    'workspace.comparison.mobile': 'Mobile',
    'workspace.comparison.hosting': 'Hosting',
    'workspace.comparison.isp': 'Internet provider',
    'workspace.comparison.unspecified': 'Unknown',
    'workspace.comparison.noFacts': "Local network facts are unavailable. An ISP does not imply a residential connection.",
    'workspace.group.policy': "Access rules",
    'workspace.group.policyFor': "Access rules for {name}",
    'workspace.group.policyHint': "Rules apply in order. With a policy installed, unmatched destinations are blocked. The preview makes no connections.",
    'workspace.group.policyInput': "JSON rules",
    'workspace.group.policyImport': "Load a rules file",
    'workspace.group.policyExport': "Save a rules file",
    'workspace.group.policyMatch': "Domain or IP to check",
    'workspace.group.policyTest': "Preview decision",
    'workspace.group.policyBlock': "Blocked",
    'workspace.group.policyAllow': "Allowed in this group",
    'workspace.group.policyRule': "Rule {n}",
    'workspace.group.policyDefault': "No matching rule",
    'workspace.group.policyApply': "Apply access rules",
    'workspace.group.policyClear': "Remove access rules",
    'workspace.group.policyClearConfirm': "Remove this policy? The group will accept destinations without a matching rule.",
    'workspace.group.policyInvalid': "Check the rules and destination.",
    'workspace.group.policyNone': "No access rules",
  },
  ru: {
    'lang.currentName': 'Русский язык',
    'error.session': 'Обновите страницу для повторного подключения.',
    'finder.open': 'Найти инструмент',
    'finder.title': 'Найти инструмент',
    'finder.placeholder': 'Поиск инструментов и разделов…',
    'finder.empty': 'Подходящих инструментов и разделов нет',
    'finder.shortcut': 'Открыть поиск инструментов ({shortcut})',
    'help.btnScan': 'Начать поиск прокси',
    'help.btnGateway': 'Локальный шлюз',
    'help.btnMobile': 'Для телефона и Telegram',
    'help.flowTitle': 'Схема работы: 4 простых шага',
    'help.flowSubtitle': 'Автоматический путь от поиска до подключения',
    'help.flow1': '1. Сбор источников',
    'help.flow1Desc': 'Тысячи бесплатных прокси',
    'help.flow2': '2. Ваши сервисы',
    'help.flow2Desc': 'YouTube, Telegram, API',
    'help.flow3': '3. Умная проверка',
    'help.flow3Desc': 'Скорость, пинг, DNSBL',
    'help.flow4': '4. Готово к работе',
    'help.flow4Desc': 'Шлюз в 1 клик или экспорт',
    'help.s1.bullet1': 'Готовые пресеты популярных сервисов в 1 клик',
    'help.s1.bullet2': 'Проверка кода 200 OK и ключевого текста',
    'help.s1.bullet3': 'Строгий отбор: прокси должен открывать все выбранные сайты',
    'help.linkServices': 'Настроить сервисы',
    'help.s2.bullet1': 'Замер задержки (Latency) в миллисекундах',
    'help.s2.bullet2': 'Несколько попыток для отсева рвущих соединение',
    'help.s2.bullet3': 'Замер реальной скорости загрузки в Мбит/с',
    'help.linkCheck': 'Настроить параметры',
    'help.s3.bullet1': 'Проверка по публичным спам-базам DNSBL',
    'help.s3.bullet2': 'Определение анонимности (Elite / Anonymous)',
    'help.s3.bullet3': 'Локальный черный список нежелательных сетей',
    'help.linkDenylist': 'Черный список',
    'help.s4.bullet1': 'Ротирующий шлюз для локальных TCP-клиентов',
    'help.s4.bullet2': 'Защищённый режим LAN позволяет подключить телефон',
    'help.s4.bullet3': 'Экспорт с безопасным отказом при пустом пуле',
    'help.linkGateway': 'Открыть шлюз',
    'help.faqTitle': 'Частые вопросы и ответы',
    'help.faqSubtitle': 'Всё, что нужно знать о прокси и безопасности',
    'help.faq1Q': 'Что такое прокси и для чего они нужны?',
    'help.faq1A': 'Прокси выступает промежуточным узлом между вашим устройством и интернетом. Сайты видят адрес прокси вместо вашего реального IP, что позволяет открывать заблокированные ресурсы, обходить ограничения провайдеров и сохранять приватность.',
    'help.faq2Q': 'В чём разница между HTTP, HTTPS и SOCKS5?',
    'help.faq2A': 'HTTP/HTTPS прокси предназначены для веб-страниц и браузеров. SOCKS5 передаёт TCP-потоки и DNS через прокси. Этот локальный шлюз не реализует SOCKS5 UDP ASSOCIATE, поэтому звонки Telegram и игры, которым нужен UDP, здесь не поддерживаются.',
    'help.faq3Q': 'Почему бесплатные прокси со временем перестают работать?',
    'help.faq3A': 'Публичные прокси работают на серверах по всему миру и могут перегружаться или отключаться. В Proxy Workbench есть функция «Авто-перепроверка» (Watch mode): она в фоне регулярно проверяет рабочие прокси каждые N минут, поэтому в вашем списке всегда только живые адреса!',
    'help.faq4Q': 'Как работает локальный шлюз (127.0.0.1:8899)?',
    'help.faq4A': 'Вам больше не нужно вручную копировать и менять IP в приложениях! Вы указываете один адрес 127.0.0.1:8899 в настройках Telegram или браузера. Шлюз сам автоматически направляет трафик через самый быстрый и стабильный прокси из вашего пула.',
    'help.faq5Q': 'Где хранятся мои данные и это безопасно?',
    'help.faq5A': 'Все 100% данных, история и настройки хранятся исключительно локально на вашем компьютере в папке data/. Приложение работает автономно, не содержит трекеров, не отправляет никакой телеметрии и полностью приватно.',
    'help.manageSettings': 'Настройки приложения',
    'help.manageSettingsDesc': 'Переносите настройки проверки или сохранённые наборы фильтров и столбцов результатов отдельными файлами JSON.',
    'help.manageData': 'Очистка локальной базы',
    'help.manageDataDesc': 'Удаление кэша и базы найденных прокси с сохранением ваших настроек и персонального черного списка.',
    'lang.button': 'EN',
    'lang.label': 'Переключить интерфейс на английский',
    'theme.light': '☀ Светлая тема',
    'theme.dark': '☾ Тёмная тема',
    'theme.toLight': 'Включить светлую тему',
    'theme.toDark': 'Включить тёмную тему',
    'nav.workspace': 'РАБОЧЕЕ ПРОСТРАНСТВО',
    'nav.workspaceTitle': 'Рабочее пространство',
    'nav.scan': 'Проверка',
    'nav.results': 'Результаты',
    'nav.sources': 'Источники',
    'nav.help': 'Как это работает',
    'sidebar.local': 'Работает на вашем устройстве',
    'sidebar.data': 'Данные и результаты хранятся<br>в локальной папке data.',
    'common.saveSettings': 'Сохранить настройки',
    'common.delete': 'Удалить',
    'common.busy': 'Работаю…',
    'common.refresh': 'Обновить',
    'scan.eyebrow': 'НАЙТИ. ПРОВЕРИТЬ. СОХРАНИТЬ.',
    'scan.title': 'Прокси под ваши задачи',
    'scan.lead': 'Один или несколько сервисов. В результате — прокси, работающие с каждым.',
    'targets.title': 'Какие сервисы проверять',
    'targets.badge': 'Условие: все сервисы',
    'targets.hint': 'Добавьте точный URL страницы или API. Каждый сервис должен пройти заданный порог успешности.',
    'targets.add': 'Добавить сервис',
    'check.title': 'Как проверять',
    'check.badge': 'Полный обход',
    'check.attempts': 'Попыток на сервис',
    'check.attemptsHint': 'Повторные замеры стабильности',
    'check.timeout': 'Таймаут, секунд',
    'check.timeoutHint': 'Лимит одного запроса',
    'check.threshold': 'Порог успешности',
    'check.thresholdHint': 'Отдельно для каждого сервиса',
    'threshold.twoThirds': 'Не менее 2/3 попыток',
    'threshold.all': 'Все попытки (100% строго)',
    'threshold.one': 'Хотя бы 1 на сервис',
    'check.advanced': 'Производительность и размер ответа',
    'check.workers': 'Параллельных проверок',
    'check.rate': 'Запросов / секунду',
    'check.rateHint': '0 — без ограничения частоты',
    'check.maxBytes': 'Максимум байт ответа',
    'check.advancedHint': 'Обход не ограничен временем или размером пула. Большой список может проверяться несколько часов.',
    'identity.title': 'Отпечаток и чистота',
    'identity.hint': 'Request-профиль задаёт только нейтральные HTTP-метаданные. Он не меняет TLS/browser fingerprint, не добавляет личные данные и не гарантирует анонимность.',
    'identity.profile': 'Request-профиль',
    'identity.dnsbl': 'Проверять публичные DNSBL',
    'identity.dnsblHint': 'Опционально. Нужны только DNS-запросы, без API-ключей.',
    'identity.zones': 'DNSBL-зоны',
    'identity.zonesHint': 'По одному имени зоны. Пусто — DNSBL выключен.',
    'identity.dnsblTimeout': 'Таймаут DNSBL, секунд',
    'identity.dnsblTimeoutHint': 'На одну зону и один адрес.',
    'identity.strict': 'Строгий режим',
    'identity.strictHint': 'Не экспортировать, если DNSBL не ответил.',
    'identity.denylist': 'Локальный denylist',
    'identity.local': 'Локальный denylist',
    'identity.localHint': 'IP и CIDR, навсегда исключённые из проверок и экспорта.',
    'identity.denylistPlaceholder': '192.0.2.0/24\nhttp://192.0.2.10:8080\n# комментарий',
    'identity.denylistHint': 'IP, CIDR или точный адрес прокси. Хранится только в data/denylist.txt и не включается в код.',
    'identity.applyDenylist': 'Применять локальный denylist при сборе, проверке и экспорте',
    'profile.workbench': 'Рабочий профиль',
    'profile.standard': 'Стандартный',
    'profile.minimal': 'Минимальный',
    'profile.fallback': 'Request-профиль',
    'profileDesc.workbench': 'User-Agent ProxyWorkbench/{version}, Accept и Accept-Encoding.',
    'profileDesc.standard': 'User-Agent ProxyWorkbench/{version}, Accept для JSON/text и Accept-Encoding.',
    'profileDesc.minimal': 'Только User-Agent ProxyWorkbench/{version}.',
    'profileDesc.fallback': 'Нейтральные HTTP-заголовки.',
    'output.title': 'Что сохранить',
    'output.ranking': 'Ранжирование',
    'output.count': 'Количество прокси',
    'output.countHint': '0 — все подходящие. На объём проверки не влияет.',
    'monitor.eyebrow': 'ТЕКУЩАЯ ПРОВЕРКА',
    'monitor.speed': 'Прокси / сек',
    'monitor.eta': 'Осталось примерно',
    'monitor.passed': 'Подходящих прокси',
    'monitor.sources': 'Подключено источников',
    'monitor.start': 'Найти и проверить',
    'monitor.resume': 'Продолжить',
    'monitor.resumeTitle': 'Проверить оставшиеся адреса базы с текущими настройками',
    'monitor.stop': 'Остановить',
    'monitor.recheck': 'Перепроверить всю базу заново',
    'monitor.callout': 'При остановке прогресс сохраняется. «Продолжить» пропускает уже завершённые проверки того же профиля.',
    'mini.title': 'Результат — под ваш сервис',
    'mini.text': 'Проверяем настоящий HTTP-ответ через прокси. DNSBL и локальный denylist отмечают потенциально грязные адреса, но не определяют анонимность.',
    'mini.link': 'Открыть рейтинг',
    'log.title': 'Журнал выполнения',
    'log.empty': 'Здесь появится ход проверки.',
    'phase.ready': 'Готов к запуску',
    'phase.stopping': 'Останавливаем…',
    'phase.offline': 'Нет связи с приложением',
    'phase.starting': 'Запуск',
    'phase.collecting': 'Сбор источников',
    'phase.scanning': 'Проверка',
    'phase.exporting': 'Сохранение',
    'phase.waiting': 'Ждём следующую перепроверку',
    'progress.nextCheck': 'Следующая перепроверка рабочих прокси в {time}',
    'watch.label': 'Держать свежим: каждые',
    'watch.hint': '0 — выключено. Иначе после проверки приложение продолжает работать и перепроверяет рабочие прокси по этому расписанию, чтобы экспорт, API и ротирующий прокси оставались свежими.',
    'phase.complete': 'Завершено',
    'phase.partial': 'Частичный снимок',
    'phase.stale': 'Снимок устарел',
    'phase.stopped': 'Остановлено',
    'phase.interrupted': 'Прервано',
    'phase.error': 'Ошибка',
    'progress.allQueued': 'Все собранные адреса попадут в проверку',
    'progress.sources': 'Источников обработано: {done} / {total}',
    'progress.remaining': 'Осталось проверить: {count}',
    'duration.lessThanMinute': '< 1 мин',
    'duration.minutes': '{count} мин',
    'duration.hours': '{count} ч',
    'job.idle': 'Настройте сервисы и запустите поиск.',
    'job.summary': '{action} · сервисов: {count}',
    'job.profile': ' · профиль: {profile}',
    'job.seeLog': ' · подробности в журнале',
    'action.run': 'Сбор + проверка',
    'action.scan': 'Продолжение базы',
    'action.recheck': 'Новая проверка',
    'action.recheck_passing': 'Перепроверка подходящих',
    'action.collect': 'Сбор адресов',
    'action.export': 'Экспорт',
    'action.fallback': 'Проверка',
    'action.test': 'Быстрая живая проверка',
    'results.eyebrow': 'ОТБОР С ПРОВЕРКОЙ ЧИСТОТЫ',
    'results.title': 'Рейтинг прокси',
    'results.empty': 'После проверки здесь появятся подходящие адреса.',
    'results.retry': 'Повторить',
    'results.selectAllMatching': 'Взять все подходящие',
    'results.exportStale': 'Снимок устарел; перед экспортом перепроверьте адреса.',
    'results.exportRunning': 'Дождитесь завершения текущей задачи.',
    'results.context': 'Проверено для: {targets} · профиль: {profile}',
    'results.refresh': 'Обновить таблицу',
    'results.order': 'Порядок',
    'results.byQuality': 'По качеству',
    'results.bySpeed': 'По скорости',
    'results.min': 'Успешность каждого сервиса',
    'results.minTwoThirds': 'Не менее ⅔',
    'results.minAll': 'Все попытки',
    'results.minOne': 'Хотя бы 1',
    'results.top': 'Сколько экспортировать',
    'results.topHint': '0 — все прошедшие',
    'results.export': 'Сформировать экспорт',
    'results.exportNote': 'Кнопка экспорта применяет фильтры таблицы. Одни изменения фильтров не пересобирают файлы.',
    'results.exportReady': 'Последний экспорт: {exported} из {passed} подходящих · проверено {checked} / {candidates} · чистых: {clean} · blacklist: {listed} · неизвестных: {unknown}{local}.',
    'results.compareTitle': 'Сравнить отчёты экспорта',
    'results.compareHint': 'Данные отражают состояние на момент сохранения каждого экспорта.',
    'results.compareBefore': 'До',
    'results.compareAfter': 'После',
    'results.compareMetric': 'Показатель',
    'results.compareDelta': 'Изменение',
    'results.compareRefresh': 'Обновить отчёты',
    'results.compareLoading': 'Загружаем отчёты экспорта…',
    'results.compareEmpty': 'Для сравнения нужны два сохранённых отчёта экспорта.',
    'results.compareDistinct': 'Выберите два разных отчёта экспорта.',
    'results.compareUnavailable': 'Отчёты недоступны. Обновите список и попробуйте снова.',
    'results.compareSame': 'Область проверки и настройки совпадают.',
    'results.compareDifferent': 'Область проверки или настройки различаются. Показаны исходные значения.',
    'results.compareUnknown': 'Сведения об области проверки или настройках неполны. Показаны исходные значения.',
    'results.compareCandidates': 'Кандидаты',
    'results.compareChecked': 'Проверено',
    'results.comparePassed': 'Подошло',
    'results.compareExported': 'Экспортировано',
    'results.compareMembers': 'Адреса в экспорте: добавлено {added} · убрано {removed} · осталось {retained}.',
    'results.snapshot': 'Снимок #{generation}.',
    'results.snapshotFresh': 'Снимок #{generation} · действует до {time}.',
    'results.noCurrentMeasurements': 'В снимке нет актуальных замеров.',
    'results.snapshotStale': 'Снимок #{generation} истёк в {time}. Перепроверьте его перед использованием и загрузкой.',
    'results.snapshotPartial': 'Частичный снимок: {reason} · проверено {checked} из {candidates}.',
    'results.snapshotError': 'Ошибка снимка: {reason}. Предыдущий опубликованный результат сохранён.',
    'results.reason.complete': 'область проверки завершена',
    'results.reason.want_reached': 'достигнуто заданное количество',
    'results.reason.recheck_passing': 'обновление подходящих прокси',
    'results.reason.stopped': 'остановлено до завершения всей области',
    'results.reason.error': 'операция завершилась ошибкой',
    'results.reason.expired': 'снимок истёк',
    'results.selectionReport': 'Выбранных экспортировано: {exported} из {requested} · недоступно, устарело или отсечено фильтром: {missing}.',
    'results.diagnostic': 'Последний незавершённый проход: {status} ({reason}) · проверено {checked} из {candidates}. Текущий опубликованный экспорт сохранён.',
    'results.localFiltered': ' · локально отсечено: {count}',
    'results.downloads': 'Центр загрузки файлов:',
    'results.groupData': 'Данные и таблицы',
    'results.groupProtocols': 'По протоколам',
    'results.groupClients': 'Конфигурации клиентов',
    'results.pageJump': 'На страницу',
    'results.pageGo': 'Перейти',
    'results.pageInvalid': 'Введите целый номер страницы от 1 до {pages}.',
    'results.pageStatus': 'Страница {page} из {pages} ({total} прокси)',
    'results.copied': 'Скопировано',
    'results.copyProxy': 'Скопировать адрес прокси',
    'gateway.title': 'Шлюз с ротацией прокси',
    'gateway.online': 'В сети',
    'gateway.offline': 'Отключен',
    'recovery.skippedInvalid': 'До фильтрации пропущено повреждённых замеров — {count}. Они не вошли в итоги таблицы. Записи в базе не изменены.',
    'recovery.unreadable': 'Не удалось прочитать ни одного замера в выбранной области.',
    'results.noneYet': 'Ещё нет результатов. Запустите проверку на первой вкладке.',
    'results.noneMatching': 'По этим условиям пока нет подходящих прокси.',
    'results.total': '{count} подходящих',
    'results.details': 'Детали ↗',
    'results.footnote': 'Задержка — медиана полного успешного запроса, включая соединение и TLS. Успешность — худший показатель среди выбранных сервисов. «Чистота» показывает локальный denylist и DNSBL-вердикт. Нажмите «Детали» для всех попыток.',
    'col.proxy': 'Прокси',
    'col.quality': 'Качество',
    'col.latency': 'Задержка',
    'col.jitter': 'Разброс',
    'col.success': 'Успешность',
    'col.cleanliness': 'Чистота',
    'col.anonymity': 'Анонимность',
    'monitor.recheckPassing': 'Перепроверить только подходящие (быстро)',
    'monitor.recheckPassingShort': 'Подходящие',
    'monitor.recheckShort': 'Всю базу',
    'monitor.recheckPassingTitle': 'Перепроверить только адреса, прошедшие отбор',
    'monitor.recheckTitle': 'Перепроверить всю базу заново',
    'sort.quality': 'Качество (скорость + отклик)',
    'sort.speed': 'Скорость (минимальный пинг)',
    'sort.uptime': 'Живучесть (проверенные)',
    'results.byUptime': 'По живучести',
    'col.uptime': 'Живучесть',
    'col.uptimeHint': 'Пройдено перепроверок / всего проверок',
    'col.working': 'Рабочих',
    'col.workingHint': 'Подходящих / проверено в последнем экспорте',
    'col.country': 'Страна',
    'preset.label': 'Пресет:',
    'preset.quick': '⚡ Быстро',
    'preset.balanced': '⚖️ Баланс',
    'preset.thorough': '🔬 Тщательно',
    'preset.hint': 'Быстро: 1 попытка, короткие таймауты, больше воркеров. Тщательно: 5 попыток, терпеливые таймауты.',
    'preset.applied': 'Пресет применён. Сохраните настройки или запустите проверку.',
    'presets.subtitle': 'YouTube, Telegram, Discord, GitHub, Cloudflare...',
    'group.network': 'Сеть и параллелизм',
    'group.speed': 'Скорость и ранний отсев',
    'group.limits': 'Лимиты данных',
    'unit.sec': 'сек',
    'unit.attempts': 'шт.',
    'unit.workers': 'потоков',
    'unit.threads': 'потоков',
    'unit.conns': 'соед.',
    'unit.bytes': 'байт',
    'unit.pcs': 'шт.',
    'unit.min': 'мин',
    'unit.ms_badge': 'мс',
    'geo.countries': 'Страны',
    'geo.countriesHint': 'ISO-коды. Адреса из других стран пропускаются ещё до проверки, поэтому проход намного короче.',
    'want.label': 'Остановиться после',
    'want.hint': '0 — проверить всё. Иначе проверка завершится, как только найдётся столько подходящих прокси.',
    'geo.title': 'База стран',
    'geo.missing': 'Не скачана',
    'geo.ready': 'Готова · диапазонов: {count}',
    'geo.providers': ' · провайдеров: {count}',
    'provider.filter': 'Провайдеры',
    'provider.all': 'Все провайдеры',
    'provider.hide': 'Скрыть хостинг / дата-центры',
    'provider.exclude': 'Пропускать хостинг-провайдеров и дата-центры (нужна база провайдеров)',
    'provider.hosting': 'хостинг',
    'col.provider': 'Провайдер',
    'col.age': 'Возраст',
    'col.check': 'Выбор',
    'col.num': '№',
    'col.actions': 'Действия',
    'geo.hint': 'Нужна для фильтра по странам, колонок «Страна» и «Провайдер» и скрытия хостинг-провайдеров. Бесплатные файлы DB-IP Country Lite и ASN Lite скачиваются один раз в локальную папку data, дальше поиск работает офлайн. Источники Geonode уже содержат страну.',
    'geo.download': 'Скачать / обновить',
    'geo.downloading': 'Скачиваем базу стран…',
    'geo.updated': 'База стран обновлена.',
    'geo.attribution': 'Геолокация IP: DB-IP',
    'check.connectTimeout': 'Таймаут подключения, секунд',
    'check.connectTimeoutHint': 'Мёртвые адреса отсеиваются быстрее; на весь запрос по-прежнему действует основной таймаут.',
    'check.failFast': 'Досрочно отбраковывать безнадёжные прокси',
    'check.failFastHint': 'Оставшиеся попытки пропускаются, когда порог успешности уже недостижим. Сильно ускоряет большие списки.',
    'sort.stability': 'Стабильность: минимальный разброс',
    'results.byStability': 'По стабильности',
    'filter.protocol': 'Протокол',
    'filter.allProtocols': 'Все протоколы',
    'filter.maxLatency': 'Макс. задержка, мс',
    'filter.maxLatencyHint': '0 — без ограничения',
    'filter.excludeHosting': 'Хостинг:',
    'filter.keepHosting': 'Оставить все',
    'filter.excludeHostingAction': 'Исключить',
    'filter.searchPlaceholder': 'Поиск по адресу или порту',
    'filter.copyPage': 'Скопировать страницу',
    'download.pacHint': 'Автонастройка браузера: 10 лучших прокси по порядку',
    'download.clashHint': 'Конфиг Clash / Mihomo с автоматическим выбором самого быстрого прокси',
    'breakdown.protocols': 'Протоколы',
    'breakdown.countries': 'Страны',
    'breakdown.unknown': 'неизвестно',
    'results.exitIp': 'Выходной IP, который увидел judge: {ip}',
    'sort.bandwidth': 'Пропускная способность: больше Мбит/с первыми',
    'results.byBandwidth': 'По скорости загрузки',
    'col.mbps': 'Мбит/с',
    'col.mbpsHint': 'Скорость загрузки по замеру',
    'speed.url': 'Файл для замера скорости (необязательно)',
    'speed.byteCap': 'Лимит замера на адрес, байт',
    'speed.timeCap': 'Общий таймаут замера, с (пусто — автоматически)',
    'speed.deadline': 'Вся загрузка — до {seconds} с.',
    'speed.off': 'Замер скорости выключен. Для включения укажите URL файла.',
    'speed.capRange': 'Введите целое число от 10 000 до 200 000 000 байт.',
    'speed.volume': 'За один проход каждый подходящий адрес скачает до {bytes} байт файла без учёта служебного трафика.',
    'speed.collection': 'Если пройдут все {count} адресов текущей коллекции, понадобится до {mb} МБ.',
    'speed.example': 'На 100 прошедших адресов понадобится до {mb} МБ.',
    'speed.unknown': 'Размер очереди и число прошедших адресов пока неизвестны.',
    'speed.pending': 'Число прошедших адресов пока неизвестно.',
    'speed.readTimeout': 'Ожидание очередного блока до {seconds} с.',
    'speed.tooSmall': 'Для замера скорости требуется минимум 1 048 576 байт.',
    'speed.partial': 'Частично',
    'speed.insufficient': 'Мало данных',
    'speed.failed': 'Ошибка загрузки',
    'speed.timeout': 'Истёк таймаут',
    'speed.amount': 'Получено {bytes} байт',
    'speed.limit': 'Лимит {bytes} байт',
    'speed.hint': 'Каждый прокси, прошедший ваши сервисы, один раз скачивает этот файл, и в таблице видна реальная скорость загрузки в Мбит/с. Оставьте пустым, чтобы не замерять; замер добавляет несколько секунд на каждый рабочий прокси.',
    'check.prefilter': 'Быстрая предпроверка, соединений',
    'check.prefilterHint': 'Отсеивает адреса, которые даже не принимают подключение, до полной проверки. 0 — выключено.',
    'presets.label': 'Или добавьте готовую проверку',
    'presets.quickServices': 'Быстро добавить сервис:',
    'presets.choose': 'Выберите сервис…',
    'presets.added': 'Добавлена проверка {name}. Прокси должен пройти все сервисы из списка.',
    'geo.selectTitle': 'Выберите или введите страны',
    'geo.inputPlaceholder': 'DE, NL, US или выберите из списка…',
    'geo.typeMore': '+ добавить…',
    'geo.clearAll': 'Очистить все',
    'geo.openDropdown': 'Открыть список стран',
    'geo.searchPlaceholder': 'Поиск страны по названию или коду…',
    'geo.searchEmpty': 'Страны не найдены',
    'geo.selectedCount': 'Выбрано: {count}',
    'geo.quickRegions': 'Быстрый выбор регионов:',
    'geo.regionTop': '⭐ Топ-5',
    'geo.regionEu': '🇪🇺 Европа',
    'geo.regionNa': '🇺🇸 Сев. Америка',
    'geo.regionAsia': '🌏 Азия',
    'geo.regionCis': '🌐 СНГ',
    'geo.popularGroup': 'Популярные для прокси',
    'geo.allGroup': 'Все страны (А–Я)',
    'chip.unlimited': 'Без лимита',
    'chip.all': 'Все (0)',
    'chip.off': 'Выкл (0)',
    'chip.fast': '1 быстро',
    'chip.balanced': '3 баланс',
    'chip.thorough': '5 тщательно',
    'chip.clear': 'Очистить',
    'gateway.telegram': 'Открыть в Telegram',
    'sort.recommended': 'Рекомендуемые: качество, живучесть, редкие списки, надёжные источники',
    'results.byRecommended': 'Рекомендуемые',
    'settings.export': 'Сохранить настройки в файл',
    'settings.import': 'Импорт настроек или представлений',
    'settings.importHint': 'Проверьте изменения перед импортом настроек или сохранённых представлений из файла JSON.',
    'settings.importPreviewTitle': 'Проверка настроек перед импортом',
    'settings.importFileTitle': 'Проверка перед импортом',
    'settings.importFileInvalid': 'Выберите корректный файл JSON с настройками или сохранёнными представлениями.',
    'settings.importPreviewApply': 'Импортировать настройки',
    'settings.importPreviewUnchanged': 'Настройки в файле совпадают с сохранёнными.',
    'settings.importPreviewField': 'Параметр',
    'settings.importPreviewCurrent': 'Сохранённое значение',
    'settings.importPreviewIncoming': 'Значение из файла',
    'settings.importPreviewLoading': 'Проверяем файл JSON…',
    'settings.importPreviewSaving': 'Импортируем настройки…',
    'settings.importPreviewRedacted': 'Изменено',
    'settings.importPreviewRecheck': 'Проверить заново',
    'settings.importPreviewDirty': 'При импорте несохранённые правки будут заменены.',
    'settings.importPreviewBusy': 'Настройки сохраняются. Проверьте файл заново после завершения сохранения.',
    'settings.importPreviewStale': 'Настройки изменились после предпросмотра. Проверьте файл заново.',
    'settings.importPreviewCount': 'Записей — {count}',
    'settings.importPreviewSet': 'Задано',
    'settings.importPreviewUnset': 'Пусто',
    'settings.importPreviewOn': 'Включено',
    'settings.importPreviewOff': 'Выключено',
    'settings.importFieldSourceSelection': 'Выбор источников из каталога',
    'settings.importFieldSpeedBytes': 'Размер теста скорости, байт',
    'settings.importFieldProxies': 'Свой список прокси',
    'settings.importFieldTargetProperty': 'Сервис {index} · {field}',
    'toast.settingsImported': 'Настройки загружены и сохранены.',
    'toast.settingsBad': 'В этом файле нет настроек Proxy Workbench.',
    'gateway.label': 'Ротирующий прокси для браузера и программ:',
    'gateway.hint': 'Укажите его как HTTP- или SOCKS5-прокси где угодно. Каждое новое TCP-соединение идёт через следующий рабочий прокси из последнего экспорта; неработающие пропускаются автоматически. UDP этот локальный шлюз не поддерживает.',
    'gateway.mobileUnavailable': 'QR для телефона доступен только в защищённом режиме LAN. Перезапустите GUI с --gateway-host 0.0.0.0 и разрешите порт в брандмауэре.',
    'gateway.qrTooLong': 'Адрес шлюза слишком длинный для QR-кода; используйте копирование адреса.',
    'gateway.stats': 'в ротации {proxies} · соединений {connections}',
    'toast.gatewayCopied': 'Адрес прокси скопирован.',
    'api.label': 'API для своих программ:',
    'api.copy': 'Скопировать',
    'api.hint': 'Отдаёт последний экспорт с фильтрами по протоколу, стране, задержке и анонимности. Подробнее: README → Local API.',
    'toast.apiCopied': 'Адрес API скопирован.',
    'toast.copied': 'Скопировано прокси: {count}.',
    'toast.copyEmpty': 'На этой странице нечего копировать.',
    'toast.copyFailed': 'Браузер запретил доступ к буферу обмена.',
    'details.aborted': 'Проверка остановлена досрочно: прокси уже не мог достичь порога успешности.',
    'anon.judge': 'Judge-URL для проверки анонимности (необязательно)',
    'anon.judgeHint': 'Echo-страница, которая показывает IP клиента и заголовки запроса. Каждый рабочий прокси получает уровень: прозрачный, анонимный или элитный. Используйте http:// judge: через HTTPS прокси не может добавить заголовки. Ваш IP запрашивается один раз напрямую и не сохраняется.',
    'anon.min': 'Минимальная анонимность',
    'anon.any': 'Любой уровень',
    'anon.minAnonymous': 'Анонимные и элитные',
    'anon.minElite': 'Только элитные',
    'anon.minHint': 'Работает, только если указан judge-URL.',
    'anon.elite': 'Элитный',
    'anon.anonymous': 'Анонимный',
    'anon.transparent': 'Прозрачный',
    'anon.unknown': 'Неизвестно',
    'anon.off': '—',
    'anon.details': 'Анонимность:',
    'anon.signals': 'признаки: {signals}',
    'anon.realIp': 'виден ваш реальный IP',
    'anon.counts': ' · элитных: {elite} · анонимных: {anonymous} · прозрачных: {transparent}',
    'col.source': 'Источник',
    'col.lines': 'Строк',
    'col.rejected': 'Отклонено',
    'col.blocked': 'Заблокировано',
    'col.download': 'Загрузка',
    'col.attempt': 'Попытка',
    'col.response': 'Ответ',
    'col.time': 'Время',
    'col.bytes': 'Байт',
    'col.result': 'Результат',
    'unit.ms': '{value} мс',
    'reputation.clean': 'Чистый',
    'reputation.listed': 'Blacklist',
    'reputation.unknown': 'Неизвестно',
    'reputation.local_denied': 'Локальный blacklist',
    'details.cleanliness': 'Чистота:',
    'details.localRule': ' · локальное правило: ',
    'details.service': 'Сервис {number}',
    'details.recent': 'Последние проверки',
    'details.median': 'Медиана задержки при успехе',
    'details.lastPass': 'Последняя успешная проверка',
    'details.timeline': 'Сохранённые проверки в тех же условиях, сначала новые.',
    'details.success': 'Успешно',
    'dnsbl.listed': 'найден',
    'dnsbl.clear': 'чисто',
    'dnsbl.noAnswer': 'нет ответа',
    'dnsbl.notChecked': 'не проверялись',
    'cat.title': 'Каталог источников',
    'cat.rules': 'Пять статусов остаются раздельными: найден по документации, URL ответил, формат подтверждён, данные выглядят обновляемыми, прокси проверены. Последний здесь не выставляется — приложение не подключается к прокси источников. Строка каталога не значит ни «рабочий», ни «мёртвый», ни «качественный»: она значит то, что приложение наблюдало. Ничего не включается автоматически.',
    'cat.update': 'Обновить каталог',
    'cat.updating': 'Каталог обновляется…',
    'cat.updateStillRunning': 'Обновление каталога ещё идёт в фоне; список подхватит результат, когда оно завершится.',
    'cat.updateStage.downloading': 'Скачивание опубликованного каталога',
    'cat.updateStage.validating': 'Проверка ревизии и полей',
    'cat.updateDone': 'Ревизия каталога {revision}: новых {added}, изменённых {changed}, ушедших {retired}. Ничего не выбрано.',
    'cat.updateUnselected': 'Не выбрано: {count}. Включите нужные вручную.',
    'cat.updateNotModified': 'Опубликованный каталог не изменился.',
    'cat.updateFailed': 'Каталог не обновлён: {reason}. Локальная копия сохранена.',
    'cat.sets': 'Наборы',
    'cat.setsHint': 'Набор — это снимок ID источников на момент применения. Позднейшее обновление каталога ничего в него не добавляет. Ничего не включается без подтверждения.',
    'cat.applySet': 'Взять этот набор',
    'cat.setApplied': 'Набор «{name}» применён: выбрано источников — {count}.',
    'cat.setNew': 'в наборе появилось новых: {count} — не добавлены',
    'cat.setMembers': 'в каталоге записей: {count}',
    'cat.conditions': 'Условия доступа',
    'cat.conditionsHint': 'Провайдеры сгруппированы по их собственным условиям, с датой проверки этих условий и ссылкой на первоисточник. Один найденный free tier не значит, что других нет на рынке.',
    'cat.search': 'Название, ID, издатель или хост',
    'cat.filterState': 'Состояние',
    'cat.filterCategory': 'Категория',
    'cat.filterProtocol': 'Протокол',
    'cat.filterFormat': 'Формат данных',
    'cat.filterAccess': 'Условия доступа',
    'cat.filterSet': 'Набор',
    'cat.all': 'Все',
    'cat.showMore': 'Показать ещё',
    'cat.shown': 'Показано {shown} из {total}',
    'cat.empty': 'По этим фильтрам ничего нет.',
    'cat.loading': 'Каталог загружается…',
    // Каталог сервисов и наборы
    'svc.title': 'Каталог сервисов',
    'svc.lead': 'У каждого сервиса указаны идентификатор, версия, кто ведёт определение, реальная проба и условие прохождения. Набор — это правило над сервисами: все, любой, не менее K или только обязательные.',
    'svc.open': 'Открыть каталог',
    'svc.sets': 'Наборы',
    'svc.setsHint': 'Набор задаёт все свои поля, поэтому от предыдущего набора ничего не остаётся.',
    'svc.search': 'Название, id или хост',
    'svc.filterCategory': 'Категория',
    'svc.filterCapability': 'Что доказывает',
    'svc.loading': 'Каталог загружается…',
    'svc.empty': 'По этим фильтрам сервисов нет.',
    'svc.selected': 'Выбрано сервисов: {count}',
    'svc.applySelection': 'Проверять выбранное',
    'svc.applied': 'Набор {id} применён: проб {targets}, полей задано {fields}. Сохраните настройки или запустите проверку.',
    'svc.applyFailed': 'Набор не применён',
    'svc.saveOwn': 'Сохранить свой набор',
    'svc.clear': 'Очистить',
    'svc.setId': 'Идентификатор набора',
    'svc.setTitle': 'Название',
    'svc.rule': 'Правило',
    'svc.minPasses': 'Не менее K из дополнительных',
    'svc.saveHint': 'Свой набор хранит собственные копии определений, поэтому обновление каталога не изменит его за спиной.',
    'svc.saveSubmit': 'Сохранить набор',
    'svc.saved': 'Набор {id} сохранён. В нём собственные копии определений: {presets}.',
    'svc.saveFailed': 'Набор не сохранён',
    'svc.detailTitle': 'Сервис',
    'svc.probes': 'Пробы',
    'svc.passCondition': 'Условие прохождения',
    'svc.notProved': 'Не доказывает',
    'svc.limitations': 'Ограничения',
    'svc.cost': 'Стоимость',
    'svc.definitionChecked': 'Определение проверено',
    'svc.liveChecked': 'Живой ответ проверен',
    'svc.verified': 'Проверка',
    'svc.verified.documented': 'По документированному контракту',
    'svc.verified.legacy_definition': 'Определение перенесено из прошлой версии',
    'svc.verified.unverified_live': 'Живой ответ ещё не проверялся',
    'svc.maintainer': 'Кто ведёт',
    'svc.setOf': 'Наборы, где он есть',
    'svc.update': 'Обновить определения',
    'svc.updatePreview': 'Изменений нет: эти определения актуальны.',
    'svc.updateChanges': 'Определения изменились с момента сохранения набора: {count}.',
    'svc.updateApply': 'Применить обновление',
    'svc.updateDone': 'Набор обновлён, изменено определений: {count}.',
    'svc.updateFailed': 'Определения не обновлены',
    'svc.state.updated': 'изменено',
    'svc.state.added': 'добавлено',
    'svc.state.removed': 'удалено',
    'svc.state.deprecated': 'объявлен устаревшим',
    'svc.state.undeprecated': 'больше не устаревший',
    'svc.state.unchanged': 'без изменений',
    'svc.breaking': 'может изменить вердикт',
    'svc.appliedBadge': 'Применён сейчас',
    'svc.version': 'Версия',
    'svc.digest': 'Определение',
    'svc.required': 'Обязательные',
    'svc.optional': 'Дополнительные',
    'svc.rule.all': 'все сервисы',
    'svc.rule.any': 'любой дополнительный',
    'svc.rule.at_least': 'не менее K дополнительных',
    'svc.rule.none': 'только обязательные',
    'svc.capability': 'Доказывает',
    'svc.ruleLabel': 'Правило: {rule}, минимум {min}',
    'svc.loadFailed': 'Каталог сервисов не прочитан',
    // Коллекции: область проверки и таблицы результатов
    'pair.title': 'Сравнить две коллекции',
    'pair.hint': 'Совпадают протокол, адрес и порт. Даты добавления указаны по местному времени. Сравнение не меняет область проверки.',
    'pair.leftList': 'Коллекция A',
    'pair.rightList': 'Коллекция B',
    'pair.swap': 'Поменять A и B',
    'pair.save': 'Скачать счётчики в CSV',
    'pair.all': 'Все',
    'pair.left': 'Только A',
    'pair.shared': 'В обеих',
    'pair.right': 'Только B',
    'pair.different': 'Различия',
    'pair.summary': 'Полные списки · A — {a} · B — {b} · Общих адресов {shared} из {total} уникальных ({ratio})',
    'pair.empty': 'Обе коллекции пусты.',
    'pair.emptyGroup': 'В этой группе нет подходящих адресов.',
    'pair.range': '{start}–{end} из {matched} в группе · во всех группах {total}',
    'pair.open': 'Найти {proxy} в {side}',
    'pair.addedA': 'Добавлен в A',
    'pair.addedB': 'Добавлен в B',
    'pair.openIn': 'Найти в списке',
    'pair.same': 'Выберите другую коллекцию для B.',
    'pair.choose': 'Выберите две коллекции, чтобы увидеть совпадения.',
    'pair.failed': 'Не удалось сравнить списки. Обновите коллекции и повторите попытку.',
    'col.title': 'Коллекции и область проверки',
    'col.lead': 'Публичная база, перенесённый список и ваши собственные списки — это разные списки. Область решает, какой из них измеряет проверка и какие строки показывает таблица результатов; ничего не копируется из одного списка в другой.',
    'col.scope': 'Область проверки',
    'col.allCollections': 'Все коллекции',
    'col.newName': 'Название новой коллекции',
    'col.create': 'Создать',
    'col.created': 'Коллекция {name} создана. Она пуста и ни с чем не смешана.',
    'col.createFailed': 'Коллекция не создана',
    'col.public': 'публичная',
    'col.private': 'своя',
    'col.archived': 'в архиве',
    'col.members': 'адресов',
    'col.use': 'Выбрать как область',
    'col.scopeSet': 'Область проверки: {name}.',
    'col.scopeUnknown': 'Такой коллекции нет в локальной базе: проверка будет отклонена.',
    'col.membersTitle': 'Адреса выбранной коллекции',
    'col.membersHint': 'По одному адресу в строке: host:port или protocol://host:port. Адреса добавляются только в эту коллекцию; удаление одного не убирает его из других списков.',
    'col.add': 'Добавить адреса',
    'col.added': 'Добавлено {added}, уже было {known}, отклонено {rejected}.',
    'col.dropped': 'Адресов сверх предела не добавлено: {count}.',
    'col.addFailed': 'Адреса не добавлены',
    'col.remove': 'Убрать из этой коллекции',
    'col.removed': 'Убрано из «{name}». В других списках адрес остался.',
    'col.removeFailed': 'Адрес не убран',
    'col.membersEmpty': 'В этой коллекции пока нет адресов.',
    'col.browse': 'Коллекция для просмотра и редактирования',
    'col.chooseList': 'Выберите коллекцию',
    'col.search': 'Поиск по адресу или порту',
    'col.overlap': 'Вхождение в списки',
    'col.any': 'Все адреса',
    'col.shared': 'Есть в других коллекциях',
    'col.unique': 'Только в этой коллекции',
    'col.reset': 'Сбросить фильтры',
    'col.first': 'В начало',
    'col.prev': 'Назад',
    'col.next': 'Далее',
    'col.last': 'В конец',
    'col.range': '{start}–{end} из {matched} найденных · всего в коллекции {total}',
    'col.noMatches': 'Нет адресов, подходящих под эти фильтры.',
    'col.alsoIn': 'Также в списках «{names}»',
    'col.membersShown': 'Показано {shown} из {total} адресов.',
    'col.loadFailed': 'Коллекции не прочитаны',
    'col.noDatabase': 'Локальной базы ещё нет: сначала выполните сбор адресов.',
    'tb.collection': 'Коллекция:',
    'cat.col.source': 'Источник',
    'cat.col.format': 'Формат',
    'cat.col.access': 'Условия',
    'cat.col.state': 'Состояние',
    'cat.col.data': 'Данные',
    'cat.col.choice': 'Ваш выбор',
    'cat.state.never_checked': 'Ещё не проверялся',
    'cat.state.has_data': 'Проверен, данных не сохранено',
    'cat.state.last_good': 'Данные на диске',
    'cat.state.stale': 'Показываются более старые данные',
    'cat.state.failed': 'Последняя попытка не удалась',
    'cat.state.quarantined': 'Пауза после сбоев',
    'cat.state.not_proxy_source': 'Не список прокси-адресов',
    'cat.state.needs_access': 'Сбор недоступен — см. причину',
    'cat.state.rights_unresolved': 'Лицензия данных не установлена',
    'cat.state.custom': 'Ваш собственный список',
    'cat.state.retired': 'Больше нет в каталоге',
    'cat.retiredNote': 'Принятый каталог больше не содержит этот источник. Он остаётся в наборе, пока вы не уберёте его.',
    'cat.choice.selected': 'Входит в набор',
    'cat.choice.unselected': 'Не входит в набор',
    'cat.choice.disabled': 'Загрузка на паузе',
    'cat.action.details': 'Подробности',
    'cat.action.check': 'Проверить доступность и формат',
    'cat.action.pause': 'Поставить загрузку на паузу',
    'cat.action.resume': 'Возобновить загрузку',
    'cat.action.include': 'Добавить в набор',
    'cat.action.remove': 'Убрать из набора',
    'cat.action.exclude': 'Исключить его адреса из scope',
    'cat.action.recover': 'Снять паузу',
    'cat.age': 'Возраст данных',
    'cat.ageNone': 'данных пока нет',
    'cat.error': 'Причина',
    'cat.retryAfter': 'Повтор после',
    'cat.quarantineUntil': 'Пауза до',
    'cat.recognized': 'распознано',
    'cat.accepted': 'принято',
    'cat.rejected': 'отклонено',
    'cat.newUnique': 'не встречается у других источников в этом срезе',
    'cat.passedProfile': 'прошли ваш профиль',
    'cat.checkedByApp': 'проверено приложением',
    'cat.noLiveness': 'К прокси этого источника приложение не подключалось и не проверяло их.',
    'cat.detailTitle': 'Подробности источника',
    'cat.evidence': 'Доказательства исследования',
    'cat.rights': 'Условия и лицензия данных',
    'cat.termsLink': 'Первоисточник условий',
    'cat.checkedOn': 'Условия проверены',
    'cat.history': 'Последние наблюдения',
    'cat.cache': 'Сохранённые данные',
    'cat.cacheAge': 'Последний полный набор',
    'cat.cacheRecords': 'записей',
    'cat.time': 'Время',
    'cat.pages': 'страниц',
    'cat.noHistory': 'Наблюдений ещё не было.',
    'cat.reasons': 'Отклонено потому что',
    'cat.previewTitle': 'Предпросмотр: {name}',
    'cat.previewNote': 'Только доступность и формат. Эти адреса не проверялись как прокси и не попадают в базу.',
    'cat.previewFailed': 'Проверка не завершилась: {reason}.',
    'cat.previewTruncated': 'Проверка остановилась по собственному лимиту ({bytes} байт, {records} записей); остаток списка не считывался.',
    'cat.addTitle': 'Добавить свой адрес списка',
    'cat.addUrl': 'Адрес списка',
    'cat.addKind': 'Формат данных',
    'cat.addPrivate': 'Разрешить локальные адреса (только для собственных тестовых служб)',
    'cat.addPreview': 'Предпросмотр',
    'cat.addSubmit': 'Добавить в мой набор',
    'cat.addDone': 'Добавлен {id}. Проверьте его перед следующим сбором.',
    'cat.addExists': 'Этот адрес с таким форматом уже есть в наборе.',
    'cat.excludeTitle': 'Исключить уже полученные адреса {id}?',
    'cat.excludeBody': 'По умолчанию исключаются только адреса, которые в этом срезе не предлагает никакой другой источник. Адреса остаются в базе, история сохраняется — они убираются только из текущей области экспорта. Действие можно отменить очисткой исключений.',
    'cat.excludeShared': 'Исключать и адреса, которые отдают другие источники тоже',
    'cat.excludeDone': 'Из текущего scope исключено адресов этого источника: {count} из {total}.',
    'cat.scopeClear': 'Очистить исключения scope',
    'cat.scopeCleared': 'Исключения scope очищены: {count}.',
    'cat.group.public_free': 'Публичные бесплатные',
    'cat.group.permanent_free_quota': 'Постоянный free-тариф',
    'cat.group.free_with_key': 'Бесплатные с API-ключом',
    'cat.group.trial': 'Пробный период (trial), не постоянный тариф',
    'cat.group.paid': 'Платные',
    'cat.group.own_infrastructure': 'Собственный сервер',
    'cat.group.snapshot_unavailable': 'Снимок недоступен',
    'cat.group.unknown': 'Условия не установлены',
    'toast.cat.set': 'Набор применён: источников — {count}.',
    'toast.cat.paused': 'Загрузка на паузе для источников: {count}. Они остаются в наборе.',
    'toast.cat.resumed': 'Загрузка возобновлена для источников: {count}.',
    'toast.cat.removed': 'Убрано из набора: {count}. Кэш и история сохранены.',
    'toast.cat.added': 'Ваш список добавлен и выбран.',
    'toast.cat.recovered': 'Пауза снята. Сохранённые данные не тронуты.',
    'toast.cat.saved': 'Выбор источников сохранён.',
    'sources.eyebrow': 'ПРОЗРАЧНЫЙ СБОР',
    'sources.title': 'Источники и свои списки',
    'sources.lead': 'Все уникальные адреса из подключённых списков попадут в базу. Без ограничения первых N строк.',
    'sources.public': 'Публичные списки',
    'sources.use': 'Загружать прокси из источников',
    'sources.list': 'Источники: URL или протокол + URL, по одному на строке',
    'sources.timeout': 'Таймаут источника, секунд',
    'sources.reset': 'Встроенные источники',
    'sources.prune': 'Убрать мёртвые источники',
    'sources.pruneHint': 'Удаляет списки, которые в последнем экспорте дали хотя бы 20 адресов и ни одного рабочего.',
    'sources.update': 'Новые источники',
    'sources.updateHint': 'Добавляет списки, опубликованные на GitHub после выхода этой версии.',
    'toast.pruned': 'Удалено мёртвых источников: {count}.',
    'toast.prunedNone': 'Мёртвых источников нет: каждый проверенный список дал рабочие прокси, или экспорта ещё нет.',
    'toast.sourcesAdded': 'Добавлено новых источников: {count}.',
    'toast.sourcesCurrent': 'Список источников актуален.',
    'sources.hint': 'Обычный URL — HTTP-список. Для SOCKS4 / SOCKS5: socks4 URL / socks5 URL. Протокол неизвестен: auto URL. Любая веб-страница или CSV: text URL. Для JSON API с обходом страниц: geonode URL. Ошибки и неполные загрузки показаны ниже. По умолчанию включены лимиты размера и безопасная проверка адресов; локальные mock-источники доступны только через CLI-флаг.',
    'sources.off': 'Выключены',
    'own.title': 'Добавить свой список',
    'own.hint': 'Вставьте адреса или выберите TXT-файл. Дубликаты объединяются автоматически.',
    'own.file': '↑ Выбрать TXT-файл',
    'own.list': 'Один прокси на строку',
    'own.detect': 'Пробовать HTTP, SOCKS4 и SOCKS5 для адресов без протокола',
    'own.note': 'HTTP / CONNECT, SOCKS4 и SOCKS5. Только публичные IP без логина и пароля. База накапливается: отключение источников не удаляет ранее собранные адреса.',
    'own.collect': 'Только собрать адреса',
    'collect.starting': 'Запускаем сбор адресов…',
    'collect.live': 'Сбор: {done} / {total} источников. Адресов в базе: {count}.',
    'collect.complete': 'Сбор завершён. Адресов в базе: {count}. Этот сбор не проверяет их работоспособность. Запустите «Найти и проверить» для проверки.',
    'collect.stopped': 'Сбор остановлен. Адресов в базе: {count}. Этот сбор не проверяет их работоспособность.',
    'collect.failed': 'Ошибка сбора: {reason}. Журнал доступен на вкладке «Проверка».',
    'collect.workerError': 'код завершения процесса {code}',
    'collect.disconnected': 'Статус сбора недоступен: {reason}. Ожидаем соединение…',
    'collect.empty': 'Пригодных адресов не получено. Адресов в базе: {count}.',
    'collect.sourceErrors': ' Источников с ошибками: {count}.',
    'collect.report': 'Показать отчёт источников',
    'report.title': 'Отчёт по источникам',
    'report.none': 'Загрузки ещё не было',
    'report.denylistError': 'Ошибка чтения denylist — проверка будет неопределённой',
    'report.loaded': '{done} / {total} загружены полностью',
    'report.empty': 'Здесь будут результаты последнего сбора.',
    'report.source': 'Источник {number}',
    'report.ownList': 'Свой список',
    'report.emptyList': 'Пустой список',
    'report.noValid': 'Нет подходящих адресов',
    'report.done': 'Готово',
    'report.incomplete': 'Не завершено',
    'help.eyebrow': 'БЫСТРЫЙ СТАРТ · РУКОВОДСТВО',
    'help.title': 'От списков до проверенных рабочих прокси',
    'help.lead': 'Proxy Workbench автоматически находит тысячи публичных прокси, проверяет их на реальных сайтах и предоставляет единый адрес для всех ваших программ.',
    'help.s1.title': 'Выберите ваши сервисы',
    'help.s1.p1': 'Укажите сайты или API, для которых вам нужны прокси (например, YouTube или Telegram). Прокси отбирается только в том случае, если гарантированно открывает каждый из них.',
    'help.s1.p2': 'Для защиты от страниц-заглушек провайдера можно указать ключевое слово, которое обязательно должно присутствовать в ответе сервиса.',
    'help.s2.title': 'Умная проверка и замер скорости',
    'help.s2.p1': 'Приложение тестирует отклик, стабильность и скорость прокси несколькими повторными запросами. Это отсеивает нестабильные адреса, которые рвут соединение.',
    'help.s2.p2': 'Также можно включить замер реальной скорости загрузки в Мбит/с, чтобы отобрать прокси, идеально подходящие для потокового 4K видео.',
    'help.s3.title': 'Чистота, безопасность и анонимность',
    'help.s3.p1': 'Проверка по спам-базам DNSBL и локальному черному списку отсекает заблокированные адреса, снижая риск капчи или блокировки аккаунтов.',
    'help.s3.p2': 'Судья анонимности (Judge) определяет, скрывает ли прокси ваш реальный IP адрес: прозрачный, анонимный или элитный (Elite).',
    'help.s4.title': 'Подключение в 1 клик и экспорт',
    'help.s4.p1': 'Сортируйте прокси по скорости (минимальный пинг) или качеству. Скачивайте готовые списки или конфигурации для браузеров и клиентов.',
    'help.s4.p2': 'Или используйте локальный шлюз 127.0.0.1:8899: укажите его один раз в Telegram или браузере, и он будет автоматически переключать прокси без вашего участия!',
    'help.s5.title': 'Что важно понимать',
    'help.s5.p1': 'Это оценка доступности и времени ответа, не пропускной способности в Мбит/с. Публичный прокси может перестать работать после проверки: используйте «Перепроверить» для свежих результатов.',
    'help.s5.p2': 'Новые URL, параметры замеров, request-профиль или политика чистоты создают отдельный профиль. Настройки и история хранятся локально. Закрытие вкладки не останавливает приложение; для выхода закройте его окно терминала через Ctrl+C.',
    'help.clear': 'Удалить локальные результаты',
    'help.clearHint': 'Очищает базу проверенных прокси, но сохраняет все ваши персональные настройки и черный список (denylist).',
    'footer.tagline': 'Полный обход · Повторные замеры · Ваши сервисы',
    'target.name': 'Название сервиса',
    'target.defaultName': 'Свой сервис',
    'target.remove': 'Удалить сервис',
    'target.url': 'URL для проверки',
    'target.statuses': 'Допустимые HTTP-коды',
    'target.statusesPlaceholder': '200, 204 или 200-299',
    'target.contains': 'Текст в ответе (необязательно)',
    'target.containsPlaceholder': 'Например: healthy',
    'target.advanced': 'Метод, локальные заголовки и SHA-256',
    'target.method': 'Метод',
    'target.protocol': 'Протокол',
    'target.headers': 'Заголовки сервиса — JSON',
    'target.headersHint': 'Разрешены только безопасные HTTP-заголовки; значения не экспортируются, но запрос всё равно идёт через публичный прокси.',
    'target.sha256': 'SHA-256 тела ответа (необязательно)',
    'target.sha256Placeholder': 'Ожидаемый хеш ответа',
    'error.app': 'Ошибка приложения',
    'error.timeout': 'Запрос длился слишком долго; операция может ещё завершиться в фоне.',
    'error.network': 'Сервер недоступен. Приложение ещё запущено?',
    'error.langPack': 'Не удалось загрузить этот языковой пакет.',
    'error.maxTargets': 'Максимум 20 сервисов.',
    'error.needTarget': 'Нужен хотя бы один сервис.',
    'error.statusFormat': 'Укажите HTTP-коды: например 200, 204 или 200-299.',
    'error.statusRange': 'HTTP-код должен быть от 100 до 599.',
    'error.headersJson': 'Заголовки сервиса должны быть корректным JSON.',
    'error.urlRequired': 'Введите URL каждого сервиса.',
    'error.fileNotReady': 'Файл ещё не готов.',
    'toast.saved': 'Настройки сохранены.',
    'toast.exporting': 'Формируем файлы по выбранным фильтрам.',
    'toast.started': 'Запуск принят. Прогресс появится через несколько секунд.',
    'toast.stopping': 'Останавливаем и сохраняем завершённые проверки.',
    'toast.cleared': 'Локальные результаты удалены: {count}.',
    'toast.sourcesReset': 'Встроенные источники восстановлены. Сохраните настройки.',
    'toast.listLoaded': 'Список загружен. Он будет добавлен при сборе.',
    'sources.lines': 'строк',
    'sources.editorTitle': 'Редактор',
    'sources.fileDropHint': 'или перетащите файл сюда (.txt, .list)',
    'report.statusDone': 'Выполнено',
    'report.statusError': 'Ошибка',
    'report.statusBlocked': 'Заблокировано',
    'report.statusEmpty': 'Пустой список',
    'report.statusNoValid': 'Нет адресов',
    'details.attemptNum': 'Попытка #{number}',
    'details.targetService': 'Сервис {number}',
    'details.time': 'Время',
    'details.bytes': 'Байты',
    'details.status': 'Статус',
    'details.passedRatio': '{passed} из {total} успешно',
    'confirm.clear': 'Удалить локальную базу, профили и экспорты? Настройки и denylist останутся.',
    'confirm.denylist': 'Добавить выбранные прокси ({count}) в локальный denylist? Их исключат из будущего сбора, проверок и экспорта.',
    'nav.gateway': 'Ротирующий шлюз',
    'nav.mobile': 'Мобильные клиенты',
    'scenario.title': 'Умные экспресс-сценарии',
    'scenario.subtitle': 'Готовые смарт-шаблоны под популярные задачи',
    'scenario.telegram': 'Telegram: веб-страница',
    'scenario.telegramDesc': 'Проверяет публичную веб-страницу через прокси; звонки и протокол приложения не измеряются',
    'scenario.youtube': 'YouTube: страница и скорость',
    'scenario.youtubeDesc': 'Ответ страницы и отдельный замер скорости в Mbit/s; это не гарантия качества видео',
    'scenario.anon': 'Отбор по анонимности',
    'scenario.anonDesc': 'Проверка скрытности через Judge и жесткая фильтрация по черным спискам',
    'scenario.scrape': 'Массовый обход',
    'scenario.scrapeDesc': '256 потоков, 2с таймаут, мгновенный отсев для десятков тысяч адресов',
    'scenario.custom': 'Экспертный',
    'scenario.customDesc': 'Полный ручной контроль всех сетевых параметров и фильтров',
    'scenario.telegramHint': 'Проверяет, отвечает ли публичная веб-страница сервиса через прокси. Звонки и протокол приложения не измеряются.',
    'scenario.youtubeHint': 'Проверяет, отвечает ли страница, и отдельно замеряет загрузку в Мбит/с. Эта цифра не гарантирует качество видео.',
    'scenario.anonHint': 'Проверяет выходной адрес через Judge и DNSBL-зоны и оставляет только запрошенные строки.',
    'scenario.scrapeHint': '256 воркеров, таймаут подключения 2 с, предфильтрация больших списков. Без Judge анонимности и замера скорости.',
    'scenario.customHint': 'Полный ручной контроль всех параметров проверки, анонимности и экспорта',
    'scenario.applied': 'Сценарий применён. Нажмите «Найти и проверить» для запуска.',
    'scenario.customUnchanged': 'Пользовательские настройки не изменены; измените поля вручную.',
    'scenario.version': 'Пресет v{number}',
    'monitor.liveStream': 'Живая лента проверок',
    'monitor.liveStreamIdle': 'Проверяемые адреса отображаются здесь с пингом и статусом.',
    'monitor.liveStreamSource': 'Реальные события измерений: одно на завершённую проверку',
    'monitor.job': 'Задание',
    'code.title': 'Код',
    'view.label': 'Представление',
    'view.fresh': 'Свежие',
    'view.stale': 'Истёкшие',
    'view.failed': 'Ошибки',
    'view.unknown': 'Время неизвестно',
    'view.all': 'Все строки',
    'plan.title': 'Проверить настройки',
    'plan.help': 'Анализ текущей формы выполняется локально. Настройки не сохраняются, запросы к сервисам не отправляются.',
    'plan.bounds': 'Число запросов рассчитано для одного адреса. Дополнительные проверки и загрузка источников в него не входят.',
    'plan.example': 'Смоделировать попытки',
    'plan.explain': 'Задавайте исход каждой попытки по очереди. Пример показывает только работу порога успешности.',
    'plan.fill': 'Остальные успешны',
    'plan.undo': 'Шаг назад',
    'plan.reset': 'Сначала',
    'plan.edit': 'Перейти к полю',
    'plan.judge': 'Сервис проверки анонимности',
    'plan.invalid': 'Проверьте поле «{field}»',
    'plan.incomplete': 'Исправьте значение, чтобы получить расчёт.',
    'plan.error': 'Не удалось проверить настройки. Повторите попытку.',
    'plan.clean': 'Противоречий в этих настройках не найдено.',
    'plan.attention': 'Замечаний к настройкам — {count}',
    'plan.rules': 'Каждому сервису нужно успешных попыток — {required} из {attempts}. Допустимо ошибок на сервис — {allowed}.',
    'plan.early': 'Досрочная остановка включена. Запросов на адрес — от {min} до {max}.',
    'plan.full': 'Досрочная остановка выключена. Запросов на адрес — {max}.',
    'plan.limits': 'На запрос — {timeout} с, из них на подключение до {connect} с. Лимит тела ответа — {bytes} байт.',
    'plan.head_body': 'При HEAD нет тела ответа для проверки текста или контрольной суммы. Проверьте метод и условия.',
    'plan.contains_limit': 'Ожидаемый текст в UTF-8 длиннее лимита ответа.',
    'plan.bodyless_status': 'Для разрешённых кодов HTTP не предусмотрено нужное тело ответа.',
    'plan.duplicate_target': 'Повторяет сервис №{number} с тем же запросом и условиями.',
    'plan.url_fragment': 'Часть URL после # не передаётся серверу.',
    'plan.repeated_status': 'Повторяющиеся коды HTTP учитываются один раз.',
    'plan.connect_capped': 'Общее время запроса ограничивает заданный таймаут подключения.',
    'plan.missing_judge': 'Для выбранного уровня анонимности нужен сервис проверки.',
    'plan.pending': 'Исход пока открыт',
    'plan.passed': 'Порог достигнут',
    'plan.failed': 'Порог недостижим',
    'plan.next': 'Далее сервис №{number}, попытка №{attempt}.',
    'plan.stop': 'Остановка на сервисе №{number}, попытка №{attempt}. Пропущено — {count}.',
    'plan.end': 'Все попытки завершены.',
    'plan.counts': 'Успехи — {passed} · Ошибки — {failed} · Осталось — {left}',
    'plan.needed': 'Нужно ещё — {count}',
    'movement.title': 'Изменения по адресам',
    'movement.help': 'Сравниваем последний замер каждого адреса за два соседних периода. Для этой сводки учитываются только период и коллекция. Фильтры основной таблицы не меняются.',
    'movement.period': 'Дней в периоде',
    'movement.search': 'Адрес или порт',
    'movement.group': 'Изменение',
    'movement.reason': 'Последняя ошибка в паре',
    'movement.threshold': 'Разница от, мс',
    'movement.order': 'Сортировка',
    'movement.byChange': 'Сначала новые отказы',
    'movement.byLatency': 'По росту задержки',
    'movement.byDate': 'Сначала последние',
    'movement.privacy': 'В CSV попадают только счётчики по группам с учётом фильтров. Задержка сравнивается только у двух успешных проверок с известным временем ответа.',
    'movement.absent': 'Нет замера',
    'movement.badThreshold': 'Введите разницу в миллисекундах от нуля.',
    'movement.summary': 'Адресов — {count}. Проверены в обоих периодах — {paired}.',
    'movement.limited': 'История показана частично. Достигнут лимит чтения или пропущены некорректные адреса.',
    'movement.failed': 'Не удалось сравнить периоды. Проверьте коллекцию и обновите данные.',
    'movement.regressed': 'Новый отказ',
    'movement.recovered': 'Восстановился',
    'movement.steady_pass': 'Два успеха',
    'movement.steady_fail': 'Два отказа',
    'movement.only_current': 'Только сейчас',
    'movement.only_previous': 'Только раньше',
    'movement.slower': 'Стали медленнее',
    'movement.faster': 'Стали быстрее',
    'trend.title': 'История замеров',
    'trend.open': 'Разобрать историю',
    'trend.scope': 'До 200 проверок по выбранный замер включительно. Учитываются одинаковые профиль, сеть, коллекция и версия доступа. Время местное.',
    'trend.window': 'Проверок в каждом периоде',
    'trend.before': 'Раньше',
    'trend.recent': 'Сейчас',
    'trend.change': 'Разница',
    'trend.passRate': 'Доля успехов',
    'trend.passCount': 'Успешные',
    'trend.measured': 'С задержкой',
    'trend.delta': '{value} п. п.',
    'trend.content': 'Размер ответа',
    'trend.longest': 'Самая длинная серия отказов',
    'trend.successRun': 'Подряд успешных в конце периода — {count}',
    'trend.failureRun': 'Подряд неудачных в конце периода — {count}',
    'trend.causes': 'Первая известная причина каждого отказа',
    'trend.method': 'Последние проверки сравниваются с таким же количеством предыдущих. Задержка считается по успешным проверкам с известным временем ответа. Прочерк означает отсутствие данных.',
    'trend.short': 'Для сравнения двух периодов нужно хотя бы 10 сопоставимых проверок.',
    'trend.filter': 'Фильтр журнала',
    'trend.download': 'Скачать CSV · строк {count}',
    'trend.private': 'Фильтр влияет только на журнал и CSV. В файле указаны время UTC, результат, задержка и категория ошибки. Адресов, имён и текстов ошибок в файле нет.',
    'trend.empty': 'Сопоставимых замеров в истории пока нет.',
    'trend.more': 'Показаны 200 последних сопоставимых проверок.',
    'trend.limited': 'Достигнут лимит чтения истории. Статистика охватывает только показанные записи.',
    'trend.failed': 'Не удалось загрузить историю замеров. Повторите попытку.',
    'measure.threshold': 'Минимальная успешность по сервисам — {actual}. Порог — {required}.',
    'measure.revisionMismatch': 'Этот замер сделан с другой версией доступа.',
    'measure.revision': 'Версия доступа {number}',
    'measure.failed': 'Ошибка',
    'measure.content': 'В ответе нет ожидаемого текста',
    'measure.hash': 'Контрольная сумма ответа не совпала',
    'measure.noStatus': 'Нет кода HTTP',
    'measure.unnumbered': 'Попытка без номера',
    'measure.all': 'Все попытки',
    'measure.failures': 'Неудачные попытки',
    'measure.successes': 'Успешные попытки',
    'measure.service': 'Сервис',
    'measure.allServices': 'Все сервисы',
    'measure.inspectService': 'Показать сохранённые попытки для сервиса «{name}»',
    'measure.filter': 'Показать попытки',
    'measure.invalid': 'Исключено записей — {count}. Это дубли, повреждённые данные или проверки соединения без ответа сервиса.',
    'measure.shown': 'Показано {shown} из {total}',
    'measure.empty': 'Нет попыток по выбранному фильтру.',
    'measure.changed': 'Замер изменился или больше недоступен. Обновите таблицу и выберите строку заново.',
    'measure.unavailable': 'Не удалось открыть этот замер. Повторите попытку.',
    'ranking.title': 'Как рассчитан рейтинг?',
    'ranking.hint': 'Нажмите на рейтинг, чтобы увидеть расчёт.',
    'ranking.score': 'Рейтинг {value}',
    'ranking.help': 'Выберите другую строку на этой странице или закрепите A для сравнения на соседних страницах. Сохраняются значения на момент закрепления. Смена фильтров сбрасывает закрепление.',
    'ranking.first': 'Результат A',
    'ranking.second': 'Сравнить с B',
    'ranking.none': 'Без сравнения',
    'ranking.pin': 'Закрепить A',
    'ranking.clear': 'Открепить',
    'ranking.pinned': 'Закреплено · {value}',
    'ranking.factor': 'Фактор',
    'ranking.uptime': 'История проверок',
    'ranking.rarity': 'Редкость',
    'ranking.source': 'Статистика источников',
    'ranking.total': 'Итоговый рейтинг',
    'ranking.checks': 'Успешно {passes} из {checks}',
    'ranking.estimated': 'Оценка по одной текущей проверке',
    'ranking.noHistory': 'Нет пригодной истории',
    'ranking.families': 'Независимых издателей — {count}',
    'ranking.noFamilies': 'Данных о списках нет. Балл не снижается.',
    'ranking.sources': 'Учтено оценок источников — {count} · {ratio} от лучшего показателя',
    'ranking.noSources': 'Нет статистики. Принято 50% от лучшего показателя.',
    'ranking.tie': 'Рейтинг одинаковый. При равенстве таблица сортирует по адресу.',
    'ranking.gap': 'Преимущество {side} в баллах — {gap}.',
    'ranking.method': 'Как устроен расчёт',
    'ranking.formula': 'Качество умножается на три коэффициента. Каждый равен 0,5 плюс половина соответствующей доли. Округление применяется только при выводе и для итогового рейтинга.',
    'ranking.historyHelp': 'Для истории берётся доля успешных проверок.',
    'ranking.rarityHelp': 'Для редкости единица делится на квадратный корень из числа независимых издателей. Зеркала считаются вместе. Если данных нет, принимается один издатель.',
    'ranking.sourceHelp': 'Для каждого источника с данными доля равна (успешные проверки + 1) / (все проверки + 10). Среднее делится на лучший показатель среди источников снимка.',
    'ranking.admission': 'Рейтинг определяет порядок строк. Статус проверки и срок действия оцениваются отдельно.',
    'countryRule.title': 'Как определять страну',
    'countryRule.endpoint': 'Адрес прокси',
    'countryRule.exclude': 'Исключать неизвестные',
    'countryRule.flag': 'Оставлять с пометкой «Нужен замер»',
    'countryRule.defaults': 'Вернуть стандартные правила',
    'countryRule.help': 'Выберите страны в фильтре выше. В строках показаны адрес прокси и через стрелку — выход. Сводка группирует по стране адреса. Выбор страны из сводки вернёт стандартные правила. Новые проверки не запускаются.',
    'countryRule.match.endpoint': 'По адресу',
    'countryRule.match.exit': 'По выходу',
    'countryRule.match.both': 'Оба совпадают',
    'countryRule.match.unverified': 'Не подтверждено',
    'countryRule.match.needs_measurement': 'Нужен замер',
    'picked.copyScope': 'Скопировать выборку',
    'picked.exportScope': 'Скачать выборку',
    'pickedList.view': 'Открыть коллекцию',
    'pickedList.title': 'Сохранить в личную коллекцию',
    'pickedList.open': 'В коллекцию',
    'pickedList.target': 'Куда сохранить',
    'pickedList.new': 'Создать новую коллекцию',
    'pickedList.add': 'Добавить новые адреса',
    'pickedList.compare': 'Нажмите «Предпросмотр», чтобы увидеть, какие адреса уже есть в коллекции.',
    'pickedList.fresh': 'Новые адреса — {count}',
    'pickedList.known': 'Уже в коллекции — {count}',
    'pickedList.ready': '«{name}». Добавится адресов — {count}. Уже есть — {known}.',
    'pickedList.allKnown': 'Все отмеченные адреса уже есть в «{name}». Добавлять нечего.',
    'pickedList.done': '«{name}». Добавлено — {count}. Без изменений — {known}.',
    'pickedList.changed': 'Коллекция изменилась или недоступна. Повторите предпросмотр или выберите другую коллекцию.',
    'pickedList.uncertain': 'Сохранение не подтверждено. Перед повтором проверьте содержимое коллекции.',
    'pickedList.count': 'Адресов для сохранения — {count}',
    'pickedList.help': 'Включены все отмеченные в этом окне адреса, даже скрытые поиском. Выделение основной таблицы и настройки проверок не изменятся.',
    'pickedList.review': 'Нажмите «Предпросмотр», чтобы проверить название и выбранные замеры.',
    'pickedList.stale': 'Выделение или один из замеров изменились. Закройте окно и выберите адреса заново.',
    'pickedList.failed': 'Не удалось проверить выбор. Проверьте название и повторите попытку.',
    'picked.title': 'Выбранные адреса',
    'picked.review': 'Выбрано — {count} · Проверить',
    'picked.here': 'На странице — {here}. На других — {other}.',
    'picked.help': 'Каждый адрес указан один раз. Позиция и задержка относятся к выбранному замеру. Снимите отметки с ненужных адресов.',
    'picked.where': 'Страница',
    'picked.all': 'Все выбранные',
    'picked.other': 'Другие страницы',
    'picked.order': 'Порядок выбора',
    'picked.position': 'Позиция при выборе',
    'picked.remove': 'Снять отметки с найденных',
    'picked.keep': 'Оставить только найденные',
    'picked.revert': 'Вернуть отметки',
    'picked.save': 'Применить выбор',
    'picked.saveCount': 'Применить выбор · {count}',
    'picked.summary': 'Останется адресов — {count}. Снимем отметок — {removed}.',
    'picked.limit': 'Можно выбрать до 1 000 адресов. Прежнее выделение сохранено.',
    'picked.changed': 'Выборка или выделение изменились. Закройте окно и проверьте таблицу.',
    'picked.loading': 'Таблица обновляется. Повторите после обновления.',
    'batchMarks.title': 'Проверка изменений пометок',
    'batchMarks.policy': 'Существующие заметки',
    'batchMarks.empty': 'Заполнить только пустые',
    'batchMarks.replace': 'Заменить и непустые заметки',
    'batchMarks.apply': 'Применить изменения',
    'batchMarks.applyCount': 'Применить · {count}',
    'batchMarks.retry': 'Проверить заново',
    'batchMarks.clear': 'Очистить заметки',
    'batchMarks.newNote': 'Новая заметка',
    'batchMarks.rows': 'Строк в выборке',
    'batchMarks.addresses': 'Уникальных адресов',
    'batchMarks.changed': 'Будут изменены',
    'batchMarks.unchanged': 'Без изменений',
    'batchMarks.created_notes': 'Новых заметок',
    'batchMarks.overwritten_notes': 'Заменяемых заметок',
    'batchMarks.cleared_notes': 'Удаляемых заметок',
    'batchMarks.protected_notes': 'Останутся без замены',
    'batchMarks.ready': 'Каждый адрес изменится один раз, даже если у него несколько замеров. Правку можно отменить целиком в истории действий.',
    'batchMarks.noop': 'Правка ничего не изменит.',
    'batchMarks.confirmClear': 'Подтверждаю очистку заметок — {count}',
    'batchMarks.confirmReplace': 'Подтверждаю замену заметок — {count}',
    'batchMarks.conflict': 'Выборка или пометки изменились. Повторите предпросмотр или обновите таблицу.',
    'batchMarks.invalid': 'Проверьте выборку и текст. Тег должен занимать одну строку до 40 символов, заметка — до 2 000 символов.',
    'batchMarks.failed': 'Не удалось подтвердить изменения. Обновите таблицу перед повторной попыткой.',
    'batchMarks.saving': 'Сохраняем пометки…',
    'batchMarks.done': 'Изменено адресов — {count}',
    'limits.title': 'Что изменит другой порог успешности?',
    'limits.help': 'Используем одну выборку замеров и проверяем только число успехов на каждый сервис. Настройки и фильтры не меняются. Новых запросов к сервисам нет.',
    'limits.unavailable': 'В профиле не указано число попыток или оно вне поддерживаемого диапазона.',
    'limits.evidence': 'Полные замеры — {complete}. Частичные — {partial}. Без пригодных попыток — {empty}.',
    'limits.omitted': 'Не учтены попытки без номера — {unnumbered}, а также дубли и некорректные записи — {invalid}.',
    'limits.value': 'Нужно успехов на каждом сервисе — {k} из {n}',
    'limits.less': 'Уменьшить требование на один успех',
    'limits.more': 'Увеличить требование на один успех',
    'limits.current': 'Текущий порог таблицы',
    'limits.reset': 'Вернуть текущий порог',
    'limits.save': 'Все пороги в CSV',
    'limits.why': 'Учитываются только пронумерованные попытки. Успех или отказ подтверждён, если пропущенные ответы уже не могут изменить итог. В разницу входят только однозначные переходы.',
    'limits.gained': 'Из отказа в успех по сравнению с порогом {base} из {n} — {count}.',
    'limits.lost': 'Из успеха в отказ по сравнению с порогом {base} из {n} — {count}.',
    'limits.compare': 'Пороги, при которых меняется итог',
    'limits.short': '{k} из {n}',
    'limits.required': 'Порог',
    'limits.passed': 'Успех',
    'limits.failed': 'Отказ',
    'limits.unknown': 'Неясно',
    'limits.service': 'Сервис',
    'targetIssues.title': 'Замеры сервиса',
    'targetIssues.open': 'Разобрать замеры',
    'targetIssues.kind': 'Итог замера',
    'targetIssues.issues': 'Есть хотя бы одна ошибка',
    'targetIssues.reason': 'Причина ошибки',
    'targetIssues.any': 'Все причины',
    'targetIssues.empty': 'Нет замеров с такими условиями.',
    'targetIssues.help': 'Здесь собраны замеры со всех страниц. Одна строка соответствует одному замеру. Числа рядом с причинами показывают количество неудачных попыток.',
    'targetHealth.title': 'Диагностика сервисов',
    'targetHealth.help': 'Анализ попыток со всех страниц без новых обращений к сервисам.',
    'targetHealth.mode': 'Какие замеры учитывать',
    'targetHealth.all': 'Все статусы результатов',
    'targetHealth.view': 'Текущая вкладка результатов',
    'targetHealth.service': 'Сервис {number}',
    'targetHealth.method': 'Как читать эти показатели',
    'targetHealth.compare': 'Адрес попадает в сравнение, если в одном замере проверили этот сервис и получили успешный ответ от другого. Каждый адрес учитывается один раз.',
    'targetHealth.threshold': 'Предупреждение появляется, если есть хотя бы пять сопоставимых адресов и минимум на 80% из них этот сервис ни разу не ответил успешно. Само по себе это не доказывает сбой сервиса.',
    'targetHealth.skips': 'Отсутствие результата после досрочной остановки считается пропуском. Некорректные и повторяющиеся записи попыток исключены. Смешанный итог означает и успехи, и ошибки в одном замере.',
    'targetHealth.private': 'В CSV попадают номера сервисов и счётчики. Названия, URL, адреса, фильтры и исходные тексты ошибок не включаются.',
    'targetHealth.ratio': '{count} из {total}',
    'targetHealth.requests': 'Успешные попытки · {ratio} ({percent})',
    'targetHealth.unmeasured': 'Нет достоверных попыток',
    'targetHealth.signal': 'Повторяющийся сбой',
    'targetHealth.notTested': 'Нет данных',
    'targetHealth.success': 'Все попытки успешны',
    'targetHealth.notEnough': 'Мало данных для сравнения',
    'targetHealth.review': 'Есть ошибки',
    'targetHealth.isolated': 'Этот сервис ни разу не ответил успешно на {ratio} сопоставимых адресов, где другие сервисы отвечали.',
    'targetHealth.noPeers': 'Нет замеров, в которых проверяли этот сервис и успешно обращались к другому.',
    'targetHealth.passed_rows': 'Только успехи',
    'targetHealth.failed_rows': 'Только ошибки',
    'targetHealth.mixed_rows': 'Смешанный итог',
    'targetHealth.missing_rows': 'Нет записи',
    'targetHealth.skipped_rows': 'Пропуск после остановки',
    'targetHealth.reasons': 'Неудачные попытки по причинам',
    'targetHealth.rate_limit': 'HTTP 429 · ограничение частоты',
    'targetHealth.proxy_auth': 'HTTP 407 · авторизация прокси',
    'targetHealth.http_5xx': 'HTTP 5xx · ошибка сервера',
    'targetHealth.http_4xx': 'Прочие HTTP 4xx',
    'targetHealth.http_3xx': 'HTTP 3xx · перенаправление',
    'targetHealth.timeout': 'Истекло время ожидания',
    'targetHealth.dns': 'Ошибка DNS',
    'targetHealth.tls': 'Ошибка TLS',
    'targetHealth.connect': 'Ошибка соединения',
    'targetHealth.assertion': 'Ответ не соответствует условиям',
    'targetHealth.response_limit': 'Ответ больше лимита',
    'targetHealth.tip.response_limit': 'Сверьте размер ожидаемого ответа с установленным лимитом.',
    'targetHealth.other': 'Прочее или неизвестно',
    'targetHealth.tip.rate_limit': 'Проверьте ограничения сервиса на частоту запросов и снизьте нагрузку.',
    'targetHealth.tip.proxy_auth': 'Проверьте настройки доступа к прокси.',
    'targetHealth.tip.http_5xx': 'Проверьте состояние сервиса, прежде чем оценивать адреса.',
    'targetHealth.tip.assertion': 'Сверьте требования к содержимому с образцом корректного ответа.',
    'targetHealth.tip.tls': 'Проверьте срок действия сертификата и системное время.',
    'targetHealth.tip.dns': 'Проверьте имя сервиса и настройки DNS.',
    'targetHealth.tip.status': 'Проверьте путь к сервису и ожидаемые коды HTTP.',
    'targetHealth.tip.transport': 'Сравните ошибки по разным сервисам, прежде чем делать вывод о причине.',
    'targetHealth.signals': 'Сервисов с повторяющимися сбоями — {count}. Сначала проверьте эти сервисы и требования к ответам.',
    'targetHealth.quiet': 'Ни один сервис не достиг порога предупреждения.',
    'targetHealth.limited': 'Недостаточно сопоставимых адресов для вывода о повторяющемся сбое.',
    'targetHealth.totals': 'Сервисы — {services} · уникальные адреса — {addresses} · замеры — {rows}',
    'targetHealth.coverage': 'Досрочных остановок — {aborted}. Исключено записей попыток — {invalid}.',
    'targetHealth.changed': 'Результаты изменились. Обновите диагностику.',
    'targetHealth.empty': 'В этой выборке нет замеров.',
    'targetHealth.failed': 'Не удалось прочитать записанные попытки. Обновите данные и повторите.',
    'targetHealth.noTransfer': 'Этот профиль не проверяет ответы сервисов.',
    'viewPair.title': 'Сравнение представлений',
    'viewPair.run': 'Сравнить',
    'viewPair.open': 'Сравнить представления',
    'viewPair.help': 'Сравнение по всем страницам локальных результатов. Новые проверки не запускаются.',
    'viewPair.left': 'Представление A',
    'viewPair.right': 'Представление B',
    'viewPair.metric': 'Показатель',
    'viewPair.addresses': 'Уникальные адреса',
    'viewPair.rows': 'Замеры',
    'viewPair.median': 'Медиана задержки, мс',
    'viewPair.p95': '95-й процентиль, мс',
    'viewPair.samples': 'Замеры с задержкой',
    'viewPair.settings': 'Отличия фильтров и столбцов',
    'viewPair.identical': 'Фильтры и столбцы совпадают.',
    'viewPair.download': 'Сводка CSV',
    'viewPair.note': 'Для задержки учитываются только замеры с известным значением. У 95% таких замеров задержка не превышает 95-й процентиль. CSV не содержит названий, фильтров и адресов.',
    'viewPair.needTwo': 'Для сравнения сохраните хотя бы два представления.',
    'viewPair.distinct': 'Выберите два разных представления.',
    'viewPair.published': 'Опубликованный снимок · сравнение {time}',
    'viewPair.legacy': 'Локальные данные без публикации · сравнение {time}',
    'viewPair.overlap': 'Общих адресов — {shared} из {total} ({ratio})',
    'viewPair.empty': 'В обоих представлениях нет подходящих строк.',
    'viewPair.noSnapshot': 'Пока нет доступных локальных результатов.',
    'viewPair.noCollection': 'Для одного из представлений на этом устройстве нет нужной коллекции.',
    'viewPair.failed': 'Не удалось сравнить представления. Повторите попытку.',
    'viewEdit.manage': 'Мои представления',
    'viewEdit.search': 'Поиск по названию, стране, тегу или коллекции',
    'viewEdit.open': 'Подробнее',
    'viewEdit.empty': 'Представлений пока нет. В разделе «Результаты» нажмите «Сохранить представление», чтобы запомнить фильтры и столбцы.',
    'viewEdit.back': 'К списку',
    'viewEdit.apply': 'Применить',
    'viewEdit.rename': 'Переименовать',
    'viewEdit.duplicate': 'Создать копию',
    'viewEdit.copyName': 'Копия · {name}',
    'viewEdit.update': 'Обновить из таблицы',
    'viewEdit.field': 'Параметр',
    'viewEdit.saved': 'Сохранено',
    'viewEdit.current': 'В таблице',
    'viewEdit.createHint': 'Сохраните фильтры и столбцы таблицы под новым названием.',
    'viewEdit.updateHint': 'Здесь показаны только отличия. После подтверждения сохранятся настройки из таблицы.',
    'viewEdit.replace': 'Сохранить изменения',
    'viewEdit.same': 'В таблице уже выбраны эти фильтры и столбцы.',
    'viewEdit.deleteHint': 'Удалить представление без возможности отмены? Результаты и коллекции останутся на месте.',
    'viewEdit.changed': 'Представление изменилось в другом окне. Загрузите последнюю версию перед правкой.',
    'viewEdit.gone': 'Представление уже удалено.',
    'viewEdit.taken': 'Название занято. Введите другое или откройте «Мои представления» для обновления сохранённого.',
    'viewEdit.unavailable': 'Скрытое представление',
    'viewEdit.hidden': 'Запись может содержать личные данные или неподдерживаемые параметры. Доступно только удаление.',
    'viewEdit.invalid': 'Проверьте название, фильтры и выбранные столбцы.',
    'viewEdit.reload': 'Загрузить последнюю версию',
    'viewEdit.saving': 'Сохраняем…',
    'viewEdit.savedChanges': 'Изменения сохранены.',
    'viewEdit.basis': 'Источник страны',
    'viewEdit.exit': 'Выходной адрес',
    'viewEdit.either': 'Адрес или выход',
    'viewEdit.unknown': 'Неизвестная страна',
    'viewEdit.include_unverified': 'Включать неподтверждённые',
    'viewEdit.require_measurement': 'Требовать замер',
    'results.views': 'Сохранённые представления',
    'views.export': 'Экспорт представлений',
    'views.importPreviewTitle': 'Проверка представлений перед импортом',
    'views.importPreviewApply': 'Импортировать представления',
    'views.importPreviewUnchanged': 'Нет новых представлений для импорта.',
    'views.importPreviewIncoming': 'Название в файле',
    'views.importPreviewFinal': 'Название после импорта',
    'views.importPreviewAction': 'Действие',
    'views.importPreviewAdd': 'Добавить',
    'views.importPreviewSkip': 'Такое представление уже сохранено',
    'views.importPreviewSaving': 'Импортируем представления…',
    'views.imported': 'Представления импортированы.',
    'views.fileInvalid': 'Некорректный файл представлений.',
    'views.importPreviewStale': 'Представления изменились после предпросмотра. Проверьте файл заново.',
    'views.fileUnavailable': 'Не удалось обработать файл представлений. Проверьте доступ к папке данных.',
    'views.checkCredentials': 'Проверьте названия и фильтры представлений на наличие учётных данных.',
    'results.viewSave': 'Сохранить представление',
    'results.viewName': 'Название представления',
    'results.viewApplied': 'Применено представление: {name}',
    'results.viewSaved': 'Представление сохранено: {name}',
    'results.viewDeleted': 'Представление удалено',
    'results.scope': 'Область массовых операций',
    'scope.page': 'Текущая страница',
    'scope.selected': 'Выделенное',
    'scope.allMatching': 'Все подходящие',
    'results.columns': 'Колонки',
    'results.columnsSaved': 'Колонки сохранены',
    'results.matrix': 'Матрица целей',
    'results.matrixHint': 'Нажмите на ячейку, чтобы увидеть сохранённые попытки. В ячейке показаны доля успешных попыток и медиана их задержки на текущей странице.',
    'results.matrixIssues': 'Только со сбоями или без замеров',
    'results.matrixClear': 'На этой странице все записанные попытки по каждому сервису успешны.',
    'results.matrixClose': 'Закрыть матрицу',
    'results.tag': 'Тег',
    'results.untag': 'Снять тег',
    'results.note': 'Заметка',
    'results.favorite': 'В избранное',
    'results.unfavorite': 'Убрать из избранного',
    'results.exclude': 'Исключить из моего списка',
    'results.include': 'Вернуть в мой список',
    'results.bulkRecheck': 'Перепроверить',
    'results.bulkRecheckHint': 'Полная перепроверка: строка результата и её свежесть обновятся.',
    'results.bulkDone': '{op}: строк — {count}',
    'results.undo': 'Отменить',
    'results.undone': 'Отменено: {summary}',
    'results.nothingUndo': 'Отменять нечего',
    'results.history': 'Последние действия',
    'results.freshness': 'Свежесть',
    'results.tagInput': 'Название тега',
    'results.noteInput': 'Текст заметки',
    'results.selectionScopeHint': 'Выделение относится к текущей области. Смена фильтров или поколения очищает его.',
    'results.selectionCleared': 'Выделение очищено: область изменилась',
    'results.snapshotBroken': 'Опубликованный снимок не читается; таблица остаётся пустой, а не показывает посторонние строки.',
    'results.snapshotReason': 'Почему список такой: {reason}.',
    'results.detail.ok': 'набор собран и принят',
    'results.detail.rejected': 'строки отклонены политикой',
    'results.detail.all_expired': 'все строки истекли; нужна новая проверка',
    'results.detail.all_untrusted': 'нет строк с подтверждённой чистотой',
    'results.detail.all_failed': 'все строки провалили измерение',
    'results.detail.nothing_in_scope': 'в области нет ни одного адреса',
    'results.detail.empty_no_match': 'ничего не подошло под фильтры',
    'results.detail.no_snapshot': 'публикации ещё нет',
    'results.detail.pointer_unreadable': 'указатель публикации не читается',
    'quick.title': 'Быстрый тест',
    'quick.volume': 'Объём: {targets} сервисов x {attempts} попыток, не более {requests} запросов, {seconds} с суммарно',
    'quick.skipped': 'Не измеряется: репутация, анонимность, скорость',
    'quick.recheckFull': 'Полная перепроверка',
    'quick.recheckNote': 'Полная перепроверка обновит строку результата и её свежесть.',
    'quick.storedNo': 'Сохранённая строка этим тестом не меняется',
    'connect.title': 'Путь подключения',
    'connect.pool': '1. Пул',
    'connect.client': '2. Приложение или браузер',
    'connect.fields': '3. Поля',
    'connect.route': '4. Контроль маршрута',
    'connect.disconnect': '5. Отключение',
    'connect.generation': 'Снимок',
    'connect.routeText': 'Каждое новое TCP-соединение ротируется на следующий рабочий прокси. UDP не поддерживается.',
    'connect.disconnectText': 'Уберите настройки прокси в приложении или остановите ротирующий прокси здесь.',
    'connect.stopGateway': 'Остановить ротирующий прокси',
    'connect.gatewayStopped': 'Ротирующий прокси остановлен',
    'connect.gatewayStarted': 'Ротирующий прокси запущен.',
    'connect.startGateway': 'Запустить ротирующий прокси',
    'connect.lanOptIn': 'Режим LAN выключен: ротирующий прокси слушает только этот компьютер.',
    'connect.probeNote': 'Лента и быстрый тест — это пробы Workbench, а не трафик вашего клиента.',
    'connect.clientLine': 'Укажите {address} как HTTP или SOCKS5 прокси в приложении, браузере или скрипте.',
    'connect.gatewayOff': 'Ротирующий прокси выключен, адреса для подключения пока нет.',
    'connect.fieldHost': 'Адрес:',
    'connect.fieldPort': 'Порт:',
    'connect.fieldProtocol': 'Протокол:',
    'connect.protocols': 'HTTP и SOCKS5, только TCP',
    'connect.udpNo': 'UDP не поддерживается',
    'toast.scopeChanged': 'Область изменилась, действие не выполнено',
    'monitor.gaugeTitle': 'ОБЩИЙ ПРОГРЕСС',
    'monitor.proxiesFound': 'Подходящих прокси',
    'filter.all': 'Все',
    'filter.blocked': 'Отказ 403, 429 или проверка',
    'filter.transport_error': 'Ошибка соединения',
    'filter.proxy_auth': 'Авторизация прокси',
    'filter.rate_limit': 'Лимит запросов (429)',
    'filter.http_5xx': 'HTTP 5xx',
    'filter.hash_mismatch': 'Не совпал SHA-256',
    'filter.publishedAttempts': 'Здесь только адреса из опубликованной выборки. Достаточно одной неудачной попытки по этому фильтру, даже если итоговая проверка прошла.',
    'filter.localAttempts': 'В сохранённых результатах достаточно одной неудачной попытки по этому фильтру, даже если итоговая проверка прошла.',
    'filter.fast': '⚡ Быстрые (<300мс)',
    'filter.socks5': '🔒 SOCKS5',
    'filter.http': '🌐 HTTP/S',
    'filter.elite': '🛡️ Elite',
    'filter.clean': '🧹 Проверенно чистый IP',
    'filter.withSpeed': '🚀 Со скоростью',
    'results.test': 'Тест',
    'results.testing': 'Проверка…',
    'results.testOk': 'Работает ({ms} мс)',
    'results.testFail': 'Ошибка: {error}',
    'results.select': 'Выбрать',
    'results.selectAll': 'Выбрать все прокси на странице',
    'results.selectProxy': 'Выбрать прокси {proxy}',
    'results.selectedRegion': 'Действия с выбранными прокси',
    'results.selectedCount': 'Выбрано: {count}',
    'results.copySelected': 'Скопировать',
    'results.exportSelected': 'Скачать',
    'results.banSelected': 'В бан-лист',
    'results.clearSelection': 'Снять',
    'results.copyIpPort': 'IP:Port',
    'results.copyUrl': 'URL с протоколом',
    'results.copyCurl': 'Команда cURL',
    'results.copyPython': 'Код Python',
    'results.copyJson': 'JSON объект',
    'recovery.rejected': 'Отклонены',
    'recovery.other': 'Другие правила',
    'recovery.openRejected': 'Разобрать отклонения ({count})',
    'recovery.whyRejected': 'Сохранённые замеры не прошли действующие правила. Первая причина для каждой строки — {reasons}.',
    'marksFile.title': 'Резервная копия пометок',
    'marksFile.warning': 'Резервная копия базы не включает пометки. В файле JSON адреса и теги хранятся открытым текстом. Не публикуйте его.',
    'marksFile.withNotes': 'Добавить в файл текст заметок',
    'marksFile.export': 'Сохранить пометки в JSON',
    'marksFile.open': 'Восстановить пометки',
    'marksFile.saving': 'Готовим файл…',
    'marksFile.saved': 'Файл передан на скачивание. Адресов в копии — {n}.',
    'marksFile.empty': 'Для выбранных полей нет пометок.',
    'marksFile.preview': 'Проверка пометок перед восстановлением',
    'marksFile.merge': 'Избранное и теги дополнят ваши списки. Адреса не удаляются, проверка не запускается.',
    'marksFile.fields': 'Что восстановить',
    'marksFile.tags': 'Теги',
    'marksFile.notes': 'Заметки в файле · {n}',
    'marksFile.replace': 'Заменить отличающиеся местные заметки версиями из файла',
    'marksFile.apply': 'Импортировать пометки',
    'marksFile.confirmReplace': 'Импортировать и заменить заметки ({n})',
    'marksFile.select': 'Выберите хотя бы одно поле.',
    'marksFile.invalid': 'Выберите корректный файл пометок Proxy Workbench.',
    'marksFile.wrongPicker': 'Для этого файла выберите «Восстановить пометки».',
    'marksFile.large': 'Файл пометок должен быть меньше 32 МиБ.',
    'marksFile.unchanged': 'При этих настройках изменений нет.',
    'marksFile.change': 'Изменятся записи для {n} адресов. Пока ничего не сохранено.',
    'marksFile.importing': 'Импортируем пометки…',
    'marksFile.done': 'Обновлено адресов — {n}. Отменить импорт можно в разделе «Результаты → Последние действия».',
    'marksFile.stale': 'Пометки или параметры изменились. Проверьте изменения заново.',
    'marksFile.total': 'Адресов в файле',
    'marksFile.added': 'Новые записи',
    'marksFile.updated': 'Обновятся существующие записи',
    'marksFile.unchangedCount': 'Без изменений',
    'marksFile.favorites_added': 'Добавится в избранное',
    'marksFile.tags_added': 'Добавится тегов',
    'marksFile.notes_added': 'Добавится заметок',
    'marksFile.notes_kept': 'Местные заметки, которые сохранятся при конфликте',
    'marksFile.notes_replaced': 'Будут заменены местные заметки',
    'activity.title': 'Журнал действий',
    'activity.open': 'Весь журнал',
    'activity.latest': 'Отменить последнее…',
    'activity.hint': 'Сохраняются последние 50 действий. Ищите по названию, местной дате или количеству.',
    'activity.search': 'Поиск по журналу',
    'activity.category': 'Действие',
    'activity.state': 'Статус',
    'activity.period': 'Период',
    'activity.any': 'Все',
    'activity.anyTime': 'За всё время',
    'activity.day': 'За сутки',
    'activity.week': 'За 7 дней',
    'activity.month': 'За 30 дней',
    'activity.edit': 'Правки в карточке',
    'activity.import': 'Импорт пометок',
    'activity.exclusion': 'Исключения',
    'activity.job': 'Задания',
    'activity.other': 'Другое действие',
    'activity.review': 'Можно проверить отмену',
    'activity.undone': 'Уже отменено',
    'activity.record': 'Без отмены',
    'activity.newest': 'Сначала новые',
    'activity.oldest': 'Сначала старые',
    'activity.preview': 'Проверить отмену',
    'activity.previewTitle': 'Что изменится при отмене',
    'activity.back': 'К журналу',
    'activity.confirm': 'Подтвердить отмену',
    'activity.loading': 'Проверяем…',
    'activity.saving': 'Отменяем действие…',
    'activity.empty': 'Записей пока нет.',
    'activity.filtered': 'Нет действий с такими условиями.',
    'activity.range': '{start}–{end} из {count} найденных · всего {total}',
    'activity.ready': 'Вы видите последствия отмены. Пока ничего не изменено.',
    'activity.changed': 'Данные изменились после предпросмотра. Проверьте отмену ещё раз.',
    'activity.conflict': 'Отмене мешают более поздние изменения. Проверьте новые действия в журнале. Данные не изменены.',
    'activity.legacy': 'В старой записи недостаточно данных для безопасной отмены.',
    'activity.unavailable': 'Действие недоступно для отмены. Обновите журнал.',
    'activity.failed': 'Не удалось завершить запрос. Обновите и проверьте журнал.',
    'activity.addresses': 'Затронуто адресов',
    'activity.favorites_added': 'Вернутся в избранное',
    'activity.favorites_removed': 'Будут убраны из избранного',
    'activity.tags_added': 'Восстановится тегов',
    'activity.tags_removed': 'Будет снято тегов',
    'activity.notes_restored': 'Восстановится заметок',
    'activity.notes_cleared': 'Будет очищено заметок',
    'activity.exclusions_added': 'Восстановится исключений',
    'activity.exclusions_removed': 'Будет снято исключений',
    'activity.denylist_removed': 'Будет удалено правил из локального списка запретов',
    'edit.title': 'Мои пометки',
    'edit.add': 'Добавить тег',
    'edit.remove': 'Убрать тег «{tag}»',
    'edit.tags': 'Теги · {count}',
    'edit.save': 'Сохранить пометки',
    'edit.discard': 'Сбросить черновик',
    'edit.draft': 'Черновик',
    'edit.saving': 'Сохраняем…',
    'edit.saved': 'Сохранено. Отменить можно в «Последних действиях».',
    'edit.unsaved': 'Черновик хранится в этой вкладке до перезагрузки страницы.',
    'edit.restored': 'Черновик восстановлен в этой вкладке.',
    'edit.conflict': 'Сохранённая версия изменилась. Ниже показаны актуальные пометки.',
    'edit.keep': 'Оставить мои правки',
    'edit.use': 'Загрузить сохранённое',
    'edit.review': 'Ваш черновик остался выше. Сравните обе версии перед сохранением.',
    'edit.reviewSave': 'Проверьте объединённый черновик и сохраните его.',
    'edit.missing': 'Адрес больше недоступен для правки. Черновик остался в этой вкладке.',
    'edit.failed': 'Не удалось сохранить. Черновик остался в карточке. Повторите попытку.',
    'edit.notFavorite': 'Вне избранного',
    'edit.noNote': 'Нет заметки',
    'edit.readonly': 'Только просмотр. Для правки нужен опубликованный результат и доступный файл пометок.',
    'edit.open': 'Изменить пометки для {proxy}',
    'personal.title': 'Избранное, теги и заметки',
    'personal.mark': 'Мои пометки',
    'personal.all': 'Любые пометки',
    'personal.favorite': 'Избранное',
    'personal.tagged': 'С тегами',
    'personal.noted': 'С заметками',
    'personal.unmarked': 'Без пометок',
    'personal.tag': 'Точный тег',
    'personal.note': 'Текст в заметках',
    'personal.active': 'Поиск включён',
    'personal.clear': 'Сбросить фильтры пометок',
    'personal.private': 'Перед сохранением представления очистите поиск по заметкам.',
    'personal.hint': 'Условия действуют вместе на всех страницах. Поиск по заметкам сохраняется только в этой вкладке.',
    'personal.byTag': 'Отобрать по тегу «{tag}»',
    'freshFile.format': 'Файл свежих результатов',
    'freshFile.save': 'Скачать свежие ({count})',
    'freshFile.saving': 'Готовим файл…',
    'freshFile.archive': 'Обычные файлы содержат снимок целиком. Потеряли актуальность {count} из {total} замеров. Для выгрузки с фильтрами выберите «Скачать свежие» на вкладке «Свежие».',
    'freshFile.scope': 'Все страницы с текущими фильтрами и сортировкой, независимо от выделения и поля «Топ». Входят только замеры, актуальные одновременно в таблице и опубликованном снимке. Исходные файлы сохраняются.',
    'freshFile.none': 'Нет подходящих замеров, актуальных одновременно в таблице и снимке.',
    'freshFile.limit': 'Для этого файла доступно до {limit} строк. Сузьте выборку с помощью фильтров.',
    'freshFile.changed': 'Замеры или фильтры изменились. Проверьте обновлённую таблицу и повторите скачивание.',
    'freshFile.failed': 'Не удалось подготовить файл. Обновите таблицу и проверьте фильтры.',
    'freshFile.saved': 'Началось скачивание. Строк в файле — {count}.',
    'recovery.active': 'Активные фильтры',
    'recovery.search': 'Поиск',
    'recovery.protocol': 'Протокол',
    'recovery.quick': 'Быстрый фильтр',
    'recovery.hosting': 'Хостинг',
    'recovery.latency': '≤ {value} мс',
    'recovery.remove': '{name} · {value} ×',
    'recovery.threshold': 'Успех {value} → хотя бы один',
    'recovery.reset': 'Сбросить фильтры, сохранив порог успеха',
    'recovery.undo': 'Отменить изменение фильтров',
    'recovery.noData': 'Пока нет сохранённого профиля. Настроить проверку можно на вкладке «Проверка».',
    'recovery.emptyCollection': 'В текущем снимке нет доступных результатов для этой коллекции. Посмотрите её адреса на вкладке «Источники».',
    'recovery.emptyScope': 'В выбранной области нет доступных результатов ещё до применения фильтров.',
    'recovery.filters': 'Фильтры скрыли все строки ({count}). Снимите одно из условий выше.',
    'recovery.view': 'Подходящие строки есть в других статусах.',
    'recovery.reasons': 'Первое ограничение для каждой строки — {reasons}. Могут действовать и другие условия.',
    'recovery.status': 'После фильтрации — {statuses}.',
    'recovery.showAll': 'Показать все статусы ({count})',
    'regions.details': 'Все страны и статусы',
    'regions.count': 'Адреса',
    'regions.share': 'Доля',
    'regions.order': 'Сортировать страны по',
    'regions.clear': 'Сбросить фильтр страны',
    'regions.save': 'Скачать сводку в CSV',
    'regions.scope': 'По текущим фильтрам на всех страницах найдено адресов — {total}. Выберите страну, чтобы отфильтровать таблицу. В CSV попадут только коды стран и счётчики.',
    'regions.unlocated': 'Страна неизвестна',
    'regions.other': 'Другие страны',
    'regions.show': 'Показать только {country}',
    'results.geoBarTitle': 'Распределение по странам',
    'gateway.heading': 'Локальный ротирующий шлюз',
    'gateway.lead': 'Локальная точка, которая распределяет TCP-соединения по пулу проверенных прокси. Для телефона включите защищённый режим LAN.',
    'gateway.protocols': 'HTTP и SOCKS5 TCP',
    'gateway.tabTelegram': 'Telegram',
    'gateway.tabCurl': 'cURL',
    'gateway.tabPython': 'Python',
    'gateway.tabBrowser': 'Браузеры',
    'gateway.openTelegram': 'Открыть в Telegram Desktop',
    'gateway.qrHint': 'В защищённом режиме LAN отсканируйте QR, чтобы добавить SOCKS5-шлюз в Telegram:',
    'gateway.copyCode': 'Скопировать код',
    'gateway.copy': 'Скопировать адрес',
    'mobile.heading': 'Мобильные профили и клиенты',
    'mobile.lead': 'Конфигурации клиентов закрыты при пустом или просроченном пуле: трафик блокируется, а не уходитDIRECT. Локальный шлюз поддерживает TCP, но не UDP-звонки.',
    'mobile.singboxTitle': 'sing-box (iOS и Android)',
    'mobile.singboxDesc': 'Конфигурация с автоматической группой прокси; перед TUN проверьте версию клиента и правила маршрутизации.',
    'mobile.clashTitle': 'Clash / Mihomo',
    'mobile.clashDesc': 'Группа URLTest с выбором fastest latency и безопасным отказом вместо скрытого DIRECT.',
    'mobile.telegramTitle': 'Telegram на смартфоне',
    'mobile.telegramDesc': 'Используйте QR защищённого LAN-режима для TCP SOCKS5. Звонки и другой UDP-трафик шлюз не обеспечивает.',
    'mobile.copyConfig': 'Скопировать конфиг',
    'mobile.downloadConfig': 'Скачать файл',
    'mobile.qrCode': 'QR-код для телефона',
    'mobile.guideTitle': 'Инструкция по настройке',
    'mobile.guideIos': '1. Установите поддерживаемый клиент. 2. Импортируйте безопасный конфиг или QR защищённого LAN. 3. Проверьте правила и включите TUN.',
    'mobile.guideAndroid': '1. Установите поддерживаемый клиент. 2. Добавьте конфиг или QR защищённого LAN. 3. Подключитесь; для UDP нужен другой туннель.',
    'tb.order': 'Порядок:',
    'tb.proto': 'Протокол:',
    'tb.anon': 'Анонимность:',
    'tb.min': 'Успех:',
    'tb.latency': 'Макс. пинг:',
    'tb.top': 'Топ:',
    'tb.hosting': 'Хостинг:',
    'tb.copyPage': 'Скопировать страницу',
    'gateway.poolSize': 'Прокси в пуле',
    'gateway.activeConns': 'Активных сессий',
    'gateway.lanModeTitle': 'Режим LAN не активен',
    'gateway.mobileUnavailableShort': 'Запустите GUI с --gateway-host 0.0.0.0 для QR',
    'mobile.guideLead': 'Пошаговая инструкция для популярных мобильных клиентов',
    'mobile.ios1': 'Установите sing-box или Shadowrocket из App Store',
    'mobile.ios2': 'Импортируйте скачанный конфиг или отсканируйте LAN QR-код',
    'mobile.ios3': 'Проверьте правила маршрутизации и включите режим TUN',
    'mobile.android1': 'Установите sing-box или Hiddify из Google Play',
    'mobile.android2': 'Добавьте профиль через файл конфига или LAN QR-код',
    'mobile.android3': 'Нажмите «Подключить» для маршрутизации трафика',
    'toast.banned': 'Добавлено {count} прокси в локальный черный список.',
    'toast.tested': 'Проверка прокси завершена.',
    'region.top': '⭐ Топ-5',
    'region.eu': '🇪🇺 Европа',
    'region.na': '🇺🇸 Сев. Америка',
    'region.asia': '🌏 Азия',
    'header.localBadge': 'ЛОКАЛЬНЫЙ РЕЖИМ',
    'log.terminalTitle': 'Терминал — Лог выполнения',
    'help.pipelineBadge': 'ПРОЦЕСС',
    'region.cis': '🌐 СНГ',

    // --- импорт с предпросмотром, пулы, расписания, ключи, хранение ---
    'nav.pools': 'Пулы и расписания',
    'nav.keys': 'Ключи API',
    'common.cancel': 'Отмена',
    'common.close': 'Закрыть',
    'fix.delta': 'Отклонено строк {before} → {after}',
    'fix.undo': 'Отменить последнее исправление',
    'fix.reset': 'Вернуться к исходному списку',
    'fix.group': 'Строки для проверки',
    'fix.duplicates': 'Дубликаты',
    'fix.hint': 'Укажите один полный адрес без логина и пароля. Исправление действует в этом предпросмотре. Исходный файл останется без изменений.',
    'fix.recheck': 'Проверить исправление',
    'fix.corrected': 'Исправлено строк — {count}',
    'fix.json': 'Объекты JSON нумеруются по порядку, для массивов строк указаны номера строк текста. Исходный текст скрыт.',
    'fix.lines': 'Указаны номера первых строк записей в исходном списке. Исходный текст скрыт.',
    'fix.any': 'Все причины',
    'fix.range': '{start}–{end} из {count}',
    'fix.none': 'Нет подходящих записей.',
    'fix.edit': 'Исправить №{line}',
    'fix.first': 'Запись №{line}',
    'fix.correction': 'Исправление',
    'fix.original': 'Первое вхождение',
    'fix.prompt': 'Новый адрес для записи №{line}',
    'fix.expired': 'Предпросмотр устарел. Повторите предпросмотр списка.',
    'fix.failed': 'Не удалось прочитать строки. Повторите предпросмотр.',
    'fix.required': 'Введите новый адрес.',
    'fix.removal': 'Из коллекции «{list}» будет удалено адресов — {count}. Подтвердить замену?',
    'fix.skipped': 'Пропущенные записи · первые {shown} из {total}',
    'fix.size': 'Размер файла для импорта ограничен 20 МиБ.',
    'fix.emptyReplace': 'Такая замена очистила бы коллекцию. Сначала исправьте список.',
    'restoreList.title': 'Восстановить удалённые адреса',
    'restoreList.help': 'Можно скопировать адреса, которые остались в локальной базе. Исходный список и настройки проверок не изменятся.',
    'restoreList.scope': 'Скопировать в личную коллекцию',
    'restoreList.onlyMissing': 'Отсутствующие в исходном списке',
    'restoreList.all': 'Все доступные из удалённых',
    'restoreList.defaultName': 'Восстановлено · {id}',
    'restoreList.removed': 'Удалено при этом импорте',
    'restoreList.returned': 'Уже вернулись в исходный список',
    'restoreList.unavailable': 'Нет в локальной базе',
    'restoreList.missing': 'Доступны и отсутствуют в списке',
    'restoreList.selected': 'Для новой коллекции',
    'restoreList.view': 'Открыть новую коллекцию',
    'restoreList.create': 'Создать личную коллекцию',
    'restoreList.review': 'Откройте предпросмотр, чтобы проверить состав новой коллекции.',
    'restoreList.already': 'Все доступные адреса уже есть в исходном списке. Чтобы создать копию, выберите все доступные из удалённых.',
    'restoreList.unavailableAll': 'В локальной базе не осталось ни одного из удалённых адресов.',
    'restoreList.nameConflict': 'Это название уже занято. Введите другое и повторите предпросмотр.',
    'restoreList.changed': 'Данные изменились. Проверьте состав коллекции ещё раз.',
    'restoreList.failed': 'Не удалось подготовить восстановление. Проверьте название и обновите отчёт.',
    'restoreList.uncertain': 'Создание не подтверждено. Перед повтором обновите список коллекций.',
    'restoreList.ready': 'Будет скопировано в «{name}» — {count}',
    'restoreList.saving': 'Создаём коллекцию…',
    'restoreList.done': 'Создана коллекция «{name}». Адресов — {count}.',
    'imports.search': 'Название списка или ID пакета',
    'imports.committed': 'Применён',
    'imports.failed': 'Ошибка',
    'imports.cancelled': 'Отменён',
    'imports.open': 'Открыть отчёт',
    'imports.report': 'Отчёт об импорте',
    'imports.back': 'К истории',
    'imports.merge': 'Объединение',
    'imports.replace': 'Замена',
    'imports.rolledBack': 'Список остался прежним. При предпросмотре отклонено строк — {count}.',
    'imports.incomplete': 'Сохранено номеров строк — {count} из {total}.',
    'imports.download': 'Скачать CSV · строк {count}',
    'imports.historyError': 'Не удалось загрузить историю. Нажмите «Обновить».',
    'imports.reportError': 'Не удалось прочитать отчёт. Обновите его или вернитесь к истории.',
    'imports.csvError': 'Не удалось скачать CSV. Попробуйте ещё раз.',
    'imp.title': 'Импорт списка из файла, с предпросмотром',
    'imp.lead': 'TXT, URI, CSV и JSON. Предпросмотр только читает файл и ничего не пишет: он показывает, сколько строк пригодно, сколько дубликатов и номера отклонённых строк. Список меняется только после подтверждения.',
    'imp.file': '↑ Выберите файл для импорта',
    'imp.fileHint': 'или вставьте текст ниже (.txt, .list, .csv, .json)',
    'imp.collection': 'В какой список',
    'imp.format': 'Формат',
    'imp.formatAuto': 'Определить автоматически',
    'imp.mode': 'Режим',
    'imp.modeMerge': 'Дополнить — добавить, сохранив то, что уже есть',
    'imp.modeReplace': 'Заменить — список станет в точности этим файлом',
    'imp.pasteTitle': 'Или вставьте текст',
    'imp.preview': 'Предпросмотр',
    'imp.apply': 'Применить к списку',
    'imp.mapping': 'Какая колонка что значит',
    'imp.mappingHint': 'Заголовок не удалось сопоставить однозначно. Выберите колонки и повторите предпросмотр.',
    'imp.mappingHost': 'Хост',
    'imp.mappingPort': 'Порт',
    'imp.mappingScheme': 'Протокол (необязательно)',
    'imp.mappingCountry': 'Страна (необязательно)',
    'imp.mappingNone': '— нет —',
    'imp.mappingColumn': 'Колонка {name}',
    'imp.history': 'История импортов',
    'imp.historyEmpty': 'Импортов пока нет.',
    'imp.historyTitle': 'Прошлые импорты',
    'imp.historyBatch': 'Пакет',
    'imp.historyState': 'Состояние',
    'imp.historyCollection': 'Список',
    'imp.historyWhen': 'Когда',
    'imp.historyRevision': 'Версия',
    'imp.summary': 'Предпросмотр: пригодно {valid}, дубликатов {duplicates}, отклонено {rejected}, будет удалено {removed}.',
    'imp.summaryReplace': 'Предпросмотр: пригодно {valid}, дубликатов {duplicates}, отклонено {rejected}, будет УДАЛЕНО из списка {removed}.',
    'imp.nothingWritten': 'Пока ничего не записано — список не изменён.',
    'imp.noChanges': 'Применять нечего: импорт ничего не изменит.',
    'imp.needFile': 'Сначала выберите файл или вставьте текст.',
    'imp.needMapping': 'Сначала сопоставьте колонки: хост и порт обязательны.',
    'imp.rows': 'Строки',
    'imp.rejectedLines': 'Отклонённые строки',
    'imp.added': 'Будет добавлено',
    'imp.removed': 'Будет удалено',
    'imp.unchanged': 'Уже в списке',
    'imp.partial': 'В файле {count} отклонённых строк. Применение импортирует только пригодные.',
    'imp.applied': 'Импортировано: добавлено {added}, удалено {removed}, отклонено {rejected}.',
    'imp.replayed': 'Этот импорт уже применён: повторно ничего не добавлено.',
    'imp.reason': 'Причина',
    'imp.digest': 'Отпечаток файла',
    'imp.batch': 'Пакет',
    'imp.duplicateInSource': 'Повтор внутри файла',
    'imp.alreadyMember': 'Уже в этом списке',
    'imp.formatError': 'Строка не читается',
    'imp.credentials': 'В строке есть логин или пароль',
    'imp.hostname': 'Имя, а не адрес',
    'imp.private': 'Не публичный адрес',
    'imp.missingField': 'Не хватает обязательного поля',
    'pool.eyebrow': 'ПОСТОЯННЫЙ ЗАПАС',
    'pool.title': 'Пулы и расписания',
    'pool.lead': 'Именованный пул держит выбранное число рабочих прокси для одного списка и одного профиля проверки. Расписание отвечает, когда работе можно идти и сколько она может потратить.',
    'pool.listTitle': 'Пулы',
    'pool.lead2': 'Пул привязан к одному списку и одному профилю: он никогда не переходит на строки, которых вы не просили. «Держать» — сколько рабочих прокси держать в работе, «резерв» — сколько ждать в фоне.',
    'pool.newName': 'Имя нового пула',
    'pool.collection': 'Список',
    'pool.desired': 'Держать',
    'pool.reserve': 'Резерв',
    'pool.create': 'Создать пул',
    'pool.empty': 'Пулов нет. Создайте выше.',
    'pool.detailTitle': 'Участники и состояние выбранного пула',
    'pool.hold': 'Держать',
    'pool.state': 'Состояние',
    'pool.served': 'В работе',
    'pool.deficit': 'Не хватает потому что',
    'pool.nextAttempt': 'Следующая попытка',
    'pool.start': 'Запустить и наполнить',
    'pool.refill': 'Пополнить сейчас',
    'pool.recheck': 'Перепроверить список',
    'pool.pause': 'Пауза',
    'pool.saveTarget': 'Сохранить цель',
    'pool.targetSaved': 'Цель сохранена.',
    'pool.refilled': 'Пополнено: {served} из {desired} в работе.',
    'pool.rechecked': 'Перепроверка поставлена в очередь: адресов — {count}.',
    'pool.started': 'Запущен.',
    'pool.paused': 'На паузе.',
    'pool.members': 'Участники',
    'pool.noMembers': 'В пуле пока нет участников.',
    'pool.removeMember': 'Убрать из пула',
    'pool.select': 'Выбрать этот пул',
    'pool.needProfile': 'Пулу нужен профиль проверки. Сначала выполните проверку, потом создайте пул.',
    'pool.count': 'из',
    'pool.ready': 'готов для клиентов',
    'sched.title': 'Расписания',
    'sched.lead': 'Расписание определяет, когда можно выполнять задания. Планировщик рассчитывает время ближайшего запуска и ведёт счётчики.',
    'sched.newName': 'Имя нового расписания',
    'sched.interval': 'Каждые N минут',
    'sched.timezone': 'Часовой пояс',
    'sched.pool': 'Пул',
    'sched.create': 'Создать расписание',
    'sched.empty': 'Расписаний нет. Создайте выше.',
    'sched.next': 'Ближайший запуск',
    'sched.reason': 'Почему',
    'sched.runs': 'Запусков',
    'sched.skipped': 'Пропущено',
    'sched.last': 'Последний запуск',
    'sched.enable': 'Включить',
    'sched.disable': 'Выключить',
    'sched.runNow': 'Запустить сейчас',
    'sched.remove': 'Удалить',
    'sched.enabled': 'Включено',
    'sched.disabled': 'Выключено',
    'sched.removed': 'Расписание удалено.',
    'sched.runQueued': 'Запуск запрошен: {id}.',
    'sched.noNext': 'следующего запуска нет',
    'sched.paused': 'на паузе',
    'gwb.title': 'Что отдаёт ротирующий прокси',
    'gwb.lead': 'Привязка фиксирует пул и профиль, которые предлагает ротирующий прокси. Зафиксированное поколение означает «вот этот снимок», поэтому новая публикация не перебросит уже подключённого клиента.',
    'gwb.pool': 'Пул',
    'gwb.profile': 'Профиль проверки',
    'gwb.revision': 'Ревозия профиля',
    'gwb.generation': 'Опубликованное поколение',
    'gwb.apply': 'Применить и перезапустить шлюз',
    'gwb.applied': 'Привязка сохранена{restarted}.',
    'gwb.unbound': 'Весь опубликованный список',
    'gwb.needsRestart': 'Ротирующий прокси не запущен; привязка применится при следующем старте.',
    'keys.eyebrow': 'ДОСТУП',
    'keys.title': 'Ключи API',
    'keys.createTitle': 'Выдать ключ',
    'keys.lead': 'Ключ — это идентичность, которую ваши собственные программы предъявляют на /v1. Секрет показывается один раз, в момент выдачи, и нигде не хранится в читаемом виде.',
    'keys.bootstrapTitle': 'Первый административный ключ',
    'keys.bootstrapLead': 'Это единственное действие, которому не нужен секрет: интерфейс — локальная поверхность под файловой блокировкой. Все ключи после него выдаёт интерфейс от имени администратора.',
    'keys.bootstrap': 'Выпустить первый ключ',
    'keys.bootstrapDone': 'Первый административный ключ {id} выпущен. Секрет ниже — сохраните его сейчас.',
    'keys.name': 'Название',
    'keys.ttl': 'Срок действия, дней (0 = бессрочно)',
    'keys.purpose': 'Зачем он',
    'keys.adminSecret': 'Административный ключ (необязательно)',
    'keys.adminSecretHint': 'Оставьте пустым, чтобы действовать от собственного административного ключа установки. Вставьте ключ, чтобы действовать от него; он остаётся в памяти страницы и никогда не пишется в файл или журнал.',
    'keys.permissions': 'Права',
    'keys.permissionsHint': 'Только то, что программам действительно нужно. Ключ без прав отвечает 403 на всё — это пустая выдача, а не ошибка.',
    'keys.create': 'Выпустить ключ',
    'keys.presetRead': 'Только чтение',
    'keys.presetFull': 'Полный набор',
    'keys.listTitle': 'Ваши ключи',
    'keys.apiUrl': 'Передавайте секрет в заголовке Authorization: Bearer. Ключ в строке запроса виден в каждом журнале по дороге.',
    'keys.apiEndpoint': 'Базовый адрес: {url}/v1',
    'keys.empty': 'Ключей пока нет.',
    'keys.state': 'Состояние',
    'keys.prefix': 'Префикс',
    'keys.created': 'Создан',
    'keys.expires': 'Истекает',
    'keys.lastUsed': 'Последнее использование',
    'keys.rights': 'Права',
    'keys.rotate': 'Ротировать',
    'keys.disable': 'Отключить',
    'keys.enable': 'Включить',
    'keys.revoke': 'Отозвать',
    'keys.remove': 'Удалить',
    'keys.stateActive': 'активен',
    'keys.stateDisabled': 'отключён',
    'keys.stateRevoked': 'отозван',
    'keys.stateExpired': 'истёк',
    'keys.never': 'никогда',
    'keys.expiredAgo': 'истёк {when}',
    'keys.usedAgo': '{when}',
    'keys.rotateAsk': 'Ротировать {name}? Старый секрет перестанет работать сразу; новый покажут один раз.',
    'keys.revokeAsk': 'Отозвать {name}? Он сохранит свои метаданные и журнал операций и больше никогда не сработает.',
    'keys.disableAsk': 'Отключить {name}? Позже его можно включить снова.',
    'keys.deleteAsk': 'Удалить {name}? Строка исчезнет, журнал операций сохранит историю.',
    'keys.rotated': 'Новый секрет {name} — показан один раз.',
    'keys.disabled': '{name} отключён.',
    'keys.enabled': '{name} включён.',
    'keys.revoked': '{name} отозван.',
    'keys.deleted': '{name} удалён.',
    'keys.secretTitle': 'Скопируйте секрет сейчас — он больше не показывается',
    'keys.secretWarn': 'В базе лежит односторонняя проверка: программа не сможет показать этот секрет снова, и никто — включая эту страницу — не сможет его восстановить. Если потеряете, выпустите новый ключ, а этот отключите.',
    'keys.copied': 'Секрет скопирован.',
    'keys.auditTitle': 'Последние операции с ключами',
    'keys.auditHint': 'Что делали ключи и каким ключом. Полный секрет сюда не пишется никогда.',
    'keys.auditWhen': 'Когда',
    'keys.auditKey': 'Ключ',
    'keys.auditOperation': 'Операция',
    'keys.auditResult': 'Результат',
    'keys.createdOk': 'Ключ {id} выпущен. Секрет ниже — сохраните его сейчас.',
    'maint.previewTitle': 'Что будет удалено',
    'maint.preview': 'Предпросмотр',
    'maint.apply': 'Удалить',
    'maint.restore': 'Восстановить',
    'maint.move': 'Перенести',
    'maint.name': 'Имя',
    'maint.size': 'Размер',
    'maint.protected': 'Сохраняется, и почему',
    'maint.total': 'Всего к удалению: {size}. Перечисленные ниже файлы не затрагиваются.',
    'maint.cleanupAsked': 'Предпросмотр готов. Пока ничего не удалено.',
    'maint.cleanupDone': 'Удалено объектов: {count}.',
    'maint.cleanupAsk': 'Удалить выбранные объекты ({count} шт., {size})? Локальные результаты восстановить будет нельзя.',
    'maint.canceled': 'Отменено — ничего не удалено.',
    'maint.retentionTitle': 'Хранить только свежие измерения',
    'maint.retentionLead': 'Проверьте, какие измерения и результаты подходят под заданные условия. Очистка также сокращает историю каждого источника по отдельным лимитам.',
    'maint.keepDays': 'Хранить измерения не старше, дней (0 = любой возраст)',
    'maint.keepNewest': 'Оставить N новейших строк (0 = без запаса)',
    'maint.expiredOnly': 'Удалять результаты только после истечения срока действия',
    'maint.vacuum': 'Сжать файл базы после удаления',
    'maint.retentionRows': '{table}: строк — {rows}',
    'maint.retentionChanged': 'Количество строк для удаления изменилось. Повторите предпросмотр.',
    'maint.retentionBlocked': 'Очистка заблокирована. В разделе «{refs}» сохраняются ссылки на строки из раздела «{table}».',
    'maint.table.results': 'Результаты',
    'maint.table.observations': 'Измерения',
    'maint.table.source_generation': 'Снимки источников',
    'maint.table.source_generation_entry': 'Записи в снимках источников',
    'maint.table.source_observation': 'Загрузки источников',
    'maint.retentionTotal': 'К удалению выбрано строк: {rows}.',
    'maint.retentionNothing': 'Эта политика ничего не удаляет.',
    'maint.retentionDone': 'Удалено строк: {rows}. Размер базы изменился с {before} до {after}.',
    'maint.backupsTitle': 'Локальные резервные копии базы',
    'maint.backupCreate': 'Создать резервную копию',
    'maint.backupSource': 'Использовать локальную резервную копию как источник',
    'maint.backupChoose': 'Выберите резервную копию',
    'maint.backupBusy': 'Создаём и проверяем резервную копию…',
    'maint.backupLoading': 'Загружаем локальные резервные копии…',
    'maint.backupDone': 'Проверенная резервная копия сохранена в {path}.',
    'maint.backupEmpty': 'Локальных резервных копий базы пока нет.',
    'maint.backupDirectoryUnavailable': 'Недоступна локальная папка резервных копий.',
    'maint.backupDatabaseMissing': 'Локальная база ещё не создана.',
    'maint.backupVerificationFailed': 'Выбранная резервная копия не прошла проверку.',
    'maint.restorePathsRequired': 'Укажите, откуда восстанавливать и в какую папку.',
    'maint.backupCreateFailed': 'Не удалось создать резервную копию. {error}',
    'maint.backupSelectionChanged': 'Выбранная копия изменилась или недоступна. Выберите резервную копию заново.',
    'maint.restoreTitle': 'Восстановить базу в новую папку',
    'maint.restoreLead': 'Восстановление никогда не перезаписывает папку, в которой вы работаете: оно делает копию в новую пустую папку и оставляет текущие данные ровно на месте. Копирование идёт через собственный API SQLite, поэтому база с журналом упреждающей записи переносится согласованно.',
    'maint.restoreSource': 'Источник: файл .sqlite3 или папка данных',
    'maint.restoreTarget': 'Куда: новая пустая папка',
    'maint.restoreNote': 'Проверенная копия {size} в {target}. Текущая папка данных не тронута.',
    'maint.restoreConflicts': 'Папка назначения не пуста: {names}. Выберите другую.',
    'maint.restoreDone': 'Восстановлено в {target}.',
    'maint.moveTitle': 'Перенести папку данных',
    'maint.moveLead': 'Новая папка — это копия, а резервная копия старой базы пишется сначала. Старая папка этим действием никогда не удаляется — это остаётся отдельным, явным шагом, который делаете вы.',
    'maint.moveTarget': 'Новая папка данных',
    'maint.moveNote': 'Будет скопировано {size} в {target}. Пока ничего не записано.',
    'maint.moveDone': 'Скопировано в {target}. {note}',
    'cat.scopeTitle': 'Ваша область',
    'cat.scopeHint': 'Исключённый адрес уходит из таблицы результатов и из любого экспорта этого интерфейса, но не удаляется: он по-прежнему в базе и в своём списке. Это не локальный запрет — тот запрещает адрес везде и навсегда.',
    'cat.scopeOpen': 'Исключённые адреса…',
    'cat.scopeEmpty': 'Из вашей области ничего не исключено.',
    'cat.scopeCount': 'Исключено: {count}',
    'cat.scopeListTitle': 'Исключённые адреса',
    'cat.scopeClearAll': 'Вернуть все',
    'cat.scopeClearSource': 'Вернуть адреса этого источника',
    'cat.scopeIncludeShared': 'Исключить и те адреса, которые прислали и другие источники',
    'cat.scopeSharedNote': 'По умолчанию исключаются только те адреса, которые прислал один этот источник; общий адрес требует явного выбора выше.',
    'cat.scopeExcluded': 'Исключено адресов: {count} (из них {unique} — только от этого источника).',
    'cat.scopeDone': 'Вернуто в область адресов: {count}.',
    'cat.scopeNoSource': 'Этот источник ещё ничего не прислал; исключать нечего.',
    'cat.scopeSource': 'Источник',
    'cat.scopeWhen': 'С какого момента',
    'cat.scopeProxy': 'Адрес',
    'cat.scopeShared': 'общий',
    'pool.minimum': 'Минимум',
    'imp.proxy': 'Адрес',
    'error.fileTooLarge': 'Файл больше 32 МБ.',
    'gateway.restarted': 'Ротирующий прокси перезапущен с новой привязкой.',
    // Pools, schedules, jobs: what is in service and what is not.
    'pool.unit.endpoint': 'адресов',
    'pool.unit.exit': 'выходов',
    'pool.unit.ip': 'IP-адресов',
    'pool.phase.active': 'в обслуживании',
    'pool.phase.reserve': 'в резерве',
    'pool.phase.probation': 'на испытательном',
    'pool.phase.cooldown': 'отдыхает',
    'pool.phase.prefiltered': 'отсеян заранее',
    'pool.phase.blocked': 'заблокирован',
    'pool.reasonAction': 'Пополните пул или снизьте цель, если это ожидаемо.',
    'pool.noDeficit': 'Пул на цели: не хватает ничего.',
    'pool.onTarget': 'Цель достигнута: {served} в обслуживании из {desired}.',
    'sched.resume': 'Продолжить',
    'sched.pause': 'Пауза',
    'sched.runBlocked': 'Расписание на паузе или выключено — ручной запуск не выполняется.',
    'sched.overdue': 'пропущено',
    'sched.pauseReason': 'пауза потому что',
    'sched.lostOnRestart': 'Эта база не умеет хранить {names}: после перезапуска они вернутся к значениям по умолчанию. Всё остальное сохраняется.',
    'sched.keepsRuntime': 'Пауза и дневной бюджет переживают перезапуск приложения.',
    'sched.pausedNow': 'Пауза включена. Она сохранится после перезапуска.',
    'sched.resumedNow': 'Пауза снята.',
    'cat.support.supported': 'поддерживается',
    'cat.support.needs-auth': 'нужен аккаунт',
    'cat.support.needs-adapter': 'нет чтения формата',
    'cat.support.unsupported': 'не список прокси',
    'cat.support.experimental': 'экспериментальный',
    'cat.supportHint': 'Что это приложение умеет с этой записью. Собираются только записи со статусом «поддерживается».',
    'cat.filterSupport': 'Поддержка',
    'cat.partial': 'частично',
    'cat.last304': 'Last-Modified/ETag ответил 304: сохранённое тело оставлено как есть',
    'cat.lastGood': 'последнее годное',
    'cat.lastGoodHint': 'Поколение, которым ещё можно пользоваться, и сколько адресов в нём.',
    'cat.backoff': 'повтор после',
    'gwb.rows': 'слушатель отдаёт сейчас {count} строк',
    'gwb.empty': 'выбранный пуст, клиенты не получат ничего, пока он не наполнен',
    'gwb.emptyNote': 'Применено без перезапуска. Выбранный пул сейчас ничего не отдаёт — слушатель в порядке, пул пуст.',
    'gwb.appliedNote': 'Применено без перезапуска. Слушатель отдаёт сейчас {rows} строк.',
    'connect.lanOn': 'LAN включён: слушает на {host}, публикуется как {published}',
    'connect.lanNoToken': 'LAN включён ({host}), но пароля нет, поэтому подключение с телефона не предлагается',
    'jobs.title': 'Задания и их прогресс',
    'jobs.lead': 'Задание — это постоянная запись одного прогона: очередь, состояние и события переживают перезапуск. Счётчики ниже читаются из этой записи, а не вырезаны из текста журнала, а кнопка включена только из того состояния, из которого действие разрешено.',
    'jobs.empty': 'Заданий пока нет. Их создаёт проверка или перепроверка пула.',
    'jobs.detail': 'Прогресс',
    'jobs.detailTitle': 'Прогресс и события выбранного задания',
    'jobs.progressLabel': 'Завершено элементов',
    'jobs.noSelection': 'Выберите задание, чтобы увидеть его прогресс и события.',
    'jobs.eventFilter': 'События',
    'jobs.allEvents': 'Все события',
    'jobs.transitions': 'Смена состояния задания',
    'jobs.verdicts': 'Итоги по элементам',
    'jobs.issues': 'Проблемы и остановки',
    'jobs.firstEvents': 'К началу',
    'jobs.latestEvents': 'К последним',
    'jobs.noMatchingEvents': 'Нет событий по этому фильтру.',
    'jobs.noEvents': 'Событий пока нет.',
    'jobs.action.pause': 'Пауза',
    'jobs.cliResume': 'Для продолжения повторите исходную команду run в терминале.',
    'jobs.action.resume': 'Продолжить',
    'jobs.action.cancel': 'Отменить',
    'jobs.action.retry': 'Повторить',
    'jobs.actionBlocked': 'Недоступно, пока задание в состоянии {state}.',
    'jobs.confirmCancel': 'Отменить задание {id}? Уже измеренное сохранится.',
    'jobs.reviewPaused': 'Посмотреть задания на паузе ({count})',
    'jobs.pausedOnly': 'Только на паузе',
    'jobs.newer': 'Новее',
    'jobs.older': 'Старее',
    'jobs.noPaused': 'Заданий на паузе нет.',
    'jobs.crashed': 'Прервано',
    'jobs.resumeProgress': 'Завершено {finished} из {total}. Осталось {left}.',
    'jobs.confirmResume': 'Продолжить задание {id}? {counts} Оно вернётся в очередь и может начать отправлять сетевые запросы.',
    'jobs.changed': 'Задание изменилось. Сверьте обновлённые счётчики перед продолжением.',
    'jobs.readFailed': 'Не удалось прочитать задания. Обновите список.',
    'jobs.recovered': 'Восстановлено и оставлено на паузе заданий — {jobs}. Сохранено измерений — {kept}.',
    'jobs.recover': 'Найти прерванные задания',
    'jobs.state': 'Состояние',
    'jobs.total': 'В очереди',
    'jobs.finished': 'Завершено',
    'jobs.unfinished': 'Осталось',
    'jobs.elapsed': 'Прошло',
    'jobs.remaining': 'Осталось примерно',
    'jobs.slept': 'Сон',
    'jobs.lastSeq': 'Последнее событие',
    'jobs.done.pause': 'Задание {id} на паузе: {state}',
    'jobs.done.resume': 'Задание {id} продолжено: {state}',
    'jobs.done.cancel': 'Задание {id} отменено: {state}',
    'jobs.done.retry': 'Задание {id} снова в очереди: {state}',
    'diag.title': 'Почему результатов нет',
    'diag.lead': 'Для каждого адреса берётся последний замер одного профиля, включая адреса, которые не попали в экспорт. Фильтры таблицы не применяются.',
    'diag.inspect': 'Диагностика профиля',
    'diag.published': 'Профиль текущей публикации.',
    'diag.local': 'Локальный профиль без публикации.',
    'diag.ambiguous': 'Не удалось однозначно выбрать профиль. Данные разных профилей хранятся отдельно.',
    'diag.broken': 'Публикация не читается. Замеры из других профилей исключены.',
    'diag.sample': 'Разобрано адресов — {count} из {total}.',
    'diag.checked': 'Проверено при публикации — {count}',
    'diag.passed': 'Прошли — {count}',
    'diag.exported': 'В экспорте — {count}.',
    'diag.truncated': 'В разбор вошли только последние {count} адресов.',
    'diag.skipped': 'Пропущено повреждённых замеров — {count}.',
    'diag.readFailed': 'Не удалось прочитать данные диагностики. Нажмите «Обновить».',
    'diag.noRows': 'Нет доступных замеров этого профиля.',
    'diag.loading': 'Читаем последний прогон…',
    'diag.lossesTitle': 'Где теряются адреса, с действием по каждой причине',
    'diag.healthTitle': 'Состояние этой установки',
    'diag.ok': 'в порядке',
    'diag.failing': 'проблема',
    'diag.noRun': 'Ещё ничего не измерено, поэтому воронки нет. Сначала запустите проверку.',
    'diag.noLosses': 'Ничего не потеряно: каждый адрес, вошедший в проверку, дошёл до конца.',
    'diag.entered': 'вошло',
    'diag.lostAt': 'потеряно здесь',
    'diag.kept': 'осталось',
    'diag.keptOf': 'Осталось {kept} из {entered}',
    'diag.codeHint': 'Код постоянен; страница показывает предложение.',
    'diag.stage.source': 'Источники',
    'diag.stage.download': 'Загрузка',
    'diag.stage.parser': 'Разбор формата',
    'diag.stage.scope': 'Ваша область',
    'diag.stage.freshness': 'Свежесть доказательства',
    'diag.stage.reputation': 'Репутация',
    'diag.stage.target': 'Ответ сервиса',
    'diag.stage.measurement': 'Измерено',
    'diag.stage.budget': 'Бюджет',
    'diag.stage.export': 'Экспорт',
    'diag.stage.device_network': 'Ваша сеть',
    'diag.stage.dns': 'Разрешение имени',
    'diag.stage.tcp': 'Соединение',
    'diag.stage.handshake': 'Рукопожатие',
    'diag.stage.tls': 'TLS',
    'diag.stage.assertion': 'Ответ подошёл',
    'diag.stage.auth': 'Аутентификация у апстрима',
    'diag.stage.rate_limit': 'Ограничение частоты',
    'diag.stage.environment': 'Окружение',
    'diag.bundleTitle': 'Диагностический пакет для отчёта об ошибке',
    'diag.bundleLead': 'Пакет содержит версии, область проверки, состояние задания, счётчики воронки и выборку строк. Пароли, токены и заголовки авторизации заменяются на «***», а готовый текст проверяется на живые секреты этого процесса до записи на диск. В предпросмотре можно удалить любые строки перед сохранением; файл пишется в папку данных и никуда не отправляется.',
    'diag.bundleName': 'Имя файла',
    'diag.bundlePreview': 'Предпросмотр',
    'diag.bundleSave': 'Сохранить',
    'diag.bundleEdit': 'Разрешить мне убрать строки перед сохранением',
    'diag.bundleReady': 'Готово: строк в выборке {sample} из {total}, заменено секретов {redactions}, проверено живых секретов {canary}.',
    'diag.bundleSaved': 'Сохранено в {path} как {name}.',
    'diag.bundleSavedShort': 'Файл {name} сохранён в папку данных.',
    'diag.bundleText': 'Текст пакета, его можно править',
    'desk.title': 'Фоновый слой',
    'desk.lead': 'Меню-бар, один экземпляр, автозапуск и сон/пробуждение живут в фоновом слое, а не на этой странице. Всё, что он делал, записано в его собственный журнал и показано здесь.',
    'desk.autostart': 'Запуск при входе',
    'desk.autostartApply': 'Применить',
    'desk.autostartNote': 'Что говорит элемент автозапуска и где лежит его файл.',
    'desk.autostartUnavailable': 'Запуск при входе на этой платформе не настроен.',
    'desk.autostartOn': 'Запускать при входе',
    'desk.autostartOff': 'Не запускать',
    'desk.autostartDone': 'Изменено.',
    'desk.journalTitle': 'Журнал фонового слоя',
    'desk.journalEmpty': 'Фоновый слой пока ничего не записал.',
    'desk.state.on': 'фоновый слой работает',
    'desk.state.off': 'фоновый слой недоступен',
    'desk.instance': 'Работающий экземпляр',
    'desk.instanceNone': 'Сейчас работает не фоновый слой, а сам интерфейс.',
    'desk.pid': 'процесс',
    'desk.tray': 'Меню-бар',
    'desk.trayOn': 'нарисован (процесс {pid})',
    'desk.trayOff': 'не нарисован',
    'desk.version': 'Версия',
    'desk.versionUnknown': 'неизвестна',
    'desk.data': 'Папка данных',
    'desk.logs': 'Журналы',
    'desk.mode': 'Почему эта папка',
    'desk.folderMismatch': 'Другая папка данных',
    'desk.folderMismatchNote': 'Фоновый слой выбирает папку, отличную от папки этого окна. Его журнал и автозапуск относятся к той.',
    'desk.power': 'Питание',
    'desk.onBattery': 'от батареи',
    'desk.onMains': 'от сети',
    'desk.powerUnknown': 'система ничего не сообщает, поэтому политика питания не применяется',
    'desk.network': 'Адреса сети',
    'desk.networkNone': 'не найдены',
    'workspace.personal.provider': "Провайдер",
    'workspace.personal.note': "Заметка",
    'workspace.personal.paidUntil': "Оплачено до",
    'workspace.personal.trafficLimitMb': "Лимит трафика (МБ)",
    'workspace.personal.thisSessionOnly': "Только на время сеанса",
    'workspace.personal.systemPasswordStore': "Системное хранилище паролей",
    'workspace.personal.encryptedFile': "Зашифрованный файл",
    'workspace.personal.useOnlyTrustedProxiesTheOperator': "Используйте только доверенные прокси. Оператор и наблюдатели в сети могут видеть логин и пароль при подключении по HTTP или SOCKS5 без шифрования.",
    'workspace.personal.addMyProxies': "Добавить свои прокси",
    'workspace.personal.myProxies': "Мои прокси",
    'workspace.personal.close': "Закрыть",
    'workspace.personal.working': "Выполняется…",
    'workspace.personal.actionFailedCheckTheInputAnd': "Не удалось выполнить действие. Проверьте ввод и хранилище паролей, затем откройте панель заново.",
    'workspace.personal.encryptedStorageRequiresThePackagedCryptography': "Для шифрования нужны библиотека cryptography и поддержка сериализации в SQLite.",
    'workspace.personal.unlockedForThisAppUntilLocked': "Открыт для приложения до блокировки или выхода. При импорте выберите «Зашифрованный файл».",
    'workspace.personal.lockFile': "Заблокировать файл",
    'workspace.personal.personalPwvHoldsTheAddressesNotes': "В personal.pwv хранятся адреса, заметки и пароли. Используйте фразу от 12 символов. Восстановить забытую фразу нельзя.",
    'workspace.personal.passphrase': "Парольная фраза",
    'workspace.personal.repeatPassphrase': "Повторите фразу",
    'workspace.personal.unlockFile': "Открыть файл",
    'workspace.personal.createEncryptedFile': "Создать зашифрованный файл",
    'workspace.personal.passphrasesDiffer': "Фразы не совпадают.",
    'workspace.personal.pasteHereTheOriginalLinesStay': "Вставьте сюда список. Исходные строки не отображаются.",
    'workspace.personal.pasteAList': "Вставить список",
    'workspace.personal.orChooseATextFile': "Или выбрать текстовый файл",
    'workspace.personal.valid': "Распознано",
    'workspace.personal.withPassword': "С паролем",
    'workspace.personal.duplicates': "Дубликаты",
    'workspace.personal.rejected': "Отклонено",
    'workspace.personal.invalidLine': "Некорректная строка",
    'workspace.personal.line': "Строка",
    'workspace.personal.reviewLines': "Разбор строк",
    'workspace.personal.chooseStorage': "Выберите режим хранения",
    'workspace.personal.systemPasswordStoreUnavailable': "Системное хранилище недоступно.",
    'workspace.personal.toSaveInAnEncryptedFile': "Для сохранения в зашифрованный файл откройте его до вставки списка.",
    'workspace.personal.importValidLines': "Добавить распознанные строки",
    'workspace.personal.added': "Добавлено",
    'workspace.personal.skipped': "· пропущено",
    'workspace.personal.passwordStorage': "Хранение паролей",
    'workspace.personal.sessionEntriesAndPasswordsAreLost': "После выхода записи и пароли сеанса будут потеряны.",
    'workspace.personal.stopCheck': "Остановить проверку",
    'workspace.personal.total': "Всего",
    'workspace.personal.working2': "Работают",
    'workspace.personal.errors': "Ошибки",
    'workspace.personal.expiringIn3Days': "Истекают в ближайшие 3 дня",
    'workspace.personal.checkingProxies': "Идёт проверка прокси…",
    'workspace.personal.lastCheck': "Последняя проверка",
    'workspace.personal.copied': "Скопировано",
    'workspace.personal.privateGatewayRunningUntilStoppedOr': "Личный шлюз работает до остановки или выхода из приложения. Он доступен всем местным программам.",
    'workspace.personal.stopPrivateGateway': "Остановить личный шлюз",
    'workspace.personal.couldNotApplyChangesTo': "Не удалось изменить записей —",
    'workspace.personal.passwordsChanged': "Паролей изменено",
    'workspace.personal.yourListIsEmpty': "В списке пока нет прокси.",
    'workspace.personal.all': "Все",
    'workspace.personal.address': "Адрес",
    'workspace.personal.exitCountry': "Страна выхода",
    'workspace.personal.status': "Статус",
    'workspace.personal.latency': "Задержка",
    'workspace.personal.checked': "Проверен",
    'workspace.personal.gatewayUsageLimitMb': "Через шлюз / лимит (МБ)",
    'workspace.personal.mine': "Свой",
    'workspace.personal.endpoint': "Адрес",
    'workspace.personal.gateway': "Шлюз",
    'workspace.personal.ms': "мс",
    'workspace.personal.dueSoon': "Скоро истекает",
    'workspace.personal.limitReached': "Лимит достигнут",
    'workspace.personal.exitLookupRequiresAnHttpsEcho': "Для страны выхода нужен HTTPS-сервис, возвращающий IP.",
    'workspace.personal.checkAllNow': "Проверить все сейчас",
    'workspace.personal.checkSelected': "Проверить выбранные",
    'workspace.personal.startPrivateGateway': "Запустить личный шлюз",
    'workspace.personal.allowEveryAppOnThisComputer': "Разрешить всем программам на этом компьютере пользоваться прокси до остановки личного шлюза или выхода из Workbench?",
    'workspace.personal.editDetails': "Изменить данные",
    'workspace.personal.saveChanges': "Сохранить изменения",
    'workspace.personal.replaceAllFourFieldsForEvery': "Заменить все четыре поля у выбранных прокси, включая пустые значения?",
    'workspace.personal.changePassword': "Изменить пароль",
    'workspace.personal.newPasswordForSelectedProxies': "Новый пароль для выбранных прокси",
    'workspace.personal.savePassword': "Сохранить пароль",
    'workspace.personal.delete': "Удалить",
    'workspace.personal.deleteSelectedProxiesAndTheirStored': "Удалить выбранные прокси и их пароли из хранилища?",
    'workspace.personal.export': "Экспорт",
    'workspace.personal.anyoneWithThisFileCanRead': "Любой получатель файла сможет прочитать пароли.",
    'workspace.personal.fileFormat': "Формат файла",
    'workspace.personal.includePasswords': "Включить пароли",
    'workspace.personal.downloadFile': "Скачать файл",
    'workspace.personal.downloadAnyway': "Всё равно скачать?",
    'workspace.personal.skipped2': "Пропущено",
    'workspace.personal.selected': "Выбрано",
    'workspace.personal.checksSkipTheActiveGatewayExpired': "Проверка пропускает активный шлюз, просроченные прокси и ожидающие удаления.",
    'workspace.personal.forChromePlaywrightOrPacSelect': "Для Chrome, Playwright или PAC выберите один проверенный рабочий прокси с паролем.",
    'workspace.personal.siteToCheck': "Сайт для проверки",
    'workspace.personal.useThisHttpsTargetAsAn': "Определять страну выхода локально по IP из ответа этого HTTPS-сервиса",
    'workspace.personal.acceptsASinglePublicAddressOr': "Нужен один публичный IP или поле ip либо origin в JSON. Дополнительных запросов нет. Счётчик учитывает только личный шлюз и не останавливает трафик.",
    'workspace.personal.unchecked': "Не проверен",
    'workspace.personal.working3': "Работает",
    'workspace.personal.checkFailed': "Ошибка проверки",
    'workspace.personal.wrongLoginOrPassword': "Неверный логин или пароль",
    'workspace.personal.loginRequired': "Нужны логин и пароль",
    'workspace.personal.domainNotResolved': "Домен не разрешается",
    'workspace.personal.unavailable': "Недоступен",
    'workspace.personal.blocked': "Заблокирован",
    'workspace.personal.expired': "Срок истёк",
    'workspace.personal.timedOut': "Время ожидания истекло",
    'workspace.personal.targetUnavailable': "Сайт недоступен",
    'workspace.personal.networkDown': "Нет сети",
    'workspace.personal.passwordStoreLocked': "Хранилище паролей заблокировано",
    'workspace.personal.passwordDeletionPending': "Пароль ещё не удалён",
    'workspace.personal.localCountryDatabaseUnavailableExitCountry': "Локальная база стран недоступна. Страна выхода не определена.",
    'workspace.personal.invalidAddress': "Некорректный адрес",
    'workspace.personal.invalidLoginOrPasswordFormat': "Некорректный формат логина или пароля",
    'workspace.personal.unsupportedProtocol': "Неподдерживаемый протокол",
    'workspace.personal.duplicate': "Дубликат",
    'workspace.personal.differentPasswordsForOneLogin': "У одного логина разные пароли",
    'workspace.personal.lineTooLong': "Слишком длинная строка",
    'workspace.personal.previewExpiredPasteTheListOr': "Срок предпросмотра истёк. Вставьте список или выберите файл заново.",
    'workspace.personal.chooseAFileUpTo2': "Выберите файл до 2 МБ.",
    'workspace.personal.importUpTo1000Lines': "Импортируйте до 1000 строк за раз.",
    'workspace.personal.checkTheProviderAndNoteDo': "Проверьте провайдера и заметку. Не вводите адреса и пароли.",
    'workspace.personal.enterAnHttpOrHttpsAddress': "Укажите адрес HTTP или HTTPS без логина, пароля и фрагмента.",
    'workspace.personal.passwordStoreUnavailable': "Хранилище паролей недоступно.",
    'workspace.personal.waitForTheCurrentCheckTo': "Дождитесь окончания текущей проверки.",
    'workspace.personal.checkThisProxyFirst': "Сначала проверьте этот прокси.",
    'workspace.personal.stopThePrivateGatewayFirst': "Сначала остановите личный шлюз.",
    'workspace.personal.disconnectTheProviderBeforeChangingManaged': "Для смены пароля управляемой записи сначала отключите провайдера.",
    'workspace.personal.use12To1024Characters': "Используйте от 12 до 1024 символов.",
    'workspace.personal.wrongPassphraseOrDamagedFile': "Неверная парольная фраза или файл повреждён.",
    'workspace.personal.theFileChangedOnDiskReopen': "Файл изменился на диске. Откройте его заново.",
    'workspace.personal.unableToSaveCheckDiskSpace': "Не удалось сохранить. Проверьте место на диске и откройте файл заново.",
    'workspace.personal.theEncryptedFileExceeds64Mb': "Файл превышает 64 МБ. Откройте его заново, чтобы вернуть предыдущий список.",
    'workspace.personal.editEncryptedEntriesSeparately': "Изменяйте записи из зашифрованного файла отдельно.",
    'workspace.provider.couldNotUpdateWebshareCheckThe': "Не удалось обновить Webshare. Проверьте соединение и хранилище.",
    'workspace.provider.providersWebshare': "Провайдеры · Webshare",
    'workspace.provider.thisSession': "Этот сеанс",
    'workspace.provider.systemPasswordStore': "Системное хранилище",
    'workspace.provider.storage': "Хранение",
    'workspace.provider.syncReplacesOrRemovesProviderManaged': "При синхронизации записи провайдера заменяются или удаляются по его списку. Ручные записи сохраняются.",
    'workspace.provider.new': "Новых",
    'workspace.provider.changed': "· изменено",
    'workspace.provider.unchanged': "· без изменений",
    'workspace.provider.removed': "· удалено",
    'workspace.provider.manualMatchesSkipped': "· совпадений с ручными записями пропущено",
    'workspace.provider.loading': "Загрузка…",
    'workspace.provider.unlockTheEncryptedFileFirst': "Сначала откройте зашифрованный файл.",
    'workspace.provider.someCredentialsStillNeedDeletionUnlock': "Не все секреты удалены. Разблокируйте хранилище и повторите удаление.",
    'workspace.provider.retryCleanup': "Повторить удаление",
    'workspace.provider.systemVaultUnavailableSelectThisSession': "Хранилище недоступно. Выберите «Этот сеанс».",
    'workspace.provider.refreshEveryHourWhileWorkbenchRuns': "Обновлять каждый час, пока Workbench запущен",
    'workspace.provider.managedEntries': "Записей провайдера",
    'workspace.provider.lastSuccessfulSync': "· Последнее обновление",
    'workspace.provider.refreshWebshare': "Обновить Webshare",
    'workspace.provider.disconnectAccount': "Отключить аккаунт",
    'workspace.provider.removeTheApiKeyAndKeep': "Удалить ключ API и оставить текущие прокси как ручные записи?",
    'workspace.provider.webshareApiKey': "Ключ API Webshare",
    'workspace.provider.readTheDirectProxyListFrom': "Получить список прямых прокси с proxy.webshare.io. Ключ сохранится в выбранном хранилище только после подтверждения.",
    'workspace.provider.previewList': "Посмотреть список",
    'workspace.provider.connectAndImport': "Подключить и добавить",
    'workspace.provider.checkYourApiKeyAndPlan': "Проверьте ключ API и права тарифного плана.",
    'workspace.provider.theProviderSentAnIncompleteOr': "Список неполный или формат ответа изменился.",
    'workspace.provider.theListExceedsTheTimeSize': "Превышено время, объём ответа или лимит 1000 записей.",
    'workspace.provider.theProviderRequestedAPauseTry': "Провайдер запросил паузу. Повторите через час.",
    'workspace.provider.noValidEntriesThePreviousList': "Нет действующих записей. Старый список сохранён.",
    'workspace.provider.checkExistingAddressesOrDisconnectThe': "Проверьте совпадения с личными записями или отключите прежний аккаунт.",
    'workspace.provider.unlockThePasswordStore': "Разблокируйте хранилище паролей.",
    'workspace.provider.waitForTheCurrentOperationTo': "Дождитесь окончания текущей операции.",
    'workspace.provider.stopThePrivateGatewayBeforeUpdating': "Перед обновлением активной записи остановите личный шлюз.",
    'workspace.provider.theListChangedOrThePreview': "Список изменился или время вышло. Повторите предпросмотр.",
    'workspace.lan.turnOffLanAccess': "Отключить доступ из сети",
    'workspace.lan.allowAgain': "Разрешить снова",
    'workspace.lan.allowLanAccess': "Доступ из сети",
    'workspace.lan.passwordRequiredOnlyShareTheQr': "Для подключения нужен пароль. Показывайте QR-код только доверенным устройствам.",
    'workspace.lan.theNetworkChangedLanAccessWas': "Сеть сменилась. Доступ закрыт. Разрешить доступ в новой сети?",
    'workspace.lan.moveTheGatewayToAddressDevices': "Переключить шлюз на {address}? Устройства, которым доступен этот адрес, смогут подключиться с новым паролем. Текущие соединения закроются. Разрешайте доступ только в доверенной сети.",
    'workspace.traffic.requests': "Запросы",
    'workspace.traffic.sent': "Отправлено",
    'workspace.traffic.received': "Получено",
    'workspace.traffic.lastHour': "За час",
    'workspace.traffic.last24Hours': "За сутки",
    'workspace.traffic.bytes': "байт",
    'workspace.traffic.totalTraffic': "Всего трафика",
    'workspace.traffic.noEntriesYet': "Записей пока нет.",
    'workspace.traffic.previous': "Назад",
    'workspace.traffic.next': "Далее",
    'workspace.traffic.period': "Период",
    'workspace.traffic.minutes': "· по минутам",
    'workspace.traffic.hours': "· по часам",
    'workspace.traffic.localTime': "Местное время",
    'workspace.traffic.attempts': "Попытки",
    'workspace.traffic.traffic': "Трафик",
    'workspace.traffic.otherProxies': "Остальные прокси",
    'workspace.traffic.sinceStartupEachConnectionAttemptCounts': "С запуска шлюза. Каждая попытка соединения учитывается отдельно. На один запрос может приходиться несколько попыток.",
    'workspace.traffic.highestFirst': "Сначала наибольшие значения",
    'workspace.traffic.proxy': "Прокси",
    'workspace.traffic.tunnel': "Туннель",
    'workspace.traffic.completed': "Завершён",
    'workspace.traffic.stopped': "Остановлен",
    'workspace.traffic.empty': "Нет данных",
    'workspace.traffic.error': "Ошибка",
    'workspace.traffic.completedAt': "Время завершения",
    'workspace.traffic.type': "Тип",
    'workspace.traffic.outcome': "Итог",
    'workspace.traffic.privateGateway': "Личный шлюз",
    'workspace.traffic.poolGateway': "Шлюз общего пула",
    'workspace.traffic.requestsAndErrors': "Запросы и ошибки",
    'workspace.traffic.topProxies': "Топ прокси",
    'workspace.traffic.recentRequests': "Последние запросы",
    'workspace.traffic.sinceStartup': "С запуска",
    'workspace.traffic.filteredHttpRequests': "HTTP-запросы, из которых шлюз удалил данные входа с момента запуска",
    'workspace.traffic.filteredHttpReason': "Шлюз удалил cookie или заголовки авторизации, поскольку прокси мог прочитать их в открытом HTTP-трафике. Для входа используйте HTTPS.",
    'gateway.localPac': 'Скачать PAC локального шлюза',
    'gateway.localClash': 'Скачать Clash локального шлюза',
    'gateway.localProfileHint': 'В файлах указан текущий локальный шлюз без пароля. Если нужна авторизация, укажите в клиенте логин workbench и текущий пароль шлюза. После смены порта скачайте новый файл.',
    'rowQueue.wait': 'Ожидаем завершения текущей проверки',
    'rowQueue.queued': 'Добавлено в очередь перепроверки',
    'rowQueue.cancel': 'Отменить ожидающие перепроверки',
    'rowQueue.summary': 'Перепроверено: {done}. Пропущено: {skipped}.',
    'rowQueue.hint': 'Новый результат, изменение профиля или остановка проверки могут отменить ожидающую перепроверку.',
    'rowQueue.full': 'Очередь заполнена. Дождитесь завершения или отмените ожидающие проверки.',
    'workspace.live.title': "Активные соединения",
    'workspace.live.intro': "Покажите назначения работающего шлюза. При уходе с вкладки список очищается.",
    'workspace.live.show': "Показать соединения",
    'workspace.live.gateway': "Шлюз или группа",
    'workspace.live.destination': "Назначение",
    'workspace.live.rule': "Сработавшее правило",
    'workspace.live.exact': "Точное совпадение",
    'workspace.live.suffix': "Суффикс домена",
    'workspace.live.cidr': "Подсеть",
    'workspace.live.exit': "Выход",
    'workspace.live.duration': "Длительность, с",
    'workspace.live.end': "Закрыть соединение",
    'workspace.live.confirm': "Закрыть это соединение? Текущая передача прервётся.",
    'workspace.live.gone': "Соединение уже закрыто.",
    'workspace.live.closed': "Соединение закрыто.",
    'workspace.live.auto': "Обновлять каждые 5 секунд",
    'workspace.live.failed': "Не удалось подтвердить состояние шлюза. Перед повтором обновите список.",
    'workspace.live.empty': "На этом порту нет активных соединений.",
    'workspace.live.emptyGroups': "Запущенные группы без доступных прокси",
    'workspace.meter.title': "Сверить трафик провайдера",
    'workspace.meter.provider': "Название провайдера при подключении",
    'workspace.meter.from': "С (UTC, включительно)",
    'workspace.meter.until': "До (UTC, не включительно)",
    'workspace.meter.billed': "Байт по счёту, необязательно",
    'workspace.meter.build': "Подсчитать трафик",
    'workspace.meter.sessions': "Завершённые сеансы",
    'workspace.meter.failedBytes': "Байт в неудачных запросах",
    'workspace.meter.delta': "Байт по счёту за вычетом измеренного расхода",
    'workspace.meter.note': "Введите название провайдера, в том числе прежнее, если оно изменилось. Выберите хранилище и период, совпадающие со счётом.",
    'workspace.meter.complete': "Расход за выбранный период",
    'workspace.meter.partial': "Данные неполные. Показаны только подтверждённые суммы. Сравнение со счётом недоступно.",
    'workspace.meter.no_data': "За этот период расход не зафиксирован.",
    'workspace.meter.no_sessions': "За этот период нет завершённых сеансов этого провайдера.",
    'workspace.meter.history_start': "Период начинается раньше доступной истории.",
    'workspace.meter.session_overlap': "Сеанс пересекает границу периода. Включите его целиком.",
    'workspace.meter.unfinished_session': "Сеанс ещё идёт или завершился нештатно.",
    'workspace.meter.unverified_session': "Не удалось подтвердить время или показания счётчиков.",
    'workspace.meter.invalid': "Проверьте провайдера, даты и сумму по счёту. Конец периода не может быть в будущем.",
    'workspace.meter.failed': "Не удалось прочитать историю расхода. Проверьте доступность выбранного хранилища.",
    'workspace.meter.saveError': "Не удалось сохранить отчёт о трафике.",
    'workspace.failures.title': "Ошибки локальных проверок",
    'workspace.failures.hint': "Сохранённые попытки одного задания, включая строки, которые не попали в публикацию. Номера соответствуют позициям в задании. Новых проверок и экспорта нет.",
    'workspace.failures.empty': "Нет заданий с сохранёнными проверками.",
    'workspace.failures.job': "Задание проверки",
    'workspace.failures.all': "Все проблемы",
    'workspace.failures.item': "Строка задания",
    'workspace.failures.unavailable': "Нет достоверного результата",
    'workspace.failures.limited': "Сервис запросил паузу (HTTP 429). Проверка могла прерваться до записи результата.",
    'workspace.failures.failed': "Не удалось прочитать выбранное задание. Обновите список.",
    'workspace.meter.since': "Начало истории расхода (UTC)",
    'workspace.comparison.residential': 'Домашняя',
    'workspace.comparison.filterNoFacts': 'Нет локальных данных о сетях. Найти можно только адреса с неизвестным типом сети.',
    'workspace.comparison.badFacts': 'Не удалось прочитать локальные данные о сетях. Проверьте файл.',
    'workspace.comparison.endpointType': 'Сеть адреса прокси',
    'workspace.attempt.pick': 'Попытка',
    'workspace.attempt.open': 'Разобрать',
    'workspace.attempt.title': 'Строка {row}, попытка {attempt}',
    'workspace.attempt.gone': 'Сохранённая попытка больше недоступна. Обновите отчёт.',
    'workspace.attempt.duration': 'Длительность',
    'workspace.attempt.elapsed': 'Время от начала',
    'workspace.attempt.origin': 'Вероятная причина',
    'workspace.attempt.capped': 'Для каждой строки доступны до 32 сохранённых попыток. Время указано только при наличии замера.',
    'workspace.attempt.verdict.positive': 'Проверка пройдена',
    'workspace.attempt.verdict.negative': 'Проверка не пройдена',
    'workspace.attempt.verdict.undetermined': 'Недостаточно данных',
    'workspace.attempt.owner.proxy': 'Прокси',
    'workspace.attempt.owner.network': 'Сеть',
    'workspace.attempt.owner.site': 'Проверяемый сервис',
    'workspace.attempt.owner.proxy_or_site': 'Прокси или проверяемый сервис',
    'workspace.attempt.owner.local': 'Локальная проверка',
    'workspace.attempt.owner.unknown': 'Неизвестно',
    'workspace.attempt.stage.dns': 'Разрешение имён',
    'workspace.attempt.stage.connect': 'TCP-подключение к прокси',
    'workspace.attempt.stage.handshake': 'Согласование с прокси',
    'workspace.attempt.stage.tls': 'TLS с проверяемым сервисом',
    'workspace.attempt.stage.response': 'Ответ HTTP',
    'workspace.attempt.stage.transfer': 'Передача тела ответа',
    'workspace.attempt.stage.checks': 'Проверка ответа',
    'workspace.attempt.state.passed': 'Пройден',
    'workspace.attempt.state.failed': 'Ошибка',
    'workspace.attempt.state.stopped': 'Остановлен',
    'workspace.attempt.state.skipped': 'Не требуется',
    'workspace.attempt.state.not_reached': 'Не начат',
    'workspace.attempt.state.unknown': 'Нет данных',
    'workspace.attempt.kind.proxy_auth': 'Прокси запросил авторизацию',
    'workspace.attempt.kind.proxy_rejected': 'Прокси отклонил запрос',
    'workspace.attempt.kind.rate_limit': 'Достигнут лимит запросов',
    'workspace.attempt.kind.target_unavailable': 'Сервис недоступен',
    'workspace.attempt.kind.latency': 'Превышено допустимое время ответа',
    'workspace.attempt.kind.blocked': 'Доступ запрещён',
    'workspace.attempt.kind.budget': 'Исчерпан лимит проверки',
    'workspace.attempt.kind.size_rule': 'Размер ответа вне допустимых границ',
    'workspace.attempt.kind.format': 'Неожиданный формат ответа',
    'workspace.attempt.kind.http_status': 'Неожиданный код HTTP',
    'workspace.attempt.kind.incomplete': 'Незавершённая проверка',
    'workspace.attempt.kind.device_network': 'Сеть устройства недоступна',
    'workspace.attempt.kind.dns': 'Не удалось определить адрес',
    'workspace.attempt.kind.tcp': 'Ошибка подключения по TCP',
    'workspace.attempt.kind.handshake': 'Согласование не удалось',
    'workspace.attempt.kind.protocol': 'Ошибка протокола',
    'workspace.attempt.kind.tls': 'Ошибка TLS',
    'workspace.attempt.kind.timeout': 'Время ожидания истекло',
    'workspace.attempt.kind.other': 'Другая ошибка',
    'workspace.stability.first': 'Первая подтверждённая проверка',
    'workspace.stability.averageDay': 'Средняя задержка за сутки',
    'workspace.stability.averageWeek': 'Средняя задержка за неделю',
    'workspace.stability.streak': 'Подтверждённые отказы прокси подряд',
    'workspace.stability.measured': '{time} по успешным проверкам ({count})',
    'workspace.attempt.integrity.matched': 'Ответ совпал с эталоном по SHA-256.',
    'workspace.attempt.integrity.length_matched': 'Длина совпала. Содержимое не проверено.',
    'workspace.attempt.integrity.hash_mismatch': 'Хеш SHA-256 отличается от эталона.',
    'workspace.attempt.integrity.longer': 'Ответ длиннее ожидаемого.',
    'workspace.attempt.integrity.shorter': 'Ответ короче ожидаемого.',
    'workspace.attempt.integrity.unverified': 'Недостаточно данных для сверки ответа.',
    'workspace.stability.criteria': 'Нужно не менее 5 подтверждённых проверок за неделю. Среди последних 10 должно быть не менее 80% успешных. Последняя подтверждённая проверка должна быть успешной и не старше суток.',
    'workspace.stability.meetsFilter': 'Проходит фильтр стабильности',
    'workspace.stability.belowFilter': 'Не проходит фильтр стабильности или недостаточно истории',
    'workspace.stability.publishedOnly': 'Для отбора по истории сначала опубликуйте результаты проверки в локальном приложении.',
    'workspace.pause.public': 'Прокси на паузе после повторных отказов',
    'workspace.pause.unknown': 'Не удалось проверить историю отказов.',
    'workspace.pause.skipped': 'Пропущено при последнем запуске из-за повторных отказов прокси',
    'workspace.pause.earliest': 'Ближайшее время повтора',
    'workspace.pause.note': 'После трёх подтверждённых отказов прокси за неделю включается пауза на 15 минут. Каждый следующий отказ удваивает её до 6 часов. Успешная проверка снимает паузу. Ошибки сайта и сети не учитываются.',
    'workspace.group.target': 'Успешная проверка для',
    'workspace.group.targetGone': 'Сохранённая проверка недоступна',
    'workspace.group.targetInvalid': 'Профиль проверки изменился. Обновите список и выберите проверку заново.',
    'workspace.group.targetHelp': 'Учитывается подтверждённый ответ из текущей публикации. При смене проверки группа останется пустой до выбора действующей проверки.',
    'workspace.purchase.networkExpected': 'Ожидаемая сеть адреса прокси',
    'workspace.purchase.notRequested': 'Не сравнивать',
    'workspace.purchase.checkPublic': 'Сравнить с локальным публичным списком',
    'workspace.purchase.addressHint': 'Сравнивается сохранённый адрес прокси с учётом протокола и порта. IP выхода может отличаться. Сетевых запросов нет.',
    'workspace.purchase.publicTitle': 'Есть в публичном списке',
    'workspace.purchase.notListed': 'Совпадений в этом списке нет',
    'workspace.purchase.match': 'Соответствует заказу',
    'workspace.purchase.mismatchType': 'Другой тип сети',
    'workspace.purchase.noPublic': 'Публичный список недоступен. Результат сравнения неизвестен.',
    'workspace.purchase.noNetwork': 'Не удалось получить локальные данные о сети. Тип адреса неизвестен.',
    'workspace.purchase.itemNumber': 'Номер записи',
    'workspace.jobs.skippedPause': 'Пропущено из-за подтверждённых отказов прокси',
    'workspace.jobs.emptyQueue': 'Подходящих записей не осталось. Предыдущая публикация сохранена.',
    'workspace.vpn.localRoutes': 'Проверить маршруты устройства',
    'workspace.vpn.localRoutesConfirm': 'Один раз прочитать таблицу маршрутов этого компьютера? Проверка ничего не меняет. В панели появятся только счётчики и выводы.',
    'workspace.vpn.localRoutesScope': 'Проверка не учитывает план туннеля и системный прокси. Защита VPN не подтверждена.',
    'workspace.vpn.localRoutesFailed': 'Не удалось прочитать или разобрать маршруты устройства. Повторите проверку или выберите сохранённый снимок маршрутов.',
    'workspace.vpn.localRoutesReview': 'Некоторые маршруты требуют проверки',
    'workspace.traffic.refresh': "Обновить",
    'workspace.traffic.gatewayTraffic': "Трафик шлюза",
    'workspace.traffic.couldNotLoadGatewayStatistics': "Не удалось получить статистику шлюза.",
    'workspace.traffic.bothGatewaysAreOff': "Оба шлюза выключены.",
    'workspace.traffic.updated': "Обновлено",
    'workspace.traffic.upTo200RecentRequestsWithout': "· До 200 последних запросов без адресов назначения. При перезапуске шлюза счётчики обнуляются.",
    'workspace.notice.available': "Доступна версия {version}",
    'workspace.notice.seeTheReleasePageForDetails': "Подробности на странице релиза.",
    'workspace.notice.downloadOnGithub': "Скачать на GitHub ↗",
    'workspace.notice.skipThisVersion': "Пропустить эту версию",
    'workspace.notice.checkGithubDaily': "Проверять GitHub раз в сутки",
    'workspace.notice.githubReceivesARequestForThe': "GitHub получит запрос о последнем релизе. Установка только вручную.",
    'workspace.notice.checkNow': "Проверить сейчас",
    'workspace.notice.checking': "Проверяем…",
    'workspace.notice.versionNotifications': "Уведомления о версиях",
    'workspace.notice.checkFailedTryAgainLater': "Проверка не удалась. Попробуйте позже.",
    'workspace.notice.versionSkipped': "Версия пропущена.",
    'workspace.notice.youHaveTheLatestVersion': "У вас последняя версия.",
    'workspace.notice.couldNotCompleteTheRequestTry': "Запрос не выполнен. Повторите попытку.",
    'workspace.clients.copyPython': "Скопировать код",
    'workspace.clients.selectAndCopyTheCodeManually': "Выделите и скопируйте код вручную.",
    'workspace.clients.pythonAndTheLocalGateway': "Python и локальный шлюз",
    'workspace.clients.usePython311WithThis': "Используйте Python 3.11 или новее с установленной копией этого проекта. Примеры подключаются к 127.0.0.1 на порту 8899. Для другого порта задайте PROXY_WORKBENCH_GATEWAY_PORT. Пароль шлюза храните в PROXY_WORKBENCH_GATEWAY_TOKEN. Ключ API сюда вводить нельзя.",
    'workspace.clients.checkTheLocalPool': "Проверить локальный пул",
    'workspace.clients.startTheGatewayInProxyWorkbench': "Запустите шлюз в Proxy Workbench.",
    'workspace.clients.checkItsPortAndPasswordSettings': "Проверьте порт и настройки пароля.",
    'workspace.clients.runTheSnippetInPython': "Выполните пример в Python.",
    'workspace.clients.youShouldSeeAPositiveNumber': "Вы увидите количество доступных прокси больше нуля.",
    'workspace.clients.ifThePoolIsEmptyRun': "Если пул пуст, запустите проверку и проверьте фильтры шлюза.",
    'workspace.clients.createARequestsSession': "Создать сеанс Requests",
    'workspace.clients.installRequestsInYourPythonEnvironment': "Установите requests в окружение Python.",
    'workspace.clients.checkThePoolUsingTheFirst': "Проверьте пул по первому примеру.",
    'workspace.clients.runThisCodeAndUseSession': "Запустите код и используйте session внутри блока with.",
    'workspace.clients.theSessionPrintsTheLocalGateway': "Сеанс выведет локальный адрес шлюза.",
    'workspace.clients.ifTheImportFailsCheckWhich': "При ошибке импорта проверьте, какое окружение Python запускает скрипт.",
    'workspace.clients.createAnHttpxClient': "Создать клиент HTTPX",
    'workspace.clients.activateTheProjectEnvironment': "Активируйте окружение проекта.",
    'workspace.clients.checkTheLocalPool2': "Проверьте локальный пул.",
    'workspace.clients.runThisCodeAndUseClient': "Запустите код и используйте client внутри блока with.",
    'workspace.clients.httpxReadyConfirmsClientCreationNo': "HTTPX ready означает, что клиент создан. Запросов к сайтам нет.",
    'workspace.clients.forAnAuthenticationErrorCheckThe': "При ошибке входа проверьте пароль шлюза в окружении клиента.",
    'workspace.clients.launchChromiumWithPlaywright': "Запустить Chromium через Playwright",
    'workspace.clients.installPlaywrightAndItsChromiumBrowser': "Установите playwright и его браузер Chromium.",
    'workspace.clients.runTheExampleInASynchronous': "Запустите пример в синхронном скрипте Python.",
    'workspace.clients.chromiumStartsInTheBackgroundPrints': "Chromium запустится в фоне, выведет версию и закроется.",
    'workspace.clients.ifChromiumIsMissingRunPython': "Если Chromium отсутствует, выполните python -m playwright install chromium.",
    'workspace.clients.connectAScrapyProject': "Подключить проект Scrapy",
    'workspace.clients.checkThePoolInTheScrapy': "Проверьте пул в окружении Scrapy.",
    'workspace.clients.appendTheSnippetToYourProject': "Добавьте пример в конец settings.py проекта.",
    'workspace.clients.runYourExistingSpiderAgainstA': "Запустите своего паука для сайта, к которому у вас есть разрешение на доступ.",
    'workspace.clients.requestsUseTheLocalGatewayAutomatic': "Запросы пойдут через локальный шлюз. Автоматические повторы запросов отключены.",
    'workspace.clients.checkForAnotherMiddlewareThatChanges': "Проверьте, не меняет ли прокси другой обработчик. Не записывайте заголовки запросов в журнал.",
    'workspace.alerts.title': "Локальные оповещения",
    'workspace.alerts.enable': "Включить оповещения",
    'workspace.alerts.done': "Проверка завершена",
    'workspace.alerts.failed': "Ошибка проверки",
    'workspace.alerts.services': "Минимум пула и пропуски расписания",
    'workspace.alerts.servicesHelp': "Задайте минимум для каждого пула. Ноль отключает оповещения для этого пула. Сообщим о снижении ниже минимума и о восстановлении. Для расписания сообщим о двух пропусках или сбоях подряд. Каждое сообщение приходит не чаще раза в час для каждого пула или расписания.",
    'workspace.alerts.poolLow': "Пул ниже минимума. В работе {n}, минимум {min}.",
    'workspace.alerts.poolRecovered': "Пул восстановлен. В работе {n}, минимум {min}.",
    'workspace.alerts.scheduleMissed': "Пропущено или не выполнено подряд не менее {n} запусков по расписанию.",
    'workspace.alerts.limits': "Снижение ниже порога и восстановление",
    'workspace.alerts.minimum': "Минимум подходящих результатов",
    'workspace.alerts.minRate': "Минимальная доля (%)",
    'workspace.alerts.metric': "Показатель",
    'workspace.alerts.count': "Количество подходящих",
    'workspace.alerts.rate': "Доля подходящих (%)",
    'workspace.alerts.invalidRate': "Введите целое число от 1 до 100.",
    'workspace.alerts.help': "Оповещения работают, пока открыт Workbench. Порог действует только для полной проверки до ограничения экспорта. Доля показывает, сколько процентов всех проверенных кандидатов подошло. Для восстановления нужны сопоставимые проверки с одним и тем же порогом.",
    'workspace.alerts.system': "Включить системные уведомления",
    'workspace.alerts.disable': "Отключить системные уведомления",
    'workspace.alerts.denied': "Браузер блокирует системные уведомления. Оповещения в приложении доступны.",
    'workspace.alerts.unsupported': "Системные уведомления недоступны. Можно получать оповещения в приложении.",
    'workspace.alerts.memory': "Хранилище браузера недоступно. Изменения сохранятся только в этой вкладке.",
    'workspace.alerts.invalid': "Введите целое число от 1 до 999 999.",
    'workspace.alerts.send': "Проверить оповещение",
    'workspace.alerts.test': "Тестовое оповещение получено.",
    'workspace.alerts.history': "Последние оповещения",
    'workspace.alerts.clear': "Очистить историю",
    'workspace.alerts.empty': "Оповещений пока нет.",
    'workspace.alerts.match': "Проверка завершена. Подходят {n}.",
    'workspace.alerts.unknown': "Проверка завершилась. Итоговое количество не подтверждено.",
    'workspace.alerts.low': "Результатов меньше порога. Подходят {n} при минимуме {min}.",
    'workspace.alerts.recovered': "Порог снова достигнут. Подходят {n} при минимуме {min}.",
    'workspace.alerts.matchRate': "Проверка завершена. Подходят {n} из {checked} ({rate}%).",
    'workspace.alerts.lowRate': "Доля ниже порога. Подходят {n} из {checked} ({rate}%) при минимуме {min}%.",
    'workspace.alerts.recoveredRate': "Порог снова достигнут. Подходят {n} из {checked} ({rate}%) при минимуме {min}%.",
    'workspace.issue.title': "Сообщить о проблеме",
    'workspace.issue.editor': "Проверьте и отредактируйте отчёт",
    'workspace.issue.steps': "Как повторить проблему",
    'workspace.issue.expected': "Что ожидалось",
    'workspace.issue.actual': "Что произошло",
    'workspace.issue.note': "Перед копированием удалите личные данные. Ваши правки копируются без изменений. На GitHub откроется пустая форма. Вставьте отчёт и проверьте его перед публикацией.",
    'workspace.issue.copy': "Скопировать отчёт",
    'workspace.issue.github': "Открыть пустую форму GitHub ↗",
    'workspace.issue.failed': "Не удалось прочитать диагностику. Вы можете описать проблему вручную.",
    'workspace.issue.manual': "Выделите и скопируйте отчёт вручную.",
    'workspace.glossary.anonymity': "Сервис сравнивает запрос через прокси с прямым запросом. Оценка не гарантирует конфиденциальность.",
    'workspace.glossary.judge': "Сервис проверки возвращает IP и заголовки запроса. Включайте его, только если доверяете владельцу.",
    'workspace.glossary.dnsbl': "Проверка по спискам DNSBL передаёт проверяемый адрес DNS-провайдеру. Отсутствие записи не гарантирует безопасность.",
    'workspace.glossary.session': "Закреплённая сессия сохраняет один доступный прокси для связанных подключений. У сессии есть срок действия.",
    'workspace.glossary.pac': "В файле PAC указано, какой прокси использовать браузеру. Проверьте правила перед включением.",
    'workspace.glossary.more': "Открыть локальную справку",
    'workspace.glossary.hint': "Объяснить настройку",
    'workspace.gatewayRecovery.occupied': "Порт {port} занят. Шлюз не запущен.",
    'workspace.gatewayRecovery.failed': "Не удалось запустить шлюз на порту {port}.",
    'workspace.gatewayRecovery.stalled': "Шлюз на порту {port} не отвечает. Ожидаю безопасного перезапуска.",
    'workspace.gatewayRecovery.wake': "После сна шлюз перезапущен на порту {port}.",
    'workspace.gatewayRecovery.network': "После смены сети шлюз перезапущен на порту {port}.",
    'workspace.gatewayRecovery.failure': "После сбоя шлюз перезапущен на порту {port}.",
    'workspace.gatewayRecovery.free': "Выбрать свободный порт",
    'workspace.personal.exportTemplate': "Шаблон экспорта",
    'workspace.personal.templateExample': "Пример на вымышленных данных",
    'workspace.personal.templateSave': "Сохранить шаблон",
    'workspace.personal.templateLoad': "Загрузить шаблон",
    'workspace.personal.templateInvalid': "Используйте каждое поле не более одного раза. Разделяйте поля пробелами или знаками : / @ , ; |",
    'workspace.personal.templateCredentials': "Чтобы выгрузить логины или пароли, отметьте «Включить пароли».",
    'workspace.personal.templateEncoding': "Спецсимволы в логинах, паролях и заметках заменяются кодами со знаком %.",
    'workspace.personal.mixedImportHint': "Вставьте по одному прокси в строке, сообщение провайдера с подписями полей или CSV/TSV с названиями столбцов.",
    'workspace.personal.ambiguousColumns': "Где логин? Добавьте заголовок или выберите порядок столбцов и вставьте список заново.",
    'workspace.personal.columnOrder': "Порядок столбцов для следующей вставки или файла",
    'workspace.personal.autoDetect': "Определять автоматически",
    'workspace.personal.invalidTable': "Проверьте названия столбцов, разделители и число полей.",
    'workspace.comparison.matrix': "Сравнить по выборке",
    'workspace.comparison.matrixHint': "Выберите 2–5 провайдеров и 1–10 профилей. Для каждой пары берём до N последних сохранённых проверок за 7 дней.",
    'workspace.comparison.matrixEmpty': "За последние 7 дней нужны проверки хотя бы двух провайдеров с указанными именами.",
    'workspace.comparison.sample': "Проверок на пару, N (1–500)",
    'workspace.comparison.build': "Составить отчёт",
    'workspace.comparison.badRate': "Укажите 0 или тариф от 0,0000005 до 100000 USD за ГБ.",
    'workspace.comparison.complete': "Для каждой пары набралось N проверок.",
    'workspace.comparison.incomplete': "Выборки могут различаться. Пар с числом проверок меньше N",
    'workspace.comparison.totals': "Все выбранные профили",
    'workspace.comparison.observations': "Сохранено проверок / цель",
    'workspace.comparison.shortfall': "Не хватает проверок",
    'workspace.comparison.median': "Медианная задержка, мс",
    'workspace.comparison.p95': "Задержка p95, мс",
    'workspace.comparison.proxyErrors': "Ошибки прокси",
    'workspace.comparison.siteErrors': "Ошибки сайта",
    'workspace.comparison.networkErrors': "Ошибки сети",
    'workspace.comparison.otherErrors': "Прочие сбои",
    'workspace.comparison.totalCost': "Оценка стоимости, USD",
    'workspace.comparison.sampleHelp': "Доля успеха не учитывает проверки без вердикта. Задержка рассчитана по успешным проверкам с замером времени, стоимость по учтённым телам ответов. Прочерк означает отсутствие данных.",
    'workspace.comparison.matrixConfirm': "В HTML попадут имена провайдеров, сайты, ID профилей и указанные тарифы. Сохранить файл?",
    'workspace.personal.templateLibrary': "Сохранённые шаблоны",
    'workspace.personal.templateChoose': "Выберите шаблон",
    'workspace.personal.templateAdd': "Добавить в библиотеку",
    'workspace.personal.templateRemove': "Убрать из библиотеки",
    'workspace.personal.templateShare': "Скачать шаблон в JSON",
    'workspace.personal.templateStorageError': "Сохранённые шаблоны недоступны. Загрузка и скачивание файлов по-прежнему работают.",
    'workspace.personal.templateLibraryFull': "Сохранено 32 шаблона. Уберите один, чтобы добавить новый.",
    'workspace.personal.templateFileError': "Выберите корректный шаблон TXT или шаблон JSON версии 1.",
    'workspace.provider.cheapHint': "Загрузить активные прокси с api.proxy-cheap.com. После подтверждения ключ и секрет API сохранятся в выбранном хранилище.",
    'workspace.provider.secret': "Секрет API",
    'workspace.provider.fewer': "Провайдер вернул меньше активных записей. Проверьте изменения перед удалением сохранённых прокси.",
    'workspace.provider.review': "Проверить изменения",
    'workspace.provider.apply': "Применить изменения",
    'workspace.stability.title': 'Стабильность прокси',
    'workspace.stability.day': 'Успешно / измерено за 24 часа',
    'workspace.stability.week': 'Успешно / измерено за 7 дней',
    'workspace.stability.last': 'Последняя подтверждённая успешная проверка',
    'workspace.stability.score': 'Оценка из 100',
    'workspace.stability.hint': 'Оценка равна доле успехов в процентах по последним подтверждённым проверкам, максимум 10. Ошибки сайтов, сбои сети и неясные результаты не учитываются.',
    'workspace.stability.empty': 'В доступной истории нет подтверждённых проверок прокси.',
    'workspace.stability.partial': 'Прочитана только часть сохранённой истории. Количество проверок и оценка могут быть неполными.',
    'workspace.vpn.open': "Настройка VPN",
    'workspace.vpn.title': "Настройка VPN · предварительная версия",
    'workspace.vpn.off': "VPN устройства выключен. Проверка не меняет маршруты, DNS и файрвол.",
    'workspace.vpn.trust': "Выберите до 30 своих прокси, которым вы доверяете. Показаны успешные проверки за последние 15 минут.",
    'workspace.vpn.core': "Внешнее ядро",
    'workspace.vpn.notInstalled': "Нет проверенного ядра. Перед проверкой конфигурации установите закреплённую версию командой vpn.",
    'workspace.vpn.check': "Проверить конфигурацию",
    'workspace.vpn.noEntries': "Сначала выполните проверку в разделе «Мои прокси».",
    'workspace.vpn.allow': "Я доверяю этим личным прокси для выбранного действия.",
    'workspace.vpn.checked': "Ядро приняло конфигурацию. Передача трафика устройства не проверялась.",
    'workspace.vpn.failed': "Проверьте установку и обновите список доступных прокси.",
    'workspace.vpn.download': "Сохранить профиль устройства",
    'workspace.vpn.note': "Файл содержит адреса серверов. Храните его в закрытом месте. Сам профиль не подтверждает, что трафик устройства проходит через него.",
    'workspace.vpn.passwordWarning': "Записать в файл логины и пароли открытым текстом? Любой, кто получит файл, сможет их использовать.",
    'workspace.vpn.format': "Формат профиля устройства",
    'workspace.vpn.links': "Ссылки на личные прокси",
    'workspace.vpn.use': "Работает на отдельном ядре mihomo (GPL-3.0). Proxy Workbench не связан с авторами ядра.",
    'workspace.comparison.saveJson': "Сохранить отчёт в JSON",
    'workspace.comparison.jsonConfirm': "Файл для локальной сверки содержит имена провайдеров, сайты, ID профилей и тарифы. Сохранить его?",
    'workspace.provider.limits': "Лимиты провайдеров",
    'workspace.provider.limitHint': "Число одновременных проверок на провайдера в этом сеансе. Оставьте поле пустым для общего лимита 8.",
    'workspace.provider.limitEmpty': "Сначала укажите имена провайдеров в разделе «Мои прокси».",
    'workspace.provider.active': "В работе",
    'workspace.provider.queued': "В очереди",
    'workspace.provider.limitSave': "Сохранить лимиты",
    'workspace.provider.limitReset': "Сбросить лимиты",
    'workspace.provider.limitSaved': "Лимиты сохранены на этот сеанс.",
    'workspace.vpn.devices': "Доступ устройств",
    'workspace.vpn.localNote': "Ссылка доступна только программам на этом компьютере. Напрямую с телефона она не работает. Не передавайте ссылку другим.",
    'workspace.vpn.issue': "Создать локальную подписку",
    'workspace.vpn.duration': "Срок действия в минутах",
    'workspace.vpn.revoke': "Отозвать",
    'workspace.vpn.revokeConfirm': "Отозвать доступ к дальнейшим загрузкам? Уже загруженные файлы останутся на устройстве.",
    'workspace.vpn.grantWarning': "По ссылке можно получать выбранный профиль до окончания срока или отзыва. Создать ссылку?",
    'workspace.vpn.issued': "Скопируйте ссылку сейчас. Повторно она не отобразится.",
    'workspace.vpn.expires': "Действует до",
    'workspace.vpn.noDevices': "Активных подписок нет.",
    'workspace.vpn.revokeAll': "Отозвать все подписки",
    'workspace.evidence.title': "Проверить данные об утечках и маршрутах",
    'workspace.evidence.description': "Выберите сохранённые файлы для локального анализа. Запросов в сеть не будет. Отчёт может относиться к другому устройству или подключению.",
    'workspace.evidence.leaks': "Наблюдения об утечках · JSON до 64 КиБ",
    'workspace.evidence.conflicts': "Экспорт маршрутов · до 512 КиБ",
    'workspace.evidence.read': "Проверить выбранные файлы",
    'workspace.evidence.invalid': "Выберите поддерживаемый файл в пределах указанного размера.",
    'workspace.evidence.unknown': "Недостаточно данных",
    'workspace.evidence.failure': "Признаки утечки",
    'workspace.evidence.success': "Утечек в этой выборке не обнаружено",
    'workspace.evidence.conflict': "Обнаружен конфликт маршрутов",
    'workspace.evidence.consistent': "В этом снимке конфликтов не обнаружено",
    'workspace.evidence.noTunnel': "По этим наблюдениям нельзя разрешить запуск системного VPN или подтвердить защиту от утечек.",
    'workspace.evidence.demo': "Только синтетические наблюдения",
    'workspace.evidence.download': "Скачать обезличенную сводку",
    'workspace.provider.limitPersistentHint': "Сохраните лимиты в открытом зашифрованном файле. Если для сеанса задан другой лимит, действует меньший из двух.",
    'workspace.provider.limitStored': "Лимиты сохранены в зашифрованном файле.",
    'workspace.provider.limitDamaged': "Не удалось прочитать сохранённые лимиты. Сбросьте их, чтобы убрать повреждённые настройки.",
    'workspace.provider.limitEffective': "Действующий лимит",
    'workspace.provider.limitResetFile': "Сбросить лимиты в зашифрованном файле",
    'workspace.provider.limitSaveFile': "Сохранить лимиты в зашифрованном файле",
    'workspace.purchase.renewalDays': "За сколько дней показать истекающие доступы, включая сегодня",
    'workspace.purchase.renewalHint': "Срок возврата можно оставить пустым. Для сводки перед продлением берём сохранённые даты окончания по UTC и проверки за последние сутки независимо от периода возврата. Уточните у провайдера, включено ли автопродление и когда спишутся деньги.",
    'workspace.purchase.renewalTitle': "Перед продлением",
    'workspace.purchase.due': "За этот период истекает доступов",
    'workspace.purchase.dueFailed': "Из них с повторными ошибками доступа за сутки",
    'workspace.purchase.dueWorking': "Последняя проверка за сутки успешна",
    'workspace.purchase.dueStale': "Последняя однозначная проверка была более суток назад",
    'workspace.purchase.dueUnchecked': "Нет сохранённых проверок текущего доступа",
    'workspace.purchase.dueInconclusive': "Недостаточно данных или результаты противоречат друг другу",
    'workspace.purchase.dueIncomplete': "История за сутки неполная",
    'workspace.purchase.unknownExpiry': "В партии без достоверной даты окончания",
    'workspace.purchase.acceptance': "Приёмка покупки за выбранный период проверок",
    'workspace.purchase.title': "Проверить покупку",
    'workspace.purchase.hint': "Укажите, когда записи были добавлены в «Мои прокси». Всё время указано в UTC. Используем только сохранённые проверки. Выберите до 500 записей за период не более 366 дней.",
    'workspace.purchase.from': "Добавлены с (UTC)",
    'workspace.purchase.until': "Добавлены по (UTC)",
    'workspace.purchase.checksFrom': "Проверки с (UTC)",
    'workspace.purchase.checksUntil': "Проверки по (UTC)",
    'workspace.purchase.deadline': "Срок возврата (UTC)",
    'workspace.purchase.country': "Ожидаемый код страны, необязательно",
    'workspace.purchase.empty': "Нет записей этого провайдера за выбранное время.",
    'workspace.purchase.invalid': "Проверьте провайдера, даты, код страны и лимит трафика. Период проверок должен завершиться до срока возврата и не может заканчиваться в будущем.",
    'workspace.purchase.fault_confirmed': "Повторные ошибки доступа",
    'workspace.purchase.unconfirmed': "Неподтверждённый сбой",
    'workspace.purchase.intermittent': "Нестабильный доступ",
    'workspace.purchase.working': "Работают",
    'workspace.purchase.not_attributable': "Только ошибки сайта или неопределённые результаты",
    'workspace.purchase.unchecked': "Без проверок",
    'workspace.purchase.mismatch': "Расхождение страны выхода",
    'workspace.purchase.traffic': "Учтённый трафик, байт",
    'workspace.purchase.partial': "История неполная. Реальный трафик может быть больше.",
    'workspace.purchase.note': "В файл попадут даты и счётчики пронумерованных записей. Проверьте его перед отправкой. Решение о возврате принимает провайдер.",
    'workspace.purchase.limit': "Учтённый трафик превышает указанный лимит.",
    'workspace.purchase.expired': "Указанный срок возврата истёк.",
    'workspace.purchase.tooMany': "Более 500 записей. Сократите период.",
    'workspace.provider.sellerHint': "Загрузить активные записи с proxy-seller.com. API передаёт ключ в пути HTTPS-запроса. Провайдер может записать его в журнал сервера. Подтверждайте только при доверии к провайдеру.",
    'workspace.personal.history7': "Полнота проверок за 7 дней",
    'workspace.personal.medianSeconds': "Медианный интервал, с",
    'workspace.personal.longestGap': "Самый длинный перерыв между проверками, с",
    'workspace.personal.hourGaps': "Перерывы дольше часа",
    'workspace.personal.lastCheckAt': "Последняя проверка",
    'workspace.personal.lastDefiniteAt': "Последний определённый результат",
    'workspace.personal.failurePeriods': "Серии отказов доступа",
    'workspace.personal.nextSuccess': "Следующая успешная проверка",
    'workspace.personal.failNote': "Показано до пяти последних серий. Перерыв дольше часа или неопределённый результат прерывает серию. По проверкам нельзя определить точное время простоя.",
    'workspace.personal.unknownResults': "Проверки без определённого результата",
    'workspace.vpn.activity': "История подписок",
    'workspace.vpn.showActivity': "Показать историю",
    'workspace.vpn.activityNote': "Журнал учитывает загрузки профилей и отказы на этом компьютере. По нему нельзя подтвердить передачу трафика через VPN.",
    'workspace.vpn.noActivity': "Записей о подписках пока нет.",
    'workspace.vpn.downloads': "Успешные загрузки",
    'workspace.vpn.lastDownload': "Последняя успешная загрузка",
    'workspace.vpn.refusals': "Запросы с отказом",
    'workspace.vpn.lastRefusal': "Последний отказ",
    'workspace.vpn.otherRefusals': "Нераспознанные ссылки",
    'workspace.vpn.logTruncated': "Часть ранних событий могла не сохраниться в журнале.",
    'workspace.vpn.clockWarning': "Системное время переведено назад. Проверьте даты событий.",
    'workspace.vpn.grant_active': "Доступ действует",
    'workspace.vpn.grant_revoked': "Доступ отозван",
    'workspace.vpn.grant_expired': "Срок истёк",
    'workspace.vpn.grant_stale': "Нужно повторное подтверждение",
    'workspace.vpn.grant_unavailable': "Недоступно",
    'workspace.vpn.grant_access_changed': "Данные доступа изменились",
    'workspace.vpn.platformReview': "Проверить испытания по ОС",
    'workspace.vpn.platformHint': "Откройте сохранённый отчёт испытаний Windows, Linux и macOS. Этот разбор не подтверждает защиту и не включает VPN.",
    'workspace.vpn.platformFile': "Результаты испытаний по ОС · JSON до 1 МиБ",
    'workspace.vpn.platformGaps': "Обязательные наблюдения отсутствуют или неполны.",
    'workspace.vpn.platformProblem': "В отчёте есть неудачная проверка.",
    'workspace.vpn.platformOK': "Представлены все базовые наблюдения. Их происхождение не проверено.",
    'workspace.vpn.missingTests': "Незакрытые проверки",
    'workspace.vpn.testTotals': "Базовые проверки с полными данными",
    'workspace.vpn.renew': "Изменить срок",
    'workspace.vpn.renewMinutes': "Минут с текущего момента",
    'workspace.vpn.renewConsent': "Отсчитать срок заново? Оставшееся время может сократиться. Ссылка и прежнее разрешение на передачу учётных данных сохранятся.",
    'workspace.vpn.updated': "Срок обновлён. Прежняя ссылка продолжает действовать.",
    'workspace.vpn.interrupted': "Выдача остановлена после сна, смены сети или блокировки хранилища. Обновите список и подтвердите выбор заново.",
    'workspace.vpn.sleeping': "Выдача приостановлена на время сна устройства.",
    'workspace.vpn.sentCount': "Профилей отправлено",
    'workspace.vpn.sentTime': "Последний полный ответ",
    'workspace.vpn.logNote': "Учитываются полностью отправленные локальные ответы. Журнал не подтверждает получение профиля клиентом или передачу трафика через VPN.",
    'workspace.evidence.pair': "Сравнить два отдельных снимка",
    'workspace.evidence.before': "До подключения",
    'workspace.evidence.after': "После подключения",
    'workspace.evidence.policy': "Ожидаемые адреса для этой проверки",
    'workspace.evidence.bound': "Выберите три файла JSON для одного устройства, запуска и версии настроек. До 64 КиБ на файл.",
    'workspace.comparison.wilson': "95%-й интервал Уилсона",
    'workspace.comparison.cautions': "Ограничения выборки",
    'workspace.comparison.precision': "Интервалы предполагают независимость проверок. Повторные проверки одного доступа могут завысить точность оценки.",
    'workspace.comparison.no_checks': "Нет определённых результатов",
    'workspace.comparison.few_checks': "Мало проверок",
    'workspace.comparison.many_unknown': "Много неопределённых результатов",
    'workspace.comparison.single_access': "Только один доступ",
    'workspace.comparison.dominant_access': "Большинство проверок одного доступа",
    'workspace.comparison.short_span': "Короткий период наблюдений",
    'workspace.comparison.pooled_profiles': "Объединены разные профили",
    'workspace.gallery.title': "Галерея профилей проверки",
    'workspace.gallery.hint': "Выберите встроенный профиль для локального API и командной строки. Импорт сохранит профиль под его именем. Проверки не запустятся, параметры текущего поиска не изменятся.",
    'workspace.gallery.browse': "Посмотреть профили",
    'workspace.gallery.select': "Встроенный профиль",
    'workspace.gallery.demo': "Пример с тестовыми адресами. Он не проверяет действующий сервис.",
    'workspace.gallery.targets': "Идентификаторы сервисов",
    'workspace.gallery.install': "Импортировать профиль",
    'workspace.gallery.confirm': "Сохранить этот профиль в локальную базу? Имеющиеся профили сохранятся.",
    'workspace.gallery.created': "Профиль сохранён",
    'workspace.gallery.reused': "Такой профиль уже установлен",
    'workspace.gallery.conflict': "Имя уже занято. Профиль не заменён.",
    'workspace.gallery.changed': "После просмотра профиль изменился. Обновите список и проверьте его снова.",
    'workspace.gallery.unavailable': "Не удалось прочитать галерею или сохранить профиль. Проверьте папку данных и дождитесь завершения активных заданий.",
    'workspace.gallery.id': "ID сохранённого профиля",
    'workspace.vpn.deviceName': "Имя устройства",
    'workspace.vpn.nameHint': "Введите псевдоним до 40 символов. Чтобы убрать его, оставьте поле пустым. Имя хранится только в этой установке.",
    'workspace.vpn.saveName': "Сохранить имя",
    'workspace.vpn.invalidName': "Используйте буквы, цифры, пробелы, дефисы или скобки. Не указывайте адреса и пароли.",
    'workspace.vpn.nameSaved': "Имя устройства сохранено.",
    'workspace.vpn.reviewCore': "Проверить файлы ядра",
    'workspace.vpn.activeVersion': "Выбранная версия",
    'workspace.vpn.previousVersion': "Предыдущая версия",
    'workspace.vpn.verified': "Проверено",
    'workspace.vpn.repair': "Используйте vpn --repair с подходящим локальным архивом.",
    'workspace.vpn.rollback': "Доступен откат командой vpn --rollback.",
    'workspace.vpn.storageProblem': "Проверьте локальную установку и права доступа к ней.",
    'workspace.vpn.checkFormats': "Проверить форматы экспорта",
    'workspace.vpn.formatNote': "Счётчики показывают совместимость форматов профиля. Они не подтверждают, что устройство сможет подключиться.",
    'workspace.vpn.supported': "Совместимые записи",
    'workspace.vpn.skipped': "Пропущенные записи",
    'workspace.comparison.title': "Сравнить моих провайдеров",
    'workspace.comparison.load': "Загрузить историю",
    'workspace.comparison.scope': "Только сохранённые проверки за 7 дней. Новых запросов к сайтам не будет.",
    'workspace.comparison.choose': "Выберите от 2 до 5 провайдеров для одного профиля.",
    'workspace.comparison.empty': "За 7 дней нет профиля с проверками хотя бы двух провайдеров.",
    'workspace.comparison.failed': "Не удалось загрузить данные для сравнения.",
    'workspace.comparison.profile': "Профиль проверки",
    'workspace.comparison.accesses': "Записи прокси",
    'workspace.comparison.passed': "Успешно / проверок",
    'workspace.comparison.rate': "Доля успеха",
    'workspace.comparison.latency': "Средняя задержка, мс",
    'workspace.comparison.traffic': "Тела ответов, байт",
    'workspace.comparison.countries': "Страны выхода",
    'workspace.comparison.save': "Сохранить HTML",
    'workspace.comparison.confirm': "В HTML попадут имена провайдеров, адрес сайта без пути, ID профиля и указанные тарифы. Сохранить файл?",
    'workspace.comparison.unknown': "Прочерк означает отсутствие данных. Число проверок может различаться.",
    'workspace.comparison.partial': "История сохранена не полностью.",
    'workspace.comparison.inconclusive': "Без вердикта",
    'workspace.comparison.metrics': "Доля успеха не учитывает проверки без вердикта. Задержка усреднена по успешным проверкам. Объём учитывает только тела ответов.",
    'workspace.comparison.tariff': "USD за ГБ (необязательно)",
    'workspace.comparison.cost': "Оценка, USD за успех",
    'workspace.comparison.formula': "Оценка за успех = учтённые байты × USD за ГБ / 1 000 000 000 / успешные проверки. Реальный счёт может отличаться.",
    'workspace.comparison.saveFailed': "Не удалось сохранить HTML-файл.",
    'workspace.personal.stability': "Стабильность",
    'workspace.personal.firstSeen': "Первое появление",
    'workspace.personal.lastOk': "Последний успех",
    'workspace.personal.recentScore': "Успешно {passed} из {count} последних проверок",
    'workspace.personal.dayScore': "24 часа",
    'workspace.personal.weekScore': "7 дней",
    'workspace.personal.quarantined': "Карантин после повторных ошибок прокси. Повторите проверку вручную.",
    'workspace.personal.stableOnly': 'Только стабильные',
    'workspace.personal.strictLimit': "Останавливать передачу через шлюз при достижении лимита",
    'workspace.personal.connectionLimit': "Лимит соединений провайдера",
    'workspace.personal.connectedClients': "Подключённые клиенты шлюза",
    'workspace.personal.sharedChecks': "Проверки в этом же лимите",
    'workspace.personal.waitingClients': "Клиенты шлюза в очереди",
    'workspace.personal.clientTimeouts': "Запросы к шлюзу, не дождавшиеся места",
    'workspace.personal.skippedQuota': "Пропущено проверок из-за ожидания места у провайдера",
    'workspace.personal.skippedExpiry': "Пропущено проверок из-за истечения срока доступа в очереди",
    'workspace.personal.budgetExceeded': "Лимит трафика исчерпан. Проверьте лимит перед повторным запуском.",
    'workspace.personal.targetRule': "Текст в ответе (необязательно)",
    'workspace.personal.targetStatus': "Допустимый код HTTP (пусто для любого 2xx)",
    'workspace.personal.targetMinInterval': "Минимальный интервал на адрес, минут",
    'workspace.personal.waitForCheck': "Недавно проверено. Дождитесь окончания интервала.",
    'workspace.personal.skipCount': "Пропущено по интервалу или из-за карантина",
    'workspace.personal.site': "Последний успешный замер по сайту",
    'workspace.personal.stableHint': "Не менее 5 определённых результатов за неделю, 80% успешных из последних 10 и успех за сутки.",
    'workspace.personal.capHint': "Трафик учитывается в обе стороны. Жёсткий лимит прерывает активную передачу без перехода на другой маршрут.",
    'workspace.personal.charged': "Израсходовано трафика",
    'workspace.personal.specificSite': "Профиль с успешной проверкой",
    'workspace.personal.allSites': "Все профили",
    'workspace.personal.acceptedStatuses': "Укажите код HTTP от 200 до 399.",
    'workspace.personal.profileName': "Имя профиля",
    'workspace.personal.profileSave': "Сохранить профиль проверки",
    'workspace.personal.profileUse': "Открыть профиль",
    'workspace.personal.profileHelp': "Сохраняются URL без параметров запроса и условие успеха. Выбор профиля не отправляет запросов.",
    'workspace.personal.profileDelete': "Удалить профиль проверки? Предыдущие замеры сохранятся.",
    'workspace.personal.profileLimit': "В каждом хранилище можно сохранить до 50 профилей.",
    'workspace.personal.echoHelp': "Нужен один публичный IP или поле ip либо origin в JSON. Дополнительных запросов нет.",
    'workspace.personal.siteName': "Последняя проверка по каждому профилю",
    'workspace.personal.overview': "Проверки и профили",
    'workspace.personal.freshOnly': "Нет записей с такими фильтрами.",
    'workspace.group.noFreshProxiesMatchThisGroupCheck': "Нет свежих прокси для группы. Проверьте экспорт и фильтры.",
    'workspace.group.anotherGroupAlreadyUsesThisPort': "Этот порт уже задан для другой группы.",
    'workspace.group.cannotOpenThisPortChooseAnotherNumber': "Не удалось открыть порт. Выберите другой номер.",
    'workspace.group.stopThePortFirst': "Сначала остановите порт.",
    'workspace.group.trafficLimitReached': "Лимит трафика исчерпан.",
    'workspace.group.selectProxiesInResultsFirst': "Сначала выберите прокси в результатах.",
    'workspace.group.checkTheNamePortCountryCodeAnd': "Проверьте название, порт, код страны и лимиты.",
    'workspace.group.couldNotSaveGroupSettingsCheckThe': "Не удалось сохранить настройки группы. Проверьте папку данных.",
    'workspace.group.checkGroupPortsJsonInTheData': "Проверьте group-ports.json в папке данных.",
    'workspace.group.couldNotCompleteTheRequestRefreshThe': "Не удалось выполнить запрос. Обновите список.",
    'workspace.group.any': "Любой",
    'workspace.group.currentExport': "Текущий экспорт",
    'workspace.group.keepSavedSelection': "Оставить сохранённый выбор",
    'workspace.group.allMatchingResults': "Все подходящие результаты",
    'workspace.group.selectedInResults': "Выбрано в результатах",
    'workspace.group.unlimited': "Без лимита",
    'workspace.group.noReset': "Без сброса",
    'workspace.group.dayUtc': "Сутки (UTC)",
    'workspace.group.monthUtc': "Месяц (UTC)",
    'workspace.group.saveGroup': "Сохранить группу",
    'workspace.group.groupName': "Название группы",
    'workspace.group.localPort': "Локальный порт",
    'workspace.group.pool': "Пул",
    'workspace.group.addresses': "Адреса",
    'workspace.group.tag': "Метка",
    'workspace.group.protocol': "Протокол",
    'workspace.group.endpointCountry': "Страна адреса",
    'workspace.group.maxLatencyMs': "Макс. задержка (мс)",
    'workspace.group.trafficLimitBytes': "Лимит трафика (байт)",
    'workspace.group.limitPeriod': "Период лимита",
    'workspace.group.allFiltersApplyTogetherSavingLeavesThe': "Все фильтры действуют одновременно. При сохранении порт остаётся выключенным.",
    'workspace.group.cancel': "Отмена",
    'workspace.group.stopPort': "Остановить порт",
    'workspace.group.startPort': "Включить порт",
    'workspace.group.edit': "Изменить",
    'workspace.group.delete': "Удалить",
    'workspace.group.deleteGroup': "Удалить группу",
    'workspace.group.ms': "мс",
    'workspace.group.selected': "Выбрано",
    'workspace.group.on': "Включён",
    'workspace.group.off': "Выключен",
    'workspace.group.0NoMatches': "0 · Нет подходящих",
    'workspace.group.group': "Группа",
    'workspace.group.address': "Адрес",
    'workspace.group.port': "Порт",
    'workspace.group.filters': "Фильтры",
    'workspace.group.available': "Доступно",
    'workspace.group.traffic': "Трафик",
    'workspace.group.actions': "Действия",
    'workspace.group.noGroupsSavedYet': "Сохранённых групп пока нет.",
    'workspace.group.groupPorts': "Порты групп",
    'workspace.group.addGroup': "Добавить группу",
    'workspace.group.refresh': "Обновить",
    'workspace.group.onlyFreshExportedProxiesAreEligibleAny': "Доступны только свежие прокси из экспорта. Любая программа на этом компьютере может пользоваться включённым портом без пароля.",
    'workspace.suggestion.suggestASource': "Предложить источник",
    'workspace.suggestion.addThePublicListLinkManuallyOmit': "Впишите публичную ссылку на список вручную. Не указывайте пароли, токены, частные адреса и параметры запроса.",
    'workspace.suggestion.available': "Доступен",
    'workspace.suggestion.emptyList': "Пустой список",
    'workspace.suggestion.readInPart': "Прочитан частично",
    'workspace.suggestion.previewLimitReached': "Достигнут лимит предпросмотра",
    'workspace.suggestion.rateLimited': "Ограничение частоты запросов",
    'workspace.suggestion.timedOut': "Время ожидания истекло",
    'workspace.suggestion.invalidJson': "Некорректный JSON",
    'workspace.suggestion.htmlInsteadOfAList': "Вместо списка получен HTML",
    'workspace.suggestion.unavailable': "Недоступен",
    'workspace.suggestion.publicListUrl': "Публичная ссылка на список",
    'workspace.suggestion.selectedFormat': "Выбранный формат",
    'workspace.suggestion.listPreview': "Предпросмотр списка",
    'workspace.suggestion.duplicates': "Дубликаты",
    'workspace.suggestion.uniqueAddresses': "Уникальные адреса",
    'workspace.suggestion.thePreviewCoversOnlyPartOfThe': "Предпросмотр охватывает только часть списка.",
    'workspace.suggestion.theseCountsDescribeListEntriesTheProxies': "Это количество записей в списке. Работоспособность прокси не проверялась.",
    'workspace.suggestion.theCatalogLookupIsLocalPreviewContacts': "Сверка с каталогом выполняется локально. Предпросмотр обращается к указанному выше публичному списку и считает записи без проверки прокси.",
    'workspace.suggestion.checkCatalog': "Сверить с каталогом",
    'workspace.suggestion.previewAndDraftASuggestion': "Проверить список и подготовить заявку",
    'workspace.suggestion.useAPublicHttpSUrlWithout': "Укажите публичный HTTP(S) адрес без логина, параметров и фрагмента. Отключите разрешение локальных адресов.",
    'workspace.suggestion.checking': "Проверяем…",
    'workspace.suggestion.alreadyInTheCatalogSearchForThis': "Уже есть в каталоге. Найдите по ID",
    'workspace.suggestion.noMatchingAddressInTheCatalog': "В каталоге нет такого адреса.",
    'workspace.suggestion.couldNotPrepareTheSuggestionCheckThe': "Не удалось подготовить заявку. Проверьте адрес и формат.",
    'workspace.comparison.networks': "Пересечения сетей",
    'workspace.comparison.shared': "Общие подсети",
    'workspace.comparison.networkHint': "Каждая подсеть IPv4 /24 или IPv6 /64 учитывается один раз. Подсеть успешна, если за семь дней прошла хотя бы одна проверка.",
    'workspace.comparison.networkPartial': "Для части записей неизвестен провайдер, IP или ASN, нет измерений или достигнут предел отчёта.",
    'workspace.personal.balanceHeld': "Сеанс прервался. Остаток лимита зарезервирован.",
    'error.unexpected': 'Не удалось выполнить операцию. Обновите страницу и проверьте настройки.',
    'error.accessDenied': 'Доступ запрещён. Проверьте права доступа и адрес запроса.',
    'error.sourceRead': 'Не удалось прочитать источник. Проверьте адрес списка и формат.',
    'error.input': 'Проверьте введённые данные и повторите попытку.',
    'error.storage': 'Нет доступа к локальным данным. Проверьте права на папку и свободное место.',
    'error.connection': 'Соединение не установлено. Проверьте сеть и адрес сервиса.',
    'error.limit': 'Достигнут лимит. Уменьшите объём работы или проверьте ограничения.',
    'error.logHidden': 'Нераспознанная строка журнала скрыта для защиты личных данных.',
    'error.retryAfter': 'Повторите попытку не раньше чем через {seconds} с.',
    'workspace.comparison.networkType': "Тип сети",
    'workspace.comparison.mobile': 'Мобильная',
    'workspace.comparison.hosting': 'Хостинг',
    'workspace.comparison.isp': 'Интернет-провайдер',
    'workspace.comparison.unspecified': 'Неизвестно',
    'workspace.comparison.noFacts': "Локальные данные о типах сети недоступны. Метка провайдера не подтверждает домашнее подключение.",
    'workspace.group.policy': "Правила доступа",
    'workspace.group.policyFor': "Правила доступа для группы {name}",
    'workspace.group.policyHint': "Правила действуют по порядку. Если правила включены, адреса без совпадений блокируются. Предпросмотр не создаёт соединений.",
    'workspace.group.policyInput': "Правила JSON",
    'workspace.group.policyImport': "Загрузить файл правил",
    'workspace.group.policyExport': "Сохранить файл правил",
    'workspace.group.policyMatch': "Домен или IP для проверки",
    'workspace.group.policyTest': "Проверить решение",
    'workspace.group.policyBlock': "Запрещено",
    'workspace.group.policyAllow': "Разрешено в этой группе",
    'workspace.group.policyRule': "Правило {n}",
    'workspace.group.policyDefault': "Нет совпадающего правила",
    'workspace.group.policyApply': "Применить правила доступа",
    'workspace.group.policyClear': "Удалить правила доступа",
    'workspace.group.policyClearConfirm': "Удалить правила? Группа будет принимать адреса без совпадающего правила.",
    'workspace.group.policyInvalid': "Проверьте правила и адрес.",
    'workspace.group.policyNone': "Правил доступа нет",
  }
};


// Built-in languages live in `messages`; the rest are lazy-loaded packs in
// ui/i18n/<code>.js that register themselves into window.__PW_LANGS.
const LANGS = [
  {code: 'en', name: 'English'},
  {code: 'ru', name: 'Русский'},
  {code: 'uk', name: 'Українська'},
  {code: 'de', name: 'Deutsch'},
  {code: 'es', name: 'Español'},
  {code: 'fr', name: 'Français'},
  {code: 'pt', name: 'Português'},
  {code: 'it', name: 'Italiano'},
  {code: 'pl', name: 'Polski'},
  {code: 'tr', name: 'Türkçe'},
  {code: 'zh', name: '中文'},
  {code: 'ja', name: '日本語'},
];

function langDict(code) {
  return messages[code] || (window.__PW_LANGS && window.__PW_LANGS[code]) || null;
}

function initialLang() {
  let saved = null;
  try { saved = localStorage.getItem(LANG_KEY); } catch {}
  if (saved && LANGS.some(l => l.code === saved)) return saved;
  const prefs = navigator.languages || [navigator.language || 'en'];
  for (const pref of prefs) {
    const code = String(pref || '').toLowerCase().split('-')[0];
    if (LANGS.some(l => l.code === code)) return code;
  }
  return 'en';
}

let lang = initialLang();

function ensureLangPack(code) {
  return new Promise(resolve => {
    if (langDict(code)) { resolve(true); return; }
    let el = document.querySelector('script[data-lang="' + code + '"]');
    if (!el) {
      el = document.createElement('script');
      el.src = '/i18n/' + encodeURIComponent(code) + '.js';
      el.dataset.lang = code;
      document.head.appendChild(el);
    }
    el.addEventListener('load', () => resolve(Boolean(langDict(code))), {once: true});
    el.addEventListener('error', () => resolve(false), {once: true});
  });
}

async function setLang(code) {
  if (!LANGS.some(l => l.code === code) || code === lang) { closeLangMenu(); return; }
  const ok = await ensureLangPack(code);
  closeLangMenu();
  if (!ok) { toast(t('error.langPack'), true); return; }
  lang = code;
  try { localStorage.setItem(LANG_KEY, lang); } catch {}
  repaintLanguage();
}

function repaintLanguage() {
  renderLang();
  if ($('report-comparison')?.open) {
    renderReportChoices();
    renderReportComparison();
  }
  // Re-render the dynamic areas that cache translated strings.
  try { renderState(state); } catch (e) { console.error(e); }
  // The ticker paints its lines once and skips repaints on unchanged polls,
  // so a language switch has to repaint the existing items here.
  try { renderLiveFeedItems(); } catch (e) { console.error(e); }
  if (resultData && !resultState.loading) { try { renderResults(resultData); } catch (e) { console.error(e); } }
  if (detailRow) {
    try {
      renderDetails(detailRow);
      if (markEditor) { renderMarkTags(); markStatus(); }
    } catch (e) { console.error(e); }
  }
  if (resultData?.matrix && !resultBusy && !$('matrix-panel')?.classList.contains('hidden')) renderMatrix(resultData);
  document.dispatchEvent?.(new Event('pwb:language'));
}

// A saved or system language outside `messages` lives in a lazy pack.  It has
// to be loaded at start too, or after a restart the page claims that language
// while every string falls back to English.
function loadStartLanguage() {
  if (langDict(lang)) return;
  ensureLangPack(lang).then(ok => {
    if (!ok) lang = 'en';
    repaintLanguage();
  });
}

function buildLangMenu() {
  const menu = $('lang-menu');
  if (!menu) return;
  menu.innerHTML = '';
  for (const item of LANGS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'lang-menu-item' + (item.code === lang ? ' active' : '');
    btn.setAttribute('role', 'menuitemradio');
    btn.setAttribute('aria-checked', String(item.code === lang));
    btn.tabIndex = item.code === lang ? 0 : -1;
    btn.dataset.code = item.code;
    const name = document.createElement('span');
    name.className = 'lang-menu-name';
    name.textContent = item.name;
    const code = document.createElement('span');
    code.className = 'lang-menu-code';
    code.textContent = item.code.toUpperCase();
    btn.append(name, code);
    btn.onclick = () => setLang(item.code);
    menu.appendChild(btn);
  }
}

let languageOpener;
function openLangMenu(anchor) {
  const menu = $('lang-menu');
  if (!menu) return;
  languageOpener = anchor;
  anchor.setAttribute('aria-expanded', 'true');
  buildLangMenu();
  menu.classList.remove('hidden');
  const rect = anchor.getBoundingClientRect();
  const width = 200;
  menu.style.left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8)) + 'px';
  const height = menu.offsetHeight || 380;
  if (rect.bottom + height + 8 < window.innerHeight) menu.style.top = (rect.bottom + 6) + 'px';
  else menu.style.top = Math.max(8, rect.top - height - 6) + 'px';
  const first = menu.querySelector('.lang-menu-item.active') || menu.querySelector('.lang-menu-item');
  if (first) first.focus();
}

function closeLangMenu() {
  const menu = $('lang-menu');
  if (!menu || menu.classList.contains('hidden')) return;
  const restore = menu.contains(document.activeElement);
  menu.classList.add('hidden');
  languageOpener?.setAttribute('aria-expanded', 'false');
  if (restore) languageOpener?.focus();
  languageOpener = null;
}

function bindLangMenu() {
  const top = $('lang-toggle');
  const side = $('sidebar-lang-toggle');
  for (const btn of [top, side]) {
    if (!btn) continue;
    btn.onclick = event => {
      event.stopPropagation();
      const menu = $('lang-menu');
      if (!menu || menu.classList.contains('hidden')) openLangMenu(btn);
      else closeLangMenu();
    };
  }
  document.addEventListener('click', event => {
    const menu = $('lang-menu');
    if (!menu || menu.classList.contains('hidden')) return;
    if (event.target instanceof Node && (menu.contains(event.target) ||
        event.target === top || (top && top.contains(event.target)) ||
        event.target === side || (side && side.contains(event.target)))) return;
    closeLangMenu();
  });
  $('lang-menu')?.addEventListener('keydown', event => {
    if (event.key === 'Escape' || event.key === 'Tab') {
      if (event.key === 'Escape') event.preventDefault();
      closeLangMenu();
      return;
    }
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
    const items = [...event.currentTarget.querySelectorAll('.lang-menu-item')];
    const current = items.indexOf(document.activeElement);
    if (current < 0) return;
    event.preventDefault();
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1
      : (current + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
    items[current].tabIndex = -1;
    items[next].tabIndex = 0;
    items[next].focus();
  });
}

function t(key, values={}) {
  if (!key) return '';
  if ((key === 'unit.ms' || key === 'unit.ms_badge') && (!values || values.value === undefined)) {
    return lang === 'ru' ? 'мс' : 'ms';
  }
  const dict = messages[lang] || (window.__PW_LANGS && window.__PW_LANGS[lang]) || messages.en || {};
  const fallback = messages.en || {};
  const text = dict[key] ?? fallback[key] ?? String(key);
  if (typeof text !== 'string') return String(text ?? key ?? '');
  return text.replace(/\{(\w+)\}/g, (match, name) => name in values ? String(values[name]) : match);
}

function uiLabel(key, values) {
  return t('workspace.' + key, values);
}

const maintenanceErrorKeys = {
  'Количество строк для удаления изменилось. Повторите предпросмотр.': 'maint.retentionChanged',
  'Недоступна локальная папка резервных копий.': 'maint.backupDirectoryUnavailable',
  'Локальная база ещё не создана.': 'maint.backupDatabaseMissing',
  'Выбранная резервная копия не прошла проверку.': 'maint.backupVerificationFailed',
  'Укажите, откуда восстанавливать и в какую папку.': 'maint.restorePathsRequired',
  'Некорректный файл настроек.': 'toast.settingsBad',
  'Настройки изменились. Повторите предпросмотр.': 'settings.importPreviewStale',
  'Некорректный файл представлений.': 'views.fileInvalid',
  'Представления изменились. Повторите предпросмотр.': 'views.importPreviewStale',
  'Не удалось записать представления. Проверьте доступ к папке data.': 'views.fileUnavailable',
  'Проверьте названия и фильтры представлений на наличие учётных данных.': 'views.checkCredentials',
};

// Server validation messages and CLI log lines are written in Russian by the
// Python side. Most have an English translation here.
const serverMessagesEn = {
  'Ожидаются настройки проверки.': 'Scan settings are expected.',
  'Неизвестная версия настроек.': 'Unknown settings version.',
  'Неизвестный request-профиль.': 'Unknown request profile.',
  'Список denylist слишком большой: максимум 2 МБ.': 'The denylist is too large: 2 MB maximum.',
  'Настройки чистоты должны быть объектом.': 'Cleanliness settings must be an object.',
  'Настройки чистоты должны быть логическими.': 'Cleanliness settings must be booleans.',
  'Настройки проверки чистоты должны быть логическими.': 'Cleanliness settings must be booleans.',
  'DNSBL-зоны должны быть списком.': 'DNSBL zones must be a list.',
  'DNSBL-зона должна быть строкой.': 'A DNSBL zone must be a string.',
  'Некорректная DNSBL-зона.': 'Invalid DNSBL zone.',
  'Таймаут DNSBL должен быть числом.': 'The DNSBL timeout must be a number.',
  'Таймаут DNSBL должен быть от 0.1 до 30 секунд.': 'The DNSBL timeout must be between 0.1 and 30 seconds.',
  'Неверный режим сортировки или источников.': 'Invalid sort or sources mode.',
  'Список прокси слишком большой: максимум 20 МБ.': 'The proxy list is too large: 20 MB maximum.',
  'Источники должны быть списком URL (до 5000).': 'Sources must be a list of URLs (up to 5000).',
  'Добавьте от 1 до 20 сервисов.': 'Add between 1 and 20 services.',
  'Название сервиса: максимум 160 символов.': 'Service name: 160 characters maximum.',
  'Файл gui-settings.json повреждён или недоступен; исправьте его перед продолжением.': 'gui-settings.json is damaged or unreadable; fix it before continuing.',
  'Не удалось прочитать data/denylist.txt. Исправьте файл перед сохранением.': 'Could not read data/denylist.txt. Fix the file before saving.',
  'Файл gui-settings.json должен содержать объект настроек.': 'gui-settings.json must contain a settings object.',
  'Проверка уже идёт. Сначала остановите её.': 'A scan is already running. Stop it first.',
  'Неизвестное действие.': 'Unknown action.',
  'Сначала запустите проверку.': 'Run a scan first.',
  'Не удалось прочитать активный профиль. Перезапустите проверку.': 'Could not read the active profile. Run the scan again.',
  'Активный профиль не найден. Сначала запустите проверку.': 'Active profile not found. Run a scan first.',
  'Выберите от 1 до 1000 прокси для экспорта.': 'Select between 1 and 1000 proxies to export.',
  'Выберите от 1 до 1000 прокси для локального denylist.': 'Select between 1 and 1000 proxies for the local denylist.',
  'Выбран список содержит некорректный адрес прокси.': 'The selection contains an invalid proxy address.',
  'Нужен публичный IP-адрес, порт и протокол без логина или пароля.': 'A public IP address, port and protocol without credentials are required.',
  'Выбранные адреса можно экспортировать только действием export.': 'Selected addresses can only be used with the export action.',
  'Поиск экспорта слишком длинный: максимум 100 символов.': 'The export search is too long: 100 characters maximum.',
  'Неверный фильтр провайдера для экспорта.': 'Invalid provider filter for export.',
  'Включите источники или добавьте свой список прокси.': 'Enable sources or add your own proxy list.',
  'Не удалось запустить проверку.': 'Could not start the scan.',
  'Сначала остановите текущую операцию.': 'Stop the current operation first.',
  'Неверные параметры рейтинга.': 'Invalid ranking parameters.',
  'Не удалось прочитать локальный denylist; обновите список.': 'Could not read the local denylist; update the list.',
  'Некорректный адрес прокси.': 'Invalid proxy address.',
  'Результаты не найдены.': 'No results found.',
  'Детали прокси не найдены.': 'Proxy details not found.',
  'Неверный адрес приложения.': 'Wrong application address.',
  'Запрос с другого сайта отклонён.': 'Cross-site request rejected.',
  'Обновите страницу приложения.': 'Reload the application page.',
  'Файл не найден.': 'File not found.',
  'Не найдено.': 'Not found.',
  'Не удалось прочитать данные. Повторите после завершения операции.': 'Could not read data. Try again after the current operation finishes.',
  'Слишком большой запрос.': 'Request too large.',
  'Проверьте поля настроек.': 'Check the settings fields.',
  'Не удалось записать настройки. Проверьте доступ к папке data.': 'Could not write settings. Check access to the data folder.',
  'Данные уже используются другим процессом.': 'The data folder is used by another process.',
  'Страны: используйте двухбуквенные ISO-коды, например DE,NL.': 'Countries: use two-letter ISO codes, for example DE,NL.',
  'Страны: ожидается список ISO-кодов, например DE,NL.': 'Countries: a list of ISO codes is expected, for example DE,NL.',
  'Не удалось скачать базу стран.': 'Could not download the country database.',
  'База стран повреждена; выполните update-geoip.': 'The country database is damaged; run update-geoip.',
  'База стран не найдена: страна известна только для адресов из Geonode. Скачайте базу командой update-geoip.': 'Country database not found: countries are known only for Geonode addresses. Download it with update-geoip.',
  'Настройки анонимности должны быть объектом.': 'Anonymity settings must be an object.',
  'anonymity.judge_url: ожидается http(s) URL': 'anonymity.judge_url: an http(s) URL is expected',
  'anonymity.judge_url: нужен http(s) URL без userinfo': 'anonymity.judge_url: an http(s) URL without userinfo is required',
  'anonymity.judge_url: некорректный порт': 'anonymity.judge_url: invalid port',
  'speedtest.url: ожидается http(s) URL': 'speedtest.url: an http(s) URL is expected',
  'speedtest.url: нужен http(s) URL без userinfo': 'speedtest.url: an http(s) URL without userinfo is required',
  'speedtest.max_bytes: от 10000 до 200000000': 'speedtest.max_bytes: from 10000 to 200000000',
  'E_VALIDATION_FIELD: speedtest.timeout_s: от 0.1 до 600': 'Speed test timeout must be between 0.1 and 600 seconds.',
  'Уровень анонимности: any, anonymous или elite.': 'Anonymity level: any, anonymous or elite.',
  'Остановлено. Завершённые проверки сохранены; scan продолжит проход.': 'Stopped. Finished checks are saved; scan will resume the pass.',
  'Эта папка data уже используется другим запуском.': 'This data folder is already used by another run.',
  'Удалено: ничего': 'Deleted: nothing',
  'нужен HTTP/HTTPS URL': 'an HTTP/HTTPS URL is required',
  'некорректный URL': 'invalid URL',
  'некорректный URL или порт': 'invalid URL or port',
  'нужен HTTP/HTTPS URL без логина и пароля': 'an HTTP/HTTPS URL without login and password is required',
  'fragment в URL источника запрещен': 'fragments are not allowed in source URLs',
  'некорректный порт': 'invalid port',
  'некорректный hostname': 'invalid hostname',
  'слишком длинный hostname': 'hostname is too long',
  'Не удалось получить список источников с GitHub.': 'Could not get the source list from GitHub.'
};
// Only known codes and typed counters may contribute text to an error.
// The original code stays available to dialogs that handle their own recovery.
const serverErrorKeys = {
  session_required: 'error.session', invalid_request: 'error.input', invalid_plan: 'plan.incomplete',
  invalid_source: 'error.sourceRead', invalid_address: 'workspace.personal.invalidAddress',
  invalid_target: 'workspace.personal.enterAnHttpOrHttpsAddress', invalid_selection: 'error.input',
  selection_changed: 'pickedList.stale', collection_changed: 'pickedList.changed',
  measurement_changed: 'measure.changed', marks_changed: 'batchMarks.conflict',
  view_changed: 'viewEdit.changed', unsafe_view: 'views.checkCredentials',
  scope_changed: 'toast.scopeChanged', snapshot_unavailable: 'viewPair.noSnapshot',
  collection_missing: 'viewPair.noCollection', name_conflict: 'restoreList.nameConflict',
  preview_expired: 'fix.expired', no_transfer: 'targetHealth.noTransfer',
  busy: 'results.exportRunning', E_CONFLICT_BUSY: 'results.exportRunning',
  E_CONFLICT_REVISION: 'toast.scopeChanged', E_CONFLICT_ACCESS_REVISION: 'measure.revisionMismatch',
  E_VALIDATION_FIELD: 'error.input', E_IMPORT_REVISION: 'fix.expired',
  E_IMPORT_SIZE: 'error.limit', E_IMPORT_NO_COLLECTION: 'pickedList.changed',
  E_IMPORT_FORMAT: 'imp.mappingHint', E_IMPORT_ENCODING: 'error.input', E_IMPORT_EMPTY: 'imp.needFile',
  E_STATE_SNAPSHOT_STALE: 'results.exportStale', E_TIME_TTL_EXPIRED: 'results.exportStale',
  E_STATE_NO_SNAPSHOT: 'results.noneYet', E_STATE_NO_OBSERVATION: 'measure.unavailable',
  E_STATE_POOL_EMPTY: 'workspace.clients.ifThePoolIsEmptyRun',
  E_SECRET_VAULT_LOCKED: 'workspace.provider.unlockThePasswordStore',
  vault_locked: 'workspace.provider.unlockThePasswordStore', vault_unavailable: 'workspace.personal.passwordStoreUnavailable',
  E_SECRET_NOT_PROVIDED: 'targetHealth.tip.proxy_auth',
  E_DATA_WRITE: 'error.storage', E_DATA_READ: 'error.storage', E_AUTH_FORBIDDEN: 'error.accessDenied',
  E_DATA_BACKUP_FAILED: 'error.storage', E_STATE_JOB_RUNNING: 'results.exportRunning',
  E_AUTH_MISSING: 'error.accessDenied', E_AUTH_INVALID: 'error.accessDenied',
  E_AUTH_EXPIRED: 'error.accessDenied', E_AUTH_REVOKED: 'error.accessDenied',
  E_AUTH_PERMISSION: 'error.accessDenied', E_AUTH_SCOPE: 'error.accessDenied',
  E_AUTH_REQUIRED: 'error.accessDenied', E_AUTH_RATE_LIMITED: 'targetHealth.tip.rate_limit',
  E_VALIDATION_SCHEMA: 'error.input', E_VALIDATION_UNKNOWN_FIELD: 'error.input',
  E_LIMIT_BODY: 'error.limit', E_LIMIT_QUEUE: 'error.limit', E_GATEWAY_SLOT_UNAVAILABLE: 'error.limit',
  E_GATEWAY_NO_UPSTREAM: 'workspace.clients.ifThePoolIsEmptyRun',
  E_STATE_NO_PROXIES: 'workspace.clients.ifThePoolIsEmptyRun',
  E_LIMIT_BUDGET: 'error.limit', E_LIMIT_CONCURRENCY: 'error.limit', BUDGET_EXHAUSTED: 'error.limit',
  LOCAL_NETWORK_UNAVAILABLE: 'error.connection', DEVICE_NETWORK_DOWN: 'error.connection',
  TARGET_UNAVAILABLE: 'targetHealth.tip.http_5xx', TARGET_OUTAGE: 'targetHealth.tip.http_5xx',
  NO_SOURCES: 'error.sourceRead', SOURCE_UNAVAILABLE: 'error.sourceRead',
  SOURCE_URL_INVALID: 'error.sourceRead', SOURCE_PRIVATE_DESTINATION: 'error.sourceRead',
  SOURCE_EMPTY: 'error.sourceRead', SOURCE_INVALID_JSON: 'error.sourceRead',
  SOURCE_INVALID_UTF8: 'error.sourceRead', SOURCE_HTTP_ERROR: 'error.sourceRead',
  SOURCE_TOO_LARGE: 'error.limit', SOURCE_LINE_TOO_LARGE: 'error.limit',
  SOURCE_CANDIDATE_LIMIT: 'error.limit', SOURCE_RECORD_LIMIT: 'error.limit',
  SOURCE_PAGE_LIMIT: 'error.limit', SOURCE_TRUNCATED: 'error.limit',
  SOURCE_RATE_LIMITED: 'targetHealth.tip.rate_limit', RATE_LIMITED: 'targetHealth.tip.rate_limit',
  NO_PROXIES: 'workspace.clients.ifThePoolIsEmptyRun',
};

function serverCodeText(code) {
  if (typeof code !== 'string' || code.length > 64) return '';
  if (Object.hasOwn(serverErrorKeys, code)) return t(serverErrorKeys[code]);
  const advice = (reason, tip = reason) => t('targetHealth.' + reason) + ' · ' + t('targetHealth.tip.' + tip);
  if (/^HTTP_[345]\d\d$/.test(code)) {
    if (code === 'HTTP_429') return advice('rate_limit');
    if (code === 'HTTP_407') return advice('proxy_auth');
    const tip = code === 'HTTP_403' || code === 'HTTP_401' ? 'error.accessDenied'
      : code[5] === '5' ? 'targetHealth.tip.http_5xx' : 'targetHealth.tip.status';
    return 'HTTP ' + code.slice(5) + ' · ' + t(tip);
  }
  switch (code) {
    case 'HTTP_3XX': return advice('http_3xx', 'status');
    case 'HTTP_4XX': return advice('http_4xx', 'status');
    case 'HTTP_5XX': return advice('http_5xx');
    case 'DNS_ERROR': case 'DNS_TIMEOUT': case 'SOURCE_DNS_ERROR': case 'DEVICE_DNS_FAILURE':
      return advice('dns');
    case 'TLS_ERROR': case 'TLS_CERT_INVALID': case 'SOURCE_TLS_ERROR':
      return advice('tls');
    case 'TIMEOUT': case 'SOURCE_TIMEOUT': case 'TCP_TIMEOUT': case 'ReadTimeout': case 'ConnectTimeout':
    case 'TimeoutError': case 'E_GATEWAY_DEADLINE':
      return t('targetHealth.timeout') + ' · ' + t('error.connection');
    case 'UNREACHABLE': case 'TCP_REFUSED': case 'TCP_RESET': case 'HANDSHAKE_ERROR': case 'ConnectError':
      return t('error.connection');
    case 'AUTH_FAILED': case 'E_SECRET_UPSTREAM_AUTH_FAILED': case 'E_SECRET_UPSTREAM_AUTH_REQUIRED':
      return t('diag.stage.auth') + ' · ' + t('targetHealth.tip.proxy_auth');
    case 'PermissionError': case 'FileNotFoundError': case 'OperationalError':
      return t('error.storage');
    case 'BODY_TOO_LARGE': return advice('response_limit');
    case 'HASH_MISMATCH': case 'CONTENT_MISMATCH': case 'JSON_ASSERT': case 'CONTENT_TYPE':
      return advice('assertion');
    default: return '';
  }
}

// Old endpoints report fixed sentences rather than codes. Match them exactly
// and translate only trusted constants, never interpolated exception details.
const legacyServerKeys = {
  'job changed since preview': 'jobs.changed',
  'Проверка уже идёт. Сначала остановите её.': 'results.exportRunning',
  'Сначала остановите текущую операцию.': 'results.exportRunning',
  'Данные уже используются другим процессом.': 'results.exportRunning',
  'Эта папка data уже используется другим запуском.': 'results.exportRunning',
  'Сначала запустите проверку.': 'results.noneYet',
  'Активный профиль не найден. Сначала запустите проверку.': 'results.noneYet',
  'Нет опубликованного снимка экспорта.': 'results.noneYet',
  'Снимок экспорта устарел; выполните перепроверку.': 'results.exportStale',
  'Файл снимка недоступен; выполните проверку заново.': 'freshFile.failed',
  'Снимок экспорта завершился ошибкой.': 'freshFile.failed',
  'Обновите страницу приложения.': 'error.session',
  'Запрос с другого сайта отклонён.': 'error.accessDenied',
  'Неверный адрес приложения.': 'error.accessDenied',
  'Проверьте поля настроек.': 'error.input',
  'Не удалось записать настройки. Проверьте доступ к папке data.': 'error.storage',
  'Не удалось прочитать данные. Повторите после завершения операции.': 'results.exportRunning',
  'Слишком большой запрос.': 'error.limit',
  'Проверьте формат файла и сопоставление колонок.': 'imp.mappingHint',
  'Некорректный адрес прокси.': 'workspace.personal.invalidAddress',
  'Не удалось прочитать локальный denylist; обновите список.': 'report.denylistError',
  'Не удалось получить список источников с GitHub.': 'error.sourceRead',
  'Система сообщает об отключении сети. Незавершённые проверки отложены.': 'error.connection',
  'The operating system reports the network is down. Unfinished checks were deferred.': 'error.connection',
};

const legacyRussian = new Map(Object.entries(serverMessagesEn).map(([ru, en]) => [en, ru]));

function diagnosticPrefix(line) {
  const code = line.match(/^(?:(?:Ошибка(?: экспорта)?|Error|Export error|Warning|Предупреждение):\s*)?([a-zA-Z0-9_]{1,64})(?:[ :].*)?$/)?.[1];
  const advice = serverCodeText(code);
  return advice ? code + ' · ' + advice : '';
}

function serverText(text, context = {}) {
  const coded = serverCodeText(context.code);
  if (coded) return coded;
  const raw = typeof text === 'string' ? text.trim() : '';
  const trimmed = legacyRussian.get(raw) || raw;
  const direct = serverCodeText(trimmed);
  if (direct) return direct;
  const prefix = diagnosticPrefix(trimmed);
  if (prefix) return prefix;
  if (Object.hasOwn(maintenanceErrorKeys, trimmed)) return t(maintenanceErrorKeys[trimmed]);
  if (Object.hasOwn(legacyServerKeys, trimmed)) return t(legacyServerKeys[trimmed]);
  if (trimmed.startsWith('Не удалось создать резервную копию:')) {
    return t('maint.backupCreateFailed', {error:t('error.storage')});
  }
  if (/^(?:База данных занята другой операцией|Данные уже используются другим процессом)/.test(trimmed)) {
    return t('results.exportRunning');
  }
  if (/^(?:Источник:|Source:|Не удалось скачать базу|Could not download the)/.test(trimmed)) return t('error.sourceRead');
  if (Object.hasOwn(serverMessagesEn, trimmed)) {
    if (lang === 'en') return serverMessagesEn[trimmed];
    if (lang === 'ru') return trimmed;
    if (/^(?:Список|Превышен)/.test(trimmed)) return t('error.limit');
    if (/^Страны:/.test(trimmed)) return t('geo.countriesHint');
    if (/^База стран/.test(trimmed)) return t('geo.missing') + ' · ' + t('geo.hint');
    if (/^Включите источники/.test(trimmed)) return t('error.sourceRead');
    return t('error.input');
  }
  if (context.api) {
    if (context.status === 401 || context.status === 403) return t('error.accessDenied');
    if (context.status === 413) return t('error.limit');
    if (context.status === 429) return t('targetHealth.tip.rate_limit');
    if (context.status === 408 || context.status === 504) return t('error.timeout');
    return t('error.unexpected');
  }
  // Existing local guidance (for example a diagnostic action or a desktop
  // layout description) also uses serverText. Do not erase such guidance.
  if (/^(?:Ошибка(?: экспорта)?|Error|Export error|Warning|Предупреждение):/i.test(trimmed)) {
    return t('error.unexpected');
  }
  if (typeof text !== 'string' || /(?:[a-z][\w+.-]*:\/\/|\b(?:token|secret|password|authorization|api[_-]?key)\s*[:=]|(?:^|\s)(?:\/Users\/|\/home\/|[a-z]:[\\/])|^E_[A-Z_]+)/i.test(trimmed)) {
    return t('error.unexpected');
  }
  return text;
}

function serverLogLine(raw) {
  const line = raw.trim();
  if (!line) return '';
  const source = line.match(/^(?:Источник (\d+): строк (\d+), заблокировано (\d+), страниц (\d+), ошибка |Source (\d+): rows (\d+), blocked (\d+), pages (\d+), error )(.+)$/);
  if (source) {
    const [number, rows, blocked, pages] = source.slice(source[1] ? 1 : 5);
    const code = source[9];
    const reason = serverCodeText(code);
    const outcome = code === 'нет' || code === 'none' ? t('report.statusDone')
      : reason ? code + ' · ' + reason : t('error.sourceRead');
    return [t('report.source', {number}), rows + ' ' + t('sources.lines'), t('col.blocked') + ' ' + blocked,
      t('cat.pages') + ' ' + pages, outcome].join(' · ');
  }
  const pause = line.match(/^(?:Цель|Target) (\d+|\?) (?:вернула|returned) HTTP ([45]\d\d)\. (?:Незавершённые проверки отложены|Unfinished checks were deferred)\.(?: (?:Повторите не раньше чем через |Wait at least )(\d+)(?: с\.| seconds before retrying\.))?$/);
  if (pause) {
    const result = t('details.targetService', {number:pause[1]}) + ' · ' + serverCodeText('HTTP_' + pause[2]);
    return pause[3] ? result + ' ' + t('error.retryAfter', {seconds:pause[3]}) : result;
  }
  const checked = line.match(/^(?:Проверено|Checked) (\d+)\/(\d+); (?:подходят|matching) (\d+); (?:сохранено|saved) (\d+)$/);
  if (checked) return t('results.compareChecked') + ' ' + checked[1] + '/' + checked[2] + ' · '
    + t('results.comparePassed') + ' ' + checked[3] + ' · ' + t('results.compareExported') + ' ' + checked[4];
  const progress = line.match(/^(?:Проверено|Checked) (\d+)\/(\d+); (\d+(?:\.\d+)?) (?:прокси|proxies)\/(?:с|s); (?:осталось )?~(\d+(?:\.\d+)?) (?:мин|min left)$/);
  if (progress) return t('results.compareChecked') + ' ' + progress[1] + '/' + progress[2] + ' · '
    + t('monitor.speed') + ' ' + progress[3] + ' · ' + t('monitor.eta') + ' ' + t('duration.minutes', {count:progress[4]});
  const collection = line.match(/^(?:В выбранной коллекции|Selected collection has) (\d+) (?:адресов, добавлено |addresses, )(\d+)(?: added)?\.$/);
  if (collection) return t('pool.unit.endpoint') + ' ' + collection[1] + ' · ' + t('svc.state.added') + ' ' + collection[2];
  const job = line.match(/^(?:Задание|job): (job-[a-f0-9]{16})$/);
  if (job) return t('monitor.job') + ' · ' + job[1];
  const workers = line.match(/^(?:Воркеров|Workers): (\d+); (?:полный обход; профиль|full pass; profile) ([0-9a-f]{20})$/);
  if (workers) return t('check.workers') + ' ' + workers[1] + t('job.profile', {profile:workers[2]});
  const waiting = line.match(/^(?:Сохранено|Saved) (\d+)\. (?:Следующая перепроверка рабочих прокси через|Next re-check of working proxies in) (\d+(?:\.\d+)?) (?:мин|min)\.$/);
  if (waiting) return t('results.compareExported') + ' ' + waiting[1] + ' · ' + t('watch.label') + ' ' + t('duration.minutes', {count:waiting[2]});
  if (/^(?:Проверка анонимности: judge|Anonymity check: judge) /.test(line)) return t('plan.judge');
  if (/^(?:Не удалось определить внешний IP|Could not detect the external IP)/.test(line)) return t('plan.judge') + ' · ' + t('error.connection');
  if (/^(?:Остановлено\. Завершённые проверки сохранены|Stopped\. Finished checks are saved)/.test(line)) return t('phase.stopped') + ' · ' + t('monitor.callout');
  const prefix = diagnosticPrefix(line);
  if (prefix) return prefix;
  if (/^(?:Ошибка|Error|Export error|Предупреждение|Warning|Не удалось|Could not|E_)/.test(line)
      || Object.hasOwn(serverMessagesEn, line) || legacyRussian.has(line) || Object.hasOwn(legacyServerKeys, line)
      || Object.hasOwn(maintenanceErrorKeys, line)) return serverText(line, {api:true});
  return t('error.logHidden');
}

const serverLog = text => String(text).split('\n').slice(-600).map(serverLogLine).join('\n');

function applyI18n(root=document) {
  root.querySelectorAll('[data-i18n]').forEach(node => {
    if (node.classList.contains('gateway-status-badge')) {
      const isOnline = Boolean(typeof state !== 'undefined' && state && state.gateway && state.gateway.address);
      node.textContent = isOnline ? t('gateway.online') : t('gateway.offline');
      return;
    }
    const key = node.dataset.i18n;
    if (key === 'unit.ms') {
      node.textContent = lang === 'ru' ? 'мс' : 'ms';
    } else {
      node.textContent = t(key);
    }
  });
  // Only static dictionary markup is inserted here; user data never reaches this path.
  root.querySelectorAll('[data-i18n-html]').forEach(node => { node.innerHTML = t(node.dataset.i18nHtml); });
  for (const attribute of ['placeholder', 'title', 'aria-label']) {
    root.querySelectorAll(`[data-i18n-${attribute}]`).forEach(node => node.setAttribute(attribute, t(node.getAttribute(`data-i18n-${attribute}`))));
  }
}

const numeric = ['attempts', 'timeout', 'connect_timeout', 'workers', 'prefilter', 'rate', 'max_bytes', 'source_timeout', 'top', 'min_success', 'max_latency', 'want', 'watch', 'reputation-timeout'];
const profileLabel = profile => messages.en['profile.' + profile] ? t('profile.' + profile) : profile;
const fmt = n => Number(n || 0).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-US');

// Smooth count-up for headline numbers: the gauge and counters feel alive
// during scans instead of snapping between values.
function animateNumber(el, target, format) {
  if (!el) return;
  const to = Number(target) || 0;
  const from = Number(el.dataset.numValue);
  el.dataset.numValue = String(to);
  const render = v => { el.textContent = format ? format(v) : fmt(v); };
  if (!isFinite(from) || from === to) { render(to); return; }
  const start = performance.now();
  const duration = 480;
  const easeOut = t => 1 - Math.pow(1 - t, 3);
  const step = now => {
    const p = Math.min(1, (now - start) / duration);
    render(from + (to - from) * easeOut(p));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
const ms = value => t('unit.ms', {value});
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));

const animatedNumbersMap = new WeakMap();

function animateNumber(element, targetValue) {
  if (!element) return;
  const target = Math.max(0, Math.round(Number(targetValue) || 0));

  if (!animatedNumbersMap.has(element)) {
    animatedNumbersMap.set(element, target);
    element.textContent = fmt(target);
    return;
  }

  const current = animatedNumbersMap.get(element);
  if (current === target) return;

  animatedNumbersMap.set(element, target);

  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    element.textContent = fmt(target);
    return;
  }

  const start = current;
  const diff = target - start;
  const duration = Math.min(450, Math.max(160, Math.abs(diff) * 8));
  const startTime = performance.now();

  function step(now) {
    const elapsed = now - startTime;
    const progress = Math.min(1, elapsed / duration);
    const factor = 1 - Math.pow(1 - progress, 3);
    const val = Math.round(start + diff * factor);
    element.textContent = fmt(val);
    if (progress < 1) {
      requestAnimationFrame(step);
    } else {
      element.textContent = fmt(target);
    }
  }

  requestAnimationFrame(step);
}

function formatLogTerminal(text) {
  if (!text) return '';
  const lines = String(text).split('\n');
  return lines.map(line => {
    let safe = esc(line);

    // 1. Success keywords (OK, PASS, SUCCESS, no errors, matching proxies)
    safe = safe.replace(/\b(ошибка\s+нет|no\s+errors|ошибка:\s*нет|error:\s*none)\b/gi, '<span class="log-ok">$1</span>');
    safe = safe.replace(/\b(OK|PASS|SUCCESS)\b|\[(OK|PASS)\]/g, match => `<span class="log-ok">${match}</span>`);
    safe = safe.replace(/\b(подходят\s+\d+|matching\s+\d+|сохранено\s+\d+|saved\s+\d+)\b/gi, match => `<span class="log-ok">${match}</span>`);

    // 2. Error and failure keywords (ERR, ERROR, FAIL, blocked items)
    safe = safe.replace(/\b(ERR|ERROR|FAIL|FAILED)\b|\[(ERR|ERROR|FAIL)\]/g, match => `<span class="log-err">${match}</span>`);
    safe = safe.replace(/\b(ошибка|error):\s*([^\s<]+)/gi, (match, prefix, val) => {
      if (val.toLowerCase() === 'нет' || val.toLowerCase() === 'none') {
        return `<span class="log-ok">${match}</span>`;
      }
      return `<span class="log-err">${match}</span>`;
    });
    safe = safe.replace(/\b(заблокировано\s+[1-9]\d*|blocked\s+[1-9]\d*)\b/gi, match => `<span class="log-err">${match}</span>`);

    // 3. Warning keywords (WARN, WARNING)
    safe = safe.replace(/\b(WARN|WARNING)\b|\[(WARN|WARNING)\]/g, match => `<span class="log-warn">${match}</span>`);

    // 4. Progress accent highlights
    safe = safe.replace(/\b(Проверено|Checked|Источник|Source)\b/g, match => `<span class="log-accent">${match}</span>`);

    return safe;
  }).join('\n');
}

let toastHideTimer;

function toast(message, error=false) {
  if (message === null || message === undefined) return;
  const text = String(message).trim();
  if (!text) return; // NEVER show with empty text

  clearTimeout(toastTimer);
  clearTimeout(toastHideTimer);
  const node = $('toast');
  if (!node) return;

  node.classList.remove('toast-hiding');
  node.className = error ? 'error' : '';
  node.style.pointerEvents = 'none'; // Never block clicks
  node.innerHTML = `<span class="toast-icon">${error ? '✕' : '✓'}</span><span class="toast-msg">${esc(text)}</span><span class="toast-progress"></span>`;
  node.hidden = false;

  // Restart CSS animation for smooth slide down + fade
  node.style.animation = 'none';
  void node.offsetWidth;
  node.style.animation = '';

  // Errors stay longer: a user who tabbed away must still see what failed.
  toastTimer = setTimeout(() => {
    node.classList.add('toast-hiding');
    toastHideTimer = setTimeout(() => {
      node.hidden = true;
      node.classList.remove('toast-hiding');
      node.textContent = '';
    }, 240);
  }, error ? 8000 : 3500);
}

const UNCHANGED = Symbol('unchanged'); // a 304 from a conditional request: the answer is the one already on screen

// The browser supplies Origin and Fetch Metadata. Keep the grant in this
// closure only, never on a URL, in the DOM, in storage or in a cookie.
const guiFetch = (() => {
  const local = {mode: 'same-origin', credentials: 'omit', redirect: 'error'};
  const marker = {'X-Workbench-Request': 'gui'};
  let session;

  async function openSession() {
    const response = await fetch('/api/session', {
      ...local, method: 'POST', headers: marker, signal: AbortSignal.timeout(10000)
    });
    const data = response.ok && await response.json();
    if (!data.session) throw Object.assign(new Error(t('error.session')), {code: 'session_required'});
    return data.session;
  }

  return async (path, options = {}) => {
    session ??= openSession().catch(error => {
      session = null;
      throw error;
    });
    const pass = await session;
    const headers = {...options.headers, ...marker, 'X-Workbench-Session': pass};
    return fetch(path, {...options, ...local, headers});
  };
})();

const SETTINGS_FORM_WRITES = {
  '/api/settings': 'form',
  '/api/settings/import': 'import',
  '/api/sources/prune': 'form',
  '/api/sources/update': 'form',
  '/api/sources/set': 'sources',
  '/api/sources/toggle': 'sources',
  '/api/sources/select': 'sources',
  '/api/sources/remove': 'sources',
};
let settingsWritesInFlight = 0;

async function api(path, body, opts) {
  const startsScan = path === '/api/start' && body && body.action !== 'export' && body.quick_start !== true;
  const write = body === undefined ? null : startsScan ? 'form' : SETTINGS_FORM_WRITES[path];
  if (!write) return requestApi(path, body, opts);
  settingsWritesInFlight += 1;
  try {
    const result = await requestApi(path, body, opts);
    if (write === 'form') savedSettingsForm = settingsFormSnapshot(startsScan ? body.settings : body);
    if (savedSettingsForm && Array.isArray(result?.settings?.sources)) {
      savedSettingsForm.sources = result.settings.sources;
    }
    return result;
  } finally {
    settingsWritesInFlight -= 1;
  }
}

async function requestApi(path, body, opts) {
  const timeoutMs = opts && opts.timeoutMs ? opts.timeoutMs : 30000;
  const wantsEtag = Boolean(opts && 'etag' in opts); // first poll has no tag yet: null means "capture it"
  const headers = {'Content-Type': 'application/json'};
  if (wantsEtag && opts.etag) headers['If-None-Match'] = opts.etag;
  let response;
  try {
    response = await guiFetch(path, {
      method: body === undefined ? 'GET' : 'POST',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs)
    });
  } catch (error) {
    if (error && (error.name === 'TimeoutError' || error.name === 'AbortError')) throw new Error(t('error.timeout'));
    if (error instanceof TypeError) throw new Error(t('error.network'));
    if (error?.code === 'session_required') throw Object.assign(new Error(t('error.session')), {code:'session_required'});
    throw new Error(t('error.unexpected'));
  }
  if (opts?.download) return response;
  if (wantsEtag && response.status === 304) return UNCHANGED;
  let value = null;
  try { value = await response.json(); } catch (error) { value = null; }
  if (!response.ok) {
    const rawCode = value?.code ?? value?.error?.code;
    const code = typeof rawCode === 'string' && /^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(rawCode) ? rawCode : '';
    const message = code === 'session_required' ? t('error.session')
      : serverText(value?.error, {api:true, code, status:response.status});
    const line = path === '/api/import/preview' && Number.isSafeInteger(value?.line) && value.line > 0 && value.line <= 1000000
      ? t('fix.first', {line:value.line}) + ' · ' : '';
    const error = new Error(line + message);
    error.status = response.status;
    if (code) error.code = code;
    if (error.code === 'invalid_plan') {
      const fields = ['targets','attempts','timeout','connect_timeout','max_bytes','min_success','fail_fast',
        'min_anonymity','anonymity','request_profile','url','method','statuses','headers','contains','sha256','name'];
      error.target = Number.isInteger(value.target) && value.target >= 0 && value.target < 20 ? value.target : null;
      error.field = fields.includes(value.field) ? value.field : null;
    }
    throw error;
  }
  return wantsEtag ? {value, etag: response.headers.get('ETag') || ''} : value;
}

function showTab(name) {
  const fromKeyboard = document.activeElement?.matches?.(':focus-visible');
  // Record the departure before switching pages so the browser can restore scroll.
  if (tabFromLocation() !== name) history.pushState(null, '', '#' + name);
  else if (window.location.hash !== '#' + name) history.replaceState(null, '', '#' + name);
  renderTab(name);
  if (fromKeyboard) {
    const title = $('page-' + name)?.querySelector('h1');
    if (title) {
      title.tabIndex = -1;
      title.focus({preventScroll: true});
    }
  }
  window.scrollTo({top: 0, behavior: 'instant'});
}

function tabFromLocation() {
  const name = window.location.hash.slice(1);
  return Array.from(document.querySelectorAll('.nav')).some(node => node.dataset.tab === name) ? name : 'scan';
}

function restoreTabFromLocation() {
  const name = tabFromLocation();
  if (name !== currentTab) renderTab(name);
}

function renderTab(name) {
  if (name !== currentTab) {
    document.querySelectorAll('dialog[open]').forEach(dialog => dialog.close());
  }
  currentTab = name;
  document.querySelectorAll('.page').forEach(node => {
    node.classList.toggle('active', node.id === 'page-' + name);
  });
  document.querySelectorAll('.nav').forEach(node => {
    const active = node.dataset.tab === name;
    node.classList.toggle('active', active);
    if (active) node.setAttribute('aria-current', 'page');
    else node.removeAttribute('aria-current');
  });
  const activePage = document.getElementById('page-' + name);
  if (activePage) {
    activePage.classList.remove('panel-enter');
    void activePage.offsetWidth;
    activePage.classList.add('panel-enter');
  }
  const label = $('page-label');
  if (label) label.textContent = t('nav.' + name) || name;
  if (name === 'results') loadResults();
  if (name === 'sources' && typeof reloadCatalog === 'function') reloadCatalog();
  if (name === 'pools') {
    if (typeof loadPools === 'function') loadPools();
    if (typeof loadSchedules === 'function') loadSchedules();
    if (typeof loadJobs === 'function') loadJobs();
    if (typeof loadGatewayOptions === 'function') loadGatewayOptions();
  }
  if (name === 'help') {
    if (typeof loadDiagnostics === 'function') loadDiagnostics();
    if (typeof loadDesktop === 'function') loadDesktop();
    if ($('restore-backup')) loadBackups();
  }
  if (name === 'keys' && typeof loadKeys === 'function') loadKeys();
  document.dispatchEvent?.(new Event('pwb:tab'));
}

function toolSearchText(value) {
  return value.normalize('NFKD').toLocaleLowerCase(lang).replace(/\p{M}/gu, '');
}

function toolSearchScore(entry, terms) {
  const heading = toolSearchText(entry.title);
  const labels = toolSearchText([entry.title, entry.page, ...entry.aliases].join(' '));
  const matches = term => {
    // Match common Cyrillic case endings when section and button labels differ.
    const stem = term.replace(/^([а-я]{4,}?)(?:ая|яя|ую|юю|ый|ие|ые|ой|ей|[аяиюыо])$/u, '$1');
    return labels.includes(term) || labels.includes(stem);
  };
  if (!terms.every(matches)) return 0;
  if (heading === terms.join(' ')) return 4;
  if (terms.every(term => heading.includes(term))) return 3;
  return entry.overview ? 2 : 1;
}

function findToolDestinations() {
  const entries = [];
  for (const nav of document.querySelectorAll('.nav[data-tab]')) {
    const tab = nav.dataset.tab;
    const page = t('nav.' + tab);
    for (const target of $('page-' + tab).querySelectorAll('h1, h2, h3, summary, [data-tool-destination]')) {
      const hidden = target.closest('[hidden], .hidden, [data-tool-exclude]');
      if (hidden && !hidden.hasAttribute('data-mode-hidden')) continue;
      const key = target.dataset.i18n || target.dataset.i18nAriaLabel || target.querySelector('[data-i18n]')?.dataset.i18n;
      if (!key) continue;
      const aliases = (target.dataset.toolAliases || '').split(/\s+/).filter(Boolean).map(key => t(key));
      entries.push({tab, page, title: t(key), target, aliases, overview: target.matches('h1')});
    }
  }
  return entries;
}

function setupToolFinder() {
  const dialog = $('tool-finder');
  const opener = $('open-tool-finder');
  const close = $('close-tool-finder');
  const query = $('tool-finder-query');
  const results = $('tool-finder-results');
  const empty = $('tool-finder-empty');
  let entries = [];
  let returnFocus;

  function openDestination(entry) {
    if (!document.dispatchEvent(new CustomEvent('pwb:tool', {detail: entry, cancelable: true}))) return;
    returnFocus = null;
    dialog.close();
    showTab(entry.tab);
    for (let details = entry.target.closest('details'); details; details = details.parentElement.closest('details')) {
      details.open = true;
    }
    if (!entry.target.matches('summary, button, select, [tabindex]')) entry.target.tabIndex = -1;
    entry.target.focus({preventScroll: true});
    entry.target.scrollIntoView({block: 'center', behavior: 'instant'});
  }

  function renderMatches() {
    const terms = toolSearchText(query.value).match(/[\p{L}\p{N}]+/gu) || [];
    const matches = terms.length
      ? entries.map(entry => ({entry, score: toolSearchScore(entry, terms)}))
        .filter(match => match.score).sort((a, b) => b.score - a.score).map(match => match.entry)
      : entries.filter(entry => entry.overview);
    results.replaceChildren(...matches.map(entry => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'lang-menu-item';
      const title = document.createElement('span');
      title.textContent = entry.title;
      button.append(title);
      if (entry.page !== entry.title) {
        const page = document.createElement('small');
        page.className = 'lang-menu-code';
        page.textContent = entry.page;
        button.append(page);
      }
      button.onclick = () => openDestination(entry);
      return button;
    }));
    empty.hidden = matches.length > 0;
    results.scrollTop = 0;
  }

  function open(from) {
    if (dialog.open || document.querySelector('dialog[open]')) return;
    returnFocus = from;
    entries = findToolDestinations();
    query.value = '';
    renderMatches();
    dialog.showModal();
    query.focus();
  }

  opener.onclick = () => open(opener);
  close.onclick = () => dialog.close();
  dialog.addEventListener('close', () => {
    if (returnFocus?.isConnected) returnFocus.focus({preventScroll: true});
    returnFocus = null;
  });
  query.addEventListener('input', renderMatches);
  dialog.addEventListener('keydown', event => {
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === 'Tab') {
      const last = results.lastElementChild || query;
      if (event.target === (event.shiftKey ? close : last)) {
        event.preventDefault();
        (event.shiftKey ? last : close).focus();
      }
      return;
    }
    if (event.shiftKey) return;
    if (event.target === query && event.key === 'Enter' && results.firstElementChild) {
      event.preventDefault();
      results.firstElementChild.click();
    }
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    let next;
    if (event.target === query) {
      next = event.key === 'ArrowDown' ? results.firstElementChild : results.lastElementChild;
    } else if (event.target.parentElement === results) {
      next = (event.key === 'ArrowDown' ? event.target.nextElementSibling : event.target.previousElementSibling) || query;
    }
    if (next) {
      event.preventDefault();
      next.focus();
    }
  });
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey || !(event.ctrlKey || event.metaKey)) return;
    if (event.code !== 'KeyK' && event.key.toLowerCase() !== 'k') return;
    if (document.querySelector('dialog[open]:not(#tool-finder)')) return;
    event.preventDefault();
    open(document.activeElement);
  });
}

window.addEventListener('popstate', restoreTabFromLocation);
window.addEventListener('hashchange', restoreTabFromLocation);

document.querySelectorAll('[data-tab]').forEach(node => node.onclick = () => showTab(node.dataset.tab));
document.querySelectorAll('[data-go]').forEach(node => {
  const activate = () => showTab(node.dataset.go);
  node.onclick = activate;
  if (node.getAttribute('role') === 'button') {
    node.onkeydown = event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        activate();
      }
    };
  }
});

// Final URLs only: redirects are not followed. Each check proves the service answers through the proxy.
const TARGET_PRESETS = [
  {name:'Google', url:'https://www.google.com/generate_204', statuses:[204]},
  {name:'YouTube', url:'https://www.youtube.com/generate_204', statuses:[204]},
  {name:'Telegram', url:'https://telegram.org/', statuses:[200], contains:'Telegram'},
  {name:'Discord', url:'https://discord.com/api/v10/gateway', statuses:[200], contains:'gateway.discord.gg'},
  {name:'Instagram', url:'https://www.instagram.com/', statuses:[200], contains:'Instagram'},
  {name:'OpenAI API', url:'https://api.openai.com/v1/models', statuses:[401], contains:'invalid_request_error'},
  {name:'GitHub', url:'https://github.com/', statuses:[200], contains:'GitHub'},
  {name:'Wikipedia', url:'https://www.wikipedia.org/', statuses:[200], contains:'Wikipedia'},
  {name:'Cloudflare', url:'https://www.cloudflare.com/cdn-cgi/trace', statuses:[200], contains:'ip='}
];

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
      iconSpan.textContent = isActive ? '✓' : '＋';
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

function fillPresets() {
  const select = $('target-preset');
  if (select) {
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

  const TARGET_ICONS = {
    'Google': '🔍',
    'YouTube': '🎬',
    'Telegram': '✈️',
    'Discord': '💬',
    'Instagram': '📷',
    'OpenAI API': '🤖',
    'GitHub': '🐙',
    'Wikipedia': '📖',
    'Cloudflare': '☁️'
  };

  const chipsContainer = $('quick-services-chips');
  if (chipsContainer) {
    chipsContainer.replaceChildren();
    TARGET_PRESETS.forEach(preset => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'quick-service-chip';
      btn.dataset.presetName = preset.name;
      const sEmoji = TARGET_ICONS[preset.name] || '🌐';
      btn.innerHTML = `<span class="service-chip-icon">＋</span> <span class="service-chip-emoji">${sEmoji}</span> <span class="service-chip-name">${esc(preset.name)}</span>`;
      btn.onclick = (e) => {
        e.preventDefault();
        togglePresetTarget(preset);
      };
      chipsContainer.appendChild(btn);
    });
    syncQuickServiceChips();
  }
}
fillPresets();

// ============================================================================
// Countries Database & Smart Country Combobox
// ============================================================================

const COUNTRIES_LIST = [
  {code: 'US', nameEn: 'United States', nameRu: 'США', popular: true, region: 'na'},
  {code: 'DE', nameEn: 'Germany', nameRu: 'Германия', popular: true, region: 'eu'},
  {code: 'NL', nameEn: 'Netherlands', nameRu: 'Нидерланды', popular: true, region: 'eu'},
  {code: 'GB', nameEn: 'United Kingdom', nameRu: 'Великобритания', popular: true, region: 'eu'},
  {code: 'FR', nameEn: 'France', nameRu: 'Франция', popular: true, region: 'eu'},
  {code: 'RU', nameEn: 'Russia', nameRu: 'Россия', popular: true, region: 'cis'},
  {code: 'PL', nameEn: 'Poland', nameRu: 'Польша', popular: true, region: 'eu'},
  {code: 'UA', nameEn: 'Ukraine', nameRu: 'Украина', popular: true, region: 'cis'},
  {code: 'KZ', nameEn: 'Kazakhstan', nameRu: 'Казахстан', popular: true, region: 'cis'},
  {code: 'JP', nameEn: 'Japan', nameRu: 'Япония', popular: true, region: 'asia'},
  {code: 'SG', nameEn: 'Singapore', nameRu: 'Сингапур', popular: true, region: 'asia'},
  {code: 'CA', nameEn: 'Canada', nameRu: 'Канада', popular: true, region: 'na'},
  {code: 'CH', nameEn: 'Switzerland', nameRu: 'Швейцария', popular: true, region: 'eu'},
  {code: 'SE', nameEn: 'Sweden', nameRu: 'Швеция', popular: true, region: 'eu'},
  {code: 'FI', nameEn: 'Finland', nameRu: 'Финляндия', popular: true, region: 'eu'},
  {code: 'NO', nameEn: 'Norway', nameRu: 'Норвегия', popular: true, region: 'eu'},
  {code: 'IT', nameEn: 'Italy', nameRu: 'Италия', popular: true, region: 'eu'},
  {code: 'ES', nameEn: 'Spain', nameRu: 'Испания', popular: true, region: 'eu'},
  {code: 'TR', nameEn: 'Turkey', nameRu: 'Турция', popular: true, region: 'asia'},
  {code: 'KR', nameEn: 'South Korea', nameRu: 'Южная Корея', popular: true, region: 'asia'},
  {code: 'HK', nameEn: 'Hong Kong', nameRu: 'Гонконг', popular: true, region: 'asia'},
  {code: 'TW', nameEn: 'Taiwan', nameRu: 'Тайвань', popular: false, region: 'asia'},
  {code: 'IN', nameEn: 'India', nameRu: 'Индия', popular: true, region: 'asia'},
  {code: 'BR', nameEn: 'Brazil', nameRu: 'Бразилия', popular: true, region: 'sa'},
  {code: 'AU', nameEn: 'Australia', nameRu: 'Австралия', popular: false, region: 'other'},
  {code: 'AT', nameEn: 'Austria', nameRu: 'Австрия', popular: false, region: 'eu'},
  {code: 'BE', nameEn: 'Belgium', nameRu: 'Бельгия', popular: false, region: 'eu'},
  {code: 'CZ', nameEn: 'Czech Republic', nameRu: 'Чехия', popular: false, region: 'eu'},
  {code: 'RO', nameEn: 'Romania', nameRu: 'Румыния', popular: false, region: 'eu'},
  {code: 'BG', nameEn: 'Bulgaria', nameRu: 'Болгария', popular: false, region: 'eu'},
  {code: 'DK', nameEn: 'Denmark', nameRu: 'Дания', popular: false, region: 'eu'},
  {code: 'IE', nameEn: 'Ireland', nameRu: 'Ирландия', popular: false, region: 'eu'},
  {code: 'PT', nameEn: 'Portugal', nameRu: 'Португалия', popular: false, region: 'eu'},
  {code: 'GR', nameEn: 'Greece', nameRu: 'Греция', popular: false, region: 'eu'},
  {code: 'HU', nameEn: 'Hungary', nameRu: 'Венгрия', popular: false, region: 'eu'},
  {code: 'SK', nameEn: 'Slovakia', nameRu: 'Словакия', popular: false, region: 'eu'},
  {code: 'EE', nameEn: 'Estonia', nameRu: 'Эстония', popular: false, region: 'eu'},
  {code: 'LV', nameEn: 'Latvia', nameRu: 'Латвия', popular: false, region: 'eu'},
  {code: 'LT', nameEn: 'Lithuania', nameRu: 'Литва', popular: false, region: 'eu'},
  {code: 'CY', nameEn: 'Cyprus', nameRu: 'Кипр', popular: false, region: 'eu'},
  {code: 'IL', nameEn: 'Israel', nameRu: 'Израиль', popular: false, region: 'asia'},
  {code: 'AE', nameEn: 'United Arab Emirates', nameRu: 'ОАЭ', popular: false, region: 'asia'},
  {code: 'TH', nameEn: 'Thailand', nameRu: 'Таиланд', popular: false, region: 'asia'},
  {code: 'VN', nameEn: 'Vietnam', nameRu: 'Вьетнам', popular: false, region: 'asia'},
  {code: 'ID', nameEn: 'Indonesia', nameRu: 'Индонезия', popular: false, region: 'asia'},
  {code: 'MY', nameEn: 'Malaysia', nameRu: 'Малайзия', popular: false, region: 'asia'},
  {code: 'CN', nameEn: 'China', nameRu: 'Китай', popular: false, region: 'asia'},
  {code: 'AR', nameEn: 'Argentina', nameRu: 'Аргентина', popular: false, region: 'sa'},
  {code: 'MX', nameEn: 'Mexico', nameRu: 'Мексика', popular: false, region: 'na'},
  {code: 'CL', nameEn: 'Chile', nameRu: 'Чили', popular: false, region: 'sa'},
  {code: 'CO', nameEn: 'Colombia', nameRu: 'Колумбия', popular: false, region: 'sa'},
  {code: 'ZA', nameEn: 'South Africa', nameRu: 'ЮАР', popular: false, region: 'other'},
  {code: 'EG', nameEn: 'Egypt', nameRu: 'Египет', popular: false, region: 'other'},
  {code: 'BY', nameEn: 'Belarus', nameRu: 'Беларусь', popular: false, region: 'cis'},
  {code: 'GE', nameEn: 'Georgia', nameRu: 'Грузия', popular: false, region: 'cis'},
  {code: 'AM', nameEn: 'Armenia', nameRu: 'Армения', popular: false, region: 'cis'},
  {code: 'AZ', nameEn: 'Azerbaijan', nameRu: 'Азербайджан', popular: false, region: 'cis'},
  {code: 'UZ', nameEn: 'Uzbekistan', nameRu: 'Узбекистан', popular: false, region: 'cis'},
  {code: 'MD', nameEn: 'Moldova', nameRu: 'Молдова', popular: false, region: 'cis'},
  {code: 'RS', nameEn: 'Serbia', nameRu: 'Сербия', popular: false, region: 'eu'},
  {code: 'HR', nameEn: 'Croatia', nameRu: 'Хорватия', popular: false, region: 'eu'},
  {code: 'IS', nameEn: 'Iceland', nameRu: 'Исландия', popular: false, region: 'eu'},
  {code: 'LU', nameEn: 'Luxembourg', nameRu: 'Люксембург', popular: false, region: 'eu'},
  {code: 'NZ', nameEn: 'New Zealand', nameRu: 'Новая Зеландия', popular: false, region: 'other'}
];

const COUNTRIES_BY_CODE = new Map(COUNTRIES_LIST.map(c => [c.code, c]));

const REGION_PRESETS = {
  top: ['US', 'DE', 'NL', 'GB', 'FR'],
  eu: ['DE', 'NL', 'FR', 'GB', 'PL', 'SE', 'CH', 'IT', 'ES', 'FI', 'AT', 'CZ'],
  na: ['US', 'CA'],
  asia: ['JP', 'SG', 'KR', 'HK', 'IN', 'TW'],
  cis: ['RU', 'KZ', 'BY', 'AM', 'GE', 'UZ']
};

function getCountryFlag(code) {
  if (!code || typeof code !== 'string' || code.length !== 2) return '🌐';
  const c = code.toUpperCase();
  if (!/^[A-Z]{2}$/.test(c)) return '🌐';
  return String.fromCodePoint(...[...c].map(ch => 127397 + ch.charCodeAt(0)));
}

function getCountryName(code) {
  const item = COUNTRIES_BY_CODE.get(code.toUpperCase());
  if (item) return lang === 'ru' ? item.nameRu : item.nameEn;
  return code.toUpperCase();
}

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
      this.typeaheadInput.placeholder = hasItems ? t('geo.typeMore') : t('geo.inputPlaceholder');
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
    const row = document.createElement('div');
    const isSelected = this.selected.has(c.code);
    row.className = `country-item ${isSelected ? 'selected' : ''}`;
    const flag = getCountryFlag(c.code);
    const name = lang === 'ru' ? c.nameRu : c.nameEn;
    const secondaryName = lang === 'ru' ? c.nameEn : c.nameRu;

    row.innerHTML = `
      <div class="country-checkbox ${isSelected ? 'checked' : ''}">
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
      </div>
      <span class="country-flag">${flag}</span>
      <div class="country-info">
        <span class="country-name">${esc(name)}</span>
        <span class="country-secondary">${esc(secondaryName)}</span>
      </div>
      <span class="country-code-pill">${c.code}</span>
    `;

    row.setAttribute('role', 'option');
    row.setAttribute('aria-selected', String(isSelected));
    row.tabIndex = -1;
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

let countriesComboboxInstance = null;
let resultCountryComboboxInstance = null;

function setupCountryComboboxes() {
  const c1 = $('countries-combobox-wrap') || $('countries-combobox');
  if (c1 && !countriesComboboxInstance) {
    try {
      countriesComboboxInstance = new SmartCountryCombobox(c1, 'countries', 'countries-count-badge');
    } catch (e) {
      console.error('Failed to init countries combobox', e);
    }
  }
  const c2 = $('result-country-combobox-wrap') || $('result-country-combobox');
  if (c2 && !resultCountryComboboxInstance) {
    try {
      resultCountryComboboxInstance = new SmartCountryCombobox(c2, 'result-country', 'result-countries-count-badge');
    } catch (e) {
      console.error('Failed to init result-country combobox', e);
    }
  }

  document.querySelectorAll('.region-chip-btn').forEach(btn => {
    if (!btn) return;
    btn.onclick = (e) => {
      e.preventDefault();
      const parent = btn.closest('[data-for-country]');
      const targetId = parent ? parent.dataset.forCountry : 'countries';
      const inst = targetId === 'result-country' ? resultCountryComboboxInstance : countriesComboboxInstance;
      if (inst) {
        inst.toggleRegion(btn.dataset.region);
      }
    };
  });
}

function setupFieldPresetChips() {
  document.querySelectorAll('.field-preset-chips[data-for]').forEach(container => {
    if (!container) return;
    const targetId = container.dataset.for;
    const input = $(targetId);
    if (!input) return;

    container.querySelectorAll('.preset-chip').forEach(chip => {
      if (!chip) return;
      chip.onclick = (e) => {
        e.preventDefault();
        input.value = chip.dataset.val;
        input.dispatchEvent(new Event('input', {bubbles: true}));
        input.dispatchEvent(new Event('change', {bubbles: true}));
        syncPresetChipsForInput(input, container);
      };
    });

    input.addEventListener('input', () => syncPresetChipsForInput(input, container));
    input.addEventListener('change', () => syncPresetChipsForInput(input, container));
    syncPresetChipsForInput(input, container);
  });

  document.querySelectorAll('.field-preset-chips[data-for-url]').forEach(container => {
    if (!container) return;
    const targetId = container.dataset.forUrl;
    const input = $(targetId);
    if (!input) return;

    container.querySelectorAll('.url-preset-btn').forEach(btn => {
      if (!btn) return;
      btn.onclick = (e) => {
        e.preventDefault();
        input.value = btn.dataset.url;
        input.dispatchEvent(new Event('input', {bubbles: true}));
        input.dispatchEvent(new Event('change', {bubbles: true}));
      };
    });
  });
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

function addTarget(target={}) {
  const targetsContainer = $('targets');
  if (!targetsContainer) return;
  if (targetsContainer.children.length >= 20) {
    toast(t('error.maxTargets'), true);
    return;
  }
  const node = document.createElement('div');
  node.className = 'target';
  const text = key => `data-i18n="${key}">${esc(t(key))}`;
  const attr = (name, key) => `${name}="${esc(t(key))}" data-i18n-${name}="${key}"`;
  const initialMethod = (target.method || 'GET').toUpperCase();

  let proto = 'https://';
  let cleanUrl = String(target.url || '').trim();
  if (/^https:\/\//i.test(cleanUrl)) {
    proto = 'https://';
    cleanUrl = cleanUrl.replace(/^https:\/\//i, '');
  } else if (/^http:\/\//i.test(cleanUrl)) {
    proto = 'http://';
    cleanUrl = cleanUrl.replace(/^http:\/\//i, '');
  }

  const sName = (target.name || '').toLowerCase();
  let sIcon = '🌐';
  if (sName.includes('youtube')) sIcon = '🎬';
  else if (sName.includes('telegram')) sIcon = '✈️';
  else if (sName.includes('google')) sIcon = '🔍';
  else if (sName.includes('discord')) sIcon = '💬';
  else if (sName.includes('github')) sIcon = '🐙';
  else if (sName.includes('cloudflare')) sIcon = '☁️';
  else if (sName.includes('instagram')) sIcon = '📷';
  else if (sName.includes('wiki')) sIcon = '📖';
  else if (sName.includes('openai')) sIcon = '🤖';

  node.innerHTML = `
    <div class="target-main-row">
      <span class="target-icon" title="${esc(target.name || 'Service')}">${sIcon}</span>
      <input data-field="name" class="target-name-input" ${attr('aria-label', 'target.name')} ${attr('placeholder', 'target.name')} value="${esc(target.name || t('target.defaultName'))}" title="${esc(t('target.name'))}">
      
      <div class="target-url-group">
        <select data-field="protocol" class="target-proto-select" title="${esc(t('target.protocol'))}" aria-label="${esc(t('target.protocol'))}">
          <option value="https://"${proto === 'https://' ? ' selected' : ''}>https://</option>
          <option value="http://"${proto === 'http://' ? ' selected' : ''}>http://</option>
        </select>
        <input data-field="url" ${attr('aria-label', 'target.url')} class="mono-input target-url-input" type="text" placeholder="domain.com/path" value="${esc(cleanUrl)}">
      </div>

      <div class="target-col-method" title="${esc(t('target.method'))}">
        <select data-field="method" class="target-method-select" title="${esc(t('target.method'))}" aria-label="${esc(t('target.method'))}">
          <option value="GET"${initialMethod === 'GET' ? ' selected' : ''}>GET</option>
          <option value="HEAD"${initialMethod === 'HEAD' ? ' selected' : ''}>HEAD</option>
        </select>
      </div>

      <div class="target-col-status" title="${esc(t('target.statuses'))}">
        <span class="target-status-label">HTTP</span>
        <input data-field="statuses" ${attr('aria-label', 'target.statuses')} type="text" class="mono-input target-status-input" ${attr('placeholder', 'target.statusesPlaceholder')} value="${esc(target.statuses ? (target.statuses.length === 100 && target.statuses.every((code,i) => code === 200+i) ? '200-299' : target.statuses.join(', ')) : '200')}">
      </div>

      <div class="target-col-actions">
        <button type="button" class="target-btn-advanced" data-toggle-advanced aria-expanded="false" ${attr('aria-label', 'target.advanced')} ${attr('title', 'target.advanced')}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
        </button>
        <button type="button" data-remove class="target-remove-btn" ${attr('title', 'target.remove')} ${attr('aria-label', 'target.remove')}>
          <svg class="target-remove-icon icon-trash" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="3 6 5 6 21 6"></polyline>
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
            <line x1="10" y1="11" x2="10" y2="17"></line>
            <line x1="14" y1="11" x2="14" y2="17"></line>
          </svg>
        </button>
      </div>
    </div>

    <div class="target-advanced-drawer hidden">
      <div class="target-drawer-grid">
        <label class="drawer-field">
          <span ${text('target.contains')}</span>
          <input data-field="contains" class="mono-input" ${attr('placeholder', 'target.containsPlaceholder')} value="${esc(target.contains || '')}">
        </label>
        <label class="drawer-field">
          <span ${text('target.sha256')}</span>
          <input data-field="sha256" class="mono-input" value="${esc(target.sha256 || '')}" ${attr('placeholder', 'target.sha256Placeholder')}>
        </label>
        <label class="drawer-field drawer-field-full">
          <span ${text('target.headers')}</span>
          <textarea data-field="headers" rows="1" spellcheck="false" class="mono-textarea" placeholder="{}">${esc(JSON.stringify(target.headers || {}))}</textarea>
        </label>
      </div>
    </div>`;

  node.dataset.presetName = target.name || '';
  node.dataset.targetUrl = target.url || '';

  const advBtn = node.querySelector('[data-toggle-advanced]');
  const drawer = node.querySelector('.target-advanced-drawer');
  if (advBtn && drawer) {
    advBtn.onclick = () => {
      drawer.classList.toggle('hidden');
      advBtn.classList.toggle('active', !drawer.classList.contains('hidden'));
      advBtn.setAttribute('aria-expanded', String(!drawer.classList.contains('hidden')));
    };
    // Keep target card compact by default!
    const hasCustomRules = Boolean(target.contains || target.sha256 || (target.headers && Object.keys(target.headers).length));
    if (hasCustomRules) {
      advBtn.classList.add('has-rules');
    }
  }

  const protoSelect = node.querySelector('[data-field="protocol"]');
  const urlInput = node.querySelector('[data-field="url"]');

  if (urlInput) {
    urlInput.oninput = () => {
      let v = urlInput.value.trim();
      if (/^https:\/\//i.test(v)) {
        if (protoSelect) protoSelect.value = 'https://';
        urlInput.value = v.replace(/^https:\/\//i, '');
      } else if (/^http:\/\//i.test(v)) {
        if (protoSelect) protoSelect.value = 'http://';
        urlInput.value = v.replace(/^http:\/\//i, '');
      }
      syncQuickServiceChips();
    };
  }

  const nameInput = node.querySelector('[data-field="name"]');
  if (nameInput) {
    nameInput.oninput = () => {
      syncQuickServiceChips();
    };
  }

  const removeBtn = node.querySelector('[data-remove]');
  if (removeBtn) {
    removeBtn.onclick = () => {
      const container = $('targets');
      if (!container) return;
      if (container.children.length <= 1) {
        toast(t('error.needTarget'), true);
        return;
      }
      node.classList.add('removing');
      setTimeout(() => {
        if (node.parentNode) node.remove();
        syncQuickServiceChips();
      }, 150);
    };
  }
  targetsContainer.appendChild(node);
  syncQuickServiceChips();
}

function statuses(raw, onRepeat) {
  const values = new Set();
  for (const part of raw.split(',')) {
    const match = part.trim().match(/^(\d{3})(?:\s*-\s*(\d{3}))?$/);
    if (!match) throw new Error(t('error.statusFormat'));
    const first = Number(match[1]);
    const last = Number(match[2] || match[1]);
    if (first < 100 || last > 599 || last < first) throw new Error(t('error.statusRange'));
    for (let code = first; code <= last; code += 1) {
      if (values.has(code)) onRepeat?.();
      values.add(code);
    }
  }
  return [...values];
}

function zones() {
  const el = $('dnsbl-zones');
  return el ? el.value.split(/[\s,]+/).map(value => value.trim()).filter(Boolean) : [];
}

function speedBudgetText(bytes, members, mayGrow, enabled, timeout, deadline) {
  if (!Number.isSafeInteger(bytes) || bytes < 10000 || bytes > 200000000) return t('speed.capRange');
  const known = Number.isSafeInteger(members) && members > 0;
  const lines = enabled ? [] : [t('speed.off')];
  lines.push(t('speed.volume', {bytes:fmt(bytes)}));
  // Neither the stop goal nor the previous run's candidate count is a queue
  // limit. Quote the current collection as a scenario, not a prediction.
  const count = known ? members : 100;
  const mb = Math.ceil(count * bytes / 1000) / 1000;
  lines.push(t(known ? 'speed.collection' : 'speed.example', {count:fmt(count), mb:fmt(mb)}));
  lines.push(t(known && !mayGrow ? 'speed.pending' : 'speed.unknown'));
  if (Number.isFinite(timeout) && timeout > 0) lines.push(t('speed.readTimeout', {seconds:fmt(timeout)}));
  if (Number.isFinite(deadline) && deadline > 0) lines.push(t('speed.deadline', {seconds:fmt(deadline)}));
  if (bytes < 1048576) lines.push(t('speed.tooSmall'));
  return lines.join(' ');
}

function updateSpeedBudget() {
  const note = $('speedtest-budget');
  if (!note) return;
  const selected = $('collection-scope')?.value;
  const item = collectionsState.items.find(entry => selected ? entry.id === selected : entry.kind === 'public');
  const mayGrow = $('use_sources')?.checked || Boolean($('proxies')?.value.trim());
  note.textContent = speedBudgetText(Number($('speedtest-bytes').value), item?.members, mayGrow,
                                    Boolean($('speedtest-url').value.trim()), Number($('timeout')?.value),
                                    Number($('speedtest-timeout')?.value));
}

function getSettings({collectOnly=false}={}) {
  const copy = {...settings};
  const val = (id, fallback='') => {
    const el = $(id);
    return el ? el.value : fallback;
  };
  const checked = id => {
    const el = $(id);
    return el ? el.checked : false;
  };

  for (const key of numeric) {
    const el = $(key);
    if (el) copy[key.replace('-', '_')] = Number(el.value);
  }
  copy.sort = val('sort', copy.sort || 'recommended');
  copy.use_sources = checked('use_sources');
  copy.detect_protocols = checked('detect_protocols');
  copy.exclude_hosting = checked('exclude_hosting');
  copy.sources = val('sources').split('\n').map(value => value.trim()).filter(Boolean);
  copy.sources_edited = JSON.stringify(copy.sources) !== JSON.stringify(settings.sources || []);
  copy.proxies = val('proxies');
  copy.denylist = val('denylist');
  copy.request_profile = val('request-profile', 'workbench');
  copy.anonymity = {judge_url: val('judge-url').trim()};
  copy.speedtest = {url: val('speedtest-url').trim(),
    max_bytes: Number(val('speedtest-bytes', settings.speedtest?.max_bytes ?? 5000000))};
  const speedTimeout = val('speedtest-timeout', settings.speedtest?.timeout_s ?? '');
  if (speedTimeout !== '') copy.speedtest.timeout_s = Number(speedTimeout);
  copy.min_anonymity = val('min_anonymity', 'any');
  copy.protocol = val('protocol', 'all');
  copy.countries = val('countries');
  copy.fail_fast = checked('fail_fast');
  // F02: the scope of a check is one collection id, empty for the public base.
  copy.collection = val('collection-scope', copy.collection || '');
  const zoneValues = zones();
  copy.reputation = {
    local_enabled: checked('local-denylist-enabled'),
    dnsbl_enabled: checked('dnsbl-enabled') && zoneValues.length > 0,
    dnsbl_zones: zoneValues,
    timeout: Number(val('reputation-timeout', 2.5)),
    strict: checked('strict-clean')
  };
  const targetsWrap = $('targets');
  copy.targets = collectOnly ? (settings.targets || []) : targetsWrap ? [...targetsWrap.children].map(node => {
    return readFormTarget(node);
  }) : [];
  return copy;
}

function formTargets(repeats = null) {
  const targets = $('targets');
  if (!targets) return [];
  return [...targets.children].map((node,index) => readFormTarget(node,index,repeats));
}

function readFormTarget(node, index = null, repeats = null) {
  const value = key => node.querySelector(`[data-field="${key}"]`)?.value.trim() || '';
  const invalid = (key,field) => Object.assign(new Error(t(key)),{code:'invalid_plan',target:index,field});
  let headers;
  try { headers = JSON.parse(value('headers') || '{}'); }
  catch { throw invalid('error.headersJson','headers'); }
  let url = value('url');
  if (!url) throw invalid('error.urlRequired','url');
  if (!/^https?:\/\//i.test(url)) url = (value('protocol') || 'https://') + url;
  let codes;
  try {
    codes = statuses(value('statuses'), () => repeats?.add(index));
  } catch (error) {
    throw Object.assign(error,{code:'invalid_plan',target:index,field:'statuses'});
  }
  return {name:value('name'),url,method:value('method') || 'GET',statuses:codes,
    contains:value('contains') || null,sha256:value('sha256') || null,headers};
}

// Read only controls that define a service check. Large pasted lists and
// private source settings need not even be copied to inspect a draft.
function checkPlanInput(repeats) {
  const input = {
    targets:formTargets(repeats),fail_fast:$('fail_fast').checked,
    request_profile:$('request-profile').value,min_anonymity:$('min_anonymity').value,
    anonymity:{judge_url:$('judge-url').value.trim()}
  };
  for (const key of ['attempts','min_success','timeout','connect_timeout','max_bytes']) {
    const value = $(key).value.trim();
    input[key] = value ? Number(value) : null;
  }
  return input;
}

function setupCheckPlan() {
  const dialog = $('check-plan');
  if (!dialog) return;
  const status = $('plan-status'), list = $('plan-issues'), body = $('plan-body');
  const retry = $('plan-retry'), summary = $('plan-summary'), services = $('plan-services');
  const fields = {head_body:'method',contains_limit:'contains',bodyless_status:'statuses',
    duplicate_target:'url',url_fragment:'url',repeated_status:'statuses',
    connect_capped:'connect_timeout',missing_judge:'anonymity'};
  const labels = {name:'target.name',url:'target.url',method:'target.method',statuses:'target.statuses',
    headers:'target.headers',contains:'target.contains',sha256:'target.sha256',targets:'targets.title',
    attempts:'check.attempts',min_success:'check.threshold',timeout:'check.timeout',
    connect_timeout:'check.connectTimeout',max_bytes:'check.maxBytes',fail_fast:'check.failFast',
    min_anonymity:'anon.min',anonymity:'plan.judge',request_profile:'identity.profile'};
  let seq = 0, plan = null, steps = '', undo = [];

  function edit(issue) {
    const field = issue.field;
    let control;
    if (Number.isInteger(issue.target)) {
      const row = $('targets').children[issue.target];
      const key = ['name','url','method','statuses','headers','contains','sha256'].includes(field) ? field : 'url';
      control = row?.querySelector(`[data-field="${key}"]`);
      if (control?.closest('.target-advanced-drawer.hidden')) row.querySelector('[data-toggle-advanced]').click();
    } else {
      const ids = {targets:'add-target',anonymity:'judge-url',request_profile:'identity.profile'};
      if (Object.hasOwn(labels,field)) control = $(ids[field] || field);
    }
    if (!control) return;
    dialog.close();
    for (let parent = control.closest('details'); parent; parent = parent.parentElement?.closest('details')) {
      parent.open = true;
    }
    control.scrollIntoView({block:'center'});
    control.focus({preventScroll:true});
  }

  function showIssues(issues) {
    list.innerHTML = issues.map((issue,index) => {
      const label = Number.isInteger(issue.target) ? t('targetHealth.service',{number:issue.target+1}) + ' · ' : '';
      const advice = issue.code ? t('plan.' + issue.code,{number:issue.related + 1})
        : t('plan.invalid',{field:t(labels[issue.field] || 'check.title')});
      const jump = Number.isInteger(issue.target) || Object.hasOwn(labels,issue.field);
      return `<div class="maint-row"><span>${esc(label + advice)}</span>
        ${jump ? `<button type="button" class="button light chip" data-plan-fix="${index}">${esc(t('plan.edit'))}</button>` : ''}
      </div>`;
    }).join('');
    list.scrollTop = 0;
    list.querySelectorAll('[data-plan-fix]').forEach(button => {
      button.onclick = () => edit(issues[Number(button.dataset.planFix)]);
    });
  }

  function simulate() {
    const series = Array.from({length:plan.targets},(_,target) => {
      let row = '';
      for (let n = 0; n < plan.attempts; n++) row += steps[n*plan.targets + target] || '?';
      return row;
    });
    const data = window.PWBCheckPlan.simulate(plan, series);
    const pointer = data.next || data.stop;
    const hint = pointer ? t(data.stop ? 'plan.stop' : 'plan.next',
      {number:pointer.target+1,attempt:pointer.attempt,count:fmt(data.skipped)}) : t('plan.end');
    $('plan-progress').innerHTML = `<strong>${esc(t('plan.' + data.state))} · ${fmt(data.processed)} / ${fmt(plan.maximum_requests)}</strong>
      <p class="hint">${esc(hint)}</p>`;
    services.innerHTML = data.rows.map((row,index) => {
      const name = t('targetHealth.service',{number:index+1});
      const outcome = t('plan.counts',{passed:row.passed,failed:row.failed,left:row.remaining});
      const state = row.state === 'pending' ? t('plan.needed',{count:row.needed}) : t('plan.' + row.state);
      const tone = row.state === 'passed' ? 'pass' : row.state === 'failed' ? 'fail' : 'subtle';
      return `<div class="maint-row"><strong>${data.next?.target === index ? '→ ' : ''}${esc(name)}</strong>
        <span>${esc(outcome)}</span><span class="badge ${tone}">${esc(state)}</span></div>`;
    }).join('');
    for (const id of ['plan-pass','plan-fail','plan-fill']) $(id).disabled = !data.next;
    $('plan-undo').disabled = $('plan-reset').disabled = !undo.length;
  }

  function advance(value) {
    if (!plan || !dialog.open || $('plan-pass').disabled) return;
    undo.push(steps.length);
    steps = value ? steps + value : steps.padEnd(plan.maximum_requests,'+');
    simulate();
  }

  function reset() {
    steps = '';
    undo = [];
    if (plan) simulate();
  }

  async function review() {
    const request = ++seq;
    plan = null;
    body.hidden = retry.hidden = true;
    list.innerHTML = '';
    status.textContent = t('activity.loading');
    dialog.scrollTop = 0;
    try {
      const repeats = new Set();
      const result = await api('/api/check-plan',checkPlanInput(repeats));
      if (!dialog.open || request !== seq) return;
      const issues = result.issues.map(issue => ({...issue,field:fields[issue.code]}));
      for (const target of repeats) {
        issues.push({code:'repeated_status',target,field:'statuses'});
      }
      showIssues(issues);
      status.textContent = issues.length ? t('plan.attention',{count:fmt(issues.length)}) : t('plan.clean');
      const lines = [
        t('plan.rules',{required:result.required,attempts:result.attempts,allowed:result.allowed}),
        t(result.fail_fast ? 'plan.early' : 'plan.full',{min:fmt(result.minimum_requests),max:fmt(result.maximum_requests)}),
        t('plan.limits',{timeout:fmt(result.timeout_s),connect:fmt(result.connect_s),bytes:fmt(result.max_body_bytes)})
      ];
      summary.innerHTML = lines.map(text => `<span>${esc(text)}</span>`).join('');
      plan = result;
      reset();
      body.hidden = false;
    } catch (error) {
      if (!dialog.open || request !== seq) return;
      plan = null;
      if (error.code === 'invalid_plan') {
        status.textContent = t('plan.incomplete');
        showIssues([{target:error.target,field:error.field}]);
      } else {
        status.textContent = t('plan.error');
        retry.hidden = false;
      }
    }
  }

  $('open-check-plan').onclick = () => {
    if (dialog.open) return;
    dialog.showModal();
    return review();
  };
  $('plan-close').onclick = () => dialog.close();
  retry.onclick = review;
  $('plan-pass').onclick = () => advance('+');
  $('plan-fail').onclick = () => advance('-');
  $('plan-fill').onclick = () => advance('');
  $('plan-undo').onclick = () => {
    if (!plan || !undo.length) return;
    steps = steps.slice(0,undo.pop());
    simulate();
  };
  $('plan-reset').onclick = reset;
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++seq;
    plan = null;
    reset();
    list.innerHTML = summary.innerHTML = services.innerHTML = '';
  });
}

function updateIdentity() {
  const reqProfile = $('request-profile');
  if (!reqProfile) return;
  const profile = reqProfile.value;
  const known = Boolean(messages.en['profile.' + profile]);
  const profSummary = $('profile-summary');
  if (profSummary) profSummary.textContent = known ? t('profile.' + profile) : t('profile.fallback');
  const profDesc = $('profile-description');
  if (profDesc) profDesc.textContent = known ? t('profileDesc.' + profile, {version:PRODUCT_VERSION}) : t('profileDesc.fallback');
  const dnsblPane = $('clean-pane-dnsbl');
  const dnsblFields = $('dnsbl-fields');
  const dnsblEnabled = $('dnsbl-enabled');
  if (dnsblEnabled) {
    if (dnsblPane) dnsblPane.classList.toggle('dnsbl-disabled', !dnsblEnabled.checked);
    if (dnsblFields) dnsblFields.classList.toggle('dnsbl-disabled', !dnsblEnabled.checked);
  }
}

function fill(value, saved = true) {
  settings = value;
  const reputation = {...(value.reputation || {local_enabled:true, dnsbl_enabled:false, dnsbl_zones:[], timeout:2.5, strict:false})};
  for (const key of numeric) {
    const element = $(key);
    if (!element) continue;
    if (element.tagName === 'SELECT' && ![...element.options].some(option => option.value === String(value[key.replace('-', '_')]))) {
      element.add(new Option(`${Math.round(value[key.replace('-', '_')] * 100)}%`, value[key.replace('-', '_')]));
    }
    element.value = key === 'reputation-timeout' ? reputation.timeout : value[key.replace('-', '_')];
  }
  if ($('sort')) $('sort').value = value.sort;
  if ($('use_sources')) $('use_sources').checked = Boolean(value.use_sources);
  if ($('detect_protocols')) $('detect_protocols').checked = Boolean(value.detect_protocols);
  if ($('exclude_hosting')) $('exclude_hosting').checked = Boolean(value.exclude_hosting);
  if ($('sources')) $('sources').value = (value.sources || []).join('\n');
  if ($('proxies')) $('proxies').value = value.proxies || '';
  if ($('denylist')) $('denylist').value = value.denylist || '';
  if ($('request-profile')) $('request-profile').value = value.request_profile || 'workbench';
  if ($('dnsbl-zones')) $('dnsbl-zones').value = (reputation.dnsbl_zones || []).join('\n');
  if ($('dnsbl-enabled')) $('dnsbl-enabled').checked = !!reputation.dnsbl_enabled && ($('dnsbl-zones') ? $('dnsbl-zones').value.trim().length > 0 : false);
  if ($('local-denylist-enabled')) $('local-denylist-enabled').checked = reputation.local_enabled !== false;
  if ($('strict-clean')) $('strict-clean').checked = !!reputation.strict;
  if ($('judge-url')) $('judge-url').value = (value.anonymity && value.anonymity.judge_url) || '';
  if ($('speedtest-url')) $('speedtest-url').value = (value.speedtest && value.speedtest.url) || '';
  if ($('speedtest-bytes')) $('speedtest-bytes').value = value.speedtest?.max_bytes ?? 5000000;
  if ($('speedtest-timeout')) $('speedtest-timeout').value = value.speedtest?.timeout_s ?? '';
  if ($('min_anonymity')) $('min_anonymity').value = value.min_anonymity || 'any';
  if ($('protocol')) $('protocol').value = value.protocol || 'all';
  if ($('countries')) $('countries').value = value.countries || '';
  if ($('fail_fast')) $('fail_fast').checked = value.fail_fast !== false;
  renderCollectionScope(value.collection || '');
  updateSpeedBudget();
  if ($('targets')) {
    $('targets').replaceChildren();
    if (Array.isArray(value.targets)) value.targets.forEach(addTarget);
  }
  updateIdentity();
  syncResultControls();
  updateSourceCount();
  updateLineCounts();
  updateSegmentedGlider();
  syncAllPresetChips();
  if (countriesComboboxInstance) countriesComboboxInstance.syncFromInput();
  if (resultCountryComboboxInstance) resultCountryComboboxInstance.syncFromInput();
  if (typeof updateCodeEditors === 'function') updateCodeEditors();
  if (saved) savedSettingsForm = settingsFormSnapshot();
}

function syncResultControls() {
  if ($('result-sort') && $('sort')) $('result-sort').value = $('sort').value;
  const minSuccess = $('min_success');
  const resultMin = $('result-min');
  if (minSuccess && resultMin) {
    const value = minSuccess.value;
    if (![...resultMin.options].some(option => option.value === value)) resultMin.add(new Option(`${Math.round(Number(value) * 100)}%`, value));
    resultMin.value = value;
  }
  if ($('result-anon') && $('min_anonymity')) $('result-anon').value = $('min_anonymity').value;
  if ($('result-protocol') && $('protocol')) $('result-protocol').value = $('protocol').value;
  if ($('result-max-latency') && $('max_latency')) $('result-max-latency').value = $('max_latency').value;
  if ($('result-country') && $('countries')) $('result-country').value = $('countries').value;
  if ($('result-top') && $('top')) $('result-top').value = $('top').value;
  syncAllPresetChips();
  if (countriesComboboxInstance) countriesComboboxInstance.syncFromInput();
  if (resultCountryComboboxInstance) resultCountryComboboxInstance.syncFromInput();
}

function updateSourceCount() {
  const sc = $('source-count');
  const us = $('use_sources');
  const src = $('sources');
  if (!sc || !us || !src) return;
  sc.textContent = us.checked ? fmt(new Set(src.value.split('\n').map(value => value.trim()).filter(Boolean)).size) : t('sources.off');
}

async function save() {
  const saveBtn = $('save-settings');
  try {
    settings = await api('/api/settings', getSettings());
    toast(t('toast.saved'));
    if (saveBtn) {
      saveBtn.classList.add('saved');
      setTimeout(() => saveBtn.classList.remove('saved'), 1600);
    }
    updateIdentity();
    updateSourceCount();
    syncResultControls();
  } catch (error) {
    toast(error.message, true);
  }
}

function resultHostingFilter() {
  return $('result-hosting') && $('result-hosting').value === 'exclude' ? 'hide' : '';
}

function activeResultChip() {
  const chip = document.querySelector('#results-filter-chips .filter-chip.active');
  return chip ? chip.dataset.filter : 'all';
}

function activeQuickFilter() {
  const value = activeResultChip();
  return ['clean', 'speed', 'http'].includes(value) || isAttemptFilter(value) ? value : '';
}

function isAttemptFilter(value) {
  return ['blocked', 'transport_error', 'proxy_auth', 'rate_limit', 'http_5xx', 'hash_mismatch'].includes(value);
}

const collectFeedback = {pending: false, jobId: null, status: null, ignoreState: false};

function renderCollectStatus(value=null, error=null) {
  const node = $('collect-status');
  if (!node) return;
  if (error) {
    collectFeedback.ignoreState = true;
    collectFeedback.status = {key: 'collect.failed', values: {reason: error.message}, error: true};
  } else if (collectFeedback.pending && value) {
    collectFeedback.status = {key: 'collect.starting'};
  } else if (value && !collectFeedback.ignoreState) {
    const job = value.job || {};
    // A poll started before POST /start may still carry the previous job.
    if (job.action === 'collect' && (!collectFeedback.jobId || collectFeedback.jobId === job.id)) {
      collectFeedback.jobId = job.id;
      const progress = value.progress || {};
      const candidateCount = progress.candidates ?? (value.sources || {}).unique ?? 0;
      const count = fmt(candidateCount);
      const failed = progress.phase === 'error' || (job.exit_code != null && ![0, 130].includes(job.exit_code));
      if (failed) {
        collectFeedback.status = {key: 'collect.failed', values: {reason: serverText(progress.error || t('collect.workerError', {code: job.exit_code ?? progress.exit_code ?? '?'}))}, error: true};
      } else if (value.running) {
        collectFeedback.status = progress.phase === 'starting'
          ? {key: 'collect.starting'}
          : {key: 'collect.live', values: {done: fmt(progress.sources_done || 0), total: fmt(progress.sources_total || 0), count}};
      } else if (['complete', 'stopped', 'interrupted'].includes(progress.phase) || job.finished_at) {
        const report = value.sources || {};
        const rows = progress.sources || report.sources || [];
        const failures = rows.filter(row => row.error || row.complete === false).length;
        const empty = rows.length ? rows.every(row => (row.accepted ?? ((row.rows || 0) - (row.invalid || 0) - (row.blocked || 0))) <= 0) : candidateCount === 0;
        const stopped = progress.phase === 'stopped' || progress.phase === 'interrupted' || job.exit_code === 130;
        collectFeedback.status = {key: stopped ? 'collect.stopped' : empty ? 'collect.empty' : 'collect.complete', values: {count}, failures, error: failures > 0 || Boolean(report.denylist_error)};
      }
    }
  }
  const status = collectFeedback.status;
  node.hidden = !status;
  node.textContent = status ? t(status.key, status.values || {}) + (status.failures ? t('collect.sourceErrors', {count: fmt(status.failures)}) : '') : '';
  node.classList.toggle('collect-status-error', Boolean(status && status.error));
  if ($('collect-report')) $('collect-report').hidden = !status || status.key === 'collect.starting';
}

function collectPollFailed(error) {
  if (collectFeedback.pending || (collectFeedback.jobId && !collectFeedback.status?.key?.match(/collect\.(complete|empty|stopped|failed)$/))) {
    collectFeedback.status = {key: 'collect.disconnected', values: {reason: error.message}, error: true};
    renderCollectStatus();
  }
}

async function start(action, selection=null) {
  if (action === 'collect') {
    collectFeedback.pending = true;
    collectFeedback.jobId = null;
    collectFeedback.ignoreState = false;
    collectFeedback.status = {key: 'collect.starting'};
    renderCollectStatus();
  }
  try {
    let value = getSettings({collectOnly: action === 'collect'});
    const request = {action, settings:value};
    if (action === 'export') {
      value.sort = $('result-sort') ? $('result-sort').value : 'recommended';
      value.min_success = Number($('result-min') ? $('result-min').value : 1);
      value.top = Number($('result-top') ? $('result-top').value : 0);
      value.min_anonymity = $('result-anon') ? $('result-anon').value : 'any';
      value.protocol = $('result-protocol') ? $('result-protocol').value : 'all';
      value.max_latency = Number($('result-max-latency') ? $('result-max-latency').value : 0) || 0;
      value.countries = $('result-country') ? $('result-country').value : '';
      if (value.countries) Object.assign(request, resultState.countryRules);
      request.q = $('result-search') ? $('result-search').value.trim() : '';
      request.quick = activeQuickFilter();
      request.hosting = resultHostingFilter();
      if (selection !== null) request.selection = selection;
      else if (Object.keys(personalResultFilters()).length || $('result-network-type')?.value ||
          $('result-stable-only')?.value || isAttemptFilter(request.quick)) {
        if (resultState.loading || !resultState.digest) { toast(t('toast.scopeChanged'), true); return; }
        request.result_query = resultQuery();
        request.scope_digest = resultState.digest;
      }
    } else {
      syncResultControls();
    }
    setBusy(true);
    const startedJob = await api('/api/start', request);
    if (action === 'collect') {
      collectFeedback.jobId = startedJob.id;
      collectFeedback.pending = false;
      // The state stream can deliver even a finished job before the POST response.
      if (state.job?.id === startedJob.id) renderCollectStatus(state);
    }
    if (action !== 'export') settings = value;
    toast(action === 'export' ? t('toast.exporting') : t('toast.started'));
    if (action === 'collect') showTab('sources');
    await poll();
  } catch (error) {
    if (action === 'collect') {
      collectFeedback.pending = false;
      renderCollectStatus(null, error);
    }
    toast(error.message, true);
    setBusy(Boolean(state.running));
  }
}

function setBusy(active) {
  ['start', 'resume', 'recheck', 'recheck-passing', 'collect', 'export'].forEach(id => {
    const el = $(id);
    if (el) el.disabled = active;
  });
  if ($('action-export-selected')) $('action-export-selected').disabled = active;
  if ($('action-ban-selected')) $('action-ban-selected').disabled = active;
  const stopBtn = $('stop');
  if (stopBtn) {
    stopBtn.disabled = !active;
    stopBtn.classList.toggle('active', Boolean(active));
  }
}

const phases = ['starting', 'collecting', 'scanning', 'exporting', 'waiting', 'complete', 'partial', 'stale', 'stopped', 'interrupted', 'error'];
const actions = ['run', 'scan', 'recheck', 'recheck_passing', 'collect', 'export'];

function duration(seconds) {
  if (seconds == null) return '—';
  if (seconds < 60) return t('duration.lessThanMinute');
  if (seconds < 3600) return t('duration.minutes', {count:Math.ceil(seconds / 60)});
  return t('duration.hours', {count:(seconds / 3600).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-US', {minimumFractionDigits:1, maximumFractionDigits:1})});
}

function reputationStatus(row) {
  const status = row && row.reputation && row.reputation.status;
  return ['clean', 'listed', 'unknown', 'local_denied'].includes(status) ? status : 'unknown';
}

function reputationLabel(status) {
  return messages.en['reputation.' + status] ? t('reputation.' + status) : status;
}

function anonymityBadge(row) {
  const level = row && row.anonymity && row.anonymity.level;
  if (!level) return `<span class="anonymity anonymity-off">${esc(t('anon.off'))}</span>`;
  const label = messages.en['anon.' + level] ? t('anon.' + level) : level;
  let icon = '🔒';
  if (level === 'transparent') icon = '🔓';
  else if (level === 'unknown') icon = '❓';
  return `<span class="anonymity anonymity-${esc(level)}"><span class="badge-icon">${icon}</span><span>${esc(label)}</span></span>`;
}

function anonymityDetails(row) {
  const judged = row.anonymity;
  if (!judged) return '';
  const label = messages.en['anon.' + judged.level] ? t('anon.' + judged.level) : judged.level;
  const signals = (judged.signals || []).map(signal => signal === 'real_ip' ? t('anon.realIp') : signal).join(', ');
  return ` · <strong>${esc(t('anon.details'))}</strong> ${esc(label)}${signals ? ' (' + esc(t('anon.signals', {signals})) + ')' : ''}${judged.error ? ' · ' + esc(judged.error) : ''}`;
}

function reputationBadge(row) {
  const status = reputationStatus(row);
  let icon = '🛡️';
  if (status === 'listed' || status === 'local_denied') icon = '🚫';
  else if (status === 'unknown') icon = '⚠️';
  return `<span class="cleanliness cleanliness-${esc(status)}"><span class="badge-icon">${icon}</span><span>${esc(reputationLabel(status))}</span></span>`;
}

function ageCell(row) {
  if (row.age_seconds === null || row.age_seconds === undefined) return '—';
  return duration(Number(row.age_seconds));
}

function latencyBadge(valMs) {
  if (valMs == null || isNaN(valMs) || valMs === '') return '<span class="cell-dim">—</span>';
  const num = Number(valMs);
  const cls = num < 250 ? 'lat-fast' : num <= 700 ? 'lat-neutral' : 'lat-dim';
  return `<span class="latency-cell ${cls}"><span class="lat-dot"></span><span class="lat-val">${esc(ms(num.toFixed(0)))}</span></span>`;
}

function anonymityCounts(report) {
  const info = report.anonymity;
  if (!info || !info.enabled) return '';
  const counts = info.counts || {};
  return t('anon.counts', {elite:fmt(counts.elite || 0), anonymous:fmt(counts.anonymous || 0), transparent:fmt(counts.transparent || 0)});
}

function makeQR(dataStr) {
  if (!dataStr) return '';
  const bytes = new TextEncoder().encode(dataStr);
  // Reed-Solomon level M tables. Each item is [block count, total codewords,
  // data codewords] for one block shape. The mobile URL is deliberately kept
  // within versions 1..10; returning an empty QR is safer than a truncated
  // code that a phone cannot decode.
  const RS = [
    [[1, 26, 16]], [[1, 44, 28]], [[1, 70, 44]], [[2, 50, 32]],
    [[2, 67, 43]], [[4, 43, 27]], [[4, 49, 31]],
    [[2, 60, 38], [2, 61, 39]], [[3, 58, 36], [2, 59, 37]],
    [[4, 69, 43], [1, 70, 44]]
  ];
  const ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34],
                 [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
  const countBits = version => version < 10 ? 8 : 16;
  const dataCodewords = version => RS[version - 1].reduce((sum, block) => sum + block[0] * block[2], 0);
  let version = 0;
  for (let candidate = 1; candidate <= RS.length; candidate++) {
    if (4 + countBits(candidate) + bytes.length * 8 <= dataCodewords(candidate) * 8) {
      version = candidate;
      break;
    }
  }
  if (!version) return '';
  const size = version * 4 + 17;

  const bits = [];
  const addBits = (value, count) => {
    for (let i = count - 1; i >= 0; i--) bits.push((value >>> i) & 1);
  };
  addBits(4, 4);                         // byte mode
  addBits(bytes.length, countBits(version));
  bytes.forEach(byte => addBits(byte, 8));
  const capacityBits = dataCodewords(version) * 8;
  for (let i = 0; i < 4 && bits.length < capacityBits; i++) bits.push(0);
  while (bits.length % 8) bits.push(0);
  let pad = 0xec;
  while (bits.length < capacityBits) {
    addBits(pad, 8);
    pad = pad === 0xec ? 0x11 : 0xec;
  }
  const data = [];
  for (let i = 0; i < bits.length; i += 8) {
    let byte = 0;
    for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
    data.push(byte);
  }

  const exp = new Uint8Array(512);
  const log = new Uint8Array(256);
  let x = 1;
  for (let i = 0; i < 255; i++) {
    exp[i] = x;
    exp[i + 255] = x;
    log[x] = i;
    x = (x << 1) ^ (x >= 128 ? 0x11d : 0);
  }
  const gfMul = (a, b) => (a === 0 || b === 0) ? 0 : exp[log[a] + log[b]];
  const blocks = [];
  let offset = 0;
  for (const [count, total, dataCount] of RS[version - 1]) {
    for (let i = 0; i < count; i++) {
      const block = data.slice(offset, offset + dataCount);
      offset += dataCount;
      const errorLength = total - dataCount;
      let generator = [1];
      for (let root = 0; root < errorLength; root++) {
        const next = Array(generator.length + 1).fill(0);
        for (let j = 0; j < generator.length; j++) {
          next[j] ^= gfMul(generator[j], exp[root]);
          next[j + 1] ^= generator[j];
        }
        generator = next;
      }
      generator.reverse();
      const work = [...block, ...Array(errorLength).fill(0)];
      for (let i = 0; i < block.length; i++) {
        const factor = work[i];
        if (factor) {
          for (let j = 0; j < generator.length; j++) {
            work[i + j] ^= gfMul(generator[j], factor);
          }
        }
      }
      blocks.push({data: block, error: work.slice(block.length)});
    }
  }
  const codewords = [];
  const maxData = Math.max(...blocks.map(block => block.data.length));
  const maxError = Math.max(...blocks.map(block => block.error.length));
  for (let i = 0; i < maxData; i++) {
    for (const block of blocks) if (i < block.data.length) codewords.push(block.data[i]);
  }
  for (let i = 0; i < maxError; i++) {
    for (const block of blocks) if (i < block.error.length) codewords.push(block.error[i]);
  }

  const grid = Array.from({length: size}, () => Array(size).fill(null));
  const isFunction = Array.from({length: size}, () => Array(size).fill(false));
  const setFunction = (row, column, value) => {
    grid[row][column] = Boolean(value);
    isFunction[row][column] = true;
  };
  const setFinder = (row, column) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const r = row + dr, c = column + dc;
        if (r < 0 || r >= size || c < 0 || c >= size) continue;
        const inBox = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
        const black = inBox && (dr === 0 || dr === 6 || dc === 0 || dc === 6 ||
                               (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        setFunction(r, c, black);
      }
    }
  };
  setFinder(0, 0);
  setFinder(0, size - 7);
  setFinder(size - 7, 0);
  for (const row of ALIGN[version - 1]) {
    for (const column of ALIGN[version - 1]) {
      if (isFunction[row][column]) continue;
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          setFunction(row + dr, column + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1);
        }
      }
    }
  }
  for (let i = 8; i < size - 8; i++) {
    if (!isFunction[6][i]) setFunction(6, i, i % 2 === 0);
    if (!isFunction[i][6]) setFunction(i, 6, i % 2 === 0);
  }

  const bch = (value, polynomial, shift) => {
    const degree = number => {
      let result = 0;
      while (number) { result += 1; number >>>= 1; }
      return result;
    };
    let remainder = value << shift;
    while (degree(remainder) - degree(polynomial) >= 0) {
      remainder ^= polynomial << (degree(remainder) - degree(polynomial));
    }
    return (value << shift) | remainder;
  };
  // Error-correction level M (00), mask pattern 0.
  const format = bch(0, 0x537, 10) ^ 0x5412;
  for (let i = 0; i < 15; i++) {
    const bit = ((format >>> i) & 1) !== 0;
    if (i < 6) setFunction(i, 8, bit);
    else if (i < 8) setFunction(i + 1, 8, bit);
    else setFunction(size - 15 + i, 8, bit);
    if (i < 8) setFunction(8, size - i - 1, bit);
    else if (i < 9) setFunction(8, 15 - i, bit);
    else setFunction(8, 15 - i - 1, bit);
  }
  setFunction(size - 8, 8, true);
  if (version >= 7) {
    const versionBits = bch(version, 0x1f25, 12);
    for (let i = 0; i < 18; i++) {
      const bit = ((versionBits >>> i) & 1) !== 0;
      setFunction(Math.floor(i / 3), i % 3 + size - 11, bit);
      setFunction(i % 3 + size - 11, Math.floor(i / 3), bit);
    }
  }

  let bitIndex = 0;
  let upward = true;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right -= 1;
    for (let vertical = 0; vertical < size; vertical++) {
      const row = upward ? size - 1 - vertical : vertical;
      for (let column = right; column >= right - 1; column--) {
        if (isFunction[row][column]) continue;
        let dark = bitIndex < codewords.length * 8 &&
          ((codewords[bitIndex >> 3] >>> (7 - (bitIndex & 7))) & 1) !== 0;
        if ((row + column) % 2 === 0) dark = !dark; // mask 000
        grid[row][column] = dark;
        isFunction[row][column] = true;
        bitIndex++;
      }
    }
    upward = !upward;
  }

  const quiet = 3;
  const fullSize = size + quiet * 2;
  let paths = '';
  for (let row = 0; row < size; row++) {
    for (let column = 0; column < size; column++) {
      if (grid[row][column]) paths += `M${column + quiet},${row + quiet}h1v1h-1z `;
    }
  }
  return `<svg viewBox="0 0 ${fullSize} ${fullSize}" width="160" height="160" xmlns="http://www.w3.org/2000/svg" class="qr-svg"><rect width="${fullSize}" height="${fullSize}" fill="#ffffff" rx="10"/><path d="${paths}" fill="#0f172a"/></svg>`;
}

function snapshotTime(value) {
  let timestamp = Number(value);
  if (!Number.isFinite(timestamp) && typeof value === 'string') timestamp = Date.parse(value) / 1000;
  if (!Number.isFinite(timestamp)) return '—';
  const milliseconds = timestamp > 1e12 ? timestamp : timestamp * 1000;
  return new Date(milliseconds).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-US');
}

const reportComparison = {reports: [], result: null, request: 0, loadingReports: false, message: ''};

function renderReportChoices(before = $('report-compare-before').value, after = $('report-compare-after').value) {
  const date = new Intl.DateTimeFormat(lang, {
    year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
    second: '2-digit', timeZoneName: 'short'
  });
  const options = reportComparison.reports.map(report => {
    const time = new Date(report.published_at * 1000);
    const id = '#' + report.generation.replace(/^\.generation-/, '');
    const label = Number.isFinite(time.getTime()) ? `${date.format(time)} · ${id}` : id;
    return new Option(label, report.generation);
  });
  $('report-compare-before').replaceChildren(...options);
  $('report-compare-after').replaceChildren(...options.map(option => option.cloneNode(true)));
  $('report-compare-before').value = before;
  $('report-compare-after').value = after;
}

function renderReportComparison() {
  const {reports, result, loadingReports, message} = reportComparison;
  const before = reports.find(report => report.generation === $('report-compare-before').value);
  const after = reports.find(report => report.generation === $('report-compare-after').value);
  const number = new Intl.NumberFormat(lang);
  const count = value => Number.isSafeInteger(value) ? number.format(value) : '—';
  const comparable = result?.comparable === true;
  $('report-compare-controls').hidden = loadingReports || reports.length < 2;
  $('report-compare-refresh').disabled = loadingReports;
  $('report-compare-message').textContent = message ? t(message) : '';
  $('report-compare-counts').hidden = !(result && before && after);
  $('report-compare-delta').hidden = !comparable;
  $('report-compare-members').hidden = !comparable;
  if (!result || !before || !after) return;

  const signed = new Intl.NumberFormat(lang, {signDisplay: 'exceptZero'});
  $('report-compare-values').innerHTML = [
    ['scope_candidates', 'results.compareCandidates'], ['checked', 'results.compareChecked'],
    ['passed', 'results.comparePassed'], ['exported', 'results.compareExported']
  ].map(([field, label]) => {
    const delta = Number.isSafeInteger(before[field]) && Number.isSafeInteger(after[field])
      ? signed.format(after[field] - before[field]) : '—';
    return `<tr><th scope="row">${esc(t(label))}</th><td>${esc(count(before[field]))}</td>` +
      `<td>${esc(count(after[field]))}</td>${comparable ? `<td>${esc(delta)}</td>` : ''}</tr>`;
  }).join('');
  $('report-compare-members').textContent = comparable ? t('results.compareMembers', {
    added: count(result.added), removed: count(result.removed), retained: count(result.retained)
  }) : '';
}

async function loadReportComparison() {
  const before = $('report-compare-before').value;
  const after = $('report-compare-after').value;
  if (reportComparison.loadingReports || !before || !after) return;
  const request = ++reportComparison.request;
  reportComparison.result = null;
  reportComparison.message = before === after ? 'results.compareDistinct' : 'results.compareLoading';
  renderReportComparison();
  if (before === after) return;

  const query = new URLSearchParams({before, after});
  try {
    const result = await api('/api/exports/compare?' + query);
    if (request !== reportComparison.request) return;
    if (typeof result?.comparable !== 'boolean') throw new Error('Invalid report comparison');
    reportComparison.result = result;
    reportComparison.message = result.comparable ? 'results.compareSame' :
      (result.reason === 'different' ? 'results.compareDifferent' : 'results.compareUnknown');
  } catch {
    if (request !== reportComparison.request) return;
    reportComparison.message = 'results.compareUnavailable';
  }
  renderReportComparison();
}

async function loadExportReports() {
  const request = ++reportComparison.request;
  reportComparison.loadingReports = true;
  reportComparison.result = null;
  reportComparison.message = 'results.compareLoading';
  renderReportComparison();
  try {
    const data = await api('/api/exports/reports');
    if (request !== reportComparison.request) return;
    const reports = [...data.reports].sort((a, b) => b.published_at - a.published_at);
    const previousBefore = $('report-compare-before').value;
    const previousAfter = $('report-compare-after').value;
    const after = reports.find(report => report.generation === previousAfter) || reports[0];
    const before = reports.find(report => report.generation === previousBefore && report !== after) ||
      reports.find(report => report !== after);
    reportComparison.reports = reports;
    reportComparison.message = reports.length < 2 ? 'results.compareEmpty' : '';
    renderReportChoices(before?.generation || '', after?.generation || '');
  } catch {
    if (request !== reportComparison.request) return;
    reportComparison.reports = [];
    reportComparison.message = 'results.compareUnavailable';
  }
  reportComparison.loadingReports = false;
  renderReportComparison();
  if (reportComparison.reports.length >= 2 && $('report-comparison').open) loadReportComparison();
}

// ---------------------------------------------------------------------------
// Live feed: real measurement events
// ---------------------------------------------------------------------------
// The previous implementation searched the aggregated scan log for
// OK/PASS/FAIL.  That text is a progress summary: it does not say which proxy
// was measured, with which latency, and a line can contain "OK" for unrelated
// reasons.  The feed below shows one event per finished measurement, read
// from the measurement store through /api/events.
const LIVE_FEED_LIMIT = 40;
const liveFeed = {cursor: '', items: [], busy: false, lastKey: ''};

const CODE_TEXT = {
  'OK': {en: 'measured', ru: 'измерено'},
  'E_STATE_MEASUREMENT_FAILED': {en: 'measurement failed', ru: 'измерение неуспешно'},
  'E_STATE_NO_OBSERVATION': {en: 'no measurement', ru: 'нет измерения'},
  'E_TIME_TTL_EXPIRED': {en: 'evidence expired', ru: 'доказательство истекло'},
  'E_TIME_UNKNOWN': {en: 'check time unknown', ru: 'время проверки неизвестно'},
  'E_TIME_FUTURE': {en: 'check time in the future', ru: 'время проверки из будущего'},
  'UNREACHABLE': {en: 'unreachable', ru: 'недоступен'},
  'DNS_TIMEOUT': {en: 'DNS timeout', ru: 'таймаут DNS'},
  'DNS_ERROR': {en: 'DNS error', ru: 'ошибка DNS'},
  'HTTP_3XX': {en: 'redirect', ru: 'перенаправление'},
  'HTTP_4XX': {en: '4xx answer', ru: 'ответ 4xx'},
  'HTTP_5XX': {en: '5xx answer', ru: 'ответ 5xx'},
  'CONTENT_MISMATCH': {en: 'unexpected content', ru: 'неожиданное содержимое'},
  'CHECK_FAILED': {en: 'check failed', ru: 'проверка не пройдена'}
};

function codeLabel(code) {
  const entry = CODE_TEXT[String(code || '')];
  // The machine code stays visible next to the text: a missing translation
  // must never hide the code itself.
  return entry ? (lang === 'ru' ? entry.ru : entry.en) : String(code || '\u2014');
}

function eventTone(event) {
  if (event.type === 'job.state') return 'state';
  return event.code === 'OK' ? 'pass' : 'fail';
}

function eventLine(event) {
  const data = event.data || {};
  if (event.type === 'job.state') {
    const state = String(data.state || '');
    return `${t('monitor.job')} \u00b7 ${state}` + (data.exit_code !== undefined ? ` (${data.exit_code})` : '');
  }
  const proxy = String(data.proxy || event.item_id || '');
  const latency = data.latency_ms !== null && data.latency_ms !== undefined ? ` \u00b7 ${latencyBadge(data.latency_ms)}` : '';
  const reliability = typeof data.reliability === 'number' ? ` \u00b7 ${Math.round(data.reliability * 100)}%` : '';
  return `${proxy}${latency}${reliability}`;
}

let liveFeedErrors = 0;
async function pollEvents() {
  if (liveFeed.busy) return;
  liveFeed.busy = true;
  try {
    const query = new URLSearchParams({after: liveFeed.cursor, limit: '80'});
    const data = await api('/api/events?' + query);
    liveFeedErrors = 0;
    if (!data || !Array.isArray(data.events)) return;
    if (data.cursor) liveFeed.cursor = data.cursor;
    let added = 0;
    for (const event of data.events) {
      const key = event.stream + ':' + event.seq;
      if (key === liveFeed.lastKey) continue;
      liveFeed.lastKey = key;
      liveFeed.items.push(event);
      added += 1;
    }
    if (liveFeed.items.length > LIVE_FEED_LIMIT) {
      liveFeed.items = liveFeed.items.slice(-LIVE_FEED_LIMIT);
    }
    if (added) renderLiveFeedItems(); // nothing new: leave the painted ticker alone
  } catch {
    // A missing event stream must not break the page; the feed keeps the last
    // events it already had. A stale cursor (server restart) would fail forever,
    // so after several consecutive failures resync from the newest events.
    liveFeedErrors += 1;
    if (liveFeedErrors >= 5) {
      liveFeedErrors = 0;
      liveFeed.cursor = '';
      liveFeed.lastKey = '';
    }
  } finally {
    liveFeed.busy = false;
  }
}

function renderLiveFeedItems() {
  const container = $('live-ticker-list');
  if (!container) return;
  if (!liveFeed.items.length) {
    container.innerHTML = `<div class="ticker-empty">${esc(t('monitor.liveStreamIdle'))}</div>`;
    return;
  }
  container.innerHTML = liveFeed.items.map(event => {
    const tone = eventTone(event);
    const badge = tone === 'state' ? 'STATE' : (event.code === 'OK' ? 'OK' : 'FAIL');
    return `<div class="ticker-item ${tone}" data-code="${esc(event.code || '')}" title="${esc(t('code.title') + ': ' + (event.code || ''))}">` +
      `<span class="ticker-badge">${esc(badge)}</span>` +
      `<span class="ticker-text">${eventLine(event)}</span>` +
      `<span class="ticker-code">${esc(codeLabel(event.code))}</span></div>`;
  }).join('');
}

function renderLiveFeed(value) {
  const source = $('live-feed-source');
  if (source) source.textContent = t('monitor.liveStreamSource');
  pollEvents();
  // pollEvents() re-renders the ticker on every successful update; this sync
  // pass only refreshes the translated idle text, so skip it when items exist.
  if (!liveFeed.items.length) renderLiveFeedItems();
}

function snapshotView(report) {
  const rawGeneration = String(report.generation || '').replace(/^\.generation-/, '');
  const generation = rawGeneration ? rawGeneration.slice(0, 16) : '—';
  const validUntil = Number(report.freshness ? report.freshness.last_expiry : report.valid_until);
  const expiredAt = Number.isFinite(validUntil) && validUntil > 0
    ? (validUntil > 1e12 ? validUntil : validUntil * 1000)
    : null;
  const stale = report.stale === true || report.state === 'stale'
    || (!report.freshness && Boolean(expiredAt && expiredAt <= Date.now()));
  const stateName = ['complete', 'partial', 'stale', 'error'].includes(report.state) ? report.state
    : report.complete === false ? 'partial' : 'complete';
  const reasonKey = 'results.reason.' + String(report.stop_reason || (stateName === 'partial' ? 'stopped' : stateName));
  const reason = messages.en[reasonKey] ? t(reasonKey) : String(report.stop_reason || '—');
  return {generation, validUntil: expiredAt, stale, state:stateName, reason};
}

function snapshotNotes(report) {
  if (!report || !report.profile) return '';
  const snapshot = snapshotView(report);
  const notes = [];
  if (snapshot.state === 'error') {
    notes.push(t('results.snapshotError', {reason:snapshot.reason}));
  }
  if (snapshot.state === 'partial') {
    notes.push(t('results.snapshotPartial', {reason:snapshot.reason, checked:fmt(report.published_checked ?? report.checked), candidates:fmt(report.scope_candidates ?? report.candidates)}));
  }
  if (snapshot.stale) {
    notes.push(snapshot.validUntil
      ? t('results.snapshotStale', {generation:snapshot.generation, time:snapshotTime(snapshot.validUntil)})
      : t('results.noCurrentMeasurements'));
  } else if (snapshot.generation !== '—') {
    notes.push(snapshot.validUntil
      ? t('results.snapshotFresh', {generation:snapshot.generation, time:snapshotTime(snapshot.validUntil)})
      : t('results.snapshot', {generation:snapshot.generation}));
  }
  if (Number(report.selection_requested) > 0) {
    const missing = Array.isArray(report.selection_missing) ? report.selection_missing.length : Number(report.selection_missing) || 0;
    notes.push(t('results.selectionReport', {
      requested:fmt(report.selection_requested), exported:fmt(report.selection_exported), missing:fmt(missing)
    }));
  }
  return notes.join(' ');
}

function diagnosticNote(report, progress) {
  if (!report || !report.profile || !['stopped', 'interrupted', 'error'].includes(progress.phase)) return '';
  const snapshot = snapshotView(report);
  const status = t(snapshot.state === 'error' ? 'phase.error' : 'phase.partial');
  return t('results.diagnostic', {
    status, reason:snapshot.reason, checked:fmt(report.published_checked ?? report.checked), candidates:fmt(report.scope_candidates ?? report.candidates)
  });
}

function publicPauseText(snapshot) {
  const count = snapshot?.quarantined;
  const labels = [];
  if (Number.isSafeInteger(count) && count > 0) labels.push(t('workspace.pause.public') + ' ' + fmt(count));
  if (snapshot?.quarantine_state === 'unavailable') labels.push(t('workspace.pause.unknown'));
  return labels.join(' · ');
}

function renderState(value) {
  state = value;
  document.dispatchEvent?.(new Event('pwb:state'));
  renderCollectStatus(value);
  showPendingRechecks(value.pending_rechecks);
  const progress = value.progress || {};
  const job = value.job || {};
  const exportReport = value.export || {};
  const snapshot = snapshotView(exportReport);
  setBusy(value.running);
  const snapshotPhase = !value.running && exportReport.profile
    ? (snapshot.state === 'error' ? 'error' : snapshot.state === 'partial' ? 'partial' : snapshot.stale ? 'stale' : '')
    : '';
  const progressPhase = job.stopping && value.running ? 'stopping' : phases.includes(progress.phase) ? progress.phase : 'ready';
  const currentPhase = snapshotPhase || progressPhase;
  const phaseEl = $('phase');
  if (phaseEl) {
    const message = currentPhase === 'stopping' ? t('phase.stopping') : phases.includes(currentPhase) ? t('phase.' + currentPhase) : t('phase.ready');
    if (phaseEl.textContent !== message) phaseEl.textContent = message;
    phaseEl.dataset.phase = currentPhase;
  }
  const isScanning = value.running && (progress.phase === 'scanning' || progress.phase === 'starting' || progress.phase === 'collecting');
  const progBar = $('progress-bar');
  if (progBar) progBar.classList.toggle('scanning', isScanning);
  const monitorCard = document.querySelector('.monitor');
  if (monitorCard) {
    monitorCard.dataset.phase = currentPhase;
    monitorCard.classList.toggle('is-scanning', isScanning);
  }
  if (value.running && progress.phase === 'exporting') {
    const stopBtn = $('stop');
    if (stopBtn) {
      stopBtn.disabled = true;
      stopBtn.classList.remove('active');
    }
  }
  if ($('checked')) animateNumber($('checked'), progress.checked);
  if ($('candidates')) $('candidates').textContent = fmt(progress.candidates);
  const percent = progress.candidates ? Math.min(100, 100 * (progress.checked || 0) / progress.candidates) : 0;
  if ($('percent')) $('percent').textContent = percent.toFixed(1) + '%';
  if (progBar) progBar.style.width = percent + '%';

  // Radial speed gauge
  const radialFill = $('radial-progress-fill');
  if (radialFill) {
    const circumference = 314.16;
    const offsetCirc = circumference * (1 - percent / 100);
    radialFill.style.strokeDasharray = `${circumference}`;
    radialFill.style.strokeDashoffset = `${offsetCirc}`;
  }
  const gaugePercent = $('gauge-percent');
  if (gaugePercent) animateNumber(gaugePercent, percent, v => v.toFixed(1) + '%');
  const gaugeCaption = $('gauge-caption');
  if (gaugeCaption) {
    const pText = currentPhase === 'ready' ? t('phase.ready') : (t('phase.' + currentPhase) || currentPhase);
    gaugeCaption.textContent = pText.toUpperCase();
  }

  const tickerBadge = $('ticker-status-badge');
  if (tickerBadge) {
    const isLive = value.running && ['scanning', 'collecting'].includes(currentPhase);
    tickerBadge.textContent = isLive ? 'LIVE' : (currentPhase === 'ready' ? 'READY' : (t('phase.' + currentPhase) || currentPhase).toUpperCase());
    tickerBadge.classList.toggle('live', isLive);
  }

  if ($('speed')) $('speed').textContent = value.running && progress.phase === 'scanning' ? String(progress.speed ?? '—') : '—';
  if ($('eta')) $('eta').textContent = value.running && progress.phase === 'scanning' ? duration(progress.eta_seconds) : '—';
  if ($('progress-text')) $('progress-text').textContent = progress.phase === 'waiting' && progress.next_check_at ? t('progress.nextCheck', {time:new Date(progress.next_check_at * 1000).toLocaleTimeString()}) : progress.phase === 'collecting' ? t('progress.sources', {done:progress.sources_done || 0, total:progress.sources_total || 0}) : progress.candidates ? t('progress.remaining', {count:fmt(Math.max(0, progress.candidates - (progress.checked || 0)))}) : t('progress.allQueued');
  if ($('job-detail')) $('job-detail').textContent = job.id ? `${t('job.summary', {action:t(actions.includes(job.action) ? 'action.' + job.action : 'action.fallback'), count:job.targets?.length || 0})}${job.request_profile ? t('job.profile', {profile:profileLabel(job.request_profile)}) : ''}${progress.phase === 'error' ? t('job.seeLog') : ''}` : t('job.idle');
  const logEl = $('log');
  if (logEl) {
    const wasScrolledToBottom = logEl.scrollHeight - logEl.clientHeight <= logEl.scrollTop + 40;
    const rawLog = value.log ? serverLog(value.log) : t('log.empty');
    if (rawLog !== renderLogCache) {
      renderLogCache = rawLog;
      // Cap the work: a scan log can grow to thousands of lines; render the tail only.
      const lines = rawLog.split('\n');
      const visible = lines.length > 600 ? lines.slice(-600).join('\n') : rawLog;
      logEl.innerHTML = formatLogTerminal(visible);
    }
    if (value.running && wasScrolledToBottom) {
      logEl.scrollTop = logEl.scrollHeight;
    }
  }

  // Live ticker: real measurement events, never a regex over the log.
  // The log is an aggregate progress text; a line that happens to contain
  // "OK" says nothing about which proxy was measured.
  renderLiveFeed(value);

  const passedCount = progress.passed ?? exportReport.published_passed ?? exportReport.passed ?? exportReport.available ?? 0;
  if ($('nav-count')) {
    $('nav-count').textContent = fmt(passedCount);
    $('nav-count').classList.toggle('has-results', passedCount > 0);
  }
  if ($('live-passed')) {
    animateNumber($('live-passed'), passedCount);
  }
  if (exportReport.profile && $('export-note')) {
    const counts = exportReport.reputation?.counts || {};
    const reportText = t('results.exportReady', {exported:fmt(exportReport.exported), passed:exportReport.passed == null ? '—' : fmt(exportReport.passed), checked:exportReport.published_checked == null ? '—' : fmt(exportReport.published_checked), candidates:fmt(exportReport.scope_candidates ?? exportReport.candidates), clean:fmt(counts.clean || 0), listed:fmt((counts.listed || 0) + (counts.local_denied || 0)), unknown:fmt(counts.unknown || 0), local:(exportReport.local_filtered ? t('results.localFiltered', {count:fmt(exportReport.local_filtered)}) : '') + anonymityCounts(exportReport)});
    const snapshotText = snapshotNotes(exportReport);
    const diagnosticText = diagnosticNote(value.diagnostic, progress);
    $('export-note').textContent = reportText + (snapshotText ? ' ' + snapshotText : '') + (diagnosticText ? ' ' + diagnosticText : '');
  }
  else if ($('export-note')) $('export-note').textContent = '';
  const marksChanged = Array.isArray(value.history) && markHistoryKey(value.history) !== markHistoryKey(recentActions);
  if (Array.isArray(value.history)) renderActionHistory(value.history);
  updateTagSuggestions(value.tags);
  renderFreshFile(resultData, exportReport);
  renderPublicationExpiry(exportReport);
  renderBreakdown(exportReport.breakdown);
  renderConnectPath(value);
  if (Array.isArray(value.views)) renderSavedViews(value.views);
  if ($('api-line')) $('api-line').classList.toggle('hidden', !value.api);
  if ($('gateway-line')) $('gateway-line').classList.toggle('hidden', !value.gateway);

  // Gateway screen & Mobile Hub QR / Links
  const gwBadge = document.querySelector('.gateway-status-badge');
  const gwPulse = document.querySelector('.status-pulse-large');
  const gwPill = document.querySelector('.gw-live-status-pill');
  const isOnline = Boolean(value.gateway && value.gateway.address);

  if (gwBadge) {
    gwBadge.textContent = isOnline ? t('gateway.online') : t('gateway.offline');
    gwBadge.classList.toggle('online', isOnline);
    gwBadge.classList.toggle('offline', !isOnline);
  }
  if (gwPulse) gwPulse.style.display = isOnline ? 'inline-block' : 'none';
  if (gwPill) gwPill.classList.toggle('offline', !isOnline);

  if (isOnline) {
    ['copy-gateway', 'copy-gateway-hero'].forEach(id => { if ($(id)) $(id).disabled = false; });
    ['telegram-gateway', 'gw-tg-link', 'mobile-tg-btn-link'].forEach(id => {
      const link = $(id);
      if (link) link.setAttribute('aria-disabled', 'false');
    });
    if ($('gateway-address')) $('gateway-address').textContent = value.gateway.address;
    const rawAddress = String(value.gateway.address || '');
    const separator = rawAddress.lastIndexOf(':');
    let gatewayHost = separator > 0 ? rawAddress.slice(0, separator) : rawAddress;
    const gatewayPort = separator > 0 ? rawAddress.slice(separator + 1) : '';
    if (gatewayHost.startsWith('[') && gatewayHost.endsWith(']')) gatewayHost = gatewayHost.slice(1, -1);
    let tgUrl = `tg://socks?server=${encodeURIComponent(gatewayHost)}&port=${encodeURIComponent(gatewayPort)}`;
    if (value.gateway.mobile_ready && value.gateway.username) {
      tgUrl += `&username=${encodeURIComponent(value.gateway.username)}&password=${encodeURIComponent(value.gateway.password || '')}`;
    }
    if ($('telegram-gateway')) $('telegram-gateway').href = tgUrl;
    const gatewayStats = $('gateway-stats');
    if (gatewayStats) {
      const pause = publicPauseText(value.gateway);
      const summary = t('gateway.stats', {proxies:fmt(value.gateway.proxies), connections:fmt(value.gateway.connections)});
      gatewayStats.innerHTML = `<span class="pool-dot"></span>${esc([summary, pause].filter(Boolean).join(' · '))}`;
      gatewayStats.title = pause ? t('workspace.pause.note') : '';
    }

    const gwPool = $('gw-pool-size');
    if (gwPool) animateNumber(gwPool, value.gateway.proxies || 0);
    const gwConns = $('gw-conns-size');
    if (gwConns) animateNumber(gwConns, value.gateway.connections || 0);

    const gwTgLink = $('gw-tg-link');
    if (gwTgLink) gwTgLink.href = tgUrl;
    const mobileTgLink = $('mobile-tg-btn-link');
    if (mobileTgLink) mobileTgLink.href = tgUrl;

    const renderQr = node => {
      if (!node) return;
      if (!value.gateway.mobile_ready) {
        node.dataset.qrUnavailable = '1';
        delete node.dataset.qrValue;
        node.classList.remove('has-qr');
        node.innerHTML = `
          <div class="qr-placeholder-wrap" title="${esc(t('connect.lanOptIn'))}">
            <div class="qr-placeholder-icon">📱</div>
            <div class="qr-placeholder-title">${esc(t('gateway.lanModeTitle'))}</div>
            <div class="qr-placeholder-desc">${esc(t('connect.lanOptIn'))}</div>
          </div>
        `;
        return;
      }
      delete node.dataset.qrUnavailable;
      if (node.dataset.qrValue !== tgUrl) {
        const svg = makeQR(tgUrl);
        if (!svg) {
          delete node.dataset.qrValue;
          node.classList.remove('has-qr');
          node.innerHTML = `<p class="text-muted text-sm">${esc(t('gateway.qrTooLong'))}</p>`;
          return;
        }
        node.dataset.qrValue = tgUrl;
        node.classList.add('has-qr');
        node.innerHTML = svg;
      }
    };
    renderQr($('gw-tg-qr'));
    renderQr($('mobile-tg-qr-box'));
  } else {
    if ($('gateway-address')) $('gateway-address').textContent = '—';
    ['copy-gateway', 'copy-gateway-hero'].forEach(id => { if ($(id)) $(id).disabled = true; });
    ['telegram-gateway', 'gw-tg-link', 'mobile-tg-btn-link'].forEach(id => {
      const link = $(id);
      if (!link) return;
      link.removeAttribute('href');
      link.setAttribute('aria-disabled', 'true');
    });
    ['gw-tg-qr', 'mobile-tg-qr-box'].forEach(id => {
      const node = $(id);
      if (!node) return;
      delete node.dataset.qrValue;
      delete node.dataset.qrUnavailable;
      node.classList.remove('has-qr');
      node.innerHTML = `
        <div class="qr-placeholder-wrap">
          <div class="qr-placeholder-icon">⚡</div>
          <div class="qr-placeholder-title">${esc(t('gateway.offline'))}</div>
        </div>
      `;
    });
    if ($('gateway-stats')) {
      $('gateway-stats').textContent = t('gateway.offline');
      $('gateway-stats').removeAttribute('title');
    }
  }
  if ($('api-example')) $('api-example').textContent = value.api ? `${value.api}/random?protocol=socks5&format=txt` : '';
  const snapshotUnavailable = exportReport.reader_state === 'broken' ||
    Boolean(exportReport.profile && (snapshot.stale || snapshot.state === 'error'));
  document.querySelectorAll('[data-download]').forEach(node => { node.disabled = Boolean(node.dataset.downloadBusy) || snapshotUnavailable || !(value.downloads || []).includes(node.dataset.download) || (value.running && progress.phase === 'exporting'); });
  document.querySelectorAll('[data-copy-config]').forEach(node => {
    node.disabled = snapshotUnavailable || value.running || !(value.downloads || []).includes(node.dataset.copyConfig);
  });
  ['singbox.json', 'clash.yaml'].forEach(name => {
    const button = $(name === 'singbox.json' ? 'btn-copy-singbox' : 'btn-copy-clash');
    if (button) button.disabled = snapshotUnavailable || !(value.downloads || []).includes(name) || value.running;
  });
  if ($('copy-page')) $('copy-page').disabled = snapshotUnavailable || value.running;
  if ($('action-copy-selected')) $('action-copy-selected').disabled = snapshotUnavailable || value.running;
  document.querySelectorAll('[data-copy-proxy]').forEach(node => {
    node.disabled = snapshotUnavailable || node.dataset.fresh !== 'true' || node.getAttribute('aria-busy') === 'true';
  });
  // A stale/error snapshot cannot be rebuilt into a useful export from the UI;
  // the user must re-check first. A partial snapshot remains explicitly labelled
  // and can still be exported as a partial result.
  if ($('export')) {
    const exportBtn = $('export');
    exportBtn.disabled = snapshotUnavailable || value.running;
    exportBtn.title = snapshotUnavailable ? t('results.exportStale') : (value.running ? t('results.exportRunning') : '');
  }
  if ($('action-export-selected')) $('action-export-selected').disabled = snapshotUnavailable || value.running;
  const report = progress.sources ? progress : value.sources || {};
  renderSources(report, value.source_urls || [], value.source_keys || [], (value.export || {}).source_quality || {});
  followPublishedResults(value, marksChanged);
}

function markHistoryKey(entries) {
  // Compare only public action metadata. An edit or undo from another
  // window can change the matching rows without changing the publication.
  return JSON.stringify(entries.filter(item => item.kind === 'annotations')
    .map(item => [item.id, Boolean(item.undone)]));
}

function followPublishedResults(value, marksChanged = false) {
  const report = value.export || {};
  const finished = value.job?.id && !value.running ? value.job.id : null;
  const completed = finished && finished !== lastFinished && (value.job.action !== 'collect' || value.pending_rechecks?.done > 0);
  if (finished) lastFinished = finished;
  // A forecast horizon may change without any rows expiring. Only refresh
  // the table for changes that actually affect its contents or status.
  const key = JSON.stringify([report.generation, report.generated_at, report.profile,
    report.reader_state, report.state, report.available, report.expired_count, report.rows_total]);
  const changed = lastResultPublication !== null && lastResultPublication !== key;
  lastResultPublication = key;
  if (currentTab !== 'results') return;
  const scanning = value.running && value.progress?.phase === 'scanning' && Date.now() - lastLiveReload > 5000;
  if (!changed && !completed && !scanning && !marksChanged) return;
  if (document.hidden) {
    resultsWhenVisible = true;
    return;
  }
  lastLiveReload = Date.now();
  loadResults();
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden || !resultsWhenVisible) return;
  resultsWhenVisible = false;
  if (currentTab === 'results') loadResults();
});

const providerCell = row => row.provider ? `${esc(row.provider.org.length > 28 ? row.provider.org.slice(0, 27) + '…' : row.provider.org)}${row.provider.hosting ? ` <span class="badge subtle">${esc(t('provider.hosting'))}</span>` : ''}` : '—';
function networkTypeCell(row) {
  if (!row.network_type) return '—';
  const key = row.network_type === 'unknown' ? 'unspecified' : row.network_type;
  return esc(uiLabel('comparison.' + key));
}
// "DE → NL" when the proxy sends traffic out from another country than its own address.
const countryLabel = row => row.exit_country && row.exit_country !== row.country ? `${row.country || '?'} → ${row.exit_country}` : (row.country || '—');

function renderPublicationExpiry(report) {
  const root = $('publication-expiry');
  if (!root) return;

  const f = report?.freshness;
  const total = report?.rows_total;
  const states = ['complete', 'partial', 'empty', 'stale'];
  const counts = [total, f?.current, f?.after_5m, f?.after_15m, f?.after_60m];
  const timestamp = n => Number.isFinite(n) && n > 0 && n < 253402300800;
  const valid = report?.published === true && states.includes(report.state) &&
    counts.every((n, i) => Number.isSafeInteger(n) && n >= 0 && (!i || n <= counts[i - 1])) &&
    total > 0 && report.available === f.current && (f.current === 0
      ? f.next_expiry === null && f.last_expiry === null
      : report.state !== 'stale' && report.state !== 'empty' &&
        timestamp(f.next_expiry) && timestamp(f.last_expiry) && f.next_expiry <= f.last_expiry);
  if (!valid) {
    if (!root.hidden) root.hidden = true;
    return;
  }
  if (root.hidden) root.hidden = false;
  const locale = lang === 'ru' || lang === 'uk' ? lang : 'en';
  const expired = !f.current && (report.state_detail === 'all_expired' ||
    (report.state === 'stale' && !report.state_detail));
  const signature = [locale, expired, ...counts, f.next_expiry, f.last_expiry].join('|');
  if (root.dataset.expiryView === signature) return;

  // Preserve the native disclosure's open state and keyboard focus across polls.
  if (!root.querySelector('details')) {
    root.innerHTML = `<details class="advanced-accordion">
      <summary></summary>
      <div class="accordion-content">
        <p class="expiry-forecast"></p>
        <p class="expiry-dates hint"></p>
        <p class="expiry-scope hint"></p>
      </div>
    </details>`;
  }
  const text = (en, ru, uk) => locale === 'ru' ? ru : locale === 'uk' ? uk : en;
  const heading = expired
    ? text('Snapshot expired', 'Срок действия снимка истёк', 'Строк дії знімка минув')
    : f.current
      ? text('Current measurements in the full snapshot', 'Актуальные замеры во всём снимке', 'Актуальні вимірювання в усьому знімку')
      : text('No current measurements in the snapshot', 'В снимке нет актуальных замеров', 'У знімку немає актуальних вимірювань');
  const of = text('of', 'из', 'із');
  root.querySelector('summary').textContent = `${heading} · ${fmt(f.current)} ${of} ${fmt(total)}`;
  const forecast = [[5, f.after_5m], [15, f.after_15m], [60, f.after_60m]].map(([minutes, n]) =>
    text(`In ${minutes} min`, `Через ${minutes} мин`, `Через ${minutes} хв`) + ' — ' + fmt(n));
  root.querySelector('.expiry-forecast').textContent =
    text('Still current', 'Останутся актуальными', 'Залишаться актуальними') + ' · ' + forecast.join(' · ');

  const dates = root.querySelector('.expiry-dates');
  dates.hidden = f.current === 0;
  if (f.current) {
    const time = new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeStyle: 'medium'});
    const next = text('Next expiry', 'Первый замер устареет', 'Перше вимірювання застаріє');
    const last = text('Last expiry', 'Последний', 'Останнє');
    dates.textContent = `${next} — ${time.format(f.next_expiry * 1000)} · ${last} — ${time.format(f.last_expiry * 1000)}`;
  } else {
    dates.textContent = '';
  }
  root.querySelector('.expiry-scope').textContent = text(
    'Local time. The forecast covers the entire published snapshot, regardless of table filters. It assumes no new checks and cannot guarantee network availability.',
    'Время местное. Прогноз охватывает весь опубликованный снимок независимо от фильтров таблицы. Он рассчитан без новых проверок и не гарантирует доступность сети.',
    'Час місцевий. Прогноз охоплює весь опублікований знімок незалежно від фільтрів таблиці. Він розрахований без нових перевірок і не гарантує доступності мережі.'
  );
  root.dataset.expiryView = signature;
}

function renderBreakdown(breakdown) {
  const node = $('breakdown');
  const groups = breakdown ? [['protocols', breakdown.protocols || {}], ['countries', breakdown.countries || {}]] : [];
  const html = groups.map(([name, counts]) => {
    const items = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 12);
    if (!items.length) return '';
    const label = key => key === '??' ? t('breakdown.unknown') : name === 'protocols' ? key.toUpperCase() : key;
    return `<div><b>${esc(t('breakdown.' + name))}</b>${items.map(([key, count]) => `<span class="pill">${esc(label(key))} <em>${esc(fmt(count))}</em></span>`).join('')}</div>`;
  }).join('');
  node.innerHTML = html;
  node.classList.toggle('hidden', !html);
}

function renderSources(report, urls, keys=[], quality={}) {
  const sourceRows = report.sources || [];
  const doneCount = sourceRows.filter(row => row.complete).length;
  const statusEl = $('sources-status');
  if (report.denylist_error) {
    statusEl.className = 'badge fail';
    statusEl.textContent = t('report.denylistError');
  } else if (sourceRows.length) {
    statusEl.className = doneCount === sourceRows.length ? 'badge success' : 'badge subtle';
    statusEl.textContent = t('report.loaded', {done: doneCount, total: sourceRows.length});
  } else {
    statusEl.className = 'badge subtle';
    statusEl.textContent = t('report.none');
  }

  $('source-rows').innerHTML = sourceRows.length ? sourceRows.map(row => {
    const label = row.source ? urls[row.source - 1] || t('report.source', {number:row.source}) : t('report.ownList');
    const stats = quality[row.source ? keys[row.source - 1] : 'local'];
    const working = stats ? `<span class="text-teal font-semibold">${fmt(stats.passed)}</span> <span class="text-muted">/ ${fmt(stats.checked)}</span>` : '—';

    let statusBadge = '';
    if (row.complete) {
      if (row.rows === 0) {
        statusBadge = `<span class="badge status-badge subtle">${esc(t('report.statusEmpty'))}</span>`;
      } else if (row.rows === row.invalid) {
        statusBadge = `<span class="badge status-badge warn"><span class="badge-icon">!</span> ${esc(t('report.statusNoValid'))}</span>`;
      } else if (row.blocked && row.blocked >= row.rows) {
        statusBadge = `<span class="badge status-badge warn"><span class="badge-icon">⊘</span> ${esc(t('report.statusBlocked'))}</span>`;
      } else {
        statusBadge = `<span class="badge status-badge pass"><span class="badge-icon">✓</span> ${esc(t('report.statusDone'))}</span>`;
      }
    } else {
      const errText = row.error || t('report.statusError');
      statusBadge = `<span class="badge status-badge fail" title="${esc(row.error || '')}"><span class="badge-icon">✕</span> ${esc(errText.length > 20 ? errText.slice(0, 19) + '…' : errText)}</span>`;
    }

    const blockedBadge = (row.blocked && row.blocked > 0)
      ? `<span class="badge status-badge warn">${fmt(row.blocked)}</span>`
      : `<span>0</span>`;

    const rejectedVal = row.invalid > 0
      ? `<span class="text-muted-warn">${fmt(row.invalid)}</span>`
      : `${fmt(0)}`;

    return `<tr>
      <td title="${esc(label)}" class="source-url-cell">${esc(label)}</td>
      <td>${fmt(row.rows)}</td>
      <td>${rejectedVal}</td>
      <td>${blockedBadge}</td>
      <td>${statusBadge}</td>
      <td>${working}</td>
    </tr>`;
  }).join('') : `<tr><td colspan="6" class="empty">${esc(t('report.empty'))}</td></tr>`;
}

let stateTag = null;
let stateRevision = 0;
let lastHiddenPoll = 0;

function receiveState(value, etag) {
  stateRevision++;
  stateTag = etag || null;
  try {
    renderState(value);
  } catch (error) {
    // A broken panel must not be reported as the whole app being offline.
    console.error(error);
  }
}

// Explicit refresh after an action and fallback for browsers without streams.
async function poll() {
  if (polling) return;
  if (document.hidden) {
    if ($('local-alerts')?.dataset?.enabled !== 'true' || Date.now() - lastHiddenPoll < 15000) return;
    lastHiddenPoll = Date.now();
  }
  polling = true;
  const revision = stateRevision;
  try {
    const answer = await api('/api/state', undefined, {etag: stateTag});
    if (answer !== UNCHANGED && revision === stateRevision) receiveState(answer.value, answer.etag);
  } catch (error) {
    if (revision !== stateRevision) return;
    stateTag = null;
    collectPollFailed(error);
    const gwBadge = document.querySelector('.gateway-status-badge');
    const gwPulse = document.querySelector('.status-pulse-large');
    if (gwBadge) {
      gwBadge.textContent = t('gateway.offline');
      gwBadge.classList.toggle('online', false);
      gwBadge.classList.toggle('offline', true);
    }
    if (gwPulse) gwPulse.style.display = 'none';

    const phaseEl = $('phase');
    if (phaseEl) {
      const message = t(error?.code === 'session_required' ? 'error.session' : 'phase.offline');
      if (phaseEl.textContent !== message) phaseEl.textContent = message;
      phaseEl.dataset.phase = 'offline';
    }
    const monitorCard = document.querySelector('.monitor');
    if (monitorCard) monitorCard.dataset.phase = 'offline';
  }
  finally { polling = false; }
}

async function readStateStream(controller, onState) {
  const {signal} = controller;
  let timeout;
  function heartbeat() {
    clearTimeout(timeout);
    timeout = setTimeout(() => controller.abort(), 25000);
  }
  heartbeat();
  try {
    const response = await guiFetch('/api/state/stream', {
      signal, cache: 'no-store', headers: {Accept: 'text/event-stream'}
    });
    if (!response.ok || !response.body?.getReader ||
        !response.headers.get('Content-Type')?.startsWith('text/event-stream')) return;
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (!signal.aborted) {
      const {value, done} = await reader.read();
      if (done || signal.aborted) break;
      heartbeat();
      buffer += decoder.decode(value, {stream:true});
      // This endpoint emits one JSON line per complete snapshot. Chunks can
      // split anywhere, including inside a UTF-8 character or the separator.
      let end;
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        if (frame.startsWith(':')) continue;
        const match = /^event: state\nid: ([0-9a-f]{24})\ndata: ([\s\S]+)$/.exec(frame);
        if (!match) return;
        onState(JSON.parse(match[2]), '"' + match[1] + '"');
      }
    }
  } finally {
    clearTimeout(timeout);
    controller.abort();
  }
}

function startStateUpdates() {
  const supported = typeof ReadableStream !== 'undefined' && typeof TextDecoder !== 'undefined'
    && typeof AbortController !== 'undefined';
  let generation = 0, stream, timer;
  function stop() {
    generation++;
    clearTimeout(timer);
    stream?.abort();
  }

  function start() {
    stop();
    const current = generation;
    if (document.hidden) {
      if ($('local-alerts')?.dataset?.enabled === 'true') {
        // Preserve the explicit background alerts preference without keeping
        // a streaming connection or an active scan timer open.
        const check = () => {
          poll();
          timer = setTimeout(check, 15000);
        };
        timer = setTimeout(check, 15000);
      }
      return;
    }
    let retryAt = 0, wait = 1000, delay = 2000;
    async function update() {
      if (current !== generation) return;
      if (supported && Date.now() >= retryAt) {
        stream = new AbortController();
        try {
          await readStateStream(stream, (value, tag) => {
            if (current !== generation) return;
            wait = 1000;
            if (tag !== stateTag) receiveState(value, tag);
          });
        } catch {
          // Transport failure, timeout or malformed frame: fetch a full
          // state, keep polling and retry the stream with capped backoff.
        }
        if (current !== generation) return;
        retryAt = Date.now() + wait;
        wait = Math.min(wait * 2, 30000);
      }
      const previous = stateTag;
      await poll();
      if (current !== generation) return;
      delay = state.running || stateTag !== previous ? 2000 : Math.min(delay * 2, 15000);
      const next = supported ? Math.min(delay, Math.max(0, retryAt - Date.now())) : delay;
      timer = setTimeout(update, next);
    }
    update();
  }

  document.addEventListener('visibilitychange', start);
  window.addEventListener('pagehide', stop);
  window.addEventListener('pageshow', event => { if (event.persisted) start(); });
  start();
}

const selectedProxies = new Set();
const selectedMeasurements = new Map();

function selectedMeasurement(proxy) {
  return selectedMeasurements.get(proxy) || null;
}

function useExplicitSelection() {
  resultState.scope = 'selected';
  if ($('results-scope-select')) $('results-scope-select').value = 'selected';
}

function selectMeasurements(data, checked, index = null) {
  if (resultState.loading || data !== resultData || !data?.scope_digest ||
      resultState.digest !== data.scope_digest || !data.rows.length) {
    updateSelectionUI();
    return;
  }
  const rows = index === null ? data.rows : [data.rows[index]];
  if (!rows[0]) return;
  if (window.PWBSelection.select(selectedProxies, selectedMeasurements,
      rows, (data.offset || 0) + (index ?? 0), checked)) {
    // Removing the final check must not expand the next action to the full page.
    useExplicitSelection();
  } else toast(t('picked.limit'),true);
  updateSelectionUI();
}

function updateSelectionUI() {
  const bar = $('selection-action-bar');
  const countBadge = $('selection-count');
  const selectAll = $('select-all-proxies');
  const count = selectedProxies.size;
  if (!count) selectedMeasurements.clear();
  const checkboxes = document.querySelectorAll('.proxy-select-box');
  let checked = 0;
  const here = new Set();
  for (const box of checkboxes) {
    const proxy = box.dataset.proxy;
    box.checked = selectedProxies.has(proxy);
    if (box.checked) {
      ++checked;
      here.add(proxy);
    }
  }
  if (selectAll) {
    selectAll.checked = checked > 0 && checked === checkboxes.length;
    selectAll.indeterminate = checked > 0 && checked < checkboxes.length;
  }
  if (bar) {
    const isVisible = count > 0 || (currentTab === 'results' && checkboxes.length > 0);
    bar.classList.toggle('hidden', !isVisible);
    bar.classList.toggle('active', isVisible);
    bar.classList.toggle('no-selection', count === 0);
    bar.setAttribute('aria-hidden', String(!isVisible));
    bar.setAttribute('data-bulk-scope',resultState.scope);
  }
  if (countBadge) {
    countBadge.textContent = t('picked.review', {count:fmt(count)});
    countBadge.disabled = !count;
    countBadge.title = t('picked.here', {here:fmt(here.size), other:fmt(count - here.size)});
  }
  document.dispatchEvent?.(new Event('pwb:selection'));
}

function setupSelectionCollection(parent, draft) {
  const panel = $('picked-collection');
  if (!panel) return;
  const launch = $('selection-to-collection'), close = $('picked-collection-close');
  const input = $('picked-collection-name'), status = $('picked-collection-status');
  const members = $('picked-collection-members'), check = $('picked-collection-check');
  const submit = $('picked-collection-create'), view = $('picked-collection-view');
  const target = $('picked-collection-target'), chooser = $('picked-collection-chooser');
  const field = $('picked-collection-field');
  let session = null, seq = 0, writing = false;

  function destinations(selected = '') {
    const active = collectionsState.items.filter(item => item.kind === 'private' && !item.archived);
    const names = new Set(), duplicates = new Set();
    for (const item of active) {
      if (names.has(item.name)) duplicates.add(item.name);
      names.add(item.name);
    }
    target.innerHTML = `<option value="">${esc(t('pickedList.new'))}</option>` + active.map(item => {
      const suffix = duplicates.has(item.name) ? ' · ' + item.id : '';
      return `<option value="${esc(item.id)}">${esc(collectionLabel(item) + suffix)}</option>`;
    }).join('');
    session.destinations = new Map(active.map(item => [item.id,item.name]));
    target.value = session.destinations.has(selected) ? selected : '';
    chooser.hidden = !active.length;
  }

  function showMembers(known) {
    const rows = items => items.map(item => `<code class="maint-row">${esc(item.proxy)}</code>`).join('');
    const {items} = session;
    if (known?.size) {
      const fresh = items.filter(item => !known.has(item.proxy));
      const kept = items.filter(item => known.has(item.proxy));
      const label = (key,n) => esc(t(key,{count:fmt(n)}));
      const added = fresh.length ? `<strong>${label('pickedList.fresh',fresh.length)}</strong>` : '';
      members.innerHTML = added + rows(fresh) +
        `<strong>${label('pickedList.known',kept.length)}</strong>` + rows(kept);
    } else {
      members.innerHTML = rows(items);
    }
    members.scrollTop = 0;
  }

  function reset() {
    ++seq;
    session.review = null;
    if (session.known) showMembers();
    session.known = null;
    submit.disabled = true;
    check.disabled = !target.value && !input.value.trim();
    field.hidden = !!target.value;
    submit.textContent = t(target.value ? 'pickedList.add' : 'restoreList.create');
    status.textContent = t(target.value ? 'pickedList.compare' : check.disabled ? 'col.newName' : 'pickedList.review');
  }

  function unchanged() {
    const current = draft();
    return current && current.length === session.items.length &&
      current.every((item,i) => item.detail_token === session.items[i].detail_token && item.proxy === session.items[i].proxy);
  }

  function showError(error, saving) {
    reset();
    if (error.code === 'selection_changed') {
      session.stale = true;
      target.disabled = input.disabled = check.disabled = true;
      status.textContent = t('pickedList.stale');
    } else if (error.code === 'collection_changed') {
      const request = seq, selected = target.value;
      status.textContent = t('pickedList.changed');
      loadCollections().then(() => {
        if (request !== seq || !panel.open) return;
        destinations(selected);
        reset();
        status.textContent = t('pickedList.changed');
      });
    } else if (error.code === 'name_conflict') {
      status.textContent = t('restoreList.nameConflict');
      input.focus();
    } else {
      status.textContent = t(saving ? 'pickedList.uncertain' : 'pickedList.failed');
    }
  }

  async function preview() {
    if (!session || session.saved || session.stale || writing || !panel.open) return;
    reset();
    if (check.disabled) return;
    if (!unchanged()) { showError({code:'selection_changed'}); return; }
    const request = seq;
    const destination = target.value ? {collection:target.value} : {name:input.value.trim()};
    const payload = {...destination,items:session.items};
    check.disabled = true;
    status.textContent = t('activity.loading');
    try {
      const data = await api('/api/collections/from-selection-preview',payload);
      if (request !== seq || !panel.open) return;
      if (!unchanged()) { showError({code:'selection_changed'}); return; }
      if (data.members !== payload.items.length) throw new Error();
      check.disabled = false;
      if (payload.collection) {
        if (data.kind !== 'private' || data.collection !== payload.collection || !data.name ||
            !Array.isArray(data.already)) throw new Error();
        if (session.destinations.get(payload.collection) !== data.name) {
          showError({code:'collection_changed'});
          return;
        }
        const known = new Set(data.already);
        if (known.size !== data.already.length || data.added !== data.members - known.size ||
            payload.items.filter(item => known.has(item.proxy)).length !== known.size) throw new Error();
        session.known = known;
        showMembers(known);
        status.textContent = t(data.added ? 'pickedList.ready' : 'pickedList.allKnown',
          {name:data.name,count:fmt(data.added),known:fmt(known.size)});
        if (!data.added) return;
      } else {
        if (data.name !== payload.name) throw new Error();
        status.textContent = t('restoreList.ready',{name:data.name,count:fmt(data.members)});
      }
      if (!data.preview_token) throw new Error();
      session.name = data.name;
      session.review = {...payload,confirm_count:payload.collection ? data.added : data.members,
                        preview_token:data.preview_token};
      submit.disabled = false;
      submit.focus();
    } catch (error) {
      if (request === seq && panel.open) showError(error,false);
    }
  }

  launch.onclick = () => {
    if (panel.open || writing || launch.disabled) return;
    const items = draft();
    if (!items?.length || items.some(item => !item.detail_token)) {
      toast(t('pickedList.stale'),true);
      return;
    }
    session = {items};
    input.value = '';
    input.disabled = target.disabled = false;
    view.hidden = true;
    submit.hidden = check.hidden = false;
    $('picked-collection-size').textContent = t('pickedList.count',{count:fmt(items.length)});
    destinations();
    showMembers();
    reset();
    panel.showModal();
    panel.scrollTop = 0;
    (chooser.hidden ? input : target).focus();
  };
  input.oninput = target.onchange = () => { if (session && !writing && !session.stale) reset(); };
  input.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing && !check.disabled) {
      event.preventDefault();
      return preview();
    }
  };
  check.onclick = preview;
  submit.onclick = async () => {
    if (!session?.review || !panel.open || writing || submit.disabled) return;
    if (!unchanged()) { showError({code:'selection_changed'}); return; }
    const body = session.review;
    if ((body.collection || '') !== target.value || (!body.collection && body.name !== input.value.trim())) {
      reset();
      return;
    }
    const request = ++seq;
    session.review = null;
    writing = close.disabled = input.disabled = target.disabled = check.disabled = submit.disabled = true;
    status.textContent = t('restoreList.saving');
    try {
      const data = await api('/api/collections/from-selection',body);
      if (data.kind !== 'private' || !data.collection || data.name !== session.name ||
          data.members !== body.items.length || (body.collection &&
          (data.collection !== body.collection || data.added !== body.confirm_count))) throw new Error();
      await loadCollections();
      if (request !== seq || !panel.open) return;
      session.saved = data.collection;
      status.textContent = body.collection
        ? t('pickedList.done',{name:data.name,count:fmt(data.added),known:fmt(session.known.size)})
        : t('restoreList.done',{name:data.name,count:fmt(data.members)});
      chooser.hidden = field.hidden = submit.hidden = check.hidden = true;
      view.hidden = false;
      view.focus();
    } catch (error) {
      if (request === seq && panel.open) showError(error,true);
    } finally {
      writing = close.disabled = false;
      target.disabled = input.disabled = !!session?.stale;
    }
  };
  view.onclick = async () => {
    const id = session?.saved;
    if (!id || writing) return;
    panel.close();
    parent.close();
    showTab('sources');
    await loadCollections(id);
    const box = $('collection-members-box');
    if (currentTab === 'sources' && box?.open && collectionsState.detailId === id) {
      $('collection-browse').focus({preventScroll:true});
      box.scrollIntoView({block:'start'});
    }
  };
  close.onclick = () => { if (!writing) panel.close(); };
  panel.addEventListener('cancel', event => { if (writing) event.preventDefault(); });
  panel.addEventListener('close', () => {
    if (panel.open) return;
    ++seq;
    session = null;
    input.value = target.innerHTML = status.textContent = members.innerHTML = '';
  });
}

function setupSelectionReview() {
  const panel = $('selection-review'), opener = $('selection-count');
  if (!panel || !opener) return;
  const search = $('selection-search'), where = $('selection-location'), order = $('selection-order');
  const entries = $('selection-entries'), range = $('selection-range'), status = $('selection-status');
  const save = $('selection-save'), remove = $('selection-remove-matching'), keep = $('selection-keep-matching');
  const revert = $('selection-revert'), create = $('selection-to-collection');
  let current = null, page = null;
  const size = 15;

  setupSelectionCollection(panel, () => {
    if (!panel.open || !valid()) return null;
    return [...current.original.values()].filter(item => !current.removed.has(item.proxy))
      .map(({proxy,detail_token}) => ({proxy,detail_token}));
  });

  function valid() {
    return current && current.digest === resultState.digest && current.digest === resultState.selectionScope &&
      current.original.size === selectedMeasurements.size &&
      [...current.original].every(([proxy,row]) => selectedMeasurement(proxy) === row);
  }
  function invalidate() {
    current = page = null;
    entries.innerHTML = '';
    create.disabled = save.disabled = remove.disabled = keep.disabled = revert.disabled = true;
    search.disabled = where.disabled = order.disabled = true;
    displayPageRange('picked-',range,null);
    range.textContent = '';
    status.textContent = t('picked.changed');
  }
  function summarize() {
    const removed = current.removed;
    const left = current.original.size - removed.size;
    create.disabled = !left;
    status.textContent = t('picked.summary',{count:fmt(left),removed:fmt(removed.size)});
    save.textContent = t(left ? 'picked.saveCount' : 'results.clearSelection',{count:fmt(left)});
    revert.disabled = !removed.size;
    remove.disabled = !current.matches.some(item => !removed.has(item.proxy));
    keep.disabled = !current.matches.length || current.matches.length === current.original.size;
  }
  function draw(offset = 0) {
    if (!current) return;
    const rows = current.matches.slice(offset,offset+size);
    page = {rows, offset, matched:current.matches.length, limit:size};
    displayPageRange('picked-',range,page);
    entries.innerHTML = rows.map((row,index) => {
      const shown = current.visible.has(row.proxy);
      const info = [t(shown ? 'scope.page' : 'picked.other')];
      if (row.country) info.push(row.country);
      if (Number.isFinite(row.latency_ms) && row.latency_ms >= 0) info.push(ms(fmt(row.latency_ms)));
      if (Number.isSafeInteger(row.access_revision)) info.push(t('measure.revision',{number:fmt(row.access_revision)}));
      return `<label class="maint-row"><input type="checkbox" data-picked="${index}" ${current.removed.has(row.proxy) ? '' : 'checked'}>
        <span class="picked-label"><code>№${fmt(row.position)} · ${esc(row.proxy)}</code>
          <small>${esc(info.join(' · '))}</small></span></label>`;
    }).join('');
    entries.scrollTop = 0;
    entries.querySelectorAll('[data-picked]').forEach(box => {
      box.onchange = () => {
        if (!current || page?.rows !== rows) return;
        const proxy = rows[Number(box.dataset.picked)].proxy;
        if (box.checked) current.removed.delete(proxy);
        else current.removed.add(proxy);
        summarize();
      };
    });
    summarize();
  }
  function filter() {
    if (!current) return;
    current.matches = window.PWBSelection.filter(current.original,current.visible,
      {q:search.value.trim(),where:where.value,order:order.value});
    draw();
  }
  opener.onclick = () => {
    if (panel.open || resultState.loading || !resultState.digest || !selectedProxies.size) return;
    if (selectedProxies.size !== selectedMeasurements.size || resultState.digest !== resultState.selectionScope) {
      toast(t('picked.changed'),true);
      return;
    }
    current = {digest:resultState.digest,original:new Map(selectedMeasurements),removed:new Set(),
      visible:new Set(resultData.rows.map(row => row.proxy))};
    search.disabled = where.disabled = order.disabled = save.disabled = false;
    search.value = '';
    where.value = 'all';
    order.value = 'selected';
    filter();
    panel.showModal();
    panel.scrollTop = 0;
    search.focus();
  };
  search.oninput = where.onchange = order.onchange = filter;
  bindPageControls('picked-', () => page, draw);
  remove.onclick = () => {
    if (!current || remove.disabled) return;
    for (const item of current.matches) current.removed.add(item.proxy);
    draw(page.offset);
  };
  keep.onclick = () => {
    if (!current || keep.disabled) return;
    current.removed = new Set(current.original.keys());
    for (const item of current.matches) current.removed.delete(item.proxy);
    draw(page.offset);
  };
  revert.onclick = () => {
    if (!current) return;
    current.removed.clear();
    draw(page.offset);
  };
  save.onclick = () => {
    if (!panel.open || save.disabled) return;
    if (!valid()) { invalidate(); return; }
    if (resultState.loading) { status.textContent = t('picked.loading'); return; }
    for (const proxy of current.removed) {
      selectedProxies.delete(proxy);
      selectedMeasurements.delete(proxy);
    }
    useExplicitSelection();
    panel.close();
    updateSelectionUI();
  };
  $('selection-close').onclick = $('selection-cancel').onclick = () => panel.close();
  panel.addEventListener('close', () => {
    if (panel.open) return;
    current = page = null;
    entries.innerHTML = search.value = status.textContent = '';
  });
  document.addEventListener('pwb:selection', () => {
    if (panel.open && current && !valid()) invalidate();
  });
}

function telegramResultLink(proxy) {
  if (!proxy.startsWith('socks5://')) return '';
  const {host, port} = splitGatewayAddress(proxy.slice('socks5://'.length));
  if (!host || !/^\d{1,5}$/.test(port) || Number(port) < 1 || Number(port) > 65535) return '';
  return `tg://socks?server=${encodeURIComponent(host)}&port=${port}`;
}

function checkRatio(history) {
  const {checks, passes} = history || {};
  if (!Number.isSafeInteger(checks) || checks <= 0 ||
      !Number.isSafeInteger(passes) || passes < 0 || passes > checks) return '—';
  return `${fmt(passes)}/${fmt(checks)}`;
}

function renderResultsError(error) {
  renderReadWarning(null);
  updateRankingTools(null);
  const rowsContainer = $('result-rows');
  if (!rowsContainer) return;
  rowsContainer.innerHTML = `<tr><td colspan="16" class="empty"><div class="empty-table-state">` +
    `<div class="empty-table-icon">⚠️</div>` +
    `<div class="empty-table-title">${esc(error && error.message ? error.message : t('error.app'))}</div>` +
    `<button type="button" class="button light chip" id="results-retry">${esc(t('results.retry'))}</button></div></td></tr>`;
  const retry = $('results-retry');
  if (retry) retry.onclick = () => loadResults();
}

function setupPersonalFilters() {
  const panel = $('personal-filters');
  if (!panel) return;
  $('result-mark').onchange = () => { offset = 0; loadResults(); };
  $('result-tag').oninput = scheduleResults;
  $('result-note-search').oninput = scheduleResults;
  $('result-marks-clear').onclick = () => changeResultFilter('clear_marks');
  $('result-rows').addEventListener('click', event => {
    const button = event.target.closest('[data-result-tag]');
    if (!button || resultState.loading) return;
    $('result-tag').value = button.dataset.resultTag;
    panel.open = true;
    offset = 0;
    loadResults();
  });
}

function updateTagSuggestions(tags) {
  const list = $('result-tag-suggestions');
  if (!list) return;
  const items = Array.isArray(tags) ? tags : [];
  const key = JSON.stringify(items);
  if (list.dataset.values === key) return;
  list.dataset.values = key;
  list.innerHTML = items.map(tag => `<option value="${esc(tag)}"></option>`).join('');
}

function renderFreshFile(data, report) {
  const box = $('fresh-file');
  if (!box) return;
  const total = report?.rows_total || 0;
  const partial = report?.published && report.available > 0 && report.available < total;
  for (const id of ['archive-warning', 'mobile-archive-warning', 'gateway-archive-warning']) {
    const warning = $(id);
    if (!warning) continue;
    warning.hidden = !partial;
    warning.textContent = partial ? t('freshFile.archive', {
      count: fmt(total - report.available), total: fmt(total)
    }) : '';
  }
  const info = data?.fresh_file;
  box.hidden = !info || data.view !== 'fresh' || !data.published || !data.scope_digest;
  const button = $('fresh-file-save');
  const choices = $('fresh-file-format');
  const busy = button.dataset.saving === '1';
  const unavailable = box.hidden || !report?.published || report.stale || report.generation !== data?.generation;
  const ready = !unavailable && info.rows > 0 && info.rows <= info.limit;
  button.disabled = busy || !ready;
  choices.disabled = button.disabled;
  if (box.hidden) return;
  button.textContent = busy ? t('freshFile.saving') : t('freshFile.save', {count:fmt(info.rows)});
  const hint = unavailable || !info.rows ? 'freshFile.none'
    : info.rows > info.limit ? 'freshFile.limit' : 'freshFile.scope';
  $('fresh-file-hint').textContent = t(hint, {limit:fmt(info.limit)});
  button.onclick = async () => {
    if (button.disabled || resultState.loading || data.scope_digest !== resultState.digest) return;
    const fmtKey = choices.value;
    const query = resultQuery();
    const scope = data.scope_digest;
    const revision = resultRevision;
    const changed = () => revision !== resultRevision || resultState.loading || scope !== resultState.digest ||
      state.export?.generation !== data.generation || !state.export?.published || state.export.stale;
    button.dataset.saving = '1';
    renderFreshFile(data, state.export);
    try {
      const response = await api('/api/results/fresh-download',
        {query, scope_digest:scope, format:fmtKey}, {download:true});
      if (response.status === 409 || changed()) {
        if (revision === resultRevision) loadResults();
        toast(t('freshFile.changed'), true);
        return;
      }
      if (!response.ok) throw new Error(t('freshFile.failed'));
      const blob = await response.blob();
      const count = Number(response.headers.get('X-Result-Count'));
      if (changed()) { toast(t('freshFile.changed'), true); return; }
      if (!blob.size || !Number.isSafeInteger(count) || count < 1) throw new Error(t('freshFile.failed'));
      await saveAsFallback(blob, 'fresh-results.' + fmtKey);
      toast(t('freshFile.saved', {count:fmt(count)}));
    } catch (error) {
      toast(error.message || t('freshFile.failed'), true);
    } finally {
      delete button.dataset.saving;
      renderFreshFile(resultData, state.export);
    }
  };
}

const resultFilterDefaults = {
  mark: '', tag: '', note_q: '',
  q: '', country: '', country_basis: '', country_unknown: '', quick: '', protocol: 'all', min_anonymity: 'any',
  max_latency: 0, hosting: '', network_type: '', stable_only: '', min_success: '0'
};
const resultFilterFields = {
  mark:'result-mark', tag:'result-tag', note_q:'result-note-search',
  q: 'result-search', country: 'result-country', protocol: 'result-protocol',
  min_anonymity: 'result-anon', max_latency: 'result-max-latency',
  hosting: 'result-hosting', network_type: 'result-network-type', stable_only: 'result-stable-only', min_success: 'result-min'
};
let previousResultFilters = null;

function filterContext(data) {
  // Undo belongs to one scope and the exact controls left by the action.
  return JSON.stringify([data?.generation, data?.profile, data?.collection, resultQuery(), activeResultChip()]);
}

function changeResultFilter(action) {
  if (resultState.loading || !resultData) return;
  const before = resultQuery();
  const chip = activeResultChip();
  let next = {...before, offset:0};
  let nextChip = chip;
  if (action === 'undo') {
    if (!previousResultFilters || previousResultFilters.context !== filterContext(resultData)) return;
    next = previousResultFilters.query;
    nextChip = previousResultFilters.chip;
    previousResultFilters = null;
  } else {
    if (action === 'all_rows') next.view = 'all';
    else if (action === 'rejected') next.view = 'rejected';
    else if (action === 'clear_marks') Object.assign(next, {mark:'', tag:'', note_q:''});
    else if (action === 'reset') {
      next = {...next, ...resultFilterDefaults, min_success:before.min_success};
      nextChip = 'all';
    } else if (Object.hasOwn(resultFilterDefaults, action)) {
      next[action] = resultFilterDefaults[action];
      const chipKey = {fast:'max_latency', elite:'min_anonymity', socks5:'protocol'}[chip] || 'quick';
      if (chipKey === action) nextChip = 'all';
    } else return;
  }
  for (const [key, id] of Object.entries(resultFilterFields)) {
    if (before[key] === next[key] || !$(id)) continue;
    $(id).value = key === 'hosting' ? (next[key] === 'hide' ? 'exclude' : 'keep') : (next[key] ?? '');
  }
  if (before.country !== next.country) resultCountryComboboxInstance?.syncFromInput();
  if (nextChip !== chip) {
    document.querySelectorAll('#results-filter-chips .filter-chip').forEach(button => {
      button.classList.toggle('active', button.dataset.filter === nextChip);
    });
  }
  setCountryRules(next.country_basis, next.country_unknown);
  resultState.view = next.view;
  offset = next.offset;
  if (action !== 'undo') previousResultFilters = {query:before, chip, context:filterContext(resultData)};
  clearTimeout(searchTimer);
  loadResults();
}

function unreadableResultsOnly(data) {
  return data?.skipped_invalid > 0 && data.filter_stats?.in_scope === 0;
}

function renderReadWarning(data) {
  const panel = $('result-read-warning');
  if (!panel) return;
  const message = $('result-read-message'), retry = $('result-read-retry'), backups = $('result-read-backups');
  const count = data?.skipped_invalid;
  panel.hidden = !Number.isSafeInteger(count) || count < 1;
  message.textContent = panel.hidden ? '' : t('recovery.skippedInvalid',{count:fmt(count)});
  retry.onclick = panel.hidden ? null : () => {
    if (!resultState.loading) return loadResults();
  };
  backups.onclick = panel.hidden ? null : () => {
    const heading = $('backup-list-heading');
    if (!heading || resultState.loading) return;
    showTab('help');
    heading.focus({preventScroll:true});
    heading.scrollIntoView({block:'center'});
  };
}

function renderResultFilters(data) {
  renderReadWarning(data);
  const summary = $('result-filter-summary');
  const help = $('result-filter-help');
  if (!summary || !help) return;
  const query = resultQuery();
  const usable = data && data.snapshot_state !== 'broken' && data.profile;
  if (!usable || previousResultFilters?.context !== filterContext(data)) previousResultFilters = null;
  const button = (action, text) => `<button class="button light chip" type="button" data-result-filter="${action}">${esc(text)}</button>`;
  const selected = id => $(id)?.selectedOptions?.[0]?.textContent || $(id)?.value || '';
  const caption = {
    mark: t('personal.mark'), tag: t('personal.tag'), note_q: t('personal.note'),
    country_basis:t('viewEdit.basis'), country_unknown:t('viewEdit.unknown'),
    q: t('recovery.search'), country: t('col.country'), protocol: t('recovery.protocol'),
    quick: t('recovery.quick'), max_latency: t('col.latency'), min_anonymity: t('col.anonymity'),
    hosting: t('recovery.hosting'), network_type: t('workspace.comparison.endpointType'),
    stable_only: t('workspace.stability.title'), min_success: t('col.success')
  };
  const labels = {
    mark: selected('result-mark'), tag: query.tag || '', note_q: t('personal.active'),
    country_basis:t('viewEdit.' + query.country_basis), country_unknown:t('viewEdit.' + query.country_unknown),
    q: query.q.slice(0, 100), country: query.country, protocol: query.protocol.toUpperCase(),
    quick: query.quick && t('filter.' + (query.quick === 'speed' ? 'withSpeed' : query.quick)),
    max_latency: query.max_latency > 0 ? t('recovery.latency', {value:fmt(query.max_latency)}) : '',
    min_anonymity: selected('result-anon'), hosting: selected('result-hosting'),
    network_type: selected('result-network-type'), stable_only: selected('result-stable-only'),
    min_success: selected('result-min')
  };
  const active = Object.keys(resultFilterDefaults).filter(key => key === 'min_success'
    ? Number(query[key]) > 0 : (query[key] ?? '') !== resultFilterDefaults[key]);
  const actions = active.map(key => button(key, key === 'min_success'
    ? t('recovery.threshold', {value:labels[key]}) : t('recovery.remove', {name:caption[key], value:labels[key]})));
  if (active.some(key => key !== 'min_success')) actions.push(button('reset', t('recovery.reset')));
  if (previousResultFilters) actions.push(button('undo', t('recovery.undo')));
  summary.innerHTML = usable && actions.length ? `<strong>${esc(t('recovery.active'))}</strong> ${actions.join(' ')}` : '';
  summary.hidden = !summary.innerHTML;
  const handle = event => {
    const target = event.target.closest('[data-result-filter]');
    if (target?.dataset.resultFilter === 'diagnostics') {
      showTab('help');
      const heading = $('diag-heading');
      heading.focus({preventScroll:true});
      heading.scrollIntoView({block:'center'});
    } else if (target) changeResultFilter(target.dataset.resultFilter);
  };
  summary.onclick = help.onclick = handle;
  const stats = data?.filter_stats;
  const counts = data?.counts || {};
  const messages = [];
  const byAttempt = query.quick && isAttemptFilter(query.quick);
  if (usable && byAttempt) {
    messages.push(esc(t(data.published ? 'filter.publishedAttempts' : 'filter.localAttempts')));
    messages.push(button('diagnostics', t('diag.inspect')));
  }
  if (data?.view === 'rejected' && data.total && stats) {
    const reasons = Object.entries(stats.rejected).filter(([, count]) => count > 0)
      .map(([key, count]) => (caption[key] || t('recovery.other')) + ' · ' + fmt(count));
    messages.push(esc(t('recovery.whyRejected', {reasons:reasons.join(', ')})));
  } else if (data && !data.total) {
    if (data.snapshot_state === 'broken') messages.push(esc(t('results.snapshotBroken')));
    else if (!data.profile) messages.push(esc(t('recovery.noData')));
    else if (unreadableResultsOnly(data)) messages.push(esc(t('recovery.unreadable')));
    else if (stats && !stats.in_scope) {
      messages.push(esc(t(data.collection ? 'recovery.emptyCollection' : 'recovery.emptyScope')));
    } else if (stats) {
      const byView = counts.all > 0;
      messages.push(esc(t(byView ? 'recovery.view' : 'recovery.filters', {count:fmt(stats.in_scope)})));
      const blockers = Object.entries({...stats.hidden, ...(data.view === 'fresh' ? stats.rejected : {})})
        .filter(([key, count]) => count > 0 && caption[key] && active.includes(key));
      if (blockers.length) {
        const parts = blockers.map(([key, count]) => caption[key] + ' · ' + fmt(count));
        messages.push(esc(t('recovery.reasons', {reasons:parts.join(', ')})));
      }
      if (byView) {
        const statuses = ['fresh','stale','failed','unknown','rejected'].filter(key => counts[key] > 0)
          .map(key => t(key === 'rejected' ? 'col.rejected' : 'view.' + key) + ' · ' + fmt(counts[key]));
        messages.push(esc(t('recovery.status', {statuses:statuses.join(', ')})));
        if (counts.rejected && data.view !== 'rejected') {
          messages.push(button('rejected', t('recovery.openRejected', {count:fmt(counts.rejected)})));
        }
        if (data.view !== 'all') messages.push(button('all_rows', t('recovery.showAll', {count:fmt(counts.all)})));
      }
    }
  }
  if (usable && !byAttempt && !data.total && !data.collection && data.view === 'fresh' && !counts.all &&
      !Object.values(stats?.hidden || {}).some(n => n > 0)) messages.push(button('diagnostics', t('diag.inspect')));
  help.innerHTML = messages.map(line => `<div>${line}</div>`).join('');
  help.hidden = !messages.length;
}

const regionBuckets = ['fresh', 'stale', 'failed', 'unknown', 'rejected'];

function renderCountryDistribution(data) {
  const card = $('country-distribution-card');
  if (!card) return;
  const rows = data?.regions || [];
  const total = data?.total || 0;
  card.classList.toggle('hidden', !rows.length || !total);
  if (!rows.length || !total) {
    $('region-table').innerHTML = $('country-distribution-bar').innerHTML = $('country-bar-stats').innerHTML = '';
    $('region-details').ontoggle = $('region-order').onchange = null;
    $('region-clear').onclick = $('region-table').onclick = $('region-save').onclick = null;
    return;
  }
  const percent = new Intl.NumberFormat(lang, {style: 'percent', maximumFractionDigits: 1});
  const share = count => percent.format(count / total);
  const title = code => code ? getCountryName(code) : t('regions.unlocated');
  const label = code => code ? getCountryFlag(code) + ' ' + code : t('regions.unlocated');
  const colors = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#06b6d4', '#64748b'];
  const segments = rows.slice(0, 10);
  if (rows.length > segments.length) {
    segments.push({other: true, total: total - segments.reduce((sum, row) => sum + row.total, 0)});
  }
  const bar = $('country-distribution-bar');
  bar.innerHTML = segments.map(item => {
    const name = item.other ? t('regions.other') : title(item.country);
    return `<div class="country-bar-seg" title="${esc(name)} · ${fmt(item.total)} (${share(item.total)})"></div>`;
  }).join('');
  Array.from(bar.children).forEach((segment, index) => {
    segment.style.flex = String(segments[index].total);
    segment.style.background = colors[index % colors.length];
  });
  $('country-bar-stats').innerHTML = rows.slice(0, 5).map(row =>
    `<span class="country-stat-item" title="${esc(title(row.country))}"><b>${esc(label(row.country))}</b> <em>${share(row.total)}</em></span>`
  ).join(' ');
  $('region-scope').textContent = t('regions.scope', {total:fmt(total)});
  const picker = $('result-country');
  const clear = $('region-clear');
  clear.disabled = !picker.value.trim();
  const selectCountry = code => {
    if (code && (resultState.countryRules?.country_basis || resultState.countryRules?.country_unknown)) {
      setCountryRules('endpoint', 'exclude');
    }
    picker.value = code;
    resultCountryComboboxInstance?.syncFromInput();
    offset = 0;
    loadResults();
  };
  clear.onclick = () => selectCountry('');
  const order = $('region-order');
  const details = $('region-details');
  const table = $('region-table');
  const sorted = () => [...rows].sort((a, b) => b[order.value] - a[order.value] || b.total - a.total);
  const render = () => {
    if (!details.open) return;
    const columns = ['col.country', 'regions.count', 'regions.share', 'view.fresh', 'view.stale',
                     'view.failed', 'view.unknown', 'col.rejected'];
    const headers = columns.map(key => `<th scope="col">${esc(t(key))}</th>`).join('');
    const lines = sorted().map(row => {
      const code = row.country;
      const name = code ? `${label(code)} · ${title(code)}` : title(code);
      const button = code ? `<button type="button" class="button text chip" data-region="${esc(code)}"
        aria-label="${esc(t('regions.show', {country:name}))}">${esc(name)}</button>` : esc(name);
      const cells = regionBuckets.map(key => `<td>${fmt(row[key])}</td>`).join('');
      return `<tr><th scope="row">${button}</th><td>${fmt(row.total)}</td><td>${share(row.total)}</td>${cells}</tr>`;
    }).join('');
    table.innerHTML = `<table class="matrix-table" aria-label="${esc(t('results.geoBarTitle'))}">
      <thead><tr>${headers}</tr></thead><tbody>${lines}</tbody></table>`;
  };
  table.onclick = event => {
    const code = event.target.closest('[data-region]')?.dataset.region;
    if (code && /^[A-Z]{2}$/.test(code)) selectCountry(code);
  };
  order.onchange = render;
  details.ontoggle = render;
  render();
  $('region-save').onclick = () => saveAsFallback(regionCsv(sorted()), 'country-summary.csv');
}

function regionCsv(rows) {
  // The download contains aggregate numbers and ISO codes only.
  const values = rows.map(row => {
    const code = /^[A-Z]{2}$/.test(row.country) ? row.country : '';
    const counts = ['total', ...regionBuckets].map(key => Number.isSafeInteger(row[key]) ? row[key] : 0);
    return [code, ...counts].join(',');
  });
  const lines = [['country', 'total', ...regionBuckets].join(','), ...values];
  return new Blob([lines.join('\r\n') + '\r\n'], {type:'text/csv;charset=utf-8'});
}

// Defect 23 / R18.  The quick test is a diagnostic probe: it states its volume
// and stores nothing, so the answer must not read as if the row were refreshed.
// The refresh is offered as its own action, with the server's own wording.
function offerFullRecheck(quickButton, proxy, result) {
  const scope = result && result.scope;
  if (!quickButton || !scope || scope.recheck_action !== 'recheck') return null;
  const row = quickButton.closest ? quickButton.closest('tr') : null;
  const group = (row && row.querySelector('.row-actions-group')) || quickButton.parentElement;
  if (!group) return null;
  if (group.querySelector('[data-recheck-proxy]')) return group.querySelector('[data-recheck-proxy]');
  const note = scope.recheck_note || t('quick.recheckNote');
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'button chip recheck-btn';
  button.dataset.recheckProxy = proxy;
  button.textContent = '⟳';
  button.title = `${t('quick.recheckFull')} — ${note}`;
  button.setAttribute('aria-label', `${t('quick.recheckFull')}: ${proxy}`);
  group.appendChild(button);
  return button;
}

// Pin only one numeric explanation, never the full result, samples or annotations.
let rankingPin = null;

function rankingEvidence(row) {
  const part = row?.recommendation;
  return part && part.score === row.recommended &&
    ['quality','checks','passes','families','known_sources','source_relative',
      'uptime_factor','rarity_factor','source_factor','score'].every(key => Number.isFinite(part[key]))
    ? part : null;
}

function rankingScoreButton(row, index) {
  const evidence = rankingEvidence(row);
  if (!evidence) return '';
  const label = t('ranking.score', {value:fmt(evidence.score)});
  return `<button type="button" class="ranking-score" data-ranking="${index}"
    title="${esc(t('ranking.title'))}" aria-label="${esc(label + ' · ' + t('ranking.title'))}">${esc(label)}</button>`;
}

function rankingReport(items) {
  const number = new Intl.NumberFormat(lang,{maximumFractionDigits:5});
  const percent = new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:2});
  const factor = value => '× ' + number.format(value);
  function values(item) {
    const e = item.factors;
    const history = e.history_estimated ? t('ranking.estimated') : e.checks
      ? t('ranking.checks', {passes:fmt(e.passes), checks:fmt(e.checks)}) : t('ranking.noHistory');
    const rarity = e.families ? t('ranking.families', {count:fmt(e.families)}) : t('ranking.noFamilies');
    const sources = e.known_sources ? t('ranking.sources',
      {count:fmt(e.known_sources), ratio:percent.format(e.source_relative)}) : t('ranking.noSources');
    return [
      [number.format(e.quality)],
      [factor(e.uptime_factor),history],
      [factor(e.rarity_factor),rarity],
      [factor(e.source_factor),sources],
      [number.format(e.score)]
    ];
  }
  const columns = items.map(values);
  const rows = ['col.quality','ranking.uptime','ranking.rarity','ranking.source','ranking.total']
    .map((key,i) => `<tr><th scope="row">${esc(t(key))}</th>${columns.map(column => {
      const [value,detail] = column[i];
      return `<td><strong>${esc(value)}</strong>${detail ? `<small>${esc(detail)}</small>` : ''}</td>`;
    }).join('')}</tr>`).join('');
  const headers = items.map((item,index) => `<th scope="col">${index ? 'B' : 'A'} · №${fmt(item.position)}</th>`).join('');
  let delta = '';
  if (items.length === 2) {
    const gap = items[0].factors.score - items[1].factors.score;
    const text = gap === 0 ? t('ranking.tie') : t('ranking.gap',
      {side:gap > 0 ? 'A' : 'B', gap:number.format(Math.abs(gap))});
    delta = `<p class="hint">${esc(text)}</p>`;
  }
  return `<table class="imp-table"><thead><tr><th>${esc(t('ranking.factor'))}</th>${headers}</tr></thead>
    <tbody>${rows}</tbody></table>${delta}`;
}

function updateRankingTools(data) {
  const tools = $('ranking-tools');
  if (!tools) return;
  const panel = $('ranking-review');
  const scope = data?.scope_digest;
  if (!scope || rankingPin?.scope !== scope) rankingPin = null;
  if (panel.open && panel._scope !== scope) panel.close();
  tools.hidden = !data?.rows?.some(rankingEvidence);
  $('ranking-hint').textContent = rankingPin ? t('ranking.pinned', {value:rankingPin.snapshot.label})
    : t('ranking.hint');
}

function openRanking(data, index) {
  const panel = $('ranking-review');
  if (!panel || panel.open || resultState.loading || data !== resultData || !data?.scope_digest) return;
  const scope = data.scope_digest;
  const options = new Map();
  data.rows.forEach((row,i) => {
    const factors = rankingEvidence(row);
    if (!factors) return;
    const position = (data.offset || 0) + i + 1;
    const label = '№' + fmt(position) + ' · ' + row.proxy;
    options.set(String(i), {position, label, factors});
  });
  const first = $('ranking-first'), second = $('ranking-second'), clear = $('ranking-clear');
  const pin = $('ranking-pin'), report = $('ranking-report');
  const markup = Array.from(options, ([value, item]) =>
    `<option value="${value}">${esc(item.label)}</option>`).join('');
  first.innerHTML = markup;
  first.value = index == null ? options.keys().next().value : String(index);
  if (!options.has(first.value)) return;
  function choices() {
    const previous = second.value;
    const saved = rankingPin?.scope === scope ? rankingPin.snapshot : null;
    const label = saved ? t('ranking.pinned', {value:saved.label}) : '';
    $('ranking-pinned').textContent = label;
    clear.hidden = !saved;
    second.innerHTML = `<option value="">${esc(t('ranking.none'))}</option>` +
      (saved ? `<option value="pin">${esc(label)}</option>` : '') + markup;
    second.value = saved && saved.label !== options.get(first.value).label ? 'pin'
      : options.has(previous) && previous !== first.value ? previous : '';
    draw();
  }
  function draw() {
    const a = options.get(first.value);
    const saved = rankingPin?.scope === scope ? rankingPin.snapshot : null;
    for (const option of second.options) {
      option.disabled = option.value === first.value || (option.value === 'pin' && saved?.label === a.label);
    }
    const b = second.value === 'pin' ? saved : options.get(second.value);
    report.innerHTML = rankingReport(b && b !== a ? [a,b] : [a]);
  }
  first.onchange = choices;
  second.onchange = draw;
  pin.disabled = false;
  pin.onclick = () => {
    if (resultData?.scope_digest !== scope) return;
    rankingPin = {scope, snapshot:options.get(first.value)};
    choices();
    updateRankingTools(resultData);
  };
  clear.onclick = () => {
    rankingPin = null;
    choices();
    updateRankingTools(resultData);
  };
  $('ranking-close').onclick = () => panel.close();
  panel.onclose = () => {
    if (panel.open) return;
    first.onchange = second.onchange = pin.onclick = clear.onclick = null;
    first.innerHTML = second.innerHTML = report.innerHTML = $('ranking-pinned').textContent = '';
    panel._scope = null;
  };
  panel._scope = scope;
  $('ranking-method').open = false;
  choices();
  panel.showModal();
  panel.scrollTop = 0;
  first.focus();
}

function speedReading(speed, detail=false) {
  if (!speed || typeof speed !== 'object') return '—';
  const partial = speed.partial === true || (speed.state === 'error' && speed.bytes > 0);
  const confirmed = !partial && (!speed.state || speed.state === 'ok') && Number.isFinite(speed.mbps);
  const parts = [];
  if (confirmed) {
    parts.push(speed.mbps.toFixed(1) + (detail ? ' ' + t('col.mbps') : ''));
  } else if (partial) {
    parts.push(t('speed.partial'));
    if (Number.isFinite(speed.partial_mbps)) {
      parts.push('≈' + speed.partial_mbps.toFixed(1) + (detail ? ' ' + t('col.mbps') : ''));
    }
  } else if (speed.state === 'insufficient') parts.push(t('speed.insufficient'));
  else if (speed.state === 'error') parts.push(t('speed.failed'));
  else return '—';
  if (detail) {
    if (Number.isSafeInteger(speed.bytes) && speed.bytes >= 0) parts.push(t('speed.amount', {bytes:fmt(speed.bytes)}));
    if (Number.isSafeInteger(speed.max_bytes)) parts.push(t('speed.limit', {bytes:fmt(speed.max_bytes)}));
    if (['TIMEOUT', 'READ_TIMEOUT', 'WHOLE_PROBE_TIMEOUT'].includes(speed.code)) parts.push(t('speed.timeout'));
    if (typeof speed.code === 'string' && /^[A-Z0-9_]{1,48}$/.test(speed.code)) parts.push(speed.code);
  }
  return parts.join(' · ');
}

let rowCheckRunning = false;

function showPendingRechecks(queue) {
  const box = $('row-recheck-queue');
  if (!box) return;
  box.hidden = !queue;
  if (!queue) return;
  const status = $('row-recheck-status');
  const cancel = $('row-recheck-cancel');
  status.textContent = queue.active ? t('phase.scanning') : queue.waiting
    ? t('rowQueue.wait') + ' · ' + fmt(queue.waiting)
    : t('rowQueue.summary', {done:fmt(queue.done), skipped:fmt(queue.skipped)});
  if (queue.waiting || queue.skipped) status.textContent += ' ' + t('rowQueue.hint');
  cancel.hidden = !queue.waiting;
  cancel.onclick = async () => {
    cancel.disabled = true;
    try {
      await api('/api/results/recheck-queue', {op:'cancel', job:queue.job});
      await poll();
    } catch (error) {
      toast(error.message || t('toast.scopeChanged'), true);
    } finally { cancel.disabled = false; }
  };
}

async function syncRowDenylist() {
  const field = $('denylist');
  if (!field || !savedSettingsForm) return;
  const current = await currentSettingsPayload();
  if (typeof current?.denylist !== 'string') return;
  // Keep unsaved local edits when a row action or its undo changes the file.
  const lines = text => String(text || '').split(/\r?\n/);
  const before = new Set(lines(savedSettingsForm.denylist));
  const after = new Set(lines(current.denylist));
  const pending = lines(field.value).filter(line => !before.has(line) || after.has(line));
  for (const line of after) if (line && !before.has(line) && !pending.includes(line)) pending.push(line);
  field.value = field.value === savedSettingsForm.denylist ? current.denylist : pending.join('\n');
  savedSettingsForm.denylist = current.denylist;
  updateLineCounts();
}

// Only format the URI returned by the signed row action. Never use an
// address or a client command supplied in a label or by the clipboard.
function rowClientSettings(uri) {
  const scheme = uri.split('://', 1)[0];
  const value = JSON.stringify(uri);
  const clients = {curl:'--proxy ' + value};
  if (['http', 'https', 'socks4', 'socks5', 'socks5h'].includes(scheme)) {
    clients.Requests = 'proxies={"http": ' + value + ', "https": ' + value + '}';
  }
  if (scheme === 'http' || scheme === 'socks5') {
    clients.HTTPX = 'proxy=' + value;
    clients.Playwright = 'proxy={"server": ' + value + '}';
  }
  if (scheme === 'http') clients.Scrapy = 'meta={"proxy": ' + value + '}';
  return clients;
}

async function runRowAction(data, row, button) {
  const current = () => !resultState.loading && data === resultData && data?.scope_digest &&
    data.scope_digest === resultState.digest && row?.detail_token && data.rows.includes(row);
  if (!current() || !/^(?:https?|socks4|socks5h?):\/\/(?:\[[a-f\d:.]+\]|[a-z\d.-]+):\d{1,5}$/i.test(row.proxy)) {
    toast(t('toast.scopeChanged'), true);
    return;
  }
  const op = button.dataset.rowAction;
  const client = button.dataset.clientFormat;
  const body = {op, scope:'selected', proxies:[row.proxy], detail_token:row.detail_token,
    query:resultQuery(), scope_digest:data.scope_digest};
  if (op === 'copy') {
    if (row.freshness !== 'fresh' || state.export?.stale || state.export?.state === 'error') {
      toast(t('phase.stale'), true);
      return;
    }
    body.format = client ? 'uri' : button.dataset.copyProxy;
  } else {
    if (state.running && op === 'recheck' && state.job?.id && !state.job.stopping &&
        !state.pending_rechecks?.active && ['run', 'scan', 'collect', 'recheck', 'recheck_passing'].includes(state.job.action)) {
      button.disabled = true;
      button.setAttribute('aria-busy', 'true');
      try {
        const queued = await api('/api/results/recheck-queue', {...body, job:state.job.id});
        if (state.job?.id !== queued.job || !state.running) return;
        toast(queued.full ? t('rowQueue.full') : t('rowQueue.queued'), Boolean(queued.full));
        await poll();
      } catch (error) {
        toast(error.message || t('toast.scopeChanged'), true);
      } finally {
        button.disabled = false;
        button.removeAttribute('aria-busy');
      }
      return;
    }
    if (state.running || rowCheckRunning) { toast(t('common.busy'), true); return; }
    if (op === 'denylist' && !confirm(t('confirm.denylist', {count:1}) + '\n' + row.proxy)) return;
  }
  if (op === 'recheck') rowCheckRunning = true;
  button.disabled = true;
  button.setAttribute('aria-busy', 'true');
  try {
    const result = await api('/api/results/bulk', body, {timeoutMs:60000});
    if (op === 'copy') {
      const expected = body.format === 'uri' ? row.proxy : row.proxy.split('://')[1];
      if (!current() || row.freshness !== 'fresh' || state.export?.stale || state.export?.state === 'error' ||
          result.text !== expected || JSON.stringify(body.query) !== JSON.stringify(resultQuery())) {
        toast(t('toast.scopeChanged'), true);
        return;
      }
      try {
        const settings = client ? rowClientSettings(result.text) : null;
        if (client && !Object.hasOwn(settings, client)) throw new Error();
        await navigator.clipboard.writeText(client ? settings[client] : result.text);
        if (!client) markCopied(button, '✓');
        toast(t('results.copied'));
      } catch { toast(t('toast.copyFailed'), true); }
      return;
    }
    if (result.history) pushHistory(result.history);
    if (op === 'denylist') {
      await syncRowDenylist();
      toast(t('toast.banned', {count:fmt(result.count)}));
    } else {
      toast(t(!result.stored ? 'measure.unavailable' : result.passed ? 'toast.tested' : 'measure.failed'),
        !result.stored || !result.passed);
    }
    loadResults();
  } catch (error) {
    toast(error.message || t('toast.scopeChanged'), true);
  } finally {
    if (op === 'recheck') rowCheckRunning = false;
    button.disabled = false;
    button.removeAttribute('aria-busy');
  }
}

function renderResults(data) {
  const page = data ? data.rows : [];
  const start = data ? data.offset : 0;
  const total = data ? data.total : 0;
  if ($('result-context')) {
    if (data && data.profile) {
      const targetsList = (data.targets || []).map(target => target.name ? `${target.name} (${target.url})` : target.url).filter(Boolean).join(' + ');
      if (targetsList) {
        $('result-context').textContent = t('results.context', {targets: targetsList, profile: profileLabel(data.request_profile || 'workbench')});
      } else {
        const prof = profileLabel(data.request_profile || 'workbench');
        $('result-context').textContent = lang === 'ru' ? `Профиль: ${prof}` : `Profile: ${prof}`;
      }
    } else {
      $('result-context').textContent = t('results.empty');
    }
  }
  if ($('result-total')) $('result-total').textContent = t('results.total', {count:fmt(total)});
  const curPage = Math.floor(start / resultPageSize) + 1;
  const totalPages = Math.max(1, Math.ceil(total / resultPageSize));
  const badge = $('page-number');
  if (badge) {
    badge.textContent = fmt(curPage) + ' / ' + fmt(totalPages);
    badge.setAttribute('aria-label', t('results.pageStatus',{page:fmt(curPage),pages:fmt(totalPages),total:fmt(total)}));
  }
  updateRankingTools(data);
  renderFreshFile(data, state.export);
  renderResultFilters(data);
  // Country distribution bar
  renderCountryDistribution(data);

  const rowsContainer = $('result-rows');
  if (!rowsContainer) return;

  rowsContainer.innerHTML = page.length ? page.map((row, index) => {
    const scoreVal = Number(row.score);
    const scoreClass = scoreVal >= 75 ? 'high' : scoreVal >= 45 ? 'med' : 'low';
    const rawProxy = String(row.proxy || '');
    let proto = (row.protocol || '').toLowerCase();
    let addrText = rawProxy;
    if (rawProxy.includes('://')) {
      const parts = rawProxy.split('://');
      if (!proto) proto = parts[0].toLowerCase();
      addrText = parts[1];
    } else if (!proto) {
      proto = 'http';
    }
    const protoBadge = `<span class="proto-tag proto-${esc(proto)}">${esc(proto.toUpperCase())}</span>`;
    const copies = ['uri', 'hostport'].map(format => {
      const text = format === 'uri' ? 'URI' : 'host:port';
      const label = esc(t('results.copyProxy') + ' · ' + text);
      return `<button type="button" class="button text chip" data-row-action="copy" data-copy-proxy="${format}"
        data-fresh="${row.freshness === 'fresh'}" title="${label}" aria-label="${label} · ${esc(rawProxy)}"
        ${row.freshness === 'fresh' ? '' : 'disabled'}>${text}</button>`;
    }).join('');
    const formats = Object.keys(rowClientSettings(rawProxy)).map(client =>
      `<option value="${client}">${client}</option>`).join('');
    const chooser = `<select class="compact-select" data-row-action="copy" data-copy-proxy="client"
      data-client-select data-fresh="${row.freshness === 'fresh'}"
      aria-label="${esc(t('results.copyProxy') + ' · ' + rawProxy)}" ${row.freshness === 'fresh' ? '' : 'disabled'}>
      <option value="">${esc(t('results.copyProxy'))}…</option>${formats}</select>`;
    const proxyCell = `<div class="proxy-cell">${protoBadge}<span class="proxy-text">${esc(addrText)}</span>${copies}${chooser}</div>`;
    const detailsBtn = `<button class="button chip details-btn" data-details="${index}"><span class="details-icon">↗</span> <span>${esc(t('results.details'))}</span></button>`;
    const isChecked = selectedProxies.has(row.proxy) ? 'checked' : '';
    const flag = getCountryFlag(row.country);

    const telegram = telegramResultLink(rawProxy);
    const tgBtn = telegram ? `<a href="${esc(telegram)}" class="button chip row-tg-btn" title="Telegram" target="_blank" rel="noopener">TG</a>` : '';

    const testBtn = `<button type="button" class="button chip quick-test-btn" data-test-proxy="${esc(row.proxy)}" title="${esc(t('action.test') || 'Test')}">⚡</button>`;
    const favBtn = `<button type="button" class="button chip fav-btn${row.favorite ? ' is-favorite' : ''}" data-favorite="${esc(row.proxy)}" title="${esc(t(row.favorite ? 'results.unfavorite' : 'results.favorite'))}" aria-pressed="${row.favorite ? 'true' : 'false'}">★</button>`;

    return `<tr>
      <td class="td-check" data-col="col-check"><input type="checkbox" class="proxy-select-box" data-proxy="${esc(row.proxy)}" aria-label="${esc(t('results.selectProxy', {proxy:row.proxy}))}" ${isChecked}></td>
      <td class="td-num" data-col="col-num">${fmt(start + index + 1)}</td>
      <td data-col="col-proxy">${proxyCell}${renderRowMarks(row)}</td>
      <td data-col="col-score"><span class="score ${scoreClass}">${Number.isFinite(scoreVal) ? scoreVal.toFixed(1) : '—'}</span>${rankingScoreButton(row,index)}${renderFreshnessBadge(row)}</td>
      <td data-col="col-latency">${latencyBadge(row.latency_ms)}</td>
      <td data-col="col-jitter">${latencyBadge(row.jitter_ms)}</td>
      <td data-col="col-speed" title="${esc(speedReading(row.speed, true))}">${esc(speedReading(row.speed))}</td>
      <td data-col="col-success">${(Number(row.min_target_reliability) * 100).toFixed(0)}%</td>
      <td data-col="col-uptime">${esc(checkRatio(row.history))}</td>
      <td data-col="col-cleanliness">${reputationBadge(row)}</td>
      <td data-col="col-anonymity">${anonymityBadge(row)}</td>
      <td class="country" data-col="col-country" title="${esc(row.anonymity && row.anonymity.exit_ip ? t('results.exitIp', {ip:row.anonymity.exit_ip}) : '')}"><span class="country-flag">${flag}</span> ${esc(countryLabel(row))}${countryMatchLabel(row)}</td>
      <td class="provider" data-col="col-provider" title="${esc(row.provider ? `AS${row.provider.asn} ${row.provider.org}` : '')}">${providerCell(row)}</td>
      <td data-col="col-network_type">${networkTypeCell(row)}</td>
      <td class="td-age" data-col="col-age">${ageCell(row)}</td>
      <td class="td-actions" data-col="col-actions">
        <div class="row-actions-group">
          ${favBtn}
          ${testBtn}
          <button type="button" class="button chip" data-row-action="recheck" data-recheck-proxy
            title="${esc(t('quick.recheckFull'))}" aria-label="${esc(t('quick.recheckFull'))} · ${esc(rawProxy)}">⟳</button>
          <button type="button" class="button chip" data-row-action="denylist"
            title="${esc(t('results.banSelected'))}" aria-label="${esc(t('results.banSelected'))} · ${esc(rawProxy)}">⊘</button>
          ${tgBtn}
          ${detailsBtn}
        </div>
      </td>
    </tr>`;
  }).join('') : `<tr><td colspan="16" class="empty"><div class="empty-table-state"><div class="empty-table-icon">🔍</div><div class="empty-table-title">${esc(t(unreadableResultsOnly(data) ? 'recovery.unreadable' : data ? 'results.noneMatching' : 'results.noneYet'))}</div></div></td></tr>`;

  $('result-rows').querySelectorAll('[data-ranking]').forEach(node => {
    node.onclick = () => openRanking(data, node.dataset.ranking);
  });
  $('result-rows').querySelectorAll('[data-details]').forEach(node => node.onclick = () => details(page[Number(node.dataset.details)]));

  $('result-rows').querySelectorAll('[data-edit-marks]').forEach(button => {
    button.onclick = () => {
      const index = button.closest('tr')?.querySelector('[data-details]')?.dataset.details;
      if (index != null) details(page[Number(index)], true);
    };
  });

  // Selection checkboxes
  $('result-rows').querySelectorAll('.proxy-select-box').forEach((cb,index) => {
    cb.onchange = () => selectMeasurements(data,cb.checked,index);
  });

  // Favourite toggle: a marker on the row, never a way to skip freshness.
  $('result-rows').querySelectorAll('.fav-btn').forEach(btn => {
    btn.onclick = async event => {
      event.stopPropagation();
      const proxy = btn.dataset.favorite;
      const was = btn.classList.contains('is-favorite');
      btn.classList.toggle('is-favorite', !was);
      btn.setAttribute('aria-pressed', String(!was));
      try {
        btn.disabled = true;
        const response = await api('/api/results/bulk', {op: was ? 'unfavorite' : 'favorite',
          scope: 'selected', proxies: [proxy], query:resultQuery(), scope_digest:resultState.digest});
        if (response.history) pushHistory(response.history);
        loadResults();
      } catch (err) {
        btn.classList.toggle('is-favorite', was);
        btn.setAttribute('aria-pressed', String(was));
        toast(err.message, true);
      } finally {
        btn.disabled = false;
      }
    };
  });

  // Inline Quick Test handler
  $('result-rows').querySelectorAll('.quick-test-btn').forEach(btn => {
    btn.onclick = async e => {
      e.stopPropagation();
      if (rowCheckRunning || state.running) { toast(t('common.busy'), true); return; }
      rowCheckRunning = true;
      const proxy = btn.dataset.testProxy;
      btn.disabled = true;
      btn.innerHTML = '⏳';
      try {
        const res = await api('/api/test-proxy', {
          proxy,
          min_success: $('result-min') ? Number($('result-min').value) : 2/3
        });
        const volume = res.scope ? t('quick.volume', {targets: res.scope.targets ?? 0, attempts: res.scope.attempts ?? 0,
          requests: res.scope.planned_requests ?? 0, seconds: Math.round(res.scope.whole_deadline_s || 0)}) : '';
        const detail = [volume, res.scope ? t('quick.skipped') : '', res.scope ? t('quick.storedNo') : ''].filter(Boolean).join(' · ');
        if (res.ok) {
          btn.innerHTML = `✓ ${Math.round(res.latency_ms)}ms`;
          btn.className = 'button chip pass test-badge';
          toast(`${proxy} · ${Math.round(res.latency_ms)}ms · ${detail}`);
        } else {
          btn.innerHTML = '✕ Err';
          btn.className = 'button chip fail test-badge';
          toast(`${proxy} · ${res.error || 'Failed'} · ${detail}`, true);
        }
        // Defect 23: the quick test changed nothing that is stored, so the way
        // to refresh the row is offered as its own action, next to the answer.
        offerFullRecheck(btn, proxy, res);
      } catch (err) {
        btn.innerHTML = '✕';
        toast(err.message, true);
      } finally {
        rowCheckRunning = false;
        setTimeout(() => {
          btn.disabled = false;
          if (!btn.classList.contains('pass') && !btn.classList.contains('fail')) {
            btn.innerHTML = '⚡';
          }
        }, 5000);
      }
    };
  });

  updateSelectionUI();

  rowsContainer.querySelectorAll('[data-row-action]').forEach(button => {
    const index = button.closest('tr').querySelector('[data-details]').dataset.details;
    if (button.hasAttribute('data-client-select')) {
      button.onclick = event => event.stopPropagation();
      button.onchange = () => {
        if (!button.value) return;
        button.dataset.clientFormat = button.value;
        button.value = '';
        return runRowAction(data, page[Number(index)], button);
      };
      return;
    }
    button.onclick = event => {
      event.stopPropagation();
      return runRowAction(data, page[Number(index)], button);
    };
  });

  // The rows were just rebuilt, so the hidden columns have to be hidden in the
  // new cells too; otherwise the cells slide under the wrong headers.
  applyColumns(resultState.columns);
}

function setupQualityChanges() {
  const panel = $('quality-changes');
  if (!panel) return;
  const days = $('change-days'), collection = $('change-collection'), refresh = $('change-refresh');
  const status = $('change-status'), body = $('change-body'), list = $('change-entries');
  const search = $('change-search'), group = $('change-group'), order = $('change-order');
  const reason = $('change-reason'), threshold = $('change-threshold'), save = $('change-download');
  const range = $('change-range'), summary = $('change-summary');
  const groups = ['regressed','recovered','steady_fail','steady_pass','only_current','only_previous'];
  const size = 20;
  let request = 0, page = null, data = null, matches = [], timer;

  function filters() {
    search.value = reason.value = '';
    order.value = 'change';
    group.value = 'all';
    threshold.value = '100';
    $('change-threshold-box').hidden = true;
  }
  function time(at) {
    return Number.isFinite(at) && at > 0 && at < 8640000000000
      ? new Date(at * 1000).toLocaleString(lang) : '—';
  }
  function cell(check, label) {
    if (!check) return `<div class="change-window"><small>${esc(t(label))}</small>${esc(t('movement.absent'))}</div>`;
    const outcome = check.passed ? t('details.success') : t(checkFailureLabels[check.reason] || 'targetHealth.other');
    const latency = check.passed && Number.isFinite(check.latency_ms) ? ' · ' + ms(fmt(check.latency_ms)) : '';
    return `<div class="change-window"><small>${esc(t(label))}</small>
      ${esc(outcome + latency)}<small>${esc(time(check.at))}</small></div>`;
  }
  function draw(offset = 0) {
    const rows = matches.slice(offset,offset + size);
    page = {rows, limit:size, offset, matched:matches.length};
    displayPageRange('change-',range,page);
    list.innerHTML = rows.map(row => {
      const diff = window.PWBQualityChanges.delta(row);
      const shift = diff === null ? '' : ' · ' + (diff > 0 ? '+' : '') + ms(fmt(diff));
      const tone = row.group === 'regressed' ? 'fail' : row.group === 'recovered' ? 'pass' : 'subtle';
      return `<div class="maint-row"><div class="change-address">
        <code>${esc(row.proxy)}</code>
        <p class="hint"><span class="badge ${tone}">${esc(t('movement.' + row.group) + shift)}</span></p>
        </div>${cell(row.previous,'trend.before')}${cell(row.current,'trend.recent')}</div>`;
    }).join('');
    list.scrollTop = 0;
    save.disabled = !matches.length;
  }
  function apply() {
    clearTimeout(timer);
    if (!data) return;
    const needsLimit = ['slower','faster'].includes(group.value);
    $('change-threshold-box').hidden = !needsLimit;
    if (needsLimit && (!threshold.value || !Number.isFinite(Number(threshold.value)) || Number(threshold.value) < 0)) {
      matches = [];
      draw();
      range.textContent = t('movement.badThreshold');
      return;
    }
    matches = window.PWBQualityChanges.select(data.rows,{q:search.value.trim(),group:group.value,order:order.value,
      reason:reason.value,threshold:Number(threshold.value)});
    draw();
  }
  function render() {
    const {totals,rows} = data;
    const paired = totals.steady_pass + totals.steady_fail + totals.recovered + totals.regressed;
    const counts = groups.map(key => `<span class="imp-counter"><b>${fmt(totals[key])}</b>
      <span>${esc(t('movement.' + key))}</span></span>`).join('');
    summary.innerHTML = `<strong>${esc(t('movement.summary',{count:fmt(rows.length), paired:fmt(paired)}))}</strong>
      <span class="hint">${esc(time(data.previous_start))} → ${esc(time(data.start))} → ${esc(time(data.end))}</span>
      <div class="imp-counters">${counts}</div>`;
    const options = [['all',t('activity.any')], ...[...groups,'slower','faster'].map(key=>[key,t('movement.' + key)])];
    group.innerHTML = options.map(([key,label]) =>
      `<option value="${key}">${esc(label)}${Object.hasOwn(totals,key) ? ' · ' + fmt(totals[key]) : ''}</option>`).join('');
    const codes = new Set(rows.map(row => row.current?.reason || row.previous?.reason));
    reason.innerHTML = `<option value="">${esc(t('fix.any'))}</option>` +
      Object.entries(checkFailureLabels).filter(([key]) => codes.has(key)).map(([key,label]) =>
        `<option value="${key}">${esc(t(label))}</option>`).join('');
    filters();
    apply();
    body.hidden = false;
  }
  function clear() {
    ++request;
    clearTimeout(timer);
    data = page = null;
    matches = [];
    list.innerHTML = summary.innerHTML = '';
    body.hidden = save.disabled = true;
  }
  async function load() {
    clear();
    const seq = request;
    refresh.disabled = true;
    status.textContent = t('activity.loading');
    try {
      const next = await api('/api/quality/changes',{days:Number(days.value),collection:collection.value});
      if (request !== seq || !panel.open) return;
      data = next;
      status.textContent = [next.limited ? t('movement.limited') : '', !next.rows.length ? t('trend.empty') : '']
        .filter(Boolean).join(' ');
      if (next.rows.length) render();
    } catch (error) {
      if (request !== seq || !panel.open) return;
      status.textContent = t(error.code === 'snapshot_unavailable' ? 'viewPair.noSnapshot' : 'movement.failed');
    } finally { if (request === seq) refresh.disabled = false; }
  }

  bindPageControls('change-', () => page, draw);
  $('change-close').onclick = () => panel.close();
  panel.addEventListener('close', () => {
    if (panel.open) return;
    clear();
    search.value = collection.innerHTML = reason.innerHTML = status.textContent = '';
  });
  group.onchange = order.onchange = reason.onchange = threshold.oninput = apply;
  search.oninput = () => {
    clearTimeout(timer);
    page = null;
    list.innerHTML = '';
    save.disabled = true;
    displayPageRange('change-',range,null);
    timer = setTimeout(apply,160);
  };
  search.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); apply(); }
  };
  $('change-reset').onclick = () => { filters(); apply(); search.focus(); };
  refresh.onclick = days.onchange = collection.onchange = load;
  save.onclick = () => {
    if (panel.open && !save.disabled && matches.length) {
      return saveAsFallback(window.PWBQualityChanges.csv(matches),'quality-changes.csv');
    }
  };
  return period => {
    if (panel.open) return;
    const source = $('result-collection');
    collection.innerHTML = source.innerHTML;
    collection.value = source.value;
    days.value = String([1,7,30].includes(period) ? period : 7);
    panel.showModal();
    panel.scrollTop = 0;
    days.focus();
    return load();
  };
}

const checkFailureLabels = {
  timeout:'targetHealth.timeout', tcp:'targetHealth.connect', dns:'targetHealth.dns', tls:'targetHealth.tls',
  handshake:'diag.stage.handshake', auth:'diag.stage.auth', rate_limit:'targetHealth.rate_limit',
  http3:'targetHealth.http_3xx', http4:'targetHealth.http_4xx', http5:'targetHealth.http_5xx',
  assertion:'targetHealth.assertion', scope:'diag.stage.scope', device_network:'diag.stage.device_network',
  budget:'diag.stage.budget', content:'trend.content', other:'targetHealth.other'
};

function checkPeriod(checks) {
  const values = [], failures = {};
  let passed = 0, streak = 0, longest = 0;
  const change = checks.findIndex(check => check.passed !== checks[0].passed);
  const latest = change < 0 ? checks.length : change;
  for (const check of checks) {
    if (check.passed) {
      ++passed;
      streak = 0;
      if (Number.isFinite(check.latency_ms) && check.latency_ms >= 0) values.push(check.latency_ms);
    } else {
      failures[check.reason] = (failures[check.reason] || 0) + 1;
      longest = Math.max(longest, ++streak);
    }
  }
  values.sort((a,b) => a - b);
  const mid = Math.floor(values.length / 2);
  const median = !values.length ? null : values.length % 2 ? values[mid]
    : values[mid-1] + (values[mid]-values[mid-1])/2;
  return {passed, latest, longest, failures, samples:values.length, median,
    p95:values.length ? values[Math.ceil(values.length * 0.95)-1] : null};
}

function checkLogCsv(checks) {
  const lines = checks.map(row => {
    const reason = row.passed ? '' : Object.hasOwn(checkFailureLabels,row.reason) ? row.reason : 'other';
    const timing = row.passed && Number.isFinite(row.latency_ms) && row.latency_ms >= 0 ? row.latency_ms : '';
    return [new Date(row.checked_at * 1000).toISOString(), row.passed ? 1 : 0, timing, reason].join(',');
  });
  return new Blob([['checked_at_utc,passed,latency_ms,reason', ...lines, ''].join('\r\n')], {type:'text/csv;charset=utf-8'});
}

function checkLogComparison(checks, size) {
  if (!size || checks.length < 2 * size) return `<p class="hint">${esc(t('trend.short'))}</p>`;
  const period = (key, end) => {
    const date = i => new Date(checks[i].checked_at * 1000).toLocaleString(lang);
    return `<th scope="col">${esc(t(key))}<small>${esc(date(end-1))} – ${esc(date(end-size))}</small></th>`;
  };
  const previous = checkPeriod(checks.slice(size, 2 * size));
  const recent = checkPeriod(checks.slice(0, size));
  const percent = n => new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:1}).format(n / size);
  const pointDelta = (recent.passed - previous.passed) * 100 / size;
  const signed = n => (n > 0 ? '+' : '') + fmt(n);
  const number = n => Number.isFinite(n) ? fmt(n) : '—';
  const line = (key, a, b, text = number, delta = signed) => {
    const diff = Number.isFinite(a) && Number.isFinite(b) ? delta(b-a) : '—';
    return `<tr><th scope="row">${esc(t(key))}</th><td>${esc(text(a))}</td><td>${esc(text(b))}</td><td>${esc(diff)}</td></tr>`;
  };
  const causes = Object.keys(checkFailureLabels).filter(key => previous.failures[key] || recent.failures[key]);
  const changes = causes.map(key => line(checkFailureLabels[key],previous.failures[key] || 0,recent.failures[key] || 0)).join('');
  return `<table class="imp-table"><thead><tr>
    <th>${esc(t('viewPair.metric'))}</th>${period('trend.before',size*2)}
    ${period('trend.recent',size)}<th>${esc(t('trend.change'))}</th>
    </tr></thead><tbody>
    ${line('trend.passRate',previous.passed,recent.passed,percent,() => t('trend.delta',{value:signed(pointDelta)}))}
    ${line('trend.passCount',previous.passed,recent.passed)}
    ${line('trend.measured',previous.samples,recent.samples)}
    ${line('viewPair.median',previous.median,recent.median)}
    ${line('viewPair.p95',previous.p95,recent.p95)}
    ${line('trend.longest',previous.longest,recent.longest)}
    ${changes ? `<tr><th colspan="4">${esc(t('trend.causes'))}</th></tr>${changes}` : ''}
    </tbody></table>`;
}

function setupCheckLog() {
  const panel = $('check-log');
  if (!panel) return;
  const status = $('check-log-status'), body = $('check-log-body'), retry = $('check-log-retry');
  const filter = $('check-log-filter'), size = $('check-log-window'), save = $('check-log-download');
  const table = $('check-log-entries'), prev = $('check-log-prev'), next = $('check-log-next');
  const pageSize = 10;
  let seq = 0, checks = [], page = 0, selected = null, matches = [];

  function drawPage() {
    const start = page * pageSize;
    const visible = matches.slice(start,start + pageSize);
    prev.disabled = page === 0;
    next.disabled = start + pageSize >= matches.length;
    $('check-log-range').textContent = visible.length ? t('fix.range',
      {start:fmt(start + 1),end:fmt(start + visible.length),count:fmt(matches.length)}) : t('fix.none');
    table.innerHTML = visible.length ? `<table class="imp-table"><thead><tr>
      <th>${esc(t('col.time'))}</th><th>${esc(t('col.result'))}</th><th>${esc(t('col.latency'))}</th>
      </tr></thead><tbody>${visible.map(row => `<tr>
      <td>${esc(new Date(row.checked_at * 1000).toLocaleString(lang))}</td>
      <td>${esc(t(row.passed ? 'details.success' : 'measure.failed'))}
        ${row.passed ? '' : `<small>${esc(t(checkFailureLabels[row.reason]))}</small>`}</td>
      <td>${row.latency_ms == null ? '—' : esc(ms(fmt(row.latency_ms)))}</td>
      </tr>`).join('')}</tbody></table>` : '';
    table.scrollTop = 0;
  }

  function applyFilter() {
    const value = filter.value;
    matches = value === 'all' ? checks : checks.filter(row =>
      value === 'passed' ? row.passed : value === 'failed' ? !row.passed : row.reason === value);
    page = 0;
    save.disabled = !matches.length;
    save.textContent = t('trend.download', {count:fmt(matches.length)});
    drawPage();
  }

  function compare() {
    $('check-log-compare').innerHTML = checkLogComparison(checks,Number(size.value));
  }

  function display(data) {
    checks = data.checks;
    const messages = [];
    if (!checks.length) messages.push(t('trend.empty'));
    if (data.has_more) messages.push(t('trend.more'));
    if (data.limited) messages.push(t('trend.limited'));
    status.textContent = messages.join(' ');
    if (!checks.length) return;
    const stats = checkPeriod(checks);
    const date = row => new Date(row.checked_at * 1000).toLocaleString(lang);
    const range = date(checks[checks.length-1]) + ' – ' + date(checks[0]);
    const total = t('details.passedRatio',{passed:fmt(stats.passed),total:fmt(checks.length)});
    const streak = t(checks[0].passed ? 'trend.successRun' : 'trend.failureRun', {count:fmt(stats.latest)});
    $('check-log-summary').innerHTML = `<strong>${esc(total)} · ${esc(streak)}</strong>
      <span class="hint">${esc(range)}</span>`;
    for (const option of size.options) option.disabled = Number(option.value) * 2 > checks.length;
    $('check-log-size').hidden = checks.length < 10;
    size.value = checks.length >= 20 ? '10' : '5';
    compare();
    const options = [['all',t('activity.any'),checks.length],['passed',t('details.success'),stats.passed],
      ['failed',t('measure.failed'),checks.length - stats.passed]];
    for (const [key,label] of Object.entries(checkFailureLabels)) {
      if (stats.failures[key]) options.push([key,t(label),stats.failures[key]]);
    }
    filter.innerHTML = options.map(([key,label,n]) =>
      `<option value="${key}">${esc(label)} · ${fmt(n)}</option>`).join('');
    filter.value = 'all';
    applyFilter();
    body.hidden = false;
  }

  async function load() {
    if (!selected || !panel.open) return;
    const request = ++seq;
    body.hidden = retry.hidden = save.disabled = true;
    checks = matches = [];
    status.textContent = t('activity.loading');
    try {
      const data = await api('/api/result-history',selected);
      if (request === seq && panel.open) display(data);
    } catch (error) {
      if (request !== seq || !panel.open) return;
      const stale = error.code === 'measurement_changed' || error.status === 409;
      status.textContent = t(stale ? 'measure.changed' : 'trend.failed');
      retry.hidden = stale;
    }
  }

  $('check-log-close').onclick = () => panel.close();
  retry.onclick = load;
  size.onchange = compare;
  filter.onchange = applyFilter;
  prev.onclick = () => { if (!prev.disabled) { --page; drawPage(); } };
  next.onclick = () => { if (!next.disabled) { ++page; drawPage(); } };
  save.onclick = () => {
    if (panel.open && !save.disabled && matches.length) return saveAsFallback(checkLogCsv(matches),'measurement-history.csv');
  };
  panel.addEventListener('close', () => {
    if (panel.open) return;
    ++seq;
    selected = null;
    checks = matches = [];
    body.hidden = true;
    $('check-log-address').textContent = status.textContent = table.innerHTML = filter.innerHTML = '';
    $('check-log-summary').innerHTML = $('check-log-compare').innerHTML = '';
  });
  return row => {
    if (panel.open || !row?.detail_token) return;
    selected = {proxy:row.proxy,detail_token:row.detail_token};
    $('check-log-address').textContent = row.proxy;
    panel.showModal();
    panel.scrollTop = 0;
    return load();
  };
}

let pendingLoadResults = false;
let resultRevision = 0;

const resultPageSize = 50;

function setupResultPages() {
  const jump = $('result-page-jump'), input = $('result-page-input'), error = $('result-page-error');
  if (!jump || !input || !error) return;

  function clearError() {
    input.setAttribute('aria-invalid','false');
    error.hidden = true;
    error.textContent = '';
  }
  function navigate(number) {
    if (resultState.loading || !resultData || !resultData.total) return;
    const pages = Math.ceil(resultData.total / resultPageSize);
    if (!Number.isSafeInteger(number) || number < 1 || number > pages) {
      input.setAttribute('aria-invalid','true');
      error.textContent = t('results.pageInvalid',{pages:fmt(pages)});
      error.hidden = false;
      input.focus();
      input.select();
      return;
    }
    clearError();
    input.value = '';
    const target = (number - 1) * resultPageSize;
    if (target === resultData.offset) return;
    offset = target;
    return loadResults({pageChange:true});
  }
  input.oninput = clearError;
  input.onkeydown = event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      input.value = '';
      clearError();
    }
  };
  jump.onsubmit = event => {
    event.preventDefault();
    const text = input.value.trim();
    return navigate(/^\d+$/.test(text) ? Number(text) : NaN);
  };
  $('result-first').onclick = () => navigate(1);
  $('prev').onclick = () => navigate(Math.floor(offset / resultPageSize));
  $('next').onclick = () => navigate(Math.floor(offset / resultPageSize) + 2);
  $('result-last').onclick = () => navigate(Math.ceil((resultData?.total || 0) / resultPageSize));
}

function syncResultPages(loading) {
  const total = resultData?.total || 0;
  const start = resultData?.offset || 0;
  const single = total <= resultPageSize;
  for (const id of ['result-first','prev']) if ($(id)) $(id).disabled = loading || !start;
  for (const id of ['result-last','next']) if ($(id)) $(id).disabled = loading || start + resultPageSize >= total;
  if ($('result-page-go')) $('result-page-go').disabled = loading || single;
  const input = $('result-page-input');
  if (!input) return;
  input.disabled = loading || single;
  if (loading) return;
  $('result-page-jump').hidden = single;
  $('result-page-error').hidden = true;
  $('result-page-error').textContent = '';
  input.setAttribute('aria-invalid','false');
  input.value = '';
  input.placeholder = String(Math.floor(start / resultPageSize) + 1);
}

function setResultsLoading(loading) {
  resultState.loading = loading;
  if (loading && $('target-health-dialog')?.open) $('target-health-dialog').dispatchEvent(new Event('resultschange'));
  const table = $('result-table');
  if (table) {
    table.inert = loading;
    table.setAttribute('aria-busy', String(loading));
  }
  for (const id of ['selection-action-bar', 'copy-page', 'matrix-body', 'country-distribution-card',
                    'result-filter-summary', 'result-filter-help', 'result-read-warning', 'fresh-file', 'ranking-tools']) {
    if ($(id)) $(id).inert = loading || !resultData;
  }
  if ($('refresh-results')) $('refresh-results').disabled = loading;
  syncResultPages(loading);
}

function scheduleResults() {
  // A response for the old input can arrive during the debounce interval.
  ++resultRevision;
  pendingLoadResults = false;
  setResultsLoading(true);
  offset = 0;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadResults, 150);
}

async function loadResults({pageChange = false} = {}) {
  clearTimeout(searchTimer);
  const revision = ++resultRevision;
  if (resultBusy) {
    pendingLoadResults = true;
    return;
  }
  resultBusy = true;
  pendingLoadResults = false;
  setResultsLoading(true);
  try {
    const params = {...resultQuery(), regions: '1', explain: '1', fresh_file: '1', detail_tokens:'1'};
    const matrix = $('matrix-panel');
    if (matrix && !matrix.classList.contains('hidden')) {
      params.matrix = '1';
      $('matrix-body').textContent = '…';
      $('matrix-note').textContent = '';
    }
    // Never place a note search or private tag in the URL or browser history.
    const requestPage = () => params.mark || params.tag || params.note_q
      ? api('/api/results/query', {query:params})
      : api('/api/results?' + new URLSearchParams(params));
    let data = await requestPage();
    if (revision !== resultRevision) return;
    if (params.offset && params.offset >= data.total) {
      // Only a current response may correct the page. A zero total needs no retry.
      params.offset = Math.max(0, Math.floor((data.total - 1) / resultPageSize) * resultPageSize);
      if (data.total > 0) {
        data = await requestPage();
        if (revision !== resultRevision) return;
      }
    }
    offset = data.total ? params.offset : 0;
    resultTargets = data.targets || [];
    const wrapper = $('result-table')?.parentElement;
    if (wrapper && resultData?.offset !== offset) wrapper.scrollTop = 0;
    const stableNotice = $('result-stability-notice');
    if (stableNotice) {
      stableNotice.hidden = !params.stable_only;
      stableNotice.textContent = !params.stable_only ? '' :
        t(data.published ? 'workspace.stability.criteria' : 'workspace.stability.publishedOnly');
    }
    const networkNotice = $('network-type-notice');
    if (networkNotice) {
      const state = data.network_facts?.state;
      networkNotice.hidden = !params.network_type || state === 'ready';
      networkNotice.textContent = networkNotice.hidden ? '' :
        uiLabel(state === 'error' ? 'comparison.badFacts' : 'comparison.filterNoFacts');
    }
    resultData = {...data, offset};
    resultState.digest = data.scope_digest || '';
    syncSelectionScope(resultState.digest);
    renderViewTabs(data);
    renderResults(resultData);
    if (pageChange && wrapper) wrapper.scrollIntoView({block:'nearest',inline:'nearest'});
    if (params.matrix && !matrix.classList.contains('hidden')) renderMatrix(resultData);
  } catch (error) {
    if (revision !== resultRevision) return;
    resultData = null;
    resultTargets = [];
    resultState.digest = '';
    renderCountryDistribution(null);
    for (const id of ['result-filter-summary','result-filter-help','fresh-file','network-type-notice','result-stability-notice']) {
      if ($(id)) $(id).hidden = true;
    }
    for (const id of ['result-total', 'page-number', 'result-context', 'matrix-note']) {
      if ($(id)) $(id).textContent = '';
    }
    toast(error.message, true);
    renderResultsError(error);
    if ($('matrix-body')) $('matrix-body').textContent = error.message;
  } finally {
    resultBusy = false;
    if (pendingLoadResults) loadResults();
    else if (revision === resultRevision) setResultsLoading(false);
  }
}

function renderCheckHistory(row) {
  const recent = row.recent_checks || [];
  const passed = recent.filter(check => check.passed);
  const times = passed.map(check => check.latency_ms).filter(Number.isFinite).sort((a, b) => a - b);
  const mid = Math.floor(times.length / 2);
  const median = !times.length ? null : times.length % 2 ? times[mid] : (times[mid - 1] + times[mid]) / 2;
  const time = stamp => Number.isFinite(stamp) && stamp > 0 && stamp < 8640000000000
    ? new Date(stamp * 1000).toLocaleString(lang) : '—';
  const last = row.history?.last_ok ?? passed[0]?.checked_at;
  const stat = (label, value) => `<div class="rep-stat-col">
    <span class="rep-stat-label">${esc(t(label))}</span><strong>${esc(value)}</strong></div>`;
  const stability = row.stability;
  const measured = (passed, checks) => Number.isSafeInteger(checks) && checks > 0 &&
    Number.isSafeInteger(passed) && passed >= 0 && passed <= checks ? fmt(passed) + ' / ' + fmt(checks) : '—';
  const average = (value, count) => Number.isFinite(value) && value >= 0 && Number.isSafeInteger(count) && count > 0
    ? t('workspace.stability.measured', {time:t('unit.ms', {value:fmt(value)}), count:fmt(count)}) : '—';
  const score = stability?.score;
  const confirmed = Number.isInteger(score) && score >= 0 && score <= 100;
  const summary = row.stability === undefined ? '' : `
    <h3>${esc(t('workspace.stability.title'))}</h3>
    ${confirmed ? `<div class="reputation-card-grid">
      ${stat('workspace.stability.day', measured(stability.passed_24h, stability.checks_24h))}
      ${stat('workspace.stability.week', measured(stability.passed_7d, stability.checks_7d))}
      ${stat('workspace.stability.averageDay', average(stability.avg_latency_ms_24h, stability.latency_samples_24h))}
      ${stat('workspace.stability.averageWeek', average(stability.avg_latency_ms_7d, stability.latency_samples_7d))}
      ${stat('workspace.personal.firstSeen', time(row.first_seen_in_collection))}
      ${stat('workspace.stability.first', time(stability.first_seen))}
      ${stat('workspace.stability.last', time(stability.last_ok))}
      ${stat('workspace.stability.streak', Number.isSafeInteger(stability.failure_streak) && stability.failure_streak >= 0
        ? fmt(stability.failure_streak) : '—')}
      ${stat('workspace.stability.score', fmt(score) + ' (' + measured(stability.recent_passed, stability.recent_checks) + ')')}
    </div>` : ''}
    <p class="hint">${esc(t(confirmed ? 'workspace.stability.hint' : 'workspace.stability.empty'))}</p>
    ${typeof stability?.stable === 'boolean' ? `<p class="hint">${esc(t(stability.stable
      ? 'workspace.stability.meetsFilter' : 'workspace.stability.belowFilter'))}</p>` : ''}
    ${stability?.limited ? `<p class="hint">${esc(t('workspace.stability.partial'))}</p>` : ''}`;
  const ratio = t('details.passedRatio', {passed:fmt(passed.length), total:fmt(recent.length)});
  const timeline = recent.slice().reverse().map(check =>
    `<span class="${check.passed ? 'is-pass' : 'is-fail'}">${check.passed ? '✓' : '×'}</span>`).join('');
  const checks = recent.map(check => `<tr>
    <td>${esc(time(check.checked_at))}</td>
    <td><span class="badge ${check.passed ? 'pass' : 'fail'}">${esc(t(check.passed ? 'details.success' : 'view.failed'))}</span></td>
    <td>${latencyBadge(check.latency_ms)}</td>
  </tr>`).join('');
  return `<section class="detail-reputation-card check-history">
    <div class="reputation-card-grid">
      ${stat('col.uptime', checkRatio(row.history))}
      ${stat('details.lastPass', time(last))}
    </div>
    ${summary}
    ${row.detail_token ? `<button type="button" class="button light chip" id="check-log-open">${esc(t('trend.open'))}</button>` : ''}
    ${recent.length ? `<details>
      <summary>${esc(t('details.recent'))} · ${esc(ratio)}
        <span class="check-history-strip" aria-hidden="true">${timeline}</span>
      </summary>
      ${median !== null ? stat('details.median', ms(fmt(median))) : ''}
      <p class="hint">${esc(t('details.timeline'))}</p>
      <div class="table-wrap"><table class="matrix-table" aria-label="${esc(t('details.recent'))}">
        <thead><tr><th scope="col">${esc(t('col.time'))}</th><th scope="col">${esc(t('col.result'))}</th>
          <th scope="col">${esc(t('col.latency'))}</th></tr></thead>
        <tbody>${checks}</tbody>
      </table></div>
    </details>` : `<p class="hint">${esc(t('cat.noHistory'))}</p>`}
  </section>`;
}

function measurementHeader(row) {
  const number = row.access_revision;
  const stamp = row.checked_at;
  const checked = Number.isFinite(stamp) && stamp > 0 && stamp < 8640000000000
    ? new Date(stamp * 1000).toLocaleString(lang) : '—';
  const revision = Number.isSafeInteger(number) && number > 0
    ? t('measure.revision', {number:fmt(number)}) : '';
  const reason = /^E_[A-Z0-9_]{2,64}$/.test(row.admission_reason || '') ? row.admission_reason : '';
  const percent = new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:2});
  const required = Number(row.detailContext?.query.min_success ?? 2/3);
  const actual = row.min_target_reliability;
  const explanation = reason === 'E_CONFLICT_ACCESS_REVISION' ? t('measure.revisionMismatch')
    : Number.isFinite(actual) && Number.isFinite(required) && required > 0
      ? t('measure.threshold', {actual:percent.format(actual), required:percent.format(required)}) : '';
  return `<div class="measurement-summary">
    ${renderFreshnessBadge(row)}
    <strong>${esc(checked)}</strong> ${esc(revision)}
    ${reason ? `<code>${esc(reason)}</code>` : ''}
  </div>${explanation ? `<p class="hint">${esc(explanation)}</p>` : ''}`;
}

function attemptDescription(sample, outcome) {
  if (outcome === 'passed') return t('details.success');
  const code = sample.error_code || sample.error;
  if (outcome === 'assertion' && code === 'CONTENT_MISMATCH') return t('measure.content');
  if (outcome === 'assertion' && code === 'HASH_MISMATCH') return t('measure.hash');
  return t('targetHealth.' + outcome);
}

function attemptCard(sample, outcome) {
  const ok = outcome === 'passed';
  const code = sample.status;
  const status = Number.isInteger(code) && code >= 100 && code <= 599 ? 'HTTP ' + code : t('measure.noStatus');
  const elapsed = sample.ms ?? sample.elapsed_ms ?? sample.latency_ms;
  const timing = Number.isFinite(elapsed) && elapsed >= 0;
  const bytes = Number.isSafeInteger(sample.bytes) && sample.bytes >= 0 ? fmt(sample.bytes) + ' B' : '—';
  const title = Number.isSafeInteger(sample.attempt) && sample.attempt > 0
    ? t('details.attemptNum', {number:fmt(sample.attempt)}) : t('measure.unnumbered');
  return `<div class="attempt-card ${ok ? 'attempt-ok' : 'attempt-fail'}">
    <div class="attempt-card-header">
      <span class="attempt-title">${esc(title)}</span>
      <span class="badge attempt-verdict ${ok ? 'pass' : 'fail'}">${esc(t(ok ? 'details.success' : 'measure.failed'))}</span>
    </div>
    <div class="status-code-pill ${ok ? 'code-2xx' : 'code-err'}">${esc(status)}</div>
    ${ok ? '' : `<div class="attempt-reason">${esc(attemptDescription(sample,outcome))}</div>`}
    <div class="attempt-metrics">
      <div class="attempt-metric">
        <span class="metric-label">${esc(t('details.time'))}</span>
        <span class="metric-value">${timing ? esc(ms(fmt(elapsed))) : '—'}</span>
      </div>
      <div class="attempt-metric">
        <span class="metric-label">${esc(t('details.bytes'))}</span>
        <span class="metric-value">${esc(bytes)}</span>
      </div>
    </div>
  </div>`;
}

function renderAttemptInspector(row) {
  const mode = $('attempt-view'), container = $('attempt-groups');
  const targets = row.detailContext.targets;
  const groups = targets.map(() => []);
  const context = row.detailContext, service = $('attempt-service');
  const chosen = Number.isInteger(context.service) && groups[context.service] ? context.service : null;
  const samples = Array.isArray(row.samples) ? row.samples : [];
  const counts = new Map();
  let passed = 0, invalid = row.samples != null && !Array.isArray(row.samples) ? 1 : 0;
  samples.forEach((sample, index) => {
    const outcome = row.attempt_outcomes?.[index];
    const target = sample?.target;
    if (!Number.isInteger(target) || !groups[target] || typeof sample?.ok !== 'boolean'
        || (sample.ok ? outcome !== 'passed' : !healthReasons.includes(outcome))) {
      ++invalid;
      return;
    }
    if (chosen !== null && target !== chosen) return;
    groups[target].push({sample, outcome});
    counts.set(outcome,(counts.get(outcome) || 0) + 1);
    if (sample.ok) ++passed;
  });
  service.innerHTML = `<option value="">${esc(t('measure.allServices'))}</option>` + targets.map((target,index) => {
    const name = target.name || target.url || t('details.targetService',{number:index+1});
    return `<option value="${index}">${fmt(index+1)} · ${esc(name)}</option>`;
  }).join('');
  service.value = chosen === null ? '' : String(chosen);
  service.disabled = targets.length < 2;
  service.onchange = () => {
    context.service = service.value === '' ? null : Number(service.value);
    context.filter = 'all';
    renderAttemptInspector(row);
  };
  const total = chosen === null ? samples.length - Math.min(samples.length, invalid) : groups[chosen].length;
  const filters = [['all', t('measure.all'), total], ['failed', t('measure.failures'), total-passed],
    ['passed', t('measure.successes'), passed]];
  for (const reason of healthReasons) {
    if (counts.has(reason)) filters.push([reason,t('targetHealth.' + reason),counts.get(reason)]);
  }
  mode.innerHTML = filters.map(([key,label,n]) =>
    `<option value="${key}">${esc(label)} · ${fmt(n)}</option>`).join('');
  mode.value = row.detailContext.filter || 'all';
  mode.disabled = !total;
  $('attempt-invalid').textContent = invalid ? t('measure.invalid', {count:fmt(invalid)}) : '';
  const draw = () => {
    const selected = row.detailContext.filter = mode.value;
    let shown = 0;
    container.innerHTML = groups.map((group,index) => {
      if (chosen !== null && index !== chosen) return '';
      const target = targets[index];
      const successful = group.filter(item => item.outcome === 'passed').length;
      const visible = group.filter(({outcome}) => selected === 'all' ||
        (selected === 'failed' ? outcome !== 'passed' : selected === outcome));
      if (!visible.length && selected !== 'all') return '';
      shown += visible.length;
      const label = group.length ? t('details.passedRatio', {passed:fmt(successful), total:fmt(group.length)})
        : t(row.aborted === true ? 'targetHealth.skipped_rows' : 'targetHealth.missing_rows');
      const tone = !group.length ? 'subtle' : successful === group.length ? 'pass-all' : successful ? 'pass-part' : 'pass-none';
      return `<section class="target-detail-section">
        <div class="target-detail-header">
          <div class="target-title-group">
            <span class="target-num-badge">${index+1}</span>
            <div class="target-title-texts">
              <h3 class="target-name">${esc(target.name || t('details.targetService', {number:index+1}))}</h3>
              <span class="target-url">${esc(target.url || '')}</span>
            </div>
          </div>
          <span class="badge target-ratio-badge ${tone}">${esc(label)}</span>
        </div>
        <div class="attempt-grid">${visible.map(({sample,outcome}) => attemptCard(sample,outcome)).join('')}</div>
      </section>`;
    }).join('');
    $('attempt-visible').textContent = t('measure.shown', {shown:fmt(shown), total:fmt(total)});
    if (!container.innerHTML) container.innerHTML = `<p class="hint">${esc(t('measure.empty'))}</p>`;
  };
  mode.onchange = draw;
  draw();
}

function renderDetails(row) {
  const titleEl = $('details-title');
  if (titleEl) titleEl.textContent = row.proxy;
  const verdict = row.reputation && typeof row.reputation === 'object' ? row.reputation : {};
  const repStatus = reputationStatus(row);
  const dnsblItems = Array.isArray(verdict.dnsbl) ? verdict.dnsbl : [];

  const dnsblBadges = dnsblItems.length ? dnsblItems.map(item => {
    const isListed = item.status === 'listed';
    const isClear = item.status === 'clear';
    const cls = isListed ? 'dnsbl-pill listed' : isClear ? 'dnsbl-pill clear' : 'dnsbl-pill unk';
    const label = t(isListed ? 'dnsbl.listed' : isClear ? 'dnsbl.clear' : 'dnsbl.noAnswer');
    return `<span class="${cls}"><span class="dnsbl-zone">${esc(item.zone)}</span> <span class="dnsbl-status">${esc(label)}</span></span>`;
  }).join(' ') : `<span class="detail-val-dim">${esc(t('dnsbl.notChecked'))}</span>`;

  let html = measurementHeader(row) + `<div class="detail-reputation-card">
    <div class="reputation-card-grid">
      <div class="rep-stat-col">
        <span class="rep-stat-label">${esc(t('details.cleanliness'))}</span>
        <div class="rep-stat-val">${reputationBadge(row)}</div>
      </div>
      <div class="rep-stat-col">
        <span class="rep-stat-label">DNSBL / Denylist</span>
        <div class="dnsbl-pill-group">${dnsblBadges}</div>
      </div>
      ${verdict.local_rule ? `<div class="rep-stat-col"><span class="rep-stat-label">${esc(t('details.localRule'))}</span><code class="local-rule-code">${esc(verdict.local_rule)}</code></div>` : ''}
      ${row.speed ? `<div class="rep-stat-col"><span class="rep-stat-label">${esc(t('sort.bandwidth'))}</span>
        <div class="rep-stat-val">${esc(speedReading(row.speed, true))}</div></div>` : ''}
      <div class="rep-stat-col">
        <span class="rep-stat-label">${esc(t('col.anonymity'))}</span>
        <div class="rep-stat-val">${anonymityBadge(row)}${row.anonymity && row.anonymity.exit_ip ? ` <span class="exit-ip-badge">IP: ${esc(row.anonymity.exit_ip)}</span>` : ''}</div>
      </div>
    </div>
    ${row.aborted ? `<div class="detail-aborted-banner">${esc(t('details.aborted'))}</div>` : ''}
  </div>`;

  html += renderCheckHistory(row);
  html += `<div class="attempt-filter">
    <label><span>${esc(t('measure.service'))}</span><select id="attempt-service"></select></label>
    <label><span>${esc(t('measure.filter'))}</span><select id="attempt-view"></select></label>
    <span id="attempt-visible" class="hint" role="status"></span>
  </div>
  <p id="attempt-invalid" class="hint"></p>
  <div id="attempt-groups"></div>`;
  $('details-body').innerHTML = html;
  if ($('check-log-open')) $('check-log-open').onclick = () => openCheckLog(row);
  renderAttemptInspector(row);
}

// Unsaved changes live only in this tab, keyed by the address whose dialog was closed.
const markDrafts = new Map();
let markEditor = null;

function measurementChanged() {
  const error = new Error(t('measure.changed'));
  error.code = 'measurement_changed';
  return error;
}

async function readMeasurement(summary, context) {
  const {proxy, detail_token} = summary;
  if (!detail_token || !context) throw measurementChanged();
  const row = await api('/api/result-detail', {proxy, detail_token, query:context.query});
  if (row?.proxy !== proxy || row.detail_token !== detail_token) throw measurementChanged();
  return {...row, detailContext:context};
}


function markValues(row) {
  return {note: String(row.note || '').replace(/\r\n?/g, '\n'), favorite: !!row.favorite,
    tags: [...new Set(row.tags || [])].sort()};
}

function markChanges(base, values) {
  const changes = {};
  for (const key of ['note', 'favorite', 'tags']) {
    if (JSON.stringify(base[key]) !== JSON.stringify(values[key])) changes[key] = values[key];
  }
  return changes;
}

function readMarkFields() {
  return {note: $('edit-note').value, favorite: $('edit-favorite').checked, tags:[...markEditor.tags].sort()};
}

function writeMarkFields(values, pending = '') {
  $('edit-note').value = values.note;
  $('edit-favorite').checked = values.favorite;
  $('edit-tag').value = pending;
  markEditor.tags = new Set(values.tags);
  renderMarkTags();
}

function renderMarkTags() {
  markEditor.tagsDirty = markEditor.tags.size !== markEditor.base.tags.length ||
    markEditor.base.tags.some(tag => !markEditor.tags.has(tag));
  const tags = $('edit-tags');
  tags.innerHTML = Array.from(markEditor.tags, (tag, index) =>
    `<button type="button" class="button light chip" data-remove-mark="${index}"
      aria-label="${esc(t('edit.remove', {tag}))}">${esc(tag)} ×</button>`).join('');
}

function savedMarkText(row) {
  const lines = [row.favorite ? t('personal.favorite') : t('edit.notFavorite')];
  if (row.tags?.length) lines.push(row.tags.join(' · '));
  lines.push(row.note || t('edit.noNote'));
  return lines.join('\n');
}

function markStatus(key) {
  if (!markEditor) return;
  if (key !== undefined) markEditor.message = key;
  const {base, latest, saving, message, tags} = markEditor;
  const dirty = markEditor.tagsDirty || base.note !== $('edit-note').value ||
    base.favorite !== $('edit-favorite').checked || !!$('edit-tag').value.trim();
  const editable = !!markEditor.versions;
  const count = $('edit-note').value.length;
  $('edit-summary').textContent = [$('edit-favorite').checked ? '★' : '',
    tags.size ? t('edit.tags', {count:fmt(tags.size)}) : '', count ? t('results.note') : '',
    dirty ? t('edit.draft') : '' ].filter(Boolean).join(' · ');
  $('edit-length').textContent = fmt(count) + ' / ' + fmt(2000);
  $('edit-fields').disabled = !!saving || !editable;
  $('edit-fields').hidden = !editable;
  $('edit-actions').hidden = !editable || !!latest;
  $('edit-save').disabled = !dirty || !!saving || !!latest || !editable;
  $('edit-discard').disabled = !dirty || !!saving;
  $('edit-add').disabled = !$('edit-tag').value.trim() || !!saving;
  $('edit-conflict').hidden = !latest;
  $('edit-latest').textContent = latest ? savedMarkText(latest) : '';
  $('edit-status').textContent = saving ? t('edit.saving') : latest ? t('edit.review')
    : message ? t(message) : dirty ? t('edit.unsaved') : '';
}

function closeMarkEditor() {
  if (markEditor?.versions) {
    const {proxy, base, versions} = markEditor;
    const values = readMarkFields();
    const pending = $('edit-tag').value;
    if (Object.keys(markChanges(base, values)).length || pending.trim()) {
      markDrafts.set(proxy, {base, versions, values, pending});
    } else markDrafts.delete(proxy);
  }
  markEditor = null;
  const panel = $('detail-editor');
  if (panel) {
    panel.hidden = true;
    $('edit-note').value = $('edit-tag').value = '';
    $('edit-tags').textContent = $('edit-latest').textContent = $('edit-readonly').textContent = '';
  }
}

function openMarkEditor(row) {
  const panel = $('detail-editor');
  if (!panel) return;
  const base = markValues(row);
  const versions = row.annotation_versions;
  const draft = versions && markDrafts.get(row.proxy);
  markEditor = {proxy:row.proxy, detail_token:row.detail_token, context:row.detailContext,
    base, versions, message:'', saving:false, latest:null};
  panel.hidden = false;
  panel.open = !!draft || !!base.note;
  $('edit-readonly').hidden = !!versions;
  $('edit-readonly').textContent = versions ? '' : t('edit.readonly') + '\n' + savedMarkText(base);
  if (draft) {
    const changes = markChanges(draft.base, draft.values);
    if (Object.keys(changes).some(key => draft.versions[key] !== versions[key])) {
      markEditor.latest = row;
      markEditor.base = draft.base;
      markEditor.versions = draft.versions;
      writeMarkFields(draft.values, draft.pending);
    } else {
      writeMarkFields({...base, ...changes}, draft.pending);
    }
  } else writeMarkFields(base);
  markStatus(draft ? 'edit.restored' : '');
}

function addMarkTag() {
  const input = $('edit-tag');
  const tag = input.value.trim();
  if (!tag || !markEditor || markEditor.saving) return;
  markEditor.tags.add(tag);
  input.value = '';
  renderMarkTags();
  markStatus('');
}

function reconcileMarks(keep) {
  const current = markEditor?.latest;
  if (!current) return;
  const saved = markValues(current);
  const pending = $('edit-tag').value;
  const changes = markChanges(markEditor.base, readMarkFields());
  if (changes.tags) {
    // Replay only the user's additions and removals on the newly read list.
    const combined = new Set(saved.tags);
    for (const tag of markEditor.base.tags) if (!markEditor.tags.has(tag)) combined.delete(tag);
    for (const tag of changes.tags) if (!markEditor.base.tags.includes(tag)) combined.add(tag);
    changes.tags = [...combined].sort();
  }
  detailRow = current;
  markEditor.base = saved;
  markEditor.versions = current.annotation_versions;
  markEditor.latest = null;
  markDrafts.delete(current.proxy);
  writeMarkFields(keep ? {...saved, ...changes} : saved, keep ? pending : '');
  markStatus(keep ? 'edit.reviewSave' : '');
}

async function saveMarks() {
  const editor = markEditor;
  if (!editor?.versions || editor.saving || editor.latest) return;
  addMarkTag();
  const changes = markChanges(editor.base, readMarkFields());
  if (!Object.keys(changes).length) return;
  editor.saving = true;
  markStatus();
  try {
    const saved = await api('/api/annotations/edit', {
      proxy:editor.proxy, changes, annotation_versions:editor.versions
    });
    if (markEditor !== editor || saved.proxy !== editor.proxy) return;
    if (saved.history) pushHistory(saved.history);
    markDrafts.delete(editor.proxy);
    detailRow = {...detailRow, ...markValues(saved), annotation_versions:saved.annotation_versions};
    editor.base = markValues(saved);
    editor.versions = saved.annotation_versions;
    writeMarkFields(editor.base);
    editor.message = 'edit.saved';
    if (saved.changed) loadResults();
  } catch (error) {
    if (markEditor !== editor) return;
    editor.message = 'edit.failed';
    if (error.status === 409) {
      try {
        const latest = await readMeasurement(editor, editor.context);
        if (latest.proxy === editor.proxy && latest.annotation_versions) editor.latest = latest;
        else editor.message = 'edit.missing';
      } catch { editor.message = 'edit.missing'; }
    }
  } finally {
    editor.saving = false;
    if (markEditor === editor) markStatus();
  }
}

function setupMarkEditor() {
  const panel = $('detail-editor');
  if (!panel) return;
  $('edit-favorite').onchange = $('edit-note').oninput = $('edit-tag').oninput = () => markStatus('');
  $('edit-add').onclick = () => { addMarkTag(); $('edit-tag').focus(); };
  $('edit-tag').onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); addMarkTag(); }
  };
  $('edit-tags').onclick = event => {
    const button = event.target.closest('[data-remove-mark]');
    if (!button || !markEditor || markEditor.saving) return;
    markEditor.tags.delete([...markEditor.tags][Number(button.dataset.removeMark)]);
    renderMarkTags();
    markStatus('');
    $('edit-tag').focus();
  };
  $('edit-save').onclick = saveMarks;
  $('edit-discard').onclick = () => {
    if (!markEditor || markEditor.saving) return;
    markDrafts.delete(markEditor.proxy);
    writeMarkFields(markEditor.base);
    markStatus('');
  };
  $('edit-use').onclick = () => reconcileMarks(false);
  $('edit-keep').onclick = () => reconcileMarks(true);
  $('edit-note').onkeydown = event => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.isComposing) {
      event.preventDefault();
      saveMarks();
    }
  };
}

let detailsRequestSeq = 0;
async function details(summary, focusNote = false, context = null) {
  if (!summary?.proxy || markEditor?.saving) return;
  const dlg = $('details-dialog');
  if (!dlg) return;
  if (!context) {
    const {offset:_offset, ...query} = resultQuery();
    context = {query, targets:resultTargets.slice(), filter:'all'};
  }
  closeMarkEditor();
  detailRow = null;
  const seq = ++detailsRequestSeq;
  const body = $('details-body');
  body.innerHTML = '<div class="details-loading"><span class="spinner" aria-hidden="true"></span></div>';
  $('details-title').textContent = summary.proxy;
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
  try {
    const row = await readMeasurement(summary, context);
    if (seq !== detailsRequestSeq || !dlg.open) return;
    detailRow = row;
    renderDetails(row);
    openMarkEditor(row);
    if (Number.isInteger(context.service)) {
      const field = $('attempt-service');
      (field.disabled ? $('attempt-view') : field).focus({preventScroll:true});
      field.scrollIntoView({block:'center'});
    }
    if (focusNote && row.annotation_versions) {
      $('detail-editor').open = true;
      $('edit-note').focus();
    }
  } catch (error) {
    if (seq !== detailsRequestSeq || !dlg.open) return;
    const stale = error.code === 'measurement_changed' || error.status === 409;
    body.innerHTML = `<p class="hint" role="alert">${esc(t(stale ? 'measure.changed' : 'measure.unavailable'))}</p>
      <button type="button" class="button light" id="detail-retry">${esc(t(stale ? 'results.refresh' : 'results.retry'))}</button>`;
    $('detail-retry').onclick = () => {
      if (seq !== detailsRequestSeq || !dlg.open) return;
      if (!stale) return details(summary, focusNote, context);
      dlg.close();
      return loadResults();
    };
  }
}

const detailsDialog = $('details-dialog');
const closeDetailsBtn = $('close-details');
// Play the exit animation (b-interactions layer) before actually closing.
function closeDialogAnimated(dlg) {
  if (!dlg || typeof dlg.close !== 'function') return;
  if (dlg.classList.contains('dialog-closing')) return;
  dlg.classList.add('dialog-closing');
  setTimeout(() => {
    dlg.classList.remove('dialog-closing');
    try { dlg.close(); } catch {}
  }, 170);
}
function requestDetailsClose() {
  if (markEditor?.saving) return;
  closeDialogAnimated(detailsDialog);
}
if (closeDetailsBtn) {
  closeDetailsBtn.onclick = (e) => {
    if (e) e.preventDefault();
    requestDetailsClose();
  };
}

if (detailsDialog) {
  detailsDialog.addEventListener('click', event => {
    if (event.target === detailsDialog) {
      const rect = detailsDialog.getBoundingClientRect();
      const isInDialog = (
        rect.top <= event.clientY &&
        event.clientY <= rect.bottom &&
        rect.left <= event.clientX &&
        event.clientX <= rect.right
      );
      if (!isInDialog && typeof detailsDialog.close === 'function') {
        requestDetailsClose();
      }
    }
  });

  detailsDialog.addEventListener('cancel', event => {
    event.preventDefault();
    requestDetailsClose();
  });
  detailsDialog.addEventListener('close', () => {
    ++detailsRequestSeq;
    closeMarkEditor();
    detailRow = null;
    $('details-body').textContent = '';
    detailsDialog.removeAttribute('open');
  });
}

if ($('add-target')) $('add-target').onclick = () => addTarget();
if ($('save-settings')) $('save-settings').onclick = save;
if ($('save-sources')) $('save-sources').onclick = save;
if ($('start')) $('start').onclick = () => start('run');
if ($('resume')) $('resume').onclick = () => start('scan');
if ($('recheck')) $('recheck').onclick = () => start('recheck');
if ($('recheck-passing')) $('recheck-passing').onclick = () => start('recheck_passing');
if ($('collect')) $('collect').onclick = () => start('collect');
if ($('collect-report')) $('collect-report').onclick = () => $('source-report')?.scrollIntoView({behavior: 'smooth', block: 'start'});
if ($('export')) $('export').onclick = () => start('export');
if ($('stop')) {
  $('stop').onclick = async () => {
    try {
      $('stop').disabled = true;
      await api('/api/stop', {});
      toast(t('toast.stopping'));
      await poll();
    } catch (error) {
      toast(error.message, true);
    }
  };
}

// Deleting local data used to be one click: the server removed the database,
// every generation and the logs, and only then printed what had gone.  The
// preview comes first, it says how many bytes are involved, and it can be
// cancelled without a single file being touched.
async function clearLocalData() {
  const box = $('cleanup-preview-box');
  try {
    const preview = await api('/api/maintenance/cleanup-preview');
    if (box) box.hidden = false;
    renderCleanupPreview(preview);
    await poll();
  } catch (error) {
    toast(error.message, true);
  }
}

function humanBytes(value) {
  const bytes = Number(value || 0);
  if (!isFinite(bytes) || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let index = 0;
  let size = bytes;
  while (size >= 1024 && index < units.length - 1) { size /= 1024; index += 1; }
  return (index ? size.toFixed(1) : String(Math.round(size))) + ' ' + units[index];
}

function humanWhen(stamp) {
  if (!stamp) return '';
  const at = Number(stamp) * 1000;
  if (!isFinite(at) || at <= 0) return '';
  const diff = Math.max(0, Date.now() - at);
  const minute = 60000, hour = 3600000, day = 86400000;
  if (diff < minute) return t('keys.usedAgo', {when: '< 1 min'});
  if (diff < hour) return t('keys.usedAgo', {when: Math.floor(diff / minute) + ' min'});
  if (diff < day) return t('keys.usedAgo', {when: Math.floor(diff / hour) + ' h'});
  return t('keys.usedAgo', {when: Math.floor(diff / day) + ' d'});
}

function renderCleanupPreview(preview) {
  const list = $('cleanup-preview-list');
  const total = $('cleanup-preview-total');
  const remove = (preview && preview.remove) || [];
  const protectedFiles = (preview && preview.protected) || [];
  if (list) {
    const rows = remove.map(item => `<div class="maint-row">
        <span class="maint-name">${esc(item.name)}</span>
        <span class="maint-size">${esc(humanBytes(item.bytes))}</span>
      </div>`);
    const kept = protectedFiles.map(item => `<div class="maint-row is-kept">
        <span class="maint-name">${esc(item.name)}</span>
        <span class="maint-size">${esc(humanBytes(item.bytes))} — ${esc(item.reason)}</span>
      </div>`);
    list.innerHTML = rows.join('') + (kept.length
      ? `<h4 class="maint-subhead">${esc(t('maint.protected'))}</h4>${kept.join('')}`
      : '');
  }
  if (total) total.textContent = t('maint.total', {size: humanBytes(preview && preview.total_bytes)});
  toast(t('maint.cleanupAsked'));
}

if ($('clear-data')) $('clear-data').onclick = clearLocalData;
document.querySelectorAll('[data-action="clear-data"]').forEach(button => { button.onclick = clearLocalData; });

if ($('cleanup-apply')) $('cleanup-apply').onclick = async () => {
  const button = $('cleanup-apply');
  button.disabled = true;
  try {
    const result = await api('/api/maintenance/cleanup', {});
    toast(t('maint.cleanupDone', {count: (result.removed || []).length}));
    const box = $('cleanup-preview-box');
    if (box) box.hidden = true;
    await poll();
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

if ($('cleanup-cancel')) $('cleanup-cancel').onclick = () => {
  const box = $('cleanup-preview-box');
  if (box) box.hidden = true;
  toast(t('maint.canceled'));
};

function retentionPolicy() {
  const days = $('retention-days');
  const keep = $('retention-keep');
  if (!days.reportValidity() || !keep.reportValidity()) return null;
  return {
    include: ['observations', 'results'],
    max_age_seconds: days.valueAsNumber > 0 ? days.valueAsNumber * 86400 : null,
    keep_newest: keep.valueAsNumber,
    expired_only: $('retention-expired').checked,
    vacuum: $('retention-vacuum').checked
  };
}

function setupRetention() {
  const previewButton = $('retention-preview');
  const applyButton = $('retention-apply');
  const box = $('retention-preview-box');
  if (!previewButton || !applyButton || !box) return;
  let policy = null;
  let selection = null;

  function invalidate() {
    policy = null;
    selection = null;
    box.hidden = true;
    applyButton.disabled = true;
  }
  for (const id of ['retention-days', 'retention-keep', 'retention-expired', 'retention-vacuum']) {
    $(id).addEventListener('input', invalidate);
    $(id).addEventListener('change', invalidate);
  }

  previewButton.onclick = async () => {
    if (previewButton.disabled) return;
    invalidate();
    const request = retentionPolicy();
    if (!request) return;
    policy = request;
    previewButton.disabled = true;
    try {
      const preview = await api('/api/maintenance/retention-preview', request);
      if (request !== policy) return;
      const history = preview.source_history || {};
      const items = [
        ...preview.targets,
        {table: 'source_generation', rows: history.generations},
        {table: 'source_generation_entry', rows: history.entries},
        {table: 'source_observation', rows: history.observations}
      ].filter(item => item.rows > 0);
      const rows = items.reduce((sum, item) => sum + item.rows, 0);
      const label = table => t('maint.table.' + table);
      const list = $('retention-preview-list');
      const total = $('retention-preview-total');
      if (!preview.runnable) {
        list.textContent = '';
        total.textContent = preview.blocked.map(item => t('maint.retentionBlocked', {
          table: label(item.table), refs: item.by.map(label).join(', ')
        })).join(' ');
      } else {
        list.innerHTML = items.map(item => `<div class="maint-row">
          <span class="maint-name">${esc(label(item.table))}</span>
          <span class="maint-size">${esc(fmt(item.rows))}</span>
        </div>`).join('');
        total.textContent = rows
          ? t('maint.retentionTotal', {rows: fmt(rows)})
          : t('maint.retentionNothing');
        selection = {
          preview_now: preview.now,
          preview_counts: Object.fromEntries(items.map(item => [item.table, item.rows]))
        };
        applyButton.disabled = !rows;
      }
      box.hidden = false;
    } catch (error) {
      if (request === policy) {
        invalidate();
        toast(error.message, true);
      }
    } finally {
      previewButton.disabled = false;
    }
  };

  applyButton.onclick = async () => {
    if (applyButton.disabled || !policy) return;
    const request = policy;
    const plan = selection;
    invalidate();
    if (JSON.stringify(retentionPolicy()) !== JSON.stringify(request)) return;
    previewButton.disabled = true;
    try {
      const report = await api('/api/maintenance/retention', {...request, ...plan});
      const rows = Object.values(report.deleted).reduce((sum, value) => sum + value, 0);
      toast(t('maint.retentionDone', {
        rows: fmt(rows), before: humanBytes(report.database_bytes_before),
        after: humanBytes(report.database_bytes_after)
      }));
      await poll();
    } catch (error) {
      toast(error.message, true);
    } finally {
      previewButton.disabled = false;
    }
  };
}
setupRetention();

let localBackups = [];
let backupNotice = null;
let backupsBusy = false;
let selectedRestoreBackup = null;
let restoreInputRevision = 0;
let restorePreviewRequest = null;

function listedRestoreBackup() {
  return selectedRestoreBackup && localBackups.find(backup =>
    backup.path === selectedRestoreBackup.path && backup.sha256 === selectedRestoreBackup.sha256);
}

function renderLocalBackups() {
  const selector = $('restore-backup');
  if (!selector) return;
  const options = localBackups.map(backup => {
    const date = new Date(backup.created_at * 1000).toLocaleString(lang);
    const filename = backup.path.split(/[/\\]/).pop();
    return new Option(`${date} · ${humanBytes(backup.bytes)} · ${filename}`, backup.path);
  });
  selector.replaceChildren(selector.options[0], ...options);
  selector.value = listedRestoreBackup()?.path || '';
  selector.disabled = !options.length;
  $('backup-status').textContent = backupNotice?.message
    ?? (backupNotice ? t(backupNotice.key, backupNotice.values) : '');
}

async function loadBackups(create = false) {
  if (backupsBusy || !$('restore-backup')) return;
  const createButton = $('backup-create');
  const refreshButton = $('backup-refresh');
  backupsBusy = createButton.disabled = refreshButton.disabled = true;
  backupNotice = {key: create ? 'maint.backupBusy' : 'maint.backupLoading'};
  renderLocalBackups();
  try {
    if (create) {
      const backup = await api('/api/maintenance/backup', {}, {timeoutMs: 120000});
      localBackups = [backup, ...localBackups.filter(item => item.path !== backup.path)];
      backupNotice = {key: 'maint.backupDone', values: {path: backup.path}};
    } else {
      const result = await api('/api/maintenance/backups', {});
      localBackups = result.backups;
      backupNotice = localBackups.length ? null : {key: 'maint.backupEmpty'};
      if (selectedRestoreBackup && !listedRestoreBackup()) {
        invalidateRestorePreview();
        backupNotice = {key: 'maint.backupSelectionChanged'};
      }
    }
  } catch (error) {
    backupNotice = {message: error.message};
  } finally {
    backupsBusy = createButton.disabled = refreshButton.disabled = false;
    renderLocalBackups();
  }
}

function invalidateRestorePreview() {
  restoreInputRevision += 1;
  restorePreviewRequest = null;
  $('restore-apply').disabled = true;
  $('restore-preview-box').hidden = true;
}

function restoreSourceChanged() {
  if (backupNotice?.key === 'maint.backupSelectionChanged') {
    backupNotice = localBackups.length ? null : {key: 'maint.backupEmpty'};
    renderLocalBackups();
  }
  invalidateRestorePreview();
}

function currentRestoreRequest() {
  const source = $('restore-source').value;
  const target = $('restore-target').value.trim();
  if (selectedRestoreBackup?.path === source) {
    return {source, target, backup_sha256: selectedRestoreBackup.sha256};
  }
  return {source: source.trim(), target};
}

if ($('backup-create')) $('backup-create').onclick = () => loadBackups(true);
if ($('backup-refresh')) $('backup-refresh').onclick = () => loadBackups();
if ($('restore-backup')) $('restore-backup').onchange = () => {
  const backup = localBackups.find(item => item.path === $('restore-backup').value);
  if (!backup) return;
  selectedRestoreBackup = backup;
  $('restore-source').value = backup.path;
  restoreSourceChanged();
};

if ($('restore-source')) $('restore-source').oninput = () => {
  selectedRestoreBackup = null;
  $('restore-backup').value = '';
  restoreSourceChanged();
};
if ($('restore-target')) $('restore-target').oninput = invalidateRestorePreview;

if ($('restore-preview')) $('restore-preview').onclick = async () => {
  const button = $('restore-preview');
  if (button.disabled) return;
  button.disabled = true;
  invalidateRestorePreview();
  const revision = restoreInputRevision;
  const request = currentRestoreRequest();
  try {
    const preview = await api('/api/maintenance/restore-preview', request);
    if (restoreInputRevision !== revision) return;
    const box = $('restore-preview-box');
    if (box) box.hidden = false;
    const list = $('restore-preview-list');
    if (list) {
      list.innerHTML = (preview.files || []).map(item =>
        `<div class="maint-row"><span class="maint-name">${esc(item[0])}</span>
          <span class="maint-size">${esc(humanBytes(item[1]))}</span></div>`).join('');
    }
    const note = $('restore-preview-note');
    if (note) {
      note.textContent = (preview.conflicts || []).length
        ? t('maint.restoreConflicts', {names: (preview.conflicts || []).join(', ')})
        : t('maint.restoreNote', {size: humanBytes(preview.total_bytes), target: preview.target_path});
    }
    restorePreviewRequest = preview.ok && preview.total_bytes ? request : null;
    $('restore-apply').disabled = !restorePreviewRequest;
  } catch (error) {
    if (restoreInputRevision === revision) toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

if ($('restore-apply')) $('restore-apply').onclick = async () => {
  const button = $('restore-apply');
  const request = restorePreviewRequest;
  if (button.disabled || !request) return;
  const current = currentRestoreRequest();
  if (request.source !== current.source || request.target !== current.target ||
      request.backup_sha256 !== current.backup_sha256) {
    invalidateRestorePreview();
    return;
  }
  invalidateRestorePreview();
  const previewButton = $('restore-preview');
  previewButton.disabled = true;
  try {
    const result = await api('/api/maintenance/restore', request);
    if (!result.verified) throw new Error(t('maint.backupVerificationFailed'));
    const target = (result.preview && result.preview.target_path) || '';
    toast(t('maint.restoreDone', {target}));
  } catch (error) {
    toast(error.message, true);
  } finally {
    previewButton.disabled = false;
  }
};

if ($('move-preview')) $('move-preview').onclick = async () => {
  const button = $('move-preview');
  button.disabled = true;
  try {
    const preview = await api('/api/maintenance/data-path', {
      target: (($('move-target') || {}).value || '').trim(), apply: false
    });
    const box = $('move-preview-box');
    if (box) box.hidden = false;
    const note = $('move-preview-note');
    if (note) note.textContent = t('maint.moveNote', {
      size: humanBytes(preview.total_bytes), target: preview.target_path
    });
    const apply = $('move-apply');
    if (apply) apply.disabled = !preview.total_bytes;
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

if ($('move-apply')) $('move-apply').onclick = async () => {
  const button = $('move-apply');
  button.disabled = true;
  try {
    const result = await api('/api/maintenance/data-path', {
      target: (($('move-target') || {}).value || '').trim(), apply: true
    });
    toast(t('maint.moveDone', {target: result.preview.target_path, note: result.note || ''}));
    const box = $('move-preview-box');
    if (box) box.hidden = true;
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

let isSyncingFilters = false;

function syncScanToResults(sourceId) {
  if (isSyncingFilters) return;
  isSyncingFilters = true;
  try {
    if (sourceId === 'protocol' || !sourceId) {
      if ($('protocol') && $('result-protocol')) $('result-protocol').value = $('protocol').value;
    }
    if (sourceId === 'min_anonymity' || !sourceId) {
      if ($('min_anonymity') && $('result-anon')) $('result-anon').value = $('min_anonymity').value;
    }
    if (sourceId === 'max_latency' || !sourceId) {
      if ($('max_latency') && $('result-max-latency')) $('result-max-latency').value = $('max_latency').value;
    }
    if (sourceId === 'countries' || !sourceId) {
      if ($('countries') && $('result-country')) {
        $('result-country').value = $('countries').value;
        if (typeof countriesComboboxInstance !== 'undefined' && countriesComboboxInstance) {
          countriesComboboxInstance.syncFromInput();
        }
      }
    }
    if (sourceId === 'top' || !sourceId) {
      if ($('top') && $('result-top')) $('result-top').value = $('top').value;
    }
    if (sourceId === 'min_success' || !sourceId) {
      if ($('min_success') && $('result-min')) {
        const val = $('min_success').value;
        if (![...$('result-min').options].some(o => o.value === val)) {
          $('result-min').add(new Option(`${Math.round(Number(val) * 100)}%`, val));
        }
        $('result-min').value = val;
      }
    }
    if (sourceId === 'exclude_hosting' || !sourceId) {
      if ($('exclude_hosting') && $('result-hosting')) {
        $('result-hosting').value = $('exclude_hosting').checked ? 'exclude' : 'keep';
      }
    }
    if (sourceId === 'sort' || !sourceId) {
      if ($('sort') && $('result-sort')) $('result-sort').value = $('sort').value;
    }
  } finally {
    isSyncingFilters = false;
  }
}

if ($('refresh-results')) $('refresh-results').onclick = () => { offset = 0; loadResults(); };

$('report-comparison')?.addEventListener('toggle', event => {
  if (event.currentTarget.open) loadExportReports();
});
$('report-compare-refresh')?.addEventListener('click', loadExportReports);
$('report-compare-before')?.addEventListener('change', loadReportComparison);
$('report-compare-after')?.addEventListener('change', loadReportComparison);

// Results controls are view/export filters only; they never mutate the next scan.
['result-sort', 'result-min', 'result-anon', 'result-protocol', 'result-max-latency', 'result-hosting', 'result-network-type', 'result-stable-only', 'result-top'].forEach(id => {
  const el = $(id);
  if (el) el.onchange = () => {
    offset = 0;
    loadResults();
  };
});

// Scan tab filters: sync to Results
['protocol', 'min_anonymity', 'max_latency', 'top', 'min_success', 'sort'].forEach(id => {
  const el = $(id);
  if (el) el.onchange = () => {
    syncScanToResults(id);
    if (currentTab === 'results') { offset = 0; loadResults(); }
  };
});
if ($('exclude_hosting')) {
  $('exclude_hosting').onchange = () => {
    syncScanToResults('exclude_hosting');
    if (currentTab === 'results') { offset = 0; loadResults(); }
  };
}
if ($('countries')) {
  $('countries').oninput = () => {
    syncScanToResults('countries');
    if (currentTab === 'results') scheduleResults();
  };
}

let searchTimer;
if ($('result-search')) $('result-search').oninput = scheduleResults;
if ($('result-country')) $('result-country').oninput = scheduleResults;

const presets = {
  quick: {attempts:1, timeout:5, connect_timeout:2, workers:256, prefilter:1024, fail_fast:true},
  balanced: {attempts:3, timeout:8, connect_timeout:4, workers:128, prefilter:512, fail_fast:true},
  thorough: {attempts:5, timeout:12, connect_timeout:6, prefilter:256, workers:128, fail_fast:true}
};

function markCopied(button, html) {
  if (!button) return;
  button.classList.add('copied');
  button.classList.remove('copy-pop');
  void button.offsetWidth;
  button.classList.add('copy-pop');
  if (!button.dataset.origHtml) button.dataset.origHtml = button.innerHTML;

  const copiedLabel = t('results.copied') || (lang === 'ru' ? 'Скопировано!' : 'Copied!');
  if (html) {
    button.innerHTML = html;
  } else {
    const textSpan = button.querySelector('.btn-text');
    const iconSpan = button.querySelector('.btn-icon');
    if (textSpan) {
      textSpan.textContent = '✓ ' + copiedLabel;
      if (iconSpan) iconSpan.textContent = '✓';
    } else {
      button.innerHTML = `<span class="btn-icon">✓</span> <span class="btn-text">${esc('✓ ' + copiedLabel)}</span>`;
    }
  }

  if (button._copyTimeout) clearTimeout(button._copyTimeout);
  button._copyTimeout = setTimeout(() => {
    button.classList.remove('copied');
    if (button.dataset.origHtml) {
      button.innerHTML = button.dataset.origHtml;
      delete button.dataset.origHtml;
    }
    delete button._copyTimeout;
  }, 1500);
}

function updateSegmentedGlider() {
  const control = document.querySelector('.segmented-control');
  if (!control) return;
  const active = control.querySelector('.segmented-btn.active');
  const glider = control.querySelector('.segmented-glider');
  if (!active || !glider) return;
  const cRect = control.getBoundingClientRect();
  const aRect = active.getBoundingClientRect();
  if (aRect.width === 0) return;
  const left = aRect.left - cRect.left;
  glider.style.width = `${aRect.width}px`;
  glider.style.transform = `translateX(${left}px)`;
  glider.style.opacity = '1';
}

function updateLineCounts() {
  const countLines = val => (val || '').split('\n').map(s => s.trim()).filter(s => s.length > 0 && !s.startsWith('#')).length;
  const pluralLines = c => {
    if (lang === 'ru') {
      const mod10 = c % 10;
      const mod100 = c % 100;
      if (mod100 >= 11 && mod100 <= 19) return `${c} строк`;
      if (mod10 === 1) return `${c} строка`;
      if (mod10 >= 2 && mod10 <= 4) return `${c} строки`;
      return `${c} строк`;
    }
    return c === 1 ? '1 line' : `${c} lines`;
  };
  const dZones = $('dnsbl-zones');
  const dCount = $('dnsbl-lines-count');
  if (dZones && dCount) {
    const c = countLines(dZones.value);
    dCount.textContent = pluralLines(c);
    dCount.classList.toggle('has-lines', c > 0);
  }
  const deny = $('denylist');
  const denyCount = $('denylist-lines-count');
  if (deny && denyCount) {
    const c = countLines(deny.value);
    denyCount.textContent = pluralLines(c);
    denyCount.classList.toggle('has-lines', c > 0);
  }
}

if ($('dnsbl-zones')) $('dnsbl-zones').addEventListener('input', updateLineCounts);
if ($('denylist')) $('denylist').addEventListener('input', updateLineCounts);
window.addEventListener('resize', updateSegmentedGlider);

document.querySelectorAll('[data-preset]').forEach(node => {
  if (!node) return;
  node.onclick = () => {
    const preset = presets[node.dataset.preset];
    if (!preset) return;
    for (const [key, value] of Object.entries(preset)) {
      const el = $(key);
      if (!el) continue;
      if (typeof value === 'boolean') el.checked = value; else el.value = value;
    }
    document.querySelectorAll('[data-preset]').forEach(b => b.classList.remove('active'));
    node.classList.add('active');
    updateSegmentedGlider();
    syncAllPresetChips();
    toast(t('preset.applied'));
  };
});

let lastGeoStatus = null;
function renderGeo(status) {
  lastGeoStatus = status;
  const statusEl = $('geo-status');
  if (!statusEl) return;
  if (status && status.available) {
    statusEl.className = 'badge success geo-ready-badge';
    statusEl.innerHTML = `<span class="status-dot green"></span> ` + esc(t('geo.ready', {count:fmt(status.ranges)}) + (status.providers ? t('geo.providers', {count:fmt(status.provider_ranges)}) : ''));
  } else {
    statusEl.className = 'badge subtle';
    statusEl.innerHTML = `<span class="status-dot gray"></span> ` + esc(t('geo.missing'));
  }
}
async function loadGeo() {
  try { renderGeo(await api('/api/geoip')); } catch {}
}
if ($('geo-update')) {
  $('geo-update').onclick = async () => {
    const btn = $('geo-update');
    const spinner = btn.querySelector('.btn-spinner');
    const label = btn.querySelector('.btn-label') || btn;
    btn.disabled = true;
    if (spinner) spinner.classList.remove('hidden');
    label.textContent = t('geo.downloading');
    toast(t('geo.downloading'));
    try {
      renderGeo(await api('/api/geoip/update', {}, {timeoutMs: 610000}));
      toast(t('geo.updated'));
      if (currentTab === 'results') loadResults();
    } catch (error) {
      toast(error.message, true);
    } finally {
      btn.disabled = false;
      if (spinner) spinner.classList.add('hidden');
      label.textContent = t('geo.download');
    }
  };
}
loadGeo();
if ($('copy-page')) {
  $('copy-page').onclick = async () => {
    if (resultState.loading) return;
    const proxies = ((resultData && resultData.rows) || []).map(row => row.proxy);
    if (!proxies.length) { toast(t('toast.copyEmpty'), true); return; }
    try {
      await navigator.clipboard.writeText(proxies.join('\n') + '\n');
      markCopied($('copy-page'), '<span class="btn-icon">✓</span> <span>' + esc(t('results.copied') || 'Скопировано!') + '</span>');
      toast(t('toast.copied', {count:fmt(proxies.length)}));
    } catch {
      toast(t('toast.copyFailed'), true);
    }
  };
}
function setupMarkTransfer() {
  const panel = $('marks-preview');
  if (!panel) return;
  const save = $('marks-export'), include = $('marks-with-notes'), message = $('marks-message');
  const open = $('marks-open'), picker = $('marks-file'), choices = $('marks-fields');
  const status = $('marks-status'), counts = $('marks-counts'), replace = $('marks-replace');
  const apply = $('marks-apply'), retry = $('marks-retry'), cancel = $('marks-cancel');
  const keys = ['favorite', 'tags', 'note'];
  let draft = null;
  const active = request => panel.open && draft === request;

  save.onclick = async () => {
    if (save.disabled) return;
    save.disabled = include.disabled = true;
    message.textContent = t('marksFile.saving');
    try {
      const file = await api('/api/annotations/export', {include_notes:include.checked});
      if (!file.entries.length) {
        message.textContent = t('marksFile.empty');
        return;
      }
      const blob = new Blob([JSON.stringify(file)], {type:'application/json;charset=utf-8'});
      await saveAsFallback(blob, 'proxy-workbench-marks.json');
      message.textContent = t('marksFile.saved', {n:fmt(file.entries.length)});
      include.checked = false;
    } catch (error) {
      message.textContent = error.message || t('marksFile.invalid');
    } finally {
      save.disabled = include.disabled = false;
    }
  };

  function show(phase, text, stats) {
    draft.phase = phase;
    const pending = phase === 'saving';
    cancel.disabled = pending;
    choices.disabled = pending || phase === 'reading' || phase === 'invalid';
    apply.disabled = phase !== 'ready';
    retry.hidden = phase !== 'retry';
    status.textContent = text;
    counts.hidden = !stats;
    const rows = ['total', 'added', 'updated', 'unchanged', 'favorites_added', 'tags_added',
                  'notes_added', 'notes_kept', 'notes_replaced'];
    counts.innerHTML = stats ? rows.map(key =>
      `<div class="maint-row"><span>${esc(t('marksFile.' + (key === 'unchanged' ? 'unchangedCount' : key)))}</span><strong>${fmt(stats[key])}</strong></div>`
    ).join('') : '';
    apply.textContent = stats?.notes_replaced
      ? t('marksFile.confirmReplace', {n:fmt(stats.notes_replaced)}) : t('marksFile.apply');
  }

  async function preview() {
    if (!draft?.document || draft.phase === 'saving') return;
    const current = draft;
    const seq = ++current.sequence;
    const fields = keys.filter(key => $('marks-' + key).checked);
    replace.disabled = !fields.includes('note');
    if (replace.disabled) replace.checked = false;
    current.confirmed = null;
    if (!fields.length) { show('select', t('marksFile.select')); return; }
    const request = {document:current.document, fields, note_mode:replace.checked ? 'replace' : 'keep'};
    show('checking', t('settings.importPreviewLoading'));
    try {
      const report = await api('/api/annotations/import-preview', request);
      if (!active(current) || seq !== current.sequence) return;
      const stats = report.counts;
      if (!stats.changed) { show('unchanged', t('marksFile.unchanged'), stats); return; }
      current.confirmed = {...request, preview_token:report.preview_token};
      show('ready', t('marksFile.change', {n:fmt(stats.changed)}), stats);
    } catch (error) {
      if (active(current) && seq === current.sequence) show('retry', error.message || t('marksFile.invalid'));
    }
  }

  open.onclick = () => picker.click();
  picker.onchange = async () => {
    const file = picker.files[0];
    picker.value = '';
    if (!file || document.querySelector('dialog[open]')) return;
    const current = draft = {sequence:0};
    for (const key of keys) $('marks-' + key).checked = key !== 'note';
    $('marks-note').disabled = false;
    $('marks-note-count').textContent = t('marksFile.notes', {n:'…'});
    replace.checked = false;
    replace.disabled = true;
    show('reading', t('settings.importPreviewLoading'));
    panel.showModal();
    try {
      if (file.size > 32 * 1024 * 1024 - 1024) { show('invalid', t('marksFile.large')); return; }
      const data = JSON.parse(await file.text());
      if (!active(current)) return;
      if (data?.kind !== 'proxy-workbench-annotations' || !Array.isArray(data.entries)) {
        show('invalid', t('marksFile.invalid'));
        return;
      }
      const n = data.entries.filter(row => typeof row?.note === 'string' && row.note).length;
      $('marks-note-count').textContent = t('marksFile.notes', {n:fmt(n)});
      $('marks-note').disabled = !n;
      current.document = data;
      await preview();
    } catch {
      if (active(current)) show('invalid', t('marksFile.invalid'));
    }
  };
  choices.onchange = preview;
  retry.onclick = preview;
  cancel.onclick = () => { if (draft?.phase !== 'saving') panel.close(); };
  panel.addEventListener('cancel', event => {
    if (draft?.phase === 'saving') event.preventDefault();
  });
  panel.addEventListener('close', () => {
    if (panel.open) return;
    draft = null;
    counts.innerHTML = '';
    open.focus({preventScroll:true});
  });
  apply.onclick = async () => {
    const current = draft;
    if (!current?.confirmed || current.phase !== 'ready' || !active(current)) return;
    show('saving', t('marksFile.importing'));
    try {
      const result = await api('/api/annotations/import', current.confirmed);
      if (active(current)) panel.close();
      message.textContent = t('marksFile.done', {n:fmt(result.counts.changed)});
      if (result.history) pushHistory(result.history);
      if (currentTab === 'results') loadResults();
      poll();
    } catch (error) {
      if (!active(current)) return;
      current.confirmed = null;
      show('retry', error.status === 409 ? t('marksFile.stale') : error.message || t('marksFile.invalid'));
    }
  };
}
setupMarkTransfer();

async function exportTransferFile(event) {
  const button = event.currentTarget;
  const views = button.dataset.action === 'export-views';
  button.disabled = true;
  try {
    // Let the server validate the document before creating the download.
    const data = views ? await api('/api/views/export', {}) : await api('/api/settings/export', getSettings());
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:'application/json'}));
    link.download = views ? 'proxy-workbench-saved-views.json' : 'proxy-workbench-settings.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
}
document.querySelectorAll('[data-action="export-settings"], [data-action="export-views"]').forEach(button => {
  button.onclick = exportTransferFile;
});

let savedSettingsForm = null;

function settingsFormSnapshot(submitted) {
  try {
    const form = {...(submitted || getSettings())};
    delete form.sources_edited;
    delete form.source_selection;
    delete form.settings_version;
    return form;
  } catch {
    return null;
  }
}

function sameSettingsFormValue(left, right) {
  if (Object.is(left, right)) return true;
  if (!left || !right || typeof left !== 'object' || typeof right !== 'object' ||
      Array.isArray(left) !== Array.isArray(right)) return false;
  const keys = Object.keys(left);
  return keys.length === Object.keys(right).length &&
    keys.every(key => Object.hasOwn(right, key) && sameSettingsFormValue(left[key], right[key]));
}

function settingsFormIsDirty() {
  const current = settingsFormSnapshot();
  return !current || (savedSettingsForm !== null && !sameSettingsFormValue(current, savedSettingsForm));
}

const SETTINGS_IMPORT_FIELDS = {
  targets: 'targets.title',
  sources: 'nav.sources',
  source_selection: 'settings.importFieldSourceSelection',
  use_sources: 'sources.use',
  proxies: 'settings.importFieldProxies',
  attempts: 'check.attempts',
  timeout: 'check.timeout',
  connect_timeout: 'check.connectTimeout',
  workers: 'check.workers',
  prefilter: 'check.prefilter',
  rate: 'check.rate',
  max_bytes: 'check.maxBytes',
  source_timeout: 'sources.timeout',
  min_success: 'check.threshold',
  top: 'results.top',
  sort: 'output.ranking',
  protocol: 'filter.protocol',
  request_profile: 'identity.profile',
  min_anonymity: 'anon.min',
  max_latency: 'filter.maxLatency',
  fail_fast: 'check.failFast',
  want: 'want.label',
  watch: 'watch.label',
  countries: 'geo.countries',
  collection: 'col.scope',
  exclude_hosting: 'provider.exclude',
  detect_protocols: 'own.detect',
  denylist: 'identity.denylist',
  'reputation.local_enabled': 'identity.applyDenylist',
  'reputation.dnsbl_enabled': 'identity.dnsbl',
  'reputation.dnsbl_zones': 'identity.zones',
  'reputation.timeout': 'identity.dnsblTimeout',
  'reputation.strict': 'identity.strict',
  'anonymity.judge_url': 'anon.judge',
  'speedtest.url': 'speed.url',
  'speedtest.max_bytes': 'settings.importFieldSpeedBytes',
  'speedtest.timeout_s': 'speed.timeCap',
};

function settingsImportField(field) {
  const target = /^targets\.([1-9]\d*)\.(name|url|method|statuses|contains|sha256|headers)$/.exec(field);
  if (target) {
    return t('settings.importFieldTargetProperty', {
      index: Number(target[1]).toLocaleString(lang), field: t('target.' + target[2])
    });
  }
  return t(Object.hasOwn(SETTINGS_IMPORT_FIELDS, field) ? SETTINGS_IMPORT_FIELDS[field] : 'settings.importPreviewField');
}

function settingsImportValue(field, kind, value) {
  const redacted = () => t('settings.importPreviewRedacted');
  if (field === 'speedtest.timeout_s' && value === null) return t('settings.importPreviewUnset');
  if (kind === 'count') {
    return Number.isInteger(value) ? t('settings.importPreviewCount', {count: value.toLocaleString(lang)}) : redacted();
  }
  if (kind === 'presence') return t(value === true ? 'settings.importPreviewSet' : 'settings.importPreviewUnset');
  if (kind !== 'value') return redacted();
  if (typeof value === 'boolean') return t(value ? 'settings.importPreviewOn' : 'settings.importPreviewOff');
  if (typeof value === 'number') {
    const options = {maximumFractionDigits: 12};
    if (field === 'min_success') options.style = 'percent';
    const label = value.toLocaleString(lang, options);
    if (['timeout', 'connect_timeout', 'speedtest.timeout_s'].includes(field)) return `${label} ${t('unit.sec')}`;
    if (field === 'watch') return `${label} ${t('unit.min')}`;
    return label;
  }
  if (typeof value !== 'string') return redacted();
  if (field === 'protocol') {
    if (value === 'all') return t('filter.allProtocols');
    if (['http', 'https', 'socks4', 'socks5'].includes(value)) return value.toUpperCase();
  }
  if (field === 'min_anonymity') {
    const keys = {any: 'anon.any', anonymous: 'anon.minAnonymous', elite: 'anon.minElite'};
    if (Object.hasOwn(keys, value)) return t(keys[value]);
  }
  if (field === 'request_profile' || field === 'sort') {
    const key = (field === 'request_profile' ? 'profile.' : 'sort.') + value;
    if (Object.hasOwn(messages.en, key)) return t(key);
  }
  if (field === 'countries' && /^(?:[A-Z]{2}(?:,[A-Z]{2})*)?$/.test(value)) {
    return value ? value.split(',').join(', ') : t('settings.importPreviewUnset');
  }
  if (field === 'collection' && /^(?:[A-Za-z0-9][A-Za-z0-9._:-]{0,127})?$/.test(value)) {
    return value || t('settings.importPreviewUnset');
  }
  if (/^targets\.\d+\.method$/.test(field) && ['GET', 'HEAD'].includes(value)) return value;
  return redacted();
}

function settingsImportRows(changes) {
  return changes.map(({field, kind, before, after}) => {
    const label = `<th scope="row">${esc(settingsImportField(field))}</th>`;
    if (kind === 'redacted') {
      return `<tr>${label}<td colspan="2">${esc(t('settings.importPreviewRedacted'))}</td></tr>`;
    }
    const oldValue = settingsImportValue(field, kind, before);
    const newValue = settingsImportValue(field, kind, after);
    const changed = oldValue === newValue ? ` · ${t('settings.importPreviewRedacted')}` : '';
    return `<tr>${label}<td>${esc(oldValue)}</td><td>${esc(newValue + changed)}</td></tr>`;
  }).join('');
}

function viewsImportRows(entries) {
  return entries.map(({name, final_name, action}) => {
    const actionLabel = t(action === 'skip' ? 'views.importPreviewSkip' : 'views.importPreviewAdd');
    return `<tr><th scope="row"><bdi>${esc(name)}</bdi></th><td><bdi>${esc(final_name)}</bdi></td>` +
      `<td>${esc(actionLabel)}</td></tr>`;
  }).join('');
}

function setupSettingsImport() {
  const opener = $('open-settings-import');
  const input = $('import-settings');
  const dialog = $('settings-import-dialog');
  if (!opener || !input || !dialog) return;
  const title = $('settings-import-title');
  const status = $('settings-import-status');
  const table = $('settings-import-diff');
  const rows = $('settings-import-changes');
  const warning = $('settings-import-warning');
  const cancel = $('settings-import-cancel');
  const retry = $('settings-import-retry');
  const apply = $('settings-import-apply');
  const labels = [title, apply, ...table.querySelectorAll('thead th')];
  let draft = null;
  const isCurrent = current => dialog.open && draft === current;

  function setImportLabels(views) {
    const keys = views ? ['views.importPreviewTitle', 'views.importPreviewApply', 'views.importPreviewIncoming',
      'views.importPreviewFinal', 'views.importPreviewAction'] : ['settings.importPreviewTitle',
      'settings.importPreviewApply', 'settings.importPreviewField', 'settings.importPreviewCurrent',
      'settings.importPreviewIncoming'];
    labels.forEach((node, index) => {
      node.dataset.i18n = keys[index];
      node.textContent = t(keys[index]);
    });
  }

  function showState(current, phase, message = '') {
    current.phase = phase;
    const entries = (current.views ? current.preview?.entries : current.preview?.changes) || [];
    table.hidden = !entries.length;
    rows.innerHTML = current.views ? viewsImportRows(entries) : settingsImportRows(entries);
    status.textContent = message;
    warning.hidden = !current.preview || !current.dirty;
    cancel.disabled = phase === 'saving';
    apply.hidden = !['ready', 'saving'].includes(phase);
    apply.disabled = phase !== 'ready';
    retry.hidden = phase !== 'retry';
    if (phase === 'retry') retry.focus();
    else if (phase === 'saving') status.focus();
  }

  async function preview(current) {
    if (!isCurrent(current) || ['checking', 'saving'].includes(current.phase)) return;
    current.preview = null;
    showState(current, 'checking', t('settings.importPreviewLoading'));
    if (!current.payload) {
      try {
        const parsed = JSON.parse(await current.file.text());
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error();
        if (!isCurrent(current)) return;
        if (parsed.kind === 'proxy-workbench-annotations') {
          showState(current, 'invalid', t('marksFile.wrongPicker'));
          return;
        }
        current.views = parsed.kind === 'proxy-workbench-saved-views';
        current.path = current.views ? '/api/views' : '/api/settings';
        current.payload = current.views ? {document: parsed} : {settings: parsed};
        current.file = null;
        setImportLabels(current.views);
      } catch {
        if (isCurrent(current)) showState(current, 'invalid', t('settings.importFileInvalid'));
        return;
      }
    }
    if (!current.views && settingsWritesInFlight) {
      showState(current, 'retry', t('settings.importPreviewBusy'));
      return;
    }
    try {
      const report = await api(current.path + '/import-preview', current.payload);
      if (!isCurrent(current)) return;
      current.dirty = !current.views && settingsFormIsDirty();
      const changed = (current.views ? report.added : report.changes).length > 0;
      current.preview = report;
      showState(current, changed || current.dirty ? 'ready' : 'unchanged',
        changed ? '' : t(current.views ? 'views.importPreviewUnchanged' : 'settings.importPreviewUnchanged'));
    } catch (error) {
      current.preview = null;
      if (isCurrent(current)) showState(current, 'retry', error.message);
    }
  }

  opener.onclick = () => input.click();
  document.querySelectorAll('[data-action="import-settings"]').forEach(field => {
    field.onchange = event => {
      const file = event.target.files[0];
      event.target.value = '';
      if (!file || document.querySelector('dialog[open]')) return;
      draft = {file};
      title.dataset.i18n = 'settings.importFileTitle';
      title.textContent = t(title.dataset.i18n);
      dialog.showModal();
      return preview(draft);
    };
  });
  cancel.onclick = () => dialog.close();
  dialog.addEventListener('cancel', event => {
    if (draft?.phase === 'saving') event.preventDefault();
  });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    draft = null;
    opener.focus({preventScroll: true});
  });
  retry.onclick = () => draft && preview(draft);
  apply.onclick = async () => {
    const current = draft;
    if (!isCurrent(current) || current?.phase !== 'ready') return;
    if (!current.views && settingsWritesInFlight) {
      current.preview = null;
      showState(current, 'retry', t('settings.importPreviewBusy'));
      return;
    }
    if (!current.views && settingsFormIsDirty() && !current.dirty) {
      current.dirty = true;
      showState(current, 'ready', status.textContent);
      return;
    }
    showState(current, 'saving', t(current.views ? 'views.importPreviewSaving' : 'settings.importPreviewSaving'));
    try {
      const {preview_token, changes} = current.preview;
      const value = await api(current.path + '/import', {...current.payload, preview_token});
      if (current.views) {
        if (isCurrent(current)) dialog.close();
        toast(t('views.imported'));
        const {views} = await api('/api/views');
        renderSavedViews(views);
        return;
      }
      fill(value);
      if (isCurrent(current)) dialog.close();
      toast(t(changes.length ? 'toast.settingsImported' : 'settings.importPreviewUnchanged'));
      if (changes.some(({field}) => ['sources', 'source_selection', 'use_sources'].includes(field))) reloadCatalog();
    } catch (error) {
      current.preview = null;
      if (isCurrent(current)) showState(current, 'retry', error.message);
      else toast(error.message, true);
    }
  };
}
setupSettingsImport();
async function copyGatewayAddress(button) {
  if (!state.gateway || !state.gateway.address) {
    toast(t('gateway.offline'), true);
    return;
  }
  const addr = state.gateway.copy_address || state.gateway.address;
  try {
    await navigator.clipboard.writeText(addr);
    markCopied(button, '<span class="btn-icon">✓</span> <span class="btn-text">' + esc(t('results.copied')) + '</span>');
    toast(t('toast.gatewayCopied'));
  } catch {
    toast(t('toast.copyFailed'), true);
  }
}
if ($('copy-gateway')) $('copy-gateway').onclick = event => copyGatewayAddress(event.currentTarget);
if ($('copy-gateway-hero')) $('copy-gateway-hero').onclick = event => copyGatewayAddress(event.currentTarget);
if ($('copy-api')) {
  $('copy-api').onclick = async () => {
    const apiText = $('api-example') ? $('api-example').textContent : '';
    try {
      await navigator.clipboard.writeText(apiText);
      markCopied($('copy-api'), '<span class="btn-icon">✓</span> <span class="btn-text">' + esc(t('results.copied') || 'Скопировано!') + '</span>');
      toast(t('toast.apiCopied'));
    } catch {
      toast(t('toast.copyFailed'), true);
    }
  };
}

setupResultPages();
function bindCodeEditor(textareaId, gutterId, counterId) {
  const textarea = $(textareaId);
  const gutter = $(gutterId);
  const counter = $(counterId);
  if (!textarea || !gutter) return () => {};

  // Pasting a 20 MB list would rebuild thousands of gutter nodes per keystroke;
  // debounce the heavy rebuild and update the cheap counter immediately.
  let gutterTimer = null;
  let renderedLines = -1;
  function update() {
    const text = textarea.value || '';
    const lines = text.length ? text.split('\n').length : 0;
    if (counter) counter.textContent = `${fmt(lines)} ${t('sources.lines')}`;
    clearTimeout(gutterTimer);
    gutterTimer = setTimeout(() => {
      const count = Math.max(1, lines);
      if (count !== renderedLines) {
        renderedLines = count;
        gutter.innerHTML = Array.from({length: count}, (_, i) => i + 1).join('<br>');
      }
    }, 120);
  }

  textarea.addEventListener('input', update);
  textarea.addEventListener('scroll', () => {
    gutter.scrollTop = textarea.scrollTop;
  });
  gutter.addEventListener('wheel', e => {
    textarea.scrollTop += e.deltaY;
  }, { passive: true });

  return update;
}

const updateSourcesLines = bindCodeEditor('sources', 'sources-gutter', 'sources-line-count');
const updateProxiesLines = bindCodeEditor('proxies', 'proxies-gutter', 'proxies-line-count');

function updateCodeEditors() {
  if (updateSourcesLines) updateSourcesLines();
  if (updateProxiesLines) updateProxiesLines();
}

if ($('sources')) $('sources').oninput = () => { updateSourceCount(); updateCodeEditors(); };
if ($('use_sources')) $('use_sources').onchange = () => { updateSourceCount(); updateCodeEditors(); };
if ($('proxies')) $('proxies').oninput = updateCodeEditors;
if ($('request-profile')) $('request-profile').onchange = updateIdentity;
if ($('dnsbl-enabled')) $('dnsbl-enabled').onchange = updateIdentity;

async function sourceAction(path, button, message) {
  if (button) {
    if (!button.dataset.busyLabel) button.dataset.busyLabel = button.textContent;
    button.textContent = t('common.busy');
    button.disabled = true;
  }
  try {
    const value = await api(path, getSettings());
    settings = value.settings;
    if ($('sources')) $('sources').value = (settings.sources || []).join('\n');
    updateSourceCount();
    updateCodeEditors();
    toast(message(value));
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) {
      button.disabled = false;
      button.textContent = button.dataset.busyLabel;
      delete button.dataset.busyLabel;
    }
  }
}

if ($('prune-sources')) $('prune-sources').onclick = () => sourceAction('/api/sources/prune', $('prune-sources'), value => value.removed.length ? t('toast.pruned', {count:fmt(value.removed.length)}) : t('toast.prunedNone'));
if ($('update-sources')) $('update-sources').onclick = () => sourceAction('/api/sources/update', $('update-sources'), value => value.added.length ? t('toast.sourcesAdded', {count:fmt(value.added.length)}) : t('toast.sourcesCurrent'));
if ($('reset-sources')) {
  $('reset-sources').onclick = async () => {
    try {
      const value = await api('/api/defaults');
      if ($('sources')) $('sources').value = (value.sources || []).join('\n');
      updateSourceCount();
      updateCodeEditors();
      toast(t('toast.sourcesReset'));
    } catch (error) {
      toast(error.message, true);
    }
  };
}

if ($('import-file')) {
  $('import-file').onchange = async event => {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    if (file.size > 20_000_000) { toast(t('error.fileTooLarge'), true); return; }
    const text = await file.text();
    if ($('proxies')) $('proxies').value = text;
    updateCodeEditors();
    const lineCount = text.split('\n').filter(l => l.trim()).length;
    toast(t('toast.listLoaded') + ` (${fmt(lineCount)})`);
    const dropZone = document.querySelector('.file-drop');
    if (dropZone) {
      dropZone.classList.add('file-loaded');
      setTimeout(() => dropZone.classList.remove('file-loaded'), 1200);
    }
    event.target.value = '';
  };
}

// Global safeguards: prevent browser from navigating/opening file when dragged anywhere on window
window.addEventListener('dragover', e => { e.preventDefault(); }, false);
window.addEventListener('drop', e => { e.preventDefault(); }, false);

const dropZone = document.querySelector('.file-drop');
if (dropZone) {
  let dragCounter = 0;
  dropZone.addEventListener('dragenter', e => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter++;
    dropZone.classList.add('drag-over');
  });
  dropZone.addEventListener('dragover', e => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
    dropZone.classList.add('drag-over');
  });
  dropZone.addEventListener('dragleave', e => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter--;
    if (dragCounter <= 0) {
      dragCounter = 0;
      dropZone.classList.remove('drag-over');
    }
  });
  dropZone.addEventListener('drop', async e => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter = 0;
    dropZone.classList.remove('drag-over');
    const file = e.dataTransfer && e.dataTransfer.files[0];
    if (!file) return;
    if (file.size > 20_000_000) { toast(t('error.fileTooLarge'), true); return; }
    const text = await file.text();
    $('proxies').value = text;
    updateCodeEditors();
    const lineCount = text.split('\n').filter(l => l.trim()).length;
    toast(t('toast.listLoaded') + ` (${fmt(lineCount)})`);
    dropZone.classList.add('file-loaded');
    setTimeout(() => dropZone.classList.remove('file-loaded'), 1200);
  });
}

// Defect 21 / R15.  Three separate problems, three separate rules:
//  1. showSaveFilePicker() only works while a user activation is still live,
//     so it must be the first thing the click handler does, before any await.
//  2. pipeTo() closes the destination by default; adding writable.close()
//     afterwards closes the same stream twice and Chromium reports a failure
//     for a download that actually succeeded.
//  3. Cancelling the picker is a normal user decision, not an error, and a
//     browser without the picker still needs a working fallback.
function isPickerCancel(error) {
  return Boolean(error) && (error.name === 'AbortError' || error.name === 'NotAllowedError');
}

function writableOf(handle) {
  // Only a real WritableStream can be the destination of pipeTo(); anything
  // else is handed to the blob fallback instead of half-writing a file.
  if (handle && typeof handle.createWritable === 'function' && typeof WritableStream !== 'undefined') {
    return handle.createWritable();
  }
  return null;
}

async function saveAsFallback(blob, name) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  anchor.rel = 'noopener';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

async function downloadFile(name, node) {
  // The activation is consumed here, synchronously, before the first await.
  let picker = null;
  if (window.showSaveFilePicker) {
    try {
      picker = window.showSaveFilePicker({suggestedName: name});
    } catch (error) {
      if (isPickerCancel(error)) return;
      picker = null;
    }
  }
  const previous = node ? node.textContent : null;
  if (node) {
    node.disabled = true;
    node.dataset.downloadBusy = '1';
  }
  try {
    const response = await guiFetch('/api/download/' + name);
    if (!response.ok) {
      let detail = '';
      try { const err = await response.json(); if (err && err.error) detail = serverText(err.error); } catch {}
      throw new Error(detail || t('error.fileNotReady'));
    }
    if (picker) {
      let handle;
      try {
        handle = await picker;
      } catch (error) {
        if (isPickerCancel(error)) return;   // the user chose a different path
        picker = null;
      }
      if (handle) {
        const writable = await writableOf(handle);
        if (writable) {
          try {
            await response.body.pipeTo(writable, {preventClose: true});
          } catch (error) {
            // A failed transfer must not leave a half-written file behind, and
            // abort() is the only close here: the stream still has exactly one.
            if (typeof writable.abort === 'function') {
              try { await writable.abort(error); } catch { /* already gone */ }
            }
            throw error;
          }
          await writable.close();             // exactly one close, ours
          return;
        }
      }
    }
    await saveAsFallback(await response.blob(), name);
  } catch (error) {
    if (isPickerCancel(error)) return;
    toast(error.message, true);
  } finally {
    if (node) {
      node.disabled = Boolean(node.dataset.download) && (!(state.downloads || []).includes(name) ||
        (state.running && state.progress?.phase === 'exporting'));
      delete node.dataset.downloadBusy;
      if (previous !== null) node.textContent = previous;
    }
  }
}
document.querySelectorAll('[data-download]').forEach(node => node.onclick = () => downloadFile(node.dataset.download, node));

// ---------------------------------------------------------------------------
// Result list: views, scopes, bulk actions, tags, saved views, matrix
// ---------------------------------------------------------------------------
const COLUMN_LABELS = {
  check: 'col.check', num: 'col.num', proxy: 'col.proxy', score: 'col.quality', latency: 'col.latency',
  jitter: 'col.jitter', speed: 'col.mbps', success: 'col.success', uptime: 'col.uptime',
  cleanliness: 'col.cleanliness', anonymity: 'col.anonymity', country: 'col.country',
  provider: 'col.provider', network_type: 'workspace.comparison.endpointType', age: 'col.age', actions: 'col.actions'
};
const COLUMNS_KEY = 'proxy-workbench-columns';
const resultState = {view: 'fresh', scope: 'page', digest: '', columns: null, views: [], selectionScope: ''};

function savedCountryRules(basis, unknown) {
  const rules = {};
  if (['exit','either'].includes(basis)) rules.country_basis = basis;
  if (['include_unverified','require_measurement'].includes(unknown)) rules.country_unknown = unknown;
  return rules;
}

function setCountryRules(basis, unknown) {
  const rules = resultState.countryRules = savedCountryRules(basis, unknown);
  const source = $('result-country-basis'), missing = $('result-country-unknown');
  if (source) source.value = rules.country_basis || 'endpoint';
  if (missing) missing.value = rules.country_unknown || 'exclude';
  if ($('country-rule-defaults')) $('country-rule-defaults').disabled = !Object.keys(rules).length;
}

function setupCountryRules() {
  const source = $('result-country-basis'), missing = $('result-country-unknown');
  if (!source || !missing) return;
  const apply = (basis, unknown) => {
    setCountryRules(basis, unknown);
    clearTimeout(searchTimer);
    offset = 0;
    return loadResults();
  };
  source.onchange = missing.onchange = () => apply(source.value, missing.value);
  $('country-rule-defaults').onclick = () => apply('endpoint', 'exclude');
  setCountryRules('endpoint', 'exclude');
}

function countryMatchLabel(row) {
  const key = row.country_match;
  if (!['endpoint','exit','both','unverified','needs_measurement'].includes(key)) return '';
  const uncertain = key === 'unverified' || key === 'needs_measurement';
  return `<span class="country-match${uncertain ? ' unverified' : ''}">${esc(t('countryRule.match.' + key))}</span>`;
}

function personalResultFilters() {
  const personal = {};
  const mark = $('result-mark')?.value || '';
  const tag = $('result-tag')?.value.trim() || '';
  const note = $('result-note-search')?.value.trim() || '';
  if (mark) personal.mark = mark;
  if (tag) personal.tag = tag;
  if (note) personal.note_q = note;
  return personal;
}

function resultQuery() {
  return {
    ...resultState.countryRules,
    ...personalResultFilters(),
    ...($('result-stable-only')?.value ? {stable_only:'1'} : {}),
    ...($('result-network-type')?.value ? {network_type:$('result-network-type').value} : {}),
    sort: $('result-sort') ? $('result-sort').value : 'recommended',
    min_success: $('result-min') ? $('result-min').value : '1',
    min_anonymity: $('result-anon') ? $('result-anon').value : 'any',
    quick: activeQuickFilter(),
    protocol: $('result-protocol') ? $('result-protocol').value : 'all',
    max_latency: Number($('result-max-latency') ? $('result-max-latency').value : 0) || 0,
    country: $('result-country') ? $('result-country').value.trim() : '',
    hosting: resultHostingFilter(),
    // F02: the table can be about one collection; an empty value is every
    // collection the active profile measured.
    collection: $('result-collection') ? $('result-collection').value : '',
    q: $('result-search') ? $('result-search').value.trim() : '',
    view: resultState.view,
    offset
  };
}

function rememberColumns(list) {
  resultState.columns = list;
  try { localStorage.setItem(COLUMNS_KEY, JSON.stringify(list)); } catch {}
}

function loadColumns() {
  let stored = null;
  try { stored = JSON.parse(localStorage.getItem(COLUMNS_KEY) || 'null'); } catch {}
  resultState.columns = Array.isArray(stored) && stored.length ? stored : null;
  if (!resultState.columns) {
    const server = (state && state.all_columns) ? state.all_columns : [];
    resultState.columns = server.length ? compactColumns(server) : null;
  }
}

// The compact set is the default of the user's table: quality, latency,
// success, cleanliness and country, everything else is one click away.
function compactColumns(allColumns) {
  const compact = ['check', 'num', 'proxy', 'score', 'latency', 'success', 'cleanliness', 'country', 'actions'];
  return allColumns.filter(name => compact.includes(name));
}

function applyColumns(list) {
  const all = (state && state.all_columns && state.all_columns.length) ? state.all_columns : Object.keys(COLUMN_LABELS);
  const active = new Set((list && list.length) ? list : compactColumns(all));
  all.forEach(name => {
    const key = 'col-' + name;
    document.querySelectorAll(`#result-table [data-col="${key}"]`).forEach(node => {
      node.classList.toggle('col-off', !active.has(name));
    });
  });
  document.querySelectorAll('#columns-menu [data-column]').forEach(node => {
    node.checked = active.has(node.dataset.column);
  });
  rememberColumns(Array.from(active));
}

function renderColumnsMenu() {
  const menu = $('columns-menu');
  if (!menu) return;
  const all = (state && state.all_columns && state.all_columns.length) ? state.all_columns : Object.keys(COLUMN_LABELS);
  const active = resultState.columns || compactColumns(all);
  menu.innerHTML = all.map(name => `<label class="column-option">
    <input type="checkbox" data-column="${esc(name)}" ${active.includes(name) ? 'checked' : ''}>
    <span data-i18n="${esc(COLUMN_LABELS[name])}">${esc(t(COLUMN_LABELS[name]))}</span>
  </label>`).join('');
  menu.querySelectorAll('input[data-column]').forEach(box => {
    box.onchange = () => {
      const chosen = Array.from(menu.querySelectorAll('input[data-column]:checked')).map(node => node.dataset.column);
      applyColumns(chosen);
      toast(t('results.columnsSaved'));
    };
  });
}

function renderViewTabs(data) {
  const counts = (data && data.counts) || {};
  document.querySelectorAll('#results-view-tabs [data-view]').forEach(button => {
    const view = button.dataset.view;
    const badge = button.querySelector('.view-count');
    if (badge) badge.textContent = fmt(counts[view] !== undefined ? counts[view] : 0);
    button.classList.toggle('active', view === resultState.view);
    button.setAttribute('aria-pressed', view === resultState.view ? 'true' : 'false');
  });
  const hint = $('results-view-hint');
  if (hint) {
    // Defect 3: an expired member and a set that simply matched nothing are
    // different reasons, and the page says which one it is instead of showing
    // an empty table with no explanation.
    const broken = Boolean(data && data.snapshot_state === 'broken');
    const detailId = data ? String(data.state_detail || '') : '';
    // Prefer the UI-language label for a known state_detail id; fall back to
    // the server-provided label (single language) for engine-new reasons.
    const reason = detailId && messages.en['results.detail.' + detailId]
      ? t('results.detail.' + detailId)
      : (data ? (data.state_detail_label || '') : '');
    const explained = !broken && reason && String(data.state_detail) !== 'ok';
    hint.textContent = broken ? t('results.snapshotBroken')
      : (explained ? t('results.snapshotReason', {reason}) : t('results.selectionScopeHint'));
    hint.classList.toggle('warn', broken || explained);
  }
}

function renderFreshnessBadge(row) {
  const fresh = String(row.freshness || 'fresh');
  const rule = {
    E_SCOPE_PROTOCOL:'recovery.protocol', E_SCOPE_HOSTING:'recovery.hosting', E_SCOPE_COUNTRY:'col.country',
    E_STATE_ANONYMITY:'col.anonymity', E_STATE_LATENCY:'col.latency',
    E_STATE_MIN_SUCCESS:'col.success'
  };
  const label = fresh === 'rejected'
    ? t('col.rejected') + ' · ' + t(rule[row.admission_reason] || 'recovery.other')
    : t('view.' + fresh);
  return `<span class="freshness-badge freshness-${esc(fresh)}" title="${esc(t('code.title') + ': ' + (row.admission_reason || 'OK'))}">${esc(label)}</span>`;
}

function renderRowMarks(row) {
  const bits = [];
  if (row.favorite) bits.push('<span class="row-mark mark-favorite" title="★">★</span>');
  const tags = Array.isArray(row.tags) ? row.tags : [];
  for (const tag of tags) {
    bits.push(`<button type="button" class="button text chip row-mark mark-tags" data-result-tag="${esc(tag)}"
      aria-label="${esc(t('personal.byTag', {tag}))}">${esc(tag)}</button>`);
  }
  if (row.note) bits.push(`<button type="button" class="button text chip row-mark mark-note" data-edit-marks
    aria-label="${esc(t('edit.open', {proxy:row.proxy}))}" title="${esc(String(row.note))}">✎</button>`);
  return bits.join('');
}

let markReviewRequest = 0;

async function reviewBulkMarks(body) {
  const panel = $('mark-batch');
  if (panel.open) return;
  const mode = $('mark-batch-mode'), status = $('mark-batch-status'), summary = $('mark-batch-counts');
  const confirm = $('mark-batch-confirmation'), allow = $('mark-batch-authorize');
  const apply = $('mark-batch-apply'), retry = $('mark-batch-retry'), refresh = $('mark-batch-refresh');
  const close = $('mark-batch-close'), cancel = $('mark-batch-cancel');
  const note = body.op === 'note', tag = ['tag','untag'].includes(body.op);
  const input = note ? $('bulk-note-input') : tag ? $('bulk-tag-input') : null;
  const original = input?.value;
  const scope = body.scope === 'all_matching' ? 'scope.allMatching' : 'scope.' + body.scope;
  const action = note && !body.note ? 'batchMarks.clear' : 'results.' + body.op;
  let plan = null, saving = false;
  const active = request => request === markReviewRequest && panel.open;
  const sameScope = () => resultState.digest === body.scope_digest && resultState.scope === body.scope &&
    (body.scope !== 'page' || offset === body.query.offset) &&
    (body.scope !== 'selected' || (selectedProxies.size === body.proxies.length &&
      body.proxies.every(proxy => selectedProxies.has(proxy))));

  function reset() {
    plan = null;
    allow.checked = false;
    apply.textContent = t('batchMarks.apply');
    apply.disabled = confirm.hidden = retry.hidden = refresh.hidden = true;
    summary.innerHTML = '';
    $('mark-batch-impact').textContent = '';
  }
  function failed(error) {
    reset();
    const stale = error.status === 409;
    const same = sameScope();
    retry.hidden = !same;
    refresh.hidden = !stale && error.status === 400;
    status.textContent = t(stale ? 'batchMarks.conflict' : error.status === 400 ? 'batchMarks.invalid' : 'batchMarks.failed');
  }

  async function preview() {
    if (saving || !panel.open) return;
    const request = ++markReviewRequest;
    reset();
    if (!sameScope()) { failed({status:409}); return; }
    status.textContent = t('activity.loading');
    const proposed = note ? {...body,note_mode:body.note ? mode.value : 'replace'} : body;
    try {
      const result = await api('/api/results/marks-preview',proposed);
      if (!active(request)) return;
      if (!sameScope()) { failed({status:409}); return; }
      const c = result.counts;
      if (!result.preview_token || !Number.isSafeInteger(c.changed) || c.changed < 0 ||
          c.changed + c.unchanged !== c.addresses || c.addresses > c.rows) throw new Error();
      const names = ['rows','addresses','changed','unchanged'];
      if (note) names.push('created_notes','overwritten_notes','cleared_notes','protected_notes');
      summary.innerHTML = names.filter(key => !key.endsWith('_notes') || c[key] > 0).map(key =>
        `<div class="maint-row"><span>${esc(t('batchMarks.' + key))}</span><strong>${fmt(c[key])}</strong></div>`).join('');
      status.textContent = t(c.changed ? 'batchMarks.ready' : 'batchMarks.noop');
      if (!c.changed) return;
      if (note && (c.overwritten_notes || c.cleared_notes)) {
        confirm.hidden = false;
        $('mark-batch-impact').textContent = t(c.cleared_notes ? 'batchMarks.confirmClear' : 'batchMarks.confirmReplace',
          {count:fmt(c.cleared_notes || c.overwritten_notes)});
      }
      plan = {...proposed,preview_token:result.preview_token};
      apply.textContent = t('batchMarks.applyCount',{count:fmt(c.changed)});
      apply.disabled = !confirm.hidden;
    } catch (error) {
      if (active(request)) failed(error);
    }
  }

  async function submit() {
    if (!plan || saving || !panel.open || apply.disabled || (!confirm.hidden && !allow.checked)) return;
    if (!sameScope()) { failed({status:409}); return; }
    const request = ++markReviewRequest;
    const confirmed = plan;
    plan = null;
    saving = close.disabled = cancel.disabled = apply.disabled = mode.disabled = allow.disabled = true;
    status.textContent = t('batchMarks.saving');
    try {
      const result = await api('/api/results/marks-apply',confirmed);
      if (result.history) pushHistory(result.history);
      if (input && input.value === original) input.value = '';
      if (active(request)) panel.close();
      toast(t('batchMarks.done',{count:fmt(result.counts.changed)}));
      loadResults();
    } catch (error) {
      if (active(request)) failed(error);
    } finally {
      saving = close.disabled = cancel.disabled = mode.disabled = allow.disabled = false;
    }
  }

  $('mark-batch-scope').textContent = t(action) + ' · ' + t(scope);
  $('mark-batch-content').hidden = !(tag || (note && body.note));
  $('mark-batch-caption').textContent = t(note ? 'batchMarks.newNote' : 'results.tagInput');
  $('mark-batch-value').textContent = body.note || body.tag || '';
  $('mark-batch-options').hidden = !note || !body.note;
  mode.value = 'empty';
  mode.onchange = retry.onclick = preview;
  allow.onchange = () => { apply.disabled = saving || !plan || (!confirm.hidden && !allow.checked); };
  apply.onclick = submit;
  close.onclick = cancel.onclick = () => { if (!saving) panel.close(); };
  refresh.onclick = () => { if (!saving) { panel.close(); return loadResults(); } };
  panel.oncancel = event => { if (saving) event.preventDefault(); };
  panel.onclose = () => {
    if (panel.open) return;
    ++markReviewRequest;
    reset();
    mode.onchange = allow.onchange = apply.onclick = retry.onclick = null;
    refresh.onclick = close.onclick = cancel.onclick = panel.oncancel = panel.onclose = null;
    $('mark-batch-value').textContent = status.textContent = '';
  };
  panel.showModal();
  panel.scrollTop = 0;
  cancel.focus();
  return preview();
}

async function recheckResults(scope, query, button) {
  const page = resultData;
  if (state.running || rowCheckRunning) { toast(t('common.busy'), true); return; }
  if (!page || resultState.loading || !page.scope_digest || page.scope_digest !== resultState.digest) {
    toast(t('toast.scopeChanged'), true);
    return;
  }
  const selected = scope === 'selected';
  const all = scope === 'all_matching';
  const count = selected ? selectedProxies.size : all ? page.total : page.rows.length;
  const label = t('results.bulkRecheck');
  const limits = '≤ ' + fmt(resultPageSize) + ' ' + t('pool.unit.endpoint') + ' · ≤ 45 ' + t('unit.sec');
  if (count > resultPageSize) { toast(label + ' · ' + limits, true); return; }
  const rows = selected ? Array.from(selectedProxies, selectedMeasurement) : page.rows;
  if (!count || count !== rows.length || (selected && resultState.selectionScope !== page.scope_digest)
      || rows.some(row => !row?.detail_token || !row.proxy || row.proxy.includes('@'))
      || new Set(rows.map(row => row.proxy)).size !== count) {
    toast(t('picked.changed'), true);
    return;
  }
  const where = t(all ? 'scope.allMatching' : 'scope.' + scope);
  if (!confirm(label + ' · ' + where + ' · ' + fmt(count) + '\n' + limits)) return;
  const body = {op:'recheck', scope, query, scope_digest:page.scope_digest,
    proxies:rows.map(row => row.proxy), detail_tokens:rows.map(row => row.detail_token)};
  rowCheckRunning = true;
  if (button) button.disabled = true;
  try {
    // The scan's 45-second deadline leaves time to settle the job and reply.
    const result = await api('/api/results/bulk', body, {timeoutMs:90000});
    const completed = fmt(result.checked) + ' / ' + fmt(result.count);
    const suffix = result.stored ? '' : ' · ' + t('cat.partial');
    toast(t('results.bulkDone', {op:label, count:completed}) + suffix, !result.stored);
    if (result.history) pushHistory(result.history);
    loadResults();
  } catch (error) {
    toast(error.message || t('toast.scopeChanged'), true);
  } finally {
    rowCheckRunning = false;
    if (button) button.disabled = false;
  }
}

async function bulkAction(op, extra={}) {
  if (resultState.loading || !resultState.digest) return;
  const query = resultQuery();
  const scope = extra.scope || resultState.scope;
  if (op === 'recheck' && !extra.proxies) return recheckResults(scope, query, extra.button);
  const body = {op, scope, query};
  // The server's bulk export reads these at the top level (export flags).
  if (op === 'export' || op === 'recheck') {
    body.q = query.q || '';
    body.quick = query.quick || '';
    body.hosting = query.hosting || '';
  }
  if (Array.isArray(extra.proxies) && extra.proxies.length) body.proxies = extra.proxies;
  else if (scope === 'selected') body.proxies = Array.from(selectedProxies);
  // The digest makes a stale selection or a changed filter visible instead of
  // silently moving the action to another scope.
  if (resultState.digest) body.scope_digest = resultState.digest;
  if (op === 'tag' || op === 'untag') body.tag = (extra.tag !== undefined ? extra.tag : ($('bulk-tag-input') || {}).value || '').trim();
  if (op === 'note') body.note = (extra.note !== undefined ? extra.note : ($('bulk-note-input') || {}).value || '').trim();
  if (op === 'export' || op === 'recheck') {
    body.settings = await currentSettingsPayload();
    if (!body.settings) {
      // Sending settings: undefined would only produce a server-side validation
      // error far from the cause; fail here with a clear message instead.
      toast(t('error.app'), true);
      return;
    }
  }
  if (scope === 'selected' && !body.proxies?.length) {
    toast(t('results.scope') + ': ' + t('scope.selected'), true);
    return;
  }
  if (['tag','untag','note','favorite','unfavorite'].includes(op)) {
    if ((op === 'tag' || op === 'untag') && !body.tag) {
      $('bulk-tag-input')?.focus();
      toast(t('results.tagInput'),true);
      return;
    }
    return reviewBulkMarks(body);
  }
  const busyBtn = extra.button || null;
  if (busyBtn) busyBtn.disabled = true;
  try {
    const res = await api('/api/results/bulk', body);
    if (op === 'copy') {
      await navigator.clipboard.writeText(res.text || '');
      toast(t('toast.copied', {count: fmt(res.count || 0)}));
    } else {
      toast(t('results.bulkDone', {op: op, count: fmt(res.count || 0)}));
    }
    if (res.history) pushHistory(res.history);
    loadResults();
  } catch (error) {
    toast(error.message || t('toast.scopeChanged'), true);
  } finally {
    if (busyBtn) busyBtn.disabled = false;
  }
}

async function currentSettingsPayload() {
  try {
    return await api('/api/settings');
  } catch {
    return undefined;
  }
}

let historyBusy = false;
let recentActions = [];
const activity = {rows:[], page:0, reverse:false, seq:0, loading:false, review:null};
const activityFilters = ['activity-search','activity-category','activity-state','activity-period'];

function actionInfo(item) {
  const operation = String(item.summary || '').split(':', 1)[0];
  const options = {
    import:['activity.import','import'], edit:['activity.edit','edit'],
    favorite:['results.favorite','star'], unfavorite:['results.unfavorite','star'],
    note:['results.note','note'], tag:['results.tag','tag'], untag:['results.untag','tag'],
    exclude:['results.exclude','exclusion'], include:['results.include','exclusion'],
    denylist:['identity.denylist','exclusion'], recheck:['action.recheck','job'], export:['action.export','job']
  };
  const [label, category] = Object.hasOwn(options, operation) ? options[operation] : ['activity.other','other'];
  const count = Number.isSafeInteger(item.count) ? ' · ' + fmt(item.count) : '';
  const status = item.undone ? 'undone' : item.recoverable ? 'review' : 'record';
  const date = Number.isFinite(item.at) && item.at > 0 && item.at < 8640000000000
    ? new Date(item.at * 1000).toLocaleString(lang) : '—';
  return {title:t(label) + count, category, status, date};
}

function renderActionHistory(items) {
  const list = $('history-list');
  const last = $('history-undo-last');
  if (!list || !last) return;
  recentActions = (items || []).filter(item => item && item.id).slice(0, 10);
  const signature = JSON.stringify([lang, historyBusy, recentActions]);
  if (list._historySignature === signature) return;
  list._historySignature = signature;
  const latest = recentActions.find(item => item.recoverable && !item.undone);
  last.disabled = historyBusy || !latest;
  last.onclick = latest ? () => reviewUndo(latest) : null;
  const markup = recentActions.map(item => {
    const {title, status, date} = actionInfo(item);
    const text = item.undone ? t('results.undone', {summary:title}) : title;
    const undo = status === 'review' ? `<button type="button" class="button text chip history-undo"
      data-undo="${esc(item.id)}" ${historyBusy ? 'disabled' : ''}>${esc(t('activity.preview'))}</button>` : '';
    return `<div class="history-item" data-history-id="${esc(item.id)}" title="${esc(date)}"><span>${esc(text)}</span>${undo}</div>`;
  }).join('');
  list.innerHTML = markup;
  list.querySelectorAll('[data-undo]').forEach(button => {
    button.onclick = () => reviewUndo(recentActions.find(item => item.id === button.dataset.undo));
  });
}

function pushHistory(entry) {
  if (entry) renderActionHistory([entry, ...recentActions.filter(item => item.id !== entry.id)]);
}

function renderActivityPage() {
  const list = $('activity-entries');
  const words = $('activity-search').value.trim().toLocaleLowerCase().split(/\s+/);
  const category = $('activity-category').value, status = $('activity-state').value;
  const days = Number($('activity-period').value);
  const now = Date.now() / 1000;
  const rows = activity.rows.filter(row => {
    const info = row.info;
    if (category && info.category !== category || status && info.status !== status) return false;
    if (days && !(row.item.at <= now && row.item.at >= now - days * 86400)) return false;
    const haystack = [info.title, info.date, t('activity.' + info.status)].join(' ').toLocaleLowerCase();
    return words.every(word => haystack.includes(word));
  });
  if (activity.reverse) rows.reverse();
  const size = 8;
  activity.page = Math.min(Math.max(0, activity.page), Math.max(0, Math.ceil(rows.length / size) - 1));
  const start = activity.page * size;
  const page = rows.slice(start, start + size);
  $('activity-prev').disabled = start === 0;
  $('activity-next').disabled = start + size >= rows.length;
  $('activity-order').textContent = t(activity.reverse ? 'activity.oldest' : 'activity.newest');
  $('activity-count').textContent = activity.loading ? t('activity.loading')
    : activity.error ? t('activity.failed')
    : !rows.length ? t(activity.rows.length ? 'activity.filtered' : 'activity.empty')
    : t('activity.range', {start:fmt(start + 1), end:fmt(start + page.length),
        count:fmt(rows.length), total:fmt(activity.rows.length)});
  list.innerHTML = page.map(({info}, index) =>
    `<div class="maint-row"><div class="activity-description"><strong>${esc(info.title)}</strong>
      <time>${esc(info.date)}</time></div><span class="hint">${esc(t('activity.' + info.status))}</span>
      ${info.status === 'review' ? `<button type="button" class="button light chip" data-review="${index}">${esc(t('activity.preview'))}</button>` : ''}
    </div>`).join('');
  list.scrollTop = 0;
  list.querySelectorAll('[data-review]').forEach(button => {
    button.onclick = () => reviewUndo(page[Number(button.dataset.review)].item, true);
  });
}

async function loadActivityPage() {
  const seq = ++activity.seq;
  activity.review = null;
  activity.loading = true;
  activity.rows = [];
  $('activity-feedback').hidden = true;
  $('activity-preview').hidden = true;
  $('activity-browse').hidden = false;
  $('activity-refresh').disabled = true;
  $('activity-title').textContent = t('activity.title');
  renderActivityPage();
  try {
    const data = await api('/api/history?limit=50');
    if (seq !== activity.seq) return;
    activity.rows = data.entries.map(item => ({item, info:actionInfo(item)}));
    activity.error = false;
  } catch {
    if (seq === activity.seq) activity.error = true;
  } finally {
    if (seq === activity.seq) {
      activity.loading = false;
      $('activity-refresh').disabled = false;
      renderActivityPage();
    }
  }
}

function showUndoPhase(key, effects = null) {
  const ready = key === 'ready';
  $('activity-confirm').disabled = !ready;
  $('activity-confirm').hidden = !ready;
  $('activity-close').disabled = $('activity-back').disabled = historyBusy;
  $('activity-retry').hidden = !['conflict','changed','failed'].includes(key);
  $('activity-status').textContent = t('activity.' + key);
  $('activity-effects').innerHTML = !effects ? '' : [
    'addresses','favorites_added','favorites_removed','tags_added','tags_removed',
    'notes_restored','notes_cleared','exclusions_added','exclusions_removed','denylist_removed'
  ].filter(k => Number.isSafeInteger(effects[k]) && effects[k] > 0).map(k =>
    `<div class="maint-row"><span>${esc(t('activity.' + k))}</span><strong>${fmt(effects[k])}</strong></div>`
  ).join('');
}

async function reviewUndo(item, fromList = false) {
  if (!item || historyBusy || !item.recoverable || item.undone || activity.review?.busy) return;
  const dialog = $('activity-dialog');
  const current = activity.review = {item, fromList, busy:true, token:null};
  const seq = ++activity.seq;
  const info = actionInfo(item);
  $('activity-title').textContent = t('activity.previewTitle');
  $('activity-browse').hidden = true;
  $('activity-preview').hidden = false;
  $('activity-target').textContent = info.title + ' · ' + info.date;
  $('activity-back').textContent = t(fromList ? 'activity.back' : 'common.cancel');
  showUndoPhase('loading');
  if (!dialog.open) dialog.showModal();
  $('activity-back').focus();
  try {
    const response = await api('/api/history/undo-preview', {id:item.id});
    if (seq !== activity.seq || !dialog.open) return;
    if (response.id === item.id && response.allowed && response.reason === 'ready' && response.preview_token) {
      current.token = response.preview_token;
      showUndoPhase('ready', response.counts);
    } else {
      showUndoPhase(['conflict','legacy','unavailable','undone'].includes(response.reason) ? response.reason : 'failed');
    }
  } catch {
    if (seq === activity.seq) showUndoPhase('failed');
  } finally { current.busy = false; }
}

async function confirmHistoryUndo() {
  const current = activity.review;
  if (!current?.token || current.busy || historyBusy || !$('activity-dialog').open) return;
  const {item, token, fromList} = current;
  current.token = null;
  historyBusy = true;
  showUndoPhase('saving');
  renderActionHistory(recentActions);
  try {
    const result = await api('/api/history/undo', {id:item.id, preview_token:token});
    if (result.undone !== item.id) throw new Error();
    if (result.kind === 'denylist') await syncRowDenylist();
    recentActions = recentActions.map(entry => entry.id === item.id ? {...entry, undone:true} : entry);
    const message = t('results.undone', {summary:actionInfo(item).title});
    loadResults();
    if (fromList) {
      await loadActivityPage();
      $('activity-feedback').textContent = message;
      $('activity-feedback').hidden = false;
      $('activity-search').focus();
    } else {
      $('activity-dialog').close();
      toast(message);
    }
  } catch (error) {
    showUndoPhase(error.status === 409 ? 'changed' : 'failed');
  } finally {
    historyBusy = false;
    $('activity-close').disabled = $('activity-back').disabled = false;
    renderActionHistory(recentActions);
  }
}

function setupActionLog() {
  const dialog = $('activity-dialog');
  if (!dialog) return;
  const reset = () => {
    for (const id of activityFilters) $(id).value = '';
    activity.page = 0;
    activity.reverse = false;
  };
  $('activity-open').onclick = () => {
    if (dialog.open) return;
    reset();
    const pending = loadActivityPage();
    dialog.showModal();
    $('activity-search').focus();
    return pending;
  };
  $('activity-refresh').onclick = loadActivityPage;
  $('activity-close').onclick = () => { if (!historyBusy) dialog.close(); };
  $('activity-back').onclick = () => {
    if (historyBusy) return;
    if (!activity.review?.fromList) { dialog.close(); return; }
    ++activity.seq;
    activity.review = null;
    $('activity-preview').hidden = true;
    $('activity-browse').hidden = false;
    $('activity-search').focus();
  };
  $('activity-retry').onclick = () => reviewUndo(activity.review?.item, activity.review?.fromList);
  $('activity-confirm').onclick = confirmHistoryUndo;
  $('activity-clear').onclick = () => { reset(); renderActivityPage(); };
  $('activity-order').onclick = () => { activity.reverse = !activity.reverse; activity.page = 0; renderActivityPage(); };
  $('activity-prev').onclick = () => { activity.page--; renderActivityPage(); };
  $('activity-next').onclick = () => { activity.page++; renderActivityPage(); };
  for (const id of activityFilters) {
    $(id)[id === 'activity-search' ? 'oninput' : 'onchange'] = () => { activity.page = 0; renderActivityPage(); };
  }
  dialog.addEventListener('cancel', event => { if (historyBusy) event.preventDefault(); });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++activity.seq;
    activity.review = null;
    activity.rows = [];
    $('activity-effects').innerHTML = $('activity-entries').innerHTML = '';
  });
}

const healthReasons = ['rate_limit','proxy_auth','http_5xx','http_4xx','http_3xx','timeout','dns','tls','connect','assertion','response_limit','other'];
const healthBuckets = ['passed_rows','mixed_rows','failed_rows','skipped_rows','missing_rows'];

function targetHealthCsv(data) {
  // Stable service numbers are enough to correlate with the local report.
  // Never include names, URLs, query text or individual error messages.
  const metrics = ['attempts','successes',...healthBuckets,'comparable','isolated'];
  const header = ['service','mode','rows','addresses','aborted_rows','invalid_samples',...metrics,'signal',...healthReasons];
  const count = value => Number.isSafeInteger(value) && value >= 0 ? value : '';
  const lines = data.targets.map(row => [
    count(row.target + 1), data.mode === 'all' ? 'all' : 'view', count(data.rows), count(data.addresses),
    count(data.aborted_rows), count(data.invalid_samples), ...metrics.map(key => count(row[key])),
    row.signal ? 1 : 0, ...healthReasons.map(key => count(row.reasons[key] ?? 0))
  ].join(','));
  return new Blob([[header.join(','),...lines,''].join('\r\n')], {type:'text/csv;charset=utf-8'});
}

function targetHealthDetails(row, targets, expanded) {
  const name = targets[row.target]?.name;
  const label = t('targetHealth.service', {number:fmt(row.target + 1)}) + (name ? ' · ' + name : '');
  const ratio = (count, total) => t('targetHealth.ratio', {count:fmt(count), total:fmt(total)});
  const success = row.attempts ? t('targetHealth.requests', {ratio:ratio(row.successes, row.attempts),
    percent:new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:1}).format(row.successes / row.attempts)})
    : t('targetHealth.unmeasured');
  const message = row.signal ? 'signal' : !row.attempts ? 'notTested'
    : row.successes === row.attempts ? 'success' : row.comparable < 5 ? 'notEnough' : 'review';
  const descriptor = row.comparable ? t('targetHealth.isolated', {ratio:ratio(row.isolated, row.comparable)})
    : t('targetHealth.noPeers');
  const line = (key,n) => `<div class="maint-row"><button type="button" aria-haspopup="dialog"
      data-issues-target="${row.target}" data-issues-reason="${key}">${esc(t('targetHealth.' + key))}</button>
      <strong>${fmt(n)}</strong></div>`;
  const hasIssues = row.failed_rows || row.mixed_rows || row.missing_rows || row.skipped_rows;
  const reasons = healthReasons.filter(k => row.reasons[k] > 0).sort((a,b) => row.reasons[b] - row.reasons[a]);
  const top = reasons[0];
  const advice = top && (['rate_limit','proxy_auth','http_5xx','assertion','response_limit','tls','dns'].includes(top) ? top
    : ['http_4xx','http_3xx'].includes(top) ? 'status' : 'transport');
  return `<details data-service-index="${row.target}" ${expanded ? 'open' : ''}>
    <summary><strong>${esc(label)}</strong>
      <span class="badge ${row.signal ? 'warn' : 'subtle'}">${esc(t('targetHealth.' + message))}</span>
      <span class="hint">${esc(success)}</span></summary>
    <p>${esc(descriptor)}</p>
    <div class="imp-counters">${healthBuckets.map(key =>
      `<span class="imp-counter"><b>${fmt(row[key])}</b><span>${esc(t('targetHealth.' + key))}</span></span>`).join('')}</div>
    ${top ? `<p class="hint">${esc(t('targetHealth.reasons'))}</p>
      <div class="maint-list">${reasons.map(key => line(key,row.reasons[key])).join('')}</div>
      <p class="hint">${esc(t('targetHealth.tip.' + advice))}</p>` : ''}
    ${hasIssues ? `<button type="button" class="button light chip" data-issues-target="${row.target}"
      aria-haspopup="dialog" aria-controls="target-issues-dialog">${esc(t('targetIssues.open'))}</button>` : ''}
    </details>`;
}

function setupThresholdExplorer() {
  const panel = $('threshold-explorer'), slider = $('threshold-range'), save = $('threshold-save');
  const down = $('threshold-down'), up = $('threshold-up'), reset = $('threshold-reset');
  const levels = $('threshold-levels'), table = $('threshold-targets');
  let sample = null, services = [];

  function clear() {
    sample = null;
    services = [];
    panel.hidden = save.disabled = true;
    levels.innerHTML = table.innerHTML = $('threshold-result').innerHTML = '';
  }

  function tableOf(rows, label, caption) {
    const headers = [caption,'limits.passed','limits.failed','limits.unknown'];
    return `<table class="imp-table"><thead><tr>${headers.map(key =>
      `<th scope="col">${esc(t(key))}</th>`).join('')}</tr></thead><tbody>${rows.map(item =>
      `<tr><th scope="row">${esc(label(item))}</th><td>${fmt(item.passed)}</td>
        <td>${fmt(item.failed)}</td><td>${fmt(item.unknown)}</td></tr>`).join('')}</tbody></table>`;
  }

  function select(value) {
    if (!sample) return;
    const k = Math.max(1,Math.min(sample.attempts,value));
    const level = sample.levels[k-1];
    slider.value = String(k);
    slider.disabled = sample.attempts === 1;
    down.disabled = k === 1;
    up.disabled = k === sample.attempts;
    reset.disabled = k === sample.required;
    const threshold = t('limits.value',{k:fmt(k),n:fmt(sample.attempts)});
    $('threshold-value').textContent = threshold;
    slider.setAttribute('aria-valuetext',threshold);
    const counts = ['passed','failed','unknown'].map(key =>
      `<span class="imp-counter"><b>${fmt(level[key])}</b><span>${esc(t('limits.'+key))}</span></span>`).join('');
    const change = k === sample.required ? t('limits.current')
      : t(k < sample.required ? 'limits.gained' : 'limits.lost',
        {count:fmt(k < sample.required ? level.gained : level.lost),base:fmt(sample.required),n:fmt(sample.attempts)});
    $('threshold-result').innerHTML = `<div class="imp-counters">${counts}</div><strong>${esc(change)}</strong>`;
    table.innerHTML = tableOf(window.PWBThresholds.bottlenecks(level), item => {
      const label = services[item.target]?.name;
      return t('targetHealth.service',{number:item.target+1}) + (label ? ' · ' + label : '');
    },'limits.service');
    levels.querySelectorAll('[data-threshold]').forEach(button => {
      button.disabled = Number(button.dataset.threshold) === k;
    });
  }

  function render(data, targets) {
    const review = data.thresholds;
    panel.hidden = false;
    $('threshold-unavailable').hidden = !!review;
    $('threshold-controls').hidden = !review;
    if (!review) return;
    const relevant = window.PWBThresholds.transitions(review);
    sample = review;
    services = targets;
    slider.max = String(review.attempts);
    $('threshold-evidence').textContent = t('limits.evidence',{complete:fmt(review.complete),
      partial:fmt(review.partial),empty:fmt(review.empty)});
    $('threshold-missing').textContent = review.invalid || review.unnumbered
      ? t('limits.omitted',{invalid:fmt(review.invalid),unnumbered:fmt(review.unnumbered)}) : '';
    levels.innerHTML = tableOf(relevant, item => t('limits.short',{k:item.required,n:review.attempts}),'limits.required');
    const cells = levels.querySelectorAll('tbody th');
    cells.forEach((cell,index) => {
      const value = relevant[index].required;
      cell.innerHTML = `<button type="button" class="button light chip" data-threshold="${value}">${esc(cell.textContent)}</button>`;
      cell.querySelector('button').onclick = () => select(value);
    });
    levels.scrollTop = 0;
    save.disabled = false;
    select(review.required);
  }

  slider.oninput = () => select(Number(slider.value));
  down.onclick = () => select(Number(slider.value) - 1);
  up.onclick = () => select(Number(slider.value) + 1);
  reset.onclick = () => { if (sample) select(sample.required); };
  save.onclick = () => {
    if (!sample || save.disabled) return;
    return saveAsFallback(window.PWBThresholds.csv(sample),'threshold-summary.csv');
  };
  return {clear,render};
}

function setupTargetIssues(parent, services, invalidate) {
  const panel = $('target-issues-dialog');
  const kind = $('target-issues-kind'), reason = $('target-issues-reason');
  const range = $('target-issues-range'), status = $('target-issues-status');
  const entries = $('target-issues-entries'), refresh = $('target-issues-refresh');
  const limit = 20;
  let context = null, page = null, seq = 0;

  function reset() {
    ++seq;
    page = null;
    entries.innerHTML = range.textContent = status.textContent = '';
    $('target-issues-service').textContent = reason.innerHTML = '';
  }
  function clear() {
    context = null;
    services.onclick = null;
    if (panel.open) panel.close();
    reset();
  }
  function current() {
    return context && parent.open && !resultState.loading && resultState.digest === context.scope_digest &&
      resultRevision === context.revision;
  }
  function card(row, index) {
    const labels = [t('targetHealth.' + row.kind + '_rows')];
    if (row.attempts) labels.push(t('details.passedRatio',{passed:fmt(row.successes),total:fmt(row.attempts)}));
    if (Number.isSafeInteger(row.access_revision)) labels.push(t('measure.revision',{number:fmt(row.access_revision)}));
    const causes = healthReasons.filter(key => row.reasons[key] > 0)
      .map(key => t('targetHealth.' + key) + ' × ' + fmt(row.reasons[key]));
    return `<div class="maint-row"><div>
      <code>${esc(row.proxy)}</code>
      <small>${esc(labels.join(' · '))}</small>
      ${causes.length ? `<small>${esc(causes.join(' · '))}</small>` : ''}
      </div><button type="button" class="button light chip" data-issue-detail="${index}" aria-haspopup="dialog"
        aria-label="${esc(t('results.details') + ' · ' + row.proxy + ' · ' + labels.join(' · '))}">${esc(t('results.details'))}</button></div>`;
  }
  async function load(offset = 0, allowCorrection = true) {
    if (!panel.open) return;
    if (!current()) return invalidate();
    const request = ++seq;
    page = null;
    entries.innerHTML = '';
    displayPageRange('target-issues-',range,null);
    refresh.disabled = true;
    const {mode,scope_digest,query,target} = context;
    reason.disabled = kind.value === 'missing' || kind.value === 'skipped';
    if (reason.disabled) reason.value = '';
    const payload = {mode,scope_digest,query,target,kind:kind.value,reason:reason.value,offset,limit};
    status.textContent = t('activity.loading');
    try {
      const result = await api('/api/results/target-issues',payload);
      if (request !== seq || !panel.open) return;
      if (!current()) return invalidate();
      if (result.mode !== mode || result.target !== target || result.kind !== payload.kind ||
          result.reason !== payload.reason || result.offset !== offset || result.limit !== limit ||
          !Number.isSafeInteger(result.total) || result.total < 0 || !Array.isArray(result.rows) ||
          result.rows.length !== Math.max(0,Math.min(limit,result.total-offset))) throw new Error();
      if (offset >= result.total && result.total && allowCorrection) {
        return load(Math.floor((result.total-1)/limit)*limit,false);
      }
      const html = result.rows.map(card).join('');
      page = {...result,matched:result.total};
      entries.innerHTML = html;
      entries.scrollTop = 0;
      displayPageRange('target-issues-',range,page,'targetIssues.empty');
      status.textContent = '';
    } catch (error) {
      if (request !== seq || !panel.open) return;
      if (!current() || error.code === 'scope_changed') return invalidate();
      range.textContent = '';
      status.textContent = t(error.code === 'snapshot_unavailable' ? 'viewPair.noSnapshot' : 'targetHealth.failed');
    } finally {
      if (request === seq) refresh.disabled = false;
    }
  }

  function bind(summary, ticket) {
    services.onclick = event => {
      const opener = event.target.closest('[data-issues-target]');
      if (!opener || panel.open || !parent.open || !services.contains(opener)) return;
      const target = Number(opener.dataset.issuesTarget);
      const item = summary.targets.find(row => row.target === target);
      if (!item) return;
      context = {...ticket,target};
      if (!current()) return invalidate();
      const name = context.targets[target]?.name;
      $('target-issues-service').textContent = [t('targetHealth.service',{number:fmt(target+1)}),name,
        t('targetHealth.' + context.mode)].filter(Boolean).join(' · ');
      kind.value = item.failed_rows + item.mixed_rows ? 'issues' : item.missing_rows ? 'missing' : 'skipped';
      const reasons = healthReasons.filter(key => item.reasons[key] > 0);
      reason.innerHTML = `<option value="">${esc(t('targetIssues.any'))}</option>` + reasons.map(key =>
        `<option value="${key}">${esc(t('targetHealth.'+key))}</option>`).join('');
      reason.value = reasons.includes(opener.dataset.issuesReason) ? opener.dataset.issuesReason : '';
      bindPageControls('target-issues-', () => page, load);
      panel.showModal();
      panel.scrollTop = 0;
      kind.focus();
      return load();
    };
  }
  entries.onclick = event => {
    const button = event.target.closest('[data-issue-detail]');
    if (!button || !entries.contains(button) || !panel.open || !page) return;
    if (!current()) return invalidate();
    const row = page.rows[Number(button.dataset.issueDetail)];
    if (!row?.detail_token) return;
    return details(row,false,{query:context.query,targets:context.targets,service:context.target,filter:page.reason || 'all'});
  };
  kind.onchange = reason.onchange = () => load();
  refresh.onclick = () => { if (!refresh.disabled) return load(page?.offset || 0); };
  $('target-issues-close').onclick = () => panel.close();
  panel.addEventListener('close', () => { if (!panel.open) { context = null; reset(); } });
  return {bind,clear};
}

function setupTargetHealth() {
  const panel = $('target-health-dialog');
  if (!panel) return;
  const mode = $('target-health-mode'), status = $('target-health-status'), save = $('target-health-save');
  const summary = $('target-health-summary'), services = $('target-health-services'), refresh = $('target-health-refresh');
  const explorer = setupThresholdExplorer();
  const issues = setupTargetIssues(panel,services,invalidate);
  let seq = 0, report = null, outdated = false;

  function clear() {
    ++seq;
    report = null;
    issues.clear();
    explorer.clear();
    save.disabled = true;
    summary.hidden = true;
    services.innerHTML = '';
    status.textContent = '';
  }
  function invalidate() {
    clear();
    outdated = true;
    refresh.disabled = false;
    status.textContent = t('targetHealth.changed');
  }
  function render(data, targets) {
    if (!data.rows) {
      status.textContent = t('targetHealth.empty');
      return;
    }
    status.textContent = '';
    const signals = data.targets.filter(item => item.signal).length;
    const comparable = data.targets.some(item => item.comparable >= 5);
    $('target-health-note').textContent = t('targetHealth.' + (signals ? 'signals' : comparable ? 'quiet' : 'limited'),
      {count:fmt(signals)});
    $('target-health-scope').textContent = t('targetHealth.totals', {rows:fmt(data.rows), addresses:fmt(data.addresses),
      services:fmt(data.targets.length)});
    $('target-health-coverage').textContent = t('targetHealth.coverage', {aborted:fmt(data.aborted_rows),
      invalid:fmt(data.invalid_samples)});
    const sorted = data.targets.slice().sort((a,b) => Number(b.signal) - Number(a.signal) ||
      b.isolated - a.isolated || (b.attempts-b.successes) - (a.attempts-a.successes) || a.target - b.target);
    services.innerHTML = sorted.map((row,index) => targetHealthDetails(row, targets, index === 0)).join('');
    explorer.render(data,targets);
    summary.hidden = save.disabled = false;
    report = data;
  }
  async function load() {
    clear();
    if (resultState.loading || !resultState.digest || !resultData?.profile) {
      status.textContent = t(resultState.loading ? 'targetHealth.changed' : 'viewPair.noSnapshot');
      refresh.disabled = false;
      return;
    }
    const request = seq, digest = resultState.digest, revision = resultRevision;
    const {offset: _offset, ...query} = resultQuery();
    const targets = resultTargets;
    const choice = mode.value;
    status.textContent = t('activity.loading');
    refresh.disabled = true;
    try {
      const data = await api('/api/results/target-health', {mode:choice, scope_digest:digest, query, thresholds:true});
      if (request !== seq || !panel.open) return;
      if (revision !== resultRevision || digest !== resultState.digest) return invalidate();
      if (choice !== data.mode || data.targets.length !== targets.length) throw new Error();
      render(data, targets);
      if (report) issues.bind(report,{mode:choice,scope_digest:digest,query,revision,targets:targets.slice()});
    } catch (error) {
      if (request !== seq || !panel.open) return;
      if (error.code === 'scope_changed') return invalidate();
      status.textContent = t(error.code === 'snapshot_unavailable' ? 'viewPair.noSnapshot' : error.code === 'no_transfer' ? 'targetHealth.noTransfer' : 'targetHealth.failed');
    } finally {
      if (request === seq) refresh.disabled = false;
    }
  }
  function open() {
    if (panel.open) return;
    mode.value = 'all';
    outdated = false;
    $('threshold-explorer').open = $('threshold-comparison').open = false;
    $('target-health-method').open = false;
    panel.showModal();
    panel.scrollTop = 0;
    mode.focus();
    return load();
  }
  $('open-target-health').onclick = $('matrix-health').onclick = open;
  $('target-health-close').onclick = () => panel.close();
  panel.addEventListener('close', () => { if (!panel.open) clear(); });
  panel.addEventListener('resultschange', () => { if (panel.open) invalidate(); });
  mode.onchange = () => { if (!outdated) return load(); };
  refresh.onclick = async () => {
    if (refresh.disabled || !panel.open) return;
    if (outdated) {
      if (resultState.loading) return;
      refresh.disabled = true;
      await loadResults();
      if (!panel.open) return;
      outdated = false;
    }
    return load();
  };
  save.onclick = () => {
    if (report && panel.open && !save.disabled) return saveAsFallback(targetHealthCsv(report), 'service-diagnostics.csv');
  };
}

async function loadMatrix() {
  const panel = $('matrix-panel');
  if (!panel) return;
  panel.classList.remove('hidden');
  await loadResults();
  if (!panel.classList.contains('hidden')) panel.scrollIntoView({block: 'nearest'});
}

function renderMatrix(data) {
  const body = $('matrix-body');
  if (!body) return;
  const targets = data?.targets || [];
  const page = data?.matrix || [];
  const issuesOnly = $('matrix-issues')?.checked;
  const totals = targets.map(() => ({passed: 0, count: 0}));
  const lines = [];
  body.onclick = event => {
    const button = event.target.closest('[data-matrix-row]');
    if (!button || !body.contains(button) || data !== resultData || resultState.loading) return;
    const index = Number(button.dataset.matrixRow), service = Number(button.dataset.matrixService);
    const summary = data.rows?.[index];
    if (!summary?.detail_token || summary.proxy !== page[index]?.proxy || !targets[service]) return;
    const {offset:_offset, ...query} = resultQuery();
    return details(summary,false,{query, targets:targets.slice(), filter:'all', service});
  };
  for (const [index,row] of page.entries()) {
    const summary = data.rows?.[index];
    const inspect = (service,label,text) => {
      if (!summary?.detail_token || summary.proxy !== row.proxy) return text;
      const target = targets[service];
      const name = target.name || target.url || t('details.targetService',{number:service+1});
      const title = t('measure.inspectService',{name});
      const aria = `№${fmt((data.offset || 0)+index+1)} · ${row.proxy} · ${title} · ${label}`;
      return `<button type="button" class="matrix-inspect" data-matrix-row="${index}" data-matrix-service="${service}"
        aria-haspopup="dialog" aria-controls="details-dialog" title="${esc(title)}" aria-label="${esc(aria)}">${text}</button>`;
    };
    const groups = targets.map(() => []);
    for (const cell of row.cells) {
      if (Number.isInteger(cell.target) && groups[cell.target]) groups[cell.target].push(cell);
    }
    if (issuesOnly && groups.every(list => list.length && list.every(c => c.ok))) continue;
    const cells = groups.map((list, i) => {
      if (!list.length) return `<td class="matrix-cell unknown">${inspect(i,t(summary?.aborted ? 'targetHealth.skipped_rows' : 'targetHealth.missing_rows'),'—')}</td>`;
      const success = list.filter(c => c.ok);
      totals[i].passed += success.length;
      totals[i].count += list.length;
      const times = success.map(c => c.ms).filter(n => Number.isFinite(n) && n >= 0).sort((a,b) => a-b);
      const mid = Math.floor(times.length / 2);
      const median = times.length % 2 ? times[mid] : times.length ? (times[mid-1] + times[mid]) / 2 : null;
      const tone = success.length === list.length ? 'ok' : !success.length ? 'fail' : 'mixed';
      const ratio = fmt(success.length) + '/' + fmt(list.length);
      const label = t('details.passedRatio', {passed: fmt(success.length), total: fmt(list.length)});
      const delay = median == null ? '' : ' · ' + ms(fmt(median));
      return `<td class="matrix-cell ${tone}" title="${esc(label + delay)}">${inspect(i,label+delay,ratio+esc(delay))}</td>`;
    }).join('');
    const reliability = Number.isFinite(row.reliability) ? Math.round(row.reliability * 100) + '%' : '—';
    lines.push(`<tr><th scope="row" class="matrix-proxy">${esc(row.proxy)}</th>${cells}<td>${esc(reliability)}</td></tr>`);
  }
  const note = $('matrix-note');
  if (note) note.textContent = fmt(lines.length) + ' / ' + fmt(page.length);
  if (!targets.length || !lines.length) {
    const key = issuesOnly && page.length && targets.length ? 'results.matrixClear' : 'results.noneMatching';
    body.innerHTML = `<div class="matrix-empty">${esc(t(key))}</div>`;
    return;
  }
  const head = targets.map((target, i) => {
    const {passed, count} = totals[i];
    const label = count ? t('details.passedRatio', {passed: fmt(passed), total: fmt(count)}) : '—';
    return `<th scope="col" title="${esc(target.url)}">${esc(target.name || target.url)}<br>${esc(label)}</th>`;
  }).join('');
  body.innerHTML = `<table class="matrix-table" aria-label="${esc(t('results.matrix'))}"><thead>
    <tr><th scope="col">${esc(t('col.proxy'))}</th>${head}<th scope="col">${esc(t('col.success'))}</th></tr>
    </thead><tbody>${lines.join('')}</tbody></table>`;
}

function syncSelectionScope(digest) {
  // An empty digest means the server did not report a scope this round;
  // treating it as a change would wipe the user's selection on a glitch.
  if (!digest) return;
  if (!resultState.selectionScope) { resultState.selectionScope = digest; return; }
  if (resultState.selectionScope !== digest && selectedProxies.size) {
    // F19: a selection never silently moves to another scope.
    selectedProxies.clear();
    document.querySelectorAll('.proxy-select-box').forEach(cb => { cb.checked = false; });
    if ($('select-all-proxies')) $('select-all-proxies').checked = false;
    updateSelectionUI();
    toast(t('results.selectionCleared'));
  }
  resultState.selectionScope = digest;
}

function applySavedView(view) {
  if (!view) return;
  const query = view.query || {};
  const value = (key, fallback = '') => {
    const saved = query[key];
    return String((Array.isArray(saved) ? saved[0] : saved) ?? fallback);
  };
  const minSuccess = value('min_success', 2 / 3);
  const minSelect = $('result-min');
  if (minSelect && !Array.from(minSelect.options).some(option => option.value === minSuccess)) {
    minSelect.add(new Option(`${Math.round(Number(minSuccess) * 100)}%`, minSuccess));
  }
  const collection = value('collection');
  const collectionSelect = $('result-collection');
  if (collection && collectionSelect && !Array.from(collectionSelect.options).some(option => option.value === collection)) {
    collectionSelect.add(new Option(`${collection} · ${t('col.scopeUnknown')}`, collection));
  }
  const controls = {
    'result-sort': value('sort', 'quality'),
    'result-min': minSuccess,
    'result-anon': value('min_anonymity', 'any'),
    'result-protocol': value('protocol', 'all'),
    'result-max-latency': value('max_latency', 0),
    'result-country': value('country'),
    'result-hosting': ['hide', 'exclude'].includes(value('hosting')) ? 'exclude' : 'keep',
    'result-network-type': value('network_type'),
    'result-stable-only': value('stable_only'),
    'result-collection': collection,
    'result-mark': value('mark'), 'result-tag': value('tag'), 'result-note-search': '',
    'result-search': value('q')
  };
  for (const [id, saved] of Object.entries(controls)) {
    const node = $(id);
    if (node) node.value = saved;
  }
  document.dispatchEvent?.(new Event('pwb:collection'));
  resultCountryComboboxInstance?.syncFromInput();
  if ($('personal-filters')) $('personal-filters').open = !!(value('mark') || value('tag'));
  const visualChip = value('filter_chip');
  const chip = value('quick') || (['fast', 'elite', 'socks5'].includes(visualChip) ? visualChip : 'all');
  document.querySelectorAll('#results-filter-chips .filter-chip').forEach(button => {
    button.classList.toggle('active', button.dataset.filter === chip);
  });
  setCountryRules(value('country_basis'), value('country_unknown'));
  resultState.view = value('view', 'fresh');
  if (Array.isArray(view.columns) && view.columns.length) applyColumns(view.columns);
  clearTimeout(searchTimer);
  offset = 0;
  loadResults();
  toast(t('results.viewApplied', {name: view.name}));
}

function renderSavedViews(views, selectedId) {
  const select = $('saved-views');
  if (!select) return;
  const current = selectedId ?? select.value;
  const incoming = Array.isArray(views) ? views : [];
  const previous = resultState.views;
  const label = t('results.views');
  // A state poll can change a query without changing any option labels.
  // Keep the new filters, but leave the native selector open and untouched.
  if (select._viewLabel !== label || previous.length !== incoming.length ||
      incoming.some((v, i) => previous[i].id !== v.id || previous[i].name !== v.name)) {
    select.innerHTML = `<option value="">${esc(label)}</option>` +
      incoming.map(view => `<option value="${esc(view.id)}">${esc(view.name)}</option>`).join('');
    select._viewLabel = label;
  }
  resultState.views = incoming;
  if (state) state.views = incoming;
  const chosen = incoming.some(view => view.id === current) ? current : '';
  if (select.value !== chosen) select.value = chosen;
}

function savedViewRows(view) {
  const q = view.query;
  const option = (id, value) => Array.from($(id)?.options || [])
    .find(item => item.value === String(value))?.textContent || String(value);
  const minimum = q.min_success ?? 2 / 3;
  const collection = q.collection && option('result-collection', q.collection);
  const mark = q.mark && option('result-mark', q.mark);
  const chip = q.quick || q.filter_chip;
  const columns = view.columns.map(key => t(COLUMN_LABELS[key])).join(', ');
  return [
    ['view.label', t(q.view === 'rejected' ? 'recovery.rejected' : 'view.' + (q.view || 'fresh'))],
    ['output.ranking', option('result-sort', q.sort || 'quality')],
    ['col.success', option('result-min', minimum) === String(minimum)
      ? fmt(Number(minimum) * 100) + '%' : option('result-min', minimum)],
    ['recovery.quick', chip && chip !== 'all' ? t('filter.' + (chip === 'speed' ? 'withSpeed' : chip)) : ''],
    ['col.country', q.country],
    ['viewEdit.basis', q.country_basis && q.country_basis !== 'endpoint' ? t('viewEdit.' + q.country_basis) : ''],
    ['viewEdit.unknown', q.country_unknown && q.country_unknown !== 'exclude' ? t('viewEdit.' + q.country_unknown) : ''],
    ['filter.protocol', q.protocol && q.protocol !== 'all' ? q.protocol.toUpperCase() : ''],
    ['filter.maxLatency', Number(q.max_latency) > 0 ? fmt(q.max_latency) : ''],
    ['col.anonymity', q.min_anonymity && q.min_anonymity !== 'any' ? option('result-anon', q.min_anonymity) : ''],
    ['workspace.stability.title', q.stable_only === '1' ? t('workspace.personal.stableOnly') : ''],
    ['workspace.comparison.endpointType', q.network_type ? option('result-network-type', q.network_type) : ''],
    ['recovery.hosting', ['hide','exclude'].includes(q.hosting) ? t('filter.excludeHostingAction') : ''],
    ['imp.historyCollection', collection && collection !== q.collection ? collection + ' · ' + q.collection : q.collection],
    ['personal.mark', mark], ['personal.tag', q.tag], ['recovery.search', q.q],
    ['results.columns', columns]
  ];
}

function savedViewPreview(view, replacement, pair = false) {
  const before = savedViewRows(view);
  const after = replacement && savedViewRows(replacement);
  const rows = before.map(([label, old], index) => {
    const next = after?.[index][1];
    if (after ? (old || '') === (next || '') : !old) return '';
    return `<tr><th scope="row">${esc(t(label))}</th><td>${esc(old || '—')}</td>${
      after ? `<td>${esc(next || '—')}</td>` : ''}</tr>`;
  }).join('');
  if (!rows) return '';
  const headers = after ? `<thead><tr><th>${esc(t('viewEdit.field'))}</th>
    <th>${pair ? 'A' : esc(t('viewEdit.saved'))}</th><th>${pair ? 'B' : esc(t('viewEdit.current'))}</th></tr></thead>` : '';
  return `<table class="imp-table">${headers}<tbody>${rows}</tbody></table>`;
}

const viewMetrics = {
  addresses:'viewPair.addresses', rows:'viewPair.rows', fresh:'view.fresh', stale:'view.stale',
  rejected:'recovery.rejected', failed:'view.failed', unknown:'view.unknown',
  median_ms:'viewPair.median', p95_ms:'viewPair.p95', latency_samples:'viewPair.samples'
};

function viewComparisonCsv(data) {
  // Fixed codes and finite numbers only. No private filter text or view names.
  const lines = ['metric,A,B,combined'];
  const number = value => Number.isFinite(value) ? String(value) : '';
  for (const key of Object.keys(viewMetrics)) {
    lines.push([key, number(data.left[key]), number(data.right[key]), ''].join(','));
  }
  for (const key of ['left_only','shared','right_only','union']) {
    lines.push(key + ',,,' + number(data.overlap[key]));
  }
  lines.push('as_of_unix,,,' + number(data.as_of), 'published,,,' + (data.published ? 1 : 0));
  return new Blob([lines.join('\r\n') + '\r\n'], {type:'text/csv;charset=utf-8'});
}

function setupViewComparison(available, selected, reload) {
  const panel = $('view-comparison');
  if (!panel) return;
  const left = $('view-pair-left'), right = $('view-pair-right'), run = $('view-pair-run');
  const status = $('view-pair-status'), results = $('view-pair-results'), save = $('view-pair-save');
  const settings = $('view-pair-settings'), diff = $('view-pair-diff'), swap = $('view-pair-swap');
  const retry = $('view-pair-reload');
  let seq = 0, report = null, views = new Map(), stale = false;

  function reset() {
    ++seq;
    report = null;
    save.hidden = results.hidden = true;
    run.textContent = t('viewPair.run');
    const a = views.get(left.value), b = views.get(right.value);
    const same = !a || !b || a.id === b.id;
    run.disabled = stale || same;
    swap.disabled = stale || same;
    settings.hidden = same || stale;
    if (stale) return;
    status.textContent = views.size < 2 ? t('viewPair.needTwo') : same ? t('viewPair.distinct') : '';
    diff.innerHTML = same ? '' : savedViewPreview(a, b, true) || esc(t('viewPair.identical'));
  }

  function show(data) {
    const {overlap, as_of, published} = data;
    const time = new Date(as_of * 1000).toLocaleString(lang);
    status.textContent = t(published ? 'viewPair.published' : 'viewPair.legacy', {time});
    const {union, shared, left_only, right_only} = overlap;
    const ratio = union && new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:1}).format(shared / union);
    $('view-pair-overlap').textContent = union
      ? t('viewPair.overlap', {shared:fmt(shared), total:fmt(union), ratio}) : t('viewPair.empty');
    $('view-pair-counts').innerHTML = [['left',left_only],['shared',shared],['right',right_only]]
      .map(([key, n]) => `<span class="imp-counter"><b>${fmt(n)}</b><span>${esc(t('pair.' + key))}</span></span>`).join('');
    const number = value => Number.isFinite(value) ? fmt(value) : '—';
    const rows = Object.entries(viewMetrics).map(([key,label]) => {
      const a = data.left[key], b = data.right[key];
      const delta = Number.isFinite(a) && Number.isFinite(b) ? b - a : null;
      const change = delta > 0 ? '+' + number(delta) : number(delta);
      return `<tr><th scope="row">${esc(t(label))}</th>
        <td>${number(a)}</td><td>${number(b)}</td><td>${change}</td></tr>`;
    }).join('');
    $('view-pair-table').innerHTML = `<table class="imp-table"><thead><tr>
      <th>${esc(t('viewPair.metric'))}</th><th>A</th><th>B</th><th>B − A</th>
      </tr></thead><tbody>${rows}</tbody></table>`;
    report = data;
    results.hidden = save.hidden = false;
    run.textContent = t('common.refresh');
  }

  function open(first) {
    if (panel.open) return;
    const items = available().filter(view => !view.unavailable);
    views = new Map(items.map(item => [item.id, item]));
    const a = views.has(first) ? first : items[0]?.id;
    const b = items.find(item => item.id !== a)?.id;
    const options = items.map(view => `<option value="${esc(view.id)}">${esc(view.name)}</option>`).join('');
    left.innerHTML = right.innerHTML = options;
    left.value = a || '';
    right.value = b || '';
    left.disabled = right.disabled = items.length < 2;
    settings.open = false;
    retry.hidden = true;
    stale = false;
    reset();
    panel.showModal();
    panel.scrollTop = 0;
    (run.disabled ? $('view-pair-close') : right).focus();
  }

  $('view-compare').onclick = () => open($('saved-views').value);
  $('view-compare-from').onclick = () => open(selected()?.id);
  $('view-pair-close').onclick = () => panel.close();
  panel.addEventListener('close', () => {
    if (panel.open) return;
    ++seq;
    views.clear();
    report = null;
    left.innerHTML = right.innerHTML = diff.innerHTML = $('view-pair-table').innerHTML = '';
  });
  left.onchange = right.onchange = reset;
  swap.onclick = () => {
    if (swap.disabled) return;
    const prior = report;
    [left.value, right.value] = [right.value, left.value];
    reset();
    if (prior) {
      const {left_only, right_only} = prior.overlap;
      show({...prior, left:prior.right, right:prior.left,
        overlap:{...prior.overlap, left_only:right_only, right_only:left_only}});
    }
  };
  run.onclick = async () => {
    if (run.disabled || !panel.open) return;
    reset();
    const request = seq;
    run.disabled = true;
    status.textContent = t('activity.loading');
    const reference = ({id, revision}) => ({id, revision});
    try {
      const data = await api('/api/views/compare', {
        left:reference(views.get(left.value)), right:reference(views.get(right.value))
      });
      if (request === seq && panel.open) show(data);
    } catch (error) {
      if (request !== seq || !panel.open) return;
      stale = error.code === 'view_changed';
      if (stale) {
        left.disabled = right.disabled = swap.disabled = settings.hidden = true;
        retry.hidden = false;
      }
      const key = stale ? 'viewEdit.changed' : error.code === 'snapshot_unavailable' ? 'viewPair.noSnapshot'
        : error.code === 'collection_missing' ? 'viewPair.noCollection' : 'viewPair.failed';
      status.textContent = t(key);
    } finally {
      if (request === seq) run.disabled = stale;
    }
  };
  retry.onclick = () => { panel.close(); return reload(); };
  save.onclick = () => {
    if (report && panel.open) return saveAsFallback(viewComparisonCsv(report), 'view-comparison.csv');
  };
}

function setupViewManager() {
  const dialog = $('view-manager'), select = $('saved-views');
  if (!dialog || !select) return;
  const search = $('view-search'), list = $('view-entries'), range = $('view-range');
  const message = $('view-message'), input = $('view-new-name'), submit = $('view-submit');
  const pageSize = 10;
  let rows = [], page = 0, request = 0, busy = false, current = null, operation = '', snapshot = null;
  setupViewComparison(() => rows.map(row => row.view), () => current, () => refresh(current?.id));
  const title = view => view.unavailable ? t('viewEdit.unavailable') + ' · ' + view.id : view.name;
  const showError = key => { message.textContent = t(key); };
  const editorKeys = {create:'results.viewSave', rename:'viewEdit.rename', duplicate:'viewEdit.duplicate',
    update:'viewEdit.update', delete:'common.delete'};

  function renderList(restore) {
    const words = search.value.trim().toLowerCase().split(/\s+/);
    const matches = rows.filter(row => words.every(word => row.search.includes(word)));
    page = Math.max(0, Math.min(page, Math.ceil(matches.length / pageSize) - 1));
    const start = page * pageSize, visible = matches.slice(start, start + pageSize);
    $('view-prev').disabled = page === 0;
    $('view-next').disabled = start + pageSize >= matches.length;
    range.textContent = !rows.length ? t('viewEdit.empty') : !visible.length ? t('fix.none')
      : t('fix.range', {start:fmt(start + 1), end:fmt(start + visible.length), count:fmt(matches.length)});
    list.innerHTML = visible.map(({view, description}, index) => `<div class="maint-row">
      <div class="view-description"><strong>${esc(title(view))}</strong>
        <p class="hint">${esc(description)}</p></div>
      <button type="button" class="button light chip" data-open-view="${index}">${esc(t('viewEdit.open'))}</button>
    </div>`).join('');
    list.scrollTop = 0;
    list.querySelectorAll('[data-open-view]').forEach(button => {
      const row = visible[Number(button.dataset.openView)];
      button.onclick = () => showDetails(row.view);
      if (row.view.id === restore) button.focus();
    });
  }

  function indexView(view, names) {
    const q = view.query || {};
    const collection = q.collection && names.get(q.collection);
    const description = view.unavailable ? '' : [
      t(q.view === 'rejected' ? 'recovery.rejected' : 'view.' + (q.view || 'fresh')), q.country,
      q.protocol && q.protocol !== 'all' ? q.protocol.toUpperCase() : '',
      collection || q.collection, q.tag && '#' + q.tag
    ].filter(Boolean).join(' · ');
    return {view, description, search:[title(view), description, q.collection, q.q].join(' ').toLowerCase()};
  }

  function browse() {
    const restore = current?.id;
    current = snapshot = null;
    operation = '';
    message.textContent = '';
    $('view-reload').hidden = $('view-details').hidden = true;
    $('view-list').hidden = false;
    $('view-title').textContent = t('results.views');
    search.focus();
    renderList(restore);
  }

  async function refresh(restore = '') {
    if (busy) return;
    const seq = ++request;
    rows = [];
    browse();
    range.textContent = t('activity.loading');
    $('view-compare').disabled = search.disabled = $('view-refresh').disabled = true;
    try {
      const data = await api('/api/views/manage');
      if (!dialog.open || request !== seq) return;
      const names = new Map(Array.from($('result-collection')?.options || [], option => [option.value, option.textContent]));
      $('view-compare').disabled = false;
      rows = data.views.map(view => indexView(view, names));
      const target = rows.find(row => row.view.id === restore);
      if (target) showDetails(target.view);
      else {
        renderList();
        if (restore) showError('viewEdit.gone');
      }
    } catch {
      if (request === seq && dialog.open) {
        range.textContent = '';
        showError('views.fileUnavailable');
      }
    } finally {
      if (request === seq) {
        search.disabled = $('view-refresh').disabled = false;
        if (dialog.open && !current) search.focus();
      }
    }
  }

  function showDetails(view, op = '') {
    if (busy) return;
    const writeFilters = op === 'create' || op === 'update';
    if (writeFilters && $('result-note-search')?.value.trim()) {
      if (dialog.open) showError('personal.private');
      else toast(t('personal.private'), true);
      return;
    }
    operation = op;
    current = view;
    snapshot = null;
    if (writeFilters) {
      const {offset: _offset, ...query} = resultQuery();
      query.filter_chip = activeResultChip();
      snapshot = {query, columns:[...(resultState.columns || compactColumns(Object.keys(COLUMN_LABELS)))]};
    }
    $('view-list').hidden = $('view-reload').hidden = true;
    $('view-details').hidden = false;
    $('view-title').textContent = t(editorKeys[op] || 'results.views');
    $('view-name').textContent = view ? title(view) : '';
    $('view-back').hidden = !!op;
    $('view-actions').hidden = !!op;
    for (const id of ['view-apply','view-update','view-rename','view-duplicate','view-compare-from']) $(id).hidden = !!view?.unavailable;
    const named = ['create','duplicate','rename'].includes(op);
    $('view-name-field').hidden = !named;
    input.value = op === 'rename' ? view.name : op === 'duplicate' ? t('viewEdit.copyName', {name:view.name}).slice(0,80) : '';
    const preview = $('view-preview');
    preview.innerHTML = view?.unavailable ? '' : savedViewPreview(view || snapshot, op === 'update' ? snapshot : null);
    preview.scrollTop = 0;
    const same = op === 'update' && !preview.innerHTML;
    const hint = op === 'delete' ? 'deleteHint' : view?.unavailable ? 'hidden' :
      same ? 'same' : op === 'update' ? 'updateHint' : op === 'create' ? 'createHint' : '';
    $('view-guidance').textContent = hint ? t('viewEdit.' + hint) : '';
    $('view-confirm').hidden = !op;
    submit.textContent = op === 'update' ? t('viewEdit.replace') : t(editorKeys[op]);
    submit.hidden = same;
    submit.disabled = same || (named && !input.value.trim());
    message.textContent = '';
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    (named ? input : op ? $('view-cancel') : $('view-back')).focus();
  }

  function setBusy(value) {
    busy = value;
    for (const id of ['view-close','view-submit','view-cancel','view-new-name']) $(id).disabled = value;
  }

  async function save() {
    if (busy || !operation || submit.disabled || submit.hidden || !dialog.open) return;
    const body = {op:operation};
    if (current) Object.assign(body, {id:current.id, revision:current.revision});
    if (snapshot) Object.assign(body, snapshot);
    if (!$('view-name-field').hidden) {
      body.name = input.value.trim();
      if (!body.name) return;
    }
    setBusy(true);
    message.textContent = t('viewEdit.saving');
    let result;
    try {
      result = await api('/api/views/manage', body);
    } catch (error) {
      setBusy(false);
      if (!dialog.open) return;
      if (error.code === 'name_conflict') {
        showError('viewEdit.taken');
        input.focus();
      } else if (error.code === 'view_changed') {
        showError('viewEdit.changed');
        $('view-reload').hidden = false;
        submit.disabled = true;
      } else showError(error.code === 'unsafe_view' ? 'views.checkCredentials'
        : error.status === 400 ? 'viewEdit.invalid' : 'views.fileUnavailable');
      return;
    }
    setBusy(false);
    const saved = result.view;
    const views = resultState.views.slice();
    const at = views.findIndex(item => item.id === (result.removed || saved.id));
    if (result.removed) {
      if (at >= 0) views.splice(at, 1);
    } else if (at < 0) views.push(saved);
    else views[at] = saved;
    const updatesTable = body.op === 'create' || body.op === 'update';
    renderSavedViews(views, updatesTable ? saved.id : undefined);
    toast(result.removed ? t('results.viewDeleted') : t('results.viewSaved', {name:saved.name}));
    if (!dialog.open) return;
    if (body.op === 'create') { dialog.close(); return; }
    await refresh(result.removed || body.op === 'update' ? '' : saved.id);
    if (dialog.open && !message.textContent) message.textContent = t('viewEdit.savedChanges');
  }

  submit.onclick = save;
  select.onchange = () => applySavedView(resultState.views.find(item => item.id === select.value));
  $('save-view').onclick = () => showDetails(null, 'create');
  $('manage-views').onclick = () => {
    if (busy || dialog.open) return;
    search.value = '';
    page = 0;
    dialog.showModal();
    return refresh();
  };
  $('view-apply').onclick = () => {
    if (!current || current.unavailable) return;
    const view = current;
    const updated = resultState.views.slice();
    const at = updated.findIndex(item => item.id === view.id);
    if (at < 0) updated.push(view);
    else updated[at] = view;
    renderSavedViews(updated, view.id);
    dialog.close();
    applySavedView(view);
  };
  $('view-back').onclick = browse;
  for (const op of ['rename','duplicate','update','delete']) {
    $(op === 'delete' ? 'delete-view' : 'view-' + op).onclick = () => showDetails(current, op);
  }
  input.oninput = () => { if (!busy) submit.disabled = !$('view-reload').hidden || !input.value.trim(); };
  $('view-cancel').onclick = () => {
    if (current) showDetails(current);
    else dialog.close();
  };
  $('view-refresh').onclick = () => refresh();
  $('view-reload').onclick = () => refresh(current?.id);
  $('view-prev').onclick = () => { page--; renderList(); };
  $('view-next').onclick = () => { page++; renderList(); };
  search.oninput = () => { page = 0; renderList(); };
  $('view-close').onclick = () => { if (!busy) dialog.close(); };
  dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++request;
    rows = [];
    snapshot = current = null;
    search.value = input.value = list.innerHTML = $('view-preview').innerHTML = '';
    $('view-name').textContent = message.textContent = '';
    search.disabled = $('view-refresh').disabled = false;
  });
}

// ---------------------------------------------------------------------------
// Connection path
// ---------------------------------------------------------------------------
function splitGatewayAddress(address) {
  // The listener may sit on an IPv6 literal, so the host is the part before the
  // last colon with the brackets removed, exactly like the Telegram link does.
  const raw = String(address || '');
  const separator = raw.lastIndexOf(':');
  if (separator <= 0) return {host: raw, port: ''};
  let host = raw.slice(0, separator);
  const port = raw.slice(separator + 1);
  if (host.startsWith('[') && host.endsWith(']')) host = host.slice(1, -1);
  return {host, port};
}

// A recipe that names 127.0.0.1:8899 is wrong the moment --gateway-port picks
// another port, and it is copied verbatim into a terminal.  Both recipes and
// their copy buttons are built from the live listener instead.
function renderGatewayRecipes(parts) {
  const placeholder = '127.0.0.1';
  const host = parts ? (parts.host.includes(':') ? `[${parts.host}]` : parts.host) : placeholder;
  const port = parts ? parts.port : '8899';
  const endpoint = `${host}:${port}`;
  const curl = `# SOCKS5 rotation\ncurl -x socks5h://${endpoint} https://api.ipify.org\n\n`
    + `# HTTP rotation\ncurl -x http://${endpoint} https://api.ipify.org`;
  const python = 'import httpx\n\n'
    + `with httpx.Client(proxy="socks5://${endpoint}") as client:\n`
    + '    response = client.get("https://api.ipify.org")\n'
    + '    print("Rotated IP:", response.text)';
  const curlCode = $('gw-curl-code');
  setTextOnce(curlCode, curl);
  const pythonCode = $('gw-python-code');
  setTextOnce(pythonCode, python);
  const curlCopy = $('gw-copy-curl');
  if (curlCopy) curlCopy.dataset.copyText = `curl -x socks5h://${endpoint} https://api.ipify.org`;
  const pythonCopy = $('gw-copy-python');
  if (pythonCopy) {
    pythonCopy.dataset.copyText = `import httpx\nwith httpx.Client(proxy="socks5://${endpoint}") as client:\n`
      + '    print(client.get("https://api.ipify.org").text)';
  }
}

// The status poll runs every second, so the recipe is only written when the
// address actually changed; otherwise a text selection in the snippet would be
// wiped out under the user's cursor.
function setTextOnce(node, value) {
  if (node && node.textContent !== value) node.textContent = value;
}

function renderConnectPath(value) {
  const gateway = value && value.gateway;
  const binding = (gateway && gateway.binding) || {};
  const online = Boolean(gateway && gateway.address);
  const poolBox = $('connect-pool');
  if (poolBox) {
    poolBox.textContent = online
      ? `${gateway.address} · ${fmt(gateway.proxies || 0)}`
      : (lang === 'ru' ? 'ротирующий прокси выключен' : 'rotating proxy is off');
  }
  // Step 3 states the fields this listener really has.  A hard-coded port is a
  // promise the run may not keep (--gateway-port can pick another one), and
  // F17 asks for exact fields, not a plausible example.
  const parts = online ? splitGatewayAddress(gateway.address) : {host: '', port: ''};
  const clientHint = $('connect-client-hint');
  if (clientHint) {
    clientHint.textContent = online
      ? t('connect.clientLine', {address: gateway.address})
      : t('connect.gatewayOff');
  }
  const hostBox = $('connect-host');
  if (hostBox) hostBox.textContent = parts.host || '—';
  const portBox = $('connect-port');
  if (portBox) portBox.textContent = parts.port || '—';
  const protocolBox = $('connect-protocol');
  if (protocolBox) protocolBox.textContent = online ? t('connect.protocols') : '—';
  // The browser tab repeats the same three fields, and the two script recipes
  // are only useful if they carry the address the listener really uses.
  const browserHost = $('gw-browser-host');
  if (browserHost) browserHost.textContent = parts.host || '—';
  const browserPort = $('gw-browser-port');
  if (browserPort) browserPort.textContent = parts.port || '—';
  const browserProtocol = $('gw-browser-protocol');
  if (browserProtocol) browserProtocol.textContent = online ? t('connect.protocols') : '—';
  renderGatewayRecipes(online ? parts : null);
  for (const kind of ['pac', 'clash']) {
    const button = $('gw-local-' + kind);
    if (!button) continue;
    const available = online && !gateway.lan && gateway.listen_host === '127.0.0.1' &&
      parts.host === '127.0.0.1' && Number(parts.port) > 0;
    button.disabled = !available;
    button.onclick = !available ? null : async () => {
      const expected = gateway.address;
      try {
        const profile = await api('/api/gateway/profile', {kind, port:Number(parts.port)});
        if (state.gateway?.address !== expected || state.gateway.lan ||
            typeof profile.text !== 'string') throw new Error();
        const pac = kind === 'pac';
        await saveAsFallback(new Blob([profile.text], {
          type:pac ? 'application/x-ns-proxy-autoconfig' : 'application/yaml'
        }), pac ? 'gateway.pac' : 'gateway.yaml');
      } catch {
        toast(t('error.fileNotReady'), true);
      }
    };
  }
  const generation = $('connect-generation');
  if (generation) {
    const shown = [];
    if (binding.generation) shown.push(String(binding.generation).replace(/^\.generation-/, '').slice(0, 12));
    if (binding.state) shown.push(binding.state);
    // ``state_detail`` is a machine value; the page says the reason in words
    // and keeps the code beside it.  Defect 3: "nothing
    // matched" and "everything expired" must not read the same.
    if (binding.state_detail) {
      const label = binding.state_detail_label;
      shown.push(label ? `${label} (${binding.state_detail})` : binding.state_detail);
    }
    if (binding.available !== undefined) shown.push(lang === 'ru' ? `доступно ${binding.available}` : `${binding.available} available`);
    generation.textContent = shown.length ? shown.join(' · ') : '—';
  }
  const lan = $('connect-lan');
  if (lan && gateway) {
    // The socket address and the published address are two different facts
    // under `--lan`: the listener takes the wildcard (or one chosen adapter)
    // while the printed address stays the one a phone should dial.  Showing
    // only the requested host made a LAN listener look local.
    const listen = gateway.listen_host || gateway.bind_host;
    lan.textContent = gateway.mobile_ready
      ? t('connect.lanOn', {host: listen, published: parts.host || gateway.address})
      : (gateway.lan ? t('connect.lanNoToken', {host: listen}) : t('connect.lanOptIn'));
    lan.classList.toggle('warn', Boolean(gateway.mobile_ready));
  }
  const note = $('connect-probe-note');
  if (note) note.textContent = (gateway && gateway.probe_note) || t('connect.probeNote');
  const hint = $('connect-disconnect-hint');
  const gwButton = $('connect-disconnect');
  if (gwButton) {
    gwButton.textContent = online ? t('connect.stopGateway') : t('connect.startGateway');
    gwButton.classList.toggle('danger', online);
    gwButton.classList.toggle('primary', !online);
  }
  if (hint) hint.textContent = (gateway && gateway.disconnect_hint) || t('connect.disconnectText');
}

async function startGateway() {
  const button = $('connect-disconnect');
  if (button) {
    if (!button.dataset.busyLabel) button.dataset.busyLabel = button.textContent;
    button.textContent = t('common.busy');
    button.disabled = true;
  }
  try {
    await api('/api/gateway/start', {});
    toast(t('connect.gatewayStarted'));
    poll();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) {
      if (button.dataset.busyLabel) { button.textContent = button.dataset.busyLabel; delete button.dataset.busyLabel; }
      button.disabled = false;
    }
  }
}

async function stopGateway() {
  const button = $('connect-disconnect');
  if (button) button.disabled = true;
  try {
    if (!(state && state.gateway && state.gateway.address)) {
      toast(t('gateway.offline'), true);
      return;
    }
    await api('/api/gateway/stop', {});
    toast(t('connect.gatewayStopped'));
    poll();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

function setupResultList() {
  loadColumns();
  document.querySelectorAll('#results-view-tabs [data-view]').forEach(button => {
    button.onclick = () => {
      resultState.view = button.dataset.view;
      offset = 0;
      loadResults();
    };
  });
  const scope = $('results-scope-select');
  if (scope) {
    scope.onchange = () => { resultState.scope = scope.value; updateSelectionUI(); };
  }
  if ($('bulk-tag-input')) $('bulk-tag-input').onkeydown = event => {
    if (event.key === 'Enter') { event.preventDefault(); bulkAction('tag'); }
  };
  if ($('bulk-note-input')) $('bulk-note-input').onkeydown = event => {
    if (event.key === 'Enter') { event.preventDefault(); bulkAction('note'); }
  };
  const bulk = {copy: 'bulk-copy', export: 'bulk-export', recheck: 'bulk-recheck', tag: 'bulk-tag', note: 'bulk-note',
    favorite: 'bulk-favorite', unfavorite: 'bulk-unfavorite', untag: 'bulk-untag', exclude: 'bulk-exclude', include: 'bulk-include'};
  for (const [op, id] of Object.entries(bulk)) {
    const button = $(id);
    if (!button) continue;
    button.onclick = () => bulkAction(op, {button});
  }
  const allMatching = $('select-all-matching');
  if (allMatching) allMatching.onclick = () => {
    resultState.scope = 'all_matching';
    const scopeSelect = $('results-scope-select');
    if (scopeSelect) scopeSelect.value = 'all_matching';
    updateSelectionUI();
    toast(t('results.selectAllMatching') + ': ' + fmt((resultData && resultData.total) || 0));
  };
  const matrix = $('open-matrix');
  if (matrix) matrix.onclick = loadMatrix;
  if ($('matrix-issues')) $('matrix-issues').onchange = () => {
    if (!resultBusy && resultData?.matrix) renderMatrix(resultData);
  };
  const closeMatrix = $('matrix-close');
  if (closeMatrix) closeMatrix.onclick = () => {
    $('matrix-panel').classList.add('hidden');
    $('matrix-body').onclick = null;
    $('matrix-body').textContent = '';
  };
  if ($('ranking-open')) $('ranking-open').onclick = () => openRanking(resultData);
  setupViewManager();
  const columnsToggle = $('columns-toggle');
  const columnsMenu = $('columns-menu');
  if (columnsToggle && columnsMenu) {
    renderColumnsMenu();
    function showColumns(open) {
      columnsMenu.classList.toggle('hidden', !open);
      columnsToggle.setAttribute('aria-expanded', String(open));
    }
    columnsToggle.onclick = () => showColumns(columnsMenu.classList.contains('hidden'));
    const wrap = columnsToggle.closest('.columns-wrap');
    wrap.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !columnsMenu.classList.contains('hidden')) {
        showColumns(false);
        columnsToggle.focus();
      }
    });
    document.addEventListener('click', event => {
      if (!columnsMenu.classList.contains('hidden') && !wrap.contains(event.target)) showColumns(false);
    });
  }
  const disconnect = $('connect-disconnect');
  if (disconnect) {
    disconnect.onclick = () => {
      if (state && state.gateway && state.gateway.address) stopGateway();
      else startGateway();
    };
  }
}

function renderTheme() {
  const dark = document.documentElement.dataset.theme === 'dark';
  const themeBtn = $('theme-toggle');
  if (themeBtn) {
    themeBtn.textContent = dark ? t('theme.light') : t('theme.dark');
    themeBtn.title = dark ? t('theme.toLight') : t('theme.toDark');
  }
}
const themeBtn = $('theme-toggle');
if (themeBtn) {
  themeBtn.onclick = () => {
    const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    const rootEl = document.documentElement;
    rootEl.classList.add('theme-anim');
    clearTimeout(rootEl._themeAnimTimer);
    rootEl._themeAnimTimer = setTimeout(() => rootEl.classList.remove('theme-anim'), 360);
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('proxy-workbench-theme', theme); } catch {}
    renderTheme();
  };
}

function renderLang() {
  document.documentElement.lang = lang;
  applyI18n();
  const shortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘K' : 'Ctrl+K';
  $('tool-finder-shortcut').textContent = shortcut;
  $('open-tool-finder').title = t('finder.shortcut', {shortcut});
  renderLocalBackups();
  const langBtn = $('lang-toggle');
  if (langBtn) {
    langBtn.textContent = String(lang).toUpperCase();
    langBtn.setAttribute('aria-label', langBtn.textContent + ' · ' + t('lang.currentName'));
    langBtn.title = t('lang.currentName');
  }
  const sidebarLabel = $('sidebar-lang-label');
  if (sidebarLabel) {
    sidebarLabel.textContent = t('lang.currentName');
  }
  const pageLabel = $('page-label');
  if (pageLabel) {
    pageLabel.textContent = t('nav.' + currentTab) || currentTab;
  }
  renderTheme();
  updateIdentity();
  updateSourceCount();
  updateCodeEditors();
  // The connection path fills its own fields from the live listener, so a
  // language switch has to repaint them after applyI18n() restored the keys.
  if (typeof renderConnectPath === 'function') renderConnectPath(state);
  if (catalogData && typeof renderCatalog === 'function') renderCatalog(catalogData);
  if (serviceCatalogState.view && typeof renderServiceCatalog === 'function') {
    renderServiceCatalog(serviceCatalogState.view);
  }
  if (collectionsState.items.length && typeof renderCollections === 'function') {
    renderCollections({collections: collectionsState.items, selected: collectionsState.selected});
  }
}
// Scenario presets with an explicit, complete field set.
//
// A scenario used to change only some fields, so the judge, the DNSBL zones,
// the strict flag and the anonymity minimum of the previous scenario survived
// the switch: the "Elite privacy" card could still measure YouTube.  Every
// scenario here declares every field it owns, and applying one first resets
// all of them to the application defaults.  Names state what is actually
// measured: a website response is a website response, not the whole service.
const SCENARIO_FIELDS = [
  ['protocol', 'all'], ['connect_timeout', 4], ['timeout', 8], ['prefilter', 512], ['workers', 128],
  ['watch', 0], ['min_anonymity', 'any'], ['request-profile', 'workbench'], ['fail_fast', true],
  ['speedtest-url', ''], ['judge-url', ''], ['dnsbl-zones', ''], ['dnsbl-enabled', false],
  ['strict-clean', false], ['min_success', 2/3], ['max_latency', 0], ['countries', '']
];

const SCENARIOS = [
  {
    id: 'telegram',
    version: 1,
    name: {en: 'Telegram web reachability', ru: 'Telegram: доступность веб-страницы'},
    note: {en: 'Checks the public web page, not calls or the app protocol.',
           ru: 'Проверяет публичную веб-страницу, а не звонки и не протокол приложения.'},
    targets: [{name: 'Telegram web', url: 'https://telegram.org/', method: 'GET', statuses: [200], contains: 'Telegram', headers: {}}],
    fields: {protocol: 'socks5', connect_timeout: 3, timeout: 6, 'speedtest-url': '', 'request-profile': 'workbench'}
  },
  {
    id: 'youtube',
    version: 1,
    name: {en: 'YouTube page load', ru: 'YouTube: загрузка страницы'},
    note: {en: 'Checks that the page answers, plus a separate download-size sample.',
           ru: 'Проверяет ответ страницы и отдельный замер скорости скачивания.'},
    targets: [{name: 'YouTube web', url: 'https://www.youtube.com/', method: 'GET', statuses: [200], contains: null, headers: {}}],
    fields: {protocol: 'all', connect_timeout: 4, timeout: 10, 'speedtest-url': 'https://speed.cloudflare.com/__down?bytes=5000000', 'request-profile': 'workbench'}
  },
  {
    id: 'anon',
    version: 1,
    name: {en: 'Anonymity screening', ru: 'Анонимность: отбор'},
    note: {en: 'Screens the exit address for a judge verdict and DNSBL listings.',
           ru: 'Проверяет внешний адрес на judge и списки DNSBL.'},
    targets: [{name: 'Anonymity check', url: 'https://www.wikipedia.org/', method: 'GET', statuses: [200], contains: null, headers: {}}],
    fields: {protocol: 'socks5', 'judge-url': 'http://azenv.net/', 'dnsbl-zones': 'zen.spamhaus.org\nbl.spamcop.net',
             'dnsbl-enabled': true, 'strict-clean': true, min_anonymity: 'elite', 'speedtest-url': '',
             'request-profile': 'workbench'}
  },
  {
    id: 'scrape',
    version: 1,
    name: {en: 'High-throughput sweep', ru: 'Массовый обход'},
    note: {en: 'Many workers and a short timeout for big lists; no anonymity or speed test.',
           ru: 'Много потоков и короткий таймаут для больших списков; без анонимности и скорости.'},
    targets: [{name: 'Website response', url: 'https://www.wikipedia.org/', method: 'GET', statuses: [200], contains: null, headers: {}}],
    fields: {workers: 256, connect_timeout: 2, timeout: 5, prefilter: 1024, watch: 60,
             'request-profile': 'minimal', 'speedtest-url': '', min_anonymity: 'any'}
  },
  {
    id: 'custom',
    version: 1,
    name: {en: 'Custom', ru: 'Свой сценарий'},
    note: {en: 'Keeps everything as it is.', ru: 'Оставляет всё как есть.'},
    targets: null,
    fields: {}
  }
];

function scenarioById(id) {
  return SCENARIOS.find(item => item.id === id) || SCENARIOS[SCENARIOS.length - 1];
}

function resetScenarioFields() {
  for (const [id, value] of SCENARIO_FIELDS) {
    const el = $(id);
    if (!el) continue;
    if (typeof value === 'boolean') el.checked = value;
    else el.value = String(value);
  }
  if ($('dnsbl-fields') && $('dnsbl-enabled')) $('dnsbl-fields').classList.toggle('hidden', !$('dnsbl-enabled').checked);
}

function setupEnhancedListeners() {
  if ($('speedtest-budget')) {
    for (const id of ['speedtest-url', 'speedtest-bytes', 'speedtest-timeout', 'use_sources', 'proxies', 'collection-scope', 'timeout']) {
      $(id)?.addEventListener('input', updateSpeedBudget);
    }
    document.addEventListener('pwb:language', updateSpeedBudget);
    document.addEventListener('pwb:collection', updateSpeedBudget);
    updateSpeedBudget();
  }
  // Select All Proxies
  const selectAll = $('select-all-proxies');
  if (selectAll) selectAll.onchange = () => selectMeasurements(resultData,selectAll.checked);

  // Floating Selection Bar Actions
  const btnCopySel = $('action-copy-selected');
  if (btnCopySel) {
    btnCopySel.onclick = async () => {
      if (!selectedProxies.size) return;
      try {
        await navigator.clipboard.writeText(Array.from(selectedProxies).join('\n') + '\n');
        markCopied(btnCopySel, '<span class="btn-icon">✓</span> <span>' + esc(t('results.copied') || 'Copied!') + '</span>');
        toast(t('toast.copied', {count: fmt(selectedProxies.size)}));
      } catch {
        toast(t('toast.copyFailed'), true);
      }
    };
  }

  const btnExportSel = $('action-export-selected');
  if (btnExportSel) {
    btnExportSel.onclick = () => {
      if (!selectedProxies.size || state.running) return;
      // The same server-side action as the scope-aware bar, with the scope
      // digest check, so an export can never be applied to a stale selection.
      bulkAction('export', {scope: 'selected'});
    };
  }

  const btnBanSel = $('action-ban-selected');
  if (btnBanSel) {
    btnBanSel.onclick = async () => {
      if (!selectedProxies.size) return;
      if (!confirm(t('confirm.denylist', {count:fmt(selectedProxies.size)}))) return;
      btnBanSel.disabled = true;
      try {
        const res = await api('/api/denylist/add', {proxies:Array.from(selectedProxies)});
        const added = Array.isArray(res.added) ? res.added : [];
        toast(t('toast.banned', {count:fmt(res.count ?? added.length)}));
        selectedProxies.clear();
        updateSelectionUI();
        if ($('denylist') && added.length) {
          const cur = $('denylist').value.trim();
          $('denylist').value = cur ? cur + '\n' + added.join('\n') : added.join('\n');
          updateLineCounts();
        }
        loadResults();
      } catch (err) {
        toast(err.message, true);
      } finally {
        btnBanSel.disabled = false;
      }
    };
  }

  const btnClearSel = $('action-clear-selection');
  if (btnClearSel) {
    btnClearSel.onclick = () => {
      selectedProxies.clear();
      updateSelectionUI();
    };
  }

  // Filter Chips in Results
  document.querySelectorAll('#results-filter-chips .filter-chip').forEach(chip => {
    if (!chip) return;
    chip.onclick = () => {
      document.querySelectorAll('#results-filter-chips .filter-chip').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      const f = chip.dataset.filter;
      if (isAttemptFilter(f)) {
        resultState.view = 'all';
      } else if (f === 'all') {
        if ($('result-protocol')) $('result-protocol').value = 'all';
        if ($('result-anon')) $('result-anon').value = 'any';
        if ($('result-max-latency')) $('result-max-latency').value = 0;
        if ($('result-sort')) $('result-sort').value = 'recommended';
      } else if (f === 'fast') {
        if ($('result-max-latency')) $('result-max-latency').value = 300;
        if ($('result-sort')) $('result-sort').value = 'speed';
      } else if (f === 'socks5') {
        if ($('result-protocol')) $('result-protocol').value = 'socks5';
      } else if (f === 'http') {
        if ($('result-protocol')) $('result-protocol').value = 'all';
      } else if (f === 'elite') {
        if ($('result-anon')) $('result-anon').value = 'elite';
      } else if (f === 'clean') {
        if ($('result-sort')) $('result-sort').value = 'quality';
      } else if (f === 'speed') {
        if ($('result-sort')) $('result-sort').value = 'bandwidth';
      }
      offset = 0;
      loadResults();
    };
  });

  function setScenarioTargets(targets) {
    const container = $('targets');
    if (!container) return;
    container.replaceChildren();
    targets.forEach(addTarget);
    syncQuickServiceChips();
  }

  // Quick Scenarios in Scan tab
  function highlightChangedInputs(inputs) {
    inputs.forEach(el => {
      if (!el) return;
      el.classList.remove('field-changed-highlight');
      void el.offsetWidth;
      el.classList.add('field-changed-highlight');
      setTimeout(() => {
        if (el) el.classList.remove('field-changed-highlight');
      }, 1500);
    });
  }

  function setVal(id, val) {
    const el = $(id);
    if (!el) return;
    if (typeof val === 'boolean') {
      el.checked = val;
    } else {
      el.value = String(val);
    }
  }

  function setScenarioValues(fields, changed) {
    for (const [id, value] of Object.entries(fields || {})) {
      setVal(id, value);
      const el = $(id);
      if (!el) continue;
      if (el.tagName === 'SELECT' && el.selectedIndex < 0) {
        // An unknown value is never silently dropped: the closest option wins.
        const closest = Array.from(el.options).find(option => option.value !== '');
        if (closest) el.value = closest.value;
      }
      changed.push(el);
    }
  }

  document.querySelectorAll('.scenario-card').forEach(card => {
    card.onclick = () => {
      document.querySelectorAll('.scenario-card').forEach(c => c.classList.remove('active'));
      card.classList.add('active');
      const scenario = scenarioById(card.dataset.scenario);
      const changed = [];
      if (scenario.targets) {
        setScenarioTargets(scenario.targets);
      } else {
        // Custom keeps the user's own services and parameters untouched.
      }
      if (scenario.id !== 'custom') {
        // Reset first: a scenario must not inherit the previous one.
        resetScenarioFields();
        setScenarioValues(scenario.fields, changed);
        if (scenario.id === 'anon') {
          setVal('judge-url', 'http://azenv.net/');
          setVal('dnsbl-zones', 'zen.spamhaus.org\nbl.spamcop.net');
        }
      }
      highlightChangedInputs(changed);
      updateSpeedBudget();
      syncScanToResults();
      syncAllPresetChips();
      updateIdentity();
      const note = $('scenario-note');
      if (note) {
        const text = lang === 'ru' ? scenario.note.ru : scenario.note.en;
        // R17: a preset states which version of its definition is in effect.
        note.textContent = `${text} · ${t('scenario.version', {number: scenario.version || 1})}`;
      }
      const toastMsg = scenario.id === 'custom'
        ? t('scenario.customUnchanged')
        : t('scenario.applied');
      toast(toastMsg);
    };
    card.setAttribute('role', 'button');
    card.tabIndex = 0;
    card.onkeydown = event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        card.click();
      }
    };
  });

  document.querySelectorAll('[data-copy-text]').forEach(button => {
    if (!button) return;
    button.onclick = async () => {
      try {
        await navigator.clipboard.writeText(button.dataset.copyText || '');
        markCopied(button);
        toast(t('toast.copied', {count:fmt(1)}));
      } catch {
        toast(t('toast.copyFailed'), true);
      }
    };
  });

  // Gateway screen tabs
  document.querySelectorAll('.gw-tab-btn').forEach(btn => {
    if (!btn) return;
    btn.onclick = () => {
      document.querySelectorAll('.gw-tab-btn').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.gw-tab-content').forEach(c => c.classList.remove('active'));
      btn.classList.add('active');
      const tab = btn.dataset.gwTab;
      const target = $('gw-tab-' + tab);
      if (target) target.classList.add('active');
    };
  });

  // Mobile Hub config copy
  async function copyConfigDownload(filename, button) {
    try {
      const res = await guiFetch('/api/download/' + filename);
      if (res.ok) {
        const text = await res.text();
        await navigator.clipboard.writeText(text);
        if (button) markCopied(button);
        toast(t('toast.copied', {count: 1}));
        return;
      }
      let detail = '';
      try { const err = await res.json(); if (err && err.error) detail = serverText(err.error); } catch {}
      toast(detail || t('error.fileNotReady'), true);
      return;
    } catch {}
    toast(t('error.fileNotReady'), true);
  }

  if ($('btn-copy-singbox')) $('btn-copy-singbox').onclick = () => copyConfigDownload('singbox.json', $('btn-copy-singbox'));
  if ($('btn-copy-clash')) $('btn-copy-clash').onclick = () => copyConfigDownload('clash.yaml', $('btn-copy-clash'));
  document.querySelectorAll('[data-copy-config]').forEach(node => {
    node.onclick = () => copyConfigDownload(node.dataset.copyConfig, node);
  });

  // Re-bind tabs & go buttons in case DOM was refreshed
  document.querySelectorAll('[data-tab]').forEach(node => {
    node.onclick = () => showTab(node.dataset.tab);
  });
  document.querySelectorAll('[data-go]').forEach(node => {
    node.onclick = () => showTab(node.dataset.go);
  });
}

bindLangMenu();

// --- Source catalog -------------------------------------------------------
const CATALOG_PAGE = 50;
const ACCESS_GROUPS = ['public_free', 'permanent_free_quota', 'free_with_key', 'trial', 'paid',
                       'own_infrastructure', 'snapshot_unavailable', 'unknown'];
// The five support statuses of a catalog record, in the words F13 uses.  A
// record is either readable as a proxy list, or it is not: `supported`,
// `needs-auth`, `needs-adapter`, `unsupported`, `experimental`.  Paid and
// trial providers are visible under `needs-auth` and are never collected.
const SUPPORT_STATUSES = ['supported', 'needs-auth', 'needs-adapter', 'unsupported', 'experimental'];
const SOURCE_FORMATS = ['http', 'https', 'socks4', 'socks5', 'socks5h', 'auto', 'text', 'geonode',
                        'http-fields', 'line', 'json-records', 'fields', 'page-json', 'html-table'];
let catalogData = null;
let catalogLimit = CATALOG_PAGE;
let catalogDetailId = null;
let catalogTimer = null;

const catalogFilters = () => ({
  q: $('catalog-q') ? $('catalog-q').value.trim() : '',
  state: $('catalog-state') ? $('catalog-state').value : '',
  category: $('catalog-category') ? $('catalog-category').value : '',
  protocol: $('catalog-protocol') ? $('catalog-protocol').value : '',
  format: $('catalog-format') ? $('catalog-format').value : '',
  access: $('catalog-access') ? $('catalog-access').value : '',
  support: $('catalog-support') ? $('catalog-support').value : '',
  set: $('catalog-set-filter') ? $('catalog-set-filter').value : ''
});

function catalogQuery(extra={}) {
  const params = new URLSearchParams();
  const filters = {...catalogFilters(), ...extra};
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  params.set('limit', String(catalogLimit));
  return params.toString();
}

function fillCatalogSelect(id, values, labelOf) {
  const node = $(id);
  if (!node || node.dataset.filled === String(values.length)) return;
  const current = node.value;
  const all = node.querySelector('option[value=""]');
  node.innerHTML = '';
  if (all) node.appendChild(all);
  for (const value of values) {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = labelOf ? labelOf(value) : value;
    node.appendChild(option);
  }
  node.value = values.includes(current) ? current : '';
  node.dataset.filled = String(values.length);
}

function renderCatalogFacets(view) {
  const facet = value => Object.keys(value || {});
  fillCatalogSelect('catalog-category', facet((view && view.facets && view.facets.categories) || {}).sort());
  fillCatalogSelect('catalog-protocol', ['http', 'https', 'socks4', 'socks5']);
  fillCatalogSelect('catalog-format', facet((view && view.facets && view.facets.formats) || {}).sort());
  fillCatalogSelect('catalog-access', ACCESS_GROUPS.filter(group => (view && view.facets && view.facets.access_groups || {})[group]),
                    group => t(`cat.group.${group}`));
  fillCatalogSelect('catalog-set-filter', (view && view.sets || []).map(item => item.id), item => {
    const set = (view && view.sets || []).find(entry => entry.id === item);
    return set ? `${set.id} (${set.members})` : item;
  });
  // The support counts come from the server (`App.support_facets`) so the
  // number next to a status is the number of records that really carry it.
  fillCatalogSelect('catalog-support', SUPPORT_STATUSES.filter(
      status => (view && view.supports || {})[status]),
    status => `${t(`cat.support.${status}`)} (${(view && view.supports || {})[status]})`);
  const states = (view && view.facets && view.facets.states) || {};
  const node = $('catalog-state');
  if (!node) return;
  const wanted = Object.keys(states).filter(value => states[value]).sort();
  if (node.dataset.filled !== String(wanted.join(','))) {
    const current = node.value;
    const all = node.querySelector('option[value=""]');
    node.innerHTML = '';
    if (all) node.appendChild(all);
    for (const value of wanted) {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = `${t(`cat.state.${value}`)} (${states[value]})`;
      node.appendChild(option);
    }
    node.value = wanted.includes(current) ? current : '';
    node.dataset.filled = String(wanted.join(','));
  }
}

function renderCatalogSets(view) {
  const container = $('catalog-sets');
  if (!container) return;
  container.innerHTML = (view.sets || []).map(item => `
    <div class="catalog-set${item.applied ? ' applied' : ''}">
      <div class="catalog-set-main">
        <strong>${esc(item.id)}</strong>
        <span class="catalog-set-name">${esc(item.name)}</span>
        <span class="badge subtle">${esc(t('cat.setMembers', {count: fmt(item.members)}))}</span>
        ${item.applied ? `<span class="badge success">${esc(t('cat.choice.selected'))}</span>` : ''}
      </div>
      <div class="catalog-set-meta">
        ${item.new_members && item.new_members.length ? `<span class="badge warn">${esc(t('cat.setNew', {count: fmt(item.new_members.length)}))}</span>` : ''}
        <button class="button light" data-catalog-set="${esc(item.id)}" data-i18n="cat.applySet">${esc(t('cat.applySet'))}</button>
      </div>
    </div>`).join('');
  container.querySelectorAll('[data-catalog-set]').forEach(button => {
    button.onclick = () => catalogAction('/api/sources/set', {set: button.dataset.catalogSet}, null, 'toast.cat.set');
  });
}

function renderCatalogGroups(view) {
  const container = $('catalog-groups');
  if (!container) return;
  container.innerHTML = (view.access_groups || []).map(group => `
    <button class="catalog-group" data-catalog-access="${esc(group.id)}" title="${esc(group.checked_at || '')}">
      <span class="catalog-group-name">${esc(t(`cat.group.${group.id}`))}</span>
      <span class="catalog-group-count">${fmt(group.count)}</span>
      ${group.checked_at ? `<span class="catalog-group-date">${esc(group.checked_at.slice(0, 10))}</span>` : ''}
    </button>`).join('');
  container.querySelectorAll('[data-catalog-access]').forEach(button => {
    button.onclick = () => {
      const accessSel = $('catalog-access');
      if (accessSel) {
        accessSel.value = accessSel.value === button.dataset.catalogAccess ? '' : button.dataset.catalogAccess;
        renderLang();
        reloadCatalog();
      }
    };
  });
}

function relativeAge(seconds) {
  if (seconds === null || seconds === undefined) return '';
  if (seconds < 60) return `${seconds} s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h`;
  return `${Math.floor(seconds / 86400)} d`;
}

function supportBadge(row) {
  const status = String((row && row.support) || '').replace(/_/g, '-');
  const cls = status === 'supported' ? 'pass' : status === 'experimental' ? 'warn' : 'subtle';
  return `<span class="badge ${cls}" title="${esc(t('cat.supportHint'))}">${esc(t(`cat.support.${status}`))}</span>`;
}

function runtimeCell(runtime) {
  if (!runtime || !runtime.observed_at) {
    return runtime && runtime.error
      ? `<span class="catalog-err" title="${esc(runtime.error)}">${esc(runtime.error)}</span>`
      : '<span class="text-muted">—</span>';
  }
  const parts = [
    `<span title="${esc(t('cat.accepted'))}">${esc(t('cat.accepted'))} ${fmt(runtime.accepted)}</span>`,
    `<span title="${esc(t('cat.rejected'))}">${esc(t('cat.rejected'))} ${fmt(runtime.rejected)}</span>`,
    `<span title="${esc(t('cat.recognized'))}">${esc(t('cat.recognized'))} ${fmt(runtime.recognized)}</span>`
  ];
  const contribution = runtime.contribution;
  if (contribution && contribution.accepted) {
    parts.push(`<span class="text-muted" title="${esc(t('cat.newUnique'))}">${esc(t('cat.newUnique'))}: ${fmt(contribution.exclusive)}</span>`);
  }
  if (runtime.checked_by_app !== null && runtime.checked_by_app !== undefined) {
    parts.push(`<span class="text-muted" title="${esc(t('cat.checkedByApp'))}">${esc(t('cat.checkedByApp'))} ${fmt(runtime.checked_by_app)}, ${esc(t('cat.passedProfile'))} ${fmt(runtime.passed_profile)}</span>`);
  }
  if (runtime.cache_state && runtime.cache_state !== 'none') parts.push(`<span class="badge subtle">${esc(runtime.cache_state)}</span>`);
  if (runtime.error) parts.push(`<span class="catalog-err" title="${esc(t('cat.error'))}">${esc(runtime.error)}</span>`);
  if (runtime.quarantine_until) parts.push(`<span class="badge warn">${esc(t('cat.quarantineUntil'))} ${esc(new Date(runtime.quarantine_until * 1000).toLocaleString())}</span>`);
  return parts.join(' ');
}

// What the last download actually was: 200, 304, 429, partial, empty.  The
// four are not the same thing and a user reading "checked" alone cannot tell
// a 304 (a saved answer, nothing new) from a 429 (refused, try later) or from
// a partial read (kept what it got).  So the HTTP state, the validators the
// server sent and the last good body are each on their own line.
function transportCell(runtime) {
  if (!runtime || (!runtime.observed_at && !runtime.last_attempt_at)) {
    return '<span class="text-muted">—</span>';
  }
  const parts = [];
  const http = runtime.http_state || 'not_run';
  const status = runtime.status;
  // `source_management.FETCH_STATES` names the outcomes: a 2xx with a body is
  // the only one that produced data, a 304 kept the saved answer, and a 429 /
  // timeout / error / redirect block all refused without producing one.
  const tone = http === 'http_2xx_nonempty' ? 'pass'
    : ['http_429', 'timeout', 'http_error', 'blocked_destination', 'redirect_blocked'].includes(http) ? 'warn'
    : 'subtle';
  parts.push(`<span class="badge ${tone}">${esc(http)}${status ? ' ' + esc(status) : ''}</span>`);
  if (runtime.partial) parts.push(`<span class="badge warn">${esc(t('cat.partial'))}</span>`);
  if (runtime.outcome) parts.push(`<span class="text-muted">${esc(runtime.outcome)}</span>`);
  if (runtime.state_etag) parts.push(`<span class="text-muted" title="ETag">ETag ${esc(String(runtime.state_etag).slice(0, 18))}</span>`);
  if (runtime.state_last_modified) parts.push(`<span class="text-muted" title="Last-Modified">LM ${esc(String(runtime.state_last_modified).slice(0, 24))}</span>`);
  if (runtime.last_304_at) parts.push(`<span class="text-muted" title="${esc(t('cat.last304'))}">304 ${esc(humanWhen(runtime.last_304_at))}</span>`);
  if (runtime.last_good_at) {
    parts.push(`<span class="text-muted" title="${esc(t('cat.lastGoodHint'))}">${esc(t('cat.lastGood'))}: ${
      esc(fmt(runtime.last_good_records || 0))} · ${esc(humanWhen(runtime.last_good_at))}</span>`);
  }
  if (runtime.backoff_until && runtime.backoff_until > Date.now() / 1000) {
    parts.push(`<span class="badge subtle">${esc(t('cat.backoff'))} ${esc(humanWhen(runtime.backoff_until))}</span>`);
  }
  return parts.join(' ');
}

function catalogRowHtml(row) {
  const runtime = row.runtime || {};
  const stateLabel = t(`cat.state.${row.state}`);
  const stateClass = ['failed', 'quarantined'].includes(row.state) ? 'fail'
    : ['stale'].includes(row.state) ? 'warn'
    : ['last_good', 'has_data'].includes(row.state) ? 'pass' : 'subtle';
  const choiceClass = row.selection_state === 'selected' ? 'pass' : row.selection_state === 'disabled' ? 'warn' : 'subtle';
  const accessNote = row.access_blocked_reason || row.not_proxy_source_reason || row.access_note;
  const age = runtime.last_good_age_seconds;
  return `<div class="catalog-row" data-source-id="${esc(row.id)}">
    <div class="catalog-cell catalog-cell-source">
      <button class="catalog-link" data-catalog-details="${esc(row.id)}">${esc(row.name)}</button>
      <div class="catalog-id">${esc(row.id)}</div>
      <div class="catalog-publisher">${esc(row.publisher.name || row.publisher.id || '—')} · ${esc(row.category)}</div>
      ${row.custom ? `<span class="badge subtle">${esc(t('cat.state.custom'))}</span>` : ''}
      ${row.retired ? `<div class="text-muted-warn">${esc(t('cat.retiredNote'))}</div>` : ''}
      ${(row.sets || []).length ? `<div class="catalog-sets-inline">${row.sets.map(set => `<span class="badge subtle">${esc(set)}</span>`).join('')}</div>` : ''}
    </div>
    <div class="catalog-cell catalog-cell-format">
      <span class="badge subtle">${esc(row.adapter)}</span>
      <div>${(row.formats || []).map(value => `<span class="badge subtle">${esc(value)}</span>`).join(' ')}</div>
      <div class="text-muted">${(row.protocols || []).map(value => `<span class="badge subtle">${esc(value)}</span>`).join(' ')}</div>
      <div class="text-muted" title="${esc(accessNote || '')}">${esc(accessNote ? accessNote.slice(0, 60) : '')}</div>
    </div>
    <div class="catalog-cell catalog-cell-access">
      <div title="${esc(t('cat.termsLink'))}">${esc(t(`cat.group.${row.access_group}`))}</div>
      <div class="text-muted">${esc(row.access)}</div>
      ${row.checked_at ? `<div class="text-muted">${esc(row.checked_at.slice(0, 10))}</div>` : ''}
      ${row.terms_url ? `<a class="catalog-terms" href="${esc(row.terms_url)}" target="_blank" rel="noopener">${esc(t('cat.termsLink'))}</a>` : ''}
    </div>
    <div class="catalog-cell catalog-cell-state">
      <span class="badge status-badge ${stateClass}" title="${esc(accessNote || '')}">${esc(stateLabel)}</span>
      <div>${supportBadge(row)}</div>
      <div class="text-muted">${esc(t('cat.age'))}: ${esc(age === null || age === undefined ? t('cat.ageNone') : relativeAge(age))}</div>
      ${!row.collectable ? `<div class="text-muted-warn">${esc(row.not_proxy_source_reason || row.access_blocked_reason || '')}</div>` : ''}
    </div>
    <div class="catalog-cell catalog-cell-data">${runtimeCell(runtime)}<div class="text-muted">${transportCell(runtime)}</div></div>
    <div class="catalog-cell catalog-cell-choice">
      <span class="badge ${choiceClass}">${esc(t(`cat.choice.${row.selection_state}`))}</span>
      <div class="catalog-actions">
        ${row.collectable ? `<button class="button chip" data-catalog-check="${esc(row.id)}" title="${esc(t('cat.action.check'))}">${esc(t('cat.action.check'))}</button>` : ''}
        ${row.selected ? (row.download_disabled
          ? `<button class="button chip" data-catalog-resume="${esc(row.id)}" title="${esc(t('cat.action.resume'))}">${esc(t('cat.action.resume'))}</button>`
          : `<button class="button chip" data-catalog-toggle="${esc(row.id)}" title="${esc(t('cat.action.pause'))}">${esc(t('cat.action.pause'))}</button>`)
          : `<button class="button chip" data-catalog-select="${esc(row.id)}" title="${esc(t('cat.action.include'))}">${esc(t('cat.action.include'))}</button>`}
        ${row.selected ? `<button class="button chip" data-catalog-remove="${esc(row.id)}" title="${esc(t('cat.action.remove'))}">${esc(t('cat.action.remove'))}</button>` : ''}
        ${row.runtime && row.runtime.error ? `<button class="button chip" data-catalog-recover="${esc(row.id)}" title="${esc(t('cat.action.recover'))}">↻</button>` : ''}
      </div>
    </div>
  </div>`;
}

function renderCatalog(view) {
  catalogData = view;
  const rev = $('catalog-revision');
  if (rev) rev.textContent = `${view.revision} · ${view.published_at ? String(view.published_at).slice(0, 10) : ''}`;
  renderCatalogFacets(view);
  renderCatalogSets(view);
  renderCatalogGroups(view);
  const rows = view.sources || [];
  const list = $('catalog-list');
  if (list) {
    list.innerHTML = rows.length
      ? rows.map(catalogRowHtml).join('')
      : `<p class="hint">${esc(t('cat.empty'))}</p>`;
  }
  const count = $('catalog-count');
  if (count) count.textContent = t('cat.shown', {shown: fmt(rows.length), total: fmt(view.total)});
  const more = $('catalog-more');
  if (more) more.classList.toggle('hidden', rows.length >= view.total);
  bindCatalogRows();
  if (catalogDetailId) loadCatalogDetail(catalogDetailId);
}

function bindCatalogRows() {
  const handlers = {
    'catalog-details': id => loadCatalogDetail(id),
    'catalog-check': id => previewSource(id),
    'catalog-toggle': id => catalogToggle(id, true),
    'catalog-resume': id => catalogToggle(id, false),
    'catalog-select': id => catalogSelect(id, true),
    'catalog-remove': id => catalogSelect(id, false),
    'catalog-recover': id => catalogAction('/api/sources/toggle', {id, disabled: false}, null, 'toast.cat.recovered'),
  };
  const list = $('catalog-list');
  if (!list) return;
  for (const [action, run] of Object.entries(handlers)) {
    list.querySelectorAll(`[data-${action}]`).forEach(button => {
      button.onclick = () => run(button.dataset[action.replace(/-([a-z])/g, (_, c) => c.toUpperCase())]);
    });
  }
}

async function reloadCatalog() {
  try {
    const list = $('catalog-list');
    if (!list) return;
    renderCatalog(await api('/api/source-catalog?' + catalogQuery()));
  } catch (error) {
    const list = $('catalog-list');
    if (list) list.innerHTML = `<p class="hint">${esc(error.message)}</p>`;
  }
}

function catalogToggle(id, disabled) {
  return catalogAction('/api/sources/toggle', {id, disabled}, null, disabled ? 'toast.cat.paused' : 'toast.cat.resumed');
}

function catalogSelect(id, selected) {
  return catalogAction('/api/sources/select', {id, selected}, null, selected ? 'toast.cat.saved' : 'toast.cat.removed');
}

async function catalogAction(path, body, message, toastKey) {
  try {
    const value = await api(path, body);
    if (value && value.settings) {
      settings = value.settings;
      if ($('sources')) $('sources').value = (settings.sources || []).join('\n');
      updateSourceCount();
      updateCodeEditors();
    }
    if (toastKey) toast(t(toastKey, {count: fmt((value && (value.members || [1]).length) || 1)}));
    else if (message) toast(message(value));
    await reloadCatalog();
  } catch (error) {
    toast(error.message, true);
  }
}

async function loadCatalogDetail(sourceId) {
  catalogDetailId = sourceId;
  const node = $('catalog-detail');
  if (!node) return;
  node.hidden = false;
  try {
    const row = await api('/api/source-catalog/' + encodeURIComponent(sourceId));
    const runtime = row.runtime || {};
    const evidence = Object.entries(row.evidence || {}).map(([key, value]) =>
      `<tr><td>${esc(key)}</td><td>${esc(value.state || '—')}</td><td>${esc(value.checked_at || '—')}</td></tr>`).join('');
    const history = (row.history || []).map(item => `<tr>
        <td>${esc(new Date((item.ended_at || item.started_at || 0) * 1000).toLocaleString())}</td>
        <td>${esc(item.http_state)}</td><td>${esc(item.parse_state)}</td><td>${esc(item.cache_state)}</td>
        <td>${fmt(item.accepted)} / ${fmt(item.rejected)}</td><td>${esc(item.error || '—')}</td></tr>`).join('');
    node.innerHTML = `
      <div class="dialog-heading">
        <h2>${esc(t('cat.detailTitle'))}: ${esc(row.name)}</h2>
        <button class="button light" data-catalog-close>✕</button>
      </div>
      <p class="hint">${esc(t('cat.noLiveness'))}</p>
      <div class="catalog-detail-grid">
        <div>
          <h3 data-i18n="cat.evidence">Research evidence</h3>
          <table><tbody>${evidence}</tbody></table>
          <h3 data-i18n="cat.rights">Terms and data license</h3>
          <p class="hint">${esc(t('cat.checkedOn'))}: ${esc((row.rights || {}).checked_at || row.checked_at || '—')}</p>
          <p class="hint">data_license: ${esc((row.rights || {}).data_license || 'unknown')} · code_license: ${esc((row.rights || {}).code_license || 'unknown')}</p>
          ${row.terms_url ? `<a class="catalog-terms" href="${esc(row.terms_url)}" target="_blank" rel="noopener">${esc(t('cat.termsLink'))}</a>` : ''}
        </div>
        <div>
          <h3 data-i18n="cat.cache">Stored data</h3>
          <p class="hint">${esc(t('cat.cacheAge'))}: ${esc(runtime.last_good_age_seconds === null || runtime.last_good_age_seconds === undefined ? t('cat.ageNone') : relativeAge(runtime.last_good_age_seconds))}
             · ${esc(t('cat.cacheRecords'))}: ${fmt((row.cache || {}).last_good ? (row.cache.last_good.record_count || 0) : 0)}</p>
          <p class="hint">HTTP ${esc(runtime.http_state || '—')} · ${esc(runtime.parse_state || '—')} · ${esc(runtime.cache_state || '—')}</p>
          ${runtime.error ? `<p class="catalog-err">${esc(t('cat.error'))}: ${esc(runtime.error)}</p>` : ''}
          ${runtime.etag || runtime.last_modified ? `<p class="hint">ETag: ${esc(runtime.state_etag || '—')} · Last-Modified: ${esc(runtime.state_last_modified || '—')}</p>` : ''}
        </div>
      </div>
      <h3 data-i18n="cat.history">Last observations</h3>
      ${history ? `<table><thead><tr><th>${esc(t('cat.time'))}</th><th>HTTP</th><th>${esc(t('cat.col.format'))}</th><th>${esc(t('cat.cache'))}</th><th>${esc(t('cat.accepted'))} / ${esc(t('cat.rejected'))}</th><th>${esc(t('cat.error'))}</th></tr></thead><tbody>${history}</tbody></table>`
        : `<p class="hint">${esc(t('cat.noHistory'))}</p>`}`;
    const closeBtn = node.querySelector('[data-catalog-close]');
    if (closeBtn) closeBtn.onclick = () => { node.hidden = true; catalogDetailId = null; };
    applyI18n(node);
  } catch (error) {
    node.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
  }
}

function previewHtml(row) {
  const reasons = Object.entries(row.reject_reasons || {}).map(([reason, count]) => `<span class="badge subtle">${esc(reason)}: ${fmt(count)}</span>`).join(' ');
  return `<div class="catalog-preview-inner">
    <strong>${esc(t('cat.previewTitle', {name: row.name || row.source_id}))}</strong>
    <p class="hint">${esc(t('cat.previewNote'))}</p>
    <p>${esc(t('cat.recognized'))}: <b>${fmt(row.recognized)}</b> · ${esc(t('cat.accepted'))}: <b>${fmt(row.accepted)}</b> · ${esc(t('cat.rejected'))}: <b>${fmt(row.rejected)}</b></p>
    ${reasons ? `<p>${esc(t('cat.reasons'))}: ${reasons}</p>` : ''}
    ${row.truncated ? `<p class="text-muted-warn">${esc(t('cat.previewTruncated', {bytes: fmt((row.limits || {}).max_bytes), records: fmt((row.limits || {}).max_candidates)}))}</p>` : ''}
    <p class="hint">HTTP ${esc(row.http_state)} · ${esc(row.parse_state)} · ${esc(row.cache_state)} · ${esc(row.format || '—')} · ${esc(t('cat.pages'))} ${fmt(row.pages)}${row.error ? ` · <span class="catalog-err">${esc(row.error)}</span>` : ''}</p>
    ${(row.sample || []).length ? `<pre class="catalog-sample">${esc(row.sample.join('\n'))}</pre>` : ''}
  </div>`;
}

async function previewSource(sourceId) {
  try {
    const row = await api('/api/sources/check', {id: sourceId});
    toast(t('cat.accepted') + ': ' + fmt(row.accepted));
    await loadCatalogDetail(sourceId);
    const detail = $('catalog-detail');
    if (detail) {
      const extra = document.createElement('div');
      extra.innerHTML = previewHtml(row);
      detail.prepend(extra);
      applyI18n(extra);
    }
  } catch (error) {
    toast(t('cat.previewFailed', {reason: error.message}), true);
  }
}

function setupCatalogListeners() {
  const closeScope = $('close-scope');
  if (closeScope) closeScope.onclick = () => { const d = $('scope-dialog'); if (d) d.close(); };

  const refreshBtn = $('catalog-refresh');
  if (refreshBtn) {
    refreshBtn.onclick = async () => {
      const spinner = refreshBtn.querySelector('.btn-spinner');
      const label = refreshBtn.querySelector('.btn-label');
      const note = $('catalog-update-note');
      refreshBtn.disabled = true;
      if (spinner) spinner.classList.remove('hidden');
      if (note) { note.hidden = false; note.textContent = t('cat.updating'); }
      try {
        await api('/api/sources/refresh', {});
        for (let attempt = 0; attempt < 60; attempt += 1) {
          const job = await api('/api/sources/update-status');
          if (note) {
            if (job.stage === 'downloading') note.textContent = t('cat.updateStage.downloading');
            if (job.stage === 'validating') note.textContent = t('cat.updateStage.validating');
          }
          if (!job.running) {
            if (job.error) {
              if (note) note.textContent = t('cat.updateFailed', {reason: serverText(job.error)});
              toast(note ? note.textContent : '', true);
            } else if (job.not_modified) {
              if (note) note.textContent = t('cat.updateNotModified');
              toast(note ? note.textContent : '');
            } else {
              if (note) note.textContent = t('cat.updateDone', {revision: job.revision, added: fmt(job.added), changed: fmt(job.changed), retired: fmt(job.retired)});
              toast(note ? note.textContent : '');
            }
            break;
          }
          await new Promise(resolve => setTimeout(resolve, 400));
        }
        // The fast loop ended while the job still runs: say so instead of
        // silently re-enabling the button mid-update.
        if (note && !note.dataset.done) {
          note.textContent = t('cat.updateStillRunning');
          toast(note.textContent, true);
        }
        await reloadCatalog();
      } catch (error) {
        if (note) note.textContent = t('cat.updateFailed', {reason: error.message});
        toast(error.message, true);
      } finally {
        refreshBtn.disabled = false;
        if (spinner) spinner.classList.add('hidden');
        if (label) label.textContent = t('cat.update');
      }
    };
  }

  for (const id of ['catalog-q', 'catalog-state', 'catalog-category', 'catalog-protocol', 'catalog-format', 'catalog-access', 'catalog-support', 'catalog-set-filter']) {
    const node = $(id);
    if (!node) continue;
    node.oninput = () => { catalogLimit = CATALOG_PAGE; clearTimeout(catalogTimer); catalogTimer = setTimeout(reloadCatalog, 250); };
    node.onchange = () => { catalogLimit = CATALOG_PAGE; reloadCatalog(); };
  }

  const moreBtn = $('catalog-more');
  if (moreBtn) moreBtn.onclick = () => { catalogLimit += CATALOG_PAGE; reloadCatalog(); };

  const addToggle = $('catalog-add-toggle');
  if (addToggle) addToggle.onclick = () => { const f = $('catalog-add-form'); if (f) f.hidden = !f.hidden; };

  const addKind = $('catalog-add-kind');
  if (addKind) addKind.innerHTML = SOURCE_FORMATS.map(value => `<option value="${esc(value)}">${esc(value)}</option>`).join('');

  const addPreview = $('catalog-add-preview');
  if (addPreview) {
    addPreview.onclick = async () => {
      addPreview.disabled = true;
      try {
        const payload = {
          url: $('catalog-add-url').value.trim(),
          kind: $('catalog-add-kind').value,
          allow_private: $('catalog-add-private').checked
        };
        const row = await api('/api/sources/preview', payload, {timeoutMs: 90000});
        const res = $('catalog-add-result');
        if (res) res.innerHTML = previewHtml(row);
      } catch (error) {
        const res = $('catalog-add-result');
        if (res) res.innerHTML = `<p class="catalog-err">${esc(t('cat.previewFailed', {reason: error.message}))}</p>`;
      } finally {
        addPreview.disabled = false;
      }
    };
  }

  const addSubmit = $('catalog-add-submit');
  if (addSubmit) {
    addSubmit.onclick = async () => {
      try {
        const payload = {
          url: $('catalog-add-url').value.trim(),
          kind: $('catalog-add-kind').value
        };
        const value = await api('/api/sources/add', payload);
        toast(t('cat.addDone', {id: value.id}));
        $('catalog-add-url').value = '';
        const res = $('catalog-add-result');
        if (res) res.innerHTML = '';
        await reloadCatalog();
      } catch (error) {
        toast(error.message, true);
      }
    };
  }
}

// Collections: the scope of a check and of the results view.
//
// A collection is a named list of addresses in the local database.  The public
// base, the migrated list and a personal list are different rows, so choosing
// one never shows another and nothing is copied between them.  The scope of the
// check is a saved setting; the results view filter is a view control, like the
// other filters of the table.
const collectionsState = {items: [], selected: '', detailId: null, memberLimit: 50,
  request: 0, listRequest: 0, timer: null, offset: 0, matched: 0, drafts: new Map()};

const comparisonState = {seq:0, timer:null, group:'all', offset:0, data:null, full:null};
const pairPages = ['first', 'prev', 'next', 'last'];

function pairCounts(counts) {
  const {left, shared, right} = counts;
  return {all:left+shared+right, left, shared, right, different:left+right, a:left+shared, b:right+shared};
}

function savePairCounts() {
  const data = comparisonState.data;
  if (!data) return;
  const total = pairCounts(data.counts);
  const filtered = pairCounts(data.filtered);
  // Only fixed column names and integers. Never write names, searches or addresses.
  const metrics = {a:'total_a', b:'total_b', left:'only_a', shared:'both', right:'only_b',
                   different:'differences', all:'unique_total'};
  const lines = Object.entries(metrics).map(([key, name]) =>
    [name, Number(total[key]), Number(filtered[key])].join(','));
  const csv = ['membership,all_addresses,search_matches', ...lines].join('\r\n') + '\r\n';
  return saveAsFallback(new Blob([csv], {type:'text/csv;charset=utf-8'}), 'collection-comparison.csv');
}

function renderPair(data, message = '') {
  comparisonState.data = data;
  const table = $('pair-table');
  const page = $('pair-page');
  const groups = $('pair-groups');
  const filtered = data && pairCounts(data.filtered);
  const total = data && pairCounts(data.counts);
  const left = $('pair-left').value, right = $('pair-right').value;
  $('pair-swap').disabled = !left || !right || left === right;
  $('pair-save').disabled = !data;
  for (const id of pairPages) {
    $('pair-' + id).disabled = !data || (['first', 'prev'].includes(id)
      ? data.offset === 0 : data.offset + data.limit >= data.matched);
  }
  groups.querySelectorAll('[data-pair-group]').forEach(button => {
    const group = button.dataset.pairGroup;
    const active = group === comparisonState.group;
    button.setAttribute('aria-pressed', String(active));
    button.disabled = !data;
    button.textContent = t('pair.' + group) + (data ? ' · ' + fmt(filtered[group]) : '');
  });
  const ratio = total?.all ? new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:1})
    .format(total.shared / total.all) : '—';
  $('pair-summary').textContent = data ? t('pair.summary', {
    a:fmt(total.a), b:fmt(total.b), shared:fmt(total.shared), total:fmt(total.all), ratio
  }) : '';
  table.hidden = !data?.rows.length;
  table.innerHTML = '';
  if (!data || !data.rows.length) {
    page.textContent = message || t(!total.all ? 'pair.empty' : !filtered.all ? 'col.noMatches' : 'pair.emptyGroup');
    return;
  }
  page.textContent = t('pair.range', {start:fmt(data.offset + 1), end:fmt(data.offset + data.rows.length),
    matched:fmt(data.matched), total:fmt(filtered.all)});
  const time = new Intl.DateTimeFormat(lang, {dateStyle:'medium',timeStyle:'short'});
  const date = stamp => Number.isFinite(stamp) && stamp > 0 && stamp < 8640000000000
    ? time.format(stamp * 1000) : '—';
  const lines = data.rows.map((row,index) => {
    const open = side => row.proxy.length <= 128 ? `<button class="button text chip" type="button"
      data-open-side="${side}" data-open-index="${index}" aria-label="${esc(t('pair.open', {side, proxy:row.proxy}))}">${side}</button>` : '';
    return `<tr><td><code>${esc(row.proxy)}</code></td><td>${esc(t('pair.' + row.group))}</td>
      <td>${esc(date(row.left_added_at))}</td><td>${esc(date(row.right_added_at))}</td>
      <td>${row.group === 'right' ? '' : open('A')}${row.group === 'left' ? '' : open('B')}</td></tr>`;
  }).join('');
  const headers = ['col.proxy', 'col.overlap', 'pair.addedA', 'pair.addedB', 'pair.openIn'];
  table.innerHTML = `<table class="matrix-table" aria-label="${esc(t('pair.title'))}"><thead><tr>${
    headers.map(key => `<th scope="col">${esc(t(key))}</th>`).join('')
  }</tr></thead><tbody>${lines}</tbody></table>`;
  table.scrollTop = 0;
  table.querySelectorAll('[data-open-side]').forEach(button => {
    button.onclick = () => {
      if (data !== comparisonState.data) return;
      const row = data.rows[Number(button.dataset.openIndex)];
      const target = button.dataset.openSide === 'A' ? data.left : data.right;
      $('collection-members-box').open = true;
      loadCollectionMembers(target, 0, row.proxy);
      $('collection-search').focus();
    };
  });
}

async function loadPair(offset = 0, reuse = false) {
  const state = comparisonState;
  const seq = ++state.seq;
  clearTimeout(state.timer);
  const panel = $('collection-comparison');
  const left = $('pair-left').value, right = $('pair-right').value;
  const q = $('pair-search').value.trim();
  const limit = collectionsState.memberLimit;
  const group = state.group;
  if (!reuse) state.full = null;
  if (!panel.open) return;
  if (!left || !right || left === right) {
    renderPair(null, t(left && left === right ? 'pair.same' : 'pair.choose'));
    return;
  }
  const key = JSON.stringify([left, right, q]);
  // Once the complete comparison fits in one page, changing groups is local.
  if (state.full?.key === key) {
    const full = state.full.data;
    const rows = full.rows.filter(item => group === 'all' || (group === 'different'
      ? item.group !== 'shared' : item.group === group));
    state.offset = 0;
    renderPair({...full, group, rows, matched:rows.length, offset:0});
    return;
  }
  renderPair(null, '…');
  try {
    const params = new URLSearchParams({left, right, q, group, offset, limit});
    const data = await api('/api/collections/compare?' + params);
    if (seq !== state.seq || !panel.open) return;
    if (data.left !== left || data.right !== right || data.group !== group) throw new Error();
    state.offset = data.offset;
    if (group === 'all' && data.offset === 0 && data.rows.length === data.matched) state.full = {key, data};
    renderPair(data);
  } catch {
    if (seq === state.seq && panel.open) renderPair(null, t('pair.failed'));
  }
}

function updatePairLists(active, preferred) {
  const panel = $('collection-comparison');
  if (!panel) return;
  for (const id of ['pair-left', 'pair-right']) {
    const current = $(id).value || (id === 'pair-left' && !panel.open ? preferred : '');
    fillCollectionSelect(id, active, active.some(item => item.id === current) ? current : '');
  }
  if (panel.open) loadPair(comparisonState.offset);
}

function setupCollectionComparison() {
  const panel = $('collection-comparison');
  if (!panel) return;
  const left = $('pair-left'), right = $('pair-right'), search = $('pair-search');
  const state = comparisonState;
  const reset = () => {
    state.offset = 0;
    state.group = 'all';
    search.value = '';
    return loadPair();
  };
  panel.ontoggle = () => {
    if (!panel.open) {
      ++state.seq;
      clearTimeout(state.timer);
      state.full = state.data = null;
      $('pair-table').innerHTML = '';
      return;
    }
    return loadPair(state.offset);
  };
  left.onchange = right.onchange = reset;
  $('pair-reset').onclick = reset;
  $('pair-refresh').onclick = () => loadPair(state.offset);
  $('pair-save').onclick = savePairCounts;
  $('pair-swap').onclick = () => {
    [left.value, right.value] = [right.value, left.value];
    return loadPair();
  };
  search.oninput = () => {
    clearTimeout(state.timer);
    ++state.seq;
    state.full = null;
    renderPair(null, '…');
    state.timer = setTimeout(() => loadPair(), 200);
  };
  $('pair-groups').querySelectorAll('[data-pair-group]').forEach(button => {
    button.onclick = () => {
      if (button.disabled || state.group === button.dataset.pairGroup) return;
      state.group = button.dataset.pairGroup;
      return loadPair(0, true);
    };
  });
  for (const id of pairPages) {
    const button = $('pair-' + id);
    button.onclick = () => {
      const data = state.data;
      if (!data || button.disabled) return;
      const last = Math.floor(Math.max(0, data.matched-1) / data.limit) * data.limit;
      return loadPair({first:0, prev:data.offset-data.limit, next:data.offset+data.limit, last}[id]);
    };
  }
}

function collectionSize(count) {
  const forms = {ru: {one: 'адрес', few: 'адреса'}, uk: {one: 'адреса', few: 'адреси'}, en: {one: 'address'}};
  const noun = forms[lang]?.[new Intl.PluralRules(lang).select(count)] || t('col.members');
  return fmt(count) + ' ' + noun;
}

function collectionLabel(item) {
  const kind = item.kind === 'public' ? t('col.public') : t('col.private');
  return `${item.name} · ${kind} · ${collectionSize(item.members || 0)}`;
}

function fillCollectionSelect(selectId, items, selection) {
  const node = $(selectId);
  if (!node) return;
  const all = node.querySelector('option[value=""]');
  const current = selection ?? node.value;
  node.innerHTML = '';
  if (all) node.appendChild(all);
  else {
    const option = document.createElement('option');
    option.value = '';
    option.textContent = t('col.allCollections');
    node.appendChild(option);
  }
  for (const item of items) {
    const option = document.createElement('option');
    option.value = item.id;
    option.textContent = collectionLabel(item);
    node.appendChild(option);
  }
  // An id the database does not know is kept visible instead of dropped: the
  // server refuses a check against it, and a silent reset would hide that.
  if (current && !items.some(item => item.id === current)) {
    const option = document.createElement('option');
    option.value = current;
    option.textContent = `${current} · ${t('col.scopeUnknown')}`;
    node.appendChild(option);
  }
  node.value = current;
}

function updateCollectionNote() {
  const note = $('collection-note');
  if (!note) return;
  const id = $('collection-scope')?.value;
  const item = collectionsState.items.find(entry => entry.id === id);
  note.textContent = item ? t('col.scopeSet', {name: item.name}) : (id ? t('col.scopeUnknown') : '');
}

function renderCollectionScope(selection) {
  fillCollectionSelect('collection-scope', collectionsState.items, selection);
  updateCollectionNote();
}

function renderCollections(view, memberId = collectionsState.detailId) {
  collectionsState.items = view.collections || [];
  collectionsState.selected = view.selected || '';
  renderCollectionScope();
  fillCollectionSelect('result-collection', collectionsState.items);
  document.dispatchEvent?.(new Event('pwb:collection'));
  const count = $('col-count');
  if (count) count.textContent = fmt(collectionsState.items.length);
  const list = $('collection-list');
  if (list) {
    list.innerHTML = collectionsState.items.length
      ? collectionsState.items.map(item => `
        <div class="catalog-row collection-row" data-collection-id="${esc(item.id)}">
          <div class="catalog-cell catalog-cell-source">
            <strong>${esc(item.name)}</strong>
            <div class="catalog-id">${esc(item.id)}</div>
          </div>
          <div class="catalog-cell catalog-cell-state">
            <span class="badge subtle">${esc(item.kind === 'public' ? t('col.public') : t('col.private'))}</span>
            ${item.archived ? `<span class="badge warn">${esc(t('col.archived'))}</span>` : ''}
          </div>
          <div class="catalog-cell catalog-cell-data">
            <span class="badge ${item.members ? 'pass' : 'subtle'}">${esc(collectionSize(item.members || 0))}</span>
          </div>
          <div class="catalog-cell catalog-cell-choice">
            <div class="catalog-actions">
              <button class="button chip" data-collection-members="${esc(item.id)}" ${item.archived ? 'disabled' : ''}>${esc(t('col.membersTitle'))}</button>
              <button class="button chip" data-collection-use="${esc(item.id)}" ${item.archived ? 'disabled' : ''}>${esc(t('col.use'))}</button>
            </div>
          </div>
        </div>`).join('')
      : `<p class="hint">${esc(t('col.noDatabase'))}</p>`;
    list.querySelectorAll('[data-collection-use]').forEach(button => {
      button.onclick = () => useCollection(button.dataset.collectionUse);
    });
    list.querySelectorAll('[data-collection-members]').forEach(button => {
      button.onclick = () => {
        const box = $('collection-members-box');
        if (box) box.open = true;
        loadCollectionMembers(button.dataset.collectionMembers);
      };
    });
  }
  const active = collectionsState.items.filter(item => !item.archived);
  const target = memberId || $('collection-scope')?.value || '';
  const shown = active.some(item => item.id === target) ? target : '';
  fillCollectionSelect('collection-browse', active, shown);
  updatePairLists(active, shown);
  if (memberId || collectionsState.detailId || $('collection-members-box')?.open) loadCollectionMembers(shown);
}

async function loadCollections(memberId) {
  const request = ++collectionsState.listRequest;
  const opened = collectionsState.detailId;
  try {
    const view = await api('/api/collections');
    if (request !== collectionsState.listRequest) return;
    const show = opened === collectionsState.detailId ? memberId : undefined;
    renderCollections(view, show);
    if (show && $('collection-members-box')) $('collection-members-box').open = true;
    // The import card offers the same lists, so a file can be aimed at the
    // user's own list without leaving the page.
    if (typeof fillSelect === 'function') {
      const importSelect = $('import-collection');
      fillSelect(importSelect, view.collections || [], {
        value: (importSelect || {}).value || view.selected || '',
        label: item => `${item.name} (${item.kind === 'public' ? t('col.public') : t('col.private')})`
      });
    }
  } catch (error) {
    if (request !== collectionsState.listRequest) return;
    const list = $('collection-list');
    if (list) list.innerHTML = `<p class="hint">${esc(error.message)}</p>`;
  }
}

function useCollection(id) {
  const select = $('collection-scope');
  if (!select) return;
  select.value = id;
  collectionsState.selected = id;
  updateCollectionNote();
  if (typeof updateSpeedBudget === 'function') updateSpeedBudget();
  const item = collectionsState.items.find(entry => entry.id === id);
  toast(t('col.scopeSet', {name: item ? item.name : id}));
}

function setCollectionBusy(busy) {
  const box = $('collection-members');
  if (box) box.setAttribute?.('aria-busy', String(busy));
  for (const id of ['first', 'prev', 'next', 'last']) {
    const button = $('collection-' + id);
    if (button) button.disabled = busy || (['first', 'prev'].includes(id)
      ? !collectionsState.offset : collectionsState.offset + collectionsState.memberLimit >= collectionsState.matched);
  }
}

async function loadCollectionMembers(collectionId, at = collectionsState.offset, address = '') {
  const box = $('collection-members');
  if (!box) return;
  const page = $('collection-page');
  const search = $('collection-search');
  const overlap = $('collection-overlap');
  const browse = $('collection-browse');
  const request = ++collectionsState.request;
  clearTimeout(collectionsState.timer);
  if (collectionsState.detailId !== collectionId) {
    // An unsent paste belongs to its own list, even if a different list is opened.
    const input = $('collection-input');
    const {detailId, drafts} = collectionsState;
    if (input && detailId && input.value) drafts.set(detailId, input.value);
    if (input && detailId) input.value = drafts.get(collectionId) || '';
    drafts.delete(collectionId);
    if (search) search.value = '';
    if (overlap) overlap.value = 'all';
    if ($('collection-add-result')) $('collection-add-result').textContent = '';
    collectionsState.detailId = collectionId;
    at = 0;
  }
  if (address) {
    if (search) search.value = address;
    if (overlap) overlap.value = 'all';
  }
  if (browse) browse.value = collectionId || '';
  if ($('collection-input')) $('collection-input').disabled = !collectionId;
  if (page) page.textContent = collectionId ? '…' : t('col.chooseList');
  box.innerHTML = '';
  collectionsState.matched = 0;
  collectionsState.offset = 0;
  setCollectionBusy(Boolean(collectionId));
  if (!collectionId) return;
  const params = new URLSearchParams({
    collection: collectionId, offset: Math.max(0, at), limit: collectionsState.memberLimit,
    q: search?.value.trim() || '', overlap: overlap?.value || 'all'
  });
  try {
    const view = await api('/api/collections/members?' + params);
    if (request !== collectionsState.request) return;
    const shown = view.members || [];
    collectionsState.offset = view.offset;
    collectionsState.matched = view.matched;
    if (page) page.textContent = t('col.range', {
      start: fmt(shown.length ? view.offset + 1 : 0), end: fmt(view.offset + shown.length),
      matched: fmt(view.matched), total: fmt(view.total)
    });
    const names = new Map(collectionsState.items.map(item => [item.id, item.name]));
    box.innerHTML = shown.length ? shown.map((item, index) => {
      const others = (item.collections || []).filter(id => id !== collectionId)
        .map(id => names.get(id) || id).join(', ');
      return `<div class="collection-member">
        <code>${esc(item.proxy)}</code>
        <span class="badge subtle">${esc(item.origin)}</span>
        <span class="text-muted">${esc(others ? t('col.alsoIn', {names: others}) : t('col.unique'))}</span>
        <button type="button" class="button text chip" data-collection-remove="${index}">${esc(t('col.remove'))}</button>
      </div>`;
    }).join('') : `<p class="hint">${esc(t(view.total ? 'col.noMatches' : 'col.membersEmpty'))}</p>`;
    box.scrollTop = 0;
    box.querySelectorAll('[data-collection-remove]').forEach(button => {
      button.onclick = async () => {
        if (request !== collectionsState.request) return;
        button.disabled = true;
        await removeCollectionMember(collectionId, shown[button.dataset.collectionRemove].proxy);
        button.disabled = false;
      };
    });
  } catch (error) {
    if (request !== collectionsState.request) return;
    if (page) page.textContent = t('col.loadFailed');
    box.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
  } finally {
    if (request === collectionsState.request) setCollectionBusy(false);
  }
}

async function removeCollectionMember(collectionId, proxy) {
  try {
    await api('/api/collections/member-remove', {collection: collectionId, proxy, include_members: false});
    const item = collectionsState.items.find(entry => entry.id === collectionId);
    toast(t('col.removed', {name: item ? item.name : collectionId}));
    await loadCollections();
  } catch (error) {
    toast(t('col.removeFailed') + ': ' + error.message, true);
  }
}

function setupCollectionListeners() {
  setupCollectionComparison();
  const refresh = $('col-refresh');
  if (refresh) refresh.onclick = () => loadCollections();

  const scope = $('collection-scope');
  if (scope) scope.onchange = updateCollectionNote;
  const browse = $('collection-browse');
  if (browse) browse.onchange = () => loadCollectionMembers(browse.value);
  const panel = $('collection-members-box');
  if (panel) panel.ontoggle = () => {
    if (panel.open && collectionsState.detailId === null) {
      return loadCollectionMembers(browse?.value || scope?.value || '');
    }
  };
  const search = $('collection-search');
  const overlap = $('collection-overlap');
  const reset = $('collection-reset');
  const restart = () => loadCollectionMembers(collectionsState.detailId, 0);
  if (search) search.oninput = () => {
    clearTimeout(collectionsState.timer);
    ++collectionsState.request;
    setCollectionBusy(true);
    collectionsState.timer = setTimeout(restart, 200);
  };
  if (overlap) overlap.onchange = restart;
  if (reset) reset.onclick = () => {
    if (search) search.value = '';
    if (overlap) overlap.value = 'all';
    return restart();
  };
  for (const id of ['first', 'prev', 'next', 'last']) {
    const button = $('collection-' + id);
    if (!button) continue;
    button.onclick = () => {
      const {detailId, memberLimit, offset, matched} = collectionsState;
      if (button.disabled || !detailId) return;
      const last = Math.floor(Math.max(0, matched - 1) / memberLimit) * memberLimit;
      const at = {first: 0, prev: offset - memberLimit, next: offset + memberLimit, last};
      return loadCollectionMembers(detailId, at[id]);
    };
  }

  const create = $('collection-create');
  if (create) {
    create.onclick = async () => {
      const input = $('collection-name');
      const name = input ? input.value.trim() : '';
      if (!name) { toast(t('col.createFailed') + ': ' + t('col.newName'), true); return; }
      const previous = collectionsState.detailId;
      create.disabled = true;
      try {
        const view = await api('/api/collections', {name});
        if (input && input.value.trim() === name) input.value = '';
        toast(t('col.created', {name: view.name || name}));
        await loadCollections(previous === collectionsState.detailId ? view.collection : undefined);
      } catch (error) {
        toast(t('col.createFailed') + ': ' + error.message, true);
      } finally {
        create.disabled = false;
      }
    };
  }

  const add = $('collection-add');
  if (add) {
    add.onclick = async () => {
      const target = $('collection-browse')?.value;
      const input = $('collection-input');
      const result = $('collection-add-result');
      if (!target || target !== collectionsState.detailId) { toast(t('col.chooseList'), true); return; }
      const text = input?.value || '';
      add.disabled = true;
      try {
        const view = await api('/api/collections/members',
          {collection: target, proxies: text, include_members: false});
        const current = target === collectionsState.detailId;
        if (current && input && input.value === text) input.value = '';
        if (!current && collectionsState.drafts.get(target) === text) collectionsState.drafts.delete(target);
        if (current && result) result.innerHTML = `<p class="hint">${esc(t('col.added', {
          added: fmt(view.added || 0), known: fmt(view.already || 0), rejected: fmt(view.rejected_total || 0)}))}${
          view.dropped ? ` ${esc(t('col.dropped', {count: fmt(view.dropped)}))}` : ''}</p>`;
        await loadCollections();
      } catch (error) {
        if (result && target === collectionsState.detailId) result.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
        toast(t('col.addFailed') + ': ' + error.message, true);
      } finally {
        add.disabled = false;
      }
    };
  }

  const resultFilter = $('result-collection');
  if (resultFilter) {
    resultFilter.onchange = () => {
      offset = 0;
      loadResults();
    };
  }
}

// Service catalog: versioned definitions, sets, and the user's own set.
//
// A preset carries its probes and its pass condition, so the page never claims
// a service works because a request merely answered.  A set is a rule over
// presets; applying one writes the complete field inventory, which is why no
// judge or threshold of the previous set survives.
const serviceCatalogState = {view: null, selected: [], detailId: null, timer: null};
const SERVICE_RULES = ['all', 'any', 'at_least', 'none'];
// The states of a manifest are machine values; each one has a text next to it,
// and an unknown value falls back to "unchanged" instead of showing a raw key.
const SERVICE_RULE_KEYS = {all: 'svc.rule.all', any: 'svc.rule.any', at_least: 'svc.rule.at_least',
                           none: 'svc.rule.none'};
const SERVICE_VERIFICATION_KEYS = {documented: 'svc.verified.documented',
                                   legacy_definition: 'svc.verified.legacy_definition',
                                   unverified_live: 'svc.verified.unverified_live'};
const SERVICE_CHANGE_KEYS = {updated: 'svc.state.updated', added: 'svc.state.added',
                             removed: 'svc.state.removed', deprecated: 'svc.state.deprecated',
                             undeprecated: 'svc.state.undeprecated', unchanged: 'svc.state.unchanged'};
const serviceRuleKey = combination => SERVICE_RULE_KEYS[combination] || SERVICE_RULE_KEYS.any;
const serviceVerificationKey = state => SERVICE_VERIFICATION_KEYS[state] || SERVICE_VERIFICATION_KEYS.unverified_live;
const serviceChangeKey = state => SERVICE_CHANGE_KEYS[state] || SERVICE_CHANGE_KEYS.unchanged;

function serviceCatalogQuery() {
  const params = new URLSearchParams();
  const value = id => {
    const node = $(id);
    return node ? node.value.trim() : '';
  };
  for (const [key, node] of [['q', 'svc-q'], ['category', 'svc-category'], ['capability', 'svc-capability']]) {
    const found = value(node);
    if (found) params.set(key, found);
  }
  if (serviceCatalogState.selected.length) params.set('selected', serviceCatalogState.selected.join(','));
  return params.toString();
}

function serviceVerificationBadge(preset) {
  const state = preset.verification || 'unverified_live';
  const cls = state === 'documented' ? 'pass' : state === 'legacy_definition' ? 'warn' : 'subtle';
  return `<span class="badge ${cls}">${esc(t(serviceVerificationKey(state)))}</span>`;
}

function serviceRowHtml(preset) {
  const on = serviceCatalogState.selected.includes(preset.id);
  const probes = (preset.probes || []).length;
  return `<label class="svc-row${on ? ' selected' : ''}">
    <input type="checkbox" class="svc-check" data-svc-check="${esc(preset.id)}" ${on ? 'checked' : ''}>
    <span class="svc-row-main">
      <strong>${esc(preset.title_ru)}</strong>
      <span class="catalog-id">${esc(preset.id)} v${fmt(preset.version)}</span>
      <span class="text-muted">${esc(preset.capability_title || preset.capability)} · ${fmt(probes)} ${esc(t('svc.probes'))}</span>
      ${serviceVerificationBadge(preset)}
      <span class="text-muted">${esc(t('svc.cost') + ': ' + fmt(preset.cost.requests_per_pass) + ' / ' + fmt(preset.cost.max_bytes) + ' B')}</span>
    </span>
    <button type="button" class="button text chip" data-svc-details="${esc(preset.id)}">${esc(t('svc.detailTitle'))}</button>
  </label>`;
}

function serviceSetHtml(item) {
  const rule = t(serviceRuleKey(item.combination));
  return `<div class="catalog-set${item.applied ? ' applied' : ''}">
    <div class="catalog-set-main">
      <strong>${esc(item.id)}</strong>
      <span class="catalog-set-name">${esc(item.title)}</span>
      <span class="badge subtle">${esc(t('svc.ruleLabel', {rule, min: fmt(item.min_passes || 0)}))}</span>
      <span class="badge subtle">${fmt(item.probes || 0)} ${esc(t('svc.probes'))}</span>
      ${item.origin === 'user' ? `<span class="badge subtle">${esc(t('svc.saveOwn'))}</span>` : ''}
      ${item.applied ? `<span class="badge success">${esc(t('svc.appliedBadge'))}</span>` : ''}
    </div>
    <div class="catalog-set-meta">
      <button class="button light" data-svc-set="${esc(item.id)}">${esc(t('cat.applySet'))}</button>
      <button class="button light" data-svc-set-details="${esc(item.id)}">${esc(t('svc.detailTitle'))}</button>
      <button class="button light" data-svc-set-update="${esc(item.id)}">${esc(t('svc.update'))}</button>
      ${item.origin === 'user' ? `<button class="button text" data-svc-set-delete="${esc(item.id)}">${esc(t('common.delete'))}</button>` : ''}
    </div>
  </div>`;
}

function renderServiceCatalog(view) {
  serviceCatalogState.view = view;
  const summary = view.catalog || {};
  const revision = $('svc-revision');
  if (revision) {
    revision.textContent = `v${fmt(summary.manifest_version || 0)} · ${(summary.generated_at || '').slice(0, 10)}`;
  }
  fillCatalogSelect('svc-category', (summary.categories || []).map(item => item.id),
                    id => (summary.categories || []).find(item => item.id === id)?.title_ru || id);
  fillCatalogSelect('svc-capability', (summary.capabilities || []).map(item => item.id),
                    id => (summary.capabilities || []).find(item => item.id === id)?.title_ru || id);
  const rules = $('svc-rule');
  if (rules && !rules.options.length) {
    for (const rule of SERVICE_RULES) {
      const option = document.createElement('option');
      option.value = rule;
      option.textContent = t(serviceRuleKey(rule));
      rules.appendChild(option);
    }
    rules.value = 'any';
  }
  const sets = $('svc-sets');
  if (sets) sets.innerHTML = (view.sets || []).map(serviceSetHtml).join('');
  const list = $('svc-list');
  if (list) {
    list.innerHTML = (view.presets || []).length
      ? view.presets.map(serviceRowHtml).join('')
      : `<p class="hint">${esc(t('svc.empty'))}</p>`;
  }
  const count = $('svc-count');
  if (count) count.textContent = t('cat.shown', {shown: fmt((view.presets || []).length), total: fmt(view.total || 0)});
  renderServiceSelection(view);
  bindServiceCatalogRows();
  if (serviceCatalogState.detailId) loadServiceDetail(serviceCatalogState.detailId);
}

function renderServiceSelection(view) {
  const selected = serviceCatalogState.selected;
  const count = $('svc-selected-count');
  if (count) count.textContent = t('svc.selected', {count: fmt(selected.length)});
  const cost = $('svc-selected-cost');
  if (cost) {
    const value = (view && view.cost) || null;
    cost.textContent = value ? t('svc.cost', {requests: fmt(value.requests_per_pass || 0),
      bytes: fmt(value.max_bytes || 0), weight: value.budget_weight}) : '';
  }
  const apply = $('svc-apply');
  if (apply) apply.disabled = selected.length === 0;
}

function bindServiceCatalogRows() {
  const list = $('svc-list');
  if (list) {
    list.querySelectorAll('[data-svc-check]').forEach(box => {
      box.onchange = () => {
        const id = box.dataset.svcCheck;
        const at = serviceCatalogState.selected.indexOf(id);
        if (box.checked && at < 0) serviceCatalogState.selected.push(id);
        if (!box.checked && at >= 0) serviceCatalogState.selected.splice(at, 1);
        box.closest('.svc-row')?.classList.toggle('selected', box.checked);
        renderServiceSelection(serviceCatalogState.view);
      };
    });
    list.querySelectorAll('[data-svc-details]').forEach(button => {
      button.onclick = event => { event.preventDefault(); loadServiceDetail(button.dataset.svcDetails); };
    });
  }
  const sets = $('svc-sets');
  if (!sets) return;
  sets.querySelectorAll('[data-svc-set]').forEach(button => {
    button.onclick = () => applyServiceSet(button.dataset.svcSet);
  });
  sets.querySelectorAll('[data-svc-set-details]').forEach(button => {
    button.onclick = () => loadServiceDetail(button.dataset.svcSetDetails);
  });
  sets.querySelectorAll('[data-svc-set-update]').forEach(button => {
    button.onclick = () => updateServiceSet(button.dataset.svcSetUpdate);
  });
  sets.querySelectorAll('[data-svc-set-delete]').forEach(button => {
    button.onclick = () => deleteServiceSet(button.dataset.svcSetDelete);
  });
}

async function reloadServiceCatalog() {
  const list = $('svc-list');
  if (!list) return;
  try {
    renderServiceCatalog(await api('/api/service-catalog?' + serviceCatalogQuery()));
  } catch (error) {
    list.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
  }
}

async function applyServiceSet(setId) {
  const view = serviceCatalogState.view;
  const item = ((view && view.sets) || []).find(entry => entry.id === setId);
  // A named set is applied as it is; a set the user is building right now is
  // sent as a selection, so the same button works before it has a name.
  const body = item ? {set: setId} : {
    set: 'selection', title: t('svc.selected', {count: fmt(serviceCatalogState.selected.length)}),
    preset_ids: serviceCatalogState.selected.slice(),
    combination: ($('svc-rule') || {}).value || 'any',
    min_passes: Number(($('svc-min-passes') || {}).value || 1)
  };
  try {
    const value = await api('/api/service-catalog/apply', body);
    if (value.settings) fill(value.settings, false);
    syncQuickServiceChips();
    const report = value.report || {};
    toast(t('svc.applied', {
      id: (value.set || {}).id || setId,
      targets: fmt((value.settings && value.settings.targets || []).length),
      fields: fmt((report.set || []).length + (report.cleared || []).length)
    }));
    await reloadServiceCatalog();
  } catch (error) {
    toast(t('svc.applyFailed') + ': ' + error.message, true);
  }
}

async function updateServiceSet(setId) {
  const detail = $('svc-detail');
  try {
    const value = await api('/api/service-catalog/update', {set: setId});
    renderServiceSetUpdate(detail, value, setId);
  } catch (error) {
    toast(t('svc.updateFailed') + ': ' + error.message, true);
  }
}

function renderServiceSetUpdate(node, value, setId) {
  if (!node) return;
  const changes = value.changes || [];
  const changed = changes.filter(change => change.state !== 'unchanged');
  node.hidden = false;
  serviceCatalogState.detailId = setId;
  node.innerHTML = `
    <div class="dialog-heading">
      <h2>${esc(t('svc.update'))}: ${esc(setId)}</h2>
      <button class="button light" data-svc-close>✕</button>
    </div>
    <p class="hint">${esc(changed.length ? t('svc.updateChanges', {count: fmt(changed.length)})
                                    : t('svc.updatePreview'))}</p>
    ${changes.length ? `<table class="svc-diff"><thead><tr>
        <th>${esc(t('svc.detailTitle'))}</th><th>${esc(t('svc.update'))}</th>
        <th>${esc(t('svc.version'))}</th><th>${esc(t('svc.digest'))}</th></tr></thead>
      <tbody>${changes.map(change => `<tr>
        <td><code>${esc(change.preset_id)}</code></td>
        <td><span class="badge ${change.breaking ? 'fail' : 'subtle'}">${esc(t(serviceChangeKey(change.state)))}</span></td>
        <td>${esc(change.from_version)} → ${esc(change.to_version)}${change.breaking ? ` · <span class="badge fail">${esc(t('svc.breaking'))}</span>` : ''}</td>
        <td class="text-muted">${esc(String(change.from_digest || '').slice(0, 10))} → ${esc(String(change.to_digest || '').slice(0, 10))}</td>
      </tr>`).join('')}</tbody></table>` : ''}
    ${changed.length ? `<div class="button-row">
      <button class="button primary" data-svc-update-apply="${esc(setId)}">${esc(t('svc.updateApply'))}</button>
    </div>` : ''}`;
  const close = node.querySelector('[data-svc-close]');
  if (close) close.onclick = () => { node.hidden = true; serviceCatalogState.detailId = null; };
  const applyBtn = node.querySelector('[data-svc-update-apply]');
  if (applyBtn) {
    applyBtn.onclick = async () => {
      applyBtn.disabled = true;
      try {
        const done = await api('/api/service-catalog/update', {set: setId, apply: true});
        toast(t('svc.updateDone', {count: fmt(done.applied || 0)}));
        await reloadServiceCatalog();
      } catch (error) {
        toast(t('svc.updateFailed') + ': ' + error.message, true);
      } finally {
        applyBtn.disabled = false;
      }
    };
  }
}

async function loadServiceDetail(id) {
  const node = $('svc-detail');
  if (!node) return;
  serviceCatalogState.detailId = id;
  node.hidden = false;
  try {
    const view = await api('/api/service-catalog/set?set=' + encodeURIComponent(id));
    const item = view.set || {};
    const probes = (view.presets || []).map(preset => `
      <div class="svc-detail-preset">
        <strong>${esc(preset.title_ru)}</strong>
        <span class="catalog-id">${esc(preset.id)} v${fmt(preset.version)}</span>
        ${serviceVerificationBadge(preset)}
        <div class="hint">${esc(t('svc.maintainer'))}: ${esc(preset.maintainer)}</div>
        <div class="hint">${esc(t('svc.definitionChecked'))}: ${esc(preset.definition_checked_on || '—')}
          · ${esc(t('svc.liveChecked'))}: ${esc(preset.live_checked_on || '—')}</div>
        <h4>${esc(t('svc.probes'))}</h4>
        ${(preset.probes || []).map(probe => `<div class="svc-probe">
          <code>${esc(probe.method)} ${esc(probe.url)}</code>
          <div class="hint">${esc(t('svc.passCondition'))}: ${esc(probe.pass_condition || '')}</div>
        </div>`).join('')}
        ${(preset.not_proved_ru || []).length ? `<div class="hint"><b>${esc(t('svc.notProved'))}:</b> ${esc(preset.not_proved_ru.join('; '))}</div>` : ''}
        ${(preset.limitations_ru || []).length ? `<div class="hint"><b>${esc(t('svc.limitations'))}:</b> ${esc(preset.limitations_ru.join('; '))}</div>` : ''}
        <div class="hint">${esc(t('svc.cost'))}: ${fmt(preset.cost.requests_per_pass)} ${esc(t('svc.probes'))},
          ${fmt(preset.cost.max_bytes)} B · ${esc(preset.cost.rate_limit_ru || '')}</div>
      </div>`).join('');
    node.innerHTML = `
      <div class="dialog-heading">
        <h2>${esc(t('svc.detailTitle'))}: ${esc(item.title || id)}</h2>
        <button class="button light" data-svc-close>✕</button>
      </div>
      <p class="hint">${esc(item.description || '')}</p>
      <p class="hint">${esc(t('svc.ruleLabel', {rule: t(serviceRuleKey(item.combination)), min: fmt(item.min_passes || 0)}))}</p>
      <div class="catalog-detail-grid">
        <div><b>${esc(t('svc.required'))}</b><div>${esc((item.required || []).join(', ') || '—')}</div></div>
        <div><b>${esc(t('svc.optional'))}</b><div>${esc((item.optional || []).join(', ') || '—')}</div></div>
      </div>
      ${probes}`;
    const close = node.querySelector('[data-svc-close]');
    if (close) close.onclick = () => { node.hidden = true; serviceCatalogState.detailId = null; };
    applyI18n(node);
  } catch (error) {
    node.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
  }
}

async function deleteServiceSet(setId) {
  try {
    await api('/api/service-catalog/delete', {set: setId});
    toast(t('common.delete') + ': ' + setId);
    await reloadServiceCatalog();
  } catch (error) {
    toast(t('svc.saveFailed') + ': ' + error.message, true);
  }
}

function setupServiceCatalogListeners() {
  const toggle = $('svc-toggle');
  const body = $('svc-body');
  if (toggle && body) {
    toggle.onclick = () => {
      body.hidden = !body.hidden;
      toggle.setAttribute('aria-expanded', body.hidden ? 'false' : 'true');
      toggle.textContent = body.hidden ? t('svc.open') : t('common.close');
      if (!body.hidden && !serviceCatalogState.view) reloadServiceCatalog();
    };
  }
  const search = $('svc-q');
  if (search) {
    search.oninput = () => {
      clearTimeout(serviceCatalogState.timer);
      serviceCatalogState.timer = setTimeout(reloadServiceCatalog, 250);
    };
  }
  for (const id of ['svc-category', 'svc-capability']) {
    const node = $(id);
    if (node) node.onchange = () => reloadServiceCatalog();
  }
  const apply = $('svc-apply');
  if (apply) apply.onclick = () => applyServiceSet('selection');
  const clear = $('svc-clear');
  if (clear) {
    clear.onclick = () => {
      serviceCatalogState.selected = [];
      renderServiceSelection(serviceCatalogState.view);
      reloadServiceCatalog();
    };
  }
  const saveToggle = $('svc-save-toggle');
  const saveForm = $('svc-save-form');
  if (saveToggle && saveForm) {
    saveToggle.onclick = () => {
      saveForm.classList.toggle('hidden');
      if (!saveForm.classList.contains('hidden')) {
        const title = $('svc-set-title');
        if (title && !title.value) title.value = t('svc.setTitle');
      }
    };
  }
  const saveSubmit = $('svc-save-submit');
  if (saveSubmit) {
    saveSubmit.onclick = async () => {
      const body = {
        id: (($('svc-set-id') || {}).value || '').trim(),
        title: (($('svc-set-title') || {}).value || '').trim(),
        preset_ids: serviceCatalogState.selected.slice(),
        combination: ($('svc-rule') || {}).value || 'any',
        min_passes: Number(($('svc-min-passes') || {}).value || 1)
      };
      saveSubmit.disabled = true;
      try {
        const value = await api('/api/service-catalog/save', body);
        toast(t('svc.saved', {id: value.set.id, presets: fmt((value.set.required || []).length + (value.set.optional || []).length)}));
        const result = $('svc-save-result');
        if (result) result.innerHTML = `<p class="hint">${esc(t('svc.saved', {
          id: value.set.id, presets: fmt((value.set.required || []).length + (value.set.optional || []).length)}))}</p>`;
        await reloadServiceCatalog();
      } catch (error) {
        toast(t('svc.saveFailed') + ': ' + error.message, true);
      } finally {
        saveSubmit.disabled = false;
      }
    };
  }
}

// ---------------------------------------------------------------------------
// Import with a preview
//
// The own-list box writes membership straight through the collections route,
// so a file never reached `importer.preview`/`importer.commit`: there was no
// preview, no refused line number, no column mapping, no merge/replace choice
// and no report.  This is the file path.  The preview is a POST that writes
// nothing; "Apply" posts the batch id the preview returned, so the numbers on
// screen and the numbers that land are the same computation, and a second
// click on Apply replays instead of duplicating.
// ---------------------------------------------------------------------------

let importState = {plan:null, source:null, mapping:null, busy:false, revision:0, committing:false,
  corrections:new Map(), editLine:null, issueSeq:0, issuePage:null, expired:false};

function emptyReplacement(plan) {
  return plan?.mode === 'replace' && !plan.counts.added && !plan.counts.unchanged;
}

function updateImportButtons() {
  const preview = $('import-preview');
  const apply = $('import-commit');
  const {plan, busy, committing, editLine, expired} = importState;
  const counts = plan?.counts || {};
  if (preview) preview.disabled = busy || !!editLine;
  if (apply) {
    apply.disabled = busy || !!editLine || expired || !plan || plan.needs_mapping ||
      (!counts.added && !counts.removed) || emptyReplacement(plan);
    apply.dataset.partial = counts.rejected ? '1' : '';
  }
  for (const id of ['import-source-file','import-text','import-collection','import-mode','import-format']) {
    if ($(id)) $(id).disabled = committing;
  }
  if ($('import-mapping-grid')) $('import-mapping-grid').inert = committing;
  for (const id of ['import-undo-fix','import-reset-fixes']) {
    if ($(id)) $(id).disabled = busy || !!editLine;
  }
  if ($('import-issues')) $('import-issues').inert = busy;
}

function setImportBusy(busy) {
  importState.busy = busy;
  updateImportButtons();
}

function invalidateImportPreview() {
  importState.revision += 1;
  importState.plan = null;
  importState.busy = false;
  importState.corrections = new Map();
  clearImportIssues();
  if ($('import-preview-body')) $('import-preview-body').innerHTML = '';
  if ($('imp-count')) $('imp-count').textContent = '0';
  updateImportButtons();
}

const pageControlIds = ['first', 'prev', 'next', 'last'];
const duplicateCodes = new Set(['E_IMPORT_DUPLICATE_IN_SOURCE', 'E_IMPORT_ALREADY_MEMBER']);

function clearImportIssues() {
  ++importState.issueSeq;
  importState.issuePage = null;
  importState.editLine = null;
  importState.expired = false;
  if ($('import-issues')) $('import-issues').hidden = true;
  if ($('issue-table')) $('issue-table').innerHTML = '';
  if ($('fix-address')) $('fix-address').value = '';
}

function showImportIssues(plan, page, reason) {
  const panel = $('import-issues');
  if (!panel) return;
  const counts = plan.counts || {};
  const corrected = plan.corrected_count || 0;
  panel.hidden = !corrected && !counts.rejected && !counts.duplicates;
  $('import-fixes').hidden = !corrected;
  $('import-corrected').textContent = t('fix.corrected', {count:fmt(corrected)});
  $('import-fix-editor').hidden = true;
  $('import-issue-list').hidden = !counts.rejected && !counts.duplicates;
  if ($('import-issue-list').hidden) return;
  const state = $('import-issue-state');
  state.value = counts.rejected ? 'rejected' : 'duplicate';
  state.querySelector('[value="rejected"]').disabled = !counts.rejected;
  state.querySelector('[value="duplicate"]').disabled = !counts.duplicates;
  $('import-location-hint').textContent = t(plan.format === 'json' ? 'fix.json' : 'fix.lines');
  fillIssueReasons();
  if (page && state.value === page.state && (!reason || plan.reasons?.[reason])) {
    $('import-issue-reason').value = reason || '';
    loadImportIssues(page.offset);
  } else loadImportIssues();
}

function fillIssueReasons() {
  const duplicates = $('import-issue-state').value === 'duplicate';
  const reasons = Object.entries(importState.plan.reasons || {}).filter(([code,count]) =>
    count > 0 && duplicateCodes.has(code) === duplicates);
  setIssueReasons($('import-issue-reason'), reasons);
}

function setIssueReasons(target, reasons, selected = '') {
  target.innerHTML = `<option value="">${esc(t('fix.any'))}</option>` + reasons.map(([code,count]) =>
    `<option value="${esc(code)}">${esc(importReasonText(code))} · ${fmt(count)}</option>`).join('');
  target.value = selected;
}

function displayPageRange(prefix, label, page, empty = 'fix.none') {
  label.textContent = !page ? '…' : !page.rows.length ? t(empty)
    : t('fix.range', {start:fmt(page.offset + 1), end:fmt(page.offset + page.rows.length), count:fmt(page.matched)});
  for (const id of pageControlIds) {
    $(prefix + id).disabled = !page || (['first','prev'].includes(id)
      ? !page.offset : page.offset + page.limit >= page.matched);
  }
}

function bindPageControls(prefix, current, load) {
  for (const id of pageControlIds) {
    const button = $(prefix + id);
    button.onclick = () => {
      const data = current();
      if (!data || button.disabled) return;
      const last = Math.floor(Math.max(0, data.matched - 1) / data.limit) * data.limit;
      return load({first:0, prev:data.offset - data.limit, next:data.offset + data.limit, last}[id]);
    };
  }
}

async function loadImportIssues(offset = 0) {
  const plan = importState.plan;
  if (!plan || importState.expired) return;
  const seq = ++importState.issueSeq;
  const table = $('issue-table');
  const label = $('issue-page');
  const state = $('import-issue-state').value;
  const reason = $('import-issue-reason').value;
  importState.issuePage = null;
  displayPageRange('issue-', label, null);
  table.innerHTML = '';
  try {
    const data = await api('/api/import/issues', {batch_id:plan.batch_id, preview_token:plan.preview_token,
      state, reason, offset, limit:25});
    if (seq !== importState.issueSeq || plan !== importState.plan) return;
    if (data.batch_id !== plan.batch_id || data.state !== state) throw new Error();
    importState.issuePage = data;
    const rows = data.rows;
    displayPageRange('issue-', label, data);
    const lines = rows.map(row => {
      const action = state === 'rejected' ? `<button type="button" class="button light chip"
        data-fix-line="${row.line}">${esc(t('fix.edit', {line:row.line}))}</button>`
        : row.duplicate_of ? esc(t('fix.first', {line:row.duplicate_of})) : '—';
      return `<tr><td>${fmt(row.line)}</td><td>${esc(importReasonText(row.reason))}</td><td>${action}</td></tr>`;
    }).join('');
    table.innerHTML = rows.length ? `<table class="imp-table"><thead><tr>
      <th>${esc(t('imp.rows'))}</th><th>${esc(t('imp.reason'))}</th>
      <th>${esc(t(state === 'rejected' ? 'fix.correction' : 'fix.original'))}</th>
      </tr></thead><tbody>${lines}</tbody></table>` : '';
    table.scrollTop = 0;
    table.querySelectorAll('[data-fix-line]').forEach(button => {
      button.onclick = () => {
        if (seq !== importState.issueSeq || importState.busy) return;
        importState.editLine = Number(button.dataset.fixLine);
        $('import-issue-list').hidden = true;
        $('import-fix-editor').hidden = false;
        $('fix-prompt').textContent = t('fix.prompt', {line:importState.editLine});
        $('fix-status').textContent = '';
        $('fix-address').value = '';
        updateImportButtons();
        $('fix-address').focus();
      };
    });
  } catch (error) {
    if (seq !== importState.issueSeq || plan !== importState.plan) return;
    importState.expired = error.status === 409;
    label.textContent = t(importState.expired ? 'fix.expired' : 'fix.failed');
    updateImportButtons();
  }
}

function setupIssueBrowser() {
  if (!$('import-issues')) return;
  $('import-issue-state').onchange = () => { fillIssueReasons(); return loadImportIssues(); };
  $('import-issue-reason').onchange = () => loadImportIssues();
  bindPageControls('issue-', () => importState.issuePage, loadImportIssues);
  $('fix-cancel').onclick = () => {
    if (importState.busy) return;
    const line = importState.editLine;
    importState.editLine = null;
    $('import-issue-list').hidden = false;
    $('import-fix-editor').hidden = true;
    $('fix-address').value = '';
    updateImportButtons();
    $('issue-table').querySelector(`[data-fix-line="${line}"]`)?.focus();
  };
  $('fix-recheck').onclick = () => {
    if (!importState.editLine || importState.busy) return;
    const replacement = $('fix-address').value.trim();
    if (!replacement) { $('fix-status').textContent = t('fix.required'); return; }
    const next = new Map(importState.corrections);
    next.set(importState.editLine, replacement);
    return previewChanges(next);
  };
  $('fix-address').onkeydown = event => {
    if (event.isComposing || !['Enter','Escape'].includes(event.key)) return;
    event.preventDefault();
    $(event.key === 'Enter' ? 'fix-recheck' : 'fix-cancel').click();
  };
  $('import-undo-fix').onclick = () => {
    if (importState.busy || !importState.corrections.size) return;
    const previous = new Map(importState.corrections);
    previous.delete([...previous.keys()].at(-1));
    return previewChanges(previous);
  };
  $('import-reset-fixes').onclick = () => previewChanges(new Map());
}

function importNote(text) {
  const node = $('import-note');
  if (node) node.textContent = text || '';
}

function fillSelect(select, values, {value, label, empty}) {
  if (!select) return;
  const previous = value === undefined ? select.value : value;
  const options = [];
  if (empty) options.push(new Option(empty, ''));
  (values || []).forEach(item => {
    const itemValue = typeof item === 'string' ? item : item.id;
    const itemLabel = typeof item === 'string' ? item : (label ? label(item) : item.name || item.id);
    options.push(new Option(itemLabel, itemValue));
  });
  select.innerHTML = '';
  options.forEach(option => select.add(option));
  if (previous && options.some(option => option.value === previous)) select.value = previous;
}

function currentImportSource() {
  if (importState.source) return importState.source;
  const text = $('import-text')?.value || '';
  if (!text.trim()) return null;
  return {text, name: 'pasted list', channel: 'clipboard'};
}

function renderImportMapping(suggestion, problem) {
  const box = $('import-mapping');
  const grid = $('import-mapping-grid');
  if (!box || !grid) return;
  // `Preview.to_dict` sends `mapping_problem` as {missing, ambiguous}; the
  // picker only needs the proposal and the names it has to warn about.
  const suggestionMap = (suggestion && suggestion.mapping) || {};
  const missing = (problem && problem.missing) || [];
  const ambiguous = (problem && problem.ambiguous) || [];
  if (!suggestion) { box.hidden = true; return; }
  const columns = Array.isArray(suggestion.columns) ? suggestion.columns
    : Object.values(suggestionMap).filter(value => value !== null && value !== undefined);
  if (!columns.length) { box.hidden = true; return; }
  const roles = ['host', 'port', 'scheme', 'country'];
  grid.innerHTML = roles.map(role => {
    const chosen = suggestionMap[role];
    const warn = missing.includes(role) || ambiguous.includes(role);
    const chosenIndex = chosen === null || chosen === undefined ? -1
      : typeof chosen === 'number' ? chosen
      : columns.findIndex(name => String(name) === String(chosen));
    const options = [`<option value="">${esc(t('imp.mappingNone'))}</option>`]
      .concat(columns.map((name, index) => {
        const repeated = columns.filter(other => String(other) === String(name)).length > 1;
        const label = repeated || !name ? `${name || '—'} (#${index + 1})` : name;
        return `<option value="${index}"${chosenIndex === index ? ' selected' : ''}>${esc(label)}</option>`;
      }))
      .join('');
    return `<label${warn ? ' class="field-warn"' : ''}>
        <span>${esc(t('imp.mapping' + role.charAt(0).toUpperCase() + role.slice(1)))}</span>
        <select data-mapping-role="${esc(role)}">${options}</select>
      </label>`;
  }).join('');
  box.hidden = false;
}

function renderImportPreview(plan) {
  const body = $('import-preview-body');
  const counts = plan.counts || {};
  if (body) {
    const summary = t(plan.mode === 'replace' ? 'imp.summaryReplace' : 'imp.summary', {
      valid: fmt(counts.valid || 0), duplicates: fmt(counts.duplicates || 0),
      rejected: fmt(counts.rejected || 0), removed: fmt(counts.removed || 0)
    });
    const groups = [
      ['imp.added', counts.added || 0],
      ['imp.unchanged', counts.unchanged || 0],
      ['imp.removed', counts.removed || 0],
      ['imp.rejectedLines', counts.rejected || 0]
    ];
    const head = `<div class="imp-summary">
        <p class="imp-summary-line">${esc(summary)}</p>
        <p class="hint">${esc(t('imp.nothingWritten'))}</p>
        <div class="imp-counters">${groups.map(([key, value]) =>
          `<span class="imp-counter"><b>${esc(fmt(value))}</b><span>${esc(t(key))}</span></span>`).join('')}</div>
        <p class="hint">${esc(t('imp.batch'))}: <code>${esc(plan.batch_id)}</code> ·
          ${esc(t('imp.digest'))}: <code>${esc(String(plan.source?.digest || plan.source_digest || '').slice(0, 16))}</code> ·
          ${esc(plan.format || 'txt')}</p>
      </div>`;
    body.innerHTML = head;
  }

  const hasChanges = counts.added || counts.removed;
  updateImportButtons();
  importNote(emptyReplacement(plan) ? t('fix.emptyReplace') : counts.rejected
    ? t('imp.partial', {count:fmt(counts.rejected)}) : hasChanges ? '' : t('imp.noChanges'));
}

function importReasonText(reason) {
  const map = {
    E_IMPORT_DUPLICATE_IN_SOURCE: 'imp.duplicateInSource',
    E_IMPORT_ALREADY_MEMBER: 'imp.alreadyMember',
    E_IMPORT_FORMAT: 'imp.formatError',
    E_IMPORT_CREDENTIALS: 'imp.credentials',
    E_IMPORT_HOSTNAME: 'imp.hostname',
    E_IMPORT_PRIVATE: 'imp.private',
    E_IMPORT_MISSING_FIELD: 'imp.missingField'
  };
  const key = map[reason];
  return key ? t(key) : (reason || '');
}

function mappingFromForm() {
  const grid = $('import-mapping-grid');
  if (!grid || grid.closest('#import-mapping').hidden) return null;
  const mapping = {};
  grid.querySelectorAll('[data-mapping-role]').forEach(node => {
    mapping[node.dataset.mappingRole] = node.value === '' ? null : Number(node.value);
  });
  return (mapping.host !== null && mapping.port !== null) ? mapping : null;
}

async function runImportPreview() {
  if (importState.editLine || importState.busy) return;
  return previewChanges(importState.corrections);
}

async function previewChanges(corrections) {
  if (importState.busy) return;
  const source = currentImportSource();
  if (!source) { invalidateImportPreview(); importNote(t('imp.needFile')); return; }
  const revision = ++importState.revision;
  const mapping = mappingFromForm() || importState.mapping;
  const editing = importState.editLine;
  const previous = importState.plan;
  const page = editing ? importState.issuePage : null;
  const reason = editing ? $('import-issue-reason').value : '';
  setImportBusy(true);
  try {
    const plan = await api('/api/import/preview', {
      collection: $('import-collection')?.value || '',
      format: $('import-format')?.value || null,
      mode: $('import-mode')?.value || 'merge',
      mapping, text:source.text, name:source.name, channel:source.channel, compact:true,
      previous_token:previous?.preview_token,
      corrections:Array.from(corrections, ([line,replacement]) => ({line,replacement}))
    });
    if (revision !== importState.revision) return;
    clearImportIssues();
    importState.plan = plan;
    importState.source = source;
    importState.mapping = mapping;
    importState.corrections = corrections;
    renderImportMapping(plan.mapping_suggestion, plan.mapping_problem);
    renderImportPreview(plan);
    showImportIssues(plan, page, reason);
    if (previous && plan.corrected_count) {
      $('import-corrected').textContent += ' · ' + t('fix.delta', {
        before:fmt(previous.counts.rejected), after:fmt(plan.counts.rejected)
      });
    }
    if ($('imp-count')) $('imp-count').textContent = fmt(plan.counts.total);
    if (plan.needs_mapping) importNote(t('imp.needMapping'));
    if (editing) $('import-corrected')?.scrollIntoView?.({block:'nearest'});
  } catch (error) {
    if (revision !== importState.revision) return;
    if (editing) {
      // A refused correction never replaces the last valid preview.
      $('fix-status').textContent = error.message || t('fix.failed');
    } else {
      importState.plan = null;
      clearImportIssues();
      if ($('import-preview-body')) $('import-preview-body').innerHTML = '';
      if ($('imp-count')) $('imp-count').textContent = '0';
      importNote(error.message || t('fix.failed'));
    }
  } finally {
    if (revision === importState.revision) setImportBusy(false);
  }
}

async function runImportCommit() {
  const plan = importState.plan;
  if (!plan || importState.busy || importState.expired || importState.editLine || $('import-commit')?.disabled) return;
  const target = $('import-collection')?.value;
  if (target && plan.collection_id !== target) {
    invalidateImportPreview();
    importNote(t('fix.expired'));
    return;
  }
  const counts = plan.counts;
  const warnings = [];
  if (counts.rejected) warnings.push(t('imp.partial', {count:fmt(counts.rejected)}));
  if (plan.mode === 'replace' && counts.removed) {
    const list = $('import-collection')?.selectedOptions?.[0]?.textContent || plan.collection_id;
    warnings.push(t('fix.removal', {count:fmt(counts.removed), list}));
  }
  if (warnings.length && !confirm(warnings.join('\n\n'))) return;
  importState.committing = true;
  setImportBusy(true);
  try {
    const report = await api('/api/import/commit', {
      compact:true, batch_id:plan.batch_id, preview_token:plan.preview_token,
      allow_partial:counts.rejected > 0, confirm_removed:counts.removed, include_members:false
    });
    const data = report.counts || {};
    const summary = t('imp.applied', {added:fmt(data.added || 0), removed:fmt(data.removed || 0),
      rejected:fmt(data.rejected || 0)});
    const reportBox = $('import-report');
    if (reportBox) {
      const shown = report.rejected_lines || [];
      reportBox.innerHTML = `<div class="imp-summary">
        <p class="imp-summary-line">${esc(summary)}</p>
        <p class="hint">${esc(report.replayed ? t('imp.replayed') : t('imp.batch') + ' · ' + report.batch_id)}</p>
        ${shown.length ? `<p class="hint">${esc(t('fix.skipped', {shown:fmt(shown.length), total:fmt(data.rejected)}))} · ${esc(shown.join(', '))}</p>` : ''}
        <div><button type="button" class="button light chip" data-import-batch="${esc(report.batch_id)}">${esc(t('imports.open'))}</button></div>
      </div>`;
    }
    toast(summary);
    importState.plan = null;
    clearImportIssues();
    if ($('import-preview-body')) $('import-preview-body').innerHTML = '';
    importNote('');
    await loadCollections();
  } catch (error) {
    if (error.status === 409) importState.expired = true;
    importNote(importState.expired ? t('fix.expired') : error.message);
  } finally {
    importState.committing = false;
    setImportBusy(false);
  }
}

// Recovery only creates a separate collection. No addresses from the report
// or changes to the current import draft are needed in the browser.
function setupListRecovery(historyPanel, currentReport) {
  const panel = $('restore-list'), launch = $('imports-recover');
  if (!panel || !launch) return;
  const name = $('restore-list-name'), scope = $('restore-list-scope');
  const status = $('restore-list-status'), counts = $('restore-list-counts');
  const check = $('restore-list-preview'), create = $('restore-list-create');
  const close = $('restore-list-close'), view = $('restore-list-view');
  let session = null, plan = null, writing = false, seq = 0;

  function reset() {
    ++seq;
    plan = null;
    create.hidden = create.disabled = true;
    check.hidden = false;
    check.disabled = !name.value.trim();
    counts.innerHTML = '';
    status.textContent = t(check.disabled ? 'col.newName' : 'restoreList.review');
  }

  function showError(error, saving) {
    reset();
    const key = error.code === 'name_conflict' ? 'nameConflict'
      : error.status === 409 ? 'changed' : saving ? 'uncertain' : 'failed';
    status.textContent = t('restoreList.' + key);
  }

  async function preview() {
    if (!session || writing || session.created) return;
    reset();
    if (check.disabled) return;
    const request = seq;
    const input = {batch:session.batch, name:name.value.trim(), scope:scope.value};
    check.disabled = true;
    status.textContent = t('activity.loading');
    try {
      const result = await api('/api/import/history/recovery-preview', input);
      if (request !== seq || !panel.open) return;
      const n = result.counts;
      const keys = ['removed', 'returned', 'unavailable', 'missing', 'selected'];
      if (result.batch !== input.batch || result.name !== input.name || result.scope !== input.scope
          || keys.some(k => !Number.isSafeInteger(n[k]) || n[k] < 0)
          || n.removed !== n.returned + n.unavailable + n.missing
          || n.selected !== n.missing + (input.scope === 'all' ? n.returned : 0)
          || (n.selected && !result.preview_token)) throw new Error();
      counts.innerHTML = keys.map(k => `<div class="maint-row"><span>${esc(t('restoreList.' + k))}</span>
        <strong>${fmt(n[k])}</strong></div>`).join('');
      check.disabled = false;
      if (!n.selected) {
        status.textContent = t(n.returned ? 'restoreList.already' : 'restoreList.unavailableAll');
        return;
      }
      plan = {...input, preview_token:result.preview_token, confirm_count:n.selected};
      status.textContent = t('restoreList.ready', {name:input.name, count:fmt(n.selected)});
      create.textContent = t('restoreList.create');
      create.hidden = create.disabled = false;
    } catch (error) {
      if (request === seq && panel.open) showError(error, false);
    }
  }

  launch.onclick = () => {
    const data = currentReport();
    if (panel.open || writing || data?.batch?.state !== 'committed' ||
        data.mode !== 'replace' || !data.counts.removed) return;
    const row = data.batch;
    session = {batch:row.id};
    $('restore-list-fields').hidden = false;
    $('restore-list-source').textContent = [row.collection_name || row.collection_id, row.id].join(' · ');
    name.value = t('restoreList.defaultName', {id:row.id});
    scope.value = 'missing';
    view.hidden = true;
    panel.showModal();
    panel.scrollTop = 0;
    name.focus();
    return preview();
  };
  name.oninput = () => { if (!writing) reset(); };
  name.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing && !check.disabled) {
      event.preventDefault();
      return preview();
    }
  };
  scope.onchange = check.onclick = preview;
  create.onclick = async () => {
    if (!panel.open || !plan || writing) return;
    if (plan.name !== name.value.trim() || plan.scope !== scope.value) { reset(); return; }
    const current = session, body = plan;
    plan = null;
    writing = close.disabled = create.disabled = check.disabled = scope.disabled = name.disabled = true;
    status.textContent = t('restoreList.saving');
    try {
      const result = await api('/api/import/history/recover', body);
      if (result.kind !== 'private' || !result.collection || result.name !== body.name ||
          result.members !== body.confirm_count) throw new Error();
      // Refresh all selectors even if the user left Sources while the write completed.
      await loadCollections();
      if (current !== session || !panel.open) return;
      current.created = result.collection;
      status.textContent = t('restoreList.done', {name:result.name, count:fmt(result.members)});
      $('restore-list-fields').hidden = check.hidden = create.hidden = true;
      view.hidden = false;
      view.focus();
    } catch (error) {
      if (current === session && panel.open) showError(error, true);
    } finally {
      writing = close.disabled = scope.disabled = name.disabled = false;
      create.disabled = true;
    }
  };
  view.onclick = async () => {
    const id = session?.created;
    if (!id || writing) return;
    panel.close();
    historyPanel.close();
    await loadCollections(id);
    const box = $('collection-members-box');
    if (box?.open && collectionsState.detailId === id) {
      $('collection-browse').focus({preventScroll:true});
      box.scrollIntoView({block:'start'});
    }
  };
  close.onclick = () => { if (!writing) panel.close(); };
  panel.addEventListener('cancel', event => { if (writing) event.preventDefault(); });
  panel.addEventListener('close', () => {
    if (panel.open) return;
    ++seq;
    plan = session = null;
    name.value = counts.innerHTML = status.textContent = $('restore-list-source').textContent = '';
  });
}

// The saved report is read-only. Browsing it never replaces the live import preview.
function setupImportHistory() {
  const panel = $('import-history');
  if (!panel) return;
  const search = $('imports-search'), state = $('imports-state'), collection = $('imports-list');
  const summary = $('imports-summary'), reason = $('imports-reason'), download = $('imports-download');
  const entries = $('imports-entries'), range = $('imports-range'), error = $('imports-error');
  let seq = 0, timer, batch = '', page = null, listOffset = 0;
  const active = request => request === seq && panel.open;
  setupListRecovery(panel, () => page);
  const batchTitle = row => [row.collection_name || row.collection_id, t('imports.' + row.state),
    row.created_at == null ? '—' : new Date(row.created_at * 1000).toLocaleString(lang)].join(' · ');
  const batchInfo = row => [row.id, t('imp.historyRevision') + ' ' + (row.revision ?? '—')].join(' · ');

  function renderReport(data, filter) {
    const {counts, available, mode, format} = data;
    const applied = data.batch.state === 'committed';
    $('imports-recover').hidden = !(applied && mode === 'replace' && counts.removed > 0);
    const result = applied ? t('imp.applied', {added:fmt(counts.added), removed:fmt(counts.removed),
      rejected:fmt(counts.rejected)}) : t('imports.rolledBack', {count:fmt(counts.rejected)});
    const meta = [format.toUpperCase(), t('imports.' + mode), t('imp.rows') + ' ' + fmt(counts.total),
      t('fix.duplicates') + ' ' + fmt(counts.duplicates)].join(' · ');
    summary.innerHTML = `<strong>${esc(batchTitle(data.batch))}</strong>
      <span class="hint">${esc(batchInfo(data.batch))}</span>
      <span class="hint">${esc(meta)}</span><span>${esc(result)}</span>
      ${available < counts.rejected ? `<span>${esc(t('imports.incomplete',
        {count:fmt(available), total:fmt(counts.rejected)}))}</span>` : ''}
      ${available ? `<span class="hint">${esc(t(format === 'json' ? 'fix.json' : 'fix.lines'))}</span>` : ''}`;
    summary.hidden = false;
    $('imports-diagnostics').hidden = !available;
    $('imports-pager').hidden = !available;
    if (!available) return;
    setIssueReasons(reason, Object.entries(data.reasons), filter);
    download.textContent = t('imports.download', {count:fmt(data.matched)});
    download.disabled = !data.matched;
    entries.innerHTML = !data.rows.length ? '' : `<table class="imp-table">
      <thead><tr><th>${esc(t('imp.rows'))}</th><th>${esc(t('imp.reason'))}</th></tr></thead>
      <tbody>${data.rows.map(row => `<tr><td>${fmt(row.line)}</td><td>${esc(importReasonText(row.reason))}</td></tr>`).join('')}</tbody></table>`;
  }

  function renderList(data, restore) {
    listOffset = data.offset;
    entries.innerHTML = data.rows.map((row,index) => `<div class="maint-row">
      <div class="imports-description"><strong>${esc(batchTitle(row))}</strong>
        <p class="hint">${esc(batchInfo(row))}</p></div>
      <button type="button" class="button light chip" data-report-index="${index}">${esc(t('imports.open'))}</button>
    </div>`).join('');
    entries.querySelectorAll('[data-report-index]').forEach(button => {
      const row = data.rows[Number(button.dataset.reportIndex)];
      button.onclick = () => openBatch(row.id);
      if (row.id === restore) button.focus();
    });
  }

  function invalidate() {
    clearTimeout(timer);
    ++seq;
    page = null;
    $('imports-recover').hidden = true;
    download.disabled = true;
    entries.innerHTML = '';
    error.textContent = '';
    displayPageRange('imports-', range, null);
  }

  async function load(offset = 0, restore = '') {
    invalidate();
    const request = seq;
    const filter = reason.value;
    const filters = {q:search.value.trim(), collection:collection.value, state:state.value};
    const params = new URLSearchParams(batch ? {batch, reason:filter} : filters);
    params.set('offset', offset);
    params.set('limit', 25);
    $('imports-pager').hidden = false;
    try {
      const data = await api('/api/import/history' + (batch ? '/report?' : '?') + params);
      if (!active(request)) return;
      if (batch && data.batch.id !== batch) throw new Error();
      displayPageRange('imports-', range, data, filters.q || filters.collection || filters.state !== 'all'
        || batch ? 'fix.none' : 'imp.historyEmpty');
      entries.scrollTop = 0;
      if (batch) renderReport(data, filter);
      else renderList(data, restore);
      page = data;
    } catch {
      if (!active(request)) return;
      summary.hidden = $('imports-diagnostics').hidden = $('imports-pager').hidden = true;
      error.textContent = t(batch ? 'imports.reportError' : 'imports.historyError');
    }
  }

  function openBatch(id) {
    const restore = batch;
    batch = id;
    $('imports-title').textContent = t(id ? 'imports.report' : 'imp.history');
    $('imports-filters').hidden = $('imports-clear').hidden = !!id;
    $('imports-back').hidden = !id;
    summary.hidden = $('imports-diagnostics').hidden = true;
    reason.value = '';
    panel.scrollTop = 0;
    (id ? $('imports-back') : search).focus();
    return load(id ? 0 : listOffset, restore);
  }

  function reset() {
    search.value = collection.value = '';
    state.value = 'all';
    listOffset = 0;
  }
  function open(id = '') {
    if (panel.open) return;
    fillSelect(collection, collectionsState.items, {empty:t('activity.any')});
    reset();
    panel.showModal();
    return openBatch(id);
  }

  $('imp-refresh').onclick = () => open();
  $('import-report').onclick = event => {
    const id = event.target.closest('[data-import-batch]')?.dataset.importBatch;
    if (id) return open(id);
  };
  $('imports-close').onclick = () => panel.close();
  panel.addEventListener('close', () => {
    if (panel.open) return;
    invalidate();
    batch = '';
    summary.innerHTML = '';
  });
  $('imports-back').onclick = () => openBatch('');
  $('imports-refresh').onclick = () => load(page?.offset || 0);
  $('imports-clear').onclick = () => { reset(); return load(); };
  search.oninput = () => { invalidate(); timer = setTimeout(() => load(), 220); };
  search.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); return load(); }
  };
  collection.onchange = state.onchange = reason.onchange = () => load();
  bindPageControls('imports-', () => page, load);
  download.onclick = async () => {
    if (!batch || !page?.matched || download.disabled) return;
    const request = seq;
    const params = new URLSearchParams({batch, reason:reason.value});
    download.disabled = true;
    error.textContent = '';
    try {
      const res = await api('/api/import/history/rejections.csv?' + params, undefined, {download:true});
      if (!res.ok || !res.headers.get('Content-Type')?.startsWith('text/csv')) throw new Error();
      const blob = await res.blob();
      if (active(request)) await saveAsFallback(blob, 'import-issues.csv');
    } catch {
      if (active(request)) error.textContent = t('imports.csvError');
    } finally {
      if (active(request)) download.disabled = false;
    }
  };
}

function setupImportListeners() {
  setupIssueBrowser();
  const file = $('import-source-file');
  if (file) file.onchange = async () => {
    const chosen = file.files?.[0];
    file.value = '';
    if (!chosen || importState.committing) return;
    resetImportSource();
    const revision = importState.revision;
    if (chosen.size > 20 * 1024 * 1024) { importNote(t('fix.size')); return; }
    setImportBusy(true);
    try {
      const text = await chosen.text();
      if (revision !== importState.revision) return;
      importState.source = {text, name:chosen.name, channel:'file'};
      if ($('import-paste-box')) $('import-paste-box').open = false;
      setImportBusy(false);
      return runImportPreview();
    } catch (error) {
      if (revision !== importState.revision) return;
      setImportBusy(false);
      importNote(error.message || t('fix.failed'));
    }
  };
  if ($('import-text')) $('import-text').oninput = resetImportSource;
  const mapping = $('import-mapping-grid');
  if (mapping) mapping.onchange = () => {
    importState.mapping = null;
    invalidateImportPreview();
  };
  if ($('import-preview')) $('import-preview').onclick = runImportPreview;
  if ($('import-commit')) $('import-commit').onclick = runImportCommit;
  for (const id of ['import-collection','import-mode','import-format']) {
    const node = $(id);
    if (!node) continue;
    node.onchange = () => {
      if (importState.committing) return;
      if (id === 'import-format') {
        importState.mapping = null;
        if ($('import-mapping')) $('import-mapping').hidden = true;
      }
      const corrections = importState.corrections;
      invalidateImportPreview();
      if (id === 'import-mode') importState.corrections = corrections;
      if (currentImportSource()) return runImportPreview();
    };
  }
}

function resetImportSource() {
  if (importState.committing) return;
  importState.source = null;
  importState.mapping = null;
  if ($('import-mapping')) $('import-mapping').hidden = true;
  if ($('import-report')) $('import-report').innerHTML = '';
  invalidateImportPreview();
  importNote('');
}

// ---------------------------------------------------------------------------
// Pools and schedules
// ---------------------------------------------------------------------------

let poolsState = {pools: [], selected: null, collections: [], profiles: []};

function poolStateBadge(state) {
  const map = {
    ready: 'pass', empty: 'subtle', error: 'fail', paused: 'subtle', degraded: 'warn'
  };
  const cls = map[state] || 'muted';
  return `<span class="badge ${cls}">${esc(state || '—')}</span>`;
}

// `served` is what a client is actually served from and is the only number
// that may be compared with `desired`.  Everything else -- members resting,
// members waiting for a measurement, members out of service -- is a different
// thing and is shown as itself; adding them up once produced `served=7` next
// to `desired=3`, which reads as a pool three times too big.  The unit says
// what one of them is: five addresses in one pool, five distinct exit
// addresses in another, and the number alone cannot tell them apart.
const POOL_PHASES = ['active', 'reserve', 'probation', 'cooldown', 'prefiltered', 'blocked'];

// The three helpers below build a key and fall back to the raw value when the
// module names something this dictionary has not heard of, so a new phase or
// a new counting unit shows its own name instead of the key.
function poolUnit(row) {
  const key = `pool.unit.${(row && row.count_unit) || 'endpoint'}`;
  const label = t(key);
  return label === key ? String((row && row.count_unit) || 'endpoint') : label;
}

function poolPhases(row) {
  const counts = (row && row.counts) || {};
  return POOL_PHASES
    .filter(phase => counts[phase])
    .map(phase => {
      const key = `pool.phase.${phase}`;
      const label = t(key);
      const text = label === key ? phase : label;
      return `<span class="badge subtle" title="${esc(text)}">${esc(text)} ${fmt(counts[phase])}</span>`;
    })
    .join(' ');
}

function renderPools(view) {
  document.dispatchEvent?.(new Event('pwb:pools-updated'));
  poolsState.pools = view.pools || [];
  poolsState.collections = view.collections || [];
  poolsState.profiles = view.profiles || [];
  const list = $('pool-list');
  fillSelect($('pool-collection'), poolsState.collections,
    {empty: t('pool.collection'), label: item => `${item.name} (${item.kind})`});
  if (list) {
    list.innerHTML = poolsState.pools.length ? poolsState.pools.map(row => `
      <div class="catalog-row pool-row" data-pool-id="${esc(row.id)}">
        <div class="catalog-cell catalog-cell-source">
          <strong>${esc(row.id)}</strong>
          <div class="catalog-id">${esc(row.collection_id)} · ${esc(row.profile_id)} r${esc(row.profile_revision)}</div>
        </div>
        <div class="catalog-cell catalog-cell-state">
          <span class="badge ${row.served >= row.desired ? 'pass' : (row.ready_for_clients ? 'warn' : 'fail')}">${
            esc(fmt(row.served))} / ${esc(fmt(row.desired))} ${esc(poolUnit(row))}</span>
          ${poolStateBadge(row.state)}
          ${row.ready_for_clients ? `<span class="badge pass">${esc(t('pool.ready'))}</span>` : ''}
          <div>${poolPhases(row)}</div>
        </div>
        <div class="catalog-cell catalog-cell-choice">
          <div class="catalog-actions">
          <button class="button chip" data-pool-select="${esc(row.id)}">${esc(t('pool.select'))}</button>
          </div>
        </div>
      </div>`).join('') : `<p class="hint">${esc(t('pool.empty'))}</p>`;
  }
  const count = $('pool-count');
  if (count) count.textContent = fmt(poolsState.pools.length);
  const nav = $('nav-pool-count');
  if (nav) nav.textContent = fmt(poolsState.pools.length);
  list && list.querySelectorAll('[data-pool-select]').forEach(button => {
    button.onclick = () => selectPool(button.dataset.poolSelect);
  });
  const schedPools = $('sched-pool');
  if (schedPools) {
    fillSelect(schedPools, poolsState.pools.map(row => row.id), {empty: '—'});
  }
  const gwPools = $('gwb-pool');
  if (gwPools) fillSelect(gwPools, poolsState.pools.map(row => row.id), {empty: t('gwb.unbound')});
}

async function selectPool(poolId) {
  poolsState.selected = poolId;
  const box = $('pool-detail-box');
  if (box) box.open = true;
  try {
    const view = await api('/api/pools?id=' + encodeURIComponent(poolId));
    const status = view.status || {};
    const targets = $('pool-targets');
    if (targets) {
      targets.innerHTML = `
        <label><span>${esc(t('pool.desired'))}</span>
          <input type="number" id="pool-target-desired" min="0" max="1000" value="${esc(status.desired || 0)}"></label>
        <label><span>${esc(t('pool.reserve'))}</span>
          <input type="number" id="pool-target-reserve" min="0" max="1000" value="${esc(status.reserve || 0)}"></label>
        <label><span>${esc(t('pool.minimum') || 'Minimum')}</span>
          <input type="number" id="pool-target-minimum" min="0" max="1000" value="${esc(status.minimum || 0)}"></label>`;
    }
    const actions = $('pool-actions');
    if (actions) {
      actions.innerHTML = `
        <button class="button primary" data-pool-action="start">${esc(t('pool.start'))}</button>
        <button class="button light" data-pool-action="refill">${esc(t('pool.refill'))}</button>
        <button class="button light" data-pool-action="recheck">${esc(t('pool.recheck'))}</button>
        <button class="button light" data-pool-action="pause">${esc(t('pool.pause'))}</button>
        <button class="button light" data-pool-action="target">${esc(t('pool.saveTarget'))}</button>`;
      actions.querySelectorAll('[data-pool-action]').forEach(button => {
        button.onclick = () => runPoolAction(poolId, button.dataset.poolAction, button);
      });
    }
    const members = $('pool-members');
    if (members) {
      const rows = view.members || [];
      members.innerHTML = rows.length ? rows.map(member => `
        <div class="catalog-row">
          <div class="catalog-cell catalog-cell-source">
            <strong class="mono">${esc(member.endpoint_id)}</strong>
            <div class="catalog-id">${esc(member.state)} · ${esc(humanWhen(member.admitted_at))}</div>
          </div>
          <div class="catalog-cell catalog-cell-choice">
            <div class="catalog-actions">
              <button class="button chip" data-pool-member="${esc(member.endpoint_id)}">${esc(t('pool.removeMember'))}</button>
            </div>
          </div>
        </div>`).join('') : `<p class="hint">${esc(t('pool.noMembers'))}</p>`;
      members.querySelectorAll('[data-pool-member]').forEach(button => {
        button.onclick = () => runPoolAction(poolId, 'member-remove', button, button.dataset.poolMember);
      });
    }
    // The counts a user compares with the target are: in service, in reserve,
    // on probation, resting.  A shortfall is a number and a reason, and the
    // reason is the actionable part, so it gets its own line per code.
    const reasons = $('pool-reasons');
    if (reasons) {
      const list = status.deficit_reasons || [];
      reasons.innerHTML = list.length
        ? list.map(item => `<div class="pool-reason"><span class="badge warn">${esc(item.code)}</span>
            <span>${esc(fmt(item.count))}</span>
            <span class="text-muted">${esc(t('pool.reasonAction'))}</span></div>`).join('')
        : `<p class="hint">${esc(t('pool.noDeficit'))}</p>`;
    }
    const counts = $('pool-counts');
    if (counts) counts.innerHTML = poolPhases(status);
    const note = $('pool-note');
    if (note) {
      const summary = (status.deficit_reasons || []).map(item => `${item.code} (${item.count})`).join(', ');
      note.textContent = [status.deficit_reason, summary].filter(Boolean).join(' · ')
        || t('pool.onTarget', {served: fmt(status.served || 0), desired: fmt(status.desired || 0)});
    }
  } catch (error) {
    toast(error.message, true);
  }
}

async function runPoolAction(poolId, action, button, endpointId) {
  if (button) button.disabled = true;
  try {
    const body = {id: poolId, action};
    if (action === 'target') {
      body.desired = Number(($('pool-target-desired') || {}).value || 0);
      body.reserve = Number(($('pool-target-reserve') || {}).value || 0);
      body.minimum = Number(($('pool-target-minimum') || {}).value || 0);
    }
    if (action === 'member-remove') body.endpoint_id = endpointId;
    const result = await api('/api/pools/action', body);
    const status = result.status || {};
    if (action === 'recheck') {
      toast(t('pool.rechecked', {count: fmt(result.items || 0)}));
    } else if (action === 'start') {
      toast(t('pool.started'));
    } else if (action === 'pause') {
      toast(t('pool.paused'));
    } else if (action === 'target') {
      toast(t('pool.targetSaved'));
    } else {
      toast(t('pool.refilled', {served: fmt(status.served || 0), desired: fmt(status.desired || 0)}));
    }
    await loadPools();
    if (poolsState.selected) await selectPool(poolsState.selected);
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

async function loadPools() {
  try {
    const view = await api('/api/pools');
    renderPools(view);
    if (poolsState.selected && poolsState.pools.some(row => row.id === poolsState.selected)) {
      await selectPool(poolsState.selected);
    }
  } catch (error) {
    console.error(error);
  }
}

function setupPoolsListeners() {
  if ($('pool-refresh')) $('pool-refresh').onclick = loadPools;
  if ($('pool-create')) $('pool-create').onclick = async () => {
    const button = $('pool-create');
    button.disabled = true;
    try {
      const result = await api('/api/pools/create', {
        id: (($('pool-name') || {}).value || '').trim(),
        collection_id: (($('pool-collection') || {}).value || '') || undefined,
        desired: Number(($('pool-desired') || {}).value || 1),
        minimum: Number(($('pool-minimum') || {}).value || 0),
        reserve: Number(($('pool-reserve') || {}).value || 0)
      });
      const note = $('pool-note');
      if (note) note.textContent = result.pool.id;
      if ($('pool-name')) $('pool-name').value = '';
      await loadPools();
      await selectPool(result.pool.id);
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
}

function renderSchedules(view) {
  document.dispatchEvent?.(new Event('pwb:pools-updated'));
  const list = $('sched-list');
  const rows = view.schedules || [];
  if (list) {
    list.innerHTML = rows.length ? rows.map(row => `
      <div class="catalog-row">
        <div class="catalog-cell catalog-cell-source">
          <strong>${esc(row.id)}</strong>
          <div class="catalog-id">${esc(t('sched.interval'))}: ${esc(fmt(row.interval_minutes))} ·
            ${esc(row.timezone)}${row.pool_id ? ' · ' + esc(row.pool_id) : ''}</div>
          <div class="catalog-id">${esc(t('sched.next'))}: ${
            row.next_at ? esc(new Date(row.next_at * 1000).toLocaleString() + ' · ' + humanWhen(row.next_at))
                        : esc(t('sched.noNext'))} (${esc(row.next_reason || '')})</div>
          <div class="catalog-id">${esc(t('sched.runs'))}: ${esc(fmt(row.runs))} ·
            ${esc(t('sched.skipped'))}: ${esc(fmt(row.skipped))} ·
            ${esc(t('sched.last'))}: ${esc(row.last_run_at ? humanWhen(row.last_run_at) : t('keys.never'))}</div>
          <div class="catalog-id">${esc(schedCounters(row))}</div>
        </div>
        <div class="catalog-cell catalog-cell-state">
          <span class="badge ${row.enabled ? 'pass' : 'subtle'}">${esc(row.enabled ? t('sched.enabled') : t('sched.disabled'))}</span>
          ${row.paused ? `<span class="badge warn">${esc(t('sched.paused'))}</span>` : ''}
        </div>
        <div class="catalog-cell catalog-cell-choice">
          <div class="catalog-actions">
            <button class="button chip" data-sched-action="${row.enabled ? 'disable' : 'enable'}" data-sched-id="${esc(row.id)}">${esc(row.enabled ? t('sched.disable') : t('sched.enable'))}</button>
            <button class="button chip" data-sched-action="${row.paused ? 'resume' : 'pause'}" data-sched-id="${esc(row.id)}">${esc(row.paused ? t('sched.resume') : t('sched.pause'))}</button>
            <button class="button chip" data-sched-action="run-now" data-sched-id="${esc(row.id)}"${row.paused || !row.enabled ? ' disabled title="' + esc(t('sched.runBlocked')) + '"' : ''}>${esc(t('sched.runNow'))}</button>
            <button class="button danger chip" data-sched-action="remove" data-sched-id="${esc(row.id)}">${esc(t('sched.remove'))}</button>
          </div>
        </div>
      </div>`).join('') : `<p class="hint">${esc(t('sched.empty'))}</p>`;
    list.querySelectorAll('[data-sched-action]').forEach(button => {
      button.onclick = () => runScheduleAction(button.dataset.schedId, button.dataset.schedAction, button);
    });
  }
  const count = $('sched-count');
  if (count) count.textContent = fmt(rows.length);
  // A pause and a daily budget that vanish on the next launch are worse than
  // an absent limit: the user reads the counter and trusts it.  The store says
  // which of the two it can hold, and the page says so in words.
  const persistence = $('sched-persistence');
  if (persistence) {
    const kept = view.persistence || {};
    const lost = kept.lost_on_restart || [];
    persistence.textContent = lost.length
      ? t('sched.lostOnRestart', {names: lost.join(', ')})
      : t('sched.keepsRuntime');
  }
}

function schedCounters(row) {
  const counters = row.counters || {};
  const parts = Object.keys(counters)
    .filter(key => typeof counters[key] === 'number' && counters[key])
    .map(key => `${key} ${fmt(counters[key])}`);
  parts.push(`${t('sched.overdue')} ${fmt(row.overdue || 0)}`);
  const latest = row.recent?.[0]?.counters_json;
  if (typeof latest === 'string') {
    // Older, damaged and non-check run records need no history label.
    let saved;
    try { saved = JSON.parse(latest); } catch {}
    if (Number.isSafeInteger(saved?.quarantine_skipped) && saved.quarantine_skipped > 0) {
      parts.push(t('workspace.pause.skipped') + ' ' + fmt(saved.quarantine_skipped));
      const until = saved.quarantine_until;
      if (Number.isFinite(until) && until > Date.now() / 1000 && until < 8640000000000) {
        parts.push(t('workspace.pause.earliest') + ' ' + new Date(until * 1000).toLocaleString(lang));
      }
    }
  }
  if (row.pause_reason) parts.push(`${t('sched.pauseReason')}: ${row.pause_reason}`);
  return parts.join(' · ');
}

async function runScheduleAction(scheduleId, action, button) {
  if (action === 'remove' && !confirm(t('sched.remove') + ' ' + scheduleId + '?')) return;
  if (button) button.disabled = true;
  try {
    const result = await api('/api/schedules/action', {id: scheduleId, action});
    if (action === 'remove') toast(t('sched.removed'));
    else if (action === 'run-now') toast(t('sched.runQueued', {id: result.run_id || scheduleId}));
    else if (action === 'pause') toast(t('sched.pausedNow'));
    else if (action === 'resume') toast(t('sched.resumedNow'));
    await loadSchedules();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

async function loadSchedules() {
  try {
    renderSchedules(await api('/api/schedules'));
  } catch (error) {
    console.error(error);
  }
}

function setupScheduleListeners() {
  if ($('sched-create')) $('sched-create').onclick = async () => {
    const button = $('sched-create');
    button.disabled = true;
    try {
      const result = await api('/api/schedules/action', {
        action: 'add',
        id: (($('sched-name') || {}).value || '').trim(),
        interval_minutes: Number(($('sched-interval') || {}).value || 60),
        timezone: (($('sched-timezone') || {}).value || 'UTC').trim(),
        pool_id: (($('sched-pool') || {}).value || '') || null
      });
      const note = $('sched-note');
      if (note) note.textContent = result.id;
      if ($('sched-name')) $('sched-name').value = '';
      await loadSchedules();
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
}

// ---------------------------------------------------------------------------
// Jobs: the durable record of a run
// ---------------------------------------------------------------------------
//
// A button is enabled only from a state the action is legal from, so the page
// cannot offer "pause" to a finished job and then have to explain the refusal.
// The legality is the store's transition table, not a guess: `states` in the
// answer names the vocabularies, and the map below is the same one the CLI
// follows.

const JOB_ACTIONS = {
  pause:   {from: ['created', 'queued', 'running'], to: 'paused'},
  resume:  {from: ['paused'], to: 'queued'},
  cancel:  {from: ['created', 'queued', 'running', 'paused'], to: 'cancelled'},
  retry:   {from: ['partial', 'failed', 'cancelled', 'timed_out'], to: 'queued'}
};

const jobsState = {view: null, selected: '', offset: 0, onlyPaused: false,
  eventRequest: 0, eventFilter: 'all', eventBusy: false,
  request: 0, summaryRequest: 0, paused: 0, timer: null};

function jobStateBadge(state) {
  const cls = ['succeeded'].includes(state) ? 'pass'
    : ['failed', 'timed_out', 'cancelled'].includes(state) ? 'fail'
    : ['partial', 'paused'].includes(state) ? 'warn'
    : ['running', 'queued'].includes(state) ? 'pass' : 'subtle';
  return `<span class="badge ${cls}">${esc(state || '—')}</span>`;
}

function applyProgressWidths(root) {
  root.querySelectorAll('[data-percent]').forEach(bar => {
    bar.style.width = Number(bar.dataset.percent) + '%';
  });
}

function jobDeferral(progress) {
  if (Number.isSafeInteger(progress.quarantine_skipped) && progress.quarantine_skipped > 0) {
    return t('workspace.jobs.skippedPause') + ' ' + fmt(progress.quarantine_skipped);
  }
  return progress.stop_reason === 'E_STATE_NO_OBSERVATION' ? t('workspace.jobs.emptyQueue') : '';
}

function jobProgressBar(progress) {
  if (!progress || !progress.total) return '';
  const done = progress.finished || 0;
  const pct = Math.max(0, Math.min(100, 100 * done / progress.total));
  // A real progressbar: the value is the count, the bounds are known and the
  // accessible name says what is being counted.
  return `<div class="job-progress" role="progressbar" aria-valuemin="0" aria-valuemax="${esc(progress.total)}"
    aria-valuenow="${esc(done)}" aria-label="${esc(t('jobs.progressLabel'))}">
    <div class="job-progress-fill" data-percent="${pct.toFixed(1)}"></div></div>`;
}

function jobActionButtons(row) {
  return Object.entries(JOB_ACTIONS).map(([action, rule]) => {
    const cli = row.cli_owned && (action === 'resume' || action === 'retry');
    const legal = !cli && rule.from.includes(row.state) &&
      (action !== 'resume' || Number.isInteger(row.progress?.last_seq)) &&
      (action !== 'retry' || (row.progress && row.progress.total > (row.progress.by_state?.done || 0)));
    const title = cli ? t('jobs.cliResume') :
      legal ? t(`jobs.action.${action}`) : t('jobs.actionBlocked', {state: row.state});
    return `<button class="button chip" data-job-action="${action}" data-job-id="${esc(row.id)}"${
      legal ? '' : ' disabled'} title="${esc(title)}">${esc(t(`jobs.action.${action}`))}</button>`;
  }).join('');
}

function renderJobs(view) {
  jobsState.view = view;
  const rows = view.jobs || [];
  const list = $('jobs-list');
  if (list) {
    list.innerHTML = rows.length ? rows.map(row => {
      const progress = row.progress || {};
      const byState = Object.entries(progress.by_state || {})
        .map(([key, value]) => `<span class="badge subtle">${esc(key)} ${fmt(value)}</span>`).join(' ');
      return `<div class="catalog-row job-row" data-job-id="${esc(row.id)}">
        <div class="catalog-cell catalog-cell-source">
          <strong>${esc(row.kind)}</strong>
          <div class="catalog-id">${esc(row.id)}</div>
          <div class="catalog-id">${esc(humanWhen(row.created_at))}</div>
          ${row.state === 'paused' ? `<div class="catalog-id">${esc(t('col.scope'))} · ${esc(row.collection_id)}</div>
            <div class="catalog-id">${esc(t('gwb.profile'))} · ${esc(row.profile_id)} (v${esc(row.profile_revision)})</div>` : ''}
        </div>
        <div class="catalog-cell catalog-cell-state">
          ${jobStateBadge(row.state)}
          ${row.state === 'paused' && progress.state_detail === 'crashed' ? `<span class="badge warn">${esc(t('jobs.crashed'))}</span>` : ''}
          <div class="text-muted">${esc(fmt(progress.finished || 0))} / ${esc(fmt(progress.total || 0))}</div>
          ${jobProgressBar(progress)}
          <div>${byState}</div>
          ${jobDeferral(progress) ? `<div class="catalog-id">${esc(jobDeferral(progress))}</div>` : ''}
        </div>
        <div class="catalog-cell catalog-cell-choice">
          <div class="catalog-actions">
            <button class="button chip" data-job-select="${esc(row.id)}">${esc(t('jobs.detail'))}</button>
            ${jobActionButtons(row)}
          </div>
        </div>
      </div>`;
    }).join('') : `<p class="hint">${esc(t(jobsState.onlyPaused ? 'jobs.noPaused' : 'jobs.empty'))}</p>`;
    applyProgressWidths(list);
    list.querySelectorAll('[data-job-select]').forEach(button => {
      button.onclick = () => selectJob(button.dataset.jobSelect);
    });
    list.querySelectorAll('[data-job-action]').forEach(button => {
      button.onclick = () => runJobAction(button.dataset.jobId, button.dataset.jobAction, button);
    });
  }
  const count = $('jobs-count');
  if (count) count.textContent = fmt(view.total);
  if ($('jobs-paused-only')) $('jobs-paused-only').checked = jobsState.onlyPaused;
  if ($('jobs-previous')) $('jobs-previous').disabled = !view.offset;
  if ($('jobs-next')) $('jobs-next').disabled = view.offset + rows.length >= view.total;
  if ($('jobs-list-status')) $('jobs-list-status').textContent = rows.length
    ? `${fmt(view.offset + 1)}–${fmt(view.offset + rows.length)} / ${fmt(view.total)}` : '';
  if (jobsState.selected && view.selected === jobsState.selected) renderJobDetail(view);
}

function renderJobDetail(view) {
  const progress = (view && view.detail) || null;
  const box = $('jobs-progress');
  if (box) {
    if (!progress) {
      box.innerHTML = `<p class="hint">${esc(t('jobs.noSelection'))}</p>`;
    } else {
      const parts = [
        [t('jobs.state'), progress.state],
        [t('jobs.total'), fmt(progress.total)],
        [t('jobs.finished'), fmt(progress.finished)],
        [t('jobs.unfinished'), fmt(progress.unfinished)],
        [t('jobs.elapsed'), duration(progress.elapsed_s)],
        [t('jobs.remaining'), progress.remaining_s === null || progress.remaining_s === undefined
          ? '—' : duration(progress.remaining_s)],
        [t('jobs.slept'), duration(progress.slept_s || 0)],
        [t('jobs.lastSeq'), fmt(progress.last_seq || 0)]
      ];
      if (progress.quarantine_skipped > 0) {
        parts.push([t('workspace.jobs.skippedPause'), fmt(progress.quarantine_skipped)]);
        const retry = progress.quarantine_until;
        if (Number.isFinite(retry) && retry > Date.now() / 1000 && retry < 8640000000000) {
          parts.push([t('workspace.pause.earliest'), new Date(retry * 1000).toLocaleString(lang)]);
        }
      } else if (progress.stop_reason === 'E_STATE_NO_OBSERVATION') {
        parts.push([t('jobs.state'), t('workspace.jobs.emptyQueue')]);
      }
      // A `label` around a read-only value announces nothing useful, so this
      // is a description list instead: the term is the counter's name and the
      // value is what it currently reads.
      box.innerHTML = `<dl class="job-progress-grid">${parts.map(([label, value]) => `
        <div><dt>${esc(label)}</dt><dd class="mono">${esc(value)}</dd></div>`).join('')}</dl>`
        + jobProgressBar(progress);
      applyProgressWidths(box);
    }
  }
  renderJobEvents(view?.timeline);
}

function renderJobEvents(page) {
  const box = $('jobs-events');
  const control = $('job-events-controls');
  if (!box || !control) return;
  control.hidden = !page;
  if (!page) {
    box.replaceChildren();
    return;
  }
  const rows = page.events || [];
  const count = $('job-events-range');
  const range = rows.length ? `#${rows[rows.length - 1].seq} – #${rows[0].seq}` : t('jobs.noMatchingEvents');
  count.textContent = jobsState.eventBusy ? '…' : range;
  $('job-events-job').textContent = jobsState.selected;
  $('job-events-filter').value = jobsState.eventFilter;
  $('job-events-older').disabled = jobsState.eventBusy || !page.older;
  $('job-events-newer').disabled = jobsState.eventBusy || !page.newer;
  $('job-events-first').disabled = jobsState.eventBusy || !page.older;
  $('job-events-latest').disabled = jobsState.eventBusy;
  const stamp = new Intl.DateTimeFormat(lang, {year:'numeric', month:'short', day:'numeric',
    hour:'2-digit', minute:'2-digit', second:'2-digit'});
  box.innerHTML = rows.map(event => {
    const when = Number.isFinite(event.at) ? stamp.format(event.at * 1000) : '—';
    const warning = ['failed', 'timed_out', 'blocked', 'unreachable', 'partial', 'cancelled'].includes(event.state);
    const code = event.code === 'UNKNOWN' ? t('breakdown.unknown') : event.code;
    const label = event.code === 'E_STATE_JOB_INTERRUPTED' ? t('jobs.crashed') :
      (event.code !== 'OK' && typeof codeLabel === 'function' ? codeLabel(code) : code);
    const explanation = label && label !== code ? code + ' · ' + label : code;
    return `<div class="job-event">
      <span class="badge ${warning ? 'warn' : 'subtle'} mono">#${esc(event.seq)}</span>
      <span class="mono">${esc(event.type)}</span>
      ${event.state ? jobStateBadge(event.state) : ''}
      ${event.code !== 'OK' ? `<span class="text-muted">${esc(explanation)}</span>` : ''}
      <span class="text-muted">${esc(when)}</span>
    </div>`;
  }).join('');
  box.scrollTop = 0;
}

async function loadJobEvents(direction) {
  const view = jobsState.view;
  const page = view?.timeline;
  if (!page || !jobsState.selected || jobsState.selected !== view.selected) return;
  const params = new URLSearchParams({id:jobsState.selected, timeline:'page', event_filter:jobsState.eventFilter});
  if (direction === 'older' && page.older) params.set('before', page.events[page.events.length - 1].seq);
  if (direction === 'newer' && page.newer) params.set('after', page.events[0].seq);
  if (direction === 'first') params.set('after', '0');
  const request = ++jobsState.eventRequest;
  jobsState.eventBusy = true;
  $('job-events-range').textContent = '…';
  for (const id of ['older','newer','first','latest']) $('job-events-' + id).disabled = true;
  try {
    const result = await api('/api/jobs?' + params);
    if (request !== jobsState.eventRequest || jobsState.view !== view) return;
    view.timeline = result;
    jobsState.eventBusy = false;
    renderJobEvents(result);
  } catch {
    if (request !== jobsState.eventRequest || jobsState.view !== view) return;
    jobsState.eventBusy = false;
    jobsState.eventFilter = page.filter;
    renderJobEvents(page);
    $('job-events-range').textContent = t('jobs.readFailed');
  }
}

function resetJobEvents() {
  jobsState.eventRequest++;
  jobsState.eventBusy = false;
  jobsState.eventFilter = 'all';
  renderJobEvents(null);
}

async function selectJob(jobId) {
  resetJobEvents();
  jobsState.selected = jobId;
  jobsState.view = null;
  if ($('jobs-progress')) $('jobs-progress').replaceChildren();
  const box = $('jobs-detail-box');
  if (box) box.open = true;
  await loadJobs();
  if (box?.open && jobsState.selected === jobId) box.scrollIntoView({block:'start'});
}

function renderPausedNotice() {
  const button = $('jobs-review-paused');
  if (!button) return;
  button.hidden = !jobsState.paused;
  button.textContent = t('jobs.reviewPaused', {count: fmt(jobsState.paused)});
}

function updatePausedNotice(summary) {
  jobsState.paused = summary.paused || 0;
  renderPausedNotice();
  clearTimeout(jobsState.timer);
  // A stale heartbeat is recognised by the existing worker after its timeout.
  // Never recover, enqueue or start any work merely because the page opened.
  if (summary.running && !document.hidden) {
    jobsState.timer = setTimeout(refreshPausedNotice, 30000);
  }
}

async function refreshPausedNotice() {
  if (!$('jobs-review-paused') || document.hidden) return;
  const request = ++jobsState.summaryRequest;
  try {
    const summary = await api('/api/jobs?summary=paused');
    if (request === jobsState.summaryRequest) updatePausedNotice(summary);
  } catch {
    // A transient read failure must not imply that previously paused work is gone.
    if (request === jobsState.summaryRequest) {
      clearTimeout(jobsState.timer);
      jobsState.timer = setTimeout(refreshPausedNotice, 30000);
    }
  }
}

function changeJobPage(paused, offset=0) {
  jobsState.onlyPaused = paused;
  jobsState.offset = offset;
  jobsState.selected = '';
  resetJobEvents();
  jobsState.view = null;
  if ($('jobs-detail-box')) $('jobs-detail-box').open = false;
  if ($('jobs-progress')) $('jobs-progress').replaceChildren();
}

async function loadJobs() {
  const request = ++jobsState.request;
  const params = new URLSearchParams({timeline: 'recent'});
  if (jobsState.selected) {
    params.set('id', jobsState.selected);
    params.set('event_filter', jobsState.eventFilter);
  }
  jobsState.eventRequest++;
  jobsState.eventBusy = false;
  if (jobsState.selected) renderJobEvents(null);
  if (jobsState.onlyPaused) params.set('state', 'paused');
  if (jobsState.offset) params.set('offset', jobsState.offset);
  const title = $('jobs-list-status');
  if (title) title.textContent = '…';
  try {
    const view = await api('/api/jobs?' + params);
    if (request !== jobsState.request) return;
    jobsState.summaryRequest++;
    jobsState.offset = view.offset || 0;
    updatePausedNotice(view);
    renderJobs(view);
  } catch (error) {
    if (request !== jobsState.request) return;
    if (title) title.textContent = t('jobs.readFailed');
    if ($('jobs-list')) $('jobs-list').replaceChildren();
    renderJobDetail(null);
    jobsState.view = null;
    console.error(error);
  }
}

async function runJobAction(jobId, action, button) {
  const row = jobsState.view?.jobs.find(job => job.id === jobId);
  if (!row || !JOB_ACTIONS[action]?.from.includes(row.state)) return;
  if (row.cli_owned && (action === 'resume' || action === 'retry')) return;
  if (action === 'cancel' && !confirm(t('jobs.confirmCancel', {id: jobId}))) return;
  const command = {id: jobId, action};
  if (action === 'resume') {
    const p = row.progress;
    if (!p || !Number.isInteger(p.last_seq)) return;
    const counts = p.total ? t('jobs.resumeProgress', {finished: fmt(p.finished),
      total: fmt(p.total), left: fmt(p.unfinished)}) : '';
    if (!confirm(t('jobs.confirmResume', {id: jobId, counts}))) return;
    command.expected_seq = p.last_seq;
  }
  if (button) button.disabled = true;
  try {
    const result = await api('/api/jobs/action', command);
    toast(t(`jobs.done.${action}`, {id: result.id, state: result.state || '—'}));
    if (action === 'retry' || action === 'resume') {
      changeJobPage(false);
      jobsState.selected = result.id;
    }
  } catch (error) {
    toast(error.message === 'job changed since preview' ? t('jobs.changed') : error.message, true);
  } finally {
    await loadJobs();
    if (button) button.disabled = false;
  }
}

function setupJobsListeners() {
  const filter = $('job-events-filter');
  if (filter) filter.onchange = () => {
    jobsState.eventFilter = filter.value;
    return loadJobEvents('latest');
  };
  for (const direction of ['first', 'older', 'newer', 'latest']) {
    const button = $('job-events-' + direction);
    if (button) button.onclick = () => direction === 'latest' ? loadJobs() : loadJobEvents(direction);
  }
  if ($('jobs-refresh')) $('jobs-refresh').onclick = loadJobs;
  const review = $('jobs-review-paused');
  if (review) {
    review.onclick = () => {
      changeJobPage(true);
      showTab('pools');
      const card = $('jobs-card');
      card.focus({preventScroll: true});
      card.scrollIntoView({block: 'start'});
    };
    document.addEventListener('visibilitychange', refreshPausedNotice);
    document.addEventListener('pwb:language', () => {
      renderPausedNotice();
      if (jobsState.view) renderJobs(jobsState.view);
    });
    refreshPausedNotice();
  }
  if ($('jobs-paused-only')) $('jobs-paused-only').onchange = e => {
    changeJobPage(e.target.checked);
    loadJobs();
  };
  for (const [id, step] of [['jobs-previous', -1], ['jobs-next', 1]]) {
    if ($(id)) $(id).onclick = () => {
      if (!jobsState.view) return;
      changeJobPage(jobsState.onlyPaused, Math.max(0, jobsState.offset + step * jobsState.view.page_size));
      loadJobs();
    };
  }
  const recover = $('jobs-recover');
  if (recover) recover.onclick = async () => {
    recover.disabled = true;
    try {
      const result = await api('/api/jobs/action', {action: 'recover'});
      const found = result.recovery?.jobs?.length || 0;
      toast(t('jobs.recovered', {jobs: fmt(found), kept: fmt(result.recovery?.observations_kept || 0)}));
      if (found) changeJobPage(true);
      await loadJobs();
    } catch (error) {
      toast(error.message, true);
    } finally {
      recover.disabled = false;
    }
  };
}

async function loadGatewayOptions() {
  const note = $('gwb-note');
  try {
    const value = await api('/api/gateway/options');
    const bindings = value.bindings || {};
    const gwPools = $('gwb-pool');
    if (gwPools) {
      gwPools.innerHTML = '';
      gwPools.add(new Option(t('gwb.unbound'), ''));
      (value.pools || []).forEach(item => gwPools.add(new Option(item.id, item.id)));
      gwPools.value = bindings.pool_id && bindings.pool_id !== 'default' ? bindings.pool_id : '';
    }
    const profile = $('gwb-profile');
    if (profile) {
      fillSelect(profile, (value.profiles || []).map(item => item.id));
      profile.value = bindings.profile_id || value.active_profile || '';
    }
    if ($('gwb-revision')) $('gwb-revision').value = bindings.profile_revision || '';
    if ($('gwb-generation')) $('gwb-generation').value = bindings.generation || '';
    if (note) {
      const running = state && state.gateway;
      note.textContent = running
        ? (bindings.pool_id ? t('gwb.applied', {restarted: '', rows: ''}) : t('gwb.unbound'))
        : t('gwb.needsRestart');
    }
  } catch (error) {
    if (note) note.textContent = '';
  }
}

function setupGatewayBindingListeners() {
  if ($('gwb-apply')) $('gwb-apply').onclick = async () => {
    const button = $('gwb-apply');
    button.disabled = true;
    try {
      const result = await api('/api/gateway/config', {
        pool_id: ($('gwb-pool') || {}).value || '',
        profile_id: ($('gwb-profile') || {}).value || '',
        profile_revision: Number(($('gwb-revision') || {}).value || 0) || null,
        generation: ($('gwb-generation') || {}).value || ''
      });
      // The listener answered with how many rows the new binding can serve
      // right now.  "0" is a real answer -- the chosen pool is empty -- and it
      // is said as one instead of being a client that suddenly gets 502.
      const applied = result.applied || null;
      toast(t('gwb.applied', {
        restarted: result.restarted ? ' — ' + t('gateway.restarted') : '',
        rows: applied ? ' — ' + t('gwb.rows', {count: fmt(applied.rows)}) : ''
      }) + (result.empty ? ' — ' + t('gwb.empty') : ''));
      const note = $('gwb-note');
      if (note) {
        note.textContent = result.empty
          ? t('gwb.emptyNote')
          : applied ? t('gwb.appliedNote', {rows: fmt(applied.rows)}) : t('gwb.applied');
      }
      await poll();
      await loadGatewayOptions();
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
}

// ---------------------------------------------------------------------------
// API keys
// ---------------------------------------------------------------------------

let keysState = {view: null, permissions: [], groups: {}};

function keyStateBadge(state) {
  const map = {
    active: ['pass', 'keys.stateActive'],
    disabled: ['warn', 'keys.stateDisabled'],
    revoked: ['fail', 'keys.stateRevoked'],
    expired: ['subtle', 'keys.stateExpired']
  };
  const entry = map[state] || ['subtle', 'keys.state'];
  return `<span class="badge ${entry[0]}">${esc(t(entry[1]))}</span>`;
}

function renderPermissions(view) {
  keysState.permissions = view.permissions || [];
  const grid = $('keys-permissions');
  if (!grid) return;
  const selected = new Set(selectedPermissions());
  const buckets = [
    {label: 'read.*', items: view.read_permissions || []},
    {label: 'write.*', items: view.write_permissions || []},
    {label: 'admin.*', items: view.admin_permissions || []}
  ];
  const others = keysState.permissions.filter(name =>
    !(view.read_permissions || []).includes(name)
    && !(view.write_permissions || []).includes(name)
    && !(view.admin_permissions || []).includes(name));
  if (others.length) buckets.push({label: 'export.secret', items: others});
  grid.innerHTML = buckets.map(bucket => `
    <fieldset class="perm-group">
      <legend><label class="check-label"><input type="checkbox" data-perm-group="${esc(bucket.label)}">
        <span>${esc(bucket.label)}</span></label></legend>
      <div class="perm-items">${bucket.items.map(name => `
        <label class="check-label"><input type="checkbox" data-permission="${esc(name)}" value="${esc(name)}"${selected.has(name) ? ' checked' : ''}>
          <span class="mono">${esc(name)}</span></label>`).join('')}</div>
    </fieldset>`).join('');
  grid.querySelectorAll('[data-perm-group]').forEach(box => {
    box.onchange = () => {
      const target = box.checked;
      box.closest('fieldset').querySelectorAll('[data-permission]').forEach(node => {
        node.checked = target;
      });
      syncPermissionGroups();
    };
  });
  grid.querySelectorAll('[data-permission]').forEach(node => {
    node.onchange = syncPermissionGroups;
  });
  syncPermissionGroups();
}

function syncPermissionGroups() {
  const grid = $('keys-permissions');
  if (!grid) return;
  grid.querySelectorAll('[data-perm-group]').forEach(box => {
    const items = Array.from(box.closest('fieldset').querySelectorAll('[data-permission]'));
    box.checked = items.length > 0 && items.every(node => node.checked);
    box.indeterminate = items.some(node => node.checked) && !box.checked;
  });
}

function selectedPermissions() {
  const grid = $('keys-permissions');
  if (!grid) return [];
  return Array.from(grid.querySelectorAll('[data-permission]'))
    .filter(node => node.checked).map(node => node.value);
}

function setPermissions(names) {
  const grid = $('keys-permissions');
  if (!grid) return;
  const wanted = new Set(names || []);
  grid.querySelectorAll('[data-permission]').forEach(node => { node.checked = wanted.has(node.value); });
  syncPermissionGroups();
}

function showKeySecret(issued, message) {
  const card = $('keys-secret-card');
  const value = $('keys-secret-value');
  const warnings = $('keys-secret-warnings');
  if (!card || !value) return;
  value.textContent = issued.secret || '';
  if (warnings) {
    warnings.textContent = [message, ...(issued.warnings || [])].filter(Boolean).join(' · ');
  }
  card.hidden = false;
  card.scrollIntoView({behavior: 'smooth', block: 'center'});
}

function renderKeys(view) {
  keysState.view = view;
  const rows = view.keys || [];
  renderPermissions(view);
  const bootstrapCard = $('keys-bootstrap-card');
  if (bootstrapCard) bootstrapCard.hidden = !!view.bootstrapped;
  const bootstrapNote = $('keys-bootstrap-note');
  if (bootstrapNote && view.notice) bootstrapNote.textContent = view.notice;
  const createCard = $('keys-create-card');
  if (createCard) createCard.hidden = !view.bootstrapped;
  const apiUrl = $('keys-api-url');
  if (apiUrl) {
    apiUrl.textContent = view.api_url
      ? t('keys.apiEndpoint', {url: view.api_url})
      : (state && state.api ? t('keys.apiEndpoint', {url: state.api}) : '');
  }
  const list = $('keys-list');
  if (list) {
    list.innerHTML = rows.length ? rows.map(row => `
      <div class="catalog-row">
        <div class="catalog-cell catalog-cell-source">
          <strong>${esc(row.name || row.id)}</strong>
          <div class="catalog-id mono">${esc(row.prefix)} · ${esc(row.id)}</div>
          <div class="catalog-id">${esc(t('keys.created'))}: ${esc(humanWhen(row.created_at))} ·
            ${esc(t('keys.expires'))}: ${esc(row.expires_at ? humanWhen(row.expires_at) : t('keys.never'))} ·
            ${esc(t('keys.lastUsed'))}: ${esc(row.last_used_at ? humanWhen(row.last_used_at) : t('keys.never'))}</div>
          <div class="catalog-id">${esc(t('keys.rights'))}: ${esc((row.permissions || []).join(', ') || '—')}${
            (row.scope && ((row.scope.collections || []).length || (row.scope.pools || []).length))
              ? ' · ' + esc(JSON.stringify(row.scope)) : ''}</div>
        </div>
        <div class="catalog-cell catalog-cell-state">${keyStateBadge(row.state)}</div>
        <div class="catalog-cell catalog-cell-choice">
          <div class="catalog-actions">
            ${row.state !== 'revoked' ? `<button class="button chip" data-key-action="rotate" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.rotate'))}</button>` : ''}
            ${row.state === 'revoked' ? '' : row.state === 'disabled'
              ? `<button class="button chip" data-key-action="enable" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.enable'))}</button>`
              : `<button class="button chip" data-key-action="disable" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.disable'))}</button>`}
            ${row.state !== 'revoked'
              ? `<button class="button danger chip" data-key-action="revoke" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.revoke'))}</button>` : ''}
            <button class="button danger chip" data-key-action="delete" data-key-id="${esc(row.id)}" data-key-name="${esc(row.name || row.id)}">${esc(t('keys.remove'))}</button>
          </div>
        </div>
      </div>`).join('') : `<p class="hint">${esc(t('keys.empty'))}</p>`;
    list.querySelectorAll('[data-key-action]').forEach(button => {
      button.onclick = () => runKeyAction(button.dataset.keyId, button.dataset.keyAction, button.dataset.keyName, button);
    });
  }
  const count = $('keys-count');
  if (count) count.textContent = fmt(rows.length);
  const nav = $('nav-key-count');
  if (nav) nav.textContent = fmt(rows.length);
  const auditCard = $('keys-audit-card');
  const auditList = $('keys-audit');
  const audit = view.audit || [];
  if (auditCard) auditCard.hidden = !audit.length;
  if (auditList) {
    auditList.innerHTML = audit.length ? audit.map(item => `
      <div class="catalog-row">
        <div class="catalog-cell catalog-cell-source">
          <strong class="mono">${esc(item.operation)}</strong>
          <div class="catalog-id">${esc(item.key_id || '—')} ${esc(item.object_kind || '')} ${esc(item.object_id || '')}</div>
        </div>
        <div class="catalog-cell catalog-cell-state">
          <span class="badge ${item.result === 'ok' ? 'pass' : 'warn'}">${esc(item.result || '')}</span>
          <span class="catalog-id">${esc(humanWhen(item.at))}</span>
        </div>
      </div>`).join('') : '';
  }
}

function keyAdminSecret() {
  return (($('keys-admin-secret') || {}).value || '').trim();
}

async function loadKeys() {
  const secret = keyAdminSecret();
  try {
    // The secret goes in the request body, never in the URL.
    renderKeys(secret ? await api('/api/api-keys/list', {admin_secret: secret})
                      : await api('/api/api-keys'));
  } catch (error) {
    toast(error.message, true);
  }
}

async function runKeyAction(keyId, action, name, button) {
  const askKey = {rotate: 'keys.rotateAsk', revoke: 'keys.revokeAsk', disable: 'keys.disableAsk', delete: 'keys.deleteAsk'};
  if (askKey[action] && !confirm(t(askKey[action], {name}))) return;
  if (button) button.disabled = true;
  try {
    const result = await api('/api/api-keys/action', {
      id: keyId, action, admin_secret: keyAdminSecret()
    });
    if (action === 'rotate') {
      showKeySecret(result, t('keys.rotated', {name}));
    } else {
      const key = {rotate: 'keys.rotated', disable: 'keys.disabled', enable: 'keys.enabled',
                   revoke: 'keys.revoked', delete: 'keys.deleted'};
      toast(t(key[action] || 'keys.state', {name}));
    }
    await loadKeys();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

function setupKeyListeners() {
  if ($('keys-refresh')) $('keys-refresh').onclick = loadKeys;
  if ($('keys-admin-secret')) {
    $('keys-admin-secret').onchange = () => loadKeys();
  }
  if ($('keys-bootstrap')) $('keys-bootstrap').onclick = async () => {
    const button = $('keys-bootstrap');
    button.disabled = true;
    try {
      const issued = await api('/api/api-keys/bootstrap', {
        name: (($('keys-bootstrap-name') || {}).value || 'administrator').trim(),
        ttl_days: Number(($('keys-bootstrap-ttl') || {}).value || 0)
      });
      showKeySecret(issued, t('keys.bootstrapDone', {id: issued.id}));
      setPermissions(issued.permissions);
      await loadKeys();
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
  if ($('keys-create')) $('keys-create').onclick = async () => {
    const button = $('keys-create');
    button.disabled = true;
    try {
      const issued = await api('/api/api-keys', {
        name: (($('keys-name') || {}).value || '').trim(),
        purpose: (($('keys-purpose') || {}).value || '').trim(),
        ttl_days: Number(($('keys-ttl') || {}).value || 0),
        permissions: selectedPermissions(),
        admin_secret: keyAdminSecret()
      });
      showKeySecret(issued, t('keys.createdOk', {id: issued.id}));
      if ($('keys-name')) $('keys-name').value = '';
      await loadKeys();
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
  if ($('keys-presets-read')) $('keys-presets-read').onclick = () => {
    setPermissions((keysState.view && keysState.view.read_permissions) || []);
  };
  if ($('keys-presets-full')) $('keys-presets-full').onclick = () => {
    setPermissions((keysState.view && keysState.view.local_permissions) || keysState.permissions);
  };
  if ($('keys-secret-copy')) $('keys-secret-copy').onclick = async () => {
    const value = (($('keys-secret-value') || {}).textContent || '').trim();
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      toast(t('keys.copied'));
    } catch (error) {
      toast(error.message, true);
    }
  };
  if ($('keys-secret-close')) $('keys-secret-close').onclick = () => {
    const card = $('keys-secret-card');
    if (!card) return;
    card.hidden = true;
    const value = $('keys-secret-value');
    if (value) value.textContent = '';
  };
}

// ---------------------------------------------------------------------------
// Source scope exclusions
//
// The dialog existed in the markup since the first version and only ever had a
// close handler: nothing called showModal, so the four routes behind it were
// unreachable from the page.  It opens from the sources page now and shows
// what is really excluded.
// ---------------------------------------------------------------------------

function renderScopeList(view) {
  const body = $('scope-body');
  const rows = (view && view.proxies) || [];
  const count = $('scope-count');
  if (count) count.textContent = fmt(view ? view.count : 0);
  if (!body) return;
  const title = $('scope-title');
  if (title) title.textContent = t('cat.scopeListTitle');
  const sources = (view && view.sources) || [];
  body.innerHTML = `
    <p class="hint">${esc(t('cat.scopeHint'))}</p>
    <div class="dialog-tools">
      ${sources.map(source => `<button class="button light chip" data-scope-clear-source="${esc(source)}">${esc(t('cat.scopeClearSource'))}: ${esc(source)}</button>`).join('')}
      <button class="button danger chip" data-scope-clear-all="1">${esc(t('cat.scopeClearAll'))}</button>
    </div>
    ${rows.length ? `<table class="imp-table"><thead><tr>
        <th>${esc(t('cat.scopeProxy'))}</th><th>${esc(t('cat.scopeSource'))}</th>
        <th>${esc(t('cat.scopeWhen'))}</th>
      </tr></thead><tbody>${rows.slice(0, 500).map(row => `<tr>
        <td class="mono">${esc(row.proxy)}</td>
        <td class="mono">${esc(row.source || '—')}${row.shared ? ' · ' + esc(t('cat.scopeShared')) : ''}</td>
        <td>${esc(humanWhen(row.created_at))}</td>
      </tr>`).join('')}</tbody></table>
      ${(view.truncated ? `<p class="hint">${esc(fmt(view.count - 500))} …</p>` : '')}`
      : `<p class="hint">${esc(t('cat.scopeEmpty'))}</p>`}`;
  body.querySelectorAll('[data-scope-clear-source]').forEach(button => {
    button.onclick = () => clearScope({source: button.dataset.scopeClearSource});
  });
  const clearAll = body.querySelector('[data-scope-clear-all]');
  if (clearAll) clearAll.onclick = () => clearScope({});
}

async function clearScope(payload) {
  try {
    const result = await api('/api/sources/scope/clear', payload);
    toast(t('cat.scopeDone', {count: fmt(result.removed || 0)}));
    await refreshScope();
    await poll();
  } catch (error) {
    toast(error.message, true);
  }
}

async function refreshScope() {
  try {
    const view = await api('/api/sources/scope');
    const count = $('scope-count');
    if (count) count.textContent = fmt(view.count || 0);
    if ($('scope-dialog') && $('scope-dialog').open) renderScopeList(view);
    return view;
  } catch (error) {
    return {count: 0, proxies: []};
  }
}

async function openScopeDialog() {
  const dialog = $('scope-dialog');
  if (dialog && typeof dialog.showModal === 'function' && !dialog.open) {
    const body = $('scope-body');
    if (body) body.innerHTML = '<div class="details-loading"><span class="spinner" aria-hidden="true"></span></div>';
    dialog.showModal();
  }
  renderScopeList(await refreshScope());
}

function setupScopeDialog() {
  const opener = $('scope-open');
  if (opener) opener.onclick = () => openScopeDialog();
  const dialog = $('scope-dialog');
  const closer = $('close-scope');
  if (closer) {
    closer.onclick = event => {
      if (event) event.preventDefault();
      if (dialog && typeof dialog.close === 'function') dialog.close();
    };
  }
  if (dialog) {
    dialog.addEventListener('click', event => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside = rect.top <= event.clientY && event.clientY <= rect.bottom
        && rect.left <= event.clientX && event.clientX <= rect.right;
      if (!inside && typeof dialog.close === 'function') dialog.close();
    });
    window.addEventListener('keydown', event => {
      if (event.key === 'Escape' && dialog.open && typeof dialog.close === 'function') dialog.close();
    });
    dialog.addEventListener('close', () => dialog.removeAttribute('open'));
  }
  refreshScope();
}

try { setupToolFinder(); } catch (e) { console.error(e); }
try { setupCollectionListeners(); } catch (e) { console.error(e); }
try { setupServiceCatalogListeners(); } catch (e) { console.error(e); }
try { setupCountryComboboxes(); } catch (e) { console.error(e); }
try { setupFieldPresetChips(); } catch (e) { console.error(e); }
try { setupSelectionReview(); } catch (e) { console.error(e); }
try { setupEnhancedListeners(); } catch (e) { console.error(e); }
try { setupActionLog(); } catch (e) { console.error(e); }
try { setupMarkEditor(); } catch (e) { console.error(e); }
try { setupPersonalFilters(); } catch (e) { console.error(e); }
try { setupCountryRules(); } catch (e) { console.error(e); }
let openQualityChanges;
try { openQualityChanges = setupQualityChanges(); } catch (e) { console.error(e); }
let openCheckLog;
try { openCheckLog = setupCheckLog(); } catch (e) { console.error(e); }
try { setupCheckPlan(); } catch (e) { console.error(e); }
try { setupTargetHealth(); } catch (e) { console.error(e); }
try { setupResultList(); } catch (e) { console.error(e); }
try { setupImportHistory(); } catch (e) { console.error(e); }
try { setupImportListeners(); } catch (e) { console.error(e); }
try { setupPoolsListeners(); } catch (e) { console.error(e); }
try { setupScheduleListeners(); } catch (e) { console.error(e); }
try { setupJobsListeners(); } catch (e) { console.error(e); }
try { setupDiagnosticsListeners(); } catch (e) { console.error(e); }
try { setupDesktopListeners(); } catch (e) { console.error(e); }
try { setupGatewayBindingListeners(); } catch (e) { console.error(e); }
try { setupKeyListeners(); } catch (e) { console.error(e); }
try { setupCatalogListeners(); } catch (e) { console.error(e); }
try { setupScopeDialog(); } catch (e) { console.error(e); }
// ---------------------------------------------------------------------------
// Diagnostics: the funnel, the one reason, and the local bundle
// ---------------------------------------------------------------------------

let diagState = {view: null, bundleText: '', request:0};

const STAGE_ORDER = ['source', 'download', 'parser', 'scope', 'freshness', 'reputation', 'target',
                     'measurement', 'budget', 'export'];

function stageLabel(stage) {
  const key = `diag.stage.${stage}`;
  const label = t(key);
  return label === key ? String(stage) : label;
}

function renderDiagnosticScope(view) {
  const box = $('diag-coverage');
  if (!box) return;
  const scope = view.diagnostic_scope;
  const sampled = view.sampled || 0, total = view.rows_total || 0;
  const lines = [];
  if (scope === 'broken' || scope === 'ambiguous') {
    lines.push(t('diag.' + scope));
  } else if (scope === 'published' || scope === 'local') {
    lines.push(t('diag.' + scope));
    lines.push(t('diag.sample',{count:fmt(sampled),total:fmt(total)}));
    const {checked,passed,exported} = view.totals || {};
    if (Number.isSafeInteger(checked)) {
      const counts = [['checked',checked],['passed',passed],['exported',exported]]
        .filter(([,n]) => Number.isSafeInteger(n) && n >= 0);
      lines.push(counts.map(([key,n]) => t('diag.' + key,{count:fmt(n)})).join(' · '));
    }
    if (view.truncated) lines.push(t('diag.truncated',{count:fmt(sampled + (view.skipped_invalid || 0))}));
    if (view.skipped_invalid) lines.push(t('diag.skipped',{count:fmt(view.skipped_invalid)}));
  }
  box.textContent = lines.join(' ');
  box.hidden = !lines.length;
}

function renderFunnel(view) {
  renderDiagnosticScope(view);
  const list = $('diag-funnel');
  const stages = (view.stages || []).slice().sort((a, b) => {
    const ia = STAGE_ORDER.indexOf(a.stage), ib = STAGE_ORDER.indexOf(b.stage);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
  });
  if (list) {
    list.innerHTML = stages.length ? stages.map(item => {
      const known = item.entered > 0 && item.lost <= item.entered;
      const kept = known ? item.entered - item.lost : 0;
      const pct = item.entered ? Math.max(0, Math.min(100, 100 * kept / item.entered)) : 0;
      return `<div class="catalog-row funnel-row" role="row">
        <div class="catalog-cell catalog-cell-source" role="rowheader">
          <strong>${esc(stageLabel(item.stage))}</strong>
          <div class="catalog-id">${known ? `${esc(t('diag.entered'))} · ${fmt(item.entered)} · ` : ''}
            ${esc(t('diag.lostAt'))} · ${fmt(item.lost)}${known ? ` · ${esc(t('diag.kept'))} · ${fmt(kept)}` : ''}</div>
        </div>
        <div class="catalog-cell catalog-cell-state" role="cell">
          ${known ? `<div class="funnel-bar" role="img" aria-label="${esc(t('diag.keptOf', {kept: fmt(kept), entered: fmt(item.entered)}))}">
            <div class="funnel-bar-fill" data-percent="${pct.toFixed(1)}"></div></div>` : ''}
        </div>
        <div class="catalog-cell catalog-cell-choice" role="cell">
          ${Object.entries(item.reasons || {}).slice(0, 3).map(([code, count]) =>
            `<span class="badge subtle" title="${esc(t('diag.codeHint'))}">${esc(code)} ${fmt(count)}</span>`).join(' ')}
        </div>
      </div>`;
    }).join('') : `<p class="hint">${esc(t(view.diagnostic_scope === 'none' ? 'diag.noRun' : 'diag.noRows'))}</p>`;
    applyProgressWidths(list);
  }

  const zeroBox = $('diag-zero');
  if (zeroBox) {
    const zero = view.zero;
    zeroBox.hidden = !zero;
    if (zero) {
      const code = $('diag-zero-code');
      const summary = $('diag-zero-summary');
      const action = $('diag-zero-action');
      if (code) code.textContent = zero.code;
      if (summary) summary.textContent = serverText(zero.summary || '');
      if (action) action.textContent = serverText(zero.action || '');
    }
  }

  const losses = $('diag-losses');
  if (losses) {
    const rows = view.losses || [];
    losses.innerHTML = rows.length ? rows.map(item => `
      <div class="diag-loss">
        <div class="diag-loss-head">
          <span class="badge ${item.count ? 'warn' : 'subtle'}">${esc(item.code)}</span>
          <span class="text-muted">${esc(stageLabel(item.stage))}</span>
          <strong>${fmt(item.count)}</strong>
        </div>
        <p class="hint">${esc(serverText(item.title || ''))}</p>
        <p class="diag-action">${esc(serverText(item.action || ''))}</p>
      </div>`).join('') : `<p class="hint">${esc(t(view.sampled ? 'diag.noLosses' : 'diag.noRows'))}</p>`;
  }

  const health = $('diag-health');
  if (health) {
    const checks = (view.health && view.health.checks) || [];
    health.innerHTML = checks.length ? checks.map(check => `
      <div class="diag-health-row">
        <span class="badge ${check.ok ? 'pass' : 'fail'}">${esc(check.ok ? t('diag.ok') : t('diag.failing'))}</span>
        <div><strong>${esc(check.name)}</strong>
          <div class="text-muted">${esc(serverText(check.detail || ''))}</div>
          ${check.ok ? '' : `<div class="diag-action">${esc(serverText(check.action || ''))}</div>`}</div>
      </div>`).join('') : `<p class="hint">${esc(t('diag.noRun'))}</p>`;
  }
}

async function loadDiagnostics() {
  const request = ++diagState.request;
  try {
    const view = await api('/api/diagnostics?lang=' + encodeURIComponent(lang));
    if (request !== diagState.request) return;
    diagState.view = view;
    renderFunnel(view);
  } catch (error) {
    if (request !== diagState.request) return;
    diagState.view = null;
    renderFunnel({});
    $('diag-funnel').textContent = t('diag.readFailed');
  }
}

async function previewBundle() {
  const button = $('diag-bundle');
  const box = $('diag-bundle-box');
  const note = $('diag-bundle-note');
  button.disabled = true;
  $('diag-bundle-save').disabled = true;
  diagState.bundleText = '';
  try {
    const view = await api('/api/diagnostics/bundle', {action: 'preview'}, {timeoutMs: 60000});
    diagState.bundleText = view.text || '';
    if (box) box.hidden = false;
    const text = $('diag-bundle-text');
    if (text) text.value = diagState.bundleText;
    if (note) {
      note.textContent = t('diag.bundleReady', {
        sample: fmt(view.sample || 0), total: fmt(view.total || 0),
        redactions: fmt((view.redactions || []).length), canary: fmt(view.canary_checked || 0)
      });
    }
    const save = $('diag-bundle-save');
    if (save) save.disabled = false;
  } catch (error) {
    if (note) note.textContent = serverText(error.message);
    toast(serverText(error.message), true);
  } finally {
    button.disabled = false;
  }
}

function setupDiagnosticsListeners() {
  if ($('diag-refresh')) $('diag-refresh').onclick = loadDiagnostics;
  if ($('diag-bundle')) $('diag-bundle').onclick = previewBundle;
  const edit = $('diag-bundle-edit');
  if (edit) edit.onchange = () => {
    const text = $('diag-bundle-text');
    const label = $('diag-bundle-text-label');
    if (text) text.hidden = !edit.checked;
    // The label is hidden with the field, so the textarea never becomes an
    // unlabelled one the moment the box is ticked.
    if (label) label.hidden = !edit.checked;
  };
  if ($('diag-bundle-save')) $('diag-bundle-save').onclick = async () => {
    const button = $('diag-bundle-save');
    const note = $('diag-bundle-note');
    button.disabled = true;
    try {
      const edited = ($('diag-bundle-edit') || {}).checked;
      const result = await api('/api/diagnostics/bundle', {
        action: 'save',
        name: (($('diag-bundle-name') || {}).value || 'diagnostic.json').trim(),
        text: edited ? $('diag-bundle-text').value : diagState.bundleText
      });
      if (note) note.textContent = t('diag.bundleSaved', {name: result.name, path: result.path});
      toast(t('diag.bundleSavedShort', {name: result.name}));
    } catch (error) {
      const message = serverText(error.message);
      if (note) note.textContent = message;
      toast(message, true);
    } finally {
      button.disabled = false;
    }
  };
}

// ---------------------------------------------------------------------------
// The background layer
// ---------------------------------------------------------------------------

let deskState = {view: null};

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
    rows.push([t('desk.tray'), view.instance && view.instance.tray_pid
      ? t('desk.trayOn', {pid: fmt(view.instance.tray_pid)})
      : t('desk.trayOff')]);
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

function setupDesktopListeners() {
  if ($('desk-refresh')) $('desk-refresh').onclick = loadDesktop;
  if ($('desk-autostart-apply')) $('desk-autostart-apply').onclick = async () => {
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
}



try { renderLang(); } catch (e) { console.error(e); }
try { loadStartLanguage(); } catch (e) { console.error(e); }
try { renderSavedViews(resultState.views); } catch (e) { console.error(e); }
requestAnimationFrame(updateSegmentedGlider);
setTimeout(updateSegmentedGlider, 100);

const initToast = $('toast');
if (initToast) {
  initToast.hidden = true;
  initToast.textContent = '';
}

(async () => {
  try {
    const initialSettings = await api('/api/settings');
    if (savedSettingsForm === null) fill(initialSettings);
  } catch (error) {
    toast(error.message, true);
  }
  try {
    await loadCollections();
  } catch (error) {
    console.error(error);
  }
  startStateUpdates();
  // The terminal prints `{url}#keys` so a user who launched the application with
  // no arguments lands on the page where the first key is issued.  The other
  // deep links work the same way.
  restoreTabFromLocation();
})();
