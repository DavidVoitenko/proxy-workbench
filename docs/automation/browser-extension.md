# Proxy Workbench for Chromium and Firefox

The extension routes the browser profile through a **local group port you select**. Start the corresponding group in Workbench first. A group export does not start a listener, prove the identity of the process on a port, or verify its exit IP. Only import a fresh export from your own Workbench. Check the displayed port before enabling it. The popup shows English by default and switches to Russian when the browser language is `ru`.

## Build and verify offline

Run from the source directory with a fresh output directory.

```sh
python packaging/build_browser_extension.py build --target all --out dist --unpack
VERSION=$(python -c "from proxy_workbench.branding import PRODUCT_VERSION; print(PRODUCT_VERSION)")
python packaging/build_browser_extension.py verify "dist/proxy-workbench-browser-chrome-${VERSION}.zip" --target chrome
python packaging/build_browser_extension.py verify "dist/proxy-workbench-browser-firefox-${VERSION}.zip" --target firefox
```

The build command prints the real ZIP names. Use the printed version for `VERSION` on a different shell or package setup.

Check for `"ok": true`. The build emits a SHA-256 sidecar for each ZIP. For a received package, supply `--sha256` followed by the expected digest from a trusted source. Structural checks alone cannot prove who built the archive. Load only a clean unpacked directory matching the verified ZIP.

The ZIP names, Firefox version and Chrome `version_name` use the desktop
release string. Chrome requires an additional numeric `version`. Its fourth
component is 10000 plus the alpha number, 20000 plus the beta number,
30000 plus the release candidate number or 65535 for a final release.
For example, `3.2.0b7` maps to `3.2.0.20007` and the final `3.2.0` maps
to `3.2.0.65535`. The package report includes this as `browser_version`.

## Load into a separate test profile

- **Chrome / Chromium MV3** — open `chrome://extensions`, enable Developer mode, choose **Load unpacked** and select `dist/chrome/`.
- **Firefox MV2** — open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on**, and select `dist/firefox/manifest.json`. Firefox removes a temporary extension on restart. The browser proxy setting covers private windows too. The popup checks for permission before enabling the proxy. If you want this scope, open **Add-ons and themes → Extensions → Proxy Workbench → Run in Private Windows → Allow**, then reopen the popup. Otherwise leave it disabled.

Both packages request `proxy`, `storage` and `alarms`. They use the browser’s proxy settings, local extension storage and a browser wake-up alarm for timed sessions. There are no content scripts, host permissions, page URL listeners, history or cookie readers, or OS network changes. The default build blocks network requests from extension pages.

## Optional manual IP measurement

If you run an HTTPS echo endpoint, add `--echo-host ip.example.org` to **both** the build and verify commands above, replacing the placeholder with your own lowercase DNS name. Use a fresh output directory. This pins the extension connection policy to a single HTTPS URL on port 443 at `/ip`. The unmodified verifier command rejects a network-enabled build. No endpoint comes from imported settings.

Serve a GET response with status 200, `Content-Type: text/plain`, `Access-Control-Allow-Origin: *` and only the observed client IPv4 or IPv6 address (64 bytes maximum). Use a dedicated endpoint without authentication, redirects or user-specific content.

Connect in whole-profile mode. Check the URL shown in the popup and click **Check IP now**. The popup checks browser control and the group endpoint before and after the request. Timed connections need more than six seconds remaining. The request omits credentials and referrer, bypasses cache, refuses redirects and has a five-second timeout with no application retry. The server sees the request address and may receive the extension origin. A browser setting cannot guarantee the actual network path, especially if settings change during a request. The timestamped reply describes this request alone. The extension never stores the reply or switches groups on failure.

The displayed IP belongs to the open popup. A proxy change clears it and
cancels any pending check. A late reply cannot replace a newer result.
For a timed session the popup also clears the result and disables the button
when six seconds or less remain. After a restart, verify the displayed route,
reconnect if necessary and request a new measurement.

## Export and connect

