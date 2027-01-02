---
layout: guide
lang: de
title: "Kostenloses VPN für Smart-TV und TV-Boxen"
description: "Installieren Sie Workbench VPN direkt auf Android TV, Google TV und Fire TV (ab Fire OS 7) oder erfahren Sie, welche Möglichkeiten es für Samsung, LG und Apple TV gibt."
entrance: open
order: 65
---

# Kostenloses VPN für Smart-TV und TV-Boxen

[English](free-vpn-tv.md)

Auf Android TV, Google TV (ab Android 8) und Fire TV (ab Fire OS 7) können Sie **Workbench VPN** kostenlos und ohne Konto direkt auf dem Fernseher installieren. Auf Samsung (Tizen), LG (webOS), Apple TV (tvOS) und Roku lässt sich unsere App nicht installieren; nutzen Sie dort HDMI-Spiegelung, einen Router oder eine andere Option unten.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## So installieren Sie es auf Android TV, Google TV oder Fire TV

1. Prüfen Sie das System Ihres Fernsehers unter **Einstellungen → Info** ([Marken-Übersicht](tv-brands.de.md)). Sie brauchen Android 8 oder neuer bzw. Fire OS 7 oder neuer ([Fire-TV-Anleitung](fire-tv.de.md)).
2. Übertragen Sie die APK (`android-arm64.apk`, oder `android-armv7.apk` bei Ablehnung) über einen TV-Browser/Downloader von der [Download-Seite](https://proxyworkbench.com/download.de.html), per USB-Stick oder mit **Über WLAN teilen** von einem Android-Handy auf den Fernseher ([Details](android-tv.de.md)).
3. Schalten Sie die Entwickleroptionen frei (7-mal OK auf Build/Gerätename drücken) und erlauben Sie die Installation unbekannter Apps für Ihren Browser, Downloader oder Dateimanager.
4. Installieren und öffnen Sie **Workbench VPN**. Der Fokus liegt auf **Verbinden**: Drücken Sie **OK**, wählen Sie **Verstanden, verbinden** oder **Ohne Server anderer** und bestätigen Sie die VPN-Abfrage von Android.
5. Schalten Sie die Berechtigung für unbekannte Apps danach wieder aus. Nutzen Sie **Mehr → Automatisch einschalten**, wenn das VPN nach einem Neustart immer aktiv sein soll.

Kostenlose Server werden von Fremden betrieben und können bei der Videowiedergabe abbrechen: Melden Sie sich darüber nicht bei wichtigen Konten an ([Wie sicher ist das?](is-it-safe.de.md)). Für zuverlässiges Streaming im Alltag eignet sich [Ihr eigener Server](own-server.de.md) besser.

## Kann ich die App auf Samsung, LG oder Apple TV installieren?

Nein. Handelsübliche Modelle von Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA und Titan OS können keine Android-APKs ausführen. Nutzen Sie ein HDMI-Kabel oder die Spiegelung des ganzen Bildschirms von einem Computer, einen Router mit [Ihrem eigenen Server](tv-console-router.de.md), das Linux-[Heim-Gateway](home-gateway.de.md) oder ein kostenloses App-Store-VPN ab tvOS 17 ([Samsung und LG](tv-samsung-lg.de.md), [Apple TV](apple-tv.de.md)).

## Welche APK-Datei passt zu meiner TV-Box?

Probieren Sie zuerst `android-arm64.apk`. Falls der Fernseher oder die Box sie als nicht kompatibel ablehnt, installieren Sie `android-armv7.apk` von derselben [Download-Seite](https://proxyworkbench.com/download.de.html#android).

## Nutzt das Übertragen aus einem Video-Player am Handy das Handy-VPN?

Meistens nicht. Ein Cast- oder AirPlay-Knopf im Video-Player sagt dem Fernseher, dass er das Video direkt laden soll, vorbei am VPN des Handys. Spiegeln Sie stattdessen den ganzen Bildschirm oder schließen Sie einen Computer per HDMI an (einige Bezahldienste blockieren die Spiegelung).

## Wenn es nicht geklappt hat

- **Die APK lässt sich nicht installieren.** Prüfen Sie, ob Android 8 oder neuer läuft, und probieren Sie `android-armv7.apk`.
- **Es erscheint keine VPN-Abfrage von Android.** Manche TV-Boxen entfernen den Systemdialog für VPNs. Nutzen Sie stattdessen ein HDMI-Kabel oder einen Router.
- **Der Fernseher hat kein Internet mehr, nachdem die manuelle Proxy-Freigabe gestoppt wurde.** Schalten Sie den manuellen Proxy in den Netzwerkeinstellungen des Fernsehers aus.
- **Das Video puffert oder stoppt auf kostenlosen Servern.** Wechseln Sie zu einem anderen Land oder nutzen Sie [Ihren eigenen Server](own-server.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
