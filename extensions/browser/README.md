# Proxy Workbench browser extension

A small browser extension for Chrome, Edge, Brave and Opera (Manifest V3) and Firefox 109 or later (Manifest V2), including 115 ESR. The round button connects this browser through one of three sources.

- Free HTTP and SOCKS5 proxies checked every three hours by GitHub Actions for this project (`proxies.txt` with `fresh.json` / `proxies.json` and mirrors).
- Your own proxy (host, port, optional login and password).
- The local gateway of Proxy Workbench (`127.0.0.1:8899` by default) when it runs on this computer, with the login and password that the program shows.

Settings stay in this browser. The optional IP check contacts `api64.ipify.org` only when you click it. There are no external fonts and no remote code.

## Files

- `manifest.chrome.json` and `chrome/`: Manifest V3 adapter using `chrome.proxy.settings` with a generated PAC script.
- `manifest.firefox.json` and `firefox/` use a persistent Manifest V2 background page, `browser.proxy.onRequest` and `browser.browserAction`. Tab rules stay in memory on Firefox versions without `storage.session`.
- `shared/constants.js`: list URLs, mirrors, check URL (`https://www.gstatic.com/generate_204`), timeouts, site presets.
- `shared/list.js`: parsing and validation of `proxies.txt`, `fresh.json` / `proxies.json`, candidate selection, domain lists, and own proxy input.
- `shared/pac.js`: shared route decision helper and PAC script generator (local and private ranges always direct, bypass list direct, plain `http://` never sent to a stranger's proxy).
- `shared/countries.js`: validates the project country catalog, site rules and same-country proxy chains. Chrome and Edge use domains across tabs. Firefox can also override the country for a single tab.
- `shared/country-text.js`: English and Russian text for country rules, paused traffic and Firefox WebRTC control.
- `shared/machine.js`: state machine for consent, search (up to 12 candidates, 6 s per check), cancel, failover when a free proxy stops answering, and badge states.
- `shared/rules.js`: bounded parsing and preview for SwitchyOmega / ZeroOmega (schema 2 JSON) and AutoProxy (UTF-8 or Base64) rule imports.
- `shared/runtime.js`: storage, mirror fetch with 30 min cache, message handling, and health alarm.
- `shared/visibility.js`: opt-in public IP check (`api64.ipify.org`) and local-only WebRTC ICE candidate check (no STUN/TURN servers).
- `shared/popup.html`, `shared/popup.css`, `shared/popup.js`: 360 px popup with dark and light themes, keyboard navigation, and screen reader labels.
- `_locales/`: the texts of the popup in 24 languages. `_locales/en/messages.json` is the original.
- `icons/`: 16, 32, 48, and 128 px application icons.
- [`packaging/stores`](../../packaging/stores/README.ru.md): packages, texts and pictures for the browser stores.
- `tests/extension.test.mjs`: offline JavaScript tests (`node --test`).

## Permissions

Every permission in the manifests is requested for a single job:

| Permission | Browser | Why it is needed |
| --- | --- | --- |
| `proxy` | Chrome, Firefox | Switches this browser's proxy on and off (PAC script in Chrome, `proxy.onRequest` in Firefox). |
| `activeTab` | Chrome | Reads the current tab URL when you open the popup so **Only this site** can offer that domain without `<all_urls>`. |
| `storage` | Chrome, Firefox | Saves your settings, consent flag, state, and a 30 min cache of the proxy list locally. |
| `alarms` | Chrome, Firefox | Runs a periodic health check while connected so a dead free proxy is replaced. |
| `privacy` | Chrome, Firefox | Sets `network.webRTCIPHandlingPolicy` to `disable_non_proxied_udp` while connected when the browser allows it, and clears it on disconnect. Firefox can also disable peer connections while connected if requested. |
| `https://www.gstatic.com/generate_204` in `host_permissions` | Chrome | Opens the small HTTPS check page through the selected proxy and reads its status. In Firefox `<all_urls>` covers it. The proxy list needs no permission: GitHub and both mirrors allow any origin to read it. |
| `<all_urls>` (optional in Chrome, required for `proxy.onRequest` in Firefox) | Chrome, Firefox | In Firefox, `proxy.onRequest` requires `<all_urls>` to route requests. In Chrome it is optional and requested only if you enable proxy login. |
| `webRequest`, `webRequestAuthProvider` (optional) | Chrome | Optional. Used only when you connect your own proxy or the local gateway with a login and password. |
| `webRequest`, `webRequestBlocking` (optional) | Firefox | Optional. Used only when you connect your own proxy or the local gateway with a login and password. |

## Honest limits

- It changes the address for this browser only. It is not a system VPN for the whole computer.
- Free proxies belong to strangers. The owner sees which sites you open. Do not enter passwords or open your bank through them.
- Only `https://` and `wss://` go through a stranger's proxy. Plain `http://` pages are stopped instead of sent in the clear.
- WebRTC can still show your real address if the browser blocks changing `webRTCIPHandlingPolicy` or if another policy overrides it.
- If a WebRTC setting is unavailable, the popup explains which control is missing.
- A country rule needs an individual country label or a checked endpoint from `proxies/countries.json`. Totals alone cannot identify the country. Labels can change after the list check.
- When a connected free proxy fails, the replacement sees the HTTPS probe first. The main route stays paused if all attempts fail (`STOP`). The health alarm retries until disconnect. Bypass entries and separate country rules keep their own routes.
- Firefox removes temporary add-ons on restart until the extension is signed and published in the store.

## Build reproducible packages

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

This writes deterministic ZIP files with sorted entries and fixed timestamps (`1980-01-01 00:00:00`), plus `.sha256` sidecars and `SHA256SUMS`.

The website offers ready archives from [docs/assets/extension](../../docs/assets/extension). After a change here, or with a new version of the program, build again and put the two ZIP files there as `proxy-workbench-extension-chrome.zip` and `proxy-workbench-extension-firefox.zip`. `tests.delivery.test_extension_archives` fails while they differ from the sources.

## Run tests

```sh
node --test extensions/browser/tests/extension.test.mjs
python3 -m unittest -v tests.project.test_build_extension tests.delivery.test_extension_archives
```

The live checks in `tests.gateway.test_browser_extension_proxy` use disposable profiles and loopback servers. Set `PWB_EXTENSION_FIREFOX` to the Firefox executable. For Chromium, set `PROXY_WORKBENCH_TEST_CHROME=1` and `PWB_EXTENSION_CHROMIUM` to the Chromium executable. The Firefox check seeds the local storage snapshot from version 4.5 with synthetic settings, then updates the add-on in place.

## Links

[Website](https://proxyworkbench.com/) · [Set up with the Telegram bot](https://t.me/ProxyWorkbenchBot) · [News in the Telegram channel](https://t.me/ProxyWorkbench). The popup shows the same links at its bottom. They open only when you click them.

## License

[AGPL-3.0-only](../../LICENSE), like the program for a computer.
