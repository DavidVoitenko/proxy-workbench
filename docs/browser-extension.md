# Proxy Workbench for Chromium and Firefox

The extension routes the browser profile through a **local group port you select**. Start the corresponding group in Workbench first. A group export does not start a listener, prove the identity of the process on a port, or verify its exit IP. Only import a fresh export from your own Workbench. Check the displayed port before enabling it.

## Build and verify offline

Run from the source directory with a fresh output directory.

```sh
python packaging/build_browser_extension.py build --target all --out dist --unpack
python packaging/build_browser_extension.py verify dist/proxy-workbench-browser-chrome-3.1.0.zip --target chrome
python packaging/build_browser_extension.py verify dist/proxy-workbench-browser-firefox-3.1.0.zip --target firefox
```

Check for `"ok": true`. The build emits a SHA-256 sidecar for each ZIP. For a received package, supply `--sha256` followed by the expected digest from a trusted source. Structural checks alone cannot prove who built the archive. Load only a clean unpacked directory matching the verified ZIP.

## Load into a separate test profile

- **Chrome / Chromium MV3** — open `chrome://extensions`, enable Developer mode, choose **Load unpacked** and select `dist/chrome/`.
- **Firefox MV2** — open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on**, and select `dist/firefox/manifest.json`. Firefox removes a temporary extension on restart. The browser proxy setting covers private windows too. The popup checks for permission before enabling the proxy. If you want this scope, open **Add-ons and themes → Extensions → Proxy Workbench → Run in Private Windows → Allow**, then reopen the popup. Otherwise leave it disabled.

Both packages request only `proxy` and `storage`. They use the browser’s proxy settings and local extension storage. There are no content scripts, host permissions, page URL listeners, history or cookie readers, external IP checks, or OS network changes.

## Export and connect

1. In Workbench, open **Group ports → Export for extension**, select the [local group ports](browser-groups.md) and save JSON. The exit address is omitted by default. When you opt in, the file may include the last confirmed address and time for a running group. This measurement may be out of date. For the CLI, run `python -m proxy_workbench browser-groups preview --data DATA_DIR --id GROUP_ID`. Repeat `--id` for additional groups. Inspect the document and copy its confirmation digest. Run `python -m proxy_workbench browser-groups export --data DATA_DIR --id GROUP_ID --confirm DIGEST --out groups.json` with the same IDs in the same order and a new filename.
2. Open the extension and choose **Импорт JSON**. Check **Страна**, **Группа** and the displayed `127.0.0.1` port. Import alone leaves a disconnected profile disconnected.
3. Click **Включить**. **Подключено** means the browser reports this extension's selected proxy setting. The extension sends no probe. Use your own approved test page to verify the route. Workbench on localhost stays reachable.
4. Click **Выключить** before changing group or country. Reimporting a changed or removed active endpoint releases the old setting first. A failed release keeps the previous group available for retry. **Очистить** releases the setting and forgets the imported list.

Reopen the popup after browser restart or a control change. The extension checks browser ownership and the actual endpoint. It never silently reapplies stored settings. If the browser retained the setting, use **Выключить** to release it. If the browser dropped it, reconnect explicitly. Policy and other extensions can prevent changes.

A stopped port can cause a page load failure. If the browser emits a proxy error, reopen the popup to see **Ошибка порта**. No automatic port selection takes place. Firefox may report a connection failure only on the page itself. Switch off before stopping Workbench.

## Remove and return to the previous route

Click **Выключить**, then **Очистить**. The browser resumes the applicable underlying setting when the extension releases its own override. Check the route again. If release fails, disable or remove the extension in `chrome://extensions` or `about:addons`. For a temporary Firefox add-on, choose **Remove** in `about:debugging`. Check the browser proxy settings and any policy indicators before continuing. The extension never reinstalls a saved copy of another controller's settings.

## Import format

The import accepts UTF-8 JSON up to 256 KiB with 1–200 groups. IDs and ports must be unique. Allowed endpoints use exactly `127.0.0.1`, integer ports 1–65535 and `http` (default) or `socks5`. Country codes contain two uppercase letters or an empty string. Unknown fields, authentication fields and malformed records are rejected. Optional timestamps use UTC ISO 8601.

```json
{
  "schema": "proxy-workbench-browser-groups/1",
  "groups": [
    {
      "id": "0a1b2c3d4e5f6789",
      "name": "Local 8901",
      "country": "DE",
      "host": "127.0.0.1",
      "port": 8901,
      "scheme": "http",
      "exit_ip": null
    }
  ]
}
```

The current exporter writes `exit_ip: null`, displayed as **Неизвестно**. When an imported record contains a valid literal `address`, `confirmed: true`, `source: "local_measurement"` and optionally `measured_at`, the popup shows the last measurement from that file. It cannot authenticate the file or tell whether the address is still current.

## Verification coverage

The Chromium popup and HTTP routing were tested with synthetic loopback endpoints in a disposable profile. Firefox settings, permissions and popup messaging were tested with mock browser APIs. Live Firefox routing and a live SOCKS5 connection have not been verified.

## Кратко по-русски

Запустите группу в Workbench и экспортируйте выбранные локальные порты. В отдельном профиле откройте расширение, выберите **Импорт JSON**, страну и группу. Сверьте номер порта и нажмите **Включить**. Статус показывает настройку браузера. Последний IP берётся только из локального измерения в файле. Текущий экспорт оставляет его неизвестным.

В Firefox для изменения прокси профиля требуется разрешение работы в приватных окнах. Изменение действует и там. Без разрешения кнопка включения заблокирована. В Firefox проверены только имитации браузерного API.

Перед сменой группы, остановкой Workbench или удалением расширения нажмите **Выключить**. **Очистить** удаляет список групп. После перезапуска откройте панель и проверьте состояние. Если выключение не удалось, отключите или удалите расширение через `chrome://extensions` или `about:addons`, затем проверьте маршрут и настройки браузера.
