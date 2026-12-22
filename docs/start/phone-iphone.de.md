---
layout: guide
lang: de
title: "Ein iPhone verbinden: drei Möglichkeiten"
description: "Mit eigenem Server, mit kostenlosen Servern vom Computer oder ohne App im selben WLAN."
entrance: open
order: 3
---

# Ein iPhone verbinden: drei Möglichkeiten

[English](phone-iphone.md)

Wir haben keine eigene iPhone-App. Ihr Computer bereitet alles vor, und das iPhone scannt einen Code. Computer und Handy müssen mit demselben WLAN verbunden sein.

**Zuerst am Computer:** Öffnen Sie Proxy Workbench, wählen Sie **Offenes Internet**, drücken Sie **Handy verbinden** und dann **iPhone**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download).

| | Was Sie brauchen | Funktioniert auch unterwegs |
| --- | --- | --- |
| [1. Mit eigenem Server](#1-mit-eigenem-server) | Einen Link von einem VPN-Anbieter, einer vertrauten Person oder Ihrem Server | Ja |
| [2. Ohne eigenen Server](#2-ohne-eigenen-server) | Nichts | Ja, solange die Server aus der Liste noch funktionieren |
| [3. Ohne Apps, über dieses WLAN](#3-ohne-apps-über-dieses-wlan) | Einen eingeschalteten Computer | Nein |

## 1. Mit eigenem Server

1. [Fügen Sie am Computer den Link hinzu](i-have-a-key.de.md) und wählen Sie **Mit eigenem Server**. Ein Code wird angezeigt.
2. Richten Sie die iPhone-Kamera auf den Code und öffnen Sie die Seite.
3. Geben Sie die Zahl ein, die der Computer anzeigt, und tippen Sie auf **Empfangen**.
4. Tippen Sie auf **Installieren** und laden Sie die App aus dem App Store.
5. Kehren Sie zur Seite zurück und tippen Sie neben dem Namen der App auf **Hinzufügen**.
6. Schalten Sie die Verbindung in der App ein. Das iPhone fragt nach einer VPN-Konfiguration. Tippen Sie auf **Erlauben**.
7. Öffnen Sie die Webseite, die vorher nicht erreichbar war.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Der Computer zeigt einen Code für das iPhone und eine einzugebende Zahl" width="440">

Danach funktioniert das Handy ohne Computer. Über den Code kann man auf Ihren Server zugreifen. Zeigen Sie ihn deshalb keinen fremden Menschen.

## 2. Ohne eigenen Server

1. Wählen Sie am Computer **Ohne eigenen Server**.
2. Drücken Sie **Server suchen und Code anzeigen**. Der Computer sucht kostenlose Server und prüft sie.
3. Führen Sie auf dem iPhone die Schritte 2 bis 7 aus dem ersten Abschnitt aus.

Die Liste auf dem Handy wird automatisch aktualisiert, solange der Computer eingeschaltet ist und beide Geräte im selben WLAN sind. Unterwegs bleibt die letzte Liste auf dem Handy. Kostenlose Server fallen schnell aus.

Diese Server werden von fremden Menschen betrieben. Sie sehen, welche Webseiten Sie öffnen. Geben Sie darüber keine Passwörter ein und rufen Sie keine Bank auf.

## 3. Ohne Apps, über dieses WLAN

1. Drücken Sie am Computer **Verbinden** und warten Sie, bis **Verbunden** angezeigt wird.
2. Wählen Sie **Ohne Apps, über dieses WLAN**. Ein Code wird angezeigt.
3. Scannen Sie ihn mit dem iPhone und tippen Sie auf der Seite auf **Adresse kopieren**.
4. Öffnen Sie auf dem iPhone **Einstellungen → WLAN** und tippen Sie neben Ihrem Netzwerk auf das „i“.
5. Öffnen Sie ganz unten **Proxy konfigurieren**, wählen Sie **Automatisch**, fügen Sie die Adresse in das Feld **URL** ein und tippen Sie auf **Sichern**.
6. Gehen Sie zurück zur Seite und tippen Sie auf **Prüfen**.

Das funktioniert mit Safari und den meisten Apps. Anrufe, Spiele, E-Mails und manche Messenger laufen nicht über den Computer. Für Telegram gibt es auf derselben Seite eine eigene Taste. Der Code gilt für ein Handy und wird nach zwei Stunden ungültig.

**Wenn Sie fertig sind,** wählen Sie an derselben Stelle **Aus**. Sonst werden Webseiten sehr langsam oder gar nicht geöffnet, sobald der Computer ausgeschaltet ist.

## Wenn es nicht funktioniert

- **Die Seite öffnet sich auf dem Handy nicht.** Prüfen Sie, ob das Handy mit demselben WLAN verbunden ist. In einem Gastnetz können Geräte oft nicht miteinander kommunizieren.
- **Die App ist im App Store Ihres Landes nicht verfügbar.** Drücken Sie am Computer **Andere App auswählen**.
- **Die App verlangt sofort Geld.** Vergleichen Sie den Namen des Entwicklers mit der Angabe auf der Seite. Es gibt Nachahmungen. Auch manche seriösen Apps kosten Geld; wählen Sie dann eine andere.
- **Das Handy ist verbunden, aber Webseiten öffnen sich nicht.** Zeigen Sie den Code noch einmal an und übertragen Sie eine aktuelle Liste oder wählen Sie die dritte Möglichkeit.
- **Ihr eigener Server passt nicht.** Der Computer erklärt den Grund. Wählen Sie eine andere App oder einen anderen Server.
- **Sie haben keinen Computer.** Installieren Sie eine dieser Apps und fügen Sie den Link Ihres VPN-Anbieters ein: Happ, Streisand, Karing, Hiddify oder Shadowrocket.

Diese Apps stammen von anderen Anbietern; dieses Projekt ist nicht für sie verantwortlich. Wir haben alle drei Möglichkeiten ohne echtes iPhone geprüft.
