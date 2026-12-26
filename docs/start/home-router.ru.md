---
layout: guide
lang: ru
title: "Файл для роутера со своим сервером VPN"
description: "Подготовьте профиль WireGuard для шести семейств роутеров или VLESS для OpenClash. Проверьте файл без сети и сохраните прежние настройки."
entrance: open
order: 34.1
---

# Файл для роутера со своим сервером VPN

[English](home-router.md)

Нужен [свой сервер](own-server.ru.md) и отдельный профиль клиента для роутера. Не используйте тот же профиль WireGuard одновременно на телефоне. Не загружайте в роутер бесплатные публичные списки. Команда принимает один местный файл и не может проверить, кому принадлежит сервер.

## Как подготовить файл

1. **Сначала сохраните резервную копию настроек роутера на компьютер.** Запишите прежние DNS, маршруты, правила устройств и настройки VPN. На время проверки подключите компьютер к роутеру кабелем. Дайте новому профилю отдельное имя.
2. На Linux или macOS с установленным Proxy Workbench сохраните личный профиль под именем `input.conf` в закрытой папке на компьютере. Нужен обычный файл до 16 КиБ. Не вставляйте ключ в командную строку.
3. Выберите имя из первого столбца таблицы ниже. Например, для Keenetic выполните команды

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. До импорта откройте `router-kit/steps.txt`. Программа проверяет профиль без сети и записывает файл для импорта с правами `0600`. Роутер остаётся без изменений. Каждый раз выбирайте **новую** папку. Не передавайте её и резервную копию другим людям.

Для **WireGuard** нужен обычный файл клиента с одним интерфейсом, одним узлом Peer, одним адресом IPv4 и `AllowedIPs = 0.0.0.0/0`. Для IPv6 укажите вместе адрес и `::/0`. Скрипты, домены поиска DNS, AmneziaWG и пересекающиеся маршруты не подходят. Программа собирает чистый `home.conf` и заново разбирает его. Сверьте поддержку IPv6, DNS и дополнительных полей с инструкцией своей модели.

Для **VLESS** выберите `openwrt` с [OpenClash](https://github.com/vernesong/OpenClash) и совместимым ядром Mihomo. Сохраните в исходном файле одну ссылку VLESS с проверкой сертификата TLS или с Reality. Получится `home.yaml`. В OpenClash откройте **Config Manage → Upload**. До включения проверьте правила и DNS. OpenClash устанавливается на OpenWrt отдельно. Для других вариантов из таблицы команда не принимает VLESS.

## Куда загрузить WireGuard

Сверьтесь с инструкцией производителя своей модели. Если нет нужного клиента или пункта импорта, остановитесь.

| Имя | Импорт и выбор пути |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) с [WireGuard в LuCI](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). В разделе Сеть → Интерфейсы добавьте интерфейс WireGuard VPN с именем `pwhome`. Выберите Load configuration. Проверьте зону файрвола, пересылку пакетов и Route Allowed IPs. Маршрут по умолчанию может затронуть весь дом. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) с WireGuard. В разделе Другие подключения → WireGuard выберите загрузку из файла. Проверьте [доступ в интернет через туннель](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) и приоритеты подключений. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) с командой `wg-import config-file`. Загрузите `home.conf` в Files и выполните команду импорта из `steps.txt`. После импорта удалите загруженный файл. Проверьте адрес интерфейса, маршруты, файрвол и подмену исходного адреса (srcnat). Сам импорт ещё не направляет телевизор через VPN. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) с клиентом WireGuard. В разделе VPN → VPN-клиент выберите WireGuard, импортируйте файл и задайте правило для устройства в VPN Director. |
| `gl-inet` | [GL.iNet с прошивкой 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). В разделе VPN → Клиент WireGuard добавьте профиль вручную и загрузите файл. Выберите профиль и устройства в панели VPN. |
| `fritzbox` | [FRITZ!OS с импортом WireGuard для провайдера VPN](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). В разделе Internet → Permit Access → VPN (WireGuard) добавьте соединение с сетью. Выберите готовую настройку удалённой стороны и импортируйте файл. Проверьте, какие устройства будут его использовать. |

## Как проверить и вернуть прежние настройки

До включения проверьте DNS, IPv6 и блокировку при обрыве туннеля. Иначе роутер может пустить часть запросов напрямую. Если можно, начните с одного устройства. [Проверьте его адрес](check-connection.ru.md) и убедитесь, что при отключении сервера VPN новая страница перестаёт открываться.

Для отмены уберите новое правило устройства, выключите и удалите новый профиль, верните прежние маршруты, файрвол и DNS. В OpenWrt команда `ifdown pwhome` останавливает только созданный вами интерфейс с таким именем. Для OpenClash остановите его и верните прежний файл и режим. На MikroTik перед отключением сверьте имя интерфейса. Восстановление из полной копии отменит и более поздние изменения, а роутер перезагрузится. Сначала прочитайте отдельные шаги в `steps.txt`.

Что-то не получается? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
