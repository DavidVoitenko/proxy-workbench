---
layout: guide
lang: ru
title: "Весь Linux через один адрес"
description: "Как направить весь трафик Linux через один прокси или сервер с пробным запуском и проверкой."
entrance: expert
order: 36
---

# Весь Linux через один адрес

[English](linux-whole-system.md)

Настройки прокси в браузере не затрагивают терминал, фоновые службы и часть программ Linux. Можно пустить всю систему через один адрес готовой командой и сразу проверить результат.

На рабочем столе запустите программу от обычного пользователя. В разделе **Интернет → Все способы и настройки** выберите [Весь компьютер](whole-computer.ru.md). Система запросит разрешение через polkit только для части программы, которая настраивает сеть. В системах с systemd можно [разрешить один раз](whole-computer.ru.md#подключаться-без-вопроса-каждый-раз).

Команды ниже предназначены для сервера с системной установкой `proxy-workbench`. Не запускайте AppImage от root. Для полной защиты (`--device --kill-switch`) нужны ядро Linux 5.12 или новее, поддержка nftables (`nf_tables`) и команда `ip`. Менять правила iptables вручную не нужно. Для автозапуска нужен `systemd`. Каждый пользователь хранит свои ключи отдельно, поэтому во всех шагах используйте одну учётную запись.

1. Установите компонент Mihomo для root: `sudo proxy-workbench unblock install`.
2. Сохраните адрес (прокси `socks5://user:pass@host:port`, `http://...` или ссылку сервера `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, вставьте строку и нажмите Ctrl+D. Для строки вида `host:port` без схемы добавьте `--kind socks5` или `--kind http`.
3. Начните с пятиминутной пробы, чтобы всё вернулось само при потере связи:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   При входе по SSH программа находит порт SSH и оставляет его открытым. Если порт не найден, добавьте `--open-port 22`. После проверки уберите `--try-minutes 5` (или замените `--own` на `--auto --agree` для публичных серверов).
4. Во втором терминале проверьте состояние и внешний адрес:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Отключитесь через `Ctrl+C` или `sudo proxy-workbench unblock down`. Для автозапуска вместе с Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

## Если не получилось

- **Работает другой VPN (WireGuard, Tailscale).** Флаг `--device` откажет, чтобы не оборвать его связь; отключите его или войдите по прямому SSH.
- **Root пишет, что ключей нет.** Команда `add` без `sudo` сохранила ключи обычному пользователю; повторите `sudo proxy-workbench unblock add`.
- **Нужен доступ к порту службы на сервере.** Добавьте `--open-port PORT` (только TCP самого сервера; контейнеры Docker остаются закрыты).
- **Подробнее.** Смотрите [Сервер Linux без экрана](../vpn/linux-server.ru.md).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
