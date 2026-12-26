---
layout: guide
lang: de
title: "Kostenloser Proxy für Telegram, der funktioniert"
description: "Öffnen Sie einen geprüften SOCKS5- oder MTProto-Proxy in Telegram, nutzen Sie eine lokale Brücke am Computer oder verbinden Sie sich mit einem VPN."
entrance: open
order: 7.5
---

# Kostenloser Proxy für Telegram, der funktioniert

[English](free-telegram-proxy.md)

## Einen Proxy in Telegram öffnen

1. Rufen Sie die Seite [Kostenlose Proxys für Telegram](https://proxyworkbench.com/telegram-proxy.de.html) auf. Achten Sie auf die angezeigte Prüfzeit.
2. Wählen Sie **In Telegram öffnen** und bestätigen Sie in der App mit **Proxy verbinden**. Falls die App nicht startet, versuchen Sie es mit **Über t.me öffnen**.
3. Um Ersatzadressen zu speichern, wählen Sie stattdessen **Einzeln hinzufügen**. Jeder Klick öffnet einen der drei schnellsten verfügbaren Proxys. Bestätigen Sie ihn in Telegram und kehren Sie für den nächsten zur Seite zurück. Es ist immer nur ein Proxy aktiv.

Der Betreiber des Proxys kann Ihre IP-Adresse und den Zeitpunkt der Verbindung sehen. Telegram verschlüsselt Ihre Nachrichten, sodass der Betreiber sie nicht lesen kann. Geben Sie Ihren Anmeldecode niemals weiter.

Wenn dieser MTProto-Proxy einen Kanal bewirbt, erscheint der Kanal in Ihrer Chatliste. Vor der Anmeldung können wir das nicht prüfen. Sie können den Proxy wechseln oder ausschalten.

## Wenn keine Nachrichten mehr ankommen

Wählen Sie in den Proxy-Einstellungen von Telegram eine gespeicherte Ersatzadresse. Oder gehen Sie zurück zur Seite, wählen Sie **Nächster**, öffnen Sie die neue Adresse und bestätigen Sie erneut. Antwortet keiner der Proxys, laden Sie die Seite neu, um nach einer aktuelleren Liste zu suchen, oder probieren Sie die lokale Brücke weiter unten aus.

## Einen Proxy ausschalten oder entfernen

Öffnen Sie auf dem Smartphone **Einstellungen → Daten und Speicher → Proxy-Einstellungen**. In Telegram Desktop wählen Sie **Einstellungen → Erweitert → Verbindungstyp**.

Schalten Sie **Proxy verwenden** aus oder wählen Sie **Proxy deaktivieren**. Um eine gespeicherte Adresse zu entfernen, öffnen Sie ihr Menü und wählen Sie **Löschen**. Die Einstellungen anderer Apps bleiben unverändert.

## So prüfen wir die Liste

Das Prüfprogramm auf GitHub sendet die erste Anfrage von Telegram zweimal über jeden SOCKS5- oder MTProto-Proxy. Dazwischen liegen mindestens 10 Sekunden. Die Seite zeigt bis zu 20 Adressen und jeweils die längere der beiden Antwortzeiten. In Ihrem Netz können die Ergebnisse abweichen. Die Prüfung endet vor der Anmeldung. Sie testet keine Anrufe und bestätigt nicht die Identität des Servers.

Die öffentlichen Listen stammen von [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) und [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)).

## Lokale Brücke am Computer (ohne fremden Server)

Ideal für Nachrichten am Computer, wenn Sie den Datenverkehr nicht über fremde Server leiten möchten.

1. Öffnen Sie Proxy Workbench und wählen Sie **Internet**.
2. Öffnen Sie **Alle Wege und Einstellungen → Kostenlose Wege: ohne Server, Telegram → Telegram**.
3. Klicken Sie auf **Für Telegram einschalten** und dann auf **In Telegram öffnen**.
4. Klicken Sie in Telegram auf **Proxy verbinden** (`127.0.0.1`). Lassen Sie Proxy Workbench laufen, solange Sie chatten.

Alle Schritte zum Ein- und Ausschalten finden Sie unter [Telegram wieder nutzen](telegram.de.md).

## Weitere Möglichkeiten, SOCKS5-Proxys zu finden

Für diese Listen wird der Zugriff auf Webseiten geprüft. Probieren Sie den Proxy auch in Telegram selbst aus.

- **Auf der Serverseite** öffnen Sie [servers.de.html](https://proxyworkbench.com/servers.de.html#links-proxies) und kopieren `proxies/socks5.txt`. Prüfungen auf GitHub aktualisieren die Datei alle 3 Stunden. Falls GitHub nicht erreichbar ist, nutzen Sie den Link **Spiegelserver**. Fügen Sie eine Adresse in die Proxy-Einstellungen von Telegram ein.
- **In der Computer-App:** Wählen Sie **Prüfen → Weitere Einstellungen**, wählen Sie unter **Wofür brauchen Sie den Proxy?** die Option **Telegram-Webseite** und klicken Sie auf **Suchen**. Klicken Sie auf **Kopieren** für eine Liste funktionierender Adressen, oder schalten Sie **Gateway** (`127.0.0.1:8899`) ein und klicken Sie auf **In Telegram Desktop öffnen**. Siehe [Funktionierende kostenlose Proxys finden](find-free-proxies.de.md) und [Eine Adresse für mein Programm](one-address.de.md).
- **Auf einem Android-Handy:** Öffnen Sie in **Workbench VPN** **Mehr → Kostenlose Proxys → Proxys suchen**, filtern Sie nach **SOCKS5**, kopieren Sie eine Adresse und fügen Sie sie in den Proxy-Einstellungen von Telegram ein.

## Was Sie über kostenlose Proxys für Telegram wissen sollten

- **Sprach- und Videoanrufe:** Die Prüfung **Telegram-Webseite** testet nur die öffentliche Webseite, keine Anrufe. Die meisten kostenlosen SOCKS5-Proxys und das lokale Gateway übertragen kein UDP. Für Anrufe stellen Sie die Verbindung per Knopfdruck her und schalten [**Ganzer Computer**](whole-computer.de.md) ein (oder nutzen **Workbench VPN** auf Android mit einem Server, der UDP durchlässt).
- **Kurze Lebensdauer:** Kostenlose Proxys fallen schnell aus. Prüfen Sie sie kurz vor der Nutzung erneut.
- **Sicherheit:** Fremde betreiben kostenlose Proxys. Proxy Workbench fragt Sie nie nach Ihrem Telegram-Anmeldecode oder Passwort ([Telegram FAQ](https://telegram.org/faq)). Telegram verschlüsselt Ihre Nachrichten wie gewohnt selbst.
- **Ihre eigenen Proxys:** Wenn Sie eine eigene SOCKS5- oder MTProto-Liste haben, lesen Sie [Persönliche SOCKS5- und MTProto-Einstellungen übertragen](../gateway/telegram-profile.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