1. In Workbench, open **Group ports → Export for extension**, select the [local group ports](../gateway/browser-groups.md) and save JSON. The exit address is omitted by default. When you opt in, the file may include the last confirmed address and time for a running group. This measurement may be out of date. For the CLI, run `python -m proxy_workbench browser-groups preview --data DATA_DIR --id GROUP_ID`. Repeat `--id` for additional groups. Inspect the document and copy its confirmation digest. Run `python -m proxy_workbench browser-groups export --data DATA_DIR --id GROUP_ID --confirm DIGEST --out groups.json` with the same IDs in the same order and a new filename.
2. Open the extension and choose **Import JSON or CSV**. Check **Country**, **Group** and the displayed `127.0.0.1` port. Import alone leaves a disconnected profile disconnected. If the file cannot be read or contains invalid UTF-8 bytes, the extension keeps the existing groups. Export a fresh copy and retry.
3. Choose **Connection duration** and click **Connect**. **Connected** means the browser reports this extension's selected proxy setting. Connecting sends no automatic probe. Workbench on localhost stays reachable.
4. Click **Disconnect** before changing group or country. Reimporting a changed or removed active endpoint releases the old setting first. A failed release keeps the previous group available for retry. **Clear** releases the setting and forgets the imported list.

Reopen the popup after browser restart or a control change. The extension checks browser ownership and the actual endpoint. It never silently reapplies stored settings. If the browser retained the setting, use **Disconnect** to release it. If the browser dropped it, reconnect explicitly. Policy and other extensions can prevent changes.

If the saved group is missing or the port has changed, **Disconnect** can still release this extension’s own setting. Automatic expiry and group imports leave mismatched settings alone. In Firefox you can import a group list while disconnected before granting private-window access. Connecting and transferring settings still require permission.

A stopped port can cause a page load failure. If the browser emits a proxy error, reopen the popup to see **Port error**. No automatic port selection takes place. Firefox may report a connection failure only on the page itself. Switch off before stopping Workbench.

### Import a local CSV

**After 3.2.0, from source.** Keep the header when you
[export local ports in Desktop](../gateway/group-csv.md). Disconnect the extension
and clear any per-site assignments before replacing the list with CSV.
Choose **Import JSON or CSV** and select the unedited file. Check the
country filter and port before enabling a connection. Importing leaves
the browser disconnected. A malformed row rejects the entire file.
If you select another file or clear the groups before a slow file
finishes reading, that earlier file cannot restore the old list.

Use `host,port,scheme` or another column order from the exporter. Include
`host` and `port` exactly once. Optional columns are `scheme`, `country` and
`name`. The aliases `IP` and `Protocol` are accepted. Use comma, semicolon,
pipe or tab consistently. The reader accepts up to 200 rows and 256 KiB
of UTF-8. It accepts only `127.0.0.1`, a decimal port from 1 through 65535
without leading zeroes, and HTTP. If present, names must be `Local PORT`
and country codes must be two uppercase letters. Do not include
credentials, upstream addresses or quoted custom fields.

CSV supplies no stable group ID or measured exit IP. The extension
creates local identifiers from the port numbers. Select JSON when you
need to retain existing group identities and site assignments.

A temporary Chromium 156.0.8078.4 profile loaded an actual Desktop CSV,
selected two different local listeners in turn and reverted to the
disconnected state. A file with an unexpected host and a replacement
while connected were both refused. The browser test used isolated local
listeners and a synthetic destination. Firefox 162 also read a Desktop
CSV, routed the two country selections separately and returned to the
direct path after each disconnect. Run `tests.integrations.test_extension_csv166`
with `PWB_EXTENSION_CHROMIUM`, `PWB_EXTENSION_FIREFOX` and
`PROXY_WORKBENCH_TEST_CHROME=1` to repeat both checks.

## End a session automatically

The default **Until disconnected manually** keeps manual control. Before connecting,
choose 5, 15 or 30 minutes, or 1, 2, 4 or 8 hours. **Time left** shows
the remaining hours, minutes and seconds while the popup is open. Click
**Disconnect** to end a session early. To change the duration, disconnect
and explicitly start a new session.

The deadline and selected group are stored locally before enabling a timed
override. If the alarm cannot be registered or the deadline cannot be
saved, the extension refuses to start the timed session. Reopening the
popup, restarting the browser, sleeping and reimporting the same group do
not reset the deadline. The background script uses the original wall-clock
deadline and never reconnects automatically.
If the saved duration indicates a timed session but its deadline is
missing, the extension treats that session as expired.

