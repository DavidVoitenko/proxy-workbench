// SPDX-License-Identifier: AGPL-3.0-only
// Appended only to the test profile's background page by test_browser_extension_proxy.py.
(async () => {
  const { control, site, check, first, second } = testConfig;
  const stage = (name) => fetch(control + '/stage/' + encodeURIComponent(name), { method: 'POST' });
  const expect = (ok, message) => { if (!ok) throw new Error(message); };
  const wait = async (label, test) => {
    const end = Date.now() + 10000;
    while (!await test()) {
      expect(Date.now() < end, label);
      await new Promise((resolve) => setTimeout(resolve, 40));
    }
  };
  const send = self.__pwbRuntime.handleMessage;
  const badge = (tabId) => browser.browserAction.getBadgeText(tabId == null ? {} : { tabId });
  let popup, panel;
  const el = (id) => panel.document.getElementById(id);
  const openPopup = async () => {
    if (popup) await browser.tabs.remove(popup.id);
    // Load the extension page in its own view and keep the target tab active.
    const url = browser.runtime.getURL('shared/popup.html');
    popup = await browser.tabs.create({ url, active: false });
    await wait('popup view', () => {
      panel = browser.extension.getViews({ type: 'tab' }).find((view) => view.location.href === url);
      return panel;
    });
    await wait('popup initialization', () => el('rtc-label')?.textContent);
  };
  const visit = async (id, name) => {
    const url = site + '/echo?' + name;
    await browser.tabs.update(id, { active: true, url });
    await wait('navigation ' + name, async () => {
      const tab = await browser.tabs.get(id);
      return tab.url === url && tab.status === 'complete';
    });
  };
  const select = async (tab, country) => {
    await openPopup();
    expect(!el('tab-country-panel').hidden, 'missing tab selector');
    const menu = el('tab-country');
    menu.value = country;
    menu.dispatchEvent(new panel.Event('change'));
    await wait('tab badge ' + country, async () => !menu.disabled && await badge(tab) === country);
  };
  try {
    const initial = await send({ action: 'getState' });
    expect(initial.state.status === 'off', 'connected on update');
    for (const [key, value] of Object.entries(previous)) {
      expect(JSON.stringify(initial.settings[key]) === JSON.stringify(value), 'lost setting ' + key);
    }
    expect(!initial.settings.disableWebRTC && !initial.settings.siteCountries.length, 'new settings enabled');
    await stage('upgraded');
    await browser.storage.local.set({ pwb_test_override: {
      metaUrls: [control + '/fresh.json'], testUrl: check, allowPrivate: true,
    } });
    await send({ action: 'saveSettings', settings: {
      source: 'free', mode: 'all', country: 'auto', protectWebRTC: true,
      siteCountries: [{ site: new URL(site).hostname, country: 'PL' }],
    } });
    const one = await browser.tabs.create({ url: 'about:blank' });
    await visit(one.id, 'before');
    await openPopup();
    await stage('popup');
    const peer = browser.privacy.network.peerConnectionEnabled;
    const before = peer && (await peer.get({})).value;
    expect(el('rtc-full').hidden === !peer, 'wrong WebRTC control');
    if (peer) {
      el('rtc-disable').click();
      await wait('save WebRTC', () => !el('rtc-disable').disabled);
    } else {
      expect(!el('rtc-unavailable').hidden && el('rtc-unavailable').textContent, 'missing WebRTC notice');
    }
    el('connect-btn').click();
    await wait('connect', () => ['connected', 'failed', 'blocked'].includes(el('app').dataset.state));
    const live = (await send({ action: 'getState' })).state;
    expect(live.currentProxy?.port === first && await badge() === 'ON', 'connection ' + live.errorCode);
    if (peer) expect((await peer.get({})).value === false, 'WebRTC still enabled');
    await stage('connected');
    await visit(one.id, 'site');
    await select(one.id, 'NL');
    await visit(one.id, 'one');
    const two = await browser.tabs.create({ url: 'about:blank' });
    await visit(two.id, 'two');
    await select(two.id, 'PL');
    await visit(two.id, 'two-selected');
    await visit(one.id, 'one-again');
    await stage('tabs');
    await browser.tabs.remove([one.id, two.id]);
    await wait('tab cleanup', async () => !(await send({ action: 'getState' })).tabCountries.length);
    await send({ action: 'disconnect' });
    await send({ action: 'connect', settings: { siteCountries: [] } });
    await stage('rotate');
    const rotated = await send({ action: 'checkHealth' });
    expect(rotated.state.currentProxy?.port === second && await badge() === 'ON', 'replacement failed');
    await stage('block');
    const stopped = await send({ action: 'checkHealth' });
    expect(stopped.state.status === 'blocked' && await badge() === 'STOP', 'missing STOP');
    // Use real tab navigation. Extension CSP would itself reject a non-default HTTPS port.
    const direct = await browser.tabs.create({ url: 'about:blank' });
    await visit(direct.id, 'blocked');
    await openPopup();
    el('connect-btn').click();
    await wait('disconnect', async () => el('app').dataset.state === 'off' && await badge() === '');
    if (peer) expect((await peer.get({})).value === before, 'WebRTC not restored');
    await stage('off');
    await visit(direct.id, 'after-off');
    await stage('restored');
  } catch (error) {
    const state = panel?.document?.readyState;
    await stage('error ' + String(error.message).slice(0, 120) + ' view ' + state);
  }
})();
