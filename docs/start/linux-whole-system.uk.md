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

На комп’ютері з робочим столом запускайте застосунок від звичайного користувача. У розділі **Інтернет → Усі способи й налаштування** виберіть [Увесь комп’ютер](whole-computer.uk.md). Система запитає дозвіл через polkit лише для тієї частини, що налаштовує мережу.

Команди нижче призначені для сервера із системним установленням `proxy-workbench`. Не запускайте AppImage від імені root. Повний захист (`--device --kill-switch`) потребує ядра Linux 5.12 або новішого, підтримки nftables (`nf_tables`) і команди `ip`. Правила iptables вручну змінювати не потрібно. Для автозапуску потрібен `systemd`. Кожен користувач зберігає окремі ключі, тому використовуйте один і той самий обліковий запис на всіх кроках.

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

## Якщо не вийшло

- **Працює інший VPN (WireGuard, Tailscale).** `--device` відмовляється запускатися, щоб не порушити той тунель; спочатку вимкніть його або зайдіть через прямий SSH.
- **Root пише, що ключів немає.** Запуск `add` без `sudo` зберіг ключі для звичайного користувача; виконайте `sudo proxy-workbench unblock add`.
- **Потрібно залишити відкритим вхідний порт служби.** Додайте `--open-port PORT` (TCP на самому хості; контейнери Docker залишаються заблокованими через kill switch).
- **Докладніше.** Дивіться [Сервер Linux без екрана](../vpn/linux-server.md).

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