Browser alarms can be delayed. A sleeping or closed browser cannot run
the release operation until it wakes. On startup, an alarm or opening the
popup, the extension checks whether the time has elapsed. It releases
only its own matching loopback setting. Browser policy or another
extension can temporarily prevent release. The alarm retries every minute
while a timed release is pending. If the endpoint changed, the extension
leaves it alone. Check browser settings if an error persists.

## Assign your sites to local groups

Disconnect first. Open **Sites and connection mode**. Enter one exact
domain and one already imported local group port per line. Use only sites
and ports you control. For example, these two names are placeholders.

```text
shop.example 8901
news.example 8902
```

Choose **Assigned sites only** and use **Save mode, sites, and duration**. Review the selected mode and confirm. Saving does not establish a
connection. **Connect** starts a separate session after you confirm the
site scope. In this mode, the selected group dropdown cannot override a
site's assignment. Review the list in the editor to see each port.

The browser uses an inline proxy configuration generated solely from
validated names and local endpoints. An assigned name has one proxy and
no direct fallback. **Other names, including unlisted subdomains, go
directly.** Do not choose this mode if all traffic must use the gateway.
No imported scripts, remote PAC files, DNS lookups by the extension or
page URL listeners are involved. A browser that refuses the inline
configuration cannot use this mode. The extension does not switch to a
broader mode on error.

The original **Whole profile through the selected group** mode remains the
default. It keeps existing site assignments inactive until you choose
site-only mode again. Both modes use the same manual stop and optional
session deadline. The group-only import refuses to remove or silently
redirect an assigned group. Edit the assignments first.

## Transfer settings between devices or browsers

1. Disconnect Workbench. The browser must permit this extension to
   control proxy settings. Transfer is refused while another extension
   or policy controls the proxy. In Firefox the required private-window
   permission must also be available.
2. Save your preferred duration and site settings. Open **Transfer settings**
   and choose **Save settings to JSON**. Keep the downloaded
   `workbench-settings.json` private. Group names and site names can
   identify your work. Do not put credentials in names.
3. On the destination computer, confirm your own Workbench groups are
   configured at the expected ports. Loopback always refers to the current
   device. The file cannot start a listener, authenticate its owner or
   establish which process owns a port.
4. Open **Transfer settings → Open settings file**. Compare the current
   and proposed settings, including group IDs, ports, schemes, assigned
   names, scope and duration. A matching group ID with a changed endpoint,
   a reused port or a reassigned site is flagged. Conflicting records
   inside the file are refused as a whole. Nothing is merged automatically.
5. Confirm ownership. A change to the routing scope, a new assignment, a
   conflicting binding or a longer session can require a second explicit
   acknowledgement. Click **Apply changes** to replace the saved
   settings. **Cancel** discards the proposed change. Reviews expire after
   five minutes and become invalid when the underlying settings change.
6. The destination stays disconnected. Review the group selection and
   start a session manually. To restore the previous settings, disconnect,
   click **Undo last import**, review the reverse change and
   confirm. Only one prior configuration is retained. Another settings
   import replaces it. Saving edits, clearing the groups, importing a
   group file or starting with a changed duration discards it.

The settings file is distinct from the original **Import JSON or CSV** group
list. It uses UTF-8 JSON with schema `proxy-workbench-browser-settings/1`
and a maximum size of 256 KiB. It contains only the following fields
besides the schema.

| Field | Contents |
| --- | --- |
| `groups` | 1–200 local groups with unique IDs and ports. Only `id`, `name`, `country`, `host`, `port` and `scheme` are allowed. |
| `sites` | Up to 200 unique exact lowercase ASCII names with an existing group ID, stored as `{host, groupId}`. No URLs, port suffixes, IP literals or wildcards. |
| `mode` | `all` for the whole profile or `sites` for a nonempty set of assignments. |
| `durationMinutes` | 0 for manual stop or 5, 15, 30, 60, 120, 240 or 480 minutes. |

Use the extension-generated JSON without editing. The file omits active
connections, selected filters, absolute deadlines, previous imports,
exit measurements, proxy credentials and browser settings. Undo restores
configuration only and never resumes a session or revives an old exit
measurement. The review digest binds a confirmation to the displayed
change. It does not authenticate the sender. No browser sync is used.

