---
layout: guide
lang: de
title: "VPN auf dem iPhone über Telegram"
description: "Lassen Sie „Alle Länder“ ausgewählt oder wählen Sie ein Land. Bestätigen Sie den Import in sing-box. Wählen Sie das neue Profil in sing-box, schalten Sie das VPN ein und tippen Sie auf „Erlauben“. Tippen Sie hier auf „VPN prüfen“, um zu sehen, welches Land Websites erkennen."
entrance: open
order: 14.8
---

# VPN auf dem iPhone über Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Öffnen Sie die [Mini App](https://t.me/ProxyWorkbenchBot?startapp) oder senden Sie `/start` im privaten Chat an **@ProxyWorkbenchBot**. Ohne Telegram können Sie direkt Safari nutzen.

[Kostenloses VPN fürs iPhone](https://proxyworkbench.com/iphone.de.html) · [VPN auf dem iPhone mit automatischem Serverwechsel](iphone-auto-switch.de.md) · [Kostenloser Proxy für Telegram, der funktioniert](free-telegram-proxy.de.md)

## VPN auf dem iPhone

[Mini App · VPN einrichten](https://t.me/ProxyWorkbenchBot?startapp) · `/start` → iPhone · `/iphone`

1. **App installieren** · [sing-box aus dem App Store installieren](https://apps.apple.com/app/id6785326793)
2. **Land wählen** (`/country`) → **Zu sing-box hinzufügen** → Safari.
3. Lassen Sie **Alle Länder** ausgewählt oder tippen Sie auf **Land auswählen**. Tippen Sie auf **Zu sing-box hinzufügen**, dann auf **Öffnen** und bestätigen Sie den Import. Tippen Sie in sing-box auf **Import**, dann auf **Create**.
4. Tippen Sie beim ersten Mal in sing-box auf **Install Network Extension**, dann auf **Erlauben**, und geben Sie Ihren iPhone-Code ein. Wählen Sie das neue Profil und tippen Sie auf ▶︎. Tippen Sie auf der Einrichtungsseite auf **VPN prüfen**.

Schalten Sie das VPN in sing-box aus. Verbindet es sich erneut, deaktivieren Sie in den VPN-Einstellungen die Verbindung bei Bedarf.

QR. Scannen Sie den Code auf dem zweiten Telefon in der VPN-App. Der Bot zählt alle Server, die geantwortet haben. Das Profil enthält eine Auswahl.

- Alle Länder · `iphone.json`
- Land wählen · `servers/CC.json`
- Geprüft · Die Liste ist älter als ein Tag. Tippen Sie auf „Liste aktualisieren“ und aktualisieren Sie dann das Profil in sing-box.

**Klappt nicht?** Aktualisieren Sie die Serverliste, wählen Sie ein anderes Land und prüfen Sie erneut. [Es funktioniert nicht: Was nun?](it-does-not-work.de.md) · [Kostenloses VPN auf dem iPhone ohne Computer](iphone-without-computer.de.md)

`/iphone` · `/android` · `/desktop` · `/country` · `/proxy` · `/check` · `/help` · `/share`

## Telegram · `/start …` · `/stop`

Bei einem privaten Bot senden Sie `/start`, ein Leerzeichen und den einmaligen Einladungscode. Der Link enthält den Schlüssel und läuft über Telegram. Geben Sie ihn nicht weiter. Der Bot läuft bei eingeschaltetem Rechner des Betreibers höchstens 8 Stunden. Mit `/stop` erhalten Sie keine weiteren Links. Nur der Betreiber kann einen erhaltenen Schlüssel sperren.

[Proxy Workbench · Telegram (EN/RU)](../../packaging/community/telegram-bot.md)

Fremde betreiben diese kostenlosen Server und können sehen, welche Websites Sie aufrufen. Geben Sie über diese Server keine Passwörter ein und nutzen Sie kein Onlinebanking. Wir haben keinen Einfluss auf diese Apps. Der Bot läuft auf Telegram-Servern und führt kein Chatprotokoll; er nutzt Chatnummer und Sprache für Antworten und zählt Anfragen eine Minute lang. Die Mini App lädt das Telegram-Skript (`telegram.org`) und Serverlisten von GitHub; Cloudflare sieht Ihre IP nur beim Tippen auf **VPN prüfen**.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
