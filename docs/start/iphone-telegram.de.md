---
layout: guide
lang: de
title: "VPN auf dem iPhone über Telegram"
description: "Holen Sie sich ein Profil oder einen QR-Code vom Bot, öffnen Sie die Einrichtungsseite in Safari oder fügen Sie einen Server hinzu, den jemand geteilt hat, den Sie kennen."
entrance: open
order: 14.8
---

# VPN auf dem iPhone über Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Öffnen Sie die [Mini App](https://t.me/ProxyWorkbenchBot?startapp) oder senden Sie `/start` und tippen Sie auf **VPN auf dem iPhone**. Der Befehl `/iphone` öffnet die Karte direkt. Falls Telegram nicht erreichbar ist, öffnen Sie die [iPhone-Seite](https://proxyworkbench.com/iphone.de.html) in Safari.

## Kostenloses VPN in drei Schritten

1. Tippen Sie auf **1. App installieren**. Installieren Sie die kostenlose App **sing-box** aus dem App Store.
2. Kehren Sie zu Telegram zurück und tippen Sie auf **2. Zu sing-box hinzufügen**. Bleibt die Seite in Telegram, öffnen Sie das Browser-Menü und wählen **In Safari öffnen**. Tippen Sie auf **Zu sing-box hinzufügen**, erlauben Sie Safari das Öffnen der App und bestätigen Sie den Import. Tippen Sie in sing-box auf **Import**, dann auf **Create**.
3. Tippen Sie beim ersten Mal in sing-box auf **Install Network Extension**, dann auf **Erlauben**, und geben Sie Ihren iPhone-Code ein. Wählen Sie das neue Profil und tippen Sie auf ▶︎. Die App wechselt Server automatisch. Mit demselben Schalter schalten Sie das VPN wieder aus.

In der Mini App können Sie die Schrittnummern antippen, um sie als erledigt zu markieren. Die grüne Taste öffnet den nächsten Schritt. Schalten Sie das VPN in sing-box ein.

**Bestimmtes Land gesucht?** Tippen Sie vor Schritt 2 auf **Land wählen** oder senden Sie `/country`. Länder mit den kürzesten Antwortzeiten bei der letzten Prüfung stehen zuerst. Die Zahl neben jedem Land nennt die Zahl der antwortenden Server. Geben Sie einen Namen oder einen Ländercode ein. Wählen Sie das Land und tippen Sie dann auf **Zu sing-box hinzufügen**. Um die Auswahl aufzuheben, wählen Sie **Alle Länder**. In der Mini App tippen Sie auf den Stern, um ein Land auf diesem Gerät als Favorit zu speichern. Ein weiteres Tippen entfernt es wieder.

Der Bot zeigt an, wie viele Server geantwortet haben und vor wie langer Zeit sie geprüft wurden. Dafür nutzt er die UTC-Zeit der Prüfung. Das [Profil](iphone-auto-switch.de.md) enthält eine Auswahl an Servern. Ist die Liste älter als ein Tag, aktualisieren Sie sie. Verschwindet ein Land, wählen Sie ein anderes oder probieren Sie es später noch einmal.

**Ein weiteres Handy einrichten?** Tippen Sie auf der iPhone-Karte auf **QR**. Scannen Sie den Code auf dem zweiten Handy mit der Kamera-App oder wählen Sie in sing-box **Neues Profil** → **QR-Code scannen**. Sie können die Adresse aus der Beschriftung auch als Remote-Profil hinzufügen. Die Datei heißt `iphone.json` für alle Länder oder `servers/CC.json` für ein einzelnes Land.

**Klappt nicht?** Tippen Sie auf **Klappt nicht?** oder senden Sie `/help` und gehen Sie Schritt für Schritt vor. Siehe die [Anleitung](it-does-not-work.de.md) oder probieren Sie [andere iPhone-Apps](iphone-without-computer.de.md).