## Remove and return to the previous route

Click **Disconnect**, then **Clear**. The browser resumes the applicable underlying setting when the extension releases its own override. Check the route again. If release fails, disable or remove the extension in `chrome://extensions` or `about:addons`. For a temporary Firefox add-on, choose **Remove** in `about:debugging`. Check the browser proxy settings and any policy indicators before continuing. The extension never reinstalls a saved copy of another controller's settings.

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

The default `exit_ip: null` is displayed as **Unknown**. When an imported record contains a valid literal `address`, `confirmed: true`, `source: "local_measurement"` and optionally `measured_at`, the popup shows the last measurement under **IP from file**. It cannot authenticate the file or tell whether the address is still current.

## Verification coverage

Run `python -m unittest tests.base.test_browser_extension` with Node.js available. Offline tests load both unpacked builds with mock browser APIs. They cover control changes, timed release, site assignments, settings transfer and undo. The optional IP check uses a synthetic response.

For an opt-in browser check, point the variables below at installed executables.
Use Chromium or Chrome for Testing with unpacked extension support and Python
Playwright for the Chromium checks. Firefox uses its built-in Marionette
driver. Both HTTPS tests use the project's cryptography dependency.
Omit either variable to skip that browser. Check the test names for
skips. Each test builds and verifies a fresh package, compares its unpacked
files to the ZIP and uses a disposable profile.

```sh
PWB_EXTENSION_CHROMIUM="/path/to/chrome-for-testing" \
PWB_EXTENSION_FIREFOX="/path/to/firefox" \
python -m unittest -v tests.gateway.test_browser_extension_live
```

- **Chromium 156** loaded the MV3 extension. The test opens its actual popup
  document in a tab. It imports a Workbench export of two synthetic groups,
  rejects invalid UTF-8 and switches ports. It checks HTTP requests before,
  during and after connection.
  Loopback servers return the receiving port and request target without forwarding.
  Test names under `.test` resolve to loopback. The test also checks localhost
  bypass, assigned and unassigned names, a five-minute alarm, settings export,
  confirmed restore, undo and clearing. By default it ends the session early.
  Set `PWB_EXTENSION_WAIT_EXPIRY=1` to close the panel and check the route
  after 310 seconds, before reopening it.
- **Chromium 156 with `--echo-host ip.workbench.test`** displayed synthetic
  IPv4 and IPv6 replies from two local groups. Each group answers only the
  configured HTTPS request via CONNECT and never forwards traffic. The test
  passes the temporary certificate's public key hash to the test process
  only. A fresh process with the same profile and no exception rejects the
  certificate. No system trust settings change. The test checks the actual
  route after restart before opening the popup. This build retained the
  group selection but dropped the override. Reconnecting required a click.
  The test also moves the saved five-minute session near its end and checks
  the open popup, timer release and direct route. It does not change the
  system clock.
- **Firefox 162** installs and removes the verified MV2 build, then uses a
  separate temporary copy with one extra background test script. Marionette
  grants that copy private-window access in the disposable profile. The
  script opens the original popup document in a frame, imports a two-group
  Workbench export and operates the country selector and connection button.
  The packaged scripts and content security policy stay unchanged. Local HTTP
  servers check the receiving port, host and request target for direct and
  proxied requests. The test verifies both group ports, localhost bypass,
  return to the direct route after each disconnect, clearing the list and
  a final direct request after removal.
- **Firefox 162 with `--echo-host ip.workbench.test`** uses the same popup
  and two loopback groups. The test adds the disposable server certificate's
  SHA-256 fingerprint for `ip.workbench.test:443` to the temporary profile's
  `cert_override.txt` only. WebDriver keeps certificate validation enabled.
  The test clicks **Check IP now** for PL → DE → PL and checks both
  the receiving port and the displayed reply (IPv6 → IPv4 → IPv6). The
  endpoint receives no Cookie, Referer or Authorization header. Each
  disconnect clears the result and restores the direct route. The test
  also checks that the reply is absent from local extension storage.

To repeat just the Firefox HTTPS check, run

