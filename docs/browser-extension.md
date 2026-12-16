# Proxy Workbench for Chromium and Firefox

The extension routes the browser profile through a **local group port you select**. Start the corresponding group in Workbench first. A group export does not start a listener, prove the identity of the process on a port, or verify its exit IP. Only import a fresh export from your own Workbench. Check the displayed port before enabling it.

## Build and verify offline

Run from the source directory with a fresh output directory.

```sh
python packaging/build_browser_extension.py build --target all --out dist --unpack
python packaging/build_browser_extension.py verify dist/proxy-workbench-browser-chrome-3.2.0b6.zip --target chrome
python packaging/build_browser_extension.py verify dist/proxy-workbench-browser-firefox-3.2.0b6.zip --target firefox
```

Check for `"ok": true`. The build emits a SHA-256 sidecar for each ZIP. For a received package, supply `--sha256` followed by the expected digest from a trusted source. Structural checks alone cannot prove who built the archive. Load only a clean unpacked directory matching the verified ZIP.

The ZIP names, Firefox version and Chrome `version_name` use the desktop
release string. Chrome requires an additional numeric `version`. Its fourth
component is 10000 plus the alpha number, 20000 plus the beta number,
30000 plus the release candidate number or 65535 for a final release.
For example, `3.2.0b6` maps to `3.2.0.20006` and the final `3.2.0` maps
to `3.2.0.65535`. The package report includes this as `browser_version`.

## Load into a separate test profile

- **Chrome / Chromium MV3** — open `chrome://extensions`, enable Developer mode, choose **Load unpacked** and select `dist/chrome/`.
- **Firefox MV2** — open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on**, and select `dist/firefox/manifest.json`. Firefox removes a temporary extension on restart. The browser proxy setting covers private windows too. The popup checks for permission before enabling the proxy. If you want this scope, open **Add-ons and themes → Extensions → Proxy Workbench → Run in Private Windows → Allow**, then reopen the popup. Otherwise leave it disabled.

Both packages request `proxy`, `storage` and `alarms`. They use the browser’s proxy settings, local extension storage and a browser wake-up alarm for timed sessions. There are no content scripts, host permissions, page URL listeners, history or cookie readers, external IP checks, or OS network changes.

## Export and connect

1. In Workbench, open **Group ports → Export for extension**, select the [local group ports](browser-groups.md) and save JSON. The exit address is omitted by default. When you opt in, the file may include the last confirmed address and time for a running group. This measurement may be out of date. For the CLI, run `python -m proxy_workbench browser-groups preview --data DATA_DIR --id GROUP_ID`. Repeat `--id` for additional groups. Inspect the document and copy its confirmation digest. Run `python -m proxy_workbench browser-groups export --data DATA_DIR --id GROUP_ID --confirm DIGEST --out groups.json` with the same IDs in the same order and a new filename.
2. Open the extension and choose **Импорт JSON**. Check **Страна**, **Группа** and the displayed `127.0.0.1` port. Import alone leaves a disconnected profile disconnected.
3. Choose **Срок подключения** and click **Включить**. **Подключено** means the browser reports this extension's selected proxy setting. The extension sends no probe. Use your own approved test page to verify the route. Workbench on localhost stays reachable.
4. Click **Выключить** before changing group or country. Reimporting a changed or removed active endpoint releases the old setting first. A failed release keeps the previous group available for retry. **Очистить** releases the setting and forgets the imported list.

Reopen the popup after browser restart or a control change. The extension checks browser ownership and the actual endpoint. It never silently reapplies stored settings. If the browser retained the setting, use **Выключить** to release it. If the browser dropped it, reconnect explicitly. Policy and other extensions can prevent changes.

A stopped port can cause a page load failure. If the browser emits a proxy error, reopen the popup to see **Ошибка порта**. No automatic port selection takes place. Firefox may report a connection failure only on the page itself. Switch off before stopping Workbench.

## End a session automatically

The default **До ручного отключения** keeps manual control. Before connecting,
choose 5, 15 or 30 minutes, or 1, 2, 4 or 8 hours. **До отключения** shows
the remaining hours, minutes and seconds while the popup is open. Click
**Выключить** to end a session early. To change the duration, disconnect
and explicitly start a new session.

The deadline and selected group are stored locally before enabling a timed
override. If the alarm cannot be registered or the deadline cannot be
saved, the extension refuses to start the timed session. Reopening the
popup, restarting the browser, sleeping and reimporting the same group do
not reset the deadline. The background script uses the original wall-clock
deadline and never reconnects automatically.

Browser alarms can be delayed. A sleeping or closed browser cannot run
the release operation until it wakes. On startup, an alarm or opening the
popup, the extension checks whether the time has elapsed. It releases
only its own matching loopback setting. Browser policy or another
extension can temporarily prevent release. The alarm retries every minute
while a timed release is pending. If the endpoint changed, the extension
leaves it alone. Check browser settings if an error persists.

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

Earlier coverage used synthetic loopback endpoints for the Chromium popup and HTTP routing, and mock browser APIs for Firefox settings, permissions and popup messaging. Timed sessions, the revised manifests, live Firefox routing and a live SOCKS5 connection have not been verified.

## Кратко по-русски

Запустите группу в Workbench и экспортируйте выбранные локальные порты. В отдельном профиле откройте расширение, выберите **Импорт JSON**, страну и группу. Сверьте номер порта и нажмите **Включить**. Статус показывает настройку браузера. Последний IP берётся только из локального измерения в файле. Текущий экспорт оставляет его неизвестным.

Перед включением выберите **Срок подключения**. По умолчанию сеанс длится
до ручного отключения. Для сеанса с таймером панель показывает оставшееся
время. Нажмите **Выключить**, чтобы завершить его досрочно. Сон браузера
входит в выбранный срок. Если время вышло во сне, расширение сможет снять
свою настройку после пробуждения. Другие настройки браузера и расширений
оно не заменяет. При ошибке проверьте, кто сейчас управляет прокси.

В Firefox для изменения прокси профиля требуется разрешение работы в приватных окнах. Изменение действует и там. Без разрешения кнопка включения заблокирована. В Firefox проверены только имитации браузерного API.

Перед сменой группы, остановкой Workbench или удалением расширения нажмите **Выключить**. **Очистить** удаляет список групп. После перезапуска откройте панель и проверьте состояние. Если выключение не удалось, отключите или удалите расширение через `chrome://extensions` или `about:addons`, затем проверьте маршрут и настройки браузера.
