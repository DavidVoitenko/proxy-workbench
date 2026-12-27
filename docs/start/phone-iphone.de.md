---
layout: guide
lang: de
title: "Ein iPhone verbinden: drei Möglichkeiten"
description: "Mit kostenlosen Servern vom Computer, ohne App im selben WLAN oder mit Ihrem eigenen Proxy."
entrance: open
order: 3
---

# Ein iPhone verbinden: drei Möglichkeiten

[English](phone-iphone.md)

**Telefon und andere Geräte → iPhone und Apple TV → VPN mit automatischem Serverwechsel**

Installieren Sie die kostenlose App sing-box auf dem iPhone oder iPad. Wählen Sie „Neues Profil“ → „QR-Code scannen“. Speichern Sie das Profil und erlauben Sie die VPN-Verbindung. Funktioniert ohne diesen Computer. Die Liste wird automatisch aktualisiert. Betreiber öffentlicher Server können sehen, welche Websites Sie besuchen.

[sing-box · Profil mit zusätzlichen Optionen](iphone-auto-switch.de.md) · [Ohne Apps und App Store](iphone-built-in-vpn.de.md) · [Proxy Workbench zum Home-Bildschirm hinzufügen](iphone-home-screen.de.md)

Kein Computer? [Kostenloses VPN auf einem iPhone ohne Computer einrichten](iphone-without-computer.de.md). Nicht sicher, welcher Weg passt? [Drei kurze Fragen beantworten](iphone.de.md).