Mit `/check` vergleichen Sie Adressen. Tippen Sie vor dem Verbinden auf die erste Zeile, schalten Sie das VPN in sing-box ein und prüfen Sie die zweite Zeile. Eine geänderte Adresse allein beweist noch nicht, dass ein VPN aktiv ist. Der Befehl `/proxy` bietet einen Proxy nur für Telegram an. Bestätigen Sie in Telegram. Zum Ausschalten öffnen Sie die Proxy-Einstellungen in Telegram.

**Freunden empfehlen** öffnet die Chat-Auswahl. Die Karte enthält nur einen öffentlichen Link zum Bot. Sie wählen den Empfänger selbst und bestätigen vor dem Senden. Für andere Geräte nutzen Sie `/android` und `/desktop`.

**Wo ist der Kanal?** Neuigkeiten und neue Versionen stehen im Telegram-Kanal [@ProxyWorkbench](https://t.me/ProxyWorkbench). Das ist nicht der Bot: Der Bot richtet alles ein, der Kanal veröffentlicht nur News. Tippen Sie auf dem ersten Bildschirm des Bots auf **News im Kanal** (neben **Website**) oder neben **Freunden empfehlen** nach **Es funktioniert**. In der Mini App öffnen Sie **Hilfe** und suchen **Wo Sie uns finden**. Der Befehl `/links` zeigt den Kanal, die [Website](https://proxyworkbench.com/), GitHub, YouTube, TikTok und Instagram. Ein Link öffnet sich erst, wenn Sie ihn antippen.

## Server von jemandem nutzen, den Sie kennen

Der Betreiber eines privaten Bots gibt Ihnen eine eigene, einmalige Einladung. Schreiben Sie im privaten Chat `/start`, ein Leerzeichen und diesen Code. Kopieren Sie den Server-Link aus der Antwort. Wählen Sie in Karing **Profil hinzufügen** und **Aus Zwischenablage importieren**, oder scannen Sie den QR-Code in der App von einem anderen Bildschirm. Dieser Link enthält bereits den Schlüssel. Halten Sie ihn geheim und fügen Sie ihn auf keiner Website ein.

Der Bot läuft, solange der Computer des Betreibers eingeschaltet ist – höchstens 8 Stunden lang. Senden Sie `/stop`, um den Zugang zu beenden. Dann erhalten Sie keine weiteren Server-Antworten mehr. Nur der Betreiber des Servers kann einen Schlüssel sperren, den Sie bereits erhalten haben. Wie Sie einen eigenen Bot betreiben, zeigt die [Einrichtung für Betreiber (EN/RU)](../../packaging/community/telegram-bot.md).

## Datenschutz und Hilfe

- Fremde betreiben die kostenlosen Server. Sie können sehen, welche Websites Sie öffnen. Geben Sie darüber keine Passwörter ein und nutzen Sie kein Onlinebanking.
- Dieser Bot läuft auf Servern von Telegram. Er nutzt Ihre Chatnummer und Sprache zum Antworten und führt eine Minute lang einen Anfragezähler. Nachdem Sie auf **Es funktioniert** getippt haben, merkt sich das Chat-Menü dies, damit es nicht erneut nach einem Stern fragt. Der Bot führt kein Chatprotokoll.
- Die Mini App lädt das Telegram-Web-App-Skript von `telegram.org` und liest Serverlisten von GitHub, das Ihre IP-Adresse sieht. Cloudflare sieht sie erst, wenn Sie auf **Prüfen** tippen. Die Ergebnisse bleiben nur im Speicher des offenen Fensters. Der Bot fragt niemals nach Ihrer Telefonnummer, Ihrem Passwort oder Ihrem Anmeldecode.
- Öffnet sich Telegram nicht, nutzen Sie [Safari](https://proxyworkbench.com/iphone.de.html) oder die [Anleitung für einen kostenlosen Telegram-Proxy](free-telegram-proxy.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
