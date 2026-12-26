# Заметки для сведения (`core`)

## Список изменений (CHANGELOG)

- RU: Обновили встроенное ядро VPN Mihomo до v1.19.36 (компьютер и Android) и клиент sing-box до v1.14.11; в приложении Android отключён неиспользуемый модуль `naive` (`no_naive`, экономия 5,37 МБ в `libowned.so`).
- EN: Updated the pinned Mihomo VPN core to v1.19.36 (desktop and Android) and sing-box client to v1.14.11; disabled the unused `naive` module on Android (`no_naive`, saving 5.37 MB in `libowned.so`).

## Список функций

Новых функций в интерфейсе нет. Обновлены версии уже используемых компонентов:

- RU: **Ядро VPN (Mihomo v1.19.36)** и **проверка клиента sing-box v1.14.11**. Закрыты исправления безопасности, утечек памяти и маршрутизации приложений в Mihomo и sing-box. Где найти: Подключение VPN (компьютер и Android), `proxy_workbench/vpn-cores.json`, `native/android-vpn/engine/go.mod`, `proxy_workbench/vpn/clients/sing_box_pins.py`.
- EN: **VPN core (Mihomo v1.19.36)** and **sing-box v1.14.11 client pin**. Brings upstream security, leak, memory, and process-routing fixes. Where to find: VPN connection (desktop and Android), `proxy_workbench/vpn-cores.json`, `native/android-vpn/engine/go.mod`, `proxy_workbench/vpn/clients/sing_box_pins.py`.

## Идеи карты (`docs/development/roadmap-data.js`)

Прямо закреплённую идею карты это поручение не закрывает (плановое обновление закреплённых версий ядра Mihomo и клиента sing-box).

## Новые ключи текста

Новых ключей текста нет. В 24 файлах `native/android-vpn/res/values*/strings.xml` изменена только строка версии `Mihomo 1.19.35` → `Mihomo 1.19.36`.

## Разбор изменений апстрима

### Mihomo v1.19.35 → v1.19.36 (2026-12-24, коммит `d3dadabf36a8bc9b957f3b023e2b41d47cc17cd0`, 34 коммита)

- **Безопасность и утечки:**
  - `9bc867be` / `sing-mux` v0.3.14: исправлен неинициализированный padding в запросах и кадрах `h2mux`.
  - `525d060a`, `d46a8e8b`: отклонение переполнений в парсинге знаковых и беззнаковых диапазонов.
  - `2dd95af5`, `13e28f08`: общий `httputils.CloseTransport` с `CloseAllConnections()` для корректного закрытия DoH-транспорта.
- **Маршрутизация приложений:**
  - `89c812ba`: резервный путь через `KERN_PROCARGS2` для определения процесса на macOS.
  - `6a1b869e`: поиск dual-stack сокетов `AF_INET6` с IPv4-mapped адресом в `UID`/`PROCESS-NAME` на Linux.
- **Память, CPU и протоколы:**
  - `6de5b6e5`: устранён busy loop в `mekya` без `polling-interval-initial`.
  - `d14c0b3d`, `3b5380ea`: снижение выделений памяти в `sevenzip`.
  - `0c5ac6c4`: бэкпорты производительности `wazero`.
  - `6256b432`: в VLESS UoT вместо `io.ErrShortBuffer` выполняется чтение и отбрасывание остатка при маленьком буфере.
  - `1271cb32`: композитный алгоритм `ssh-mldsa44-ed25519` в SSH outbound; `1ca3a688`: `mieru` v3.41.0.
  - Добавлены `naive` (с тегом сборки `no_naive`, чистый Go, BSD-3-Clause), `tsudoku`, `mihomo yq` (MIT). Все новые зависимости (MIT/BSD-3-Clause) совместимы с GPL-3.0.
- **Ломающих изменений** в REST API контроллера, WireGuard/AmneziaWG и наших профилях не выявлено. Встроенные `wintun.dll` в Windows-сборках сохранили прежние SHA-256 (сдвинулись только смещения).
- **Android `no_naive`:** `libowned.so` (arm64) без `no_naive` = 57 737 474 байт, с `no_naive` = 52 363 522 байт (экономия 5 373 952 байт). Тег `no_naive` добавлен в `native/android-vpn/build.sh`.

### sing-box v1.14.9 → v1.14.11 (2026-12-23, 74 коммита)

- Исправлен неинициализированный padding в протоколах и DNS (`ba7ac658bd`), утечки TCP в TUN и памяти NAT (`9ab15aa207`, `f7e8258810`), удержание закрытых соединений таймерами (`c549feb93d`), повторное использование HTTP/2 с Go 1.27 (`5e867275ee`), обход кэша DNS при EDNS0 keepalive (`d649db13f8`).
- Добавлен строгий отказ для неизвестных полей в действиях route/DNS (`0504d723e1`). Совместимость наших генерируемых профилей проверена через `packaging/ci_clients.py`.

## Проверки

- Все 9 архивов Mihomo v1.19.36 и 6 архивов sing-box v1.14.11 скачаны во временную папку и сверены по размеру и SHA-256 с GitHub Releases API; распакованные бинарники и смещения `wintun.dll` пересчитаны и проверены.
- `packaging/notices.py core --check`: `licences/mihomo.txt is right` (138 частей).
- `packaging/notices.py android`: 161 часть на собранном `libowned-no-naive.so`.
- `native/windows-tun`: `go test -count=1 -mod=readonly ./...` прошёл (обновлены размеры в `guard_test.go`).
- `native/vpn-helper`: `cargo test` прошёл (75 passed, 0 failed).
- `mihomo -v` / `mihomo -t` (в песочнице macOS): все виды профилей (helper `preflight.json`, `windows-tun/testdata/*`, `vpn_core`, `vpn_devices`, `vpn_policy`, `exportsvc.render_clash`, `ob_profile`) прошли.
- `tests/vpn/test_core_pin_consistency.py`: добавлен сквозной тест согласованности пинов Mihomo и sing-box.
