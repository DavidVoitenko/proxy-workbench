---
layout: guide
lang: de
title: "VPN auf einem Chromebook: Proxy oder Android-App"
description: "Verbinden Sie ein Chromebook über den Proxy eines Handys oder Computers oder installieren Sie Workbench VPN auf einem nicht verwalteten Gerät per Linux und ADB."
entrance: open
order: 3.6
---

# VPN auf einem Chromebook: Proxy oder Android-App

[English](chromebook.md)

Sie möchten ein VPN auf einem Chromebook nutzen, aber ChromeOS installiert `.apk`-Dateien nicht einfach durch Antippen wie ein Android-Handy.

## Einfachster Weg: Proxy vom Handy oder Computer

Dafür brauchen Sie weder Linux noch Entwickleroptionen ([ChromeOS-WLAN-Einstellungen](https://support.google.com/chromebook/answer/1047420)):

1. Starten Sie die Freigabe auf einem [Android-Handy](share-from-phone.de.md) oder einem [Computer](tv-console-router.de.md) im selben WLAN (kein Gastnetzwerk).
2. Klicken Sie auf dem Chromebook unten rechts auf die Uhrzeit → Einstellungen → Netzwerk → WLAN → Ihren Netzwerknamen.
3. Klappen Sie **Proxy** auf, wählen Sie **Manuelle Proxy-Konfiguration** und aktivieren Sie **Denselben Proxy für alle Protokolle verwenden** (oder fügen Sie den Link `/proxy.pac` ein, falls er angeboten wird).
4. Geben Sie **Adresse** und **Port** ein, die auf dem Android-Handy oder Computer stehen, und lassen Sie Benutzername und Passwort leer.
5. Öffnen Sie eine Website und tippen oder klicken Sie auf dem Android-Handy auf **Ja, zulassen** oder am Computer auf **Ja, erlauben**.

Wenn Sie fertig sind, stellen Sie Proxy wieder auf **Direkte Internetverbindung** zurück, sonst verliert das Chromebook das Internet. Nur Apps, die den Proxy nutzen, leiten ihren Datenverkehr darüber.

## Android-App über Linux und ADB installieren

Auf einem persönlichen (nicht verwalteten) Chromebook, das [Android-Apps](https://support.google.com/chromebook/answer/7021273) und [Linux](https://support.google.com/chromebook/answer/9145439) unterstützt, können Sie Workbench VPN über [ADB-Debugging](https://chromeos.dev/en/android-environment/deploying-apps) installieren:

Sichern Sie lokale Dateien, bevor Sie ADB einschalten. Wenn Sie es später ausschalten, kann ein Zurücksetzen auf Werkseinstellungen (Powerwash) nötig sein.

1. Öffnen Sie Einstellungen → Entwickler → Linux-Entwicklungsumgebung und wählen Sie **Aktivieren**.
2. Öffnen Sie unter Linux-Entwicklungsumgebung den Punkt **Android-Apps entwickeln** und schalten Sie **ADB-Debugging** ein. Das Chromebook startet neu.
3. Laden Sie die `.apk`-Datei von der [Downloadseite](https://proxyworkbench.com/download.de.html#android) herunter: wählen Sie `x86-64` für Intel/AMD-Chromebooks oder `ARM64` für ARM-Chromebooks. Speichern Sie sie unter Linux-Dateien.
4. Installieren Sie im Linux-Terminal bei Bedarf das Paket `adb`. Führen Sie `adb connect arc` aus, bestätigen Sie die Abfrage und führen Sie `adb install filename.apk` aus.
5. Öffnen Sie Workbench VPN über den Launcher und tippen Sie auf **Los geht’s** und **Verbinden**.

Schul- oder Firmen-Chromebooks blockieren oft sowohl Proxy-Änderungen als auch ADB.

## Wenn es nicht geklappt hat

- Die ADB-Option fehlt oder ist ausgegraut. Verwaltete Schul- oder Firmen-Chromebooks deaktivieren lokales ADB. Nutzen Sie den Proxy-Weg, falls erlaubt, oder einen [Router mit Ihrem eigenen Server](home-router.de.md).
- Die App lässt sich nicht installieren. Prüfen Sie, ob die Datei zum Prozessor passt (`x86-64` oder `ARM64`).
- Hinweis zum Datenschutz. Geben Sie keine Passwörter ein und öffnen Sie kein Online-Banking über kostenlose Server von Fremden ([Wie sicher ist das?](is-it-safe.de.md)).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