```sh
PWB_EXTENSION_FIREFOX="/path/to/firefox" \
python -m unittest -v tests.gateway.test_browser_extension_live.BrowserExtensionLive.test_firefox_echo
```

The tests do not exercise the toolbar file chooser, an external IP service,
SOCKS5 traffic or the desktop gateway. A passing test does not confirm the
exit IP or availability of a real group.

## Кратко по-русски

Запустите группу в Workbench и экспортируйте выбранные локальные порты. Панель открывается на английском языке, а при языке браузера `ru` переключается на русский. В отдельном профиле откройте расширение, выберите **Импорт JSON или CSV**, страну и группу. Сверьте номер порта и нажмите **Включить**. Если файл не читается или в нём повреждена кодировка UTF-8, прежний список сохраняется. Экспортируйте файл заново. Статус показывает настройку браузера. **IP из файла** может устареть.

Для ручной проверки добавьте к командам сборки и проверки архива `--echo-host ip.example.org`, заменив пример доменом своего HTTPS-сервера. Требования к ответу описаны выше. Подключите весь профиль, сверьте адрес сервера и нажмите **Проверить IP сейчас**. Сервер увидит адрес запроса. Результат с отметкой времени остаётся только в открытой панели. При смене маршрута и за шесть секунд до конца сеанса панель убирает адрес и отменяет запрос. Запоздалый ответ не заменит новый. Без своего сервера проверка отключена.

В Chromium 156 проверены локальные HTTPS-ответы с тестовыми IPv4 и IPv6.
После перезапуска временного профиля выбор группы сохранился, а прокси
отключился. Потребовалось снова нажать **Включить** и запросить IP.
В Firefox 162 штатная панель при смене групп PL → DE → PL показала
тестовые ответы IPv6 → IPv4 → IPv6. После каждого отключения результат
исчезал, а браузер возвращался к прямому маршруту. Исключение для
сертификата `ip.workbench.test:443` действовало только в одноразовом
профиле.

Перед включением выберите **Срок подключения**. По умолчанию сеанс длится
до ручного отключения. Для сеанса с таймером панель показывает оставшееся
время. Нажмите **Выключить**, чтобы завершить его досрочно. Сон браузера
входит в выбранный срок. Если время вышло во сне, расширение сможет снять
свою настройку после пробуждения. Другие настройки браузера и расширений
оно не заменяет. При ошибке проверьте, кто сейчас управляет прокси.

В Firefox список групп можно импортировать до выдачи разрешения, если подключение выключено. Для включения и переноса настроек требуется разрешение работы в приватных окнах. Изменения прокси действуют и там.

В Firefox 162 проверены временная установка и удаление. В одноразовом профиле
тест выдаёт разрешение на работу в приватных окнах отдельной копии расширения.
Дополнительный тестовый скрипт открывает штатную панель во фрейме и импортирует
две группы. Локальные HTTP-серверы подтверждают переключение портов, прямой
доступ к 127.0.0.1 и возврат к прямому маршруту после каждого отключения,
очистки списка и удаления расширения.

Если сохранённая группа пропала или порт изменился, кнопка **Выключить** по-прежнему снимает собственную настройку расширения. Таймер и импорт групп оставляют несовпадающую настройку без изменений. Если у сеанса с таймером пропала запись о времени окончания, расширение считает срок истёкшим.

Перед сменой группы, остановкой Workbench или удалением расширения нажмите **Выключить**. **Очистить** удаляет список групп. После перезапуска откройте панель и проверьте состояние. Если выключение не удалось, отключите или удалите расширение через `chrome://extensions` или `about:addons`, затем проверьте маршрут и настройки браузера.

В разделе **Сайты и режим подключения** укажите точное имя каждого своего
сайта и номер локального порта через пробел. В режиме **Только назначенные
сайты** все остальные адреса открываются напрямую. Сохраните режим, сайты
и срок. Для переноса отключите подключение в обоих браузерах. Сохраните
JSON в разделе **Перенос настроек** и откройте его на другом устройстве.
Сверьте группы и порты на этом устройстве, прочитайте предупреждения и
подтвердите замену. Импорт ничего не включает. Для возврата выберите
**Отменить последний импорт** до следующего редактирования и подтвердите
обратное изменение.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
