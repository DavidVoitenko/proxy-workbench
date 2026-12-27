# OpenWrt 4.6

## Список изменений

- RU. Сборка для OpenWrt 24.10 проверяет установку и удаление пакета LuCI и сохраняет файл `.ipk` с суммой SHA-256.
- EN. The OpenWrt 24.10 build tests installation and removal of the LuCI package and saves the `.ipk` and its SHA-256 checksum.

## Список функций

- RU. VPN для OpenWrt 24.10. Проверьте сумму пакета из выпуска и установите его через `opkg`. В LuCI откройте «Службы → Proxy Workbench VPN». [Инструкция](docs/start/openwrt-vpn.ru.md).
- EN. VPN for OpenWrt 24.10. Check the release package checksum and install it with `opkg`. In LuCI open Services → Proxy Workbench VPN. [Guide](docs/start/openwrt-vpn.md).

## Для выпуска

В Actions запустите OpenWrt LuCI package с меткой `v4.6.0` в поле `tag`. Из архива `luci-app-proxy-workbench-v4.6.0` к выпуску нужно прикрепить два файла без переименования, `luci-app-proxy-workbench_4.6.0-r1_all.ipk` и `luci-app-proxy-workbench_4.6.0-r1_all.ipk.sha256`. Сборка ничего не публикует.

## Карта и тексты

- Полностью закрытых идей нет. № 45 (`mob-45`) закрыта частично. Проверка охватывает систему OpenWrt 24.10.1 для x86-64 в Docker. Остаются физические роутеры и общий каталог OpenWrt.
- Новых ключей текста нет.
