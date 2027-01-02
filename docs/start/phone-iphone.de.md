---
layout: guide
lang: de
title: "Ein iPhone verbinden: drei Möglichkeiten"
description: "sing-box nutzen, eigenen IKEv2-Server verbinden oder Heim-WLAN in einem Profil einrichten."
entrance: open
order: 3
---

# Ein iPhone verbinden: drei Möglichkeiten

[English](phone-iphone.md)

Öffnen Sie in Proxy Workbench **Handy und andere Geräte → iPhone und Apple TV**, um ein iPhone oder iPad einzurichten. Für sing-box brauchen Sie nur eine Internetverbindung. Um ein privates Profil zu übertragen, verbinden Sie beide Geräte mit demselben Heimnetzwerk. Eine kostenpflichtige Apple-Developer-Mitgliedschaft ist nicht nötig.

Kein Computer? [Kostenloses VPN auf einem iPhone ohne Computer einrichten](iphone-without-computer.de.md). Nicht sicher, welcher Weg passt? [Drei kurze Fragen beantworten](iphone.de.md).

**Zuerst am Computer:** Öffnen Sie Proxy Workbench, wählen Sie **Internet**, drücken Sie **Alle Wege und Einstellungen** und dann **Telefon, Fernseher, Konsole oder Router verbinden** und **iPhone und Apple TV**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Was Sie brauchen | Unterwegs nutzbar |
| --- | --- | --- |
| [sing-box](#1-mit-kostenlosen-servern) | Eine kostenlose App | Ja, die Liste wird über das Internet aktualisiert |
| [Integriertes VPN](iphone-built-in-vpn.de.md) | Ihren IKEv2-Server | Ja |
| [WLAN zu Hause](#2-ohne-apps-über-dieses-wlan) | Einen eingeschalteten Computer | Nein |
| [Mit eigenem Proxy](#3-mit-eigenem-proxy) | Einen gekauften Proxy | Ja |

## 1. Mit kostenlosen Servern

Wählen Sie sing-box. Installieren Sie die [kostenlose App](https://apps.apple.com/app/sing-box-mt/id6785326793), öffnen Sie sie, tippen Sie auf **Install Network Extension**, dann auf **Allow** und geben Sie den Code Ihres iPhones ein. Wählen Sie dann **New Profile** → **Scan QR Code**, scannen Sie den Code auf dem Computer und tippen Sie auf **Create**. Auto Update ist bereits eingeschaltet. Tippen Sie auf ▶︎, um das VPN zu starten. Auch die Kamera-App des iPhones kann diesen Code lesen. Ist der Scanner nicht verfügbar, [fügen Sie das Profil direkt auf dem Handy hinzu](iphone-auto-switch.de.md). Das [Profil wechselt die Server automatisch](iphone-auto-switch.de.md) und aktualisiert sich auch unterwegs ohne Computer.

Installieren Sie auf einem Mac ab macOS 13 [sing-box für macOS](https://sing-box.sagernet.org/en/docs/clients/apple/). Klicken Sie in Proxy Workbench auf **Link kopieren**. Erstellen Sie in sing-box ein Remote-Profil, fügen Sie den Link ein, speichern Sie und schalten Sie das VPN ein. Sie können das Profil von einem iPhone oder iPad auf ein [Apple TV](apple-tv.de.md) übertragen.

Wenn Sie [Ihren eigenen IKEv2-Server](iphone-built-in-vpn.de.md) haben, wählen Sie **Integriertes VPN**. Sobald das Profil installiert ist, können Sie sich ohne Computer und ohne zusätzliche App verbinden. [Schnellstart mit Kurzbefehlen einrichten](iphone-auto-vpn.de.md).

### Eine Liste von diesem Computer für eine andere App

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

### Ein Profil installieren

1. Verbinden Sie den Computer über einen Server für alle Websites. Nutzen Sie diesen Weg nur in Ihrem eigenen Netzwerk. Verbinden Sie das iPhone oder iPad mit demselben Heim-WLAN. Wählen Sie im Fenster **WLAN zu Hause**.
2. Geben Sie den genauen Netzwerknamen und das WPA2- oder WPA3-Passwort ein. Klicken Sie auf **QR-Code zeigen**. Das Profil enthält das Passwort. Proxy Workbench speichert es nicht auf dem Computer.
3. Öffnen Sie den Code mit der Kamera in Safari. Halten Sie den Code geheim, denn er ermöglicht Zugriff auf das Passwort. Der Link erlaubt genau einen Download innerhalb von 5 Minuten. Warnt Safari vor dem Zertifikat, vergleichen Sie Adresse und SHA-256-Fingerabdruck mit dem Computerbildschirm. Brechen Sie ab, wenn sie abweichen oder Sie sie nicht prüfen können.
4. Erlauben Sie den Download. Öffnen Sie innerhalb von 8 Minuten **Einstellungen → Profil geladen**, prüfen Sie den Netzwerknamen und tippen Sie auf **Installieren**. Prüfen Sie in den WLAN-Einstellungen, ob **Proxy konfigurieren** auf **Automatisch** steht. Öffnen Sie eine Website in Safari. Um die Geräteliste auf dem Computer zu sehen, schließen und öffnen Sie **Handy und andere Geräte** erneut.

Wenn der Computer ausgeschaltet ist, laden Seiten in Safari normalerweise lange oder zeigen einen Fehler. Sie können das Kontrollkästchen aktivieren, um bei einem Ausfall des Proxys den direkten Zugriff zu erlauben. Websites sehen dann Ihre eigene Adresse. Diese Erlaubnis bleibt auf dem Gerät gespeichert, auch wenn Sie den Schutz später am Computer ändern. Um sie zurückzunehmen, installieren Sie ein neues Profil mit deaktiviertem Kontrollkästchen. Apps, die den Systemproxy ignorieren, verbinden sich weiterhin direkt. Für solche Apps sollten Sie ein VPN nutzen.

Klicken Sie auf **Download abbrechen**, um den Link vor dem Download zurückzuziehen. Um die Einrichtung nach der Installation rückgängig zu machen, entfernen Sie das Profil unter **Einstellungen → Allgemein → VPN & Geräteverwaltung**. Eventuell müssen Sie sich erneut mit dem WLAN verbinden. **Freigabe für alle Geräte beenden** auf dem Computer beendet die Freigabe, lässt das installierte Profil aber auf dem Gerät. Wenn Computer oder Handy eine neue Adresse erhalten, erstellen Sie einen neuen Code.

### Manuell einrichten (mit direktem Zugriff bei Ausfall)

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
3. Führen Sie auf dem iPhone die Schritte 2 bis 7 aus dem Abschnitt „Eine Liste von diesem Computer für eine andere App“ aus.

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