**Zuerst am Computer:** Öffnen Sie Proxy Workbench, wählen Sie **Internet**, drücken Sie **Alle Wege und Einstellungen** und dann **Telefon, Fernseher, Konsole oder Router verbinden** und **iPhone und Apple TV**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Was Sie brauchen | Unterwegs nutzbar |
| --- | --- | --- |
| [1. Mit kostenlosen Servern](#1-mit-kostenlosen-servern) | Nichts Eigenes | Ja, solange die Server in der Liste noch funktionieren |
| [2. Ohne Apps, über dieses WLAN](#2-ohne-apps-über-dieses-wlan) | Einen eingeschalteten Computer | Nein |
| [3. Mit eigenem Proxy](#3-mit-eigenem-proxy) | Einen gekauften Proxy | Ja |

## 1. Mit kostenlosen Servern

1. Wählen Sie am Computer **Über kostenlose Server** und drücken Sie **Server finden und Code zeigen**. Der Computer sucht kostenlose Server, prüft sie und zeigt einen Code.
2. Richten Sie die iPhone-Kamera auf den Code und öffnen Sie die Seite. Safari warnt, dass die Verbindung nicht privat ist. Das ist zu erwarten, denn die Seite liegt auf Ihrem eigenen Computer: Tippen Sie auf **Details anzeigen** und dann auf **Diese Website besuchen**.
3. Die Seite füllt die Angaben selbst aus. Nur wenn sie nach einem Code fragt, geben Sie den vom Computer angezeigten Code ein und tippen auf **Empfangen**.
4. Tippen Sie auf **… installieren** mit dem Namen der App und laden Sie sie aus dem App Store.
5. Kehren Sie zur Seite zurück und tippen Sie auf **Zu … hinzufügen** mit demselben Namen.
6. Schalten Sie die Verbindung in der App ein. Das iPhone fragt nach einer VPN-Konfiguration. Tippen Sie auf **Erlauben**.
7. Öffnen Sie die Website, die vorher nicht erreichbar war.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Der Computer zeigt einen Code für das iPhone" width="440">

Die Liste auf dem Handy wird aktualisiert, solange der Computer eingeschaltet ist und beide Geräte im selben WLAN sind. Unterwegs bleibt die letzte Liste auf dem Handy. Kostenlose Server fallen schnell aus.

Diese Server werden von Fremden betrieben. Sie sehen, welche Websites Sie öffnen. Geben Sie darüber keine Passwörter ein und rufen Sie keine Bank auf.

## 2. Ohne Apps, über dieses WLAN

**WLAN zu Hause**

Für iPhone und iPad in diesem Netzwerk. Lassen Sie den Computer eingeschaltet. Alle Websites müssen über einen Server laufen. Das Profil richtet WLAN und Proxy ein. Das Passwort bleibt im Profil auf Ihrem Gerät gespeichert. Ohne diesen Computer laden Seiten in Safari lange oder es erscheint eine Fehlermeldung. Apps, die den Proxy ignorieren, können sich direkt verbinden. Die Freigabe bleibt aktiv, bis Sie sie ausschalten.

**QR-Code zeigen** · Ein Download im Heimnetzwerk innerhalb von 5 Minuten. Zeigen Sie den Code niemandem. Öffnen Sie den Link aus dem Code im selben Netzwerk in Safari. Vergleichen Sie bei einer Warnung die Adresse und den Fingerabdruck des Zertifikats. Erlauben Sie den Download. Wählen Sie innerhalb von 8 Minuten „Einstellungen“ → „Profil geladen“ → „Installieren“.

**Freigabe für alle Geräte beenden** · Freigabe beendet. Entfernen Sie das WLAN-Profil in den Geräteeinstellungen, um den bisherigen Zugang wiederherzustellen.

### Weitere Möglichkeiten mit diesem Computer

1. Drücken Sie am Computer **Verbinden** und warten Sie, bis **Sie sind verbunden** angezeigt wird.
2. Wählen Sie **Ohne App, über dieses WLAN**. Ein Code wird angezeigt.
3. Scannen Sie ihn mit dem iPhone und tippen Sie auf der Seite auf **Adresse kopieren**.
4. Öffnen Sie auf dem iPhone **Einstellungen → WLAN** und tippen Sie neben Ihrem Netzwerk auf das „i“.
5. Öffnen Sie ganz unten **Proxy konfigurieren**, wählen Sie **Automatisch**, fügen Sie die Adresse in das Feld **URL** ein und tippen Sie auf **Speichern**.
6. Gehen Sie zurück zur Seite und tippen Sie auf **Prüfen**.

Das funktioniert mit Safari und den meisten Apps. Anrufe, Spiele, E-Mails und manche Messenger laufen nicht über den Computer. Für Telegram gibt es auf derselben Seite eine eigene Taste. Diese Verbindung funktioniert, bis Sie die Freigabe am Computer ausschalten, auf bis zu acht Geräten gleichzeitig: Für das nächste Handy drücken Sie **Noch ein Telefon**. Wenn der Computer ausgeschaltet ist oder etwa anderthalb Minuten keine Verbindung hat, sagt das iPhone Ihnen nichts: Es geht direkt ins Internet, und Websites sehen Ihre eigene Adresse. Sobald die Verbindung wieder da ist, funktioniert dieselbe Adresse wieder. Einen neuen Code und eine neue Adresse brauchen Sie nur, wenn der Router dem Computer eine andere Adresse gegeben hat.

**Wenn Sie fertig sind,** wählen Sie an derselben Stelle **Aus**. Sonst öffnen sich Websites langsam, gar nicht oder direkt mit Ihrer eigenen Adresse, sobald der Computer ausgeschaltet ist.

## 3. Mit eigenem Proxy

1. [Fügen Sie am Computer Ihren Proxy hinzu](own-proxy.de.md) und verbinden Sie sich.
2. Drücken Sie **Alle Wege und Einstellungen** und dann **Telefon, Fernseher, Konsole oder Router verbinden**, **iPhone und Apple TV** und **Über meinen Server**. Ein Code wird angezeigt.
3. Führen Sie auf dem iPhone die Schritte 2 bis 7 des ersten Wegs aus.

Danach funktioniert das Handy ohne Computer. Über den Code kann man auf Ihren Proxy zugreifen. Zeigen Sie ihn deshalb keinen Fremden. Einen Link zu [Ihrem eigenen Server](i-have-a-key.de.md) können Sie genauso ans Handy weitergeben.

## Wenn es nicht funktioniert

- **Die Seite öffnet sich auf dem Handy nicht.** Prüfen Sie, ob das Handy mit demselben WLAN verbunden ist. In einem Gastnetz können Geräte oft nicht miteinander kommunizieren.
- **Die App ist im App Store nicht verfügbar.** Welche Apps angezeigt werden, hängt vom Land Ihres Kontos ab. Drücken Sie am Computer **Andere App wählen**.
- **Die App verlangt sofort Geld.** Vergleichen Sie den Namen des Entwicklers mit der Angabe auf der Seite. Es gibt Nachahmungen. Auch manche seriösen Apps kosten Geld; wählen Sie dann eine andere.
- **Das Handy ist verbunden, aber Websites öffnen sich nicht.** Zeigen Sie den Code noch einmal an und übertragen Sie eine aktuelle Liste oder wählen Sie den zweiten Weg.
- **Ihr eigener Proxy passt nicht.** Der Computer nennt den Grund. Drücken Sie **Andere App wählen**.
- **Sie haben keinen Computer.** Nutzen Sie die [Anleitung für ein kostenloses VPN ohne Computer](iphone-without-computer.de.md). Für den dritten Weg mit eigenem Proxy genügt einmalig der Computer einer Person in Ihrer Nähe.

Diese Apps stammen von anderen Anbietern; dieses Projekt ist nicht für sie verantwortlich.

Siehe auch: [verschlüsseltes DNS in einer Datei und WLAN-Proxy](iphone-dns-proxy.de.md) · [fünf kostenlose Apps ohne Computer](iphone-apps.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
