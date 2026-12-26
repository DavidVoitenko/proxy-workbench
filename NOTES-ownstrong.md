# ownstrong

## Список изменений / Changelog

- RU. Одна команда настраивает на своём сервере три входа для компьютера и Android. При смене портов, сайта и ключей прежние входы остаются доступны до вашего подтверждения.
- EN. One command sets up three entrances to your server for a computer and Android. When you change ports, cover site and keys, the previous entrances stay available until you retire them.

## Список функций / Features

- RU. Три входа на своём сервере. VLESS Reality с обменом ML-KEM-768 и X25519, Hysteria 2 с маскировкой и AmneziaWG передаются одной строкой или QR для каждого устройства. Из папки исходников запустите `python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER`. Подробности в `docs/start/own-server.ru.md`.
- EN. Three entrances to your own server. Import VLESS Reality with ML-KEM-768 and X25519, obfuscated Hysteria 2 and AmneziaWG using one line or QR code per device. From the source folder run `python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER`. See `docs/start/own-server.md`.

## Карта и тексты

- Полностью закрытых новых номеров нет. Отдельного номера для этой комбинации в карте нет.
- Частично `idea-21`. Есть два раздельных набора доступа, без семейных лимитов и замены IP.
- Связанные пункты `vpn-v21` и `vpn-b5` остаются частичными. Проверены локальный импорт, сканер Android и клиент в Docker. Арендованный сервер, физический телефон и сеть с блокировками требуют отдельной проверки.
- Новых ключей интерфейса нет. Терминал использует `tr(ru, en)`.
- Обычная установка не меняется. Нужны исходники с модулем Go из Android, а также Go на компьютере для первой сборки AmneziaWG. Автообновление Mihomo включается отдельно.
