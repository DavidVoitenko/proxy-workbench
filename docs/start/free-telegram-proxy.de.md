---
layout: guide
lang: de
title: "Funktionierender kostenloser Proxy für Telegram"
description: "Bringen Sie Telegram mit einer lokalen Brücke ohne fremde Server, frischen kostenlosen SOCKS5-Proxys alle 3 Stunden oder einem Ein-Knopf-VPN zum Laufen."
entrance: open
order: 7.5
---

# Funktionierender kostenloser Proxy für Telegram

[English](free-telegram-proxy.md)

In Proxy Workbench haben Sie drei Möglichkeiten: eine lokale Brücke am Computer ohne fremden Server, geprüfte kostenlose SOCKS5-Proxys von der [Serverseite](https://proxyworkbench.com/servers.de.html#links-proxies) oder aus der App, oder das vollständige Ein-Knopf-VPN.

**Diesen Knopf brauchen Sie: Für Telegram einschalten**

## 1. Lokale Brücke am Computer (ohne fremden Server)

Am besten für Nachrichten am Computer, ohne Daten über Fremde zu senden:

1. Öffnen Sie Proxy Workbench und wählen Sie **Internet**.
2. Öffnen Sie **Alle Wege und Einstellungen → Kostenlose Wege: ohne Server, Telegram → Telegram**.
3. Klicken Sie auf **Für Telegram einschalten** und dann auf **In Telegram öffnen**.
4. Klicken Sie in Telegram auf **Proxy verbinden** (`127.0.0.1`). Lassen Sie Proxy Workbench laufen, solange Sie chatten.

Alle Schritte und wie Sie es später ausschalten: [Telegram wieder nutzen](telegram.de.md).

## 2. Geprüfte kostenlose SOCKS5-Proxys

- **Von der Live-Seite:** Öffnen Sie [servers.html](https://proxyworkbench.com/servers.de.html#links-proxies) und kopieren Sie `proxies/socks5.txt` (alle 3 Stunden von GitHub geprüft; nutzen Sie den Link **Spiegelserver**, falls GitHub nicht öffnet). Fügen Sie eine Adresse in die Proxy-Einstellungen von Telegram ein.
- **In der Computer-App:** Wählen Sie **Prüfen → Weitere Einstellungen**, wählen Sie unter **Wofür brauchen Sie den Proxy?** die Option **Telegram-Webseite** und klicken Sie auf **Suchen**. Klicken Sie auf **Kopieren** für eine Liste funktionierender Adressen, oder schalten Sie **Gateway** (`127.0.0.1:8899`) ein und klicken Sie auf **In Telegram Desktop öffnen**. Siehe [Funktionierende kostenlose Proxys finden](find-free-proxies.de.md) und [Eine Adresse für mein Programm](one-address.de.md).
- **Auf einem Android-Handy:** Öffnen Sie in **Workbench VPN** **Mehr → Kostenlose Proxys → Proxys suchen**, filtern Sie nach **SOCKS5**, kopieren Sie eine Adresse und fügen Sie sie in den Proxy-Einstellungen von Telegram ein.

## Ehrlich über kostenlose Proxys für Telegram

- **Sprach- und Videoanrufe:** Die Prüfung **Telegram-Webseite** testet nur die öffentliche Webseite, keine Anrufe. Die meisten kostenlosen SOCKS5-Proxys und das lokale Gateway übertragen kein UDP. Für Anrufe verbinden Sie sich mit einem Knopf und schalten [**Ganzer Computer**](whole-computer.de.md) ein (oder nutzen **Workbench VPN** auf Android mit einem Server, der UDP durchlässt).
- **Kurze Lebensdauer:** Kostenlose Proxys fallen schnell aus. Prüfen Sie sie kurz vor der Nutzung erneut.
- **Sicherheit:** Fremde betreiben kostenlose Proxys. Proxy Workbench fragt Sie nie nach Ihrem Telegram-Anmeldecode oder Passwort ([Telegram FAQ](https://telegram.org/faq)). Telegram verschlüsselt Ihre Nachrichten wie gewohnt selbst.
- **Ihre eigenen Proxys:** Wenn Sie eine eigene SOCKS5- oder MTProto-Liste haben, siehe [Persönliche SOCKS5- und MTProto-Einstellungen übertragen](../gateway/telegram-profile.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
