'use strict';

const $ = id => document.getElementById(id);
const PRODUCT_VERSION = '__PRODUCT_VERSION__';
const LANG_KEY = 'proxy-workbench-lang';
let settings;
let state = {};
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
  // @catalog en
  // @catalog ru
};


// @include language-and-api.js

// @include rtl-locales.js
// @include region-names.js

// @include kit-micro.js

// @include flags.js

// @include services.js

// @include guide-link.js

// @include shield.js
// @include meeting.js
// @include family.js
// @include home-exit.js
// @include home-door.js
// @include homepc.js
// @include desktop-way.js

// @include start-choice.js

// @include site-sets.js

// @include server-qr.js
// @include app-proof.js

// @include apple-home.js

// @include first-way.js
// @include network-ui.js
// @include network-choices.js
// @include game-ui.js
// @include purpose.js
// @include nearby.js
// @include stay-allowed.js
// @include site-doctor.js
// @include health.js
// @include home-printer.js
// @include home-gateway.js
// @include open-kit.js
// @include open-link.js
// @include desk-controls.js
// @include usual.js
// @include asked.js
// @include session-end.js

// @include safe.js

// @include navigation-and-targets.js

// @include all-tools.js

// @include help-tree-data.js

// @include help-tree.js

// @include scan-control.js

// @include live-progress.js

// @include result-selection.js

// @include result-filters.js

// @include result-table.js

// @include details-and-labels.js

// @include report-and-history.js
// @include page-countries.js
// @include settings-transfer.js
// @include connection-tools.js

// @include result-actions.js

// @include activity-and-thresholds.js

// @include saved-views.js

// @include licences.js

// @include gateway-and-workspace.js

// @include source-catalog.js

// @include collections-and-services.js

// @include import.js

// @include job-progress.js

// @include api-keys.js
// @include diagnostics.js
// @include guard.js
// @include a11y.js
// @include ux-audit.js
// @include program-export.js
// @include open-network.js
// @include program-closed.js

// ---------------------------------------------------------------------------
// The background layer
// ---------------------------------------------------------------------------

const vpnSessionEnable = $('vpn-session-enable');
if (vpnSessionEnable) vpnSessionEnable.onclick = async () => {
  if (vpnSessionEnable.disabled || !confirm(t('workspace.vpnSession.confirm'))) return;
  vpnSessionEnable.disabled = true;
  try {
    const next = await api('/api/personal/vpn-session', {action:'enable', confirm:true});
    if (next.enabled !== true || next.tunnel !== false) throw new Error();
    location.reload();
  } catch {
    vpnSessionEnable.disabled = false;
    toast(t('workspace.vpnSession.failed'), true);
  }
};

let deskState = {view: null};

function setupDesktopListeners() {
  if ($('desk-refresh')) $('desk-refresh').onclick = loadDesktop;
  if ($('desk-autostart-apply')) $('desk-autostart-apply').onclick = applyDesktopAutostart;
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

setupStartChoice();

// @include tool-groups.js

// @include narrow.js

// @contacts

// @include github.js
// @include whats-new.js
// @include project-links.js

(async () => {
  try {
    const initialSettings = await api('/api/settings');
    if (savedSettingsForm === null) fill(initialSettings);
    document.dispatchEvent(new Event('pwb:settings'));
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
