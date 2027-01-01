---
layout: guide
lang: ru
title: "WireGuard на Linux с окном"
description: "Как подключить файл WireGuard или AmneziaWG .conf через окно Proxy Workbench на Linux."
entrance: expert
order: 37
---

# WireGuard на Linux с окном

[English](wireguard-linux-window.md)

У вас есть файл WireGuard `.conf` на Linux, и вы хотите подключаться через окно Proxy Workbench, а не вручную запускать `wg-quick`.

Программа уже умеет два способа работы с `.conf` на Linux: вставку текста во вкладке **Интернет** (подходят и WireGuard, и AmneziaWG) или временный профиль в NetworkManager.

1. Откройте Proxy Workbench на Linux и слева выберите **Интернет**. Программы ещё нет? [Скачайте её](https://proxyworkbench.com/download.ru.html) и [откройте безопасно](../program/download-warnings.ru.md).
2. Откройте файл `.conf` в текстовом редакторе и скопируйте всё содержимое (секции `[Interface]` и `[Peer]`). Можно один раз прочитать файл из терминала командой `proxy-workbench unblock add --file tunnel.conf` и пропустить шаг 3.
3. Нажмите **У меня есть свой прокси**, вставьте текст файла в поле и нажмите **Проверить и подключить**.
4. Дождитесь надписи **Вы подключены**. Чтобы через WireGuard шли и программы вне браузера, откройте **Все способы и настройки** и включите **Весь компьютер** ([подробнее](whole-computer.ru.md)).
5. Нажмите **Отключить**, когда захотите вернуть обычный интернет.

## Через NetworkManager без вставки ключа

Чтобы не вставлять ключ в текстовое поле, запустите Desktop с переменной `PROXY_WORKBENCH_HOST_VPN=1` (нужны NetworkManager, `nmcli`, `busctl` с JSON и PyGObject). Выключите доступ к шлюзу из LAN, откройте **Шлюз → Временный WireGuard**, введите полный путь к файлу `.conf` (права `0400` или `0600`), затем нажмите **Проверить перед регистрацией → Зарегистрировать профиль** и **Предпросмотр подключения → Подключить VPN**. Полные требования: [проверка профиля WireGuard](../vpn/wireguard-profile.ru.md).

## Если не получилось

- **Программа не узнаёт текст.** Проверьте, что скопированы обе секции: `[Interface]` (`PrivateKey`, `Address`) и `[Peer]` (`PublicKey`, `Endpoint`).
- **На Linux нет переключателя «Весь компьютер».** Установите `polkit` (`pkexec`) и перезапустите Proxy Workbench.
- **«Временный WireGuard» отклоняет файл.** Выполните `chmod 600 file.conf`, выключите доступ к шлюзу из LAN и уберите команды `PreUp`/`PostUp` и поля AmneziaWG. Для AmneziaWG используйте шаги для вкладки **Интернет** выше.
- **Берегите ключи.** Не отправляйте файл `.conf` и его ключи в чаты или открытые отчёты.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
