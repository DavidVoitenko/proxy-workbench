---
layout: guide
lang: uk
title: "Спрямувати весь Linux через одну адресу"
description: "Пустіть усю систему Linux через один проксі чи адресу сервера з пробним запуском і перевіркою."
entrance: expert
order: 36
---

# Спрямувати весь Linux через одну адресу

[English](linux-whole-system.md)

Налаштування проксі в браузері не стосуються інструментів термінала, фонових служб і багатьох програм Linux. Ви можете спрямувати всю систему Linux через одну адресу за допомогою готової команди й перевірки.

Повний захист (`--device --kill-switch`) працює від root і потребує ядра Linux 5.12 або новішого (і `systemd` для автозапуску). Кожен користувач зберігає окремі ключі, тому залишайте `sudo` на кожному кроці.

1. Установіть компонент Mihomo для root: `sudo proxy-workbench unblock install`.
2. Збережіть свою адресу (проксі на кшталт `socks5://user:pass@host:port`, `http://...` або посилання на сервер типу `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, вставте рядок і натисніть Ctrl+D. Для звичайного проксі `host:port` без схеми додайте `--kind socks5` або `--kind http`.
3. Спочатку запустіть п’ятихвилинну пробу, щоб усе повернулося само, якщо зникне доступ:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Через SSH застосунок знаходить порт SSH і залишає його доступним. Якщо він не може визначити порт, додайте `--open-port 22`. Після перевірки приберіть `--try-minutes 5` (або замініть `--own` на `--auto --agree` для публічних серверів).
4. У другому терміналі перевірте стан і видиму зовнішню адресу:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Відключіться за допомогою `Ctrl+C` або `sudo proxy-workbench unblock down`. Щоб запускати автоматично разом із Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

На робочому столі Linux із вікном натомість увімкніть **Інтернет → Усі способи й налаштування → Увесь комп’ютер** (потрібен `polkit`/`pkexec`; дивіться [Оберіть, що йде через VPN](whole-computer.uk.md)).

## Якщо не вийшло

- **Працює інший VPN (WireGuard, Tailscale).** `--device` відмовляється запускатися, щоб не порушити той тунель; спочатку вимкніть його або зайдіть через прямий SSH.
- **Root пише, що ключів немає.** Запуск `add` без `sudo` зберіг ключі для звичайного користувача; виконайте `sudo proxy-workbench unblock add`.
- **Потрібно залишити відкритим вхідний порт служби.** Додайте `--open-port PORT` (TCP на самому хості; контейнери Docker залишаються заблокованими kill switch).
- **Докладніше.** Дивіться [Сервер Linux без екрана](../vpn/linux-server.md).

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
